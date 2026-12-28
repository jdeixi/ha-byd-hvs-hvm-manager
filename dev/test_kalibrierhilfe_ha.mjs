// Baustein 5 im Wegwerf-HA (Z-036): „Kalibrierhilfe“ der Integration mit den Helfern von 1.x.
//   sh dev/wegwerf_ha.sh <Ordner> start mit-alt ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_kalibrierhilfe_ha.mjs <Ordner>
// Prüft: Stufe aus tut nichts, Dialog „Kalibrierhilfe“ (Entladebegrenzung ist Pflicht und hat keine Vorgabe; tiefste Zelle
// leer = Kennzahl; Einstellungen gespeichert), Probelauf „Nur beobachten“ (nur „würde“ an Steuermodus, Entladebegrenzung
// und Merker; der Wechselrichter bleibt unberührt), Ablauf aktiv (begrenzen; Akku lädt → lösen, Freigabe, „auto“, Skript),
// Hinweise „Entladen bleibt begrenzt“ und „läuft noch“ (handgeschriebene alte Automation, die „zuletzt“ nennt). Zum Schluss
// derselbe Ablauf mit dem Blueprint von 1.x: gleiche Zwischenstände, gleiche Schreibvorgänge, gleiches Logbuch.
// Die Kalibrierhilfe begrenzt erst, wenn ihr Merker seit 1 Stunde und „Laden & Halten“ seit 5 Minuten aus sind: Der Test
// stellt „zuletzt geändert“ über den Nachbau zurück (fronius_modbus.nachbau_setzen alt). Dauert etwa 12 Minuten.
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";

// Blueprints von 1.x aus einem festen Commit, nie aus dem Arbeitsbaum (dort arbeitet der Tab „Entwicklung“)
const BP_COMMIT = process.env.BP_COMMIT || "a8a933c"; // Paket 1.79.1
const bp1x = (n) => execFileSync("git", ["-C", path.join("..", "ha-byd-hvs-hvm-logger"), "show", `${BP_COMMIT}:blueprints/automation/${n}`]);

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200";
const NEU = "byd_hvs_manager";
const dir = process.argv[2];
if (!dir) { console.error("Ordner des Wegwerf-HA fehlt"); process.exit(2); }
let ok = 0, fail = 0;
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} ${name}${info !== "" ? `  (${info})` : ""}`); return cond; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const J = (x) => JSON.stringify(x);

async function verbinden() {
  for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 180) process.exit(2); await sleep(1000); }
  const h = await haTest(dir);
  for (let i = 0; i < 120; i++) { if ((await h.callWS({ type: "get_config" })).state === "RUNNING") break; await sleep(1000); }
  return h;
}
const ha = await verbinden();
const svc = (domain, service, service_data = {}) => ha.callWS({ type: "call_service", domain, service, service_data });
const alle = () => ha.callWS({ type: "get_states" });
const zustand = async (id) => (await alle()).find((s) => s.entity_id === id);
const wert = async (id) => (await zustand(id))?.state;
const bis = async (fn, ms = 15000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { const v = await fn(); if (v) return v; await sleep(300); } return null; };
const nachbau = (d) => svc("fronius_modbus", "nachbau_setzen", d);
const logbuch = async (seit) => (await ha.callWS({ type: "logbook/get_events", start_time: seit })).map((e) => e.message || "");
const vorlage = async (t) => (await (await ha.fetchWithAuth("/api/template", { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ template: t }) })).text()).trim();
const haJetzt = () => vorlage("{{ utcnow().isoformat() }}");
const epoch = async () => Math.floor(Number(await vorlage("{{ as_timestamp(utcnow()) }}")));
const geschrieben = async () => ((await zustand("sensor.nachbau_wr_schreiben")) || { attributes: { liste: [] } }).attributes.liste
  .map((x) => [x[0], String(x[1]).replace(/\.0$/, "")]);

// Bis kurz nach dem nächsten Minuten-Takt (in der Zeit von HA). Liegt er näher als „luft“ Sekunden, der übernächste.
async function takt(luft = 15) {
  const t = await epoch();
  let ziel = Math.ceil((t + 1) / 60) * 60;
  if (ziel - t < luft) ziel += 60;
  await sleep((ziel - t + 8) * 1000);
}

const SOC = "sensor.nachbau_wr_ladestand", SM = "select.nachbau_wr_speicher_steuermodus", EG = "number.nachbau_wr_entladegrenze";
const NL = "number.nachbau_wr_netz_ladeleistung", NE = "number.nachbau_wr_netz_entladeleistung";
const P = "sensor.test_leistung", ZMIN = "sensor.test_zelle_min", UBAT = "sensor.test_spannung", TUERME = "sensor.test_tuerme";
const MODUS = "input_select.akku_modus", HALTEN = "input_boolean.akku_laden_halten", BREMSE = "input_boolean.akku_bremse_eingriff";
const KALIB = "input_boolean.akku_kalibrierhilfe_eingriff", STUFE = "input_select.akku_kalibrierhilfe";
const ZULETZT = "input_datetime.akku_kalibrierhilfe_zuletzt", WERTE = "input_text.akku_kalibrierhilfe_werte";
const SKRIPT = "script.test_kalib_skript", SKRIPT_LIEF = "input_boolean.test_kalib_skript_lief";

// ---- Vorbereitung: 1.x aus, Eintrag, Helfer wie in 1.x ----
for (const alt of await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_logger" })) {
  if (!alt.disabled_by) await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
}
const eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);
const diagAlle = async () => (await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${eintrag.entry_id}`)).json()).data;
const diag = async () => (await diagAlle()).kalibrierhilfe;

