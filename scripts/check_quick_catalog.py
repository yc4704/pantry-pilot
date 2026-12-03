"""Recheck the unchanged failing profile through real HTTP, without a new LLM call.

This is deterministic tool-repair evidence using an archived real model draft,
not a successful fresh GLM request. Never approves or overwrites a saved plan.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from app.agent import shortlist
from app.core import load_catalog
from app.practical import repair_week
from app.schemas import Meal, Profile
from evaluation.independent import score, practical_score


def main():
    archived=json.loads((ROOT/'artifacts/glm-text-smoke-20261203T214102Z.json').read_text(encoding='utf-8'))
    old=next(c['result'] for c in archived['cases'] if c['case']=='changed_requirements')
    profile=Profile(**old['profile']); catalog=load_catalog()
    new_ids={r['id'] for r in json.loads((ROOT/'data/quick_supplement.json').read_text(encoding='utf-8'))['recipes']}
    meals,event=repair_week(profile,[Meal(**m) for m in old['meals']],catalog,shortlist(profile,catalog))
    payload=[m.model_dump() for m in meals]
    report={'method':'Deterministic repair of archived GLM draft, real manual HTTP endpoints; NOT a fresh AI response.',
            'profile':profile.model_dump(),'meals':payload,'tool':event,
            'numerical':score(profile.model_dump(),payload,catalog),'quality':practical_score(profile.model_dump(),payload,catalog),
            'new_recipes_used':sorted({m.recipe_id for m in meals}&new_ids)}
    assert profile.model_dump()==old['profile']
    assert report['numerical']['all_constraints_met'] and report['quality']['practical_checks_met']
    with httpx.Client(base_url='http://127.0.0.1:8000',timeout=60,trust_env=False) as client:
        live=client.get('/api/catalog').raise_for_status().json()
        assert live==catalog, 'Rebuild app before testing; live and local catalogs differ.'
        before=client.get('/api/plans/latest').raise_for_status().json()
        response=client.post('/api/proposals/manual',json={'profile':profile.model_dump(),'meals':payload}).raise_for_status().json()
        assert response['assessment']['passed']
        report['http_result']={'status':response['status'],'assessment':response['assessment']}
        zero=profile.model_dump()|{'budget':0,'pantry':[]}
        failed=client.post('/api/proposals/manual',json={'profile':zero,'meals':payload}).raise_for_status().json()
        assert not failed['assessment']['passed']
        rejection=client.post('/api/proposals/'+failed['id']+'/approve',json={'confirm':True})
        assert rejection.status_code==422
        report['zero_budget_approval_status']=rejection.status_code
        report['saved_plan_unchanged']=before==client.get('/api/plans/latest').raise_for_status().json()
        assert report['saved_plan_unchanged']
    path=ROOT/'artifacts'/('quick-catalog-http-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'evidence':path.name,'cost':report['numerical']['purchase_cost'],'quality':report['quality'],
                      'new_recipes_used':report['new_recipes_used'],'saved_plan_unchanged':report['saved_plan_unchanged']},ensure_ascii=False))


if __name__=='__main__':
    main()
