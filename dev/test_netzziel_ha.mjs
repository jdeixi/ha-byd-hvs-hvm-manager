// Baustein 3 im Wegwerf-HA (Z-034): „Netzziel“ (Spitzen kappen und Einspeisen) der Integration mit den Helfern von 1.x.
//   sh dev/wegwerf_ha.sh <Ordner> start mit-alt ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_netzziel_ha.mjs <Ordner>
// Prüft: Dialog „Netzziel“ (unvollständig ohne Wechselrichter, gespeichert), Stufe aus tut nichts, Probelauf „Nur beobachten“
// (ganzer Ablauf nur „würde“, der Nachbau-Wechselrichter bleibt unberührt), Aktiv beim Einspeisen (manual, 1500 W, Merker,
// Logbuch; Ladestand erreicht → 20 W, auto, Zeitfenster fertig), Stufe der Integration auf „aus“ mitten im Einspeisen (der
// Wechselrichter behält den Wert wie in 1.x, Hinweis „niemand stellt zurück“; wieder „aktiv“ mit Stufen-Helfer „Aus“ räumt
// auf), Zurückstellen scheitert am Web-Zugang (Merker „weg“, neuer Versuch, danach ein „beendet“), Aktiv beim Spitzen kappen
// (−300 W, gelöst 4 % darüber), handgeschriebene alte Automation an (nur beobachten, Hinweis). Zum Schluss derselbe Ablauf
// wie beim Einspeisen mit dem Blueprint von 1.x: gleiche Werte am Wechselrichter, gleicher Merker, gleiches Logbuch.
// Dazu B-082 (1.x v1.44.7): ein Wert gilt nur als gesetzt, wenn er passt oder sich beim Schreiben bewegt hat und kein
// harmloser Wert (0–200 W) ist – vier Fälle (verlorener Schreibbefehl vom Parkwert, Wechselrichter nimmt höchstens
// 1000 W, Leistung geändert und verloren, Spitzen kappen Stufe 2 verloren), mit 2.0 und mit dem Blueprint von 1.x gleich.
// Dauert etwa 60 Minuten.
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
const zustand = async (id) => (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id === id);
const wert = async (id) => (await zustand(id))?.state;
const bis = async (fn, ms = 15000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { const v = await fn(); if (v) return v; await sleep(300); } return null; };
const nachbau = (d) => svc("fronius_modbus", "nachbau_setzen", d);
const logbuch = async (seit) => (await ha.callWS({ type: "logbook/get_events", start_time: seit })).map((e) => e.message || "");
const vorlage = async (t) => (await (await ha.fetchWithAuth("/api/template", { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ template: t }) })).text()).trim();
const haJetzt = () => vorlage("{{ utcnow().isoformat() }}");

const SM = "select.nachbau_wr_speicher_steuermodus", NL = "number.nachbau_wr_netz_ladeleistung";
const NE = "number.nachbau_wr_netz_entladeleistung", SOC = "sensor.nachbau_wr_ladestand";
const OPT = "select.nachbau_wr_eigenverbrauchs_optimierung", ZE = "number.nachbau_wr_ziel_einspeisung";
const SCHREIB = "sensor.nachbau_wr_schreiben";
const MODUS = "input_select.akku_modus", HALTEN = "input_boolean.akku_laden_halten";
const K_STUFE = "input_select.akku_lastspitzen", K_WERTE = "input_text.akku_lastspitzen_werte";
const F_STUFE = "input_select.akku_einspeisen", F_WERTE = "input_text.akku_einspeisen_werte";
const MERKER = "input_text.akku_netzziel_merker";
const M0 = { w: 0, s: "", p: 0, k: 0, f: 0, b: 0, r: 0 };

