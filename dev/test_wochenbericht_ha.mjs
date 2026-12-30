// Baustein 5 im Wegwerf-HA (Z-036): „Wochenbericht“ der Integration mit dem Merker von 1.x.
//   sh dev/wegwerf_ha.sh <Ordner> start mit-alt ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_wochenbericht_ha.mjs <Ordner>
// Prüft: Stufe aus tut nichts, Dialog „Wochenbericht“ (Vorgaben: zwölf Stufen von 1.x ab 1.53.0 – eine gespeicherte Liste
// der elf von vorher gilt als Vorgabe –, eigener Sensor „letzte Kalibrierung“;
// Werte gespeichert), Probelauf „Nur beobachten“ (Merker bleibt, statt der Meldung „würde melden: …“ im Logbuch), aktiv:
// Eingriff, „hätte eingegriffen“ (Eintrag einer Automatik von 2.0, die nur beobachtet – hier „Netzladen sanft“),
// Kalibrierung, Nachladen, Laden aus Netz samt letztem Schritt nach dem Ende (B-169) und Kosten im Merker, zur eingestellten Zeit die Meldung ans Handy mit Knopf
// „Prüfstand öffnen“, danach zählt der Merker neu. Zum Schluss die alte Automation „Akku – Wochenbericht“ von 1.x: 2.0
// beobachtet nur, Hinweis „läuft noch“, die Meldung von 1.x hat denselben Text wie das „würde melden“ von 2.0. Zuletzt beendet
// die Akku-Steuerung von 2.0 ein Netzladen am Ziel: Der letzte Schritt zählt als Netzladen. Dauert etwa 8 Minuten (drei Berichte zur nächsten vollen Minute).
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";

// Blueprints von 1.x aus einem festen Commit, nie aus dem Arbeitsbaum (dort arbeitet der Tab „Entwicklung“)
const BP_COMMIT = process.env.BP_COMMIT || "a8a933c"; // Paket 1.79.1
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
const bis = async (fn, ms = 15000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { const v = await fn(); if (v) return v; await sleep(300); } return null; };
const nachbau = (d) => svc("fronius_modbus", "nachbau_setzen", d);
const logbuch = async (seit) => (await ha.callWS({ type: "logbook/get_events", start_time: seit })).map((e) => e.message || "");
const vorlage = async (t) => (await (await ha.fetchWithAuth("/api/template", { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ template: t }) })).text()).trim();
const haJetzt = () => vorlage("{{ utcnow().isoformat() }}");
const pushes = async () => ((await zustand("sensor.nachbau_handy")) || { attributes: { meldungen: [] } }).attributes.meldungen;
const vorschlag = (schema, name) => { for (const x of schema || []) { if (x.name === name) return x.description?.suggested_value ?? x.default; const y = vorschlag(x.schema, name); if (y !== undefined) return y; } return undefined; };
const sensor = (id, v, unit) => ha.fetchWithAuth(`/api/states/${id}`, { method: "POST", headers: { "Content-Type": "application/json" },
  body: J({ state: String(v), attributes: unit ? { unit_of_measurement: unit } : {} }) });
// Bericht zur übernächsten vollen Minute (70–130 s Luft), am heutigen Wochentag (Ortszeit von HA)
const berichtZeit = () => vorlage("{% set n = now() + timedelta(seconds=180 - (1 if now().second < 50 else 0) * 60) %}{{ n.strftime('%H:%M') }}:00");
const heute = () => vorlage("{{ now().weekday() }}");

