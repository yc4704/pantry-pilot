import copy
import json
from pathlib import Path

from app.core import assess, load_catalog, retrieve
from app.agent import shortlist
from app.practical import repair_week
from app.schemas import Meal, Profile
from evaluation.independent import score, practical_score

ROOT = Path(__file__).parents[1]
NEW_IDS = {'medlineplus:tuna-veggie-melt', 'medlineplus:stovetop-tuna-casserole',
           'medlineplus:southwestern-stuffed-potatoes', 'cn-tomato-egg-quick-rice', 'cn-chicken-broccoli-quick-rice'}


def changed_case():
    report = json.loads((ROOT/'artifacts/glm-text-smoke-20261203T214102Z.json').read_text(encoding='utf-8'))
    return next(c['result'] for c in report['cases'] if c['case']=='changed_requirements')


def test_quick_meals_are_in_runtime_catalog_with_traceable_time_and_quantities():
    c = load_catalog(); p = Profile(**changed_case()['profile'])
    lookup = {r['id']:r for r in c['recipes']}
    # The LLM shortlist stays capped at 18; deterministic recovery can use all
    # eligible recipes. Later additions must not evict these from the catalog.
    assert NEW_IDS <= {r['id'] for r in retrieve(p,c)}
    for rid in NEW_IDS:
        r = lookup[rid]
        assert r['minutes'] <= 30 and r['source_sha256'] and r['time_basis']
        assert r['source_servings'] > 0 and r['quantities_complete']
        assert r['nutrition_basis'] and all(i['quantity']>0 for i in r['ingredients'])
        assert rid in c['meal_quality_policy']['recipes']
    for rid in NEW_IDS & {'cn-tomato-egg-quick-rice','cn-chicken-broccoli-quick-rice'}:
        assert 'already-cooked' in lookup[rid]['time_basis']


def test_original_failed_profile_can_be_repaired_using_new_meals_without_relaxation():
    c=load_catalog(); old=changed_case(); p=Profile(**old['profile']); before=copy.deepcopy(p.model_dump())
    meals,event=repair_week(p,[Meal(**m) for m in old['meals']],c,shortlist(p,c))
    a=assess(p,meals,c)
    assert a['passed'], a['violations']
    assert p.model_dump()==before
    ids={m.recipe_id for m in meals}
    assert ids & NEW_IDS
    assert any(rid.startswith('cn-') and rid in NEW_IDS for rid in ids)
    payload=[m.model_dump() for m in meals]
    assert score(before,payload,c)['all_constraints_met']
    assert practical_score(before,payload,c)['practical_checks_met']


def test_new_chinese_meals_respect_alias_and_allergen_exclusions():
    c=load_catalog()
    assert NEW_IDS <= {r['id'] for r in retrieve(Profile(),c)}
    assert 'cn-tomato-egg-quick-rice' not in {r['id'] for r in retrieve(Profile(allergens=['egg']),c)}
    assert 'cn-chicken-broccoli-quick-rice' not in {r['id'] for r in retrieve(Profile(allergens=['shellfish']),c)}
    assert 'cn-chicken-broccoli-quick-rice' not in {r['id'] for r in retrieve(Profile(excluded_ingredients=['chicken_cooked_diced']),c)}
    assert 'cn-tomato-egg-quick-rice' not in {r['id'] for r in retrieve(Profile(excluded_ingredients=['egg_hardboiled']),c)}


def test_new_rice_meal_scales_actual_quantities_and_inventory_once():
    c=load_catalog()
    p=Profile(pantry=[{'ingredient_id':'rice_cooked_g','quantity':150,'unit':'g'}])
    meal=Meal(day=1,meal='lunch',recipe_id='cn-tomato-egg-quick-rice',servings=1)
    result=assess(p,[meal],c)
    rice=next(g for g in result['groceries'] if g['ingredient_id']=='rice_cooked_g')
    assert rice['required']==200 and rice['to_buy']==50


def test_new_packaged_food_aliases_obey_confirmed_exclusions():
    c=load_catalog()
    for blocked,rid in [('dry_mustard','medlineplus:stovetop-tuna-casserole'),
                        ('chicken_breast_raw','medlineplus:stovetop-tuna-casserole'),
                        ('tomato_raw_g','medlineplus:southwestern-stuffed-potatoes')]:
        assert rid not in {r['id'] for r in retrieve(Profile(excluded_ingredients=[blocked]),c)}


def test_chinese_macro_evidence_recomputes_selected_combination():
    c=load_catalog(); lookup={r['id']:r for r in c['recipes']}
    refs={f['fdc_id']:f for f in json.loads((ROOT/'data/usda_quick_reference.json').read_text(encoding='utf-8'))['foods']}
    for rid in ['cn-tomato-egg-quick-rice','cn-chicken-broccoli-quick-rice']:
        r=lookup[rid]
        for key,value in r['nutrition_per_serving'].items():
            total=sum(e['quantity']*e['grams_per_unit']*refs[e['fdc_id']]['per_100g'][key]/100 for e in r['nutrition_evidence'])
            total += r.get('source_component_nutrition',{}).get(key,0)*r.get('source_component_servings',0)
            assert abs(total/r['source_servings']-value)<.001
    tomato=lookup['cn-tomato-egg-quick-rice']
    assert next(i['quantity'] for i in tomato['ingredients'] if i['ingredient_id']=='egg')/tomato['source_servings']==2
    assert {i['ingredient_id'] for i in tomato['ingredients']} - {'water'} == {e['ingredient_id'] for e in tomato['nutrition_evidence']}
