// Stand der Funktionen für die Akku-Steuerungs-Karte (Z-008 Punkt 2, 1.x B-101 Teil 2) im Wegwerf-HA.
//   sh dev/wegwerf_ha.sh <Ordner> start mit-alt ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_funktionen_ha.mjs <Ordner>
// Prüft das Abo byd_hvs_manager/funktionen: Nicht-Admin abgelehnt; erster Stand sofort (Format 1, alle Schlüssel,
// alles „aus“); Vollladen im Menü „Aktiv“ → Ereignis mit Stufe, wirksam, Helfer; alte Vollladen-Automation an →
// „beobachten“ mit Grund alte_automation und ihrer ID, wieder aus → „aktiv“; Akku-Steuerung „Nur beobachten“ → Feld
// „handbetrieb“ mit dem Helfer (Z-048), wieder „Aus“ → Feld weg; Feld „ids“ (Z-049): eigene Ladeleistung → Zuordnung,
// auch bei „Aus“, Rolle leer → weg; Vollladen mit eigener höchster Zelle → Konflikt; Eintrag deaktiviert → „geladen“: false,
// wieder aktiv → true; kein Ereignis ohne Änderung; nach dem Abmelden keins mehr; karten_1x (Z-007) nimmt eine Version an.
// Z-089 / 1.x B-159: Vollladen hat immer „neuer_versuch“ (ganze Tage aus dem Dialog, auch bei „Aus“), 5 im Dialog → 5.
// Z-115 / 1.x B-157: und immer „pruefzeit“ („HH:MM“ aus dem Dialog), 04:30 im Dialog → „04:30“.
// Z-150 / 1.x B-206: Laden & Halten immer mit „kann“ (halten_e), „reserve_max“, „sperre“, „ausfall“ aus dem Dialog.
// Zum Schluss Neustart mit deaktiviertem Eintrag: HA richtet die Integration nicht ein, die Befehle fehlen
// (unknown_command – die Karte nimmt dann Variante 1); Eintrag wieder aktiv → Abo geht, „geladen“: true. Etwa 4 Minuten.
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";

