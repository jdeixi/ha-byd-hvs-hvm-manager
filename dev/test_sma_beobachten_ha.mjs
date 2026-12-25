// SMA, Teststufe 3 „Nur beobachten“ im Wegwerf-HA gegen den Nachbau dev/nachbau/sma_wr – der Weg eines SMA-Testers:
// ohne fronius_modbus, SMA im Dialog „Wechselrichter“, Helfer anlegen, in der Akku-Steuerung die trockenen
// SMA-Steuer-Entitäten eintragen, Stufe „Nur beobachten“, Akku-Modus „Laden aus Netz“, Logbuch lesen.
//   OHNE_FM=1 SMA_WR=1 HA_CONTAINER=sma-test-ha HA_PORT=8210 sh dev/wegwerf_ha.sh <Ordner> start
//   HA_CONTAINER=sma-test-ha HA_TEST_URL=http://127.0.0.1:8210 node dev/test_sma_beobachten_ha.mjs <Ordner>
// Prüft: trockene SMA-Entitäten (IDs wie bei fronius_modbus), Dialog schlägt sie vor und lehnt „Aktiv“ ab; Logbuch
// „SMA: würde 41259 = 2289, 40793 = 500 W, 40795 = 500 W, … schreiben, alle 60 s neu“ (Netzladen mit kleinster = größter
// Leistung), am Ziel „41259 = 1438, …“ einmal (Automatik mit offenen Grenzen); von Hand Entladen sperren (Automatik 1438);
// 41193 = 2506 statt 2507 ändert daran nichts, der Sollwert (40151/40149) steht nie im Logbuch; 31061 = 1130 → nichts mit
// Grund; Wechsel auf Fronius räumt Entitäten und Verweise weg – und über den ganzen Test keine einzige Schreib-Anfrage am
// Nachbau. Den Neustart und andere Funktionen auf „Aktiv“ prüft schon test_kostal_beobachten_ha.mjs (gleiches Gerüst).
// Nur Testdaten.
import fs from "node:fs";
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CONTAINER = process.env.HA_CONTAINER || "zwei-null-ha";
const NEU = "byd_hvs_manager", ADR = "127.0.0.1", PORT = 5502;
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
const eintraege = (domain) => ha.callWS({ type: "config_entries/get", domain });
const dienst = (d, s, data = {}, antwort = false) => ha.callWS({ type: "call_service", domain: d, service: s, service_data: data, ...(antwort ? { return_response: true } : {}) });
const nachbau = async () => (await dienst("sma_wr", "zustand", {}, true)).response;
const zustand = async (id) => (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id === id);
const wert = async (id) => (await zustand(id))?.state;
const bis = async (f, ms = 20000) => { const t = Date.now(); for (;;) { const v = await f(); if (v || Date.now() - t > ms) return v; await sleep(1000); } };
const haJetzt = async () => (await (await ha.fetchWithAuth("/api/template", { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ template: "{{ utcnow().isoformat() }}" }) })).text()).trim();
const logbuch = async (ab) => (await ha.callWS({ type: "logbook/get_events", start_time: ab })).map((x) => x.message || "");

check("Nachbau SMA läuft", (await nachbau()) !== undefined);
await dienst("sma_wr", "zuruecksetzen");  // 41193 = 2507 (Rückfallwert), 31061 = 1129 (Steuerung verfügbar)
if (!(await eintraege("byd_hvs")).length) {
  const f = await ha.api("/api/config/config_entries/flow", { handler: "byd_hvs" });
  check("Nachbau byd_hvs eingerichtet", f.type === "create_entry", f.type);
  await sleep(3000);
}
await dienst("byd_hvs", "nachbau_setzen", { werte: { soc: 55 } });

// ---- 2.0 einrichten (ohne 1.x, ohne fronius_modbus) ----
let e = (await eintraege(NEU))[0];
if (!e) {
  const f = await ha.api("/api/config/config_entries/flow", { handler: NEU });
  const r = await ha.api(`/api/config/config_entries/flow/${f.flow_id}`, { abfrage_s: 0, bmslog_h: "0", akku_port: 8080 });
  check("2.0 eingerichtet", r.type === "create_entry", r.type);
}
const geladen = () => bis(async () => { const x = (await eintraege(NEU))[0]; return x && x.state === "loaded" ? x : null; }, 30000);
e = await geladen();
check("2.0 läuft", !!e);
check("ohne fronius_modbus (Weg eines SMA-Testers)", !(await eintraege("fronius_modbus")).length);

