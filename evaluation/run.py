"""Search-first evaluation entry point; historical scoring helpers remain for old artifacts."""
import argparse
from statistics import mean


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
    parser = argparse.ArgumentParser(description='Current search-first evaluation. Default: summarize saved evidence without API calls.')
    parser.add_argument('--live', action='store_true', help='Run real Flash/FlashX calls; may incur API charges.')
    parser.add_argument('--output', help='Required for live runs; use a new JSON path or resume an incomplete run.')
    args = parser.parse_args()
    if args.live:
        if not args.output:
            parser.error('--live requires --output to avoid overwriting the published study')
        from .current_pilot import main as run_current
        run_current(args.output)
    else:
        if args.output:
            parser.error('--output requires --live')
        from .summarize_current_pilot import main as summarize_current
        summarize_current()


if __name__ == '__main__':
    main()
