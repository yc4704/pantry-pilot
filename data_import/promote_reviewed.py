"""Explicit, reproducible review overlay. Raw imports are never rewritten.

Quantities below are transcriptions/explicit source alternatives, not LLM output.
Prices are authored classroom scenarios. Nutrition estimates retain provenance.
"""
import copy
import csv
import hashlib
import io
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KEYS = ('kcal', 'protein_g', 'carbs_g', 'fat_g')
PRICE = 'classroom scenario, not observed market price'

# New canonical ingredient identities. Preserve source units and food state.
# name, unit, illustrative USD/unit, listed allergens
ITEMS = {
 'strawberry_sliced': ('Strawberries, sliced', 'cup', 1.4, []),
 'granola_lowfat': ('Low-fat granola; check package allergens', 'cup', 1.0, ['wheat','tree_nut','soy']),
 'blueberries_fresh': ('Blueberries, fresh', 'cup', 1.8, []),
 'celery_chopped': ('Celery, chopped', 'cup', .45, []),
 'tomato_diced': ('Tomato, raw diced', 'cup', .8, []),
 'peas_frozen': ('Peas, frozen', 'cup', .55, []),
 'carrot_small': ('Carrot, small', 'count', .2, []),
 'rice_dry_cup': ('White rice, uncooked', 'cup', .55, []),
 'sirloin_raw': ('Lean sirloin steak, raw', 'lb', 8, []),
 'garlic_clove': ('Garlic clove', 'count', .07, []),
 'vinegar': ('Vinegar', 'tsp', .015, []),
 'onion_large': ('Onion, large', 'count', .9, []),
 'tomato_large': ('Tomato, large', 'count', .9, []),
 'potato_boiled_diced': ('Potatoes, already boiled and diced', 'cup', .5, []),
 'wholewheat_spaghetti': ('Whole-wheat spaghetti, dry', 'oz', .16, ['wheat']),
 'olive_oil': ('Olive oil', 'tbsp', .18, []),
 'basil_fresh': ('Fresh basil leaves', 'cup', .8, []),
 'mozzarella_partskim': ('Part-skim mozzarella', 'oz', .3, ['milk']),
 'black_olive': ('Black olive, pitted', 'count', .04, []),
 'wheat_flour': ('Whole-wheat flour', 'cup', .45, ['wheat']),
 'quick_oats': ('Quick-cooking oats, dry', 'cup', .65, []),
 'baking_powder': ('Baking powder', 'tsp', .04, []),
 'pecans': ('Unsalted pecans, chopped', 'cup', 3, ['tree_nut']),
 'skim_milk': ('Fat-free skim milk', 'cup', .35, ['milk']),
 'blackberries': ('Blackberries, fresh', 'cup', 2, []),
 'powdered_sugar': ('Powdered sugar', 'tsp', .02, []),
 'pineapple_juice': ('Pineapple juice', 'cup', .5, []),
 'spinach_fresh': ('Spinach, fresh leaves', 'cup', .3, []),
 'parsnip_raw': ('Parsnips, raw', 'lb', 2, []),
 'potato_raw': ('Potatoes, raw', 'lb', .8, []),
 'salmon_raw': ('Salmon, raw fillet', 'oz', .6, ['fish']),
 'salsa': ('Tomato salsa, no added cheese', 'cup', .8, []),
 'chicken_broth': ('Reduced-sodium chicken broth; check package', 'cup', .45, ['soy','wheat']),
 'steel_oats': ('Steel-cut oats, uncooked', 'cup', .6, []),
 'cheddar_reduced_shredded': ('Reduced-fat cheddar, shredded', 'cup', 1.2, ['milk']),
 'green_onion_diced': ('Green onion, diced', 'cup', .45, []),
 'soy_sauce': ('Soy sauce', 'tbsp', .08, ['soy','wheat']),
 'rice_vinegar': ('Rice vinegar', 'tbsp', .06, []),
 'chicken_cooked_diced': ('Chicken breast, already cooked and diced', 'cup', 1.8, []),
 'sesame_seeds': ('Sesame seeds', 'tbsp', .15, ['sesame']),
 'honey': ('Honey', 'tbsp', .12, []),
 'powdered_milk': ('Powdered milk', 'cup', .8, ['milk']),
 'sunflower_seeds': ('Sunflower seeds, hulled', 'cup', 1.2, []),
 'raisins': ('Raisins', 'cup', 1, []),
 'zucchini_medium': ('Zucchini, medium', 'count', .7, []),
 'pasta_sauce_cup': ('Tomato pasta sauce; check package', 'cup', .75, ['milk','soy']),
 'mozzarella_shredded': ('Mozzarella, shredded', 'cup', 1.3, ['milk']),
 'parmesan_tbsp': ('Parmesan, grated (volume)', 'tbsp', .12, ['milk']),
 'mayonnaise': ('Regular mayonnaise; check package', 'cup', .8, ['egg','soy']),
 'buttermilk_lowfat': ('Low-fat buttermilk', 'cup', .4, ['milk']),
 'parsley_dry': ('Dried parsley', 'tsp', .06, []),
 'cauliflower_raw_g': ('花菜 / Cauliflower, raw edible florets', 'g', .004, []),
 'tomato_raw_g': ('西红柿 / Tomato, raw edible portion', 'g', .003, []),
 'sugar_g': ('白砂糖 / Granulated sugar', 'g', .002, []),
 'canola_ml': ('菜籽油 / Canola oil', 'ml', .006, []),
 'salt_g': ('盐 / Salt', 'g', .001, []),
 'water_ml': ('Water (tap)', 'ml', 0, []),
 'rice_cooked_g': ('熟米饭 / White rice, already cooked', 'g', .002, []),
 'egg_hardboiled': ('水煮蛋 / Large hard-boiled egg, peeled', 'count', .25, ['egg']),
 'pasta_dry_g': ('意面 / Pasta, dry enriched', 'g', .004, ['wheat']),
 'beef_85_raw_g': ('牛肉末 / Ground beef, 85% lean, raw', 'g', .01, []),
 'onion_raw_g': ('洋葱 / Onion, raw', 'g', .002, []),
 'marinara_g': ('Marinara pasta sauce (generic estimate; check label)', 'g', .004, ['milk','soy']),
}

