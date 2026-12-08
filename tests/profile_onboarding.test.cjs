// Pure helpers behind onboarding and the profile page (static/mobile/profile.js).
const test = require('node:test');
const assert = require('node:assert/strict');
const load = () => import('../static/mobile/profile.js');

test('feet and inches parse in common forms and reject nonsense', async () => {
  const { parseFtIn } = await load();
  for (const text of ['5 ft 9 in', "5'9", '5\' 9"', '5ft9', '5 9', '69 in']) assert.equal(parseFtIn(text), 175.3, text);
  assert.equal(parseFtIn('6 ft'), 182.9);
  for (const text of ['', 'tall', '5 ft 13 in', '12 ft']) assert.equal(parseFtIn(text), null, text);
});

test('units round-trip without drift', async () => {
  const { heightDisplay, weightDisplay, parseHeight, parseWeight } = await load();
  for (const cm of [150, 162.6, 175.3, 190.5]) {
    assert.equal(parseHeight(heightDisplay(cm, 'us'), 'us'), parseHeight(heightDisplay(parseHeight(heightDisplay(cm, 'us'), 'us'), 'us'), 'us'));
    assert.equal(parseHeight(heightDisplay(cm, 'metric'), 'metric'), Math.round(cm));
  }
  for (const kg of [50, 72.1, 90.7]) {
    const once = parseWeight(weightDisplay(kg, 'us'), 'us');
    assert.equal(parseWeight(weightDisplay(once, 'us'), 'us'), once);
    assert.equal(parseWeight(weightDisplay(kg, 'metric'), 'metric'), kg);
  }
  assert.equal(weightDisplay(72.1, 'us'), '159');
  assert.equal(heightDisplay(175, 'us'), '5 ft 9 in');
});

test('about-you validation requires height and weight; age is optional', async () => {
  const { aboutErrors } = await load();
  assert.equal(aboutErrors({ height_cm: 175, weight_kg: 72, age: null }).length, 0);
  assert.equal(aboutErrors({ height_cm: null, weight_kg: 72, age: null }).length, 1);
  assert.equal(aboutErrors({ height_cm: 175, weight_kg: 20, age: 12 }).length, 2);
});

test('explanation lines come only from the server explanation', async () => {
  const { explanationLines, goalSummary } = await load();
  const ex = { bmr: 1704, estimated_inputs: [], goal: 'lose_fat', pace: 'standard', deficit_applied: true, no_deficit_reasons: [],
    training_day: { factor: 1.6 }, rest_day: { factor: 1.3 }, protein_g_per_kg: 2.0 };
  const lines = explanationLines(ex);
  assert.equal(lines[0].main, 'Basal needs ≈ 1,704 kcal');
  assert.equal(lines[1].main, '× 1.6 on training days, × 1.3 on rest days');
  assert.equal(lines[2].main, '− 15% for steady fat loss');
  assert.equal(lines[3].main, 'Protein 2 g per kg body weight');
  const flagged = explanationLines({ ...ex, deficit_applied: false, no_deficit_reasons: ['health_flags'], estimated_inputs: ['age'] });
  assert.equal(flagged[2].main, 'No calorie cut');
  assert.match(flagged[0].note, /average was used for age/);
  assert.equal(goalSummary({ goal: 'lose_fat', pace: 'standard', training_days: [1, 3, 5, 6] }), 'Steady fat loss · 4 training days');
});

test('saving onboarding keeps unrelated saved fields and merges exclusions', async () => {
  const { mergeOnboarding } = await load();
  const saved = { budget: 80, pantry: [{ ingredient_id: 'egg', quantity: 3, unit: 'count' }], excluded_ingredients: ['salt'],
    training_targets: { kcal_min: 1, kcal_max: 2, protein_min: 3 }, max_minutes: 30 };
  const draft = { height_cm: 175, weight_kg: 72, goal: 'lose_fat', excluded_ingredients: ['mushrooms_sliced'], customAllergies: [{ text: 'x' }] };
  const auto = mergeOnboarding(saved, draft, { mode: 'auto', now: 'T' });
  assert.equal(auto.budget, 80);
  assert.deepEqual(auto.pantry, saved.pantry);
  assert.deepEqual(auto.excluded_ingredients, ['salt', 'mushrooms_sliced']);
  assert.equal(auto.targets_mode, 'auto');
  assert.equal(auto.onboarded_at, 'T');
  assert.equal(auto.customAllergies, undefined);
  const targets = { training_targets: { kcal_min: 2000, kcal_max: 2300, protein_min: 140 }, rest_targets: { kcal_min: 1700, kcal_max: 2000, protein_min: 140 } };
  const manual = mergeOnboarding(saved, draft, { mode: 'manual', targets, now: 'T' });
  assert.deepEqual(manual.training_targets, targets.training_targets);
  assert.equal(manual.kcal_min, 1700);
});

test('typed allergies that name an allergen map straight to it', async () => {
  const { allergenFromText } = await load();
  assert.equal(allergenFromText('Peanuts'), 'peanut');
  assert.equal(allergenFromText('shrimp'), 'shellfish');
  assert.equal(allergenFromText('gluten'), 'wheat');
  assert.equal(allergenFromText('kiwi'), null);
});

test('profile page numbers match design 08', async () => {
  const { dayNumber, proteinPct, kcalBar, trainingExtra, cookTag, perDay, goalPill, suggestionDiffers, targetErrors } = await load();
  const training = { kcal_min: 2170, kcal_max: 2470, protein_min: 145 }, rest = { kcal_min: 1730, kcal_max: 2030, protein_min: 145 };
  assert.equal(proteinPct(training), 25);
  assert.equal(proteinPct(rest), 31);
  assert.equal(trainingExtra(training, rest), 440);
  assert.deepEqual(kcalBar(training), { left: 72.3, width: 10 });
  assert.deepEqual(kcalBar({ kcal_min: 2800, kcal_max: 3300 }), { left: 93.3, width: 6.7 });
  assert.equal(perDay(90), 12.86);
  assert.deepEqual([15, 30, 45, null].map(cookTag), ['Very quick', 'Quick meals', '', 'No limit']);
  assert.equal(goalPill({ goal: 'lose_fat', pace: 'standard' }), '🔥 Lose fat · standard');
  assert.equal(goalPill({ goal: 'maintain' }), '⚡ Stay energized');
  assert.equal(dayNumber(null), null);
  assert.equal(dayNumber('2026-11-26T15:00:00', new Date('2026-12-07T09:00:00')), 12);
  assert.equal(dayNumber('2026-12-07T08:00:00', new Date('2026-12-07T20:00:00')), 1);
  const saved = { targets_mode: 'manual', training_targets: training, rest_targets: rest };
  assert.equal(suggestionDiffers(saved, { training_targets: training, rest_targets: rest }), false);
  assert.equal(suggestionDiffers(saved, { training_targets: { ...training, kcal_min: 2200 }, rest_targets: rest }), true);
  assert.equal(suggestionDiffers({ ...saved, targets_mode: 'auto' }, { training_targets: {}, rest_targets: {} }), false);
  assert.equal(targetErrors({ training_targets: training, rest_targets: rest }).length, 0);
  assert.equal(targetErrors({ training_targets: { ...training, kcal_min: 2600 }, rest_targets: rest }).length, 1);
});