async function dialog(schritt, eingabe) {
  const a = await ha.api("/api/config/config_entries/options/flow", { handler: e.entry_id });
  const b = await ha.api(`/api/config/config_entries/options/flow/${a.flow_id}`, { next_step_id: schritt });
  if (!eingabe) return b;
  return ha.api(`/api/config/config_entries/options/flow/${b.flow_id}`, eingabe);
}
const reg = async () => (await ha.callWS({ type: "config/entity_registry/list" })).filter((x) => x.platform === NEU);
const id = async (schluessel) => ((await reg()).find((x) => x.unique_id === `${e.entry_id}_${schluessel}`) || {}).entity_id;
const wrWahl = async (typ) => {
  const r = await dialog("wechselrichter", { wr_typ: typ, wr_host: ADR, wr_port: PORT, wr_geraet: 3 });
  await sleep(4000);
  e = await geladen();
  return r;
};

// ---- SMA wählen: Probe, trockene Entitäten ----
let r = await wrWahl("sma");
check("SMA gewählt", r.type === "create_entry", r.type);
const probeId = await bis(() => id("sma_probe"), 30000);
const knopf = await id("sma_probe_knopf");
const probeMit = (hinweise) => bis(async () => { const s = await zustand(probeId); return s && s.state === "bestanden" && J(s.attributes.hinweise) === J(hinweise) ? s : null; }, 60000);
let probe = await probeMit([]);
check("Probe bestanden, ohne Hinweise (41193 = 2507, 31061 = 1129)", !!probe, J((await zustand(probeId))?.attributes?.hinweise));
const SM = await bis(() => id("sma_steuermodus"), 20000);
const NL = await id("sma_netz_laden"), NE = await id("sma_netz_entladen");
check("trockene Entitäten angelegt, IDs enden wie bei fronius_modbus (Karten finden sie)", J([SM, NL, NE]) ===
  J(["select.sma_speicher_steuermodus", "number.sma_netz_ladeleistung", "number.sma_netz_entladeleistung"]), J([SM, NL, NE]));
const sm0 = await zustand(SM);
check("Steuermodus: acht Werte wie fronius_modbus, steht auf „auto“, Name übersetzt", sm0 && sm0.state === "auto" &&
  sm0.attributes.options.length === 8 && /SMA/.test(sm0.attributes.friendly_name || ""),
  sm0 ? `${sm0.state} ${sm0.attributes.friendly_name}` : "fehlt");
const nl0 = await zustand(NL);
check("Netz-Ladeleistung: 0 W, max 10000", nl0 && Number(nl0.state) === 0 && nl0.attributes.max === 10000 && nl0.attributes.unit_of_measurement === "W",
  nl0 ? `${nl0.state} ${J(nl0.attributes)}` : "fehlt");
check("keine Kostal-Entitäten", !(await reg()).some((x) => x.unique_id.includes("_kostal_")));

