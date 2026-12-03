"""Human-readable catalog and a prioritized review batch; no automatic promotion."""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
rows = [json.loads(s) for s in (ROOT/'cleaned/recipes.jsonl').read_text(encoding='utf-8').splitlines()]
with (ROOT/'cleaned/recipe_catalog.csv').open('w',newline='',encoding='utf-8-sig') as f:
    w=csv.writer(f)
    w.writerow(['id','title','source','source_categories','servings','serving_size','kcal_label','protein_g_label','carbs_g_label','fat_g_label',
                'source_kcal_estimate_basis_unknown','servings_statement_candidate_unverified','retrieval_ready','nutrition_label_ready',
                'quantity_structure_ready','planning_ready','source_url'])
    for r in rows:
        n=r.get('nutrition') or {}
        w.writerow([r['id'],r['title'],r['source'],';'.join(r['source_categories']),r['servings_count'],r.get('source_serving_size'),
                    *(n.get(k) for k in ['kcal','protein_g','carbs_g','fat_g']),
                    (r.get('source_energy_estimate') or {}).get('kcal'),r.get('servings_count_candidate'),
                    r['retrieval_ready'],r['nutrition_label_ready'],r['quantity_structure_ready'],r['planning_ready'],r['provenance']['url']])

def priority(r):
    # Prefer main-meal source categories, fewer line issues, and explicit source labels.
    meal=bool(set(r['source_categories']) & {'breakfast','lunch','dinner','staple','meat_dish','vegetable_dish','aquatic'})
    return (not meal, not r['nutrition_label_ready'] if r['source']=='medlineplus' else not bool(r.get('servings_count_candidate')),
            sum(len(x['issues']) for x in r.get('calculation_lines',r['ingredient_lines'])),r['id'])

batch=[]
for source,limit in [('medlineplus',40),('howtocook',20)]:
    candidates=[r for r in rows if r['source']==source and r['retrieval_ready'] and not r['existing_curated_link']]
    for r in sorted(candidates,key=priority)[:limit]:
        batch.append({'id':r['id'],'title':r['title'],'source':source,'categories':r['source_categories'],
                      'status':'review_priority_only_not_approved','issues':r['review_issues'],
                      'source_url':r['provenance']['url'],'raw_file':r['provenance']['file']})
(ROOT/'cleaned/next_review_batch.json').write_text(json.dumps(batch,ensure_ascii=False,indent=2),encoding='utf-8')
print('catalog exported',len(rows),'prioritized candidates',len(batch))
