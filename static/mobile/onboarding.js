// Onboarding (#/welcome/N): welcome, about you, goal, training, likes, avoid, result. Design PNGs 01–07.
// Rules: the server computes every target; nothing is saved until "Looks good" or Adjust → Save.
import { api, ApiError } from './api.js';
import { avo, avoAvatar } from './avo.js';
import {
  GOALS, PACES, INTENSITIES, PROTEINS, DIET_STYLES, DIET_NOTES, CUISINES, DISLIKE_CHIPS, ALLERGEN_CHIPS, HEALTH_FLAGS,
  heightDisplay, weightDisplay, parseHeight, parseWeight, aboutErrors, goalSummary, explanationLines, kcalRange,
  mergeOnboarding, toggle, allergenFromText,
} from './profile.js';

const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const KEY = 'pp-onboarding';
const DAYS = ['M', 'T', 'W', 'T', 'F', 'S', 'S'];
const DAY_NAMES = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
const STEPS = 6; // progress bars: steps 1–5 plus the result

let draft = null;

function load(saved) {
  try { draft = JSON.parse(sessionStorage.getItem(KEY)); } catch { draft = null; }
  if (draft) return;
  draft = {
    height_cm: saved.height_cm ?? null, weight_kg: saved.weight_kg ?? null, age: saved.age ?? null, sex: saved.sex ?? null,
    goal: saved.goal || 'maintain', pace: saved.pace || 'standard', training_intensity: saved.training_intensity || 'moderate',
    units: saved.units || 'us', training_days: saved.training_days?.length ? [...saved.training_days] : [1, 3, 5, 6],
    liked_proteins: [...(saved.liked_proteins || [])], diet_style: saved.diet_style || 'none',
    liked_foods: [...(saved.liked_foods || [])], allergens: [...(saved.allergens || [])], excluded_ingredients: [],
    dislikes: [...(saved.dislikes || [])], health_flags: [...(saved.health_flags || [])],
    customAllergies: [],  // [{text, ids:[...], names:[...]} | {text, allergen}] — display only
    ageSkipped: false, sexSkipped: false,
  };
}
const persist = () => { try { sessionStorage.setItem(KEY, JSON.stringify(draft)); } catch { /* storage unavailable */ } };
export const clearOnboarding = () => { try { sessionStorage.removeItem(KEY); } catch { /* ignore */ } draft = null; };

const go = step => { persist(); location.hash = `#/welcome/${step}`; };

function frame(step, body, { skip = false, cta = 'Continue', ctaId = 'next' } = {}) {
  const bars = Array.from({ length: STEPS }, (_, i) => `<span class="${i < step ? 'on' : ''}"></span>`).join('');
  return `<div class="ob">
    <div class="ob-top">${step < 6 ? `<button type="button" class="ob-back" id="ob-back" aria-label="Back">‹</button>` : ''}
      <div class="ob-bars" role="progressbar" aria-valuemin="1" aria-valuemax="${STEPS}" aria-valuenow="${step}" aria-label="Step ${step} of ${STEPS}">${bars}</div></div>
    ${step < 6 ? `<p class="ob-step">STEP ${step} OF ${STEPS - 1}</p>` : ''}
    ${body}
    <div class="ob-foot">${skip ? '<button type="button" class="ob-skip" id="skip">Skip</button>' : ''}
      <button type="button" class="pill primary ob-cta" id="${ctaId}">${cta}</button></div></div>`;
}

const chip = (attrs, label, pressed, cls = '') =>
  `<button type="button" class="chip ob-chip ${cls}" ${attrs} aria-pressed="${pressed}">${label}</button>`;
const custom = (attr, value, label, cls = '') =>
  `<span class="chip ob-custom ${cls}">✎ ${esc(label)}<button type="button" ${attr}="${esc(value)}" aria-label="Remove ${esc(label)}">×</button></span>`;
const unitToggle = (name, options, units) => `<div class="ob-units" role="group" aria-label="${name} units">${options.map(([v, l]) =>
  `<button type="button" data-units="${v}" aria-pressed="${units === v}">${l}</button>`).join('')}</div>`;

