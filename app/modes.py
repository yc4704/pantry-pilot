"""Two workspaces for demos: seeded demo data, or the user's own data. Chosen per browser by a cookie.

Each workspace is its own SQLite file, so switching never mixes, copies or deletes the other one's data.
"""
from contextvars import ContextVar
import os
from pathlib import Path
from threading import Lock

from .store import Store

COOKIE = 'pp_mode'
MODES = ('demo', 'personal')
current = ContextVar('workspace_mode', default='personal')


class Workspaces:
    """Looks like one Store; every call goes to the current request's workspace."""

    def __init__(self, personal_path, demo_path=None):
        self.paths = {'personal': str(personal_path)}
        self.stores = {'personal': Store(personal_path)}
        if demo_path:
            self.paths['demo'] = str(demo_path)
            self.stores['demo'] = Store(demo_path)
        self.seed_lock = Lock()

    @property
    def enabled(self):
        return 'demo' in self.stores

    @property
    def default(self):
        # New visitors land in the demo when it exists; it needs no setup.
        return 'demo' if self.enabled else 'personal'

    def mode_for(self, cookie):
        return cookie if cookie in self.stores else self.default

    def __getattr__(self, name):
        return getattr(self.stores[current.get()], name)

    def ensure_demo(self, timezone):
        """Give the demo workspace a saved plan for this week (first visit, or a new week)."""
        from scripts.seed_mobile_demo import ensure_demo_week
        with self.seed_lock:
            return ensure_demo_week(self.paths['demo'], timezone)

    def reset_demo(self, timezone):
        with self.seed_lock:
            path = Path(self.paths['demo'])
            for suffix in ('', '-wal', '-shm', '-journal'):
                Path(str(path) + suffix).unlink(missing_ok=True)
            self.stores['demo'] = Store(path)
            from scripts.seed_mobile_demo import ensure_demo_week
            return ensure_demo_week(self.paths['demo'], timezone)


def demo_path_for(demo_db):
    """demo_db=None reads DEMO_DB; '' or unset turns the demo workspace off (tests, the seed script)."""
    return os.getenv('DEMO_DB', '') if demo_db is None else demo_db