// ---- Helfer wie die Karte „Steuerung“ (Ansehen → Anlegen): dieselbe Liste wie die Karte ----
const karte = fs.readFileSync("custom_components/byd_hvs_manager/frontend/akku-steuerung-card.js", "utf8");
const HELFER = JSON.parse(karte.match(/const AKS_HELPERS = (\[.*?\]);\n/)[1]);
const vorhanden = new Set((await ha.callWS({ type: "get_states" })).map((x) => x.entity_id));
for (const [eid, , cfg] of HELFER) {
  const [dom, name] = eid.split(".");
  if (!vorhanden.has(eid)) await ha.callWS({ type: `${dom}/create`, ...cfg, name });
}
check(`Helfer der Karte angelegt (${HELFER.length})`, (await bis(async () => {
  const da = new Set((await ha.callWS({ type: "get_states" })).map((x) => x.entity_id)); return HELFER.every(([eid]) => da.has(eid));
}, 15000)) !== null);
const MODUS = "input_select.akku_modus";
await bis(async () => (await zustand(MODUS)) && (await zustand("input_datetime.akku_steuerung_ende")), 10000);
await dienst("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
await dienst("input_number", "set_value", { entity_id: "input_number.akku_ladeleistung", value: 500 });
await dienst("input_number", "set_value", { entity_id: "input_number.akku_ziel_ladestand", value: 60 });
await dienst("input_number", "set_value", { entity_id: "input_number.akku_hochstdauer", value: 1 });

// ---- Dialog „Akku-Steuerung“ ----
const leer = await dialog("steuerung");
const abschnitt = (leer.data_schema.find((k) => k.name === "wechselrichter") || {}).schema || [];
const vorschlag = (n) => ((abschnitt.find((k) => k.name === n) || {}).description || {}).suggested_value;
check("Dialog schlägt die trockenen SMA-Entitäten vor", vorschlag("st_steuermodus") === SM && vorschlag("st_netz_laden") === NL &&
  vorschlag("st_netz_entladen") === NE, J(abschnitt.map((k) => [k.name, (k.description || {}).suggested_value])));
const WR = { st_steuermodus: SM, st_netz_laden: NL, st_netz_entladen: NE };
const eingabe = (stufe, wr = WR) => ({ steuerung_stufe: stufe, steuerung_ziel: "seitenleiste", wechselrichter: wr, helfer: {},
  erweitert: { st_opt_auto: "auto", st_opt_laden: "charge_from_grid", st_opt_entladen: "discharge_to_grid", st_opt_sperren: "block_discharging" } });
r = await dialog("steuerung", eingabe("aktiv"));
check("„Aktiv“ mit trockenen SMA-Entitäten abgelehnt", r.type === "form" && r.errors?.base === "steuer_trocken_aktiv", `${r.type} ${J(r.errors)}`);
r = await dialog("steuerung", eingabe("beobachten"));
check("„Nur beobachten“ gespeichert", r.type === "create_entry", `${r.type} ${J(r.errors || {})}`);
e = await geladen();
await sleep(2000);
const diag = async () => (await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${e.entry_id}`)).json()).data.steuerung;
let d = await diag();
check("Steuerung läuft, wirksam „beobachten“", d && d.laeuft && d.wirksam === "beobachten", J(d));

// ---- Laden aus Netz 500 W bis 60 % ----
const t1 = await haJetzt();
await dienst("input_select", "select_option", { entity_id: MODUS, option: "Laden aus Netz" });
await sleep(6000);
let texte = (await logbuch(t1)).filter((m) => m.includes("Nur beobachten"));
check("Logbuch: würde Steuermodus auf „charge_from_grid“ – SMA: würde 41259 = 2289 … schreiben",
  texte.some((m) => m.includes("„charge_from_grid“") && m.includes("SMA: würde 41259 = 2289, 40793 = ")), J(texte));
const sma = texte.filter((m) => m.includes("SMA: "));
check("zuletzt: SMA: würde 41259 = 2289, 40793 = 40795 = 500 W … schreiben, alle 60 s neu",
  sma.length > 0 && sma[sma.length - 1].includes("SMA: würde 41259 = 2289, 40793 = 500 W, 40795 = 500 W, 40797 = 0 W, " +
    "40799 = 10000 W, 40801 = 0 W schreiben, alle 60 s neu"), J(sma.slice(-1)));
check("trockene Entitäten unberührt (auto, 0)", (await wert(SM)) === "auto" && Number(await wert(NL)) === 0, `${await wert(SM)} ${await wert(NL)}`);
await dienst("byd_hvs", "nachbau_setzen", { werte: { soc: 61 } });
await sleep(8000);
texte = (await logbuch(t1)).filter((m) => m.includes("Nur beobachten"));
check("am Ziel: würde „auto“ – SMA: würde 41259 = 1438, … schreiben (einmal)",
  texte.some((m) => m.includes("„auto“") && m.endsWith("SMA: würde 41259 = 1438, 40793 = 0 W, 40795 = 10000 W, " +
    "40797 = 0 W, 40799 = 10000 W, 40801 = 0 W schreiben")), J(texte.slice(-4)));
let n = await nachbau();
check("keine Schreib-Anfrage am Nachbau", n.schreiben === 0, J(n));
await dienst("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
await dienst("byd_hvs", "nachbau_setzen", { werte: { soc: 55 } });
await sleep(2000);

// ---- von Hand: Entladen sperren, dieselbe Zeile im Logbuch, nichts geschrieben ----
const vonHand = async (dom, data) => {
  const t = await haJetzt();
  await dienst(dom, dom === "select" ? "select_option" : "set_value", data);
  await sleep(2000);
  return (await logbuch(t)).filter((m) => m.startsWith("SMA: "));
};
texte = await vonHand("select", { entity_id: SM, option: "block_discharging" });
check("von Hand Entladen sperren: SMA: würde 41259 = 1438, … 40799 = 0 W … schreiben, alle 60 s neu",
  texte.some((m) => m === "SMA: würde 41259 = 1438, 40793 = 0 W, 40795 = 10000 W, 40797 = 0 W, 40799 = 0 W, " +
    "40801 = 0 W schreiben, alle 60 s neu – Stufe 3, nichts geschrieben"), J(texte));
check("von Hand: Zustand übernommen", (await wert(SM)) === "block_discharging");

// ---- 41193 = 2506 (behält den letzten Sollwert): genau dieselben Befehle, 2.0 nutzt den Sollwert nie ----
await dienst("sma_wr", "setzen", { werte: { 41193: 2506, 30059: 0x04082704 } });  // Firmware wie beim Tester
await dienst("button", "press", { entity_id: knopf });
probe = await probeMit(["rueckfall_bleibt"]);
check("Probe: Hinweis rueckfall_bleibt", !!probe, J((await zustand(probeId))?.attributes?.hinweise));
const fw = (await zustand(probeId))?.attributes || {};
check("Probe: Firmware lesbar 4.08.39.R, roh 0x04082704", fw.firmware === "4.08.39.R" && fw.wert_firmware === "0x04082704",
  `${fw.firmware} ${fw.wert_firmware}`);
await vonHand("number", { entity_id: NL, value: 800 });
texte = await vonHand("select", { entity_id: SM, option: "charge_from_grid" });
check("41193 = 2506: Netzladen wie sonst (41259 = 2289, 40793 = 40795 = 800 W)",
  texte.some((m) => m === "SMA: würde 41259 = 2289, 40793 = 800 W, 40795 = 800 W, 40797 = 0 W, 40799 = 10000 W, " +
    "40801 = 0 W schreiben, alle 60 s neu – Stufe 3, nichts geschrieben"), J(texte));
texte = await vonHand("select", { entity_id: SM, option: "block_charging" });
check("41193 = 2506: Laden sperren wie sonst",
  texte.some((m) => m.startsWith("SMA: würde 41259 = 1438, 40793 = 0 W, 40795 = 0 W, ")), J(texte));
texte = await vonHand("select", { entity_id: SM, option: "auto" });
check("41193 = 2506: auto – einmal Automatik mit offenen Grenzen",
  texte.some((m) => m === "SMA: würde 41259 = 1438, 40793 = 0 W, 40795 = 10000 W, 40797 = 0 W, 40799 = 10000 W, 40801 = 0 W schreiben – Stufe 3, nichts geschrieben"), J(texte));

// ---- 31061 = 1130 (Steuerung nicht verfügbar): nichts, mit Grund ----
await dienst("sma_wr", "setzen", { werte: { 41193: 2507, 31061: 1130 } });
await dienst("button", "press", { entity_id: knopf });
probe = await probeMit(["steuerung_nicht_verfuegbar"]);
check("Probe: Hinweis steuerung_nicht_verfuegbar", !!probe, J((await zustand(probeId))?.attributes?.hinweise));
texte = await vonHand("select", { entity_id: SM, option: "block_discharging" });
check("31061 = 1130: SMA: würde nichts schreiben (… nicht verfügbar (31061))",
  texte.some((m) => m.startsWith("SMA: würde nichts schreiben (der Wechselrichter meldet die Steuerung als nicht verfügbar (31061))")), J(texte));
await dienst("sma_wr", "setzen", { werte: { 31061: 1129 } });
await dienst("button", "press", { entity_id: knopf });
await probeMit([]);
await dienst("select", "select_option", { entity_id: SM, option: "auto" });
await dienst("number", "set_value", { entity_id: NL, value: 0 });
check("der Sollwert (40151, 40149) steht nie im Logbuch", !(await logbuch(t1)).some((m) => /40151|40149/.test(m)));
n = await nachbau();
check("auch von Hand: keine Schreib-Anfrage", n.schreiben === 0, J(n));

const reparaturen = (await ha.callWS({ type: "repairs/list_issues" })).issues.filter((i) => i.domain === NEU);
check("keine Reparatur von 2.0", reparaturen.length === 0, J(reparaturen.map((i) => i.issue_id)));

// ---- zurück auf Fronius: trockene Entitäten weg, Verweise in der Akku-Steuerung auch ----
r = await dialog("steuerung", { ...eingabe("aus"), steuerung_stufe: "aus" });
e = await geladen();
r = await wrWahl("fronius");
check("zurück auf Fronius", r.type === "create_entry", r.type);
await sleep(4000);
check("keine SMA-Entitäten mehr", !(await reg()).some((x) => x.unique_id.includes("_sma_")));
const nachher = await dialog("steuerung");
const ab2 = (nachher.data_schema.find((k) => k.name === "wechselrichter") || {}).schema || [];
const sv = (nm) => ((ab2.find((k) => k.name === nm) || {}).description || {}).suggested_value;
check("Akku-Steuerung zeigt nicht mehr auf die entfernten Entitäten", ![SM, NL, NE].includes(sv("st_steuermodus")) &&
  ![SM, NL, NE].includes(sv("st_netz_laden")) && ![SM, NL, NE].includes(sv("st_netz_entladen")), J(ab2.map((k) => [k.name, (k.description || {}).suggested_value])));
await dialog("steuerung", { ...eingabe("aus", {}), wechselrichter: {} });

n = await nachbau();
check("über den ganzen Test: keine Schreib-Anfrage, nur 03 und 04", n.schreiben === 0 &&
  Object.keys(n.anfragen).every((k) => k === "3" || k === "4"), J(n));
await dienst("sma_wr", "zuruecksetzen");
const log = execFileSync("sh", ["-c", `docker logs ${CONTAINER} 2>&1`], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
const fehler = log.split("\n").filter((z) => /ERROR|Traceback/.test(z) && /byd_hvs_manager|kostal_wr|sma_wr/.test(z));
check("keine Fehler im Protokoll", fehler.length === 0, fehler.slice(0, 3).join(" | ").slice(0, 400));

ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
