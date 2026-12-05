from fastapi.testclient import TestClient
import backend.app.main as main

REPORT = "00000000-0000-0000-0000-000000000001"


def test_status_update_requires_admin():
    client = TestClient(main.app)
    assert client.patch(f"/api/v1/admin/complaints/{REPORT}/status", json={"new_status": "resolved"}).status_code == 401
    async def citizen(): return {"id": "citizen", "role": "citizen"}
    main.app.dependency_overrides[main.authenticated_user] = citizen
    try:
        assert client.patch(f"/api/v1/admin/complaints/{REPORT}/status", json={"new_status": "resolved"}).status_code == 403
    finally:
        main.app.dependency_overrides.clear()


def test_incident_routes_require_admin():
    client = TestClient(main.app)
    assert client.post("/api/v1/admin/incidents/confirm", json={"complaint_ids": [REPORT]}).status_code == 401
    assert client.patch(f"/api/v1/admin/incidents/{REPORT}/status", json={"new_status": "resolved"}).status_code == 401


def test_confirm_incident_checks_selection(monkeypatch):
    async def admin(): return {"id": "00000000-0000-0000-0000-000000000002", "role": "admin"}
    async def fake_db(method, path, **kwargs):
        assert path == "rpc/confirm_report_incident"
        return {"result": "incompatible"}
    monkeypatch.setattr(main, "db_request", fake_db)
    main.app.dependency_overrides[main.authenticated_user] = admin
    try:
        client = TestClient(main.app)
        assert client.post("/api/v1/admin/incidents/confirm", json={"complaint_ids": [REPORT]}).status_code == 409
        assert client.post("/api/v1/admin/incidents/confirm", json={"complaint_ids": []}).status_code == 422
    finally:
        main.app.dependency_overrides.clear()


def test_status_update_validates_and_handles_linked_incidents(monkeypatch):
    async def admin(): return {"id": "00000000-0000-0000-0000-000000000002", "role": "admin"}
    async def fake_db(method, path, **kwargs):
        assert path == "rpc/update_report_status"
        assert kwargs["json"]["p_status"] == "resolved"
        return "linked_incident"
    monkeypatch.setattr(main, "db_request", fake_db)
    main.app.dependency_overrides[main.authenticated_user] = admin
    try:
        client = TestClient(main.app)
        assert client.patch(f"/api/v1/admin/complaints/{REPORT}/status", json={"new_status": "resolved"}).status_code == 409
        assert client.patch(f"/api/v1/admin/complaints/{REPORT}/status", json={"new_status": "invented"}).status_code == 422
    finally:
        main.app.dependency_overrides.clear()
