// Home Assistant stürzt kurz nach einem Eingriff ab (Z-190, 1.x B-251) – im Wegwerf-HA mit „docker kill“, ohne ordentliches Beenden.
//   sh dev/wegwerf_ha.sh <Ordner> start mit-alt ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_absturz_ha.mjs <Ordner>
// Home Assistant merkt sich Helfer sonst nur alle 15 min und beim Beenden. Der nachgebaute Wechselrichter behält seinen Stand („merken“), wie
// ein echter. Nach dem Neustart muss 2.0 noch wissen, was es verstellt hat, und es zurückstellen – oder etwas Beendetes beendet lassen:
// 1. Entlade-Bremse: Reserve 5 → 12 %, Absturz, Zelle erholt → Reserve wieder 5 %.
// 2. Laden & Halten: Reserve 5 → 50 %, Absturz → hält weiter, Ausschalten → 5 %.
// 3. Laden aus Netz begonnen, Absturz → lädt weiter und endet am Ziel mit „auto“.
// 4. Laden aus Netz von Hand beendet, Absturz → beginnt nicht von selbst neu.
// Gegenprobe: in einer Kopie den Dienst in ablauf.py (SICHERN) durch einen ersetzen, der nichts tut – dann scheitert je Fall die Zeile „Nach dem Absturz“.
// Startet den Container achtmal neu, viermal davon nach „docker kill“ (HA_CONTAINER). Etwa 15 Minuten. Nur Testdaten.
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CONTAINER = process.env.HA_CONTAINER || "zwei-null-ha", NEU = "byd_hvs_manager";
const dir = process.argv[2];
if (!dir) { console.error("Ordner des Wegwerf-HA fehlt"); process.exit(2); }
let ok = 0, fail = 0;
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} ${name}${info !== "" ? `  (${info})` : ""}`); return cond; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const J = (x) => JSON.stringify(x);

let ha;
async function verbinden() {
  for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 180) process.exit(2); await sleep(1000); }
  ha = await haTest(dir);
  for (let i = 0; i < 120; i++) { if ((await ha.callWS({ type: "get_config" })).state === "RUNNING") break; await sleep(1000); }
}
await verbinden();
const svc = (domain, service, service_data = {}) => ha.callWS({ type: "call_service", domain, service, service_data });
const zustand = async (id) => (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id === id);
const wert = async (id) => (await zustand(id))?.state;
const zahl = async (id) => Number(await wert(id));
const bis = async (fn, ms = 15000, takt = 300) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { const v = await fn(); if (v) return v; await sleep(takt); } return null; };
const nachbau = (d) => svc("fronius_modbus", "nachbau_setzen", d);
const sensor = (id, v, unit) => ha.fetchWithAuth(`/api/states/${id}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ state: String(v), attributes: unit ? { unit_of_measurement: unit } : {} }) });

const SM = "select.nachbau_wr_speicher_steuermodus", NL = "number.nachbau_wr_netz_ladeleistung", NE = "number.nachbau_wr_netz_entladeleistung", SOC = "sensor.nachbau_wr_ladestand";
const RES = "number.nachbau_wr_notstromreserve", MODUS = "input_select.akku_modus", HALTEN = "input_boolean.akku_laden_halten", ZIEL = "input_number.akku_ziel_ladestand", BIS = "input_datetime.akku_halten_bis";
const STUFE = "input_select.akku_entlade_bremse", EINGRIFF = "input_boolean.akku_entlade_bremse_eingriff";
const ZMIN = "sensor.test_zelle_min", LEISTUNG = "sensor.test_akku_leistung", ZNR = "sensor.test_zelle_min_nr", ZJM = "sensor.test_zellen_je_modul";

for (const alt of await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_logger" })) {
  if (!alt.disabled_by) await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
}
const eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);

const HELFER = [
  ["input_select", { name: "akku_modus", options: ["Automatik", "Laden aus Netz", "Entladen"] }], ["input_select", { name: "akku_entlade_bremse", options: ["Aus", "Nur beobachten", "Aktiv"] }],
  ["input_number", { name: "akku_ladeleistung", min: 500, max: 12800, step: 100, mode: "slider", unit_of_measurement: "W" }], ["input_number", { name: "akku_ziel_ladestand", min: 10, max: 100, step: 5, mode: "slider", unit_of_measurement: "%" }],
  ["input_number", { name: "akku_hochstdauer", min: 0.5, max: 12, step: 0.5, mode: "slider", unit_of_measurement: "h" }], ["input_datetime", { name: "akku_steuerung_ende", has_date: true, has_time: true }],
  ["input_boolean", { name: "akku_laden_halten" }], ["input_boolean", { name: "akku_halten_sperre_eingriff" }], ["input_boolean", { name: "akku_bremse_eingriff" }], ["input_boolean", { name: "akku_halten_ladesperre" }],
  ["input_datetime", { name: "akku_halten_bis", has_date: true, has_time: true }], ["input_number", { name: "akku_halten_reserve_vorher", min: 0, max: 100, step: 1, mode: "box" }], ["input_text", { name: "akku_halten_werte", max: 255 }],
  ["input_boolean", { name: "akku_entlade_bremse_eingriff" }], ["input_text", { name: "akku_entlade_bremse_merker", max: 255 }], ["input_text", { name: "akku_entlade_bremse_werte", max: 255 }], ["input_boolean", { name: "akku_kalibrierhilfe_eingriff" }]];
