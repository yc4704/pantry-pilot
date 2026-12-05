"""Offline artifact verification and comparison with ten prior curated labels."""
import hashlib
import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main():
    manifest = json.loads((ROOT/'download_manifest.json').read_text(encoding='utf-8'))
    for key, item in manifest.items():
        assert 'error' not in item, item
        assert hashlib.sha256((ROOT/'raw'/key).read_bytes()).hexdigest() == item['sha256'], key
    rows = [json.loads(line) for line in (ROOT/'cleaned/recipes.jsonl').read_text(encoding='utf-8').splitlines()]
    assert len({r['id'] for r in rows}) == len(rows)
    lookup = {r['provenance']['url']:r for r in rows}
    curated = json.loads((ROOT.parent/'data/recipes.json').read_text(encoding='utf-8'))
    comparisons = []
    for r in curated:
        candidate = lookup[r['source_url']]
        assert candidate['servings_count'] == r['source_servings'], r['id']
        for key, val in r['nutrition_per_serving'].items():
            assert candidate['nutrition'][key] == val, (r['id'],key)
        comparisons.append(r['id'])
    db = sqlite3.connect((ROOT.parent/'data/recipe_library.sqlite').as_uri()+'?mode=ro',uri=True)
    assert db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    assert db.execute('SELECT COUNT(*) FROM recipes').fetchone()[0] == len(rows)
    database_rows = {key:json.loads(payload) for key,payload in db.execute('SELECT id,payload_json FROM recipes')}
    assert all(database_rows[r['id']] == r for r in rows)
    orphan_lines = db.execute('SELECT COUNT(*) FROM ingredient_lines l LEFT JOIN recipes r ON l.recipe_id=r.id WHERE r.id IS NULL').fetchone()[0]
    assert orphan_lines == 0
    for r in rows:
        assert r['planning_ready'] is False, 'New import cannot silently enter production planner'
        if r['source'] == 'howtocook':
            assert r['nutrition'] is None and r['servings_count'] is None
        if r['document_kind'] == 'template':
            assert not r['retrieval_ready']
    report = {'source_files_sha256_verified':len(manifest), 'records':len(rows),
              'retrievable_recipes':sum(r['retrieval_ready'] for r in rows),
              'templates_quarantined':sum(r['document_kind']=='template' for r in rows),
              'sqlite_integrity':'ok', 'sqlite_jsonl_payloads_equal':True,
              'prior_curated_yield_and_macro_labels_matched':comparisons,
              'nutrition_verification_scope':'Parsing and prior transcription consistency only, not scientific nutrition truth.',
              'raw_import_requires_explicit_review_overlay':True}
    supplement_path = ROOT.parent/'data/reviewed_supplement.json'
    if supplement_path.exists():
        from app.core import load_catalog
        from app.quality import portion_options
        production = load_catalog()
        supplement = json.loads(supplement_path.read_text(encoding='utf-8'))
        source_by_id = {r['id']:r for r in rows}
        for r in supplement['recipes']:
            assert source_by_id[r['source_record_id']]['provenance']['sha256'] == r['source_sha256']
        review = supplement['reviewed_sources']
        assert {r['id'] for r in review} == {r['id'] for r in json.loads((ROOT/'cleaned/next_review_batch.json').read_text(encoding='utf-8'))}
        assert all(not r['planning_ids'] for r in review if r['decision']=='blocked')
        report['explicitly_reviewed_sources']=len(review)
        report['production_recipe_records']=len(production['recipes'])
        report['selectable_meal_options']=sum(bool(r['meal_types']) and r.get('quantities_complete') is not False for r in production['recipes'])
        report['standalone_planning_options']=sum(bool(r['meal_types']) and r.get('quantities_complete') is not False and bool(portion_options(r, production)) for r in production['recipes'])
        report['option_count_note']='selectable_meal_options is the historical quantity-complete count; standalone_planning_options also applies reviewed meal policies.'
        report['review_overlay_source_hashes_verified']=True
    db.close()
    (ROOT/'cleaned/verification.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))


if __name__ == '__main__':
    main()
