// Pure helpers behind the mobile Kitchen, scan card and recipe card (static/mobile/food.js).
const test = require('node:test');
const assert = require('node:assert/strict');
const load = () => import('../static/mobile/food.js');

test('editing pantry replaces a total, retains other items, and rejects stale or invalid totals', async () => {
  const { replacePantryQuantity } = await load();
  const items = [{ingredient_id:'rice', quantity:100, unit:'g'}, {ingredient_id:'egg', quantity:2, unit:'count'}];
  assert.equal(replacePantryQuantity(items, 'rice', 25.5, 'g', 100)[0].quantity, 25.5);
  assert.deepEqual(replacePantryQuantity(items, 'rice', 0, 'g', 100), [items[1]]);
  assert.equal(items[0].quantity, 100);
  assert.throws(() => replacePantryQuantity(items, 'rice', 50, 'g', 80), /changed/);
  assert.throws(() => replacePantryQuantity(items, 'rice', 50, 'cup', 100), /unit/);
  for (const invalid of [-1, NaN, Infinity, '']) {
    assert.throws(() => replacePantryQuantity(items, 'rice', invalid, 'g', 100), /quantity/);
  }
  assert.deepEqual(replacePantryQuantity([], 'rice', 10, 'g', 0), [{ingredient_id:'rice',quantity:10,unit:'g'}]);
});

test('legacy saved Chinese recipe titles use the reviewed English catalog display', async () => {
  const { displayRecipeTitle } = await load();
  const recipes = [{title: 'Pasta with meat sauce', source_text: {title: '意式肉酱面的做法'}}];
  assert.equal(displayRecipeTitle('意式肉酱面的做法', recipes), 'Pasta with meat sauce');
  assert.equal(displayRecipeTitle('番茄炒蛋饭 / Tomato egg rice', recipes), 'Tomato egg rice');
  assert.equal(displayRecipeTitle('Oatmeal', recipes), 'Oatmeal');
});

test('ingredient amounts divide by source servings and small pounds show as ounces', async () => {
  const { ingredientAmount, formatAmount } = await load();
  const amount = ingredientAmount({ quantity: 0.75, unit: 'lb' }, 2.5, { source_servings: 7 });
  assert.equal(formatAmount(amount, 'lb'), '4.3 oz');
  assert.equal(formatAmount(1.5, 'lb'), '1.5 lb');
  assert.equal(formatAmount(0.5, 'cup'), '½ cup');
  assert.equal(formatAmount(1.25, 'count'), '1¼');
  assert.equal(formatAmount(312.4, 'g'), '312 g');
});

test('emoji, zone and section: spices by unit, keyword fallback, default can on the shelf', async () => {
  const { foodInfo } = await load();
  assert.deepEqual([foodInfo('salt', { name: 'Salt', unit: 'tsp' }).zone, foodInfo('salt', { name: 'Salt', unit: 'tsp' }).spice], ['spice', true]);
  const egg = foodInfo('egg', { name: 'Egg', unit: 'count' });
  assert.deepEqual([egg.emoji, egg.zone, egg.section], ['🥚', 'fridge', 'dairy']);
  assert.equal(foodInfo('rolled_oats', { name: 'Rolled oats, uncooked', unit: 'cup' }).zone, 'shelf');
  assert.equal(foodInfo('beef_85_raw_g', { name: '牛肉末 / Ground beef, 85% lean, raw', unit: 'g' }).name, 'Ground beef');
  const unknown = foodInfo('mystery', { name: 'Mystery powder thing', unit: 'g' });
  assert.equal(unknown.zone, 'spice');
  const plain = foodInfo('zzz', { name: 'Unknown', unit: 'g' });
  assert.deepEqual([plain.emoji, plain.zone], ['🥫', 'shelf']);
  assert.equal(foodInfo('blueberries_frozen', { name: 'Blueberries, frozen', unit: 'cup' }).section, 'frozen');
});

test('basket level: enough, running low, buy; spices are have or not', async () => {
  const { basketLevel } = await load();
  assert.equal(basketLevel(400, 0), 'full');
  assert.equal(basketLevel(100, 50), 'low');
  assert.equal(basketLevel(0, 50), 'buy');
  assert.equal(basketLevel(1, 3, true), 'full');
  assert.equal(basketLevel(0, 0, true), 'buy');
});

test('merging and subtracting pantry amounts', async () => {
  const { mergePantry, subtractPantry } = await load();
  const items = [{ ingredient_id: 'rice', quantity: 100, unit: 'g' }];
  const merged = mergePantry(items, [{ ingredient_id: 'rice', quantity: 50, unit: 'g' }, { ingredient_id: 'egg', quantity: 6, unit: 'count' },
    { ingredient_id: 'milk', quantity: 0, unit: 'cup' }]);
  assert.deepEqual(merged, [{ ingredient_id: 'rice', quantity: 150, unit: 'g' }, { ingredient_id: 'egg', quantity: 6, unit: 'count' }]);
  assert.deepEqual(items[0].quantity, 100);
  assert.deepEqual(subtractPantry(merged, [{ ingredient_id: 'egg', quantity: 6 }]), [{ ingredient_id: 'rice', quantity: 150, unit: 'g' }]);
});

