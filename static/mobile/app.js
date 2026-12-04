// PantryPilot mobile app: hash router + page renderers.
// Rules: the backend computes every number that gets saved; the UI only rounds for display.
// Any change to the saved menu goes through proposal -> user confirms -> /approve.
import { api, ApiError } from './api.js';
import { avo, avoAvatar } from './avo.js';

const $view = document.getElementById('view');
const $nav = document.getElementById('nav');
const $overlay = document.getElementById('overlay');

const SLOTS = ['breakfast', 'lunch', 'dinner'];
const DAY_SHORT = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const DAY_LONG = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
const PORTIONS = [[1, 'Full'], [0.75, '3/4'], [0.5, '1/2'], [0.25, '1/4']];
const ALLERGENS = [['peanut', 'Peanut'], ['tree_nut', 'Tree nut'], ['milk', 'Milk'], ['egg', 'Egg'], ['wheat', 'Wheat'],
  ['soy', 'Soy'], ['fish', 'Fish'], ['shellfish', 'Shellfish'], ['sesame', 'Sesame']];

const state = {
  catalog: null, recipes: {}, ingredients: {}, policy: {},
  today: null,
  weekStart: null,
  chat: { id: null, version: 0, messages: [] },
};

// ---------- helpers ----------
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const num = (n, d = 0) => (n === null || n === undefined || Number.isNaN(+n)) ? '–'
  : (+n).toLocaleString('en-US', { maximumFractionDigits: d, minimumFractionDigits: 0 });
const money = n => `$${(+n || 0).toFixed(2)}`;
const portionLabel = p => (PORTIONS.find(([v]) => v === +p) || [0, `${p}×`])[1];
const servingsLabel = s => `${num(s, 2)} serving${+s === 1 ? '' : 's'}`;
const parseDate = iso => { const [y, m, d] = iso.split('-').map(Number); return new Date(y, m - 1, d); };
const isoDate = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const addDays = (iso, n) => { const d = parseDate(iso); d.setDate(d.getDate() + n); return isoDate(d); };
const shortDate = iso => parseDate(iso).toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
const longDate = iso => parseDate(iso).toLocaleDateString('en-US', { weekday: 'long', month: 'short', day: 'numeric' });
const mondayOf = iso => { const d = parseDate(iso); d.setDate(d.getDate() - ((d.getDay() + 6) % 7)); return isoDate(d); };
// Backend messages carry raw floats ("1405.2753 kcal"); show whole numbers.
const tidy = s => String(s ?? '').replace(/\d+\.\d+/g, n => Math.round(+n).toLocaleString('en-US'));
const cap = s => s.charAt(0).toUpperCase() + s.slice(1);

// Some reviewed recipes are bilingual ("中文 / English"); the English UI shows the English half.
function cleanTitle(title) {
  const t = String(title || '');
  if (t.includes(' / ')) return t.split(' / ').pop().trim();
  return t.replace(/的做法$/, '');
}
const recipeTitle = id => cleanTitle(state.recipes[id]?.title || id);

const ICONS = {
  breakfast: '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#B5731A" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>',
  lunch: '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#3F7D1C" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M3 12h18a9 9 0 0 1-18 0zM8 8c0-2 2-2 2-4M13 8c0-2 2-2 2-4"/></svg>',
  dinner: '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#5B4BA8" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/></svg>',
  check: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" aria-hidden="true"><path d="M5 12l5 5 9-10"/></svg>',
  ring: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" aria-hidden="true"><circle cx="12" cy="12" r="8"/></svg>',
  moon: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#4A4E7A" stroke-width="2.6" stroke-linecap="round" aria-hidden="true"><path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/></svg>',
  plus: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#B5731A" stroke-width="2.8" stroke-linecap="round" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>',
  lift: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M6 8v8M18 8v8M3 10v4M21 10v4M6 12h12"/></svg>',
  spark: '<svg class="spark" width="22" height="22" viewBox="-12 -12 24 24" aria-hidden="true"><path d="M0,-10 L3,-3 L10,0 L3,3 L0,10 L-3,3 L-10,0 L-3,-3 Z" fill="#F2C12E" stroke="#23400F" stroke-width="1.5" stroke-linejoin="round"/></svg>',
  back: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" aria-hidden="true"><path d="M15 5l-7 7 7 7"/></svg>',
  okSmall: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#3F7D1C" stroke-width="2.5" stroke-linecap="round" role="img" aria-label="On target"><path d="M5 12l5 5 9-10"/></svg>',
  badSmall: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#B8472E" stroke-width="2.5" stroke-linecap="round" role="img" aria-label="Needs changes"><path d="M12 7v6M12 17h.01"/><circle cx="12" cy="12" r="9"/></svg>',
};

function dayPill(type) {
  if (!type) return '';
  return type === 'training'
    ? `<span class="daypill">${ICONS.lift}Training day</span>`
    : `<span class="daypill rest">${ICONS.moon.replace('#4A4E7A', 'currentColor')}Rest day</span>`;
}

// ---------- toast / sheet / busy ----------
let toastTimer;
function toast(message, { action, onAction, error = false, ms = 4000 } = {}) {
  clearTimeout(toastTimer);
  document.querySelector('.toast')?.remove();
  const el = document.createElement('div');
  el.className = `toast${error ? ' error' : ''}`;
  el.setAttribute('role', 'status');
  el.innerHTML = `<span>${esc(message)}</span>${action ? `<button type="button">${esc(action)}</button>` : ''}`;
  if (action) el.querySelector('button').onclick = () => { el.remove(); onAction(); };
  document.body.appendChild(el);
  toastTimer = setTimeout(() => el.remove(), ms);
}
const toastError = e => toast(e instanceof ApiError ? e.message : 'Something went wrong.', { error: true, ms: 6000 });

function closeSheet() { $overlay.innerHTML = ''; }
function openSheet(html, bind) {
  document.querySelector('.toast')?.remove();
  $overlay.innerHTML = `<div class="sheet-backdrop"><div class="sheet" role="dialog" aria-modal="true">${html}</div></div>`;
  const backdrop = $overlay.firstElementChild;
  backdrop.addEventListener('click', e => { if (e.target === backdrop) closeSheet(); });
  bind?.($overlay.querySelector('.sheet'));
}
function busy(message, state = 'cooking') {
  openSheet(`<div class="center" style="padding:10px 0 4px">${avo(state, { width: 140 })}
    <p style="font-weight:800;font-size:16px;margin:10px 0 4px">${esc(message)}</p>
    <p class="muted small" style="margin:0">Hang tight — nothing is saved until you confirm.</p></div>`);
  $overlay.querySelector('.sheet-backdrop').onclick = null;
}