const MEMO = "input_text.akku_wochenbericht_merker", MODUS = "input_select.akku_modus", EB = "input_select.akku_entlade_bremse";
const NS = "input_select.akku_netzladen_sanft", ZMAX = "sensor.test_zelle_max";
const SM = "select.nachbau_wr_speicher_steuermodus", NL = "number.nachbau_wr_netz_ladeleistung";
const NE = "number.nachbau_wr_netz_entladeleistung", SOC = "sensor.nachbau_wr_ladestand";
const KAL = "sensor.test_letzte_kalibrierung", PV = "sensor.test_pv", PREIS = "sensor.test_preis";
const log = (msg, ent = EB, domain = "automation") => ha.callWS({ type: "fire_event", event_type: "logbook_entry",
  event_data: { name: "Test", message: msg, domain, entity_id: ent } });
const memo = async () => { const v = await wert(MEMO); try { return JSON.parse(v); } catch { return v; } };

// ---- Vorbereitung: 1.x aus, Eintrag, Helfer wie in 1.x, Sensoren ----
for (const alt of await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_logger" })) {
  if (!alt.disabled_by) await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
}
const eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);
const diag = async () => (await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${eintrag.entry_id}`)).json()).data.wochenbericht;

const HELFER = [  // wie fronius-gen24/akku_steuerung_helfer.yaml von 1.x
  ["input_text", { name: "akku_wochenbericht_merker", max: 255 }],
  ["input_select", { name: "akku_modus", options: ["Automatik", "Laden aus Netz", "Entladen"] }],
  ["input_select", { name: "Akku Entlade-Bremse", options: ["Aus", "Nur beobachten", "Aktiv"] }],
  ["input_select", { name: "Akku Netzladen sanft", options: ["Aus", "Nur beobachten", "Aktiv"] }],
  ["input_number", { name: "akku_ladeleistung", min: 500, max: 12800, step: 100 }],
  ["input_number", { name: "akku_ziel_ladestand", min: 10, max: 100, step: 5 }],
  ["input_number", { name: "akku_hochstdauer", min: 0.5, max: 12, step: 0.5 }],
  ["input_datetime", { name: "akku_steuerung_ende", has_date: true, has_time: true }],
  ["input_text", { name: "akku_netzladen_sanft_merker", max: 100 }],
  ["input_text", { name: "akku_netzladen_sanft_werte", max: 120 }],
];
for (const [dom, cfg] of HELFER) {
  const eid = `${dom}.${cfg.name.toLowerCase().replace(/[^a-z0-9]+/g, "_")}`;
  if (!(await zustand(eid))) await ha.callWS({ type: `${dom}/create`, ...cfg });
}
check("Helfer wie in 1.x da", (await bis(async () => (await zustand(MEMO)) && (await zustand(MODUS)) && (await zustand(EB))
  && (await zustand(NS)), 10000)) !== null);
const kurz = async (e) => String((await zustand(e)).attributes.friendly_name || e).replace(/^(Akku|Battery) /, "");
const NAME_EB = await kurz(EB), NAME_NS = await kurz(NS);
await sensor(KAL, "2026-12-01T10:00:00+00:00");
await sensor(PV, "1200", "W");
await sensor(PREIS, "0.30", "EUR/kWh");
await sensor(ZMAX, "3.300", "V");
await nachbau({ fehler: false, weg: false, modus: "auto", soc: 50 });
await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
await svc("input_text", "set_value", { entity_id: MEMO, value: "" });
await svc("nachbau_handy", "leeren");

async function optionen(schritt, eingabe) {
  let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: schritt });
  if (f.type !== "form") return f;
  return ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, eingabe);
}
const WR = { st_steuermodus: SM, st_netz_laden: NL, st_netz_entladen: NE, st_soc: SOC };
const steuerung = (stufe) => optionen("steuerung", { steuerung_stufe: stufe, steuerung_ziel: "mobile_app_testhandy", wechselrichter: WR, helfer: {},
  erweitert: { st_opt_auto: "auto", st_opt_laden: "charge_from_grid", st_opt_entladen: "discharge_to_grid", st_opt_sperren: "block_discharging" } });
const knoepfe = (stufe, link = "") => optionen("knoepfe", { knoepfe_stufe: stufe, kn_personen: [], kn_link: link });
const sanft = (stufe) => optionen("netzladen_sanft", { sanft_stufe: stufe, einstellungen: { ns_stufe1_spannung: 3.4, ns_stufe1_leistung: 1200,
  ns_stufe2_spannung: 3.41, ns_stufe2_leistung: 600, ns_hinweis: 45 }, entitaeten: { ns_zelle_max: ZMAX } });
const STUFEN = [EB, NS];
const woche = (stufe, uhrzeit = "09:00:00", tag = "0") => optionen("wochenbericht", { woche_stufe: stufe,
  entitaeten: { wb_merker: MEMO, wb_kal: KAL, wb_stufen: STUFEN, wb_pv: [PV], wb_preis: [PREIS] },
  einstellungen: { wb_tag: tag, wb_uhrzeit: uhrzeit, wb_kapazitaet: 10 } });
const BP = path.join(dir, "blueprints", "automation", "test");
const automation = async (id, cfg) => (await ha.fetchWithAuth(`/api/config/automation/config/${id}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: J(cfg) })).status;
const issue = async (id) => (await ha.callWS({ type: "repairs/list_issues" })).issues.find((i) => i.domain === NEU && i.issue_id === id);
const automationAn = async (eid, id) => bis(async () => {
  const x = await zustand(eid);
  if (!x || x.attributes?.id !== id || x.state === "unavailable") return null;
  if (x.state !== "on") { await svc("automation", "turn_on", { entity_id: eid }); return null; }
  return x;
}, 30000);
const WB_ZEILE = /^(Nur beobachten – würde melden: Akku – deine Woche)/;

