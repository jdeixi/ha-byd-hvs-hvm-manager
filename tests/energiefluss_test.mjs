// Karte „PV-Energiefluss“ ohne Browser: Sensorsuche, Zusammenführen mit eigenen Angaben, Texte, Reiter im Dashboard.
//   node tests/energiefluss_test.mjs   (läuft auch über tests/test_energiefluss.py)
// Nur erfundene Anlagen. Die Merkmale der Fronius-Sensoren (Plattform, Übersetzungsschlüssel, ab Werk an/aus) stehen so in
// homeassistant/components/fronius/sensor.py von 2024.11.3 und 2026.12.0.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const K = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "karten");
const X = (globalThis.__EFN_TEST = {});
globalThis.HTMLElement = class {};
globalThis.window = globalThis;
globalThis.document = { createElement: () => ({}) };
const reg = new Map();
globalThis.customElements = { get: (n) => reg.get(n), define: (n, c) => reg.set(n, c), whenDefined: () => new Promise(() => {}) };
const info = console.info; console.info = () => {};
await import(pathToFileURL(path.join(K, "pv-energiefluss-card.js")));
// Dashboard von 1.x als Attrappe: baut die Ansicht mit einer Karte, wie byd-akku-dashboard-card.js
const bau = (k) => ({ title: "BYD Akku", views: [{ title: "Akku", path: "akku", type: "panel", cards: [k] }] });
reg.set("ll-strategy-dashboard-byd-akku", class { static async generate(c) { return bau(c.__karte || { type: "custom:reiter-neo-card", default: "akku" }); } static async getConfigElement() { return {}; } });
await import(pathToFileURL(path.join(K, "dashboard-energiefluss.js")));
console.info = info;

let ok = 0, fail = 0;
const J = JSON.stringify;
const check = (n, c, i = "") => { c ? ok++ : fail++; if (!c || process.argv.includes("-v")) console.log(`${c ? "✓" : "✗"} ${n}${c ? "" : "  " + (typeof i === "string" ? i : J(i))}`); };
const gleich = (n, a, b) => check(n, J(a) === J(b), `${J(a)} statt ${J(b)}`);

// ---- Bausteine ----
const ha = (teile) => { const h = { states: {}, entities: {}, devices: {}, language: "de" }; for (const t of teile) { Object.assign(h.states, t.states); Object.assign(h.entities, t.entities); Object.assign(h.devices, t.devices); } return h; };
const sensor = (id, o = {}) => ({ id, klasse: "power", einheit: "W", wert: "100", ...o });
const geraet = (dev, plat, name, L) => ({ devices: { [dev]: { id: dev, name } }, entities: Object.fromEntries(L.map((s) => [s.id, { entity_id: s.id, platform: plat, device_id: dev, translation_key: s.tk }])),
  states: Object.fromEntries(L.map((s) => [s.id, { entity_id: s.id, state: s.wert, attributes: { device_class: s.klasse, unit_of_measurement: s.einheit, friendly_name: `${name} ${s.id.split(".")[1]}` } }])) });
// Fronius ab Werk: nur die getrennten Sensoren (power_grid, power_battery, power_load sind ausgeschaltet)
const FR = ["power_battery_discharge", "power_battery_charge", "power_grid_import", "power_grid_export", "power_load_consumed", "power_photovoltaics"];
const anlage = (n = "", extra = []) => geraet(`solarnet${n}`, "fronius", `SolarNet${n}`, [...FR, ...extra].map((tk) => sensor(`sensor.solarnet${n}_${tk}`, { tk })));
const speicher = (n = "") => geraet(`byd${n}`, "fronius", `BYD${n}`, [sensor(`sensor.byd${n}_ladestand`, { tk: "state_of_charge", klasse: "battery", einheit: "%", wert: "55.5" })]);
const wr = geraet("wr", "fronius", "Gen24", [sensor("sensor.gen24_total_energy", { tk: "energy_total", klasse: "energy", einheit: "Wh" }), sensor("sensor.gen24_ac_power", { tk: "power_ac" })]);
const { efnFinden, efnWirksam, efnText, EFN_T, efnPruefen, fbmMitReiter } = X;
const W = (h, prefs, raw = {}) => efnWirksam({ type: "x", ...raw }, efnFinden(h, prefs), "de");