# rows are (canonical ingredient ID, amount in that ingredient's canonical unit).
# US cooking measures only: cup=16 tbsp=48 tsp; mass/count never guessed.
SPECS = {
 'any-berry-sauce': ([], [('water',.25),('cornstarch',3),('sugar',16),('mixed_berries',4)], 'Mixed berries selected. Sauce only; not a meal.'),
 'berry-blast-off': (['breakfast'], [('strawberry_sliced',1),('granola_lowfat',1),('blueberries_fresh',1),('lowfat_yogurt',1)], 'Blueberries selected from fruit alternatives. Granola package allergens must be checked.'),
 'quick-beef-casserole': (['lunch','dinner'], [('ground_beef',.5),('onion_chopped',1),('celery_chopped',1),('bell_pepper_chopped',1),('tomato_diced',3.5),('salt',.25),('black_pepper',.5),('paprika',.25),('peas_frozen',1),('carrot_small',2),('rice_dry_cup',1),('water',1.5)], 'Raw rice preserved; do not substitute cooked rice in shopping calculations.'),
 'stir-fried-beef-and-potatoes': (['lunch','dinner'], [('sirloin_raw',1.5),('vegetable_oil',2),('garlic_clove',1),('vinegar',1),('salt',.125),('black_pepper',.125),('onion_large',2),('tomato_large',1),('potato_boiled_diced',3)], 'Potatoes are already boiled in source. Pantry and shopping amounts use prepared-state potatoes.'),
 'pasta-caprese': (['lunch','dinner'], [('wholewheat_spaghetti',8),('olive_oil',1),('tomato_large',4),('basil_fresh',.25),('mozzarella_partskim',3),('black_olive',8)], 'Olives are eight individual olives, not eight ounces. Cooking water is discarded; reserve water as directed.'),
 'oatmeal-pecan-waffles-or-pancakes': (['breakfast'], [('wheat_flour',1),('quick_oats',.5),('baking_powder',2),('sugar',1),('pecans',.25),('egg',2),('skim_milk',1.5),('vegetable_oil',3),('strawberry_sliced',2),('blackberries',1),('blueberries_fresh',1),('powdered_sugar',1)], 'Waffle method and fresh berries selected. Source count is 4 servings, not 4 whole batches.'),
 'green-pineapple-power-smoothie': ([], [('orange_juice',1),('pineapple_juice',.5),('lowfat_yogurt',.5),('banana',1),('spinach_fresh',2),('ice_crushed',2)], 'Plain low-fat yogurt selected; beverage component, not a standalone meal.'),
 'mashed-parsnips-and-potatoes': ([], [('parsnip_raw',.5),('potato_raw',1),('lowfat_yogurt',.5),('salt',.5),('black_pepper',.25),('garlic_powder',.5),('butter',3)], 'Yogurt and butter variants selected. Side dish; drained cooking water is a process aid.'),
 'oven-baked-salmon': ([], [('vegetable_oil',3),('salmon_raw',16),('salt',.25),('black_pepper',.25)], '16 oz selected explicitly from source 12–16 oz range. Label is approximate for source alternatives. Protein component.'),
 'salsa-chicken': ([], [('chicken_breast_raw',2),('salsa',2)], 'Breast and red salsa selected. Source permits dark/light meat; label remains approximate. Slow cooker HIGH 4-hour branch selected.'),
 'savory-oatmeal': (['breakfast'], [('lowfat_milk',.5),('chicken_broth',1.5),('steel_oats',.5),('cheddar_reduced_shredded',1/3),('green_onion_diced',.25),('tomato_diced',.5)], 'Low-fat milk branch selected. Broth package allergens must be checked.'),
 'sesame-noodles-with-broccoli-and-chicken': (['lunch','dinner'], [('wholewheat_spaghetti',8),('sugar',6),('soy_sauce',3),('rice_vinegar',2),('vegetable_oil',12),('garlic_clove',3),('broccoli_chopped',1.5),('chicken_cooked_diced',1.5),('sesame_seeds',1)], 'Fresh garlic and broccoli selected; chicken is already cooked, not raw weight.'),
 'skillet-granola': (['breakfast'], [('vegetable_oil',16),('honey',3),('powdered_milk',.25),('vanilla',1),('rolled_oats',4),('sunflower_seeds',.5),('raisins',1)], 'Honey selected; source footnote excludes honey for infants. Adult student target. Dry cereal breakfast; source serving is 1/3 cup (52g).'),
 'tofu-banana-pudding': ([], [('silken_tofu',16),('banana',3),('sugar',6),('vanilla',1)], 'Silken tofu retained; 2 bananas blended plus 1 sliced equals 3 total. Dessert component.'),
 'zucchini-pizza-boats': ([], [('zucchini_medium',2),('pasta_sauce_cup',.5),('mozzarella_shredded',.5),('parmesan_tbsp',2)], 'Two medium zucchini selected, not three small. Side dish; sauce label allergens need checking.'),
 'ranch-dressing': ([], [('mayonnaise',.25),('buttermilk_lowfat',.5),('parsley_dry',1),('garlic_powder',1),('onion_powder',.5),('salt',.25),('black_pepper',.25)], 'Regular mayonnaise selected. Each salt and pepper is 1/4 tsp (not a shared 1/4 tsp). Condiment only.'),
}
ITEMS['paprika'] = ('Paprika','tsp',.08,[])
ITEMS['ice_crushed'] = ('Ice, crushed','cup',0,[])

