// Winter-Schonung, Ausgleichs-Halten und Ladesperre („Modul nachrüsten“) zusammen mit Vollladen und „Entladen“ von Hand im Wegwerf-HA
// (Z-052 bis Z-054, 1.x B-131 bis B-133): Endet das Halten, während aus dem Netz geladen oder entladen wird, darf das alte Ziel erst
// danach zurückkommen, sonst hört das Laden beim alten Ziel auf bzw. endet „Entladen“ sofort. Steuerung, Laden & Halten, Ladesperre,
// Winter-Schonung, Ausgleichs-Halten und Vollladen von 2.0 laufen echt.
//   sh dev/wegwerf_ha.sh <Ordner> start mit-alt ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_halten_vollladen_ha.mjs <Ordner> [Fälle]
// Fälle: winter_voll, winter_neustart (HA startet beim Vollladen neu), winter_ohne (kein Vollladen fällig), ausgleich_voll, ausgleich_hand
// (gleich danach von Hand „Laden aus Netz“), ausgleich_ohne; „Entladen“ von Hand: ausgleich_entladen, winter_entladen,
// ausgleich_geaendert (Ziel dabei selbst geändert); Ladesperre: ls_voll, ls_entladen, ls_zuvor („Entladen“ schon vor dem Ende),
// ls_neustart. Den laufenden Durchgang von Winter-Schonung und Ausgleichs-Halten stellt der Test über den Merker her, so wie ihn die
// Funktion schreibt. Alle Fälle gut 2½ Stunden; „…_neustart“ startet den Container neu (HA_CONTAINER).
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CONTAINER = process.env.HA_CONTAINER || "zwei-null-ha";
const NEU = "byd_hvs_manager";
const [dir, ...wahl] = process.argv.slice(2);
if (!dir) { console.error("Ordner des Wegwerf-HA fehlt"); process.exit(2); }
let ok = 0, fail = 0, ha;
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} ${name}${info !== "" ? `  (${info})` : ""}`); return cond; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const J = (x) => JSON.stringify(x);

async function verbinden() {
  for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 180) process.exit(2); await sleep(1000); }
  for (let i = 0; ; i++) { try { ha = await haTest(dir); break; } catch (e) { if (i > 20) throw e; await sleep(3000); } }
  for (let i = 0; i < 120; i++) { if ((await ha.callWS({ type: "get_config" })).state === "RUNNING") break; await sleep(1000); }
}
await verbinden();
console.log("HA", (await ha.callWS({ type: "get_config" })).version);
const svc = (domain, service, service_data = {}) => ha.callWS({ type: "call_service", domain, service, service_data });
const zustand = async (id) => (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id === id);
const nachbau = (d) => svc("fronius_modbus", "nachbau_setzen", d);
const vorlage = async (t) => (await (await ha.fetchWithAuth("/api/template", { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ template: t }) })).text()).trim();

for (const alt of await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_logger" }))
  if (!alt.disabled_by) await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
const eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);

const RES = "number.nachbau_wr_notstromreserve";
const E = { w_stufe: "input_select.akku_winter_schonung", w_merker: "input_text.akku_winter_schonung_merker",
  a_stufe: "input_select.akku_ausgleich", a_merker: "input_text.akku_ausgleich_merker",
  halten: "input_boolean.akku_laden_halten", bis: "input_datetime.akku_halten_bis", vorher: "input_number.akku_halten_reserve_vorher",
  modus: "input_select.akku_modus", ziel: "input_number.akku_ziel_ladestand", voll: "input_select.akku_vollladen",
  eingriff: "input_boolean.akku_vollladen_eingriff", vm: "input_text.akku_vollladen_merker", res: RES,
  flag: "input_boolean.akku_halten_ladesperre", lsm: "input_boolean.akku_ladesperre_eingriff", zv: "input_number.akku_halten_ziel_vorher",
  wr: "select.nachbau_wr_speicher_steuermodus" };
const VW = "input_text.akku_vollladen_werte", VL = "input_datetime.akku_zuletzt_voll", VS = "input_datetime.akku_vollladen_aussetzen";
const STUFEN = ["Aus", "Nur beobachten", "Aktiv"];
for (const [dom, cfg] of [  // wie fronius-gen24/akku_steuerung_helfer.yaml von 1.x
  ["input_select", { name: "akku_modus", options: ["Automatik", "Laden aus Netz", "Entladen"] }],
  ["input_number", { name: "akku_ladeleistung", min: 500, max: 12800, step: 100, unit_of_measurement: "W" }],
  ["input_number", { name: "akku_ziel_ladestand", min: 10, max: 100, step: 5, unit_of_measurement: "%" }],
  ["input_number", { name: "akku_hochstdauer", min: 0.5, max: 12, step: 0.5, unit_of_measurement: "h" }],
  ["input_datetime", { name: "akku_steuerung_ende", has_date: true, has_time: true }],
  ["input_datetime", { name: "akku_handbetrieb_bis", has_date: true, has_time: true }],
  ["input_boolean", { name: "akku_laden_halten" }], ["input_boolean", { name: "akku_halten_sperre_eingriff" }],
  ["input_boolean", { name: "akku_bremse_eingriff" }], ["input_boolean", { name: "akku_halten_ladesperre" }],
  ["input_boolean", { name: "akku_ladesperre_eingriff" }],
  ["input_number", { name: "akku_halten_ziel_vorher", min: 0, max: 100, step: 1, mode: "box" }],
  ["input_number", { name: "akku_halten_reserve_vorher", min: 0, max: 100, step: 1, mode: "box" }],
  ["input_datetime", { name: "akku_halten_bis", has_date: true, has_time: true }],
  ["input_select", { name: "akku_winter_schonung", options: STUFEN }], ["input_text", { name: "akku_winter_schonung_merker", max: 120 }],
  ["input_text", { name: "akku_winter_schonung_werte", max: 120 }], ["input_boolean", { name: "akku_kalibrierhilfe_eingriff" }],
  ["input_select", { name: "akku_ausgleich", options: STUFEN }], ["input_text", { name: "akku_ausgleich_merker", max: 255 }],
  ["input_select", { name: "akku_vollladen", options: ["Aus", "Nur erinnern", "Aktiv"] }],
  ["input_number", { name: "akku_vollladen_tage", min: 1, max: 60, step: 1, mode: "box" }],  // wie 1.x ab 1.70.0 (B-155: ab 1 Tag)
  ["input_datetime", { name: "akku_zuletzt_voll", has_date: true, has_time: true }],
  ["input_boolean", { name: "akku_vollladen_eingriff" }], ["input_text", { name: "akku_vollladen_merker", max: 200 }],
  ["input_datetime", { name: "akku_vollladen_aussetzen", has_date: true, has_time: true }],
  ["input_text", { name: "akku_vollladen_werte", max: 255 }],
]) if (!(await zustand(`${dom}.${cfg.name}`))) await ha.callWS({ type: `${dom}/create`, ...cfg });
await sleep(1500);

const lage = async () => { const S = Object.fromEntries((await ha.callWS({ type: "get_states" })).map((x) => [x.entity_id, x.state]));
  return Object.fromEntries(Object.entries(E).map(([k, e]) => [k, S[e]])); };
const bis = async (fn, sek) => { const t0 = Date.now(); while (Date.now() - t0 < sek * 1000) { if (fn(await lage())) return Math.round((Date.now() - t0) / 1000); await sleep(500); } return -1; };
const zeig = async () => { const s = await lage(); return `Ziel ${+s.ziel}, ${s.modus}, Halten ${s.halten}, Vollladen ${s.eingriff}, Winter ${s.w_stufe} ${s.w_merker}, Ausgleich ${s.a_stufe} ${s.a_merker}, Ladesperre ${s.flag}/${s.lsm}, Ziel vorher ${+s.zv}, WR ${s.wr}`; };
const waehle = (e, option) => svc("input_select", "select_option", { entity_id: e, option });
const zahl = (e, value) => svc("input_number", "set_value", { entity_id: e, value });
const text = (e, value) => svc("input_text", "set_value", { entity_id: e, value });
const zeit = (e, ms) => svc("input_datetime", "set_datetime", { entity_id: e, timestamp: Math.round(ms / 1000) });
const schalte = (e, an) => svc("input_boolean", an ? "turn_on" : "turn_off", { entity_id: e });
const MIN = 60e3, TAG = 864e5;
const bisUhr = async (t) => { while (Date.now() < t) await sleep(Math.min(1000, Math.max(50, t - Date.now()))); };
const hm = (ms) => vorlage(`{{ (${Math.round(ms / 1000)} | as_datetime | as_local).strftime('%H:%M') }}`);
const logbuch = async (ms, name) => (await ha.callWS({ type: "logbook/get_events", start_time: new Date(ms).toISOString() }))
  .filter((e) => e.name === name).map((e) => (e.message || "").replace(/\s+/g, " "));

async function optionen(schritt, eingabe) {
  let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: schritt });
  return ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, eingabe);
}
const steuerung = (stufe) => optionen("steuerung", { steuerung_stufe: stufe, steuerung_ziel: "mobile_app_testhandy",
  wechselrichter: { st_steuermodus: "select.nachbau_wr_speicher_steuermodus", st_netz_laden: "number.nachbau_wr_netz_ladeleistung",
    st_netz_entladen: "number.nachbau_wr_netz_entladeleistung", st_soc: "sensor.nachbau_wr_ladestand" }, helfer: {},
  erweitert: { st_opt_auto: "auto", st_opt_laden: "charge_from_grid", st_opt_entladen: "discharge_to_grid", st_opt_sperren: "block_discharging" } });
const halten = (stufe) => optionen("laden_halten", { halten_stufe: stufe, entitaeten: { lh_reserve: RES }, notstrom: {},
  erweitert: { lh_netzladen: true, lh_sperre: false, lh_max_tage: 3, lh_reserve_max: 95, lh_vorzeichen: "discharge" },
  ladesperre: { ladesperre_stufe: stufe, ls_merker: E.lsm, ls_ziel_vorher: E.zv, ls_opt_sperren: "block_charging" } });
const ZMIN = "sensor.test_zelle_min", ZMAX = "sensor.test_zelle_max", SPREAD = "sensor.test_spreizung";
const sensor = (id, v, unit) => ha.fetchWithAuth(`/api/states/${id}`, { method: "POST", headers: { "Content-Type": "application/json" },
  body: J({ state: String(v), attributes: { unit_of_measurement: unit } }) });
const zellen = async () => { await sensor(ZMIN, 3.3, "V"); await sensor(ZMAX, 3.34, "V"); await sensor(SPREAD, 40, "mV"); };
const winter = (stufe) => optionen("winter", { winter_stufe: stufe, entitaeten: { ws_reserve: RES, ws_zelle_min: ZMIN }, notstrom: {}, einstellungen: {} });
const ausgleich = (stufe) => optionen("ausgleich", { ausgleich_stufe: stufe, notstrom: {}, einstellungen: {}, suche: {},
  entitaeten: { ag_reserve: RES, ag_zelle_min: ZMIN, ag_zelle_max: ZMAX, ag_spreizung: SPREAD } });
const vollladen = (stufe) => optionen("vollladen", { vollladen_stufe: stufe, entitaeten: {}, einstellungen: { vl_pruefzeit: "01:00:00",
  vl_ladeleistung: 1500, vl_hoechstdauer: 10, vl_end_spannung: 3.45, vl_endleistung: 500, vl_abbruch: 3.7, vl_neuer_versuch: 3, vl_ankuendigen: 0,
  vl_voll_soc: 99.5, vl_kapazitaet: 12.8 } });

let reserve0;  // Notstromreserve vor dem ersten Fall
async function ruhe() {
  for (const e of [E.w_stufe, E.a_stufe, E.voll]) await waehle(e, "Aus");
  await text(E.w_merker, ""); await text(E.a_merker, "");
  await schalte(E.halten, false); await waehle(E.modus, "Automatik");
  if (reserve0 !== undefined) await bis((s) => +s.res === reserve0 && +s.vorher < 5, 90);
  await schalte(E.flag, false); await bis((s) => s.lsm === "off" && s.wr === "auto", 90); await zahl(E.zv, 0);
  await schalte(E.eingriff, false); await text(E.vm, ""); await text(VW, "");
  await zahl(E.ziel, 80); await zahl("input_number.akku_ladeleistung", 2000); await zahl("input_number.akku_hochstdauer", 6);
  await zahl("input_number.akku_vollladen_tage", 14); await zeit(VS, Date.now() - 30 * TAG); await zeit(VL, Date.now() - TAG);
  await nachbau({ fehler: false, weg: false, soc: 60 }); await zellen();
  await sleep(2000);
}

// Die zwei Funktionen: Ziel des Haltens g, Merker mitten im Halten, Takt in Minuten (so lange dauert das Aufräumen höchstens)
const ART = {
  winter: { log: "Akku Winter-Schonung", stufe: "w_stufe", merker: "w_merker", g: 10, takt: 5, danach: "Aktiv",
    m: (von, ende) => ({ s: "an", t: von, e: ende, z: 80, g: 10 }), laeuft: /"an"/ },
  ausgleich: { log: "Akku Ausgleichs-Halten", stufe: "a_stufe", merker: "a_merker", g: 70, takt: 1, danach: "Nur beobachten",
    m: (von, ende) => ({ s: "fenster", t: von, e: ende, z: 80, g: 70, f: von + 1800, c: 1 }), laeuft: /"(laden|senken|fenster|ende)"/ },
};
// Laufendes Halten auf dem Ziel g, endet in gut 5 min (sonst startet Laden & Halten nicht); voll: genau dann ist das Vollladen fällig
async function haelt(a, voll) {
  await ruhe();
  const ende = Math.ceil((Date.now() + 330e3) / MIN) * MIN, von = ende - 120 * MIN;
  await nachbau({ soc: a.g });
  if (voll) { await zeit(VL, Date.now() - 30 * TAG); await text(VW, J({ u: await hm(ende) })); await waehle(E.voll, "Aktiv"); }
  await zahl(E.ziel, a.g); await zeit(E.bis, ende); await schalte(E.halten, true);
  await bis((s) => +s.res === a.g && s.modus === "Automatik", 90);
  await text(E[a.merker], J(a.m(von / 1000, ende / 1000))); await waehle(E[a.stufe], "Aktiv");
  await sleep(65e3);
  const s = await lage();
  check("Aufbau: hält auf dem Ziel", s.halten === "on" && a.laeuft.test(s[a.merker]) && +s.ziel === a.g && s.modus === "Automatik" && +s.res === a.g
    && Date.now() < ende - 10e3, await zeig());
  return ende;
}
async function vollStartet(w, ende) {
  await bisUhr(ende);
  const t = await bis((s) => s.eingriff === "on" && s.modus === "Laden aus Netz" && +s.ziel === 100, 55);
  check(`${w}: Halten endet, das Vollladen startet mit Ziel 100`, t >= 0 && (await lage()).halten === "off", `${t} s · ${await zeig()}`);
}
async function laedtWeiter(w, a, ende) {  // bis nach dem ersten Takt, an dem früher aufgeräumt wurde
  await bisUhr(ende + (a.takt + 1) * MIN + 8e3);
  const s = await lage();
  check(`${w}: ${a.takt + 1} min später lädt es weiter, der Durchgang ist noch gemerkt`, s.modus === "Laden aus Netz" && +s.ziel === 100
    && a.laeuft.test(s[a.merker]) && s[a.stufe] === "Aktiv", await zeig());
}
async function zurueck(w, a, t0) {
  const t = await bis((s) => +s.ziel === 80 && !a.laeuft.test(s[a.merker]) && s[a.stufe] === a.danach, (a.takt + 1) * 60 + 40);
  check(`${w}: das Ziel steht wieder auf 80, Stufe „${a.danach}“`, t >= 0, `${t} s · ${await zeig()}`);
  await sleep(65e3);
  const L = (await logbuch(t0, a.log)).filter((x) => /^(beendet|bricht ab|endet|Achtung)/.test(x));
  check(`${w}: bleibt dort, ein „beendet · Ziel wieder 80 %“ im Logbuch`, +(await lage()).ziel === 80
    && L.filter((x) => x.startsWith("beendet · Ziel wieder 80 %")).length === 1, J(L));
  return t;
}
async function vollFertig(w, a) {
  await nachbau({ soc: 100 });
  const t = await bis((s) => s.modus === "Automatik" && s.eingriff === "off", 240);
  check(`${w}: bei 100 % endet das Vollladen und stellt das Ziel des Haltens (${a.g}) wieder ein`, t >= 0
    && (await bis((s) => +s.ziel === a.g || +s.ziel === 80, 10)) >= 0, `${t} s · ${await zeig()}`);
}
async function mitVollladen(w, a, dazwischen = async () => {}) {
  const t0 = Date.now(), ende = await haelt(a, true);
  await vollStartet(w, ende); await dazwischen(); await laedtWeiter(w, a, ende); await vollFertig(w, a); await zurueck(w, a, t0);
}
async function ohneVollladen(w, a) {
  const t0 = Date.now(), ende = await haelt(a, false);
  await bisUhr(ende);
  check(`${w}: Halten endet`, (await bis((s) => s.halten === "off", 40)) >= 0, await zeig());
  await zurueck(w, a, t0);
}

// „Entladen“ läuft über den Takt des Aufräumens hinaus weiter und endet am Ziel des Haltens
async function entlaedt(w, a) {
  await sleep((a.takt + 1) * MIN + 8e3);
  const s = await lage();
  check(`${w}: ${a.takt + 1} min später entlädt es weiter bis ${a.g} %, der Durchgang ist noch gemerkt`, s.modus === "Entladen" && +s.ziel === a.g
    && s.wr === "discharge_to_grid" && s.halten === "off" && a.laeuft.test(s[a.merker]) && s[a.stufe] === "Aktiv", await zeig());
  await nachbau({ soc: a.g });
  const t = await bis((x) => x.modus === "Automatik", 120);
  check(`${w}: bei ${a.g} % endet das „Entladen“`, t >= 0, `${t} s · ${await zeig()}`);
}
// „Modul nachrüsten“ wie von der Karte gestartet: Ziel 30, altes Ziel 80, Laden gesperrt
async function sperrt(voll) {
  await ruhe();
  const ende = Math.ceil((Date.now() + 330e3) / MIN) * MIN;
  if (voll) { await zeit(VL, Date.now() - 30 * TAG); await text(VW, J({ u: await hm(ende) })); await waehle(E.voll, "Aktiv"); }
  await zahl(E.zv, 80); await zahl(E.ziel, 30); await zeit(E.bis, ende); await schalte(E.flag, true); await schalte(E.halten, true);
  const t = await bis((s) => s.wr === "block_charging" && s.lsm === "on", 90);
  await sleep(65e3);
  await svc("nachbau_handy", "leeren"); frueher = [];
  const s = await lage();
  check("Aufbau: „Modul nachrüsten“ läuft und sperrt das Laden", t >= 0 && s.halten === "on" && +s.ziel === 30 && +s.zv === 80
    && s.wr === "block_charging" && Date.now() < ende - 10e3, await zeig());
  return ende;
}
const handy = async () => ((await zustand("sensor.nachbau_handy"))?.attributes.meldungen || []).map((m) => m.message || "");
let frueher = [];  // Meldungen aufs Handy vor einem Neustart (der Nachbau vergisst sie)
async function sperreZurueck(w, t0) {  // „Entladen“ lief schon vor dem Ende: das Ziel kommt 15 s nach dem Moduswechsel, spätestens im 5-Minuten-Takt
  const t = await bis((s) => +s.ziel === 80 && +s.zv === 0 && s.wr === "auto", 330);
  check(`${w}: danach steht das Ziel wieder auf 80`, t >= 0 && t <= 40, `${t} s · ${await zeig()}`);
  await sleep(8e3);
  const L = await logbuch(t0, "Akku Ladesperre"), P = [...frueher, ...(await handy())];
  check(`${w}: Logbuch „Ziel-Ladestand wieder 80 % …“ einmal`, L.filter((x) => x === "Ziel-Ladestand wieder 80 % (Laden & Halten war schon beendet)").length === 1, J(L));
  check(`${w}: keine Meldung am Ende (die Sperre war schon gelöst)`, !P.some((x) => /Laden & Halten ist beendet/.test(x)), J(P));
  check(`${w}: das Ziel bleibt auf 80`, +(await lage()).ziel === 80, await zeig());
}
async function sperreBleibt(w, t0, ziel) {  // das alte Ziel kam schon beim Ende zurück: Danach stellt die Ladesperre nichts mehr um
  await sleep(48e3);  // länger als die früheren höchstens 40 s
  const s = await lage(), L = await logbuch(t0, "Akku Ladesperre"), P = [...frueher, ...(await handy())].filter((x) => /Laden & Halten ist beendet/.test(x));
  check(`${w}: danach bleibt das Ziel auf ${ziel}`, +s.ziel === ziel && +s.zv === 0 && s.wr === "auto", await zeig());
  check(`${w}: im Logbuch kein nachgeholtes Ziel`, !L.some((x) => /war schon beendet/.test(x)), J(L));
  check(`${w}: eine Meldung am Ende, ohne ein Ziel, das gerade nicht gilt`, P.length === 1 && /der Akku darf wieder laden/.test(P[0]) && !/Ziel-Ladestand/.test(P[0]), J(P));
}
async function sperreEntladen(w, zuvor, mitte = async () => {}) {
  const t0 = Date.now(); await sperrt(false);
  if (zuvor) { await waehle(E.modus, "Entladen"); await sleep(30e3); await schalte(E.halten, false); }
  else {  // ab 1.x 1.79.5 (B-244) kommt das alte Ziel sofort zurück; „Entladen“ dann wie in der Karte: erst das Ziel, dann der Modus
    await schalte(E.halten, false); await sleep(4000);
    const s = await lage();
    check(`${w}: Ziel gleich beim Ende wieder auf 80, Schalter aus (gelöst wird nach 15 s)`, +s.ziel === 80 && +s.zv === 0 && s.flag === "off", await zeig());
    await zahl(E.ziel, 30); await waehle(E.modus, "Entladen");
  }
  const zv = zuvor ? 80 : 0;
  await sleep(40e3);
  let s = await lage();
  check(`${w}: die Sperre ist gelöst, es entlädt mit Ziel 30`, s.lsm === "off" && s.flag === "off" && s.halten === "off"
    && s.modus === "Entladen" && s.wr === "discharge_to_grid" && +s.ziel === 30 && +s.zv === zv, await zeig());
  await mitte(w); await sleep(5 * MIN + 10e3); s = await lage();
  check(`${w}: gut 5 min später entlädt es weiter`, s.modus === "Entladen" && +s.ziel === 30 && +s.zv === zv, await zeig());
  await nachbau({ soc: 30 });
  const t = await bis((x) => x.modus === "Automatik", 120);
  check(`${w}: bei 30 % endet das „Entladen“`, t >= 0, `${t} s · ${await zeig()}`);
  if (zuvor) await sperreZurueck(w, t0); else await sperreBleibt(w, t0, 30);
}

const F = {
  winter_voll: () => mitVollladen("Winter-Schonung", ART.winter),
  winter_neustart: () => mitVollladen("Winter-Schonung, Neustart beim Vollladen", ART.winter, async () => {
    await sleep(10e3); ha.close(); execFileSync("docker", ["restart", "-t", "30", CONTAINER]); await verbinden(); await zellen(); }),
  winter_ohne: () => ohneVollladen("Winter-Schonung ohne Vollladen", ART.winter),
  ausgleich_voll: () => mitVollladen("Ausgleichs-Halten", ART.ausgleich),
  ausgleich_ohne: () => ohneVollladen("Ausgleichs-Halten ohne Vollladen", ART.ausgleich),
  async ausgleich_hand() {
    const a = ART.ausgleich, w = "Ausgleichs-Halten, gleich danach von Hand „Laden aus Netz“", t0 = Date.now(), ende = await haelt(a, false);
    await bisUhr(ende + 2e3); await bis((s) => s.halten === "off", 30); await nachbau({ soc: 65 }); await waehle(E.modus, "Laden aus Netz");
    await bisUhr(ende + 130e3);
    const s = await lage();
    check(`${w}: das Ziel bleibt beim Laden auf 70`, +s.ziel === 70 && s.modus === "Laden aus Netz" && s[a.stufe] === "Aktiv", await zeig());
    await waehle(E.modus, "Automatik");
    const t = await zurueck(w, a, t0);
    check(`${w}: frühestens 30 s nach dem Laden`, t >= 28, `${t} s`);
  },
  // „Entladen“ von Hand: läuft bis zum Ziel des Haltens, erst danach kommt das alte (80 %) zurück. Der Ladestand liegt über dem Ziel
  // des Haltens und unter dem alten – früher endete „Entladen“ hier beim Aufräumen sofort.
  async ausgleich_entladen() {
    const a = ART.ausgleich, w = "Ausgleichs-Halten, Abbruch durch „Entladen“ von Hand", t0 = Date.now();
    await haelt(a, false);
    await nachbau({ soc: 75 }); await sleep(2000); await waehle(E.modus, "Entladen");
    const t = await bis((s) => s.halten === "off", 150);
    check(`${w}: Laden & Halten endet, der Modus bleibt „Entladen“`, t >= 0 && (await lage()).modus === "Entladen", `${t} s · ${await zeig()}`);
    await entlaedt(w, a); await zurueck(w, a, t0);
  },
  async winter_entladen() {
    const a = ART.winter, w = "Winter-Schonung, gleich nach dem Halten „Entladen“ von Hand", t0 = Date.now();
    await haelt(a, false);
    await nachbau({ soc: 60 }); await schalte(E.halten, false); await sleep(4000); await waehle(E.modus, "Entladen");
    await entlaedt(w, a); await zurueck(w, a, t0);
  },
  async ausgleich_geaendert() {
    const a = ART.ausgleich, w = "Ausgleichs-Halten, Ziel beim „Entladen“ selbst geändert";
    await haelt(a, false);
    await nachbau({ soc: 75 }); await sleep(2000); await waehle(E.modus, "Entladen");
    await bis((s) => s.halten === "off", 150); await zahl(E.ziel, 50);
    const t = await bis((s) => !a.laeuft.test(s[a.merker]) && s[a.stufe] === a.danach, 130);
    await sleep(5000);
    const s = await lage();
    check(`${w}: räumt gleich auf, das eigene Ziel bleibt, es entlädt weiter`, t >= 0 && +s.ziel === 50 && s.modus === "Entladen"
      && s.wr === "discharge_to_grid", `${t} s · ${await zeig()}`);
  },
  async ls_voll() {
    const w = "Ladesperre, Vollladen am Ende des Haltens", t0 = Date.now(), ende = await sperrt(true);
    await vollStartet(w, ende);
    await bisUhr(ende + 50e3);
    let s = await lage();
    check(`${w}: die Sperre ist gleich gelöst, das Ziel bleibt 100`, s.lsm === "off" && s.flag === "off" && s.wr === "charge_from_grid"
      && +s.ziel === 100 && +s.zv === 0, await zeig());
    await bisUhr(ende + 6 * MIN + 8e3); s = await lage();  // ein 5-Minuten-Takt ist vorbei
    check(`${w}: 6 min später lädt es weiter`, s.modus === "Laden aus Netz" && +s.ziel === 100 && +s.zv === 0, await zeig());
    await nachbau({ soc: 100 });
    const t = await bis((x) => x.modus === "Automatik" && x.eingriff === "off", 240);
    check(`${w}: bei 100 % endet das Vollladen`, t >= 0, `${t} s · ${await zeig()}`);
    await sperreBleibt(w, t0, 80);  // das Vollladen stellt selbst zurück, was beim Start galt: 80, nicht die 30 vom „Modul nachrüsten“
  },
  ls_entladen: () => sperreEntladen("Ladesperre, gleich nach dem Ende „Entladen“", false),
  ls_zuvor: () => sperreEntladen("Ladesperre, „Entladen“ schon vor dem Ende", true),
  ls_neustart: () => sperreEntladen("Ladesperre, Neustart beim „Entladen“", false, async (w) => {
    frueher = await handy(); ha.close(); execFileSync("docker", ["restart", "-t", "30", CONTAINER]); await verbinden(); await zellen();
    // Der Nachbau steht nach dem Neustart auf „auto“ (ein echter Wechselrichter behält seinen Modus). Korrigiert wird beim
    // ersten 5-Minuten-Takt, zu dem der Akku-Modus seit 120 s steht – wie im Blueprint. Das sind bis zu 120 + 300 s.
    const t = await bis((s) => s.wr === "discharge_to_grid" && s.modus === "Entladen", 450);
    check(`${w}: entlädt nach dem Neustart weiter, Ziel unverändert`, t >= 0 && +(await lage()).ziel === 30, `${t} s · ${await zeig()}`);
  }),
};

for (const x of wahl) if (!F[x]) { console.error(`Fall unbekannt: ${x}`); process.exit(2); }
await ruhe();
reserve0 = +(await lage()).res;
check("Steuerung, Laden & Halten, Winter-Schonung, Ausgleichs-Halten und Vollladen „Aktiv“ gespeichert",
  [await steuerung("aktiv"), await halten("aktiv"), await winter("aktiv"), await ausgleich("aktiv"), await vollladen("aktiv")].every((f) => f.type === "create_entry"), `Notstromreserve ${reserve0} %`);
await sleep(3000);
for (const x of wahl.length ? wahl : Object.keys(F)) {
  console.log(`--- ${x}`);
  try { await F[x](); } catch (e) { check(x, false, String((e && e.stack) || e).slice(0, 400)); }
}

// ---- aufräumen ----
await ruhe();
await vollladen("aus"); await ausgleich("aus"); await winter("aus"); await halten("aus"); await steuerung("aus");
ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
