// Baustein 2 im Wegwerf-HA (Z-033): Ladesperre der Integration mit Nachbau fronius_modbus und den Helfern von 1.x.
//   sh dev/wegwerf_ha.sh <Ordner> start ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_ladesperre_ha.mjs <Ordner>
// Prüft: Stufe aus tut nichts, Dialog (Speicher-Steuermodus ist Pflicht), Probelauf „Nur beobachten“ (sperren und lösen nur
// im Schatten), ganzer Ablauf aktiv (sperren, von außen umgestellt → erneut sperren, Ende mit Ziel zurück), Ende beim
// „Entladen“ (Sperre gleich gelöst, Ziel erst danach zurück), anderer Akku-Modus löst und sperrt wieder, Fehler beim Sperren (eine Meldung), alte Automation „Ladesperre“ an (nur
// beobachten, Hinweis unter „Reparaturen“). Zum Schluss derselbe Ablauf mit dem Blueprint von 1.x: gleiche
// Schreibvorgänge und Meldungen wie 2.0. Laden & Halten und Steuerung von 2.0 bleiben aus. Dauert etwa 15 Minuten.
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
const pushes = async () => ((await zustand("sensor.nachbau_handy")) || { attributes: { meldungen: [] } }).attributes.meldungen;
const geschrieben = async () => ((await zustand("sensor.nachbau_wr_schreiben")) || { attributes: { liste: [] } }).attributes.liste;
const nachbau = (d) => svc("fronius_modbus", "nachbau_setzen", d);
const logbuch = async (seit) => (await ha.callWS({ type: "logbook/get_events", start_time: seit })).map((e) => e.message || "");
const haJetzt = async () => (await (await ha.fetchWithAuth("/api/template", { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ template: "{{ utcnow().isoformat() }}" }) })).text()).trim();

const SM = "select.nachbau_wr_speicher_steuermodus", NL = "number.nachbau_wr_netz_ladeleistung";
const NE = "number.nachbau_wr_netz_entladeleistung", SOC = "sensor.nachbau_wr_ladestand", RES = "number.nachbau_wr_notstromreserve";
const MODUS = "input_select.akku_modus", HALTEN = "input_boolean.akku_laden_halten", FLAG = "input_boolean.akku_halten_ladesperre";
const LSM = "input_boolean.akku_ladesperre_eingriff", ZV = "input_number.akku_halten_ziel_vorher", ZIEL = "input_number.akku_ziel_ladestand";
const MERKER = "input_boolean.akku_halten_sperre_eingriff", LEISTUNG = "sensor.test_akku_leistung";

