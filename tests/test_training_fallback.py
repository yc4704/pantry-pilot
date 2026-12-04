from copy import deepcopy
from datetime import datetime, timezone
from fastapi.testclient import TestClient
from app import calendar, checkins
from app.main import create_app


def test_training_falls_back_to_catalog_recipe(tmp_path, catalog, profile, meals, monkeypatch):
    monkeypatch.setattr(calendar, 'utc_now', lambda: datetime(2026, 12, 3, 17, tzinfo=timezone.utc))
    # Reviewed portions allow only one source serving in this controlled case.
    monkeypatch.setattr(checkins, 'portion_options', lambda *args: (1.0,))
    catalog = deepcopy(catalog)
    alternative = deepcopy(catalog['recipes'][0])
    alternative.update(id='lighter', title='Lighter dinner', meal_types=['dinner'])
    alternative['nutrition_per_serving']['kcal'] = 300
    catalog['recipes'].append(alternative)
    profile.update(training_days=[4], rest_targets={'kcal_min': 1200, 'kcal_max': 1400, 'protein_min': 50})
    # Other days are already compliant rest days; only Thursday needs adjustment.
    meals = [dict(m, recipe_id='lighter') if m['day'] != 4 and m['meal'] == 'dinner' else m for m in meals]
    client = TestClient(create_app(catalog=catalog, db_path=tmp_path / 'state.db'))
    p = client.post('/api/proposals/manual', json={'profile': profile, 'meals': meals, 'week_start': '2026-11-30'}).json()
    assert client.post('/api/proposals/' + p['id'] + '/approve', json={'confirm': True}).status_code == 200
    assert client.put('/api/meal-logs', json={'date': '2026-12-03', 'meal': 'breakfast', 'portion': 1, 'plan_version': 1}).status_code == 200
    result = client.post('/api/checkins', json={'date': '2026-12-03', 'result': 'rest', 'plan_version': 1}).json()
    proposal = result['proposal']
    assert proposal['assessment']['passed']
    assert proposal['search']['strategy'] == 'catalog_replacement'
    assert proposal['changes'][0]['new_recipe_id'] == 'lighter'
    assert all(a == b for a, b in zip(meals, proposal['meals']) if a['day'] != 4 or a['meal'] == 'breakfast')
    assert client.post('/api/proposals/' + proposal['id'] + '/approve', json={'confirm': True}).status_code == 200
