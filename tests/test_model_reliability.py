"""Provider failures must be actionable without leaking request content."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app import model as models
from app.main import create_app
from app.schemas import ChatIntent


def provider(monkeypatch, responses):
    monkeypatch.setenv('ZHIPU_API_KEY', 'private-key-never-log')
    waits, calls = [], []
    monkeypatch.setattr(models.time, 'sleep', waits.append)
    def post(url, **kwargs):
        calls.append(kwargs)
        status, code, headers = responses.pop(0)
        body = {'error': {'code': code, 'message': 'private-key-never-log private-user-text'}}
        if status == 200:
            body = {'choices': [{'message': {'content': '{"action":"summary"}'}, 'finish_reason': 'stop'}]}
        return httpx.Response(status, request=httpx.Request('POST', url), json=body, headers=headers)
    monkeypatch.setattr(httpx, 'post', post)
    return models.GlmModel(), waits, calls


def test_exhausted_rate_limit_has_cooldown_and_safe_correlated_logs(monkeypatch, tmp_path, catalog, caplog):
    model, waits, calls = provider(monkeypatch, [(429, '1302', {})] * 3)
    now = [100.0]
    monkeypatch.setattr(models.time, 'monotonic', lambda: now[0])
    client = TestClient(create_app(catalog=catalog, db_path=tmp_path/'state.db', model=model))
    payload = {'text': 'private-user-text', 'version': 0}
    result = client.post('/api/chat', json=payload)
    assert result.status_code == 429
    body = result.json()
    assert body['error_code'] == 'model_rate_limited' and body['retryable'] is True
    assert int(result.headers['Retry-After']) >= 30
    assert body['request_id'] == result.headers['X-Request-ID']
    assert len(calls) == 3 and len(waits) == 2
    assert 5 <= waits[0] <= 6 and 10 <= waits[1] <= 11
    again = client.post('/api/chat', json=payload)
    assert again.status_code == 429 and len(calls) == 3
    assert client.get('/api/plans/latest').json() is None
    assert '1302' in caplog.text and body['request_id'] in caplog.text
    assert 'private-key-never-log' not in caplog.text and 'private-user-text' not in caplog.text
    now[0] += 31
    # A fresh call is permitted after cooldown; the fake now returns a valid response.
    monkeypatch.setattr(httpx, 'post', lambda url, **kw: httpx.Response(200, request=httpx.Request('POST', url),
        json={'choices': [{'message': {'content': '{"action":"summary","date":null,"meal":null,"recipe_id":null}'}}]}))
    assert client.post('/api/chat', json=payload).status_code == 200


def test_retry_after_is_honored_before_recovery(monkeypatch):
    model, waits, calls = provider(monkeypatch, [(429, '1305', {'Retry-After': '12'}), (200, '', {})])
    assert json.loads(model.complete([], ChatIntent))['action'] == 'summary'
    assert waits == [12] and len(calls) == 2


def test_long_retry_after_returns_without_sleeping(monkeypatch):
    model, waits, calls = provider(monkeypatch, [(429, '1302', {'Retry-After': '120'})])
    with pytest.raises(models.ModelError) as caught:
        model.complete([], ChatIntent)
    assert caught.value.retry_after == 120
    assert caught.value.retryable and len(calls) == 1 and not waits


@pytest.mark.parametrize('value', ['nonsense', 'NaN', 'Infinity', '-5'])
def test_malformed_retry_after_does_not_break_recovery(monkeypatch, value):
    model, waits, calls = provider(monkeypatch, [(429, '1302', {'Retry-After': value}), (200, '', {})])
    assert json.loads(model.complete([], ChatIntent))['action'] == 'summary'
    assert len(waits) == 1 and 1 <= waits[0] <= 6 and len(calls) == 2


def test_http_date_retry_after_is_respected(monkeypatch):
    monkeypatch.setattr(models.time, 'time', lambda: 1796673600)  # Dec 7, 2026 20:00 UTC
    model, waits, _ = provider(monkeypatch, [(429, '1305', {'Retry-After': 'Mon, 07 Dec 2026 20:00:15 GMT'}), (200, '', {})])
    model.complete([], ChatIntent)
    assert waits == [15]


def test_provider_error_code_cannot_inject_private_text_into_logs(monkeypatch, caplog):
    model, _, _ = provider(monkeypatch, [(429, 'private-key-never-log\nprivate-user-text', {})])
    with pytest.raises(models.ModelError) as caught:
        model.complete([], ChatIntent)
    assert caught.value.provider_code is None
    assert 'private-key-never-log' not in caplog.text and 'private-user-text' not in caplog.text


@pytest.mark.parametrize('status,code,expected', [
    (429, '1304', 'model_quota_exhausted'), (429, '1308', 'model_quota_exhausted'),
    (429, '1113', 'model_billing'), (401, '1000', 'model_auth'),
    (429, '9999', 'model_provider_rejected'),
])
def test_nontransient_errors_do_not_retry(monkeypatch, status, code, expected):
    model, waits, calls = provider(monkeypatch, [(status, code, {})])
    with pytest.raises(models.ModelError) as caught:
        model.complete([], ChatIntent)
    assert caught.value.code == expected and not caught.value.retryable
    assert caught.value.retry_after is None and len(calls) == 1 and not waits


def test_invalid_model_output_and_timeout_are_distinct(monkeypatch, tmp_path, catalog, caplog):
    model, _, _ = provider(monkeypatch, [])
    client = TestClient(create_app(catalog=catalog, db_path=tmp_path/'state.db', model=model))
    monkeypatch.setattr(model, 'complete', lambda *args: 'private-output-not-json')
    response = client.post('/api/chat', json={'text': 'hello', 'version': 0})
    assert response.status_code == 200
    assert response.json()['action'] == 'clarify' and response.json()['intent_unreadable']
    assert 'private-output' not in response.text
    assert 'private-output' not in caplog.text
    monkeypatch.undo()
    monkeypatch.setenv('ZHIPU_API_KEY', 'private-key-never-log')
    def timeout(*a, **kw):
        raise httpx.ReadTimeout('private-key-never-log')
    monkeypatch.setattr(httpx, 'post', timeout)
    with pytest.raises(models.ModelError) as caught:
        models.GlmModel().complete([], ChatIntent)
    assert caught.value.code == 'model_timeout'
    assert 'private-key-never-log' not in caplog.text
