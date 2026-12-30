// Drei Hinweise ab 2.0.0b26 im Wegwerf-HA: „Vollladen: niemand lädt“ (Z-123), „Helfer fehlen“ (Z-175), „Akku nicht erreichbar“ (Z-181).
//   sh dev/wegwerf_ha.sh <Ordner> start mit-alt ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_hinweise_neu_ha.mjs <Ordner>
// Der Ausfall läuft in echter Zeit (30 Minuten), die beiden anderen Hinweise prüft der Test in der Zwischenzeit. Dauert etwa
// 35 Minuten. Nur Testdaten; der Akku ist der Nachbau von byd_hvs ({weg: true} = nicht erreichbar).
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";
const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200";
const NEU = "byd_hvs_manager";
const BP_COMMIT = process.env.BP_COMMIT || "a8a933c"; // Paket 1.79.1
const dir = process.argv[2];
if (!dir) { console.error("Ordner des Wegwerf-HA fehlt"); process.exit(2); }
let ok = 0, fail = 0;
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} ${name}${info !== "" ? `  (${info})` : ""}`); return cond; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const J = (x) => JSON.stringify(x);
for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 180) process.exit(2); await sleep(1000); }
const ha = await haTest(dir);
for (let i = 0; i < 120; i++) { if ((await ha.callWS({ type: "get_config" })).state === "RUNNING") break; await sleep(1000); }
const svc = (domain, service, service_data = {}) => ha.callWS({ type: "call_service", domain, service, service_data });
const zustand = async (id) => (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id === id);
const bis = async (fn, ms = 15000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { const v = await fn(); if (v) return v; await sleep(500); } return null; };
const hinweis = async (id) => (await ha.callWS({ type: "repairs/list_issues" })).issues.find((i) => i.domain === NEU && i.issue_id === id);
const pushes = async () => ((await zustand("sensor.nachbau_handy")) || { attributes: { meldungen: [] } }).attributes.meldungen;
const inHA = async () => (await ha.callWS({ type: "persistent_notification/get" })).filter((n) => n.notification_id === `${NEU}_ausfall`);

for (const alt of await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_logger" })) {
  if (!alt.disabled_by) await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
}
if (!(await ha.callWS({ type: "config_entries/get", domain: "byd_hvs" })).length) {
  check("Nachbau byd_hvs eingerichtet", (await ha.api("/api/config/config_entries/flow", { handler: "byd_hvs" })).type === "create_entry");
}
await sleep(3000);
let eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);
const eintragNeu = async () => { eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0]; return eintrag.state === "loaded"; };
const SOC = "sensor.nachbau_wr_ladestand", SM = "select.nachbau_wr_speicher_steuermodus";
const NL = "number.nachbau_wr_netz_ladeleistung", NE = "number.nachbau_wr_netz_entladeleistung", ZMAX = "sensor.test_zelle_max";
const STUFE = "input_select.akku_vollladen", ENDE = "input_datetime.akku_steuerung_ende";
const HELFER = [  // wie fronius-gen24/akku_steuerung_helfer.yaml von 1.x
  ["input_select", { name: "akku_modus", options: ["Automatik", "Laden aus Netz", "Entladen"] }],
  ["input_select", { name: "akku_vollladen", options: ["Aus", "Nur erinnern", "Aktiv"] }],
  ["input_select", { name: "akku_netzladen_sanft", options: ["Aus", "Nur beobachten", "Aktiv"] }],
  ["input_number", { name: "akku_vollladen_tage", min: 7, max: 60, step: 1, initial: 14 }],
  ["input_number", { name: "akku_ladeleistung", min: 500, max: 12800, step: 100 }],
  ["input_number", { name: "akku_ziel_ladestand", min: 10, max: 100, step: 5 }],
  ["input_number", { name: "akku_hochstdauer", min: 0.5, max: 12, step: 0.5 }],
  // Pflicht für die Steuerung: Ohne ihn ist die Höchstdauer für sie sofort um, und ihre Prüfung alle 5 Minuten beendet das Laden (7d)
  ["input_datetime", { name: "akku_steuerung_ende", has_date: true, has_time: true }],
  ["input_datetime", { name: "akku_zuletzt_voll", has_date: true, has_time: true }],
  ["input_datetime", { name: "akku_vollladen_aussetzen", has_date: true, has_time: true }],
  ["input_boolean", { name: "akku_vollladen_eingriff" }],
  ["input_boolean", { name: "akku_laden_halten" }],
  ["input_text", { name: "akku_vollladen_merker", max: 100 }],
  ["input_text", { name: "akku_vollladen_werte", max: 120 }],
];
for (const [dom, cfg] of HELFER) if (!(await zustand(`${dom}.${cfg.name}`))) await ha.callWS({ type: `${dom}/create`, ...cfg });
check("Helfer da", (await bis(async () => (await zustand(ENDE)) && (await zustand(STUFE)) && (await zustand("input_text.akku_vollladen_werte")))) !== null);
await ha.fetchWithAuth(`/api/states/${ZMAX}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ state: "3.3", attributes: { unit_of_measurement: "V" } }) });

