"""Browser regression for a stale profile popup, using a temporary database and no providers."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from evaluation.v1.common import client, ok


def main():
    from playwright.sync_api import expect, sync_playwright

    with TemporaryDirectory() as folder, sync_playwright() as playwright:
        api = client(Path(folder) / 'profile.db')
        state = ok(api.get('/api/profile'))
        profile = {**state['profile'], 'name': 'Before conflict', 'onboarded_at': '2026-12-08T12:00:00Z'}
        ok(api.put('/api/profile', json={'profile': profile, 'version': state['version']}))
        browser = playwright.chromium.launch(executable_path=os.getenv('PLAYWRIGHT_CHROMIUM_EXECUTABLE') or None)
        page = browser.new_page(viewport={'width': 390, 'height': 844})
        conflicted = False

        def dispatch(route):
            nonlocal conflicted
            request = route.request
            url = urlsplit(request.url)
            if url.netloc != 'pantry.test':
                route.abort()
                return
            if request.method == 'PUT' and url.path == '/api/profile' and not conflicted:
                current = ok(api.get('/api/profile'))
                changed = {**current['profile'], 'name': 'Saved in another tab'}
                ok(api.put('/api/profile', json={'profile': changed, 'version': current['version']}))
                conflicted = True
            response = api.request(request.method, url.path + ('?' + url.query if url.query else ''),
                                   content=request.post_data_buffer,
                                   headers={k: v for k, v in request.headers.items() if k in ('content-type', 'accept')})
            route.fulfill(status=response.status_code, body=response.content,
                          headers={k: v for k, v in response.headers.items() if k != 'content-length'})

        page.route('**/*', dispatch)
        page.goto('http://pantry.test/mobile#/me')
        page.locator('[data-edit=limits]').click()
        page.locator('#modal-save').click()
        expect(page.get_by_text('Saved in another tab', exact=True)).to_be_visible()
        assert conflicted
        expect(page.get_by_role('dialog')).to_have_count(0)
        browser.close()
    print('Profile changed from another tab: refreshed values shown and stale editor closed.')


if __name__ == '__main__':
    main()
