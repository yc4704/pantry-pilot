"""Stage 5c: a dish named in chat -> offer a close one, or draft + estimate it -> custom_meal proposal -> approve."""
import json
from copy import deepcopy
from datetime import datetime, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from app import calendar
from app.core import load_catalog
from app.custom_meal import close_match
from app.main import create_app
from app.model import ModelError
from app.presentation import english_catalog
from app.schemas import Profile

# 4 eggs (≈280 kcal), 200 g tomato (36), 1 tbsp oil (≈124): one dinner of about 440 kcal.
EGG_DINNER = [
    {'name': 'egg', 'quantity': 4, 'unit': 'count', 'kcal_per_100g_low': 130, 'kcal_per_100g_high': 150, 'protein_per_100g': 13,
     'carbs_per_100g': 1, 'fat_per_100g': 10, 'typical_grams': 200, 'allergens': ['egg']},
    {'name': 'tomato', 'quantity': 200, 'unit': 'g', 'kcal_per_100g_low': 16, 'kcal_per_100g_high': 20, 'protein_per_100g': 0.9,
     'carbs_per_100g': 3.9, 'fat_per_100g': 0.2, 'typical_grams': 200, 'allergens': []},
    {'name': 'vegetable oil', 'quantity': 1, 'unit': 'tbsp', 'kcal_per_100g_low': 880, 'kcal_per_100g_high': 888, 'protein_per_100g': 0,
     'carbs_per_100g': 0, 'fat_per_100g': 100, 'typical_grams': 14, 'allergens': []},
]


@pytest.mark.parametrize(('name', 'expected'), [
    ('番茄炒蛋', 'cn-tomato-egg-quick-rice'),
    ('西兰花炒牛肉', 'beef-and-broccoli'),
    ('牛肉西兰花', 'beef-and-broccoli'),
])
def test_chinese_dish_names_match_reviewed_catalog_titles(name, expected):
    catalog = english_catalog(load_catalog())
    match = close_match(name, catalog, Profile(), 'dinner')
    assert match and match['recipe_id'] == expected


def test_chinese_partial_names_respect_recipe_filters():
    catalog = load_catalog()
    assert close_match('番茄炒蛋', catalog, Profile(allergens=['egg']), 'dinner') is None
    assert close_match('西兰花炒牛肉', catalog, Profile(diet_style='vegan'), 'dinner') is None
    assert close_match('麻婆豆腐', catalog, Profile(), 'dinner') is None
    assert close_match('番茄', catalog, Profile(), 'dinner') is None


class ChatModel:
    """Answers the chat intent call and the one draft call; nothing live."""
    name, provider = 'test-chat', 'local'

    def __init__(self):
        self.intents, self.drafts, self.calls = [], [], []

    def ready(self):
        return True

    def complete(self, messages, schema):
        self.calls.append(schema.__name__)
        queue = self.intents if schema.__name__ == 'ChatIntent' else self.drafts
        assert schema.__name__ in ('ChatIntent', 'DraftedDish'), schema.__name__
        out = queue.pop(0)
        if isinstance(out, Exception):
            raise out
        return json.dumps(out)


class NoUsda:
    def __call__(self, url, params=None, headers=None, **kwargs):
        return httpx.Response(200, json={'foods': []}, request=httpx.Request('GET', url))


@pytest.fixture
def app5c(tmp_path, catalog, profile, meals, monkeypatch):
    monkeypatch.setattr(calendar, 'utc_now', lambda: datetime(2026, 12, 3, 17, tzinfo=timezone.utc))  # Thursday
    catalog = deepcopy(catalog)
    other = deepcopy(catalog['recipes'][0])
    other.update(id='tomato-egg-rice', title='HowToCook tomato egg rice', title_aliases=['番茄炒蛋饭'])
    catalog['recipes'].append(other)
    model = ChatModel()
    client = TestClient(create_app(catalog=catalog, db_path=tmp_path / 'state.db', model=model, nutrition_http=NoUsda()))
    data = {'profile': profile, 'meals': meals, 'week_start': '2026-11-30', 'timezone': 'America/New_York'}
    p = client.post('/api/proposals/manual', json=data).json()
    assert client.post('/api/proposals/' + p['id'] + '/approve', json={'confirm': True}).status_code == 200
    assert client.put('/api/profile', json={'version': 0, 'profile': profile}).status_code == 200
    return client, model, data


