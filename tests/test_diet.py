import pytest

from app.core import load_catalog, restriction_errors, retrieve
from app.diet import DIET_BLOCKS, diet_violations, dislike_matches, ingredient_group, taste_score, _data
from app.schemas import Profile


@pytest.fixture(scope='module')
def real():
    return load_catalog()


def groups_of(recipe):
    return {ingredient_group(row['ingredient_id']) for row in recipe['ingredients']}


def test_every_catalog_ingredient_has_a_reviewed_group(real):
    allowed = {'poultry', 'beef', 'pork', 'fish', 'shellfish', 'egg', 'dairy', 'plant', 'alcohol', 'other'}
    groups = _data()['groups']
    assert set(real['ingredients']) <= set(groups)
    assert set(groups.values()) <= allowed
    for ids in _data()['protein_tags'].values():
        assert set(ids) <= set(real['ingredients'])


@pytest.mark.parametrize('style', ['vegetarian', 'vegan', 'pescatarian', 'no_pork', 'halal'])
def test_diet_style_is_a_hard_filter(real, style):
    profile = Profile(diet_style=style)
    kept = retrieve(profile, real)
    assert kept, style
    for recipe in kept:
        assert not groups_of(recipe) & DIET_BLOCKS[style]
    for recipe in real['recipes']:
        if groups_of(recipe) & DIET_BLOCKS[style]:
            codes = [code for code, _ in restriction_errors(recipe, profile, real)]
            assert 'diet_style' in codes


def test_vegetarian_excludes_chicken_but_keeps_egg_and_dairy(real):
    profile = Profile(diet_style='vegetarian')
    chicken = [r for r in real['recipes'] if 'poultry' in groups_of(r)]
    eggs = [r for r in real['recipes'] if groups_of(r) & {'egg', 'dairy'} and not groups_of(r) & DIET_BLOCKS['vegetarian']]
    assert chicken and eggs
    assert all(diet_violations(r, 'vegetarian') for r in chicken)
    assert all(not restriction_errors(r, profile, real) or
               'diet_style' not in [c for c, _ in restriction_errors(r, profile, real)] for r in eggs)


def test_halal_label_is_not_a_certification(real):
    sherry = next(r for r in real['recipes'] if any(i['ingredient_id'] == 'dry_sherry_tbsp' for i in r['ingredients']))
    message = dict(restriction_errors(sherry, Profile(diet_style='halal'), real))['diet_style']
    assert 'not certified halal' in message


def test_dislikes_lower_rank_but_never_exclude(real):
    base = retrieve(Profile(), real)
    disliked = retrieve(Profile(dislikes=['mushrooms']), real)
    assert {r['id'] for r in base} == {r['id'] for r in disliked}
    matched = dislike_matches(Profile(dislikes=['mushrooms', 'durian']), real)
    assert matched['mushrooms'] == ['mushrooms_sliced'] and matched['durian'] == []
    mushroom = next(r for r in real['recipes'] if any(i['ingredient_id'] == 'mushrooms_sliced' for i in r['ingredients']))
    assert taste_score(mushroom, Profile(dislikes=['mushrooms']), real) == -3
    assert [r['id'] for r in disliked].index(mushroom['id']) >= [r['id'] for r in base].index(mushroom['id'])


def test_liked_proteins_and_foods_boost(real):
    salmon = next(r for r in retrieve(Profile(), real)
                  if any(i['ingredient_id'] in ('salmon_raw', 'tuna_water_5oz_can', 'salmon_5oz_can') for i in r['ingredients']))
    assert taste_score(salmon, Profile(liked_proteins=['fish']), real) == 2
    word = salmon['title'].split()[0]
    assert taste_score(salmon, Profile(liked_foods=[word]), real) >= 2
    ranked = [r['id'] for r in retrieve(Profile(liked_proteins=['fish']), real)]
    plain = [r['id'] for r in retrieve(Profile(), real)]
    assert ranked.index(salmon['id']) <= plain.index(salmon['id'])


def test_unknown_ingredients_are_never_assumed_plant_based():
    assert ingredient_group('not_in_catalog') == 'other'


def test_cuisine_chip_matches_recipe_cuisine(real):
    chinese = next(r for r in real['recipes'] if 'Chinese' in r.get('cuisine', ''))
    assert taste_score(chinese, Profile(liked_foods=['Chinese home cooking']), real) >= 2
    assert taste_score(chinese, Profile(liked_foods=['Korean']), real) <= taste_score(chinese, Profile(), real)


def test_food_match_endpoint_is_deterministic_and_read_only(tmp_path):
    from fastapi.testclient import TestClient
    from app.main import create_app
    client = TestClient(create_app(db_path=tmp_path / 's.db'))
    before = client.get('/api/profile').json()['version']
    body = client.post('/api/foods/match', json={'texts': ['mushrooms', 'kiwi']}).json()['matches']
    assert body['mushrooms'] == [{'ingredient_id': 'mushrooms_sliced', 'name': 'Mushrooms, sliced'}]
    assert body['kiwi'] == []
    assert client.get('/api/profile').json()['version'] == before