const BP_COMMIT = process.env.BP_COMMIT || "4ca6c53"; // 1.53.0 (Eingaben wie im Vollladen-Blueprint dort)
const bp1x = (n) => execFileSync("git", ["-C", path.join("..", "ha-byd-hvs-hvm-logger"), "show", `${BP_COMMIT}:blueprints/automation/${n}`]);
const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200";
const CONTAINER = process.env.HA_CONTAINER || "zwei-null-ha";
const NEU = "byd_hvs_manager";
const dir = process.argv[2];
if (!dir) { console.error("Ordner des Wegwerf-HA fehlt"); process.exit(2); }
let ok = 0, fail = 0;
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} ${name}${info !== "" ? `  (${info})` : ""}`); return cond; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const J = (x) => JSON.stringify(x);

for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 180) process.exit(2); await sleep(1000); }
let ha = await haTest(dir);
for (let i = 0; i < 120; i++) { if ((await ha.callWS({ type: "get_config" })).state === "RUNNING") break; await sleep(1000); }
console.log("HA", (await ha.callWS({ type: "get_config" })).version);
const svc = (domain, service, service_data = {}) => ha.callWS({ type: "call_service", domain, service, service_data });
const zustand = async (id) => (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id === id);
const bis = async (fn, ms = 15000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { const v = await fn(); if (v) return v; await sleep(300); } return null; };

for (const alt of await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_logger" }))
  if (!alt.disabled_by) await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
const eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);

// ---- eine eigene WebSocket-Verbindung für Abos (ha_test.mjs kennt nur Antworten) ----
const form = (o) => Object.entries(o).map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join("&");
const tokenAus = async (body) => (await (await fetch(URL0 + "/auth/token", { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" }, body: form(body) })).json()).access_token;
async function verbindung(token) {
  const ws = new WebSocket(URL0.replace("http", "ws") + "/api/websocket");
  const ereignisse = new Map(), antworten = new Map();
  let id = 0;
  await new Promise((ok_, no) => {
    ws.onmessage = (e) => {
      const m = JSON.parse(e.data);
      if (m.type === "auth_required") ws.send(J({ type: "auth", access_token: token }));
      else if (m.type === "auth_ok") ok_(); else if (m.type === "auth_invalid") no(new Error("auth"));
      else if (m.type === "result" && antworten.has(m.id)) { antworten.get(m.id)(m); antworten.delete(m.id); }
      else if (m.type === "event" && ereignisse.has(m.id)) ereignisse.get(m.id).push({ t: Date.now(), e: m.event });
    };
    ws.onerror = no;
  });
  const senden = (c) => new Promise((r) => { const i = ++id; antworten.set(i, r); ws.send(J({ id: i, ...c })); });
  return {
    abo: async (type) => { const i = id + 1; ereignisse.set(i, []); const r = await senden({ type }); return { id: i, r, liste: ereignisse.get(i) }; },
    senden, close: () => ws.close(),
  };
}
const rtAdmin = JSON.parse(fs.readFileSync(path.join(dir, "testzugang.json"))).refresh_token;
const admin = await verbindung(await tokenAus({ grant_type: "refresh_token", refresh_token: rtAdmin, client_id: URL0 + "/" }));

// ---- Nicht-Admin wird abgelehnt (Fehler, keine leere Liste) ----
let nicht = null;
try {
  const pw = "pw-" + Math.random().toString(36).slice(2);
  let u = (await ha.callWS({ type: "config/auth/list" })).find((x) => x.name === "Test Gast");
  if (!u) {
    u = (await ha.callWS({ type: "config/auth/create", name: "Test Gast", group_ids: ["system-users"], local_only: false })).user;
    await ha.callWS({ type: "config/auth_provider/homeassistant/create", user_id: u.id, username: "gast", password: pw });
  } else await ha.callWS({ type: "config/auth_provider/homeassistant/admin_change_password", user_id: u.id, password: pw });
  const post = (p, b) => fetch(URL0 + p, { method: "POST", headers: { "Content-Type": "application/json" }, body: J(b) }).then((r) => r.json());
  const f = await post("/auth/login_flow", { client_id: URL0 + "/", handler: ["homeassistant", null], redirect_uri: URL0 + "/" });
  const f2 = await post(`/auth/login_flow/${f.flow_id}`, { client_id: URL0 + "/", username: "gast", password: pw });
  const gast = await verbindung(await tokenAus({ grant_type: "authorization_code", code: f2.result, client_id: URL0 + "/" }));
  const a = await gast.abo(`${NEU}/funktionen`);
  await sleep(1500);
  nicht = { success: a.r.success, code: a.r.error && a.r.error.code, ereignisse: a.liste.length };
  gast.close();
} catch (e) { nicht = { fehler: String(e) }; }
check("Nicht-Admin: abgelehnt mit Fehler, kein Stand", nicht && nicht.success === false && nicht.code === "unauthorized" && nicht.ereignisse === 0, J(nicht));

// ---- Helfer wie in 1.x (Vollladen) ----
const MODUS = "input_select.akku_modus", STUFE = "input_select.akku_vollladen", ZMAX = "sensor.test_zelle_max";
const HELFER = [
  ["input_select", { name: "akku_modus", options: ["Automatik", "Laden aus Netz", "Entladen"] }],
  ["input_select", { name: "akku_vollladen", options: ["Aus", "Nur erinnern", "Aktiv"] }],
  ["input_select", { name: "akku_netzladen_sanft", options: ["Aus", "Nur beobachten", "Aktiv"] }],
  ["input_number", { name: "akku_vollladen_tage", min: 7, max: 60, step: 1, initial: 14 }],
  ["input_number", { name: "akku_ladeleistung", min: 500, max: 12800, step: 100 }],
  ["input_number", { name: "charging_power", min: 500, max: 12800, step: 100 }],  // Z-049: eigener Name wie beim Nutzer
  ["input_number", { name: "akku_ziel_ladestand", min: 10, max: 100, step: 5 }],
  ["input_number", { name: "akku_hochstdauer", min: 0.5, max: 12, step: 0.5 }],
  ["input_datetime", { name: "akku_zuletzt_voll", has_date: true, has_time: true }],
  ["input_datetime", { name: "akku_vollladen_aussetzen", has_date: true, has_time: true }],
  ["input_boolean", { name: "akku_vollladen_eingriff" }],
  ["input_boolean", { name: "akku_laden_halten" }],
  ["input_text", { name: "akku_vollladen_merker", max: 100 }],
  ["input_text", { name: "akku_vollladen_werte", max: 120 }],
];
for (const [dom, cfg] of HELFER) if (!(await zustand(`${dom}.${cfg.name}`))) await ha.callWS({ type: `${dom}/create`, ...cfg });
await bis(async () => !!(await zustand(STUFE)), 10000);
await ha.fetchWithAuth(`/api/states/${ZMAX}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ state: "3.35", attributes: { unit_of_measurement: "V" } }) });
async function optionen(schritt, eingabe) {
  let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: schritt });
  if (f.type !== "form") return f;
  return ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, eingabe);
}
const EINST = { vl_pruefzeit: "03:00:00", vl_ladeleistung: 1500, vl_hoechstdauer: 10, vl_end_spannung: 3.45, vl_endleistung: 500, vl_abbruch: 3.7,
  vl_neuer_versuch: 3, vl_ankuendigen: 0, vl_voll_soc: 99.5, vl_kapazitaet: 12.8 };
