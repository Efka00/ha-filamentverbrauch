// Regeln für die Anzeige, dieselben wie in der App. Gerechnet und gespeichert wird in lager.py.
import { SPULEN } from './leergewichte.js';

/** Schlüssel, Name und Restmenge (g), die der Status setzt. */
export const STATUS = [
  ['voll', 'Voll', 1000], ['angebrochen', 'Angebrochen', 800], ['halb', 'Halb voll', 500],
  ['fast_leer', 'Fast leer', 150], ['leer', 'Leer', 0], ['nachkaufen', 'Nachschub nötig', null],
];
export const STATUSNAME = Object.fromEntries(STATUS.map(([k, n]) => [k, n]));
export const SLOTS = [1, 2, 3, 4, 5];

/** Restmenge in g. Hat eine Rolle keine, gilt die Menge zum Status (so rechnet auch der Abzug nach einem Druck). */
export const rest = (r) => r.rest ?? STATUS.find(([k]) => k === r.status)[2] ?? 0;
export const summe = (rollen) => rollen.reduce((a, r) => a + rest(r), 0);
export const geschaetzt = (rollen) => rollen.some((r) => r.rest == null);

/** Die im Drucker zuerst, dann die mit dem wenigsten Rest. */
export const reihenfolge = (rollen) => [...rollen].sort((a, b) => (a.slot ?? 9) - (b.slot ?? 9) || rest(a) - rest(b) || a.id - b.id);

/** „2026-12-28“ → „28.12.2026“ */
export const datum = (tag) => tag?.split('-').reverse().join('.');
/** Wann eine Rolle zuletzt benutzt wurde. Angebrochen ohne Datum: Das war, bevor die Drucke gezählt wurden. */
export const benutzt = (r) => r.zuletzt ? `zuletzt ${datum(r.zuletzt)}` : r.zuerst ? `seit ${datum(r.zuerst)}` : r.status === 'voll' ? 'unbenutzt' : STATUSNAME[r.status];

/** Bekannte leere Spulen eines Herstellers, die übliche zuerst: [Gramm, Bezeichnung, …Materialien]. */
export function spulen(hersteller) {
  const n = hersteller.toLowerCase().replace(/[^a-z0-9]/g, '');
  return SPULEN[n] ?? SPULEN[n.length > 3 && Object.keys(SPULEN).find((k) => k.startsWith(n) || n.startsWith(k))] ?? [];
}
/** Gewicht der leeren Spule: von der Sorte, sonst die Vorgabe des Herstellers. null = nicht bekannt, auch bei großen Rollen. */
export function leergewicht(s) {
  if (s.leergewicht != null || (s.gewicht ?? 1000) > 1200) return s.leergewicht ?? null;
  const alle = spulen(s.hersteller), material = s.material.toUpperCase();
  return (alle.find(([, , ...fuer]) => fuer.some((m) => material.startsWith(m))) ?? alle[0])?.[0] ?? null;
}

/** Schlüssel eines Materials in den Fristen. */
export const stoff = (material) => material.trim().toUpperCase();
/** Ist die Frist seit dem letzten Trocknen um? Wer nie „getrocknet“ gesagt hat, wird nicht erinnert, leere Rollen auch nicht. */
export function trocknenFaellig(r, material, fristen, heute = new Date()) {
  const monate = fristen[stoff(material)];
  if (!monate || !r.getrocknet || r.status === 'leer') return false;
  const [jahr, monat, tag] = r.getrocknet.split('-').map(Number);
  const wieder = new Date(jahr, monat - 1 + monate, tag);
  if (wieder.getDate() !== tag) wieder.setDate(0); // 30.11. + 3 Monate ist der letzte Februar
  return wieder <= heute;
}

export const FARBTOENE = ['Weiß', 'Gelb', 'Orange', 'Rot', 'Pink', 'Lila', 'Blau', 'Grün', 'Braun', 'Grau', 'Schwarz'];

/** Nummer der Farbgruppe (siehe FARBTOENE) und Helligkeit 0–1. */
function einordnen(hex) {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
  const max = Math.max(r, g, b), min = Math.min(r, g, b), l = (max + min) / 2, d = max - min;
  const s = d ? d / (1 - Math.abs(2 * l - 1)) : 0;
  let h = !d ? 0 : max === r ? 60 * (((g - b) / d) % 6) : max === g ? 60 * ((b - r) / d + 2) : 60 * ((r - g) / d + 4);
  if (h < 0) h += 360;
  const gruppe =
    l >= 0.9 || (s < 0.25 && l >= 0.85) ? 0 : l <= 0.12 || (s < 0.15 && l < 0.2) ? 10 : s < 0.15 ? 9
    : h >= 10 && h < 45 && (l < 0.45 || s < 0.45) ? 8 : h >= 335 || h < 12 ? (l >= 0.6 ? 4 : 3) : h < 42 ? 2 : h < 64 ? 1
    : h < 170 ? 7 : h < 255 ? 6 : h < 290 ? 5 : l < 0.35 ? 5 : 4;
  return [gruppe, 0.2126 * r + 0.7152 * g + 0.0722 * b];
}
/** Zum Sortieren: Farbgruppen, darin hell → dunkel. */
export const farbrang = (hex) => { const [gruppe, hell] = einordnen(hex); return gruppe - hell / 2; };
export const farbton = (hex) => FARBTOENE[einordnen(hex)[0]];

