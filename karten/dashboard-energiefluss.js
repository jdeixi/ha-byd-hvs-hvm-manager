/*
 * Reiter „Energiefluss“ im Dashboard „BYD Akku“ (nur 2.0).
 *
 * Das Dashboard selbst kommt unverändert aus dem Karten-Paket 1.x. Diese Datei setzt sich davor: Sie lässt das Dashboard
 * bauen und stellt dann den Reiter mit der Karte pv-energiefluss-card an den Anfang. Geöffnet wird weiter mit „Akku“.
 * Einstellungen des Dashboards (zusätzlich zu denen von 1.x, auch im Formular „Dashboard bearbeiten“):
 *   energiefluss: true (Vorgabe) | false = ohne den Reiter | "start" = mit diesem Reiter öffnen
 *   energiefluss_karte: { … }   Einstellungen der Karte (siehe pv-energiefluss-card.js)
 * Wer seine Reiter selbst festgelegt hat (card.tabs), bekommt nichts dazu.
 */
const FBM_D = {
  de: { tab: "Energiefluss", feld: "Reiter „Energiefluss“", an: "anzeigen", start: "anzeigen und damit öffnen", aus: "nicht anzeigen", karte: "Einstellungen der Karte „Energiefluss“", falsch: "energiefluss: true, false oder start" },
  en: { tab: "Energy flow", feld: "“Energy flow” tab", an: "show", start: "show and open with it", aus: "do not show", karte: "Settings of the “Energy flow” card", falsch: "energiefluss: true, false or start" },
};
const FBM_STRATEGIE = "ll-strategy-dashboard-byd-akku", FBM_KARTE = "custom:pv-energiefluss-card";
// die vier Reiter, die reiter-neo-card ohne eigene Angabe zeigt
const FBM_REITER = ["custom:pv-statistik-neo-card", "custom:mppt-heatmap-neo-card", "custom:sonnen-vorschau-neo-card", "custom:akku-neo-card"];
const fbmText = (hass, sprache) => FBM_D[/^de\b/i.test(sprache || (hass && ((hass.locale && hass.locale.language) || hass.language)) || navigator.language || "") ? "de" : "en"];
const fbmObj = (x) => !!x && typeof x === "object" && !Array.isArray(x);
// wie Home Assistant: alte Form { type, options: {…} } → { type, … }
const fbmNorm = (c) => { const o = c || {}; return Object.keys(o).length === 2 && fbmObj(o.options) && "type" in o ? { type: o.type, ...o.options } : o; };

function fbmMitReiter(out, config, hass) {
  const c = fbmNorm(config), v = out && out.views && out.views[0], k = v && v.cards && v.cards[0];
  if (c.energiefluss === false || !k || k.type !== "custom:reiter-neo-card" || (fbmObj(c.card) && Array.isArray(c.card.tabs) && c.card.tabs.length)) return out;
  const tabs = Array.isArray(k.tabs) && k.tabs.length ? k.tabs : FBM_REITER.map((type) => ({ card: { type } }));
  if (tabs.some((t) => t && t.card && t.card.type === FBM_KARTE)) return out;
  const spr = k.language, eigen = fbmObj(c.energiefluss_karte) ? c.energiefluss_karte : {};
  const neu = { id: "energiefluss", name: fbmText(hass, spr).tab, card: { ...(spr ? { language: spr } : {}), ...eigen, type: FBM_KARTE } };
  return { ...out, views: [{ ...v, cards: [{ ...k, ...(c.energiefluss === "start" ? { default: "energiefluss" } : {}), tabs: [neu, ...tabs] }, ...v.cards.slice(1)] }, ...out.views.slice(1)] };
}

/* Formular „Dashboard bearbeiten“: das von 1.x, darunter der Reiter „Energiefluss“ und das Formular seiner Karte */
class FbmDashboardEditor extends HTMLElement {
  innen(el) { this._o = el; this.append(el); }
  setConfig(c) {
    const n = fbmNorm(c), T = fbmText(this._h);
    if (n.energiefluss != null && ![true, false, "start"].includes(n.energiefluss)) throw new Error(T.falsch);
    if (n.energiefluss_karte != null && !fbmObj(n.energiefluss_karte)) throw new Error("energiefluss_karte");
    this._o.setConfig(c); // wirft bei Einstellungen, die das Formular nicht zeigen kann (dann Code-Editor)
    this._c = c; this._draw();
  }
  set hass(h) { this._h = h; this._o.hass = h; this._draw(); }
  set lovelace(l) { this._o.lovelace = l; }
  _draw() {
    if (!this._c || !this._h || !customElements.get("ha-form")) return;
    const T = fbmText(this._h), c = this._c, eigene = fbmObj(c.card) && Array.isArray(c.card.tabs) && c.card.tabs.length > 0;
    if (!this._f) {
      this._f = document.createElement("ha-form"); this._f.style.cssText = "display:block;margin-top:24px";
      this._f.computeLabel = () => fbmText(this._h).feld;
      this._f.addEventListener("value-changed", (e) => { e.stopPropagation(); const x = e.detail.value.energiefluss, n = { ...this._c }; if (x === "an") delete n.energiefluss; else n.energiefluss = x === "aus" ? false : "start"; this._melden(n); });
      this._d = document.createElement("details"); this._d.style.cssText = "margin-top:16px"; this._s = document.createElement("summary"); this._s.style.cssText = "cursor:pointer;padding:8px 0;font-weight:500";
      this._k = document.createElement("pv-energiefluss-card-editor");
      this._k.addEventListener("config-changed", (e) => { e.stopPropagation(); const { type, ...k } = e.detail.config, n = { ...this._c }; if (Object.keys(k).length) n.energiefluss_karte = k; else delete n.energiefluss_karte; this._melden(n); });
      this._d.append(this._s, this._k); this.append(this._f, this._d);
    }
    this._f.hidden = eigene; this._d.hidden = eigene || c.energiefluss === false; this._s.textContent = T.karte;
    this._f.hass = this._h;
    this._f.schema = [{ name: "energiefluss", required: true, selector: { select: { mode: "dropdown", options: ["an", "start", "aus"].map((value) => ({ value, label: T[value] })) } } }];
    this._f.data = { energiefluss: c.energiefluss === false ? "aus" : c.energiefluss === "start" ? "start" : "an" };
    this._k.setConfig({ type: FBM_KARTE, ...(c.energiefluss_karte || {}) }); this._k.hass = this._h;
  }
  _melden(n) { this._c = n; this._draw(); this._o.setConfig(n); this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: n }, bubbles: true, composed: true })); }
}

function fbmEinhaengen() {
  const S = customElements.get(FBM_STRATEGIE);
  if (!S || S.fbmEnergiefluss) return;
  S.fbmEnergiefluss = true;
  const bauen = S.generate, formular = S.getConfigElement;
  S.generate = async function (config, hass) {
    const out = await bauen.call(this, config, hass);
    try { return fbmMitReiter(out, config, hass); } catch (e) { console.warn("[energiefluss] Reiter", e); return out; }
  };
  if (formular) S.getConfigElement = async function () { const o = await formular.call(this), w = document.createElement("fbm-dashboard-editor"); w.innen(o); return w; };
}
if (!customElements.get("fbm-dashboard-editor")) customElements.define("fbm-dashboard-editor", FbmDashboardEditor);
if (customElements.get(FBM_STRATEGIE)) fbmEinhaengen(); else customElements.whenDefined(FBM_STRATEGIE).then(fbmEinhaengen);
if (globalThis.__EFN_TEST) Object.assign(globalThis.__EFN_TEST, { fbmMitReiter });
