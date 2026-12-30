// Drei Hinweise aus 1.x 1.79.5 im Wegwerf-HA (Z-220): Sie kommen genau einmal, als Meldung und im Logbuch, und stellen nichts.
//   sh dev/wegwerf_ha.sh <Ordner> start mit-alt ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_hinweise_ha.mjs <Ordner>
// 1. Kalibrierhilfe: Der Wechselrichter nimmt die Entladeleistung nicht an (Nachbau: verzoegern) → in der 11. Minute.
// 2. Spitzen kappen: Im Eigenverbrauch steht ein fremder Zielwert → nach 10 Minuten.
// 3. Akku-Steuerung: Das Entladen ist bei „Automatik“ seit 6 Stunden gesperrt.
// Die Wartezeiten stellt der Test zurück (Nachbau: alt; Feld „r“ im Merker). Dauert etwa 20 Minuten. Nur Testdaten.
import { haTest } from "./ha_test.mjs";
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
const vorlage = async (t) => (await (await ha.fetchWithAuth("/api/template", { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ template: t }) })).text()).trim();
const haJetzt = () => vorlage("{{ utcnow().isoformat() }}");
const epoch = async () => Math.floor(Number(await vorlage("{{ as_timestamp(utcnow()) }}")));
const geschrieben = async () => ((await zustand("sensor.nachbau_wr_schreiben")) || { attributes: { liste: [] } }).attributes.liste
  .map((x) => [x[0], String(x[1]).replace(/\.0$/, "")]);

// Bis kurz nach dem nächsten Minuten-Takt (in der Zeit von HA). Liegt er näher als „luft“ Sekunden, der übernächste.
async function takt(luft = 15) {
  const t = await epoch();
  let ziel = Math.ceil((t + 1) / 60) * 60;
  if (ziel - t < luft) ziel += 60;
  await sleep((ziel - t + 8) * 1000);
}
const SOC = "sensor.nachbau_wr_ladestand", SM = "select.nachbau_wr_speicher_steuermodus", EG = "number.nachbau_wr_entladegrenze";
const NL = "number.nachbau_wr_netz_ladeleistung", NE = "number.nachbau_wr_netz_entladeleistung";
const P = "sensor.test_leistung", ZMIN = "sensor.test_zelle_min", UBAT = "sensor.test_spannung", TUERME = "sensor.test_tuerme";
const MODUS = "input_select.akku_modus", HALTEN = "input_boolean.akku_laden_halten", BREMSE = "input_boolean.akku_bremse_eingriff";
const KALIB = "input_boolean.akku_kalibrierhilfe_eingriff", STUFE = "input_select.akku_kalibrierhilfe";
const ZULETZT = "input_datetime.akku_kalibrierhilfe_zuletzt", WERTE = "input_text.akku_kalibrierhilfe_werte";
const OPT = "select.nachbau_wr_eigenverbrauchs_optimierung", ZE = "number.nachbau_wr_ziel_einspeisung", SPERRE = "input_boolean.akku_halten_sperre_eingriff";
const K_STUFE = "input_select.akku_lastspitzen", K_WERTE = "input_text.akku_lastspitzen_werte", F_STUFE = "input_select.akku_einspeisen", NZM = "input_text.akku_netzziel_merker";
// ---- Vorbereitung: 1.x aus, Eintrag, Helfer wie in 1.x ----
for (const alt of await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_logger" })) {
  if (!alt.disabled_by) await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
}
const eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);
const HELFER = [  // wie fronius-gen24/akku_steuerung_helfer.yaml von 1.x
  ["input_select", { name: "akku_modus", options: ["Automatik", "Laden aus Netz", "Entladen"] }],
  ["input_select", { name: "akku_kalibrierhilfe", options: ["Aus", "Nur beobachten", "Aktiv"] }],
  ["input_datetime", { name: "akku_kalibrierhilfe_zuletzt", has_date: true, has_time: true }],
  ["input_text", { name: "akku_kalibrierhilfe_werte", max: 120 }],
  ["input_boolean", { name: "akku_laden_halten" }],
  ["input_boolean", { name: "akku_bremse_eingriff" }],
  ["input_boolean", { name: "akku_kalibrierhilfe_eingriff" }],
  ["input_boolean", { name: "akku_halten_sperre_eingriff" }],
  ["input_select", { name: "akku_lastspitzen", options: ["Aus", "Nur beobachten", "Aktiv"] }],
  ["input_select", { name: "akku_einspeisen", options: ["Aus", "Nur beobachten", "Aktiv"] }],
  ["input_text", { name: "akku_lastspitzen_werte", max: 160 }],
  ["input_text", { name: "akku_einspeisen_werte", max: 160 }],
  ["input_text", { name: "akku_netzziel_merker", max: 160 }],
  ["input_number", { name: "akku_ladeleistung", min: 500, max: 5000, step: 100, mode: "slider", unit_of_measurement: "W" }],
  ["input_number", { name: "akku_ziel_ladestand", min: 10, max: 100, step: 5, mode: "slider", unit_of_measurement: "%" }],
  ["input_number", { name: "akku_hochstdauer", min: 0.5, max: 12, step: 0.5, mode: "slider", unit_of_measurement: "h" }],
  ["input_datetime", { name: "akku_steuerung_ende", has_date: true, has_time: true }],
  ["input_datetime", { name: "akku_handbetrieb_bis", has_date: true, has_time: true }],
];
for (const [dom, cfg] of HELFER) if (!(await zustand(`${dom}.${cfg.name}`))) await ha.callWS({ type: `${dom}/create`, ...cfg });
check("Helfer da", (await bis(async () => (await zustand(WERTE)) && (await zustand(NZM)) && (await zustand(K_WERTE)) && (await zustand(SPERRE)), 10000)) !== null);
const sensor = (id, v, unit) => ha.fetchWithAuth(`/api/states/${id}`, { method: "POST", headers: { "Content-Type": "application/json" },
  body: J({ state: String(v), attributes: unit ? { unit_of_measurement: unit } : {} }) });

