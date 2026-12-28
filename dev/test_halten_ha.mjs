// Baustein 1 im Wegwerf-HA (Z-032): Laden & Halten der Integration mit Nachbau fronius_modbus und den Helfern von 1.x.
//   sh dev/wegwerf_ha.sh <Ordner> start ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_halten_ha.mjs <Ordner>
// Prüft: Stufe aus tut nichts, Dialog (Pflichtfeld Notstromreserve), Probelauf mit beiden Teilen auf „Nur beobachten“
// (Laden & Halten → Steuerung → Laden & Halten nur im Schatten), Mischung „Laden & Halten beobachtet, Steuerung aktiv“
// schreibt nie, ganzer Ablauf aktiv (laden, halten, ausschalten), Ende über die Uhrzeit mit misslungenem Zurückschreiben
// gibt genau eine Fehlermeldung (das eigene Ausschalten zählt nicht), umgekehrte Mischung mit der alten Automation „Akku-Steuerung“, alte
// Automation „Laden & Halten“ an (nur beobachten, Hinweise unter „Reparaturen“), Halten über die Entladesperre mit beiden
// Teilen aktiv, Stromausfall als Vorlage mit 30 s (und: steht er beim Einhängen schon an, löst er nicht aus). Zum Schluss
// der Vergleich mit dem Blueprint von 1.x. Ab 1.44.6 (B-079): eine fremde Automation schaltet nach „Halten bis“ aus, während
// das Ende noch läuft – zählt nicht, genau eine Fehlermeldung. Ab 1.45.1 (B-085): aus und gleich wieder ein (vier Fälle, in
// 2.0 und mit dem Blueprint von 1.x gleich). Ab 1.47.1 (B-088): Lade-Bremse löst sich → Sperre nach 10 s, nur Logbuch. Ab
// 1.74.0 (B-187): der Knopf „Jetzt beenden“ und eine fremde Automation beenden auch das Halten über die Notstromreserve, beim
// Laden und beim Halten (die Automation in 2.0 und mit dem Blueprint von 1.x gleich). Räumt alte Automationen und Blueprints
// wieder weg. Dauert etwa 60 Minuten.
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";
// Blueprints von 1.x aus einem festen Commit, nie aus dem Arbeitsbaum (dort arbeitet der Tab „Entwicklung“)
const BP_COMMIT = process.env.BP_COMMIT || "a8a933c"; // Paket 1.79.1 (28.12., vor der Veröffentlichung)
const bp1x = (n) => execFileSync("git", ["-C", path.join("..", "ha-byd-hvs-hvm-logger"), "show", `${BP_COMMIT}:blueprints/automation/${n}`]);

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200";
const NEU = "byd_hvs_manager";
const dir = process.argv[2];
if (!dir) { console.error("Ordner fehlt"); process.exit(2); }
let ok = 0, fail = 0;
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} ${name}${info !== "" ? `  (${info})` : ""}`); return cond; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const J = (x) => JSON.stringify(x);
// Seit 1.73.2 (B-175) stellt die Akku-Steuerung am Ende gleich „auto“, der Abgleich danach schreibt es noch einmal
const ohneAbgleich = (l) => { const n = l.findIndex((x, i) => i && x[0] === "steuermodus" && x[1] === "auto" && J(x) === J(l[i - 1])); return l.filter((_, i) => i !== n); };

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
const logbuchRoh = async (seit) => ha.callWS({ type: "logbook/get_events", start_time: seit });
// Startzeit fürs Logbuch nach der Uhr von HA (HA filtert nach seiner Uhr; die Uhr des Rechners kann abweichen)
const haJetzt = async () => (await (await ha.fetchWithAuth("/api/template", { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ template: "{{ utcnow().isoformat() }}" }) })).text()).trim();

const SM = "select.nachbau_wr_speicher_steuermodus", NL = "number.nachbau_wr_netz_ladeleistung";
const NE = "number.nachbau_wr_netz_entladeleistung", SOC = "sensor.nachbau_wr_ladestand", RES = "number.nachbau_wr_notstromreserve";
const MODUS = "input_select.akku_modus", HALTEN = "input_boolean.akku_laden_halten", BIS = "input_datetime.akku_halten_bis";
const VORHER = "input_number.akku_halten_reserve_vorher", ZIEL = "input_number.akku_ziel_ladestand";
const MERKER = "input_boolean.akku_halten_sperre_eingriff", NOT = "binary_sensor.test_notstrom";

// ---- Vorbereitung: 1.x aus, Eintrag, Helfer wie in 1.x, Nachbau ----
for (const alt of await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_logger" })) {
  if (!alt.disabled_by) await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
}
let eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);
const diagAlle = async () => (await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${eintrag.entry_id}`)).json()).data;
const diag = async () => (await diagAlle()).halten;

const HELFER = [
  ["input_select", { name: "akku_modus", options: ["Automatik", "Laden aus Netz", "Entladen"] }],
  ["input_number", { name: "akku_ladeleistung", min: 500, max: 12800, step: 100, mode: "slider", unit_of_measurement: "W" }],
  ["input_number", { name: "akku_ziel_ladestand", min: 10, max: 100, step: 5, mode: "slider", unit_of_measurement: "%" }],
  ["input_number", { name: "akku_hochstdauer", min: 0.5, max: 12, step: 0.5, mode: "slider", unit_of_measurement: "h" }],
  ["input_datetime", { name: "akku_steuerung_ende", has_date: true, has_time: true }],
  ["input_boolean", { name: "akku_laden_halten" }], ["input_boolean", { name: "akku_halten_sperre_eingriff" }],
  ["input_boolean", { name: "akku_bremse_eingriff" }], ["input_boolean", { name: "akku_halten_ladesperre" }],
  ["input_datetime", { name: "akku_halten_bis", has_date: true, has_time: true }],
  ["input_number", { name: "akku_halten_reserve_vorher", min: 0, max: 100, step: 1, mode: "box" }],
  ["input_text", { name: "akku_halten_werte", max: 255 }],
];
for (const [dom, cfg] of HELFER) {
  if (!(await zustand(`${dom}.${cfg.name}`))) await ha.callWS({ type: `${dom}/create`, ...cfg });
}
check("Helfer wie in 1.x da", (await bis(async () => (await zustand(MODUS)) && (await zustand(BIS)) && (await zustand(VORHER)), 10000)) !== null);
await svc("input_number", "set_value", { entity_id: "input_number.akku_ladeleistung", value: 2500 });
await svc("input_number", "set_value", { entity_id: ZIEL, value: 60 });
await svc("input_number", "set_value", { entity_id: "input_number.akku_hochstdauer", value: 1 });
await svc("input_number", "set_value", { entity_id: VORHER, value: 0 });
await svc("input_boolean", "turn_off", { entity_id: HALTEN });

