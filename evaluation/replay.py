"""Development comparison reusing saved genuine first drafts, with REAL revisions.

Usage: python -m evaluation.replay
Original artifacts/evaluation.json is preserved. This is not a held-out experiment.
"""
import hashlib
import json
from pathlib import Path
from time import perf_counter

from app.agent import run_agent
from app.core import load_catalog
from app.model import LocalModel, ModelError
from app.portions import repair_portions
from app.schemas import Profile, Meal
from .independent import score
from .run import ReuseFirstResponse, summarize


def main():
    original = json.loads(Path('artifacts/evaluation.json').read_text(encoding='utf-8'))
    catalog, model = load_catalog(), LocalModel()
    digest = hashlib.sha256(json.dumps(catalog, sort_keys=True).encode()).hexdigest()
    assert digest == original['catalog_sha256'], 'Catalog changed; run a new controlled study instead.'
    results = []
    for baseline in [r for r in original['runs'] if r.get('mode') == 'one_shot' and 'result' in r]:
        name = baseline['profile_id']
        print('Replaying genuine baseline:', name, flush=True)
        p = Profile(**baseline['result']['profile'])
        for mode in ('one_shot', 'verify_only'):
            results.append(baseline | {'mode': mode, 'violations_visible': mode != 'one_shot'})
        t0 = perf_counter()
        repaired, event = repair_portions(p, [Meal(**m) for m in baseline['result']['meals']], catalog)
        serialized = [m.model_dump() for m in repaired]
        results.append({'profile_id': name, 'mode': 'tools_only', 'metrics': score(p.model_dump(), serialized, catalog),
                        'model_seconds': baseline['model_seconds'], 'tool_seconds': perf_counter() - t0,
                        'tool_event': event, 'meals': serialized, 'profile': p.model_dump()})
        first = baseline['result']['trace'][0]['response'] if baseline['result']['trace'] else None
        try:
            result = run_agent(p, catalog, ReuseFirstResponse(model, first), mode='agent')
            metrics = score(p.model_dump(), result['meals'], catalog)
            results.append({'profile_id': name, 'mode': 'agent', 'metrics': metrics, 'result': result,
                'error': next((t['error'] for t in result['trace'] if 'error' in t), None),
                'model_seconds': result['seconds'] + baseline['model_seconds']})
            print('Final:', metrics['all_constraints_met'], metrics['purchase_cost'], flush=True)
        except ModelError as exc:
            results.append({'profile_id': name, 'mode': 'agent', 'error': str(exc)})
        output = {'model': model.name, 'catalog_sha256': digest, 'temperature': 0, 'seed': 5560,
            'note': 'Development replay on the same six synthetic profiles used to diagnose failures; not held out. Initial model responses reused from preserved evaluation.json. All revision responses are new real local inference. Tools-only separates numerical correction from additional LLM revision.',
            'summary': summarize(results), 'runs': results}
        Path('artifacts/evaluation-with-tools.json').write_text(json.dumps(output, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(summarize(results), indent=2), flush=True)


if __name__ == '__main__':
    main()
