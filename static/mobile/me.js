// Me (#/me): a read-first profile page with centred popup editors. Design PNG 08 (page) and 09 (targets popup).
// Rules: the server computes auto targets on save; saving never edits this week's saved plan.
import { api, ApiError } from './api.js';
import { avo } from './avo.js';
import { foodInfo } from './food.js';
import { dishCards } from './dishes.js';
import { openModal, clearOnboarding, SECTIONS, bindAbout, bindGoal, bindIntensity, bindLikes, bindAvoid } from './onboarding.js';
import {
  PROTEINS, DIET_STYLES, CUISINES, ALLERGEN_CHIPS, HEALTH_FLAGS, INTENSITIES,
  heightDisplay, weightDisplay, aboutErrors, kcalRange, dayNumber, proteinPct, kcalBar, trainingExtra, cookTag, perDay,
  goalPill, suggestionDiffers, targetErrors, MANUAL_KCAL_MAX,
} from './profile.js';

const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const DAY_SHORT = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const DAY_LONG = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
const fmt = n => Number(n).toLocaleString('en-US');
const NEXT_PLAN = 'New targets apply to your next plan; this week\'s saved menu stays as it is.';

let ctx = null;  // { toast, toastError, catalog } from app.js

function targetsOf(p) {
  const base = { kcal_min: p.kcal_min, kcal_max: p.kcal_max, protein_min: p.protein_min };
  return { training_targets: { ...(p.training_targets || base) }, rest_targets: { ...(p.rest_targets || base) } };
}

const heightText = p => p.height_cm == null ? '—' : p.units === 'metric' ? `${Math.round(p.height_cm)} cm` : heightDisplay(p.height_cm, 'us');
const weightText = p => p.weight_kg == null ? '—' : `${weightDisplay(p.weight_kg, p.units)} ${p.units === 'metric' ? 'kg' : 'lb'}`;

// Saves onto the latest profile: meal logs change the pantry and the settings version in the meantime.
async function patch(fields, message, onConflict) {
  try {
    const fresh = await api.profile();
    await api.saveProfile({ version: fresh.version, profile: { ...fresh.profile, ...fields } });
  } catch (e) {
    if (e.conflict) {
      onConflict?.();
      ctx.toast('Your profile changed elsewhere. Reloaded the latest — please try again.', { error: true, ms: 6000 });
      await renderMe(ctx);
      return false;
    }
    throw e;
  }
  await renderMe(ctx);
  if (message) ctx.toast(message);
  return true;
}

// ---------- page sections ----------
function hero(p) {
  const day = dayNumber(p.onboarded_at);
  const n = p.training_days.length;
  return `<section class="card me-hero"><div class="me-hero-top">
      <div class="me-avatar">${avo('happy', { width: 74 })}${day ? `<span class="me-daybadge">Day ${day}</span>` : ''}</div>
      <div class="me-id"><div class="row-between"><h2>${esc(p.name || 'Me')}</h2><button type="button" class="me-edit" data-edit="about">Edit</button></div>
        <div class="me-stats"><span>📏 ${esc(heightText(p))}</span><span>⚖️ ${esc(weightText(p))}</span><span>🎂 ${p.age ?? '—'}</span></div></div></div>
    <div class="me-pills"><span class="me-pill goal">${goalPill(p)}</span><span class="me-pill">🏋️ ${n}× a week</span>
      <span class="me-pill mode">${p.targets_mode === 'auto' ? '✨ Auto targets' : '✏️ Manual targets'}</span></div></section>`;
}

function ring(pct, color) {
  const r = 17, c = 2 * Math.PI * r, on = Math.min(100, Math.max(0, pct)) / 100 * c;
  return `<svg class="me-ring" width="44" height="44" viewBox="0 0 44 44" aria-hidden="true"><circle cx="22" cy="22" r="${r}" fill="none" stroke="var(--ring-bg)" stroke-width="6"/>
    <circle cx="22" cy="22" r="${r}" fill="none" stroke="${color}" stroke-width="6" stroke-linecap="round" stroke-dasharray="${on.toFixed(1)} ${c.toFixed(1)}" transform="rotate(-90 22 22)"/></svg>`;
}

