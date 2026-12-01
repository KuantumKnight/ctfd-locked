import base64
from datetime import datetime, timezone

import pytest

from CTFd.models import Flags, Teams, Users, db
from CTFd.plugins.kn1ghts.models import DossierAsset
from tests.helpers import login_as_user, register_user
from tests.kn1ghts.server.test_missions import draft
from tests.kn1ghts.server.test_onboarding import API, mutate, publish
from tests.kn1ghts.server.test_waves import command

PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAACklEQVR4nGNgAAIAAAUAAQozb4gAAAAASUVORK5CYII="


def illustration():
    return {
        "kind": "illustration",
        "label": "Synthetic scan",
        "filename": "scan.png",
        "media_type": "image/png",
        "content_base64": PNG,
    }


@pytest.fixture
def dossier(event_app, tmp_path, monkeypatch):
    app, ids = event_app
    monkeypatch.setattr(
        "CTFd.plugins.kn1ghts.policy.START_AT",
        datetime(2020, 1, 1, tzinfo=timezone.utc),
    )
    staff = login_as_user(app, name="admin")
    rule = publish(app, tmp_path, "Synthetic rules")
    players = []
    for name in ("alpha", "beta"):
        register_user(app, name=name, email=f"{name}@example.test")
        with app.app_context():
            team = Teams(name=name)
            db.session.add(team)
            db.session.flush()
            Users.query.filter_by(name=name).one().team_id = team.id
            db.session.commit()
        player = login_as_user(app, name=name)
        assert mutate(player, "/rules/accept", {"revision_id": rule}).status_code == 200
        players.append(player)
    with app.app_context():
        db.session.add(Flags(challenge_id=ids[0], type="static", content="training"))
        db.session.commit()
    return app, ids, staff, *players


def publish_dossier(staff, ids, sections):
    payload = draft(ids)
    payload["sections"] = sections
    response = mutate(staff, "/staff/missions", payload)
    assert response.status_code == 201
    wave = response.json["data"]
    return wave


def test_section_release_asset_access_and_withdrawal(dossier):
    app, ids, staff, alpha, beta = dossier
    path = API + "/missions/case-one"
    wave = publish_dossier(
        staff,
        ids,
        [
            {
                "heading": "Scan withheld",
                "body": "Private next-stage briefing",
                "release": {"stage": 2, "state": "available"},
                "assets": [illustration()],
            },
            {
                "heading": "Briefing",
                "body": '<script>discard()</script><a href="javascript:void(0)">Read</a> &amp; &lt;img&gt;',
            },
            {
                "heading": "Completion memo",
                "body": "Synthetic debrief",
                "release": {"stage": 1, "state": "solved"},
            },
        ],
    )
    with app.app_context():
        asset = DossierAsset.query.one()
        asset_path = f"{API}/assets/{asset.id}"
    assert alpha.get(asset_path).status_code == 404
    assert "assets" not in alpha.get(path).json["data"]
    result = command(staff, wave, "publish", "release-dossier")
    assert result.status_code == 200
    wave["version"] = result.json["data"]["version"]

    before = alpha.get(path).json["data"]
    assert before["sections"] == [
        {"id": 1, "heading": "Briefing", "body": "Read & img", "asset_ids": []}
    ]
    assert alpha.get(asset_path).status_code == 404
    response = mutate(
        alpha,
        f"/stages/{ids[0]}/attempt",
        {"submission": "training", "command_key": "training"},
    )
    assert response.json["data"]["status"] == "correct"
    after = alpha.get(path).json["data"]
    assert [section["heading"] for section in after["sections"]] == [
        "Scan withheld",
        "Briefing",
        "Completion memo",
    ]
    assert after["progress_revision"] != before["progress_revision"]
    assert after["assets"] == [
        {
            "id": asset.id,
            "kind": "illustration",
            "label": "Synthetic scan",
            "url": asset_path,
        }
    ]
    allowed = alpha.get(asset_path)
    assert allowed.data == base64.b64decode(PNG)
    assert allowed.mimetype == "image/png"
    assert allowed.headers["Cache-Control"] == "no-store"
    assert allowed.headers["X-Content-Type-Options"] == "nosniff"
    assert beta.get(asset_path).status_code == 404
    assert beta.get(path).json["data"] == before
    assert app.test_client().get(asset_path).status_code == 401
    assert command(staff, wave, "withdraw", "withdraw-dossier").status_code == 200
    assert alpha.get(path).status_code == alpha.get(asset_path).status_code == 404


@pytest.mark.parametrize(
    "fields",
    [
        {"release": {"stage": 6, "state": "available"}},
        {"release": {"stage": 1, "state": "future"}},
        {"assets": [{**illustration(), "url": "javascript:void(0)"}]},
        {"assets": [{**illustration(), "media_type": "image/svg+xml"}]},
        {"assets": [{**illustration(), "filename": "../../scan.png"}]},
    ],
)
def test_draft_rejects_unsafe_asset_or_predicate(event_app, fields):
    app, ids = event_app
    staff = login_as_user(app, name="admin")
    payload = draft(ids)
    payload["sections"][0].update(fields)
    response = mutate(staff, "/staff/missions", payload)
    assert response.status_code == 422
    with app.app_context():
        assert DossierAsset.query.count() == 0


