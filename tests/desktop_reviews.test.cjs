const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

test('desktop library renders promoted source rows without optional raw ingredient arrays', () => {
  const source = fs.readFileSync('static/app.js', 'utf8');
  const draw = source.slice(source.indexOf('function drawRecipes()'), source.indexOf('function download('));
  const elements = {};
  const catalog = {recipes: [], reviewed_sources: [{id: 'fitness-source', production_ids: ['meal'], decision: 'promoted', source_url: 'https://example.org/source'}]};
  vm.runInNewContext(draw + '\ndrawRecipes();', {catalog, recipes: {meal: {title: 'Reviewed meal'}},
    standaloneRecipe: () => true, esc: value => String(value ?? ''),
    $: id => elements[id] ||= {}});
  assert.match(elements['source-review-list'].innerHTML, /Reviewed meal/);
  assert.match(elements['source-review-list'].innerHTML, /fitness-source/);
});