const vollladen = (stufe) => optionen("vollladen", { vollladen_stufe: stufe, einstellungen: EINST, entitaeten: { vl_zelle_max: ZMAX } });
await vollladen("aus");
await sleep(2000);

// ---- Abo als Admin ----
const KARTE = ["fronius_akku_zeitplan", "fronius_akku_vollladen", "akku_reserve_nachfuehren", "fronius_akku_lade_bremse",
  "fronius_akku_netzladen_sanft", "fronius_akku_entlade_bremse", "fronius_akku_kalibrierhilfe", "fronius_akku_lastspitzen",
  "fronius_akku_netzziel", "fronius_akku_winter_schonung", "fronius_akku_ausgleich", "fronius_akku_lade_grenze"];
const abo = await admin.abo(`${NEU}/funktionen`);
check("Admin: Abo angenommen", abo.r.success === true, J(abo.r));
const letztes = () => (abo.liste.length ? abo.liste[abo.liste.length - 1].e : null);
const warte = async (fn, ms = 10000) => bis(async () => { const e = letztes(); return e && fn(e) ? e : null; }, ms);
const e0 = await warte(() => true, 5000);
check("erster Stand sofort: Format 1, geladen, alle 12 Schlüssel der Karte + Laden & Halten + Steuerung",
  e0 && e0.v === 1 && e0.geladen === true && KARTE.every((k) => k in e0.funktionen) && "fronius_akku_laden_halten" in e0.funktionen && "fronius_akku_steuerung" in e0.funktionen,
  e0 ? Object.keys(e0.funktionen).length + " Schlüssel" : "kein Ereignis");
check("ab Werk alles aus (an false, wirksam aus, kein Grund)",
  e0 && Object.values(e0.funktionen).every((f) => f.an === false && f.stufe === "aus" && f.wirksam === "aus" && f.grund === null), e0 ? J(e0.funktionen.fronius_akku_vollladen) : "");
check("Vollladen „Aus“: trotzdem neuer_versuch 3 (Einstellung); die anderen ohne das Feld (Z-089)",
  e0 && e0.funktionen.fronius_akku_vollladen.neuer_versuch === 3
  && Object.entries(e0.funktionen).every(([k, f]) => k === "fronius_akku_vollladen" || !("neuer_versuch" in f)), e0 ? J(e0.funktionen.fronius_akku_vollladen) : "");
