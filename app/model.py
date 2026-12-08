"""Hosted GLM by default; explicit local Qwen adapter retained for comparisons."""
import json
import math
import os
import random
import time
from threading import Lock

import httpx

from .vision import api_key, ENDPOINT
from .diagnostics import event
from .provider_errors import retry_delay, provider_code

ESTIMATE_STOP = '<END_ESTIMATE>'


class ModelError(RuntimeError):
    def __init__(self, message, *, code='model_unavailable', status=503, retryable=False,
                 retry_after=None, provider_code=None, upstream_status=None, attempts=0,
                 finish_reason=None, output_length=None):
        super().__init__(message)
        self.code, self.status, self.retryable = code, status, retryable
        self.retry_after, self.provider_code = retry_after, provider_code
        self.upstream_status, self.attempts = upstream_status, attempts
        self.finish_reason, self.output_length = finish_reason, output_length


def parse_model_json(text, schema):
    text = text.strip()
    if text.startswith('```') and text.endswith('```'):
        text = text.split('\n', 1)[1].rsplit('```', 1)[0].strip()
    def invalid_constant(value):
        raise ValueError(f'Nonfinite JSON value: {value}')
    return schema.model_validate(json.loads(text, parse_constant=invalid_constant))


class LocalModel:
    provider = 'local'
    def __init__(self, url=None, name=None):
        self.url = (url or os.getenv('MODEL_BASE_URL', 'http://127.0.0.1:8081/v1')).rstrip('/')
        self.name = name or os.getenv('MODEL_NAME', 'qwen2.5-1.5b-instruct')

    def complete(self, messages, schema):
        payload = {'model': self.name, 'messages': messages, 'temperature': 0,
                   'seed': 5560, 'max_tokens': 3000,
                   'response_format': {'type': 'json_schema', 'json_schema': {
                       'name': 'structured_result', 'strict': True, 'schema': schema.model_json_schema()}}}
        try:
            response = httpx.post(self.url + '/chat/completions', json=payload, timeout=300, trust_env=False)
            response.raise_for_status()
            body = response.json()
            choice = body['choices'][0]
            if choice.get('finish_reason') == 'length':
                raise ModelError('Model output exceeded token limit. Reduce the request or use a stronger model.')
            return choice['message']['content']
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
            raise ModelError('Local model unavailable or returned an invalid response. Start the model server; manual planning still works.') from exc

    def ready(self):
        try:
            response = httpx.get(self.url + '/models', timeout=2, trust_env=False)
            return response.status_code == 200
        except httpx.HTTPError:
            return False


