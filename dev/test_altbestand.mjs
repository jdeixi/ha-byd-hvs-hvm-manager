// Altbestand aus 1.x (Z-038) im Wegwerf-HA, in einem FRISCHEN Ordner:
//   sh dev/wegwerf_ha.sh <neuer Ordner> start mit-alt ; node dev/test_altbestand.mjs <neuer Ordner>
// 1) Umzug übernimmt die Eingaben der Blueprint-Automationen „Zellwarnung“/„Frühwarnung“ als Vorgaben (Stufe bleibt).
// 2) Hinweis „Alte Warn-Automation läuft noch“, wenn eine Warnung auf „Aktiv“ steht und eine alte derselben Art an ist;
//    weg, sobald sie aus ist. Eine handgeschriebene Zellwarnung zählt mit, eine fremde Automation nicht.
// 3) Die Regeln der Übernahme (zwei gleiche, Werte außerhalb, unklares Ziel) direkt mit dem Python von HA im Container.
// 1b) Steuerung: Der Umzug merkt die Eingaben der alten Steuer-Automationen (Akku-Steuerung, Vollladen) in entry.data;
//     die Dialoge zeigen sie auch, wenn die alten Automationen danach gelöscht sind. Stufen bleiben „Aus“, Optionen leer.
// 1c) Aufräum-Liste (Menü „Aufräumen nach dem Umzug“): alte Automationen je Funktion mit Urteil, Blueprint-Dateien,
//     nur lesend (Eintrag danach gleich). „kann gelöscht werden“ erst, wenn kein Wert der alten Automation verloren geht;
//     „erst speichern“ nur, wenn der Dialog ihre Werte wirklich zeigt (geprüft: Dialog speichern → in den Optionen); bei
//     mehreren alten Automationen einer Funktion „selbst vergleichen“. Eine ohne Blueprint-Datei („nicht verfügbar“) wird
//     auf beiden Fassungen gefunden; ihr Urteil muss zu dem passen, was der Dialog wirklich zeigt (gemessen: beide
//     Fassungen „nicht lesbar“, der Dialog zeigt ihre Werte nicht).
// Nur Testdaten. Ändert und löscht in HA nur, was der Test selbst angelegt hat.
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";
// Blueprints von 1.x aus einem festen Commit, nie aus dem Arbeitsbaum (dort arbeitet der Tab „Entwicklung“)
const BP_COMMIT = process.env.BP_COMMIT || "0e59278"; // v1.44.2
const bp1x = (n) => execFileSync("git", ["-C", path.join("..", "ha-byd-hvs-hvm-logger"), "show", `${BP_COMMIT}:blueprints/automation/${n}`]);

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CONTAINER = process.env.HA_CONTAINER || "zwei-null-ha";
const NEU = "fronius_battery_manager", ALT = "byd_hvs_logger";
const dir = process.argv[2];
if (!dir) { console.error("Ordner fehlt"); process.exit(2); }
let ok = 0, fail = 0;
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} ${name}${info !== "" ? `  (${info})` : ""}`); return cond; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const J = (x) => JSON.stringify(x);

for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 180) process.exit(2); await sleep(1000); }
const ha = await haTest(dir);
for (let i = 0; i < 120; i++) { if ((await ha.callWS({ type: "get_config" })).state === "RUNNING") break; await sleep(1000); }
await sleep(3000);
const flow = (handler) => ha.api("/api/config/config_entries/flow", { handler, show_advanced_options: false });
const step = (id, data) => ha.api(`/api/config/config_entries/flow/${id}`, data);
const eintraege = (domain) => ha.callWS({ type: "config_entries/get", domain });
const warteAuf = async (domain, soll, s = 40) => { for (let i = 0; i < s; i++) { if ((await eintraege(domain)).map((e) => e.state).join(",") === soll) return true; await sleep(1000); } return false; };
const svc = (domain, service, data = {}) => ha.callWS({ type: "call_service", domain, service, service_data: data });
const zustand = async (e) => (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id === e);
const bis = async (f, s = 150) => { for (let i = 0; i < s; i++) { const r = await f(); if (r) return r; await sleep(1000); } return null; };
const hinweis = async () => (await ha.callWS({ type: "repairs/list_issues" })).issues.find((i) => i.domain === NEU && i.issue_id === "warn_doppelt" && !i.ignored);
const automation = async (id, cfg) => (await ha.fetchWithAuth(`/api/config/automation/config/${id}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: J(cfg) })).status;

if ((await eintraege(NEU)).length) { console.error("Ordner nicht frisch: 2.0 ist schon eingerichtet"); process.exit(2); }

