// Baustein 5 im Wegwerf-HA (Z-036): „Ausgleichs-Halten“ der Integration mit den Helfern von 1.x.
//   sh dev/wegwerf_ha.sh <Ordner> start mit-alt ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_ausgleich_ha.mjs <Ordner>
// Prüft: Stufe aus tut nichts, Dialog „Ausgleichs-Halten“ (Notstromreserve ist Pflicht, leer = die von Laden & Halten;
// Zellen leer = Kennzahlen; Einstellungen gespeichert), Probelauf „Nur beobachten“ (nur „würde“ an Ziel, „Halten bis“ und
// „Laden & Halten“, Merker still), ganzer Ablauf aktiv (Startzeit → laden; oben → Ziel aufs Fenster; im Fenster; Zelle zu
// hoch → bricht ab; Laden & Halten aus → Ziel wie vorher, Stufe der Karte „Nur beobachten“), Hinweise „Ziel bleibt
// verstellt“, „zwei verschiedene Ladestand-Sensoren“ (Z-173) und „läuft noch“ (handgeschriebene alte Automation). Zum Schluss derselbe Ablauf mit dem Blueprint von 1.x:
// gleiche Zwischenstände, gleiches Logbuch (Uhrzeiten ausgenommen). Laden & Halten selbst läuft hier nicht (Stufe aus);
// Ladestand und Notstromreserve stellt der Test von Hand. Die Startzeit liegt jeweils gut eine Minute voraus. Dauert
// etwa 20 Minuten.
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";

// Blueprints von 1.x aus einem festen Commit, nie aus dem Arbeitsbaum (dort arbeitet der Tab „Entwicklung“)
const BP_COMMIT = process.env.BP_COMMIT || "a4e868f"; // Paket 1.78.0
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

// Bis kurz nach dem nächsten Minuten-Takt (in der Zeit von HA). Liegt er näher als „luft“ Sekunden, der übernächste.
async function takt(luft = 15) {
  const t = await epoch();
  let ziel = Math.ceil((t + 1) / 60) * 60;
  if (ziel - t < luft) ziel += 60;
  await sleep((ziel - t + 8) * 1000);
}
// Startzeit „HH:MM:30“ 70 bis 130 Sekunden voraus (Ortszeit von HA) – nicht auf dem Minuten-Takt
const startZeit = () => vorlage("{{ (now() + timedelta(seconds=100)).strftime('%H:%M') }}:30");
async function bisStart(zeit) {
  const s = Number(await vorlage(`{{ (today_at('${zeit}') - now()).total_seconds() }}`));
  await sleep((Math.max(s, 0) + 6) * 1000);
}

const SOC = "sensor.nachbau_wr_ladestand", RES = "number.nachbau_wr_notstromreserve";
const SM = "select.nachbau_wr_speicher_steuermodus", NL = "number.nachbau_wr_netz_ladeleistung", NE = "number.nachbau_wr_netz_entladeleistung";
const ZMIN = "sensor.test_zelle_min", ZMAX = "sensor.test_zelle_max", SPREAD = "sensor.test_spreizung";
const MODUS = "input_select.akku_modus", HALTEN = "input_boolean.akku_laden_halten", SPERRE = "input_boolean.akku_halten_sperre_eingriff";
const ZIEL = "input_number.akku_ziel_ladestand", BIS = "input_datetime.akku_halten_bis", KALIB = "input_boolean.akku_kalibrierhilfe_eingriff";
const STUFE = "input_select.akku_ausgleich", MERKER = "input_text.akku_ausgleich_merker", WERTE = "input_text.akku_ausgleich_werte";