test('a leading note step is split off; real first steps are kept', async () => {
  const { splitSteps } = await load();
  assert.deepEqual(splitSteps(['Amounts listed are for two.', 'Boil the pasta.']), { note: 'Amounts listed are for two.', steps: ['Boil the pasta.'] });
  assert.deepEqual(splitSteps(['Makes 4 portions.', 'Stir it.']).note, 'Makes 4 portions.');
  assert.deepEqual(splitSteps(['Brown beef with onion.', 'Serve.']).note, '');
  assert.deepEqual(splitSteps(['Only one note-like line']).steps.length, 1);
});

test('step text: ingredient chips once each, durations as timers', async () => {
  const { stepParts, ingredientKeywords } = await load();
  const beef = { id: 'ground_beef', emoji: '🥩', keywords: ingredientKeywords({ name: 'Lean ground beef (15% fat)' }, 'ground_beef') };
  const onion = { id: 'onion_medium', emoji: '🧅', keywords: ingredientKeywords({ name: 'Medium onion' }, 'onion_medium') };
  const parts = stepParts('Brown beef with chopped onions, then simmer 10–15 minutes. Add more beef.', [beef, onion]);
  assert.deepEqual(parts.filter(p => p.ingredient).map(p => p.label), ['beef', 'onions']);
  assert.deepEqual(parts.filter(p => p.duration).map(p => p.duration), ['10–15 minutes']);
  assert.equal(parts.map(p => p.text || p.label || p.duration).join(''), 'Brown beef with chopped onions, then simmer 10–15 minutes. Add more beef.');
  for (const text of ['cook for five minutes', 'bake 10 min', 'rest 15-20 minutes']) {
    assert.equal(stepParts(text, []).filter(p => p.duration).length, 1, text);
  }
});

test('other food amounts read naturally and merge by name and unit', async () => {
  const { otherAmount, mergeOther } = await import('../static/mobile/food.js');
  assert.equal(otherAmount(2, 'bottle'), '2 bottles');
  assert.equal(otherAmount(1, 'box'), '1 box');
  assert.equal(otherAmount(3, 'box'), '3 boxes');
  assert.equal(otherAmount(0.5, 'cup'), '½ cup');
  assert.equal(otherAmount(3, 'count'), '3');
  assert.equal(otherAmount(250, 'ml'), '250 ml');
  const merged = mergeOther([{ id: 'a', name: 'Beer', quantity: 2, unit: 'bottle' }],
    [{ name: ' beer', quantity: 1, unit: 'bottle' }, { name: 'Beer', quantity: 1, unit: 'pack' }, { name: 'Kimchi', quantity: 0, unit: 'box' }]);
  assert.deepEqual(merged, [{ id: 'a', name: 'Beer', quantity: 3, unit: 'bottle' }, { name: 'Beer', quantity: 1, unit: 'pack' }]);
});

test('other food nutrition converts per unit from 100 g, labels and fixed units', async () => {
  const { perUnit, per100FromLabel, otherKcalText, FIXED_GRAMS } = await import('../static/mobile/food.js');
  const beer = { kcal: 29, protein_g: 0.2, carbs_g: 1.6, fat_g: 0 };
  assert.deepEqual(perUnit(beer, 355), { kcal: 102.95, protein_g: 0.71, carbs_g: 5.68, fat_g: 0 });
  assert.deepEqual(perUnit(beer, FIXED_GRAMS.g), { kcal: 0.29, protein_g: 0, carbs_g: 0.02, fat_g: 0 });
  assert.equal(perUnit(beer, 0), null);
  assert.deepEqual(per100FromLabel({ serving_size: 240, kcal: 120, protein_g: 3, carbs_g: 16, fat_g: 5 }), { kcal: 50, protein_g: 1.25, carbs_g: 6.67, fat_g: 2.08 });
  assert.equal(per100FromLabel({ serving_size: null, kcal: 120 }), null);
  assert.equal(otherKcalText({ unit: 'bottle', nutrition_per_unit: { kcal: 102.95 } }), '103 kcal each');
  assert.equal(otherKcalText({ unit: 'ml', nutrition_per_unit: { kcal: 0.29 } }), '29 kcal / 100 ml');
  assert.equal(otherKcalText({ unit: 'oz', nutrition_per_unit: { kcal: 28.3 } }), '28 kcal / oz');
  assert.equal(otherKcalText({ unit: 'box', nutrition_per_unit: null }), 'kcal unknown');
});
