import json
from pathlib import Path

import pytest

from app.core import NUTRIENTS, load_catalog, recipe_allergens
from app.diet import diet_violations, ingredient_group
from evaluation.v1.common import client, fixed_clock, ok, plan_and_approve, save_profile
from evaluation.v1.diet_dislikes import PROFILES

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize('diet', ['vegetarian', 'vegan'])
@pytest.mark.parametrize('profile_name', list(PROFILES))
def test_plant_based_profiles_can_plan_a_verified_week(tmp_path, diet, profile_name):
    catalog = load_catalog()
    recipes = {recipe['id']: recipe for recipe in catalog['recipes']}
    with fixed_clock():
        c = client(tmp_path / 'plant.db', catalog)
        save_profile(c, {**PROFILES[profile_name], 'diet_style': diet})
        profile = ok(c.get('/api/profile'))['profile']
        proposal, approved = plan_and_approve(c, profile)
    assert proposal['assessment']['passed'], proposal['assessment']['violations']
    assert approved and len(proposal['meals']) == 21
    assert not any(diet_violations(recipes[meal['recipe_id']], diet) for meal in proposal['meals'])


def test_plant_supplement_nutrition_is_reproducible_from_weighed_ingredients():
    catalog = load_catalog()
    foods = json.loads((ROOT / 'data/usda_plant_reference.json').read_text())['foods']
    refs = {food['fdc_id']: food['per_100g'] for food in foods}
    recipes = [r for r in catalog['recipes'] if r['id'].startswith('plant:')]
    assert len(recipes) == 8
    for recipe in recipes:
        evidence = recipe['nutrition_evidence']
        assert {e['ingredient_id']: e['quantity'] for e in evidence} == {
            item['ingredient_id']: item['quantity'] for item in recipe['ingredients']
        }
        assert recipe['source_servings'] == 1
        assert all(item['unit'] == 'g' and ingredient_group(item['ingredient_id']) == 'plant'
                   for item in recipe['ingredients'])
        assert set(recipe['allergens']) == recipe_allergens(recipe, catalog)
        for nutrient in NUTRIENTS:
            total = sum(e['quantity'] * refs[e['fdc_id']][nutrient] / 100 for e in evidence)
            assert recipe['nutrition_per_serving'][nutrient] == pytest.approx(total)
