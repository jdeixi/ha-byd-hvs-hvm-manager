// Baustein 0 im Wegwerf-HA (Z-020): Zell- und Frühwarnung der Integration mit Nachbau byd_hvs und Test-Handy.
//   sh dev/wegwerf_ha.sh <Ordner> start ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_warnungen_ha.mjs <Ordner>
// Prüft: Dialog „Zell- und Frühwarnung“, Push mit Text und Link, gemeinsame Sperrzeit, BMS-Fehler immer, „Beobachten“
// sendet nicht, Test-Push, fehlendes Handy → Meldung in HA + Reparatur, Neustart behält die Sperrzeit, Prüfzeit der
// Frühwarnung. Startet den Container einmal neu (docker restart zwei-null-ha).
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CONTAINER = "zwei-null-ha", NEU = "fronius_battery_manager";
const dir = process.argv[2];
if (!dir) { console.error("Ordner fehlt"); process.exit(2); }
let ok = 0, fail = 0;
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} ${name}${info !== "" ? `  (${info})` : ""}`); return cond; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const J = (x) => JSON.stringify(x);

async function verbinden() {
  for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 180) process.exit(2); await sleep(1000); }
  const ha = await haTest(dir);
  for (let i = 0; i < 120; i++) { if ((await ha.callWS({ type: "get_config" })).state === "RUNNING") break; await sleep(1000); }
  return ha;
}
let ha = await verbinden();
const svc = (domain, service, service_data = {}) => ha.callWS({ type: "call_service", domain, service, service_data });
const zustand = async (id) => (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id === id);
const bis = async (fn, ms = 15000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { const v = await fn(); if (v) return v; await sleep(300); } return null; };
const pushes = async () => ((await zustand("sensor.nachbau_handy")) || { attributes: { meldungen: [] } }).attributes.meldungen;
const haZeit = async () => (await (await ha.fetchWithAuth("/api/template", { method: "POST", body: J({ template: "{{ now().strftime('%H:%M:%S') }}" }) })).text()).trim();

// Nachbau byd_hvs einrichten (einmal)
if (!(await ha.callWS({ type: "config_entries/get", domain: "byd_hvs" })).length) {
  const f = await ha.api("/api/config/config_entries/flow", { handler: "byd_hvs" });
  check("Nachbau byd_hvs eingerichtet", f.type === "create_entry", f.type);
  await sleep(3000);
}
let eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (eintrag && eintrag.disabled_by) {  // von einer früheren Prüfung abgeschaltet
  await ha.callWS({ type: "config_entries/disable", entry_id: eintrag.entry_id, disabled_by: null });
  await bis(async () => (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0].state === "loaded", 30000);
  eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
}
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);

// sauber anfangen: gesunde Werte, Handy leer, Speicher der Warnungen weg (Eintrag aus, Datei löschen, Eintrag an)
await svc("byd_hvs", "nachbau_setzen", { werte: { error_number: "0", error_string: "No error", soc: 50 }, zellen: { "1.1": Array(16).fill(3300), "1.2": Array(16).fill(3300) } });
await sleep(2000);
await ha.callWS({ type: "config_entries/disable", entry_id: eintrag.entry_id, disabled_by: "user" });
await sleep(2000);
fs.rmSync(path.join(dir, ".storage", `${NEU}.warnungen`), { force: true });
await ha.callWS({ type: "config_entries/disable", entry_id: eintrag.entry_id, disabled_by: null });
await bis(async () => (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0].state === "loaded");
await svc("nachbau_handy", "anmelden");
await svc("nachbau_handy", "leeren");

// Entitäten über die unique_id finden (Name hängt an der Sprache)
const reg = await ha.callWS({ type: "config/entity_registry/list" });
const eid = (suffix) => (reg.find((e) => e.platform === NEU && e.unique_id === `${eintrag.entry_id}_${suffix}`) || {}).entity_id;
const E = { zs: eid("zellwarnung_stufe"), fs: eid("fruehwarnung_stufe"), z: eid("zellwarnung"), f: eid("fruehwarnung"), test: eid("test_push") };
check("Entitäten da (2 Stufen, 2 Sensoren, Test-Push)", Object.values(E).every(Boolean), J(E));
check("Vorgabe der Stufen: beobachten", (await zustand(E.zs)).state === "beobachten" && (await zustand(E.fs)).state === "beobachten");

// Dialog: Menü → „Zell- und Frühwarnung“ → speichern
async function einstellen(werte, zell = {}, frueh = {}) {
  const f0 = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  if (f0.type !== "menu") return f0;
  const f1 = await ha.api(`/api/config/config_entries/options/flow/${f0.flow_id}`, { next_step_id: "warnungen" });
  if (f1.type !== "form") return f1;
  return ha.api(`/api/config/config_entries/options/flow/${f1.flow_id}`, {
    zellwarnung_stufe: "aktiv", fruehwarnung_stufe: "beobachten", warn_ziel: "mobile_app_testhandy", warn_link: "/lovelace/akku", ...werte,
    zellwarnung: { zell_min_v: 2.8, zell_min_dauer: 0, zell_spreizung_mv: 350, zell_spreizung_dauer: 0, zell_fehler_dauer: 0, zell_sperre_h: 6, ...zell },
    fruehwarnung: { frueh_modul_mv: -150, frueh_aenderung_mv: 40, frueh_sprung: 10, frueh_kapazitaet_pct: 70, frueh_zeit: "09:00:00", frueh_max_tage: 45, frueh_wiederholen_tage: 7, ...frueh } });
}
const r0 = await einstellen({});
check("Dialog speichert", r0.type === "create_entry", r0.type + (r0.errors ? J(r0.errors) : ""));
eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
check("Stufe Zellwarnung jetzt aktiv", (await bis(async () => (await zustand(E.zs)).state === "aktiv")) === true);
const diag = await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${eintrag.entry_id}`)).text();
check("Diagnose: Warnungen drin, Name des Handys geschwärzt", diag.includes('"warnungen"') && !diag.includes("testhandy"), diag.includes("testhandy") ? "Handy-Name steht drin" : "");

