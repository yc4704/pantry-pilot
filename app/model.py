"""Hosted GLM by default; explicit local Qwen adapter retained for comparisons."""
import json
import os
import time

import httpx

from .vision import api_key, ENDPOINT


class ModelError(RuntimeError):
    pass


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

    def ready(self):
        # Configuration only. No paid/polling request and no connectivity claim.
        return bool(api_key())

    def complete(self, messages, schema):
        key = api_key()
        if not key:
            raise ModelError('Set ZHIPU_API_KEY in the server .env file. Manual planning still works.')
        instruction = ('Return only one JSON object matching this JSON Schema. No markdown or explanation. '
                       'Use the specified field names and constraints exactly. JSON Schema: '
                       + json.dumps(schema.model_json_schema(), ensure_ascii=False))
        # Prompt schema is not constrained decoding; parse_model_json validates it locally.
        payload = {'model': self.name, 'stream': False, 'temperature': 0,
                   'max_tokens': 4096, 'thinking': {'type': 'disabled'},
                   'messages': [{'role': 'system', 'content': instruction}] + messages}
        try:
            for attempt in range(3):
                response = httpx.post(ENDPOINT, json=payload, headers={'Authorization': 'Bearer ' + key},
                                      timeout=90, follow_redirects=False)
                if response.status_code != 429 or attempt == 2:
                    break
                try:
                    code = str(response.json().get('error', {}).get('code'))
                except (ValueError, AttributeError):
                    code = ''
                if code not in {'1302', '1303', '1305'}:
                    break  # Never retry daily quota, balance, auth, or unknown errors.
                time.sleep(2 ** (attempt + 1))
            if response.status_code in (401, 403):
                raise ModelError('BigModel rejected the key or model access. Check the standard API key and permissions.')
            if response.status_code == 429:
                raise ModelError('BigModel rate limit reached. Try again later; manual planning still works.')
            response.raise_for_status()
            choice = response.json()['choices'][0]
            if choice.get('finish_reason') == 'length':
                raise ModelError('GLM output reached its token limit. No complete plan was returned.')
            content = choice['message']['content']
            if not isinstance(content, str) or not content.strip():
                raise ModelError('GLM returned no usable text. Try again or use manual planning.')
            return content
        except httpx.TimeoutException:
            raise ModelError('GLM request timed out. Try again later; manual planning still works.') from None
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError, AttributeError):
            raise ModelError('BigModel could not return a usable response. Try again or use manual planning.') from None


def get_model():
    provider = os.getenv('MODEL_PROVIDER', 'glm').strip().lower()
    if provider == 'glm':
        return GlmModel()
    if provider == 'local':
        return LocalModel()
    raise ValueError('MODEL_PROVIDER must be glm or local')