def intent(name, meal='dinner', recipe_id=None, details=None, date='2026-12-03'):
    return {'action': 'custom_dish', 'date': date, 'meal': meal, 'recipe_id': recipe_id, 'dish_name': name, 'details': details}


def chat(client, text, version=0, conversation_id=None):
    body = {'text': text, 'version': version, 'timezone': 'America/New_York'}
    if conversation_id:
        body['conversation_id'] = conversation_id
    r = client.post('/api/chat', json=body)
    assert r.status_code == 200, r.text
    return r.json()


def start(client, name='tomato egg stir-fry', date='2026-12-03', meal='dinner'):
    r = client.post('/api/custom-dishes', json={'dish_name': name, 'date': date, 'meal': meal, 'timezone': 'America/New_York'})
    assert r.status_code == 200, r.text
    return client.get('/api/user-recipes/drafts/' + r.json()['id']).json()  # background task already ran


def propose(client, draft, accept=False, date='2026-12-03', meal='dinner', version=None):
    version = version or client.get('/api/plans/latest').json()['version']
    return client.post('/api/proposals/custom-meal', json={'draft_id': draft['id'], 'date': date, 'meal': meal, 'plan_version': version,
                                                           'timezone': 'America/New_York', 'accept_off_target': accept})


def approve(client, p, save=False):
    return client.post('/api/proposals/' + p['id'] + '/approve', json={'confirm': True, 'save_dish': save})


def test_close_existing_dish_is_offered_first(app5c):
    client, model, _ = app5c
    model.intents = [intent('tomato egg stir-fry')]
    r = chat(client, 'I want tomato egg stir-fry tonight')
    assert r['action'] == 'custom_dish' and r['proposal'] is None
    assert r['custom']['match'] == {'recipe_id': 'tomato-egg-rice', 'title': 'HowToCook tomato egg rice', 'source': 'catalog'}
    assert 'use that' in r['text']
    assert model.calls == ['ChatIntent']  # nothing drafted until the user says no


def test_named_catalog_request_offers_the_dish_even_if_model_chooses_replace(app5c):
    client, model, _ = app5c
    model.intents = [{**intent(None, recipe_id='tomato-egg-rice'), 'action': 'replace'}] * 2
    offered = chat(client, 'Can I have HowToCook tomato egg rice for dinner?')
    assert offered['action'] == 'custom_dish'
    assert offered['custom']['match']['recipe_id'] == 'tomato-egg-rice'
    assert offered['proposal'] is None

    explicit_swap = chat(client, 'Replace my dinner with HowToCook tomato egg rice')
    assert explicit_swap['action'] == 'replace'
    assert client.get('/api/plans/latest').json()['version'] == 1


@pytest.mark.parametrize('text', [
    '我中午想吃番茄炒蛋',
    '今天午饭想吃番茄炒蛋',
    'I want tomato egg stir-fry for lunch',
    'For my dinner on 2026-12-03 (now Rice Egg): 我中午想吃番茄炒蛋',
])
def test_explicit_lunch_wins_over_wrong_model_slot_and_offer_can_be_adjusted(app5c, text):
    client, model, _ = app5c
    model.intents = [intent('番茄炒蛋', meal='dinner')]
    response = chat(client, text)
    assert response['custom']['meal'] == 'lunch'
    assert response['custom']['match']['recipe_id'] == 'tomato-egg-rice'
    assert {'lunch', 'dinner'} <= set(response['custom']['meal_choices'])
    assert client.get('/api/plans/latest').json()['version'] == 1


def test_two_explicit_meals_ask_for_a_choice_instead_of_guessing(app5c):
    client, model, _ = app5c
    model.intents = [intent('番茄炒蛋', meal='dinner')]
    response = chat(client, '我中午或者晚上想吃番茄炒蛋')
    assert response['action'] == 'clarify' and 'Which meal' in response['text']
    assert response['custom'] is None and response['proposal'] is None


