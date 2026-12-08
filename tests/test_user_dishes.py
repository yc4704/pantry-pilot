"""Stage 5a/5b: My dishes. Fake USDA and fake model only; nothing live is called."""
import json
import sqlite3
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core import load_catalog, retrieve
from app.dishes import (DishEstimate, LineEstimate, catalog_view, estimate_lines, match_catalog, measure_grams, parse_text,
                        possible_allergens, reviewed_nutrition)
from app.model import ModelError, parse_model_json
from app.schemas import Profile

REAL = load_catalog()
SAVE_FIELDS = ['name', 'quantity', 'unit', 'ingredient_id', 'grams', 'grams_basis', 'source', 'ref', 'per_100g',
               'nutrition', 'kcal_low', 'kcal_high', 'estimate_100g', 'allergens']
FRIED_RICE = [{'name': '400 g cooked rice'}, {'name': '4 eggs'}, {'name': '200 g tomato'},
              {'name': '1 tbsp sesame oil'}, {'name': '1/2 tsp salt'}]
DIAGNOSTIC = Path(__file__).resolve().parents[1] / 'artifacts' / 'v1-estimate-diagnostic-20261208.json'
VALID_ALLERGENS = {'milk', 'egg', 'fish', 'shellfish', 'tree_nut', 'peanut', 'wheat', 'soy', 'sesame'}


class NoModel:
    name, provider = 'none', 'local'

    def ready(self):
        return True

    def complete(self, messages, schema):
        raise ModelError('offline in tests')


class EstimateModel(NoModel):
    """Answers the batched estimate call: a range per requested line, soy flagged on soy sauce."""
    def __init__(self):
        self.calls = []

    def complete(self, messages, schema):
        assert schema.__name__ == 'DishEstimate'
        rows = json.loads(messages[-1]['content'])['lines']
        self.calls.append(rows)
        # Per 100 g, plus a usual weight of 10 g: 8–12 kcal for the line when nobody weighed it.
        return json.dumps({'lines': [{'index': r['index'], 'kcal_per_100g_low': 80, 'kcal_per_100g_high': 120,
                                      'protein_per_100g': 10, 'carbs_per_100g': 10, 'fat_per_100g': 0, 'typical_grams': 10,
                                      'allergens': ['soy'] if 'soy' in r['text'] or 'miso' in r['text'] else []} for r in rows]})


class EmptyUsda:
    def __init__(self, foods=()):
        self.foods, self.calls = list(foods), 0

    def __call__(self, url, params=None, headers=None, **kwargs):
        self.calls += 1
        return httpx.Response(200, json={'foods': self.foods}, request=httpx.Request('GET', url))


@pytest.fixture
def make(tmp_path, monkeypatch):
    monkeypatch.setenv('FDC_API_KEY', 'test-only-key')
    def build(model=None, usda=None):
        from app.main import create_app
        return TestClient(create_app(catalog=REAL, db_path=tmp_path / 'test.db', model=model or NoModel(),
                                     nutrition_http=usda or EmptyUsda()))
    return build


def test_diagnostic_estimates_ignore_non_allergens_without_losing_the_numbers():
    calls = json.loads(DIAGNOSTIC.read_text(encoding='utf-8'))['calls']
    parsed = [parse_model_json(call['raw'], DishEstimate) for call in calls]

    assert len(parsed) == 4
    assert all(result.lines and set(result.lines[0].allergens) <= VALID_ALLERGENS for result in parsed)
    assert [result.lines[0].allergens for result in parsed] == [['milk'], ['milk'], ['milk'], ['milk']]


@pytest.mark.parametrize(('code', 'expected_calls'), [
    ('model_invalid_output', 2), ('model_timeout', 1), ('model_rate_limited', 1),
])
def test_estimates_retry_only_invalid_provider_output(code, expected_calls):
    model = EstimateModel()
    original = model.complete
    calls = []

    def complete(messages, schema):
        calls.append(messages)
        if len(calls) == 1:
            raise ModelError('simulated provider failure', code=code)
        return original(messages, schema)

    model.complete = complete
    rows = [{'index': 0, 'text': '1 cookie'}]
    if expected_calls == 2:
        assert estimate_lines(model, rows)[0].typical_grams == 10
        assert calls[0] != calls[1]
    else:
        with pytest.raises(ModelError, match='simulated provider failure'):
            estimate_lines(model, rows)
    assert len(calls) == expected_calls