// ---- 1) Nur die Fronius-Integration, kein Energie-Dashboard ----
{
  const h = ha([anlage(), speicher(), wr]), F = efnFinden(h, null), c = W(h, null);
  gleich("Fronius: Sonne", c.strings, [{ name: "Sonne", entity: "sensor.solarnet_power_photovoltaics" }]);
  gleich("Fronius: Netz mit zwei Sensoren", c.grid, { import_entity: "sensor.solarnet_power_grid_import", export_entity: "sensor.solarnet_power_grid_export" });
  gleich("Fronius: Akku", c.battery, { soc_entity: "sensor.byd_ladestand", charge_entity: "sensor.solarnet_power_battery_charge", discharge_entity: "sensor.solarnet_power_battery_discharge" });
  gleich("Fronius: Haus", c.home, { entity: "sensor.solarnet_power_load_consumed" });
  gleich("Fronius: nichts fehlt", [c.fehlt, F.unklar, F.offen], [[], [], []]);
}
// ---- 2) Fronius ohne Akku: kein Akku im Bild, obwohl es die Leistungs-Sensoren mit 0 gibt ----
{ const c = W(ha([anlage(), wr]), null); gleich("ohne Ladestand kein Akku", [c.battery, c.fehlt], [null, []]); }
// ---- 3) Energie-Dashboard mit Leistungen (neue HA) geht vor ----
const PREF = (o = {}) => ({ energy_sources: [
  { type: "solar", stat_energy_from: "sensor.a_energy", stat_rate: "sensor.a_power", name: "Dach Süd" }, { type: "solar", stat_energy_from: "sensor.b_energy", stat_rate: "sensor.b_power", name: "Garage" },
  { type: "grid", stat_energy_from: "sensor.n_in", stat_energy_to: "sensor.n_out", stat_rate: "sensor.netz_power" },
  { type: "battery", stat_energy_from: "sensor.k_out", stat_energy_to: "sensor.k_in", stat_rate: "sensor.akku_power", stat_soc: "sensor.akku_soc", capacity: 10.2 }], device_consumption: [], ...o });
