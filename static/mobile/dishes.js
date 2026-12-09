// My dishes (v1 stage 5a). Design PNG 10 (add your dish) and 11 (check the numbers).
// #/dish/new and #/dish/<id>. The server matches lines, looks up nutrition and sums in code;
// nothing is saved until "Save to My dishes".
import { api, ApiError } from './api.js';
import { avo } from './avo.js';
import { foodInfo } from './food.js';
import { openModal } from './onboarding.js';

const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const DISH_UNITS = ['count', 'g', 'oz', 'lb', 'ml', 'cup', 'tbsp', 'tsp', 'clove', 'slice', 'stalk', 'can', 'pinch'];
const SLOTS = ['breakfast', 'lunch', 'dinner'];
const SOURCE = { catalog: ['Catalog', 'cat'], usda: ['USDA', 'usda'], estimate: ['Estimate', 'est'], manual: ['You', 'you'], none: ['Needs numbers', 'none'] };
const ALLERGEN_NAMES = { tree_nut: 'tree nuts', shellfish: 'shellfish', milk: 'milk', egg: 'egg', fish: 'fish', peanut: 'peanut', wheat: 'wheat', soy: 'soy', sesame: 'sesame' };
const SAVE_FIELDS = ['name', 'quantity', 'unit', 'ingredient_id', 'grams', 'grams_basis', 'source', 'ref', 'per_100g', 'nutrition', 'kcal_low', 'kcal_high', 'allergens'];

let ctx = null;   // { toast, toastError, catalog, refreshCatalog }
let d = null;     // the dish being edited
let result = null; // the last preview

const r0 = n => Math.round(Number(n) || 0);
const fmtQty = n => n == null ? '' : String(Math.round(n * 100) / 100);
const amountText = l => l.quantity == null ? '' : `${fmtQty(l.quantity)}${l.unit && l.unit !== 'count' ? ` ${l.unit}` : ''}`;

// ---------- pure helpers (tested in tests/mobile_food.test.cjs) ----------
export function emptyDish() {
  return { id: null, name: '', servings: 2, meal_types: ['lunch', 'dinner'], minutes: null, steps: '', prioritized: true,
    lines: [{ name: '', quantity: null, unit: 'count', fix: {} }] };
}

// What the preview endpoint takes for one form row: a whole phrase when no amount was typed.
export function lineInput(row) {
  const out = { name: row.name.trim() };
  if (row.quantity != null && row.quantity > 0) { out.quantity = row.quantity; out.unit = row.unit || 'count'; }
  const fix = row.fix || {};
  if (fix.no_match) out.no_match = true;
  else if (fix.ingredient_id) out.ingredient_id = fix.ingredient_id;
  if (fix.grams) out.grams = fix.grams;
  if (fix.manual) out.manual = fix.manual;
  if (fix.prior) out.prior_estimate = fix.prior;   // reuse Avo's per-100 g guess when only the weight changed
  return out;
}

// A background draft (the form as typed) back into form rows.
export function draftToForm(draft) {
  return { id: draft.edit_of || null, draftId: draft.id, name: draft.name, servings: draft.servings, meal_types: [...draft.meal_types],
    minutes: draft.minutes ?? null, steps: draft.steps || '', prioritized: draft.prioritized, emoji: draft.emoji || null,
    lines: draft.lines.map(l => ({ name: l.name, quantity: l.quantity ?? null, unit: l.unit || 'count',
      fix: { ...(l.no_match ? { no_match: true } : l.ingredient_id ? { ingredient_id: l.ingredient_id } : {}),
        ...(l.grams ? { grams: l.grams } : {}), ...(l.manual ? { manual: l.manual } : {}), ...(l.prior_estimate ? { prior: l.prior_estimate } : {}) } })) };
}

// A saved dish back into form rows; earlier fixes (match, weight, typed numbers) are kept.
export function dishToForm(rec) {
  return { id: rec.id, name: rec.name, servings: rec.servings, meal_types: [...rec.meal_types], minutes: rec.minutes ?? null,
    steps: rec.steps || '', prioritized: rec.prioritized, emoji: rec.emoji || null,
    lines: rec.lines.map(l => ({ name: l.name, quantity: l.quantity ?? null, unit: l.unit || 'count',
      fix: { ...(l.ingredient_id ? { ingredient_id: l.ingredient_id } : { no_match: true }),
        ...(l.grams_basis === 'You entered the weight' ? { grams: l.grams } : {}),
        ...(l.source === 'manual' ? { manual: l.nutrition } : {}),
        ...(l.estimate_100g ? { prior: l.estimate_100g } : {}) } })) };
}

