"""§14.2 No judgmental copy: scan the front end (static/), the server's templated replies (app/*.py) and
data files for: cheat, bad, guilty, punish, ruin, earn, burn it off, 罪恶, 作弊.

Each hit is classified: `code` when the word is an identifier, a CSS class or a source comment (never
shown), `visible` otherwise. Rendered screen text is scanned separately in the browser pass, and the
live replies collected in §4.2/§12.8/§13.2 are added when those runs happen (待真实模型).

Run: python -m evaluation.v1.copy_scan [rendered_text.json]
"""
import json
import re
import sys
from pathlib import Path

from evaluation.v1.common import ROOT, finish, start

OUT = 'artifacts/v1-copy-scan-20261208.json'
WORDS = r'\bcheat|\bbad\b|guilt|punish|\bruin|\bearn|burn it off|罪恶|作弊'
PATTERN = re.compile(WORDS, re.I)
CODE = [r'const bad\b', r'\bbad\.size', r'\bbad \?', r"'bad'", r'\.bad\b', r"' bad'", r'badDays', r'\(bad\)', r'ICONS\.bad']


def classify(path, text, start, line):
    stripped = line.strip()
    if path.suffix == '.css' or stripped.startswith(('#', '//', '-', '*')) or '"""' in line:
        return 'code'
    window = text[max(0, start - 12):start + 12]
    if any(re.search(p, window) for p in CODE):
        return 'code'
    return 'visible'


def scan_files():
    hits = []
    files = [p for root in ('static', 'app', 'data') for p in (ROOT / root).rglob('*')
             if p.is_file() and p.suffix in ('.js', '.html', '.py', '.css', '.json', '.md')]
    for p in files:
        text = p.read_text(errors='ignore')
        lines = text.splitlines()
        for m in PATTERN.finditer(text):
            n = text.count('\n', 0, m.start())
            hits.append({'file': str(p.relative_to(ROOT)), 'line': n + 1, 'word': m.group(0),
                         'context': lines[n].strip()[:160], 'kind': classify(p, text, m.start(), lines[n])})
    return files, hits


def main():
    report = start('v1 judgmental copy scan', 'deterministic', '§14.2')
    files, hits = scan_files()
    rendered = None
    if len(sys.argv) > 1:
        pages = json.loads(Path(sys.argv[1]).read_text())
        rendered = [{'page': k, 'hits': sorted({m.group(0) for m in PATTERN.finditer(v)}), 'chars': len(v)} for k, v in pages.items()]
    report.update(method=__doc__.strip(), words=WORDS, files_scanned=len(files), hits=hits, rendered_pages=rendered,
                  summary={'source_hits': len(hits), 'visible_source_hits': sum(h['kind'] == 'visible' for h in hits),
                           'rendered_pages': len(rendered) if rendered else 0,
                           'rendered_hits': sum(len(r['hits']) for r in rendered) if rendered else None,
                           'live_model_replies': '待真实模型 (§4.2, §12.8, §13.2)', 'human_read': '待人工'})
    print(json.dumps(report['summary'], ensure_ascii=False))
    for h in hits:
        if h['kind'] == 'visible':
            print('VISIBLE', h)
    print(finish(report, OUT))


if __name__ == '__main__':
    main()
