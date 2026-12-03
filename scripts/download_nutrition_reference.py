"""Pinned official USDA SR Legacy release, with raw archive and provenance."""
import hashlib
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

URL = 'https://fdc.nal.usda.gov/fdc-datasets/FoodData_Central_sr_legacy_food_csv_2018-04.zip'
target = Path('data_import/raw/usda/sr_legacy_2018_04.zip')
target.parent.mkdir(parents=True, exist_ok=True)
if not target.exists():
    with urllib.request.urlopen(URL, timeout=90) as response:
        data = response.read()
    target.write_bytes(data)
metadata = {'url': URL, 'sha256': hashlib.sha256(target.read_bytes()).hexdigest(),
            'bytes': target.stat().st_size, 'checked_at_utc': datetime.now(timezone.utc).isoformat(),
            'release': 'SR Legacy April 2018; historical food composition, not current prices'}
target.with_suffix('.json').write_text(json.dumps(metadata, indent=2), encoding='utf-8')
print(json.dumps(metadata))
