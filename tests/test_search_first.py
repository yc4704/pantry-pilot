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


class _ModelOff:
    name = 'off'

    def complete(self, *args, **kwargs):
        raise ModelError('off', code='model_unavailable')


def _meals_with(result, words, catalog):
    from app.diet import disliked_in
    profile = Profile(**{**DEMO_PROFILE, 'dislikes': words})
    recipes = {r['id']: r for r in catalog['recipes']}
    return [m for m in result['meals'] if disliked_in(recipes[m['recipe_id']], profile, catalog)]


@pytest.mark.parametrize('word', ['broccoli', 'tomato', 'onion', 'egg', 'rice', 'chicken'])
def test_avoidable_dislike_is_left_out_of_the_week(word):
    catalog = load_catalog()
    assert _meals_with(run_agent(Profile(**DEMO_PROFILE), catalog, _ModelOff()), [word], catalog), 'baseline uses it'
    result = run_agent(Profile(**{**DEMO_PROFILE, 'dislikes': [word]}), catalog, _ModelOff())
    assert result['assessment']['passed']
    assert _meals_with(result, [word], catalog) == []
    assert result['dislikes_used'] == [] and 'dislike' not in result['notice']


def test_unavoidable_dislikes_are_kept_few_and_disclosed():
    catalog = load_catalog()
    # In the pre-expansion catalog these preferences require a disclosed fallback.
    catalog['recipes'] = [r for r in catalog['recipes'] if not r['id'].startswith('plant:')]
    words = ['rice', 'chicken', 'egg']
    base = _meals_with(run_agent(Profile(**DEMO_PROFILE), catalog, _ModelOff()), words, catalog)
    result = run_agent(Profile(**{**DEMO_PROFILE, 'dislikes': words}), catalog, _ModelOff())
    assert result['assessment']['passed']
    assert 0 < len(_meals_with(result, words, catalog)) < len(base)
    assert result['dislikes_used'] and set(result['dislikes_used']) <= set(words)
    assert 'foods you dislike' in result['notice'] and all(w in result['notice'] for w in result['dislikes_used'])
    assert result['trace'][0]['weekly_tool_event']['dislikes'] == 'no verified week without them'
