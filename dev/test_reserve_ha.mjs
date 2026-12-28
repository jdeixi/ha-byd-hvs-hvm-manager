// Baustein 4 im Wegwerf-HA (Z-035): „Reserve nachführen“ der Integration mit den Helfern von 1.x.
//   sh dev/wegwerf_ha.sh <Ordner> start mit-alt ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_reserve_ha.mjs <Ordner>
// Prüft: Stufe aus tut nichts, Dialog „Reserve nachführen“ (Notstromreserve ist Pflicht, leer = die von Laden & Halten;
// Vorgaben, Einstellungen gespeichert), Probelauf „Nur beobachten“ (nur „würde“ an der Notstromreserve, Merker still),
// ganzer Ablauf aktiv (Einschalten, auf den Ladestand halten, zweimal senken, Pause bei Laden & Halten, PV → Startwert,
// Helfer „Aus“ → Reserve von vorher), Hinweise „Reserve bleibt verstellt“ und „läuft noch“ (handgeschriebene alte
// Automation). Zum Schluss derselbe Ablauf mit dem Blueprint von 1.x: gleiche Schreibvorgänge, gleiches Logbuch.
// Dazu „entlädt trotz Reserve“ (Z-061, 1.x B-136): im Probelauf nie eine Warnung, aktiv genau eine Meldung (auch nach dem
// Neuladen der Integration keine zweite), mit Blueprint und 2.0 gleich.
// Bestätigungszeit 0 (Feineinstellung {"m":0}); jeder Lauf wird mit einem Stoß am Startwert-Helfer ausgelöst (nur das
// Symbol ändert sich – der Auslöser „Zustand“ ohne to/from feuert auch dann). Dauert 10–15 Minuten.
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { haTest, karteZaehlt, kennungen } from "./ha_test.mjs";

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
const haJetzt = async () => (await (await ha.fetchWithAuth("/api/template", { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ template: "{{ utcnow().isoformat() }}" }) })).text()).trim();
const geschrieben = async () => ((await zustand("sensor.nachbau_wr_schreiben")) || { attributes: { liste: [] } }).attributes.liste;

const SM = "select.nachbau_wr_speicher_steuermodus", NL = "number.nachbau_wr_netz_ladeleistung";
const NE = "number.nachbau_wr_netz_entladeleistung", SOC = "sensor.nachbau_wr_ladestand", RES = "number.nachbau_wr_notstromreserve";
const MODUS = "input_select.akku_modus", HALTEN = "input_boolean.akku_laden_halten", VORHER = "input_number.akku_halten_reserve_vorher";
const EB_MERKER = "input_text.akku_entlade_bremse_merker", KALIB = "input_boolean.akku_kalibrierhilfe_eingriff";
const STUFE = "input_select.akku_reserve_nachfuhren", START = "input_number.akku_reserve_start";
const UNTER = "input_number.akku_reserve_untergrenze", MERKER = "input_text.akku_reserve_merker", WERTE = "input_text.akku_reserve_werte";