const HELFER = [  // wie fronius-gen24/akku_steuerung_helfer.yaml von 1.x
  ["input_select", { name: "akku_modus", options: ["Automatik", "Laden aus Netz", "Entladen"] }],
  ["input_select", { name: "akku_kalibrierhilfe", options: ["Aus", "Nur beobachten", "Aktiv"] }],
  ["input_datetime", { name: "akku_kalibrierhilfe_zuletzt", has_date: true, has_time: true }],
  ["input_text", { name: "akku_kalibrierhilfe_werte", max: 120 }],
  ["input_boolean", { name: "akku_laden_halten" }],
  ["input_boolean", { name: "akku_bremse_eingriff" }],
  ["input_boolean", { name: "akku_kalibrierhilfe_eingriff" }],
  ["input_boolean", { name: "test_kalib_skript_lief" }],
];
for (const [dom, cfg] of HELFER) {
  if (!(await zustand(`${dom}.${cfg.name}`))) await ha.callWS({ type: `${dom}/create`, ...cfg });
}
await ha.fetchWithAuth("/api/config/script/config/test_kalib_skript", { method: "POST", headers: { "Content-Type": "application/json" },
  body: J({ alias: "Test Kalibrierhilfe Skript", sequence: [{ action: "input_boolean.turn_on", target: { entity_id: SKRIPT_LIEF } }] }) });
check("Helfer wie in 1.x und Test-Skript da", (await bis(async () => (await zustand(STUFE)) && (await zustand(ZULETZT)) && (await zustand(WERTE))
  && (await zustand(KALIB)) && (await zustand(BREMSE)) && (await zustand(HALTEN)) && (await zustand(SKRIPT)), 10000)) !== null);
const sensor = (id, v, unit) => ha.fetchWithAuth(`/api/states/${id}`, { method: "POST", headers: { "Content-Type": "application/json" },
  body: J({ state: String(v), attributes: unit ? { unit_of_measurement: unit } : {} }) });

async function optionen(schritt, eingabe) {
  let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: schritt });
  if (f.type !== "form") return f;
  return ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, eingabe);
}
const WR = { st_steuermodus: SM, st_netz_laden: NL, st_netz_entladen: NE, st_soc: SOC };
const steuerung = (stufe) => optionen("steuerung", { steuerung_stufe: stufe, steuerung_ziel: "mobile_app_testhandy", wechselrichter: WR, helfer: {},
  erweitert: { st_opt_auto: "auto", st_opt_laden: "charge_from_grid", st_opt_entladen: "discharge_to_grid", st_opt_sperren: "block_discharging" } });
// Zeitfenster: eine Stunde zurück bis drei Stunden vor (Ortszeit von HA)
const VON = await vorlage("{{ (now() - timedelta(hours=1)).strftime('%H:%M:00') }}");
const BIS_UHR = await vorlage("{{ (now() + timedelta(hours=3)).strftime('%H:%M:00') }}");
const EIGEN = { kh_leistung: P, kh_zelle_min: ZMIN, kh_spannung: UBAT, kh_tuerme: TUERME, kh_entladegrenze: EG };
const FENSTER = { kh_start: VON, kh_ende: BIS_UHR, kh_skript: SKRIPT };
const kalib = (stufe, entitaeten = EIGEN, einstellungen = FENSTER) =>
  optionen("kalibrierhilfe", { kalib_stufe: stufe, entitaeten, einstellungen });