function targetCard(kind, t, days) {
  const train = kind === 'training';
  const bar = kcalBar(t);
  return `<div class="me-tcard ${kind}"><div class="row-between"><span class="me-tlabel">${train ? '🏋️ Training' : '🌙 Rest'}</span><span class="me-perwk">${days}×/wk</span></div>
    <p class="me-kcal">${kcalRange(t)}</p><p class="me-unit">kcal a day</p>
    <div class="me-bar" role="img" aria-label="${kcalRange(t)} kcal on a 0 to 3,000 kcal scale"><i style="left:${bar.left}%;width:${Math.max(bar.width, 3)}%"></i></div>
    <div class="me-protein">${ring(proteinPct(t), train ? 'var(--green)' : 'var(--rest)')}<div><b>${fmt(t.protein_min)} g</b><span>protein · ${proteinPct(t)}% kcal</span></div></div></div>`;
}

function targets(p, suggested) {
  const { training_targets: tr, rest_targets: rs } = targetsOf(p);
  const n = p.training_days.length;
  const extra = trainingExtra(tr, rs);
  const banner = suggestionDiffers(p, suggested)
    ? `<div class="me-suggest"><span>✨ Auto suggests <b>${kcalRange(suggested.training_targets)}</b> on training days and <b>${kcalRange(suggested.rest_targets)}</b> on rest days.</span>
        <button type="button" class="pill" id="use-auto">Use it</button></div>` : '';
  return `<section class="card"><div class="row-between"><div><p class="me-kicker">Daily targets</p><h2>Calories &amp; protein</h2></div>
      <button type="button" class="me-edit" data-edit="targets">Edit</button></div>${banner}
    <div class="me-targets">${targetCard('training', tr, n)}${targetCard('rest', rs, 7 - n)}</div>
    <div class="me-tfoot"><span>${p.targets_mode === 'auto' ? '✨ Auto' : '✏️ Manual'} · bar shows 0–3,000 kcal</span>
      ${extra > 0 ? `<span class="me-extra">+${fmt(extra)} kcal on training days</span>` : ''}</div></section>`;
}

function rhythm(p) {
  const n = p.training_days.length;
  const [, emoji, label] = INTENSITIES.find(([v]) => v === p.training_intensity) || INTENSITIES[1];
  return `<section class="card"><div class="row-between"><div><p class="me-kicker">Training days</p><h2>Weekly rhythm</h2></div>
      <span class="me-badge">${emoji} ${label}</span></div>
    <div class="me-week" role="group" aria-label="Training days">${DAY_SHORT.map((d, i) => {
      const on = p.training_days.includes(i + 1);
      return `<button type="button" class="${on ? 'train' : 'rest'}" data-day="${i + 1}" aria-pressed="${on}" aria-label="${DAY_LONG[i]}: ${on ? 'training' : 'rest'} day">${d}<span>${on ? '🏋️' : '🌙'}</span></button>`;
    }).join('')}</div>
    <div class="row-between me-weeknote"><span>🏋️ ${n} training · 🌙 ${7 - n} rest</span><span class="muted">Tap a day to switch</span></div></section>`;
}

