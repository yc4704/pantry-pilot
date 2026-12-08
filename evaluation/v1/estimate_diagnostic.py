"""Diagnostic for the §4.2 re-run: why the live off-plan estimates gave no numbers.

Sends exactly the estimate request the app sent in those runs (app.dishes.estimate_lines, same messages
and schema), 2 times each for the English and the Chinese milk tea: 4 glm-4.7-flashx requests, nothing
else. Keeps the raw reply and applies the app's own parse and filters step by step to show where it fails.
Evidence type: 本地真实API. Run: python -m evaluation.v1.estimate_diagnostic [--safe-output-metadata] [--dry-run]
"""
import json
import os
import sys
import time

from pydantic import ValidationError

from app.model import GlmModel, ModelError, parse_model_json
from app.dishes import DishEstimate, estimate_messages
from evaluation.v1.chat_new_intents import load_key
from evaluation.v1.common import ROOT, finish, start

OUT = 'artifacts/v1-estimate-diagnostic-20261208.json'
SAFE_OUT = 'artifacts/v1-estimate-output-diagnostic-20261208.json'
ROWS = {'en': [{'index': 0, 'text': '1.0 count medium boba milk tea, 30% sugar'}],
        'zh': [{'index': 0, 'text': '1.0 count 中杯三分糖奶茶'}]}


class Raw(GlmModel):
    """Same provider call; keeps the raw text before the app parses it."""
    last = None

    def complete(self, messages, schema):
        out = super().complete(messages, schema)
        Raw.last = out
        return out


def main():
    safe = '--safe-output-metadata' in sys.argv
    out = SAFE_OUT if safe else OUT
    if '--dry-run' in sys.argv:
        print(json.dumps({'calls': 4, 'output': out, 'records_raw_output': not safe}))
        return
    if not load_key():
        raise SystemExit('ZHIPU_API_KEY is not set; nothing was run.')
    os.environ['GLM_TEXT_MODEL'] = 'glm-4.7-flashx'
    if (ROOT / out).exists():
        raise SystemExit('Record already exists; keep it instead of repeating paid calls.')
    report = start('estimate diagnostic for off-plan milk tea', 'local_api', '§4.2 follow-up', model='glm-4.7-flashx')
    report['records_raw_output'] = not safe
    report['calls'] = []
    model = Raw(max_attempts=1)
    for lang in ('en', 'zh'):
        for attempt in (1, 2):
            if report['calls']:
                time.sleep(2)
            rows = ROWS[lang]
            row = {'language': lang, 'attempt': attempt, 'request_rows': rows}
            Raw.last = None
            raw = None
            t0 = time.perf_counter()
            try:
                raw = model.complete(estimate_messages(rows), DishEstimate)
                row['output_length'] = len(raw) if isinstance(raw, str) else 0
                if not safe:
                    row['raw'] = str(raw)[:4000]
            except ModelError as exc:
                row.update(error_code=getattr(exc, 'code', None), status=getattr(exc, 'status', None),
                           finish_reason=getattr(exc, 'finish_reason', None),
                           output_length=getattr(exc, 'output_length', None))
                if not safe:
                    row['raw'] = str(Raw.last)[:4000] if Raw.last is not None else None
            row['seconds'] = round(time.perf_counter() - t0, 2)
            if raw is not None and 'error_code' not in row:
                try:
                    parsed = parse_model_json(raw, DishEstimate)
                    lines = [l.model_dump() for l in parsed.lines]
                    row['parsed_lines'] = lines
                    row['kept_by_app_filter'] = [l for l in lines if l['index'] in {r['index'] for r in rows}
                                                 and l['kcal_per_100g_low'] <= l['kcal_per_100g_high']
                                                 and l['protein_per_100g'] + l['carbs_per_100g'] + l['fat_per_100g'] <= 100.5]
                except (ValueError, ValidationError) as exc:
                    row['parse_error'] = type(exc).__name__ if safe else str(exc)[:1000]
            report['calls'].append(row)
            finish(report, out)
            print(lang, attempt, row['seconds'], 'error' if 'error_code' in row else 'parse_error' if 'parse_error' in row
                  else f"kept {len(row['kept_by_app_filter'])}/{len(row['parsed_lines'])}", flush=True)
    print(finish(report, out))


if __name__ == '__main__':
    main()