const BP = path.join(dir, "blueprints", "automation", "test");
const automation = async (id, cfg) => (await ha.fetchWithAuth(`/api/config/automation/config/${id}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: J(cfg) })).status;
const issue = async (id) => (await ha.callWS({ type: "repairs/list_issues" })).issues.find((i) => i.domain === NEU && i.issue_id === id);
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
const khZeilen = (log) => log.filter((m) => /^(begrenzt|gelöst|würde Entladen)/.test(m));
const vorschlag = (schema, name) => { for (const x of schema || []) { if (x.name === name) return x.description?.suggested_value ?? x.default; const y = vorschlag(x.schema, name); if (y !== undefined) return y; } return undefined; };
const lage = async () => ({ sm: await wert(SM), eg: await wert(EG), kalib: await wert(KALIB), skript: await wert(SKRIPT_LIEF) });

async function ruhe() {  // Helfer „Aus“, Wechselrichter auto / 12800 W, Ladestand 20 %, entlädt 500 W, Zelle 3,25 V, 2 Türme, 400 V
  await svc("input_select", "select_option", { entity_id: STUFE, option: "Aus" });
  await svc("input_text", "set_value", { entity_id: WERTE, value: "" });
  await svc("input_boolean", "turn_off", { entity_id: KALIB });
  await svc("input_boolean", "turn_off", { entity_id: HALTEN });
  await svc("input_boolean", "turn_off", { entity_id: BREMSE });
  await svc("input_boolean", "turn_off", { entity_id: SKRIPT_LIEF });
  await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
  await svc("input_datetime", "set_datetime", { entity_id: ZULETZT, timestamp: 1700000000 });
  await nachbau({ fehler: false, weg: false, modus: "auto", soc: 20 });
  if ((await wert(EG)) !== "12800.0") await svc("number", "set_value", { entity_id: EG, value: 12800 });
  await sensor(P, 500, "W");
  await sensor(ZMIN, 3.25, "V");
  await sensor(UBAT, 400, "V");
  await sensor(TUERME, 2);
  await sleep(1500);
  await nachbau({ alt: { [KALIB]: 7200, [HALTEN]: 7200 }, liste_leeren: true });  // seit 2 h aus (Pause und Laden & Halten)
  await sleep(500);
}

// sauber anfangen
for (const id of ["test_alte_kalib", "test_hand_kalib"]) await ha.fetchWithAuth(`/api/config/automation/config/${id}`, { method: "DELETE" });
check("Akku-Steuerung von 2.0 (aus, nur Wechselrichter)", (await steuerung("aus")).type === "create_entry");
check("Dialog: Kalibrierhilfe aus (Anfang)", (await kalib("aus", {}, {})).type === "create_entry");
await ruhe();

// ---- 1) Stufe „aus“: nichts läuft ----
let d = await diag();
check("Stufe aus: Kalibrierhilfe läuft nicht", d && d.laeuft === false && d.stufe === "aus", J(d));
const t1 = await haJetzt();
await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });

// ---- 2) Dialog „Kalibrierhilfe“ (bleibt aus) ----
let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
check("Menü hat „Kalibrierhilfe“", (f.menu_options || []).includes("kalibrierhilfe"), J(f.menu_options));
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "kalibrierhilfe" });
check("Dialog zeigt sich (alte: –), Entladebegrenzung ohne Vorschlag, tiefste Zelle = Kennzahl, Leistung = byd", f.type === "form"
  && f.description_placeholders?.alte_kh === "–" && !vorschlag(f.data_schema, "kh_entladegrenze")
  && vorschlag(f.data_schema, "kh_zelle_min") === "sensor.akku_tiefste_zellspannung" && vorschlag(f.data_schema, "kh_leistung") === "sensor.byd_power",
  J({ p: f.description_placeholders, eg: vorschlag(f.data_schema, "kh_entladegrenze"), z: vorschlag(f.data_schema, "kh_zelle_min") }));
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { kalib_stufe: "aktiv", entitaeten: {}, einstellungen: {} });
check("Dialog: aktiv ohne Entladebegrenzung → Fehler „unvollständig“", f.type === "form" && f.errors?.base === "kalib_unvollstaendig", J(f.errors));
check("Dialog: Stufe aus mit Entitäten und Einstellungen 25 / 1,5 / 3,1 / 5 / 10000 / 03:00–09:30 / opt",
  (await kalib("aus", EIGEN, { kh_start_soc: 25, kh_strom: 1.5, kh_stopp: 3.1, kh_tage: 5, kh_freigabe: 10000, kh_start: "03:00:00",
    kh_ende: "09:30:00", kh_opt_grenze: "discharge_limit", kh_skript: SKRIPT })).type === "create_entry");
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "kalibrierhilfe" });
const vs = Object.fromEntries(["kh_leistung", "kh_zelle_min", "kh_spannung", "kh_tuerme", "kh_entladegrenze", "kh_stufe", "kh_zuletzt", "kh_werte",
  "kh_start_soc", "kh_strom", "kh_stopp", "kh_tage", "kh_freigabe", "kh_start", "kh_ende", "kh_opt_grenze", "kh_skript"].map((k) => [k, vorschlag(f.data_schema, k)]));
check("Dialog: gespeichert, Helfer mit Vorgabe", J(vs) === J({ kh_leistung: P, kh_zelle_min: ZMIN, kh_spannung: UBAT, kh_tuerme: TUERME,
  kh_entladegrenze: EG, kh_stufe: STUFE, kh_zuletzt: ZULETZT, kh_werte: WERTE, kh_start_soc: 25, kh_strom: 1.5, kh_stopp: 3.1, kh_tage: 5,
  kh_freigabe: 10000, kh_start: "03:00:00", kh_ende: "09:30:00", kh_opt_grenze: "discharge_limit", kh_skript: SKRIPT }), J(vs));
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { kalib_stufe: "aus", entitaeten: EIGEN,
  einstellungen: { kh_start_soc: 30, kh_strom: 1.7, kh_stopp: 3.14, kh_tage: 3, kh_freigabe: 12800, ...FENSTER } });
check("Dialog: Einstellungen zurück auf die Vorgaben, Fenster um jetzt", f.type === "create_entry", J(f.errors));

await takt();
check("Stufe aus: nach dem Takt nichts (Steuermodus auto, Merker aus, nichts geschrieben, kein Logbuch)", (await wert(SM)) === "auto"
  && (await wert(KALIB)) === "off" && (await geschrieben()).length === 0 && khZeilen(await logbuch(t1)).length === 0,
  J({ ...(await lage()), w: await geschrieben(), log: khZeilen(await logbuch(t1)) }));
await ruhe();

// ---- 3) Probelauf „Nur beobachten“: nur „würde“ an Steuermodus, Entladebegrenzung und Merker ----
check("Dialog: Kalibrierhilfe beobachten", (await kalib("beobachten")).type === "create_entry");
await sleep(1500);
d = await diag();
check("Beobachten: läuft, wirksam beobachten", d.laeuft && d.wirksam === "beobachten", J(d));
const t3 = await haJetzt();
const nSM = (await zustand(SM)).attributes.friendly_name, nEG = (await zustand(EG)).attributes.friendly_name;
const nKALIB = (await zustand(KALIB)).attributes.friendly_name;
const wuerde = (log) => log.filter((m) => m.startsWith("Nur beobachten – würde"));
await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
await takt();
const log3 = await logbuch(t3);
check("Probelauf: „begrenzt Entladen auf 1300 W …“ im Logbuch", khZeilen(log3).length >= 1
  && khZeilen(log3)[0] === `begrenzt Entladen auf 1300 W (1.7 A je Turm) bis ${BIS_UHR.slice(0, 5)} Uhr · Ladestand 20 % · tiefste Zelle 3.250 V (nur beobachtet)`,
  J(khZeilen(log3)));
check("Probelauf: „würde“ für Steuermodus, Entladebegrenzung (1300) und Merker (an)", wuerde(log3).includes(`Nur beobachten – würde ${nSM} auf „discharge_limit“ stellen`)
  && wuerde(log3).includes(`Nur beobachten – würde ${nEG} auf „1300“ stellen`) && wuerde(log3).includes(`Nur beobachten – würde ${nKALIB} auf „an“ stellen`),
  J(wuerde(log3)));
check("Probelauf: Wechselrichter und Merker unberührt", (await wert(SM)) === "auto" && (await wert(EG)) === "12800.0"
  && (await wert(KALIB)) === "off" && (await geschrieben()).length === 0, J({ ...(await lage()), w: await geschrieben() }));
check("Dialog: Kalibrierhilfe aus", (await kalib("aus")).type === "create_entry");
await ruhe();

// ---- 4) Aktiv: begrenzen, dann lädt der Akku → lösen ----
check("Dialog: Kalibrierhilfe aktiv", (await kalib("aktiv")).type === "create_entry");
await sleep(1500);
d = await diag();
check("Aktiv: wirksam aktiv", d.wirksam === "aktiv", J(d));
async function ablauf() {  // derselbe Ablauf für 2.0 und 1.x; gibt die Zwischenstände zurück
  const s = {};
  const t0 = await haJetzt();
  await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });  // löst sofort aus (Stufe geändert)
  await takt();
  s.nach_begrenzen = await lage();
  await sensor(P, -800, "W");  // der Akku lädt
  await takt();
  s.nach_loesen = await lage();
  s.zuletzt_gleich = (await zustand(ZULETZT)).attributes.timestamp === 1700000000;  // nicht vollständig: „zuletzt“ bleibt
  s.geschrieben = await geschrieben();
  s.log = khZeilen(await logbuch(t0));
  return s;
}
const s4 = await ablauf();
check("begrenzt: Steuermodus discharge_limit, 1300 W, Merker an", J(s4.nach_begrenzen) === J({ sm: "discharge_limit", eg: "1300.0", kalib: "on", skript: "off" }),
  J(s4.nach_begrenzen));
check("lädt: gelöst – 12800 W, auto, Merker aus, Skript lief, „zuletzt“ unverändert", J(s4.nach_loesen) === J({ sm: "auto", eg: "12800.0", kalib: "off", skript: "on" })
  && s4.zuletzt_gleich, J({ ...s4.nach_loesen, z: s4.zuletzt_gleich }));
check("Schreibvorgänge: discharge_limit, 1300, 12800, auto", J(s4.geschrieben) === J([["steuermodus", "discharge_limit"], ["entladegrenze", "1300"],
  ["entladegrenze", "12800"], ["steuermodus", "auto"]]), J(s4.geschrieben));
check("Logbuch: genau diese Zeilen", J(s4.log) === J([
  `begrenzt Entladen auf 1300 W (1.7 A je Turm) bis ${BIS_UHR.slice(0, 5)} Uhr · Ladestand 20 % · tiefste Zelle 3.250 V`,
  "gelöst (Akku lädt) · Ladestand 20 % · tiefste Zelle 3.250 V"]), J(s4.log));
await ruhe();

// ---- 5) Hinweis „Entladen bleibt begrenzt“: Merker an, Steuermodus discharge_limit, niemand löst ----
check("Dialog: Kalibrierhilfe aus", (await kalib("aus")).type === "create_entry");
await svc("input_boolean", "turn_on", { entity_id: KALIB });
await nachbau({ modus: "discharge_limit" });
// gespeicherte Einstellungen stoßen die Prüfung an (sonst erst im 15-Minuten-Takt); „beobachten“ zählt wie „aus“ als niemand
check("Dialog: Kalibrierhilfe beobachten (niemand löst)", (await kalib("beobachten")).type === "create_entry");
check("Hinweis „Entladen bleibt begrenzt“", (await bis(async () => issue("kalib_haengt"), 200000)) !== null, J((await diagAlle()).hinweise));
check("Dialog: Kalibrierhilfe aktiv", (await kalib("aktiv")).type === "create_entry");
check("aktiv: Hinweis weg", (await bis(async () => !(await issue("kalib_haengt")), 200000)) !== null, J((await diagAlle()).hinweise));
check("aktiv: löst (Stufe der Karte „Aus“) – Steuermodus auto, Merker aus", (await bis(async () => (await wert(SM)) === "auto" && (await wert(KALIB)) === "off", 90000)) !== null,
  J(await lage()));
await ruhe();

// ---- 6) Handgeschriebene alte Automation an: 2.0 beobachtet, Hinweis unter „Reparaturen“ ----
check("handgeschriebene angelegt", (await automation("test_hand_kalib", { alias: "Test Hand Kalib",
  triggers: [{ trigger: "state", entity_id: SOC }], conditions: [{ condition: "template", value_template: "{{ false }}" }],
  actions: [{ action: "input_datetime.set_datetime", target: { entity_id: ZULETZT }, data: { timestamp: 0 } }] })) === 200);
const HAND = "automation.test_hand_kalib";
check("handgeschriebene an", (await automationAn(HAND, "test_hand_kalib")) !== null, J(await zustand(HAND)));
check("handgeschriebene an: 2.0 wirksam beobachten", (await bis(async () => { const x = await diag(); return x.wirksam === "beobachten" && x.alte_an === 1; }, 10000)) !== null,
  J(await diag()));
check("Hinweis „Kalibrierhilfe läuft noch“", (await bis(async () => issue("kalib_doppelt"), 200000)) !== null, J((await diagAlle()).hinweise));
check("Hinweis nennt die handgeschriebene", ((await issue("kalib_doppelt"))?.translation_placeholders?.kalib_links || "").includes(HAND));
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "kalibrierhilfe" });
check("Dialog nennt sie („Gerade an“)", (f.description_placeholders?.alte_kh || "").includes(HAND), J(f.description_placeholders));
await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { kalib_stufe: "aktiv", entitaeten: EIGEN, einstellungen: FENSTER });
await svc("automation", "turn_off", { entity_id: HAND });
check("handgeschriebene aus: Hinweis weg", (await bis(async () => !(await issue("kalib_doppelt")), 30000)) !== null);
check("handgeschriebene aus: wirksam aktiv", (await diag()).wirksam === "aktiv", J(await diag()));
await ha.fetchWithAuth("/api/config/automation/config/test_hand_kalib", { method: "DELETE" });

// ---- 7) Derselbe Ablauf wie 4) mit dem Blueprint von 1.x: gleiche Zwischenstände, Schreibvorgänge und Logbuch ----
check("Dialog: Kalibrierhilfe aus", (await kalib("aus")).type === "create_entry");
await ruhe();
fs.mkdirSync(BP, { recursive: true });
fs.writeFileSync(path.join(BP, "fronius_akku_kalibrierhilfe.yaml"), bp1x("fronius_akku_kalibrierhilfe.yaml"));
await svc("automation", "reload");
const EIN = { soc_entity: SOC, power_entity: P, cell_min_entity: ZMIN, voltage_entity: UBAT, towers_entity: TUERME, cal_mode_entity: STUFE,
  cal_active_entity: KALIB, last_run_entity: ZULETZT, values_entity: WERTE, mode_entity: MODUS, brake_active_entity: BREMSE, hold_entity: HALTEN,
  storage_mode_entity: SM, discharge_limit_entity: EG, option_auto: "auto", option_limit: "discharge_limit", release_power: 12800,
  start_time: VON, end_time: BIS_UHR, start_soc: 30, current_per_tower: 1.7, stop_voltage: 3.14, min_days: 3,
  release_actions: [{ action: "script.turn_on", target: { entity_id: SKRIPT } }], notify_actions: [] };
check("alte Automation angelegt", (await automation("test_alte_kalib", { alias: "Test alte Kalib",
  use_blueprint: { path: "test/fronius_akku_kalibrierhilfe.yaml", input: EIN } })) === 200);
const ALT = "automation.test_alte_kalib";
check("alte Automation an", (await automationAn(ALT, "test_alte_kalib")) !== null, J(await zustand(ALT)));
check("Dialog: aus ohne eigene Entitäten", (await kalib("aus", {}, {})).type === "create_entry");
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "kalibrierhilfe" });
check("Dialog: Vorgaben aus der alten Automation (Begrenzung, Leistung, Zelle, Skript, Fenster), nennt sie", vorschlag(f.data_schema, "kh_entladegrenze") === EG
  && vorschlag(f.data_schema, "kh_leistung") === P && vorschlag(f.data_schema, "kh_zelle_min") === ZMIN && vorschlag(f.data_schema, "kh_skript") === SKRIPT
  && vorschlag(f.data_schema, "kh_start") === VON && (f.description_placeholders?.alte_kh || "").includes(ALT),
  J({ eg: vorschlag(f.data_schema, "kh_entladegrenze"), sk: vorschlag(f.data_schema, "kh_skript"), st: vorschlag(f.data_schema, "kh_start"), alte: f.description_placeholders }));
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { kalib_stufe: "aus", entitaeten: EIGEN, einstellungen: FENSTER });
check("Dialog: aus gespeichert", f.type === "create_entry", J(f.errors));
await ruhe();
const s7 = await ablauf();
check("1.x: gleiche Zwischenstände, Schreibvorgänge und Logbuch wie 2.0", J(s7) === J(s4), J({ bp: s7, neu: s4 }));
await svc("automation", "turn_off", { entity_id: ALT });
await ruhe();

// ---- aufräumen ----
await ha.fetchWithAuth("/api/config/automation/config/test_alte_kalib", { method: "DELETE" });
fs.rmSync(path.join(BP, "fronius_akku_kalibrierhilfe.yaml"), { force: true });
await svc("automation", "reload");
await kalib("aus", {}, {});
ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