// Blueprints von 1.x wie bei einem Nutzer, der sie importiert hat (Ordner egal, es zählt der Dateiname)
const BP = path.join(dir, "blueprints", "automation", "test");
fs.mkdirSync(BP, { recursive: true });
for (const n of ["byd_akku_zellwarnung.yaml", "byd_akku_fruehwarnung.yaml"]) fs.writeFileSync(path.join(BP, n), bp1x(n));
// ein anderer Blueprint (wie die Steuerung), der dieselbe Kennzahl liest: darf nie als alte Warnung gelten
fs.writeFileSync(path.join(BP, "andere_steuerung.yaml"), `blueprint:
  name: Andere Steuerung (Test)
  domain: automation
  input:
    sensor:
      default: sensor.akku_tiefste_zellspannung
      selector:
        entity: {}
triggers:
  - trigger: numeric_state
    entity_id: !input sensor
    below: 3.0
actions:
  - action: persistent_notification.create
    data:
      message: Steuerung
`);
const vorlage = async (tpl) => (await (await ha.fetchWithAuth("/api/template", { method: "POST", body: J({ template: tpl }) })).text()).trim();
const ALT_ZAHL = "{{ integration_entities('byd_hvs_logger') | count }}";  // so prüft die Automation „BMS-Log lesen“ des Entwicklers

// 1.x mit Nachbau byd_hvs
if (!(await eintraege("byd_hvs")).length) await ha.api("/api/config/config_entries/flow", { handler: "byd_hvs" });
await sleep(3000);
let f = await flow(ALT), r = await step(f.flow_id, { abfrage_s: 45, bmslog_h: 3 });
check("1.x eingerichtet", r.type === "create_entry", r.type);
check("1.x läuft", await warteAuf(ALT, "loaded"));
await sleep(5000);
const zahl1 = await vorlage(ALT_ZAHL);
check("integration_entities('byd_hvs_logger') > 0, solange 1.x läuft", Number(zahl1) > 0, zahl1);

// Automationen: zwei aus den Blueprints (eigene Werte), eine handgeschriebene Zellwarnung, eine fremde
const HANDY = [{ action: "notify.mobile_app_testhandy", data: { title: "{{ title }}", message: "{{ message }}" } }];
const s1 = await automation("alt_zell", { alias: "Alte Zellwarnung", use_blueprint: { path: "test/byd_akku_zellwarnung.yaml", input: { min_cell_v: 2.75, spread_mv: 400, cooldown_hours: 12, dashboard_url: "/lovelace/test#akku", notify_actions: HANDY } } });
const s2 = await automation("alt_frueh", { alias: "Alte Fruehwarnung", use_blueprint: { path: "test/byd_akku_fruehwarnung.yaml", input: { jump_limit: 12, check_time: "10:30:00", dashboard_url: "/lovelace/test#akku", notify_actions: HANDY } } });
const s3 = await automation("hand_zell", { alias: "Handgeschriebene Zellwarnung", triggers: [{ trigger: "numeric_state", entity_id: "sensor.akku_tiefste_zellspannung", below: 2.8, for: { minutes: 1 } }], actions: [{ action: "persistent_notification.create", data: { message: "Zelle tief" } }] });
const s4 = await automation("fremd", { alias: "Fremde Automation", triggers: [{ trigger: "time", at: "07:00:00" }], actions: [{ action: "persistent_notification.create", data: { message: "Guten Morgen" } }] });
const s5 = await automation("steuer", { alias: "Steuer Automation", use_blueprint: { path: "test/andere_steuerung.yaml", input: {} } });
check("Fünf Automationen angelegt", [s1, s2, s3, s4, s5].every((s) => s === 200), J([s1, s2, s3, s4, s5]));
const A = { zell: "automation.alte_zellwarnung", frueh: "automation.alte_fruehwarnung", hand: "automation.handgeschriebene_zellwarnung", fremd: "automation.fremde_automation", steuer: "automation.steuer_automation" };
// Zwei alte Steuer-Automationen aus den Blueprints von 1.x, je mit einem eigenen Helfer (Z-038, Teil Steuerung)
for (const n of ["fronius_akku_steuerung.yaml", "fronius_akku_vollladen.yaml"]) fs.writeFileSync(path.join(BP, n), bp1x(n));
const s6 = await automation("alt_steuer", { alias: "Alte Steuerung", use_blueprint: { path: "test/fronius_akku_steuerung.yaml", input: {
  power_entity: "input_number.test_leistung", storage_mode_entity: "select.test_steuermodus", grid_charge_entity: "number.test_netz_laden",
  grid_discharge_entity: "number.test_netz_entladen" } } });
const s7 = await automation("alt_voll", { alias: "Alter Vollladen", use_blueprint: { path: "test/fronius_akku_vollladen.yaml", input: { days_entity: "input_number.test_tage" } } });
check("Zwei alte Steuer-Automationen angelegt", s6 === 200 && s7 === 200, J([s6, s7]));
A.steuer_alt = "automation.alte_steuerung"; A.voll_alt = "automation.alter_vollladen";
check("Alle Test-Automationen laufen", !!(await bis(async () => { for (const e of Object.values(A)) { const z = await zustand(e); if (!z || z.state !== "on") return false; } return true; }, 30)));

