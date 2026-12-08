// §8.3 Units: switch US <-> metric 10 times. Uses the app's own helpers in static/mobile/profile.js.
// Two readings:
//  A. App behaviour: onboarding re-parses a field only when its text was edited (dataset.orig), and Me
//     stores only `units`; so toggling re-renders from the stored metric value. Modelled here: drift = 0
//     by construction unless the rendered text changes between toggles.
//  B. Worst case: every toggle the shown text is typed back in (display -> parse) — the drift a user
//     would see if they re-confirmed each field after each switch.
// Prints one JSON object; evaluation/v1/units_roundtrip.py wraps it with metadata.
const P = await import(new URL('../../static/mobile/profile.js', import.meta.url));

const heights = [], weights = [];
for (let cm = 120; cm <= 230; cm += 0.5) heights.push(Math.round(cm * 10) / 10);
for (let kg = 30; kg <= 250; kg += 0.1) weights.push(Math.round(kg * 10) / 10);

function toggles(value, display, parse, n = 10) {
  // A: stored value is never re-parsed; the text shown in each unit is the same every time.
  const shown = new Set();
  let units = 'metric';
  for (let i = 0; i < n; i++) { units = units === 'metric' ? 'us' : 'metric'; shown.add(units + ':' + display(value, units)); }
  // B: the shown text is parsed back each time.
  let v = value; units = 'metric'; const trail = [v];
  for (let i = 0; i < n; i++) { units = units === 'metric' ? 'us' : 'metric'; v = parse(display(v, units), units); trail.push(v); }
  // Each unit shows its own rounding, so values alternate; "settled" = period 2 from the first round trip on (no creep).
  const settled = trail.slice(3).every((x, i) => x === trail[i + 1]);
  return { appDisplaysStable: shown.size === 2, worstDrift: Math.abs(v - value), settledAfterFirstRoundTrip: settled, final: v };
}

const h = heights.map(cm => ({ cm, ...toggles(cm, P.heightDisplay, P.parseHeight) }));
const w = weights.map(kg => ({ kg, ...toggles(kg, P.weightDisplay, P.parseWeight) }));
const max = (rows, k) => rows.reduce((m, r) => (r[k] > m[k] ? r : m));
// US entry: a user who types lb / ft-in. Typed lb -> stored kg -> shown lb must be the same number.
const lbRows = []; for (let lb = 67; lb <= 551; lb++) { const kg = P.lbToKg(lb); lbRows.push({ lb, shown: Number(P.weightDisplay(kg, 'us')) }); }
const ftRows = []; for (let ft = 4; ft <= 7; ft++) for (let inch = 0; inch < 12; inch++) {
  const cm = P.parseFtIn(`${ft} ft ${inch} in`); if (cm < 120 || cm > 230) continue;
  ftRows.push({ typed: `${ft} ft ${inch} in`, shown: P.heightDisplay(cm, 'us') });
}
console.log(JSON.stringify({
  height: { cases: h.length, appDisplaysStable: h.filter(r => r.appDisplaysStable).length,
    worstCaseMaxDriftCm: max(h, 'worstDrift').worstDrift, worstCaseExample: max(h, 'worstDrift'),
    settledAfterFirstRoundTrip: h.filter(r => r.settledAfterFirstRoundTrip).length },
  weight: { cases: w.length, appDisplaysStable: w.filter(r => r.appDisplaysStable).length,
    worstCaseMaxDriftKg: Math.round(max(w, 'worstDrift').worstDrift * 100) / 100, worstCaseExample: max(w, 'worstDrift'),
    settledAfterFirstRoundTrip: w.filter(r => r.settledAfterFirstRoundTrip).length },
  usEntry: { lbCases: lbRows.length, lbShownAsTyped: lbRows.filter(r => r.lb === r.shown).length,
    ftInCases: ftRows.length, ftInShownAsTyped: ftRows.filter(r => r.typed === r.shown).length,
    mismatches: [...lbRows.filter(r => r.lb !== r.shown), ...ftRows.filter(r => r.typed !== r.shown)].slice(0, 10) },
}));
