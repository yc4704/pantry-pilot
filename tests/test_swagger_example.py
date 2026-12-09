"""Execute the published Swagger example against the real catalog and planner."""
import json

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.model import ModelError


@pytest.mark.parametrize('available', [True, False])
def test_published_planning_example_runs_without_editing(tmp_path, monkeypatch, available):
    monkeypatch.delenv('DEMO_PASSCODE', raising=False)

    class SelectionModel:
        name = 'swagger-test'

        def complete(self, messages, schema):
            if not available:
                raise ModelError('Test model unavailable', code='model_unavailable')
            return json.dumps({'choice': 0})

    with TestClient(create_app(db_path=tmp_path / 'planner.db', demo_db='', model=SelectionModel())) as client:
        spec = client.get('/openapi.json').json()
        schema = spec['paths']['/api/proposals']['post']['requestBody']['content']['application/json']['schema']
        body = spec['components']['schemas'][schema['$ref'].split('/')[-1]]['examples'][0]
        assert (body['profile']['kcal_min'], body['profile']['kcal_max'], body['profile']['protein_min']) == (2300, 2900, 110)
        assert body['profile']['budget'] == 75 and body['profile']['max_minutes'] == 30
        assert 'week_start' not in body  # No stale date or invalid auto-generated placeholder.
        response = client.post('/api/proposals', json=body)
        assert response.status_code == 200, response.text
        result = response.json()
        assert result['assessment']['passed'], result['assessment']['violations']
        assert len(result['meals']) == 21
        assert len(result['assessment']['days']) == 7
        assert result['status'] == 'ready_for_review'
        assert result['execution'] == ('model_selected' if available else 'verified_fallback')
        for key, value in body['profile'].items():
            assert result['profile'][key] == value