// ---- Vorbereitung: 1.x aus, Eintrag, Helfer wie in 1.x ----
for (const alt of await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_logger" })) {
  if (!alt.disabled_by) await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
}
const eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);
const diagAlle = async () => (await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${eintrag.entry_id}`)).json()).data;
const diag = async () => (await diagAlle()).ausgleich;

const HELFER = [  // wie fronius-gen24/akku_steuerung_helfer.yaml von 1.x
  ["input_select", { name: "akku_modus", options: ["Automatik", "Laden aus Netz", "Entladen"] }],
  ["input_select", { name: "akku_ausgleich", options: ["Aus", "Nur beobachten", "Aktiv"] }],
  ["input_text", { name: "akku_ausgleich_merker", max: 255 }],
  ["input_text", { name: "akku_ausgleich_werte", max: 255 }],
  ["input_number", { name: "akku_ziel_ladestand", min: 10, max: 100, step: 5, mode: "slider" }],  // Schritt 5 wie bei allen, die ihn vor 1.76.0 angelegt haben
  ["input_datetime", { name: "akku_halten_bis", has_date: true, has_time: true }],
  ["input_boolean", { name: "akku_laden_halten" }],
  ["input_boolean", { name: "akku_halten_sperre_eingriff" }],
  ["input_boolean", { name: "akku_kalibrierhilfe_eingriff" }],
];
for (const [dom, cfg] of HELFER) {
  if (!(await zustand(`${dom}.${cfg.name}`))) await ha.callWS({ type: `${dom}/create`, ...cfg });
}
check("Helfer wie in 1.x da", (await bis(async () => (await zustand(STUFE)) && (await zustand(MERKER)) && (await zustand(ZIEL))
  && (await zustand(BIS)) && (await zustand(HALTEN)) && (await zustand(SPERRE)) && (await zustand(KALIB)), 10000)) !== null);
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
const EIGEN = { ag_reserve: RES, ag_zelle_min: ZMIN, ag_zelle_max: ZMAX, ag_spreizung: SPREAD };
const ausgleich = (stufe, entitaeten = EIGEN, einstellungen = {}) =>
  optionen("ausgleich", { ausgleich_stufe: stufe, entitaeten, notstrom: {}, einstellungen, suche: {} });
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
const agZeilen = (log) => log.filter((m) => /^(startet|würde (starten|aussetzen)|setzt heute aus|hält oben|im Fenster|Fenster passt|Spreizung unter|bricht ab|endet|beendet|hält sich heraus|Laden & Halten hat)/.test(m));
const ZEIT = /\d\d\.\d\d\. \d\d:\d\d/g;
const vorschlag = (schema, name) => { for (const x of schema || []) { if (x.name === name) return x.description?.suggested_value ?? x.default; const y = vorschlag(x.schema, name); if (y !== undefined) return y; } return undefined; };
const helferWerte = async () => ({ ziel: await wert(ZIEL), halten: await wert(HALTEN), bis: await wert(BIS), merker: await wert(MERKER), stufe: await wert(STUFE) });
const lage = async (soc, res) => { await nachbau({ soc }); if ((await wert(RES)) !== `${res}.0`) await svc("number", "set_value", { entity_id: RES, value: res }); };

async function ruhe() {  // Helfer „Aus“, Merker leer, Ziel 50, Ladestand und Reserve 30, Zellen 3,25 / 3,40 V, Spreizung 30 mV
  await svc("input_select", "select_option", { entity_id: STUFE, option: "Aus" });
  await sleep(1000);
  await svc("input_text", "set_value", { entity_id: MERKER, value: "" });
  await svc("input_text", "set_value", { entity_id: WERTE, value: "" });
  await svc("input_boolean", "turn_off", { entity_id: HALTEN });
  await svc("input_boolean", "turn_off", { entity_id: SPERRE });
  await svc("input_boolean", "turn_off", { entity_id: KALIB });
  await svc("input_number", "set_value", { entity_id: ZIEL, value: 50 });
  await svc("input_datetime", "set_datetime", { entity_id: BIS, timestamp: 1796000000 });
  await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
  await nachbau({ fehler: false, weg: false, modus: "auto" });
  await lage(30, 30);
  await sensor(ZMIN, 3.25, "V");
  await sensor(ZMAX, 3.40, "V");
  await sensor(SPREAD, 30, "mV");
  await sleep(1500);
}

// sauber anfangen
for (const id of ["test_alte_ausgleich", "test_hand_ausgleich"]) await ha.fetchWithAuth(`/api/config/automation/config/${id}`, { method: "DELETE" });
check("Akku-Steuerung von 2.0 (aus, nur Ladestand)", (await steuerung("aus")).type === "create_entry");
check("Dialog: Ausgleichs-Halten aus (Anfang)", (await ausgleich("aus", {})).type === "create_entry");
await ruhe();

// ---- 1) Stufe „aus“: nichts läuft ----
let d = await diag();
check("Stufe aus: Ausgleichs-Halten läuft nicht", d && d.laeuft === false && d.stufe === "aus", J(d));
const t1 = await haJetzt();
await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
const start1 = await startZeit();

// ---- 2) Dialog „Ausgleichs-Halten“ (bleibt aus) ----
let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
check("Menü hat „Ausgleichs-Halten“", (f.menu_options || []).includes("ausgleich"), J(f.menu_options));
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "ausgleich" });
check("Dialog zeigt sich (alte: –), Notstromreserve ohne Vorschlag, Zellen = Kennzahlen, Ladestand aus der Steuerung", f.type === "form"
  && f.description_placeholders?.alte_ag === "–" && !vorschlag(f.data_schema, "ag_reserve")
  && vorschlag(f.data_schema, "ag_zelle_min") === "sensor.akku_tiefste_zellspannung" && vorschlag(f.data_schema, "ag_zelle_max") === "sensor.akku_hochste_zellspannung"
  && vorschlag(f.data_schema, "ag_spreizung") === "sensor.akku_zellen_spreizung" && vorschlag(f.data_schema, "ag_soc") === SOC,
  J({ p: f.description_placeholders, r: vorschlag(f.data_schema, "ag_reserve"), z: vorschlag(f.data_schema, "ag_zelle_max"), s: vorschlag(f.data_schema, "ag_soc") }));
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { ausgleich_stufe: "aktiv", entitaeten: {}, notstrom: {}, einstellungen: {}, suche: {} });
check("Dialog: aktiv ohne Notstromreserve → Fehler „unvollständig“", f.type === "form" && f.errors?.base === "ausgleich_unvollstaendig", J(f.errors));
const EINST = { ag_start: "18:30:00", ag_ende: "11:00:00", ag_start_soc_max: 40, ag_oben: 77, ag_fenster: 68, ag_fenster_zelle: 3.22,
  ag_fenster_spreizung: 30, ag_ende_spreizung: 15, ag_ende_minuten: 60, ag_pruef_minuten: 25, ag_halte_zelle: 3.19, ag_zelle_abbruch: 3.6,
  ag_soc_abbruch: 90, ag_oben_stunden: 5 };
check("Dialog: Stufe aus mit Entitäten und eigenen Einstellungen", (await ausgleich("aus", EIGEN, EINST)).type === "create_entry");
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "ausgleich" });
const vs = Object.fromEntries(["ag_zelle_min", "ag_zelle_max", "ag_spreizung", "ag_soc", "ag_reserve", "ag_stufe", "ag_merker", "ag_werte", ...Object.keys(EINST)]
  .map((k) => [k, vorschlag(f.data_schema, k)]));
check("Dialog: gespeichert, Helfer mit Vorgabe", J(vs) === J({ ag_zelle_min: ZMIN, ag_zelle_max: ZMAX, ag_spreizung: SPREAD, ag_soc: SOC, ag_reserve: RES,
  ag_stufe: STUFE, ag_merker: MERKER, ag_werte: WERTE, ...EINST }), J(vs));
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { ausgleich_stufe: "aus", entitaeten: EIGEN, notstrom: {},
  einstellungen: { ag_start: start1, ag_ende: "12:00:00", ag_start_soc_max: 45, ag_oben: 80, ag_fenster: 70, ag_fenster_zelle: 3.21,
    ag_fenster_spreizung: 25, ag_ende_spreizung: 20, ag_ende_minuten: 45, ag_pruef_minuten: 20, ag_halte_zelle: 3.2, ag_zelle_abbruch: 3.65,
    ag_soc_abbruch: 85, ag_oben_stunden: 6 }, suche: {} });
check(`Dialog: Einstellungen zurück auf die Vorgaben, Startzeit ${start1}`, f.type === "create_entry", J(f.errors));

await bisStart(start1);
await takt();
check("Stufe aus: zur Startzeit nichts (Merker leer, Ziel 50, Laden & Halten aus, kein Logbuch)", (await wert(MERKER)) === ""
  && (await wert(ZIEL)) === "50.0" && (await wert(HALTEN)) === "off" && agZeilen(await logbuch(t1)).length === 0,
  J({ ...(await helferWerte()), log: agZeilen(await logbuch(t1)) }));
await ruhe();

// ---- 3) Probelauf „Nur beobachten“: nur „würde“ an Ziel, „Halten bis“, „Laden & Halten“; Merker still ----
const start3 = await startZeit();
check("Dialog: Ausgleichs-Halten beobachten", (await ausgleich("beobachten", EIGEN, { ag_start: start3 })).type === "create_entry");
await sleep(1500);
d = await diag();
check("Beobachten: läuft, wirksam beobachten", d.laeuft && d.wirksam === "beobachten", J(d));
const t3 = await haJetzt();
const nZIEL = (await zustand(ZIEL)).attributes.friendly_name, nHALTEN = (await zustand(HALTEN)).attributes.friendly_name;
const nMERKER = (await zustand(MERKER)).attributes.friendly_name || MERKER, nBIS = (await zustand(BIS)).attributes.friendly_name;
const wuerde = (log) => log.filter((m) => m.startsWith("Nur beobachten – würde"));
await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
await bisStart(start3);
const log3 = await logbuch(t3);
check("Probelauf: „startet: lädt bis 80 %, senkt dann auf 70 % …“ im Logbuch", agZeilen(log3).length === 1
  && /^startet: lädt bis 80 %, senkt dann auf 70 % und hält bis \d\d\.\d\d\. \d\d:\d\d · Ladestand 30(\.0)? % · tiefste Zelle 3\.250 V · höchste 3\.400 V · Spreizung 30 mV \(nur beobachtet\)$/.test(agZeilen(log3)[0]),
  J(agZeilen(log3)));
check("Probelauf: „würde“ für Ziel (80), „Halten bis“ und „Laden & Halten“ (an)", wuerde(log3).includes(`Nur beobachten – würde ${nZIEL} auf „80“ stellen`)
  && wuerde(log3).some((m) => m.startsWith(`Nur beobachten – würde ${nBIS} auf „`)) && wuerde(log3).includes(`Nur beobachten – würde ${nHALTEN} auf „an“ stellen`),
  J(wuerde(log3)));
check("Probelauf: kein „würde“ für den Merker", !wuerde(log3).some((m) => m.includes(nMERKER)), J(wuerde(log3)));
check("Probelauf: Ziel, Laden & Halten und Merker unberührt", (await wert(ZIEL)) === "50.0" && (await wert(HALTEN)) === "off"
  && (await wert(MERKER)) === "", J(await helferWerte()));
check("Dialog: Ausgleichs-Halten aus", (await ausgleich("aus")).type === "create_entry");
await ruhe();

// ---- 4) Aktiv: ganzer Ablauf ----
async function ablauf(vorbereiten) {  // derselbe Ablauf für 2.0 und 1.x; gibt die Zwischenstände zurück (Uhrzeiten nur geprüft)
  const s = {};
  const t0 = await haJetzt();
  const start = await startZeit();
  await vorbereiten(start);
  await svc("input_text", "set_value", { entity_id: WERTE, value: J({ f: 72 }) });  // in der Karte: Fenster 72 % (der Helfer „Ziel“ hat Schritt 5)
  await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
  await bisStart(start);
  const m1 = await merker();
  s.merker1 = { s: m1?.s, z: m1?.z, g: m1?.g, schluessel: Object.keys(m1 || {}).sort(), sechs_h: m1?.e - m1?.t >= 21600 };
  s.nach_start = { ziel: await wert(ZIEL), halten: await wert(HALTEN) };
  s.bis_passt = Number((await zustand(BIS)).attributes.timestamp) === m1?.e;
  await lage(80, 80);  // Laden & Halten hat oben erreicht (spielt hier der Test)
  await takt();
  const m2 = await merker();
  s.nach_oben = { ziel: await wert(ZIEL), s: m2?.s, g: m2?.g };
  await lage(72, 72);  // das Haus hat ins Fenster entladen
  await takt();
  const m3 = await merker();
  s.nach_fenster = { s: m3?.s, f: typeof m3?.f, ziel: await wert(ZIEL) };
  await sensor(ZMAX, 3.70, "V");  // eine Zelle zu hoch
  await takt();
  const m4 = await merker();
  s.nach_abbruch = { s: m4?.s, w: m4?.w, bis_jetzt: Math.abs(Number((await zustand(BIS)).attributes.timestamp) - (await epoch())) < 120 };
  await svc("input_boolean", "turn_off", { entity_id: HALTEN });  // Laden & Halten ist vorbei (spielt hier der Test)
  await takt(45);
  const m5 = await merker();
  s.nach_ende = { ziel: await wert(ZIEL), halten: await wert(HALTEN), stufe: await wert(STUFE), s: m5?.s, w: m5?.w, t_gleich: m5?.t === m1?.t };
  s.log = agZeilen(await logbuch(t0)).map((m) => m.replace(ZEIT, "<Zeit>"));
  return s;
}
check("Dialog: Ausgleichs-Halten aktiv", (await ausgleich("aktiv")).type === "create_entry");
await sleep(1500);
d = await diag();
check("Aktiv: wirksam aktiv", d.wirksam === "aktiv", J(d));
const s4 = await ablauf(async (start) => check(`Dialog: aktiv, Startzeit ${start}`, (await ausgleich("aktiv", EIGEN, { ag_start: start })).type === "create_entry"));
check("startet: Merker laden, Ziel von vorher 50, oben 80, mindestens 6 h", J(s4.merker1) === J({ s: "laden", z: 50, g: 80, schluessel: ["e", "g", "s", "t", "z"], sechs_h: true }),
  J(s4.merker1));
check("startet: Ziel 80, Laden & Halten an, „Halten bis“ wie im Merker", s4.nach_start.ziel === "80.0" && s4.nach_start.halten === "on" && s4.bis_passt,
  J({ ...s4.nach_start, bis: s4.bis_passt }));
check("oben: Ziel 72 (Fenster aus der Karte), Merker senken", J(s4.nach_oben) === J({ ziel: "72.0", s: "senken", g: 72 }), J(s4.nach_oben));
check("im Fenster: Merker fenster mit Zeit", J(s4.nach_fenster) === J({ s: "fenster", f: "number", ziel: "72.0" }), J(s4.nach_fenster));
check("Zelle zu hoch: Merker ende (zelle_hoch), „Halten bis“ jetzt", J(s4.nach_abbruch) === J({ s: "ende", w: "zelle_hoch", bis_jetzt: true }), J(s4.nach_abbruch));
check("Laden & Halten aus: Ziel wieder 50, Merker fertig, Stufe „Nur beobachten“", J(s4.nach_ende) === J({ ziel: "50.0", halten: "off",
  stufe: "Nur beobachten", s: "fertig", w: "zelle_hoch", t_gleich: true }), J(s4.nach_ende));
check("Logbuch: fünf Zeilen in dieser Reihenfolge", s4.log.length === 5 && s4.log[0].startsWith("startet: lädt bis 80 %, senkt dann auf 72 % und hält bis <Zeit> · ")
  && s4.log[1].startsWith("hält oben (80 %): Ziel 72 % – das Haus entlädt den Akku ins Fenster · ")
  && s4.log[2].startsWith("im Fenster (72 %), hält bis <Zeit> · ") && s4.log[3].startsWith("bricht ab: eine Zelle über 3.65 V · ")
  && s4.log[4].startsWith("beendet · Ziel wieder 50 % · Stufe zurück auf „Nur beobachten“"), J(s4.log));
await ruhe();

// ---- 5) Hinweis „Ziel bleibt verstellt“: Merker laden, Ziel auf seinem Wert, niemand führt weiter ----
check("Dialog: Ausgleichs-Halten aus", (await ausgleich("aus")).type === "create_entry");
const j5 = await epoch();
await svc("input_number", "set_value", { entity_id: ZIEL, value: 80 });
await svc("input_text", "set_value", { entity_id: MERKER, value: J({ s: "laden", t: j5 - 600, e: j5 + 3600, z: 50, g: 80 }) });
// gespeicherte Einstellungen stoßen die Prüfung an (sonst erst im 15-Minuten-Takt); „beobachten“ zählt wie „aus“ als niemand
check("Dialog: Ausgleichs-Halten beobachten (niemand führt weiter)", (await ausgleich("beobachten")).type === "create_entry");
check("Hinweis „Ziel bleibt verstellt“", (await bis(async () => issue("ausgleich_haengt"), 200000)) !== null, J((await diagAlle()).hinweise));
check("Dialog: Ausgleichs-Halten aktiv", (await ausgleich("aktiv")).type === "create_entry");
check("aktiv: Hinweis weg", (await bis(async () => !(await issue("ausgleich_haengt")), 200000)) !== null, J((await diagAlle()).hinweise));
check("aktiv: beendet (Laden & Halten aus) – Ziel wieder 50, Merker fertig", (await bis(async () => (await wert(ZIEL)) === "50.0" && (await merker())?.s === "fertig", 90000)) !== null,
  J(await helferWerte()));
await ruhe();

// ---- 5b) Hinweis „zwei verschiedene Ladestand-Sensoren“ (Z-173): je ein Text mit und ohne „Ziel selbst suchen“, geht mit dem gleichen Sensor weg ----
const ANDERER = "sensor.test_anderer_ladestand";
await ha.fetchWithAuth(`/api/states/${ANDERER}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ state: "31", attributes: { unit_of_measurement: "%" } }) });
const mitSuche = (soc) => optionen("ausgleich", { ausgleich_stufe: "beobachten", entitaeten: { ...EIGEN, ag_soc: soc }, notstrom: {}, einstellungen: {}, suche: { ag_suche: true } });
check("Dialog: Laden & Halten beobachten", (await optionen("laden_halten", { halten_stufe: "beobachten", entitaeten: { lh_reserve: RES }, notstrom: {},
  erweitert: {}, ladesperre: { ladesperre_stufe: "aus" } })).type === "create_entry");
