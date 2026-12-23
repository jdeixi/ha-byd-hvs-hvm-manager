/*
 * Eigene Reiter von 2.0 im Dashboard „BYD Akku“: Energiefluss, Verbraucher, Grundlast, Einstrahlung.
 *
 * Das Dashboard selbst kommt unverändert aus dem Karten-Paket 1.x. Diese Datei setzt sich davor: Sie lässt das Dashboard
 * bauen, stellt „Energiefluss“ an den Anfang und die anderen ans Ende. Geöffnet wird weiter mit „Akku“.
 * Einstellungen des Dashboards (zusätzlich zu denen von 1.x, auch im Formular „Dashboard bearbeiten“):
 *   energiefluss: true (Vorgabe) | false = ohne den Reiter | "start" = mit diesem Reiter öffnen (im Formular auch oben bei
 *     „Beim Öffnen“). Ein gewählter Start-Reiter (auch card.default) gilt auf jedem Gerät einmal neu, danach wieder der
 *     zuletzt angetippte (nicht bei selbst festgelegten Reitern, card.tabs).
 *   verbraucher, grundlast, einstrahlung: ohne Angabe = nur, wenn die Karte etwas zu zeigen hat | true = immer | false = nie
 *   energiefluss_karte, verbraucher_karte, grundlast_karte, einstrahlung_karte: { … }   Einstellungen der Karte (siehe dort)
 * Wer seine Reiter selbst festgelegt hat (card.tabs), bekommt nichts dazu.
 */
const FBM_D = {
  de: { an: "anzeigen", start: "anzeigen und damit öffnen", aus: "nicht anzeigen", auto: "anzeigen, wenn es Daten dafür gibt", immer: "immer anzeigen", feld: "Reiter „{n}“", merken: "Danach merkt sich jedes Gerät den zuletzt angetippten Reiter.", karte: "Einstellungen der Karte „{n}“",
    energiefluss: "Energiefluss", verbraucher: "Verbraucher", grundlast: "Grundlast", einstrahlung: "Einstrahlung", falsch: "energiefluss: true, false oder start", falsch2: "{k}: true oder false",
    verbraucher_h: "Braucht einzelne Geräte im Energie-Dashboard", grundlast_h: "Braucht einen Zähler für Netz oder Haus im Energie-Dashboard oder den Sensor vom Hausverbrauch", einstrahlung_h: "Braucht einen Sensor der Einstrahlung in W/m², zum Beispiel von einer Wetterstation" },
  en: { an: "show", start: "show and open with it", aus: "do not show", auto: "show if there is data for it", immer: "always show", feld: "“{n}” tab", merken: "After that, each device remembers the tab last tapped.", karte: "Settings of the “{n}” card",
    energiefluss: "Energy flow", verbraucher: "Consumers", grundlast: "Base load", einstrahlung: "Irradiance", falsch: "energiefluss: true, false or start", falsch2: "{k}: true or false",
    verbraucher_h: "Needs individual devices in the energy dashboard", grundlast_h: "Needs a meter for grid or home in the energy dashboard or the sensor of the home consumption", einstrahlung_h: "Needs an irradiance sensor in W/m², for example from a weather station" },
};
const FBM_STRATEGIE = "ll-strategy-dashboard-byd-akku", FBM_KARTE = "custom:pv-energiefluss-card";
// Einstellung → Karte; die Reihenfolge ist die der Reiter hinter denen von 1.x
const FBM_DAZU = { verbraucher: "haus-verbraucher-card", grundlast: "haus-grundlast-card", einstrahlung: "pv-ertrag-card" };
const FBM_ALLE = { energiefluss: "pv-energiefluss-card", ...FBM_DAZU };
// die vier Reiter, die reiter-neo-card ohne eigene Angabe zeigt
const FBM_REITER = ["custom:pv-statistik-neo-card", "custom:mppt-heatmap-neo-card", "custom:sonnen-vorschau-neo-card", "custom:akku-neo-card"];
const fbmText = (hass, sprache) => FBM_D[/^de\b/i.test(sprache || (hass && ((hass.locale && hass.locale.language) || hass.language)) || navigator.language || "") ? "de" : "en"];
const fbmObj = (x) => !!x && typeof x === "object" && !Array.isArray(x);
// wie Home Assistant: alte Form { type, options: {…} } → { type, … }
const fbmNorm = (c) => { const o = c || {}; return Object.keys(o).length === 2 && fbmObj(o.options) && "type" in o ? { type: o.type, ...o.options } : o; };
const fbmEigene = (c) => fbmObj(c.card) && Array.isArray(c.card.tabs) && c.card.tabs.length > 0;
const fbmKarte = (c, k) => (fbmObj(c[`${k}_karte`]) ? c[`${k}_karte`] : {});

