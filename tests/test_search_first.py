import json
import pytest
import httpx
from app.agent import run_agent
from app.core import load_catalog, assess
from app.schemas import Profile, Meal
from app.model import ModelError, GlmModel
from app.search_first import PlanChoice
from scripts.seed_mobile_demo import DEMO_PROFILE


@pytest.mark.parametrize('output', [{'choice': 0}, {'choice': 999}, {'choice': True}, ModelError('timeout', code='model_timeout')])
def test_real_catalog_search_survives_model_failure(output):
    class Model:
        name = 'test'
        def complete(self, messages, schema):
            assert schema is PlanChoice
            assert 'options' in messages[1]['content']
            if isinstance(output, Exception):
                raise output
            return json.dumps(output)
    profile, catalog = Profile(**DEMO_PROFILE), load_catalog()
    result = run_agent(profile, catalog, Model())
    assert result['assessment']['passed']
    assert assess(profile, [Meal(**m) for m in result['meals']], catalog)['passed']
    assert result['profile'] == profile.model_dump()
    assert len(result['meals']) == 21
    assert result['execution'] == ('model_selected' if output == {'choice': 0} else 'verified_fallback')


def test_unresolved_search_never_calls_model():
    class Model:
        name = 'must-not-call'
        def complete(self, *args):
            pytest.fail('No verified option must mean no paid request')
    profile = Profile(**{**DEMO_PROFILE, 'budget': 0})
    result = run_agent(profile, load_catalog(), Model())
    assert not result['assessment']['passed']
    assert result['status'] == 'needs_changes'
    assert result['profile']['budget'] == 0


def test_selection_has_short_timeout_and_no_retry(monkeypatch):
    monkeypatch.setenv('ZHIPU_API_KEY', 'test')
    calls = []
    def post(url, **kwargs):
        calls.append(kwargs)
        assert kwargs['timeout'] == 25
        return httpx.Response(429, json={'error': {'code': '1305'}}, request=httpx.Request('POST', url))
    monkeypatch.setattr(httpx, 'post', post)
    with pytest.raises(ModelError):
        GlmModel().complete([], PlanChoice)
    assert len(calls) == 1