check("Dialog: „Ziel selbst suchen“ mit anderem Ladestand", (await mitSuche(ANDERER)).type === "create_entry");
{ // Steht die Stufe in der Karte auf „Aus“, beginnt kein Durchgang: kein Hinweis (wie die Karte von 1.x)
  await sleep(3000); const a = (await wert(STUFE)), p = (await diagAlle()).pruefung;
  check("Stufe in der Karte „Aus“: kein Hinweis", a === "Aus" && p.ausgleich_sensor === false && p.ausgleich_sensor_fest === false && !(await issue("ausgleich_sensor")), J([a, p.ausgleich_sensor]));
  await svc("input_select", "select_option", { entity_id: STUFE, option: "Nur beobachten" });
  check("Dialog: noch einmal gespeichert (stößt die Prüfung an)", (await mitSuche(ANDERER)).type === "create_entry");
}
const i5 = await bis(async () => issue("ausgleich_sensor"), 200000);
check("Hinweis „zwei verschiedene Ladestand-Sensoren“ nennt beide", !!i5 && (i5.translation_placeholders?.ausgleich_soc || "").includes(`[${ANDERER}]`)
  && (i5.translation_placeholders?.steuer_soc || "").includes(`[${SOC}]`), J(i5));
const d5 = await diagAlle();
check("Diagnose: Hinweis ohne die Namen", d5.pruefung.ausgleich_sensor === true && d5.hinweise.gemeldet.includes("ausgleich_sensor"), J(d5.hinweise));
// ohne Suche derselbe Hinweis mit anderem Text (1.x B-226)
check("Dialog: Suche aus, weiter anderer Ladestand", (await optionen("ausgleich", { ausgleich_stufe: "beobachten", entitaeten: { ...EIGEN, ag_soc: ANDERER }, notstrom: {}, einstellungen: {},
  suche: { ag_suche: false } })).type === "create_entry");
