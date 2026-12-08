// Other food sheet (Kitchen tile, Add manually): name, amount, unit, and optional nutrition from
// USDA FoodData Central, a label photo, or typed numbers. Nothing is saved until Save / Add.
// Other food is never planned, bought or deducted by planned meals.
import { api, ApiError } from './api.js';
import { OTHER_UNITS, FIXED_GRAMS, otherAmount, mergeOther, perUnit, per100FromLabel, otherKcalText, stepFor } from './food.js';

const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = n => (Math.round(Number(n) * 10) / 10).toLocaleString('en-US');
const KEYS = [['kcal', 'kcal'], ['protein_g', 'Protein g'], ['carbs_g', 'Carbs g'], ['fat_g', 'Fat g']];

let deps = null;  // { openSheet, closeSheet, toast, toastError, changePantry, route, prepareImage }
export const setOtherFoodDeps = d => { deps = d; };

export function openOtherSheet({ item = null, name = '', back = null }) {
  const d = item
    ? { name: item.name, quantity: item.quantity, unit: item.unit, nutrition_per_unit: item.nutrition_per_unit || null, source: item.source || null, label_note: item.label_note || null }
    : { name, quantity: 1, unit: 'count', nutrition_per_unit: null, source: null, label_note: null };
  // view: main | usda | label | manual | convert
  const ui = { view: 'main', query: '', results: null, configured: true, busy: false, error: '', pending: null, label: null };

  const fixed = () => FIXED_GRAMS[d.unit];
  const unitWord = () => (d.unit === 'count' ? 'piece' : d.unit);

  const nutritionLine = () => {
    if (!d.nutrition_per_unit) return '<p class="small muted" style="margin:0">kcal unknown</p>';
    const n = d.nutrition_per_unit;
    const per = fixed() ? (d.unit === 'oz' ? 'per oz' : `per 100 ${d.unit}`) : `per ${unitWord()}`;
    const scale = d.unit === 'g' || d.unit === 'ml' ? 100 : 1;
    return `<p style="margin:0;font-weight:800">${otherKcalText({ unit: d.unit, nutrition_per_unit: n })}</p>
      <p class="small muted" style="margin:2px 0 0">${fmt(n.protein_g * scale)} g protein · ${fmt(n.carbs_g * scale)} g carbs · ${fmt(n.fat_g * scale)} g fat ${per}</p>
      ${d.label_note ? `<p class="small muted" style="margin:2px 0 0">${esc(d.label_note)}</p>` : ''}`;
  };

  const mainView = () => `<h2>${item ? 'Edit other food' : 'Add as other food'}</h2>
    <p class="small muted" style="margin:4px 0 10px">Not in our recipes, so Avo shows it in Kitchen but doesn't plan with it.</p>
    <label class="flabel" for="of-name">Name</label>
    <input id="of-name" type="text" maxlength="80" autocomplete="off" value="${esc(d.name)}" placeholder="e.g. Beer, kimchi, oat drink">
    <div class="of-amount"><div class="stepper qty"><button type="button" data-d="-1" aria-label="Less">−</button>
      <input type="number" id="of-qty" min="0" step="any" value="${d.quantity}" aria-label="Amount"><button type="button" data-d="1" aria-label="More">+</button></div>
      <select id="of-unit" class="sunit" aria-label="Unit">${OTHER_UNITS.map(u => `<option value="${u}" ${u === d.unit ? 'selected' : ''}>${u}</option>`).join('')}</select></div>
    <div class="of-nutrition"><div class="row-between"><span class="flabel" style="margin:0">Nutrition</span>
      ${d.nutrition_per_unit ? '<button type="button" class="ghost" id="of-clear">Clear</button>' : ''}</div>
      ${nutritionLine()}
      <div class="of-ways"><button type="button" class="pill" data-view="usda">🔎 USDA</button><button type="button" class="pill" data-view="label">📷 Label</button>
        <button type="button" class="pill" data-view="manual">✏️ Type in</button></div></div>
    <p class="ob-error" id="of-err" role="alert">${esc(ui.error)}</p>
    <div class="actions">${item ? '<button class="pill of-remove" type="button" id="of-del">Remove</button>' : `<button class="pill" type="button" id="of-back">${back ? 'Back' : 'Cancel'}</button>`}
      <button class="pill primary" type="button" id="of-save">${item ? 'Save' : 'Add to kitchen'}</button></div>`;

  const usdaView = () => `<h2>Find nutrition</h2>
    <form class="of-search" id="of-search"><input type="search" id="of-q" maxlength="120" autocomplete="off" value="${esc(ui.query)}" aria-label="Search USDA FoodData Central">
      <button class="pill primary" type="submit">Search</button></form>
    <div class="of-results">${ui.busy ? '<p class="small muted">Looking it up…</p>'
      : !ui.configured ? '<p class="small muted">USDA lookup isn\'t set up on this server. Scan the label or type the numbers in.</p>'
      : ui.results === null ? ''
      : ui.results.length ? ui.results.map((m, i) => `<button type="button" class="of-result" data-pick="${i}">
          <span><b>${esc(m.description)}</b>${m.brand ? ` <span class="muted">· ${esc(m.brand)}</span>` : ''}<br>
          <span class="small muted">${fmt(m.per_100g.kcal)} kcal · ${fmt(m.per_100g.protein_g)} g protein per ${esc(m.basis)}${m.serving ? ` · serving ${fmt(m.serving.size)} ${m.serving.unit}` : ''}</span></span>
          <span class="of-type">${m.data_type === 'Branded' ? 'Brand' : 'USDA'}</span></button>`).join('')
      : '<p class="small muted">No USDA match. Try a simpler name, scan the label, or type the numbers in.</p>'}</div>
    <p class="small muted" style="margin:8px 0 0">Source: USDA FoodData Central.</p>
    <div class="actions"><button class="pill" type="button" data-view="main">Back</button></div>`;

  const labelView = () => {
    const l = ui.label;
    if (!l) return `<h2>Scan the nutrition label</h2>
      <p class="small muted">Take a clear, straight photo of the Nutrition Facts panel. You'll check every number before it's used.</p>
      <label class="pill primary block of-file">${ui.busy ? 'Reading the label…' : '📷 Take or choose a photo'}<input type="file" accept="image/*" id="of-photo" class="sr-only" ${ui.busy ? 'disabled' : ''}></label>
      <p class="ob-error" role="alert">${esc(ui.error)}</p>
      <div class="actions"><button class="pill" type="button" data-view="main">Back</button></div>`;
    return `<h2>Check the label numbers</h2><p class="small muted">Per serving, as printed. Fix anything Avo misread.</p>
      <div class="of-grid">${KEYS.map(([k, label]) => `<label>${label}<input type="number" min="0" step="any" data-lab="${k}" value="${l[k] ?? ''}"></label>`).join('')}
        <label>Serving size<input type="number" min="0" step="any" data-lab="serving_size" value="${l.serving_size ?? ''}"></label>
        <label>Unit<select data-lab="serving_unit"><option value="g" ${l.serving_unit !== 'ml' ? 'selected' : ''}>g</option><option value="ml" ${l.serving_unit === 'ml' ? 'selected' : ''}>ml</option></select></label></div>
      <p class="ob-error" role="alert">${esc(ui.error)}</p>
      <div class="actions"><button class="pill" type="button" data-view="main">Back</button><button class="pill primary" type="button" id="of-label-use">Use these</button></div>`;
  };

  const manualView = () => {
    const basis = d.unit === 'g' || d.unit === 'ml' ? `100 ${d.unit}` : `1 ${unitWord()}`;
    const scale = d.unit === 'g' || d.unit === 'ml' ? 100 : 1;
    const n = d.nutrition_per_unit;
    return `<h2>Type in nutrition</h2><p class="small muted">Per ${basis}.</p>
      <div class="of-grid">${KEYS.map(([k, label]) => `<label>${label}<input type="number" min="0" step="any" data-man="${k}" value="${n ? Math.round(n[k] * scale * 10) / 10 : ''}"></label>`).join('')}</div>
      <p class="ob-error" role="alert">${esc(ui.error)}</p>
      <div class="actions"><button class="pill" type="button" data-view="main">Back</button><button class="pill primary" type="button" id="of-man-use">Use these</button></div>`;
  };

  // From per-100 g numbers to per-unit: asks how heavy one bottle / box / piece is.
  const convertView = () => {
    const p = ui.pending;
    const grams = p.grams;
    const preview = perUnit(p.per100, grams * (p.gramsUnit === 'oz' ? FIXED_GRAMS.oz : 1));
    return `<h2>How much is one ${esc(unitWord())}?</h2>
      <p class="small muted">${esc(p.title)} · ${fmt(p.per100.kcal)} kcal per 100 ${p.basisUnit}</p>
      <div class="of-amount"><input type="number" id="of-grams" min="0" step="any" value="${grams || ''}" placeholder="e.g. 355" aria-label="Amount in one ${esc(unitWord())}">
        <select id="of-gunit" class="sunit" aria-label="Unit">${['g', 'ml', 'oz'].map(u => `<option ${u === p.gramsUnit ? 'selected' : ''}>${u}</option>`).join('')}</select></div>
      <p style="margin:10px 0 0;font-weight:800" id="of-preview">${preview ? `= ${Math.round(preview.kcal)} kcal per ${esc(unitWord())}` : 'Enter an amount'}</p>
      ${p.gramsUnit === 'ml' ? '<p class="small muted">ml is counted as g.</p>' : ''}
      <div class="actions"><button class="pill" type="button" data-view="${p.from}">Back</button><button class="pill primary" type="button" id="of-convert-use" ${preview ? '' : 'disabled'}>Use</button></div>`;
  };

  const readMain = sheet => {
    const nm = sheet.querySelector('#of-name');
    if (!nm) return;
    d.name = nm.value; d.quantity = Math.max(0, +sheet.querySelector('#of-qty').value || 0);
    const unit = sheet.querySelector('#of-unit').value;
    if (unit !== d.unit) { d.unit = unit; d.nutrition_per_unit = null; d.source = null; d.label_note = null; }  // per-unit numbers no longer apply
  };

  // Per-100 numbers arrive from USDA or a label: weight units apply directly, others ask for a size.
  const usePer100 = ({ per100, title, note, source, serving, basisUnit, from }) => {
    if (fixed()) {
      d.nutrition_per_unit = perUnit(per100, fixed());
      Object.assign(d, { source, label_note: note });
      ui.view = 'main'; draw(); return;
    }
    ui.pending = { per100, title, note, source, basisUnit, from, grams: serving?.size || null, gramsUnit: serving?.unit === 'ml' ? 'ml' : serving?.unit === 'oz' ? 'oz' : 'g' };
    ui.view = 'convert'; draw();
  };

  const runSearch = async () => {
    ui.busy = true; draw();
    try {
      const res = await api.lookupNutrition({ query: ui.query });
      ui.results = res.matches; ui.configured = res.configured;
    } catch (e) { ui.results = []; deps.toastError(e); }
    ui.busy = false; draw();
  };

  const draw = () => deps.openSheet({ main: mainView, usda: usdaView, label: labelView, manual: manualView, convert: convertView }[ui.view](), sheet => {
    sheet.querySelectorAll('[data-view]').forEach(b => b.onclick = () => {
      readMain(sheet);
      ui.error = '';
      ui.view = b.dataset.view;
      if (ui.view === 'usda' && ui.results === null) { ui.query = d.name.trim(); if (ui.query) { runSearch(); return; } }
      if (ui.view === 'label') ui.label = null;
      draw();
    });

    if (ui.view === 'main') {
      sheet.querySelectorAll('[data-d]').forEach(b => b.onclick = () => { readMain(sheet); d.quantity = Math.max(0, Math.round((d.quantity + stepFor(d.unit, d.quantity) * +b.dataset.d) * 100) / 100); draw(); });
      sheet.querySelector('#of-unit').onchange = () => { readMain(sheet); draw(); };
      const clear = sheet.querySelector('#of-clear');
      if (clear) clear.onclick = () => { readMain(sheet); Object.assign(d, { nutrition_per_unit: null, source: null, label_note: null }); draw(); };
      const done = message => { deps.closeSheet(); deps.toast(message); if (location.hash.startsWith('#/kitchen')) deps.route(); };
      const backBtn = sheet.querySelector('#of-back');
      if (backBtn) backBtn.onclick = () => (back ? back() : deps.closeSheet());
      sheet.querySelector('#of-save').onclick = async e => {
        readMain(sheet);
        const clean = { name: d.name.trim(), quantity: d.quantity, unit: d.unit, nutrition_per_unit: d.nutrition_per_unit, source: d.source,
          label_note: d.label_note ? d.label_note.slice(0, 240) : null };
        const err = sheet.querySelector('#of-err');
        if (!clean.name) { err.textContent = 'Give it a name.'; return; }
        if (!(clean.quantity > 0)) { err.textContent = 'Enter an amount above 0.'; return; }
        e.currentTarget.disabled = true;
        try {
          await deps.changePantry(items => items, other => {
            if (item) return other.map(o => (o.id === item.id ? { ...o, ...clean } : o));
            const merged = mergeOther(other, [clean]);
            // A new row carries its nutrition; merging into an existing row keeps that row's numbers.
            const added = merged.find(o => !o.id && o.name === clean.name && o.unit === clean.unit);
            if (added) Object.assign(added, { nutrition_per_unit: clean.nutrition_per_unit, source: clean.source, label_note: clean.label_note });
            return merged;
          });
          done(`🍽️ ${item ? 'Saved' : 'Added'} ${otherAmount(clean.quantity, clean.unit)}${clean.unit === 'count' ? ' ×' : ' of'} ${clean.name}`);
        } catch (er) { deps.toastError(er); const s = sheet.querySelector('#of-save'); if (s) s.disabled = false; }
      };
      const del = sheet.querySelector('#of-del');
      if (del) del.onclick = async () => {
        del.disabled = true;
        try { await deps.changePantry(items => items, other => other.filter(o => o.id !== item.id)); done(`Removed ${item.name} from your kitchen`); }
        catch (er) { deps.toastError(er); del.disabled = false; }
      };
    }

    if (ui.view === 'usda') {
      const q = sheet.querySelector('#of-q');
      if (!ui.busy) q.focus();
      sheet.querySelector('#of-search').onsubmit = e => { e.preventDefault(); ui.query = q.value.trim(); if (ui.query) runSearch(); };
      sheet.querySelectorAll('[data-pick]').forEach(b => b.onclick = () => {
        const m = ui.results[+b.dataset.pick];
        const unitBasis = m.basis.startsWith('100 ml') ? 'ml' : 'g';
        usePer100({ per100: m.per_100g, title: m.description, source: 'usda', serving: m.serving, basisUnit: unitBasis, from: 'usda',
          note: `USDA FoodData Central: ${m.description}${m.brand ? ` (${m.brand})` : ''}` });
      });
    }

    if (ui.view === 'label') {
      const file = sheet.querySelector('#of-photo');
      if (file) file.onchange = async () => {
        const f = file.files?.[0];
        if (!f) return;
        ui.busy = true; ui.error = ''; draw();
        try {
          const { blob } = await deps.prepareImage(f);
          const res = await api.readLabel(blob);
          if (!res.label.readable) ui.error = `Avo couldn't read a nutrition label${res.label.note ? `: ${res.label.note}` : ''}. Try a closer photo or type the numbers in.`;
          else ui.label = res.label;
        } catch (e) { ui.error = e instanceof ApiError ? e.message : 'Could not read the label.'; }
        ui.busy = false; draw();
      };
      const use = sheet.querySelector('#of-label-use');
      if (use) use.onclick = () => {
        sheet.querySelectorAll('[data-lab]').forEach(i => { ui.label[i.dataset.lab] = i.tagName === 'SELECT' ? i.value : (i.value === '' ? null : Math.max(0, +i.value)); });
        const l = ui.label;
        if (l.kcal == null) { ui.error = 'Enter the calories.'; draw(); return; }
        const per100 = per100FromLabel(l);
        if (!per100) { ui.error = 'Enter the serving size in g or ml.'; draw(); return; }
        usePer100({ per100, title: 'Nutrition label', source: 'label', serving: { size: l.serving_size, unit: l.serving_unit }, basisUnit: l.serving_unit || 'g', from: 'label',
          note: `From the label · ${fmt(l.serving_size)} ${l.serving_unit || 'g'} serving` });
      };
    }

    if (ui.view === 'manual') {
      sheet.querySelector('#of-man-use').onclick = () => {
        const vals = {};
        sheet.querySelectorAll('[data-man]').forEach(i => { vals[i.dataset.man] = i.value === '' ? null : Math.max(0, +i.value); });
        if (vals.kcal == null) { ui.error = 'Enter the calories.'; draw(); return; }
        const scale = d.unit === 'g' || d.unit === 'ml' ? 100 : 1;
        d.nutrition_per_unit = Object.fromEntries(KEYS.map(([k]) => [k, Math.round((vals[k] || 0) / scale * 10000) / 10000]));
        Object.assign(d, { source: 'manual', label_note: 'Typed in' });
        ui.view = 'main'; ui.error = ''; draw();
      };
    }

    if (ui.view === 'convert') {
      const p = ui.pending;
      const grams = sheet.querySelector('#of-grams'), gunit = sheet.querySelector('#of-gunit');
      const update = () => {
        p.grams = +grams.value || null; p.gramsUnit = gunit.value;
        const preview = perUnit(p.per100, (p.grams || 0) * (p.gramsUnit === 'oz' ? FIXED_GRAMS.oz : 1));
        sheet.querySelector('#of-preview').textContent = preview ? `= ${Math.round(preview.kcal)} kcal per ${unitWord()}` : 'Enter an amount';
        sheet.querySelector('#of-convert-use').disabled = !preview;
      };
      grams.oninput = update; gunit.onchange = update;
      sheet.querySelector('#of-convert-use').onclick = () => {
        update();
        const weight = p.grams * (p.gramsUnit === 'oz' ? FIXED_GRAMS.oz : 1);
        d.nutrition_per_unit = perUnit(p.per100, weight);
        Object.assign(d, { source: p.source, label_note: `${p.note} · ${fmt(p.grams)} ${p.gramsUnit} per ${unitWord()}` });
        ui.view = 'main'; draw();
      };
    }
  });
  draw();
}
