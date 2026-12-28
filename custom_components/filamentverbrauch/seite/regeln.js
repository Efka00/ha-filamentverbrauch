// Regeln für die Anzeige, dieselben wie in der App. Gerechnet und gespeichert wird in lager.py.

/** Schlüssel, Name und Restmenge (g), die der Status setzt. */
export const STATUS = [
  ['voll', 'Voll', 1000], ['angebrochen', 'Angebrochen', 800], ['halb', 'Halb voll', 500],
  ['fast_leer', 'Fast leer', 150], ['leer', 'Leer', 0], ['nachkaufen', 'Nachkaufen', null],
];
export const STATUSNAME = Object.fromEntries(STATUS.map(([k, n]) => [k, n]));
export const SLOTS = [1, 2, 3, 4, 5];

/** Restmenge in g. Hat eine Rolle keine, gilt die Menge zum Status (so rechnet auch der Abzug nach einem Druck). */
export const rest = (r) => r.rest ?? STATUS.find(([k]) => k === r.status)[2] ?? 0;
export const summe = (rollen) => rollen.reduce((a, r) => a + rest(r), 0);
export const geschaetzt = (rollen) => rollen.some((r) => r.rest == null);

/** Farbgruppen, darin hell → dunkel: Weiß, Gelb, Orange, Rot, Pink, Lila, Blau, Grün, Braun, Grau, Schwarz. */
export function farbrang(hex) {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
  const max = Math.max(r, g, b), min = Math.min(r, g, b), l = (max + min) / 2, d = max - min;
  const s = d ? d / (1 - Math.abs(2 * l - 1)) : 0;
  let h = !d ? 0 : max === r ? 60 * (((g - b) / d) % 6) : max === g ? 60 * ((b - r) / d + 2) : 60 * ((r - g) / d + 4);
  if (h < 0) h += 360;
  const gruppe =
    l >= 0.9 || (s < 0.25 && l >= 0.85) ? 0 : l <= 0.12 || (s < 0.15 && l < 0.2) ? 10 : s < 0.15 ? 9
    : h >= 10 && h < 45 && (l < 0.45 || s < 0.45) ? 8 : h >= 335 || h < 12 ? (l >= 0.6 ? 4 : 3) : h < 42 ? 2 : h < 64 ? 1
    : h < 170 ? 7 : h < 255 ? 6 : h < 290 ? 5 : l < 0.35 ? 5 : 4;
  return gruppe - (0.2126 * r + 0.7152 * g + 0.0722 * b) / 2;
}

const vorraetig = (r) => ['voll', 'angebrochen', 'halb'].includes(r.status);
/** Eine Rolle im Drucker zählt nicht, die ist ja schon in Benutzung. */
export const volleImRegal = (rollen) => rollen.filter((r) => r.status === 'voll' && !r.slot).length;

/** „ok“, „wenig“ (unter Mindestbestand), „bald“ (nur noch fast leere) oder „kaufen“. */
export function lage(sorte, rollen) {
  if (rollen.some(vorraetig)) return volleImRegal(rollen) < sorte.min_voll ? 'wenig' : 'ok';
  if (rollen.some((r) => r.status === 'nachkaufen')) return 'kaufen';
  return rollen.some((r) => r.status === 'fast_leer') ? 'bald' : 'kaufen';
}