// ---------- catalog ----------
async function ensureCatalog() {
  if (state.catalog) return;
  const cat = await api.catalog();
  state.catalog = cat;
  for (const r of cat.recipes) state.recipes[r.id] = r;
  state.ingredients = cat.ingredients || {};
  state.policy = cat.meal_quality_policy?.recipes || {};
}

// ---------- proposals (shared by check-in, swap, servings, chat, week) ----------
function dayEntry(assessment, day) { return (assessment?.days || []).find(d => d.day === day); }

function changeLines(p) {
  return (p.changes || []).map(c => {
    const where = `${c.day ? DAY_SHORT[c.day - 1] + ' ' : ''}${cap(c.meal)}`;
    const from = `${recipeTitle(c.recipe_id)} × ${num(c.before, 2)}`;
    const to = c.new_recipe_id ? `${recipeTitle(c.new_recipe_id)} × ${num(c.after, 2)}` : `${recipeTitle(c.recipe_id)} × ${num(c.after, 2)}`;
    return `<div class="change"><span class="small muted" style="font-weight:800">${esc(where)}</span>
      <span class="from">${esc(from)}</span><span class="to">→ ${esc(to)}</span></div>`;
  }).join('');
}

function proposalBody(p) {
  const a = p.assessment || {};
  const passed = !!a.passed && p.replacement_found !== false;
  const day = p.changes?.[0]?.day;
  const entry = day ? dayEntry(a, day) : null;
  const totals = p.projected || entry;
  let impact = '';
  if (totals && entry) {
    impact = `<p class="small" style="margin:10px 0 0">After this change, ${day ? DAY_LONG[day - 1] : 'the day'} comes to
      <b>${num(totals.kcal)} kcal</b> and <b>${num(totals.protein_g)} g protein</b>
      <span class="muted">(target ${num(entry.kcal_min)}–${num(entry.kcal_max)} kcal, ${num(entry.protein_min)} g+)</span>.</p>`;
  } else if (!p.changes && a.days) {
    const bad = new Set((a.violations || []).filter(v => v.day).map(v => v.day));
    impact = `<p class="small" style="margin:10px 0 0">${7 - bad.size} of 7 days on target · groceries ${money(a.estimated_purchase_cost)}</p>`;
  }
  const reason = p.search?.reason && !passed ? `<p class="small muted" style="margin:8px 0 0">${esc(p.search.reason)}</p>` : '';
  const issues = (a.violations || []).slice(0, 4).map(v => `<li>${esc(tidy(v.message))}</li>`).join('');
  return `<div class="proposal">
    <span class="verdict ${passed ? 'ok' : 'bad'}">${passed ? ICONS.check + ' Checks passed' : 'Needs changes'}</span>
    ${p.changes?.length ? `<div style="margin-top:8px">${changeLines(p)}</div>`
      : (p.kind === 'day_adjust' && passed ? `<p class="small" style="margin:10px 0 0"><b>No meal changes needed.</b> Confirm to switch today to ${esc(p.day_type || 'the new')}-day targets.</p>` : '')}
    ${impact}${reason}
    ${!passed && issues ? `<div class="notice warn" style="margin:10px 0 0"><b>Why Avo can't save this yet</b><ul>${issues}</ul></div>` : ''}
  </div>`;
}

async function approveProposal(p) {
  try {
    await api.approve(p.id);
    return true;
  } catch (e) {
    if (e.conflict) toast('Your plan or logs changed since this was suggested. Refreshing — please try again.', { error: true, ms: 6000 });
    else toastError(e);
    return false;
  }
}

function showProposal(p, { title, intro, onDone } = {}) {
  const passed = !!p.assessment?.passed && p.replacement_found !== false;
  openSheet(`<div class="avo-head" style="margin-bottom:10px">${avoAvatar(44)}<div>
      <h2>${esc(title || 'Avo suggests a change')}</h2>
      <p class="muted small" style="margin:2px 0 0">${esc(intro || 'Nothing is saved until you confirm.')}</p></div></div>
    ${proposalBody(p)}
    <div class="actions">
      <button class="pill" data-act="no" type="button">${passed ? 'Not now' : 'Keep my menu'}</button>
      ${passed ? '<button class="pill primary" data-act="yes" type="button">Confirm &amp; save</button>' : ''}
    </div>`, sheet => {
    sheet.querySelector('[data-act=no]').onclick = () => { closeSheet(); onDone?.(false); };
    const yes = sheet.querySelector('[data-act=yes]');
    if (yes) yes.onclick = async () => {
      yes.disabled = true; yes.textContent = 'Saving…';
      const ok = await approveProposal(p);
      closeSheet();
      if (ok) toast('Saved. Your menu is updated.');
      onDone?.(ok);
    };
  });
}

// ---------- error / empty helpers ----------
function errorCard(e, retry) {
  $view.innerHTML = `<div class="empty" style="margin-top:60px">${avo('worried', { width: 110 })}
    <p><b>${esc(e instanceof ApiError ? e.message : 'Something went wrong.')}</b></p>
    <button class="pill primary" type="button" id="retry">Try again</button></div>`;
  document.getElementById('retry').onclick = retry;
}

// ================= TODAY =================
async function renderToday() {
  const t = await api.today();
  state.today = t;
  state.weekStart ||= t.week_start;
  const head = `<header class="top"><div><p class="kicker">${esc(longDate(t.date))}</p><h1>Today</h1></div>${dayPill(t.day_type)}</header>`;

  if (t.plan_status !== 'approved') {
    const copy = {
      none: ['No plan for this week yet', 'Plan your week first, then log meals and check in here.', 'Plan this week'],
      draft: ['Your week is drafted', "Review Avo's draft and confirm it to start logging.", 'Review draft'],
      undated: ['Your saved plan has no dates', 'Create a dated plan for this week so Avo knows what today is.', 'Plan this week'],
    }[t.plan_status] || ['No plan yet', '', 'Plan this week'];
    $view.innerHTML = `${head}<div class="pet"><div class="bubble down">${ICONS.spark}<p class="big">${esc(copy[0])}</p>
      <p class="note">${esc(copy[1])}</p></div><div class="pet-avo">${avo('happy', { width: 150 })}</div>
      <div class="choices"><a class="pill primary" href="#/week" style="text-decoration:none">${esc(copy[2])}</a></div></div>`;
    return;
  }

  const logged = t.meals.filter(m => m.log).length;
  const issues = [...(t.violations || []), ...(t.plan_violations || [])];
  let mood = t.day_type === 'rest' ? 'rest' : 'training';
  if (logged === t.meals.length && !issues.length) mood = 'happy';

  $view.innerHTML = `${head}${checkinSection(t, mood)}${nutritionCard(t)}
    ${issues.length ? `<div class="notice warn"><b>Heads up</b><ul>${issues.slice(0, 3).map(v => `<li>${esc(tidy(v.message))}</li>`).join('')}</ul></div>` : ''}
    <section class="card"><div class="row-between"><h2>Today's meals</h2><a href="#/week" class="small" style="font-weight:700;text-decoration:none">See week</a></div>
      <p class="sub">${t.editable ? 'Log what you ate. Tap a meal to change it or see the recipe.' : 'Logging is only open for today.'}</p>
      ${t.meals.map(m => mealRow(m, t)).join('')}</section>
    <section class="quick">
      <a href="#/avo"><span class="q-icon" style="background:var(--mint)"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#3F7D1C" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M4 5h16v11H9l-5 4z"/></svg></span><strong>Ask Avo</strong><span class="d">Swap a meal, check today</span></a>
      <a href="#/shop"><span class="q-icon" style="background:#FCEFD6"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#B5731A" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M3 4h2l2.5 11h11L21 7H6.5"/><circle cx="9" cy="19.5" r="1.5"/><circle cx="17" cy="19.5" r="1.5"/></svg></span><strong>Groceries</strong><span class="d">What to buy this week</span></a>
    </section>`;
  bindToday(t);
}

function checkinSection(t, mood) {
  const c = t.checkin;
  const training = t.day_type === 'training';
  let big, note, buttons = '';
  const options = training
    ? [['as_planned', `${ICONS.check}As planned`, true], ['rest', `${ICONS.moon}Rest day`, false]]
    : [['as_planned', `${ICONS.check}Resting`, true], ['extra', `${ICONS.plus}I trained`, false]];
  const choiceHtml = `<div class="choices" role="group" aria-label="Answer Avo">${options.map(([v, label, primary]) =>
    `<button class="pill${primary ? ' primary' : ''}" type="button" data-checkin="${v}">${label}</button>`).join('')}</div>`;
  if (c) {
    big = { as_planned: 'Got it — sticking to the plan.', rest: 'Rest day it is. Recover well!', extra: "You trained — let's fuel it!" }[c.result];
    note = t.day_type_source === 'checkin' ? `Targets now follow a ${t.day_type} day.` : `Today stays a ${t.day_type} day.`;
    if (t.editable) buttons = `<div class="choices"><button class="ghost" type="button" id="change-checkin">Change answer</button></div><div id="checkin-choices" hidden>${choiceHtml}</div>`;
  } else {
    big = training ? 'Still lifting today?' : 'Resting today?';
    note = training ? 'Your meals are set for a training day.' : 'Your meals are set for a rest day.';
    if (t.editable) buttons = choiceHtml;
  }
  return `<section class="pet" aria-label="Avo daily check-in">
    <div class="bubble down">${ICONS.spark}<p class="big">${esc(big)}</p><p class="note">${esc(note)}</p></div>
    <div class="pet-avo">${avo(mood, { width: mood === 'training' ? 176 : 130 })}</div>${buttons}</section>`;
}

function arc(fraction, color) {
  const pct = Math.max(0, Math.min(100, fraction * 100));
  if (pct <= 0) return '';
  return `<path d="M20,130 A110,110 0 0 1 240,130" fill="none" stroke="${color}" stroke-width="18" stroke-linecap="round" pathLength="100" stroke-dasharray="${pct.toFixed(1)} 100"/>`;
}

function macroCell(name, color, eaten, planned, target) {
  const scale = Math.max(target || 0, planned || 0, eaten || 0, 1);
  const label = target ? `${num(eaten)} / ${num(target)} g` : `${num(eaten)} g eaten`;
  const hint = target ? `${num(planned)} planned` : `${num(planned)} planned`;
  return `<div><p class="name">${name}</p>
    <div class="bar"><b style="width:${(planned / scale * 100).toFixed(1)}%;background:${color};opacity:.28"></b><b style="width:${(eaten / scale * 100).toFixed(1)}%;background:${color}"></b></div>
    <p class="num">${label}</p><p class="hint">${hint}</p></div>`;
}

function nutritionCard(t) {
  const tg = t.targets, e = t.eaten, p = t.projected || t.planned;
  const scale = Math.max(tg.kcal_max, p.kcal, e.kcal, 1);
  return `<section class="card" style="padding:18px 18px 20px" aria-label="Nutrition today">
    <div class="gauge"><svg width="250" height="138" viewBox="0 0 260 140" aria-hidden="true">
      <path d="M20,130 A110,110 0 0 1 240,130" fill="none" stroke="#ECE8DA" stroke-width="18" stroke-linecap="round"/>
      ${arc(p.kcal / scale, '#C9DFA1')}${arc(e.kcal / scale, '#3F7D1C')}</svg>
      <div class="readout"><p class="label">Eaten today</p><p class="value">${num(e.kcal)}</p>
      <p class="of">of ${num(tg.kcal_display)} kcal ${t.day_type ? t.day_type + '-day ' : ''}target</p></div></div>
    <div class="legend"><span><i style="background:#3F7D1C"></i>Eaten ${num(e.kcal)}</span>
      <span><i style="background:#C9DFA1"></i>Planned ${num(p.kcal)}</span>
      <span><i style="background:#ECE8DA"></i>Target ${num(tg.kcal_min)}–${num(tg.kcal_max)}</span></div>
    <div class="macros">${macroCell('Carbs', '#E0A23A', e.carbs_g, p.carbs_g)}${macroCell('Protein', '#3F7D1C', e.protein_g, p.protein_g, tg.protein_min)}${macroCell('Fat', '#8B5A2B', e.fat_g, p.fat_g)}</div>
  </section>`;
}

function mealRow(m, t) {
  const log = m.log;
  const swapped = log && log.recipe_id !== m.recipe_id;
  const title = swapped ? log.title : m.title;
  const facts = log
    ? `${portionLabel(log.portion)} of ${servingsLabel(log.planned_servings)} · ${num(log.eaten.kcal)} kcal · ${num(log.eaten.protein_g)} g protein`
    : `${servingsLabel(m.servings)} · ${num(m.planned.kcal)} kcal · ${num(m.planned.protein_g)} g protein`;
  const btn = !t.editable ? '' : log
    ? `<button class="log-btn done" type="button" data-open="${m.meal}" aria-label="${cap(m.meal)} logged: ${portionLabel(log.portion)}. Change">${ICONS.check}${portionLabel(log.portion)}</button>`
    : `<button class="log-btn" type="button" data-log="${m.meal}" aria-label="Log ${m.meal} as a full portion">${ICONS.ring}Log</button>`;
  return `<div class="meal${log ? ' logged' : ''}">
    <a class="meal-link" href="#/meal/${m.meal}"><span class="icon ${m.meal}">${ICONS[m.meal]}</span>
      <span style="min-width:0"><span class="slot">${cap(m.meal)}${log ? ' · eaten' : ''}</span>
      <span class="title">${esc(cleanTitle(title))}</span>${swapped ? '<span class="facts">Logged before the menu changed</span>' : ''}
      <span class="facts">${esc(facts)}</span></span></a>${btn}</div>`;
}

function bindToday(t) {
  $view.querySelectorAll('[data-checkin]').forEach(b => b.onclick = () => doCheckin(t, b.dataset.checkin));
  const change = document.getElementById('change-checkin');
  if (change) change.onclick = () => { change.parentElement.hidden = true; document.getElementById('checkin-choices').hidden = false; };
  $view.querySelectorAll('[data-open]').forEach(b => b.onclick = () => { location.hash = `#/meal/${b.dataset.open}`; });
  $view.querySelectorAll('[data-log]').forEach(b => b.onclick = async () => {
    b.disabled = true;
    const meal = b.dataset.log;
    try {
      await api.logMeal({ date: t.date, meal, portion: 1, plan_version: t.plan_version });
      await route();
      toast(`Logged ${meal} · full portion`, {
        action: 'Undo', ms: 5000, onAction: async () => {
          try { await api.undoMeal({ date: t.date, meal, plan_version: t.plan_version }); await route(); }
          catch (e) { toastError(e); }
        },
      });
    } catch (e) { toastError(e); if (e.conflict) route(); else b.disabled = false; }
  });
}

