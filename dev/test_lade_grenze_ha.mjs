// Lade-Grenze (aus 1.x fa55ba9, B-102, Paket 1.53.0) im Wegwerf-HA mit Nachbau fronius_modbus und den Helfern von 1.x.
//   sh dev/wegwerf_ha.sh <Ordner> start ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_lade_grenze_ha.mjs <Ordner>
// Der Nachbau läuft mit „pv_echt“: die PV-Ladegrenze ist nur in pv_charge_limit / block_discharging verfügbar, und das
// Wählen von pv_charge_limit stellt sie aufs Maximum (wie fronius_modbus laut Blueprint).
// Prüft: Stufe aus tut nichts; Dialog „Bremsen“ (PV-Ladebegrenzung im Abschnitt Lade-Bremse ist Pflicht); aktiv
// begrenzen im Takt zur Sekunde 15/45; Zahl von außen verstellt → nachgestellt; Steuermodus kurz umgestellt (unter 10
// s) → kein Lauf, länger → Lauf nach 10 s (eine Änderung nur der Zeit dazwischen startet die 10 s nicht neu); Merker
// der Lade-Bremse geht aus → Lauf nach 10 s; neu einhängen oder Stufe aus, während die 10 s laufen → kein Lauf;
// Ladestand unter 77 % → lösen; Lade-Bremse (2.0) greift ein und gibt beim Lösen an die Lade-Grenze zurück; Nur
// beobachten (Schatten): einmal „würde“, kein Hin und Her; 2.0 beim Begrenzen aus → Hinweis „niemand löst“; alte Lade-
// Grenze an → 2.0 beobachtet; derselbe Ablauf mit dem Blueprint von 1.x: gleiche Schreibvorgänge und gleiches Logbuch
// wie 2.0. Die Steuerung von 2.0 bleibt aus. Dauert etwa 20 Minuten.
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";

// Blueprints von 1.x aus einem festen Commit, nie aus dem Arbeitsbaum (dort arbeitet der Tab „Entwicklung“)
const BP_COMMIT = process.env.BP_COMMIT || "9a2dd51"; // v1.63.0 (je Turm; Z-070)
const bp1x = (n) => execFileSync("git", ["-C", path.join("..", "ha-byd-hvs-hvm-logger"), "show", `${BP_COMMIT}:blueprints/automation/${n}`]);

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200";
const NEU = "byd_hvs_manager";
const dir = process.argv[2];
if (!dir) { console.error("Ordner des Wegwerf-HA fehlt"); process.exit(2); }
let ok = 0, fail = 0;
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} ${name}${info !== "" ? `  (${info})` : ""}`); return cond; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const ohne = (o, k) => { const x = { ...o }; delete x[k]; return x; };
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
const geschrieben = async () => ((await zustand("sensor.nachbau_wr_schreiben")) || { attributes: { liste: [] } }).attributes.liste;
const kurz = (l) => l.map((x) => [x[0], String(x[1]).replace(/\.0$/, "")]);
const nachbau = (d) => svc("fronius_modbus", "nachbau_setzen", d);
// Logbuch mit Zeit (ms); „when“ ist in beiden HA-Versionen eine Zahl in Sekunden
const logbuchT = async (seit) => (await ha.callWS({ type: "logbook/get_events", start_time: seit })).map((e) => ({ m: e.message || "", t: Number(e.when) * 1000 }));
const logbuch = async (seit) => (await logbuchT(seit)).map((x) => x.m);
const haJetzt = async () => (await (await ha.fetchWithAuth("/api/template", { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ template: "{{ utcnow().isoformat() }}" }) })).text()).trim();
// warten, bis die Sekunde der Uhr in einem Fenster liegt (Wegwerf-HA und Test laufen auf demselben Rechner)
const fenster = async (...bereiche) => bis(async () => { const s = new Date().getSeconds(); return bereiche.some(([a, b]) => s >= a && s <= b); }, 65000);

const SM = "select.nachbau_wr_speicher_steuermodus", NL = "number.nachbau_wr_netz_ladeleistung";
const NE = "number.nachbau_wr_netz_entladeleistung", SOC = "sensor.nachbau_wr_ladestand", PVL = "number.nachbau_wr_pv_ladegrenze";
const MODUS = "input_select.akku_modus", LG = "input_select.akku_lade_grenze", WERTE = "input_text.akku_lade_grenze_werte";
const MERKER = "input_text.akku_lade_grenze_merker", LB = "input_select.akku_lade_bremse", EINGRIFF = "input_boolean.akku_bremse_eingriff";
const GRENZE = "input_number.akku_bremse_grenze", ZMAX = "sensor.test_zelle_max", LEISTUNG = "sensor.test_akku_leistung";
const ZNR = "sensor.test_zelle_nr", ZJM = "sensor.test_zellen_je_modul";

// ---- Vorbereitung: 1.x aus, Eintrag, Helfer wie in 1.x, Nachbau ----
for (const alt of await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_logger" })) {
  if (!alt.disabled_by) await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
}
const eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);
const diagAlle = async () => (await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${eintrag.entry_id}`)).json()).data;
const diag = async () => (await diagAlle()).lade_grenze;