// sauber anfangen
await ha.fetchWithAuth("/api/config/automation/config/test_alte_woche", { method: "DELETE" });
check("Dialog: Steuerung aus, Meldungen ans Test-Handy, Ladestand vom Wechselrichter", (await steuerung("aus")).type === "create_entry");
check("Dialog: Wochenbericht aus (Anfang)", (await woche("aus")).type === "create_entry");

// ---- 1) Stufe „aus“: nichts läuft ----
let d = await diag();
check("Stufe aus: Wochenbericht läuft nicht", d && d.laeuft === false && d.stufe === "aus", J(d));
await log("senkt die Entladeleistung auf 0 W");
await sleep(2000);
check("Stufe aus: Eintrag zählt nicht", (await wert(MEMO)) === "", J(await wert(MEMO)));

// ---- 2) Dialog ----
let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
check("Menü hat „Wochenbericht“", (f.menu_options || []).includes("wochenbericht"), J(f.menu_options));
await svc("automation", "reload");
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "wochenbericht" });
check("Dialog zeigt sich (alte: –, Link: –)", f.type === "form" && f.description_placeholders?.alte_wb === "–" && f.description_placeholders?.link === "–",
  J(f.description_placeholders));
const elf = ["lade_bremse", "kalibrierhilfe", "entlade_bremse", "netzladen_sanft", "vollladen", "reserve_nachfuhren", "zeitplan",
  "lastspitzen", "einspeisen", "winter_schonung", "ausgleich"].map((x) => `input_select.akku_${x}`);
const zwoelf = [...elf, "input_select.akku_lade_grenze"];  // ab 1.x 1.53.0 (B-102)
check("Dialog: gespeicherte Stufen (oder die zwölf von 1.x)", [J(zwoelf), J(STUFEN)].includes(J(vorschlag(f.data_schema, "wb_stufen"))),
  J(vorschlag(f.data_schema, "wb_stufen")));
const leer = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { woche_stufe: "aus", entitaeten: {}, einstellungen: { wb_tag: "0", wb_uhrzeit: "09:00:00", wb_kapazitaet: 12.8 } });
check("Dialog: leer speichern geht (Vorgaben)", leer.type === "create_entry", J(leer));
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "wochenbericht" });
const kalV = vorschlag(f.data_schema, "wb_kal");
const kalEigen = (await ha.callWS({ type: "config/entity_registry/list" })).find((e) => e.platform === NEU
  && String(e.unique_id).endsWith("_letzte_kalibrierung"))?.entity_id;
