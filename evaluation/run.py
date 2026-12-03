"""Run real configured-model comparisons: python -m evaluation.run [--limit 2]."""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean

from app.agent import run_agent
from app.core import load_catalog
from app.model import get_model, ModelError
from app.schemas import Profile
from app.schemas import Meal
from app.portions import repair_portions
from .independent import score


class ReuseFirstResponse:
    """Controlled comparison: same genuine first draft, actual model revisions."""
    def __init__(self, model, first):
        self.model = model
        self.name = model.name
        self.first = first

    def complete(self, messages, schema):
        if self.first is not None:
            result, self.first = self.first, None
            return result
        return self.model.complete(messages, schema)


def summarize(results):
    summaries = {}
    for mode in ('one_shot', 'verify_only', 'tools_only', 'agent'):
        subset = [r for r in results if r.get('mode') == mode]
        completed = [r for r in subset if 'metrics' in r]
        if subset:
            summaries[mode] = {'attempted_profiles': len(subset), 'completed_profiles': len(completed),
                'model_errors': sum(bool(r.get('error')) for r in subset),
                'all_constraints_rate': sum(r['metrics']['all_constraints_met'] for r in completed) / len(subset),
                'mean_seconds_completed': mean(r['model_seconds'] for r in completed) if completed else None,
                'calorie_day_rate': sum(r['metrics']['calorie_days_met'] for r in completed) / (7 * len(subset)),
                'protein_day_rate': sum(r['metrics']['protein_days_met'] for r in completed) / (7 * len(subset))}
    return summaries


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--limit', type=int, default=6)
    parser.add_argument('--output', default='artifacts/evaluation-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ') + '.json')
    args = parser.parse_args()
    catalog, model = load_catalog(), get_model()
    rows = json.loads(Path('evaluation/profiles.json').read_text(encoding='utf-8'))[:args.limit]
    results = []
    summaries = {}
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    for row in rows:
        print('Evaluating', row['id'], flush=True)
        profile = Profile(**row['profile'])
        try:
            baseline = run_agent(profile, catalog, model, mode='one_shot')
            first = baseline['trace'][0]['response'] if baseline['trace'] else None
            # Baselines share identical output: verification changes visibility, not the plan.
            for mode, result in [('one_shot', baseline), ('verify_only', baseline)]:
                metrics = score(profile.model_dump(), result['meals'], catalog)
                results.append({'profile_id': row['id'], 'mode': mode, 'metrics': metrics,
                    'model_seconds': result['seconds'], 'attempts': len(result['trace']),
                    'violations_visible': mode != 'one_shot', 'result': result})
                print(mode, metrics['all_constraints_met'], metrics['purchase_cost'], flush=True)
            tool_meals, tool_event = repair_portions(profile, [Meal(**m) for m in baseline['meals']], catalog)
            tool_metrics = score(profile.model_dump(), [m.model_dump() for m in tool_meals], catalog)
            results.append({'profile_id': row['id'], 'mode': 'tools_only', 'metrics': tool_metrics,
                'model_seconds': baseline['seconds'], 'attempts': len(baseline['trace']),
                'tool_event': tool_event, 'meals': [m.model_dump() for m in tool_meals], 'profile': profile.model_dump(),
                'note': 'Same first model draft plus numerical portion search, no further model calls; time reports model time only.'})
            try:
                agent = run_agent(profile, catalog, ReuseFirstResponse(model, first), mode='agent')
                metrics = score(profile.model_dump(), agent['meals'], catalog)
                results.append({'profile_id': row['id'], 'mode': 'agent', 'metrics': metrics,
                    'error': next((t['error'] for t in agent['trace'] if 'error' in t), None),
                    'model_seconds': round(agent['seconds'] + (baseline['seconds'] if first is not None else 0), 3),
                    'attempts': len(agent['trace']), 'violations_visible': True, 'result': agent})
                print('agent', metrics['all_constraints_met'], metrics['purchase_cost'], flush=True)
            except ModelError as exc:
                results.append({'profile_id': row['id'], 'mode': 'agent', 'error': str(exc)})
        except ModelError as exc:
            for mode in ('one_shot', 'verify_only', 'tools_only', 'agent'):
                results.append({'profile_id': row['id'], 'mode': mode, 'error': str(exc)})
        summaries = summarize(results)
        output.write_text(json.dumps({'model': model.name, 'provider': model.provider, 'temperature': 0, 'seed': 5560 if model.provider == 'local' else None,
            'catalog_sha256': hashlib.sha256(json.dumps(catalog, sort_keys=True).encode()).hexdigest(),
            'note': 'Small synthetic-profile DEVELOPMENT study, not held-out. Portion tool was added after observing failures on these profiles. Same genuine initial draft reused across modes. tools_only isolates numerical repair from further model revision. Independent arithmetic, shared source labels. Zero budget intentionally infeasible. Failed calls retained.',
            'summary': summaries, 'runs': results}, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(summaries, indent=2), flush=True)


if __name__ == '__main__':
    main()
