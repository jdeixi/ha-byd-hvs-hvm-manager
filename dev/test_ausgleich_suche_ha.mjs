// „Ziel selbst suchen“ (experimentell) des Ausgleichs-Haltens im Wegwerf-HA, mit Modul-Sensoren wie von byd_hvs.
//   sh dev/wegwerf_ha.sh <Ordner> start mit-alt ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_ausgleich_suche_ha.mjs <Ordner> [Fälle]
// Prüft: Dialog (Abschnitt „suche“ mit Vorgaben, ab Werk aus, gespeichert), Probelauf „Nur beobachten“ (würde hier
// anhalten; Merker still, nichts gestellt), Durchgang aktiv (senkt auf die untere Grenze, findet Modul 2, hält beim
// Ladestand, prüft das Fenster, merkt sich das Ziel), Neustart von Home Assistant mitten in der Suche, Zellwerte nicht
// lesbar (festes Ziel aus dem Gemerkten), Schalter der Karte aus. Über die untere Grenze geht das Ziel überall erst, wenn die
// Anzeige des Ladestands weiter fällt. Lädt der Akku zwischendurch, hält er erst unter dem Ladestand davor an. Dieses und der ganze Durchgang laufen danach auch mit dem Blueprint von 1.x: gleiche
// Zwischenstände, gleiches Logbuch. Laden & Halten läuft hier nicht (Stufe aus): Ladestand und Reserve stellt der Test.
// Fälle: beobachten, neustart, blind, laedt, wie1x (Vorgabe alle, zusammen etwa 40 Minuten; einzeln auf mehrere Wegwerf-HA
// verteilbar).
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";

const BP_COMMIT = process.env.BP_COMMIT || "f1980fd"; // Paket 1.77.0
const bp1x = (n) => execFileSync("git", ["-C", path.join("..", "ha-byd-hvs-hvm-logger"), "show", `${BP_COMMIT}:blueprints/automation/${n}`]);
const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CONTAINER = process.env.HA_CONTAINER || "zwei-null-ha";
const NEU = "byd_hvs_manager", dir = process.argv[2], FAELLE = process.argv.slice(3);
const dran = (fall) => !FAELLE.length || FAELLE.includes(fall);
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
const bis = async (fn, ms = 15000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { const v = await fn(); if (v) return v; await sleep(300); } return null; };
const logbuch = async (seit) => (await ha.callWS({ type: "logbook/get_events", start_time: seit })).map((e) => e.message || "");
const vorlage = async (t) => (await (await ha.fetchWithAuth("/api/template", { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ template: t }) })).text()).trim();
const haJetzt = () => vorlage("{{ utcnow().isoformat() }}");
const epoch = async () => Math.floor(Number(await vorlage("{{ as_timestamp(utcnow()) }}")));
async function takt(luft = 12) {  // bis kurz nach dem nächsten Minuten-Takt von HA
  const t = await epoch();
  let ziel = Math.ceil((t + 1) / 60) * 60;
  if (ziel - t < luft) ziel += 60;
  await sleep((ziel - t + 6) * 1000);
}
const startZeit = () => vorlage("{{ (now() + timedelta(seconds=100)).strftime('%H:%M') }}:30");
const bisStart = async (zeit) => sleep((Math.max(Number(await vorlage(`{{ (today_at('${zeit}') - now()).total_seconds() }}`)), 0) + 6) * 1000);

const SOC = "sensor.nachbau_wr_ladestand", RES = "number.nachbau_wr_notstromreserve";
const ZMIN = "sensor.test_zelle_min", ZMAX = "sensor.test_zelle_max", SPREAD = "sensor.test_spreizung";
const MODUS = "input_select.akku_modus", HALTEN = "input_boolean.akku_laden_halten", SPERRE = "input_boolean.akku_halten_sperre_eingriff";
const ZIEL = "input_number.akku_ziel_ladestand", BIS = "input_datetime.akku_halten_bis", KALIB = "input_boolean.akku_kalibrierhilfe_eingriff";
const STUFE = "input_select.akku_ausgleich", MERKER = "input_text.akku_ausgleich_merker", WERTE = "input_text.akku_ausgleich_werte";
const GELERNT = "input_text.akku_ausgleich_gelernt";