const HELFER = [
  ["input_select", { name: "akku_modus", options: ["Automatik", "Laden aus Netz", "Entladen"] }],
  ["input_select", { name: "akku_lade_grenze", options: ["Aus", "Nur beobachten", "Aktiv"] }],
  ["input_text", { name: "akku_lade_grenze_werte", max: 255 }],
  ["input_text", { name: "akku_lade_grenze_merker", max: 255 }],
  ["input_select", { name: "akku_lade_bremse", options: ["Aus", "Nur beobachten", "Aktiv"] }],
  ["input_number", { name: "akku_bremse_start", min: 3.3, max: 3.6, step: 0.01, mode: "box", unit_of_measurement: "V" }],
  ["input_number", { name: "akku_bremse_freigabe", min: 3.2, max: 3.5, step: 0.01, mode: "box", unit_of_measurement: "V" }],
  ["input_number", { name: "akku_bremse_mindestleistung", min: 0, max: 12800, step: 100, mode: "box", unit_of_measurement: "W" }],
  ["input_number", { name: "akku_bremse_grenze", min: 0, max: 12800, step: 100, mode: "box", unit_of_measurement: "W" }],
  ["input_boolean", { name: "akku_bremse_eingriff" }],
];
for (const [dom, cfg] of HELFER) {
  if (!(await zustand(`${dom}.${cfg.name}`))) await ha.callWS({ type: `${dom}/create`, ...cfg });
}
check("Helfer wie in 1.x da", (await bis(async () => (await zustand(LG)) && (await zustand(MERKER)) && (await zustand(WERTE)) && (await zustand(GRENZE)), 10000)) !== null);
await svc("input_number", "set_value", { entity_id: "input_number.akku_bremse_start", value: 3.45 });
await svc("input_number", "set_value", { entity_id: "input_number.akku_bremse_freigabe", value: 3.37 });
await svc("input_number", "set_value", { entity_id: "input_number.akku_bremse_mindestleistung", value: 1800 });
const sensor = (id, v, unit) => ha.fetchWithAuth(`/api/states/${id}`, { method: "POST", headers: { "Content-Type": "application/json" },
  body: J({ state: String(v), attributes: unit ? { unit_of_measurement: unit } : {} }) });
const zelle = (v) => sensor(ZMAX, v, "V");
const laden = (w) => sensor(LEISTUNG, -w, "W");
await sensor(ZNR, 40);
await sensor(ZJM, 32);

async function optionen(schritt, eingabe) {
  let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: schritt });
  if (f.type !== "form") return f;
  return ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, eingabe);
}
const WR = { st_steuermodus: SM, st_netz_laden: NL, st_netz_entladen: NE, st_soc: SOC };
const steuerung = (stufe, wr = WR) => optionen("steuerung", { steuerung_stufe: stufe, steuerung_ziel: "mobile_app_testhandy", wechselrichter: wr, helfer: {},
  erweitert: { st_opt_auto: "auto", st_opt_laden: "charge_from_grid", st_opt_entladen: "discharge_to_grid", st_opt_sperren: "block_discharging" } });
const LB_EIGEN = { lb_pv_grenze: PVL, lb_zelle_max: ZMAX, lb_leistung: LEISTUNG, lb_zelle_nr: ZNR, lb_zellen: ZJM, lb_freigabe: 12800,
  lb_opt_pv: "pv_charge_limit" };
