"""Free local inference; connection failures are errors, never fake plans."""
import json
import os

import httpx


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
