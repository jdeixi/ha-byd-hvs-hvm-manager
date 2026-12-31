// Kostal und SMA ohne echtes Steuern: Vollladen „Nur erinnern“ im Wegwerf-HA gegen die Nachbauten dev/nachbau/kostal_wr und sma_wr.
//   OHNE_FM=1 SMA_WR=1 KOSTAL_WR=1 sh dev/wegwerf_ha.sh <Ordner> start ; node dev/test_wr_erinnern_ha.mjs <Ordner> [kostal|sma|sungrow]
// Prüft: Akku-Steuerung „Nur beobachten“ mit den trockenen Kostal-Entitäten, Vollladen im Dialog „Aktiv“, Helfer „Nur erinnern“ → zur
// Prüfzeit eine echte Meldung, Helfer unberührt, danach still, sobald der Akku voll war; Dialog „Nur beobachten“ → keine Meldung, nur Logbuch.
// Helfer „Aktiv“ (Z-132): 2.0 kann den Kostal nicht steuern → auch nur die Erinnerung, der Akku-Modus bleibt. Keine Schreib-Anfrage. Nur Testdaten.
import fs from "node:fs";
import { funktionenAbo } from "./funktionen_abo.mjs";
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", NEU = "byd_hvs_manager", dir = process.argv[2], ART = process.argv[3] || "kostal";
const PORT = { kostal: 6502, sma: 5502, sungrow: 7502 }[ART], GERAET = { kostal: 71, sma: 3, sungrow: 1 }[ART], NB = `${ART}_wr`;
if (!dir) { console.error("Ordner des Wegwerf-HA fehlt"); process.exit(2); }
let ok = 0, fail = 0;
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} ${name}${info !== "" ? `  (${info})` : ""}`); return cond; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms)), J = (x) => JSON.stringify(x);
const bis = async (f, ms = 20000) => { const t = Date.now(); for (;;) { const v = await f(); if (v || Date.now() - t > ms) return v; await sleep(1000); } };

for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 180) process.exit(2); await sleep(1000); }
const ha = await haTest(dir);
await bis(async () => (await ha.callWS({ type: "get_config" })).state === "RUNNING", 120000);
const eintraege = (domain) => ha.callWS({ type: "config_entries/get", domain });
const dienst = (d, s, data = {}, antwort = false) => ha.callWS({ type: "call_service", domain: d, service: s, service_data: data, ...(antwort ? { return_response: true } : {}) });
const nachbau = async () => (await dienst(NB, "zustand", {}, true)).response;
const zustand = async (id) => (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id === id);
const wert = async (id) => (await zustand(id))?.state;
const vorlage = async (template) => (await (await ha.fetchWithAuth("/api/template", { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ template }) })).text()).trim();
const logbuch = async (ab) => (await ha.callWS({ type: "logbook/get_events", start_time: ab })).map((x) => x.message || "");
const meldungen = async () => (await ha.callWS({ type: "persistent_notification/get" })).filter((m) => m.notification_id.startsWith("akku_vollladen"));

await dienst(NB, "zuruecksetzen");
if (ART === "kostal") await dienst(NB, "setzen", { g1: true });
if (!(await eintraege("byd_hvs")).length) {
  const f = await ha.api("/api/config/config_entries/flow", { handler: "byd_hvs" });
  check("Nachbau byd_hvs eingerichtet", f.type === "create_entry", f.type);
  await sleep(3000);
}
await dienst("byd_hvs", "nachbau_setzen", { werte: { soc: 55 } });
{ const f = await ha.api("/api/config/config_entries/flow", { handler: NEU });
  const r = await ha.api(`/api/config/config_entries/flow/${f.flow_id}`, { abfrage_s: 0, bmslog_h: "0", akku_port: 8080 });
  check("2.0 eingerichtet", r.type === "create_entry", r.type); }
let e;
const geladen = () => bis(async () => { const x = (await eintraege(NEU))[0]; return x && x.state === "loaded" ? x : null; }, 30000);
e = await geladen();
async function dialog(schritt, eingabe) {
  const a = await ha.api("/api/config/config_entries/options/flow", { handler: e.entry_id });
  const b = await ha.api(`/api/config/config_entries/options/flow/${a.flow_id}`, { next_step_id: schritt });
  const r = await ha.api(`/api/config/config_entries/options/flow/${b.flow_id}`, eingabe);
  await sleep(2500); e = await geladen();
  return r;
}
const id = async (s) => ((await ha.callWS({ type: "config/entity_registry/list" })).find((x) => x.platform === NEU && x.unique_id === `${e.entry_id}_${s}`) || {}).entity_id;
let r = await dialog("wechselrichter", { wr_typ: ART, wr_host: "127.0.0.1", wr_port: PORT, wr_geraet: GERAET });
check(`${ART} gewählt`, r.type === "create_entry", r.type);
const SM = ART === "sungrow" ? null : await bis(() => id(`${ART}_steuermodus`), 60000), NL = await id(`${ART}_netz_laden`), NE = await id(`${ART}_netz_entladen`);
if (ART !== "sungrow") check("trockene Steuer-Entitäten da", !!(SM && NL && NE), J([SM, NL, NE])); // der Sungrow hat keine, 2.0 liest ihn nur

const karte = fs.readFileSync("custom_components/byd_hvs_manager/frontend/akku-steuerung-card.js", "utf8");
const HELFER = JSON.parse(karte.match(/const AKS_HELPERS = (\[.*?\]);\n/)[1]);
const da = new Set((await ha.callWS({ type: "get_states" })).map((x) => x.entity_id));
for (const [eid, , cfg] of HELFER) { const [dom, name] = eid.split("."); if (!da.has(eid)) await ha.callWS({ type: `${dom}/create`, ...cfg, name }); }
const MODUS = "input_select.akku_modus", STUFE = "input_select.akku_vollladen", ZULETZT = "input_datetime.akku_zuletzt_voll";
check("Helfer der Karte da", !!(await bis(async () => (await zustand(MODUS)) && (await zustand(STUFE)) && (await zustand(ZULETZT)), 15000)));
await dienst("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
await dienst("input_number", "set_value", { entity_id: "input_number.akku_vollladen_tage", value: 14 });
// Mit Kostal ist die Akku-Steuerung auf „Nur beobachten“ eingerichtet, mit SMA nie geöffnet (der Weg aus der Anleitung)
if (ART === "kostal") {
  r = await dialog("steuerung", { steuerung_stufe: "beobachten", steuerung_ziel: "seitenleiste", wechselrichter: { st_steuermodus: SM, st_netz_laden: NL, st_netz_entladen: NE }, helfer: {},
    erweitert: { st_opt_auto: "auto", st_opt_laden: "charge_from_grid", st_opt_entladen: "discharge_to_grid", st_opt_sperren: "block_discharging" } });
  check("Akku-Steuerung „Nur beobachten“", r.type === "create_entry", `${r.type} ${J(r.errors || {})}`);
}

const EINST = { vl_ladeleistung: 1500, vl_hoechstdauer: 1, vl_end_spannung: 3.45, vl_endleistung: 500, vl_abbruch: 3.7, vl_neuer_versuch: 3, vl_ankuendigen: 0, vl_voll_soc: 99.5, vl_kapazitaet: 12.8 };
const pruefzeit = () => vorlage("{% set n = now() + timedelta(seconds=120 - (1 if now().second < 50 else 0) * 60) %}{{ n.strftime('%H:%M') }}:00");
const jetzt = () => vorlage("{{ utcnow().isoformat() }}");
const stand = async () => (await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${e.entry_id}`)).json()).data.vollladen;
async function fall(dialogStufe, helfer, tage) {  // stellt alles, wartet über die Prüfzeit hinweg
  for (const m of await meldungen()) await dienst("persistent_notification", "dismiss", { notification_id: m.notification_id });
  await dienst("input_text", "set_value", { entity_id: "input_text.akku_vollladen_merker", value: "" });
  await dienst("input_select", "select_option", { entity_id: STUFE, option: helfer });
  await dienst("input_datetime", "set_datetime", { entity_id: ZULETZT, timestamp: Number(await vorlage(`{{ (as_timestamp(now()) - ${tage} * 86400) | int }}`)) });
  const ab = await jetzt(), pz = await pruefzeit();
  const x = await dialog("vollladen", { vollladen_stufe: dialogStufe, einstellungen: { vl_pruefzeit: pz, ...EINST }, entitaeten: {} });
  if (x.type !== "create_entry") { check(`Vollladen „${dialogStufe}“ gespeichert`, false, J(x.errors || x)); return { ab, m: [], s: null }; }
  const s = await stand();
  await bis(async () => (await vorlage(`{{ now().strftime('%H:%M:%S') > '${pz.slice(0, 5)}:12' }}`)) === "True", 150000);
  return { ab, m: await meldungen(), s };
}

