from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier

import pytest

from CTFd.models import Admins, Awards, Challenges, Solves, Teams, Users, db
from CTFd.plugins.kn1ghts.jobs import process_close
from CTFd.plugins.kn1ghts.models import FairPlayReview, StandingsSnapshot
from CTFd.plugins.locked.models import Appeal, Decision, Event, Incident, Restriction
from CTFd.utils import set_config
from tests.helpers import login_as_user, register_user
from tests.kn1ghts.server.test_missions import draft
from tests.kn1ghts.server.test_onboarding import API, mutate, publish
from tests.kn1ghts.server.test_waves import command

LOCKED = "/api/v1/locked"


def user(app, name, team=None, *, admin=False):
    if admin:
        with app.app_context():
            db.session.add(
                Admins(name=name, email=f"{name}@example.test", password="password")
            )
            db.session.commit()
    elif name != "admin":
        register_user(app, name=name, email=f"{name}@example.test")
        with app.app_context():
            Users.query.filter_by(name=name).one().team_id = team
            db.session.commit()
    return login_as_user(app, name=name)


def patch(client, path, **data):
    return client.patch(path, json=data)


def post(client, path, **data):
    return client.post(path, json=data)


def response(response, status=200):
    assert response.status_code == status, response.get_data(as_text=True)[:1200]
    return response.json["data"]


@pytest.fixture
def standings_app(event_app):
    app, _ = event_app
    with app.app_context():
        teams = [
            Teams(name=name, hidden=hidden)
            for name, hidden in (("Alpha", False), ("Bravo", False), ("Hidden", True))
        ]
        db.session.add_all(teams)
        db.session.commit()
        return app, [team.id for team in teams]


def test_freeze_pagination_dynamic_values_and_native_parity(standings_app, monkeypatch):
    app, (alpha, bravo, hidden) = standings_app
    owner = user(app, "admin")
    outsider = user(app, "player", bravo)
    with app.app_context():
        boundary = datetime(2026, 12, 27, 7)
        set_config("freeze", int(boundary.replace(tzinfo=timezone.utc).timestamp()))
        names = {team.id: team.name for team in Teams.query.order_by(Teams.id)}
        team_users = [
            Users(
                name=f"Synthetic {name}",
                email=f"fixture-{team_id}@example.test",
                team_id=team_id,
            )
            for team_id, name in names.items()
        ]
        db.session.add_all(team_users)
        challenge = Challenges(
            name="Dynamic fixture",
            value=90,
            initial=100,
            minimum=10,
            decay=10,
            function="linear",
        )
        db.session.add(challenge)
        db.session.flush()
        db.session.add_all(
            [
                Solves(
                    team_id=alpha,
                    user_id=team_users[0].id,
                    challenge_id=challenge.id,
                    date=boundary - timedelta(seconds=2),
                ),
                Solves(
                    team_id=bravo,
                    user_id=team_users[1].id,
                    challenge_id=challenge.id,
                    date=boundary,
                ),
                Awards(
                    team_id=bravo,
                    name="Tie fixture",
                    value=100,
                    date=boundary - timedelta(seconds=1),
                ),
                Awards(
                    team_id=hidden,
                    name="Hidden fixture",
                    value=200,
                    date=boundary - timedelta(seconds=1),
                ),
            ]
        )
        db.session.commit()
    monkeypatch.setattr("CTFd.plugins.kn1ghts.standings.now_utc", lambda: boundary)
    first = response(app.test_client().get(API + "/standings?limit=1"))
    assert first["frozen"] and first["snapshot_at"] == "2026-12-27T07:00:00Z"
    assert first["items"] == [{"rank": 1, "name": "Alpha", "score": 100}]
    second = response(
        owner.get(API + f"/standings?limit=1&cursor={first['next_cursor']}")
    )
    assert second["items"] == [{"rank": 2, "name": "Bravo", "score": 100}]
    native = response(app.test_client().get("/api/v1/scoreboard"))
    assert [(item["name"], item["score"]) for item in native] == [
        ("Alpha", 100),
        ("Bravo", 100),
    ]
    assert response(owner.get(API + "/staff/standings"))["items"][1]["score"] == 190
    assert outsider.get(API + "/staff/standings").status_code == 403
    assert patch(owner, "/api/v1/configs/freeze", value=None).status_code == 409
    assert (
        mutate(
            owner,
            "/staff/standings/command",
            {"action": "unfreeze", "expected_version": 2, "reason": "stale"},
        ).status_code
        == 409
    )
    with app.app_context():
        assert StandingsSnapshot.query.count() == 1
    response(
        mutate(
            owner,
            "/staff/standings/command",
            {
                "action": "unfreeze",
                "expected_version": 1,
                "reason": "Publish the audited live scoreboard.",
            },
        )
    )
    assert (
        owner.get(API + f"/standings?cursor={first['next_cursor']}").status_code == 409
    )
    assert response(owner.get(API + "/standings"))["items"][0] == {
        "rank": 1,
        "name": "Bravo",
        "score": 190,
    }
    assert owner.get("/scoreboard").status_code == 200
    monkeypatch.setattr(
        "CTFd.plugins.kn1ghts.standings.now_utc",
        lambda: boundary + timedelta(seconds=5),
    )
    assert response(
        mutate(
            owner,
            "/staff/standings/command",
            {
                "action": "finalize",
                "expected_version": 2,
                "reason": "Confirm the final scoreboard.",
            },
        )
    ) == {"state": "final", "version": 3}
    final = response(app.test_client().get(API + "/standings"))
    assert final["state"] == "final" and final["items"][0]["score"] == 190
    with app.app_context():
        assert Event.query.filter_by(kind="standings.unfreeze").count() == 1
        assert Event.query.filter_by(kind="standings.finalize").count() == 1


