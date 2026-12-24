"""Hugging Face tool selection through an explicitly free cloud model."""

import json
import os
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


FREE_MODEL = 'openrouter/free'
API_URL = 'https://router.huggingface.co/v1/chat/completions'
ENV_FILE = Path(__file__).with_name('.env')


def setting(name, default=None):
    if value := os.getenv(name):
        return value
    if ENV_FILE.is_file():
        for line in ENV_FILE.read_text(encoding='utf-8-sig').splitlines():
            key, separator, value = line.partition('=')
            if separator and key.strip() == name:
                return value.strip().strip('"\'') or default
    return default


def token():
    return setting('HF_TOKEN')


def tool_call(prompt, instructions, tools, api_key):
    model = setting('HF_MODEL', FREE_MODEL)
    if model != FREE_MODEL and not model.endswith(':free'):
        raise ValueError('HF_MODEL must be openrouter/free or an explicitly free model ID ending in :free.')
    functions = [
        {'type': 'function', 'function': {key: tool[key] for key in ('name', 'description', 'parameters')}}
        for tool in tools
    ]
    data = {
        'model': model, 'messages': [{'role': 'system', 'content': instructions},
                                     {'role': 'user', 'content': prompt.strip()}],
        'tools': functions, 'tool_choice': 'auto', 'max_tokens': 500,
    }
    request = Request(API_URL, data=json.dumps(data).encode('utf-8'),
                      headers={'Authorization': f'Bearer {api_key}', 'Content-Type': 'application/json'})
    try:
        with urlopen(request, timeout=25) as response:
            answers = json.load(response)
    except HTTPError as error:
        messages = {
            401: 'Hugging Face rejected the token. Check HF_TOKEN.',
            402: 'Hugging Face requires inference credits for this account.',
            403: 'Hugging Face denied inference. Check that the token has Inference Providers permission.',
            400: 'Hugging Face could not serve the configured free model with tool calling.',
            404: 'The configured free model is unavailable through Hugging Face.',
            429: 'The free inference route is rate limited. Try again later.',
        }
        raise RuntimeError(messages.get(error.code, f'Hugging Face inference returned HTTP {error.code}.')) from None
    except (URLError, TimeoutError) as error:
        raise RuntimeError('Could not reach Hugging Face inference.') from error
    try:
        choice = answers['choices'][0]
        calls = choice['message'].get('tool_calls') or []
        if choice.get('finish_reason') == 'length':
            raise ValueError('The cloud model ran out of tokens.')
        if not calls:
            return None
        if len(calls) != 1:
            raise ValueError('The cloud model must propose exactly one tool.')
        call = calls[0]['function']
        return call['name'], json.loads(call['arguments'])
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as error:
        raise ValueError('Hugging Face returned an invalid tool response.') from error
