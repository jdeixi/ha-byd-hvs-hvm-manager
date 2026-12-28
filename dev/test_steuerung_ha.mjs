// Baustein 1 im Wegwerf-HA (Z-032): Akku-Steuerung der Integration mit Nachbau fronius_modbus und den Helfern von 1.x.
//   sh dev/wegwerf_ha.sh <Ordner> start ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_steuerung_ha.mjs <Ordner>
// Prüft: Eintrag ohne Steuer-Optionen tut nichts, Dialog (Pflichtfelder), „Nur beobachten“ ruft keinen Dienst auf und
// spielt im Schatten durch, „Aktiv“ bleibt beobachten, solange die alte Automation „Akku-Steuerung“ an ist (Hinweis unter
// „Reparaturen“, nur die alte schreibt), Laden bis zum Ziel mit Push, Modbus-Aussetzer, Sperre für andere Benutzer,
// Neustart mit abgelaufenem Ende, Neustart mit „Aktiv“ und alter Automation an. Ab 1.44.6 (B-083): Netz-Ladeleistung lässt
// sich nicht schreiben → 3 Versuche und „Achtung“, die Prüfung alle 5 Minuten schreibt sie nach und meldet „korrigiert“.
// Ab 1.47.0 (B-073): Steht der Steuermodus gleich nach einer Korrektur wieder auf dem alten Wert, Hinweis im Logbuch.
// Ab 1.56.0 (B-118): Handbetrieb – solange „Handbetrieb bis“ in der Zukunft liegt, stellt die Prüfung nicht zurück (Logbuch
// nur zur vollen/halben Stunde); danach korrigiert die nächste Prüfung wieder. Der Helfer ist von Anfang an da (Zeit vorbei).
// Ab 1.74.0 (B-178): Beendet die Steuerung den Modus selbst, schreibt sie „auto“ genau einmal. Startet den Container zweimal neu. Räumt die alte Automation und den Blueprint wieder weg.
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";
// Blueprints von 1.x aus einem festen Commit, nie aus dem Arbeitsbaum (dort arbeitet der Tab „Entwicklung“)
const BP_COMMIT = process.env.BP_COMMIT || "a8a933c"; // Paket 1.79.1 (28.12., vor der Veröffentlichung)
const bp1x = (n) => execFileSync("git", ["-C", path.join("..", "ha-byd-hvs-hvm-logger"), "show", `${BP_COMMIT}:blueprints/automation/${n}`]);

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CONTAINER = process.env.HA_CONTAINER || "zwei-null-ha";
const NEU = "byd_hvs_manager";
const dir = process.argv[2];
if (!dir) { console.error("Ordner fehlt"); process.exit(2); }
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
let ha = await verbinden();
const svc = (domain, service, service_data = {}) => ha.callWS({ type: "call_service", domain, service, service_data });
const zustand = async (id) => (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id === id);
const wert = async (id) => (await zustand(id))?.state;
const bis = async (fn, ms = 15000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { const v = await fn(); if (v) return v; await sleep(300); } return null; };
const pushes = async () => ((await zustand("sensor.nachbau_handy")) || { attributes: { meldungen: [] } }).attributes.meldungen;
const geschrieben = async () => ((await zustand("sensor.nachbau_wr_schreiben")) || { attributes: { liste: [] } }).attributes.liste;
const nachbau = (d) => svc("fronius_modbus", "nachbau_setzen", d);

const SM = "select.nachbau_wr_speicher_steuermodus", NL = "number.nachbau_wr_netz_ladeleistung";
const NE = "number.nachbau_wr_netz_entladeleistung", SOC = "sensor.nachbau_wr_ladestand";
const MODUS = "input_select.akku_modus", ENDE = "input_datetime.akku_steuerung_ende";

