import base64
import hashlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier

from CTFd.models import Flags, Solves, Teams, Users, db
from CTFd.plugins.kn1ghts.authors import get_draft
from CTFd.plugins.kn1ghts.models import (
    ActiveStage,
    AuthorAudit,
    AuthorDraft,
    DossierAsset,
    MissionRevision,
    WaveCommand,
    WavePublication,
)
from CTFd.plugins.kn1ghts.waves import process_due
from CTFd.plugins.locked.models import Artifact, Assignment, Instance
from tests.helpers import login_as_user, register_user
from tests.kn1ghts.server.test_missions import challenge_ids, draft
from tests.kn1ghts.server.test_onboarding import API, mutate, publish
from tests.kn1ghts.server.test_progression import submit
from tests.kn1ghts.server.test_waves import command


def response_data(response, status=200):
    assert response.status_code == status, response.json
    assert response.cache_control.no_store
    return response.json["data"]


def account(app, name, team_id=None):
    register_user(app, name=name, email=f"{name}@example.test")
    with app.app_context():
        user = Users.query.filter_by(name=name).one()
        user.team_id = team_id
        db.session.commit()
        return user.id, login_as_user(app, name=name)


def grant(staff, user_id, ids, enabled=True):
    return response_data(
        mutate(
            staff,
            f"/staff/authors/{user_id}/grant",
            {"challenge_ids": ids, "enabled": enabled, "reason": "Synthetic scope."},
        )
    )


def manifest(ids, *, asset=False):
    data = draft(ids)
    del data["slug"]
    data["scene"] = {"body": "Synthetic scene.", "exit": "dossier"}
    if asset:
        content = b"Synthetic evidence.\n"
        data["sections"][0]["assets"] = [
            {
                "kind": "attachment",
                "label": "Synthetic evidence",
                "filename": "training.txt",
                "media_type": "application/octet-stream",
                "content_base64": base64.b64encode(content).decode(),
                "sha256": hashlib.sha256(content).hexdigest(),
                "source": "Training fixture",
                "source_url": "https://example.com/training",
                "license": "Synthetic",
            }
        ]
    return data


def save(author, row, data, status=200):
    return response_data(
        mutate(
            author,
            f"/author/drafts/{row['id']}",
            {"expected_version": row["version"], "manifest": data},
            method="PATCH",
        ),
        status,
    )


def submit_draft(author, row):
    return response_data(
        mutate(
            author,
            f"/author/drafts/{row['id']}/submit",
            {"expected_version": row["version"]},
        )
    )


def create(author, slug):
    return response_data(mutate(author, "/author/drafts", {"slug": slug}), 201)


def review(staff, row, action, **extra):
    return mutate(
        staff,
        f"/staff/author-drafts/{row['id']}/command",
        {
            "action": action,
            "expected_version": row["version"],
            "reason": "Synthetic review.",
            **extra,
        },
    )


def approve(staff, row, wave=None):
    fields = (
        {"wave_id": wave["wave_id"], "expected_wave_version": wave["wave_version"]}
        if wave
        else {"wave_id": None}
    )
    return response_data(review(staff, row, "approve", **fields))