check("Vollladen „Aus“: trotzdem pruefzeit „03:00“ aus dem Dialog; die anderen ohne das Feld (Z-115)",
  e0 && e0.funktionen.fronius_akku_vollladen.pruefzeit === "03:00"
  && Object.entries(e0.funktionen).every(([k, f]) => k === "fronius_akku_vollladen" || !("pruefzeit" in f)), e0 ? J(e0.funktionen.fronius_akku_vollladen) : "");
check("Vollladen: nur_erinnern false (Fronius lädt); die anderen ohne das Feld (Z-235)", e0 && e0.funktionen.fronius_akku_vollladen.nur_erinnern === false
  && Object.entries(e0.funktionen).every(([k, f]) => k === "fronius_akku_vollladen" || !("nur_erinnern" in f)), e0 ? J(e0.funktionen.fronius_akku_vollladen) : "");
check("Steuerung aus: kein Feld „handbetrieb“", e0 && !("handbetrieb" in e0.funktionen.fronius_akku_steuerung), e0 ? J(e0.funktionen.fronius_akku_steuerung) : "");
check("ids leer; Konflikt höchste Zelle (Vollladen eigene, Lade-Bremse/sanft Vorgabe)",
  e0 && J(e0.ids) === "{}" && J(e0.ids_konflikt) === J(["sensor.akku_hochste_zellspannung"]), e0 ? J({ ids: e0.ids, k: e0.ids_konflikt }) : "");
check("oben „wr“ = fronius, kein grund „wechselrichter“ (1.x B-153)", e0 && e0.wr === "fronius" &&
  Object.values(e0.funktionen).every((f) => f.grund !== "wechselrichter"), e0 ? J(e0.wr) : "");
const n0 = abo.liste.length;
await sleep(3000);
check("ohne Änderung kein weiteres Ereignis", abo.liste.length === n0, `${abo.liste.length - n0} mehr`);

// Vollladen im Menü „Aktiv“
const t1 = Date.now();
await vollladen("aktiv");
const e1 = await warte((e) => e.funktionen.fronius_akku_vollladen.stufe === "aktiv");
check("Vollladen „Aktiv“ im Menü → Ereignis: an, aktiv, wirksam aktiv, Helfer der Stufe",
  e1 && J(e1.funktionen.fronius_akku_vollladen) === J({ an: true, stufe: "aktiv", wirksam: "aktiv", grund: null, alte: [], helfer: [STUFE], neuer_versuch: 3, pruefzeit: "03:00", nur_erinnern: false }),
  e1 ? `${J(e1.funktionen.fronius_akku_vollladen)} nach ${abo.liste[abo.liste.length - 1].t - t1} ms` : "kein Ereignis");
check("die anderen bleiben aus", e1 && Object.entries(e1.funktionen).every(([k, f]) => k === "fronius_akku_vollladen" || f.an === false));

// alte Automation aus dem Blueprint von 1.x, an
const BP = path.join(dir, "blueprints", "automation", "test");
fs.mkdirSync(BP, { recursive: true });
fs.writeFileSync(path.join(BP, "fronius_akku_vollladen.yaml"), bp1x("fronius_akku_vollladen.yaml"));
await svc("automation", "reload");
const EIN = { stage_entity: STUFE, days_entity: "input_number.akku_vollladen_tage", last_entity: "input_datetime.akku_zuletzt_voll", marker_entity: "input_boolean.akku_vollladen_eingriff",
  memo_entity: "input_text.akku_vollladen_merker", mode_entity: MODUS, target_entity: "input_number.akku_ziel_ladestand", power_entity: "input_number.akku_ladeleistung",
  duration_entity: "input_number.akku_hochstdauer", gentle_entity: "input_select.akku_netzladen_sanft", hold_entity: "input_boolean.akku_laden_halten",
  values_entity: "input_text.akku_vollladen_werte", skip_entity: "input_datetime.akku_vollladen_aussetzen", soc_entity: "sensor.nachbau_wr_ladestand",
  cell_max_entity: ZMAX, full_soc: 99.5, capacity_kwh: 12.8, check_time: "03:00:00", charge_power: 1500, taper_voltage: 3.45, taper_power: 500,
  cutoff_voltage: 3.7, max_hours: 10, retry_days: 3, announce_hours: 0, dashboard_url: "", notify_actions: [] };
