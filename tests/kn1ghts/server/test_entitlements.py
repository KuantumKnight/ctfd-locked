from datetime import datetime, timezone

from CTFd.models import Hints, Teams, Users, db
from tests.helpers import login_as_user, register_user
from tests.kn1ghts.server.test_missions import draft
from tests.kn1ghts.server.test_onboarding import API, mutate, publish
from tests.kn1ghts.server.test_waves import command


def test_publication_projection_and_native_denial_matrix(
    event_app, tmp_path, monkeypatch
):
    app, ids = event_app
    clock_gate = "CTFd.plugins.kn1ghts.policy.START_AT"
    monkeypatch.setattr(clock_gate, datetime(2099, 1, 1, tzinfo=timezone.utc))
    staff = login_as_user(app, name="admin")
    for name in ("alpha", "beta"):
        register_user(app, name=name, email=f"{name}@example.test")
        with app.app_context():
            team = Teams(name=name)
            db.session.add(team)
            db.session.flush()
            Users.query.filter_by(name=name).one().team_id = team.id
            db.session.commit()
    alpha, beta = (login_as_user(app, name=name) for name in ("alpha", "beta"))
    rules = publish(app, tmp_path, "Respect your fellow participants.")
    assert mutate(alpha, "/rules/accept", {"revision_id": rules}).status_code == 200
    with app.app_context():
        hint = Hints(
            challenge_id=ids[1], title="Private next-stage hint", content="Unreleased"
        )
        db.session.add(hint)
        db.session.commit()
        hint_id = hint.id

    wave = mutate(staff, "/staff/missions", draft(ids)).json["data"]
    private = draft(ids, "undiscoverable")
    del private["public_teaser"]
    assert mutate(staff, "/staff/missions", private).status_code == 201
    assert (
        mutate(alpha, f"/staff/waves/{wave['wave_id']}/command", {}).status_code == 403
    )

    path = API + "/missions/case-one"
    sealed = {
        "slug": "case-one",
        "title": "Training case",
        "teaser": "A sealed file.",
        "state": "sealed",
    }
    assert app.test_client().get(path).status_code == 401
    assert beta.get(path).status_code == 404
    assert beta.get(API + "/missions").json["error"]["code"] == "rules_required"
    assert alpha.get(API + "/missions").json["data"] == {
        "items": [sealed],
        "next_cursor": None,
    }
    assert alpha.get(path).json["data"] == sealed
    wave_row = staff.get(f"{API}/staff/waves/{wave['wave_id']}").json["data"]
    assert wave_row["status"] == "draft"
    assert wave_row["allowed_actions"] == ["schedule", "publish"]
    preview = f"{API}/staff/preview?revision_id={wave_row['active_revision_id']}&persona=team-a"
    assert alpha.get(preview).status_code == 403
    assert staff.get(preview).json["data"] == {"items": [sealed]}

    assert alpha.get(f"/api/v1/challenges/{ids[0]}").status_code == 404
    result = command(staff, wave, "publish", "release")
    assert result.status_code == 200
    assert alpha.get(path).json["data"] == sealed

    monkeypatch.setattr(clock_gate, datetime(2020, 1, 1, tzinfo=timezone.utc))
    assert alpha.get(path).json["data"] == {
        "slug": "case-one",
        "title": "Private training dossier",
        "state": "released",
        "revision": 1,
        "progress_revision": "0",
        "sections": [
            {
                "id": 1,
                "heading": "Training",
                "body": "Synthetic briefing.",
                "asset_ids": [],
            }
        ],
        "stages": [{"ordinal": 1, "state": "available", "challenge_ref": ids[0]}],
    }
    assert alpha.get(path).cache_control.no_store
    assert [row["id"] for row in alpha.get("/api/v1/challenges").json["data"]] == ids[
        :1
    ]
    assert (
        alpha.get("/api/v1/challenges?q=Synthetic+stage+1&field=name").json["data"]
        == []
    )
    assert alpha.get(f"/api/v1/challenges/{ids[1]}").status_code == 404
    assert alpha.get(f"/api/v1/hints/{hint_id}").status_code == 404
    assert (
        alpha.post(
            "/api/v1/unlocks", json={"type": "hints", "target": hint_id}
        ).status_code
        == 404
    )
    assert (
        alpha.post(
            "/api/v1/challenges/attempt",
            json={"challenge_id": ids[1], "submission": "synthetic"},
        ).status_code
        == 404
    )
    wave["version"] = result.json["data"]["version"]
    assert command(staff, wave, "withdraw", "withdraw").status_code == 200
    assert alpha.get(path).status_code == 404
    assert alpha.get(f"/api/v1/challenges/{ids[0]}").status_code == 404