def test_author_scopes_previews_and_manifest_validation(event_app):
    app, ids = event_app
    staff = login_as_user(app, name="admin")
    first_id, first = account(app, "first")
    other_id, other = account(app, "other")
    _, participant = account(app, "participant")
    grant(staff, first_id, ids)
    grant(staff, other_id, [])
    assert app.test_client().get(API + "/author/drafts").status_code == 401
    denied = participant.get(API + "/author/drafts")
    assert denied.status_code == 403
    assert denied.json["error"]["code"] == "forbidden"
    assert denied.cache_control.no_store
    assert staff.get(API + "/author/drafts").status_code == 403
    one = create(first, "training-file")
    create(first, "another-file")
    create(other, "training-file")
    assert len(response_data(first.get(API + "/author/drafts"))["items"]) == 2
    assert len(response_data(other.get(API + "/author/drafts"))["items"]) == 1
    path = f"/author/drafts/{one['id']}"
    denied = other.get(API + path)
    assert denied.status_code == 404
    assert denied.json["error"]["code"] == "not_found"
    assert denied.cache_control.no_store
    assert (
        mutate(
            other,
            path,
            {"expected_version": 1, "manifest": manifest(ids)},
            method="PATCH",
        ).status_code
        == 404
    )
    assert first.get(API + f"/staff/author-drafts/{one['id']}").status_code == 403
    assert staff.get(API + f"/staff/author-drafts/{one['id']}").status_code == 404
    assert mutate(first, "/staff/waves/1/command", {}).status_code == 403

    invalid = (
        (manifest(ids[:4]), "stages"),
        (manifest(ids[:-1] + ids[:1]), "stages.4.challenge_id"),
        (manifest(ids[:-1] + [9999]), "stages.4.challenge_id"),
        ({**manifest(ids), "scene": {"body": "Missing exit"}}, "scene"),
        ({**manifest(ids), "title": "&lt;script&gt;"}, "title"),
    )
    for data, field in invalid:
        result = mutate(first, "/author/validate", {"manifest": data})
        assert result.status_code == 422
        assert result.json["error"]["details"][0]["path"] == field
    for field, value, code in (
        ("sha256", "0" * 64, "digest_mismatch"),
        ("source_url", "https://example.com@private.internal/path", "unsafe_url"),
        ("media_type", "image/svg+xml", "invalid_asset"),
        ("filename", "training.html", "invalid_asset"),
    ):
        data = manifest(ids, asset=True)
        data["sections"][0]["assets"][0][field] = value
        result = mutate(first, "/author/validate", {"manifest": data})
        assert result.status_code == 422
        assert result.json["error"]["details"][0]["code"] == code

    data = manifest(ids, asset=True)
    data["sections"].append(
        {
            "heading": "Locked",
            "body": "Later dossier content.",
            "release": {"stage": 2, "state": "available"},
        }
    )
    one = save(first, one, data)
    one = submit_draft(first, one)
    assert review(first, one, "approve", wave_id=None).status_code == 403
    assert (
        mutate(
            first,
            path,
            {"expected_version": one["version"], "manifest": data},
            method="PATCH",
        ).status_code
        == 409
    )
    previews = {
        persona: response_data(first.get(API + path + f"/preview?persona={persona}"))
        for persona in ("anonymous", "sealed", "eligible")
    }
    assert previews["anonymous"]["mission"] is None
    assert set(previews["sealed"]["mission"]) == {"slug", "state", "title", "teaser"}
    eligible = previews["eligible"]["mission"]
    assert eligible["stages"] == [{"ordinal": 1, "state": "available"}]
    assert eligible["sections"] == [
        {"id": 1, "heading": "Training", "body": "Synthetic briefing.", "asset_ids": []}
    ]
    assert previews["eligible"]["scene"]["exit"] == "dossier"
    assert participant.get(API + path + "/preview?persona=eligible").status_code == 403
    with app.app_context():
        assert all(
            model.query.count() == 0
            for model in (
                MissionRevision,
                ActiveStage,
                DossierAsset,
                Solves,
                Assignment,
                Artifact,
                Instance,
            )
        )
    rejected = response_data(review(staff, one, "reject"))
    assert rejected["state"] == "rejected"
    save(first, rejected, data)
    grant(staff, first_id, [], enabled=False)
    assert first.get(API + path).status_code == 403


def test_concurrent_and_stale_draft_updates(event_app):
    app, ids = event_app
    staff = login_as_user(app, name="admin")
    user_id, author = account(app, "concurrent")
    grant(staff, user_id, ids)
    row = create(author, "parallel")
    one, two = (login_as_user(app, name="concurrent") for _ in range(2))
    barrier = Barrier(2)

    def update(client):
        barrier.wait(timeout=10)
        return mutate(
            client,
            f"/author/drafts/{row['id']}",
            {"expected_version": row["version"], "manifest": manifest(ids)},
            method="PATCH",
        ).status_code

    if app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite"):
        save(one, row, manifest(ids))
        stale = mutate(
            two,
            f"/author/drafts/{row['id']}",
            {"expected_version": row["version"], "manifest": manifest(ids)},
            method="PATCH",
        )
        assert stale.status_code == 409
    else:
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(pool.map(update, (one, two))) == [200, 409]
    with app.app_context():
        assert (
            AuthorAudit.query.filter_by(draft_id=row["id"], action="save").count() == 1
        )

    if not app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite"):
        with app.app_context():
            snapshot = db.session.get(AuthorDraft, row["id"])
            changed = {**manifest(ids), "title": "Current locked draft"}
            with ThreadPoolExecutor(max_workers=1) as pool:
                updated = pool.submit(
                    save, two, {"id": row["id"], "version": snapshot.version}, changed
                ).result(timeout=15)
            locked = get_draft(row["id"], user_id, lock=True)
            assert locked.version == updated["version"]
            assert locked.manifest["title"] == changed["title"]


