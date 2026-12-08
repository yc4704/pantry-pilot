"""Check Avo's meal selection and the swap sheet when a requested dish is blocked."""
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from fastapi.testclient import TestClient

from app import calendar
from app.main import create_app
from evaluation.v1.common import NoUsda, TZ, fixed_clock, ok
from scripts.seed_mobile_demo import ensure_demo_week


class WrongSlotModel:
    name, provider = 'wrong-slot fixture', 'mock'

    def ready(self):
        return True

    def complete(self, messages, schema):
        assert schema.__name__ == 'ChatIntent'
        return json.dumps({'action': 'custom_dish', 'date': calendar.local_today(TZ).isoformat(), 'meal': 'dinner',
                           'recipe_id': None, 'dish_name': '番茄炒蛋'})


def main():
    from playwright.sync_api import expect, sync_playwright

    with TemporaryDirectory() as folder, fixed_clock(datetime(2026, 12, 8, 17, tzinfo=timezone.utc)), sync_playwright() as playwright:
        db = Path(folder) / 'meals.db'
        ensure_demo_week(db, TZ)
        api = TestClient(create_app(db_path=db, model=WrongSlotModel(), nutrition_http=NoUsda(), demo_db=''))
        browser = playwright.chromium.launch(executable_path=os.getenv('PLAYWRIGHT_CHROMIUM_EXECUTABLE') or None)
        page = browser.new_page(viewport={'width': 390, 'height': 844}, timezone_id=TZ)

        def dispatch(route):
            request = route.request
            url = urlsplit(request.url)
            if url.netloc != 'pantry.test':
                route.abort()
                return
            response = api.request(request.method, url.path + ('?' + url.query if url.query else ''),
                                   content=request.post_data_buffer,
                                   headers={k: v for k, v in request.headers.items() if k in ('content-type', 'accept')})
            route.fulfill(status=response.status_code, body=response.content,
                          headers={k: v for k, v in response.headers.items() if k != 'content-length'})

        page.route('**/*', dispatch)
        page.goto('http://pantry.test/mobile#/avo')
        page.locator('#chat-text').fill('我中午想吃番茄炒蛋')
        page.locator('#chat-text').press('Enter')
        picker = page.get_by_role('combobox', name='Meal to add dish to')
        expect(picker).to_have_value('lunch')
        for meal in ('lunch', 'dinner'):
            picker.select_option(meal)
            with page.expect_request(lambda req: '/api/proposals/replace-options' in req.url) as request:
                page.get_by_role('button', name='Use that').click()
            assert request.value.post_data_json['meal'] == meal
            assert request.value.post_data_json['requested_recipe_id'] == 'cn-tomato-egg-quick-rice'
            expect(page.get_by_role('heading', name=f'Change {meal}', exact=True)).to_be_visible()
            if meal == 'lunch':
                expect(page.get_by_text('Dinner already has Tomato egg rice with chicken.', exact=False)).to_be_visible()
                expect(page.get_by_text('No dishes match this search.')).to_have_count(0)
                page.get_by_role('button', name='Change dinner').click()
                expect(page.get_by_role('heading', name='Change dinner', exact=True)).to_be_visible()
            page.locator('#change-cancel').click()
        assert ok(api.get('/api/plans/latest'))['version'] == 1

        picker.select_option('lunch')
        page.get_by_role('button', name='Use that').click()
        page.get_by_role('button', name='Change dinner').click()
        expect(page.get_by_role('heading', name='Change dinner', exact=True)).to_be_visible()
        page.locator('#change-save').click()
        expect(page.get_by_text('Saved. Dinner is now', exact=False)).to_be_visible()

        page.goto('http://pantry.test/mobile#/avo')
        page.reload()
        page.locator('#chat-text').fill('我中午想吃番茄炒蛋')
        page.locator('#chat-text').press('Enter')
        page.get_by_role('button', name='Use that').last.click()
        expect(page.get_by_role('heading', name='Change lunch', exact=True)).to_be_visible()
        expect(page.get_by_role('button', name='Change dinner')).to_have_count(0)
        page.locator('#change-save').click()
        expect(page.get_by_text('Saved. Lunch is now Tomato egg with ready-cooked rice', exact=False)).to_be_visible()
        plan = ok(api.get('/api/plans/latest'))
        assert any(m['day'] == 2 and m['meal'] == 'lunch' and m['recipe_id'] == 'cn-tomato-egg-quick-rice'
                   for m in plan['meals'])
        browser.close()
    print('Avo explained the dinner conflict and saved tomato egg rice for lunch after dinner was changed.')


if __name__ == '__main__':
    main()
