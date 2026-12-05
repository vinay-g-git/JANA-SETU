from fastapi.testclient import TestClient

import backend.app.main as main
from backend.app.intelligence import suggested_report_groups

A = '00000000-0000-0000-0000-000000000001'
B = '00000000-0000-0000-0000-000000000002'
C = '00000000-0000-0000-0000-000000000003'


def report(id, **changes):
    return {'id': id, 'category': 'drainage_sewage', 'normalized_text': 'blocked drain overflowing near street',
            'lat': 12.97, 'lng': 77.59, **changes}


def test_suggestions_require_same_category_nearby_and_matching_text():
    first = report(A)
    near = report(B, lat=12.9701)
    far = report(C, lat=13.1)
    groups = suggested_report_groups([first, near, far])
    assert len(groups) == 1
    assert groups[0]['report_ids'] == [A, B]
    assert suggested_report_groups([first, report(B, category='roads')]) == []
    assert suggested_report_groups([first, report(B, normalized_text=None)]) == []


def test_routing_requires_admin():
    client = TestClient(main.app)
    assert client.get('/api/v1/admin/report-groups').status_code == 401
    assert client.patch(f'/api/v1/admin/incidents/{A}/department', json={'department_code': 'municipal_drainage'}).status_code == 401
    async def citizen(): return {'id': A, 'role': 'citizen'}
    main.app.dependency_overrides[main.authenticated_user] = citizen
    try:
        assert client.patch(f'/api/v1/admin/incidents/{A}/department', json={'department_code': 'municipal_drainage'}).status_code == 403
    finally:
        main.app.dependency_overrides.clear()


def test_admin_assigns_to_internal_catalog_with_actor(monkeypatch):
    async def admin(): return {'id': B, 'role': 'admin'}
    async def fake_db(method, path, **kwargs):
        assert method == 'POST' and path == 'rpc/assign_incident_department'
        assert kwargs['json'] == {'p_incident': A, 'p_department': 'municipal_drainage', 'p_actor': B}
        return 'updated'
    monkeypatch.setattr(main, 'db_request', fake_db)
    main.app.dependency_overrides[main.authenticated_user] = admin
    try:
        client = TestClient(main.app)
        response = client.patch(f'/api/v1/admin/incidents/{A}/department', json={'department_code': 'municipal_drainage'})
        assert response.status_code == 200
        assert response.json()['delivery'] == 'internal_only'
        assert client.patch(f'/api/v1/admin/incidents/{A}/department', json={'department_code': 'invented'}).status_code == 422
    finally:
        main.app.dependency_overrides.clear()


def test_admin_sees_suggested_municipal_drainage_group(monkeypatch):
    async def admin(): return {'id': C, 'role': 'admin'}
    async def fake_db(method, path, **kwargs):
        assert path == 'complaints'
        assert kwargs['params']['incident_id'] == 'is.null'
        return [report(A, code='JS-AAAAAAAA'), report(B, code='JS-BBBBBBBB', lat=12.9701)]
    monkeypatch.setattr(main, 'db_request', fake_db)
    main.app.dependency_overrides[main.authenticated_user] = admin
    try:
        response = TestClient(main.app).get('/api/v1/admin/report-groups')
        assert response.status_code == 200
        group = response.json()['groups'][0]
        assert group['suggested_department_code'] == 'municipal_drainage'
        assert group['report_ids'] == [A, B]
    finally:
        main.app.dependency_overrides.clear()


def test_fallback_classification_suggests_municipal_drainage(monkeypatch):
    import asyncio
    monkeypatch.delenv('GROQ_API_KEY', raising=False)
    result = asyncio.run(main.classify('The blocked drain is overflowing', 'en'))
    assert result['category'] == 'drainage_sewage'
    assert result['suggested_department'] == 'Municipal drainage and sewage'
    assert result['classification_source'] == 'fallback'


def test_citizen_tracking_shows_assigned_department_without_private_fields(monkeypatch):
    async def fake_db(method, path, **kwargs):
        if path == 'complaints':
            return [{'id': A, 'code': 'JS-AAAAAAAA', 'status': 'submitted', 'category': 'drainage_sewage',
                     'created_at': '2026-01-01T00:00:00Z', 'incidents': {'department_code': 'municipal_drainage'}}]
        assert path == 'status_history'
        return []
    monkeypatch.setattr(main, 'db_request', fake_db)
    response = TestClient(main.app).get('/api/v1/complaints/code/JS-AAAAAAAA')
    assert response.status_code == 200
    assert response.json()['assigned_department'] == 'Municipal drainage and sewage'
    assert 'incidents' not in response.json()