const bremsen = (lg, lb = "aus", lbEigen = LB_EIGEN, lgEigen = {}) => optionen("bremsen", { lade_bremse: { lade_bremse_stufe: lb, ...lbEigen },
  entlade_bremse: { entlade_bremse_stufe: "aus" }, lade_grenze: { lade_grenze_stufe: lg, ...lgEigen } });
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
const merker = async () => { const t = (await wert(MERKER)) || ""; try { return t.startsWith("{") ? JSON.parse(t) : {}; } catch { return { kaputt: t }; } };
// Logbuch-Zeilen der Lade-Grenze (ohne die „würde …“ des Treibers), für den Vergleich mit 1.x
const grenzZeilen = (log) => log.filter((m) => /^(begrenzt|gelöst|würde die Ladeleistung|Pause|Wechselrichter steht wieder|PV-Ladebegrenzung stand|Achtung)/.test(m));

async function ruhe() {  // alles zurück: Automatik, Helfer „Aktiv“, Merker leer, Steuermodus auto, PV-Ladegrenze 12800, lädt wenig
  await laden(1000);
  await zelle(3.30);
  await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
  await svc("input_select", "select_option", { entity_id: LG, option: "Aktiv" });
  await svc("input_select", "select_option", { entity_id: LB, option: "Aktiv" });
  await svc("input_boolean", "turn_off", { entity_id: EINGRIFF });
  await svc("input_number", "set_value", { entity_id: GRENZE, value: 0 });
  await svc("input_text", "set_value", { entity_id: MERKER, value: "" });
  await svc("input_text", "set_value", { entity_id: WERTE, value: "" });
  await nachbau({ fehler: false, weg: false, modus: "auto", pv_echt: true, pv_block_max: false, soc: 85, zahlen: { pv_ladegrenze: 12800 } });
  await sleep(1500);
  await nachbau({ liste_leeren: true });
}
// begrenzen über den Takt: erst außerhalb der Takt-Sekunden laden lassen, dann auf Steuermodus und Zahl warten
async function begrenzenLassen() {
  await fenster([22, 40], [52, 59], [0, 10]);
  await laden(5200);
  return bis(async () => (await wert(SM)) === "pv_charge_limit" && Number(await wert(PVL)) === 5000, 45000);
}
const imTakt = (t) => { const s = new Date(t).getSeconds(); return (s >= 15 && s <= 20) || (s >= 45 && s <= 50); };

// sauber anfangen
await ha.fetchWithAuth("/api/config/automation/config/test_alte_lade_grenze", { method: "DELETE" });
await steuerung("aus");
await bremsen("aus");
await ruhe();

// ---- 1) Stufe „aus“: nichts läuft ----
let d = await diag();
check("Stufe aus: Lade-Grenze läuft nicht", d && d.laeuft === false && d.stufe === "aus", J(d));
await laden(5200);
await sleep(35000);
check("Stufe aus: kein Schreiben", (await geschrieben()).length === 0 && (await wert(SM)) === "auto", J(await geschrieben()));
await ruhe();

// ---- 2) Dialog „Bremsen“: PV-Ladebegrenzung (Abschnitt Lade-Bremse) ist Pflicht ----
let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
check("Menü hat „Bremsen“", (f.menu_options || []).includes("bremsen"), J(f.menu_options));
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "bremsen" });
check("Dialog hat den Abschnitt „lade_grenze“", J(f.data_schema || []).includes("lade_grenze_stufe"), J((f.data_schema || []).map((x) => x.name)));
let r = await bremsen("aktiv", "aus", ohne(LB_EIGEN, "lb_pv_grenze"));
check("Dialog: ohne PV-Ladebegrenzung Fehler", r.type === "form" && r.errors?.base === "lade_grenze_unvollstaendig", J(r.errors));
await steuerung("aus", {});  // Akku-Steuerung ohne Speicher-Steuermodus gespeichert
r = await bremsen("aktiv");
check("Dialog: ohne Speicher-Steuermodus (Akku-Steuerung) Fehler", r.type === "form" && r.errors?.base === "lade_grenze_unvollstaendig", J(r.errors));
await steuerung("aus");