/* Welche der drei Karten hat etwas zu zeigen? Fragt die Energie-Einstellungen höchstens drei Sekunden lang; kommt keine Antwort,
 * gilt die letzte. Eine Karte sagt selbst, ob sie damit etwas anfangen kann (hatDaten). */
let fbmPrefs = null;
async function fbmDaten(config, hass) {
  const c = fbmNorm(config), da = [];
  if (fbmEigene(c)) return da;
  const offen = Object.keys(FBM_DAZU).filter((k) => c[k] !== false);
  if (offen.some((k) => c[k] !== true) && hass && hass.callWS) {
    let uhr;
    const neu = await Promise.race([hass.callWS({ type: "energy/get_prefs" }).catch(() => null), new Promise((r) => { uhr = setTimeout(() => r(null), 3000); })]);
    clearTimeout(uhr); if (neu) fbmPrefs = neu;
  }
  for (const k of offen) {
    const K = customElements.get(FBM_DAZU[k]);
    try { if (K && (c[k] === true || (await K.hatDaten(hass, fbmPrefs, { type: `custom:${FBM_DAZU[k]}`, ...fbmKarte(c, k) })))) da.push(k); } catch (e) { console.warn("[dashboard]", k, e); }
  }
  return da;
}

/* Die Reiter-Karte öffnet mit dem zuletzt angetippten Reiter (je Gerät gemerkt); erst ohne ihn zählt der Start-Reiter. Hat
 * jemand den Start-Reiter neu gewählt, soll er aber auch dort zählen, wo schon einmal ein Reiter angetippt wurde: Dann vergisst
 * jedes Gerät einmal den angetippten. Gemerkt wird je Dashboard (erster Teil der Adresse), sonst vergäße ein zweites Dashboard
 * mit anderer Wahl jedes Mal den Reiter des ersten.
 * → true: Hier wurde schon einmal gewählt, der eigene Merker gilt. Das bleibt so, wenn die Wahl gelöscht wird, sonst käme der
 * Reiter wieder, der vor der ersten Wahl angetippt war. */
const fbmOrt = () => (globalThis.location && String(location.pathname || "").split("/")[1]) || "";
function fbmNeuerStart(ort, key, start) {
  try {
    const merker = `byd-akku-start:${ort}`, war = localStorage.getItem(merker);
    if (war === null && !start) return false;
    if (war !== start) { localStorage.setItem(merker, start); localStorage.removeItem(`reiter-card:${key}`); }
    return true;
  } catch (e) { return !!start; /* privates Fenster */ }
}

function fbmMitReiter(out, config, hass, da = [], ort = "") {
  const c = fbmNorm(config), v = out && out.views && out.views[0], k = v && v.cards && v.cards[0];
  if (!k || k.type !== "custom:reiter-neo-card" || fbmEigene(c)) return out;
  const tabs = Array.isArray(k.tabs) && k.tabs.length ? k.tabs : FBM_REITER.map((type) => ({ card: { type } }));
  const spr = k.language, T = fbmText(hass, spr);
  const reiter = (id) => ({ id, name: T[id], card: { ...(spr ? { language: spr } : {}), ...fbmKarte(c, id), type: `custom:${FBM_ALLE[id]}` } });
  const neu = (id) => !tabs.some((t) => t && t.card && t.card.type === `custom:${FBM_ALLE[id]}`);
  const vorn = c.energiefluss !== false && neu("energiefluss") ? [reiter("energiefluss")] : [], hinten = Object.keys(FBM_DAZU).filter((id) => da.includes(id) && neu(id)).map(reiter);
  const start = vorn.length && c.energiefluss === "start" ? "energiefluss" : (c.card || {}).default;
  const key = k.key || `byd-akku:${ort}`, gewaehlt = fbmNeuerStart(ort, key, start ? String(start) : "");
  if (!vorn.length && !hinten.length && !start && !gewaehlt) return out;
  return { ...out, views: [{ ...v, cards: [{ ...k, ...(start ? { default: start } : {}), ...(gewaehlt ? { key } : {}), ...(vorn.length || hinten.length ? { tabs: [...vorn, ...tabs, ...hinten] } : {}) }, ...v.cards.slice(1)] }, ...out.views.slice(1)] };
}

