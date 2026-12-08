"""Handoff section 5: usage events and the /api/metrics summary."""
from fastapi.testclient import TestClient

from app.main import create_app
from app.metrics import summarize
from test_extras import Model, NoUsda, TODAY, TZ, day, preview, save  # noqa: F401  (day is a fixture)


def test_off_plan_and_adjustment_events_are_counted(day, tmp_path):
    client, _, _ = day
    body = save(client, preview(client, text='1 protein bar'), take_other_id='bar1', take_amount=1).json()
    assert body['adjustment']
    assert client.post('/api/proposals/' + body['adjustment']['id'] + '/approve', json={'confirm': True}).status_code == 200
    client.post('/api/events', json={'name': 'adjustment_dismissed', 'kind': 'extra_adjust'})
    m = client.get('/api/metrics').json()
    assert m['off_plan']['logged'] == 1 and m['off_plan']['by_source'] == {'label': 1} and m['off_plan']['estimate_share'] == 0
    assert sum(m['off_plan']['per_week'].values()) == 1
    assert m['adjustment'] == {'offered': 1, 'confirmed': 1, 'dismissed': 1, 'confirm_rate': 1.0}
    # The day fixture approved one plan (a manual one), which is logged but not counted as a weekly plan.
    assert m['dishes']['weekly_plans'] == 0
    from app.store import Store
    plans = [e for e in Store(tmp_path / 'state.db').events() if e['name'] == 'plan_approved']
    assert [(e['mode'], e['meals'], e['user_dish_meals']) for e in plans] == [('manual', 21, 0)]


def test_onboarding_drop_off_scan_and_targets(tmp_path):
    client = TestClient(create_app(db_path=tmp_path / 's.db', model=Model(), nutrition_http=NoUsda(), demo_db=''))
    for run, last in (('a', 6), ('b', 3), ('c', 1)):
        for step in range(last + 1):
            assert client.post('/api/events', json={'name': 'onboarding_step', 'run': run, 'step': step}).status_code == 204
    client.post('/api/events', json={'name': 'onboarding_done', 'run': 'a', 'mode': 'auto'})
    client.post('/api/events', json={'name': 'scan_saved', 'matched': 3, 'other': 1, 'ignored': 1, 'undecided': 0})
    body = client.get('/api/profile').json()['profile']
    body.update(height_cm=175, weight_kg=72, age=23, sex='male', goal='lose_fat', pace='standard', training_intensity='moderate')
    auto = client.put('/api/profile', json={'version': 0, 'profile': {**body, 'targets_mode': 'auto'}})
    assert auto.status_code == 200, auto.text
    client.put('/api/profile', json={'version': 1, 'profile': {**auto.json()['profile'], 'targets_mode': 'manual'}}).raise_for_status()
    m = client.get('/api/metrics').json()
    assert m['onboarding']['runs'] == 3 and m['onboarding']['completed'] == 1
    assert m['onboarding']['completion_rate'] == round(1 / 3, 3)
    assert m['onboarding']['reached_step']['2'] == 2 and m['onboarding']['biggest_drop_after_step'] in (1, 3)
    assert m['scan'] == {'matched': 3, 'other': 1, 'ignored': 1, 'undecided': 0, 'saves': 1, 'matched_share': 0.6}
    assert m['targets']['switched_to_manual'] == 1 and m['targets']['current_mode'] == 'manual'


def test_client_events_reject_free_text(tmp_path):
    client = TestClient(create_app(db_path=tmp_path / 's.db', model=Model(), nutrition_http=NoUsda(), demo_db=''))
    assert client.post('/api/events', json={'name': 'chat_text', 'step': 1}).status_code == 422
    assert client.post('/api/events', json={'name': 'scan_saved', 'note': 'my fridge'}).status_code == 422
    assert client.post('/api/events', json={'name': 'onboarding_step', 'run': 'has spaces', 'step': 1}).status_code == 422


def test_weekly_plans_count_user_dishes():
    events = [{'at': '2026-12-01T10:00:00+00:00', 'name': 'plan_approved', 'mode': 'agent', 'meals': 21, 'user_dish_meals': 2},
              {'at': '2026-12-02T10:00:00+00:00', 'name': 'plan_approved', 'mode': 'agent', 'meals': 21, 'user_dish_meals': 0},
              {'at': '2026-12-02T11:00:00+00:00', 'name': 'plan_approved', 'mode': 'manual', 'meals': 21, 'user_dish_meals': 2},
              {'at': '2026-12-01T09:00:00+00:00', 'name': 'user_dish_added', 'origin': 'my_dishes'}]
    d = summarize(events)['dishes']
    assert d == {'added': 1, 'weekly_plans': 2, 'plans_using_a_dish': 1, 'planned_dish_meals': 2}
