import uuid
import os
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Query, BackgroundTasks, Response
from typing import Literal
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from .agent import run_agent, interpret
from .core import load_catalog, assess, validate_catalog, validate_profile, NUTRIENTS
from .model import get_model, ModelError
from .presentation import english_catalog
from .access import install_access
from .diagnostics import install_diagnostics, event
from .schemas import AgentInput, Approval, InterpretationInput, PlanInput, Profile, Meal, MealLogInput, CheckinInput
from .schemas import ProfileWrite, PantryWrite, CalendarInput, TargetsPreviewInput, FoodMatchInput, SuggestInput, NutritionLookupInput
from .diet import match_texts
from .suggest import suggest
from .nutrition_lookup import NutritionLookup
from .targets import MANUAL_KCAL_MAX, compute_targets, suggested, apply_auto
from .schemas import ReplaceMealInput, ReplaceOptionsInput
from .schemas import ChatInput, ChatActionInput, DishPreviewInput, DishSave, DishDraftInput, CustomDishInput, CustomMealInput, ExtraPreviewInput, ExtraSave, ClientEvent
from .metrics import summarize
from .modes import Workspaces, demo_path_for, current as current_mode, COOKIE as MODE_COOKIE
from .schemas import ModeInput
from .custom_meal import draft_lines, custom_meal
from .extras import preview_extra, build_extra, after_extra
from .dishes import now as dish_now, preview as preview_dish, build_record, changes_planning, catalog_view, reviewed_nutrition, USER_PREFIX
from .chat import respond, quick_action
from .replacements import replacement, replacement_options
from .checkins import post_checkin, assess_saved, apply_accepted
from .calendar import plan_calendar, monday
from .daily import today_view, put_log, remaining_groceries, context as daily_context
from .store import Store, Conflict
from .vision import ZhipuVision, VisionError, api_key, MAX_IMAGE_BYTES, MODEL as VISION_MODEL

ROOT = Path(__file__).resolve().parents[1]


def merge_other(items):
    """Other food: assign missing ids, combine same name + unit, drop used-up rows."""
    merged = {}
    for item in items:
        row = item.model_dump()
        if not row['quantity'] > 0:
            continue
        key = (row['name'].casefold(), row['unit'])
        if key in merged:
            merged[key]['quantity'] = round(merged[key]['quantity'] + row['quantity'], 4)
        else:
            row['id'] = row['id'] or uuid.uuid4().hex[:12]
            merged[key] = row
    return list(merged.values())


