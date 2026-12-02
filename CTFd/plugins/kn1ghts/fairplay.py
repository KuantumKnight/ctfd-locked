from datetime import datetime, timedelta

from flask import abort

from CTFd.models import Awards, Users, db
from CTFd.plugins.kn1ghts.models import FairPlayReview
from CTFd.plugins.kn1ghts.onboarding import active_rules
from CTFd.plugins.locked.models import Appeal, Decision, Incident, utcnow
from CTFd.utils import get_config


def retention_open():
    from CTFd.plugins.locked.service import setting

    end = get_config("end")
    return not end or utcnow() <= datetime.utcfromtimestamp(int(end)) + timedelta(
        days=setting("retention_days", 30)
    )


def register_review(row, actor, data):
    sanction = data.get("sanction", {"kind": "none"})
    if not isinstance(sanction, dict) or sanction.keys() - {"kind", "points"}:
        abort(400, "Select a supported sanction.")
    kind, points = sanction.get("kind"), sanction.get("points")
    if (
        kind not in ("none", "points", "disqualify")
        or (
            kind == "points"
            and (type(points) is not int or not 1 <= points <= 2_147_483_647)
        )
        or (kind != "points" and "points" in sanction)
    ):
        abort(400, "Select a supported sanction.")
    rules = active_rules()
    db.session.add(
        FairPlayReview(
            decision_id=row.id,
            team_id=row.team_id,
            proposer_id=actor.id,
            kind=kind,
            points=points,
            rule_revision_id=rules.id if rules else None,
        )
    )
    return {
        "kind": kind,
        "points": points,
        "rule_revision_id": rules.id if rules else None,
    }


def may_review(incident, target_status):
    reviewed = (
        FairPlayReview.query.join(Decision, Decision.id == FairPlayReview.decision_id)
        .filter(
            Decision.incident_id == incident.id, FairPlayReview.reviewer_id.is_not(None)
        )
        .with_for_update(read=True)
        .first()
    )
    if reviewed and target_status != incident.status:
        abort(409, "Use the audited decision workflow to change a reviewed outcome.")


def approval_view(review):
    if review is None:
        return None
    return {
        "kind": review.kind,
        "points": review.points,
        "rule_revision_id": review.rule_revision_id,
        "proposer_id": review.proposer_id,
        "reviewer_id": review.reviewer_id,
        "active": review.active,
        "reversal_by": review.reversal_by,
    }


