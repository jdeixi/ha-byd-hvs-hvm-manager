// Karte „PV-Ertrag gegen Einstrahlung“ ohne Browser: Rechnen, Texte, Suche ohne Einstellungen, Formular.
//   node tests/pv_ertrag_test.mjs   (mit -v jede Prüfung; läuft in jeder Zeitzone gleich)
// Alle Anlagen und Werte sind erfunden. Die Erwartungen sind von Hand gerechnet, der Rechenweg steht daneben.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const DATEI = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "karten", "pv-ertrag-card.js"), QUELLTEXT = fs.readFileSync(DATEI, "utf8");
const X = (globalThis.__KARTEN_TEST = {});
globalThis.HTMLElement = class { attachShadow() { return {}; } dispatchEvent(e) { (this._ev = this._ev || []).push(e); } };
globalThis.CustomEvent = globalThis.CustomEvent || class { constructor(t, o) { Object.assign(this, { type: t }, o); } };
globalThis.window = globalThis;
globalThis.document = { createElement: () => ({}) };
globalThis.ResizeObserver = class { observe() {} disconnect() {} };
const LS = new Map([["selectedLanguage", '"en"']]);
Object.defineProperty(globalThis, "localStorage", { configurable: true, value: { getItem: (k) => (LS.has(k) ? LS.get(k) : null), setItem: (k, v) => LS.set(k, v) } });
const reg = new Map();
globalThis.customElements = { get: (n) => reg.get(n), define: (n, c) => { if (reg.has(n)) throw new Error(`${n} gibt es schon`); reg.set(n, c); }, whenDefined: () => new Promise(() => {}) };
const { info, warn } = console; console.info = () => {}; console.warn = () => {};
const vorher = new Set(Object.getOwnPropertyNames(globalThis));
await import(pathToFileURL(DATEI));
const neueGlobale = Object.getOwnPropertyNames(globalThis).filter((k) => !vorher.has(k));

let ok = 0, fail = 0;
const J = JSON.stringify;
const check = (n, c, i = "") => { c ? ok++ : fail++; if (!c || process.argv.includes("-v")) console.log(`${c ? "✓" : "✗"} ${n}${c ? "" : "  " + (typeof i === "string" ? i : J(i))}`); };
const gleich = (n, a, b) => check(n, J(a) === J(b), `${J(a)} statt ${J(b)}`);
const rund = (v, d = 4) => (v == null ? v : +v.toFixed(d));
const lesbar = (s) => s.replace(/\u00A0/g, " ");

// ---- Bausteine ----
const TZ = "Europe/Vienna", { pveKey, pveNum, pveDayKey } = X, H = 36e5;
// Beginn eines Tages in Wien als Zeitpunkt: im Sommer 22 Uhr UTC am Vortag, im Winter 23 Uhr
const start = (key) => { const t = pveNum(key) * 864e5; return pveDayKey(t - 2 * H, TZ) === key ? t - 2 * H : t - H; };
const bereich = (von, bis) => { const l = []; for (let n = pveNum(von); n <= pveNum(bis); n++) l.push(pveKey(n)); return l; };
const zeile = (key, feld, v) => ({ start: start(key), end: start(pveKey(pveNum(key) + 1)), [feld]: v });
const reihe = (von, bis, feld, f) => bereich(von, bis).map((k) => [k, f(k)]).filter(([, v]) => v !== undefined).map(([k, v]) => zeile(k, feld, v));
const tage = (von, bis, g, ...e) => Object.fromEntries(bereich(von, bis).map((k) => [k, { g: typeof g === "function" ? g(k) : g, e: e.map((x) => (typeof x === "function" ? x(k) : x)) }]));
const strahl = (name, o = {}) => ({ state: "120", attributes: { device_class: "irradiance", unit_of_measurement: "W/m²", state_class: "measurement", friendly_name: name, ...o } });
const zaehler = (name) => ({ state: "1000", attributes: { device_class: "energy", unit_of_measurement: "kWh", state_class: "total_increasing", friendly_name: name } });
const solar = (stat, o = {}) => ({ type: "solar", stat_energy_from: stat, config_entry_solar_forecast: null, ...o });
const JETZT = "2026-12-18T14:05:00+01:00";
/* hass mit Zuständen, Energie-Einstellungen (null = nicht eingerichtet) und Statistik; rufe sammelt alles, was die Karte fragt */
const ha = ({ states = {}, prefs = null, stat = {}, lang = "de", land = "AT", fehler = null, ...o } = {}) => {
  const rufe = [], h = { states, language: lang, locale: { language: lang }, config: { time_zone: TZ, country: land }, themes: {}, rufe, ...o };
  h.callWS = async (q) => {
    rufe.push(q);
    if (q.type === "energy/get_prefs") { if (fehler && fehler.prefs) throw fehler.prefs; if (!prefs) throw { code: "not_found", message: "No prefs" }; return prefs; }
    if (fehler && fehler.stat) throw fehler.stat;
    return Object.fromEntries(q.statistic_ids.filter((id) => stat[id]).map((id) => [id, stat[id]]));
  };
  return h;
};
/* Karte mit geladener Statistik, ohne Zeichenfläche; html = fertiger Inhalt, text = lesbare Zeilen */
const karte = async (cfg, h, breite = 1280) => {
  const k = new X.PvErtragCard(); k._draw = () => {}; k._w = breite;
  k.setConfig({ type: "custom:pv-ertrag-card", debug_now: JETZT, ...cfg }); if (h) { k.hass = h; await new Promise((r) => setTimeout(r, 5)); }
  return k;
};
const zeilen = (html) => lesbar(html).replace(/<\/(p|h2|h3|th|td|span|button|li|small|div)>/g, "\n").replace(/<(small|h3|sup)[^>]*>/g, "\n").replace(/<[^>]+>/g, "").replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').split("\n").map((x) => x.trim()).filter(Boolean);
const text = (k) => zeilen(k._html());