// ---- 3) Aktiv: begrenzen im Takt (Sekunde 15/45) ----
check("Dialog: Lade-Grenze aktiv", (await bremsen("aktiv")).type === "create_entry");
await sleep(1500);
d = await diag();
check("Aktiv: läuft, wirksam aktiv", d.laeuft && d.wirksam === "aktiv", J(d));
const t3 = await haJetzt();
check("Aktiv: Steuermodus „pv_charge_limit“, PV-Ladegrenze 5000", (await begrenzenLassen()) !== null, J({ sm: await wert(SM), pvl: await wert(PVL) }));
await sleep(1500);
const liste3 = await geschrieben();
check("Schreibvorgänge: pv_charge_limit, 5000", J(kurz(liste3)) === J([["steuermodus", "pv_charge_limit"], ["pv_ladegrenze", "5000"]]), J(liste3));
let m = await merker();
check("Merker: s an, w 5000", m.s === "an" && m.w === 5000, J(m));
let lt = (await logbuchT(t3)).filter((x) => x.m.startsWith("begrenzt"));
check("Logbuch „begrenzt die Ladeleistung auf 5 kW · lädt 5,2 kW · Ladestand 85 %“",
  lt.length === 1 && lt[0].m === "begrenzt die Ladeleistung auf 5 kW · lädt 5,2 kW · Ladestand 85 %", J(lt));
check("im Takt: Sekunde 15–20 oder 45–50", lt.length === 1 && imTakt(lt[0].t), lt.length ? String(new Date(lt[0].t).getSeconds()) : "");

// ---- 4) Zahl von außen verstellt: nachgestellt ----
await fenster([22, 40], [52, 59], [0, 10]);
const t4 = await haJetzt();
await nachbau({ zahlen: { pv_ladegrenze: 3000 } });
check("nachgestellt auf 5000", (await bis(async () => Number(await wert(PVL)) === 5000, 40000)) !== null, await wert(PVL));
check("Logbuch „PV-Ladebegrenzung stand auf 3000 W – auf 5 kW nachgestellt“",
  (await bis(async () => (await logbuch(t4)).includes("PV-Ladebegrenzung stand auf 3000 W – auf 5 kW nachgestellt"), 10000)) !== null, J(grenzZeilen(await logbuch(t4))));

// ---- 5) Steuermodus von außen umgestellt: unter 10 s kein Lauf, sonst nach 10 s ----
await fenster([18, 24], [48, 54]);
let n5 = (await geschrieben()).length;
const t5 = await haJetzt();
await nachbau({ modus: "auto" });
await sleep(4000);
await nachbau({ modus: "pv_charge_limit" });
await sleep(9000);  // bis 10 s nach dem ersten Umstellen – noch vor dem nächsten Takt
check("kurz umgestellt (4 s): kein Lauf, kein Schreiben", (await geschrieben()).length === n5 && grenzZeilen(await logbuch(t5)).length === 0,
  J({ neu: (await geschrieben()).slice(n5), log: grenzZeilen(await logbuch(t5)) }));
await fenster([18, 24], [48, 54]);
n5 = (await geschrieben()).length;
const t5b = await haJetzt();
const z5 = Date.now();
await nachbau({ modus: "auto" });
await sleep(5000);
await nachbau({ alt: { [SM]: 0 } });  // nur die Zeit ändert sich (Zustand bleibt „auto“): die 10 s laufen weiter
const b5 = await bis(async () => (await logbuchT(t5b)).find((x) => x.m.startsWith("begrenzt")), 20000);
check("länger umgestellt: wieder begrenzt", !!b5 && (await wert(SM)) === "pv_charge_limit", J(grenzZeilen(await logbuch(t5b))));
check("… 10 s nach dem Umstellen (nicht erst im Takt, nicht 15 s)", !!b5 && b5.t - z5 >= 9000 && b5.t - z5 <= 13500, b5 ? `${b5.t - z5} ms` : "");
await sleep(1500);
check("… Schreibvorgänge: pv_charge_limit, 5000", J(kurz((await geschrieben()).slice(n5))) === J([["steuermodus", "pv_charge_limit"], ["pv_ladegrenze", "5000"]]),
  J((await geschrieben()).slice(n5)));

// ---- 6) Merker der Lade-Bremse geht aus: Lauf nach 10 s ----
await svc("input_boolean", "turn_on", { entity_id: EINGRIFF });
await nachbau({ zahlen: { pv_ladegrenze: 3200 } });  // wie von der Lade-Bremse gesetzt
await sleep(32000);  // ein Takt: die Lade-Bremse hat Vorrang, nichts schreiben
check("Lade-Bremse greift: Lade-Grenze schreibt nicht", Number(await wert(PVL)) === 3200, await wert(PVL));
await fenster([18, 24], [48, 54]);
const t6 = await haJetzt();
const z6 = Date.now();
await svc("input_boolean", "turn_off", { entity_id: EINGRIFF });
const n6 = await bis(async () => (await logbuchT(t6)).find((x) => x.m.startsWith("PV-Ladebegrenzung stand auf 3200 W")), 20000);
check("Merker der Bremse aus: nach 10 s nachgestellt", !!n6 && n6.t - z6 >= 9000 && n6.t - z6 <= 13500 && Number(await wert(PVL)) === 5000,
  n6 ? `${n6.t - z6} ms` : J(grenzZeilen(await logbuch(t6))));

