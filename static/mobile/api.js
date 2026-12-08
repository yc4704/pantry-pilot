// Every backend call the mobile app makes lives in this file.
// Pages never call fetch() directly, so swapping endpoints or adding auth later
// only touches this module. All numbers shown in the UI come from these responses.

export const TIMEZONE = (() => {
  try { return Intl.DateTimeFormat().resolvedOptions().timeZone || 'America/New_York'; }
  catch { return 'America/New_York'; }
})();

export class ApiError extends Error {
  constructor(status, message, detail, metadata = {}) {
    super(message);
    this.status = status;
    this.detail = detail;
    this.code = metadata.error_code;
    this.retryable = metadata.retryable === true;
    const seconds = Number(metadata.retry_after);
    this.retryAfter = Number.isFinite(seconds) && seconds > 0 ? Math.min(86400, Math.ceil(seconds)) : 0;
    this.requestId = metadata.request_id;
  }
  get conflict() { return this.status === 409; }
  get invalid() { return this.status === 422; }
  get modelDown() { return this.status === 503; }
}

// FastAPI returns detail as a string, or as an array of validation errors.
function readDetail(detail, status) {
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail.map(d => (d.msg || '').replace(/^Value error, /, '')).filter(Boolean).join(' ');
  }
  return `Request failed (${status}).`;
}

