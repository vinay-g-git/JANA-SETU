from fastapi.testclient import TestClient

import backend.app.main as main


def test_my_reports_requires_sign_in():
    assert TestClient(main.app).get('/api/v1/complaints/mine').status_code == 401


def test_my_reports_uses_authenticated_owner_and_paginates(monkeypatch):
    async def user():
        return {'id': 'signed-in-user', 'role': 'admin'}

    async def fake_db(method, table, **kwargs):
        assert method == 'GET' and table == 'complaints'
        params = kwargs['params']
        assert params['user_id'] == 'eq.signed-in-user'
        assert params['offset'] == '20' and params['limit'] == '3'
        assert 'user_id' not in params['select']
        return [{'id': '1'}, {'id': '2'}, {'id': '3'}]

    monkeypatch.setattr(main, 'db_request', fake_db)
    main.app.dependency_overrides[main.authenticated_user] = user
    try:
        response = TestClient(main.app).get('/api/v1/complaints/mine?limit=2&offset=20&user_id=another-user')
        assert response.status_code == 200
        assert response.json() == {'reports': [{'id': '1'}, {'id': '2'}], 'has_more': True}
    finally:
        main.app.dependency_overrides.clear()
