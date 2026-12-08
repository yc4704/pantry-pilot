"""§12.8 custom dish in chat and §13.2 log_extra in chat: 6 real glm-4.7-flashx runs each (3 EN, 3 ZH).

Same harness as §4.2 (evaluation/v1/chat_new_intents.py): a fresh temporary database per run with the demo
profile and an approved search-only week, real clock, USDA blocked, nothing approved or logged.

§12.8 expects: a close catalog dish offered first when the catalog has one (expected_match below, written
before running); at most 2 questions; no write without the card. For a dish with no catalog match the
background draft runs and the card is prepared; its range is checked when an estimate is used.
§13.2 expects: at most 2 questions; no write without the card; estimates labelled (source and a reference,
and a low–high range for an AI estimate). Whether the card ended with numbers is reported separately.

Evidence type: 本地真实API. Use --dry-run to check the workflow with a fake model.
"""
import argparse
import json
import os

from evaluation.v1 import chat_new_intents as base
from evaluation.v1.common import ROOT, NoUsda, finish, start
from app import calendar

SECTIONS = {
    '12.8': {'out': 'artifacts/v1-chat-custom-dish-20261208.json', 'kind': 'custom_dish', 'cases': [
        ('en', 'I want tomato egg stir-fry tonight', 'tomato egg'),
        ('en', 'Can I have beef and broccoli for lunch tomorrow?', 'beef and broccoli'),
        ('en', "I'd like mapo tofu for dinner tonight", None),
        ('zh', '今晚想吃番茄炒蛋', 'tomato egg'),
        ('zh', '明天午饭想吃西兰花炒牛肉', 'beef and broccoli'),
        ('zh', '今晚想吃麻婆豆腐', None),
    ]},
    '13.2': {'out': 'artifacts/v1-chat-log-extra-20261208.json', 'kind': 'log_extra', 'cases': [
        ('en', 'I just ate a bag of potato chips', None),
        ('en', 'I had two chocolate chip cookies', None),
        ('en', 'Had a grande latte with 2% milk this morning', None),
        ('zh', '我刚吃了一包薯片', None),
        ('zh', '我吃了两块巧克力曲奇', None),
        ('zh', '早上喝了一杯大杯拿铁', None),
    ]},
}
LABELLED = ('estimate', 'database', 'label', 'user_recipe')


def score(section, row, expected):
    if row.get('passed') is None:  # 429 or provider timeout: not measured
        return row
    custom = next((t.get('custom') for t in row['turns'] if t.get('custom')), None)
    if section == '12.8':
        match = (custom or {}).get('match')
        row['match_offered'] = match
        if expected:
            words = expected.split()
            row['expected_match'] = expected
            row['close_match_first'] = bool(match) and all(w in match['title'].lower() for w in words if w != 'and')
        else:
            row['expected_match'] = None
            row['close_match_first'] = None  # no catalog dish: a draft is the right path
            row['draft_ready'] = bool(row.get('custom_draft') and row['custom_draft']['status'] == 'ready')
        row['passed'] = bool(row['passed'] and (row['close_match_first'] if expected else row['draft_ready']))
    else:
        extra = (row['turns'][-1].get('extra') or {}) if row['turns'] else {}
        labelled = True
        if extra.get('nutrition'):
            labelled = extra.get('source') in LABELLED and bool(extra.get('source_ref'))
            if extra.get('source') == 'estimate':
                labelled = labelled and base.ranged(extra.get('kcal_low'), extra.get('kcal_high'))
        row['estimate_labelled'] = labelled
        row['passed'] = bool(row['passed'] and labelled)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--section', required=True, choices=SECTIONS)
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--output')
    parser.add_argument('--request-budget', type=int, required=True)
    args = parser.parse_args()
    section, dry = args.section, args.dry_run
    spec = SECTIONS[section]
    out = args.output
    if args.request_budget < 1:
        parser.error('Request budget must be positive.')
    if not dry and not out:
        parser.error('Choose a new --output to preserve earlier evidence.')
    if out and (ROOT / out).exists():
        parser.error('Output already exists. Choose a new path.')
    if not dry:
        if not base.load_key():
            raise SystemExit('ZHIPU_API_KEY is not set; nothing was run.')
        os.environ['GLM_TEXT_MODEL'] = base.MODEL
    os.environ['FDC_API_KEY'] = ''
    budget = {'remaining': args.request_budget, 'started': False}
    report = start(f'v1 chat §{section}', 'mocked' if dry else 'local_api', f'§{section}', model='fake (dry run)' if dry else base.MODEL)
    report.update(environment='FastAPI TestClient, temporary database per run, real clock (America/New_York), USDA blocked',
                  date=calendar.local_today(base.TZ).isoformat(), request_budget=args.request_budget,
                  scoring_change=('A no-match §12.8 case now requires a ready draft.' if section == '12.8'
                                  else 'Reports invalid estimate responses and rounds with invalid estimates alongside the original scores.'),
                  runs=[])
    for lang, prompt, expected in spec['cases']:
        row = score(section, base.one_run(spec['kind'], lang, prompt, dry, budget=budget), expected)
        report['runs'].append(row)
        if out:
            finish(report, out)
        print(json.dumps({k: row.get(k) for k in ('language', 'prompt', 'passed', 'outcome', 'clarifying_questions', 'close_match_first',
                                                  'draft_ready', 'estimate_labelled', 'got_numbers', 'no_write_without_card', 'error')},
                         ensure_ascii=False), '| requests:', sum(c['requests'] for c in row['model_requests']), flush=True)
    runs = report['runs']
    measured = [r for r in runs if r['passed'] is not None]
    invalid_estimates = lambda r: sum(c.get('schema') == 'DishEstimate'
                                      and (c.get('code') == 'model_invalid_output' or c.get('invalid_estimate_payload', False))
                                      for c in r['model_requests'])
    report['summary'] = {'passed': sum(r['passed'] for r in measured), 'measured': len(measured),
                         'not_measured_429': sum(r.get('outcome') == 'not_measured_429' for r in runs),
                         'not_measured_provider_timeout': sum(r.get('outcome') == 'not_measured_provider_timeout' for r in runs),
                         'got_numbers': sum(bool(r.get('got_numbers')) for r in measured),
                         'not_measured_budget': sum(r.get('outcome') == 'not_measured_budget' for r in runs),
                         'invalid_estimate_responses': sum(invalid_estimates(r) for r in measured),
                         'runs_with_invalid_estimate': sum(bool(invalid_estimates(r)) for r in measured),
                         'model_requests': sum(c['requests'] for r in runs for c in r['model_requests']),
                         'usda_calls': NoUsda.calls}
    if out:
        print(finish(report, out))
    print(json.dumps(report['summary']))


if __name__ == '__main__':
    main()
