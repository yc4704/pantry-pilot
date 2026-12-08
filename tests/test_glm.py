import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app import model as models
from app.main import create_app
from app.schemas import ExtractedPreferences


def glm():
    assert hasattr(models, 'GlmModel'), 'GLM text adapter is not implemented'
    return models.GlmModel()


def test_flashx_text_request_keeps_vision_model(monkeypatch):
    from app.vision import MODEL as vision_model
    monkeypatch.setenv('GLM_TEXT_MODEL', 'glm-4.7-flashx')
    monkeypatch.setenv('ZHIPU_API_KEY', 'test-secret')
    requests = []
    def post(url, **kwargs):
        requests.append(kwargs['json'])
        return httpx.Response(200, request=httpx.Request('POST', url), json={
            'choices': [{'finish_reason': 'stop', 'message': {'content': '{}'}}]})
    monkeypatch.setattr(httpx, 'post', post)
    instance = models.get_model()
    instance.complete([], ExtractedPreferences)
    assert instance.name == requests[0]['model'] == 'glm-4.7-flashx'
    assert vision_model == 'glm-4.6v-flash'


def test_text_model_defaults_to_free_and_rejects_unknown(monkeypatch):
    monkeypatch.delenv('GLM_TEXT_MODEL', raising=False)
    assert glm().name == 'glm-4.7-flash'
    monkeypatch.setenv('GLM_TEXT_MODEL', 'glm-4.7-flahsX')
    with pytest.raises(ValueError, match='GLM_TEXT_MODEL'):
        glm()


def test_default_glm_and_explicit_local_selection(monkeypatch):
    assert hasattr(models, 'get_model'), 'Provider selection is not implemented'
    monkeypatch.delenv('MODEL_PROVIDER', raising=False)
    assert isinstance(models.get_model(), models.GlmModel)
    monkeypatch.setenv('MODEL_PROVIDER', 'local')
    assert isinstance(models.get_model(), models.LocalModel)
    monkeypatch.setenv('MODEL_PROVIDER', 'typo')
    with pytest.raises(ValueError):
        models.get_model()


