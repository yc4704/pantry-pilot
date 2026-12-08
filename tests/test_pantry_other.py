"""Stage 3: scan suggestions and the "Other food" shelf."""
import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.core import load_catalog
from app.main import create_app
from app.suggest import suggest
from test_vision import PNG

REAL = load_catalog()


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(catalog=REAL, db_path=tmp_path / 'test.db'))


@pytest.mark.parametrize('name,expected', [
    ('Red peppers', {'bell_pepper_chopped', 'green_bell_pepper'}),
    ('Green onions', {'green_onion_diced', 'scallion_count'}),
    ('Dairy drink', {'lowfat_milk'}),
])
def test_real_scan_misses_get_catalog_suggestions(name, expected):
    # The three grey rows from the 2026-12-07 scan.
    ids = [s['ingredient_id'] for s in suggest(name, REAL['ingredients'])]
    assert expected <= set(ids) and len(ids) <= 3


def test_suggestions_are_deterministic_capped_and_carry_units():
    for name in ['Red peppers', 'Tomatoes', 'Chicken breast', 'Milk']:
        first = suggest(name, REAL['ingredients'])
        assert first == suggest(name, REAL['ingredients']) and len(first) <= 3
        assert all(set(s) == {'ingredient_id', 'name', 'unit'} for s in first)
    assert suggest('Beer', REAL['ingredients']) == []
    assert 'apple_red_count' not in [s['ingredient_id'] for s in suggest('Red peppers', REAL['ingredients'])]


def test_recognize_adds_suggestions_only_to_unmatched_rows(tmp_path, monkeypatch):
    from app import vision
    monkeypatch.setenv('ZHIPU_API_KEY', 'test-only-secret')
    monkeypatch.setattr(vision.ZhipuVision, 'complete', lambda self, image, ingredients: {'items': [
        {'name': 'Eggs', 'ingredient_id': 'egg'}, {'name': 'Red peppers', 'ingredient_id': None},
        {'name': 'Beer', 'ingredient_id': None}]})
    client = TestClient(create_app(catalog=REAL, db_path=tmp_path / 'test.db'))
    items = client.post('/api/pantry/recognize', content=PNG, headers={'content-type': 'image/png'}).json()['items']
    assert 'suggestions' not in items[0]
    assert items[1]['suggestions'][0]['ingredient_id'] == 'bell_pepper_chopped'
    assert items[2]['suggestions'] == []
    assert client.get('/api/pantry').json()['items'] == []  # still only a draft


def test_suggest_endpoint_is_read_only(client):
    before = client.get('/api/pantry').json()['version']
    body = client.post('/api/pantry/suggest', json={'names': ['Scallions']}).json()
    assert [s['ingredient_id'] for s in body['suggestions']['Scallions']] == ['green_onion_diced', 'scallion_count']
    assert client.get('/api/pantry').json()['version'] == before


def test_mixed_save_writes_both_kinds_and_round_trips(client):
    state = client.get('/api/pantry').json()
    assert state['pantry_other'] == []
    saved = client.put('/api/pantry', json={'version': state['version'],
        'items': [{'ingredient_id': 'bell_pepper_chopped', 'quantity': 2, 'unit': 'cup'}],
        'pantry_other': [{'name': 'Beer', 'quantity': 2, 'unit': 'bottle'},
                         {'name': ' beer ', 'quantity': 1, 'unit': 'bottle'},
                         {'name': 'Dairy drink', 'quantity': 0, 'unit': 'bottle'}]}).json()
    assert saved['items'] == [{'ingredient_id': 'bell_pepper_chopped', 'quantity': 2, 'unit': 'cup'}]
    [beer] = saved['pantry_other']
    assert beer['name'] == 'Beer' and beer['quantity'] == 3 and beer['id']
    assert client.get('/api/pantry').json()['pantry_other'] == saved['pantry_other']
    # Editing keeps the id; nutrition is optional.
    beer['nutrition_per_unit'] = {'kcal': 150, 'protein_g': 1.6, 'carbs_g': 13, 'fat_g': 0}
    again = client.put('/api/pantry', json={'version': saved['version'], 'items': saved['items'], 'pantry_other': [beer]}).json()
    assert again['pantry_other'][0]['id'] == beer['id'] and again['pantry_other'][0]['nutrition_per_unit']['kcal'] == 150


def test_items_only_save_keeps_other_food(client):
    state = client.get('/api/pantry').json()
    saved = client.put('/api/pantry', json={'version': state['version'], 'items': [],
                                            'pantry_other': [{'name': 'Kimchi', 'quantity': 1, 'unit': 'box'}]}).json()
    older_client = client.put('/api/pantry', json={'version': saved['version'],
                                                   'items': [{'ingredient_id': 'egg', 'quantity': 6, 'unit': 'count'}]}).json()
    assert [o['name'] for o in older_client['pantry_other']] == ['Kimchi']
    assert client.put('/api/pantry', json={'version': saved['version'], 'items': []}).status_code == 409


@pytest.mark.parametrize('bad', [{'name': '', 'quantity': 1, 'unit': 'box'}, {'name': 'x' * 81, 'quantity': 1, 'unit': 'box'},
                                 {'name': 'Beer', 'quantity': 1, 'unit': 'can'}, {'name': 'Beer', 'quantity': -1, 'unit': 'box'}])
def test_invalid_other_food_is_rejected(client, bad):
    state = client.get('/api/pantry').json()
    assert client.put('/api/pantry', json={'version': state['version'], 'items': [], 'pantry_other': [bad]}).status_code == 422


def test_profile_saved_before_other_food_still_loads(client, tmp_path):
    client.get('/api/pantry')
    legacy = {'budget': 60, 'kcal_min': 1800, 'kcal_max': 2400, 'protein_min': 90, 'prices': {},
              'pantry': [{'ingredient_id': 'egg', 'quantity': 4, 'unit': 'count'}]}
    with sqlite3.connect(tmp_path / 'test.db') as db:
        db.execute('INSERT OR REPLACE INTO settings VALUES (1, 1, ?)', (json.dumps(legacy),))
    pantry = client.get('/api/pantry').json()
    assert pantry['pantry_other'] == [] and pantry['items'][0]['ingredient_id'] == 'egg'
    assert client.get('/api/profile').json()['profile']['pantry_other'] == []
