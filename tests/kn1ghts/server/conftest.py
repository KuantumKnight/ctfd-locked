import pytest

from tests.helpers import create_ctfd, destroy_ctfd
from tests.kn1ghts.server.test_missions import challenge_ids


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
