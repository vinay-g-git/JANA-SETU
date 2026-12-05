from fastapi.testclient import TestClient
import backend.app.main as main

A = "00000000-0000-0000-0000-000000000001"
B = "00000000-0000-0000-0000-000000000002"
RULE = "R2_ROAD_WATER_LEAK"


def test_dependency_review_requires_admin():
    client = TestClient(main.app)
    body = {"incident_a": A, "incident_b": B, "rule_id": RULE, "review_state": "confirmed"}
    assert client.post("/api/v1/admin/dependencies/review", json=body).status_code == 401
    assert client.get("/api/v1/admin/hypotheses").status_code == 401


def test_review_recomputes_evidence_and_rejects_invented_candidate(monkeypatch):
    async def admin(): return {"id": A, "role": "admin"}
    async def candidates():
        return [{"incident_a": A, "incident_b": B, "rule_id": RULE, "distance_m": 42,
                 "time_delta_hours": 3, "evidence_report_ids": [A, B]}]
    async def fake_db(method, path, **kwargs):
        assert path == "rpc/review_dependency_candidate"
        assert kwargs["json"]["p_distance"] == 42
        assert kwargs["json"]["p_report_ids"] == [A, B]
        return {"result": "saved", "id": A}
    monkeypatch.setattr(main, "load_dependency_candidates", candidates)
    monkeypatch.setattr(main, "db_request", fake_db)
    main.app.dependency_overrides[main.authenticated_user] = admin
    try:
        client = TestClient(main.app)
        body = {"incident_a": B, "incident_b": A, "rule_id": RULE, "review_state": "confirmed", "distance_m": 0}
        assert client.post("/api/v1/admin/dependencies/review", json=body).status_code == 200
        body["rule_id"] = "R3_GARBAGE_BLOCKED_DRAIN"
        assert client.post("/api/v1/admin/dependencies/review", json=body).status_code == 404
    finally:
        main.app.dependency_overrides.clear()


def test_hypothesis_requires_confirmed_evidence(monkeypatch):
    async def admin(): return {"id": A, "role": "admin"}
    async def fake_db(method, path, **kwargs):
        assert path == "dependency_links"
        return [{"id": A, "rule_id": RULE, "review_state": "pending"}]
    monkeypatch.setattr(main, "db_request", fake_db)
    main.app.dependency_overrides[main.authenticated_user] = admin
    try:
        client = TestClient(main.app)
        assert client.post("/api/v1/admin/hypotheses", json={"dependency_link_ids": [A]}).status_code == 404
    finally:
        main.app.dependency_overrides.clear()