/* Formular „Dashboard bearbeiten“: das von 1.x, darunter die Reiter von 2.0 und die Formulare ihrer Karten */
class FbmDashboardEditor extends HTMLElement {
  innen(el) {
    this._o = el; this.append(el);
    // „Energiefluss“ oben bei „Beim Öffnen“ (siehe _oben): in energiefluss: "start" übersetzen, bevor das Formular von 1.x es
    // sieht – card.default kennt dort nur die eigenen Reiter
    this.addEventListener("value-changed", (e) => {
      const f = this._o._f; if (!this._mitOben || !f || e.composedPath()[0] !== f) return;
      const { default: neu, ...v } = e.detail.value, war = this._c.energiefluss === "start", soll = neu === "energiefluss";
      if (soll !== war) { const { energiefluss, ...n } = this._c; this._c = soll ? { ...n, energiefluss: "start" } : n; this._o.setConfig(this._c); }
      e.detail.value = { ...v, default: soll ? (war ? (this._c.card || {}).default : undefined) : neu };
    }, true);
  }
  setConfig(c) {
    const n = fbmNorm(c), T = fbmText(this._h);
    if (n.energiefluss != null && ![true, false, "start"].includes(n.energiefluss)) throw new Error(T.falsch);
    for (const k of Object.keys(FBM_DAZU)) if (n[k] != null && ![true, false].includes(n[k])) throw new Error(T.falsch2.replace("{k}", k));
    for (const k of Object.keys(FBM_ALLE)) if (n[`${k}_karte`] != null && !fbmObj(n[`${k}_karte`])) throw new Error(`${k}_karte`);
    this._o.setConfig(c); // wirft bei Einstellungen, die das Formular nicht zeigen kann (dann Code-Editor)
    this._c = c; this._draw();
  }
  set hass(h) { this._h = h; this._o.hass = h; this._draw(); }
  set lovelace(l) { this._o.lovelace = l; }
  // „Beim Öffnen“ im Formular von 1.x: „Energiefluss“ dazu, solange es den Reiter gibt. Findet sich das Feld nicht (andere
  // Fassung), bleibt es bei der Auswahl weiter unten.
  _oben() {
    const f = this._o._f, c = this._c, T = fbmText(this._h), feld = f && Array.isArray(f.schema) ? f.schema.find((x) => x.name === "default") : null, w = feld && feld.selector && feld.selector.select;
    this._mitOben = !!(w && Array.isArray(w.options)) && c.energiefluss !== false && !fbmEigene(c) && !!customElements.get(FBM_ALLE.energiefluss);
    if (!w || !Array.isArray(w.options)) return;
    if (!f.fbmHilfe) { const alt = f.computeHelper; f.fbmHilfe = true; f.computeHelper = (x) => (x.name === "default" ? fbmText(this._h).merken : alt && alt(x)); }
    if (!this._mitOben) return;
    f.schema = f.schema.map((x) => (x === feld ? { ...x, selector: { select: { ...w, options: [{ value: "energiefluss", label: T.energiefluss }, ...w.options.filter((o) => o.value !== "energiefluss")] } } } : x));
    if (c.energiefluss === "start") f.data = { ...f.data, default: "energiefluss" };
  }
  _wahl(k) { const x = this._c[k]; return x === false ? "aus" : k === "energiefluss" ? (x === "start" ? "start" : "an") : x === true ? "immer" : "auto"; }
  _draw() {
    if (!this._c || !this._h || !customElements.get("ha-form")) return;
    this._oben();
    const T = fbmText(this._h), c = this._c, eigene = fbmEigene(c), alle = Object.keys(FBM_ALLE).filter((k) => customElements.get(FBM_ALLE[k]));
    if (!this._f) {
      this._f = document.createElement("ha-form"); this._f.style.cssText = "display:block;margin-top:24px";
      this._f.computeLabel = (x) => { const t = fbmText(this._h); return t.feld.replace("{n}", t[x.name]); };
      this._f.computeHelper = (x) => fbmText(this._h)[`${x.name}_h`];
      this._f.addEventListener("value-changed", (e) => {
        e.stopPropagation();
        const n = { ...this._c }, v = e.detail.value;
        for (const k of alle) { if (v[k] === this._wahl(k) || v[k] === undefined) continue; if (["an", "auto"].includes(v[k])) delete n[k]; else n[k] = { aus: false, immer: true, start: "start" }[v[k]]; }
        this._melden(n);
      });
      this.append(this._f); this._k = {};
      for (const k of alle) {
        const d = document.createElement("details"), s = document.createElement("summary"), ed = document.createElement(`${FBM_ALLE[k]}-editor`);
        d.style.cssText = "margin-top:16px"; s.style.cssText = "cursor:pointer;padding:8px 0;font-weight:500";
        ed.addEventListener("config-changed", (e) => { e.stopPropagation(); const { type, ...x } = e.detail.config, n = { ...this._c }; if (Object.keys(x).length) n[`${k}_karte`] = x; else delete n[`${k}_karte`]; this._melden(n); });
        d.append(s, ed); this.append(d); this._k[k] = { d, s, ed };
      }
    }
    this._f.hidden = eigene; this._f.hass = this._h;
    const sig = JSON.stringify([T.an, alle]);
    if (sig !== this._sig) {
      this._sig = sig;
      this._f.schema = alle.map((name) => ({ name, required: true, selector: { select: { mode: "dropdown", options: (name === "energiefluss" ? ["an", "start", "aus"] : ["auto", "immer", "aus"]).map((value) => ({ value, label: T[value] })) } } }));
    }
    this._f.data = Object.fromEntries(alle.map((k) => [k, this._wahl(k)]));
    for (const k of alle) {
      const { d, s, ed } = this._k[k];
      d.hidden = eigene || c[k] === false; s.textContent = T.karte.replace("{n}", T[k]);
      const kc = { type: `custom:${FBM_ALLE[k]}`, ...(c[`${k}_karte`] || {}) }, ks = JSON.stringify(kc);
      if (this._k[k].ks !== ks) { this._k[k].ks = ks; ed.setConfig(kc); } // hass kommt mit jedem Zustand, das Formular soll dabei stehen bleiben
      ed.hass = this._h;
    }
  }
  _melden(n) { this._c = n; this._o.setConfig(n); this._draw(); this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: n }, bubbles: true, composed: true })); }
}