// ---------- steps ----------
function welcome() {
  return `<div class="ob ob-welcome"><div class="ob-hello">Hi, I'm Avo! 🥑</div>${avo('happy', { width: 170 })}
    <h1>Your meal sidekick</h1><p class="ob-lead">I plan meals around your training and rest days. Let me get to know you — about a minute.</p>
    <ul class="ob-list"><li><span>🎯</span>Targets built from your body and goal</li><li><span>🥗</span>Meals you actually like to eat</li>
      <li><span>✏️</span>Change anything later in Me</li></ul>
    <div class="ob-foot"><button type="button" class="pill primary ob-cta" id="next">Let's go</button></div></div>`;
}

function about() {
  const u = draft.units;
  return frame(1, `<h1>About you</h1><p class="ob-lead">Used to estimate how much energy your body needs each day.</p>
    <div class="ob-card"><label for="h">Height</label><div class="ob-row">
      <input id="h" type="text" inputmode="${u === 'metric' ? 'decimal' : 'text'}" autocomplete="off" placeholder="${u === 'metric' ? '175' : '5 ft 9 in'}" value="${esc(heightDisplay(draft.height_cm, u))}">
      ${unitToggle('Height', [['us', 'ft·in'], ['metric', 'cm']], u)}</div></div>
    <div class="ob-card"><label for="w">Weight</label><div class="ob-row">
      <input id="w" type="text" inputmode="decimal" autocomplete="off" placeholder="${u === 'metric' ? '72' : '159'}" value="${esc(weightDisplay(draft.weight_kg, u))}">
      ${unitToggle('Weight', [['us', 'lb'], ['metric', 'kg']], u)}</div></div>
    <div class="ob-card"><label for="a">Age</label><div class="ob-row">
      <input id="a" class="ob-age" type="number" inputmode="numeric" min="13" max="100" value="${draft.age ?? ''}" ${draft.ageSkipped ? 'disabled' : ''}>
      ${chip('id="age-skip"', 'Prefer not to say', draft.ageSkipped)}</div></div>
    <div class="ob-card"><span class="flabel">Sex <span class="muted">· for the energy formula</span></span><div class="chips">
      ${chip('data-sex="female"', 'Female', draft.sex === 'female')}${chip('data-sex="male"', 'Male', draft.sex === 'male')}
      ${chip('data-sex=""', 'Prefer not to say', draft.sexSkipped)}</div></div>
    <p class="ob-note">Skip age or sex and Avo uses an average — you can add them later in Me for a closer estimate.</p>
    <div class="ob-error" id="err" role="alert"></div>`);
}

function goal() {
  return frame(2, `<h1>What's your goal?</h1><p class="ob-lead">Avo sets your calories and protein around it.</p>
    <div class="ob-grid">${GOALS.map(([v, e, t, d]) => `<button type="button" class="ob-tile" data-goal="${v}" aria-pressed="${draft.goal === v}">
      <span class="ob-emoji">${e}</span><b>${t}</b><span>${d}</span></button>`).join('')}</div>
    ${draft.goal === 'lose_fat' ? `<p class="flabel">How fast?</p><div class="ob-grid two">${PACES.map(([v, t, d]) =>
      `<button type="button" class="ob-tile ob-pace" data-pace="${v}" aria-pressed="${draft.pace === v}"><b><i></i>${t}</b><span>${d}</span></button>`).join('')}</div>
      <div class="ob-tip">${avoAvatar(36)}<p>I never go below your basal needs or cut more than 500 kcal a day.</p></div>` : ''}`);
}

function training() {
  const n = draft.training_days.length;
  return frame(3, `<h1>How do you train?</h1><p class="ob-lead">Training days get more fuel; rest days get lighter targets.</p>
    <p class="flabel">Training days</p><div class="ob-days" role="group" aria-label="Training days">${DAYS.map((d, i) =>
      `<button type="button" data-day="${i + 1}" aria-pressed="${draft.training_days.includes(i + 1)}" aria-label="${DAY_NAMES[i]}">${d}</button>`).join('')}</div>
    <p class="ob-count">${n} training day${n === 1 ? '' : 's'} · ${7 - n} rest day${7 - n === 1 ? '' : 's'} a week</p>
    <p class="flabel">Typical session</p><div class="ob-grid three">${INTENSITIES.map(([v, e, t, d]) =>
      `<button type="button" class="ob-tile center" data-intensity="${v}" aria-pressed="${draft.training_intensity === v}"><span class="ob-emoji">${e}</span><b>${t}</b><span>${d}</span></button>`).join('')}</div>
    <p class="ob-note">Not sure? Pick your usual week — you can switch any single day with Avo's daily check-in.</p>`);
}