def test_estimate_allergen_aliases_are_normalized_deduplicated_and_stay_strict():
    estimate = LineEstimate.model_validate({
        'index': 0, 'kcal_per_100g_low': 10, 'kcal_per_100g_high': 20,
        'protein_per_100g': 1, 'carbs_per_100g': 2, 'fat_per_100g': 3, 'typical_grams': 100,
        'allergens': [' DAIRY ', 'cheese', 'butter', 'cream', 'nuts', 'almond', 'walnut', 'cashew',
                      'gluten', 'flour', 'bread', 'shrimp', 'crab', 'prawn', 'lobster', 'soybean', 'tofu',
                      'peanuts', 'eggs', 'fish', 'sesame', 'tea', 'sugar'],
    })

    assert estimate.allergens == ['milk', 'tree_nut', 'wheat', 'shellfish', 'soy', 'peanut', 'egg', 'fish', 'sesame']
    assert set(estimate.allergens) <= VALID_ALLERGENS
    with pytest.raises(ValidationError):
        LineEstimate.model_validate({**estimate.model_dump(), 'allergens': [123]})


def save_body(preview, **extra):
    body = {'name': 'Egg fried rice', 'servings': 2, 'meal_types': ['lunch', 'dinner'], 'minutes': 20,
            'lines': [{k: l[k] for k in SAVE_FIELDS} for l in preview['lines']]}
    return {**body, **extra}


def add_dish(client, lines=FRIED_RICE, servings=2, **extra):
    preview = client.post('/api/user-recipes/preview', json={'servings': servings, 'lines': lines}).json()
    response = client.post('/api/user-recipes', json=save_body(preview, servings=servings, **extra))
    assert response.status_code == 200, response.text
    return response.json()


# ---------- parsing and matching ----------

@pytest.mark.parametrize('text,expected', [
    ('2 cups baby spinach', (2.0, 'cup', 'baby spinach')),
    ('3 eggs', (3.0, 'count', 'eggs')),
    ('1 1/2 tbsp olive oil', (1.5, 'tbsp', 'olive oil')),
    ('½ cup milk', (0.5, 'cup', 'milk')),
    ('3 cloves garlic', (3.0, 'clove', 'garlic')),
    ('a splash of soy sauce', (1.0, 'splash', 'soy sauce')),
    ('salt to taste', (None, None, 'salt to taste')),
])
def test_lines_parse_amount_unit_and_name(text, expected):
    assert parse_text(text) == expected


@pytest.mark.parametrize('text,expected', [
    ('400 g cooked rice', 'rice_cooked_g'),   # not rice vinegar; grams convert
    ('200 g tomato', 'tomato_raw_g'),          # reviewed and weight-based
    ('1/2 tsp salt', 'salt'),                  # teaspoon seasoning, not salt in grams
    ('3 cloves garlic', 'garlic_clove'),
    ('3 eggs', 'egg'),
    ('2 tbsp peanut butter', 'plant_peanut_butter_g'),  # identity is known; measuring the serving is separate
    ('2 tbsp sunflower seed butter', None),    # partial matches are only offered
])
def test_catalog_match_prefers_full_name_fit_unit_and_review(text, expected):
    quantity, unit, name = parse_text(text)
    assert match_catalog(name, REAL['ingredients'], unit, reviewed_nutrition(REAL))[0] == expected


def test_free_text_allergen_hints_skip_plant_lookalikes():
    assert possible_allergens('soy sauce') == ['soy', 'wheat']
    assert possible_allergens('eggplant') == [] and possible_allergens('coconut milk') == []
    assert possible_allergens('peanut butter') == ['peanut'] and possible_allergens('fish sauce') == ['fish']


