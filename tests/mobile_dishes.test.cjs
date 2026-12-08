// Pure helpers behind My dishes (static/mobile/dishes.js, stage 5a).
const test = require('node:test');
const assert = require('node:assert/strict');
const load = () => import('../static/mobile/dishes.js');

test('a row with no amount is sent as one phrase; fixes ride along', async () => {
  const { lineInput } = await load();
  assert.deepEqual(lineInput({ name: ' a splash of soy sauce ', quantity: null, unit: 'count', fix: {} }), { name: 'a splash of soy sauce' });
  assert.deepEqual(lineInput({ name: 'Eggs', quantity: 4, unit: 'count', fix: { ingredient_id: 'egg' } }),
    { name: 'Eggs', quantity: 4, unit: 'count', ingredient_id: 'egg' });
  assert.deepEqual(lineInput({ name: 'Miso', quantity: 1, unit: 'tbsp', fix: { no_match: true, grams: 18 } }),
    { name: 'Miso', quantity: 1, unit: 'tbsp', no_match: true, grams: 18 });
});

test('a saved dish returns to the form with its match, weight and typed numbers', async () => {
  const { dishToForm, lineInput } = await load();
  const form = dishToForm({ id: 'a1', name: 'Fried rice', servings: 2, meal_types: ['lunch'], minutes: null, steps: '', prioritized: true,
    lines: [
      { name: 'eggs', quantity: 4, unit: 'count', ingredient_id: 'egg', source: 'catalog', grams_basis: 'Catalog: 1 count = 50 g', grams: 200 },
      { name: 'miso', quantity: 1, unit: 'tbsp', ingredient_id: null, source: 'usda', grams_basis: 'You entered the weight', grams: 18 },
      { name: 'chili oil', quantity: null, unit: null, ingredient_id: null, source: 'manual', nutrition: { kcal: 40, protein_g: 0, carbs_g: 0, fat_g: 4.5 } }] });
  assert.deepEqual(form.lines.map(lineInput), [
    { name: 'eggs', quantity: 4, unit: 'count', ingredient_id: 'egg' },
    { name: 'miso', quantity: 1, unit: 'tbsp', no_match: true, grams: 18 },
    { name: 'chili oil', no_match: true, manual: { kcal: 40, protein_g: 0, carbs_g: 0, fat_g: 4.5 } }]);
});

test('form errors, kcal labels and protein share', async () => {
  const { emptyDish, formErrors, kcalText, proteinShare } = await load();
  assert.deepEqual(formErrors(emptyDish()), ['Give your dish a name.', 'Add at least one ingredient.']);
  assert.equal(kcalText({ source: 'estimate', nutrition: { kcal: 9.6 } }), '≈ 10 kcal');
  assert.equal(kcalText({ source: 'usda', nutrition: { kcal: 66.4 } }), '66 kcal');
  assert.equal(kcalText({ source: 'none', nutrition: null }), '—');
  const dish = { nutrition_per_serving: { protein_g: 30 } };
  assert.equal(proteinShare(dish, { protein_min: 80, training_targets: { protein_min: 120 } }), 25);
  assert.equal(proteinShare(dish, { protein_min: 20 }), 100);
});

test('a background draft returns to the form, and a weight-only change reuses the estimate', async () => {
  const { draftToForm, lineInput, draftCards } = await load();
  const prior = { kcal_low: 250, kcal_high: 320, protein_g: 12, carbs_g: 3, fat_g: 24, typical_grams: 120 };
  const form = draftToForm({ id: 'dr1', edit_of: null, name: 'Rice', servings: 1, meal_types: ['dinner'], prioritized: true,
    lines: [{ name: 'crispy sausage', quantity: 4, unit: 'count', no_match: true, grams: 160, prior_estimate: prior }] });
  assert.equal(form.draftId, 'dr1');
  assert.deepEqual(lineInput(form.lines[0]), { name: 'crispy sausage', quantity: 4, unit: 'count', no_match: true, grams: 160, prior_estimate: prior });
  const html = draftCards([{ id: 'a', name: 'Rice', status: 'estimating' }, { id: 'b', name: 'Soup', status: 'ready' }]);
  assert.match(html, /#\/dish\/d-a/);
  assert.match(html, /working out the numbers/);
  assert.match(html, /Numbers ready/);
});