// ---- Vorbereitung: 1.x aus, Nachbau byd_hvs, Helfer wie in 1.x ----
for (const alt of await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_logger" })) {
  if (!alt.disabled_by) await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
}
if (!(await ha.callWS({ type: "config_entries/get", domain: "byd_hvs" })).length) {
  const f = await ha.api("/api/config/config_entries/flow", { handler: "byd_hvs" });
  check("Nachbau byd_hvs eingerichtet", f.type === "create_entry", f.type);
}
const eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);
const diagAlle = async () => (await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${eintrag.entry_id}`)).json()).data;
for (const [dom, cfg] of [
  ["input_select", { name: "akku_modus", options: ["Automatik", "Laden aus Netz", "Entladen"] }],
  ["input_select", { name: "akku_ausgleich", options: ["Aus", "Nur beobachten", "Aktiv"] }],
  ["input_text", { name: "akku_ausgleich_merker", max: 255 }], ["input_text", { name: "akku_ausgleich_werte", max: 255 }],
  ["input_text", { name: "akku_ausgleich_gelernt", max: 255 }],
  ["input_number", { name: "akku_ziel_ladestand", min: 10, max: 100, step: 5, mode: "slider" }],
  ["input_datetime", { name: "akku_halten_bis", has_date: true, has_time: true }],
  ["input_boolean", { name: "akku_laden_halten" }], ["input_boolean", { name: "akku_halten_sperre_eingriff" }],
  ["input_boolean", { name: "akku_kalibrierhilfe_eingriff" }]]) {
  if (!(await zustand(`${dom}.${cfg.name}`))) await ha.callWS({ type: `${dom}/create`, ...cfg });
}
check("Helfer da", (await bis(async () => (await zustand(GELERNT)) && (await zustand(KALIB)))) !== null);
const sensor = (id, v, unit) => ha.fetchWithAuth(`/api/states/${id}`, { method: "POST", headers: { "Content-Type": "application/json" },
  body: J({ state: String(v), attributes: unit ? { unit_of_measurement: unit } : {} }) });
const zellwerte = async () => { await sensor(ZMIN, 3.25, "V"); await sensor(ZMAX, 3.40, "V"); await sensor(SPREAD, 30, "mV"); };
let n = 0;
// Modul 2 liegt so viele mV unter Modul 1; eine Zelle zappelt (neue Messwerte, gleicher Median). null = Modul 2 ohne Werte
const module = (unter) => svc("byd_hvs", "nachbau_setzen", { werte: { towers: 1, modules: 2 }, zellen: { "1.1": [3290 - (++n % 2), ...Array(15).fill(3290)],
  "1.2": unter === null ? [] : [3290 - unter - (n % 2), ...Array(15).fill(3290 - unter)] } });
async function optionen(schritt, eingabe) {
  let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: schritt });
  return f.type !== "form" || !eingabe ? f : ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, eingabe);
}
const EIGEN = { ag_reserve: RES, ag_zelle_min: ZMIN, ag_zelle_max: ZMAX, ag_spreizung: SPREAD };
const ausgleich = (stufe, einstellungen = {}, suche = {}) => optionen("ausgleich", { ausgleich_stufe: stufe, entitaeten: EIGEN, notstrom: {}, einstellungen, suche });
const vorschlag = (schema, name) => { for (const x of schema || []) { if (x.name === name) return x.description?.suggested_value ?? x.default; const y = vorschlag(x.schema, name); if (y !== undefined) return y; } return undefined; };
const merker = async () => { const t = await wert(MERKER); try { return JSON.parse(t); } catch { return t; } };
const agZeilen = (log) => log.filter((m) => /^(startet|würde (starten|aussetzen|hier)|hätte|setzt heute aus|hält oben|Fenster gefunden|Zellwerte der|Suche aus|im Fenster|Fenster passt|bricht ab|endet|beendet|hält sich heraus)/.test(m));
const lage = async (soc, res) => { await svc("fronius_modbus", "nachbau_setzen", { soc }); if ((await wert(RES)) !== `${res}.0`) await svc("number", "set_value", { entity_id: RES, value: res }); };
const text = (id, value) => svc("input_text", "set_value", { entity_id: id, value });
const karte = (option) => svc("input_select", "select_option", { entity_id: STUFE, option });

async function ruhe() {
  await karte("Aus");
  await sleep(1000);
  for (const e of [MERKER, WERTE]) await text(e, "");
  for (const e of [HALTEN, SPERRE, KALIB]) await svc("input_boolean", "turn_off", { entity_id: e });
  await svc("input_number", "set_value", { entity_id: ZIEL, value: 50 });
  await svc("input_datetime", "set_datetime", { entity_id: BIS, timestamp: 1796000000 });
  await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
  await lage(30, 30);
  await zellwerte();
  await module(3);
  await sleep(1500);
}
await optionen("steuerung", { steuerung_stufe: "aus", steuerung_ziel: "mobile_app_testhandy", helfer: {},
  wechselrichter: { st_steuermodus: "select.nachbau_wr_speicher_steuermodus", st_netz_laden: "number.nachbau_wr_netz_ladeleistung",
    st_netz_entladen: "number.nachbau_wr_netz_entladeleistung", st_soc: SOC },
  erweitert: { st_opt_auto: "auto", st_opt_laden: "charge_from_grid", st_opt_entladen: "discharge_to_grid", st_opt_sperren: "block_discharging" } });

// ---- 1) Dialog ----
let f = await optionen("ausgleich");
const kal = (await ha.callWS({ type: "config/entity_registry/list" })).find((e) => e.config_entry_id === eintrag.entry_id && e.unique_id === `${eintrag.entry_id}_letzte_kalibrierung`)?.entity_id;
const FELDER = ["ag_suche", "ag_such_mv", "ag_such_minuten", "ag_such_unten", "ag_gelernt", "ag_kal"];
const felder = (x) => Object.fromEntries(FELDER.map((k) => [k, vorschlag(x.data_schema, k)]));
check("Dialog: Suche ab Werk aus, Vorgaben 15 mV, 3 min, 65 %, Helfer und eigener Sensor der Kalibrierung", !!kal
  && J(felder(f)) === J({ ag_suche: false, ag_such_mv: 15, ag_such_minuten: 3, ag_such_unten: 65, ag_gelernt: GELERNT, ag_kal: kal }), J(felder(f)));
const EIN = { ag_suche: true, ag_such_mv: 20, ag_such_minuten: 5, ag_such_unten: 60, ag_gelernt: GELERNT };
check("Dialog: eigene Werte gespeichert", (await ausgleich("aus", {}, EIN)).type === "create_entry");
f = await optionen("ausgleich");
check("Dialog: zeigt sie wieder", J(felder(f)) === J({ ...EIN, ag_kal: kal }), J(felder(f)));
await ruhe();
await text(GELERNT, "");

const SUCHE = { ag_suche: true, ag_such_mv: 15, ag_such_minuten: 1, ag_such_unten: 65 };  // alles nennen: der Dialog behält sonst die Werte aus 1)

// ---- 2) Probelauf der Integration („Nur beobachten“), Karte auf „Nur beobachten“: der Akku entlädt von selbst ----
if (dran("beobachten")) {
  check("Dialog: beobachten, mit Suche (1 min)", (await ausgleich("beobachten", {}, SUCHE)).type === "create_entry");
  const t2 = await haJetzt();
  await karte("Nur beobachten");
  await lage(82, 30);
  await takt();
  await lage(73, 30);
  await module(20);
  await takt();
  check("Probelauf: nach einem Messwert noch nichts", agZeilen(await logbuch(t2)).length === 0, J(agZeilen(await logbuch(t2))));
  await module(20);
  await takt();
  check("Probelauf: Anzeige steht bei 73 %: noch nichts", agZeilen(await logbuch(t2)).length === 0, J(agZeilen(await logbuch(t2))));
  await lage(72, 30);
  await module(20);
  await takt();
  const log2 = await logbuch(t2);
  check("Probelauf: „würde hier anhalten“, einmal, mit Modul und Abstand", agZeilen(log2).length === 1
    && /^würde hier anhalten \(nur beobachtet\): Ziel 72 %, Modul 2 liegt 20 mV unter den anderen · Ladestand 72/.test(agZeilen(log2)[0]), J(agZeilen(log2)));
  check("Probelauf: nichts gestellt, Merker und gefundene Ziele unberührt, kein „würde … stellen“", (await wert(ZIEL)) === "50.0" && (await wert(HALTEN)) === "off"
    && (await wert(MERKER)) === "" && (await wert(GELERNT)) === "" && !log2.some((m) => m.startsWith("Nur beobachten – würde")), J(log2.filter((m) => /würde/.test(m))));
  await ruhe();
}

// ---- 3) Aktiv: ganzer Durchgang (Fall wie1x unten) ----
async function durchgang(vorbereiten, mitten) {  // derselbe Ablauf für 2.0 und 1.x
  const s = {}, t0 = await haJetzt(), start = await startZeit();
  const kurz = (m) => ({ s: m?.s, g: m?.g, x: m?.x, u: m?.u > 0 ? "seit" : m?.u, v: m?.v > 0 ? "seit" : m?.v });
  await text(GELERNT, J({ o: 80, a: 75, at: (await epoch()) - 86400 }));
  await vorbereiten(start);
  await karte("Aktiv");
  await bisStart(start);
  s.start = { ...kurz(await merker()), ziel: await wert(ZIEL), halten: await wert(HALTEN) };
  await lage(80, 80);
  await takt();
  s.oben = { ...kurz(await merker()), ziel: await wert(ZIEL) };
  await lage(74, 65);
  await module(20);
  await takt();
  s.abstand = { ...kurz(await merker()), ziel: await wert(ZIEL) };
  if (mitten) await mitten();
  await module(20);
  await takt();
  if (mitten) { await module(20); await takt(); }  // nach dem Neustart: auch einen Takt später nicht
  s.steht = { ...kurz(await merker()), ziel: await wert(ZIEL) };
  await lage(73, 65);
  await module(20);
  await takt();
  s.gefunden = { ...kurz(await merker()), ziel: await wert(ZIEL) };
  await lage(73, 73);
  await takt();
  s.fenster = { ...kurz(await merker()), ziel: await wert(ZIEL) };
  const m = await merker();
  await text(MERKER, J({ ...m, f: (await epoch()) - 1500 }));  // als wäre die Ruhezeit um
  await zellwerte();
  await takt();
  const g = JSON.parse((await wert(GELERNT)) || "{}");
  s.gemerkt = { c: (await merker())?.c, o: g.o, a: g.a, b: g.b, c_ziel: g.c, zeit: Math.abs((g.at || 0) - (await epoch())) < 90 };
  await svc("input_boolean", "turn_off", { entity_id: HALTEN });
  await takt();
  s.ende = { ziel: await wert(ZIEL), stufe: await wert(STUFE), s: (await merker())?.s };
  s.log = agZeilen(await logbuch(t0)).map((x) => x.replace(/\d\d\.\d\d\. \d\d:\d\d/g, "<Zeit>"));
  return s;
}
const soll = {
  start: { s: "laden", g: 80, ziel: "80.0", halten: "on" }, oben: { s: "senken", g: 65, x: 1, u: 0, v: 0, ziel: "65.0" },
  abstand: { s: "senken", g: 65, x: 1, u: "seit", v: 0, ziel: "65.0" },
  steht: { s: "senken", g: 65, x: 1, u: "seit", v: 0, ziel: "65.0" },  // Zeit um, aber die Anzeige steht: hält noch nicht an
  gefunden: { s: "senken", g: 73, x: 2, u: 0, v: 0, ziel: "73.0" },
  fenster: { s: "fenster", g: 73, x: 2, u: 0, v: 0, ziel: "73.0" }, gemerkt: { c: 1, o: 80, a: 73, b: 75, zeit: true },
  ende: { ziel: "50.0", stufe: "Nur beobachten", s: "fertig" },
};
const TEXTE = [/^startet: lädt bis 80 %, sucht beim Entladen das Fenster selbst \(experimentell, höchstens bis 65 %\) und hält bis <Zeit> · /,
  /^hält oben \(80 %\): sucht das Fenster, während das Haus den Akku entlädt – höchstens bis 65 % · /,
  /^Fenster gefunden: Modul 2 liegt 20 mV unter den anderen – hält bei 73 % \(zuletzt 75 %\) · /, /^im Fenster \(73 %\), hält bis <Zeit> · /,
  /^Fenster passt /, /^beendet /];
function pruefen(name, s) {
  for (const k of Object.keys(soll)) check(`${name}: ${k}`, J(s[k]) === J(soll[k]), J(s[k]));
  check(`${name}: sechs Zeilen im Logbuch`, s.log.length === TEXTE.length && TEXTE.every((x, i) => x.test(s.log[i])), J(s.log));
}
const aktiv = async (start) => check(`Dialog: aktiv mit Suche, Startzeit ${start}`, (await ausgleich("aktiv", { ag_start: start }, SUCHE)).type === "create_entry");

// ---- 4) Neustart von Home Assistant mitten in der Suche: sucht danach weiter ----
if (dran("neustart")) {
  pruefen("mit Neustart", await durchgang(aktiv, async () => {
    fs.writeFileSync(path.join(dir, "nachbau_soc.txt"), "74");  // sonst finge der Nachbau wieder bei 50 % an
    ha.close(); execFileSync("docker", ["restart", "-t", "30", CONTAINER]); await verbinden(); await zellwerte(); await lage(74, 65);
    fs.rmSync(path.join(dir, "nachbau_soc.txt"));
    await bis(async () => (await wert("sensor.byd_tower_1_module_2")) === "3269" || (await wert("sensor.byd_tower_1_module_2")) === "3270", 60000);
  }));
  await ruhe();
}

// ---- 5) Zellwerte 10 min nicht lesbar: festes Ziel aus dem Gemerkten, nie über dem Ladestand; danach Schalter der Karte aus ----
const suchend = async (werte) => {
  const jetzt = await epoch();
  await svc("input_number", "set_value", { entity_id: ZIEL, value: 65 });
  await svc("input_datetime", "set_datetime", { entity_id: BIS, timestamp: jetzt + 36000 });
  await svc("input_boolean", "turn_on", { entity_id: HALTEN });
  await text(MERKER, J({ s: "senken", t: jetzt - 3600, e: jetzt + 36000, z: 50, g: 65, x: 1, u: 0, v: jetzt - 900, l: 78 }));
  if (werte) await text(WERTE, werte);
  await lage(78, 65);
};
if (dran("blind")) {
  check("Dialog: aktiv mit Suche", (await ausgleich("aktiv", { ag_start: "17:00:00" }, SUCHE)).type === "create_entry");
  await suchend();
  await module(null);
  await text(GELERNT, J({ o: 80, a: 74, at: (await epoch()) - 3600, b: 72, bt: (await epoch()) - 86400 }));
  const t5 = await haJetzt();
  await karte("Aktiv");
  await takt();
  check("nicht lesbar, Anzeige steht bei 78 %: wartet", (await wert(ZIEL)) === "65.0" && (await merker())?.x === 1 && agZeilen(await logbuch(t5)).length === 0,
    J({ m: await merker(), log: agZeilen(await logbuch(t5)) }));
  await lage(77, 65);
  await takt();
  check("nicht lesbar: festes Ziel 74 aus dem Gemerkten", (await wert(ZIEL)) === "74.0" && (await merker())?.x === 0
    && agZeilen(await logbuch(t5)).some((m) => m.startsWith("Zellwerte der Module seit 10 min nicht lesbar – festes Ziel 74 % · ")), J({ m: await merker(), log: agZeilen(await logbuch(t5)) }));
  await ruhe();
  await suchend('{"a":0}');
  const t6 = await haJetzt();
  await karte("Aktiv");
  await takt();
  check("Schalter der Karte aus, Anzeige steht: wartet", (await wert(ZIEL)) === "65.0" && (await merker())?.x === 1 && agZeilen(await logbuch(t6)).length === 0,
    J({ m: await merker(), log: agZeilen(await logbuch(t6)) }));
  await lage(77, 65);
  await takt();
  check("Schalter der Karte aus: festes Ziel 70", (await wert(ZIEL)) === "70.0" && agZeilen(await logbuch(t6)).some((m) => m.startsWith("Suche ausgeschaltet – festes Ziel 70 % · ")),
    J({ m: await merker(), log: agZeilen(await logbuch(t6)) }));
  await ruhe();
}

// ---- Automation mit dem Blueprint von 1.x (2.0 steht dabei auf „aus“) ----
const BP = path.join(dir, "blueprints", "automation", "test"), ALT = "automation.test_alte_ausgleich";
async function bp1xAn() {
  check("Dialog: aus", (await ausgleich("aus")).type === "create_entry");
  fs.mkdirSync(BP, { recursive: true });
  fs.writeFileSync(path.join(BP, "fronius_akku_ausgleich.yaml"), bp1x("fronius_akku_ausgleich.yaml"));
  await svc("automation", "reload");
}
async function alteAnlegen(start) {
  const r = await ha.fetchWithAuth("/api/config/automation/config/test_alte_ausgleich", { method: "POST", headers: { "Content-Type": "application/json" }, body: J({
    alias: "Test alte Ausgleich", use_blueprint: { path: "test/fronius_akku_ausgleich.yaml", input: { cell_min_entity: ZMIN, cell_max_entity: ZMAX, spread_entity: SPREAD,
      soc_entity: SOC, backup_entities: [], grid_status_entities: [], stage_entity: STUFE, memo_entity: MERKER, values_entity: WERTE, hold_entity: HALTEN, until_entity: BIS,
      target_entity: ZIEL, mode_entity: MODUS, block_marker_entity: SPERRE, cal_active_entity: KALIB, reserve_entity: RES, start_time: start, search: true, search_minutes: 1,
      prefix: "byd", learn_entity: GELERNT, cal_last_entity: kal } } }) });
  check("alte Automation angelegt", r.status === 200);
  check("alte Automation an", (await bis(async () => { const x = await zustand(ALT); if (x?.attributes?.id !== "test_alte_ausgleich" || x.state === "unavailable") return null;
    if (x.state !== "on") { await svc("automation", "turn_on", { entity_id: ALT }); return null; } return x; }, 30000)) !== null);
}
async function bp1xWeg() {
  await svc("automation", "turn_off", { entity_id: ALT });
  await ha.fetchWithAuth("/api/config/automation/config/test_alte_ausgleich", { method: "DELETE" });
  fs.rmSync(path.join(BP, "fronius_akku_ausgleich.yaml"), { force: true });
  await svc("automation", "reload");
}

// ---- 6) Fall laedt: Die Sonne lädt mitten in der Suche (74 → 76 %), der Ladestand kommt in ganzen Prozent ----
async function zwischenladen(vorbereiten) {
  const s = {}, t0 = await haJetzt();
  const kurz = async () => { const m = await merker(); return { x: m?.x, u: m?.u > 0 ? "seit" : m?.u, l: m?.l, ziel: await wert(ZIEL) }; };
  const schritt = async (soc, watt) => { await sensor("sensor.byd_power", watt, "W"); await lage(soc, 65); await module(20); await takt(); return kurz(); };
  await text(GELERNT, "");
  await vorbereiten("17:00:00");
  await takt();  // die Karte steht noch auf „Aus“: Ein Takt dazwischen beendete den Durchgang
  await suchend();
  await text(MERKER, J({ ...(await merker()), v: 0, l: 74 }));
  await sensor("sensor.byd_power", -300, "W");
  await lage(74, 65);
  await module(20);
  await karte("Aktiv");
  s.laedt = await schritt(74, -300);
  s.laedt2 = await schritt(74, -300);
  s.hoeher = await schritt(76, -300);
  s.gleich = await schritt(74, 400);  // dieselbe Zahl wie davor: Der Akku ist noch fast 1 % höher
  s.gleich2 = await schritt(74, 400);
  s.tiefer = await schritt(73, 400);
  s.log = agZeilen(await logbuch(t0));
  await sensor("sensor.byd_power", 0, "W");
  return s;
}
if (dran("laedt")) {
  const s7 = await zwischenladen(async (start) => check("Dialog: aktiv mit Suche", (await ausgleich("aktiv", { ag_start: start }, SUCHE)).type === "create_entry"));
  const nichts = { x: 1, u: 0, l: 74, ziel: "65.0" };
  const erwartet = { laedt: nichts, laedt2: nichts, hoeher: nichts, gleich: { ...nichts, u: "seit" }, gleich2: { ...nichts, u: "seit" },
    tiefer: { x: 2, u: 0, l: 74, ziel: "73.0" } };
  const NAMEN = { laedt: "Akku lädt, Abstand groß: zählt nicht", laedt2: "… auch nicht nach einer weiteren Messung", hoeher: "bei 76 %: nichts",
    gleich: "entlädt, wieder bei 74 %: die Zeit läuft", gleich2: "… hält aber nicht an, solange die Anzeige steht", tiefer: "bei 73 %: hält dort" };
  for (const k of Object.keys(erwartet)) check(`Zwischenladen: ${NAMEN[k]}`, ["x", "u", "l", "ziel"].every((f) => s7[k][f] === erwartet[k][f]), J(s7[k]));
  check("Zwischenladen: eine Zeile im Logbuch", s7.log.length === 1 && /^Fenster gefunden: Modul 2 liegt 20 mV unter den anderen – hält bei 73 % · /.test(s7.log[0]), J(s7.log));
  await ruhe();
  await bp1xAn();
  const s8 = await zwischenladen(alteAnlegen);
  check("1.x: Zwischenladen mit gleichen Zwischenständen und gleichem Logbuch wie 2.0", J(s8) === J(s7), J({ bp: s8, neu: s7 }));
  await bp1xWeg();
  await ruhe();
}

// ---- 7) Fall wie1x: ein ganzer Durchgang mit 2.0, derselbe mit dem Blueprint von 1.x ----
if (dran("wie1x")) {
  const s3 = await durchgang(aktiv);
  pruefen("Suche", s3);
  const d3 = J((await diagAlle()).ausgleich);
  check("Diagnose: läuft aktiv, ohne Seriennummer", (await diagAlle()).ausgleich.wirksam === "aktiv" && !/TESTSERIAL|cell_voltages/.test(d3), d3);
  await ruhe();

  await bp1xAn();
  await alteAnlegen("17:00:00");
  const s6 = await durchgang(alteAnlegen);
  check("1.x: gleiche Zwischenstände und gleiches Logbuch wie 2.0", J(s6) === J(s3), J({ bp: s6, neu: s3 }));
  await bp1xWeg();
  await ruhe();
}
ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
