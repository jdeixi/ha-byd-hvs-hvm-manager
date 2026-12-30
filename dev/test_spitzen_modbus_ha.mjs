// „Spitzen kappen ohne Web-Zugang“ der Integration (Z-117) im Wegwerf-HA mit den Helfern von 1.x.
//   sh dev/wegwerf_ha.sh <Ordner> start mit-alt ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_spitzen_modbus_ha.mjs <Ordner>
// Prüft: Stufe aus tut nichts; Dialog (Pflicht, fehlender Text-Helfer mit Namen, Vorschläge aus den anderen Dialogen, gespeichert); Probelauf
// (nur „würde“, Merker und Wechselrichter unberührt); aktiv: unter dem Vorrat sperren, Spitze nach 40 s begrenzen, danach wieder sperren, über
// dem Vorrat lösen; Häkchen weg löst; Hinweis „Entladen bleibt gesperrt“; „Alles zurücksetzen“ löst eine Sperre, für die niemand mehr sorgt;
// alte Automation an: 2.0 beobachtet, Hinweis, Vorschläge samt Schalter und Vorrat aus dem Helfer. Zum Schluss derselbe Ablauf mit dem
// Blueprint von 1.x: gleiche Zwischenstände, Schreibvorgänge und Zeilen im Logbuch.
// Sie beginnt erst, wenn Akku-Modus, Laden & Halten und ihr Merker schon eine Weile gleich sind: Der Test stellt „zuletzt geändert“ über den
// Nachbau zurück (fronius_modbus.nachbau_setzen alt). Dauert etwa 35 Minuten.
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";

// Blueprints von 1.x aus einem festen Commit, nie aus dem Arbeitsbaum (dort arbeitet der Tab „Entwicklung“)
const BP_COMMIT = process.env.BP_COMMIT || "4d2dc37"; // Paket 1.79.7
const bp1x = (n) => execFileSync("git", ["-C", path.join("..", "ha-byd-hvs-hvm-logger"), "show", `${BP_COMMIT}:blueprints/automation/${n}`]);

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200";
const NEU = "byd_hvs_manager";
const dir = process.argv[2];
if (!dir) { console.error("Ordner des Wegwerf-HA fehlt"); process.exit(2); }
let ok = 0, fail = 0;
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} ${name}${info !== "" ? `  (${info})` : ""}`); return cond; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const J = (x) => JSON.stringify(x);

for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 180) process.exit(2); await sleep(1000); }
const ha = await haTest(dir);
for (let i = 0; i < 120; i++) { if ((await ha.callWS({ type: "get_config" })).state === "RUNNING") break; await sleep(1000); }
const HA_V = (await ha.callWS({ type: "get_config" })).version;
const svc = (domain, service, service_data = {}) => ha.callWS({ type: "call_service", domain, service, service_data });
const zustand = async (id) => (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id === id);
const wert = async (id) => (await zustand(id))?.state;
const bis = async (fn, ms = 15000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { const v = await fn(); if (v) return v; await sleep(400); } return null; };
const nachbau = (d) => svc("fronius_modbus", "nachbau_setzen", d);
const logbuch = async (seit) => (await ha.callWS({ type: "logbook/get_events", start_time: seit })).map((e) => e.message || "");
const vorlage = async (t) => (await (await ha.fetchWithAuth("/api/template", { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ template: t }) })).text()).trim();
const haJetzt = () => vorlage("{{ utcnow().isoformat() }}");
const epoch = async () => Math.floor(Number(await vorlage("{{ as_timestamp(utcnow()) }}")));
const geschrieben = async () => ((await zustand("sensor.nachbau_wr_schreiben")) || { attributes: { liste: [] } }).attributes.liste
  .map((x) => [x[0], String(x[1]).replace(/\.0$/, "")]);

// Bis kurz nach dem nächsten Takt (Sekunde 20 jeder Minute, Zeit von HA). Liegt er näher als 8 s, der übernächste.
async function takt(danach = 8) {
  const t = await epoch();
  let ziel = Math.ceil((t - 20 + 1) / 60) * 60 + 20;
  if (ziel - t < 8) ziel += 60;
  await sleep((ziel - t + danach) * 1000);
}

const SOC = "sensor.nachbau_wr_ladestand", SM = "select.nachbau_wr_speicher_steuermodus", EG = "number.nachbau_wr_entladegrenze";
const P = "sensor.test_leistung", NETZ = "sensor.test_netzleistung";
const MODUS = "input_select.akku_modus", HALTEN = "input_boolean.akku_laden_halten", STUFE = "input_select.akku_lastspitzen";
const WERTE = "input_text.akku_lastspitzen_werte", MONATE = "input_text.akku_lastspitzen_monate", MERKER = "input_text.akku_spitzen_modbus_merker";
const SKRIPT = "script.test_spitzen_skript", SKRIPT_LIEF = "input_boolean.test_spitzen_skript_lief";

// ---- Vorbereitung: 1.x aus, Eintrag, Helfer wie in 1.x – noch ohne den Merker ----
for (const alt of await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_logger" })) {
  if (!alt.disabled_by) await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
}
const eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);
const diagAlle = async () => (await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${eintrag.entry_id}`)).json()).data;
const diag = async () => (await diagAlle()).spitzen_modbus;

