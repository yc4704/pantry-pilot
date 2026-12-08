"""Stage 6: off-plan food, counted everywhere, with a strict remaining-meal adjustment."""
import json
from copy import deepcopy
from datetime import datetime, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from app import calendar
from app.main import create_app
from app.model import ModelError

TZ = 'America/New_York'
TODAY = '2026-12-03'  # Thursday


class Model:
    name, provider = 'test', 'local'

    def __init__(self):
        self.intents, self.estimates, self.calls = [], [], []

    def ready(self):
        return True

    def complete(self, messages, schema):
        self.calls.append(schema.__name__)
        queue = self.intents if schema.__name__ == 'ChatIntent' else self.estimates
        out = queue.pop(0)
        if isinstance(out, Exception):
            raise out
        if schema.__name__ == 'DishEstimate' and out == 'cake':
            out = {'lines': [{'index': 0, 'kcal_per_100g_low': 300, 'kcal_per_100g_high': 400, 'protein_per_100g': 5,
                              'carbs_per_100g': 50, 'fat_per_100g': 15, 'typical_grams': 100, 'allergens': []}]}
        return json.dumps(out)


class NoUsda:
    def __call__(self, url, params=None, headers=None, **kwargs):
        return httpx.Response(200, json={'foods': []}, request=httpx.Request('GET', url))


@pytest.fixture
def day(tmp_path, catalog, profile, meals, monkeypatch):
    monkeypatch.setattr(calendar, 'utc_now', lambda: datetime(2026, 12, 3, 17, tzinfo=timezone.utc))
    catalog = deepcopy(catalog)
    light = deepcopy(catalog['recipes'][0])
    light.update(id='light', title='Light rice and eggs', nutrition_per_serving={'kcal': 250, 'protein_g': 20, 'carbs_g': 30, 'fat_g': 8})
    catalog['recipes'].append(light)
    tiny = deepcopy(light)
    tiny.update(id='tiny', title='Tiny side', nutrition_per_serving={'kcal': 50, 'protein_g': 2, 'carbs_g': 8, 'fat_g': 1})
    catalog['recipes'].append(tiny)
    model = Model()
    client = TestClient(create_app(catalog=catalog, db_path=tmp_path / 'state.db', model=model, nutrition_http=NoUsda()))
    # Plan: 3 x 500 kcal / 20 g protein = 1500 / 60 inside 1400–1600, protein min 50.
    p = client.post('/api/proposals/manual', json={'profile': profile, 'meals': meals, 'week_start': '2026-11-30', 'timezone': TZ}).json()
    assert client.post('/api/proposals/' + p['id'] + '/approve', json={'confirm': True}).status_code == 200
    other = [{'id': 'bar1', 'name': 'Protein bar', 'quantity': 3, 'unit': 'count',
              'nutrition_per_unit': {'kcal': 200, 'protein_g': 20, 'carbs_g': 22, 'fat_g': 7}, 'source': 'label', 'label_note': None}]
    assert client.put('/api/profile', json={'version': 0, 'profile': {**profile, 'pantry_other': other}}).status_code == 200
    return client, model, profile


def today(client):
    return client.get('/api/today', params={'date': TODAY, 'timezone': TZ}).json()