// ---- Vorbereitung: 1.x aus (wie im Ablauf des Nutzers), Eintrag, Helfer wie in 1.x, Nachbau ----
for (const alt of await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_logger" })) {
  if (!alt.disabled_by) await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
}
let eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (eintrag && eintrag.state !== "loaded" && !eintrag.disabled_by) {
  await ha.callWS({ type: "config_entries/reload", entry_id: eintrag.entry_id }).catch(() => {});
  await bis(async () => (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0].state === "loaded", 30000);
  eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
}
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);
const diag = async () => (await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${eintrag.entry_id}`)).json()).data.steuerung;
// Startzeit fürs Logbuch nach der Uhr von HA (HA filtert nach seiner Uhr; die Uhr des Rechners geht leicht anders)
const haJetzt = async () => (await (await ha.fetchWithAuth("/api/template", { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ template: "{{ utcnow().isoformat() }}" }) })).text()).trim();

const HELFER = [
  ["input_select", { name: "akku_modus", options: ["Automatik", "Laden aus Netz", "Entladen"] }],
  ["input_number", { name: "akku_ladeleistung", min: 500, max: 12800, step: 100, mode: "slider", unit_of_measurement: "W" }],
  ["input_number", { name: "akku_ziel_ladestand", min: 10, max: 100, step: 5, mode: "slider", unit_of_measurement: "%" }],
  ["input_number", { name: "akku_hochstdauer", min: 0.5, max: 12, step: 0.5, mode: "slider", unit_of_measurement: "h" }],
  ["input_datetime", { name: "akku_steuerung_ende", has_date: true, has_time: true }],
  ["input_boolean", { name: "akku_laden_halten" }], ["input_boolean", { name: "akku_halten_sperre_eingriff" }],
  ["input_boolean", { name: "akku_bremse_eingriff" }],
  ["input_datetime", { name: "akku_handbetrieb_bis", has_date: true, has_time: true }],  // ab 1.56.0 (B-118)
];
for (const [dom, cfg] of HELFER) {
  if (!(await zustand(`${dom}.${cfg.name}`))) await ha.callWS({ type: `${dom}/create`, ...cfg });
}
check("Helfer wie in 1.x da", (await bis(async () => (await zustand(MODUS)) && (await zustand(ENDE)), 10000)) !== null);
await svc("input_number", "set_value", { entity_id: "input_number.akku_ladeleistung", value: 2500 });
await svc("input_number", "set_value", { entity_id: "input_number.akku_ziel_ladestand", value: 60 });
await svc("input_number", "set_value", { entity_id: "input_number.akku_hochstdauer", value: 1 });
await svc("input_boolean", "turn_off", { entity_id: "input_boolean.akku_laden_halten" });

async function steuerOptionen(eingabe) {
  let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "steuerung" });
  if (f.type !== "form") return f;
  return ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, eingabe);
}
const WR = { st_steuermodus: SM, st_netz_laden: NL, st_netz_entladen: NE, st_soc: SOC };
const eingabe = (stufe, extra = {}) => ({ steuerung_stufe: stufe, steuerung_ziel: "mobile_app_testhandy", wechselrichter: WR, helfer: {},
                                          erweitert: { st_opt_auto: "auto", st_opt_laden: "charge_from_grid", st_opt_entladen: "discharge_to_grid",
                                                       st_opt_sperren: "block_discharging", ...extra } });

// sauber anfangen: keine alte Automation vom letzten Lauf, Stufe aus, Modus Automatik, Nachbau auf auto, Liste leer
await ha.fetchWithAuth("/api/config/automation/config/test_alte_steuerung", { method: "DELETE" });
await steuerOptionen(eingabe("aus"));
await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
await nachbau({ fehler: false, zahl_fehler: false, weg: false, soc: 40, modus: "auto", liste_leeren: true });
await svc("nachbau_handy", "leeren");
await sleep(1500);

// ---- 1) Stufe „aus“ (wie ein Eintrag aus 2.0.0b1 ohne diese Optionen): nichts läuft ----
let d = await diag();
check("Stufe aus: Steuerung läuft nicht", d && d.laeuft === false && d.stufe === "aus", J(d));
await svc("input_select", "select_option", { entity_id: MODUS, option: "Laden aus Netz" });
await sleep(3000);
check("Stufe aus: kein Schreiben", (await geschrieben()).length === 0, J(await geschrieben()));
await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });

// ---- 2) Dialog: Pflichtfelder ----
let r = await steuerOptionen({ ...eingabe("aktiv"), wechselrichter: {} });
check("Dialog: ohne Wechselrichter-Entitäten Fehler", r.type === "form" && r.errors?.base === "steuer_unvollstaendig", J(r.errors));

// ---- 3) Nur beobachten: kein Dienst, Probelauf im Schatten ----
const t3 = await haJetzt();
r = await steuerOptionen(eingabe("beobachten"));
check("Dialog: Beobachten gespeichert", r.type === "create_entry", r.type);
await sleep(1500);
d = await diag();
check("Beobachten: läuft, wirksam beobachten", d.laeuft && d.wirksam === "beobachten", J(d));
const endeVorher = await wert(ENDE);
await svc("input_select", "select_option", { entity_id: MODUS, option: "Laden aus Netz" });
await sleep(4000);
await nachbau({ soc: 61 });
await sleep(6000);
const log3 = (await ha.callWS({ type: "logbook/get_events", start_time: t3, entity_ids: [MODUS] })).filter((e) => (e.message || "").includes("Nur beobachten"));
const texte3 = log3.map((e) => e.message);
check("Beobachten: Wechselrichter unberührt", (await geschrieben()).length === 0 && (await wert(SM)) === "auto", J(await geschrieben()));
check("Beobachten: Ende-Helfer unberührt", (await wert(ENDE)) === endeVorher, `${endeVorher} → ${await wert(ENDE)}`);
check("Beobachten: Modus-Helfer unberührt (bleibt „Laden aus Netz“)", (await wert(MODUS)) === "Laden aus Netz");
check("Beobachten: kein Push", (await pushes()).length === 0);
check("Beobachten: Logbuch „würde … charge_from_grid“", texte3.some((m) => m.includes("„charge_from_grid“")), J(texte3));
check("Beobachten: Logbuch „würde … 2500“", texte3.some((m) => m.includes("Netz-Ladeleistung") && m.includes("2500")));
check("Beobachten: am Ziel „würde Automatik“ und „würde melden: … beendet“",
      texte3.some((m) => m.includes("„Automatik“")) && texte3.some((m) => m.includes("würde melden") && m.includes("beendet")), J(texte3));
check("Beobachten: danach „würde … auto“", texte3.some((m) => m.includes("„auto“")));
check("Beobachten: keine Fehlermeldung „Achtung“", !texte3.some((m) => m.includes("Achtung")));
await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
await nachbau({ soc: 40 });
await sleep(2000);

// ---- 4) Aktiv, aber die alte Automation „Akku-Steuerung“ läuft noch: 2.0 beobachtet, nur die alte schreibt ----
const BP = path.join(dir, "blueprints", "automation", "test");
fs.mkdirSync(BP, { recursive: true });
fs.writeFileSync(path.join(BP, "fronius_akku_steuerung.yaml"), bp1x("fronius_akku_steuerung.yaml"));
await svc("automation", "reload");
const automation = async (id, cfg) => (await ha.fetchWithAuth(`/api/config/automation/config/${id}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: J(cfg) })).status;
check("alte Automation angelegt", (await automation("test_alte_steuerung", { alias: "Test alte Akku-Steuerung", use_blueprint: { path: "test/fronius_akku_steuerung.yaml",
  input: { storage_mode_entity: SM, grid_charge_entity: NL, grid_discharge_entity: NE, soc_entity: SOC } } })) === 200);
