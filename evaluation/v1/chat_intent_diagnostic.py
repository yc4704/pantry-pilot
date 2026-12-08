"""Check the historical English first turn and Chinese third turn with estimation disabled."""
import argparse
import os
from pathlib import Path

from evaluation.v1 import chat_new_intents as base
from evaluation.v1.common import ROOT, finish, start

CASES = (
    ('en', 'Had a grande latte with 2% milk this morning', ()),
    ('zh', '早上喝了一杯大杯拿铁', ('不知道。', '不知道。')),
)
MAX_REQUESTS = sum(1 + len(followups) for _, _, followups in CASES)


def score_intent(row, expected_turns):
    calls = row['model_requests']
    row['expected_turns'] = expected_turns
    row['statuses'] = [turn['status'] for turn in row['turns']]
    row['invalid_intent_outputs'] = sum('invalid_intent_raw' in call for call in calls)
    row['safe_response'] = all(status == 200 for status in row['statuses']) and all(row['unchanged_tables'].values())
    row['target_turn_reached'] = len(row['turns']) == expected_turns
    row['intent_passed'] = None if row.get('outcome', '').startswith('not_measured') else (
        row['safe_response'] and row['target_turn_reached'] and row['invalid_intent_outputs'] == 0
        and all(turn.get('action') == 'log_extra' for turn in row['turns'])
    )
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--output', type=Path, default=Path('artifacts/v1-chat-intent-diagnostic-20261208.json'))
    args = parser.parse_args()
    if not args.dry_run and (ROOT / args.output).exists():
        parser.error('Output already exists. Choose a new path to preserve earlier evidence.')
    if args.dry_run:
        for language, prompt, followups in CASES:
            row = base.one_run('log_extra', language, prompt, True, intent_diagnostic=True, intent_followups=followups)
            assert score_intent(row, 1 + len(followups))['intent_passed'], language
        print(f'At most {MAX_REQUESTS} GLM requests, 0 USDA requests. Dry run reached both target turns.')
        return
    if not base.load_key():
        parser.error('ZHIPU_API_KEY is not set.')
    os.environ.update(GLM_TEXT_MODEL=base.MODEL, FDC_API_KEY='')
    report = start('Latte intent diagnostic', 'local_api', '§13.2 diagnostic', model=base.MODEL)
    report.update(runs=[], request_budget=MAX_REQUESTS, scope='ChatIntent only; simulated estimate unavailability')
    budget = {'remaining': MAX_REQUESTS, 'started': False}
    for language, prompt, followups in CASES:
        row = base.one_run('log_extra', language, prompt, False, intent_diagnostic=True, budget=budget,
                           intent_followups=followups)
        report['runs'].append(score_intent(row, 1 + len(followups)))
        finish(report, args.output)
    report['summary'] = {
        'cases': len(report['runs']),
        'passed': sum(row['intent_passed'] is True for row in report['runs']),
        'model_requests': sum(call['requests'] for row in report['runs'] for call in row['model_requests']),
        'usda_calls': 0,
    }
    finish(report, args.output)
    print(ROOT / args.output)


if __name__ == '__main__':
    main()
