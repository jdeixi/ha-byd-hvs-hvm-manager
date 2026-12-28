// Karte „Grundlast“ ohne Browser: Datenquelle, Rechnen aus den Zählern, Nächte, Geräte, Preis, Texte, Formular.
//   node tests/haus_grundlast_test.mjs   (läuft auch über tests/test_hauskarten.py; mit -v auch die bestandenen)
// Nur erfundene Häuser. Die Erwartungen sind von Hand gerechnet, die Rechnung steht jeweils dabei.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const DATEI = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "karten", "haus-grundlast-card.js");
const X = (globalThis.__KARTEN_TEST = {});
globalThis.HTMLElement = class { attachShadow() { this.shadowRoot = null; } append(...x) { this.kinder = x; } dispatchEvent(e) { (this.gemeldet = this.gemeldet || []).push(e); } };
globalThis.window = globalThis;
globalThis.document = { createElement: () => ({ hoert: {}, addEventListener(n, f) { this.hoert[n] = f; } }) };
const reg = new Map();
globalThis.customElements = { get: (n) => reg.get(n), define: (n, c) => { if (reg.has(n)) throw new Error("doppelt: " + n); reg.set(n, c); }, whenDefined: () => new Promise(() => {}) };
const info = console.info; console.info = () => {};
await import(pathToFileURL(DATEI));
await import(pathToFileURL(DATEI) + "?2"); // zweimal geladen: kein Fehler
console.info = info;

let ok = 0, fail = 0;
const J = JSON.stringify;
const check = (n, c, i = "") => { c ? ok++ : fail++; if (!c || process.argv.includes("-v")) console.log(`${c ? "✓" : "✗"} ${n}${c ? "" : "  " + (typeof i === "string" ? i : J(i))}`); };
const gleich = (n, a, b) => check(n, J(a) === J(b), `${J(a)} statt ${J(b)}`);
const rund = (x, d = 3) => (x == null ? x : Array.isArray(x) ? x.map((y) => rund(y, d)) : +x.toFixed(d));
const { HGL_T, hglText, hglSprache, hglPrefs, hglQuelle, hglHausStunden, hglGeraete, hglPreis, hglPreisFaktor, hglHauszaehler, hglAkkuLuecken, hglDatum, hglFenster, HausGrundlastCard: Karte, HausGrundlastEditor: Formular } = X;

// ---- Bausteine ----
const STD = 36e5, TAG = 864e5, echteZeit = Date.now;
const uhr = (s) => { const t = Date.parse(s); Date.now = () => t; return t; };
const JETZT = uhr("2026-12-18T10:20:00+01:00");
const st = (id, state, unit, name, mehr) => ({ entity_id: id, state: String(state), attributes: { unit_of_measurement: unit, friendly_name: name || id, ...mehr } });
const HAUS = "sensor.test_haus_leistung", IN = "sensor.test_bezug", OUT = "sensor.test_einspeisung", RAUS = "sensor.test_akku_raus", REIN = "sensor.test_akku_rein", PV = "sensor.test_pv_sued_energie";
const PREFS_ALT = { energy_sources: [{ type: "grid", flow_from: [{ stat_energy_from: IN, entity_energy_price: null, number_energy_price: 0.3 }], flow_to: [{ stat_energy_to: OUT }] }, { type: "battery", stat_energy_from: RAUS, stat_energy_to: REIN }, { type: "solar", stat_energy_from: PV }, { type: "gas", stat_energy_from: "sensor.test_gas" }], device_consumption: [] };
const PREFS_NEU = { energy_sources: [{ type: "grid", stat_energy_from: IN, stat_energy_to: OUT, entity_energy_price: null, number_energy_price: 0.3 }, ...PREFS_ALT.energy_sources.slice(1)], device_consumption: [] };
// Stundenwerte von `tage` Tagen bis jetzt: f(Ortsstunde, Tag „JJJJ-MM-TT“, ms) → Wert oder null (keine Zeile)
const orts = (tz) => { const f = new Intl.DateTimeFormat("sv-SE", { timeZone: tz, dateStyle: "short", timeStyle: "short" }); return (ms) => { const [d, u] = f.format(new Date(ms)).split(" "); return [Number(u.slice(0, 2)), d]; }; };
const reihe = (tage, art, f, bis = Date.now(), tz = "Europe/Vienna") => { const o = orts(tz), L = []; for (let t = Math.floor(bis / STD) * STD - tage * TAG; t + STD <= bis; t += STD) { const v = f(...o(t), t); if (v != null) L.push({ start: t, end: t + STD, [art]: v }); } return L; };
// Karte mit erfundenem hass; stat: { id: Zeilen }, liefert wie HA nur den gefragten Zeitraum und nur bekannte Statistiken
// stat.fehler, prefs.fehler: Der Abruf scheitert, solange der Schalter gesetzt ist
const hassMit = ({ prefs = null, stat = {}, states = [], lang = "de", land = "AT", entities = {}, tz = "Europe/Vienna", locale = {}, config = {} } = {}) => {
  const rufe = [];
  return { rufe, states: Object.fromEntries(states.map((s) => [s.entity_id, s])), entities, language: lang, locale: { language: lang, time_format: "language", ...locale }, config: { time_zone: tz, country: land, currency: "EUR", ...config },
    callWS: async (q) => {
      rufe.push(q);
      if (q.type === "energy/get_prefs") { if (!prefs) throw { code: "not_found", message: "No prefs" }; if (prefs.fehler) throw { code: prefs.fehler, message: "weg" }; return JSON.parse(J(prefs)); }
      if (q.type !== "recorder/statistics_during_period") throw new Error("unerwartet: " + q.type);
      if (stat.fehler) throw new Error("weg");
      const a = Date.parse(q.start_time), b = Date.parse(q.end_time);
      return Object.fromEntries(q.statistic_ids.filter((id) => stat[id]).map((id) => [id, stat[id].filter((r) => r.start >= a && r.start < b)]));
    } };
};
const karte = async (cfg, h) => { const k = new Karte(); k.setConfig(cfg); k._hass = h; await k._load(); return k; };
const text = (html) => html.replace(/<title>.*?<\/title>/g, "").replace(/<[^>]*>/g, " ").replace(/&amp;/g, "&").replace(/[\u00a0\u202f]/g, " ").replace(/\s+/g, " ").trim();
const zeigt = (k) => text(k._html());
const nacht = (h) => h >= 1 && h < 5;
const pause = (ms = 0) => new Promise((r) => setTimeout(r, ms));
const statistik = (h) => h.rufe.filter((q) => q.type !== "energy/get_prefs").length;
const haus200 = st(HAUS, 180, "W", "Hausverbrauch");

