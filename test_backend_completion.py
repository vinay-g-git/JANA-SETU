import json

import httpx
from fastapi.testclient import TestClient

import backend.app.main as main

A = "00000000-0000-0000-0000-000000000001"
B = "00000000-0000-0000-0000-000000000002"
C = "00000000-0000-0000-0000-000000000003"


def test_graph_and_review_require_admin():
    client = TestClient(main.app)
    assert client.get('/api/v1/admin/graph').status_code == 401
    assert client.patch(f'/api/v1/admin/hypotheses/{A}/review', json={'review_state': 'confirmed'}).status_code == 401
    assert client.get(f'/api/v1/admin/complaints/{A}/photo').status_code == 401


def test_admin_photo_returns_short_lived_private_url(monkeypatch):
    async def admin(): return {'id': A, 'role': 'admin'}
    async def fake_db(*args, **kwargs): return [{'image_path': f'{A}/{B}/photo.png'}]
    class Client:
        def __init__(self, **kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def post(self, url, **kwargs):
            assert kwargs['json'] == {'expiresIn': 60}
            return httpx.Response(200, json={'signedURL': '/object/sign/report-photos/example?token=test'}, request=httpx.Request('POST', url))
    monkeypatch.setenv('SUPABASE_URL', 'https://example.supabase.co')
    monkeypatch.setenv('SUPABASE_SERVICE_ROLE_KEY', 'test-secret')
    monkeypatch.setattr(main, 'db_request', fake_db)
    monkeypatch.setattr(main.httpx, 'AsyncClient', Client)
    main.app.dependency_overrides[main.authenticated_user] = admin
    try:
        response = TestClient(main.app).get(f'/api/v1/admin/complaints/{B}/photo')
        assert response.status_code == 200
        assert response.headers['cache-control'] == 'no-store'
        assert response.json() == {'url': 'https://example.supabase.co/storage/v1/object/sign/report-photos/example?token=test', 'expires_in': 60}
    finally:
        main.app.dependency_overrides.clear()


def test_graph_filters_edges_outside_returned_nodes(monkeypatch):
    async def admin(): return {'id': A, 'role': 'admin'}
    async def fake_db(method, path, **kwargs):
        if path == 'incidents': return [{'id': A}, {'id': B}]
        if path == 'dependency_links':
            assert kwargs['params']['review_state'] == 'eq.confirmed'
            return [{'id': A, 'incident_a': A, 'incident_b': B}, {'id': C, 'incident_a': A, 'incident_b': C}]
        if path == 'recurrence_links': return []
        raise AssertionError(path)
    monkeypatch.setattr(main, 'db_request', fake_db)
    main.app.dependency_overrides[main.authenticated_user] = admin
    try:
        data = TestClient(main.app).get('/api/v1/admin/graph').json()
        assert len(data['edges']) == 1
        assert data['edges'][0]['source'] == A and data['edges'][0]['target'] == B
        assert data['truncated'] is False
    finally:
        main.app.dependency_overrides.clear()


def test_hypothesis_review_only_updates_pending(monkeypatch):
    async def admin(): return {'id': A, 'role': 'admin'}
    calls = []
    async def fake_db(method, path, **kwargs):
        calls.append((method, kwargs))
        if method == 'PATCH': return []
        return [{'id': A}]
    monkeypatch.setattr(main, 'db_request', fake_db)
    main.app.dependency_overrides[main.authenticated_user] = admin
    try:
        response = TestClient(main.app).patch(f'/api/v1/admin/hypotheses/{A}/review', json={'review_state': 'rejected'})
        assert response.status_code == 409
        assert calls[0][1]['params']['review_state'] == 'eq.pending'
    finally:
        main.app.dependency_overrides.clear()


def test_ai_rejects_invented_evidence_and_accepts_real_evidence(monkeypatch):
    import asyncio
    monkeypatch.setenv('GROQ_API_KEY', 'test-key')
    monkeypatch.setenv('GROQ_MODEL', 'test-model')
    reply = {'possible_cause': 'A possible obstruction', 'alternatives': ['Unrelated issues'],
             'suggested_departments': ['Drainage'], 'cited_report_ids': [C], 'verification_required': True}
    class Client:
        def __init__(self, **kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def post(self, url, **kwargs):
            return httpx.Response(200, json={'choices': [{'message': {'content': json.dumps(reply)}}]}, request=httpx.Request('POST', url))
    monkeypatch.setattr(main.httpx, 'AsyncClient', Client)
    link = {'evidence_report_ids': [A, B]}
    assert asyncio.run(main.hypothesis_from_ai(main.RULES[0], link)) is None
    reply['cited_report_ids'] = [A]
    result = asyncio.run(main.hypothesis_from_ai(main.RULES[0], link))
    assert result['source'] == 'ai' and result['possible_cause'].startswith('Possible cause:')
    reply['possible_cause'] = 'This is a verified cause'
    assert asyncio.run(main.hypothesis_from_ai(main.RULES[0], link)) is None


def test_tracking_rate_limit_and_cors(monkeypatch):
    async def fake_db(*args, **kwargs): return []
    monkeypatch.setattr(main, 'db_request', fake_db)
    main._rate_events.clear()
    try:
        client = TestClient(main.app)
        for _ in range(60):
            assert client.get('/api/v1/complaints/code/JS-TEST0000').status_code == 404
        response = client.get('/api/v1/complaints/code/JS-TEST0000', headers={'Origin': 'http://localhost:5173'})
        assert response.status_code == 429
        assert response.headers['retry-after']
        assert response.headers['access-control-allow-origin'] == 'http://localhost:5173'
    finally:
        main._rate_events.clear()