def test_usda_household_measures_convert_volume_and_counts():
    measures = [{'label': '1 cup', 'grams': 30.0}, {'label': '1 medium', 'grams': 120.0}, {'label': '1 clove', 'grams': 3.0}]
    assert measure_grams(2, 'cup', measures)[0] == pytest.approx(60)
    assert measure_grams(2, 'tbsp', measures)[0] == pytest.approx(3.75, abs=.01)   # 1 cup = 16 tbsp
    assert measure_grams(2, 'count', measures)[0] == 240
    assert measure_grams(3, 'clove', measures)[0] == 9
    assert measure_grams(1, 'pinch', measures) == (None, None)


# ---------- preview and save ----------

def test_preview_writes_nothing_and_totals_are_the_sum_of_lines(make, tmp_path):
    client = make()
    p = client.post('/api/user-recipes/preview', json={'servings': 2, 'lines': FRIED_RICE}).json()
    assert [l['source'] for l in p['lines']] == ['catalog'] * 5
    for key in ('kcal', 'protein_g', 'carbs_g', 'fat_g'):
        assert p['total'][key] == pytest.approx(sum(l['nutrition'][key] for l in p['lines']), abs=.11)
        assert p['per_serving'][key] == pytest.approx(p['total'][key] / 2, abs=.06)
    assert p['note'].startswith('5 of 5 lines came from reviewed data') and not p['has_estimate']
    with sqlite3.connect(tmp_path / 'test.db') as db:
        assert db.execute('SELECT COUNT(*) FROM user_recipes').fetchone()[0] == 0
    saved = add_dish(client)
    assert saved['nutrition_per_serving'] == p['per_serving'] and saved['recipe_id'] == 'user:' + saved['id']


def test_save_recomputes_numbers_instead_of_trusting_the_client(make):
    client = make()
    p = client.post('/api/user-recipes/preview', json={'servings': 2, 'lines': FRIED_RICE}).json()
    body = save_body(p)
    body['lines'][0]['nutrition'] = {'kcal': 1, 'protein_g': 0, 'carbs_g': 0, 'fat_g': 0}  # tampered
    saved = client.post('/api/user-recipes', json=body).json()
    assert saved['nutrition_per_serving'] == p['per_serving']


def test_estimates_are_labelled_ranges_from_one_model_call(make):
    model = EstimateModel()
    client = make(model=model)
    p = client.post('/api/user-recipes/preview', json={'servings': 2, 'lines': FRIED_RICE[:2] + [{'name': 'a splash of soy sauce'}]}).json()
    soy = p['lines'][2]
    assert soy['source'] == 'estimate' and (soy['kcal_low'], soy['kcal_high']) == (8, 12) and soy['nutrition']['kcal'] == 10
    assert len(model.calls) == 1 and [r['index'] for r in model.calls[0]] == [2]
    assert p['has_estimate'] and p['kcal_range_per_serving'][0] < p['kcal_range_per_serving'][1]
    assert "Avo's estimate" in p['note']
    saved = client.post('/api/user-recipes', json=save_body(p, confirmed_allergens=['soy', 'wheat'])).json()
    assert saved['has_estimate'] and {'soy', 'wheat'} <= set(saved['allergens'])


def test_without_numbers_a_line_blocks_saving_until_the_user_types_them(make):
    client = make()   # model offline, USDA empty
    p = client.post('/api/user-recipes/preview', json={'servings': 1, 'lines': [{'name': 'a splash of soy sauce'}]}).json()
    assert p['missing'] == ['soy sauce'] and p['lines'][0]['source'] == 'none' and p['model_error']
    assert client.post('/api/user-recipes', json=save_body(p, servings=1)).status_code == 422
    typed = client.post('/api/user-recipes/preview', json={'servings': 1, 'lines': [
        {'name': 'a splash of soy sauce', 'manual': {'kcal': 9, 'protein_g': 1, 'carbs_g': 1, 'fat_g': 0}}]}).json()
    assert typed['lines'][0]['source'] == 'manual' and typed['missing'] == []


