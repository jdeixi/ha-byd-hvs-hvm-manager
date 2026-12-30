// Baustein 4 im Wegwerf-HA (Z-035): „Lastspitzen“ der Integration mit den Helfern von 1.x und der Akku-Steuerung von 2.0.
//   sh dev/wegwerf_ha.sh <Ordner> start mit-alt ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_lastspitzen_ha.mjs <Ordner>
// Prüft: Stufe aus tut nichts, Dialog „Lastspitzen“ (Pflichtfelder, gespeichert), Probelauf „Nur beobachten“ (nur „würde“
// am Wechselrichter, Merker und Monatsspitzen still), ganzer Ablauf aktiv (begrenzt auf 1100 W, Stufen-Helfer „Aus“ → 2000 W
// zurück, wieder „Aktiv“ → 1100 W, Ende der Ladung → Merker g 0), Monatsspitze an der nächsten Viertelstunde (Monat und
// Uhrzeit in Ortszeit wie timestamp_custom), Hinweise „zählt niemand“ und „bleibt begrenzt“, handgeschriebene alte
// Automation (nur beobachten, Hinweis). Zum Schluss derselbe Ablauf mit dem Blueprint von 1.x: gleiche Schreibvorgänge am
// Wechselrichter, gleiches Logbuch. Der Test rechnet die Welt selbst: Netzleistung = Haus (800 W) + Netz-Ladeleistung beim
// Laden aus dem Netz, der Bezugszähler zählt sie hoch. Dauert 25–40 Minuten (wartet einmal auf den Beginn einer Viertelstunde).
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";

// Blueprints von 1.x aus einem festen Commit, nie aus dem Arbeitsbaum (dort arbeitet der Tab „Entwicklung“)
const BP_COMMIT = process.env.BP_COMMIT || "4d2dc37"; // Paket 1.79.7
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
const alle = () => ha.callWS({ type: "get_states" });
const zustand = async (id) => (await alle()).find((s) => s.entity_id === id);
const wert = async (id) => (await zustand(id))?.state;
const bis = async (fn, ms = 15000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { const v = await fn(); if (v) return v; await sleep(500); } return null; };
const nachbau = (d) => svc("fronius_modbus", "nachbau_setzen", d);
const logbuch = async (seit) => (await ha.callWS({ type: "logbook/get_events", start_time: seit })).map((e) => e.message || "");
const vorlage = async (t) => (await (await ha.fetchWithAuth("/api/template", { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ template: t }) })).text()).trim();
const haJetzt = () => vorlage("{{ utcnow().isoformat() }}");
const haTs = async () => Number(await vorlage("{{ now().timestamp() | int }}"));
const schreiben = async () => ((await zustand("sensor.nachbau_wr_schreiben"))?.attributes?.liste || []).map(([was, w]) => `${was}=${w}`);

const SM = "select.nachbau_wr_speicher_steuermodus", NL = "number.nachbau_wr_netz_ladeleistung";
const NE = "number.nachbau_wr_netz_entladeleistung", SOC = "sensor.nachbau_wr_ladestand";
const MODUS = "input_select.akku_modus", ZIEL = "input_number.akku_ziel_ladestand", LEISTUNG = "input_number.akku_ladeleistung";
const DAUER = "input_number.akku_hochstdauer", ENDE = "input_datetime.akku_steuerung_ende";
const STUFE = "input_select.akku_lastspitzen", WERTE = "input_text.akku_lastspitzen_werte";
const MONATE = "input_text.akku_lastspitzen_monate", MERKER = "input_text.akku_lastspitzen_merker";
const S_STUFE = "input_select.akku_netzladen_sanft", S_MERKER = "input_text.akku_netzladen_sanft_merker";
const Z = "sensor.test_netz_bezug", P = "sensor.test_netzleistung";

