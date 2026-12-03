"""Single-user SQLite proposal/approval state with optimistic version checking."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import uuid


class Conflict(ValueError):
    pass


class Store:
    def __init__(self, path):
        self.path = str(path)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS proposals (
                    id TEXT PRIMARY KEY, payload TEXT NOT NULL, base_version INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS plans (
                    version INTEGER PRIMARY KEY AUTOINCREMENT, proposal_id TEXT UNIQUE NOT NULL,
                    payload TEXT NOT NULL);
            ''')
            db.commit()

    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def create(self, payload):
        with closing(self.connect()) as db, db:
            version = db.execute('SELECT COALESCE(MAX(version),0) FROM plans').fetchone()[0]
            key = uuid.uuid4().hex
            db.execute('INSERT INTO proposals VALUES (?,?,?)', (key, json.dumps(payload, allow_nan=False), version))
        return {**payload, 'id': key, 'base_version': version}

    def get(self, key):
        with closing(self.connect()) as db:
            row = db.execute('SELECT * FROM proposals WHERE id=?', (key,)).fetchone()
        if row is None:
            raise KeyError(key)
        return {**json.loads(row['payload']), 'id': key, 'base_version': row['base_version']}

    def latest(self):
        with closing(self.connect()) as db:
            row = db.execute('SELECT * FROM plans ORDER BY version DESC LIMIT 1').fetchone()
        return None if row is None else {**json.loads(row['payload']), 'version': row['version'], 'id': row['proposal_id']}

    def approve(self, key):
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            previous = db.execute('SELECT * FROM plans WHERE proposal_id=?', (key,)).fetchone()
            if previous:
                return {**json.loads(previous['payload']), 'version': previous['version'], 'id': key}
            row = db.execute('SELECT * FROM proposals WHERE id=?', (key,)).fetchone()
            if row is None:
                raise KeyError(key)
            payload = json.loads(row['payload'])
            if not payload['assessment']['passed']:
                raise ValueError('Cannot approve a plan with unmet requirements')
            version = db.execute('SELECT COALESCE(MAX(version),0) FROM plans').fetchone()[0]
            if version != row['base_version']:
                raise Conflict('Another plan was approved. Review a new proposal before replacing it.')
            result = db.execute('INSERT INTO plans(proposal_id,payload) VALUES (?,?)', (key, row['payload']))
            return {**payload, 'version': result.lastrowid, 'id': key}