async function doCheckin(t, result) {
  $view.querySelectorAll('[data-checkin]').forEach(b => { b.disabled = true; });
  try {
    const r = await api.checkin({ date: t.date, plan_version: t.plan_version, result });
    await route();
    if (r.reason === 'review_adjustment' && r.proposal) {
      r.proposal.day_type = r.new_day_type;
      const passed = r.proposal.assessment?.passed;
      showProposal(r.proposal, {
        title: r.new_day_type === 'rest' ? 'Lighter meals for a rest day' : 'More fuel for training',
        intro: !passed ? (r.proposal.eaten?.kcal > 0
            ? "The meals you've already logged leave too little room to reach the new targets with today's remaining meals."
            : "Avo couldn't fit the new targets with today's remaining meals.")
          : r.proposal.changes?.length ? "Avo adjusted today's remaining meals for your new targets."
          : `Today's meals already fit a ${r.new_day_type} day.`,
        onDone: () => route(),
      });
    } else if (r.reason === 'all_meals_logged') {
      toast('Noted. All meals are logged, so there is nothing left to adjust.');
    } else {
      toast(`Noted. Your meals already fit a ${r.new_day_type} day.`);
    }
  } catch (e) { toastError(e); route(); }
}

// ================= MEAL DETAIL =================
async function renderMeal(slot) {
  await ensureCatalog();
  const t = await api.today();
  state.today = t;
  const m = t.meals?.find(x => x.meal === slot);
  if (!m) { location.hash = '#/today'; return; }
  const r = state.recipes[m.recipe_id] || {};
  const log = m.log;
  const rule = state.policy[m.recipe_id] || { min: 0.25, max: 4 };
  let portion = log ? log.portion : 1;
  let servings = m.servings;
  const allergens = (r.allergens || []).length ? `contains ${r.allergens.join(', ').replace(/_/g, ' ')}` : 'no listed allergens';

  const ingredients = (r.ingredients || []).map(i => {
    const ing = state.ingredients[i.ingredient_id] || {};
    return `<li>${esc(cleanTitle(ing.name || i.ingredient_id))} · ${num(i.quantity * m.servings, 2)} ${esc(i.unit)}</li>`;
  }).join('');
  const steps = (Array.isArray(r.instructions) ? r.instructions : [r.instructions]).filter(Boolean).map(s => `<li>${esc(s)}</li>`).join('');
  const source = r.source_url ? (() => { try { return new URL(r.source_url).hostname.replace(/^www\./, ''); } catch { return 'source'; } })() : '';

  const draw = () => {
    const preview = { kcal: m.planned.kcal * portion, protein_g: m.planned.protein_g * portion };
    const sameAsLog = log && log.portion === portion;
    $view.innerHTML = `<header class="top"><div><button class="back" type="button" id="back">${ICONS.back}Today</button>
        <p class="kicker" style="margin-top:6px">${esc(longDate(t.date))}${t.day_type ? ' · ' + cap(t.day_type) + ' day' : ''}</p></div></header>
      <section class="card"><span class="slot small muted" style="font-weight:800">${cap(slot)}</span>
        <h2 style="font-size:22px;margin-top:2px">${esc(cleanTitle(m.title))}</h2>
        <p class="sub" style="margin-bottom:0">Planned ${servingsLabel(m.servings)} · ${esc(allergens)}${r.minutes ? ` · ${r.minutes} min` : ''}</p>
        <div class="stats"><div><b>${num(m.planned.kcal)}</b><span>kcal</span></div><div><b>${num(m.planned.protein_g)} g</b><span>protein</span></div>
          <div><b>${num(m.planned.carbs_g)} g</b><span>carbs</span></div><div><b>${num(m.planned.fat_g)} g</b><span>fat</span></div></div></section>
      ${t.editable ? `<section class="card"><h2>How much did you eat?</h2><p class="sub">Of the planned ${servingsLabel(log ? log.planned_servings : m.servings)}</p>
        <div class="portions" role="radiogroup" aria-label="Portion eaten">${PORTIONS.map(([v, l]) =>
          `<button type="button" role="radio" aria-pressed="${v === portion}" aria-checked="${v === portion}" data-portion="${v}">${l}</button>`).join('')}</div>
        <p class="small muted center" style="margin:12px 0">${log ? `Logged ${portionLabel(log.portion)} · ${num(log.eaten.kcal)} kcal so far` : `Adds about ${num(preview.kcal)} kcal and ${num(preview.protein_g)} g protein to today`}</p>
        <button class="pill primary block" type="button" id="log" ${sameAsLog ? 'disabled' : ''}>${sameAsLog ? `${ICONS.check}Logged ${portionLabel(portion)}` : `Log ${portionLabel(portion)} portion`}</button>
        ${log ? '<p class="center" style="margin:10px 0 0"><button class="ghost" type="button" id="unlog" style="color:var(--coral)">Remove log</button></p>' : '<p class="small muted center" style="margin:10px 0 0">Not eaten yet</p>'}
      </section>` : ''}
      ${t.editable && !log ? `<section class="card"><h2>Change this meal</h2>
        <div class="row-between" style="margin-top:12px"><span style="font-weight:700">Planned servings</span>
          <div class="stepper"><button type="button" id="minus" aria-label="Fewer servings">−</button><output id="serv">${num(servings, 2)}</output><button type="button" id="plus" aria-label="More servings">+</button></div></div>
        <p class="small muted" style="margin:8px 0 12px">Reviewed range ${num(rule.min, 2)}–${num(rule.max, 2)}. Avo re-checks today's targets before saving.</p>
        <button class="pill block" type="button" id="check-serv" ${servings === m.servings ? 'disabled' : ''}>Check this change</button>
        <button class="pill primary block" type="button" id="swap" style="margin-top:10px">Swap this meal with Avo</button></section>` : ''}
      <section class="card"><h2>Recipe</h2><p class="sub">For ${servingsLabel(m.servings)}</p><ul class="list">${ingredients}</ul>
        ${steps ? `<h2 style="margin-top:14px;font-size:16px">Steps</h2><ol class="list">${steps}</ol>` : ''}
        <p class="small muted" style="margin:12px 0 0">${source ? `Source: <a href="${esc(r.source_url)}" target="_blank" rel="noopener">${esc(source)}</a> · ` : ''}nutrition from source labels and USDA estimates, not lab-measured.</p></section>`;
    bind();
  };

  const bind = () => {
    document.getElementById('back').onclick = () => { location.hash = '#/today'; };
    $view.querySelectorAll('[data-portion]').forEach(b => b.onclick = () => { portion = +b.dataset.portion; draw(); });
    const logBtn = document.getElementById('log');
    if (logBtn) logBtn.onclick = async () => {
      logBtn.disabled = true;
      try {
        await api.logMeal({ date: t.date, meal: slot, portion, plan_version: t.plan_version });
        toast(`Logged ${slot} · ${portionLabel(portion)}`);
        location.hash = '#/today';
      } catch (e) { toastError(e); logBtn.disabled = false; }
    };
    const unlog = document.getElementById('unlog');
    if (unlog) unlog.onclick = async () => {
      try { await api.undoMeal({ date: t.date, meal: slot, plan_version: t.plan_version }); toast(`Removed ${slot} log`); renderMeal(slot); }
      catch (e) { toastError(e); }
    };
    const step = d => { servings = Math.min(rule.max, Math.max(rule.min, Math.round((servings + d) * 4) / 4)); draw(); };
    const minus = document.getElementById('minus'); if (minus) minus.onclick = () => step(-0.25);
    const plus = document.getElementById('plus'); if (plus) plus.onclick = () => step(0.25);
    const check = document.getElementById('check-serv');
    if (check) check.onclick = () => proposeServings(t, m, servings);
    const swap = document.getElementById('swap');
    if (swap) swap.onclick = async () => {
      busy('Avo is looking for a swap…');
      try {
        const p = await api.replaceMeal({ date: t.date, meal: slot, plan_version: t.plan_version });
        showProposal(p, {
          title: p.replacement_found ? `New ${slot} idea` : 'No swap found',
          intro: p.replacement_found ? 'Picked from reviewed recipes and re-checked against your targets.' : 'Your saved menu is unchanged.',
          onDone: ok => { if (ok) location.hash = '#/today'; },
        });
      } catch (e) { closeSheet(); toastError(e); }
    };
  };
  draw();
}

