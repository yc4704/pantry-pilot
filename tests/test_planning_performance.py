import json
from pathlib import Path

from app.core import load_catalog, retrieve, assess
from app.practical import repair_week
from app.schemas import Profile
from scripts.seed_mobile_demo import DEMO_PROFILE


def test_demo_ranking_preserved_with_lazy_feasibility_checks():
    profile, catalog = Profile(**DEMO_PROFILE), load_catalog()
    meals, event = repair_week(profile, [], catalog, retrieve(profile, catalog))
    baseline = json.loads((Path(__file__).parent / 'fixtures/planner-baseline-20261208.json').read_text())
    assert [m.model_dump() for m in meals] == baseline['meals']
    assert assess(profile, meals, catalog)['passed']
    assert event['feasibility_checks'] < event['ranked_options'] / 5