def update_reviewed_decision(row, actor, action, data, plain_text):
    from CTFd.plugins.locked import service

    review = (
        FairPlayReview.query.filter_by(decision_id=row.id).with_for_update().first()
    )
    if review is None:
        if action in ("uphold", "overturn"):
            appeal = (
                Appeal.query.filter_by(decision_id=row.id).with_for_update().first()
            )
            if (
                appeal is None
                or appeal.resolution is not None
                or row.appeal_status != "under_appeal"
            ):
                abort(409, "A pending appeal is required.")
            appeal.resolution = plain_text(data.get("resolution"))
            row.appeal_status = "upheld" if action == "uphold" else "overturned"
            if action == "overturn":
                row.overturned, row.published = True, False
            return {"legacy_appeal": True}
        if action != "propose" or row.overturned or row.appeal_status == "under_appeal":
            abort(409, "Record a new proposal for this legacy decision first.")
        row.published = False
        return {"sanction": register_review(row, actor, data)}
    if action == "publish":
        incident = (
            Incident.query.filter_by(id=row.incident_id)
            .with_for_update(read=True)
            .one()
        )
        if (
            review.reviewer_id is not None
            or actor.id == review.proposer_id
            or incident.status != "confirmed"
            or row.overturned
        ):
            abort(
                409, "Publication requires a different reviewer and a confirmed case."
            )
        if review.kind == "points":
            award = Awards(
                team_id=row.team_id,
                name="Reviewed Fair Play adjustment",
                value=-review.points,
                category="Fair Play",
            )
            db.session.add(award)
            db.session.flush()
            review.award_id = award.id
        review.reviewer_id = actor.id
        review.active = review.kind != "none"
        row.published, row.published_at = True, utcnow()
    elif action == "unpublish":
        if review.active or row.appeal_status == "under_appeal":
            abort(409, "Resolve the appeal and sanction through the decision workflow.")
        row.published = False
    elif action == "edit":
        if review.reviewer_id is not None:
            abort(409, "Reviewed publication text is immutable.")
        for field in ("rule", "summary", "penalty"):
            if field in data:
                setattr(
                    row,
                    field,
                    plain_text(data[field], 500 if field == "penalty" else 2000),
                )
        review.proposer_id = actor.id
    elif action in ("propose_overturn", "overturn", "uphold"):
        appeal = Appeal.query.filter_by(decision_id=row.id).with_for_update().first()
        if (
            appeal is None
            or appeal.resolution is not None
            or row.appeal_status != "under_appeal"
            or review.reviewer_id is None
        ):
            abort(409, "A pending appeal is required.")
        if action == "propose_overturn":
            if review.reversal_by is not None or not review.active:
                abort(
                    409, "This appeal does not need a new sanction reversal proposal."
                )
            review.reversal_by = actor.id
            review.reversal_reason = plain_text(data.get("resolution"))
        elif action == "overturn":
            if review.active:
                if not review.reversal_by or review.reversal_by == actor.id:
                    abort(
                        409, "A different reviewer must approve the proposed reversal."
                    )
                appeal.resolution = review.reversal_reason
                if review.award_id:
                    award = db.session.get(Awards, review.award_id)
                    if award is None:
                        abort(
                            409,
                            "Reconcile the missing native award before reversing the decision.",
                        )
                    service.event(
                        "decision.award_reversed",
                        row.team_id,
                        user_id=actor.id,
                        details={
                            "decision_id": row.id,
                            "award_id": award.id,
                            "points": award.value,
                        },
                    )
                    db.session.delete(award)
                    review.award_id = None
                review.active = False
            else:
                if actor.id == review.proposer_id:
                    abort(409, "A different reviewer must resolve the appeal.")
                appeal.resolution = plain_text(data.get("resolution"))
            row.overturned, row.appeal_status = True, "overturned"
        else:
            if actor.id == review.proposer_id:
                abort(
                    409,
                    "A reviewer other than the original proposer must uphold the appeal.",
                )
            appeal.resolution = plain_text(data.get("resolution"))
            row.appeal_status = "upheld"
    else:
        abort(400)
    return {"sanction": approval_view(review)}


def rejected_from_scoring(team_id):
    return (
        FairPlayReview.query.filter_by(team_id=team_id, kind="disqualify", active=True)
        .with_for_update(read=True)
        .first()
        is not None
    )


def reviewed_public_decisions(query):
    return query.join(FairPlayReview, FairPlayReview.decision_id == Decision.id).filter(
        FairPlayReview.reviewer_id.is_not(None)
    )


def owned_decisions(query):
    review = FairPlayReview.query.filter(FairPlayReview.decision_id == Decision.id)
    return query.filter(
        db.or_(
            review.filter(FairPlayReview.reviewer_id.is_not(None)).exists(),
            db.and_(
                ~review.exists(),
                Decision.challenge_id.is_(None),
                Decision.published_at.is_not(None),
            ),
        )
    )


def authorize_appeal(user, team):
    if not retention_open():
        abort(404)
    locked_user = (
        Users.query.filter_by(id=user.id).populate_existing().with_for_update().first()
    )
    if (
        locked_user is None
        or locked_user.team_id != team.id
        or locked_user.banned
        or team.banned
    ):
        abort(404)


def protected_award(award_id):
    return (
        FairPlayReview.query.filter_by(award_id=award_id, active=True)
        .with_for_update(read=True)
        .first()
        is not None
    )
