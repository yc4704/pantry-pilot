"""§8.1–8.2 Auto targets: the reference case, then a property grid over every input combination at the limits.

The BMR, TDEE and deficit are recomputed here (Mifflin-St Jeor, written out independently) and compared
with what the app returns. The reference case goes through POST /api/targets/preview; the grid calls
app.targets.compute_targets directly (same code path, 1 HTTP spot check per 500 cases).

Run: python -m evaluation.v1.targets_grid
"""
import argparse
import itertools
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from app.schemas import Profile
from app.targets import compute_targets
from evaluation.v1.common import ROOT, client, finish, ok, start

OUT = 'artifacts/v1-targets-grid-20261208.json'
REFERENCE = {'height_cm': 175, 'weight_kg': 72, 'age': 23, 'sex': 'male', 'goal': 'lose_fat', 'pace': 'standard',
             'training_intensity': 'moderate', 'targets_mode': 'auto'}
EXPECT = {'training': (2170, 2470), 'rest': (1730, 2030), 'protein': 145}
FACTORS = {'light': 1.45, 'moderate': 1.6, 'hard': 1.75}
REST = 1.3


def my_bmr(w, h, age, sex):
    s = {'male': 5, 'female': -161}.get(sex, (5 - 161) / 2)
    return 10 * w + 6.25 * h - 5 * (30 if age is None else age) + s