def test_usda_line_uses_household_measure_for_cups(make):
    usda = EmptyUsda([{'fdcId': 9, 'description': 'Spinach, raw', 'dataType': 'Survey (FNDDS)',
                       'foodNutrients': [{'nutrientNumber': '208', 'value': 23}, {'nutrientNumber': '203', 'value': 2.9},
                                         {'nutrientNumber': '205', 'value': 3.6}, {'nutrientNumber': '204', 'value': 0.4}],
                       'foodMeasures': [{'disseminationText': '1 cup', 'gramWeight': 30}]}])
    client = make(usda=usda)
    line = client.post('/api/user-recipes/preview', json={'servings': 1, 'lines': [{'name': 'spinach', 'quantity': 2, 'unit': 'cups', 'no_match': True}]}).json()['lines'][0]
    assert line['source'] == 'usda' and line['grams'] == 60 and line['nutrition']['kcal'] == pytest.approx(13.8)
    assert line['grams_basis'] == 'USDA: 1 cup = 30 g'


def test_allergen_in_a_catalog_line_blocks_saving_with_the_line(make):
    client = make()
    profile = client.get('/api/profile').json()
    client.put('/api/profile', json={'version': profile['version'], 'profile': {**profile['profile'], 'allergens': ['egg']}})
    p = client.post('/api/user-recipes/preview', json={'servings': 2, 'lines': FRIED_RICE}).json()
    assert p['blocked'] == [{'allergen': 'egg', 'line': 'eggs', 'basis': 'catalog'}]
    response = client.post('/api/user-recipes', json=save_body(p))
    assert response.status_code == 422 and 'eggs' in response.json()['detail']


def test_possible_allergens_block_only_when_the_user_keeps_them(make):
    client = make(model=EstimateModel())
    profile = client.get('/api/profile').json()
    client.put('/api/profile', json={'version': profile['version'], 'profile': {**profile['profile'], 'allergens': ['soy']}})
    # Not in the catalog, so soy is only a guess the user confirms or unticks.
    p = client.post('/api/user-recipes/preview', json={'servings': 1, 'lines': [{'name': 'miso paste', 'quantity': 1, 'unit': 'tbsp', 'no_match': True}]}).json()
    assert p['possible_allergens'] == [{'allergen': 'soy', 'lines': ['miso paste']}] and p['blocked']
    assert client.post('/api/user-recipes', json=save_body(p, servings=1, confirmed_allergens=['soy'])).status_code == 422
    assert client.post('/api/user-recipes', json=save_body(p, servings=1, confirmed_allergens=[])).status_code == 200


# ---------- plans (5b) ----------

def plan(client, profile=None):
    profile = profile or client.get('/api/profile').json()['profile']
    return client.post('/api/proposals', json={'profile': profile, 'mode': 'agent', 'week_start': '2026-12-14'}).json()


def test_prioritized_dish_is_planned_when_feasible_and_never_forced(make):
    client = make()
    dish = add_dish(client)
    result = plan(client)
    ours = [m for m in result['meals'] if m['recipe_id'] == dish['recipe_id']]
    assert result['assessment']['passed'] and ours and all(.5 <= m['servings'] <= 2 for m in ours)
    # Too small for any lunch or dinner at 0.5–2 servings: dropped by the normal checks, plan still passes.
    tiny = add_dish(client, lines=[{'name': '1 egg'}], servings=2, name='Tiny egg')
    again = plan(client)
    assert again['assessment']['passed'] and tiny['recipe_id'] not in {m['recipe_id'] for m in again['meals']}


