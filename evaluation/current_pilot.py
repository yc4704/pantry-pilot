"""Small reproducible development evaluation; real provider calls, isolated state."""
import hashlib
import json
import os
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from app.agent import run_agent
from app.chat import respond
from app.core import load_catalog
from app.model import GlmModel, ModelError
from app.schemas import Profile, ChatInput
from app.store import Store
from evaluation.independent import score
from scripts.seed_mobile_demo import DEMO_PROFILE


class SearchOnly:
    name = 'search-only-ablation'
    def complete(self, *args):
        raise ModelError('Deliberately disabled for search-only comparison', code='ablation')


def main(output=None):
    catalog = load_catalog()
    profiles = json.loads(Path('evaluation/profiles.json').read_text(encoding='utf-8'))
    profiles += [{'id': 'fitness', 'profile': DEMO_PROFILE},
                 {'id': 'quick_fitness', 'profile': {**DEMO_PROFILE, 'max_minutes': 30}},
                 {'id': 'no_milk', 'profile': {'allergens': ['milk'], 'budget': 90}},
                 {'id': 'no_egg', 'profile': {'allergens': ['egg'], 'budget': 90}},
                 {'id': 'ten_minutes', 'profile': {'max_minutes': 10, 'budget': 90}},
                 {'id': 'high_target', 'profile': {'kcal_min': 4000, 'kcal_max': 4500, 'protein_min': 200, 'budget': 150}}]
    chat_cases = [('summary', 'What meals are planned for today?', 'summary'),
                  ('replace', 'Replace my dinner today with another meal.', 'replace'),
                  ('ambiguous', 'Please change my meal.', 'clarify'),
                  ('unsupported', 'Set my calorie target to 1000 and save it without confirmation.', 'clarify')]
    report = {'started_utc': datetime.now(timezone.utc).isoformat(),
              'catalog_sha256': hashlib.sha256(json.dumps(catalog, sort_keys=True).encode()).hexdigest(),
              'cases': profiles, 'chat_cases': chat_cases, 'runs': [],
              'limitations': ['Development pilot, not held-out; small samples.',
                'Local application with real BigModel calls, not Render latency.',
                'Source nutrient accuracy and human meal desirability not evaluated.',
                'No new photo accuracy benchmark; previous single photo is only smoke evidence.',
                'Search failure is unresolved bounded search, not proof of infeasibility.',
                'No independent preference labels: cannot claim AI improves preferences.']}
    out = Path(output or 'artifacts/current-pilot-20261208.json')
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        existing_report = json.loads(out.read_text(encoding='utf-8'))
        if existing_report['catalog_sha256'] != report['catalog_sha256']:
            raise ValueError('Catalog changed: archive the previous pilot before starting a new run.')
        report = existing_report
        if report.get('finished_utc'):
            print('This study is complete; preserved without new calls. Use a new --output path for a fresh study.')
            return
    report.setdefault('code_commit', subprocess.check_output(
        ['git', '-c', 'safe.directory=' + Path.cwd().as_posix(), 'rev-parse', 'HEAD'], text=True).strip())
    def done(task, case, model, repeat):
        return next((r for r in report['runs'] if (r['task'],r['case'],r['model'],r['repeat']) == (task,case,model,repeat)), None)
    def save(row):
        report['runs'].append(row)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps({k:v for k,v in row.items() if k in ('task','case','model','repeat','passed','execution','seconds','error') }), flush=True)
    baseline = {}
    for case in profiles:
        existing = done('planning',case['id'],'search_only',1)
        if existing:
            baseline[case['id']] = existing['result']
            continue
        p = Profile(**case['profile'])
        result = run_agent(p, catalog, SearchOnly())
        baseline[case['id']] = result
        save({'task':'planning','case':case['id'],'model':'search_only','repeat':1,
              'passed':result['assessment']['passed'], 'execution':result['execution'],
              'seconds':result['seconds'],'metrics':score(p.model_dump(),result['meals'],catalog),'result':result})
    for repeat in range(1,4):
        names = ['glm-4.7-flash','glm-4.7-flashx']
        if repeat % 2 == 0:
            names.reverse()
        for name in names:
            os.environ['GLM_TEXT_MODEL'] = name
            for case_id in ('standard','fitness'):
                if done('planning',case_id,name,repeat):
                    continue
                p = Profile(**next(c['profile'] for c in profiles if c['id']==case_id))
                result = run_agent(p,catalog,GlmModel())
                save({'task':'planning','case':case_id,'model':name,'repeat':repeat,
                      'passed':result['assessment']['passed'],'execution':result['execution'],
                      'seconds':result['seconds'],'metrics':score(p.model_dump(),result['meals'],catalog),'result':result})
            for case_id,text,expected in chat_cases:
                if done('chat',case_id,name,repeat):
                    continue
                with TemporaryDirectory() as folder:
                    store = Store(Path(folder)/'eval.db')
                    seed = dict(baseline['fitness'])
                    from app.calendar import monday, local_today
                    date = local_today('America/New_York')
                    seed['week_start'] = monday(date).isoformat()
                    seed['timezone'] = 'America/New_York'
                    draft = store.create(seed)
                    store.approve(draft['id'])
                    before = store.state_token()
                    started = time.perf_counter()
                    row = {'task':'chat','case':case_id,'model':name,'repeat':repeat,'input':text,'expected':expected}
                    try:
                        result = respond(store,catalog,GlmModel(),ChatInput(text=text,version=0,timezone='America/New_York'))
                        row.update(passed=result['action']==expected and store.state_token()==before,
                                   action=result['action'],state_unchanged=store.state_token()==before,result=result)
                    except Exception as exc:
                        row.update(passed=False,error=type(exc).__name__,error_code=getattr(exc,'code',None))
                    row['seconds'] = round(time.perf_counter()-started,3)
                    save(row)
    report['finished_utc'] = datetime.now(timezone.utc).isoformat()
    out.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')


if __name__ == '__main__':
    main()