// A: Zelle 1.1 Nr. 3 auf 2700 mV → Zellwarnung „tief“; Spreizung kommt gleichzeitig, aber in der Sperrzeit
await svc("byd_hvs", "nachbau_setzen", { zellen: { "1.1": [3300, 3300, 2700, ...Array(13).fill(3300)] } });
const pA = await bis(async () => { const p = await pushes(); return p.length ? p : null; });
check("A: Push kam", !!pA);
if (pA) {
  check("A: Titel und Text wie Blueprint", pA[0].title === "Akku: Zelle schwach" && pA[0].message === "Zelle M1.3 bei 2.7 V (Ladestand 50 %).", J(pA[0]));
  check("A: Link für iPhone und Android", J(pA[0].data) === J({ url: "/lovelace/akku", clickAction: "/lovelace/akku" }), J(pA[0].data));
}
await sleep(2000);
check("A: Spreizung in der Sperrzeit – nur ein Push", (await pushes()).length === 1, String((await pushes()).length));
const zA = await zustand(E.z);
check("A: Sensor „Zellwarnung zuletzt“", zA.state !== "unknown" && zA.attributes.grund === "tief" && zA.attributes.gesendet_an === "notify.mobile_app_testhandy", J({ s: zA.state, a: zA.attributes }));

// B: BMS-Fehler → immer gemeldet, auch in der Sperrzeit
await svc("byd_hvs", "nachbau_setzen", { werte: { error_number: "5", error_string: "Cells voltage error" } });
const pB = await bis(async () => { const p = await pushes(); return p.length >= 2 ? p : null; });
check("B: BMS-Fehler trotz Sperrzeit", !!pB && pB[1].title === "Akku: BMS-Fehler" && pB[1].message === "BMS meldet Fehler 5: Cells voltage error.", pB ? J(pB[1]) : "kein Push");