def test_named_option_explains_same_day_family_conflict(tmp_path):
    from evaluation.v1.common import fixed_clock
    from scripts.seed_mobile_demo import demo_client, ensure_demo_week

    path = tmp_path / 'demo.db'
    with fixed_clock(datetime(2026, 12, 8, 17, tzinfo=timezone.utc)):
        ensure_demo_week(path, 'America/New_York')
        client = demo_client(path)
        params = {'date': '2026-12-08', 'meal': 'lunch', 'plan_version': 1,
                  'timezone': 'America/New_York', 'requested_recipe_id': 'cn-tomato-egg-quick-rice'}
        response = client.post('/api/proposals/replace-options', json=params)
        assert response.status_code == 200
        blocked = response.json()['blocked_request']
        assert blocked['title'] == 'Tomato egg with ready-cooked rice'
        assert blocked['conflicts'][0]['meal'] == 'dinner'
        assert blocked['conflicts'][0]['title'] == 'Tomato egg rice with chicken'
        assert 'already has' in blocked['reason']
        assert client.get('/api/plans/latest').json()['version'] == 1


def test_chat_asks_for_the_meal_and_refuses_past_days(app5c):
    client, model, _ = app5c
    model.intents = [intent('mapo tofu', meal=None), intent('mapo tofu', date='2026-12-01')]
    first = chat(client, 'I want mapo tofu')
    assert first['action'] == 'clarify' and 'Which meal' in first['text']
    second = chat(client, 'mapo tofu on Tuesday', version=first['version'], conversation_id=first['conversation_id'])
    assert second['action'] == 'clarify' and 'read-only' in second['text']
    assert client.post('/api/custom-dishes', json={'dish_name': 'x', 'date': '2026-12-01', 'meal': 'dinner',
                                                   'timezone': 'America/New_York'}).status_code == 409


def test_no_match_drafts_in_one_call_and_totals_are_the_sum_of_lines(app5c):
    client, model, _ = app5c
    model.intents = [intent('shakshuka')]
    r = chat(client, 'I want shakshuka tonight')
    assert r['custom']['match'] is None
    model.drafts = [{'servings': 1, 'minutes': 20, 'lines': EGG_DINNER}]
    draft = start(client, 'shakshuka')
    assert draft['status'] == 'ready', draft
    assert model.calls == ['ChatIntent', 'DraftedDish']  # one draft call; no separate estimate call
    preview = draft['preview']
    assert [l['name'] for l in preview['lines']] == ['egg', 'tomato', 'vegetable oil']
    for key in ('kcal', 'protein_g', 'carbs_g', 'fat_g'):
        assert preview['total'][key] == pytest.approx(sum(l['nutrition'][key] for l in preview['lines']), abs=0.2)
    assert 430 <= preview['per_serving']['kcal'] <= 450
    # Chat drafts never show up as My dishes drafts.
    assert client.get('/api/user-recipes').json() == {'dishes': [], 'drafts': []}


def test_custom_meal_one_off_shows_on_today_but_not_in_my_dishes(app5c):
    client, model, _ = app5c
    model.drafts = [{'servings': 1, 'minutes': 20, 'lines': EGG_DINNER}]
    draft = start(client, 'shakshuka')
    p = propose(client, draft)
    assert p.status_code == 200, p.text
    p = p.json()
    assert p['kind'] == 'custom_meal' and p['replacement_found'] and p['assessment']['passed'] and p['fit']['status'] == 'fits'
    rid = 'user:' + p['custom_record']['id']
    assert p['changes'] == [{'day': 4, 'meal': 'dinner', 'recipe_id': 'rice-egg', 'new_recipe_id': rid, 'before': 1, 'after': 1.0}]
    assert client.get('/api/user-recipes').json()['dishes'] == []  # nothing stored before approval
    assert approve(client, p).status_code == 200
    today = client.get('/api/today', params={'date': '2026-12-03', 'timezone': 'America/New_York'}).json()
    dinner = next(m for m in today['meals'] if m['meal'] == 'dinner')
    assert dinner['recipe_id'] == rid and dinner['title'] == 'shakshuka'
    assert dinner['planned']['kcal'] == pytest.approx(p['custom_record']['nutrition_per_serving']['kcal'], abs=0.01)
    # One-off: hidden from My dishes and never offered by later planning; the draft is gone.
    assert client.get('/api/user-recipes').json() == {'dishes': [], 'drafts': []}
    assert client.get('/api/user-recipes/drafts/' + draft['id']).status_code == 404
    friday = client.post('/api/proposals/replace-options', json={'date': '2026-12-04', 'meal': 'dinner', 'plan_version': 2,
                                                                'timezone': 'America/New_York'}).json()
    assert rid not in {o['recipe_id'] for o in friday['options']}


