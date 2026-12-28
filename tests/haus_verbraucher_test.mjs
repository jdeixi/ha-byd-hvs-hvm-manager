// Karte „Wohin geht der Strom?“ ohne Browser: Rechnen, Texte, Automatik ohne Einstellungen, Formular.
//   node tests/haus_verbraucher_test.mjs   (mit -v alle Zeilen; unabhängig von der Zeitzone des Rechners)
// Nur erfundene Geräte und Werte; die Erwartungen sind von Hand gerechnet.
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const K = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "karten");
const X = (globalThis.__KARTEN_TEST = {});
globalThis.HTMLElement = class { attachShadow() {} append() {} dispatchEvent(e) { this.gemeldet = e; } };
globalThis.window = globalThis;
const reg = new Map();
globalThis.customElements = { get: (n) => reg.get(n), define: (n, c) => reg.set(n, c), whenDefined: () => new Promise(() => {}) };
globalThis.document = { createElement: (n) => ({ localName: n, on: {}, addEventListener(e, f) { this.on[e] = f; } }) };
const info = console.info, warn = console.warn; console.info = () => {};
await import(pathToFileURL(path.join(K, "haus-verbraucher-card.js")));
console.info = info;

let ok = 0, fail = 0;
const J = JSON.stringify;
const check = (n, c, i = "") => { c ? ok++ : fail++; if (!c || process.argv.includes("-v")) console.log(`${c ? "✓" : "✗"} ${n}${c ? "" : "  " + (typeof i === "string" ? i : J(i))}`); };
const gleich = (n, a, b) => check(n, J(a) === J(b), `${J(a)} statt ${J(b)}`);
const nahe = (n, a, b, e = 1e-6) => check(n, a != null && Math.abs(a - b) < e, `${a} statt ${b}`);
const wirft = (f) => { try { f(); return ""; } catch (e) { return e.message; } };
const glatt = (s) => String(s).replace(/[\u00a0\u202f]/g, " ");
const { VB_T, vbSprache, vbText, vbAnzeige, vbKwh, vbWatt, vbPct, vbGeld, vbJeKwh, vbMonat, vbTag, vbKey, vbMonthStart, vbPeriod, vbSources, vbPreisQuelle, vbPreisWert, vbDevices, vbClean, vbMerge, vbOldest, vbEntry, vbHouse, vbRank, vbSeries, vbCompare, vbCompareText, vbSentence, HausVerbraucherCard, HausVerbraucherEditor } = X;

// ---- Bausteine ----
const TZ = "Europe/Berlin", STD = 36e5, k = (y, m) => y * 12 + m - 1, ms = (s) => Date.parse(s);
// Mitternacht in Ortszeit des Tages d im Monat m
const tag = (y, m, d, tz = TZ) => { const a = vbMonthStart(k(y, m), tz), want = Date.UTC(y, m - 1, d); let t = a + (d - 1) * 864e5; for (const h of [0, STD, -STD]) { const p = new Intl.DateTimeFormat("en-CA", { timeZone: tz, year: "numeric", month: "numeric", day: "numeric", hour: "numeric", hourCycle: "h23" }).formatToParts(t + h).reduce((o, x) => ({ ...o, [x.type]: +x.value }), {}); if (p.hour === 0 && Date.UTC(p.year, p.month - 1, p.day) === want) return t + h; } throw new Error("tag"); };
const tage = (y, m) => new Date(Date.UTC(y, m, 0)).getUTCDate();
const reihe = (y1, m1, d1, y2, m2, d2, f) => { const o = []; for (let q = k(y1, m1); q <= k(y2, m2); q++) { const y = Math.floor(q / 12), m = (q % 12) + 1; for (let d = q === k(y1, m1) ? d1 : 1; d <= (q === k(y2, m2) ? d2 : tage(y, m)); d++) o.push({ start: tag(y, m, d), change: typeof f === "function" ? f(y, m, d) : f }); } return o; };
const O = (l = "de", x = {}) => ({ ...vbAnzeige({ locale: { language: l }, config: { country: "AT", currency: "EUR", ...x } }, {}) });
gleich("Rundungsrest unter null: kein „−0 kWh“, echte Werte unverändert", [-1e-15, -0.04, 0, 0.05, 7.9, -0.3].map((v) => glatt(vbKwh(v, O()))), ["0 kWh", "0 kWh", "0 kWh", "0,1 kWh", "7,9 kWh", "−0,3 kWh"]);

// ---- 1) Zeit: Monate in Ortszeit, Zeitumstellung, laufender Zeitraum ----
gleich("Monatsanfang in Ortszeit (Winter, Sommer, New York)", [vbMonthStart(k(2026, 12), TZ), vbMonthStart(k(2026, 7), TZ), vbMonthStart(k(2026, 12), "America/New_York")], [ms("2026-11-30T23:00:00Z"), ms("2026-06-30T22:00:00Z"), ms("2026-12-01T05:00:00Z")]);
gleich("Monat eines Zeitpunkts kurz vor und nach Mitternacht", [vbKey(ms("2026-11-30T22:59:00Z"), TZ), vbKey(ms("2026-11-30T23:00:00Z"), TZ)], [k(2026, 11), k(2026, 12)]);
gleich("Zeitumstellung: März 743, Oktober 745, Februar 672 Stunden", [3, 10, 2].map((m) => vbPeriod(k(2026, m), "month", TZ, ms("2027-01-05T00:00:00Z")).hours), [743, 745, 672]);
{ const P = vbPeriod(k(2026, 12), "month", TZ, ms("2026-12-10T14:20:00+01:00")); gleich("Laufender Monat: bis zur letzten vollen Stunde", [P.running, P.hours], [true, 9 * 24 + 14]); }
{ const P = vbPeriod(k(2026, 12), "year", TZ, ms("2026-12-10T14:20:00+01:00"), k(2026, 10)); gleich("Jahr beginnt frühestens beim ältesten Monat", [P.a, P.z, P.hours], [k(2026, 10), k(2027, 1), 745 + 720 + 230]); }
gleich("Jahr ganz: 8760 Stunden", vbPeriod(k(2025, 5), "year", TZ, ms("2026-12-10T00:00:00Z"), k(2025, 1)).hours, 8760);

// ---- 2) Bereinigen, Lücken, Zählerrücksprung ----
{
  const c = vbClean([{ start: tag(2026, 11, 2), change: 3 }, { start: tag(2026, 11, 1), change: -0.004 }, { start: tag(2026, 11, 3), change: -812 }, { start: tag(2026, 11, 4), change: 151 }, { start: tag(2026, 11, 5), change: null }, { start: "murks", change: 1 }], 150);
  gleich("Rücksprung und zu hoher Tag zählen 0 und werden gemerkt, Rundung nicht; ohne Änderung kein Wert", [c.rows.map((r) => r[1]), c.bad.map((b) => b.v)], [[0, 3, 0, 0], [-812, 151]]);
  gleich("Ohne Obergrenze bleibt der hohe Tag", vbClean([{ start: 1, change: 400 }], 0).rows, [[1, 400]]);
}
{ const a = tag(2026, 11, 1), b = tag(2026, 11, 2), c = tag(2026, 11, 3), raw = { x: [{ start: a, change: 1 }, { start: b, change: 2 }, { start: c, change: 3 }] }; vbMerge(raw, { x: [{ start: new Date(b).toISOString(), change: 9 }] }, ["x"], b, c); gleich("Nachladen ersetzt nur das Fenster", raw.x.map((r) => r.change), [1, 9, 3]); vbMerge(raw, {}, ["x"], b, c); gleich("Nachladen ohne Werte: Tage des Fensters fallen weg", raw.x.map((r) => r.change), [1, 3]); }
gleich("Ältester Monat: aus den Daten, gedeckelt, ohne Daten", [vbOldest({ a: [{ start: tag(2026, 9, 1) }], b: [{ start: tag(2026, 8, 1) }] }, ["a", "b"], TZ, k(2026, 12)), vbOldest({ a: [{ start: tag(2020, 1, 1) }] }, ["a"], TZ, k(2026, 12)), vbOldest({}, ["a"], TZ, k(2026, 12))], [{ kMin: k(2026, 8), kData: k(2026, 8) }, { kMin: k(2024, 12), kData: k(2024, 1) }, { kMin: k(2026, 12), kData: k(2026, 12) }]);
const NOW = ms("2026-12-10T14:20:00+01:00"), NOV = vbPeriod(k(2026, 11), "month", TZ, NOW), DEZ = vbPeriod(k(2026, 12), "month", TZ, NOW);
{
  const C = { voll: vbClean(reihe(2026, 11, 1, 2026, 11, 30, 2.4), 150), spaet: vbClean(reihe(2026, 11, 20, 2026, 11, 30, (y, m, d) => (d === 20 ? 0.5 : 1.2)), 150), luecke: vbClean(reihe(2026, 11, 1, 2026, 11, 30, 1).filter((r, i) => i < 5 || i > 14), 150), neu: vbClean([{ start: tag(2026, 11, 30), change: 1 }], 150) };
  const v = vbEntry(["voll"], C, NOV), s = vbEntry(["spaet"], C, NOV), l = vbEntry(["luecke"], C, NOV), n = vbEntry(["neu"], C, NOV);
  nahe("Durchschnittsleistung: 72 kWh in 720 h = 100 W", v.watt, 100); nahe("Ganzer Monat: 72 kWh", v.kwh, 72);
  nahe("Beginn im Monat: Summe mit angebrochenem Tag", s.kwh, 12.5); nahe("Beginn im Monat: Leistung ab dem zweiten Tag (12 kWh in 240 h)", s.watt, 50); gleich("Beginn im Monat: seit 20.11.", vbTag(s.since, TZ, O()), "20.11.");
  gleich("Lücke: nur die Tage mit Werten, kein Beginn", [l.kwh, l.n, l.since], [20, 20, null]);
  gleich("Nur ein Tag: keine Leistung", [n.kwh, n.watt], [1, null]);
}