async function optionen(schritt, eingabe) {
  let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: schritt });
  if (f.type !== "form") return f;
  return ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, eingabe);
}
const WR = { st_steuermodus: SM, st_netz_laden: NL, st_netz_entladen: NE, st_soc: SOC };
const steuerung = (stufe) => optionen("steuerung", { steuerung_stufe: stufe, steuerung_ziel: "mobile_app_testhandy", wechselrichter: WR, helfer: {},
  erweitert: { st_opt_auto: "auto", st_opt_laden: "charge_from_grid", st_opt_entladen: "discharge_to_grid", st_opt_sperren: "block_discharging" } });
// Zeitfenster: eine Stunde zurück bis drei Stunden vor (Ortszeit von HA)
const VON = await vorlage("{{ (now() - timedelta(hours=1)).strftime('%H:%M:00') }}");
const BIS_UHR = await vorlage("{{ (now() + timedelta(hours=3)).strftime('%H:%M:00') }}");
const EIGEN = { kh_leistung: P, kh_zelle_min: ZMIN, kh_spannung: UBAT, kh_tuerme: TUERME, kh_entladegrenze: EG };
const kalib = (stufe) => optionen("kalibrierhilfe", { kalib_stufe: stufe, entitaeten: EIGEN, einstellungen: { kh_start: VON, kh_ende: BIS_UHR } });
const netzziel = (stufe) => optionen("netzziel", { netzziel_stufe: stufe, wechselrichter: { nz_optimierung: OPT, nz_einspeisung: ZE }, sonne: { nz_prognose_min: 25 }, entitaeten: {} });
const stelle = (id, option) => svc("input_select", "select_option", { entity_id: id, option });
const aus = (id) => svc("input_boolean", "turn_off", { entity_id: id });
const meldungen = async (teil) => ((await zustand("sensor.nachbau_handy"))?.attributes.meldungen || []).filter((m) => (m.message || "").includes(teil));  // Meldungen gehen an das nachgebaute Handy
const zeilen = async (seit, teil) => (await logbuch(seit)).filter((m) => m.includes(teil));
const minute = async (n = 1) => { for (let i = 0; i < n; i++) await takt(5); };

// ---- Anfang: alles aus, Wechselrichter auf Automatik ----
for (const id of [STUFE, K_STUFE, F_STUFE]) await stelle(id, "Aus");
await stelle(MODUS, "Automatik"); for (const id of [HALTEN, BREMSE, KALIB, SPERRE]) await aus(id);
await svc("input_datetime", "set_datetime", { entity_id: ZULETZT, timestamp: 1700000000 });
await svc("input_text", "set_value", { entity_id: NZM, value: J({ w: 0, s: "", p: 0, k: 0, f: 0, b: 0, r: 0 }) });
await nachbau({ modus: "auto", soc: 20, optimierung: "auto", einspeisung: 20 });
for (const [id, v, e] of [[P, 500, "W"], [ZMIN, 3.25, "V"], [UBAT, 400, "V"], [TUERME, 2]]) await sensor(id, v, e);
await svc("nachbau_handy", "leeren");
check("Akku-Steuerung aktiv", (await steuerung("aktiv")).type === "create_entry");

// ---- 1) Kalibrierhilfe: Die Entladeleistung kommt nicht an ----
await nachbau({ verzoegern: { entladegrenze: 86400 }, alt: { [KALIB]: 7200, [HALTEN]: 7200 }, liste_leeren: true });
check("Kalibrierhilfe aktiv", (await kalib("aktiv")).type === "create_entry"); await sleep(1500);
const t1 = await haJetzt(), NIMMT = "nimmt die Entladeleistung nicht an";
await stelle(STUFE, "Aktiv"); await minute(2);
check("1: begrenzt, aber die Entladebegrenzung bleibt auf 12800 W", (await wert(KALIB)) === "on" && (await wert(EG)) === "12800.0" && (await wert(SM)) === "discharge_limit",
  J([await wert(KALIB), await wert(EG), await wert(SM)]));
