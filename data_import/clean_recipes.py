"""Source-preserving extraction and conservative cleaning; no LLM guesses.

python -m data_import.clean_recipes
Outputs a separate queryable library. Does not change the live planner catalog.
"""
import csv
import hashlib
import itertools
import json
import re
import sqlite3
from collections import Counter
from fractions import Fraction
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'}


class Node:
    def __init__(self, tag='', attrs=(), parent=None):
        self.tag, self.attrs, self.parent, self.children = tag, dict(attrs), parent, []

    def text(self):
        return re.sub(r'\s+', ' ', ' '.join(c.text() if isinstance(c, Node) else c for c in self.children)).strip()

    def find(self, tag=None, cls=None):
        for child in self.children:
            if isinstance(child, Node):
                if (tag is None or child.tag == tag) and (cls is None or cls in child.attrs.get('class', '').split()):
                    yield child
                yield from child.find(tag, cls)


class Tree(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.root = Node()
        self.stack = [self.root]
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        n = Node(tag, attrs, self.stack[-1])
        self.stack[-1].children.append(n)
        if tag not in VOID:
            self.stack.append(n)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for i in range(len(self.stack)-1, 0, -1):
            if self.stack[i].tag == tag:
                self.stack = self.stack[:i]
                break

    def handle_data(self, data):
        self.stack[-1].children.append(data)


FRACTIONS = {'¼':' 1/4', '½':' 1/2', '¾':' 3/4', '⅓':' 1/3', '⅔':' 2/3', '⅛':' 1/8', '⅜':' 3/8', '⅝':' 5/8', '⅞':' 7/8'}
NUMBER = r'(?:\d+\s+\d+/\d+|\d+/\d+|\d+(?:\.\d+)?)'
AMOUNT = rf'(?P<lo>{NUMBER})(?:\s*(?:-|–|—|to|至|~|～)\s*(?P<hi>{NUMBER}))?'
UNITS = {
    'tablespoon':'tbsp', 'tablespoons':'tbsp', 'tbsp':'tbsp', 'teaspoon':'tsp', 'teaspoons':'tsp', 'tsp':'tsp',
    'cups':'cup', 'cup':'cup', 'pounds':'lb', 'pound':'lb', 'lbs':'lb', 'lb':'lb', 'ounces':'oz', 'ounce':'oz', 'oz':'oz',
    'grams':'g', 'gram':'g', 'g':'g', 'kilograms':'kg', 'kg':'kg', 'ml':'ml', 'milliliters':'ml',
    'cloves':'clove', 'clove':'clove', 'slices':'slice', 'slice':'slice', 'cans':'can', 'can':'can',
    'packages':'package', 'package':'package', 'jars':'jar', 'jar':'jar', 'quarts':'quart', 'quart':'quart',
    'pints':'pint', 'pint':'pint', 'liters':'l', 'liter':'l', 'fluid ounces':'fl_oz', 'fluid ounce':'fl_oz',
    '个':'count', '只':'count', '根':'count', '枚':'count', '瓣':'clove', '片':'slice', '块':'piece',
    '克':'g', '千克':'kg', '公斤':'kg', '毫升':'ml', '升':'l', '茶匙':'tsp', '汤匙':'tbsp',
}
UNIT_PATTERN = '|'.join(re.escape(k) for k in sorted(UNITS, key=len, reverse=True))
COUNT_FOODS = r'(?:eggs?|apples?|bananas?|onions?|carrots?|potatoes|potato|tomatoes|tomato|lemons?|limes?|avocados?|pears?|peaches|peach|tortillas?)\b'


def number(s):
    return float(sum((Fraction(p) for p in s.split()), Fraction(0)))


def parse_ingredient(raw, language='en'):
    text = raw.strip().replace('**', '').replace('⁄', '/').replace('（', '(').replace('）', ')')
    for ch, value in FRACTIONS.items():
        text = text.replace(ch, value)
    text = re.sub(r'\s+', ' ', text).strip()
    text = re.sub(r'(?<=\d)\s+and\s+(?=\d+/\d+)', ' ', text, flags=re.I)
    issues = []
    if re.search(r'\bplus\b|\+\s*\d', text, re.I): issues.append('compound_amount_review')
    if language == 'en' and '*' in text: issues.append('footnote_review')
    if re.search(r'\bor\b|或者|或', text, re.I): issues.append('alternative')
    if re.search(r'\boptional\b|可选', text, re.I): issues.append('optional')
    if re.search(r'\b(?:about|approximately|as needed|to taste)\b|适量|少许|酌量|大约|约\s*\d', text, re.I): issues.append('approximate_or_unquantified')
    match = re.search(AMOUNT, text) if language == 'zh' else re.match(AMOUNT, text)
    lo = hi = unit = unit_raw = None
    food = text
    if match:
        try:
            lo, hi = number(match['lo']), number(match['hi'] or match['lo'])
        except (ValueError, ZeroDivisionError):
            issues.append('invalid_quantity')
        if match['hi']: issues.append('quantity_range')
        if lo is not None and lo <= 0: issues.append('nonpositive_quantity_review')
        if match.start() and text[match.start()-1] in '-−': issues.append('negative_quantity_review')
        rest = text[match.end():].lstrip()
        u = re.match(rf'({UNIT_PATTERN})(?![a-zA-Z])\.?\s*', rest, re.I)
        if u:
            unit_raw = u[1]
            unit = UNITS[unit_raw.lower()]
            food = (text[:match.start()].rstrip(' =:：') if language == 'zh' else rest[u.end():].strip())
            if unit in ('can', 'package', 'jar'):
                issues.append('package_size_review')
            if re.match(r'\s*[-–~至～]\s*\d', rest[u.end():]): issues.append('embedded_amount_review')
            if re.search(rf'{NUMBER}\s*(?:{UNIT_PATTERN})(?![a-zA-Z])', rest[u.end():], re.I):
                issues.append('multiple_amounts_review')
            if re.match(r'\s*[=＝]', rest[u.end():]): issues.append('unit_conversion_note')
            if not food: issues.append('food_name_unresolved')
        elif language == 'en' and re.match(r'(?:small |medium |large |extra-large )?' + COUNT_FOODS, rest, re.I):
            unit, food = 'count', rest
        else:
            issues.append('unit_unresolved')
    else:
        issues.append('quantity_unresolved')
    if re.search(r'\([^)]*\d[^)]*\)', text): issues.append('parenthetical_measure_review')
    if language == 'zh' and re.search(r'每人|每份|人数|份数|/\s*(?:人|per\b)|\*|×|\bn\b', text, re.I): issues.append('formula_or_per_person')
    return {'raw': raw, 'food_text': food, 'quantity_min': lo, 'quantity_max': hi,
            'unit': unit, 'unit_raw': unit_raw, 'issues': sorted(set(issues))}


def time_value(raw):
    result = {'raw': raw, 'min_minutes': None, 'max_minutes': None}
    if not raw: return result
    pattern = rf'^\s*{AMOUNT}\s*(minutes?|hours?)\s*$'
    m = re.match(pattern, raw, re.I)
    if m:
        factor = 60 if m[3].lower().startswith('hour') else 1
        result.update(min_minutes=number(m['lo']) * factor, max_minutes=number(m['hi'] or m['lo']) * factor)
    return result


def parse_medline(html):
    tree = Tree(html).root
    title = next(tree.find('h1'), Node()).text()
    info = next(tree.find(cls='recipe-info'), Node()).text()
    nutrition_text = next(tree.find(cls='mp-nutrition'), Node()).text()
    ingredients, directions = [], []
    for heading in tree.find('h3'):
        if heading.text().lower() == 'ingredients':
            ingredients = [n.text() for n in heading.parent.find('li')]
        if heading.text().lower() == 'directions':
            ordered = next(heading.parent.find('ol'), None)
            directions = [n.text() for n in (ordered or heading.parent).find('li')]
    servings_info = re.search(r'Number of Servings:\s*(\d+(?:\.\d+)?)', info, re.I)
    servings_label = re.search(r'(\d+(?:\.\d+)?)\s+servings per container', nutrition_text, re.I)
    values = {float(m[1]) for m in (servings_info, servings_label) if m}
    issues = []
    count = next(iter(values)) if len(values) == 1 else None
    if len(values) > 1: issues.append('serving_count_conflict')
    if not values: issues.append('servings_missing')
    if re.search(r'Number of Servings:\s*\d+(?:\.\d+)?\s*(?:to|[-–])\s*\d', info, re.I):
        count = None
        issues.append('serving_range_review')
    if count is not None and count <= 0:
        issues.append('servings_not_positive'); count = None
    nutrients = {}
    for field, label in [('kcal','Calories'), ('protein_g','Protein'), ('carbs_g','Total Carbohydrate'), ('fat_g','Total Fat')]:
        m = re.search(r'\b' + label + r'\s+(\d+(?:\.\d+)?)\s*' + (r'g\b' if field != 'kcal' else ''), nutrition_text, re.I)
        nutrients[field] = float(m[1]) if m else None
    if any(v is None for v in nutrients.values()): issues.append('macro_label_incomplete')
    per_serving = bool(re.search(r'Amount Per Serving', nutrition_text, re.I))
    if not per_serving: issues.append('nutrition_basis_unconfirmed')
    size = re.search(r'Serving size\s+(.+?)(?:Amount Per Serving|Calories)', nutrition_text, re.I)
    time_fields = {}
    for key, label in [('prep','Prep time'), ('cook','Cook time'), ('total','Total time')]:
        match = re.search(label + r':\s*(.*?)(?=Prep time:|Cook time:|Total time:|Number of Servings:|$)', info, re.I)
        time_fields[key] = time_value(match[1].strip() if match else None)
    note_sections = [n.parent.text() for n in tree.find('h3') if n.text().lower() == 'directions']
    notes = note_sections[0].split('Notes:', 1)[1].strip() if note_sections and 'Notes:' in note_sections[0] else None
    if not ingredients: issues.append('ingredients_missing')
    if not directions: issues.append('directions_missing')
    if re.search(r'\b(?:grease|greased|cooking spray|spray.*pan)\b', ' '.join(directions), re.I):
        issues.append('instruction_fat_amount_review')
    return {'title': title, 'ingredient_lines': [parse_ingredient(x) for x in ingredients],
            'directions': directions, 'servings_count': count,
            'servings_evidence': {'recipe_info': info, 'label_count': float(servings_label[1]) if servings_label else None},
            'source_serving_size': size[1].strip() if size else None,
            'nutrition': {'basis': 'per_source_serving' if per_serving else 'unknown', **nutrients},
            'nutrition_label_text': nutrition_text, 'source_notes': notes, 'time': time_fields, 'issues': issues}


def parse_howtocook(text):
    heading = re.search(r'^#\s+(.+)$', text, re.M)
    parts = re.split(r'^##\s+(.+)$', text, flags=re.M)
    sections = {parts[i].strip(): parts[i+1].strip() for i in range(1, len(parts)-1, 2)}
    raw_ingredients = sections.get('必备原料和工具', '')
    calculation = sections.get('计算', '')
    ingredient_lines = re.findall(r'^\s*[-*+]\s+(.+)$', raw_ingredients, re.M)
    calculated_lines = re.findall(r'^\s*[-*+]\s+(.+)$', calculation, re.M)
    energy = re.search(r'预估卡路里[：:]\s*(\d+(?:\.\d+)?)\s*大卡', text)
    serving_mentions = [line.strip() for line in calculation.splitlines()
                        if re.search(r'人|份|人数', line)]
    candidate = re.search(r'(?:一份正好够|如下分量正好够|如下分量够)\s*([一二三四五六七八九十两\d]+)\s*个?人', calculation)
    chinese_numbers = {'一':1,'二':2,'两':2,'三':3,'四':4,'五':5,'六':6,'七':7,'八':8,'九':9,'十':10}
    person_count = (int(candidate[1]) if candidate[1].isdigit() else chinese_numbers.get(candidate[1])) if candidate else None
    return {'title': heading[1].strip() if heading else '',
            'ingredient_lines': [{'raw': x, 'issues': ['source_mixes_ingredients_and_tools']} for x in ingredient_lines],
            'calculation_lines': [parse_ingredient(x, 'zh') for x in calculated_lines],
            'calculation_text': calculation, 'directions_text': sections.get('操作', ''),
            'source_servings_claims': serving_mentions, 'servings_count': None,
            'servings_count_candidate': person_count, 'servings_candidate_status': 'person statement; formula/variant not reconciled' if person_count else 'not_extracted',
            'source_energy_estimate': {'kcal': float(energy[1]), 'basis': 'unspecified', 'verified': False} if energy else None,
            'nutrition': None, 'time': None, 'issues': ['servings_require_review', 'nutrition_basis_unconfirmed',
                                                       'ingredient_tool_separation_review', 'variant_and_instruction_review']}


def capability_flags(row, source, categories):
    kind = 'template' if source == 'howtocook' and 'template' in categories else 'recipe'
    lines = row['ingredient_lines'] if source == 'medlineplus' else row['calculation_lines']
    quantity_ready = bool(lines) and all(x.get('quantity_min') is not None and x.get('unit') and not x['issues'] for x in lines)
    n = row.get('nutrition') or {}
    return {'document_kind': kind,
            'amount_lines_parsed': sum(x.get('quantity_min') is not None and x.get('unit') is not None for x in lines),
            'quantity_structure_ready': kind == 'recipe' and quantity_ready,
            'nutrition_label_ready': kind == 'recipe' and source == 'medlineplus' and row['servings_count'] is not None and n.get('basis') == 'per_source_serving' and all(n.get(x) is not None for x in ('kcal','protein_g','carbs_g','fat_g')),
            'retrieval_ready': kind == 'recipe' and bool(row['title'] and row['ingredient_lines'] and (row.get('directions') or row.get('directions_text'))),
            'recipe_scaling_candidate': kind == 'recipe' and quantity_ready and row['servings_count'] is not None and not row['issues'],
            'planning_ready': False}


def main():
    manifest = json.loads((ROOT / 'download_manifest.json').read_text(encoding='utf-8'))
    categories = json.loads((ROOT / 'medline_categories.json').read_text(encoding='utf-8'))
    curated = json.loads((ROOT.parent / 'data/recipes.json').read_text(encoding='utf-8'))
    curated_map = {r['source_url']: r for r in curated}
    records = []
    for path, meta in sorted(manifest.items()):
        if 'error' in meta: continue
        source = 'medlineplus' if path.startswith('medline/recipes/') else 'howtocook' if path.startswith('howtocook/dishes/') and path.endswith('.md') else None
        if source is None: continue
        raw = (ROOT / 'raw' / path).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == meta['sha256'], path
        row = parse_medline(raw.decode('utf-8-sig')) if source == 'medlineplus' else parse_howtocook(raw.decode('utf-8-sig'))
        url = meta['url']
        short = path.split('/')[-1].removesuffix('.html') if source == 'medlineplus' else path.removeprefix('howtocook/').removesuffix('.md')
        row.update(id=source + ':' + short, source=source, language='en' if source == 'medlineplus' else 'zh',
                   provenance=meta, source_categories=sorted(set(categories.get(url, []))) if source == 'medlineplus' else [path.split('/')[2]],
                   cuisine='unverified', food_identity_mapping_status='pending', allergen_review_status='unknown',
                   meal_role_review_status='unknown', price_status='missing', planning_ready=False)
        lines = row['ingredient_lines'] if source == 'medlineplus' else row['calculation_lines']
        row.update(capability_flags(row, source, row['source_categories']))
        existing = curated_map.get(url)
        row['existing_curated_link'] = {'id': existing['id'], 'computable_in_old_app': existing.get('quantities_complete') is not False} if existing else None
        row['review_issues'] = sorted(set(row['issues'] + list(itertools.chain.from_iterable(x['issues'] for x in lines)) +
                                        ['food_identity_mapping_pending','allergen_review_pending','meal_role_review_pending','price_missing']))
        records.append(row)
    for r in records:
        normalized = re.sub(r'[^\w\u4e00-\u9fff]', '', r['title'].lower().removesuffix('的做法'))
        r['normalized_title'] = normalized
        r['content_fingerprint'] = hashlib.sha256(json.dumps([r['ingredient_lines'], r.get('directions', r.get('directions_text'))],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    title_counts = Counter(r['normalized_title'] for r in records)
    content_counts = Counter(r['content_fingerprint'] for r in records)
    for r in records:
        if title_counts[r['normalized_title']] > 1: r['review_issues'].append('duplicate_title_review')
        if content_counts[r['content_fingerprint']] > 1: r['review_issues'].append('duplicate_content_review')
        if r['document_kind'] != 'recipe': r['review_issues'].append('not_a_recipe_template')
    output = ROOT / 'cleaned'
    output.mkdir(exist_ok=True)
    (output / 'recipes.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in records), encoding='utf-8')
    database = ROOT.parent / 'data/recipe_library.sqlite'
    building = database.with_suffix('.building.sqlite')
    with sqlite3.connect(building) as db:
        db.executescript('''
          CREATE TABLE IF NOT EXISTS recipes (id TEXT PRIMARY KEY, source TEXT, language TEXT, title TEXT,
            categories_json TEXT, servings REAL, kcal REAL, protein_g REAL, retrieval_ready INTEGER,
            nutrition_label_ready INTEGER, quantity_structure_ready INTEGER, recipe_scaling_candidate INTEGER,
            planning_ready INTEGER, source_url TEXT, payload_json TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS ingredient_lines (recipe_id TEXT, line_kind TEXT, line_index INTEGER,
            raw_text TEXT, quantity_min REAL, quantity_max REAL, unit TEXT, issues_json TEXT,
            PRIMARY KEY(recipe_id,line_kind,line_index));
          CREATE TABLE IF NOT EXISTS review_issues (recipe_id TEXT, issue TEXT, PRIMARY KEY(recipe_id,issue));
          CREATE TABLE IF NOT EXISTS import_metadata (key TEXT PRIMARY KEY, value TEXT);
          DELETE FROM ingredient_lines; DELETE FROM review_issues; DELETE FROM recipes; DELETE FROM import_metadata;
        ''')
        for r in records:
            n = r.get('nutrition') or {}
            db.execute('INSERT INTO recipes VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (r['id'],r['source'],r['language'],r['title'],json.dumps(r['source_categories']),r['servings_count'],
                        n.get('kcal'),n.get('protein_g'),r['retrieval_ready'],r['nutrition_label_ready'],r['quantity_structure_ready'],
                        r['recipe_scaling_candidate'],r['planning_ready'],r['provenance']['url'],json.dumps(r,ensure_ascii=False)))
            for kind in ('ingredient_lines','calculation_lines'):
                for i, x in enumerate(r.get(kind, [])):
                    db.execute('INSERT INTO ingredient_lines VALUES (?,?,?,?,?,?,?,?)',
                               (r['id'],kind,i,x['raw'],x.get('quantity_min'),x.get('quantity_max'),x.get('unit'),json.dumps(x['issues'])))
            db.executemany('INSERT INTO review_issues VALUES (?,?)', [(r['id'],x) for x in r['review_issues']])
        db.execute('INSERT INTO import_metadata VALUES (?,?)',('manifest_sha256',hashlib.sha256((ROOT/'download_manifest.json').read_bytes()).hexdigest()))
        db.execute('INSERT INTO import_metadata VALUES (?,?)',('purpose','Source-preserving retrieval library; planning gates must be reviewed separately.'))
    db.close()
    building.replace(database)
    stats = {}
    for source in ('medlineplus','howtocook'):
        subset = [r for r in records if r['source'] == source]
        stats[source] = {'records':len(subset), **{key:sum(bool(r[key]) for r in subset) for key in
            ('retrieval_ready','nutrition_label_ready','quantity_structure_ready','recipe_scaling_candidate','planning_ready')},
            'source_energy_estimates_unspecified_basis':sum(r.get('source_energy_estimate') is not None for r in subset),
            'servings_count_candidates_not_verified':sum(r.get('servings_count_candidate') is not None for r in subset),
            'issues':dict(Counter(x for r in subset for x in r['review_issues'])),
            'categories':dict(Counter(x for r in subset for x in r['source_categories']))}
    stats['total'] = len(records)
    stats['recipe_documents'] = sum(r['document_kind'] == 'recipe' for r in records)
    stats['templates_quarantined'] = sum(r['document_kind'] == 'template' for r in records)
    stats['duplicate_title_groups'] = {k:v for k,v in title_counts.items() if v > 1}
    stats['exact_content_duplicate_groups'] = {k:v for k,v in content_counts.items() if v > 1}
    stats['database'] = str(database.relative_to(ROOT.parent))
    stats['data_sha256'] = hashlib.sha256((output/'recipes.jsonl').read_bytes()).hexdigest()
    (output / 'summary.json').write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding='utf-8')
    with (output/'review_queue.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f); w.writerow(['id','source','title','categories','servings','nutrition_label_ready','quantity_structure_ready','review_issues','source_url'])
        for r in records: w.writerow([r['id'],r['source'],r['title'],';'.join(r['source_categories']),r['servings_count'],r['nutrition_label_ready'],r['quantity_structure_ready'],';'.join(r['review_issues']),r['provenance']['url']])
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