function likes() {
  const customFoods = draft.liked_foods.filter(f => !CUISINES.some(([c]) => c === f));
  return frame(4, `<h1>What do you like to eat?</h1><p class="ob-lead">Avo puts these first when it plans. Pick a few or add your own.</p>
    <p class="flabel">Proteins you enjoy</p><div class="chips">${PROTEINS.map(([v, e, l]) => chip(`data-protein="${v}"`, `${e} ${l}`, draft.liked_proteins.includes(v))).join('')}</div>
    <p class="flabel">Eating style</p><div class="chips">${DIET_STYLES.map(([v, l]) => chip(`data-diet="${v}"`, l, draft.diet_style === v)).join('')}</div>
    ${DIET_NOTES[draft.diet_style] ? `<p class="ob-note warn">${DIET_NOTES[draft.diet_style]}</p>` : ''}
    <p class="flabel">Dishes &amp; cuisines you love</p><div class="chips">${CUISINES.map(([v, e]) => chip(`data-food="${esc(v)}"`, `${e} ${esc(v)}`, draft.liked_foods.includes(v))).join('')}
      ${customFoods.map(f => custom('data-unfood', f, f)).join('')}</div>
    <form class="ob-add" id="add-food"><input type="text" id="food-text" maxlength="60" placeholder="Add a dish or food you love…" aria-label="Add a dish or food you love">
      <button type="submit" class="ob-plus" aria-label="Add">+</button></form>`, { skip: true });
}

function avoid() {
  const noneOn = !draft.health_flags.length;
  const customDislikes = draft.dislikes.filter(d => !DISLIKE_CHIPS.includes(d));
  return frame(5, `<h1>Anything to avoid?</h1><p class="ob-lead">Allergies are never planned. Dislikes are avoided whenever possible.</p>
    <p class="flabel">Allergies <span class="muted">· never in your meals</span></p>
    <div class="chips">${ALLERGEN_CHIPS.map(([v, l]) => chip(`data-allergen="${v}"`, l, draft.allergens.includes(v), 'danger')).join('')}
      ${draft.customAllergies.map((a, i) => custom('data-unallergy', i, a.allergen ? `${a.text} → ${ALLERGEN_CHIPS.find(([v]) => v === a.allergen)[1]}` : a.text, 'danger')).join('')}</div>
    ${draft.customAllergies.filter(a => a.names?.length).map(a => `<p class="ob-note">Avo will never plan: ${a.names.map(esc).join(', ')}.</p>`).join('')}
    <form class="ob-add" id="add-allergy"><input type="text" id="allergy-text" maxlength="60" placeholder="Other allergy…" aria-label="Other allergy">
      <button type="submit" class="ob-plus" aria-label="Add allergy">+</button></form>
    <div id="allergy-pick"></div>
    <p class="flabel">Dislikes <span class="muted">· avoided when possible</span></p>
    <div class="chips">${DISLIKE_CHIPS.map(d => chip(`data-dislike="${esc(d)}"`, esc(d), draft.dislikes.includes(d))).join('')}
      ${customDislikes.map(d => custom('data-undislike', d, d)).join('')}</div>
    <form class="ob-add" id="add-dislike"><input type="text" id="dislike-text" maxlength="60" placeholder="Add a food you dislike…" aria-label="Add a food you dislike">
      <button type="submit" class="ob-plus" aria-label="Add dislike">+</button></form>
    <div class="ob-health"><b>Does any of this apply to you?</b><div class="chips">
      ${HEALTH_FLAGS.map(([v, l]) => chip(`data-flag="${v}"`, l, draft.health_flags.includes(v))).join('')}
      ${chip('data-flag=""', 'None of these', noneOn)}</div>
      <p class="ob-note">If any apply, Avo won't cut calories on its own — please check with a doctor or dietitian first.</p></div>`, { skip: true });
}

