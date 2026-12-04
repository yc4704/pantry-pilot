from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.main import create_app


# Tiny public-format test image; not a real ingredient recognition benchmark.
buffer = BytesIO()
Image.new('RGB', (2, 2), 'white').save(buffer, format='PNG')
PNG = buffer.getvalue()


def test_photo_status_missing_key_is_explicit_and_manual_app_works(tmp_path, catalog, monkeypatch):
    monkeypatch.setenv('ZHIPU_API_KEY', '')
    client = TestClient(create_app(catalog=catalog, db_path=tmp_path / 'test.db'))
    response = client.get('/api/vision-status')
    assert response.status_code == 200
    assert response.json()['configured'] is False
    assert client.post('/api/pantry/recognize', content=PNG, headers={'content-type': 'image/png'}).status_code == 503
    assert client.get('/api/catalog').status_code == 200


@pytest.mark.parametrize('content,media_type,expected', [
    (b'<svg>not a photo</svg>', 'image/svg+xml', 415),
    (b'not a real image', 'image/png', 422),
    (b'x' * (5 * 1024 * 1024 + 1), 'image/png', 413),
], ids=['unsupported-format', 'invalid-image', 'oversize'])
def test_reject_invalid_upload_before_provider_call(tmp_path, catalog, content, media_type, expected):
    client = TestClient(create_app(catalog=catalog, db_path=tmp_path / 'test.db'))
    response = client.post('/api/pantry/recognize', content=content, headers={'content-type': media_type})
    assert response.status_code == expected


def test_recognition_is_only_a_draft_and_unknown_mapping_is_not_inventory(tmp_path, catalog, monkeypatch):
    from app import vision
    monkeypatch.setenv('ZHIPU_API_KEY', 'test-only-secret')
    monkeypatch.setattr(vision.ZhipuVision, 'complete', lambda self, image, ingredients: {
        'items': [{'name': '鸡蛋', 'ingredient_id': 'egg', 'note': 'Check raw/cooked state'},
                  {'name': '陌生蔬菜', 'ingredient_id': 'invented', 'note': 'Uncertain'}]})
    client = TestClient(create_app(catalog=catalog, db_path=tmp_path / 'test.db'))
    response = client.post('/api/pantry/recognize', content=PNG, headers={'content-type': 'image/png'})
    assert response.status_code == 200
    body = response.json()
    assert body['requires_confirmation'] is True
    assert body['items'][0]['ingredient_id'] == 'egg'
    assert body['items'][1]['ingredient_id'] is None
    assert all('quantity' not in item for item in body['items'])
    assert 'test-only-secret' not in response.text
    assert client.get('/api/plans/latest').json() is None


def test_photo_preserves_existing_saved_plan(tmp_path, catalog, profile, meals, monkeypatch):
    from app import vision
    monkeypatch.setenv('ZHIPU_API_KEY', 'test-only-secret')
    monkeypatch.setattr(vision.ZhipuVision, 'complete', lambda *args: {'items': []})
    client = TestClient(create_app(catalog=catalog, db_path=tmp_path / 'test.db'))
    proposal = client.post('/api/proposals/manual', json={'profile': profile, 'meals': meals}).json()
    assert client.post('/api/proposals/' + proposal['id'] + '/approve', json={'confirm': True}).status_code == 200
    before = client.get('/api/plans/latest').json()
    assert client.post('/api/pantry/recognize', content=PNG, headers={'content-type': 'image/png'}).status_code == 200
    assert client.get('/api/plans/latest').json() == before


def test_provider_payload_uses_free_model_and_normalized_image(catalog, monkeypatch):
    import httpx
    from app import vision
    monkeypatch.setenv('ZHIPU_API_KEY', 'test-secret')
    def post(url, **kwargs):
        assert url == 'https://open.bigmodel.cn/api/paas/v4/chat/completions'
        assert kwargs['headers']['Authorization'] == 'Bearer test-secret'
        body = kwargs['json']
        assert body['model'] == 'glm-4.6v-flash'
        assert body['thinking'] == {'type': 'disabled'}
        import base64
        photo = base64.b64decode(body['messages'][0]['content'][0]['image_url']['url'], validate=True)
        assert Image.open(BytesIO(photo)).format == 'JPEG'
        return httpx.Response(200, request=httpx.Request('POST', url), json={
            'choices': [{'finish_reason': 'stop', 'message': {'content': '{"items":[]}'}}]})
    monkeypatch.setattr(vision.httpx, 'post', post)
    assert vision.ZhipuVision().recognize(PNG, catalog['ingredients'])['items'] == []


@pytest.mark.parametrize('status,expected', [(401, 503), (403, 503), (429, 429), (500, 502)])
def test_provider_errors_do_not_leak_credentials_or_raw_response(tmp_path, catalog, monkeypatch, status, expected):
    import httpx
    from app import vision
    monkeypatch.setenv('ZHIPU_API_KEY', 'test-secret')
    monkeypatch.setattr(vision.httpx, 'post', lambda url, **kwargs: httpx.Response(
        status, request=httpx.Request('POST', url), text='test-secret private-image-data'))
    client = TestClient(create_app(catalog=catalog, db_path=tmp_path / 'test.db'))
    response = client.post('/api/pantry/recognize', content=PNG, headers={'content-type': 'image/png'})
    assert response.status_code == expected
    assert 'test-secret' not in response.text
    assert 'private-image-data' not in response.text


def test_malformed_model_json_is_visible_error(tmp_path, catalog, monkeypatch):
    from app import vision
    monkeypatch.setattr(vision.ZhipuVision, 'complete', lambda *args: {'items': [{'name': 'egg', 'quantity': 500}]})
    client = TestClient(create_app(catalog=catalog, db_path=tmp_path / 'test.db'))
    response = client.post('/api/pantry/recognize', content=PNG, headers={'content-type': 'image/png'})
    assert response.status_code == 502
    assert 'quantity' not in response.text


def test_image_metadata_is_removed():
    from app.vision import normalize_image
    image = Image.new('RGB', (3, 3))
    exif = Image.Exif()
    exif[315] = 'private photographer name'
    source = BytesIO()
    image.save(source, format='JPEG', exif=exif)
    assert not Image.open(BytesIO(normalize_image(source.getvalue()))).getexif()


def test_provider_timeout_is_visible_error(tmp_path, catalog, monkeypatch):
    import httpx
    from app import vision
    def timeout(*args, **kwargs):
        raise httpx.ReadTimeout('test-secret private-image')
    monkeypatch.setenv('ZHIPU_API_KEY', 'test-secret')
    monkeypatch.setattr(vision.httpx, 'post', timeout)
    client = TestClient(create_app(catalog=catalog, db_path=tmp_path / 'test.db'))
    response = client.post('/api/pantry/recognize', content=PNG, headers={'content-type': 'image/png'})
    assert response.status_code == 504
    assert 'test-secret' not in response.text