// ---- Vorbereitung: 1.x aus, Eintrag, Helfer wie in 1.x ----
for (const alt of await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_logger" })) {
  if (!alt.disabled_by) await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
}
const eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);
const diagAlle = async () => (await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${eintrag.entry_id}`)).json()).data;
const diag = async () => (await diagAlle()).netzziel;

const HELFER = [  // wie fronius-gen24/akku_steuerung_helfer.yaml von 1.x
  ["input_select", { name: "akku_modus", options: ["Automatik", "Laden aus Netz", "Entladen"] }],
  ["input_select", { name: "akku_lastspitzen", options: ["Aus", "Nur beobachten", "Aktiv"] }],
  ["input_select", { name: "akku_einspeisen", options: ["Aus", "Nur beobachten", "Aktiv"] }],
  ["input_boolean", { name: "akku_laden_halten" }],
  ["input_text", { name: "akku_lastspitzen_werte", max: 160 }],
  ["input_text", { name: "akku_einspeisen_werte", max: 160 }],
  ["input_text", { name: "akku_netzziel_merker", max: 160 }],
];
for (const [dom, cfg] of HELFER) {
  if (!(await zustand(`${dom}.${cfg.name}`))) await ha.callWS({ type: `${dom}/create`, ...cfg });
}
check("Helfer wie in 1.x da", (await bis(async () => (await zustand(K_STUFE)) && (await zustand(F_STUFE)) && (await zustand(MERKER))
  && (await zustand(K_WERTE)) && (await zustand(F_WERTE)) && (await zustand(HALTEN)), 10000)) !== null);
check("Nachbau: Optimierung und Ziel-Einspeisung da", (await bis(async () => (await zustand(OPT)) && (await zustand(ZE)), 10000)) !== null);

async function optionen(schritt, eingabe) {
  let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: schritt });
  if (f.type !== "form") return f;
  return ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, eingabe);
}
const WR = { st_steuermodus: SM, st_netz_laden: NL, st_netz_entladen: NE, st_soc: SOC };
const steuerung = (stufe) => optionen("steuerung", { steuerung_stufe: stufe, steuerung_ziel: "mobile_app_testhandy", wechselrichter: WR, helfer: {},
  erweitert: { st_opt_auto: "auto", st_opt_laden: "charge_from_grid", st_opt_entladen: "discharge_to_grid", st_opt_sperren: "block_discharging" } });
const NZ_WR = { nz_optimierung: OPT, nz_einspeisung: ZE };
const netzziel = (stufe) => optionen("netzziel", { netzziel_stufe: stufe, wechselrichter: NZ_WR, sonne: { nz_prognose_min: 25 }, entitaeten: {} });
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
const nzZeilen = (log) => log.filter((m) => /^(speist|holt|beendet|setzt aus|nur beobachtet)/.test(m));
const wr = async () => ({ opt: await wert(OPT), ze: await wert(ZE) });
const liste = async () => (await zustand(SCHREIB))?.attributes?.liste || [];
// Einspeise-Zeitfenster: seit einer Minute, noch 40 Minuten – in der Ortszeit von HA
const fwerte = async () => {
  const [a, e, m] = (await vorlage("{{ (now() - timedelta(minutes=1)).strftime('%H:%M') }}|{{ (now() + timedelta(minutes=40)).strftime('%H:%M') }}|{{ now().month }}")).split("|");
  return { a, e, s: 45, p: 1500, m: [Number(m)] };
};
const monat = async () => Number(await vorlage("{{ now().month }}"));

async function ruhe() {  // nichts läuft: beide Stufen-Helfer „Aus“, Merker leer (alles 0), Wechselrichter auto / 20 W
  await svc("input_select", "select_option", { entity_id: K_STUFE, option: "Aus" });
  await svc("input_select", "select_option", { entity_id: F_STUFE, option: "Aus" });
  await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
  await svc("input_boolean", "turn_off", { entity_id: HALTEN });
  await svc("input_text", "set_value", { entity_id: K_WERTE, value: "" });
  await svc("input_text", "set_value", { entity_id: F_WERTE, value: "" });
  await svc("input_text", "set_value", { entity_id: MERKER, value: J(M0) });
  await nachbau({ fehler: false, weg: false, web_fehler: false, web_tot: false, ziel_verlieren: 0, ziel_max: 0, nachlauf: 4,
    soc: 60, modus: "auto", optimierung: "auto", einspeisung: 20, liste_leeren: true });
  await sleep(1500);
}

// sauber anfangen
await ha.fetchWithAuth("/api/config/automation/config/test_alte_netzziel", { method: "DELETE" });
await ha.fetchWithAuth("/api/config/automation/config/test_hand_netzziel", { method: "DELETE" });
check("Dialog „Akku-Steuerung“ (aus) mit Wechselrichter", (await steuerung("aus")).type === "create_entry");
await ruhe();

// ---- 1) Dialog „Netzziel“: ohne Wechselrichter unvollständig ----
let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
check("Menü hat „Netzziel“", (f.menu_options || []).includes("netzziel"), J(f.menu_options));
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "netzziel" });
check("Dialog zeigt sich (alte: –)", f.type === "form" && f.description_placeholders?.alte_nz === "–", J(f.description_placeholders));
const e1 = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { netzziel_stufe: "aktiv", wechselrichter: {}, sonne: { nz_prognose_min: 25 }, entitaeten: {} });
check("ohne Optimierung und Ziel-Einspeisung: „unvollständig“", e1.type === "form" && e1.errors?.base === "netzziel_unvollstaendig", J(e1.errors));
check("Dialog „Netzziel“ (aus) gespeichert", (await netzziel("aus")).type === "create_entry");
const opt1 = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
const o1 = (await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${opt1.entry_id}`)).json()).data;
check("Diagnose hat „netzziel“", !!o1.netzziel, J(Object.keys(o1)));

