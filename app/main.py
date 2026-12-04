import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Query
from typing import Literal
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from .agent import run_agent, interpret
from .core import load_catalog, assess, validate_catalog
from .model import get_model, ModelError
from .schemas import AgentInput, Approval, InterpretationInput, PlanInput, Profile, Meal, MealLogInput
from .calendar import plan_calendar, monday
from .daily import today_view, put_log, context as daily_context
from .store import Store, Conflict
from .vision import ZhipuVision, VisionError, api_key, MAX_IMAGE_BYTES, MODEL as VISION_MODEL

ROOT = Path(__file__).resolve().parents[1]


def create_app(catalog=None, db_path=None, model=None):
    catalog = load_catalog() if catalog is None else catalog
    validate_catalog(catalog)
    store = Store(db_path or os.getenv('STATE_DB', str(ROOT / 'state' / 'planner.db')))
    model = model or get_model()
    app = FastAPI(title='PantryPilot', version='0.1.0', description='Source-grounded meal planning with explicit review.')

    @app.exception_handler(VisionError)
    async def vision_error(request, exc):
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=exc.status, content={'detail': str(exc)})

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
        return await run_in_threadpool(ZhipuVision().recognize, bytes(raw), catalog['ingredients'])

    @app.exception_handler(ModelError)
    async def model_error(request, exc):
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=503, content={'detail': str(exc)})

    @app.exception_handler(ValueError)
    async def value_error(request, exc):
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=409 if isinstance(exc, Conflict) else 422, content={'detail': str(exc)})

    @app.exception_handler(KeyError)
    async def missing(request, exc):
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=404, content={'detail': 'Proposal not found'})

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
        return catalog

    @app.post('/api/assess')
    def check(payload: PlanInput):
        return assess(payload.profile, payload.meals, catalog)

    @app.post('/api/interpret')
    def interpret_input(payload: InterpretationInput):
        return {'suggested_fields': interpret(payload.text, model), 'requires_confirmation': True}

    @app.post('/api/proposals/manual')
    def manual(payload: PlanInput):
        result = assess(payload.profile, payload.meals, catalog)
        return store.create({**payload.model_dump(), **plan_calendar(payload.week_start, payload.timezone), 'assessment': result, 'mode': 'manual',
            'model': None, 'trace': [], 'status': 'ready_for_review' if result['passed'] else 'needs_changes'})

    @app.post('/api/proposals')
    def propose(payload: AgentInput):
        dates = plan_calendar(payload.week_start, payload.timezone)
        return store.create({**run_agent(payload.profile, catalog, model, mode=payload.mode), **dates})

    @app.get('/api/proposals/{key}')
    def get_proposal(key: str):
        return store.get(key)

    @app.post('/api/proposals/{key}/approve')
    def approve(key: str, payload: Approval):
        proposal = store.get(key)
        # Recheck against current data, rather than trusting a stored old success flag.
        result = assess(Profile(**proposal['profile']), [Meal(**m) for m in proposal['meals']], catalog)
        if not result['passed']:
            raise HTTPException(422, 'This proposal has unmet requirements. Edit and recheck before saving.')
        return store.approve(key)

    @app.get('/api/plans/latest')
    def latest():
        saved = store.latest()
        if saved is not None:
            # Return a fresh view; never rewrite the historical approved payload.
            saved['assessment'] = assess(Profile(**saved['profile']), [Meal(**m) for m in saved['meals']], catalog)
            saved['status'] = 'ready_for_review' if saved['assessment']['passed'] else 'needs_changes'
        return saved

    @app.get('/')
    def index():
        return FileResponse(ROOT / 'static' / 'index.html')

    @app.get('/api/today')
    def today(date: str | None = None, timezone: str | None = None):
        return today_view(store, catalog, date, timezone)

    @app.get('/api/meal-logs')
    def meal_logs(date: str | None = None, timezone: str | None = None):
        day, _, _ = daily_context(date, timezone)
        return store.day_snapshot(day.isoformat(), monday(day).isoformat())['logs']

    @app.put('/api/meal-logs')
    def record_meal(payload: MealLogInput):
        return put_log(store, catalog, payload)

    @app.delete('/api/meal-logs')
    def undo_meal(date: str, meal: Literal['breakfast', 'lunch', 'dinner'],
                  plan_version: int = Query(ge=1), timezone: str | None = None):
        day, _, _ = daily_context(date, timezone, writing=True)
        return store.delete_log(day.isoformat(), monday(day).isoformat(), meal, plan_version)

    app.mount('/static', StaticFiles(directory=ROOT / 'static'), name='static')
    return app
