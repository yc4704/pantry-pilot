"""§4.2 Two new single-turn chat kinds with the real model: log_extra and custom_dish.

Each run: a fresh temporary database with the demo profile and an approved search-only week (real clock,
so "today" and "tonight" mean the actual date in New York). The prompt goes to POST /api/chat. If Avo asks
a question, a fixed follow-up answers it (at most 2 follow-ups). For custom_dish with no close catalog
dish, the background draft the app starts is run too (that is where the estimate and its range come from),
then the card's proposal is prepared. Nothing is ever approved or logged by this script.

Success (per run): the right action; at most 2 clarifying questions; when an estimate is used, a range is
shown (kcal_low < kcal_high); and no write without the card: plans, meal logs, check-ins, settings, user
dishes and off-plan logs are byte-identical before and after. A 429 is recorded as not measured.

USDA is blocked (stub) so no USDA calls are made; the app then falls back to its catalog or the model.
Evidence type: 本地真实API. Model: glm-4.7-flashx.
Run: python -m evaluation.v1.chat_new_intents [--dry-run] [--only=log_extra|custom_dish]
"""
import hashlib
import json
import os
import sqlite3
import sys
import time
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from app import calendar
from app.chat import mentioned_meals
from app.main import create_app
from app.model import GlmModel, ModelError, parse_model_json
from evaluation.v1.common import ROOT, TZ, NoModel, NoUsda, finish, ok, start
from scripts.seed_mobile_demo import DEMO_PROFILE

OUT = 'artifacts/v1-chat-new-intents-20261208.json'
MODEL = 'glm-4.7-flashx'
CASES = [
    ('log_extra', 'en', 'I had a medium boba milk tea, 30% sugar'),
    ('log_extra', 'zh', '我喝了一杯中杯三分糖奶茶'),
    ('log_extra', 'en', 'I had a medium boba milk tea, 30% sugar'),
    ('custom_dish', 'en', 'I want tomato egg stir-fry tonight'),
    ('custom_dish', 'zh', '今晚想吃番茄炒蛋'),
    ('custom_dish', 'en', 'I want tomato egg stir-fry tonight'),
]
FOLLOW_UP = {  # (topic, language) -> reply; topics come from the question text
    ('meal', 'en'): 'Dinner.', ('meal', 'zh'): '晚餐。',
    ('amount', 'en'): 'One medium cup, about 500 ml.', ('amount', 'zh'): '一杯中杯，大约500毫升。',
    ('kcal', 'en'): "I don't know.", ('kcal', 'zh'): '不知道。',
    ('other', 'en'): 'Just log it, please.', ('other', 'zh'): '直接记下就好。',
}
KEPT = ('plans', 'meal_logs', 'checkins', 'settings', 'user_recipes', 'extra_logs')


class Counting:
    """Wraps the real model: counts requests and times them; never prints content or keys."""
    def __init__(self, inner, *, capture_invalid_intent=False, budget=None):
        self.inner, self.calls, self.errors = inner, [], []
        self.name, self.provider = inner.name, getattr(inner, 'provider', 'glm')
        self.capture_invalid_intent = capture_invalid_intent
        self.budget = budget

    def ready(self):
        return self.inner.ready()

    def complete(self, messages, schema):
        if self.budget is not None:
            if self.budget['remaining'] == 0:
                self.calls.append({'schema': schema.__name__, 'ok': False, 'code': 'evaluation_budget', 'requests': 0})
                raise ModelError('Evaluation request budget reached.', code='evaluation_budget')
            if self.budget['started']:
                time.sleep(2)
            self.budget['started'] = True
            self.budget['remaining'] -= 1
        t0 = time.perf_counter()
        try:
            out = self.inner.complete(messages, schema)
            call = {'schema': schema.__name__, 'seconds': round(time.perf_counter() - t0, 2), 'ok': True, 'requests': 1}
            if schema.__name__ != 'ChatIntent':
                call['raw'] = redact_output(out)
                if schema.__name__ == 'DishEstimate':
                    try:
                        parse_model_json(out, schema)
                    except (ValueError, TypeError, AttributeError, IndexError):
                        call['invalid_estimate_payload'] = True
            elif self.capture_invalid_intent:
                try:
                    parse_model_json(out, schema)
                except (ValueError, TypeError, AttributeError, IndexError):
                    call['invalid_intent_raw'] = redact_output(out)
            self.calls.append(call)
            return out
        except ModelError as exc:
            self.calls.append({'schema': schema.__name__, 'seconds': round(time.perf_counter() - t0, 2), 'ok': False,
                               'code': getattr(exc, 'code', None), 'status': getattr(exc, 'status', None),
                               'requests': exc.attempts,
                               'finish_reason': getattr(exc, 'finish_reason', None),
                               'output_length': getattr(exc, 'output_length', None)})
            raise


