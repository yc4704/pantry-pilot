"""§8.5 Diet style as a hard filter, §8.6 dislikes as a soft penalty.

§8.5: 5 styles × 3 profiles (standard 1800–2400/80 g; demo training/rest targets; standard with a
30-minute limit). Search-only weekly plans. Each planned meal is checked two ways: the reviewed group
file (data/ingredient_groups.json) and an independent keyword check on ingredient names written here.
A failed search must say so (status needs_changes, a notice) and never return a partial week.

§8.6: dislikes from the onboarding chips plus common ingredients. For each, plan with and without the
dislike; count meals that contain it. Expect fewer (0 when the catalog has alternatives) and, when one
is still used, the user to be told. The change list's "You dislike …" tag is checked separately.

Run: python -m evaluation.v1.diet_dislikes
"""
import argparse
import json
import re
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from app.diet import DIET_BLOCKS, dislike_matches, ingredient_group
from app.schemas import Profile
from evaluation.v1.common import ROOT, TZ, WEEK, client, finish, fixed_clock, ok, plan_and_approve, save_profile, start
from scripts.seed_mobile_demo import DEMO_PROFILE

OUT = 'artifacts/v1-diet-dislikes-20261208.json'
STANDARD = {'budget': 90, 'kcal_min': 1800, 'kcal_max': 2400, 'protein_min': 80}
PROFILES = {'standard': STANDARD, 'demo_training_rest': DEMO_PROFILE, 'standard_30min': {**STANDARD, 'max_minutes': 30}}
STYLES = ('vegetarian', 'vegan', 'pescatarian', 'no_pork', 'halal')
# Independent keyword check (word match on the English ingredient name), written for this evaluation.
WORDS = {
    'meat': r'chicken|turkey|beef|steak|pork|bacon|ham|sausage|lamb|veal|meat|duck',
    'pork': r'pork|bacon|ham|sausage|prosciutto|lard',
    'fish': r'fish|salmon|tuna|cod|tilapia|anchov|sardine|trout|shrimp|prawn|crab|lobster|clam|mussel|scallop',
    'egg': r'egg',
    'dairy': r'milk|cheese|cheddar|mozzarella|parmesan|yogurt|butter|cream|whey|buttermilk',
    'alcohol': r'wine|sherry|beer|rum|vodka|sake|mirin|liqueur|vanilla extract',
}
FORBID = {'vegetarian': ('meat', 'fish'), 'vegan': ('meat', 'fish', 'egg', 'dairy'), 'pescatarian': ('meat',),
          'no_pork': ('pork',), 'halal': ('pork', 'alcohol')}
DISLIKES = ['Cilantro', 'Mushrooms', 'Olives', 'Very spicy food', 'broccoli', 'tomato', 'onion', 'egg', 'rice', 'chicken']


def english(name):
    return name.split(' / ')[-1].split(';')[0].lower()


