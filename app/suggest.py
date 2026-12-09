"""Catalog suggestions for scan rows the model could not match (v1 stage 3).

Deterministic code, not the model: token overlap between the scanned name and catalog ingredient
names, plus a small synonym map. The vision prompt's strict identity rule is unchanged; these are only
offered to the user, who picks one (or keeps the item as other food).
"""
import re

LIMIT = 3
# Phrases folded to one token on both sides, so "green onions" and "scallion" meet.
PHRASES = [('spring onion', 'scallion'), ('green onion', 'scallion'), ('bell pepper', 'bellpepper'),
           ('milk drink', 'milk'), ('dairy drink', 'milk')]
# Single words that also stand for a broader catalog token.
WORD_ALSO = {'pepper': 'bellpepper', 'dairy': 'milk', 'scallion': 'scallion'}
# Size, cut and unit words say nothing about what the food is.
STOP = {'medium', 'large', 'small', 'chopped', 'diced', 'sliced', 'minced', 'raw', 'fresh', 'whole', 'stalk',
        'edible', 'estimate', 'count', 'cup', 'tsp', 'tbsp', 'oz', 'g', 'ml', 'lb', 'drink', 'of', 'and', 'a',
        'the', 'with', 'canned', 'cooked', 'piece', 'pieces', 'bunch', 'pack', 'bottle', 'box'}
# Forms you rarely mean when you scan a whole food; dropped unless the scan names them.
FORM_WORDS = {'powder', 'powdered', 'flake', 'ground', 'dried', 'extract'}
# Colours and the like never identify a food on their own ("red" must not suggest a red apple).
MODIFIERS = {'red', 'green', 'yellow', 'white', 'black', 'brown', 'orange', 'purple', 'sweet', 'lowfat', 'nonfat'}

# Explicit aliases only; preserve surrounding words rather than guessing unknown foods.
FOOD_ALIASES = {'牛油果': 'avocado', '鳄梨': 'avocado', '苹果': 'apple', '黄豆': 'soybean',
                '大豆': 'soybean', '毛豆': 'edamame', '豆腐': 'tofu', '豆浆': 'soy milk',
                '酱油': 'soy sauce', '牛奶': 'milk', '鸡蛋': 'egg', '花生': 'peanut',
                '椰奶': 'coconut milk', '椰乳': 'coconut milk', '茄子': 'eggplant'}


def normalize_food_name(text):
    text = str(text).lower()
    for phrase, replacement in FOOD_ALIASES.items():
        text = text.replace(phrase, ' ' + replacement + ' ')
    return text


def _singular(word):
    if len(word) > 4 and word.endswith('oes'):
        return word[:-2]
    if len(word) > 4 and word.endswith('ies'):
        return word[:-3] + 'y'
    return word[:-1] if len(word) > 3 and word.endswith('s') and not word.endswith('ss') else word


def tokens(text, query=False):
    text = re.sub(r'\(.*?\)', ' ', normalize_food_name(text).split(';')[0]).replace('-', '')
    words = [_singular(w) for w in re.findall(r'[a-z0-9]+', text)]
    joined = ' '.join(words)
    for phrase, token in PHRASES:
        joined = re.sub(rf'\b{phrase}\b', token, joined)
    out = {w for w in joined.split() if w not in STOP}
    if query:
        out |= {WORD_ALSO[w] for w in out if w in WORD_ALSO}
    return out


def display_name(ingredient):
    return ingredient['name'].split(';')[0].split(' / ')[-1].strip()


def score(query, ingredient):
    item = tokens(display_name(ingredient))
    if not item:
        return 0
    shared = query & item
    if not shared - MODIFIERS:
        return 0
    overlap = len(shared)
    value = overlap + overlap / len(item)
    if item & FORM_WORDS and not query & FORM_WORDS:
        value -= 1.5
    if ingredient.get('unit') == 'tsp' and not query & FORM_WORDS:
        value -= 1  # spices and seasonings are not what a fridge photo shows
    return value


def suggest(name, ingredients, limit=LIMIT):
    """Top catalog matches for a scanned name: [{ingredient_id, name, unit}], best first, ties by id."""
    query = tokens(name, query=True)
    if not query:
        return []
    ranked = sorted(((score(query, ing), iid) for iid, ing in ingredients.items()), key=lambda x: (-x[0], x[1]))
    return [{'ingredient_id': iid, 'name': display_name(ingredients[iid]), 'unit': ingredients[iid]['unit']}
            for value, iid in ranked[:limit] if value > 0.5]
