// Pure profile helpers for onboarding and Me (no DOM). Metric is stored; US units are display only.

export const CM_PER_IN = 2.54;
export const KG_PER_LB = 0.45359237;
export const MANUAL_KCAL_MAX = 5000;

export const LIMITS = { height_cm: [120, 230], weight_kg: [30, 250], age: [13, 100] };

export const GOALS = [
  ['lose_fat', '🔥', 'Lose fat', 'Eat a little under your needs'],
  ['build_muscle', '💪', 'Build muscle', 'A small surplus + more protein'],
  ['maintain', '⚡', 'Stay energized', 'Eat to maintain'],
  ['tone_up', '🧘', 'Tone up', 'Maintain, extra protein'],
];
export const PACES = [['gentle', 'Gentle', 'About 10% under'], ['standard', 'Standard', 'About 15% under']];
export const INTENSITIES = [['light', '🚶', 'Light', 'Yoga, walks'], ['moderate', '🏋️', 'Moderate', 'Lifting ~1 h'],
  ['hard', '🔥', 'Hard', 'Long or intense']];
export const PROTEINS = [['chicken', '🍗', 'Chicken'], ['beef', '🥩', 'Beef'], ['fish', '🐟', 'Fish'], ['eggs', '🥚', 'Eggs'],
  ['shrimp', '🍤', 'Shrimp'], ['pork', '🐖', 'Pork'], ['tofu_beans', '🫘', 'Tofu & beans']];
export const DIET_STYLES = [['none', 'No restrictions'], ['vegetarian', 'Vegetarian'], ['vegan', 'Vegan'],
  ['pescatarian', 'Pescatarian'], ['no_pork', 'No pork'], ['halal', 'Halal']];
export const DIET_NOTES = {
  vegan: "Our verified recipes can't cover a full vegan week yet.",
  halal: 'Avo plans with no pork or alcohol. This is not certified halal.',
};
export const CUISINES = [['Chinese home cooking', '🥢'], ['Mexican', '🌮'], ['Italian', '🍝'], ['Korean', '🍜']];
export const DISLIKE_CHIPS = ['Cilantro', 'Mushrooms', 'Olives', 'Very spicy food'];
export const ALLERGEN_CHIPS = [['peanut', 'Peanut'], ['tree_nut', 'Tree nut'], ['milk', 'Milk'], ['egg', 'Egg'],
  ['wheat', 'Wheat'], ['soy', 'Soy'], ['fish', 'Fish'], ['shellfish', 'Shellfish'], ['sesame', 'Sesame']];
export const HEALTH_FLAGS = [['pregnant_or_breastfeeding', 'Pregnant or breastfeeding'], ['chronic_condition', 'Chronic condition'],
  ['diet_treatment', 'Diet-related treatment']];

const round1 = n => Math.round(n * 10) / 10;

export function cmToFtIn(cm) {
  const total = Math.round(cm / CM_PER_IN);
  return { ft: Math.floor(total / 12), inch: total % 12 };
}
export const formatFtIn = cm => { const { ft, inch } = cmToFtIn(cm); return `${ft} ft ${inch} in`; };
export const lbToKg = lb => round1(lb * KG_PER_LB);
export const kgToLb = kg => Math.round(kg / KG_PER_LB);

