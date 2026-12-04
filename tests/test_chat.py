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


@pytest.mark.parametrize('bad', [intent('replace', 'dinner', 'invented'), {'action': 'approve'}, intent('replace', 'dinner', date='bad-date')])
def test_chat_model_output_cannot_create_unchecked_changes(chat, bad):
    client, model, _, _ = chat
    model.outputs = [bad]
    response = client.post('/api/chat', json={'text': '换晚餐', 'version': 0})
    assert response.status_code in (422, 503)
    assert client.get('/api/plans/latest').json()['version'] == 1


def test_chat_summary_and_provider_failure(chat):
    client, model, _, _ = chat
    model.outputs = [intent('summary'), ModelError('test provider unavailable')]
    result = client.post('/api/chat', json={'text': '今天吃什么', 'version': 0}).json()
    assert result['action'] == 'summary' and len(result['context']['meals']) == 3
    response = client.post('/api/chat', json={'text': '换晚餐', 'version': 1, 'conversation_id': result['conversation_id']})
    assert response.status_code == 503
    assert client.get('/api/chat/' + result['conversation_id']).json()['version'] == 1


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
