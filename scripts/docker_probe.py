"""Query actual Docker-hosted HTTP routes, including real model extraction."""
import json
import time
from pathlib import Path
import httpx


def main():
    with httpx.Client(base_url='http://127.0.0.1:8000', timeout=310, trust_env=False) as client:
        health = client.get('/health')
        health.raise_for_status()
        catalog = client.get('/api/catalog').json()
        assert len(catalog['recipes']) >= 6
        assert client.get('/docs').status_code == 200
        status = None
        for _ in range(30):
            status = client.get('/api/model-status').json()
            if status['ready']:
                break
            time.sleep(1)
        assert status['ready'], status
        parsed = client.post('/api/interpret', json={'text': 'Budget 60 dollars per week. Avoid peanuts. Cooking time at most 30 minutes.'})
        parsed.raise_for_status()
        fields = parsed.json()['suggested_fields']
        assert fields['budget'] == 60 and fields['max_minutes'] == 30 and 'peanut' in fields['allergens'], fields
        empty = client.post('/api/assess', json={'profile': {}, 'meals': []})
        empty.raise_for_status()
        assert not empty.json()['passed']
        output = {'http_verified': True, 'health': health.json(), 'model_status': status,
                  'real_model_extraction': parsed.json(), 'empty_plan_rejected': True,
                  'docker': 'Compose app; configured provider: ' + status.get('provider', 'unknown')}
        Path('artifacts/docker-verification-current.json').write_text(json.dumps(output, indent=2), encoding='utf-8')
        print(json.dumps(output, indent=2), flush=True)


if __name__ == '__main__':
    main()