async function optionen(schritt, eingabe) {
  let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: schritt });
  if (f.type !== "form") return f;
  return ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, eingabe);
}
const WR = { st_steuermodus: SM, st_netz_laden: NL, st_netz_entladen: NE, st_soc: SOC };
const steuerung = (stufe, wr = WR) => optionen("steuerung", { steuerung_stufe: stufe, steuerung_ziel: "mobile_app_testhandy", wechselrichter: wr, helfer: {},
  erweitert: { st_opt_auto: "auto", st_opt_laden: "charge_from_grid", st_opt_entladen: "discharge_to_grid", st_opt_sperren: "block_discharging" } });
const halten = (stufe, { entitaeten = { lh_reserve: RES }, notstrom = {}, erweitert = {} } = {}) => optionen("laden_halten", {
  halten_stufe: stufe, entitaeten, notstrom,
  erweitert: { lh_netzladen: true, lh_sperre: false, lh_max_tage: 3, lh_reserve_max: 95, lh_vorzeichen: "discharge", ...erweitert },
  ladesperre: { ladesperre_stufe: "aus" } });  // ab b3: Abschnitt „Ladesperre“ im selben Dialog (hier aus)
const notstrom = (s) => ha.fetchWithAuth(`/api/states/${NOT}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ state: s }) });
const bisIn = (s) => svc("input_datetime", "set_datetime", { entity_id: BIS, timestamp: Math.floor(Date.now() / 1000) + s });
// Das Nachholen von Laden & Halten läuft alle 15 min (:00, :15, :30, :45). Fälle, die Fehlermeldungen zählen, brauchen
// `sek` Sekunden ohne diesen Takt – sonst bis 15 s nach der nächsten Viertelstunde warten.
const ohneNachholen = async (sek) => { const v = 900e3, rest = Date.now() % v; if (v - rest < sek * 1000) await sleep(v - rest + 15e3); };
const BP = path.join(dir, "blueprints", "automation", "test");
const automation = async (id, cfg) => (await ha.fetchWithAuth(`/api/config/automation/config/${id}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: J(cfg) })).status;
const issue = async (id) => (await ha.callWS({ type: "repairs/list_issues" })).issues.find((i) => i.domain === NEU && i.issue_id === id);

async function ruhe() {  // alles zurück: Halten aus, Reserve 5, gemerkt 0, Modus Automatik, Listen leer
  await svc("input_boolean", "turn_off", { entity_id: HALTEN });
  await sleep(1500);
  await nachbau({ fehler: false, weg: false, modus: "auto", verzoegern: {} });
  await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
  await svc("number", "set_value", { entity_id: RES, value: 5 });
  await svc("input_number", "set_value", { entity_id: VORHER, value: 0 });
  await sleep(1500);
  await nachbau({ liste_leeren: true });
  await svc("nachbau_handy", "leeren");
}

// sauber anfangen
for (const id of ["test_alte_steuerung", "test_alte_halten", "test_fremd_aus"]) await ha.fetchWithAuth(`/api/config/automation/config/${id}`, { method: "DELETE" });
await halten("aus");
await steuerung("aus");
await nachbau({ soc: 40 });
await ruhe();

// ---- 1) Stufe „aus“: nichts läuft ----
let d = await diag();
check("Stufe aus: Laden & Halten läuft nicht", d && d.laeuft === false && d.stufe === "aus", J(d));
await bisIn(7200);
await svc("input_boolean", "turn_on", { entity_id: HALTEN });
await sleep(3000);
check("Stufe aus: kein Schreiben, Modus bleibt", (await geschrieben()).length === 0 && (await wert(MODUS)) === "Automatik", J(await geschrieben()));
await ruhe();

// ---- 2) Dialog: Notstromreserve ist Pflicht ----
let r = await halten("aktiv", { entitaeten: {} });
check("Dialog: ohne Notstromreserve Fehler", r.type === "form" && r.errors?.base === "halten_unvollstaendig", J(r.errors));
await steuerung("aus", {});  // Akku-Steuerung ohne Speicher-Steuermodus gespeichert
r = await halten("aktiv");
check("Dialog: ohne Speicher-Steuermodus (Akku-Steuerung) Fehler", r.type === "form" && r.errors?.base === "halten_unvollstaendig", J(r.errors));
await steuerung("aus");

// ---- 3) Probelauf: beide „Nur beobachten“ – Laden & Halten → Steuerung → Laden & Halten im Schatten ----
check("Dialog: Steuerung beobachten", (await steuerung("beobachten")).type === "create_entry");
check("Dialog: Laden & Halten beobachten", (await halten("beobachten")).type === "create_entry");
await sleep(1500);
d = await diag();
check("Beobachten: läuft, wirksam beobachten", d.laeuft && d.wirksam === "beobachten", J(d));
const t3 = await haJetzt();
await bisIn(7200);
await svc("input_boolean", "turn_on", { entity_id: HALTEN });
await sleep(4000);
await nachbau({ soc: 60.5 });
// Steuerung beendet im Schatten, Laden & Halten wartet 20 s und hält im Schatten
await bis(async () => (await logbuch(t3)).some((m) => m.includes("würde melden: Akku – Laden & Halten: Hält")), 60000);
let log = await logbuch(t3);
check("Probelauf: „würde Akku-Modus auf Laden aus Netz“", log.some((m) => m.startsWith("Nur beobachten – würde") && m.includes("„Laden aus Netz“")), J(log.slice(0, 12)));
check("Probelauf: Steuerung folgt im Schatten („charge_from_grid“)", log.some((m) => m.includes("„charge_from_grid“")));
check("Probelauf: Laden & Halten „würde melden … Laden & Halten“", log.some((m) => m.includes("würde melden: Akku – Laden & Halten:")));
check("Probelauf: am Ziel „würde Notstromreserve auf 60“", log.some((m) => m.includes("Notstromreserve") && m.includes("„60“")), J(log));
check("Probelauf: Wechselrichter und Helfer unberührt", (await geschrieben()).length === 0 && (await wert(MODUS)) === "Automatik"
      && Number(await wert(VORHER)) === 0 && Number(await wert(RES)) === 5, J(await geschrieben()));
