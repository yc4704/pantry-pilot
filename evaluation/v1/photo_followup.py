"""Four additional real dataset photographs; bounded calls and isolated persistence."""
import hashlib
import json
import time
import sys
import httpx
from pathlib import Path
from tempfile import TemporaryDirectory
from fastapi.testclient import TestClient
from app.main import create_app

def main():
    if '--download-only' in sys.argv:
        evidence = json.loads(Path('artifacts/photo-followup-20261208.json').read_text(encoding='utf-8'))
        sources = []
        with httpx.Client(timeout=30, follow_redirects=True) as client:
            for row in evidence['runs']:
                raw_url = row['url'].replace('github.com/', 'raw.githubusercontent.com/').replace('/blob/', '/')
                response = client.get(raw_url)
                response.raise_for_status()
                assert hashlib.sha256(response.content).hexdigest() == row['sha256'], 'Source image changed'
                path = Path(row['path'])
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(response.content)
                sources.append({k: row[k] for k in ('label','url','path')})
        Path('.runtime/photo-followup/sources.json').write_text(json.dumps(sources), encoding='utf-8')
        print('Four hash-verified source images downloaded; no model requests.')
        return
    out = Path('artifacts/photo-followup-20261208.json')
    if out.exists():
        raise SystemExit('Existing evidence preserved.')
    sources = json.loads(Path('.runtime/photo-followup/sources.json').read_text())
    report = {'code_commit': '803cfeb', 'model': 'glm-4.6v-flash',
              'scope': 'Four 100x100 Fruits-360 photographs, source category checked visually by assistant. Local real API, not Render or independent human benchmark; no varied backgrounds or light.', 'runs': []}
    for source in sources:
        with TemporaryDirectory() as folder:
            db = Path(folder)/'photo.db'
            client = TestClient(create_app(db_path=db))
            before = client.get('/api/pantry').json()
            raw = Path(source['path']).read_bytes()
            t = time.perf_counter()
            response = client.post('/api/pantry/recognize', content=raw, headers={'content-type':'image/jpeg'})
            body = response.json()
            after = client.get('/api/pantry').json()
            row = {**source, 'sha256': hashlib.sha256(raw).hexdigest(), 'status': response.status_code,
                   'seconds': round(time.perf_counter()-t,3), 'response': body, 'no_automatic_write': before==after}
            if response.status_code == 200:
                items = body.get('items', [])
                row['source_label_matched'] = len(items)==1 and source['label'] in items[0]['name'].lower()
                row['catalog_mapping_present'] = len(items)==1 and bool(items[0]['ingredient_id'])
                # Save only a recognized, mapped candidate. Entered quantity is explicit, not image-derived.
                if row['source_label_matched'] and row['catalog_mapping_present']:
                    catalog = client.get('/api/catalog').json()['ingredients']
                    ingredient = catalog[items[0]['ingredient_id']]
                    unit = ingredient['unit']
                    confirmed = [{'ingredient_id':items[0]['ingredient_id'], 'quantity':100 if unit=='g' else 1, 'unit':unit}]
                    saved = client.put('/api/pantry',json={'version':after['version'],'items':confirmed})
                    reloaded = TestClient(create_app(db_path=db)).get('/api/pantry').json()
                    row.update(confirmed_items=confirmed, quantity_basis='Explicit test input, not inferred weight', save_status=saved.status_code,
                               persisted=saved.status_code==200 and reloaded.get('items')==confirmed)
            report['runs'].append(row)
            out.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
            print(source['label'], response.status_code, row['seconds'],flush=True)
        if source != sources[-1]:
            time.sleep(10)

if __name__=='__main__':
    main()
