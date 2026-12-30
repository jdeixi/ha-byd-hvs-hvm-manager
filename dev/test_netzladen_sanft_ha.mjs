// Baustein 3 im Wegwerf-HA (Z-034): „Sanftes Netzladen“ der Integration mit den Helfern von 1.x und der Akku-Steuerung von 2.0.
//   sh dev/wegwerf_ha.sh <Ordner> start mit-alt ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_netzladen_sanft_ha.mjs <Ordner>
// Prüft: Stufe aus tut nichts, Dialog „Sanftes Netzladen“ (Werte gespeichert), Probelauf „Nur beobachten“ (alles nur „würde“,
// Wechselrichter und Merker bleiben), ganzer Ablauf aktiv (Stufe 1 → 1200 W, Stufe 2 → 600 W, Akku-Steuerung schreibt
// 2500 W → wieder 600 W, Stufen-Helfer „Nur beobachten“ → Leistung der Steuerung zurück, wieder „Aktiv“ → 600 W, Ende der
// Ladung → Merker leer), handgeschriebene alte Automation an (nur beobachten, Hinweis). Zum Schluss derselbe Ablauf mit dem
// Blueprint von 1.x: gleiche Schreibvorgänge am Wechselrichter, gleiches Logbuch, gleicher Merker wie 2.0. Die Akku-Steuerung
// von 2.0 ist dabei aktiv (sie stellt den Wechselrichter um und schreibt ihre Leistung). Dauert etwa 10 Minuten.
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { haTest, karteZaehlt } from "./ha_test.mjs";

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
const nachbau = (d) => svc("fronius_modbus", "nachbau_setzen", d);
const logbuch = async (seit) => (await ha.callWS({ type: "logbook/get_events", start_time: seit })).map((e) => e.message || "");
const vorlage = async (t) => (await (await ha.fetchWithAuth("/api/template", { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ template: t }) })).text()).trim();
const haJetzt = () => vorlage("{{ utcnow().isoformat() }}");
const schreiben = async () => ((await zustand("sensor.nachbau_wr_schreiben"))?.attributes?.liste || []).map(([was, w]) => `${was}=${w}`);

const SM = "select.nachbau_wr_speicher_steuermodus", NL = "number.nachbau_wr_netz_ladeleistung";
const NE = "number.nachbau_wr_netz_entladeleistung", SOC = "sensor.nachbau_wr_ladestand";
const MODUS = "input_select.akku_modus", ZIEL = "input_number.akku_ziel_ladestand", LEISTUNG = "input_number.akku_ladeleistung";
const DAUER = "input_number.akku_hochstdauer", ENDE = "input_datetime.akku_steuerung_ende";
const STUFE = "input_select.akku_netzladen_sanft", MERKER = "input_text.akku_netzladen_sanft_merker", WERTE = "input_text.akku_netzladen_sanft_werte";
const ZMAX = "sensor.test_zelle_max", ZNR = "sensor.test_zelle_nr", ZJM = "sensor.test_zellen_je_modul";