// Accepts "5 ft 9 in", "5'9", "5' 9\"", "5 9", "5ft9", "69 in". Returns cm (1 decimal) or null.
export function parseFtIn(text) {
  const s = String(text ?? '').trim().toLowerCase();
  if (!s) return null;
  let m = s.match(/^(\d+(?:\.\d+)?)\s*(?:in|inch|inches|")$/);
  if (m) return round1(+m[1] * CM_PER_IN);
  m = s.match(/^(\d+)\s*(?:ft|feet|foot|'|’)?\s*(?:(\d+(?:\.\d+)?)\s*(?:in|inch|inches|"|”)?)?$/);
  if (!m) return null;
  const ft = +m[1], inch = m[2] === undefined ? 0 : +m[2];
  if (inch >= 12 || ft > 8) return null;
  return round1((ft * 12 + inch) * CM_PER_IN);
}

export function heightDisplay(cm, units) {
  if (cm == null) return '';
  return units === 'metric' ? String(Math.round(cm)) : formatFtIn(cm);
}
export function weightDisplay(kg, units) {
  if (kg == null) return '';
  return units === 'metric' ? String(round1(kg)) : String(kgToLb(kg));
}
export function parseHeight(text, units) {
  if (units === 'metric') { const n = parseFloat(text); return Number.isFinite(n) ? round1(n) : null; }
  return parseFtIn(text);
}
export function parseWeight(text, units) {
  const n = parseFloat(text);
  if (!Number.isFinite(n)) return null;
  return units === 'metric' ? round1(n) : lbToKg(n);
}

export function inRange(field, value) {
  const [lo, hi] = LIMITS[field];
  return value != null && value >= lo && value <= hi;
}

// "About you" validation; returns a list of messages (empty = valid).
export function aboutErrors(draft) {
  const errors = [];
  if (!inRange('height_cm', draft.height_cm)) errors.push('Enter a height between 3 ft 11 in and 7 ft 6 in (120–230 cm).');
  if (!inRange('weight_kg', draft.weight_kg)) errors.push('Enter a weight between 66 and 551 lb (30–250 kg).');
  if (draft.age != null && !inRange('age', draft.age)) errors.push('Age must be between 13 and 100, or choose "Prefer not to say".');
  return errors;
}

export function goalSummary(profile) {
  const days = (profile.training_days || []).length;
  const goal = {
    lose_fat: profile.pace === 'gentle' ? 'Gentle fat loss' : 'Steady fat loss',
    build_muscle: 'Muscle gain', maintain: 'Stay energized', tone_up: 'Tone up',
  }[profile.goal] || 'Stay energized';
  return `${goal} · ${days} training day${days === 1 ? '' : 's'}`;
}

const NO_DEFICIT = { health_flags: 'no calorie cut because of your health answer', under_18: 'no calorie cut under 18' };

// The four "How Avo worked this out" lines, built only from the server's explanation.
export function explanationLines(ex) {
  const fmt = n => Number(n).toLocaleString('en-US');
  const estimated = ex.estimated_inputs?.length ? `; an average was used for ${ex.estimated_inputs.join(' and ')}` : '';
  const lines = [
    { main: `Basal needs ≈ ${fmt(ex.bmr)} kcal`, note: `Mifflin–St Jeor, from height, weight, age, sex${estimated}` },
    { main: `× ${ex.training_day.factor} on training days, × ${ex.rest_day.factor} on rest days`, note: '' },
  ];
  if (ex.goal === 'lose_fat' && ex.deficit_applied) {
    const pct = ex.pace === 'gentle' ? 10 : 15;
    lines.push({ main: `− ${pct}% for ${ex.pace === 'gentle' ? 'gentle' : 'steady'} fat loss`, note: 'never below basal, max −500 kcal' });
  } else if (ex.goal === 'lose_fat') {
    lines.push({ main: 'No calorie cut', note: (ex.no_deficit_reasons || []).map(r => NO_DEFICIT[r] || r).join('; ') });
  } else if (ex.goal === 'build_muscle') {
    lines.push({ main: '+ 10% for muscle gain', note: 'max +350 kcal' });
  } else {
    lines.push({ main: 'No calorie adjustment', note: ex.goal === 'tone_up' ? 'eat to maintain, extra protein' : 'eat to maintain' });
  }
  lines.push({ main: `Protein ${ex.protein_g_per_kg} g per kg body weight`, note: '' });
  return lines;
}

export const kcalRange = t => `${Number(t.kcal_min).toLocaleString('en-US')}–${Number(t.kcal_max).toLocaleString('en-US')}`;

// Fields onboarding owns; everything else in the saved profile is kept as is.
export const ONBOARDING_FIELDS = ['height_cm', 'weight_kg', 'age', 'sex', 'goal', 'pace', 'training_intensity', 'units',
  'training_days', 'liked_proteins', 'diet_style', 'liked_foods', 'allergens', 'excluded_ingredients', 'dislikes', 'health_flags'];

export function mergeOnboarding(saved, draft, { mode, targets, now }) {
  const out = { ...saved };
  for (const key of ONBOARDING_FIELDS) if (draft[key] !== undefined) out[key] = structuredClone(draft[key]);
  out.excluded_ingredients = [...new Set([...(saved.excluded_ingredients || []), ...(draft.excluded_ingredients || [])])];
  out.targets_mode = mode;
  out.onboarded_at = now;
  if (mode === 'manual' && targets) {
    out.training_targets = { ...targets.training_targets };
    out.rest_targets = { ...targets.rest_targets };
    Object.assign(out, targets.rest_targets);
  }
  return out;
}

export function toggle(list, value) {
  return list.includes(value) ? list.filter(v => v !== value) : [...list, value];
}

// A typed allergy that names one of the 9 allergens maps straight to it.
export function allergenFromText(text) {
  const t = String(text).trim().toLowerCase().replace(/s$/, '').replace(/[-_]/g, ' ');
  const alias = { 'tree nut': 'tree_nut', nut: 'tree_nut', dairy: 'milk', lactose: 'milk', gluten: 'wheat', shrimp: 'shellfish',
    crab: 'shellfish', lobster: 'shellfish', prawn: 'shellfish', soya: 'soy', peanut: 'peanut', milk: 'milk', egg: 'egg',
    wheat: 'wheat', soy: 'soy', fish: 'fish', shellfish: 'shellfish', sesame: 'sesame' };
  return alias[t] || null;
}

// ---------- profile page (Me, PNG 08) ----------
const mid = t => (Number(t.kcal_min) + Number(t.kcal_max)) / 2;

// "Day N" since onboarding, counting the onboarding day as Day 1. null when not onboarded.
export function dayNumber(onboardedAt, now = new Date()) {
  if (!onboardedAt) return null;
  const start = new Date(onboardedAt);
  if (Number.isNaN(start.getTime())) return null;
  const day = d => Date.UTC(d.getFullYear(), d.getMonth(), d.getDate());
  return Math.max(1, Math.round((day(now) - day(start)) / 86400000) + 1);
}

// Share of the range midpoint that protein supplies (4 kcal per gram).
export const proteinPct = t => Math.round(Number(t.protein_min) * 4 / mid(t) * 100);

// Range position on a 0–max kcal bar, as percentages.
export function kcalBar(t, max = 3000) {
  const clamp = n => Math.min(100, Math.max(0, n));
  const left = clamp(t.kcal_min / max * 100), right = clamp(t.kcal_max / max * 100);
  return { left: Math.round(left * 10) / 10, width: Math.round((right - left) * 10) / 10 };
}

export const trainingExtra = (training, rest) => Math.round(mid(training) - mid(rest));

export function cookTag(minutes) {
  if (minutes == null) return 'No limit';
  if (minutes <= 15) return 'Very quick';
  if (minutes <= 30) return 'Quick meals';
  return '';
}

export const perDay = budget => Math.round(Number(budget) / 7 * 100) / 100;

export function goalPill(profile) {
  const [, emoji, label] = GOALS.find(([v]) => v === profile.goal) || GOALS[2];
  const pace = profile.goal === 'lose_fat' ? ` · ${(PACES.find(([v]) => v === profile.pace) || PACES[1])[1].toLowerCase()}` : '';
  return `${emoji} ${label}${pace}`;
}

// Manual mode: suggest the auto numbers only when they differ from what is saved.
export function suggestionDiffers(profile, suggested) {
  if (!suggested || profile.targets_mode !== 'manual') return false;
  return ['training_targets', 'rest_targets'].some(k => ['kcal_min', 'kcal_max', 'protein_min']
    .some(f => Number(profile[k]?.[f]) !== Number(suggested[k]?.[f])));
}

// Every target box must be a sane range before we send it.
export function targetErrors(targets) {
  const ok = t => t.kcal_min >= 500 && t.kcal_max <= MANUAL_KCAL_MAX && t.kcal_min <= t.kcal_max && t.protein_min >= 0 && t.protein_min <= 300;
  return ['training_targets', 'rest_targets'].every(k => ok(targets[k])) ? [] : ['Check the numbers: min must be at most max, 500–5,000 kcal, protein 0–300 g.'];
}
