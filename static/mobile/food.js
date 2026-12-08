// Food display helpers for the mobile app: emoji, kitchen zone, store section, amounts and recipe-step
// parsing. Pure functions only (no DOM, no fetch), so Node tests can import this module directly.
// Emoji stand in for drawn icons in v0: swap FOOD_RULES / FOOD_IDS to change every icon in one place.

// Spices are tracked as have / don't have and are never deducted (backend rule: catalog unit tsp).
export const isSpice = ing => (ing && ing.unit) === 'tsp';

export function displayRecipeTitle(title, recipes = []) {
  const text = String(title || '');
  const reviewed = recipes.find(r => r.source_text?.title === text);
  if (reviewed) return reviewed.title;
  return text.includes(' / ') ? text.split(' / ').pop().trim() : text;
}

// Explicit picks where keyword rules would guess wrong. [emoji, zone, section]
const FOOD_IDS = {
  butter: ['🧈', 'spice', 'dairy'],
  egg_hardboiled: ['🥚', 'fridge', 'dairy'],
  ice_crushed: ['🧊', 'fridge', 'frozen'],
  water: ['💧', 'shelf', 'pantry'],
  water_ml: ['💧', 'shelf', 'pantry'],
  cream_chicken_10_5oz_can: ['🥫', 'shelf', 'pantry'],
  chicken_broth: ['🥣', 'shelf', 'pantry'],
  chicken_bouillon_tsp: ['🧂', 'spice', 'spices'],
  vegetable_bouillon: ['🧂', 'spice', 'spices'],
  vanilla_soy_milk: ['🥛', 'fridge', 'dairy'],
  pinto_beans_can: ['🫘', 'shelf', 'pantry'],
  tuna_water_5oz_can: ['🐟', 'shelf', 'pantry'],
  salmon_5oz_can: ['🐟', 'shelf', 'pantry'],
  pineapple_drained_cup: ['🍍', 'shelf', 'pantry'],
  ginger_thin_slice: ['🫚', 'fridge', 'produce'],
  salsa: ['🥫', 'fridge', 'pantry'],
  fitness_almonds_g: ['🥜', 'shelf', 'pantry'],
  potato_boiled_diced: ['🥔', 'fridge', 'produce'],
  powdered_milk: ['🥛', 'shelf', 'dairy'],
};

