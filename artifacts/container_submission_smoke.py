"""Run inside the disposable submission container; no external provider requests."""
import json, os, sys, time, urllib.request, urllib.error
sys.path.insert(0, '/app')
from scripts.seed_mobile_demo import DEMO_PROFILE
from app.core import load_catalog
from app.quality import portion_options

checks = []
def request(path, payload=None, method=None):
    req = urllib.request.Request('http://127.0.0.1:8000' + path,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={'Content-Type': 'application/json'}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=120) as response:
            data = response.read()
            return response.status, json.loads(data) if 'application/json' in response.headers.get('Content-Type', '') else data.decode()
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())
def check(name, passed, details=None):
    checks.append({'name': name, 'passed': bool(passed), 'details': details})

result = {'date': '2026-12-08', 'baseline': '286da1b', 'evidence_type': 'fresh no-cache Linux Docker build and local HTTP inside container', 'external_model_calls': 0, 'checks': checks}
try:
    catalog = load_catalog()
    result['catalog'] = {'records': len(catalog['recipes']), 'ingredients': len(catalog['ingredients']),
        'standalone': sum(bool(portion_options(r, catalog)) and r.get('quantities_complete', True) for r in catalog['recipes'])}
    check('no secrets or development state', not any(os.getenv(k) for k in ('ZHIPU_API_KEY', 'FDC_API_KEY', 'DEMO_PASSCODE')) and not os.path.exists('/app/.env') and not os.path.exists('/app/tests'))
    check('non-root user', os.getuid() != 0, {'uid': os.getuid()})
    for path in ('/health', '/mobile', '/', '/docs', '/openapi.json', '/api/catalog', '/api/profile', '/api/pantry'):
        status, body = request(path)
        check(path, status == 200, {'http_status': status})
    _, model = request('/api/model-status')
    check('no model key', not model['configured'], model)
    started = time.perf_counter()
    status, proposal = request('/api/proposals', {'profile': DEMO_PROFILE, 'week_start': '2026-12-14'})
    result['generation_seconds'] = round(time.perf_counter() - started, 3)
    check('qualified fallback', status == 200 and proposal['assessment']['passed'] and proposal['execution'] == 'verified_fallback',
          {'execution': proposal.get('execution'), 'meals': len(proposal.get('meals', [])), 'timings': proposal.get('timings')})
    check('unchanged targets', all(proposal['profile'][k] == DEMO_PROFILE[k] for k in ('training_targets', 'rest_targets')), {k: proposal['profile'][k] for k in ('training_targets', 'rest_targets')})
    status, _ = request('/api/proposals/' + proposal['id'] + '/approve', {'confirm': True})
    _, saved = request('/api/plans/week?week_start=2026-12-14')
    check('approve and reload', status == 200 and saved['plan']['meals'] == proposal['meals'], {'status': saved['status']})
    _, pantry = request('/api/pantry')
    status, _ = request('/api/pantry', {'version': pantry['version'], 'items': [{'ingredient_id': 'egg', 'unit': 'count', 'quantity': 3}]}, 'PUT')
    _, reread = request('/api/pantry')
    check('inventory save and reload', status == 200 and any(i['ingredient_id'] == 'egg' and i['quantity'] == 3 for i in reread['items']))
    status, _ = request('/api/pantry', {'version': pantry['version'], 'items': []}, 'PUT')
    check('stale inventory write', status == 409, {'http_status': status})
    result['saved_week'] = '2026-12-14'
except Exception as exc:
    result['error'] = type(exc).__name__ + ': ' + str(exc)
result['passed'] = 'error' not in result and all(row['passed'] for row in checks)
print(json.dumps(result, ensure_ascii=False, indent=2))
sys.exit(0 if result['passed'] else 1)