for (const [dom, cfg] of HELFER) if (!(await zustand(`${dom}.${cfg.name}`))) await ha.callWS({ type: `${dom}/create`, ...cfg });
await bis(async () => (await zustand(MODUS)) && (await zustand("input_text.akku_entlade_bremse_werte")), 10000);
await svc("input_number", "set_value", { entity_id: "input_number.akku_ladeleistung", value: 2500 });
await svc("input_number", "set_value", { entity_id: "input_number.akku_hochstdauer", value: 2 });
await svc("input_number", "set_value", { entity_id: ZIEL, value: 50 });
await svc("input_number", "set_value", { entity_id: "input_number.akku_halten_reserve_vorher", value: 0 });

async function optionen(schritt, eingabe) {
  let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: schritt });
  return f.type !== "form" ? f : ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, eingabe);
}
const messwerte = async (zelle) => { await sensor(ZNR, 40); await sensor(ZJM, 32); await sensor(LEISTUNG, 800, "W"); await sensor(ZMIN, zelle, "V"); };
await messwerte(3.10);
let r = await optionen("steuerung", { steuerung_stufe: "aktiv", steuerung_ziel: "mobile_app_testhandy", wechselrichter: { st_steuermodus: SM, st_netz_laden: NL, st_netz_entladen: NE, st_soc: SOC }, helfer: {},
  erweitert: { st_opt_auto: "auto", st_opt_laden: "charge_from_grid", st_opt_entladen: "discharge_to_grid", st_opt_sperren: "block_discharging" } });
check("Akku-Steuerung aktiv", r.type === "create_entry", J(r.errors));
r = await optionen("laden_halten", { halten_stufe: "aktiv", entitaeten: { lh_reserve: RES }, notstrom: {}, erweitert: { lh_netzladen: false, lh_sperre: false, lh_max_tage: 3, lh_reserve_max: 95, lh_vorzeichen: "discharge" },
  ladesperre: { ladesperre_stufe: "aus" } });
check("Laden & Halten aktiv", r.type === "create_entry", J(r.errors));
r = await optionen("bremsen", { lade_bremse: { lade_bremse_stufe: "aus" }, entlade_bremse: { entlade_bremse_stufe: "aktiv", eb_zelle_min: ZMIN, eb_leistung: LEISTUNG, eb_reserve: RES, eb_zelle_nr: ZNR, eb_zellen: ZJM,
  eb_schwelle: 3.0, eb_max_soc: 25, eb_ausnahme_tage: 14 }, lade_grenze: { lade_grenze_stufe: "aus" } });
check("Entlade-Bremse aktiv", r.type === "create_entry", J(r.errors));

// Erst wenn HA die Helfer selbst gesichert hat (verzögert, in der Entitäts-Registry und je Helferart): sonst fehlt nach einem Absturz der ganze Helfer
const lies = (n) => { try { return fs.readFileSync(path.join(dir, ".storage", n), "utf8"); } catch { return ""; } };
check("Helfer und Optionen stehen auf der Platte", (await bis(() => HELFER.every(([dom, c]) => lies("core.entity_registry").includes(`${dom}.${c.name}`) && lies(dom).includes(c.name))
  && lies("core.config_entries").includes('"entlade_bremse_stufe":"aktiv"'), 90000, 1000)) !== null);

// Ordentlich neu starten: Danach sichert HA die Helfer von selbst erst wieder nach 15 min
const neustart = async (art, zelle) => {
  ha.close();
  if (art === "absturz") { execFileSync("docker", ["kill", CONTAINER]); execFileSync("docker", ["start", CONTAINER]); } else execFileSync("docker", ["restart", CONTAINER]);
  await verbinden();
  if (zelle) await messwerte(zelle);
  await bis(async () => !["unavailable", "unknown", undefined].includes(await wert(SM)), 30000);
};
await nachbau({ merken: true, modus: "auto", soc: 12, zahlen: { notstromreserve: 5 } });
await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
await neustart("ordentlich", 3.10);
check("Der Wechselrichter behält seinen Stand", (await zahl(RES)) === 5 && (await zahl(SOC)) === 12, `${await wert(RES)} %, Akku ${await wert(SOC)} %`);
await sleep(20000);