const abo = await funktionenAbo(URL0, dir);
check("Karte, Vollladen „Aus“: kein Grund „wechselrichter“, denn erinnern geht (Z-235), und nur_erinnern schon hier (Z-242)", abo.vollladen()?.wirksam === "aus" &&
  abo.vollladen().grund === null && abo.vollladen().nur_erinnern === true, J(abo.vollladen()));
let f = await fall("aktiv", "Nur erinnern", 20);
check("Karte: Vollladen ist wirksam „aktiv“, aber nur_erinnern (Z-235)", await bis(() => { const v = abo.vollladen(); return v?.wirksam === "aktiv" && v.grund === null && v.nur_erinnern === true; }), J(abo.vollladen()));
check("Dialog „Aktiv“: Vollladen läuft und ist wirksam „aktiv“ (braucht keinen Wechselrichter)", f.s && f.s.laeuft && f.s.wirksam === "aktiv", J(f.s));
check("„Nur erinnern“, seit 20 Tagen nicht voll: Meldung kommt", f.m.length === 1 && f.m[0].title === "Akku – bitte einmal voll laden" &&
  f.m[0].message.startsWith("Der Akku war seit 20 Tagen nicht voll (eingestellt: alle 14 Tage).") && !f.m[0].message.includes("Laden aus Netz"), J(f.m.map((m) => [m.title, m.message])));
