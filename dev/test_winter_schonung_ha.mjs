// Baustein 4 im Wegwerf-HA (Z-035): „Winter-Schonung“ der Integration mit den Helfern von 1.x.
//   sh dev/wegwerf_ha.sh <Ordner> start mit-alt ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_winter_schonung_ha.mjs <Ordner>
// Prüft: Stufe aus tut nichts, Dialog „Winter-Schonung“ (Notstromreserve ist Pflicht, leer = die von Laden & Halten;
// tiefste Zelle leer = Kennzahl; Vorgaben, Einstellungen gespeichert), Probelauf „Nur beobachten“ (nur „würde“ an Ziel,
// „Halten bis“ und „Laden & Halten“, Merker still), ganzer Ablauf aktiv (lange tief → startet Laden & Halten; Laden & Halten
// aus → Ziel wieder wie vorher), Hinweise „Ziel bleibt erhöht“ und „läuft noch“ (handgeschriebene alte Automation). Zum
// Schluss derselbe Ablauf mit dem Blueprint von 1.x: gleiche Zwischenstände, gleiches Logbuch (Uhrzeiten ausgenommen).
// Die Winter-Schonung läuft nur im 5-Minuten-Takt: Die Zählung wird über den Merker vorgestellt („seit 7 Stunden tief“),
// jeder Schritt wartet auf den nächsten Takt. Laden & Halten selbst läuft hier nicht (Stufe aus); sein Ende spielt der
// Test von Hand. Dauert 30–40 Minuten.
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";

// Blueprints von 1.x aus einem festen Commit, nie aus dem Arbeitsbaum (dort arbeitet der Tab „Entwicklung“)
const BP_COMMIT = process.env.BP_COMMIT || "6215cf4"; // Paket 1.78.0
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
const zeitText = (ts) => vorlage(`{{ ${ts} | timestamp_custom('%d.%m. %H:%M') }}`);

// Bis kurz nach dem nächsten 5-Minuten-Takt (in der Zeit von HA). Liegt er näher als „luft“ Sekunden, der übernächste:
// Gespeichertes (Dialog, Helfer) soll sicher vorher gelten; „Laden & Halten aus“ zählt erst nach 30 s.
async function takt(luft = 20) {
  const t = await epoch();
  let ziel = Math.ceil((t + 1) / 300) * 300;
  if (ziel - t < luft) ziel += 300;
  await sleep((ziel - t + 12) * 1000);
}

const SOC = "sensor.nachbau_wr_ladestand", RES = "number.nachbau_wr_notstromreserve", ZMIN = "sensor.test_zelle_min";
const MODUS = "input_select.akku_modus", HALTEN = "input_boolean.akku_laden_halten", VORHER = "input_number.akku_halten_reserve_vorher";
const ZIEL = "input_number.akku_ziel_ladestand", BIS = "input_datetime.akku_halten_bis", KALIB = "input_boolean.akku_kalibrierhilfe_eingriff";
const STUFE = "input_select.akku_winter_schonung", MERKER = "input_text.akku_winter_schonung_merker", WERTE = "input_text.akku_winter_schonung_werte";
const SM = "select.nachbau_wr_speicher_steuermodus", NL = "number.nachbau_wr_netz_ladeleistung", NE = "number.nachbau_wr_netz_entladeleistung";