async function request(method, path, { query, body } = {}) {
  let url = path;
  if (query) {
    const params = new URLSearchParams();
    for (const [k, v] of Object.entries(query)) if (v !== undefined && v !== null) params.set(k, v);
    url += `?${params}`;
  }
  let response;
  try {
    response = await fetch(url, {
      method,
      headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, 'Cannot reach the PantryPilot server. Is it running?');
  }
  let data = null;
  try { data = await response.json(); } catch { /* empty body */ }
  if (!response.ok) {
    if (response.status === 401) window.location.replace('/login');
    throw responseError(response, data);
  }
  return data;
}

function responseError(response, data) {
  const header = response.headers.get('Retry-After');
  const seconds = header && /^\d+$/.test(header) ? Number(header) : 0;
  return new ApiError(response.status, readDetail(data?.detail, response.status), data?.detail,
    {...data, retry_after: Math.max(seconds, Number(data?.retry_after) || 0),
      request_id: data?.request_id || response.headers.get('X-Request-ID')});
}


// Raw image body (photo recognition, nutrition labels).
async function postImage(path, blob) {
  let response;
  try {
    response = await fetch(path, { method: 'POST', headers: { 'Content-Type': blob.type }, body: blob });
  } catch {
    throw new ApiError(0, 'Cannot reach the PantryPilot server. Is it running?');
  }
  let data = null;
  try { data = await response.json(); } catch { /* empty body */ }
  if (!response.ok) {
    if (response.status === 401) window.location.replace('/login');
    throw responseError(response, data);
  }
  return data;
}

const tz = { timezone: TIMEZONE };

export const api = {
  // Usage metrics (handoff section 5): fire-and-forget, never blocks or breaks the page.
  event: (body) => { request('POST', '/api/events', { body }).catch(() => {}); },

  // Workspace: demo data or my data (per browser). Reading it in demo mode makes sure this week is planned.
  mode: () => request('GET', '/api/mode', { query: tz }),
  setMode: (mode) => request('PUT', '/api/mode', { body: { mode, ...tz } }),
  resetDemo: () => request('POST', '/api/mode/reset-demo', { body: { mode: 'demo', ...tz } }),

  // Reference data
  catalog: () => request('GET', '/api/catalog'),
  modelStatus: () => request('GET', '/api/model-status'),

  // Today
  today: (date) => request('GET', '/api/today', { query: { date, ...tz } }),
  logMeal: ({ date, meal, portion, plan_version }) =>
    request('PUT', '/api/meal-logs', { body: { date, meal, portion, plan_version, ...tz } }),
  undoMeal: ({ date, meal, plan_version }) =>
    request('DELETE', '/api/meal-logs', { query: { date, meal, plan_version, ...tz } }),
  checkin: ({ date, plan_version, result, intensity = null, soreness = null, energy = null }) =>
    request('POST', '/api/checkins', { body: { date, plan_version, result, intensity, soreness, energy, ...tz } }),

  // Week plans
  week: (week_start) => request('GET', '/api/plans/week', { query: { week_start, ...tz } }),
  generatePlan: ({ profile, week_start }) =>
    request('POST', '/api/proposals', { body: { profile, week_start, ...tz } }),
  manualPlan: ({ profile, meals, week_start, day_types }) =>
    request('POST', '/api/proposals/manual', { body: { profile, meals, week_start, day_types, ...tz } }),
  replaceMeal: ({ date, meal, plan_version, recipe_id, accept_off_target = false }) =>
    request('POST', '/api/proposals/replace-meal', { body: { date, meal, plan_version, recipe_id, accept_off_target, ...tz } }),
  proposal: (id) => request('GET', `/api/proposals/${encodeURIComponent(id)}`),
  approve: (id, extra = {}) => request('POST', `/api/proposals/${encodeURIComponent(id)}/approve`, { body: { confirm: true, ...extra } }),
  // Off-plan food (stage 6)
  previewExtra: (body) => request('POST', '/api/extra-logs/preview', { body: { ...body, ...tz } }),
  logExtra: (body) => request('POST', '/api/extra-logs', { body: { ...body, ...tz } }),
  undoExtra: (id) => request('DELETE', `/api/extra-logs/${encodeURIComponent(id)}`, { query: tz }),
  // Custom dish via chat (5c): a hidden background draft, then a custom_meal proposal for one meal.
  createCustomDish: ({ dish_name, details = null, date, meal }) =>
    request('POST', '/api/custom-dishes', { body: { dish_name, details, date, meal, ...tz } }),
  customMeal: ({ draft_id, date, meal, plan_version, accept_off_target = false }) =>
    request('POST', '/api/proposals/custom-meal', { body: { draft_id, date, meal, plan_version, accept_off_target, ...tz } }),

  replaceOptions: ({ date, meal, plan_version, query = '', filter = null, requested_recipe_id }) =>
    request('POST', '/api/proposals/replace-options', { body: { date, meal, plan_version, query, filter, requested_recipe_id, ...tz } }),

  // Kitchen: remaining-week groceries against the current pantry, and the pantry itself.
  groceries: (week_start) => request('GET', '/api/groceries', { query: { week_start, ...tz } }),
  pantry: () => request('GET', '/api/pantry'),
  // pantry_other omitted = unchanged on the server.
  savePantry: ({ version, items, pantry_other }) => request('PUT', '/api/pantry', { body: { version, items, pantry_other } }),
  // Deterministic catalog suggestions for typed or scanned names; writes nothing.
  suggestIngredients: (names) => request('POST', '/api/pantry/suggest', { body: { names } }),
  // Photo recognition: raw image body; returns suggestions only and never changes the pantry.
  recognize: (blob) => postImage('/api/pantry/recognize', blob),
  // USDA FoodData Central matches ([] without a key or on failure); writes nothing but the lookup cache.
  lookupNutrition: ({ query, amount, unit }) => request('POST', '/api/nutrition/lookup', { body: { query, amount, unit } }),
  // Reads a nutrition label photo into numbers for the user to confirm; saves nothing.
  readLabel: (blob) => postImage('/api/nutrition/label', blob),

  // My dishes: preview writes nothing; delete hides the dish (saved weeks still show it).
  previewDish: ({ servings, lines }) => request('POST', '/api/user-recipes/preview', { body: { servings, lines } }),
  dishes: () => request('GET', '/api/user-recipes'),
  dish: (id) => request('GET', `/api/user-recipes/${encodeURIComponent(id)}`),
  createDish: (body) => request('POST', '/api/user-recipes', { body }),
  updateDish: (id, body) => request('PUT', `/api/user-recipes/${encodeURIComponent(id)}`, { body }),
  deleteDish: (id) => request('DELETE', `/api/user-recipes/${encodeURIComponent(id)}`),
  // Background estimate: returns at once; GET dishes() lists drafts with status estimating / ready / failed.
  createDishDraft: (body) => request('POST', '/api/user-recipes/drafts', { body }),
  dishDraft: (id) => request('GET', `/api/user-recipes/drafts/${encodeURIComponent(id)}`),
  discardDishDraft: (id) => request('DELETE', `/api/user-recipes/drafts/${encodeURIComponent(id)}`),

  // Me
  profile: () => request('GET', '/api/profile'),
  logout: () => request('POST', '/auth/logout'),
  saveProfile: ({ version, profile }) => request('PUT', '/api/profile', { body: { version, profile } }),
  // Onboarding: computes targets from a profile draft; writes nothing.
  previewTargets: (profile) => request('POST', '/api/targets/preview', { body: { profile } }),
  // Deterministic catalog-name match for typed allergies and dislikes; writes nothing.
  matchFoods: (texts) => request('POST', '/api/foods/match', { body: { texts } }),

  // Ask Avo
  chat: ({ text, version, conversation_id, date }) =>
    request('POST', '/api/chat', { body: { text, version, conversation_id, date, ...tz } }),
  chatAction: ({ action, version, conversation_id }) =>
    request('POST', '/api/chat/actions', { body: { action, version, conversation_id, ...tz } }),
  chatHistory: (id) => request('GET', `/api/chat/${encodeURIComponent(id)}`),
};
