// Baustein 2 im Wegwerf-HA (Z-033): Lade-Bremse der Integration mit Nachbau fronius_modbus und den Helfern von 1.x.
//   sh dev/wegwerf_ha.sh <Ordner> start ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_lade_bremse_ha.mjs <Ordner>
// Prüft: Stufe aus tut nichts, Dialog „Bremsen“ (PV-Ladebegrenzung und Speicher-Steuermodus sind Pflicht), Probelauf „Nur
// beobachten“ (die Treppe 3,2 → 2,6 kW und genau ein Lösen, alles nur im Schatten), ganzer Ablauf aktiv (bremsen, weiter
// senken, lösen mit Freigabeleistung und „auto“), Stufen-Helfer auf „Aus“ löst, 2.0 beim Bremsen ausgeschaltet (Hinweis
// „niemand löst“, wieder „Aktiv“ löst beim Start), handgeschriebene alte Lade-Bremse an (nur beobachten, Hinweis). Zum
// Schluss derselbe Ablauf mit dem Blueprint von 1.x: gleiche Schreibvorgänge und gleiches Logbuch wie 2.0. Die Steuerung
// von 2.0 bleibt aus. Dauert etwa 15 Minuten (Takt alle 30 s).
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { haTest, kennungen } from "./ha_test.mjs";

// Blueprints von 1.x aus einem festen Commit, nie aus dem Arbeitsbaum (dort arbeitet der Tab „Entwicklung“)
const BP_COMMIT = process.env.BP_COMMIT || "a8a933c"; // Paket 1.79.1 (28.12., vor der Veröffentlichung)
const bp1x = (n) => execFileSync("git", ["-C", path.join("..", "ha-byd-hvs-hvm-logger"), "show", `${BP_COMMIT}:blueprints/automation/${n}`]);

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200";
const NEU = "byd_hvs_manager";
const dir = process.argv[2];
if (!dir) { console.error("Ordner des Wegwerf-HA fehlt"); process.exit(2); }
let ok = 0, fail = 0;
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} ${name}${info !== "" ? `  (${info})` : ""}`); return cond; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
// leer = das Feld fehlt (so schickt es die Oberfläche; ein leerer Text ist für HA 2026.12 keine gültige Entität)
const ohne = (o, k) => { const x = { ...o }; delete x[k]; return x; };
const J = (x) => JSON.stringify(x);

async function verbinden() {
  for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 180) process.exit(2); await sleep(1000); }
  const h = await haTest(dir);
  for (let i = 0; i < 120; i++) { if ((await h.callWS({ type: "get_config" })).state === "RUNNING") break; await sleep(1000); }
  return h;
}
const ha = await verbinden();
const svc = (domain, service, service_data = {}) => ha.callWS({ type: "call_service", domain, service, service_data });
const zustand = async (id) => (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id === id);
const wert = async (id) => (await zustand(id))?.state;
const bis = async (fn, ms = 15000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { const v = await fn(); if (v) return v; await sleep(300); } return null; };
const geschrieben = async () => ((await zustand("sensor.nachbau_wr_schreiben")) || { attributes: { liste: [] } }).attributes.liste;
const nachbau = (d) => svc("fronius_modbus", "nachbau_setzen", d);
const logbuch = async (seit) => (await ha.callWS({ type: "logbook/get_events", start_time: seit })).map((e) => e.message || "");
const haJetzt = async () => (await (await ha.fetchWithAuth("/api/template", { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ template: "{{ utcnow().isoformat() }}" }) })).text()).trim();

const SM = "select.nachbau_wr_speicher_steuermodus", NL = "number.nachbau_wr_netz_ladeleistung";
const NE = "number.nachbau_wr_netz_entladeleistung", SOC = "sensor.nachbau_wr_ladestand", PVL = "number.nachbau_wr_pv_ladegrenze";
const MODUS = "input_select.akku_modus", STUFE = "input_select.akku_lade_bremse", EINGRIFF = "input_boolean.akku_bremse_eingriff";
const GRENZE = "input_number.akku_bremse_grenze", ZMAX = "sensor.test_zelle_max", LEISTUNG = "sensor.test_akku_leistung";
const ZNR = "sensor.test_zelle_nr", ZJM = "sensor.test_zellen_je_modul";

// ---- Vorbereitung: 1.x aus, Eintrag, Helfer wie in 1.x, Nachbau ----
for (const alt of await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_logger" })) {
  if (!alt.disabled_by) await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
}
const eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);
const diagAlle = async () => (await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${eintrag.entry_id}`)).json()).data;
const diag = async () => (await diagAlle()).lade_bremse;