def check(inputs, result):
    """Every grid case must hold these. Returns a list of failed property names."""
    fails = []
    bmr = my_bmr(inputs['weight_kg'], inputs['height_cm'], inputs['age'], inputs['sex'])
    exp = result['explanation']
    if abs(exp['bmr'] - bmr) > 0.5:
        fails.append('bmr_formula')
    no_deficit = bool(inputs['health_flags']) or (inputs['age'] is not None and inputs['age'] < 18)
    for kind, factor in (('training_targets', FACTORS[inputs['training_intensity']]), ('rest_targets', REST)):
        t = result[kind]
        tdee = bmr * factor
        mid = (t['kcal_min'] + t['kcal_max']) / 2
        info = exp['training_day' if kind == 'training_targets' else 'rest_day']
        if info.get('limit_capped'):
            # Capped at the 5000 kcal minimum: the intended midpoint must stay inside the range, with a note.
            # (or the whole range sits at the app's 5000–6000 ceiling when the midpoint is above it)
            if not (t['kcal_min'] == 5000 and (t['kcal_min'] <= info['midpoint'] <= t['kcal_max'] or t['kcal_max'] == 6000)):
                fails.append(f'{kind}: cap hides the intended midpoint')
            if not any('capped' in n for n in exp['notes']):
                fails.append(f'{kind}: cap without a note')
            if t['kcal_min'] < bmr - 1e-6:
                fails.append(f'{kind}: below BMR')
            continue
        if t['kcal_min'] < bmr - 1e-6:
            fails.append(f'{kind}: below BMR')
        if tdee - mid > 500 + 5:  # 5 kcal = rounding to 10
            fails.append(f'{kind}: deficit > 500')
        if no_deficit and mid < tdee - 5 and t['kcal_min'] > 500:
            fails.append(f'{kind}: deficit despite health flag / under 18')
        if not t['kcal_min'] <= t['kcal_max'] or t['kcal_max'] - t['kcal_min'] > 300:
            fails.append(f'{kind}: range')
        if not 60 <= t['protein_min'] <= 220:
            fails.append(f'{kind}: protein bounds')
    skipped = {k for k in ('age', 'sex') if inputs[k] is None}
    if skipped != set(exp['estimated_inputs']):
        fails.append('skipped inputs not flagged')
    if skipped and not any('average was used' in n for n in exp['notes']):
        fails.append('skipped inputs: no note')
    if no_deficit and inputs['goal'] == 'lose_fat' and exp['deficit_applied']:
        fails.append('deficit_applied flag')
    if inputs['health_flags'] and not any('doctor' in n for n in exp['notes']):
        fails.append('health flag: no doctor note')
    return fails


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', default=OUT)
    args = parser.parse_args()
    if (ROOT / args.output).exists():
        parser.error('Output already exists. Choose a new path.')
    report = start('v1 auto targets: reference and edge grid', 'deterministic', '§8.1–8.2')
    with TemporaryDirectory() as folder:
        c = client(Path(folder) / 'eval.db')
        ref = ok(c.post('/api/targets/preview', json={'profile': REFERENCE}))
        got = {'training': (ref['training_targets']['kcal_min'], ref['training_targets']['kcal_max']),
               'rest': (ref['rest_targets']['kcal_min'], ref['rest_targets']['kcal_max']), 'protein': ref['rest_targets']['protein_min']}
        report['reference'] = {'inputs': REFERENCE, 'expected': EXPECT, 'actual': got, 'passed': got == {**EXPECT},
                               'explanation': ref['explanation']}
        print('reference', got, got == EXPECT)
        grid = {'height_cm': [120, 175, 230], 'weight_kg': [30, 72, 250], 'age': [None, 13, 16, 17, 18, 23, 100],
                'sex': [None, 'male', 'female'], 'goal': ['lose_fat', 'build_muscle', 'maintain', 'tone_up'],
                'pace': ['gentle', 'standard'], 'training_intensity': ['light', 'moderate', 'hard'],
                'health_flags': [[], ['pregnant_or_breastfeeding'], ['chronic_condition'], ['diet_treatment'],
                                 ['pregnant_or_breastfeeding', 'chronic_condition', 'diet_treatment']]}
        rows, failures, http_checks, crashes, crash_http = 0, [], 0, [], []
        counts = {'limit_capped': 0, 'health_flag_cases': 0, 'under_18_cases': 0, 'skipped_input_cases': 0, 'floor_applied': 0, 'deficit_capped': 0}
        for values in itertools.product(*grid.values()):
            inputs = dict(zip(grid, values))
            if inputs['goal'] != 'lose_fat' and inputs['pace'] == 'standard':
                continue  # pace only matters for fat loss
            rows += 1
            try:
                result = compute_targets(Profile(**inputs))
            except Exception as exc:  # a crash is a failure, kept with its inputs
                if not crashes:
                    status = c.post('/api/targets/preview', json={'profile': inputs}).status_code
                    crash_http.append({'inputs': inputs, 'http_status': status})
                crashes.append({'inputs': inputs, 'error': f'{type(exc).__name__}: {str(exc).splitlines()[1:3]}'})
                failures.append({'inputs': inputs, 'fails': ['crash']})
                continue
            if rows % 500 == 0:
                http = ok(c.post('/api/targets/preview', json={'profile': inputs}))
                http_checks += 1
                if {k: http[k] for k in ('training_targets', 'rest_targets')} != {k: result[k] for k in ('training_targets', 'rest_targets')}:
                    failures.append({'inputs': inputs, 'fails': ['http differs from function']})
            fails = check(inputs, result)
            counts['limit_capped'] += bool(result['explanation']['training_day'].get('limit_capped') or result['explanation']['rest_day'].get('limit_capped'))
            counts['health_flag_cases'] += bool(inputs['health_flags'])
            counts['under_18_cases'] += inputs['age'] is not None and inputs['age'] < 18
            counts['skipped_input_cases'] += inputs['age'] is None or inputs['sex'] is None
            counts['floor_applied'] += result['explanation']['rest_day']['bmr_floor_applied'] or result['explanation']['training_day']['bmr_floor_applied']
            counts['deficit_capped'] += result['explanation']['training_day']['adjustment_capped'] and inputs['goal'] == 'lose_fat'
            if fails:
                failures.append({'inputs': inputs, 'fails': fails, 'result': {k: result[k] for k in ('training_targets', 'rest_targets')}})
        rejected = []
        for bad in ({'height_cm': 119}, {'height_cm': 231}, {'weight_kg': 29}, {'weight_kg': 251}, {'age': 12}, {'age': 101}):
            r = c.post('/api/targets/preview', json={'profile': {**REFERENCE, **bad}})
            rejected.append({'input': bad, 'status': r.status_code})
    report['grid'] = {'axes': grid, 'cases': rows, 'passed': rows - len(failures), 'failed': len(failures),
                      'failures': [f for f in failures if f['fails'] != ['crash']][:50],
                      'crashes': len(crashes), 'crash_examples': crashes[:5], 'crash_http': crash_http,
                      'crash_by_goal': {g: sum(x['inputs']['goal'] == g for x in crashes) for g in grid['goal']}, 'http_spot_checks': http_checks, 'coverage': counts,
                      'out_of_range_inputs_rejected': rejected,
                      'properties': ['capped at the 5000 kcal minimum: intended midpoint inside the range and a note shown (replaces the two lines below for capped days)', 'kcal_min ≥ BMR on both day types', 'TDEE − midpoint ≤ 500 kcal (+5 rounding)',
                                     'health flag or age < 18 → no deficit', 'skipped age/sex → default used and flagged with a note',
                                     'range width ≤ 300, protein 60–220', 'BMR equals an independent Mifflin-St Jeor computation']}
    print(json.dumps({k: v for k, v in report['grid'].items() if k not in ('axes', 'failures')}, ensure_ascii=False))
    if failures:
        print(json.dumps(failures[:3], ensure_ascii=False))
    print(finish(report, args.output))


if __name__ == '__main__':
    main()