@pytest.mark.parametrize(
    "sanction, restricted, finalize",
    [
        ({"kind": "points", "points": 25}, True, False),
        ({"kind": "disqualify"}, True, False),
        ({"kind": "disqualify"}, False, True),
        ({"kind": "none"}, True, False),
        ({"kind": "none"}, False, False),
    ],
)
def test_review_restriction_appeal_and_score_reconciliation(
    standings_app, tmp_path, monkeypatch, sanction, restricted, finalize
):
    app, (alpha, bravo, _) = standings_app
    disqualified = sanction["kind"] == "disqualify"
    owner = user(app, "admin")
    reviewer = user(app, "reviewer", admin=True)
    affected = user(app, "affected", alpha)
    outside = user(app, "outside", bravo)
    monkeypatch.setattr(
        "CTFd.plugins.kn1ghts.policy.START_AT",
        datetime(2020, 1, 1, tzinfo=timezone.utc),
    )
    rules = publish(app, tmp_path, "Synthetic event rules.")
    response(mutate(affected, "/rules/accept", {"revision_id": rules}))
    with app.app_context():
        boundary = datetime.utcnow().replace(microsecond=0)
        settled = boundary - timedelta(seconds=5)
        set_config("freeze", int(boundary.replace(tzinfo=timezone.utc).timestamp()))
        private = Challenges(
            name="Synthetic unreleased case name", state="hidden", value=15
        )
        db.session.add(private)
        db.session.flush()
        incident = Incident(
            team_id=alpha,
            challenge_id=private.id,
            category="foreign_flag",
            severity="high",
            confidence="report",
            explanation="PRIVATE EVIDENCE",
            alternative="Alternate explanation",
            evidence=[123],
            status="open",
        )
        db.session.add_all(
            [
                incident,
                Awards(team_id=alpha, name="Synthetic points", value=100, date=settled),
                Awards(team_id=bravo, name="Synthetic points", value=90, date=settled),
            ]
        )
        if restricted:
            db.session.add(
                Restriction(team_id=alpha, until=datetime.utcnow() + timedelta(hours=1))
            )
        db.session.commit()
        incident_id = incident.id
        stage_ids = [
            row.id
            for row in Challenges.query.filter_by(state="visible").order_by(
                Challenges.id
            )
        ]
    wave = response(mutate(owner, "/staff/missions", draft(stage_ids)), 201)
    response(command(owner, wave, "publish", "fair-play-test-wave"))
    assert response(app.test_client().get(API + "/wanted"))["items"] == []
    assert response(app.test_client().get(API + "/standings"))["frozen"]
    incident_url = LOCKED + f"/admin/incidents/{incident_id}"
    assert patch(outside, incident_url, status="confirmed").status_code == 403
    response(
        patch(
            owner, incident_url, status="confirmed", notes="Reviewed private fixture."
        )
    )
    decision = response(
        post(
            owner,
            incident_url + "/decision",
            rule="Training rule",
            summary="Reviewed decision for Synthetic unreleased case name.",
            penalty="Reviewed consequence.",
            sanction=sanction,
        ),
        201,
    )
    case = decision["id"]
    decision_url = LOCKED + f"/admin/decisions/{case}"
    assert patch(owner, decision_url, action="publish").status_code == 409
    assert patch(outside, decision_url, action="publish").status_code == 403
    assert response(app.test_client().get(API + "/wanted"))["items"] == []
    response(patch(reviewer, decision_url, action="publish"))
    poster = response(app.test_client().get(API + "/wanted"))["items"][0]
    assert poster["status"] == ("published" if sanction["kind"] == "none" else "upheld")
    assert poster["disqualified"] is disqualified
    assert set(poster) == {
        "id",
        "team",
        "status",
        "appeal_status",
        "summary",
        "disqualified",
    }
    assert "disqualified" not in response(app.test_client().get(LOCKED + "/records"))[0]
    assert "PRIVATE EVIDENCE" not in str(
        poster
    ) and "Synthetic unreleased case name" not in str(poster)
    scores = response(outside.get(API + "/standings"))["items"]
    assert scores[0]["name"] == ("Alpha" if sanction["kind"] == "none" else "Bravo")
    assert len(scores) == (1 if disqualified else 2)
    if sanction["kind"] == "points":
        assert scores[1]["score"] == 75
        with app.app_context():
            award_id = FairPlayReview.query.one().award_id
        with owner.session_transaction() as session:
            nonce = session["nonce"]
        assert (
            owner.delete(
                f"/api/v1/awards/{award_id}",
                content_type="application/json",
                headers={"CSRF-Token": nonce},
            ).status_code
            == 409
        )
    assert response(affected.get(LOCKED + "/restriction"))["restricted"] is restricted
    attempt_path = f"/stages/{stage_ids[0]}/attempt"
    if restricted:
        attempt = mutate(
            affected,
            attempt_path,
            {"submission": "synthetic-attempt", "command_key": "while-sanctioned"},
        )
        assert attempt.status_code == (403 if disqualified else 423)
    if sanction["kind"] != "none":
        assert patch(reviewer, decision_url, action="unpublish").status_code == 409
    appeal = LOCKED + f"/records/{case}/appeal"
    assert post(outside, appeal, statement="Synthetic outsider").status_code == 404
    if app.config["SQLALCHEMY_DATABASE_URI"].startswith("mysql"):
        teammate = user(app, "teammate", alpha)
        barrier = Barrier(2)

        def submit_appeal(client):
            barrier.wait(timeout=10)
            return post(
                client, appeal, statement="Synthetic appeal details."
            ).status_code

        with ThreadPoolExecutor(max_workers=2) as workers:
            assert sorted(workers.map(submit_appeal, (affected, teammate))) == [
                201,
                409,
            ]
    else:
        response(post(affected, appeal, statement="Synthetic appeal details."), 201)
    assert post(affected, appeal, statement="Synthetic duplicate").status_code == 409
    pending = response(outside.get(API + "/wanted"))["items"][0]
    assert pending["appeal_status"] == "under_appeal"
    assert pending["disqualified"] is disqualified
    if finalize:
        app.config["KN1GHTS_EVENT_END"] = boundary.replace(tzinfo=timezone.utc)
        with app.app_context():
            assert process_close()
        final = response(outside.get(API + "/standings"))
        assert final["state"] == "final"
        assert [row["name"] for row in final["items"]] == ["Bravo"]
        assert [row["name"] for row in response(outside.get("/api/v1/scoreboard"))] == [
            "Bravo"
        ]
        assert (
            response(outside.get(API + "/wanted"))["items"][0]["disqualified"] is True
        )
    resolution = "Synthetic false positive."
    assert (
        patch(owner, decision_url, action="overturn", resolution=resolution).status_code
        == 409
    )
    if sanction["kind"] != "none":
        response(
            patch(owner, decision_url, action="propose_overturn", resolution=resolution)
        )
        assert patch(owner, decision_url, action="overturn").status_code == 409
        assert (
            response(outside.get(API + "/wanted"))["items"][0]["disqualified"]
            is disqualified
        )
    response(patch(reviewer, decision_url, action="overturn", resolution=resolution))
    restored = response(outside.get(API + "/standings"))
    if finalize:
        assert restored["state"] == "final"
    assert restored["items"][0] == {
        "rank": 1,
        "name": "Alpha",
        "score": 100,
    }
    assert response(app.test_client().get("/api/v1/scoreboard"))[0]["name"] == "Alpha"
    overturned = response(outside.get(API + "/wanted"))["items"][0]
    assert overturned["status"] == overturned["appeal_status"] == "overturned"
    assert overturned["disqualified"] is False
    assert "Synthetic appeal details." not in str(overturned)
    assert response(affected.get(LOCKED + "/restriction"))["restricted"] is restricted
    if restricted:
        assert (
            mutate(
                affected,
                attempt_path,
                {"submission": "synthetic-attempt", "command_key": "after-appeal"},
            ).status_code
            == 423
        )
    with app.app_context():
        assert Appeal.query.one().resolution == "Synthetic false positive."
        assert Decision.query.one().overturned
        assert not FairPlayReview.query.one().active
        assert Awards.query.count() == 2
        assert Event.query.filter_by(kind="decision.overturn").count() == 1
        set_config("end", int((datetime.now().timestamp()) - 31 * 86400))
    assert response(outside.get(API + "/wanted"))["items"] == []


