"""§14.4 /api/metrics and /api/events: every event type is recorded; no health flags, allergies or free text.

One temp app goes through every action that logs an event (onboarding steps and finish, profile save with
health flags, allergies, a name and dislikes, plan approval, a user dish, an off-plan log with an
adjustment that is confirmed, a dismissed adjustment, an undo, a scan save). Then the raw `events` table is
read with SQLite and searched for each piece of personal text that was entered. Client events with extra
or free-text fields must be refused.

Run: python -m evaluation.v1.metrics_privacy
"""
import json
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory

from evaluation.v1.common import TODAY, TZ, client, finish, fixed_clock, ok, plan_and_approve, save_profile, start
from scripts.seed_mobile_demo import DEMO_PROFILE

OUT = 'artifacts/v1-metrics-privacy-20261208.json'
EXPECTED = {'onboarding_step', 'onboarding_done', 'profile_saved', 'plan_approved', 'user_dish_added', 'extra_logged',
            'adjustment_confirmed', 'adjustment_dismissed', 'extra_undone', 'scan_saved'}
SECRETS = {'name': 'Quinn Zebrafish', 'dish': 'Grandma Zeta noodles', 'extra': 'midnight boba special', 'dislike': 'cilantro',
           'health_flags': ['pregnant_or_breastfeeding', 'chronic_condition', 'diet_treatment'], 'allergens': ['peanut', 'sesame']}


def main():
    report = start('v1 metrics and event privacy', 'deterministic', '§14.4')
    with TemporaryDirectory() as folder, fixed_clock():
        db = Path(folder) / 'eval.db'
        c = client(db)
        for step in range(7):
            assert c.post('/api/events', json={'name': 'onboarding_step', 'run': 'run-1', 'step': step}).status_code == 204
        profile = {**DEMO_PROFILE, 'name': SECRETS['name'], 'health_flags': SECRETS['health_flags'],
                   'allergens': SECRETS['allergens'], 'dislikes': [SECRETS['dislike']], 'height_cm': 170, 'weight_kg': 70, 'age': 30}
        save_profile(c, profile)
        assert c.post('/api/events', json={'name': 'onboarding_done', 'run': 'run-1', 'mode': 'manual'}).status_code == 204
        lines = [{'name': 'rice_cooked_g', 'ingredient_id': 'rice_cooked_g', 'quantity': 250, 'unit': 'g'},
                 {'name': 'egg', 'ingredient_id': 'egg', 'quantity': 2, 'unit': 'count'}]
        preview = ok(c.post('/api/user-recipes/preview', json={'servings': 1, 'lines': lines}))
        keep = ('name', 'quantity', 'unit', 'ingredient_id', 'grams', 'grams_basis', 'source', 'ref', 'per_100g', 'nutrition', 'allergens')
        ok(c.post('/api/user-recipes', json={'name': SECRETS['dish'], 'servings': 1, 'meal_types': ['lunch', 'dinner'], 'prioritized': True,
                                             'lines': [{k: l.get(k) for k in keep if l.get(k) is not None or k == 'source'} for l in preview['lines']]}))
        proposal, approved = plan_and_approve(c, ok(c.get('/api/profile'))['profile'])
        assert approved
        extra = {'date': TODAY, 'timezone': TZ, 'plan_version': 1, 'name': SECRETS['extra'], 'amount': 1, 'unit': 'count',
                 'nutrition': {'kcal': 900, 'protein_g': 5, 'carbs_g': 100, 'fat_g': 40}, 'source': 'estimate', 'kcal_low': 700, 'kcal_high': 1100}
        first = ok(c.post('/api/extra-logs', json=extra))
        confirmed = None
        if first['adjustment']:
            confirmed = c.post(f"/api/proposals/{first['adjustment']['id']}/approve", json={'confirm': True}).status_code
        second = ok(c.post('/api/extra-logs', json={**extra, 'plan_version': 2 if confirmed == 200 else 1, 'wants_adjust': False}))
        assert c.post('/api/events', json={'name': 'adjustment_dismissed', 'kind': 'extra_adjust'}).status_code == 204
        ok(c.delete(f"/api/extra-logs/{second['extra']['id']}", params={'timezone': TZ}))
        assert c.post('/api/events', json={'name': 'scan_saved', 'matched': 2, 'other': 1, 'ignored': 0, 'undecided': 0}).status_code == 204
        refused = {}
        for label, body in {'free_text_field': {'name': 'scan_saved', 'note': SECRETS['extra']},
                            'unknown_name': {'name': 'profile_saved'},
                            'text_in_run': {'name': 'onboarding_step', 'run': 'has spaces and text', 'step': 1},
                            'allergen_as_kind': {'name': 'adjustment_dismissed', 'kind': 'peanut'}}.items():
            refused[label] = c.post('/api/events', json=body).status_code
        metrics = ok(c.get('/api/metrics'))
        with sqlite3.connect(db) as con:
            rows = con.execute('SELECT at, name, payload FROM events ORDER BY id').fetchall()
            columns = [r[1] for r in con.execute('PRAGMA table_info(events)')]
    raw = json.dumps(rows, ensure_ascii=False).lower()
    leaks = {k: [v for v in (vals if isinstance(vals, list) else [vals]) if v.lower() in raw] for k, vals in SECRETS.items()}
    names = {r[1] for r in rows}
    payload_keys = sorted({k for r in rows for k in json.loads(r[2])})
    report.update(method=__doc__.strip(), events=[{'at': r[0], 'name': r[1], 'payload': json.loads(r[2])} for r in rows],
                  table_columns=columns, payload_keys=payload_keys, refused=refused, metrics=metrics,
                  summary={'event_types_expected': len(EXPECTED), 'event_types_recorded': len(EXPECTED & names),
                           'missing': sorted(EXPECTED - names), 'unexpected': sorted(names - EXPECTED),
                           'personal_text_found': {k: v for k, v in leaks.items() if v},
                           'bad_client_events_refused': f"{sum(s == 422 for s in refused.values())}/{len(refused)}",
                           'adjustment_confirm_status': confirmed, 'metrics_endpoint_ok': bool(metrics.get('events'))})
    print(json.dumps(report['summary'], ensure_ascii=False), payload_keys)
    print(finish(report, OUT))


if __name__ == '__main__':
    main()