# Exclusions are food-family based even when inventory forms/units differ.
FOOD_GROUPS = [
 ['ground_beef','beef_85_raw_g','sirloin_raw'], ['sugar','sugar_g','powdered_sugar','brown_sugar'],
 ['salt','salt_g'], ['garlic_clove','garlic_powder'],
 ['onion_chopped','onion_medium','onion_large','onion_raw_g','onion_powder'],
 ['egg','egg_hardboiled'], ['rolled_oats','quick_oats','steel_oats'],
 ['lowfat_milk','skim_milk','powdered_milk'], ['blueberries_frozen','blueberries_fresh'],
 ['potato_raw','potato_boiled_diced'], ['parmesan','parmesan_tbsp'],
 ['tomato_raw_g','tomato_diced','tomato_large','tomatoes_diced_canned','tomatoes_stewed_canned','tomato_sauce'],
 ['spaghetti_dry','pasta_dry_g','wholewheat_spaghetti','macaroni_dry'],
 ['chicken_breast_raw','chicken_cooked_diced'], ['soy_sauce','soy_sauce_low_sodium'],
 ['mozzarella_partskim','mozzarella_shredded'], ['cheddar','cheddar_reduced_shredded'],
 ['water','water_ml','ice_crushed'], ['flour','wheat_flour'],
]

