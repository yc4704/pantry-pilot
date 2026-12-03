"""Reproduce reviewed quick meals. No model-generated source facts.

Chinese combinations require already-cooked rice. Authored assembly allowances
are distinct from published times; USDA estimates are distinct from source labels.
"""
import csv
import hashlib
import io
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KEYS = ('kcal', 'protein_g', 'carbs_g', 'fat_g')
PRICE = 'classroom scenario, not observed market price'
ITEMS = {
    'tuna_water_5oz_can': ('Tuna in water, one 5-oz can BEFORE draining; drain for recipe', 'count', 1.1, ['fish']),
    'egg_noodles_dry_oz': ('Egg noodles, dry', 'oz', .15, ['egg','wheat']),
    'cream_chicken_10_5oz_can': ('Condensed cream of chicken soup, 10.5-oz can; check label', 'count', 1.1, ['milk','wheat','soy']),
    'prepared_mustard_tbsp': ('Prepared mustard', 'tbsp', .06, []),
    'chicken_bouillon_tsp': ('Chicken bouillon; check label', 'tsp', .08, ['soy','wheat']),
    'scallion_count': ('小葱 / Scallion, medium stalk (15 g edible estimate)', 'count', .15, []),
    'carrot_grated_cup': ('Carrot, grated', 'cup', .45, []),
    'wholewheat_english_muffin': ('Whole-wheat English muffin, one whole muffin; check label', 'count', .5, ['wheat','milk','soy']),
    'potato_medium_count': ('Medium potato, about 5 x 2.5 inches (source size)', 'count', .45, []),
    'black_beans_drained_cup': ('Black beans, cooked/canned, drained and rinsed', 'cup', .65, []),
    'white_pepper_tsp': ('白胡椒粉 / Ground white pepper', 'tsp', .1, []),
    'dry_sherry_tbsp': ('Dry sherry (explicit source alternative to Shaoxing wine)', 'tbsp', .12, []),
    'oyster_sauce_tbsp': ('蚝油 / Oyster sauce; check label', 'tbsp', .12, ['shellfish','soy','wheat']),
    'broccoli_head': ('西兰花 / Broccoli, one head; source does not specify mass', 'count', 1.6, []),
    'ginger_minced_tsp': ('鲜姜末 / Fresh ginger, minced', 'tsp', .06, []),
    'flour_tortilla_10in': ('Flour tortilla, 10-inch; check label', 'count', .35, ['wheat','soy']),
    'refried_beans_fatfree_cup': ('Fat-free refried beans, prepared; check label', 'cup', .65, []),
    'tomato_medium_count': ('Tomato, medium, one whole (selected size)', 'count', .55, []),
}
SPECS = {
    'breakfast-burritos': ([('egg',4),('skim_milk',.25),('vegetable_oil',1),('flour_tortilla_10in',4),
        ('refried_beans_fatfree_cup',1),('cheddar',2),('tomato_medium_count',1)],
        ['For this explicitly unseasoned variant, omit the source salt, pepper and chili powder to taste; no guessed amounts are added.',
         'Beat eggs with milk and scramble in the measured oil until set. Warm tortillas and beans separately.',
         'Divide beans, eggs, cheddar and chopped tomato among four tortillas, roll, and cut each in half. The batch makes eight source half-burrito portions.'],
        'App-selected unseasoned variant: omit all three unquantified to-taste seasonings; choose nonfat milk and one medium tomato. Measured skillet oil retained. Original macro label is an estimate, not an exact analysis of this variant.',
        {'min':2,'max':3,'preferred':2.5,'note':'One source portion is HALF a burrito / 121 g. Preferred 1.25 whole burritos / 303 g; cap 1.5 burritos / 363 g, with 1.5 eggs.'}),
    'stovetop-tuna-casserole': ([('egg_noodles_dry_oz',8),('peas_frozen',2),('tuna_water_5oz_can',1),
        ('cream_chicken_10_5oz_can',1),('skim_milk',1/3),('prepared_mustard_tbsp',1),('chicken_bouillon_tsp',1),('onion_powder',.5),('black_pepper',.125)],
        ['Cook noodles according to the package, adding peas for the final three minutes; drain.',
         'Mix the remaining ingredients into the noodles and heat gently, stirring until hot.'],
        'Nonfat milk selected. Can sizes are unopened purchase units, not drained edible weights. Noodle cooking water is discarded.',
        {'min':2.25,'max':3,'preferred':2.5,'note':'Source cup is 155 g; 2.5 portions = 388 g, cap 465 g / 3.43 oz dry noodles. Source batch has 7 cups.'}),
    'tuna-veggie-melt': ([('tuna_water_5oz_can',1),('celery_chopped',.25),('scallion_count',1),('carrot_grated_cup',.5),
        ('mayonnaise',1/16),('black_pepper',.25),('wholewheat_english_muffin',3),('cheddar',2)],
        ['Combine drained tuna, chopped vegetables, mayonnaise and pepper.',
         'Split the muffins, distribute the mixture and cheese over the halves, then broil until melted, about three minutes.'],
        'Three whole muffins = six halves. Use 2 oz cheddar from the source equivalent, not 0.5 oz. One tuna can is 5 oz before draining.',
        {'min':1.5,'max':2,'preferred':2,'note':'1 source portion = one whole muffin / 174 g. Cap at two muffins / 348 g, 600 kcal.'}),
    'southwestern-stuffed-potatoes': ([('potato_medium_count',2),('black_beans_drained_cup',1),('salsa',.75),('corn',1),('cheddar',2)],
        ['Scrub and pierce potatoes. Microwave five minutes, turn, and cook another three to five minutes until tender.',
         'Heat beans, salsa and frozen corn in a microwave-safe bowl for two to three minutes. Split potatoes and distribute filling and cheddar.'],
        'Frozen corn and cheddar selected. Cheese 1/2 cup = 2 oz uses the explicit grated-cheddar equivalence in the reviewed tuna recipe. Optional meat/toppings excluded.',
        {'min':2,'max':2.5,'preferred':2,'note':'1 source portion = half a filled potato / 250 g. Preferred one potato / 500 g; maximum 1.25 potatoes / 625 g.'}),
}


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n',encoding='utf-8')


