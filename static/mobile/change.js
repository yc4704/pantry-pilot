// Change-meal sheet (stage 5d, PNG 12/13): pure helpers so the list, tags and live footer can be tested in Node.
import { foodInfo } from './food.js';

export const FILTERS = [[null, 'All'], ['mine', '⭐ My dishes'], ['quick', '⏱ ≤ 20 min'], ['on_shelf', '🧺 On shelf']];
export const GROUP_TITLES = {
  mine: ['⭐', 'Your dishes that fit'],
  other: ['✅', 'Other dishes that fit'],
  off: ['⚠️', "Over or under the day's target"],
};
export const PAGE = 3;

const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = n => Math.round(+n || 0).toLocaleString('en-US');
const servings = n => `× ${+(+n).toFixed(2)}`;

// Groups 1 and 2 start open; the off-target group only when nothing fits.
export function initialOpen(groups) {
  const fits = (groups.mine?.length || 0) + (groups.other?.length || 0);
  return { mine: true, other: true, off: fits === 0 };
}

// First option of "Your dishes that fit", else "Other dishes that fit", else nothing.
export function defaultPick(groups) {
  return groups.mine?.[0]?.recipe_id || groups.other?.[0]?.recipe_id || null;
}

export function optionTags(o, mealName = 'meal') {
  const tags = [];
  if (o.recommended) tags.push(['ok', '✓ Recommended']);
  else if (o.status === 'fits' && !o.disliked?.length) tags.push(['ok', '✓ Fits']);
  if (o.over_kcal) tags.push(['over', `▲ Over by ${fmt(o.over_kcal)} kcal`]);
  if (o.under_kcal) tags.push(['under', `▼ Under by ${fmt(o.under_kcal)} kcal`]);
  if (o.protein_short) tags.push(['under', `Protein short ${fmt(o.protein_short)} g`]);
  if (!o.over_kcal && !o.under_kcal && !o.protein_short && o.meal_share) {
    tags.push([o.meal_share === 'high' ? 'over' : 'under', o.meal_share === 'high' ? `▲ Large for ${mealName}` : `▼ Small for ${mealName}`]);
  }
  if (o.disliked?.length) tags.push(['grey', `You dislike ${o.disliked.join(', ')}`]);
  return tags;
}

export function optionChips(o, money = n => `$${(+n || 0).toFixed(2)}`) {
  const chips = [];
  const cov = o.pantry_coverage || { have: 0, total: 0 };
  if (cov.total) {
    if (cov.have >= cov.total) chips.push('🧺 All on shelf');
    else if (o.estimated_purchase_cost) chips.push(`🛒 Buy ${cov.total - cov.have} · ${money(o.estimated_purchase_cost)}`);
    else chips.push(`🧺 ${cov.have}/${cov.total} on shelf`);
  }
  if (o.minutes) chips.push(`⏱ ${o.minutes} min`);
  if (o.has_estimate) chips.push('≈ estimate');
  return chips;
}

// The tile shows the dish's protein when it has one (chicken over the onion listed first), else its first food.
const PROTEIN = ['🍗', '🥩', '🐟', '🍣', '🍤', '🦐', '🥓', '🍖', '🦃', '🥚', '🧀', '🫘'];
export function recipeEmoji(recipe, ingredients = {}) {
  if (!recipe) return '🍽️';
  if (recipe.emoji) return recipe.emoji;
  const found = [];
  for (const row of recipe.ingredients || []) {
    const ing = ingredients[row.ingredient_id];
    if (!ing || ing.unit === 'tsp') continue;
    const e = foodInfo(row.ingredient_id, ing).emoji;
    if (e && e !== '🥫') found.push(e);
  }
  return found.find(e => PROTEIN.includes(e)) || found[0] || '🍽️';
}