COMBINATION_STEPS = {
 'cn-cauliflower-rice-egg': [
  '以下食材表为一份组合餐：花菜配菜为原配方的一半；米饭与水煮蛋按本页用量另配。',
  '花菜洗净切小朵，蒜切片。花菜用另备的沸水焯2–3分钟，捞出沥干；焯水不计入可食用量。',
  '热锅加入本页列出的菜籽油，炒香蒜片，加入花菜翻炒约2分钟。',
  '加入本页列出的盐和饮用水，盖锅焖约1分钟，开盖翻匀。',
  '配本页列出的已煮熟米饭与已熟去壳水煮蛋。不要再次套用原网页的整批油盐数量。'],
 'cn-tomato-rice-egg': [
  '本页是一人组合餐，西红柿配菜用原方的一半；按本页食材表取量。',
  '西红柿洗净，用开水烫约30秒后去皮去蒂切块，分层撒入本页列出的糖，冷藏约10分钟。',
  '西红柿作为冷配菜，与本页列出的已熟米饭、已熟去壳水煮蛋分别装盘。'],
 'salmon-potato-plate': [
  'Use this ingredient list for one combined meal: one source salmon serving, two source mashed-vegetable servings, plus prepared rice.',
  'Heat oven to 450°F. Put salmon skin-side down on foil. Use the listed vegetable oil and allocate one quarter of each 1/4-tsp source salt/pepper amount to salmon; the remaining listed salt/pepper belongs to the mash.',
  'Bake salmon 10–15 minutes depending on thickness, until the center reaches the source-specified 145°F.',
  'Wash, peel if needed and cut parsnips and potatoes. Cover with separate cooking water, simmer 15–20 minutes until soft, then drain and mash.',
  'Mix mash with listed yogurt, garlic powder, butter and remaining salt/pepper. Serve with the listed already-cooked rice.'],
 'salsa-chicken-rice': [
  'This one-meal list contains two source servings of salsa chicken, plus prepared rice. Use the listed chicken and salsa quantities, not the original 12-serving batch.',
  'Follow the source HIGH slow-cooker branch (4 hours). Use an appropriately sized appliance and check its minimum fill requirements; for a large cooker, cook the original batch and allocate two servings to this meal.',
  'Shred cooked chicken with forks and mix with salsa. Serve with the listed already-cooked rice. Full preparation time is unknown because rice preparation and appliance size vary.'],
 'zucchini-rice-egg': [
  'Use the listed quantities: two source zucchini servings plus prepared rice and hard-boiled eggs.',
  'Heat oven to 350°F. Halve zucchini lengthwise and scrape out the soft seedy center.',
  'Spoon the listed pasta sauce into the zucchini and top with the listed mozzarella and parmesan. Bake 25–30 minutes until tender and cheese is bubbly.',
  'Serve with the listed already-cooked rice and peeled hard-boiled eggs.'],
}