// ---- 6b) Neu einhängen, während ein 10-s-Auslöser wartet: Der Merker der Lade-Bremse geht aus (Auslöser „bremse_frei“,
// 10 s), 3 s später wird der Dialog gespeichert. Das Neu-Einhängen gleicht sofort ab (Lauf „start“, wie bei allen
// Funktionen von 2.0) und stellt die Zahl nach; die wartenden 10 s des alten Auslösers verfallen (wie beim Neuladen einer
// Automation in HA) – sonst stünde bei Sekunde 10 ein Lauf „bremse_frei“ in der Diagnose. Der Abgleich schreibt nur die
// Zahl, nicht den Merker der Bremse: Nichts anderes kann den wartenden Auslöser abräumen (Gegenprobe: ohne Abräumen in
// async_stop scheitert die Prüfung). Mit Stufe „aus“ statt neu einhängen: gar nichts. ----
await svc("input_boolean", "turn_on", { entity_id: EINGRIFF });
await nachbau({ zahlen: { pv_ladegrenze: 3200 } });  // wie von der Lade-Bremse gesetzt; die Lade-Grenze schreibt nicht
await fenster([16, 22], [46, 52]);
let n6b = (await geschrieben()).length;
let t6b = await haJetzt();
const z6b = Date.now();
await svc("input_boolean", "turn_off", { entity_id: EINGRIFF });
await sleep(3000);
check("6b: Dialog gespeichert (Skript geändert → neu eingehängt)", (await bremsen("aktiv", "aus", LB_EIGEN, { lg_skript: "script.test_lg" })).type === "create_entry");
await sleep(Math.max(0, z6b + 11500 - Date.now()));  // nach den alten 10 s, vor dem nächsten Takt
d = await diag();
const log6b = grenzZeilen(await logbuch(t6b));
check("6b: Abgleich nach dem Neu-Einhängen stellt die Zahl nach (einmal)", J(log6b) === J(["PV-Ladebegrenzung stand auf 3200 W – auf 5 kW nachgestellt"])
  && J(kurz((await geschrieben()).slice(n6b))) === J([["pv_ladegrenze", "5000"]]), J({ neu: (await geschrieben()).slice(n6b), log: log6b }));
check("6b: kein Lauf aus den alten 10 s (letzter Lauf „start“)", d.letzte?.lauf?.id === "start", J(d.letzte));
await fenster([16, 22], [46, 52]);
n6b = (await geschrieben()).length;
t6b = await haJetzt();
await nachbau({ modus: "auto" });
await sleep(3000);
check("6b: Stufe aus, während die 10 s laufen", (await bremsen("aus")).type === "create_entry");
await sleep(12000);
check("6b: Stufe aus – nichts geschrieben, kein Logbuch", (await geschrieben()).length === n6b && grenzZeilen(await logbuch(t6b)).length === 0,
  J({ neu: (await geschrieben()).slice(n6b), log: grenzZeilen(await logbuch(t6b)) }));
check("6b: wieder aktiv (ohne Skript)", (await bremsen("aktiv")).type === "create_entry");
check("6b: wieder aktiv: begrenzt wieder", (await bis(async () => (await wert(SM)) === "pv_charge_limit" && Number(await wert(PVL)) === 5000, 45000)) !== null,
  J({ sm: await wert(SM), pvl: await wert(PVL) }));
await sleep(1500);

// ---- 7) Ladestand unter 77 %: lösen ----
let n7 = (await geschrieben()).length;
const t7 = await haJetzt();
await nachbau({ soc: 76 });
check("Lösen: Steuermodus auto, Merker leer", (await bis(async () => (await wert(SM)) === "auto" && (await wert(MERKER)) === "", 45000)) !== null,
  J({ sm: await wert(SM), merker: await wert(MERKER) }));
await sleep(1500);
check("Lösen: Schreibvorgänge 12800, auto", J(kurz((await geschrieben()).slice(n7))) === J([["pv_ladegrenze", "12800"], ["steuermodus", "auto"]]),
  J((await geschrieben()).slice(n7)));