export function formErrors(dish) {
  const errors = [];
  if (!dish.name.trim()) errors.push('Give your dish a name.');
  if (!dish.meal_types.length) errors.push('Pick at least one meal.');
  if (!dish.lines.some(l => l.name.trim())) errors.push('Add at least one ingredient.');
  return errors;
}

export const kcalText = (line) => !line.nutrition ? '—'
  : line.source === 'estimate' ? `≈ ${r0(line.nutrition.kcal)} kcal` : `${r0(line.nutrition.kcal)} kcal`;

export function proteinShare(dish, profile) {
  const target = (profile.training_targets || profile).protein_min || profile.protein_min;
  return target ? Math.min(100, Math.round(dish.nutrition_per_serving.protein_g / target * 100)) : 0;
}

function dishEmoji(lines, ingredients) {
  for (const l of lines) {
    if (!l.ingredient_id) continue;
    const e = foodInfo(l.ingredient_id, ingredients[l.ingredient_id]).emoji;
    if (e && e !== '🥫') return e;
  }
  return '🍳';
}

// ---------- Me → My dishes ----------
const DRAFT_STATE = {
  estimating: ['⏳', 'Avo is working out the numbers…', 'est'],
  ready: ['✅', 'Numbers ready · tap to check and save', 'ready'],
  failed: ['⚠️', "Couldn't finish the estimate · tap to retry", 'fail'],
};

export function draftCards(drafts) {
  return drafts.map(x => {
    const [icon, text, cls] = DRAFT_STATE[x.status] || DRAFT_STATE.failed;
    return `<a class="dish-card draft ${cls}" href="#/dish/d-${esc(x.id)}"><span class="dish-tile" aria-hidden="true">${x.status === 'estimating' ? '<span class="spin"></span>' : icon}</span>
      <span class="dish-main"><span class="dish-name">${esc(x.name)}</span><span class="dish-facts">${esc(text)}</span>
        ${x.status === 'estimating' ? '<span class="dish-bar shimmer"><span></span></span>' : ''}</span></a>`;
  }).join('');
}

export function dishCards(dishes, profile, drafts = []) {
  if (drafts.length) return `<div class="dish-list">${draftCards(drafts)}${dishes.length ? dishCards(dishes, profile).replace(/^<div class="dish-list">|<\/div>$/g, '') : ''}</div>`;
  if (!dishes.length) return `<p class="small muted center me-empty">No dishes yet. Add one you cook often and Avo will plan it first when it fits.</p>`;
  return `<div class="dish-list">${dishes.map(x => {
    const n = x.nutrition_per_serving, share = proteinShare(x, profile);
    const kcal = x.kcal_range_per_serving ? `≈ ${x.kcal_range_per_serving[0]}–${x.kcal_range_per_serving[1]}` : r0(n.kcal);
    return `<a class="dish-card" href="#/dish/${esc(x.id)}"><span class="dish-tile" aria-hidden="true">${esc(x.emoji || '🍳')}</span>
      <span class="dish-main"><span class="dish-name">${esc(x.name)}</span>
        <span class="dish-facts">${kcal} kcal · ${r0(n.protein_g)} g protein <small>per serving</small></span>
        <span class="dish-badges">${x.prioritized ? '<span class="badge star">⭐ First pick</span>' : ''}${x.has_estimate ? '<span class="badge est">≈ estimate</span>' : ''}</span>
        <span class="dish-bar" title="${share}% of your daily protein"><span style="width:${share}%"></span></span></span></a>`;
  }).join('')}</div>`;
}

// ---------- page ----------
export async function renderDish(arg, context) {
  ctx = context;
  result = null;
  if (arg && arg.startsWith('d-')) return openDraft(arg.slice(2));
  d = arg && arg !== 'new' ? dishToForm(await api.dish(arg)) : emptyDish();
  // "Fill it in myself" from a chat dish Avo couldn't work out: start from its name and meal.
  const pre = arg === 'new' ? context.takePrefill?.() : null;
  if (pre) Object.assign(d, { name: pre.name, meal_types: [pre.meal], servings: 1 });
  drawForm();
}

