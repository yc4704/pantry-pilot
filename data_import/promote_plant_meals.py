"""Build authored plant-based plates using the local USDA SR Legacy archive.

The archive is read locally. A checked-in extract supports reproducible builds without it.
Each quantity is the edible weight in the preparation state described by the USDA row.
"""
import csv
import hashlib
import io
import json
import zipfile
from pathlib import Path

from app.core import NUTRIENTS, load_catalog, validate_catalog

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / 'data/usda_plant_reference.json'
SUPPLEMENT = ROOT / 'data/plant_supplement.json'
ARCHIVE = ROOT / 'data_import/raw/usda/sr_legacy_2018_04.zip'
SOURCE = 'https://fdc.nal.usda.gov/download-datasets/'
PRICE_BASIS = 'classroom scenario, not observed market price'
REFERENCE_IDS = {'1008': 'kcal', '1003': 'protein_g', '1005': 'carbs_g', '1004': 'fat_g'}

# Existing gram-based pantry identities use their existing prices and allergen metadata.
EXISTING = {'rice_cooked_g': 168878, 'tomato_raw_g': 170457,
            'fitness_black_beans_g': 173735, 'fitness_banana_g': 173944}

# USDA ID, display label, scenario USD per gram, allergens, existing food identity if applicable.
FOODS = {
    'plant_firm_tofu_g': (172475, 'Firm tofu, drained, weighed', .0038, ['soy'], 'extra_firm_tofu'),
    'plant_rolled_oats_g': (173904, 'Rolled oats, dry, weighed', .0025, [], 'rolled_oats'),
    'plant_blueberries_g': (171711, 'Blueberries, raw, weighed', .008, [], 'blueberries_fresh'),
    'plant_pumpkin_seeds_g': (170557, 'Roasted unsalted pumpkin seed kernels', .013, [], None),
    'plant_sweet_potato_g': (168483, 'Sweet potato, already baked, flesh only', .003, [], None),
    'plant_olive_oil_g': (171413, 'Olive oil, weighed', .012, [], 'olive_oil'),
    'plant_peanut_butter_g': (172470, 'Smooth unsalted peanut butter, weighed', .006, ['peanut'], None),
    'plant_lentils_g': (172421, 'Unsalted lentils, already boiled and drained', .0025, [], None),
    'plant_quinoa_g': (168917, 'Quinoa, already cooked, weighed', .004, [], None),
    'plant_carrots_g': (170393, 'Carrots, raw, weighed', .002, [], 'carrot_small'),
    'plant_spinach_g': (168463, 'Unsalted spinach, already boiled and drained', .005, [], 'spinach_fresh'),
    'plant_lemon_juice_g': (167747, 'Lemon juice, freshly squeezed, weighed', .009, [], None),
    'plant_chickpeas_g': (173757, 'Unsalted chickpeas, already boiled and drained', .003, [], None),
    'plant_corn_g': (169999, 'Unsalted sweet yellow corn kernels, already boiled', .003, [], None),
    'plant_edamame_g': (169283, 'Unsalted shelled edamame, already boiled and drained', .005, ['soy'], None),
    'plant_broccoli_g': (169967, 'Unsalted broccoli, already boiled and drained', .004, [], 'broccoli_chopped'),
    'plant_shoyu_g': (172473, 'Lower-sodium soy sauce (shoyu), weighed', .008, ['soy', 'wheat'], None),
}