check("ohne Suche: der andere Hinweis statt des ersten", (await bis(async () => (await issue("ausgleich_sensor_fest")) && !(await issue("ausgleich_sensor")), 200000)) !== null, J((await diagAlle()).hinweise));
check("Dialog: wieder der Ladestand der Steuerung", (await mitSuche(SOC)).type === "create_entry");
check("gleicher Sensor: Hinweis weg", (await bis(async () => !(await issue("ausgleich_sensor")) && !(await issue("ausgleich_sensor_fest")), 200000)) !== null, J((await diagAlle()).hinweise));
await svc("input_select", "select_option", { entity_id: STUFE, option: "Aus" });
await optionen("laden_halten", { halten_stufe: "aus", entitaeten: { lh_reserve: RES }, notstrom: {}, erweitert: {}, ladesperre: { ladesperre_stufe: "aus" } });
check("Dialog: Ausgleichs-Halten aktiv, Suche aus", (await optionen("ausgleich", { ausgleich_stufe: "aktiv", entitaeten: EIGEN, notstrom: {}, einstellungen: {},
  suche: { ag_suche: false } })).type === "create_entry");
await ruhe();

// ---- 6) Handgeschriebene alte Automation an: 2.0 beobachtet, Hinweis unter „Reparaturen“ ----
check("handgeschriebene angelegt", (await automation("test_hand_ausgleich", { alias: "Test Hand Ausgleich",
  triggers: [{ trigger: "state", entity_id: SOC }], conditions: [{ condition: "template", value_template: "{{ false }}" }],
  actions: [{ action: "input_text.set_value", target: { entity_id: MERKER }, data: { value: "" } }] })) === 200);
