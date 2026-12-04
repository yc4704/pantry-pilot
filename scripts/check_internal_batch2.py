"""Coverage and real local HTTP checks; no live GLM call or saved-plan mutation."""
import copy
import json
import sys
from pathlib import Path

import httpx

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from app.core import load_catalog, retrieve, assess
from app.agent import shortlist
from app.quality import portion_options, meal_energy_ok
from app.practical import repair_week
from app.schemas import Profile, Meal
from evaluation.independent import score, practical_score


def coverage(c,p):
    return {slot:[r['id'] for r in retrieve(p,c) if slot in r['meal_types'] and
                  any(meal_energy_ok(p,r,q,slot) for q in portion_options(r,c))]
            for slot in ('breakfast','lunch','dinner')}


def main():
    c=load_catalog()
    batch=json.loads((ROOT/'data/internal_batch2.json').read_text(encoding='utf8'))
    new={r['id'] for r in batch['recipes']}
    before=copy.deepcopy(c);before['recipes']=[r for r in c['recipes'] if r['id'] not in new]
    report={'scope':'Deterministic catalog/weekly repair + real local HTTP. No fresh GLM inference; no source taste/kitchen-time validation.',
            'counts':{'recipes':len(c['recipes']),'ingredients':len(c['ingredients']),
                      'standalone':sum(bool(portion_options(r,c)) for r in c['recipes']),
                      'review_events':len(c['reviewed_sources']),
                      'unique_reviewed_sources':len({r['id'] for r in c['reviewed_sources']})},'coverage':{},'weekly':{}}
    for name,kw in [('baseline',{}),('30min',{'max_minutes':30}),
                    ('30min_no_milk',{'max_minutes':30,'allergens':['milk']}),
                    ('30min_no_soy',{'max_minutes':30,'allergens':['soy']}),
                    ('30min_no_egg',{'max_minutes':30,'allergens':['egg']}),
                    ('30min_no_wheat',{'max_minutes':30,'allergens':['wheat']})]:
        p=Profile(**kw)
        report['coverage'][name]={'profile':p.model_dump(),'before':coverage(before,p),'after':coverage(c,p)}
    archived=json.loads((ROOT/'artifacts/glm-text-smoke-20261203T214102Z.json').read_text(encoding='utf8'))
    for name in ('initial','changed_requirements'):
        old=next(case['result'] for case in archived['cases'] if case['case']==name)
        p=Profile(**old['profile']); snapshot=p.model_dump()
        meals,event=repair_week(p,[Meal(**m) for m in old['meals']],c,shortlist(p,c))
        payload=[m.model_dump() for m in meals]
        report['weekly'][name]={'profile':snapshot,'meals':payload,'repair_event':event,
             'assessment':assess(p,meals,c),'independent':score(snapshot,payload,c),
             'practical':practical_score(snapshot,payload,c),'new_recipes_used':sorted({m.recipe_id for m in meals}&new)}
        assert p.model_dump()==snapshot
        assert report['weekly'][name]['assessment']['passed']
        assert report['weekly'][name]['independent']['all_constraints_met']
        assert report['weekly'][name]['practical']['practical_checks_met']
        assert report['weekly'][name]['new_recipes_used']
    with httpx.Client(base_url='http://127.0.0.1:8000',timeout=60,trust_env=False) as client:
        assert client.get('/api/catalog').raise_for_status().json()==c
        saved=client.get('/api/plans/latest').raise_for_status().json()
        for rid in sorted(new):
            r=next(r for r in c['recipes'] if r['id']==rid)
            meal=Meal(day=1,meal=r['meal_types'][0],recipe_id=rid,servings=c['meal_quality_policy']['recipes'][rid]['preferred'])
            response=client.post('/api/assess',json={'profile':Profile().model_dump(),'meals':[meal.model_dump()]}).raise_for_status().json()
            assert not ({'unknown_recipe','missing_price','meal_type','portion_range','standalone_meal'} & {v['code'] for v in response['violations']})
        for case in report['weekly'].values():
            result=client.post('/api/proposals/manual',json={'profile':case['profile'],'meals':case['meals']}).raise_for_status().json()
            assert result['assessment']['passed']
            case['http_status']=result['status']
        case=report['weekly']['changed_requirements']
        bad=client.post('/api/proposals/manual',json={'profile':case['profile']|{'budget':0,'pantry':[]},'meals':case['meals']}).raise_for_status().json()
        rejection=client.post('/api/proposals/'+bad['id']+'/approve',json={'confirm':True})
        assert rejection.status_code==422
        assert saved==client.get('/api/plans/latest').raise_for_status().json()
        report['http']={'catalog_matches':True,'new_meals_assessed':len(new),'zero_budget_approval_status':422,'saved_plan_unchanged':True}
    path=ROOT/'artifacts/internal-batch2-verification.json'
    path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({'counts':report['counts'],'coverage':{k:{stage:{s:len(ids) for s,ids in v[stage].items()} for stage in ('before','after')} for k,v in report['coverage'].items()},
        'weekly':{k:{'cost':v['assessment']['estimated_purchase_cost'],'new_recipes_used':v['new_recipes_used'],'http_status':v['http_status']} for k,v in report['weekly'].items()},'http':report['http']},ensure_ascii=False))


if __name__=='__main__':
    main()