// Changing servings: rebuild this week's menu with one meal resized, then check it as a manual proposal.
async function proposeServings(t, m, servings) {
  busy('Avo is re-checking today…', 'happy');
  try {
    const week = await api.week(t.week_start);
    const plan = week.plan;
    if (!plan) throw new ApiError(409, 'No approved plan for this week.');
    const meals = plan.meals.map(x => (x.day === t.day && x.meal === m.meal) ? { ...x, servings } : x);
    const p = await api.manualPlan({ profile: plan.profile, meals, week_start: plan.week_start, day_types: plan.day_types || undefined });
    p.changes = [{ day: t.day, meal: m.meal, recipe_id: m.recipe_id, before: m.servings, after: servings }];
    showProposal(p, { title: `Resize ${m.meal}`, onDone: ok => { if (ok) location.hash = '#/today'; } });
  } catch (e) { closeSheet(); toastError(e); }
}

// ================= WEEK =================
async function renderWeek() {
  await ensureCatalog();
  if (!state.weekStart) state.weekStart = (state.today?.week_start) || mondayOf(isoDate(new Date()));
  const ws = state.weekStart;
  const todayIso = state.today?.date || isoDate(new Date());
  const res = await api.week(ws);
  let plan = res.plan, draft = null;
  if (res.status === 'draft' && res.draft_id) draft = await api.proposal(res.draft_id);
  const shown = plan || draft;
  const label = `${shortDate(ws)} – ${shortDate(addDays(ws, 6))}`;
  const statusWord = plan ? 'saved' : draft ? 'draft' : 'no plan';

  const head = `<header class="top"><div><p class="kicker">${esc(label)} · ${statusWord}</p><h1>This week</h1></div>
    <div class="weeknav"><button type="button" id="prev" aria-label="Previous week">‹</button><button type="button" id="next" aria-label="Next week">›</button></div></header>`;

  if (!shown) {
    $view.innerHTML = `${head}<div class="empty">${avo('cooking', { width: 150 })}
      <p><b>No plan for this week.</b><br>Avo picks 21 meals from reviewed recipes, checks your targets and budget, then asks you to confirm.</p>
      <button class="pill primary" type="button" id="gen">Plan this week with Avo</button>
      <p class="small">Uses your targets from <a href="#/me">Me</a>.</p></div>`;
    bindWeekNav();
    document.getElementById('gen').onclick = () => generateWeek(ws);
    return;
  }

  const a = shown.assessment || {};
  const badDays = new Map();
  for (const v of a.violations || []) if (v.day) { if (!badDays.has(v.day)) badDays.set(v.day, v.message); }
  const okCount = 7 - badDays.size;
  const otherIssues = (a.violations || []).filter(v => !v.day);
  const mood = badDays.size || otherIssues.length ? 'worried' : 'happy';
  const firstBad = [...badDays.values()][0] || otherIssues[0]?.message;
  const budget = shown.profile?.budget;

  const daysStrip = Array.from({ length: 7 }, (_, i) => {
    const iso = addDays(ws, i);
    return `<button type="button" class="${iso === todayIso ? 'today' : ''}${badDays.has(i + 1) ? ' bad' : ''}" data-jump="${i + 1}">${DAY_SHORT[i]}<b>${parseDate(iso).getDate()}</b></button>`;
  }).join('');

  const rows = Array.from({ length: 7 }, (_, i) => {
    const day = i + 1;
    const d = dayEntry(a, day) || {};
    const meals = (shown.meals || []).filter(x => x.day === day).sort((x, y) => SLOTS.indexOf(x.meal) - SLOTS.indexOf(y.meal));
    const bad = badDays.has(day);
    return `<div class="dayrow" id="day-${day}"><button type="button" data-toggle="${day}" aria-expanded="false">
      <span class="dname">${DAY_SHORT[i]}</span>${d.day_type ? `<span class="tag${d.day_type === 'rest' ? ' rest' : ''}">${d.day_type === 'rest' ? 'Rest' : 'Train'}</span>` : ''}
      <span class="dval${bad ? ' bad' : ''}">${num(d.kcal)} / ${num(d.kcal_min)}–${num(d.kcal_max)} kcal<br><span class="small muted">${num(d.protein_g)} / ${num(d.protein_min)} g protein</span></span>
      ${bad ? ICONS.badSmall : ICONS.okSmall}</button>
      <div class="daymeals" hidden>${meals.map(x => `<p><b>${cap(x.meal)}</b> · ${esc(recipeTitle(x.recipe_id))} × ${num(x.servings, 2)}</p>`).join('')}
      ${bad ? `<p style="color:var(--coral)">${esc(tidy(badDays.get(day)))}</p>` : ''}</div></div>`;
  }).join('');

  const trace = shown.trace || [];
  const toolUsed = trace.some(x => x.tool_event || x.weekly_tool_event);
  const how = trace.length ? `<section class="card"><h2>How Avo built this plan</h2><ol class="steps">
      <li><span class="n">1</span><span>Picked 21 meals from ${(shown.candidate_ids || []).length || 'the'} reviewed recipes that fit your allergens and cooking time.</span></li>
      <li><span class="n">2</span><span>${trace.length} draft${trace.length > 1 ? 's' : ''} checked by the nutrition and budget tools${toolUsed ? '; the portion tool resized meals to close gaps' : ''}.</span></li>
      <li><span class="n${mood === 'worried' ? ' bad' : ''}">${mood === 'worried' ? '!' : '3'}</span><span>${mood === 'worried' ? "Some targets are still unmet. Avo won't lower your targets without asking." : (plan ? 'Every day passed, and you confirmed this plan.' : 'Every day passed. Nothing is saved until you confirm.')}</span></li></ol></section>` : '';

  $view.innerHTML = `${head}<div class="days" role="list">${daysStrip}</div>
    <div class="week-pet">${avo(mood, { width: 86 })}<div class="bubble left"><p class="big" style="font-size:17px">${okCount} of 7 days on target</p>
      <p class="note">${esc(tidy(firstBad) || (draft ? 'Looks good. Confirm to save this week.' : 'Nice work — your week is set.'))}</p></div></div>
    <a class="card" href="#/shop" style="display:block;text-decoration:none;color:inherit"><div class="row-between"><h2 style="font-size:16px">Groceries to buy</h2>
      <span style="font-weight:800">${money(a.estimated_purchase_cost)}${budget ? ` <span class="muted small">of ${money(budget)}</span>` : ''}</span></div>
      <p class="sub" style="margin-bottom:0">After using your pantry · scenario prices, not store totals ›</p></a>
    <section class="card">${rows}</section>${how}
    ${draft ? `<div style="margin:16px">${draft.assessment?.passed
      ? '<button class="pill primary block" type="button" id="confirm">Confirm &amp; save plan</button>'
      : '<div class="notice warn" style="margin:0 0 10px">Avo couldn\'t meet every target with the current recipes. Try regenerating or adjust targets in Me.</div>'}
      <button class="pill block" type="button" id="regen" style="margin-top:10px">Regenerate</button></div>` : ''}`;

  bindWeekNav();
  $view.querySelectorAll('[data-toggle]').forEach(b => b.onclick = () => {
    const panel = b.nextElementSibling; panel.hidden = !panel.hidden; b.setAttribute('aria-expanded', String(!panel.hidden));
  });
  $view.querySelectorAll('[data-jump]').forEach(b => b.onclick = () => {
    const row = document.getElementById(`day-${b.dataset.jump}`);
    row.querySelector('.daymeals').hidden = false; row.scrollIntoView({ behavior: 'smooth', block: 'center' });
  });
  const confirm = document.getElementById('confirm');
  if (confirm) confirm.onclick = async () => {
    confirm.disabled = true;
    if (await approveProposal(draft)) { toast('Week saved. Start logging on Today.'); state.today = null; }
    route();
  };
  const regen = document.getElementById('regen');
  if (regen) regen.onclick = () => generateWeek(ws);
}

