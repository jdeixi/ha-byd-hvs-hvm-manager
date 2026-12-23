// Neo 3, Ansicht „Einstrahlung“, mit der Karte pv-ertrag-card als Motor – ohne Browser.
//   node tests/neo3_ertrag_test.mjs   (mit -v jede Prüfung, NEO3_KARTE=/pfad/… prüft eine andere Fassung der Karte)
// Der Motor ist der echte aus karten/pv-ertrag-card.js, gezeichnet wird in ein Verzeichnis statt in den Browser. Alle Anlagen und Werte sind erfunden.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const KARTEN = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "karten"), NEO = path.resolve(process.env.NEO3_KARTE || path.join(KARTEN, "pv-auswertung-neo3-card.js")), MOTOR = path.join(KARTEN, "pv-ertrag-card.js");
if (!fs.existsSync(NEO)) { console.log(`neo3_ertrag_test: NEO3_KARTE zeigt auf keine Datei (${NEO}). 1 fehlgeschlagen`); process.exit(1); }

// ---- so viel Browser, wie die Karten beim Laden brauchen ----
const X = (globalThis.__KARTEN_TEST = {});
globalThis.HTMLElement = class {
  attachShadow() { return (this.shadowRoot = { innerHTML: "", hoert: {}, addEventListener(t, f) { this.hoert[t] = f; }, querySelector: () => null, querySelectorAll: () => [] }); }
  dispatchEvent(e) { (this._ev = this._ev || []).push(e); } toggleAttribute() {} setAttribute() {} removeAttribute() {} get isConnected() { return false; }
};
globalThis.CustomEvent = globalThis.CustomEvent || class { constructor(t, o) { Object.assign(this, { type: t }, o); } };
globalThis.window = globalThis;
globalThis.addEventListener = globalThis.addEventListener || (() => {});
globalThis.document = { createElement: () => ({}), addEventListener() {} };
globalThis.ResizeObserver = class { observe() {} disconnect() {} };
const LS = new Map();
Object.defineProperty(globalThis, "localStorage", { configurable: true, value: { getItem: (k) => (LS.has(k) ? LS.get(k) : null), setItem: (k, v) => LS.set(k, v), removeItem: (k) => LS.delete(k) } });
const reg = new Map(), warten = new Map();
globalThis.customElements = {
  get: (n) => reg.get(n), define: (n, c) => { reg.set(n, c); (warten.get(n) || []).forEach((f) => f(c)); },
  whenDefined: (n) => (reg.has(n) ? Promise.resolve(reg.get(n)) : new Promise((r) => warten.set(n, [...(warten.get(n) || []), r]))),
};
const { info } = console; console.info = () => {}; console.warn = () => {}; // auch später: Der Motor meldet eine gescheiterte Statistik mit console.warn
reg.set("reiter-neo-card", class extends HTMLElement { setConfig(c) { this._config = c; } _create(k) { return k; } }); // Reiterkarte: gibt zurück, was sie anlegen würde
await import(pathToFileURL(MOTOR)); await import(pathToFileURL(NEO)); await new Promise((r) => setTimeout(r, 5));
console.info = info;
const Neo = reg.get("pv-einstrahlung-neo3-card"), Reiter = reg.get("reiter-neo3-card"), Form = reg.get("pv-einstrahlung-neo3-editor");
if (!Neo || !Neo.prototype._flaechen) { console.log("neo3_ertrag_test: Diese Fassung von Neo 3 kennt pv-ertrag-card nicht. 1 fehlgeschlagen"); process.exit(1); }

let ok = 0, fail = 0; const J = JSON.stringify;
const check = (n, c, i = "") => { c ? ok++ : fail++; if (!c || process.argv.includes("-v")) console.log(`${c ? "✓" : "✗"} ${n}${c ? "" : "  " + (typeof i === "string" ? i : J(i))}`); };
const gleich = (n, a, b) => check(n, J(a) === J(b), `${J(a)} statt ${J(b)}`);
const wirft = (n, f, s) => { let m = null; try { f(); } catch (e) { m = e.message; } check(n, m != null && m.includes(s), `${J(m)} statt … ${J(s)} …`); };