def test_also_save_to_my_dishes(app5c):
    client, model, _ = app5c
    model.drafts = [{'servings': 1, 'minutes': 20, 'lines': EGG_DINNER}]
    p = propose(client, start(client, 'shakshuka')).json()
    assert approve(client, p, save=True).status_code == 200
    dishes = client.get('/api/user-recipes').json()['dishes']
    assert [d['name'] for d in dishes] == ['shakshuka'] and dishes[0]['prioritized'] is False


def test_off_target_dish_needs_the_users_choice(app5c):
    client, model, _ = app5c
    heavy = deepcopy(EGG_DINNER)
    heavy[2].update(quantity=6, typical_grams=84)  # 6 tbsp oil: ≈ 740 kcal more
    model.drafts = [{'servings': 1, 'minutes': 20, 'lines': heavy}]
    draft = start(client, 'oily shakshuka')
    p = propose(client, draft).json()
    assert not p['replacement_found'] and p['status'] == 'needs_changes' and p['fit']['status'] == 'over'
    assert p['off_target_days'] == {}
    assert approve(client, p).status_code in (409, 422)
    p = propose(client, draft, accept=True).json()
    assert p['replacement_found'] and p['user_accepted'] and p['assessment']['passed']
    assert approve(client, p).status_code == 200
    plan = client.get('/api/plans/latest').json()
    assert plan['off_target_days']['4']['reason'].endswith('kcal over')


def test_allergen_blocks_saving_and_planning(app5c):
    client, model, data = app5c
    assert client.put('/api/profile', json={'version': 1, 'profile': {**data['profile'], 'allergens': ['egg']}}).status_code == 200
    model.drafts = [{'servings': 1, 'minutes': 20, 'lines': EGG_DINNER}]
    r = propose(client, start(client, 'shakshuka'))
    assert r.status_code == 422 and 'egg' in r.text
    assert client.get('/api/plans/latest').json()['version'] == 1


def test_model_failure_leaves_a_retryable_draft(app5c):
    client, model, _ = app5c
    model.drafts = [ModelError('busy', code='model_rate_limited', status=429, retryable=True, retry_after=30)]
    draft = start(client, 'shakshuka')
    assert draft['status'] == 'failed' and 'busy' in draft['error'].lower()
    assert propose(client, draft).status_code == 422


def test_logging_undo_and_stale_approval_recheck(app5c):
    client, model, _ = app5c
    model.drafts = [{'servings': 1, 'minutes': 20, 'lines': EGG_DINNER}]
    draft = start(client, 'shakshuka')
    stale = propose(client, draft).json()
    # A log after the proposal makes it stale: approval re-checks and refuses.
    log = {'date': '2026-12-03', 'meal': 'breakfast', 'portion': 1, 'plan_version': 1, 'timezone': 'America/New_York'}
    assert client.put('/api/meal-logs', json=log).status_code == 200
    assert approve(client, stale).status_code == 409
    p = propose(client, draft).json()
    assert approve(client, p).status_code == 200
    kcal = p['custom_record']['nutrition_per_serving']['kcal']
    eaten = client.put('/api/meal-logs', json={**log, 'meal': 'dinner', 'plan_version': 2}).json()
    assert eaten['eaten']['kcal'] == pytest.approx(kcal, abs=0.01)
    undo = client.delete('/api/meal-logs', params={'date': '2026-12-03', 'meal': 'dinner', 'plan_version': 2,
                                                    'timezone': 'America/New_York'})
    assert undo.status_code == 200, undo.text