const st = (await ha.fetchWithAuth("/api/config/automation/config/test_fn_vollladen", { method: "POST", headers: { "Content-Type": "application/json" },
  body: J({ alias: "Vollladen alt", use_blueprint: { path: "test/fronius_akku_vollladen.yaml", input: EIN } }) })).status;
const ALT = "automation.vollladen_alt";
await bis(async () => { const x = await zustand(ALT); return x && x.state !== "unavailable"; }, 30000);
if ((await zustand(ALT))?.state !== "on") await svc("automation", "turn_on", { entity_id: ALT });
const e2 = await warte((e) => e.funktionen.fronius_akku_vollladen.wirksam === "beobachten", 15000);
check("alte Automation an → wirksam beobachten, Grund alte_automation, ihre ID", st === 200 && e2
  && J(e2.funktionen.fronius_akku_vollladen) === J({ an: true, stufe: "aktiv", wirksam: "beobachten", grund: "alte_automation", alte: [ALT], helfer: [STUFE], neuer_versuch: 3, pruefzeit: "03:00", nur_erinnern: false }),
  e2 ? J(e2.funktionen.fronius_akku_vollladen) : `kein Ereignis (Anlegen ${st}, ${J(letztes() && letztes().funktionen.fronius_akku_vollladen)})`);
const beispielAlt = e2;
await svc("automation", "turn_off", { entity_id: ALT });
const e3 = await warte((e) => e.funktionen.fronius_akku_vollladen.wirksam === "aktiv", 15000);
check("alte Automation aus → wieder wirksam aktiv, alte leer", e3 && e3.funktionen.fronius_akku_vollladen.grund === null && J(e3.funktionen.fronius_akku_vollladen.alte) === "[]",
  e3 ? J(e3.funktionen.fronius_akku_vollladen) : "kein Ereignis");
// Z-089: „Neuer Versuch“ im Dialog 5 → Feld 5 (ganze Zahl), zurück auf 3 → 3
await optionen("vollladen", { vollladen_stufe: "aktiv", einstellungen: { ...EINST, vl_neuer_versuch: 5 }, entitaeten: { vl_zelle_max: ZMAX } });
const en5 = await warte((e) => e.funktionen.fronius_akku_vollladen.neuer_versuch === 5, 20000);
check("Dialog „Neuer Versuch“ 5 → neuer_versuch 5, sonst gleich", en5 && en5.funktionen.fronius_akku_vollladen.wirksam === "aktiv"
  && Number.isInteger(en5.funktionen.fronius_akku_vollladen.neuer_versuch), en5 ? J(en5.funktionen.fronius_akku_vollladen) : J(letztes() && letztes().funktionen.fronius_akku_vollladen));
await vollladen("aktiv");
const en3 = await warte((e) => e.funktionen.fronius_akku_vollladen.neuer_versuch === 3, 20000);
check("zurück auf 3 → neuer_versuch 3", !!en3, J(letztes() && letztes().funktionen.fronius_akku_vollladen));
// Z-115: „Prüfzeit“ im Dialog 04:30 → Feld „04:30“, zurück → „03:00“
await optionen("vollladen", { vollladen_stufe: "aktiv", einstellungen: { ...EINST, vl_pruefzeit: "04:30:00" }, entitaeten: { vl_zelle_max: ZMAX } });
const ep4 = await warte((e) => e.funktionen.fronius_akku_vollladen.pruefzeit === "04:30", 20000);
check("Dialog „Prüfzeit“ 04:30 → pruefzeit „04:30“, sonst gleich", ep4 && ep4.funktionen.fronius_akku_vollladen.wirksam === "aktiv"
  && ep4.funktionen.fronius_akku_vollladen.neuer_versuch === 3, ep4 ? J(ep4.funktionen.fronius_akku_vollladen) : J(letztes() && letztes().funktionen.fronius_akku_vollladen));
