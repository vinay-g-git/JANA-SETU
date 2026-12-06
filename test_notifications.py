from fastapi.testclient import TestClient
import backend.app.main as main

USER = '00000000-0000-0000-0000-000000000001'
EVENT = '00000000-0000-0000-0000-000000000002'
OTHER = '00000000-0000-0000-0000-000000000003'


def test_notifications_require_authentication():
    client = TestClient(main.app)
    assert client.get('/api/v1/notifications').status_code == 401
    assert client.post(f'/api/v1/notifications/{EVENT}/read').status_code == 401


def test_notification_list_filters_owner_and_omits_internal_notes(monkeypatch):
    async def user(): return {'id': USER, 'role': 'citizen'}
    async def fake_db(method, path, **kwargs):
        params = kwargs['params']
        if path == 'status_history':
            assert params['complaints.user_id'] == f'eq.{USER}'
            assert params['old_status'] == 'not.is.null'
            assert 'note' not in params['select']
            if 'notification_reads()' in params['select']:
                assert params['notification_reads.user_id'] == f'eq.{USER}'
                assert params['notification_reads'] == 'is.null'
                return []
            return [{'id': EVENT, 'new_status': 'in_progress', 'created_at': '2026-01-01T00:00:00Z',
                     'complaints': {'code': 'JS-AAAAAAAA', 'user_id': USER}}]
        assert path == 'notification_reads' and params['user_id'] == f'eq.{USER}'
        assert params['status_history_id'] == f'in.({EVENT})'
        return [{'status_history_id': EVENT}]
    monkeypatch.setattr(main, 'db_request', fake_db)
    main.app.dependency_overrides[main.authenticated_user] = user
    try:
        response = TestClient(main.app).get('/api/v1/notifications?user_id=another-user')
        assert response.status_code == 200 and response.headers['cache-control'] == 'no-store'
        assert response.json() == {'notifications': [{'id': EVENT, 'code': 'JS-AAAAAAAA', 'status': 'in_progress',
                                    'at': '2026-01-01T00:00:00Z', 'read': True}], 'has_more': False, 'has_unread': False}
    finally:
        main.app.dependency_overrides.clear()


def test_unread_indicator_includes_updates_outside_current_page(monkeypatch):
    async def user(): return {'id': USER, 'role': 'citizen'}
    async def fake_db(method, path, **kwargs):
        params = kwargs['params']
        if path == 'status_history' and 'notification_reads()' in params['select']:
            return [{'id': OTHER}]
        if path == 'status_history': return []
        raise AssertionError(path)
    monkeypatch.setattr(main, 'db_request', fake_db)
    main.app.dependency_overrides[main.authenticated_user] = user
    try:
        result = TestClient(main.app).get('/api/v1/notifications?offset=30').json()
        assert result == {'notifications': [], 'has_more': False, 'has_unread': True}
    finally:
        main.app.dependency_overrides.clear()


def test_mark_read_passes_authenticated_owner_and_hides_other_users_events(monkeypatch):
    async def user(): return {'id': USER, 'role': 'citizen'}
    async def fake_db(method, path, **kwargs):
        assert path == 'rpc/mark_notification_read'
        assert kwargs['json'] == {'p_user': USER, 'p_history': OTHER}
        return 'not_found'
    monkeypatch.setattr(main, 'db_request', fake_db)
    main.app.dependency_overrides[main.authenticated_user] = user
    try:
        assert TestClient(main.app).post(f'/api/v1/notifications/{OTHER}/read').status_code == 404
    finally:
        main.app.dependency_overrides.clear()