const HELFER = [
  ["input_select", { name: "akku_modus", options: ["Automatik", "Laden aus Netz", "Entladen"] }],
  ["input_select", { name: "akku_lastspitzen", options: ["Aus", "Nur beobachten", "Aktiv"] }],
  ["input_text", { name: "akku_lastspitzen_werte", max: 200 }],
  ["input_text", { name: "akku_lastspitzen_monate", max: 255 }],
  ["input_boolean", { name: "akku_laden_halten" }],
  ["input_boolean", { name: "akku_bremse_eingriff" }],
  ["input_boolean", { name: "akku_kalibrierhilfe_eingriff" }],
  ["input_boolean", { name: "akku_halten_sperre_eingriff" }],
  ["input_boolean", { name: "test_spitzen_skript_lief" }],
];
for (const [dom, cfg] of HELFER) {
  if (!(await zustand(`${dom}.${cfg.name}`))) await ha.callWS({ type: `${dom}/create`, ...cfg });
}
await ha.fetchWithAuth("/api/config/script/config/test_spitzen_skript", { method: "POST", headers: { "Content-Type": "application/json" },
  body: J({ alias: "Test Spitzen Skript", sequence: [{ action: "input_boolean.turn_on", target: { entity_id: SKRIPT_LIEF } }] }) });
check("Helfer wie in 1.x und Test-Skript da, der Merker fehlt", (await bis(async () => (await zustand(STUFE)) && (await zustand(WERTE)) && (await zustand(MONATE))
  && (await zustand(HALTEN)) && (await zustand(SKRIPT)), 10000)) !== null && !(await zustand(MERKER)));
const sensor = (id, v, unit) => ha.fetchWithAuth(`/api/states/${id}`, { method: "POST", headers: { "Content-Type": "application/json" },
  body: J({ state: String(v), attributes: unit ? { unit_of_measurement: unit } : {} }) });

const auf = async (schritt) => {
  const f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  return schritt ? ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: schritt }) : f;
};
const senden = (f, eingabe) => ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, eingabe);
async function optionen(schritt, eingabe) { const f = await auf(schritt); return f.type === "form" ? senden(f, eingabe) : f; }
const steuerung = (stufe) => optionen("steuerung", { steuerung_stufe: stufe, steuerung_ziel: "mobile_app_testhandy",
  wechselrichter: { st_steuermodus: SM, st_netz_laden: "number.nachbau_wr_netz_ladeleistung", st_netz_entladen: "number.nachbau_wr_netz_entladeleistung", st_soc: SOC },
  helfer: {}, erweitert: { st_opt_auto: "auto", st_opt_laden: "charge_from_grid", st_opt_entladen: "discharge_to_grid", st_opt_sperren: "block_discharging" } });
const EIGEN = { sm_netzleistung: NETZ, sm_leistung: P, sm_entladegrenze: EG };
const eingabe = (stufe, ein = true, entitaeten = EIGEN, mehr = {}) => ({ spitzen_modbus_stufe: stufe, sm_ein: ein, sm_vorrat: 20, ...mehr, entitaeten,
  notstrom: {}, einstellungen: { sm_freigabe: 12800, sm_opt_grenze: "discharge_limit", sm_skript: SKRIPT } });