// 1) Umzug
await ha.callWS({ type: "config_entries/disable", entry_id: (await eintraege(ALT))[0].entry_id, disabled_by: "user" });
await warteAuf(ALT, "not_loaded");
const zahl2 = await vorlage(ALT_ZAHL);
check("1.x deaktiviert: integration_entities('byd_hvs_logger') = 0", zahl2 === "0", zahl2);
f = await flow(NEU);
check("Dialog fragt „Von 1.x übernehmen“", f.type === "form" && f.step_id === "umzug", `${f.type} ${f.step_id || f.reason || ""}`);
r = await step(f.flow_id, { uebernehmen: true });
check("Umzug angelegt", r.type === "create_entry", r.type);
check("2.0 läuft", await warteAuf(NEU, "loaded"));
const zahl3 = await vorlage(ALT_ZAHL);
check("Nach dem Umzug: integration_entities('byd_hvs_logger') = 0 (alter Shell-Leser liefe wieder)", zahl3 === "0", zahl3);
const eintrag = (await eintraege(NEU))[0];
// Optionen lesen: über den Dialog (Vorgaben = gespeicherte Werte)
async function formular(schritt = "warnungen") {
  const f0 = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  const f1 = await ha.api(`/api/config/config_entries/options/flow/${f0.flow_id}`, { next_step_id: schritt });
  const werte = {};
  const lauf = (schema) => { for (const s of schema || []) { if (s.type === "expandable") lauf(s.schema); else werte[s.name] = s.description && s.description.suggested_value !== undefined ? s.description.suggested_value : s.default; } };
  lauf(f1.data_schema);
  await ha.fetchWithAuth(`/api/config/config_entries/options/flow/${f1.flow_id}`, { method: "DELETE" });
  return werte;
}
const w = await formular();
check("Zell: 2,75 V, 400 mV, Sperre 12 h übernommen", w.zell_min_v === 2.75 && w.zell_spreizung_mv === 400 && w.zell_sperre_h === 12, J([w.zell_min_v, w.zell_spreizung_mv, w.zell_sperre_h]));
check("Zell: nicht gesetzte Felder bleiben bei der Vorgabe (1 min, 10 min)", w.zell_min_dauer === 1 && w.zell_spreizung_dauer === 10, J([w.zell_min_dauer, w.zell_spreizung_dauer]));
check("Früh: Sprung 12, Prüfzeit 10:30 übernommen", w.frueh_sprung === 12 && String(w.frueh_zeit).startsWith("10:30"), J([w.frueh_sprung, w.frueh_zeit]));
check("Wohin: Test-Handy, Link übernommen", w.warn_ziel === "mobile_app_testhandy" && w.warn_link === "/lovelace/test#akku", J([w.warn_ziel, w.warn_link]));
check("Stufen bleiben „beobachten“", w.zellwarnung_stufe === "beobachten" && w.fruehwarnung_stufe === "beobachten", J([w.zellwarnung_stufe, w.fruehwarnung_stufe]));
const logs = execFileSync("sh", ["-c", `docker logs ${CONTAINER} 2>&1`], { maxBuffer: 64 * 1024 * 1024 }).toString();  // HA schreibt auf stderr
const zeile = logs.split("\n").find((l) => l.includes("Umzug von 1.x, Warnungen:")) || "";
check("Protokoll nennt die beiden Blueprint-Automationen, nicht die anderen", zeile.includes(A.zell) && zeile.includes(A.frueh) && !zeile.includes(A.hand) && !zeile.includes(A.fremd), zeile.slice(zeile.indexOf("Warnungen:"), zeile.indexOf("Warnungen:") + 160));

// 1b) Steuerung: gemerkt, nicht übernommen
const gespeichert = () => JSON.parse(fs.readFileSync(path.join(dir, ".storage", "core.config_entries"), "utf8")).data.entries.find((e) => e.domain === NEU);
const ge = await bis(async () => { const e = gespeichert(); return e && e.data.umzug_vorgaben ? e : null; }, 20);
const gm = (ge && ge.data.umzug_vorgaben) || {};
check("entry.data merkt Steuerung (Leistung, Steuermodus) und Vollladen (Tage)", gm.steuerung && gm.steuerung.st_leistung === "input_number.test_leistung"
  && gm.steuerung.st_steuermodus === "select.test_steuermodus" && gm.vollladen && gm.vollladen.vl_tage === "input_number.test_tage", J(gm));