await vollladen("aktiv");
const ep3 = await warte((e) => e.funktionen.fronius_akku_vollladen.pruefzeit === "03:00", 20000);
check("zurück auf 03:00 → pruefzeit „03:00“", !!ep3, J(letztes() && letztes().funktionen.fronius_akku_vollladen));

// Z-158 / 1.x B-213: das Ausgleichs-Halten sagt der Karte immer, was 2.0 kann, und ob „Ziel selbst suchen“ im Dialog an ist
const ag = (e) => e.funktionen.fronius_akku_ausgleich;
check("Ausgleichs-Halten „Aus“: kann werte und suche, suche aus; die anderen ohne die Felder", e0 && J(ag(e0).kann) === J(["werte", "suche"]) && ag(e0).suche === false
  && Object.entries(e0.funktionen).every(([k, f]) => ["fronius_akku_ausgleich", "fronius_akku_laden_halten"].includes(k) || !("kann" in f || "suche" in f)), e0 ? J(ag(e0)) : "");
const suche = (an) => optionen("ausgleich", { ausgleich_stufe: "aus", entitaeten: {}, notstrom: {}, einstellungen: {}, suche: { ag_suche: an } });
await suche(true);
const eg1 = await warte((e) => ag(e).suche === true, 20000);
check("Dialog „Ziel selbst suchen“ an → suche true, Stufe weiter aus", eg1 && ag(eg1).stufe === "aus" && J(ag(eg1).kann) === J(["werte", "suche"]), J(letztes() && ag(letztes())));
await suche(false);
check("zurück auf aus → suche false", !!(await warte((e) => ag(e).suche === false, 20000)), J(letztes() && ag(letztes())));

// Z-150 / 1.x B-206: Laden & Halten sagt der Karte, ob sie beim Start nach „einmal bei 100 % halten“ fragen darf
const lh = (e) => e.funktionen.fronius_akku_laden_halten;
const lhFelder = (f, max, sperre, ausfall) => f && J(f.kann) === J(["halten_e"]) && f.reserve_max === max && f.sperre === sperre && f.ausfall === ausfall;
check("Laden & Halten „Aus“: kann halten_e, reserve_max 95, sperre und ausfall aus; die anderen ohne die Felder", e0 && lhFelder(lh(e0), 95, false, false)
  && Object.entries(e0.funktionen).every(([k, f]) => k === "fronius_akku_laden_halten" || !("reserve_max" in f || "sperre" in f || "ausfall" in f)), e0 ? J(lh(e0)) : "");
const halten = (erweitert, notstrom) => optionen("laden_halten", { halten_stufe: "aus", entitaeten: {}, notstrom, ladesperre: { ladesperre_stufe: "aus" },
  erweitert: { lh_netzladen: true, lh_max_tage: 3, lh_vorzeichen: "discharge", ...erweitert } });
await halten({ lh_reserve_max: 90, lh_sperre: true }, { lh_backup: ["binary_sensor.test_notstrom"] });
check("Dialog 90 %, Entladesperre, Sensor für den Stromausfall → Felder folgen, Stufe weiter aus",
  !!(await warte((e) => lhFelder(lh(e), 90, true, true) && lh(e).stufe === "aus", 20000)), J(letztes() && lh(letztes())));