check("Logbuch „gelöst (Ladestand unter 77 %) · lädt 5,2 kW · Ladestand 76 %“",
  (await bis(async () => (await logbuch(t7)).includes("gelöst (Ladestand unter 77 %) · lädt 5,2 kW · Ladestand 76 %"), 10000)) !== null, J(grenzZeilen(await logbuch(t7))));
check("Lösen: PV-Ladegrenze in „auto“ nicht verfügbar (Nachbau wie fronius_modbus)", (await wert(PVL)) === "unavailable", await wert(PVL));

// ---- 8) Lade-Bremse (2.0) greift ein und gibt beim Lösen an die Lade-Grenze zurück ----
await bremsen("aus");
await ruhe();
check("Dialog: Lade-Bremse und Lade-Grenze aktiv", (await bremsen("aktiv", "aktiv")).type === "create_entry");
await sleep(1500);
check("beide aktiv: Lade-Grenze begrenzt", (await begrenzenLassen()) !== null, J({ sm: await wert(SM), pvl: await wert(PVL) }));
await sleep(1500);
let n8 = (await geschrieben()).length;
const t8 = await haJetzt();
await zelle(3.46);
check("Lade-Bremse: Merker an, bremst auf 4200", (await bis(async () => (await wert(EINGRIFF)) === "on" && Number(await wert(PVL)) === 4200, 40000)) !== null,
  J({ eingriff: await wert(EINGRIFF), pvl: await wert(PVL), neu: (await geschrieben()).slice(n8) }));
await zelle(3.40);  // zwischen Freigabe- und Startwert: die Bremse hält 4200 (senkt nicht weiter, löst nicht)
await sleep(32000);  // ein Takt der Lade-Grenze: sie schreibt nicht
check("Lade-Grenze lässt die Bremse: PV-Ladegrenze 4200", Number(await wert(PVL)) === 4200, await wert(PVL));
await zelle(3.30);
check("Lösen der Bremse: zurück an die Lade-Grenze (5000), Steuermodus bleibt", (await bis(async () => (await wert(EINGRIFF)) === "off"
  && Number(await wert(PVL)) === 5000, 40000)) !== null && (await wert(SM)) === "pv_charge_limit", J({ sm: await wert(SM), pvl: await wert(PVL) }));
await sleep(15000);  // „bremse_frei“ der Lade-Grenze (10 s): nichts mehr zu tun
check("Schreibvorgänge: nur 4200, 5000 (kein Steuermodus)", J(kurz((await geschrieben()).slice(n8))) === J([["pv_ladegrenze", "4200"], ["pv_ladegrenze", "5000"]]),
  J((await geschrieben()).slice(n8)));
check("Logbuch der Bremse „… · zurück an die Lade-Grenze (5 kW)“",
  (await logbuch(t8)).some((m) => m === "gelöst (höchste Zelle unter 3.37 V) · höchste Zelle M2.8 3.300 V · Ladestand 85 % · zurück an die Lade-Grenze (5 kW)"),
  J((await logbuch(t8)).filter((m) => m.startsWith("gelöst") || m.startsWith("bremst"))));
m = await merker();
check("Merker der Lade-Grenze weiter „an“", m.s === "an" && m.w === 5000, J(m));
await bremsen("aus");
await ruhe();

// ---- 9) Nur beobachten (Schatten): einmal „würde“, kein Hin und Her ----
check("Dialog: Lade-Grenze beobachten", (await bremsen("beobachten")).type === "create_entry");
await sleep(1500);
check("Beobachten: wirksam beobachten", (await diag()).wirksam === "beobachten", J(await diag()));
const t9 = await haJetzt();
await fenster([22, 40], [52, 59], [0, 10]);
await laden(5200);
await sleep(75000);  // mindestens zwei Takte
let log9 = await logbuch(t9);
const wuerde = log9.filter((m) => m.startsWith("Nur beobachten – würde"));
check("Schatten: genau einmal „würde … „pv_charge_limit““", wuerde.filter((m) => m.includes("„pv_charge_limit“")).length === 1, J(wuerde));
check("Schatten: kein „würde … „auto““ (kein Hin und Her)", !wuerde.some((m) => m.includes("„auto“")), J(wuerde));
check("Schatten: Wechselrichter und Merker unberührt", (await geschrieben()).length === 0 && (await wert(SM)) === "auto" && (await wert(MERKER)) === "",
  J({ wr: await geschrieben(), merker: await wert(MERKER) }));
await bremsen("aus");
await ruhe();