// ---- Vorbereitung: 1.x aus, Eintrag, Helfer wie in 1.x, Nachbau ----
for (const alt of await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_logger" })) {
  if (!alt.disabled_by) await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
}
const eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);
const diagAlle = async () => (await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${eintrag.entry_id}`)).json()).data;
const diag = async () => (await diagAlle()).ladesperre;

const HELFER = [
  ["input_select", { name: "akku_modus", options: ["Automatik", "Laden aus Netz", "Entladen"] }],
  ["input_number", { name: "akku_ladeleistung", min: 500, max: 12800, step: 100, mode: "slider", unit_of_measurement: "W" }],
  ["input_number", { name: "akku_ziel_ladestand", min: 10, max: 100, step: 5, mode: "slider", unit_of_measurement: "%" }],
  ["input_number", { name: "akku_hochstdauer", min: 0.5, max: 12, step: 0.5, mode: "slider", unit_of_measurement: "h" }],
  ["input_datetime", { name: "akku_steuerung_ende", has_date: true, has_time: true }],
  ["input_boolean", { name: "akku_laden_halten" }], ["input_boolean", { name: "akku_halten_sperre_eingriff" }],
  ["input_boolean", { name: "akku_bremse_eingriff" }], ["input_boolean", { name: "akku_halten_ladesperre" }],
  ["input_boolean", { name: "akku_ladesperre_eingriff" }],
  ["input_number", { name: "akku_halten_ziel_vorher", min: 0, max: 100, step: 1, mode: "box" }],
  ["input_datetime", { name: "akku_halten_bis", has_date: true, has_time: true }],
  ["input_number", { name: "akku_halten_reserve_vorher", min: 0, max: 100, step: 1, mode: "box" }],
  ["input_text", { name: "akku_halten_werte", max: 255 }],
];
for (const [dom, cfg] of HELFER) {
  if (!(await zustand(`${dom}.${cfg.name}`))) await ha.callWS({ type: `${dom}/create`, ...cfg });
}
check("Helfer wie in 1.x da", (await bis(async () => (await zustand(LSM)) && (await zustand(ZV)) && (await zustand(FLAG)), 10000)) !== null);
const leistung = (w) => ha.fetchWithAuth(`/api/states/${LEISTUNG}`, { method: "POST", headers: { "Content-Type": "application/json" },
  body: J({ state: String(w), attributes: { unit_of_measurement: "W" } }) });
await leistung(0);

async function optionen(schritt, eingabe) {
  let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: schritt });
  if (f.type !== "form") return f;
  return ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, eingabe);
}
const WR = { st_steuermodus: SM, st_netz_laden: NL, st_netz_entladen: NE, st_soc: SOC };
const steuerung = (stufe, wr = WR) => optionen("steuerung", { steuerung_stufe: stufe, steuerung_ziel: "mobile_app_testhandy", wechselrichter: wr, helfer: {},
  erweitert: { st_opt_auto: "auto", st_opt_laden: "charge_from_grid", st_opt_entladen: "discharge_to_grid", st_opt_sperren: "block_discharging" } });
// Ladesperre steht im Dialog „Laden & Halten“ (eigener Abschnitt, eigene Stufe); Laden & Halten selbst bleibt aus
const ladesperre = (stufe, eigen = { ls_merker: LSM, ls_ziel_vorher: ZV, ls_opt_sperren: "block_charging" }) => optionen("laden_halten", {
  halten_stufe: "aus", entitaeten: { lh_reserve: RES, lh_leistung: LEISTUNG }, notstrom: {},
  erweitert: { lh_netzladen: true, lh_sperre: false, lh_max_tage: 3, lh_reserve_max: 95, lh_vorzeichen: "discharge" },
  ladesperre: { ladesperre_stufe: stufe, ...eigen } });
const BP = path.join(dir, "blueprints", "automation", "test");
const automation = async (id, cfg) => (await ha.fetchWithAuth(`/api/config/automation/config/${id}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: J(cfg) })).status;
const issue = async (id) => (await ha.callWS({ type: "repairs/list_issues" })).issues.find((i) => i.domain === NEU && i.issue_id === id);
// Alte Automation sicher einschalten (nach einem Start steht vorher ein Platzhalter da; ein Neuladen stellt sonst „aus“
// vom letzten Lauf wieder her)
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

async function ruhe() {  // alles zurück: Halten und Ladesperre aus, Steuermodus auto, Ziel 30, „Ziel vorher“ 0
  await svc("input_boolean", "turn_off", { entity_id: HALTEN });
  await svc("input_boolean", "turn_off", { entity_id: FLAG });
  await svc("input_boolean", "turn_off", { entity_id: LSM });
  await svc("input_boolean", "turn_off", { entity_id: MERKER });
  await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
  await svc("input_number", "set_value", { entity_id: ZIEL, value: 30 });
  await svc("input_number", "set_value", { entity_id: ZV, value: 0 });
  await nachbau({ fehler: false, weg: false, modus: "auto" });
  await leistung(0);
  await sleep(1500);
  await nachbau({ liste_leeren: true });
  await svc("nachbau_handy", "leeren");
}
// wie die Karte „Modul nachrüsten“: Ziel merken, Ziel setzen, Ladesperre an, Laden & Halten an
async function karte() {
  await svc("input_number", "set_value", { entity_id: ZV, value: 40 });
  await svc("input_number", "set_value", { entity_id: ZIEL, value: 30 });
  await svc("input_boolean", "turn_on", { entity_id: FLAG });
  await svc("input_boolean", "turn_on", { entity_id: HALTEN });
}

// sauber anfangen
await ha.fetchWithAuth("/api/config/automation/config/test_alte_ladesperre", { method: "DELETE" });
await steuerung("aus");
await ladesperre("aus");
await ruhe();

// ---- 1) Stufe „aus“: nichts läuft ----
let d = await diag();
check("Stufe aus: Ladesperre läuft nicht", d && d.laeuft === false && d.stufe === "aus", J(d));
await karte();
await sleep(20000);
check("Stufe aus: kein Schreiben", (await geschrieben()).length === 0 && (await wert(SM)) === "auto", J(await geschrieben()));
await ruhe();