// ---- 3) Hausverbrauch, alte und neue Energie-Einstellungen ----
const grid = { alt: { type: "grid", flow_from: [{ stat_energy_from: "sensor.test_bezug" }], flow_to: [{ stat_energy_to: "sensor.test_einspeisung" }], cost_adjustment_day: 0 }, neu: { type: "grid", stat_energy_from: "sensor.test_bezug", stat_energy_to: "sensor.test_einspeisung" } };
const rest = [{ type: "solar", stat_energy_from: "sensor.test_pv" }, { type: "battery", stat_energy_from: "sensor.test_akku_raus", stat_energy_to: "sensor.test_akku_rein" }, { type: "gas", stat_energy_from: "sensor.test_gas" }];
const SRC = { pv: ["sensor.test_pv"], imp: ["sensor.test_bezug"], exp: ["sensor.test_einspeisung"], dis: ["sensor.test_akku_raus"], chg: ["sensor.test_akku_rein"], home: [], ids: ["sensor.test_pv", "sensor.test_bezug", "sensor.test_einspeisung", "sensor.test_akku_raus", "sensor.test_akku_rein"] };
gleich("Zähler aus alten und neuen Einstellungen gleich, Gas zählt nicht", [vbSources({ energy_sources: [grid.alt, ...rest] }), vbSources({ energy_sources: [grid.neu, ...rest] })], [SRC, SRC]);
gleich("Zähler: ohne Einstellungen leer", vbSources(null).ids, []);
{ // Akku je Richtung (ab HA 2026.12), vom Akku aus benannt; Zähler für das ganze Haus
  const je = { type: "battery", stat_energy_from_grid: "sensor.test_netz_akku", stat_energy_from_solar: "sensor.test_pv_akku", stat_energy_to_home: "sensor.test_akku_haus", stat_energy_to_grid: "sensor.test_akku_netz" }, s = vbSources({ energy_sources: [grid.neu, je] });
  gleich("Akku je Richtung: vom Netz und von der PV lädt, ins Haus und ins Netz entlädt", [s.chg, s.dis, s.ids.length], [["sensor.test_netz_akku", "sensor.test_pv_akku"], ["sensor.test_akku_haus", "sensor.test_akku_netz"], 6]);
  gleich("Akku je Richtung: fehlende Richtungen", [vbSources({ energy_sources: [{ type: "battery", stat_energy_from_grid: "a", stat_energy_to_home: "b" }] })].map((x) => [x.chg, x.dis]), [[["a"], ["b"]]]);
  const C = Object.fromEntries([["sensor.test_bezug", 12], ["sensor.test_einspeisung", 0.5], ["sensor.test_netz_akku", 2.4], ["sensor.test_pv_akku", 1], ["sensor.test_akku_haus", 7.2], ["sensor.test_akku_netz", 0.3]].map(([id, x]) => [id, vbClean(reihe(2026, 11, 1, 2026, 11, 30, x), 0)]));
  nahe("Haus mit Akku je Richtung: 12 + 7,2 + 0,3 − 0,5 − 2,4 − 1 = 15,6 kWh je Tag, 468 im November", vbHouse(s, C, NOV).kwh, 468);
  const home = { type: "home", stat_energy_to: "sensor.test_haus" }, h = vbSources({ energy_sources: [home, rest[1]] }), H = { "sensor.test_haus": vbClean(reihe(2026, 11, 1, 2026, 11, 30, 9)), "sensor.test_akku_raus": vbClean(reihe(2026, 11, 1, 2026, 11, 30, 2)) };
  gleich("Zähler für das ganze Haus gilt ohne Netz und PV, ohne den Akku dazuzurechnen", [h.home, vbHouse(h, H, NOV).kwh], [["sensor.test_haus"], 270]);
  gleich("Zähler für das ganze Haus: mit Netz oder PV bleibt es bei der Rechnung", [vbSources({ energy_sources: [home, grid.alt] }), vbSources({ energy_sources: [rest[0], home] })].map((x) => [x.home, x.ids.includes("sensor.test_haus")]), [[[], false], [[], false]]);
}
{
  const w = { "sensor.test_bezug": 6, "sensor.test_einspeisung": 1, "sensor.test_pv": 4, "sensor.test_akku_raus": 2, "sensor.test_akku_rein": 2.5 }, C = Object.fromEntries(Object.entries(w).map(([id, x]) => [id, vbClean(reihe(2026, 11, 1, 2026, 11, 30, x), 0)]));
  nahe("Haus = 4 + 6 + 2 − 1 − 2,5 = 8,5 kWh je Tag, 255 im November", vbHouse(SRC, C, NOV).kwh, 255);
  gleich("Haus unbekannt ohne Werte, nie negativ", [vbHouse(SRC, {}, NOV).kwh, vbHouse(SRC, { "sensor.test_bezug": vbClean([{ start: tag(2026, 11, 1), change: 1 }]), "sensor.test_einspeisung": vbClean([{ start: tag(2026, 11, 1), change: 5 }]) }, NOV).kwh], [null, 0]);
}

// ---- 4) Preis ----
gleich("Preis: eigene Angaben gehen vor", [{ price: 0.25 }, { price: "0,25" }, { price: "sensor.test_preis" }, { price_entity: "sensor.test_preis" }, { price: 0.3, price_entity: "sensor.test_preis" }, { price: "" }].map((c) => vbPreisQuelle(c, null)), [{ wert: 0.25, eigen: true }, { wert: 0.25, eigen: true }, { entity: "sensor.test_preis", eigen: true }, { entity: "sensor.test_preis", eigen: true }, { wert: 0.3, eigen: true }, null]);
{
  const p = (g) => vbPreisQuelle({}, { energy_sources: [{ type: "solar", stat_energy_from: "a" }, g] });
  gleich("Preis aus den Energie-Einstellungen, alte und neue Form", [p({ type: "grid", flow_from: [{ stat_energy_from: "a", entity_energy_price: null, number_energy_price: 0.31 }] }), p({ type: "grid", flow_from: [{ stat_energy_from: "a", entity_energy_price: "sensor.test_preis", number_energy_price: null }] }), p({ type: "grid", stat_energy_from: "a", number_energy_price: 0 }), p({ type: "grid", stat_energy_from: "a", entity_energy_price: "sensor.test_preis" }), p({ type: "grid", flow_from: [{ stat_energy_from: "a" }, { stat_energy_from: "b", number_energy_price: 0.2 }] }), p(grid.neu)], [{ wert: 0.31 }, { entity: "sensor.test_preis" }, { wert: 0 }, { entity: "sensor.test_preis" }, { wert: 0.2 }, null]);
  const w = (state, unit_of_measurement) => { const x = vbPreisWert({ state, attributes: { unit_of_measurement } }); return x == null ? null : +x.toFixed(6); };
  gleich("Einheit des Preises: €/kWh, ct/kWh, EUR/MWh, €/Wh, p/kWh, Cent, ohne", [w("0.25", "€/kWh"), w("25", "ct/kWh"), w("250", "EUR/MWh"), w("0.00025", "€/Wh"), w("24.5", "p/kWh"), w("25", "Cent pro kWh"), w("0.25"), w("4.1", "CZK/kWh")], [0.25, 0.25, 0.25, 0.25, 0.245, 0.25, 0.25, 4.1]);
  gleich("Preis ohne Wert", [w("unavailable", "€/kWh"), w("unknown"), w(""), vbPreisWert(undefined)], [null, null, null, null]);
}

// ---- 5) Geräte: ergänzen, unterordnen, ausblenden ----
const nameOf = (id) => ({ "sensor.test_boiler": "Boiler", "sensor.test_kuehl": "Kühlschrank" })[id] || "";
{
  const P = { device_consumption: [{ stat_consumption: "sensor.test_boiler" }, { stat_consumption: "sensor.test_kuehl", name: "Kühler", included_in_stat: "sensor.test_boiler" }, { stat_consumption: "sensor.test_tv", name: "TV" }, { stat_consumption: "sensor.test_tv", name: "doppelt" }, null] };
  gleich("Geräte aus den Energie-Einstellungen", vbDevices(P, {}, nameOf), [{ id: "sensor.test_boiler", name: "Boiler", parent: null, group: "" }, { id: "sensor.test_kuehl", name: "Kühler", parent: "sensor.test_boiler", group: "" }, { id: "sensor.test_tv", name: "TV", parent: null, group: "" }]);
  const d = vbDevices(P, { extra: ["sensor.test_neu", { stat: "sensor.test_kuehl", part_of: "", group: "Küche" }, { entity: "sensor.test_box", name: "Box", part_of: "tv", group: "egal" }, {}, null], hide: ["BOILER"] }, nameOf);
  gleich("extra ergänzt, löst und ordnet unter; hide nach Name ohne Groß/Klein", d, [{ id: "sensor.test_kuehl", name: "Kühler", parent: null, group: "Küche" }, { id: "sensor.test_tv", name: "TV", parent: null, group: "" }, { id: "sensor.test_neu", name: "sensor.test_neu", parent: null, group: "" }, { id: "sensor.test_box", name: "Box", parent: "sensor.test_tv", group: "" }]);
  const e = vbDevices(null, { extra: [{ stat: "a", part_of: "b" }, { stat: "b", part_of: "c" }, { stat: "c" }, { stat: "x", part_of: "y" }, { stat: "y", part_of: "x" }] });
  gleich("Oberstes Elterngerät; ein Kreis ergibt keines", e.map((x) => x.parent), ["c", "c", null, null, null]);
}

