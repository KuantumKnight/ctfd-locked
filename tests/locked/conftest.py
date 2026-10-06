import pytest

from CTFd.models import db
from CTFd.plugins.locked import service
from CTFd.plugins.locked.models import LockedChallenge
from CTFd.utils import set_config
from tests.helpers import create_ctfd, destroy_ctfd, gen_team, gen_user, login_as_user


@pytest.fixture
def competition(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCKED_ARTIFACT_ROOT", str(tmp_path / "artifacts"))
    monkeypatch.setenv("LOCKED_SERVICE_TOKEN", "service-test-" * 5)
    app = create_ctfd(user_mode="teams", enable_plugins=True)
    data = {"app": app}
    with app.app_context():
        set_config("verify_emails", False)
        set_config("incorrect_submissions_per_min", 1000)
        for name in ("alpha", "beta", "gamma"):
            team = gen_team(
                db, name=name, email=f"{name}-team@example.com", member_count=0
            )
            user = gen_user(
                db,
                name=name,
                email=f"{name}@example.com",
                team_id=team.id,
                verified=True,
            )
            data[name + "_team"] = team.id
            data[name + "_user"] = user.id
        teammate = gen_user(
            db,
            name="alpha-mate",
            email="mate@example.com",
            team_id=data["alpha_team"],
            verified=True,
        )
        data["mate_user"] = teammate.id
        challenges = []
        for index in range(4):
            c = LockedChallenge(
                name=f"Evidence {index}",
                description="Decode the personalized evidence.",
                value=100,
                category="forensics",
                type="locked",
                state="visible",
                manifest={"generator": "forensic-v1"},
                revision=1,
            )
            db.session.add(c)
            db.session.commit()
            challenges.append(c.id)
        data["challenges"] = challenges
    for name in ("alpha", "beta", "gamma", "admin"):
        data[name] = login_as_user(app, name=name)
    data["mate"] = login_as_user(app, name="alpha-mate")
    yield data
    destroy_ctfd(app)


def issued_flag(data, team_name, challenge_index=0):
    from CTFd.models import Teams

    with data["app"].app_context():
        team = Teams.query.get(data[team_name + "_team"])
        service.lock_team(team.id)
        c = LockedChallenge.query.get(data["challenges"][challenge_index])
        row = service.assignment(team, c)
        db.session.commit()
        return service.vault().decrypt(row.flag_cipher)


def attempt(data, client_name, flag, challenge_index=0):
    return data[client_name].post(
        "/api/v1/challenges/attempt",
        json={"challenge_id": data["challenges"][challenge_index], "submission": flag},
    )
