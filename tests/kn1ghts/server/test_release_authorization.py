"""Authorization boundary checks using the registered event routes."""

from CTFd.models import Users, db
from tests.helpers import login_as_user, register_user

PUBLIC_EVENT_ENDPOINTS = {
    "kn1ghts_api.bootstrap",
    "kn1ghts_api.standings",
    "kn1ghts_api.wanted",
}


def requests_for(app, matches):
    adapter = app.url_map.bind("localhost")
    for rule in app.url_map.iter_rules():
        if not matches(rule):
            continue
        arguments = dict.fromkeys(rule.arguments - (rule.defaults or {}).keys(), 1)
        for method in sorted(rule.methods - {"HEAD", "OPTIONS"}):
            yield method, adapter.build(rule.endpoint, arguments, method=method)


def test_registered_event_api_requires_session_and_csrf(event_app):
    app, _ = event_app
    guest = app.test_client()
    staff = login_as_user(app, name="admin")
    adapter = app.url_map.bind("localhost")
    routes = list(
        requests_for(app, lambda rule: rule.rule.startswith("/api/v1/kn1ghts/"))
    )
    assert routes
    for method, path in routes:
        endpoint, _ = adapter.match(path, method=method)
        if endpoint in PUBLIC_EVENT_ENDPOINTS:
            continue
        denied = guest.open(path, method=method, json={})
        assert denied.status_code == 401, (method, path)
        assert denied.cache_control.no_store, (method, path)
        if method in {"POST", "PATCH"}:
            denied = staff.open(
                path, method=method, data="{}", content_type="application/json"
            )
            assert denied.status_code == 403, (method, path)
            assert denied.cache_control.no_store, (method, path)


def test_staff_and_runner_routes_reject_participant_sessions(event_app):
    app, _ = event_app
    register_user(app, name="participant", email="participant@example.test")
    client = login_as_user(app, name="participant")
    with client.session_transaction() as session:
        headers = {"CSRF-Token": session["nonce"]}

    for prefix, expected in (
        ("/api/v1/kn1ghts/staff/", 403),
        ("/api/v1/kn1ghts/author/", 403),
        ("/api/v1/locked/admin/", 403),
        ("/api/v1/locked/service/", 401),
    ):
        routes = list(
            requests_for(app, lambda rule, prefix=prefix: rule.rule.startswith(prefix))
        )
        assert routes, prefix
        for method, path in routes:
            response = client.open(path, method=method, json={}, headers=headers)
            assert response.status_code == expected, (method, path)


def test_revoked_staff_session_cannot_read_private_standings(event_app):
    app, _ = event_app
    staff = login_as_user(app, name="admin")
    path = "/api/v1/kn1ghts/staff/standings"
    assert staff.get(path).status_code == 200

    with app.app_context():
        admin = Users.query.filter_by(name="admin").one()
        admin.password = "synthetic-rotated-password"
        db.session.commit()

    denied = staff.get(path, content_type="application/json")
    assert denied.status_code == 401
    assert staff.get(path).status_code == 401


def test_native_and_locked_participant_route_session_boundary(event_app):
    app, _ = event_app
    guest = app.test_client()
    guest.get("/login")

    def private_route(rule):
        path = rule.rule
        if path == "/challenges":
            return True
        if path.startswith(("/api/v1/users/", "/api/v1/teams/")):
            return path.endswith(("/fails", "/solves", "/submissions"))
        prefixes = (
            "/api/v1/challenges",
            "/api/v1/files",
            "/api/v1/hints",
            "/api/v1/solutions",
            "/api/v1/unlocks",
            "/api/v1/scoreboard/top",
            "/api/v1/locked/artifacts",
            "/api/v1/locked/challenges",
            "/api/v1/locked/instances",
        )
        return any(
            path == prefix or path.startswith(prefix + "/") for prefix in prefixes
        )

    routes = list(requests_for(app, private_route))
    assert routes
    for method, path in routes:
        response = guest.open(path, method=method, json={})
        if path == "/challenges":
            assert response.status_code == 302
        else:
            assert response.status_code == 401, (method, path)
        assert response.cache_control.no_store, (method, path)


def test_locked_files_and_personal_records_stay_private(event_app):
    app, _ = event_app
    guest = app.test_client()
    guest.get("/login")
    for method, path, expected in (
        ("GET", "/api/v1/locked/records/mine", 401),
        ("GET", "/api/v1/locked/restriction", 401),
        ("POST", "/api/v1/locked/records/1/appeal", 401),
        ("GET", "/files/synthetic-release-placeholder", 404),
    ):
        assert guest.open(path, method=method, json={}).status_code == expected