check("… Akku-Modus unberührt", (await wert(MODUS)) === "Automatik");
f = await fall("aktiv", "Nur erinnern", 5);
check("vor 5 Tagen voll: keine Meldung", f.m.length === 0, J(f.m));
f = await fall("beobachten", "Nur erinnern", 20);
let log = await logbuch(f.ab);
check("Dialog „Nur beobachten“: keine Meldung, nur Logbuch", f.m.length === 0 && log.some((x) => x.includes("Akku – bitte einmal voll laden")), J({ m: f.m, log: log.slice(-6) }));

// Von selbst voll (Sonne oder Serviceladung): „zuletzt voll“ rückt nach, die Erinnerung bleibt aus
await fall("aktiv", "Nur erinnern", 13);
await dienst("byd_hvs", "nachbau_setzen", { werte: { soc: 100 } });
const voll = await bis(async () => Number(await vorlage(`{{ as_timestamp(now()) - state_attr('${ZULETZT}', 'timestamp') }}`)) < 600, 420000);
check("Akku war voll: „zuletzt voll“ steht auf jetzt", voll, await wert(ZULETZT));
await dienst("byd_hvs", "nachbau_setzen", { werte: { soc: 55 } });

// Helfer „Aktiv“ (Z-132): Es lüde niemand – darum nur die Erinnerung, keine Meldung „Lädt jetzt“, der Akku-Modus bleibt
f = await fall("aktiv", "Aktiv", 20);
check("Helfer „Aktiv“: erinnert nur und sagt, dass 2.0 den Wechselrichter nicht steuert", f.m.length === 1 && f.m[0].title === "Akku – bitte einmal voll laden" &&
  f.m[0].message.includes("kann deinen Wechselrichter noch nicht steuern"), J(f.m.map((m) => [m.title, m.message])));
check("… Akku-Modus und Merker unberührt", (await wert(MODUS)) === "Automatik" && (await wert("input_boolean.akku_vollladen_eingriff")) === "off");

// Gerätetest: Die bloße Erinnerung sperrt ihn nicht, eine andere Funktion auf „Aktiv“ schon (hier lehnt er immer ab: 1080 = 0)
if (ART === "kostal") {
  r = await dialog("kostal_geraetetest",
    { kt_erlaubt: true, kt_bestaetigt: true, kt_ui: "01.30", kt_wartezeit: 60, kt_schritt: 30 });
  check("Gerätetest erlaubt", r.type === "create_entry", `${r.type} ${J(r.errors || {})}`);
  const knopf = await bis(() => id("kostal_geraetetest_start"), 20000);
  const gruende = async () => { try { await dienst("button", "press", { entity_id: knopf }); return "gestartet"; } catch (x) { return `${x?.message || ""} ${J(x?.translation_placeholders || {})}`; } };
  const AN = /steht auf „Aktiv“|set to “Active”/;
  await dienst("button", "press", { entity_id: await id("kostal_probe_knopf") });  // frische Lese-Probe, sonst ist das der erste Grund
  let g = await bis(async () => { const x = await gruende(); return x.includes("Lese-Probe") || x.includes("read probe") ? null : x; }, 60000);
  check("Vollladen „Aktiv“ (erinnert nur): kein Grund gegen den Gerätetest", g && /Extern über Protokoll \(Modbus TCP\)|External via protocol \(Modbus TCP\)/.test(g) && !AN.test(g), g);
  r = await dialog("netzladen_sanft", { sanft_stufe: "aktiv", einstellungen: { ns_stufe1_spannung: 3.4, ns_stufe1_leistung: 1200, ns_stufe2_spannung: 3.41, ns_stufe2_leistung: 600, ns_hinweis: 45 }, entitaeten: {} });
  g = await gruende();
  check("eine andere Funktion auf „Aktiv“: Grund genannt", AN.test(g), g);
}
const n = await nachbau();
check("über den ganzen Test: keine Schreib-Anfrage am Nachbau", n.schreiben === 0, J(n));
abo.zu(); ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
