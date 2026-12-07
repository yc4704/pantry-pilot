"""Correlation IDs and allow-listed diagnostics; never record prompts or credentials."""
from contextvars import ContextVar
import json
import logging
import uuid

request_id = ContextVar('request_id', default='offline')
logger = logging.getLogger('uvicorn.error')


def event(name, **fields):
    logger.warning(json.dumps({'event': name, 'request_id': request_id.get(), **fields}))


def install_diagnostics(app):
    @app.middleware('http')
    async def correlate(request, call_next):
        key = uuid.uuid4().hex
        token = request_id.set(key)
        request.state.request_id = key
        try:
            response = await call_next(request)
            response.headers['X-Request-ID'] = key
            return response
        finally:
            request_id.reset(token)
