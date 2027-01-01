// Die Filament-Seite: Bestand, Slots, Nachkaufen, Drucke, Statistik.
// Bekommt ein „lager“ (siehe panel.js) und weiß nicht, woher die Daten kommen.
// Aussehen nach dem Vorbild von Spoolman (https://github.com/Donkie/Spoolman), Code eigenständig.
import { LitElement, html, svg, css, nothing, repeat, live, classMap } from './lit.js';
import { SLOTS, STATUS, STATUSNAME, ZEITRAEUME, benutzt, datum, druckeMit, farbrang, geschaetzt, lage, leergewicht, rangliste, reihenfolge, rest, spulen, stoff, summe, trocknenFaellig, volleImRegal } from './regeln.js';

const zahl = new Intl.NumberFormat('de-DE');
const g = (n) => `${zahl.format(Math.round(n))} g`;
/** Restmenge einer oder mehrerer Rollen, mit „ca.“, wenn sie nur aus dem Status kommt. „Nachschub nötig“ sagt nichts über die Menge. */
const menge = (rollen) => rollen.every((r) => r.rest == null && r.status === 'nachkaufen') ? 'Rest unbekannt' : `${geschaetzt(rollen) ? 'ca. ' : ''}${g(summe(rollen))}`;
const tag = (d) => new Date(d).toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' });
/** Heute als „JJJJ-MM-TT“, so wie Tage gespeichert werden. */
const heute = () => new Date().toLocaleDateString('sv');
const uhr = (d) => new Date(d).toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' });
const name = (s) => `${s.hersteller} ${s.linie}`.trim();
/** Ohne Endung. */
const dateiname = (p) => p.datei.replace(/\.b?gcode$/, '');
const wann = (p) => `${tag(p.ende)}, ${uhr(p.ende)} Uhr${p.abbruch ? `, bei ${p.abbruch} % abgebrochen` : ''}`;
const anzahl = (n) => (n === 1 ? '1 Druck' : `${n} Drucke`);
const undListe = new Intl.ListFormat('de-DE');
const knapp = (r) => rest(r) <= 250;
const adresse = (text) => (/^https?:\/\//i.test(text) ? text : null);
/** Ohne Link zur Sorte geht die Übersicht der Hersteller auf. */
const DATENBANK = 'https://openfilamentdatabase.org/brands';

// ------------------------------------------------------------------ Zeichen

const zeichen = (d) => svg`<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"
  fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d=${d}></path></svg>`;
const Z = {
  menue: 'M4 6h16M4 12h16M4 18h16',
  suche: 'M11 4a7 7 0 1 0 0 14a7 7 0 0 0 0-14M20 20l-4-4',
  plus: 'M12 5v14M5 12h14',
  zurueck: 'M15 5l-7 7l7 7',
  weg: 'M6 6l12 12M18 6L6 18',
  stift: 'M4 20l1-4L16 5l3 3L8 19zM14 7l3 3',
  tonne: 'M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13',
  filter: 'M4 6h16M7 12h10M10 18h4',
  griff: 'M9 6v.01M15 6v.01M9 12v.01M15 12v.01M9 18v.01M15 18v.01',
  raus: 'M14 5h5v5M19 5l-8 8M17 14v5H5V7h5',
  kopie: 'M9 9h10v11H9zM5 15V4h10',
  handy: 'M8 3h8a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H8a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1zM11 18h2',
  pc: 'M4 5h16v11H4zM9 20h6M12 16v4',
  kiste: 'M4 9l2-5h12l2 5v11H4zM4 9h16M10 13h4',
  auf: 'M7 10l5 5l5-5',
  waage: 'M4 20l1-11h14l1 11zM8 9a4 4 0 0 1 8 0M12 9l1.5-2.5',
  tropfen: 'M12 3c4 5 6 8 6 11a6 6 0 0 1-12 0c0-3 2-6 6-11z',
};

class FilamentSeite extends LitElement {
  static properties = {
    lager: { attribute: false },
    ansicht: { state: true }, sorte: { state: true }, text: { state: true }, filter: { state: true },
    filterOffen: { state: true }, sortierung: { state: true }, dialog: { state: true }, hinweis: { state: true },
    ziel: { state: true }, rolle: { state: true }, auf: { state: true }, entwurf: { state: true }, restEntwurf: { state: true }, menue: { type: Boolean }, arbeitet: { state: true },
    zeitraum: { state: true }, nachTon: { state: true },
  };

  constructor() {
    super();
    Object.assign(this, {
      ansicht: 'regal', sorte: null, text: '', filter: { status: '', hersteller: '', ort: '' },
      filterOffen: false, sortierung: 'farbe', dialog: null, hinweis: null, ziel: null, rolle: null, auf: new Set(), entwurf: null, restEntwurf: null, menue: false, arbeitet: '',
      zeitraum: 'alles', nachTon: false,
    });
  }

  willUpdate(neu) {
    if (neu.has('lager')) {
      this.abmelden?.();
      this.abmelden = this.lager?.abonnieren(() => this.requestUpdate());
    }
  }
  updated(neu) {
    const d = this.renderRoot.querySelector('dialog');
    if (d && !d.open) d.showModal();
    if (neu.has('rolle') && this.rolle) this.renderRoot.querySelector('.rolle.gemeint')?.scrollIntoView({ block: 'nearest' });
  }

  // ---------------------------------------------------------------- Helfer

  get d() { return this.lager.daten; }
  rollenVon(id) { return this.d.rollen.filter((r) => r.sorte === id); }
  sorteVon(r) { return this.d.sorten.find((s) => s.id === r.sorte); }
  rolleVon(id) { return this.d.rollen.find((r) => r.id === id); }
  imSlot(n) { return this.d.rollen.find((r) => r.slot === n); }

  /** Alle Lagerorte. „Regal“ gibt es immer, dort liegt alles ohne eigenen Ort. */
  get orte() { return [{ id: null, name: 'Regal' }, ...this.d.orte]; }
  lagerort(id) { return (this.orte.find((o) => o.id === (id ?? null)) ?? this.orte[0]).name; }
  /** Beschriftung, wenn eine Rolle aus dem Drucker an ihren Ort zurückkommt. */
  zurueck(r) { const ort = this.lagerort(r.lager); return ort === 'Regal' ? 'Ins Regal' : `Zurück: ${ort}`; }

  /** Unten kurz Bescheid geben, nach einer Änderung mit „Rückgängig“. */
  melde(text, zurueck = false) {
    clearTimeout(this.wecker);
    this.hinweis = { text, zurueck };
    this.wecker = setTimeout(() => (this.hinweis = null), zurueck ? 7000 : 5000);
  }
  /** Etwas mit dem Bestand machen. Klappt es nicht, steht der Grund unten und nichts hat sich geändert. */
  async versuche(los, meldung) {
    try {
      const ergebnis = await los();
      if (meldung) this.melde(typeof meldung === 'function' ? meldung(ergebnis) : meldung, true);
      return ergebnis;
    } catch (e) {
      this.melde(e?.message || 'Das hat nicht geklappt');
      this.requestUpdate();
      return undefined;
    }
  }
  tun(was, daten, meldung) { return this.versuche(() => this.lager.tun(was, daten), meldung); }
  async rueckgaengig() { this.hinweis = null; await this.versuche(() => this.lager.rueckgaengig()); }

  /** `rolle` ist auf der Seite der Sorte hervorgehoben. */
  zeige(ansicht, sorte = this.sorte, rolle = null) {
    this.ansicht = ansicht;
    this.sorte = sorte;
    this.rolle = rolle;
    this.renderRoot.querySelector('main')?.scrollTo(0, 0);
  }

  /** Rollen einer Sorte in der Liste zeigen oder verstecken. Ist daneben Platz, geht auch ihre Seite auf. */
  klappen(sorte) {
    const auf = new Set(this.auf);
    if (!auf.delete(sorte)) {
      auf.add(sorte);
      if (this.offsetWidth >= 900) this.zeige('regal', sorte);
    }
    this.auf = auf;
  }

  /**
   * Rolle in einen Slot legen. Steckt dort schon eine, wird gefragt; zwischen zwei Slots wird getauscht.
   * Ohne Slot kommt sie an den Lagerort `lager` (null = Regal), ohne Angabe an ihren bisherigen.
   */
  einlegen(id, slot, lager = this.rolleVon(id).lager ?? null) {
    const r = this.rolleVon(id), alte = slot && this.imSlot(slot), wer = this.sorteVon(r).farbe;
    if (slot ? r.slot === slot : !r.slot && lager === (r.lager ?? null)) return;
    if (!slot) return this.tun('rolle_ort', { id, slot: null, lager }, lager ? `${wer} liegt jetzt in „${this.lagerort(lager)}“` : `${wer} liegt im Regal`);
    if (alte && r.slot) return this.tun('rolle_ort', { id, slot, alte: 'tausch' }, `Slot ${r.slot} und Slot ${slot} getauscht`);
    if (alte) { this.dialog = { art: 'belegt', id, slot }; return; }
    this.tun('rolle_ort', { id, slot }, `${wer} steckt in Slot ${slot}`);
  }

  get offeneFragen() { return this.d.drucke.flatMap((p) => p.teile).filter((t) => t.stand === 'offen').length; }

  get einkauf() {
    const alle = this.d.sorten.filter((s) => !s.nicht_mehr).map((s) => ({ s, rollen: this.rollenVon(s.id) }))
      .map((e) => ({ ...e, lage: lage(e.s, e.rollen) }))
      .sort((a, b) => a.s.hersteller.localeCompare(b.s.hersteller, 'de') || a.s.farbe.localeCompare(b.s.farbe, 'de'));
    const teil = (l) => alle.filter((e) => e.lage === l);
    return { kaufen: teil('kaufen'), bald: teil('bald'), wenig: teil('wenig') };
  }

  get filterOrte() { return [...this.orte.map((o) => [`o${o.id ?? ''}`, o.name]), ['drucker', 'Drucker']]; }
  get liste() {
    const { status, hersteller } = this.filter;
    const ort = this.filterOrte.some(([k]) => k === this.filter.ort) && this.filter.ort;
    const worte = this.text.toLowerCase().split(/\s+/).filter(Boolean);
    const treffer = this.d.sorten.map((s) => ({ s, rollen: this.rollenVon(s.id) })).filter(({ s, rollen }) => {
      const heu = `${name(s)} ${s.farbe} ${s.material}`.toLowerCase();
      return worte.every((w) => heu.includes(w)) && (!hersteller || s.hersteller === hersteller)
        && (!status || rollen.some((r) => r.status === status))
        && (!ort || rollen.some((r) => (r.slot ? ort === 'drucker' : ort === `o${r.lager ?? ''}`)));
    });
    const nach = {
      farbe: (a, b) => farbrang(a.s.hex) - farbrang(b.s.hex),
      name: (a, b) => a.s.farbe.localeCompare(b.s.farbe, 'de'),
      hersteller: (a, b) => name(a.s).localeCompare(name(b.s), 'de') || a.s.farbe.localeCompare(b.s.farbe, 'de'),
      rest: (a, b) => summe(a.rollen) - summe(b.rollen),
    };
    return treffer.sort(nach[this.sortierung]);
  }

  // ---------------------------------------------------------------- Rahmen

  render() {
    if (!this.lager?.daten) {
      return html`<header>${this.menueKnopf()}<b class="titel"><span>Filament</span></b></header><div class="leer"><p class="leise">${this.lager?.fehler ?? 'Bestand wird geladen …'}</p></div>`;
    }
    const { kaufen, bald, wenig } = this.einkauf;
    const marke = { nachkaufen: kaufen.length + bald.length + wenig.length, drucke: this.offeneFragen };
    const reiter = [['regal', 'Bestand'], ['slots', 'Slots'], ['nachkaufen', 'Nachkaufen'], ['drucke', 'Drucke'], ['statistik', 'Statistik']];
    return html`
      <header>
        ${this.menueKnopf()}<b class="titel">${this.zeichenMarke()}<span>Filament-Regal</span></b>
        <nav>${reiter.map(([k, n]) => html`
          <button class=${classMap({ an: this.ansicht === k })} aria-current=${this.ansicht === k ? 'page' : 'false'}
            @click=${() => this.zeige(k, k === 'regal' && this.ansicht === 'regal' ? null : this.sorte)}>${n}${marke[k] ? html`<i>${marke[k]}</i>` : nothing}</button>`)}</nav>
        <label class="suche">${zeichen(Z.suche)}<input id="suche" type="search" placeholder="Suchen, z. B. „rot esun“" aria-label="Suchen"
          .value=${live(this.text)} @input=${(e) => { this.text = e.target.value; if (this.ansicht !== 'regal') this.zeige('regal', null); else if (this.text && this.offsetWidth < 900) this.sorte = null; }}></label>
        <button class="haupt neu" @click=${() => (this.dialog = { art: 'sorte', sorte: null })}>${zeichen(Z.plus)}<span>Neue Sorte</span></button>
      </header>
      ${{ regal: () => this.regal(), slots: () => this.slots(), nachkaufen: () => this.nachkaufen(), drucke: () => this.drucke(), statistik: () => this.statistik() }[this.ansicht]()}
      ${this.dialog ? this.dialogRahmen() : nothing}
      ${this.hinweis && !this.dialog ? html`<div class="hinweis" role="status"><span>${this.hinweis.text}</span>${this.hinweis.zurueck ? html`<button @click=${this.rueckgaengig}>Rückgängig</button>` : nothing}</div>` : nothing}`;
  }

  /** Auf schmalen Bildschirmen blendet Home Assistant seine Seitenleiste aus; hier kommt man wieder hin. */
  menueKnopf() {
    return this.menue ? html`<button class="nurzeichen menue" aria-label="Menü von Home Assistant" @click=${() => this.dispatchEvent(new Event('hass-toggle-menu', { bubbles: true, composed: true }))}>${zeichen(Z.menue)}</button>` : nothing;
  }

  /** Fünf Fächer in den Farben, die gerade in den Slots stecken. */
  zeichenMarke() {
    return html`<span class="marke" aria-hidden="true">${SLOTS.map((n) => { const r = this.imSlot(n); return html`<u style=${r ? `background:${this.sorteVon(r).hex}` : ''}></u>`; })}</span>`;
  }

  feld(s, klasse = '') {
    const foto = s.foto && this.lager.foto(s.foto, klasse !== 'riesig');
    return foto ? html`<img class="feld ${klasse}" src=${foto} alt="">` : html`<span class="feld ${klasse}" style="background:${s.hex}"></span>`;
  }
  balken(r, s) {
    const p = Math.min(100, (100 * rest(r)) / (s.gewicht || 1000));
    return html`<span class="balken ${knapp(r) ? 'knapp' : ''}"><u style="width:${p}%"></u></span>`;
  }
  faellig(r, s = this.sorteVon(r)) { return trocknenFaellig(r, s.material, this.d.trocknen); }
  /** Tropfen in der Liste, wenn eine der Rollen wieder getrocknet werden sollte. */
  tropfen(rollen, s) { return rollen.some((r) => this.faellig(r, s)) ? html`<span class="tropfen" role="img" aria-label="Trocknen fällig" title="Trocknen fällig">${zeichen(Z.tropfen)}</span>` : nothing; }
  ort(r) { return r.slot ? html`<span class="ort slot">Slot ${r.slot}</span>` : html`<span class="ort">${this.lagerort(r.lager)}</span>`; }

  // ---------------------------------------------------------------- Bestand

  regal() {
    const liste = this.liste, gewaehlt = this.d.sorten.find((s) => s.id === this.sorte);
    const aktiv = Object.values(this.filter).filter(Boolean).length;
    const auswahl = (k, titel, werte) => html`<label>${titel}<select id="f-${k}" @change=${(e) => (this.filter = { ...this.filter, [k]: e.target.value })}>
      <option value="" .selected=${live(!this.filter[k])}>Alle</option>${werte.map(([w, n]) => html`<option value=${w} .selected=${live(this.filter[k] === w)}>${n}</option>`)}</select></label>`;
    return html`<div class="regal ${gewaehlt ? 'offen' : ''}">
      <section class="liste" aria-label="Sorten">
        <div class="leiste">
          <button class=${classMap({ klein: true, an: aktiv > 0 })} aria-expanded=${this.filterOffen} @click=${() => (this.filterOffen = !this.filterOffen)}>${zeichen(Z.filter)}Filter${aktiv ? ` (${aktiv})` : ''}</button>
          <span class="anzahl">${liste.length} ${liste.length === 1 ? 'Sorte' : 'Sorten'}</span>
          <select id="sortierung" aria-label="Sortieren" @change=${(e) => (this.sortierung = e.target.value)}>
            ${[['farbe', 'Nach Farbe'], ['name', 'Nach Name'], ['hersteller', 'Nach Hersteller'], ['rest', 'Wenig Rest zuerst']].map(([k, n]) => html`<option value=${k} .selected=${live(this.sortierung === k)}>${n}</option>`)}</select>
        </div>
        ${this.filterOffen ? html`<div class="filter">
          ${auswahl('status', 'Status', STATUS.map(([k, n]) => [k, n]))}
          ${auswahl('hersteller', 'Hersteller', [...new Set(this.d.sorten.map((s) => s.hersteller))].sort().map((h) => [h, h]))}
          ${auswahl('ort', 'Ort', this.filterOrte)}
          ${aktiv ? html`<button class="text" @click=${() => (this.filter = { status: '', hersteller: '', ort: '' })}>Zurücksetzen</button>` : nothing}</div>` : nothing}
        <div class="zeilen">
          ${repeat(liste, (e) => e.s.id, (e) => this.zeile(e))}
          ${liste.length ? nothing : html`<p class="nichts">${this.d.sorten.length ? 'Keine Sorte passt dazu. Ändere die Suche oder setze den Filter zurück.' : 'Noch keine Sorte da. Verbinde unten deine App oder leg eine neue Sorte an.'}</p>`}
          <div class="fuss"><button class="klein" @click=${this.orteOeffnen}>${zeichen(Z.kiste)}Lagerorte</button>
          <button class="klein" @click=${this.trocknenOeffnen}>${zeichen(Z.tropfen)}Trocknen</button>
          ${this.lager.darfVerwalten ? html`<button class="klein" @click=${() => this.verbinden('app')}>${zeichen(Z.handy)}App verbinden</button>
            <button class="klein" @click=${() => this.verbinden('orca')}>${zeichen(Z.pc)}OrcaSlicer verbinden</button>
            <button class="klein" @click=${() => (this.dialog = { art: 'backup' })}>${zeichen(Z.kopie)}Backup der App einspielen</button>
            ${this.d.backup ? html`<small>Zuletzt eingespielt: Backup vom ${tag(this.d.backup)}, ${uhr(this.d.backup)} Uhr</small>` : nothing}` : nothing}</div>
        </div>
      </section>
      <main class="detail">${gewaehlt ? this.detail(gewaehlt) : this.uebersicht()}</main></div>`;
  }

  zeile({ s, rollen }) {
    const eine = rollen.length === 1 && rollen[0], viele = rollen.length > 1, auf = viele && this.auf.has(s.id);
    return html`<button class=${classMap({ zeile: true, an: s.id === this.sorte, auf })} aria-expanded=${viele ? String(auf) : nothing} @click=${() => (viele ? this.klappen(s.id) : this.zeige('regal', s.id))}>
      ${this.feld(s)}
      <span class="wer"><b>${s.farbe}</b><small>${name(s)}</small></span>
      <span class="wieviel"><b class=${eine && knapp(eine) ? 'rot' : ''}>${auf ? nothing : this.tropfen(rollen, s)}${rollen.length ? menge(rollen) : 'keine Rolle'}</b>
        <small>${eine ? this.ort(eine) : viele ? html`${rollen.length} Rollen${zeichen(Z.auf)}` : ''}</small></span>
      ${rollen.length && !auf ? html`<span class="alle">${rollen.map((r) => this.balken(r, s))}</span>` : nothing}</button>
      ${auf ? html`<div class="einzeln" role="group" aria-label="Rollen ${s.farbe}">${repeat(reihenfolge(rollen), (r) => r.id, (r) => html`<button class=${classMap({ drin: !!r.slot, an: r.id === this.rolle })} @click=${() => this.zeige('regal', s.id, r.id)}>
        <span>${this.ort(r)}<small>${benutzt(r)}</small></span><b class=${knapp(r) ? 'rot' : ''}>${this.tropfen([r], s)}${menge([r])}</b>${this.balken(r, s)}</button>`)}</div>` : nothing}`;
  }

  uebersicht() {
    const { rollen, sorten } = this.d;
    if (!sorten.length) return nothing;
    return html`<div class="leer">
      <p class="gross">${geschaetzt(rollen) ? 'ca. ' : ''}${zahl.format(Math.round(summe(rollen) / 100) / 10)} kg</p>
      <p>in ${rollen.filter((r) => r.status !== 'leer').length} Rollen und ${sorten.length} Sorten</p>
      <div class="farben" aria-hidden="true">${[...sorten].sort((a, b) => farbrang(a.hex) - farbrang(b.hex)).map((s) => html`<u style="background:${s.hex};flex:${Math.max(120, summe(this.rollenVon(s.id)))}"></u>`)}</div>
      <p class="leise">Wähle links eine Sorte, um ihre Rollen, den Kommentar und die Druckdaten zu sehen.</p></div>`;
  }

  detail(s) {
    const rollen = reihenfolge(this.rollenVon(s.id));
    // Beim Tippen bleibt die Reihenfolge, wie sie ist: Umsortiert verlöre das Feld die Eingabe.
    if (this.restEntwurf) rollen.sort((a, b) => this.restEntwurf.folge.indexOf(a.id) - this.restEntwurf.folge.indexOf(b.id));
    const wert = (n, w) => html`<dt>${n}</dt><dd>${w ?? '–'}</dd>`;
    return html`
      <button class="text nurschmal" @click=${() => (this.sorte = null)}>${zeichen(Z.zurueck)}Alle Sorten</button>
      <div class="kopf">${this.feld(s, 'riesig')}
        <div class="wer"><h1>${s.farbe}</h1><p>${name(s)}</p></div>
        <div class="tasten"><button class="klein" @click=${() => (this.dialog = { art: 'sorte', sorte: s })}>${zeichen(Z.stift)}Bearbeiten</button>
          ${adresse(s.link) ? html`<a class="klein knopf" href=${s.link} target="_blank" rel="noopener noreferrer">${zeichen(Z.raus)}Kaufen</a>` : nothing}
          <a class="klein knopf" href=${adresse(s.datenbank) ?? DATENBANK} target="_blank" rel="noopener noreferrer" title="Open Filament Database">${zeichen(Z.raus)}Datenbank</a></div></div>
      <p class="menge"><b>${menge(rollen)}</b> in ${rollen.length === 1 ? 'einer Rolle' : `${rollen.length} Rollen`}</p>
      <div class="rollen">${repeat(rollen, (r) => r.id, (r) => html`<div class=${classMap({ rolle: true, gemeint: r.id === this.rolle })}>
        ${this.balken(r, s)}
        ${this.restFeld(r, rollen)}
        <select id="status-${r.id}" aria-label="Status" @change=${(e) => this.tun('rolle_status', { id: r.id, status: e.target.value }, `Status: ${STATUSNAME[e.target.value]}`)}>
          ${STATUS.map(([k, n]) => html`<option value=${k} .selected=${live(r.status === k)}>${n}</option>`)}</select>
        <select id="ort-${r.id}" aria-label="Ort" @change=${(e) => { const [art, n] = [e.target.value[0], +e.target.value.slice(1) || null]; if (art === '+') this.orteOeffnen(); else if (art === 's') this.einlegen(r.id, n); else this.einlegen(r.id, null, n); this.requestUpdate(); }}>
          ${this.orte.map((o) => html`<option value="o${o.id ?? ''}" .selected=${live(!r.slot && (r.lager ?? null) === o.id)}>${o.name}</option>`)}
          ${SLOTS.map((n) => { const x = this.imSlot(n); return html`<option value="s${n}" .selected=${live(r.slot === n)}>Slot ${n}${x && x !== r ? ` (${this.sorteVon(x).farbe})` : ''}</option>`; })}
          <option value="+">Lagerorte bearbeiten …</option></select>
        <span class="tag" title=${r.tag ? 'NFC-Tag ist verknüpft' : 'Kein NFC-Tag'}>${r.tag ? 'NFC' : ''}</span>
        <button class="nurzeichen" aria-label="Rolle löschen" title="Rolle löschen" @click=${() => this.tun('rolle_loeschen', { id: r.id }, 'Rolle gelöscht')}>${zeichen(Z.tonne)}</button>
        <div class="unten"><button class="daten" aria-label="Daten der Rolle ändern" @click=${() => (this.dialog = { art: 'daten', id: r.id })}>${[['Angelegt', r.angelegt && tag(r.angelegt)], ['Zuerst benutzt', datum(r.zuerst)], ['Zuletzt benutzt', datum(r.zuletzt)], ['Getrocknet', datum(r.getrocknet)]]
          .map(([was, w]) => html`<span>${was} <b>${w || '–'}</b></span>`)}${zeichen(Z.stift)}</button>
          <div class="griffe"><button class="klein" @click=${() => (this.dialog = { art: 'wiegen', id: r.id })}>${zeichen(Z.waage)}Wiegen</button>
          <button class=${classMap({ klein: true, an: this.faellig(r, s) })} ?disabled=${r.getrocknet === heute()} @click=${() => this.tun('rolle_daten', { id: r.id, getrocknet: heute() }, 'Heute getrocknet')}>${zeichen(Z.tropfen)}Heute getrocknet</button>
          ${this.faellig(r, s) ? html`<button class="text faellig" @click=${this.trocknenOeffnen}>Trocknen fällig</button>` : nothing}</div></div></div>`)}
        <button class="text" @click=${() => this.tun('rolle_neu', { sorte: s.id }, 'Volle Rolle hinzugefügt')}>${zeichen(Z.plus)}Volle Rolle hinzufügen</button></div>
      <div class="spalten">
        <section><h2>Druckdaten</h2><dl>
          ${wert('Material', s.material)}${wert('Farbwert', html`<span class="punkt" style="background:${s.hex}"></span>${s.hex.toUpperCase()}`)}
          ${wert('Durchmesser', `${zahl.format(s.durchmesser)} mm`)}${wert('Düse', s.duese && `${s.duese} °C`)}${wert('Bett', s.bett && `${s.bett} °C`)}${wert('Volle Rolle', s.gewicht && g(s.gewicht))}${wert('Leere Spule', leergewicht(s) == null ? null : `${g(leergewicht(s))}${s.leergewicht == null ? ' (Vorgabe)' : ''}`)}</dl></section>
        <section><h2>Nachkaufen</h2>
          <div class="stellen"><span>Mindestbestand<small>${s.min_voll ? `${volleImRegal(rollen)} von ${s.min_voll} voll auf Lager` : 'aus'}</small></span>
            <button class="nurzeichen" aria-label="Weniger" ?disabled=${!s.min_voll} @click=${() => this.tun('sorte_speichern', { sorte: { id: s.id, min_voll: s.min_voll - 1 } })}>−</button><b>${s.min_voll}</b>
            <button class="nurzeichen" aria-label="Mehr" ?disabled=${s.min_voll >= 9} @click=${() => this.tun('sorte_speichern', { sorte: { id: s.id, min_voll: s.min_voll + 1 } })}>+</button></div>
          <label class="stellen"><span>Nicht mehr kaufen<small>kommt nie auf die Nachkaufliste</small></span>
            <input id="nichtmehr" type="checkbox" class="schalter" .checked=${live(s.nicht_mehr)} @change=${(e) => this.tun('sorte_speichern', { sorte: { id: s.id, nicht_mehr: e.target.checked } })}></label></section>
      </div>
      ${this.kommentar(s)}`;
  }

  /** Restmenge einer Rolle. Wie beim Kommentar steht das Getippte in `restEntwurf`, bis es gespeichert ist. */
  restFeld(r, rollen) {
    const entwurf = this.restEntwurf?.rolle === r.id ? this.restEntwurf : null;
    const weg = (e) => { if (this.restEntwurf === e) this.restEntwurf = null; };
    const speichern = async () => {
      if (!entwurf) return;
      entwurf.gesichert = true;
      const n = Math.min(5000, Math.max(0, Math.round(+entwurf.text || 0)));
      if (entwurf.text !== '') await this.tun('rolle_rest', { id: r.id, rest: n }, `Restmenge: ${g(n)}`);
      weg(entwurf);
    };
    return html`<label class="rest"><input id="rest-${r.id}" type="number" min="0" max="5000" inputmode="numeric" aria-label="Restmenge in Gramm" .value=${live(entwurf?.text ?? String(r.rest ?? ''))} placeholder=${rest(r)}
      @input=${(e) => (this.restEntwurf = { rolle: r.id, text: e.target.value, folge: rollen.map((x) => x.id) })} @change=${speichern}
      @blur=${() => { if (entwurf && !entwurf.gesichert) weg(entwurf); }}>g</label>`;
  }

  /** Was gerade getippt wird, steht in `entwurf`. Sonst verschwände es, wenn sich nebenher der Bestand ändert. */
  kommentar(s) {
    const entwurf = this.entwurf?.sorte === s.id ? this.entwurf : null;
    const speichern = async () => {
      if (!entwurf) return;
      if (entwurf.text.trim() !== s.kommentar && await this.tun('sorte_speichern', { sorte: { id: s.id, kommentar: entwurf.text } }, 'Kommentar gespeichert') === undefined) return;
      if (this.entwurf === entwurf) this.entwurf = null;
    };
    return html`<section><h2>Kommentar</h2>
      <textarea id="kommentar" rows="3" maxlength="10000" aria-label="Kommentar" placeholder="Wie druckt es sich? Temperatur, Haftung, Fäden …" .value=${live(entwurf?.text ?? s.kommentar)}
        @input=${(e) => (this.entwurf = { sorte: s.id, text: e.target.value })} @change=${speichern}></textarea>
      ${entwurf ? html`<button class="klein haupt" @click=${speichern}>Speichern</button>` : nothing}</section>`;
  }

  // ---------------------------------------------------------------- Slots

  ziehen(r) {
    return {
      los: (e) => { e.dataTransfer.setData('text/plain', String(r.id)); e.dataTransfer.effectAllowed = 'move'; this.gezogen = r.id; },
      ende: () => { this.gezogen = null; this.ziel = null; },
    };
  }
  ablegen(ziel, slot, lager) {
    return {
      ueber: (e) => { if (!this.gezogen) return; e.preventDefault(); if (this.ziel !== ziel) this.ziel = ziel; },
      weg: (e) => { if (!e.currentTarget.contains(e.relatedTarget)) this.ziel = null; },
      los: (e) => { e.preventDefault(); const id = this.gezogen; this.ziel = null; this.gezogen = null; if (id) this.einlegen(id, slot, lager); },
    };
  }

  slots() {
    const frei = this.d.rollen.filter((r) => !r.slot && r.status !== 'leer').map((r) => ({ r, s: this.sorteVon(r) }))
      .sort((a, b) => farbrang(a.s.hex) - farbrang(b.s.hex) || rest(a.r) - rest(b.r));
    // Das Regal ist meist am vollsten und kommt zuletzt, so sind die anderen Orte beim Ziehen nah.
    const [regal, ...eigene] = this.orte, orte = [...eigene, regal];
    return html`<main class="seite">
      <div class="slots">${SLOTS.map((n) => {
        const r = this.imSlot(n), s = r && this.sorteVon(r), z = r && this.ziehen(r), a = this.ablegen(n, n);
        return html`<button class="platz ${r ? '' : 'frei'} ${this.ziel === n ? 'ziel' : ''}" draggable=${r ? 'true' : 'false'} aria-label="Slot ${n}: ${s ? `${s.farbe}, ${menge([r])}` : 'frei'}"
          @dragstart=${z?.los} @dragend=${z?.ende} @dragover=${a.ueber} @dragleave=${a.weg} @drop=${a.los}
          @click=${() => (this.dialog = { art: 'slot', slot: n })}>
          <span class="flaeche" style=${s ? `background:${s.hex}` : ''}><i>${n}</i></span>
          <span class="wer"><b>${s ? s.farbe : 'Frei'}</b><small>${s ? name(s) : 'Rolle einlegen'}</small></span>
          ${r ? html`<span class="wieviel ${knapp(r) ? 'rot' : ''}">${menge([r])}</span>${this.balken(r, s)}` : nothing}</button>`; })}</div>
      <div class="oben lagerkopf"><p class="leise"><span class="nurmaus">Zieh eine Rolle auf einen Slot${orte.length > 1 ? ' oder einen Lagerort' : ''}, oder klick den Slot an.</span><span class="nurfinger">Tipp auf einen Slot, um eine Rolle einzulegen.</span></p>
        <button class="klein" @click=${this.orteOeffnen}>${zeichen(Z.kiste)}Lagerorte</button></div>
      ${orte.map((o) => { const ziel = `o${o.id}`, ab = this.ablegen(ziel, null, o.id), hier = frei.filter(({ r }) => (r.lager ?? null) === o.id); return html`<section class="ablage ${this.ziel === ziel ? 'ziel' : ''}" aria-label=${o.name} @dragover=${ab.ueber} @dragleave=${ab.weg} @drop=${ab.los}>
        <h2>${orte.length > 1 ? o.name : 'Im Regal'}</h2>
        ${hier.length ? nothing : html`<p class="leise">Hier liegt gerade nichts.</p>`}
        <div class="kacheln">${hier.map(({ r, s }) => { const z = this.ziehen(r); return html`<button class="kachel" draggable="true" @dragstart=${z.los} @dragend=${z.ende} @click=${() => this.zeige('regal', s.id, r.id)}>
          ${this.feld(s)}<span class="wer"><b>${s.farbe}</b><small>${name(s)}</small></span><span class="wieviel ${knapp(r) ? 'rot' : ''}">${menge([r])}</span></button>`; })}</div></section>`; })}</main>`;
  }

  // ---------------------------------------------------------------- Nachkaufen

  nachkaufen() {
    const e = this.einkauf, leer = !e.kaufen.length && !e.bald.length && !e.wenig.length;
    const teil = (titel, hinweis, liste, grund) => liste.length ? html`<section><h2>${titel}</h2><p class="leise">${hinweis}</p>
      ${liste.map(({ s, rollen }) => html`<div class="posten">${this.feld(s)}<button class="wer text" @click=${() => this.zeige('regal', s.id)}><b>${s.farbe}</b><small>${name(s)}</small></button>
        <span class="grund">${grund(s, rollen)}</span>${adresse(s.link) ? html`<a class="klein knopf" href=${s.link} target="_blank" rel="noopener noreferrer">${zeichen(Z.raus)}Kaufen</a>` : nothing}</div>`)}</section>` : nothing;
    const uebrig = (_, rollen) => (rollen.length ? (menge(rollen).startsWith('Rest') ? menge(rollen) : `noch ${menge(rollen)}`) : 'keine Rolle');
    return html`<main class="seite schmal">
      ${leer ? html`<div class="leer"><p class="gross">Alles da</p><p class="leise">Hier landet, was fast leer ist oder unter dem Mindestbestand liegt.</p></div>` : html`
        <div class="oben"><h1>Nachkaufen</h1><button class="klein" @click=${this.kopieren}>${zeichen(Z.kopie)}${this.kopiert ? 'Kopiert' : 'Liste kopieren'}</button></div>`}
      ${teil('Jetzt', 'Leer oder auf „Nachschub nötig“ gesetzt', e.kaufen, uebrig)}
      ${teil('Bald fällig', 'Nur noch fast leere Rollen', e.bald, uebrig)}
      ${teil('Mindestbestand', 'Zu wenig volle Rollen auf Lager', e.wenig, (s, rollen) => `${volleImRegal(rollen)} von ${s.min_voll} voll`)}</main>`;
  }
  async kopieren() {
    const { kaufen, bald, wenig } = this.einkauf;
    const block = (t, l) => (l.length ? `${t}:\n${l.map(({ s }) => `• ${s.farbe} – ${name(s)}`).join('\n')}\n\n` : '');
    try { await navigator.clipboard.writeText((block('Filament nachkaufen', kaufen) + block('Bald fällig', bald) + block('Mindestbestand', wenig)).trim()); this.kopiert = true; }
    catch { this.kopiert = false; }
    this.requestUpdate();
    setTimeout(() => { this.kopiert = false; this.requestUpdate(); }, 2000);
  }

  // ---------------------------------------------------------------- Drucke

  drucke() {
    const wahl = (p, i) => () => (this.dialog = { art: 'rolle', druck: p.id, teil: i });
    if (!this.d.drucke.length) return html`<main class="seite schmal"><div class="leer"><p class="gross">Noch kein Druck</p><p class="leise">Nach dem nächsten Druck steht hier, wie viel von welcher Rolle abgezogen wurde.</p></div></main>`;
    return html`<main class="seite schmal"><div class="oben"><h1>Letzte Drucke</h1></div>
      ${this.d.drucke.slice(0, 20).map((p) => { const ganz = p.teile.reduce((a, t) => a + t.gramm, 0); return html`<article class="druck ${p.teile.some((t) => t.stand === 'offen') ? 'frage' : ''}">
        <div class="wann"><b>${dateiname(p)}</b><small>${wann(p)}</small><span>${g(ganz)}</span></div>
        ${p.teile.map((t, i) => { const r = t.rolle && this.rolleVon(t.rolle), s = r && this.sorteVon(r); const farbe = html`
          ${s ? this.feld(s) : html`<span class="feld leerfeld">?</span>`}
          <span class="wer"><b>${s ? s.farbe : t.stand === 'nicht' ? 'Nicht abgezogen' : t.stand === 'offen' ? 'Welche Rolle war es?' : 'Rolle gelöscht'}</b>
            <small>${g(t.gramm)}${` aus Slot ${t.slot}`}${t.gemeldet ? '' : ' laut Datei'}${r ? `, noch ${menge([r])}` : ''}</small></span>`;
          return html`<div class="teil">${s ? html`<button class="farbe" title="Drucke mit dieser Farbe" @click=${() => (this.dialog = { art: 'drucke', sorte: s, zeitraum: 'alles' })}>${farbe}</button>` : farbe}
          <span class="tasten">${t.stand === 'gebucht' ? html`<button class="klein" @click=${wahl(p, i)}>Andere Rolle</button><button class="klein" @click=${() => this.tun('teil_nicht', { druck: p.id, teil: i }, `${g(t.gramm)} zurückgegeben`)}>Nicht abziehen</button>`
            : html`<button class=${t.stand === 'offen' ? 'haupt klein' : 'klein'} @click=${wahl(p, i)}>Rolle wählen</button>${t.stand === 'offen' ? html`<button class="klein" @click=${() => this.tun('teil_nicht', { druck: p.id, teil: i }, 'Wird nicht abgezogen')}>Nicht abziehen</button>` : nothing}`}</span></div>`; })}</article>`; })}</main>`;
  }

  // ---------------------------------------------------------------- Statistik

  statistik() {
    const { verbrauch } = this.d;
    if (!verbrauch.length) return html`<main class="seite schmal"><div class="leer"><p class="gross">Noch nichts verbraucht</p><p class="leise">Nach dem nächsten Druck steht hier, welche Farbe du am meisten nimmst.</p></div></main>`;
    const liste = rangliste(this.d, this.zeitraum, this.nachTon), erste = liste[0];
    const titel = (e) => (this.nachTon ? e.k : e.sorten[0].farbe);
    const wer = (e) => (this.nachTon ? e.sorten.map((s) => `${s.farbe} (${name(s)})`).join(', ') : name(e.sorten[0]));
    const wahl = (was, werte) => html`<div class="umschalter" role="group">${werte.map(([k, n]) => html`<button class=${classMap({ an: this[was] === k })} aria-pressed=${this[was] === k ? 'true' : 'false'} @click=${() => (this[was] = k)}>${n}</button>`)}</div>`;
    const zeile = (e) => html`${this.feld(e.sorten[0])}<span class="wer"><b>${titel(e)}</b><small>${wer(e)}</small></span>
      <span class="wieviel"><b>${g(e.gramm)}</b><small>${anzahl(e.drucke)}</small></span>
      <span class="streifen" aria-hidden="true"><u style="background:${e.sorten[0].hex};width:${(100 * e.gramm) / erste.gramm}%"></u></span>`;
    return html`<main class="seite schmal"><div class="oben"><h1>Statistik</h1></div>
      <div class="tasten schalterzeile">${wahl('zeitraum', ZEITRAEUME)}${wahl('nachTon', [[false, 'Sorten'], [true, 'Farbtöne']])}</div>
      ${erste ? html`<div class="sieger">${this.feld(erste.sorten[0], 'riesig')}<div class="wer"><small>Am meisten genommen</small><h2>${titel(erste)}</h2><p class="menge"><b>${g(erste.gramm)}</b></p></div></div>
        <ol class="rang">${liste.map((e) => html`<li><button title="Drucke mit dieser Farbe" @click=${() => (this.dialog = { art: 'drucke', sorte: e.sorten[0], ton: this.nachTon ? e.k : null, zeitraum: this.zeitraum })}>${zeile(e)}</button></li>`)}</ol>`
        : html`<p class="nichts">In diesem Zeitraum wurde noch nichts abgezogen.</p>`}
      <p class="leise">Gezählt wird, was nach Drucken abgezogen wurde, seit dem ${tag(`${verbrauch.map((v) => v.tag).sort()[0]}T12:00`)}. Gelöschte Rollen und Sorten zählen weiter mit.</p></main>`;
  }

  // ---------------------------------------------------------------- Dialoge

  zu() { this.dialog = null; if (this.hinweis && !this.hinweis.zurueck) this.hinweis = null; }
  dialogRahmen() {
    const { titel, inhalt } = { belegt: () => this.dlgBelegt(), slot: () => this.dlgSlot(), rolle: () => this.dlgRolle(), drucke: () => this.dlgDrucke(), sorte: () => this.dlgSorte(), backup: () => this.dlgBackup(), verbinden: () => this.dlgVerbinden(), orte: () => this.dlgOrte(), daten: () => this.dlgDaten(), wiegen: () => this.dlgWiegen(), trocknen: () => this.dlgTrocknen() }[this.dialog.art]();
    return html`<dialog @close=${this.zu} @click=${(e) => e.target.localName === 'dialog' && this.zu()} aria-label=${titel}>
      <div class="inhalt"><div class="oben"><h2>${titel}</h2><button class="nurzeichen" aria-label="Schließen" @click=${this.zu}>${zeichen(Z.weg)}</button></div>${!this.hinweis ? nothing : this.hinweis.zurueck ? html`<p role="status">${this.hinweis.text} <button class="text" @click=${this.rueckgaengig}>Rückgängig</button></p>` : html`<p class="rot" role="alert">${this.hinweis.text}</p>`}${inhalt}</div></dialog>`;
  }
  rollenwahl(rollen, los) {
    return html`<div class="wahl-liste">${rollen.map((r) => ({ r, s: this.sorteVon(r) })).sort((a, b) => !!b.r.slot - !!a.r.slot || (a.r.slot ?? 0) - (b.r.slot ?? 0) || farbrang(a.s.hex) - farbrang(b.s.hex))
      .map(({ r, s }) => html`<button @click=${() => { this.zu(); los(r); }}>${this.feld(s)}<span class="wer"><b>${s.farbe}</b><small>${name(s)}</small></span><span class="wieviel"><b>${menge([r])}</b><small>${this.ort(r)}</small></span></button>`)}</div>`;
  }
  dlgBelegt() {
    const { id, slot } = this.dialog, neu = this.sorteVon(this.rolleVon(id)), alt = this.sorteVon(this.imSlot(slot) ?? this.rolleVon(id));
    const los = (alte) => () => { this.zu(); this.tun('rolle_ort', { id, slot, alte }, `${neu.farbe} steckt in Slot ${slot}`); };
    return { titel: `Slot ${slot} ist belegt`, inhalt: html`<p>Dort steckt ${alt.farbe}. Was passiert mit der Rolle, wenn ${neu.farbe} hineinkommt?</p>
      <div class="tasten"><button class="haupt" @click=${los('regal')}>${this.zurueck(this.imSlot(slot) ?? this.rolleVon(id))}</button><button @click=${los('leer')}>Sie ist leer</button><button class="text" @click=${this.zu}>Abbrechen</button></div>` };
  }
  dlgSlot() {
    const n = this.dialog.slot, r = this.imSlot(n), s = r && this.sorteVon(r);
    return { titel: `Slot ${n}`, inhalt: html`
      ${r ? html`<div class="posten">${this.feld(s)}<span class="wer"><b>${s.farbe}</b><small>${name(s)}, ${menge([r])}</small></span></div>
        <div class="tasten"><button class="klein" @click=${() => { this.zu(); this.einlegen(r.id, null); }}>${this.zurueck(r)}</button><button class="klein" @click=${() => { this.zu(); this.tun('rolle_status', { id: r.id, status: 'leer' }, `${s.farbe} ist leer`); }}>Ist leer</button>
        <button class="klein" @click=${() => { this.zu(); this.zeige('regal', s.id, r.id); }}>Details</button></div><h3>Andere Rolle einlegen</h3>` : html`<h3>Rolle einlegen</h3>`}
      ${this.rollenwahl(this.d.rollen.filter((x) => x !== r && x.status !== 'leer' && !x.slot), (x) => this.einlegen(x.id, n))}` };
  }
  dlgRolle() {
    const { druck, teil } = this.dialog, t = this.d.drucke.find((p) => p.id === druck).teile[teil];
    return { titel: 'Welche Rolle war es?', inhalt: html`<p class="leise">${g(t.gramm)} werden abgezogen.</p>
      ${this.rollenwahl(this.d.rollen.filter((x) => x.status !== 'leer' && x.id !== t.rolle), (x) => this.tun('teil_zuordnen', { druck, teil, rolle: x.id }, `${g(t.gramm)} von ${this.sorteVon(x).farbe} abgezogen`))}` };
  }
  /** Alle Drucke mit einer Sorte oder, mit `ton`, mit den Sorten eines Farbtons. */
  dlgDrucke() {
    const { sorte, ton, zeitraum } = this.dialog;
    const e = rangliste(this.d, zeitraum, !!ton).find((x) => x.k === (ton ?? sorte.id)) ?? { gramm: 0, drucke: 0, sorten: [sorte] };
    const wer = ton ? e.sorten.map((s) => `${s.farbe} (${name(s)})`).join(', ') : name(e.sorten[0]);
    return { titel: ton ?? e.sorten[0].farbe, inhalt: html`<div class="posten">${this.feld(e.sorten[0])}<span class="wer"><span>${wer}</span><small>${ZEITRAEUME.find(([k]) => k === zeitraum)[1]}</small></span><span class="wieviel"><b>${g(e.gramm)}</b><small>${anzahl(e.drucke)}</small></span></div>
      <ul class="druckliste" tabindex="0" aria-label="Drucke">${druckeMit(this.d, new Set(e.sorten.map((s) => s.id)), zeitraum).map((p) => html`<li><span class="wer"><b>${p.druck ? dateiname(p.druck) : 'Älterer Druck'}</b>
        <small>${p.druck ? wann(p.druck) : datum(p.tag)}${p.andere.length ? `, mit ${undListe.format(p.andere.map((s) => s.farbe))}, zusammen ${g(p.ganz)}` : ''}</small></span><span class="wieviel"><b>${g(p.gramm)}</b></span></li>`)}</ul>
      ${!ton && this.d.sorten.some((s) => s.id === sorte.id) ? html`<div class="tasten"><button @click=${() => { this.zu(); this.zeige('regal', sorte.id); }}>Zur Sorte</button></div>` : nothing}` };
  }
  dlgSorte() {
    const alt = this.dialog.sorte, w = this.dialog.werte ??= { ...(alt ?? { hersteller: '', linie: '', material: 'PLA', farbe: '', hex: '#e8711c', duese: 210, bett: 60, gewicht: 1000, leergewicht: null, durchmesser: 1.75, link: '', datenbank: '', foto: null }) };
    const feld = (k, titel, art = 'text', mehr = {}) => html`<label class=${mehr.breit ? 'breit' : ''}>${titel}<input id="s-${k}" type=${art} step=${mehr.schritt ?? nothing} ?required=${mehr.pflicht} list=${mehr.liste ?? nothing} placeholder=${mehr.platz ?? nothing} .value=${live(String(w[k] ?? ''))}
      @input=${(e) => { w[k] = art === 'number' ? (e.target.value === '' ? null : +e.target.value) : e.target.value; if (['hex', 'hersteller', 'material', 'gewicht'].includes(k)) this.requestUpdate(); }}></label>`;
    const bild = async (e) => {
      const datei = e.target.files[0];
      if (!datei) return;
      this.arbeitet = 'Foto wird hochgeladen …';
      const foto = await this.versuche(() => this.lager.fotoHochladen(datei));
      this.arbeitet = '';
      if (foto) w.foto = foto;
    };
    const speichern = async (e) => {
      e.preventDefault();
      const { id, angelegt, ...rest } = w;
      const nummer = await this.tun('sorte_speichern', { sorte: alt ? { id, ...rest } : rest }, alt ? 'Gespeichert' : `${w.farbe} angelegt, mit einer vollen Rolle`);
      if (nummer) { this.zu(); this.zeige('regal', nummer); }
    };
    return { titel: alt ? 'Sorte bearbeiten' : 'Neue Sorte', inhalt: html`<form class="maske" @submit=${speichern}>
      <div class="bild">${this.feld(w, 'riesig')}<label class="klein knopf">${this.arbeitet || (w.foto ? 'Anderes Foto' : 'Foto wählen')}<input id="s-foto" type="file" accept="image/jpeg,image/png,image/webp" ?disabled=${!!this.arbeitet} @change=${bild}></label>${w.foto ? html`<button type="button" class="text" @click=${() => { w.foto = null; this.requestUpdate(); }}>Entfernen</button>` : nothing}</div>
      ${feld('hersteller', 'Hersteller', 'text', { pflicht: true, liste: 'hersteller' })}<datalist id="hersteller">${[...new Set(this.d.sorten.map((s) => s.hersteller))].map((h) => html`<option value=${h}></option>`)}</datalist>
      ${feld('linie', 'Produktlinie')}${feld('farbe', 'Farbname', 'text', { pflicht: true })}${feld('hex', 'Farbe', 'color')}${feld('material', 'Material', 'text', { pflicht: true })}${feld('durchmesser', 'Durchmesser (mm)', 'number', { schritt: '0.05' })}
      ${feld('duese', 'Düse (°C)', 'number')}${feld('bett', 'Bett (°C)', 'number')}${feld('gewicht', 'Volle Rolle (g)', 'number')}${feld('leergewicht', 'Leere Spule (g)', 'number', { platz: leergewicht({ ...w, leergewicht: null }) ?? 'nicht bekannt' })}${feld('link', 'Kauflink', 'url', { breit: true })}
      ${feld('datenbank', 'Link zur Open Filament Database', 'url', { breit: true, platz: `${DATENBANK}/…` })}
      <div class="tasten breit"><button class="haupt" ?disabled=${!!this.arbeitet}>${alt ? 'Speichern' : 'Anlegen'}</button><button type="button" class="text" @click=${this.zu}>Abbrechen</button>
        ${alt ? html`<button type="button" class="text rot rechts" @click=${() => { this.zu(); this.sorte = null; this.tun('sorte_loeschen', { id: alt.id }, `${alt.farbe} gelöscht`); }}>Sorte löschen</button>` : nothing}</div></form>` };
  }

  dlgDaten() {
    const { id } = this.dialog, r = this.rolleVon(id);
    const vorher = this.dialog.vorher ??= { angelegt: r.angelegt ? new Date(r.angelegt).toLocaleDateString('sv') : '', zuerst: r.zuerst ?? '', zuletzt: r.zuletzt ?? '', getrocknet: r.getrocknet ?? '' };
    const w = this.dialog.werte ??= { ...vorher };
    const feld = (k, titel) => html`<label>${titel}<input id="d-${k}" type="date" max=${heute()} .value=${live(w[k])} @input=${(e) => (w[k] = e.target.value)}></label>`;
    const speichern = async (e) => {
      e.preventDefault();
      const neu = Object.fromEntries(Object.entries(w).filter(([k, t]) => t !== vorher[k] && (t || k !== 'angelegt')).map(([k, t]) => [k, k === 'angelegt' ? new Date(`${t}T12:00`).getTime() : t || null]));
      if (Object.keys(neu).length && await this.versuche(() => this.lager.tun('rolle_daten', { id, ...neu }).then(() => true), 'Daten gespeichert') === undefined) return;
      this.zu();
    };
    return { titel: 'Daten der Rolle', inhalt: html`<form class="maske" @submit=${speichern}>${feld('angelegt', 'Angelegt')}${feld('zuerst', 'Zuerst benutzt')}${feld('zuletzt', 'Zuletzt benutzt')}${feld('getrocknet', 'Zuletzt getrocknet')}
      <p class="leise breit">„Zuerst“ und „zuletzt benutzt“ kommen aus den Drucken, solange du nichts einträgst. „Zuletzt“ von Hand gilt bis zum nächsten Druck. Geleert kommen beide wieder aus den Drucken.</p>
      <div class="tasten breit"><button class="haupt">Speichern</button><button type="button" class="text" @click=${this.zu}>Abbrechen</button></div></form>` };
  }

  /** Restmenge = Gewicht samt Spule minus leere Spule. Was als leere Spule dasteht, merkt sich die Sorte. */
  dlgWiegen() {
    const { id } = this.dialog, s = this.dialog.sorte ??= this.sorteVon(this.rolleVon(id));
    const w = this.dialog.werte ??= { gewogen: '', leer: String(leergewicht(s) ?? '') };
    const auswahl = spulen(s.hersteller), fertig = w.gewogen !== '' && w.leer !== '';
    const [gewogen, leer] = [w.gewogen, w.leer].map((x) => Math.round(+x));
    const feld = (k, titel, mehr) => html`<label>${titel}<input id="w-${k}" type="number" min="0" max=${mehr} step="any" inputmode="decimal" required ?autofocus=${k === 'gewogen'} .value=${live(w[k])} @input=${(e) => { w[k] = e.target.value; this.requestUpdate(); }}></label>`;
    const speichern = async (e) => {
      e.preventDefault();
      if (await this.versuche(() => this.lager.tun('rolle_wiegen', { id, gewogen, leer }).then(() => true), `Gewogen: noch ${g(Math.max(0, gewogen - leer))}`)) this.zu();
    };
    return { titel: `${s.farbe} wiegen`, inhalt: html`<form class="maske" @submit=${speichern}>${feld('gewogen', 'Gewicht samt Spule (g)', 10000)}${feld('leer', 'Leere Spule (g)', 5000)}
      ${auswahl.length > 1 ? html`<div class="tasten breit" role="group" aria-label="Leere Spulen von ${s.hersteller}">${auswahl.map(([gramm, was]) => html`<button type="button" class=${classMap({ klein: true, an: w.leer === String(gramm) })} @click=${() => { w.leer = String(gramm); this.requestUpdate(); }}>${was}: ${g(gramm)}</button>`)}</div>` : nothing}
      <p class="leise breit">${w.leer === '' ? 'Das Gewicht der leeren Spule fehlt. Wieg einmal eine leere, die Sorte merkt es sich.' : leer === s.leergewicht ? 'Das Gewicht der leeren Spule steht so an dieser Sorte.' : auswahl.some(([gramm]) => gramm === leer) ? `Für ${s.hersteller} ist das ein üblicher Wert. Passt er nicht zu deiner Spule, ändere ihn, die Sorte merkt ihn sich.` : 'Die Sorte merkt sich dieses Gewicht der leeren Spule.'}</p>
      <p class="menge breit" role="status">${!fertig ? html`<b>–</b> Restmenge` : html`<b>${g(Math.max(0, gewogen - leer))}</b> Restmenge`}</p>
      ${fertig && gewogen < leer ? html`<p class="rot breit">Das ist leichter als die leere Spule. Stimmt ihr Gewicht?</p>` : nothing}
      <div class="tasten breit"><button class="haupt">Speichern</button><button type="button" class="text" @click=${this.zu}>Abbrechen</button></div></form>` };
  }

  trocknenOeffnen() { this.dialog = { art: 'trocknen' }; }
  dlgTrocknen() {
    const fristen = this.d.trocknen, stoffe = [...new Set([...this.d.sorten.map((s) => stoff(s.material)), ...Object.keys(fristen)])].sort();
    const text = (n) => (n ? (n === 1 ? 'nach 1 Monat' : `nach ${n} Monaten`) : 'aus');
    return { titel: 'Trocknen', inhalt: html`<p>Tipp nach dem Trocknen an der Rolle auf „Heute getrocknet“. Ist die Zeit um, steht dort und in der Liste ein Hinweis.</p>
      <div class="ortsliste">${stoffe.map((m) => { const jetzt = fristen[m] ?? 0; return html`<label><span class="wer"><b>${m}</b></span>
        <select aria-label="Hinweis bei ${m}" @change=${async (e) => { await this.tun('trocknen_frist', { material: m, monate: +e.target.value }, `${m}: Hinweis ${text(+e.target.value)}`); this.requestUpdate(); }}>
          ${[...new Set([0, 1, 2, 3, 4, 6, 9, 12, 24, jetzt])].sort((a, b) => a - b).map((n) => html`<option value=${n} .selected=${live(n === jetzt)}>${text(n)}</option>`)}</select></label>`; })}</div>
      <p class="leise">Rollen ohne Datum bekommen keinen Hinweis.</p>` };
  }

  orteOeffnen() { this.dialog = { art: 'orte' }; }
  dlgOrte() {
    const hier = (id) => { const n = this.d.rollen.filter((r) => (r.lager ?? null) === id && !r.slot && r.status !== 'leer').length; return n === 1 ? '1 Rolle' : `${n} Rollen`; };
    const neu = async (e) => {
      e.preventDefault();
      const feld = e.target.name_;
      if (await this.tun('ort_neu', { name: feld.value }, `${feld.value.trim()} ist angelegt`)) feld.value = '';
      feld.focus();
    };
    return { titel: 'Lagerorte', inhalt: html`<p>Den Ort wählst du bei jeder Rolle aus. Nimmst du sie aus dem Drucker, liegt sie wieder dort.</p>
      <div class="ortsliste"><div><span class="wer"><b>Regal</b><small>immer da, ${hier(null)}</small></span></div>
        ${repeat(this.d.orte, (o) => o.id, (o) => html`<div><input aria-label="Name" maxlength="40" .value=${live(o.name)} @change=${async (e) => { await this.tun('ort_umbenennen', { id: o.id, name: e.target.value }, 'Umbenannt'); this.requestUpdate(); }}>
          <small>${hier(o.id)}</small><button class="nurzeichen" aria-label="${o.name} entfernen" title="Entfernen" @click=${() => this.tun('ort_loeschen', { id: o.id }, `${o.name} ist entfernt, die Rollen liegen im Regal.`)}>${zeichen(Z.tonne)}</button></div>`)}</div>
      <form class="neuzeile" @submit=${neu}><input name="name_" id="ort-neu" maxlength="40" required placeholder="Neuer Ort, z. B. Trockenbox" aria-label="Neuer Lagerort"><button class="haupt">Hinzufügen</button></form>` };
  }

  dlgBackup() {
    const los = async (e) => {
      const datei = e.target.files[0];
      if (!datei) return;
      this.arbeitet = 'Wird eingespielt …';
      const i = await this.versuche(() => this.lager.einspielen(datei), (x) => `${x.sorten} Sorten, ${x.rollen} Rollen und ${x.fotos} Fotos übernommen`);
      this.arbeitet = '';
      if (i) { this.zu(); this.sorte = null; }
    };
    return { titel: 'Backup der App einspielen', inhalt: html`<p>Erstelle in der App unter „Mehr“ ein Backup und wähle hier die ZIP-Datei aus. Fotos, Kommentare und Slots kommen mit.</p>
      ${this.d.sorten.length ? html`<p>Das ersetzt alles, was jetzt auf dieser Seite steht, auch die letzten Drucke. Eine verbundene App bekommt danach denselben Bestand.</p>` : nothing}
      <div class="tasten"><label class="haupt knopf dateiwahl">${this.arbeitet || 'ZIP-Datei wählen'}<input id="backup" type="file" accept=".zip,application/zip,application/octet-stream" ?disabled=${!!this.arbeitet} @change=${los}></label>
        <button class="text" @click=${this.zu}>Abbrechen</button></div>` };
  }

  /** Code gleich holen: Der Tipp auf den Link muss die App ohne Umweg öffnen. */
  async verbinden(was) {
    const dialog = this.dialog = { art: 'verbinden', was, apps: [], code: '' };
    try { dialog.code = await this.lager.appVerbinden(was); } catch (e) { dialog.fehler = e?.message || 'Das hat nicht geklappt'; }
    while (this.dialog === dialog) {
      const apps = await this.verbunden(was).catch(() => dialog.apps);
      if (apps.length > dialog.apps.length && dialog.geladen) dialog.neu = apps.find((a) => !dialog.apps.some((b) => b.id === a.id));
      Object.assign(dialog, { apps, geladen: true });
      this.requestUpdate();
      await new Promise((weiter) => setTimeout(weiter, 2500));
    }
  }
  async verbunden(was) { return (await this.lager.apps()).filter((a) => a.art === was); }
  dlgVerbinden() {
    const dialog = this.dialog, { was, apps, code, neu, fehler, kopiert } = dialog;
    const kopieren = async () => { try { await navigator.clipboard.writeText(code); dialog.kopiert = 'ja'; } catch { dialog.kopiert = 'nein'; } this.requestUpdate(); };
    const trennen = async (a) => { await this.versuche(() => this.lager.appTrennen(a.id)); dialog.apps = await this.verbunden(was); dialog.neu = null; this.requestUpdate(); };
    const kopierknopf = (klasse) => html`<button class=${klasse} ?disabled=${!code} @click=${kopieren}>${kopiert === 'ja' ? 'Kopiert' : 'Code kopieren'}</button>`;
    const vonhand = kopiert === 'nein' ? html`<p><input class="code" readonly aria-label="Code" .value=${code} @focus=${(e) => e.target.select()}></p>` : nothing;
    return { titel: was === 'orca' ? 'OrcaSlicer verbinden' : 'App verbinden', inhalt: html`
      ${neu ? html`<p role="status"><b>${neu.name ?? 'Die App'} ist verbunden.</b></p>` : fehler ? html`<p class="rot" role="alert">${fehler}</p>` : was === 'orca' ? html`<p>Das Plugin „Filament-Regal“ in OrcaSlicer holt danach Farbe, Material und Rest der fünf Slots von hier. Das geht nur im Heimnetz.</p>
        <p>Füge den Code in OrcaSlicer unter „Plugins“ → „Filament-Regal“ → „Konfiguration“ ein und speichere.</p>
        <div class="tasten">${kopierknopf('haupt')}</div>${vonhand}
        <p class="leise">Der Code gilt eine Stunde. Er öffnet nur die Slots und kann nichts ändern.</p>` : html`<p>Die App „Filament-Regal“ und diese Seite haben danach denselben Bestand. Öffne diese Seite auf dem Handy mit der App und tipp hier:</p>
        <div class="tasten"><a class=${classMap({ haupt: true, knopf: true, aus: !code })} href=${code || nothing}>In der App öffnen</a>
          ${kopierknopf('')}</div>${vonhand}
        <p class="leise">Passiert beim Tippen nichts, kopiere den Code und füge ihn in der App unter „Mehr“ → „Home Assistant“ ein. Er gilt eine Stunde und nur für eine App. Gib ihn nicht weiter.</p>`}
      ${apps.length ? html`<h3>Verbunden</h3>${apps.map((a) => html`<div class="posten"><span class="wer"><b>${a.name ?? 'App'}</b><small>zuletzt ${tag(a.zuletzt)}, ${uhr(a.zuletzt)} Uhr</small></span>
        <button class="klein" @click=${() => trennen(a)}>Trennen</button></div>`)}` : nothing}` };
  }

  // ---------------------------------------------------------------- Aussehen

  static styles = css`
    :host { --grund: light-dark(#f3f2f0, #1b1b1c); --flaeche: light-dark(#fff, #242425); --hoch: light-dark(#ebe9e6, #303032); --tief: light-dark(#fff, #161617);
      --linie: light-dark(#d9d6d1, #3a3a3c); --schrift: light-dark(#1d1c1a, #efedea); --leise: light-dark(#605c56, #aaa69f);
      --akzent: light-dark(#a94c08, #f08a3c); --fuellung: #b4540d; --hauch: light-dark(#fbe6d6, #3b2818); --rot: light-dark(#b3261e, #ff8f80);
      display: flex; flex-direction: column; height: 100%; position: relative; container-type: inline-size; background: var(--grund); color: var(--schrift); font: 16px/1.45 'IBM Plex Sans', Roboto, system-ui, sans-serif; overflow: hidden; }
    *, *::before { box-sizing: border-box; min-width: 0; }
    h1, h2, h3, p, dl, dd { margin: 0; } h1 { font-size: 30px; line-height: 1.1; } h2 { font-size: 18px; } h3 { font-size: 16px; margin: 18px 0 8px; }
    small { font-size: 14px; color: var(--leise); } .leise { color: var(--leise); } .rot { color: var(--rot) !important; }
    svg { flex: none; vertical-align: -4px; }
    button, select, input, textarea, .knopf { font: inherit; color: inherit; border: 1px solid var(--linie); border-radius: 8px; background: var(--flaeche); min-height: 44px; padding: 0 14px; }
    button, .knopf, select { cursor: pointer; } button, .knopf { display: inline-flex; align-items: center; justify-content: center; gap: 8px; text-decoration: none; white-space: nowrap; }
    @media (hover: hover) { button:hover, .knopf:hover { border-color: var(--leise); } } button:disabled { opacity: .4; cursor: default; }
    :focus-visible { outline: 2px solid var(--akzent); outline-offset: 2px; }
    select, input, textarea { background: var(--tief); padding: 0 10px; } select { padding-right: 6px; }
    .haupt { background: var(--fuellung); border-color: var(--fuellung); color: #fff; font-weight: 600; } .haupt:hover { background: #994508; border-color: #994508; } .aus { opacity: .4; pointer-events: none; } .code { width: 100%; }
    .klein { font-size: 15px; padding: 0 12px; } .klein.an { color: var(--akzent); border-color: var(--akzent); background: var(--hauch); }
    .text { background: none; border-color: transparent; color: var(--akzent); padding: 0 6px; } .nurzeichen { width: 44px; padding: 0; background: none; border-color: transparent; color: var(--leise); }
    .tasten { display: flex; flex-wrap: wrap; gap: 8px; } .rechts { margin-left: auto; }

    header { display: flex; align-items: center; gap: 20px; padding: 10px 20px; background: var(--flaeche); border-bottom: 1px solid var(--linie); }
    .titel { display: flex; align-items: center; gap: 10px; font-size: 19px; white-space: nowrap; }
    .marke { display: flex; gap: 2px; padding: 4px; border-radius: 7px; background: light-dark(#2b2a28, #0e0e0f); } .marke u { width: 5px; height: 22px; border-radius: 2px; background: #6b6862; }
    nav { display: flex; gap: 4px; } nav button { border-color: transparent; background: none; color: var(--leise); } nav button.an { background: var(--hauch); color: var(--akzent); font-weight: 600; }
    nav i { font: 600 13px/20px inherit; font-style: normal; min-width: 20px; padding: 0 6px; border-radius: 10px; background: var(--fuellung); color: #fff; }
    .suche { position: relative; flex: 1 1 200px; max-width: 380px; margin-left: auto; } .suche svg { position: absolute; left: 12px; top: 12px; color: var(--leise); } .suche input { width: 100%; padding-left: 40px; }

    .feld { flex: none; display: block; width: 40px; height: 40px; border-radius: 8px; border: 1px solid light-dark(#0002, #fff3); object-fit: cover; } .feld.riesig { width: 96px; height: 96px; border-radius: 14px; }
    .leerfeld { display: grid; place-items: center; color: var(--leise); border-style: dashed; border-color: var(--leise); }
    .wer { flex: 1; display: grid; text-align: left; white-space: normal; } .wer b { overflow-wrap: anywhere; }
    .wieviel { display: grid; justify-items: end; font-variant-numeric: tabular-nums; white-space: nowrap; }
    .balken { display: block; height: 6px; border-radius: 3px; background: var(--hoch); overflow: hidden; } .balken u { display: block; height: 100%; border-radius: 3px; background: var(--akzent); } .balken.knapp u { background: var(--rot); }
    .ort.slot { color: var(--akzent); font-weight: 600; }

    .regal { flex: 1; min-height: 0; display: grid; grid-template-columns: minmax(340px, 34%) minmax(0, 1fr); }
    .liste { display: flex; flex-direction: column; min-height: 0; border-right: 1px solid var(--linie); }
    .leiste { display: flex; align-items: center; gap: 10px; padding: 10px 14px; border-bottom: 1px solid var(--linie); } .anzahl { flex: 1; color: var(--leise); font-size: 15px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; } .leiste select { font-size: 15px; }
    .filter { display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: 10px; padding: 12px 14px; border-bottom: 1px solid var(--linie); background: var(--flaeche); align-items: end; } .filter label { display: grid; gap: 4px; font-size: 14px; color: var(--leise); } .filter select { color: var(--schrift); }
    .zeilen { overflow-y: auto; flex: 1; }
    .zeile { display: grid; grid-template-columns: 40px minmax(0, 1fr) auto; gap: 6px 12px; width: 100%; padding: 12px 16px; border: 0; border-bottom: 1px solid var(--linie); border-radius: 0; background: none; align-items: center; }
    .zeile:hover { background: var(--flaeche); } .zeile.an { background: var(--hauch); } .zeile:focus-visible { outline-offset: -2px; }
    .zeile.auf { border-bottom-color: transparent; } .zeile small svg { margin-right: -5px; transition: transform .15s; } .zeile.auf small svg { transform: rotate(180deg); }
    .einzeln { display: grid; gap: 4px; padding: 0 16px 12px 68px; border-bottom: 1px solid var(--linie); } .zeile.an + .einzeln { background: var(--hauch); }
    .einzeln button { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 6px 12px; padding: 8px 12px 10px; text-align: left; white-space: normal; font-variant-numeric: tabular-nums; } .einzeln button > span:first-child { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0 10px; } .einzeln .balken { grid-column: 1 / -1; }
    .einzeln .drin { box-shadow: inset 4px 0 var(--akzent); } .einzeln .an { border-color: var(--akzent); }
    .alle { grid-column: 2 / -1; display: flex; gap: 4px; } .alle .balken { flex: 1; } .nichts { padding: 32px 20px; color: var(--leise); } .fuss { display: grid; justify-items: center; gap: 8px; padding: 20px 16px 28px; text-align: center; } .menue { margin: 0 -6px 0 -10px; }

    .detail { overflow-y: auto; padding: 28px 32px 90px; display: flex; flex-direction: column; gap: 24px; } .detail > * { width: 100%; max-width: 900px; } .nurschmal { display: none; }
    .kopf { display: flex; gap: 20px; align-items: center; flex-wrap: wrap; } .kopf .wer { flex: 1 1 180px; gap: 6px; } .kopf p { color: var(--leise); }
    .menge { font-size: 18px; color: var(--leise); } .menge b { font: 600 44px/1 'IBM Plex Mono', ui-monospace, monospace; letter-spacing: -.03em; color: var(--schrift); margin-right: 6px; }
    .rollen { display: grid; justify-items: start; } .rolle { width: 100%; display: grid; grid-template-columns: minmax(60px, 1fr) 104px 170px minmax(120px, 160px) 30px 44px; gap: 12px; align-items: center; padding: 10px 0; border-top: 1px solid var(--linie); } .rolle .balken { height: 10px; border-radius: 5px; }
    .rest { display: flex; align-items: center; gap: 6px; color: var(--leise); } .rest input { width: 84px; text-align: right; color: var(--schrift); font-variant-numeric: tabular-nums; } .rolle select { width: 100%; } .gemeint { background: var(--hauch); box-shadow: 0 0 0 10px var(--hauch); border-color: transparent; border-radius: 2px; } .gemeint + .rolle { border-color: transparent; }
    .unten, .griffe { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 8px; } .unten { grid-column: 1 / -1; } .tropfen { color: var(--akzent); } .tropfen svg { width: 16px; height: 16px; margin-right: 4px; vertical-align: -2px; } .faellig { color: var(--akzent); }
    .daten { margin-right: auto; justify-content: start; position: relative; flex-wrap: wrap; gap: 2px 18px; min-height: 44px; padding: 4px 30px 4px 0; border: 0; background: none; color: var(--leise); font-size: 14px; font-variant-numeric: tabular-nums; } .daten b { font-weight: 400; color: var(--schrift); } .daten svg { position: absolute; right: 4px; width: 16px; height: 16px; } .tag { font-size: 13px; color: var(--leise); }
    .spalten { display: grid; grid-template-columns: repeat(auto-fit, minmax(270px, 1fr)); gap: 24px 40px; } section > h2 { margin-bottom: 8px; }
    dl { display: grid; grid-template-columns: 130px 1fr; } dt, dd { padding: 7px 0; } dt { color: var(--leise); } .punkt { display: inline-block; width: 14px; height: 14px; border-radius: 4px; border: 1px solid light-dark(#0002, #fff3); margin-right: 8px; vertical-align: -2px; }
    .stellen { display: flex; align-items: center; gap: 6px; min-height: 60px; } .stellen span { flex: 1; display: grid; } .stellen .nurzeichen { border-color: var(--linie); font-size: 20px; color: var(--schrift); } .stellen b { width: 28px; text-align: center; }
    .schalter { appearance: none; width: 50px; min-height: 28px; height: 28px; border-radius: 14px; padding: 0; background: var(--hoch); position: relative; cursor: pointer; transition: background .15s; } .schalter::before { content: ''; position: absolute; top: 3px; left: 3px; width: 20px; height: 20px; border-radius: 50%; background: var(--leise); transition: transform .15s; } .schalter:checked { background: var(--fuellung); border-color: var(--fuellung); } .schalter:checked::before { transform: translateX(22px); background: #fff; }
    .neuzeile { display: flex; flex-wrap: wrap; gap: 8px; border-top: 1px solid var(--linie); padding-top: 14px; } .neuzeile input { flex: 1 1 200px; }
    textarea { display: block; width: 100%; min-height: 96px; padding: 10px 12px; resize: vertical; field-sizing: content; } textarea + button { margin-top: 10px; }

    .leer { margin: auto; text-align: center; padding: 40px 20px; max-width: 560px; } .gross { font: 600 clamp(40px, 7cqi, 72px)/1 'IBM Plex Mono', ui-monospace, monospace; letter-spacing: -.04em; margin-bottom: 8px; } .farben { display: flex; height: 120px; margin: 28px 0; border-radius: 12px; overflow: hidden; border: 1px solid var(--linie); } .farben u { box-shadow: inset 0 0 0 1px light-dark(#0001, #fff2); }

    .seite { flex: 1; overflow-y: auto; padding: 24px 24px 90px; } .seite > * { max-width: 1240px; margin-inline: auto; } .schmal > * { max-width: 860px; }
    .slots { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 14px; }
    .platz { display: grid; grid-template-columns: 1fr auto; gap: 10px 8px; align-content: start; padding: 0 0 14px; border-radius: 14px; overflow: hidden; align-items: start; } .platz .wer { padding-left: 14px; } .platz .wieviel { padding-right: 14px; } .platz .balken { grid-column: 1 / -1; margin: 0 14px; }
    .flaeche { grid-column: 1 / -1; height: clamp(110px, 17cqi, 210px); display: flex; padding: 10px; border-bottom: 1px solid light-dark(#0002, #fff2); } .flaeche i { font: 600 18px/34px 'IBM Plex Mono', monospace; font-style: normal; width: 34px; height: 34px; border-radius: 8px; text-align: center; background: #111c; color: #fff; }
    .frei .flaeche { background: repeating-linear-gradient(45deg, var(--hoch) 0 10px, transparent 10px 20px); } .ziel { outline: 3px solid var(--akzent); outline-offset: 2px; }
    .ablage { margin-top: 30px; border-radius: 14px; } .ablage > p { margin-bottom: 14px; } .kacheln { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 10px; } .kachel { padding: 10px 14px 10px 10px; gap: 12px; min-height: 62px; cursor: grab; }
    .nurfinger { display: none; } @media (pointer: coarse) { .nurfinger { display: inline; } .nurmaus { display: none; } }

    .oben { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 14px; } .seite section { margin-bottom: 30px; }
    .posten, .teil { display: flex; align-items: center; gap: 12px; padding: 12px 0; } .posten { border-bottom: 1px solid var(--linie); } .posten .wer.text { display: grid; justify-content: start; justify-items: start; align-content: center; gap: 0; color: inherit; } .grund { color: var(--leise); font-variant-numeric: tabular-nums; white-space: nowrap; }
    .druck { background: var(--flaeche); border: 1px solid var(--linie); border-radius: 12px; padding: 14px 18px 6px; margin-bottom: 14px; } .druck.frage { border-color: var(--akzent); } .wann { display: grid; grid-template-columns: 1fr auto; } .wann b { overflow-wrap: anywhere; } .wann span { grid-area: 1 / 2; font-variant-numeric: tabular-nums; } .teil { border-top: 1px solid var(--linie); } .wann + .teil { margin-top: 10px; }
    .farbe { flex: 1; justify-content: start; gap: 12px; padding: 0; border: 0; background: none; white-space: normal; } .druckliste { list-style: none; margin: 0 0 16px; padding: 0; max-height: min(460px, 50dvh); overflow-y: auto; } .druckliste li { display: flex; gap: 12px; padding: 11px 0; border-top: 1px solid var(--linie); }

    .umschalter { display: flex; border: 1px solid var(--linie); border-radius: 8px; background: var(--flaeche); overflow: hidden; } .umschalter button { border: 0; border-radius: 0; background: none; color: var(--leise); min-height: 42px; font-size: 15px; } .umschalter button.an { background: var(--hauch); color: var(--akzent); font-weight: 600; } .umschalter button:focus-visible { outline-offset: -2px; } .schalterzeile { margin-bottom: 24px; }
    .sieger { display: flex; align-items: center; gap: 20px; margin-bottom: 22px; } .sieger h2 { font-size: 24px; line-height: 1.2; overflow-wrap: anywhere; } .sieger .menge b { font-size: 32px; }
    .rang { list-style: none; margin: 0 auto 20px; padding: 0; } .rang li { border-top: 1px solid var(--linie); } .rang li > * { display: grid; grid-template-columns: 40px minmax(0, 1fr) auto; gap: 6px 12px; align-items: center; width: 100%; padding: 12px 0; border: 0; border-radius: 0; background: none; text-align: left; } .rang button:hover { background: var(--flaeche); }
    .streifen { grid-column: 2 / -1; height: 14px; } .streifen u { display: block; height: 100%; min-width: 4px; border-radius: 0 4px 4px 0; box-shadow: inset 0 0 0 1px light-dark(#0003, #fff4); }
    .lagerkopf { margin: 28px auto 0; } .lagerkopf button { flex: none; } @media (max-width: 460px) { .schalterzeile .umschalter { flex: 1 1 100%; } } .lagerkopf + .ablage { margin-top: 10px; } .ablage .leise { margin-bottom: 4px; }
    .ortsliste { margin-bottom: 14px; } .ortsliste > * { display: flex; align-items: center; gap: 10px; min-height: 60px; border-top: 1px solid var(--linie); } .ortsliste input { flex: 1; } .ortsliste small { white-space: nowrap; }

    dialog { width: min(560px, calc(100vw - 24px)); max-height: min(760px, calc(100dvh - 24px)); padding: 0; border: 1px solid var(--linie); border-radius: 16px; background: var(--flaeche); color: inherit; } dialog::backdrop { background: #000a; } .inhalt { padding: 18px 20px 20px; } dialog p { margin-bottom: 16px; } dialog .tasten + p { margin-top: 14px; } dialog .posten { border: 0; padding-top: 0; }
    .wahl-liste button { display: flex; width: 100%; gap: 12px; padding: 8px 0; border: 0; border-top: 1px solid var(--linie); border-radius: 0; background: none; } .wahl-liste button:hover { background: var(--hauch); }
    .maske { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; } .maske label:not(.knopf) { display: grid; gap: 4px; font-size: 15px; color: var(--leise); } .maske input { width: 100%; color: var(--schrift); font-size: 16px; } .maske input[type=color] { padding: 4px; } input[type=file] { position: absolute; width: 1px; height: 1px; min-height: 0; opacity: 0; } .breit, .bild { grid-column: 1 / -1; } .bild { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; } .bild .knopf, .dateiwahl { position: relative; } .knopf:focus-within { outline: 2px solid var(--akzent); outline-offset: 2px; }
    .hinweis { position: absolute; left: 50%; bottom: 22px; transform: translateX(-50%); display: flex; align-items: center; gap: 14px; padding: 6px 8px 6px 18px; border-radius: 12px; background: #333130; color: #fff; box-shadow: 0 8px 30px #0006; width: max-content; max-width: calc(100% - 24px); z-index: 5; } .hinweis button { background: none; border: 0; color: #ffb27a; font-weight: 600; }

    @container (max-width: 1100px) { .titel span:last-child { display: none; } header { gap: 12px; } .rolle { grid-template-columns: minmax(40px, 1fr) 104px minmax(120px, 170px) minmax(90px, 160px) 30px 44px; gap: 8px; } }
    @container (max-width: 899px) {
      header { flex-wrap: wrap; gap: 10px; padding: 10px 14px 0; } .suche { max-width: none; margin: 0; flex-basis: 120px; } .neu { width: 44px; padding: 0; } .neu span { display: none; }
      nav { order: 1; flex: 1 0 calc(100% + 12px); margin: 0 -6px; } nav button { flex: 1 1 auto; padding: 0 6px; border-radius: 0; border-bottom: 3px solid transparent; gap: 6px; } nav button.an { background: none; border-bottom-color: var(--akzent); }
      .regal { display: block; overflow-y: auto; } .liste { border: 0; } .regal.offen .liste, .regal:not(.offen) .detail { display: none; } .detail { padding: 14px 16px 90px; overflow: visible; } .nurschmal { display: inline-flex; width: auto; align-self: start; margin-left: -6px; }
      .zeilen { overflow: visible; padding-bottom: 80px; } .rolle { grid-template-columns: 170px minmax(0, 1fr) 44px; gap: 10px; } .rolle .balken { grid-column: 1 / 2; } .rolle .rest { grid-column: 2 / 4; justify-content: end; } .rolle select { width: 100%; max-width: none; } .tag { display: none; }
      .seite { padding: 18px 16px 90px; } .slots { grid-template-columns: 1fr; gap: 10px; } .platz { grid-template-columns: 76px 1fr auto; grid-template-rows: auto auto; gap: 4px 12px; padding: 0 14px 0 0; align-items: center; } .platz .flaeche { grid-column: 1; grid-row: 1 / 3; height: 84px; border: 0; padding: 8px; } .platz .wer, .platz .wieviel { padding: 0; align-self: end; } .platz .balken { grid-column: 2 / 4; margin: 0; align-self: start; margin-top: 6px; } .platz.frei .wer { grid-row: 1 / 3; align-self: center; }
      .feld.riesig { width: 72px; height: 72px; } .kopf { gap: 14px; } h1 { font-size: 26px; } .teil { flex-wrap: wrap; } .teil .tasten { width: 100%; } .teil .tasten button { flex: 1; }
    }
    @container (max-width: 459px) { nav button { font-size: 15px; padding: 0 3px; gap: 4px; } nav { gap: 0; } nav i { min-width: 18px; padding: 0 5px; font-size: 12px; } .umschalter { flex: 1 1 auto; } .umschalter button { flex: 1; padding: 0 8px; } }
    @container (max-width: 599px) { .posten:has(.grund) { display: grid; grid-template-columns: 40px minmax(0, 1fr) auto; gap: 0 12px; } .posten .grund { grid-area: 2 / 2; font-size: 14px; } .posten .grund ~ .knopf { grid-area: 1 / 3 / 3; } .posten:has(.grund) .feld { grid-row: 1 / 3; } .posten .wer.text { padding: 0; min-height: 0; } }
    @media (prefers-reduced-motion: reduce) { * { transition: none !important; } }`;
}
customElements.get('filament-seite') ?? customElements.define('filament-seite', FilamentSeite);