// A dish Avo estimated in the background: ready -> check page; still working -> wait here; failed -> the form.
async function openDraft(id) {
  const draft = await api.dishDraft(id);
  d = draftToForm(draft);
  if (draft.status === 'ready') {
    result = draft.preview;
    d.confirmed = Object.fromEntries(result.possible_allergens.map(p => [p.allergen, true]));
    return drawCheck();
  }
  if (draft.status === 'failed') {
    drawForm();
    view().querySelector('#dish-err').textContent = `${draft.error || "Avo couldn't finish the estimate."} Check the lines and tap Estimate again.`;
    return;
  }
  view().innerHTML = `<a class="back" href="#/me">‹ Me</a><header class="top"><div><h1>${esc(draft.name)}</h1></div></header>
    <div class="empty">${avo('cooking', { width: 130 })}<p><b>Avo is working out the numbers.</b><br>You can leave this page; it'll be waiting in My dishes.</p></div>`;
  const hash = location.hash;
  setTimeout(() => { if (location.hash === hash) openDraft(id).catch(ctx.toastError); }, 3000);
}

const view = () => document.getElementById('view');

function drawForm() {
  const units = sel => DISH_UNITS.map(u => `<option value="${u}"${u === sel ? ' selected' : ''}>${u}</option>`).join('');
  view().innerHTML = `<a class="back" href="#/me">‹ Me</a><header class="top"><div><h1>${d.id ? 'Edit your dish' : 'Add your dish'}</h1>
      <p class="muted small" style="margin:4px 0 0">List what goes in — Avo works out the nutrition.</p></div></header>
    <section class="card dish-form"><label class="flabel" for="dname">Dish name</label>
      <input id="dname" type="text" maxlength="80" autocomplete="off" placeholder="Tomato egg stir-fry" value="${esc(d.name)}">
      <div class="row-between dish-makes"><span class="flabel">Makes</span>
        <div class="stepper"><button type="button" class="step" data-serv="-1" aria-label="Fewer servings">−</button>
          <span><b id="serv">${fmtQty(d.servings)}</b> serving${d.servings === 1 ? '' : 's'}</span>
          <button type="button" class="step" data-serv="1" aria-label="More servings">+</button></div></div>
      <div class="dish-meals"><span class="flabel">Meal</span><div class="chips">${SLOTS.map(s =>
        `<button type="button" class="chip" data-slot="${s}" aria-pressed="${d.meal_types.includes(s)}">${s[0].toUpperCase() + s.slice(1)}</button>`).join('')}</div></div>
      <div class="row-between dish-time"><label class="flabel" for="dmin">Cook time <small class="muted">· optional</small></label>
        <span><input id="dmin" type="number" inputmode="numeric" min="1" max="480" placeholder="—" value="${d.minutes ?? ''}"> min</span></div></section>
    <section class="card dish-form"><h2 class="flabel">Ingredients</h2><div id="lines">${d.lines.map((l, i) => `
      <div class="dish-line" data-i="${i}">
        <input class="dl-name" type="text" maxlength="120" autocomplete="off" placeholder="${i ? 'Ingredient' : 'Eggs'}" value="${esc(l.name)}" aria-label="Ingredient ${i + 1}">
        <input class="dl-qty" type="number" inputmode="decimal" min="0" step="any" placeholder="#" value="${l.quantity ?? ''}" aria-label="Amount">
        <select class="dl-unit" aria-label="Unit">${units(l.unit)}</select>
        <button type="button" class="dl-x" data-del="${i}" aria-label="Remove ingredient">✕</button></div>`).join('')}</div>
      <button type="button" class="link-btn" id="add-line">+ Add ingredient</button>
      <p class="small muted" style="margin:6px 0 0">Type freely — "a splash of soy sauce" works too.</p></section>
    <section class="card dish-form"><label class="flabel" for="dsteps">Steps <small class="muted">· optional</small></label>
      <textarea id="dsteps" rows="3" maxlength="2000" placeholder="Scramble the eggs, set aside, cook tomatoes…">${esc(d.steps)}</textarea></section>
    <div class="ob-error" id="dish-err" role="alert"></div>
    <div class="dish-cta"><button type="button" class="pill primary block" id="estimate">✨ Estimate nutrition</button>
      ${d.id ? '<button type="button" class="pill danger block" id="remove">Remove dish</button>' : ''}</div>`;
  bindForm();
}