class GlmModel:
    name = 'glm-4.7-flash'
    provider = 'BigModel'

    def __init__(self, *, max_attempts=3):
        self.name = os.getenv('GLM_TEXT_MODEL', 'glm-4.7-flash').strip()
        if self.name not in {'glm-4.7-flash', 'glm-4.7-flashx'}:
            raise ValueError('GLM_TEXT_MODEL must be glm-4.7-flash or glm-4.7-flashx')
        self._cooldown_until = 0
        self._cooldown_lock = Lock()
        self._max_attempts = max_attempts

    def limited(self, delay, code=None, attempts=0):
        with self._cooldown_lock:
            self._cooldown_until = max(self._cooldown_until, time.monotonic() + delay)
        return ModelError('GLM is temporarily rate-limited or busy. Wait before retrying; manual meal swaps still work.',
                          code='model_rate_limited', status=429, retryable=True, retry_after=delay,
                          provider_code=code, upstream_status=429, attempts=attempts)

    def ready(self):
        # Configuration only. No paid/polling request and no connectivity claim.
        return bool(api_key())

    def complete(self, messages, schema):
        with self._cooldown_lock:
            remaining = math.ceil(self._cooldown_until - time.monotonic())
        if remaining > 0:
            raise ModelError('GLM is cooling down after a rate limit. Manual meal swaps still work.',
                             code='model_rate_limited', status=429, retryable=True, retry_after=remaining)
        key = api_key()
        if not key:
            raise ModelError('Set ZHIPU_API_KEY on the server. Manual planning still works.', code='model_auth')
        instruction = ('Return only one JSON object matching this JSON Schema. No markdown or explanation. '
                       'Use the specified field names and constraints exactly. JSON Schema: '
                       + json.dumps(schema.model_json_schema(), ensure_ascii=False))
        # Prompt schema is not constrained decoding; parse_model_json validates it locally.
        payload = {'model': self.name, 'stream': False, 'temperature': 0,
                   'max_tokens': 4096, 'thinking': {'type': 'disabled'},
                   'messages': [{'role': 'system', 'content': instruction}] + messages}
        if schema.__name__ == 'DishEstimate':
            try:
                count = len(json.loads(messages[-1]['content'])['lines'])
            except (ValueError, TypeError, IndexError, KeyError):
                count = 40
            payload.update(max_tokens=min(4096, 192 + 88 * max(1, count)),
                           temperature=0.2, stop=[ESTIMATE_STOP])
            payload['messages'][0]['content'] += f' After the closing JSON brace, write {ESTIMATE_STOP}.'
        attempt = 0
        start = time.perf_counter()
        try:
            for attempt in range(self._max_attempts):
                response = httpx.post(ENDPOINT, json=payload, headers={'Authorization': 'Bearer ' + key},
                                      timeout=25 if schema.__name__ == 'PlanChoice' else 90, follow_redirects=False)
                code = provider_code(response) if response.is_error else None
                if response.is_error:
                    event('model_upstream_error', provider=self.provider, model=self.name,
                          operation=schema.__name__, upstream_status=response.status_code,
                          provider_code=code, attempt=attempt + 1)
                if schema.__name__ == 'PlanChoice' or response.status_code != 429 or code not in {'1302', '1303', '1305'}:
                    break
                delay = retry_delay(response, 5 * 2 ** attempt + random.uniform(0, 1))
                if attempt + 1 == self._max_attempts or delay > 20:
                    raise self.limited(max(30, math.ceil(delay)), code, attempt + 1)
                event('model_retry', model=self.name, attempt=attempt + 1, wait_seconds=round(delay, 2))
                time.sleep(delay)
            metadata = {'provider_code': code, 'upstream_status': response.status_code, 'attempts': attempt + 1}
            if response.status_code in (401, 403):
                raise ModelError('BigModel rejected the key or model access. Ask the demo owner to check access.',
                                 code='model_auth', **metadata)
            if response.status_code == 429:
                if code == '1113':
                    raise ModelError('BigModel reports an account balance issue. Ask the demo owner to check the account.',
                                     code='model_billing', **metadata)
                if code in {'1304', '1308', '1310', '1316', '1317', '1318', '1319', '1320', '1321'}:
                    raise ModelError('The model usage quota is exhausted. Wait for the provider reset or contact the demo owner.',
                                     code='model_quota_exhausted', **metadata)
                raise ModelError('BigModel rejected this request. Ask the demo owner to check the provider error in the logs.',
                                 code='model_provider_rejected', **metadata)
            response.raise_for_status()
            choice = response.json()['choices'][0]
            finish_reason = choice.get('finish_reason')
            if finish_reason not in ('stop', 'length', 'tool_calls', 'content_filter', 'sensitive', None):
                finish_reason = 'other'
            message = choice.get('message')
            content = message.get('content') if isinstance(message, dict) else None
            output_length = len(content) if isinstance(content, str) else 0
            if finish_reason == 'length':
                event('model_invalid_output', model=self.name, operation=schema.__name__,
                      finish_reason=finish_reason, output_length=output_length)
                raise ModelError('GLM output reached its token limit. No complete plan was returned.',
                                 code='model_invalid_output', finish_reason=finish_reason, output_length=output_length, **metadata)
            if not isinstance(content, str) or not content.strip():
                event('model_invalid_output', model=self.name, operation=schema.__name__,
                      finish_reason=finish_reason, output_length=output_length)
                raise ModelError('GLM returned no usable text. Try again or use manual planning.',
                                 code='model_invalid_output', finish_reason=finish_reason, output_length=output_length, **metadata)
            if schema.__name__ == 'DishEstimate' and finish_reason == 'stop':
                # FlashX can return the marker without its closing bracket. The caller still validates the JSON.
                content = content.rstrip().removesuffix(ESTIMATE_STOP).removesuffix(ESTIMATE_STOP[:-1]).rstrip()
            return content
        except httpx.TimeoutException:
            event('model_timeout', model=self.name, operation=schema.__name__, attempt=attempt + 1,
                  elapsed_seconds=round(time.perf_counter() - start, 2))
            raise ModelError('GLM request timed out. Try again later; manual planning still works.',
                             code='model_timeout', attempts=attempt + 1) from None
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError, AttributeError):
            event('model_response_error', model=self.name, operation=schema.__name__, attempt=attempt + 1)
            raise ModelError('BigModel could not return a usable response. Try again or use manual planning.',
                             code='model_unavailable', attempts=attempt + 1) from None


def get_model():
    provider = os.getenv('MODEL_PROVIDER', 'glm').strip().lower()
    if provider == 'glm':
        return GlmModel()
    if provider == 'local':
        return LocalModel()
    raise ValueError('MODEL_PROVIDER must be glm or local')
