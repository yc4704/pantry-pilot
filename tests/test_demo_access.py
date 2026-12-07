from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from fastapi.testclient import TestClient
from app.main import create_app

PASSCODE = 'test-team-passcode-long'


@pytest.fixture
def guarded(tmp_path, catalog, monkeypatch):
    monkeypatch.setenv('DEMO_PASSCODE', PASSCODE)
    monkeypatch.setenv('APP_ENV', 'cloud')
    app = create_app(catalog=catalog, db_path=tmp_path / 'guarded.db')
    with TestClient(app, base_url='https://testserver') as client:
        yield client


def login(client):
    return client.post('/auth/login', json={'passcode': PASSCODE})


def test_all_data_and_model_endpoints_require_access(guarded):
    for method, path in [('GET', '/api/catalog'), ('GET', '/api/profile'),
                         ('POST', '/api/chat'), ('POST', '/api/chat/actions'), ('POST', '/api/proposals'),
                         ('PUT', '/api/pantry'), ('POST', '/api/pantry/recognize'),
                         ('GET', '/api/plans/latest')]:
        assert guarded.request(method, path).status_code == 401, path
    assert guarded.get('/mobile', follow_redirects=False).status_code == 303
    assert guarded.get('/health').status_code == 200
    assert guarded.get('/login').status_code == 200
    assert guarded.get('/docs').status_code == 401


def test_passcode_login_cookie_and_logout(guarded):
    assert guarded.post('/auth/login', json={'passcode': 'wrong'}).status_code == 401
    result = login(guarded)
    assert result.status_code == 200
    cookie = result.headers['set-cookie']
    assert 'httponly' in cookie.lower() and 'secure' in cookie.lower()
    assert 'samesite=strict' in cookie.lower()
    assert PASSCODE not in cookie and PASSCODE not in result.text
    assert guarded.get('/api/catalog').status_code == 200
    assert guarded.get('/mobile').status_code == 200
    assert guarded.post('/auth/logout').status_code == 200
    assert guarded.get('/api/catalog').status_code == 401


def test_cross_origin_login_and_writes_blocked(guarded, profile):
    assert guarded.post('/auth/login', json={'passcode': PASSCODE}, headers={'Origin': 'https://other.example'}).status_code == 403
    assert login(guarded).status_code == 200
    assert guarded.put('/api/profile', json={'version': 0, 'profile': profile}, headers={'Origin': 'https://other.example'}).status_code == 403


def test_tampered_and_expired_cookies_rejected(guarded, monkeypatch):
    assert login(guarded).status_code == 200
    token = guarded.cookies.get('pantry_session')
    guarded.cookies.clear()
    guarded.cookies.set('pantry_session', token + 'x')
    assert guarded.get('/api/catalog').status_code == 401
    guarded.cookies.clear()
    guarded.cookies.set('pantry_session', token)
    monkeypatch.setattr('app.access.time.time', lambda: 9_999_999_999)
    assert guarded.get('/api/catalog').status_code == 401


def test_login_attempts_limited(guarded):
    for _ in range(10):
        assert guarded.post('/auth/login', json={'passcode': 'wrong'}).status_code == 401
    assert guarded.post('/auth/login', json={'passcode': 'wrong'}).status_code == 429


def test_non_ascii_cookie_signature_rejected(guarded):
    response = guarded.get('/api/catalog', headers={
        'cookie': b'pantry_session=9999999999.nonce.\xff'})
    assert response.status_code == 401


def test_cloud_without_strong_passcode_fails_closed(tmp_path, catalog, monkeypatch):
    monkeypatch.setenv('APP_ENV', 'cloud')
    for value in ('', 'short'):
        monkeypatch.setenv('DEMO_PASSCODE', value)
        with pytest.raises(ValueError, match='DEMO_PASSCODE'):
            create_app(catalog=catalog, db_path=tmp_path / 'missing.db')


def test_bearer_allows_internal_seed_and_api_clients(guarded):
    assert guarded.get('/api/catalog', headers={'Authorization': 'Bearer ' + PASSCODE}).status_code == 200
    assert guarded.get('/api/catalog', headers={'Authorization': 'Bearer wrong'}).status_code == 401


def test_model_calls_are_serialized_but_manual_routes_remain_available(tmp_path, catalog, monkeypatch):
    entered, release = Event(), Event()
    class SlowModel:
        name = 'blocking-test'
        def complete(self, messages, schema):
            entered.set()
            assert release.wait(10)
            return '{}'
    monkeypatch.setenv('DEMO_PASSCODE', PASSCODE)
    app = create_app(catalog=catalog, db_path=tmp_path / 'busy.db', model=SlowModel())
    with TestClient(app) as client, ThreadPoolExecutor() as pool:
        headers = {'Authorization': 'Bearer ' + PASSCODE}
        future = pool.submit(client.post, '/api/interpret', json={'text': 'No peanuts please'}, headers=headers)
        try:
            assert entered.wait(5)
            response = client.post('/api/pantry/recognize', content=b'x', headers={**headers, 'Content-Type': 'image/jpeg'})
            assert response.status_code == 429
            assert 'Retry-After' in response.headers
            assert response.json()['error_code'] == 'assistant_busy'
            assert response.json()['retryable'] is True
            assert response.json()['request_id'] == response.headers['X-Request-ID']
            assert client.get('/api/pantry', headers=headers).status_code == 200
            direct = client.post('/api/chat/actions', json={'action': 'summary_today', 'version': 0}, headers=headers)
            assert direct.status_code == 200
            assert direct.json()['action'] == 'summary'
            assert direct.json()['model'] is None
        finally:
            release.set()
            future.result()