// ---- 1) Kalender ----
{
  gleich("Tag nach Ortszeit: 23:30 UTC ist in Wien schon morgen", pveDayKey(Date.parse("2026-12-17T23:30:00Z"), TZ), "2026-12-18");
  gleich("Zeitumstellung: beide Tage beginnen richtig", ["2026-03-29", "2026-03-30", "2026-10-25", "2026-10-26"].map((k) => new Date(start(k)).toISOString().slice(11, 13)), ["23", "22", "22", "23"]);
  gleich("Verschieben über Monat, Jahr und Schalttag", [X.pveShift("2026-01-01", -1), X.pveShift("2028-02-28", 1), X.pveShift("2027-02-28", 1)], ["2025-12-31", "2028-02-29", "2027-03-01"]);
  gleich("Vorjahr: 29. Februar wird 28. Februar", [X.pvePrevYear("2028-02-29"), X.pvePrevYear("2026-12-01")], ["2027-02-28", "2025-12-01"]);
  gleich("Tage eines Monats", [X.pveMonthKeys("2026-02").length, X.pveMonthKeys("2028-02").length, X.pveMonthKeys("2026-12", 3)], [28, 29, ["2026-12-01", "2026-12-02", "2026-12-03"]]);
  gleich("Datum aus der Konfiguration", [X.pveIso("2025-04-01"), X.pveIso(new Date("2025-04-01T00:00:00Z")), X.pveIso("2025-04-01T00:00:00.000Z"), X.pveIso(null), X.pveIso("1.4.2025")], ["2025-04-01", "2025-04-01", "2025-04-01", "", null]);
}
// ---- 2) Statistik-Zeilen werden Tage ----
{
  const now = Date.parse("2026-12-18T14:00:00+01:00"), rad = [zeile("2026-12-15", "mean", 100), zeile("2026-12-16", "mean", null), zeile("2026-12-17", "mean", 50), zeile("2026-12-18", "mean", 400)];
  const d = X.pveDays(rad, [{ rows: [zeile("2026-12-14", "change", 3), zeile("2026-12-15", "change", 12), zeile("2026-12-16", "change", 7), zeile("2026-12-17", "change", -950)], since: "2026-12-15" }], { tz: TZ, now });
  gleich("100 W/m² im Tagesmittel sind 2,4 kWh/m²; Lücke bleibt leer, Zählerrücksprung zählt nicht, laufender Tag und Tage vor since fehlen", d, { "2026-12-15": { g: 2.4, e: [12] }, "2026-12-17": { g: 1.2, e: [null] }, "2026-12-14": { g: null, e: [null] }, "2026-12-16": { g: null, e: [7] } });
  gleich("andere Einheit: Faktor auf W/m²", rund(X.pveDays([zeile("2026-12-15", "mean", 10)], [], { tz: TZ, now, f: 3.15459 })["2026-12-15"].g), 0.7571); // 10 × 3,15459 × 24 ÷ 1000
  const um = X.pveDays(["2026-03-28", "2026-03-29", "2026-03-30", "2026-10-25", "2026-10-26"].map((k) => zeile(k, "mean", 100)), [], { tz: TZ, now });
  gleich("Zeitumstellung: kein Tag doppelt, keiner fehlt", Object.keys(um), ["2026-03-28", "2026-03-29", "2026-03-30", "2026-10-25", "2026-10-26"]);
}
// ---- 3) Ausbeute: Summe ÷ Summe ----
{
  const d = { a: { g: 2.4, e: [12] }, b: { g: 1.2, e: [3] }, c: { g: 5, e: [null] }, d: { g: null, e: [9] } };
  gleich("15 kWh ÷ 3,6 kWh/m² ÷ 5 kWp = 0,8333 (Mittel der Tageswerte wäre 0,75)", [rund(X.pveYield(d, ["a", "b", "c", "d"], 0, 5).a), X.pveYield(d, ["a", "b", "c", "d"], 0, 5).n], [0.8333, 2]);
  gleich("ohne kWp: 15 ÷ 3,6 = 4,1667 kWh je kWh/m²", [undefined, null, 0].map((k) => rund(X.pveYield(d, ["a", "b"], 0, k).a)), [4.1667, 4.1667, 4.1667]);
  gleich("ohne Tage, mit Mindest-Einstrahlung", [X.pveYield(d, ["x"], 0, 5).a, rund(X.pveYield(d, ["a", "b"], 0, 5, 2).a)], [null, 1]);
}
// ---- 4) Monate gegen das Vorjahr ----
const P1 = [{ name: "Süd", stat: "s", kwp: 5 }], VJ = (k) => (k < "2026-01-01" ? 12 : 9.6); // 12 ÷ 2,4 ÷ 5 = 1,00 im Vorjahr, 9,6 ÷ 2,4 ÷ 5 = 0,80 heuer
{
  const d = tage("2024-11-01", "2026-12-17", 2.4, VJ), m = X.pveMonths(d, P1, "2026-12-18"), q = (r) => [r.ym, r.run, rund(r.planes[0].a), rund(r.planes[0].prev), rund(r.planes[0].chg), r.planes[0].low];
  gleich("13 Monate, neuester zuerst", [m.length, m[0].ym, m[12].ym], [13, "2026-12", "2025-12"]);
  gleich("laufender Monat zählt bis gestern", [q(m[0]), m[0].len, rund(m[0].g)], [["2026-12", true, 0.8, 1, -20, true], 17, 40.8]); // 17 × 2,4
  gleich("November: 0,80 statt 1,00 = −20 %, auffällig; Ertrag 30 × 9,6", [q(m[1]), rund(m[1].planes[0].e)], [["2026-11", false, 0.8, 1, -20, true], 288]);
  gleich("Dezember 2025 gegen 2024: gleich", q(m[12]), ["2025-12", false, 1, 1, 0, false]);
  gleich("ohne kWp: Zahl 5-mal so groß, Prozente gleich", X.pveMonths(d, [{ stat: "s" }], "2026-12-18").slice(1, 2).map(q), [["2026-11", false, 4, 5, -20, true]]);
  gleich("am Monatsersten gibt es keinen laufenden Monat", X.pveMonths(d, P1, "2026-12-01").slice(0, 1).map((r) => [r.ym, r.run]), [["2026-11", false]]);
  // Lücken: November hat 30 Tage, 15 mit beidem reichen, 14 nicht
  const luecke = (n) => X.pveMonths(tage("2025-10-01", "2026-12-17", (k) => (k.startsWith("2026-11") && +k.slice(8) > n ? null : 2.4), VJ), P1, "2026-12-18")[1];
  gleich("halber Monat reicht, ein Tag weniger nicht", [15, 14].map((n) => { const r = luecke(n); return [rund(r.planes[0].a), r.gn, r.planes[0].en]; }), [[0.8, 15, 30], [null, 14, 30]]);
  const okt = (n) => X.pveMonths(tage("2025-10-01", "2026-12-17", (k) => (k.startsWith("2026-10") && +k.slice(8) > n ? null : 2.4), VJ), P1, "2026-12-18")[2].planes[0].a;
  gleich("bei 31 Tagen braucht es 16", [okt(16), okt(15)].map((v) => rund(v)), [0.8, null]);
  gleich("Anfang des Monats: mindestens fünf Tage", [5, 6].map((t) => X.pveMonths(d, P1, `2026-12-0${t}`)[0].planes[0].a === null), [true, false]);
  gleich("Schwelle: genau −10 % ist noch nicht auffällig", X.pveMonths(tage("2025-10-01", "2026-12-17", 2, (k) => (k < "2026-01-01" ? 10 : 9)), P1, "2026-12-18", { drop: -10.0001 })[1].planes[0].low, false);
}
// ---- 5) Soll eines Tages ----
{
  const d = tage("2025-11-20", "2026-12-17", (k) => (k === "2026-12-10" ? 0.5 : 2.4), (k) => (k === "2026-12-17" ? 5 : VJ(k)));
  const r = X.pveRef(d, "2026-12-17", 0, 5); gleich("Bezug: 17.12. ± 15 Tage sind 31 Tage mit Ausbeute 1,00 bis Silvester und 0,80 ab 1.1.", [r.n, rund(r.a)], [31, 0.9935]); // 2.–31.12. = 30 × 12, 1.1. = 9,6 → 369,6 ÷ 74,4 ÷ 5
  const [t] = X.pveLastDays(d, P1, "2026-12-18"); gleich("Soll = 0,9935 × 2,4 × 5 = 11,92; 5 kWh sind 42 %: auffällig", [t.key, rund(t.planes[0].soll, 2), rund(t.planes[0].pct, 0), t.low, t.planes[0].low, t.hell], ["2026-12-17", 11.92, 42, undefined, true, true]);
  gleich("ohne kWp dasselbe Soll", rund(X.pveLastDays(d, [{ stat: "s" }], "2026-12-18")[0].planes[0].soll, 2), 11.92);
  const dunkel = X.pveLastDays(d, P1, "2026-12-18").find((x) => x.key === "2026-12-10"); gleich("0,5 kWh/m²: nicht hell, nie auffällig", [dunkel.hell, dunkel.planes[0].low], [false, false]);
  gleich("Schwellen aus den Einstellungen", X.pveLastDays(d, P1, "2026-12-18", { bright: 3, warn: 40 })[0].planes[0].low, false);
  gleich("14 Tage ohne heute", X.pveLastDays(d, P1, "2026-12-18").map((x) => x.key).filter((k, i, l) => !i || i === l.length - 1), ["2026-12-17", "2026-12-04"]);
  const wenig = (n) => X.pveRef(tage("2025-12-10", pveKey(pveNum("2025-12-10") + n - 1), 1, 5), "2026-12-17", 0, 5).a; gleich("vier brauchbare Tage reichen nicht, fünf schon", [wenig(4), wenig(5)], [null, 1]);
  gleich("Tage unter 0,3 kWh/m² zählen nicht als Bezug", X.pveRef(tage("2025-12-10", "2025-12-20", 0.29, 1), "2026-12-17", 0, 5).n, 0);
  gleich("Soll ohne Bezug oder ohne Einstrahlung", [X.pveTarget(null, 2, 5), X.pveTarget(1, null, 5), X.pveTarget(0.9, 2, 5), X.pveTarget(4.5, 2, null)], [null, null, 9, 9]);
}
// ---- 6) Weniger als ein Jahr ----
{
  const ab = (von, heute = "2026-12-18") => X.pveStart(tage(von, "2026-12-17", 2, 5), heute);
  gleich("Beginn am 3.10.: Vergleich ab Oktober 2027; Beginn am 25.11. (nur sechs Tage im Monat): erst Dezember 2027", [ab("2026-10-03"), ab("2026-11-25")], [{ seit: "2026-10-03", ab: "2027-10" }, { seit: "2026-11-25", ab: "2027-12" }]);
  gleich("es zählt der erste Tag mit beidem", X.pveStart({ ...tage("2026-05-01", "2026-12-17", null, 5), ...tage("2026-11-01", "2026-12-17", 2, 5) }, "2026-12-18").seit, "2026-11-01");
  gleich("schon länger als ein Jahr oder nichts da: kein Versprechen", [ab("2025-10-03"), X.pveStart({}, "2026-12-18")], [null, null]);
  gleich("Zeilen vor dem Beginn der Einstrahlung fallen weg", [X.pveTrim(X.pveMonths(tage("2026-10-03", "2026-12-17", 2, 5), P1, "2026-12-18")).map((r) => r.ym), X.pveTrim(X.pveLastDays(tage("2026-12-16", "2026-12-17", 2, 5), P1, "2026-12-18")).length], [["2026-12", "2026-11", "2026-10"], 2]);
  gleich("ohne jede Einstrahlung bleiben die Tage mit Ertrag, ohne alles bleibt eine Zeile", [X.pveTrim(X.pveLastDays(tage("2026-12-10", "2026-12-17", null, 5), P1, "2026-12-18")).length, X.pveTrim(X.pveLastDays({}, P1, "2026-12-18")).length], [8, 1]);
}
// ---- 7) Achse und erste Werte ----
{
  gleich("runde Achsen", [X.pveTicks(0.58, 1.32), X.pveTicks(0, 87), X.pveTicks(3, 412)].map((t) => [rund(t.lo), rund(t.hi), rund(t.step)]), [[0.5, 1.5, 0.25], [0, 100, 25], [0, 420, 105]]);
  gleich("nie unter 0, und große Zahlen mit kleiner Schwankung bleiben ruhig", [X.pveTicks(0.04, 0.05).lo, X.pveTicks(12.2, 12.6, 0.2)].map((t) => (typeof t === "number" ? t : [t.lo, t.hi, t.step])), [0, [10, 14, 1]]);
  const r = reihe("2024-10-09", "2024-10-12", "mean", (k) => (k === "2024-10-09" ? null : 5)); gleich("erster Wert: am Anfang des geladenen Zeitraums ist der Beginn offen", [X.pveFirst(r, "2024-10-09", TZ), X.pveFirst(r, "2024-10-01", TZ), X.pveFirst([], "2024-10-01", TZ)], [{ key: "2024-10-10", open: true }, { key: "2024-10-10", open: false }, null]);
}
// ---- 8) Zahlen und Daten je Sprache ----
const ort = (language, country, cfg = {}) => X.pveOrt({ locale: { language }, config: { country } }, cfg);
{
  const Z = { AT: ort("de", "AT"), DE: ort("de", "DE"), en: ort("en", "US"), gb: ort("en-GB", "GB"), sv: ort("sv", "SE") };
  gleich("Sprachen für Text, Zahl, Datum und Satz", Object.values(Z).map((z) => [z.l, z.z, z.d, z.s]), [["de", "de", "de-AT", "de-AT"], ["de", "de", "de", "de"], ["en", "en", "en", "en"], ["en", "en-GB", "en-GB", "en-GB"], ["en", "sv", "sv", "en"]]);
  gleich("in der Karte eingestellte Sprache gilt auch für Monate", [ort("de", "AT", { language: "en" }), ort("en", "AT", { language: "de" })].map((z) => [z.l, z.z, z.d, z.s]), [["en", "de", "en", "en"], ["de", "en", "de-AT", "de-AT"]]);
  gleich("Prüfsprache und unlesbare Codes rechnen mit en", [ort("qps", "AT"), ort("de_AT!", "AT"), ort("zz", "AT")].map((z) => [z.l, z.z]), [["qps", "en"], ["en", "en"], ["en", "en"]]);
  gleich("Zahlen", [X.pveN(1234.56, 1, Z.AT.z), X.pveN(1234.56, 1, Z.en.z), X.pveN(-0.5, 1, "de"), X.pveN(null), X.pveN(NaN)], ["1.234,6", "1,234.6", "−0,5", "–", "–"]);
  const zahl = X.pveN(1234.5, 1, Z.sv.z).replace(/\s/g, " ");
  gleich("Zahlen folgen Home Assistant, auch wenn es die Texte nur auf Englisch gibt", zahl, "1 234,5");
  gleich("Prozent", [X.pvePct(4.6, "de"), X.pvePct(-19.4, "de"), X.pvePct(0.2, "de"), X.pvePct(-19.4, "en"), X.pvePct(1234, "de")], ["+5 %", "−19 %", "±0 %", "−19%", "+1234 %"]);
  gleich("Monate kurz in Österreich", [...Array(12).keys()].map((m) => X.pveMonS(`2026-${String(m + 1).padStart(2, "0")}`, "de-AT")), ["Jän", "Feb", "März", "Apr", "Mai", "Juni", "Juli", "Aug", "Sep", "Okt", "Nov", "Dez"]);
  gleich("Jänner nur in Österreich", [X.pveMonth("2026-01", Z.AT.s), X.pveMonth("2026-01", Z.DE.s), X.pveMonth("2026-01", Z.en.s), X.pveMonth("2026-11", Z.sv.s)], ["Jänner", "Januar", "January", "November"]);
  gleich("Monat mit Jahr", [X.pveMonLabel("2026-12", "de-AT"), X.pveMonLabel("2026-12", "en"), X.pveMonthYear("2027-10", "de-AT"), X.pveMonthYear("2027-10", "en")], ["Dez 2026", "Dec 2026", "Oktober 2027", "October 2027"]);
  gleich("Tag", [X.pveDayLabel("2026-12-01", "de-AT"), X.pveDayLabel("2026-12-01", "en"), X.pveDate("2026-12-01", "de-AT"), X.pveDate("2026-12-01", "en"), X.pveDate("2026-12-01", "en-GB")], ["Di 1.12.", "Tue, Dec 1", "1.12.2026", "Dec 1, 2026", "1 Dec 2026"]);
  // Persisch rechnet sonst im eigenen Kalender: „Aban“ geht vom 23. Oktober bis 21. November. Thailändisch hat unsere Monate, nur die Jahre zählen anders
  gleich("Persisch: unsere Monate und eine Art Ziffern", [X.pveMonLabel("2026-11", "fa"), X.pveMonS("2026-11", "fa"), X.pveDate("2026-12-01", "fa"), X.pvePct(-19.4, "en", "fa"), X.pvePct(0, "en", "fa")], ["نوامبر ۲۰۲۶", "نوامبر", "۱ دسامبر ۲۰۲۶", "−۱۹%", "±۰%"]);
  gleich("Thailändisch und Arabisch bleiben, wie Home Assistant sie schreibt", ["th", "ar"].map((l) => X.pveMonLabel("2026-11", l) === new Intl.DateTimeFormat(l, { timeZone: "UTC", month: "short", year: "numeric" }).format(Date.UTC(2026, 10, 1))), [true, true]);
}
// ---- 9) Der Satz ----
{
  const satz = (planes, von, l, ohne) => X.pvePlain(X.pveSentence(X.pveMonths(tage(von, "2026-12-17", 2.4, VJ, (k) => VJ(k) / 2), planes, "2026-12-18")[1], planes, ort(l, "AT"), ohne));
  const zwei = [{ name: "Süd", kwp: 5 }, { name: "West", kwp: 3 }], gem = [{ name: "Süd", kwp: 5 }, { name: "West" }];
  gleich("Satz mit Vorjahr", [satz(zwei, "2024-11-01", "de"), satz(zwei, "2024-11-01", "en")], ["Im November holte Süd aus jeder kWh/m² Einstrahlung 0,80 kWh je kWp, vor einem Jahr 1,00 (−20 %, auffällig). West: 0,67, vor einem Jahr 0,83 (−20 %, auffällig).", "In November, Süd made 0.80 kWh per kWp from each kWh/m² of irradiance, a year earlier 1.00 (−20%, noticeable). West: 0.67, a year earlier 0.83 (−20%, noticeable)."]);
  gleich("gemischt: jede Zahl mit ihrer Einheit", satz(gem, "2024-11-01", "de"), "Im November holte Süd aus jeder kWh/m² Einstrahlung 0,80 kWh je kWp, vor einem Jahr 1,00 (−20 %, auffällig). West: 2,00 kWh, vor einem Jahr 2,50 (−20 %, auffällig).");
  gleich("ohne kWp", satz([{ name: "Süd" }], "2024-11-01", "de").slice(0, 62), "Im November holte Süd aus jeder kWh/m² Einstrahlung 4,00 kWh, ");
  gleich("ohne Vorjahr, mit und ohne eigenen Satz dazu", [satz(zwei, "2026-10-01", "de"), satz(zwei, "2026-10-01", "de", true)], ["Im November holte Süd aus jeder kWh/m² Einstrahlung 0,80 kWh je kWp; ein Vorjahr zum Vergleich gibt es noch nicht. West: 0,67, noch ohne Vorjahr.", "Im November holte Süd aus jeder kWh/m² Einstrahlung 0,80 kWh je kWp. West: 0,67."]);
  gleich("zu wenige Tage", [satz(zwei, "2026-12-01", "de"), satz(zwei, "2026-12-01", "en")], ["Für den November liegen zu wenige Tage mit Ertrag und Einstrahlung vor.", "There are too few days with yield and irradiance in November."]);
}
// ---- 10) Selbst finden ----
const PREFS = { energy_sources: [{ type: "grid", flow_from: [{ stat_energy_from: "sensor.test_bezug" }], flow_to: [] }, solar("sensor.test_pv_a", { name: "Dach Süd" }), solar("sensor.test_pv_b"), solar("sensor.test_pv_a"), solar("test:import")], device_consumption: [] };
const PREFS_NEU = { ...PREFS, energy_sources: [{ type: "grid", stat_energy_from: "sensor.test_bezug", stat_energy_to: "sensor.test_einsp", stat_rate: "sensor.test_netz" }, ...PREFS.energy_sources.slice(1).map((s) => ({ ...s, stat_rate: "sensor.test_leistung" }))] };
const ZUST = { "sensor.test_strahlung": strahl("Wetterstation"), "sensor.test_pv_a": zaehler("Zähler A"), "sensor.test_pv_b": zaehler("Zähler <b>") };
{
  const h = { states: { "sensor.z": strahl("Z"), "sensor.b": strahl("B", {}), "sensor.a": { ...strahl("A"), state: "unavailable" }, "sensor.btu": strahl("BTU", { unit_of_measurement: "BTU/(h⋅ft²)" }), "sensor.ohne_statistik": strahl("X", { state_class: undefined }), "sensor.lux": strahl("L", { device_class: "illuminance", unit_of_measurement: "lx" }), "number.x": strahl("N"), "sensor.c": strahl("C"), "sensor.d": strahl("D"), "sensor.kaputt": undefined } };
  gleich("Strahlungssensoren: nur passende, mit Messwert zuerst, höchstens vier", X.pveKandidaten(h), ["sensor.b", "sensor.c", "sensor.d", "sensor.z"]);
  gleich("die zweite Quelle wird nicht noch einmal gefunden", X.pveKandidaten(h, "sensor.b"), ["sensor.c", "sensor.d", "sensor.z", "sensor.a"]);
  gleich("genommen wird der mit den meisten Tagen, leere Tage zählen nicht", [X.pveBester({ a: [{ mean: 1 }, { mean: null }, { mean: null }], b: [{ mean: 1 }, { mean: 2 }] }, ["a", "b"]), X.pveBester({}, ["a", "b"]), X.pveBester({}, [])], ["b", "a", ""]);
  const soll = [{ stat: "sensor.test_pv_a", name: "Dach Süd" }, { stat: "sensor.test_pv_b", name: "Zähler <b>" }, { stat: "test:import" }];
  gleich("Flächen aus alten und neuen Energie-Einstellungen gleich", [X.pveFlaechen({ states: ZUST }, PREFS), X.pveFlaechen({ states: ZUST }, PREFS_NEU)], [soll, soll]);
  gleich("höchstens sechs Flächen, kaputte Einträge stören nicht", [X.pveFlaechen({ states: {} }, { energy_sources: [null, { type: "solar" }, ...Array.from({ length: 8 }, (_, i) => solar(`sensor.test_${i}`))] }).length, X.pveFlaechen(null, null), X.pveFlaechen({}, { energy_sources: "x" })], [6, [], []]);
}
const DREI = { "sensor.test_strahlung": reihe("2024-10-10", "2026-12-17", "mean", () => 100), "sensor.test_pv_a": reihe("2024-10-10", "2026-12-17", "change", VJ), "sensor.test_pv_b": reihe("2024-10-10", "2026-12-17", "change", (k) => VJ(k) / 2) };
{
  const h = ha({ states: { ...ZUST, "sensor.test_strahlung_2": strahl("Balkon") }, prefs: PREFS, stat: { ...DREI, "sensor.test_strahlung_2": reihe("2026-12-01", "2026-12-17", "mean", () => 90) } }), k = await karte({}, h);
  gleich("ohne Einstellungen: fragt Energie-Einstellungen und einmal die Statistik, sonst nichts", h.rufe.map((q) => [q.type, q.period, q.statistic_ids, q.units]), [["energy/get_prefs", undefined, undefined, undefined], ["recorder/statistics_during_period", "day", ["sensor.test_strahlung", "sensor.test_strahlung_2", "sensor.test_pv_a", "sensor.test_pv_b", "test:import"], { energy: "kWh" }]]);
  const t = text(k); gleich("ohne Einstellungen: Sensor, Flächen und Namen gefunden", [k._sources().map((s) => s.id), k._planes().map((p) => p.name)], [["sensor.test_strahlung"], ["Dach Süd", "Zähler <b>", "Fläche 3"]]);
  check("ohne Einstellungen: Satz und Quelle", t.some((x) => x.startsWith("Im November holte Dach Süd aus jeder kWh/m² Einstrahlung 4,00 kWh, vor einem Jahr 5,00")) && t.some((x) => x === "Einstrahlung: Wetterstation, Werte seit mindestens 10.10.2024"), t.slice(0, 6));
  check("Namen werden im HTML geschützt", k._html().includes("Zähler &lt;b&gt;") && !k._html().includes("Zähler <b>"));
  check("fehlende Statistik einer Fläche wird genannt", t.includes("In der Langzeit-Statistik fehlt Fläche 3 (test:import)."), t.slice(-4));
  k.hass = { ...h, states: { ...h.states } }; gleich("neue Zustände laden nicht neu", h.rufe.length, 2);
}
{
  const leer = await karte({}, ha({ states: {} })), t = text(leer);
  gleich("nichts gefunden: Hinweis auf beides, keine Statistik geladen", [leer.hass.rufe.map((q) => q.type), t.length, t.some((x) => x.includes("Einstellungen → Dashboards → Energie → ⋮ → Bearbeiten → PV-Module")), t.some((x) => x.includes("W/m²"))], [["energy/get_prefs"], 3, true, true]);
  const en = text(await karte({}, ha({ states: ZUST, lang: "en" }))); check("nur die Flächen fehlen, auf Englisch", en.length === 2 && en[1].includes("Settings → Dashboards → Energy → ⋮ → Edit → Solar panels"), en);
  const keine = text(await karte({}, ha({ states: ZUST, prefs: PREFS }))); check("Sensoren da, noch keine Statistik", keine.some((x) => x.startsWith("Zu wenig Daten: In der Langzeit-Statistik fehlt Wetterstation (sensor.test_strahlung), Dach Süd")) && keine.some((x) => x.includes("ab 5 Tagen")), keine);
  const heute = text(await karte({}, ha({ states: ZUST, prefs: { energy_sources: PREFS.energy_sources.slice(1, 3) }, stat: { "sensor.test_strahlung": [zeile("2026-12-18", "mean", 90)], "sensor.test_pv_a": [zeile("2026-12-18", "change", 1)], "sensor.test_pv_b": [zeile("2026-12-18", "change", 1)] } }))); check("nur der laufende Tag: noch kein ganzer Tag", heute[0] === "Einstrahlung: Wetterstation, Werte ab 18.12.2026" && heute[1].startsWith("Zu wenig Daten: Es gibt noch keinen ganzen Tag"), heute);
  const k = await karte({}, ha({ states: ZUST, prefs: PREFS, fehler: { stat: { code: "x", message: "gesperrt" } } })); check("Statistik lässt sich nicht laden", text(k)[0].includes("(gesperrt)") && Date.now() - k._loadT > 24 * 60e3, text(k));
  const p = await karte({}, ha({ states: ZUST, fehler: { prefs: { code: 3, message: "Connection lost" } } })); check("Verbindung weg ist nicht „nicht eingerichtet“", text(p)[0].includes("(Connection lost)"), text(p));
  const jetzt = Date.now, h = ha({ states: {} }), n = await karte({}, h); try { const t0 = jetzt(); Date.now = () => t0 + 15e3; n.hass = { ...h, states: { ...ZUST } }; await new Promise((r) => setTimeout(r, 5)); gleich("Sensor taucht erst später auf: Karte sucht noch einmal", h.rufe.length, 2); } finally { Date.now = jetzt; }
}
{ // weniger als ein Jahr
  const jung = (von, lang = "de") => karte({}, ha({ lang, states: ZUST, prefs: { energy_sources: [solar("sensor.test_pv_a", { name: "Süd" })] }, stat: { "sensor.test_strahlung": reihe(von, "2026-12-17", "mean", () => 100), "sensor.test_pv_a": DREI["sensor.test_pv_a"] } }));
  const t = text(await jung("2026-10-03")), s = t.join("|");
  gleich("unter einem Jahr: Satz, ab wann der Vergleich kommt", t.slice(0, 2), ["Im November holte Süd aus jeder kWh/m² Einstrahlung 4,00 kWh.", "Ertrag und Einstrahlung gibt es zusammen erst seit 3.10.2026; der Vergleich mit dem Vorjahr kommt ab Oktober 2027."]);
  check("unter einem Jahr: keine Spalten und kein Wort vom Soll, nur drei Monate", !/zum Vorjahr\||vom Soll|\|Soll\||ein Jahr zuvor/.test(s) && t.filter((x) => /^(Sep|Okt|Nov|Dez) 2026/.test(x)).length === 3, s);
  check("dritter Tag, Englisch: nur dieser Satz, kein Diagramm", (await jung("2026-12-15", "en").then((k) => { const h = k._html(), z = zeilen(h); return z[0] === "Yield and irradiance have both been recorded only since Dec 15, 2026; the comparison with the year before starts in December 2027." && !h.includes("<svg") && z.includes("Last 3 days"); })));
  check("erster Tag", text(await jung("2026-12-17")).includes("Letzter Tag"));
}
{ // Zwischenspeicher: Der Dialog „Karte bearbeiten“ baut die Vorschau bei jedem Tastendruck neu
  const warte = (ms) => new Promise((r) => setTimeout(r, ms)), art = (h, ab = 0) => h.rufe.slice(ab).map((q) => (q.type === "energy/get_prefs" ? "prefs" : q.statistic_ids.join())), PR = { energy_sources: PREFS.energy_sources.slice(1, 3) }, ALLE = "sensor.test_strahlung,sensor.test_pv_a,sensor.test_pv_b";
  const neu = (cfg, h) => { const k = new X.PvErtragCard(); k._draw = () => {}; k._w = 1280; k.setConfig({ debug_now: JETZT, ...cfg }); k.hass = h; k.connectedCallback(); return k; };
  const h = ha({ states: ZUST, prefs: PR, stat: { ...DREI, "sensor.test_dach": DREI["sensor.test_strahlung"] } }), erste = await karte({}, h), n = h.rufe.length;
  const vor = []; for (const c of ["D", "Da", "Dac", "Dach"]) { const k = neu({ title: c }, { ...h, states: { ...h.states } }); vor.push(k._raw != null && text(k)[0] === c && text(k)[1].startsWith("Im November holte")); if (c !== "Dach") k.disconnectedCallback(); }
  gleich("vier Zeichen im Titel, vier neue Karten: jede zeigt sofort Zahlen, nichts wird abgerufen", [vor, art(h, n)], [[true, true, true, true], []]);
  const eine = neu({ planes: [{ stat: "sensor.test_pv_b", kwp: 3 }], radiation: "sensor.test_dach" }, h); check("neuer Sensor gewählt: wird erst geladen", eine._raw === null); await warte(560);
  gleich("danach sieht nur die letzte Karte nach den Energie-Einstellungen; geladen wird bloß der neue Sensor", art(h, n).sort(), ["prefs", "sensor.test_dach"]);
  const jetzt = Date.now, t0 = jetzt(); try {
    let m = h.rufe.length; Date.now = () => t0 + 29 * 60e3; erste.hass = { ...h }; await warte(5); const vorher = art(h, m); Date.now = () => t0 + 31 * 60e3; erste.hass = { ...h }; await warte(5);
    gleich("nach 30 Minuten wird alles neu geladen, in einem Abruf", [vorher, art(h, m)], [[], ["prefs", ALLE]]);
  } finally { Date.now = jetzt; }
  // Abruf dauert: zehn Karten warten auf denselben
  const l = ha({ states: ZUST, prefs: PR, stat: DREI }), echt = l.callWS, offen = []; l.callWS = (q) => (q.type === "energy/get_prefs" ? echt(q) : new Promise((r) => offen.push(() => r(echt(q))))); const viele = Array.from({ length: 10 }, () => neu({}, l)); await warte(5);
  check("langsamer Abruf: zehn Karten, ein Abruf der Statistik", offen.length === 1 && viele.every((k) => k._raw === null), offen.length); offen[0](); await warte(5); check("und alle zeigen danach Zahlen", viele.every((k) => text(k)[0].startsWith("Im November holte")));
  { const x = ha({ states: ZUST, prefs: PR, stat: DREI }), gut = x.callWS, haengt = []; x.callWS = (q) => (q.type === "energy/get_prefs" ? gut(q) : new Promise((r) => haengt.push(r))); neu({}, x); await warte(5); try { Date.now = () => t0 + 6 * 60e3; const k = neu({}, x); await warte(5); haengt[1](DREI); await warte(5); check("keine Antwort nach fünf Minuten: eine neue Karte fragt noch einmal", haengt.length === 2 && k._raw != null, haengt.length); } finally { Date.now = jetzt; } }
  { const f = { stat: { message: "gesperrt" } }, x = ha({ states: ZUST, prefs: PR, stat: DREI, fehler: f }); await karte({}, x); f.stat = null; check("ein Fehler bleibt nicht im Zwischenspeicher", text(await karte({}, x))[0].startsWith("Im November holte")); }
  for (const k of [erste, eine, ...viele]) k.disconnectedCallback();
}
{ // Der Hinweis „PV-Module eintragen“ verschwindet von selbst, wenn man ihn befolgt hat
  const jetzt = Date.now, t0 = jetzt(), warte = (ms) => new Promise((r) => setTimeout(r, ms)), quellen = { energy_sources: [] }, h = ha({ states: ZUST, prefs: quellen, stat: DREI }), leer = async () => { quellen.energy_sources = []; Date.now = jetzt; const k = await karte({}, h); check("ohne Solarquelle: Hinweis", text(k).some((x) => x.startsWith("Es fehlt der Ertrag"))); quellen.energy_sources = PREFS.energy_sources.slice(1, 3); return k; };
  try {
    let k = await leer(); const n = h.rufe.length; Date.now = () => t0 + 50e3; k.hass = { ...h }; await warte(5); const bald = h.rufe.length - n; Date.now = () => t0 + 70e3; k.hass = { ...h }; await warte(5);
    check("nach einer Minute findet die Karte die Flächen, ohne neue Entitäten", bald === 0 && text(k)[0].startsWith("Im November holte Dach Süd"), [bald, text(k)[0]]);
    k = await leer(); k.disconnectedCallback(); k.connectedCallback(); await warte(560); check("wieder eingehängt (zurück aus den Einstellungen): gleich gefunden", text(k)[0].startsWith("Im November holte Dach Süd"), text(k)[0]);
    const eine = quellen.energy_sources; quellen.energy_sources = eine.slice(0, 1); k = await karte({}, h); quellen.energy_sources = eine; k.disconnectedCallback(); k.connectedCallback(); await warte(560); gleich("ebenso eine zweite Solarquelle", k._planes().map((p) => p.name), ["Dach Süd", "Zähler <b>"]);
    k.disconnectedCallback(); k = await leer(); const f = h.callWS; let m = 0; k.hass = { ...h, callWS: async () => { m++; throw { message: "weg" }; } }; for (let i = 1; i < 240; i++) { Date.now = () => t0 + 70e3 + i * 1e3; k.hass = { ...k.hass }; await 0; await 0; await 0; }
    await warte(5); check("schlägt das Nachsehen fehl, fragt die Karte nicht jede Sekunde", m === 1 && text(k)[0].includes("(weg)"), [m, text(k)[0]]);
  } finally { Date.now = jetzt; }
}
{ // Sensor ohne state_class: Home Assistant legt dafür nie eine Statistik an
  const ohne = { ...ZUST, "sensor.test_g": strahl("Eigener <b>Sensor</b>", { state_class: undefined }), "sensor.test_z": { state: "5", attributes: { device_class: "energy", friendly_name: "Zähler Z" } } }, P = [{ stat: "sensor.test_pv_a", name: "Süd" }];
  const k = await karte({ radiation: "sensor.test_g", planes: P }, ha({ states: ohne, stat: DREI })), t = text(k);
  check("Strahlungssensor ohne state_class: sagt, was fehlt, und verspricht keine Zahlen", t.includes("Einstrahlung (sensor.test_g) braucht state_class: measurement, sonst legt Home Assistant keine Langzeit-Statistik an.") && !t.some((x) => x.includes("Die ersten Zahlen kommen")), t);
  const da = text(await karte({ radiation: "sensor.test_strahlung", planes: P }, ha({ states: ohne }))); check("mit state_class kommt die Statistik noch", da.some((x) => x.includes("Die ersten Zahlen kommen")) && !da.some((x) => x.includes("state_class")), da);
  const weg = text(await karte({ radiation: "sensor.test_weg", planes: P }, ha({ states: ohne }))); check("ohne Entität weiß die Karte nichts über state_class", !weg.some((x) => x.includes("state_class")), weg);
  const z = text(await karte({ radiation: "sensor.test_strahlung", planes: [...P, { stat: "sensor.test_z", name: "West" }] }, ha({ states: ohne, stat: DREI, lang: "en" }))); check("eine von zwei Flächen, auf Englisch", z.includes("Missing from the long-term statistics: West (sensor.test_z). West (sensor.test_z) needs state_class: total_increasing. Without it, Home Assistant keeps no long-term statistics for it."), z);
}
{ // zweite Quelle und gemischte Flächen
  const cfg = { radiation: "sensor.test_strahlung", radiation_alt: { entity: "sensor.test_dach", name: "Dach" }, planes: [{ stat: "sensor.test_pv_a", name: "Süd", kwp: "5" }, { stat: "sensor.test_pv_b" }], notes: "Ein <i>Hinweis</i>", check: "sensor.test_pruefung" };
  const h = ha({ states: { ...ZUST, "sensor.test_pruefung": { state: "x", attributes: { warnung: "Süd & West prüfen" } } }, prefs: PREFS, stat: { ...DREI, "sensor.test_dach": reihe("2024-10-10", "2026-12-17", "mean", () => 200) } }), k = await karte(cfg, h), t = text(k);
  gleich("alles angegeben: Energie-Einstellungen werden nicht gebraucht", h.rufe.map((q) => q.type), ["recorder/statistics_during_period"]);
  gleich("Quelle ohne Namen heißt „Einstrahlung“, Fläche ohne Namen „Fläche 2“", [k._sources().map((s) => s.name), k._planes().map((p) => p.name)], [["Einstrahlung", "Dach"], ["Süd", "Fläche 2"]]);
  check("gemischt: beide Einheiten, Hinweis auf die Fläche ohne kWp", t.includes("kWh/kWp je kWh/m²") && t.includes("kWh je kWh/m²") && t.some((x) => x.startsWith("Ohne Angabe der Modulleistung (kWp): Fläche 2.")), t);
  check("Warnzeile und eigener Hinweis stehen da, geschützt", t[0] === "Süd & West prüfen" && k._html().includes("Ein &lt;i&gt;Hinweis&lt;/i&gt;"));
  const klick = (o) => k._click({ target: { closest: () => ({ dataset: o }) } });
  klick({ src: "1" }); await new Promise((r) => setTimeout(r, 5));
  check("umgeschaltet: doppelte Einstrahlung, halbe Ausbeute; die Wahl ist gemerkt", text(k)[1].includes("0,40 kWh je kWp") && LS.get("pv-ertrag-quelle") === "sensor.test_dach", text(k)[1]);
  gleich("neue Karte öffnet mit der gemerkten Quelle, ohne zweite Quelle zählt sie nicht", [(await karte(cfg, h)), (await karte({ ...cfg, radiation_alt: undefined }, h))].map((x) => { x._html(); return x._calc.src.id; }), ["sensor.test_dach", "sensor.test_strahlung"]);
  LS.delete("pv-ertrag-quelle");
  const nur = await karte({ radiation_alt: "sensor.test_dach" }, ha({ states: { "sensor.test_dach": strahl("Dachsensor") }, prefs: PREFS, stat: { ...DREI, "sensor.test_dach": DREI["sensor.test_strahlung"] } })); gleich("nur die zweite Quelle angegeben", nur._sources(), [{ id: "sensor.test_dach", name: "Dachsensor" }]);
}
// ---- 11) hatDaten ----
{
  const h = { states: ZUST }, F = X.PvErtragCard.hatDaten, L = [[h, PREFS], [h, PREFS_NEU], [h, null], [{ states: {} }, PREFS], [null, null], [undefined, undefined, undefined], [h, null, { planes: [{ stat: "x" }] }], [{ states: {} }, PREFS, { radiation: "sensor.x" }], [{ states: {} }, PREFS, { radiation_alt: "sensor.x" }], [h, { energy_sources: [{ type: "grid" }] }, null], [h, null, { planes: "x" }], [{ get states() { throw new Error("weg"); } }, PREFS]];
  gleich("hatDaten: Sensor und Flächen da, sonst nein; wirft nie", await Promise.all(L.map((a) => F(...a))), [true, true, false, false, false, false, true, true, true, false, false, false]);
}
// ---- 12) Texte ----
{
  const { PVE_T } = X, de = Object.keys(PVE_T.de), en = Object.keys(PVE_T.en), pl = (s) => (s.match(/\{\w+\}/g) || []).sort().join();
  gleich("gleiche Schlüssel in Deutsch und Englisch", de.filter((k) => !en.includes(k)).concat(en.filter((k) => !de.includes(k))), []);
  gleich("gleiche Platzhalter", de.filter((k) => pl(PVE_T.de[k]) !== pl(PVE_T.en[k])), []);
  const teile = QUELLTEXT.slice(QUELLTEXT.indexOf("const pveSprache")), genannt = (k) => teile.includes(`"${k}"`) || teile.includes(`\`${k}`), stamm = (k) => ["kwp", "abs", "kwp_s", "abs_s"].some((e) => k.endsWith(`.${e}`)) || k.startsWith("ed.") || /^h\.\w+_how$/.test(k);
  gleich("kein Text ohne Verwendung", de.filter((k) => !genannt(k) && !stamm(k)), []);
  const benutzt = [...teile.matchAll(/(?:\bT|_T|_E|_t|fehler)\("([a-z0-9_.]+)"/g)].map((m) => m[1]); gleich("jeder benutzte Text ist da", [...new Set(benutzt)].filter((k) => !de.includes(k)), []);
  check("kein HTML und kein Ausrufezeichen in den Texten", ![...Object.values(PVE_T.de), ...Object.values(PVE_T.en)].some((t) => /[<>!]|&\w+;/.test(t)));
  gleich("Sprachen, die es nicht gibt, bekommen Englisch", [X.pveText("sv", "m.title"), X.pveSprache({ locale: { language: "sv" } }, null), X.pveSprache({ locale: { language: "de-CH" } }, {}), X.pveSprache({ language: "de" }, { language: "en" }), X.pveSprache({ language: "de" }, { language: "auto" })], ["Months", "en", "de", "en", "de"]);
  // Prüfsprache: außerhalb der Klammern dürfen nur Namen, Einheiten, Zahlen und Daten stehen
  const PR = { ...PREFS, energy_sources: PREFS.energy_sources.slice(1, 3) }, st = (von) => ({ ...DREI, "sensor.test_strahlung": reihe(von, "2026-12-17", "mean", (k) => (k === "2026-11-20" ? null : 100)) }), eigen = { planes: [{ stat: "sensor.test_pv_a", kwp: 5 }, { stat: "sensor.test_pv_b" }], radiation_alt: "sensor.test_dach" };
  const faelle = { voll: [{}, { stat: st("2024-10-10"), prefs: PR }], gemischt: [eigen, { stat: st("2024-10-10"), prefs: PR }], jung: [{}, { stat: st("2026-11-10"), prefs: PR }], leer: [{}, { states: {} }], keine: [{}, { prefs: PR }], fehler: [{}, { prefs: PR, fehler: { stat: {} } }], klasse: [{ radiation: "sensor.test_g" }, { prefs: PR, states: { ...ZUST, "sensor.test_g": strahl("G", { state_class: undefined }) } }] };
  for (const [n, [cfg, o]] of Object.entries(faelle)) for (const w of [380, 1280]) {
    const k = await karte(cfg, ha({ states: ZUST, lang: "qps", ...o }), w); if (n !== "leer") k._hov = 1;
    let h = lesbar(k._html()).replace(/aria-label="([^"]*)"/g, ">$1<").replace(/<style[\s\S]*?<\/style>/g, ""); for (let i = 0; i < 6; i++) h = h.replace(/⟦[^⟦⟧]*⟧/g, " ");
    const rest = [...new Set(zeilen(h.replace(/<[^>]+>/g, "\n")).join(" ").replace(/Dach Süd|Zähler <b>|Wetterstation|\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec|Mon|Tue|Wed|Thu|Fri|Sat|Sun)\b|kWh\/m²|kWh/g, "").match(/\p{L}+/gu) || [])];
    gleich(`qps ohne unübersetzten Rest: ${n}, ${w} px`, rest, []);
  }
}
// ---- 13) Einstellungen prüfen ----
{
  const wirft = (c, language = "de") => { try { new X.PvErtragCard().setConfig({ language, ...c }); return null; } catch (e) { return e.message; } };
  gleich("ohne Einstellungen und ohne hass kein Fehler", [wirft({}), wirft({ planes: [] }), wirft({ planes: null, radiation: "" }), wirft({ radiation_alt: {} }), wirft({ planes: [{ stat: "sensor.x", kwp: "", since: "" }] }), X.PvErtragCard.getStubConfig()], [null, null, null, null, null, {}]);
  gleich("falsche Angaben auf Deutsch", [wirft({ planes: "x" }), wirft({ planes: [{ stat: "a" }, { kwp: 5 }] }), wirft({ planes: [{ stat: "a", kwp: -1 }] }), wirft({ planes: [{ stat: "a", since: "1.4.2025" }] }), wirft({ radiation: ["a"] })], ["planes: hier gehört eine Liste von Flächen hin, jede mit stat", "planes[1]: stat (Statistik des Ertrags) angeben", "planes[0]: kwp als Zahl über 0 angeben oder weglassen", "planes[0]: since als JJJJ-MM-TT angeben", "radiation: hier gehört ein Sensor hin, z. B. sensor.…"]);
  gleich("und auf Englisch", [wirft({ planes: [{ stat: "a", since: "x" }] }, "en"), wirft({ planes: [5] }, "en")], ["planes[0]: please write since as YYYY-MM-DD", "planes[0]: please set stat (statistic of the yield)"]);
  const c = { planes: [{ stat: "a", kwp: 5 }] }, vor = J(c); new X.PvErtragCard().setConfig(c); gleich("die übergebene Konfiguration bleibt unverändert", J(c), vor);
  const k = new X.PvErtragCard(); gleich("Größe im Raster", [k.getCardSize(), k.getGridOptions()], [12, { columns: "full", min_columns: 6, rows: "auto" }]);
}
// ---- 14) Formular ----
{
  const form = (c, o = {}) => { const e = new X.PvErtragEditor(); e._draw = () => {}; e._prefs = o.prefs === undefined ? PREFS : o.prefs; e._h = { states: { ...ZUST, "sensor.test_dach": strahl("Dachsensor") }, language: o.lang || "de" }; e.setConfig({ type: "x", ...c }); return { e, gemeldet: () => (e._ev || []).length, tippen: (v) => { e._changed({ ...e._form(), ...v }); const { type, ...r } = e._c; return r; }, felder: () => e._schema().flatMap((x) => (x.schema ? x.schema : [x])).map((x) => x.name), hilfe: (name) => e._hilfe({ name }), name: (name) => e._label({ name }) }; };
  const F3 = [{ stat: "sensor.test_pv_a", name: "Dach Süd" }, { stat: "sensor.test_pv_b", name: "Zähler <b>" }, { stat: "test:import" }];
  { const f = form({}); gleich("Hilfe nennt, was gefunden wurde", [f.hilfe("radiation"), f.hilfe("stats")], ["Gefunden: Dachsensor, Wetterstation; genommen wird der mit der längsten Statistik", "Leer = die Quellen unter „PV-Module“ im Energie-Dashboard, höchstens 6 · Gefunden: Dach Süd, Zähler <b>, test:import"]);
    gleich("Felder: jede gefundene Fläche hat Name, kWp, Datum und Zusatz", f.felder(), ["radiation", "stats", ...[0, 1, 2].flatMap((i) => ["name", "kwp", "since", "hint"].map((k) => `p${i}_${k}`)), "radiation_name", "alt", "bright_kwh", "warn_percent", "title", "language"]);
    f.e._changed(f.e._form()); gleich("nichts geändert: nichts gemeldet", f.gemeldet(), 0);
    gleich("kWp bei einer gefundenen Fläche legt die Liste fest, mit Namen", f.tippen({ p1_kwp: 4.2 }), { planes: [F3[0], { ...F3[1], kwp: 4.2 }, F3[2]] });
    gleich("wieder leer: Liste ist wie gefunden und fällt weg", f.tippen({ p1_kwp: undefined }), {}); }
  { const f = form({}); gleich("Sensor wählen schreibt seinen Namen mit, ein anderer ersetzt ihn, leeren entfernt beides", [f.tippen({ radiation: "sensor.test_dach" }), f.tippen({ radiation: "sensor.test_strahlung" }), f.tippen({ radiation_name: "Mein Sensor" }), f.tippen({ radiation: "sensor.test_dach" }), f.tippen({ radiation: "", radiation_name: "" })], [{ radiation: "sensor.test_dach", radiation_name: "Dachsensor" }, { radiation: "sensor.test_strahlung", radiation_name: "Wetterstation" }, { radiation: "sensor.test_strahlung", radiation_name: "Mein Sensor" }, { radiation: "sensor.test_dach", radiation_name: "Mein Sensor" }, {}]); }
  { const f = form({}); gleich("Flächen wählen, eine dazu, wieder weg, leeren", [f.tippen({ stats: ["sensor.test_pv_b"] }), f.tippen({ p0_name: "West" }), f.tippen({ stats: ["sensor.test_pv_b", "sensor.test_pv_a"] }), f.tippen({ stats: ["sensor.test_pv_a"] }), f.tippen({ stats: [] })], [{ planes: [{ stat: "sensor.test_pv_b", name: "Zähler <b>" }] }, { planes: [{ stat: "sensor.test_pv_b", name: "West" }] }, { planes: [{ stat: "sensor.test_pv_b", name: "West" }, F3[0]] }, { planes: [F3[0]] }, {}]); }
  { // Zeichen für Zeichen, wie das Zahlenfeld von Home Assistant: „1.“ ist noch keine Zahl; kommt ein anderer Wert zurück, als dasteht, ersetzt er das Getippte
    const feld = (f, name) => { let steht = f.e._form()[name] == null ? "" : String(f.e._form()[name]); return { leeren: () => { steht = ""; }, tippe: (s) => { for (const z of s) { const alt = f.e._form()[name]; steht += z; const x = steht === "" || steht.endsWith(".") ? undefined : Number(steht); if (x !== alt) f.tippen({ [name]: x }); const w = f.e._form()[name]; f.e.setConfig({ ...f.e._c }); if (w !== alt && w !== x) steht = w == null ? "" : String(w); } return steht; } }; };
    const folge = (cfg, name, ...l) => { const f = form(cfg), z = feld(f, name); return l.map((s) => { z.leeren(); const steht = z.tippe(s), c = f.e._c; return [steht, /^p0/.test(name) ? (c.planes || [{}])[0].kwp : c[name]]; }); };
    gleich("Heller Tag: 2, dann 1.2 (die 1 ist unterwegs der Standardwert)", folge({}, "bright_kwh", "2", "1.2", "1", "1.05"), [["2", 2], ["1.2", 1.2], ["1", undefined], ["1.05", 1.05]]);
    gleich("Auffällig: 55, dann 60 (Standard) bleibt im Feld stehen, kommt aber nicht ins YAML", folge({}, "warn_percent", "55", "60", "45"), [["55", 55], ["60", undefined], ["45", 45]]);
    gleich("kWp: 9.6, dann 0.8 mit der Null davor; 0 allein zählt nicht", folge({}, "p0_kwp", "9.6", "0.8", "0"), [["9.6", 9.6], ["0.8", 0.8], ["0", undefined]]);
    const f = form({ bright_kwh: 2 }); f.tippen({ bright_kwh: 1 }); const eigen = f.e._form().bright_kwh; f.e.setConfig({ ...f.e._c }); const echo = f.e._form().bright_kwh; f.e.setConfig({ ...f.e._c, title: "von außen" });
    gleich("gemerkt bis zur nächsten Änderung von außen", [eigen, echo, f.e._form().bright_kwh], [1, 1, undefined]);
    const g = form({ planes: [F3[0], F3[1]] }); g.tippen({ p1_kwp: 0 }); const null0 = g.e._form().p1_kwp; g.tippen({ stats: ["sensor.test_pv_a"] }); g.tippen({ stats: ["sensor.test_pv_a", "sensor.test_pv_b"] }); gleich("entfernte Fläche: Getipptes ist vergessen", [null0, g.e._form().p1_kwp], [0, undefined]); }
  { const f = form({ radiation: "sensor.test_g", radiation_alt: "sensor.test_g", planes: [{ stat: "sensor.test_z" }] }); f.e._h.states = { "sensor.test_g": strahl("G", { state_class: undefined }), "sensor.test_z": { state: "1", attributes: { friendly_name: "Z" } } };
    gleich("Hilfe sagt, wenn state_class fehlt", ["radiation", "alt", "stats"].map(f.hilfe), ["G braucht state_class: measurement, sonst legt Home Assistant keine Langzeit-Statistik an.", "G braucht state_class: measurement, sonst legt Home Assistant keine Langzeit-Statistik an.", "Leer = die Quellen unter „PV-Module“ im Energie-Dashboard, höchstens 6 · Z braucht state_class: total_increasing, sonst legt Home Assistant keine Langzeit-Statistik an."]);
    f.e._h.states = ZUST; gleich("sonst die gewöhnliche Hilfe", [f.hilfe("radiation"), f.hilfe("alt")], [undefined, X.PVE_T.de["ed.alt_h"]]); }
  { const f = form({ planes: [{ stat: "sensor.test_pv_a", kwp: 5 }] }); const a = f.tippen({ p0_since: "2025-0" }); gleich("halbes Datum: nicht gemeldet, Formular zeigt es weiter und erklärt", [a, f.gemeldet(), f.e._form().p0_since, f.hilfe("p0_since")], [{ planes: [{ stat: "sensor.test_pv_a", kwp: 5 }] }, 0, "2025-0", X.PVE_T.de["ed.since_bad"]]);
    gleich("unmögliches Datum auch nicht, ganzes Datum schon, leeren entfernt", [f.tippen({ p0_since: "2025-02-30" }).planes[0].since, f.tippen({ p0_since: "2025-04-01" }).planes[0].since, f.hilfe("p0_since"), f.tippen({ p0_since: "" }).planes], [undefined, "2025-04-01", X.PVE_T.de["ed.since_h"], [{ stat: "sensor.test_pv_a", kwp: 5 }]]); }
  { const c = { radiation: "sensor.test_strahlung", check: "sensor.test_pruefung", notes: ["eins"], debug_now: JETZT, eigenes: { a: 1 }, planes: [{ stat: "sensor.test_pv_a", kwp: 5, farbe: "rot", since: "2025-04-01T00:00:00.000Z" }] }, f = form(c);
    gleich("unbekannte Einstellungen bleiben, auch je Fläche", [f.e._form().p0_since, f.tippen({ title: "Sonne", p0_kwp: 6 })], ["2025-04-01", { ...c, planes: [{ ...c.planes[0], kwp: 6 }], title: "Sonne" }]);
    gleich("Standardwerte kommen nicht ins YAML, andere schon", [f.tippen({ bright_kwh: 1.5, warn_percent: 50, language: "en" }), f.tippen({ bright_kwh: 1, warn_percent: 60, language: "auto", title: "" })].map((x) => [x.bright_kwh, x.warn_percent, x.language, x.title]), [[1.5, 50, "en", "Sonne"], [undefined, undefined, undefined, undefined]]); }
  { const f = form({ radiation_alt: "sensor.test_dach" }); gleich("zweite Quelle als Text: Name dazu, leeren entfernt", [f.felder().includes("alt_name"), f.tippen({ alt_name: "Dach" }), f.tippen({ alt: undefined })], [true, { radiation_alt: { entity: "sensor.test_dach", name: "Dach" } }, {}]); }
  { const e = new X.PvErtragEditor(); e._draw = () => {}; e.setConfig({}); e.hass = ha({ states: {} }); await new Promise((r) => setTimeout(r, 5)); gleich("Formular lädt auch ohne Energie-Einstellungen", [J(e._prefs), e._schema().length, e._hilfe({ name: "radiation" }), e._hilfe({ name: "stats" }).endsWith(X.PVE_T.de["ed.none"])], ["{}", 3, X.PVE_T.de["ed.none"], true]); }
  { const e = new X.PvErtragEditor(); e._draw = () => {}; let f = ""; try { e.setConfig({ language: "en", planes: [{ stat: "a", since: "kaputt", kwp: -3 }] }); e._h = { states: {} }; e._prefs = {}; f = e._form().p0_since; } catch (x) { f = x.message; } gleich("falsche Werte lassen sich im Formular berichtigen", f, "kaputt"); }
  gleich("jedes Feld hat einen Namen, in beiden Sprachen", ["de", "en"].flatMap((l) => { const f = form({ radiation_alt: "sensor.test_dach" }, { lang: l }); return f.felder().filter((n) => !X.PVE_T[l][`ed.${n.replace(/^p\d+_/, "")}`] || /^ed\./.test(f.name(n)) || /^ed\./.test(f.hilfe(n) || "")); }), []);
}
// ---- 15) Verträgt sich mit allem anderen ----
{
  // Kästen mit freiem Text: Ohne minmax(0, …) macht eine lange Entitäts-ID den ganzen Absatz breiter als das Handy
  const css = QUELLTEXT.slice(QUELLTEXT.indexOf("const PVE_CSS"), QUELLTEXT.indexOf("/* ---------- Formular")), regel = (k) => [...css.matchAll(/([^{}]+)\{([^{}]*)\}/g)].filter((m) => m[1].replace(/\/\*[\s\S]*?\*\//g, "").split(",").some((x) => x.trim() === k)).map((m) => m[2]).join(";");
  gleich("lange Entitäts-ID bricht um", [".msg", ".hint", ".fn", ".exp ul"].filter((k) => !/grid-template-columns: minmax\(0, 1fr\)/.test(regel(k)) || !/overflow-wrap: anywhere/.test(regel(k))), []);
  check("Achsenzahlen brechen nie um (der Dialog von Home Assistant 2024.11 sperrt die Buchstaben)", /white-space: nowrap/.test(regel(".yl")) && !/[^-]width:/.test(regel(".yl")), regel(".yl"));
  gleich("angemeldet sind nur Karte und Formular", [...reg.keys()], ["pv-ertrag-card", "pv-ertrag-card-editor"]);
  gleich("keine neuen Globalen außer customCards", neueGlobale, ["customCards"]);
  const [k] = globalThis.customCards; gleich("Eintrag in der Kartenauswahl in der Sprache des Nutzers", [k.type, k.name, k.documentationURL], ["pv-ertrag-card", "PV yield vs. irradiance", "https://github.com/jdeixi/ha-byd-hvs-hvm-manager#readme"]);
  await import(pathToFileURL(DATEI) + "?2"); gleich("zweimal geladen: kein Fehler, kein zweiter Eintrag", globalThis.customCards.length, 1);
  check("liest nur: kein Dienstaufruf, kein Schreibzugriff, kein Uhrzeit- oder Datumsfeld", !/callService|callApi|sendMessage|save_prefs|<input|selector: \{ (date|time|datetime)\b/.test(QUELLTEXT) && J([...new Set([...QUELLTEXT.matchAll(/callWS\(\{ type: "([^"]+)"/g)].map((m) => m[1]))].sort()) === J(["energy/get_prefs", "recorder/statistics_during_period"]));
}
Object.assign(console, { info, warn });
console.log(`${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