// ---- erfundene Anlage ----
const TZ = "Europe/Vienna", JETZT = "2026-06-20T14:05:00+02:00", { pveKey, pveNum, pveDayKey, pveShift } = X, H = 36e5;
const start = (k) => { const t = pveNum(k) * 864e5; return pveDayKey(t - 2 * H, TZ) === k ? t - 2 * H : t - H; };
const reihe = (von, bis, feld, f) => { const L = []; for (let n = pveNum(von); n <= pveNum(bis); n++) { const k = pveKey(n), v = f(k); if (v != null) L.push({ start: start(k), end: start(pveKey(n + 1)), [feld]: v }); } return L; };
const strahl = (o = {}) => ({ state: "500", attributes: { device_class: "irradiance", unit_of_measurement: "W/m²", state_class: "measurement", friendly_name: "Sonnenfühler", ...o } });
const zaehler = (name, o = {}) => ({ state: "1000", attributes: { device_class: "energy", unit_of_measurement: "kWh", state_class: "total_increasing", friendly_name: name, ...o } });
const NAMEN = ["Süddach", "Westdach", "Schuppen", "Vordach", "Garage", "Zaun"], id = (i) => `sensor.probe_${i + 1}`, SONNE = "sensor.probe_sonne";
/* Jeden Tag 5 kWh/m², jede Fläche i liefert (i + 1) · 4 kWh. o: n Flächen, seit, faktor(i, Tag), states, stat, prefs, lang, land, fehler, laedt */
const ha = (o = {}) => {
  const n = o.n ?? 2, seit = o.seit || "2024-10-01", bis = pveDayKey(Date.parse(JETZT), TZ), states = { [SONNE]: strahl(), "sun.sun": { state: "above_horizon", attributes: { elevation: 55, azimuth: 200 } } }, stat = { [SONNE]: reihe(o.radSeit || seit, bis, "mean", () => 5000 / 24) }, rufe = [];
  for (let i = 0; i < 6; i++) { states[id(i)] = zaehler(NAMEN[i]); stat[id(i)] = reihe((o.seitJe || {})[i] || seit, bis, "change", (k) => (i + 1) * 4 * (o.faktor ? o.faktor(i, k) : 1)); }
  Object.assign(states, o.states); Object.assign(stat, o.stat); for (const [k, v] of Object.entries(o.states || {})) if (!v) delete states[k];
  const h = { states, language: o.lang || "de", locale: { language: o.lang || "de" }, config: { time_zone: TZ, country: o.land || "AT" }, themes: {}, rufe };
  h.callWS = async (q) => {
    rufe.push(q.type); if (q.type === "energy/get_prefs") { if (o.prefs === null) throw { code: "not_found" }; return o.prefs || { energy_sources: Array.from({ length: n }, (_, i) => ({ type: "solar", stat_energy_from: id(i) })) }; }
    if (o.laedt) return new Promise(() => {}); if (o.fehler) throw { message: o.fehler };
    return Object.fromEntries(q.statistic_ids.filter((x) => (stat[x] || []).length).map((x) => [x, stat[x]]));
  };
  for (const f of ["callService", "callApi"]) h[f] = async () => { rufe.push(`!${f}`); };
  return h;
};
const flaechen = (n, extra = () => ({})) => Array.from({ length: n }, (_, i) => ({ name: NAMEN[i], stat: id(i), ...extra(i) }));
const lesbar = (s) => String(s || "").replace(/<(h2|h3|p|small|span|section|text)\b[^>]*>/g, "\n").replace(/<[^>]+>/g, "").replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/[\u00A0\u202F]/g, " ").replace(/\n\s*/g, "\n").trim();
/* Neo 3 mit echtem Motor: teil = gezeichnete Stücke, motor = Karte, conf = was der Motor bekommen hat */
const ansicht = async (cfg, h) => {
  const n = new Neo(); n.hass = h; n.setConfig({ type: "custom:pv-einstrahlung-neo3-card", engine: "pv-ertrag-card", debug_now: JETZT, ...cfg });
  const m = new X.PvErtragCard(), conf = n._motorConfig("pv-ertrag-card"); m._draw = () => {}; m._w = 1280; m.setConfig(conf); m.hass = h; await new Promise((r) => setTimeout(r, 5)); m._html();
  const teil = {}; n._mot = m; n._mt = "pv-ertrag-card"; n.$ = (s) => (s === ".in" ? { _g: teil.geruest } : {}); n._geruest = (x) => { teil.geruest = x; }; n._put = (s, x) => { teil[s] = x; return {}; };
  n._zeichne(); const flach = Object.keys(teil).filter((k) => k.startsWith(".fla[")).sort((a, b) => +/data-[gi]="(\d+)"/.exec(a)[1] - +/data-[gi]="(\d+)"/.exec(b)[1]);
  return { n, m, conf, teil, kopf: lesbar(teil[".kopf"]), geruest: lesbar(teil.geruest), karten: flach.map((k) => lesbar(teil[k])), alles: lesbar(Object.values(teil).join("\n")), neu: () => n._zeichne() };
};