check("Dialog: Vorgaben – zwölf Stufen von 1.x, Merker, eigener Sensor „letzte Kalibrierung“",
  J(vorschlag(f.data_schema, "wb_stufen")) === J(zwoelf) && vorschlag(f.data_schema, "wb_merker") === MEMO
  && !!kalEigen && kalV === kalEigen,
  J({ s: vorschlag(f.data_schema, "wb_stufen"), m: vorschlag(f.data_schema, "wb_merker"), k: kalV, kalEigen }));
// vor 1.53.0 gespeichert: die elf (damals die Vorgabe) – gilt weiter als Vorgabe, der Dialog zeigt die zwölf
check("Dialog: die elf von vor 1.53.0 gespeichert", (await optionen("wochenbericht", { woche_stufe: "aus", entitaeten: { wb_merker: MEMO, wb_stufen: elf },
  einstellungen: { wb_tag: "0", wb_uhrzeit: "09:00:00", wb_kapazitaet: 12.8 } })).type === "create_entry");
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "wochenbericht" });
check("… gelten als Vorgabe: der Dialog zeigt die zwölf", J(vorschlag(f.data_schema, "wb_stufen")) === J(zwoelf), J(vorschlag(f.data_schema, "wb_stufen")));
check("Dialog: Werte speichern", (await woche("aus", "08:30:00", "3")).type === "create_entry");
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "wochenbericht" });
check("Dialog: gespeichert", J(vorschlag(f.data_schema, "wb_stufen")) === J(STUFEN) && vorschlag(f.data_schema, "wb_kal") === KAL
  && J(vorschlag(f.data_schema, "wb_preis")) === J([PREIS]) && vorschlag(f.data_schema, "wb_tag") === "3"
  && String(vorschlag(f.data_schema, "wb_uhrzeit")).startsWith("08:30") && Number(vorschlag(f.data_schema, "wb_kapazitaet")) === 10,
  J({ s: vorschlag(f.data_schema, "wb_stufen"), k: vorschlag(f.data_schema, "wb_kal"), t: vorschlag(f.data_schema, "wb_tag"),
      u: vorschlag(f.data_schema, "wb_uhrzeit"), c: vorschlag(f.data_schema, "wb_kapazitaet") }));

// ---- 3) Probelauf „Nur beobachten“: Merker bleibt, statt Meldung „würde melden“ ----
let tag = await heute(), uhr = await berichtZeit();
check("Dialog: Nur beobachten, Bericht heute " + uhr, (await woche("beobachten", uhr, tag)).type === "create_entry");
d = await bis(async () => { const x = await diag(); return x && x.laeuft && x.wirksam === "beobachten" ? x : null; });
check("Beobachten: läuft, wirksam beobachten", d !== null, J(await diag()));
let t = await haJetzt();
await log("senkt die Entladeleistung auf 0 W");
await sleep(2000);
check("Beobachten: der echte Merker bleibt leer", (await wert(MEMO)) === "", J(await wert(MEMO)));
const l3 = await bis(async () => { const l = (await logbuch(t)).filter((x) => WB_ZEILE.test(x)); return l.length ? l : null; }, 150000);
check("Beobachten: zur Zeit „würde melden: … Entlade-Bremse: an 1 Tag eingegriffen“",
  J(l3) === J([`Nur beobachten – würde melden: Akku – deine Woche: ${NAME_EB}: an 1 Tag eingegriffen`]), J(l3));
await sleep(2000);
check("Beobachten: keine Meldung, Merker bleibt leer", (await pushes()).length === 0 && (await wert(MEMO)) === "",
  J({ p: await pushes(), m: await wert(MEMO) }));

