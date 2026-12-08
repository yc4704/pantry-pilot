"""Check that Avo corrects a misclassified lunch and honors a manual meal change."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from fastapi.testclient import TestClient

from app.main import create_app
from evaluation.v1.common import NoUsda, TODAY, TZ, client, fixed_clock, ok, plan_and_approve, save_profile
from scripts.seed_mobile_demo import DEMO_PROFILE


class WrongSlotModel:
    name, provider = 'wrong-slot fixture', 'mock'

    def ready(self):
        return True

    def complete(self, messages, schema):
        assert schema.__name__ == 'ChatIntent'
        return json.dumps({'action': 'custom_dish', 'date': TODAY, 'meal': 'dinner',
                           'recipe_id': None, 'dish_name': '番茄炒蛋'})


def main():
    from playwright.sync_api import expect, sync_playwright

    with TemporaryDirectory() as folder, fixed_clock(), sync_playwright() as playwright:
        db = Path(folder) / 'meals.db'
        seed = client(db)
        profile = {**DEMO_PROFILE, 'onboarded_at': '2026-12-08T12:00:00Z'}
        save_profile(seed, profile)
        _, approved = plan_and_approve(seed, profile)
        assert approved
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
            expect(page.get_by_role('heading', name=f'Change {meal}', exact=True)).to_be_visible()
            page.locator('#change-cancel').click()
        assert ok(api.get('/api/plans/latest'))['version'] == approved['version']
        browser.close()
    print('The lunch wording overrides the model; the card opens the selected meal review without saving.')


if __name__ == '__main__':
    main()
