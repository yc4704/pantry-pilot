"""Download public recipe text only; resume from hashed manifest, no images/models.

Run from project root. HowToCook is pinned to an observed commit; Medline pages
retain individual fetch dates/content hashes. Two concurrent requests per batch.
"""
import hashlib
import json
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path('data_import')
RAW = ROOT / 'raw'


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = set()

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            href = dict(attrs).get('href')
            if href:
                self.links.add(href)


def get_links(path):
    parser = Links()
    parser.feed(path.read_text(encoding='utf-8'))
    return parser.links


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    manifest_path = ROOT / 'download_manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8')) if manifest_path.exists() else {}

    def fetch(task):
        url, relative = task
        target = RAW / relative
        old = manifest.get(relative)
        if old and 'sha256' in old and target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == old['sha256']:
            return relative, old
        failure = None
        for attempt in range(3):
            try:
                req = urllib.request.Request(url, headers={'User-Agent': 'PantryPilot-Course-Research/0.2'})
                with urllib.request.urlopen(req, timeout=25) as response:
                    payload, final = response.read(), response.url
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(payload)
                return relative, {'url': url, 'final_url': final, 'file': relative, 'bytes': len(payload),
                                  'sha256': hashlib.sha256(payload).hexdigest(),
                                  'fetched_at_utc': datetime.now(timezone.utc).isoformat()}
            except Exception as exc:
                failure = str(exc)
                if attempt < 2:
                    time.sleep(1 + attempt)
        return relative, {'url': url, 'file': relative, 'error': failure}

    def batch(tasks):
        with ThreadPoolExecutor(max_workers=2) as pool:
            for n, (key, result) in enumerate(pool.map(fetch, tasks), 1):
                manifest[key] = result
                manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
                if n % 25 == 0 or 'error' in result:
                    print(n, 'of', len(tasks), key, result.get('error', 'saved'), flush=True)
        print('batch complete', len(tasks), flush=True)

    batch([
        ('https://medlineplus.gov/recipes/', 'medline/index.html'),
        ('https://medlineplus.gov/about/using/usingcontent/', 'medline/terms.html'),
        ('https://api.github.com/repos/Anduin2017/HowToCook/commits/master', 'howtocook/commit.json'),
    ])
    categories = sorted(u for u in get_links(RAW / 'medline/index.html')
                        if u.startswith('https://medlineplus.gov/recipes/') and u != 'https://medlineplus.gov/recipes/')
    category_tasks = [(u, 'medline/categories/' + u.rstrip('/').split('/')[-1] + '.html') for u in categories]
    batch(category_tasks)
    recipe_categories = {}
    for category_url, path in category_tasks:
        if 'error' in manifest[path]:
            continue
        for url in get_links(RAW / path):
            if url.startswith('https://medlineplus.gov/recipes/') and url not in categories and url != 'https://medlineplus.gov/recipes/':
                recipe_categories.setdefault(url, []).append(category_url.rstrip('/').split('/')[-1])
    (ROOT / 'medline_categories.json').write_text(json.dumps(recipe_categories, indent=2), encoding='utf-8')
    tasks = [(u, 'medline/recipes/' + u.rstrip('/').split('/')[-1] + '.html') for u in sorted(recipe_categories)]
    batch(tasks)
    commit = json.loads((RAW / 'howtocook/commit.json').read_text(encoding='utf-8'))['sha']
    batch([(f'https://api.github.com/repos/Anduin2017/HowToCook/git/trees/{commit}?recursive=1', 'howtocook/tree.json'),
           (f'https://raw.githubusercontent.com/Anduin2017/HowToCook/{commit}/LICENSE', 'howtocook/LICENSE'),
           (f'https://raw.githubusercontent.com/Anduin2017/HowToCook/{commit}/README.md', 'howtocook/README.md')])
    tree = json.loads((RAW / 'howtocook/tree.json').read_text(encoding='utf-8'))
    assert tree.get('truncated') is False, 'Tree truncated; do not claim complete dish directory.'
    dishes = [r for r in tree['tree'] if r['path'].startswith('dishes/') and r['path'].endswith('.md') and r['type'] == 'blob']
    tasks = [(f'https://raw.githubusercontent.com/Anduin2017/HowToCook/{commit}/' + urllib.parse.quote(r['path']),
              'howtocook/' + r['path']) for r in dishes]
    batch(tasks)
    for r in dishes:
        key = 'howtocook/' + r['path']
        if 'error' not in manifest[key]:
            payload = (RAW / key).read_bytes()
            assert hashlib.sha1(b'blob ' + str(len(payload)).encode() + b'\0' + payload).hexdigest() == r['sha'], key
            manifest[key]['git_blob_sha'] = r['sha']
            manifest[key]['commit'] = commit
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    summary = {'medline_categories': len(categories), 'medline_recipe_urls': len(recipe_categories),
               'howtocook_commit': commit, 'howtocook_dish_markdowns': len(dishes),
               'successful_files': sum('sha256' in x for x in manifest.values()),
               'failed_files': [x for x in manifest.values() if 'error' in x]}
    (ROOT / 'download_summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps(summary), flush=True)


if __name__ == '__main__':
    main()