check("Probelauf: kein Push", (await pushes()).length === 0, J(await pushes()));
const t3b = await haJetzt();
await svc("input_boolean", "turn_off", { entity_id: HALTEN });
// das Logbuch kommt aus der Datenbank (Recorder schreibt gesammelt) – warten statt fester Pause
const aus5 = (l) => l.some((m) => m.includes("Notstromreserve") && m.includes("„5“"));
const t3c = Date.now();
await bis(async () => aus5(await logbuch(t3b)), 30000);
log = await logbuch(t3b);
{ // wie spät hat Laden & Halten nach dem Ausschalten reagiert (Zeit nach HA)?
  const roh = await logbuchRoh(t3b), aus = (await zustand(HALTEN)).last_changed;
  const e = roh.find((x) => (x.message || "").includes("Notstromreserve") && (x.message || "").includes("„5“"));
  const ms = e ? Math.round((Number(e.when) * 1000) - Date.parse(aus)) : null;
  console.log(`  (ausschalten: Logbuch nach ${((Date.now() - t3c) / 1000).toFixed(1)} s, Laden & Halten ${ms} ms nach dem Schalter)`);
}
check("Probelauf: ausschalten „würde Notstromreserve auf 5“", aus5(log), J(log));
await nachbau({ soc: 40 });
await ruhe();

// ---- 4) Mischung: Laden & Halten beobachtet, Steuerung aktiv → nie ein echtes Schreiben ----
await steuerung("aktiv");
await sleep(1500);
const t4 = await haJetzt();
await bisIn(7200);
await svc("input_boolean", "turn_on", { entity_id: HALTEN });
await sleep(8000);
log = await logbuch(t4);
check("Mischung: Laden & Halten nur „würde …“", log.some((m) => m.startsWith("Nur beobachten – würde") && m.includes("„Laden aus Netz“")), J(log.slice(0, 6)));
check("Mischung: Steuerung (aktiv) schreibt nichts", (await geschrieben()).length === 0 && (await wert(MODUS)) === "Automatik", J(await geschrieben()));
await ruhe();

// ---- 5) Beide aktiv: laden, am Ziel halten, ausschalten ----
check("Dialog: Laden & Halten aktiv", (await halten("aktiv")).type === "create_entry");
await sleep(1500);
d = await diag();
check("Aktiv: wirksam aktiv", d.wirksam === "aktiv", J(d));
// Knöpfe in Meldungen (Baustein 5): aktiv für die eigene Person, mit Link → „Jetzt beenden“ und die Seite
const ichId = (await ha.callWS({ type: "auth/current_user" })).id;
const ICH = (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id.startsWith("person.") && s.attributes?.user_id === ichId)?.entity_id;
check("Knöpfe aktiv, Link /lovelace/akku", !!ICH && (await optionen("knoepfe", { knoepfe_stufe: "aktiv", kn_personen: [ICH],
  kn_link: "/lovelace/akku" })).type === "create_entry", String(ICH));
await sleep(1500);
await bisIn(7200);
await svc("input_boolean", "turn_on", { entity_id: HALTEN });
check("Aktiv: Modus „Laden aus Netz“", (await bis(async () => (await wert(MODUS)) === "Laden aus Netz", 10000)) !== null, await wert(MODUS));
check("Aktiv: Steuerung lädt", (await bis(async () => (await geschrieben()).length >= 2, 15000)) !== null, J(await geschrieben()));
check("Aktiv: Reserve vorher gemerkt (5)", Number(await wert(VORHER)) === 5, await wert(VORHER));
const p5 = await bis(async () => (await pushes()).find((m) => m.title === "Akku – Laden & Halten"), 10000);
check("Aktiv: Push „Lädt aus dem Netz bis 60 % …“", !!p5 && p5.message.startsWith("Lädt aus dem Netz bis 60 %"), p5?.message);
const k5 = p5?.data || {};
check("Aktiv: Knöpfe „Jetzt beenden“ (jetzt) und „In der Steuerung ansehen“, Link ?aks=hold", k5.actions?.length === 2
  && /^AKKU_HALTEN_BEENDEN_[0-9]+$/.test(k5.actions[0].action) && Math.abs(Number(k5.actions[0].action.slice(20)) - Date.now() / 1000) < 120
  && k5.actions[0].title === "Jetzt beenden" && J(k5.actions[1]) === J({ action: "URI", title: "In der Steuerung ansehen", uri: "/lovelace/akku?aks=hold" })
  && k5.url === "/lovelace/akku?aks=hold" && k5.clickAction === "/lovelace/akku?aks=hold", J(k5));
await nachbau({ soc: 60.5 });
check("Ziel: Reserve 60", (await bis(async () => Number(await wert(RES)) === 60, 45000)) !== null, await wert(RES));
let liste = await geschrieben();
check("Ziel: Reihenfolge laden → auto → Reserve", J(ohneAbgleich(liste)) === J([["steuermodus", "charge_from_grid"], ["netz_ladeleistung", 2500],
      ["steuermodus", "auto"], ["notstromreserve", 60]]), J(liste));
const p5b = await bis(async () => (await pushes()).find((m) => (m.message || "").startsWith("Hält 60 %")), 10000);
check("Ziel: Push „Hält 60 % bis …“", !!p5b, J((await pushes()).map((m) => m.message)));
await svc("nachbau_handy", "leeren");
await svc("input_boolean", "turn_off", { entity_id: HALTEN });
check("Aus: Reserve zurück auf 5", (await bis(async () => Number(await wert(RES)) === 5, 15000)) !== null, await wert(RES));
check("Aus: gemerkter Wert 0", (await bis(async () => Number(await wert(VORHER)) === 0, 10000)) !== null, await wert(VORHER));
const p5c = await bis(async () => (await pushes()).find((m) => m.title === "Akku – Laden & Halten beendet"), 10000);
check("Aus: Push „Beendet (ausgeschaltet). Notstromreserve wieder 5 % …“", !!p5c && p5c.message.startsWith("Beendet (ausgeschaltet). Notstromreserve wieder 5 %"), p5c?.message);
check("Aus: Push ohne Knöpfe, mit Link", J(p5c?.data) === J({ url: "/lovelace/akku?aks=hold", clickAction: "/lovelace/akku?aks=hold" }), J(p5c?.data));
// Knöpfe aus (Link bleibt): niemand nimmt „Jetzt beenden“ an → nur noch der Knopf zur Seite
check("Knöpfe aus, Link bleibt", (await optionen("knoepfe", { knoepfe_stufe: "aus", kn_personen: [ICH], kn_link: "/lovelace/akku" })).type === "create_entry");
await ruhe();

