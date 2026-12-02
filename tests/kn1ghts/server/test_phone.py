from datetime import datetime, timedelta, timezone

import pytest
from freezegun import freeze_time

from CTFd.models import Awards, Teams, Users, db
from CTFd.utils import set_config
from tests.helpers import login_as_user, register_user
from tests.kn1ghts.server.test_onboarding import API, mutate, publish


@pytest.fixture
def phone(event_app, tmp_path):
    app, _ = event_app
    revision = publish(app, tmp_path, "Synthetic rules")
    with app.app_context():
        db.session.add_all(
            [Teams(name="Alpha"), Teams(name="Beta"), Teams(name="Gamma")]
        )
        db.session.commit()
    clients = {}
    for name, team in (
        ("alpha", "Alpha"),
        ("beta", "Beta"),
        ("mate", None),
        ("third", None),
    ):
        register_user(app, name=name, email=f"{name}-private@example.test")
        if team:
            with app.app_context():
                Users.query.filter_by(name=name).one().team_id = (
                    Teams.query.filter_by(name=team).one().id
                )
                db.session.commit()
        clients[name] = login_as_user(app, name=name)
    return app, clients, revision


def enroll(app, clients, revision, *names):
    for name in names:
        assert (
            mutate(
                clients[name], "/rules/accept", {"revision_id": revision}
            ).status_code
            == 200
        )


def test_occupied_slots_follow_membership_and_visibility(phone):
    app, clients, revision = phone
    path = API + "/team"
    alpha = clients["alpha"]
    assert app.test_client().get(path).status_code == 401
    assert alpha.get(path).json["error"]["code"] == "rules_required"
    enroll(app, clients, revision, "alpha")
    with app.app_context():
        team = Teams.query.filter_by(name="Alpha").one().id
        identities = {user.name: user.id for user in Users.query.all()}
    for names, addition in (
        (["alpha"], None),
        (["alpha", "third"], "third"),
        (["alpha", "mate", "third"], "mate"),
    ):
        if addition:
            with app.app_context():
                Users.query.filter_by(name=addition).one().team_id = team
                db.session.commit()
        response = alpha.get(path)
        assert response.cache_control.no_store
        assert response.json["data"] == {
            "name": "Alpha",
            "members": [
                {"slot": slot, "name": name, "link": f"/users/{identities[name]}"}
                for slot, name in enumerate(names, 1)
            ],
        }
    assert (
        mutate(alpha, "/preferences", {"mode": "native"}, method="PATCH").status_code
        == 200
    )
    assert len(alpha.get(path).json["data"]["members"]) == 3
    with app.app_context():
        Users.query.filter_by(name="mate").one().team_id = None
        set_config("account_visibility", "admins")
        db.session.commit()
    assert alpha.get(path).json["data"]["members"] == [
        {"slot": 1, "name": "alpha", "link": None},
        {"slot": 2, "name": "third", "link": None},
    ]


def test_directory_limits_freeze_and_session_expiry(phone):
    app, clients, revision = phone
    enroll(app, clients, revision, "alpha")
    alpha = clients["alpha"]
    now = datetime.now(timezone.utc)
    with app.app_context():
        beta = Teams.query.filter_by(name="Beta").one()
        db.session.add_all(
            [
                Awards(
                    name="Earlier",
                    value=10,
                    team_id=beta.id,
                    date=(now - timedelta(hours=2)).replace(tzinfo=None),
                ),
                Awards(
                    name="Later",
                    value=20,
                    team_id=beta.id,
                    date=now.replace(tzinfo=None),
                ),
                Teams(name="Hidden", hidden=True),
                Teams(name="Banned", banned=True),
            ]
        )
        set_config("freeze", int((now - timedelta(hours=1)).timestamp()))
        db.session.commit()
    url = API + "/teams"
    page = alpha.get(url + "?limit=1").json["data"]
    assert page["items"] == [{"name": "Beta", "rank": 1, "score": 10}]
    assert alpha.get(url + "?limit=1&cursor=" + page["next_cursor"]).json["data"] == {
        "items": [{"name": "Gamma", "rank": None, "score": 0}],
        "next_cursor": None,
    }
    for params in ("limit=51", "limit=0", "cursor=-1", "cursor=9999999999999"):
        assert alpha.get(url + "?" + params).status_code == 422
    with app.app_context():
        set_config("score_visibility", "hidden")
    assert alpha.get(url).status_code == 403
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(seconds=30)
    with freeze_time(now):
        renewed = login_as_user(app, name="alpha")
        assert renewed.get(API + "/team").status_code == 200
    with freeze_time(now + timedelta(seconds=31)):
        assert renewed.get(API + "/team").status_code == 401
