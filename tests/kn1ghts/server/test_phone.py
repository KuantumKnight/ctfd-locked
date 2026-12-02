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


def announcement(key, **changes):
    return {
        "command_key": key,
        "audience": "all",
        "severity": "info",
        "title": "Synthetic briefing",
        "body": "Check the updates.",
        **changes,
    }


def test_announcements_audience_schedule_reads_and_replacements(phone, monkeypatch):
    from CTFd.plugins.kn1ghts.models import AnnouncementRead, AnnouncementRevision
    from CTFd.plugins.locked.models import Event

    app, clients, revision = phone
    alpha, beta = (clients[name] for name in ("alpha", "beta"))
    path = API + "/announcements"
    staff = login_as_user(app, name="admin")
    now = [datetime(2030, 1, 1)]
    monkeypatch.setattr("CTFd.plugins.kn1ghts.announcements.clock", lambda: now[0])

    def reject_stream(*args, **kwargs):
        pytest.fail("Announcement content must stay out of the global event stream")

    monkeypatch.setattr(app.events_manager, "publish", reject_stream)
    assert app.test_client().get(path).status_code == 401
    assert alpha.get(path).json["error"]["code"] == "rules_required"
    assert mutate(alpha, "/staff/announcements", announcement("bad")).status_code == 403
    enroll(app, clients, revision, "alpha", "beta")
    with app.app_context():
        team_id = Teams.query.filter_by(name="Alpha").one().id
    scheduled = announcement(
        "targeted",
        audience="team",
        team_id=team_id,
        published_at="2030-01-01T05:31:00+05:30",
        expires_at="2030-01-01T00:02:00Z",
        severity="warning",
        body='<script>discard()</script><a href="javascript:void(0)">Private marker</a>',
        link="/kn1ghts/#missions/secret-fixture",
    )
    future = mutate(staff, "/staff/announcements", scheduled)
    assert future.status_code == 201
    record = future.json["data"]
    assert record["state"] == "scheduled"
    assert record["published_at"] == "2030-01-01T00:01:00Z"
    assert alpha.get(path).json["data"]["unread_count"] == 0
    assert beta.get(path).json["data"]["items"] == []
    now[0] += timedelta(minutes=1)
    assert alpha.get(path).json["data"] == {
        "items": [
            {
                "id": record["id"],
                "revision": 1,
                "title": "Synthetic briefing",
                "body": "Private marker",
                "severity": "warning",
                "published_at": "2030-01-01T00:01:00Z",
                "expires_at": "2030-01-01T00:02:00Z",
                "read": False,
            }
        ],
        "unread_count": 1,
        "next_cursor": None,
    }
    read_route = f"/announcements/{record['id']}/read"
    assert mutate(beta, read_route, {"revision": 1}).status_code == 404
    assert mutate(alpha, read_route, {"revision": 1}).json["data"] == {
        "read": True,
        "unread_count": 0,
    }
    assert mutate(alpha, read_route, {"revision": 1}).status_code == 200
    with app.app_context():
        assert AnnouncementRead.query.count() == 1
    restored = login_as_user(app, name="alpha")
    assert (
        mutate(restored, "/preferences", {"mode": "native"}, method="PATCH").status_code
        == 200
    )
    assert restored.get(path).json["data"]["items"][0]["read"] is True
    assert restored.get(path).cache_control.no_store
    assert beta.get(path).json["data"]["unread_count"] == 0
    now[0] += timedelta(minutes=1)
    assert alpha.get(path).json["data"]["items"] == []
    assert mutate(alpha, read_route, {"revision": 1}).status_code == 404
    revised = announcement(
        "replacement",
        announcement_id=record["id"],
        expected_revision=1,
        link="/challenges",
    )
    assert mutate(staff, "/staff/announcements", revised).json["data"]["revision"] == 2
    assert beta.get(path).json["data"]["items"][0]["link"] == "/challenges"
    assert beta.get(path).json["data"]["unread_count"] == 1
    assert mutate(alpha, read_route, {"revision": 1}).status_code == 404
    assert mutate(staff, "/staff/announcements", revised).json["data"]["revision"] == 2
    assert (
        mutate(
            staff, "/staff/announcements", {**revised, "body": "Different retry"}
        ).status_code
        == 409
    )
    scheduled_replacement = announcement(
        "private-replacement",
        announcement_id=record["id"],
        expected_revision=2,
        audience="team",
        team_id=team_id,
        published_at="2030-01-01T00:03:00Z",
        expires_at="2030-01-01T00:04:00Z",
    )
    assert (
        mutate(staff, "/staff/announcements", scheduled_replacement).status_code == 201
    )
    assert beta.get(path).json["data"]["items"][0]["revision"] == 2
    now[0] += timedelta(minutes=1)
    assert alpha.get(path).json["data"]["items"][0]["revision"] == 3
    assert beta.get(path).json["data"]["items"] == []
    now[0] += timedelta(minutes=1)
    assert (
        alpha.get(path).json["data"]["items"]
        == beta.get(path).json["data"]["items"]
        == []
    )
    with app.app_context():
        assert (
            AnnouncementRevision.query.count()
            == Event.query.filter_by(kind="announcement.published").count()
            == 3
        )


