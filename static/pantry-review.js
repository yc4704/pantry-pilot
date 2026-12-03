// Shared with Node tests; no browser or provider state is needed for validation.
function buildPantryPhotoUpdate(rows, ingredients) {
  const seen = new Set(), updates = [];
  for (const row of rows.filter(row => row.include)) {
    if (!Object.hasOwn(ingredients, row.ingredient_id)) throw new Error('Choose a catalog ingredient for each included item, or uncheck it.');
    if (seen.has(row.ingredient_id)) throw new Error('Two rows select the same ingredient. Combine their total in one row and uncheck the other.');
    const quantity = Number(row.quantity);
    if (String(row.quantity).trim() === '' || !Number.isFinite(quantity) || quantity <= 0) throw new Error('Enter a positive confirmed quantity for each included ingredient.');
    seen.add(row.ingredient_id);
    updates.push({ingredient_id:row.ingredient_id, quantity});
  }
  if (!updates.length) throw new Error('Select at least one ingredient to update.');
  return updates;
}
if (typeof module !== 'undefined') module.exports = { buildPantryPhotoUpdate };