// ---- Vorbereitung: 1.x aus, Eintrag, Helfer wie in 1.x ----
for (const alt of await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_logger" })) {
  if (!alt.disabled_by) await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
}
const eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);
const diagAlle = async () => (await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${eintrag.entry_id}`)).json()).data;
const diag = async () => (await diagAlle()).sanft;

const HELFER = [  // wie fronius-gen24/akku_steuerung_helfer.yaml von 1.x
  ["input_select", { name: "akku_modus", options: ["Automatik", "Laden aus Netz", "Entladen"] }],
  ["input_select", { name: "akku_netzladen_sanft", options: ["Aus", "Nur beobachten", "Aktiv"] }],
  ["input_number", { name: "akku_ladeleistung", min: 500, max: 12800, step: 100 }],
  ["input_number", { name: "akku_ziel_ladestand", min: 10, max: 100, step: 5 }],
  ["input_number", { name: "akku_hochstdauer", min: 0.5, max: 12, step: 0.5 }],
  ["input_datetime", { name: "akku_steuerung_ende", has_date: true, has_time: true }],
  ["input_text", { name: "akku_netzladen_sanft_merker", max: 100 }],
  ["input_text", { name: "akku_netzladen_sanft_werte", max: 120 }],
];
for (const [dom, cfg] of HELFER) {
  if (!(await zustand(`${dom}.${cfg.name}`))) await ha.callWS({ type: `${dom}/create`, ...cfg });
}
check("Helfer wie in 1.x da", (await bis(async () => (await zustand(STUFE)) && (await zustand(MERKER)) && (await zustand(WERTE))
  && (await zustand(ENDE)), 10000)) !== null);
const sensor = (id, v, unit) => ha.fetchWithAuth(`/api/states/${id}`, { method: "POST", headers: { "Content-Type": "application/json" },
  body: J({ state: String(v), attributes: unit ? { unit_of_measurement: unit } : {} }) });
const zelle = (v) => sensor(ZMAX, v.toFixed(3), "V");
await sensor(ZNR, 40);
await sensor(ZJM, 32);

async function optionen(schritt, eingabe) {
  let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: schritt });
  if (f.type !== "form") return f;
  return ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, eingabe);
}
const WR = { st_steuermodus: SM, st_netz_laden: NL, st_netz_entladen: NE, st_soc: SOC };
const steuerung = (stufe) => optionen("steuerung", { steuerung_stufe: stufe, steuerung_ziel: "mobile_app_testhandy", wechselrichter: WR, helfer: {},
  erweitert: { st_opt_auto: "auto", st_opt_laden: "charge_from_grid", st_opt_entladen: "discharge_to_grid", st_opt_sperren: "block_discharging" } });
const EINST = { ns_stufe1_spannung: 3.4, ns_stufe1_leistung: 1200, ns_stufe2_spannung: 3.41, ns_stufe2_leistung: 600, ns_hinweis: 45 };
const sanft = (stufe, einst = {}) => optionen("netzladen_sanft", { sanft_stufe: stufe, einstellungen: { ...EINST, ...einst },
  entitaeten: { ns_zelle_max: ZMAX, ns_zelle_nr: ZNR, ns_zellen: ZJM } });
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
const nsZeilen = (log) => log.filter((m) => /^(senkt|würde senken|Stufe erreicht|Netz-Ladeleistung|Stufe „)/.test(m));
const nl = async () => Number(await wert(NL));

async function ruhe() {  // keine Ladung, Stufen-Helfer „Aktiv“, Merker leer, 2000 W, Ziel 100, 2 h, Zelle 3.35 V
  await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
  await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
  await svc("input_number", "set_value", { entity_id: ZIEL, value: 100 });
  await svc("input_number", "set_value", { entity_id: LEISTUNG, value: 2000 });
  await svc("input_number", "set_value", { entity_id: DAUER, value: 2 });
  await svc("input_text", "set_value", { entity_id: WERTE, value: "" });
  await zelle(3.35);
  await nachbau({ fehler: false, weg: false, soc: 50 });
  await bis(async () => (await wert(SM)) === "auto", 30000);
  await sleep(1500);
  await svc("input_text", "set_value", { entity_id: MERKER, value: "" });
  await nachbau({ liste_leeren: true });
}
async function laden() {  // „Laden aus Netz“ über die Akku-Steuerung von 2.0: Steuermodus und 2000 W
  await svc("input_select", "select_option", { entity_id: MODUS, option: "Laden aus Netz" });
  return bis(async () => (await wert(SM)) === "charge_from_grid" && (await nl()) === 2000, 60000);
}

// sauber anfangen
await ha.fetchWithAuth("/api/config/automation/config/test_alte_sanft", { method: "DELETE" });
await ha.fetchWithAuth("/api/config/automation/config/test_hand_sanft", { method: "DELETE" });
check("Akku-Steuerung von 2.0 aktiv", (await steuerung("aktiv")).type === "create_entry");
await sanft("aus");
await ruhe();

// ---- 1) Stufe „aus“: nichts läuft, die Leistung bleibt ----
let d = await diag();
check("Stufe aus: Sanftes Netzladen läuft nicht", d && d.laeuft === false && d.stufe === "aus", J(d));
check("Laden aus Netz über die Steuerung: charge_from_grid, 2000 W", (await laden()) !== null, J({ sm: await wert(SM), nl: await wert(NL) }));
await zelle(3.42);
await sleep(40000);
check("Stufe aus: nach 40 s über 3.41 V weiter 2000 W, Merker leer", (await nl()) === 2000 && (await wert(MERKER)) === "",
  J({ nl: await wert(NL), m: await wert(MERKER) }));
await ruhe();

// ---- 2) Dialog „Sanftes Netzladen“ ----
let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
check("Menü hat „Sanftes Netzladen“", (f.menu_options || []).includes("netzladen_sanft"), J(f.menu_options));
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "netzladen_sanft" });
check("Dialog zeigt sich (alte: –)", f.type === "form" && f.description_placeholders?.alte_ns === "–", J(f.description_placeholders));
check("Dialog: Stufe aus mit Stufe 1 bei 1300 W, Hinweis 30 min", (await sanft("aus", { ns_stufe1_leistung: 1300, ns_hinweis: 30 })).type === "create_entry");
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "netzladen_sanft" });
const vorgabe = (schema, name) => { for (const x of schema || []) { if (x.name === name) return x.default; const y = vorgabe(x.schema, name); if (y !== undefined) return y; } return undefined; };
check("Dialog: 1300 W und 30 min gespeichert, Stufe 2 unverändert", vorgabe(f.data_schema, "ns_stufe1_leistung") === 1300
  && vorgabe(f.data_schema, "ns_hinweis") === 30 && vorgabe(f.data_schema, "ns_stufe2_spannung") === 3.41,
  J({ p1: vorgabe(f.data_schema, "ns_stufe1_leistung"), h: vorgabe(f.data_schema, "ns_hinweis"), u2: vorgabe(f.data_schema, "ns_stufe2_spannung") }));
await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { sanft_stufe: "aus", einstellungen: EINST, entitaeten: { ns_zelle_max: ZMAX } });

// ---- 3) Probelauf „Nur beobachten“: alles nur „würde“, Wechselrichter und Merker bleiben ----
check("Dialog: Sanftes Netzladen beobachten", (await sanft("beobachten")).type === "create_entry");
await sleep(1500);
d = await diag();
check("Beobachten: läuft, wirksam beobachten", d.laeuft && d.wirksam === "beobachten", J(d));
await laden();
const t3 = await haJetzt();
await zelle(3.40);
const wuerde = (log) => log.filter((m) => m.startsWith("Nur beobachten – würde"));
const nm = async (id) => (await zustand(id)).attributes.friendly_name || id;
const nNL = await nm(NL), nMERKER = await nm(MERKER);
check("Probelauf Stufe 1: „würde Netz-Ladeleistung auf 1200.0“ und Merker {s: 1}",
  (await bis(async () => { const w = wuerde(await logbuch(t3)); return w.some((m) => m.includes(`würde ${nNL} auf „1200.0“`))
    && w.some((m) => m.includes(`würde ${nMERKER} auf „{"s":1,"p":1200,`)); }, 70000)) !== null, J(wuerde(await logbuch(t3))));
await zelle(3.41);
check("Probelauf Stufe 2: „würde … auf 600.0“",
  (await bis(async () => wuerde(await logbuch(t3)).some((m) => m.includes(`würde ${nNL} auf „600.0“`)), 70000)) !== null,
  J(wuerde(await logbuch(t3))));
const log3 = nsZeilen(await logbuch(t3));
check("Probelauf: Logbuch wie aktiv (2000 → 1200, 1200 → 600), mit Zusatz", J(log3) === J([
  "senkt Netz-Ladeleistung 2000 → 1200 W (Stufe 1) · höchste Zelle M2.8 3.400 V (nur beobachtet)",
  "senkt Netz-Ladeleistung 1200 → 600 W (Stufe 2) · höchste Zelle M2.8 3.410 V (nur beobachtet)"]), J(log3));
check("Probelauf: Wechselrichter und Merker unberührt", (await nl()) === 2000 && (await wert(MERKER)) === ""
  && J(await schreiben()) === J(["steuermodus=charge_from_grid", "netz_ladeleistung=2000"]),
  J({ nl: await wert(NL), m: await wert(MERKER), w: await schreiben() }));
{ // Prüfstand der Karte: zwei Stufen beobachtet = zweimal „hätte“, auch ohne den Wortlaut (die Zeilen „würde … stellen“ zählen nicht)
  const z = await karteZaehlt(ha, t3, [{ k: "gr", mode: STUFE }]), soll = J({ gr: { did: 0, would: 2, warn: 0 } });
  check("Karte im Probelauf: zweimal „hätte“, kein Eingriff, nach Kennung", z.fragt && J(z.echt) === soll && J(z.nur) === soll, J(z));
}
await sanft("aus");
await ruhe();

// ---- 4) Aktiv: ganzer Ablauf ----
check("Dialog: Sanftes Netzladen aktiv", (await sanft("aktiv")).type === "create_entry");
await sleep(1500);
d = await diag();
check("Aktiv: wirksam aktiv", d.wirksam === "aktiv", J(d));
const t4 = await haJetzt();
async function ablauf() {  // derselbe Ablauf für 2.0 und 1.x; gibt die Zwischenstände zurück
  const s = {};
  s.geladen = (await laden()) !== null;
  await zelle(3.40);
  s.stufe1 = (await bis(async () => (await nl()) === 1200, 70000)) !== null;
  s.m1 = await merker();
  await zelle(3.41);
  s.stufe2 = (await bis(async () => (await nl()) === 600, 70000)) !== null;
  s.m2 = await merker();
  await svc("input_number", "set_value", { entity_id: LEISTUNG, value: 2500 });  // die Steuerung schreibt 2500 W
  await bis(async () => (await schreiben()).includes("netz_ladeleistung=2500.0"), 20000);
  s.wieder = (await bis(async () => (await nl()) === 600, 30000)) !== null;
  await sleep(2000);
  await svc("input_select", "select_option", { entity_id: STUFE, option: "Nur beobachten" });
  s.zurueck = (await bis(async () => (await nl()) === 2500, 20000)) !== null;
  s.m3 = await merker();
  await sleep(2000);
  await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
  s.wieder2 = (await bis(async () => (await nl()) === 600, 30000)) !== null;
  await sleep(2000);
  await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
  s.ende = (await bis(async () => (await wert(SM)) === "auto" && (await wert(MERKER)) === "", 30000)) !== null;
  await sleep(2000);
  s.schreiben = await schreiben();
  return s;
}
const s4 = await ablauf();
check("Aktiv: Laden aus Netz mit 2000 W", s4.geladen);
check("Stufe 1 (3.40 V, 30 s): 1200 W, Merker {s: 1, p: 1200, n: 1}", s4.stufe1 && s4.m1?.s === 1 && s4.m1?.p === 1200 && s4.m1?.n === 1 && typeof s4.m1?.t === "number", J(s4.m1));
check("Stufe 2 (3.41 V): 600 W, Merker {s: 2, p: 600}", s4.stufe2 && s4.m2?.s === 2 && s4.m2?.p === 600, J(s4.m2));
check("Steuerung schreibt 2500 W: wieder 600 W", s4.wieder);
check("Stufen-Helfer „Nur beobachten“: 2500 W zurück, Merker bleibt", s4.zurueck && s4.m3?.s === 2, J(s4.m3));
check("wieder „Aktiv“: 600 W", s4.wieder2);
check("Ende der Ladung: auto, Merker leer", s4.ende, J({ sm: await wert(SM), m: await wert(MERKER) }));
const log4 = nsZeilen(await logbuch(t4));
check("Logbuch: Stufen, „wieder“, „zurück“", J(log4) === J([
  "senkt Netz-Ladeleistung 2000 → 1200 W (Stufe 1) · höchste Zelle M2.8 3.400 V",
  "senkt Netz-Ladeleistung 1200 → 600 W (Stufe 2) · höchste Zelle M2.8 3.410 V",
  "Netz-Ladeleistung wieder 600 W (stand auf 2500 W) · Stufe 2 · höchste Zelle M2.8 3.410 V",
  "Stufe „Nur beobachten“ · Netz-Ladeleistung wieder 2500 W (Akku-Steuerung)",
  "Netz-Ladeleistung wieder 600 W (stand auf 2500 W) · Stufe 2 · höchste Zelle M2.8 3.410 V"]), J(log4));
check("Wechselrichter: genau diese Schreibvorgänge", J(s4.schreiben) === J(["steuermodus=charge_from_grid", "netz_ladeleistung=2000",
  "netz_ladeleistung=1200", "netz_ladeleistung=600", "netz_ladeleistung=2500", "netz_ladeleistung=600", "netz_ladeleistung=2500",
  "netz_ladeleistung=600", "steuermodus=auto"]), J(s4.schreiben));
await ruhe();

// ---- 4b) Wechselrichter mitten in der Ladung 15 s weg (1.x B-265): Die Stufe bleibt gemerkt, „Aus“ gibt die Leistung zurück ----
async function aussetzer() {  // derselbe Ablauf für 2.0 und 1.x
  const s = {};
  s.geladen = (await laden()) !== null;
  await zelle(3.40);
  s.stufe1 = (await bis(async () => (await nl()) === 1200, 70000)) !== null;
  await sleep(2000);
  await nachbau({ weg: true });
  s.weg = (await bis(async () => (await wert(SM)) === "unavailable" && (await wert(NL)) === "unavailable", 10000)) !== null;
  await sleep(15000);
  s.merker_weg = (await merker())?.s;
  await zelle(3.39);  // unter der Stufe: Eine vergessene käme nicht wieder
  await nachbau({ weg: false });
  s.da = (await bis(async () => (await wert(SM)) === "charge_from_grid", 10000)) !== null;
  await sleep(5000);
  s.merker_da = (await merker())?.s;
  await svc("input_select", "select_option", { entity_id: STUFE, option: "Aus" });
  s.zurueck = (await bis(async () => (await nl()) === 2000 && (await wert(MERKER)) === "", 20000)) !== null;
  await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
  await bis(async () => (await wert(SM)) === "auto", 30000);
  return s;
}
const s4b = await aussetzer();
check("Wechselrichter kurz weg: Stufe bleibt gemerkt, „Aus“ gibt 2000 W zurück", J(s4b) === J({ geladen: true, stufe1: true, weg: true, merker_weg: 1, da: true,
  merker_da: 1, zurueck: true }), J({ ...s4b, nl: await wert(NL), m: await wert(MERKER) }));
await ruhe();

// ---- 5) Handgeschriebene alte Automation an: 2.0 beobachtet, Hinweis unter „Reparaturen“ ----
check("handgeschriebene angelegt", (await automation("test_hand_sanft", { alias: "Test Hand Sanft",
  triggers: [{ trigger: "state", entity_id: SOC }], conditions: [{ condition: "template", value_template: "{{ false }}" }],
  actions: [{ action: "input_text.set_value", target: { entity_id: MERKER }, data: { value: "" } }] })) === 200);
const HAND = "automation.test_hand_sanft";
check("handgeschriebene an", (await automationAn(HAND, "test_hand_sanft")) !== null, J(await zustand(HAND)));
check("handgeschriebene an: 2.0 wirksam beobachten", (await bis(async () => { const x = await diag(); return x.wirksam === "beobachten" && x.alte_an === 1; }, 10000)) !== null,
  J(await diag()));
const i5 = await bis(async () => issue("sanft_doppelt"), 200000);
check("Hinweis „Sanftes Netzladen läuft noch“", !!i5, J((await diagAlle()).hinweise));
check("Hinweis nennt die handgeschriebene", ((await issue("sanft_doppelt"))?.translation_placeholders?.sanft_links || "").includes(HAND));
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "netzladen_sanft" });
check("Dialog nennt sie („Gerade an“)", (f.description_placeholders?.alte_ns || "").includes(HAND), J(f.description_placeholders));
await svc("automation", "turn_off", { entity_id: HAND });
check("handgeschriebene aus: Hinweis weg", (await bis(async () => !(await issue("sanft_doppelt")), 30000)) !== null);
check("handgeschriebene aus: wirksam aktiv", (await diag()).wirksam === "aktiv", J(await diag()));
await ha.fetchWithAuth("/api/config/automation/config/test_hand_sanft", { method: "DELETE" });

// ---- 6) Derselbe Ablauf wie 4) mit dem Blueprint von 1.x: gleiche Schreibvorgänge, gleiches Logbuch ----
await sanft("aus");
await ruhe();
fs.mkdirSync(BP, { recursive: true });
fs.writeFileSync(path.join(BP, "fronius_akku_netzladen_sanft.yaml"), bp1x("fronius_akku_netzladen_sanft.yaml"));
await svc("automation", "reload");
const EIN = { cell_max_entity: ZMAX, cell_max_no_entity: ZNR, cells_per_module_entity: ZJM, stage_entity: STUFE, memo_entity: MERKER,
  values_entity: WERTE, mode_entity: MODUS, power_entity: LEISTUNG, end_entity: ENDE, storage_mode_entity: SM, grid_charge_entity: NL,
  option_charge: "charge_from_grid", stage1_voltage: 3.4, stage1_power: 1200, stage2_voltage: 3.41, stage2_power: 600, hint_minutes: 45 };
check("alte Automation angelegt", (await automation("test_alte_sanft", { alias: "Test alte Sanft",
  use_blueprint: { path: "test/fronius_akku_netzladen_sanft.yaml", input: EIN } })) === 200);
const ALT = "automation.test_alte_sanft";
check("alte Automation an", (await automationAn(ALT, "test_alte_sanft")) !== null, J(await zustand(ALT)));
const t6 = await haJetzt();
const s6 = await ablauf();
check("1.x: gleiche Zwischenstände wie 2.0", J({ ...s6, m1: { ...s6.m1, t: 0 }, m2: { ...s6.m2, t: 0 }, m3: { ...s6.m3, t: 0 } })
  === J({ ...s4, m1: { ...s4.m1, t: 0 }, m2: { ...s4.m2, t: 0 }, m3: { ...s4.m3, t: 0 } }), J({ bp: s6, neu: s4 }));
check("1.x: gleiches Logbuch wie 2.0", J(nsZeilen(await logbuch(t6))) === J(log4), J({ bp: nsZeilen(await logbuch(t6)), neu: log4 }));
await ruhe();
const s6b = await aussetzer();
check("1.x: Wechselrichter kurz weg, gleich wie 2.0", J(s6b) === J(s4b), J({ bp: s6b, neu: s4b }));
await svc("automation", "turn_off", { entity_id: ALT });
await ruhe();

// ---- 7) Leistung je Turm (Z-070, 1.x 1.63.0): Dialog speichert Schalter und Anzahl Türme, die Stufen gelten mal Türme ----
const TUERME = "sensor.test_tuerme";
await sensor(TUERME, 2);
const ENT7 = { ns_zelle_max: ZMAX, ns_zelle_nr: ZNR, ns_zellen: ZJM, ns_tuerme: TUERME };
check("je Turm: Dialog aktiv, Stufe 1 800 W, je Turm, Anzahl Türme", (await optionen("netzladen_sanft", { sanft_stufe: "aktiv",
  einstellungen: { ...EINST, ns_stufe1_leistung: 800, ns_je_turm: true }, entitaeten: ENT7 })).type === "create_entry");
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "netzladen_sanft" });
const vorschlag = (schema, name) => { for (const x of schema || []) { if (x.name === name) return x.description?.suggested_value; const y = vorschlag(x.schema, name); if (y !== undefined) return y; } return undefined; };
check("je Turm: Schalter und Anzahl Türme gespeichert", vorgabe(f.data_schema, "ns_je_turm") === true
  && vorschlag(f.data_schema, "ns_tuerme") === TUERME, J({ t: vorgabe(f.data_schema, "ns_je_turm"), n: vorschlag(f.data_schema, "ns_tuerme") }));
await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { sanft_stufe: "aktiv",
  einstellungen: { ...EINST, ns_stufe1_leistung: 800, ns_je_turm: true }, entitaeten: ENT7 });
await sleep(1500);
await ruhe();
const t7 = await haJetzt();
check("je Turm: Laden aus Netz mit 2000 W", (await laden()) !== null);
await zelle(3.40);
check("je Turm, 2 Türme: Stufe 1 = 2 × 800 = 1600 W", (await bis(async () => (await nl()) === 1600, 70000)) !== null,
  J({ nl: await wert(NL), log: nsZeilen(await logbuch(t7)) }));
await zelle(3.41);
check("je Turm, 2 Türme: Stufe 2 = 2 × 600 = 1200 W", (await bis(async () => (await nl()) === 1200, 70000)) !== null,
  J({ nl: await wert(NL), log: nsZeilen(await logbuch(t7)) }));
await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
await ruhe();
await svc("input_text", "set_value", { entity_id: WERTE, value: '{"t": 0}' });
check("Karte schaltet „je Turm“ aus (t = 0): Laden aus Netz", (await laden()) !== null);
await zelle(3.40);
check("Karte t = 0: Stufe 1 wieder 800 W", (await bis(async () => (await nl()) === 800, 70000)) !== null,
  J({ nl: await wert(NL), log: nsZeilen(await logbuch(t7)) }));
await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
await ruhe();
check("je Turm wieder aus (Dialog)", (await sanft("aus", { ns_je_turm: false })).type === "create_entry");

// ---- aufräumen ----
await ha.fetchWithAuth("/api/config/automation/config/test_alte_sanft", { method: "DELETE" });
fs.rmSync(path.join(BP, "fronius_akku_netzladen_sanft.yaml"), { force: true });
await svc("automation", "reload");
await sanft("aus");
await steuerung("aus");
ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
