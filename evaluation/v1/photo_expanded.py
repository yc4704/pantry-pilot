"""Small, pre-labelled real API pilot. Not an independent human benchmark."""
import hashlib
import json
import re
import time
import sys
import httpx
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient
from app.main import create_app

OUT = Path('artifacts/photo-expanded-20261208.json')
MANIFEST = Path('evaluation/v1/photo-expanded-manifest.json')
ALIASES = {
    'apple': ['apple'], 'avocado': ['avocado'], 'carrot': ['carrot'],
    'cauliflower': ['cauliflower'], 'banana': ['banana'],
    'bell pepper': ['bell pepper', 'capsicum', 'sweet pepper'],
    'grapefruit': ['grapefruit'], 'potato': ['potato'], 'tomato': ['tomato'],
    'zucchini': ['zucchini', 'courgette'], 'date': ['date', 'dates'],
    'passion fruit': ['passion fruit', 'passionfruit'],
}


def classes(name):
    return {label for label, words in ALIASES.items()
            if any(re.search(r'\b' + re.escape(word) + r's?\b', name.lower()) for word in words)}


def main():
    out = Path('artifacts/photo-expanded-20261208-prepared-retest.json') if '--prepared-retest' in sys.argv else OUT
    manifest = Path('evaluation/v1/photo-expanded-prepared-manifest.json') if '--prepared-retest' in sys.argv else MANIFEST
    if '--download-only' in sys.argv:
        # No model call. Download the fixed original bytes before reproducing a run.
        from PIL import Image, ImageOps
        with httpx.Client(timeout=30, follow_redirects=True) as client:
            for case in json.loads(manifest.read_text(encoding='utf-8')):
                url = case['url'].replace('github.com/', 'raw.githubusercontent.com/').replace('/blob/', '/')
                response = client.get(url)
                response.raise_for_status()
                original = response.content
                assert hashlib.sha256(original).hexdigest() == case.get('original_sha256', case['sha256']), 'Source changed'
                path = Path(case.get('original_path', case['path']))
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(original)
                if case.get('original_path'):
                    with Image.open(path) as image:
                        image.seek(0)
                        ImageOps.exif_transpose(image).convert('RGB').save(case['path'], 'JPEG', quality=92)
                    assert hashlib.sha256(Path(case['path']).read_bytes()).hexdigest() == case['sha256'], 'JPEG encoding differs; record a new manifest before a new run'
        print('Hash-verified photographs downloaded; no model request.')
        return
    if out.exists():
        raise SystemExit('Evidence exists; preserve it and use a new dated run for retests.')
    cases = json.loads(manifest.read_text(encoding='utf-8'))
    report = {'code_commit': '6da76e1 plus catalog/allergen working changes',
              'model': 'glm-4.6v-flash', 'manifest_sha256': hashlib.sha256(manifest.read_bytes()).hexdigest(),
              'scope': 'Public photographs; assistant/source weak labels fixed before calls. Prepared retest exports first MPO frame to single JPEG and retries the two rate-limited fruit controls; original failures retained. Not independent new photos, controlled dark-room samples, human annotation, or Render verification.',
              'runs': []}
    out.write_text(json.dumps(report, indent=2), encoding='utf-8')
    for case in cases:
        raw = Path(case['path']).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == case['sha256'], 'Image changed after labelling'
        with TemporaryDirectory() as folder:
            db = Path(folder) / 'photo.db'
            client = TestClient(create_app(db_path=db))
            before = client.get('/api/pantry').json()
            start = time.perf_counter()
            response = client.post('/api/pantry/recognize', content=raw, headers={'content-type': 'image/jpeg'})
            elapsed = round(time.perf_counter() - start, 3)
            body = response.json()
            after = client.get('/api/pantry').json()
            row = {**case, 'status': response.status_code, 'seconds': elapsed, 'response': body,
                   'no_automatic_write': before == after}
            if response.status_code == 200:
                items = body.get('items', [])
                predicted = set().union(*(classes(item['name']) for item in items))
                unknown = [item['name'] for item in items if not classes(item['name'])]
                expected = set(case['expected'])
                row.update(predicted=sorted(predicted), missed=sorted(expected - predicted),
                           unexpected=sorted(predicted - expected), unclassified_names=unknown,
                           exact_label_set=predicted == expected and not unknown,
                           direct_mapped_items=sum(bool(item.get('ingredient_id')) for item in items))
                # Only save clean, correctly recognized single-food controls. Quantity is
                # entered by the reviewer; photos do not establish mass or portion size.
                if case['kind'] == 'clean control' and row['exact_label_set'] and len(items) == 1:
                    iid = items[0].get('ingredient_id')
                    review = False
                    if not iid and expected & {'apple', 'avocado'}:
                        iid = {'apple': 'apple_raw_g', 'avocado': 'avocado_raw_g'}[case['expected'][0]]
                        review = True
                    if iid:
                        catalog = client.get('/api/catalog').json()['ingredients']
                        unit = catalog[iid]['unit']
                        confirmed = [{'ingredient_id': iid, 'quantity': 100 if unit == 'g' else 1, 'unit': unit}]
                        saved = client.put('/api/pantry', json={'version': after['version'], 'items': confirmed})
                        reloaded = TestClient(create_app(db_path=db)).get('/api/pantry').json()
                        row.update(confirmed_items=confirmed, explicit_catalog_selection=review,
                                   quantity_basis='Explicit test entry, not a photo-derived weight',
                                   save_status=saved.status_code,
                                   persisted=saved.status_code == 200 and reloaded.get('items') == confirmed)
            report['runs'].append(row)
            out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
            print(case['id'], response.status_code, elapsed, row.get('exact_label_set'), flush=True)
        if case != cases[-1]:
            time.sleep(10)


if __name__ == '__main__':
    main()
