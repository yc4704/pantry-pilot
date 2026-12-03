import pytest


@pytest.fixture
def catalog():
    return {
        'ingredients': {
            'rice': {'name': 'Dry rice', 'unit': 'g', 'price_per_unit': 0.002, 'allergens': []},
            'egg': {'name': 'Egg', 'unit': 'count', 'price_per_unit': 0.25, 'allergens': ['egg']},
        },
        'recipes': [{
            'id': 'rice-egg', 'title': 'Test rice and eggs', 'source_servings': 2,
            'source_url': 'https://example.org/fixture', 'minutes': 20, 'cuisine': 'general',
            'meal_types': ['breakfast', 'lunch', 'dinner'], 'allergens': ['egg'],
            'ingredients': [{'ingredient_id': 'rice', 'quantity': 200, 'unit': 'g'},
                            {'ingredient_id': 'egg', 'quantity': 2, 'unit': 'count'}],
            'nutrition_per_serving': {'kcal': 500, 'protein_g': 20, 'carbs_g': 70, 'fat_g': 15},
            'instructions': ['Test fixture only.'],
        }],
    }


@pytest.fixture
def profile():
    return {'budget': 10, 'kcal_min': 1400, 'kcal_max': 1600, 'protein_min': 50,
            'pantry': [{'ingredient_id': 'rice', 'quantity': 500, 'unit': 'g'},
                       {'ingredient_id': 'egg', 'quantity': 5, 'unit': 'count'}]}


@pytest.fixture
def meals():
    return [{'day': d, 'meal': slot, 'recipe_id': 'rice-egg', 'servings': 1}
            for d in range(1, 8) for slot in ('breakfast', 'lunch', 'dinner')]
