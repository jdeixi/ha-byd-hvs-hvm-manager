// Z-064 im Wegwerf-HA: „Reserve nachführen“ mit der Notstromreserve eines anderen Wechselrichters (Nachbau fremd_wr).
//   OHNE_FM=1 sh dev/wegwerf_ha.sh <Ordner> start mit-alt ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_reserve_fremd_ha.mjs <Ordner>
// Prüft im Dialog: Zahl nicht in % → abgelehnt; fremde %-Zahl „Aktiv“ nur mit Häkchen; GoodWe (Hersteller des Geräts) nie
// „Aktiv“, „Nur beobachten“ geht; leer ohne Reserve von Laden & Halten → unvollständig. Im Betrieb: derselbe Ablauf wie in
// test_reserve_ha (halten, zweimal senken, Pause bei Laden & Halten, PV → Startwert, „Aus“ → Reserve von vorher), nur an
// der fremden Zahl – mit OHNE_FM=1 ganz ohne fronius_modbus. Zum Schluss: GoodWe-Reserve mit „Aktiv“ direkt in den Optionen
// (wie nach einem Umzug von 1.x) → bleibt bei „Nur beobachten“, schreibt nichts, eine Warnung im Protokoll.
// Startet den Container einmal neu. Nur Testdaten.
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CONTAINER = process.env.HA_CONTAINER || "zwei-null-ha";
const NEU = "byd_hvs_manager";
const dir = process.argv[2];
if (!dir) { console.error("Ordner des Wegwerf-HA fehlt"); process.exit(2); }
let ok = 0, fail = 0;
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} ${name}${info !== "" ? `  (${info})` : ""}`); return cond; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const J = (x) => JSON.stringify(x);

let ha;
async function verbinden() {
  for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 180) process.exit(2); await sleep(1000); }
  const h = await haTest(dir);
  for (let i = 0; i < 120; i++) { if ((await h.callWS({ type: "get_config" })).state === "RUNNING") break; await sleep(1000); }
  return h;
}
ha = await verbinden();
const svc = (domain, service, service_data = {}) => ha.callWS({ type: "call_service", domain, service, service_data });
const alle = () => ha.callWS({ type: "get_states" });
const zustand = async (id) => (await alle()).find((s) => s.entity_id === id);
const wert = async (id) => (await zustand(id))?.state;
const bis = async (fn, ms = 15000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { const v = await fn(); if (v) return v; await sleep(300); } return null; };
const logbuch = async (seit) => (await ha.callWS({ type: "logbook/get_events", start_time: seit })).map((e) => e.message || "");
const haJetzt = async () => (await (await ha.fetchWithAuth("/api/template", { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ template: "{{ utcnow().isoformat() }}" }) })).text()).trim();
const fremd = (d) => svc("fremd_wr", "nachbau_setzen", d);
const liste = async () => ((await zustand("sensor.fremd_wr_schreiben")) || { attributes: { liste: [] } }).attributes.liste;

const RES = "number.fremd_wr_notstromreserve", LEISTUNG = "number.fremd_wr_leistung", GW = "number.gw_notstromreserve";
const SG = "number.sungrow_backup_reserve";  // ohne Gerät, Name „Reserve Keller“ – nur die ID verrät Sungrow
const SOC = "sensor.fremd_wr_ladestand";
const MODUS = "input_select.akku_modus", HALTEN = "input_boolean.akku_laden_halten", VORHER = "input_number.akku_halten_reserve_vorher";
const EB_MERKER = "input_text.akku_entlade_bremse_merker", KALIB = "input_boolean.akku_kalibrierhilfe_eingriff";
const STUFE = "input_select.akku_reserve_nachfuhren", START = "input_number.akku_reserve_start";
const UNTER = "input_number.akku_reserve_untergrenze", MERKER = "input_text.akku_reserve_merker", WERTE = "input_text.akku_reserve_werte";

// ---- Vorbereitung: 1.x aus, fremder Wechselrichter, Helfer wie in 1.x ----
for (const alt of await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_logger" })) {
  if (!alt.disabled_by) await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
}
const eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);
const diag = async () => (await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${eintrag.entry_id}`)).json()).data.reserve;
const ohneFM = !(await alle()).some((s) => s.entity_id.startsWith("number.nachbau_wr_"));
console.log(`  (fronius_modbus-Nachbau ${ohneFM ? "nicht da" : "da"})`);
if (process.env.OHNE_FM) check("ohne fronius_modbus: keine Entität des Nachbaus", ohneFM);
if (!(await ha.callWS({ type: "config_entries/get", domain: "fremd_wr" })).length) {
  const f = await ha.api("/api/config/config_entries/flow", { handler: "fremd_wr" });
  check("Nachbau fremder Wechselrichter eingerichtet", f.type === "create_entry", f.type);
}
check("fremde Zahlen und Ladestand da", (await bis(async () => (await zustand(RES)) && (await zustand(LEISTUNG)) && (await zustand(GW)) && (await zustand(SG)) && (await zustand(SOC)), 20000)) !== null);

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
const reserve = (stufe, reserveEnt, haken = false) =>
  optionen("reserve", { reserve_stufe: stufe, entitaeten: reserveEnt ? { rn_reserve: reserveEnt, rn_soc: SOC } : { rn_soc: SOC },
    rn_anderer_wr: haken, notstrom: {}, einstellungen: {} });