async function optionen(schritt, eingabe) {
  let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: schritt });
  if (f.type !== "form") return f;
  const r = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, eingabe);
  await sleep(1500); await bis(eintragNeu, 30000);
  return r;
}
const steuerung = (stufe) => optionen("steuerung", { steuerung_stufe: stufe, steuerung_ziel: "mobile_app_testhandy", helfer: {},
  wechselrichter: { st_steuermodus: SM, st_netz_laden: NL, st_netz_entladen: NE, st_soc: SOC },
  erweitert: { st_opt_auto: "auto", st_opt_laden: "charge_from_grid", st_opt_entladen: "discharge_to_grid", st_opt_sperren: "block_discharging" } });
const vollladen = (stufe) => optionen("vollladen", { vollladen_stufe: stufe, entitaeten: { vl_zelle_max: ZMAX }, einstellungen: { vl_pruefzeit: "12:00:00",
  vl_ladeleistung: 1500, vl_hoechstdauer: 10, vl_end_spannung: 3.45, vl_endleistung: 500, vl_abbruch: 3.7, vl_neuer_versuch: 3, vl_ankuendigen: 0,
  vl_voll_soc: 99.5, vl_kapazitaet: 12.8 } });
const warnungen = (stufe) => optionen("warnungen", { zellwarnung_stufe: stufe, fruehwarnung_stufe: "beobachten", warn_ziel: "mobile_app_testhandy", warn_link: "",
  zellwarnung: { zell_min_v: 2.8, zell_min_dauer: 1, zell_spreizung_mv: 350, zell_spreizung_dauer: 10, zell_fehler_dauer: 2, zell_sperre_h: 6 },
  fruehwarnung: { frueh_modul_mv: -150, frueh_aenderung_mv: 40, frueh_sprung: 10, frueh_kapazitaet_pct: 70, frueh_zeit: "09:00:00", frueh_max_tage: 45, frueh_wiederholen_tage: 7 } });
const karte = (option) => svc("input_select", "select_option", { entity_id: STUFE, option });
const DA = 150000;  // 10 s Ruhe, dann zweimal im Abstand von 60 s

await svc("nachbau_handy", "anmelden"); await svc("nachbau_handy", "leeren");
await svc("byd_hvs", "nachbau_setzen", { werte: { error_number: "0", soc: 50 }, weg: false });
await svc("input_datetime", "set_datetime", { entity_id: "input_datetime.akku_zuletzt_voll", timestamp: Math.floor(Date.now() / 1000) });  // nichts fällig
check("Zellwarnung aktiv", (await warnungen("aktiv")).type === "create_entry");

// ---- Akku weg: Beginn ----
await svc("byd_hvs", "nachbau_setzen", { weg: true });
const weg = Date.now();
check("Akku weg: alle Sensoren „nicht verfügbar“", (await bis(async () => (await zustand("sensor.byd_state_of_charge")).state === "unavailable")) === true);

// ---- 1) Vollladen: niemand lädt ----
await karte("Aus");
check("1: Steuerung beobachtet, Vollladen aktiv", (await steuerung("beobachten")).type === "create_entry" && (await vollladen("aktiv")).type === "create_entry");
await sleep(100000);
check("1: Stufe in der Karte „Aus“ – kein Hinweis", !(await hinweis("vollladen_ohne_steuerung")));
await karte("Aktiv");
check("1: gespeichert (stößt die Prüfung an)", (await vollladen("aktiv")).type !== "abort");
await steuerung("aus");
check("1: Stufe in der Karte „Aktiv“ – Hinweis", (await bis(() => hinweis("vollladen_ohne_steuerung"), DA)) !== null);
// Eine alte Automation „Akku-Steuerung“ lädt, 2.0 beobachtet nur (so läuft es nach dem Umzug von 1.x): kein falscher Hinweis
const BP = path.join(dir, "blueprints", "automation", "test"), ALT = "automation.test_alte_akku_steuerung";
fs.mkdirSync(BP, { recursive: true });
fs.writeFileSync(path.join(BP, "fronius_akku_steuerung.yaml"), execFileSync("git", ["-C", path.join("..", "ha-byd-hvs-hvm-logger"), "show", `${BP_COMMIT}:blueprints/automation/fronius_akku_steuerung.yaml`]));
await svc("automation", "reload");
await ha.fetchWithAuth("/api/config/automation/config/test_alte_steuerung", { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ alias: "Test alte Akku-Steuerung",
  use_blueprint: { path: "test/fronius_akku_steuerung.yaml", input: { storage_mode_entity: SM, grid_charge_entity: NL, grid_discharge_entity: NE, soc_entity: SOC } } }) });
