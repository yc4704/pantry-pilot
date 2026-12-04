"""Real-catalog HTTP smoke test with a temporary DB; no external model request."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fastapi.testclient import TestClient
from app import calendar
from app.main import create_app
from app.core import load_catalog, assess
from app.agent import shortlist
from app.practical import repair_week
from app.schemas import Profile, Meal


class OfflineModel:
    name = 'offline-smoke-no-model-call'
    def ready(self):
        return False
    def complete(self, *args):
        raise AssertionError('Daily adjustment must not call an LLM')


def run_case(name, breakfast_portion, rest_max):
    report = json.loads((ROOT / 'artifacts/glm-text-smoke-20261203T214102Z.json').read_text(encoding='utf-8'))
    old = next(row['result'] for row in report['cases'] if row['case'] == 'changed_requirements')
    catalog = load_catalog()
    profile = Profile(**(old['profile'] | {'budget': 100, 'training_days': list(range(1, 8)),
        'training_targets': {'kcal_min': 1800, 'kcal_max': 2400, 'protein_min': 80},
        'rest_targets': {'kcal_min': 1600, 'kcal_max': rest_max, 'protein_min': 70}}))
    meals, _ = repair_week(profile, [Meal(**m) for m in old['meals']], catalog, shortlist(profile, catalog))
    assert assess(profile, meals, catalog)['passed']
    previous_clock = calendar.utc_now
    calendar.utc_now = lambda: datetime(2026, 12, 3, 15, tzinfo=timezone.utc)
    try:
        with TemporaryDirectory(prefix='pantry-checkin-') as directory:
            client = TestClient(create_app(catalog=catalog, db_path=Path(directory) / 'test.db', model=OfflineModel()))
            draft = client.post('/api/proposals/manual', json={'profile': profile.model_dump(),
                'meals': [m.model_dump() for m in meals], 'week_start': '2026-11-30', 'timezone': 'America/New_York'}).json()
            assert client.post(f'/api/proposals/{draft["id"]}/approve', json={'confirm': True}).status_code == 200
            assert client.put('/api/meal-logs', json={'date': '2026-12-03', 'meal': 'breakfast',
                'portion': breakfast_portion, 'plan_version': 1, 'timezone': 'America/New_York'}).status_code == 200
            response = client.post('/api/checkins', json={'date': '2026-12-03', 'result': 'rest',
                'plan_version': 1, 'timezone': 'America/New_York'})
            assert response.status_code == 200, response.text
            proposed = response.json()['proposal']
            before = client.get('/api/plans/latest').json()
            assert before['version'] == 1
            approved = client.post(f'/api/proposals/{proposed["id"]}/approve', json={'confirm': True})
            assert approved.status_code == (200 if proposed['assessment']['passed'] else 422)
            assert all(a == b for a, b in zip(draft['meals'], proposed['meals']) if a['day'] != 4 or a['meal'] == 'breakfast')
            result = {'case': name, 'breakfast_portion': breakfast_portion, 'date': '2026-12-03', 'catalog_records': len(catalog['recipes']), 'model_calls': 0,
                'checkin_http_status': response.status_code, 'approval_http_status': approved.status_code,
                'saved_only_after_approval': True, 'logged_and_other_days_unchanged': True,
                'training_targets': profile.training_targets.model_dump(), 'rest_targets': profile.rest_targets.model_dump(),
                'eaten': proposed['eaten'], 'projected_before': proposed['before_assessment']['projected'],
                'projected_after': proposed['projected'], 'changes': proposed['changes'],
                'estimated_purchase_cost': proposed['assessment']['estimated_purchase_cost'],
                'violations': proposed['assessment']['violations'], 'search': proposed['search'],
                'limits': 'One synthetic user case using the real catalog; scenario prices; not a clinical or taste evaluation.'}
    finally:
        calendar.utc_now = previous_clock
    return result


def run():
    cases = [run_case('partial_breakfast_no_solution', 0.5, 2100),
             run_case('full_breakfast_lower_rest_ceiling', 1, 1800),
             run_case('full_breakfast_no_portion_change_needed', 1, 2100)]
    result = {'cases': cases, 'note': 'Fixed illustrative scenarios, not a representative success-rate study. Targets were not relaxed after planning.'}
    target = ROOT / 'artifacts/training-checkin-verification.json'
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=True, indent=2))


if __name__ == '__main__':
    run()