def test_allergen_and_diet_style_keep_saved_dishes_out_of_plans(make):
    client = make()
    dish = add_dish(client)
    profile = client.get('/api/profile').json()['profile']
    assert dish['recipe_id'] not in {m['recipe_id'] for m in plan(client, {**profile, 'allergens': ['egg']})['meals']}
    bacon = add_dish(client, lines=FRIED_RICE[:1] + [{'name': '100 g bacon', 'manual': {'kcal': 540, 'protein_g': 37, 'carbs_g': 1, 'fat_g': 42}}],
                     name='Bacon rice', servings=1)
    view = catalog_view(REAL, [client.get(f"/api/user-recipes/{bacon['id']}").json()])
    veg = Profile(**{**profile, 'diet_style': 'vegetarian'})
    assert bacon['recipe_id'] not in {r['id'] for r in retrieve(veg, view)}
    assert bacon['recipe_id'] in {r['id'] for r in retrieve(Profile(**profile), view)}


def test_dish_ingredients_reach_groceries_and_catalog(make):
    client = make()
    dish = add_dish(client)
    recipe = next(r for r in client.get('/api/catalog').json()['recipes'] if r['id'] == dish['recipe_id'])
    assert recipe['source'] == 'user' and {i['ingredient_id'] for i in recipe['ingredients']} == {'rice_cooked_g', 'egg', 'tomato_raw_g', 'sesame_oil', 'salt'}
    assert '_reviewed_nutrition' not in client.get('/api/catalog').json()
    result = plan(client)
    if dish['recipe_id'] in {m['recipe_id'] for m in result['meals']}:
        assert 'rice_cooked_g' in {g['ingredient_id'] for g in result['assessment']['groceries']}


def test_editing_numbers_makes_a_new_version_and_old_plans_still_resolve(make):
    client = make()
    dish = add_dish(client)
    p = client.post('/api/user-recipes/preview', json={'servings': 3, 'lines': FRIED_RICE}).json()
    edited = client.put(f"/api/user-recipes/{dish['id']}", json=save_body(p, servings=3)).json()
    assert edited['id'] != dish['id']
    assert [d['id'] for d in client.get('/api/user-recipes').json()['dishes']] == [edited['id']]
    ids = {r['id'] for r in client.get('/api/catalog').json()['recipes']}
    assert dish['recipe_id'] in ids and edited['recipe_id'] in ids   # the old version still resolves
    assert client.put(f"/api/user-recipes/{dish['id']}", json=save_body(p, servings=3)).status_code == 409
    renamed = client.put(f"/api/user-recipes/{edited['id']}", json=save_body(p, servings=3, name='Fried rice', prioritized=False)).json()
    assert renamed['id'] == edited['id'] and renamed['name'] == 'Fried rice' and not renamed['prioritized']


def test_delete_hides_the_dish_but_keeps_it_resolvable(make):
    client = make()
    dish = add_dish(client)
    assert client.delete(f"/api/user-recipes/{dish['id']}").json() == {'archived': True, 'id': dish['id']}
    assert client.get('/api/user-recipes').json()['dishes'] == []
    recipe = next(r for r in client.get('/api/catalog').json()['recipes'] if r['id'] == dish['recipe_id'])
    assert recipe['archived'] and dish['recipe_id'] not in {m['recipe_id'] for m in plan(client)['meals']}


# ---------- 2026-12-07 fixes: weight drives estimates, wrong USDA dishes, reasons ----------

def test_a_typed_weight_changes_an_estimated_line_without_asking_again(make):
    model = EstimateModel()
    client = make(model=model)
    line = {'name': 'crispy sausage', 'quantity': 4, 'unit': 'count', 'no_match': True}
    first = client.post('/api/user-recipes/preview', json={'servings': 1, 'lines': [line]}).json()['lines'][0]
    assert first['source'] == 'estimate' and first['grams'] == 10 and first['grams_basis'] == "Avo's usual weight for this amount"
    kcal = {}
    for grams in (100, 300):
        again = client.post('/api/user-recipes/preview', json={'servings': 1, 'lines': [
            {**line, 'grams': grams, 'prior_estimate': first['estimate_100g']}]}).json()['lines'][0]
        kcal[grams] = again['nutrition']['kcal']
        assert (again['kcal_low'], again['kcal_high']) == (0.8 * grams, 1.2 * grams)
    assert kcal == {100: 100, 300: 300} and len(model.calls) == 1   # the weight scales; no second model call