check("1: noch keine Meldung", !(await zeilen(t1, NIMMT)).length && !(await meldungen(NIMMT)).length);
await nachbau({ alt: { [KALIB]: 9.5 * 60 } }); await minute(4);
const m1 = await meldungen(NIMMT), z1 = await zeilen(t1, NIMMT);
check("1: eine Meldung mit 1300 W und 12800 W", m1.length === 1 && m1[0].message.includes("1300 W") && m1[0].message.includes("12800 W"), J(m1.map((m) => m.message)));
check("1: genau einmal im Logbuch", z1.length === 1, J(z1));
check("1: gelöst wird nicht", (await wert(KALIB)) === "on" && (await wert(SM)) === "discharge_limit");
await stelle(STUFE, "Aus"); check("1: Stufe aus löst", (await bis(async () => (await wert(KALIB)) === "off" && (await wert(SM)) === "auto", 90000)) !== null, J([await wert(KALIB), await wert(SM)]));
await nachbau({ verzoegern: {} }); check("Kalibrierhilfe aus", (await kalib("aus")).type === "create_entry");

// ---- 2) Spitzen kappen: fremder Zielwert ----
check("Netzziel aktiv", (await netzziel("aktiv")).type === "create_entry");
const t2 = await haJetzt(), WARTET = "wartet: Im Eigenverbrauch steht ein eigener Zielwert", mk = async () => JSON.parse(await wert(NZM));
await nachbau({ optimierung: "manual", einspeisung: -500, liste_leeren: true });
await svc("input_text", "set_value", { entity_id: K_WERTE, value: J({ ka: 1, k: [[30, 300], [20, 600], [10, 900]], m: [Number(await vorlage("{{ now().month }}"))] }) });
await stelle(K_STUFE, "Aktiv");
check("2: merkt sich den Beginn", (await bis(async () => (await mk()).r > 1, 150000)) !== null, await wert(NZM));
check("2: noch keine Meldung", !(await zeilen(t2, WARTET)).length);
await svc("input_text", "set_value", { entity_id: NZM, value: J({ ...(await mk()), r: (await epoch()) - 601 }) });
check("2: nach 10 Minuten gemeldet (r = 1)", (await bis(async () => (await mk()).r === 1, 150000)) !== null, await wert(NZM));
await minute(3);
const m2 = await meldungen(WARTET), z2 = await zeilen(t2, WARTET);
check("2: eine Meldung mit −500 W", m2.length === 1 && m2[0].message.startsWith("Das Spitzenkappen wartet") && /[-−]500 W/.test(m2[0].message), J(m2.map((m) => m.message)));
check("2: genau einmal im Logbuch", z2.length === 1, J(z2));
check("2: der fremde Wert bleibt", (await wert(OPT)) === "manual" && (await wert(ZE)) === "-500.0" && !(await geschrieben()).length, J(await geschrieben()));
await nachbau({ optimierung: "auto", einspeisung: 20 });
check("2: auf „Automatisch“ gestellt → es kappt", (await bis(async () => (await wert(OPT)) === "manual" && (await mk()).w !== 0, 150000)) !== null, await wert(NZM));
await stelle(K_STUFE, "Aus"); check("2: Stufe aus räumt auf", (await bis(async () => (await wert(OPT)) === "auto" && (await mk()).w === 0, 150000)) !== null, await wert(NZM));
check("Netzziel aus", (await netzziel("aus")).type === "create_entry");

// ---- 3) Akku-Steuerung: vergessene Entladesperre ----
const t3 = await haJetzt(), GESPERRT = "seit 6 Stunden gesperrt";
await nachbau({ modus: "block_discharging" });
let jetzt = await epoch(); if (300 - (jetzt % 300) < 20) { await sleep(30000); jetzt = await epoch(); }
await nachbau({ alt: { [SM]: jetzt - ((Math.floor(jetzt / 300) + 1 - 73) * 300 + 20) }, liste_leeren: true });
check("3: noch keine Meldung", !(await zeilen(t3, GESPERRT)).length);
await sleep((300 - ((await epoch()) % 300) + 15) * 1000);
const m3 = await meldungen(GESPERRT);
check("3: Meldung beim nächsten Takt", m3.length === 1 && m3[0].message.includes(GESPERRT) && m3[0].message.includes("block_discharging"), J(m3.map((m) => m.message)));
await sleep(301000);
check("3: einen Takt später nicht noch einmal", (await zeilen(t3, GESPERRT)).length === 1 && (await meldungen(GESPERRT)).length === 1, J(await zeilen(t3, GESPERRT)));
check("3: gelöst wird nicht", (await wert(SM)) === "block_discharging" && !(await geschrieben()).length, J([await wert(SM), await geschrieben()]));
await nachbau({ modus: "auto" }); await steuerung("aus");
console.log(`${ok} bestanden, ${fail} fehlgeschlagen – HA ${(await ha.callWS({ type: "get_config" })).version}`); process.exit(fail ? 1 : 0);
