// Off-plan food (stage 6): labels, the log card, and gauge segments. Pure helpers, tested in Node.
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const r0 = n => Math.round(+n || 0).toLocaleString('en-US');

export const SOURCE_NAMES = { database: 'USDA / catalog', label: 'label', estimate: 'estimate', user_recipe: 'your dish' };
export const OFFPLAN_COLOR = '#8E6CC9';

// "250 kcal · USDA / catalog" or "≈ 300–380 kcal · estimate".
export function kcalText(x) {
  if (!x?.nutrition) return '';
  const ranged = x.source === 'estimate' && x.kcal_low != null && x.kcal_high != null && x.kcal_high - x.kcal_low >= 1;
  return `${ranged ? `≈ ${r0(x.kcal_low)}–${r0(x.kcal_high)}` : r0(x.nutrition.kcal)} kcal · ${SOURCE_NAMES[x.source] || x.source}`;
}

export function amountText(x) {
  if (x.amount == null) return '';
  const n = +(+x.amount).toFixed(2);
  return x.unit && x.unit !== 'count' ? `${n} ${x.unit}` : `× ${n}`;
}

export function offPlanSummary(extras) {
  const list = extras || [];
  const kcal = list.reduce((s, x) => s + (x.nutrition?.kcal || 0), 0);
  return { kcal: Math.round(kcal), estimated: list.some(x => x.source === 'estimate'), count: list.length };
}

// SVG dasharray for an arc segment [start, start+len] on pathLength=100; dashed draws short strokes inside it.
export function segmentDash(start, len, dashed = false) {
  start = Math.max(0, Math.min(100, start)); len = Math.max(0, Math.min(100 - start, len));
  if (len <= 0) return null;
  if (!dashed) return `0 ${start.toFixed(2)} ${len.toFixed(2)} 100`;
  const parts = [`0 ${start.toFixed(2)}`];
  for (let at = 0; at < len; at += 3) parts.push(`${Math.min(2, len - at).toFixed(2)} ${Math.min(1, Math.max(0, len - at - 2)).toFixed(2)}`);
  return `${parts.join(' ')} 0 100`;
}

// The log card used in chat and in the Today sheet. `state` = {take, done, busy}.
export function draftHtml(d, { take = true, idx = '', canLog = true } = {}) {
  const needs = (d.needs || []).slice(0, 2);
  const k = d.pantry_other;
  return `<div class="proposal xcard">
    <div class="row-between"><b style="font-size:16px">${esc(d.name || 'Off-plan food')}</b><span class="small muted">${esc(amountText(d))}</span></div>
    ${d.nutrition ? `<p class="small" style="margin:4px 0 0"><b>${esc(kcalText(d))}</b> · ${r0(d.nutrition.protein_g)} g protein</p>`
      : needs.map(q => `<p class="small" style="margin:4px 0 0">${esc(q.question)}</p>`).join('')}
    ${d.source_ref ? `<p class="small muted" style="margin:2px 0 0">${esc(d.source_ref)}</p>` : ''}
    ${k ? `<label class="csave"><input type="checkbox" data-xtake="${idx}" ${take ? 'checked' : ''}> Take ${esc(amountText({ amount: k.take_amount, unit: k.unit }).replace('× ', ''))} from your kitchen
      <span class="small muted">(${esc(k.name)}: ${r0(k.quantity)} left)</span></label>` : ''}
    <div class="actions cacts"><button class="pill" type="button" data-xedit="${idx}">Edit</button>
      <button class="pill primary" type="button" data-xlog="${idx}" ${d.nutrition && canLog ? '' : 'disabled'}>Log to today</button></div></div>`;
}

// What ExtraSave takes from a preview draft.
export function saveBody(d, { date, plan_version, take }) {
  return {
    date, plan_version, name: d.name, amount: d.amount, unit: d.unit, nutrition: d.nutrition,
    kcal_low: d.kcal_low, kcal_high: d.kcal_high, source: d.source, source_ref: d.source_ref || null,
    take_other_id: take && d.pantry_other ? d.pantry_other.id : null,
    take_amount: take && d.pantry_other ? d.pantry_other.take_amount : null,
    wants_adjust: d.wants_adjust !== false,
  };
}