const HAND = "automation.test_hand_ausgleich";
check("handgeschriebene an", (await automationAn(HAND, "test_hand_ausgleich")) !== null, J(await zustand(HAND)));
check("handgeschriebene an: 2.0 wirksam beobachten", (await bis(async () => { const x = await diag(); return x.wirksam === "beobachten" && x.alte_an === 1; }, 10000)) !== null,
  J(await diag()));
check("Hinweis „Ausgleichs-Halten läuft noch“", (await bis(async () => issue("ausgleich_doppelt"), 200000)) !== null, J((await diagAlle()).hinweise));
check("Hinweis nennt die handgeschriebene", ((await issue("ausgleich_doppelt"))?.translation_placeholders?.ausgleich_links || "").includes(HAND));
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "ausgleich" });
check("Dialog nennt sie („Gerade an“)", (f.description_placeholders?.alte_ag || "").includes(HAND), J(f.description_placeholders));
await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { ausgleich_stufe: "aktiv", entitaeten: EIGEN, notstrom: {}, einstellungen: {}, suche: {} });
await svc("automation", "turn_off", { entity_id: HAND });
check("handgeschriebene aus: Hinweis weg", (await bis(async () => !(await issue("ausgleich_doppelt")), 30000)) !== null);
check("handgeschriebene aus: wirksam aktiv", (await diag()).wirksam === "aktiv", J(await diag()));
await ha.fetchWithAuth("/api/config/automation/config/test_hand_ausgleich", { method: "DELETE" });