// ---- 4) Aktiv: zählen, melden, neu zählen ----
check("Dialog: Link /lovelace/akku (Knöpfe bleiben aus)", (await knoepfe("aus", "/lovelace/akku")).type === "create_entry");
check("Dialog: Netzladen sanft nur beobachten", (await sanft("beobachten")).type === "create_entry");
check("Netzladen sanft läuft (beobachtet nur)", (await bis(async () => {
  const x = (await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${eintrag.entry_id}`)).json()).data.sanft;
  return x && x.laeuft && x.wirksam === "beobachten" ? x : null; })) !== null);
tag = await heute(); uhr = await berichtZeit();
check("Dialog: Aktiv, Bericht heute " + uhr, (await woche("aktiv", uhr, tag)).type === "create_entry");
d = await bis(async () => { const x = await diag(); return x && x.laeuft && x.wirksam === "aktiv" ? x : null; });
check("Aktiv: läuft, wirksam aktiv", d !== null, J(await diag()));
const BIT = 2 ** Number(tag);
const s4 = Math.floor(Number(await vorlage("{{ as_timestamp(utcnow()) }}")));
await log("senkt die Entladeleistung auf 0 W");
await bis(async () => (await memo())?.f?.["0"] === BIT, 10000);
await log("senkt die Ladeleistung", NS, NEU);  // Eintrag von 2.0: „Netzladen sanft“ beobachtet nur
await log("Stufe geändert", NS, NEU);  // passt nicht: zählt nicht
await bis(async () => (await memo())?.f?.["1"] === BIT * 128, 10000);
await sensor(KAL, "2026-12-09T15:00:00+00:00");
await bis(async () => (await memo())?.k === 1, 10000);
await sensor(PV, "10", "W");  // wie Nacht: der Wechselrichter lädt selbst nach
await sleep(500);
await nachbau({ soc: 51 });
await bis(async () => (await memo())?.n === 1, 10000);
await sensor(PV, "1200", "W");
await svc("input_select", "select_option", { entity_id: MODUS, option: "Laden aus Netz" });
await bis(async () => (await memo())?.l === 1, 10000);
await nachbau({ soc: 53 });
await bis(async () => (await memo())?.lk === 200, 10000);
await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
await bis(async () => (await memo())?.e > 0, 10000);
await sleep(2000);
await nachbau({ soc: 54 });  // der letzte Schritt kommt erst nach „Automatik“: noch Netzladen, auch bei Sonne (B-169)
await bis(async () => (await memo())?.lk === 300, 10000);
const m4 = await memo();
check("Aktiv: Merker – Eingriff, hätte (2.0 beobachtend), Kalibrierung, Netz 300 Wh mit letztem Schritt, nachgeladen 100 Wh, Kosten 120",
  m4 && J(m4.f) === J({ 0: BIT, 1: BIT * 128 }) && m4.k === 1 && m4.l === 1 && m4.lk === 300 && m4.n === 1 && m4.nk === 100
  && m4.c === 120 && Math.abs(m4.e - s4) < 60 && Math.abs(m4.s - s4) < 30 && m4.t >= m4.s, J(m4));
await sensor(PV, "1200", "W");
const soll = [`${NAME_EB}: an 1 Tag eingegriffen`, `${NAME_NS}: hätte an 1 Tag eingegriffen (nur beobachtet)`,
  "BMS hat 1× selbst kalibriert", "Wechselrichter hat 1× aus dem Netz nachgeladen, etwa 0,1 kWh", "Laden aus Netz: 1×, etwa 0,3 kWh",
  "Kosten fürs Laden aus dem Netz: etwa 0,1 EUR"].join("\n");
const p4 = await bis(async () => { const p = await pushes(); return p.length ? p : null; }, 150000);
check("Aktiv: eine Meldung zur Zeit, Text wie 1.x", p4 && p4.length === 1 && p4[0].title === "Akku – deine Woche" && p4[0].message === soll,
  J(p4));
const url = "/lovelace/akku?aks=rev";
check("Aktiv: Knopf „Prüfstand öffnen“ und Link", p4 && J(p4[0].data) === J({ actions: [{ action: "URI", title: "Prüfstand öffnen", uri: url }],
  url, clickAction: url }), J(p4?.[0]?.data));
const m4b = await bis(async () => { const m = await memo(); return m && Object.keys(m).length === 1 && m.s ? m : null; }, 10000);
check("Aktiv: danach zählt der Merker neu ({\"s\": jetzt})", m4b !== null, J(await wert(MEMO)));
check("Aktiv: kein „würde melden“", (await logbuch(t)).filter((x) => WB_ZEILE.test(x)).length === 1, J((await logbuch(t)).filter((x) => WB_ZEILE.test(x))));

// ---- 5) Alte Automation „Akku – Wochenbericht“ an: 2.0 beobachtet, Hinweis, gleicher Text ----
check("Dialog: Netzladen sanft aus (sonst zählte 1.x seine Einträge als Eingriff)", (await sanft("aus")).type === "create_entry");
await nachbau({ soc: 50 });  // fällt: zählt nicht
await svc("nachbau_handy", "leeren");
fs.mkdirSync(BP, { recursive: true });
fs.writeFileSync(path.join(BP, "akku_wochenbericht.yaml"), bp1x("akku_wochenbericht.yaml"));
await svc("automation", "reload");
tag = await heute(); uhr = await berichtZeit();
check("Dialog: Wochenbericht aktiv (bleibt), Bericht heute " + uhr, (await woche("aktiv", uhr, tag)).type === "create_entry");
check("alte Wochenbericht-Automation angelegt", (await automation("test_alte_woche", { alias: "Test alte Woche",
  use_blueprint: { path: "test/akku_wochenbericht.yaml", input: { memo_entity: MEMO, stage_entities: STUFEN, mode_entity: MODUS,
    soc_entity: SOC, calibration_entity: KAL, pv_entities: [PV], price_entities: [PREIS], capacity_kwh: 10, report_day: tag,
    report_time: uhr, dashboard_url: "/lovelace/akku",
    notify_actions: [{ action: "notify.mobile_app_testhandy", data: { title: "{{ title }}", message: "{{ message }}" } }] } } })) === 200);
const ALT = "automation.test_alte_woche";
check("alte an", (await automationAn(ALT, "test_alte_woche")) !== null, J(await zustand(ALT)));
d = await bis(async () => { const x = await diag(); return x && x.wirksam === "beobachten" && x.alte_an === 1 ? x : null; }, 20000);
check("alte an: 2.0 wirksam beobachten", d !== null, J(await diag()));
t = await haJetzt();
await log("senkt die Entladeleistung auf 0 W");  // zuerst ein Bit (doppelt gesetzt bleibt eins): danach zählt 2.0 im Schatten
await bis(async () => (await memo())?.f?.["0"] === BIT, 10000);
await sleep(1000);
await sensor(KAL, "2026-12-10T05:00:00+00:00");
await bis(async () => (await memo())?.k === 1, 10000);
await sensor(PV, "10", "W");  // wie Nacht: der Wechselrichter lädt selbst nach
await sleep(500);
await nachbau({ soc: 51 });
await bis(async () => (await memo())?.n === 1, 10000);
await sensor(PV, "1200", "W");
await svc("input_select", "select_option", { entity_id: MODUS, option: "Laden aus Netz" });
await bis(async () => (await memo())?.l === 1, 10000);
await nachbau({ soc: 53 });
await bis(async () => (await memo())?.lk === 200, 10000);
await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
await bis(async () => (await memo())?.e > 0, 10000);
await sleep(2000);
await nachbau({ soc: 54 });  // der letzte Schritt kommt erst nach „Automatik“: noch Netzladen, auch bei Sonne (B-169)
await bis(async () => (await memo())?.lk === 300, 10000);
await sensor(PV, "1200", "W");
const m5 = await memo();
check("1.x: Merker wie 2.0 (ohne den Eintrag von 2.0)", m5 && J(m5.f) === J({ 0: BIT }) && m5.k === 1 && m5.l === 1 && m5.lk === 300
  && m5.n === 1 && m5.nk === 100 && m5.c === 120, J(m5));
const soll5 = [`${NAME_EB}: an 1 Tag eingegriffen`, "BMS hat 1× selbst kalibriert",
  "Wechselrichter hat 1× aus dem Netz nachgeladen, etwa 0,1 kWh", "Laden aus Netz: 1×, etwa 0,3 kWh",
  "Kosten fürs Laden aus dem Netz: etwa 0,1 EUR"].join("\n");
const p5 = await bis(async () => { const p = await pushes(); return p.length ? p : null; }, 150000);
check("1.x: Meldung mit demselben Text", p5 && p5.length === 1 && p5[0].message === soll5, J(p5));
const l5 = await bis(async () => { const l = (await logbuch(t)).filter((x) => WB_ZEILE.test(x)); return l.length ? l : null; }, 10000);
check("1.x: 2.0 hat nur beobachtet – „würde melden“ mit demselben Text", J(l5) === J([`Nur beobachten – würde melden: Akku – deine Woche: ${soll5}`]),
  J(l5));
check("Hinweis „läuft noch“ unter Reparaturen", (await bis(async () => issue("woche_doppelt"), 200000)) !== null);
check("Hinweis nennt die alte Automation", ((await issue("woche_doppelt"))?.translation_placeholders?.woche_links || "").includes(ALT),
  J((await issue("woche_doppelt"))?.translation_placeholders));
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "wochenbericht" });
check("Dialog nennt die alte Automation", (f.description_placeholders?.alte_wb || "").includes(ALT), J(f.description_placeholders));
await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { woche_stufe: "aktiv", entitaeten: { wb_merker: MEMO, wb_kal: KAL,
  wb_stufen: STUFEN, wb_pv: [PV], wb_preis: [PREIS] }, einstellungen: { wb_tag: tag, wb_uhrzeit: uhr, wb_kapazitaet: 10 } });
await svc("automation", "turn_off", { entity_id: ALT });
check("alte aus: Hinweis weg, 2.0 wieder aktiv", (await bis(async () => !(await issue("woche_doppelt")) && (await diag())?.wirksam === "aktiv", 200000)) !== null);

// ---- 6) Die Akku-Steuerung von 2.0 beendet das Laden am Ziel – im selben Ereignis, das der Bericht als letzten Schritt zählt ----
await nachbau({ soc: 50 });
await svc("input_text", "set_value", { entity_id: MEMO, value: "" });
await svc("input_number", "set_value", { entity_id: "input_number.akku_ladeleistung", value: 2500 });
await svc("input_number", "set_value", { entity_id: "input_number.akku_ziel_ladestand", value: 60 });
await svc("input_number", "set_value", { entity_id: "input_number.akku_hochstdauer", value: 1 });
check("Dialog: Steuerung aktiv", (await steuerung("aktiv")).type === "create_entry");
check("Steuerung wirkt", (await bis(async () => {
  const x = (await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${eintrag.entry_id}`)).json()).data.steuerung;
  return x && x.laeuft && x.wirksam === "aktiv" ? x : null; })) !== null);
