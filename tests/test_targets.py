import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.schemas import Profile
from app.targets import compute_targets, bmr, TargetInputError

REFERENCE = dict(height_cm=175, weight_kg=72, age=23, sex='male', goal='lose_fat', pace='standard',
                 training_intensity='moderate')


def targets(**fields):
    return compute_targets(Profile(**{**REFERENCE, **fields}))


def test_reference_case_matches_design():
    result = targets()
    assert result['explanation']['bmr'] == 1704
    assert result['explanation']['training_day']['tdee'] == 2726
    assert result['explanation']['rest_day']['tdee'] == 2215
    assert result['training_targets'] == {'kcal_min': 2170, 'kcal_max': 2470, 'protein_min': 145}
    assert result['rest_targets'] == {'kcal_min': 1730, 'kcal_max': 2030, 'protein_min': 145}
    assert 'A starting estimate, not medical advice.' in result['explanation']['notes']


def test_skipped_age_and_sex_use_documented_defaults():
    result = targets(age=None, sex=None)
    assert result['explanation']['age_used'] == 30 and result['explanation']['sex_term'] == -78
    assert result['explanation']['estimated_inputs'] == ['age', 'sex']
    assert result['explanation']['bmr'] == round(bmr(72, 175, 30, None))
    assert any('average' in note for note in result['explanation']['notes'])


def test_deficit_is_capped_at_500_kcal():
    result = targets(height_cm=200, weight_kg=140, training_intensity='hard')
    day = result['explanation']['training_day']
    assert day['adjustment_kcal'] == -500 and day['adjustment_capped']


def test_range_never_drops_below_bmr():
    # Small, older, light, gentle pace: rest-day result would fall under BMR + 150 without the floor.
    result = targets(height_cm=150, weight_kg=40, age=80, sex='female')
    base = result['explanation']['bmr']
    assert result['rest_targets']['kcal_min'] >= base
    assert result['explanation']['rest_day']['bmr_floor_applied']


def test_floor_rounding_does_not_dip_under_bmr():
    # 164 cm / 50 kg / 24 / female: BMR 1244, floored rest midpoint 1394 used to round down to a 1240 minimum.
    result = targets(height_cm=164, weight_kg=50, age=24, sex='female', goal='lose_fat', pace='standard')
    assert result['explanation']['bmr'] == 1244
    assert result['rest_targets']['kcal_min'] == 1250 and result['rest_targets']['kcal_max'] == 1550


@pytest.mark.parametrize('fields', [{'health_flags': ['pregnant_or_breastfeeding']}, {'health_flags': ['chronic_condition']},
                                    {'age': 16}])
def test_health_flags_and_minors_get_no_deficit(fields):
    result = targets(**fields)
    assert not result['explanation']['deficit_applied']
    assert result['explanation']['training_day']['adjustment_kcal'] == 0
    assert result['explanation']['rest_day']['adjustment_kcal'] == 0


def test_health_flag_adds_doctor_note_even_when_not_losing_fat():
    notes = targets(goal='maintain', health_flags=['diet_treatment'])['explanation']['notes']
    assert any('doctor or dietitian' in note for note in notes)


def test_build_muscle_surplus_is_capped_and_protein_clamped():
    result = targets(goal='build_muscle', height_cm=200, weight_kg=150, training_intensity='hard')
    assert result['explanation']['training_day']['adjustment_kcal'] == 350
    assert result['training_targets']['protein_min'] == 220
    assert targets(weight_kg=30, height_cm=130)['rest_targets']['protein_min'] == 60


def test_missing_height_or_weight_is_rejected():
    with pytest.raises(TargetInputError):
        compute_targets(Profile(weight_kg=70))


@pytest.fixture
def api(tmp_path, catalog):
    return TestClient(create_app(catalog=catalog, db_path=tmp_path / 'state.db')), tmp_path / 'state.db'


def test_preview_writes_nothing(api):
    client, _ = api
    before = client.get('/api/profile').json()['version']
    response = client.post('/api/targets/preview', json={'profile': REFERENCE})
    assert response.status_code == 200
    assert response.json()['training_targets']['kcal_min'] == 2170
    assert client.get('/api/profile').json()['version'] == before
    assert client.post('/api/targets/preview', json={'profile': {'weight_kg': 70}}).status_code == 422


def test_auto_mode_ignores_client_numbers_and_manual_keeps_them(api):
    client, _ = api
    state = client.get('/api/profile').json()
    fake = {'kcal_min': 900, 'kcal_max': 1000, 'protein_min': 10}
    body = {**state['profile'], **REFERENCE, 'targets_mode': 'auto', 'training_targets': fake, 'rest_targets': fake}
    saved = client.put('/api/profile', json={'version': state['version'], 'profile': body}).json()
    assert saved['profile']['training_targets'] == {'kcal_min': 2170, 'kcal_max': 2470, 'protein_min': 145}
    assert saved['profile']['rest_targets']['kcal_min'] == 1730
    assert saved['profile']['kcal_min'] == 1730  # legacy single target mirrors rest days
    manual = {**saved['profile'], 'targets_mode': 'manual', 'training_targets': {**fake, 'kcal_min': 1500, 'kcal_max': 1900}}
    kept = client.put('/api/profile', json={'version': saved['version'], 'profile': manual}).json()
    assert kept['profile']['training_targets']['kcal_min'] == 1500
    assert kept['suggested_targets']['training_targets']['kcal_min'] == 2170


