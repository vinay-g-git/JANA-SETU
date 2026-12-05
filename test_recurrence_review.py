from fastapi.testclient import TestClient
from backend.app.intelligence import incident_recurrences
import backend.app.main as main

OLD = "00000000-0000-0000-0000-000000000001"
NEW = "00000000-0000-0000-0000-000000000002"


def record(id, incident, date, **kwargs):
    return {"id": id, "code": "JS-TESTCODE", "incident_id": incident, "category": "roads",
            "normalized_text": "large pothole near the school", "lat": 12.0, "lng": 77.0,
            "created_at": date, **kwargs}


def test_incident_recurrence_requires_report_after_resolution():
    incidents = [{"id": OLD, "status": "resolved", "resolved_at": "2026-01-02T00:00:00Z"},
                 {"id": NEW, "status": "submitted", "resolved_at": None}]
    old = record("old", OLD, "2026-01-01T00:00:00Z")
    new = record("new", NEW, "2026-01-03T00:00:00Z")
    result = incident_recurrences([old, new], incidents)
    assert len(result) == 1
    assert result[0]["new_report_id"] == "new"
    assert result[0]["wording"] == "suspected recurrence"
    assert not incident_recurrences([old, {**new, "created_at": "2026-01-01T12:00:00Z"}], incidents)
    assert not incident_recurrences([old, {**new, "category": "water"}], incidents)
    assert not incident_recurrences([old, {**new, "lat": 13.0}], incidents)


def test_recurrence_review_requires_admin_and_recomputed_evidence(monkeypatch):
    client = TestClient(main.app)
    body = {"new_incident_id": NEW, "prior_incident_id": OLD, "review_state": "confirmed"}
    assert client.get("/api/v1/admin/recurrences").status_code == 401
    assert client.post("/api/v1/admin/recurrences/review", json=body).status_code == 401
    async def admin(): return {"id": OLD, "role": "admin"}
    async def candidates(): return [{"new_incident_id": NEW, "prior_incident_id": OLD, "distance_m": 42}]
    async def fake_db(method, path, **kwargs):
        assert path == "rpc/review_recurrence_candidate"
        assert kwargs["json"]["p_evidence"]["distance_m"] == 42
        return {"result": "saved", "id": OLD}
    monkeypatch.setattr(main, "load_recurrence_candidates", candidates)
    monkeypatch.setattr(main, "db_request", fake_db)
    main.app.dependency_overrides[main.authenticated_user] = admin
    try:
        assert client.post("/api/v1/admin/recurrences/review", json=body).status_code == 200
        body["prior_incident_id"] = NEW
        assert client.post("/api/v1/admin/recurrences/review", json=body).status_code == 404
    finally:
        main.app.dependency_overrides.clear()
