from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Barrier

import pytest

from CTFd.models import Challenges, Fails, Flags, Solves, Teams, Users, db
from CTFd.plugins.kn1ghts.models import AttemptCommand
from tests.helpers import login_as_user, register_user
from tests.kn1ghts.server.test_missions import draft
from tests.kn1ghts.server.test_onboarding import API, mutate, publish
from tests.kn1ghts.server.test_waves import command


@pytest.fixture
def progression(event_app, tmp_path, monkeypatch):
    app, ids = event_app
    monkeypatch.setattr(
        "CTFd.plugins.kn1ghts.policy.START_AT",
        datetime(2020, 1, 1, tzinfo=timezone.utc),
    )
    staff = login_as_user(app, name="admin")
    with app.app_context():
        alpha, beta = Teams(name="Alpha"), Teams(name="Beta")
        db.session.add_all([alpha, beta])
        db.session.flush()
        groups = {"one": alpha.id, "mate": alpha.id, "outsider": beta.id}
        for index, challenge_id in enumerate(ids):
            db.session.add(
                Flags(
                    challenge_id=challenge_id,
                    type="static",
                    content=f"synthetic-answer-{index}",
                )
            )
        Challenges.query.get(ids[0]).next_id = ids[3]
        db.session.commit()
    rule = publish(app, tmp_path, "Synthetic rules.")
    clients = {}
    for name, team_id in groups.items():
        register_user(app, name=name, email=f"{name}@example.test")
        with app.app_context():
            Users.query.filter_by(name=name).one().team_id = team_id
            db.session.commit()
        clients[name] = login_as_user(app, name=name)
        assert (
            mutate(clients[name], "/rules/accept", {"revision_id": rule}).status_code
            == 200
        )
    wave = mutate(staff, "/staff/missions", draft(ids)).json["data"]
    assert command(staff, wave, "publish", "publish").status_code == 200
    return app, ids, clients


def submit(client, ref, key, value="synthetic-answer-0"):
    return mutate(
        client, f"/stages/{ref}/attempt", {"submission": value, "command_key": key}
    )


def mission(client):
    return client.get(API + "/missions/case-one").json["data"]


def test_authoritative_projection_and_replay(progression):
    app, ids, clients = progression
    one, mate, outsider = (clients[name] for name in ("one", "mate", "outsider"))
    assert one.get(f"{API}/stages/{ids[1]}").status_code == 404
    assert submit(one, ids[1], "future").status_code == 404
    assert one.get(f"/api/v1/challenges/{ids[0]}").json["data"]["next_id"] is None
    incorrect = submit(one, ids[0], "incorrect", "synthetic-wrong")
    assert incorrect.json["data"]["status"] == "incorrect"
    assert submit(one, ids[0], "incorrect").json == incorrect.json
    assert len(mission(mate)["stages"]) == 1
    assert (
        mutate(mate, "/preferences", {"mode": "native"}, method="PATCH").status_code
        == 200
    )
    correct = submit(one, ids[0], "first")
    assert correct.json["data"]["status"] == "correct"
    assert correct.json == submit(one, ids[0], "first").json
    assert submit(mate, ids[0], "first").status_code == 409
    assert submit(mate, ids[0], "mate").json["data"]["status"] == "already_solved"
    assert mission(one) == mission(mate)
    assert [row["state"] for row in mission(mate)["stages"]] == ["solved", "available"]
    assert (
        mission(mate)["progress_revision"] == correct.json["data"]["progress_revision"]
    )
    assert len(mission(outsider)["stages"]) == 1
    assert outsider.get(f"{API}/stages/{ids[1]}").status_code == 404
    detail = mate.get(f"{API}/stages/{ids[1]}")
    assert detail.status_code == 200
    assert set(detail.json["data"]) == {
        "challenge_id",
        "name",
        "description",
        "points",
        "hints",
        "files",
        "locked",
        "solution_id",
    }
    assert mate.get(f"/api/v1/challenges/{ids[2]}").status_code == 404
    with app.app_context():
        assert Solves.query.count() == Fails.query.count() == 1
        assert AttemptCommand.query.count() == 3
        assert Solves.query.one().provided == "[redacted]"
        assert Fails.query.one().provided == "[redacted]"


def test_mariadb_concurrent_native_and_immersive_score_once(progression):
    app, ids, clients = progression
    if app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite"):
        pytest.skip("Requires MariaDB locking")
    barrier = Barrier(2)

    def attempt(index):
        barrier.wait(timeout=10)
        if index:
            return submit(clients["mate"], ids[0], "immersive")
        return clients["one"].post(
            "/api/v1/challenges/attempt",
            json={
                "challenge_id": ids[0],
                "submission": "synthetic-answer-0",
                "command_key": "native",
            },
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(attempt, range(2)))
    assert [response.status_code for response in responses] == [200, 200]
    assert sorted(response.json["data"]["status"] for response in responses) == [
        "already_solved",
        "correct",
    ]
    with app.app_context():
        assert Solves.query.count() == 1
        assert Teams.query.filter_by(name="Alpha").one().score == 10
        assert AttemptCommand.query.count() == 2


