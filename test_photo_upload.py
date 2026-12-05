from fastapi.testclient import TestClient
import backend.app.main as main

REPORT_ID = "00000000-0000-0000-0000-000000000001"


def test_photo_upload_requires_authentication():
    response = TestClient(main.app).post(f"/api/v1/complaints/{REPORT_ID}/photo", content=b"image", headers={"content-type": "image/png"})
    assert response.status_code == 401


def test_photo_upload_rejects_invalid_content_and_unowned_report(monkeypatch):
    async def fake_user():
        return {"id": "test-owner", "role": "citizen"}
    async def owned(*args, **kwargs):
        return [{"id": REPORT_ID, "image_path": None}]
    async def not_owned(*args, **kwargs):
        return []
    main.app.dependency_overrides[main.authenticated_user] = fake_user
    try:
        monkeypatch.setattr(main, "db_request", owned)
        client = TestClient(main.app)
        assert client.post(f"/api/v1/complaints/{REPORT_ID}/photo", content=b"not an image", headers={"content-type": "image/png"}).status_code == 400
        assert client.post(f"/api/v1/complaints/{REPORT_ID}/photo", content=b"test", headers={"content-type": "text/plain"}).status_code == 415
        assert client.post(f"/api/v1/complaints/{REPORT_ID}/photo", content=b"x" * (5 * 1024 * 1024 + 1), headers={"content-type": "image/jpeg"}).status_code == 413
        monkeypatch.setattr(main, "db_request", not_owned)
        assert client.post(f"/api/v1/complaints/{REPORT_ID}/photo", content=b"test", headers={"content-type": "image/png"}).status_code == 404
    finally:
        main.app.dependency_overrides.clear()