// ---- 2) Stufe „aus“: nichts läuft, auch wenn es etwas zu tun gäbe ----
let d = await diag();
check("Stufe aus: Netzziel läuft nicht", d && d.laeuft === false && d.stufe === "aus", J(d));
await svc("input_text", "set_value", { entity_id: F_WERTE, value: J(await fwerte()) });
await svc("input_select", "select_option", { entity_id: F_STUFE, option: "Aktiv" });
await sleep(75000);
check("Stufe aus: nach über einer Minute nichts geschrieben", (await liste()).length === 0 && J(await merker()) === J(M0)
  && (await wert(OPT)) === "auto", J({ l: await liste(), m: await merker(), wr: await wr() }));
await ruhe();

// ---- 3) Probelauf „Nur beobachten“: der ganze Ablauf nur „würde“ ----
check("Dialog: Netzziel beobachten", (await netzziel("beobachten")).type === "create_entry");
await sleep(1500);
d = await diag();
check("Beobachten: läuft, wirksam beobachten", d.laeuft && d.wirksam === "beobachten", J(d));
const nm = async (id) => (await zustand(id)).attributes.friendly_name || id;
const nOPT = await nm(OPT), nZE = await nm(ZE);
const wuerde = (log) => log.filter((m) => m.startsWith("Nur beobachten – würde"));
const t3 = await haJetzt();
const fw3 = await fwerte();
await svc("input_text", "set_value", { entity_id: F_WERTE, value: J(fw3) });
await svc("input_select", "select_option", { entity_id: F_STUFE, option: "Aktiv" });
const f3 = `speist 1500 W ein, bis 45 % oder ${fw3.e} (Ladestand 60 %) (nur beobachtet)`;
await bis(async () => nzZeilen(await logbuch(t3)).includes(f3), 140000);
await sleep(3000);
let log = await logbuch(t3);
check("Probelauf: „speist 1500 W ein …“ im Logbuch", J(nzZeilen(log)) === J([f3]), J(nzZeilen(log)));
check("Probelauf: „würde“ manual, dann 1500 W", wuerde(log).some((m) => m.includes(`würde ${nOPT} auf „manual“`))
  && wuerde(log).some((m) => m.includes(`würde ${nZE} auf „1500“`)), J(wuerde(log)));