function likesAvoid(p, names, emojis) {
  const stickers = [
    ...PROTEINS.filter(([v]) => p.liked_proteins.includes(v)).map(([, e, l]) => `${e} ${l}`),
    ...(p.diet_style && p.diet_style !== 'none' ? [`🥗 ${DIET_STYLES.find(([v]) => v === p.diet_style)?.[1] || p.diet_style}`] : []),
    ...p.liked_foods.map(f => `${(CUISINES.find(([c]) => c === f) || [])[1] || emojis[f] || '🍽️'} ${f}`),
  ];
  const allergies = [
    ...ALLERGEN_CHIPS.filter(([v]) => p.allergens.includes(v)).map(([, l]) => l),
    ...p.excluded_ingredients.map(id => names[id] || id.replace(/_/g, ' ')),
  ];
  const flags = HEALTH_FLAGS.filter(([v]) => p.health_flags.includes(v)).map(([, l]) => l);
  return `<section class="card"><div class="row-between"><div><p class="me-kicker">Likes</p><h2>Foods you enjoy</h2></div>
      <button type="button" class="me-edit" data-edit="likes">Edit</button></div>
    <div class="me-chips">${stickers.length ? stickers.map(s => `<span class="me-like">${esc(s)}</span>`).join('') : '<p class="small muted">Nothing yet — tap Edit to add a few.</p>'}</div>
    <hr class="me-rule">
    <div class="row-between"><div><p class="me-kicker">Avoid</p><h2>Allergies &amp; dislikes</h2></div>
      <button type="button" class="me-edit" data-edit="avoid">Edit</button></div>
    <p class="me-never">🛡️ Allergies are never planned</p>
    <div class="me-chips">${allergies.map(a => `<span class="me-allergy">🚫 ${esc(a)} <small>· allergy</small></span>`).join('')}
      ${p.dislikes.map(d => `<span class="me-dislike">🌿 ${esc(d)} <small>· dislike</small></span>`).join('')}
      ${!allergies.length && !p.dislikes.length ? '<p class="small muted">No allergies or dislikes.</p>' : ''}</div>
    ${flags.length ? `<p class="small muted me-flags">Health: ${esc(flags.join(', '))}. Avo won't cut calories on its own — please check with a doctor or dietitian.</p>` : ''}</section>`;
}

function limits(p) {
  const tag = cookTag(p.max_minutes);
  return `<section class="card"><div class="row-between"><div><p class="me-kicker">Budget &amp; time</p><h2>Practical limits</h2></div>
      <button type="button" class="me-edit" data-edit="limits">Edit</button></div>
    <div class="me-limits"><div class="me-mini"><div class="row-between"><span>Weekly budget</span><span aria-hidden="true">🪙</span></div>
        <p class="me-big">$${fmt(p.budget)}<small> / wk</small></p><span class="me-tag green">≈ $${perDay(p.budget).toFixed(2)} / day</span></div>
      <div class="me-mini"><div class="row-between"><span>Cook time</span><span aria-hidden="true">⏱️</span></div>
        <p class="me-big">${p.max_minutes == null ? 'Any' : `≤ ${p.max_minutes}<small> min</small>`}</p>${tag ? `<span class="me-tag rest">${tag}</span>` : ''}</div></div></section>`;
}

const dishes = (list, p, drafts) => `<section class="card me-dishes"><div class="row-between"><div class="me-dishhead"><span class="me-dishicon" aria-hidden="true">🍳</span>
    <div><h2>My dishes</h2><p class="small muted">Avo plans these first when they fit</p></div></div>
    <a class="pill me-add" href="#/dish/new">+ Add</a></div><div id="dish-cards">${dishCards(list, p, drafts)}</div></section>`;

// ---------- popups ----------
function editor({ title, wide = false, body, bind, collect, message, saveLabel = 'Save' }) {
  openModal(`<div class="row-between me-mhead"><div><p class="me-kicker">Edit</p><h2>${title}</h2></div>
      <button type="button" class="modal-x" data-close aria-label="Close">✕</button></div>
    <div class="me-mbody${wide ? ' wide' : ''}"></div><div class="ob-error" id="modal-err" role="alert"></div>
    <div class="actions"><button type="button" class="pill me-cancel" data-cancel>Cancel</button><button type="button" class="pill primary" id="modal-save">${saveLabel}</button></div>`,
  (modal, close) => {
    const box = modal.querySelector('.me-mbody');
    const err = modal.querySelector('#modal-err');
    const draw = () => { box.innerHTML = body(); bind?.(box, draw); };
    draw();
    modal.querySelector('[data-cancel]').onclick = close;
    const save = modal.querySelector('#modal-save');
    save.onclick = async () => {
      err.textContent = '';
      let fields;
      try { fields = collect(box); } catch (e) { err.textContent = e.message; return; }
      save.disabled = true;
      try { if (await patch(fields, typeof message === 'function' ? message(fields) : message, close)) close(); }
      catch (e) { err.textContent = e instanceof ApiError ? e.message : 'Could not save. Please try again.'; }
      save.disabled = false;
    };
  });
}