// First match wins; tested against "<id> <name>" in lower case.
const FOOD_RULES = [
  [/frozen/, null, 'fridge', 'frozen'],
  [/egg noodle|noodle/, '🍜', 'shelf', 'grains'],
  [/\begg/, '🥚', 'fridge', 'dairy'],
  [/yogurt|buttermilk/, '🥣', 'fridge', 'dairy'],
  [/milk/, '🥛', 'fridge', 'dairy'],
  [/cheddar|mozzarella|parmesan|cheese/, '🧀', 'fridge', 'dairy'],
  [/mayonnaise/, '🫙', 'fridge', 'dairy'],
  [/tofu/, '🥡', 'fridge', 'dairy'],
  [/chicken|turkey/, '🍗', 'fridge', 'meat'],
  [/beef|sirloin|steak/, '🥩', 'fridge', 'meat'],
  [/salmon|tuna|fish/, '🐟', 'fridge', 'meat'],
  [/soy sauce|soy_sauce|oyster|vinegar|sherry|mustard/, '🍶', 'shelf', 'spices'],
  [/applesauce/, '🍎', 'shelf', 'pantry'],
  [/bean/, '🫘', 'shelf', 'pantry'],
  [/canned|can\b|sauce|salsa|marinara|stewed/, '🥫', 'shelf', 'pantry'],
  [/broccoli|cauliflower/, '🥦', 'fridge', 'produce'],
  [/spinach|celery|lettuce/, '🥬', 'fridge', 'produce'],
  [/basil|cilantro|parsley|herb/, '🌿', 'fridge', 'produce'],
  [/carrot|parsnip/, '🥕', 'fridge', 'produce'],
  [/jalapeno|chili|pepper flakes/, '🌶️', 'fridge', 'produce'],
  [/bell pepper|green_bell/, '🫑', 'fridge', 'produce'],
  [/mushroom/, '🍄', 'fridge', 'produce'],
  [/zucchini|cucumber/, '🥒', 'fridge', 'produce'],
  [/tomato/, '🍅', 'fridge', 'produce'],
  [/scallion|green onion/, '🧅', 'fridge', 'produce'],
  [/onion/, '🧅', 'shelf', 'produce'],
  [/garlic/, '🧄', 'shelf', 'produce'],
  [/ginger/, '🫚', 'fridge', 'produce'],
  [/potato/, '🥔', 'shelf', 'produce'],
  [/lemon|lime/, '🍋', 'fridge', 'produce'],
  [/orange/, '🍊', 'fridge', 'produce'],
  [/pineapple/, '🍍', 'fridge', 'produce'],
  [/blueberr|blackberr|berries/, '🫐', 'fridge', 'produce'],
  [/strawberr/, '🍓', 'fridge', 'produce'],
  [/apple/, '🍎', 'fridge', 'produce'],
  [/banana/, '🍌', 'shelf', 'produce'],
  [/peach/, '🍑', 'fridge', 'produce'],
  [/raisin/, '🍇', 'shelf', 'pantry'],
  [/olive_oil|canola|vegetable_oil|sesame_oil|\boil\b/, '🫒', 'shelf', 'pantry'],
  [/olive/, '🫒', 'shelf', 'pantry'],
  [/corn\b|corn kernels/, '🌽', 'fridge', 'produce'],
  [/peas/, '🫛', 'shelf', 'pantry'],
  [/\bcooked\b|boiled/, '🍚', 'fridge', 'grains'],
  [/rice/, '🍚', 'shelf', 'grains'],
  [/pasta|spaghetti|macaroni|elbow/, '🍝', 'shelf', 'grains'],
  [/oats|granola|bulgur/, '🥣', 'shelf', 'grains'],
  [/tortilla/, '🫓', 'shelf', 'grains'],
  [/bread|muffin/, '🍞', 'shelf', 'grains'],
  [/flour|cornstarch|baking/, '🌾', 'shelf', 'pantry'],
  [/honey|sugar/, '🍯', 'shelf', 'pantry'],
  [/almond|walnut|pecan|peanut|nut/, '🥜', 'shelf', 'pantry'],
  [/seed/, '🌻', 'shelf', 'pantry'],
  [/salt|pepper|cinnamon|cumin|paprika|oregano|rosemary|powder|vanilla/, '🧂', 'spice', 'spices'],
];

export const ZONES = [['fridge', 'Fridge'], ['shelf', 'Pantry shelf'], ['spice', 'Spice rack']];
export const SECTIONS = [['produce', 'Produce'], ['meat', 'Meat & fish'], ['dairy', 'Dairy & eggs'],
  ['grains', 'Bread & grains'], ['pantry', 'Pantry & cans'], ['frozen', 'Frozen'], ['spices', 'Spices & sauces']];

// Bilingual catalog names: show the English half, before any qualifying comma.
export function foodName(ing, id) {
  const name = String((ing && ing.name) || id || '');
  const english = name.includes(' / ') ? name.split(' / ').pop() : name;
  return english.split(/[;,]/)[0].trim();
}

// Name plus its first qualifier ("Carrot, grated"), to tell apart foods that share a short name.
export function foodDetail(ing, id) {
  const name = String((ing && ing.name) || id || '');
  const english = (name.includes(' / ') ? name.split(' / ').pop() : name).split(';')[0];
  const [head, detail] = english.split(',').map(x => x.trim());
  return detail && detail.length <= 22 ? `${head}, ${detail}` : head;
}

// Gives each food a display label that is unique within the list.
export function uniqueLabels(foods) {
  const counts = {};
  for (const f of foods) counts[f.name] = (counts[f.name] || 0) + 1;
  return foods.map(f => ({ ...f, label: counts[f.name] > 1 ? f.detail : f.name }));
}