// ---- 7) Derselbe Ablauf wie 4) mit dem Blueprint von 1.x: gleiche Zwischenstände, gleiches Logbuch ----
check("Dialog: Ausgleichs-Halten aus", (await ausgleich("aus")).type === "create_entry");
await ruhe();
fs.mkdirSync(BP, { recursive: true });
fs.writeFileSync(path.join(BP, "fronius_akku_ausgleich.yaml"), bp1x("fronius_akku_ausgleich.yaml"));
await svc("automation", "reload");
const EIN = (start) => ({ cell_min_entity: ZMIN, cell_max_entity: ZMAX, spread_entity: SPREAD, soc_entity: SOC, backup_entities: [],
  grid_status_entities: [], stage_entity: STUFE, memo_entity: MERKER, values_entity: WERTE, hold_entity: HALTEN, until_entity: BIS, target_entity: ZIEL,
  mode_entity: MODUS, block_marker_entity: SPERRE, cal_active_entity: KALIB, reserve_entity: RES, start_time: start });
const ALT = "automation.test_alte_ausgleich";
const alteAnlegen = async (start) => {
  check("alte Automation angelegt", (await automation("test_alte_ausgleich", { alias: "Test alte Ausgleich",
    use_blueprint: { path: "test/fronius_akku_ausgleich.yaml", input: EIN(start) } })) === 200);
  check("alte Automation an", (await automationAn(ALT, "test_alte_ausgleich")) !== null, J(await zustand(ALT)));
};
await alteAnlegen("17:00:00");
check("Dialog: aus ohne eigene Entitäten", (await ausgleich("aus", {})).type === "create_entry");
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "ausgleich" });
check("Dialog: Vorgaben aus der alten Automation (Reserve, Zellen, Spreizung), nennt sie", vorschlag(f.data_schema, "ag_reserve") === RES
  && vorschlag(f.data_schema, "ag_zelle_max") === ZMAX && vorschlag(f.data_schema, "ag_spreizung") === SPREAD
  && (f.description_placeholders?.alte_ag || "").includes(ALT),
  J({ r: vorschlag(f.data_schema, "ag_reserve"), z: vorschlag(f.data_schema, "ag_zelle_max"), alte: f.description_placeholders }));
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { ausgleich_stufe: "aus", entitaeten: EIGEN, notstrom: {}, einstellungen: {}, suche: {} });
check("Dialog: aus gespeichert", f.type === "create_entry", J(f.errors));
await ruhe();
const s7 = await ablauf(alteAnlegen);
check("1.x: gleiche Zwischenstände und Logbuch wie 2.0", J(s7) === J(s4), J({ bp: s7, neu: s4 }));
await svc("automation", "turn_off", { entity_id: ALT });
await ruhe();

// ---- aufräumen ----
await ha.fetchWithAuth("/api/config/automation/config/test_alte_ausgleich", { method: "DELETE" });
fs.rmSync(path.join(BP, "fronius_akku_ausgleich.yaml"), { force: true });
await svc("automation", "reload");
await ausgleich("aus", {});
ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