// ---- 6) Ende über die Uhrzeit, Zurückschreiben scheitert: genau eine Fehlermeldung (das eigene Ausschalten zählt nicht) ----
await nachbau({ soc: 70 });  // über dem Ziel: hält sofort
await bisIn(7200);
await svc("input_boolean", "turn_on", { entity_id: HALTEN });
check("sofort halten: Reserve 60", (await bis(async () => Number(await wert(RES)) === 60, 15000)) !== null, await wert(RES));
const ende6 = Date.now() + 75e3;
await svc("input_datetime", "set_datetime", { entity_id: BIS, timestamp: Math.floor(ende6 / 1000) });
await sleep(2000);
check("„Halten bis“ in 75 s: hält weiter", (await wert(HALTEN)) === "on" && Number(await wert(RES)) === 60);
await nachbau({ fehler: true, liste_leeren: true });
await svc("nachbau_handy", "leeren");
const fehlerMeldungen = async () => (await pushes()).filter((m) => (m.message || "").includes("aber die Notstromreserve steht noch auf"));
check("Ende: Fehlermeldung nach Ablauf und 2 min Warten", (await bis(async () => (await fehlerMeldungen()).length > 0, ende6 - Date.now() + 140e3)) !== null,
      J((await pushes()).map((m) => m.message)));
check("Ende: Schalter aus", (await bis(async () => (await wert(HALTEN)) === "off", 10000)) !== null);
await nachbau({ fehler: false });
await sleep(12000);
check("Ende: genau eine Fehlermeldung", (await fehlerMeldungen()).length === 1, J((await pushes()).map((m) => m.message)));
await nachbau({ soc: 40 });
await ruhe();

// ---- 6e) ab 1.44.6 (B-079): eine fremde Automation (Zeitmuster: ohne Person, ohne Auslöser) schaltet 30 s nach
//          „Halten bis“ aus, während das Ende noch aufs Zurückschreiben wartet → zählt nicht: genau eine Fehlermeldung.
//          Bis v1.44.5 startete das einen zweiten Ende-Lauf; das Schreiben scheitert weiter → zweite Meldung nach 2 min.
//          Das Nachholen alle 15 min (:00, :15, :30, :45) darf nicht dazwischen fallen – sonst vorher abwarten.
await ohneNachholen(450);
await nachbau({ soc: 70 });
await bisIn(7200);
await svc("input_boolean", "turn_on", { entity_id: HALTEN });
check("6e: sofort halten, Reserve 60", (await bis(async () => Number(await wert(RES)) === 60, 15000)) !== null, await wert(RES));
const ende6e = Date.now() + 75e3;
await svc("input_datetime", "set_datetime", { entity_id: BIS, timestamp: Math.floor(ende6e / 1000) });
await sleep(2000);
await nachbau({ fehler: true, liste_leeren: true });
await svc("nachbau_handy", "leeren");
check("6e: fremde Automation angelegt", (await automation("test_fremd_aus", { alias: "Test fremd aus", mode: "single",
  trigger: [{ platform: "time_pattern", seconds: "/5" }],
  condition: [{ condition: "template", value_template: `{{ now().timestamp() > ${Math.floor(ende6e / 1000) + 30} and is_state('${HALTEN}', 'on') }}` }],
  action: [{ service: "input_boolean.turn_off", target: { entity_id: HALTEN } }] })) === 200);
const aus6e = await bis(async () => { const x = await zustand(HALTEN); return x.state === "off" ? x : null; }, ende6e - Date.now() + 60e3);
check("6e: die fremde Automation schaltet aus, ohne Person und ohne Auslöser", !!aus6e && aus6e.context.user_id === null
      && aus6e.context.parent_id === null && Date.parse(aus6e.last_changed) > ende6e + 25e3, J(aus6e?.context) + " " + aus6e?.last_changed);
check("6e: Fehlermeldung nach Ablauf und 2 min Warten", (await bis(async () => (await fehlerMeldungen()).length > 0, ende6e - Date.now() + 140e3)) !== null,
      J((await pushes()).map((m) => m.message)));
await sleep(150e3);  // ein zweiter Ende-Lauf (bis v1.44.5) hätte jetzt seine Meldung geschickt
check("6e: genau eine Fehlermeldung (das Ausschalten nach „Halten bis“ startet kein zweites Ende)", (await fehlerMeldungen()).length === 1,
      J((await pushes()).map((m) => m.message)));
await nachbau({ fehler: false });
await ha.fetchWithAuth("/api/config/automation/config/test_fremd_aus", { method: "DELETE" });
await nachbau({ soc: 40 });
await ruhe();