def test_legacy_team_can_resolve_its_existing_appeal_without_public_disclosure(
    standings_app,
):
    app, (alpha, _, _) = standings_app
    owner = user(app, "admin")
    affected = user(app, "legacy-member", alpha)
    with app.app_context():
        incident = Incident(
            team_id=alpha,
            category="reviewed",
            severity="low",
            confidence="manual",
            explanation="Private legacy review",
            alternative="Unknown",
            status="confirmed",
        )
        db.session.add(incident)
        db.session.flush()
        decision = Decision(
            incident_id=incident.id,
            team_id=alpha,
            category="reviewed",
            rule="Synthetic",
            summary="Private legacy case",
            penalty="None",
            published=True,
            published_at=datetime.utcnow(),
        )
        db.session.add(decision)
        db.session.commit()
        case = decision.id
    assert response(affected.get(LOCKED + "/records/mine"))[0]["id"] == case
    assert response(app.test_client().get(API + "/wanted"))["items"] == []
    response(
        post(
            affected, LOCKED + f"/records/{case}/appeal", statement="Synthetic appeal."
        ),
        201,
    )
    response(
        patch(
            owner,
            LOCKED + f"/admin/decisions/{case}",
            action="overturn",
            resolution="Synthetic resolution.",
        )
    )
    assert (
        response(affected.get(LOCKED + "/records/mine"))[0]["appeal_status"]
        == "overturned"
    )
    assert response(app.test_client().get(API + "/wanted"))["items"] == []
