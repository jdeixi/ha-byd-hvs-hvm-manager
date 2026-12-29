// Baustein 2 im Wegwerf-HA (Z-033): Vollladen-Wächter der Integration mit den Helfern von 1.x.
//   sh dev/wegwerf_ha.sh <Ordner> start mit-alt ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_vollladen_ha.mjs <Ordner>
// Prüft: Stufe aus tut nichts, Dialog „Vollladen“ (Prüfzeit, Werte), Probelauf „Nur beobachten“ (alles nur „würde“, die
// Helfer bleiben), ganzer Ablauf aktiv (Ziel 100 %, Leistung und Höchstdauer gemerkt und gesetzt, „Laden aus Netz“,
// höchste Zelle hoch → Endleistung, „voll“ → Automatik, Werte zurück, Push „beendet“), „alle 1 Tag“ nach eigener Ladung
// startet und nach einem Fehlversuch nicht (1.x B-155, Z-080), Laden & Halten endet erst nach der Prüfzeit (1.x B-189, Z-142),
// „Nur erinnern“, Vorankündigung,
// mit Link und Knöpfen (Baustein 5): Vorankündigung trägt „Heute nicht“ und die Seite, der Knopf setzt aus;
// das BMS zeigt 100 % erst nach dem Ende (1.x B-164, Z-172): gleich aufgeräumt, die Meldung wartet darauf; endet das Laden
// durch einen Benutzer, kommt sie sofort; eigener Ladestand des BMS (Z-173): Die Steuerung beendet nach dem des Wechselrichters,
// „voll“ zählt erst mit dem des BMS; 2.0 neu geladen oder Home Assistant neu gestartet, während die Meldung wartet: Sie kommt
// danach (1.x B-229, Z-174), und „Alles zurücksetzen“ wartet nicht auf sie,
// 2.0 beim Laden ausgeschaltet (Hinweis „niemand beendet es“, wieder „Aktiv“ beendet beim Start), handgeschriebener alter
// Wächter an (nur beobachten, Hinweis). Zum Schluss derselbe Ablauf mit dem Blueprint von 1.x: gleiche Helferwerte, gleiches
// Logbuch, gleiche Pushes wie 2.0. Die Akku-Steuerung ist aus (der Wächter stellt nur ihre Helfer); „Laden aus Netz“ endet
// hier durch den Wächter selbst. Dauert etwa 55 Minuten (Prüfzeit zur vollen Minute, Auslöser nach 60 s und 120 s).
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { haTest, karteZaehlt } from "./ha_test.mjs";

// Blueprints von 1.x aus einem festen Commit, nie aus dem Arbeitsbaum (dort arbeitet der Tab „Entwicklung“)
const BP_COMMIT = process.env.BP_COMMIT || "23e0764"; // Paket 1.79.4
const bp1x = (n) => execFileSync("git", ["-C", path.join("..", "ha-byd-hvs-hvm-logger"), "show", `${BP_COMMIT}:blueprints/automation/${n}`]);

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CONTAINER = process.env.HA_CONTAINER || "zwei-null-ha";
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
let ha = await verbinden();  // nach einem Neustart (7e) neu
const svc = (domain, service, service_data = {}) => ha.callWS({ type: "call_service", domain, service, service_data });
const zustand = async (id) => (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id === id);
const wert = async (id) => (await zustand(id))?.state;
const bis = async (fn, ms = 15000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { const v = await fn(); if (v) return v; await sleep(300); } return null; };
const nachbau = (d) => svc("fronius_modbus", "nachbau_setzen", d);
const logbuch = async (seit) => (await ha.callWS({ type: "logbook/get_events", start_time: seit })).map((e) => e.message || "");
const vorlage = async (t) => (await (await ha.fetchWithAuth("/api/template", { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ template: t }) })).text()).trim();
const haJetzt = () => vorlage("{{ utcnow().isoformat() }}");
const pushes = async () => ((await zustand("sensor.nachbau_handy")) || { attributes: { meldungen: [] } }).attributes.meldungen;

const SM = "select.nachbau_wr_speicher_steuermodus", NL = "number.nachbau_wr_netz_ladeleistung";
const NE = "number.nachbau_wr_netz_entladeleistung", SOC = "sensor.nachbau_wr_ladestand";
const MODUS = "input_select.akku_modus", ZIEL = "input_number.akku_ziel_ladestand", LEISTUNG = "input_number.akku_ladeleistung";
const DAUER = "input_number.akku_hochstdauer", HALTEN = "input_boolean.akku_laden_halten", SANFT = "input_select.akku_netzladen_sanft";
const STUFE = "input_select.akku_vollladen", TAGE = "input_number.akku_vollladen_tage", ZULETZT = "input_datetime.akku_zuletzt_voll";
const EINGRIFF = "input_boolean.akku_vollladen_eingriff", MERKER = "input_text.akku_vollladen_merker";
const WERTE = "input_text.akku_vollladen_werte", AUSSETZEN = "input_datetime.akku_vollladen_aussetzen", ZMAX = "sensor.test_zelle_max";
const BMS = "sensor.test_bms_ladestand";