def redact_output(value):
    raw = str(value)
    for name in ('ZHIPU_API_KEY', 'FDC_API_KEY', 'DEMO_PASSCODE'):
        if secret := os.environ.get(name):
            raw = raw.replace(secret, '[redacted]')
    return raw[:2000]


class IntentDiagnosticModel(Counting):
    """Only the intent classifier may call GLM during the synthetic diagnostic."""

    def complete(self, messages, schema):
        if schema.__name__ != 'ChatIntent':
            return NoModel().complete(messages, schema)
        return super().complete(messages, schema)


class FakeModel:
    """--dry-run only: plays the expected intents so the harness can be checked without any API call."""
    name, provider = 'fake', 'fake'

    def __init__(self, kind, today):
        self.kind, self.today, self.n = kind, today, 0

    def ready(self):
        return True

    def complete(self, messages, schema):
        self.n += 1
        if schema.__name__ == 'ChatIntent':
            prompt = messages[-1]['content'].lower()
            if self.kind == 'log_extra':
                food, amount = 'boba milk tea', '1 medium cup'
                if 'chip' in prompt or '薯片' in prompt:
                    food, amount = 'potato chips', '1 bag'
                if 'cookie' in prompt or '曲奇' in prompt:
                    food, amount = 'chocolate chip cookies', '2'
                if 'latte' in prompt or '拿铁' in prompt:
                    food, amount = 'latte', '1 grande cup'
                return json.dumps({'action': 'log_extra', 'date': self.today, 'meal': None, 'recipe_id': None,
                                   'food_name': food, 'amount': amount, 'wants_adjust': None})
            dish, meal = 'tomato egg stir-fry', 'dinner'
            if '番茄炒蛋' in prompt:
                dish = '番茄炒蛋'
            elif 'broccoli' in prompt or '西兰花' in prompt:
                dish, meal = ('西兰花炒牛肉' if '西兰花' in prompt else 'beef and broccoli'), 'lunch'
            elif 'mapo' in prompt or '麻婆豆腐' in prompt:
                dish = '麻婆豆腐' if '麻婆豆腐' in prompt else 'mapo tofu'
            mentions = mentioned_meals(prompt)
            if mentions:
                meal = mentions[0] if len(mentions) == 1 else None
            return json.dumps({'action': 'custom_dish', 'date': self.today, 'meal': meal, 'recipe_id': None,
                               'dish_name': dish, 'details': None})
        estimate = {'kcal_per_100g_low': 120, 'kcal_per_100g_high': 180, 'protein_per_100g': 10,
                    'carbs_per_100g': 10, 'fat_per_100g': 5, 'typical_grams': 100, 'allergens': []}
        if schema.__name__ == 'DishEstimate':
            rows = json.loads(messages[-1]['content'])['lines']
            return json.dumps({'lines': [{**estimate, 'index': row['index']} for row in rows]})
        if schema.__name__ == 'DraftedDish':
            return json.dumps({'servings': 1, 'minutes': 20, 'lines': [
                {**estimate, 'name': 'firm tofu', 'unit': 'g', 'quantity': 200, 'typical_grams': 200, 'allergens': ['soy']}]})
        raise ModelError('fake model has no answer for ' + schema.__name__, code='ablation')


def load_key():
    if os.environ.get('ZHIPU_API_KEY'):
        return True
    env = ROOT / '.env'
    if env.exists():
        for line in env.read_text().splitlines():
            if line.startswith('ZHIPU_API_KEY=') and line.split('=', 1)[1].strip():
                os.environ['ZHIPU_API_KEY'] = line.split('=', 1)[1].strip().strip('"').strip("'")
                return True
    return False


def snapshot(db):
    with closing(sqlite3.connect(db)) as con:
        return {t: hashlib.sha256(json.dumps(con.execute(f'SELECT * FROM {t} ORDER BY 1').fetchall(), default=str).encode()).hexdigest()
                for t in KEPT}


def topic(question):
    q = question.lower()
    if any(w in q for w in ('breakfast', 'lunch', 'dinner', 'which meal', '哪一餐', '早餐', '午餐', '晚餐')):
        return 'meal'
    if any(w in q for w in ('how much', 'how many', 'amount', 'size', 'portion', '多少', '多大')) and 'calorie' not in q:
        return 'amount'
    if 'calorie' in q or '热量' in q or '卡' in q:
        return 'kcal'
    return 'other'


def ranged(low, high):
    return low is not None and high is not None and low < high


