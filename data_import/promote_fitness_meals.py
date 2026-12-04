"""Reproducible complete meals: reviewed parent labels + weighed USDA additions.

These are app-authored combinations, not newly published source recipes. Prices
and the five-minute assembly allowance are explicitly scenario assumptions.
"""
import csv
import hashlib
import io
import json
import zipfile
from collections import Counter
from pathlib import Path

from app.core import load_catalog, recipe_allergens, NUTRIENTS
from app.quality import family

ROOT = Path(__file__).resolve().parents[1]
PRICE = 'classroom scenario, not observed market price'
# key: USDA SR Legacy ID, ingredient name, scenario USD per gram, allergens, canonical food identity
FOODS = {
    'fitness_greek_yogurt_g': (170894, 'Plain nonfat Greek yogurt, weighed', .005, ['milk'], 'lowfat_yogurt'),
    'fitness_wholewheat_bread_g': (172688, 'Whole-wheat bread, commercially prepared, weighed', .004, ['wheat'], 'whole_wheat_bread_slice'),
    'fitness_milk_2pct_g': (171267, 'Milk, 2% fat with vitamins A and D, weighed', .0012, ['milk'], 'lowfat_milk'),
    'fitness_black_beans_g': (173735, 'Black beans, already boiled without salt, drained edible portion', .003, [], 'black_beans_drained_cup'),
    'fitness_banana_g': (173944, 'Banana, peeled edible portion, weighed', .002, [], 'banana'),
    'fitness_almonds_g': (170567, 'Almonds, plain, weighed; no unlisted oil or toppings', .012, ['tree_nut'], 'fitness_almonds_g'),
    'fitness_chicken_roasted_g': (171477, 'Chicken breast meat, already roasted, skinless edible portion', .012, [], 'chicken_breast_raw'),
}

# Base portions stay at or below the previously reviewed cap. One new serving is
# the whole listed plate; all ingredients and nutrient amounts scale together.
SPECS = [
    ('tofu-breakfast', 'Tofu scramble with whole-wheat toast and milk', 'tofu-scramble', 2,
     [('fitness_wholewheat_bread_g', 100), ('fitness_milk_2pct_g', 244)], ['breakfast'],
     'Prepare the tofu scramble using the scaled quantities above: soften the vegetables in the listed oil, add crumbled tofu and seasonings, then finish with the cheese.',
     'Toast the weighed bread without extra butter or oil and serve with the weighed milk.'),
    ('burrito-breakfast', 'Breakfast burritos with milk and banana', 'medlineplus:breakfast-burritos', 3,
     [('fitness_milk_2pct_g', 244), ('fitness_banana_g', 100)], ['breakfast'],
     'Cook the measured eggs and skim milk in the listed oil. Warm the beans and tortillas, then assemble with the eggs, cheese and tomato. One complete plate includes 1.5 whole burritos.',
     'Serve with the weighed 2% milk and peeled banana; do not add unlisted sauces or oil.'),
    ('banana-protein-bowl', 'Banana split bowl with Greek yogurt and almonds', 'medlineplus:breakfast-banana-split', 2,
     [('fitness_greek_yogurt_g', 200), ('fitness_almonds_g', 30)], ['breakfast'],
     'Split the small banana and top with the measured vanilla yogurt, granola, honey and drained pineapple. This uses one complete original banana split.',
     'Add the weighed plain Greek yogurt and almonds. Both kinds of yogurt are included in the ingredient and nutrient totals.'),
    ('tuna-bean-casserole', 'Tuna pasta casserole with black beans', 'medlineplus:stovetop-tuna-casserole', 3,
     [('fitness_black_beans_g', 150)], ['lunch', 'dinner'],
     'Cook the measured noodles in water and drain. Combine with the measured peas, drained tuna, soup, skim milk, mustard, bouillon and seasonings; heat through.',
     'Heat the weighed already-cooked black beans and serve alongside. Bean cooking from dry is not included.'),
    ('tuna-bean-melt', 'Tuna veggie melts with black beans', 'medlineplus:tuna-veggie-melt', 2,
     [('fitness_black_beans_g', 150)], ['lunch', 'dinner'],
     'Mix the drained tuna with the measured vegetables, mayonnaise and pepper. Spread on the split English muffins, top with cheese and broil until the cheese melts, watching closely. One complete plate includes two whole muffins.',
     'Heat the weighed already-cooked black beans and serve alongside. Bean cooking from dry is not included.'),
    ('stuffed-potato-chicken', 'Stuffed potato with chicken and almonds', 'medlineplus:southwestern-stuffed-potatoes', 2,
     [('fitness_chicken_roasted_g', 100), ('fitness_almonds_g', 30)], ['lunch', 'dinner'],
     'Microwave the measured potato until tender. Heat the measured beans, salsa and corn, spoon into the split potato and finish with the cheese. One complete plate includes one whole stuffed potato.',
     'Reheat the weighed already-roasted chicken and serve alongside with the plain almonds. Cooking raw chicken is not included.'),
    ('turkey-chicken-bowl', 'Turkey rice stir-fry with chicken and almonds', 'medlineplus:vegetables-and-turkey-stir-fry', 3,
     [('fitness_chicken_roasted_g', 100), ('fitness_almonds_g', 25)], ['lunch', 'dinner'],
     'Stir-fry the measured vegetables, garlic, ginger and salt in the listed oil. Add cooked turkey and sugar, heat through, and serve over the measured already-cooked brown rice.',
     'Reheat the weighed already-roasted chicken and add to the bowl; serve almonds alongside. Cooking raw rice, turkey or chicken is not included.'),
    ('tomato-egg-chicken-rice', 'Tomato egg rice with chicken', 'cn-howtocook-tomato-egg-rice', 1,
     [('fitness_chicken_roasted_g', 100), ('rice_cooked_g', 100)], ['lunch', 'dinner'],
     'Cook the measured tomato and beaten eggs with the listed oil and seasonings, following the linked parent recipe. Serve over all the weighed already-cooked rice listed above.',
     'Reheat the weighed already-roasted chicken and serve alongside. The rice total already includes the extra 100 g; do not add it twice. Cooking raw rice or chicken is not included.'),
]


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