// ---- Vorbereitung: 1.x aus, Eintrag, Helfer wie in 1.x ----
for (const alt of await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_logger" })) {
  if (!alt.disabled_by) await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
}
const eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);
const diagAlle = async () => (await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${eintrag.entry_id}`)).json()).data;
const diag = async () => (await diagAlle()).reserve;

const START_CFG = { name: "akku_reserve_start", min: 5, max: 100, step: 1, mode: "slider" };
const HELFER = [  // wie fronius-gen24/akku_steuerung_helfer.yaml von 1.x
  ["input_select", { name: "akku_modus", options: ["Automatik", "Laden aus Netz", "Entladen"] }],
  ["input_select", { name: "akku_reserve_nachfuhren", options: ["Aus", "Nur beobachten", "Aktiv"] }],
  ["input_number", { ...START_CFG, icon: "mdi:battery-arrow-up-outline" }],
  ["input_number", { name: "akku_reserve_untergrenze", min: 5, max: 50, step: 1 }],
  ["input_number", { name: "akku_halten_reserve_vorher", min: 0, max: 100, step: 1, mode: "box" }],
  ["input_text", { name: "akku_reserve_merker", max: 120 }],
  ["input_text", { name: "akku_reserve_werte", max: 255 }],
  ["input_text", { name: "akku_entlade_bremse_merker", max: 60 }],
  ["input_boolean", { name: "akku_laden_halten" }],
  ["input_boolean", { name: "akku_kalibrierhilfe_eingriff" }],
];
for (const [dom, cfg] of HELFER) {
  if (!(await zustand(`${dom}.${cfg.name}`))) await ha.callWS({ type: `${dom}/create`, ...cfg });
}
check("Helfer wie in 1.x da", (await bis(async () => (await zustand(STUFE)) && (await zustand(START)) && (await zustand(UNTER))
  && (await zustand(MERKER)) && (await zustand(WERTE)) && (await zustand(VORHER)) && (await zustand(KALIB)), 10000)) !== null);

// Ein Lauf ohne den Takt abzuwarten: Symbol des Startwert-Helfers wechseln (Zustand gleich, nur ein Attribut)
let ikone = 0;
const stoss = async () => {
  ikone ^= 1;
  await ha.callWS({ type: "input_number/update", input_number_id: "akku_reserve_start", ...START_CFG,
    icon: ikone ? "mdi:battery-arrow-up" : "mdi:battery-arrow-up-outline" });
};

async function optionen(schritt, eingabe) {
  let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: schritt });
  if (f.type !== "form") return f;
  return ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, eingabe);
}
const WR = { st_steuermodus: SM, st_netz_laden: NL, st_netz_entladen: NE, st_soc: SOC };
const steuerung = (stufe) => optionen("steuerung", { steuerung_stufe: stufe, steuerung_ziel: "mobile_app_testhandy", wechselrichter: WR, helfer: {},
  erweitert: { st_opt_auto: "auto", st_opt_laden: "charge_from_grid", st_opt_entladen: "discharge_to_grid", st_opt_sperren: "block_discharging" } });
const reserve = (stufe, entitaeten = { rn_reserve: RES }, einstellungen = {}) =>
  optionen("reserve", { reserve_stufe: stufe, entitaeten, notstrom: {}, einstellungen });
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
const res = async () => Number(await wert(RES));
const reserveWerte = async () => (await geschrieben()).filter((x) => x[0] === "notstromreserve").map((x) => Number(x[1]));
const rnZeilen = (log) => log.filter((m) => /^(eingeschaltet|beobachtet ab|hält ab|senkt|Reserve |ausgeschaltet|würde \(nur|Beobachten beendet)/.test(m));
const pushes = async () => ((await zustand("sensor.nachbau_handy")) || { attributes: { meldungen: [] } }).attributes.meldungen;
const achtung = async (seit) => (await logbuch(seit)).filter((m) => m.includes("entlädt trotz Reserve"));
const soc = async (x) => { await nachbau({ soc: x }); await sleep(1000); await stoss(); await sleep(2500); };
const vorschlag = (schema, name) => { for (const x of schema || []) { if (x.name === name) return x.description?.suggested_value ?? x.default; const y = vorschlag(x.schema, name); if (y !== undefined) return y; } return undefined; };

async function ruhe() {  // Helfer „Aus“, Merker leer, Startwert 40, Untergrenze 5, keine Pause, Ladestand 30,5 %, Reserve 20 %
  await svc("input_select", "select_option", { entity_id: STUFE, option: "Aus" });
  await sleep(1500);
  await svc("input_text", "set_value", { entity_id: MERKER, value: "" });
  await svc("input_text", "set_value", { entity_id: WERTE, value: J({ m: 0 }) });
  await svc("input_number", "set_value", { entity_id: START, value: 40 });
  await svc("input_number", "set_value", { entity_id: UNTER, value: 5 });
  await svc("input_number", "set_value", { entity_id: VORHER, value: 0 });
  await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
  await svc("input_boolean", "turn_off", { entity_id: HALTEN });
  await svc("input_boolean", "turn_off", { entity_id: KALIB });
  await svc("input_text", "set_value", { entity_id: EB_MERKER, value: "" });
  await nachbau({ fehler: false, weg: false, modus: "auto", soc: 30.5 });
  await svc("number", "set_value", { entity_id: RES, value: 20 });
  await sleep(1500);
  await nachbau({ liste_leeren: true });
}

// sauber anfangen
for (const id of ["test_alte_reserve", "test_hand_reserve"]) await ha.fetchWithAuth(`/api/config/automation/config/${id}`, { method: "DELETE" });
check("Akku-Steuerung von 2.0 (aus, nur Ladestand)", (await steuerung("aus")).type === "create_entry");
await ruhe();

// ---- 1) Stufe „aus“: nichts läuft ----
let d = await diag();
check("Stufe aus: Reserve nachführen läuft nicht", d && d.laeuft === false && d.stufe === "aus", J(d));
const t1 = await haJetzt();
await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
await stoss();
await sleep(5000);
check("Stufe aus: Helfer „Aktiv“ ändert nichts (Reserve 20, Merker leer, kein Logbuch)", (await res()) === 20 && (await wert(MERKER)) === ""
  && rnZeilen(await logbuch(t1)).length === 0, J({ res: await wert(RES), m: await wert(MERKER), log: rnZeilen(await logbuch(t1)) }));
await ruhe();

// ---- 2) Dialog „Reserve nachführen“ ----
let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
check("Menü hat „Reserve nachführen“", (f.menu_options || []).includes("reserve"), J(f.menu_options));
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "reserve" });
check("Dialog zeigt sich (alte: –), Notstromreserve ohne Vorschlag (Laden & Halten hat keine)", f.type === "form"
  && f.description_placeholders?.alte_rn === "–" && !vorschlag(f.data_schema, "rn_reserve"),
  J({ p: f.description_placeholders, r: vorschlag(f.data_schema, "rn_reserve") }));
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { reserve_stufe: "aktiv", entitaeten: {}, notstrom: {}, einstellungen: {} });
check("Dialog: aktiv ohne Notstromreserve → Fehler „unvollständig“", f.type === "form" && f.errors?.base === "reserve_unvollstaendig", J(f.errors));
check("Dialog: Stufe aus geht auch ohne Notstromreserve", (await reserve("aus", {})).type === "create_entry");
check("Dialog: Stufe aus mit Notstromreserve und Einstellungen 1,5 / 5 / 90",
  (await reserve("aus", { rn_reserve: RES }, { rn_abstand: 1.5, rn_bestaetigung: 5, rn_reserve_max: 90 })).type === "create_entry");
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "reserve" });
const vs = Object.fromEntries(["rn_reserve", "rn_soc", "rn_stufe", "rn_start", "rn_untergrenze", "rn_merker", "rn_werte", "rn_abstand",
  "rn_bestaetigung", "rn_reserve_max"].map((k) => [k, vorschlag(f.data_schema, k)]));
check("Dialog: gespeichert, Ladestand aus der Steuerung, Helfer mit Vorgabe", J(vs) === J({ rn_reserve: RES, rn_soc: SOC, rn_stufe: STUFE,
  rn_start: START, rn_untergrenze: UNTER, rn_merker: MERKER, rn_werte: WERTE, rn_abstand: 1.5, rn_bestaetigung: 5, rn_reserve_max: 90 }), J(vs));
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { reserve_stufe: "aus", entitaeten: { rn_reserve: RES }, notstrom: {},
  einstellungen: { rn_abstand: 1, rn_bestaetigung: 10, rn_reserve_max: 95 } });
check("Dialog: Einstellungen zurück auf 1 / 10 / 95", f.type === "create_entry", J(f.errors));

// ---- 3) Probelauf „Nur beobachten“: nur „würde“ an der Notstromreserve, Merker still ----
check("Dialog: Reserve nachführen beobachten", (await reserve("beobachten")).type === "create_entry");
await sleep(1500);
d = await diag();
check("Beobachten: läuft, wirksam beobachten", d.laeuft && d.wirksam === "beobachten", J(d));
const t3 = await haJetzt();
const nRES = (await zustand(RES)).attributes.friendly_name, nMERKER = (await zustand(MERKER)).attributes.friendly_name || MERKER;
const wuerde = (log) => log.filter((m) => m.startsWith("Nur beobachten – würde"));
await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
check("Probelauf: „eingeschaltet …“ im Logbuch", (await bis(async () => rnZeilen(await logbuch(t3)).length === 1, 15000)) !== null,
  J(await logbuch(t3)));
await stoss();
check("Probelauf: „würde Notstromreserve auf „30““ und „hält ab jetzt: Reserve 20 → 30 %“",
  (await bis(async () => { const l = await logbuch(t3); return wuerde(l).some((m) => m === `Nur beobachten – würde ${nRES} auf „30“ stellen`)
    && rnZeilen(l).includes("hält ab jetzt: Reserve 20 → 30 % · Ladestand 30,5 % (nur beobachtet)"); }, 15000)) !== null, J(await logbuch(t3)));
await svc("input_select", "select_option", { entity_id: STUFE, option: "Aus" });
check("Probelauf: Helfer „Aus“ → „würde … auf „20““ und „ausgeschaltet · Reserve wieder 20 %“",
  (await bis(async () => { const l = await logbuch(t3); return wuerde(l).some((m) => m === `Nur beobachten – würde ${nRES} auf „20“ stellen`)
    && rnZeilen(l).includes("ausgeschaltet · Reserve wieder 20 % · Ladestand 30,5 % (2.0 beobachtet)"); }, 15000)) !== null, J(await logbuch(t3)));
const log3 = await logbuch(t3);
check("Probelauf: kein „würde“ für den Merker", !wuerde(log3).some((m) => m.includes(nMERKER)), J(wuerde(log3)));
check("Probelauf: Notstromreserve und Merker unberührt", (await res()) === 20 && (await wert(MERKER)) === "" && J(await reserveWerte()) === "[]",
  J({ res: await wert(RES), m: await wert(MERKER), w: await reserveWerte() }));
await reserve("aus");
await ruhe();

// ---- 3b) Probelauf, Helfer „Aktiv“: Der Akku entlädt normal (niemand hält ihn) – keine Warnung „entlädt trotz Reserve“ ----
check("Dialog: Reserve nachführen beobachten", (await reserve("beobachten")).type === "create_entry");
await svc("nachbau_handy", "leeren");
await nachbau({ soc: 45 });
await sleep(1500);
const t3b = await haJetzt();
await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
await sleep(1500);
await stoss();
await sleep(1500);
for (const x of [38.5, 36.9, 36, 35.8, 34, 33]) await soc(x);
const log3b = await logbuch(t3b);
check("Probelauf: rechnet mit bis 34 % („senkt Reserve 35 → 34 %“)", rnZeilen(log3b).some((m) => m.startsWith("senkt Reserve 35 → 34 %")), J(rnZeilen(log3b)));
check("Probelauf: keine Warnung „entlädt trotz Reserve“, kein „würde melden“", !log3b.some((m) => /trotz Reserve|obwohl die Reserve|würde melden/.test(m))
  && (await pushes()).length === 0, J(log3b.filter((m) => /Achtung|melden/.test(m))));
check("Probelauf: Notstromreserve und Merker unberührt", (await res()) === 20 && (await wert(MERKER)) === "", J({ res: await wert(RES), m: await wert(MERKER) }));
await svc("input_select", "select_option", { entity_id: STUFE, option: "Aus" });
await sleep(1500);
await reserve("aus");
await ruhe();

// ---- 4) Aktiv: ganzer Ablauf ----
check("Dialog: Reserve nachführen aktiv", (await reserve("aktiv")).type === "create_entry");
await sleep(1500);
d = await diag();
check("Aktiv: wirksam aktiv", d.wirksam === "aktiv", J(d));
async function ablauf() {  // derselbe Ablauf für 2.0 und 1.x; gibt die Zwischenstände zurück
  const s = {};
  const t0 = await haJetzt();
  const merkerG = (g) => async () => (await res()) === g && (await merker())?.g === g;
  await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
  s.ein = (await bis(async () => (await merker())?.m === "a", 15000)) !== null;
  await stoss();
  s.auf = (await bis(merkerG(30))) !== null;
  await nachbau({ soc: 28.5 });
  await sleep(1000);
  await stoss();
  s.senkt = (await bis(merkerG(29))) !== null;
  await svc("input_boolean", "turn_on", { entity_id: HALTEN });
  await nachbau({ soc: 26.5 });
  await sleep(1000);
  await stoss();
  await sleep(5000);
  s.pause = (await res()) === 29 && (await merker())?.g === 29;
  await svc("input_boolean", "turn_off", { entity_id: HALTEN });
  await stoss();
  s.senkt2 = (await bis(merkerG(28))) !== null;
  await nachbau({ soc: 45 });
  await sleep(1000);
  await stoss();
  s.wieder = (await bis(merkerG(40))) !== null;
  await svc("input_select", "select_option", { entity_id: STUFE, option: "Aus" });
  s.aus = (await bis(async () => (await res()) === 20 && (await wert(MERKER)) === "", 70000)) !== null;
  await sleep(1500);
  s.schreiben = await reserveWerte();
  s.log = rnZeilen(await logbuch(t0));
  return s;
}
const s4 = await ablauf();
check("eingeschaltet: Merker m „a“", s4.ein, J(await merker()));
check("hält auf dem Ladestand: Reserve 20 → 30", s4.auf);
check("Ladestand 28,5: senkt auf 29", s4.senkt);
check("Laden & Halten an: Pause (bleibt 29)", s4.pause);
check("Laden & Halten aus, Ladestand 26,5: senkt auf 28", s4.senkt2);
check("PV, Ladestand 45: wieder Startwert 40", s4.wieder);
check("Helfer „Aus“: Reserve von vorher 20, Merker leer", s4.aus, J({ res: await wert(RES), m: await wert(MERKER) }));
check("Wechselrichter: genau diese Schreibvorgänge", J(s4.schreiben) === J([30, 29, 28, 40, 20]), J(s4.schreiben));
check("Logbuch: genau diese Zeilen", J(s4.log) === J([
  "eingeschaltet · Reserve 20 %, Startwert 40 %, Untergrenze 5 % · Ladestand 30,5 %",
  "hält ab jetzt: Reserve 20 → 30 % · Ladestand 30,5 %",
  "senkt Reserve 30 → 29 % · Ladestand 28,5 %",
  "senkt Reserve 29 → 28 % · Ladestand 26,5 %",
  "Reserve wieder auf den Startwert 40 % · Ladestand 45 %",
  "ausgeschaltet · Reserve wieder 20 % · Ladestand 45 %"]), J(s4.log));
await ruhe();

// ---- 4b) Aktiv: Der Akku entlädt trotz Reserve ----
async function leckAblauf(neuLaden) {  // derselbe Ablauf für 2.0 und 1.x; w ohne die Minuten (hängen vom Takt des Tests ab)
  const s = { w: [] };
  const w = async () => { const x = (await merker())?.w; s.w.push(Array.isArray(x) ? x.slice(1) : x); };
  await svc("nachbau_handy", "leeren");
  await nachbau({ soc: 45 });
  await sleep(1000);
  const t0 = await haJetzt();
  await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
  await bis(async () => (await merker())?.m === "a", 15000);
  await stoss();
  await bis(async () => (await res()) === 40 && (await merker())?.g === 40);
  for (const x of [38.5, 36.9, 36, 35.8]) { await soc(x); await w(); }
  if (neuLaden) await neuLaden();
  for (const x of [34, 33]) { await soc(x); await w(); }
  s.achtung = await achtung(t0);
  s.pushes = (await pushes()).map((m) => [m.title, m.message]);
  await soc(45);
  await w();
  s.res = await res();
  await svc("input_select", "select_option", { entity_id: STUFE, option: "Aus" });
  await bis(async () => (await res()) === 20 && (await wert(MERKER)) === "", 70000);
  s.schreiben = await reserveWerte();
  return s;
}
const t4b = await haJetzt();
const s4b = await leckAblauf(async () => {
  await ha.fetchWithAuth(`/api/config/config_entries/entry/${eintrag.entry_id}/reload`, { method: "POST" });
  await bis(async () => (await diag())?.wirksam === "aktiv", 30000);
  await sleep(2000);
});
check("entlädt trotz Reserve: Suche, Verdacht, gemeldet; über dem Startwert erledigt",
  J(s4b.w) === J([[39, 0], [36.9, 1], [36.9, 1], [35.8, 2], [35.8, 2], [35.8, 2], 0]), J(s4b.w));
check("genau ein Eintrag im Logbuch, auch nach dem Neuladen", J(s4b.achtung) === J(["Achtung: Der Akku entlädt trotz Reserve weiter "
  + "(Ladestand 35,8 %, Reserve 36 %) – hält der Wechselrichter diese Reserve? Steht als „Ladestand“ der Sensor, mit dem er rechnet?"]), J(s4b.achtung));
check("genau eine Meldung ans Handy, mit Ladestand, Reserve, Startwert und Untergrenze", s4b.pushes.length === 1
  && s4b.pushes[0][0] === "Akku – Reserve nachführen" && s4b.pushes[0][1].includes("(Ladestand 35,8 %, Reserve 36 %, Startwert 40 %)")
  && s4b.pushes[0][1].includes("Untergrenze 5 %") && !s4b.pushes[0][1].includes("in der Automation"), J(s4b.pushes));
check("die Reserve folgt weiter und geht mit PV auf den Startwert", s4b.res === 40
  && J(s4b.schreiben) === J([40, 39, 38, 37, 36, 35, 34, 40, 20]), J(s4b.schreiben));
{ // Prüfstand der Karte: hält, sechsmal gesenkt, zurück auf den Startwert = 8 Eingriffe, dazu die eine Warnung; auch ohne den Wortlaut
  const z = await karteZaehlt(ha, t4b, [{ k: "res", mode: STUFE }]), soll = J({ res: { did: 8, would: 0, warn: 1 } });
  check("Karte: 8 Eingriffe und 1 Warnung, nach Kennung", z.fragt && J(z.echt) === soll && J(z.nur) === soll, J(z));
}
await ruhe();
// ohne Handy: Meldung in der Seitenleiste
await svc("nachbau_handy", "abmelden");
await svc("input_text", "set_value", { entity_id: MERKER, value: J({ m: "a", v: 20, g: 36, s: Math.floor(Date.now() / 1000) - 1800, q: 38.5, i: 0, lt: 0, ht: 0, f: 0, n: 0, w: [0, 36.9, 1] }) });
await svc("number", "set_value", { entity_id: RES, value: 36 });
await nachbau({ soc: 35.8 });
await sleep(1000);
await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
const seite = async () => (await ha.callWS({ type: "persistent_notification/get" })).filter((n) => n.notification_id === "akku_reserve");
check("ohne Handy: Meldung in der Seitenleiste", (await bis(async () => (await seite()).length === 1, 15000)) !== null, J((await seite()).map((n) => n.message)));
await svc("nachbau_handy", "anmelden");
await svc("persistent_notification", "dismiss", { notification_id: "akku_reserve" });
await ruhe();

// ---- 4c) Von „Aktiv“ in den Probelauf und zurück: Die Reserve steht weiter im Wechselrichter, der echte Merker bleibt liegen ----
const t4c = await haJetzt();
const halten4c = async (w, x) => {  // seit 30 min gehalten bei 36 %, Prüfung auf dem Stand w
  await svc("input_text", "set_value", { entity_id: MERKER, value: J({ m: "a", v: 20, g: 36, s: Math.floor(Date.now() / 1000) - 1800, q: 38.5, i: 0, lt: 0, ht: 0, f: 0, n: 0, w }) });
  await svc("number", "set_value", { entity_id: RES, value: 36 });
  await nachbau({ soc: x });
  await sleep(1000);
};
await svc("nachbau_handy", "leeren");
check("Wechsel: Reserve nachführen beobachten", (await reserve("beobachten")).type === "create_entry");
await halten4c([25, 36.9, 1], 35.8);
await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
await sleep(2500);
await stoss();
await sleep(1500);
check("Wechsel: im Probelauf keine Warnung, echter Merker und Reserve unberührt", (await achtung(t4c)).length === 0 && (await pushes()).length === 0
  && J((await merker())?.w) === "[25,36.9,1]" && (await res()) === 36, J({ a: await achtung(t4c), p: await pushes(), m: await merker() }));
await nachbau({ soc: 36.4 });
await sleep(1000);
check("Wechsel: wieder aktiv", (await reserve("aktiv")).type === "create_entry");
await sleep(1500);
await stoss();
check("Wechsel: Reserve hat gehalten → angefangene Prüfung vergessen, keine Warnung", (await bis(async () => (await merker())?.w === 0, 15000)) !== null
  && (await achtung(t4c)).length === 0 && (await pushes()).length === 0, J({ a: await achtung(t4c), p: await pushes(), m: await merker() }));
await halten4c([29, 35.8, 2], 35.6);
await stoss();
await reserve("beobachten");
await soc(34);
await reserve("aktiv");
await sleep(1500);
await stoss();
await sleep(2500);
check("Wechsel nach einer Meldung: bleibt gemerkt, keine zweite", J((await merker())?.w) === "[29,35.8,2]" && (await achtung(t4c)).length === 0
  && (await pushes()).length === 0, J({ a: await achtung(t4c), p: await pushes(), m: await merker() }));
await ruhe();

// ---- 4d) Unter dem Startwert, bevor gehalten wird (Z-062, 1.x B-139) ----
async function einschaltAblauf() {  // derselbe Ablauf für 2.0 und 1.x
  const s = {}, t0 = await haJetzt();
  const halt = () => merker().then((m) => [m?.g, m?.i, (m?.s ?? 0) > 0, m?.q]);
  // knapp über dem Startwert eingeschaltet; ein Takt darüber, dann fällt er vor Ablauf der Bestätigung (1 min) darunter
  await svc("input_text", "set_value", { entity_id: WERTE, value: J({ m: 1 }) });
  await nachbau({ soc: 41 });
  await sleep(1000);
  await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
  await bis(async () => (await merker())?.m === "a", 15000);
  await stoss();
  await bis(async () => (await merker())?.ht > 0, 15000);
  s.vorher = await halt();
  await nachbau({ soc: 38.6 });
  for (let i = 0; i < 12 && (await res()) === 20; i++) { await sleep(10000); await stoss(); await sleep(1500); }
  s.gehalten = [await res(), await halt()];
  await svc("input_select", "select_option", { entity_id: STUFE, option: "Aus" });
  await bis(async () => (await res()) === 20 && (await wert(MERKER)) === "", 70000);
  // Startwert im Betrieb von 15 auf 40 gestellt, Ladestand dazwischen
  await svc("input_text", "set_value", { entity_id: WERTE, value: J({ m: 0 }) });
  await svc("input_number", "set_value", { entity_id: START, value: 15 });
  await svc("number", "set_value", { entity_id: RES, value: 15 });
  await nachbau({ soc: 33.4 });
  await sleep(1000);
  await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
  await bis(async () => (await merker())?.m === "a", 15000);
  await stoss();
  await bis(async () => (await merker())?.i === 0, 15000);
  s.bereit = [await res(), await halt()];
  await svc("input_number", "set_value", { entity_id: START, value: 40 });
  await stoss();
  await bis(async () => (await res()) === 33, 15000);
  s.hoeher = [await res(), await halt()];
  await nachbau({ soc: 36 });  // Sonne beim Halten: nicht mit anheben
  await sleep(1000);
  await stoss();
  await sleep(4000);
  s.sonne = [await res(), await halt()];
  await svc("input_select", "select_option", { entity_id: STUFE, option: "Aus" });
  await bis(async () => (await res()) === 15 && (await wert(MERKER)) === "", 70000);
  await sleep(1500);
  s.schreiben = await reserveWerte();
  s.log = rnZeilen(await logbuch(t0));
  return s;
}
const s4d = await einschaltAblauf();
check("knapp über dem Startwert eingeschaltet, vor der Bestätigung darunter: hält beim Ladestand (38)",
  J(s4d.vorher) === J([20, 0, false, 0]) && J(s4d.gehalten) === J([38, [38, 0, true, 38.6]]), J({ v: s4d.vorher, g: s4d.gehalten }));
check("Startwert im Betrieb von 15 auf 40 gestellt: hält beim Ladestand (33)",
  J(s4d.bereit) === J([15, [15, 0, false, 0]]) && J(s4d.hoeher) === J([33, [33, 0, true, 33.4]]), J({ b: s4d.bereit, h: s4d.hoeher }));
check("Sonne beim Halten unter dem Startwert: Reserve steigt nicht mit", J(s4d.sonne) === J([33, [33, 0, true, 33.4]]), J(s4d.sonne));
await ruhe();

// ---- 5) Hinweis „Reserve bleibt verstellt“: Merker „Aktiv“ mit Reserve ≠ vorher, aber niemand führt nach ----
check("Dialog: Reserve nachführen aus", (await reserve("aus")).type === "create_entry");
await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
await svc("number", "set_value", { entity_id: RES, value: 30 });
await svc("input_text", "set_value", { entity_id: MERKER, value: J({ m: "a", v: 20, g: 30, s: 0, q: 0, i: 0, lt: 0, ht: 0, f: 0, n: 0 }) });
// gespeicherte Einstellungen stoßen die Prüfung an (sonst erst im 15-Minuten-Takt); „beobachten“ zählt wie „aus“ als niemand
check("Dialog: Reserve nachführen beobachten (niemand führt nach)", (await reserve("beobachten")).type === "create_entry");
check("Hinweis „Reserve bleibt verstellt“", (await bis(async () => issue("reserve_haengt"), 200000)) !== null, J((await diagAlle()).hinweise));
check("Dialog: Reserve nachführen aktiv", (await reserve("aktiv")).type === "create_entry");
check("aktiv: Hinweis weg", (await bis(async () => !(await issue("reserve_haengt")), 200000)) !== null, J((await diagAlle()).hinweise));
await stoss();
await sleep(5000);
check("aktiv: nichts zu tun (Reserve 30, Merker g 30)", (await res()) === 30 && (await merker())?.g === 30, J({ res: await wert(RES), m: await merker() }));
await svc("input_select", "select_option", { entity_id: STUFE, option: "Aus" });
check("Helfer „Aus“: Reserve von vorher 20", (await bis(async () => (await res()) === 20 && (await wert(MERKER)) === "", 15000)) !== null,
  J({ res: await wert(RES), m: await wert(MERKER) }));
await ruhe();

// ---- 6) Handgeschriebene alte Automation an: 2.0 beobachtet, Hinweis unter „Reparaturen“ ----
check("handgeschriebene angelegt", (await automation("test_hand_reserve", { alias: "Test Hand Reserve",
  triggers: [{ trigger: "state", entity_id: SOC }], conditions: [{ condition: "template", value_template: "{{ false }}" }],
  actions: [{ action: "input_text.set_value", target: { entity_id: MERKER }, data: { value: "" } }] })) === 200);
const HAND = "automation.test_hand_reserve";
check("handgeschriebene an", (await automationAn(HAND, "test_hand_reserve")) !== null, J(await zustand(HAND)));
check("handgeschriebene an: 2.0 wirksam beobachten", (await bis(async () => { const x = await diag(); return x.wirksam === "beobachten" && x.alte_an === 1; }, 10000)) !== null,
  J(await diag()));
check("Hinweis „Reserve nachführen läuft noch“", (await bis(async () => issue("reserve_doppelt"), 200000)) !== null, J((await diagAlle()).hinweise));
check("Hinweis nennt die handgeschriebene", ((await issue("reserve_doppelt"))?.translation_placeholders?.reserve_links || "").includes(HAND));
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "reserve" });
check("Dialog nennt sie („Gerade an“)", (f.description_placeholders?.alte_rn || "").includes(HAND), J(f.description_placeholders));
await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { reserve_stufe: "aktiv", entitaeten: { rn_reserve: RES }, notstrom: {}, einstellungen: {} });
await svc("automation", "turn_off", { entity_id: HAND });
check("handgeschriebene aus: Hinweis weg", (await bis(async () => !(await issue("reserve_doppelt")), 30000)) !== null);
check("handgeschriebene aus: wirksam aktiv", (await diag()).wirksam === "aktiv", J(await diag()));
await ha.fetchWithAuth("/api/config/automation/config/test_hand_reserve", { method: "DELETE" });

// ---- 7) Derselbe Ablauf wie 4) mit dem Blueprint von 1.x: gleiche Schreibvorgänge, gleiches Logbuch ----
check("Dialog: Reserve nachführen aus", (await reserve("aus")).type === "create_entry");
await ruhe();
fs.mkdirSync(BP, { recursive: true });
fs.writeFileSync(path.join(BP, "akku_reserve_nachfuehren.yaml"), bp1x("akku_reserve_nachfuehren.yaml"));
await svc("automation", "reload");
const EIN = { soc_entity: SOC, reserve_entity: RES, stage_entity: STUFE, start_entity: START, floor_entity: UNTER, memo_entity: MERKER,
  values_entity: WERTE, mode_entity: MODUS, hold_entity: HALTEN, hold_before_entity: VORHER, dis_memo_entity: EB_MERKER,
  cal_active_entity: KALIB, backup_entities: [], grid_status_entities: [], margin: 1, confirm_minutes: 10, reserve_max: 95,
  notify_actions: [{ action: "notify.mobile_app_testhandy", data: { title: "{{ title }}", message: "{{ message }}" } }] };
check("alte Automation angelegt", (await automation("test_alte_reserve", { alias: "Test alte Reserve",
  use_blueprint: { path: "test/akku_reserve_nachfuehren.yaml", input: EIN } })) === 200);
const ALT = "automation.test_alte_reserve";
check("alte Automation an", (await automationAn(ALT, "test_alte_reserve")) !== null, J(await zustand(ALT)));
check("Dialog: aus ohne Notstromreserve", (await reserve("aus", {})).type === "create_entry");
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "reserve" });
check("Dialog: Vorgaben aus der alten Automation (Notstromreserve, Ladestand), nennt sie", vorschlag(f.data_schema, "rn_reserve") === RES
  && vorschlag(f.data_schema, "rn_soc") === SOC && (f.description_placeholders?.alte_rn || "").includes(ALT),
  J({ r: vorschlag(f.data_schema, "rn_reserve"), s: vorschlag(f.data_schema, "rn_soc"), alte: f.description_placeholders }));
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { reserve_stufe: "aus", entitaeten: { rn_reserve: RES }, notstrom: {}, einstellungen: {} });
check("Dialog: aus gespeichert", f.type === "create_entry", J(f.errors));
const s7 = await ablauf();
check("1.x: gleiche Zwischenstände, Schreibvorgänge und Logbuch wie 2.0", J(s7) === J(s4), J({ bp: s7, neu: s4 }));
await ruhe();
const s7b = await leckAblauf();
check("1.x: „entlädt trotz Reserve“ gleich wie 2.0 (Prüfung, Logbuch, Meldung, Schreibvorgänge)", J(s7b) === J(s4b), J({ bp: s7b, neu: s4b }));
await ruhe();
const s7d = await einschaltAblauf();
check("1.x: Einschalten knapp über dem Startwert und höher gestellter Startwert gleich wie 2.0", J(s7d) === J(s4d), J({ bp: s7d, neu: s4d }));
await svc("automation", "turn_off", { entity_id: ALT });
await ruhe();

// ---- 8) Kennung der Logbuch-Zeilen (Z-183), mit der Reserve, die eine Zeile nennt ----
const K = await kennungen(ha, check, t3, [STUFE]);
const mitWert = K.filter((e) => /→ \d+ %/.test(e.message)), soll = (e) => Number(/→ (\d+) %/.exec(e.message)[1]);
check("Kennung: Reserve als Zahl", mitWert.length > 0 && mitWert.every((e) => e.reserve === soll(e)), J(mitWert.map((e) => [e.reserve, e.message])));
check("Kennung: „hält ab jetzt“ im Probelauf = „hätte“, aktiv = Eingriff, „ausgeschaltet“ zählt nicht",
  K.some((e) => /^hält ab jetzt/.test(e.message) && e.art === "haette") && K.some((e) => /^hält ab jetzt/.test(e.message) && e.art === "eingriff")
  && K.filter((e) => /^ausgeschaltet · Reserve wieder/.test(e.message)).every((e) => e.art === "info"), J(K.map((e) => [e.art, e.message.slice(0, 50)])));

// ---- aufräumen ----
await ha.fetchWithAuth("/api/config/automation/config/test_alte_reserve", { method: "DELETE" });
fs.rmSync(path.join(BP, "akku_reserve_nachfuehren.yaml"), { force: true });
await svc("automation", "reload");
await reserve("aus");
ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