def test_revision_refresh_exact_allowlist_and_mode_parity(dossier):
    app, ids, staff, alpha, beta = dossier
    path = API + "/missions/case-one"
    first = draft(ids)
    first["sections"][0]["assets"] = [illustration()]
    wave = mutate(staff, "/staff/missions", first).json["data"]
    with app.app_context():
        stale = DossierAsset.query.one().id

    note = b"private synthetic attachment"
    revised = draft(ids)
    revised.update(expected_version=wave["version"])
    revised["sections"] = [
        {
            "heading": "Body-only sentinel",
            "body": "Released briefing",
            "assets": [
                {
                    "kind": "attachment",
                    "label": "Field notes",
                    "filename": "notes.txt",
                    "media_type": "application/octet-stream",
                    "content_base64": base64.b64encode(note).decode(),
                }
            ],
        },
        {
            "heading": "Second-stage sentinel",
            "body": "Private follow-up",
            "release": {"stage": 2, "state": "available"},
        },
    ]
    update = mutate(staff, f"/staff/missions/{wave['id']}", revised, method="PATCH")
    assert update.status_code == 200
    wave["version"] = update.json["data"]["version"]
    assert alpha.get(path).json["data"] == {
        "state": "sealed",
        "slug": "case-one",
        "title": "Training case",
        "teaser": "A sealed file.",
    }
    assert command(staff, wave, "publish", "new-revision").status_code == 200
    expected = alpha.get(path).json["data"]
    assert set(expected) == {
        "slug",
        "title",
        "state",
        "revision",
        "progress_revision",
        "sections",
        "stages",
        "assets",
    }
    assert expected["revision"] == 2 and expected["progress_revision"] == "0"
    stage = {"ordinal": 1, "state": "available", "challenge_ref": ids[0]}
    assert expected["stages"] == [stage]
    asset = expected["assets"][0]
    assert set(asset) == {"id", "kind", "label", "url"}
    assert asset["id"] != stale and asset["kind"] == "attachment"
    assert expected["sections"] == [
        {
            "id": 1,
            "heading": "Body-only sentinel",
            "body": "Released briefing",
            "asset_ids": [asset["id"]],
        }
    ]
    for client, mode in ((alpha, "native"), (beta, "immersive")):
        assert (
            mutate(client, "/preferences", {"mode": mode}, method="PATCH").status_code
            == 200
        )
        assert client.get(path).json["data"] == expected
        assert client.get(f"{API}/assets/{stale}?revision=1").status_code == 404
        assert client.get(f"{API}/stages/{ids[1]}").status_code == 404
        assert client.get(f"/api/v1/challenges/{ids[1]}").status_code == 404
        assert client.get(f"/files/{asset['id']}").status_code == 404
        assert client.get(f"/kn1ghts/static/{asset['id']}").status_code == 404
        assert client.get(API + "/missions").json["data"] == {
            "items": [
                {"slug": "case-one", "title": revised["title"], "state": "released"}
            ],
            "next_cursor": None,
        }
        shell = client.get("/kn1ghts/#missions/case-one")
        assert shell.cache_control.no_store
        for sentinel in ("Body-only sentinel", "Second-stage sentinel", asset["id"]):
            assert sentinel.encode() not in shell.data
        response = client.get(asset["url"])
        assert response.data == note
        assert response.cache_control.no_store
        assert (
            response.headers["Content-Disposition"] == "attachment; filename=notes.txt"
        )
    assert app.test_client().get(path).status_code == 401


def test_dossier_session_expires_and_feature_flag_disables_delivery(
    dossier, monkeypatch
):
    from datetime import timedelta

    from freezegun import freeze_time

    from tests.helpers import create_ctfd, destroy_ctfd

    app, ids, staff, _, _ = dossier
    wave = publish_dossier(
        staff, ids, [{**draft(ids)["sections"][0], "assets": [illustration()]}]
    )
    assert command(staff, wave, "publish", "session-dossier").status_code == 200
    path = API + "/missions/case-one"
    now = datetime.now(timezone.utc)
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(seconds=30)
    with freeze_time(now):
        client = login_as_user(app, name="alpha")
        asset = client.get(path).json["data"]["assets"][0]["url"]
    with freeze_time(now + timedelta(seconds=31)):
        for url in (asset, path):
            response = client.get(url)
            assert response.status_code == 401 and response.cache_control.no_store

    monkeypatch.setenv("KN1GHTS_ENABLED", "false")
    disabled = create_ctfd(enable_plugins=True)
    try:
        assert disabled.test_client().get(asset).status_code == 404
        assert disabled.test_client().get(path).status_code == 404
        assert disabled.test_client().get("/login").status_code == 200
    finally:
        destroy_ctfd(disabled)