def test_auto_mode_without_body_inputs_is_rejected(api):
    client, _ = api
    state = client.get('/api/profile').json()
    body = {**state['profile'], 'targets_mode': 'auto'}
    assert client.put('/api/profile', json={'version': state['version'], 'profile': body}).status_code == 422


def test_training_day_toggle_recomputes_auto_targets(api):
    client, _ = api
    state = client.get('/api/profile').json()
    body = {**state['profile'], **REFERENCE, 'targets_mode': 'auto', 'training_days': [1, 3, 5]}
    first = client.put('/api/profile', json={'version': state['version'], 'profile': body}).json()
    changed = {**first['profile'], 'training_intensity': 'hard', 'training_days': [1, 3, 5, 6]}
    second = client.put('/api/profile', json={'version': first['version'], 'profile': changed}).json()
    assert second['profile']['training_days'] == [1, 3, 5, 6]
    assert second['profile']['training_targets']['kcal_min'] > first['profile']['training_targets']['kcal_min']


def test_profile_saved_before_v1_still_loads(api):
    client, path = api
    client.get('/api/profile')
    legacy = {'budget': 60, 'kcal_min': 1800, 'kcal_max': 2400, 'protein_min': 90, 'pantry': [], 'prices': {},
              'allergens': ['peanut'], 'excluded_ingredients': [], 'cuisine_preference': '', 'preferences': '',
              'max_minutes': None, 'training_days': [2], 'training_targets': None, 'rest_targets': None}
    with sqlite3.connect(path) as db:
        db.execute('INSERT OR REPLACE INTO settings VALUES (1, 1, ?)', (json.dumps(legacy),))
    loaded = client.get('/api/profile').json()
    assert loaded['profile']['allergens'] == ['peanut']
    assert loaded['profile']['targets_mode'] == 'manual' and loaded['profile']['goal'] == 'maintain'
    assert loaded['suggested_targets'] is None
    pantry = client.put('/api/pantry', json={'version': 1, 'items': []})
    assert pantry.status_code == 200


def test_training_day_toggle_alone_keeps_auto_targets_server_computed(api):
    # The Me page sends only a new training_days list on top of the latest profile.
    client, _ = api
    state = client.get('/api/profile').json()
    first = client.put('/api/profile', json={'version': state['version'], 'profile': {
        **state['profile'], **REFERENCE, 'targets_mode': 'auto', 'training_days': [1, 3, 5, 6]}}).json()
    stale = {'kcal_min': 900, 'kcal_max': 1000, 'protein_min': 10}
    toggled = client.put('/api/profile', json={'version': first['version'], 'profile': {
        **first['profile'], 'training_days': [1, 3, 5], 'training_targets': stale}}).json()
    assert toggled['profile']['training_days'] == [1, 3, 5]
    assert toggled['profile']['training_targets'] == first['profile']['training_targets']
    assert toggled['profile']['rest_targets'] == first['profile']['rest_targets']


def test_stale_profile_version_is_rejected_and_writes_nothing(api):
    client, _ = api
    state = client.get('/api/profile').json()
    saved = client.put('/api/profile', json={'version': state['version'], 'profile': {**state['profile'], 'budget': 80}}).json()
    stale = client.put('/api/profile', json={'version': state['version'], 'profile': {**state['profile'], 'budget': 40}})
    assert stale.status_code == 409
    after = client.get('/api/profile').json()
    assert after['version'] == saved['version'] and after['profile']['budget'] == 80


@pytest.mark.parametrize('slot', [None, 'training_targets', 'rest_targets'])
def test_new_manual_maximum_cannot_exceed_5000(api, slot):
    client, _ = api
    saved = client.get('/api/profile').json()
    profile = saved['profile']
    if slot:
        profile[slot] = {'kcal_min': 4900, 'kcal_max': 5001, 'protein_min': 100}
    else:
        profile['kcal_max'] = 5001
    attempted = client.put('/api/profile', json={'profile': profile, 'version': saved['version']})
    assert attempted.status_code == 422
    assert client.get('/api/profile').json()['version'] == saved['version']
    (profile[slot] if slot else profile)['kcal_max'] = 5000
    assert client.put('/api/profile', json={'profile': profile, 'version': saved['version']}).status_code == 200


def test_very_large_body_is_capped_not_rejected():
    # 175 cm / 180 kg / 23 / male / build muscle / hard: the training minimum came out above 5000 and failed validation.
    result = targets(weight_kg=180, goal='build_muscle', training_intensity='hard')
    t = result['training_targets']
    assert t['kcal_min'] == 5000 and t['kcal_max'] <= 6000 and t['kcal_min'] <= t['kcal_max']
    assert result['explanation']['training_day']['limit_capped']
    assert any('capped' in n for n in result['explanation']['notes'])


def test_rounding_cannot_drop_the_rest_day_minimum_below_bmr():
    result = targets(height_cm=120, weight_kg=72, age=100, sex=None, goal='lose_fat', pace='gentle',
                     training_intensity='light')
    assert result['rest_targets']['kcal_min'] >= 892


def test_every_input_at_the_limits_returns_targets():
    import itertools
    for h, w, age, sex, goal, intensity in itertools.product((120, 230), (30, 250), (13, 100, None), ('male', 'female', None),
                                                            ('lose_fat', 'build_muscle', 'maintain', 'tone_up'), ('light', 'hard')):
        result = targets(height_cm=h, weight_kg=w, age=age, sex=sex, goal=goal, training_intensity=intensity)
        assert result['training_targets']['kcal_min'] >= result['explanation']['bmr'] - 5
