"""Diet style, liked proteins and dislikes over the verified catalog (v1 stage 1c).

Diet style is a hard filter. Liked proteins and liked foods are soft boosts. Dislikes are soft
penalties and never become exclusions. Groups come from the hand-reviewed data file, not a model.
"""
import json
import re
from functools import lru_cache
from pathlib import Path

GROUPS_FILE = Path(__file__).resolve().parents[1] / 'data' / 'ingredient_groups.json'
DIET_BLOCKS = {
    'none': set(),
    'vegetarian': {'poultry', 'beef', 'pork', 'fish', 'shellfish'},
    'vegan': {'poultry', 'beef', 'pork', 'fish', 'shellfish', 'egg', 'dairy'},
    'pescatarian': {'poultry', 'beef', 'pork'},
    'no_pork': {'pork'},
    'halal': {'pork', 'alcohol'},
}
DIET_LABELS = {'vegetarian': 'vegetarian', 'vegan': 'vegan', 'pescatarian': 'pescatarian', 'no_pork': 'no pork',
               'halal': 'no pork or alcohol, not certified halal'}
LIKED_PROTEIN_BOOST = 2
LIKED_FOOD_BOOST = 2
DISLIKE_PENALTY = 3


@lru_cache(maxsize=1)
def _data():
    return json.loads(GROUPS_FILE.read_text(encoding='utf-8'))


def ingredient_group(ingredient_id):
    # Ingredients missing from the reviewed file are 'other': never assumed to be plant-based or meat.
    return _data()['groups'].get(ingredient_id, 'other')


def diet_violations(recipe, diet_style):
    blocked = DIET_BLOCKS.get(diet_style or 'none', set())
    found = {row['ingredient_id'] for row in recipe['ingredients'] if ingredient_group(row['ingredient_id']) in blocked}
    # User dishes: free-text lines carry keyword groups (e.g. "bacon" -> pork) found when the dish was saved.
    found |= {row['name'] for row in recipe.get('free_groups', []) if set(row['groups']) & blocked}
    return sorted(found)


def _words(text):
    return re.findall(r'[a-z]+|[一-鿿]+', text.lower())


def _singular(word):
    return word[:-1] if len(word) > 3 and word.endswith('s') and not word.endswith('ss') else word


def _phrase_in(phrase, words):
    target = [_singular(w) for w in _words(phrase)]
    words = [_singular(w) for w in words]
    n = len(target)
    return bool(target) and any(words[i:i + n] == target for i in range(len(words) - n + 1))


def ingredient_words(ingredient_id, catalog):
    name = catalog['ingredients'][ingredient_id]['name'].split(';')[0]
    return _words(name.replace('/', ' ')) + _words(ingredient_id.replace('_', ' '))


def match_texts(texts, catalog):
    """Map free text to catalog ingredient ids by whole-word match. Unmatched text maps to []."""
    return {text: sorted(i for i in catalog['ingredients'] if _words(text) and _phrase_in(text, ingredient_words(i, catalog)))
            for text in texts}


def dislike_matches(profile, catalog):
    return match_texts(profile.dislikes, catalog)


# Onboarding cuisine chips name a cuisine, not a dish; they match the recipe's cuisine field.
CUISINE_KEYS = {'chinese home cooking': 'chinese', 'mexican': 'mexican', 'italian': 'italian', 'korean': 'korean'}


def liked_food_matches(food, recipe):
    if _phrase_in(food, _words(recipe['title'])):
        return True
    return _phrase_in(CUISINE_KEYS.get(food.strip().lower(), food), _words(recipe.get('cuisine', '')))


def taste_score(recipe, profile, catalog, dislikes=None):
    ids = {row['ingredient_id'] for row in recipe['ingredients']}
    tags = _data()['protein_tags']
    score = sum(LIKED_PROTEIN_BOOST for tag in profile.liked_proteins if ids & set(tags.get(tag, [])))
    score += sum(LIKED_FOOD_BOOST for food in profile.liked_foods if liked_food_matches(food, recipe))
    dislikes = dislike_matches(profile, catalog) if dislikes is None else dislikes
    score -= sum(DISLIKE_PENALTY for matched in dislikes.values() if ids & set(matched))
    return score


def disliked_in(recipe, profile, catalog, dislikes=None):
    ids = {row['ingredient_id'] for row in recipe['ingredients']}
    dislikes = dislike_matches(profile, catalog) if dislikes is None else dislikes
    return [text for text, matched in dislikes.items() if ids & set(matched)]