function editAbout(p) {
  const d = { name: p.name || '', height_cm: p.height_cm, weight_kg: p.weight_kg, age: p.age, sex: p.sex, units: p.units,
    goal: p.goal, pace: p.pace, training_intensity: p.training_intensity, ageSkipped: false, sexSkipped: false };
  let read = () => {};
  editor({
    title: 'About you',
    body: () => `<div class="ob-card"><label for="nm">Name</label><input id="nm" type="text" maxlength="40" autocomplete="off" placeholder="Optional" value="${esc(d.name)}"></div>
      ${SECTIONS.about(d)}<p class="flabel">Goal</p>${SECTIONS.goal(d)}<p class="flabel">Typical session</p>${SECTIONS.intensity(d)}`,
    bind: (box, draw) => {
      box.querySelector('#nm').oninput = e => { d.name = e.target.value; };
      read = bindAbout(box, d, draw);
      bindGoal(box, d, () => { read(); draw(); });
      bindIntensity(box, d, () => { read(); draw(); });
    },
    collect: () => {
      read();
      const errors = aboutErrors(d);
      if (errors.length) throw new Error(errors.join(' '));
      return { name: d.name.trim(), height_cm: d.height_cm, weight_kg: d.weight_kg, age: d.age, sex: d.sex, units: d.units,
        goal: d.goal, pace: d.pace, training_intensity: d.training_intensity };
    },
    message: p.targets_mode === 'auto' ? `Saved. Targets updated. ${NEXT_PLAN}` : 'Saved.',
  });
}

function editTargets(p, suggested) {
  const d = { mode: p.targets_mode, ...structuredClone(targetsOf(p)) };
  const readInputs = box => box.querySelectorAll('[data-t]').forEach(i => { const [k, f] = i.dataset.t.split('.'); d[k][f] = +i.value; });
  const inputs = (key, label) => `<div class="me-tbox"><h3>${label}</h3>
    <label for="${key}-min">Min kcal</label><input type="number" id="${key}-min" data-t="${key}.kcal_min" value="${d[key].kcal_min}" min="500" max="${MANUAL_KCAL_MAX}" step="10">
    <label for="${key}-max">Max kcal</label><input type="number" id="${key}-max" data-t="${key}.kcal_max" value="${d[key].kcal_max}" min="500" max="${MANUAL_KCAL_MAX}" step="10">
    <label for="${key}-p">Protein (g)</label><input type="number" id="${key}-p" data-t="${key}.protein_min" value="${d[key].protein_min}" min="0" max="300" step="5"></div>`;
  const shown = (key, label) => `<div class="me-tbox"><h3>${label}</h3><p class="me-kcal">${kcalRange(suggested[key])}</p><p class="me-unit">kcal a day</p>
    <p><b>${fmt(suggested[key].protein_min)} g</b> protein</p></div>`;
  editor({
    title: 'Daily targets', saveLabel: 'Save targets',
    body: () => `<div class="me-seg" role="radiogroup" aria-label="Targets mode">
        <button type="button" role="radio" data-mode="auto" aria-checked="${d.mode === 'auto'}">✨ Auto</button>
        <button type="button" role="radio" data-mode="manual" aria-checked="${d.mode === 'manual'}">✏️ Manual</button></div>
      ${d.mode === 'auto'
        ? (suggested ? `<div class="me-tboxes">${shown('training_targets', '🏋️ Training day')}${shown('rest_targets', '🌙 Rest day')}</div>
            <p class="small muted">Avo works these out from your body, goal and training days, and updates them when those change.</p>`
          : '<div class="notice warn" style="margin:12px 0">Add your height and weight (Edit at the top of Me) to use Auto targets.</div>')
        : `<div class="me-tboxes">${inputs('training_targets', '🏋️ Training day')}${inputs('rest_targets', '🌙 Rest day')}</div>
          ${suggested ? `<p class="small muted">Auto suggests <b>${kcalRange(suggested.training_targets)}</b> on training days. In manual mode Avo keeps your numbers and only suggests updates when your weight or goal changes.</p>` : ''}`}
      <p class="small muted">${NEXT_PLAN}</p>`,
    bind: (box, draw) => box.querySelectorAll('[data-mode]').forEach(b => b.onclick = () => { readInputs(box); d.mode = b.dataset.mode; draw(); }),
    collect: box => {
      if (d.mode === 'auto') {
        if (!suggested) throw new Error('Add your height and weight first.');
        return { targets_mode: 'auto' };
      }
      readInputs(box);
      const errors = targetErrors(d);
      if (errors.length) throw new Error(errors[0]);
      return { targets_mode: 'manual', training_targets: d.training_targets, rest_targets: d.rest_targets, ...d.rest_targets };
    },
    message: `Targets saved. ${NEXT_PLAN}`,
  });
}