// ---- 2) Dialog: Speicher-Steuermodus ist Pflicht ----
await steuerung("aus", {});  // Akku-Steuerung ohne Speicher-Steuermodus gespeichert
let r = await ladesperre("aktiv");
check("Dialog: ohne Speicher-Steuermodus (Akku-Steuerung) Fehler", r.type === "form" && r.errors?.base === "ladesperre_unvollstaendig", J(r.errors));
await steuerung("aus");
// leer = das Feld fehlt (so schickt es die Oberfläche; ein leerer Text ist für HA 2026.12 keine gültige Entität)
r = await ladesperre("aktiv", { ls_ziel_vorher: ZV, ls_opt_sperren: "block_charging" });
check("Dialog: leerer Merker nimmt die Vorgabe", r.type === "create_entry", J(r.errors));
await ladesperre("aus");

// ---- 3) Probelauf „Nur beobachten“: sperren und lösen nur im Schatten ----
check("Dialog: Ladesperre beobachten", (await ladesperre("beobachten")).type === "create_entry");
await sleep(1500);
d = await diag();
check("Beobachten: läuft, wirksam beobachten", d.laeuft && d.wirksam === "beobachten", J(d));
const t3 = await haJetzt();
await karte();
await bis(async () => (await logbuch(t3)).some((m) => m.includes("würde melden: Akku – Ladesperre:")), 40000);
let log = await logbuch(t3);
check("Probelauf: „würde Speicher-Steuermodus auf block_charging“", log.some((m) => m.startsWith("Nur beobachten – würde") && m.includes("„block_charging“")), J(log.slice(0, 8)));
check("Probelauf: „würde melden: Akku – Ladesperre: Laden gesperrt …“", log.some((m) => m.includes("würde melden: Akku – Ladesperre: Laden gesperrt (PV und Netz)")));
const t3b = await haJetzt();
await svc("input_boolean", "turn_off", { entity_id: HALTEN });
await bis(async () => (await logbuch(t3b)).some((m) => m.includes("würde melden: Akku – Ladesperre beendet:")), 40000);
log = await logbuch(t3b);
check("Probelauf: Ende „würde … auf auto“", log.some((m) => m.startsWith("Nur beobachten – würde") && m.includes("„auto“")), J(log));
check("Probelauf: Ende „würde Ziel-Ladestand auf 40“", log.some((m) => m.startsWith("Nur beobachten – würde") && m.includes("„40")), J(log));
check("Probelauf: Ende „würde melden … Ziel-Ladestand wieder 40 %“", log.some((m) => m.includes("Ladesperre beendet:") && m.includes("Ziel-Ladestand wieder 40 %")));
check("Probelauf: Wechselrichter und Helfer unberührt", (await geschrieben()).length === 0 && (await wert(SM)) === "auto"
      && (await wert(LSM)) === "off" && (await wert(FLAG)) === "on" && Number(await wert(ZIEL)) === 30 && Number(await wert(ZV)) === 40,
      J({ wr: await geschrieben(), merker: await wert(LSM), flag: await wert(FLAG), ziel: await wert(ZIEL), zv: await wert(ZV) }));
check("Probelauf: kein Push", (await pushes()).length === 0, J(await pushes()));
await ladesperre("aus");
await ruhe();

// ---- 4) Aktiv: sperren, von außen umgestellt → erneut sperren, Ende mit Ziel zurück ----
check("Dialog: Ladesperre aktiv", (await ladesperre("aktiv")).type === "create_entry");
await sleep(1500);
d = await diag();
check("Aktiv: wirksam aktiv", d.wirksam === "aktiv", J(d));
const t4 = await haJetzt();
await karte();
check("Aktiv: Steuermodus „block_charging“", (await bis(async () => (await wert(SM)) === "block_charging", 30000)) !== null, await wert(SM));
check("Aktiv: Merker an", (await bis(async () => (await wert(LSM)) === "on", 10000)) !== null, await wert(LSM));
const p4 = await bis(async () => (await pushes()).find((m) => m.title === "Akku – Ladesperre"), 10000);
check("Aktiv: Push „Laden gesperrt (PV und Netz) … Ziel 30 %“", !!p4 && p4.message.startsWith("Laden gesperrt (PV und Netz)") && p4.message.includes("Ziel 30 %"), p4?.message);
await nachbau({ modus: "auto" });  // der Wechselrichter fällt von selbst zurück
check("von außen auf auto: wieder gesperrt", (await bis(async () => (await geschrieben()).length >= 2 && (await wert(SM)) === "block_charging", 20000)) !== null,
  J(await geschrieben()));
