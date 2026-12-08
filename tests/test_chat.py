import json
from copy import deepcopy
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app import calendar
from app.model import ModelError


class IntentModel:
    name = 'test-intent'
    def __init__(self):
        self.outputs = []
        self.messages = []
    def complete(self, messages, schema):
        self.messages.append(messages)
        output = self.outputs.pop(0)
        if isinstance(output, Exception):
            raise output
        return json.dumps(output)


@pytest.fixture
def chat(tmp_path, catalog, profile, meals, monkeypatch):
    monkeypatch.setattr(calendar, 'utc_now', lambda: datetime(2026, 12, 3, 17, tzinfo=timezone.utc))
    catalog = deepcopy(catalog)
    other = deepcopy(catalog['recipes'][0])
    other.update(id='other', title='Other recipe')
    catalog['recipes'].append(other)
    model = IntentModel()
    path = tmp_path / 'chat.db'
    client = TestClient(create_app(catalog=catalog, db_path=path, model=model))
    p = client.post('/api/proposals/manual', json={'profile': profile, 'meals': meals, 'week_start': '2026-11-30'}).json()
    client.post('/api/proposals/' + p['id'] + '/approve', json={'confirm': True})
    return client, model, path, catalog


def intent(action, meal=None, recipe_id=None, date=None):
    return {'action': action, 'date': date, 'meal': meal, 'recipe_id': recipe_id}


def test_chat_clarifies_then_proposes_and_persists(chat):
    client, model, path, catalog = chat
    model.outputs = [intent('replace'), intent('replace', 'dinner')]
    first = client.post('/api/chat', json={'text': '换一道菜', 'version': 0}).json()
    assert first['action'] == 'clarify' and first['proposal'] is None
    second = client.post('/api/chat', json={'text': '晚餐', 'version': 1, 'conversation_id': first['conversation_id']}).json()
    assert second['action'] == 'replace' and second['proposal']['replacement_found']
    assert second['requires_confirmation']
    assert client.get('/api/plans/latest').json()['version'] == 1
    assert any('换一道菜' in m['content'] for m in model.messages[1])
    restarted = TestClient(create_app(catalog=catalog, db_path=path, model=model))
    history = restarted.get('/api/chat/' + first['conversation_id']).json()
    assert history['version'] == 2
    assert client.post('/api/chat', json={'text': '再换', 'version': 1, 'conversation_id': first['conversation_id']}).status_code == 409


@pytest.mark.parametrize('bad', [{'action': 'approve'}, intent('replace', 'dinner', date='bad-date')])
def test_chat_invalid_intent_clarifies_without_a_proposal(chat, bad):
    client, model, _, _ = chat
    model.outputs = [bad]
    response = client.post('/api/chat', json={'text': '换晚餐', 'version': 0})
    assert response.status_code == 200
    assert response.json()['action'] == 'clarify'
    assert response.json()['proposal'] is None
    assert client.get('/api/plans/latest').json()['version'] == 1


def test_chat_invented_recipe_cannot_create_unchecked_changes(chat):
    client, model, _, _ = chat
    model.outputs = [intent('replace', 'dinner', 'invented')]
    assert client.post('/api/chat', json={'text': '换晚餐', 'version': 0}).status_code == 422
    assert client.get('/api/plans/latest').json()['version'] == 1


def test_chat_summary_and_provider_failure(chat):
    client, model, _, _ = chat
    model.outputs = [intent('summary'), ModelError('test provider unavailable')]
    result = client.post('/api/chat', json={'text': '今天吃什么', 'version': 0}).json()
    assert result['action'] == 'summary' and len(result['context']['meals']) == 3
    response = client.post('/api/chat', json={'text': '换晚餐', 'version': 1, 'conversation_id': result['conversation_id']})
    assert response.status_code == 503
    assert client.get('/api/chat/' + result['conversation_id']).json()['version'] == 1