// ---- 6f) ab 1.45.1 (B-085): aus und gleich wieder ein. Bis 1.45.0 schaltete der Ende-Lauf (Warteschlange) den neuen Start am
//          Schluss wieder aus, der Start lief mit dem alten „vorher“ weiter: Schalter aus, Reserve oben, „vorher“ 0.
//          b085() fährt vier Fälle und liefert, was zu sehen war – unten (9) dasselbe mit dem Blueprint von 1.x.
const lage = async () => ({ an: await wert(HALTEN), res: Number(await wert(RES)), vorher: Number(await wert(VORHER)) });
const reserveListe = async () => (await geschrieben()).filter(([w]) => w === "notstromreserve").map(([, v]) => v);
const texte = async () => (await pushes()).map((m) => (m.message || "").replace(/\d\d\.\d\d\. \d\d:\d\d/g, "T").replace(/\d\d:\d\d/g, "T"));
const halten_an = (an) => svc("input_boolean", an ? "turn_on" : "turn_off", { entity_id: HALTEN });
const zurueck = async () => { await halten_an(false); await bis(async () => Number(await wert(RES)) === 5 && Number(await wert(VORHER)) === 0, 90000); await sleep(3000); };
async function b085() {
  const o = {};
  // lw: aus beim Laden, 6 s später wieder ein über dem Ziel → der neue Start hält (1.x: Prüfstand B-084 Fall lw)
  await ohneNachholen(240);
  await nachbau({ soc: 40 }); await bisIn(7200); await halten_an(true);
  o.lw_laedt = !!(await bis(async () => (await wert(MODUS)) === "Laden aus Netz" && (await wert(SM)) === "charge_from_grid", 20000));
  await sleep(3000);
  await nachbau({ liste_leeren: true }); await svc("nachbau_handy", "leeren");
  await halten_an(false); await sleep(6000);
  await nachbau({ soc: 70 }); await bisIn(7200); await halten_an(true);
  await bis(async () => (await wert(HALTEN)) === "on" && Number(await wert(RES)) === 60, 120000);
  await sleep(30000);  // bis 1.45.0 war Laden & Halten jetzt aus
  o.lw_1 = await lage(); await zurueck();
  o.lw_2 = await lage(); o.lw_res = await reserveListe(); o.lw_m = await texte();
  await ruhe();
  // f9: aus, Zurückschreiben scheitert (das Ende wartet 2 min), 5 s später wieder ein → bleibt an und hält (1.x: B-079 Fall 9)
  await ohneNachholen(330);
  await nachbau({ soc: 70 }); await bisIn(7200); await halten_an(true);
  await bis(async () => Number(await wert(RES)) === 60, 30000);
  await sleep(2000);
  await nachbau({ fehler: true, liste_leeren: true }); await svc("nachbau_handy", "leeren");
  await halten_an(false); await sleep(5000); await halten_an(true); await sleep(5000);
  await nachbau({ fehler: false });
  await bis(async () => (await texte()).length >= 2, 200000);  // Fehlermeldung des Endes, dann „Hält …“ des neuen Starts
  await sleep(30000);
  o.f9_1 = await lage(); await zurueck();
  o.f9_2 = await lage(); o.f9_res = await reserveListe(); o.f9_m = await texte();
  await ruhe();
  // fv: das Zurückschreiben wirkt erst nach 20 s, nach 8 s wieder ein → der neue Start liest „vorher“ frisch (0) und merkt neu
  await ohneNachholen(240);
  await nachbau({ soc: 70, verzoegern: { notstromreserve: 20 } }); await bisIn(7200); await halten_an(true);
  await bis(async () => Number(await wert(RES)) === 60, 60000);
  await sleep(3000);
  await nachbau({ liste_leeren: true }); await svc("nachbau_handy", "leeren");
  await halten_an(false); await sleep(8000); await halten_an(true);
  // erst wirkt das Zurückschreiben (5 %), dann hält der neue Start wieder – vorher stünde noch alles wie vor dem Ausschalten
  o.fv_zurueck = !!(await bis(async () => Number(await wert(RES)) === 5, 60000));
  await bis(async () => (await wert(HALTEN)) === "on" && Number(await wert(RES)) === 60 && Number(await wert(VORHER)) === 5, 90000);
  await sleep(30000);
  o.fv_1 = await lage(); await zurueck();
  o.fv_2 = await lage(); o.fv_res = await reserveListe(); o.fv_m = await texte();
  await ruhe();
  // qa: ein, aus, ein, aus in 11 s, während der Start noch auf die Reserve wartet → der zweite Start beginnt nicht, und
  // ab 1.79.1 (B-271) hört das zweite Ende auf, wenn schon alles zurückgestellt ist
  await ohneNachholen(150);
  await nachbau({ soc: 70, verzoegern: { notstromreserve: 20 }, liste_leeren: true }); await svc("nachbau_handy", "leeren"); await bisIn(7200);
  await halten_an(true); await sleep(5000); await halten_an(false); await sleep(3000); await halten_an(true); await sleep(3000); await halten_an(false);
  await sleep(100000);  // Start, Ende, Ende je 20 s (bis 1.45.0 dazu noch ein Start)
  o.qa = await lage(); o.qa_res = await reserveListe(); o.qa_m = await texte();
  await ruhe();
  return o;
}
const b6f = await b085();
const L = (an, res, vorher) => J({ an, res, vorher });
check("6f lw: lädt aus dem Netz", b6f.lw_laedt);
check("6f lw: aus beim Laden, 6 s später wieder ein → hält 60 %, bleibt an, „vorher“ 5", J(b6f.lw_1) === L("on", 60, 5), J(b6f.lw_1));
check("6f lw: danach aus → Reserve 5, „vorher“ 0; Reserve geschrieben 60, 5", J(b6f.lw_2) === L("off", 5, 0) && J(b6f.lw_res) === J([60, 5]),
      `${J(b6f.lw_2)} ${J(b6f.lw_res)}`);
check("6f f9: Zurückschreiben scheitert, 5 s später wieder ein → hält 60 %, bleibt an, „vorher“ 5", J(b6f.f9_1) === L("on", 60, 5), J(b6f.f9_1));
check("6f f9: eine Fehlermeldung, dann „Hält 60 %“, danach aus → Reserve 5", J(b6f.f9_2) === L("off", 5, 0) && J(b6f.f9_res) === J([60, 5])
      && b6f.f9_m.length === 3 && b6f.f9_m[0].includes("aber die Notstromreserve steht noch auf") && b6f.f9_m[1].startsWith("Hält 60 %"),
      `${J(b6f.f9_2)} ${J(b6f.f9_res)} ${J(b6f.f9_m)}`);
check("6f fv: Zurückschreiben wirkt erst nach dem Wiedereinschalten → hält 60 %, „vorher“ neu 5", b6f.fv_zurueck && J(b6f.fv_1) === L("on", 60, 5),
      `zurückgeschrieben ${b6f.fv_zurueck} ${J(b6f.fv_1)}`);
check("6f fv: danach aus → Reserve 5, „vorher“ 0; Reserve geschrieben 5, 60, 5", J(b6f.fv_2) === L("off", 5, 0) && J(b6f.fv_res) === J([5, 60, 5]),
      `${J(b6f.fv_2)} ${J(b6f.fv_res)}`);
check("6f qa: ein, aus, ein, aus → der zweite Start beginnt nicht (Reserve geschrieben 60, 5), Ende 5 %", J(b6f.qa) === L("off", 5, 0)
      && J(b6f.qa_res) === J([60, 5]), `${J(b6f.qa)} ${J(b6f.qa_res)}`);

