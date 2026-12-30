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
reg.set("ll-strategy-dashboard-byd-akku", class { static shouldRegenerate() { return "1.x"; } static async generate(c) { return bau(c.__karte || { type: "custom:reiter-neo-card", default: "akku" }); } static async getConfigElement() { return {}; } });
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
  gleich("Sprachen, die es nicht gibt, bekommen Englisch", [efnText("sv", "n.grid"), X.efnSprache({ locale: { language: "sv" } }, null), X.efnSprache({ locale: { language: "de-CH" } }, {}), X.efnSprache({ language: "de" }, { language: "en" })], ["Grid", "en", "de", "en"]);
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
  gleich("Name nach Sprache", [a.tabs[0].name, (await K1({}, { language: "en" })).tabs[0].name, (await K1({}, { language: "sv" })).tabs[0].name], ["Energiefluss", "Energy flow", "Energy flow"]);
  gleich("ausgeschaltet", (await K1({ energiefluss: false })).tabs, undefined);
  const s = await K1({ energiefluss: "start", energiefluss_karte: { kwp: 9.9, type: "custom:boese" } }); gleich("damit öffnen, Einstellungen der Karte", [s.default, s.tabs[0].card], ["energiefluss", { kwp: 9.9, type: "custom:pv-energiefluss-card" }]);
  // Start-Reiter gewählt: fester Merker, und eine neue Wahl vergisst je Gerät einmal den angetippten Reiter
  { const lsVor = globalThis.localStorage, L = new Map(); globalThis.localStorage = { getItem: (k) => (L.has(k) ? L.get(k) : null), setItem: (k, v) => L.set(k, String(v)), removeItem: (k) => L.delete(k) };
    // „öffnet“ wie reiter-card.js: zuletzt angetippt (Merker aus key, sonst aus den Namen der Reiter), sonst der Start-Reiter
    const ortVor = globalThis.location, ort = (p) => { globalThis.location = { pathname: `/${p}/0` }; }; ort("a");
    const M = "reiter-card:byd-akku:a", tipp = (id) => L.set(M, id), nach = async (c, karte) => { const k = await K1({ ...c, ...(karte ? { __karte: karte } : {}) }); return [k.default, k.key, L.get(M)]; };
    const merk = (k) => `reiter-card:${k.key || "alt"}`, auf = async (p, c) => { ort(p); const k = await K1(c); return L.get(merk(k)) || k.default; }, tippe = async (p, c, id) => { ort(p); L.set(merk(await K1(c)), id); };
    const mitStart = (d, key) => ({ card: { default: d, ...(key ? { key } : {}) }, energiefluss: false, __karte: { type: "custom:reiter-neo-card", default: d, ...(key ? { key } : {}) } });
    gleich("ohne Wahl: kein eigener Merker, nichts vergessen", [(tipp("x"), await nach({})), [...L.keys()].filter((x) => /start/.test(x))], [["akku", undefined, "x"], []]);
    gleich("neu gewählt: der angetippte ist einmal vergessen", await nach({ energiefluss: "start" }), ["energiefluss", "byd-akku:a", undefined]);
    tipp("akku"); gleich("danach bleibt der angetippte", await nach({ energiefluss: "start" }), ["energiefluss", "byd-akku:a", "akku"]);
    gleich("anderer Start-Reiter von 1.x, ohne eigene Reiter: zählt auch, die Reiter bleiben", [await nach(mitStart("heatmap")), (await K1(mitStart("heatmap"))).tabs], [["heatmap", "byd-akku:a", undefined], undefined]);
    tipp("akku"); gleich("zurück zum ersten: zählt wieder", await nach({ energiefluss: "start" }), ["energiefluss", "byd-akku:a", undefined]);
    tipp("akku"); await nach({}); gleich("Wahl gelöscht und noch einmal getroffen: zählt wieder", await nach({ energiefluss: "start" }), ["energiefluss", "byd-akku:a", undefined]);
    L.set("reiter-card:meiner", "statistik"); gleich("eigener Schlüssel bleibt, die neue Wahl zählt auch dort", [(await nach(mitStart("heatmap", "meiner")))[1], L.get("reiter-card:meiner")], ["meiner", undefined]);
    // Mehrere Dashboards: jedes behält seinen Reiter
    L.clear(); const E = { energiefluss: "start" };
    await auf("a", E); await tippe("a", E, "akku"); const b1 = await auf("b", {}), a1 = await auf("a", E); await auf("b", mitStart("heatmap")); await tippe("b", mitStart("heatmap"), "statistik");
    gleich("zwei Dashboards, das andere ohne oder mit anderer Wahl: jedes behält seinen angetippten Reiter", [b1, a1, await auf("a", E), await auf("b", mitStart("heatmap")), await auf("a", E)], ["akku", "akku", "akku", "statistik", "akku"]);
    gleich("drittes Dashboard mit derselben Wahl neu angelegt: öffnet damit", await auf("c", E), "energiefluss");
    ort("a"); await K1({ ...E, __karte: { type: "markdown" } }); gleich("einmal die Hinweis-Seite (Karten fehlen): der angetippte Reiter bleibt", await auf("a", E), "akku");
    // Vor der ersten Wahl angetippt, gewählt, angetippt, mit dem X geleert
    L.clear(); await tippe("a", {}, "heatmap"); const x0 = await auf("a", {}), x1 = await auf("a", E); await tippe("a", E, "statistik"); const x2 = await auf("a", E), x3 = await auf("a", {}); await tippe("a", {}, "steuerung");
    gleich("Wahl gelöscht: öffnet mit Akku statt mit einem uralten Reiter, danach zählt der angetippte", [x0, x1, x2, x3, await auf("a", {})], ["heatmap", "energiefluss", "statistik", "akku", "steuerung"]);
    gleich("danach wirklich Akku gewählt: zählt", await auf("a", mitStart("akku")), "akku");
    { const ls = globalThis.localStorage; L.clear(); await auf("a", E); await tippe("a", E, "akku"); L.set("byd-akku-start:a", "alt"); globalThis.localStorage = { ...ls, setItem: () => { throw new Error("voll"); } };
      gleich("Speicher voll: der angetippte Reiter bleibt", await auf("a", E), "akku"); globalThis.localStorage = ls; }
    ort("a"); { const k = { type: "custom:reiter-neo-card", default: "heatmap", tabs: [{ card: { type: "x" } }] }; L.clear(); gleich("selbst festgelegte Reiter: kein Merker, nichts vergessen", [(await K1({ card: { default: "heatmap", tabs: k.tabs }, __karte: k })).key, L.size], [undefined, 0]); }
    globalThis.localStorage = { getItem: () => { throw new Error("gesperrt"); } }; gleich("Speicher gesperrt: Dashboard steht trotzdem", (await K1({ energiefluss: "start" })).default, "energiefluss");
    if (lsVor === undefined) delete globalThis.localStorage; else globalThis.localStorage = lsVor;
    if (ortVor === undefined) delete globalThis.location; else globalThis.location = ortVor; }
  gleich("Ansicht Neo3 kommt aus den Einstellungen des Dashboards", (await K1({ energiefluss_karte: { design: "neo3", night_sky: false } })).tabs[0].card, { design: "neo3", night_sky: false, type: "custom:pv-energiefluss-card" });
  const eigen = { type: "custom:reiter-neo-card", tabs: [{ card: { type: "x" } }] };
  gleich("selbst festgelegte Reiter bleiben", (await K1({ card: { tabs: eigen.tabs }, __karte: eigen })).tabs, eigen.tabs);
  gleich("alte Form { type, options }", (await S.generate({ type: "custom:byd-akku", options: { energiefluss: false } }, h)).views[0].cards[0].tabs, undefined);
  gleich("Hinweis-Seite (Karten fehlen) bleibt", fbmMitReiter(bau({ type: "markdown" }), {}, h).views[0].cards, [{ type: "markdown" }]);
  // Verbraucher, Grundlast, Einstrahlung: nur, wenn die Karte etwas zu zeigen hat
  const gefragt = [], hat = { "haus-verbraucher-card": (p) => !!(p && p.device_consumption.length), "haus-grundlast-card": (p, k) => !!k.load, "pv-ertrag-card": () => { throw new Error("kaputt"); } };
  for (const [n, f] of Object.entries(hat)) reg.set(n, class { static async hatDaten(hass, p, k) { gefragt.push([n, k]); return f(p, k); } });
  let rufe = 0; const mit = (o = {}) => ({ language: "de", callWS: async () => { rufe++; return PREF({ device_consumption: [{ stat_consumption: "sensor.wm" }] }); }, ...o }), ids = async (c, hass) => ((await K1(c, hass)).tabs || []).map((t) => t.id).filter(Boolean), leise = console.warn; console.warn = () => {};
  gleich("Verbraucher mit Daten, Grundlast ohne, Einstrahlung wirft: Dashboard steht trotzdem", await ids({}, mit()), ["energiefluss", "verbraucher"]);
  gleich("die Karte sieht ihre Einstellungen", [await ids({ grundlast_karte: { load: "sensor.x" } }, mit()), gefragt.at(-2)], [["energiefluss", "verbraucher", "grundlast"], ["haus-grundlast-card", { type: "custom:haus-grundlast-card", load: "sensor.x" }]]);
  gleich("immer, nie, ohne Energiefluss", [await ids({ einstrahlung: true, verbraucher: false }, mit()), await ids({ energiefluss: false }, mit()), await ids({ energiefluss: "start", verbraucher: false }, mit())], [["energiefluss", "einstrahlung"], ["verbraucher"], ["energiefluss"]]);
  { const k = await K1({ energiefluss: false }, mit()); gleich("ohne Energiefluss: die Reiter von 1.x davor, geöffnet wird weiter mit Akku", [k.default, k.tabs.length, k.tabs.at(-1)], ["akku", 5, { id: "verbraucher", name: "Verbraucher", card: { type: "custom:haus-verbraucher-card" } }]); }
  gleich("Energie-Einstellungen antworten nicht: die letzten gelten", await ids({}, mit({ callWS: async () => { throw new Error("weg"); } })), ["energiefluss", "verbraucher"]);
  rufe = 0; gleich("alles aus oder eigene Reiter: keine Frage an Home Assistant", [await ids({ verbraucher: false, grundlast: false, einstrahlung: false }, mit()), await ids({ card: { tabs: eigen.tabs }, __karte: eigen }, mit()), rufe], [["energiefluss"], [], 0]);
  gleich("Reiter schon da: nicht doppelt", fbmMitReiter(bau({ type: "custom:reiter-neo-card", tabs: [{ card: { type: "custom:haus-verbraucher-card" } }] }), { energiefluss: false }, h, ["verbraucher"]).views[0].cards[0].tabs.length, 1);
  gleich("Texte des Dashboards: gleiche Schlüssel", Object.keys(X.FBM_D.de), Object.keys(X.FBM_D.en));
  console.warn = leise; for (const n of Object.keys(hat)) reg.delete(n);
  // same_as: Reiter samt Einstellungen einer anderen Seite (Z-138)
  {
    const leise2 = console.warn; let gewarnt = 0; console.warn = () => { gewarnt++; };
    const RK = { type: "custom:reiter-neo-card", default: "heatmap", key: "alt", back: true, grid_options: { columns: 12 }, tabs: [{ card: { type: "custom:akku-neo-card", soc_decimals: 0 } }, { id: "eigen", name: "Mein", card: { type: "custom:x", kwp: 9 } }] };
    const SEITEN = { null: { title: "Zuhause", views: [{ title: "Leer", cards: [{ type: "entities" }] }, { title: "Solar", path: "solar", type: "sections", sections: [{ cards: [{ type: "vertical-stack", cards: [RK] }] }] }] },
      extra: { views: [{ cards: [{ ...RK, type: "custom:reiter-neo3-card" }] }, { path: "2", title: "Klassisch", cards: [{ ...RK, type: "custom:reiter-card" }] }, { path: "ohne", cards: [{ type: "custom:reiter-neo-card" }] }] }, "byd-akku": { strategy: { type: "custom:byd-akku" } } };
    const hw = { language: "de", callWS: async (m) => { if (m.type === "lovelace/dashboards/list") return [{ url_path: "extra", title: "Extra" }, { url_path: "byd-akku", title: "BYD Akku" }, { url_path: "weg", title: "Weg" }]; if (m.type === "lovelace/config" && SEITEN[m.url_path]) return JSON.parse(J(SEITEN[m.url_path])); throw new Error(m.type); } };
    const { back, grid_options, ...rest } = RK, k1 = await K1({ same_as: "/lovelace/solar", energiefluss: true }, hw);
    gleich("same_as: genau die Reiter der Seite samt Einstellungen, geöffnet wird mit Akku", k1, { ...rest, default: "akku", key: "byd-akku:" });
    gleich("same_as: „Beim Öffnen“ des Dashboards zählt, nicht das der Seite", (await K1({ same_as: "lovelace/solar", card: { default: "statistik" } }, hw)).default, "statistik");
    gleich("same_as: Seite nach Nummer oder Name, auch Neo 3 und die klassische Reiter-Karte", [(await K1({ same_as: "/extra/0" }, hw)).type, (await K1({ same_as: "/extra/2" }, hw)).type], ["custom:reiter-neo3-card", "custom:reiter-card"]);
    gleich("same_as: danach baut Home Assistant nicht wegen neuer Entitäten neu", S.shouldRegenerate({ same_as: "/extra/2" }, {}, {}), false);
    gewarnt = 0; gleich("same_as: Seite ohne Reiter, unbekannt, kein Pfad: das eigene Dashboard, mit Energiefluss", [(await ids({ same_as: "/extra/ohne" }, hw)), (await ids({ same_as: "/weg/0" }, hw)), (await ids({ same_as: "solar" }, hw)), gewarnt], [["energiefluss"], ["energiefluss"], ["energiefluss"], 2]);
    gleich("same_as: danach entscheidet wieder 1.x über den Neubau", S.shouldRegenerate({ same_as: "/weg/0" }, {}, {}), "1.x");
    gleich("same_as: Karten des Pakets fehlen: Hinweis bleibt", (await S.generate({ same_as: "/lovelace/solar", __karte: { type: "markdown" } }, hw)).views[0].cards, [{ type: "markdown" }]);
    gleich("Auswahl im Formular: alle Seiten mit einer Reiter-Karte", await X.fbmSeiten(hw), [{ value: "/lovelace/solar", label: "Zuhause – Solar" }, { value: "/extra/0", label: "Extra – 1" }, { value: "/extra/2", label: "Extra – Klassisch" }]);
    gleich("Auswahl im Formular: Home Assistant antwortet nicht", await X.fbmSeiten({ callWS: async () => { throw new Error("weg"); } }), []);
    console.warn = leise2;
  }
  const vorher = S.generate; await import(pathToFileURL(path.join(K, "dashboard-energiefluss.js")) + "?2"); check("zweimal geladen: nur einmal eingehängt", S.generate === vorher);
}
// ---- 15) Ansicht Neo2 oder Neo3 ----
{
  const K = X.PvEnergieflussCard.prototype, h = ha([anlage(), speicher()]), F = efnFinden(h, null), N3 = ["battery_origin", "night_sky", "peak_icons", "clear_labels"];
  const nutzen = (raw, extra = {}) => { const k = Object.assign(Object.create(K), { _raw: { type: "x", ...raw }, _found: F, _l: "de", _peaks: new Map(), _hass: h, _loadPins: () => new Set(), _render: () => {}, ...extra }); k._use(); return k; };
  const an = (raw) => { const c = nutzen(raw)._config; return [c.design, N3.map((k) => (c[k] ? 1 : 0)).join("")]; };
  gleich("ohne Angabe bleibt Neo2", an({}), ["neo2", "0000"]);
  gleich("Neo3 schaltet alle vier Neuerungen ein", an({ design: "neo3" }), ["neo3", "1111"]);
  gleich("Neo3, eine Neuerung aus", an({ design: "neo3", peak_icons: false }), ["neo3", "1101"]);
  gleich("Neo2, eine Neuerung an", an({ battery_origin: true }), ["neo2", "1000"]);
  gleich("Neo3 ohne Akku: keine Herkunft, kein Akku-Ausblick", an({ design: "neo3", battery: false }), ["neo3", "0011"]);
  gleich("design falsch geschrieben", [(() => { try { efnPruefen({ design: "neo4" }, "de"); return 0; } catch (e) { return e.message; } })(), (() => { try { efnPruefen({ design: "neo4" }, "en"); return 0; } catch (e) { return e.message; } })()], [EFN_T.de["err.design"], EFN_T.en["err.design"]]);
  { // Neo2 holt nichts zusätzlich
    let n = 0; const k = nutzen({}, { _fetchHist: () => n++, _fetchFive: () => n++ }); k._fetchNeo3(); const vorher = n; const m = nutzen({ design: "neo3" }, { _fetchHist: () => n++, _fetchFive: () => n++ }); m._fetchNeo3();
    gleich("Neo2 fragt keine Verlaufswerte ab, Neo3 zwei Mal", [vorher, n], [0, 2]);
  }
  { // anderer Akku: alte Verlaufswerte zählen nicht mehr
    const k = nutzen({ design: "neo3" }); k._hist = { q: 0.4 }; k._use(); const a = !!k._hist; k._raw.battery = { soc_entity: "sensor.anderer" }; k._use(); gleich("anderer Ladestand-Sensor: Verlauf neu holen", [a, k._hist], [true, null]);
  }
  gleich("geplante Strings in einer Zeile", nutzen({ design: "neo3" })._legendList([{ name: "MPPT 1", entity: "a" }, { name: "MPPT 3" }, { name: "MPPT 4", planned: "2027" }]).map(({ s, i }) => [s.name, s.planned || null, i]), [["MPPT 1", null, 0], ["MPPT 3 + 4", "geplant / 2027", 1]]);

  // ---- 16) Netzanteil im Akku ----
  const mix = (m, soc, o) => K._mixStep.call(Object.create(K), m, soc, { pv: 0, imp: 0, exp: 0, bin: 0, bout: 0, ...o }, 10), rund = (m) => [+m.q.toFixed(3), +m.u.toFixed(3)];
  gleich("Rundungsrest unter null: kein „-0,0“, echte Werte unverändert", [-1e-15, -0, -0.04, 0, null, 0.05, 7.9, -0.3].map((v) => K._fmtK(v, "de", false)), ["0,0", "0,0", "0,0", "0,0", "0,0", "0,1", "7,9", "-0,3"]);
  gleich("5 kWh Sonne im Akku, 5 kWh aus dem Netz dazu: halb Netz", rund(mix({ q: 0, u: 0 }, 50, { imp: 5, bin: 5 })), [0.5, 0]);
  gleich("Laden mit Sonne senkt den Netzanteil", rund(mix({ q: 0.5, u: 0 }, 50, { pv: 5, bin: 5 })), [0.25, 0]);
  gleich("Entladen ändert die Mischung nicht", rund(mix({ q: 0.3, u: 0.1 }, 50, { bout: 3 })), [0.3, 0.1]);
  gleich("unbekannter Anfang wird durch Laden kleiner", rund(mix({ q: 0, u: 1 }, 10, { pv: 9, bin: 9 })), [0, 0.1]);
  gleich("Haus 2, Sonne 4, Netz 1, Akku +3: 2 aus der Sonne, 1 aus dem Netz", rund(mix({ q: 0, u: 0 }, 0, { pv: 4, imp: 1, bin: 3 })), [0.333, 0]);

  // ---- 17) Ausblick in der Nacht ----
  const jetzt = Date.now(), prof = Array(24).fill(0.5), sim = (t, H, std = 10) => K._nightSim.call(Object.assign(Object.create(K), { _hist: H, _t: { ok: { bat: true }, reserve: 10, ...t } }), { a: jetzt - 36e5, b: jetzt + std * 36e5 });
  const H = { k100: 10, prof };
  { const s = sim({ soc: 30, bat: 500 }, H); gleich("20 % über der Reserve bei 0,5 kW: leer in 4 Stunden", [s.kind, Math.round((s.empty - jetzt) / 36e4) / 10], ["use", 4]); }
  { const s = sim({ soc: 80, bat: 500 }, H); gleich("reicht bis zum Aufgang: 80 % − 10 h × 5 %", [s.kind, s.empty === undefined, Math.round(s.end)], ["use", true, 30]); }
  { const s = sim({ soc: 50, bat: -2500 }, H); gleich("lädt mit 2,5 kW: voll in 2 Stunden", [s.kind, Math.round((s.full - jetzt) / 36e4) / 10], ["charge", 2]); }
  gleich("an der Reserve", sim({ soc: 10, bat: 0 }, H).kind, "empty");
  gleich("gehalten", sim({ soc: 60, bat: 0 }, H).kind, "hold");
  gleich("ohne Verbrauch je Uhrzeit, ohne Kapazität oder ohne Ladestand: kein Ausblick", [sim({ soc: 60, bat: 500 }, { k100: 10, prof: null }), sim({ soc: 60, bat: 500 }, { k100: null, prof }), sim({ soc: null, bat: 500 }, H), sim({ soc: 60, bat: 500 }, null)], [null, null, null, null]);

  // ---- 18) Formular ----
  const E = X.PvEnergieflussEditor.prototype, form = (c) => { const e = Object.assign(Object.create(E), { _c: { type: "x", ...c }, _F: F, _h: h, _l: "de", _draw: () => {}, dispatchEvent: () => {} }); return { e, tippen: (o) => { e._changed({ ...e._form(), ...o }); const { type, ...r } = e._c; return r; }, felder: () => e._schema(e._form()) }; };
  globalThis.CustomEvent = globalThis.CustomEvent || class { constructor(t, o) { Object.assign(this, { type: t }, o); } };
  { const f = form({}); gleich("Formular: Auswahl steht ganz oben, Neuerungen erst mit Neo3", [f.felder()[0].name, f.felder()[0].selector.select.options.map((x) => x.value), f.felder().length], ["design", ["neo2", "neo3"], 6]);
    gleich("Neo3 wählen schreibt nur design", f.tippen({ design: "neo3" }), { design: "neo3" }); const s = f.felder(); gleich("dann stehen die vier Neuerungen da, eingeschaltet", [s.length, s[1].schema.map((x) => x.name), N3.every((k) => f.e._form()[k])], [7, N3, true]);
    gleich("eine Neuerung ausschalten und wieder an", [f.tippen({ night_sky: false }), f.tippen({ night_sky: true })], [{ design: "neo3", night_sky: false }, { design: "neo3" }]);
    gleich("zurück auf Neo2 räumt auf", f.tippen({ design: "neo2" }), {}); }
  { const f = form({}); gleich("0,8 kWp tippen: die 0 bleibt im Feld, bis die Zahl fertig ist", [f.tippen({ kwp_0: 0 }), f.e._form().kwp_0, f.tippen({ kwp_0: 0.8 }), f.e._form().kwp_0, f.tippen({ kwp_0: undefined }), f.e._form().kwp_0], [{}, 0, { kwp: f.e._schema(f.e._form()).flatMap((x) => x.schema || []).filter((x) => /^kwp_/.test(x.name)).map((x, i) => (i ? 0 : 0.8)).reduce((x, y, i, A) => (A.length > 1 ? A : A[0])) }, 0.8, {}, undefined]);
    f.tippen({ kwp_0: 0 }); f.e.setConfig({ type: "x" }); gleich("dieselben Einstellungen zurück von Home Assistant: die 0 bleibt", f.e._form().kwp_0, 0); f.e.setConfig({ type: "x", title: "Neu" }); gleich("andere Einstellungen von außen: die 0 ist weg", f.e._form().kwp_0, undefined); }
  gleich("ohne Akku fehlen Herkunft und Nachthimmel", form({ design: "neo3", battery: false }).felder()[1].schema.map((x) => x.name), ["peak_icons", "clear_labels"]);
  gleich("jedes neue Feld hat Name und Erklärung", ["design", ...N3].filter((k) => ["de", "en"].some((l) => !EFN_T[l]["ed." + k] || !EFN_T[l][`ed.${k}_h`])), []);
}
// ---- Sonnenauf- und -untergang: kein kurzer Rücksprung auf Tag gleich nach dem Untergang (aus PV_neo3 0.2.0) ----
{
  const K = X.PvEnergieflussCard.prototype, jetzt = Date.now;
  const um = (h, m, tag = 21) => new Date(2026, 11, tag, h, m).getTime(), iso = (t) => new Date(t).toISOString();
  const k = Object.create(K);
  k._config = {};
  const sonne = (zustand, auf, unter) => { k._hass = { states: { "sun.sun": { state: zustand, attributes: { next_rising: iso(auf), next_setting: iso(unter) } } } }; };
  try {
    Date.now = () => um(15, 0);
    sonne("above_horizon", um(7, 45, 22), um(16, 20));
    gleich("am Tag: Untergang von heute", k._dayTimes().set, um(16, 20));
    Date.now = () => um(16, 21);
    sonne("below_horizon", um(7, 45, 22), um(16, 22, 22));
    gleich("gleich nach dem Untergang: weiter der echte von heute, nicht morgen − 24 h", k._dayTimes().set, um(16, 20));
    const f = Object.create(K);
    f._config = {}; f._hass = k._hass;
    gleich("erst nach dem Untergang geöffnet: morgen − 24 h wie bisher", f._dayTimes().set, um(16, 22));
    Date.now = () => um(3, 0, 22);
    sonne("below_horizon", um(7, 45, 22), um(16, 22, 22));
    gleich("nach Mitternacht: der neue Tag", J(k._dayTimes()), J({ rise: um(7, 45, 22), set: um(16, 22, 22) }));
  } finally {
    Date.now = jetzt;
  }
}
// ---- 19) Neo3: eigene Klasse über Neo2, Tag und Nacht als Seiten, Mond, Rückblick über 24 Stunden (aus PV_neo3 0.3.0) ----
{
  const { PvEnergieflussCard: A, PvEnergieflussNeo3: B, efnMoon, efnMoonLit } = X, h = ha([anlage(), speicher()]), F = efnFinden(h, null), jetzt = Date.now, STD = 36e5;
  const nutzen = (raw, extra = {}) => { const k = Object.assign(Object.create(A.prototype), { _raw: { type: "x", ...raw }, _found: F, _l: "de", _peaks: new Map(), _hass: h, _loadPins: () => new Set(), _render: () => {}, ...extra }); k._use(); return k; };
  gleich("angemeldet ist nur eine Karte (und ihr Formular)", [...reg.keys()].filter((n) => n.startsWith("pv-energiefluss")), ["pv-energiefluss-card", "pv-energiefluss-card-editor"]);
  { // Umstellen bei laufendem Betrieb: ein Rückblick endet, nichts von der anderen Ansicht bleibt liegen
    const k = nutzen({}), neo3 = () => k instanceof B, zustand = () => [neo3(), k._rp, k._rpData, k._pgs, k._prev];
    const vorher = neo3(); k._rp = { t: 1 }; k._rpData = { at: 1 }; k._raw.design = "neo3"; k._use(); gleich("Neo2 → Neo3 im Rückblick", [vorher, ...zustand()], [false, true, null, null, null, null]);
    k._rp = { t: 1 }; k._pgs = [{}, {}]; k._prev = {}; k._use(); gleich("gleiche Ansicht, andere Einstellung: Rückblick bleibt", [neo3(), !!k._rp, !!k._pgs], [true, true, true]);
    delete k._raw.design; k._use(); gleich("Neo3 → Neo2 im Rückblick", zustand(), [false, null, null, null, null]);
    k._raw.night_sky = true; k._use(); gleich("einzelner Schalter ohne Neo3: Zeichnung und Bedienung von Neo2", neo3(), false);
  }
  // Tag und Nacht als Seiten: 48 Stunden in 10-Minuten-Schritten, Aufgang 7:45, Untergang 16:20
  const um = (std, m = 0, tag = 21) => new Date(2026, 11, tag, std, m).getTime(), iso = (t) => new Date(t).toISOString(), G = { W: 980 }, Q = { x0: 40, x1: 940, y0: 230, cx: 490, cy: -150 };
  const karte = (raw, sonne = true) => { const k = nutzen({ design: "neo3", ...raw }); k._G = G; k._arcQ = Q; k._hass = { states: sonne ? { "sun.sun": { state: "above_horizon", attributes: { next_rising: iso(um(7, 45, 22)), next_setting: iso(um(16, 20)) } } } : {} }; return k; };
  const lauf = (k) => { const S = []; let fehler = ""; for (let t = um(13, 0, 19); t <= um(13); t += 6e5) { const p = k._pageAt(t), v = S[S.length - 1], x = k._pageX(p, t); if (!(t >= p.a && t <= p.b)) fehler = fehler || `${new Date(t)} nicht auf Seite ${p.n}`; if (!(x >= -0.01 && x <= G.W + 0.01)) fehler = fehler || `x ${x}`; if (p.kind === "day" && !p.flat && t > p.rise && t < p.set && Math.abs(k._pageT(p, x) - t) > 1000) fehler = fehler || "Stelle und Zeit passen nicht zusammen";
      if (!v || v.n !== p.n) { if (v && (p.n !== v.n + 1 || Math.abs(p.a - v.b) > 1000)) fehler = fehler || `Lücke zwischen ${v.n} und ${p.n}`; S.push(p); } } return { S, fehler }; };
  try {
    Date.now = () => um(13);
    { const { S, fehler } = lauf(karte({})); gleich("Seiten: Tag, Nacht, Tag, Nacht, Tag ohne Lücke", [S.map((p) => p.kind).join(), fehler], ["day,night,day,night,day", ""]); gleich("gerade Nummer = Tag", S.every((p) => (p.n % 2 === 0) === (p.kind === "day")), true); }
    { const { S, fehler } = lauf(karte({ night_sky: false })); gleich("ohne Nachthimmel: drei Tage, Mitternacht bis Mitternacht", [S.length, S.every((p) => p.full && new Date(p.a).getHours() === 0 && new Date(p.b).getHours() === 0), fehler], [3, true, ""]); }
    { const k = karte({}, false), { S, fehler } = lauf(k); gleich("ohne sun.sun: flache Tage, kein Fehler", [S.length, S.every((p) => p.flat), k._sunTimes(), fehler], [3, true, null, ""]); }
    { const k = karte({}); gleich("Rückblick: höchstens 24 Stunden zurück, nie in die Zukunft", [k._rpClamp(um(13) - 40 * STD), k._rpClamp(um(20))].map((t) => (um(13) - t) / STD), [24, 0]);
      gleich("Verlauf: Neo2 ab Mitternacht, Neo3 über 24 Stunden", [nutzen({})._rpVon(um(13)), k._rpVon(um(13))].map((t) => (um(13) - t) / STD), [13, 24.25]); }
  } finally { Date.now = jetzt; }
  // Mond: Sonnenfinsternis = Neumond, Mondfinsternis = Vollmond (Zeiten von Neu- und Vollmond in UTC)
  const nah = (iso0, soll) => { const p = efnMoon(Date.parse(iso0)); let d = Math.abs(p - soll); d = Math.min(d, 1 - d); return d * 29.53 * 24; };
  const NEUM = ["2024-04-08T18:21Z", "2024-10-02T18:49Z", "2025-03-29T10:58Z", "2025-09-21T19:54Z", "2026-02-17T12:01Z", "2026-08-12T17:37Z"], VOLL = ["2024-03-25T07:00Z", "2025-03-14T06:55Z", "2025-09-07T18:09Z", "2026-03-03T11:38Z", "2026-08-28T04:18Z"];
  const ab = [...NEUM.map((t) => nah(t, 0)), ...VOLL.map((t) => nah(t, 0.5))]; check("Mondphase stimmt an elf Finsternissen auf eine Stunde", Math.max(...ab) < 1, ab.map((x) => x.toFixed(2)).join(" "));
  gleich("beleuchtet: Neumond 0, Viertel halb, Vollmond ganz", [0, 0.25, 0.5, 0.75].map((p) => Math.round(efnMoonLit(p) * 100)), [0, 50, 100, 50]);
  const text = (l) => [0, 0.1, 0.25, 0.4, 0.5, 0.6, 0.75, 0.9].map((p) => nutzen({ design: "neo3" }, { _l: l })._moonText(p));
  gleich("Mond auf Deutsch", text("de"), ["Neumond", "zunehmend 10 %", "Halbmond, zunehmend", "zunehmend 90 %", "Vollmond", "abnehmend 90 %", "Halbmond, abnehmend", "abnehmend 10 %"]);
  gleich("Mond auf Englisch", text("en"), ["New moon", "waxing 10%", "First quarter", "waxing 90%", "Full moon", "waning 90%", "Last quarter", "waning 10%"]);
  { // zwei Akkus: Mittel der Ladestände, nur wo beide einen Wert haben
    const k = nutzen({}), st = { a: [{ start: 1, mean: 40 }, { start: 2, mean: 50 }, { start: 3, mean: null }], b: [{ start: 2, mean: 70 }, { start: 3, mean: 80 }] };
    gleich("Ladestand-Verlauf: ein Akku, zwei Akkus, keiner", [k._means(st, "a"), k._means(st, ["a", "b"]), k._means(st, "c")], [[[1, 40], [2, 50]], [[2, 60]], []]);
  }
}
// ---- 20) Neo3: andere Zeitzone als die Anlage, hoher Norden, Zeitumstellung, Sensoren ohne Verlauf ----
{
  const { PvEnergieflussCard: A } = X, h = ha([anlage(), speicher()]), F = efnFinden(h, null), jetzt = Date.now, zone = process.env.TZ, STD = 36e5, iso = (t) => new Date(t).toISOString();
  const karte = (T, auf, unter, raw = {}) => { // auf/unter: nächster Auf- und Untergang nach T
    const k = Object.assign(Object.create(A.prototype), { _raw: { type: "x", design: "neo3", ...raw }, _found: F, _l: "de", _peaks: new Map(), _hass: h, _loadPins: () => new Set(), _render: () => {}, _kick: () => {} });
    k._use(); k._G = { W: 980 }; k._arcQ = { x0: 40, x1: 940, y0: 230, cx: 490, cy: -150 };
    k._hass = { states: { "sun.sun": { state: "above_horizon", attributes: { next_rising: iso(auf), next_setting: iso(unter) } } }, config: { latitude: 48 } };
    Date.now = () => T;
    return k;
  };
  const seite = (k, t) => { const p = k._pageAt(t); return [p.kind, !p.flat, t >= p.a && t <= p.b]; };
  try {
    { // Anlage in Mitteleuropa im Juni, der Browser steht auf New York: Aufgang 23:03, Untergang 15:05 des nächsten Kalendertags
      process.env.TZ = "America/New_York";
      const T = Date.parse("2026-06-15T14:00:00+02:00"), k = karte(T, Date.parse("2026-06-16T05:03:00+02:00"), Date.parse("2026-06-15T21:05:00+02:00"));
      gleich("andere Zeitzone: mittags Tag, nachts Nacht, gestern Tag", [T, T - 12 * STD, T - 23 * STD].map((t) => seite(k, t)), [["day", true, true], ["night", true, true], ["day", true, true]]);
      gleich("andere Zeitzone: Sonne am Mittag oben", k._rpElev(T) > 60, true);
      const o = karte(T, Date.parse("2026-06-16T05:03:00+02:00"), Date.parse("2026-06-15T21:05:00+02:00"), { night_sky: false }), q = o._pageAt(T), v = o._pageAt(T - 20 * STD);
      gleich("andere Zeitzone ohne Nachthimmel: ganze Tage, der helle Teil in der Mitte", [q.full && !q.flat, T >= q.rise && T <= q.set, q.b - q.a === 24 * STD, Math.abs(q.rise - q.a - (q.b - q.set)) < 1, v.n === q.n - 1 && v.b === q.a], [true, true, true, true, true]);
      Date.now = () => T + 9.5 * STD; k._dtC = null; k._hass.states["sun.sun"].attributes = { next_rising: "2026-06-16T03:03:00Z", next_setting: "2026-06-16T19:05:00Z" };
      gleich("andere Zeitzone, nachts: die Nacht von Untergang bis Aufgang", Object.values(k._nightNow(true)).map(iso), ["2026-06-15T19:05:00.000Z", "2026-06-16T03:03:00.000Z"]);
    }
    { // Neuseeland am Tag nach der Zeitumstellung
      process.env.TZ = "Pacific/Auckland";
      const T = Date.parse("2026-09-28T10:00:00+13:00"), k = karte(T, Date.parse("2026-09-29T06:59:00+13:00"), Date.parse("2026-09-28T19:21:00+13:00"));
      gleich("Zeitumstellung: gestern 13 Uhr ist Tag", seite(k, T - 21 * STD), ["day", true, true]);
      const nr = []; for (let i = 0; i < 365; i++) nr.push(k._dayNo(new Date(2026, 0, 1 + i, 9).getTime())); gleich("Tagesnummern laufen über das Jahr ohne Lücke", nr.every((n, i) => !i || n === nr[i - 1] + 1), true);
    }
    process.env.TZ = "Europe/Vienna";
    { // Polarnacht: nächster Aufgang erst in drei Wochen
      const T = Date.parse("2026-12-21T12:00:00+01:00"), k = karte(T, Date.parse("2027-01-14T11:34:00+01:00"), Date.parse("2027-01-14T12:11:00+01:00"));
      gleich("Polarnacht: flache Seite, keine erfundene Sonnenhöhe, keine Nacht bis Jänner", [k._pageAt(T).flat, k._pageAt(T - 8 * STD).flat, k._rpElev(T - 8 * STD), k._nightNow(true)], [true, true, null, null]);
    }
    { // erste Stunde nach der Umstellung im März: 24 Stunden zurück ist vorgestern
      const T = Date.parse("2026-03-30T00:10:00+02:00"), k = karte(T, Date.parse("2026-03-30T06:46:00+02:00"), Date.parse("2026-03-30T19:32:00+02:00")), rufe = [];
      const ids = { pv: ["pv"], imp: [], exp: [], bin: [], bout: [] }; let gefragt = 0;
      k._energyIds = async () => { gefragt++; return ids; }; k._hass.callWS = async (m) => { rufe.push(m); return {}; };
      await k._fetchPrev(); gleich("März: gestern wird ab Samstag 0 Uhr geholt", rufe.map((m) => iso(Date.parse(m.start_time))), ["2026-03-27T23:00:00.000Z"]);
      await k._fetchPrev(); gleich("gestern wird einmal je Tag geholt", rufe.length, 1);
      k._config.energy_today = false; k._config.battery = { soc_entity: "soc" }; k._prevAt = 0;
      await k._fetchPrev(); gleich("ohne Balken „heute“ kommt nur der Ladestand", [rufe.length, rufe[1].statistic_ids, gefragt], [2, ["soc"], 1]);
      k._config.battery = null; k._prev = null; k._prevAt = 0;
      await k._fetchPrev(); gleich("nichts zu holen: keine leere Abfrage", [rufe.length, !!k._prev], [2, true]);
    }
    { // Sensor, den es erst seit heute gibt
      const T = Date.parse("2026-12-18T17:30:00+01:00"), k = karte(T, T + 14 * STD, T + 23 * STD), m0 = T - 4 * STD;
      k._hass.states["sensor.neu"] = { entity_id: "sensor.neu", state: "2.5", attributes: { unit_of_measurement: "kW" } };
      k._rp = { data: { mean: new Map([["sensor.neu", [[m0, 3000], [m0 + 3e5, 3100]]]]), step: new Map([["sensor.prog", [[m0, "Eco"]]]]) } };
      gleich("vor dem ersten Wert: unbekannt statt erfunden", [m0 - 20 * STD, m0 - 6e5, m0].map((t) => k._rpState("sensor.neu", t).state), ["unknown", "3000", "3000"]);
      gleich("dasselbe für Zustände", [m0 - 20 * STD, m0 + STD].map((t) => k._rpState("sensor.prog", t).state), ["unknown", "Eco"]);
    }
    { // Füll-Modus: solange die Leiste zuklappt, bleibt die Zeichnung stehen
      const T = Date.parse("2026-12-18T13:00:00+01:00"), h = (rp, fill, hoch, raw = {}) => { const k = karte(T, T + 19 * STD, T + 3 * STD, raw); k._rp = rp; k._card = { classList: { contains: (x) => x === "fill" && fill } }; k._rpRow = { box: { getBoundingClientRect: () => ({ height: hoch }) } }; return k._haelt(); };
      gleich("Zeichnung hält: Rückblick, Leiste klappt zu, Leiste zu, ohne Füll-Modus, Neo2", [h({}, true, 38), h(null, true, 12), h(null, true, 0), h(null, false, 12), h(null, true, 12, { design: "neo2" })], [true, true, false, false, false]);
    }
    { // Mond am Horizont: Uhrzeit und Schild weichen aus. Stößt die Uhrzeit ans Schild, blendet sie sich aus; das Schild bleibt neben dem Ring des Sonnenknotens
      const T = Date.parse("2026-12-18T16:40:00+01:00");
      const el = (x, y, text, an, breite = 34) => ({ textContent: text, style: { display: "" }, setAttribute() {}, getAttribute: (n) => ({ x: String(x), y: String(y), "text-anchor": an })[n], getComputedTextLength() { return this.style.display === "none" ? 0 : breite; } });
      // hohe Darstellung am Handy: Himmel von 64 bis 336, Hausmitte 200. std: Stunden nach 16:40, x: Mitte des Schilds, b: gezeichnete Breite
      const bau = (std, x, { mitte = false, b = 60, zu = false } = {}) => {
        const k = karte(T, T + 15 * STD, T + 23.6 * STD); k._dtC = { day: new Date(2026, 11, 18).getTime(), rise: T - 9 * STD, set: T - 0.3 * STD }; Date.now = () => T + std * STD;
        k._G = { W: 400, wide: false, f: { tiny: 10.5 }, pv: { x: 200, y: 142, r: 44, rw: 6 } }; k._arcQ = { x0: 64, y0: 92, cx: 200, cy: -60, x1: 336, y1: 92 };
        const p = k._pg = k._pageAt(Date.now()), y = mitte ? 83 : 105, S = { n: p.n, page: p, moonR: 11, lit: [], litClip: el(), halo: el(), riseT: el(64, y, "↓ 16:22", mitte ? "middle" : "start"), setT: el(336, y, "07:40 ↑", mitte ? "middle" : "end"), nv: { lbl: el(x, 105, "Schild", "middle", b) }, nvLeg: null };
        S.schild = x == null ? null : { x, y: 105, w: b * 1.25, haus: 24, frei: [50, 50] }; if (zu) S.riseT.style.display = S.setT.style.display = "none";
        k._txt = k._paintMoonText = () => {}; k._attr = (e, n, v) => { if (e && n === "transform") e.t = parseFloat(v.slice(10)); };
        k._paintMarks(S, 0, 0);
        return { k, S, an: () => [S.riseT, S.setT].map((e) => e.style.display !== "none"), lage: () => [S.schild.x + S.nv.lbl.t - b / 2, S.schild.x + S.nv.lbl.t + b / 2].map(Math.round) };
      };
      gleich("Uhrzeit des Untergangs: Schild nah, Schild weiter weg, kein Schild, Mond schon oben", [bau(0, 146), bau(0, 170), bau(0, null), bau(5, 146)].map((q) => q.an()[0]), [false, true, true, true]);
      gleich("Uhrzeit des Aufgangs am Morgen: Schild nah, Schild weiter weg", [bau(14.9, 262), bau(14.9, 262, { b: 20 })].map((q) => q.an()[1]), [false, true]);
      gleich("Langes Schild am Abend und am Morgen: neben dem Mond, nicht auf dem Ring", [bau(-0.29, 117.2, { b: 93 }).lage(), bau(14.99, 282.8, { b: 93 }).lage()], [[75, 168], [232, 325]]);
      gleich("Schild bleibt stehen, wenn der Mond nicht im Weg ist", [bau(12.5, 262).lage(), bau(14.9, 262).lage()], [[232, 292], [232, 292]]);
      { const q = bau(-0.29, null, { b: 93 }); q.S.schild = { x: 117.2, y: 105, w: 116, haus: 24, frei: [0, 50] }; q.k._nightRow(q.S); gleich("Neues Schild steht gleich richtig, ohne auf den nächsten Schritt des Monds zu warten", q.lage(), [75, 168]); }
      { const q = bau(5, 136), s = () => { q.k._nightRow(q.S); return q.an()[0]; }, f = [q.an()[0]]; for (const x of [130, 136, 131, 136, 145]) { q.S.schild.x = x; f.push(s()); } gleich("Uhrzeit blinkt nicht, wenn das Schild leicht hin und her wandert", f, [true, false, false, false, false, true]); }
      gleich("Breite einer ausgeblendeten Uhrzeit stimmt trotzdem", bau(14.4, 262, { mitte: true, zu: true }).S.setT.t, bau(14.4, 262, { mitte: true }).S.setT.t);
    }
    { // Uhrzeit im Format aus dem HA-Profil
      const T = Date.parse("2026-12-18T21:05:00+01:00"), k = karte(T, T + 10 * STD, T + 19 * STD), u = (lang, f) => { k._hass = { language: lang, locale: { language: lang, time_format: f } }; return k._clock(T, lang).replace(/\u202f/g, " "); };
      gleich("Uhrzeit nach Sprache, 12 und 24 Stunden", ["de", "en"].flatMap((l) => [undefined, "language", "12", "24"].map((f) => u(l, f))), ["21:05", "21:05", "09:05 PM", "21:05", "09:05 PM", "09:05 PM", "09:05 PM", "21:05"]);
      const geraet = new Date(2023, 0, 1, 22).toLocaleTimeString().includes("10") ? "09:05 PM" : "21:05";
      gleich("Uhrzeit wie am Gerät eingestellt", [u("de", "system"), u("en", "system")], [geraet, geraet]);
      gleich("Mitternacht heißt 00:00, nicht 24:00", (() => { u("en", "24"); return k._clock(Date.parse("2026-12-18T00:00:00+01:00"), "en"); })(), "00:00");
      let neu = 0; const h = (f) => ({ states: {}, language: "en", locale: { language: "en", time_format: f } });
      Object.assign(k, { _raw: { type: "x" }, _config: {}, _l: "en", _uk: undefined, _use() { neu++; this._uk = `${this._lang()} ${this._uhr()}`; }, _suchen() {}, _readTargets() {}, _merken() {}, _evalDevices() {}, _checkShift() {}, _render() {}, _fetchNeo3() {}, _paintSlow() {}, _kick() {}, _fetchEnergy() {}, _fetchForecast() {} });
      gleich("Anderes Zeitformat im Profil: Karte baut einmal neu", ["12", "12", "24", "24", "language"].map((f) => { k.hass = h(f); return neu; }), [1, 1, 2, 2, 3]);
    }
    { // Zeile am Akku: „morgen“ fällt weg, wenn sie über den Rand ragt
      const T = Date.parse("2026-12-18T21:05:00+01:00"), z = (lang, max, h, key = "bat.empty") => { const k = karte(T, T + 10 * STD, T + 19 * STD); k._hass = { language: lang, locale: { language: lang } }; k._l = lang; k._batMax = max; k._batL = [null, { textContent: "", style: { display: "" }, getComputedTextLength() { return this.textContent.length * 5.2; } }]; Date.now = () => T; return k._batBis(key, h, lang).replace(/\u202f/g, " "); };
      gleich("Zeile am Akku: heute, morgen, übermorgen, zu weit weg", [z("de", 300, 1), z("de", 300, 4.3), z("de", 300, 30), z("de", 300, 37), z("de", 300, 0)], ["reicht bis ~22:05", "reicht bis morgen ~01:23", "reicht bis So ~03:05", "", ""]);
      gleich("Zeile am Akku: zu breit → ohne „morgen“", [z("de", 125, 4.3), z("en", 125, 4.3), z("en", 160, 4.3), z("en", 125, 4.3, "bat.full")], ["reicht bis morgen ~01:23", "lasts until ~01:23 AM", "lasts until tomorrow ~01:23 AM", "full tomorrow ~01:23 AM"]);
    }
    { // Rückblick: die Uhrzeit von Auf- und Untergang weicht dem Etikett
      const T = Date.parse("2026-12-18T16:40:00+01:00"), k = karte(T, T + 15 * STD, T + 23.6 * STD), e = (x, an) => ({ textContent: "↓ 16:22", getComputedTextLength: () => 34, getAttribute: (n) => ({ x: String(x), y: "83", "text-anchor": an })[n], style: { display: "", o: "", getPropertyValue() { return this.o; }, setProperty(n, v) { this.o = v; }, removeProperty() { this.o = ""; } } });
      k._G = { W: 400, f: { tiny: 10.5 } }; k._cam = 1; const S = { n: 1, riseT: e(64, "middle"), setT: e(336, "end") }, leer = { n: null, riseT: e(64, "middle"), setT: e(336, "end") }; k._pgs = [S, leer];
      const o = (b, dx) => { S.dx = dx; k._rpZeiten(b); return [S.riseT, S.setT, leer.riseT].map((x) => x.style.o); };
      gleich("Etikett auf der Uhrzeit: ausgeblendet; daneben, darüber, Rückblick zu Ende: wieder da", [o([70, 70, 130, 90]), o([84, 70, 144, 90]), o([84, 70, 144, 90], [9, 0]), o([70, 40, 130, 60]), o([290, 70, 350, 90]), o(null)], [["0", "", ""], ["", "", ""], ["0", "", ""], ["", "", ""], ["", "0", ""], ["", "", ""]]);
      k._cam = 0.5; gleich("Etikett beim Umblättern: die Uhrzeit ist mit der Seite verschoben", o([70, 70, 130, 90]), ["", "", ""]);
    }
    { // Prognose-Summe nur mit Himmel und Tageskurve
      const T = Date.parse("2026-12-18T13:00:00+01:00"), segs = [{ t0: T - 2 * STD, wh: 9000 }, { t0: T, wh: 6000 }], sum = (raw) => { const k = karte(T, T + 19 * STD, T + 3 * STD, raw); k._fcData = { segs }; k._fcSums(); return k._fcDayWh; };
      gleich("Prognose-Summe: an, ohne Tageskurve, ohne Himmel", [sum({}), sum({ day_curve: false }), sum({ sky: false })], [15000, null, null]);
    }
  } finally { Date.now = jetzt; if (zone === undefined) delete process.env.TZ; else process.env.TZ = zone; }
}
// ---- 20) Ladestand: eine Kommastelle, wenn es Zehntel gibt – dieselbe Regel wie in den Akku-Karten (Z-109) ----
{
  const K = X.PvEnergieflussCard.prototype, uhr = Date.now, merker = globalThis.__haBydSoc, neu = () => { merker.dez.clear(); merker.tw.clear(); };
  const byd = (haupt, tuerme = [], name = "byd", mehr = []) => geraet(name, "byd_hvs", "BYD", [sensor(`sensor.${name}_state_of_charge`, { klasse: "battery", einheit: "%", wert: haupt }), ...tuerme.map((w, i) => sensor(`sensor.${name}_tower_${i + 1}_soc_diagnosis`, { klasse: "battery", einheit: "%", wert: w })), ...mehr]);
  const karte = (teile, raw = {}) => { const h = ha([anlage(), ...teile]), k = Object.assign(Object.create(K), { _raw: { type: "x", ...raw }, _found: efnFinden(h, null), _l: "de", _peaks: new Map(), _hass: h, _loadPins: () => new Set(), _render: () => {}, _missing: () => {}, _d: {} }); k._use(); return k; };
  const lies = (k) => { k._readTargets(); return k._t.socA == null ? "–" : k._fmtSoc(k._t.socA, "de"); }, zeigt = (teile, raw) => { neu(); return lies(karte(teile, raw)); };
  const setz = (k, id, w) => { k._hass.states[id].state = w; };
  gleich("Ladestand: Quelle bleibt der Hauptsensor von byd_hvs", karte([byd("63", ["63.4"])])._config.battery.soc_entity, "sensor.byd_state_of_charge");
  gleich("byd_hvs mit einem Turm: Zehntel vom Turm", ["63.4", "63.0", "63.9"].map((t) => zeigt([byd("63", [t])])), ["63,4", "63,0", "63,9"]);
  gleich("Turm etwas daneben: nie andere ganze Prozent als der Hauptsensor", [["64", "63.9"], ["63", "64.0"], ["64", "63.0"], ["99", "100.0"]].map(([a, b]) => zeigt([byd(a, [b])])), ["64,0", "63,9", "64,0", "99,9"]);
  gleich("Turm unbekannt oder keiner da: ganze Prozent", [["unavailable"], ["unknown"], []].map((b) => zeigt([byd("63", b)])), ["63", "63", "63"]);
  gleich("voll und leer", [["100", ["100.0"]], ["100", ["99.9"]], ["0", ["0.0"]], ["3", ["3.8"]]].map(([a, b]) => zeigt([byd(a, b)])), ["100", "100", "0,0", "3,8"]);
  gleich("mehrere Türme: ganze Prozent (Anzahl vom Sensor oder am zweiten Turm erkannt)", [zeigt([byd("63", ["63.1", "63.4"])]), zeigt([byd("63", ["63.4"], "byd", [sensor("sensor.byd_towers", { wert: "2" })])]), zeigt([byd("63", ["63.4"], "byd", [sensor("sensor.byd_towers", { wert: "1" })])])], ["63", "63", "63,4"]);
  gleich("Türme eines anderen Akkus zählen nicht", zeigt([byd("63"), byd("20", ["63.4"], "keller"), byd("30", ["30.4"], "dach")], { battery: { soc_entity: "sensor.byd_state_of_charge" } }), "63");
  gleich("Turm unter anderem Namen: zählt, wenn es der einzige ist", zeigt([byd("63"), geraet("t", "byd_hvs", "T", [sensor("sensor.speicher_x_tower_1_soc_diagnosis", { wert: "63.4" })])]), "63,4");
  gleich("Seriennummer in der ID", zeigt([byd("63", ["63.4"], "byd_battery_test_byd")]), "63,4");
  gleich("Turm-Sensor einer anderen Integration zählt nicht", zeigt([byd("63"), geraet("fremd", "template", "T", [sensor("sensor.speicher_tower_1_soc_diagnosis", { wert: "63.4" })])]), "63");
  { const t = byd("63", ["63.4"]); t.entities = {}; gleich("üblicher Name ohne Angabe der Integration: wie in den Akku-Karten", zeigt([t], { battery: { soc_entity: "sensor.byd_state_of_charge" } }), "63,4"); }
  gleich("Fronius-Sensor: mit und ohne Komma im Wert", ["55.5", "4.0", "55", "100.0"].map((w) => { const sp = speicher(); sp.states["sensor.byd_ladestand"].state = w; return zeigt([sp]); }), ["55,5", "4,0", "55", "100"]);
  { neu(); const k = karte([speicher()]); gleich("Sensor schreibt „63“ statt „63.0“: die Kommastelle bleibt stehen", ["62.9", "63", "63.1"].map((w) => { setz(k, "sensor.byd_ladestand", w); return lies(k); }), ["62,9", "63,0", "63,1"]); }
  gleich("eigene Nachkommastellen haben Vorrang", [0, 1, 2].map((n) => [zeigt([byd("63", ["63.4"])], { battery: { soc_decimals: n } }), zeigt([byd("63")], { battery: { soc_decimals: n } })]), [["63", "63"], ["63,4", "63,0"], ["63,40", "63,00"]]);
  gleich("zwei Akkus: Mittel, eine Kommastelle, sobald einer sie hat", zeigt([byd("60", ["60.4"]), byd("70", [], "keller")], { battery: { soc_entity: ["sensor.byd_state_of_charge", "sensor.keller_state_of_charge"] } }), "65,2");
  { neu(); const k = karte([byd("63", ["63.4"])]); lies(k); gleich("gerechnet und gefüllt wird weiter mit dem Sensor selbst", [k._t.soc, k._t.socA], [63, 63.4]); }
  try { // kurze Ausfälle lassen die Zahl nicht springen
    let T = 1e12; Date.now = () => T; neu(); const k = karte([byd("63", ["63.4"])]), t1 = "sensor.byd_tower_1_soc_diagnosis", nach = (s, w) => { T += s * 1e3; if (w != null) setz(k, t1, w); return lies(k); };
    gleich("Turm fällt aus: 3 Minuten letzter Wert, dann ganze Prozent, danach wieder Zehntel", [nach(0), nach(10, "unavailable"), nach(170), nach(20), nach(10, "63.6")], ["63,4", "63,4", "63,4", "63", "63,6"]);
    gleich("Turm lange weit daneben: nach 2 Minuten ganze Prozent, 15 Minuten lang", [nach(0, "60.0"), nach(110), nach(20), nach(10, "63.2"), nach(850), nach(60)], ["63,0", "63,0", "63", "63", "63", "63,2"]);
  } finally { Date.now = uhr; }
  { // Rückblick: ganze Prozent aus der Statistik von byd_hvs (Mittelwerte täuschen Zehntel nur vor), Zehntel beim Fronius-Sensor
    const T = 1e12, bei = (k, id, v) => { k._rp = { t: T, data: { ids: new Set([id]), mean: new Map([[id, [[T - 1e3, v], [T + 1e3, v]]]]), step: new Map() } }; const o = lies(k); k._rp = null; return o; };
    neu(); const k = karte([byd("63", ["63.4"])]), id = "sensor.byd_state_of_charge"; gleich("Rückblick mit byd_hvs: ganze Prozent, danach wieder Zehntel", [lies(k), bei(k, id, 41.6), lies(k), merker.dez.size], ["63,4", "42", "63,4", 0]);
    neu(); const f = karte([speicher()]); gleich("Rückblick mit Fronius: eine Kommastelle", bei(f, "sensor.byd_ladestand", 41.64), "41,6");
  }
  { // derselbe Baustein wie in den Akku-Karten daneben
    const bau = (n) => { const m = /\/\/ >>> byd-ladestand[^]*?\/\/ <<< byd-ladestand/.exec(fs.readFileSync(new URL(n, import.meta.url), "utf8")); return m && m[0].replace(/\b(EFN|AKS)_(LST|BYD)\b/g, "$2"); };
    gleich("Baustein gleich dem der Akku-Steuerung", bau("../karten/pv-energiefluss-card.js") === bau("../custom_components/byd_hvs_manager/frontend/akku-steuerung-card.js"), true);
  }
}
// ---- 21) „autark“ wie die PV-Auswertung (Z-131): Netzstrom für den Akku zählt nicht als eigener Strom ----
{
  const K = X.PvEnergieflussCard.prototype, el = () => ({ style: { getPropertyValue: () => "", setProperty() {}, removeProperty() {} }, textContent: "", title: "", hidden: false });
  const zeile = () => ({ sum: el(), segs: [el(), el(), el()], kpi: el(), kl: { ...el(), parentElement: el() } });
  const tag = (e, orig, lang = "de") => {
    e.home = Math.max(0, e.pv + e.imp + e.bout - e.exp - e.bin);
    const k = Object.assign(Object.create(K), { _config: { energy_today: true, design: "neo2" }, _energy: e, _orig: orig, _hass: { language: lang, locale: { language: lang } }, _l: lang, _today: { box: { hidden: true }, gen: zeile(), use: zeile() } });
    k._paintToday(); const u = k._today.use; return [u.kpi.textContent.replace(/\s/g, " "), u.kl.textContent, u.kl.parentElement.title.replace(/\s/g, " ")];
  };
  // erfundener Tag: nachts 5 kWh aus dem Netz in den Akku, 3 kWh aus dem Netz ins Haus, mittags 4 kWh von der Sonne in den Akku
  const split = { pvHome: 6, pvBat: 4, pvGrid: 0, batHome: 4, gridHome: 3 }, laden = () => ({ pv: 10, imp: 8, exp: 0, bin: 9, bout: 4, split });
  gleich("Tag mit Netzladen: (13 − 8) ÷ 13, mit Hinweis", tag(laden()), ["38 %", "autark", "5,0 kWh gingen aus dem Netz in den Akku. Sie zählen als Netzbezug, nicht als eigener Strom."]);
  gleich("ebenso ohne 5-Minuten-Werte", tag({ ...laden(), split: null })[0], "38 %");
  gleich("Tag ohne Netzladen: wie bisher, kein Hinweis", tag({ pv: 14, imp: 3, exp: 2, bin: 5, bout: 3, split: { pvHome: 7, pvBat: 5, pvGrid: 2, batHome: 3, gridHome: 3 } }), ["77 %", "autark", ""]);
  gleich("mehr aus dem Netz geladen als verbraucht: 0 %, nie darunter", tag({ pv: 0, imp: 12, exp: 0, bin: 9, bout: 1, split: { pvHome: 0, pvBat: 0, pvGrid: 0, batHome: 1, gridHome: 3 } })[0], "0 %");
  gleich("mit Akku-Herkunft (Neo3) bleibt es der Anteil der Sonne", tag(laden(), { batHomeGrid: 2 }), ["62 %", "Sonnenstrom", ""]);
}
console.log(`${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