check("nur die beiden Funktionen gemerkt, keine Stufe", J(Object.keys(gm).sort()) === J(["steuerung", "vollladen"])
  && !Object.values(gm).some((w) => Object.keys(w).some((k) => k.endsWith("_stufe"))), J(Object.keys(gm)));
const opt = (ge && ge.options) || {};
// Stufen stehen gar nicht in den Optionen: jede Funktion bleibt bei ihrer Vorgabe (Steuerung „aus“, Warnungen „beobachten“)
check("Optionen: nichts davon übernommen, keine Stufe gesetzt", opt.st_leistung === undefined && opt.vl_tage === undefined
  && !Object.keys(opt).some((k) => k.endsWith("_stufe")), J(Object.keys(opt)));
const zeile2 = logs.split("\n").find((l) => l.includes("Umzug von 1.x, Steuerung:")) || "";
check("Protokoll: Steuerung gemerkt für steuerung, vollladen (ohne IDs)", /steuerung \(\d+\), vollladen \(\d+\)/.test(zeile2) && !zeile2.includes("test_leistung"), zeile2.slice(zeile2.indexOf("Steuerung:")));
let st = await formular("steuerung"), vl = await formular("vollladen");
check("Dialog „Akku-Steuerung“: Leistung aus der alten Automation, Stufe aus", st.st_leistung === "input_number.test_leistung" && st.steuerung_stufe === "aus", J([st.st_leistung, st.steuerung_stufe]));
check("Dialog „Vollladen“: Tage aus der alten Automation, Stufe aus", vl.vl_tage === "input_number.test_tage" && vl.vollladen_stufe === "aus", J([vl.vl_tage, vl.vollladen_stufe]));
const zp = await formular("zeitplan");
check("Dialog ohne alte Automation: Vorgabe des Pakets", zp.zp_plan === "input_text.akku_zeitplan_zeiten", J(zp.zp_plan));

// 1c) Aufräum-Liste
async function aufraeumen() {
  const f0 = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  const f1 = await ha.api(`/api/config/config_entries/options/flow/${f0.flow_id}`, { next_step_id: "aufraeumen" });
  const f2 = await ha.api(`/api/config/config_entries/options/flow/${f1.flow_id}`, { next_step_id: "init" });
  await ha.fetchWithAuth(`/api/config/config_entries/options/flow/${f2.flow_id}`, { method: "DELETE" }).catch(() => {});
  return { f1, f2, liste: (f1.description_placeholders || {}).liste || "" };
}
// Dialog speichern wie die Oberfläche: alle gezeigten Werte (Vorgaben) zurückschicken, Abschnitte verschachtelt
async function speichern(schritt, extra = {}) {
  const f0 = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  const f1 = await ha.api(`/api/config/config_entries/options/flow/${f0.flow_id}`, { next_step_id: schritt });
  const werte = (schema) => { const o = {}; for (const s of schema || []) { const v = s.type === "expandable" ? werte(s.schema)
    : (s.description && s.description.suggested_value !== undefined ? s.description.suggested_value : s.default); if (v !== undefined && v !== null && v !== "") o[s.name] = v; } return o; };
  return ha.api(`/api/config/config_entries/options/flow/${f1.flow_id}`, { ...werte(f1.data_schema), ...extra });
}
const NOETIG = "noch nötig, solange 2.0 nicht auf „Aktiv“ steht";
const vorher1c = J(gespeichert());
let a1 = await aufraeumen();
check("Aufräumen: Menü mit der Liste, „Zurück“ führt ins Hauptmenü", a1.f1.type === "menu" && a1.f1.step_id === "aufraeumen"
  && J(a1.f1.menu_options) === J(["init"]) && a1.f2.type === "menu" && a1.f2.step_id === "init", `${a1.f1.type} ${a1.f1.step_id} → ${a1.f2.step_id}`);
let L = a1.liste;
console.log(L.split("\n").map((z) => "    | " + z).join("\n"));
check("Aufräumen: Zellwarnung – alte noch nötig, handgeschriebene selbst prüfen", L.includes("**Zellwarnung** (2.0: Nur beobachten)")
  && L.includes(`- Alte Zellwarnung (\`${A.zell}\`) – an – ${NOETIG}`)
  && L.includes(`- Handgeschriebene Zellwarnung (\`${A.hand}\`) – an – ohne Blueprint von 1.x – selbst prüfen`));
check("Aufräumen: Frühwarnung, Akku-Steuerung, Vollladen – je an, noch nötig", L.includes(`(\`${A.frueh}\`) – an – ${NOETIG}`)
  && L.includes("**Akku-Steuerung** (2.0: Aus)") && L.includes(`(\`${A.steuer_alt}\`) – an – ${NOETIG}`)
  && L.includes("**Vollladen** (2.0: Aus)") && L.includes(`(\`${A.voll_alt}\`) – an – ${NOETIG}`));