// ---- 1) Motorwahl und Einstellungen für den Motor ----
{
  const mc = (cfg, tag, h) => { const c = Neo.prototype._motorConfig.call({ _config: cfg, _hass: h }, tag); return c; };
  const P = [{ name: "A", stat: id(0), dir: "SO", tilt: 30, shade: { from: "11-01", to: "01-31" } }, { name: "B", planned: true }, { name: "C", stat: id(1), planned: true }];
  gleich("Nur laufende Flächen gehen an pv-ertrag-card, ohne kwp bleiben sie drin", mc({ planes: P }, "pv-ertrag-card", ha()), { type: "custom:pv-ertrag-card", planes: [{ name: "A", stat: id(0), hint: "SO · 30°" }] });
  gleich("Nur geplante Flächen: planes fällt weg, der Motor sucht selbst", mc({ planes: P.slice(1) }, "pv-ertrag-card", ha()), { type: "custom:pv-ertrag-card" });
  gleich("engine und die Einstellungen nur für Neo 3 gehen nicht mit", mc({ engine: "pv-ertrag-card", sun: "sun.sun", min_bright_days: 2, show_planned: false, shade: {}, bright_kwh: 2 }, "pv-ertrag-card", ha()), { bright_kwh: 2, type: "custom:pv-ertrag-card" });
  gleich("pv-einstrahlung-card: ohne kwp gilt eine Fläche weiter als geplant", mc({ radiation: SONNE, planes: [{ name: "A", stat: id(0), kwp: 5, tilt: 7.5 }, { name: "B", stat: id(1) }] }, "pv-einstrahlung-card", ha()).planes, [{ name: "A", stat: id(0), kwp: 5, hint: "7.5° · 5 kWp" }]);
  const motor = (cfg) => { const e = new Neo(); let t = null; e._config = cfg; e._lauf = 1; e.$ = () => null; reg.set("pv-einstrahlung-card", class {}); const b = Object.getPrototypeOf(Neo.prototype)._such; Object.getPrototypeOf(Neo.prototype)._such = (los, tag) => { t = tag; }; e._such((tag) => { t = tag; }); Object.getPrototypeOf(Neo.prototype)._such = b; reg.delete("pv-einstrahlung-card"); clearTimeout(e._fehlt); return t; };
  gleich("Motor ohne Angabe: mit radiation und planes die alte Karte, sonst pv-ertrag-card", [motor({ radiation: SONNE, planes: P }), motor({ planes: P }), motor({ radiation: SONNE }), motor({})], ["pv-einstrahlung-card", "pv-ertrag-card", "pv-ertrag-card", "pv-ertrag-card"]);
  gleich("engine legt den Motor fest", [motor({ engine: "pv-ertrag-card", radiation: SONNE, planes: P }), motor({ engine: "pv-einstrahlung-card", radiation: SONNE, planes: P })], ["pv-ertrag-card", "pv-einstrahlung-card"]);
}
// ---- 2) Reiterkarte ----
{
  const r = async (blick, k, h = ha()) => { const x = new Reiter(); x._hass = h; x._config = { look_switch: true }; x._bl = blick; return x._create(k); };
  const k = { type: "custom:pv-ertrag-card", bright_kwh: 1.5, planes: [{ name: "A", stat: id(0) }, { name: "B", planned: true }] };
  gleich("Reiter pv-ertrag-card, Neo 3: Neo-Karte mit diesem Motor", await r("neo3", k), { ...k, type: "custom:pv-einstrahlung-neo3-card", engine: "pv-ertrag-card" });
  for (const b of ["neu", "klassisch"]) { const c = await r(b, k); gleich(`Reiter pv-ertrag-card, „${b}“: pv-ertrag-card ohne geplante Fläche und ohne engine`, [c.type, c.planes, "engine" in c, c.bright_kwh], ["custom:pv-ertrag-card", [{ name: "A", stat: id(0) }], false, 1.5]); }
  const voll = { type: "custom:pv-ertrag-card", radiation: SONNE, planes: [{ name: "A", stat: id(0), kwp: 8.4, since: "2025-04-01", hint: "über dem Stall" }, { name: "B", stat: id(1), kwp: 3.6 }] }, sort = (c) => Object.entries(c).sort();
  for (const b of ["neu", "klassisch"]) gleich(`„${b}“ mit kwp, since und hint: Einstellungen bleiben, wie sie sind`, sort(await r(b, voll)), sort(voll));
  gleich("„neu“: Richtung und Neigung kennt die Karte nicht, dazu kommt nichts", (await r("neu", { ...voll, planes: [{ stat: id(0), kwp: 5, dir: "S", tilt: 30 }] })).planes, [{ stat: id(0), kwp: 5 }]);
  gleich("Reiter pv-einstrahlung-card, Neo 3: mit der alten Karte", (await r("neo3", { type: "custom:pv-einstrahlung-card", radiation: SONNE, planes: [] })).engine, "pv-einstrahlung-card");
  gleich("Andere Reiter bleiben, wie sie sind", await r("neo3", { type: "custom:pv-statistik-card" }), { type: "custom:pv-statistik-card" });
}
// ---- 3) Fehler in den Einstellungen, deutsch und englisch ----
{
  const setz = (cfg, lang = "de") => () => { const e = new Neo(); e.hass = ha({ lang }); e.setConfig(cfg); }, p = { engine: "pv-ertrag-card" };
  wirft("Fläche ohne Zähler", setz({ ...p, planes: [{ name: "A" }] }), "Fläche 1: Es fehlt der Ertragszähler");
  wirft("Area without a meter", setz({ ...p, planes: [{ stat: id(0) }, {}] }, "en"), "Area 2: the yield meter (stat) is missing");
  wirft("kwp 0", setz({ ...p, planes: [{ stat: id(0), kwp: 0 }] }), "Fläche 1: kwp"); wirft("since", setz({ ...p, planes: [{ stat: id(0), since: "1.4.2025" }] }, "en"), "YYYY-MM-DD"); wirft("planes ist keine Liste", setz({ ...p, planes: "x" }), "Liste von Flächen");
  wirft("pv-einstrahlung-card: fünf Flächen, Wortlaut wie bisher", setz({ engine: "pv-einstrahlung-card", radiation: SONNE, planes: flaechen(5) }), "planes: höchstens 4 Flächen");
  wirft("pv-einstrahlung-card: keine Fläche, Wortlaut wie bisher", setz({ engine: "pv-einstrahlung-card", radiation: SONNE }), "planes angeben: 1 bis 4 Flächen");
  let gut = true; try { setz({ ...p })(); setz({ ...p, planes: flaechen(8) })(); setz({ ...p, planes: [{ planned: true }] })(); } catch (e) { gut = e.message; } check("Ohne Flächen, mit acht und nur mit geplanten gültig", gut === true, String(gut));
  LS.set("selectedLanguage", '"en"'); wirft("Ohne hass gilt die Sprache des Browsers", () => new Neo().setConfig({ ...p, planes: [{}] }), "Area 1"); LS.clear();
}
// ---- 4) Zahlen und Sätze ----
{
  const a = await ansicht({}, ha({ n: 2 })), M = a.m._model(a.m._sources(), a.m._planes());
  gleich("Ohne Einstellungen: beide Flächen aus dem Energie-Dashboard", a.karten.map((x) => x.split("\n")[0]), ["Süddach", "Westdach"]);
  check("Kopf und Grundlage", a.kopf.startsWith("Beide Dachflächen liefern wie erwartet\nGrundlage: 14 helle Tage"), a.kopf);
  check("Soll-Anteil wie im Motor (gleiche Ausbeute wie im Vorjahr: 100 %)", M.last.every((t) => Math.round(t.planes[0].pct) === 100) && a.karten[0].includes("An 14 hellen Tagen im Schnitt 100 % vom Soll."), a.karten[0]);
  check("Gelesen wird nur, geschaltet nichts", a.n._hass.rufe.every((x) => ["energy/get_prefs", "recorder/statistics_during_period"].includes(x)), a.n._hass.rufe);
  const s = await ansicht({}, ha({ n: 2, faktor: (i, k) => (i === 1 && k >= "2026-06-01" ? 0.4 : 1) }));
  check("Eine Fläche bringt 40 %: Warnung mit Namen", s.kopf.startsWith("Westdach bringt weniger als erwartet") && s.karten[1].includes("14 von 14 hellen Tagen unter 60 % vom Soll.") && s.karten[1].includes("Juni bisher −60 %"), s.kopf + s.karten[1]);
  const v = await ansicht({}, ha({ n: 5 })); check("Fünf Flächen", v.kopf.startsWith("Alle Dachflächen liefern wie erwartet") && v.karten.length === 5, v.kopf);
  const f = await ansicht({}, ha({ n: 5, seitJe: { 4: "2026-02-01" } })); check("Mehr als drei gute von fünf: Zahl statt Aufzählung", f.kopf.startsWith("4 von 5 Dachflächen liefern wie erwartet"), f.kopf);
  check("Neue Fläche ohne Vorjahr: kein Urteil, Ausbeute steht da (20 kWh aus 5 kWh/m² = 4)", f.karten[4].startsWith("Garage\nkein Urteil\nMai: 4,00 kWh aus jeder kWh/m² Sonne. Ein Vorjahr zum Vergleich gibt es noch nicht."), f.karten[4]);
  const w = await ansicht({ check: "sensor.probe_pruefung" }, ha({ states: { "sensor.probe_pruefung": { state: "1", attributes: { warnung: "unknown" } } } })); check("Prüfsensor ohne Wert ist keine Warnung (wie im Motor)", w.kopf.startsWith("Beide Dachflächen"), w.kopf);
  const b = await ansicht({}, ha({ states: { [SONNE]: strahl({ unit_of_measurement: "BTU/(h⋅ft²)" }) }, prefs: undefined, n: 1 })); check("BTU-Sensor: gesucht wird nur in W/m², eingetragen rechnet er um", b.geruest.includes("Es fehlt ein Sensor für die Sonneneinstrahlung"), b.geruest);
  const b2 = await ansicht({ radiation: SONNE }, ha({ states: { [SONNE]: strahl({ unit_of_measurement: "BTU/(h⋅ft²)" }) } })); check("Licht jetzt: 500 BTU = 1577 W/m²", /1\D?577/.test(lesbar(b2.teil[".licht"])), lesbar(b2.teil[".licht"]));
}
// ---- 5) Flächen: ohne kwp, geplant, Anzahl, Ausrichtung ----
{
  const a = await ansicht({ planes: [...flaechen(1), { name: "Neubau", planned: true }] }, ha());
  check("Ohne kwp ist eine Fläche gültig, nicht geplant", a.karten[0].includes("wie erwartet") && !a.karten[0].includes("geplant"), a.karten[0]);
  check("Geplante Fläche steht da, der Motor kennt sie nicht", a.karten[1].startsWith("Neubau\ngeplant\nNoch nicht in Betrieb.") && a.m._planes().length === 1 && a.kopf.includes("Eine weitere Fläche ist geplant."), a.karten[1]);
  const z = await ansicht({ planes: [{ name: "Neubau", stat: id(1), planned: true }] }, ha({ n: 1 })); check("Geplant trotz Zähler: gilt als geplant, daneben die gefundene Fläche", z.karten.length === 2 && z.karten[0].startsWith("Süddach") && z.karten[1].includes("Als geplant eingetragen"), z.karten);
  const grenze = +/PVE_FLAECHEN = (\d+)/.exec(fs.readFileSync(MOTOR, "utf8"))[1], sechs = +/\[N3_PVE\]: (\d+)/.exec(fs.readFileSync(NEO, "utf8"))[1]; gleich("Obergrenze im Formular = so viele, wie der Motor findet", sechs, grenze);
  for (const n of [1, 2, 3, 4, 5, 6]) { const x = await ansicht({}, ha({ n })), t = (x.teil[".dach"].match(/<text/g) || []).length, V = [...x.teil[".dach"].matchAll(/<text x="([\d.]+)" y="(\d+)"/g)].map((m) => +m[2]); check(`${n} Flächen: ${n} Karten und Namen, ab 5 in zwei Zeilen`, x.karten.length === n && t === n && new Set(V).size === (n > 4 ? 2 : 1), [x.karten.length, t, V]); }
  const ecken = (s) => [...s.matchAll(/<path class="pf" d="M([^"Z]+)Z"/g)].map((m) => m[1].split("L").map((p) => p.trim().split(/[\s,]+/).map(Number))), schraeg = (p) => Math.abs(p[0][0] - p[1][0]) > 0.5; // linke Kante: zwei Ecken, gleiches x = senkrecht
  const o = await ansicht({ planes: flaechen(2, (i) => (i ? { dir: "SO", tilt: 30 } : {})) }, ha()), E = ecken(o.teil[".dach"]);
  check("Ohne Neigung ein Rechteck, mit Neigung eine Schräge", E.length === 2 && !schraeg(E[0]) && schraeg(E[1]), J(E));
  check("Ohne Richtung steht auch keine da", !/ · |°/.test(o.karten[0].split("\n").slice(0, 2).join(" ")) && o.karten[1].includes("SO · 30°"), o.karten);
}
// ---- 6) Es fehlt etwas: Sätze wie im Motor ----
{
  const satz = async (n, cfg, h, ...s) => { const a = await ansicht(cfg, h); check(n, s.every((x) => a.alles.includes(x)) && !/undefined|NaN|Invalid Date|\{\w+\}/.test(a.alles), a.alles.slice(0, 500)); return a; };
  await satz("Kein Einstrahlungssensor", {}, ha({ states: { [SONNE]: null } }), "Zurzeit ist kein Urteil möglich", "Es fehlt ein Sensor für die Sonneneinstrahlung in W/m²");
  await satz("Energie-Dashboard nicht eingerichtet", {}, ha({ prefs: null }), "Es fehlt der Ertrag der Solaranlage.");
  await satz("Energie-Dashboard leer, eine Fläche geplant", { planes: [{ name: "Neubau", planned: true }] }, ha({ prefs: { energy_sources: [] } }), "Es fehlt der Ertrag der Solaranlage.", "Neubau", "geplant");
  const l = await ansicht({}, ha({ laedt: true })); gleich("Statistik lädt: Die Lademeldung des Gerüsts bleibt stehen, gezeichnet wird nichts", [Object.keys(l.teil), l.n._T("load")], [[], "Werte werden geladen …"]); l.m._raw = null; l.m._err = "?"; l.neu(); check("Danach keine Antwort: Meldung statt „lädt“", lesbar(l.teil.geruest).includes("(keine Antwort)"), lesbar(l.teil.geruest));
  await satz("Statistik scheitert", {}, ha({ fehler: "Zeit <abgelaufen>" }), "Die Statistik lässt sich gerade nicht laden (Zeit <abgelaufen>).");
  const a = await satz("Noch kein Vorjahr: Beginn und ab wann verglichen wird", {}, ha({ seit: "2026-04-10" }), "Noch kein Vorjahr zum Vergleich", "erst seit 10.4.2026", "kommt ab April 2027", "Mai: 0,80 kWh aus jeder kWh/m² Sonne."); check("… und kein Urteil", !/wie erwartet|weniger als/.test(a.alles), a.alles);
  await satz("Noch kein ganzer Monat", {}, ha({ seit: "2026-06-08" }), "Noch kein ganzer Monat mit Ertrag und Einstrahlung. Juni bisher: 0,80 kWh");
  await satz("Noch kein ganzer Tag", {}, ha({ seit: "2026-06-20" }), "Es gibt noch keinen ganzen Tag, an dem Ertrag und Einstrahlung vorliegen.");
  await satz("Eingetragener Sensor fehlt in HA", { radiation: "sensor.tippfehler" }, ha(), "sensor.tippfehler gibt es in Home Assistant nicht.", "Der Ertrag ist da, aber die Einstrahlung fehlt.");
  await satz("Zähler ohne state_class", {}, ha({ states: { [id(1)]: zaehler("Westdach", { state_class: undefined }) }, stat: { [id(1)]: [] } }), "Der Ertragszähler braucht state_class: total_increasing");
}
// ---- 6b) Neu laden scheitert, die alten Werte sind noch da ----
for (const [lang, s] of [["de", /Grundlage: 14 helle Tage[^.]*\. Stand \d\d:\d\d, neu laden ist zuletzt fehlgeschlagen\./], ["en", /As of \d\d:\d\d( [AP]M)?, the last reload failed\./]]) { const a = await ansicht({}, ha({ lang })); a.m._err = "?"; a.neu(); check(`Veraltete Statistik (${lang}): Urteil bleibt, dazu die Uhrzeit`, s.test(lesbar(a.teil[".kopf"])), lesbar(a.teil[".kopf"])); }
// ---- 7) Englisch ----
{
  const deutsch = /[äöüß„]|\b(und|der|die|das|noch|kein|Fläche|Einstrahlung|Ertrag|Monat|Sonne|Vorjahr|geplant|Soll|Mai|SO|OSO|Okt|Dez|Jän)\b/, namen = (i) => ({ name: `Roof ${i + 1}`, dir: "SO", tilt: 7.5, kwp: 4.5 });
  const fuehler = { [SONNE]: strahl({ friendly_name: "Sun sensor" }), ...Object.fromEntries([0, 1, 2, 3, 4, 5].map((i) => [id(i), zaehler(`Roof ${i + 1}`)])) };
  const a = await ansicht({ planes: flaechen(2, namen) }, ha({ lang: "en", states: fuehler })); check("Richtung, Komma, Prozent", a.karten[0].includes("SE · 7.5° · 4.5 kWp") && a.karten[0].includes("On 14 bright days 100% of target on average."), a.karten[0]);
  a.n._tag = pveShift("2026-06-20", -1); a.neu(); check("Tag: Datumsform und Zahl", lesbar(a.teil[".tage"]).includes("Fri, Jun 19: 5.00 kWh/m² of sun"), lesbar(a.teil[".tage"]));
  for (const [n, o, cfg] of [["voll", {}, {}], ["sechs Flächen", { n: 6 }, {}], ["ohne Vorjahr", { seit: "2026-04-10" }, {}], ["erster Monat", { seit: "2026-06-08" }, {}], ["leer", { seit: "2026-06-20" }, {}], ["ohne Sensor", { states: { ...fuehler, [SONNE]: null } }, {}], ["ohne Dashboard", { prefs: null }, { planes: [{ planned: true, dir: "O" }] }], ["scheitert", { fehler: "Timeout" }, {}], ["schlecht", { faktor: (i, k) => (i === 1 && k >= "2026-06-01" ? 0.4 : 1) }, {}]]) {
    const x = await ansicht(cfg, ha({ lang: "en", states: fuehler, ...o })), voll = x.alles + " " + [...Object.values(x.teil).join("").matchAll(/aria-label="([^"]*)"/g)].map((m) => m[1]).join(" "); check(`Englisch ohne Deutsch: ${n}`, !deutsch.test(voll) && voll.length > 20, (voll.match(deutsch) || [""])[0] + " in " + voll.slice(0, 300)); }
  const q = await ansicht({ language: "en" }, ha()); check("Einstellung language geht vor", q.kopf.startsWith("Both roof areas"), q.kopf); const auto = await ansicht({ language: "auto" }, ha()); check("language: auto = Sprache von Home Assistant", auto.kopf.startsWith("Beide Dachflächen"), auto.kopf);
  const T = new Function(`${fs.readFileSync(NEO, "utf8").split(/^\/\/ I18N-START.*$/m)[1].split(/^\/\/ I18N-END.*$/m)[0]}; return N3_I18N;`)(); gleich("Gleiche Schlüssel in Deutsch und Englisch", Object.keys(T.de).sort(), Object.keys(T.en).sort());
}
// ---- 8) Formular ----
{
  const form = async (cfg, h) => { const f = new Form(), sr = f.shadowRoot; f.setConfig({ engine: "pv-ertrag-card", ...cfg }); f.hass = h; await new Promise((r) => setTimeout(r, 5)); return { f, text: () => lesbar(sr.innerHTML.replace(/<style>[\s\S]*?<\/style>/, "")), html: () => sr.innerHTML }; };
  const wert = (x, i, feld, v) => { const el = { type: "text", value: v, dataset: { i: String(i), f: feld }, setAttribute(k, w) { this[k] = w; }, removeAttribute(k) { delete this[k]; } }; x.f._les(el); return el["aria-invalid"] || ""; }, letzte = (x) => x.f._ev.at(-1).detail.config;
  const a = await form({}, ha({ n: 3 })); check("Ohne eigene Flächen: Die Karte findet sie selbst, mit Namen", a.text().includes("Du musst keine Flächen eintragen.") && a.text().includes("Gefunden: Süddach, Westdach, Schuppen.") && a.html().includes("data-nimm"), a.text());
  const b = await form({}, ha({ prefs: null })); check("Energie-Dashboard fehlt: kein Knopf zum Anpassen", b.text().includes("Zurzeit ist dort nichts eingetragen.") && !b.html().includes("data-nimm"), b.text());
  const c = await form({ planes: flaechen(2) }, ha()); gleich("Eigene Flächen: kwp freiwillig, Komma erlaubt, 0 ungültig", [wert(c, 0, "kwp", "8,6"), letzte(c).planes[0].kwp, wert(c, 0, "kwp", "0"), wert(c, 0, "kwp", ""), "kwp" in letzte(c).planes[0]], ["", 8.6, "true", "", false]);
  gleich("Richtung, Neigung, Datum und Schatten in fester Form", [wert(c, 1, "dir", "SO"), wert(c, 1, "tilt", "15"), wert(c, 1, "since", "1.4.2025"), wert(c, 1, "von", "1.11."), wert(c, 1, "bis", "31.1."), letzte(c).planes[1]], ["", "", "", "", "", { name: "Westdach", stat: id(1), dir: "SO", tilt: 15, since: "2025-04-01", shade: [{ from: "11-01", to: "01-31" }] }]);
  const e = await form({ planes: flaechen(2, () => ({ dir: "O", tilt: 7.5, kwp: 4.5, since: "2025-04-01" })) }, ha({ lang: "en" })); check("Englisch: E statt O, Punkt, 2025-04-01", />E<\/option>/.test(e.html()) && !/>O<\/option>/.test(e.html()) && e.html().includes('value="4.5"') && e.html().includes('value="7.5"') && e.html().includes('value="2025-04-01"') && !/Fläche|Richtung|Neigung/.test(e.text()), e.text()); gleich("Englische Eingabe wird gleich gespeichert", [wert(e, 0, "von", "11-01"), wert(e, 0, "bis", "1-31"), letzte(e).planes[0].shade], ["", "", [{ from: "11-01", to: "01-31" }]]);
  const g = await form({ planes: flaechen(6) }, ha()); check("Bei sechs ist Schluss", g.text().includes("Mehr als 6 Flächen gehen nicht.") && !g.html().includes("data-neu="), g.text().slice(-200));
  const p = await form({ planes: [{ name: "A" }] }, ha()); check("Fehlender Zähler ist markiert", p.text().includes("Ertragszähler (fehlt noch)"), p.text());
}
// ---- 9) Formular: Die Karte dahinter bleibt dieselbe, auch ohne engine in den Einstellungen ----
{
  const form = async (cfg, h) => { const f = new Form(); f.setConfig(cfg); f.hass = h; await new Promise((r) => setTimeout(r, 5)); return f; }, letzte = (f) => f._ev.at(-1).detail.config;
  reg.set("pv-einstrahlung-card", class {}); // beide Karten sind im Browser
  for (const n of [2, 6]) { const f = await form({ radiation: SONNE }, ha({ n })); f._neu(f._auto([]).map((p) => ({ ...p }))); const c = letzte(f); gleich(`„Gefundene Flächen anpassen“ mit ${n} Flächen`, [c.engine, c.planes.length], ["pv-ertrag-card", n]); wirft("… und die Karte nimmt es", () => { new Neo().setConfig(c); throw new Error("gut"); }, "gut"); }
  const g = await form({ radiation: SONNE }, ha()); g._neu([{ name: "Neu", planned: true }]); gleich("„Geplante Fläche hinzufügen“", letzte(g).engine, "pv-ertrag-card");
  const e = await form({ radiation: SONNE, planes: flaechen(1, () => ({ kwp: 4 })) }, ha()); e._neu(e._c.planes); check("Einstellungen für pv-einstrahlung-card bleiben ohne engine", !("engine" in letzte(e)));
  const Ert = reg.get("pv-ertrag-card"); reg.delete("pv-ertrag-card"); const n = await form({ radiation: SONNE }, ha()); n._neu(flaechen(2)); check("Fehlt pv-ertrag-card im Browser, wird sie nicht festgeschrieben", !("engine" in letzte(n))); reg.set("pv-ertrag-card", Ert); reg.delete("pv-einstrahlung-card");
  const d = await form({ engine: "pv-ertrag-card", planes: [{ name: "Garage", planned: true, stat: id(1), tilt: 20, dir: "W" }, { name: "Carport", planned: true }] }, ha()); d.shadowRoot.hoert.click({ target: { closest: () => ({ dataset: { nimm: "1" } }) } });
  gleich("„Gefundene Flächen anpassen“: Eine geplante mit schon gefundenem Zähler steht danach nicht doppelt da", letzte(d).planes, [{ stat: id(0), name: "Süddach" }, { name: "Westdach", stat: id(1), tilt: 20, dir: "W" }, { name: "Carport", planned: true }]);
  const SH = [{ from: "11-01", to: "01-31" }], h = await form({ engine: "pv-ertrag-card", shade: { Garage: SH }, planes: [{ name: "Garage", planned: true, stat: id(1) }] }, ha()); h.shadowRoot.hoert.click({ target: { closest: () => ({ dataset: { nimm: "1" } }) } });
  gleich("… und ihr Schatten-Zeitraum bleibt, auch wenn er oben unter ihrem Namen stand", letzte(h).planes, [{ stat: id(0), name: "Süddach" }, { name: "Westdach", stat: id(1), shade: SH }]);
}
// ---- 10) Warnung der täglichen Prüfung trifft nur die genannte Fläche ----
{
  const mit = (warnung, o = {}) => ha({ ...o, states: { ...o.states, "sensor.probe_pruefung": { state: "on", attributes: { warnung } } } }), cfg = (namen) => ({ check: "sensor.probe_pruefung", planes: namen.map((name, i) => ({ ...(name ? { name } : {}), stat: id(i) })) });
  for (const lang of ["de", "en"]) for (const text of ["Fläche 2 bringt seit Tagen zu wenig", "Area 2 has been low for days"]) { const a = await ansicht(cfg(["", ""]), mit(text, { lang })), W = lang === "de" ? "zu wenig" : "too little"; gleich(`Ohne Namen, ${lang}: „${text}“`, a.karten.map((k) => k.includes(`\n${W}`) || k.includes(W + "\n")), [false, true]); }
  const b = await ansicht(cfg(["PV", "PV Garage"]), mit("PV Garage bringt zu wenig")); gleich("Name steckt in einem längeren Namen", [b.kopf.startsWith("PV Garage bringt weniger"), b.karten.map((k) => k.includes("bringt zu wenig"))], [true, [false, true]]);
  const c = await ansicht(cfg(["A", "B"]), mit("   ")); check("Nur Leerzeichen ist keine Warnung", c.kopf.startsWith("Beide Dachflächen liefern"), c.kopf);
}
// ---- 11) Kleinigkeiten ----
{
  const c = await ansicht({ planes: [{ name: "Westdach neu", stat: id(1), planned: true }] }, ha()); gleich("Geplante Fläche, deren Zähler schon gefunden ist, steht nicht doppelt da", [c.karten.length, c.alles.includes("Westdach neu")], [2, false]);
  const m = (o) => { const n = new Neo(); n._config = {}; n._mt = "pv-ertrag-card"; n._hass = { language: "de", config: o }; return n._loc(); }; gleich("Ohne Land „Januar“, nur in Österreich „Jänner“", [m({}), m({ country: "AT" }), m({ country: "DE" })], ["de-DE", "de-AT", "de-DE"]);
  for (const [lang, f, s] of [["en", "24", /As of \d\d:\d\d,/], ["de", "12", /Stand \d\d:\d\d [AP]M/], ["de", "24", /Stand \d\d:\d\d,/]]) { const h = ha({ lang }); h.locale.time_format = f; const a = await ansicht({}, h); a.m._err = "?"; a.neu(); const k = lesbar(a.teil[".kopf"]); check(`Uhr wie im Profil: ${lang}, ${f} Stunden`, s.test(k), k); }
  const viel = await ansicht({}, ha({ seit: "2023-10-01" })); check("13 Monate: Prozentzeichen lässt sich bei wenig Platz ausblenden", viel.teil['.fla[data-i="0"]'].includes('class="mbs eng viel"') && /<em data-m="[^"]*">[^<]*<s>[^<]*%<\/s><\/em>/.test(viel.teil['.fla[data-i="0"]']) && !/ %[^<]*<\/em>/.test(viel.teil['.fla[data-i="0"]'].replace(/<s>.*?<\/s>/g, "")), viel.teil['.fla[data-i="0"]'].slice(-600));
  // Schatten und schlechte Tage zugleich: „Das ist normal“ steht nicht neben „zu wenig“
  const s = await ansicht({ planes: flaechen(2, (i) => (i ? {} : { shade: [{ from: "06-01", to: "06-30" }] })) }, ha({ faktor: (i, k) => (!i && k >= "2026-06-01" ? 0.4 : 1) })); check("Schatten: kein „Das ist normal“ neben „zu wenig“", s.karten[0].includes("zu wenig") && s.karten[0].includes("Juni bisher") && !s.karten[0].includes("Das ist normal"), s.karten[0]);
  const l = await ansicht({ planes: flaechen(2) }, ha({ faktor: (i, k) => (!i && k >= "2026-05-01" ? 0.85 : 1) })); check("Hell, aber im Schnitt 85 % und Mai schwach: auffällig", l.kopf.startsWith("Süddach bringt weniger") && l.karten[0].includes("im Schnitt 85 % vom Soll. Mai: −15 % zum Vorjahr."), l.kopf + l.karten[0]);
}
console.log(`neo3_ertrag_test: ${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