// Live footer numbers for the picked option, or for the current meal when nothing is picked.
export function footerState(res, option) {
  const t = res.day_target;
  const eaten = res.eaten?.kcal || 0, other = res.other_meals?.kcal || 0;
  const meal = option ? option.kcal : (res.current?.kcal || 0);
  const day = option ? option.day_kcal : eaten + other + meal;
  const protein = option ? option.day_protein_g : (res.eaten?.protein_g || 0) + (res.other_meals?.protein_g || 0) + (res.current?.protein_g || 0);
  const over = Math.round(day - t.kcal_max), under = Math.round(t.kcal_min - day);
  const status = over > 0 ? { kind: 'over', text: `▲ ${fmt(over)} over` }
    : under > 0 ? { kind: 'under', text: `▼ ${fmt(under)} under` } : { kind: 'ok', text: '✓ In range' };
  const short = Math.max(0, Math.round(t.protein_min - protein));
  const scale = Math.max(3000, t.kcal_max * 1.2, day);
  const pct = v => Math.max(0, Math.min(100, v / scale * 100));
  const capped = Math.min(day, t.kcal_max);
  const bar = {
    eaten: pct(eaten),
    other: pct(Math.min(other, Math.max(0, capped - eaten))),
    meal: pct(Math.max(0, capped - eaten - other)),
    over: pct(Math.max(0, day - t.kcal_max)),
    target_left: pct(t.kcal_min), target_width: pct(t.kcal_max - t.kcal_min),
  };
  const offTarget = !!option && option.status !== 'fits';
  const reason = !option ? '' : option.over_kcal ? `${fmt(option.over_kcal)} kcal over`
    : option.under_kcal ? `${fmt(option.under_kcal)} kcal under`
    : option.protein_short ? `protein short ${fmt(option.protein_short)} g`
    : option.meal_share === 'high' ? 'large portion' : option.meal_share === 'low' ? 'small portion' : '';
  return {
    day: Math.round(day), protein: Math.round(protein), status, short, bar, offTarget,
    button: offTarget ? `Save anyway · ${reason}` : 'Confirm & save',
  };
}

export function cardHtml(o, { picked, dim, emoji, mealName, money }) {
  const tags = optionTags(o, mealName).map(([k, t]) => `<span class="ctag ${k}">${esc(t)}</span>`).join('');
  const chips = optionChips(o, money).map(c => `<span class="cchip">${esc(c)}</span>`).join('');
  return `<button type="button" class="copt${dim ? ' dim' : ''}" data-pick="${esc(o.recipe_id)}" aria-pressed="${picked}">
    ${picked ? '<span class="ccheck" aria-hidden="true">✓</span>' : ''}
    <span class="cbody"><span class="ctitle">${esc(o.title)}${o.source === 'user' ? ' <span class="cmine">⭐ Your dish</span>' : ''}</span>
      <span class="cline">${servings(o.servings)} · ${fmt(o.kcal)} kcal · ${fmt(o.protein_g)} g protein</span>
      <span class="ctags">${tags}${chips}</span></span>
    <span class="ctile" aria-hidden="true">${emoji}</span></button>`;
}

export function footerHtml(res, option, { dayLabel, mealName }) {
  const f = footerState(res, option);
  const t = res.day_target;
  const b = f.bar;
  return `<div class="cfoot">
    <div class="row-between"><span class="cday">${esc(dayLabel)} <b>${fmt(f.day)}</b> kcal · target ${fmt(t.kcal_min)}–${fmt(t.kcal_max)}</span>
      <span class="cstat ${f.status.kind}">${esc(f.status.text)}</span></div>
    <div class="cbar" role="img" aria-label="${fmt(f.day)} of ${fmt(t.kcal_min)} to ${fmt(t.kcal_max)} kcal">
      <i class="e" style="width:${b.eaten}%"></i><i class="o" style="width:${b.other}%"></i><i class="m" style="width:${b.meal}%"></i><i class="x" style="width:${b.over}%"></i>
      <span class="tbox" style="left:${b.target_left}%;width:${b.target_width}%"></span></div>
    <div class="row-between small"><span class="clegend">${res.eaten?.kcal ? '<i class="e"></i>eaten ' : ''}${res.other_meals?.kcal ? '<i class="o"></i>other meals ' : ''}<i class="m"></i>this ${esc(mealName)} <i class="t"></i>target</span>
      <b>Protein ${fmt(f.protein)} / ${fmt(t.protein_min)} g ${f.short ? `✗ short ${fmt(f.short)} g` : '✓'}</b></div>
    <button type="button" class="pill ${f.offTarget ? 'anyway' : 'primary'} wide" id="change-save" ${option ? '' : 'disabled'}>${esc(f.button)}</button></div>`;
}
