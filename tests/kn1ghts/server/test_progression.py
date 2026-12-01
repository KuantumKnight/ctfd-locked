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
    if db_url := app.config["SQLALCHEMY_DATABASE_URI"]:
        if db_url.startswith("sqlite"):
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