def keyword_hits(recipe, catalog, kinds):
    hits = []
    for row in recipe['ingredients']:
        name = english(catalog['ingredients'][row['ingredient_id']]['name'])
        for k in kinds:
            if re.search(r'\b(' + WORDS[k] + r')', name) and not (k == 'dairy' and re.search(r'soy milk|almond milk|coconut milk|peanut butter|nut butter', name)) \
                    and not (k == 'meat' and 'broth' in name and False):
                hits.append((k, row['ingredient_id'], name))
    return hits


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', default=OUT)
    args = parser.parse_args()
    if (ROOT / args.output).exists():
        parser.error('Output already exists. Choose a new path.')
    report = start('v1 diet style and dislikes', 'deterministic', '§8.5–8.6')
    styles, dislikes = [], []
    with TemporaryDirectory() as folder, fixed_clock():
        n = 0
        for style in STYLES:
            for pid, base in PROFILES.items():
                n += 1
                c = client(Path(folder) / f's{n}.db')
                save_profile(c, {**base, 'diet_style': style})
                profile = ok(c.get('/api/profile'))['profile']
                t0 = time.perf_counter()
                proposal = ok(c.post('/api/proposals', json={'profile': profile, 'week_start': WEEK, 'timezone': TZ}))
                seconds = round(time.perf_counter() - t0, 3)
                view = ok(c.get('/api/catalog'))
                recipes = {r['id']: r for r in view['recipes']}
                passed = proposal['assessment']['passed']
                group_hits, word_hits = [], []
                for m in proposal['meals']:
                    r = recipes[m['recipe_id']]
                    group_hits += [(m['recipe_id'], row['ingredient_id']) for row in r['ingredients']
                                   if ingredient_group(row['ingredient_id']) in DIET_BLOCKS[style]]
                    word_hits += [(m['recipe_id'], *h) for h in keyword_hits(r, view, FORBID[style])]
                eligible = [r for r in view['recipes'] if not any(ingredient_group(x['ingredient_id']) in DIET_BLOCKS[style] for x in r['ingredients'])]
                styles.append({'style': style, 'profile': pid, 'passed': passed, 'meals': len(proposal['meals']),
                               'execution': proposal.get('execution'), 'notice': proposal.get('notice'), 'seconds': seconds,
                               'violation_codes': sorted({v['code'] for v in proposal['assessment']['violations']}),
                               'group_violations': group_hits, 'keyword_violations': word_hits,
                               'clear_failure': passed or (proposal['status'] == 'needs_changes' and bool(proposal.get('notice')) and len(proposal['meals']) in (0, 21)),
                               'eligible_recipes': {s: sum(s in r['meal_types'] for r in eligible) for s in ('breakfast', 'lunch', 'dinner')},
                               'distinct_recipes': len({m['recipe_id'] for m in proposal['meals']})})
                print(style, pid, passed, len(group_hits), len(word_hits), seconds, flush=True)
        # Every catalog recipe, not only planned ones: does the group file agree with names?
        c = client(Path(folder) / 'cat.db')
        view = ok(c.get('/api/catalog'))
        disagreements = []
        for style in STYLES:
            for r in view['recipes']:
                by_group = any(ingredient_group(x['ingredient_id']) in DIET_BLOCKS[style] for x in r['ingredients'])
                by_word = bool(keyword_hits(r, view, FORBID[style]))
                if by_word and not by_group:
                    disagreements.append({'style': style, 'recipe': r['id'], 'keyword_hits': keyword_hits(r, view, FORBID[style])})
        # ---------- §8.6 ----------
        for i, word in enumerate(DISLIKES):
            row = {'dislike': word}
            for with_dislike in (False, True):
                c = client(Path(folder) / f'd{i}{with_dislike}.db')
                save_profile(c, {**DEMO_PROFILE, 'dislikes': [word] if with_dislike else []})
                profile = ok(c.get('/api/profile'))['profile']
                proposal = ok(c.post('/api/proposals', json={'profile': profile, 'week_start': WEEK, 'timezone': TZ}))
                view = ok(c.get('/api/catalog'))
                recipes = {r['id']: r for r in view['recipes']}
                ids = dislike_matches(Profile(**{**profile, 'dislikes': [word]}), view)[word]
                hit = [m for m in proposal['meals'] if any(x['ingredient_id'] in ids for x in recipes[m['recipe_id']]['ingredients'])]
                alt = {s: sum(s in r['meal_types'] and not any(x['ingredient_id'] in ids for x in r['ingredients']) for r in view['recipes'])
                       for s in ('breakfast', 'lunch', 'dinner')}
                key = 'with' if with_dislike else 'without'
                row[key] = {'passed': proposal['assessment']['passed'], 'meals_with_dislike': len(hit)}
                row['matched_ingredients'] = ids
                row['alternatives_per_slot'] = alt
                if with_dislike:
                    text = json.dumps({k: proposal.get(k) for k in ('notice', 'assessment', 'status')}).lower()
                    row['disclosed_in_plan_response'] = bool(hit) and 'dislike' in text
                    if hit and ids:
                        # Do alternatives exist? Same targets with the disliked ingredients as hard exclusions.
                        hard = ok(c.post('/api/proposals', json={'profile': {**profile, 'dislikes': [], 'excluded_ingredients': ids},
                                                                 'week_start': WEEK, 'timezone': TZ}))
                        row['plan_possible_without_it'] = hard['assessment']['passed']
                    if proposal['assessment']['passed'] and hit:
                        plan = plan_and_approve(c, profile)
                        m = hit[0]
                        date = f"2026-12-{6 + m['day']:02d}"
                        if m['day'] >= 3:
                            opts = ok(c.post('/api/proposals/replace-options', json={'date': date, 'meal': m['meal'], 'plan_version': 1, 'timezone': TZ}))
                            tagged = [o for o in opts['options'] if o['disliked']]
                            row['change_list_tags_disliked'] = all(o['group'] == 'off' for o in tagged) and len(tagged) >= 0
                            row['change_list_disliked_options'] = len(tagged)
            dislikes.append(row)
            print('dislike', word, row['without'], row['with'], row.get('disclosed_in_plan_response'), flush=True)
    report.update(method=__doc__.strip(), s8_5={'runs': styles, 'keyword_vs_group_disagreements': disagreements,
                  'summary': {'runs': len(styles), 'passed': sum(r['passed'] for r in styles),
                              'group_violations': sum(len(r['group_violations']) for r in styles),
                              'keyword_violations': sum(len(r['keyword_violations']) for r in styles),
                              'clear_failures': sum(r['clear_failure'] for r in styles if not r['passed']),
                              'failed': sum(not r['passed'] for r in styles)}},
                  s8_6={'rows': dislikes, 'summary': {
                      'dislikes': len(dislikes), 'matched_in_catalog': sum(bool(r['matched_ingredients']) for r in dislikes),
                      'meals_without': sum(r['without']['meals_with_dislike'] for r in dislikes),
                      'meals_with': sum(r['with']['meals_with_dislike'] for r in dislikes),
                      'still_used': [r['dislike'] for r in dislikes if r['with']['meals_with_dislike']],
                      'still_used_although_avoidable': [r['dislike'] for r in dislikes if r.get('plan_possible_without_it')],
                      'still_used_and_disclosed_in_plan': sum(bool(r.get('disclosed_in_plan_response')) for r in dislikes)}})
    print(json.dumps(report['s8_5']['summary']), json.dumps(report['s8_6']['summary']), len(disagreements))
    print(finish(report, args.output))


if __name__ == '__main__':
    main()