def create_app(catalog=None, db_path=None, model=None, nutrition_http=None, demo_db=None):
    catalog = load_catalog() if catalog is None else catalog
    validate_catalog(catalog)
    catalog = english_catalog(catalog)
    # Two workspaces (demo data / my data) when a demo database is configured; otherwise just one.
    store = Workspaces(db_path or os.getenv('STATE_DB', str(ROOT / 'state' / 'planner.db')), demo_path_for(demo_db))
    model = model or get_model()
    vision = ZhipuVision()
    nutrition = NutritionLookup(store.paths['personal'], http_get=nutrition_http)  # a shared lookup cache
    reviewed_nutrition(catalog)  # computed once on the base catalog; views share it

    def cat():
        # The verified catalog plus the user's dishes, read fresh so every check sees the same dishes.
        return catalog_view(catalog, store.user_recipes(include_archived=True))
    app = FastAPI(title='PantryPilot', version='0.1.0', description='Source-grounded meal planning with explicit review.')
    install_access(app)
    install_diagnostics(app)

    @app.middleware('http')
    async def workspace(request, call_next):
        token = current_mode.set(store.mode_for(request.cookies.get(MODE_COOKIE)))
        try:
            response = await call_next(request)
            if request.url.path.startswith('/static/'):
                response.headers['Cache-Control'] = 'no-cache'
            return response
        finally:
            current_mode.reset(token)

    @app.exception_handler(VisionError)
    async def vision_error(request, exc):
        from fastapi.responses import JSONResponse
        event('vision_request_failed', path=request.url.path, error_code=exc.code, status=exc.status,
              upstream_status=exc.upstream_status, provider_code=exc.provider_code,
              attempts=exc.attempts, retry_after=exc.retry_after)
        return JSONResponse(status_code=exc.status, content={'detail': str(exc), 'error_code': exc.code,
                            'retryable': exc.retryable, 'retry_after': exc.retry_after,
                            'request_id': request.state.request_id},
                            headers={'Retry-After': str(exc.retry_after)} if exc.retry_after else None)

    @app.get('/api/vision-status')
    def vision_status():
        return {'configured': bool(api_key()), 'provider': 'BigModel', 'model': VISION_MODEL,
                'max_image_bytes': MAX_IMAGE_BYTES}

    @app.post('/api/pantry/recognize')
    async def recognize_photo(request: Request):
        if request.headers.get('content-type', '').split(';')[0].lower() not in {'image/jpeg', 'image/png', 'image/webp'}:
            raise HTTPException(415, 'Use a JPEG, PNG or WebP photo.')
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > MAX_IMAGE_BYTES:
                raise HTTPException(413, 'Choose a photo of at most 5 MB.')
            raw.extend(chunk)
        # Recognition never creates a proposal or modifies the saved plan/pantry.
        result = await run_in_threadpool(vision.recognize, bytes(raw), catalog['ingredients'])
        # Unmatched rows get deterministic catalog suggestions; the model's strict match is unchanged.
        for item in result['items']:
            if item.get('ingredient_id') is None:
                item['suggestions'] = suggest(item['name'], catalog['ingredients'])
        return result

    async def read_photo(request):
        if request.headers.get('content-type', '').split(';')[0].lower() not in {'image/jpeg', 'image/png', 'image/webp'}:
            raise HTTPException(415, 'Use a JPEG, PNG or WebP photo.')
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > MAX_IMAGE_BYTES:
                raise HTTPException(413, 'Choose a photo of at most 5 MB.')
            raw.extend(chunk)
        return bytes(raw)

    @app.post('/api/nutrition/label')
    async def read_label(request: Request):
        # Numbers for the user to confirm; nothing is saved here.
        return await run_in_threadpool(vision.read_label, await read_photo(request))

    @app.post('/api/nutrition/lookup')
    def nutrition_lookup(payload: NutritionLookupInput):
        # USDA FoodData Central; [] without a key or on any failure, so the caller falls back to an estimate.
        hint = {'amount': payload.amount, 'unit': payload.unit} if payload.amount and payload.unit else None
        matches = nutrition.lookup(payload.query, hint)
        return {'configured': nutrition.configured, 'matches': matches, 'attribution': 'USDA FoodData Central'}

    @app.post('/api/pantry/suggest')
    def suggest_ingredients(payload: SuggestInput):
        # Same code as scan suggestions, for a name the user edited. Read-only.
        return {'suggestions': {name: suggest(name, catalog['ingredients']) for name in payload.names}}

    @app.exception_handler(ModelError)
    async def model_error(request, exc):
        from fastapi.responses import JSONResponse
        event('model_request_failed', path=request.url.path, error_code=exc.code, status=exc.status,
              upstream_status=exc.upstream_status, provider_code=exc.provider_code, attempts=exc.attempts,
              retry_after=exc.retry_after)
        return JSONResponse(status_code=exc.status, content={'detail': str(exc), 'error_code': exc.code,
                            'retryable': exc.retryable, 'retry_after': exc.retry_after,
                            'request_id': request.state.request_id},
                            headers={'Retry-After': str(exc.retry_after)} if exc.retry_after else None)

    @app.exception_handler(ValueError)
    async def value_error(request, exc):
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=409 if isinstance(exc, Conflict) else 422, content={'detail': str(exc)})

    @app.exception_handler(KeyError)
    async def missing(request, exc):
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=404, content={'detail': 'Requested resource not found'})

    @app.get('/health')
    def health():
        return {'status': 'ok', 'recipes': len(catalog['recipes']), 'version': '0.1.0'}

    @app.get('/api/model-status')
    def model_status():
        available = model.ready()
        hosted = getattr(model, 'provider', '') == 'BigModel'
        return {'ready': available, 'model': model.name, 'manual_mode_available': True,
                'provider': getattr(model, 'provider', 'local'),
                'configured': available, 'connection_verified': False if hosted else available}

    @app.get('/api/catalog')
    def get_catalog():
        return {**{k: v for k, v in cat().items() if not k.startswith('_')}, 'shared_demo': bool(os.getenv('DEMO_PASSCODE'))}

    def with_suggestion(state):
        # Older saved profiles gain the v1 defaults on read; nothing is written back.
        profile = Profile(**state['profile'])
        return {**state, 'profile': profile.model_dump(), 'suggested_targets': suggested(profile)}

    @app.get('/api/profile')
    def get_profile():
        return with_suggestion(store.settings())

    @app.post('/api/foods/match')
    def match_foods(payload: FoodMatchInput):
        # Deterministic name match against the verified catalog; never writes.
        names = {k: v['name'].split(';')[0].split(' / ')[-1] for k, v in catalog['ingredients'].items()}
        return {'matches': {text: [{'ingredient_id': i, 'name': names[i]} for i in ids]
                            for text, ids in match_texts(payload.texts, catalog).items()}}

    @app.post('/api/targets/preview')
    def preview_targets(payload: TargetsPreviewInput):
        return compute_targets(payload.profile)

    @app.put('/api/profile')
    def save_profile(payload: ProfileWrite):
        profile = payload.profile
        if profile.targets_mode == 'auto':
            # Auto mode recomputes targets on the server and ignores the client's numbers.
            profile, _ = apply_auto(profile)
        validate_profile(profile, catalog)
        before = store.settings()['profile'].get('targets_mode')
        updated = profile.model_dump()

        def update_profile(current):
            if profile.targets_mode == 'manual':
                maxima = lambda p: (p.get('kcal_max'), *((p.get(k) or {}).get('kcal_max')
                                    for k in ('training_targets', 'rest_targets')))
                for new, old in zip(maxima(updated), maxima(current)):
                    if new is not None and new > MANUAL_KCAL_MAX and (new != old or current.get('targets_mode', 'manual') != 'manual'):
                        raise ValueError('Manual maximum calories must be at most 5,000 kcal.')
            return updated

        saved = with_suggestion(store.write_settings(payload.version, update_profile))
        store.log_event('profile_saved', targets_mode=profile.targets_mode,
                        switched_to_manual=before == 'auto' and profile.targets_mode == 'manual')
        return saved

    def pantry_view(state):
        return {'version': state['version'], 'source': state['source'], 'items': state['profile']['pantry'],
                'pantry_other': state['profile'].get('pantry_other', [])}

    @app.get('/api/pantry')
    def get_pantry():
        return pantry_view(store.settings())

    @app.put('/api/pantry')
    def save_pantry(payload: PantryWrite):
        def update(current):
            fields = {'pantry': [i.model_dump() for i in payload.items]}
            if payload.pantry_other is not None:
                fields['pantry_other'] = merge_other(payload.pantry_other)
            profile = Profile(**{**current, **fields})
            validate_profile(profile, catalog)
            return profile.model_dump()
        return pantry_view(store.write_settings(payload.version, update))

    @app.get('/api/plans/week')
    def week(week_start: str, timezone: str | None = None):
        dates = CalendarInput(week_start=week_start, timezone=timezone)
        snapshot = store.day_snapshot(week_start, dates.week_start)
        plan = snapshot['plan']
        if plan:
            plan['assessment'] = assess_saved(plan, cat(), snapshot['week_logs'])
        return {'week_start': week_start, 'plan': plan, 'logs': snapshot['week_logs'],
                'status': 'approved' if plan else ('draft' if snapshot['draft_id'] else 'none'),
                'draft_id': snapshot['draft_id']}

    @app.get('/api/groceries')
    def groceries(week_start: str | None = None, timezone: str | None = None):
        # Remaining unlogged meals from today on, against the current pantry (not the plan snapshot).
        return remaining_groceries(store, cat(), week_start, timezone)

    @app.post('/api/assess')
    def check(payload: PlanInput):
        return assess(payload.profile, payload.meals, cat(), payload.day_types)

    @app.post('/api/interpret')
    def interpret_input(payload: InterpretationInput):
        return {'suggested_fields': interpret(payload.text, model), 'requires_confirmation': True}

    @app.post('/api/chat')
    def chat(payload: ChatInput):
        return respond(store, cat(), model, payload, preview_extra=extra_preview)

    @app.post('/api/chat/actions')
    def chat_action(payload: ChatActionInput):
        return quick_action(store, cat(), payload)

    @app.get('/api/chat/{key}')
    def conversation(key: str):
        return store.conversation(key)

    @app.post('/api/proposals/manual')
    def manual(payload: PlanInput):
        dates = plan_calendar(payload.week_start, payload.timezone)
        current = store.day_snapshot(dates['week_start'], dates['week_start'])['plan'] if dates.get('week_start') else None
        accepted = (current or {}).get('off_target_days') or {}
        # Days the user chose to keep off target stay accepted only while that day's meals are unchanged.
        result = apply_accepted(assess(payload.profile, payload.meals, cat(), payload.day_types), payload.meals, accepted)
        kept = {d: r for d, r in accepted.items() if int(d) in result['off_target_days']}
        return store.create({**payload.model_dump(), **dates, 'assessment': result, 'mode': 'manual', 'off_target_days': kept,
            'model': None, 'trace': [], 'status': 'ready_for_review' if result['passed'] else 'needs_changes'})

    @app.post('/api/proposals')
    def propose(payload: AgentInput):
        dates = plan_calendar(payload.week_start, payload.timezone)
        return store.create({**run_agent(payload.profile, cat(), model, mode=payload.mode), **dates})

    @app.post('/api/proposals/replace-meal')
    def replace_meal(payload: ReplaceMealInput):
        return replacement(store, cat(), payload)

    @app.post('/api/proposals/replace-options')
    def replace_options(payload: ReplaceOptionsInput):
        return replacement_options(store, cat(), payload)

    @app.get('/api/proposals/{key}')
    def get_proposal(key: str):
        return store.get(key)

    @app.post('/api/proposals/{key}/approve')
    def approve(key: str, payload: Approval):
        def validate(proposal, logs):
            if proposal.get('kind') in ('day_adjust', 'extra_adjust'):
                daily_context(proposal['adjustment_date'], proposal['adjustment_timezone'], writing=True)
            if proposal.get('kind') in ('meal_replace', 'custom_meal'):
                if not proposal['replacement_found']:
                    raise ValueError('No verified replacement was found. Request a different meal or recipe.')
                date, _, _ = daily_context(proposal['adjustment_date'], proposal['adjustment_timezone'])
                from .calendar import local_today
                if date < local_today(proposal['adjustment_timezone']):
                    raise Conflict('This replacement is now in the past. Request a fresh proposal.')
            if proposal.get('custom_record'):
                # The chat dish is not stored yet: check the plan with it, then save both together.
                return assess_saved(proposal, catalog_view(catalog, store.user_recipes(include_archived=True) + [proposal['custom_record']]), logs)
            return assess_saved(proposal, cat(), logs)
        # Validate inside the same write transaction as version checks and saving.
        saved = store.approve(key, validate, save_dish=payload.save_dish)
        kind = saved.get('kind')
        if saved.get('custom_record') and payload.save_dish:
            store.log_event('user_dish_added', origin='chat')
        if kind in ('day_adjust', 'extra_adjust'):
            store.log_event('adjustment_confirmed', kind=kind)
        elif kind in (None, 'week_plan'):
            meals = saved.get('meals') or []
            store.log_event('plan_approved', mode=saved.get('mode'), meals=len(meals),
                            user_dish_meals=sum(1 for m in meals if str(m.get('recipe_id', '')).startswith(USER_PREFIX)))
        if saved.get('draft_id'):
            try:
                store.delete_dish_draft(saved['draft_id'])
            except KeyError:
                pass
        return saved

    @app.get('/api/plans/latest')
    def latest():
        saved, week_logs = store.latest_snapshot()
        if saved is not None:
            # Return a fresh view; never rewrite the historical approved payload.
            saved['assessment'] = assess_saved(saved, cat(), week_logs)
            saved['assessment_basis'] = 'Approved day targets with current logged consumption'
            if saved.get('kind') == 'day_adjust':
                saved['approval_snapshot'] = {'projected': saved['projected'], 'eaten': saved['eaten']}
                saved['projected'] = saved['assessment']['projected']
                saved['eaten'] = {k: round(sum(row['eaten'][k] for row in week_logs if row['date'] == saved['adjustment_date']), 4) for k in NUTRIENTS}
            saved['status'] = 'ready_for_review' if saved['assessment']['passed'] else 'needs_changes'
        return saved

    # ---------- My dishes (stage 5a) ----------
    def dish_view(record):
        return {**record, 'recipe_id': USER_PREFIX + record['id']}

    def run_preview(payload):
        profile = Profile(**store.settings()['profile'])
        return {**preview_dish(payload, catalog, profile, lambda q: nutrition.lookup(q), model if model.ready() else None),
                'usda_configured': nutrition.configured, 'attribution': 'USDA FoodData Central'}

    @app.post('/api/user-recipes/preview')
    def dish_preview(payload: DishPreviewInput):
        # No writes. Lookups are cached; at most one model call for lines still without numbers.
        return run_preview(payload)

    # Background estimate: the form is kept as a draft, Avo works it out, the user checks it later.
    DRAFT_LIMIT, DRAFT_STALE_SECONDS = 10, 420  # GLM may retry 3 x 90 s

    def estimate_draft(key):
        draft = store.dish_draft(key)
        try:
            result = run_preview(DishPreviewInput(servings=draft['servings'], lines=draft['lines']))
            store.update_dish_draft(key, {'status': 'ready', 'preview': result, 'error': None, 'finished_at': dish_now()})
        except Exception as exc:  # any failure leaves a retryable draft, never a half-saved dish
            event('dish_estimate_failed', error=type(exc).__name__)
            store.update_dish_draft(key, {'status': 'failed', 'error': str(exc)[:200] if isinstance(exc, ValueError) else
                                          'Avo couldn\'t finish the estimate.', 'finished_at': dish_now()})

    def draft_view(draft):
        if draft['status'] == 'estimating':
            started = datetime.fromisoformat(draft['started_at'])
            if (datetime.now(timezone.utc) - started).total_seconds() > DRAFT_STALE_SECONDS:
                draft = {**draft, 'status': 'failed', 'error': 'The estimate was interrupted. Try again.'}
        return draft

    @app.post('/api/user-recipes/drafts')
    def create_draft(payload: DishDraftInput, background: BackgroundTasks):
        if payload.edit_of is not None:
            store.user_recipe(payload.edit_of)
        stamp = dish_now()
        record = {**payload.model_dump(exclude={'replaces'}), 'lines': [l.model_dump() for l in payload.lines],
                  'id': uuid.uuid4().hex[:12], 'status': 'estimating', 'preview': None, 'error': None,
                  'created_at': stamp, 'started_at': stamp}
        if payload.replaces:
            store.delete_dish_draft(payload.replaces)
        store.put_dish_draft(record, limit=DRAFT_LIMIT)
        background.add_task(estimate_draft, record['id'])
        return record

    @app.get('/api/user-recipes/drafts/{key}')
    def get_draft(key: str):
        return draft_view(store.dish_draft(key))

    @app.delete('/api/user-recipes/drafts/{key}')
    def discard_draft(key: str):
        store.delete_dish_draft(key)
        return {'discarded': True, 'id': key}

    @app.get('/api/user-recipes')
    def list_dishes():
        # Chat drafts (5c) are one-off and live in the chat card, not in My dishes.
        return {'dishes': [dish_view(r) for r in store.user_recipes()],
                'drafts': [draft_view(d) for d in store.dish_drafts() if d.get('origin') != 'chat']}

    # ---------- Custom dish via chat (stage 5c) ----------
    CHAT_DRAFTS_KEPT = 3

    def estimate_chat_draft(key):
        draft = store.dish_draft(key)
        try:
            if not model.ready():
                raise ValueError('Avo is unavailable right now, so it can\'t work out this dish. Fill it in yourself instead.')
            lines, servings, minutes = draft_lines(model, draft['name'], draft['chat'].get('details'), draft['chat']['meal'])
            store.update_dish_draft(key, {'lines': [l.model_dump(exclude_none=True) for l in lines], 'servings': servings, 'minutes': minutes})
            result = run_preview(DishPreviewInput(servings=servings, lines=lines))
            store.update_dish_draft(key, {'status': 'ready', 'preview': result, 'error': None, 'finished_at': dish_now()})
        except Exception as exc:  # a failed draft can be retried or filled in by hand; nothing is planned
            event('custom_dish_failed', error=type(exc).__name__)
            message = str(exc)[:200] if isinstance(exc, (ValueError, ModelError)) else 'Avo couldn\'t finish this dish.'
            if getattr(exc, 'code', None) in ('model_rate_limited', 'model_timeout'):
                message = 'Avo is busy right now. Try again in a minute, or fill it in yourself.'
            store.update_dish_draft(key, {'status': 'failed', 'error': message, 'finished_at': dish_now()})

    @app.post('/api/custom-dishes')
    def create_custom_dish(payload: CustomDishInput, background: BackgroundTasks):
        day, _, _ = daily_context(payload.date, payload.timezone)
        from .calendar import local_today, zone_name
        if day < local_today(zone_name(payload.timezone)):
            raise Conflict('Past meals are read-only.')
        old = [d for d in store.dish_drafts() if d.get('origin') == 'chat']
        for d in old[:max(0, len(old) - (CHAT_DRAFTS_KEPT - 1))]:
            store.delete_dish_draft(d['id'])
        stamp = dish_now()
        record = {'id': uuid.uuid4().hex[:12], 'origin': 'chat', 'name': payload.dish_name.strip(), 'servings': 1,
                  'meal_types': [payload.meal], 'minutes': None, 'steps': '', 'emoji': None, 'prioritized': False,
                  'lines': [], 'edit_of': None, 'chat': {'date': payload.date, 'meal': payload.meal, 'details': payload.details},
                  'status': 'estimating', 'preview': None, 'error': None, 'created_at': stamp, 'started_at': stamp}
        store.put_dish_draft(record)
        background.add_task(estimate_chat_draft, record['id'])
        return record

    @app.post('/api/proposals/custom-meal')
    def propose_custom_meal(payload: CustomMealInput):
        return custom_meal(store, catalog, draft_view(store.dish_draft(payload.draft_id)), payload)

    @app.get('/api/user-recipes/{key}')
    def get_dish(key: str):
        return dish_view(store.user_recipe(key))

    @app.post('/api/user-recipes')
    def create_dish(payload: DishSave):
        profile = Profile(**store.settings()['profile'])
        saved = dish_view(store.put_user_recipe(build_record(payload, catalog, profile)))
        store.log_event('user_dish_added', origin='my_dishes')
        if payload.draft_id:
            store.delete_dish_draft(payload.draft_id)
        return saved

    @app.put('/api/user-recipes/{key}')
    def update_dish(key: str, payload: DishSave):
        old = store.user_recipe(key)
        if old.get('archived'):
            raise Conflict('This dish was replaced or removed. Reload My dishes.')
        profile = Profile(**store.settings()['profile'])
        record = build_record(payload, catalog, profile, existing=old)
        if changes_planning(old, record):
            # Saved plans keep pointing at the old version; new plans use the new one.
            record = {**record, 'id': uuid.uuid4().hex[:12], 'created_at': old['created_at']}
            saved = dish_view(store.put_user_recipe(record, archive=key))
        else:
            saved = dish_view(store.put_user_recipe(record))
        if payload.draft_id:
            store.delete_dish_draft(payload.draft_id)
        return saved

    @app.delete('/api/user-recipes/{key}')
    def delete_dish(key: str):
        # Hidden, not erased: a saved week may still show this dish.
        old = store.user_recipe(key)
        store.put_user_recipe({**old, 'archived': True})
        return {'archived': True, 'id': key}

    # ---------- Demo data / my data ----------
    def mode_view(timezone):
        mode = current_mode.get()
        if mode == 'demo':
            zone = timezone or os.getenv('APP_TIMEZONE', 'America/New_York')
            if today_view(store, cat(), None, zone)['plan_status'] != 'approved':
                store.ensure_demo(zone)
        return {'mode': mode, 'available': list(store.stores)}

    @app.get('/api/mode')
    def get_mode(timezone: str | None = None):
        return mode_view(timezone)

    @app.put('/api/mode')
    def set_mode(payload: ModeInput, response: Response):
        if payload.mode not in store.stores:
            raise HTTPException(422, 'Demo data is not set up on this server.')
        response.set_cookie(MODE_COOKIE, payload.mode, max_age=365 * 24 * 3600, httponly=True, samesite='lax')
        token = current_mode.set(payload.mode)
        try:
            return mode_view(payload.timezone)
        finally:
            current_mode.reset(token)

    @app.post('/api/mode/reset-demo')
    def reset_demo(payload: ModeInput):
        if current_mode.get() != 'demo' or payload.mode != 'demo':
            raise HTTPException(409, 'Switch to demo data before resetting it.')
        store.reset_demo(payload.timezone or os.getenv('APP_TIMEZONE', 'America/New_York'))
        return {'mode': 'demo', 'available': list(store.stores), 'reset': True}

    # ---------- Usage metrics (handoff section 5) ----------
    @app.post('/api/events', status_code=204)
    def client_event(payload: ClientEvent):
        store.log_event(payload.name, **payload.model_dump(exclude={'name'}, exclude_none=True))

    @app.get('/api/metrics')
    def metrics(since: str | None = None):
        return summarize(store.events(since), store.settings()['profile'].get('targets_mode'))

    @app.get('/')
    def index():
        return FileResponse(ROOT / 'static' / 'index.html')

    @app.get('/mobile')
    def mobile():
        # Mobile app shell; its assets load from /static/mobile/.
        return FileResponse(ROOT / 'static' / 'mobile' / 'index.html')

    @app.get('/api/today')
    def today(date: str | None = None, timezone: str | None = None):
        return today_view(store, cat(), date, timezone)

    @app.post('/api/checkins')
    def checkin(payload: CheckinInput):
        return post_checkin(store, cat(), payload)

    @app.get('/api/checkins')
    def get_checkin(date: str | None = None, timezone: str | None = None):
        day, _, _ = daily_context(date, timezone)
        return store.day_snapshot(day.isoformat(), monday(day).isoformat())['checkin']

    # ---------- Off-plan food (stage 6) ----------
    def extra_preview(payload):
        settings = store.settings()
        return preview_extra(payload, cat(), settings, store.user_recipes(), lambda q: nutrition.lookup(q),
                             model if model.ready() else None)

    @app.post('/api/extra-logs/preview')
    def preview_extra_log(payload: ExtraPreviewInput):
        daily_context(payload.date, payload.timezone)
        return extra_preview(payload)

    @app.post('/api/extra-logs')
    def save_extra_log(payload: ExtraSave):
        day, zone, _ = daily_context(payload.date, payload.timezone, writing=True)
        record = build_extra(payload, zone)
        take = (payload.take_other_id, payload.take_amount or 1) if payload.take_other_id else None
        saved = store.write_extra(record, monday(day).isoformat(), payload.plan_version, take)
        result = after_extra(store, cat(), payload.date, zone, payload.wants_adjust)
        store.log_event('extra_logged', source=record['source'], adjust_offered=bool(result.get('adjustment')))
        return {'extra': saved, **result}

    @app.delete('/api/extra-logs/{key}')
    def delete_extra_log(key: str, timezone: str | None = None):
        record = store.extra(key)
        today, _, _ = daily_context(None, timezone or record.get('timezone'))
        result = store.delete_extra(key, today.isoformat())
        store.log_event('extra_undone', source=record.get('source'))
        return result

    @app.get('/api/meal-logs')
    def meal_logs(date: str | None = None, timezone: str | None = None):
        day, _, _ = daily_context(date, timezone)
        return [r for r in store.day_snapshot(day.isoformat(), monday(day).isoformat())['logs'] if not r.get('extra')]

    @app.put('/api/meal-logs')
    def record_meal(payload: MealLogInput):
        return put_log(store, cat(), payload)

    @app.delete('/api/meal-logs')
    def undo_meal(date: str, meal: Literal['breakfast', 'lunch', 'dinner'],
                  plan_version: int = Query(ge=1), timezone: str | None = None):
        day, _, _ = daily_context(date, timezone, writing=True)
        return store.delete_log(day.isoformat(), monday(day).isoformat(), meal, plan_version)

    app.mount('/static', StaticFiles(directory=ROOT / 'static'), name='static')
    return app