const werte = { devices: {}, entities: {}, states: Object.fromEntries([["sensor.a_power"], ["sensor.b_power"], ["sensor.netz_power"], ["sensor.akku_power"], ["sensor.akku_soc", "battery"], ["sensor.haus_power"]].map(([id, k]) => [id, { entity_id: id, state: "5", attributes: { device_class: k || "power", friendly_name: id } }])) };
{
  const h = ha([anlage(), speicher(), werte]), c = W(h, PREF());
  gleich("Energie: Strings mit Namen", c.strings, [{ name: "Dach Süd", entity: "sensor.a_power" }, { name: "Garage", entity: "sensor.b_power" }]);
  gleich("Energie: Netz ein Sensor, nicht gedreht", c.grid, { entity: "sensor.netz_power" });
  gleich("Energie: Akku mit Ladestand und Kapazität", c.battery, { soc_entity: "sensor.akku_soc", power_entity: "sensor.akku_power", capacity_kwh: 10.2 });
  gleich("fremde Sonne: Haus wird gerechnet, nicht von Fronius genommen", c.home, null);
  const P = PREF(); P.energy_sources.push({ type: "home", stat_energy_to: "sensor.h", stat_rate: "sensor.haus_power" });
  gleich("Energie: eigener Hauszähler", W(h, P).home, { entity: "sensor.haus_power" });
  // gedreht: HA legt selbst einen Sensor mit richtigem Vorzeichen an und trägt ihn als stat_rate ein – nicht noch einmal drehen
  const Q = PREF(); Q.energy_sources[2].power_config = { stat_rate_inverted: "sensor.roh" };
  gleich("Energie: stat_rate_inverted wird nicht ein zweites Mal gedreht", W(h, Q).grid, { entity: "sensor.netz_power" });
}
// ---- 4) Energie-Dashboard ohne Leistungen (2024.11) + Fronius ----
{
  const P = { energy_sources: [{ type: "solar", stat_energy_from: "sensor.gen24_total_energy" }, { type: "grid", flow_from: [{ stat_energy_from: "sensor.zi" }], flow_to: [{ stat_energy_to: "sensor.ze" }] }, { type: "battery", stat_energy_from: "sensor.x", stat_energy_to: "sensor.y" }], device_consumption: [] };
  const c = W(ha([anlage(), speicher(), wr]), P);
  gleich("alte HA: Sonne von Fronius, nicht die Wechselstrom-Leistung des Hybrid-Wechselrichters", c.strings.map((s) => s.entity), ["sensor.solarnet_power_photovoltaics"]);
  gleich("alte HA: Netz, Akku und Haus von Fronius", [c.grid.import_entity, c.battery.charge_entity, c.home && c.home.entity, c.fehlt], ["sensor.solarnet_power_grid_import", "sensor.solarnet_power_battery_charge", "sensor.solarnet_power_load_consumed", []]);
}
// ---- 5) fronius_modbus: je MPPT ein Zähler und eine Gleichstrom-Leistung auf demselben Gerät, Akku an MPPT 3 und 4 ----
const mod = geraet("mod", "fronius_modbus", "Gen24 Modbus", [0, 1, 2, 3].flatMap((i) => [sensor(`sensor.gen24_mppt_module_${i}_lifetime_energy`, { klasse: "energy", einheit: "Wh" }), sensor(`sensor.gen24_mppt_module_${i}_dc_power`)]).concat([sensor("sensor.gen24_ac_power"), sensor("sensor.gen24_load"), sensor("sensor.gen24_soc", { klasse: "battery", einheit: "%" })]));
{
  const z = (i) => `sensor.gen24_mppt_module_${i}_lifetime_energy`;
  const P = { energy_sources: [{ type: "solar", stat_energy_from: z(0) }, { type: "solar", stat_energy_from: z(1) }, { type: "battery", stat_energy_to: z(2), stat_energy_from: z(3) }], device_consumption: [] };
  const c = W(ha([mod]), P);
  gleich("Modbus: zwei Strings über die Modul-Nummer", c.strings, [{ name: "MPPT 1", entity: "sensor.gen24_mppt_module_0_dc_power" }, { name: "MPPT 2", entity: "sensor.gen24_mppt_module_1_dc_power" }]);
  gleich("Modbus: Akku über die Modul-Nummer (Laden = 2, Entladen = 3)", c.battery, { soc_entity: "sensor.gen24_soc", charge_entity: "sensor.gen24_mppt_module_2_dc_power", discharge_entity: "sensor.gen24_mppt_module_3_dc_power" });
  gleich("Modbus: Netz unbekannt wird genannt, nicht geraten", [c.grid, c.fehlt, c.mehrfach], [{}, ["grid"], []]);
}
// ---- 6) Zwei Fronius-Anlagen: Sonne und Akku zusammen, Netz nicht raten ----
{
  const F = efnFinden(ha([anlage("1"), anlage("2"), speicher("1"), speicher("2")]), null), c = efnWirksam({}, F, "de");
  gleich("zwei Anlagen: zwei Strings mit Namen", c.strings.map((s) => s.name), ["SolarNet1", "SolarNet2"]);
  gleich("zwei Anlagen: Akku-Leistungen zusammen", [c.battery.charge_entity.length, c.battery.soc_entity.length], [2, 2]);
  gleich("zwei Anlagen: Netz „mehrere gefunden“, Haus nicht von einer Anlage", [c.fehlt, c.mehrfach, c.home], [["grid"], ["grid"], null]);
}
// ---- 7) Gar nichts da ----
{ const c = W(ha([]), null); gleich("leeres HA: nennt Sonne und Netz", [c.fehlt, c.battery, c.consumers, c.weather], [["pv", "grid"], null, [], null]); gleich("vor der Suche kein Hinweis", efnWirksam({}, null, "de").fehlt, []); }
// ---- 8) Geräte ----
const steck = geraet("plug", "shelly", "Waschmaschine", [sensor("sensor.wm_energy", { klasse: "energy", einheit: "kWh" }), sensor("sensor.wm_power")]);
const kanal = geraet("pro", "shelly", "Pro 3", ["a", "b"].flatMap((x) => [sensor(`sensor.pro_channel_${x}_energy`, { klasse: "energy", einheit: "kWh" }), sensor(`sensor.pro_channel_${x}_power`)]));
{
  const h = ha([anlage(), steck, kanal, werte]);
  const P = PREF({ device_consumption: [{ stat_consumption: "sensor.wm_energy" }, { stat_consumption: "sensor.pro_channel_b_energy", name: "Pumpe", included_in_stat: "sensor.wm_energy" }, { stat_consumption: "sensor.extern", name: "Ohne Leistung" }, { stat_consumption: "sensor.z", stat_rate: "sensor.haus_power", name: "Server", included_in_stat: "sensor.gibtsnicht" }] });
  const c = W(h, P);
  gleich("Geräte: Leistung vom selben Gerät, bei mehreren Kanälen der richtige", c.consumers.map((x) => [x.name, x.entity, x.part_of]), [["Waschmaschine", "sensor.wm_power", null], ["Pumpe", "sensor.pro_channel_b_power", "sensor.wm_energy"], ["Server", "sensor.haus_power", null]]);
  const d = W(h, P, { consumers: ["auto", { entity: "sensor.wm_power", icon: "mdi:x", auto_flow: false }, { entity: "sensor.b_power", name: "Neu" }, { entity: "sensor.haus_power", hidden: true }] }).consumers;
  gleich("Geräte: eigene Angaben ergänzen die gefundenen, ausgeblendete fehlen", d.map((x) => [x.name, x.entity, x.icon, x.auto_flow]), [["Waschmaschine", "sensor.wm_power", "mdi:x", false], ["Pumpe", "sensor.pro_channel_b_power", undefined, undefined], ["Neu", "sensor.b_power", undefined, undefined]].map((x) => x.map((y) => (y === undefined ? null : y))));
  gleich("Geräte: aus", W(h, P, { consumers: false }).consumers, []);
  gleich("Geräte: eigene Liste ohne auto", W(h, P, { consumers: [{ entity: "sensor.b_power" }] }).consumers, [{ entity: "sensor.b_power" }]);
}
// ---- 9) Eigene Angaben gewinnen ----
{
  const h = ha([anlage(), speicher(), werte]);
  const c = W(h, null, { grid: { entity: "sensor.netz_power", invert: true }, battery: { power_entity: "sensor.akku_power", name: "Keller" }, kwp: 9.9 });
  gleich("eigenes Netz ersetzt beide gefundenen", c.grid, { entity: "sensor.netz_power", invert: true });
  gleich("eigene Akku-Leistung ersetzt Laden/Entladen, Ladestand bleibt", c.battery, { soc_entity: "sensor.byd_ladestand", power_entity: "sensor.akku_power", name: "Keller" });
  gleich("eigenes Netz: Haus wird gerechnet", c.home, null);
  gleich("kWp gesamt auf den einen String", c.strings[0].kwp, 9.9);
  gleich("Akku aus", W(h, null, { battery: false }).battery, null);
  const z = W(ha([werte]), PREF(), { kwp: 12 }); gleich("kWp gesamt bei zwei Strings", [z.kwp_total, z.strings.map((s) => s.kwp)], [12, [null, null]]);
  gleich("kWp je String", W(ha([werte]), PREF(), { kwp: [5, 7] }).strings.map((s) => s.kwp), [5, 7]);
  gleich("nur Vorzeichen geändert: gefundener Sensor bleibt", W(ha([werte]), PREF(), { grid: { invert: true } }).grid, { entity: "sensor.netz_power", invert: true });
  gleich("pv.entity allein gibt einen String", W(h, null, { pv: { entity: "sensor.a_power" } }).strings, [{ name: "Sonne", entity: "sensor.a_power" }]);
}
// ---- 10) Wetter und CO₂ ----
{
  const wx = { devices: {}, entities: {}, states: { "weather.zz": { state: "sunny", attributes: {} }, "weather.forecast_home": { state: "rainy", attributes: {} }, "weather.aa": { state: "unavailable", attributes: {} } } };
  const co = geraet("co", "co2signal", "Electricity Maps", [sensor("sensor.em_co2", { klasse: undefined, einheit: "gCO2eq/kWh" }), sensor("sensor.em_fossil", { klasse: undefined, einheit: "%" })]);
  const c = W(ha([wx, co]), null);
  gleich("Wetter und CO₂ gefunden", [c.weather, c.co2], ["weather.forecast_home", { entity: "sensor.em_co2", fossil_entity: "sensor.em_fossil" }]);
  const d = W(ha([wx, co]), null, { weather: false, co2: false }); gleich("Wetter und CO₂ abgeschaltet", [d.weather, d.co2], [null, null]);
}
// ---- 11) Kapazität aus byd_hvs ----
{
  const b = geraet("b", "byd_hvs", "BYD", [sensor("sensor.byd_battery_type", { klasse: undefined, wert: "HVS" }), sensor("sensor.byd_modules", { klasse: undefined, wert: "4" }), sensor("sensor.byd_towers", { klasse: undefined, wert: "2" }), sensor("sensor.byd_state_of_charge", { klasse: "battery", einheit: "%" })]);
  gleich("byd_hvs: Ladestand und Nennkapazität (2 Türme × 4 HVS-Module)", W(ha([b, anlage()]), null).battery.capacity_kwh, 20.48);
}
// ---- 12) Texte: gleiche Schlüssel, gleiche Platzhalter, jeder benutzte Schlüssel da ----
{
  const q = fs.readFileSync(path.join(K, "pv-energiefluss-card.js"), "utf8"), de = Object.keys(EFN_T.de), en = Object.keys(EFN_T.en), pl = (s) => (s.match(/\{\w+\}/g) || []).sort().join();
  gleich("gleiche Schlüssel in Deutsch und Englisch", de.filter((k) => !en.includes(k)).concat(en.filter((k) => !de.includes(k))), []);
  gleich("gleiche Platzhalter", de.filter((k) => k !== "err.obj" && pl(EFN_T.de[k]) !== pl(EFN_T.en[k])), []);
  const benutzt = [...q.matchAll(/(?:\bT|_T|_t)\("([a-z0-9_.-]+)"/g)].map((m) => m[1]).filter((k) => !/[.]$/.test(k));
  gleich("jeder benutzte Text ist da", [...new Set(benutzt)].filter((k) => !de.includes(k)), []);
  gleich("andere Sprachen bekommen Englisch", [efnText("fr", "n.grid"), X.efnSprache({ locale: { language: "fr" } }, null), X.efnSprache({ locale: { language: "de-CH" } }, {}), X.efnSprache({ language: "de" }, { language: "en" })], ["Grid", "en", "de", "en"]);
}
// ---- 13) Falsche Angaben werden genannt ----
{
  const wirft = (c) => { try { efnPruefen(c, "de"); return null; } catch (e) { return e.message.slice(0, 12); } };
  gleich("falsch geformt", [wirft({ grid: "sensor.x" }), wirft({ battery: true }), wirft({ consumers: "sensor.x" }), wirft({ strings: "auto" }), wirft({ battery: false, home: false, consumers: ["auto"] }), wirft({})], ["grid: hier g", "battery: hie", "consumers: h", null, null, null]);
}
// ---- 14) Reiter im Dashboard ----
{
  const S = reg.get("ll-strategy-dashboard-byd-akku"), h = { language: "de" }, K1 = async (c, hass = h) => (await S.generate({ type: "custom:byd-akku", ...c }, hass)).views[0].cards[0];
  const a = await K1({}); gleich("Reiter vorn, geöffnet wird weiter mit Akku", [a.default, a.tabs.map((t) => t.id || t.card.type)], ["akku", ["energiefluss", "custom:pv-statistik-neo-card", "custom:mppt-heatmap-neo-card", "custom:sonnen-vorschau-neo-card", "custom:akku-neo-card"]]);
  gleich("Name nach Sprache", [a.tabs[0].name, (await K1({}, { language: "en" })).tabs[0].name, (await K1({}, { language: "fr" })).tabs[0].name], ["Energiefluss", "Energy flow", "Energy flow"]);
  gleich("ausgeschaltet", (await K1({ energiefluss: false })).tabs, undefined);
  const s = await K1({ energiefluss: "start", energiefluss_karte: { kwp: 9.9, type: "custom:boese" } }); gleich("damit öffnen, Einstellungen der Karte", [s.default, s.tabs[0].card], ["energiefluss", { kwp: 9.9, type: "custom:pv-energiefluss-card" }]);
  const eigen = { type: "custom:reiter-neo-card", tabs: [{ card: { type: "x" } }] };
  gleich("selbst festgelegte Reiter bleiben", (await K1({ card: { tabs: eigen.tabs }, __karte: eigen })).tabs, eigen.tabs);
  gleich("alte Form { type, options }", (await S.generate({ type: "custom:byd-akku", options: { energiefluss: false } }, h)).views[0].cards[0].tabs, undefined);
  gleich("Hinweis-Seite (Karten fehlen) bleibt", fbmMitReiter(bau({ type: "markdown" }), {}, h).views[0].cards, [{ type: "markdown" }]);
  const vorher = S.generate; await import(pathToFileURL(path.join(K, "dashboard-energiefluss.js")) + "?2"); check("zweimal geladen: nur einmal eingehängt", S.generate === vorher);
}
console.log(`${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
