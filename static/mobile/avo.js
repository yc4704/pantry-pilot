// Avo the avocado. Pure SVG strings so any page can drop him in.
// States follow the PRD: training (dumbbells, no apron), rest, happy, worried, cooking (apron + spatula).

const OUT = '#23400F';
const BODY = `<path d="M0,90 C45,90 60,150 75,210 C90,270 50,305 0,305 C-50,305 -90,270 -75,210 C-60,150 -45,90 0,90 Z" fill="#4E8A1E" stroke="${OUT}" stroke-width="4"/>
<path d="M0,106 C37,106 50,155 63,212 C76,262 42,292 0,292 C-42,292 -76,262 -63,212 C-50,155 -37,106 0,106 Z" fill="#DDEBA8"/>`;
const SEED = `<circle cx="0" cy="242" r="30" fill="#8B5A2B" stroke="${OUT}" stroke-width="3"/><circle cx="-10" cy="232" r="7" fill="#B07A47"/>`;
const CHEEKS = `<ellipse cx="-28" cy="186" rx="7" ry="4.5" fill="#F4A6B6"/><ellipse cx="28" cy="186" rx="7" ry="4.5" fill="#F4A6B6"/>`;
const EYES = `<ellipse cx="-15" cy="170" rx="7" ry="8.5" fill="#1F1F1F"/><ellipse cx="15" cy="170" rx="7" ry="8.5" fill="#1F1F1F"/><circle cx="-13" cy="167" r="2.2" fill="#fff"/><circle cx="17" cy="167" r="2.2" fill="#fff"/>`;
const SHADOW = `<ellipse cx="0" cy="308" rx="70" ry="7" fill="${OUT}" opacity="0.12"/>`;

function dumbbell(side) {
  const s = side === 'L' ? -1 : 1;
  const x = v => v * s;
  return `<g class="avo-curl${side}">
<path d="M${x(70)},210 L${x(100)},198" stroke="${OUT}" stroke-width="10" stroke-linecap="round"/>
<path d="M${x(70)},210 L${x(100)},198" stroke="#4E8A1E" stroke-width="5" stroke-linecap="round"/>
<path d="M${x(86)},198 L${x(118)},198" stroke="${OUT}" stroke-width="8" stroke-linecap="round"/>
<path d="M${x(86)},198 L${x(118)},198" stroke="#888780" stroke-width="4"/>
<rect x="${side === 'L' ? -126 : 78}" y="184" width="10" height="28" rx="3" fill="#444441" stroke="${OUT}" stroke-width="3"/>
<rect x="${side === 'L' ? -88 : 116}" y="184" width="10" height="28" rx="3" fill="#444441" stroke="${OUT}" stroke-width="3"/>
<circle cx="${x(100)}" cy="198" r="7" fill="#4E8A1E" stroke="${OUT}" stroke-width="3"/></g>`;
}

const FACES = {
  training: `<rect x="-46" y="124" width="92" height="14" rx="7" fill="#E24B4A" stroke="${OUT}" stroke-width="3"/>
<path d="M44,130 L62,120 L60,140 Z" fill="#E24B4A" stroke="${OUT}" stroke-width="2.5"/>
<path d="M-21,170 Q-15,164 -9,170" fill="none" stroke="#1F1F1F" stroke-width="3" stroke-linecap="round"/>
<ellipse cx="15" cy="168" rx="6" ry="7.5" fill="#1F1F1F"/><circle cx="17" cy="165" r="2.2" fill="#fff"/>
${CHEEKS}<path d="M-10,184 Q2,198 12,182" fill="none" stroke="${OUT}" stroke-width="3" stroke-linecap="round"/>
<path d="M50,148 q4,8 0,12 q-4,-4 0,-12 Z" fill="#85B7EB" stroke="${OUT}" stroke-width="1.5"/>
${dumbbell('L')}${dumbbell('R')}`,
  rest: `<path d="M-22,170 Q-15,176 -8,170M8,170 Q15,176 22,170" fill="none" stroke="#1F1F1F" stroke-width="3.5" stroke-linecap="round"/>
${CHEEKS}<path d="M-6,188 Q0,193 6,188" fill="none" stroke="${OUT}" stroke-width="3" stroke-linecap="round"/>
<g class="avo-zz" fill="#4A4E7A" font-family="Nunito, sans-serif" font-weight="800"><text x="48" y="128" font-size="26">z</text><text x="70" y="104" font-size="18">z</text></g>`,
  happy: `${EYES}${CHEEKS}<path d="M-13,182 Q0,202 13,182 Z" fill="#7A1F14" stroke="${OUT}" stroke-width="2.5"/>`,
  worried: `<ellipse cx="-15" cy="170" rx="7" ry="8.5" fill="#1F1F1F"/><ellipse cx="15" cy="170" rx="7" ry="8.5" fill="#1F1F1F"/>
<path d="M-24,156 L-9,150M24,156 L9,150" stroke="#1F1F1F" stroke-width="3" stroke-linecap="round"/>
<path d="M-11,192 q5.5,-6 11,0 q5.5,6 11,0" fill="none" stroke="${OUT}" stroke-width="3" stroke-linecap="round"/>
<path d="M52,140 q5,10 0,15 q-5,-5 0,-15 Z" fill="#85B7EB" stroke="${OUT}" stroke-width="2"/>`,
  cooking: `${EYES}${CHEEKS}<path d="M-11,184 Q0,198 11,184" fill="none" stroke="${OUT}" stroke-width="3.5" stroke-linecap="round"/>
<g class="avo-stir"><path d="M66,214 L98,170" stroke="${OUT}" stroke-width="6" stroke-linecap="round"/><path d="M66,214 L98,170" stroke="#C99A5B" stroke-width="3" stroke-linecap="round"/>
<rect x="88" y="146" width="22" height="28" rx="5" transform="rotate(36 99 160)" fill="#B9BDB4" stroke="${OUT}" stroke-width="3"/></g>`,
};

// The apron covers the seed, so cooking draws it in place of SEED.
const APRON = `<path d="M-44,216 L44,216 L48,284 Q0,300 -48,284 Z" fill="#FFFDF5" stroke="${OUT}" stroke-width="4"/><circle cx="0" cy="250" r="15" fill="#8B5A2B" stroke="${OUT}" stroke-width="3"/>`;

export function avo(state = 'happy', { width = 150, label } = {}) {
  const face = FACES[state] || FACES.happy;
  const wide = state === 'training' || state === 'cooking';
  const viewBox = wide ? '-135 55 270 260' : '-95 80 190 234';
  const height = Math.round(width * (wide ? 260 / 270 : 234 / 190));
  const name = label || { training: 'Avo curling two dumbbells', rest: 'Avo resting', happy: 'Avo smiling',
    worried: 'Avo looking worried', cooking: 'Avo cooking' }[state];
  return `<svg class="avo avo-${state}" width="${width}" height="${height}" viewBox="${viewBox}" role="img" aria-label="${name}">
${SHADOW}${BODY}${state === 'cooking' ? APRON : SEED}${face}</svg>`;
}

// Round head-and-shoulders crop for chat and headers.
export function avoAvatar(size = 40) {
  return `<svg class="avo-avatar" width="${size}" height="${size}" viewBox="-62 98 124 124" role="img" aria-label="Avo">
<circle cx="0" cy="160" r="62" fill="#E3EFC8"/>${BODY}${EYES}${CHEEKS}
<path d="M-13,182 Q0,202 13,182 Z" fill="#7A1F14" stroke="${OUT}" stroke-width="2.5"/></svg>`;
}
