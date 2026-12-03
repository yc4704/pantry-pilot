from app.portions import repair_portions
from app.schemas import Profile, Meal
from app.core import assess


def test_numeric_tool_repairs_portions_without_changing_recipe_or_targets(catalog, profile, meals):
    initial = [Meal(**(m | {'servings': .5})) for m in meals]
    p = Profile(**profile)
    assert not assess(p, initial, catalog)['passed']
    repaired, event = repair_portions(p, initial, catalog)
    assert assess(p, repaired, catalog)['passed']
    assert {m.recipe_id for m in repaired} == {'rice-egg'}
    assert p.model_dump() == Profile(**profile).model_dump()
    assert event['changed_meals'] > 0
    assert event['tool'] == 'portion_grid_search'


def test_portion_tool_cannot_relax_infeasible_targets(catalog, profile, meals):
    p = Profile(**(profile | {'budget': 0}))
    initial = [Meal(**m) for m in meals]
    repaired, event = repair_portions(p, initial, catalog)
    assert not assess(p, repaired, catalog)['passed']
    assert p.budget == 0
    assert [m.model_dump() for m in repaired] == meals


def test_unknown_recipe_is_left_for_agent_error_handling(catalog, profile, meals):
    meals[0]['recipe_id'] = 'invented'
    initial = [Meal(**m) for m in meals]
    repaired, event = repair_portions(Profile(**profile), initial, catalog)
    assert event['changed_meals'] == 0
    assert [m.model_dump() for m in repaired] == meals