# Every excluded record gets a concrete source discrepancy rather than a generic queue flag.
BLOCKED_EN = {
 'baked-tilapia-with-tomatoes': 'Cooking spray and garnish quantities absent; fillet weights unspecified. Do not infer spray as zero.',
 'baked-tofu': 'Two alternative marinades flattened by importer; nutrition label does not identify marinade or absorbed/discarded amount.',
 'banana-oatmeal-bread': 'Pan greasing in directions has no quantity; omitted from ingredient list.',
 'bell-pepper-nachos': 'Cooked meat/beans/tofu alternatives have substantially different macros; source label variant unspecified.',
 'classic-macaroni-and-cheese': 'Spray used both in casserole dish and saute pan without amounts; cheese equivalence is 4 oz, not extra cheese.',
 'corn-pancakes': 'Directions require greasing griddle without an oil amount.',
 'crispy-parmesan-baked-fish': 'Unquantified cooking spray plus discarded milk and breading; retained fraction unknown.',
 'crunchy-chicken-nuggets': 'Cooking spray appears only in directions, unquantified; cereal type and sauce formulation also unspecified.',
 'favorite-pancakes-without-eggs': 'Separate griddle oil/spray has no quantity; batter oil is not the same allocation.',
 'fish-salad': 'Multiple fish/vegetable/dressing variants and cooking methods; label variant unresolved, frying oil unspecified.',
 'fruity-french-toast-casserole': 'Unquantified dish oil/spray; label time also omits 30-minute absorption wait. Two sugar entries belong to different stages.',
 'green-salad-with-peas': 'Generic salad dressing has no specified formulation/allergen identity; requires an actual label selection.',
 'jack-o-lanterns-pumpkin-pancakes': 'Unquantified griddle fat separate from batter oil; optional raisins affect source label basis.',
 'no-yeast-pizza-crust': 'Crust is not a complete pizza; dusting flour, sauce and toppings lack quantities.',
 'overnight-oats-for-one': 'Dash of spice unquantified and fruit/yogurt types unspecified; cannot claim exact full ingredient cost.',
 'peanut-butter-cereal-bars': 'Oil/spray for pan unquantified; do not treat it as included in peanut butter.',
 'pumpkin-breakfast-cookies': 'Greased baking sheet has no grease amount; nut type and allergen identity unresolved.',
 'pupusas-revueltas': 'Ingredients contain both pupusas and curtido; displayed directions omit curtido preparation, label coverage needs original contributor confirmation.',
 'raspberry-oatmeal-bars': 'Pan greasing quantity missing. Repeated flour/sugar/orange juice entries are separate crust/filling amounts, not duplicates.',
 'rice-bowl-southwestern-style': 'Meat/beans/tofu and salsa/cheese/sour-cream branches materially alter nutrients; source label branch unspecified.',
 'skillet-braised-chicken': 'One breast lacks weight and seasoning is unquantified; total 25 minutes verified, ingredient arithmetic incomplete.',
 'spaghetti-squash': 'Whole squash size and toppings unspecified; nested method steps duplicated by import. Not a standalone meal.',
 'sweet-potato-and-orange-muffins': 'Muffin-tin grease is required in directions without quantity.',
 'whole-wheat-blueberry-muffins': 'Additional muffin-cup oil/spray is not quantified; cannot assume batter oil covers it.',
}
BLOCKED_ZH = {
 '微波炉荷包蛋': '份数1、鸡蛋2个、水35ml、芝麻油3ml、盐0.8g已核对；仅凭80秒和扎破蛋黄不能验证所有设备的熟透程度，暂不发布该微波操作为可执行方案。',
 '咖喱肥牛': '份数2已核对；步骤补充油10–15ml，咖喱块品牌营养和肥牛部位脂肪比例未知，无法核实宏量营养。',
 '奥尔良风味烤鸡腿': '份数1；步骤额外盐5g，带骨鸡腿400g不等于可食肉重；腌料/蘸油吸收和豉油用量未知。',
 '姜葱捞鸡': '份数2；油35ml包含腌制5ml与葱姜油30ml；鸡腿400g含骨与否、盐焗粉配方、葱根重仍不明确。',
 '水煮牛肉': '份数2；配料表遗漏炒豆瓣油和最后泼油，两处都没有用量；不能把油量记为0。',
 '湖南家常红烧肉': '份数2；步骤另加干小米椒未列量，冰糖6颗无重量，香料去留与实际摄入不明。',
 '粉蒸肉': '份数3；步骤酱油/料酒/姜蒜/糖/米粉/土豆数量约为配料表2倍，但肉仍250g；原文存在比例冲突。',
 '蚂蚁上树': '份数2；80g粉丝明确干重，150g肉末、10ml油已核对；猪肉脂肪、豆瓣酱品牌营养和ml酱油换重未核实。',
 '凉粉': '份数1；步骤补水700g；白糖表中3ml而步骤5g冲突，刷油和泼油均未定量。',
 '可乐炒饭': '份数1；步骤2个煎蛋+1个焖蛋=3个一致；火腿20–100g范围过宽，多种品牌酱料与可乐变体营养未知。',
 '炒凉粉': '份数1；500g凉粉本身的淀粉水配比未知，十三香/豆瓣酱品牌标签缺失；不能套用干淀粉营养。',
 '炸酱面': '份数1；干挂面150g与鲜面250g为互斥分支；肉种/脂肪、菜码35g的构成及双酱品牌待定。',
 '老干妈拌面': '份数1已展开：面120g、老干妈15ml、酱油5ml；老干妈品种/密度和面条干湿状态未确认。',
 '蒸卤面': '份数2；步骤额外炒油和料酒都未给量；芹菜2根、葱10cm无可食重量，鲜面状态需核对。',
 '韭菜盒子': '份数2；表列香油10ml但步骤煎制用食用油未定量，和面水未定量，不能将两种油默认为相同。',
 '皮蛋豆腐': '份数1；豆腐1盒缺净重，皮蛋每个可食重和辣椒油品牌未知；花生/葱/香菜是可选分支。',
 '蒜蓉西兰花': '份数2；从步骤补齐食用油10ml、水30ml和焯水1000ml；蒜选3或4瓣可明确，仍缺蚝油品牌营养及ml换重。',
}


def write(path, payload):
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


