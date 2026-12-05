"""Browser regression against an isolated seeded instance; never target a user's live state."""
import json
import os
from pathlib import Path
import re

import httpx
from playwright.sync_api import sync_playwright, expect

BASE = os.getenv('BROWSER_TEST_URL', 'http://127.0.0.1:8014')
PASSCODE = os.environ['BROWSER_TEST_PASSCODE']


def main():
    report = {'base_url': BASE, 'checks': [], 'live_model': False}
    errors = []
    with httpx.Client(base_url=BASE, trust_env=False) as client:
        assert client.get('/api/catalog').status_code == 401
        client.post('/auth/login', json={'passcode': PASSCODE}).raise_for_status()
        catalog = client.get('/api/catalog').raise_for_status().json()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={'width': 390, 'height': 844})
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(BASE + '/mobile', wait_until='networkidle')
        expect(page.get_by_role('heading', name='Welcome to the team demo')).to_be_visible()
        page.get_by_label('Team passcode').fill(PASSCODE)
        page.get_by_role('button', name='Open PantryPilot').click()
        page.wait_for_url('**/mobile')
        page.wait_for_load_state('networkidle')
        for route in ('today', 'week', 'kitchen', 'kitchen/buy', 'me', 'avo', 'meal/dinner'):
            page.goto(BASE + '/mobile#/' + route, wait_until='networkidle')
            expect(page.locator('#view')).not_to_be_empty()
            assert not re.search('[\u4e00-\u9fff]', page.locator('#view').inner_text()), route
            assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), route
        report['checks'].append('all mobile routes load in English at 390px without overflow')
        page.goto(BASE + '/mobile#/meal/dinner', wait_until='networkidle')
        page.locator('#act-log').click()
        page.locator('[data-portion="1"]').click()
        expect(page.locator('#act-log')).to_contain_text('Ate it all')
        page.locator('#act-log').click()
        page.locator('#unlog').click()
        expect(page.locator('#act-log')).to_contain_text('Log meal')
        report['checks'].append('mobile meal log and undo run against real backend')
        # Rendering regression only: overlay a legacy title and each translated recipe onto
        # Today responses, without approving impossible reference-only recipes as meals.
        selected = {}
        def fixture(route):
            response = route.fetch()
            data = response.json()
            recipe = selected['recipe']
            meal = next(m for m in data['meals'] if m['meal'] == 'dinner')
            meal.update(recipe_id=recipe['id'], title=recipe['source_text']['title'])
            route.fulfill(response=response, json=data)
        page.route('**/api/today*', fixture)
        for recipe in (r for r in catalog['recipes'] if 'source_text' in r):
            selected['recipe'] = recipe
            page.reload(wait_until='networkidle')
            expect(page.get_by_role('heading', name=recipe['title'], exact=True)).to_be_visible()
            assert not re.search('[\u4e00-\u9fff]', page.locator('#view').inner_text()), recipe['id']
        page.screenshot(path='artifacts/cloud-mobile-english.png', full_page=True)
        page.unroute('**/api/today*', fixture)
        report['checks'].append('nine translated recipe detail views and legacy saved titles (render-only fixtures)')
        page.set_viewport_size({'width': 1440, 'height': 1000})
        page.goto(BASE + '/', wait_until='networkidle')
        expect(page.locator('#menu-body select')).to_have_count(21)
        assert not re.search('[\u4e00-\u9fff]', page.locator('#menu-body').inner_text())
        page.get_by_role('button', name='Recipe library', exact=True).click()
        expect(page.locator('#source-review-list > details')).to_have_count(len(catalog.get('reviewed_sources', [])))
        report['checks'].append('desktop saved menu and all source review schemas render')
        page.goto(BASE + '/mobile#/me', wait_until='networkidle')
        page.get_by_role('button', name='Sign out', exact=True).click()
        page.wait_for_url('**/login')
        assert page.request.get(BASE + '/api/profile').status == 401
        report['checks'].append('sign out removes authenticated browser access')
        browser.close()
    report.update(passed=not errors, page_errors=errors)
    Path('artifacts/cloud-browser-verification.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))
    assert not errors, errors


if __name__ == '__main__':
    main()
