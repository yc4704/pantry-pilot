"""Seed a confirmed plan for the current week so the mobile app can be tried without a GLM key.

It runs the normal API path (profile save -> /api/proposals -> approve) with a deterministic
"starter" model: the starter picks one menu, then the real portion and weekly repair tools
fix it and the real checks decide whether it passes. Nothing is invented by an LLM.

Usage (from the repo root):
    python scripts/seed_mobile_demo.py            # uses STATE_DB or state/planner.db
    python scripts/seed_mobile_demo.py --db /tmp/demo.db --force

The demo targets match the lifter-level targets the backend verified on 2026-12-04
(see docs/search-and-fitness-verification.md). They are example numbers, not nutrition advice.
"""
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from app.core import load_catalog  # noqa: E402
from app.main import create_app  # noqa: E402

DEMO_PROFILE = {
    'budget': 90,
    'kcal_min': 2000, 'kcal_max': 2600, 'protein_min': 100,
    'training_days': [1, 3, 5, 6],
    'training_targets': {'kcal_min': 2300, 'kcal_max': 2900, 'protein_min': 110},
    'rest_targets': {'kcal_min': 2000, 'kcal_max': 2600, 'protein_min': 100},
}


class StarterModel:
    """Returns one rotating starter menu, like the desktop page's 'starter' button."""
    name = 'starter-demo (no LLM)'
    provider = 'demo'

    def __init__(self, catalog):
        policy = catalog.get('meal_quality_policy', {}).get('recipes', {})
        meals = []
        for day in range(1, 8):
            for slot in ('breakfast', 'lunch', 'dinner'):
                options = [r for r in catalog['recipes']
                           if slot in r['meal_types'] and policy.get(r['id'], {}).get('standalone', True)]
                recipe = options[(day - 1 + (slot == 'dinner')) % len(options)]
                meals.append({'day': day, 'meal': slot, 'recipe_id': recipe['id'],
                              'servings': policy.get(recipe['id'], {}).get('preferred', 1)})
        self.meals = meals

    def ready(self):
        return True

    def complete(self, messages, schema):
        if schema.__name__ == 'PlanChoice':
            return json.dumps({'choice': 0})
        if schema.__name__ != 'ModelPlan':
            raise RuntimeError('The demo starter only plans weeks; use GLM for chat.')
        return json.dumps({'meals': self.meals})


def stock_demo_pantry(client, timezone):
    """Fill an empty pantry so Kitchen shows full, low and missing baskets, and logging breakfast shrinks some.

    Deterministic: today's breakfast ingredients are fully stocked; the rest rotate full / half / none.
    Spices (unit tsp) rotate have / don't have. Never touches a pantry that already has items.
    """
    pantry = client.get('/api/pantry').json()
    if pantry['items']:
        return 0
    groceries = client.get('/api/groceries', params={'timezone': timezone}).json()
    today = client.get('/api/today', params={'timezone': timezone}).json()
    breakfast = {m['recipe_id'] for m in today['meals'] if m['meal'] == 'breakfast'}
    catalog = client.get('/api/catalog').json()
    recipes = {r['id']: r for r in catalog['recipes']}
    breakfast_ids = {row['ingredient_id'] for key in breakfast for row in recipes[key]['ingredients']}
    items = []
    for index, row in enumerate(groceries['groceries']):
        if row['unit'] == 'tsp':
            amount = row['required'] if index % 2 == 0 else 0
        elif row['ingredient_id'] in breakfast_ids:
            amount = row['required']
        else:
            amount = (row['required'], row['required'] / 2, 0)[index % 3]
        if amount > 0:
            items.append({'ingredient_id': row['ingredient_id'], 'quantity': round(amount, 2), 'unit': row['unit']})
    client.put('/api/pantry', json={'version': pantry['version'], 'items': items}).raise_for_status()
    return len(items)


def plan_week(client, today, timezone):
    """Save the demo profile, plan this week with the starter menu, approve it, stock an empty kitchen."""
    current = client.get('/api/profile').json()
    # onboarded_at: the demo workspace never shows the first-run setup.
    profile = {**current['profile'], **DEMO_PROFILE, 'onboarded_at': current['profile'].get('onboarded_at') or 'demo'}
    client.put('/api/profile', json={'version': current['version'], 'profile': profile}).raise_for_status()
    proposal = client.post('/api/proposals', json={'profile': profile, 'week_start': today['week_start'],
                                                   'timezone': timezone}).json()
    if not proposal['assessment']['passed']:
        for v in proposal['assessment']['violations'][:5]:
            print(' -', v['message'])
        raise RuntimeError('The starter menu could not pass the checks; nothing was approved.')
    approved = client.post(f"/api/proposals/{proposal['id']}/approve", json={'confirm': True})
    approved.raise_for_status()
    return approved.json()['version'], stock_demo_pantry(client, timezone)


def demo_client(db, catalog=None):
    catalog = load_catalog() if catalog is None else catalog
    # demo_db='' : this inner app writes only to `db`, never to a second demo workspace.
    client = TestClient(create_app(catalog=catalog, db_path=db, model=StarterModel(catalog), demo_db=''))
    # Internal client uses the same access check as any caller; never bypass cloud auth.
    if os.getenv('DEMO_PASSCODE'):
        client.headers['Authorization'] = 'Bearer ' + os.environ['DEMO_PASSCODE']
    return client


def ensure_demo_week(db, timezone):
    """Demo mode: make sure this week has a saved plan. Returns True when it planned one."""
    Path(db).parent.mkdir(parents=True, exist_ok=True)
    client = demo_client(db)
    today = client.get('/api/today', params={'timezone': timezone}).raise_for_status().json()
    if today['plan_status'] == 'approved':
        return False
    plan_week(client, today, timezone)
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--db', default=os.getenv('STATE_DB', str(ROOT / 'state' / 'planner.db')))
    parser.add_argument('--timezone', default=os.getenv('APP_TIMEZONE', 'America/New_York'))
    parser.add_argument('--force', action='store_true', help='Seed even if this week already has a saved plan')
    args = parser.parse_args(argv)
    Path(args.db).parent.mkdir(parents=True, exist_ok=True)

    client = demo_client(args.db)
    today = client.get('/api/today', params={'timezone': args.timezone}).raise_for_status().json()
    if today['plan_status'] == 'approved' and not args.force:
        print(f"Week of {today['week_start']} already has a saved plan (v{today['plan_version']}). Use --force to add another.")
        return

    current = client.get('/api/profile').json()
    if not args.force and (current['source'] != 'default' or today['plan_status'] != 'none'
                           or client.get('/api/plans/latest').json() is not None):
        print('Existing workspace found; demo initialization skipped. Use --force only for an intentional reset.')
        return
    try:
        version, stocked = plan_week(client, today, args.timezone)
    except RuntimeError as error:
        sys.exit(str(error))
    print(f"Saved plan v{version} for the week of {today['week_start']} in {args.db}.")
    if stocked:
        print(f'Stocked a demo kitchen with {stocked} items (only because the pantry was empty).')
    print('Open http://localhost:8000/mobile')


if __name__ == '__main__':
    main()
