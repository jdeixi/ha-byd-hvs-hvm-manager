// Baustein 3 im Wegwerf-HA (Z-034): „Zeitplan“ der Integration mit den Helfern von 1.x.
//   sh dev/wegwerf_ha.sh <Ordner> start mit-alt ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_zeitplan_ha.mjs <Ordner>
// Prüft: Stufe aus tut nichts, Dialog „Zeitplan“ (unvollständig ohne Notstromreserve, gespeichert), Probelauf „Nur
// beobachten“ (alles nur „würde“, die Helfer bleiben), Aktiv (Zeitfenster ab der nächsten Minute: Merker, Ziel 60, „Halten
// bis“, Laden & Halten an; von Hand beendet → Ziel zurück, Merker „fertig“), Stufen-Helfer „Nur beobachten“ im Zeitfenster
// (beendet vorzeitig über „Halten bis“), handgeschriebener alter Zeitplan an (nur beobachten, Hinweis). Zum Schluss
// derselbe Ablauf wie „Aktiv“ mit dem Blueprint von 1.x: gleiche Helferwerte, gleicher Merker, gleiches Logbuch.
// Laden & Halten selbst läuft hier nicht (Stufe aus); sein Ende spielt der Test von Hand. Dauert etwa 15 Minuten.
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";

// Blueprints von 1.x aus einem festen Commit, nie aus dem Arbeitsbaum (dort arbeitet der Tab „Entwicklung“)
const BP_COMMIT = process.env.BP_COMMIT || "d9b92de"; // Paket 1.79.0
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

const SM = "select.nachbau_wr_speicher_steuermodus", NL = "number.nachbau_wr_netz_ladeleistung";
const NE = "number.nachbau_wr_netz_entladeleistung", SOC = "sensor.nachbau_wr_ladestand", RES = "number.nachbau_wr_notstromreserve";
const MODUS = "input_select.akku_modus", ZIEL = "input_number.akku_ziel_ladestand", HALTEN = "input_boolean.akku_laden_halten";
const BIS = "input_datetime.akku_halten_bis", VORHER = "input_number.akku_halten_reserve_vorher";
const STUFE = "input_select.akku_zeitplan", PLAN = "input_text.akku_zeitplan_zeiten", MERKER = "input_text.akku_zeitplan_merker";

