from CTFd.models import Teams, db
from CTFd.plugins.locked.models import (
    Appeal,
    Decision,
    Event,
    Incident,
    LockedChallenge,
)
from CTFd.utils import set_config

from .conftest import attempt, issued_flag


def create_decision(d):
    attempt(d, "beta", issued_flag(d, "alpha"))
    with d["app"].app_context():
        incident_id = Incident.query.filter_by(category="foreign_flag").first().id
    endpoint = f"/api/v1/locked/admin/incidents/{incident_id}"
    assert (
        d["admin"]
        .patch(
            endpoint,
            json={
                "status": "confirmed",
                "notes": "Reviewed issuance and submission evidence",
            },
        )
        .status_code
        == 200
    )
    result = d["admin"].post(
        endpoint + "/decision",
        json={
            "rule": "Rule 1: no flag sharing between teams",
            "summary": "A reviewed submission matched another team's issued flag.",
            "penalty": "Warning; no score adjustment",
        },
    )
    assert result.status_code == 201, result.data
    return result.json["data"]["id"]


def test_flag_text_in_names_is_withheld(competition):
    d = competition
    decision_id = create_decision(d)
    flag = issued_flag(d, "alpha")
    with d["app"].app_context():
        set_config("challenge_visibility", "public")
        Teams.query.get(d["beta_team"]).name = flag
        LockedChallenge.query.get(d["challenges"][0]).name = flag
        db.session.commit()
    assert (
        d["admin"]
        .patch(
            f"/api/v1/locked/admin/decisions/{decision_id}", json={"action": "publish"}
        )
        .status_code
        == 200
    )
    anonymous = d["app"].test_client()
    assert flag not in anonymous.get("/api/v1/locked/records").get_data(as_text=True)
    assert flag not in anonymous.get("/fair-play").get_data(as_text=True)
    assert flag not in d["admin"].get("/api/v1/locked/admin/incidents").get_data(
        as_text=True
    )


def test_suspected_incidents_and_restrictions_are_never_public(competition):
    d = competition
    for n in range(3):
        attempt(d, "beta", issued_flag(d, "alpha", n), n)
    anonymous = d["app"].test_client()
    assert anonymous.get("/api/v1/locked/records").json["data"] == []
    page = anonymous.get("/fair-play")
    assert page.status_code == 200, page.data
    assert b"No confirmed violations" in page.data
    assert anonymous.get("/api/v1/locked/admin/incidents").status_code == 403


def test_explicit_publication_and_own_team_appeal(competition):
    d = competition
    decision_id = create_decision(d)
    endpoint = f"/api/v1/locked/admin/decisions/{decision_id}"
    anonymous = d["app"].test_client()
    assert anonymous.get("/api/v1/locked/records").json["data"] == []
    assert d["beta"].patch(endpoint, json={"action": "publish"}).status_code == 403
    assert d["admin"].patch(endpoint, json={"action": "publish"}).status_code == 200
    records = anonymous.get("/api/v1/locked/records")
    assert records.headers["Cache-Control"] == "no-store"
    assert records.json["data"][0]["team"] == "beta"
    appeal_path = f"/api/v1/locked/records/{decision_id}/appeal"
    assert (
        d["alpha"]
        .post(appeal_path, json={"statement": "Not my team's decision"})
        .status_code
        == 404
    )
    assert (
        d["beta"]
        .post(
            appeal_path,
            json={"statement": "Please investigate an accidental exposure."},
        )
        .status_code
        == 201
    )
    assert (
        anonymous.get("/api/v1/locked/records").json["data"][0]["appeal_status"]
        == "under_appeal"
    )
    assert (
        d["beta"].post(appeal_path, json={"statement": "Duplicate appeal"}).status_code
        == 409
    )
    assert (
        d["admin"]
        .patch(
            endpoint,
            json={
                "action": "overturn",
                "resolution": "Exposure was caused by a challenge configuration error.",
            },
        )
        .status_code
        == 200
    )
    assert anonymous.get("/api/v1/locked/records").json["data"] == []
    assert d["admin"].patch(endpoint, json={"action": "publish"}).status_code == 409
    with d["app"].app_context():
        assert Decision.query.get(decision_id).overturned
        assert Appeal.query.count() == 1
        assert Event.query.filter_by(kind="decision.overturn").count() == 1


def test_hidden_identities_and_free_text_are_withheld(competition):
    d = competition
    decision_id = create_decision(d)
    endpoint = f"/api/v1/locked/admin/decisions/{decision_id}"
    d["admin"].patch(
        endpoint,
        json={"action": "edit", "summary": "beta submitted material from Evidence 0."},
    )
    d["admin"].patch(endpoint, json={"action": "publish"})
    with d["app"].app_context():
        Teams.query.get(d["beta_team"]).hidden = True
        LockedChallenge.query.get(d["challenges"][0]).state = "hidden"
        db.session.commit()
    records = d["app"].test_client().get("/api/v1/locked/records").json["data"]
    assert records[0]["team"] == "Team name withheld"
    assert records[0]["team_id"] is None and records[0]["challenge"] is None
    assert "beta" not in records[0]["summary"]
    assert "Evidence 0" not in records[0]["summary"]
    with d["app"].app_context():
        set_config("account_visibility", "private")
    assert d["admin"].get("/api/v1/locked/records").json["data"][0]["team_id"] is None


def test_public_text_sanitization_and_secret_rejection(competition):
    d = competition
    decision_id = create_decision(d)
    endpoint = f"/api/v1/locked/admin/decisions/{decision_id}"
    assert (
        d["admin"].patch(endpoint, json={"summary": "CTF{secret}"}).status_code == 400
    )
    assert (
        d["admin"]
        .patch(endpoint, json={"summary": "Personal address user@example.com"})
        .status_code
        == 400
    )
    assert (
        d["admin"].patch(endpoint, json={"summary": "IP address 192.0.2.1"}).status_code
        == 400
    )
    assert (
        d["admin"]
        .patch(
            endpoint, json={"summary": "<img src=x onerror=alert(1)>Reviewed evidence."}
        )
        .status_code
        == 200
    )
    d["admin"].patch(endpoint, json={"action": "publish"})
    record = d["app"].test_client().get("/api/v1/locked/records").json["data"][0]
    assert record["summary"] == "Reviewed evidence."
    assert b"onerror" not in d["app"].test_client().get("/fair-play").data


def test_confirmation_required_and_review_preserves_scores(competition):
    d = competition
    attempt(d, "beta", issued_flag(d, "alpha"))
    with d["app"].app_context():
        incident_id = Incident.query.first().id
    result = d["admin"].post(
        f"/api/v1/locked/admin/incidents/{incident_id}/decision",
        json={"rule": "Rule 1", "summary": "Evidence", "penalty": "Warning"},
    )
    assert result.status_code == 409
    assert d["admin"].get("/admin/locked").status_code == 200
    assert d["app"].test_client().get("/fair-play/rules").status_code == 200
