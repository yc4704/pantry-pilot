"""Stage 4: USDA FoodData Central lookup. A fake HTTP client only; the live API is never called."""
import httpx
import pytest
from fastapi.testclient import TestClient

from app import nutrition_lookup as nl
from app.main import create_app
from test_vision import PNG


def nutrient(number, value, unit='G'):
    return {'nutrientNumber': number, 'value': value, 'unitName': unit}


def food(fdc_id, description, data_type, kcal=43, protein=0.5, carbs=3.6, fat=0, **extra):
    nutrients = [nutrient('208', kcal, 'KCAL'), nutrient('203', protein), nutrient('205', carbs), nutrient('204', fat)] if kcal is not None else []
    return {'fdcId': fdc_id, 'description': description, 'dataType': data_type, 'foodNutrients': nutrients, **extra}


BEER = [
    food(1, 'BEER', 'Branded', kcal=40, brandOwner='Q SPECTACULAR', servingSize=355, servingSizeUnit='ml'),
    food(2, 'Beer', 'Survey (FNDDS)'),
    food(3, 'Alcoholic beverage, beer, light', 'SR Legacy', kcal=29),
    food(4, 'Beer cheese soup', 'Branded', kcal=None),
    food(5, 'Root vegetables', 'Foundation'),
    food(6, 'Beer', 'Survey (FNDDS)'),
]


class FakeHttp:
    def __init__(self, status=200, foods=BEER, error=None):
        self.status, self.foods, self.error, self.calls = status, foods, error, []

    def __call__(self, url, params=None, headers=None, **kwargs):
        self.calls.append({'url': url, 'params': params, 'headers': headers})
        if self.error:
            raise self.error
        return httpx.Response(self.status, json={'foods': self.foods}, request=httpx.Request('GET', url))


@pytest.fixture
def keyed(monkeypatch):
    monkeypatch.setenv('FDC_API_KEY', 'test-only-key')


def service(tmp_path, http, clock=None):
    return nl.NutritionLookup(tmp_path / 'n.db', http_get=http, **({'clock': clock} if clock else {}))


def test_matches_rank_generic_first_and_carry_both_bases(tmp_path, keyed):
    http = FakeHttp()
    matches = service(tmp_path, http).lookup('Beer', {'amount': 355, 'unit': 'ml'})
    assert [m['fdc_id'] for m in matches] == [3, 2, 1]  # names the word; generic before branded; no dupes, no kcal-less
    light, _, branded = matches
    assert light['per_100g'] == {'kcal': 29.0, 'protein_g': 0.5, 'carbs_g': 3.6, 'fat_g': 0.0} and light['serving'] is None
    assert branded['serving'] == {'size': 355.0, 'unit': 'ml', 'grams': 355.0,
                                  'nutrition': {'kcal': 142.0, 'protein_g': 1.8, 'carbs_g': 12.8, 'fat_g': 0.0}}
    assert branded['basis'].startswith('100 ml') and light['for_amount']['kcal'] == 102.9
    # The key travels in a header, never in the URL or the query string.
    call = http.calls[0]
    assert call['headers'] == {'X-Api-Key': 'test-only-key'} and 'test-only-key' not in str(call['params']) + call['url']


def test_cache_serves_repeats_offline_and_expires(tmp_path, keyed):
    now = [1_000_000.0]
    http = FakeHttp()
    s = service(tmp_path, http, clock=lambda: now[0])
    first = s.lookup('beer')
    http.error = httpx.ConnectError('offline')
    assert s.lookup('  BEER ') == first and len(http.calls) == 1
    now[0] += nl.CACHE_SECONDS + 1
    assert s.lookup('beer') == []  # expired, and the API is down
    assert len(http.calls) == 2


@pytest.mark.parametrize('http', [FakeHttp(status=500), FakeHttp(error=httpx.ReadTimeout('slow')), FakeHttp(foods='not a list')])
def test_failures_return_empty_and_are_not_cached(tmp_path, keyed, http):
    s = service(tmp_path, http)
    assert s.lookup('beer') == []
    http.status, http.error, http.foods = 200, None, BEER
    s._paused_until = 0
    assert s.lookup('beer')  # the failure was not cached


def test_rate_limit_pauses_lookups_for_an_hour(tmp_path, keyed):
    now = [0.0]
    http = FakeHttp(status=429)
    s = service(tmp_path, http, clock=lambda: now[0])
    assert s.lookup('beer') == []
    http.status = 200
    assert s.lookup('kimchi') == [] and len(http.calls) == 1  # paused, no request sent
    now[0] += nl.RATE_LIMIT_PAUSE + 1
    assert s.lookup('kimchi') and len(http.calls) == 2


def test_no_key_returns_empty_without_calling(tmp_path, monkeypatch):
    monkeypatch.setenv('FDC_API_KEY', '')
    http = FakeHttp()
    assert service(tmp_path, http).lookup('beer') == [] and http.calls == []


def test_amount_hint_only_scales_weight_and_volume():
    match = {'per_100g': {'kcal': 50, 'protein_g': 2, 'carbs_g': 5, 'fat_g': 1}}
    assert nl.for_amount(match, 2, 'oz') == {'kcal': 28.3, 'protein_g': 1.1, 'carbs_g': 2.8, 'fat_g': 0.6}
    assert nl.for_amount(match, 1, 'bottle') is None and nl.for_amount(match, 0, 'g') is None


def test_lookup_endpoint(tmp_path, keyed):
    client = TestClient(create_app(db_path=tmp_path / 't.db', nutrition_http=FakeHttp()))
    body = client.post('/api/nutrition/lookup', json={'query': 'beer', 'amount': 100, 'unit': 'g'}).json()
    assert body['configured'] and body['attribution'] == 'USDA FoodData Central'
    assert body['matches'][0]['for_amount']['kcal'] == 29.0
    assert client.post('/api/nutrition/lookup', json={'query': ''}).status_code == 422


def test_label_reading_is_a_confirmable_draft(tmp_path, monkeypatch):
    from app import vision
    monkeypatch.setenv('ZHIPU_API_KEY', 'test-only-secret')
    monkeypatch.setattr(vision.ZhipuVision, '_ask', lambda self, image, prompt, max_tokens=1800: {
        'readable': True, 'serving_size': 240, 'serving_unit': 'ml', 'kcal': 120, 'protein_g': 3, 'carbs_g': 16, 'fat_g': 5, 'note': ''})
    client = TestClient(create_app(db_path=tmp_path / 't.db'))
    before = client.get('/api/pantry').json()['version']
    body = client.post('/api/nutrition/label', content=PNG, headers={'content-type': 'image/png'}).json()
    assert body['requires_confirmation'] and body['label']['kcal'] == 120 and body['label']['serving_unit'] == 'ml'
    assert client.get('/api/pantry').json()['version'] == before
    monkeypatch.setattr(vision.ZhipuVision, '_ask', lambda self, image, prompt, max_tokens=1800: {'readable': True, 'kcal': -5})
    assert client.post('/api/nutrition/label', content=PNG, headers={'content-type': 'image/png'}).status_code == 502
