"""Real browser regression checks against a separately started test app.

Run with STATE_DB=state/browser-test.db and server on 8002. Does not call the LLM.
"""
import itertools
import json
import math
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright, expect

BASE = 'http://127.0.0.1:8002'


def main():
    catalog = httpx.get(BASE + '/api/catalog', trust_env=False).json()
    # Known feasible source-grounded fixture for UI assertions, not an AI result.
    selected = [next(r for r in catalog['recipes'] if r['id']==rid) for rid in (
        'medlineplus:skillet-granola', 'cn-cauliflower-rice-egg', 'medlineplus:stir-fried-beef-and-potatoes')]
    kcal = sum(r['nutrition_per_serving']['kcal'] * 2 for r in selected)
    protein = sum(r['nutrition_per_serving']['protein_g'] * 2 for r in selected)
    profile = {'budget': 500, 'kcal_min': max(500, math.floor(kcal) - 50),
               'kcal_max': max(550, math.ceil(kcal) + 50), 'protein_min': max(0, math.floor(protein) - 1)}
    meals = [{'day': day, 'meal': slot, 'recipe_id': r['id'], 'servings': 2}
             for day in range(1, 8) for slot, r in zip(('breakfast','lunch','dinner'), selected)]
    fixture = httpx.post(BASE + '/api/proposals/manual', json={'profile': profile, 'meals': meals}, trust_env=False).json()
    assert fixture['assessment']['passed'], fixture
    httpx.post(BASE + f'/api/proposals/{fixture["id"]}/approve', json={'confirm': True}, trust_env=False).raise_for_status()
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={'width': 1440, 'height': 1100}, device_scale_factor=1)
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(BASE, wait_until='networkidle')
        expect(page.locator('#plan-state')).to_contain_text('Saved plan')
        expect(page.locator('#menu-body select')).to_have_count(21)
        expect(page.locator('#approve')).to_be_enabled()
        expect(page.get_by_label('Mon lunch recipe')).to_have_value('cn-cauliflower-rice-egg')
        page.get_by_role('button', name='Recipe library').click()
        expect(page.locator('#source-review-list > details')).to_have_count(60)
        expect(page.locator('#catalog-counts')).to_contain_text('23 selectable')
        page.get_by_role('button', name='Weekly menu', exact=True).click()
        portion = page.get_by_label('Mon breakfast servings')
        portion.fill('0')
        portion.press('Tab')
        expect(page.locator('#approve')).to_be_disabled()
        expect(page.locator('#cost')).to_have_text('—')
        portion.fill('2')
        portion.press('Tab')
        page.locator('#check').click()
        expect(page.locator('#approve')).to_be_enabled(timeout=10000)
        # Invalid pantry amount must fail before any request and never silently become zero.
        page.get_by_role('button', name='Pantry & prices').click()
        stock = page.locator('.stock').first
        stock.fill('-1')
        stock.press('Tab')
        page.get_by_role('button', name='Weekly menu', exact=True).click()
        count = []
        page.on('request', lambda request: count.append(request.url) if '/api/proposals/manual' in request.url else None)
        page.locator('#check').click()
        expect(page.locator('#notice')).to_contain_text('nonnegative')
        assert not count, count
        page.get_by_role('button', name='Pantry & prices').click()
        stock.fill('0')
        stock.press('Tab')
        page.get_by_role('button', name='Weekly menu', exact=True).click()
        page.locator('#check').click()
        expect(page.locator('#approve')).to_be_enabled(timeout=10000)
        page.locator('#approve').click()
        expect(page.locator('#notice')).to_contain_text('Plan saved')
        page.screenshot(path='artifacts/browser-desktop.png', full_page=True)
        page.set_viewport_size({'width':390,'height':844})
        page.screenshot(path='artifacts/browser-mobile.png', full_page=True)
        assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), 'Page overflow'
        assert not errors, errors
        browser.close()
    Path('artifacts/browser-check.json').write_text(json.dumps({'passed': True,
        'checks': ['new English and Chinese recipes rendered in saved menu', 'all 60 review decisions visible', '23 selectable meal options', '21 editable slots', 'invalid portion invalidates approval',
                   'negative pantry rejected before request', 'manual check and save without LLM', 'mobile no page overflow', 'no JS errors'],
        'fixture': 'Manual source-grounded test fixture; not an AI-generated plan', 'profile': profile}, indent=2), encoding='utf-8')
    print('Browser checks passed')


if __name__ == '__main__':
    main()