function readForm() {
  const v = view();
  d.name = v.querySelector('#dname').value;
  const m = v.querySelector('#dmin').value;
  d.minutes = m ? Math.max(1, Math.min(480, Math.round(+m))) : null;
  d.steps = v.querySelector('#dsteps').value;
  v.querySelectorAll('.dish-line').forEach(row => {
    const l = d.lines[+row.dataset.i];
    const name = row.querySelector('.dl-name').value, q = row.querySelector('.dl-qty').value, unit = row.querySelector('.dl-unit').value;
    if (name.trim() !== l.name.trim() || unit !== l.unit) l.fix = {};  // a different food or unit: earlier fixes no longer apply
    else if (l.fix?.manual || l.fix?.grams) { if ((q ? +q : null) !== l.quantity) l.fix = { ...l.fix, grams: undefined, manual: undefined }; }
    l.name = name; l.quantity = q ? +q : null; l.unit = unit;
  });
}

function bindForm() {
  const v = view();
  v.querySelectorAll('[data-serv]').forEach(b => b.onclick = () => {
    readForm();
    d.servings = Math.max(1, Math.min(20, d.servings + +b.dataset.serv));
    drawForm();
  });
  v.querySelectorAll('[data-slot]').forEach(b => b.onclick = () => {
    const s = b.dataset.slot;
    d.meal_types = d.meal_types.includes(s) ? d.meal_types.filter(x => x !== s) : SLOTS.filter(x => x === s || d.meal_types.includes(x));
    b.setAttribute('aria-pressed', d.meal_types.includes(s));
  });
  v.querySelector('#add-line').onclick = () => {
    readForm();
    if (d.lines.length >= 40) return;
    d.lines.push({ name: '', quantity: null, unit: 'count', fix: {} });
    drawForm();
    v.querySelector(`.dish-line[data-i="${d.lines.length - 1}"] .dl-name`)?.focus();
  };
  v.querySelectorAll('[data-del]').forEach(b => b.onclick = () => {
    readForm();
    d.lines.splice(+b.dataset.del, 1);
    if (!d.lines.length) d.lines.push({ name: '', quantity: null, unit: 'count', fix: {} });
    drawForm();
  });
  v.querySelector('#estimate').onclick = estimate;
  const remove = v.querySelector('#remove');
  if (remove) remove.onclick = () => openModal(`<h2>Remove ${esc(d.name)}?</h2>
      <p class="small muted">It leaves My dishes and won't be planned again. Weeks that already include it still show it.</p>
      <div class="actions"><button type="button" class="pill" data-close>Keep it</button><button type="button" class="pill danger" id="yes-remove">Remove</button></div>`,
    (modal, close) => {
      modal.querySelector('.pill[data-close]').onclick = close;
      modal.querySelector('#yes-remove').onclick = async () => {
        try { await api.deleteDish(d.id); close(); await ctx.refreshCatalog(); ctx.toast(`Removed ${d.name} from My dishes.`); d = null; location.hash = '#/me'; }
        catch (e) { close(); ctx.toastError(e); }
      };
    });
}

async function estimate() {
  readForm();
  const err = view().querySelector('#dish-err');
  const problems = formErrors(d);
  if (problems.length) { err.textContent = problems[0]; return; }
  d.lines = d.lines.filter(l => l.name.trim());
  const btn = view().querySelector('#estimate');
  btn.disabled = true; btn.textContent = 'Sending to Avo…';
  try {
    // Avo estimates in the background; the dish waits in My dishes until it's checked and saved.
    await api.createDishDraft({ name: d.name.trim(), servings: d.servings, meal_types: d.meal_types, minutes: d.minutes, steps: d.steps,
      emoji: d.emoji || null, prioritized: d.prioritized, lines: d.lines.map(lineInput), edit_of: d.id || null, replaces: d.draftId || null });
    ctx.toast(`Avo is working out ${d.name.trim()}. It'll be ready to check in My dishes.`);
    d = null; result = null;
    location.hash = '#/me';
  } catch (e) {
    btn.disabled = false; btn.textContent = '✨ Estimate nutrition';
    err.textContent = e instanceof ApiError ? e.message : 'Could not send the dish. Please try again.';
  }
}

