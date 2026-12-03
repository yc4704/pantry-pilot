import json
from pathlib import Path

import pytest

from app.core import load_catalog, retrieve, assess
from app.schemas import Profile, Meal

ROOT = Path(__file__).resolve().parents[1]


def test_review_batch_is_complete_and_promoted_sources_reach_catalog():
    catalog = load_catalog()
    review = catalog['reviewed_sources']
    original = json.loads((ROOT/'data/reviewed_supplement.json').read_text(encoding='utf-8'))['reviewed_sources']
    assert len(original) == 60
    assert sum(r['language'] == 'zh' for r in original) == 20
    assert all(record in review for record in original)
    ids = {r['id'] for r in catalog['recipes']}
    assert len(ids) > 20
    for record in review:
        assert record['decision'] and record['review_notes'] and record['source_sha256']
        assert set(record['production_ids']) <= ids
    assert 'cn-cauliflower-rice-egg' in ids
    assert 'medlineplus:quick-beef-casserole' in ids


def test_chinese_meal_is_calculated_and_enters_real_grocery_totals():
    catalog = load_catalog()
    r = next(r for r in catalog['recipes'] if r['id'] == 'cn-cauliflower-rice-egg')
    assert 'USDA' in r['nutrition_basis']
    assert r['nutrition_per_serving']['kcal'] > 450
    assert r['nutrition_per_serving']['protein_g'] > 15
    meals = [Meal(day=d, meal=s, recipe_id=('medlineplus:oatmeal-pecan-waffles-or-pancakes' if s == 'breakfast' else r['id']), servings=1)
             for d in range(1, 8) for s in ('breakfast', 'lunch', 'dinner')]
    p = Profile(budget=500, kcal_min=500, kcal_max=6000, protein_min=0)
    result = assess(p, meals, catalog)
    # This deliberately repeated arithmetic fixture is no longer a practical week.
    assert not result['passed']
    assert {v['code'] for v in result['violations']} <= {'recipe_repetition', 'family_repetition', 'same_day_repeat', 'consecutive_repeat'}
    cauliflower = next(g for g in result['groceries'] if g['ingredient_id'] == 'cauliflower_raw_g')
    assert cauliflower['required'] == pytest.approx(2100)
    assert 'classroom scenario' in cauliflower['price_basis']
    assert all(r['meal_types'] for r in retrieve(p, catalog))


def test_retrieval_filters_chinese_meal_allergens_and_unknown_time():
    catalog = load_catalog()
    assert 'cn-cauliflower-rice-egg' not in {r['id'] for r in retrieve(Profile(allergens=['egg']), catalog)}
    assert 'cn-cauliflower-rice-egg' not in {r['id'] for r in retrieve(Profile(max_minutes=30), catalog)}


def test_model_shortlist_has_slot_coverage_without_all_catalog_tokens():
    from app.agent import shortlist
    catalog = load_catalog()
    candidates = shortlist(Profile(cuisine_preference='Chinese 中式'), catalog)
    assert len(candidates) <= 18
    assert {s for r in candidates for s in r['meal_types']} == {'breakfast', 'lunch', 'dinner'}
    assert any(r['id'] == 'cn-cauliflower-rice-egg' for r in candidates)


def test_ingredient_exclusions_follow_reviewed_food_identity_across_units():
    catalog = load_catalog()
    for excluded, banned in [('ground_beef','意式肉酱面'), ('sugar','糖拌西红柿'), ('salt','清炒花菜')]:
        assert not any(banned in r['title'] for r in retrieve(Profile(excluded_ingredients=[excluded]), catalog))


def test_combination_instructions_use_combined_quantities_and_granola_size():
    catalog = load_catalog()
    r = next(r for r in catalog['recipes'] if r['id']=='cn-cauliflower-rice-egg')
    assert not any('15 ml' in step or '3 g 盐' in step for step in r['instructions'])
    granola=next(r for r in catalog['recipes'] if r['id']=='medlineplus:skillet-granola')
    assert '1/3 cup' in granola['source_serving_size']
    assert 'half-cup' not in granola['data_notes']
