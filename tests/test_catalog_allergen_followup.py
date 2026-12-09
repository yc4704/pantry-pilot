import json

import pytest

from app.core import load_catalog
from app.dishes import estimate_lines, match_catalog, possible_allergens, resolve_line
from app.suggest import suggest


@pytest.mark.parametrize('name,expected', [
    ('Soybeans, green, cooked', 'soy'), ('黄豆', 'soy'), ('毛豆', 'soy'), ('豆腐', 'soy'),
    ('豆浆', 'soy'), ('牛奶', 'milk'), ('鸡蛋', 'egg'), ('花生', 'peanut'),
])
def test_bilingual_allergen_names(name, expected):
    assert expected in possible_allergens(name)


@pytest.mark.parametrize('name', ['eggplant', 'coconut milk', '椰奶', '茄子'])
def test_plant_names_do_not_become_milk_or_egg(name):
    assert not set(possible_allergens(name)) & {'milk', 'egg'}


def test_model_omission_cannot_remove_known_soy_signal():
    class Model:
        def complete(self, messages, schema):
            return json.dumps({'lines':[{'i':0,'lo':130,'hi':140,'p':8.9,'c':10,'f':4,'g':100,'a':[]}]})
    result = estimate_lines(Model(), [{'index':0,'text':'100 g soybeans, cooked'}])[0]
    assert result.allergens == ['soy']


@pytest.mark.parametrize('name,iid,kcal', [('apple','apple_raw_g',52),('avocado','avocado_raw_g',160),
                                         ('苹果','apple_raw_g',52),('牛油果','avocado_raw_g',160)])
def test_weighed_fruit_has_reviewed_reference_without_model(name, iid, kcal):
    catalog = load_catalog()
    assert iid in [s['ingredient_id'] for s in suggest(name, catalog['ingredients'])]
    line = resolve_line({'name':name,'quantity':100,'unit':'g'}, catalog, None)
    assert line['ingredient_id'] == iid
    assert line['source'] == 'catalog'
    assert line['nutrition']['kcal'] == kcal


def test_explicit_cooked_fruit_does_not_automatically_use_raw_reference():
    catalog = load_catalog()
    iid, _ = match_catalog('cooked avocado',catalog['ingredients'],'g')
    assert iid is None


@pytest.mark.parametrize('name', ['苹果汁', '熟牛油果'])
def test_untranslated_modifiers_require_review(name):
    catalog = load_catalog()
    iid, _ = match_catalog(name, catalog['ingredients'], 'g')
    assert iid is None


@pytest.mark.parametrize('name', ['avocado (oil)', 'apple (juice)', 'avocado; oil'])
def test_product_qualifiers_are_not_discarded_for_automatic_match(name):
    catalog = load_catalog()
    iid, _ = match_catalog(name, catalog['ingredients'], 'g')
    assert iid is None


def test_weighed_avocado_needs_mass_not_assumed_density():
    line = resolve_line({'name':'avocado','quantity':100,'unit':'ml'}, load_catalog(), None)
    assert line['grams'] is None and line['nutrition'] is None


def test_matched_catalog_allergen_survives_empty_model_flags():
    from app.dishes import apply_estimate
    catalog = load_catalog()
    line = resolve_line({'name':'tofu','quantity':100,'unit':'g','ingredient_id':'plant_firm_tofu_g'},catalog,None)
    apply_estimate(line,{'kcal_low':80,'kcal_high':90,'protein_g':8,'carbs_g':3,'fat_g':4},100,[])
    assert line['allergens'] == ['soy'] and line['allergen_basis'] == 'catalog'