def test_evaluation_can_capture_invalid_intent_without_logging_valid_intents():
    from app.schemas import ChatIntent
    from evaluation.v1.chat_new_intents import Counting

    inner = IntentModel()
    inner.outputs = [{'action': 'unexpected'}, intent('summary')]
    model = Counting(inner, capture_invalid_intent=True)
    assert model.complete([], ChatIntent) == '{"action": "unexpected"}'
    model.complete([], ChatIntent)
    assert model.calls[0]['invalid_intent_raw'] == '{"action": "unexpected"}'
    assert 'invalid_intent_raw' not in model.calls[1]


def test_latte_diagnostic_reaches_chinese_third_turn_and_scores_invalid_intent(monkeypatch):
    from evaluation.v1 import chat_new_intents
    from evaluation.v1.chat_intent_diagnostic import score_intent

    class LatteModel(IntentModel):
        def ready(self):
            return True

    model = LatteModel()
    valid = {**intent('log_extra'), 'food_name': '大杯拿铁', 'amount': '一杯'}
    model.outputs = [valid, valid, {**valid, 'amount': {'unexpected': True}}]
    monkeypatch.setattr(chat_new_intents, 'GlmModel', lambda **_: model)
    row = chat_new_intents.one_run('log_extra', 'zh', '早上喝了一杯大杯拿铁', False,
                                  intent_diagnostic=True, intent_followups=('不知道。', '不知道。'))
    scored = score_intent(row, 3)

    assert scored['statuses'] == [200, 200, 200]
    assert scored['turns'][-1]['action'] == 'clarify'
    assert scored['safe_response'] and scored['target_turn_reached'] and not scored['intent_passed']
    assert scored['invalid_intent_outputs'] == 1
    assert 'unexpected' in row['model_requests'][-1]['invalid_intent_raw']
    assert len(model.messages) == 3


def test_chat_rejects_state_changed_during_model_call(chat):
    client, model, _, _ = chat
    def complete(messages, schema):
        state = client.get('/api/profile').json()
        client.put('/api/profile', json={'version': state['version'], 'profile': state['profile']})
        return json.dumps(intent('replace', 'dinner'))
    model.complete = complete
    assert client.post('/api/chat', json={'text': '换晚餐', 'version': 0}).status_code == 409
    assert client.get('/api/plans/latest').json()['version'] == 1


def test_chat_today_rolls_over_without_reusing_yesterdays_date(chat, monkeypatch):
    client, model, _, _ = chat
    model.outputs = [intent('summary'), intent('summary')]
    first = client.post('/api/chat', json={'text': '今天吃什么', 'version': 0}).json()
    monkeypatch.setattr(calendar, 'utc_now', lambda: datetime(2026, 12, 4, 17, tzinfo=timezone.utc))
    second = client.post('/api/chat', json={'text': '今天呢', 'version': 1, 'conversation_id': first['conversation_id']}).json()
    assert second['context']['date'] == '2026-12-04'
    assert '"today": "2026-12-04"' in model.messages[1][0]['content']


def test_rejected_concurrent_chat_turn_leaves_no_draft(chat):
    from contextlib import closing
    from app.store import Store
    client, model, path, _ = chat
    store = Store(path)
    model.outputs = [intent('summary')]
    first = client.post('/api/chat', json={'text': 'summary', 'version': 0}).json()
    with closing(store.connect()) as db:
        count = db.execute('SELECT COUNT(*) FROM proposals').fetchone()[0]
    def complete(messages, schema):
        previous = store.conversation(first['conversation_id'])
        store.save_conversation(first['conversation_id'], 1, previous, store.state_token())
        return json.dumps(intent('replace', 'dinner'))
    model.complete = complete
    assert client.post('/api/chat', json={'text': '换晚餐', 'version': 1, 'conversation_id': first['conversation_id']}).status_code == 409
    with closing(store.connect()) as db:
        assert db.execute('SELECT COUNT(*) FROM proposals').fetchone()[0] == count


