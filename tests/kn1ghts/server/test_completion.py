from CTFd.models import Solves, Users, db
from CTFd.plugins.kn1ghts.models import CompletionPolicy
from CTFd.plugins.locked.models import Event
from tests.helpers import login_as_user
from tests.kn1ghts.server.test_missions import challenge_ids, draft
from tests.kn1ghts.server.test_onboarding import API, mutate
from tests.kn1ghts.server.test_waves import command

pytest_plugins = ["tests.kn1ghts.server.test_progression"]


def result(response, status=200):
    assert response.status_code == status, response.get_data(as_text=True)[:500]
    return response.json["data"]


def designate(staff, version, missions, gate=True):
    return mutate(
        staff,
        "/staff/completion",
        {
            "expected_version": version,
            "missions": [
                {"mission_id": mission_id, "revision": revision}
                for mission_id, revision in missions
            ],
            "final_release": gate,
            "scene": {"body": "Synthetic scene.", "exit": "standings"},
            "reason": "Reviewed synthetic completion requirements.",
        },
    )


def seed_solves(app, name, ids):
    with app.app_context():
        user = Users.query.filter_by(name=name).one()
        db.session.add_all(
            [
                Solves(user_id=user.id, team_id=user.team_id, challenge_id=challenge_id)
                for challenge_id in ids
            ]
        )
        db.session.commit()


def test_required_revisions_gate_and_outro_parity(progression):
    app, ids, clients = progression
    staff = login_as_user(app, name="admin")
    player, mate, outsider = (clients[name] for name in ("one", "mate", "outsider"))
    with app.app_context():
        from CTFd.plugins.kn1ghts.models import Mission

        first = Mission.query.filter_by(slug="case-one").one().id
        future_ids = challenge_ids()
    second = result(
        mutate(staff, "/staff/missions", draft(future_ids, "future-case")), 201
    )
    second_id = second["id"]
    assert designate(player, 0, [(first, 1)]).status_code == 403
    assert designate(staff, 0, [], True).status_code == 422
    result(designate(staff, 0, [(first, 1)], False))
    seed_solves(app, "one", ids)
    assert not result(player.get(API + "/completion"))["eligible"]
    result(designate(staff, 1, [(first, 1), (second_id, 1)]))
    pending = result(player.get(API + "/completion"))
    assert not pending["eligible"] and pending["scene"] is None
    assert [row["slug"] for row in pending["completed_missions"]] == ["case-one"]
    assert "future-case" not in str(pending)
    assert result(mate.get(API + "/completion")) == pending
    assert result(outsider.get(API + "/completion"))["completed_count"] == 0
    assert (
        mutate(
            player, "/completion", {"action": "skip", "expected_version": 2}
        ).status_code
        == 403
    )

    revised = draft(future_ids, "future-case")
    revised["expected_version"] = second["version"]
    second = result(
        mutate(staff, f"/staff/missions/{second_id}", revised, method="PATCH")
    )
    published = result(command(staff, second, "publish", "publish-future"))
    seed_solves(app, "one", future_ids[:-1])
    result(designate(staff, 2, [(first, 1), (second_id, 2)]))
    assert not result(player.get(API + "/completion"))["eligible"]
    seed_solves(app, "one", future_ids[-1:])
    result(designate(staff, 3, [(first, 1), (second_id, 1)]))
    assert not result(player.get(API + "/completion"))["eligible"]
    result(designate(staff, 4, [(first, 1), (second_id, 2)]))
    eligible = result(player.get(API + "/completion"))
    assert eligible["eligible"] and eligible["scene"]["exit"] == "standings"
    assert result(mate.get(API + "/completion")) == eligible
    result(mutate(player, "/preferences", {"mode": "native"}, method="PATCH"))
    assert result(player.get(API + "/completion")) == eligible
    assert (
        mutate(
            player,
            "/completion",
            {"action": "checkpoint", "checkpoint": 2, "expected_version": 5},
        ).status_code
        == 409
    )
    for checkpoint in (1, 1, 2):
        state = result(
            mutate(
                player,
                "/completion",
                {
                    "action": "checkpoint",
                    "checkpoint": checkpoint,
                    "expected_version": 5,
                },
            )
        )
        assert state["checkpoint"] == checkpoint
    done = result(
        mutate(player, "/completion", {"action": "complete", "expected_version": 5})
    )
    assert done["outro_state"] == "completed" and not done["resume_outro"]
    assert result(player.get(API + "/completion")) == done
    skip = result(
        mutate(mate, "/completion", {"action": "skip", "expected_version": 5})
    )
    assert skip["outro_state"] == "skipped" and skip["scene"] is None

    result(
        command(
            staff,
            {"wave_id": second["wave_id"], "version": published["version"]},
            "withdraw",
            "withdraw-future",
        )
    )
    after = result(player.get(API + "/completion"))
    assert not after["eligible"] and after["completed_count"] == 1
    assert after["outro_state"] == "completed" and not after["resume_outro"]
    with app.app_context():
        assert CompletionPolicy.query.one().version == 5
        assert Event.query.filter_by(kind="completion.policy").count() == 5
        assert Solves.query.count() == 10
