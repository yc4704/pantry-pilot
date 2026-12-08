// PantryPilot mobile app: hash router + page renderers.
// Rules: the backend computes every number that gets saved; the UI only rounds for display.
// Any change to the saved menu goes through proposal -> user confirms -> /approve.
import { api, ApiError } from './api.js';
import { avo, avoAvatar } from './avo.js';
import { renderWelcome } from './onboarding.js';
import { renderMe as renderProfile } from './me.js';
import { renderDish as renderDishPage } from './dishes.js';
import { openOtherSheet, setOtherFoodDeps } from './otherfood.js';
import { kcalText, amountText, offPlanSummary, segmentDash, draftHtml, saveBody, OFFPLAN_COLOR } from './extras.js';
import { FILTERS, GROUP_TITLES, PAGE, initialOpen, defaultPick, recipeEmoji, cardHtml, footerHtml } from './change.js';
import {
  foodInfo, foodName, isSpice, formatAmount, ingredientAmount, stepFor, basketLevel, mergePantry, subtractPantry, replacePantryQuantity, mergeOther, otherAmount, otherKcalText, OTHER_UNITS,
  splitSteps, stepParts, stepEmoji, ingredientKeywords, uniqueLabels, ZONES, SECTIONS, displayRecipeTitle,
} from './food.js';

const $view = document.getElementById('view');
const $nav = document.getElementById('nav');
const $overlay = document.getElementById('overlay');

const SLOTS = ['breakfast', 'lunch', 'dinner'];
const DAY_SHORT = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const DAY_LONG = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
const PORTIONS = [[1, 'Full'], [0.75, '3/4'], [0.5, '1/2'], [0.25, '1/4']];
// Ate more than planned (stage 5d follow-up): logged as the real amount, even over target.
const MORE_PORTIONS = [[1.25, '1¼×'], [1.5, '1½×'], [2, '2×'], [3, '3×']];

const state = {
  catalog: null, recipes: {}, ingredients: {}, policy: {},
  today: null,
  weekStart: null,
  chat: { id: null, version: 0, messages: [], loaded: false, context: null },
  bought: [],  // "Put on shelf" this session, newest first; client-side only, for Undo
};

// ---------- helpers ----------
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const num = (n, d = 0) => (n === null || n === undefined || Number.isNaN(+n)) ? '–'
  : (+n).toLocaleString('en-US', { maximumFractionDigits: d, minimumFractionDigits: 0 });
const money = n => `$${(+n || 0).toFixed(2)}`;
const portionLabel = p => ([...PORTIONS, ...MORE_PORTIONS].find(([v]) => v === +p) || [0, `${p}×`])[1];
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

