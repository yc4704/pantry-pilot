import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.model import ModelError


class UnavailableModel:
    name = 'unavailable-test'
    def ready(self):
        return False
    def complete(self, messages, schema):
        raise ModelError('Model unavailable')


@pytest.fixture
def client(tmp_path, catalog):
    return TestClient(create_app(catalog=catalog, db_path=tmp_path / 'api.db', model=UnavailableModel()))


def test_static_assets_revalidate_with_the_server(client):
    response = client.get('/static/mobile/app.js')
    assert response.status_code == 200
    assert response.headers.get('cache-control') == 'no-cache'
    cached = client.get('/static/mobile/app.js', headers={'If-None-Match': response.headers['etag']})
    assert cached.status_code == 304 and cached.headers.get('cache-control') == 'no-cache'


def test_manual_workflow_independent_of_llm(client, profile, meals):
    assert client.get('/health').status_code == 200
    assert client.get('/api/model-status').json()['ready'] is False
    proposal = client.post('/api/proposals/manual', json={'profile': profile, 'meals': meals})
    assert proposal.status_code == 200
    body = proposal.json()
    assert body['assessment']['estimated_purchase_cost'] == 7.2
    assert client.get('/api/plans/latest').json() is None
    saved = client.post(f'/api/proposals/{body["id"]}/approve', json={'confirm': True})
    assert saved.status_code == 200
    assert client.get('/api/plans/latest').json()['version'] == 1
    assert client.get('/').status_code == 200


def test_failed_plan_cannot_be_committed(client, profile, meals):
    profile['budget'] = 0
    proposal = client.post('/api/proposals/manual', json={'profile': profile, 'meals': meals}).json()
    assert client.post(f'/api/proposals/{proposal["id"]}/approve', json={'confirm': True}).status_code == 422


def test_down_model_returns_503_without_simulation(client, profile):
    response = client.post('/api/proposals', json={'profile': profile})
    assert response.status_code == 503
    assert client.get('/api/plans/latest').json() is None


def test_invalid_unknown_inventory_returns_422(client, profile, meals):
    profile['pantry'][0]['ingredient_id'] = 'invented'
    assert client.post('/api/assess', json={'profile': profile, 'meals': meals}).status_code == 422


def test_requires_explicit_approval(client, profile, meals):
    proposal = client.post('/api/proposals/manual', json={'profile': profile, 'meals': meals}).json()
    assert client.post(f'/api/proposals/{proposal["id"]}/approve', json={'confirm': False}).status_code == 422


def test_unknown_proposal_returns_404(client):
    assert client.post('/api/proposals/unknown/approve', json={'confirm': True}).status_code == 404
