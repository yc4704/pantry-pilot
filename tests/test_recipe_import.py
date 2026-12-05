from pathlib import Path

from data_import.clean_recipes import parse_medline, parse_ingredient, parse_howtocook, capability_flags


def test_medline_preserves_real_source_serving_basis_and_time_range():
    html = Path('tests/fixtures/recipe_import/rice-with-chicken-and-vegetables.html').read_text(encoding='utf-8')
    row = parse_medline(html)
    assert row['title'] == 'Rice with Chicken and Vegetables'
    assert row['servings_count'] == 7
    assert row['nutrition']['basis'] == 'per_source_serving'
    assert row['nutrition']['kcal'] == 220
    assert row['nutrition']['protein_g'] == 17
    assert row['nutrition']['fat_g'] == 4.5
    assert row['time']['total']['min_minutes'] == 55
    assert row['time']['total']['max_minutes'] == 65
    assert len(row['ingredient_lines']) == 13
    assert row['ingredient_lines'][3]['raw'] == '3 cloves garlic, minced or 3/4 teaspoon garlic powder'
    assert 'alternative' in row['ingredient_lines'][3]['issues']


def test_quantities_keep_fractions_ranges_packages_and_missing_units():
    x = parse_ingredient('1 1/2 cups chopped onion')
    assert (x['quantity_min'], x['quantity_max'], x['unit']) == (1.5, 1.5, 'cup')
    x = parse_ingredient('1–2 tablespoons olive oil')
    assert (x['quantity_min'], x['quantity_max']) == (1, 2)
    assert 'quantity_range' in x['issues']
    x = parse_ingredient('2 cans (15 ounces each) beans')
    assert x['unit'] == 'can' and 'package_size_review' in x['issues']
    assert parse_ingredient('salt to taste')['quantity_min'] is None
    assert parse_ingredient('1 spinach')['unit'] is None
    assert parse_ingredient('2 large eggs')['unit'] == 'count'


def test_chinese_estimate_is_not_per_serving_nutrition():
    text = '# 测试菜的做法\n预估卡路里：400 大卡\n## 必备原料和工具\n- 豆腐\n- 油\n## 计算\n- 豆腐 200 克\n- 油 适量\n## 操作\n1. 加热。\n## 附加内容\n'
    x = parse_howtocook(text)
    assert x['source_energy_estimate']['kcal'] == 400
    assert x['source_energy_estimate']['basis'] == 'unspecified'
    assert x['nutrition'] is None and x['servings_count'] is None
    assert x['calculation_lines'][0]['quantity_min'] == 200
    assert x['calculation_lines'][0]['unit'] == 'g'
    assert x['calculation_lines'][1]['quantity_min'] is None


def test_serving_conflict_is_not_silently_resolved():
    html = '<h1>Soup</h1><div class="recipe-info">Number of Servings: 4</div><div class="mp-content"><h3>Ingredients</h3><ul><li>1 cup rice</li></ul></div><div class="mp-nutrition">8 servings per container Amount Per Serving Calories 100 Total Fat 1g Total Carbohydrate 20g Protein 2g</div>'
    row = parse_medline(html)
    assert row['servings_count'] is None
    assert 'serving_count_conflict' in row['issues']


def test_source_protein_milligrams_are_not_silently_treated_as_grams():
    html = Path('tests/fixtures/recipe_import/mango-shake.html').read_text(encoding='utf-8')
    row = parse_medline(html)
    assert row['nutrition']['protein_g'] is None
    assert 'Protein 5mg' in row['nutrition_label_text']


def test_template_is_not_a_recipe_and_cannot_pass_retrieval_gate():
    row = {'title':'示例菜','ingredient_lines':[{'raw':'米'}], 'calculation_lines':[], 'directions_text':'做饭',
           'issues':[], 'servings_count':None, 'nutrition':None}
    result = capability_flags(row, 'howtocook', ['template'])
    assert result['document_kind'] == 'template'
    assert not result['retrieval_ready'] and not result['planning_ready']


def test_mixed_unit_range_remains_flagged_and_nonpositive_amount_is_not_ready():
    x = parse_ingredient('米 100ml-200ml/人', 'zh')
    assert 'embedded_amount_review' in x['issues']
    assert 'nonpositive_quantity_review' in parse_ingredient('盐 0g', 'zh')['issues']


def test_compound_amount_and_footnote_are_not_silently_dropped():
    assert 'compound_amount_review' in parse_ingredient('1/4 cup plus 3 Tbsp honey, divided')['issues']
    assert 'footnote_review' in parse_ingredient('2 Tablespoons cream cheese*')['issues']
    assert parse_ingredient('1 and 1/2 cup milk')['quantity_min'] == 1.5


def test_range_of_servings_cannot_become_first_endpoint():
    row = parse_medline('<h1>Soup</h1><div class="recipe-info">Number of Servings: 4 to 6</div>')
    assert row['servings_count'] is None
    assert 'serving_range_review' in row['issues']


def test_chinese_conversion_notes_are_not_food_quantities():
    # Source calculation notes from braised pork hock and sweet-and-sour pork.
    row = parse_ingredient('1 汤匙 = 15ml', 'zh')
    assert 'food_name_unresolved' in row['issues']
    assert 'unit_conversion_note' in row['issues']
    record = {'title':'虎皮肘子','ingredient_lines':[{'raw':'肘子'}],
              'calculation_lines':[row], 'directions_text':'原文操作', 'servings_count':None, 'issues':[]}
    assert not capability_flags(record,'howtocook',['meat_dish'])['quantity_structure_ready']


def test_chinese_multiple_ingredients_never_silently_collapse_to_first():
    # Source pork-aspic line: preserve its original text and block auto-readiness.
    row = parse_ingredient('主料:猪皮 1kg、水 4kg', 'zh')
    assert 'multiple_amounts_review' in row['issues']
    assert row['raw'] == '主料:猪皮 1kg、水 4kg'


def test_fullwidth_parentheses_and_per_person_are_flagged():
    assert 'parenthetical_measure_review' in parse_ingredient('食用油 15ml（也可用 10ml）','zh')['issues']
    assert 'formula_or_per_person' in parse_ingredient('猪肉 100g/人','zh')['issues']
