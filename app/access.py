"""Optional shared-demo access, for a single worker. This is not a user-account system."""
from collections import deque
import hashlib
import hmac
import json
import math
import os
from pathlib import Path
import secrets
from threading import BoundedSemaphore
import time

from fastapi import Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from .diagnostics import event, request_id

ROOT = Path(__file__).resolve().parents[1]
COOKIE = 'pantry_session'
SESSION_SECONDS = 8 * 60 * 60
MODEL_PATHS = {'/api/chat', '/api/proposals', '/api/interpret', '/api/pantry/recognize'}


def access_config():
    cloud = os.getenv('APP_ENV') == 'cloud' or os.getenv('RENDER') == 'true'
    passcode = os.getenv('DEMO_PASSCODE', '')
    if (cloud or passcode) and len(passcode) < 16:
        raise ValueError('Set DEMO_PASSCODE to a random value of at least 16 characters before exposing this app.')
    return cloud, passcode


def install_access(app):
    cloud, passcode = access_config()
    key = passcode.encode('utf-8')
    login_attempts = deque()
    model_attempts = deque()
    model_slot = BoundedSemaphore(1)

    def signature(value):
        return hmac.new(key, value.encode('ascii'), hashlib.sha256).hexdigest()

    def authorized(request):
        bearer = request.headers.get('authorization', '')
        if bearer.startswith('Bearer '):
            return hmac.compare_digest(bearer[7:].encode('utf-8'), key)
        token = request.cookies.get(COOKIE, '')
        try:
            expiry, nonce, supplied = token.split('.')
            return (int(expiry) > time.time() and
                    hmac.compare_digest(supplied.encode('ascii'), signature(expiry + '.' + nonce).encode('ascii')))
        except (ValueError, UnicodeError):
            return False

    def limited(attempts, maximum):
        now = time.monotonic()
        while attempts and now - attempts[0] >= 60:
            attempts.popleft()
        if len(attempts) >= maximum:
            return True
        attempts.append(now)
        return False

    @app.middleware('http')
    async def guard(request, call_next):
        if not passcode:
            return await call_next(request)
        path = request.url.path
        # Origin comes from the browser, never trust an arbitrary forwarded-host header.
        if request.method not in ('GET', 'HEAD', 'OPTIONS'):
            origin = request.headers.get('origin')
            expected = ('https' if cloud else request.url.scheme) + '://' + request.url.netloc
            if origin is not None and origin != expected:
                return JSONResponse({'detail': 'Cross-origin writes are not allowed.'}, status_code=403)
        public = path in {'/health', '/login', '/auth/login', '/static/login.js'}
        if not public and not authorized(request):
            if path in ('/', '/mobile', '/mobile/'):
                return RedirectResponse('/login', status_code=303)
            return JSONResponse({'detail': 'Enter the team passcode to continue.'}, status_code=401)
        is_model = request.method == 'POST' and path.rstrip('/') in MODEL_PATHS
        if is_model:
            at_limit = limited(model_attempts, 12)
            if at_limit or not model_slot.acquire(blocking=False):
                delay = max(1, math.ceil(60 - (time.monotonic() - model_attempts[0]))) if at_limit else 10
                code = 'assistant_rate_limited' if at_limit else 'assistant_busy'
                event('model_request_blocked', path=path, error_code=code, status=429, retry_after=delay)
                return JSONResponse({'detail': 'The shared AI assistant is handling other requests. Wait before retrying; manual tools still work.',
                                     'error_code': code, 'retryable': True, 'retry_after': delay,
                                     'request_id': request_id.get()},
                                    status_code=429, headers={'Retry-After': str(delay)})
        try:
            response = await call_next(request)
            response.headers['Cache-Control'] = 'no-store'
            return response
        finally:
            if is_model:
                model_slot.release()

    @app.get('/login', include_in_schema=False)
    def login_page():
        if not passcode:
            return RedirectResponse('/mobile', status_code=303)
        return FileResponse(ROOT / 'static' / 'login.html')

    @app.post('/auth/login', include_in_schema=False)
    async def login(request: Request):
        if not passcode:
            return JSONResponse({'detail': 'Team access is not enabled.'}, status_code=404)
        if limited(login_attempts, 10):
            return JSONResponse({'detail': 'Too many login attempts. Wait one minute.'}, status_code=429, headers={'Retry-After': '60'})
        raw = bytearray()
        async for chunk in request.stream():
            raw.extend(chunk)
            if len(raw) > 2048:
                return JSONResponse({'detail': 'Login request too large.'}, status_code=413)
        try:
            supplied = json.loads(raw).get('passcode')
        except (ValueError, AttributeError, UnicodeError):
            supplied = None
        if not isinstance(supplied, str) or not hmac.compare_digest(supplied.encode('utf-8'), key):
            return JSONResponse({'detail': 'Incorrect team passcode.'}, status_code=401)
        value = str(int(time.time()) + SESSION_SECONDS) + '.' + secrets.token_hex(16)
        response = JSONResponse({'ok': True})
        response.set_cookie(COOKIE, value + '.' + signature(value), max_age=SESSION_SECONDS,
                            httponly=True, secure=cloud or request.url.scheme == 'https', samesite='strict')
        return response

    @app.post('/auth/logout', include_in_schema=False)
    def logout():
        response = JSONResponse({'ok': True})
        response.delete_cookie(COOKIE)
        return response
