import pytest

from CTFd.models import Challenges, Users, db
from CTFd.plugins.kn1ghts.models import Mission
from tests.helpers import create_ctfd, destroy_ctfd, login_as_user
from tests.kn1ghts.server.test_onboarding import mutate


@pytest.fixture
def event_app(monkeypatch):
    monkeypatch.setenv("KN1GHTS_ENABLED", "true")
    app = create_ctfd(enable_plugins=True, user_mode="teams")
    with app.app_context():
        ids = challenge_ids()
    try:
        yield app, ids
    finally:
        destroy_ctfd(app)


def challenge_ids():
    rows = [
        Challenges(
            name=f"Synthetic stage {i}", category="Training", value=10, state="visible"
        )
        for i in range(5)
    ]
    db.session.add_all(rows)
    db.session.commit()
    return [row.id for row in rows]


def draft(ids, slug="case-one"):
    return {
        "slug": slug,
        "title": "Private training dossier",
        "public_teaser": {"title": "Training case", "teaser": "A sealed file."},
        "sections": [{"heading": "Training", "body": "Synthetic briefing."}],
        "stages": [
            {"ordinal": i, "challenge_id": challenge_id}
            for i, challenge_id in enumerate(ids, 1)
        ],
    }


def test_validates_stages_and_allows_multiple_missions_per_author(event_app):
    app, ids = event_app
    staff = login_as_user(app, name="admin")
    for invalid in (ids[:4], ids[:-1] + ids[:1], ids[:-1] + [99999]):
        assert mutate(staff, "/staff/missions", draft(invalid)).status_code == 422
    misordered = draft(ids)
    misordered["stages"][0]["ordinal"] = 2
    assert mutate(staff, "/staff/missions", misordered).status_code == 422
    for index in range(10):
        assert (
            mutate(staff, "/staff/missions", draft(ids, f"case-{index}")).status_code
            == 201
        )
    with app.app_context():
        author_id = Users.query.filter_by(name="admin").one().id
        assert Mission.query.filter_by(author_user_id=author_id).count() == 10