// ---- 6h) ab 1.74.0 (B-187): „aus“ durch andere – der Knopf „Jetzt beenden“ (in 2.0 dieselbe parent_id) oder eine Automation.
//          Bis 1.73.2 lief das Laden weiter, und die Reserve blieb bis zum Nachholen (bis zu 15 min) oben.
//          b187() schaltet einmal beim Laden und einmal beim Halten aus – unten (9) dasselbe mit dem Blueprint von 1.x.
const FREMD = { alias: "Test fremd aus", mode: "single", trigger: [{ platform: "event", event_type: "test_fremd_aus" }],
  action: [{ service: "input_boolean.turn_off", target: { entity_id: HALTEN } }] };
const fremdAus = () => ha.callWS({ type: "fire_event", event_type: "test_fremd_aus", event_data: {} });
const knopfAus = async () => ha.callWS({ type: "fire_event", event_type: "mobile_app_notification_action",
  event_data: { action: `AKKU_HALTEN_BEENDEN_${Math.floor(Date.parse(await haJetzt()) / 1000)}` } });
// nur die Meldungen zum Ende – aufs selbe Handy meldet auch die Akku-Steuerung
const endeTexte = async () => (await pushes()).filter((m) => m.title === "Akku – Laden & Halten beendet").map((m) => m.message || "");
async function b187(ausschalten) {
  const o = {};
  for (const [k, soc] of [["laden", 40], ["halten", 70]]) {
    await ohneNachholen(150);
    await nachbau({ soc }); await bisIn(7200); await halten_an(true);
    o[`${k}_an`] = !!(await bis(async () => (k === "laden" ? (await wert(SM)) === "charge_from_grid" : Number(await wert(RES)) === 60)
      && Number(await wert(VORHER)) === 5, 30000));
    await sleep(8000);  // der Start ist fertig, und „Laden aus Netz“ gilt länger als die 5 s Spielraum
    await nachbau({ liste_leeren: true }); await svc("nachbau_handy", "leeren");
    await ausschalten();
    o[`${k}_modus`] = !!(await bis(async () => (await wert(HALTEN)) === "off" && (await wert(MODUS)) === "Automatik", 10000));
    o[`${k}_reserve`] = !!(await bis(async () => Number(await wert(RES)) === 5 && Number(await wert(VORHER)) === 0, 45000));
    await sleep(5000);
    o[`${k}_lage`] = await lage(); o[`${k}_wr`] = await wert(SM); o[`${k}_m`] = await endeTexte();
    await ruhe();
  }
  return o;
}
const pruefe187 = (wer, o) => {
  for (const k of ["laden", "halten"]) {
    check(`6h ${wer} beim ${k === "laden" ? "Laden" : "Halten"}: endet gleich, Reserve 5, „vorher“ 0, Steuermodus auto`, o[`${k}_an`] && o[`${k}_modus`]
      && o[`${k}_reserve`] && J(o[`${k}_lage`]) === L("off", 5, 0) && o[`${k}_wr`] === "auto", J(o));
    check(`6h ${wer} beim ${k === "laden" ? "Laden" : "Halten"}: genau eine Meldung „Beendet (ausgeschaltet) …“`, o[`${k}_m`].length === 1
      && o[`${k}_m`][0].startsWith("Beendet (ausgeschaltet). Notstromreserve wieder 5 %"), J(o[`${k}_m`]));
  }
};
check("6h: Knöpfe aktiv", (await optionen("knoepfe", { knoepfe_stufe: "aktiv", kn_personen: [ICH], kn_link: "/lovelace/akku" })).type === "create_entry");
await sleep(1500);
pruefe187("Knopf „Jetzt beenden“", await b187(knopfAus));
check("6h: Knöpfe wieder aus", (await optionen("knoepfe", { knoepfe_stufe: "aus", kn_personen: [ICH], kn_link: "/lovelace/akku" })).type === "create_entry");
await sleep(1500);
check("6h: fremde Automation angelegt", (await automation("test_fremd_aus", FREMD)) === 200);
await sleep(1500);
const b6h = await b187(fremdAus);
pruefe187("fremde Automation", b6h);
await ha.fetchWithAuth("/api/config/automation/config/test_fremd_aus", { method: "DELETE" });

// ---- 6b) Stromausfall (Vorlage, 30 s): löst erst nach 30 s aus ----
await notstrom("off");
check("Dialog: Notstrom-Sensor", (await halten("aktiv", { notstrom: { lh_backup: [NOT] } })).type === "create_entry");
await sleep(1500);
await nachbau({ soc: 70 });
await bisIn(7200);
await svc("input_boolean", "turn_on", { entity_id: HALTEN });
check("Ausfall: hält 60", (await bis(async () => Number(await wert(RES)) === 60, 15000)) !== null, await wert(RES));
await svc("nachbau_handy", "leeren");
const t6b = Date.now();
await notstrom("on");
await sleep(20000);
check("Ausfall: nach 20 s hält es noch", (await wert(HALTEN)) === "on" && Number(await wert(RES)) === 60);
check("Ausfall: nach 30 s beendet, Reserve 5", (await bis(async () => Number(await wert(RES)) === 5 && (await wert(HALTEN)) === "off", 25000)) !== null,
      `${Math.round((Date.now() - t6b) / 1000)} s`);
const p6b = (await pushes()).find((m) => (m.message || "").startsWith("Beendet (Stromausfall erkannt"));
check("Ausfall: Push „Beendet (Stromausfall erkannt …)“", !!p6b, J((await pushes()).map((m) => m.message)));
await notstrom("off");
await ruhe();

// ---- 6c) Ausfall steht beim Einhängen schon an: löst nicht aus; erst nach aus → an ----
await nachbau({ soc: 70 });
await bisIn(7200);
await svc("input_boolean", "turn_on", { entity_id: HALTEN });
await bis(async () => Number(await wert(RES)) === 60, 15000);
await notstrom("on");
await halten("aktiv", { notstrom: { lh_backup: [NOT] }, erweitert: { lh_max_tage: 4 } });  // neu einhängen, während er ansteht
await sleep(40000);
check("Ausfall beim Einhängen schon da: löst nicht aus", (await wert(HALTEN)) === "on" && Number(await wert(RES)) === 60);
await notstrom("off");
await sleep(1000);
await notstrom("on");
check("danach aus → an: löst wieder aus", (await bis(async () => (await wert(HALTEN)) === "off", 45000)) !== null);
await notstrom("off");
await halten("aktiv");
await nachbau({ soc: 40 });
await ruhe();

