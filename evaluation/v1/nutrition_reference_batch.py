"""One bounded real-model batch against six fixed USDA records; no human ratings."""
import hashlib
import json
import os
import time
import sys
from pathlib import Path
from app.model import GlmModel, ModelError
from app.dishes import estimate_lines
from evaluation.v1.chat_new_intents import load_key

def main():
    heldout = '--heldout' in sys.argv
    suffix = '-heldout' if heldout else '-network-retry' if '--network-retry' in sys.argv else ''
    out = Path(f'artifacts/nutrition-reference-batch-20261208{suffix}.json')
    if out.exists():
        raise SystemExit('Existing evidence preserved.')
    source = Path('evaluation/v1/nutrition-heldout-reference.json' if heldout else 'data/usda_plant_reference.json')
    reference = json.loads(source.read_text())
    ids = [168463, 168483, 168878, 168917, 169283, 169967]
    foods = reference['foods'] if heldout else [next(f for f in reference['foods'] if f['fdc_id'] == i) for i in ids]
    rows = [{'index': i, 'text': '100 g ' + f['description']} for i, f in enumerate(foods)]
    record = {'code_commit': '803cfeb', 'scope': 'Local production estimate_lines with real GLM; six fixed foods in one batch, not six independent calls or a population benchmark.',
              'reference_file': str(source), 'reference_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
              'release': reference.get('release', 'USDA SR Legacy April 2018'), 'source_url': reference.get('source_url', 'https://fdc.nal.usda.gov/download-datasets/'),
              'model': 'glm-4.7-flashx', 'request': rows, 'references': foods,
              'predefined_checks': 'Kcal midpoint relative error; kcal interval coverage; absolute protein error. Descriptive pilot, no clinical accuracy threshold.'}
    if heldout:
        record['code_commit'] = '6da76e1 plus catalog/allergen follow-up working changes'
    out.write_text(json.dumps(record, indent=2), encoding='utf-8')
    if not load_key():
        raise SystemExit('Missing key; no call made.')
    os.environ['GLM_TEXT_MODEL'] = 'glm-4.7-flashx'
    started = time.perf_counter()
    try:
        estimates = estimate_lines(GlmModel(max_attempts=1), rows)
        record['results'] = []
        for i, f in enumerate(foods):
            r = {'fdc_id': f['fdc_id'], 'description': f['description'], 'reference': f['per_100g']}
            if i not in estimates:
                r['status'] = 'missing_valid_estimate'
            else:
                e = estimates[i]
                kcal = f['per_100g']['kcal']
                mid = (e.kcal_per_100g_low + e.kcal_per_100g_high) / 2
                r.update(status='measured', estimate=e.model_dump(), kcal_midpoint=mid,
                         kcal_relative_error=round(abs(mid-kcal)/kcal,4),
                         interval_covers_reference=e.kcal_per_100g_low <= kcal <= e.kcal_per_100g_high,
                         protein_absolute_error=round(abs(e.protein_per_100g-f['per_100g']['protein_g']),3))
            record['results'].append(r)
    except ModelError as exc:
        record['error'] = {'code': exc.code, 'provider_code': getattr(exc,'provider_code',None)}
    record['seconds'] = round(time.perf_counter()-started,3)
    out.write_text(json.dumps(record, indent=2), encoding='utf-8')
    print(json.dumps(record, indent=2))

if __name__ == '__main__':
    main()