PLATES = [
    ('blueberry-oats', 'Blueberry oats with blended tofu and pumpkin seeds', ['breakfast'], 15,
     {'plant_rolled_oats_g': 90, 'plant_firm_tofu_g': 180, 'plant_blueberries_g': 110, 'plant_pumpkin_seeds_g': 22},
     ['Cook the dry oats in water until soft. Blend the weighed tofu with a little water until smooth.',
      'Stir the tofu into the warm oats and top with the measured blueberries and pumpkin seeds.']),
    ('sweet-potato-hash', 'Sweet potato and black bean tofu hash', ['breakfast'], 20,
     {'plant_firm_tofu_g': 200, 'fitness_black_beans_g': 130, 'plant_sweet_potato_g': 220,
      'plant_olive_oil_g': 10, 'tomato_raw_g': 120},
     ['Dice the already-baked sweet potato. Crumble the drained tofu.',
      'Brown the potato and tofu in the measured oil. Add the drained beans and diced tomato and heat through.']),
    ('banana-rice-bowl', 'Warm banana peanut rice bowl with tofu', ['breakfast'], 15,
     {'rice_cooked_g': 180, 'plant_firm_tofu_g': 180, 'fitness_banana_g': 120,
      'plant_peanut_butter_g': 25, 'plant_pumpkin_seeds_g': 12},
     ['Reheat the cooked rice with a splash of water. Blend tofu, half the banana and the peanut butter.',
      'Fold the tofu mixture through the warm rice. Top with the remaining banana and pumpkin seeds.']),
    ('lentil-quinoa', 'Lemon lentil and quinoa bowl with carrots', ['lunch', 'dinner'], 20,
     {'plant_lentils_g': 280, 'plant_quinoa_g': 250, 'plant_carrots_g': 120,
      'plant_spinach_g': 120, 'plant_olive_oil_g': 17, 'plant_lemon_juice_g': 20},
     ['Dice the raw carrots and sauté in half the measured oil until tender.',
      'Warm the cooked quinoa, lentils and spinach with the carrots. Toss with the remaining oil and lemon juice.']),
    ('chickpea-sweet-potato', 'Crisp chickpea and sweet potato quinoa plate', ['lunch', 'dinner'], 25,
     {'plant_chickpeas_g': 240, 'plant_sweet_potato_g': 260, 'plant_quinoa_g': 120,
      'plant_olive_oil_g': 12, 'plant_lemon_juice_g': 20, 'tomato_raw_g': 100},
     ['Dice the already-baked sweet potato. Pan-crisp it with the drained chickpeas in the measured oil.',
      'Warm the cooked quinoa. Top with chickpeas, potato and diced raw tomato. Finish with the measured lemon juice.']),
    ('black-bean-rice', 'Black bean and corn rice bowl with tomato', ['lunch', 'dinner'], 15,
     {'fitness_black_beans_g': 250, 'rice_cooked_g': 225, 'plant_corn_g': 150,
      'tomato_raw_g': 150, 'plant_olive_oil_g': 10, 'plant_lemon_juice_g': 20},
     ['Reheat the cooked rice, drained black beans and cooked corn.',
      'Dice the fresh tomato and toss with the measured lemon juice and oil. Spoon over the bowl.']),
    ('edamame-broccoli-rice', 'Edamame, tofu and broccoli rice skillet', ['lunch', 'dinner'], 20,
     {'plant_edamame_g': 170, 'plant_firm_tofu_g': 170, 'rice_cooked_g': 250,
      'plant_broccoli_g': 150, 'plant_shoyu_g': 12, 'plant_olive_oil_g': 8},
     ['Cube the drained tofu and brown it in the measured oil.',
      'Add the cooked edamame and broccoli. Heat through, then stir in cooked rice and the measured shoyu.']),
    ('lentil-corn-soup', 'Lentil and corn soup with sweet potato', ['lunch', 'dinner'], 25,
     {'plant_lentils_g': 280, 'plant_corn_g': 200, 'plant_sweet_potato_g': 200,
      'plant_spinach_g': 100, 'plant_olive_oil_g': 12, 'plant_lemon_juice_g': 15},
     ['Simmer the cooked lentils, corn and sweet potato in enough water to cover for about 10 minutes.',
      'Mash half the sweet potato against the pot to thicken the soup. Stir in the cooked spinach, oil and lemon juice.']),
]