await bis(async () => (await logbuch(t4)).some((m) => m.startsWith("erneut gesperrt")), 20000);
check("Logbuch „erneut gesperrt (Steuermodus stand auf „auto“)“", (await logbuch(t4)).some((m) => m === "erneut gesperrt (Steuermodus stand auf „auto“)"),
  J((await logbuch(t4)).slice(0, 8)));
check("erneut gesperrt: kein zweiter Push", (await pushes()).length === 1, J((await pushes()).map((m) => m.title)));
await svc("input_boolean", "turn_off", { entity_id: HALTEN });
check("Ende: Steuermodus auto", (await bis(async () => (await wert(SM)) === "auto", 30000)) !== null, await wert(SM));
check("Ende: Merker und Ladesperre aus, Ziel 40, „Ziel vorher“ 0", (await bis(async () => (await wert(LSM)) === "off" && (await wert(FLAG)) === "off"
      && Number(await wert(ZIEL)) === 40 && Number(await wert(ZV)) === 0, 10000)) !== null,
  J({ merker: await wert(LSM), flag: await wert(FLAG), ziel: await wert(ZIEL), zv: await wert(ZV) }));
const p4b = await bis(async () => (await pushes()).find((m) => m.title === "Akku – Ladesperre beendet"), 10000);
check("Ende: Push „… darf wieder laden … Ziel-Ladestand wieder 40 %.“", !!p4b && p4b.message === "Laden & Halten ist beendet – der Akku darf wieder laden (Steuermodus auto). Ziel-Ladestand wieder 40 %.", p4b?.message);
const liste4 = await geschrieben(), meldungen4 = (await pushes()).map((m) => [m.title, m.message]);
check("Schreibvorgänge: sperren, erneut sperren, lösen", J(liste4) === J([["steuermodus", "block_charging"], ["steuermodus", "block_charging"], ["steuermodus", "auto"]]), J(liste4));
await ruhe();

// ---- 4b) Ende beim „Entladen“: Sperre gleich lösen, das alte Ziel erst danach (1.61.5) ----
// (die Akku-Steuerung bleibt hier aus, den Modus stellt der Test; mit ihr zusammen: test_halten_vollladen_ha.mjs)
async function endeBeimEntladen(wer) {
  const t = await haJetzt();
  await karte();
  await bis(async () => (await wert(LSM)) === "on" && (await pushes()).length === 1, 40000);
  await svc("input_boolean", "turn_off", { entity_id: HALTEN });
  await svc("input_select", "select_option", { entity_id: MODUS, option: "Entladen" });
  const weg = (await bis(async () => (await wert(LSM)) === "off" && (await wert(FLAG)) === "off" && (await wert(SM)) === "auto", 60000)) !== null;  // bis zu zwei Läufe je 15 s
  const p = await bis(async () => (await pushes()).find((m) => m.title === "Akku – Ladesperre beendet"), 10000);
  await sleep(65000);  // erst nach einer ruhigen Minute holt der Lauf zum Moduswechsel das Ziel nach (sonst der 5-Minuten-Takt)
  check(`${wer}, Ende beim „Entladen“: Sperre gelöst, Ziel bleibt 30, altes Ziel 40 gemerkt`, weg && Number(await wert(ZIEL)) === 30 && Number(await wert(ZV)) === 40,
    J({ ziel: await wert(ZIEL), zv: await wert(ZV), wr: await wert(SM) }));
  check(`${wer}, Ende beim „Entladen“: Meldung „steht danach wieder auf 40 %“`, p?.message === "Laden & Halten ist beendet, die Ladesperre ist gelöst. "
    + "Gerade entlädt der Akku – der Ziel-Ladestand steht danach wieder auf 40 %.", p?.message);
  await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
  check(`${wer}, nach dem „Entladen“: Ziel 40, „Ziel vorher“ 0`, (await bis(async () => Number(await wert(ZIEL)) === 40 && Number(await wert(ZV)) === 0, 30000)) !== null,
    J({ ziel: await wert(ZIEL), zv: await wert(ZV) }));
  const L = await bis(async () => { const l = (await logbuch(t)).filter((m) => m.startsWith("Ziel-Ladestand wieder")); return l.length ? l : null; }, 15000);
  check(`${wer}: Logbuch „Ziel-Ladestand wieder 40 % (Laden & Halten war schon beendet)“`, J(L) === J(["Ziel-Ladestand wieder 40 % (Laden & Halten war schon beendet)"]), J(L));
  const r = J([await geschrieben(), (await pushes()).map((m) => [m.title, m.message]), L]);
  await ruhe(); await sleep(20000); await nachbau({ liste_leeren: true }); await svc("nachbau_handy", "leeren");
  return r;
}
const entladen4 = await endeBeimEntladen("2.0");

