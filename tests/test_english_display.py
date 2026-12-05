import copy
import re
import pytest

from fastapi.testclient import TestClient
from app.core import load_catalog
from app.main import create_app


def test_api_english_display_preserves_all_recipe_facts(tmp_path):
    raw = load_catalog()
    before = copy.deepcopy(raw)
    with TestClient(create_app(catalog=raw, db_path=tmp_path / 'english.db')) as client:
        shown = client.get('/api/catalog').json()
    chinese = re.compile('[\u4e00-\u9fff]')
    for original, recipe in zip(raw['recipes'], shown['recipes']):
        assert not chinese.search(recipe['title']), recipe['id']
        assert not chinese.search(' '.join(recipe['instructions'])), recipe['id']
        for key, value in original.items():
            if key not in ('title', 'instructions'):
                assert recipe[key] == value, (recipe['id'], key)
    for key, original in raw['ingredients'].items():
        assert not chinese.search(shown['ingredients'][key]['name']), key
        for field, value in original.items():
            if field != 'name':
                assert shown['ingredients'][key][field] == value
    assert raw == before == load_catalog()


def test_changed_source_cannot_silently_use_stale_translation(tmp_path):
    raw = load_catalog()
    recipe = next(r for r in raw['recipes'] if r['id'] == 'cn-zucchini-egg-rice')
    recipe['instructions'] = ['Changed recipe with different preparation.']
    with pytest.raises(ValueError, match='translation'):
        create_app(catalog=raw, db_path=tmp_path / 'stale.db')
