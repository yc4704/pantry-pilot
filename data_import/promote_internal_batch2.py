"""Explicit source review of existing candidates; no generated missing facts.

Raw imports remain unchanged. Source labels are estimates, prices are classroom
assumptions, and authored combinations/assembly allowances are labeled as such.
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
    'banana_small': ('Banana, small, one whole', 'count', .25, []),
    'vanilla_yogurt_lowfat': ('Low-fat vanilla yogurt; check package', 'cup', .8, ['milk']),
    'pineapple_drained_cup': ('Canned pineapple chunks, drained', 'cup', .7, []),
    'peach_sliced_cup': ('Peaches, fresh sliced, edible portion', 'cup', .8, []),
    'wholegrain_elbows_cup': ('Whole-grain elbow pasta, dry', 'cup', .55, ['wheat']),
    'salmon_5oz_can': ('Canned salmon, one 5-oz can BEFORE draining', 'count', 1.8, ['fish']),
    'tomato_small_count': ('Tomato, small, one whole', 'count', .4, []),
    'lemon_juice_tbsp': ('Lemon juice', 'tbsp', .08, []),
    'turkey_cooked_diced_cup': ('Turkey breast, already cooked and diced', 'cup', 1.8, []),
    'walnuts_toasted_cup': ('Walnuts, already toasted and chopped', 'cup', 2.4, ['tree_nut']),
    'carrot_diced_cup': ('Carrot, diced', 'cup', .45, []),
    'apple_red_count': ('Red apple, whole; core and chop for recipe', 'count', .6, []),
    'mayonnaise_lowfat_cup': ('Low-fat mayonnaise; check package', 'cup', 1, ['egg','soy']),
    'ginger_thin_slice': ('Fresh ginger, thin slice; source has no mass', 'count', .04, []),
    'zucchini_raw_g': ('西葫芦 / Zucchini, raw with skin, edible portion', 'g', .003, []),
}

# The tuple is source ingredient IDs and quantities, not per-meal quantities.
SPECS = {
    'breakfast-banana-split': {
        'items': [('banana_small',1),('granola_lowfat',.5),('vanilla_yogurt_lowfat',.5),('honey',1/6),('pineapple_drained_cup',.5)],
        'slots':['breakfast'], 'range':(1.5,2,2),
        'notes':'Choose small banana, low-fat granola, vanilla yogurt and drained pineapple chunks; include the optional 1/2 tsp honey. One source serving is HALF the assembled banana split. Source nutrition is approximate for these alternatives.',
        'portion':'Maximum one whole banana split: 1 banana, 1/2 cup each cereal, yogurt and pineapple (two source portions, 354 g reported).',
        'steps':['Split the peeled banana lengthwise between two bowls. Divide the yogurt, granola, honey and drained pineapple over the two halves. The batch makes two source portions.']},
    'peach-sundae': {
        'items':[('butter',3),('peach_sliced_cup',2),('brown_sugar',3),('cinnamon',.25),('vanilla_yogurt_lowfat',3)],
        'slots':['breakfast'], 'range':(1.5,2,1.5),
        'notes':'Choose butter, measured fresh sliced peaches and low-fat vanilla yogurt. Do not add optional cookie/granola toppings. Source classifies this as breakfast/dessert; it is a sweet breakfast option, not a high-protein claim.',
        'portion':'1.5 to 2 source cups (310.5–414 g reported); maximum 1.2 cups yogurt and 0.8 cup peaches.',
        'steps':['Melt the measured butter in a skillet. Stir in peaches, brown sugar and cinnamon until hot.', 'Divide yogurt into five source portions and top with the warm peaches.']},
    'veggie-skillet-eggs': {
        'items':[('egg',6),('black_pepper',.25),('oregano',.5),('cheddar',1.5),('vegetable_oil',2),('onion_chopped',2/3),('garlic_clove',1),('peas_frozen',1),('broccoli_chopped',1),('tomato_medium_count',1)],
        'slots':['breakfast'], 'range':(2.25,3,2.5),
        'notes':'Choose large eggs, oregano, cheddar, the stated 2/3 cup onion equivalent, fresh garlic, 1 cup frozen peas and 1 cup fresh broccoli as the allowed two-cup vegetable mixture. Cheese means this is NOT dairy-free despite the source category.',
        'portion':'Maximum three wedges: 3 eggs, 0.75 oz cheddar and 1 cup vegetables (417 g reported).',
        'time_basis':'Source header says 5 min prep + 5 min cooking, but instructions require about 6 min for eggs AFTER vegetables soften. Total unresolved; excluded whenever a time limit is set.',
        'steps':['Beat eggs with pepper, oregano and cheddar. Heat measured oil; cook onion, garlic, peas and broccoli until softened.', 'Pour eggs over the vegetables, lifting edges to let unset egg reach the pan. Cook until set; the source gives about six minutes for this stage alone. Top with sliced tomato and cut into six wedges.']},
    'salmon-pasta-skillet': {
        'items':[('wholegrain_elbows_cup',1.5),('butter',3),('onion_chopped',.125),('salmon_5oz_can',1),('tomato_small_count',2),('lemon_juice_tbsp',3),('parsley_dry',1),('salt',.25)],
        'slots':['lunch','dinner'], 'range':(3,3.5,3),
        'notes':'Choose dry whole-grain elbow pasta, butter, canned salmon and dried parsley. One can means 5 oz BEFORE draining, not 5 oz drained flesh. Butter means the selected variant contains milk despite the source dairy-free category.',
        'portion':'3 to 3.5 half-cup source portions (471–549.5 g reported); maximum 7/8 cup dry pasta and 7/12 of a 5-oz can.',
        'steps':['Cook pasta in water according to its package and drain. While it cooks, soften the onion in the measured butter.', 'Add pasta, drained salmon, chopped tomatoes, lemon juice, dried parsley and salt; heat through. The batch makes six source portions.']},
    'turkey-salad': {
        'items':[('turkey_cooked_diced_cup',1.5),('walnuts_toasted_cup',.5),('raisins',.5),('celery_chopped',.75),('onion_chopped',.25),('carrot_diced_cup',.25),('apple_red_count',1),('mayonnaise_lowfat_cup',1/3),('vinegar',3)],
        'slots':['lunch','dinner'], 'range':(2.75,3,3),
        'notes':'Choose already-cooked unsmoked turkey breast, already-toasted walnuts, raisins, yellow onion, one red apple and white vinegar. Omit explicitly optional parsley. This is a mixed turkey-fruit-nut bowl; no unlisted bread or dressing.',
        'portion':'Maximum 1.5 source cups (291 g reported), 9/16 cup cooked turkey and 3/16 cup walnuts.',
        'time_basis':'Source header gives 10 min prep, but instructions require chilling the dressed salad without a duration. Total unknown; excluded by time limits. Turkey must already be cooked and walnuts toasted.',
        'steps':['Combine diced cooked turkey, toasted walnuts, raisins, chopped celery, onion, carrot and cored apple.', 'Mix low-fat mayonnaise with vinegar, toss with the salad and refrigerate until chilled. Serve cold; eight source half-cup portions. Chilling duration is not supplied by the source.']},
    'vegetables-and-turkey-stir-fry': {
        'items':[('vegetable_oil',3),('broccoli_chopped',1),('carrot_diced_cup',1),('garlic_clove',1),('ginger_thin_slice',2),('salt',.5),('turkey_cooked_diced_cup',1),('sugar',.5),('brown_rice_cooked',3)],
        'slots':['lunch','dinner'], 'range':(2.5,3,3),
        'notes':'Choose 1 cup fresh broccoli + 1 cup carrot from the permitted vegetables, fresh garlic, already-cooked diced turkey breast and already-cooked brown rice. Thin ginger slices remain count units; no invented gram conversion.',
        'portion':'Maximum 2.25 source cups (480 g reported), including 1.125 cups cooked rice, 3/8 cup turkey and 3/4 cup vegetables.',
        'time_basis':'Published 20 min requires already-cooked turkey and brown rice; does not include cooking raw poultry or raw rice.',
        'steps':['Heat measured oil and stir-fry broccoli, carrot, garlic, minced ginger slices and salt for two to four minutes.', 'Lower heat, add cooked turkey and sugar, and cook until vegetables are tender and turkey is hot. Serve over the measured already-cooked brown rice; eight source portions.']},
}

BLOCKED = {
    'medlineplus:baked-meatballs':'Baking-sheet grease appears only in steps and has no quantity. Do not invent oil or assume a zero-oil baking method.',
    'medlineplus:salmon-patties':'Unquantified skillet grease; bread type/size also unspecified. Not admitted to purchase/nutrition arithmetic.',
    'medlineplus:favorite-pancakes-without-eggs':'Additional unquantified griddle spray/oil beyond the measured batter oil.',
    'medlineplus:peanut-butter-cereal-bars':'Unquantified baking-pan oil/spray and unbounded cooling time. Not a verified 20-minute ready-to-eat breakfast.',
    'medlineplus:quinoa-salad':'Instructions require refrigerating quinoa until cool; the 30-minute header does not account for a verified cooling duration. Component review still required.',
    'medlineplus:garlic-ginger-ramen-with-beef':'Two ramen packages have no verified net mass/product label; frozen vegetable blend is unspecified. Package count alone cannot substantiate the reported nutrient estimate for the selected product.',
    'howtocook:dishes/meat_dish/农家一碗香/农家一碗香':'Steps require eggs and oil absent from quantified ingredient list; yield is 1–2 people. Cannot supply missing egg/oil amounts.',
    'howtocook:dishes/staple/蛋炒饭':'Ambiguous 1–2 person yield, ham sausage size unspecified, extra oil conditional in steps, and egg rounding formula. Do not guess a single verified version.',
    'howtocook:dishes/breakfast/微波炉蒸蛋':'Sesame oil is only a few drops; scallion appears only in steps without amount. Total prep time not stated.',
    'howtocook:dishes/breakfast/鸡蛋三明治':'Bread and bacon slice masses unspecified; discarded bread crust not quantified. No verified serving nutrient calculation or total time.',
    'howtocook:dishes/staple/酱拌荞麦面/酱拌荞麦面':'Half-cucumber/half-carrot mass and specific chili-sauce formulation unresolved; noodles may contain wheat. Cooking time is not total prep time.',
    'howtocook:dishes/vegetable_dish/菠菜炒鸡蛋/菠菜炒鸡蛋':'Verified 350 g spinach, 2 eggs, 15 ml oil and 5 g salt per stated person; 100 ml water recovered from steps. Retained outside default meal planning pending review of the unusually high added-salt amount; no silent salt reduction.',
    'howtocook:dishes/vegetable_dish/西红柿豆腐汤羹/西红柿豆腐汤羹':'Tomato size, tofu type, ginger slice mass and chicken seasoning formulation unspecified; extra starch-slurry water not quantified.',
    'howtocook:dishes/breakfast/手抓饼':'Yield 1–2 people and 100 g dough portions conflict with topping allocation; pan/egg oil not allocated. No complete nutrient identity for ham/cheese slices.',
    'howtocook:dishes/staple/鲣鱼海苔玉米饭/鲣鱼海苔玉米饭':'Rice quantity entirely absent; branded bonito/seaweed seasoning unspecified. Source identifies Japanese cuisine, not Chinese.',
}


def write(path, value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf8')


def reference():
    target=ROOT/'data/usda_batch2_reference.json'
    archive=ROOT/'data_import/raw/usda/sr_legacy_2018_04.zip'
    if not archive.exists():
        return {f['fdc_id']:f for f in json.loads(target.read_text(encoding='utf8'))['foods']}
    ids={169291,168878,170457,171287,172336,173468}
    with zipfile.ZipFile(archive) as z:
        def table(name):
            return csv.DictReader(io.TextIOWrapper(z.open(next(n for n in z.namelist() if n.endswith('/'+name))),encoding='utf8'))
        refs={int(r['fdc_id']):{'fdc_id':int(r['fdc_id']),'description':r['description'],'per_100g':{},'portions':[]}
              for r in table('food.csv') if int(r['fdc_id']) in ids}
        mapping={'1008':'kcal','1003':'protein_g','1005':'carbs_g','1004':'fat_g'}
        for r in table('food_nutrient.csv'):
            if int(r['fdc_id']) in ids and r['nutrient_id'] in mapping:
                refs[int(r['fdc_id'])]['per_100g'][mapping[r['nutrient_id']]]=float(r['amount'])
        for r in table('food_portion.csv'):
            if int(r['fdc_id']) in ids:
                refs[int(r['fdc_id'])]['portions'].append({k:r[k] for k in ('amount','modifier','gram_weight')})
    assert all(set(f['per_100g'])==set(KEYS) for f in refs.values())
    write(target,{'release':'SR Legacy April 2018','source_url':'https://fdc.nal.usda.gov/download-datasets/',
                  'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'foods':list(refs.values())})
    return refs


def main():
    sources={r['id']:r for r in map(json.loads,(ROOT/'data_import/cleaned/recipes.jsonl').read_text(encoding='utf8').splitlines())}
    ingredients=json.loads((ROOT/'data/ingredients.json').read_text(encoding='utf8'))
    for filename in ['reviewed_supplement.json','quick_supplement.json']:
        ingredients.update(json.loads((ROOT/'data'/filename).read_text(encoding='utf8'))['ingredients'])
    added={k:{'name':v[0],'unit':v[1],'price_per_unit':v[2],'allergens':v[3],'price_basis':PRICE,
              'identity_review':'Source state and unit reviewed; product label/brand still requires checking.'} for k,v in ITEMS.items()}
    assert not ingredients.keys() & added.keys()
    ingredients.update(added)
    recipes=[]; reviews=[]; rules={}; facts=[]

    def source(rid):
        r=sources[rid]; raw=ROOT/'data_import/raw'/r['provenance']['file']
        assert hashlib.sha256(raw.read_bytes()).hexdigest()==r['provenance']['sha256'],rid
        facts.append({k:r.get(k) for k in ['id','title','provenance','ingredient_lines','calculation_text','directions','directions_text','source_serving_size','servings_count','nutrition','time']})
        return r

    def review(r, decision, notes, ids):
        reviews.append({'id':r['id'],'title':r['title'],'language':r['language'],'source_url':r['provenance']['url'],
                        'source_sha256':r['provenance']['sha256'],'decision':decision,'review_notes':notes,
                        'production_ids':ids,'planning_ids':ids,'raw_ingredients':[i['raw'] for i in r['ingredient_lines']]})

    def base(r,rid,title,items,servings,slots,notes):
        return {'id':rid,'title':title,'source_url':r['provenance']['url'],'source_sha256':r['provenance']['sha256'],
                'source_servings':servings,'meal_types':slots,'cuisine':'general','quantities_complete':True,
                'ingredients':[{'ingredient_id':k,'quantity':q,'unit':ingredients[k]['unit']} for k,q in items],
                'allergens':sorted({a for k,_ in items for a in ingredients[k]['allergens']}),
                'data_notes':notes,'review_status':'reviewed_internal_batch2','price_status':'scenario_only'}

    for short,s in SPECS.items():
        r=source('medlineplus:'+short)
        rec=base(r,r['id'],r['title'],s['items'],r['servings_count'],s['slots'],s['notes'])
        rec.update(minutes=None if short in {'veggie-skillet-eggs','turkey-salad'} else r['time']['total']['max_minutes'],
                   time_basis=s.get('time_basis','Published prep + cooking total; not timed in a home kitchen.'),
                   source_serving_size=r['source_serving_size'],instructions=s['steps'],
                   nutrition_per_serving={k:r['nutrition'][k] for k in KEYS},
                   nutrition_basis='Published MedlinePlus per-source-serving label; selected source variants, rounding and brands remain approximate, not independently recomputed.')
        lo,hi,pref=s['range']; rules[rec['id']]={'min':lo,'max':hi,'preferred':pref,'note':s['portion']}
        recipes.append(rec); review(r,'accepted_internal_meal',rec['data_notes']+' '+rec['time_basis'],[rec['id']])

    refs=reference()
    cn=[('howtocook:dishes/vegetable_dish/西红柿炒鸡蛋','cn-howtocook-tomato-egg-rice',
         '家常番茄炒蛋饭 / HowToCook tomato egg rice',1,
         [('tomato_raw_g',180),('egg',2),('canola_ml',8),('salt_g',1.5),('rice_cooked_g',200)],
         ['breakfast','lunch','dinner'],
         'Fix ONE source-person batch: ceil(1.5 eggs)=2 and oil=4 ml per egg=8 ml. Choose stated lower salt 1.5 g; optional sugar, scallion, vinegar, ketchup, water and meat omitted. Add 200 g already-cooked rice as an app-authored meal. Scaling means portions of this fixed batch, not rerunning the source nonlinear egg-rounding formula.',
         ['本页为一人份固定配方：180 g 番茄、2 个鸡蛋、8 ml 油、1.5 g 盐，配 200 g 已熟米饭。',
          '番茄洗净切块，鸡蛋打散并加入其中 1 g 盐。油热后炒鸡蛋至凝固，盛出；原锅炒番茄至软，再加入鸡蛋和剩余 0.5 g 盐炒匀至熟。',
          '配热的已熟米饭；不额外添加可选糖、葱、醋、番茄酱或肉。份量调整按本固定配方成比例分食。']),
        ('howtocook:dishes/vegetable_dish/西葫芦炒鸡蛋/西葫芦炒鸡蛋','cn-zucchini-egg-rice',
         '西葫芦炒蛋饭 / Zucchini egg rice',2,
         [('zucchini_raw_g',500),('tomato_raw_g',100),('egg',3),('canola_ml',10),('salt_g',6),('rice_cooked_g',400)],
         ['lunch','dinner'],
         'Preserve the stated TWO-person batch. Include optional tomato; select lower oil branch: 5 ml for eggs + 5 ml for tomatoes =10 ml total. Add 200 g already-cooked rice per person. Source salt is 6 g per batch, not 6 g per person. No low-sodium claim; sodium is not a planner target.',
         ['本页整批为两人份：500 g 西葫芦、100 g 番茄、3 个鸡蛋、10 ml 油和 6 g 盐，配 400 g 已熟米饭。',
          '蔬菜洗净切块，鸡蛋打散。用 5 ml 油炒鸡蛋至凝固后盛出。',
          '余下 5 ml 油炒软番茄，加入西葫芦和全部盐，小火焖炒 4–5 分钟，再倒回鸡蛋炒熟。每人配 200 g 已熟米饭。'])]
    mappings={'tomato_raw_g':(170457,1),'egg':(171287,50),'canola_ml':(172336,218/240),
              'salt_g':(173468,1),'rice_cooked_g':(168878,1),'zucchini_raw_g':(169291,1)}
    for sid,rid,title,servings,items,slots,notes,steps in cn:
        r=source(sid)
        raw=(ROOT/'data_import/raw'/r['provenance']['file']).read_text(encoding='utf8')
        assert '15 分钟' in raw
        rec=base(r,rid,title,items,servings,slots,notes)
        evidence=[{'ingredient_id':k,'quantity':q,'fdc_id':mappings[k][0],'grams_per_unit':mappings[k][1]} for k,q in items]
        macros={k:round(sum(e['quantity']*e['grams_per_unit']*refs[e['fdc_id']]['per_100g'][k]/100 for e in evidence)/servings,3) for k in KEYS}
        rec.update(cuisine='Chinese 中式 家常',minutes=20,
                   time_basis='Source introduction estimates 15 min total + authored 5 min reheating/assembly for already-cooked rice. Not kitchen-timed; raw rice cooking excluded.',
                   source_serving_size='One person: fixed stir-fry allocation + 200 g already-cooked rice',instructions=steps,
                   nutrition_per_serving=macros,nutrition_evidence=evidence,
                   nutrition_basis='USDA SR Legacy ingredient-sum estimate for selected raw edible foods, large eggs (50 g each), canola oil (218 g per 240 ml US recipe cup), and cooked rice; no cooking retention factor. Source estimated calories NOT used.')
        recipes.append(rec)
        rules[rid]={'min':1,'max':1,'preferred':1,'family':'rice-egg-plate',
                    'note':'One defined person portion; do not inflate egg/rice volume to satisfy targets. Shares rice-egg family with existing variants.'}
        review(r,'accepted_internal_meal',notes+' '+rec['time_basis'],[rid])

    for rid,reason in BLOCKED.items():
        review(source(rid),'blocked',reason,[])
    for key,item in added.items():
        item['source_url']=next(r['source_url'] for r in recipes if any(i['ingredient_id']==key for i in r['ingredients']))
    groups=[['banana','banana_small'],['lowfat_yogurt','vanilla_yogurt_lowfat'],['salmon_raw','salmon_5oz_can'],
            ['apple_chopped','apple_red_count'],['pineapple_juice','pineapple_drained_cup'],
            ['spaghetti_dry','wholegrain_elbows_cup'],['tomato_raw_g','tomato_small_count'],
            ['mayonnaise','mayonnaise_lowfat_cup'],['zucchini_medium','zucchini_raw_g'],
            ['carrot_small','carrot_diced_cup'],['ground_ginger','ginger_thin_slice']]
    write(ROOT/'data/internal_batch2.json',{'catalog_revision':'internal-batch2-2026-12-03','ingredients':added,
          'recipes':recipes,'reviewed_sources':reviews,'meal_quality_rules':rules,'food_identity_groups':groups})
    write(ROOT/'data_import/cleaned/internal_batch2_source_facts.json',facts)
    with (ROOT/'data_import/cleaned/internal_batch2_review.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=['id','title','language','decision','planning_ids','review_notes','source_url','source_sha256'])
        writer.writeheader()
        for r in reviews:
            writer.writerow({k:('; '.join(r[k]) if k=='planning_ids' else r[k]) for k in writer.fieldnames})
    print(f'Reviewed {len(reviews)} existing sources: {len(recipes)} meals accepted; {len(BLOCKED)} blocked with reasons.')


if __name__=='__main__':
    main()