// ---- 6) Rangliste, Gruppen, Überschneidung, Reihen, Vergleich ----
{
  const C = Object.fromEntries([["a", 3], ["b", 1], ["kind", 0.5], ["c", 1], ["d", 0]].map(([id, x]) => [id, vbClean(reihe(2026, 11, 1, 2026, 11, 30, x), 150)]));
  const dev = [{ id: "a", name: "A" }, { id: "kind", name: "Kind", parent: "a" }, { id: "b", name: "B", group: "G" }, { id: "c", name: "C", group: "G" }, { id: "d", name: "D" }, { id: "weg", name: "Weg", parent: "ohne" }, { id: "ohne", name: "Ohne" }].map((d) => ({ parent: null, group: "", ...d }));
  const R = vbRank(dev, C, NOV, 200, 0.25, "de");
  gleich("Rangliste: Reihenfolge, Gruppe summiert, Kinder zählen nicht extra", [R.rows.map((r) => [r.name, r.kwh]), R.sum, R.rows[0].kids.map((x) => x.name)], [[["A", 90], ["G", 60], ["D", 0], ["Ohne", 0], ["Weg", 0]], 150, ["Kind"]]);
  gleich("Rest, Kosten, Anteil", [R.rest.kwh, R.rest.cost, R.rows[0].cost, R.rows[0].share, R.measured, R.over], [50, 12.5, 22.5, 0.45, 0.75, 0]);
  nahe("Rest als Leistung: 50 kWh in 720 h", R.rest.watt, 69.444444, 1e-5);
  const U = vbRank(dev, C, NOV, 120, null); gleich("Überschneidung: 30 kWh zu viel, kein Rest, keine Kosten", [U.over, U.rest, U.rows[0].cost], [30, null, null]);
  const N = vbRank(dev, C, NOV, null, 0.25); gleich("Haus unbekannt: kein Anteil, kein Rest", [N.house, N.rest, N.rows[0].share, N.measured], [null, null, null, null]);
  gleich("Preis 0 ergibt Kosten 0", vbRank(dev, C, NOV, 200, 0).rows[0].cost, 0);
}
{ // Hauszähler beginnt erst im Zeitraum (24.11.: 7 Tage × 9 kWh = 63)
  const src = vbSources({ energy_sources: [{ type: "grid", stat_energy_from: "z" }, { type: "solar", stat_energy_from: "p" }] }), z = vbClean(reihe(2026, 11, 24, 2026, 12, 10, 9)), p = vbClean(reihe(2026, 11, 1, 2026, 12, 10, 1)), dev = ["a", "b"].map((id) => ({ id, name: id.toUpperCase(), parent: null, group: "" }));
  const lauf = (C, P) => { const H = vbHouse(src, C, P), R = vbRank(dev, C, P, H.kwh, null, "de", H.since); return { H, R, s: Object.values(vbSentence(R, P, O())).map(glatt) }; };
  const x = lauf({ z, a: vbClean(reihe(2026, 8, 5, 2026, 12, 10, 3)), b: vbClean(reihe(2026, 8, 5, 2026, 12, 10, 2)) }, NOV);
  gleich("Haus später als die Geräte: kein Anteil, kein Rest, keine Überschneidung", [x.H.kwh, x.H.since, x.R.house, x.R.over, x.R.rest, x.R.rows[0].share, x.R.measured], [63, tag(2026, 11, 24), null, 0, null, null, null]);
  gleich("Haus später als die Geräte: der Satz", x.s, ["Im November 150 kWh einzeln gemessen", "Der Hausverbrauch ist erst seit 24.11. gemessen. Größter Verbraucher: A mit 90,0 kWh."]);
  const y = lauf({ z, a: vbClean(reihe(2026, 11, 24, 2026, 12, 10, 3)), b: vbClean(reihe(2026, 11, 26, 2026, 12, 10, 2)) }, NOV);
  gleich("Alles neu: Anteil und Rest bleiben, Rest als Leistung ab dem ersten Tag (32 kWh in 168 h)", [y.R.house, y.R.rows[0].kwh, Math.round(y.R.rest.watt), y.s[1].endsWith("Der Hausverbrauch ist erst seit 24.11. gemessen.")], [63, 21, 190, true]);
  const jahr = (m, d, ab) => { const r = vbClean(reihe(2026, m, d, 2026, 12, 10, 3)), P = vbPeriod(k(2026, 12), "year", TZ, NOW, ab), q = lauf({ z: r, a: r, b: vbClean([]) }, P); return [q.H.since, /erst seit [\d.]+ gemessen/.test(q.s[1])]; };
  gleich("Jahr: der Satz fehlt nur, wenn der erste Monat schon oben steht („2026 ab August“); im Jänner steht dort nichts", [jahr(8, 5, k(2026, 8)), jahr(8, 5, k(2026, 6)), jahr(1, 15, k(2026, 1)), jahr(1, 15, k(2025, 12))],
    [[tag(2026, 8, 5), false], [tag(2026, 8, 5), true], [tag(2026, 1, 15), true], [tag(2026, 1, 15), true]]);
  const w = lauf({ z, a: vbClean(reihe(2026, 11, 23, 2026, 12, 10, (j, m, d) => (d === 23 ? 0.2 : 8.9))), b: vbClean([]) }, NOV);
  gleich("Wenige Prozent vorher fallen nicht auf und machen keine Überschneidung", [w.R.house, w.R.over, +w.R.rest.kwh.toFixed(6), w.R.measured < 1], [63, 0, 0.7, true]);
  gleich("PV von Anfang an zählt erst mit dem Netz; ohne Werte vom Netz ist das Haus nicht bekannt", [lauf({ z, p }, NOV).H.kwh, lauf({ z, p }, vbPeriod(k(2026, 10), "month", TZ, NOW)).H.kwh, lauf({ p }, NOV).H.kwh], [70, null, null]);
  gleich("Neue PV mitten im Monat macht das Haus nicht unvollständig", [lauf({ z: vbClean(reihe(2026, 10, 1, 2026, 12, 10, 9)), p: z }, NOV).H].map((h) => [h.since, h.kwh]), [[null, 333]]);
}
{
  const C = { a: vbClean([...reihe(2026, 10, 1, 2026, 10, 31, 2), ...reihe(2026, 11, 1, 2026, 11, 30, 3), { start: tag(2026, 12, 1), change: -9 }]) };
  gleich("Monatsreihe mit Fehler, ohne Werte, in der Zukunft", vbSeries(["a"], C, k(2026, 9), k(2027, 1), TZ, NOW).map((x) => [x.kwh, x.n, x.bad, x.future]), [[0, 0, false, false], [62, 31, false, false], [90, 30, false, false], [0, 1, true, false], [0, 0, false, true]]);
  const x = vbCompare(vbEntry(["a"], C, NOV), vbEntry(["a"], C, vbPeriod(k(2026, 10), "month", TZ, NOW)));
  nahe("Vergleich je Tag: 3 gegen 62 kWh in 745 h", x.b, (62 / 745) * 24); nahe("Vergleich in Prozent", x.pct, (3 / ((62 / 745) * 24) - 1) * 100);
  gleich("Vergleich: ohne Werte, ohne Vormonat, Vormonat null", [vbCompare({ n: 0 }, {}), vbCompare({ n: 1, watt: 5 }, { n: 0 }), vbCompare({ n: 1, watt: 5 }, { n: 1, watt: 0 }).zero], [null, { none: true }, true]);
  const t = (l) => [x, { pct: 0.2, a: 3, b: 2.99 }, { none: true }, { zero: true }, null].map((y) => glatt(vbCompareText(y, vbMonat(9, O(l)), O(l))));
  gleich("Vergleich als Satz, deutsch", t("de"), ["Je Tag +50 % gegenüber Oktober (3,00 statt 2,00 kWh).", "Je Tag gleich viel wie im Oktober (3,00 kWh).", "Im Oktober noch nicht gemessen.", "Im Oktober kein Verbrauch.", ""]);
  gleich("Vergleich als Satz, englisch", t("en"), ["Per day +50% compared with October (3.00 instead of 2.00 kWh).", "Per day the same as in October (3.00 kWh).", "Not measured yet in October.", "No usage in October.", ""]);
}

