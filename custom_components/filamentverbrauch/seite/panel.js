// Einstieg für Home Assistant: verbindet die Seite mit der Integration.
import './filament-seite.js';

const TYP = 'filamentverbrauch';
const hier = (datei) => new URL(datei, import.meta.url).href;

for (const [familie, gewicht, datei] of [['IBM Plex Sans', '400', 'plex-400'], ['IBM Plex Sans', '600', 'plex-600'], ['IBM Plex Mono', '600', 'plex-mono-600']]) {
  if (![...document.fonts].some((f) => f.family.replaceAll('"', '') === familie && f.weight === gewicht)) {
    document.fonts.add(new FontFace(familie, `url(${hier(`${datei}.woff2`)})`, { weight: gewicht, display: 'swap' }));
  }
}

/** Bestand in Home Assistant. Meldet sich bei jeder Änderung, egal wer sie gemacht hat. */
class Lager {
  daten = null;
  #marke = 0;
  #hoerer = new Set();
  #bilder = new Map();
  #ende;

  constructor(hass) {
    this.hass = hass;
    this.#ende = hass.connection.subscribeMessage(({ daten, marke }) => {
      this.daten = daten;
      this.#marke = marke;
      this.#melden();
    }, { type: `${TYP}/abonnieren` });
    this.#ende.catch((e) => { this.fehler = e.message ?? 'Keine Verbindung zur Integration'; this.#melden(); });
  }

  schliessen() {
    this.#ende.then((ab) => ab(), () => {});
    this.#bilder.forEach((url) => url && URL.revokeObjectURL(url));
  }

  abonnieren(f) { this.#hoerer.add(f); return () => this.#hoerer.delete(f); }
  #melden() { this.#hoerer.forEach((f) => f()); }

  #fragen(art, angaben) { return this.hass.callWS({ type: `${TYP}/${art}`, ...angaben }); }
  /** Eigene Änderung; nur sie nimmt „Rückgängig“ zurück. */
  async #senden(art, angaben) {
    const { ergebnis, marke } = await this.#fragen(art, angaben);
    this.eigene = marke;
    return ergebnis;
  }
  tun(befehl, angaben = {}) { return this.#senden('tun', { befehl, angaben }); }
  rueckgaengig() { return this.#senden('rueckgaengig', { marke: this.eigene ?? this.#marke }); }

  async #hochladen(datei, name) {
    const f = new FormData();
    f.append('file', datei, name);
    const r = await this.hass.fetchWithAuth('/api/file_upload', { method: 'POST', body: f });
    if (r.status === 413) throw new Error('Die Datei ist zu groß');
    if (!r.ok) throw new Error('Das Hochladen hat nicht geklappt');
    return (await r.json()).file_id;
  }
  async fotoHochladen(datei) { return (await this.#fragen('foto', { datei: await this.#hochladen(datei, 'foto') })).ergebnis; }
  async einspielen(datei) { return this.#senden('einspielen', { datei: await this.#hochladen(datei, 'backup.zip') }); }
  get darfVerwalten() { return this.hass.user?.is_admin; }

  async apps() { return (await this.#fragen('apps')).ergebnis; }
  /** Code für eine neue App („app“, als Adresse, die sie öffnet) oder für OrcaSlicer („orca“). */
  async appVerbinden(art) { return (await this.#fragen('app_verbinden', { art })).ergebnis; }
  async appTrennen(app) { await this.#fragen('app_trennen', { app }); }

  /** Adresse eines Fotos. Beim ersten Mal noch leer, danach kommt eine Meldung. */
  foto(name, klein) {
    const pfad = `/api/${TYP}/foto/${encodeURIComponent(name)}${klein ? '?klein' : ''}`;
    if (!this.#bilder.has(pfad)) {
      this.#bilder.set(pfad, null);
      this.hass.fetchWithAuth(pfad)
        .then(async (r) => { if (r.ok) { this.#bilder.set(pfad, URL.createObjectURL(await r.blob())); this.#melden(); } })
        .catch(() => this.#bilder.delete(pfad));
    }
    return this.#bilder.get(pfad);
  }
}

class FilamentPanel extends HTMLElement {
  #hass;
  #seite;

  set hass(hass) {
    this.#hass = hass;
    if (this.#seite?.lager) this.#seite.lager.hass = hass;
    this.style.colorScheme = hass.themes?.darkMode ? 'dark' : 'light';
  }
  set narrow(schmal) { this.schmal = schmal; if (this.#seite) this.#seite.menue = schmal; }

  connectedCallback() {
    // Home Assistant lässt Platz für Kamera-Loch und Gestenleiste, gibt dem Panel aber keine Höhe vor.
    this.style.cssText += ';display:block;height:calc(100dvh - var(--safe-area-inset-top, 0px) - var(--safe-area-inset-bottom, 0px))';
    this.#seite ??= this.appendChild(document.createElement('filament-seite'));
    this.#seite.menue = this.schmal;
    this.#seite.lager = new Lager(this.#hass);
  }
  disconnectedCallback() { this.#seite.lager.schliessen(); this.#seite.lager = null; }
}
customElements.get('filament-panel') ?? customElements.define('filament-panel', FilamentPanel);