function editLikes(p) {
  const d = { liked_proteins: [...p.liked_proteins], diet_style: p.diet_style || 'none', liked_foods: [...p.liked_foods] };
  editor({
    title: 'Foods you enjoy', body: () => SECTIONS.likes(d), bind: (box, draw) => bindLikes(box, d, draw),
    collect: () => ({ liked_proteins: d.liked_proteins, diet_style: d.diet_style, liked_foods: d.liked_foods }),
    message: 'Saved. Avo puts these first in your next plan.',
  });
}

function editAvoid(p, names) {
  // Saved typed allergies come back as one removable chip per matched food.
  const d = { allergens: [...p.allergens], dislikes: [...p.dislikes], health_flags: [...p.health_flags],
    excluded_ingredients: [...p.excluded_ingredients],
    customAllergies: p.excluded_ingredients.map(id => ({ text: names[id] || id.replace(/_/g, ' '), ids: [id], names: [] })) };
  editor({
    title: 'Allergies & dislikes', body: () => SECTIONS.avoid(d), bind: (box, draw) => bindAvoid(box, d, draw),
    collect: () => ({ allergens: d.allergens, dislikes: d.dislikes, health_flags: d.health_flags, excluded_ingredients: d.excluded_ingredients }),
    message: `Saved. ${NEXT_PLAN}`,
  });
}

function editLimits(p) {
  const d = { budget: p.budget, max_minutes: p.max_minutes ?? null };
  const readBudget = box => { d.budget = parseFloat(box.querySelector('#budget').value); };
  editor({
    title: 'Practical limits',
    body: () => `<div class="ob-card"><label for="budget">Weekly grocery budget</label><div class="money">$ <input type="number" id="budget" value="${d.budget}" min="1" step="5" inputmode="decimal"></div>
        ${Number.isFinite(d.budget) && d.budget > 0 ? `<p class="small muted" style="margin:6px 0 0">≈ $${perDay(d.budget).toFixed(2)} a day</p>` : ''}</div>
      <div class="ob-card"><span class="flabel">Max cooking time</span><div class="chips" role="radiogroup" aria-label="Max cooking time">${[[15, '15 min'], [30, '30 min'], [45, '45 min'], [null, 'Any']].map(([v, l]) =>
        `<button type="button" class="chip ob-chip" role="radio" data-minutes="${v ?? ''}" aria-checked="${d.max_minutes === v}" aria-pressed="${d.max_minutes === v}">${l}</button>`).join('')}</div></div>`,
    bind: (box, draw) => {
      box.querySelectorAll('[data-minutes]').forEach(b => b.onclick = () => { readBudget(box); d.max_minutes = b.dataset.minutes ? +b.dataset.minutes : null; draw(); });
    },
    collect: box => {
      readBudget(box);
      if (!(d.budget >= 1)) throw new Error('Enter a weekly budget of at least $1.');
      return { budget: d.budget, max_minutes: d.max_minutes };
    },
    message: 'Saved. Your next plan uses these limits.',
  });
}

