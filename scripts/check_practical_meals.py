"""Live GLM development comparison; preserves all failures and never approves a plan."""
import argparse
import copy
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evaluation.independent import score, practical_score


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--case', choices=['initial', 'changed_requirements', 'infeasible_zero_budget', 'separate_control_without_time_limit'], help='Run only one case; preserve previous evidence files.')
    args = parser.parse_args()
    baseline_path = ROOT / 'artifacts/glm-text-smoke-20261203T214102Z.json'
    baseline = json.loads(baseline_path.read_text(encoding='utf-8'))
    output = ROOT / 'artifacts' / ('practical-meals-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '.json')
    report = {'note': 'Real GLM; three paired synthetic development profiles, plus an explicitly separate no-time-limit control. Not a held-out or human taste evaluation. All failures retained.',
              'baseline': baseline_path.name, 'before': [], 'after': []}
    def save(): output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    with httpx.Client(base_url='http://127.0.0.1:8000', timeout=420, trust_env=False) as client:
        c = client.get('/api/catalog').raise_for_status().json()
        assert c['meal_quality_policy']['version'] == 'meal-prep-v1'
        before_saved = client.get('/api/plans/latest').raise_for_status().json()
        report['model'] = client.get('/api/model-status').raise_for_status().json()
        cases = []
        for case in baseline['cases']:
            r = case['result']; p = r['profile']
            report['before'].append({'case': case['case'], 'numerical': score(p, r['meals'], c), 'quality': practical_score(p, r['meals'], c)})
            cases.append((case['case'], p))
        control = copy.deepcopy(cases[1][1]); control['max_minutes'] = None
        cases.append(('separate_control_without_time_limit', control))
        if args.case:
            cases = [(label, profile) for label, profile in cases if label == args.case]
        report['selected_cases'] = [label for label, _ in cases]
        save()
        for label, p in cases:
            start = time.monotonic()
            response = client.post('/api/proposals', json={'profile': p, 'mode': 'agent'})
            r = response.json()
            row = {'case': label, 'http_status': response.status_code, 'seconds': round(time.monotonic()-start, 2), 'result': r}
            if response.status_code == 200:
                row['numerical'] = score(r['profile'], r['meals'], c)
                row['quality'] = practical_score(r['profile'], r['meals'], c)
                row['profile_unchanged'] = r['profile'] == p
                assert r['assessment']['passed'] == (row['numerical']['all_constraints_met'] and row['quality']['practical_checks_met'])
            report['after'].append(row); save()
            print(label, response.status_code, r.get('status'), row.get('quality'), 'seconds', row['seconds'], flush=True)
        valid = next((row['result'] for row in report['after'] if row.get('result', {}).get('assessment', {}).get('passed')), None)
        if valid:
            changed = copy.deepcopy(valid['meals'])
            changed[0]['servings'] = 4
            response = client.post('/api/proposals/manual', json={'profile': valid['profile'], 'meals': changed})
            manual = response.raise_for_status().json()
            assert not manual['assessment']['passed']
            rejected = client.post('/api/proposals/' + manual['id'] + '/approve', json={'confirm': True})
            assert rejected.status_code == 422
            report['manual_outsize_edit'] = {'assessment': manual['assessment'], 'approval_status': rejected.status_code}
        report['saved_plan_unchanged'] = before_saved == client.get('/api/plans/latest').raise_for_status().json()
        assert report['saved_plan_unchanged']; save()
    print('Evidence:', output, flush=True)


if __name__ == '__main__': main()