def reference():
    dest=ROOT/'data/usda_quick_reference.json'
    archive=ROOT/'data_import/raw/usda/sr_legacy_2018_04.zip'
    ids={168878,169655,170005,170457,170933,171016,171287,172336,175112,173468}
    if not archive.exists():
        return {r['fdc_id']:r for r in json.loads(dest.read_text(encoding='utf-8'))['foods']}
    with zipfile.ZipFile(archive) as z:
        def table(name):
            return csv.DictReader(io.TextIOWrapper(z.open(next(n for n in z.namelist() if n.endswith('/'+name))),encoding='utf-8'))
        foods={int(r['fdc_id']):{'fdc_id':int(r['fdc_id']),'description':r['description'],'per_100g':{},'portions':[]}
               for r in table('food.csv') if int(r['fdc_id']) in ids}
        mapping={'1008':'kcal','1003':'protein_g','1005':'carbs_g','1004':'fat_g'}
        for r in table('food_nutrient.csv'):
            if int(r['fdc_id']) in ids and r['nutrient_id'] in mapping:
                foods[int(r['fdc_id'])]['per_100g'][mapping[r['nutrient_id']]]=float(r['amount'])
        for r in table('food_portion.csv'):
            if int(r['fdc_id']) in ids:
                foods[int(r['fdc_id'])]['portions'].append({k:r[k] for k in ('amount','modifier','gram_weight')})
    assert all(set(r['per_100g'])==set(KEYS) for r in foods.values())
    write(dest,{'source_url':'https://fdc.nal.usda.gov/download-datasets/','release':'SR Legacy April 2018',
                'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'foods':list(foods.values())})
    return foods


def main():
    src={r['id']:r for r in map(json.loads,(ROOT/'data_import/cleaned/recipes.jsonl').read_text(encoding='utf-8').splitlines())}
    facts={r['key']:r for r in json.loads((ROOT/'data_import/cleaned/quick_source_facts.json').read_text(encoding='utf-8'))}
    existing=json.loads((ROOT/'data/ingredients.json').read_text(encoding='utf-8'))
    existing.update(json.loads((ROOT/'data/reviewed_supplement.json').read_text(encoding='utf-8'))['ingredients'])
    added={k:{'name':v[0],'unit':v[1],'price_per_unit':v[2],'allergens':v[3],'price_basis':PRICE,
              'identity_review':'Reviewed source state/unit; packaged products still need label checks.'} for k,v in ITEMS.items()}
    ingredients=existing | added
    refs=reference(); recipes=[]; reviews=[]; rules={}
    def rows(items):
        return [{'ingredient_id':k,'quantity':q,'unit':ingredients[k]['unit']} for k,q in items]
    def base(rid,title,url,sha,servings,minutes,items,notes):
        return {'id':rid,'title':title,'source_url':url,'source_sha256':sha,'source_servings':servings,
                'minutes':minutes,'meal_types':['lunch','dinner'],'cuisine':'general','ingredients':rows(items),
                'allergens':sorted({a for k,_ in items for a in ingredients[k]['allergens']}),
                'quantities_complete':True,'data_notes':notes,'price_status':'scenario_only','review_status':'reviewed_quick_meal'}
    def review(recipe,language,raw,source_id):
        reviews.append({'id':source_id,'title':recipe['title'],'language':language,'source_url':recipe['source_url'],
                        'source_sha256':recipe['source_sha256'],'decision':'accepted_quick_meal','production_ids':[recipe['id']],
                        'planning_ids':[recipe['id']],'review_notes':recipe['data_notes']+' '+recipe['time_basis'], 'raw_ingredients':raw})
    for short,(items,steps,notes,rule) in SPECS.items():
        r=src['medlineplus:'+short]
        raw=ROOT/'data_import/raw'/r['provenance']['file']
        assert hashlib.sha256(raw.read_bytes()).hexdigest()==r['provenance']['sha256']
        recipe=base(r['id'],r['title'],r['provenance']['url'],r['provenance']['sha256'],r['servings_count'],
                    r['time']['total']['max_minutes'],items,notes)
        recipe.update(source_serving_size=r['source_serving_size'],instructions=steps,
                      nutrition_per_serving={k:r['nutrition'][k] for k in KEYS},
                      nutrition_basis='MedlinePlus published per-source-serving estimate; selected variants and label rounding remain approximate.',
                      time_basis='Published prep + cooking total; package/microwave performance may vary.')
        if short=='breakfast-burritos':
            recipe['meal_types']=['breakfast']
        recipes.append(recipe); rules[recipe['id']]=rule
        review(recipe,'en',[i['raw'] for i in r['ingredient_lines']],r['id'])

    # Tomato-egg: source batch for two, plus 400g already-cooked rice. Choose
    # medium scallion, large eggs, canola oil and dry sherry explicitly.
    f=facts['tomato-egg']
    items=[('tomato_raw_g',500),('scallion_count',1),('egg',4),('salt',.75),('white_pepper_tsp',.25),
           ('sesame_oil',1/6),('dry_sherry_tbsp',1/3),('vegetable_oil',9),('sugar',2),('water',.25),('rice_cooked_g',400)]
    mappings={'tomato_raw_g':(170457,1),'scallion_count':(170005,15),'egg':(171287,50),'salt':(173468,6),
              'white_pepper_tsp':(170933,2.4),'sesame_oil':(171016,13.6),'dry_sherry_tbsp':(175112,29.5/2),
              'vegetable_oil':(172336,14/3),'sugar':(169655,4.2),'rice_cooked_g':(168878,1)}
    evidence=[{'ingredient_id':k,'quantity':q,'fdc_id':mappings[k][0],'grams_per_unit':mappings[k][1]} for k,q in items if k!='water']
    nutrition={k:round(sum(e['quantity']*e['grams_per_unit']*refs[e['fdc_id']]['per_100g'][k]/100 for e in evidence)/2,3) for k in KEYS}
    recipe=base('cn-tomato-egg-quick-rice','番茄炒蛋饭 / Tomato egg with ready-cooked rice',f['url'],f['sha256'],2,15,items,
        'App rice combination: original two-serving stir-fry plus 200 g already-cooked rice per person. Fix large eggs, medium scallion, canola oil, dry sherry alternative and lower water amount. Nutrition recomputed; source label not used. No raw-rice cooking included.')
    recipe.update(cuisine='Chinese 中式',source_serving_size='Half stir-fry batch + 200 g cooked rice',
        nutrition_per_serving=nutrition,nutrition_evidence=evidence,
        nutrition_basis='USDA SR Legacy ingredient estimates; total divided by 2. Water has zero macros; no cooking-retention adjustment. Dry sherry selected instead of Shaoxing wine. Oil conversion uses 14 g per tbsp / 3 tsp.',
        time_basis='Source total 10 min + authored 5 min rice reheating/assembly allowance, using already-cooked rice. Not timed in a home kitchen.',
        instructions=['按本页整批食材准备两份；米饭必须已熟，份量倍数按每人计算。鸡蛋打散，番茄切块，小葱切细。',
                      '用总油量的三分之二炒熟鸡蛋后盛出；余油炒番茄和葱，加入糖、盐、水及调味料。',
                      '鸡蛋回锅，与番茄炒至熟透、汁稍浓；配每人 200 g 已熟米饭。该时间不包括从生米煮饭。'])
    recipes.append(recipe);rules[recipe['id']]={'min':.75,'max':1,'preferred':1,'family':'rice-egg-plate','note':'One portion = 2 eggs, 250 g tomatoes and 200 g cooked rice. Do not inflate to meet protein targets.'}
    review(recipe,'en',f['facts']['recipeIngredient'],'woksoflife:tomato-egg')

    # Chicken: 1.5 source servings per defined meal, not a new published yield.
    f=facts['chicken-broccoli']; factor=1.5/4
    batch=[('chicken_breast_raw',1),('dry_sherry_tbsp',3),('salt',.75),('cornstarch',4),('oyster_sauce_tbsp',3),
           ('soy_sauce',.5),('chicken_broth',.25),('sugar',3),('broccoli_head',1),('vegetable_oil',6),('garlic_clove',4),('ginger_minced_tsp',1),('water',1/3)]
    items=[(k,q*factor) for k,q in batch]+[('rice_cooked_g',250)]
    source_nutrition=dict(zip(KEYS,[246,25,10,9.8]))
    nutrition={k:round(source_nutrition[k]*1.5+refs[168878]['per_100g'][k]*2.5,3) for k in KEYS}
    recipe=base('cn-chicken-broccoli-quick-rice','西兰花鸡肉饭 / Chicken broccoli with ready-cooked rice',f['url'],f['sha256'],1,30,items,
        'App meal = 1.5 of four original stir-fry servings + 250 g already-cooked rice. Select chicken breast, vegetable oil (no peanut oil), dry sherry and regular soy sauce alternatives. Broccoli remains measured by head, not guessed grams. Includes steaming water from instructions.')
    recipe.update(cuisine='Chinese 中式 (Chinese-American)',source_serving_size='1.5 source stir-fry servings + 250 g cooked rice',
        nutrition_per_serving=nutrition,source_component_nutrition=source_nutrition,source_component_servings=1.5,
        nutrition_evidence=[{'ingredient_id':'rice_cooked_g','fdc_id':168878,'quantity':250,'grams_per_unit':1}],
        nutrition_basis='Published stir-fry label x 1.5 + USDA cooked-rice estimate. Approximate source label across stated alternatives; not recomputed from broccoli head weight.',
        time_basis='Source total 25 min (includes concurrent 10-min marinade) + authored 5 min rice reheating/assembly, using already-cooked rice. Not timed in a home kitchen.',
        instructions=['本页食材是一份组合餐，约 170 g 生鸡胸肉、3/8 颗西兰花和 250 g 已熟米饭。按本页用量，不再套用来源整批数量。',
                      '鸡肉切薄片，用本页料酒替代品的三分之一、盐的三分之二和淀粉的四分之一腌 10 分钟；同时切蔬菜并将其余调味料调成汁。',
                      '用本页水量蒸炒西兰花至嫩后盛出。加入食用油炒鸡肉，加入蒜姜，再倒回西兰花及料汁；翻炒至鸡肉熟透、汁浓，搭配已熟米饭。'])
    recipes.append(recipe);rules[recipe['id']]={'min':.75,'max':1,'preferred':1,'family':'chicken-broccoli-rice','note':'At 1 portion: about 170 g raw chicken, 3/8 head broccoli and 250 g cooked rice. No raw-rice preparation included.'}
    review(recipe,'en',f['facts']['recipeIngredient'],'omnivore:chicken-broccoli')

    for rid,item in added.items():
        item['source_url']=next(r['source_url'] for r in recipes if any(i['ingredient_id']==rid for i in r['ingredients']))
    write(ROOT/'data/quick_supplement.json',{'catalog_revision':'quick-meals-2026-12-03','ingredients':added,'recipes':recipes,
        'reviewed_sources':reviews,'meal_quality_rules':rules,
        'food_identity_groups':[['potato_raw','potato_boiled_diced','potato_medium_count'],
            ['carrot_small','carrot_grated_cup'],['green_onion_diced','scallion_count'],['ground_ginger','ginger_minced_tsp'],
            ['broccoli_chopped','broccoli_head'],
            ['dry_mustard','prepared_mustard_tbsp'],
            ['chicken_breast_raw','chicken_cooked_diced','chicken_broth','cream_chicken_10_5oz_can','chicken_bouillon_tsp'],
            ['tomato_raw_g','tomato_diced','tomato_large','tomatoes_diced_canned','tomatoes_stewed_canned','tomato_sauce','tomato_medium_count','salsa','marinara_g','pasta_sauce_cup']]})
    print(f'Generated {len(recipes)} quick meals; original sources and existing records preserved.')


if __name__=='__main__':
    main()
