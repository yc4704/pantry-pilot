"""Read-only search over downloaded/cleaned recipe library; no planner claims."""
import argparse
import json
import sqlite3
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument('--query', default='')
parser.add_argument('--source', choices=['medlineplus','howtocook'])
parser.add_argument('--nutrition-label', action='store_true')
parser.add_argument('--limit', type=int, default=10)
args = parser.parse_args()
database = Path(__file__).resolve().parents[1] / 'data/recipe_library.sqlite'
db = sqlite3.connect(database.as_uri() + '?mode=ro', uri=True)
clauses, parameters = ['retrieval_ready = 1', "title LIKE ? ESCAPE '\\'"], ['%' + args.query.replace('\\','\\\\').replace('%','\\%').replace('_','\\_') + '%']
if args.source:
    clauses.append('source = ?'); parameters.append(args.source)
if args.nutrition_label:
    clauses.append('nutrition_label_ready = 1')
parameters.append(min(100,max(1,args.limit)))
rows = db.execute('SELECT payload_json FROM recipes WHERE ' + ' AND '.join(clauses) + ' ORDER BY title LIMIT ?', parameters).fetchall()
for value, in rows:
    r = json.loads(value)
    print(json.dumps({k:r.get(k) for k in ['id','title','source','source_categories','servings_count','nutrition','source_energy_estimate',
        'quantity_structure_ready','nutrition_label_ready','planning_ready','existing_curated_link','review_issues']},ensure_ascii=False))
db.close()
