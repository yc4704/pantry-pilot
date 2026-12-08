"""Nutrition lookup from USDA FoodData Central (v1 stage 4).

- Source: the FDC search API. Data are public domain (CC0); USDA asks apps to name FoodData Central.
- The key comes from FDC_API_KEY (environment first, then .env) and is sent in the X-Api-Key header,
  never in a URL. Measured on 2026-12-07: 3,600 requests/hour for this key (FDC docs say 1,000);
  going over blocks the key for an hour, so a 429 pauses lookups instead of retrying.
- Results are cached in SQLite for 30 days, so repeat lookups work offline.
- No key, a network error or a bad response returns [] and the caller falls back to an estimate.
"""
import json
import os
import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from threading import Lock

import httpx

from .diagnostics import event

ENDPOINT = 'https://api.nal.usda.gov/fdc/v1/foods/search'
ENV_FILE = Path(__file__).resolve().parents[1] / '.env'
CACHE_SECONDS = 30 * 24 * 3600
CACHE_FORMAT = 'v2:'  # bump when the stored match shape changes, so old rows are refetched
LIMIT = 5
TIMEOUT = 8
FAILURE_PAUSE = 60          # after a network or server error
RATE_LIMIT_PAUSE = 3600     # FDC blocks an over-limit key for an hour
# Generic foods first: they are reviewed reference data; branded items are what a label says.
TYPE_RANK = {'Foundation': 0, 'SR Legacy': 1, 'Survey (FNDDS)': 2, 'Branded': 3}
NUTRIENTS = {'kcal': ('208', '957', '958'), 'protein_g': ('203',), 'carbs_g': ('205',), 'fat_g': ('204',)}
UNIT_GRAMS = {'g': 1, 'grm': 1, 'ml': 1, 'mlt': 1, 'oz': 28.3495}  # ml counted as g (water density); noted on matches


def api_key():
    key = os.environ.get('FDC_API_KEY')
    if key is not None:
        return key.strip()
    try:
        for line in ENV_FILE.read_text(encoding='utf-8-sig').splitlines():
            name, _, value = line.partition('=')
            if name.strip() == 'FDC_API_KEY':
                return value.strip().strip('"\'')
    except OSError:
        pass
    return ''


def normalize(query):
    return re.sub(r'\s+', ' ', str(query).strip().lower())[:120]


def _number(food, numbers):
    for item in food.get('foodNutrients', []):
        number = str(item.get('nutrientNumber', ''))
        if number in numbers and item.get('value') is not None:
            if number in NUTRIENTS['kcal'] and str(item.get('unitName', '')).upper() not in ('KCAL', ''):
                continue
            return float(item['value'])
    return None


def _scaled(values, factor):
    return {k: round(v * factor, 1) for k, v in values.items()}


def parse(food):
    """One FDC search hit -> a match, or None when it has no calorie value."""
    per_100 = {name: _number(food, numbers) for name, numbers in NUTRIENTS.items()}
    if per_100['kcal'] is None:
        return None
    per_100 = {k: round(v or 0.0, 1) for k, v in per_100.items()}
    size, unit = food.get('servingSize'), str(food.get('servingSizeUnit') or '').lower()
    serving = None
    if size and unit in UNIT_GRAMS:
        grams = float(size) * UNIT_GRAMS[unit]
        serving = {'size': round(float(size), 1), 'unit': 'ml' if unit in ('ml', 'mlt') else 'g' if unit in ('g', 'grm') else 'oz',
                   'grams': round(grams, 1), 'nutrition': _scaled(per_100, grams / 100)}
    liquid = unit in ('ml', 'mlt')
    return {
        'fdc_id': food.get('fdcId'),
        'description': str(food.get('description', '')).strip()[:200],
        'brand': (food.get('brandOwner') or food.get('brandName') or None),
        'data_type': food.get('dataType'),
        'per_100g': per_100,
        'serving': serving,
        'basis': '100 ml (counted as 100 g)' if liquid else '100 g',
        'source': 'usda',
        # Household measures with gram weights ("1 cup" = 30 g); survey foods have them, others often don't.
        'measures': [{'label': str(m.get('disseminationText')).strip()[:60], 'grams': round(float(m['gramWeight']), 1)}
                     for m in food.get('foodMeasures') or []
                     if isinstance(m, dict) and m.get('disseminationText') and isinstance(m.get('gramWeight'), (int, float))
                     and m['gramWeight'] > 0 and 'not specified' not in str(m['disseminationText']).lower()][:8],
    }