check("Aufräumen: fremde Automation und anderer Blueprint fehlen", !L.includes(A.fremd) && !L.includes(A.steuer) && !L.includes("andere_steuerung"));
check("Aufräumen: Funktionen ohne alte Automation fehlen", !L.includes("**Zeitplan**") && !L.includes("**Laden & Halten**"));
check("Aufräumen: Blueprint-Dateien je 1× benutzt", ["byd_akku_fruehwarnung", "byd_akku_zellwarnung", "fronius_akku_steuerung", "fronius_akku_vollladen"]
  .every((n) => L.includes(`- \`test/${n}.yaml\` – noch von 1 Automation(en) benutzt`)));
check("Aufräumen: Helfer bleiben", L.trim().endsWith("Die Helfer von 1.x (input_boolean, input_number, …) bleiben: 2.0 liest sie."));
check("Aufräumen ändert nichts (Eintrag gleich, geladen)", J(gespeichert()) === vorher1c && (await eintraege(NEU))[0].state === "loaded");
// Vollladen aus: Eingaben beim Umzug gemerkt und unverändert → kann weg
await ha.callWS({ type: "call_service", domain: "automation", service: "turn_off", service_data: { entity_id: A.voll_alt } });
await bis(async () => (await zustand(A.voll_alt))?.state === "off", 10);
L = (await aufraeumen()).liste;
check("Aufräumen: Vollladen aus, Eingaben gemerkt → kann gelöscht werden", L.includes(`(\`${A.voll_alt}\`) – aus – kann gelöscht werden`),
  L.split("\n").find((z) => z.includes(A.voll_alt)));
// danach geändert (anderer Helfer) → erst speichern
await automation("alt_voll", { alias: "Alter Vollladen", use_blueprint: { path: "test/fronius_akku_vollladen.yaml", input: { days_entity: "input_number.test_tage2" } } });
// die gespeicherte Fassung (REST); das Neuladen prüft danach die Liste selbst („erst speichern“)
const neu = await bis(async () => { try { const c = await (await ha.fetchWithAuth("/api/config/automation/config/alt_voll")).json();
  return c.use_blueprint.input.days_entity === "input_number.test_tage2"; } catch { return false; } }, 20);
await sleep(2000);
// sie war aus und bleibt es nach dem Neuladen (HA nimmt den letzten Zustand)
check("alte Vollladen-Automation geändert (anderer Helfer), weiter aus", !!neu && (await zustand(A.voll_alt))?.state === "off", (await zustand(A.voll_alt))?.state);
await ha.callWS({ type: "call_service", domain: "automation", service: "turn_off", service_data: { entity_id: A.voll_alt } });
await bis(async () => (await zustand(A.voll_alt))?.state === "off", 10);
L = (await aufraeumen()).liste;
check("Aufräumen: Eingaben seit dem Umzug geändert → erst den Dialog „Vollladen“ speichern",
  L.includes(`(\`${A.voll_alt}\`) – aus – erst den Dialog „Vollladen“ einmal speichern (er zeigt ihre Eingaben, sonst gehen sie verloren), dann löschen`),
  L.split("\n").find((z) => z.includes(A.voll_alt)));
// Dialog speichern (Stufe bleibt „aus“) → Eingaben in den Optionen → kann weg
const sp = await speichern("vollladen");
check("Dialog „Vollladen“ gespeichert", sp.type === "create_entry", sp.type);
const og = await bis(async () => { const e = gespeichert(); return e && e.options.vl_tage === "input_number.test_tage2" ? e.options : null; }, 20);
check("Optionen: Tage aus der geänderten Automation, Stufe „aus“", !!og && og.vollladen_stufe === "aus", J(og && [og.vl_tage, og.vollladen_stufe]));
await warteAuf(NEU, "loaded");
L = (await aufraeumen()).liste;
check("Aufräumen: nach dem Speichern → kann gelöscht werden", L.includes(`(\`${A.voll_alt}\`) – aus – kann gelöscht werden`),
  L.split("\n").find((z) => z.includes(A.voll_alt)));
// eine zweite alte Vollladen-Automation → der Dialog liest keine mehr → beide „mehrere“, keine „kann weg“
await automation("alt_voll2", { alias: "Zweiter Vollladen", use_blueprint: { path: "test/fronius_akku_vollladen.yaml", input: { days_entity: "input_number.test_tage3" } } });
A.voll2 = "automation.zweiter_vollladen";
check("zweite alte Vollladen-Automation angelegt", !!(await bis(async () => !!(await zustand(A.voll2)), 20)));
await ha.callWS({ type: "call_service", domain: "automation", service: "turn_off", service_data: { entity_id: A.voll2 } });
await bis(async () => (await zustand(A.voll2))?.state === "off", 10);
L = (await aufraeumen()).liste;
check("Aufräumen: zwei alte Vollladen → beide „mehrere“, keine „kann weg“", [A.voll_alt, A.voll2].every((e) =>
  L.includes(`(\`${e}\`) – aus – mehrere alte Automationen – der Dialog „Vollladen“ übernimmt keine`)), L.split("\n").filter((z) => z.includes("vollladen")).join(" | "));
