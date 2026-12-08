"""Single-user SQLite proposal/approval state with optimistic version checking."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import uuid
from datetime import date, timedelta


EXTRA_PREFIX = 'extra:'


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
                CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY CHECK(id=1), version INTEGER NOT NULL, payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS conversations (id TEXT PRIMARY KEY, version INTEGER NOT NULL, payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS user_recipes (id TEXT PRIMARY KEY, payload TEXT NOT NULL, created_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS dish_drafts (id TEXT PRIMARY KEY, payload TEXT NOT NULL, created_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS extra_logs (id TEXT PRIMARY KEY, date TEXT NOT NULL, payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, name TEXT NOT NULL, payload TEXT NOT NULL);
            ''')
            db.commit()

    def log_event(self, name, **data):
        """Usage metrics (handoff section 5). Counts and labels only, never food text or credentials.
        A failure here must never break the request that triggered it."""
        from datetime import datetime, timezone
        try:
            with closing(self.connect()) as db, db:
                db.execute('INSERT INTO events(at,name,payload) VALUES (?,?,?)',
                           (datetime.now(timezone.utc).isoformat(timespec='seconds'), name, json.dumps(data)))
        except sqlite3.Error:
            pass

    def events(self, since=None):
        with closing(self.connect()) as db:
            rows = db.execute('SELECT at,name,payload FROM events WHERE at >= ? ORDER BY id',
                              (since or '',)).fetchall()
        return [{'at': r['at'], 'name': r['name'], **json.loads(r['payload'])} for r in rows]

    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _settings(db):
        from .schemas import Profile
        row = db.execute('SELECT version,payload FROM settings WHERE id=1').fetchone()
        if row:
            return {'version': row['version'], 'source': 'saved', 'profile': json.loads(row['payload'])}
        latest = db.execute('SELECT payload FROM plans ORDER BY version DESC LIMIT 1').fetchone()
        return {'version': 0, 'source': 'latest_plan' if latest else 'default',
                'profile': Profile(**json.loads(latest['payload'])['profile']).model_dump() if latest else Profile().model_dump()}

    def settings(self):
        with closing(self.connect()) as db, db:
            db.execute('BEGIN')
            return self._settings(db)

    def conversation(self, key):
        with closing(self.connect()) as db:
            row = db.execute('SELECT * FROM conversations WHERE id=?', (key,)).fetchone()
            if row is None:
                raise KeyError(key)
            return {**json.loads(row['payload']), 'conversation_id': key, 'version': row['version']}

    @staticmethod
    def _state_token(db):
        return (db.execute('SELECT revision FROM activity_state WHERE id=1').fetchone()[0],
                db.execute('SELECT COALESCE(MAX(version),0) FROM plans').fetchone()[0])

    def state_token(self):
        with closing(self.connect()) as db, db:
            db.execute('BEGIN')
            return self._state_token(db)

    def save_conversation(self, key, version, state, token, proposal=None):
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT version FROM conversations WHERE id=?', (key,)).fetchone()
            if (row['version'] if row else 0) != version or token != self._state_token(db):
                raise Conflict('Conversation, plan or settings changed. Refresh before sending another message.')
            if proposal is not None:
                current = self._week_plan(db, proposal['week_start'])
                if proposal['activity_revision'] != token[0] or proposal['base_version'] != token[1] or not current or current['version'] != proposal['source_plan_version']:
                    raise Conflict('Replacement context changed. Refresh and retry.')
                proposal_id = uuid.uuid4().hex
                db.execute('INSERT INTO proposals VALUES (?,?,?)', (proposal_id, json.dumps(proposal, allow_nan=False), token[1]))
                proposal = {**proposal, 'id': proposal_id}
                state = {**state, 'last_proposal_id': proposal_id}
            db.execute('INSERT INTO conversations VALUES (?,?,?) ON CONFLICT(id) DO UPDATE SET version=excluded.version,payload=excluded.payload',
                       (key, version+1, json.dumps(state, allow_nan=False)))
            return {**state, 'conversation_id': key, 'version': version+1, 'proposal': proposal}

    @staticmethod
    def _put_settings(db, version, profile):
        db.execute('INSERT INTO settings VALUES (1,?,?) ON CONFLICT(id) DO UPDATE SET version=excluded.version,payload=excluded.payload',
                   (version, json.dumps(profile, allow_nan=False)))

    def write_settings(self, version, update):
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            current = self._settings(db)
            if version != current['version']:
                raise Conflict('Settings changed. Reload profile and pantry before saving.')
            profile = update(current['profile'])
            self._put_settings(db, version + 1, profile)
            db.execute('UPDATE activity_state SET revision=revision+1 WHERE id=1')
            return {'version': version + 1, 'source': 'saved', 'profile': profile}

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

    def approve(self, key, validate=None, save_dish=False):
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            previous = db.execute('SELECT * FROM plans WHERE proposal_id=?', (key,)).fetchone()
            if previous:
                return {**json.loads(previous['payload']), 'version': previous['version'], 'id': key}
            row = db.execute('SELECT * FROM proposals WHERE id=?', (key,)).fetchone()
            if row is None:
                raise KeyError(key)
            payload = json.loads(row['payload'])
            if payload.get('kind') in ('day_adjust', 'meal_replace', 'custom_meal', 'extra_adjust'):
                revision = db.execute('SELECT revision FROM activity_state WHERE id=1').fetchone()[0]
                current = self._week_plan(db, payload['week_start'])
                if revision != payload['activity_revision'] or current is None or current['version'] != payload['source_plan_version']:
                    raise Conflict('Meals, check-in or plan changed. Request a fresh adjustment.')
            current = self._week_plan(db, payload['week_start']) if payload.get('week_start') else None
            logs = self._week_logs(db, payload['week_start']) if payload.get('week_start') else []
            if current:
                from .replacements import protect_slots
                protect_slots(current, payload, logs)
                # "Save anyway" days travel with every later change; a day whose meals change is re-checked.
                payload.setdefault('off_target_days', current.get('off_target_days', {}))
            if validate is not None:
                payload['assessment'] = validate(payload, logs)
            if not payload['assessment']['passed']:
                raise ValueError('Cannot approve a plan with unmet requirements')
            version = db.execute('SELECT COALESCE(MAX(version),0) FROM plans').fetchone()[0]
            if version != row['base_version']:
                raise Conflict('Another plan was approved. Review a new proposal before replacing it.')
            if payload.get('custom_record'):
                # Chat dish (5c): saved with the plan. One-off dishes stay hidden from My dishes and planning.
                record = {**payload['custom_record'], 'archived': not save_dish, 'one_off': not save_dish, 'prioritized': False}
                payload['custom_record'] = record
                db.execute('INSERT INTO user_recipes VALUES (?,?,?) ON CONFLICT(id) DO NOTHING',
                           (record['id'], json.dumps(record, allow_nan=False), record['created_at']))
            result = db.execute('INSERT INTO plans(proposal_id,payload) VALUES (?,?)', (key, json.dumps(payload, allow_nan=False)))
            return {**payload, 'version': result.lastrowid, 'id': key}

    @staticmethod
    def _week_plan(db, week_start):
        row = db.execute('SELECT * FROM plans WHERE json_extract(payload, \'$.week_start\')=? '
                         'ORDER BY version DESC LIMIT 1', (week_start,)).fetchone()
        return None if row is None else {**json.loads(row['payload']), 'version': row['version'], 'id': row['proposal_id']}

    @staticmethod
    def _extra_rows(db, start, end):
        # Off-plan food (stage 6) joins the day's logs as tagged rows, so every projection that adds up
        # "eaten + remaining" counts it from the same locked read. `meal` never matches a plan slot.
        return [{'date': r['date'], 'meal': EXTRA_PREFIX + r['id'], 'eaten': r['nutrition'], 'extra': r}
                for r in (json.loads(row['payload']) for row in db.execute(
                    'SELECT payload FROM extra_logs WHERE date>=? AND date<? ORDER BY date, id', (start, end)))]

    @staticmethod
    def _logs(db, day):
        end = (date.fromisoformat(day) + timedelta(days=1)).isoformat()
        return [json.loads(row['payload']) for row in db.execute(
            'SELECT payload FROM meal_logs WHERE date=? ORDER BY meal', (day,))] + Store._extra_rows(db, day, end)

    @staticmethod
    def _checkin(db, day):
        row = db.execute('SELECT payload FROM checkins WHERE date=?', (day,)).fetchone()
        return json.loads(row['payload']) if row else None

    @staticmethod
    def _week_logs(db, week_start):
        end = (date.fromisoformat(week_start) + timedelta(days=7)).isoformat()
        rows = [json.loads(row['payload']) for row in db.execute(
            'SELECT payload FROM meal_logs WHERE date>=? AND date<? ORDER BY date,meal', (week_start, end))]
        return rows + Store._extra_rows(db, week_start, end)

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

    def groceries_snapshot(self, week_start):
        """Approved plan, its week's logs and the current settings, read together."""
        with closing(self.connect()) as db, db:
            db.execute('BEGIN')
            return {'plan': self._week_plan(db, week_start), 'week_logs': self._week_logs(db, week_start),
                    'settings': self._settings(db)}

    def write_log(self, day, week_start, meal, version, make_record, adjust_pantry=None):
        """Check plan version, save its consumption snapshot and adjust the pantry in one transaction.

        `adjust_pantry(pantry, previous, record)` returns `(new_pantry, pantry_used)`; the settings
        version is bumped so pantry and profile editors must refetch before saving.
        """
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
            if adjust_pantry is not None:
                settings = self._settings(db)
                pantry, record['pantry_used'] = adjust_pantry(settings['profile']['pantry'], previous, record)
                self._put_settings(db, settings['version'] + 1, {**settings['profile'], 'pantry': pantry})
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
            row = db.execute('SELECT payload FROM meal_logs WHERE date=? AND meal=?', (day, meal)).fetchone()
            restored = (json.loads(row['payload']).get('pantry_used') or []) if row else []
            result = {'deleted': True, 'date': day, 'meal': meal, 'pantry_restored': restored}
            if restored:
                from .daily import restore_pantry
                settings = self._settings(db)
                self._put_settings(db, settings['version'] + 1,
                                   {**settings['profile'], 'pantry': restore_pantry(settings['profile']['pantry'], restored)})
            db.execute('DELETE FROM meal_logs WHERE date=? AND meal=?', (day, meal))
            db.execute('UPDATE activity_state SET revision=revision+1 WHERE id=1')
        return result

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

    def replacement_snapshot(self, week_start, version):
        with closing(self.connect()) as db, db:
            db.execute('BEGIN')
            plan = self._week_plan(db, week_start)
            if plan is None or plan['version'] != version:
                raise Conflict('No matching approved plan. Reload the selected week.')
            return {'plan': plan, 'logs': self._week_logs(db, week_start),
                    'revision': db.execute('SELECT revision FROM activity_state WHERE id=1').fetchone()[0],
                    'base': db.execute('SELECT COALESCE(MAX(version),0) FROM plans').fetchone()[0]}

    def create_replacement(self, payload, snapshot):
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            current = self._week_plan(db, payload['week_start'])
            revision = db.execute('SELECT revision FROM activity_state WHERE id=1').fetchone()[0]
            base = db.execute('SELECT COALESCE(MAX(version),0) FROM plans').fetchone()[0]
            if not current or current['version'] != snapshot['plan']['version'] or revision != snapshot['revision'] or base != snapshot['base']:
                raise Conflict('Plan or observations changed while preparing the replacement. Refresh and retry.')
            key = uuid.uuid4().hex
            payload = {**payload, 'activity_revision': revision}
            db.execute('INSERT INTO proposals VALUES (?,?,?)', (key, json.dumps(payload, allow_nan=False), base))
            return {**payload, 'id': key, 'base_version': base}

    # ---------- Off-plan food (stage 6) ----------
    def write_extra(self, record, week_start, plan_version=None, take_other=None):
        """Save one off-plan item; `take_other` = (pantry_other id, amount) comes off the kitchen in the same transaction."""
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            plan = self._week_plan(db, week_start)
            if plan_version is not None and (plan is None or plan['version'] != plan_version):
                raise Conflict('The plan changed. Refresh Today before logging.')
            record = {**record, 'pantry_used': None}
            if take_other is not None:
                key, amount = take_other
                settings = self._settings(db)
                others = [dict(o) for o in settings['profile'].get('pantry_other', [])]
                item = next((o for o in others if o['id'] == key), None)
                if item is None:
                    raise Conflict('That food is no longer in your kitchen. Refresh and try again.')
                taken = round(min(item['quantity'], amount), 4)
                left = round(item['quantity'] - taken, 4)
                record['pantry_used'] = {'id': key, 'amount': taken, 'item': item}
                others = [o for o in others if o['id'] != key] if left <= 0 else [{**o, 'quantity': left} if o['id'] == key else o for o in others]
                self._put_settings(db, settings['version'] + 1, {**settings['profile'], 'pantry_other': others})
            db.execute('INSERT INTO extra_logs VALUES (?,?,?)', (record['id'], record['date'], json.dumps(record, allow_nan=False)))
            db.execute('UPDATE activity_state SET revision=revision+1 WHERE id=1')
            return record

    def extra(self, key):
        with closing(self.connect()) as db:
            row = db.execute('SELECT payload FROM extra_logs WHERE id=?', (key,)).fetchone()
        if row is None:
            raise KeyError(key)
        return json.loads(row['payload'])

    def delete_extra(self, key, today):
        """Undo an off-plan item (today only) and give back exactly what it took from the kitchen."""
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT payload FROM extra_logs WHERE id=?', (key,)).fetchone()
            if row is None:
                raise KeyError(key)
            record = json.loads(row['payload'])
            if record['date'] != today:
                raise Conflict('Off-plan food can only be changed on the day it was logged.')
            used = record.get('pantry_used')
            if used:
                settings = self._settings(db)
                others = [dict(o) for o in settings['profile'].get('pantry_other', [])]
                item = next((o for o in others if o['id'] == used['id']), None)
                if item is None:
                    others.append({**used['item'], 'quantity': used['amount']})
                else:
                    item['quantity'] = round(item['quantity'] + used['amount'], 4)
                self._put_settings(db, settings['version'] + 1, {**settings['profile'], 'pantry_other': others})
            db.execute('DELETE FROM extra_logs WHERE id=?', (key,))
            db.execute('UPDATE activity_state SET revision=revision+1 WHERE id=1')
        return {'deleted': True, 'id': key, 'pantry_restored': used}

    # ---------- My dishes ----------
    def user_recipes(self, include_archived=False):
        with closing(self.connect()) as db:
            rows = [json.loads(r['payload']) for r in db.execute('SELECT payload FROM user_recipes ORDER BY created_at, id')]
        return rows if include_archived else [r for r in rows if not r.get('archived')]

    def user_recipe(self, key):
        with closing(self.connect()) as db:
            row = db.execute('SELECT payload FROM user_recipes WHERE id=?', (key,)).fetchone()
        if row is None:
            raise KeyError(key)
        return json.loads(row['payload'])

    def put_user_recipe(self, record, archive=None):
        """Insert or replace one dish; `archive` (an older id) is hidden in the same transaction."""
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            if archive is not None:
                row = db.execute('SELECT payload FROM user_recipes WHERE id=?', (archive,)).fetchone()
                if row is None:
                    raise KeyError(archive)
                old = {**json.loads(row['payload']), 'archived': True, 'replaced_by': record['id']}
                db.execute('UPDATE user_recipes SET payload=? WHERE id=?', (json.dumps(old, allow_nan=False), archive))
            db.execute('INSERT INTO user_recipes VALUES (?,?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload',
                       (record['id'], json.dumps(record, allow_nan=False), record['created_at']))
        return record

    # Drafts: a dish whose numbers Avo is still working out. Never planned; saving one is a separate step.
    def dish_drafts(self):
        with closing(self.connect()) as db:
            return [json.loads(r['payload']) for r in db.execute('SELECT payload FROM dish_drafts ORDER BY created_at, id')]

    def dish_draft(self, key):
        with closing(self.connect()) as db:
            row = db.execute('SELECT payload FROM dish_drafts WHERE id=?', (key,)).fetchone()
        if row is None:
            raise KeyError(key)
        return json.loads(row['payload'])

    def put_dish_draft(self, record, limit=None):
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            if limit is not None and db.execute('SELECT COUNT(*) FROM dish_drafts WHERE id<>?', (record['id'],)).fetchone()[0] >= limit:
                raise Conflict(f'You have {limit} dishes waiting for a check. Save or discard one first.')
            db.execute('INSERT INTO dish_drafts VALUES (?,?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload',
                       (record['id'], json.dumps(record, allow_nan=False), record['created_at']))
        return record

    def update_dish_draft(self, key, fields):
        """Merge fields into a draft if it still exists (the user may have discarded it meanwhile)."""
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT payload FROM dish_drafts WHERE id=?', (key,)).fetchone()
            if row is None:
                return None
            record = {**json.loads(row['payload']), **fields}
            db.execute('UPDATE dish_drafts SET payload=? WHERE id=?', (json.dumps(record, allow_nan=False), key))
            return record

    def delete_dish_draft(self, key):
        with closing(self.connect()) as db, db:
            db.execute('DELETE FROM dish_drafts WHERE id=?', (key,))