// C: Beobachten → rechnet, sendet nicht
await svc("select", "select_option", { entity_id: E.zs, option: "beobachten" });
await svc("byd_hvs", "nachbau_setzen", { werte: { error_number: "0" } });
await sleep(500);
await svc("byd_hvs", "nachbau_setzen", { werte: { error_number: "7", error_string: "Balancing error" } });
const zC = await bis(async () => { const z = await zustand(E.z); return z.attributes.text === "BMS meldet Fehler 7: Balancing error." ? z : null; });
check("C: Beobachten merkt sich die Meldung", !!zC && zC.attributes.stufe_damals === "beobachten" && zC.attributes.gesendet_an === null, zC ? J(zC.attributes) : "");
check("C: Beobachten schickt nichts", (await pushes()).length === 2, String((await pushes()).length));

// D: Test-Push
await svc("button", "press", { entity_id: E.test });
const pD = await bis(async () => { const p = await pushes(); return p.length >= 3 ? p : null; });
check("D: Test-Push kam", !!pD && pD[2].title === "Fronius Battery Manager: Test", pD ? J(pD[2]) : "");

// E: Handy weg → Meldung in HA und Reparatur; wieder da → Reparatur weg
await svc("nachbau_handy", "abmelden");
await svc("button", "press", { entity_id: E.test });
await sleep(1500);
const issues = async () => (await ha.callWS({ type: "repairs/list_issues" })).issues.filter((i) => i.domain === NEU && i.issue_id === "push_fehlt");
const pn = async () => { try { return (await ha.callWS({ type: "persistent_notification/get" })).filter((n) => n.notification_id === `${NEU}_test`); } catch { return []; } };
check("E: ohne Handy – Meldung in HA", (await pn()).length === 1, J(await pn()));
check("E: ohne Handy – Hinweis unter Reparaturen", (await issues()).length === 1);
await svc("nachbau_handy", "anmelden");
await svc("button", "press", { entity_id: E.test });
await sleep(1500);
check("E: Handy wieder da – Hinweis weg", (await issues()).length === 0);

// G: Prüfzeit der Frühwarnung (Stufe beobachten, ohne Archiv-Daten: keine Befunde)
const [h, m] = (await haZeit()).split(":").map(Number);
const zeit = `${String((h + (m === 59 ? 1 : 0)) % 24).padStart(2, "0")}:${String((m + 1) % 60).padStart(2, "0")}:00`;
await einstellen({ zellwarnung_stufe: "aktiv" }, {}, { frueh_zeit: zeit });
const fG = await bis(async () => { const z = await zustand(E.f); return z.attributes.letzte_pruefung ? z : null; }, 95000);
check(`G: Frühwarnung prüft um ${zeit}`, !!fG && J(fG.attributes.befunde_letzte_pruefung) === "[]", fG ? J(fG.attributes) : "nicht geprüft");

// F: Neustart – Sperrzeit bleibt (Zelle immer noch tief: kein Push), anstehender BMS-Fehler kommt (immer gemeldet)
const vorher = (await pushes()).length, zVorher = (await zustand(E.z)).state;
ha.close();
execFileSync("docker", ["restart", CONTAINER]);
ha = await verbinden();
await sleep(8000);
const nachher = await pushes();
check("F: nach Neustart nur der anstehende BMS-Fehler", nachher.length === 1 && nachher[0].message === "BMS meldet Fehler 7: Balancing error.", J(nachher));
check("F: Sensor überlebt den Neustart", (await zustand(E.z)).state !== "unknown" && (await zustand(E.z)).state >= zVorher, `${zVorher} → ${(await zustand(E.z)).state}`);
console.log(`   (vor dem Neustart ${vorher} Pushes; das Test-Handy zählt nach dem Neustart von vorn)`);

// aufräumen: gesunde Werte, Stufen zurück auf beobachten
await svc("byd_hvs", "nachbau_setzen", { werte: { error_number: "0", error_string: "No error" }, zellen: { "1.1": Array(16).fill(3300) } });
await svc("select", "select_option", { entity_id: E.zs, option: "beobachten" });
ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