def test_inbox_pagination_validation_and_membership_change(phone):
    app, clients, revision = phone
    staff, alpha = login_as_user(app, name="admin"), clients["alpha"]
    enroll(app, clients, revision, "alpha")
    with app.app_context():
        alpha_team = Teams.query.filter_by(name="Alpha").one().id
        beta_team = Teams.query.filter_by(name="Beta").one().id
    route = "/staff/announcements"
    for fields in (
        {"link": "javascript:void(0)"},
        {"link": "//example.test"},
        {"link": "/files/private"},
        {"published_at": "2030-01-01T00:00:00"},
        {"severity": "unexpected"},
        {"audience": "team", "team_id": 99999},
        {"body": "<script>discard()</script>"},
    ):
        assert mutate(staff, route, announcement("unsafe", **fields)).status_code == 422
    public = mutate(staff, route, announcement("public")).json["data"]
    private = mutate(
        staff, route, announcement("private", audience="team", team_id=alpha_team)
    ).json["data"]
    path = API + "/announcements?limit=1"
    page = alpha.get(path).json["data"]
    assert [item["id"] for item in page["items"]] == [private["id"]]
    assert page["unread_count"] == 2
    assert (
        alpha.get(path + "&cursor=" + page["next_cursor"]).json["data"]["items"][0][
            "id"
        ]
        == public["id"]
    )
    with app.app_context():
        Users.query.filter_by(name="alpha").one().team_id = beta_team
        db.session.commit()
    assert alpha.get(path).json["data"]["unread_count"] == 1
    assert (
        mutate(
            alpha, f"/announcements/{private['id']}/read", {"revision": 1}
        ).status_code
        == 404
    )


def test_concurrent_publication_and_acknowledgement(phone):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from CTFd.plugins.kn1ghts.models import AnnouncementRead, AnnouncementRevision

    app, clients, revision = phone
    if app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite"):
        pytest.skip("MariaDB transaction regression")
    enroll(app, clients, revision, "alpha")
    staff = [login_as_user(app, name="admin") for _ in range(2)]
    participant = [login_as_user(app, name="alpha") for _ in range(2)]

    def race(clients, path, bodies):
        barrier = Barrier(2)

        def send(client_body):
            client, body = client_body
            barrier.wait(timeout=5)
            return mutate(client, path if isinstance(path, str) else path[client], body)

        with ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(send, zip(clients, bodies)))

    route = "/staff/announcements"
    same = announcement("same-create")
    results = race(staff, route, [same, same])
    assert [item.status_code for item in results] == [201, 201]
    identity = results[0].json["data"]["id"]
    assert results[1].json["data"]["id"] == identity
    results = race(
        staff,
        route,
        [
            announcement(
                f"competing-{index}", announcement_id=identity, expected_revision=1
            )
            for index in range(2)
        ],
    )
    assert sorted(item.status_code for item in results) == [201, 409]
    results = race(
        participant, f"/announcements/{identity}/read", [{"revision": 2}] * 2
    )
    assert [item.status_code for item in results] == [200, 200]
    other_ids = [
        mutate(staff[0], route, announcement(f"distinct-{index}")).json["data"]["id"]
        for index in range(2)
    ]
    paths = {
        client: f"/announcements/{item}/read"
        for client, item in zip(participant, other_ids)
    }
    results = race(participant, paths, [{"revision": 1}] * 2)
    assert [item.status_code for item in results] == [200, 200]
    with app.app_context():
        assert AnnouncementRevision.query.count() == 4
        assert AnnouncementRead.query.count() == 3
