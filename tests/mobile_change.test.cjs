// Pure helpers behind the change-meal sheet (static/mobile/change.js, stage 5d).
const test = require('node:test');
const assert = require('node:assert/strict');
const load = () => import('../static/mobile/change.js');

const res = (extra = {}) => ({
  day_target: { kcal_min: 2170, kcal_max: 2470, protein_min: 145 },
  eaten: { kcal: 900, protein_g: 70 }, other_meals: { kcal: 0, protein_g: 0 },
  current: { kcal: 1000, protein_g: 60 },
  groups: { mine: [], other: [], off: [] }, ...extra,
});

test('default pick and open groups follow the spec', async () => {
  const { defaultPick, initialOpen } = await load();
  const a = { recipe_id: 'a' }, b = { recipe_id: 'b' }, c = { recipe_id: 'c' };
  assert.equal(defaultPick({ mine: [a], other: [b], off: [c] }), 'a');
  assert.equal(defaultPick({ mine: [], other: [b], off: [c] }), 'b');
  assert.equal(defaultPick({ mine: [], other: [], off: [c] }), null);
  assert.deepEqual(initialOpen({ mine: [a], other: [], off: [c] }), { mine: true, other: true, off: false });
  assert.deepEqual(initialOpen({ mine: [], other: [], off: [c] }), { mine: true, other: true, off: true });
});

test('tags: recommended, fits, over, under, protein short, meal share, dislikes', async () => {
  const { optionTags } = await load();
  assert.deepEqual(optionTags({ recommended: true, status: 'fits' }), [['ok', '✓ Recommended']]);
  assert.deepEqual(optionTags({ status: 'fits' }), [['ok', '✓ Fits']]);
  assert.deepEqual(optionTags({ status: 'over', over_kcal: 60 }), [['over', '▲ Over by 60 kcal']]);
  assert.deepEqual(optionTags({ status: 'under', under_kcal: 496, protein_short: 35 }),
    [['under', '▼ Under by 496 kcal'], ['under', 'Protein short 35 g']]);
  assert.deepEqual(optionTags({ status: 'under', meal_share: 'low' }, 'dinner'), [['under', '▼ Small for dinner']]);
  assert.deepEqual(optionTags({ status: 'fits', disliked: ['basil'] }), [['grey', 'You dislike basil']]);
});

test('chips: shelf coverage, buy cost, minutes', async () => {
  const { optionChips } = await load();
  assert.deepEqual(optionChips({ pantry_coverage: { have: 3, total: 3 }, minutes: 25 }), ['🧺 All on shelf', '⏱ 25 min']);
  assert.deepEqual(optionChips({ pantry_coverage: { have: 1, total: 3 }, estimated_purchase_cost: 3.8 }), ['🛒 Buy 2 · $3.80']);
  assert.deepEqual(optionChips({ pantry_coverage: { have: 4, total: 5 }, estimated_purchase_cost: 0 }), ['🧺 4/5 on shelf']);
});

test('footer: in range, over, under, and the current meal when nothing is picked', async () => {
  const { footerState } = await load();
  const fit = footerState(res(), { kcal: 1305, day_kcal: 2205, day_protein_g: 177, status: 'fits' });
  assert.equal(fit.status.kind, 'ok'); assert.equal(fit.button, 'Confirm & save'); assert.equal(fit.short, 0);
  const over = footerState(res(), { kcal: 1630, day_kcal: 2530, day_protein_g: 172, status: 'over', over_kcal: 60 });
  assert.deepEqual(over.status, { kind: 'over', text: '▲ 60 over' });
  assert.equal(over.button, 'Save anyway · 60 kcal over'); assert.ok(over.offTarget && over.bar.over > 0);
  const under = footerState(res(), { kcal: 494, day_kcal: 1394, day_protein_g: 110, status: 'under', under_kcal: 776, protein_short: 35 });
  assert.equal(under.status.kind, 'under'); assert.equal(under.short, 35); assert.equal(under.button, 'Save anyway · 776 kcal under');
  const none = footerState(res(), null);
  assert.equal(none.day, 1900); assert.equal(none.offTarget, false);
  // Bar never exceeds 100% and the target box sits inside it.
  for (const f of [fit, over, under, none]) {
    const b = f.bar;
    assert.ok(b.eaten + b.other + b.meal + b.over <= 100.0001);
    assert.ok(b.target_left + b.target_width <= 100);
  }
});

test('cards escape titles and mark user dishes', async () => {
  const { cardHtml } = await load();
  const html = cardHtml({ recipe_id: 'user:1', title: '<b>Mom</b>', source: 'user', servings: 2.5, kcal: 1025, protein_g: 95, status: 'fits', recommended: true,
    pantry_coverage: { have: 4, total: 5 } }, { picked: true, dim: false, emoji: '🥗', mealName: 'dinner' });
  assert.ok(html.includes('&lt;b&gt;Mom&lt;/b&gt;') && html.includes('⭐ Your dish') && html.includes('× 2.5 · 1,025 kcal'));
  assert.ok(html.includes('aria-pressed="true"') && html.includes('✓ Recommended'));
});

test('emoji tile prefers the protein and legend hides empty parts', async () => {
  const { recipeEmoji, footerHtml } = await load();
  const ingredients = { onion: { name: 'Onion', unit: 'count' }, chicken_breast_g: { name: 'Chicken breast', unit: 'g' }, salt: { name: 'Salt', unit: 'tsp' } };
  const r = { ingredients: [{ ingredient_id: 'salt' }, { ingredient_id: 'onion' }, { ingredient_id: 'chicken_breast_g' }] };
  assert.equal(recipeEmoji(r, ingredients), '🍗');
  assert.equal(recipeEmoji({ emoji: '🍜', ingredients: [] }), '🍜');
  const html = footerHtml(res({ eaten: { kcal: 0, protein_g: 0 }, other_meals: { kcal: 800, protein_g: 50 } }), null, { dayLabel: 'Tuesday', mealName: 'dinner' });
  assert.ok(!html.includes('eaten') && html.includes('other meals') && html.includes('this dinner'));
});