// ---- 7) Texte, Zahlen, Geld, Datum ----
gleich("Deutsch und Englisch haben dieselben Schlüssel", Object.keys(VB_T.de).sort(), Object.keys(VB_T.en).sort());
gleich("Gleiche Platzhalter in beiden Sprachen", Object.keys(VB_T.de).filter((x) => { const p = (s) => [...new Set(s.match(/\{\w+\}/g) || [])].sort().join(); return p(VB_T.de[x]) !== p(VB_T.en[x]); }), []);
check("Keine leeren Texte, kein Ausrufezeichen", Object.values(VB_T).every((D) => Object.values(D).flatMap((t) => (typeof t === "string" ? t : Object.values(t))).every((t) => t.trim() && !t.includes("!"))));
gleich("Sprache", [[{ locale: { language: "de" } }], [{ language: "sv" }], [{ language: "de" }, { language: "en" }], [{ language: "en" }, { language: "auto" }], [{ language: "de" }, { language: "auto" }], [{ language: "en" }, { language: "qps" }]].map((a) => vbSprache(...a)), ["de", "en", "en", "en", "de", "qps"]);
gleich("Zahlen deutsch wie bisher", [vbKwh(1234.56, O()), vbKwh(12.34, O()), vbKwh(0, O()), vbWatt(9.94, O()), vbWatt(312.4, O()), vbPct(0.434, O()), vbPct(0.021, O()), vbKwh(null, O())].map(glatt), ["1.235 kWh", "12,3 kWh", "0 kWh", "9,9 W", "312 W", "43 %", "2,1 %", "–"]);
gleich("Zahlen englisch", [vbKwh(1234.56, O("en")), vbPct(0.434, O("en"))].map(glatt), ["1,235 kWh", "43%"]);
gleich("Geld: Euro, Pfund, Franken, unbekannte Währung", [vbGeld(12.34, O()), vbGeld(1234.5, O("en", { currency: "GBP" })), vbGeld(3, O("de", { currency: "CHF" })), vbGeld(3, O("en", { currency: "XX" }))].map(glatt), ["12,34 €", "£1,234.50", "3,00 CHF", "3.00 XX"]);
gleich("Preis je kWh", [vbJeKwh(0.2788, O()), vbJeKwh(0.2788, O("en")), vbJeKwh(0.2788, O("en", { currency: "USD" })), vbJeKwh(4.1, O("en", { currency: "CZK" }))].map(glatt), ["27,88 ct", "27.88 ct", "$0.2788", "CZK 4.10"]);
{ const m = (o, s) => [0, 2, 5, 8, 11].map((i) => vbMonat(i, o, s)); gleich("Monate: Österreich, Deutschland, Englisch", [m(O()), m(O("de", { country: "DE" }))[0], m(O(), true), m(O("en"), true).slice(0, 3)], [["Jänner", "März", "Juni", "September", "Dezember"], "Januar", ["Jän", "März", "Juni", "Sep", "Dez"], ["Jan", "Mar", "Jun"]]); }
gleich("Datum je Sprache; Sprachen, die es nicht gibt, bekommen englische Texte und englische Monate", ["de", "en", "en-GB", "sv"].map((l) => vbTag(tag(2026, 12, 1), TZ, O(l))), ["1.12.", "Dec 1", "1 Dec", "Dec 1"]);
{
  const C = { a: vbClean(reihe(2026, 1, 1, 2026, 12, 10, 2), 150), h: vbClean(reihe(2026, 1, 1, 2026, 12, 10, 5)) }, dev = [{ id: "a", name: "Boiler", parent: null, group: "" }];
  const s = (l, P, haus, price) => { const R = vbRank(dev, C, P, haus ? vbEntry(["h"], C, P).kwh : null, price), x = vbSentence(R, P, O(l)); return [x.big, x.sub].map(glatt); }, JR = vbPeriod(k(2026, 12), "year", TZ, NOW, k(2026, 1));
  gleich("Satz: laufender Monat", [s("de", DEZ, true, 0.25), s("en", DEZ, true, 0.25)], [["Im Dezember bisher 50,0 kWh Verbrauch", "Davon 40 % einzeln gemessen. Größter Verbraucher: Boiler mit 20,0 kWh (5,00 €)."], ["December so far: 50.0 kWh used", "40% of it is measured individually. Biggest consumer: Boiler with 20.0 kWh (€5.00)."]]);
  gleich("Satz: fertiger Monat ohne Preis", s("de", NOV, true, null), ["Im November waren es 150 kWh Verbrauch", "Davon 40 % einzeln gemessen. Größter Verbraucher: Boiler mit 60,0 kWh."]);
  gleich("Satz: Jahr", [s("de", JR, true, null)[0], s("en", JR, true, null)[0]], ["Im Jahr 2026 bisher 1.720 kWh Verbrauch", "2026 so far: 1,720 kWh used"]);
  gleich("Satz: Haus unbekannt", [s("de", DEZ, false, null), s("de", NOV, false, null)[0]], [["Im Dezember bisher 20,0 kWh einzeln gemessen", "Der Hausverbrauch ist nicht bekannt. Größter Verbraucher: Boiler mit 20,0 kWh."], "Im November 60,0 kWh einzeln gemessen"]);
}

