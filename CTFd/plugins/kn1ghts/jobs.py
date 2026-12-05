from datetime import timezone

from flask import current_app
from sqlalchemy.exc import SQLAlchemyError

from CTFd.cache import clear_challenges, clear_standings
from CTFd.models import db
from CTFd.plugins.kn1ghts.config import event_window, now_utc
from CTFd.plugins.kn1ghts.models import StandingsSnapshot, Wave, WavePublication
from CTFd.plugins.locked import service
from CTFd.plugins.locked.models import Artifact, Grant, Instance, Job

FINAL_STANDINGS_KEY = 0


def process_close():
    from CTFd.plugins.kn1ghts.standings import capture, iso
    from CTFd.plugins.locked.worker import queue_stop

    if not current_app.config.get("KN1GHTS_EVENT_ENABLED"):
        return False
    phase, _, row = event_window()
    if phase != "ended" or row.closed_at is not None:
        return False
    db.session.rollback()
    try:
        phase, end, row = event_window(exclusive=True)
        if phase != "ended" or row.closed_at is not None:
            db.session.rollback()
            return False
        cutoff = end.replace(tzinfo=None)
        rows, values = capture(db.session, cutoff)
        db.session.add(
            StandingsSnapshot(
                freeze=FINAL_STANDINGS_KEY,
                captured_at=cutoff,
                state="final",
                version=1,
                rows=rows,
                values=values,
            )
        )
        for wave in (
            Wave.query.filter_by(status="scheduled").order_by(Wave.id).with_for_update()
        ):
            wave.status = "draft"
            wave.due_at = None
            wave.scheduled_by = None
            wave.version += 1
        WavePublication.query.filter_by(status="pending").update(
            {"status": "cancelled"}
        )
        jobs = Job.query.filter(
            Job.kind.in_(("artifact", "instance", "extend")),
            Job.status.in_(("pending", "processing")),
        ).update(
            {"status": "cancelled", "claim_token": None}, synchronize_session=False
        )
        Artifact.query.filter(Artifact.status.in_(("queued", "generating"))).update(
            {"status": "expired"}, synchronize_session=False
        )
        stopped = 0
        for instance in (
            Instance.query.filter(
                Instance.status.in_(("queued", "starting", "running", "failed"))
            )
            .order_by(Instance.id)
            .with_for_update()
        ):
            queue_stop(instance, "event-close")
            stopped += 1
        Grant.query.filter_by(revoked=False).update(
            {"revoked": True}, synchronize_session=False
        )
        row.cutoff, row.closed_at = cutoff, now_utc().astimezone(timezone.utc).replace(
            tzinfo=None
        )
        service.event(
            "standings.event_closed",
            details={
                "cutoff": iso(cutoff),
                "cancelled_jobs": jobs,
                "queued_stops": stopped,
            },
        )
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.warning(
            "KN1GHTS event closure will be retried", exc_info=True
        )
        return False
    clear_standings()
    clear_challenges()
    return True