const vl2 = await formular("vollladen");
check("…und der Dialog zeigt den Wert der zweiten wirklich nicht", vl2.vl_tage !== "input_number.test_tage3", J(vl2.vl_tage));
await ha.fetchWithAuth("/api/config/automation/config/alt_voll2", { method: "DELETE" });
check("zweite gelöscht", !!(await bis(async () => !(await zustand(A.voll2)), 20)));
// Blueprint-Datei zuerst gelöscht: die Automation ist „nicht verfügbar“, wird aber gefunden (2024.11 nur über raw_config)
// eine Eingabe ohne Feld im Dialog „Zeitplan“ (die Notstromreserve gehört dem Dialog „Laden & Halten“), in 2.0 nirgends
// eingetragen → nie „kann weg“, sondern „selbst prüfen“ mit der Entität
fs.writeFileSync(path.join(BP, "fronius_akku_zeitplan.yaml"), bp1x("fronius_akku_zeitplan.yaml"));
const s8 = await automation("alt_zeit", { alias: "Alter Zeitplan", use_blueprint: { path: "test/fronius_akku_zeitplan.yaml", input: { reserve_entity: "number.test_reserve" } } });
A.zeit_alt = "automation.alter_zeitplan";
check("alte Zeitplan-Automation angelegt", s8 === 200 && !!(await bis(async () => (await zustand(A.zeit_alt))?.state === "on", 20)), String(s8));
await ha.callWS({ type: "call_service", domain: "automation", service: "turn_off", service_data: { entity_id: A.zeit_alt } });
await bis(async () => (await zustand(A.zeit_alt))?.state === "off", 10);
L = (await aufraeumen()).liste;
check("Aufräumen: Zeitplan mit fremder Reserve → selbst prüfen, nennt die Entität (nie „kann weg“)",
  L.includes(`(\`${A.zeit_alt}\`) – aus – sie nennt Entitäten, die in 2.0 nirgends eingetragen sind (\`number.test_reserve\`) – selbst prüfen`),
  L.split("\n").find((z) => z.includes(A.zeit_alt)));
const opt8 = J((gespeichert() || {}).options || {}) + J(((gespeichert() || {}).data || {}).umzug_vorgaben || {});
check("…und die Reserve steht wirklich nirgends in 2.0", !opt8.includes("number.test_reserve"));
// dazu ein Plan, dann die Blueprint-Datei weg → „nicht verfügbar“
await automation("alt_zeit", { alias: "Alter Zeitplan", use_blueprint: { path: "test/fronius_akku_zeitplan.yaml", input: { reserve_entity: "number.test_reserve", plan_entity: "input_text.test_plan" } } });
await sleep(3000);
fs.unlinkSync(path.join(BP, "fronius_akku_zeitplan.yaml"));
await ha.callWS({ type: "call_service", domain: "automation", service: "reload", service_data: {} });
check("ohne Blueprint-Datei: nicht verfügbar", !!(await bis(async () => (await zustand(A.zeit_alt))?.state === "unavailable", 20)), (await zustand(A.zeit_alt))?.state);
L = (await aufraeumen()).liste;
const zeitZeile = L.split("\n").find((z) => z.includes(A.zeit_alt)) || "";
const zpDialog = await formular("zeitplan");
const zeigt = zpDialog.zp_plan === "input_text.test_plan";
check("Aufräumen: nicht verfügbare Automation unter „Zeitplan“ gefunden", L.includes("**Zeitplan** (2.0: Aus)") && zeitZeile.includes(`(\`${A.zeit_alt}\`) – nicht verfügbar – `), zeitZeile);
if (zeigt) {  // der Dialog liest ihre Eingaben → „erst speichern“, und Speichern übernimmt sie wirklich
  check("Dialog zeigt ihren Plan → Urteil „erst speichern“", zeitZeile.includes("erst den Dialog „Zeitplan“ einmal speichern"), zeitZeile);
  const spz = await speichern("zeitplan");
  const oz = await bis(async () => { const e = gespeichert(); return e && e.options.zp_plan === "input_text.test_plan" ? e.options : null; }, 20);
  check("…gespeichert: Plan in den Optionen", spz.type === "create_entry" && !!oz, spz.type);
  await warteAuf(NEU, "loaded");
  L = (await aufraeumen()).liste;
  check("…danach kann sie weg", L.includes(`(\`${A.zeit_alt}\`) – nicht verfügbar – kann gelöscht werden`), L.split("\n").find((z) => z.includes(A.zeit_alt)));
} else {  // der Dialog liest sie nicht → nie „erst speichern“ oder „kann weg“
  check("Dialog zeigt ihren Plan nicht → Urteil „nicht lesbar – selbst vergleichen“",
    zeitZeile.includes("ihre Eingaben sind nicht lesbar – selbst mit dem Dialog „Zeitplan“ vergleichen"), zeitZeile);
}
check("Aufräumen: gelöschte Datei nicht mehr in der Liste", !L.includes("fronius_akku_zeitplan.yaml"));
await ha.fetchWithAuth("/api/config/automation/config/alt_zeit", { method: "DELETE" });