// Some reviewed titles are bilingual; the English UI shows the English half.
function cleanTitle(title) {
  return displayRecipeTitle(title, state.catalog?.recipes || []);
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

function closeSheet() { $overlay.innerHTML = ''; document.body.classList.remove('sheet-open'); }
function openSheet(html, bind) {
  document.querySelector('.toast')?.remove();
  document.body.classList.add('sheet-open');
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

async function approveProposal(p, extra = {}) {
  try {
    await api.approve(p.id, extra);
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
  const demoTag = state.mode === 'demo' ? ' <a class="demo-tag" href="#/me" title="Showing demo data. Switch in Me → Settings.">Demo</a>' : '';
  const head = `<header class="top"><div><p class="kicker">${esc(longDate(t.date))}</p><h1>Today${demoTag}</h1></div>${dayPill(t.day_type)}</header>`;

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

  $view.innerHTML = `${head}${await setupCard()}${checkinSection(t, mood)}${nutritionCard(t)}
    ${issues.length ? `<div class="notice warn"><b>Heads up</b><ul>${issues.slice(0, 3).map(v => `<li>${esc(tidy(v.message))}</li>`).join('')}</ul></div>` : ''}
    <section class="card"><div class="row-between"><h2>Today's meals</h2><a href="#/week" class="small" style="font-weight:700;text-decoration:none">See week</a></div>
      <p class="sub">${t.editable ? 'Log what you ate. Tap a meal to change it or see the recipe.' : 'Logging is only open for today.'}</p>
      ${t.meals.map(m => mealRow(m, t)).join('')}${offPlanList(t)}</section>
    <section class="quick">
      <a href="#/avo"><span class="q-icon" style="background:var(--mint)"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#3F7D1C" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M4 5h16v11H9l-5 4z"/></svg></span><strong>Ask Avo</strong><span class="d">Swap a meal, check today</span></a>
      <a href="#/kitchen/buy"><span class="q-icon" style="background:#FCEFD6"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#B5731A" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M3 4h2l2.5 11h11L21 7H6.5"/><circle cx="9" cy="19.5" r="1.5"/><circle cx="17" cy="19.5" r="1.5"/></svg></span><strong>To buy</strong><span class="d">What's left to shop this week</span></a>
    </section>`;
  bindToday(t);
}

// Existing users (who already have a plan) get a one-time invitation instead of a forced onboarding flow.
const SETUP_DISMISSED = 'pp-setup-dismissed';
async function setupCard() {
  try { if (localStorage.getItem(SETUP_DISMISSED)) return ''; } catch { /* storage unavailable */ }
  let profile;
  try { profile = (await api.profile()).profile; } catch { return ''; }
  if (profile.onboarded_at) return '';
  return `<section class="card setup-card"><div class="row-between"><div><h2>Set up your profile</h2>
    <p class="sub" style="margin-bottom:0">About a minute. Avo works out your daily targets from your body, goal and training.</p></div>${avoAvatar(48)}</div>
    <div class="actions"><button type="button" class="pill" id="setup-later">Not now</button><a class="pill primary" href="#/welcome" style="text-decoration:none">Set up</a></div></section>`;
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

function arcSeg(start, len, color, dashed = false) {
  const dash = segmentDash(start * 100, len * 100, dashed);
  return dash ? `<path d="M20,130 A110,110 0 0 1 240,130" fill="none" stroke="${color}" stroke-width="18" pathLength="100" stroke-dasharray="${dash}"/>` : '';
}

function nutritionCard(t) {
  const tg = t.targets, e = t.eaten, p = t.projected || t.planned;
  const scale = Math.max(tg.kcal_max, p.kcal, e.kcal, 1);
  // Off-plan food (stage 6) is part of eaten; drawn after the meals in its own colour, dashed when estimated.
  const off = offPlanSummary(t.extras);
  const meals = Math.max(0, e.kcal - off.kcal);
  return `<section class="card" style="padding:18px 18px 20px" aria-label="Nutrition today">
    <div class="gauge"><svg width="250" height="138" viewBox="0 0 260 140" aria-hidden="true">
      <path d="M20,130 A110,110 0 0 1 240,130" fill="none" stroke="#ECE8DA" stroke-width="18" stroke-linecap="round"/>
      ${arc(p.kcal / scale, '#C9DFA1')}${arc(meals / scale, '#3F7D1C')}${arcSeg(meals / scale, off.kcal / scale, OFFPLAN_COLOR, off.estimated)}</svg>
      <div class="readout"><p class="label">Eaten today</p><p class="value">${num(e.kcal)}</p>
      <p class="of">of ${num(tg.kcal_display)} kcal ${t.day_type ? t.day_type + '-day ' : ''}target</p></div></div>
    <div class="legend"><span><i style="background:#3F7D1C"></i>Eaten ${num(meals)}</span>
      ${off.count ? `<span><i class="${off.estimated ? 'dash' : ''}" style="background:${OFFPLAN_COLOR}"></i>Off-plan ${off.estimated ? '≈ ' : ''}${num(off.kcal)}</span>` : ''}
      <span><i style="background:#C9DFA1"></i>Planned ${num(p.kcal)}</span>
      <span><i style="background:#ECE8DA"></i>Target ${num(tg.kcal_min)}–${num(tg.kcal_max)}</span></div>
    <div class="macros">${macroCell('Carbs', '#E0A23A', e.carbs_g, p.carbs_g)}${macroCell('Protein', '#3F7D1C', e.protein_g, p.protein_g, tg.protein_min)}${macroCell('Fat', '#8B5A2B', e.fat_g, p.fat_g)}</div>
  </section>`;
}

function offPlanList(t) {
  const list = t.extras || [];
  return `${list.length ? `<div class="offplan"><p class="small" style="font-weight:800;margin:12px 0 4px">Off-plan</p>
      ${list.map(x => `<div class="xrow"><span class="xdot${x.source === 'estimate' ? ' dash' : ''}" aria-hidden="true"></span>
        <span class="xname">${esc(x.name)} <span class="muted small">${esc(amountText(x))}</span></span>
        <span class="small">${esc(kcalText(x).split(' · ')[0])}</span>
        ${t.editable ? `<button type="button" class="ghost" data-xundo="${esc(x.id)}" aria-label="Undo ${esc(x.name)}">Undo</button>` : ''}</div>`).join('')}</div>` : ''}
    ${t.editable ? '<p style="margin:10px 0 0"><button type="button" class="ghost" id="log-extra" style="font-weight:800;color:var(--green)">＋ Log something off-plan</button></p>' : ''}`;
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
  const extraBtn = document.getElementById('log-extra');
  if (extraBtn) extraBtn.onclick = () => openExtraSheet(t);
  $view.querySelectorAll('[data-xundo]').forEach(b => b.onclick = async () => {
    b.disabled = true;
    try { const r = await api.undoExtra(b.dataset.xundo); toast(`Removed${r.pantry_restored ? ' · put back in your kitchen' : ''}`); route(); }
    catch (e) { toastError(e); route(); }
  });
  const later = document.getElementById('setup-later');
  if (later) later.onclick = () => { try { localStorage.setItem(SETUP_DISMISSED, '1'); } catch { /* ignore */ } later.closest('.setup-card').remove(); };
  $view.querySelectorAll('[data-checkin]').forEach(b => b.onclick = () => doCheckin(t, b.dataset.checkin));
  const change = document.getElementById('change-checkin');
  if (change) change.onclick = () => { change.parentElement.hidden = true; document.getElementById('checkin-choices').hidden = false; };
  $view.querySelectorAll('[data-open]').forEach(b => b.onclick = () => { location.hash = `#/meal/${b.dataset.open}`; });
  $view.querySelectorAll('[data-log]').forEach(b => b.onclick = async () => {
    b.disabled = true;
    const meal = b.dataset.log;
    try {
      const saved = await api.logMeal({ date: t.date, meal, portion: 1, plan_version: t.plan_version });
      await route();
      toast(`Logged ${meal}${shelfNote(saved)}`, {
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
const shelfNote = saved => {
  const n = (saved?.pantry_used || []).length;
  return n ? ` · ${n} item${n === 1 ? '' : 's'} off your shelf` : '';
};
const pantryMap = items => Object.fromEntries((items || []).map(i => [i.ingredient_id, i.quantity]));
const ateLabel = p => (+p === 1 ? 'Ate it all' : `Ate ${portionLabel(p)}`);

// arg is "dinner" for today or "dinner@YYYY-MM-DD" for another day of a saved week (opened from Week).
async function renderMeal(arg) {
  await ensureCatalog();
  const [slot, date] = String(arg || '').split('@');
  const [t, pantry] = await Promise.all([api.today(date || undefined), api.pantry().catch(() => null)]);
  if (!date) state.today = t;
  const self = date ? `${slot}@${t.date}` : slot;
  const backTo = date && !t.editable ? '#/week' : '#/today';
  const m = t.meals?.find(x => x.meal === slot);
  if (!m) { location.hash = backTo; return; }
  const r = state.recipes[m.recipe_id] || {};
  const log = m.log;
  const rule = state.policy[m.recipe_id] || { min: 0.25, max: 4 };
  const have = pantryMap(pantry?.items);
  let servings = m.servings;
  let pop = null;  // 'log' | 'servings' | null
  const allergens = (r.allergens || []).length ? `contains ${r.allergens.join(', ').replace(/_/g, ' ')}` : 'no listed allergens';
  const source = r.source_url ? (() => { try { return new URL(r.source_url).hostname.replace(/^www\./, ''); } catch { return 'source'; } })() : '';
  const where = `${DAY_SHORT[t.day - 1]} ${m.meal}`;

  // Ingredients for the planned servings: recipe quantities are for source_servings.
  const items = uniqueLabels((r.ingredients || []).map(row => {
    const ing = state.ingredients[row.ingredient_id] || {};
    const info = foodInfo(row.ingredient_id, ing);
    const need = ingredientAmount(row, m.servings, r);
    const onShelf = info.spice ? (have[row.ingredient_id] || 0) > 0 : (have[row.ingredient_id] || 0) >= need - 1e-6;
    return { ...info, need, onShelf, keywords: ingredientKeywords(ing, row.ingredient_id) };
  }));
  const mains = items.filter(i => !i.spice), spices = items.filter(i => i.spice);
  const toBuy = items.filter(i => !i.onShelf).length;
  const { note, steps } = splitSteps(r.instructions);
  const done = new Set();

  const shelf = () => `<section class="card"><div class="row-between"><h2>What you'll need</h2><span class="small muted">for ${servingsLabel(m.servings)}</span></div>
    <div class="mini-shelf">${mains.map(i => `<div class="mbasket${!log && !i.onShelf ? ' missing' : ''}">
        <span class="memoji">${i.emoji}</span><span class="mname">${esc(i.label)}</span><span class="mamt">${esc(formatAmount(i.need, i.unit))}</span>
        ${log ? '' : `<span class="mbadge ${i.onShelf ? 'ok' : 'buy'}">${i.onShelf ? '✓' : '🛒 Buy'}</span>`}</div>`).join('')}</div>
    ${spices.length ? `<div class="jars">${spices.map(i => `<span class="jar${!log && !i.onShelf ? ' missing' : ''}" title="${esc(formatAmount(i.need, i.unit))}">${i.emoji} ${esc(i.label)}${log ? '' : (i.onShelf ? ' ✓' : ' 🛒')}</span>`).join('')}</div>` : ''}
    ${log ? '<p class="small muted" style="margin:10px 0 0">Logged — what you used has come off your shelf.</p>'
      : toBuy ? `<p style="margin:10px 0 0"><a class="small" style="font-weight:800" href="#/kitchen/buy">🛒 ${toBuy} item${toBuy === 1 ? ' is' : 's are'} on your To buy list ›</a></p>`
      : '<p class="small muted" style="margin:10px 0 0">Everything is on your shelf.</p>'}
    ${r.off_list?.length ? `<p class="small muted" style="margin:8px 0 0">Also in this dish, not tracked on your shelf or grocery list: ${esc(r.off_list.join(', '))}.</p>` : ''}</section>`;

  const stepHtml = (text, i) => {
    const parts = stepParts(text, items);
    const body = parts.map(p => p.text !== undefined ? esc(p.text)
      : p.duration ? `<span class="tchip">⏱ ${esc(p.duration)}</span>`
      : `<span class="ichip">${p.emoji} ${esc(p.label)}</span>`).join('');
    return `<li class="rstep${done.has(i) ? ' done' : ''}"><span class="tile">${stepEmoji(text, parts)}<i>${i + 1}</i></span>
      <p>${body}</p><input type="checkbox" data-step="${i}" ${done.has(i) ? 'checked' : ''} aria-label="Step ${i + 1} done"></li>`;
  };
  const recipeCard = () => `<section class="recipe-card"><header><span>📖 Recipe</span><span class="small">${servingsLabel(m.servings)}${r.minutes ? ` · ${r.minutes} min` : ''}</span></header>
    <div class="paper">${note ? `<p class="rnote">${esc(note)}</p>` : ''}
      ${steps.length ? `<ol class="rsteps">${steps.map(stepHtml).join('')}</ol>` : '<p class="small muted">No steps listed for this recipe.</p>'}
      <p class="small muted" style="margin:12px 0 0">${r.source === 'user' ? `⭐ Your dish · nutrition added up from your lines (catalog and USDA data${r.has_estimate ? ', plus Avo estimates' : ''}).`
        : `${source ? `Source: <a href="${esc(r.source_url)}" target="_blank" rel="noopener">${esc(source)}</a> · ` : ''}nutrition from source labels and USDA estimates, not lab-measured.`}</p></div></section>`;

  const popover = () => {
    if (pop === 'log') return `<div class="popover" role="dialog" aria-label="How much did you eat?"><p class="ptitle">How much did you eat?</p>
      <div class="portions">${PORTIONS.map(([v, l]) => `<button type="button" data-portion="${v}" aria-pressed="${log?.portion === v}">${l}</button>`).join('')}</div>
      <p class="small muted" style="margin:10px 0 6px;font-weight:800">More than planned</p>
      <div class="portions">${MORE_PORTIONS.map(([v, l]) => `<button type="button" data-portion="${v}" aria-pressed="${log?.portion === v}" aria-label="${l} the planned ${servingsLabel(m.servings)}: ${servingsLabel(m.servings * v)}">${l}</button>`).join('')}</div>
      <p class="small muted" style="margin:6px 0 0">${MORE_PORTIONS.map(([v, l]) => `${l} = ${servingsLabel(m.servings * v)}`).join(' · ')}. Logged as eaten, even if the day goes over.</p>
      ${log ? '<p class="center" style="margin:10px 0 0"><button class="ghost" type="button" id="unlog" style="color:var(--coral)">Remove log</button></p>' : ''}</div>`;
    if (pop === 'servings') return `<div class="popover" role="dialog" aria-label="Planned servings"><p class="ptitle">Planned servings</p>
      <div class="row-between"><div class="stepper"><button type="button" id="minus" aria-label="Fewer servings">−</button><output id="serv">${num(servings, 2)}</output><button type="button" id="plus" aria-label="More servings">+</button></div>
      <button class="pill primary" type="button" id="check-serv" ${servings === m.servings ? 'disabled' : ''}>Check</button></div>
      <p class="small muted" style="margin:8px 0 0">Reviewed range ${num(rule.min, 2)}–${num(rule.max, 2)}. Avo re-checks the day's targets before saving.</p></div>`;
    return '';
  };

  const draw = () => {
    $view.innerHTML = `<header class="top"><div><button class="back" type="button" id="back">${ICONS.back}${backTo === '#/week' ? 'Week' : 'Today'}</button>
        <p class="kicker" style="margin-top:6px">${esc(longDate(t.date))}${t.day_type ? ' · ' + cap(t.day_type) + ' day' : ''}</p></div></header>
      <section class="card hero"><span class="slot small muted" style="font-weight:800">${cap(slot)}</span>
        <h2 style="font-size:22px;margin-top:2px">${esc(cleanTitle(m.title))}</h2>
        <p class="sub" style="margin-bottom:0">Planned ${servingsLabel(m.servings)} · ${esc(allergens)}${r.minutes ? ` · ${r.minutes} min` : ''}</p>
        <div class="stats"><div><b>${num(m.planned.kcal)}</b><span>kcal</span></div><div><b>${num(m.planned.protein_g)} g</b><span>protein</span></div>
          <div><b>${num(m.planned.carbs_g)} g</b><span>carbs</span></div><div><b>${num(m.planned.fat_g)} g</b><span>fat</span></div></div>
        ${log ? `<p class="small" style="margin:10px 0 0"><b>Eaten:</b> ${portionLabel(log.portion)} · ${num(log.eaten.kcal)} kcal · ${num(log.eaten.protein_g)} g protein</p>` : ''}
        ${t.off_target && t.off_target.meal === slot ? `<p class="small" style="margin:10px 0 0"><span class="ctag under">Off target by your choice</span> ${esc(t.off_target.reason || '')}</p>` : ''}
        ${t.changeable ? `<div class="actrow">
          ${t.editable ? `<button type="button" class="act${log ? ' on' : ''}" id="act-log" aria-expanded="${pop === 'log'}">✓ ${log ? ateLabel(log.portion) : 'Log meal'}</button>` : ''}
          <button type="button" class="act" id="act-serv" aria-expanded="${pop === 'servings'}" ${log ? 'disabled' : ''}>× ${servingsLabel(m.servings)} ▾</button>
          <button type="button" class="act" id="act-swap" ${log ? 'disabled' : ''}>🔄 Swap</button></div>
          ${log ? '<p class="small muted" style="margin:8px 0 0">Already eaten — remove the log to change it.</p>' : ''}${popover()}`
          : '<p class="small muted" style="margin:10px 0 0">Past days are read-only.</p>'}
        ${t.changeable && !t.editable ? `<p class="small muted" style="margin:8px 0 0">You can log this meal on ${esc(DAY_LONG[t.day - 1])}. Swapping and servings are open now.</p>` : ''}
      </section>${shelf()}${recipeCard()}`;
    bind();
  };

  const bind = () => {
    document.getElementById('back').onclick = () => { location.hash = backTo; };
    const toggle = (id, name) => { const b = document.getElementById(id); if (b) b.onclick = () => { pop = pop === name ? null : name; servings = m.servings; draw(); }; };
    toggle('act-log', 'log'); toggle('act-serv', 'servings');
    const swap = document.getElementById('act-swap');
    if (swap) swap.onclick = () => openSwapSheet(t, m);
    $view.querySelectorAll('[data-portion]').forEach(b => b.onclick = async () => {
      const portion = +b.dataset.portion;
      $view.querySelectorAll('[data-portion]').forEach(x => { x.disabled = true; });
      try {
        const saved = await api.logMeal({ date: t.date, meal: slot, portion, plan_version: t.plan_version });
        await renderMeal(slot);
        toast(`Logged ${slot} · ${portionLabel(portion)}${portion > 1 ? ` (${servingsLabel(m.servings * portion)})` : ''}${shelfNote(saved)}`);
      } catch (e) { toastError(e); renderMeal(slot); }
    });
    const unlog = document.getElementById('unlog');
    if (unlog) unlog.onclick = async () => {
      try { await api.undoMeal({ date: t.date, meal: slot, plan_version: t.plan_version }); await renderMeal(slot); toast(`Removed ${slot} log · put back on your shelf`); }
      catch (e) { toastError(e); }
    };
    const step = d => { servings = Math.min(rule.max, Math.max(rule.min, Math.round((servings + d) * 4) / 4)); draw(); };
    const minus = document.getElementById('minus'); if (minus) minus.onclick = () => step(-0.25);
    const plus = document.getElementById('plus'); if (plus) plus.onclick = () => step(0.25);
    const check = document.getElementById('check-serv');
    if (check) check.onclick = () => proposeServings(t, m, servings, self);
    $view.querySelectorAll('[data-step]').forEach(box => box.onchange = () => {
      const i = +box.dataset.step;
      if (box.checked) done.add(i); else done.delete(i);
      box.closest('.rstep').classList.toggle('done', box.checked);
    });
  };
  draw();
}

// Change meal (stage 5d, PNG 12/13): every eligible dish, ranked into three groups, with a live day footer.
// t is the day view (today or a future day), m the planned meal. Nothing is saved until Confirm / Save anyway.
// preset {query, pick}: open already searched and selected (chat's "Use that", 5c).
async function openSwapSheet(t, m, preset = {}) {
  const slot = m.meal;
  const isToday = t.editable;
  const dayLabel = isToday ? 'Today' : DAY_LONG[t.day - 1];
  let query = preset.query || '', filter = null, res = null, picked = preset.pick || null, seq = 0, timer = null;
  let open = null;
  const more = { mine: false, other: false, off: false };
  const load = async () => {
    const mine = ++seq;
    const requested_recipe_id = query === preset.query && !filter ? preset.pick : undefined;
    const r = await api.replaceOptions({ date: t.date, meal: slot, plan_version: t.plan_version, query, filter, requested_recipe_id });
    if (mine !== seq) return false;
    res = r;
    if (!open) open = initialOpen(r.groups);
    else if (!r.groups.mine.length && !r.groups.other.length) open.off = true;  // nothing fits this search: show the rest
    const all = r.options.map(o => o.recipe_id);
    if (!picked || !all.includes(picked)) picked = r.blocked_request ? null : defaultPick(r.groups);
    return true;
  };
  busy('Avo is checking every dish against the day…');
  try { await load(); } catch (e) { closeSheet(); toastError(e); if (e.conflict) route(); return; }
  const option = () => res.options.find(o => o.recipe_id === picked) || null;

  const listHtml = () => {
    const body = ['mine', 'other', 'off'].map(g => {
      const rows = res.groups[g];
      if (!rows.length) return '';
      const [icon, title] = GROUP_TITLES[g];
      const shown = more[g] ? rows : rows.slice(0, PAGE);
      return `<section class="cgroup${g === 'off' ? ' off' : ''}">
        <button type="button" class="chead-row" data-group="${g}" aria-expanded="${open[g]}"><span>${icon} ${esc(title)} <span class="muted">(${rows.length})</span></span><span aria-hidden="true">${open[g] ? '▾' : '▸'}</span></button>
        ${open[g] ? shown.map(o => cardHtml(o, { picked: o.recipe_id === picked, dim: g === 'off', emoji: recipeEmoji(state.recipes[o.recipe_id], state.ingredients), mealName: slot, money })).join('')
          + (rows.length > shown.length ? `<button type="button" class="ghost cmore" data-more="${g}">Show ${rows.length - shown.length} more ▾</button>` : '') : ''}</section>`;
    }).join('');
    const blocked = res.blocked_request;
    const warning = blocked ? `<div class="notice warn" style="margin:0"><strong>${esc(cleanTitle(blocked.title))}</strong>
      <p style="margin:6px 0">${esc(blocked.reason)}</p>
      ${blocked.conflicts.filter(c => c.changeable).map(c => `<button class="pill" type="button"
        data-change-conflict="${esc(c.meal)}">Change ${esc(c.meal)}</button>`).join('')}</div>` : '';
    const empty = res.options.length || blocked ? '' : `<div class="notice warn" style="margin:0">${query || filter ? 'No dishes match this search.' : `No other dish works for this ${slot}.`}</div>`;
    return `${warning}${empty}${body}<p class="center" style="margin:14px 0 6px"><button class="ghost" type="button" id="to-avo">💬 None of these? Tell Avo what you feel like ›</button></p>`;
  };

  openSheet(`<div class="cwrap">
      <div class="ctop"><div class="row-between"><h2>Change ${esc(isToday ? slot : `${DAY_LONG[t.day - 1]} ${slot}`)}</h2><button class="ghost" type="button" id="change-cancel">Cancel</button></div>
        <label class="csearch"><span aria-hidden="true">🔍</span><input id="change-q" type="search" placeholder="Search dishes or ingredients" maxlength="80" autocomplete="off" value="${esc(query)}"></label>
        <div class="cfilters">${FILTERS.map(([v, l]) => `<button type="button" class="cfilter" data-filter="${v ?? ''}" aria-pressed="${v === filter}">${esc(l)}</button>`).join('')}</div>
        <p class="small muted" style="margin:6px 0 0">Now: ${esc(cleanTitle(res.current.title))} · ${num(res.current.kcal)} kcal · ${num(res.current.protein_g)} g protein</p></div>
      <div class="clist" id="clist"></div>
      <div id="cfoot-slot"></div></div>`, sheet => {
    sheet.classList.add('change');
    const list = sheet.querySelector('#clist'), foot = sheet.querySelector('#cfoot-slot');
    const drawFoot = () => {
      foot.innerHTML = footerHtml(res, option(), { dayLabel, mealName: slot });
      foot.querySelector('#change-save').onclick = save;
    };
    const drawList = () => {
      list.innerHTML = listHtml();
      list.querySelectorAll('[data-pick]').forEach(b => b.onclick = () => { picked = b.dataset.pick; drawList(); drawFoot(); });
      list.querySelectorAll('[data-group]').forEach(b => b.onclick = () => { open[b.dataset.group] = !open[b.dataset.group]; drawList(); });
      list.querySelectorAll('[data-more]').forEach(b => b.onclick = () => { more[b.dataset.more] = true; drawList(); });
      list.querySelectorAll('[data-change-conflict]').forEach(b => b.onclick = () => {
        const conflicting = t.meals.find(meal => meal.meal === b.dataset.changeConflict);
        if (conflicting && !conflicting.log) openSwapSheet(t, conflicting);
      });
      list.querySelector('#to-avo').onclick = () => {
        state.chat.context = { date: t.date, meal: slot, label: `${DAY_SHORT[t.day - 1]} ${slot}`, title: cleanTitle(m.title) };
        closeSheet();
        location.hash = '#/avo';
      };
    };
    const refresh = async () => {
      list.classList.add('loading');
      try { if (await load()) { drawList(); drawFoot(); } }
      catch (e) { toastError(e); if (e.conflict) { closeSheet(); route(); } }
      finally { list.classList.remove('loading'); }
    };
    sheet.querySelector('#change-cancel').onclick = closeSheet;
    sheet.querySelector('#change-q').oninput = e => {
      clearTimeout(timer);
      timer = setTimeout(() => { query = e.target.value.trim(); refresh(); }, 250);
    };
    sheet.querySelectorAll('[data-filter]').forEach(b => b.onclick = () => {
      filter = b.dataset.filter || null;
      sheet.querySelectorAll('[data-filter]').forEach(x => x.setAttribute('aria-pressed', String((x.dataset.filter || null) === filter)));
      refresh();
    });
    async function save() {
      const o = option();
      if (!o) return;
      const btn = foot.querySelector('#change-save');
      btn.disabled = true; btn.textContent = 'Saving…';
      const anyway = o.status !== 'fits';
      try {
        const p = await api.replaceMeal({ date: t.date, meal: slot, plan_version: t.plan_version, recipe_id: o.recipe_id, accept_off_target: anyway });
        if (!p.replacement_found || !p.assessment?.passed) {
          toast('That dish no longer works for this day. Your meal is unchanged — pick again.', { error: true, ms: 6000 });
          await refresh(); return;
        }
        const ok = await approveProposal(p);
        closeSheet();
        if (ok) {
          toast(`Saved. ${isToday ? cap(slot) : `${DAY_LONG[t.day - 1]} ${slot}`} is now ${cleanTitle(o.title)}${anyway ? ' · off target by your choice' : ''}.`);
          renderMeal(isToday ? slot : `${slot}@${t.date}`);
        } else route();
      } catch (e) { closeSheet(); toastError(e); if (e.conflict) route(); }
    }
    drawList(); drawFoot();
  });
}

// Changing servings: rebuild this week's menu with one meal resized, then check it as a manual proposal.
async function proposeServings(t, m, servings, back = m.meal) {
  busy('Avo is re-checking the day…', 'happy');
  try {
    const week = await api.week(t.week_start);
    const plan = week.plan;
    if (!plan) throw new ApiError(409, 'No approved plan for this week.');
    const meals = plan.meals.map(x => (x.day === t.day && x.meal === m.meal) ? { ...x, servings } : x);
    const p = await api.manualPlan({ profile: plan.profile, meals, week_start: plan.week_start, day_types: plan.day_types || undefined });
    p.changes = [{ day: t.day, meal: m.meal, recipe_id: m.recipe_id, before: m.servings, after: servings }];
    showProposal(p, { title: `Resize ${t.editable ? m.meal : `${DAY_LONG[t.day - 1]} ${m.meal}`}`, onDone: ok => { if (ok) renderMeal(back); } });
  } catch (e) { closeSheet(); toastError(e); }
}

// ================= OFF-PLAN FOOD (stage 6) =================
// Today's "Log something off-plan" and chat's Edit both use this sheet. Preview writes nothing; Log saves.
const EXTRA_UNITS = ['count', 'serving', 'slice', 'cup', 'g', 'ml', 'oz', 'tbsp', 'piece', 'bar', 'can', 'bottle'];
async function openExtraSheet(t, start = null) {
  let typed = '', draft = start, take = true, fields = start ? { name: start.name, amount: start.amount ?? '', unit: start.unit || 'count', kcal: '' } : null;
  const form = () => fields ? `<div class="xform">
      <label>Food<input id="x-name" maxlength="80" value="${esc(fields.name)}"></label>
      <div class="xrow2"><label>Amount<input id="x-amount" type="number" min="0" step="any" value="${esc(fields.amount)}"></label>
        <label>Unit<select id="x-unit">${[...new Set([fields.unit, ...EXTRA_UNITS])].map(u => `<option ${u === fields.unit ? 'selected' : ''}>${esc(u)}</option>`).join('')}</select></label>
        <label>kcal <span class="muted">(optional)</span><input id="x-kcal" type="number" min="0" step="any" value="${esc(fields.kcal)}" placeholder="from label"></label></div></div>`
    : `<label class="xform">What did you have?<input id="x-text" maxlength="200" placeholder="2 slices of pizza, a latte…" autocomplete="off" value="${esc(typed)}"></label>`;
  const draw = (busyText = '') => openSheet(`<h2>Log something off-plan</h2>
      <p class="muted small" style="margin:4px 0 10px">It counts toward today. Your targets don't change.</p>
      ${form()}
      <p style="margin:10px 0 0"><button class="pill" type="button" id="x-check" ${busyText ? 'disabled' : ''}>${busyText || 'Check'}</button></p>
      ${draft ? draftHtml(draft, { take, idx: 's' }) : ''}
      <div class="actions"><button class="pill" type="button" id="x-cancel">Cancel</button></div>`, sheet => {
    sheet.querySelector('#x-cancel').onclick = closeSheet;
    const text = sheet.querySelector('#x-text');
    if (text) { text.focus(); text.onkeydown = e => { if (e.key === 'Enter') sheet.querySelector('#x-check').click(); }; }
    sheet.querySelector('#x-check').onclick = async () => {
      const body = fields ? { name: sheet.querySelector('#x-name').value.trim(), amount: +sheet.querySelector('#x-amount').value || null,
        unit: sheet.querySelector('#x-unit').value, kcal: +sheet.querySelector('#x-kcal').value || null } : { text: (typed = text.value).trim() };
      if (fields) Object.assign(fields, { name: body.name, amount: body.amount ?? '', unit: body.unit, kcal: body.kcal ?? '' });
      if (!(body.text || body.name)) return;
      draw('Checking…');
      try { draft = await api.previewExtra({ ...body, date: t.date }); }
      catch (e) { toastError(e); }
      if (draft && !fields && (draft.needs || []).length) fields = { name: draft.name, amount: draft.amount ?? '', unit: draft.unit || 'count', kcal: '' };
      draw();
    };
    const box = sheet.querySelector('[data-xtake]');
    if (box) box.onchange = () => { take = box.checked; };
    const edit = sheet.querySelector('[data-xedit]');
    if (edit) edit.onclick = () => { fields = { name: draft.name, amount: draft.amount ?? '', unit: draft.unit || 'count', kcal: '' }; draw(); };
    const log = sheet.querySelector('[data-xlog]');
    if (log) log.onclick = async () => {
      log.disabled = true; log.textContent = 'Logging…';
      try { const res = await api.logExtra(saveBody(draft, { date: t.date, plan_version: t.plan_version, take })); closeSheet(); afterExtra(res, t); }
      catch (e) { toastError(e); if (e.conflict) { closeSheet(); route(); } else draw(); }
    };
  });
  draw();
}

// "Logged. You have about N kcal left today." then the adjustment card, the strict note, or nothing.
function extraMessage(res) {
  return `Logged. You have about ${num(res.left_kcal ?? 0)} kcal left today.`;
}
function afterExtra(res, t) {
  if (res.adjustment) return showAdjustment(res, t);
  toast(extraMessage(res) + (res.note ? ` ${res.note}` : ''), { ms: res.note ? 8000 : 4000 });
  route();
}
function showAdjustment(res, t) {
  const p = res.adjustment;
  openSheet(`<div class="avo-head" style="margin-bottom:10px">${avoAvatar(44)}<div><h2>${esc(extraMessage(res))}</h2>
      <p class="muted small" style="margin:2px 0 0">To stay in range, Avo suggests resizing what's left today. Nothing changes until you confirm.</p></div></div>
    ${proposalBody(p)}
    <div class="actions"><button class="pill" type="button" data-adj="no">Not now</button>
      ${res.next_meal ? `<button class="pill" type="button" data-adj="pick">Pick ${esc(res.next_meal)} myself</button>` : ''}
      <button class="pill primary" type="button" data-adj="yes">Confirm &amp; save</button></div>`, sheet => {
    sheet.querySelector('[data-adj=no]').onclick = () => { api.event({ name: 'adjustment_dismissed', kind: 'extra_adjust' }); closeSheet(); route(); };
    const pick = sheet.querySelector('[data-adj=pick]');
    if (pick) pick.onclick = () => pickMealMyself(res.next_meal, t?.date);
    const yes = sheet.querySelector('[data-adj=yes]');
    yes.onclick = async () => {
      yes.disabled = true; yes.textContent = 'Saving…';
      const ok = await approveProposal(p);
      closeSheet();
      if (ok) toast('Saved. The rest of today is resized.');
      route();
    };
  });
}
// The 5d change-meal list for the next unlogged meal, with off-plan food already counted as eaten.
async function pickMealMyself(slot, date) {
  try {
    const t = await api.today(date || undefined);
    const m = t.meals.find(x => x.meal === slot);
    if (!m) { closeSheet(); return; }
    closeSheet();
    openSwapSheet(t, m);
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
  const estimated = (shown.meals || []).filter(x => state.recipes[x.recipe_id]?.has_estimate).length;
  // Days the user chose to keep over/under target (5d): not marked red, labelled instead.
  const chosen = new Set(plan ? (a.off_target_days || []) : []);
  const chosenNote = day => (plan?.off_target_days || {})[String(day)];

  const daysStrip = Array.from({ length: 7 }, (_, i) => {
    const iso = addDays(ws, i);
    return `<button type="button" class="${iso === todayIso ? 'today' : ''}${badDays.has(i + 1) ? ' bad' : ''}" data-jump="${i + 1}">${DAY_SHORT[i]}<b>${parseDate(iso).getDate()}</b></button>`;
  }).join('');

  const rows = Array.from({ length: 7 }, (_, i) => {
    const day = i + 1;
    const d = dayEntry(a, day) || {};
    const meals = (shown.meals || []).filter(x => x.day === day).sort((x, y) => SLOTS.indexOf(x.meal) - SLOTS.indexOf(y.meal));
    const bad = badDays.has(day);
    const iso = addDays(ws, i);
    // A saved week's meals open the meal page from today on (swap / servings); past days stay plain text.
    const link = x => plan && iso >= todayIso ? `#/meal/${x.meal}${iso === todayIso ? '' : `@${iso}`}` : null;
    const mealText = x => `<b>${cap(x.meal)}</b> · ${state.recipes[x.recipe_id]?.source === 'user' ? '⭐ ' : ''}${esc(recipeTitle(x.recipe_id))} × ${num(x.servings, 2)}${state.recipes[x.recipe_id]?.has_estimate ? ' <span class="badge est">≈ estimate</span>' : ''}`;
    return `<div class="dayrow" id="day-${day}"><button type="button" data-toggle="${day}" aria-expanded="false">
      <span class="dname">${DAY_SHORT[i]}</span>${d.day_type ? `<span class="tag${d.day_type === 'rest' ? ' rest' : ''}">${d.day_type === 'rest' ? 'Rest' : 'Train'}</span>` : ''}
      <span class="dval${bad ? ' bad' : ''}">${num(d.kcal)} / ${num(d.kcal_min)}–${num(d.kcal_max)} kcal<br><span class="small muted">${num(d.protein_g)} / ${num(d.protein_min)} g protein</span></span>
      ${chosen.has(day) ? '<span class="ctag under" title="Off target by your choice">by choice</span>' : bad ? ICONS.badSmall : ICONS.okSmall}</button>
      <div class="daymeals" hidden>${meals.map(x => link(x) ? `<a class="wmeal" href="${link(x)}">${mealText(x)}<span aria-hidden="true">›</span></a>` : `<p>${mealText(x)}</p>`).join('')}
      ${bad ? `<p style="color:var(--coral)">${esc(tidy(badDays.get(day)))}</p>` : ''}
      ${chosen.has(day) ? `<p class="small"><span class="ctag under">Off target by your choice</span> ${esc(chosenNote(day)?.reason || '')}</p>` : ''}</div></div>`;
  }).join('');

  $view.innerHTML = `${head}<div class="days" role="list">${daysStrip}</div>
    <div class="week-pet">${avo(mood, { width: 86 })}<div class="bubble left"><p class="big" style="font-size:17px">${okCount} of 7 days on target</p>
      <p class="note">${esc(tidy(firstBad) || (draft ? 'Looks good. Confirm to save this week.' : 'Nice work — your week is set.'))}</p></div></div>
    ${draft?.assessment?.passed && draft.dislikes_used?.length ? `<div class="notice" style="margin:0 16px 12px">Some meals include foods you dislike (${esc(draft.dislikes_used.join(', '))}): no checked week without them met your targets and budget.</div>` : ''}
    <a class="card" href="#/kitchen/buy" style="display:block;text-decoration:none;color:inherit"><div class="row-between"><h2 style="font-size:16px">Groceries to buy</h2>
      <span style="font-weight:800">${money(a.estimated_purchase_cost)}${budget ? ` <span class="muted small">of ${money(budget)}</span>` : ''}</span></div>
      <p class="sub" style="margin-bottom:0">After using your pantry · scenario prices, not store totals ›</p></a>
    <section class="card">${rows}</section>
    ${estimated ? `<p class="small muted" style="margin:8px 20px 0">≈ ${estimated} meal${estimated === 1 ? ' uses' : 's use'} estimated nutrition (your dishes with Avo-estimated lines).</p>` : ''}
    ${draft && !draft.assessment?.passed ? '<div class="notice warn" style="margin:0 16px">Avo couldn\'t meet every target with the current recipes. Try regenerating or adjust targets in Me.</div>' : ''}
    ${draft ? `<div class="draft-bar">
      <button class="pill" type="button" id="regen">Regenerate</button>
      ${draft.assessment?.passed ? '<button class="pill primary" type="button" id="confirm">Confirm &amp; save plan</button>' : ''}</div>` : ''}`;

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
    toastError(e);
  }
}

// ================= KITCHEN =================
// Pantry writes always refetch first and apply the change to the latest items, because every meal log
// also changes the pantry and the settings version. One retry covers a log landing in between.
// Applies a change to the latest pantry (one retry on a version conflict). Pass changeOther to edit other food too.
async function changePantry(change, changeOther = null) {
  for (let attempt = 0; ; attempt++) {
    const fresh = await api.pantry();
    const body = { version: fresh.version, items: change(fresh.items) };
    if (changeOther) body.pantry_other = changeOther(fresh.pantry_other || []);
    try { return await api.savePantry(body); }
    catch (e) { if (!e.conflict || attempt) throw e; }
  }
}

const mealLabel = row => `${DAY_SHORT[(parseDate(row.date).getDay() + 6) % 7]} ${row.meal}`;

async function renderKitchen(view) {
  await ensureCatalog();
  const tab = view === 'buy' ? 'buy' : 'shelves';
  const [g, pantry, t] = await Promise.all([api.groceries(), api.pantry(), api.today().catch(() => null)]);
  const todayIso = t?.date || isoDate(new Date());
  const have = pantryMap(pantry.items);
  const rows = Object.fromEntries((g.groceries || []).map(row => [row.ingredient_id, row]));
  const ids = new Set([...pantry.items.filter(i => i.quantity > 0).map(i => i.ingredient_id), ...Object.keys(rows)]);
  const foods = uniqueLabels([...ids].map(id => {
    const ing = state.ingredients[id] || {};
    const info = foodInfo(id, ing);
    const row = rows[id];
    const qty = have[id] || 0;
    const level = basketLevel(qty, row ? row.to_buy : 0, info.spice);
    const needBuy = info.spice ? !(qty > 0) && !!row : (row?.to_buy || 0) > 1e-6;
    return { ...info, have: qty, row, level, needBuy, today: !!row?.meals?.some(x => x.date === todayIso) };
  })).sort((a, b) => a.label.localeCompare(b.label));
  const buy = foods.filter(f => f.needBuy);

  const head = `<header class="top"><div><p class="kicker">${g.plan_version ? `Remaining meals · ${esc(shortDate(g.week_start))} week` : 'No saved plan this week'}</p><h1>Kitchen</h1></div></header>
    <div class="seg" role="tablist"><a role="tab" href="#/kitchen" aria-selected="${tab === 'shelves'}">Shelves</a>
      <a role="tab" href="#/kitchen/buy" aria-selected="${tab === 'buy'}">To buy${buy.length ? ` · ${buy.length}` : ''}</a></div>`;
  const addButtons = `<div class="choices" style="margin-top:12px"><button class="pill primary" type="button" data-scan>📷 Scan with camera</button><button class="pill" type="button" data-manual>✍️ Add manually</button></div>
    <p class="center small" style="margin:10px 0 0"><a class="link-btn" href="#/dish/new">🍳 Add a dish I cook</a></p>`;

  if (tab === 'shelves') {
    // Banner: what the most recent meal log took off the shelf, with Undo.
    const last = (t?.meals || []).map(x => x.log).filter(l => l?.pantry_used?.length).sort((a, b) => (b.logged_at || '').localeCompare(a.logged_at || ''))[0];
    const banner = last && t.editable ? `<div class="shelf-banner"><span>${cap(last.meal)} took ${last.pantry_used.map(u => {
        const info = foodInfo(u.ingredient_id, state.ingredients[u.ingredient_id]);
        return `${info.emoji} ${esc(formatAmount(u.amount, u.unit))} ${esc(info.name.toLowerCase())}`;
      }).join(', ')} off the shelf.</span><button type="button" id="undo-log">Undo</button></div>` : '';
    const basket = f => {
      const fill = f.level === 'full' ? f.emoji.repeat(3) : f.level === 'low' ? f.emoji : '';
      const amount = f.spice ? (f.have > 0 ? 'Have it' : 'Need it')
        : f.have > 0 ? `${formatAmount(f.have, f.unit)}${f.needBuy ? ` · buy ${formatAmount(f.row.to_buy, f.unit)}` : ''}`
        : `Buy ${formatAmount(f.row?.to_buy || 0, f.unit)}`;
      return `<button type="button" data-edit-pantry="${esc(f.id)}" aria-label="Edit ${esc(f.label)} quantity" class="basket ${f.level}${f.spice ? ' spice' : ''}">${f.today ? '<span class="today-tag">Today</span>' : ''}
        <span class="fill" aria-hidden="true">${fill}</span><span class="bname">${esc(f.label)}</span><span class="bamt">${esc(amount)}</span></button>`;
    };
    const others = (pantry.pantry_other || []).filter(o => o.quantity > 0).sort((a, b) => a.name.localeCompare(b.name));
    const otherTile = o => `<button type="button" class="basket other" data-other="${esc(o.id)}" aria-label="Edit ${esc(o.name)}">
        <span class="fill" aria-hidden="true">🍽️</span><span class="bname">${esc(o.name)}</span><span class="bamt">${esc(otherAmount(o.quantity, o.unit))}</span>
        <span class="bkcal">${esc(otherKcalText(o))}</span></button>`;
    // "Other food" sits under the Pantry shelf: not in our recipes, so never planned or bought.
    const otherZone = others.length ? `<section class="card zone"><h2>Other food</h2><p class="small muted" style="margin:2px 0 8px">Not in our recipes · Avo doesn't plan with these yet. Tap to edit.</p>
      <div class="baskets">${others.map(otherTile).join('')}</div></section>` : '';
    const zones = ZONES.map(([zone, title]) => {
      const list = foods.filter(f => f.zone === zone);
      const html = list.length ? `<section class="card zone"><h2>${title}</h2><div class="baskets">${list.map(basket).join('')}</div></section>` : '';
      return zone === 'shelf' ? html + otherZone : html;
    }).join('');
    $view.innerHTML = `${head}<section class="card"><h2>Add to your kitchen</h2>${addButtons}</section>${banner}${foods.length || others.length ? `
      <p class="small muted" style="margin:10px 20px 0">Tap an ingredient to edit its current quantity. Full basket: enough for the rest of this week's meals · one: running low · empty: buy it.</p>${zones}`
      : `<div class="empty">${avo('happy', { width: 120 })}<p>Your kitchen is empty. Scan your fridge or add what you have, and Avo will track it as you cook.</p></div>`}`;
    $view.querySelectorAll('[data-other]').forEach(b => b.onclick = () => openOtherSheet({ item: others.find(o => o.id === b.dataset.other) }));
    $view.querySelectorAll('[data-edit-pantry]').forEach(b => b.onclick = () => editPantryQuantity(foods.find(f => f.id === b.dataset.editPantry)));
    const undo = document.getElementById('undo-log');
    if (undo) undo.onclick = async () => {
      undo.disabled = true;
      try { await api.undoMeal({ date: last.date, meal: last.meal, plan_version: t.plan_version }); toast(`Removed ${last.meal} log · put back on your shelf`); route(); }
      catch (e) { toastError(e); route(); }
    };
  } else {
    const leftToBuy = buy.reduce((sum, f) => sum + (f.row?.estimated_cost || 0), 0);
    const unpriced = buy.some(f => f.row && f.row.estimated_cost === null);
    const budget = g.budget;
    const over = budget && leftToBuy > budget;
    const row = f => {
      const meals = [...new Map((f.row?.meals || []).map(x => [`${x.date}${x.meal}`, mealLabel(x)])).values()];
      const amount = f.spice ? 'Need it' : `Buy ${formatAmount(f.row.to_buy, f.unit)}${f.have > 0 ? ` · have ${formatAmount(f.have, f.unit)}` : ''}`;
      return `<div class="buy-row" data-id="${esc(f.id)}"><label class="buy-main"><input type="checkbox" data-tick="${esc(f.id)}" aria-label="Bought ${esc(f.label)}">
          <span class="buy-text"><b>${esc(f.label)}</b><span class="small">${esc(amount)}</span>
          ${meals.length ? `<span class="small muted">${esc(meals.slice(0, 3).join(', '))}${meals.length > 3 ? ` +${meals.length - 3}` : ''}</span>` : ''}</span>
          <span class="buy-cost">${f.row?.estimated_cost === null ? 'price?' : money(f.row?.estimated_cost)}</span><span class="buy-emoji" aria-hidden="true">${f.emoji}</span></label>
        <div class="bought-step" hidden></div></div>`;
    };
    const groups = SECTIONS.map(([section, title]) => {
      const list = buy.filter(f => f.section === section);
      return list.length ? `<h3 class="sec">${title}</h3>${list.map(row).join('')}` : '';
    }).join('');
    const bought = state.bought.length ? `<section class="card"><h2>Bought</h2>${state.bought.map((b, i) => `<div class="buy-row done"><div class="buy-main">
        <span class="buy-text"><b>${esc(b.name)}</b><span class="small">Put ${esc(b.spice ? 'on the spice rack' : formatAmount(b.quantity, b.unit) + ' on the shelf')}</span></span>
        <button class="ghost" type="button" data-unbuy="${i}">Undo</button><span class="buy-emoji" aria-hidden="true">${b.emoji}</span></div></div>`).join('')}</section>` : '';
    $view.innerHTML = `${head}
      <section class="card budget"><div class="row-between"><div><p class="small muted" style="margin:0;font-weight:700">Left to buy</p>
        <p style="margin:2px 0 0;font-size:30px;font-weight:800;${over ? 'color:var(--coral)' : ''}">${money(leftToBuy)}${unpriced ? '<span class="small muted"> + unpriced</span>' : ''}</p></div>
        ${budget ? `<span class="verdict ${over ? 'bad' : 'ok'}">of ${money(budget)} weekly budget</span>` : ''}</div>
        ${budget ? `<div class="bar" style="margin-top:10px"><b style="width:${Math.min(100, leftToBuy / budget * 100).toFixed(1)}%;background:${over ? 'var(--coral)' : 'var(--green)'}"></b></div>` : ''}
        <p class="sub" style="margin:8px 0 0">For meals not yet eaten from today on, after what's on your shelves. Scenario prices, not store totals.</p></section>
      ${!g.plan_version ? `<div class="empty">${avo('happy', { width: 110 })}<p>Save a plan for this week and your shopping list shows up here.</p><a class="pill primary" href="#/week" style="text-decoration:none">Go to week</a></div>`
        : `<section class="card">${groups || '<p class="muted" style="margin:0">Everything for the rest of the week is on your shelves. 🎉</p>'}</section>`}${bought}`;

    $view.querySelectorAll('[data-tick]').forEach(box => box.onchange = () => {
      const f = foods.find(x => x.id === box.dataset.tick);
      const panel = box.closest('.buy-row').querySelector('.bought-step');
      panel.hidden = !box.checked;
      if (!box.checked) { panel.innerHTML = ''; return; }
      let qty = f.spice ? Math.max(1, Math.ceil(f.row?.required || 1)) : Math.round(f.row.to_buy * 100) / 100;
      const draw = () => {
        panel.innerHTML = f.spice ? `<button class="pill primary" type="button" data-shelve>Put on the spice rack</button>`
          : `<p class="small" style="margin:0 0 6px;font-weight:800">How much did you buy?</p><div class="row-between">
            <div class="stepper qty"><button type="button" data-d="-1" aria-label="Less">−</button><input type="number" min="0" step="any" value="${qty}" aria-label="Amount bought in ${esc(f.unit)}"><span class="unit">${esc(f.unit)}</span><button type="button" data-d="1" aria-label="More">+</button></div>
            <button class="pill primary" type="button" data-shelve ${qty > 0 ? '' : 'disabled'}>Put on shelf</button></div>`;
        panel.querySelectorAll('[data-d]').forEach(b => b.onclick = () => { const st = stepFor(f.unit, qty); qty = Math.max(0, Math.round((qty + st * +b.dataset.d) * 100) / 100); draw(); });
        const input = panel.querySelector('input');
        if (input) input.oninput = () => { qty = Math.max(0, +input.value || 0); panel.querySelector('[data-shelve]').disabled = !(qty > 0); };
        panel.querySelector('[data-shelve]').onclick = async e => {
          e.currentTarget.disabled = true;
          const add = { ingredient_id: f.id, quantity: qty, unit: f.unit };
          try {
            await changePantry(items => mergePantry(items, [add]));
            state.bought.unshift({ ...add, name: f.label, emoji: f.emoji, spice: f.spice });
            await route();
            toast(`${f.emoji} ${f.label} is on your shelf`, { action: 'Undo', onAction: () => unbuy(0) });
          } catch (err) { toastError(err); route(); }
        };
      };
      draw();
    });
    $view.querySelectorAll('[data-unbuy]').forEach(b => b.onclick = () => unbuy(+b.dataset.unbuy));
  }
  $view.querySelectorAll('[data-scan]').forEach(b => b.onclick = openScanSheet);
  $view.querySelectorAll('[data-manual]').forEach(b => b.onclick = openAddManual);
}

async function editPantryQuantity(food) {
  // Reopening after a stale write must show the current stock, not the old tile snapshot.
  try {
    const latest = await api.pantry();
    const item = latest.items.find(i => i.ingredient_id === food.id);
    food = {...food, have: item?.quantity || 0};
  } catch (err) { toastError(err); return; }
  openSheet(`<h2>Edit ${esc(food.label)}</h2>
    <p class="small muted">Set the total you have now, not an amount to add. Use 0 when it is gone.</p>
    <label for="pantry-total">Current quantity (${esc(food.unit)})</label>
    <input id="pantry-total" type="number" min="0" step="any" value="${food.have}" inputmode="decimal">
    <p class="small muted">Keep raw, cooked and canned amounts separate. Unit: ${esc(food.unit)}.</p>
    <p id="pantry-edit-error" role="alert"></p>
    <div class="choices"><button class="pill" id="pantry-cancel">Cancel</button><button class="pill primary" id="pantry-save">Save quantity</button></div>`, sheet => {
    sheet.querySelector('#pantry-cancel').onclick = closeSheet;
    sheet.querySelector('#pantry-save').onclick = async e => {
      const input = sheet.querySelector('#pantry-total');
      const error = sheet.querySelector('#pantry-edit-error');
      error.textContent = '';
      const quantity = input.value === '' ? NaN : Number(input.value);
      e.currentTarget.disabled = true;
      try {
        await changePantry(items => replacePantryQuantity(items, food.id, quantity, food.unit, food.have));
        closeSheet();
        await route();
        toast(`Saved ${formatAmount(quantity, food.unit)} ${food.label}`);
      } catch (err) {
        error.textContent = err.message || 'Could not save this quantity. Please try again.';
        sheet.querySelector('#pantry-save').disabled = false;
      }
    };
  });
}

async function unbuy(index) {
  const b = state.bought[index];
  if (!b) return;
  try {
    await changePantry(items => subtractPantry(items, [b]));
    state.bought.splice(index, 1);
    toast(`Took ${b.name} back off the shelf`);
  } catch (e) { toastError(e); }
  route();
}

// ---------- scan & add manually ----------
function openScanSheet() {
  if (scanState.pending) return;
  if (scanState.photo?.error) { showScanFailure(scanState.photo.error); return; }
  openSheet(`<h2>Add to your kitchen</h2><p class="muted small" style="margin:4px 0 14px">Avo suggests items from a photo; you confirm amounts before anything is saved.</p>
    <label class="scan-choice"><input type="file" accept="image/*" id="scan-file" class="sr-only">
      <span class="sc-icon">📷</span><span><b>Scan with camera</b><span class="small muted">Take a photo of your fridge or groceries</span></span></label>
    <button class="scan-choice" type="button" id="scan-manual"><span class="sc-icon">✍️</span><span><b>Add manually</b><span class="small muted">Search for an ingredient and set the amount</span></span></button>`, sheet => {
    sheet.querySelector('#scan-file').onchange = e => { const file = e.target.files?.[0]; if (file) scanPhoto(file); };
    sheet.querySelector('#scan-manual').onclick = openAddManual;
  });
}

// Downscale on the device: phone photos are often over the 5 MB limit; JPEG also avoids HEIC.
async function prepareImage(file) {
  const url = URL.createObjectURL(file);
  try {
    const img = await new Promise((resolve, reject) => { const i = new Image(); i.onload = () => resolve(i); i.onerror = reject; i.src = url; });
    const canvas = max => {
      const scale = Math.min(1, max / Math.max(img.naturalWidth, img.naturalHeight));
      const c = document.createElement('canvas');
      c.width = Math.round(img.naturalWidth * scale); c.height = Math.round(img.naturalHeight * scale);
      c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
      return c;
    };
    const blob = await new Promise(resolve => canvas(1600).toBlob(resolve, 'image/jpeg', 0.85));
    return { blob, thumb: canvas(360).toDataURL('image/jpeg', 0.7) };
  } catch {
    throw new ApiError(415, "This photo format can't be read here. Try a JPEG or PNG.");
  } finally { URL.revokeObjectURL(url); }
}

const scanState = {pending: false, photo: null, cooldownUntil: 0};
let scanRetryTimer;

function updateScanRetry() {
  clearTimeout(scanRetryTimer);
  const button = document.getElementById('scan-retry');
  if (!button) return;
  const seconds = Math.max(0, Math.ceil((scanState.cooldownUntil - Date.now()) / 1000));
  button.disabled = scanState.pending || seconds > 0;
  button.textContent = seconds ? `Retry photo in ${seconds}s` : 'Retry this photo';
  if (seconds) scanRetryTimer = setTimeout(updateScanRetry, 1000);
}

function showScanFailure(error) {
  const canRetry = scanState.photo && (error.retryable || [0, 502, 504].includes(error.status));
  const message = error instanceof ApiError ? error.message : 'This photo could not be processed. Try another photo or add ingredients manually.';
  openSheet(`<h2>Photo recognition unavailable</h2><p>${esc(message)}</p>
    ${error.requestId ? `<p class="small muted">Reference: ${esc(error.requestId)}</p>` : ''}
    ${scanState.photo ? '<p class="small muted">Your selected photo is kept in this tab for retry. Nothing was added to your kitchen.</p>' : ''}
    <div class="actions">${canRetry ? '<button type="button" class="pill primary" id="scan-retry">Retry this photo</button>' : ''}
    <button type="button" class="pill" id="scan-fallback">Add manually</button>
    <button type="button" class="pill" id="scan-another">Choose another photo</button>
    <button type="button" class="pill" id="scan-discard">Discard photo</button></div>`, sheet => {
    const retry = sheet.querySelector('#scan-retry');
    if (retry) retry.onclick = () => scanPhoto();
    sheet.querySelector('#scan-fallback').onclick = () => { scanState.photo = null; openAddManual(); };
    sheet.querySelector('#scan-another').onclick = () => { scanState.photo = null; openScanSheet(); };
    sheet.querySelector('#scan-discard').onclick = () => { scanState.photo = null; closeSheet(); };
  });
  updateScanRetry();
}

async function scanPhoto(file) {
  if (scanState.pending) return;
  scanState.pending = true;
  busy('Avo is looking at your photo… A busy service may need one retry.', 'happy');
  try {
    if (file) { scanState.photo = null; scanState.photo = await prepareImage(file); }
    if (!scanState.photo) { closeSheet(); return; }
    const remaining = Math.ceil((scanState.cooldownUntil - Date.now()) / 1000);
    if (remaining > 0) throw new ApiError(429, 'Photo recognition is cooling down. You can add ingredients manually.', '',
      {retryable: true, retry_after: remaining});
    const { blob, thumb } = scanState.photo;
    const res = await api.recognize(blob);
    await ensureCatalog();
    await loadChat();
    const rows = (res.items || []).map(item => {
      const ing = item.ingredient_id ? state.ingredients[item.ingredient_id] : null;
      return { name: item.name, note: item.note || '', ingredient_id: ing ? item.ingredient_id : null, include: !!ing, quantity: null, unit: ing?.unit || '',
        mode: ing ? 'catalog' : null, suggestions: ing ? null : (item.suggestions || []), otherQty: null, otherUnit: 'count' };
    });
    const matched = rows.filter(r => r.ingredient_id).length;
    state.chat.messages.push({ who: 'me', image: thumb });
    state.chat.messages.push({ who: 'avo', scan: { rows, saved: null, skipped: false }, text: !rows.length
      ? "I couldn't spot any food in that photo. Try a closer shot, or add items manually."
      : `I spotted ${rows.length} item${rows.length === 1 ? '' : 's'}${matched < rows.length ? ` (${matched} match our recipes)` : ''}. I can't tell amounts from a photo, so add how much you have, then save.` });
    scanState.photo = null;
    closeSheet();
    if (location.hash === '#/avo') route(); else location.hash = '#/avo';
  } catch (e) {
    if (e.retryable && e.retryAfter > 0) scanState.cooldownUntil = Math.max(scanState.cooldownUntil, Date.now() + e.retryAfter * 1000);
    if (scanState.photo) scanState.photo.error = e;
    showScanFailure(e);
  } finally {
    scanState.pending = false;
    updateScanRetry();
  }
}

async function openAddManual() {
  await ensureCatalog();
  let pantry;
  try { pantry = await api.pantry(); } catch (e) { toastError(e); return; }
  const have = pantryMap(pantry.items);
  const all = Object.entries(state.ingredients).map(([id, ing]) => ({ ...foodInfo(id, ing), full: String(ing.name || id).split(' / ').pop().split(';')[0] }))
    .sort((a, b) => a.full.localeCompare(b.full));
  let query = '', pick = null, qty = 0;
  const results = () => {
    const q = query.trim().toLowerCase();
    if (!q) return '<p class="small muted" style="margin:10px 2px">Type to search the ingredients our recipes use.</p><button type="button" class="am-other" data-as-other>Not in the list? <b>Add as other food</b></button>';
    const list = all.filter(f => f.full.toLowerCase().includes(q) || f.id.includes(q.replace(/\s+/g, '_'))).slice(0, 8);
    return list.length ? list.map(f => `<button type="button" class="am-item" data-am="${esc(f.id)}"><span>${f.emoji}</span><span class="am-name">${esc(f.full)}</span>
        <span class="small muted">${(have[f.id] || 0) > 0 ? (f.spice ? 'have' : 'have ' + esc(formatAmount(have[f.id], f.unit))) : esc(f.unit)}</span></button>`).join('')
      + `<button type="button" class="am-other" data-as-other>Not in the list? <b>Add as other food</b></button>`
      : `<p class="small muted" style="margin:10px 2px">No matching ingredient in our recipes.</p>
        <button type="button" class="pill primary block" data-as-other>🍽️ Add “${esc(query.trim())}” as other food</button>`;
  };
  const picked = () => {
    const now = have[pick.id] || 0;
    if (pick.spice) return `<div class="am-pick"><p class="am-title">${pick.emoji} ${esc(pick.full)}</p>
      <p class="small muted">${now > 0 ? 'Already on your spice rack.' : 'Spices are tracked as have / don\'t have.'}</p>
      <div class="actions"><button class="pill" type="button" id="am-back">Back</button><button class="pill primary" type="button" id="am-add" ${now > 0 ? 'disabled' : ''}>Add to kitchen</button></div></div>`;
    return `<div class="am-pick"><p class="am-title">${pick.emoji} ${esc(pick.full)}</p>
      <div class="stepper qty" style="justify-content:center;margin:12px 0"><button type="button" data-d="-1" aria-label="Less">−</button>
        <input type="number" min="0" step="any" value="${qty}" id="am-qty" aria-label="Amount in ${esc(pick.unit)}"><span class="unit">${esc(pick.unit)}</span><button type="button" data-d="1" aria-label="More">+</button></div>
      <p class="center small" id="am-after">You have ${esc(formatAmount(now, pick.unit))} → <b>${esc(formatAmount(now + qty, pick.unit))}</b> after</p>
      <div class="actions"><button class="pill" type="button" id="am-back">Back</button><button class="pill primary" type="button" id="am-add" ${qty > 0 ? '' : 'disabled'}>Add to kitchen</button></div></div>`;
  };
  const draw = () => {
    openSheet(`<h2>Add manually</h2>${pick ? picked() : `<input type="search" id="am-q" placeholder="Search ingredients" autocomplete="off" value="${esc(query)}" aria-label="Search ingredients" style="margin-top:12px">
      <div class="am-results" id="am-results">${results()}</div>`}`, sheet => {
      const q = sheet.querySelector('#am-q');
      if (q) {
        q.focus(); q.setSelectionRange(q.value.length, q.value.length);
        q.oninput = () => { query = q.value; sheet.querySelector('#am-results').innerHTML = results(); bindResults(sheet); };
        bindResults(sheet);
      }
      const back = sheet.querySelector('#am-back'); if (back) back.onclick = () => { pick = null; draw(); };
      sheet.querySelectorAll('[data-d]').forEach(b => b.onclick = () => { qty = Math.max(0, Math.round((qty + stepFor(pick.unit, qty) * +b.dataset.d) * 100) / 100); draw(); });
      const input = sheet.querySelector('#am-qty');
      if (input) input.oninput = () => {
        qty = Math.max(0, +input.value || 0);
        const now = have[pick.id] || 0;
        sheet.querySelector('#am-after').innerHTML = `You have ${esc(formatAmount(now, pick.unit))} → <b>${esc(formatAmount(now + qty, pick.unit))}</b> after`;
        sheet.querySelector('#am-add').disabled = !(qty > 0);
      };
      const add = sheet.querySelector('#am-add');
      if (add) add.onclick = async () => {
        add.disabled = true;
        const amount = pick.spice ? 1 : qty;
        try {
          await changePantry(items => mergePantry(items, [{ ingredient_id: pick.id, quantity: amount, unit: pick.unit }]));
          closeSheet();
          toast(`${pick.emoji} Added ${pick.spice ? pick.name : formatAmount(amount, pick.unit) + ' ' + pick.name.toLowerCase()} to your kitchen`);
          if (location.hash.startsWith('#/kitchen')) route();
        } catch (e) { toastError(e); add.disabled = false; }
      };
    });
  };
  const bindResults = sheet => {
    sheet.querySelectorAll('[data-am]').forEach(b => b.onclick = () => {
      pick = all.find(f => f.id === b.dataset.am); qty = stepFor(pick.unit, 0); draw();
    });
    const other = sheet.querySelector('[data-as-other]');
    if (other) other.onclick = () => openOtherSheet({ name: query.trim(), back: draw });
  };
  draw();
}

// ================= ME =================
setOtherFoodDeps({ openSheet, closeSheet, toast, toastError, changePantry, route: () => route(), prepareImage });
async function refreshCatalog() { state.catalog = null; state.recipes = {}; await ensureCatalog(); }
const pageCtx = () => ({ toast, toastError, catalog: async () => { await ensureCatalog(); return state; }, refreshCatalog,
  ingredients: () => state.ingredients, takePrefill: () => { const p = state.dishPrefill; state.dishPrefill = null; return p; } });
const renderMe = () => renderProfile(pageCtx());
const renderDish = async arg => { await ensureCatalog(); return renderDishPage(arg, pageCtx()); };

// ================= ASK AVO =================
function storedChatId() { try { return localStorage.getItem('pp-chat-id'); } catch { return null; } }
function storeChatId(id) { try { localStorage.setItem('pp-chat-id', id); } catch { /* storage unavailable */ } }

// Restores saved text history once. Scan cards and photos are client-side only in v0 and are lost on reload.
async function loadChat() {
  const c = state.chat;
  if (c.loaded) return;
  c.loaded = true;
  const id = storedChatId();
  if (!id || c.messages.length) return;
  try {
    const h = await api.chatHistory(id);
    c.id = h.conversation_id; c.version = h.version;
    c.messages = (h.messages || []).map(m => ({ who: m.role === 'user' ? 'me' : 'avo', text: m.content }));
  } catch { /* expired or missing conversation: start fresh */ }
}

async function renderAvo() {
  await ensureCatalog();
  await loadChat();
  const ctx = state.chat.context;
  $view.innerHTML = `<header class="top"><div class="avo-head">${avoAvatar(48)}<div><p class="kicker">Your meal sidekick</p><h1 style="font-size:24px">Ask Avo</h1></div></div></header>
    <div class="chat" id="chat"></div>
    <form class="chat-input" id="chat-form">${ctx ? `<div class="ctx-chip"><span>Changing: ${esc(ctx.label)} · ${esc(ctx.title)}</span><button type="button" id="ctx-clear" aria-label="Stop changing this meal">×</button></div>` : ''}
      <div class="chat-row"><input id="chat-text" autocomplete="off" ${ctx ? '' : 'placeholder="Ask about today\'s meals or a swap…"'} aria-label="Message Avo" maxlength="1200">
      <button class="pill primary" type="submit">Send</button></div></form>`;
  drawChat();
  document.getElementById('chat-form').onsubmit = submitChat;
  const clear = document.getElementById('ctx-clear');
  if (clear) clear.onclick = () => { state.chat.context = null; renderAvo(); };
  if (ctx) document.getElementById('chat-text').focus();
  bindScanCards(document.getElementById('chat'));
}

// A scan row is one of: matched to the catalog, kept as other food, ignored, or undecided (grey).
// Undecided rows are simply not saved; they never block the save button.
const scanReady = scan => {
  const chosen = scan.rows.filter(r => r.mode === 'catalog' && r.include && r.ingredient_id);
  const others = scan.rows.filter(r => r.mode === 'other');
  const missing = chosen.filter(r => !(r.quantity > 0)).length + others.filter(r => !(r.otherQty > 0) || !r.name.trim()).length;
  return { chosen, others, missing, count: chosen.length + others.length };
};
const saveLabel = n => `Save ${n} to kitchen`;
const sameFood = (a, b) => a.trim().toLowerCase().replace(/e?s$/, '') === b.trim().toLowerCase().replace(/e?s$/, '');

function scanRow(r, i, j) {
  const key = `${i}:${j}`;
  if (r.mode === 'ignore') return `<div class="scan-row ignored"><span class="semoji">❔</span><span class="sname">${esc(r.name)}<small>Ignored — not saved</small></span>
    <button type="button" class="ghost" data-undo-row="${key}">Undo</button></div>`;
  if (r.mode === 'other') return `<div class="scan-row other${r.otherQty > 0 ? '' : ' need'}"><span class="semoji">🍽️</span>
    <span class="sname"><input class="sname-input" type="text" maxlength="80" data-oname="${key}" value="${esc(r.name)}" aria-label="Food name"><small>Other food · shown in Kitchen, not planned</small></span>
    <span class="stepper qty"><button type="button" data-oqd="${key}:-1" aria-label="Less">−</button><input type="number" min="0" step="any" data-oqty="${key}" value="${r.otherQty ?? ''}" placeholder="?" aria-label="Amount of ${esc(r.name)}"><button type="button" data-oqd="${key}:1" aria-label="More">+</button></span>
    <select class="sunit" data-ounit="${key}" aria-label="Unit for ${esc(r.name)}">${OTHER_UNITS.map(u => `<option value="${u}" ${u === r.otherUnit ? 'selected' : ''}>${u}</option>`).join('')}</select>
    <button type="button" class="ghost" data-undo-row="${key}" aria-label="Choose again for ${esc(r.name)}">↺</button></div>`;
  if (r.mode === 'catalog' && !r.choosing) {
    const info = foodInfo(r.ingredient_id, state.ingredients[r.ingredient_id]);
    const need = r.include && !(r.quantity > 0);
    return `<div class="scan-row${need ? ' need' : ''}${r.include ? '' : ' skip'}"><input type="checkbox" data-inc="${key}" ${r.include ? 'checked' : ''} aria-label="Include ${esc(info.name)}">
      <span class="semoji">${info.emoji}</span><span class="sname">${esc(info.name)}<small>${sameFood(r.name, info.name) ? '' : `Scanned as “${esc(r.name)}” · `}<button type="button" class="linkish" data-change="${key}">Change</button>${r.note ? ` · ${esc(r.note)}` : ''}</small></span>
      <span class="stepper qty"><button type="button" data-qd="${key}:-1" aria-label="Less">−</button><input type="number" min="0" step="any" data-qty="${key}" value="${r.quantity ?? ''}" placeholder="?" aria-label="Amount of ${esc(info.name)} in ${esc(info.unit)}"><span class="unit">${esc(info.unit)}</span><button type="button" data-qd="${key}:1" aria-label="More">+</button></span></div>`;
  }
  // Undecided (grey), or a matched row being changed: edit the name, then match / keep / ignore.
  const chips = (r.suggestions || []).map(s => {
    const info = foodInfo(s.ingredient_id, state.ingredients[s.ingredient_id]);
    return `<button type="button" class="chip" data-match="${key}" data-id="${esc(s.ingredient_id)}">${info.emoji} ${esc(info.name)} <small>· ${esc(s.unit)}</small></button>`;
  }).join('');
  return `<div class="scan-row choose"><span class="semoji">❔</span><div class="schoose">
    <input class="sname-input" type="text" maxlength="80" data-name="${key}" value="${esc(r.name)}" aria-label="Food name — edit to find a better match">
    <small>${r.choosing ? 'Pick a different match:' : 'Not in our recipes. Match it, keep it as other food, or ignore it.'}</small>
    <div class="chips schips">${r.loading ? '<span class="small muted">Looking for matches…</span>' : chips || '<span class="small muted">No close match in our recipes.</span>'}</div>
    <div class="sacts"><button type="button" class="pill" data-keep="${key}">🍽️ Keep as other food</button>
      <button type="button" class="pill" data-ignore="${key}">Ignore</button>
      ${r.choosing ? `<button type="button" class="ghost" data-unchange="${key}">Cancel</button>` : ''}</div></div></div>`;
}

function scanCard(m, i) {
  const scan = m.scan;
  if (scan.saved !== null) return `<div class="scan-done">Saved ${scan.saved} item${scan.saved === 1 ? '' : 's'} to your kitchen ✓ · <a href="#/kitchen">View shelves</a></div>`;
  if (scan.skipped) return '<div class="scan-done muted">Skipped — nothing was saved.</div>';
  if (!scan.rows.length) return '';
  const { count, missing } = scanReady(scan);
  return `<div class="scan-card" data-scan="${i}">${scan.rows.map((r, j) => scanRow(r, i, j)).join('')}
    <p class="small scan-hint" ${missing ? '' : 'hidden'}>Add an amount for each highlighted item, or uncheck it.</p>
    <div class="actions"><button class="pill" type="button" data-scan-skip="${i}">Skip</button>
      <button class="pill primary" type="button" data-scan-save="${i}" ${count && !missing ? '' : 'disabled'}>${saveLabel(count)}</button></div></div>`;
}

// Scan card controls are bound once on the chat box, so typing an amount never re-renders the chat.
function bindScanCards(box) {
  if (!box) return;
  const at = key => { const [i, j] = key.split(':').map(Number); return { i, row: state.chat.messages[i]?.scan?.rows[j] }; };
  const refresh = i => {
    const el = box.querySelector(`[data-scan="${i}"]`);
    if (!el) return;
    const { count, missing } = scanReady(state.chat.messages[i].scan);
    el.querySelectorAll('.scan-row').forEach((rowEl, j) => {
      const r = state.chat.messages[i].scan.rows[j];
      if (r.mode === 'catalog' && !r.choosing) {
        rowEl.classList.toggle('need', r.include && !(r.quantity > 0));
        rowEl.classList.toggle('skip', !r.include);
      } else if (r.mode === 'other') rowEl.classList.toggle('need', !(r.otherQty > 0));
    });
    el.querySelector('.scan-hint').hidden = !missing;
    const save = el.querySelector('[data-scan-save]');
    save.disabled = !count || !!missing;
    save.textContent = saveLabel(count);
  };
  const redraw = () => drawChat(false);
  const findSuggestions = async row => {
    row.loading = true; redraw();
    try { row.suggestions = (await api.suggestIngredients([row.name])).suggestions[row.name] || []; }
    catch { row.suggestions = []; }
    row.loading = false; redraw();
  };
  box.addEventListener('input', e => {
    const d = e.target.dataset;
    if (d.qty) { const { i, row } = at(d.qty); const v = e.target.value.trim(); row.quantity = v === '' ? null : Math.max(0, +v || 0); refresh(i); }
    else if (d.oqty) { const { i, row } = at(d.oqty); const v = e.target.value.trim(); row.otherQty = v === '' ? null : Math.max(0, +v || 0); refresh(i); }
    else if (d.oname) { const { i, row } = at(d.oname); row.name = e.target.value; refresh(i); }
  });
  box.addEventListener('change', e => {
    const d = e.target.dataset;
    if (d.inc) { const { i, row } = at(d.inc); row.include = e.target.checked; refresh(i); }
    else if (d.ounit) { at(d.ounit).row.otherUnit = e.target.value; }
    else if (d.name) {
      // An edited name gets fresh suggestions from the same deterministic matcher.
      const { row } = at(d.name);
      const name = e.target.value.trim();
      if (name && name !== row.name) { row.name = name; findSuggestions(row); }
    }
  });
  box.addEventListener('keydown', e => { if (e.key === 'Enter' && e.target.dataset.name) e.target.blur(); });
  box.addEventListener('click', async e => {
    const t = e.target.closest('button');
    if (!t) return;
    const d = t.dataset;
    if (d.qd || d.oqd) {
      const [i, j, dir] = (d.qd || d.oqd).split(':');
      const { row } = at(`${i}:${j}`);
      if (d.qd) {
        const now = row.quantity || 0;
        row.quantity = Math.max(0, Math.round((now + stepFor(row.unit, now) * +dir) * 100) / 100);
        box.querySelector(`[data-qty="${i}:${j}"]`).value = row.quantity;
      } else {
        const now = row.otherQty || 0;
        row.otherQty = Math.max(0, Math.round((now + stepFor(row.otherUnit, now) * +dir) * 100) / 100);
        box.querySelector(`[data-oqty="${i}:${j}"]`).value = row.otherQty;
      }
      refresh(+i);
      return;
    }
    if (d.match) {
      const { row } = at(d.match);
      const ing = state.ingredients[d.id];
      Object.assign(row, { mode: 'catalog', ingredient_id: d.id, unit: ing?.unit || '', include: true, quantity: null, choosing: false });
      redraw(); return;
    }
    if (d.keep) { Object.assign(at(d.keep).row, { mode: 'other', ingredient_id: null, choosing: false, otherQty: 1, otherUnit: 'count' }); redraw(); return; }
    if (d.ignore) { Object.assign(at(d.ignore).row, { mode: 'ignore', ingredient_id: null, choosing: false }); redraw(); return; }
    if (d.undoRow) { Object.assign(at(d.undoRow).row, { mode: null }); redraw(); return; }
    if (d.change) {
      const { row } = at(d.change);
      row.choosing = true;
      if (!row.suggestions) await findSuggestions(row); else redraw();
      return;
    }
    if (d.unchange) { at(d.unchange).row.choosing = false; redraw(); return; }
    if (d.scanSkip !== undefined) { state.chat.messages[+d.scanSkip].scan.skipped = true; redraw(); return; }
    if (d.scanSave !== undefined) {
      const scan = state.chat.messages[+d.scanSave].scan;
      const { chosen, others, missing, count } = scanReady(scan);
      if (!count || missing) return;
      t.disabled = true; t.textContent = 'Saving…';
      try {
        await changePantry(
          items => mergePantry(items, chosen.map(r => ({ ingredient_id: r.ingredient_id, quantity: r.quantity, unit: state.ingredients[r.ingredient_id].unit }))),
          others.length ? other => mergeOther(other, others.map(r => ({ name: r.name.trim(), quantity: r.otherQty, unit: r.otherUnit }))) : null);
        scan.saved = count;
        api.event({ name: 'scan_saved', matched: chosen.length, other: others.length,
          ignored: scan.rows.filter(r => r.mode === 'ignore').length,
          undecided: scan.rows.length - chosen.length - others.length - scan.rows.filter(r => r.mode === 'ignore').length });
        redraw();
      } catch (err) { toastError(err); refresh(+d.scanSave); }
    }
  });
}

let chatRetryTimer;
function updateChatControls() {
  clearTimeout(chatRetryTimer);
  const form = document.getElementById('chat-form');
  if (!form) return;
  const c = state.chat;
  const seconds = Math.max(0, Math.ceil(((c.cooldownUntil || 0) - Date.now()) / 1000));
  const send = form.querySelector('button[type="submit"]');
  send.disabled = !!c.pending || seconds > 0;
  send.textContent = c.pending ? 'Sending…' : seconds ? `Wait ${seconds}s` : 'Send';
  const retry = document.getElementById('chat-retry');
  if (retry) {
    retry.disabled = !!c.pending || seconds > 0;
    retry.textContent = seconds ? `Retry message in ${seconds}s` : 'Retry message';
  }
  document.querySelectorAll('[data-chat-action]').forEach(b => { b.disabled = !!c.pending; });
  if (seconds) chatRetryTimer = setTimeout(updateChatControls, 1000);
}

function drawChat(scroll = true) {
  const box = document.getElementById('chat');
  if (!box) return;
  const c = state.chat;
  const intro = `<div class="msg">${avoAvatar(32)}<div class="text">Hi! I can show what's on your menu, swap one meal for a verified alternative, or work out a dish you feel like — try “tomato egg stir-fry tonight”. Every change is re-checked against your targets, and nothing is saved until you confirm.</div></div>`;
  box.innerHTML = intro + c.messages.map((m, i) => {
    if (m.who === 'me') return m.image ? `<div class="msg me"><img class="photo" src="${m.image}" alt="Your photo"></div>` : `<div class="msg me"><div class="text">${esc(m.text)}</div></div>`;
    return `<div class="msg${m.error ? ' err' : ''}">${avoAvatar(32)}<div style="min-width:0;flex:1"><div class="text">${esc(m.text)}</div>
      ${m.scan ? scanCard(m, i) : ''}
      ${m.custom ? customCard(m.custom, i) : ''}
      ${m.extra && !m.extra.done ? draftHtml(m.extra.draft, { take: m.extra.take, idx: i }) : ''}${m.extra?.done ? `<p class="small muted" style="margin:6px 0 0">${esc(m.extra.done)}</p>` : ''}
      ${m.summary ? summaryCard(m.summary) : ''}${m.proposal ? `<div style="margin-top:8px">${proposalBody(m.proposal)}
        ${m.proposal.assessment?.passed && m.proposal.replacement_found !== false && !m.done ? `<div class="actions"><button class="pill" type="button" data-skip="${i}">Not now</button>${m.pickMeal ? `<button class="pill" type="button" data-pick-meal="${i}">Pick ${esc(m.pickMeal)} myself</button>` : ''}<button class="pill primary" type="button" data-approve="${i}">Confirm &amp; save</button></div>` : ''}
        ${m.done ? `<p class="small muted" style="margin:6px 0 0">${esc(m.done)}</p>` : ''}</div>` : ''}</div></div>`;
  }).join('') + (c.pending ? `<div class="msg">${avoAvatar(32)}<div class="text muted" role="status">${c.directPending ? 'Checking your saved menu…' : 'Avo is working… Temporary model limits may take a little longer.'}</div></div>` : '')
    + (c.retry ? '<div class="actions"><button class="pill" type="button" id="chat-retry">Retry message</button></div>' : '')
    + (c.failed ? '<p class="small muted">You can use the quick actions below or <a href="#/today">choose a meal on Today</a>. Your typed request has not been changed.</p>' : '')
    + `<p class="small muted">Quick actions · available without AI</p><div class="suggest">
      <button class="chip" type="button" data-chat-action="summary_today">Today's menu</button>
      <button class="chip" type="button" data-chat-action="replace_dinner_today">Swap today's dinner</button>
      <button class="chip" type="button" data-chat-action="replace_lunch_tomorrow">Swap tomorrow's lunch</button>
      <button class="chip" type="button" id="chip-offplan">I had something off-plan</button></div>`;
  box.querySelectorAll('[data-chat-action]').forEach(b => b.onclick = () => sendQuickAction(b.dataset.chatAction));
  const offplan = document.getElementById('chip-offplan');
  if (offplan) offplan.onclick = () => { const input = document.getElementById('chat-text'); input.value = 'I had '; input.focus(); };
  const retry = document.getElementById('chat-retry');
  if (retry) retry.onclick = () => { if (c.retry) sendChat(c.retry.text, c.retry.payload); };
  updateChatControls();
  box.querySelectorAll('[data-approve]').forEach(b => b.onclick = async () => {
    const m = c.messages[+b.dataset.approve]; b.disabled = true;
    const ok = await approveProposal(m.proposal);
    m.done = ok ? 'Saved to your menu.' : 'Not saved.';
    if (ok) c.context = null;
    if (ok && !document.querySelector('.ctx-chip')) drawChat(); else renderAvo();
  });
  box.querySelectorAll('[data-skip]').forEach(b => b.onclick = () => {
    const m = c.messages[+b.dataset.skip];
    if (['extra_adjust', 'day_adjust'].includes(m.proposal?.kind)) api.event({ name: 'adjustment_dismissed', kind: m.proposal.kind });
    m.done = 'Kept your current menu.'; drawChat();
  });
  bindCustomCards(box);
  bindExtraCards(box);
  if (scroll) window.scrollTo({ top: document.body.scrollHeight, behavior: 'smooth' });
}

// ---------- Custom dish via chat (5c) ----------
// Stages: offer (a close dish exists) → estimating (hidden background draft) → ready (custom_meal proposal) → done;
// or failed / blocked with a way out. Cards are client-side; the draft and proposal live on the server.
const SOURCE_LABEL = { catalog: 'Catalog', usda: 'USDA', estimate: '≈ Avo', manual: 'Typed' };
const SOURCE_CLASS = { catalog: 'cat', usda: 'usda', estimate: 'est', manual: 'you', none: 'none' };
const sleep = ms => new Promise(r => setTimeout(r, ms));
const customDay = cm => (cm.date === (state.today?.date || isoDate(new Date())) ? 'Today' : DAY_LONG[(parseDate(cm.date).getDay() + 6) % 7]);
const customWhere = cm => (customDay(cm) === 'Today' ? `today's ${cm.meal}` : `${customDay(cm)} ${cm.meal}`);

async function runCustom(cm) {
  Object.assign(cm, { stage: 'estimating', error: null, proposal: null, done: null });
  drawChat(false);
  try {
    const draft = await api.createCustomDish({ dish_name: cm.dish_name, details: cm.details, date: cm.date, meal: cm.meal });
    cm.draftId = draft.id;
    for (let n = 0; n < 160; n++) {  // the server marks a stuck draft failed after 7 minutes
      await sleep(3000);
      const d = await api.dishDraft(cm.draftId);
      if (d.status === 'failed') { Object.assign(cm, { stage: 'failed', error: d.error }); break; }
      if (d.status === 'ready') { await proposeCustom(cm, false); break; }
    }
  } catch (e) { Object.assign(cm, { stage: 'failed', error: e.message || 'Avo couldn\'t finish this dish.' }); }
  drawChat(false);
}

async function proposeCustom(cm, accept) {
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      cm.proposal = await api.customMeal({ draft_id: cm.draftId, date: cm.date, meal: cm.meal, plan_version: cm.plan_version, accept_off_target: accept });
      cm.stage = cm.proposal.blocked ? 'blocked' : 'ready';
      cm.error = cm.proposal.blocked ? cm.proposal.search?.reason : null;
      return;
    } catch (e) {
      if (e.conflict && attempt === 0) { cm.plan_version = (await api.today(cm.date)).plan_version; continue; }
      Object.assign(cm, { stage: 'blocked', error: e.message, proposal: null });
      return;
    }
  }
}

function customCard(cm, i) {
  const name = esc(cm.dish_name);
  if (cm.stage === 'offer') {
    const meals = cm.meal_choices || [cm.meal];
    return `<div class="proposal ccard"><label class="small">Add to
      <select data-cmeal="${i}" aria-label="Meal to add dish to">${meals.map(meal =>
        `<option value="${esc(meal)}"${meal === cm.meal ? ' selected' : ''}>${esc(cap(meal))}</option>`).join('')}</select>
      <span class="muted"> · ${esc(customDay(cm))}</span></label><div class="actions">
      <button class="pill" type="button" data-cmine="${i}">No, make mine</button>
      <button class="pill primary" type="button" data-cuse="${i}">Use that</button></div></div>`;
  }
  if (cm.stage === 'estimating') return `<div class="proposal ccard est"><p style="margin:0">⏳ <b>${name}</b></p>
      <p class="small muted" style="margin:6px 0 0">Avo is drafting the lines and adding up the numbers. This can take a minute.</p></div>`;
  const editLink = cm.draftId && (cm.stage === 'ready' || cm.stage === 'blocked') ? `<a class="small" href="#/dish/d-${esc(cm.draftId)}">Edit lines</a>` : '';
  if (cm.stage === 'failed' || cm.stage === 'blocked') return `<div class="proposal ccard"><p class="small" style="margin:0;color:var(--coral)">${esc(cm.error || 'Avo couldn\'t finish this dish.')}</p>
      <div class="actions">${cm.stage === 'failed' ? `<button class="pill" type="button" data-cretry="${i}">Try again</button>` : editLink}
        <button class="pill" type="button" data-cself="${i}">Fill it in myself</button></div></div>`;
  if (cm.stage === 'done') return `<p class="small muted" style="margin:6px 0 0">${esc(cm.done)}</p>`;
  const p = cm.proposal, rec = p.custom_record, n = rec.nutrition_per_serving, f = p.fit, t = p.day_target;
  const kcal = rec.kcal_range_per_serving ? `≈ ${num(rec.kcal_range_per_serving[0])}–${num(rec.kcal_range_per_serving[1])}` : num(n.kcal);
  const chip = f.status === 'fits' ? '<span class="cstat ok">✓ In range</span>'
    : f.over_kcal ? `<span class="cstat over">▲ ${num(f.over_kcal)} over</span>`
    : f.under_kcal ? `<span class="cstat under">▼ ${num(f.under_kcal)} under</span>`
    : f.protein_short ? `<span class="cstat under">Protein short ${num(f.protein_short)} g</span>`
    : `<span class="cstat ${f.meal_share === 'high' ? 'over' : 'under'}">${f.meal_share === 'high' ? 'Large' : 'Small'} for ${esc(cm.meal)}</span>`;
  const reason = f.over_kcal ? `${num(f.over_kcal)} kcal over` : f.under_kcal ? `${num(f.under_kcal)} kcal under`
    : f.protein_short ? `protein short ${num(f.protein_short)} g` : f.meal_share === 'high' ? 'large portion' : 'small portion';
  const ok = p.replacement_found && p.assessment?.passed;
  const where = customWhere(cm);
  return `<div class="proposal ccard">
    <div class="row-between"><b style="font-size:16px">🍳 ${name}</b><span class="small muted">per serving</span></div>
    <p class="small" style="margin:2px 0 8px"><b>${kcal} kcal</b> · ${num(n.protein_g)} g protein · ${num(n.carbs_g)} g carbs · ${num(n.fat_g)} g fat</p>
    <ul class="clines">${rec.lines.map(l => `<li><span>${esc(l.name)} <span class="muted">${l.quantity ? `${num(l.quantity, 2)} ${esc(l.unit || '')}` : ''}${l.grams && l.unit !== 'g' ? ` · ${num(l.grams)} g` : ''}</span></span>
      <span><span class="src ${SOURCE_CLASS[l.source] || 'none'}">${SOURCE_LABEL[l.source] || l.source}</span> ${num(l.nutrition?.kcal)} kcal</span></li>`).join('')}</ul>
    <div class="row-between" style="margin-top:8px"><span class="small">${customDay(cm)} after it: <b>${num(f.day_kcal)}</b> kcal · target ${num(t.kcal_min)}–${num(t.kcal_max)}</span>${chip}</div>
    <label class="csave"><input type="checkbox" data-csave="${i}" ${cm.save ? 'checked' : ''}> Also save to My dishes</label>
    <div class="actions cacts"><button class="pill" type="button" data-cskip="${i}">Not now</button>
      ${ok ? `<button class="pill primary" type="button" data-cput="${i}">Put in ${esc(where)}</button>`
        : `<button class="pill anyway" type="button" data-canyway="${i}">Put in anyway · ${esc(reason)}</button>`}</div>
    <p class="small muted" style="margin:6px 0 0">${editLink ? `${editLink} · ` : ''}Nothing is saved until you confirm.</p></div>`;
}

function bindCustomCards(box) {
  const c = state.chat;
  const at = el => c.messages[+Object.values(el.dataset)[0]].custom;
  box.querySelectorAll('[data-cmeal]').forEach(select => select.onchange = () => {
    const cm = at(select);
    if (cm.meal_choices?.includes(select.value)) cm.meal = select.value;
  });
  box.querySelectorAll('[data-cmine],[data-cretry]').forEach(b => b.onclick = () => runCustom(at(b)));
  box.querySelectorAll('[data-cuse]').forEach(b => b.onclick = async () => {
    const cm = at(b);
    try {
      const t = await api.today(cm.date);
      const meal = t.meals.find(x => x.meal === cm.meal);
      if (!meal || meal.log || !t.changeable) throw new ApiError(409, 'That meal is no longer editable. Choose another meal.');
      await ensureCatalog();
      openSwapSheet(t, meal, { query: cleanTitle(cm.match.title), pick: cm.match.recipe_id });
    } catch (e) { toastError(e); }
  });
  box.querySelectorAll('[data-cself]').forEach(b => b.onclick = () => {
    const cm = at(b);
    state.dishPrefill = { name: cm.dish_name, meal: cm.meal };
    location.hash = '#/dish/new';
  });
  box.querySelectorAll('[data-csave]').forEach(b => b.onchange = () => { at(b).save = b.checked; });
  box.querySelectorAll('[data-cskip]').forEach(b => b.onclick = () => { Object.assign(at(b), { stage: 'done', done: 'Kept your current menu.' }); drawChat(false); });
  const put = async (b, accept) => {
    const cm = at(b);
    b.disabled = true; b.textContent = 'Saving…';
    if (accept) await proposeCustom(cm, true);
    const p = cm.proposal;
    if (!p || !p.replacement_found || !p.assessment?.passed) { drawChat(false); return; }
    const ok = await approveProposal(p, { save_dish: cm.save });
    if (ok) {
      await refreshCatalog();
      state.today = null;
      Object.assign(cm, { stage: 'done', done: `Saved. ${cap(customWhere(cm))} is now ${cm.dish_name}${accept ? ' · off target by your choice' : ''}${cm.save ? ' · also in My dishes' : ''}.` });
    } else await proposeCustom(cm, accept);
    drawChat(false);
  };
  box.querySelectorAll('[data-cput]').forEach(b => b.onclick = () => put(b, false));
  box.querySelectorAll('[data-canyway]').forEach(b => b.onclick = () => put(b, true));
}

// Off-plan log card in chat (stage 6): chat never writes; Log to today does, then Avo answers with the result.
function bindExtraCards(box) {
  const c = state.chat;
  box.querySelectorAll('[data-xtake]').forEach(b => b.onchange = () => { c.messages[+b.dataset.xtake].extra.take = b.checked; });
  box.querySelectorAll('[data-xedit]').forEach(b => b.onclick = async () => {
    const x = c.messages[+b.dataset.xedit].extra;
    const t = await api.today(x.date).catch(() => null);
    if (t) { x.done = 'Opened in the log sheet.'; drawChat(false); openExtraSheet(t, x.draft); }
  });
  box.querySelectorAll('[data-xlog]').forEach(b => b.onclick = async () => {
    const x = c.messages[+b.dataset.xlog].extra;
    b.disabled = true; b.textContent = 'Logging…';
    try {
      const plan_version = x.plan_version ?? (await api.today(x.date)).plan_version;
      const res = await api.logExtra(saveBody(x.draft, { date: x.date, plan_version, take: x.take }));
      x.done = `Logged ${x.draft.name} · ${kcalText(x.draft)}.`;
      state.today = null;
      c.messages.push({ who: 'avo', text: extraMessage(res) + (res.note ? ` ${res.note}` : ''), proposal: res.adjustment || null,
        pickMeal: res.adjustment ? res.next_meal : null, pickDate: x.date });
    } catch (e) { toastError(e); }
    drawChat();
  });
  box.querySelectorAll('[data-pick-meal]').forEach(b => b.onclick = () => {
    const m = c.messages[+b.dataset.pickMeal];
    m.done = 'Picking it yourself instead.';
    drawChat(false);
    pickMealMyself(m.pickMeal, m.pickDate);
  });
}

function summaryCard(ctx) {
  if (!ctx?.meals?.length) return '';
  return `<div class="proposal" style="margin-top:8px"><p class="small muted" style="margin:0 0 4px;font-weight:800">${esc(longDate(ctx.date))}</p>
    ${ctx.meals.map(m => `<div class="change"><span class="small muted" style="font-weight:800">${cap(m.meal)}${m.log ? ' · eaten ' + portionLabel(m.log.portion) : ''}</span>
      <span class="to">${esc(cleanTitle(m.title))} × ${num(m.servings, 2)}</span><span class="small muted">${num(m.planned.kcal)} kcal · ${num(m.planned.protein_g)} g protein</span></div>`).join('')}</div>`;
}

async function sendChat(text, retryPayload = null, action = null) {
  const c = state.chat;
  if (c.pending || (!action && Date.now() < (c.cooldownUntil || 0))) return;
  c.retry = null;
  c.messages.push({ who: 'me', text });
  // v0: chat cannot edit scan results, so corrections go back to the card.
  const lastAvo = [...c.messages].reverse().find(m => m.who === 'avo');
  if (!action && lastAvo?.scan && lastAvo.scan.saved === null && !lastAvo.scan.skipped && lastAvo.scan.rows.some(r => r.ingredient_id)) {
    c.messages.push({ who: 'avo', text: "I can't change scan results from chat yet. Uncheck an item or set its amount right in the card above, then tap Save — or Skip it to ask me something else." });
    drawChat();
    return;
  }
  c.pending = true; c.directPending = !!action; c.failed = false; drawChat();
  const ctx = c.context;
  const payload = action ? {action, version:c.version, conversation_id:c.id || undefined} : retryPayload || {
    text: ctx ? `For my ${ctx.meal} on ${ctx.date} (now ${ctx.title}): ${text}` : text,
    version: c.version, conversation_id: c.id || undefined, date: ctx?.date };
  try {
    // A swap started from a meal page names that meal and date, so Avo changes the right slot.
    const r = await (action ? api.chatAction(payload) : api.chat(payload));
    c.id = r.conversation_id; c.version = r.version; storeChatId(r.conversation_id);
    const custom = r.action === 'custom_dish' && r.custom ? { ...r.custom, stage: r.custom.match ? 'offer' : 'estimating', save: false } : null;
    const extra = r.action === 'log_extra' && r.extra ? { draft: r.extra, take: true, date: r.extra.date, plan_version: r.context?.plan_version ?? null } : null;
    c.messages.push({ who: 'avo', text: r.text, proposal: r.proposal, summary: r.action === 'summary' ? r.context : null, custom, extra });
    if (custom && custom.stage === 'estimating') runCustom(custom);
  } catch (e) {
    c.failed = true;
    let msg = e instanceof ApiError ? e.message : 'Something went wrong.';
    if (!action && e.retryable && e.retryAfter > 0) {
      c.cooldownUntil = Date.now() + e.retryAfter * 1000;
      c.retry = {text, payload};
      msg += ' Retry after the countdown.';
    }
    if (!action) msg += ' Your request was not applied. Use a quick action or choose a meal on Today.';
    if (e.requestId) msg += ` Reference: ${e.requestId}.`;
    if (e.conflict && c.id) { try { const h = await api.chatHistory(c.id); c.version = h.version; } catch { /* ignore */ } msg += ' Please send it again.'; }
    c.messages.push({ who: 'avo', text: msg, error: true });
  }
  c.pending = false; c.directPending = false; drawChat();
  return !c.failed;
}

function sendQuickAction(action) {
  const labels = {summary_today: "What's on my menu today?", replace_dinner_today: 'Swap my dinner',
    replace_lunch_tomorrow: "Swap tomorrow's lunch"};
  if (Object.hasOwn(labels, action)) return sendChat(labels[action], null, action);
}

async function submitChat(e) {
  e.preventDefault();
  const input = document.getElementById('chat-text');
  const draft = input.value;
  if (!draft.trim()) return;
  const sent = await sendChat(draft.trim());
  if (sent && input.value === draft) input.value = '';
}

// ================= router + nav =================
const NAV = [
  ['today', 'Today', '<path d="M3 11l9-7 9 7v9H3z"/>'],
  ['week', 'Week', '<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M3 10h18M8 3v4M16 3v4"/>'],
  null,
  ['kitchen', 'Kitchen', '<path d="M4 4h16v16H4zM4 12h16M9 8h1M9 16h1"/>'],
  ['me', 'Me', '<circle cx="12" cy="8" r="4"/><path d="M4 21c1-4 4-6 8-6s7 2 8 6"/>'],
];
function drawNav(active) {
  $nav.innerHTML = NAV.map(item => item
    ? `<a href="#/${item[0]}" ${item[0] === active ? 'aria-current="page"' : ''}><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${item[2]}</svg>${item[1]}</a>`
    : '<button class="plus" type="button" id="camera" aria-label="Add to kitchen: scan or add manually"><svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/></svg></button>').join('');
  document.getElementById('camera').onclick = openScanSheet;
}

// Floating Avo: every page except Ask Avo; CSS hides it while a sheet is open.
const $fab = document.createElement('a');
$fab.className = 'fab-avo';
$fab.href = '#/avo';
$fab.setAttribute('aria-label', 'Ask Avo');
$fab.innerHTML = avoAvatar(64);
document.body.appendChild($fab);

const ROUTES = { today: renderToday, week: renderWeek, kitchen: renderKitchen, me: renderMe, avo: renderAvo, meal: renderMeal, dish: renderDish,
  welcome: renderWelcome };

// First open: no profile set up and no plan yet -> onboarding. Checked once per page load.
let firstOpenChecked = false;
async function firstOpenRedirect() {
  if (firstOpenChecked) return false;
  firstOpenChecked = true;
  try {
    // Mode first: in demo mode this also makes sure the demo week exists before Today loads.
    state.mode = (await api.mode()).mode;
    if (state.mode === 'demo') return false;  // the demo never shows first-run setup
    const [profile, today] = await Promise.all([api.profile(), api.today()]);
    if (!profile.profile.onboarded_at && today.plan_status === 'none') { location.replace('#/welcome'); return true; }
  } catch { /* fall through to the requested page */ }
  return false;
}

async function route() {
  let [name = 'today', arg] = location.hash.replace(/^#\/?/, '').split('/');
  if (name === 'shop') { name = 'kitchen'; arg = 'buy'; }
  if (name !== 'welcome' && await firstOpenRedirect()) return;
  const page = ROUTES[name] ? name : 'today';
  document.body.classList.toggle('onboarding', page === 'welcome');
  drawNav(page === 'meal' ? (String(arg || '').includes('@') ? 'week' : 'today') : page === 'dish' ? 'me' : page === 'avo' ? '' : page);
  $fab.hidden = page === 'avo' || page === 'welcome';
  try { await ROUTES[page](arg); }
  catch (e) { console.error(e); errorCard(e, route); }
}
window.addEventListener('hashchange', () => { closeSheet(); route().then(() => window.scrollTo(0, 0)); });
ensureCatalog().catch(() => { /* pages that need it retry */ }).finally(route);
