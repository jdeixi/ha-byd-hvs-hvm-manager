/*
 * Reiter-Karte für Home Assistant: mehrere Karten in einer, oben Reiter zum Umschalten.
 * - Die gewählte Karte wird erst beim ersten Öffnen ihres Reiters erzeugt und danach behalten.
 * - Die Auswahl wird je Gerät gemerkt (localStorage), nicht über einen gemeinsamen Helfer.
 * - Direkt-Link: …/seite#heatmap öffnet den Reiter mit id „heatmap“.
 * Keine Abhängigkeiten, eine Datei.
 *
 * type: custom:reiter-card
 * key: pv-auswertung            # Name, unter dem die Auswahl gemerkt wird
 * back: { name: Energiefluss, path: /lovelace/pv-anlage }   # optional, nur ohne HA-Kopfzeile sichtbar (back_show: always/never)
 * tabs:
 *   - { name: Statistik, id: statistik, card: { type: custom:pv-statistik-card, … } }
 */
const RC_VERSION = "0.3.2";
// I18N-START (von tools/i18n_merge.py erzeugt – Texte nur in reiter.i18n.json ändern)
const RC_I18N = {
  "de":{"card.name":"Reiter","card.desc":"Mehrere Karten mit Reitern zum Umschalten"},
  "en":{"card.name":"Tabs","card.desc":"Several cards with tabs to switch between"},
  "it":{"card.name":"Linguette","card.desc":"Più schede con linguette per passare dall'una all'altra"},
  "fr":{"card.name":"Onglets","card.desc":"Plusieurs cartes avec des onglets pour passer de l'une à l'autre"},
  "es":{"card.name":"Pestañas","card.desc":"Varias tarjetas con pestañas para cambiar entre ellas"},
  "pt":{"card.name":"Separadores","card.desc":"Vários cartões com separadores para alternar"},
  "cs":{"card.name":"Záložky","card.desc":"Více karet se záložkami k přepínání"},
  "pl":{"card.name":"Zakładki","card.desc":"Kilka kart z zakładkami do przełączania"},
  "sl":{"card.name":"Zavihki","card.desc":"Več kartic z zavihki za preklapljanje"},
  "hr":{"card.name":"Jezičci","card.desc":"Više kartica s jezičcima za prebacivanje"},
  "sk":{"card.name":"Záložky","card.desc":"Viac kariet so záložkami na prepínanie"},
  "nl":{"card.name":"Tabbladen","card.desc":"Meerdere kaarten met tabbladen om te wisselen"}
};
// I18N-END
const rcT = (l, k) => ((RC_I18N[l] || {})[k] ?? (RC_I18N.de || {})[k] ?? k);