export function foodInfo(id, ing) {
  const name = foodName(ing, id);
  let [emoji, zone, section] = FOOD_IDS[id] || [];
  if (!emoji) {
    const text = `${id} ${String((ing && ing.name) || '')}`.toLowerCase();
    let frozen = false;
    for (const [re, e, z, s] of FOOD_RULES) {
      if (!re.test(text)) continue;
      if (e === null) { frozen = true; continue; }
      [emoji, zone, section] = [e, frozen ? 'fridge' : z, frozen ? 'frozen' : s];
      break;
    }
  }
  emoji ||= '🥫'; zone ||= 'shelf'; section ||= 'pantry';
  if (isSpice(ing)) zone = 'spice';
  return { id, name, detail: foodDetail(ing, id), emoji, zone, section, unit: ing && ing.unit, spice: isSpice(ing) };
}

// ---------- amounts ----------
const FRACTIONS = [[0.25, '¼'], [1 / 3, '⅓'], [0.5, '½'], [2 / 3, '⅔'], [0.75, '¾']];
const round = (n, d) => Math.round(n * 10 ** d) / 10 ** d;

function friendly(n) {
  const whole = Math.floor(n + 1e-9);
  const rest = n - whole;
  if (rest < 0.04) return String(whole);
  const hit = FRACTIONS.find(([v]) => Math.abs(rest - v) < 0.04);
  if (hit) return whole ? `${whole}${hit[1]}` : hit[1];
  return String(round(n, n < 10 ? 2 : 1));
}

// One serving's share of a recipe ingredient: quantity is for the recipe's source_servings.
export const ingredientAmount = (row, servings, recipe) => row.quantity * servings / (recipe.source_servings || 1);

export function formatAmount(amount, unit) {
  const n = +amount;
  if (!Number.isFinite(n)) return '–';
  if (unit === 'lb' && n < 1) return `${round(n * 16, 1)} oz`;
  if (unit === 'g' || unit === 'ml') return `${n >= 100 ? Math.round(n) : round(n, 1)} ${unit}`;
  if (unit === 'count') return friendly(n);
  if (['cup', 'tsp', 'tbsp'].includes(unit)) return `${friendly(n)} ${unit}`;
  return `${round(n, 2)} ${unit}`;
}

// Stepper increments that feel natural per unit.
export function stepFor(unit, current = 0) {
  if (unit === 'g' || unit === 'ml') return current >= 500 ? 100 : 50;
  if (unit === 'cup' || unit === 'lb') return 0.25;
  if (unit === 'count' || unit === 'oz' || unit === 'tbsp' || unit === 'tsp') return 1;
  return 1;
}

// ---------- kitchen ----------
// Basket fill for the remaining meals this week: 'full' (3 emoji), 'low' (1 emoji) or 'buy' (dashed, empty).
export function basketLevel(have, toBuy, spice = false) {
  if (spice) return have > 0 ? 'full' : 'buy';
  if (!(have > 0)) return 'buy';
  return toBuy > 1e-6 ? 'low' : 'full';
}

// Replace a reviewed total; never silently overwrite a concurrent stock change.
export function replacePantryQuantity(items, id, quantity, unit, expected) {
  if (typeof quantity !== 'number' || !Number.isFinite(quantity) || quantity < 0) {
    throw new Error('Enter a valid quantity of zero or more.');
  }
  const current = items.find(i => i.ingredient_id === id);
  if (current && current.unit !== unit) throw new Error('The ingredient unit changed. Reopen it and try again.');
  if (Math.abs((current?.quantity || 0) - expected) > 1e-6) {
    throw new Error('This quantity changed while you were editing. Reopen the ingredient to review the latest amount.');
  }
  const out = items.filter(i => i.ingredient_id !== id).map(i => ({...i}));
  if (quantity > 0) {
    const item = {ingredient_id: id, quantity, unit};
    const index = items.findIndex(i => i.ingredient_id === id);
    out.splice(index < 0 ? out.length : index, 0, item);
  }
  return out;
}