const HELFER = [
  ["input_select", { name: "akku_modus", options: ["Automatik", "Laden aus Netz", "Entladen"] }],
  ["input_select", { name: "akku_lade_bremse", options: ["Aus", "Nur beobachten", "Aktiv"] }],
  ["input_number", { name: "akku_bremse_start", min: 3.3, max: 3.6, step: 0.01, mode: "box", unit_of_measurement: "V" }],
  ["input_number", { name: "akku_bremse_freigabe", min: 3.2, max: 3.5, step: 0.01, mode: "box", unit_of_measurement: "V" }],
  ["input_number", { name: "akku_bremse_mindestleistung", min: 0, max: 12800, step: 100, mode: "box", unit_of_measurement: "W" }],
  ["input_number", { name: "akku_bremse_grenze", min: 0, max: 12800, step: 100, mode: "box", unit_of_measurement: "W" }],
  ["input_boolean", { name: "akku_bremse_eingriff" }],
];
for (const [dom, cfg] of HELFER) {
  if (!(await zustand(`${dom}.${cfg.name}`))) await ha.callWS({ type: `${dom}/create`, ...cfg });
}
check("Helfer wie in 1.x da", (await bis(async () => (await zustand(STUFE)) && (await zustand(GRENZE)) && (await zustand(EINGRIFF)), 10000)) !== null);
await svc("input_number", "set_value", { entity_id: "input_number.akku_bremse_start", value: 3.45 });
await svc("input_number", "set_value", { entity_id: "input_number.akku_bremse_freigabe", value: 3.37 });
await svc("input_number", "set_value", { entity_id: "input_number.akku_bremse_mindestleistung", value: 1800 });
const sensor = (id, v, unit) => ha.fetchWithAuth(`/api/states/${id}`, { method: "POST", headers: { "Content-Type": "application/json" },
  body: J({ state: String(v), attributes: unit ? { unit_of_measurement: unit } : {} }) });
const zelle = (v) => sensor(ZMAX, v, "V");
await sensor(ZNR, 40);
await sensor(ZJM, 32);
await sensor(LEISTUNG, -4000, "W");
await zelle(3.30);

async function optionen(schritt, eingabe) {
  let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: schritt });
  if (f.type !== "form") return f;
  return ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, eingabe);
}
const WR = { st_steuermodus: SM, st_netz_laden: NL, st_netz_entladen: NE, st_soc: SOC };
const steuerung = (stufe, wr = WR) => optionen("steuerung", { steuerung_stufe: stufe, steuerung_ziel: "mobile_app_testhandy", wechselrichter: wr, helfer: {},
  erweitert: { st_opt_auto: "auto", st_opt_laden: "charge_from_grid", st_opt_entladen: "discharge_to_grid", st_opt_sperren: "block_discharging" } });
const EIGEN = { lb_pv_grenze: PVL, lb_zelle_max: ZMAX, lb_leistung: LEISTUNG, lb_zelle_nr: ZNR, lb_zellen: ZJM, lb_freigabe: 12800,
  lb_opt_pv: "pv_charge_limit" };
const bremsen = (stufe, eigen = EIGEN) => optionen("bremsen", { lade_bremse: { lade_bremse_stufe: stufe, ...eigen },
  entlade_bremse: { entlade_bremse_stufe: "aus" }, lade_grenze: { lade_grenze_stufe: "aus" } });  // weitere Abschnitte im selben Dialog (hier aus)