// ---- 5) Anderer Akku-Modus löst, Automatik sperrt wieder ----
await karte();
await bis(async () => (await wert(LSM)) === "on", 30000);
const t5 = await haJetzt();
await svc("input_select", "select_option", { entity_id: MODUS, option: "Laden aus Netz" });
check("Laden aus Netz: gelöst", (await bis(async () => (await wert(SM)) === "auto" && (await wert(LSM)) === "off", 30000)) !== null, await wert(SM));
await bis(async () => (await logbuch(t5)).some((m) => m.startsWith("gelöst")), 15000);
check("Logbuch „gelöst (Akku-Modus „Laden aus Netz“), Laden & Halten läuft weiter“",
  (await logbuch(t5)).some((m) => m === "gelöst (Akku-Modus „Laden aus Netz“), Laden & Halten läuft weiter"), J((await logbuch(t5)).slice(0, 6)));
await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
check("Automatik: wieder gesperrt", (await bis(async () => (await wert(SM)) === "block_charging" && (await wert(LSM)) === "on", 30000)) !== null, await wert(SM));
await ruhe();
await sleep(60000);  // bis zu drei Läufe (Modus, Halten, Ladesperre) warten nacheinander je 15 s; erst dann ist die Schlange leer

// ---- 6) Fehler beim Sperren: eine Meldung (ein Versuch), Ende ohne „beendet“ ----
// erst Laden & Halten, dann die Ladesperre: so versucht nur ein Lauf zu sperren (beide zugleich: zwei Versuche, zwei
// Meldungen – im Blueprint genauso)
await nachbau({ fehler: true });
await svc("input_number", "set_value", { entity_id: ZV, value: 40 });
await svc("input_boolean", "turn_on", { entity_id: HALTEN });
await sleep(17000);
await svc("input_boolean", "turn_on", { entity_id: FLAG });
const p6 = await bis(async () => (await pushes()).find((m) => (m.message || "").startsWith("Achtung: Der Steuermodus ließ sich nicht auf „block_charging“ stellen (steht auf „auto“)")), 100000);
check("Fehler: Push „Achtung: … ließ sich nicht auf „block_charging“ stellen …“", !!p6, J((await pushes()).map((m) => m.message)));
// Seit 1.79.0 steht der Merker schon vor dem Versuch auf an und geht danach wieder aus. Fiel der Takt (alle 5 min) in die Fehlerzeit,
// versucht gleich der nächste Lauf noch 60 s zu sperren
check("Fehler: Merker nach dem letzten Versuch aus", (await bis(async () => (await wert(LSM)) === "off", 75000)) !== null, await wert(LSM));
await nachbau({ fehler: false });
await svc("nachbau_handy", "leeren");
await svc("input_boolean", "turn_off", { entity_id: HALTEN });
// bis 100 s: fiel der Takt (alle 5 min) in die Fehlerzeit, versucht ein Lauf noch 60 s zu sperren (Schlange, wie im Blueprint)
check("Fehler, Ende: Ladesperre aus, Ziel 40", (await bis(async () => (await wert(FLAG)) === "off" && Number(await wert(ZIEL)) === 40, 100000)) !== null,
  J({ flag: await wert(FLAG), ziel: await wert(ZIEL) }));