// Alte Automation sicher einschalten: erst die echte (Attribut id; nach einem Start steht vorher ein Platzhalter da), dann
// so lange „an“ schalten, bis sie an ist – ein späteres Neuladen stellt sonst „aus“ vom letzten Lauf wieder her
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
const ALT = "automation.test_alte_akku_steuerung";
check("alte Automation an", (await automationAn(ALT, "test_alte_steuerung")) !== null, J(await zustand(ALT)));
r = await steuerOptionen(eingabe("aktiv"));
await sleep(1500);
d = await diag();
check("Aktiv + alte an: wirksam beobachten", d.stufe === "aktiv" && d.wirksam === "beobachten" && d.alte_an === 1, J(d));
const issue = await bis(async () => (await ha.callWS({ type: "repairs/list_issues" })).issues.find((i) => i.domain === NEU && i.issue_id === "steuer_doppelt"), 200000);  // 10 s entprellen + 60 s bestätigen, nach einem Neustart erst ab 120 s
check("Hinweis „Alte Automation Akku-Steuerung läuft noch“", !!issue, issue ? issue.translation_placeholders?.steuer_links
      : J((await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${eintrag.entry_id}`)).json()).data.hinweise));
await nachbau({ liste_leeren: true });
const t4 = await haJetzt();
await svc("input_select", "select_option", { entity_id: MODUS, option: "Laden aus Netz" });
await sleep(5000);
let liste = await geschrieben();
check("nur die alte schreibt (genau einmal Steuermodus, einmal Leistung)",
      J(liste) === J([["steuermodus", "charge_from_grid"], ["netz_ladeleistung", 2500]]), J(liste));
const log4 = (await ha.callWS({ type: "logbook/get_events", start_time: t4 })).map((e) => e.message || "");
check("2.0 schreibt daneben nur „würde …“ ins Logbuch", log4.some((m) => m.startsWith("Nur beobachten – würde")), J(log4.slice(0, 6)));
await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
await bis(async () => (await wert(SM)) === "auto", 15000);
await sleep(4000);
await svc("automation", "turn_off", { entity_id: ALT });
const weg = await bis(async () => !(await ha.callWS({ type: "repairs/list_issues" })).issues.find((i) => i.domain === NEU && i.issue_id === "steuer_doppelt"), 30000);
check("alte aus: Hinweis verschwindet", weg !== null);
d = await diag();
check("alte aus: wirksam aktiv", d.wirksam === "aktiv", J(d));

// ---- 5) Aktiv: Laden bis zum Ziel ----
await nachbau({ liste_leeren: true, soc: 40 });
await svc("nachbau_handy", "leeren");
const t5 = Date.now();
await svc("input_select", "select_option", { entity_id: MODUS, option: "Laden aus Netz" });
await bis(async () => (await geschrieben()).length >= 2, 15000);
liste = await geschrieben();
check("Aktiv: Steuermodus charge_from_grid, Leistung 2500", J(liste) === J([["steuermodus", "charge_from_grid"], ["netz_ladeleistung", 2500]]), J(liste));
const endeTs = (await zustand(ENDE)).attributes.timestamp * 1000;
check("Aktiv: Ende = jetzt + 1 h", Math.abs(endeTs - (t5 + 3600e3)) < 15e3, new Date(endeTs).toISOString());
await nachbau({ soc: 60.5 });
check("Ziel erreicht: Modus zurück auf Automatik", (await bis(async () => (await wert(MODUS)) === "Automatik", 15000)) !== null);
check("Ziel erreicht: Steuermodus auto", (await bis(async () => (await wert(SM)) === "auto", 15000)) !== null);
const p5 = await bis(async () => (await pushes()).find((m) => (m.title || "").includes("beendet")), 10000);
check("Ziel erreicht: Push „Akku-Steuerung beendet“ ans Handy", !!p5, p5 ? p5.message : J(await pushes()));
await sleep(6000);  // 3 s Pause und Zusatz-Aktionen, dazu der Lauf „modus“ des eigenen Wechsels
check("Ziel erreicht: „auto“ genau einmal geschrieben (B-178)", J((await geschrieben()).filter((x) => x[0] === "steuermodus"))
  === J([["steuermodus", "charge_from_grid"], ["steuermodus", "auto"]]), J(await geschrieben()));
check("Push-Text wie im Blueprint", p5 && p5.message === "Laden aus Netz beendet: Ziel-Ladestand erreicht. Akku 60 %, zurück auf Automatik.", p5?.message);

// ---- 6) Modbus-Aussetzer beim Start: erster Versuch scheitert, der zweite klappt ----
await nachbau({ liste_leeren: true, soc: 40, fehler: true });
await svc("nachbau_handy", "leeren");
await svc("input_select", "select_option", { entity_id: MODUS, option: "Laden aus Netz" });
await sleep(12000);
await nachbau({ fehler: false });
check("Aussetzer: zweiter Versuch setzt charge_from_grid", (await bis(async () => (await wert(SM)) === "charge_from_grid", 40000)) !== null, await wert(SM));
check("Aussetzer: keine Fehlermeldung", !(await pushes()).some((m) => (m.title || "").includes("Achtung")), J(await pushes()));
await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
await bis(async () => (await wert(SM)) === "auto", 20000);
await sleep(4000);

// ---- 6b) ab 1.44.6 (B-083): Netz-Ladeleistung lässt sich nicht schreiben (Steuermodus schon) – wie am 10.12. beim Nutzer ----
await nachbau({ liste_leeren: true, soc: 40, zahl_fehler: true, zahlen: { netz_ladeleistung: 0 } });
await svc("nachbau_handy", "leeren");
const t6b = Date.now();
await svc("input_select", "select_option", { entity_id: MODUS, option: "Laden aus Netz" });
const p6b = await bis(async () => (await pushes()).find((m) => (m.title || "").includes("Achtung")), 90000);
check("Leistung scheitert: nach 3 Versuchen Push „Akku-Steuerung – Achtung“", !!p6b, J(await pushes()));
check("Leistung scheitert: Text wie im Blueprint", p6b?.message === "Achtung: Die Netz-Ladeleistung ließ sich nicht auf 2500 W "
  + "stellen (steht auf 0.0 W, Akku-Modus „Laden aus Netz“). Die Automation versucht es alle 5 Minuten wieder.", p6b?.message);
check("Leistung scheitert: etwa 60 s für 3 Versuche (10 + 10 + 20 + 10 s)", Date.now() - t6b > 45000 && Date.now() - t6b < 80000,
  `${Math.round((Date.now() - t6b) / 1000)} s`);
check("Leistung scheitert: Steuermodus steht trotzdem", (await wert(SM)) === "charge_from_grid", await wert(SM));
await nachbau({ zahl_fehler: false });
// die Prüfung alle 5 min korrigiert erst, wenn der Modus seit 2 min steht
const p6c = await bis(async () => (await pushes()).find((m) => (m.title || "").includes("korrigiert")), 430000);
check("Prüfung: Push „Akku-Steuerung korrigiert“", !!p6c, J(await pushes()));
check("Prüfung: Text wie im Blueprint", p6c?.message === "Die Netz-Ladeleistung stand auf 0 W, eingestellt sind 2500 W – neu geschrieben.",
  p6c?.message);
check("Prüfung: Wechselrichter jetzt 2500 W", Number(await wert(NL)) === 2500, await wert(NL));
check("Prüfung: frühestens 2 min nach dem Moduswechsel", Date.now() - t6b > 120000, `${Math.round((Date.now() - t6b) / 1000)} s`);
await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
await bis(async () => (await wert(SM)) === "auto", 20000);
await sleep(4000);

// ---- 6c) ab 1.47.0 (B-073): „Automatik“, ein zweites Programm schreibt charge_from_grid 9 s nach jeder Korrektur ----
// Die Prüfung korrigiert erst, wenn der Akku-Modus seit 2 min steht (6b endete mit „Automatik“). „alt“ ginge nicht: das
// Zurückdatieren ist eine Zustandsänderung und löst einen Lauf „modus“ aus, der den Steuermodus gleich selbst stellt.
await nachbau({ liste_leeren: true, modus: "charge_from_grid", rueckfall: { wert: "charge_from_grid", nach: 9 } });
await svc("nachbau_handy", "leeren");
const t6c = await haJetzt();
const k6c = await bis(async () => (await geschrieben()).some((x) => x[0] === "steuermodus" && x[1] === "auto"), 430000);
check("Rückfall: Prüfung korrigiert auf auto", !!k6c, J(await geschrieben()));
const tTakt = new Date();
check("Rückfall: 9 s später wieder charge_from_grid (zweites Programm)", (await bis(async () => (await wert(SM)) === "charge_from_grid", 20000)) !== null, await wert(SM));
const HINWEIS6C = "Achtung: Der Speicher-Steuermodus stand gleich nach der Korrektur wieder auf „charge_from_grid“ (gesetzt war "
  + "„auto“, Akku-Modus „Automatik“). Meist schreibt dann ein zweites Programm über Modbus in den Wechselrichter – ein anderes "
  + "Modbus-Tool, eine zweite Integration oder eine Automation. Den Speicher darf nur eines steuern. Hinweise gibt das Protokoll "
  + "von fronius_modbus (Einstellungen → System → Protokolle). Die Automation stellt ihn bei jeder Prüfung (alle 5 Minuten) wieder richtig.";
const log6c = await bis(async () => { const l = (await ha.callWS({ type: "logbook/get_events", start_time: t6c, entity_ids: [MODUS] }))
  .map((e) => e.message || "").filter((m) => m.includes("gleich nach der Korrektur")); return l.length ? l : null; }, 20000);
check("Rückfall: Hinweis im Logbuch, Text wie im Blueprint 1.47.0", !!log6c && log6c.length === 1 && log6c[0] === HINWEIS6C, J(log6c));
const p6k = (await pushes()).filter((m) => (m.title || "").includes("korrigiert"));
check("Rückfall: Push „korrigiert“ wie bisher (einmal)", p6k.length === 1, J(await pushes()));
// Push des Hinweises nur bei einer Prüfung zur vollen oder halben Stunde (Minute % 30 < 5)
const vollHalb = tTakt.getMinutes() % 30 < 5;
const p6h = (await pushes()).filter((m) => (m.message || "").includes("gleich nach der Korrektur"));
check(`Rückfall: Push des Hinweises ${vollHalb ? "ja" : "nein"} (Prüfung ${tTakt.toTimeString().slice(0, 5)})`,
  p6h.length === (vollHalb ? 1 : 0) && (!vollHalb || (p6h[0].title === "Akku-Steuerung – Achtung")), J(p6h));
await nachbau({ rueckfall: {}, modus: "auto" });
await sleep(4000);

// ---- 6d) ab 1.56.0 (B-118): Handbetrieb – „Automatik“, der Wechselrichter steht von Hand auf charge_from_grid ----
const HB = "input_datetime.akku_handbetrieb_bis";
const haEpoch = async () => Number((await (await ha.fetchWithAuth("/api/template", { method: "POST", headers: { "Content-Type": "application/json" },
  body: J({ template: "{{ now().timestamp() | int }}" }) })).text()).trim());
// bis 25 s nach der nächsten Prüfung (alle 5 Minuten zur Sekunde 0, nach der Uhr von HA) warten; gibt deren Minute zurück
const nachPruefung = async () => { const e = await haEpoch(); const p = Math.ceil((e + 1) / 300) * 300; await sleep((p - e + 25) * 1000);
  return new Date(p * 1000); };
await svc("input_datetime", "set_datetime", { entity_id: HB, timestamp: (await haEpoch()) + 3600 });
const hbText = (await (await ha.fetchWithAuth("/api/template", { method: "POST", headers: { "Content-Type": "application/json" },
  body: J({ template: `{{ state_attr('${HB}', 'timestamp') | timestamp_custom('%d.%m. %H:%M') }}` }) })).text()).trim();
await nachbau({ liste_leeren: true, modus: "charge_from_grid" });
await svc("nachbau_handy", "leeren");
const t6d = await haJetzt();
const p6d = await nachPruefung();
check("Handbetrieb: Prüfung stellt nicht zurück", !(await geschrieben()).some((x) => x[0] === "steuermodus")
  && (await wert(SM)) === "charge_from_grid", J({ liste: await geschrieben(), sm: await wert(SM) }));
check("Handbetrieb: kein Push", (await pushes()).length === 0, J(await pushes()));
const HAND6D = `Handbetrieb bis ${hbText}: Der Speicher-Steuermodus steht auf „charge_from_grid“, der Akku-Modus ist „Automatik“ – nicht zurückgestellt.`;
const log6d = (await ha.callWS({ type: "logbook/get_events", start_time: t6d, entity_ids: [MODUS] })).map((e) => e.message || "")
  .filter((m) => m.startsWith("Handbetrieb"));
const halb6d = p6d.getMinutes() % 30 < 5;
check(`Handbetrieb: Logbuch ${halb6d ? "mit" : "ohne"} Zeile (Prüfung ${p6d.toTimeString().slice(0, 5)}), Text wie im Blueprint 1.56.0`,
  J(log6d) === J(halb6d ? [HAND6D] : []), J({ log6d, HAND6D }));
// Handbetrieb vorbei → die nächste Prüfung korrigiert wieder
await svc("input_datetime", "set_datetime", { entity_id: HB, timestamp: (await haEpoch()) - 60 });
await nachPruefung();
check("Handbetrieb vorbei: Prüfung korrigiert auf auto", (await bis(async () => (await wert(SM)) === "auto", 20000)) !== null
  && (await geschrieben()).some((x) => x[0] === "steuermodus" && x[1] === "auto"), J(await geschrieben()));
check("Handbetrieb vorbei: Push „Akku-Steuerung korrigiert“", (await pushes()).some((m) => (m.title || "").includes("korrigiert")), J(await pushes()));
await nachbau({ modus: "auto" });
await sleep(4000);

// ---- 7) Sperre: ein nicht erlaubter Benutzer stellt „Laden aus Netz“ → zurück, Push ----
await steuerOptionen(eingabe("aktiv", { steuerung_erlaubt: "jemand-anderes" }));
await sleep(1500);
await nachbau({ liste_leeren: true });
await svc("nachbau_handy", "leeren");
await svc("input_select", "select_option", { entity_id: MODUS, option: "Laden aus Netz" });
check("Sperre: Modus zurück auf Automatik", (await bis(async () => (await wert(MODUS)) === "Automatik", 15000)) !== null);
const p7 = await bis(async () => (await pushes()).find((m) => (m.title || "").includes("gesperrt")), 10000);
check("Sperre: Push „Akku-Steuerung gesperrt“", !!p7, p7?.message);
await sleep(4000);
check("Sperre: nie charge_from_grid", !(await geschrieben()).some(([, v]) => v === "charge_from_grid"), J(await geschrieben()));
await steuerOptionen(eingabe("aktiv"));
await sleep(1500);

// ---- 8) Neustart mit abgelaufenem Ende: beim Start zurück auf Automatik ----
await nachbau({ liste_leeren: true, soc: 40 });
await svc("input_select", "select_option", { entity_id: MODUS, option: "Laden aus Netz" });
await bis(async () => (await wert(SM)) === "charge_from_grid", 15000);
await sleep(2000);
const bald = Math.floor(Date.now() / 1000) + 20;
await svc("input_datetime", "set_datetime", { entity_id: ENDE, timestamp: bald });
await sleep(1000);
await svc("nachbau_handy", "leeren");
execFileSync("docker", ["stop", "-t", "30", CONTAINER]);
await sleep(Math.max(0, bald * 1000 - Date.now()) + 3000);  // Ende verstreicht, während HA aus ist
execFileSync("docker", ["start", CONTAINER]);
ha.close();
ha = await verbinden();
eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
// der Nachbau beginnt nach dem Neustart wieder bei „auto“ und 50 %; der Modus-Helfer kommt als „Laden aus Netz“ zurück
check("Neustart: Modus zurück auf Automatik", (await bis(async () => (await wert(MODUS)) === "Automatik", 30000)) !== null, await wert(MODUS));
const p8 = await bis(async () => (await pushes()).find((m) => (m.message || "").includes("Höchstdauer")), 15000);
check("Neustart: Push „… Höchstdauer abgelaufen“", !!p8, J(await pushes()));

// ---- 9) Neustart mit „Aktiv“, während die alte Automation an ist: 2.0 schreibt beim Start nichts, die alte beendet ----
await svc("automation", "turn_on", { entity_id: ALT });
check("vor Neustart: wirksam beobachten", (await bis(async () => (await diag()).wirksam === "beobachten", 10000)) !== null, J(await diag()));
await nachbau({ liste_leeren: true, soc: 40 });
await svc("input_select", "select_option", { entity_id: MODUS, option: "Laden aus Netz" });
await bis(async () => (await wert(SM)) === "charge_from_grid", 15000);
await sleep(2000);
const bald9 = Math.floor(Date.now() / 1000) + 20;
await svc("input_datetime", "set_datetime", { entity_id: ENDE, timestamp: bald9 });
await sleep(1000);
await svc("nachbau_handy", "leeren");
execFileSync("docker", ["stop", "-t", "30", CONTAINER]);
await sleep(Math.max(0, bald9 * 1000 - Date.now()) + 3000);
execFileSync("docker", ["start", CONTAINER]);
ha.close();
ha = await verbinden();
const t9 = new Date(Date.now() - 120e3).toISOString();
d = await bis(async () => { const x = await diag(); return x && x.laeuft ? x : null; }, 30000);
check("Neustart (alte an): 2.0 gleich nach dem Start nur beobachtend", d && d.wirksam === "beobachten" && d.alte_an === 1, J(d));
check("Neustart (alte an): die alte stellt auf Automatik", (await bis(async () => (await wert(MODUS)) === "Automatik", 30000)) !== null, await wert(MODUS));
await sleep(8000);
check("Neustart (alte an): kein Push von 2.0", (await pushes()).length === 0, J(await pushes()));
const log9 = (await ha.callWS({ type: "logbook/get_events", start_time: t9 })).map((e) => e.message || "").filter((m) => m.startsWith("Nur beobachten"));
console.log(`  (Logbuch 2.0 nach dem Neustart: ${J(log9)})`);
await svc("automation", "turn_off", { entity_id: ALT });

// ---- aufräumen: alte Automation und Blueprint weg, Stufe aus ----
await ha.fetchWithAuth("/api/config/automation/config/test_alte_steuerung", { method: "DELETE" });
fs.rmSync(path.join(BP, "fronius_akku_steuerung.yaml"), { force: true });
await svc("automation", "reload");
await steuerOptionen(eingabe("aus"));
ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
