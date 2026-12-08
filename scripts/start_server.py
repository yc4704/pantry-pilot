"""One-worker Docker/Render entrypoint with optional, non-LLM demo initialization."""
import argparse
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.access import access_config
from scripts.seed_mobile_demo import main as seed_demo, ensure_demo_week


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed-only', action='store_true', help='Validate deployment settings and seed, then exit.')
    args = parser.parse_args()
    access_config()  # Fail before writing state if an exposed deployment has no strong passcode.
    if os.getenv('SEED_DEMO') == '1':
        if os.getenv('DEMO_DB'):
            # Two workspaces: only the demo one is seeded; "my data" starts empty and asks for setup.
            ensure_demo_week(os.environ['DEMO_DB'], os.getenv('APP_TIMEZONE', 'America/New_York'))
        else:
            seed_demo([])
    if not args.seed_only:
        import uvicorn
        uvicorn.run('app.main:create_app', factory=True, host='0.0.0.0',
                    port=int(os.getenv('PORT', '8000')), workers=1)


if __name__ == '__main__':
    main()
