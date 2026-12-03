let photoFile = null, photoPreviewURL = null, photoCandidates = [];

function photoMessage(text) { $('photo-message').textContent = text; }
function refreshPhotoControls() {
  $('recognize-photo').disabled = busy || !photoFile;
  $('confirm-photo').disabled = busy || !photoCandidates.length;
}
function clearPhotoReview() {
  photoCandidates = [];
  $('photo-candidates').replaceChildren();
  $('photo-review').hidden = true;
  refreshPhotoControls();
}
function clearPhoto() {
  clearPhotoReview();
  photoFile = null;
  $('pantry-photo').value = '';
  if (photoPreviewURL) URL.revokeObjectURL(photoPreviewURL);
  photoPreviewURL = null;
  $('photo-preview').removeAttribute('src');
  $('photo-preview').hidden = true;
  refreshPhotoControls();
}
async function photoStatus() {
  try {
    const status = await api('/api/vision-status');
    $('vision-status').textContent = status.configured
      ? 'BigModel key configured · GLM-4.6V-Flash (cloud). Connection is checked when you recognize a photo.'
      : 'Photo recognition needs setup: add your standard BigModel API key to the server .env file. Manual pantry entry still works.';
  } catch { $('vision-status').textContent = 'Photo service status unavailable. Manual pantry entry still works.'; }
}
$('pantry-photo').addEventListener('change', () => {
  const file = $('pantry-photo').files[0];
  clearPhotoReview();
  photoFile = null;
  if (photoPreviewURL) URL.revokeObjectURL(photoPreviewURL);
  photoPreviewURL = null;
  $('photo-preview').hidden = true;
  $('photo-preview').removeAttribute('src');
  if (!file) { photoMessage('No photo selected.'); refreshPhotoControls(); return; }
  if (!['image/jpeg','image/png','image/webp'].includes(file.type) || file.size > 5 * 1024 * 1024) {
    photoMessage('Choose a JPEG, PNG or WebP photo up to 5 MB. Convert HEIC photos to JPEG first.');
    $('pantry-photo').value = ''; refreshPhotoControls(); return;
  }
  photoFile = file;
  photoPreviewURL = URL.createObjectURL(file);
  $('photo-preview').src = photoPreviewURL;
  $('photo-preview').hidden = false;
  photoMessage('Preview stays on this device until you click Send photo to recognize.');
  refreshPhotoControls();
});
function drawPhotoCandidates() {
  const options = Object.entries(catalog.ingredients).sort((a,b)=>a[1].name.localeCompare(b[1].name));
  $('photo-candidates').innerHTML = photoCandidates.map((item,index) => {
    const id = Object.hasOwn(catalog.ingredients,item.ingredient_id) ? item.ingredient_id : '';
    return `<tr data-photo-row="${index}"><td><label><input class="photo-include" type="checkbox" ${id?'checked':''}>Include</label><strong>${esc(item.name)}</strong><p class="small">${esc(item.note)}</p></td><td><label>Confirm ingredient<select class="photo-match" aria-label="Ingredient match ${index+1}"><option value="">Unmatched — select or leave out</option>${options.map(([key,i])=>`<option value="${esc(key)}" ${key===id?'selected':''}>${esc(i.name)} (${esc(i.unit)})</option>`).join('')}</select></label><p class="small">Check preparation state. Current pantry: <span class="photo-current"></span></p></td><td><label>Confirmed total<input class="photo-quantity" aria-label="Confirmed quantity ${index+1}" type="number" min="0" step="any" placeholder="Enter amount"></label><span class="photo-unit"></span></td></tr>`;
  }).join('');
  for (const row of $('photo-candidates').querySelectorAll('tr')) {
    const match = row.querySelector('.photo-match');
    const update = () => {
      const ingredient = catalog.ingredients[match.value];
      row.querySelector('.photo-unit').textContent = ingredient?.unit || 'Select an ingredient';
      const stock = document.querySelector(`[data-ingredient="${CSS.escape(match.value)}"] .stock`);
      row.querySelector('.photo-current').textContent = ingredient ? `${stock?.value || 0} ${ingredient.unit}` : '—';
      // A number entered in the previous unit must never follow a changed mapping.
      row.querySelector('.photo-quantity').value = '';
    };
    match.addEventListener('change', update);
    update();
  }
  $('photo-review').hidden = !photoCandidates.length;
  refreshPhotoControls();
}
$('recognize-photo').onclick = () => run(async () => {
  if (!photoFile || !catalog) throw new Error('Choose a photo after the pantry loads.');
  clearPhotoReview();
  photoMessage('Sending this photo to BigModel for recognition… No inventory is changed.');
  const controller = new AbortController();
  const timer = setTimeout(()=>controller.abort(), 75000);
  try {
    const response = await fetch('/api/pantry/recognize', {method:'POST', headers:{'Content-Type':photoFile.type}, body:photoFile, signal:controller.signal});
    const result = await response.json();
    if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : 'Photo recognition failed.');
    photoCandidates = result.items;
    drawPhotoCandidates();
    photoMessage(photoCandidates.length ? 'Review every match and enter amounts. Nothing has been added yet.' : 'No food ingredients were identified. Try a clearer photo or enter ingredients manually.');
  } catch (error) {
    photoMessage(error.name === 'AbortError' ? 'Recognition timed out. Try again later or enter ingredients manually.' : error.message);
  } finally { clearTimeout(timer); }
});
$('confirm-photo').onclick = () => {
  try {
    const entries = [...$('photo-candidates').querySelectorAll('tr')].map(row=>({
      include:row.querySelector('.photo-include').checked,
      ingredient_id:row.querySelector('.photo-match').value,
      quantity:row.querySelector('.photo-quantity').value}));
    const updates = buildPantryPhotoUpdate(entries, catalog.ingredients);
    // Validate every row before any edit. Set usable totals, do not add sightings.
    for (const update of updates) document.querySelector(`[data-ingredient="${CSS.escape(update.ingredient_id)}"] .stock`).value = update.quantity;
    markDirty();
    clearPhoto();
    photoMessage(`Updated ${updates.length} pantry total(s) in your draft. Recheck or generate the menu to refresh groceries; confirm the plan to save.`);
    notice('Photo-confirmed pantry quantities applied. Recheck your menu before saving.');
  } catch (error) { photoMessage(error.message); }
};
$('cancel-photo').onclick = () => { clearPhoto(); photoMessage('Photo suggestions discarded. Pantry quantities are unchanged.'); };
refreshPhotoControls();
photoStatus();