// ---- 6d) Halten über die Entladesperre, beide aktiv: Steuerung sperrt am Ziel direkt, Laden & Halten löst am Ende ----
check("Dialog: Entladesperre", (await halten("aktiv", { erweitert: { lh_sperre: true } })).type === "create_entry");
await sleep(1500);
await bisIn(7200);
await svc("input_boolean", "turn_on", { entity_id: HALTEN });
check("Sperre: Merker an, lädt", (await bis(async () => (await wert(MERKER)) === "on" && (await wert(SM)) === "charge_from_grid", 15000)) !== null,
      `${await wert(MERKER)} ${await wert(SM)}`);
await nachbau({ soc: 60.5 });
check("Sperre: am Ziel Entladen gesperrt", (await bis(async () => (await wert(SM)) === "block_discharging", 20000)) !== null, await wert(SM));
const p6d = await bis(async () => (await pushes()).find((m) => (m.message || "").startsWith("Hält 60 %")), 45000);
check("Sperre: Push „Hält 60 % … (Entladen gesperrt)“", !!p6d && p6d.message.includes("Entladen gesperrt"), J((await pushes()).map((m) => m.message)));
check("Knöpfe aus: nur der Knopf zur Seite, kein „Jetzt beenden“", J(p6d?.data?.actions) === J([{ action: "URI", title: "In der Steuerung ansehen",
  uri: "/lovelace/akku?aks=hold" }]), J(p6d?.data));
liste = await geschrieben();
check("Sperre: Schreiben laden → sperren (Steuerung) → sperren (Laden & Halten), nie „auto“ dazwischen",
      J(ohneAbgleich(liste)) === J([["steuermodus", "charge_from_grid"], ["netz_ladeleistung", 2500], ["steuermodus", "block_discharging"],
                      ["steuermodus", "block_discharging"]]), J(liste));

// ---- 6g) ab 1.47.1 (B-088): Lade-Bremse greift ein und löst sich → Sperre 10 s nach ihrem Merker, nur ins Logbuch ----
// Laden & Halten setzt nur, wenn der Akku-Modus seit 2 min steht („ruhig“); kein Abgleich (alle 5 min) soll in die 10 s fallen
const BREMSE_M = "input_boolean.akku_bremse_eingriff";
await bis(async () => Date.now() - Date.parse((await zustand(MODUS)).last_changed) > 125000, 180000);
await bis(async () => { const t = new Date(await haJetzt()); const x = (t.getUTCMinutes() % 5) * 60 + t.getUTCSeconds(); return x >= 15 && x <= 200; },
  320000);
await nachbau({ liste_leeren: true });
await svc("nachbau_handy", "leeren");
const t6g = await haJetzt();
await svc("input_boolean", "turn_on", { entity_id: BREMSE_M });
await nachbau({ modus: "pv_charge_limit" });  // die Bremse greift ein (schreibt von außen)
await sleep(6000);
await nachbau({ modus: "auto" });  // sie löst sich: erst „auto“, 4 s später ihr Merker aus
await sleep(4000);
await svc("input_boolean", "turn_off", { entity_id: BREMSE_M });
const tAus = Date.now();
const g6g = await bis(async () => (await geschrieben()).some((x) => x[0] === "steuermodus" && x[1] === "block_discharging"), 30000);
const s6g = (Date.now() - tAus) / 1000;
check("Bremse gelöst: Sperre wieder gesetzt, 10–20 s nach ihrem Merker (B-088)", !!g6g && s6g >= 9.5 && s6g <= 21,
  `${s6g.toFixed(1)} s, ${J(await geschrieben())}`);
const log6g = await bis(async () => { const l = (await logbuch(t6g)).filter((m) => m.startsWith("Lade-Bremse gelöst")); return l.length ? l : null; }, 10000);
check("Bremse gelöst: Logbuch wie im Blueprint 1.47.1", J(log6g) === J(["Lade-Bremse gelöst – Entladesperre wieder gesetzt (Steuermodus stand auf „auto“)"]),
  J(log6g));
await sleep(3000);
check("Bremse gelöst: keine Meldung", (await pushes()).length === 0, J(await pushes()));
check("Bremse gelöst: Sperre steht, genau ein Schreiben", (await wert(SM)) === "block_discharging"
  && J(await geschrieben()) === J([["steuermodus", "block_discharging"]]), `${await wert(SM)} ${J(await geschrieben())}`);

await nachbau({ liste_leeren: true });
await svc("nachbau_handy", "leeren");
await svc("input_boolean", "turn_off", { entity_id: HALTEN });
check("Sperre aus: Steuermodus auto, Merker aus", (await bis(async () => (await wert(SM)) === "auto" && (await wert(MERKER)) === "off", 20000)) !== null,
      `${await wert(SM)} ${await wert(MERKER)}`);
const p6e = await bis(async () => (await pushes()).find((m) => (m.message || "").startsWith("Beendet (ausgeschaltet). Entladesperre gelöst.")), 10000);
check("Sperre aus: Push „Beendet (ausgeschaltet). Entladesperre gelöst. …“", !!p6e, J((await pushes()).map((m) => m.message)));
check("Sperre aus: genau ein Schreiben „auto“", J(await geschrieben()) === J([["steuermodus", "auto"]]), J(await geschrieben()));
await halten("aktiv");
await nachbau({ soc: 40 });
await ruhe();