await halten({ lh_reserve_max: 95, lh_sperre: false }, { lh_backup: [] }); // leere Liste wie aus dem Dialog; ohne sie bliebe der Sensor stehen
check("zurück auf die Vorgaben → 95, aus, aus", !!(await warte((e) => lhFelder(lh(e), 95, false, false), 20000)), J(letztes() && lh(letztes())));

// Z-048: Akku-Steuerung „Nur beobachten“ → Feld „handbetrieb“ (der Helfer, den 2.0 liest); „Aus“ → Feld weg
const LEISTUNG = "input_number.charging_power";
const steuerung = (stufe, helfer = {}, mehr = {}) => optionen("steuerung", { steuerung_stufe: stufe, steuerung_ziel: "mobile_app_testhandy",
  wechselrichter: { st_steuermodus: "select.nachbau_wr_speicher_steuermodus", st_netz_laden: "number.nachbau_wr_netz_ladeleistung",
                    st_netz_entladen: "number.nachbau_wr_netz_entladeleistung", st_soc: "sensor.nachbau_wr_ladestand" },
  helfer, erweitert: { st_opt_auto: "auto", st_opt_laden: "charge_from_grid", st_opt_entladen: "discharge_to_grid",
                           st_opt_sperren: "block_discharging", ...mehr } });
const rs = await steuerung("beobachten", { st_leistung: LEISTUNG }, { steuerung_skript: "script.reset_charging" });
check("Dialog Akku-Steuerung „Nur beobachten“ gespeichert", rs && rs.type === "create_entry", J(rs && (rs.errors || rs.type)));
const eh = await warte((e) => e.funktionen.fronius_akku_steuerung && e.funktionen.fronius_akku_steuerung.stufe === "beobachten"
  && "handbetrieb" in e.funktionen.fronius_akku_steuerung, 20000);
check("Steuerung beobachtet → Feld „handbetrieb“ = input_datetime.akku_handbetrieb_bis (Vorgabe)",
  eh && eh.funktionen.fronius_akku_steuerung.handbetrieb === "input_datetime.akku_handbetrieb_bis", J(letztes() && letztes().funktionen.fronius_akku_steuerung));
check("Z-049: eigene Ladeleistung → ids { akku_ladeleistung: charging_power }, Ladestand vom Wechselrichter mit",
  eh && J(eh.ids) === J({ "input_number.akku_ladeleistung": LEISTUNG, "sensor.byd_state_of_charge": "sensor.nachbau_wr_ladestand" }),
  J(letztes() && letztes().ids));
const zf = (e) => J([e.funktionen.fronius_akku_steuerung.steuermodus, e.funktionen.fronius_akku_steuerung.skript]);
check("Z-118: Steuermodus und Skript aus dem Dialog", eh && zf(eh) === J(["select.nachbau_wr_speicher_steuermodus", "script.reset_charging"]), eh ? zf(eh) : "");
await steuerung("aus", { st_leistung: LEISTUNG });
const ea = await warte((e) => e.funktionen.fronius_akku_steuerung && e.funktionen.fronius_akku_steuerung.stufe === "aus", 20000);
check("Steuerung wieder aus → Feld „handbetrieb“ weg", ea && !("handbetrieb" in ea.funktionen.fronius_akku_steuerung), J(ea && ea.funktionen.fronius_akku_steuerung));
check("Z-118: bei „Aus“ bleibt der Steuermodus, ohne Skript null", ea && zf(ea) === J(["select.nachbau_wr_speicher_steuermodus", null]), ea ? zf(ea) : "");
check("Z-049: ids bleibt bei „Aus“ (Einstellung, kein Zustand)", ea && ea.ids["input_number.akku_ladeleistung"] === LEISTUNG, J(ea && ea.ids));
await steuerung("aus");
const ei = await warte((e) => !("input_number.akku_ladeleistung" in e.ids) && "sensor.byd_state_of_charge" in e.ids, 20000);
check("Z-049: Rolle leer (= Vorgabe) → Schlüssel weg", !!ei, J(letztes() && letztes().ids));