function bindWeekNav() {
  document.getElementById('prev').onclick = () => { state.weekStart = addDays(state.weekStart, -7); route(); };
  document.getElementById('next').onclick = () => { state.weekStart = addDays(state.weekStart, 7); route(); };
}

async function generateWeek(ws) {
  busy('Avo is planning your week… this can take a minute or two.');
  try {
    const { profile, source } = await api.profile();
    const p = await api.generatePlan({ profile, week_start: ws });
    closeSheet();
    if (source !== 'saved') toast('Planned with default targets. Set yours in Me for a better fit.', { ms: 6000 });
    route();
    return p;
  } catch (e) {
    closeSheet();
    if (e.modelDown) toast("Avo's planning model is unavailable right now. Try again in a moment.", { error: true, ms: 7000 });
    else toastError(e);
  }
}

// ================= SHOP =================
async function renderShop() {
  if (!state.weekStart) state.weekStart = state.today?.week_start || mondayOf(isoDate(new Date()));
  const res = await api.week(state.weekStart);
  const plan = res.plan;
  const head = `<header class="top"><div><p class="kicker">${esc(shortDate(state.weekStart))} – ${esc(shortDate(addDays(state.weekStart, 6)))}</p><h1>Groceries</h1></div></header>`;
  if (!plan) {
    $view.innerHTML = `${head}<div class="empty">${avo('happy', { width: 120 })}<p>Save a plan for this week and your grocery list shows up here.</p>
      <a class="pill primary" href="#/week" style="text-decoration:none">Go to week</a></div>`;
    return;
  }
  const a = plan.assessment || {};
  const items = (a.groceries || []).filter(g => g.to_buy > 0).sort((x, y) => y.estimated_cost - x.estimated_cost);
  const fromPantry = (a.groceries || []).filter(g => g.pantry_used > 0).length;
  const budget = plan.profile?.budget;
  const over = budget && a.estimated_purchase_cost > budget;
  $view.innerHTML = `${head}
    <section class="card"><div class="row-between"><div><p class="small muted" style="margin:0;font-weight:700">Estimated total</p>
      <p style="margin:2px 0 0;font-size:30px;font-weight:800;${over ? 'color:var(--coral)' : ''}">${money(a.estimated_purchase_cost)}</p></div>
      ${budget ? `<span class="verdict ${over ? 'bad' : 'ok'}">${over ? 'Over' : 'Within'} ${money(budget)} budget</span>` : ''}</div>
      <p class="sub" style="margin-bottom:0">${items.length} items to buy${fromPantry ? ` · ${fromPantry} covered by your pantry` : ''}. ${esc(a.budget_basis || '')}</p></section>
    <section class="card">${items.map(g => `<div class="grocery"><div><b>${esc(cleanTitle(g.name))}</b><div class="amt">${num(g.to_buy, 2)} ${esc(g.unit)}${g.pantry_used ? ` · ${num(g.pantry_used, 2)} from pantry` : ''}</div></div>
      <span style="font-weight:800">${money(g.estimated_cost)}</span></div>`).join('') || '<p class="muted">Everything is covered by your pantry.</p>'}</section>
    <p class="small muted" style="margin:12px 20px">Prices are classroom scenario prices or your own quotes, not live store prices. Manage pantry items in the <a href="/">desktop planner</a>.</p>`;
}