// ---- Vorbereitung: 1.x aus, Eintrag, Helfer wie in 1.x ----
for (const alt of await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_logger" })) {
  if (!alt.disabled_by) await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
}
const eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);
const diagAlle = async () => (await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${eintrag.entry_id}`)).json()).data;
const diag = async () => (await diagAlle()).lastspitzen;

const HELFER = [  // wie fronius-gen24/akku_steuerung_helfer.yaml von 1.x
  ["input_select", { name: "akku_modus", options: ["Automatik", "Laden aus Netz", "Entladen"] }],
  ["input_select", { name: "akku_lastspitzen", options: ["Aus", "Nur beobachten", "Aktiv"] }],
  ["input_select", { name: "akku_netzladen_sanft", options: ["Aus", "Nur beobachten", "Aktiv"] }],
  ["input_number", { name: "akku_ladeleistung", min: 500, max: 12800, step: 100 }],
  ["input_number", { name: "akku_ziel_ladestand", min: 10, max: 100, step: 5 }],
  ["input_number", { name: "akku_hochstdauer", min: 0.5, max: 12, step: 0.5 }],
  ["input_datetime", { name: "akku_steuerung_ende", has_date: true, has_time: true }],
  ["input_text", { name: "akku_lastspitzen_werte", max: 255 }],
  ["input_text", { name: "akku_lastspitzen_monate", max: 255 }],
  ["input_text", { name: "akku_lastspitzen_merker", max: 100 }],
  ["input_text", { name: "akku_netzladen_sanft_merker", max: 100 }],
];
for (const [dom, cfg] of HELFER) {
  if (!(await zustand(`${dom}.${cfg.name}`))) await ha.callWS({ type: `${dom}/create`, ...cfg });
}
check("Helfer wie in 1.x da", (await bis(async () => (await zustand(STUFE)) && (await zustand(MONATE)) && (await zustand(MERKER))
  && (await zustand(S_MERKER)) && (await zustand(ENDE)), 10000)) !== null);
const tz = (await ha.callWS({ type: "get_config" })).time_zone;
check("Zeitzone nicht UTC (sonst prüft die Ortszeit der Monatsspitze nichts)", tz && tz !== "UTC", tz);

// ---- die Welt: Haus 800 W, beim Laden aus dem Netz kommt die Netz-Ladeleistung dazu; Zähler in kWh (drei Stellen) ----
const HAUS = 800;
let kwh = 12345.678, physikAn = true, physikFehler = 0;
const sensor = (id, v, attrs) => ha.fetchWithAuth(`/api/states/${id}`, { method: "POST", headers: { "Content-Type": "application/json" },
  body: J({ state: String(v), attributes: attrs }) });
async function physik() {
  let letzte = Date.now();
  while (physikAn) {
    try {
      const st = await alle();
      const g = (id) => st.find((s) => s.entity_id === id)?.state;
      const jetzt = Date.now(), dt = (jetzt - letzte) / 1000;
      letzte = jetzt;
      const nl = Number(g(NL));
      const p = HAUS + (g(MODUS) === "Laden aus Netz" && g(SM) === "charge_from_grid" && Number.isFinite(nl) ? nl : 0);
      kwh += Math.max(p, 0) * dt / 3600000;
      await sensor(P, Math.round(p).toFixed(1), { unit_of_measurement: "W", device_class: "power", state_class: "measurement" });
      await sensor(Z, kwh.toFixed(3), { unit_of_measurement: "kWh", device_class: "energy", state_class: "total_increasing" });
    } catch { physikFehler++; }
    await sleep(1000);
  }
}
const physikLauf = physik();
await bis(async () => (await zustand(Z)) && (await zustand(P)), 10000);

async function optionen(schritt, eingabe) {
  let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: schritt });
  if (f.type !== "form") return f;
  return ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, eingabe);
}
const WR = { st_steuermodus: SM, st_netz_laden: NL, st_netz_entladen: NE, st_soc: SOC };
const steuerung = (stufe) => optionen("steuerung", { steuerung_stufe: stufe, steuerung_ziel: "mobile_app_testhandy", wechselrichter: WR, helfer: {},
  erweitert: { st_opt_auto: "auto", st_opt_laden: "charge_from_grid", st_opt_entladen: "discharge_to_grid", st_opt_sperren: "block_discharging" } });
const lastspitzen = (stufe, netz = { sp_zaehler: Z, sp_netzleistung: P }) => optionen("lastspitzen", { lastspitzen_stufe: stufe, netz, entitaeten: {} });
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
const lsZeilen = (log) => log.filter((m) => /^(begrenzt|würde das Laden)/.test(m));
const nl = async () => Number(await wert(NL));
const vorschlag = (schema, name) => { for (const x of schema || []) { if (x.name === name) return x.description?.suggested_value ?? x.default; const y = vorschlag(x.schema, name); if (y !== undefined) return y; } return undefined; };
// Merker so, dass der erste Lauf die volle Obergrenze frei hat (Zähler 30 Wh unter dem Merker) und die Viertelstunde gilt
const merkerSetzen = async (g = 0) => {
  const t = await haTs();
  await svc("input_text", "set_value", { entity_id: MERKER, value: J({ t, e: Math.round(kwh * 10000 + 300) / 10, g }) });
  return t;
};

async function ruhe() {  // keine Ladung, Stufen-Helfer „Aktiv“, Obergrenze 2000 W, 2000 W, Sanft aus, Merker leer
  await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
  await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
  await svc("input_select", "select_option", { entity_id: S_STUFE, option: "Aus" });
  await svc("input_text", "set_value", { entity_id: WERTE, value: J({ l: 2000 }) });
  await svc("input_text", "set_value", { entity_id: S_MERKER, value: "" });
  await svc("input_number", "set_value", { entity_id: ZIEL, value: 100 });
  await svc("input_number", "set_value", { entity_id: LEISTUNG, value: 2000 });
  await svc("input_number", "set_value", { entity_id: DAUER, value: 2 });
  await nachbau({ fehler: false, weg: false, soc: 50 });
  await bis(async () => (await wert(SM)) === "auto", 30000);
  await sleep(1500);
  await svc("input_text", "set_value", { entity_id: MERKER, value: "" });
  await nachbau({ liste_leeren: true });
}
async function laden() {  // „Laden aus Netz“ über die Akku-Steuerung von 2.0: Steuermodus und 2000 W; Netzleistung 2800 W
  await svc("input_select", "select_option", { entity_id: MODUS, option: "Laden aus Netz" });
  return bis(async () => (await wert(SM)) === "charge_from_grid" && (await nl()) === 2000 && (await wert(P)) === "2800.0", 60000);
}
const LOS = "begrenzt das Laden aus dem Netz: 2000 → 1100 W · Netzbezug 2800 W, Obergrenze 2000 W";
const ZURUECK = "begrenzt nicht mehr · Netz-Ladeleistung wieder 2000 W";

// sauber anfangen
for (const id of ["test_alte_lastspitzen", "test_hand_lastspitzen"]) await ha.fetchWithAuth(`/api/config/automation/config/${id}`, { method: "DELETE" });
check("Akku-Steuerung von 2.0 aktiv", (await steuerung("aktiv")).type === "create_entry");
await lastspitzen("aus");
await svc("input_text", "set_value", { entity_id: MONATE, value: "" });
await ruhe();

// ---- 1) Stufe „aus“: nichts läuft, die Leistung bleibt ----
let d = await diag();
check("Stufe aus: Lastspitzen läuft nicht", d && d.laeuft === false && d.stufe === "aus", J(d));
const t1 = await haJetzt();
check("Laden aus Netz über die Steuerung: 2000 W, Netzleistung 2800 W", (await laden()) !== null, J({ sm: await wert(SM), nl: await wert(NL), p: await wert(P) }));
await sleep(70000);
check("Stufe aus: nach 70 s weiter 2000 W, Merker leer, kein Logbuch", (await nl()) === 2000 && (await wert(MERKER)) === ""
  && lsZeilen(await logbuch(t1)).length === 0, J({ nl: await wert(NL), m: await wert(MERKER), log: lsZeilen(await logbuch(t1)) }));
await ruhe();

// ---- 2) Dialog „Lastspitzen“ ----
let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
check("Menü hat „Lastspitzen“", (f.menu_options || []).includes("lastspitzen"), J(f.menu_options));
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "lastspitzen" });
check("Dialog zeigt sich (alte: –)", f.type === "form" && f.description_placeholders?.alte_ls === "–", J(f.description_placeholders));
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { lastspitzen_stufe: "aktiv", netz: { sp_netzleistung: P }, entitaeten: {} });
check("Dialog: aktiv ohne Zähler → Fehler „unvollständig“", f.type === "form" && f.errors?.base === "lastspitzen_unvollstaendig", J(f.errors));
check("Dialog: Stufe aus mit Zähler und Netzleistung", (await lastspitzen("aus")).type === "create_entry");
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "lastspitzen" });
check("Dialog: Zähler, Netzleistung gespeichert, Helfer mit Vorgabe", vorschlag(f.data_schema, "sp_zaehler") === Z
  && vorschlag(f.data_schema, "sp_netzleistung") === P && vorschlag(f.data_schema, "sp_monate") === MONATE
  && vorschlag(f.data_schema, "sp_merker") === MERKER,
  J({ z: vorschlag(f.data_schema, "sp_zaehler"), p: vorschlag(f.data_schema, "sp_netzleistung"), m: vorschlag(f.data_schema, "sp_monate") }));
await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { lastspitzen_stufe: "aus", netz: { sp_zaehler: Z, sp_netzleistung: P }, entitaeten: {} });

// ---- 3) Probelauf „Nur beobachten“: nur „würde“ am Wechselrichter, Merker und Monatsspitzen still ----
check("Dialog: Lastspitzen beobachten", (await lastspitzen("beobachten")).type === "create_entry");
await sleep(1500);
d = await diag();
check("Beobachten: läuft, wirksam beobachten", d.laeuft && d.wirksam === "beobachten", J(d));
const t3 = await haJetzt();
await laden();
await merkerSetzen();
const m3 = await wert(MERKER);
const nm = async (id) => (await zustand(id)).attributes.friendly_name || id;
const nNL = await nm(NL), nMERKER = await nm(MERKER), nMONATE = await nm(MONATE);
const wuerde = (log) => log.filter((m) => m.startsWith("Nur beobachten – würde"));
check("Probelauf: „würde Netz-Ladeleistung auf „1100“ stellen“ und „begrenzt … 2000 → 1100 W“",
  (await bis(async () => { const l = await logbuch(t3); return wuerde(l).some((m) => m.includes(`würde ${nNL} auf „1100“`)) && lsZeilen(l).includes(`${LOS} (nur beobachtet)`); }, 70000)) !== null,
  J(await logbuch(t3)));
await sleep(65000);  // der Schatten sinkt weiter (die echte Netzleistung antwortet nicht) – ohne neues „begrenzt“
const log3 = await logbuch(t3);
check("Probelauf: genau ein „begrenzt“, kein „würde Merker/Monatsspitzen“", lsZeilen(log3).length === 1
  && !wuerde(log3).some((m) => m.includes(nMERKER) || m.includes(nMONATE)), J(log3));
check("Probelauf: Wechselrichter und Merker unberührt", (await nl()) === 2000 && (await wert(MERKER)) === m3
  && J(await schreiben()) === J(["steuermodus=charge_from_grid", "netz_ladeleistung=2000"]),
  J({ nl: await wert(NL), m: await wert(MERKER), w: await schreiben() }));
await lastspitzen("aus");
await ruhe();

// ---- 4) Aktiv: ganzer Ablauf ----
check("Dialog: Lastspitzen aktiv", (await lastspitzen("aktiv")).type === "create_entry");
await sleep(1500);
d = await diag();
check("Aktiv: wirksam aktiv", d.wirksam === "aktiv", J(d));
async function ablauf() {  // derselbe Ablauf für 2.0 und 1.x; gibt die Zwischenstände zurück
  const s = {};
  s.geladen = (await laden()) !== null;
  s.t = await merkerSetzen();
  s.los = (await bis(async () => (await nl()) === 1100, 70000)) !== null;
  s.g1 = (await merker())?.g;
  await sleep(2000);
  await svc("input_select", "select_option", { entity_id: STUFE, option: "Aus" });
  s.zurueck = (await bis(async () => (await nl()) === 2000 && (await merker())?.g === 0, 70000)) !== null;
  await sleep(2000);
  await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
  s.wieder = (await bis(async () => (await nl()) === 1100, 70000)) !== null;
  s.g2 = (await merker())?.g;
  await sleep(2000);
  await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
  s.ende = (await bis(async () => (await wert(SM)) === "auto" && (await merker())?.g === 0, 70000)) !== null;
  await sleep(2000);
  s.schreiben = await schreiben();
  return s;
}
const t4 = await haJetzt();
const s4 = await ablauf();
check("Aktiv: Laden aus Netz mit 2000 W", s4.geladen);
check("begrenzt auf 1100 W, Merker g 1100", s4.los && s4.g1 === 1100, J(s4));
check("Stufen-Helfer „Aus“: 2000 W zurück, Merker g 0", s4.zurueck);
check("wieder „Aktiv“: 1100 W", s4.wieder && s4.g2 === 1100, J(s4));
check("Ende der Ladung: auto, Merker g 0", s4.ende, J({ sm: await wert(SM), m: await wert(MERKER) }));
const log4 = lsZeilen(await logbuch(t4));
check("Logbuch: begrenzt, nicht mehr, begrenzt", J(log4) === J([LOS, ZURUECK, LOS]), J(log4));
check("Wechselrichter: genau diese Schreibvorgänge", J(s4.schreiben) === J(["steuermodus=charge_from_grid", "netz_ladeleistung=2000",
  "netz_ladeleistung=1100", "netz_ladeleistung=2000", "netz_ladeleistung=1100", "steuermodus=auto"]), J(s4.schreiben));

// ---- 5) Monatsspitze an der nächsten Viertelstunde (Monat und Uhrzeit in Ortszeit) ----
const q4 = Math.floor(s4.t / 900) * 900;
const marke = async (q) => vorlage(`{{ ${q} | timestamp_custom('%y%m') }}:x:{{ ${q} | timestamp_custom('%d%H%M') }}`);
const erwartet = [await marke(q4), await marke(q4 + 900)];
const bisQ = Math.max(0, (q4 + 1800 + 200) - (await haTs()));
console.log(`  (warte bis ${Math.round(bisQ / 60)} min auf die Monatsspitze; erwartet ${erwartet.join(" oder ")})`);
const monate = await bis(async () => { const v = await wert(MONATE); return v ? v : null; }, bisQ * 1000);
const teile = (monate || "").split(":");
check("Monatsspitze eingetragen: JJMM:kW:TTHHMM der gemessenen Viertelstunde (Ortszeit)", !!monate && teile.length === 3
  && erwartet.includes(`${teile[0]}:x:${teile[2]}`) && Number(teile[1]) > 0.5 && Number(teile[1]) < 3.5, J({ monate, erwartet }));
// 1.x B-265: gleich sichern, nicht erst mit den 15 Minuten von Home Assistant
const platte = () => { try { return JSON.parse(fs.readFileSync(path.join(dir, ".storage", "core.restore_state"), "utf8")).data.find((x) => x.state.entity_id === MONATE)?.state.state; } catch { return undefined; } };
check("Monatsspitze steht wenige Sekunden später auf der Platte", (await bis(async () => platte() === monate, 8000)) !== null, J({ monate, platte: platte() }));
check("Monatsspitze: Merker auf die neue Viertelstunde", ((await merker())?.t || 0) >= q4 + 900, J(await merker()));

// ---- 6) Hinweise: „zählt niemand“ und „bleibt begrenzt“ ----
check("Dialog: Lastspitzen beobachten (niemand zählt)", (await lastspitzen("beobachten")).type === "create_entry");
check("Hinweis „Monatsspitze zählt niemand“", (await bis(async () => issue("lastspitzen_zaehlt_nicht"), 200000)) !== null,
  J((await diagAlle()).hinweise));
await laden();
await merkerSetzen(1100);
// gespeicherte Einstellungen stoßen die Prüfung an (sonst erst im 15-Minuten-Takt); „aus“ zählt wie „beobachten“ als niemand
check("Dialog: Lastspitzen aus (niemand führt nach)", (await lastspitzen("aus")).type === "create_entry");
check("Hinweis „Netz-Ladeleistung bleibt begrenzt“ (Merker g 1100, lädt aus dem Netz)",
  (await bis(async () => issue("lastspitzen_haengt"), 200000)) !== null, J((await diagAlle()).hinweise));
check("Dialog: Lastspitzen aktiv", (await lastspitzen("aktiv")).type === "create_entry");
check("aktiv: beide Hinweise weg", (await bis(async () => !(await issue("lastspitzen_haengt")) && !(await issue("lastspitzen_zaehlt_nicht")), 200000)) !== null,
  J((await diagAlle()).hinweise));
check("aktiv: stellt nach (Merker g 1100 → 1100 W)", (await bis(async () => (await nl()) === 1100, 70000)) !== null, await wert(NL));
await ruhe();

// ---- 7) Handgeschriebene alte Automation an: 2.0 beobachtet, Hinweis unter „Reparaturen“ ----
check("handgeschriebene angelegt", (await automation("test_hand_lastspitzen", { alias: "Test Hand Lastspitzen",
  triggers: [{ trigger: "state", entity_id: SOC }], conditions: [{ condition: "template", value_template: "{{ false }}" }],
  actions: [{ action: "input_text.set_value", target: { entity_id: MERKER }, data: { value: "" } }] })) === 200);
const HAND = "automation.test_hand_lastspitzen";
check("handgeschriebene an", (await automationAn(HAND, "test_hand_lastspitzen")) !== null, J(await zustand(HAND)));
check("handgeschriebene an: 2.0 wirksam beobachten", (await bis(async () => { const x = await diag(); return x.wirksam === "beobachten" && x.alte_an === 1; }, 10000)) !== null,
  J(await diag()));
check("Hinweis „Lastspitzen läuft noch“", (await bis(async () => issue("lastspitzen_doppelt"), 200000)) !== null, J((await diagAlle()).hinweise));
check("Hinweis nennt die handgeschriebene", ((await issue("lastspitzen_doppelt"))?.translation_placeholders?.lastspitzen_links || "").includes(HAND));
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "lastspitzen" });
check("Dialog nennt sie („Gerade an“)", (f.description_placeholders?.alte_ls || "").includes(HAND), J(f.description_placeholders));
await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { lastspitzen_stufe: "aktiv", netz: { sp_zaehler: Z, sp_netzleistung: P }, entitaeten: {} });
await svc("automation", "turn_off", { entity_id: HAND });
check("handgeschriebene aus: Hinweis weg", (await bis(async () => !(await issue("lastspitzen_doppelt")), 30000)) !== null);
check("handgeschriebene aus: wirksam aktiv", (await diag()).wirksam === "aktiv", J(await diag()));
await ha.fetchWithAuth("/api/config/automation/config/test_hand_lastspitzen", { method: "DELETE" });

// ---- 8) Derselbe Ablauf wie 4) mit dem Blueprint von 1.x: gleiche Schreibvorgänge, gleiches Logbuch ----
await lastspitzen("aus");
await ruhe();
fs.mkdirSync(BP, { recursive: true });
fs.writeFileSync(path.join(BP, "fronius_akku_lastspitzen.yaml"), bp1x("fronius_akku_lastspitzen.yaml"));
await svc("automation", "reload");
const EIN = { import_entity: Z, grid_power_entity: P, storage_mode_entity: SM, grid_charge_entity: NL, option_charge: "charge_from_grid",
  stage_entity: STUFE, values_entity: WERTE, months_entity: MONATE, memo_entity: MERKER, mode_entity: MODUS, power_entity: LEISTUNG,
  soft_stage_entity: S_STUFE, soft_memo_entity: S_MERKER };
check("alte Automation angelegt", (await automation("test_alte_lastspitzen", { alias: "Test alte Lastspitzen",
  use_blueprint: { path: "test/fronius_akku_lastspitzen.yaml", input: EIN } })) === 200);
const ALT = "automation.test_alte_lastspitzen";
check("alte Automation an", (await automationAn(ALT, "test_alte_lastspitzen")) !== null, J(await zustand(ALT)));
check("Dialog: aus ohne Zähler und Netzleistung", (await lastspitzen("aus", {})).type === "create_entry");  // dann schlägt er die der alten Automation vor
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "lastspitzen" });
check("Dialog: Vorgaben aus der alten Automation (Zähler, Netzleistung)", vorschlag(f.data_schema, "sp_zaehler") === Z
  && vorschlag(f.data_schema, "sp_netzleistung") === P && (f.description_placeholders?.alte_ls || "").includes(ALT),
  J({ z: vorschlag(f.data_schema, "sp_zaehler"), p: vorschlag(f.data_schema, "sp_netzleistung"), alte: f.description_placeholders }));
await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { lastspitzen_stufe: "aus", netz: { sp_zaehler: Z, sp_netzleistung: P }, entitaeten: {} });
const t8 = await haJetzt();
const s8 = await ablauf();
const ohneZeit = (s) => ({ ...s, t: 0 });
check("1.x: gleiche Zwischenstände wie 2.0", J(ohneZeit(s8)) === J(ohneZeit(s4)), J({ bp: s8, neu: s4 }));
check("1.x: gleiches Logbuch wie 2.0", J(lsZeilen(await logbuch(t8))) === J(log4), J({ bp: lsZeilen(await logbuch(t8)), neu: log4 }));
await svc("automation", "turn_off", { entity_id: ALT });
await ruhe();

// ---- aufräumen ----
await ha.fetchWithAuth("/api/config/automation/config/test_alte_lastspitzen", { method: "DELETE" });
fs.rmSync(path.join(BP, "fronius_akku_lastspitzen.yaml"), { force: true });
await svc("automation", "reload");
await lastspitzen("aus");
await steuerung("aus");
physikAn = false;
await physikLauf;
check("Welt lief ohne Fehler", physikFehler === 0, physikFehler);
ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
