import httpx
import pytest
from fastapi.testclient import TestClient

from app import vision
from app.main import create_app
from test_vision import PNG


def provider(monkeypatch, responses):
    monkeypatch.setenv('ZHIPU_API_KEY', 'private-test-key')
    calls, waits = [], []
    import time
    monkeypatch.setattr(time, 'sleep', waits.append)
    def post(url, **kwargs):
        calls.append(kwargs)
        status, code, headers = responses.pop(0)
        body = {'error': {'code': code, 'message': 'private-test-key private-photo-content'}}
        if status == 200:
            body = {'choices': [{'finish_reason': 'stop', 'message': {'content': '{"items":[]}'}}]}
        return httpx.Response(status, json=body, headers=headers, request=httpx.Request('POST', url))
    monkeypatch.setattr(httpx, 'post', post)
    return calls, waits


def test_vision_recovers_after_one_retry_honoring_delay(monkeypatch, catalog):
    calls, waits = provider(monkeypatch, [(429, '1305', {'Retry-After': '8'}), (200, '', {})])
    result = vision.ZhipuVision().recognize(PNG, catalog['ingredients'])
    assert result['requires_confirmation'] and result['items'] == []
    assert len(calls) == 2 and waits == [8]


def test_vision_exhaustion_is_shared_across_requests_with_safe_logs(monkeypatch, catalog, tmp_path, caplog):
    calls, waits = provider(monkeypatch, [(429, '1305', {})] * 2)
    client = TestClient(create_app(catalog=catalog, db_path=tmp_path/'state.db'))
    before = client.get('/api/pantry').json()
    result = client.post('/api/pantry/recognize', content=PNG, headers={'content-type':'image/png'})
    assert result.status_code == 429
    body = result.json()
    assert body['error_code'] == 'vision_rate_limited' and body['retryable']
    assert int(result.headers['Retry-After']) >= 30
    assert body['request_id'] == result.headers['X-Request-ID']
    again = client.post('/api/pantry/recognize', content=PNG, headers={'content-type':'image/png'})
    assert again.status_code == 429 and len(calls) == 2 and len(waits) == 1
    assert client.get('/api/pantry').json() == before
    assert body['request_id'] in caplog.text and '1305' in caplog.text
    assert 'private-test-key' not in caplog.text and 'private-photo-content' not in caplog.text


@pytest.mark.parametrize('status,code,category', [(429,'1113','vision_billing'),
    (429,'1308','vision_quota_exhausted'),(401,'1000','vision_auth'),(429,'9999','vision_provider_rejected')])
def test_vision_permanent_errors_are_not_retried(monkeypatch, catalog, status, code, category):
    calls, waits = provider(monkeypatch, [(status,code,{})])
    with pytest.raises(vision.VisionError) as caught:
        vision.ZhipuVision().recognize(PNG, catalog['ingredients'])
    assert caught.value.code == category and not caught.value.retryable
    assert len(calls) == 1 and not waits


def test_vision_long_delay_returns_without_sleeping_and_recovers_after_cooldown(monkeypatch, catalog):
    import time
    now=[100.]
    monkeypatch.setattr(time,'monotonic',lambda:now[0])
    calls,waits=provider(monkeypatch,[(429,'1305',{'Retry-After':'120'}),(200,'',{})])
    client=vision.ZhipuVision()
    with pytest.raises(vision.VisionError) as caught:
        client.recognize(PNG,catalog['ingredients'])
    assert caught.value.retry_after == 120 and not waits
    with pytest.raises(vision.VisionError):
        client.recognize(PNG,catalog['ingredients'])
    assert len(calls) == 1
    now[0]+=121
    assert client.recognize(PNG,catalog['ingredients'])['items'] == []
    assert len(calls) == 2
