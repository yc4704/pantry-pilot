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
        if schema.__name__ != 'ModelPlan':
            raise RuntimeError('The demo starter only plans weeks; use GLM for chat.')
        return json.dumps({'meals': self.meals})


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--db', default=os.getenv('STATE_DB', str(ROOT / 'state' / 'planner.db')))
    parser.add_argument('--timezone', default=os.getenv('APP_TIMEZONE', 'America/New_York'))
    parser.add_argument('--force', action='store_true', help='Seed even if this week already has a saved plan')
    args = parser.parse_args()
    Path(args.db).parent.mkdir(parents=True, exist_ok=True)

    catalog = load_catalog()
    client = TestClient(create_app(catalog=catalog, db_path=args.db, model=StarterModel(catalog)))
    today = client.get('/api/today', params={'timezone': args.timezone}).json()
    if today['plan_status'] == 'approved' and not args.force:
        print(f"Week of {today['week_start']} already has a saved plan (v{today['plan_version']}). Use --force to add another.")
        return

    current = client.get('/api/profile').json()
    profile = {**current['profile'], **DEMO_PROFILE}
    saved = client.put('/api/profile', json={'version': current['version'], 'profile': profile})
    saved.raise_for_status()

    proposal = client.post('/api/proposals', json={'profile': profile, 'week_start': today['week_start'],
                                                   'timezone': args.timezone}).json()
    if not proposal['assessment']['passed']:
        for v in proposal['assessment']['violations'][:5]:
            print(' -', v['message'])
        sys.exit('The starter menu could not pass the checks; nothing was approved.')
    approved = client.post(f"/api/proposals/{proposal['id']}/approve", json={'confirm': True})
    approved.raise_for_status()
    print(f"Saved plan v{approved.json()['version']} for the week of {today['week_start']} in {args.db}.")
    print('Open http://localhost:8000/mobile')


if __name__ == '__main__':
    main()
