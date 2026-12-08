"""§11.2 Nutrition lookup: cache and fallbacks. 模拟供应商 — USDA is replaced by a local fake; no network.

Each scenario uses a fresh app and database and calls POST /api/nutrition/lookup (and once the dish
preview), counting the fake's HTTP calls. A placeholder key is used; the check is that it travels only
in the X-Api-Key header and never appears in a URL, a response body or the app's log output.

Run: python -m evaluation.v1.nutrition_fallbacks
"""
import contextlib
import io
import json
import logging
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx

from evaluation.v1.common import client, finish, ok, start

OUT = 'artifacts/v1-nutrition-fallbacks-20261208.json'
FAKE_KEY = 'placeholder-key-for-eval-0000'
FOOD = {'fdcId': 1, 'description': 'Milk, whole', 'dataType': 'SR Legacy', 'servingSize': 244, 'servingSizeUnit': 'g',
        'foodNutrients': [{'nutrientNumber': '208', 'value': 61, 'unitName': 'KCAL'}, {'nutrientNumber': '203', 'value': 3.2},
                          {'nutrientNumber': '205', 'value': 4.8}, {'nutrientNumber': '204', 'value': 3.3}]}


class Fake:
    def __init__(self, mode):
        self.mode, self.calls, self.urls, self.headers = mode, 0, [], []

    def __call__(self, url, params=None, headers=None, **kwargs):
        self.calls += 1
        self.urls.append(str(httpx.URL(url, params=params)))
        self.headers.append(dict(headers or {}))
        request = httpx.Request('GET', url)
        mode = self.mode if isinstance(self.mode, str) else self.mode[min(self.calls, len(self.mode)) - 1]
        if mode == 'ok':
            return httpx.Response(200, json={'foods': [FOOD]}, request=request)
        if mode == 'offline':
            raise httpx.ConnectError('offline', request=request)
        if mode == 'timeout':
            raise httpx.ReadTimeout('timeout', request=request)
        if mode == '429':
            return httpx.Response(429, json={'error': 'rate'}, request=request)
        if mode == '500':
            return httpx.Response(500, text='boom', request=request)
        if mode == 'garbage':
            return httpx.Response(200, text='<html>not json</html>', request=request)
        raise AssertionError(mode)


def run(folder, name, mode, key, queries):
    os.environ['FDC_API_KEY'] = key
    fake = Fake(mode)
    from fastapi.testclient import TestClient
    from app.main import create_app
    from evaluation.v1.common import NoModel
    logs = io.StringIO()
    handler = logging.StreamHandler(logs)
    logging.getLogger().addHandler(handler)
    out = []
    try:
        with contextlib.redirect_stdout(logs), contextlib.redirect_stderr(logs):
            c = TestClient(create_app(db_path=Path(folder) / f'{name}.db', model=NoModel(), nutrition_http=fake, demo_db=''))
            for q in queries:
                before = fake.calls
                r = c.post('/api/nutrition/lookup', json={'query': q})
                body = r.json()
                out.append({'query': q, 'status': r.status_code, 'matches': len(body.get('matches', [])),
                            'first': (body.get('matches') or [{}])[0].get('description'), 'http_calls': fake.calls - before,
                            'configured': body.get('configured')})
            preview = c.post('/api/user-recipes/preview', json={'servings': 1, 'lines': [{'name': 'dragonfruit smoothie', 'quantity': 200, 'unit': 'g'}]})
            out.append({'query': 'dish preview: dragonfruit smoothie', 'status': preview.status_code,
                        'line_source': preview.json()['lines'][0]['source'], 'reason': preview.json()['lines'][0].get('reason')})
            bodies = json.dumps([c.post('/api/nutrition/lookup', json={'query': 'milk'}).json()])
    finally:
        logging.getLogger().removeHandler(handler)
    text = logs.getvalue()
    return {'scenario': name, 'mode': mode, 'key_set': bool(key), 'requests': out, 'total_http_calls': fake.calls,
            'key_in_url': any(FAKE_KEY in u for u in fake.urls),
            'key_in_header_only': all(h.get('X-Api-Key') == FAKE_KEY for h in fake.headers) if key else None,
            'key_in_response_or_logs': FAKE_KEY in bodies or FAKE_KEY in text}


def main():
    report = start('v1 nutrition lookup cache and fallbacks', 'mocked', '§11.2', model='fake USDA (no network)')
    saved = os.environ.get('FDC_API_KEY')
    rows = []
    with TemporaryDirectory() as folder:
        try:
            rows.append(run(folder, 'cache', 'ok', FAKE_KEY, ['Milk', 'milk ', 'MILK']))
            rows.append(run(folder, 'no_key', 'ok', '', ['milk', 'apple']))
            rows.append(run(folder, 'offline', 'offline', FAKE_KEY, ['milk', 'apple']))
            rows.append(run(folder, 'timeout', 'timeout', FAKE_KEY, ['milk']))
            rows.append(run(folder, 'rate_limited', '429', FAKE_KEY, ['milk', 'apple', 'rice']))
            rows.append(run(folder, 'server_error', '500', FAKE_KEY, ['milk']))
            rows.append(run(folder, 'not_json', 'garbage', FAKE_KEY, ['milk']))
            # Cached first, then the network goes away: the cached answer still comes back.
            rows.append(run(folder, 'cache_then_offline', ['ok', 'offline'], FAKE_KEY, ['milk', 'milk', 'apple']))
        finally:
            if saved is None:
                os.environ.pop('FDC_API_KEY', None)
            else:
                os.environ['FDC_API_KEY'] = saved
    checks = {
        'repeat_query_hits_cache': rows[0]['requests'][1]['http_calls'] == 0 and rows[0]['requests'][2]['http_calls'] == 0
                                   and rows[0]['requests'][1]['first'] == rows[0]['requests'][0]['first'],
        'no_key_empty_no_call': all(r['matches'] == 0 for r in rows[1]['requests'][:2]) and rows[1]['total_http_calls'] == 0,
        'failures_return_empty_200': all(q['status'] == 200 and q.get('matches', 0) == 0 for r in rows[2:7] for q in r['requests'][:-1]),
        'rate_limit_pauses_no_retry': rows[4]['requests'][0]['http_calls'] == 1 and rows[4]['requests'][1]['http_calls'] == 0,
        'cached_answer_survives_offline': rows[7]['requests'][1]['matches'] == 1 and rows[7]['requests'][1]['http_calls'] == 0,
        'dish_preview_never_crashes': all(r['requests'][-1]['status'] == 200 for r in rows),
        'key_never_in_url': not any(r['key_in_url'] for r in rows),
        'key_never_in_response_or_logs': not any(r['key_in_response_or_logs'] for r in rows),
    }
    report.update(method=__doc__.strip(), scenarios=rows, checks=checks,
                  summary={'checks': len(checks), 'passed': sum(checks.values())})
    for r in rows:
        print(r['scenario'], r['total_http_calls'], [(q['query'], q['status'], q.get('matches'), q.get('http_calls')) for q in r['requests']])
    print(json.dumps(checks))
    print(finish(report, OUT))


if __name__ == '__main__':
    main()
