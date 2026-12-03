import json

import pytest

from app.agent import run_agent
from app.model import ModelError, parse_model_json
from app.schemas import Profile, ModelPlan, ExtractedPreferences
from app.store import Store, Conflict


class ScriptedModel:
    """External model double, only used to deterministically exercise orchestration."""
    name = 'test-double-not-real-llm'

    def __init__(self, outputs):
        self.outputs = iter(outputs)
        self.prompts = []

    def complete(self, messages, schema):
        self.prompts.append(messages)
        value = next(self.outputs)
        if isinstance(value, Exception):
            raise value
        return json.dumps(value)


def test_feedback_repairs_invalid_recipe(catalog, profile, meals):
    bad = [dict(m) for m in meals]
    bad[0]['recipe_id'] = 'hallucination'
    model = ScriptedModel([{'meals': bad}, {'meals': meals}])
    result = run_agent(Profile(**profile), catalog, model)
    assert result['assessment']['passed']
    assert len(result['trace']) == 2
    assert result['trace'][0]['assessment']['violations'][0]['code'] == 'unknown_recipe'
    assert 'unknown_recipe' in model.prompts[1][-1]['content']


def test_revision_limit_and_targets_preserved(catalog, profile, meals):
    profile['budget'] = 0
    model = ScriptedModel([{'meals': meals}] * 3)
    result = run_agent(Profile(**profile), catalog, model)
    assert not result['assessment']['passed']
    assert len(result['trace']) == 3
    assert result['profile']['budget'] == 0
    assert result['status'] == 'needs_changes'


def test_verify_only_does_not_revise(catalog, profile, meals):
    profile['budget'] = 0
    result = run_agent(Profile(**profile), catalog, ScriptedModel([{'meals': meals}]), mode='verify_only')
    assert len(result['trace']) == 1
    assert not result['assessment']['passed']


def test_model_outage_is_visible(catalog, profile):
    with pytest.raises(ModelError, match='unavailable'):
        run_agent(Profile(**profile), catalog, ScriptedModel([ModelError('unavailable')]))


def test_revision_outage_preserves_first_draft_and_trace(catalog, profile, meals):
    profile['budget'] = 0
    result = run_agent(Profile(**profile), catalog, ScriptedModel([{'meals': meals}, ModelError('unavailable')]))
    assert result['status'] == 'model_error'
    assert result['meals'] == meals
    assert len(result['trace']) == 2
    assert result['trace'][1]['error'] == 'unavailable'
    assert not result['assessment']['passed']


def test_malformed_model_output_is_bounded(catalog, profile):
    result = run_agent(Profile(**profile), catalog, ScriptedModel([{'bad': 1}] * 3))
    assert result['status'] == 'needs_changes'
    assert len(result['trace']) == 3
    assert not result['assessment']['passed']


def test_parser_rejects_extra_json_and_nan():
    with pytest.raises(ValueError):
        parse_model_json('{"meals": []} trailing', ModelPlan)
    with pytest.raises(ValueError):
        parse_model_json('{"budget": NaN}', Profile)


def test_empty_extraction_cannot_silently_erase_a_request():
    with pytest.raises(ValueError):
        parse_model_json('{}', ExtractedPreferences)


def test_approval_conflict_and_no_inventory_consumption(tmp_path, profile, meals):
    store = Store(tmp_path / 'test.db')
    payload = {'profile': profile, 'meals': meals, 'assessment': {'passed': True}}
    first = store.create(payload)
    second = store.create(payload)
    saved = store.approve(first['id'])
    assert saved['version'] == 1
    assert saved['profile']['pantry'][0]['quantity'] == 500
    assert store.approve(first['id'])['version'] == 1  # idempotent double click
    with pytest.raises(Conflict):
        store.approve(second['id'])


def test_failed_proposal_cannot_be_approved(tmp_path):
    store = Store(tmp_path / 'test.db')
    proposal = store.create({'assessment': {'passed': False}})
    with pytest.raises(ValueError, match='unmet'):
        store.approve(proposal['id'])