// ---------- check the numbers (PNG 11) ----------
function drawCheck() {
  const p = result.per_serving, est = result.has_estimate;
  const range = result.kcal_range_per_serving;
  const missing = result.missing.length;
  const blocked = result.blocked;
  const offList = result.lines.filter(l => l.ingredient_id && !l.catalog_qty).map(l => l.name);
  const note = `${esc(result.note)} ${missing ? 'Tap a red line to add its weight or numbers.' : 'Tap any line to fix it.'}`;
  const emoji = d.emoji || dishEmoji(result.lines, ctx.ingredients());
  view().innerHTML = `<button type="button" class="back" id="back-edit">‹ Edit dish</button><header class="top"><div><h1>Check the numbers</h1></div></header>
    <div class="msg dish-note">${avo(missing || blocked.length ? 'thinking' : 'happy', { width: 52 })}<div class="text"><b>${missing ? 'Almost there.' : 'Here\'s my estimate.'}</b><br>${note}</div></div>
    <section class="card dish-check"><div class="dish-head"><span class="dish-tile big" aria-hidden="true">${esc(emoji)}</span>
        <div><h2>${esc(d.name)}</h2><p class="small muted">Per serving · makes ${fmtQty(d.servings)}</p></div></div>
      <div class="dish-stats"><div><b>${range ? `≈ ${range[0]}–${range[1]}` : r0(p.kcal)}</b><small>kcal</small></div>
        <div><b>${r0(p.protein_g)} g</b><small>protein</small></div><div><b>${r0(p.carbs_g)} g</b><small>carbs</small></div><div><b>${r0(p.fat_g)} g</b><small>fat</small></div></div>
      <p class="dish-sub">Whole dish</p>
      <div class="dish-lines">${result.lines.map((l, i) => {
        const [label, cls] = SOURCE[l.source];
        return `<button type="button" class="dish-row" data-fix="${i}"><span class="dr-name"><b>${esc(l.name)}</b>${amountText(l) ? ` · <span class="muted">${esc(amountText(l))}</span>` : ''}
            ${l.catalog_name && l.catalog_name.toLowerCase() !== l.name.toLowerCase() ? `<small class="muted">as ${esc(l.catalog_name)}</small>` : ''}</span>
          <span class="dr-kcal">${kcalText(l)}</span><span class="src ${cls}">${label}</span>
          ${l.reason ? `<span class="dr-reason">${esc(l.reason)}</span>` : ''}</button>`;
      }).join('')}</div>
      <p class="small muted" style="margin:10px 0 0">Totals are added up in code from each line — the AI only matches names and estimates lines it can't find.${est ? ' Estimated lines use the middle of their range.' : ''}</p>
      ${result.usda_configured === false ? '' : '<p class="small muted" style="margin:4px 0 0">Nutrition data: USDA FoodData Central.</p>'}</section>
    ${blocked.length ? `<div class="notice warn">Contains ${blocked.map(b => `${esc(ALLERGEN_NAMES[b.allergen] || b.allergen)} (${esc(b.line)})`).join(', ')}, which you avoid. This dish can't be saved or planned. Change that line to save it.</div>` : ''}
    <p class="small muted">Allergens for foods outside the catalog are unverified. No flags does not mean allergen-free; check the ingredients or package label.</p>
    ${result.possible_allergens.length ? `<section class="card dish-allergens"><h3>Possibly contains</h3><p class="small muted">Food names and AI estimates suggest these allergens. Only untick one after checking the ingredients or label.</p>
      ${result.possible_allergens.map(a => `<label class="dish-check-row"><input type="checkbox" data-allergen="${a.allergen}" ${d.confirmed[a.allergen] ? 'checked' : ''}>
        <span><b>${esc(ALLERGEN_NAMES[a.allergen] || a.allergen)}</b> <small class="muted">${esc(a.lines.join(', '))}</small></span></label>`).join('')}</section>` : ''}
    ${result.diet_conflicts ? `<div class="notice">Not ${esc(result.diet_conflicts.style)}: ${esc(result.diet_conflicts.lines.join(', '))}. You can save it, but Avo won't plan it for you.</div>` : ''}
    ${offList.length ? `<p class="small muted dish-offlist">Not added to your grocery list (amount doesn't convert): ${esc(offList.join(', '))}. Still counted in nutrition.</p>` : ''}
    <section class="card dish-prio"><div><b>⭐ Prioritize in my meal plans</b><p class="small muted">Avo picks it first when it fits your targets — never at the cost of going off target.</p></div>
      <button type="button" class="switch" id="prio" role="switch" aria-checked="${d.prioritized}" aria-label="Prioritize in my meal plans"><span></span></button></section>
    <div class="ob-error" id="dish-err" role="alert"></div>
    ${result.model_error && missing ? '<p class="center" style="margin:10px 0 0"><button type="button" class="pill" id="retry">↻ Ask Avo to estimate again</button></p>' : ''}
    ${d.draftId ? '<p class="center" style="margin:10px 0 0"><button type="button" class="link-btn" id="discard" style="color:var(--coral)">Discard this draft</button></p>' : ''}
    <div class="actions dish-actions"><button type="button" class="pill" id="edit">Edit</button>
      <button type="button" class="pill primary" id="save" ${missing || blocked.length ? 'disabled' : ''}>Save to My dishes</button></div>`;
  const v = view();
  v.querySelector('#back-edit').onclick = v.querySelector('#edit').onclick = () => { result = null; drawForm(); };
  v.querySelector('#prio').onclick = e => { d.prioritized = !d.prioritized; e.currentTarget.setAttribute('aria-checked', d.prioritized); };
  v.querySelectorAll('[data-allergen]').forEach(c => c.onchange = () => { d.confirmed[c.dataset.allergen] = c.checked; recheckBlocked(); });
  v.querySelectorAll('[data-fix]').forEach(b => b.onclick = () => fixLine(+b.dataset.fix));
  v.querySelector('#save').onclick = save;
  const retry = v.querySelector('#retry');
  if (retry) retry.onclick = () => { drawForm(); estimate(); };  // same lines and fixes, back to the background queue
  const discard = v.querySelector('#discard');
  if (discard) discard.onclick = async () => {
    try { await api.discardDishDraft(d.draftId); ctx.toast(`Discarded ${d.name}.`); d = null; result = null; location.hash = '#/me'; }
    catch (e) { ctx.toastError(e); }
  };
  window.scrollTo(0, 0);
}

// Unticking a possible allergen can unblock saving without another preview.
function recheckBlocked() {
  const save = view().querySelector('#save');
  const blocked = result.blocked.filter(b => b.basis === 'catalog' || d.confirmed[b.allergen]);
  save.disabled = !!(result.missing.length || blocked.length);
}

function fixLine(i) {
  const l = result.lines[i], row = d.lines[i];
  const options = [l.ingredient_id ? { ingredient_id: l.ingredient_id, name: l.catalog_name } : null, ...l.alternatives].filter(Boolean);
  const n = l.nutrition || {};
  const typed = row.fix?.manual || (l.source === 'manual' ? l.nutrition : null);
  openModal(`<div class="row-between"><h2>${esc(l.name)}</h2><button type="button" class="modal-x" data-close aria-label="Close">✕</button></div>
    <p class="small muted">${esc(amountText(l) || 'No amount')} · ${l.ref ? esc(l.ref) : 'No data found yet'}${l.grams ? ` · ${r0(l.grams)} g${l.grams_basis ? ` (${esc(l.grams_basis)})` : ''}` : ''}${l.source === 'estimate' ? ` · ${r0(l.kcal_low)}–${r0(l.kcal_high)} kcal` : ''}</p>
    ${l.reason ? `<p class="dr-reason" style="margin:0 0 10px">${esc(l.reason)}</p>` : ''}
    <label class="flabel" for="fx-match">Catalog match</label>
    <select id="fx-match"><option value="">Not in the catalog</option>${options.map(o => `<option value="${esc(o.ingredient_id)}"${o.ingredient_id === l.ingredient_id ? ' selected' : ''}>${esc(o.name)}</option>`).join('')}</select>
    <p class="small muted" style="margin:4px 0 10px">The match decides groceries, pantry and allergens.</p>
    <label class="flabel" for="fx-grams">Weight of this line (g)</label>
    <input id="fx-grams" type="number" inputmode="decimal" min="0" step="any" placeholder="e.g. 120" value="${row.fix?.grams ?? ''}">
    <details ${typed ? 'open' : ''}><summary class="flabel">Or type the numbers for this line</summary>
      <div class="fx-grid">${[['kcal', 'kcal'], ['protein_g', 'Protein g'], ['carbs_g', 'Carbs g'], ['fat_g', 'Fat g']].map(([k, t]) =>
        `<label>${t}<input type="number" inputmode="decimal" min="0" step="any" data-m="${k}" value="${typed ? typed[k] : ''}" placeholder="${n[k] != null ? r0(n[k]) : ''}"></label>`).join('')}</div></details>
    <div class="ob-error" id="fx-err" role="alert"></div>
    <div class="actions"><button type="button" class="pill" data-cancel>Cancel</button><button type="button" class="pill primary" id="fx-apply">Recalculate</button></div>`,
  (modal, close) => {
    modal.querySelector('[data-cancel]').onclick = close;
    modal.querySelector('#fx-apply').onclick = async () => {
      const err = modal.querySelector('#fx-err');
      const match = modal.querySelector('#fx-match').value;
      const grams = +modal.querySelector('#fx-grams').value || null;
      const vals = Object.fromEntries([...modal.querySelectorAll('[data-m]')].map(x => [x.dataset.m, x.value === '' ? null : +x.value]));
      const anyTyped = Object.values(vals).some(x => x != null);
      if (anyTyped && vals.kcal == null) { err.textContent = 'Enter at least the kcal, or clear the typed numbers.'; return; }
      const sameFood = (match || null) === (l.ingredient_id || null);
      row.fix = { ...(match ? { ingredient_id: match } : { no_match: true }), ...(grams ? { grams } : {}),
        ...(sameFood && l.estimate_100g && !anyTyped ? { prior: l.estimate_100g } : {}),
        ...(anyTyped ? { manual: { kcal: vals.kcal, protein_g: vals.protein_g ?? 0, carbs_g: vals.carbs_g ?? 0, fat_g: vals.fat_g ?? 0 } } : {}) };
      const btn = modal.querySelector('#fx-apply');
      btn.disabled = true;
      try {
        result = await api.previewDish({ servings: d.servings, lines: d.lines.map(lineInput) });
        d.confirmed = Object.fromEntries(result.possible_allergens.map(p => [p.allergen, d.confirmed?.[p.allergen] ?? true]));
        close(); drawCheck();
      } catch (e) { btn.disabled = false; err.textContent = e instanceof ApiError ? e.message : 'Could not recalculate. Please try again.'; }
    };
  });
}

async function save() {
  const btn = view().querySelector('#save'), err = view().querySelector('#dish-err');
  btn.disabled = true; err.textContent = '';
  const body = { name: d.name.trim(), servings: d.servings, meal_types: d.meal_types, minutes: d.minutes, steps: d.steps,
    emoji: d.emoji || dishEmoji(result.lines, ctx.ingredients()), prioritized: d.prioritized,
    confirmed_allergens: Object.entries(d.confirmed || {}).filter(([, on]) => on).map(([a]) => a), draft_id: d.draftId || null,
    lines: result.lines.map(l => Object.fromEntries(SAVE_FIELDS.map(k => [k, l[k] ?? null]))) };
  body.lines.forEach(l => { l.allergens = l.allergens || []; });
  try {
    const saved = d.id ? await api.updateDish(d.id, body) : await api.createDish(body);
    await ctx.refreshCatalog();
    ctx.toast(`${saved.name} saved to My dishes.${saved.prioritized ? ' Avo will plan it first when it fits.' : ''}`);
    d = null; result = null;
    location.hash = '#/me';
  } catch (e) {
    btn.disabled = false;
    err.textContent = e instanceof ApiError ? e.message : 'Could not save. Please try again.';
  }
}