def preview(client, **kw):
    r = client.post('/api/extra-logs/preview', json={'date': TODAY, 'timezone': TZ, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def save(client, draft, **kw):
    body = {'date': TODAY, 'timezone': TZ, 'plan_version': 1, 'name': draft['name'], 'amount': draft['amount'], 'unit': draft['unit'],
            'nutrition': draft['nutrition'], 'kcal_low': draft['kcal_low'], 'kcal_high': draft['kcal_high'],
            'source': draft['source'], 'source_ref': draft.get('source_ref'), **kw}
    return client.post('/api/extra-logs', json=body)


def settings(client):
    return client.get('/api/profile').json()['profile']


def test_kitchen_label_extra_changes_eaten_projected_and_pantry(day):
    client, _, _ = day
    before = today(client)
    draft = preview(client, text='1 protein bar')
    assert draft['source'] == 'label' and draft['nutrition']['kcal'] == 200
    assert draft['pantry_other']['id'] == 'bar1' and draft['pantry_other']['take_amount'] == 1
    r = save(client, draft, take_other_id='bar1', take_amount=1)
    assert r.status_code == 200, r.text
    body = r.json()
    after = today(client)
    assert after['eaten']['kcal'] == before['eaten']['kcal'] + 200
    assert after['projected']['kcal'] == before['projected']['kcal'] + 200
    assert after['eaten_extras']['kcal'] == 200 and [x['name'] for x in after['extras']] == ['protein bar']
    assert next(o for o in settings(client)['pantry_other'] if o['id'] == 'bar1')['quantity'] == 2
    # 1700 kcal > 1600: the adjustment shrinks unlogged meals but keeps protein ≥ 50 and kcal ≥ 1400.
    p = body['adjustment']
    assert p and p['kind'] == 'extra_adjust' and p['assessment']['passed']
    assert 1400 <= p['projected']['kcal'] <= 1600 and p['projected']['protein_g'] >= 50
    assert body['left_kcal'] == 1400 and body['next_meal'] == 'breakfast'
    # Undo restores totals and the kitchen; the adjustment is now stale.
    undo = client.delete('/api/extra-logs/' + body['extra']['id'], params={'timezone': TZ})
    assert undo.status_code == 200, undo.text
    assert today(client)['eaten'] == before['eaten'] and today(client)['extras'] == []
    assert next(o for o in settings(client)['pantry_other'] if o['id'] == 'bar1')['quantity'] == 3
    assert client.post('/api/proposals/' + p['id'] + '/approve', json={'confirm': True}).status_code == 409


def test_last_item_taken_is_given_back_whole(day):
    client, _, _ = day
    draft = preview(client, text='3 protein bars')
    body = save(client, draft, take_other_id='bar1', take_amount=3, wants_adjust=False).json()
    assert body['adjustment'] is None and not any(o['id'] == 'bar1' for o in settings(client)['pantry_other'])
    client.delete('/api/extra-logs/' + body['extra']['id'], params={'timezone': TZ})
    restored = next(o for o in settings(client)['pantry_other'] if o['id'] == 'bar1')
    assert restored['quantity'] == 3 and restored['nutrition_per_unit']['kcal'] == 200


def test_estimate_stores_its_range_and_checks_use_the_middle(day):
    client, model, _ = day
    model.estimates = ['cake']
    draft = preview(client, text='1 slice of cake')
    assert draft['source'] == 'estimate' and draft['kcal_low'] == 300 and draft['kcal_high'] == 400
    assert draft['nutrition']['kcal'] == 350
    extra = save(client, draft, wants_adjust=False).json()['extra']
    assert (extra['kcal_low'], extra['nutrition']['kcal'], extra['kcal_high']) == (300, 350, 400)
    assert today(client)['eaten_extras']['kcal'] == 350


def test_point_estimate_becomes_a_range_without_changing_logged_calories(day):
    client, model, _ = day
    model.estimates = [{'lines': [{'index': 0, 'kcal_per_100g_low': 536, 'kcal_per_100g_high': 536,
                                 'protein_per_100g': 5, 'carbs_per_100g': 52, 'fat_per_100g': 30,
                                 'typical_grams': 100, 'allergens': []}]}]
    draft = preview(client, text='一包薯片')
    assert draft['source'] == 'estimate'
    assert (draft['kcal_low'], draft['nutrition']['kcal'], draft['kcal_high']) == (482.4, 536, 589.6)
    extra = save(client, draft, wants_adjust=False).json()['extra']
    assert (extra['kcal_low'], extra['nutrition']['kcal'], extra['kcal_high']) == (482.4, 536, 589.6)


def test_vague_input_asks_at_most_two_questions(day):
    client, model, _ = day
    assert [n['field'] for n in preview(client, text='pizza')['needs']] == ['amount']
    model.estimates = [ModelError('busy', code='model_rate_limited', status=429)]
    vague = preview(client, text='2 mystery snacks')
    assert [n['field'] for n in vague['needs']] == ['kcal'] and vague['nutrition'] is None
    typed = preview(client, text='2 mystery snacks', kcal=180)
    assert typed['source'] == 'label' and typed['nutrition']['kcal'] == 180 and typed['needs'] == []


def test_no_proposal_when_minimums_cannot_hold(day):
    client, _, _ = day
    # A 900 kcal extra: the remaining meals can't drop to ≤ 700 kcal and still give ≥ 50 g protein... unless
    # portions shrink. Log breakfast and lunch first so only dinner (≥ 30 g protein needed) can change.
    for meal in ('breakfast', 'lunch'):
        assert client.put('/api/meal-logs', json={'date': TODAY, 'meal': meal, 'portion': 1, 'plan_version': 1, 'timezone': TZ}).status_code == 200
    draft = {'name': 'burger', 'amount': 1, 'unit': 'count', 'nutrition': {'kcal': 900, 'protein_g': 5, 'carbs_g': 60, 'fat_g': 50},
             'kcal_low': 900, 'kcal_high': 900, 'source': 'label'}
    body = save(client, draft).json()
    assert body['adjustment'] is None
    assert body['note'].startswith("Your remaining meals can't be adjusted without going below your minimum")
    assert client.get('/api/plans/latest').json()['version'] == 1


def test_every_check_counts_extras(day):
    client, _, _ = day
    draft = {'name': 'cake', 'amount': 1, 'unit': 'count', 'nutrition': {'kcal': 300, 'protein_g': 2, 'carbs_g': 40, 'fat_g': 12},
             'kcal_low': 300, 'kcal_high': 300, 'source': 'label'}
    assert save(client, draft, wants_adjust=False).status_code == 200
    # The change-meal list sees 300 kcal already eaten.
    options = client.post('/api/proposals/replace-options', json={'date': TODAY, 'meal': 'dinner', 'plan_version': 1, 'timezone': TZ}).json()
    assert options['eaten']['kcal'] == 300 and options['window']['kcal_max'] == 1600 - 300 - 1000
    # Week and latest assessments count it (1800 > 1600 on Thursday).
    week = client.get('/api/plans/week', params={'week_start': '2026-11-30', 'timezone': TZ}).json()
    assert any(v['code'] == 'calories' and v['day'] == 4 for v in week['plan']['assessment']['violations'])
    # Meal logs stay meal logs.
    assert client.get('/api/meal-logs', params={'date': TODAY, 'timezone': TZ}).json() == []


def test_day_kept_off_target_by_choice_still_adjusts_on_real_totals(day):
    client, _, _ = day
    heavy = client.post('/api/proposals/replace-meal', json={'date': TODAY, 'meal': 'dinner', 'plan_version': 1, 'timezone': TZ,
                                                             'recipe_id': 'tiny', 'accept_off_target': True}).json()
    # Even 4 servings (200 kcal) leave the day under 1400: kept by choice.
    assert heavy['user_accepted'] and client.post('/api/proposals/' + heavy['id'] + '/approve', json={'confirm': True}).status_code == 200
    draft = {'name': 'chips', 'amount': 1, 'unit': 'count', 'nutrition': {'kcal': 500, 'protein_g': 5, 'carbs_g': 50, 'fat_g': 30},
             'kcal_low': 500, 'kcal_high': 500, 'source': 'label'}
    body = client.post('/api/extra-logs', json={'date': TODAY, 'timezone': TZ, 'plan_version': 2, **draft}).json()
    assert body['out_of_range']  # 1700 > 1600 even though the day was waived for being under


def test_past_dates_and_stale_versions_return_409(day):
    client, _, _ = day
    draft = {'name': 'cake', 'amount': 1, 'unit': 'count', 'nutrition': {'kcal': 300, 'protein_g': 2, 'carbs_g': 40, 'fat_g': 12},
             'kcal_low': 300, 'kcal_high': 300, 'source': 'label'}
    assert save(client, draft, date='2026-12-02').status_code == 409
    assert save(client, draft, plan_version=7).status_code == 409
    extra = save(client, draft, wants_adjust=False).json()['extra']
    calendar.utc_now = lambda: datetime(2026, 12, 4, 17, tzinfo=timezone.utc)
    assert client.delete('/api/extra-logs/' + extra['id'], params={'timezone': TZ}).status_code == 409


def test_chat_returns_a_card_and_never_writes(day):
    client, model, _ = day
    model.intents = [{'action': 'log_extra', 'date': TODAY, 'meal': None, 'recipe_id': None, 'food_name': 'protein bar', 'amount': '1'}]
    r = client.post('/api/chat', json={'text': 'I had a protein bar', 'version': 0, 'timezone': TZ})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body['action'] == 'log_extra' and body['extra']['source'] == 'label' and body['extra']['nutrition']['kcal'] == 200
    assert body['proposal'] is None and today(client)['extras'] == []
    assert next(o for o in settings(client)['pantry_other'] if o['id'] == 'bar1')['quantity'] == 3
    model.intents = [{'action': 'log_extra', 'date': '2026-12-02', 'meal': None, 'recipe_id': None, 'food_name': 'cake', 'amount': '1 slice'}]
    past = client.post('/api/chat', json={'text': 'I had cake yesterday', 'version': body['version'], 'conversation_id': body['conversation_id'],
                                          'timezone': TZ}).json()
    assert past['action'] == 'clarify' and 'today only' in past['text']


@pytest.mark.parametrize('text, expected', [
    ('One medium cup, about 500 ml Boba milk tea', (500, 'ml', 'medium Boba milk tea')),
    ('a medium boba milk tea, 30% sugar', (1, 'count', 'medium boba milk tea, 30% sugar')),
    ('medium Boba milk tea', (1, 'count', 'medium Boba milk tea')),
    ('1 medium boba milk tea', (1, 'count', 'medium boba milk tea')),
    ('一杯 奶茶', (1, 'count', '奶茶')),
    ('中杯三分糖奶茶', (1, 'count', '中杯三分糖奶茶')),
    ('500毫升 奶茶', (500, 'ml', '奶茶')),
    ('两块饼干', (2, 'count', '饼干')),
    ('half a bagel', (.5, 'count', 'bagel')),
    ('a bag of potato chips', (1, 'count', 'potato chips')),
    ('a bag bag of potato chips', (1, 'count', 'potato chips')),
    ('2 large bags of chips', (2, 'count', 'large chips')),
    ('一包薯片', (1, 'count', '薯片')),
    ('一包包子', (1, 'count', '包子')),
    ('2 slices pizza', (2, 'slice', 'pizza')),
    ('a cup of coffee', (1, 'cup', 'coffee')),
    ('pizza', (None, None, 'pizza')),
])
def test_off_plan_amounts_said_in_words_are_read(text, expected):
    from app.extras import parse_extra_amount
    assert parse_extra_amount(text) == expected


def test_chat_amount_follow_up_is_read_and_never_asks_a_third_time(day):
    """§4.2 live finding: the model folded the answer to "how much" into food_name, so the same question looped."""
    client, model, _ = day
    vague = {'action': 'log_extra', 'date': TODAY, 'meal': None, 'recipe_id': None, 'food_name': 'boba milk tea', 'amount': None}
    model.intents = [vague, {**vague, 'food_name': 'One medium cup, about 500 ml Boba milk tea'}]
    model.estimates = ['cake']  # any estimate: the point is that the second turn has an amount and gives a card
    first = client.post('/api/chat', json={'text': 'I had a boba milk tea', 'version': 0, 'timezone': TZ}).json()
    assert first['extra']['needs'][0]['field'] == 'amount'
    second = client.post('/api/chat', json={'text': 'One medium cup, about 500 ml.', 'version': first['version'],
                                            'conversation_id': first['conversation_id'], 'timezone': TZ}).json()
    assert second['extra']['needs'] == [] and (second['extra']['amount'], second['extra']['unit']) == (500, 'ml')
    assert second['extra']['name'] == 'medium Boba milk tea' and second['extra']['kcal_low'] < second['extra']['kcal_high']
    # Even if the amount can never be read, Avo asks at most twice, then points to the card's Edit.
    conv = {'version': second['version'], 'conversation_id': second['conversation_id'], 'timezone': TZ}
    texts = []
    model.intents = [vague, vague, vague]
    for _ in range(3):
        r = client.post('/api/chat', json={**conv, 'text': 'not sure'}).json()
        conv.update(version=r['version'])
        texts.append(r['text'])
    assert sum(t.endswith('?') for t in texts) == 2 and 'Tap Edit on the card' in texts[2]
    assert texts[0] != texts[1]
    assert today(client)['extras'] == []


def test_second_calorie_question_offers_a_different_way_to_answer(day):
    client, model, _ = day
    intent = {'action': 'log_extra', 'date': TODAY, 'meal': None, 'recipe_id': None,
              'food_name': 'latte', 'amount': 'a large cup'}
    model.intents = [intent] * 3
    model.estimates = [ModelError('temporarily unavailable', code='model_timeout')] * 3
    conversation = {'version': 0, 'timezone': TZ}
    turns = []
    for text in ('I had a large latte', "I don't know", "I don't know"):
        body = client.post('/api/chat', json={**conversation, 'text': text}).json()
        turns.append(body['text'])
        conversation.update(version=body['version'], conversation_id=body['conversation_id'])
    assert turns[0].endswith('?') and 'package or menu' in turns[1]
    assert 'Tap Edit on the card' in turns[2]