// ---- 8) Karte: Automatik, Zustände, alle Sprachen ----
const DATEN = {
  "sensor.test_boiler": reihe(2025, 10, 5, 2026, 12, 10, 3), "sensor.test_kuehl": reihe(2025, 10, 5, 2026, 12, 10, 1), "sensor.test_tv": reihe(2026, 12, 4, 2026, 12, 10, 0.4), "sensor.test_box": reihe(2025, 10, 5, 2026, 12, 10, 0.2),
  "sensor.test_pumpe": reihe(2025, 10, 5, 2026, 12, 10, (y, m, d) => (y === 2026 && m === 12 && d <= 5 ? -40 : 0.6)), "sensor.test_herd": reihe(2025, 10, 5, 2026, 12, 10, 0.8),
  "sensor.test_pv": reihe(2025, 10, 5, 2026, 12, 10, 4), "sensor.test_bezug": reihe(2025, 10, 5, 2026, 12, 10, 6), "sensor.test_einspeisung": reihe(2025, 10, 5, 2026, 12, 10, 1), "sensor.test_akku_raus": reihe(2025, 10, 5, 2026, 12, 10, 2), "sensor.test_akku_rein": reihe(2025, 10, 5, 2026, 12, 10, 2.5),
};
const zust = (id, state, a = {}) => [id, { entity_id: id, state, attributes: a }];
const STATES = Object.fromEntries([zust("sensor.test_boiler", "1", { friendly_name: "Boiler Energie" }), zust("sensor.test_kuehl", "1", { friendly_name: "Fridge Energy" }), zust("sensor.test_preis", "0.25", { unit_of_measurement: "€/kWh", friendly_name: "Preis Test" })]);
const PREFS = (o = {}) => ({ energy_sources: [{ ...grid.alt, flow_from: [{ stat_energy_from: "sensor.test_bezug", entity_energy_price: "sensor.test_preis" }] }, ...rest], device_consumption: [{ stat_consumption: "sensor.test_boiler" }, { stat_consumption: "sensor.test_kuehl" }, { stat_consumption: "sensor.test_tv", name: "TV" }, { stat_consumption: "sensor.test_box", name: "Box", included_in_stat: "sensor.test_tv" }, { stat_consumption: "sensor.test_pumpe", name: "Pumpe" }], ...o });
const fehler = (code) => Object.assign(new Error(code), { code });
const haus = (o = {}) => {
  const rufe = [], h = { states: STATES, language: "de", locale: { language: o.l || "de", time_format: "language" }, themes: { darkMode: false }, config: { time_zone: TZ, currency: "EUR", country: "AT", ...o.config }, rufe };
  h.callWS = async (q) => {
    rufe.push(q); await 0;
    if (q.type === "energy/get_prefs") { if (o.prefsFehler) throw fehler(o.prefsFehler); return o.prefs === undefined ? PREFS() : o.prefs; }
    if (o.statFehler) throw fehler("home_assistant_error");
    const a = ms(q.start_time), z = ms(q.end_time), S = o.daten || DATEN, out = {};
    for (const id of q.statistic_ids) { const r = (S[id] || []).filter((x) => x.start >= a && x.start < z); if (!r.length) continue; if (q.period === "day") { out[id] = r; continue; } const m = new Map(); for (const x of r) { const key = vbKey(x.start, TZ); m.set(key, x.change == null ? (m.get(key) ?? null) : (m.get(key) || 0) + x.change); } out[id] = [...m].map(([key, change]) => ({ start: vbMonthStart(key, TZ), change })); }
    return out;
  };
  return h;
};
const bis = (D, y, m, d) => Object.fromEntries(Object.entries(D).map(([id, r]) => [id, r.filter((x) => x.start < tag(y, m, d))]));
const ruhe = async () => { for (let i = 0; i < 40; i++) await 0; };
const karte = async (cfg, o) => { const c = new HausVerbraucherCard(), h = haus(o); c.setConfig({ type: "custom:haus-verbraucher-card", debug_now: "2026-12-10T14:20:00+01:00", ...cfg }); c.hass = h; await ruhe(); c.h = h; return c; };
const text = (html) => glatt(html.replace(/<svg.*?<\/svg>/g, " ").replace(/<[^>]+>/g, "|").replace(/&amp;/g, "&").replace(/(\|\s*)+/g, "|").trim());
const beschr = (html) => [...html.matchAll(/(?:aria-label="([^"]*)"|<title>([^<]*)<)/g)].map((m) => glatt(m[1] || m[2]));
{
  const c = await karte({}), t = text(c._html());
  gleich("Ohne Einstellungen: vollständiger Text, deutsch", t.replace(/\|Stand \d\d:\d\d Uhr\|$/, ""), "|Wohin geht der Strom?|Im Dezember bisher 85,0 kWh Verbrauch|Davon 54 % einzeln gemessen. Größter Verbraucher: Boiler mit 30,0 kWh (7,50 €).|Dezember 2026|Monat|Jahr|Gerät|Verbrauch|Kosten|Anteil|Ø Leistung|Boiler|30,0 kWh|7,50 €|35 %|130 W|Fridge|10,0 kWh|2,50 €|12 %|43 W|Pumpe|Statistik fehlerhaft|3,0 kWh|0,75 €|3,5 %|13 W|TV|seit 4.12.|2,8 kWh|0,70 €|3,3 %|18 W|Box|2,0 kWh|0,50 €|2,4 %|8,7 W|Nicht einzeln gemessen|39,2 kWh|9,80 €|46 %|170 W|Kosten zum heutigen Preis (25,00 ct je kWh). Anteil = Anteil am Hausverbrauch, Ø Leistung = kWh ÷ Stunden.");
  gleich("Lädt einmal Einstellungen, einmal Monate, einmal Tage", c.h.rufe.map((q) => q.period || q.type), ["energy/get_prefs", "month", "day"]);
  gleich("Fragt in kWh und nur nach Änderungen", [c.h.rufe[2].units, c.h.rufe[2].types], [{ energy: "kWh" }, ["change"]]);
  c._sel = "d:sensor.test_pumpe"; const p = text(c._html());
  check("Einzelheiten: fehlerhafte Tage mit fünftem Tag in der Einzahl", p.includes("Statistik fehlerhaft: 1.12. (−40,0 kWh), 2.12. (−40,0 kWh), 3.12. (−40,0 kWh), 4.12. (−40,0 kWh) und 1 weiterer Tag zählen nicht mit."), p);
  check("Einzelheiten: Werte der Balken auch für Screenreader", beschr(c._html()).some((x) => x.startsWith("Verbrauch je Monat: Jänner 18,6 kWh, Februar 16,8 kWh, März") && x.endsWith("Dezember 3,0 kWh")), beschr(c._html()));
  check("Einzelheiten: zwölf Monate von Jänner bis Dezember", p.includes("|Jän|Feb|März|Apr|Mai|Juni|Juli|Aug|Sep|Okt|Nov|Dez|"), p);
  c._sel = "d:sensor.test_tv"; check("Einzelheiten: seit wann, und im Vormonat nicht gemessen", /\|Im November noch nicht gemessen\.\|Gemessen seit dem 4\.12\. Die Durchschnittsleistung zählt ab dem ersten ganzen Tag\.\|/.test(text(c._html())), text(c._html()));
  check("Einzelheiten: Monate ohne Werte auch für Screenreader", beschr(c._html()).some((x) => x.endsWith("November keine Werte, Dezember 2,8 kWh")), beschr(c._html()));
  c._modus("year"); await ruhe(); const j = text(c._html());
  check("Jahr: Satz und Beschriftung", j.includes("|Im Jahr 2026 bisher") && j.includes("|2026|Monat|Jahr|"), j);
  c._nav(-1); await ruhe(); const j5 = text(c._html());
  check("Voriges Jahr beginnt mit den Daten, lädt nach", j5.includes("|2025 ab Oktober|") && j5.includes("Im Jahr 2025 waren es 748 kWh Verbrauch") && c.h.rufe.length === 4, j5.slice(0, 200) + c.h.rufe.length);
  c._nav(-1); gleich("Weiter zurück geht es nicht", c._view().k, k(2025, 12));
}
{
  const c = await karte({}, { prefs: PREFS({ energy_sources: [grid.neu, ...rest] }) }), h = c._html(), t = text(h);
  check("Ohne Preis: keine Kosten, keine Spalte, kein Platzhalter", !/Kosten|€|–/.test(t) && h.includes('class="li np"') && t.includes("|Boiler|30,0 kWh|35 %|130 W|"), t);
  const e = await karte({ price_entity: "sensor.test_fehlt" }), te = text(e._html());
  check("Eigene Preis-Entität ohne Wert wird genannt", te.includes("|Ohne Strompreis keine Kosten: sensor.test_fehlt liefert keinen Wert.|") && !te.includes("|Kosten|"), te);
  const z = await karte({ price: 0.5 }, { config: { currency: "CHF" } }); check("Eigener Preis in anderer Währung", text(z._html()).includes("|15,00 CHF|") && text(z._html()).includes("(0,50 CHF je kWh)"), text(z._html()));
}
{
  warn && (console.warn = () => {});
  const leer = "|Wohin geht der Strom?|In den Energie-Einstellungen stehen noch keine einzelnen Geräte.|Trage sie unter „Einstellungen → Dashboards → Energie → ⋮ → Bearbeiten“ bei „Einzelne Geräte“ ein (in neueren Fassungen „Einzelne elektrische Geräte“)";
  for (const [n, o] of [["leere Einstellungen", { prefs: { energy_sources: [], device_consumption: [] } }], ["Energie-Dashboard nie eingerichtet", { prefsFehler: "not_found" }], ["null", { prefs: null }]]) { const t = text((await karte({}, o))._html()); check(`Leerer Zustand: ${n}`, t.startsWith(leer), t); }
  check("Alle ausgeblendet", text((await karte({ hide: ["Boiler", "Fridge", "tv", "BOX", "sensor.test_pumpe"] }))._html()).includes("|Alle Geräte sind in dieser Karte ausgeblendet.|"));
  check("Noch keine Statistik", text((await karte({}, { daten: {} }))._html()).includes("|Für deine Geräte gibt es noch keine Statistik.|"));
  check("Eigene Zähler gehen auch ohne Energie-Dashboard, Haus unbekannt", /Im Dezember bisher 8,0 kWh einzeln gemessen\|Der Hausverbrauch ist nicht bekannt\..*\|sensor\.test_herd\|8,0 kWh\|–\|35 W\|.*fehlen die Zähler für Netz und PV/.test(text((await karte({ extra: ["sensor.test_herd"] }, { prefsFehler: "not_found" }))._html())));
  check("Anderer Fehler: Knopf zum Wiederholen", text((await karte({}, { prefsFehler: "timeout" }))._html()).includes("|Die Energie-Einstellungen konnten nicht geladen werden.|timeout|Erneut versuchen|"));
  check("Statistik nicht ladbar", text((await karte({}, { statFehler: true }))._html()).includes("|Die Statistik konnte nicht geladen werden.|"));
  console.warn = warn;
  check("Vor den Daten: lädt", (() => { const c = new HausVerbraucherCard(); c.setConfig({}); c._hass = haus(); return text(c._html()).includes("|Lade Statistik …|"); })());
  check("Ohne hass kein Fehler", wirft(() => { const c = new HausVerbraucherCard(); c.setConfig(undefined); c._draw(); }) === "");
}
{ // Gruppe, Überschneidung, Namen mit Sonderzeichen
  const c = await karte({ title: "A & <b>", extra: [{ stat: "sensor.test_kuehl", group: "Küche 2 h" }, { stat: "sensor.test_herd", name: "Herd <1>", group: "Küche 2 h" }] }); c._sel = "g:Küche 2 h"; const h = c._html(), t = text(h);
  check("Gruppe mit Mitgliedern, offen", t.includes("|Küche 2 h|2 Geräte|18,0 kWh|") && t.includes("|Fridge|10,0 kWh|2,50 € · 12 % · 43 W|") && h.includes('data-sel="g:Küche 2 h" aria-expanded="true"'), t);
  check("Eigene Texte werden maskiert", h.includes("A &amp; &lt;b&gt;") && h.includes("Herd &lt;1&gt;") && !h.includes("<1>"));
  const D = { ...DATEN, "sensor.test_boiler": reihe(2025, 10, 5, 2026, 12, 10, 12) }, u = text((await karte({}, { daten: D }))._html());
  check("Überschneidung wird erklärt, ohne YAML", u.includes("das Haus hat aber nur 85,0 kWh verbraucht") && u.includes("„Steckt in“") && !u.includes("Nicht einzeln gemessen"), u);
}
{ // Der Monat und das Jahr haben gerade begonnen
  const t = async (debug_now, mode, D = bis(DATEN, 2027, 1, 1)) => { const c = await karte({ debug_now }, { daten: D }); c._modus(mode); await ruhe(); return text(c._html()); };
  gleich("Erste Stunde im Monat und im Jahr", [await t("2027-01-01T00:30:00+01:00", "month"), await t("2027-01-01T00:30:00+01:00", "year")], ["|Wohin geht der Strom?|Jänner 2027|Monat|Jahr|Der Monat hat gerade begonnen.|Die ersten Werte kommen in etwa einer Stunde.|", "|Wohin geht der Strom?|2027|Monat|Jahr|Das Jahr hat gerade begonnen.|Die ersten Werte kommen in etwa einer Stunde.|"]);
  check("Nach zwei Stunden ohne Werte wieder der gewohnte Hinweis", (await t("2027-01-01T02:10:00+01:00", "month")).includes("Die Zähler für Netz und PV haben in diesem Zeitraum keine Werte"));
}
{ // Hausverbrauch unvollständig oder unbekannt: die Hinweise unter der Liste
  const t = async (o) => text((await karte({}, o))._html()), nt = (x) => (x.match(/\|(Der Hausverbrauch ist [^|]*)\|Kosten zum/) || [])[1];
  gleich("Hinweis: Netzzähler erst seit dem 6.12. (5 × 8,5 kWh)", nt(await t({ daten: { ...DATEN, "sensor.test_bezug": reihe(2026, 12, 6, 2026, 12, 10, 6) } })), "Der Hausverbrauch ist erst seit 6.12. gemessen (42,5 kWh), die Geräte schon länger. Deshalb gibt es hier keinen Anteil und keinen Rest.");
  gleich("Hinweis: Netzzähler ohne Werte, PV schon", nt(await t({ daten: { ...DATEN, "sensor.test_bezug": [] } })), "Der Hausverbrauch ist nicht bekannt: Von sensor.test_bezug gibt es in diesem Zeitraum keine Werte. Deshalb gibt es keinen Anteil und keinen Rest.");
}
{ // Ohne Statistik: nur alte Werte, Sensor ohne state_class
  const alt = Object.fromEntries(Object.entries(DATEN).map(([id, r]) => [id, /bezug|pv|einsp|akku/.test(id) ? r : []])); alt["sensor.test_boiler"] = reihe(2025, 1, 5, 2025, 9, 20, 3);
  const c = await karte({}, { daten: alt }), t = text(c._html());
  check("Nur alte Werte: normale Ansicht, Zurückblättern geht bis dorthin", t.includes("|Im Dezember bisher 85,0 kWh Verbrauch|") && c._view().kMin === k(2025, 1), t);
  STATES["sensor.test_ohne"] = zust("sensor.test_ohne", "5", { friendly_name: "Ohne <Klasse>" })[1]; STATES["sensor.test_mit"] = zust("sensor.test_mit", "5", { friendly_name: "Mit Klasse", state_class: "total_increasing" })[1];
  const n = async (...extra) => text((await karte({ extra }, { prefs: null, daten: {} }))._html()).split("|").slice(3).join("|"), kl = "Für Ohne &lt;Klasse&gt; legt Home Assistant keine Statistik an: Es fehlt die passende state_class (total oder total_increasing).|", wie = "Home Assistant legt sie von selbst an: Die ersten Werte stehen hier nach ein bis zwei Stunden, ganze Tage ab morgen, der Vergleich mit dem Vormonat ab dem zweiten Monat.";
  gleich("Ohne state_class wird keine Statistik versprochen", [await n("sensor.test_ohne"), await n("sensor.test_mit"), await n("sensor.test_mit", "sensor.test_ohne")], [kl, `${wie}|`, `${wie} ${kl}`]);
  STATES["sensor.test_mittel"] = zust("sensor.test_mittel", "5", { friendly_name: "Mittel", state_class: "measurement" })[1];
  check("Sensor mit state_class measurement (HA antwortet mit null): keine 0 kWh, sondern die Erklärung", text((await karte({ extra: ["sensor.test_mittel"] }, { prefs: null, daten: { "sensor.test_mittel": reihe(2026, 11, 1, 2026, 12, 10, null) } }))._html()).includes("|Für Mittel legt Home Assistant keine Statistik an"));
  const d = await karte({ extra: ["sensor.test_ohne"] }); d._sel = "d:sensor.test_ohne"; check("Ohne state_class: Erklärung auch in den Einzelheiten", text(d._html()).includes(kl), text(d._html()));
}
// Jede Ansicht in der Prüfsprache: Was außerhalb der Klammern steht, darf nur Name, Zahl, Einheit oder Monat sein
const namen = ["Boiler", "Fridge", "TV", "Box", "Pumpe", "Gruppe", "Herd"], monate = [...Array(12).keys()].flatMap((i) => [vbMonat(i, O("en")), vbMonat(i, O("en"), true)]);
const uebrig = (s) => { let x = s, y; do { y = x; x = x.replace(/⟦[^⟦⟧]*⟧/g, ""); } while (x !== y); for (const w of [...namen, ...monate]) x = x.split(w).join(""); return x.replace(/kWh|\bW\b|€|[\d.,|:·…–\s]/g, ""); };
{
  const e = { extra: [{ stat: "sensor.test_herd", name: "Herd", group: "Gruppe" }] }, l = { l: "qps" }, faelle = [], spaet = { ...DATEN, "sensor.test_bezug": reihe(2026, 12, 6, 2026, 12, 10, 6) };
  for (const sel of [null, "d:sensor.test_boiler", "d:sensor.test_tv", "d:sensor.test_pumpe", "g:Gruppe"]) for (const mode of ["month", "year"]) { const c = await karte(e, l); c._sel = sel; c._modus(mode); await ruhe(); faelle.push([`${sel} ${mode}`, c]); }
  console.warn = () => {};
  for (const [n, o] of [["leer", { prefs: null }], ["ohne Statistik", { daten: {} }], ["ohne Preis und Zähler", { prefs: PREFS({ energy_sources: [] }) }], ["Fehler", { prefsFehler: "…" }], ["zu viel", { daten: { ...DATEN, "sensor.test_boiler": reihe(2025, 10, 5, 2026, 12, 10, 12) } }], ["Haus seit dem 6.12.", { daten: spaet }], ["ohne Netz", { daten: { ...DATEN, "sensor.test_bezug": [] }, prefs: PREFS({ device_consumption: [{ stat_consumption: "sensor.test_tv", name: "TV" }], energy_sources: [{ type: "grid", stat_energy_from: "TV" }, rest[0]] }) }]]) faelle.push([n, await karte({}, { ...l, ...o })]);
  console.warn = warn;
  for (const mode of ["month", "year"]) { const c = await karte({ debug_now: "2027-01-01T00:30:00+01:00" }, l); c._modus(mode); faelle.push([`gerade begonnen ${mode}`, c]); }
  const c = await karte({}, l); c._stale = true; faelle.push(["veraltet", c]);
  faelle.push(["ohne state_class", await karte({ extra: [{ stat: "sensor.test_ohne", name: "Herd" }] }, { ...l, prefs: null, daten: {} })]);
  gleich("Prüfsprache: nichts unübersetzt", faelle.map(([n, x]) => { const h = x._html(); return [n, uebrig(text(h)), uebrig(beschr(h).join("|"))]; }).filter((x) => x[1] || x[2]), []);
  const en = text((await karte({}, { l: "en" }))._html()); check("Englisch: kein deutscher Rest", !/[äöüß]|Gerät|Verbrauch|Monat|Jahr|Stand|Uhr/.test(en) && en.includes("|December so far: 85.0 kWh used|") && en.includes("|since Dec 4|"), en);
}
gleich("Fehler aus setConfig übersetzt", [["de", { extra: "x" }], ["en", { extra: {} }], ["de", { hide: "x" }], ["en", { hide: "x" }], ["qps", { hide: "x" }]].map(([language, c]) => wirft(() => new HausVerbraucherCard().setConfig({ language, ...c }))), ["extra muss eine Liste sein", "extra must be a list", "hide muss eine Liste sein", "hide must be a list", "⟦hide must be a list⟧"]);
{ // Laden: nur für neue Zähler. Der Karteneditor ruft setConfig bei jedem Tastendruck auf und baut die Vorschau meist ganz neu
  const c = await karte({}), n = () => c.h.rufe.length, setz = (x) => c.setConfig({ ...c._config, ...x }), sicht = () => text(c._html());
  for (const x of [{ title: "Neu" }, { extra: [{ stat: "sensor.test_boiler", name: "W" }] }, { extra: [{ stat: "sensor.test_boiler", name: "Warmwasser", group: "G" }] }, { hide: ["TV"] }, { max_day_kwh: 2 }, { extra: [{ stat: "sensor.test_kuehl", part_of: "Boiler" }] }]) setz(x);
  gleich("Name, Gruppe, „Steckt in“, Ausblenden und Grenze laden nicht neu und wirken sofort", [n(), sicht().includes("Lade Statistik"), sicht().includes("|Boiler|Statistik fehlerhaft|0 kWh|"), c._D.devices.map((d) => [d.name, d.parent])], [3, false, true, [["Boiler", null], ["Fridge", "sensor.test_boiler"], ["Box", null], ["Pumpe", null]]]);
  setz({ extra: ["sensor.test_herd"], hide: [], max_day_kwh: 150 }); const m = sicht(); await ruhe();
  gleich("Neuer Zähler: lädt einmal, die Anzeige bleibt so lange stehen", [n(), m.includes("|Boiler|30,0 kWh|") && !m.includes("test_herd"), sicht().includes("|sensor.test_herd|8,0 kWh|")], [6, true, true]);
  const neu = (cfg, h = c.h) => { const d = new HausVerbraucherCard(); d.setConfig({ debug_now: "2026-12-10T14:20:00+01:00", ...cfg }); d.hass = h; return d; };
  const d = neu({ extra: [{ stat: "sensor.test_herd", name: "Herd" }] }), t = text(d._html()); await ruhe();
  gleich("Neu gebaute Vorschau übernimmt die Daten der vorigen, ohne zu laden", [t.includes("|Herd|8,0 kWh|"), n()], [true, 6]);
  d._D.at -= 61e3; d._tick(); await ruhe(); gleich("Übernommene Daten werden nach einer Minute im Hintergrund aufgefrischt", [c.h.rufe.slice(6).map((q) => q.period || q.type), !!d._D.geerbt], [["energy/get_prefs", "day"], false]);
  const f = neu({}, { ...c.h, callWS: haus().callWS }); check("Andere Verbindung: eigene Daten", text(f._html()).includes("|Lade Statistik …|"));
  const v = await karte({ hide: ["Pumpe"] }); v.setConfig({ ...v._config, hide: [] }); const w = text(v._html()); await ruhe();
  gleich("Eingeblendet, was noch nie geladen war: lädt im Hintergrund", [w.includes("Lade Statistik"), w.includes("|Pumpe|"), text(v._html()).includes("|Pumpe|"), v.h.rufe.length], [false, false, true, 6]);
  const x = await karte({ hide: ["Boiler", "Fridge", "TV", "Box", "Pumpe"] }); x.setConfig({ ...x._config, hide: ["TV"] }); const y = text(x._html()); await ruhe(); check("Alle ausgeblendet, dann eingeblendet: lädt und zeigt", y.includes("|Lade Statistik …|") && text(x._html()).includes("|Boiler|30,0 kWh|"), text(x._html()));
  const l = new HausVerbraucherCard(), lh = haus(); l.setConfig({ debug_now: "2026-12-10T14:20:00+01:00" }); l.hass = lh; await 0; l.setConfig({ ...l._config, extra: [{ stat: "sensor.test_tv", name: "Fernseher" }] }); await ruhe();
  gleich("Umbenannt während des Ladens: gilt sofort, ein Abruf genügt", [text(l._html()).includes("|Fernseher|"), lh.rufe.length], [true, 3]);
}
{ const c = new HausVerbraucherCard(); c.setConfig({}); c._hass = { locale: { language: "de" }, config: {} }; const u = (l, f) => { c._hass = { locale: { language: l, time_format: f } }; return glatt(c._clock(new Date(2026, 11, 10, 21, 5).getTime(), c._o())); }; gleich("Uhrzeit nach Sprache und HA-Profil", [u("de", "language"), u("en", "language"), u("en", "24"), u("de", "12")], ["21:05 Uhr", "9:05 PM", "21:05", "9:05 PM"]);
  const z = (time_zone, l = "de", zone = "Asia/Tokyo") => { c._hass = { locale: { language: l, time_zone }, config: { time_zone: zone } }; return glatt(c._clock(ms("2026-12-10T00:10:00Z"), c._o())); }, hier = `${String(new Date(ms("2026-12-10T00:10:00Z")).getHours()).padStart(2, "0")}:${String(new Date(ms("2026-12-10T00:10:00Z")).getMinutes()).padStart(2, "0")} Uhr`;
  gleich("Zeitzone aus dem HA-Profil: Server oder Gerät; unbekannte Zone stört nicht", [z("server"), z("server", "en"), z("local"), z(undefined), z("server", "de", "Mond/Krater")], ["09:10 Uhr", "9:10 AM", hier, hier, hier]); }
{ // Mit einem winzigen Ersatz für das DOM: Fokus, Breite, Aussehen
  const el = (x = {}) => ({ attributes: [], childNodes: [], addEventListener() {}, hasAttribute: () => false, ...x }), alt = document.createElement; document.createElement = (n) => (n === "template" ? { content: { firstElementChild: el() } } : alt(n));
  Object.assign(globalThis, { CSS: { escape: (x) => x }, ResizeObserver: class { observe() {} disconnect() {} } });
  const c = await karte({}), fokus = [], S = { activeElement: null, set innerHTML(x) { S.css = x; }, querySelector: (q) => (q === "ha-card" ? el() : el({ q, focus: (o) => fokus.push([q, o]) })) };
  Object.assign(c, { shadowRoot: S, toggleAttribute() {}, getBoundingClientRect: () => ({ width: c.breit }), breit: 900 }); c.connectedCallback();
  const w1 = c._sig; S.activeElement = { dataset: { sel: "d:sensor.test_tv" } }; c._sel = "d:sensor.test_boiler"; c._draw();
  gleich("Der Fokus bleibt beim Neuzeichnen bei derselben Zeile", fokus, [['[data-sel="d:sensor.test_tv"]', { preventScroll: true }]]);
  c.disconnectedCallback(); c.breit = 380; c.connectedCallback(); clearInterval(c._iv);
  gleich("Mit anderer Breite wieder eingehängt: zeichnet gleich neu", [w1.slice(0, 20), c._sig.slice(0, 20)], ['<div class="neo w2">', '<div class="neo w1">']);
  const regel = (x) => S.css.split("}").filter((z) => z.split("{")[0].split(",").some((y) => y.trim() === x)).map((z) => z.split("{")[1]).join(";");
  check("Lange Namen ohne Leerzeichen brechen um", [".cap", ".big", ".sub", ".ft", ".msg", ".neo p"].every((x) => /overflow-wrap: anywhere/.test(regel(x))) && /min-width: 0/.test(regel(".ft span")));
  check("Zeilen ohne Verbrauch: aufgeklappt in der vollen Textfarbe (gedämpft wäre der Kontrast auf dem getönten Grund zu klein)", /\.zero:not\(\.sel\) :is\(\.nm b, \.v\) \{ color: var\(--mu\)/.test(S.css));
  check("Zeilen ohne Verbrauch: Text nicht durchscheinend", S.css.split("\n").filter((z) => /^\.zero/.test(z)).join().split("}").every((z) => !/opacity/.test(z) || /\.zero \.br\s*\{/.test(z)));
  document.createElement = alt; }

// ---- 9) Dashboard und Kartenauswahl ----
gleich("hatDaten", await Promise.all([[haus(), PREFS(), {}], [null, PREFS(), null], [haus(), null, null], [haus(), { energy_sources: [], device_consumption: [] }, {}], [haus(), null, { extra: ["sensor.test_herd"] }], [haus(), PREFS(), { hide: ["Boiler", "Fridge", "TV", "Box", "Pumpe"] }], [undefined, { device_consumption: "murks" }, { extra: 5, hide: 7 }], [haus(), 5, "x"]].map((a) => HausVerbraucherCard.hatDaten(...a))), [true, true, false, false, true, false, false, false]);
{ const e = window.customCards.find((x) => x.type === "haus-verbraucher-card"); check("Kartenauswahl: Name, Beschreibung, Anleitung", e && e.name && e.description && /^https:\/\/github\.com\//.test(e.documentationURL)); }
gleich("Ohne Vorgaben im YAML, Größe wie bisher", [HausVerbraucherCard.getStubConfig(), new HausVerbraucherCard().getCardSize(), new HausVerbraucherCard().getGridOptions()], [{}, 12, { columns: "full", min_columns: 6, rows: "auto" }]);

// ---- 10) Formular ----
reg.set("ha-form", class {});
const form = async (cfg, o) => {
  const e = new HausVerbraucherEditor(); e.setConfig(cfg); e.hass = haus(o); await ruhe();
  e.aendern = (x) => { e.gemeldet = null; e._f.on["value-changed"]({ stopPropagation() {}, detail: { value: { ...e._f.data, ...x } } }); return e.gemeldet && e.gemeldet.detail.config; };
  e.felder = (s = e._f.schema) => s.flatMap((x) => (x.schema ? e.felder(x.schema) : [x])); e.nr = (id) => e._geraete().findIndex((g) => g.id === id);
  return e;
};
const T0 = { type: "custom:haus-verbraucher-card" };
{
  const e = await form(T0), F = e.felder();
  gleich("Formular: Felder", F.map((x) => x.name).filter((n) => !/^d[1-9]/.test(n)), ["price_entity", "price_number", "extra", "d0_name", "d0_group", "d0_part_of", "d0_hidden", "title", "max_day_kwh", "language"]);
  check("Formular: kein Feld für Datum oder Uhrzeit, jedes hat eine Beschriftung", F.every((x) => !["date", "time", "datetime"].some((s) => s in x.selector) && !/^ed\./.test(e._label(x))));
  gleich("Formular: Hilfe nennt das Gefundene", [e._hilfe({ name: "price_entity" }), e._hilfe({ name: "extra" }), e._hilfe({ name: "title" }), e._hilfe({ name: "price_number" })].map(glatt), ["Gefunden: Preis Test (25,00 ct/kWh)", "Zusätzlich zu den einzelnen Geräten aus dem Energie-Dashboard · Gefunden: Boiler, Fridge, TV, Box, Pumpe", "Ohne Angabe: Wohin geht der Strom?", "Je kWh, zum Beispiel 0,25. Gilt statt der Entität"]);
  gleich("Formular: ohne Änderung nichts geschrieben, auch keine Vorgaben", e.aendern({}), T0);
  gleich("Formular: Vorgabe der Zuordnung aus den Energie-Einstellungen", [e._f.data[`d${e.nr("sensor.test_box")}_part_of`], e._f.data.d0_part_of, e._f.data.language], ["sensor.test_tv", "-", "auto"]);
  gleich("Formular: Titel setzen", e.aendern({ title: "Neu" }), { ...T0, title: "Neu" }); gleich("Formular: Titel leeren entfernt den Schlüssel", e.aendern({ title: "" }), T0);
  gleich("Formular: Sprache", [e.aendern({ language: "en" }), e._label({ name: "title" }), e.aendern({ language: "auto" })], [{ ...T0, language: "en" }, "Title", T0]);
  gleich("Formular: Grenze", [e.aendern({ max_day_kwh: 80 }), e.aendern({ max_day_kwh: undefined })], [{ ...T0, max_day_kwh: 80 }, T0]);
  gleich("Formular: Preis als Zahl, dann Entität, dann leer", [e.aendern({ price_number: 0.3 }), e.aendern({ price_entity: "sensor.test_preis", price_number: undefined }), e.aendern({ price_entity: "" })], [{ ...T0, price: 0.3 }, { ...T0 }, T0]);
}
{ const e = await form({ ...T0, price_entity: "sensor.test_alt" }); gleich("Formular: price_entity bleibt price_entity; eine Zahl ersetzt sie", [e._f.data.price_entity, e.aendern({ price_entity: "sensor.test_preis" }), e.aendern({ price_number: 0.2 })], ["sensor.test_alt", { ...T0, price_entity: "sensor.test_preis" }, { ...T0, price: 0.2 }]); }
{ // Geräte
  const e = await form(T0), i = e.nr("sensor.test_boiler"), b = e.nr("sensor.test_box");
  gleich("Gerät benennen: Leerzeichen am Ende bleibt beim Tippen stehen", [e.aendern({ [`d${i}_name`]: "Warm " }), e._f.data[`d${i}_name`]], [{ ...T0, extra: [{ stat: "sensor.test_boiler", name: "Warm " }] }, "Warm "]);
  gleich("Name leeren: Eintrag fällt weg", e.aendern({ [`d${i}_name`]: "" }), T0);
  gleich("Zuordnung lösen und wiederherstellen", [e.aendern({ [`d${b}_part_of`]: "-" }), e.aendern({ [`d${b}_part_of`]: "sensor.test_boiler" }), e.aendern({ [`d${b}_part_of`]: "sensor.test_tv" })], [{ ...T0, extra: [{ stat: "sensor.test_box", part_of: "" }] }, { ...T0, extra: [{ stat: "sensor.test_box", part_of: "sensor.test_boiler" }] }, T0]);
  gleich("Ausblenden und wieder einblenden", [e.aendern({ [`d${i}_hidden`]: true }), e._geraete().length, e.aendern({ [`d${i}_hidden`]: false })], [{ ...T0, hide: ["sensor.test_boiler"] }, 5, T0]);
  const w = e.aendern({ extra: ["sensor.test_herd"] }), h = e.nr("sensor.test_herd");
  gleich("Zähler dazunehmen, gruppieren, entfernen", [w, e.aendern({ [`d${h}_group`]: "Küche" }), e.aendern({ [`d${h}_group`]: "" }), e.aendern({ extra: [] })], [{ ...T0, extra: [{ stat: "sensor.test_herd" }] }, { ...T0, extra: [{ stat: "sensor.test_herd", group: "Küche" }] }, { ...T0, extra: [{ stat: "sensor.test_herd" }] }, T0]);
}
{ // Fremdes bleibt
  const c = { ...T0, eigen: { a: 1 }, debug_now: "2026-12-10", extra: ["fremd:zaehler", "sensor.test_herd", { entity: "sensor.test_kuehl", name: "Kalt", farbe: "blau" }, { stat: "sensor.test_box", part_of: "Kalt" }], hide: ["gibt es nicht", "TV"] }, vorher = J(c), e = await form(c), i = e.nr("sensor.test_kuehl");
  gleich("Unbekannte Schlüssel und Einträge bleiben bei einer anderen Änderung", e.aendern({ title: "x" }), { ...c, title: "x" });
  gleich("Zähler ohne Entität steht nicht in der Auswahl, bleibt aber", [e._f.data.extra, e.aendern({ extra: [] }).extra], [["sensor.test_herd"], [c.extra[0], c.extra[2], c.extra[3]]]);
  gleich("Umbenennen: eigene Angaben bleiben, Verweise zeigen weiter auf das Gerät", e.aendern({ [`d${i - 0}_name`]: "Frisch" }).extra, [c.extra[0], { entity: "sensor.test_kuehl", name: "Frisch", farbe: "blau" }, { stat: "sensor.test_box", part_of: "sensor.test_kuehl" }]);
  gleich("Einblenden eines über den Namen ausgeblendeten Geräts, anderes bleibt", e.aendern({ [`d${e.nr("sensor.test_tv")}_hidden`]: false }).hide, ["gibt es nicht"]);
  gleich("Die übergebene Konfiguration wird nicht verändert", J(c), vorher);
}
{ // Tippen: Zwischenstände, bei denen zwei Geräte gleich heißen, hängen keine Verweise um. Zweimal, weil der erste Treffer zählt
  const ge = ["sensor.test_a", "sensor.test_b", "sensor.test_c"], P = (l) => ({ energy_sources: [], device_consumption: l.map((id) => ({ stat_consumption: id, name: { "sensor.test_a": "Boiler", "sensor.test_b": "Zweiter", "sensor.test_c": "Pumpe" }[id] })) });
  const tippe = async (cfg, l, id, wort, ab = 1) => { const prefs = P(l), e = await form({ ...T0, ...cfg }, { prefs }); let c; for (let i = ab; i <= wort.length; i++) c = e.aendern({ [`d${e.nr(id)}_name`]: wort.slice(0, i) }); return [vbDevices(prefs, c).map((d) => [d.name, d.parent]).sort(), c]; };
  const ref = { hide: ["Boiler"], extra: [{ stat: ge[2], part_of: "Boiler" }] };
  for (const l of [ge, [ge[1], ge[0], ge[2]]]) {
    gleich(`„Zweiter“ in „Boiler 2“ umbenennen: der Boiler bleibt ausgeblendet (${l[0]} zuerst)`, (await tippe(ref, l, ge[1], "Boiler 2"))[0], [["Boiler 2", null], ["Pumpe", null]]);
    gleich(`„Zweiter“ in „Boiler 2“ umbenennen: die Pumpe steckt weiter im Boiler (${l[0]} zuerst)`, (await tippe({ extra: ref.extra }, l, ge[1], "Boiler 2"))[0], [["Boiler 2", null], ["Boiler", null], ["Pumpe", ge[0]]]);
    gleich(`Den Boiler selbst umbenennen: Verweise folgen ihm (${l[0]} zuerst)`, [(await tippe(ref, l, ge[0], "Zweiter neu"))[1], (await tippe({ extra: ref.extra }, l, ge[0], "Zweiter neu"))[0]], [{ ...T0, hide: [ge[0]], extra: [{ stat: ge[2], part_of: ge[0] }, { stat: ge[0], name: "Zweiter neu" }] }, [["Pumpe", ge[0]], ["Zweiter neu", null], ["Zweiter", null]]]);
  }
  const fern = { hide: ["Bad"], extra: [{ stat: ge[2], part_of: "Bad" }] }, [g, c] = await tippe(fern, ge, ge[1], "Badezimmer"); gleich("Verweise auf ein unbekanntes Gerät bleiben stehen, auch wenn beim Tippen eines so heißt", [g, c.hide, c.extra[0]], [[["Badezimmer", null], ["Boiler", null], ["Pumpe", null]], ["Bad"], fern.extra[0]]);
  const e = await form({ ...T0, hide: ["Doppelt"], extra: [{ stat: ge[0], name: "Doppelt" }, { stat: ge[1], name: "Doppelt" }] }, { prefs: P(ge) }); gleich("Eines von zwei gleich benannten einblenden: das andere bleibt ausgeblendet", e.aendern({ d0_hidden: false }).hide, [ge[1]]);
  const h = await form({ ...T0, hide: ["Boiler"] }, { prefs: P(ge) }); STATES["sensor.test_neu"] = zust("sensor.test_neu", "1", { friendly_name: "Boiler Energie" })[1]; gleich("Neuer Zähler mit dem Namen eines ausgeblendeten Geräts ist sichtbar", h.aendern({ extra: ["sensor.test_neu"] }), { ...T0, hide: [ge[0]], extra: [{ stat: "sensor.test_neu" }] });
}
for (const o of [{ prefsFehler: "not_found" }, { prefsFehler: "timeout" }, { prefs: null }]) { const e = await form(T0, o); check(`Formular ohne Energie-Einstellungen (${J(o)})`, !!e._f && glatt(e._hilfe({ name: "price_entity" })).includes("kein Preis") && e._f.data.extra.length === 0); }
gleich("Formular: falsche Form im YAML → Code-Editor", wirft(() => new HausVerbraucherEditor().setConfig({ hide: "x", language: "de" })), "hide muss eine Liste sein");
{ const e = await form({ ...T0, extra: ["sensor.test_herd"] }, { l: "qps" }), F = e.felder(); gleich("Formular in der Prüfsprache", [...F.flatMap((x) => [e._label(x), e._hilfe(x)]), ...e._f.schema.map((x) => x.title)].filter((x) => x && !/^⟦.*⟧$/.test(x)), []); }

console.log(`${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