def reference():
    path = ROOT/'data/usda_fitness_reference.json'
    archive = ROOT/'data_import/raw/usda/sr_legacy_2018_04.zip'
    ids = {v[0] for v in FOODS.values()} | {168878}
    if archive.exists():
        with zipfile.ZipFile(archive) as z:
            def table(name):
                return csv.DictReader(io.TextIOWrapper(z.open(next(n for n in z.namelist() if n.endswith('/'+name))), encoding='utf-8'))
            refs = {int(r['fdc_id']): {'fdc_id': int(r['fdc_id']), 'description': r['description'], 'per_100g': {}}
                    for r in table('food.csv') if int(r['fdc_id']) in ids}
            nutrients = {'1008': 'kcal', '1003': 'protein_g', '1005': 'carbs_g', '1004': 'fat_g'}
            for r in table('food_nutrient.csv'):
                fid = int(r['fdc_id'])
                if fid in ids and r['nutrient_id'] in nutrients:
                    refs[fid]['per_100g'][nutrients[r['nutrient_id']]] = float(r['amount'])
        write(path, {'release': 'USDA SR Legacy April 2018', 'source_url': 'https://fdc.nal.usda.gov/download-datasets/',
                     'archive_sha256': hashlib.sha256(archive.read_bytes()).hexdigest(), 'foods': list(refs.values())})
    else:
        # The small committed extract makes rebuilding possible without the large archive.
        refs = {r['fdc_id']: r for r in json.loads(path.read_text(encoding='utf-8'))['foods']}
    assert set(refs) == ids and all(set(r['per_100g']) == set(NUTRIENTS) for r in refs.values())
    return refs


