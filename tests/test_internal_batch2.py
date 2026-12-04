import json
from pathlib import Path

from app.core import load_catalog, retrieve, assess
from app.quality import portion_options
from app.schemas import Profile, Meal

ROOT = Path(__file__).parents[1]
NEW = {'medlineplus:breakfast-banana-split', 'medlineplus:peach-sundae',
       'medlineplus:veggie-skillet-eggs', 'medlineplus:salmon-pasta-skillet',
       'medlineplus:turkey-salad', 'medlineplus:vegetables-and-turkey-stir-fry',
       'cn-howtocook-tomato-egg-rice', 'cn-zucchini-egg-rice'}


def test_reviewed_batch_reaches_real_catalog_and_has_portion_policies():
    c = load_catalog()
    lookup = {r['id']: r for r in c['recipes']}
    assert NEW <= {r['id'] for r in retrieve(Profile(), c)}
    for rid in NEW:
        r = lookup[rid]
        assert portion_options(r, c) and r['quantities_complete']
        assert r['source_sha256'] and r['nutrition_basis'] and r['time_basis']


def test_ambiguous_time_and_ingredient_aliases_cannot_bypass_filters():
    c = load_catalog()
    assert 'medlineplus:veggie-skillet-eggs' not in {r['id'] for r in retrieve(Profile(max_minutes=30), c)}
    for ingredient, rid in [('salmon_raw', 'medlineplus:salmon-pasta-skillet'),
                            ('zucchini_medium', 'cn-zucchini-egg-rice'),
                            ('lowfat_yogurt', 'medlineplus:breakfast-banana-split'),
                            ('mayonnaise', 'medlineplus:turkey-salad')]:
        assert rid not in {r['id'] for r in retrieve(Profile(excluded_ingredients=[ingredient]), c)}
    dairy_free = retrieve(Profile(max_minutes=30, allergens=['milk','soy']), c)
    assert any(r['id']=='cn-howtocook-tomato-egg-rice' and 'breakfast' in r['meal_types'] for r in dairy_free)


def test_salad_chilling_and_new_fruit_identities_remain_enforced():
    c=load_catalog()
    assert 'medlineplus:turkey-salad' not in {r['id'] for r in retrieve(Profile(max_minutes=30),c)}
    for excluded,rid in [('apple_chopped','medlineplus:turkey-salad'),
                         ('pineapple_juice','medlineplus:breakfast-banana-split'),
                         ('macaroni_dry','medlineplus:salmon-pasta-skillet')]:
        assert rid not in {r['id'] for r in retrieve(Profile(excluded_ingredients=[excluded]),c)}


def test_chinese_source_batch_scaling_and_inventory_are_not_doubled():
    c = load_catalog()
    p = Profile(pantry=[{'ingredient_id':'rice_cooked_g','quantity':150,'unit':'g'}])
    a = assess(p, [Meal(day=1,meal='lunch',recipe_id='cn-zucchini-egg-rice',servings=1)], c)
    g = {r['ingredient_id']:r for r in a['groceries']}
    assert g['rice_cooked_g']['required']==200 and g['rice_cooked_g']['to_buy']==50
    assert g['egg']['required']==1.5
    assert g['zucchini_raw_g']['required']==250
    assert g['canola_ml']['required']==5


def test_macro_evidence_covers_every_nonwater_chinese_ingredient():
    c = load_catalog()
    refs = {f['fdc_id']:f for f in json.loads((ROOT/'data/usda_batch2_reference.json').read_text(encoding='utf8'))['foods']}
    for r in c['recipes']:
        if r['id'] not in NEW or not r['id'].startswith('cn-'):
            continue
        assert {x['ingredient_id'] for x in r['ingredients']} == {e['ingredient_id'] for e in r['nutrition_evidence']}
        for nutrient,value in r['nutrition_per_serving'].items():
            actual=sum(e['quantity']*e['grams_per_unit']*refs[e['fdc_id']]['per_100g'][nutrient]/100 for e in r['nutrition_evidence'])/r['source_servings']
            assert abs(actual-value)<.001


def test_rejected_source_oil_and_missing_egg_do_not_get_promoted():
    c=load_catalog()
    records={r['id']:r for r in c['reviewed_sources']}
    for rid in ['medlineplus:baked-meatballs','medlineplus:salmon-patties',
                'howtocook:dishes/meat_dish/农家一碗香/农家一碗香']:
        assert records[rid]['decision']=='blocked'
        assert not records[rid]['production_ids']
