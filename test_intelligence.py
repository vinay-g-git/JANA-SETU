from copy import deepcopy
from fastapi.testclient import TestClient
from backend.app.intelligence import duplicate_candidates, dependency_candidates, recurrence_candidates
from backend.app.main import app


def report(**overrides):
    value = {"id": "a", "incident_id": "i1", "category": "roads", "issue_type": "road_damage", "lat": 12.98, "lng": 77.6,
             "normalized_text": "large pothole on temple street", "created_at": "2026-01-02T12:00:00Z"}
    value.update(overrides)
    return value


def test_duplicates_require_same_category_proximity_and_similarity():
    origin = report()
    valid = report(id="b", lat=12.9801)
    far = report(id="c", lat=13.1)
    different = report(id="d", category="water")
    no_translation = report(id="e", normalized_text=None)
    unrelated = report(id="f", normalized_text="street pavement completely destroyed")
    assert [item["other_complaint_id"] for item in duplicate_candidates(origin, [valid, far, different, no_translation, unrelated])] == ["b"]


def test_dependency_requires_confirmed_different_incidents_rule_distance_and_time():
    first = report()
    second = report(id="b", incident_id="i2", category="water", issue_type="water_leakage", created_at="2026-01-03T12:00:00Z")
    result = dependency_candidates([first, second])
    assert len(result) == 1
    assert result[0]["evidence_report_ids"] == ["a", "b"]
    assert result[0]["verification_required"] is True
    assert not dependency_candidates([first, dict(second, incident_id=None)])
    assert not dependency_candidates([first, dict(second, incident_id="i1")])
    assert not dependency_candidates([first, dict(second, created_at="2026-01-05T12:00:00Z")])
    assert not dependency_candidates([first, dict(second, lat=13.1)])
    assert not dependency_candidates([first, dict(second, issue_type="other")])


def test_recurrence_requires_prior_resolution_and_later_report():
    current = report()
    prior = report(id="old", incident_id="old-incident", status="resolved", resolved_at="2026-01-01T12:00:00Z")
    assert recurrence_candidates(current, [prior])[0]["wording"] == "suspected recurrence"
    assert not recurrence_candidates(current, [dict(prior, resolved_at="2026-01-03T12:00:00Z")])
    assert not recurrence_candidates(current, [dict(prior, status="in_progress")])
    assert not recurrence_candidates(current, [dict(prior, lat=13.1)])


def test_admin_candidates_require_authentication():
    response = TestClient(app).get("/api/v1/admin/dependency-candidates")
    assert response.status_code == 401


def test_owner_detail_does_not_expose_another_users_report(monkeypatch):
    import backend.app.main as main
    async def fake_db(*args, **kwargs):
        return [{"id": "00000000-0000-0000-0000-000000000001", "user_id": "owner"}]
    async def fake_user():
        return {"id": "other", "role": "citizen"}
    monkeypatch.setattr(main, "db_request", fake_db)
    app.dependency_overrides[main.authenticated_user] = fake_user
    try:
        response = TestClient(app).get("/api/v1/complaints/00000000-0000-0000-0000-000000000001")
        assert response.status_code == 404
    finally:
        app.dependency_overrides.clear()