// ================= ME =================
async function renderMe() {
  const res = await api.profile();
  const draft = structuredClone(res.profile);
  const base = { kcal_min: draft.kcal_min, kcal_max: draft.kcal_max, protein_min: draft.protein_min };
  draft.training_targets ||= { ...base };
  draft.rest_targets ||= { ...base };
  let version = res.version;

  const targetBox = (key, title) => `<div class="target"><h3>${title}</h3>
    <label for="${key}-min">Min kcal</label><input type="number" id="${key}-min" data-t="${key}.kcal_min" value="${draft[key].kcal_min}" min="500" max="5000" step="50">
    <label for="${key}-max">Max kcal</label><input type="number" id="${key}-max" data-t="${key}.kcal_max" value="${draft[key].kcal_max}" min="500" max="6000" step="50">
    <label for="${key}-p">Min protein (g)</label><input type="number" id="${key}-p" data-t="${key}.protein_min" value="${draft[key].protein_min}" min="0" max="300" step="5"></div>`;

  $view.innerHTML = `<header class="top"><div><p class="kicker">Plan settings</p><h1>Me</h1></div>${avo('happy', { width: 62 })}</header>
    ${res.source !== 'saved' ? '<div class="notice info">These are starting values. Review and save them so Avo plans with your own targets.</div>' : ''}
    <section class="card"><div class="field" style="margin-top:0"><span class="flabel">Training days</span>
      <div class="chips days7" role="group" aria-label="Training days">${DAY_SHORT.map((d, i) =>
        `<button type="button" class="chip circle" data-day="${i + 1}" aria-pressed="${draft.training_days.includes(i + 1)}" aria-label="${DAY_LONG[i]}">${d[0]}</button>`).join('')}</div></div>
      <div class="field"><span class="flabel">Daily targets</span><div class="targets">${targetBox('training_targets', 'Training day')}${targetBox('rest_targets', 'Rest day')}</div>
      <p class="small muted" style="margin:8px 0 0">You set these. Avo only plans with targets you've confirmed and never changes them on its own.</p></div></section>
    <section class="card"><div class="field" style="margin-top:0"><label for="budget">Weekly grocery budget</label>
      <div class="money">$ <input type="number" id="budget" value="${draft.budget}" min="1" step="5"></div></div>
      <div class="field"><span class="flabel">Max cooking time</span><div class="chips" role="radiogroup">${[[15, '15 min'], [30, '30 min'], [45, '45 min'], [null, 'Any']].map(([v, l]) =>
        `<button type="button" class="chip" role="radio" data-minutes="${v ?? ''}" aria-pressed="${(draft.max_minutes ?? null) === v}">${l}</button>`).join('')}</div></div>
      <div class="field"><span class="flabel">Allergies to avoid</span><p class="small muted" style="margin:-4px 0 8px">Avo never plans a meal containing these.</p>
        <div class="chips">${ALLERGENS.map(([v, l]) => `<button type="button" class="chip danger" data-allergen="${v}" aria-pressed="${draft.allergens.includes(v)}">${l}</button>`).join('')}</div></div></section>
    <div style="margin:16px"><button class="pill primary block" type="button" id="save">Save settings</button>
      <p class="small muted center" style="margin:10px 0 0">Saving doesn't change this week's saved menu. New targets apply to your next plan.</p></div>
    <section class="card"><a href="/" class="row-between" style="text-decoration:none;color:inherit"><span style="font-weight:800">Pantry &amp; fridge photo</span><span class="muted">Desktop planner ›</span></a>
      <div class="row-between" style="margin-top:12px"><span style="font-weight:800">Recipe library</span><span class="muted">${state.catalog ? state.catalog.recipes.length + ' reviewed meals' : 'Reviewed meals'}</span></div></section>`;

  $view.querySelectorAll('[data-day]').forEach(b => b.onclick = () => {
    const d = +b.dataset.day; const on = draft.training_days.includes(d);
    draft.training_days = on ? draft.training_days.filter(x => x !== d) : [...draft.training_days, d].sort();
    b.setAttribute('aria-pressed', String(!on));
  });
  $view.querySelectorAll('[data-minutes]').forEach(b => b.onclick = () => {
    draft.max_minutes = b.dataset.minutes ? +b.dataset.minutes : null;
    $view.querySelectorAll('[data-minutes]').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
  });
  $view.querySelectorAll('[data-allergen]').forEach(b => b.onclick = () => {
    const v = b.dataset.allergen; const on = draft.allergens.includes(v);
    draft.allergens = on ? draft.allergens.filter(x => x !== v) : [...draft.allergens, v];
    b.setAttribute('aria-pressed', String(!on));
  });
  document.getElementById('save').onclick = async e => {
    const btn = e.currentTarget;
    $view.querySelectorAll('[data-t]').forEach(input => { const [k, f] = input.dataset.t.split('.'); draft[k][f] = +input.value; });
    draft.budget = +document.getElementById('budget').value;
    btn.disabled = true; btn.textContent = 'Saving…';
    try {
      const saved = await api.saveProfile({ version, profile: draft });
      version = saved.version;
      toast('Saved. New targets apply to your next plan.');
    } catch (err) {
      if (err.conflict) { toast('Settings changed elsewhere. Reloaded the latest — please re-apply your edits.', { error: true, ms: 6000 }); renderMe(); return; }
      toastError(err);
    }
    btn.disabled = false; btn.textContent = 'Save settings';
  };
}