// ---- 10) 2.0 beim Begrenzen aus: Hinweis „niemand löst“; wieder „Aktiv“: Hinweis weg ----
await bremsen("aktiv");
await sleep(1500);
check("begrenzt (für den Hinweis)", (await begrenzenLassen()) !== null);
await bremsen("aus");
const i10 = await bis(async () => issue("lade_grenze_haengt"), 120000);
check("Hinweis „Lade-Grenze: niemand löst die Begrenzung“", !!i10, J((await diagAlle()).hinweise));
await bremsen("aktiv");
check("wieder aktiv: Hinweis weg", (await bis(async () => !(await issue("lade_grenze_haengt")), 60000)) !== null);

// ---- 11) Vergleich: 2.0 und der Blueprint von 1.x, derselbe Ablauf ----
async function ablauf() {  // begrenzen im Takt, dann Ladestand 76 % → lösen
  await sleep(1500);
  const t = await haJetzt();
  await begrenzenLassen();
  await sleep(1500);
  await nachbau({ soc: 76 });
  await bis(async () => (await wert(SM)) === "auto" && (await wert(MERKER)) === "", 45000);
  await sleep(2000);
  return { liste: kurz(await geschrieben()), log: grenzZeilen(await logbuch(t)) };
}
await bremsen("aus");
await ruhe();
await bremsen("aktiv");
const neu11 = await ablauf();
check("2.0: begrenzt und gelöst", neu11.log.length === 2 && neu11.liste.length === 4, J(neu11));
await bremsen("aus");
fs.mkdirSync(BP, { recursive: true });
fs.writeFileSync(path.join(BP, "fronius_akku_lade_grenze.yaml"), bp1x("fronius_akku_lade_grenze.yaml"));
await svc("automation", "reload");
const EIN = { soc_entity: SOC, power_entity: LEISTUNG, mode_entity: MODUS, storage_mode_entity: SM, pv_limit_entity: PVL };
check("alte Lade-Grenze angelegt", (await automation("test_alte_lade_grenze", { alias: "Test alte Lade-Grenze",
  use_blueprint: { path: "test/fronius_akku_lade_grenze.yaml", input: EIN } })) === 200);
const ALT = "automation.test_alte_lade_grenze";
check("alte Lade-Grenze an", (await automationAn(ALT, "test_alte_lade_grenze")) !== null, J(await zustand(ALT)));
await ruhe();
// alte an und 2.0 „Aktiv“: 2.0 beobachtet nur, Hinweis „läuft noch“ (im Ruhezustand: lädt wenig, nichts zu tun)
await bremsen("aktiv");
check("alte an: 2.0 wirksam beobachten", (await bis(async () => { const x = await diag(); return x.wirksam === "beobachten" && x.alte_an === 1; }, 10000)) !== null,
  J(await diag()));
const i11 = await bis(async () => issue("lade_grenze_doppelt"), 200000);
check("Hinweis „Lade-Grenze läuft noch“ nennt die alte", ((i11 || {}).translation_placeholders?.lade_grenze_links || "").includes(ALT), J(i11));
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "bremsen" });
check("Dialog nennt sie („Gerade eingeschaltet“)", (f.description_placeholders?.alte_lg || "").includes(ALT), J(f.description_placeholders));
await bremsen("aus");
await ruhe();
const alt11 = await ablauf();
check("1.x: gleiche Schreibvorgänge wie 2.0", J(alt11.liste) === J(neu11.liste), J({ bp: alt11.liste, neu: neu11.liste }));
check("1.x: gleiches Logbuch wie 2.0", J(alt11.log) === J(neu11.log), J({ bp: alt11.log, neu: neu11.log }));
await svc("automation", "turn_off", { entity_id: ALT });

// ---- 12) Grenze je Turm (Z-070, 1.x 1.63.0): Werte „t“ = 1 → Grenze mal Anzahl Türme; t = 0 → wieder einfach ----
const TUERME = "sensor.test_tuerme";
await sensor(TUERME, 2);
await ruhe();
check("je Turm: Dialog mit Anzahl Türme", (await bremsen("aktiv", "aus", LB_EIGEN, { lg_tuerme: TUERME })).type === "create_entry");
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "bremsen" });
check("je Turm: Anzahl Türme gespeichert", J(f.data_schema || []).includes(TUERME), "");
await bremsen("aktiv", "aus", LB_EIGEN, { lg_tuerme: TUERME });
await svc("input_text", "set_value", { entity_id: WERTE, value: '{"p": 2000, "t": 1}' });
await fenster([22, 40], [52, 59], [0, 10]);
await laden(5200);
check("je Turm, 2 Türme: PV-Ladegrenze 2 × 2000 = 4000", (await bis(async () => (await wert(SM)) === "pv_charge_limit"
  && Number(await wert(PVL)) === 4000, 45000)) !== null, J({ sm: await wert(SM), pvl: await wert(PVL), m: await merker() }));
