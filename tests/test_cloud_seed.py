import subprocess
import sys

from fastapi.testclient import TestClient
from app.main import create_app


def test_startup_preserves_existing_profile_without_current_week(tmp_path, monkeypatch, profile):
    profile = {**profile, 'pantry': [], 'allergens': ['milk', 'wheat']}
    path = tmp_path / 'existing-profile.db'
    monkeypatch.setenv('DEMO_PASSCODE', 'test-seed-passcode-long')
    monkeypatch.setenv('APP_ENV', 'cloud')
    monkeypatch.setenv('ZHIPU_API_KEY', '')
    monkeypatch.setenv('STATE_DB', str(path))
    monkeypatch.setenv('SEED_DEMO', '1')
    with TestClient(create_app(db_path=path), headers={'Authorization': 'Bearer test-seed-passcode-long'}) as client:
        assert client.put('/api/profile', json={'version': 0, 'profile': profile}).status_code == 200
        before = client.get('/api/profile').json()
        result = subprocess.run([sys.executable, 'scripts/start_server.py', '--seed-only'], capture_output=True, text=True, timeout=120)
        assert result.returncode == 0, result.stderr + result.stdout
        assert client.get('/api/profile').json() == before
        assert client.get('/api/plans/latest').json() is None


def test_guarded_demo_seed_is_idempotent_and_does_not_need_glm(tmp_path, monkeypatch):
    path = tmp_path / 'seed.db'
    monkeypatch.setenv('DEMO_PASSCODE', 'test-seed-passcode-long')
    monkeypatch.setenv('APP_ENV', 'cloud')
    monkeypatch.setenv('ZHIPU_API_KEY', '')
    monkeypatch.setenv('STATE_DB', str(path))
    monkeypatch.setenv('SEED_DEMO', '1')
    command = [sys.executable, 'scripts/start_server.py', '--seed-only']
    first = subprocess.run(command, capture_output=True, text=True, timeout=120)
    assert first.returncode == 0, first.stderr + first.stdout
    headers = {'Authorization': 'Bearer test-seed-passcode-long'}
    with TestClient(create_app(db_path=path), headers=headers) as client:
        plan = client.get('/api/plans/latest').json()
        assert plan['assessment']['passed']
        assert plan['model'] == 'starter-demo (no LLM)'
        settings = client.get('/api/profile').json()
        settings['profile']['budget'] = 123
        assert client.put('/api/profile', json={'version': settings['version'], 'profile': settings['profile']}).status_code == 200
        before = client.get('/api/profile').json()
        second = subprocess.run(command, capture_output=True, text=True, timeout=120)
        assert second.returncode == 0, second.stderr + second.stdout
        assert client.get('/api/profile').json() == before
        assert client.get('/api/plans/latest').json() == plan
