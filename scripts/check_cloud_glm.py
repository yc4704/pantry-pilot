"""Opt-in real-provider integration in temporary state. No user plans or secrets are exported."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import secrets
import sys
from tempfile import TemporaryDirectory
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fastapi.testclient import TestClient
from app.main import create_app
from app.vision import api_key
from scripts.seed_mobile_demo import DEMO_PROFILE


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--vision-image', type=Path, required=True, help='A nonprivate test photo to send to BigModel.')
    args = parser.parse_args()
    if not api_key():
        raise SystemExit('ZHIPU_API_KEY is not configured; no live test was run.')
    os.environ['DEMO_PASSCODE'] = secrets.token_urlsafe(24)
    os.environ['APP_ENV'] = 'cloud'
    os.environ['MODEL_PROVIDER'] = 'glm'
    report = {'checked_at_utc': datetime.now(timezone.utc).isoformat(), 'location': 'local application, live BigModel API',
              'limits': 'Synthetic profile and temporary database; not a Render connectivity or recognition-accuracy benchmark.', 'checks': []}
    output = ROOT / 'artifacts/cloud-glm-verification.json'
    def record(label, response, start, **extra):
        row = {'case': label, 'http_status': response.status_code, 'seconds': round(time.monotonic() - start, 2), **extra}
        if response.status_code != 200:
            row['error'] = response.json().get('detail')
        report['checks'].append(row)
        output.write_text(json.dumps(report, indent=2), encoding='utf-8')
        print(json.dumps(row), flush=True)
    with TemporaryDirectory(prefix='pantry-cloud-live-') as directory, TestClient(
            create_app(db_path=Path(directory) / 'live.db'), base_url='https://testserver') as client:
        client.post('/auth/login', json={'passcode': os.environ['DEMO_PASSCODE']}).raise_for_status()
        today = client.get('/api/today').json()
        start = time.monotonic()
        result = client.post('/api/proposals', json={'profile': DEMO_PROFILE, 'week_start': today['week_start'], 'timezone': today['timezone']})
        draft = result.json()
        record('weekly_generation', result, start, passed=draft.get('assessment', {}).get('passed', False),
               meals=len(draft.get('meals', [])), model=draft.get('model'))
        if result.status_code == 200 and draft['assessment']['passed']:
            client.post('/api/proposals/' + draft['id'] + '/approve', json={'confirm': True}).raise_for_status()
            before = client.get('/api/plans/latest').json()
            start = time.monotonic()
            reply = client.post('/api/chat', json={'text': "Replace today's dinner with another verified recipe.",
                                                'date': today['date'], 'timezone': today['timezone'], 'version': 0})
            body = reply.json()
            proposal = body.get('proposal') or {}
            record('chat_replacement', reply, start, action=body.get('action'),
                   found=proposal.get('replacement_found'), passed=proposal.get('assessment', {}).get('passed'),
                   saved_plan_unchanged=client.get('/api/plans/latest').json() == before)
            if proposal.get('replacement_found') and proposal['assessment']['passed']:
                start = time.monotonic()
                accepted = client.post('/api/proposals/' + proposal['id'] + '/approve', json={'confirm': True})
                record('confirm_replacement_in_temporary_state', accepted, start)
        start = time.monotonic()
        photo = client.post('/api/pantry/recognize', content=args.vision_image.read_bytes(), headers={'Content-Type': 'image/jpeg'})
        record('photo_recognition', photo, start, items=photo.json().get('items'),
               requires_confirmation=photo.json().get('requires_confirmation'))
    report['passed'] = (len(report['checks']) == 4 and all(r['http_status'] == 200 for r in report['checks'])
                        and report['checks'][0]['passed'] and report['checks'][1]['passed'])
    output.write_text(json.dumps(report, indent=2), encoding='utf-8')
    if not report['passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