function result(preview) {
  const t = preview.training_targets, r = preview.rest_targets;
  const notes = preview.explanation.notes.filter(n => !n.startsWith('A starting estimate'));
  return frame(6, `<div class="ob-result-head">${avo('happy', { width: 110 })}<div class="bubble left ob-bubble">
      <p class="big">Here's your starting plan!</p><p class="note">${esc(goalSummary(draft))}</p></div></div>
    <div class="ob-targets"><div class="ob-target"><p class="ob-tlabel">🏋️ Training day</p><p class="ob-kcal">${kcalRange(t)}</p><p class="ob-unit">kcal a day</p>
        <p class="ob-protein"><b>${t.protein_min} g</b> protein</p></div>
      <div class="ob-target"><p class="ob-tlabel">🌙 Rest day</p><p class="ob-kcal">${kcalRange(r)}</p><p class="ob-unit">kcal a day</p>
        <p class="ob-protein"><b>${r.protein_min} g</b> protein</p></div></div>
    <details class="ob-card ob-how" open><summary>How Avo worked this out</summary><ol>${explanationLines(preview.explanation).map(l =>
      `<li>${esc(l.main)}${l.note ? ` <span class="muted">(${esc(l.note)})</span>` : ''}</li>`).join('')}</ol>
      ${notes.map(n => `<p class="ob-note">${esc(n)}</p>`).join('')}</details>
    <p class="ob-note center">A starting estimate, not medical advice. Avo updates it when your weight or goal changes.</p>
    <div class="ob-error" id="err" role="alert"></div>`, { cta: 'Looks good', ctaId: 'save' })
    .replace('<div class="ob-foot">', '<div class="ob-foot"><button type="button" class="pill ob-adjust" id="adjust">Adjust</button>');
}

// ---------- modal (centred popup; reused by Me in stage 2) ----------
export function openModal(html, bind) {
  const root = document.getElementById('overlay');
  document.body.classList.add('sheet-open');
  root.innerHTML = `<div class="modal-backdrop"><div class="modal" role="dialog" aria-modal="true">${html}</div></div>`;
  const close = () => { root.innerHTML = ''; document.body.classList.remove('sheet-open'); };
  root.querySelector('.modal-backdrop').addEventListener('click', e => { if (e.target === e.currentTarget) close(); });
  root.querySelector('[data-close]')?.addEventListener('click', close);
  bind?.(root.querySelector('.modal'), close);
  return close;
}

function openAdjust(preview, onSave) {
  const box = (key, title) => `<div class="target"><h3>${title}</h3>
    <label for="${key}-min">Min kcal</label><input type="number" id="${key}-min" data-t="${key}.kcal_min" value="${preview[key].kcal_min}" min="500" max="5000" step="10">
    <label for="${key}-max">Max kcal</label><input type="number" id="${key}-max" data-t="${key}.kcal_max" value="${preview[key].kcal_max}" min="500" max="6000" step="10">
    <label for="${key}-p">Min protein (g)</label><input type="number" id="${key}-p" data-t="${key}.protein_min" value="${preview[key].protein_min}" min="0" max="300" step="5"></div>`;
  openModal(`<div class="row-between"><h2>Daily targets</h2><button type="button" class="modal-x" data-close aria-label="Close">✕</button></div>
    <p class="small muted">Manual targets: Avo plans with these numbers and won't change them on its own.</p>
    <div class="targets">${box('training_targets', '🏋️ Training day')}${box('rest_targets', '🌙 Rest day')}</div>
    <p class="small muted">Auto suggests ${kcalRange(preview.training_targets)} kcal on training days and ${kcalRange(preview.rest_targets)} kcal on rest days.</p>
    <div class="ob-error" id="modal-err" role="alert"></div>
    <div class="actions"><button type="button" class="pill" data-close>Cancel</button><button type="button" class="pill primary" id="modal-save">Save</button></div>`,
  (modal, close) => {
    modal.querySelector('[data-close].pill').onclick = close;
    modal.querySelector('#modal-save').onclick = async () => {
      const targets = structuredClone({ training_targets: preview.training_targets, rest_targets: preview.rest_targets });
      modal.querySelectorAll('[data-t]').forEach(i => { const [k, f] = i.dataset.t.split('.'); targets[k][f] = +i.value; });
      const bad = ['training_targets', 'rest_targets'].find(k => !(targets[k].kcal_min >= 500 && targets[k].kcal_max <= 6000
        && targets[k].kcal_min <= targets[k].kcal_max && targets[k].protein_min >= 0 && targets[k].protein_min <= 300));
      if (bad) { modal.querySelector('#modal-err').textContent = 'Check the numbers: min must be at most max, 500–6,000 kcal.'; return; }
      const ok = await onSave(targets, modal.querySelector('#modal-err'));
      if (ok) close();
    };
  });
}