// Adds amounts to pantry items (merging by ingredient id). Amounts <= 0 are ignored.
export function mergePantry(items, adds) {
  const out = items.map(i => ({ ...i }));
  for (const add of adds) {
    if (!(add.quantity > 0)) continue;
    const hit = out.find(i => i.ingredient_id === add.ingredient_id);
    if (hit) hit.quantity = round(hit.quantity + add.quantity, 4);
    else out.push({ ingredient_id: add.ingredient_id, quantity: round(add.quantity, 4), unit: add.unit });
  }
  return out;
}

// Takes amounts back off (for Undo after "Put on shelf"); items that reach 0 are removed.
export function subtractPantry(items, takes) {
  const out = items.map(i => ({ ...i }));
  for (const take of takes) {
    const hit = out.find(i => i.ingredient_id === take.ingredient_id);
    if (hit) hit.quantity = round(Math.max(0, hit.quantity - take.quantity), 4);
  }
  return out.filter(i => i.quantity > 0);
}

// ---------- other food (not in the verified catalog) ----------
export const OTHER_UNITS = ['count', 'g', 'oz', 'cup', 'ml', 'pack', 'bottle', 'box'];

export function otherAmount(quantity, unit) {
  const n = friendly(quantity);
  if (unit === 'count') return n;
  if (['pack', 'bottle', 'box', 'cup'].includes(unit)) return `${n} ${quantity <= 1 ? unit : unit === 'box' ? 'boxes' : unit + 's'}`;
  return `${n} ${unit}`;
}

// Same name (case-insensitive) and unit add up, like the server does; amounts <= 0 are ignored.
export function mergeOther(items, adds) {
  const out = items.map(i => ({ ...i }));
  for (const add of adds) {
    if (!(add.quantity > 0)) continue;
    const name = String(add.name).trim();
    const hit = out.find(i => i.name.trim().toLowerCase() === name.toLowerCase() && i.unit === add.unit);
    if (hit) hit.quantity = round(hit.quantity + add.quantity, 4);
    else out.push({ name, quantity: round(add.quantity, 4), unit: add.unit });
  }
  return out;
}

// Nutrition per 1 unit of other food. Weight and volume units convert directly (ml counted as g);
// count, bottle, pack, box and cup need "how many g or ml is one" from the user or a label.
export const FIXED_GRAMS = { g: 1, ml: 1, oz: 28.3495 };
const NUTRITION_KEYS = ['kcal', 'protein_g', 'carbs_g', 'fat_g'];

export function perUnit(per100, gramsPerUnit) {
  if (!(gramsPerUnit > 0)) return null;
  return Object.fromEntries(NUTRITION_KEYS.map(k => [k, round((Number(per100[k]) || 0) * gramsPerUnit / 100, 2)]));
}

// A label's per-serving numbers -> per 100 g (or ml); null without a serving size.
export function per100FromLabel(label) {
  if (!(label.serving_size > 0)) return null;
  return Object.fromEntries(NUTRITION_KEYS.map(k => [k, round((Number(label[k]) || 0) * 100 / label.serving_size, 2)]));
}

// Short text for a Kitchen tile: per piece for count-like units, per 100 g/ml or per oz otherwise.
export function otherKcalText(item) {
  const n = item.nutrition_per_unit;
  if (!n) return 'kcal unknown';
  if (item.unit === 'g' || item.unit === 'ml') return `${Math.round(n.kcal * 100)} kcal / 100 ${item.unit}`;
  if (item.unit === 'oz') return `${Math.round(n.kcal)} kcal / oz`;
  return `${Math.round(n.kcal)} kcal each`;
}

// ---------- recipe steps ----------
const NOTE_PREFIX = /^(amounts listed|use this ingredient list|for this explicitly)/i;
const VERBS = /\b(add|bake|beat|blend|boil|bring|broil|brown|chop|coat|combine|cook|cool|cover|crack|cut|dice|divide|drain|drizzle|fill|flip|fold|fry|garnish|grate|grill|heat|layer|let|marinate|mash|measure|melt|microwave|mince|mix|place|pour|preheat|prepare|reduce|refrigerate|remove|rinse|roast|roll|saute|sauté|scramble|season|serve|set|simmer|slice|soak|spoon|spread|sprinkle|steam|stir|stuff|top|toss|transfer|turn|wash|whisk|wrap|assemble|arrange|warm|peel|split|squeeze|shred|spray|pat|put|keep|thaw|toast|enjoy|eat|use|portion|weigh|pack|line)\b/i;