function fbmEinhaengen() {
  const S = customElements.get(FBM_STRATEGIE);
  if (!S || S.fbmEnergiefluss) return;
  S.fbmEnergiefluss = true;
  const bauen = S.generate, formular = S.getConfigElement;
  S.generate = async function (config, hass) {
    const ort = fbmOrt(); // vor dem Warten: danach kann schon eine andere Seite offen sein
    const [out, da] = await Promise.all([bauen.call(this, config, hass), fbmDaten(config, hass).catch(() => [])]);
    try { return fbmMitReiter(out, config, hass, da, ort); } catch (e) { console.warn("[dashboard] Reiter", e); return out; }
  };
  if (formular) S.getConfigElement = async function () { const o = await formular.call(this), w = document.createElement("fbm-dashboard-editor"); w.innen(o); return w; };
}
/* Kommt die Kartendatei später als die Seite, baut Home Assistant eine wartende Karte „Reiter Neo“, kurz bevor Neo 3 seine Wahl
 * darin ergänzt. Neo 3 holt das erst mit dem nächsten hass nach, bis dahin fehlte es in der Auswahl. Darum bekommt jede Reiterkarte,
 * die dann schon in der Seite steht, ihr hass einmal neu. */
function fbmNachholen() {
  const K = customElements.get("reiter-card"), P = K && K.prototype;
  if (!P || typeof P.connectedCallback !== "function") return;
  const da = new Set(), an = P.connectedCallback, neu = function () { da.add(this); return an.call(this); };
  P.connectedCallback = neu;
  customElements.whenDefined("akku-neo3-card").then(() => setTimeout(() => {
    if (P.connectedCallback === neu) P.connectedCallback = an;
    for (const k of da) if (k.isConnected && k._hass) k.hass = k._hass;
    da.clear();
  }));
}
if (!customElements.get("fbm-dashboard-editor")) customElements.define("fbm-dashboard-editor", FbmDashboardEditor);
fbmNachholen();
if (customElements.get(FBM_STRATEGIE)) fbmEinhaengen(); else customElements.whenDefined(FBM_STRATEGIE).then(fbmEinhaengen);
if (globalThis.__EFN_TEST) Object.assign(globalThis.__EFN_TEST, { fbmMitReiter, fbmDaten, FBM_D });