def test_operator_publication_live_impact_withdrawal_and_rollback(
    event_app, monkeypatch, tmp_path
):
    app, ids = event_app
    monkeypatch.setattr(
        "CTFd.plugins.kn1ghts.policy.START_AT",
        datetime(2020, 1, 1, tzinfo=timezone.utc),
    )
    staff = login_as_user(app, name="admin")
    with app.app_context():
        second_ids = challenge_ids()
        team = Teams(name="Training team")
        db.session.add(team)
        db.session.add(
            Flags(challenge_id=ids[0], type="static", content="synthetic-answer-0")
        )
        db.session.commit()
        team_id = team.id
    first_id, first = account(app, "author-a")
    second_id, second = account(app, "author-b")
    _, player = account(app, "player", team_id)
    rules = publish(app, tmp_path, "Synthetic rules.")
    response_data(mutate(player, "/rules/accept", {"revision_id": rules}))
    grant(staff, first_id, ids)
    grant(staff, second_id, second_ids)

    one = approve(
        staff,
        submit_draft(
            first, save(first, create(first, "first-case"), manifest(ids, asset=True))
        ),
    )
    two = approve(
        staff,
        submit_draft(
            second, save(second, create(second, "second-case"), manifest(second_ids))
        ),
        one,
    )
    old_revision = one["revision_id"]
    mission_url = API + "/missions/first-case"
    assert player.get(mission_url).status_code == 404
    assert (
        mutate(
            staff, f"/staff/missions/{one['mission_id']}", {}, method="PATCH"
        ).status_code
        == 409
    )

    clock = datetime.utcnow()
    monkeypatch.setattr("CTFd.plugins.kn1ghts.waves.now_utc", lambda: clock)
    due = (clock + timedelta(seconds=1)).isoformat() + "Z"
    response_data(
        command(
            staff,
            {"wave_id": two["wave_id"], "version": two["wave_version"]},
            "schedule",
            "author-wave",
            due_at=due,
        )
    )
    assert response_data(player.get(mission_url))["state"] == "sealed"
    clock += timedelta(seconds=2)
    with app.app_context():
        process_due()
        process_due()
        assert WavePublication.query.one().status == "done"
        assert WaveCommand.query.filter_by(action="publish").count() == 1
    # The event policy uses the actual clock. Move the deterministic scheduled boundary behind it.
    from CTFd.plugins.kn1ghts.models import Wave

    with app.app_context():
        wave = db.session.get(Wave, one["wave_id"])
        wave.due_at = wave.published_at = datetime.utcnow() - timedelta(seconds=1)
        db.session.commit()
    initial = response_data(player.get(mission_url))
    old_asset = initial["assets"][0]["url"]
    assert player.get(old_asset).data == b"Synthetic evidence.\n"
    assert response_data(submit(player, ids[0], "author-first"))["status"] == "correct"

    one = response_data(staff.get(API + f"/staff/author-drafts/{one['id']}"))
    changed = {**manifest(ids), "title": "Revised training dossier"}
    one = approve(staff, submit_draft(first, save(first, one, changed)), one)
    assert response_data(player.get(mission_url))["title"] == initial["title"]
    impact_url = API + f"/staff/author-drafts/{one['id']}/impact"
    report = response_data(staff.get(impact_url + f"?revision_id={one['revision_id']}"))
    assert report == {
        "active_revision_id": old_revision,
        "revision_id": one["revision_id"],
        "accepted_solves": 1,
        "stage_order_preserved": True,
    }
    assert (
        review(
            staff,
            one,
            "activate",
            revision_id=one["revision_id"],
            expected_wave_version=one["wave_version"] - 1,
        ).status_code
        == 409
    )
    one = response_data(
        review(
            staff,
            one,
            "activate",
            revision_id=one["revision_id"],
            expected_wave_version=one["wave_version"],
        )
    )
    assert response_data(player.get(mission_url))["title"] == changed["title"]
    assert player.get(old_asset).status_code == 404

    reordered = manifest(list(reversed(ids)))
    one = approve(staff, submit_draft(first, save(first, one, reordered)), one)
    assert not response_data(
        staff.get(impact_url + f"?revision_id={one['revision_id']}")
    )["stage_order_preserved"]
    assert (
        review(
            staff,
            one,
            "activate",
            revision_id=one["revision_id"],
            expected_wave_version=one["wave_version"],
        ).status_code
        == 409
    )

    one = response_data(
        review(staff, one, "withdraw", expected_wave_version=one["wave_version"])
    )
    assert player.get(mission_url).status_code == 404
    assert player.get(old_asset).status_code == 404
    assert player.get(API + f"/stages/{ids[0]}").status_code == 404
    assert (
        response_data(player.get(API + "/missions/second-case"))["state"] == "released"
    )
    one = response_data(
        review(
            staff,
            one,
            "rollback",
            revision_id=old_revision,
            expected_wave_version=one["wave_version"],
        )
    )
    assert [item["action"] for item in one["history"]][-2:] == ["withdraw", "rollback"]
    assert one["active_revision_id"] == old_revision
    restored = response_data(player.get(mission_url))
    assert [item["state"] for item in restored["stages"]] == ["solved", "available"]
    assert player.get(old_asset).status_code == 200
    assert (
        response_data(submit(player, ids[0], "after-rollback"))["status"]
        == "already_solved"
    )
    with app.app_context():
        assert Solves.query.count() == 1
        assert ActiveStage.query.count() == 10


def test_publication_revalidates_immutable_asset_bytes(event_app):
    app, ids = event_app
    staff = login_as_user(app, name="admin")
    author_id, author = account(app, "asset-author")
    grant(staff, author_id, ids)
    row = create(author, "asset-case")
    row = approve(
        staff, submit_draft(author, save(author, row, manifest(ids, asset=True)))
    )
    with app.app_context():
        stored = DossierAsset.query.one()
        assert (
            stored.manifest_metadata["sha256"]
            == hashlib.sha256(stored.content).hexdigest()
        )
        stored.content = b"Changed outside the authoring workflow."
        db.session.commit()
    wave = {"wave_id": row["wave_id"], "version": row["wave_version"]}
    assert command(staff, wave, "publish", "bad-digest").status_code == 409
    with app.app_context():
        assert MissionRevision.query.one().published_at is None
        assert ActiveStage.query.count() == 0