const MODE_NOTES = {
  demo: 'Sample profile, a planned week and a stocked kitchen. Log and change freely; Reset puts it back.',
  personal: 'Your own profile and kitchen. The first time, Avo asks a few setup questions.',
};

function modeSwitch(info) {
  if (!info || info.available.length < 2) return '';
  const opt = (key, label) => `<button type="button" class="${info.mode === key ? 'on' : ''}" data-mode="${key}" aria-pressed="${info.mode === key}">${label}</button>`;
  return `<p class="me-kicker" style="margin-top:4px">Data</p>
    <div class="mode-switch" role="group" aria-label="Which data to show">${opt('demo', '🧪 Demo data')}${opt('personal', '🙋 My data')}</div>
    <p class="small muted" id="mode-note">${MODE_NOTES[info.mode]} The other set is kept as it is.</p>
    ${info.mode === 'demo' ? '<button type="button" class="me-row" id="reset-demo"><span>↺ Reset demo data</span><span class="muted">Back to the sample week ›</span></button>' : ''}`;
}

async function switchMode(mode) {
  await api.setMode(mode);
  clearOnboarding();
  // Reload so no page keeps the other workspace's data in memory.
  location.replace('/mobile#/today');
  location.reload();
}

async function openSettings(state) {
  const demo = state.catalog?.shared_demo;
  let info = null;
  try { info = await api.mode(); } catch { /* the switch just doesn't show */ }
  openModal(`<div class="row-between me-mhead"><div><p class="me-kicker">Settings</p><h2>PantryPilot</h2></div>
      <button type="button" class="modal-x" data-close aria-label="Close">✕</button></div>
    ${modeSwitch(info)}
    <button type="button" class="me-row" id="redo"><span>🔁 Redo setup</span><span class="muted">Walk through the questions again ›</span></button>
    <div class="me-row"><span>📚 Recipe library</span><span class="muted">${state.catalog ? `${state.catalog.recipes.filter(r => r.source !== 'user').length} reviewed meals` : 'Reviewed meals'}</span></div>
    ${demo ? `<p class="small muted">Shared team demo: everyone sees these changes. Free hosting may reset saved records after inactivity or a restart.</p>
      <button type="button" class="pill block" id="sign-out">Sign out</button>` : ''}`,
  (modal, close) => {
    modal.querySelector('#redo').onclick = () => { close(); clearOnboarding(); location.hash = '#/welcome/1'; };
    modal.querySelectorAll('[data-mode]').forEach(b => b.onclick = async () => {
      if (b.dataset.mode === info.mode) return;
      modal.querySelectorAll('[data-mode]').forEach(x => { x.disabled = true; });
      b.textContent = 'Switching…';
      try { await switchMode(b.dataset.mode); } catch (e) { ctx.toastError(e); close(); }
    });
    const reset = modal.querySelector('#reset-demo');
    if (reset) reset.onclick = async () => {
      if (!confirm('Reset the demo? Logs, swaps and kitchen changes in the demo go back to the sample week. Your own data is not touched.')) return;
      reset.disabled = true; reset.querySelector('span').textContent = '↺ Resetting…';
      try { await api.resetDemo(); location.replace('/mobile#/today'); location.reload(); } catch (e) { ctx.toastError(e); close(); }
    };
    const out = modal.querySelector('#sign-out');
    if (out) out.onclick = async () => { try { await api.logout(); location.replace('/login'); } catch (e) { ctx.toastError(e); } };
  });
}

// Emoji for a typed liked food: its first catalog match, else a plate.
async function foodEmojis(foods, ingredients) {
  const custom = foods.filter(f => !CUISINES.some(([c]) => c === f));
  if (!custom.length) return {};
  let matches = {};
  try { matches = (await api.matchFoods(custom)).matches; } catch { return {}; }
  const out = {};
  for (const f of custom) {
    const id = matches[f]?.[0]?.ingredient_id;
    const emoji = id && foodInfo(id, ingredients[id]).emoji;
    if (emoji && emoji !== '🥫') out[f] = emoji;
  }
  return out;
}

