"""Submission smoke check: isolated production files, real local HTTP, no API key."""
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import urllib.error

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.core import load_catalog
from app.quality import portion_options
from scripts.seed_mobile_demo import DEMO_PROFILE

result = {'date': '2026-12-08', 'baseline': '286da1b',
          'evidence_type': 'isolated production-file copy with existing Python environment; real local HTTP',
          'external_model_calls': 0, 'checks': []}
catalog = load_catalog()
result['catalog'] = {'records': len(catalog['recipes']), 'ingredients': len(catalog['ingredients']),
    'standalone': sum(bool(portion_options(r, catalog)) and r.get('quantities_complete', True) for r in catalog['recipes'])}

def record(name, passed, details):
    result['checks'].append({'name': name, 'passed': bool(passed), 'details': details})

with tempfile.TemporaryDirectory(prefix='pantry-submission-') as tmp:
    target = Path(tmp)
    for directory in ('app', 'data', 'static', 'scripts'):
        shutil.copytree(ROOT / directory, target / directory,
                        ignore=shutil.ignore_patterns('__pycache__', 'sources'))
    record('production-only tree', not (target / '.env').exists() and not (target / 'tests').exists(),
           'Only Docker COPY directories copied; no .env, tests, artifacts, model weights or original state.')
    env = dict(os.environ)
    for key in ('ZHIPU_API_KEY', 'FDC_API_KEY', 'DEMO_PASSCODE', 'MODEL_BASE_URL', 'PYTHONPATH'):
        env.pop(key, None)
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
    env.update({'STATE_DB': str(target / 'state.db'), 'DEMO_DB': str(target / 'demo.db'),
                'APP_ENV': 'local', 'SEED_DEMO': '1', 'MODEL_PROVIDER': 'glm',
                'GLM_TEXT_MODEL': 'glm-4.7-flash', 'PORT': str(port), 'APP_TIMEZONE': 'America/New_York'})
    def request(path, payload=None, method=None):
        req = urllib.request.Request(f'http://127.0.0.1:{port}{path}',
            data=json.dumps(payload).encode() if payload is not None else None,
            headers={'Content-Type': 'application/json'}, method=method)
        try:
            with urllib.request.urlopen(req, timeout=120) as response:
                data = response.read()
                return response.status, json.loads(data) if 'application/json' in response.headers.get('Content-Type', '') else data.decode()
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read())
    log = open(target / 'server.log', 'w', encoding='utf-8')
    process = subprocess.Popen([sys.executable, 'scripts/start_server.py'], cwd=target, env=env, stdout=log, stderr=log)
    try:
        for attempt in range(120):
            try:
                status, health = request('/health')
                break
            except OSError:
                if process.poll() is not None:
                    raise RuntimeError('Server exited before health check')
                time.sleep(.5)
        else:
            raise RuntimeError('Startup deadline exceeded')
        record('health', status == 200 and health['recipes'] == 64, health)
        for path in ('/mobile', '/', '/docs', '/openapi.json', '/api/catalog', '/api/profile', '/api/pantry'):
            status, body = request(path)
            record(path, status == 200, {'http_status': status})
        status, model = request('/api/model-status')
        record('no key configured', status == 200 and not model['configured'], model)
        started = time.perf_counter()
        status, proposal = request('/api/proposals', {'profile': DEMO_PROFILE, 'week_start': '2026-12-14'})
        result['generation_seconds'] = round(time.perf_counter() - started, 3)
        record('verified fallback without credentials', status == 200 and proposal['assessment']['passed'] and proposal['execution'] == 'verified_fallback',
            {'http_status': status, 'execution': proposal.get('execution'), 'meal_count': len(proposal.get('meals', [])), 'timings': proposal.get('timings')})
        record('unchanged nutrition targets', proposal['profile']['training_targets'] == DEMO_PROFILE['training_targets'] and proposal['profile']['rest_targets'] == DEMO_PROFILE['rest_targets'],
            {'training': proposal['profile']['training_targets'], 'rest': proposal['profile']['rest_targets']})
        status, approved = request('/api/proposals/' + proposal['id'] + '/approve', {'confirm': True})
        _, saved = request('/api/plans/week?week_start=2026-12-14')
        record('approval then independent read', status == 200 and saved['plan']['meals'] == proposal['meals'], {'http_status': status, 'week_status': saved['status']})
        _, pantry = request('/api/pantry')
        status, updated = request('/api/pantry', {'version': pantry['version'], 'items': [{'ingredient_id': 'egg', 'unit': 'count', 'quantity': 3}]}, 'PUT')
        _, reread = request('/api/pantry')
        record('inventory write and read', status == 200 and any(i['ingredient_id'] == 'egg' and i['quantity'] == 3 for i in reread['items']), {'http_status': status})
        status, _ = request('/api/pantry', {'version': pantry['version'], 'items': []}, 'PUT')
        record('stale write rejected', status == 409, {'http_status': status})
    except Exception as exc:
        result['error'] = type(exc).__name__ + ': ' + str(exc)
    finally:
        process.terminate()
        process.wait(timeout=20)
        log.close()
result['passed'] = 'error' not in result and all(row['passed'] for row in result['checks'])
output = ROOT / 'artifacts/submission-readiness-20261208.json'
output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(result, ensure_ascii=False, indent=2))
sys.exit(0 if result['passed'] else 1)
