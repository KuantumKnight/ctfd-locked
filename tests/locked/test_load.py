"""Bounded platform load exercise; reports actual duration without claiming runner capacity."""
import time

from CTFd.models import db
from CTFd.plugins.locked import service
from CTFd.plugins.locked.models import Assignment, Event, Incident, LockedChallenge
from tests.helpers import gen_team


def test_100_team_assignment_and_event_load(competition):
    data = competition
    started = time.monotonic()
    with data["app"].app_context():
        challenge = LockedChallenge.query.get(data["challenges"][0])
        for index in range(100):
            team = gen_team(
                db,
                name=f"load-team-{index}",
                email=f"load-{index}@example.com",
                member_count=0,
            )
            service.lock_team(team.id)
            issued = service.assignment(team, challenge)
            service.event("challenge.accessed", team.id, challenge.id)
            assert service.check_flag(
                team, challenge, service.vault().decrypt(issued.flag_cipher), None
            )
            db.session.commit()
        assert Assignment.query.count() == 100
        assert Event.query.filter_by(kind="submission.checked").count() == 100
        assert Incident.query.count() == 0
    print(f"100-team platform transaction exercise: {time.monotonic()-started:.2f}s")