// ---- Vorbereitung: 1.x aus, Eintrag, Helfer wie in 1.x ----
for (const alt of await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_logger" })) {
  if (!alt.disabled_by) await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
}
const eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);
const diagAlle = async () => (await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${eintrag.entry_id}`)).json()).data;
const diag = async () => (await diagAlle()).winter;

const HELFER = [  // wie fronius-gen24/akku_steuerung_helfer.yaml von 1.x
  ["input_select", { name: "akku_modus", options: ["Automatik", "Laden aus Netz", "Entladen"] }],
  ["input_select", { name: "akku_winter_schonung", options: ["Aus", "Nur beobachten", "Aktiv"] }],
  ["input_text", { name: "akku_winter_schonung_merker", max: 120 }],
  ["input_text", { name: "akku_winter_schonung_werte", max: 120 }],
  ["input_number", { name: "akku_ziel_ladestand", min: 10, max: 100, step: 5, mode: "slider" }],
  ["input_number", { name: "akku_halten_reserve_vorher", min: 0, max: 100, step: 1, mode: "box" }],
  ["input_datetime", { name: "akku_halten_bis", has_date: true, has_time: true }],
  ["input_boolean", { name: "akku_laden_halten" }],
  ["input_boolean", { name: "akku_kalibrierhilfe_eingriff" }],
];
for (const [dom, cfg] of HELFER) {
  if (!(await zustand(`${dom}.${cfg.name}`))) await ha.callWS({ type: `${dom}/create`, ...cfg });
}
check("Helfer wie in 1.x da", (await bis(async () => (await zustand(STUFE)) && (await zustand(MERKER)) && (await zustand(WERTE))
  && (await zustand(ZIEL)) && (await zustand(BIS)) && (await zustand(VORHER)) && (await zustand(KALIB)), 10000)) !== null);
const sensor = (id, v, unit) => ha.fetchWithAuth(`/api/states/${id}`, { method: "POST", headers: { "Content-Type": "application/json" },
  body: J({ state: String(v), attributes: unit ? { unit_of_measurement: unit } : {} }) });
const zelle = (v) => sensor(ZMIN, v, "V");

async function optionen(schritt, eingabe) {
  let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: schritt });
  if (f.type !== "form") return f;
  return ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, eingabe);
}
const WR = { st_steuermodus: SM, st_netz_laden: NL, st_netz_entladen: NE, st_soc: SOC };
const steuerung = (stufe) => optionen("steuerung", { steuerung_stufe: stufe, steuerung_ziel: "mobile_app_testhandy", wechselrichter: WR, helfer: {},
  erweitert: { st_opt_auto: "auto", st_opt_laden: "charge_from_grid", st_opt_entladen: "discharge_to_grid", st_opt_sperren: "block_discharging" } });
const EIGEN = { ws_reserve: RES, ws_zelle_min: ZMIN };
const winter = (stufe, entitaeten = EIGEN, einstellungen = {}) =>
  optionen("winter", { winter_stufe: stufe, entitaeten, notstrom: {}, einstellungen });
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
const merker = async () => { const t = await wert(MERKER); try { return JSON.parse(t); } catch { return t; } };
const wsZeilen = (log) => log.filter((m) => /^(startet|beendet|setzt aus|würde (laden|aussetzen)|Achtung)/.test(m));
const ZEIT = /\d\d\.\d\d\. \d\d:\d\d/g;
const vorschlag = (schema, name) => { for (const x of schema || []) { if (x.name === name) return x.description?.suggested_value ?? x.default; const y = vorschlag(x.schema, name); if (y !== undefined) return y; } return undefined; };
const helferWerte = async () => ({ ziel: await wert(ZIEL), halten: await wert(HALTEN), bis: await wert(BIS), merker: await wert(MERKER) });

async function ruhe() {  // Helfer „Aus“, Merker leer, Ziel 80, keine Pause, Ladestand 4 %, tiefste Zelle 2,95 V
  await svc("input_select", "select_option", { entity_id: STUFE, option: "Aus" });
  await svc("input_text", "set_value", { entity_id: MERKER, value: "" });
  await svc("input_text", "set_value", { entity_id: WERTE, value: "" });
  await svc("input_boolean", "turn_off", { entity_id: HALTEN });
  await svc("input_number", "set_value", { entity_id: VORHER, value: 0 });
  await svc("input_number", "set_value", { entity_id: ZIEL, value: 80 });
  await svc("input_datetime", "set_datetime", { entity_id: BIS, timestamp: 1796000000 });
  await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
  await svc("input_boolean", "turn_off", { entity_id: KALIB });
  await nachbau({ fehler: false, weg: false, modus: "auto", soc: 4 });
  await svc("number", "set_value", { entity_id: RES, value: 5 });
  await zelle(2.95);
  await sleep(1500);
}
const lange_tief = async () => svc("input_text", "set_value", { entity_id: MERKER, value: J({ a: (await epoch()) - 7 * 3600 }) });

// sauber anfangen
for (const id of ["test_alte_winter", "test_hand_winter"]) await ha.fetchWithAuth(`/api/config/automation/config/${id}`, { method: "DELETE" });
check("Akku-Steuerung von 2.0 (aus, nur Ladestand)", (await steuerung("aus")).type === "create_entry");
check("Dialog: Winter-Schonung aus (Anfang)", (await winter("aus", {})).type === "create_entry");
await ruhe();

// ---- 1) Stufe „aus“: nichts läuft (geprüft nach dem Takt, unten nach den Dialogen) ----
let d = await diag();
check("Stufe aus: Winter-Schonung läuft nicht", d && d.laeuft === false && d.stufe === "aus", J(d));
const t1 = await haJetzt();
await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
await lange_tief();
const merker1 = await wert(MERKER);

// ---- 2) Dialog „Winter-Schonung“ (bleibt aus) ----
let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
check("Menü hat „Winter-Schonung“", (f.menu_options || []).includes("winter"), J(f.menu_options));
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "winter" });
check("Dialog zeigt sich (alte: –), Notstromreserve ohne Vorschlag, tiefste Zelle = Kennzahl, Ladestand aus der Steuerung", f.type === "form"
  && f.description_placeholders?.alte_ws === "–" && !vorschlag(f.data_schema, "ws_reserve")
  && vorschlag(f.data_schema, "ws_zelle_min") === "sensor.akku_tiefste_zellspannung" && vorschlag(f.data_schema, "ws_soc") === SOC,
  J({ p: f.description_placeholders, r: vorschlag(f.data_schema, "ws_reserve"), z: vorschlag(f.data_schema, "ws_zelle_min"), s: vorschlag(f.data_schema, "ws_soc") }));
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { winter_stufe: "aktiv", entitaeten: {}, notstrom: {}, einstellungen: {} });
check("Dialog: aktiv ohne Notstromreserve → Fehler „unvollständig“", f.type === "form" && f.errors?.base === "winter_unvollstaendig", J(f.errors));
check("Dialog: Stufe aus mit Reserve, Zelle und Einstellungen 3,1 / 8 / 12 / 20 / 48",
  (await winter("aus", EIGEN, { ws_spannung: 3.1, ws_max_soc: 8, ws_stunden: 12, ws_ziel: 20, ws_halten: 48 })).type === "create_entry");
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "winter" });
const vs = Object.fromEntries(["ws_zelle_min", "ws_soc", "ws_reserve", "ws_stufe", "ws_merker", "ws_werte", "ws_spannung", "ws_max_soc",
  "ws_stunden", "ws_ziel", "ws_halten"].map((k) => [k, vorschlag(f.data_schema, k)]));
check("Dialog: gespeichert, Helfer mit Vorgabe", J(vs) === J({ ws_zelle_min: ZMIN, ws_soc: SOC, ws_reserve: RES, ws_stufe: STUFE,
  ws_merker: MERKER, ws_werte: WERTE, ws_spannung: 3.1, ws_max_soc: 8, ws_stunden: 12, ws_ziel: 20, ws_halten: 48 }), J(vs));
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { winter_stufe: "aus", entitaeten: EIGEN, notstrom: {},
  einstellungen: { ws_spannung: 3, ws_max_soc: 5, ws_stunden: 6, ws_ziel: 10, ws_halten: 24 } });
check("Dialog: Einstellungen zurück auf 3 / 5 / 6 / 10 / 24", f.type === "create_entry", J(f.errors));

await takt();
check("Stufe aus: nach dem Takt nichts (Merker gleich, Ziel 80, Laden & Halten aus, kein Logbuch)", (await wert(MERKER)) === merker1
  && (await wert(ZIEL)) === "80.0" && (await wert(HALTEN)) === "off" && wsZeilen(await logbuch(t1)).length === 0,
  J({ ...(await helferWerte()), log: wsZeilen(await logbuch(t1)) }));
await ruhe();

// ---- 3) Probelauf „Nur beobachten“: nur „würde“ an Ziel, „Halten bis“, „Laden & Halten“; Merker still ----
check("Dialog: Winter-Schonung beobachten", (await winter("beobachten")).type === "create_entry");
await sleep(1500);
d = await diag();
check("Beobachten: läuft, wirksam beobachten", d.laeuft && d.wirksam === "beobachten", J(d));
const t3 = await haJetzt();
const nZIEL = (await zustand(ZIEL)).attributes.friendly_name, nHALTEN = (await zustand(HALTEN)).attributes.friendly_name;
const nMERKER = (await zustand(MERKER)).attributes.friendly_name || MERKER, nBIS = (await zustand(BIS)).attributes.friendly_name;
const wuerde = (log) => log.filter((m) => m.startsWith("Nur beobachten – würde"));
await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
await lange_tief();
const merker3 = await wert(MERKER);
await takt();
const log3 = await logbuch(t3);
check("Probelauf: „startet: lädt bis 10 % und hält bis …“ im Logbuch", wsZeilen(log3).length === 1
  && /^startet: lädt bis 10 % und hält bis \d\d\.\d\d\. \d\d:\d\d · tiefste Zelle seit \d\d\.\d\d\. \d\d:\d\d unter 3\.00 V \(jetzt 2\.950 V\) · Ladestand 4 % \(nur beobachtet\)$/.test(wsZeilen(log3)[0]),
  J(wsZeilen(log3)));
check("Probelauf: „würde“ für Ziel (10), „Halten bis“ und „Laden & Halten“ (an)", wuerde(log3).includes(`Nur beobachten – würde ${nZIEL} auf „10“ stellen`)
  && wuerde(log3).some((m) => m.startsWith(`Nur beobachten – würde ${nBIS} auf „`)) && wuerde(log3).includes(`Nur beobachten – würde ${nHALTEN} auf „an“ stellen`),
  J(wuerde(log3)));
check("Probelauf: kein „würde“ für den Merker", !wuerde(log3).some((m) => m.includes(nMERKER)), J(wuerde(log3)));
check("Probelauf: Ziel, Laden & Halten und Merker unberührt", (await wert(ZIEL)) === "80.0" && (await wert(HALTEN)) === "off"
  && (await wert(MERKER)) === merker3, J(await helferWerte()));
check("Dialog: Winter-Schonung aus", (await winter("aus")).type === "create_entry");
await ruhe();

// ---- 4) Aktiv: ganzer Ablauf ----
check("Dialog: Winter-Schonung aktiv", (await winter("aktiv")).type === "create_entry");
await sleep(1500);
d = await diag();
check("Aktiv: wirksam aktiv", d.wirksam === "aktiv", J(d));
async function ablauf() {  // derselbe Ablauf für 2.0 und 1.x; gibt die Zwischenstände zurück (Uhrzeiten nur geprüft)
  const s = {};
  const t0 = await haJetzt();
  await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
  await lange_tief();
  const seit = (await merker()).a;
  await takt();
  const m1 = await merker();
  s.merker1 = { s: m1?.s, z: m1?.z, g: m1?.g, dauer: m1?.e - m1?.t };
  s.nach_start = { ziel: await wert(ZIEL), halten: await wert(HALTEN) };
  s.bis_passt = Number((await zustand(BIS)).attributes.timestamp) === m1?.e;
  await svc("input_boolean", "turn_off", { entity_id: HALTEN });  // Laden & Halten ist vorbei (spielt hier der Test)
  await takt(45);
  const m2 = await merker();
  s.merker2 = { s: m2?.s, t_gleich: m2?.t === m1?.t, schluessel: Object.keys(m2 || {}).sort() };
  s.nach_ende = { ziel: await wert(ZIEL), halten: await wert(HALTEN) };
  const log = wsZeilen(await logbuch(t0));
  s.zeiten = log.length > 0 && log[0].includes(`hält bis ${await zeitText(m1?.e)} · tiefste Zelle seit ${await zeitText(seit)} unter`);
  s.log = log.map((m) => m.replace(ZEIT, "<Zeit>"));
  return s;
}
const s4 = await ablauf();
check("startet: Merker an, Ziel von vorher 80, neues Ziel 10, 24 h", J(s4.merker1) === J({ s: "an", z: 80, g: 10, dauer: 86400 }), J(s4.merker1));
check("startet: Ziel 10, Laden & Halten an, „Halten bis“ wie im Merker", s4.nach_start.ziel === "10.0" && s4.nach_start.halten === "on" && s4.bis_passt,
  J({ ...s4.nach_start, bis: s4.bis_passt }));
check("Laden & Halten aus: Ziel wieder 80, Merker „fertig“", s4.nach_ende.ziel === "80.0" && s4.merker2.s === "fertig" && s4.merker2.t_gleich
  && J(s4.merker2.schluessel) === J(["s", "t"]), J({ ...s4.nach_ende, m: s4.merker2 }));
check("Logbuch: Uhrzeiten aus Merker und „Halten bis“", s4.zeiten, J(s4.log));
check("Logbuch: genau diese Zeilen", J(s4.log) === J([
  "startet: lädt bis 10 % und hält bis <Zeit> · tiefste Zelle seit <Zeit> unter 3.00 V (jetzt 2.950 V) · Ladestand 4 %",
  "beendet · Ziel wieder 80 %"]), J(s4.log));
await ruhe();

// ---- 5) Hinweis „Ziel bleibt erhöht“: Merker „an“, Laden & Halten aus, Ziel auf dem Winter-Wert, niemand stellt zurück ----
check("Dialog: Winter-Schonung aus", (await winter("aus")).type === "create_entry");
const j5 = await epoch();
await svc("input_number", "set_value", { entity_id: ZIEL, value: 10 });
await svc("input_text", "set_value", { entity_id: MERKER, value: J({ s: "an", t: j5 - 3600, e: j5 + 3600, z: 80, g: 10 }) });
// gespeicherte Einstellungen stoßen die Prüfung an (sonst erst im 15-Minuten-Takt); „beobachten“ zählt wie „aus“ als niemand
check("Dialog: Winter-Schonung beobachten (niemand stellt zurück)", (await winter("beobachten")).type === "create_entry");
check("Hinweis „Ziel bleibt erhöht“", (await bis(async () => issue("winter_haengt"), 200000)) !== null, J((await diagAlle()).hinweise));
check("Dialog: Winter-Schonung aktiv", (await winter("aktiv")).type === "create_entry");
check("aktiv: Hinweis weg", (await bis(async () => !(await issue("winter_haengt")), 200000)) !== null, J((await diagAlle()).hinweise));
await ruhe();

// ---- 6) Handgeschriebene alte Automation an: 2.0 beobachtet, Hinweis unter „Reparaturen“ ----
check("handgeschriebene angelegt", (await automation("test_hand_winter", { alias: "Test Hand Winter",
  triggers: [{ trigger: "state", entity_id: SOC }], conditions: [{ condition: "template", value_template: "{{ false }}" }],
  actions: [{ action: "input_text.set_value", target: { entity_id: MERKER }, data: { value: "" } }] })) === 200);
const HAND = "automation.test_hand_winter";
check("handgeschriebene an", (await automationAn(HAND, "test_hand_winter")) !== null, J(await zustand(HAND)));
check("handgeschriebene an: 2.0 wirksam beobachten", (await bis(async () => { const x = await diag(); return x.wirksam === "beobachten" && x.alte_an === 1; }, 10000)) !== null,
  J(await diag()));
check("Hinweis „Winter-Schonung läuft noch“", (await bis(async () => issue("winter_doppelt"), 200000)) !== null, J((await diagAlle()).hinweise));
check("Hinweis nennt die handgeschriebene", ((await issue("winter_doppelt"))?.translation_placeholders?.winter_links || "").includes(HAND));
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "winter" });
check("Dialog nennt sie („Gerade an“)", (f.description_placeholders?.alte_ws || "").includes(HAND), J(f.description_placeholders));
await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { winter_stufe: "aktiv", entitaeten: EIGEN, notstrom: {}, einstellungen: {} });
await svc("automation", "turn_off", { entity_id: HAND });
check("handgeschriebene aus: Hinweis weg", (await bis(async () => !(await issue("winter_doppelt")), 30000)) !== null);
check("handgeschriebene aus: wirksam aktiv", (await diag()).wirksam === "aktiv", J(await diag()));
await ha.fetchWithAuth("/api/config/automation/config/test_hand_winter", { method: "DELETE" });

// ---- 7) Derselbe Ablauf wie 4) mit dem Blueprint von 1.x: gleiche Zwischenstände, gleiches Logbuch ----
check("Dialog: Winter-Schonung aus", (await winter("aus")).type === "create_entry");
await ruhe();
fs.mkdirSync(BP, { recursive: true });
fs.writeFileSync(path.join(BP, "fronius_akku_winter_schonung.yaml"), bp1x("fronius_akku_winter_schonung.yaml"));
await svc("automation", "reload");
const EIN = { cell_min_entity: ZMIN, soc_entity: SOC, backup_entities: [], grid_status_entities: [], stage_entity: STUFE, memo_entity: MERKER,
  values_entity: WERTE, hold_entity: HALTEN, until_entity: BIS, before_entity: VORHER, target_entity: ZIEL, mode_entity: MODUS,
  cal_active_entity: KALIB, reserve_entity: RES, full_check_time: "01:00:00", cell_voltage: 3.0, max_soc: 5, low_hours: 6, target: 10,
  hold_hours: 24 };
check("alte Automation angelegt", (await automation("test_alte_winter", { alias: "Test alte Winter",
  use_blueprint: { path: "test/fronius_akku_winter_schonung.yaml", input: EIN } })) === 200);
const ALT = "automation.test_alte_winter";
check("alte Automation an", (await automationAn(ALT, "test_alte_winter")) !== null, J(await zustand(ALT)));
check("Dialog: aus ohne eigene Entitäten", (await winter("aus", {})).type === "create_entry");
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "winter" });
check("Dialog: Vorgaben aus der alten Automation (Reserve, Zelle, Ladestand), nennt sie", vorschlag(f.data_schema, "ws_reserve") === RES
  && vorschlag(f.data_schema, "ws_zelle_min") === ZMIN && vorschlag(f.data_schema, "ws_soc") === SOC
  && (f.description_placeholders?.alte_ws || "").includes(ALT),
  J({ r: vorschlag(f.data_schema, "ws_reserve"), z: vorschlag(f.data_schema, "ws_zelle_min"), alte: f.description_placeholders }));
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { winter_stufe: "aus", entitaeten: EIGEN, notstrom: {}, einstellungen: {} });
check("Dialog: aus gespeichert", f.type === "create_entry", J(f.errors));
const s7 = await ablauf();
check("1.x: gleiche Zwischenstände und Logbuch wie 2.0", J(s7) === J(s4), J({ bp: s7, neu: s4 }));
await svc("automation", "turn_off", { entity_id: ALT });
await ruhe();

// ---- aufräumen ----
await ha.fetchWithAuth("/api/config/automation/config/test_alte_winter", { method: "DELETE" });
fs.rmSync(path.join(BP, "fronius_akku_winter_schonung.yaml"), { force: true });
await svc("automation", "reload");
await winter("aus", {});
ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