await sleep(3000);
check("Fehler, Ende: keine Meldung (es war nie gesperrt)", (await pushes()).length === 0, J(await pushes()));
await ruhe();

// ---- 7) Alte Automation „Ladesperre“ an: 2.0 beobachtet, Hinweis unter „Reparaturen“ ----
fs.mkdirSync(BP, { recursive: true });
fs.writeFileSync(path.join(BP, "fronius_akku_ladesperre.yaml"), bp1x("fronius_akku_ladesperre.yaml"));
await svc("automation", "reload");
const EIN = { hold_entity: HALTEN, flag_entity: FLAG, marker_entity: LSM, hold_block_marker_entity: MERKER, mode_entity: MODUS,
  target_entity: ZIEL, target_before_entity: ZV, power_entity: LEISTUNG, power_positive: "discharge", storage_mode_entity: SM,
  option_block: "block_charging", option_auto: "auto",
  notify_actions: [{ action: "notify.mobile_app_testhandy", data: { title: "{{ title }}", message: "{{ message }}" } }] };
check("alte Ladesperre angelegt", (await automation("test_alte_ladesperre", { alias: "Test alte Ladesperre", use_blueprint: { path: "test/fronius_akku_ladesperre.yaml",
  input: EIN } })) === 200);
const ALT = "automation.test_alte_ladesperre";
check("alte Ladesperre an", (await automationAn(ALT, "test_alte_ladesperre")) !== null, J(await zustand(ALT)));
check("alte an: 2.0 wirksam beobachten", (await bis(async () => { const x = await diag(); return x.wirksam === "beobachten" && x.alte_an === 1; }, 10000)) !== null,
  J({ diag: await diag(), alt: await zustand(ALT) }));
const i7 = await bis(async () => issue("ladesperre_doppelt"), 200000);
check("Hinweis „Ladesperre läuft noch“", !!i7, J((await diagAlle()).hinweise));
check("Hinweis nennt die alte Automation", ((await issue("ladesperre_doppelt"))?.translation_placeholders?.ladesperre_links || "").includes(ALT));
await svc("automation", "turn_off", { entity_id: ALT });
check("alte aus: Hinweis weg", (await bis(async () => !(await issue("ladesperre_doppelt")), 30000)) !== null);
check("alte aus: wirksam aktiv", (await diag()).wirksam === "aktiv", J(await diag()));

// ---- 8) Derselbe Ablauf wie 4) mit dem Blueprint von 1.x: gleiche Schreibvorgänge, gleiche Meldungen ----
await ladesperre("aus");
check("alte wieder an", (await automationAn(ALT, "test_alte_ladesperre")) !== null);
await ruhe();
await sleep(20000);  // Läufe aus ruhe() (15 s) abwarten
await nachbau({ liste_leeren: true });
await svc("nachbau_handy", "leeren");
await karte();
await bis(async () => (await wert(SM)) === "block_charging" && (await pushes()).length === 1, 40000);
await nachbau({ modus: "auto" });
await bis(async () => (await geschrieben()).length >= 2 && (await wert(SM)) === "block_charging", 20000);
await svc("input_boolean", "turn_off", { entity_id: HALTEN });
await bis(async () => (await pushes()).length >= 2, 40000);
await sleep(2000);
check("1.x: gleiche Schreibvorgänge wie 2.0", J(await geschrieben()) === J(liste4), J(await geschrieben()));
check("1.x: gleiche Meldungen wie 2.0", J((await pushes()).map((m) => [m.title, m.message])) === J(meldungen4),
  J({ bp: (await pushes()).map((m) => m.title), neu: meldungen4.map((m) => m[0]) }));
await ruhe(); await sleep(20000); await nachbau({ liste_leeren: true }); await svc("nachbau_handy", "leeren");
const entladen1x = await endeBeimEntladen("1.x");
check("1.x, Ende beim „Entladen“: gleiche Schreibvorgänge, Meldungen und Logbuch wie 2.0", entladen1x === entladen4, entladen1x);
await svc("automation", "turn_off", { entity_id: ALT });
await ruhe();

// ---- aufräumen ----
await ha.fetchWithAuth("/api/config/automation/config/test_alte_ladesperre", { method: "DELETE" });
fs.rmSync(path.join(BP, "fronius_akku_ladesperre.yaml"), { force: true });
await svc("automation", "reload");
await ladesperre("aus");
ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