check("Probelauf: Wechselrichter und Merker unberührt", (await liste()).length === 0 && (await wert(OPT)) === "auto"
  && J(await merker()) === J(M0), J({ l: await liste(), wr: await wr(), m: await merker() }));
const t3b = await haJetzt();
await svc("input_select", "select_option", { entity_id: F_STUFE, option: "Aus" });
await bis(async () => nzZeilen(await logbuch(t3b)).length > 0, 140000);
await sleep(3000);
log = await logbuch(t3b);
check("Probelauf Ende: „beendet“ im Logbuch", J(nzZeilen(log)) === J(["beendet, Eigenverbrauch wieder automatisch (2.0 beobachtet)"]), J(nzZeilen(log)));
check("Probelauf Ende: „würde“ 20 W, dann auto", wuerde(log).some((m) => m.includes(`würde ${nZE} auf „20“`))
  && wuerde(log).some((m) => m.includes(`würde ${nOPT} auf „auto“`)), J(wuerde(log)));
check("Probelauf Ende: Wechselrichter weiter unberührt", (await liste()).length === 0 && (await wert(OPT)) === "auto", J(await liste()));
await netzziel("aus");
await ruhe();

// ---- 4) Aktiv beim Einspeisen ----
check("Dialog: Netzziel aktiv", (await netzziel("aktiv")).type === "create_entry");
await sleep(1500);
d = await diag();
check("Aktiv: wirksam aktiv", d.wirksam === "aktiv", J(d));
async function ablauf() {  // derselbe Ablauf für 2.0 und 1.x
  const s = {};
  s.t = await haJetzt();
  s.fw = await fwerte();
  await svc("input_text", "set_value", { entity_id: F_WERTE, value: J(s.fw) });
  await svc("input_select", "select_option", { entity_id: F_STUFE, option: "Aktiv" });
  s.an = (await bis(async () => (await wert(OPT)) === "manual" && (await wert(ZE)) === "1500.0" && (await merker())?.s === "ok", 150000)) !== null;
  await sleep(2000);
  s.wr1 = await wr();
  s.m1 = await merker();
  await nachbau({ soc: 44 });  // Ladestand erreicht
  s.aus = (await bis(async () => (await merker())?.w === 0 && (await wert(OPT)) === "auto", 150000)) !== null;
  await sleep(2000);
  s.wr2 = await wr();
  s.m2 = await merker();
  s.liste = await liste();
  s.log = nzZeilen(await logbuch(s.t));
  return s;
}
const s4 = await ablauf();
check("Einspeisen: manual, 1500 W", s4.an && J(s4.wr1) === J({ opt: "manual", ze: "1500.0" }), J(s4.wr1));
check("Einspeisen: Merker w 1500, s ok", J(s4.m1) === J({ ...M0, w: 1500, s: "ok" }), J(s4.m1));
check("Ziel erreicht: auto, Ziel-Einspeisung nicht lesbar", s4.aus && J(s4.wr2) === J({ opt: "auto", ze: "unavailable" }), J(s4.wr2));
check("Ziel erreicht: Merker leer, Zeitfenster als fertig gemerkt", s4.m2?.w === 0 && s4.m2?.s === "" && s4.m2?.f > 0 && s4.m2?.p === 0, J(s4.m2));
check("Wechselrichter: manual, 1500, 20, auto", J(s4.liste) === J([["optimierung", "manual"], ["ziel_einspeisung", 1500], ["ziel_einspeisung", 20],
  ["optimierung", "auto"]]), J(s4.liste));
check("Logbuch: speist, beendet", J(s4.log) === J([`speist 1500 W ein, bis 45 % oder ${s4.fw.e} (Ladestand 60 %)`,
  "beendet, Eigenverbrauch wieder automatisch"]), J(s4.log));
await ruhe();