const vorraetig = (r) => ['voll', 'angebrochen', 'halb'].includes(r.status);
/** Eine Rolle im Drucker zählt nicht, die ist ja schon in Benutzung. */
export const volleImRegal = (rollen) => rollen.filter((r) => r.status === 'voll' && !r.slot).length;

/** „ok“, „wenig“ (unter Mindestbestand), „bald“ (nur noch fast leere) oder „kaufen“. */
export function lage(sorte, rollen) {
  if (rollen.some(vorraetig)) return volleImRegal(rollen) < sorte.min_voll ? 'wenig' : 'ok';
  if (rollen.some((r) => r.status === 'nachkaufen')) return 'kaufen';
  return rollen.some((r) => r.status === 'fast_leer') ? 'bald' : 'kaufen';
}

export const ZEITRAEUME = [['alles', 'Gesamt'], ['jahr', '12 Monate', 365], ['monat', '30 Tage', 30]];

/** Was im Zeitraum abgezogen wurde, als [Eintrag, Sorte]. Was niemand mehr kennt, fehlt. */
function imZeitraum({ sorten, fruehere, verbrauch }, zeitraum, heute) {
  const tage = ZEITRAEUME.find(([k]) => k === zeitraum)[2];
  const von = tage && new Date(heute - tage * 864e5 - heute.getTimezoneOffset() * 6e4).toISOString().slice(0, 10);
  const kennt = new Map([...fruehere, ...sorten].map((s) => [s.id, s]));
  return verbrauch.filter((v) => kennt.has(v.sorte) && !(von && v.tag <= von)).map((v) => [v, kennt.get(v.sorte)]);
}
/** Sorten aus einer Map mit Gramm, die stärkste zuerst. */
const staerkste = (je) => [...je].sort((a, b) => b[1] - a[1]).map(([s]) => s);

/** Verbrauch je Sorte oder je Farbton, größter zuerst. */
export function rangliste(daten, zeitraum, nachTon, heute = new Date()) {
  const gruppen = new Map();
  for (const [v, s] of imZeitraum(daten, zeitraum, heute)) {
    const k = nachTon ? farbton(s.hex) : s.id;
    if (!gruppen.has(k)) gruppen.set(k, { k, gramm: 0, drucke: new Set(), je: new Map() });
    const e = gruppen.get(k);
    e.gramm += v.gramm;
    e.drucke.add(v.druck);
    e.je.set(s, (e.je.get(s) ?? 0) + v.gramm);
  }
  return [...gruppen.values()].sort((a, b) => b.gramm - a.gramm)
    .map(({ je, drucke, ...e }) => ({ ...e, drucke: drucke.size, sorten: staerkste(je) }));
}

/**
 * Drucke, in denen eine der Sorten (Set mit Nummern) steckt, neueste zuerst: `gramm` nur davon, `ganz` vom ganzen
 * Druck, `andere` Sorten darin. `druck` fehlt bei alten, gespeichert sind nur die letzten 100.
 */
export function druckeMit(daten, nummern, zeitraum, heute = new Date()) {
  const liste = new Map(), ende = (e) => e.schluessel.split('|')[1];
  for (const [v, s] of imZeitraum(daten, zeitraum, heute)) {
    if (!liste.has(v.druck)) liste.set(v.druck, { schluessel: v.druck, tag: v.tag, druck: daten.drucke.find((p) => p.schluessel === v.druck), gramm: 0, ganz: 0, je: new Map() });
    const e = liste.get(v.druck);
    e.ganz += v.gramm;
    if (nummern.has(s.id)) e.gramm += v.gramm; else e.je.set(s, (e.je.get(s) ?? 0) + v.gramm);
  }
  return [...liste.values()].filter((e) => e.gramm).sort((a, b) => b.tag.localeCompare(a.tag) || ende(b).localeCompare(ende(a)))
    .map(({ je, ...e }) => ({ ...e, andere: staerkste(je) }));
}
