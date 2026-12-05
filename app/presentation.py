"""Reviewed English display only; source files and quantitative facts stay unchanged."""
import hashlib
import json
from pathlib import Path


def source_fingerprint(recipe):
    text = json.dumps([recipe['title'], recipe['instructions']], ensure_ascii=False)
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def english_catalog(catalog):
    # Copy only translated records. Preserve the injected catalog's live quantitative
    # objects for existing callers/tests; never edit the original text in place.
    result = {**catalog, 'recipes': [], 'ingredients': dict(catalog['ingredients'])}
    translations = json.loads((Path(__file__).resolve().parents[1] / 'data' / 'english_display.json').read_text(encoding='utf-8'))
    for original in catalog['recipes']:
        recipe = original
        translated = translations.get(recipe['id'])
        if translated:
            if translated['source_sha256'] != source_fingerprint(recipe):
                raise ValueError('Recipe text changed; review its English translation before serving it.')
            recipe = {**original, 'source_text': {key: original[key] for key in ('title', 'instructions')},
                      **{key: translated[key] for key in ('title', 'instructions')}}
        result['recipes'].append(recipe)
    for key, ingredient in catalog['ingredients'].items():
        if ' / ' in ingredient['name']:
            result['ingredients'][key] = {**ingredient, 'source_name': ingredient['name'],
                                         'name': ingredient['name'].rsplit(' / ', 1)[1].strip()}
    return result