// ---- 5) Stufe der Integration auf „aus“ mitten im Einspeisen: der Wechselrichter behält den Wert (wie 1.x) ----
await svc("input_text", "set_value", { entity_id: F_WERTE, value: J(await fwerte()) });
await svc("input_select", "select_option", { entity_id: F_STUFE, option: "Aktiv" });
check("Übergang: speist ein", (await bis(async () => (await wert(ZE)) === "1500.0" && (await merker())?.s === "ok", 150000)) !== null, J(await wr()));
check("Übergang: Stufe aus", (await netzziel("aus")).type === "create_entry");
await sleep(75000);
check("Übergang: Wechselrichter behält manual 1500 W, Merker bleibt", J(await wr()) === J({ opt: "manual", ze: "1500.0" })
  && (await merker())?.w === 1500, J({ wr: await wr(), m: await merker() }));
check("Übergang: Hinweis „Netzziel: niemand stellt zurück“", (await bis(async () => issue("netzziel_haengt"), 200000)) !== null,
  J((await diagAlle()).hinweise));
const t5 = await haJetzt();
await svc("input_select", "select_option", { entity_id: F_STUFE, option: "Aus" });
check("Übergang: wieder aktiv", (await netzziel("aktiv")).type === "create_entry");
check("Übergang: räumt auf (auto, Merker leer)", (await bis(async () => (await wert(OPT)) === "auto" && (await merker())?.w === 0, 150000)) !== null,
  J({ wr: await wr(), m: await merker() }));
await sleep(2000);
check("Übergang: Logbuch „beendet“", J(nzZeilen(await logbuch(t5))) === J(["beendet, Eigenverbrauch wieder automatisch"]), J(nzZeilen(await logbuch(t5))));
check("Übergang: Hinweis weg", (await bis(async () => !(await issue("netzziel_haengt")), 200000)) !== null);
await ruhe();

// ---- 5b) Zurückstellen scheitert (Web-Zugang): Merker „weg“, neuer Versuch jede Minute, danach genau ein „beendet“ ----
await svc("input_text", "set_value", { entity_id: F_WERTE, value: J(await fwerte()) });
await svc("input_select", "select_option", { entity_id: F_STUFE, option: "Aktiv" });
check("Fehler: speist ein", (await bis(async () => (await wert(ZE)) === "1500.0" && (await merker())?.s === "ok", 150000)) !== null, J(await wr()));
const t5b = await haJetzt();
await nachbau({ web_fehler: true });
await svc("input_select", "select_option", { entity_id: F_STUFE, option: "Aus" });
check("Fehler: Merker „weg“, Wechselrichter bleibt manual 1500 W", (await bis(async () => (await merker())?.s === "weg", 150000)) !== null
  && J(await wr()) === J({ opt: "manual", ze: "1500.0" }), J({ wr: await wr(), m: await merker() }));
await sleep(65000);
check("Fehler: noch kein „beendet“, weiter manual", nzZeilen(await logbuch(t5b)).length === 0 && (await wert(OPT)) === "manual",
  J({ log: nzZeilen(await logbuch(t5b)), wr: await wr() }));
await nachbau({ web_fehler: false });
check("Fehler behoben: räumt auf (auto, Merker leer)", (await bis(async () => (await wert(OPT)) === "auto" && (await merker())?.w === 0, 150000)) !== null,
  J({ wr: await wr(), m: await merker() }));
await sleep(2000);
check("Fehler behoben: genau ein „beendet“", J(nzZeilen(await logbuch(t5b))) === J(["beendet, Eigenverbrauch wieder automatisch"]),
  J(nzZeilen(await logbuch(t5b))));
await ruhe();

// ---- 6) Aktiv beim Spitzen kappen: −300 W unter 30 %, gelöst erst ab 34 % ----
const t6 = await haJetzt();
await nachbau({ soc: 25 });
await svc("input_text", "set_value", { entity_id: K_WERTE, value: J({ ka: 1, k: [[30, 300], [20, 600], [10, 900]], m: [await monat()] }) });
await svc("input_select", "select_option", { entity_id: K_STUFE, option: "Aktiv" });
check("Spitzen kappen: manual, −300 W, Stufe 1", (await bis(async () => (await wert(ZE)) === "-300.0" && (await merker())?.s === "ok"
  && (await merker())?.k === 1, 150000)) !== null, J({ wr: await wr(), m: await merker() }));