// Background dish estimates: refresh the cards every 3 s while one is working, only while Me is open.
let draftTimer = null;
function watchDrafts(mine, p) {
  clearTimeout(draftTimer);
  const working = new Set((mine.drafts || []).filter(x => x.status === 'estimating').map(x => x.id));
  if (!working.size) return;
  draftTimer = setTimeout(async () => {
    if (!location.hash.startsWith('#/me')) return;
    try {
      const next = await api.dishes();
      const box = document.getElementById('dish-cards');
      if (!box) return;
      box.innerHTML = dishCards(next.dishes, p, next.drafts || []);
      for (const x of next.drafts || []) {
        if (working.has(x.id) && x.status === 'ready') ctx.toast(`${x.name}: numbers are ready to check.`);
        if (working.has(x.id) && x.status === 'failed') ctx.toast(`${x.name}: Avo couldn't finish. Tap it to retry.`, { error: true });
      }
      watchDrafts(next, p);
    } catch { /* try again on the next visit */ }
  }, 3000);
}

// ---------- render ----------
export async function renderMe(context) {
  ctx = context;
  const view = document.getElementById('view');
  const [res, state, mine] = await Promise.all([api.profile(), ctx.catalog(), api.dishes()]);
  const p = res.profile, suggested = res.suggested_targets;
  const names = Object.fromEntries(p.excluded_ingredients.map(id => [id, foodInfo(id, state.ingredients[id]).name]));
  const emojis = await foodEmojis(p.liked_foods, state.ingredients);

  view.innerHTML = `<header class="top me-top"><div><p class="kicker">Your profile</p><h1>Me</h1></div>
      <div class="me-tools"><div class="me-units" role="radiogroup" aria-label="Units">
        <button type="button" role="radio" data-units="us" aria-checked="${p.units !== 'metric'}">ft · lb</button>
        <button type="button" role="radio" data-units="metric" aria-checked="${p.units === 'metric'}">cm · kg</button></div>
        <button type="button" class="me-gear" id="settings" aria-label="Settings">⚙️</button></div></header>
    ${hero(p)}${targets(p, suggested)}${rhythm(p)}${likesAvoid(p, names, emojis)}${limits(p)}${dishes(mine.dishes, p, mine.drafts || [])}`;

  watchDrafts(mine, p);
  const run = async fn => { try { await fn(); } catch (e) { ctx.toastError(e); } };
  view.querySelectorAll('[data-units]').forEach(b => b.onclick = () => {
    if (b.dataset.units !== p.units) run(() => patch({ units: b.dataset.units }));
  });
  view.querySelector('#settings').onclick = () => openSettings(state);
  view.querySelectorAll('[data-day]').forEach(b => b.onclick = () => run(async () => {
    const day = +b.dataset.day;
    const on = p.training_days.includes(day);
    view.querySelectorAll('[data-day]').forEach(x => { x.disabled = true; });
    const training_days = (on ? p.training_days.filter(x => x !== day) : [...p.training_days, day]).sort((x, y) => x - y);
    await patch({ training_days }, `${DAY_LONG[day - 1]} is now a ${on ? 'rest' : 'training'} day.${p.targets_mode === 'auto' ? ' Targets updated.' : ''} ${NEXT_PLAN}`);
  }));
  const useAuto = view.querySelector('#use-auto');
  if (useAuto) useAuto.onclick = () => run(() => patch({ targets_mode: 'auto' }, `Switched to Auto targets. ${NEXT_PLAN}`));
  const editors = { about: () => editAbout(p), targets: () => editTargets(p, suggested), likes: () => editLikes(p),
    avoid: () => editAvoid(p, names), limits: () => editLimits(p) };
  view.querySelectorAll('[data-edit]').forEach(b => b.onclick = editors[b.dataset.edit]);
}