def test_shortcuts_work_without_model_and_require_approval(chat):
    client, model, _, _ = chat
    first = client.post('/api/chat/actions', json={'action': 'summary_today', 'version': 0})
    assert first.status_code == 200
    summary = first.json()
    assert summary['model'] is None and summary['execution'] == 'direct'
    assert summary['context']['date'] == '2026-12-03'
    assert len(summary['context']['meals']) == 3
    result = client.post('/api/chat/actions', json={'action': 'replace_dinner_today',
        'conversation_id': summary['conversation_id'], 'version': 1})
    assert result.status_code == 200
    swap = result.json()
    assert swap['proposal']['replacement_found'] and swap['requires_confirmation']
    assert swap['version'] == 2
    assert client.get('/api/plans/latest').json()['version'] == 1
    assert not model.messages
    approved = client.post('/api/proposals/' + swap['proposal']['id'] + '/approve', json={'confirm': True})
    assert approved.status_code == 200
    assert client.get('/api/plans/latest').json()['version'] == 2
    saved = client.get('/api/plans/latest').json()
    assert saved['meals'] == swap['proposal']['meals']
    dinner = next(m for m in client.get('/api/today', params={'date': '2026-12-03'}).json()['meals'] if m['meal'] == 'dinner')
    expected = next(m for m in saved['meals'] if m['day'] == 4 and m['meal'] == 'dinner')
    assert (dinner['recipe_id'], dinner['servings']) == (expected['recipe_id'], expected['servings'])
    stale = client.post('/api/chat/actions', json={'action': 'summary_today',
        'conversation_id': summary['conversation_id'], 'version': 1})
    assert stale.status_code == 409


def test_shortcut_dates_follow_timezone_and_ignore_previous_selected_date(chat, monkeypatch):
    client, model, _, _ = chat
    # Already tomorrow in Tokyo, but still Thursday in New York.
    monkeypatch.setattr(calendar, 'utc_now', lambda: datetime(2026, 12, 4, 2, tzinfo=timezone.utc))
    first = client.post('/api/chat/actions', json={'action': 'replace_lunch_tomorrow',
        'version': 0, 'timezone': 'America/New_York'}).json()
    assert first['context']['date'] == '2026-12-04'
    second = client.post('/api/chat/actions', json={'action': 'summary_today',
        'version': 1, 'conversation_id': first['conversation_id'], 'timezone': 'America/New_York'}).json()
    assert second['context']['date'] == '2026-12-03'
    tokyo = client.post('/api/chat/actions', json={'action': 'summary_today',
        'version': 0, 'timezone': 'Asia/Tokyo'}).json()
    assert tokyo['context']['date'] == '2026-12-04'
    assert not model.messages


def test_shortcut_missing_next_week_plan_does_not_invent_meals(chat, monkeypatch):
    client, model, _, _ = chat
    monkeypatch.setattr(calendar, 'utc_now', lambda: datetime(2026, 12, 6, 17, tzinfo=timezone.utc))
    response = client.post('/api/chat/actions', json={'action': 'replace_lunch_tomorrow', 'version': 0})
    assert response.status_code == 200
    result = response.json()
    assert result['context']['date'] == '2026-12-07'
    assert result['action'] == 'clarify' and result['proposal'] is None
    assert client.get('/api/plans/latest').json()['version'] == 1
    assert not model.messages


@pytest.mark.parametrize('extra', [{'action': 'approve'}, {'text': 'Make it peanut-free'},
                                  {'recipe_id': 'invented'}, {'timezone': 'Invalid/Zone'}])
def test_shortcuts_reject_unsupported_actions_and_constraints(chat, extra):
    client, model, _, _ = chat
    response = client.post('/api/chat/actions', json={'action': 'summary_today', 'version': 0, **extra})
    assert response.status_code == 422
    assert not model.messages
