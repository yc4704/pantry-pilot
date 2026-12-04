"""Temporary-state integration smoke; --live-glm uses the configured free text model."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fastapi.testclient import TestClient
from app import calendar
from app.main import create_app
from app.model import GlmModel
from app.schemas import Profile, Meal
from app.core import load_catalog, assess
from app.agent import shortlist
from app.practical import repair_week
from check_training_checkin import run_case


class SmokeModel:
    name = 'mock-intent'
    def __init__(self, live):
        self.live = live
        self.calls = 0
        if live:
            self.name = GlmModel.name
    def complete(self, messages, schema):
        self.calls += 1
        if self.live:
            if self.calls > 1:
                time.sleep(10)  # Pace the smoke test; provider quota failures still remain explicit.
            return GlmModel().complete(messages, schema)
        return json.dumps({'action': 'summary' if self.calls == 3 else 'replace', 'date': None,
                           'meal': 'dinner' if self.calls == 2 else None, 'recipe_id': None})


def run(live=False):
    catalog = load_catalog()
    old_report = json.loads((ROOT / 'artifacts/glm-text-smoke-20261203T214102Z.json').read_text(encoding='utf-8'))
    seed = next(c['result'] for c in old_report['cases'] if c['case'] == 'changed_requirements')
    profile = Profile(**(seed['profile'] | {'budget': 100}))
    meals, _ = repair_week(profile, [Meal(**m) for m in seed['meals']], catalog, shortlist(profile, catalog))
    assert assess(profile, meals, catalog)['passed']
    model = SmokeModel(live)
    saved_clock = calendar.utc_now
    calendar.utc_now = lambda: datetime(2026, 12, 3, 17, tzinfo=timezone.utc)
    report = {'mode': 'live_glm' if live else 'mock_intent', 'catalog_records': len(catalog['recipes']),
              'limits': 'Fixed synthetic user, real catalog, scenario prices; temporary database, no live user state changed.'}
    try:
        with TemporaryDirectory(prefix='pantry-workflow-') as directory:
            client = TestClient(create_app(catalog=catalog, db_path=Path(directory) / 'test.db', model=model))
            state = client.put('/api/profile', json={'version': 0, 'profile': profile.model_dump()})
            assert state.status_code == 200
            assert client.put('/api/pantry', json={'version': 1, 'items': profile.model_dump()['pantry']}).status_code == 200
            draft = client.post('/api/proposals/manual', json={'profile': profile.model_dump(), 'meals': [m.model_dump() for m in meals],
                        'week_start': '2026-11-30', 'timezone': 'America/New_York'}).json()
            assert client.post('/api/proposals/' + draft['id'] + '/approve', json={'confirm': True}).status_code == 200
            assert client.get('/api/plans/week?week_start=2026-12-07').json()['plan'] is None
            conversation, version, turns = None, 0, []
            for text in ['我想换一道菜。', '换今天的晚餐，选库里面另一道符合当前要求的就行。', '今天吃什么？']:
                response = client.post('/api/chat', json={'text': text, 'version': version, 'conversation_id': conversation,
                                                        'timezone': 'America/New_York'})
                body = response.json()
                turns.append({'input': text, 'http_status': response.status_code, 'action': body.get('action'),
                              'text': body.get('text'), 'error': body.get('detail'),
                              'proposal_status': (body.get('proposal') or {}).get('status'),
                              'changes': (body.get('proposal') or {}).get('changes')})
                if response.status_code != 200:
                    break
                conversation, version = body['conversation_id'], body['version']
                if body.get('proposal') and body['proposal'].get('replacement_found'):
                    assert client.get('/api/plans/latest').json()['version'] == 1
                    saved = client.post('/api/proposals/' + body['proposal']['id'] + '/approve', json={'confirm': True})
                    turns[-1]['approval_http_status'] = saved.status_code
                    assert saved.status_code == 200
            report.update(turns=turns, model_calls=model.calls,
                          saved_version=client.get('/api/plans/latest').json()['version'],
                          settings_version=client.get('/api/profile').json()['version'])
            report['passed'] = len(turns) == 3 and [r['action'] for r in turns] == ['clarify','replace','summary'] and all(r['http_status'] == 200 for r in turns)
    finally:
        calendar.utc_now = saved_clock
    if not live:
        report['training_cases'] = [run_case('partial_breakfast_with_catalog_fallback', 0.5, 2100),
                                    run_case('full_breakfast_lower_rest_ceiling', 1, 1800)]
    target = ROOT / ('artifacts/backend-workflows-live-glm.json' if live else 'artifacts/backend-workflows-verification.json')
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=True, indent=2))
    if not report['passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--live-glm', action='store_true')
    run(parser.parse_args().live_glm)