def usda_reference():
    archive = ROOT/'data_import/raw/usda/sr_legacy_2018_04.zip'
    z = zipfile.ZipFile(archive)
    def table(name):
        return csv.DictReader(io.TextIOWrapper(z.open(next(n for n in z.namelist() if n.endswith('/'+name))), encoding='utf-8'))
    ids = {169986,169230,170457,169655,172336,168878,173424,169736,171192,171796,170000}
    records = {int(r['fdc_id']): {'description':r['description'], 'fdc_id':int(r['fdc_id']), 'per_100g':{}, 'portions':[]}
               for r in table('food.csv') if int(r['fdc_id']) in ids}
    mapping = {'1008':'kcal','1003':'protein_g','1005':'carbs_g','1004':'fat_g'}
    for row in table('food_nutrient.csv'):
        if int(row['fdc_id']) in ids and row['nutrient_id'] in mapping:
            records[int(row['fdc_id'])]['per_100g'][mapping[row['nutrient_id']]] = float(row['amount'])
    for row in table('food_portion.csv'):
        if int(row['fdc_id']) in ids:
            records[int(row['fdc_id'])]['portions'].append({k:row[k] for k in ('id','amount','modifier','gram_weight')})
    for r in records.values():
        assert set(r['per_100g']) == set(KEYS)
    write(ROOT/'data/usda_reviewed_reference.json', {'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),
         'source_url':'https://fdc.nal.usda.gov/download-datasets/', 'release':'SR Legacy April 2018', 'foods':list(records.values())})
    return records