def test_usda_hits_that_are_another_dish_are_not_used(make):
    pizza = {'fdcId': 1, 'description': 'PIZZA HUT 14" Sausage Pizza, THIN N CRISPY Crust', 'dataType': 'SR Legacy',
             'foodNutrients': [{'nutrientNumber': '208', 'value': 323}]}
    client = make(usda=EmptyUsda([pizza]))
    p = client.post('/api/user-recipes/preview', json={'servings': 1, 'lines': [
        {'name': 'crispy sausage', 'quantity': 4, 'unit': 'count', 'no_match': True, 'grams': 100}]}).json()
    line = p['lines'][0]
    assert line['source'] == 'none' and line['per_100g'] is None
    assert 'a different dish' in line['reason'] and "isn't available" in line['reason']


def test_reason_says_when_only_the_weight_is_missing(make):
    usda = EmptyUsda([{'fdcId': 2, 'description': 'Sausage, pork, cooked', 'dataType': 'SR Legacy',
                       'foodNutrients': [{'nutrientNumber': '208', 'value': 300}]}])
    line = make(usda=usda).post('/api/user-recipes/preview', json={'servings': 1, 'lines': [
        {'name': 'sausage', 'quantity': 4, 'unit': 'count', 'no_match': True}]}).json()['lines'][0]
    assert line['source'] == 'none' and line['reason'].startswith('Found Sausage, pork, cooked, but not how much one sausage weighs.')
    # With the model available, the weight is guessed and the real per-100 g data is kept.
    guessed = make(model=EstimateModel(), usda=usda).post('/api/user-recipes/preview', json={'servings': 1, 'lines': [
        {'name': 'sausage', 'quantity': 4, 'unit': 'count', 'no_match': True}]}).json()['lines'][0]
    assert guessed['source'] == 'estimate' and guessed['nutrition']['kcal'] == 30 and 'weight guessed by Avo' in guessed['ref']


# ---------- background estimates (drafts) ----------

DRAFT = {'name': 'Egg fried rice', 'servings': 2, 'meal_types': ['lunch'], 'lines': FRIED_RICE}


def test_draft_is_estimated_in_the_background_and_never_planned(make):
    client = make()
    draft = client.post('/api/user-recipes/drafts', json=DRAFT).json()
    assert draft['status'] == 'estimating'          # the response comes back before the estimate
    listed = client.get('/api/user-recipes').json()
    assert listed['dishes'] == [] and listed['drafts'][0]['status'] == 'ready'   # TestClient runs the task after responding
    ready = client.get(f"/api/user-recipes/drafts/{draft['id']}").json()
    assert ready['preview']['per_serving']['kcal'] > 0
    assert not any(r.get('source') == 'user' for r in client.get('/api/catalog').json()['recipes'])
    saved = client.post('/api/user-recipes', json={**save_body(ready['preview'], servings=2), 'draft_id': draft['id']}).json()
    listed = client.get('/api/user-recipes').json()
    assert [d['id'] for d in listed['dishes']] == [saved['id']] and listed['drafts'] == []


def test_draft_retry_replaces_the_old_one_and_stale_jobs_show_as_failed(make, tmp_path):
    client = make()
    first = client.post('/api/user-recipes/drafts', json=DRAFT).json()
    second = client.post('/api/user-recipes/drafts', json={**DRAFT, 'replaces': first['id']}).json()
    assert [d['id'] for d in client.get('/api/user-recipes').json()['drafts']] == [second['id']]
    with sqlite3.connect(tmp_path / 'test.db') as db:   # a server restart mid-estimate leaves it "estimating"
        stuck = {**second, 'status': 'estimating', 'started_at': '2026-01-01T00:00:00+00:00'}
        db.execute('UPDATE dish_drafts SET payload=? WHERE id=?', (json.dumps(stuck), second['id']))
    assert client.get(f"/api/user-recipes/drafts/{second['id']}").json()['status'] == 'failed'
    assert client.delete(f"/api/user-recipes/drafts/{second['id']}").json()['discarded']
    assert client.get('/api/user-recipes').json()['drafts'] == []
