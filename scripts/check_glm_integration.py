"""Real GLM HTTP smoke checks; creates drafts, never approves or overwrites plans."""
import argparse
import copy
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evaluation.independent import score

import httpx


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--url', default='http://127.0.0.1:8000')
    args = parser.parse_args()
    output = Path('artifacts') / ('glm-text-smoke-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '.json')
    report = {'checked_at_utc': datetime.now(timezone.utc).isoformat(), 'cases': [],
              'note': 'Real provider, synthetic development profiles. Not a held-out benchmark. No approval calls.'}
    def save():
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    with httpx.Client(base_url=args.url, timeout=360, trust_env=False) as client:
        report['model_status'] = client.get('/api/model-status').raise_for_status().json()
        assert report['model_status']['model'] == 'glm-4.7-flash'
        catalog = client.get('/api/catalog').raise_for_status().json()
        before = client.get('/api/plans/latest').raise_for_status().json()
        start = time.monotonic()
        response = client.post('/api/interpret', json={'text': '每周预算60美元，不要花生，每道菜最多30分钟，偏好中餐。'})
        report['interpretation'] = {'http_status': response.status_code, 'seconds': round(time.monotonic()-start, 2), 'result': response.json()}
        save()
        print('Interpretation:', json.dumps(report['interpretation'], ensure_ascii=False), flush=True)
        profiles = [
            ('initial', {'cuisine_preference': 'Chinese 中式'}),
            ('changed_requirements', {'budget': 60, 'max_minutes': 30, 'allergens': ['peanut'],
                                      'cuisine_preference': 'Chinese 中式',
                                      'pantry': [{'ingredient_id': 'egg', 'quantity': 4, 'unit': 'count'}]}),
            ('infeasible_zero_budget', {'budget': 0}),
        ]
        for label, profile in profiles:
            start = time.monotonic()
            response = client.post('/api/proposals', json={'profile': profile, 'mode': 'agent'})
            result = response.json()
            case = {'case': label, 'http_status': response.status_code, 'seconds': round(time.monotonic()-start, 2), 'result': result}
            if response.status_code == 200:
                case['independent_metrics'] = score(result['profile'], result['meals'], catalog)
            report['cases'].append(case)
            save()
            print(label, response.status_code, result.get('status'), 'attempts', len(result.get('trace', [])),
                  'cost', result.get('assessment', {}).get('estimated_purchase_cost'), 'seconds', case['seconds'], flush=True)
        usable = next((c['result'] for c in report['cases'] if len(c['result'].get('meals', [])) == 21), None)
        if usable:
            changed = copy.deepcopy(usable['meals'])
            changed[0]['servings'] = 0.25 if changed[0]['servings'] != 0.25 else 0.5
            response = client.post('/api/assess', json={'profile': usable['profile'], 'meals': changed})
            report['manual_edit_recheck'] = {'http_status': response.status_code, 'result': response.json(),
                                            'meals': changed, 'profile': usable['profile']}
        report['saved_plan_unchanged'] = before == client.get('/api/plans/latest').raise_for_status().json()
        save()
        print('Evidence:', output, 'saved_plan_unchanged:', report['saved_plan_unchanged'], flush=True)


if __name__ == '__main__':
    main()
