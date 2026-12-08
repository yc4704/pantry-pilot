"""Export existing meals for human review; no model scoring or API calls."""
import csv
import json
from pathlib import Path
from app.core import load_catalog
from app.presentation import english_catalog


def main():
    directory = Path('evaluation/review_pack')
    directory.mkdir(exist_ok=True)
    for filename, fields in [('meal-ratings.csv', ['portions_1_to_5','reason','would_follow_yes_no_unsure']),
                             ('photo-labels.csv', ['local_path','annotator','visible_food_labels'])]:
        existing = directory / filename
        if existing.exists():
            with existing.open(encoding='utf-8', newline='') as f:
                if any(any(row.get(field, '').strip() for field in fields) for row in csv.DictReader(f)):
                    raise SystemExit('Human entries exist; preserve them before regenerating the packet.')
    catalog = english_catalog(load_catalog())
    lookup = {r['id']:r for r in catalog['recipes']}
    records = json.loads(Path('artifacts/current-pilot-20261208.json').read_text(encoding='utf-8'))
    lines = ['# Meal review packet', '',
             'These are actual saved search-only pilot outputs, not newly generated menus. Review independently before discussing with teammates. No human ratings have been collected yet.', '',
             'Rate portions, meal combinations, repetition, and cooking practicality from 1 (unacceptable) to 5 (good). Mark willingness to follow the plan yes/no/unsure. Use the ingredient amounts below: source portions are recipe multipliers, not people counts. Explain the specific meal/day behind any low rating. This is usability feedback, not clinical advice.', '']
    for name in ('standard','quick_fitness','uncovered_cuisine'):
        result = next(r['result'] for r in records['runs'] if r['case']==name and r['model']=='search_only')
        lines += [f'## Plan: {name}', '', 'Profile: `' + json.dumps(result['profile'],ensure_ascii=True) + '`', '']
        for m in sorted(result['meals'],key=lambda m:(m['day'],{'breakfast':0,'lunch':1,'dinner':2}[m['meal']])):
            recipe=lookup[m['recipe_id']]
            lines += [f"### Day {m['day']} — {m['meal']}: {recipe['title']}", '',
                      f"Recipe multiplier: {m['servings']}; source time: {recipe.get('minutes')} minutes; energy: {m['servings']*recipe['nutrition_per_serving']['kcal']:.0f} kcal; protein: {m['servings']*recipe['nutrition_per_serving']['protein_g']:.1f} g.", '']
            for ingredient in recipe['ingredients']:
                amount=m['servings']*ingredient['quantity']/recipe['source_servings']
                lines.append(f"- {amount:.2f} {ingredient['unit']} {catalog['ingredients'][ingredient['ingredient_id']]['name']}")
            lines += ['', 'Source: ' + recipe['source_url'], '', 'Preparation: ' + ' '.join(recipe['instructions']), '']
    (directory/'meal-review-packet.md').write_text('\n'.join(lines),encoding='utf-8')
    with (directory/'meal-ratings.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.writer(f)
        w.writerow(['reviewer_id','plan_id','portions_1_to_5','combinations_1_to_5','repetition_1_to_5','cooking_practicality_1_to_5','would_follow_yes_no_unsure','problem_day_meal','reason','suggested_change'])
        for reviewer in ('R1','R2','R3'):
            for name in ('standard','quick_fitness','uncovered_cuisine'):
                w.writerow([reviewer,name]+['']*8)
    with (directory/'photo-labels.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.writer(f)
        w.writerow(['photo_id','local_path','category','annotator','visible_food_labels','raw_cooked_packaged_state','uncertain_items','permission_to_use'])
        for category in ('single_ingredient','multiple_ingredients','packaged_food','occluded_or_dim','no_food'):
            for number in range(1,6):
                w.writerow([f'{category}_{number}','',''+category]+['']*5)
    (directory/'README.md').write_text('''# Human evaluation handoff

## Current status

Templates are prepared; photo labels and human ratings are not completed results. Do not count blank rows as tests or assign model-generated scores to human reviewers.

## Photos (25 planned)

Fill photo-labels.csv before running recognition. Use five photos per category. Use photos you own or have permission to use, with no private people or documents. The labeler lists clearly visible ingredients and preparation state without seeing model results. Mark genuinely ambiguous items separately; agree on English synonyms before scoring. Do not infer grams from photos. Keep original photos outside public Git unless permission is explicit.

For each actual run, retain the raw response, latency, failure code, and human-matched true positives, false positives and false negatives. Report precision and recall with their denominators. Report API failures separately and include them in end-to-end completion. No-food cases should return an empty list; report their false-positive rate separately. Inventory testing must include correction, explicit confirmation, then reloading inventory to check quantities and units.

## Meals (three plans, three independent reviewers)

Read meal-review-packet.md and fill meal-ratings.csv independently. Leave unknown judgments blank rather than guessing. After collecting responses, summarize counts, median/range and concrete objections; this small convenience sample does not represent all users. Do not change or replace poorly rated plans before recording feedback. Keep the original evidence and rerun the same cases after fixes.

## Scope

These materials support a classroom development study. They do not establish clinical nutritional suitability or real-world population accuracy. Instructions and templates are English; reviewers may provide original-language comments where needed.
''',encoding='utf-8')
    print('Prepared three real menu packets, nine blank reviewer rows and 25 blank photo-label rows.')


if __name__ == '__main__':
    main()