// alte Automationen löschen (nur die des Tests) → die Dialoge nehmen das Gemerkte
for (const id of ["alt_steuer", "alt_voll"]) await ha.fetchWithAuth(`/api/config/automation/config/${id}`, { method: "DELETE" });
check("alte Steuer-Automationen gelöscht", !!(await bis(async () => !(await zustand(A.steuer_alt)) && !(await zustand(A.voll_alt)), 20)));
L = (await aufraeumen()).liste;
check("Aufräumen: nach dem Löschen sind die Dateien frei", L.includes("- `test/fronius_akku_steuerung.yaml` – kann gelöscht werden")
  && L.includes("- `test/fronius_akku_vollladen.yaml` – kann gelöscht werden") && !L.includes("**Vollladen**") && !L.includes(A.zeit_alt));
st = await formular("steuerung"); vl = await formular("vollladen");
check("nach dem Löschen: Dialog „Akku-Steuerung“ zeigt das Gemerkte", st.st_leistung === "input_number.test_leistung" && st.st_steuermodus === "select.test_steuermodus", J([st.st_leistung, st.st_steuermodus]));
check("nach dem Löschen: Dialog „Vollladen“ zeigt die gespeicherte Option (geht dem Gemerkten vor)", vl.vl_tage === "input_number.test_tage2", J(vl.vl_tage));

// 2) Hinweis: solange beobachten keiner
await sleep(35000);
check("Beobachten: kein Hinweis", !(await hinweis()));
// Zellwarnung aktiv → alte Zell (Blueprint) und die handgeschriebene, nicht Früh, nicht fremd
const reg = await ha.callWS({ type: "config/entity_registry/list" });
const eid = (suffix) => (reg.find((e) => e.platform === NEU && e.unique_id === `${eintrag.entry_id}_${suffix}`) || {}).entity_id;
const STUFE = { zell: eid("zellwarnung_stufe"), frueh: eid("fruehwarnung_stufe") };
check("Stufen-Auswahl da", !!STUFE.zell && !!STUFE.frueh, J(STUFE));
await svc("select", "select_option", { entity_id: STUFE.zell, option: "aktiv" });
check("Zellwarnung auf aktiv", !!(await bis(async () => (await zustand(STUFE.zell)).state === "aktiv", 20)));
let h = await bis(hinweis, 150);
check("Aktiv + alte an: Hinweis erscheint", !!h);
L = (await aufraeumen()).liste;
check("Aufräumen bei Zellwarnung „Aktiv“: alte ausschalten, sonst kommt jede Warnung doppelt", L.includes("**Zellwarnung** (2.0: Aktiv)")
  && L.includes(`- Alte Zellwarnung (\`${A.zell}\`) – an – ausschalten: solange sie an ist, kommt jede Warnung doppelt`)
  && L.includes(`(\`${A.hand}\`) – an – ohne Blueprint von 1.x – selbst prüfen`), L.split("\n").filter((z) => z.includes("zellwarnung")).join(" | "));
