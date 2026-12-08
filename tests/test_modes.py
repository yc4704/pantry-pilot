"""Demo data / my data: two workspaces, chosen per browser, never mixed."""
from fastapi.testclient import TestClient

from app.main import create_app

TZ = 'America/New_York'


def make(tmp_path):
    app = create_app(db_path=tmp_path / 'mine.db', demo_db=str(tmp_path / 'demo.db'))
    return app, TestClient(app)


def test_new_browser_gets_a_seeded_demo_without_setup(tmp_path):
    _, client = make(tmp_path)
    assert client.get('/api/mode', params={'timezone': TZ}).json() == {'mode': 'demo', 'available': ['personal', 'demo']}
    today = client.get('/api/today', params={'timezone': TZ}).json()
    assert today['plan_status'] == 'approved'
    assert client.get('/api/profile').json()['profile']['onboarded_at']  # no first-run setup in the demo
    assert client.get('/api/pantry').json()['items']


def test_my_data_starts_empty_and_switching_keeps_both(tmp_path):
    _, client = make(tmp_path)
    client.get('/api/mode', params={'timezone': TZ})
    r = client.put('/api/mode', json={'mode': 'personal', 'timezone': TZ})
    assert r.status_code == 200 and 'pp_mode=personal' in r.headers['set-cookie']
    assert client.get('/api/today', params={'timezone': TZ}).json()['plan_status'] == 'none'
    mine = client.get('/api/profile').json()
    assert mine['source'] == 'default' and not mine['profile']['onboarded_at']
    saved = client.put('/api/pantry', json={'version': mine['version'], 'items': [], 'pantry_other': [
        {'name': 'Mine only', 'quantity': 1, 'unit': 'count', 'nutrition_per_unit': None, 'source': 'manual', 'label_note': None}]})
    assert saved.status_code == 200, saved.text
    # Back to the demo: its kitchen has no trace of my item, and my data is still there afterwards.
    client.put('/api/mode', json={'mode': 'demo', 'timezone': TZ})
    assert all(o['name'] != 'Mine only' for o in client.get('/api/pantry').json()['pantry_other'])
    client.put('/api/mode', json={'mode': 'personal', 'timezone': TZ})
    assert [o['name'] for o in client.get('/api/pantry').json()['pantry_other']] == ['Mine only']


def test_each_browser_has_its_own_mode(tmp_path):
    app, first = make(tmp_path)
    second = TestClient(app)
    first.put('/api/mode', json={'mode': 'personal', 'timezone': TZ})
    assert first.get('/api/mode').json()['mode'] == 'personal'
    assert second.get('/api/mode', params={'timezone': TZ}).json()['mode'] == 'demo'


def test_reset_demo_restores_the_sample_week_only_in_demo(tmp_path):
    _, client = make(tmp_path)
    client.get('/api/mode', params={'timezone': TZ})
    pantry = client.get('/api/pantry').json()
    client.put('/api/pantry', json={'version': pantry['version'], 'items': []}).raise_for_status()
    assert client.get('/api/pantry').json()['items'] == []
    r = client.post('/api/mode/reset-demo', json={'mode': 'demo', 'timezone': TZ})
    assert r.status_code == 200, r.text
    assert client.get('/api/pantry').json()['items']
    assert client.get('/api/today', params={'timezone': TZ}).json()['plan_status'] == 'approved'
    client.put('/api/mode', json={'mode': 'personal', 'timezone': TZ})
    assert client.post('/api/mode/reset-demo', json={'mode': 'demo', 'timezone': TZ}).status_code == 409


def test_without_a_demo_database_there_is_one_workspace(tmp_path):
    client = TestClient(create_app(db_path=tmp_path / 'only.db', demo_db=''))
    assert client.get('/api/mode').json() == {'mode': 'personal', 'available': ['personal']}
    assert client.put('/api/mode', json={'mode': 'demo'}).status_code == 422
    assert not (tmp_path / 'demo.db').exists()