def test_glm_sends_schema_and_only_standard_key(monkeypatch):
    monkeypatch.setenv('ZHIPU_API_KEY', 'test-secret')
    original = [{'role': 'user', 'content': 'Budget 60'}]
    expected = dict(budget=60, protein_min=None, max_minutes=None, allergens=[], cuisine_preference='', preferences='')
    def post(url, **kwargs):
        assert url == 'https://open.bigmodel.cn/api/paas/v4/chat/completions'
        assert kwargs['headers']['Authorization'] == 'Bearer test-secret'
        body = kwargs['json']
        assert body['model'] == 'glm-4.7-flash'
        assert body['thinking'] == {'type': 'disabled'}
        assert 'budget' in body['messages'][0]['content']
        assert 'test-secret' not in json.dumps(body)
        return httpx.Response(200, request=httpx.Request('POST', url), json={
            'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps(expected)}}]})
    monkeypatch.setattr(httpx, 'post', post)
    raw = glm().complete(original, ExtractedPreferences)
    assert models.parse_model_json(raw, ExtractedPreferences).budget == 60
    assert original == [{'role': 'user', 'content': 'Budget 60'}]


def test_missing_key_never_calls_provider(monkeypatch):
    monkeypatch.setenv('ZHIPU_API_KEY', '')
    def forbidden(*args, **kwargs):
        pytest.fail('Missing key must not trigger network calls')
    monkeypatch.setattr(httpx, 'post', forbidden)
    instance = glm()
    assert not instance.ready()
    with pytest.raises(models.ModelError, match='ZHIPU_API_KEY'):
        instance.complete([], ExtractedPreferences)


@pytest.mark.parametrize('status', [401, 403, 429, 500])
def test_provider_errors_do_not_leak_secret_or_fallback(monkeypatch, status):
    monkeypatch.setenv('ZHIPU_API_KEY', 'private-test-key')
    monkeypatch.setattr(httpx, 'post', lambda url, **kw: httpx.Response(
        status, request=httpx.Request('POST', url), text='private-test-key upstream detail'))
    with pytest.raises(models.ModelError) as error:
        glm().complete([], ExtractedPreferences)
    assert 'private-test-key' not in str(error.value)
    assert 'upstream detail' not in str(error.value)


@pytest.mark.parametrize('choice', [
    None,
    'not-an-object',
    {'finish_reason': 'length', 'message': {'content': '{}'}},
    {'finish_reason': 'stop', 'message': {'content': None}},
    {'finish_reason': 'stop', 'message': {'content': ''}},
])
def test_incomplete_or_empty_response_is_error(monkeypatch, choice):
    monkeypatch.setenv('ZHIPU_API_KEY', 'test-secret')
    monkeypatch.setattr(httpx, 'post', lambda url, **kw: httpx.Response(
        200, request=httpx.Request('POST', url), json={'choices': [choice]}))
    with pytest.raises(models.ModelError):
        glm().complete([], ExtractedPreferences)


@pytest.mark.parametrize(('choice', 'finish_reason', 'output_length'), [
    ({'finish_reason': 'length', 'message': {'content': '{"private":"text"}'}}, 'length', 18),
    ({'finish_reason': 'stop', 'message': {'content': ''}}, 'stop', 0),
    ({'finish_reason': 'stop', 'message': {'content': None}}, 'stop', 0),
])
def test_invalid_output_error_records_only_safe_response_metadata(monkeypatch, choice, finish_reason, output_length):
    monkeypatch.setenv('ZHIPU_API_KEY', 'test-secret')
    monkeypatch.setattr(httpx, 'post', lambda url, **kw: httpx.Response(
        200, request=httpx.Request('POST', url), json={'choices': [choice]}))

    with pytest.raises(models.ModelError) as error:
        glm().complete([], ExtractedPreferences)

    assert error.value.code == 'model_invalid_output'
    assert error.value.finish_reason == finish_reason
    assert error.value.output_length == output_length
    assert error.value.attempts == 1
    assert error.value.upstream_status == 200
    assert '{"private":"text"}' not in repr(vars(error.value))


def test_single_attempt_budget_prevents_hidden_provider_retries(monkeypatch):
    monkeypatch.setenv('ZHIPU_API_KEY', 'test-secret')
    calls = []

    def post(url, **kwargs):
        calls.append(url)
        return httpx.Response(429, request=httpx.Request('POST', url), json={'error': {'code': '1302'}})

    monkeypatch.setattr(httpx, 'post', post)
    with pytest.raises(models.ModelError) as error:
        models.GlmModel(max_attempts=1).complete([], ExtractedPreferences)

    assert error.value.attempts == 1
    assert len(calls) == 1


def test_estimate_requests_use_a_compact_schema_and_bounded_output(monkeypatch):
    from app.dishes import DishEstimate, estimate_messages

    monkeypatch.setenv('ZHIPU_API_KEY', 'test-secret')
    requests = []
    output = {'lines': [{'i': 0, 'lo': 300, 'hi': 400, 'p': 5, 'c': 60, 'f': 20, 'g': 50, 'a': ['Milk', 'tea']}]}

    def post(url, **kwargs):
        requests.append(kwargs['json'])
        return httpx.Response(200, request=httpx.Request('POST', url), json={
            'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps(output)}}]})

    monkeypatch.setattr(httpx, 'post', post)
    rows = [{'index': 0, 'text': '1 bag of chips'}]
    raw = glm().complete(estimate_messages(rows), DishEstimate)
    result = models.parse_model_json(raw, DishEstimate).lines[0]
    assert (result.kcal_per_100g_low, result.kcal_per_100g_high, result.typical_grams) == (300, 400, 50)
    assert result.allergens == ['milk']
    one_row = requests[-1]
    assert one_row['max_tokens'] <= 512
    assert one_row['stop'] == ['<END_ESTIMATE>']
    assert '"kcal_per_100g_low"' not in one_row['messages'][0]['content']

    glm().complete(estimate_messages(rows * 25), DishEstimate)
    assert one_row['max_tokens'] < requests[-1]['max_tokens'] <= 4096


@pytest.mark.parametrize('tail', ['<END_ESTIMATE', '<END_ESTIMATE>'])
def test_provider_stop_marker_remainder_does_not_discard_a_valid_estimate(monkeypatch, tail):
    from app.dishes import DishEstimate, estimate_messages

    monkeypatch.setenv('ZHIPU_API_KEY', 'test-secret')
    raw = '{"lines":[{"i":0,"lo":500,"hi":540,"p":3,"c":60,"f":30,"g":40,"a":["wheat"]}]}'
    monkeypatch.setattr(httpx, 'post', lambda url, **_: httpx.Response(
        200, request=httpx.Request('POST', url), json={
            'choices': [{'finish_reason': 'stop', 'message': {'content': raw + tail}}]}))

    response = glm().complete(estimate_messages([{'index': 0, 'text': '1 bag of chips'}]), DishEstimate)
    assert response == raw
    assert models.parse_model_json(response, DishEstimate).lines[0].typical_grams == 40


def test_other_malformed_estimate_suffix_is_recorded_as_invalid(monkeypatch):
    from app.dishes import DishEstimate, estimate_messages
    from evaluation.v1.chat_new_intents import Counting

    monkeypatch.setenv('ZHIPU_API_KEY', 'test-secret')
    raw = '{"lines":[{"i":0,"lo":500,"hi":540,"p":3,"c":60,"f":30,"g":40,"a":[]}]} trailing'
    monkeypatch.setattr(httpx, 'post', lambda url, **_: httpx.Response(
        200, request=httpx.Request('POST', url), json={
            'choices': [{'finish_reason': 'stop', 'message': {'content': raw}}]}))
    model = Counting(glm())
    response = model.complete(estimate_messages([{'index': 0, 'text': '1 bag of chips'}]), DishEstimate)
    assert response == raw
    assert model.calls[0]['invalid_estimate_payload'] is True


def test_glm_generation_and_tool_feedback_revision(tmp_path, catalog, profile, meals, monkeypatch):
    monkeypatch.setenv('ZHIPU_API_KEY', 'test-secret')
    bad = [dict(m) for m in meals]
    bad[0]['recipe_id'] = 'invented'
    outputs = iter([{'meals': bad}, {'meals': meals}])
    prompts = []
    def post(url, **kw):
        prompts.append(kw['json']['messages'])
        return httpx.Response(200, request=httpx.Request('POST', url), json={
            'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps(next(outputs))}}]})
    monkeypatch.setattr(httpx, 'post', post)
    client = TestClient(create_app(catalog=catalog, db_path=tmp_path/'test.db', model=glm()))
    result = client.post('/api/proposals', json={'profile': profile}).json()
    assert result['model'] == 'glm-4.7-flash'
    assert result['assessment']['passed']
    assert len(result['trace']) == 2
    assert 'unknown_recipe' in prompts[1][-1]['content']
    assert result['profile']['budget'] == profile['budget']
    assert client.get('/api/plans/latest').json() is None


def test_glm_status_does_not_claim_live_connection(tmp_path, catalog, monkeypatch):
    monkeypatch.setenv('ZHIPU_API_KEY', 'configured-not-validated')
    client = TestClient(create_app(catalog=catalog, db_path=tmp_path/'test.db', model=glm()))
    status = client.get('/api/model-status').json()
    assert status['provider'] == 'BigModel'
    assert status['configured'] is True
    assert status['connection_verified'] is False


def test_transient_busy_retries_bounded_without_changing_model(monkeypatch):
    monkeypatch.setenv('ZHIPU_API_KEY', 'test-secret')
    import time
    waits, calls = [], []
    monkeypatch.setattr(time, 'sleep', waits.append)
    def post(url, **kw):
        calls.append(kw['json']['model'])
        return httpx.Response(429, request=httpx.Request('POST', url), json={
            'error': {'code': '1305', 'message': 'busy'}})
    monkeypatch.setattr(httpx, 'post', post)
    with pytest.raises(models.ModelError):
        glm().complete([], ExtractedPreferences)
    assert calls == ['glm-4.7-flash'] * 3
    assert len(waits) == 2 and 5 <= waits[0] <= 6 and 10 <= waits[1] <= 11


def test_daily_quota_is_not_retried(monkeypatch):
    monkeypatch.setenv('ZHIPU_API_KEY', 'test-secret')
    import time
    monkeypatch.setattr(time, 'sleep', lambda _: pytest.fail('Quota must not retry'))
    monkeypatch.setattr(httpx, 'post', lambda url, **kw: httpx.Response(
        429, request=httpx.Request('POST', url), json={'error': {'code': '1304'}}))
    with pytest.raises(models.ModelError):
        glm().complete([], ExtractedPreferences)