// ================= ASK AVO =================
function storedChatId() { try { return localStorage.getItem('pp-chat-id'); } catch { return null; } }
function storeChatId(id) { try { localStorage.setItem('pp-chat-id', id); } catch { /* storage unavailable */ } }

async function renderAvo() {
  await ensureCatalog();
  const c = state.chat;
  if (!c.messages.length) {
    const id = storedChatId();
    if (id) {
      try {
        const h = await api.chatHistory(id);
        c.id = h.conversation_id; c.version = h.version;
        c.messages = (h.messages || []).map(m => ({ who: m.role === 'user' ? 'me' : 'avo', text: m.content }));
      } catch { /* expired or missing conversation: start fresh */ }
    }
  }
  $view.innerHTML = `<header class="top"><div class="avo-head">${avoAvatar(48)}<div><p class="kicker">Your meal sidekick</p><h1 style="font-size:24px">Ask Avo</h1></div></div></header>
    <div class="chat" id="chat"></div>
    <form class="chat-input" id="chat-form"><input id="chat-text" autocomplete="off" placeholder="Ask about today's meals or a swap…" aria-label="Message Avo" maxlength="1200">
      <button class="pill primary" type="submit">Send</button></form>`;
  drawChat();
  document.getElementById('chat-form').onsubmit = e => { e.preventDefault(); const i = document.getElementById('chat-text'); if (i.value.trim()) sendChat(i.value.trim()); i.value = ''; };
}

