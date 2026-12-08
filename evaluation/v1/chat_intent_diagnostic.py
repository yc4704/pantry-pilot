"""Reproduce the two latte intents with one provider request each and USDA disabled."""
import argparse
import os
import time
from pathlib import Path

from evaluation.v1 import chat_new_intents as base
from evaluation.v1.common import ROOT, finish, start

CASES = (('en', 'Had a grande latte with 2% milk this morning'), ('zh', '早上喝了一杯大杯拿铁'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--output', type=Path, default=Path('artifacts/v1-chat-intent-diagnostic-20261208.json'))
    args = parser.parse_args()
    if (ROOT / args.output).exists():
        parser.error('Output already exists. Choose a new path to preserve earlier evidence.')
    if args.dry_run:
        for language, prompt in CASES:
            base.one_run('log_extra', language, prompt, True, intent_diagnostic=True)
        print(f'{len(CASES)} GLM requests planned, 0 USDA requests. Dry run complete.')
        return
    if not base.load_key():
        parser.error('ZHIPU_API_KEY is not set.')
    os.environ.update(GLM_TEXT_MODEL=base.MODEL, FDC_API_KEY='')
    report = start('Latte intent diagnostic', 'local_api', '§13.2 diagnostic', model=base.MODEL)
    report['runs'] = []
    for language, prompt in CASES:
        if report['runs']:
            time.sleep(2)
        report['runs'].append(base.one_run('log_extra', language, prompt, False, intent_diagnostic=True))
        finish(report, args.output)
    print(ROOT / args.output)


if __name__ == '__main__':
    main()