// ---------- save ----------
async function save(mode, targets, errBox) {
  try {
    const current = await api.profile();
    const profile = mergeOnboarding(current.profile, draft, { mode, targets, now: new Date().toISOString() });
    await api.saveProfile({ version: current.version, profile });
    clearOnboarding();
    location.hash = '#/week';
    return true;
  } catch (e) {
    errBox.textContent = e instanceof ApiError ? e.message : 'Could not save. Please try again.';
    return false;
  }
}

// ---------- render + bind ----------
export async function renderWelcome(arg) {
  const view = document.getElementById('view');
  const step = Math.min(Math.max(parseInt(arg || '0', 10) || 0, 0), 6);
  if (!draft) load((await api.profile()).profile);
  // Steps after "About you" need height and weight; send the user back if they deep-link ahead.
  if (step > 1 && aboutErrors(draft).length) { go(1); return; }

  if (step === 6) {
    view.innerHTML = `<div class="ob"><p class="ob-lead center" style="margin-top:120px">Avo is working out your targets…</p></div>`;
    let preview;
    try { preview = await api.previewTargets(publicDraft()); }
    catch (e) { view.innerHTML = frame(6, `<div class="ob-error">${esc(e.message || 'Could not compute targets.')}</div>`, { cta: 'Back', ctaId: 'back5' });
      document.getElementById('back5').onclick = () => go(5); return; }
    view.innerHTML = result(preview);
    document.getElementById('save').onclick = e => { e.currentTarget.disabled = true; save('auto', null, document.getElementById('err')).then(() => { e.currentTarget.disabled = false; }); };
    document.getElementById('adjust').onclick = () => openAdjust(preview, (targets, err) => save('manual', targets, err));
    return;
  }

  view.innerHTML = [welcome, about, goal, training, likes, avoid][step]();
  document.getElementById('ob-back')?.addEventListener('click', () => go(step - 1));
  const next = document.getElementById('next');
  const skip = document.getElementById('skip');
  const rerender = () => { persist(); renderWelcome(String(step)); };
  const on = (sel, fn) => view.querySelectorAll(sel).forEach(el => { el.onclick = () => { fn(el); rerender(); }; });

  if (step === 0) { next.onclick = () => go(1); return; }

  if (step === 1) {
    const h = document.getElementById('h'), w = document.getElementById('w'), a = document.getElementById('a');
    const read = () => {
      draft.height_cm = parseHeight(h.value, draft.units);
      draft.weight_kg = parseWeight(w.value, draft.units);
      draft.age = draft.ageSkipped || a.value === '' ? null : parseInt(a.value, 10);
    };
    [h, w, a].forEach(el => el.addEventListener('change', () => { read(); persist(); }));
    // One `units` value is stored, so the two toggles switch together.
    on('[data-units]', el => { read(); draft.units = el.dataset.units; });
    document.getElementById('age-skip').onclick = () => { read(); draft.ageSkipped = !draft.ageSkipped; if (draft.ageSkipped) draft.age = null; rerender(); };
    on('[data-sex]', el => { read(); draft.sex = el.dataset.sex || null; draft.sexSkipped = !el.dataset.sex; });
    next.onclick = () => {
      read();
      const errors = aboutErrors(draft);
      if (errors.length) { document.getElementById('err').innerHTML = errors.map(esc).join('<br>'); return; }
      go(2);
    };
    return;
  }

  if (step === 2) {
    on('[data-goal]', el => { draft.goal = el.dataset.goal; });
    on('[data-pace]', el => { draft.pace = el.dataset.pace; });
    next.onclick = () => go(3);
    return;
  }

  if (step === 3) {
    on('[data-day]', el => { draft.training_days = toggle(draft.training_days, +el.dataset.day).sort((x, y) => x - y); });
    on('[data-intensity]', el => { draft.training_intensity = el.dataset.intensity; });
    next.onclick = () => go(4);
    return;
  }

  if (step === 4) {
    on('[data-protein]', el => { draft.liked_proteins = toggle(draft.liked_proteins, el.dataset.protein); });
    on('[data-diet]', el => { draft.diet_style = el.dataset.diet; });
    on('[data-food]', el => { draft.liked_foods = toggle(draft.liked_foods, el.dataset.food); });
    on('[data-unfood]', el => { draft.liked_foods = draft.liked_foods.filter(f => f !== el.dataset.unfood); });
    document.getElementById('add-food').onsubmit = e => {
      e.preventDefault();
      const text = document.getElementById('food-text').value.trim();
      if (text && !draft.liked_foods.includes(text) && draft.liked_foods.length < 30) draft.liked_foods.push(text);
      rerender();
    };
    next.onclick = () => go(5);
    skip.onclick = () => go(5);
    return;
  }

  if (step === 5) {
    on('[data-allergen]', el => { draft.allergens = toggle(draft.allergens, el.dataset.allergen); });
    on('[data-unallergy]', el => {
      const [gone] = draft.customAllergies.splice(+el.dataset.unallergy, 1);
      if (gone?.ids) {
        const keep = new Set(draft.customAllergies.flatMap(a => a.ids || []));
        draft.excluded_ingredients = draft.excluded_ingredients.filter(i => keep.has(i));
      }
    });
    on('[data-dislike]', el => { draft.dislikes = toggle(draft.dislikes, el.dataset.dislike); });
    on('[data-undislike]', el => { draft.dislikes = draft.dislikes.filter(d => d !== el.dataset.undislike); });
    on('[data-flag]', el => { draft.health_flags = el.dataset.flag ? toggle(draft.health_flags, el.dataset.flag) : []; });
    document.getElementById('add-dislike').onsubmit = e => {
      e.preventDefault();
      const text = document.getElementById('dislike-text').value.trim();
      if (text && !draft.dislikes.includes(text) && draft.dislikes.length < 30) draft.dislikes.push(text);
      rerender();
    };
    document.getElementById('add-allergy').onsubmit = async e => {
      e.preventDefault();
      const input = document.getElementById('allergy-text');
      const text = input.value.trim();
      if (!text) return;
      const direct = allergenFromText(text);
      if (direct) { if (!draft.allergens.includes(direct)) draft.allergens.push(direct); rerender(); return; }
      let matches = [];
      try { matches = (await api.matchFoods([text])).matches[text] || []; } catch { matches = []; }
      if (matches.length) {
        const ids = matches.map(m => m.ingredient_id);
        draft.excluded_ingredients = [...new Set([...draft.excluded_ingredients, ...ids])];
        draft.customAllergies.push({ text, ids, names: matches.map(m => m.name) });
        rerender();
        return;
      }
      // Never drop a typed allergy silently: ask for the closest allergen.
      document.getElementById('allergy-pick').innerHTML = `<div class="ob-pick"><p class="ob-note">We couldn't find "${esc(text)}" in our ingredients. Pick the closest allergen so Avo can keep it out:</p>
        <div class="chips">${ALLERGEN_CHIPS.map(([v, l]) => chip(`data-pick="${v}"`, l, false, 'danger')).join('')}
          <button type="button" class="chip" id="pick-cancel">Cancel</button></div></div>`;
      view.querySelectorAll('[data-pick]').forEach(b => b.onclick = () => {
        const allergen = b.dataset.pick;
        if (!draft.allergens.includes(allergen)) draft.allergens.push(allergen);
        draft.customAllergies.push({ text, allergen });
        rerender();
      });
      document.getElementById('pick-cancel').onclick = () => { document.getElementById('allergy-pick').innerHTML = ''; };
    };
    next.onclick = () => go(6);
    skip.onclick = () => go(6);
  }
}

// The fields the server needs; UI-only bookkeeping stays in the browser.
function publicDraft() {
  const { customAllergies, ageSkipped, sexSkipped, ...rest } = draft;
  return rest;
}