def _words(text):
    return {w[:-1] if len(w) > 3 and w.endswith('s') else w for w in re.findall(r'[a-z0-9]+', str(text).lower())}


def rank(foods, query=''):
    """Foods naming every query word come first; within that, generic before branded, then FDC's order."""
    seen, out = set(), []
    wanted = _words(query)
    hits = [(not wanted <= _words(f.get('description', '')), TYPE_RANK.get(f.get('dataType'), 4), i, f) for i, f in enumerate(foods)]
    if any(not h[0] for h in hits):
        hits = [h for h in hits if not h[0]]  # some foods name every word: drop the loose ones
    for *_, food in sorted(hits, key=lambda x: x[:3]):
        match = parse(food)
        if not match:
            continue
        key = (match['description'].lower(), match['brand'])
        if key in seen:
            continue
        seen.add(key)
        out.append(match)
        if len(out) == LIMIT:
            break
    return out


def for_amount(match, amount, unit):
    """Nutrition for a typed amount in g, ml or oz; None for other units (the caller asks or estimates)."""
    grams = UNIT_GRAMS.get(str(unit).lower())
    if grams is None or not amount or amount <= 0:
        return None
    return _scaled(match['per_100g'], amount * grams / 100)


class NutritionLookup:
    def __init__(self, db_path, http_get=None, clock=time.time):
        self.db_path = str(db_path)
        self._get = http_get or httpx.get
        self._clock = clock
        self._paused_until = 0
        self._lock = Lock()
        with closing(sqlite3.connect(self.db_path, timeout=10)) as db:
            db.execute('CREATE TABLE IF NOT EXISTS nutrition_cache (query TEXT PRIMARY KEY, payload TEXT NOT NULL, fetched_at REAL NOT NULL)')
            db.commit()

    @property
    def configured(self):
        return bool(api_key())

    def _cached(self, query):
        with closing(sqlite3.connect(self.db_path, timeout=10)) as db:
            row = db.execute('SELECT payload, fetched_at FROM nutrition_cache WHERE query = ?', (CACHE_FORMAT + query,)).fetchone()
        if row and self._clock() - row[1] < CACHE_SECONDS:
            return json.loads(row[0])
        return None

    def _store(self, query, matches):
        with closing(sqlite3.connect(self.db_path, timeout=10)) as db:
            db.execute('INSERT OR REPLACE INTO nutrition_cache VALUES (?, ?, ?)', (CACHE_FORMAT + query, json.dumps(matches), self._clock()))
            db.commit()

    def _pause(self, seconds):
        with self._lock:
            self._paused_until = max(self._paused_until, self._clock() + seconds)

    def lookup(self, query, amount_hint=None):
        """Up to 5 matches, generic foods first. amount_hint={'amount': 355, 'unit': 'ml'} adds `for_amount`."""
        q = normalize(query)
        if not q:
            return []
        matches = self._cached(q)
        if matches is None:
            matches = self._fetch(q)
            if matches:
                self._store(q, matches)  # failures and empty results are not cached
        if amount_hint:
            matches = [{**m, 'for_amount': for_amount(m, amount_hint.get('amount'), amount_hint.get('unit'))} for m in matches]
        return matches

    def _fetch(self, q):
        key = api_key()
        if not key:
            return []
        with self._lock:
            if self._clock() < self._paused_until:
                return []
        try:
            response = self._get(ENDPOINT, params={'query': q, 'pageSize': 25}, headers={'X-Api-Key': key},
                                 timeout=TIMEOUT, follow_redirects=False)
            if response.status_code == 429:
                self._pause(RATE_LIMIT_PAUSE)
                event('nutrition_lookup_rate_limited')
                return []
            if response.status_code != 200:
                self._pause(FAILURE_PAUSE)
                event('nutrition_lookup_error', upstream_status=response.status_code)
                return []
            return rank(response.json().get('foods', []), q)
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
            # Never log the key, the query text or the raw provider body.
            self._pause(FAILURE_PAUSE)
            event('nutrition_lookup_error', upstream_status=None)
            return []
