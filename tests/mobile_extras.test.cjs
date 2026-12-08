// Pure helpers behind off-plan food (static/mobile/extras.js, stage 6).
const test = require('node:test');
const assert = require('node:assert/strict');
const load = () => import('../static/mobile/extras.js');

test('kcal text shows a range only for estimates', async () => {
  const { kcalText } = await load();
  assert.equal(kcalText({ source: 'estimate', kcal_low: 300, kcal_high: 380, nutrition: { kcal: 340 } }), '≈ 300–380 kcal · estimate');
  assert.equal(kcalText({ source: 'database', kcal_low: 250, kcal_high: 250, nutrition: { kcal: 250 } }), '250 kcal · USDA / catalog');
  assert.equal(kcalText({ source: 'label', nutrition: { kcal: 1200 } }), '1,200 kcal · label');
  assert.equal(kcalText({ needs: [] }), '');
});

test('summary adds up off-plan kcal and flags estimates', async () => {
  const { offPlanSummary } = await load();
  assert.deepEqual(offPlanSummary([{ source: 'label', nutrition: { kcal: 200 } }, { source: 'estimate', nutrition: { kcal: 340.4 } }]),
    { kcal: 540, estimated: true, count: 2 });
  assert.deepEqual(offPlanSummary(null), { kcal: 0, estimated: false, count: 0 });
});

test('gauge segment dash patterns stay inside the arc', async () => {
  const { segmentDash } = await load();
  assert.equal(segmentDash(40, 20), '0 40.00 20.00 100');
  assert.equal(segmentDash(90, 30), '0 90.00 10.00 100');
  assert.equal(segmentDash(50, 0), null);
  const dashed = segmentDash(10, 7, true).split(' ').map(Number);
  assert.equal(dashed[0], 0); assert.equal(dashed[1], 10);
  const drawn = dashed.slice(2, -2).reduce((s, v, i) => s + (i % 2 === 0 ? v : 0), 0);
  const total = dashed.slice(2, -2).reduce((s, v) => s + v, 0);
  assert.ok(drawn > 0 && total <= 7.0001);
});

test('save body carries the kitchen take only when ticked', async () => {
  const { saveBody } = await load();
  const d = { name: 'protein bar', amount: 1, unit: 'count', nutrition: { kcal: 200, protein_g: 20, carbs_g: 22, fat_g: 7 },
    kcal_low: 200, kcal_high: 200, source: 'label', source_ref: 'Your kitchen', pantry_other: { id: 'bar1', take_amount: 1 } };
  const on = saveBody(d, { date: '2026-12-08', plan_version: 4, take: true });
  assert.equal(on.take_other_id, 'bar1'); assert.equal(on.take_amount, 1); assert.equal(on.wants_adjust, true);
  const off = saveBody({ ...d, wants_adjust: false }, { date: '2026-12-08', plan_version: 4, take: false });
  assert.equal(off.take_other_id, null); assert.equal(off.wants_adjust, false);
});

test('log card escapes names and disables Log until there are numbers', async () => {
  const { draftHtml } = await load();
  const asking = draftHtml({ name: '<pizza>', amount: null, unit: 'count', nutrition: null, needs: [{ field: 'amount', question: 'About how much?' }] }, { idx: 2 });
  assert.ok(asking.includes('&lt;pizza&gt;') && asking.includes('About how much?') && /data-xlog="2" disabled/.test(asking));
  const ready = draftHtml({ name: 'bar', amount: 1, unit: 'count', source: 'label', nutrition: { kcal: 200, protein_g: 20 },
    pantry_other: { id: 'b', name: 'Protein bar', quantity: 3, unit: 'count', take_amount: 1 } }, { idx: 0 });
  assert.ok(ready.includes('Take 1 from your kitchen') && !/data-xlog="0" disabled/.test(ready));
});
