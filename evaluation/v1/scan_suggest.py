"""§10.1 Scan suggestions: top-3 hit rate on 20 fixed names that don't match a catalog ingredient exactly.

The accepted answers below were written from the catalog ingredient list BEFORE the first run and are
not changed after it. Names 1–5 are the handoff's examples; they were seen while the suggester was built
(its phrase table names "green onion", "bell pepper", "dairy drink"), so they are reported separately
from names 6–20, which were not. Two extra names with no catalog food are shown for information only.
Each name is sent 3 times through POST /api/pantry/suggest; output must be identical every time.

Run: python -m evaluation.v1.scan_suggest
"""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from evaluation.v1.common import ROOT, client, finish, ok, start

OUT = 'artifacts/v1-scan-suggest-20261208.json'
TOMATO = {'tomato_medium_count', 'tomato_small_count', 'tomato_large', 'tomato_raw_g', 'tomato_diced'}
CASES = [  # (name, accepted ingredient ids, seen during development)
    ('red peppers', {'bell_pepper_chopped', 'green_bell_pepper'}, True),
    ('green onions', {'green_onion_diced', 'scallion_count'}, True),
    ('dairy drink', {'lowfat_milk', 'skim_milk', 'fitness_milk_2pct_g'}, True),
    ('scallion', {'scallion_count', 'green_onion_diced'}, True),
    ('bell pepper strips', {'bell_pepper_chopped', 'green_bell_pepper'}, True),
    ('roma tomatoes', TOMATO, False),
    ('baby spinach', {'spinach_fresh', 'frozen_spinach'}, False),
    ('cremini mushrooms', {'mushrooms_sliced'}, False),
    ('chicken thighs', {'chicken_breast_raw', 'chicken_cooked_diced', 'fitness_chicken_roasted_g'}, False),
    ('greek yogurt cup', {'fitness_greek_yogurt_g', 'lowfat_yogurt', 'vanilla_yogurt_lowfat'}, False),
    ('2% milk carton', {'fitness_milk_2pct_g', 'lowfat_milk', 'skim_milk'}, False),
    ('russet potatoes', {'potato_raw', 'potato_medium_count', 'potato_boiled_diced'}, False),
    ('yellow onion', {'onion_medium', 'onion_large', 'onion_raw_g', 'onion_chopped'}, False),
    ('jasmine rice', {'rice_dry_cup', 'rice_cooked_g', 'brown_rice_cooked'}, False),
    ('old fashioned oats', {'rolled_oats', 'quick_oats', 'steel_oats'}, False),
    ('firm tofu block', {'extra_firm_tofu', 'silken_tofu'}, False),
    ('canned tuna', {'tuna_water_5oz_can'}, False),
    ('frozen blueberries bag', {'blueberries_frozen', 'blueberries_fresh', 'mixed_berries'}, False),
    ('whole wheat bread loaf', {'whole_wheat_bread_slice', 'fitness_wholewheat_bread_g'}, False),
    ('baby carrots bag', {'carrot_small', 'carrot_diced_cup', 'carrot_grated_cup'}, False),
]
NOT_IN_CATALOG = ['sweet potato', 'kimchi']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', default=OUT)
    args = parser.parse_args()
    if (ROOT / args.output).exists():
        parser.error('Output already exists. Choose a new path.')
    report = start('v1 scan suggestions top-3', 'deterministic', '§10.1')
    names = [n for n, _, _ in CASES] + NOT_IN_CATALOG
    with TemporaryDirectory() as folder:
        c = client(Path(folder) / 'eval.db')
        runs = [ok(c.post('/api/pantry/suggest', json={'names': names}))['suggestions'] for _ in range(3)]
    stable = all(r == runs[0] for r in runs)
    rows = []
    for name, accepted, seen in CASES:
        top = [s['ingredient_id'] for s in runs[0][name]][:3]
        rank = next((i + 1 for i, x in enumerate(top) if x in accepted), None)
        rows.append({'name': name, 'seen_in_development': seen, 'accepted': sorted(accepted), 'top3': top,
                     'hit': rank is not None, 'rank': rank})
    held = [r for r in rows if not r['seen_in_development']]
    seen = [r for r in rows if r['seen_in_development']]
    summary = {'cases': len(rows), 'top3_hits': sum(r['hit'] for r in rows), 'top3_hit_rate': round(sum(r['hit'] for r in rows) / len(rows), 3),
               'top1_hits': sum(r['rank'] == 1 for r in rows),
               'held_out': {'cases': len(held), 'top3_hits': sum(r['hit'] for r in held), 'top1_hits': sum(r['rank'] == 1 for r in held)},
               'seen_in_development': {'cases': len(seen), 'top3_hits': sum(r['hit'] for r in seen)},
               'identical_over_3_runs': stable, 'target': 'top-3 ≥ 80%'}
    info = {n: [s['ingredient_id'] for s in runs[0][n]] for n in NOT_IN_CATALOG}
    report.update(method=__doc__.strip(), rows=rows, not_in_catalog=info, summary=summary)
    for r in rows:
        print(('HIT ' if r['hit'] else 'MISS'), r['rank'], r['name'], r['top3'])
    print(json.dumps(summary), info)
    print(finish(report, args.output))


if __name__ == '__main__':
    main()