// A leading step that is only a note renders as small print above the numbered steps.
export function splitSteps(instructions) {
  const steps = (Array.isArray(instructions) ? instructions : [instructions]).map(s => String(s || '').trim()).filter(Boolean);
  if (steps.length > 1 && (NOTE_PREFIX.test(steps[0]) || !VERBS.test(steps[0]))) return { note: steps[0], steps: steps.slice(1) };
  return { note: '', steps };
}

const NUMBER_WORDS = 'one|two|three|four|five|six|seven|eight|nine|ten|twelve|fifteen|twenty|thirty|forty|forty-five|sixty|a few|several';
const DURATION = new RegExp(`\\b((?:\\d+(?:\\.\\d+)?|${NUMBER_WORDS})(?:\\s*(?:–|-|to)\\s*(?:\\d+(?:\\.\\d+)?|${NUMBER_WORDS}))?)\\s*(min(?:ute)?s?|hours?|hrs?|seconds?|secs?)\\b`, 'gi');

const escapeRe = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const GENERIC = new Set(['raw', 'fresh', 'dry', 'dried', 'ground', 'large', 'medium', 'small', 'whole', 'low-fat', 'lowfat', 'reduced', 'cooked', 'canned']);

// Words to look for in step text for one ingredient: its short name and its last word, singular or plural.
export function ingredientKeywords(ing, id) {
  const name = foodName(ing, id).toLowerCase().replace(/\(.*?\)/g, '').split(/\s+(?:in|with|for)\s+/)[0].trim();
  const words = name.split(/\s+/).filter(w => w && !GENERIC.has(w));
  const keys = new Set();
  if (words.length > 1) keys.add(words.slice(-2).join(' '));
  if (words.length) keys.add(words[words.length - 1]);
  return [...keys].filter(k => k.length > 2);
}

// Splits step text into parts: {text} | {ingredient, label, emoji} | {duration}. Each ingredient is chipped once.
export function stepParts(text, ingredients) {
  const matches = [];
  for (const item of ingredients) {
    for (const key of item.keywords) {
      const re = new RegExp(`\\b${escapeRe(key)}(?:e?s)?\\b`, 'i');
      const m = re.exec(text);
      if (m) { matches.push({ start: m.index, end: m.index + m[0].length, ingredient: item.id, emoji: item.emoji, label: m[0] }); break; }
    }
  }
  for (const m of text.matchAll(DURATION)) matches.push({ start: m.index, end: m.index + m[0].length, duration: m[0] });
  matches.sort((a, b) => a.start - b.start || (b.end - b.start) - (a.end - a.start));
  const parts = [];
  let at = 0;
  for (const m of matches) {
    if (m.start < at) continue;
    if (m.start > at) parts.push({ text: text.slice(at, m.start) });
    parts.push(m.duration ? { duration: m.duration } : { ingredient: m.ingredient, emoji: m.emoji, label: m.label });
    at = m.end;
  }
  if (at < text.length) parts.push({ text: text.slice(at) });
  return parts;
}

const STEP_EMOJI = [[/preheat|bake|roast|oven/i, '♨️'], [/boil|simmer|steam/i, '🍲'], [/fry|brown|saut|sauté|skillet|pan|cook|heat|grill/i, '🍳'],
  [/stir|mix|whisk|combine|blend|toss|beat/i, '🥣'], [/chop|slice|dice|cut|mince|grate|peel/i, '🔪'],
  [/microwave/i, '📡'], [/refrigerate|chill|cool/i, '❄️'], [/serve|top|garnish|enjoy|plate/i, '🍽️']];

export function stepEmoji(text, parts) {
  const first = parts.find(p => p.ingredient);
  if (first) return first.emoji;
  const hit = STEP_EMOJI.find(([re]) => re.test(text));
  return hit ? hit[1] : '🍴';
}