// ---- 1) Entlade-Bremse ----
await sensor(ZMIN, 2.98, "V");
check("Entlade-Bremse hebt die Reserve auf 12 %", (await bis(async () => (await zahl(RES)) === 12, 120000)) !== null, await wert(RES));
await sleep(2000);
await neustart("absturz", 3.10);
check("Nach dem Absturz: Reserve steht noch auf 12 %, der Eingriff ist gemerkt", (await zahl(RES)) === 12 && (await wert(EINGRIFF)) === "on", `${await wert(RES)} %, Eingriff ${await wert(EINGRIFF)}`);
await nachbau({ soc: 16 });
check("Nach dem Absturz: gelöst, Reserve wieder 5 %", (await bis(async () => (await zahl(RES)) === 5 && (await wert(EINGRIFF)) === "off", 240000)) !== null, `${await wert(RES)} %, Eingriff ${await wert(EINGRIFF)}`);
await svc("input_select", "select_option", { entity_id: STUFE, option: "Aus" });

// ---- 2) Laden & Halten über die Reserve (Akku steht schon am Ziel) ----
await nachbau({ soc: 50 });
await neustart("ordentlich", 3.10);
await sleep(20000);
await svc("input_datetime", "set_datetime", { entity_id: BIS, timestamp: Math.floor(Date.now() / 1000) + 3 * 3600 });
await svc("input_boolean", "turn_on", { entity_id: HALTEN });
check("Laden & Halten hebt die Reserve auf 50 %", (await bis(async () => (await zahl(RES)) === 50, 120000)) !== null, await wert(RES));
await sleep(2000);
await neustart("absturz", 3.10);
check("Nach dem Absturz: Laden & Halten läuft weiter", (await wert(HALTEN)) === "on" && (await zahl(RES)) === 50, `Schalter ${await wert(HALTEN)}, Reserve ${await wert(RES)} %`);
await sleep(20000);
if ((await wert(HALTEN)) === "on") await svc("input_boolean", "turn_off", { entity_id: HALTEN });
check("Danach ausgeschaltet: Reserve wieder 5 %", (await bis(async () => (await zahl(RES)) === 5, 120000)) !== null, await wert(RES));

// ---- 3) Laden aus Netz begonnen ----
await nachbau({ soc: 40 });
await neustart("ordentlich", 3.10);
await sleep(20000);
await svc("input_select", "select_option", { entity_id: MODUS, option: "Laden aus Netz" });
check("Laden aus Netz läuft", (await bis(async () => (await wert(SM)) === "charge_from_grid", 60000)) !== null, await wert(SM));
await sleep(2000);
await neustart("absturz", 3.10);
check("Nach dem Absturz: lädt weiter und weiß es", (await wert(MODUS)) === "Laden aus Netz" && (await wert(SM)) === "charge_from_grid", `${await wert(MODUS)}, ${await wert(SM)}`);
await sleep(15000);
await nachbau({ soc: 50 });
check("Nach dem Absturz: endet am Ziel mit „auto“", (await bis(async () => (await wert(MODUS)) === "Automatik" && (await wert(SM)) === "auto", 90000)) !== null, `${await wert(MODUS)}, ${await wert(SM)}`);

// ---- 4) Laden aus Netz von Hand beendet ----
await nachbau({ soc: 40 });
await svc("input_select", "select_option", { entity_id: MODUS, option: "Laden aus Netz" });
await bis(async () => (await wert(SM)) === "charge_from_grid", 60000);
await neustart("ordentlich", 3.10);  // das laufende Laden ist gesichert, das Ende noch nicht
await sleep(20000);
check("Vor dem Beenden: lädt", (await wert(MODUS)) === "Laden aus Netz" && (await wert(SM)) === "charge_from_grid", `${await wert(MODUS)}, ${await wert(SM)}`);
await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
await bis(async () => (await wert(SM)) === "auto", 60000);
await sleep(2000);
await neustart("absturz", 3.10);
await sleep(45000);
check("Nach dem Absturz: bleibt beendet", (await wert(MODUS)) === "Automatik" && (await wert(SM)) === "auto", `${await wert(MODUS)}, ${await wert(SM)}`);

console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
ha.close();
process.exit(fail ? 1 : 0);