await svc("input_text", "set_value", { entity_id: WERTE, value: '{"p": 2000, "t": 0}' });
check("Karte t = 0: PV-Ladegrenze wieder 2000", (await bis(async () => Number(await wert(PVL)) === 2000, 45000)) !== null,
  J({ pvl: await wert(PVL), m: await merker() }));
await bremsen("aus");

// ---- 13) Türme-Sensor mit Seriennummer in der ID: leere Rolle → 2.0 findet „Towers“ von byd_hvs wie die Karte ----
const BT = "sensor.byd_towers", BT_SN = "sensor.byd_battery_testserial_towers";
let bydNeu = null;  // Nachbau byd_hvs nur für diesen Abschnitt einrichten (wie test_warnungen_ha)
if (!(await ha.callWS({ type: "config_entries/get", domain: "byd_hvs" })).length) {
  const fb = await ha.api("/api/config/config_entries/flow", { handler: "byd_hvs" });
  check("Türme: Nachbau byd_hvs eingerichtet", fb.type === "create_entry", fb.type);
  bydNeu = fb.result?.entry_id || null;
}
check("Türme: Nachbau byd_hvs hat sensor.byd_towers", (await bis(async () => !!(await zustand(BT)), 20000)) !== null, "");
await sensor(TUERME, 3);  // der Sensor aus 12) zählt nicht mehr: stünde er noch in der Rolle, käme 6000
await svc("byd_hvs", "nachbau_setzen", { werte: { towers: 2 } });
await ha.callWS({ type: "config/entity_registry/update", entity_id: BT, new_entity_id: BT_SN });
check("Türme: umbenannt wie mit Seriennummer", (await bis(async () => (await wert(BT_SN)) === "2" && !(await zustand(BT)),
  20000)) !== null, J({ sn: await wert(BT_SN), alt: await wert(BT) }));
check("Türme: Dialog ohne eigenen Sensor", (await bremsen("aktiv", "aus", LB_EIGEN, { lg_tuerme: "" })).type === "create_entry");
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "bremsen" });
check("Türme: Dialog schlägt den gefundenen Sensor vor", J(f.data_schema || []).includes(BT_SN), "");
await svc("input_text", "set_value", { entity_id: WERTE, value: '{"p": 2000, "t": 1}' });
await fenster([22, 40], [52, 59], [0, 10]);
await laden(5200);
check("Türme mit Seriennummer, 2 Türme: PV-Ladegrenze 2 × 2000 = 4000", (await bis(async () => (await wert(SM)) === "pv_charge_limit"
  && Number(await wert(PVL)) === 4000, 45000)) !== null, J({ sm: await wert(SM), pvl: await wert(PVL), m: await merker() }));
await svc("input_text", "set_value", { entity_id: WERTE, value: '{"p": 2000, "t": 0}' });
check("Türme: t = 0 → PV-Ladegrenze wieder 2000", (await bis(async () => Number(await wert(PVL)) === 2000, 45000)) !== null,
  J({ pvl: await wert(PVL), m: await merker() }));
await bremsen("aus");
await ha.callWS({ type: "config/entity_registry/update", entity_id: BT_SN, new_entity_id: BT });
await svc("byd_hvs", "nachbau_setzen", { werte: { towers: 1 } });
check("Türme: zurück auf sensor.byd_towers = 1", (await bis(async () => (await wert(BT)) === "1", 20000)) !== null,
  J({ bt: await wert(BT), sn: await wert(BT_SN) }));
if (bydNeu) await ha.fetchWithAuth(`/api/config/config_entries/entry/${bydNeu}`, { method: "DELETE" });

// ---- aufräumen ----
await ha.fetchWithAuth("/api/config/automation/config/test_alte_lade_grenze", { method: "DELETE" });
fs.rmSync(path.join(BP, "fronius_akku_lade_grenze.yaml"), { force: true });
await svc("automation", "reload");
await bremsen("aus");
await ruhe();
await nachbau({ pv_echt: false });
ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