await nachbau({ soc: 32 });
await sleep(75000);
check("Spitzen kappen: bei 32 % noch an", J(await wr()) === J({ opt: "manual", ze: "-300.0" }), J({ wr: await wr(), m: await merker() }));
await nachbau({ soc: 35 });
check("Spitzen kappen: ab 34 % gelöst (auto, Merker leer)", (await bis(async () => (await wert(OPT)) === "auto" && (await merker())?.w === 0
  && (await merker())?.k === 0, 150000)) !== null, J({ wr: await wr(), m: await merker() }));
await sleep(2000);
check("Spitzen kappen: Logbuch holt, beendet", J(nzZeilen(await logbuch(t6))) === J(["holt 300 W aus dem Netz (Ladestand 25 %)",
  "beendet, Eigenverbrauch wieder automatisch"]), J(nzZeilen(await logbuch(t6))));
await ruhe();

// ---- 6b) B-082 (1.x v1.44.7): derselbe Ablauf für 2.0 und für den Blueprint von 1.x (Abschnitt 8) ----
async function b082() {
  const o = {}, lage = async () => ({ wr: await wr(), m: await merker(), liste: await liste() });
  const fall = async (t, ohne = "") => ({ ...(await lage()), log: nzZeilen(await logbuch(t)).map((x) => (ohne ? x.replace(ohne, "HH:MM") : x)) });
  // e1: Einspeisen vom Parkwert 20 W, der erste Schreibbefehl geht verloren → noch einmal, 1500 W
  let t = await haJetzt(), fw = await fwerte();
  await nachbau({ ziel_verlieren: 1 });
  await svc("input_text", "set_value", { entity_id: F_WERTE, value: J(fw) });
  await svc("input_select", "select_option", { entity_id: F_STUFE, option: "Aktiv" });
  o.e1an = (await bis(async () => (await wert(ZE)) === "1500.0" && (await merker())?.s === "ok", 300000)) !== null;
  await sleep(70000);  // eine Minute mehr: kein „setzt aus“
  o.e1 = await fall(t, fw.e);
  await ruhe();
  // e2: der Wechselrichter nimmt höchstens 1000 W → bleibt bei 1000 W, kein weiterer Schreibbefehl, kein „von Hand“
  t = await haJetzt(); fw = await fwerte();
  await nachbau({ ziel_max: 1000 });
  await svc("input_text", "set_value", { entity_id: F_WERTE, value: J(fw) });
  await svc("input_select", "select_option", { entity_id: F_STUFE, option: "Aktiv" });
  o.e2an = (await bis(async () => (await wert(ZE)) === "1000.0" && (await merker())?.s === "ok", 300000)) !== null;
  await sleep(150000);
  o.e2 = await fall(t, fw.e);
  await ruhe();
  // e3: Einspeisen läuft mit 1500 W, Leistung → 1000 W, der erste Schreibbefehl geht verloren → noch einmal, 1000 W
  fw = await fwerte();
  await svc("input_text", "set_value", { entity_id: F_WERTE, value: J(fw) });
  await svc("input_select", "select_option", { entity_id: F_STUFE, option: "Aktiv" });
  o.e3vor = (await bis(async () => (await wert(ZE)) === "1500.0" && (await merker())?.s === "ok", 300000)) !== null;
  t = await haJetzt();
  await nachbau({ ziel_verlieren: 1, liste_leeren: true });
  await svc("input_text", "set_value", { entity_id: F_WERTE, value: J({ ...fw, p: 1000 }) });
  o.e3an = (await bis(async () => (await wert(ZE)) === "1000.0" && (await merker())?.w === 1000 && (await merker())?.s === "ok", 300000)) !== null;
  await sleep(2000);
  o.e3 = await fall(t, fw.e);
  await ruhe();
  // e5: Spitzen kappen läuft mit −300 W, Ladestand 18 % (Stufe 2), der erste Schreibbefehl geht verloren → noch einmal, −600 W
  await nachbau({ soc: 25 });
  await svc("input_text", "set_value", { entity_id: K_WERTE, value: J({ ka: 1, k: [[30, 300], [20, 600], [10, 900]], m: [await monat()] }) });
  await svc("input_select", "select_option", { entity_id: K_STUFE, option: "Aktiv" });
  o.e5vor = (await bis(async () => (await wert(ZE)) === "-300.0" && (await merker())?.s === "ok" && (await merker())?.k === 1, 300000)) !== null;
  t = await haJetzt();
  await nachbau({ ziel_verlieren: 1, liste_leeren: true, soc: 18 });
  o.e5an = (await bis(async () => (await wert(ZE)) === "-600.0" && (await merker())?.k === 2 && (await merker())?.s === "ok", 300000)) !== null;
  await sleep(2000);
  o.e5 = await fall(t);
  await ruhe();
  return o;
}
const b6 = await b082();
const M_OK = (w, k = 0) => J({ ...M0, w, s: "ok", k });
check("B-082 e1: vom Parkwert, erster Schreibbefehl verloren → noch einmal, 1500 W", b6.e1an && J(b6.e1.wr) === J({ opt: "manual", ze: "1500.0" })
  && J(b6.e1.m) === M_OK(1500), J(b6.e1));