// ---- Vorbereitung: 1.x aus, Eintrag, Helfer wie in 1.x ----
for (const alt of await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_logger" })) {
  if (!alt.disabled_by) await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
}
const eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);
const diagAlle = async () => (await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${eintrag.entry_id}`)).json()).data;
const diag = async () => (await diagAlle()).zeitplan;

const HELFER = [  // wie fronius-gen24/akku_steuerung_helfer.yaml von 1.x
  ["input_select", { name: "akku_modus", options: ["Automatik", "Laden aus Netz", "Entladen"] }],
  ["input_select", { name: "akku_zeitplan", options: ["Aus", "Nur beobachten", "Aktiv"] }],
  ["input_number", { name: "akku_ziel_ladestand", min: 10, max: 100, step: 5 }],
  ["input_number", { name: "akku_halten_reserve_vorher", min: 0, max: 100, step: 1, mode: "box" }],
  ["input_boolean", { name: "akku_laden_halten" }],
  ["input_datetime", { name: "akku_halten_bis", has_date: true, has_time: true }],
  ["input_text", { name: "akku_zeitplan_zeiten", max: 255 }],
  ["input_text", { name: "akku_zeitplan_merker", max: 120 }],
];
for (const [dom, cfg] of HELFER) {
  if (!(await zustand(`${dom}.${cfg.name}`))) await ha.callWS({ type: `${dom}/create`, ...cfg });
}
check("Helfer wie in 1.x da", (await bis(async () => (await zustand(STUFE)) && (await zustand(MERKER)) && (await zustand(PLAN))
  && (await zustand(BIS)) && (await zustand(VORHER)), 10000)) !== null);

async function optionen(schritt, eingabe) {
  let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: schritt });
  if (f.type !== "form") return f;
  return ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, eingabe);
}
const WR = { st_steuermodus: SM, st_netz_laden: NL, st_netz_entladen: NE, st_soc: SOC };
const steuerung = (stufe) => optionen("steuerung", { steuerung_stufe: stufe, steuerung_ziel: "mobile_app_testhandy", wechselrichter: WR, helfer: {},
  erweitert: { st_opt_auto: "auto", st_opt_laden: "charge_from_grid", st_opt_entladen: "discharge_to_grid", st_opt_sperren: "block_discharging" } });
const halten = (stufe) => optionen("laden_halten", { halten_stufe: stufe, entitaeten: { lh_reserve: RES }, notstrom: {},
  erweitert: { lh_netzladen: true, lh_sperre: false, lh_max_tage: 3, lh_reserve_max: 95, lh_vorzeichen: "discharge" },
  ladesperre: { ladesperre_stufe: "aus" } });
const zeitplan = (stufe) => optionen("zeitplan", { zeitplan_stufe: stufe, entitaeten: {} });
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
const zpZeilen = (log) => log.filter((m) => /^(startet|beendet|setzt aus|würde aussetzen|nur beobachtet|Achtung)/.test(m));
const helferWerte = async () => ({ ziel: await wert(ZIEL), halten: await wert(HALTEN), modus: await wert(MODUS) });
// Zeitfenster ab der nächsten vollen Minute (mindestens 10 s Luft), 40 min lang, alle Tage – in der Ortszeit von HA
const fenster = async () => {
  const t = await vorlage("{% set n = now() + timedelta(seconds=120 - (1 if now().second < 50 else 0) * 60) %}"
    + "{{ n.strftime('%H:%M') }}-{{ (n + timedelta(minutes=40)).strftime('%H:%M') }}");
  return { plan: `${t} 60 1234567`, von: t.slice(0, 5), ende: t.slice(6, 11) };
};

async function ruhe() {  // nichts läuft: Automatik, Ziel 80, Laden & Halten aus, Merker und Zeiten leer, Stufen-Helfer „Aktiv“
  await svc("input_text", "set_value", { entity_id: PLAN, value: "" });
  await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
  await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
  await svc("input_boolean", "turn_off", { entity_id: HALTEN });
  await svc("input_number", "set_value", { entity_id: VORHER, value: 0 });
  await svc("input_number", "set_value", { entity_id: ZIEL, value: 80 });
  await svc("input_text", "set_value", { entity_id: MERKER, value: "" });
  await nachbau({ fehler: false, weg: false, soc: 40 });
  await sleep(1500);
}

// sauber anfangen
await ha.fetchWithAuth("/api/config/automation/config/test_alte_zeitplan", { method: "DELETE" });
await ha.fetchWithAuth("/api/config/automation/config/test_hand_zeitplan", { method: "DELETE" });
await steuerung("aus");
await zeitplan("aus");
await ruhe();

// ---- 1) Dialog „Zeitplan“: ohne Notstromreserve (Dialog „Laden & Halten“) unvollständig ----
let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
check("Menü hat „Zeitplan“", (f.menu_options || []).includes("zeitplan"), J(f.menu_options));
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "zeitplan" });
check("Dialog zeigt sich (alte: –)", f.type === "form" && f.description_placeholders?.alte_zp === "–", J(f.description_placeholders));
const ohneReserve = !(eintrag.options || {}).lh_reserve && !((await ha.callWS({ type: "config_entries/get", domain: NEU }))[0].options || {}).lh_reserve;
if (ohneReserve) {
  const e = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { zeitplan_stufe: "aktiv", entitaeten: {} });
  check("ohne Notstromreserve: „unvollständig“", e.type === "form" && e.errors?.base === "zeitplan_unvollstaendig", J(e.errors));
}
check("Dialog „Laden & Halten“ (aus) mit Notstromreserve", (await halten("aus")).type === "create_entry");

// ---- 2) Stufe „aus“: nichts läuft ----
let d = await diag();
check("Stufe aus: Zeitplan läuft nicht", d && d.laeuft === false && d.stufe === "aus", J(d));
let fe = await fenster();
await svc("input_text", "set_value", { entity_id: PLAN, value: fe.plan });
await sleep(75000);
check("Stufe aus: nach der Beginn-Minute nichts geschrieben", (await wert(MERKER)) === "" && (await wert(HALTEN)) === "off", J(await helferWerte()));
await ruhe();

// ---- 3) Probelauf „Nur beobachten“: alles nur „würde“, die Helfer bleiben ----
check("Dialog: Zeitplan beobachten", (await zeitplan("beobachten")).type === "create_entry");
await sleep(1500);
d = await diag();
check("Beobachten: läuft, wirksam beobachten", d.laeuft && d.wirksam === "beobachten", J(d));
const t3 = await haJetzt();
fe = await fenster();
await svc("input_text", "set_value", { entity_id: PLAN, value: fe.plan });
const wuerde = (log) => log.filter((m) => m.startsWith("Nur beobachten – würde"));
const nm = async (id) => (await zustand(id)).attributes.friendly_name || id;
const nZIEL = await nm(ZIEL), nHALTEN = await nm(HALTEN);
await bis(async () => zpZeilen(await logbuch(t3)).length > 0, 140000);
await sleep(3000);
let log = await logbuch(t3);
check("Probelauf: „startet: lädt bis 60 % …“ im Logbuch", J(zpZeilen(log)) === J([`startet: lädt bis 60 % und hält bis ${fe.ende} (Ladestand 40 %) (nur beobachtet)`]),
  J(zpZeilen(log)));
check("Probelauf: „würde“ Ziel 60, Laden & Halten an", wuerde(log).some((m) => m.includes(`würde ${nZIEL} auf „60“`))
  && wuerde(log).some((m) => m.includes(`würde ${nHALTEN} auf „an“`)), J(wuerde(log)));
check("Probelauf: Helfer unberührt", J(await helferWerte()) === J({ ziel: "80.0", halten: "off", modus: "Automatik" }) && (await wert(MERKER)) === "",
  J({ h: await helferWerte(), m: await wert(MERKER) }));
await zeitplan("aus");
await ruhe();

// ---- 4) Aktiv: Zeitfenster startet, von Hand beendet ----
check("Dialog: Zeitplan aktiv", (await zeitplan("aktiv")).type === "create_entry");
await sleep(1500);
d = await diag();
check("Aktiv: wirksam aktiv", d.wirksam === "aktiv", J(d));
async function ablauf() {  // derselbe Ablauf für 2.0 und 1.x
  const s = {};
  s.t = await haJetzt();
  s.fe = await fenster();
  await svc("input_text", "set_value", { entity_id: PLAN, value: s.fe.plan });
  s.an = (await bis(async () => (await wert(HALTEN)) === "on", 140000)) !== null;
  await sleep(2000);
  s.start = await helferWerte();
  s.m1 = await merker();
  s.bis = (await zustand(BIS)).attributes.timestamp;
  await sleep(5000);
  await svc("input_boolean", "turn_off", { entity_id: HALTEN });  // Laden & Halten endet (hier von Hand)
  s.fertig = (await bis(async () => (await merker())?.s === "fertig", 150000)) !== null;
  await sleep(2000);
  s.ende = await helferWerte();
  s.m2 = await merker();
  s.log = zpZeilen(await logbuch(s.t));
  return s;
}
const s4 = await ablauf();
check("Aktiv: Laden & Halten an", s4.an);
check("Start: Ziel 60, Automatik", J(s4.start) === J({ ziel: "60.0", halten: "on", modus: "Automatik" }), J(s4.start));
check("Start: Merker {t, e, s: an, z: 80, g: 60}", s4.m1?.s === "an" && s4.m1?.z === 80 && s4.m1?.g === 60 && s4.m1?.e > s4.m1?.t
  && s4.m1.e - s4.m1.t === 2400, J(s4.m1));
check("Start: „Halten bis“ = Ende des Zeitfensters", s4.bis === s4.m1?.e, J({ bis: s4.bis, e: s4.m1?.e }));
check("Ende: Ziel 80 zurück, Merker „fertig“", s4.fertig && J(s4.ende) === J({ ziel: "80.0", halten: "off", modus: "Automatik" })
  && J(Object.keys(s4.m2 || {})) === J(["t", "e", "s"]), J({ h: s4.ende, m: s4.m2 }));
check("Logbuch: startet, beendet", J(s4.log) === J([`startet: lädt bis 60 % und hält bis ${s4.fe.ende} (Ladestand 40 %)`, "beendet · Ziel wieder 80 %"]),
  J(s4.log));
await ruhe();

// ---- 5) Stufen-Helfer „Nur beobachten“ im Zeitfenster: beendet vorzeitig über „Halten bis“ ----
const t5 = await haJetzt();
fe = await fenster();
await svc("input_text", "set_value", { entity_id: PLAN, value: fe.plan });
await bis(async () => (await wert(HALTEN)) === "on", 140000);
await sleep(3000);
await svc("input_select", "select_option", { entity_id: STUFE, option: "Nur beobachten" });
const vz = await bis(async () => zpZeilen(await logbuch(t5)).some((m) => m.startsWith("beendet Laden & Halten vorzeitig")), 100000);
check("vorzeitig: „beendet Laden & Halten vorzeitig (Stufe Nur beobachten)“", vz !== null
  && zpZeilen(await logbuch(t5)).includes("beendet Laden & Halten vorzeitig (Stufe Nur beobachten)"), J(zpZeilen(await logbuch(t5))));
const bisTs = (await zustand(BIS)).attributes.timestamp;
check("vorzeitig: „Halten bis“ jetzt", Math.abs(bisTs - Date.now() / 1000) < 120, J({ bisTs }));
await svc("input_boolean", "turn_off", { entity_id: HALTEN });  // hier endet Laden & Halten (sonst täte es das selbst)
check("vorzeitig: danach Ziel zurück, Merker „fertig“", (await bis(async () => (await merker())?.s === "fertig" && (await wert(ZIEL)) === "80.0", 150000)) !== null,
  J({ m: await merker(), z: await wert(ZIEL) }));
await ruhe();

// ---- 6) Handgeschriebener alter Zeitplan an: 2.0 beobachtet, Hinweis unter „Reparaturen“ ----
check("handgeschriebener angelegt", (await automation("test_hand_zeitplan", { alias: "Test Hand Zeitplan",
  triggers: [{ trigger: "state", entity_id: SOC }], conditions: [{ condition: "template", value_template: "{{ false }}" }],
  actions: [{ action: "input_text.set_value", target: { entity_id: MERKER }, data: { value: "" } }] })) === 200);
const HAND = "automation.test_hand_zeitplan";
check("handgeschriebener an", (await automationAn(HAND, "test_hand_zeitplan")) !== null, J(await zustand(HAND)));
check("handgeschriebener an: 2.0 wirksam beobachten", (await bis(async () => { const x = await diag(); return x.wirksam === "beobachten" && x.alte_an === 1; }, 10000)) !== null,
  J(await diag()));
const i6 = await bis(async () => issue("zeitplan_doppelt"), 200000);
check("Hinweis „Zeitplan läuft noch“", !!i6, J((await diagAlle()).hinweise));
check("Hinweis nennt den handgeschriebenen", ((await issue("zeitplan_doppelt"))?.translation_placeholders?.zeitplan_links || "").includes(HAND));
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "zeitplan" });
check("Dialog nennt ihn („Gerade an“)", (f.description_placeholders?.alte_zp || "").includes(HAND), J(f.description_placeholders));
await svc("automation", "turn_off", { entity_id: HAND });
check("handgeschriebener aus: Hinweis weg", (await bis(async () => !(await issue("zeitplan_doppelt")), 30000)) !== null);
check("handgeschriebener aus: wirksam aktiv", (await diag()).wirksam === "aktiv", J(await diag()));
await ha.fetchWithAuth("/api/config/automation/config/test_hand_zeitplan", { method: "DELETE" });

// ---- 7) Derselbe Ablauf wie 4) mit dem Blueprint von 1.x ----
await zeitplan("aus");
await ruhe();
fs.mkdirSync(BP, { recursive: true });
fs.writeFileSync(path.join(BP, "fronius_akku_zeitplan.yaml"), bp1x("fronius_akku_zeitplan.yaml"));
await svc("automation", "reload");
const EIN = { reserve_entity: RES, soc_entity: SOC, stage_entity: STUFE, plan_entity: PLAN, memo_entity: MERKER, hold_entity: HALTEN,
  until_entity: BIS, before_entity: VORHER, target_entity: ZIEL, mode_entity: MODUS };
check("alter Zeitplan angelegt", (await automation("test_alte_zeitplan", { alias: "Test alte Zeitplan",
  use_blueprint: { path: "test/fronius_akku_zeitplan.yaml", input: EIN } })) === 200);
const ALT = "automation.test_alte_zeitplan";
check("alter Zeitplan an", (await automationAn(ALT, "test_alte_zeitplan")) !== null, J(await zustand(ALT)));
const s7 = await ablauf();
const ohneZeit = (s) => J({ ...s, t: 0, fe: 0, bis: s.bis - s.m1?.e, m1: { ...s.m1, t: 0, e: 0 }, m2: { ...s.m2, t: 0, e: 0 },
  log: s.log.map((x) => x.replace(s.fe.ende, "HH:MM")) });
check("1.x: gleicher Ablauf wie 2.0 (Helfer, Merker, Logbuch)", ohneZeit(s7) === ohneZeit(s4), J({ bp: s7, neu: s4 }));
await svc("automation", "turn_off", { entity_id: ALT });
await ruhe();

// ---- aufräumen ----
await ha.fetchWithAuth("/api/config/automation/config/test_alte_zeitplan", { method: "DELETE" });
fs.rmSync(path.join(BP, "fronius_akku_zeitplan.yaml"), { force: true });
await svc("automation", "reload");
await zeitplan("aus");
ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