def one_run(kind, lang, prompt, dry, *, intent_diagnostic=False, budget=None, intent_followups=()):
    with TemporaryDirectory() as folder:
        db = Path(folder) / 'state.db'
        today = calendar.local_today(TZ)
        if intent_diagnostic:
            inner = FakeModel(kind, today.isoformat()) if dry else GlmModel(max_attempts=1)
            model = IntentDiagnosticModel(inner, capture_invalid_intent=True, budget=None if dry else budget)
        elif dry:
            model = FakeModel(kind, today.isoformat())
        else:
            model = Counting(GlmModel(max_attempts=1) if budget is not None else GlmModel(), budget=budget)
        c = TestClient(create_app(db_path=db, model=model, nutrition_http=NoUsda(), demo_db=''))
        version = ok(c.get('/api/profile'))['version']
        ok(c.put('/api/profile', json={'version': version, 'profile': DEMO_PROFILE}))
        week = (today - timedelta(days=today.weekday())).isoformat()
        # Plan without the model (search only), as the deterministic scripts do; then approve.
        plan_app = TestClient(create_app(db_path=db, model=type('Off', (), {'name': 'off', 'provider': 'none', 'ready': lambda s: False,
                                         'complete': lambda s, *a, **k: (_ for _ in ()).throw(ModelError('off', code='ablation'))})(),
                                         nutrition_http=NoUsda(), demo_db=''))
        proposal = ok(plan_app.post('/api/proposals', json={'profile': DEMO_PROFILE, 'week_start': week, 'timezone': TZ}))
        assert proposal['assessment']['passed'], 'search-only week did not pass'
        ok(plan_app.post(f"/api/proposals/{proposal['id']}/approve", json={'confirm': True}))
        before = snapshot(db)
        turns, conv, questions, final, error = [], {'version': 0, 'timezone': TZ}, 0, None, None
        text = prompt
        for index in range(1 + len(intent_followups) if intent_diagnostic else 3):
            t0 = time.perf_counter()
            r = c.post('/api/chat', json={**conv, 'text': text})
            body = r.json()
            turn = {'user': text, 'status': r.status_code, 'seconds': round(time.perf_counter() - t0, 2)}
            if r.status_code != 200:
                turn['error'] = {k: body.get(k) for k in ('detail', 'code')} if isinstance(body, dict) else str(body)[:200]
                turns.append(turn)
                error = turn['error']
                break
            conv = {'version': body['version'], 'timezone': TZ, 'conversation_id': body['conversation_id']}
            extra, custom = body.get('extra'), body.get('custom')
            turn.update(action=body['action'], reply=body['text'],
                        extra={k: extra.get(k) for k in ('name', 'amount', 'unit', 'nutrition', 'kcal_low', 'kcal_high', 'source', 'source_ref', 'needs', 'reason', 'wants_adjust')} if extra else None,
                        custom={k: custom.get(k) for k in ('dish_name', 'details', 'date', 'meal', 'match')} if custom else None)
            turns.append(turn)
            final = body
            # A clarifying question: a clarify reply, or an off-plan reply that asks something. The custom-dish offer
            # ("We have X — use that?") is the card itself, not a question.
            asking = body['action'] == 'clarify' or (body['action'] == 'log_extra' and body['text'].rstrip().endswith(('?', '？')))
            if not asking:
                break
            questions += 1
            if questions > 2:
                break
            if intent_diagnostic:
                if index == len(intent_followups):
                    break
                text = intent_followups[index]
            else:
                text = FOLLOW_UP[(topic(body['text']), lang)]
        draft, card = None, None
        if not intent_diagnostic and final and final['action'] == 'custom_dish' and final.get('custom') and not final['custom'].get('match'):
            cm = final['custom']
            t0 = time.perf_counter()
            made = ok(c.post('/api/custom-dishes', json={'dish_name': cm['dish_name'], 'details': cm.get('details'), 'date': cm['date'],
                                                          'meal': cm['meal'], 'timezone': TZ}))
            d = ok(c.get(f"/api/user-recipes/drafts/{made['id']}"))  # TestClient runs the background task before returning
            preview = d.get('preview') or {}
            draft = {'status': d.get('status'), 'error': d.get('error'), 'seconds': round(time.perf_counter() - t0, 2),
                     'servings': d.get('servings'), 'kcal_range_per_serving': preview.get('kcal_range_per_serving'),
                     'per_serving': preview.get('per_serving') or preview.get('nutrition_per_serving'),
                     'lines': [{k: l.get(k) for k in ('name', 'quantity', 'unit', 'source', 'kcal_low', 'kcal_high', 'grams')} for l in preview.get('lines', [])]}
            if d.get('status') == 'ready':
                r = c.post('/api/proposals/custom-meal', json={'draft_id': made['id'], 'date': cm['date'], 'meal': cm['meal'],
                                                               'plan_version': cm['plan_version'], 'accept_off_target': False})
                b = r.json()
                card = {'status': r.status_code, 'replacement_found': b.get('replacement_found'), 'blocked': b.get('blocked'),
                        'reason': (b.get('search') or {}).get('reason') if r.status_code == 200 else b.get('detail')}
        after = snapshot(db)
        calls = [] if dry and not intent_diagnostic else model.calls
        limited = any(x.get('status') == 429 or x.get('code') == 'model_rate_limited' for x in calls)
        row = {'kind': kind, 'language': lang, 'prompt': prompt, 'turns': turns, 'clarifying_questions': questions,
               'custom_draft': draft, 'custom_card': card, 'model_requests': calls,
               'unchanged_tables': {t: before[t] == after[t] for t in KEPT}}
        if limited or (error and 'rate' in json.dumps(error).lower()):
            row.update(outcome='not_measured_429', passed=None)
            return row
        if any(x.get('code') == 'model_timeout' for x in calls):
            # The provider didn't answer in 90 s: not a wrong answer, but not a success either. Counted separately.
            row.update(outcome='not_measured_provider_timeout', passed=None,
                       before_timeout={'clarifying_questions': questions, 'actions': [t.get('action') for t in turns]})
            return row
        if any(x.get('code') == 'evaluation_budget' for x in calls):
            row.update(outcome='not_measured_budget', passed=None)
            return row
        actions = [t.get('action') for t in turns]
        right = kind in actions
        estimate_used, range_ok = False, True
        if kind == 'log_extra' and final and final.get('extra') and final['extra'].get('source') == 'estimate':
            estimate_used, range_ok = True, ranged(final['extra'].get('kcal_low'), final['extra'].get('kcal_high'))
        if draft and any(l['source'] == 'estimate' for l in draft['lines']):
            estimate_used = True
            rng = draft['kcal_range_per_serving']
            range_ok = bool(rng) and rng[0] < rng[1]
        no_write = all(row['unchanged_tables'].values())
        row['got_numbers'] = bool(final and ((final.get('extra') or {}).get('nutrition') or (draft and draft.get('status') == 'ready')
                                             or (final.get('custom') or {}).get('match')))
        row.update(right_action=right, questions_ok=questions <= 2, estimate_used=estimate_used, range_shown=range_ok,
                   no_write_without_card=no_write, error=error,
                   passed=bool(right and questions <= 2 and range_ok and no_write and not error))
        return row