const altAn = async (an) => bis(async () => { const x = await zustand(ALT); if (!x || x.attributes?.id !== "test_alte_steuerung" || x.state === "unavailable") return null;
  if ((x.state === "on") !== an) { await svc("automation", an ? "turn_on" : "turn_off", { entity_id: ALT }); return null; } return x; }, 30000);
check("1: alte Automation an, 2.0 beobachtet", (await altAn(true)) !== null && (await steuerung("beobachten")).type === "create_entry");
check("1: Hinweis weg, die alte lädt ja", (await bis(async () => !(await hinweis("vollladen_ohne_steuerung")), DA)) === true);
await sleep(140000);
check("1: bleibt weg, auch „Helfer fehlen“ kommt nicht", !(await hinweis("vollladen_ohne_steuerung")) && !(await hinweis("helfer_fehlen")), J((await hinweis("helfer_fehlen"))?.translation_placeholders?.helfer_liste || ""));
check("1: alte Automation aus – Hinweis wieder da", (await altAn(false)) !== null && (await bis(() => hinweis("vollladen_ohne_steuerung"), DA)) !== null);
await ha.fetchWithAuth("/api/config/automation/config/test_alte_steuerung", { method: "DELETE" });
check("1: Akku-Steuerung aktiv", (await steuerung("aktiv")).type === "create_entry");
check("1: Hinweis weg", (await bis(async () => !(await hinweis("vollladen_ohne_steuerung")), 60000)) === true);

// ---- 2) Helfer fehlen ----
check("2: alle Pflicht-Helfer da – kein Hinweis", !(await hinweis("helfer_fehlen")), J((await hinweis("helfer_fehlen"))?.translation_placeholders?.helfer_liste || ""));
const id = (await ha.callWS({ type: "input_datetime/list" })).find((h) => h.name === "akku_steuerung_ende").id;
await ha.callWS({ type: "input_datetime/delete", input_datetime_id: id });
const h2 = await bis(() => hinweis("helfer_fehlen"), DA);
check("2: Helfer gelöscht – Hinweis nennt genau ihn", h2 && h2.translation_placeholders.helfer_liste === `- \`${ENDE}\``, J(h2?.translation_placeholders?.helfer_liste));
const diag = JSON.parse(await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${eintrag.entry_id}`)).text()).data;
check("2: Diagnose nennt die Rolle", J(diag).includes('"helfer_fehlen":["st_ende"]'), J(diag.pruefung?.helfer_fehlen));
await ha.callWS({ type: "input_datetime/create", name: "akku_steuerung_ende", has_date: true, has_time: true });
check("2: wieder angelegt – Hinweis weg", (await bis(async () => !(await hinweis("helfer_fehlen")), 60000)) === true);

// ---- 3) Akku nicht erreichbar ----
const minuten = () => (Date.now() - weg) / 60000;
check("3: vorher noch nichts gemeldet", minuten() < 29 && !(await hinweis("akku_weg")) && !(await inHA()).length, minuten().toFixed(1) + " min");
await sleep(Math.max(0, 28.5 * 60000 - (Date.now() - weg)));
const n3 = (m) => m.filter((x) => x.title === "Akku: nicht erreichbar");
check("3: nach 28 Minuten noch nichts", !n3(await pushes()).length && !(await hinweis("akku_weg")), minuten().toFixed(1) + " min");
const p3 = await bis(async () => { const m = n3(await pushes()); return m.length ? m : null; }, 240000);
check("3: Meldung ans Handy nach 30 Minuten", p3 && minuten() >= 29.9 && p3[0].message.startsWith("Seit 30 Minuten kommen keine Werte"), minuten().toFixed(1) + " min " + J(p3));
check("3: auch in Home Assistant", (await bis(async () => (await inHA()).length === 1)) === true);
const h3 = await bis(() => hinweis("akku_weg"), DA);
check("3: Hinweis unter Reparaturen", h3 && h3.translation_placeholders.minuten === "30", J(h3?.translation_placeholders?.minuten));
check("3: „Modul-Sensoren fehlen“ kommt dabei nicht", !(await hinweis("module_fehlen")));
await sleep(90000);
check("3: keine zweite Meldung", n3(await pushes()).length === 1);
await svc("byd_hvs", "nachbau_setzen", { weg: false });
check("3: wieder da – Hinweis und Meldung weg", (await bis(async () => !(await hinweis("akku_weg")) && !(await inHA()).length, 150000)) === true);
check("3: dabei keine weitere Meldung", n3(await pushes()).length === 1);

console.log(`${ok} bestanden, ${fail} fehlgeschlagen – HA ${(await ha.callWS({ type: "get_config" })).version}`);
process.exit(fail ? 1 : 0);