def main():
    batch = json.loads((ROOT/'data_import/cleaned/next_review_batch.json').read_text(encoding='utf-8'))
    source = {r['id']:r for r in map(json.loads, (ROOT/'data_import/cleaned/recipes.jsonl').read_text(encoding='utf-8').splitlines())}
    ingredients = json.loads((ROOT/'data/ingredients.json').read_text(encoding='utf-8'))
    additions = {k:{'name':v[0], 'unit':v[1], 'price_per_unit':v[2], 'price_basis':PRICE, 'allergens':v[3],
                    'source_url':'', 'identity_review':'explicit food identity and source state; packaged allergens require label check'} for k,v in ITEMS.items()}
    ingredients.update(additions)
    recipes, reviews = [], []
    refs = usda_reference()

    def rows(items):
        return [{'ingredient_id':k,'quantity':q,'unit':ingredients[k]['unit']} for k,q in items]

    def allergens(items):
        return sorted({a for k,q in items for a in ingredients[k]['allergens']})

    def base(r, items, notes, meal_types):
        raw = ROOT/'data_import/raw'/r['provenance']['file']
        assert hashlib.sha256(raw.read_bytes()).hexdigest() == r['provenance']['sha256']
        for key,q in items:
            assert q>0
            if key in additions and not additions[key]['source_url']:
                additions[key]['source_url'] = r['provenance']['url']
        return {'id':r['id'], 'title':r['title'], 'source_url':r['provenance']['url'],
            'source_sha256':r['provenance']['sha256'], 'source_record_id':r['id'],
            'source_servings':r.get('servings_count') or r.get('servings_count_candidate'),
            'minutes':None, 'cuisine':'general', 'meal_types':meal_types, 'ingredients':rows(items),
            'allergens':allergens(items), 'quantities_complete':True, 'data_notes':notes,
            'review_status':'reviewed_source_estimate', 'price_status':'scenario_only'}

    for short,(slots,items,notes) in SPECS.items():
        r=source['medlineplus:'+short]
        recipe=base(r,items,notes,slots)
        recipe.update(minutes=r['time']['total']['max_minutes'],
                      source_serving_size=r['source_serving_size'],
                      nutrition_per_serving={k:r['nutrition'][k] for k in KEYS},
                      nutrition_basis='MedlinePlus published per-serving label; not independently recomputed. Source variants and rounding introduce uncertainty.',
                      instructions=list(dict.fromkeys(r['directions'])))
        if short=='salsa-chicken': recipe['minutes']=245
        recipes.append(recipe)

    # Per-food coefficients from USDA edible-portion records, never from recipe-level estimated kcal.
    oil_portion = next(p for p in refs[172336]['portions'] if p['modifier']=='cup')
    garlic_portion = next(p for p in refs[169230]['portions'] if p['modifier']=='clove')
    egg_portion = next(p for p in refs[173424]['portions'] if p['modifier']=='large')
    grams = {'cauliflower_raw_g':(169986,1), 'garlic_clove':(169230,float(garlic_portion['gram_weight'])),
        'tomato_raw_g':(170457,1), 'sugar_g':(169655,1), 'canola_ml':(172336,float(oil_portion['gram_weight'])/236.5882365),
        'rice_cooked_g':(168878,1), 'egg_hardboiled':(173424,float(egg_portion['gram_weight'])),
        'pasta_dry_g':(169736,1), 'beef_85_raw_g':(171796,1), 'onion_raw_g':(170000,1), 'marinara_g':(171192,1)}
    def nutrients(items, servings):
        total = dict.fromkeys(KEYS,0.0)
        evidence=[]
        for key,q in items:
            if key in ('salt_g','water_ml'): continue  # only these four macros; sodium is NOT assessed
            fid,g = grams[key]
            for n in KEYS: total[n] += refs[fid]['per_100g'][n]*q*g/100/servings
            evidence.append({'ingredient_id':key,'fdc_id':fid,'grams_per_unit':g,'quantity':q})
        return {k:round(v,3) for k,v in total.items()}, evidence

    cn_specs = [
      ('清炒花菜', 2, [('cauliflower_raw_g',300),('garlic_clove',3),('salt_g',3),('canola_ml',15),('water_ml',50)], [],
       'Source 2-person side dish. Choose 300g edible florets, 3 cloves from 2–3 range and canola as cooking oil. Blanching water is discarded. USDA raw-ingredient sum assumes all cooking oil consumed; nutrient losses not modeled.'),
      ('糖拌西红柿',2,[('tomato_raw_g',200),('sugar_g',20)],[],
       'Source states two 100g tomatoes, 2 people. Uses 200g edible tomato as approximate source weight; peeling loss is not measured. Dessert side, not a whole meal.'),
      ('意式肉酱面',2,[('pasta_dry_g',180),('beef_85_raw_g',80),('onion_raw_g',150),('marinara_g',300),('canola_ml',10)],['lunch','dinner'],
       'Explicit app variant: source unspecified mince is fixed to 85% lean beef; oil is 10ml from source 10–15ml range; generic USDA marinara is an estimate, not a verified brand label. Italian cuisine despite Chinese-language source. Source 2-person batch retained.'),
    ]
    for name,yield_count,items,slots,notes in cn_specs:
        r=next(source[b['id']] for b in batch if source[b['id']]['title']==name+'的做法')
        rec=base(r,items,notes,slots)
        rec['source_servings']=yield_count
        rec['cuisine']='Italian 意式' if name=='意式肉酱面' else 'Chinese 中式 家常'
        rec['nutrition_per_serving'],rec['nutrition_evidence']=nutrients(items,yield_count)
        rec['nutrition_basis']='USDA SR Legacy ingredient-sum estimate per person; edible weights and selected variant; not a laboratory recipe measurement. Oil ml->g from USDA 218g/US cup; cloves 3g. No cooking retention factor.'
        rec['instructions']=[line for line in r['directions_text'].splitlines() if line.strip() and not line.strip().startswith('![')]
        rec['instructions'].insert(0,'Use the fixed ingredient variant listed above. / 请使用本页已固定的食材种类和用量。')
        recipes.append(rec)

    by_id={r['id']:r for r in recipes}
    def bundle(id,title,components,extras,cuisine):
        ingredient_totals={}
        nutrition=dict.fromkeys(KEYS,0.0)
        notes=[]; instructions=[]; component_rows=[]
        for rec,multiplier in components:
            component_rows.append({'recipe_id':rec['id'],'servings':multiplier})
            for row in rec['ingredients']:
                k=row['ingredient_id']; ingredient_totals[k]=ingredient_totals.get(k,0)+row['quantity']*multiplier/rec['source_servings']
            for n in KEYS: nutrition[n]+=rec['nutrition_per_serving'][n]*multiplier
            notes.append(rec['data_notes'])
            # Do not copy original batch quantities into a smaller combined meal.
        for k,q in extras: ingredient_totals[k]=ingredient_totals.get(k,0)+q
        added,evidence=nutrients(extras,1)
        for n in KEYS: nutrition[n]+=added[n]
        items=list(ingredient_totals.items())
        primary=components[0][0]
        recipes.append({'id':id,'title':title,'source_url':primary['source_url'],'source_sha256':primary['source_sha256'],
            'source_record_id':primary['source_record_id'],'source_servings':1,'servings_basis':'One app-authored meal combination; source component yields unchanged.',
            'minutes':None,'cuisine':cuisine,'meal_types':['lunch','dinner'], 'ingredients':rows(items),
            'nutrition_per_serving':{k:round(v,3) for k,v in nutrition.items()},'nutrition_evidence':evidence,
            'nutrition_basis':'Sum of stated source component servings plus USDA SR Legacy prepared rice/egg estimates. No invented recipe label.',
            'allergens':allergens(items),'quantities_complete':True,'components':component_rows,
            'data_notes':'App-authored combination. Rice/eggs are already cooked pantry or purchased foods; preparation time is unknown. '+' '.join(notes),
            'instructions':COMBINATION_STEPS[id],
            'review_status':'reviewed_combination_estimate','price_status':'scenario_only'})

    cauli=next(r for r in recipes if r['title']=='清炒花菜的做法')
    tomato=next(r for r in recipes if r['title']=='糖拌西红柿的做法')
    bundle('cn-cauliflower-rice-egg','清炒花菜饭＋水煮蛋 / Cauliflower, rice & eggs',[(cauli,1)], [('rice_cooked_g',250),('egg_hardboiled',2)],'Chinese 中式 家常')
    bundle('cn-tomato-rice-egg','糖拌西红柿配米饭和水煮蛋 / Tomato side, rice & eggs',[(tomato,1)], [('rice_cooked_g',250),('egg_hardboiled',2)],'Chinese 中式 家常')
    bundle('salmon-potato-plate','Salmon with mashed parsnips and potatoes',[(by_id['medlineplus:oven-baked-salmon'],1),(by_id['medlineplus:mashed-parsnips-and-potatoes'],2)], [('rice_cooked_g',150)],'general')
    bundle('salsa-chicken-rice','Salsa chicken rice plate',[(by_id['medlineplus:salsa-chicken'],2)], [('rice_cooked_g',250)],'general')
    bundle('zucchini-rice-egg','Zucchini pizza boats, rice & eggs',[(by_id['medlineplus:zucchini-pizza-boats'],2)], [('rice_cooked_g',250),('egg_hardboiled',2)],'general')

    for b in batch:
        r=source[b['id']]
        accepted=next((x for x in recipes if x['id']==r['id']),None)
        production=[x['id'] for x in recipes if x['id']==r['id'] or any(c['recipe_id']==r['id'] for c in x.get('components',[]))]
        planning=[x['id'] for x in recipes if x['id'] in production and x['meal_types']]
        if accepted:
            decision='planning' if planning else 'component_only'
            notes=accepted['data_notes']
        else:
            decision='blocked'
            notes=(BLOCKED_EN[r['id'].split(':')[1]] if r['source']=='medlineplus' else BLOCKED_ZH[r['title'].removesuffix('的做法')])
        reviews.append({'id':r['id'],'title':r['title'],'language':r['language'],'source_url':r['provenance']['url'],
            'source_sha256':r['provenance']['sha256'],'decision':decision,'review_notes':notes,
            'production_ids':production,'planning_ids':planning,
            'verified_source_servings':accepted['source_servings'] if accepted else r.get('servings_count') or r.get('servings_count_candidate'),
            'raw_ingredients':[x['raw'] for x in r.get('calculation_lines',r['ingredient_lines'])],
            'source_energy_estimate_not_used':r.get('source_energy_estimate')})
    assert len(reviews)==60
    write(ROOT/'data/reviewed_supplement.json',{'ingredients':additions,'recipes':recipes,'reviewed_sources':reviews,'food_identity_groups':FOOD_GROUPS,
          'catalog_revision':'review-60-v1','price_basis':PRICE})
    out=ROOT/'data_import/cleaned/reviewed_60.csv'
    with out.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=['id','title','language','decision','review_notes','planning_ids','source_url'])
        writer.writeheader()
        for r in reviews: writer.writerow({k:(';'.join(r[k]) if isinstance(r[k],list) else r[k]) for k in writer.fieldnames})
    summary={'reviewed':len(reviews),'new_source_recipes':sum('components' not in r for r in recipes),
             'new_meal_combinations':sum('components' in r for r in recipes),'new_selectable_meals':sum(bool(r['meal_types']) for r in recipes),
             'source_decisions':{s:sum(r['decision']==s for r in reviews) for s in ('planning','component_only','blocked')}}
    write(ROOT/'data_import/cleaned/promotion_summary.json',summary)
    print(json.dumps(summary))


if __name__=='__main__': main()