check("B-082 e1: Wechselrichter manual, verloren, 1500", J(b6.e1.liste) === J([["optimierung", "manual"], ["ziel_einspeisung verloren", 1500],
  ["ziel_einspeisung", 1500]]), J(b6.e1.liste));
check("B-082 e1: genau ein „speist 1500 W ein“, kein „setzt aus“", J(b6.e1.log) === J(["speist 1500 W ein, bis 45 % oder HH:MM (Ladestand 60 %)"]),
  J(b6.e1.log));
check("B-082 e2: nimmt höchstens 1000 W → bleibt dabei, Merker ok ohne „von Hand“", b6.e2an && J(b6.e2.wr) === J({ opt: "manual", ze: "1000.0" })
  && J(b6.e2.m) === M_OK(1500), J(b6.e2));
check("B-082 e2: genau ein Schreibbefehl, ein „speist“", J(b6.e2.liste) === J([["optimierung", "manual"], ["ziel_einspeisung", 1500]])
  && J(b6.e2.log) === J(["speist 1500 W ein, bis 45 % oder HH:MM (Ladestand 60 %)"]), J(b6.e2));
check("B-082 e3: 1500 → 1000 W, erster Schreibbefehl verloren → noch einmal", b6.e3vor && b6.e3an && J(b6.e3.m) === M_OK(1000)
  && J(b6.e3.liste) === J([["ziel_einspeisung verloren", 1000], ["ziel_einspeisung", 1000]]), J(b6.e3));
check("B-082 e3: genau ein „speist 1000 W ein“", J(b6.e3.log) === J(["speist 1000 W ein, bis 45 % oder HH:MM (Ladestand 60 %)"]), J(b6.e3.log));
check("B-082 e5: Spitzen kappen Stufe 2, erster Schreibbefehl verloren → noch einmal, −600 W", b6.e5vor && b6.e5an
  && J(b6.e5.m) === M_OK(-600, 2) && J(b6.e5.liste) === J([["ziel_einspeisung verloren", -600], ["ziel_einspeisung", -600]]), J(b6.e5));
check("B-082 e5: genau ein „holt 600 W“", J(b6.e5.log) === J(["holt 600 W aus dem Netz (Ladestand 18 %)"]), J(b6.e5.log));

// ---- 7) Handgeschriebene alte Automation an: 2.0 beobachtet, Hinweis unter „Reparaturen“ ----
check("handgeschriebene angelegt", (await automation("test_hand_netzziel", { alias: "Test Hand Netzziel",
  triggers: [{ trigger: "state", entity_id: SOC }], conditions: [{ condition: "template", value_template: "{{ false }}" }],
  actions: [{ action: "input_text.set_value", target: { entity_id: MERKER }, data: { value: "" } }] })) === 200);