// ---- Vorbereitung: 1.x aus, Eintrag, Helfer wie in 1.x ----
for (const alt of await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_logger" })) {
  if (!alt.disabled_by) await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
}
const eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);
const diagAlle = async () => (await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${eintrag.entry_id}`)).json()).data;
const diag = async () => (await diagAlle()).vollladen;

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
for (const [dom, cfg] of HELFER) {
  if (!(await zustand(`${dom}.${cfg.name}`))) await ha.callWS({ type: `${dom}/create`, ...cfg });
}
check("Helfer wie in 1.x da", (await bis(async () => (await zustand("input_datetime.akku_steuerung_ende")) && (await zustand(STUFE)) && (await zustand(MERKER)) && (await zustand(ZULETZT))
  && (await zustand(DAUER)) && (await zustand(WERTE)), 10000)) !== null);
const sensor = (id, v, unit) => ha.fetchWithAuth(`/api/states/${id}`, { method: "POST", headers: { "Content-Type": "application/json" },
  body: J({ state: String(v), attributes: unit ? { unit_of_measurement: unit } : {} }) });
const zelle = (v) => sensor(ZMAX, v, "V");

async function optionen(schritt, eingabe) {
  let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: schritt });
  if (f.type !== "form") return f;
  return ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, eingabe);
}
const WR = { st_steuermodus: SM, st_netz_laden: NL, st_netz_entladen: NE, st_soc: SOC };
const steuerung = (stufe) => optionen("steuerung", { steuerung_stufe: stufe, steuerung_ziel: "mobile_app_testhandy", wechselrichter: WR, helfer: {},
  erweitert: { st_opt_auto: "auto", st_opt_laden: "charge_from_grid", st_opt_entladen: "discharge_to_grid", st_opt_sperren: "block_discharging" } });
const EINST = { vl_ladeleistung: 1500, vl_hoechstdauer: 10, vl_end_spannung: 3.45, vl_endleistung: 500, vl_abbruch: 3.7, vl_neuer_versuch: 3,
  vl_ankuendigen: 0, vl_voll_soc: 99.5, vl_kapazitaet: 12.8 };
const vollladen = (stufe, pruefzeit = "01:00:00", einst = {}, ent = {}) => optionen("vollladen", { vollladen_stufe: stufe,
  einstellungen: { vl_pruefzeit: pruefzeit, ...EINST, ...einst }, entitaeten: { vl_zelle_max: ZMAX, ...ent } });
// Prüfzeit: die nächste volle Minute in der Ortszeit von HA, mindestens 10 s Luft (plusMin Minuten später)
const pruefzeit = async (plusMin = 0) => vorlage(`{% set n = now() + timedelta(seconds=${60 * plusMin} + 120 - (1 if now().second < 50 else 0) * 60) %}{{ n.strftime('%H:%M') }}:00`);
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
const vorTagen = async (n) => Number(await vorlage(`{{ (as_timestamp(now()) - ${n} * 86400) | int }}`));
const helferWerte = async () => ({ ziel: await wert(ZIEL), leistung: await wert(LEISTUNG), dauer: await wert(DAUER), modus: await wert(MODUS),
  eingriff: await wert(EINGRIFF) });
const vlZeilen = (log) => log.filter((m) => /^(höchste Zelle|beendet: höchste Zelle|fällig)/.test(m));
const merker = async () => { try { return JSON.parse(await wert(MERKER)); } catch { return null; } };

async function ruhe(tage = 20) {  // alles zurück: Automatik, Ziel 80, 2000 W, 2 h, seit 20 Tagen nicht voll, Merker leer
  await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
  await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
  await svc("input_select", "select_option", { entity_id: SANFT, option: "Aus" });
  await svc("input_boolean", "turn_off", { entity_id: EINGRIFF });
  await svc("input_boolean", "turn_off", { entity_id: HALTEN });
  await svc("input_number", "set_value", { entity_id: TAGE, value: 14 });
  await svc("input_number", "set_value", { entity_id: ZIEL, value: 80 });
  await svc("input_number", "set_value", { entity_id: LEISTUNG, value: 2000 });
  await svc("input_number", "set_value", { entity_id: DAUER, value: 2 });
  await svc("input_text", "set_value", { entity_id: MERKER, value: "" });
  await svc("input_text", "set_value", { entity_id: WERTE, value: "" });
  await svc("input_datetime", "set_datetime", { entity_id: AUSSETZEN, timestamp: await vorTagen(30) });
  await svc("input_datetime", "set_datetime", { entity_id: ZULETZT, timestamp: await vorTagen(tage) });
  await zelle(3.35);
  await nachbau({ fehler: false, weg: false, modus: "auto", soc: 90 });
  await sleep(1500);
  await svc("nachbau_handy", "leeren");
}

// 1.x B-164 (Z-172): Das Laden endet nicht durch einen Benutzer (hier: Abbruchspannung), das BMS zeigt 97 % und erst 20 s später 100 %
async function bmsSpaeter() {
  await nachbau({ soc: 97 });
  await bis(async () => (await wert(MODUS)) === "Laden aus Netz" && (await wert(EINGRIFF)) === "on", 200000);
  await sleep(1500);
  await svc("nachbau_handy", "leeren");
  await zelle(3.72);
  const weg = await bis(async () => J(await helferWerte())
    === J({ ziel: "80.0", leistung: "2000.0", dauer: "2.0", modus: "Automatik", eingriff: "off" }), 120000);
  await sleep(20000);
  const davor = (await pushes()).length, zuletzt = Number((await zustand(ZULETZT)).attributes.timestamp);
  await nachbau({ soc: 100 });
  await bis(async () => (await pushes()).length > 0, 10000);
  await sleep(2000);
  const p = (await pushes()).map((x) => [x.title, x.message]);
  return { weg: !!weg, davor, gemerkt: Number((await zustand(ZULETZT)).attributes.timestamp) > zuletzt, p };
}

const ZURUECK = J({ ziel: "80.0", leistung: "2000.0", dauer: "2.0", modus: "Automatik", eingriff: "off" });

// Ein Benutzer stellt bei 97 % den Akku-Modus zurück: Das Ziel war noch nicht erreicht, also sofort „beendet ohne 100 %“
async function benutzerBeendet() {
  await nachbau({ soc: 97 });
  await bis(async () => (await wert(MODUS)) === "Laden aus Netz" && (await wert(EINGRIFF)) === "on", 200000);
  await sleep(1500);
  await svc("nachbau_handy", "leeren");
  const t = Date.now();
  await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
  const p = await bis(async () => { const x = await pushes(); return x.length ? x : null; }, 200000);
  return { sofort: Date.now() - t < 20000, weg: J(await helferWerte()) === ZURUECK, p: (p || []).map((x) => [x.title, x.message]) };
}

// Z-173: Die Steuerung von 2.0 lädt nach dem Ladestand des Wechselrichters bis 100 % und beendet; das BMS steht dann bei 97 %.
// danach: was es nach 20 s zeigt. Die Steuerung meldet ihr eigenes Ende auch, gezählt werden nur die Meldungen des Vollladens
const vomVollladen = async () => (await pushes()).filter((x) => x.title.startsWith("Akku – Vollladen"));
async function zweiSensoren(danach) {
  await sensor(BMS, 97, "%");
  await nachbau({ soc: 97 });
  await bis(async () => (await wert(MODUS)) === "Laden aus Netz" && (await wert(EINGRIFF)) === "on", 200000);
  await sleep(1500);
  await svc("nachbau_handy", "leeren");
  const zuletzt = Number((await zustand(ZULETZT)).attributes.timestamp);
  await nachbau({ soc: 100 });
  const weg = await bis(async () => J(await helferWerte()) === ZURUECK, 200000);
  const t = Date.now();
  await sleep(20000);
  const davor = (await vomVollladen()).length;
  await sensor(BMS, danach, "%");
  const p = await bis(async () => { const x = await vomVollladen(); return x.length ? x : null; }, 200000);
  await sleep(2000);
  return { weg: !!weg, davor, s: Math.round((Date.now() - t) / 1000), gemerkt: Number((await zustand(ZULETZT)).attributes.timestamp) > zuletzt,
    p: (p || []).map((x) => [x.title, x.message]) };
}

// sauber anfangen
await ha.fetchWithAuth("/api/config/automation/config/test_alte_vollladen", { method: "DELETE" });
await ha.fetchWithAuth("/api/config/automation/config/test_hand_vollladen", { method: "DELETE" });
await steuerung("aus");
await vollladen("aus");
await ruhe();

// ---- 1) Stufe „aus“: nichts läuft ----
let d = await diag();
check("Stufe aus: Vollladen läuft nicht", d && d.laeuft === false && d.stufe === "aus", J(d));

// ---- 2) Dialog „Vollladen“ ----
let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
check("Menü hat „Vollladen“", (f.menu_options || []).includes("vollladen"), J(f.menu_options));
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "vollladen" });
check("Dialog zeigt sich (alte: –)", f.type === "form" && f.description_placeholders?.alte_vl === "–", J(f.description_placeholders));
check("Dialog: Stufe aus mit Prüfzeit 03:30, 7,5 h", (await vollladen("aus", "03:30:00", { vl_hoechstdauer: 7.5 })).type === "create_entry");
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "vollladen" });
const vorgabe = (schema, name) => { for (const x of schema || []) { if (x.name === name) return x.default; const y = vorgabe(x.schema, name); if (y !== undefined) return y; } return undefined; };
check("Dialog: Prüfzeit 03:30:00 und 7,5 h gespeichert", vorgabe(f.data_schema, "vl_pruefzeit") === "03:30:00" && vorgabe(f.data_schema, "vl_hoechstdauer") === 7.5
  && vorgabe(f.data_schema, "vl_ladeleistung") === 1500, J({ z: vorgabe(f.data_schema, "vl_pruefzeit"), h: vorgabe(f.data_schema, "vl_hoechstdauer") }));

// ---- 3) Probelauf „Nur beobachten“: alles nur „würde“, die Helfer bleiben ----
let pz = await pruefzeit();
check("Dialog: Vollladen beobachten", (await vollladen("beobachten", pz)).type === "create_entry");
await sleep(1500);
d = await diag();
check("Beobachten: läuft, wirksam beobachten", d.laeuft && d.wirksam === "beobachten", J(d));
const t3 = await haJetzt();
const wuerde = (log) => log.filter((m) => m.startsWith("Nur beobachten – würde"));
await bis(async () => wuerde(await logbuch(t3)).some((m) => m.includes("würde melden")), 200000);
let log = await logbuch(t3);
const nm = async (id) => (await zustand(id)).attributes.friendly_name || id;
check("Probelauf: „würde Ziel auf 100“, Leistung 1500, Höchstdauer 10, Laden aus Netz, Meldung",
  [`würde ${await nm(ZIEL)} auf „100“`, `würde ${await nm(LEISTUNG)} auf „1500“`, `würde ${await nm(DAUER)} auf „10“`,
    `würde ${await nm(MODUS)} auf „Laden aus Netz“`, "würde melden: Akku – Vollladen: Der Akku war seit 20 Tagen nicht voll."]
    .every((x) => wuerde(log).some((m) => m.includes(x))), J(wuerde(log)));
check("Probelauf: Helfer unberührt, kein Push", J(await helferWerte()) === J({ ziel: "80.0", leistung: "2000.0", dauer: "2.0", modus: "Automatik", eingriff: "off" })
  && (await wert(MERKER)) === "" && (await pushes()).length === 0, J({ h: await helferWerte(), m: await wert(MERKER), p: await pushes() }));
{ // Prüfstand der Karte (Z-188): Der gedachte Start zählt einmal als „hätte“, obwohl der Merker „Eingriff“ aus bleibt
  const z = await karteZaehlt(ha, t3, [{ k: "full", mode: STUFE, on: EINGRIFF }]), soll = J({ full: { did: 0, would: 1, warn: 0 } });
  check("Karte im Probelauf: einmal „hätte“, kein Eingriff, nach Kennung", z.fragt && J(z.echt) === soll && J(z.nur) === soll, J(z));
}
await vollladen("aus");
await ruhe();

// ---- 4) Aktiv: ganzer Ablauf ----
pz = await pruefzeit();
check("Dialog: Vollladen aktiv", (await vollladen("aktiv", pz)).type === "create_entry");
await sleep(1500);
d = await diag();
check("Aktiv: wirksam aktiv", d.wirksam === "aktiv", J(d));
const t4 = await haJetzt();
const gestartet = await bis(async () => (await wert(MODUS)) === "Laden aus Netz" && (await wert(EINGRIFF)) === "on", 200000);
check("Start: Laden aus Netz, Eingriff an", gestartet !== null, J(await helferWerte()));
check("Start: Ziel 100, 1500 W, 10 h", J(await helferWerte()) === J({ ziel: "100.0", leistung: "1500.0", dauer: "10.0", modus: "Laden aus Netz", eingriff: "on" }),
  J(await helferWerte()));
let m = await merker();
check("Start: Merker {z: 80, p: 2000, d: 2, t, ps: 1500, ds: 10, r}", m && typeof m.r === "number" && m.z === 80 && m.p === 2000 && m.d === 2 && typeof m.t === "number" && m.ps === 1500 && m.ds === 10,
  await wert(MERKER));
const p4a = await pushes();
check("Push „Akku – Vollladen“: seit 20 Tagen, etwa 1.3 kWh, 1500 W, höchstens 10 h, Endleistung 500 W",
  p4a.length === 1 && p4a[0].title === "Akku – Vollladen" && p4a[0].message === "Der Akku war seit 20 Tagen nicht voll. Lädt jetzt aus dem Netz auf 100 % – "
  + "etwa 1.3 kWh, mit 1500 W, höchstens 10 h. Nur noch 500 W, sobald die Spannung der höchsten Zelle hoch steigt.", J(p4a));
await zelle(3.47);
// Gleich nach dem Start bis zu 2 Minuten: Eine Minute nach dem Beginn sieht 2.0 selbst nach und wartet dann noch eine (B-264), „zelle“ steht dahinter an
check("höchste Zelle 3.47 V: Leistung 500 W", (await bis(async () => (await wert(LEISTUNG)) === "500.0", 150000)) !== null, await wert(LEISTUNG));
await nachbau({ soc: 100 });
check("voll (2 min): Automatik, Werte zurück, Eingriff aus", (await bis(async () => J(await helferWerte())
  === J({ ziel: "80.0", leistung: "2000.0", dauer: "2.0", modus: "Automatik", eingriff: "off" }), 200000)) !== null, J(await helferWerte()));
await sleep(1500);
m = await merker();
check("Ende: Merker nur noch {t}", m && Object.keys(m).length === 1 && typeof m.t === "number", await wert(MERKER));
const zv = await zustand(ZULETZT);
check("Ende: „zuletzt voll“ jetzt", Math.abs(zv.attributes.timestamp - Date.now() / 1000) < 300, J(zv));
const p4 = await pushes();
check("Push „Akku – Vollladen beendet“: voll (100 %)", p4.length === 2 && p4[1].title === "Akku – Vollladen beendet"
  && p4[1].message === `Der Akku ist voll (${await wert(SOC)} %). Der Ladestand des BMS ist jetzt am genauesten. Ziel, Leistung und Höchstdauer der Akku-Steuerung sind wieder wie vorher.`,
  J(p4));
check("ohne Link: Pushes ohne Knöpfe (keine Zusatzdaten)", p4.every((x) => !x.data), J(p4.map((x) => x.data)));
const log4 = vlZeilen(await logbuch(t4));
check("Logbuch: „höchste Zelle 3.47 V – Ladeleistung auf 500 W gesenkt“", J(log4) === J(["höchste Zelle 3.47 V – Ladeleistung auf 500 W gesenkt"]), J(log4));
await ruhe();

// ---- 4b) 1.x B-155: „alle 1 Tag“ – nach eigener Ladung zählen die Tage ab deren Start ----
// Untergrenze des Helfers auf 1 wie mit dem Knopf „Ab 1 Tag erlauben“ der Karte 0.54.0 (nur min ändert sich)
const regTage = await ha.callWS({ type: "config/entity_registry/get", entity_id: TAGE });
const tageMin = async (min) => ha.callWS({ type: "input_number/update", input_number_id: regTage.unique_id,
  name: "akku_vollladen_tage", min, max: 60, step: 1, initial: 14 });
await tageMin(1);
check("Helfer „alle … Tage“ ab 1", (await bis(async () => (await zustand(TAGE))?.attributes?.min === 1, 10000)) !== null, J((await zustand(TAGE))?.attributes));
const pruefTs = async (pz) => Number(await vorlage(`{% set c = today_at('${pz.slice(0, 5)}') %}{{ as_timestamp(c if c > now() else c + timedelta(days=1)) | int }}`));
await svc("input_number", "set_value", { entity_id: TAGE, value: 1 });
pz = await pruefzeit();
let v4 = (await pruefTs(pz)) - 86400;  // gestern zur Prüfzeit gestartet, 3 h danach voll
await svc("input_text", "set_value", { entity_id: MERKER, value: J({ t: v4 }) });
await svc("input_datetime", "set_datetime", { entity_id: ZULETZT, timestamp: v4 + 10800 });
check("1 Tag: Dialog aktiv", (await vollladen("aktiv", pz)).type === "create_entry");
check("1 Tag nach eigener Ladung (voll 21 h her): startet", (await bis(async () => (await wert(MODUS)) === "Laden aus Netz"
  && (await wert(EINGRIFF)) === "on", 200000)) !== null, J(await helferWerte()));
const p4b = await pushes();
check("1 Tag: Push „seit 1 Tag nicht voll“", p4b.length === 1 && p4b[0].message.startsWith("Der Akku war seit 1 Tag nicht voll. Lädt jetzt"), J(p4b));
await nachbau({ soc: 100 });
check("1 Tag: voll, Werte zurück", (await bis(async () => J(await helferWerte())
  === J({ ziel: "80.0", leistung: "2000.0", dauer: "2.0", modus: "Automatik", eingriff: "off" }), 200000)) !== null, J(await helferWerte()));
await ruhe();

// ---- 4c) 1.x B-155: Fehlversuch gestern → Sperre „neuer Versuch“ greift, Logbuch „seit 1 Tag“ ----
await svc("input_number", "set_value", { entity_id: TAGE, value: 1 });
pz = await pruefzeit();
v4 = (await pruefTs(pz)) - 86400;  // gestern zur Prüfzeit gestartet, nicht voll geworden (voll zuletzt 2 h davor)
await svc("input_text", "set_value", { entity_id: MERKER, value: J({ t: v4 }) });
await svc("input_datetime", "set_datetime", { entity_id: ZULETZT, timestamp: v4 - 7200 });
const t4c = await haJetzt();
await vollladen("aktiv", pz);
const SPERRE = "fällig (seit 1 Tag nicht voll), heute nicht gestartet: letzter Versuch vor weniger als 3 Tagen";
check("Fehlversuch gestern: Logbuch „seit 1 Tag … weniger als 3 Tagen“", (await bis(async () => (await logbuch(t4c)).includes(SPERRE), 200000)) !== null,
  J(vlZeilen(await logbuch(t4c))));
check("Fehlversuch gestern: nicht gestartet, kein Push", (await wert(MODUS)) === "Automatik" && (await wert(EINGRIFF)) === "off"
  && (await pushes()).length === 0, J(await helferWerte()));
await ruhe();
await tageMin(7);

// ---- 4d) 1.x B-189: Laden & Halten endet erst kurz nach der Prüfzeit → wartet, startet 6 s danach, Versuch ab der Prüfzeit ----
await svc("input_boolean", "turn_on", { entity_id: HALTEN });
pz = await pruefzeit();
const p4d = await pruefTs(pz);
const t4d = await haJetzt();
check("Halten läuft: Dialog aktiv", (await vollladen("aktiv", pz)).type === "create_entry");
await sleep(Math.max(0, p4d * 1000 - Date.now()) + 15000);
check("Halten läuft 15 s nach der Prüfzeit noch: nicht gestartet, noch keine Zeile", (await wert(MODUS)) === "Automatik"
  && (await wert(EINGRIFF)) === "off" && vlZeilen(await logbuch(t4d)).length === 0, J({ ...(await helferWerte()), log: vlZeilen(await logbuch(t4d)) }));
const aus4d = Date.now();
await svc("input_boolean", "turn_off", { entity_id: HALTEN });
check("Halten aus: startet", (await bis(async () => (await wert(MODUS)) === "Laden aus Netz" && (await wert(EINGRIFF)) === "on", 60000)) !== null,
  J(await helferWerte()));
check("Halten aus: startet frühestens 6 s danach", Date.now() - aus4d >= 5900, `${Date.now() - aus4d} ms`);
m = await merker();
check("Halten aus: Versuch zählt ab der Prüfzeit", m && m.t >= p4d && m.t <= p4d + 5, J({ t: m?.t, pruefzeit: p4d }));
await nachbau({ soc: 100 });
check("nach dem Warten: voll, Werte zurück", (await bis(async () => J(await helferWerte())
  === J({ ziel: "80.0", leistung: "2000.0", dauer: "2.0", modus: "Automatik", eingriff: "off" }), 200000)) !== null, J(await helferWerte()));
await ruhe();

// ---- 5) Stufen-Helfer „Nur erinnern“: nur ein Push ----
await svc("input_select", "select_option", { entity_id: STUFE, option: "Nur erinnern" });
pz = await pruefzeit();
await vollladen("aktiv", pz);
const p5 = await bis(async () => { const p = await pushes(); return p.length ? p : null; }, 200000);
check("Nur erinnern: Push „bitte einmal voll laden“", p5 && p5.length === 1 && p5[0].title === "Akku – bitte einmal voll laden"
  && p5[0].message.startsWith("Der Akku war seit 20 Tagen nicht voll (eingestellt: alle 14 Tage)."), J(p5));
check("Nur erinnern: Helfer unberührt", J(await helferWerte()) === J({ ziel: "80.0", leistung: "2000.0", dauer: "2.0", modus: "Automatik", eingriff: "off" }),
  J(await helferWerte()));
await ruhe();

// ---- 6) Vorankündigung 3 h vor der Prüfzeit, mit Link und Knöpfen (Baustein 5) ----
const ichId = (await ha.callWS({ type: "auth/current_user" })).id;
const ICH = (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id.startsWith("person.") && s.attributes?.user_id === ichId)?.entity_id;
check("Knöpfe aktiv für die eigene Person, Link /lovelace/akku#steuerung", !!ICH && (await optionen("knoepfe", { knoepfe_stufe: "aktiv",
  kn_personen: [ICH], kn_link: "/lovelace/akku#steuerung" })).type === "create_entry", String(ICH));
pz = await pruefzeit(180);
await vollladen("aktiv", pz, { vl_ankuendigen: 3 });
const p6 = await bis(async () => { const p = await pushes(); return p.length ? p : null; }, 200000);
check("Vorankündigung: Push „Vollladen um …“", p6 && p6.length === 1 && p6[0].title === `Akku – Vollladen um ${pz.slice(0, 5)}`
  && p6[0].message.includes(`Um ${pz.slice(0, 5)} lädt er aus dem Netz auf 100 % – etwa 1.3 kWh.`), J(p6));
check("Vorankündigung: Helfer unberührt", (await wert(MODUS)) === "Automatik" && (await wert(EINGRIFF)) === "off");
const k6 = p6?.[0]?.data || {};
const a6 = String(k6.actions?.[0]?.action || "");
const ts6 = Number(a6.replace("AKKU_VOLL_AUSSETZEN_", ""));
const uhr6 = /^AKKU_VOLL_AUSSETZEN_[0-9]+$/.test(a6) ? await vorlage(`{{ ${ts6} | timestamp_custom('%H:%M') }}`) : "";
const URL6 = "/lovelace/akku?aks=full#steuerung";
check("Vorankündigung: Knöpfe „Heute nicht“ (Prüfzeit) und „In der Steuerung ansehen“, Link zum Tippen", k6.actions?.length === 2
  && k6.actions[0].title === "Heute nicht" && uhr6 === pz.slice(0, 5) && J(k6.actions[1]) === J({ action: "URI", title: "In der Steuerung ansehen", uri: URL6 })
  && k6.url === URL6 && k6.clickAction === URL6, J(k6));
const t6 = await haJetzt();
await ha.callWS({ type: "fire_event", event_type: "mobile_app_notification_action", event_data: { action: a6 } });
check("Knopf „Heute nicht“ gedrückt: Prüfzeit + 1 min ausgesetzt", (await bis(async () => Number((await zustand(AUSSETZEN))?.attributes?.timestamp)
  === ts6 + 60, 10000)) !== null, J((await zustand(AUSSETZEN))?.attributes));
check("Knopf „Heute nicht“: Logbuch", (await bis(async () => (await logbuch(t6)).includes(`Vollladen um ${pz.slice(0, 5)} ausgesetzt (Knopf „Heute nicht“ in der Meldung)`), 10000)) !== null,
  J(await logbuch(t6)));
check("Knöpfe aus, Link leer", (await optionen("knoepfe", { knoepfe_stufe: "aus", kn_personen: [], kn_link: "" })).type === "create_entry");
await ruhe();

// ---- 7) 2.0 beim Laden ausgeschaltet: Hinweis „niemand beendet es“; wieder „Aktiv“ beendet beim Start ----
pz = await pruefzeit();
await vollladen("aktiv", pz);
await bis(async () => (await wert(MODUS)) === "Laden aus Netz" && (await wert(EINGRIFF)) === "on", 200000);
await sleep(2000);
await vollladen("aus");
await sleep(3000);
await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });  // hier endet „Laden aus Netz“ von außen
await sleep(3000);
check("2.0 aus: Werte bleiben verstellt", (await wert(ZIEL)) === "100.0" && (await wert(EINGRIFF)) === "on", J(await helferWerte()));
const i7 = await bis(async () => issue("vollladen_haengt"), 120000);
check("Hinweis „Vollladen: niemand beendet es“", !!i7, J((await diagAlle()).hinweise));
await svc("nachbau_handy", "leeren");
await vollladen("aktiv");
check("wieder aktiv: beim Start beendet, Werte zurück", (await bis(async () => J(await helferWerte())
  === J({ ziel: "80.0", leistung: "2000.0", dauer: "2.0", modus: "Automatik", eingriff: "off" }), 20000)) !== null, J(await helferWerte()));
const p7 = await pushes();
check("wieder aktiv: Push „beendet ohne 100 %“", p7.length === 1
  && p7[0].message.startsWith(`Beendet ohne 100 % (Ladestand ${await wert(SOC)} %, höchste Zelle 3.35 V). Neuer Versuch frühestens in 3 Tagen.`),
  J(p7));
check("wieder aktiv: Hinweis weg", (await bis(async () => !(await issue("vollladen_haengt")), 60000)) !== null);
await ruhe();

// ---- 7b) Das BMS zeigt 100 % erst nach dem Ende ----
await vollladen("aktiv", await pruefzeit());
const b7 = await bmsSpaeter();
check("BMS später voll: Werte gleich zurück, noch keine Meldung", b7.weg && b7.davor === 0, J(b7));
check("… danach eine Meldung „voll“, „zuletzt voll“ gemerkt", b7.gemerkt && b7.p.length === 1 && b7.p[0][1].startsWith("Der Akku ist voll (100"), J(b7.p));
await ruhe();

// ---- 7c) Ein Benutzer beendet bei 97 % ----
await vollladen("aktiv", await pruefzeit());
const c7 = await benutzerBeendet();
check("Benutzer beendet bei 97 %: sofort die Meldung „ohne 100 %“, Werte zurück", c7.sofort && c7.weg && c7.p.length === 1
  && c7.p[0][1].startsWith("Beendet ohne 100 % (Ladestand 97"), J(c7));
await ruhe();

// ---- 7e) Unterbrochen, während die Meldung auf das BMS wartet (1.x B-229, Z-174) ----
async function endetBei97() {  // wie bmsSpaeter: Abbruchspannung bei 97 %, danach wartet nur noch die Meldung
  await vollladen("aktiv", await pruefzeit());
  await nachbau({ soc: 97 });
  await bis(async () => (await wert(MODUS)) === "Laden aus Netz" && (await wert(EINGRIFF)) === "on", 200000);
  await sleep(1500);
  await svc("nachbau_handy", "leeren");
  await zelle(3.72);
  const weg = await bis(async () => J(await helferWerte()) === ZURUECK, 120000);
  await zelle(3.4);
  await sleep(5000);
  return { weg: !!weg, merker: await merker(), davor: (await pushes()).length };
}
const wartet = (x) => x.weg && x.davor === 0 && x.merker?.s === 97 && x.merker?.c === "3.72 V" && x.merker?.w > 0;
const zuletztVoll = async () => Number((await zustand(ZULETZT)).attributes.timestamp);
let e0 = await endetBei97();
check("Ende bei 97 %: aufgeräumt, der Merker nennt Zeit, Ladestand und höchste Zelle vom Ende", wartet(e0), J(e0));
let zvE = await zuletztVoll(), tE = Date.now();
await ha.fetchWithAuth(`/api/config/config_entries/entry/${eintrag.entry_id}/reload`, { method: "POST" });
await nachbau({ soc: 96 });
let pE = await bis(async () => { const x = await pushes(); return x.length ? x : null; }, 260000);
await sleep(2000);
check("2.0 neu geladen, BMS wird nicht voll: nach 3 Minuten eine Meldung mit den Werten vom Ende", (await pushes()).length === 1
  && /^Beendet bei 97(\.0)? % \(höchste Zelle 3\.72 V\)\. Ob das BMS danach noch 100 % gemeldet hat, ist nicht bekannt/.test(pE[0].message)
  && Date.now() - tE > 150000 && J(await helferWerte()) === ZURUECK && (await zuletztVoll()) === zvE && J(Object.keys(await merker())) === J(["t"]),
  J({ pE, s: Math.round((Date.now() - tE) / 1000), m: await merker() }));
await ruhe();
e0 = await endetBei97();
zvE = await zuletztVoll();
ha.close(); execFileSync("docker", ["restart", "-t", "30", CONTAINER]); ha = await verbinden();
await zelle(3.4);
await bis(async () => (await diag())?.laeuft, 60000);
check("Home Assistant neu gestartet: Der Merker steht noch da, keine Meldung", wartet(e0) && (await merker())?.w === e0.merker.w
  && (await pushes()).length === 0, J({ e0, m: await merker(), p: await pushes() }));
await nachbau({ soc: 100 });
pE = await bis(async () => { const x = await pushes(); return x.length ? x : null; }, 200000);
await sleep(2000);
check("… das BMS zeigt 100 %: eine Meldung „voll“, „zuletzt voll“ gemerkt", (await pushes()).length === 1 && pE[0].message.startsWith("Der Akku ist voll (100")
  && (await zuletztVoll()) > zvE && J(Object.keys(await merker())) === J(["t"]), J({ pE, m: await merker() }));
await ruhe();
e0 = await endetBei97();
const RS = (await ha.callWS({ type: "config/entity_registry/list" })).find((x) => x.platform === NEU && x.unique_id.endsWith("_zuruecksetzen"))?.entity_id;
tE = Date.now();
await svc("button", "press", { entity_id: RS });
const rsEnde = await bis(async () => { const a = (await zustand(RS))?.attributes; return a && a.phase !== "laeuft" && a.phase !== "bereit" ? a : null; }, 200000);
const rsS = Math.round((Date.now() - tE) / 1000);
check("„Alles zurücksetzen“ wartet nicht auf die Meldung", wartet(e0) && rsEnde?.phase === "fertig" && rsS < 100 && (await pushes()).length === 0,
  J({ e0, rsEnde, rsS, p: await pushes() }));
pE = await bis(async () => { const x = await pushes(); return x.length ? x : null; }, 200000);
check("… sie kommt danach trotzdem", pE?.length === 1 && /^Beendet ohne 100 % \(Ladestand 97(\.0)? %, höchste Zelle 3\.72 V\)/.test(pE[0].message), J(pE));
await ruhe();

// ---- 7d) Eigener Ladestand des BMS, die Steuerung von 2.0 lädt nach dem des Wechselrichters (Z-173) ----
const socFeld = async () => {
  const x = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  const y = await ha.api(`/api/config/config_entries/options/flow/${x.flow_id}`, { next_step_id: "vollladen" });
  const finde = (schema) => { for (const z of schema || []) { if (z.name === "vl_soc") return z.description?.suggested_value; const w = finde(z.schema); if (w) return w; } return undefined; };
  return finde(y.data_schema);
};
check("Dialog: ohne eigenen Ladestand steht dort der der Steuerung", (await socFeld()) === SOC, String(await socFeld()));
await steuerung("aktiv");
await sensor(BMS, 97, "%");
await vollladen("aktiv", await pruefzeit(), {}, { vl_soc: BMS });
check("Dialog: eigener Ladestand gespeichert", (await socFeld()) === BMS, String(await socFeld()));
const d7 = await zweiSensoren(100);
check("BMS 20 s nach dem Wechselrichter voll: Werte gleich zurück, noch keine Meldung", d7.weg && d7.davor === 0, J(d7));
check("… danach eine Meldung „voll“ mit den 100 % des BMS, „zuletzt voll“ gemerkt", d7.gemerkt && d7.p.length === 1
  && d7.p[0][1].startsWith("Der Akku ist voll (100"), J(d7.p));
await ruhe();
await sensor(BMS, 97, "%");
await vollladen("aktiv", await pruefzeit(), {}, { vl_soc: BMS });
const e7 = await zweiSensoren(98);
check("BMS bleibt bei 98 %: nach 3 Minuten „beendet ohne 100 %“, „zuletzt voll“ unverändert", e7.weg && e7.davor === 0 && !e7.gemerkt && e7.p.length === 1
  && e7.p[0][1].startsWith("Beendet ohne 100 % (Ladestand 98") && e7.s >= 150 && e7.s <= 215, J(e7));
await steuerung("aus");
await vollladen("aktiv", "01:00:00", {}, { vl_soc: SOC });
check("Dialog: wieder der der Steuerung", (await socFeld()) === SOC, String(await socFeld()));
await ruhe();

// ---- 8) Handgeschriebener alter Wächter an: 2.0 beobachtet, Hinweis unter „Reparaturen“ ----
check("handgeschriebener Wächter angelegt", (await automation("test_hand_vollladen", { alias: "Test Hand Vollladen",
  triggers: [{ trigger: "state", entity_id: SOC }], conditions: [{ condition: "template", value_template: "{{ false }}" }],
  actions: [{ action: "input_text.set_value", target: { entity_id: MERKER }, data: { value: "" } }] })) === 200);
const HAND = "automation.test_hand_vollladen";
check("handgeschriebener an", (await automationAn(HAND, "test_hand_vollladen")) !== null, J(await zustand(HAND)));
check("handgeschriebener an: 2.0 wirksam beobachten", (await bis(async () => { const x = await diag(); return x.wirksam === "beobachten" && x.alte_an === 1; }, 10000)) !== null,
  J(await diag()));
const i8 = await bis(async () => issue("vollladen_doppelt"), 200000);
check("Hinweis „Vollladen läuft noch“", !!i8, J((await diagAlle()).hinweise));
check("Hinweis nennt den handgeschriebenen", ((await issue("vollladen_doppelt"))?.translation_placeholders?.vollladen_links || "").includes(HAND));
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "vollladen" });
check("Dialog nennt ihn („Gerade an“)", (f.description_placeholders?.alte_vl || "").includes(HAND), J(f.description_placeholders));
await svc("automation", "turn_off", { entity_id: HAND });
check("handgeschriebener aus: Hinweis weg", (await bis(async () => !(await issue("vollladen_doppelt")), 30000)) !== null);
check("handgeschriebener aus: wirksam aktiv", (await diag()).wirksam === "aktiv", J(await diag()));
await ha.fetchWithAuth("/api/config/automation/config/test_hand_vollladen", { method: "DELETE" });

// ---- 9) Derselbe Ablauf wie 4) mit dem Blueprint von 1.x: gleiche Helferwerte, gleiches Logbuch, gleiche Pushes ----
await vollladen("aus");
await ruhe();
fs.mkdirSync(BP, { recursive: true });
fs.writeFileSync(path.join(BP, "fronius_akku_vollladen.yaml"), bp1x("fronius_akku_vollladen.yaml"));
await svc("automation", "reload");
pz = await pruefzeit();
const EIN = { stage_entity: STUFE, days_entity: TAGE, last_entity: ZULETZT, marker_entity: EINGRIFF, memo_entity: MERKER, mode_entity: MODUS,
  target_entity: ZIEL, power_entity: LEISTUNG, duration_entity: DAUER, gentle_entity: SANFT, hold_entity: HALTEN, values_entity: WERTE,
  skip_entity: AUSSETZEN, soc_entity: SOC, cell_max_entity: ZMAX, full_soc: 99.5, capacity_kwh: 12.8, check_time: pz, charge_power: 1500,
  taper_voltage: 3.45, taper_power: 500, cutoff_voltage: 3.7, max_hours: 10, retry_days: 3, announce_hours: 0, dashboard_url: "",
  notify_actions: [{ action: "notify.mobile_app_testhandy", data: { title: "{{ title }}", message: "{{ message }}" } }] };
check("alter Wächter angelegt", (await automation("test_alte_vollladen", { alias: "Test alte Vollladen",
  use_blueprint: { path: "test/fronius_akku_vollladen.yaml", input: EIN } })) === 200);
const ALT = "automation.test_alte_vollladen";
check("alter Wächter an", (await automationAn(ALT, "test_alte_vollladen")) !== null, J(await zustand(ALT)));
const t9 = await haJetzt();
await bis(async () => (await wert(MODUS)) === "Laden aus Netz" && (await wert(EINGRIFF)) === "on", 200000);
const h9 = await helferWerte();
const m9 = await merker();
await zelle(3.47);
await bis(async () => (await wert(LEISTUNG)) === "500.0", 150000);
await nachbau({ soc: 100 });
await bis(async () => J(await helferWerte()) === J({ ziel: "80.0", leistung: "2000.0", dauer: "2.0", modus: "Automatik", eingriff: "off" }), 200000);
await sleep(1500);
check("1.x: gleiche Helferwerte beim Start wie 2.0", J(h9) === J({ ziel: "100.0", leistung: "1500.0", dauer: "10.0", modus: "Laden aus Netz", eingriff: "on" }), J(h9));
check("1.x: gleicher Merker beim Start wie 2.0", m9 && J(Object.keys(m9)) === J(["z", "p", "d", "t", "ps", "ds", "r"]) && m9.z === 80 && m9.ps === 1500 && m9.ds === 10, J(m9));
check("1.x: gleiches Ende (Merker nur {t})", J(Object.keys((await merker()) || {})) === J(["t"]), await wert(MERKER));
check("1.x: gleiches Logbuch wie 2.0", J(vlZeilen(await logbuch(t9))) === J(log4), J({ bp: vlZeilen(await logbuch(t9)), neu: log4 }));
check("1.x: gleiche Pushes wie 2.0", J((await pushes()).map((x) => [x.title, x.message])) === J(p4.map((x) => [x.title, x.message])),
  J({ bp: await pushes(), neu: p4 }));
await svc("automation", "turn_off", { entity_id: ALT });
await ruhe();
await automation("test_alte_vollladen", { alias: "Test alte Vollladen",
  use_blueprint: { path: "test/fronius_akku_vollladen.yaml", input: { ...EIN, check_time: await pruefzeit() } } });
await automationAn(ALT, "test_alte_vollladen");
const b9 = await bmsSpaeter();
check("1.x: BMS später voll, gleich wie 2.0", J(b9) === J(b7), J({ bp: b9, neu: b7 }));
await svc("automation", "turn_off", { entity_id: ALT });
await ruhe();
await automation("test_alte_vollladen", { alias: "Test alte Vollladen",
  use_blueprint: { path: "test/fronius_akku_vollladen.yaml", input: { ...EIN, check_time: await pruefzeit() } } });
await automationAn(ALT, "test_alte_vollladen");
const c9 = await benutzerBeendet();
check("1.x: Benutzer beendet, gleich wie 2.0", J(c9) === J(c7), J({ bp: c9, neu: c7 }));
await svc("automation", "turn_off", { entity_id: ALT });
await ruhe();

// ---- aufräumen ----
await ha.fetchWithAuth("/api/config/automation/config/test_alte_vollladen", { method: "DELETE" });
fs.rmSync(path.join(BP, "fronius_akku_vollladen.yaml"), { force: true });
await svc("automation", "reload");
await vollladen("aus");
ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