// ---- 7) Umgekehrte Mischung: Laden & Halten (2.0) aktiv, Steuerung 2.0 „aktiv“ aber die alte läuft → nur die alte lädt ----
fs.mkdirSync(BP, { recursive: true });
for (const n of ["fronius_akku_steuerung.yaml", "fronius_akku_laden_halten.yaml"]) fs.writeFileSync(path.join(BP, n), bp1x(n));
await svc("automation", "reload");
check("alte Steuerung angelegt", (await automation("test_alte_steuerung", { alias: "Test alte Akku-Steuerung", use_blueprint: { path: "test/fronius_akku_steuerung.yaml",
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
const ALT_ST = "automation.test_alte_akku_steuerung";
check("alte Steuerung an", (await automationAn(ALT_ST, "test_alte_steuerung")) !== null, J(await zustand(ALT_ST)));
check("Steuerung 2.0 wirksam beobachten", (await bis(async () => (await diagAlle()).steuerung?.wirksam === "beobachten", 10000)) !== null);
await bisIn(7200);
await svc("input_boolean", "turn_on", { entity_id: HALTEN });
check("umgekehrt: die alte lädt", (await bis(async () => (await wert(SM)) === "charge_from_grid", 15000)) !== null, await wert(SM));
await nachbau({ soc: 60.5 });
check("umgekehrt: am Ziel Reserve 60", (await bis(async () => Number(await wert(RES)) === 60, 60000)) !== null, await wert(RES));
liste = await geschrieben();
check("umgekehrt: jeder Schritt genau einmal („auto“ mit Abgleich)", J(ohneAbgleich(liste)) === J([["steuermodus", "charge_from_grid"], ["netz_ladeleistung", 2500],
      ["steuermodus", "auto"], ["notstromreserve", 60]]), J(liste));
await svc("input_boolean", "turn_off", { entity_id: HALTEN });
check("umgekehrt: aus → Reserve 5", (await bis(async () => Number(await wert(RES)) === 5, 15000)) !== null, await wert(RES));
await nachbau({ soc: 40 });
await ruhe();

// ---- 8) Alte Automation „Laden & Halten“ an: 2.0 beobachtet; Hinweise „läuft noch“ und „niemand lädt“ ----
const HALTEN_EIN = { hold_entity: HALTEN, until_entity: BIS, before_entity: VORHER, mode_entity: MODUS, target_entity: ZIEL,
  block_marker_entity: "input_boolean.akku_halten_sperre_eingriff", charge_lock_entity: "input_boolean.akku_halten_ladesperre",
  brake_active_entity: "input_boolean.akku_bremse_eingriff", values_entity: "input_text.akku_halten_werte", soc_entity: SOC,
  reserve_entity: RES, storage_mode_entity: SM,
  notify_actions: [{ action: "notify.mobile_app_testhandy", data: { title: "{{ title }}", message: "{{ message }}" } }] };
check("alte Laden & Halten angelegt", (await automation("test_alte_halten", { alias: "Test alte Laden Halten", use_blueprint: { path: "test/fronius_akku_laden_halten.yaml",
  input: HALTEN_EIN } })) === 200);
const ALT_LH = "automation.test_alte_laden_halten";
check("alte Laden & Halten an", (await automationAn(ALT_LH, "test_alte_halten")) !== null, J(await zustand(ALT_LH)));
await svc("automation", "turn_off", { entity_id: ALT_ST });
await steuerung("aus");
check("alte Laden & Halten an: 2.0 wirksam beobachten", (await bis(async () => { const x = await diag(); return x.wirksam === "beobachten" && x.alte_an === 1; }, 10000)) !== null,
  J({ diag: await diag(), alt: await zustand(ALT_LH) }));
const i8 = await bis(async () => (await issue("halten_doppelt")) && (await issue("halten_ohne_steuerung")), 200000);
check("Hinweise „Laden & Halten läuft noch“ und „niemand lädt“", !!i8, J((await diagAlle()).hinweise));
check("Hinweis nennt die alte Automation", ((await issue("halten_doppelt"))?.translation_placeholders?.halten_links || "").includes(ALT_LH));
await svc("automation", "turn_off", { entity_id: ALT_LH });
await steuerung("aktiv");
check("alte aus, Steuerung aktiv: beide Hinweise weg", (await bis(async () => !(await issue("halten_doppelt")) && !(await issue("halten_ohne_steuerung")), 30000)) !== null);
check("alte aus: wirksam aktiv", (await diag()).wirksam === "aktiv", J(await diag()));

// ---- 9) Vergleich mit 1.x: gleicher Fall wie 6) mit dem Blueprint (ab 1.44.6, B-079, auch dort nur eine Meldung) ----
await halten("beobachten");
await steuerung("aus");
await svc("automation", "turn_on", { entity_id: ALT_LH });
await ruhe();
await ohneNachholen(480);  // bis zum Zählen der Meldungen gut 7 min (wie 6e)
await nachbau({ soc: 70 });
await bisIn(7200);
await svc("input_boolean", "turn_on", { entity_id: HALTEN });
if (await bis(async () => Number(await wert(RES)) === 60, 45000)) {
  const ende9 = Date.now() + 75e3;
  await svc("input_datetime", "set_datetime", { entity_id: BIS, timestamp: Math.floor(ende9 / 1000) });
  await sleep(2000);
  await nachbau({ fehler: true, liste_leeren: true });
  await svc("nachbau_handy", "leeren");
  await bis(async () => (await fehlerMeldungen()).length > 0, ende9 - Date.now() + 140e3);
  await sleep(140e3);  // ein zweiter Ende-Lauf bräuchte noch einmal 2 min
  check("1.x-Blueprint: auch genau eine Fehlermeldung bei misslungenem Zurückschreiben nach Ablauf", (await fehlerMeldungen()).length === 1,
        `${(await fehlerMeldungen()).length} Fehlermeldung(en)`);
} else console.log("  (1.x-Blueprint: hielt nicht – Vergleich übersprungen)");
// ab 1.45.1 (B-085): dieselben vier Fälle wie 6f mit den Blueprints von 1.x (die alte Akku-Steuerung lädt im Fall lw)
check("alte Steuerung wieder an", (await automationAn(ALT_ST, "test_alte_steuerung")) !== null);
await ruhe();
const b9 = await b085();
for (const k of Object.keys(b6f)) check(`1.x: B-085 ${k} wie 2.0`, J(b9[k]) === J(b6f[k]), `1.x ${J(b9[k])} / 2.0 ${J(b6f[k])}`);
// ab 1.74.0 (B-187): die fremde Automation wie 6h
check("fremde Automation wieder angelegt", (await automation("test_fremd_aus", FREMD)) === 200);
await sleep(1500);
const b9h = await b187(fremdAus);
await ha.fetchWithAuth("/api/config/automation/config/test_fremd_aus", { method: "DELETE" });
await svc("automation", "turn_off", { entity_id: ALT_ST });
for (const k of Object.keys(b6h)) check(`1.x: B-187 ${k} wie 2.0`, J(b9h[k]) === J(b6h[k]), `1.x ${J(b9h[k])} / 2.0 ${J(b6h[k])}`);
await svc("automation", "turn_off", { entity_id: ALT_LH });
await nachbau({ soc: 40 });
await ruhe();

// ---- aufräumen ----
for (const id of ["test_alte_steuerung", "test_alte_halten", "test_fremd_aus"]) await ha.fetchWithAuth(`/api/config/automation/config/${id}`, { method: "DELETE" });
for (const f of ["fronius_akku_steuerung.yaml", "fronius_akku_laden_halten.yaml"]) fs.rmSync(path.join(BP, f), { force: true });
await svc("automation", "reload");
await halten("aus");
await steuerung("aus");
ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