if (h) {
  const t = J(h.translation_placeholders || {});
  check("Hinweis nennt alte Zell (Blueprint) und die handgeschriebene, nicht Früh/fremd/Steuerung", t.includes(A.zell) && t.includes(A.hand) && !t.includes(A.frueh) && !t.includes(A.fremd) && !t.includes(A.steuer), (h.translation_placeholders || {}).warn_links);
  const rel = await ha.callWS({ type: "search/related", item_type: "automation", item_id: A.steuer });
  check("…obwohl die Steuer-Automation laut HA dieselbe Kennzahl liest", (rel.entity || []).includes("sensor.akku_tiefste_zellspannung"), J(rel.entity || []));
}
// Diagnose: nur die Zahl, keine Namen
const diag = await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${eintrag.entry_id}`)).text();
check("Diagnose: warn_doppelt als Zahl 2, keine Namen der Test-Automationen", /"warn_doppelt": 2\b/.test(diag) && !/alte_zellwarnung|handgeschriebene|alte_fruehwarnung/.test(diag),
  (diag.match(/"warn_doppelt": [^,}]*/) || [""])[0]);
// eine aus → Hinweis bleibt (die andere läuft noch); beide aus → weg
await svc("automation", "turn_off", { entity_id: A.zell });
await sleep(20000);
h = await hinweis();
check("Eine alte aus: Hinweis bleibt mit der anderen", !!h && J(h.translation_placeholders).includes(A.hand) && !J(h.translation_placeholders).includes(A.zell), h ? h.translation_placeholders.warn_links : "weg");
await svc("automation", "turn_off", { entity_id: A.hand });
check("Beide aus: Hinweis weg (ohne 15-min-Takt)", !!(await bis(async () => !(await hinweis()), 40)));
// Frühwarnung aktiv → alte Früh an → Hinweis; aus → weg
await svc("select", "select_option", { entity_id: STUFE.frueh, option: "aktiv" });
h = await bis(hinweis, 150);
check("Früh aktiv + alte Früh an: Hinweis", !!h && J(h.translation_placeholders).includes(A.frueh), h ? h.translation_placeholders.warn_links : "kein Hinweis");
await svc("automation", "turn_off", { entity_id: A.frueh });
check("Alte Früh aus: Hinweis weg", !!(await bis(async () => !(await hinweis()), 40)));
check("Fremde und Steuer-Automation laufen unverändert", (await zustand(A.fremd)).state === "on" && (await zustand(A.steuer)).state === "on");

// 3) Regeln der Übernahme mit dem Python von HA im Container
const py = `
import json,sys
sys.path.insert(0,"/config")
from custom_components.fronius_battery_manager.altbestand import warn_optionen as w
H=[{"action":"notify.mobile_app_a","data":{}}]
f={}
o,n=w({"zellwarnung":[("automation.a",{"min_cell_v":2.7}),("automation.b",{"min_cell_v":2.6})],"fruehwarnung":[]}); f["zwei"]=[o,n]
o,n=w({"zellwarnung":[("automation.a",{"min_cell_v":3.5,"spread_mv":300})],"fruehwarnung":[]}); f["ausserhalb"]=[o,n]
o,n=w({"zellwarnung":[("automation.a",{"notify_actions":H+H})],"fruehwarnung":[]}); f["zwei_aktionen"]=[o,n]
o,n=w({"zellwarnung":[("automation.a",{})],"fruehwarnung":[("automation.b",{"notify_actions":[{"action":"persistent_notification.create","data":{}}]})]}); f["seitenleiste"]=[o,n]
o,n=w({"zellwarnung":[("automation.a",{"notify_actions":H})],"fruehwarnung":[("automation.b",{})]}); f["ziel_uneins"]=[o,n]
o,n=w({"zellwarnung":[("automation.a",{"dashboard_url":"/x"})],"fruehwarnung":[("automation.b",{"dashboard_url":"/y"})]}); f["link_uneins"]=[o,n]
o,n=w({"zellwarnung":[],"fruehwarnung":[("automation.b",{"notify_actions":[{"action":"persistent_notification.create","data":{}}]+H})]}); f["ha_und_handy"]=[o,n]
o,n=w({"zellwarnung":[],"fruehwarnung":[("automation.b",{"notify_actions":H+[{"action":"notify.mobile_app_b","data":{}}]})]}); f["zwei_handys"]=[o,n]
print(json.dumps(f))`;
const R = JSON.parse(execFileSync("docker", ["exec", "-i", CONTAINER, "python3", "-c", py]).toString());
check("Zwei Zellwarnungen: nichts übernommen, Notiz", J(R.zwei[0]) === "{}" && R.zwei[1].some((x) => x.includes("2 Automationen")), J(R.zwei));
check("Wert außerhalb der Grenzen bleibt weg, der Rest kommt", R.ausserhalb[0].zell_min_v === undefined && R.ausserhalb[0].zell_spreizung_mv === 300 && R.ausserhalb[1].length === 1, J(R.ausserhalb));
check("Zwei Aktionen: Ziel unklar → nicht übernommen", R.zwei_aktionen[0].warn_ziel === undefined, J(R.zwei_aktionen));
check("Ohne Aktionen und mit Meldung in HA: „seitenleiste“", R.seitenleiste[0].warn_ziel === "seitenleiste", J(R.seitenleiste));
check("Ziel uneins (Handy / Vorgabe): nicht übernommen", R.ziel_uneins[0].warn_ziel === undefined, J(R.ziel_uneins));
check("Link uneins: nicht übernommen", R.link_uneins[0].warn_link === undefined, J(R.link_uneins));
check("Meldung in HA und ein Handy: das Handy", R.ha_und_handy[0].warn_ziel === "mobile_app_a", J(R.ha_und_handy));
check("Zwei Handys: unklar → nicht übernommen", R.zwei_handys[0].warn_ziel === undefined, J(R.zwei_handys));

ha.close();
console.log(`${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