def test_direct_native_routes_hide_future_resources(progression):
    from CTFd.models import ChallengeFiles, Hints, Ratings, Solutions

    app, ids, clients = progression
    one = clients["one"]
    with app.app_context():
        hint = Hints(challenge_id=ids[1], content="Synthetic future hint.")
        solution = Solutions(
            challenge_id=ids[1], content="Synthetic future solution.", state="visible"
        )
        file = ChallengeFiles(challenge_id=ids[1], location="private/synthetic.txt")
        db.session.add_all([hint, solution, file])
        db.session.commit()
        hint_id, solution_id = hint.id, solution.id
    assert one.get(f"/api/v1/hints/{hint_id}").status_code == 404
    assert one.get(f"/api/v1/solutions/{solution_id}").status_code == 404
    assert one.get("/files/private/synthetic.txt").status_code == 404
    for suffix in ("files", "hints", "solution", "solves"):
        assert one.get(f"/api/v1/challenges/{ids[1]}/{suffix}").status_code == 404
    assert (
        one.put(f"/api/v1/challenges/{ids[1]}/ratings", json={"value": 1}).status_code
        == 404
    )
    assert (
        one.post(
            "/api/v1/unlocks", json={"type": "hints", "target": hint_id}
        ).status_code
        == 404
    )
    assert (
        one.post(f"/api/v1/locked/challenges/{ids[1]}/artifact", json={}).status_code
        == 404
    )
    assert (
        one.post(f"/api/v1/locked/challenges/{ids[1]}/instance", json={}).status_code
        == 404
    )
    with app.app_context():
        assert Ratings.query.count() == 0
    assert submit(one, ids[0], "first").status_code == 200
    assert (
        one.put(f"/api/v1/challenges/{ids[0]}/ratings", json={"value": 1}).status_code
        == 200
    )


def test_interrupted_transaction_rolls_back_solve_and_key(progression, monkeypatch):
    from CTFd.plugins.kn1ghts import progression as implementation

    app, ids, clients = progression
    one = clients["one"]

    def interrupt(result):
        assert result["data"]["status"] == "correct"
        raise RuntimeError("Synthetic interruption before commit.")

    with monkeypatch.context() as patch:
        patch.setattr(implementation, "finish_attempt", interrupt)
        with pytest.raises(RuntimeError, match="Synthetic interruption"):
            submit(one, ids[0], "retry")
    with app.app_context():
        assert AttemptCommand.query.count() == Solves.query.count() == 0
    assert submit(one, ids[0], "retry").json["data"]["status"] == "correct"
    assert submit(one, ids[0], "retry").json["data"]["status"] == "correct"


def test_locked_personalized_attempt_and_temporary_restriction(progression):
    from datetime import timedelta

    from CTFd.plugins.locked import service
    from CTFd.plugins.locked.models import LockedChallenge
    from tests.kn1ghts.server.test_missions import challenge_ids

    app, _, clients = progression
    one, outsider = (clients[name] for name in ("one", "outsider"))
    with app.app_context():
        challenge = LockedChallenge(
            name="Synthetic personalized stage",
            category="Training",
            description="Fixture",
            value=20,
            type="locked",
            state="visible",
            revision=1,
            manifest={"generator": "forensic-v1"},
        )
        db.session.add(challenge)
        db.session.commit()
        ref = challenge.id
        stages = [ref, *challenge_ids()[:4]]
        alpha = Teams.query.filter_by(name="Alpha").one()
        beta = Teams.query.filter_by(name="Beta").one()
        alpha_flag = service.vault().decrypt(
            service.assignment(alpha, challenge).flag_cipher
        )
        beta_flag = service.vault().decrypt(
            service.assignment(beta, challenge).flag_cipher
        )
        service.restriction(beta.id).until = datetime.utcnow() + timedelta(minutes=2)
        db.session.commit()
    staff = login_as_user(app, name="admin")
    wave = mutate(staff, "/staff/missions", draft(stages, "locked-case")).json["data"]
    assert command(staff, wave, "publish", "locked-publish").status_code == 200
    restricted = submit(outsider, ref, "restricted", beta_flag)
    assert restricted.status_code == 423
    assert restricted.json["data"]["status"] == "restricted"
    response = submit(one, ref, "personalized", alpha_flag)
    assert response.status_code == 200
    assert response.json["data"]["status"] == "correct"
    assert alpha_flag not in response.get_data(as_text=True)
    with app.app_context():
        solve = Solves.query.one()
        assert solve.provided == "[redacted]"
        assert AttemptCommand.query.count() == 1


def test_timed_rate_limit_uses_native_accounting(progression):
    from CTFd.utils import set_config

    app, ids, clients = progression
    with app.app_context():
        set_config("incorrect_submissions_per_min", 1)
    one = clients["one"]
    assert (
        submit(one, ids[0], "first", "synthetic-wrong").json["data"]["status"]
        == "incorrect"
    )
    limited = submit(one, ids[0], "fast")
    assert limited.status_code == 429
    assert int(limited.headers["Retry-After"]) > 0
    assert limited.json["data"]["status"] == "ratelimited"
    with app.app_context():
        assert Solves.query.count() == 0


def test_concurrent_teams_preserve_native_decay(progression):
    app, ids, clients = progression
    if app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite"):
        pytest.skip("Requires MariaDB current reads")
    with app.app_context():
        challenge = Challenges.query.get(ids[0])
        challenge.function = "linear"
        challenge.initial, challenge.value, challenge.minimum, challenge.decay = (
            100,
            100,
            20,
            10,
        )
        db.session.commit()
    barrier = Barrier(2)

    def attempt(name):
        barrier.wait(timeout=10)
        return submit(clients[name], ids[0], f"decay-{name}")

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(attempt, ("one", "outsider")))
    assert [response.status_code for response in responses] == [200, 200]
    assert [response.json["data"]["status"] for response in responses] == [
        "correct",
        "correct",
    ]
    with app.app_context():
        assert Solves.query.count() == 2
        assert Challenges.query.get(ids[0]).value == 90
