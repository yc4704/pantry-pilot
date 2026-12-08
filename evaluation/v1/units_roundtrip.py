"""§8.3 Units: wraps units_roundtrip.mjs (the app's own JS helpers) with artifact metadata.

Run: python -m evaluation.v1.units_roundtrip
"""
import json
import subprocess

from evaluation.v1.common import ROOT, finish, start

OUT = 'artifacts/v1-units-20261208.json'


def main():
    report = start('v1 units switch', 'deterministic', '§8.3', model='none (front-end helpers in Node)')
    out = subprocess.check_output(['node', str(ROOT / 'evaluation/v1/units_roundtrip.mjs')], text=True)
    report.update(method=(ROOT / 'evaluation/v1/units_roundtrip.mjs').read_text().split('\nconst P')[0], results=json.loads(out))
    print(json.dumps(report['results'], indent=1)[:2500])
    print(finish(report, OUT))


if __name__ == '__main__':
    main()