await sensor(PV, "10", "W");  // wie Nacht: falsch gezählt wäre der letzte Schritt eine Nachladung
await svc("input_select", "select_option", { entity_id: MODUS, option: "Laden aus Netz" });
check("Laden aus Netz läuft (charge_from_grid)", (await bis(async () => (await wert(SM)) === "charge_from_grid", 15000)) !== null, await wert(SM));
await nachbau({ soc: 57 });
await bis(async () => (await memo())?.lk === 700, 10000);
await nachbau({ soc: 60 });
check("Ziel erreicht: 2.0 stellt auf Automatik", (await bis(async () => (await wert(MODUS)) === "Automatik" && (await wert(SM)) === "auto", 15000)) !== null);
await bis(async () => (await memo())?.lk === 1000, 5000);
const m6 = await memo();
check("Bericht: alle 10 Punkte Netzladen, keine Nachladung", m6 && m6.l === 1 && m6.lk === 1000 && !("n" in m6) && m6.e > 0, J(m6));
await steuerung("aus");

// ---- 7) Eigenes Meldeziel (Z-114): der Bericht nur in Home Assistant, obwohl die Akku-Steuerung ans Handy meldet ----
const meldeDialog = async () => {
  const x = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  return ha.api(`/api/config/config_entries/options/flow/${x.flow_id}`, { next_step_id: "meldungen" });
};
const NEUN = ["halten", "ladesperre", "vollladen", "reserve", "kalib", "lade_grenze", "netzziel", "spitzen_modbus", "woche"].map((x) => `meldeziel_${x}`);
f = await meldeDialog();
check("Dialog „Meldungen“: neun Funktionen, alle „wie die Akku-Steuerung“ (die alte meldet ans selbe Handy)",
  J((f.data_schema || []).map((x) => [x.name, vorschlag(f.data_schema, x.name)])) === J(NEUN.map((x) => [x, "wie_steuerung"])), J(f));
