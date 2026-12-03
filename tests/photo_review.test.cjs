const test = require('node:test');
const assert = require('node:assert/strict');
const { buildPantryPhotoUpdate } = require('../static/pantry-review.js');
const ingredients = {egg:{unit:'count'},rice:{unit:'g'}};
test('confirmed quantities are explicit totals; ignored rows do not change inventory', () => {
  assert.deepEqual(buildPantryPhotoUpdate([
    {include:true, ingredient_id:'egg', quantity:'3'},
    {include:false, ingredient_id:null, quantity:''}], ingredients), [{ingredient_id:'egg', quantity:3}]);
});
test('duplicate identities require user consolidation, preventing double counting', () => {
  assert.throws(() => buildPantryPhotoUpdate([
    {include:true, ingredient_id:'egg', quantity:'3'},
    {include:true, ingredient_id:'egg', quantity:'4'}], ingredients), /same ingredient/);
});
test('unmatched and missing or nonfinite quantities cannot enter the pantry', () => {
  for(const row of [
    {ingredient_id:null,quantity:3}, {ingredient_id:'invented',quantity:3},
    {ingredient_id:'egg',quantity:''}, {ingredient_id:'egg',quantity:-1},
    {ingredient_id:'egg',quantity:'Infinity'}, {ingredient_id:'egg',quantity:'NaN'}]) {
    assert.throws(() => buildPantryPhotoUpdate([{include:true,...row}],ingredients));
  }
});