def main():
    refs = reference()
    catalog = load_catalog()
    lookup = {r['id']: r for r in catalog['recipes']}
    ingredients = {key: {'name': name, 'unit': 'g', 'price_per_unit': price, 'price_basis': PRICE,
                         'allergens': allergens, 'food_identity': identity, 'fdc_id': fid}
                   for key, (fid, name, price, allergens, identity) in FOODS.items()}
    ingredients['rice_cooked_g'] = catalog['ingredients']['rice_cooked_g']
    recipes, rules, sources = [], {}, []
    for suffix, title, parent_id, portions, additions, slots, cook, serve in SPECS:
        parent = lookup[parent_id]
        assert portions <= catalog['meal_quality_policy']['recipes'][parent_id]['max']
        assert parent['minutes'] is not None
        rid = 'fitness:'+suffix
        needs = Counter()
        for row in parent['ingredients']:
            needs[row['ingredient_id']] += row['quantity']*portions/parent['source_servings']
        evidence = []
        for key, grams in additions:
            fid = 168878 if key == 'rice_cooked_g' else FOODS[key][0]
            needs[key] += grams
            evidence.append({'ingredient_id': key, 'grams': grams, 'fdc_id': fid,
                             'description': refs[fid]['description']})
        nutrients = {key: round(parent['nutrition_per_serving'][key]*portions + sum(
            row['grams']*refs[row['fdc_id']]['per_100g'][key]/100 for row in evidence), 6) for key in NUTRIENTS}
        allergens = recipe_allergens(parent, catalog) | {a for key, _ in additions for a in ingredients[key]['allergens']}
        recipe = {'id': rid, 'title': title, 'source_url': parent['source_url'], 'source_servings': 1,
                  'authorship': 'app-authored complete meal', 'base_recipe_id': parent_id, 'base_source_portions': portions,
                  'source_sha256': hashlib.sha256(json.dumps(parent, sort_keys=True).encode()).hexdigest(),
                  'source_hash_basis': 'canonical JSON of production parent recipe; not a hash of the remote web page',
                  'minutes': parent['minutes']+5, 'cuisine': parent.get('cuisine', 'general'), 'meal_types': slots,
                  'time_basis': f"Parent time {parent['minutes']} min plus authored 5 min assembly estimate; not kitchen tested. Inherits all cooked-food prerequisites. {serve}",
                  'ingredients': [{'ingredient_id': k, 'quantity': v, 'unit': (ingredients.get(k) or catalog['ingredients'][k])['unit']} for k,v in needs.items()],
                  'nutrition_per_serving': nutrients, 'addition_evidence': evidence,
                  'nutrition_basis': 'Scaled reviewed parent nutrient estimates plus weighed additions from USDA SR Legacy; not independently measured.',
                  'quantities_complete': True, 'allergens': sorted(allergens),
                  'instructions': ['Amounts listed are for ONE complete plate. Scale every listed ingredient together for a different portion.', cook, serve],
                  'components': [{'recipe_id': parent_id, 'source_servings': portions}, *evidence],
                  'data_notes': 'App-authored complete plate. Parent portion cap is unchanged. Additions and preparation prerequisites are explicit; costs are scenario estimates. Brand labels and cross-contact require user checks.'}
        recipes.append(recipe)
        rules[rid] = {'min': .75, 'max': 1., 'preferred': 1., 'family': family(parent, catalog),
                      'note': f'One complete plate uses {portions:g} parent source portions plus the listed additions; maximum one plate. Parent portion cap unchanged.'}
        sources.append({'id': rid, 'decision': 'admitted_app_authored_combination', 'production_ids': [rid],
                        'parent_recipe_id': parent_id, 'parent_source_url': parent['source_url'],
                        'parent_sha256': recipe['source_sha256'], 'source_sha256': recipe['source_sha256'],
                        'source_hash_basis': recipe['source_hash_basis'],
                        'review_notes': recipe['data_notes'], 'usda_reference': 'data/usda_fitness_reference.json'})
    del ingredients['rice_cooked_g']  # Reuse the established rice identity and price.
    write(ROOT/'data/fitness_supplement.json', {'catalog_revision': 'fitness-complete-meals-2026-12-04',
        'ingredients': ingredients, 'recipes': recipes, 'meal_quality_rules': rules, 'reviewed_sources': sources,
        'review_notes': 'Eight authored combinations, not eight new original source recipes. No target, repeat limit or parent portion maximum was relaxed.'})
    for r in recipes:
        print(f"{r['id']}: {r['nutrition_per_serving']['kcal']:.1f} kcal / {r['nutrition_per_serving']['protein_g']:.1f} g protein / {r['minutes']} min (conditional estimate)")


if __name__ == '__main__':
    main()
