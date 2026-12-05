from fastapi.testclient import TestClient

import backend.app.main as main


def test_density_map_groups_without_disclosing_report_details(monkeypatch):
    async def fake_db(method, table, **kwargs):
        assert method == 'GET' and table == 'complaints'
        assert kwargs['params']['select'] == 'lat,lng'
        assert kwargs['params']['status'] == 'neq.rejected'
        return ([{'lat': 12.971, 'lng': 77.591}] * 10 +
                [{'lat': 13.011, 'lng': 77.611}] * 4 +
                [{'lat': 13.031, 'lng': 77.621}])
    monkeypatch.setattr(main, 'db_request', fake_db)
    async def admin(): return {'id': 'admin-id', 'role': 'admin'}
    main.app.dependency_overrides[main.authenticated_user] = admin
    try:
        data = TestClient(main.app).get('/api/v1/map/issue-density').json()
    finally:
        main.app.dependency_overrides.clear()
    assert [point['level'] for point in data['points']] == ['high', 'medium', 'low']
    assert [point['count'] for point in data['points']] == [10, 4, 1]
    assert data['points'][0]['lat'] == 12.975
    assert set(data['points'][0]) == {'lat', 'lng', 'count', 'level'}


def test_density_map_requires_admin():
    client = TestClient(main.app)
    assert client.get('/api/v1/map/issue-density').status_code == 401
    async def citizen(): return {'id': 'citizen-id', 'role': 'citizen'}
    main.app.dependency_overrides[main.authenticated_user] = citizen
    try:
        assert client.get('/api/v1/map/issue-density').status_code == 403
    finally:
        main.app.dependency_overrides.clear()


def test_report_rejects_locations_outside_pilot():
    from pydantic import ValidationError
    from schemas import ComplaintCreate
    import pytest
    with pytest.raises(ValidationError):
        ComplaintCreate(text='A road needs repair', language='en', lat=28.6, lng=77.2)