const BP = path.join(dir, "blueprints", "automation", "test");
const automation = async (id, cfg) => (await ha.fetchWithAuth(`/api/config/automation/config/${id}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: J(cfg) })).status;
const issue = async (id) => (await ha.callWS({ type: "repairs/list_issues" })).issues.find((i) => i.domain === NEU && i.issue_id === id);
// Alte Automation sicher einschalten (nach einem Start steht vorher ein Platzhalter da)
const automationAn = async (eid, id) => {
  let erster, n = 0;
  const s = await bis(async () => {
    const x = await zustand(eid);
    if (erster === undefined) erster = x ? `${x.state}${x.attributes?.restored ? " (Platzhalter)" : ""}${x.attributes?.id ? "" : " ohne id"}` : "fehlt";
    if (!x || x.attributes?.id !== id || x.state === "unavailable") return null;
    if (x.state !== "on") { n++; await svc("automation", "turn_on", { entity_id: eid }); return null; }
    return x;
  }, 30000);
  console.log(`  (${eid}: zuerst ${erster}, ${n}× eingeschaltet)`);
  return s;
};
// Logbuch-Zeilen der Bremse (ohne die „würde …“ des Treibers), für den Vergleich mit 1.x
const bremsZeilen = (log) => log.filter((m) => /^(bremst|gelöst|würde bremsen|Wechselrichter wurde)/.test(m));
const pvWerte = async () => (await geschrieben()).filter((x) => x[0] === "pv_ladegrenze").map((x) => Number(x[1]));

async function ruhe() {  // alles zurück: Zelle niedrig, Steuermodus auto, Merker aus, Grenze 0, PV-Ladegrenze 12800
  await zelle(3.30);
  await sensor(LEISTUNG, -4000, "W");
  await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
  await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
  await svc("input_boolean", "turn_off", { entity_id: EINGRIFF });
  await svc("input_number", "set_value", { entity_id: GRENZE, value: 0 });
  await nachbau({ fehler: false, weg: false, modus: "auto" });
  await svc("number", "set_value", { entity_id: PVL, value: 12800 });
  await sleep(1500);
  await nachbau({ liste_leeren: true });
}

// sauber anfangen
await ha.fetchWithAuth("/api/config/automation/config/test_alte_lade_bremse", { method: "DELETE" });
await ha.fetchWithAuth("/api/config/automation/config/test_hand_lade_bremse", { method: "DELETE" });
await steuerung("aus");
await bremsen("aus");
await ruhe();

// ---- 1) Stufe „aus“: nichts läuft ----
let d = await diag();
check("Stufe aus: Lade-Bremse läuft nicht", d && d.laeuft === false && d.stufe === "aus", J(d));
await zelle(3.46);
await sleep(35000);
check("Stufe aus: kein Schreiben", (await geschrieben()).length === 0 && (await wert(SM)) === "auto", J(await geschrieben()));
await ruhe();

// ---- 2) Dialog „Bremsen“: PV-Ladebegrenzung und Speicher-Steuermodus sind Pflicht ----
let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
check("Menü hat „Bremsen“", (f.menu_options || []).includes("bremsen"), J(f.menu_options));
await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "allgemein" }).catch(() => null);
let r = await bremsen("aktiv", ohne(EIGEN, "lb_pv_grenze"));
check("Dialog: ohne PV-Ladebegrenzung Fehler", r.type === "form" && r.errors?.base === "lade_bremse_unvollstaendig", J(r.errors));
await steuerung("aus", {});  // Akku-Steuerung ohne Speicher-Steuermodus gespeichert
r = await bremsen("aktiv");
check("Dialog: ohne Speicher-Steuermodus (Akku-Steuerung) Fehler", r.type === "form" && r.errors?.base === "lade_bremse_unvollstaendig", J(r.errors));
await steuerung("aus");
r = await bremsen("aus", ohne(EIGEN, "lb_pv_grenze"));
check("Dialog: Stufe aus geht auch ohne PV-Ladebegrenzung", r.type === "create_entry", J(r.errors));

// ---- 3) Probelauf „Nur beobachten“: Treppe und genau ein Lösen, nur im Schatten ----
check("Dialog: Lade-Bremse beobachten", (await bremsen("beobachten")).type === "create_entry");
await sleep(1500);
d = await diag();
check("Beobachten: läuft, wirksam beobachten", d.laeuft && d.wirksam === "beobachten", J(d));
const t3 = await haJetzt();
await zelle(3.46);
const wuerdePV = (log) => log.filter((m) => m.startsWith("Nur beobachten – würde Nachbau WR PV-Ladegrenze auf"));
await bis(async () => wuerdePV(await logbuch(t3)).length >= 2, 80000);
let log = await logbuch(t3);
check("Probelauf: Treppe „würde PV-Ladegrenze auf 3200“, dann „2600“",
  J(wuerdePV(log).slice(0, 2)) === J(["Nur beobachten – würde Nachbau WR PV-Ladegrenze auf „3200“ stellen",
    "Nur beobachten – würde Nachbau WR PV-Ladegrenze auf „2600“ stellen"]), J(wuerdePV(log)));
check("Probelauf: Steuermodus nur einmal „würde … pv_charge_limit“",
  log.filter((m) => m.startsWith("Nur beobachten – würde") && m.includes("„pv_charge_limit“")).length === 1, J(log.filter((m) => m.startsWith("Nur beobachten"))));
const t3b = await haJetzt();
await zelle(3.30);
await bis(async () => (await logbuch(t3b)).some((m) => m.startsWith("gelöst (höchste Zelle unter 3.37 V)")), 40000);
await sleep(35000);  // ein weiterer Takt: es darf nicht noch einmal gelöst werden
log = await logbuch(t3b);
check("Probelauf: genau ein Lösen", log.filter((m) => m.startsWith("gelöst")).length === 1, J(log));
check("Probelauf: Lösen „würde … auf 12800“ und „auf auto“", log.some((m) => m.startsWith("Nur beobachten – würde Nachbau WR PV-Ladegrenze auf „12800")
  ) && log.some((m) => m.startsWith("Nur beobachten – würde") && m.includes("„auto“")), J(log));
check("Probelauf: Wechselrichter und Helfer unberührt", (await geschrieben()).length === 0 && (await wert(SM)) === "auto"
      && (await wert(EINGRIFF)) === "off" && Number(await wert(GRENZE)) === 0,
      J({ wr: await geschrieben(), merker: await wert(EINGRIFF), grenze: await wert(GRENZE) }));
await bremsen("aus");
await ruhe();

// ---- 4) Aktiv: bremsen, weiter senken, lösen ----
check("Dialog: Lade-Bremse aktiv", (await bremsen("aktiv")).type === "create_entry");
await sleep(1500);
d = await diag();
check("Aktiv: wirksam aktiv", d.wirksam === "aktiv", J(d));
const t4 = await haJetzt();
await zelle(3.46);
check("Aktiv: Steuermodus „pv_charge_limit“", (await bis(async () => (await wert(SM)) === "pv_charge_limit", 40000)) !== null, await wert(SM));
check("Aktiv: Merker an, Grenze 3200", (await bis(async () => (await wert(EINGRIFF)) === "on" && Number(await wert(GRENZE)) === 3200, 10000)) !== null,
  J({ merker: await wert(EINGRIFF), grenze: await wert(GRENZE) }));
check("Aktiv: weiter gesenkt bis 2100", (await bis(async () => Number(await wert(PVL)) === 2100, 80000)) !== null, J(await pvWerte()));
await zelle(3.30);
check("Lösen: Steuermodus auto, Merker aus, Grenze 0", (await bis(async () => (await wert(SM)) === "auto" && (await wert(EINGRIFF)) === "off"
  && Number(await wert(GRENZE)) === 0, 45000)) !== null, J({ sm: await wert(SM), merker: await wert(EINGRIFF), grenze: await wert(GRENZE) }));
await sleep(1500);
const liste4 = await geschrieben();
check("Schreibvorgänge: pv_charge_limit, 3200, 2600, 2100, 12800, auto", J(liste4.map((x) => [x[0], String(x[1]).replace(/\.0$/, "")])) === J([
  ["steuermodus", "pv_charge_limit"], ["pv_ladegrenze", "3200"], ["pv_ladegrenze", "2600"], ["pv_ladegrenze", "2100"],
  ["pv_ladegrenze", "12800"], ["steuermodus", "auto"]]), J(liste4));
const log4 = bremsZeilen(await logbuch(t4));
check("Logbuch: „bremst auf 3.2 kW · Zelle M2.8 bei 3.460 V · Ladeleistung 4.0 kW · Ladestand 50 %“",
  log4[0] === "bremst auf 3.2 kW · Zelle M2.8 bei 3.460 V · Ladeleistung 4.0 kW · Ladestand 50 %", J(log4));
check("Logbuch: „gelöst (höchste Zelle unter 3.37 V) · höchste Zelle M2.8 3.300 V · Ladestand 50 %“",
  log4[log4.length - 1] === "gelöst (höchste Zelle unter 3.37 V) · höchste Zelle M2.8 3.300 V · Ladestand 50 %", J(log4));
await ruhe();

// ---- 5) Stufen-Helfer auf „Aus“ während des Bremsens: löst sofort ----
const t5 = await haJetzt();
await zelle(3.46);
await bis(async () => (await wert(SM)) === "pv_charge_limit" && (await wert(EINGRIFF)) === "on", 40000);
await sleep(3000);
await svc("input_select", "select_option", { entity_id: STUFE, option: "Aus" });
check("Helfer „Aus“: gelöst", (await bis(async () => (await wert(SM)) === "auto" && (await wert(EINGRIFF)) === "off", 15000)) !== null, await wert(SM));
// das Logbuch kommt aus der Datenbank (bis ~1 s nach dem Schreiben): darauf warten
check("Logbuch „gelöst (Bremse ausgeschaltet)“", (await bis(async () => (await logbuch(t5)).some((m) => m.startsWith("gelöst (Bremse ausgeschaltet)")), 15000)) !== null,
  J(bremsZeilen(await logbuch(t5))));
await ruhe();

// ---- 6) 2.0 beim Bremsen ausgeschaltet: Hinweis „niemand löst“; wieder „Aktiv“ löst beim Start ----
await zelle(3.46);
await bis(async () => (await wert(SM)) === "pv_charge_limit" && (await wert(EINGRIFF)) === "on", 40000);
await sleep(3000);
await bremsen("aus");
await sleep(35000);
check("2.0 aus: Wechselrichter bleibt begrenzt", (await wert(SM)) === "pv_charge_limit" && (await wert(EINGRIFF)) === "on", await wert(SM));
const i6 = await bis(async () => issue("lade_bremse_haengt"), 120000);
check("Hinweis „Lade-Bremse: niemand löst die Bremse“", !!i6, J((await diagAlle()).hinweise));
await zelle(3.30);
await bremsen("aktiv");
check("wieder aktiv: beim Start gelöst", (await bis(async () => (await wert(SM)) === "auto" && (await wert(EINGRIFF)) === "off", 20000)) !== null, await wert(SM));
check("wieder aktiv: Hinweis weg", (await bis(async () => !(await issue("lade_bremse_haengt")), 60000)) !== null);
await ruhe();

// ---- 7) Handgeschriebene alte Lade-Bremse an: 2.0 beobachtet, Hinweis unter „Reparaturen“ ----
check("handgeschriebene Lade-Bremse angelegt", (await automation("test_hand_lade_bremse", { alias: "Test Hand Lade-Bremse",
  triggers: [{ trigger: "state", entity_id: ZMAX }], conditions: [{ condition: "template", value_template: "{{ false }}" }],
  actions: [{ action: "input_number.set_value", target: { entity_id: GRENZE }, data: { value: 0 } }] })) === 200);
const HAND = "automation.test_hand_lade_bremse";
check("handgeschriebene an", (await automationAn(HAND, "test_hand_lade_bremse")) !== null, J(await zustand(HAND)));
check("handgeschriebene an: 2.0 wirksam beobachten", (await bis(async () => { const x = await diag(); return x.wirksam === "beobachten" && x.alte_an === 1; }, 10000)) !== null,
  J(await diag()));
const i7 = await bis(async () => issue("lade_bremse_doppelt"), 200000);
check("Hinweis „Lade-Bremse läuft noch“", !!i7, J((await diagAlle()).hinweise));
check("Hinweis nennt die handgeschriebene", ((await issue("lade_bremse_doppelt"))?.translation_placeholders?.lade_bremse_links || "").includes(HAND));
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "bremsen" });
check("Dialog nennt sie („Gerade an“)", (f.description_placeholders?.alte_lb || "").includes(HAND), J(f.description_placeholders));
await svc("automation", "turn_off", { entity_id: HAND });
check("handgeschriebene aus: Hinweis weg", (await bis(async () => !(await issue("lade_bremse_doppelt")), 30000)) !== null);
check("handgeschriebene aus: wirksam aktiv", (await diag()).wirksam === "aktiv", J(await diag()));
await ha.fetchWithAuth("/api/config/automation/config/test_hand_lade_bremse", { method: "DELETE" });

// ---- 8) Derselbe Ablauf wie 4) mit dem Blueprint von 1.x: gleiche Schreibvorgänge, gleiches Logbuch ----
await bremsen("aus");
fs.mkdirSync(BP, { recursive: true });
fs.writeFileSync(path.join(BP, "fronius_akku_lade_bremse.yaml"), bp1x("fronius_akku_lade_bremse.yaml"));
await svc("automation", "reload");
const EIN = { cell_max_entity: ZMAX, power_entity: LEISTUNG, soc_entity: SOC, cell_max_no_entity: ZNR, cells_per_module_entity: ZJM,
  brake_mode_entity: STUFE, brake_limit_entity: GRENZE, brake_active_entity: EINGRIFF, mode_entity: MODUS,
  storage_mode_entity: SM, pv_limit_entity: PVL, release_power: 12800, option_auto: "auto", option_pv_limit: "pv_charge_limit" };
check("alte Lade-Bremse angelegt", (await automation("test_alte_lade_bremse", { alias: "Test alte Lade-Bremse",
  use_blueprint: { path: "test/fronius_akku_lade_bremse.yaml", input: EIN } })) === 200);
const ALT = "automation.test_alte_lade_bremse";
check("alte Lade-Bremse an", (await automationAn(ALT, "test_alte_lade_bremse")) !== null, J(await zustand(ALT)));
await ruhe();
const t8 = await haJetzt();
await zelle(3.46);
await bis(async () => Number(await wert(PVL)) === 2100, 120000);
await zelle(3.30);
await bis(async () => (await wert(SM)) === "auto" && (await wert(EINGRIFF)) === "off" && Number(await wert(GRENZE)) === 0, 45000);
await sleep(1500);
check("1.x: gleiche Schreibvorgänge wie 2.0", J(await geschrieben()) === J(liste4), J(await geschrieben()));
check("1.x: gleiches Logbuch wie 2.0", J(bremsZeilen(await logbuch(t8))) === J(log4), J({ bp: bremsZeilen(await logbuch(t8)), neu: log4 }));
await svc("automation", "turn_off", { entity_id: ALT });
await ruhe();

// ---- 9) Kennung der Logbuch-Zeilen (Z-183): seit dem Probelauf, dazwischen die Zeilen von 1.x ----
const K = await kennungen(ha, check, t3, [STUFE]);
const alle = (teil, art) => { const x = K.filter(teil); return x.length > 0 && x.every((e) => e.art === art); };
check("Kennung: bremst aktiv = Eingriff, im Probelauf = „hätte“, gelöst und „würde …“ zählen nicht",
  alle((e) => /^bremst auf/.test(e.message) && !/nur beobachtet/.test(e.message), "eingriff")
  && alle((e) => /^bremst auf/.test(e.message) && /nur beobachtet/.test(e.message), "haette")
  && alle((e) => /^(gelöst|Nur beobachten – würde)/.test(e.message), "info"), J(K.map((e) => [e.art, e.message.slice(0, 40)])));

// ---- aufräumen ----
await ha.fetchWithAuth("/api/config/automation/config/test_alte_lade_bremse", { method: "DELETE" });
fs.rmSync(path.join(BP, "fronius_akku_lade_bremse.yaml"), { force: true });
await svc("automation", "reload");
await bremsen("aus");
ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