class ReiterCard extends HTMLElement {
  static getStubConfig() { return { tabs: [{ name: "Reiter 1", card: { type: "markdown", content: "Inhalt" } }] }; }

  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._cards = new Map(); // Index -> Karten-Element
    this._onHash = () => this._fromHash(true);
  }

  setConfig(config) {
    if (!config || !Array.isArray(config.tabs) || !config.tabs.length) throw new Error("tabs: mit mindestens einem Reiter angeben");
    this._config = { ...config, tabs: config.tabs.map((t, i) => ({ ...t, id: String(t.id || `reiter${i + 1}`) })) };
    this._cards.clear();
    this._sel = this._initial();
    this._build();
  }

  set hass(hass) {
    this._hass = hass;
    this._applyBack();
    const el = this._cards.get(this._sel);
    if (el) el.hass = hass; // nur die sichtbare Karte bekommt laufend neue Werte
    else this._show(this._sel);
  }

  getCardSize() { const el = this._cards.get(this._sel); return 1 + (el && el.getCardSize ? Number(el.getCardSize()) || 6 : 6); }
  getGridOptions() { return { columns: "full", rows: "auto" }; }

  // HA navigiert per pushState (kein hashchange): auch auf „location-changed“ hören und beim Wiedereinhängen prüfen
  connectedCallback() { window.addEventListener("hashchange", this._onHash); window.addEventListener("location-changed", this._onHash); this._fromHash(true); this._fadeWatch(); }
  disconnectedCallback() { window.removeEventListener("hashchange", this._onHash); window.removeEventListener("location-changed", this._onHash); if (this._ro) this._ro.disconnect(); }

  /* ---------- Auswahl ---------- */
  _storeKey() { return "reiter-card:" + (this._config.key || this._config.tabs.map((t) => t.id).join("|")); }
  _initial() {
    const tabs = this._config.tabs;
    const h = (location.hash || "").slice(1);
    const byHash = tabs.findIndex((t) => t.id === h);
    if (byHash >= 0) return byHash;
    try { const saved = localStorage.getItem(this._storeKey()); const i = tabs.findIndex((t) => t.id === saved); if (i >= 0) return i; } catch (e) { /* privates Fenster */ }
    const d = tabs.findIndex((t) => t.id === this._config.default);
    return d >= 0 ? d : 0;
  }
  _fromHash(render) {
    if (!this._config) return;
    const i = this._config.tabs.findIndex((t) => t.id === (location.hash || "").slice(1));
    if (i >= 0 && i !== this._sel) { this._sel = i; if (render) this._update(); }
  }
  _choose(i) {
    if (i === this._sel) return;
    this._sel = i;
    try { localStorage.setItem(this._storeKey(), this._config.tabs[i].id); } catch (e) { /* egal */ }
    // Direkt-Link im Adressfeld mitführen, ohne einen neuen Verlaufseintrag anzulegen
    try { history.replaceState(history.state, "", `${location.pathname}${location.search}#${this._config.tabs[i].id}`); } catch (e) { /* egal */ }
    this._update();
  }

  /* ---------- Aufbau ---------- */
  _build() {
    const c = this._config;
    this.shadowRoot.innerHTML = `<style>${RC_CSS}</style><div class="row"><button class="back" hidden></button><div class="bar" role="tablist"></div></div><div class="body"></div>`;
    const bar = this.shadowRoot.querySelector(".bar");
    if (c.back && c.back.path) {
      const b = this.shadowRoot.querySelector(".back");
      b.textContent = `‹ ${c.back.name || "Zurück"}`;
      b.addEventListener("click", () => {
        history.pushState(null, "", c.back.path);
        window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false }, bubbles: true, composed: true }));
      });
    }
    c.tabs.forEach((t, i) => {
      const b = document.createElement("button");
      b.setAttribute("role", "tab");
      b.dataset.i = i;
      // Symbol und Name kommen aus der Dashboard-Konfiguration: nie als HTML einsetzen (B-289)
      if (t.icon) { const ic = document.createElement("ha-icon"); ic.setAttribute("icon", t.icon); b.appendChild(ic); }
      const s = document.createElement("span"); s.textContent = t.name || t.id; b.appendChild(s);
      b.addEventListener("click", () => this._choose(i));
      bar.appendChild(b);
    });
    // Pfeiltasten wechseln den Reiter (Tastatur)
    bar.addEventListener("keydown", (e) => {
      if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
      const n = c.tabs.length, i = (this._sel + (e.key === "ArrowRight" ? 1 : n - 1)) % n;
      this._choose(i); bar.children[i].focus();
    });
    bar.addEventListener("scroll", () => this._fade(), { passive: true });
    this._fadeWatch();
    this._update();
  }

  /* Verlauf am Rand (ab 0.3.0, P16): Passen nicht alle Reiter in die Leiste, blendet sie dort aus, wo noch Reiter kommen */
  _fadeWatch() {
    const bar = this.shadowRoot && this.shadowRoot.querySelector(".bar"); if (!bar) return;
    this._ro = this._ro || new ResizeObserver(() => this._fade()); this._ro.disconnect(); this._ro.observe(bar);
    for (const b of bar.children) this._ro.observe(b);
  }
  _fade() {
    const b = this.shadowRoot && this.shadowRoot.querySelector(".bar"); if (!b) return;
    const m = b.scrollWidth - b.clientWidth, x = Math.abs(b.scrollLeft);
    b.classList.toggle("fl", m > 1 && x > 1); b.classList.toggle("fr", m > 1 && x < m - 1);
  }

  // Zurück-Knopf nur ohne HA-Kopfzeile (Karte beginnt ganz oben, z. B. Kiosk-Mode am Wanddisplay)
  _applyBack() {
    const c = this._config, b = this.shadowRoot && this.shadowRoot.querySelector(".back");
    if (!b || !c.back || !c.back.path) return;
    const r = this.getBoundingClientRect();
    const m = c.back_show || "auto";
    const show = m === "always" || (m === "auto" && r.height > 0 && r.top + (window.scrollY || 0) < 40);
    if (b.hidden === show) b.hidden = !show;
  }

  _update() {
    const r = this.shadowRoot;
    if (!r || !r.querySelector(".bar")) return;
    [...r.querySelector(".bar").children].forEach((b, i) => {
      b.setAttribute("aria-selected", String(i === this._sel));
      b.tabIndex = i === this._sel ? 0 : -1;
    });
    this._show(this._sel);
    this._fade();
  }

  async _show(i) {
    const body = this.shadowRoot && this.shadowRoot.querySelector(".body");
    if (!body) return;
    let el = this._cards.get(i);
    if (!el) {
      if (this._creating === i) return;
      this._creating = i;
      try { el = await this._create(this._config.tabs[i].card || {}); }
      finally { this._creating = null; }
      if (this._cards.has(i)) el = this._cards.get(i);
      else { this._cards.set(i, el); el.dataset.i = i; body.appendChild(el); }
    }
    for (const [k, e] of this._cards) e.hidden = k !== this._sel;
    if (this._hass && i === this._sel) el.hass = this._hass;
  }

  async _create(cfg) {
    // HA-eigene Fabrik (kann alle Kartentypen inkl. Fehlerkarte); Testseite ohne HA: direkt erzeugen
    if (window.loadCardHelpers) {
      try { const h = await window.loadCardHelpers(); return h.createCardElement(cfg); } catch (e) { console.warn("[reiter-card]", e); }
    }
    const tag = String(cfg.type || "").startsWith("custom:") ? cfg.type.slice(7) : `hui-${cfg.type}-card`;
    if (customElements.whenDefined) await Promise.race([customElements.whenDefined(tag), new Promise((r) => setTimeout(r, 3000))]);
    const el = document.createElement(tag);
    try { el.setConfig(cfg); } catch (e) { const d = document.createElement("div"); d.className = "err"; d.textContent = `Karte „${cfg.type}“: ${e.message}`; return d; }
    return el;
  }
}

