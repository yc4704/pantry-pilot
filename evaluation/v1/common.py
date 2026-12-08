"""Shared helpers for the v1 evaluation scripts (docs/eval-v1-handoff.md).

Deterministic scripts only: no model and no network. Every app runs on a temporary database, never on
state/planner.db or state/demo.db, and the clock is fixed so results repeat.
"""
import hashlib
import json
import subprocess
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import httpx

from app import calendar
from app.core import load_catalog
from app.model import ModelError

ROOT = Path(__file__).resolve().parents[2]
TZ = 'America/New_York'
# Wednesday 2026-12-09, 07:00 in New York: Mon/Tue are past days, Wed–Sun are editable.
NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
WEEK = '2026-12-07'
TODAY = '2026-12-09'
EVIDENCE = {'deterministic': '确定性算法', 'mocked': '模拟供应商', 'local_api': '本地真实API',
            'browser': '线上浏览器', 'human': '人工评价'}


class NoModel:
    """The model is off: planning uses the verified search fallback; previews never call a model."""
    name, provider = 'none (deterministic)', 'none'

    def ready(self):
        return False

    def complete(self, *args, **kwargs):
        raise ModelError('Model disabled for deterministic evaluation', code='ablation')


class NoUsda:
    """USDA is off: catalog lines don't need it, and any other lookup returns nothing."""
    calls = 0

    def __call__(self, url, params=None, headers=None, **kwargs):
        NoUsda.calls += 1
        return httpx.Response(200, json={'foods': []}, request=httpx.Request('GET', url))


def catalog_sha(catalog=None):
    catalog = catalog or load_catalog()
    return hashlib.sha256(json.dumps(catalog, sort_keys=True).encode()).hexdigest()


def commit():
    head = subprocess.check_output(['git', 'rev-parse', '--short', 'HEAD'], cwd=ROOT, text=True).strip()
    dirty = subprocess.run(['git', 'diff', '--quiet', 'HEAD', '--', 'app', 'static', 'data'], cwd=ROOT).returncode != 0
    return head + ('+dirty' if dirty else '')


def start(name, evidence, section, model='none (deterministic)'):
    return {'study': name, 'section': section, 'evidence_type': EVIDENCE[evidence], 'model': model,
            'code_commit': commit(), 'catalog_sha256': catalog_sha(),
            'started_utc': datetime.now(timezone.utc).isoformat(), 'fixed_clock_utc': NOW.isoformat(), 'timezone': TZ}


def finish(report, path):
    report['finished_utc'] = datetime.now(timezone.utc).isoformat()
    out = ROOT / path
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return out


@contextmanager
def fixed_clock(now=NOW):
    original = calendar.utc_now
    calendar.utc_now = lambda: now
    try:
        yield
    finally:
        calendar.utc_now = original


def client(db_path, catalog=None):
    from fastapi.testclient import TestClient
    from app.main import create_app
    app = create_app(catalog=catalog, db_path=db_path, model=NoModel(), nutrition_http=NoUsda(), demo_db='')
    return TestClient(app)


def ok(response, *codes):
    codes = codes or (200,)
    if response.status_code not in codes:
        raise AssertionError(f'{response.request.method} {response.request.url.path}: {response.status_code} {response.text[:400]}')
    return response.json() if response.content else None


def save_profile(c, profile):
    version = ok(c.get('/api/profile'))['version']
    return ok(c.put('/api/profile', json={'version': version, 'profile': profile}))


def plan_and_approve(c, profile, week=WEEK):
    """Search-only weekly plan (model off), then approve. Returns (proposal, approved or None)."""
    proposal = ok(c.post('/api/proposals', json={'profile': profile, 'week_start': week, 'timezone': TZ}))
    if not proposal['assessment']['passed']:
        return proposal, None
    approved = ok(c.post(f"/api/proposals/{proposal['id']}/approve", json={'confirm': True}))
    return proposal, approved


def dish_from_catalog(c, name, meal_types, lines, servings=1, prioritized=True, minutes=10):
    """Preview catalog lines, then save. lines: [(ingredient_id, quantity, unit)]. Returns (status, body, preview)."""
    body = {'servings': servings, 'lines': [{'name': i, 'ingredient_id': i, 'quantity': q, 'unit': u} for i, q, u in lines]}
    preview = ok(c.post('/api/user-recipes/preview', json=body))
    keep = ('name', 'quantity', 'unit', 'ingredient_id', 'grams', 'grams_basis', 'source', 'ref', 'per_100g', 'nutrition',
            'kcal_low', 'kcal_high', 'estimate_100g', 'allergens')
    save = {'name': name, 'servings': servings, 'meal_types': meal_types, 'minutes': minutes, 'prioritized': prioritized,
            'lines': [{k: l.get(k) for k in keep if l.get(k) is not None or k in ('source',)} for l in preview['lines']],
            'confirmed_allergens': []}
    r = c.post('/api/user-recipes', json=save)
    return r.status_code, r.json(), preview