const wahl = JSON.stringify((f.data_schema || []).find((x) => x.name === "meldeziel_woche")?.selector || {});
check("Dialog „Meldungen“: zur Wahl stehen auch Home Assistant und das Handy", wahl.includes("seitenleiste") && wahl.includes("mobile_app_testhandy"), wahl);
await optionen("steuerung", { steuerung_stufe: "aus", steuerung_ziel: "seitenleiste", wechselrichter: WR, helfer: {}, erweitert: {} });
f = await meldeDialog();
check("Dialog „Meldungen“: meldet die Steuerung woandershin, steht das Ziel der alten Automation da",
  vorschlag(f.data_schema, "meldeziel_woche") === "mobile_app_testhandy" && vorschlag(f.data_schema, "meldeziel_vollladen") === "wie_steuerung", J(f));
await steuerung("aus");
check("Dialog „Meldungen“: Wochenbericht nur in Home Assistant", (await optionen("meldungen",
  { ...Object.fromEntries(NEUN.map((x) => [x, "wie_steuerung"])), meldeziel_woche: "seitenleiste" })).type === "create_entry");
await svc("persistent_notification", "dismiss_all");
await svc("nachbau_handy", "leeren");
tag = await heute(); uhr = await berichtZeit();
check("Dialog: Aktiv, Bericht heute " + uhr, (await woche("aktiv", uhr, tag)).type === "create_entry");
const p7 = await bis(async () => (await ha.callWS({ type: "persistent_notification/get" })).find((m) => m.title === "Akku – deine Woche"), 200000);
check("Eigenes Ziel: der Bericht steht in Home Assistant", !!p7 && p7.message.includes("Laden aus Netz: 1×"), J(p7));
check("Eigenes Ziel: nichts am Handy", (await pushes()).length === 0, J(await pushes()));
await optionen("meldungen", Object.fromEntries(NEUN.map((x) => [x, "wie_steuerung"])));
await svc("persistent_notification", "dismiss_all");

// ---- aufräumen ----
await woche("aus");
await sanft("aus");
await knoepfe("aus", "");
for (const id of ["test_alte_woche"]) await ha.fetchWithAuth(`/api/config/automation/config/${id}`, { method: "DELETE" });
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
ha.close();
process.exit(fail ? 1 : 0);