// Eintrag deaktivieren → geladen false; wieder aktiv → true
await ha.callWS({ type: "config_entries/disable", entry_id: eintrag.entry_id, disabled_by: "user" });
const e4 = await warte((e) => e.geladen === false, 15000);
check("Eintrag deaktiviert → geladen false, Liste leer, Abo bleibt", e4 && J(e4) === J({ v: 1, geladen: false, funktionen: {}, ids: {}, ids_konflikt: [] }), J(e4));
const beispielNicht = e4;
await ha.callWS({ type: "config_entries/disable", entry_id: eintrag.entry_id, disabled_by: null });
const e5 = await warte((e) => e.geladen === true && e.funktionen.fronius_akku_vollladen && e.funktionen.fronius_akku_vollladen.wirksam === "aktiv", 30000);
check("wieder aktiv → geladen true, Vollladen wieder aktiv", !!e5, J(letztes() && { geladen: letztes().geladen, vl: letztes().funktionen.fronius_akku_vollladen }));

// Abmelden: danach kein Ereignis mehr
const ab = await admin.senden({ type: "unsubscribe_events", subscription: abo.id });
const n1 = abo.liste.length;
await vollladen("beobachten");
await sleep(3000);
check("nach dem Abmelden kein Ereignis mehr", ab.success === true && abo.liste.length === n1, `${J(ab.success)} ${abo.liste.length - n1} mehr`);

// karten_1x (Z-007) ist mit nach async_setup gezogen: nimmt eine Version an
let k1 = null;
try { await ha.callWS({ type: `${NEU}/karten_1x`, paket: "1.50.0" }); k1 = true; } catch (e) { k1 = e.code || String(e); }
check("karten_1x nimmt eine Version an", k1 === true, J(k1));

// aufräumen
await vollladen("aus");
await ha.fetchWithAuth("/api/config/automation/config/test_fn_vollladen", { method: "DELETE" });
fs.writeFileSync(path.join(dir, "funktionen_beispiele.json"), J({ alte_automation: beispielAlt, nicht_geladen: beispielNicht }, null, 1));
console.log(`   Beispiele: ${path.join(dir, "funktionen_beispiele.json")}`);
admin.close();

// Neustart mit deaktiviertem Eintrag: Befehle fehlen; wieder aktiv → da
await ha.callWS({ type: "config_entries/disable", entry_id: eintrag.entry_id, disabled_by: "user" });
await sleep(2000);
ha.close();
execFileSync("docker", ["restart", "-t", "30", CONTAINER]);
for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 180) process.exit(2); await sleep(1000); }
ha = await haTest(dir);
for (let i = 0; i < 120; i++) { if ((await ha.callWS({ type: "get_config" })).state === "RUNNING") break; await sleep(1000); }
const tok = () => tokenAus({ grant_type: "refresh_token", refresh_token: rtAdmin, client_id: URL0 + "/" });
let admin2 = await verbindung(await tok());
const a6 = await admin2.abo(`${NEU}/funktionen`);
check("Neustart mit deaktiviertem Eintrag: Befehl fehlt (unknown_command)", a6.r.success === false && a6.r.error && a6.r.error.code === "unknown_command", J(a6.r));
admin2.close();
await ha.callWS({ type: "config_entries/disable", entry_id: eintrag.entry_id, disabled_by: null });
await bis(async () => (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0].state === "loaded", 60000);
admin2 = await verbindung(await tok());
const a7 = await admin2.abo(`${NEU}/funktionen`);
const e7 = await bis(async () => (a7.liste.length ? a7.liste[a7.liste.length - 1].e : null), 5000);
check("wieder aktiviert: Abo geht, geladen true", a7.r.success === true && e7 && e7.geladen === true && "fronius_akku_vollladen" in e7.funktionen,
  J({ r: a7.r.success, geladen: e7 && e7.geladen }));
admin2.close(); ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