const spitzen = (stufe, ein, entitaeten, mehr) => optionen("spitzen_modbus", eingabe(stufe, ein, entitaeten, mehr));
const vorschlag = (schema, name) => { for (const x of schema || []) { if (x.name === name) return x.description?.suggested_value ?? x.default; const y = vorschlag(x.schema, name); if (y !== undefined) return y; } return undefined; };
const issue = async (id) => (await ha.callWS({ type: "repairs/list_issues" })).issues.find((i) => i.domain === NEU && i.issue_id === id);
const zeilen = (log) => log.filter((m) => /^(begrenzt das|gelöst \(|würde das Entladen|Achtung)/.test(m));
const merker = async () => { try { const m = JSON.parse(await wert(MERKER)); delete m.t; delete m.u; return m; } catch { return null; } };
const lage = async () => ({ sm: await wert(SM), eg: await wert(EG), merker: await merker(), skript: await wert(SKRIPT_LIEF) });
const altern = () => nachbau({ alt: { [MODUS]: 7200, [HALTEN]: 7200, [MERKER]: 7200, [SM]: 7200 } });

async function ruhe() {  // Karte „Aus“, Wechselrichter auto / 12800 W, Ladestand 50 %, Netz 300 W, Akku 0 W, Merker leer
  await svc("input_select", "select_option", { entity_id: STUFE, option: "Aus" });
  await nachbau({ fehler: false, weg: false, modus: "auto", soc: 50 });
  await svc("input_boolean", "turn_off", { entity_id: HALTEN });
  await svc("input_boolean", "turn_off", { entity_id: SKRIPT_LIEF });
  await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
  if ((await wert(EG)) !== "12800.0") await svc("number", "set_value", { entity_id: EG, value: 12800 });
  await sensor(P, 0, "W");
  await sensor(NETZ, 300, "W");
  await sleep(12000);  // „Steuermodus umgestellt“ wartet 10 s; ein Lauf, der dadurch noch beginnt, soll den Merker nicht mehr sehen
  if (await zustand(MERKER)) await svc("input_text", "set_value", { entity_id: MERKER, value: "" });
  await sleep(1500);
  await altern();
  await nachbau({ liste_leeren: true });
  await sleep(500);
}

// ---- 1) Stufe „aus“ und der Dialog ----
check("Akku-Steuerung von 2.0 (aus, nur Wechselrichter)", (await steuerung("aus")).type === "create_entry");
let d = await diag();
check("Stufe aus: läuft nicht", d && d.laeuft === false && d.stufe === "aus", J(d));
let f = await auf();
check("Menü hat „Spitzen kappen ohne Web-Zugang“ nach „Lastspitzen“", (f.menu_options || []).indexOf("spitzen_modbus") === (f.menu_options || []).indexOf("lastspitzen") + 1, J(f.menu_options));
f = await auf("spitzen_modbus");
check("Dialog: ohne Häkchen, Vorrat 20, Akku-Leistung = byd, nichts eingetragen, nennt den Helfer", f.type === "form" && f.description_placeholders?.alte_sm === "–"
  && f.description_placeholders?.merker === MERKER && vorschlag(f.data_schema, "sm_ein") === false && vorschlag(f.data_schema, "sm_vorrat") === 20
  && vorschlag(f.data_schema, "sm_leistung") === "sensor.byd_power" && !vorschlag(f.data_schema, "sm_entladegrenze") && !vorschlag(f.data_schema, "sm_netzleistung"),
  J([f.description_placeholders, vorschlag(f.data_schema, "sm_ein"), vorschlag(f.data_schema, "sm_vorrat"), vorschlag(f.data_schema, "sm_leistung")]));
f = await senden(f, eingabe("beobachten", true, {}));
check("Dialog: ohne Entitäten → Fehler „unvollständig“", f.type === "form" && f.errors?.base === "spitzen_modbus_unvollstaendig", J(f.errors));
f = await senden(f, eingabe("beobachten"));
check("Dialog: Text-Helfer fehlt → Fehler mit Namen, Eingaben bleiben", f.type === "form" && f.errors?.base === "spitzen_modbus_helfer"
  && f.description_placeholders?.merker === MERKER && vorschlag(f.data_schema, "sm_entladegrenze") === EG && vorschlag(f.data_schema, "sm_ein") === true, J([f.errors, f.description_placeholders]));
check("Dialog: Stufe aus geht auch ohne den Helfer", (await spitzen("aus", false, {})).type === "create_entry");
// genau so, wie es die Meldung sagt: Helfer „Text“ mit diesem Namen und den Vorgaben von HA
await ha.callWS({ type: "input_text/create", name: "Akku Spitzen Modbus Merker" });
check("Helfer mit dem Namen aus der Meldung heißt wie erwartet", (await bis(async () => zustand(MERKER), 10000)) !== null);
await sleep(1000);
await ruhe();

const t1 = await haJetzt();
await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
await nachbau({ soc: 15 });
await takt();
check("Stufe aus: unter dem Vorrat geschieht nichts", (await wert(SM)) === "auto" && (await geschrieben()).length === 0 && zeilen(await logbuch(t1)).length === 0,
  J([await lage(), zeilen(await logbuch(t1))]));
check("Dialog: aktiv ohne Häkchen", (await spitzen("aktiv", false)).type === "create_entry");
await altern();
await takt();
check("aktiv ohne Häkchen: beginnt nicht", (await wert(SM)) === "auto" && (await geschrieben()).length === 0, J(await lage()));
f = await auf("spitzen_modbus");
const vs = Object.fromEntries(["spitzen_modbus_stufe", "sm_ein", "sm_vorrat", "sm_netzleistung", "sm_leistung", "sm_entladegrenze", "sm_freigabe", "sm_opt_grenze", "sm_skript"]
  .map((k) => [k, vorschlag(f.data_schema, k)]));
check("Dialog: gespeichert", J(vs) === J({ spitzen_modbus_stufe: "aktiv", sm_ein: false, sm_vorrat: 20, ...EIGEN, sm_freigabe: 12800, sm_opt_grenze: "discharge_limit", sm_skript: SKRIPT }), J(vs));
await ruhe();

// ---- 2) Probelauf ----
check("Dialog: beobachten mit Häkchen", (await spitzen("beobachten")).type === "create_entry");
await sleep(1500);
d = await diag();
check("Beobachten: läuft, wirksam beobachten", d.laeuft && d.wirksam === "beobachten", J(d));
const t2 = await haJetzt();
const nSM = (await zustand(SM)).attributes.friendly_name;
await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
await nachbau({ soc: 15 });
await altern();
await takt();
const log2 = await logbuch(t2);
check("Probelauf: Zeile mit „(nur beobachtet)“", J(zeilen(log2)) === J(["begrenzt das Entladen: gesperrt (Vorrat 20 %) · Ladestand 15 % (nur beobachtet)"]), J(zeilen(log2)));
check("Probelauf: „würde … block_discharging“, nichts über den Merker", log2.includes(`Nur beobachten – würde ${nSM} auf „block_discharging“ stellen`)
  && !log2.some((m) => /würde.*Merker/.test(m)), J(log2.filter((m) => m.startsWith("Nur beob"))));
check("Probelauf: Wechselrichter und Merker unberührt", (await wert(SM)) === "auto" && (await wert(MERKER)) === "" && (await geschrieben()).length === 0, J(await lage()));
check("Dialog: aus", (await spitzen("aus")).type === "create_entry");
await ruhe();

// ---- 3) Aktiv: sperren, Spitze, wieder sperren, lösen ----
check("Dialog: aktiv mit Häkchen", (await spitzen("aktiv")).type === "create_entry");
await sleep(1500);
d = await diag();
check("Aktiv: wirksam aktiv", d.wirksam === "aktiv", J(d));
async function ablauf() {  // derselbe Ablauf für 2.0 und 1.x; gibt die Zwischenstände zurück
  const s = {}, t0 = await haJetzt();
  await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
  await nachbau({ soc: 15 });
  await altern();
  await takt();
  s.gesperrt = await lage();
  await sensor(NETZ, 3100, "W");  // Haus braucht 3100 W, Grenze 2000 W → der Akku liefert 1500 W
  await takt(25);
  s.wartet = await lage();        // die 40 s laufen noch
  await sleep(30000);
  s.spitze = await lage();
  await sensor(NETZ, 700, "W"); await sensor(P, 900, "W");  // Haus nur noch 1600 W
  await bis(async () => (await wert(SM)) === "block_discharging", 260000);
  await sleep(4000);
  s.vorbei = await lage();
  await sensor(NETZ, 300, "W"); await sensor(P, 0, "W");
  await nachbau({ soc: 24 });     // 3 Punkte über dem Vorrat
  await bis(async () => (await wert(SM)) === "auto", 330000);
  await sleep(6000);
  s.geloest = { ...(await lage()), merker: undefined };  // der Merker bleibt, bis kein eigener Befehl mehr unterwegs sein kann
  s.leer = (await bis(async () => (await wert(MERKER)) === "", 330000)) !== null;
  await sleep(3000);
  s.geschrieben = await geschrieben();
  s.log = zeilen(await logbuch(t0));
  return s;
}
const s3 = await ablauf();
check("unter dem Vorrat: gesperrt, Merker an", J(s3.gesperrt) === J({ sm: "block_discharging", eg: "12800.0", merker: { s: "an", m: "r" }, skript: "off" }), J(s3.gesperrt));
check("Spitze: wartet erst 40 s", s3.wartet.sm === "block_discharging", J(s3.wartet));
check("Spitze: begrenzt auf 1500 W", J(s3.spitze) === J({ sm: "discharge_limit", eg: "1500.0", merker: { s: "an", m: "k", w: 1500 }, skript: "off" }), J(s3.spitze));
check("Spitze vorbei: wieder gesperrt", s3.vorbei.sm === "block_discharging" && J(s3.vorbei.merker) === J({ s: "an", m: "r" }), J(s3.vorbei));
check("Ladestand 24 %: gelöst, Skript lief", s3.geloest.sm === "auto" && s3.geloest.skript === "on", J(s3.geloest));
check("Merker danach leer", s3.leer, await wert(MERKER));
check("Schreibvorgänge in dieser Reihenfolge", J(s3.geschrieben) === J([["steuermodus", "block_discharging"], ["steuermodus", "discharge_limit"], ["entladegrenze", "1500"],
  ["steuermodus", "block_discharging"], ["steuermodus", "auto"]]), J(s3.geschrieben));
check("Logbuch: genau diese Zeilen", J(s3.log) === J(["begrenzt das Entladen: gesperrt (Vorrat 20 %) · Ladestand 15 %",
  "begrenzt das Entladen auf 1,5 kW (Spitze: Bedarf 3,1 kW, Grenze 2 kW) · Ladestand 15 %",
  "begrenzt das Entladen: gesperrt (Vorrat 20 %), Spitze vorbei · Ladestand 15 %", "gelöst (Vorrat wieder voll) · Ladestand 24 %"]), J(s3.log));
await ruhe();

// ---- 4) Häkchen weg löst; Stufe weg löst nicht: Hinweis ----
const sperren = async () => {
  await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
  await nachbau({ soc: 15 });
  await altern();
  return bis(async () => (await wert(SM)) === "block_discharging", 130000);
};
check("sperrt wieder", (await sperren()) !== null, J(await lage()));
check("Dialog: Häkchen weg", (await spitzen("aktiv", false)).type === "create_entry");
check("Häkchen weg: gelöst, ohne auf den Takt zu warten", (await bis(async () => (await wert(SM)) === "auto", 25000)) !== null, J(await lage()));
await ruhe();
check("Dialog: Häkchen wieder da", (await spitzen("aktiv")).type === "create_entry");
check("sperrt wieder (2)", (await sperren()) !== null, J(await lage()));
check("Dialog: Stufe aus, während gesperrt ist", (await spitzen("aus")).type === "create_entry");
check("Hinweis „Entladen bleibt gesperrt“", (await bis(async () => issue("spitzen_modbus_haengt"), 200000)) !== null, J((await diagAlle()).hinweise));
check("nichts gelöst", (await wert(SM)) === "block_discharging");
check("Dialog: wie im Hinweis – Häkchen weg, Stufe aktiv", (await spitzen("aktiv", false)).type === "create_entry");
check("gelöst", (await bis(async () => (await wert(SM)) === "auto", 90000)) !== null, J(await lage()));
check("Hinweis weg", (await bis(async () => !(await issue("spitzen_modbus_haengt")), 200000)) !== null, J((await diagAlle()).hinweise));
await ruhe();

// ---- 5) „Alles zurücksetzen“: mit der laufenden Funktion, und wenn niemand mehr löst ----
const knopf = (await ha.callWS({ type: "config/entity_registry/list" })).find((e) => e.platform === NEU && e.unique_id.endsWith("_zuruecksetzen"));
const stand = async () => ((await zustand(knopf.entity_id)) || {}).attributes || {};
const zurueck = async () => { await svc("button", "press", { entity_id: knopf.entity_id }); await sleep(1500); await bis(async () => (await stand()).phase !== "laeuft", 480000); return stand(); };
check("Dialog: aktiv mit Häkchen; Akku-Steuerung aktiv", (await spitzen("aktiv")).type === "create_entry" && (await steuerung("aktiv")).type === "create_entry");
check("sperrt wieder (3)", (await sperren()) !== null, J(await lage()));
let z = await zurueck();
check("Zurücksetzen, Funktion aktiv: sie löst selbst, Stufe der Karte „Aus“", ["fertig", "nachgeholfen"].includes(z.phase) && (z.lief || []).includes("peaks")
  && (await wert(SM)) === "auto" && (await wert(STUFE)) === "Aus", J([z, await lage()]));
await bis(async () => (await wert(MERKER)) === "", 330000);
await ruhe();
check("sperrt wieder (4)", (await sperren()) !== null, J(await lage()));
check("Dialog: Stufe aus, während gesperrt ist (2)", (await spitzen("aus")).type === "create_entry");
z = await zurueck();
check("Zurücksetzen, niemand löst: nachgeholfen, auf „auto“", z.phase === "nachgeholfen" && (await wert(SM)) === "auto", J([z, await lage()]));
check("Dialog: Akku-Steuerung wieder aus", (await steuerung("aus")).type === "create_entry");
await ruhe();

// ---- 6) Alte Automation an: Vorschläge, 2.0 beobachtet, Hinweis; dann derselbe Ablauf mit dem Blueprint ----
const BP = path.join(dir, "blueprints", "automation", "test");
fs.mkdirSync(BP, { recursive: true });
fs.writeFileSync(path.join(BP, "fronius_akku_spitzen_modbus.yaml"), bp1x("fronius_akku_spitzen_modbus.yaml"));
await svc("automation", "reload");
const automation = async (id, cfg) => (await ha.fetchWithAuth(`/api/config/automation/config/${id}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: J(cfg) })).status;
await svc("input_text", "set_value", { entity_id: WERTE, value: '{"kd":1,"s":20,"l":2000}' });
check("alte Automation angelegt", (await automation("test_alte_spitzen", { alias: "Test alte Spitzen", use_blueprint: { path: "test/fronius_akku_spitzen_modbus.yaml", input: {
  grid_power_entity: NETZ, storage_mode_entity: SM, discharge_limit_entity: EG, soc_entity: SOC, power_entity: P,
  release_actions: [{ action: "script.turn_on", target: { entity_id: SKRIPT } }], notify_actions: [] } } })) === 200);
const ALT = "automation.test_alte_spitzen";
check("alte Automation an", (await bis(async () => { const x = await zustand(ALT); if (x && x.state === "off") await svc("automation", "turn_on", { entity_id: ALT }); return x && x.state === "on"; }, 30000)) !== null, J(await zustand(ALT)));
await svc("input_text", "set_value", { entity_id: WERTE, value: '{"kd":1,"s":25}' });
// ein Eintrag, in dem der Dialog nie gespeichert wurde, bekommt die Vorschläge; hier sind sie schon gespeichert – darum nur Leistung und Namen
f = await auf("spitzen_modbus");
check("Dialog nennt die alte Automation", (f.description_placeholders?.alte_sm || "").includes(ALT), J(f.description_placeholders));
check("Dialog: aktiv, während die alte an ist", (await senden(f, eingabe("aktiv"))).type === "create_entry");
check("2.0 beobachtet nur", (await bis(async () => { const x = await diag(); return x.wirksam === "beobachten" && x.alte_an === 1; }, 10000)) !== null, J(await diag()));
check("Hinweis „läuft noch“ nennt sie", ((await bis(async () => issue("spitzen_modbus_doppelt"), 200000))?.translation_placeholders?.spitzen_modbus_links || "").includes(ALT), J((await diagAlle()).hinweise));
check("Dialog: aus", (await spitzen("aus")).type === "create_entry");
check("Hinweis weg (2)", (await bis(async () => !(await issue("spitzen_modbus_doppelt")), 200000)) !== null);
await svc("input_text", "set_value", { entity_id: WERTE, value: '{"kd":1,"s":20,"l":2000}' });
await ruhe();
const s6 = await ablauf();
check("1.x: gleiche Zwischenstände, Schreibvorgänge und Logbuch wie 2.0", J(s6) === J(s3), J({ bp: s6, neu: s3 }));

// ---- aufräumen ----
await ha.fetchWithAuth("/api/config/automation/config/test_alte_spitzen", { method: "DELETE" });
fs.rmSync(path.join(BP, "fronius_akku_spitzen_modbus.yaml"), { force: true });
await svc("automation", "reload");
ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen – HA ${HA_V}`);
process.exit(fail ? 1 : 0);