def extract():
    wanted = set(EXISTING.values()) | {row[0] for row in FOODS.values()}
    if not ARCHIVE.exists():
        result = json.loads(REFERENCE.read_text(encoding='utf-8'))
    else:
        with zipfile.ZipFile(ARCHIVE) as archive:
            def rows(basename):
                path = next(name for name in archive.namelist() if name.endswith('/' + basename))
                with archive.open(path) as file:
                    yield from csv.DictReader(io.TextIOWrapper(file, encoding='utf-8'))

            foods = {int(row['fdc_id']): {'fdc_id': int(row['fdc_id']), 'description': row['description'], 'per_100g': {}}
                     for row in rows('food.csv') if int(row['fdc_id']) in wanted}
            for row in rows('food_nutrient.csv'):
                food_id, nutrient = int(row['fdc_id']), REFERENCE_IDS.get(row['nutrient_id'])
                if food_id in foods and nutrient:
                    foods[food_id]['per_100g'][nutrient] = float(row['amount'])
        result = {'release': 'USDA SR Legacy April 2018', 'source_url': SOURCE,
                  'archive_sha256': hashlib.sha256(ARCHIVE.read_bytes()).hexdigest(),
                  'foods': [foods[food_id] for food_id in sorted(foods)]}
    assert {row['fdc_id'] for row in result['foods']} == wanted
    assert all(set(row['per_100g']) == set(NUTRIENTS) for row in result['foods'])
    return result


def generate(catalog, reference):
    refs = {food['fdc_id']: food for food in reference['foods']}
    ingredients = {
        key: {'name': label, 'unit': 'g', 'price_per_unit': price, 'price_basis': PRICE_BASIS,
              'allergens': allergens, 'fdc_id': food_id, **({'food_identity': identity} if identity else {})}
        for key, (food_id, label, price, allergens, identity) in FOODS.items()
    }
    catalog_ingredients = {**catalog['ingredients'], **ingredients}
    ids = {**EXISTING, **{key: row[0] for key, row in FOODS.items()}}
    recipes, portions, sources = [], {}, []
    for slug, title, slots, minutes, quantities, instructions in PLATES:
        rid = f'plant:{slug}'
        evidence = [{'ingredient_id': key, 'quantity': grams, 'grams_per_unit': 1, 'fdc_id': ids[key],
                     'description': refs[ids[key]]['description']} for key, grams in quantities.items()]
        recipes.append({
            'id': rid, 'title': title, 'source_url': SOURCE, 'source_servings': 1,
            'authorship': 'app-authored plate, not a USDA recipe',
            'minutes': minutes, 'meal_types': slots, 'quantities_complete': True,
            'ingredients': [{'ingredient_id': key, 'quantity': grams, 'unit': 'g'} for key, grams in quantities.items()],
            'nutrition_evidence': evidence,
            'nutrition_per_serving': {
                nutrient: round(sum(grams * refs[ids[key]]['per_100g'][nutrient] / 100
                                    for key, grams in quantities.items()), 6) for nutrient in NUTRIENTS
            },
            'allergens': sorted({a for key in quantities for a in catalog_ingredients[key]['allergens']}),
            'instructions': instructions,
            'time_basis': 'Estimated assembly time using ingredients already prepared as specified; not kitchen tested.',
            'nutrition_basis': 'Sum of USDA SR Legacy per-100-g nutrient values for the weighed ingredients.',
        })
        portions[rid] = {'min': .75, 'max': 1, 'preferred': 1, 'standalone': True,
                         'note': 'The listed ingredients make one complete plate. Scale every ingredient together.'}
        sources.append({'id': rid, 'production_ids': [rid], 'decision': 'admitted_app_authored_combination',
                        'usda_reference': 'data/usda_plant_reference.json',
                        'source_url': SOURCE, 'source_sha256': reference['archive_sha256'],
                        'review_notes': 'Local USDA extract verifies nutrient arithmetic. Time and prices are scenario estimates.'})
    validate_catalog({'recipes': recipes, 'ingredients': catalog_ingredients})
    return {'catalog_revision': 'plant-complete-meals-2026-12-08', 'ingredients': ingredients, 'recipes': recipes,
            'meal_quality_rules': portions, 'reviewed_sources': sources}


def main():
    reference = extract()
    supplement = generate(load_catalog(), reference)
    for path, value in [(REFERENCE, reference), (SUPPLEMENT, supplement)]:
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    for recipe in supplement['recipes']:
        n = recipe['nutrition_per_serving']
        print(f"{recipe['id']}: {n['kcal']:.1f} kcal, {n['protein_g']:.1f} g protein")


if __name__ == '__main__':
    main()
