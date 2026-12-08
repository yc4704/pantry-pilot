"""Real FlashX multi-turn pilot against isolated FastAPI state; no online writes."""
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient
from app.calendar import local_today, monday
from app.core import load_catalog
from app.main import create_app
from app.model import GlmModel
from evaluation.independent import score, practical_score


def main():
    os.environ['GLM_TEXT_MODEL'] = 'glm-4.7-flashx'
    os.environ.pop('DEMO_PASSCODE', None)
    os.environ.pop('SEED_DEMO', None)
    catalog = load_catalog()
    prior = json.loads(Path('artifacts/current-pilot-20261208.json').read_text(encoding='utf-8'))
    seed = next(r['result'] for r in prior['runs'] if r['case'] == 'fitness' and r['model'] == 'search_only')
    date = local_today('America/New_York')
    day = date.weekday() + 1
    out = Path('artifacts/workflow-pilot-20261208.json')
    if out.exists():
        raise SystemExit('Record already exists; preserve it instead of repeating paid calls.')
    record = {'started_utc': datetime.now(timezone.utc).isoformat(), 'date': str(date),
              'model': 'glm-4.7-flashx', 'runs': [],
              'scope': 'Local FastAPI TestClient, real provider, isolated database. No browser or Render measurements.'}
    def save(row):
        record['runs'].append(row)
        out.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps({k:v for k,v in row.items() if k not in ('response','before','after')}, ensure_ascii=False), flush=True)
    for language, prompts in [('English', ['Please change one of my meals.', 'Dinner today, please.', 'What is on my menu today?']),
                              ('Chinese', ['我想换一餐。', '换今天晚餐。', '今天现在吃什么？'])]:
        with TemporaryDirectory() as folder:
            db = Path(folder) / 'state.db'
            model = GlmModel()
            client = TestClient(create_app(catalog=catalog, db_path=db, model=model))
            payload = {'profile': seed['profile'], 'meals': seed['meals'],
                       'week_start': monday(date).isoformat(), 'timezone': 'America/New_York'}
            draft = client.post('/api/proposals/manual', json=payload)
            draft.raise_for_status()
            approved = client.post('/api/proposals/' + draft.json()['id'] + '/approve', json={'confirm': True})
            approved.raise_for_status()
            before = client.get('/api/plans/latest').json()
            conversation = {'version': 0, 'timezone': 'America/New_York'}
            for index, text in enumerate(prompts[:2]):
                started = time.perf_counter()
                response = client.post('/api/chat', json={**conversation, 'text':text})
                body = response.json()
                after = client.get('/api/plans/latest').json()
                expected = 'clarify' if index == 0 else 'replace'
                passed = response.status_code == 200 and body.get('action') == expected and after['meals'] == before['meals'] and after['version'] == before['version']
                save({'language':language, 'case':'clarify' if index==0 else 'follow_up', 'input':text,
                      'passed':passed, 'status':response.status_code, 'seconds':round(time.perf_counter()-started,3), 'response':body})
                if response.status_code != 200:
                    break
                conversation.update(conversation_id=body['conversation_id'], version=body['version'])
                if index != 1:
                    continue
                proposal = body.get('proposal')
                if not proposal or not proposal.get('replacement_found'):
                    save({'language':language,'case':'confirmation','passed':False,'reason':'No replacement proposal; dependent checks blocked.'})
                    continue
                # UI dismissal means no approval request. Verify across a new app instance.
                restarted = TestClient(create_app(catalog=catalog, db_path=db, model=model))
                current = restarted.get('/api/plans/latest').json()
                save({'language':language,'case':'dismiss_without_approval','passed':current['version']==before['version'] and current['meals']==before['meals'],
                      'limitation':'No cancellation endpoint: proposal remains stored, not revoked.'})
                response = client.post('/api/proposals/' + proposal['id'] + '/approve', json={'confirm':True})
                current = restarted.get('/api/plans/latest').json()
                changed = [(a,b) for a,b in zip(sorted(before['meals'],key=lambda m:(m['day'],m['meal'])), sorted(current['meals'],key=lambda m:(m['day'],m['meal']))) if a!=b]
                arithmetic = score(current['profile'], current['meals'], catalog)
                practical = practical_score(current['profile'], current['meals'], catalog)
                save({'language':language,'case':'approve_and_reload','status':response.status_code,
                      'passed':response.status_code==200 and current['version']==before['version']+1 and len(changed)==1 and changed[0][1]['day']==day and changed[0][1]['meal']=='dinner' and arithmetic['all_constraints_met'] and practical['practical_checks_met'],
                      'changed_slots':len(changed),'arithmetic':arithmetic,'practical':practical})
                duplicate = client.post('/api/proposals/' + proposal['id'] + '/approve', json={'confirm':True})
                save({'language':language,'case':'duplicate_approval','passed':duplicate.status_code==200 and duplicate.json()['version']==current['version']})
                started = time.perf_counter()
                result = client.post('/api/chat', json={**conversation,'text':prompts[2]})
                answer = result.json()
                save({'language':language,'case':'summary_after_save','status':result.status_code,
                      'seconds':round(time.perf_counter()-started,3),
                      'passed':result.status_code==200 and answer.get('action')=='summary' and answer.get('context',{}).get('plan_version')==current['version'], 'response':answer})
    record['finished_utc'] = datetime.now(timezone.utc).isoformat()
    out.write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')


if __name__ == '__main__':
    main()
