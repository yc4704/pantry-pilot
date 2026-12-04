"""Single-user SQLite proposal/approval state with optimistic version checking."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import uuid
from datetime import date, timedelta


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
                CREATE TABLE IF NOT EXISTS meal_logs (
                    date TEXT NOT NULL, meal TEXT NOT NULL, payload TEXT NOT NULL,
                    PRIMARY KEY(date, meal));
                CREATE TABLE IF NOT EXISTS checkins (date TEXT PRIMARY KEY, payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS activity_state (id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL);
                INSERT OR IGNORE INTO activity_state VALUES (1,0);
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

    def latest_snapshot(self):
        with closing(self.connect()) as db, db:
            db.execute('BEGIN')
            row = db.execute('SELECT * FROM plans ORDER BY version DESC LIMIT 1').fetchone()
            if row is None:
                return None, []
            plan = {**json.loads(row['payload']), 'version': row['version'], 'id': row['proposal_id']}
            return plan, self._week_logs(db, plan['week_start']) if plan.get('week_start') else []

    def approve(self, key, validate=None):
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            previous = db.execute('SELECT * FROM plans WHERE proposal_id=?', (key,)).fetchone()
            if previous:
                return {**json.loads(previous['payload']), 'version': previous['version'], 'id': key}
            row = db.execute('SELECT * FROM proposals WHERE id=?', (key,)).fetchone()
            if row is None:
                raise KeyError(key)
            payload = json.loads(row['payload'])
            if payload.get('kind') == 'day_adjust':
                revision = db.execute('SELECT revision FROM activity_state WHERE id=1').fetchone()[0]
                current = self._week_plan(db, payload['week_start'])
                if revision != payload['activity_revision'] or current is None or current['version'] != payload['source_plan_version']:
                    raise Conflict('Meals, check-in or plan changed. Request a fresh adjustment.')
            if validate is not None:
                payload['assessment'] = validate(payload)
            if not payload['assessment']['passed']:
                raise ValueError('Cannot approve a plan with unmet requirements')
            version = db.execute('SELECT COALESCE(MAX(version),0) FROM plans').fetchone()[0]
            if version != row['base_version']:
                raise Conflict('Another plan was approved. Review a new proposal before replacing it.')
            result = db.execute('INSERT INTO plans(proposal_id,payload) VALUES (?,?)', (key, json.dumps(payload, allow_nan=False)))
            return {**payload, 'version': result.lastrowid, 'id': key}

    @staticmethod
    def _week_plan(db, week_start):
        row = db.execute('SELECT * FROM plans WHERE json_extract(payload, \'$.week_start\')=? '
                         'ORDER BY version DESC LIMIT 1', (week_start,)).fetchone()
        return None if row is None else {**json.loads(row['payload']), 'version': row['version'], 'id': row['proposal_id']}

    @staticmethod
    def _logs(db, day):
        return [json.loads(row['payload']) for row in db.execute(
            'SELECT payload FROM meal_logs WHERE date=? ORDER BY meal', (day,))]

    @staticmethod
    def _checkin(db, day):
        row = db.execute('SELECT payload FROM checkins WHERE date=?', (day,)).fetchone()
        return json.loads(row['payload']) if row else None

    @staticmethod
    def _week_logs(db, week_start):
        end = (date.fromisoformat(week_start) + timedelta(days=7)).isoformat()
        return [json.loads(row['payload']) for row in db.execute(
            'SELECT payload FROM meal_logs WHERE date>=? AND date<? ORDER BY date,meal', (week_start, end))]

    def day_snapshot(self, day, week_start):
        with closing(self.connect()) as db, db:
            db.execute('BEGIN')
            plan = self._week_plan(db, week_start)
            draft = db.execute('SELECT id FROM proposals WHERE json_extract(payload, \'$.week_start\')=? '
                               'AND id NOT IN (SELECT proposal_id FROM plans) ORDER BY rowid DESC LIMIT 1',
                               (week_start,)).fetchone()
            latest = db.execute('SELECT payload FROM plans ORDER BY version DESC LIMIT 1').fetchone()
            undated = latest is not None and not json.loads(latest['payload']).get('week_start')
            return {'plan': plan, 'logs': self._logs(db, day),
                    'week_logs': self._week_logs(db, week_start),
                    'checkin': self._checkin(db, day),
                    'draft_id': draft['id'] if draft else None, 'undated': undated}

    def write_log(self, day, week_start, meal, version, make_record):
        """Check plan version and save its consumption snapshot in one transaction."""
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            plan = self._week_plan(db, week_start)
            if plan is None:
                raise Conflict('No approved dated plan for this week.')
            if plan['version'] != version:
                raise Conflict('The plan changed. Refresh Today before recording a meal.')
            row = db.execute('SELECT payload FROM meal_logs WHERE date=? AND meal=?', (day, meal)).fetchone()
            previous = json.loads(row['payload']) if row else None
            record = make_record(plan, previous)
            db.execute('INSERT INTO meal_logs VALUES (?,?,?) ON CONFLICT(date,meal) DO UPDATE SET payload=excluded.payload',
                       (day, meal, json.dumps(record, allow_nan=False)))
            db.execute('UPDATE activity_state SET revision=revision+1 WHERE id=1')
            return record

    def delete_log(self, day, week_start, meal, version):
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            plan = self._week_plan(db, week_start)
            if plan is None or plan['version'] != version:
                raise Conflict('No matching approved plan. Refresh Today before undoing a record.')
            db.execute('DELETE FROM meal_logs WHERE date=? AND meal=?', (day, meal))
            db.execute('UPDATE activity_state SET revision=revision+1 WHERE id=1')
        return {'deleted': True, 'date': day, 'meal': meal}

    def write_checkin(self, day, week_start, version, build):
        """Store an observation and its bounded adjustment against one locked snapshot."""
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            plan = self._week_plan(db, week_start)
            if plan is None or plan['version'] != version:
                raise Conflict('No matching approved dated plan. Refresh Today before checking in.')
            record, proposal, details = build(plan, self._logs(db, day), self._week_logs(db, week_start))
            db.execute('INSERT INTO checkins VALUES (?,?) ON CONFLICT(date) DO UPDATE SET payload=excluded.payload',
                       (day, json.dumps(record, allow_nan=False)))
            db.execute('UPDATE activity_state SET revision=revision+1 WHERE id=1')
            if proposal is not None:
                proposal['activity_revision'] = db.execute('SELECT revision FROM activity_state WHERE id=1').fetchone()[0]
                base = db.execute('SELECT COALESCE(MAX(version),0) FROM plans').fetchone()[0]
                key = uuid.uuid4().hex
                db.execute('INSERT INTO proposals VALUES (?,?,?)', (key, json.dumps(proposal, allow_nan=False), base))
                proposal = {**proposal, 'id': key, 'base_version': base}
            return {**details, 'checkin': record, 'proposal': proposal}
