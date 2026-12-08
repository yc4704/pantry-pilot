"""Two real dataset photos; source-label smoke checks, not a human-labeled benchmark."""
import hashlib
import json
import os
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from fastapi.testclient import TestClient
from app.main import create_app


def main():
    os.environ.pop('DEMO_PASSCODE', None)
    out=Path('artifacts/photo-smoke-20261208.json')
    if out.exists():
        raise SystemExit('Existing results preserved; do not repeat calls accidentally.')
    sources=json.loads(Path('.runtime/vision-live-sources.json').read_text())
    runs=[]
    for source in sources:
        raw=Path(source['path']).read_bytes()
        with TemporaryDirectory() as folder:
            db=Path(folder)/'photo.db'
            client=TestClient(create_app(db_path=db))
            before=client.get('/api/pantry').json()
            started=time.perf_counter()
            response=client.post('/api/pantry/recognize',content=raw,headers={'content-type':'image/jpeg'})
            body=response.json()
            after=client.get('/api/pantry').json()
            row={'source':source['url'],'label':source['label'],'sha256':hashlib.sha256(raw).hexdigest(),
                 'status':response.status_code,'seconds':round(time.perf_counter()-started,3),'response':body,
                 'recognition_did_not_write':before==after,
                 'label_basis':'Existing dataset category, visually inspected by assistant; not independently human annotated.'}
            if response.status_code==200:
                items=body.get('items',[])
                row['source_label_matched']=len(items)==1 and source['label'].lower() in items[0]['name'].lower()
                key='fitness_banana_g' if source['label']=='Banana' else 'tomato_raw_g'
                # Explicit test-review correction and entered quantity; never inferred from pixels.
                confirmed=[{'ingredient_id':key,'quantity':100,'unit':'g'}]
                saved=client.put('/api/pantry',json={'version':after['version'],'items':confirmed})
                reloaded=TestClient(create_app(db_path=db)).get('/api/pantry').json()
                row.update(confirmed_items=confirmed, quantity_basis='100 g entered by test harness, not image estimate',
                           save_status=saved.status_code, reload=reloaded,
                           inventory_persisted=saved.status_code==200 and reloaded.get('items')==confirmed)
            runs.append(row)
            out.write_text(json.dumps({'scope':'Local API and real GLM-4.6V-Flash, two clean dataset images; no browser/Render or general accuracy claim.','runs':runs},ensure_ascii=False,indent=2),encoding='utf-8')
            print(json.dumps({k:v for k,v in row.items() if k not in ('response','reload')}),flush=True)


if __name__=='__main__':
    main()