function drawChat() {
  const box = document.getElementById('chat');
  if (!box) return;
  const c = state.chat;
  const intro = `<div class="msg">${avoAvatar(32)}<div class="text">Hi! I can show what's on your menu or swap one meal for a verified alternative. Every swap is re-checked against your targets, and nothing is saved until you confirm.</div></div>`;
  box.innerHTML = intro + c.messages.map((m, i) => {
    if (m.who === 'me') return `<div class="msg me"><div class="text">${esc(m.text)}</div></div>`;
    return `<div class="msg${m.error ? ' err' : ''}">${avoAvatar(32)}<div style="min-width:0;flex:1"><div class="text">${esc(m.text)}</div>
      ${m.summary ? summaryCard(m.summary) : ''}${m.proposal ? `<div style="margin-top:8px">${proposalBody(m.proposal)}
        ${m.proposal.assessment?.passed && m.proposal.replacement_found !== false && !m.done ? `<div class="actions"><button class="pill" type="button" data-skip="${i}">Not now</button><button class="pill primary" type="button" data-approve="${i}">Confirm &amp; save</button></div>` : ''}
        ${m.done ? `<p class="small muted" style="margin:6px 0 0">${esc(m.done)}</p>` : ''}</div>` : ''}</div></div>`;
  }).join('') + (c.pending ? `<div class="msg">${avoAvatar(32)}<div class="text muted">Avo is thinking…</div></div>` : '')
    + (!c.messages.length ? `<div class="suggest">${["What's on my menu today?", 'Swap my dinner', "Swap tomorrow's lunch"].map(s => `<button class="chip" type="button" data-suggest="${esc(s)}">${esc(s)}</button>`).join('')}</div>` : '');
  box.querySelectorAll('[data-suggest]').forEach(b => b.onclick = () => sendChat(b.dataset.suggest));
  box.querySelectorAll('[data-approve]').forEach(b => b.onclick = async () => {
    const m = c.messages[+b.dataset.approve]; b.disabled = true;
    m.done = (await approveProposal(m.proposal)) ? 'Saved to your menu.' : 'Not saved.';
    drawChat();
  });
  box.querySelectorAll('[data-skip]').forEach(b => b.onclick = () => { c.messages[+b.dataset.skip].done = 'Kept your current menu.'; drawChat(); });
  window.scrollTo({ top: document.body.scrollHeight, behavior: 'smooth' });
}

function summaryCard(ctx) {
  if (!ctx?.meals?.length) return '';
  return `<div class="proposal" style="margin-top:8px"><p class="small muted" style="margin:0 0 4px;font-weight:800">${esc(longDate(ctx.date))}</p>
    ${ctx.meals.map(m => `<div class="change"><span class="small muted" style="font-weight:800">${cap(m.meal)}${m.log ? ' · eaten ' + portionLabel(m.log.portion) : ''}</span>
      <span class="to">${esc(cleanTitle(m.title))} × ${num(m.servings, 2)}</span><span class="small muted">${num(m.planned.kcal)} kcal · ${num(m.planned.protein_g)} g protein</span></div>`).join('')}</div>`;
}

async function sendChat(text) {
  const c = state.chat;
  if (c.pending) return;
  c.messages.push({ who: 'me', text });
  c.pending = true; drawChat();
  try {
    const r = await api.chat({ text, version: c.version, conversation_id: c.id || undefined });
    c.id = r.conversation_id; c.version = r.version; storeChatId(r.conversation_id);
    c.messages.push({ who: 'avo', text: r.text, proposal: r.proposal, summary: r.action === 'summary' ? r.context : null });
  } catch (e) {
    let msg = e instanceof ApiError ? e.message : 'Something went wrong.';
    if (e.modelDown) msg = "My language model is busy or unavailable right now, so I couldn't read that. Try again in a moment — or open a meal on Today and tap “Swap this meal”, which works without me.";
    if (e.conflict && c.id) { try { const h = await api.chatHistory(c.id); c.version = h.version; } catch { /* ignore */ } msg += ' Please send it again.'; }
    c.messages.push({ who: 'avo', text: msg, error: true });
  }
  c.pending = false; drawChat();
}

// ================= router + nav =================
const NAV = [
  ['today', 'Today', '<path d="M3 11l9-7 9 7v9H3z"/>'],
  ['week', 'Week', '<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M3 10h18M8 3v4M16 3v4"/>'],
  null,
  ['shop', 'Shop', '<path d="M3 4h2l2.5 11h11L21 7H6.5"/><circle cx="9" cy="19.5" r="1.5"/><circle cx="17" cy="19.5" r="1.5"/>'],
  ['me', 'Me', '<circle cx="12" cy="8" r="4"/><path d="M4 21c1-4 4-6 8-6s7 2 8 6"/>'],
];
function drawNav(active) {
  $nav.innerHTML = NAV.map(item => item
    ? `<a href="#/${item[0]}" ${item[0] === active ? 'aria-current="page"' : ''}><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">${item[2]}</svg>${item[1]}</a>`
    : '<button class="plus" type="button" id="plus" aria-label="Quick actions" aria-haspopup="true"><svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg></button>').join('');
  document.getElementById('plus').onclick = () => {
    if (document.querySelector('.menu')) { document.querySelector('.menu').remove(); return; }
    const menu = document.createElement('div');
    menu.className = 'menu';
    menu.innerHTML = '<a href="#/avo">Ask Avo</a><a href="#/today">Check in &amp; log a meal</a><a href="#/week">Plan this week</a><a href="/">Scan fridge (desktop)</a>';
    menu.onclick = () => menu.remove();
    document.body.appendChild(menu);
  };
}

const ROUTES = { today: renderToday, week: renderWeek, shop: renderShop, me: renderMe, avo: renderAvo, meal: renderMeal };
async function route() {
  document.querySelector('.menu')?.remove();
  const [name = 'today', arg] = location.hash.replace(/^#\/?/, '').split('/');
  const page = ROUTES[name] ? name : 'today';
  drawNav(page === 'meal' ? 'today' : page === 'avo' ? '' : page);
  try { await ROUTES[page](arg); }
  catch (e) { console.error(e); errorCard(e, route); }
}
window.addEventListener('hashchange', () => { closeSheet(); route().then(() => window.scrollTo(0, 0)); });
ensureCatalog().catch(() => { /* pages that need it retry */ }).finally(route);