// ---- 1) Energie-Einstellungen, alte und neue Form ----
{
  const a = hglPrefs(PREFS_ALT);
  gleich("alte Form", a, { netz: true, gridIn: [IN], gridOut: [OUT], battOut: [RAUS], battIn: [REIN], pv: [PV], home: null, devices: [], price: null, priceNum: 0.3 });
  gleich("neue Form gibt dasselbe", hglPrefs(PREFS_NEU), a);
  gleich("neue Form: Preis als Entität, Netz ohne Einspeisung", (({ gridOut, price, priceNum }) => [gridOut, price, priceNum])(hglPrefs({ energy_sources: [{ type: "grid", stat_energy_from: IN, stat_energy_to: null, entity_energy_price: "sensor.test_preis" }] })), [[], "sensor.test_preis", null]);
  // ab HA 2026.12: Akku je Richtung, Hauszähler
  const n = hglPrefs({ energy_sources: [{ type: "battery", stat_energy_to_home: "ins_haus", stat_energy_to_grid: "ins_netz", stat_energy_from_solar: "aus_sonne", stat_energy_from_grid: "aus_netz" }, { type: "battery", stat_energy_to_home: "zwei", stat_energy_from_solar: "drei" }, { type: "home", stat_energy_to: "haus", name: "Hauszähler" }] });
  gleich("Akku je Richtung und Hauszähler", [n.battOut, n.battIn, n.home, n.netz], [["ins_haus", "ins_netz", "zwei"], ["aus_netz", "aus_sonne", "drei"], { id: "haus", name: "Hauszähler" }, false]);
  gleich("nichts eingerichtet", [hglPrefs(null).gridIn, hglPrefs({}).devices, hglPrefs({ energy_sources: [null] }).pv], [[], [], []]);
}
// ---- 2) Woher der Hausverbrauch kommt ----
{
  const h = hassMit({ states: [haus200, st("sensor.test_haus_kw", 0.2, "kW"), st("sensor.test_haus_kwh", 5, "kWh")] }), P = hglPrefs(PREFS_NEU), leer = hglPrefs(null);
  const q = (cfg, p, roh = PREFS_NEU) => { const r = hglQuelle(h, cfg, roh, p); return [r.id, r.zaehler, r.fehlt]; };
  gleich("eigener Sensor hat Vorrang", q({ load: ` ${HAUS} ` }, P), [HAUS, false, null]);
  gleich("ohne Finder: Zähler; ohne Zähler: Hinweis", [q({}, P), q({ load: "" }, leer), q(null, leer)], [[null, true, null], [null, false, "src"], [null, false, "src"]]);
  let gefragt = null;
  globalThis.FBM_FINDEN = (a, b) => { gefragt = [a === h, b === PREFS_NEU]; return { home: { entity: HAUS }, battery: {} }; };
  gleich("Finder wird mit hass und den Energie-Einstellungen gefragt; Zähler bleiben als Ersatz", [q({}, P), gefragt], [[HAUS, true, null], [true, true]]);
  globalThis.FBM_FINDEN = () => ({ home: { entity: "sensor.test_haus_kw" }, battery: null }); gleich("Finder: kW geht auch", q({}, leer), ["sensor.test_haus_kw", false, null]);
  globalThis.FBM_FINDEN = () => ({ home: { entity: "sensor.test_haus_kwh" } }); gleich("Finder: Energie statt Leistung wird nicht genommen", q({}, P), [null, true, null]);
  globalThis.FBM_FINDEN = () => ({ home: null }); gleich("Finder findet nichts", q({}, P), [null, true, null]);
  globalThis.FBM_FINDEN = () => { throw new Error("kaputt"); }; gleich("Finder wirft: Zähler", q({}, P), [null, true, null]);
  const ohne = { energy_sources: [PREFS_NEU.energy_sources[0]] };
  globalThis.FBM_FINDEN = () => ({ home: null, battery: { soc_entity: "sensor.x" } }); gleich("Akku da, aber nicht im Energie-Dashboard: nicht falsch rechnen", [q({}, hglPrefs(ohne)), q({}, P)], [[null, false, "batt"], [null, true, null]]);
  const HZ = { type: "home", stat_energy_to: "sensor.test_hauszaehler" }, insel = { energy_sources: PREFS_NEU.energy_sources.slice(1) }, nurAus = { energy_sources: [{ type: "grid", stat_energy_from: null, stat_energy_to: OUT }, ...insel.energy_sources] };
  gleich("Hauszähler reicht, auch wenn der Akku im Energie-Dashboard fehlt", [{ energy_sources: [HZ] }, { energy_sources: [ohne.energy_sources[0], HZ] }].map((p) => { const x = hglQuelle(h, {}, p, hglPrefs(p)); return [x.haus, x.zaehler, x.fehlt]; }), [["sensor.test_hauszaehler", false, null], ["sensor.test_hauszaehler", false, null]]);
  gleich("Haus ohne Netzanschluss: Akku und Sonne reichen; ein Netz ohne Zähler für den Bezug nicht", [q({}, hglPrefs(insel)), q({}, hglPrefs(nurAus)), q({}, hglPrefs({ energy_sources: insel.energy_sources.slice(0, 1) }))], [[null, true, null], [null, false, "src"], [null, false, "src"]]);
  globalThis.FBM_FINDEN = () => ({ home: null, battery: {}, grid: { entity: "sensor.x" } }); gleich("… und auch nicht, wenn die Energiefluss-Karte ein Netz gefunden hat", q({}, hglPrefs(insel)), [null, false, "src"]);
  globalThis.FBM_FINDEN = () => ({ home: null, battery: { soc_entity: "sensor.x" }, grid: null });
  // hatDaten
  const hat = (hh, p, c) => Karte.hatDaten(hh, p, c);
  gleich("hatDaten: Zähler ja, nichts nein, Akku fehlt nein, eigener Sensor ja", [await hat(h, PREFS_ALT, {}), await hat(h, null, {}), await hat(h, ohne, {}), await hat(h, null, { load: HAUS })], [true, false, false, true]);
  const jeRichtung = { energy_sources: [PREFS_NEU.energy_sources[0], { type: "battery", stat_energy_to_home: RAUS, stat_energy_from_solar: REIN }] };
  gleich("hatDaten: Akku je Richtung, Hauszähler, ohne Netzanschluss", [await hat(h, jeRichtung, {}), await hat(h, { energy_sources: [HZ] }, {}), await hat(h, insel, {}), await hat(h, nurAus, {})], [true, true, true, false]);
  delete globalThis.FBM_FINDEN;
  gleich("hatDaten: neue Form, wirft nie", [await hat(h, PREFS_NEU, null), await hat(null, null, null), await hat(undefined, { energy_sources: 5 }, undefined), await hat({}, { energy_sources: [] }, {})], [true, false, false, false]);
  gleich("hatDaten lädt nichts", h.rufe, []);
}
// ---- 3) Hausverbrauch aus den Zählern ----
{
  const P = hglPrefs(PREFS_NEU), z = (o) => Object.fromEntries(Object.entries(o).map(([id, L]) => [id, L.map((v, i) => (v == null ? null : { start: i * STD, change: v })).filter(Boolean)]));
  const w = (o, p = P) => hglHausStunden(z(o), p).map((r) => [r.start / STD, Math.round(r.mean)]);
  // 0,5 Bezug − 0,1 Einspeisung + 0,3 entladen − 0,2 geladen + 0,4 Sonne = 0,9 kWh in einer Stunde = 900 W
  gleich("alle Zähler", w({ [IN]: [0.5], [OUT]: [0.1], [RAUS]: [0.3], [REIN]: [0.2], [PV]: [0.4] }), [[0, 900]]);
  gleich("nie unter null", w({ [IN]: [0], [OUT]: [0.4], [PV]: [0.3] }), [[0, 0]]);
  gleich("Sonne ohne Zeilen in der Nacht zählt als 0, auch wenn morgens viel nachkommt", w({ [IN]: [0.2, 0.2, 0.2, 0.1], [PV]: [0, null, null, 0.3] }), [[0, 200], [1, 200], [2, 200], [3, 400]]);
  gleich("ohne Netzbezug keine Stunde", w({ [IN]: [0.2, null, 0.02], [RAUS]: [0.1, 0.1, 0.1] }), [[0, 300], [2, 120]]);
  gleich("Netz bringt nach einer Lücke die ganze Menge: diese Stunde zählt nicht", w({ [IN]: [0.2, null, null, 0.9, 0.3] }), [[0, 200], [4, 300]]);
  gleich("Akku schweigt, dann kommt eine Menge nach: Lücke zählt nicht", w({ [IN]: [0, 0, 0, 0, 0.1], [RAUS]: [0.2, null, null, 0.8, 0.2] }), [[0, 200], [4, 300]]);
  gleich("Akku schweigt, es kommt nichts nach: dort floss nichts", w({ [IN]: [0.2, 0.2, 0.2, 0.2], [RAUS]: [0, null, null, 0.01] }), [[0, 200], [1, 200], [2, 200], [3, 210]]);
  gleich("Akku gerade erst verstummt: Rest zählt noch nicht", w({ [IN]: [0, 0, 0.1], [RAUS]: [0.3, null, null] }), [[0, 300]]);
  gleich("Akku seit mehr als zwei Tagen stumm (abgebaut): zählt nicht mehr mit", w({ [IN]: Array(60).fill(0.1), [RAUS]: [0.3] }).slice(0, 3), [[0, 400], [1, 100], [2, 100]]);
  gleich("Zähler springt zurück oder holt alles nach: diese Stunde zählt nicht", w({ [IN]: [0.2, -4321, 0.2, 4321, 0.2] }), [[0, 200], [2, 200], [4, 200]]);
  gleich("winziges Minus (Rundung) stört nicht", w({ [IN]: [0.2], [PV]: [-0.001] }), [[0, 199]]);
  const T2 = hglPrefs({ energy_sources: [{ type: "grid", flow_from: [{ stat_energy_from: "a" }, { stat_energy_from: "b" }], flow_to: [] }] });
  gleich("zwei Tarifzähler zusammen", w({ a: [0.2, 0], b: [0, 0.3] }, T2), [[0, 200], [1, 300]]);
  gleich("kein Netzbezug eingetragen", w({ [RAUS]: [0.3] }), []);
  // ohne Netzanschluss gibt der Akku den Takt: 0,3; 0,2 + 0,4 Sonne; Lücke mit Nachgeholtem fehlt; 0,1
  const I = hglPrefs({ energy_sources: PREFS_NEU.energy_sources.slice(1) });
  gleich("ohne Netzanschluss: Akku und Sonne", w({ [RAUS]: [0.3, 0.2, null, 0.9, 0.1], [PV]: [0, 0.4, 0, 0, 0] }, I), [[0, 300], [1, 600], [4, 100]]);
  gleich("Hauszähler: direkt, ohne Nachgeholtes und Rücksprünge, nie unter null", hglHauszaehler(z({ x: [0.3, 0.2, null, 0.9, 0.1, -500, 0.4, -0.001] }).x).map((r) => [r.start / STD, Math.round(r.mean)]), [[0, 300], [1, 200], [4, 100], [6, 400], [7, 0]]);
  gleich("Hauszähler ohne Statistik", hglHauszaehler(undefined), []);
  const lu = (o, p = P) => hglAkkuLuecken(z(o), p).map((x) => [x.id, x.ab && x.ab / STD]), voll = Array(100).fill(0.1), bis = (n) => voll.map((v, i) => (i < n ? v : null)), ab = (n) => voll.map((v, i) => (i >= n ? v : null));
  gleich("Akku-Zähler: still seit 47 Stunden nicht, seit 48 schon; ganz ohne Werte; erst später dazugekommen", [lu({ [IN]: voll, [RAUS]: bis(53) }), lu({ [IN]: voll, [RAUS]: bis(52) }), lu({ [IN]: voll }), lu({ [IN]: voll, [RAUS]: ab(47) }), lu({ [IN]: voll, [RAUS]: ab(48) }), lu({ [IN]: voll, [RAUS]: voll }), lu({})], [[], [[RAUS, null]], [[RAUS, null]], [], [[RAUS, 48]], [], []]);
}
// ---- 4) Nächte: mit Sensor, von Hand gerechnet ----
{
  uhr("2026-12-18T10:20:00+01:00");
  // 01–05 Uhr: 180, 200, 220, 200 W → Ø 200 W, 0,8 kWh; tagsüber 900 W. Netz 0,05 und Akku 0,15 kWh je Stunde → 75 % Akku
  const L = [180, 200, 220, 200], stat = { [HAUS]: reihe(40, "mean", (h) => (nacht(h) ? L[h - 1] : 900)), [IN]: reihe(40, "change", () => 0.05), [RAUS]: reihe(40, "change", () => 0.15), [OUT]: reihe(40, "change", () => 0), [REIN]: reihe(40, "change", () => 0) };
  const k = await karte({ load: HAUS }, hassMit({ prefs: PREFS_ALT, stat, states: [haus200] })), M = k._model(), n = M.last;
  gleich("30 Nächte, letzte ist heute früh", [M.nights.length, M.nights[0].day, n.day], [30, "2026-11-19", "2026-12-18"]);
  gleich("Ø 200 W, 0,8 kWh, 0,6 aus dem Akku, 0,2 aus dem Netz", rund([n.w, n.kwh, n.battKwh, n.gridKwh, M.avg, M.battKwh, M.gridKwh]), [200, 0.8, 0.6, 0.2, 200, 0.6, 0.2]);
  // 200 W × 24 h = 4,8 kWh; 200 × 8,76 = 1752 kWh; × 0,30 € = 525,60 € → 526 €
  const t = zeigt(k); check("Text wie erwartet", ["200 W letzte Nacht · Fr 18.12. · 01–05 Uhr jetzt 180 W", "Ø 30 Nächte 200 W Trend gleichbleibend am Tag (× 24 h) 4,8 kWh im Jahr 1.752 kWh ≈ 526 €", "19.11. 4.12. 18.12.", "aus dem Akku 0,6 kWh aus dem Netz 0,2 kWh je Nacht (Ø) Ø", "Grundlast = Ø Hausverbrauch 01–05 Uhr, Quelle Hausverbrauch"].every((x) => t.includes(x)), t);
  k._range = 90; await k._load(); gleich("90 Nächte: so viele, wie es gibt", [k._data.days, k._model().nights.length], [90, 40]);
  // Tastatur: eine Nacht je Tab (die gewählte, sonst die letzte), dazu „jetzt“
  const tab = () => [...k._html().matchAll(/data-night="([^"]+)"[^>]*role="button" tabindex="0" aria-pressed="(\w+)"/g)].map((m) => [m[1], m[2]]);
  gleich("Tastatur: nur die letzte Nacht ist mit Tab erreichbar, „jetzt“ auch", [tab(), /class="now" role="button" tabindex="0" data-eid="sensor\.test_haus_leistung"/.test(k._html())], [[["2026-12-18", "false"]], true]);
  k._sel = "2026-12-10"; gleich("… und die gewählte", tab(), [["2026-12-10", "true"]]);
  { // Tasten: Pfeil geht zur Nachbarnacht, Enter und Leertaste wirken wie ein Klick
    const O = [], nacht = (d) => ({ hasAttribute: () => true, getAttribute: () => d, focus: () => O.push("weiter " + d) }), el = (was) => ({ closest: (x) => (x === was || x === "[tabindex]" ? { nextElementSibling: nacht("2026-12-11"), previousElementSibling: null } : null) });
    const druck = (key, was, mehr) => k._taste({ key, target: el(was), preventDefault: () => O.push("gehalten"), stopPropagation() {}, ...mehr }), klick = k._click, malen = k._draw;
    k._click = () => O.push("Klick"); k._draw = () => O.push("gezeichnet"); druck("ArrowRight", "[data-night]"); druck("ArrowLeft", "[data-night]"); druck("Enter", "x"); druck(" ", "x"); druck("Enter", "x", { repeat: true }); druck("ArrowLeft", "x"); druck("a", "x"); k._click = klick;
    gleich("Pfeile, Enter, Leertaste", O, ["gehalten", "gezeichnet", "weiter 2026-12-11", "gehalten", "gehalten", "Klick", "gehalten", "Klick"]);
    // Der Halt bleibt dort, wo man mit den Pfeilen war – auch wenn neu gezeichnet wird; sonst führte Tab noch einmal in das Diagramm
    const wo = () => tab().map((x) => x[0]), auf = (was, e) => ({ detail: 0, target: { closest: (x) => (x === was ? e : null) } }), a = wo(); k._sel = null; const b = wo();
    k._card = { querySelector: () => null }; k._click(auf("[data-night]", nacht("2026-12-09"))); const c = [wo(), k._sel]; k._click(auf("[data-sel]", { dataset: { sel: "" } })); const d = [wo(), k._sel];
    k._tab = "2020-01-01"; gleich("Halt nach Pfeil, nach „zurück“, nach Klick, nach Klick und „zurück“; eine Nacht, die es nicht mehr gibt", [a, b, c, d, wo()], [["2026-12-11"], ["2026-12-11"], [["2026-12-09"], "2026-12-09"], [["2026-12-09"], null], ["2026-12-18"]]);
    k._draw = malen; k._card = undefined; k._tab = null; k._sel = "2026-12-10";
  }
  check("ausgewählte Nacht mit Zurück", zeigt(k).includes("200 W Do 10.12. · 01–05 Uhr zurück jetzt"), zeigt(k));
  // Netz lädt den Akku: 2 kWh Bezug, 1,5 kWh geladen → aus dem Netz fürs Haus 0,5, aus dem Akku 0 → 0 % Akku
  const s2 = { ...stat, [IN]: reihe(3, "change", () => 2), [RAUS]: reihe(3, "change", () => 0), [REIN]: reihe(3, "change", () => 1.5) };
  gleich("nachts aus dem Netz geladen: alles vom Netz", rund((await karte({ load: HAUS }, hassMit({ prefs: PREFS_ALT, stat: s2, states: [haus200] })))._model().last.share), 0);
  gleich("split: false", [(await karte({ load: HAUS, split: false }, hassMit({ prefs: PREFS_ALT, stat, states: [haus200] })))._model().last.share], [null]);
}
{ // Sonderlast, Lücke, Trend
  const nr = (d) => (Date.parse(d) - Date.parse("2026-12-18")) / TAG;
  const stat = { [HAUS]: reihe(35, "mean", (h, d) => (!nacht(h) ? 500 : d === "2026-12-10" && h === 3 ? 900 : d === "2026-12-12" && h === 2 ? null : 300 + 2 * nr(d))) };
  const k = await karte({ load: HAUS }, hassMit({ stat, states: [haus200] })), M = k._model();
  gleich("Nacht mit einer Lücke fehlt, Sonderlast zählt nicht mit", [M.nights.length, M.valid.length, M.nights.find((n) => n.spike).day, M.nights.some((n) => n.day === "2026-12-12")], [29, 28, "2026-12-10", false]);
  gleich("Trend: 2 W je Nacht mehr = 60 W in 30 Nächten", rund(M.trend), 60);
  // Ø aus 300, 298 … 242 (30 Werte, Mittel 271) ohne 10.12. (284) und 12.12. (288): (8130 − 572) / 28 = 269,93
  gleich("Ø ohne diese beiden", rund(M.avg, 2), 269.93);
  check("Text: Trend und Legende", /Trend \+60 W je Monat/.test(zeigt(k)) && zeigt(k).includes("Sonderlast (nicht im Ø)"), zeigt(k));
  gleich("spike_w höher: zählt mit", (await karte({ load: HAUS, spike_w: 700 }, hassMit({ stat, states: [haus200] })))._model().valid.length, 29);
  const M2 = (await karte({ load: HAUS, from_hour: 23, to_hour: 4, days: "90" }, hassMit({ stat, states: [haus200] })))._model();
  // 23–04 Uhr: zwei Stunden 500 W (23, 0) und drei nachts 300 W → (1000 + 900) / 5 = 380 W
  gleich("über Mitternacht gehört zur Nacht des Morgens", [M2.hrs, M2.last.day, M2.last.w], [5, "2026-12-18", 380]);
  const F = async (c) => { const f = (await karte({ load: HAUS, ...c }, hassMit({ stat, states: [haus200] })))._fenster(); return [f.from, f.to, f.hrs]; };
  // 1,5 → 2 Uhr; −30 = −6 = 18 Uhr; 25 = 1 Uhr; 23,6 → 24 = 0 Uhr
  gleich("krumme, negative und zu große Stunden", [await F({ from_hour: 1.5 }), await F({ from_hour: -30 }), await F({ from_hour: 25 }), await F({ from_hour: "23.6" })], [[2, 5, 3], [18, 5, 11], [1, 5, 4], [0, 5, 5]]);
  check("krumme Stunde: Die Nächte erscheinen", zeigt(await karte({ load: HAUS, from_hour: 1.5 }, hassMit({ stat, states: [haus200] }))).includes("02–05 Uhr"));
  gleich("from_hour: 0 gilt", (await karte({ load: HAUS, from_hour: 0 }, hassMit({ stat, states: [haus200] })))._model().hrs, 5);
}
{ // Sensor, der den Verbrauch mit Minus meldet: Das Vorzeichen der ganzen Reihe dreht sich, auch bei „jetzt“
  const minus = st(HAUS, -180, "W", "Last"), k = await karte({ load: HAUS, price: 0.25 }, hassMit({ stat: { [HAUS]: reihe(40, "mean", () => -200) }, states: [minus] })), t = zeigt(k), hoehen = (x) => [...x._html().matchAll(/<rect class="[bgo]"[^>]*height="([^"]*)"/g)].map((m) => Number(m[1]));
  // 200 W × 8,76 = 1752 kWh × 0,25 = 438 €
  check("Verbrauch mit Minus gemeldet", t.includes("200 W letzte Nacht") && t.includes("jetzt 180 W") && t.includes("im Jahr 1.752 kWh ≈ 438 €") && !/[-−]\d/.test(t.replace("01–05", "")), t);
  check("… mit Balken", hoehen(k).length === 30 && hoehen(k).every((x) => x > 0), hoehen(k));
  k._hass = { ...k._hass, states: { [HAUS]: st(HAUS, 0, "W", "Last") } }; check("… und 0 bleibt 0 ohne Minus", zeigt(k).includes("jetzt 0,0 W"), zeigt(k));
  const e = await karte({ load: HAUS }, hassMit({ stat: { [HAUS]: reihe(40, "mean", (h, d) => (d === "2026-12-10" ? -50 : 200)) }, states: [haus200] }));
  gleich("eine einzelne Nacht unter 0: Wert bleibt, der Balken ist leer", [e._model().nights.find((n) => n.day === "2026-12-10").w, Math.min(...hoehen(e)), hoehen(e).filter((x) => !(x >= 0)).length], [-50, 0, 0]);
}
{ // Zeitumstellung: Im März hat die Nacht 01–05 nur drei Stunden (zählt nicht), im Oktober fünf
  uhr("2026-03-31T10:00:00+02:00");
  const s = { [HAUS]: reihe(6, "mean", (h) => 100 + h) }, M = (await karte({ load: HAUS }, hassMit({ stat: s, states: [haus200] })))._model();
  gleich("März: Nacht der Umstellung fehlt, die anderen stimmen", [M.nights.map((n) => n.day), M.last.w], [["2026-03-26", "2026-03-27", "2026-03-28", "2026-03-30", "2026-03-31"], 102.5]);
  uhr("2026-10-27T10:00:00+01:00");
  const s2 = { [HAUS]: reihe(4, "mean", (h) => 100 + h) }, U = (await karte({ load: HAUS }, hassMit({ stat: s2, states: [haus200] })))._model().nights.find((n) => n.day === "2026-10-25");
  gleich("Oktober: 1, 2, 2, 3, 4 Uhr → Ø 102,4 W", [U.vals.length, rund(U.w)], [5, 102.4]);
  uhr("2026-12-18T10:20:00+01:00");
  const ny = (await karte({ load: HAUS }, hassMit({ stat: { [HAUS]: reihe(3, "mean", (h) => (nacht(h) ? 100 : 900), JETZT, "America/New_York") }, states: [haus200], tz: "America/New_York" })))._model();
  gleich("die Nacht gilt in der Zeit des Hauses, nicht des Geräts", [ny.nights.length, ny.avg, ny.last.day], [2, 100, "2026-12-17"]);
  const ind = (await karte({ load: HAUS }, hassMit({ stat: { [HAUS]: reihe(3, "mean", (h) => (nacht(h) ? 100 : 900), JETZT, "Asia/Kolkata") }, states: [haus200], tz: "Asia/Kolkata" })))._model();
  gleich("halbe Stunde Zeitverschiebung: trotzdem vier Stunden", [ind.last.vals.length, ind.avg], [4, 100]);
}
// ---- 5) Ohne Einstellungen ----
{
  uhr("2026-12-18T10:20:00+01:00");
  gleich("Vorschlag für die Kartenauswahl ist leer", Karte.getStubConfig(), {});
  const z = { [IN]: reihe(40, "change", (h) => (nacht(h) ? 0.05 : 0.4)), [RAUS]: reihe(40, "change", () => 0.15), [OUT]: reihe(40, "change", () => 0), [REIN]: reihe(40, "change", () => 0), [PV]: reihe(40, "change", (h) => (h > 8 && h < 16 ? 1 : null)) };
  for (const [name, prefs] of [["alte", PREFS_ALT], ["neue", PREFS_NEU]]) {
    const k = await karte({}, hassMit({ prefs, stat: z })), t = zeigt(k); // 0,05 + 0,15 kWh = 200 W
    check(`aus den Zählern (${name} Form), mit Hinweis und ohne „jetzt“`, t.includes("200 W letzte Nacht · Fr 18.12.") && t.includes("01–05 Uhr, aus den Zählern im Energie-Dashboard") && !t.includes("jetzt") && t.includes("aus dem Akku 0,6 kWh"), t);
  }
  const k0 = await karte({ split: false }, hassMit({ prefs: PREFS_NEU, stat: z })); check("aus den Zählern auch ohne Aufteilung", zeigt(k0).includes("200 W letzte Nacht") && !zeigt(k0).includes("aus dem Akku"), zeigt(k0));
  const k9 = await karte({}, hassMit({ prefs: { energy_sources: [PREFS_NEU.energy_sources[0]] }, stat: z })), t9 = zeigt(k9); check("ohne Akku keine Aufteilung", t9.includes("50 W letzte Nacht") && !/Akku|aus dem Netz/.test(t9), t9);
  // Akku je Richtung (HA 2026.12): 0,05 Netz + 0,15 Akku = 200 W, wie beim gesamten Zähler
  const jeR = await karte({}, hassMit({ prefs: { energy_sources: [PREFS_NEU.energy_sources[0], { type: "battery", stat_energy_to_home: RAUS, stat_energy_from_solar: REIN }, PREFS_NEU.energy_sources[2]] }, stat: z })); check("Akku je Richtung", zeigt(jeR).includes("200 W letzte Nacht") && zeigt(jeR).includes("aus dem Akku 0,6 kWh"), zeigt(jeR));
  // Hauszähler: 0,24 kWh = 240 W, obwohl aus Netz und Akku 200 W herauskämen
  const HZ = "sensor.test_hauszaehler", mitHz = { energy_sources: [...PREFS_NEU.energy_sources, { type: "home", stat_energy_to: HZ, name: "Zähler im Keller" }], device_consumption: [{ stat_consumption: HZ }] };
  const hz = await karte({}, hassMit({ prefs: mitHz, stat: { ...z, [HZ]: reihe(40, "change", () => 0.24) } })), thz = zeigt(hz); check("Hauszähler geht vor der Rechnung, nennt seinen Namen, ohne „jetzt“, ist selbst kein Gerät", thz.includes("240 W letzte Nacht") && thz.includes("Quelle Zähler im Keller") && !thz.includes("jetzt") && thz.includes("aus dem Akku") && !/Ø 14 Nächte/.test(thz), thz);
  check("Hauszähler ohne Statistik: aus den anderen Zählern", zeigt(await karte({}, hassMit({ prefs: mitHz, stat: z }))).includes("200 W letzte Nacht"));
  // ohne Netzanschluss: nachts 0,3 kWh je Stunde aus dem Akku
  const ins = zeigt(await karte({}, hassMit({ prefs: { energy_sources: PREFS_NEU.energy_sources.slice(1), device_consumption: [] }, stat: { [RAUS]: reihe(40, "change", () => 0.3), [REIN]: reihe(40, "change", () => 0), [PV]: reihe(40, "change", (h) => (h > 8 && h < 16 ? 1 : 0)) } }))); check("Haus ohne Netzanschluss", ins.includes("300 W letzte Nacht") && ins.includes("im Energie-Dashboard, ohne Netzzähler"), ins);
  // Akku-Zähler still: Netz 10 W, Akku 300 W bis vor fünf Tagen
  const still = (f) => hassMit({ prefs: PREFS_NEU, states: [st(RAUS, 5, "kWh", "Akku <raus>")], stat: { [IN]: reihe(40, "change", () => 0.01), [RAUS]: reihe(40, "change", () => 0.3).filter((r) => f(r.start)), [REIN]: reihe(40, "change", () => 0) } });
  const s1 = await karte({}, still((t) => t < JETZT - 5 * TAG)), s2 = await karte({}, still((t) => t < JETZT - 1.5 * TAG)), s3 = await karte({}, still((t) => t > JETZT - 12 * TAG));
  check("Akku-Zähler seit fünf Tagen still: Hinweis mit Namen, als Text", zeigt(s1).includes("Der Akku-Zähler Akku &lt;raus&gt; hat seit mehr als zwei Tagen keine Werte."), zeigt(s1));
  gleich("Akku-Zähler erst seit 1,5 Tagen still: kein Hinweis, diese Nächte fehlen", [/Akku-Zähler/.test(zeigt(s2)), s2._model().last.day, Math.round(s2._model().avg)], [false, "2026-12-16", 310]);
  check("Akku-Zähler erst seit zwölf Tagen da: Hinweis mit Datum", zeigt(s3).includes("hat erst seit 6.12. Werte."), zeigt(s3));
  check("mit eigenem Sensor kein Hinweis", !/Akku-Zähler/.test(zeigt(await karte({ load: HAUS }, (() => { const x = still((t) => t < JETZT - 5 * TAG); const c = x.callWS; x.callWS = async (q) => ({ ...(await c(q)), ...(q.statistic_ids ? { [HAUS]: reihe(30, "mean", () => 200) } : {}) }); return x; })()))));
  // Finder: mit Statistik der Sensor, ohne Statistik die Zähler
  globalThis.FBM_FINDEN = () => ({ home: { entity: "sensor.test_haus_kw" }, battery: {} });
  const kw = st("sensor.test_haus_kw", 0.25, "kW", "Haus in kW");
  const k1 = await karte({}, hassMit({ prefs: PREFS_NEU, stat: { ...z, "sensor.test_haus_kw": reihe(40, "mean", () => 210) }, states: [kw] })), t1 = zeigt(k1);
  check("gefundener Sensor in kW: „jetzt“ in W", t1.includes("210 W letzte Nacht") && t1.includes("jetzt 250 W") && t1.includes("Quelle Haus in kW"), t1);
  check("gefundener Sensor ohne Statistik: Zähler", zeigt(await karte({}, hassMit({ prefs: PREFS_NEU, stat: z, states: [kw] }))).includes("aus den Zählern im Energie-Dashboard"));
  delete globalThis.FBM_FINDEN;
  // Finder kommt erst nach dem ersten Laden
  const h = hassMit({ prefs: PREFS_NEU, stat: { ...z, "sensor.test_haus_kw": reihe(40, "mean", () => 210) }, states: [kw] }), k2 = await karte({}, h), vor = k2._model().zaehler;
  globalThis.FBM_FINDEN = () => ({ home: { entity: "sensor.test_haus_kw" }, battery: {} }); k2.hass = h; await new Promise((r) => setTimeout(r, 5));
  gleich("Karte „PV-Energiefluss“ später geladen: noch einmal gefragt, dann Ruhe", [vor, k2._model().zaehler, k2._ohneFinder], [true, false, false]);
  // gefundener Sensor ohne state_class: Es kommt nie eine Statistik, also auch kein Versprechen
  check("gefundener Sensor ohne Statistik und ohne Zähler: Weg zu Zählern und Sensor", /Für Haus in kW gibt es keine Statistik\. Trage unter/.test(zeigt(await karte({}, hassMit({ states: [kw] })))) && zeigt(await karte({}, hassMit({ states: [st("sensor.test_haus_kw", 0.25, "kW", "Haus in kW", { state_class: "measurement" })] }))).includes("beginnt nach der ersten ganzen Nacht"));
  delete globalThis.FBM_FINDEN;
  // leere Zustände
  const leer = async (o, cfg = {}) => zeigt(await karte(cfg, hassMit(o)));
  check("gar nichts eingerichtet: Hinweis mit Weg", /Der Hausverbrauch ist noch nicht bekannt\. Trage unter Einstellungen → Dashboards → Energie → ⋮ → Bearbeiten/.test(await leer({})), await leer({}));
  check("noch keine ganze Nacht", (await leer({ prefs: PREFS_NEU, stat: { [IN]: reihe(1 / 6, "change", () => 0.1) } })).includes("Die Anzeige beginnt nach der ersten ganzen Nacht (01–05 Uhr), der Trend ab 10 Nächten."));
  check("eigener Sensor ohne Statistik", (await leer({ states: [haus200] }, { load: HAUS })).includes("Für Hausverbrauch gibt es keine Statistik."));
  check("wenige Nächte: Trend mit Hinweis", (await leer({ states: [haus200], stat: { [HAUS]: reihe(4, "mean", () => 100) } }, { load: HAUS })).includes("Ø 4 Nächte 100 W Trend – ab 10 Nächten"));
  check("eine Nacht", (await leer({ states: [haus200], stat: { [HAUS]: reihe(0.5, "mean", () => 100) } }, { load: HAUS })).includes("Ø 1 Nacht 100 W"));
  check("Statistik kaputt", (await leer({ states: [haus200], stat: { fehler: 1 } }, { load: HAUS })).includes("Statistik nicht abrufbar: weg"));
  check("letzte ganze Nacht ist älter: nicht „letzte Nacht“", (await leer({ states: [haus200], stat: { [HAUS]: reihe(9, "mean", () => 100).filter((r) => r.start < JETZT - 4 * TAG) } }, { load: HAUS })).includes("zuletzt · Mo 14.12."));
  check("ohne Geräte: Weg zu „Einzelne Geräte“", (await leer({ prefs: PREFS_NEU, stat: z })).includes("Energie → ⋮ → Bearbeiten → Einzelne Geräte") && !(await leer({ prefs: PREFS_NEU, stat: z }, { show_consumers: false })).includes("Was läuft nachts"));
  // vor hass, und Einstellungen ändern sich beim Laden
  const k3 = new Karte(); k3.setConfig(null); k3.setConfig({ type: "x" }); k3.setConfig({ load: "" }); check("setConfig ohne hass", true);
  const h3 = hassMit({ states: [haus200], stat: { [HAUS]: reihe(20, "mean", () => 100), "sensor.test_b": reihe(20, "mean", () => 300) } }); k3.setConfig({ load: HAUS }); k3._hass = h3; const p = k3._load(); k3.setConfig({ load: "sensor.test_b" }); await p; await new Promise((r) => setTimeout(r, 5));
  gleich("beim Laden geändert: Werte passen zu den neuen Einstellungen", k3._model().avg, 300);
}
{ // Laden: Vorrat, Pausen nach Fehlern
  const T0 = uhr("2026-12-18T10:20:00+01:00"), stat = { [HAUS]: reihe(95, "mean", () => 200), "sensor.test_b": reihe(95, "mean", () => 300), [IN]: reihe(95, "change", () => 0.05), [RAUS]: reihe(95, "change", () => 0.15), "sensor.test_g": reihe(95, "mean", () => 50) }, spaeter = (s) => { const t = T0 + s * 1000; Date.now = () => t; };
  const states = [haus200, st("sensor.test_b", 1, "W", "Zwei"), st("sensor.test_g", 1, "W", "Gerät")], neu = (h, cfg) => { const k = new Karte(); k.setConfig(cfg); k.hass = h; return k; };
  // Home Assistant baut die Vorschau im Formular bei jedem Buchstaben neu: neue Karte, gleiches hass
  const h = hassMit({ prefs: PREFS_NEU, stat, states }), cfg = { load: HAUS, consumers: ["sensor.test_g"] }; neu(h, cfg); await pause(5);
  const a = [h.rufe.length, statistik(h)], leer = []; for (const title of ["G", "Gr", "Gru"]) { const k = neu(h, { ...cfg, title, spike_w: 200, consumers: [{ entity: "sensor.test_g", name: title }] }); leer.push(k._data ? k._model().avg : null, zeigt(k).includes(`${title} 50 W`)); }
  gleich("neue Karte mit denselben Daten: sofort da, ohne neuen Abruf, mit neuem Namen", [a, h.rufe.length, leer], [[3, 2], 3, [200, true, 200, true, 200, true]]);
  const k1 = neu(h, cfg); k1.setConfig({ ...cfg, title: "Neu" }); gleich("Titel ändern: kein Abruf, die Werte bleiben stehen", [h.rufe.length, zeigt(k1).includes("Neu") && zeigt(k1).includes("200 W letzte Nacht")], [3, true]);
  k1._range = 90; k1.setConfig({ ...cfg, title: "Neu 2" }); gleich("… der gewählte Zeitraum bleibt auch", k1._range, 90); k1.setConfig({ ...cfg, days: 30 }); gleich("… bis days sich ändert", k1._range, 30); await pause(5);
  k1.setConfig({ ...cfg, load: "sensor.test_b" }); const waehrend = zeigt(k1).includes("200 W letzte Nacht"); await pause(5); gleich("anderer Sensor: alte Werte, bis die neuen da sind", [waehrend, k1._model().avg], [true, 300]);
  stat.fehler = 1; k1.setConfig({ ...cfg, load: IN }); await pause(5); check("anderer Sensor, Abruf scheitert: Fehler statt der alten Werte", zeigt(k1).includes("Statistik nicht abrufbar: weg"), zeigt(k1)); delete stat.fehler;
  // Energie-Dashboard geändert: Der Vorrat zeigt erst das Alte, nebenbei wird gefragt
  const P2 = { ...PREFS_NEU, device_consumption: [] }, h2 = hassMit({ prefs: P2, stat, states }); neu(h2, { load: HAUS }); await pause(5); P2.device_consumption = [{ stat_consumption: "sensor.test_g", name: "Neu im Dashboard" }];
  spaeter(10); const k2 = neu(h2, { load: HAUS }), gleichDa = !!k2._data; await pause(5); check("Energie-Dashboard geändert: neue Karte zeigt es trotz Vorrat", gleichDa && zeigt(k2).includes("Neu im Dashboard 50 W"), zeigt(k2));
  const vor = statistik(h2); spaeter(31 * 60); k2.hass = h2; await pause(5); gleich("nach einer halben Stunde frisch von Home Assistant", statistik(h2) - vor, 2);
  // „90 Nächte“ scheitert: danach zwei Minuten Ruhe
  spaeter(0); const h3 = hassMit({ prefs: PREFS_NEU, stat, states }), k3 = await karte({ load: HAUS }, h3); stat.fehler = 1; k3._range = 90; await k3._load(); const n3 = statistik(h3);
  for (let i = 1; i < 120; i++) { spaeter(i); k3.hass = h3; await pause(); } const ruhig = statistik(h3) - n3; delete stat.fehler; spaeter(125); k3.hass = h3; await pause(5);
  gleich("90 Nächte gescheitert: zwei Minuten kein neuer Versuch, dann schon", [ruhig, k3._data.days, k3._model().nights.length], [0, 90, 90]); clearTimeout(k3._pend);
  // energy/get_prefs scheitert vorübergehend
  spaeter(0); const P4 = { ...PREFS_NEU, device_consumption: [{ stat_consumption: "sensor.test_g", name: "Kühlgerät" }], fehler: "timeout" }, h4 = hassMit({ prefs: P4, stat, states }), k4 = await karte({ load: HAUS }, h4), k5 = await karte({}, h4), t4 = zeigt(k4), t5 = zeigt(k5); delete P4.fehler;
  check("Energie-Einstellungen vorübergehend weg: kein falscher Hinweis", t4.includes("200 W letzte Nacht") && t4.includes("Die Energie-Einstellungen sind gerade nicht abrufbar.") && !/deine Geräte einträgst/.test(t4) && /nicht abrufbar\. In zwei Minuten/.test(t5) && !/noch nicht bekannt/.test(t5), t4 + " / " + t5);
  spaeter(60); k4.hass = h4; await pause(5); const frueh = !!k4._roh; spaeter(125); k4.hass = h4; k5.hass = h4; await pause(5); k5.hass = h4; await pause(5);
  gleich("… nach zwei Minuten ist alles da", [frueh, zeigt(k4).includes("Kühlgerät 50 W") && zeigt(k4).includes("aus dem Akku"), zeigt(k5).includes("Kühlgerät 50 W")], [false, true, true]);
  const start = async (state) => /deine Geräte einträgst/.test(zeigt(await karte({ load: HAUS }, hassMit({ prefs: { fehler: "unknown_command" }, stat, states, config: { state } }))));
  gleich("HA ohne Energie-Dashboard: nur während des Starts vorübergehend", [await start("STARTING"), await start("RUNNING")], [false, true]);
  for (const k of [k1, k2, k3, k4, k5]) clearTimeout(k._pend);
  uhr("2026-12-18T10:20:00+01:00");
  // Karte umhängen: die anstehende Anzeige kommt sofort
  let n = 0; const k6 = await karte({ load: HAUS }, hassMit({ stat, states })); k6._draw = () => n++; k6.disconnectedCallback(); k6.connectedCallback(); gleich("umgehängt: zeichnet neu", n, 1);
}
// ---- 6) Geräte ----
{
  const P = (L) => hglPrefs({ device_consumption: L }), W = (id, n) => st(id, 5, "W", n), E = (id, n) => st(id, 5, "kWh", n);
  const h = hassMit({ states: [W("sensor.test_licht_a", "Licht A"), W("sensor.test_licht_b", "Licht B"), E("sensor.test_licht_energie", "Licht"), W("sensor.test_schrank", "Schrank"), E("sensor.test_schrank_kwh", "Schrank E"), E("sensor.test_mess_1", "Kreis 1"), E("sensor.test_mess_2", "Kreis 2"), haus200],
    entities: Object.fromEntries([["sensor.test_schrank", "d1"], ["sensor.test_schrank_kwh", "d1"], ["sensor.test_mess_1", "d2"], ["sensor.test_mess_2", "d2"]].map(([id, d]) => [id, { entity_id: id, device_id: d }])) });
  const g = (c, L = []) => hglGeraete(h, c, P(L), HAUS).map((x) => [x.name, x.ids.length, x.eltern[x.eltern.length - 1] || null]);
  gleich("Muster mit * nur Leistungen, Liste, Text, Hausverbrauch nicht", g({ consumers: ["sensor.test_licht_*", { entity: ["sensor.test_schrank", "sensor.test_x"], name: "Beides" }, HAUS, "", null] }), [["Licht A", 2, null], ["Beides", 2, null]]);
  gleich("part_of per Name, Entität und Entität desselben Geräts", g({ consumers: ["sensor.test_schrank", { entity: "sensor.test_licht_a", part_of: " schrank " }, { entity: "sensor.test_licht_b", part_of: "sensor.test_schrank" }, { entity: "sensor.test_x", part_of: "sensor.test_schrank_kwh" }, { entity: "sensor.test_y", part_of: "gibtsnicht" }] }).map((x) => x[2]), [null, "sensor.test_schrank", "sensor.test_schrank", "sensor.test_schrank", null]);
  const L = [{ stat_consumption: "sensor.test_schrank_kwh", name: "Schrank (Zähler)" }, { stat_consumption: "sensor.test_mess_1" }, { stat_consumption: "sensor.test_mess_2", name: "Kreis zwei" }];
  gleich("Energie-Dashboard: dasselbe Gerät nicht doppelt, zwei Kanäle eines Messgeräts schon", g({ consumers: ["sensor.test_schrank"] }, L), [["Schrank", 1, null], ["Kreis 1", 1, null], ["Kreis zwei", 1, null]]);
  gleich("auto_consumers: false", g({ auto_consumers: false }, L), []);
  gleich("im Energie-Dashboard verschachtelt, auch zwei Stufen: alles unter dem obersten", g({}, [{ stat_consumption: "a" }, { stat_consumption: "b", included_in_stat: "a" }, { stat_consumption: "c", included_in_stat: "b" }, { stat_consumption: "d", included_in_stat: "weg" }, { stat_consumption: "e", included_in_stat: "e" }]), [["a", 1, null], ["b", 1, "a"], ["c", 1, "a"], ["d", 1, null], ["e", 1, null]]);
  gleich("zwei Geräte stecken ineinander: jedes für sich", g({}, [{ stat_consumption: "a", included_in_stat: "b" }, { stat_consumption: "b", included_in_stat: "a" }]), [["a", 1, null], ["b", 1, null]]);
  gleich("part_of nennt ein Gerät, das selbst in einem anderen steckt", g({ consumers: [{ entity: "sensor.test_x", part_of: "Küche" }] }, [{ stat_consumption: "o", name: "Oben" }, { stat_consumption: "k", name: "Küche", included_in_stat: "o" }]), [["sensor.test_x", 1, "o"], ["Oben", 1, null], ["Küche", 1, "o"]]);
  gleich("unter `consumers` bleibt es bei einer Ebene", g({ consumers: ["a", { entity: "b", part_of: "a" }, { entity: "c", part_of: "b" }] }).map((x) => x[2]), [null, "a", null]);
}
{ // Unterverteilung 100 W ⊃ Küche 80 W ⊃ Kühlgerät 50 W, Haus 200 W: gemessen sind 100 W; ohne Werte der Unterverteilung 80 W, ohne Küche 50 W
  const prefs = { energy_sources: [], device_consumption: [{ stat_consumption: "c", name: "Unterverteilung" }, { stat_consumption: "b", name: "Küche", included_in_stat: "c" }, { stat_consumption: "a", name: "Kühlgerät", included_in_stat: "b" }] };
  const alle = { a: 0.05, b: 0.08, c: 0.1 }, t = async (...ohne) => zeigt(await karte({ load: HAUS }, hassMit({ prefs, states: [haus200], stat: { [HAUS]: reihe(20, "mean", () => 200), ...Object.fromEntries(Object.entries(alle).filter(([k]) => !ohne.includes(k)).map(([k, v]) => [k, reihe(20, "change", () => v)])) } }))).match(/Nächte (Unter|Küche|Kühl).*\(\d+ %\)/)[0];
  gleich("verschachtelt: nie doppelt, auch wenn ein Gerät dazwischen keine Werte hat", [await t(), await t("c"), await t("b"), await t("b", "c")], ["Nächte Unterverteilung 100 W 50 % davon Küche 80 W 40 % davon Kühlgerät 50 W 25 % nicht gemessen 100 W 50 % gemessen 100 W von 200 W (50 %)", "Nächte Küche 80 W 40 % davon Kühlgerät 50 W 25 % nicht gemessen 120 W 60 % gemessen 80 W von 200 W (40 %)", "Nächte Unterverteilung 100 W 50 % davon Kühlgerät 50 W 25 % nicht gemessen 100 W 50 % gemessen 100 W von 200 W (50 %)", "Nächte Kühlgerät 50 W 25 % nicht gemessen 150 W 75 % gemessen 50 W von 200 W (25 %)"]);
}
{ // Zeilen und Summen: Haus 200 W; Schrank 80 W (davon Schalter 30 W), Kühlschrank 0,05 kWh je Stunde = 50 W, Lader 0,2 W
  const prefs = { ...PREFS_NEU, device_consumption: [{ stat_consumption: "sensor.test_kuehl_kwh", name: "Kühlschrank" }] };
  const states = [haus200, st("sensor.test_schrank", 80, "W", "Schrank"), st("sensor.test_schalter", 30, "W", "Schalter"), st("sensor.test_lader", 0, "W", "Lader"), st("sensor.test_kuehl_kwh", 5, "kWh")];
  const stat = { [HAUS]: reihe(40, "mean", () => 200), "sensor.test_schrank": reihe(40, "mean", () => 80), "sensor.test_schalter": reihe(5, "mean", () => 30), "sensor.test_lader": reihe(40, "mean", () => 0.2), "sensor.test_kuehl_kwh": reihe(40, "change", (h, d) => (d === "2026-12-15" && h === 2 ? -900 : 0.05)) };
  const cfg = { load: HAUS, consumers: ["sensor.test_schrank", { entity: "sensor.test_schalter", part_of: "Schrank" }, "sensor.test_lader"] }, k = await karte(cfg, hassMit({ prefs, stat, states })), t = zeigt(k);
  // gemessen 80 + 50 + 0,2 = 130,2 W von 200 W = 65 %; Rest 69,8 W = 35 %. Der Schalter steckt im Schrank.
  check("Zeilen, Summe, Rest", t.includes("Was läuft nachts? Ø 14 Nächte Schrank 80 W 40 % davon Schalter 5 N. 30 W 15 % Kühlschrank 50 W 25 % 1 weitere 0,2 W 0 % nicht gemessen 70 W 35 % gemessen 130 W von 200 W (65 %)"), t);
  k._sel = "2026-12-18"; check("ausgewählte Nacht im Fenster der Geräte", zeigt(k).includes("Was läuft nachts? Fr 18.12. Schrank 80 W 40 % davon Schalter 30 W"), zeigt(k));
  k._sel = "2026-11-25"; check("ausgewählte Nacht davor", zeigt(k).includes("Verbraucher nur für die letzten 14 Nächte – hier der Ø."), zeigt(k));
  check("min_w: 0 zeigt alles, max_rows begrenzt", zeigt(await karte({ ...cfg, min_w: 0 }, hassMit({ prefs, stat, states }))).includes("Lader 0,2 W") && zeigt(await karte({ ...cfg, max_rows: 1 }, hassMit({ prefs, stat, states }))).includes("2 weitere 50 W"));
}
// ---- 7) Preis ----
{
  const h = hassMit({ states: [st("sensor.p1", 0.25, "EUR/kWh"), st("sensor.p2", 25, "ct/kWh"), st("sensor.p3", 250, "EUR/MWh"), st("sensor.p4", 25, "Cent / kWh"), st("sensor.p5", "unavailable", "EUR/kWh"), st("input_number.p6", 0.25)] }), L = { price: null, priceNum: null };
  gleich("Zahl, Text, Entität, Einheiten", [0.25, "0.25", "sensor.p1", "sensor.p2", "sensor.p3", "sensor.p4", "input_number.p6"].map((price) => rund(hglPreis(h, { price }, L), 6)), Array(7).fill(0.25));
  gleich("aus den Energie-Einstellungen: Entität, feste Zahl, Zahl als Ersatz", [hglPreis(h, {}, { price: "sensor.p2", priceNum: null }), hglPreis(h, { price: "" }, { price: null, priceNum: 0.3 }), hglPreis(h, { price: "sensor.p5" }, { price: null, priceNum: 0.3 })], [0.25, 0.3, 0.3]);
  gleich("kein Preis", [hglPreis(h, {}, L), hglPreis(h, { price: "sensor.p5" }, L)], [null, null]);
  gleich("0 ist ein Preis", hglPreis(h, { price: 0 }, L), 0);
  const f = (L) => L.map((u) => rund(hglPreisFaktor(u), 6));
  const cent = ["ct/kWh", "Ct/kWh", "Cent/kWh", "cents/kWh", "c€/kWh", "€ct/kWh", "EURct/kWh", "EUR ct/kWh", "€-Cent/kWh", "ct€/kWh", "Eurocent/kWh", "Rp/kWh", "Rp./kWh", "Rappen / kWh", "¢/kWh", "p/kWh", "øre/kWh", "öre/kWh", "gr/kWh", "groszy/kWh", "snt/kWh", "hal/kWh", "haléř/kWh", "fillér/kWh", "bani/kWh", "sen/kWh", "ct", "ct pro kWh"];
  gleich("Untereinheiten: durch 100", cent.filter((u, i) => f([u])[0] !== 0.01), []);
  gleich("ganze Einheiten", ["EUR/kWh", "€/kWh", "€ / kWh", "Euro/kWh", "CHF/kWh", "Fr./kWh", "GBP/kWh", "£/kWh", "USD/kWh", "$/kWh", "AU$/kWh", "C$/kWh", "kr/kWh", "SEK/kWh", "zł/kWh", "Kč/kWh", "Ft/kWh", "lei/kWh", "₹/kWh", "", "/kWh", "EUR", "EUR per kWh"].filter((u) => f([u])[0] !== 1), []);
  gleich("andere Mengen", f(["EUR/MWh", "ct/MWh", "EUR/Wh"]), [0.001, 0.00001, 1000]);
  gleich("keine Einheit eines Strompreises: lieber keine Kosten", f(["W", "kWh", "%", "EUR/m³", "Taler/kWh"]), [null, null, null, null, null]);
  gleich("… dann gilt der feste Wert aus dem Energie-Dashboard", [hglPreis(hassMit({ states: [st("sensor.p7", 27, "Taler/kWh")] }), { price: "sensor.p7" }, L), hglPreis(hassMit({ states: [st("sensor.p7", 27, "Taler/kWh")] }), { price: "sensor.p7" }, { price: null, priceNum: 0.3 }), rund(hglPreis(hassMit({ states: [st("sensor.p8", 27, "Rp./kWh")] }), { price: "sensor.p8" }, L))], [null, 0.3, 0.27]);
  const stat = { [HAUS]: reihe(12, "mean", () => 100) }, geld = async (cfg, o) => (zeigt(await karte({ load: HAUS, ...cfg }, hassMit({ states: [haus200], stat, ...o }))).match(/(?:im Jahr|per year) [\d.,]+ kWh(?: ≈ \S+(?: €| kr| CHF)?)?/) || [])[0];
  // 100 W × 8,76 = 876 kWh; × 0,25 = 219
  gleich("Kosten je Land; ohne Preis keine", [await geld({ price: 0.25 }), await geld({}), await geld({ price: 0.25 }, { lang: "en", config: { currency: "GBP" } }), await geld({ price: 0.25 }, { config: { currency: "CHF" } })], ["im Jahr 876 kWh ≈ 219 €", "im Jahr 876 kWh", "per year 876 kWh ≈ £219", "im Jahr 876 kWh ≈ 219 CHF"]);
}
// ---- 8) Texte ----
{
  const q = fs.readFileSync(DATEI, "utf8"), de = Object.keys(HGL_T.de), en = Object.keys(HGL_T.en), pl = (s) => (s.match(/\{\w+\}/g) || []).sort().join();
  gleich("gleiche Schlüssel in Deutsch und Englisch", de.filter((k) => !en.includes(k)).concat(en.filter((k) => !de.includes(k))), []);
  gleich("gleiche Platzhalter", de.filter((k) => pl(HGL_T.de[k]) !== pl(HGL_T.en[k])), []);
  const benutzt = [...new Set([...q.matchAll(/(?:\bT|_T|_t|hglText\(\w+,|fehler)\(?\s?"([a-z0-9_.]+)"/g)].map((m) => m[1]))];
  check("jeder benutzte Text ist da", benutzt.length > 30 && benutzt.every((k) => de.includes(k)), benutzt.filter((k) => !de.includes(k)));
  gleich("kein Ausrufezeichen", [...Object.values(HGL_T.de), ...Object.values(HGL_T.en)].filter((x) => x.includes("!")), []);
  gleich("Sprachen, die es nicht gibt, bekommen Englisch", [hglText("sv", "title"), hglSprache({ locale: { language: "sv" } }, null), hglSprache({ locale: { language: "de-CH" } }, {}), hglSprache({ language: "de" }, { language: "en" }), hglSprache({ language: "en" }, { language: "auto" })], ["Base load", "en", "de", "en", "en"]);
  const H = (lang, land, tf) => ({ locale: { language: lang, time_format: tf || "language" }, config: { country: land } }), s = (x) => x.replace(/\u202f/g, " ");
  gleich("Datum", [["de", "AT"], ["de", "DE"], ["en", "US"], ["en-GB", "GB"]].map(([l, c]) => hglDatum(H(l, c), "2026-12-01")).concat(hglDatum(H("de", "AT"), "2026-01-05", false), hglDatum(H("en", "US"), "2026-01-05", false)), ["Di 1.12.", "Di 1.12.", "Tue, Dec 1", "Tue 1 Dec", "5.1.", "Jan 5"]);
  gleich("Uhrzeit der Nacht nach Zeitformat", [hglFenster(H("de"), "de", 1, 5), s(hglFenster(H("en"), "en", 23, 4)), hglFenster(H("en", "", "24"), "en", 1, 5), s(hglFenster(H("en-GB", "", "12"), "en", 0, 5)), hglFenster(H("en-GB"), "en", 1, 5)], ["01–05 Uhr", "11 PM–4 AM", "01:00–05:00", "12 am–5 am", "01:00–05:00"]);
  const wirft = (c, l) => { try { const k = new Karte(); k._hass = { language: l }; k._load = () => {}; k.setConfig(c); return null; } catch (e) { return e.message; } };
  gleich("falsche Angaben, in der Sprache des Nutzers", [wirft({ consumers: "sensor.x" }, "de"), wirft({ consumers: "sensor.x" }, "en"), wirft({ load: ["a"] }, "de"), wirft([1], "en"), wirft({ consumers: false }, "de"), wirft({ unbekannt: 1 }, "de")], [HGL_T.de["err.list"].replace("{k}", "consumers"), HGL_T.en["err.list"].replace("{k}", "consumers"), HGL_T.de["err.load"], HGL_T.en["err.obj"], null, null]);
  gleich("Name in der Kartenauswahl nur einmal, in der Sprache des Browsers", window.customCards.filter((c) => c.type === "haus-grundlast-card").map((c) => [Object.values(HGL_T).some((t) => t["card.name"] === c.name), /^https:/.test(c.documentationURL)]), [[true, true]]);
  // Harte Regeln
  gleich("schaltet nichts, keine feste Sprache, keine Zeitfelder, nichts von außen", ["callService", "de-DE", "datetime", 'type="time"', 'type="date"', "import(", "fetch("].filter((x) => q.includes(x)), []);
}
{ // qps: Was nach dem Entfernen von ⟦…⟧, Zahlen, Einheiten und Namen übrig bleibt, wäre nicht übersetzt
  const rest = (html) => { let t = (html.match(/<title>.*?<\/title>/g) || []).join(" ") + " " + [...html.matchAll(/aria-label="([^"]*)"/g)].map((m) => m[1]).join(" ") + " " + html.replace(/<title>.*?<\/title>/g, ""); t = t.replace(/<[^>]*>/g, " "); for (let v = ""; v !== t; ) { v = t; t = t.replace(/⟦[^⟦⟧]*⟧/g, " "); } return t.replace(/\b(kWh|W|NAME\w*|(Mon|Tue|Wed|Thu|Fri|Sat|Sun)|(Oct|Nov|Dec))\b/g, "").replace(/[\d\s.,:·×()%+−–≈€]/g, ""); };
  const lang = "en", o = { lang, land: "GB", states: [st(HAUS, 180, "W", "NAME1"), st("sensor.test_s", 1, "W", "NAME2"), st("sensor.test_t", 1, "W", "NAME3"), st("sensor.test_u", 1, "W", "NAME4")] };
  const stat = { [HAUS]: reihe(95, "mean", (h, d) => (d === "2026-12-10" && h === 2 ? 2000 : 200 + (Date.parse(d) - JETZT) / TAG)), [IN]: reihe(95, "change", () => 0.1), [RAUS]: reihe(95, "change", () => 0.1), "sensor.test_s": reihe(5, "mean", () => 50), "sensor.test_t": reihe(95, "mean", () => 20), "sensor.test_u": reihe(95, "mean", () => 0.01) };
  const B = { language: "qps", load: HAUS, price: 0.3, consumers: ["sensor.test_s", { entity: "sensor.test_t", part_of: "NAME2" }, "sensor.test_u"] };
  const faelle = [["voll", B, { prefs: PREFS_NEU, stat }], ["Sonderlast gewählt", B, { prefs: PREFS_NEU, stat }, (k) => { k._sel = "2026-12-10"; }], ["alte Nacht gewählt", B, { prefs: PREFS_NEU, stat }, (k) => { k._sel = "2026-11-22"; k._err = "x"; }], ["Zähler", { language: "qps" }, { prefs: PREFS_NEU, stat }], ["wenige Nächte", { language: "qps", load: HAUS }, { stat: { [HAUS]: reihe(3, "mean", () => 100) } }],
    ["nichts", { language: "qps" }, {}], ["ohne Statistik", { language: "qps", load: HAUS }, {}], ["keine Nacht", { language: "qps", load: HAUS }, { stat: { [HAUS]: reihe(0.1, "mean", () => 1) } }], ["Zähler ohne Nacht", { language: "qps" }, { prefs: PREFS_NEU }], ["Fehler", { language: "qps", load: HAUS }, { stat: { fehler: 1 } }], ["Energie-Einstellungen weg", { language: "qps" }, { prefs: { fehler: "timeout" } }], ["… mit Sensor", { language: "qps", load: HAUS }, { prefs: { fehler: "timeout" }, stat }],
    ["ohne Netzanschluss", { language: "qps" }, { prefs: { energy_sources: PREFS_NEU.energy_sources.slice(1) }, stat }], ["Hauszähler", { language: "qps" }, { prefs: { energy_sources: [{ type: "home", stat_energy_to: IN, name: "NAME5" }] }, stat }],
    ["Akku-Zähler still", { language: "qps" }, { prefs: PREFS_NEU, states: [st(RAUS, 1, "kWh", "NAME6")], stat: { ...stat, [RAUS]: stat[RAUS].slice(0, -100) } }], ["Akku-Zähler neu", { language: "qps" }, { prefs: PREFS_NEU, states: [st(RAUS, 1, "kWh", "NAME6")], stat: { ...stat, [RAUS]: stat[RAUS].slice(-100) } }], ["lädt", { language: "qps", load: HAUS }, {}, (k) => { k._data = null; k._err = null; }]];
  for (const [n, cfg, x, f] of faelle) { const k = await karte(cfg, hassMit({ ...o, ...x })); if (f) f(k); const r = rest(k._html()); gleich(`qps ohne Rest: ${n}`, r, ""); }
}
// ---- 9) Formular ----
{
  reg.set("ha-form", class {});
  const states = [haus200, st("sensor.test_a", 1, "W", "Gerät A"), st("sensor.test_b", 1, "W", "Gerät B"), st("sensor.test_c", 1, "kWh", "Gerät C")];
  const form = async (cfg, prefs = PREFS_NEU, lang = "de") => { const f = new Formular(); f.setConfig({ type: "custom:haus-grundlast-card", ...cfg }); f.hass = hassMit({ prefs, states, lang }); await new Promise((r) => setTimeout(r, 0)); return f; };
  const aendern = (f, x) => { f._f.hoert["value-changed"]({ stopPropagation() {}, detail: { value: { ...f._f.data, ...x } } }); const { type, ...c } = f.gemeldet.at(-1).detail.config; return c; };
  const namen = (S) => S.flatMap((x) => (x.schema ? namen(x.schema) : [x.name]));
  const f0 = await form({});
  gleich("ohne Angaben: Schalter an, Zahlen leer, 30 Nächte", (({ split, show_consumers, auto_consumers, from_hour, days, language, devices }) => [split, show_consumers, auto_consumers, from_hour === undefined, days, language, devices])(f0._f.data), [true, true, true, true, "30", "auto", []]);
  gleich("nichts geändert: nichts geschrieben", aendern(f0, {}), {});
  const alt = { load: HAUS, from_hour: 0, meins: { x: 1 }, consumers: ["sensor.test_licht_*", { entity: ["sensor.test_a", "sensor.test_b"], name: "Zwei" }, { entity: "sensor.test_c", name: "C", icon: "mdi:x" }] };
  gleich("anderes ändern: unbekannte Schlüssel, Listen und Muster bleiben", aendern(await form(alt), { spike_w: 500 }), { ...alt, spike_w: 500 });
  gleich("leeren entfernt den Schlüssel, 0 bleibt eine Angabe", [aendern(await form(alt), { load: undefined }).load === undefined, aendern(await form({ title: "T" }), { title: "" }), aendern(await form({}), { min_w: 0 }), (await form(alt))._f.data.from_hour], [true, {}, { min_w: 0 }, 0]);
  gleich("Vorgaben kommen nicht ins YAML", [aendern(await form({ days: 90 }), { days: "30" }), aendern(await form({ split: false }), { split: true }), aendern(await form({ language: "en" }), { language: "auto" }), aendern(await form({}), { days: "90", auto_consumers: false, language: "en" })], [{}, {}, {}, { auto_consumers: false, days: 90, language: "en" }]);
  gleich("Preis: Zahl oder Entität, ein Schlüssel", [aendern(await form({}), { price_num: 0.28 }), aendern(await form({ price: 0.28 }), { price_entity: "sensor.p" }), aendern(await form({ price: "sensor.p" }), { price_num: 0.3 }), aendern(await form({ price: "sensor.p" }), { price_entity: undefined }), (await form({ price: "0.28" }))._f.data.price_num], [{ price: 0.28 }, { price: "sensor.p" }, { price: 0.3 }, {}, 0.28]);
  const f1 = await form(alt); gleich("einzelne Geräte stehen im Formular", f1._f.data.devices, ["sensor.test_c"]);
  gleich("Gerät dazu und eines weg", aendern(f1, { devices: ["sensor.test_a"] }).consumers, ["sensor.test_licht_*", alt.consumers[1], "sensor.test_a"]);
  const f2 = await form({ consumers: ["sensor.test_a", "sensor.test_b"] });
  gleich("Name und „Steckt schon in“", aendern(f2, { d1_name: "Bild", d1_part_of: "sensor.test_a" }), { consumers: ["sensor.test_a", { entity: "sensor.test_b", name: "Bild", part_of: "sensor.test_a" }] });
  gleich("wieder geleert: nur noch der Sensor", aendern(f2, { d1_name: "", d1_part_of: undefined }), { consumers: ["sensor.test_a", "sensor.test_b"] });
  gleich("alle Geräte weg: Schlüssel weg", aendern(f2, { devices: [] }), {});
  gleich("Auswahl für „Steckt schon in“: die anderen Geräte", (await form({ consumers: ["sensor.test_a", "sensor.test_b"] }))._f.schema[2].schema[4].schema[1].selector.select.options.map((x) => [x.value, x.label]), [["sensor.test_a", "Gerät A"]]);
  // Umbenennen, Buchstabe für Buchstabe wie im Dialog: Wer im anderen steckt, bleibt dort – auch in Einträgen, die das Formular nicht zeigt
  const tippen = (f, feld, W) => { let c; for (let i = 1; i <= W.length; i++) c = aendern(f, { [feld]: W.slice(0, i) }); return c.consumers; }, ab = { entity: ["sensor.test_b", "sensor.test_c"], name: "Zwei", part_of: " gerät a" };
  const f4 = await form({ consumers: [{ entity: "sensor.test_a", name: "Schrank", meins: 5 }, { entity: "sensor.test_b", part_of: "Schrank" }] });
  gleich("YAML nennt den Namen: Das Formular zeigt das Gerät", [f4._f.data.d1_part_of, f4._f.schema[2].schema[4].schema[1].selector.select.options], ["sensor.test_a", [{ value: "sensor.test_a", label: "Schrank" }]]);
  gleich("nichts geändert: Der Name bleibt im YAML", aendern(f4, { min_w: 2 }).consumers[1], { entity: "sensor.test_b", part_of: "Schrank" });
  gleich("Gerät umbenannt: „Steckt schon in“ zieht mit", tippen(f4, "d0_name", "Verteiler"), [{ entity: "sensor.test_a", name: "Verteiler", meins: 5 }, { entity: "sensor.test_b", part_of: "sensor.test_a" }]);
  gleich("… auch beim ersten Namen und in einer Liste", tippen(await form({ consumers: ["sensor.test_a", ab] }), "d0_name", "Neu"), [{ entity: "sensor.test_a", name: "Neu" }, { ...ab, part_of: "sensor.test_a" }]);
  gleich("ein anderes Gerät umbenannt: nichts zieht mit", tippen(await form({ consumers: ["sensor.test_a", { entity: "sensor.test_b", part_of: "Gerät A" }, "sensor.test_c"] }), "d2_name", "Neu"), ["sensor.test_a", { entity: "sensor.test_b", part_of: "Gerät A" }, { entity: "sensor.test_c", name: "Neu" }]);
  const f5 = await form({ consumers: ["sensor.test_a", { entity: "sensor.test_b", part_of: "weg" }] }); gleich("Elterngerät gibt es nicht: Text bleibt stehen und wählbar", [f5._f.data.d1_part_of, f5._f.schema[2].schema[4].schema[1].selector.select.options.map((x) => x.value)], ["weg", ["sensor.test_a", "weg"]]);
  for (const lang of ["de", "en"]) { const f = await form({ consumers: ["sensor.test_a"], language: lang }, { ...PREFS_NEU, device_consumption: [{ stat_consumption: "sensor.test_c" }] }), T = Object.values(HGL_T[lang]); gleich(`jedes Feld hat einen Namen (${lang})`, namen(f._f.schema).filter((n) => !T.includes(f._f.computeLabel({ name: n }))), []); check(`Hilfe nennt Gefundenes (${lang})`, [f._f.computeHelper({ name: "load" }).includes(HGL_T[lang]["ed.meters"]), f._f.computeHelper({ name: "auto_consumers" }).includes("Gerät C"), /0[.,]30 EUR\/kWh/.test(f._f.computeHelper({ name: "price_entity" })), /1/.test(f._f.computeHelper({ name: "from_hour" }))].every(Boolean), f._f.computeHelper({ name: "price_entity" })); }
  const f3 = await form({}, null); check("Formular auch ohne Energie-Dashboard", !!f3._f && f3._f.computeHelper({ name: "load" }).includes(HGL_T.de["ed.none"]));
  const S = f0._f.schema; aendern(f0, { min_w: 2 }); check("Schema bleibt dasselbe Objekt, wenn sich nichts daran ändert (Abschnitte klappen nicht zu)", S === f0._f.schema);
  check("kein Feld für Datum oder Uhrzeit", !/"(date|time|datetime)":/.test(J(f0._f.schema)));
}
{ // Aussehen: Farben und Titel aus den Regeln im Stylesheet, gerechnet mit den Farben des hellen und dunklen Themas von HA
  const css = fs.readFileSync(DATEI, "utf8"), regel = (sel) => { const i = css.indexOf("\n" + sel + " {"); return i < 0 ? "" : css.slice(i, css.indexOf("}", i)); };
  const wert = (n) => { const m = new RegExp(`${n}: ([^;]+);`).exec(css); return m ? m[1] : ""; }, hex = (x) => [1, 3, 5].map((i) => parseInt(x.slice(i, i + 2), 16));
  const thema = (dunkel) => ({ "--warning-color": "#ffa600", "--success-color": "#43a047", "--primary-text-color": dunkel ? "#e1e1e1" : "#212121", grund: dunkel ? "#1c1c1c" : "#ffffff" });
  const farbe = (f, T) => { // var(--x) und color-mix(in srgb, var(--a, …) N%, var(--b))
    const m = /^color-mix\(in srgb, var\((--[\w-]+)[^)]*\) (\d+)%, var\((--[\w-]+)\)\)$/.exec(f), v = /^var\((--[\w-]+)/.exec(f);
    if (m) { const [a, b] = [hex(T[m[1]]), hex(T[m[3]])]; return a.map((x, i) => x * (m[2] / 100) + b[i] * (1 - m[2] / 100)); }
    return v ? (T[v[1]] ? hex(T[v[1]]) : farbe(wert(v[1]), T)) : hex(f);
  };
  const hell = (p) => p.map((x) => (x /= 255) <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4).reduce((n, x, i) => n + x * [0.2126, 0.7152, 0.0722][i], 0);
  for (const dunkel of [false, true]) {
    const T = thema(dunkel), K = [".kv b.up", ".kv b.down", ".big span.sp"].map((sel) => { const f = new RegExp(sel.replace(/\./g, "\\.") + " \\{ color: ([^;]+);").exec(css), [a, b] = [hell(farbe(f[1], T)), hell(hex(T.grund))]; return rund((Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05), 2); });
    check(`Trend rauf, Trend runter und Sonderlast sind lesbar (Kontrast ab 4,5), Thema ${dunkel ? "dunkel" : "hell"}`, K.every((x) => x >= 4.5), K);
  }
  check("langer Titel bricht um und schiebt sich nicht über die Knöpfe", /overflow-wrap: anywhere/.test(regel(".tt")) && /min-width: 0/.test(regel(".tt")) && /flex: none/.test(regel(".seg")));
}
Date.now = echteZeit;
console.log(`${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