const RC_CSS = `
:host { display: block; }
.row { display: flex; gap: 8px; align-items: stretch; margin: 0 0 10px; }
.row .bar { flex: 1; margin: 0; min-width: 0; }
.back { font: inherit; font-size: 14px; padding: 8px 14px; border-radius: 12px; border: 1px solid var(--primary-color, #03a9f4); background: color-mix(in srgb, var(--primary-color, #03a9f4) 10%, transparent); color: var(--primary-color, #03a9f4); cursor: pointer; white-space: nowrap; }
.back[hidden] { display: none; }
.bar { display: flex; gap: 2px; padding: 3px; margin: 0 0 10px; border-radius: 12px; background: rgba(127,127,127,.12); overflow-x: auto; scrollbar-width: none; }
.bar::-webkit-scrollbar { display: none; }
.bar.fl { -webkit-mask-image: linear-gradient(to right, rgba(0,0,0,.12), #000 36px); mask-image: linear-gradient(to right, rgba(0,0,0,.12), #000 36px); }
.bar.fr { -webkit-mask-image: linear-gradient(to left, rgba(0,0,0,.12), #000 36px); mask-image: linear-gradient(to left, rgba(0,0,0,.12), #000 36px); }
.bar.fl.fr { -webkit-mask-image: linear-gradient(to right, rgba(0,0,0,.12), #000 36px, #000 calc(100% - 36px), rgba(0,0,0,.12)); mask-image: linear-gradient(to right, rgba(0,0,0,.12), #000 36px, #000 calc(100% - 36px), rgba(0,0,0,.12)); }
.bar button { flex: 1 1 0; min-width: max-content; display: inline-flex; align-items: center; justify-content: center; gap: 6px; font: inherit; font-size: 14px; padding: 8px 12px; border: 0; border-radius: 9px; background: none; color: var(--secondary-text-color); cursor: pointer; white-space: nowrap; --mdc-icon-size: 18px; }
.bar button:hover { color: var(--primary-text-color); }
.bar button[aria-selected=true] { background: var(--card-background-color, #fff); color: var(--primary-text-color); font-weight: 500; box-shadow: 0 1px 3px rgba(0,0,0,.15); }
.bar button:focus-visible { outline: 2px solid var(--primary-color, #03a9f4); outline-offset: 1px; }
.body > [hidden] { display: none !important; }
.err { padding: 16px; color: var(--error-color, #c00); }
`;

// B-110: laufende Fassung melden (Fenster „Paket“ in Akku-Zellen). Die zuerst geladene Fassung definiert die Karte und
// trägt sich als v ein; jede weitere Kopie (zweite Ressource, alte Datei) kommt nur in die Liste alle.
try { const K = (globalThis.HA_BYD_KARTEN = globalThis.HA_BYD_KARTEN || {}), e = (K["reiter"] = K["reiter"] || { alle: [] }); e.alle.push(RC_VERSION); if (!customElements.get("reiter-card")) { e.v = RC_VERSION; } } catch (e) { /* ohne globalThis/customElements */ }
if (!customElements.get("reiter-card")) {
  customElements.define("reiter-card", ReiterCard);
  window.customCards = window.customCards || [];
  const pl = ((I) => { try { let l = ""; try { l = JSON.parse(localStorage.getItem("selectedLanguage") || '""') || ""; } catch (e) { l = ""; } l = String(l || navigator.language || "en").toLowerCase().split(/[-_]/)[0]; return I[l] ? l : "en"; } catch (e) { return "en"; } })(RC_I18N); // Kartenauswahl in der Sprache von HA (gespeichert, sonst Browser) – hass gibt es hier noch nicht
  window.customCards.push({ type: "reiter-card", name: rcT(pl, "card.name"), description: rcT(pl, "card.desc"), preview: false });
  console.info(`%c REITER-CARD %c ${RC_VERSION} `, "background:#5B5FD6;color:#fff;font-weight:600", "background:#333;color:#fff");
}