const fehler = (f) => (f.type === "form" ? (f.errors || {}).base || "ohne Fehler" : f.type);
const merker = async () => { const t = await wert(MERKER); try { return JSON.parse(t); } catch { return t; } };
const res = async () => Number(await wert(RES));
const rnZeilen = (log) => log.filter((m) => /^(eingeschaltet|beobachtet ab|hält ab|senkt|Reserve |ausgeschaltet|würde \(nur|Beobachten beendet)/.test(m));

async function ruhe() {  // wie test_reserve_ha: Helfer „Aus“, Merker leer, Startwert 40, Untergrenze 5, Ladestand 30,5 %, Reserve 20 %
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
  await fremd({ soc: 30.5, annehmen: true });
  await svc("number", "set_value", { entity_id: RES, value: 20 });
  await svc("number", "set_value", { entity_id: GW, value: 20 });
  await sleep(1500);
  await fremd({ liste_leeren: true });
}
await ruhe();

// ---- 1) Dialog ----
check("Dialog: Zahl in W → „reserve_einheit“", fehler(await reserve("aktiv", LEISTUNG, true)) === "reserve_einheit");
check("Dialog: Zahl in W auch bei „Nur beobachten“ abgelehnt", fehler(await reserve("beobachten", LEISTUNG)) === "reserve_einheit");
check("Dialog: fremde %-Zahl „Aktiv“ ohne Häkchen → „reserve_anderer_wr“", fehler(await reserve("aktiv", RES)) === "reserve_anderer_wr");
const g = await reserve("aktiv", GW, true);
check("Dialog: GoodWe „Aktiv“ (auch mit Häkchen) → „reserve_wr_gefahr“", fehler(g) === "reserve_wr_gefahr", fehler(g));
check("Dialog: Meldung nennt GoodWe", (g.description_placeholders || {}).wr === "GoodWe", J(g.description_placeholders));
const sg = await reserve("aktiv", SG, true);
check("Dialog: Zahl ohne Gerät, nur die ID nennt Sungrow, „Aktiv“ → „reserve_wr_gefahr“ (Sungrow)", fehler(sg) === "reserve_wr_gefahr"
  && (sg.description_placeholders || {}).wr === "Sungrow", J({ f: fehler(sg), p: sg.description_placeholders }));
check("Dialog: GoodWe „Nur beobachten“ geht", (await reserve("beobachten", GW)).type === "create_entry");
if (ohneFM) check("Dialog: leer ohne Reserve von Laden & Halten → „reserve_unvollstaendig“", fehler(await reserve("aktiv", null, true)) === "reserve_unvollstaendig");
check("Dialog: fremde %-Zahl „Aktiv“ mit Häkchen geht", (await reserve("aktiv", RES, true)).type === "create_entry");
const optionenAufPlatte = () => JSON.parse(fs.readFileSync(path.join(dir, ".storage", "core.config_entries"))).data.entries.find((e) => e.entry_id === eintrag.entry_id).options || {};
const gespeichert = (await bis(async () => (optionenAufPlatte().rn_reserve === RES ? optionenAufPlatte() : null), 15000)) || optionenAufPlatte();  // HA schreibt verzögert
check("Dialog: gespeichert (Reserve, Ladestand, Häkchen)", gespeichert.rn_reserve === RES && gespeichert.rn_soc === SOC && gespeichert.rn_anderer_wr === true,
  J({ rn_reserve: gespeichert.rn_reserve, rn_soc: gespeichert.rn_soc, rn_anderer_wr: gespeichert.rn_anderer_wr }));
await sleep(1500);
let d = await diag();
check("Aktiv: wirksam aktiv", d && d.wirksam === "aktiv", J(d));

// ---- 2) Betrieb an der fremden Zahl: derselbe Ablauf wie test_reserve_ha ----
await ruhe();
const t0 = await haJetzt();
const merkerG = (x) => async () => (await res()) === x && (await merker())?.g === x;
const s = {};
await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
s.ein = (await bis(async () => (await merker())?.m === "a", 15000)) !== null;
await stoss();
s.auf = (await bis(merkerG(30))) !== null;
await fremd({ soc: 28.5 }); await sleep(1000); await stoss();
s.senkt = (await bis(merkerG(29))) !== null;
await svc("input_boolean", "turn_on", { entity_id: HALTEN });
await fremd({ soc: 26.5 }); await sleep(1000); await stoss(); await sleep(5000);
s.pause = (await res()) === 29 && (await merker())?.g === 29;
await svc("input_boolean", "turn_off", { entity_id: HALTEN });
await stoss();
s.senkt2 = (await bis(merkerG(28))) !== null;
await fremd({ soc: 45 }); await sleep(1000); await stoss();
s.wieder = (await bis(merkerG(40))) !== null;
await svc("input_select", "select_option", { entity_id: STUFE, option: "Aus" });
s.aus = (await bis(async () => (await res()) === 20 && (await wert(MERKER)) === "", 70000)) !== null;
await sleep(1500);
const geschrieben = await liste();
check("eingeschaltet: Merker m „a“", s.ein, J(await merker()));
check("hält auf dem Ladestand: Reserve 20 → 30", s.auf);
check("Ladestand 28,5: senkt auf 29", s.senkt);
check("Laden & Halten an: Pause (bleibt 29)", s.pause);
check("Laden & Halten aus, Ladestand 26,5: senkt auf 28", s.senkt2);
check("PV, Ladestand 45: wieder Startwert 40", s.wieder);
check("Helfer „Aus“: Reserve von vorher 20, Merker leer", s.aus, J({ res: await wert(RES), m: await wert(MERKER) }));
check("fremder Wechselrichter: genau diese Schreibvorgänge", J(geschrieben) === J([["reserve", 30], ["reserve", 29], ["reserve", 28], ["reserve", 40], ["reserve", 20]]), J(geschrieben));
check("Logbuch: genau diese Zeilen (wie mit fronius_modbus)", J(rnZeilen(await logbuch(t0))) === J([
  "eingeschaltet · Reserve 20 %, Startwert 40 %, Untergrenze 5 % · Ladestand 30,5 %",
  "hält ab jetzt: Reserve 20 → 30 % · Ladestand 30,5 %",
  "senkt Reserve 30 → 29 % · Ladestand 28,5 %",
  "senkt Reserve 29 → 28 % · Ladestand 26,5 %",
  "Reserve wieder auf den Startwert 40 % · Ladestand 45 %",
  "ausgeschaltet · Reserve wieder 20 % · Ladestand 45 %"]), J(rnZeilen(await logbuch(t0))));

// ---- 3) GoodWe mit „Aktiv“ direkt in den Optionen (wie nach einem Umzug von 1.x): bleibt bei „Nur beobachten“ ----
await ruhe();
ha.close();
execFileSync("docker", ["stop", CONTAINER]);
const datei = path.join(dir, ".storage", "core.config_entries");
const ce = JSON.parse(fs.readFileSync(datei));
const e2 = ce.data.entries.find((e) => e.entry_id === eintrag.entry_id);
e2.options = { ...e2.options, reserve_stufe: "aktiv", rn_reserve: GW, rn_anderer_wr: false };
fs.writeFileSync(datei, J(ce));
execFileSync("docker", ["start", CONTAINER]);
ha = await verbinden();
check("Neustart: 2.0 läuft", (await bis(async () => (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0]?.state === "loaded", 60000)) !== null);
await fremd({ soc: 30.5, liste_leeren: true });
await sleep(3000);
d = await diag();
check("GoodWe in den Optionen: Stufe aktiv, wirksam nur beobachten", d && d.stufe === "aktiv" && d.wirksam === "beobachten", J(d));
const t1 = await haJetzt();
await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
await sleep(3000); await stoss(); await sleep(5000);
const gw = await liste();
check("GoodWe: nichts geschrieben", gw.length === 0, J(gw));
const nGW = (await zustand(GW)).attributes.friendly_name;
check("GoodWe: Logbuch „Nur beobachten – würde … auf „30“ stellen“", (await bis(async () => (await logbuch(t1)).includes(`Nur beobachten – würde ${nGW} auf „30“ stellen`), 15000)) !== null, J(await logbuch(t1)));
const warn = execFileSync("sh", ["-c", `docker logs ${CONTAINER} 2>&1`], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 }).split("\n").filter((z) => z.includes("gehört zu GoodWe"));
check("GoodWe: eine Warnung im Protokoll", warn.length === 1, String(warn.length));
await svc("input_select", "select_option", { entity_id: STUFE, option: "Aus" });
await sleep(2000);

ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