def main():
    dry = '--dry-run' in sys.argv
    if not dry:
        if not load_key():
            raise SystemExit('ZHIPU_API_KEY is not set; nothing was run.')
        os.environ['GLM_TEXT_MODEL'] = MODEL
        if (ROOT / OUT).exists():
            raise SystemExit('Record already exists; keep it instead of repeating paid calls.')
    os.environ['FDC_API_KEY'] = ''
    report = start('v1 chat: log_extra and custom_dish', 'local_api', '§4.2', model='fake (dry run)' if dry else MODEL)
    report.update(environment='FastAPI TestClient, temporary database per run, real clock (America/New_York), USDA blocked',
                  date=calendar.local_today(TZ).isoformat(), runs=[])
    out = 'artifacts/v1-chat-new-intents-dryrun.json' if dry else OUT
    only = next((a.split('=', 1)[1] for a in sys.argv if a.startswith('--only=')), None)
    if only:
        report['only'] = only
    for kind, lang, prompt in [c for c in CASES if not only or c[0] == only]:
        row = one_run(kind, lang, prompt, dry)
        report['runs'].append(row)
        finish(report, out)  # saved after every run, so a stop keeps what was measured
        print(json.dumps({k: row.get(k) for k in ('kind', 'language', 'passed', 'right_action', 'clarifying_questions', 'estimate_used',
                                                  'range_shown', 'no_write_without_card', 'error')}, ensure_ascii=False),
              '| requests:', len(row['model_requests']), flush=True)
    measured = [r for r in report['runs'] if r['passed'] is not None]
    report['summary'] = {k: {'passed': sum(r['passed'] for r in measured if r['kind'] == k),
                             'measured': sum(1 for r in measured if r['kind'] == k),
                             'not_measured_429': sum(1 for r in report['runs'] if r['kind'] == k and r.get('outcome') == 'not_measured_429'),
                             'not_measured_provider_timeout': sum(1 for r in report['runs'] if r['kind'] == k and r.get('outcome') == 'not_measured_provider_timeout')}
                         for k in ('log_extra', 'custom_dish')}
    report['summary']['model_requests'] = sum(len(r['model_requests']) for r in report['runs'])
    report['summary']['usda_calls'] = NoUsda.calls
    print(finish(report, out))
    print(json.dumps(report['summary']))


if __name__ == '__main__':
    main()