const HAND = "automation.test_hand_netzziel";
check("handgeschriebene an", (await automationAn(HAND, "test_hand_netzziel")) !== null, J(await zustand(HAND)));
check("handgeschriebene an: 2.0 wirksam beobachten", (await bis(async () => { const x = await diag(); return x.wirksam === "beobachten" && x.alte_an === 1; }, 10000)) !== null,
  J(await diag()));
const i7 = await bis(async () => issue("netzziel_doppelt"), 200000);
check("Hinweis „Spitzen kappen und Einspeisen läuft noch“", !!i7, J((await diagAlle()).hinweise));
check("Hinweis nennt die handgeschriebene", ((await issue("netzziel_doppelt"))?.translation_placeholders?.netzziel_links || "").includes(HAND));
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "netzziel" });
check("Dialog nennt sie („Gerade an“)", (f.description_placeholders?.alte_nz || "").includes(HAND), J(f.description_placeholders));
await svc("automation", "turn_off", { entity_id: HAND });
check("handgeschriebene aus: Hinweis weg", (await bis(async () => !(await issue("netzziel_doppelt")), 30000)) !== null);
check("handgeschriebene aus: wirksam aktiv", (await diag()).wirksam === "aktiv", J(await diag()));
await ha.fetchWithAuth("/api/config/automation/config/test_hand_netzziel", { method: "DELETE" });

// ---- 8) Derselbe Ablauf wie 4) mit dem Blueprint von 1.x ----
await netzziel("aus");
await ruhe();
fs.mkdirSync(BP, { recursive: true });
fs.writeFileSync(path.join(BP, "fronius_akku_netzziel.yaml"), bp1x("fronius_akku_netzziel.yaml"));
await svc("automation", "reload");
const EIN = { optimisation_entity: OPT, feed_target_entity: ZE, storage_mode_entity: SM, soc_entity: SOC, peak_stage_entity: K_STUFE,
  peak_values_entity: K_WERTE, feed_stage_entity: F_STUFE, feed_values_entity: F_WERTE, memo_entity: MERKER, mode_entity: MODUS,
  hold_entity: HALTEN };
check("alte Automation angelegt", (await automation("test_alte_netzziel", { alias: "Test alte Netzziel",
  use_blueprint: { path: "test/fronius_akku_netzziel.yaml", input: EIN } })) === 200);
const ALT = "automation.test_alte_netzziel";
check("alte Automation an", (await automationAn(ALT, "test_alte_netzziel")) !== null, J(await zustand(ALT)));
const s8 = await ablauf();
const ohneZeit = (s) => J({ ...s, t: 0, fw: 0, m2: { ...s.m2, f: s.m2?.f > 0 }, log: s.log.map((x) => x.replace(s.fw.e, "HH:MM")) });
check("1.x: gleicher Ablauf wie 2.0 (Wechselrichter, Merker, Logbuch)", ohneZeit(s8) === ohneZeit(s4), J({ bp: s8, neu: s4 }));
await ruhe();
const b8 = await b082();
for (const e of ["e1", "e2", "e3", "e5"]) {
  const an = Object.keys(b6).filter((k) => k.startsWith(e) && k !== e);
  check(`1.x: B-082 ${e} wie 2.0`, J(b8[e]) === J(b6[e]) && an.every((k) => b8[k] === b6[k]), J({ bp: b8[e], neu: b6[e], an: an.map((k) => [k, b8[k], b6[k]]) }));
}
await svc("automation", "turn_off", { entity_id: ALT });
await ruhe();

// ---- aufräumen ----
await ha.fetchWithAuth("/api/config/automation/config/test_alte_netzziel", { method: "DELETE" });
fs.rmSync(path.join(BP, "fronius_akku_netzziel.yaml"), { force: true });
await svc("automation", "reload");
await netzziel("aus");
ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
