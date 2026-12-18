// Kostal nur lesen (Z-071) im Wegwerf-HA gegen den Nachbau dev/nachbau/kostal_wr (Modbus TCP 127.0.0.1:6502 im
// Container), dazu der Nachbau SMA für den Wechsel zwischen den Herstellern.
//   OHNE_FM=1 SMA_WR=1 KOSTAL_WR=1 sh dev/wegwerf_ha.sh <Ordner> start ; node dev/test_kostal_ha.mjs <Ordner>
// Prüft: Dialog „Wechselrichter“ (Kostal in der Liste, Fehler ohne Adresse, Port/Gerät 1502/71 statt der SMA-Werte),
// Lese-Probe bestanden, laufende Werte, Knopf, Wortfolge ABCD, externe Steuerung nicht über Modbus, alte Firmware, G1, stummes Gerät,
// Diagnose ohne Adresse, Wechsel Kostal → SMA → Fronius ohne verwaiste Entitäten – und dass nie eine Schreib-Anfrage
// und nie eine Anfrage auf ein Register mit der Seriennummer ankam. Nur Testdaten.
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CONTAINER = process.env.HA_CONTAINER || "zwei-null-ha";
const NEU = "byd_hvs_manager", ADR = "127.0.0.1", PORT = 6502;
const dir = process.argv[2];
if (!dir) { console.error("Ordner des Wegwerf-HA fehlt"); process.exit(2); }
let ok = 0, fail = 0;
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} ${name}${info !== "" ? `  (${info})` : ""}`); return cond; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const J = (x) => JSON.stringify(x);

for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 180) process.exit(2); await sleep(1000); }
const ha = await haTest(dir);
for (let i = 0; i < 120; i++) { if ((await ha.callWS({ type: "get_config" })).state === "RUNNING") break; await sleep(1000); }
const eintraege = (domain) => ha.callWS({ type: "config_entries/get", domain });
const dienst = (d, s, data = {}, antwort = false) => ha.callWS({ type: "call_service", domain: d, service: s, service_data: data, ...(antwort ? { return_response: true } : {}) });
const nachbau = async () => (await dienst("kostal_wr", "zustand", {}, true)).response;
const zustand = async (id) => (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id === id);
const bis = async (f, ms = 20000) => { const t = Date.now(); for (;;) { const v = await f(); if (v || Date.now() - t > ms) return v; await sleep(1000); } };

check("Nachbau Kostal läuft", (await nachbau()) !== undefined, J(await nachbau()));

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
e = await bis(async () => { const x = (await eintraege(NEU))[0]; return x && x.state === "loaded" ? x : null; }, 30000);
check("2.0 läuft", !!e);

async function wrDialog(eingabe) {
  const a = await ha.api("/api/config/config_entries/options/flow", { handler: e.entry_id });
  const b = await ha.api(`/api/config/config_entries/options/flow/${a.flow_id}`, { next_step_id: "wechselrichter" });
  if (!eingabe) return b;
  return ha.api(`/api/config/config_entries/options/flow/${b.flow_id}`, eingabe);
}
const vorgaben = (f) => J(f.data_schema.map((k) => [k.name, k.default ?? null]));
const leer = await wrDialog();
const arten = ((leer.data_schema.find((k) => k.name === "wr_typ") || {}).selector || {}).select?.options;
check("Dialog: Kostal in der Liste", J(arten) === J(["fronius", "sma", "kostal", "sungrow"]), J(arten));
let r = await wrDialog({ wr_typ: "kostal", wr_host: "", wr_port: 502, wr_geraet: 3 });
check("Kostal ohne Adresse: Fehler", r.type === "form" && (r.errors || {}).wr_host === "wr_host", `${r.type} ${J(r.errors)}`);
r = await wrDialog({ wr_typ: "kostal", wr_host: "kein name!", wr_port: 502, wr_geraet: 3 });
check("Kostal mit ungültiger Adresse: Fehler", r.type === "form" && (r.errors || {}).wr_host === "wr_host", `${r.type} ${J(r.errors)}`);

// ---- Kostal wählen, Port/Gerät unverändert (502/3) → 1502/71 ----
r = await wrDialog({ wr_typ: "kostal", wr_host: ADR, wr_port: 502, wr_geraet: 3 });
check("Kostal mit den SMA-Werten speichern", r.type === "create_entry", `${r.type} ${J(r.errors || {})}`);
await sleep(5000);
e = await bis(async () => { const x = (await eintraege(NEU))[0]; return x && x.state === "loaded" ? x : null; }, 30000);
check("Dialog danach: Kostal, 1502, 71", vorgaben(await wrDialog()) === J([["wr_typ", "kostal"], ["wr_host", null], ["wr_port", 1502], ["wr_geraet", 71]]),
  vorgaben(await wrDialog()));
const reg = async () => (await ha.callWS({ type: "config/entity_registry/list" })).filter((x) => x.platform === NEU);
const id = async (schluessel) => ((await reg()).find((x) => x.unique_id === `${e.entry_id}_${schluessel}`) || {}).entity_id;
for (const [pt, gr] of [[1502, 3], [502, 71]]) {
  r = await wrDialog({ wr_typ: "kostal", wr_host: ADR, wr_port: pt, wr_geraet: gr });
  check(`Kostal mit ${pt}/${gr} → 1502/71`, r.type === "create_entry" && vorgaben(await wrDialog()) ===
    J([["wr_typ", "kostal"], ["wr_host", null], ["wr_port", 1502], ["wr_geraet", 71]]), vorgaben(await wrDialog()));
}
let probeId = await bis(() => id("kostal_probe"), 30000);
let p = await bis(async () => { const s = await zustand(probeId); return s && s.state === "keine_verbindung" ? s : null; }, 40000);
check("1502 (nichts da): Probe „keine Verbindung“ ohne Hinweise", p && J(p.attributes.hinweise) === "[]", p ? J(p.attributes).slice(0, 200) : "kein Ergebnis");
check("keine Verbindung: Fehler ohne Adresse", p && !J(p.attributes).includes(ADR), p && p.attributes.fehler);

// ---- Kostal mit Port des Nachbaus ----
r = await wrDialog({ wr_typ: "kostal", wr_host: ` ${ADR} `, wr_port: PORT, wr_geraet: 71 });
check("Kostal mit Port 6502 speichern", r.type === "create_entry", `${r.type} ${J(r.errors || {})}`);
await sleep(5000);
probeId = await bis(() => id("kostal_probe"), 30000);
check("Sensor „Kostal-Lese-Probe“ angelegt", !!probeId, probeId);
const knopfId = await id("kostal_probe_knopf");
check("Knopf „Kostal-Lese-Probe starten“ angelegt", !!knopfId, knopfId);
const wId = {};
for (const k of ["soc", "akku_w", "netz_w", "ac_w"]) wId[k] = await id(`kostal_${k}`);
check("vier Wert-Sensoren angelegt", Object.values(wId).every(Boolean), J(wId));
const namen = (await ha.callWS({ type: "get_states" })).filter((s) => [probeId, knopfId, ...Object.values(wId)].includes(s.entity_id))
  .map((s) => s.attributes.friendly_name).sort();
check("Namen auf Deutsch", namen.some((n) => /Kostal-Lese-Probe$/.test(n)) && namen.some((n) => /Kostal Akkuleistung$/.test(n)) &&
  namen.some((n) => /Kostal-Lese-Probe starten$/.test(n)), J(namen));
p = await bis(async () => { const s = await zustand(probeId); return s && s.state === "bestanden" ? s : null; }, 60000);
check("Probe: bestanden", !!p, p ? "" : J((await zustand(probeId))?.attributes).slice(0, 300));
check("Probe: Modell, Firmware, Wortfolge", p && p.attributes.modell === "PLENTICORE plus 5.5" &&
  p.attributes.firmware === "MC 01.52 · IOC 05.11" && p.attributes.reihenfolge === "CDAB", p && J([p.attributes.modell, p.attributes.firmware, p.attributes.reihenfolge]));
check("Probe: Werte", p && p.attributes.wert_soc === 57 && p.attributes.wert_akku_w === -800 && p.attributes.wert_steuerung === 2 &&
  p.attributes.wert_soc_genau === 57.4 && p.attributes.wert_spannung_v === 402.1, p && J(p.attributes).slice(0, 400));
check("Probe: keine Hinweise, nur der Sollwert NaN", p && J(p.attributes.hinweise) === "[]" && J(p.attributes.nicht_lesbar) === J(["sollwert_w: NaN"]),
  p && J([p.attributes.hinweise, p.attributes.nicht_lesbar]));
check("Probe: ohne SMA-Feld „funktion_04“", p && !("funktion_04" in p.attributes));
const soc = await zustand(wId.soc), akku = await zustand(wId.akku_w), netz = await zustand(wId.netz_w), ac = await zustand(wId.ac_w);
check("Ladestand 57 %", soc && soc.state === "57" && soc.attributes.unit_of_measurement === "%", soc && `${soc.state} ${soc.attributes.unit_of_measurement}`);
check("Akkuleistung −800 W (laden)", akku && akku.state === "-800" && akku.attributes.unit_of_measurement === "W", akku && akku.state);
check("Zähler −350 W, AC 1830,5 W", netz && netz.state === "-350.0" && ac && ac.state === "1830.5", `${netz && netz.state} ${ac && ac.state}`);
let n = await nachbau();
check("nur Funktion 03, keine Schreib-Anfrage, keine Seriennummer", J(Object.keys(n.anfragen)) === J(["3"]) && n.schreiben === 0 && n.serien === 0, J(n));
check("höchstens eine Verbindung zugleich, danach zu", n.hoechstens_offen === 1 && n.offen === 0, J(n));

// ---- laufendes Lesen (alle 30 s) ----
await dienst("kostal_wr", "setzen", { werte: { 514: ["u16", 63], 582: ["s16", 1500] } });
const neu = await bis(async () => { const s = await zustand(wId.soc); return s && s.state === "63" ? s : null; }, 45000);
check("laufendes Lesen: Ladestand 63 %", !!neu, neu ? neu.state : (await zustand(wId.soc)).state);
check("laufendes Lesen: Akku 1500 W (entladen)", (await zustand(wId.akku_w)).state === "1500", (await zustand(wId.akku_w)).state);

// ---- Wortfolge ABCD: Probe merkt sie sich, laufendes Lesen nimmt sie ----
await dienst("kostal_wr", "setzen", { abcd: true, werte: { 5: ["u16", 1], 210: ["f32", 63.2] } });
await dienst("button", "press", { entity_id: knopfId });
p = await bis(async () => { const s = await zustand(probeId); return s && s.attributes.reihenfolge === "ABCD" ? s : null; }, 60000);
check("Knopf + ABCD: bestanden, ohne Hinweise", p && p.state === "bestanden" && J(p.attributes.hinweise) === "[]", p ? J([p.state, p.attributes.hinweise]) : "unverändert");
await dienst("kostal_wr", "setzen", { werte: { 252: ["f32", -420.5] } });
const abcd = await bis(async () => { const s = await zustand(wId.netz_w); return s && s.state === "-420.5" ? s : null; }, 45000);
check("laufendes Lesen mit ABCD: Zähler −420,5 W", !!abcd, (await zustand(wId.netz_w)).state);

// ---- falsche Wortfolge, Steuerung nicht über Modbus, G1 ----
await dienst("kostal_wr", "setzen", { werte: { 5: ["u16", 0], 1080: ["u16", 0] } });
await dienst("button", "press", { entity_id: knopfId });
p = await bis(async () => { const s = await zustand(probeId); return s && s.attributes.reihenfolge === "CDAB" ? s : null; }, 60000);
check("Wortfolge passt nicht + 1080 = 0: zwei Hinweise", p && p.state === "bestanden" &&
  J([...p.attributes.hinweise].sort()) === J(["byte_reihenfolge", "steuerung_nicht_modbus"]), p ? J(p.attributes.hinweise) : "unverändert");
const leerZaehler = async () => J([(await zustand(wId.netz_w)).state, (await zustand(wId.ac_w)).state]);
check("Wortfolge passt nicht: Zähler und AC leer statt falscher Zahl", (await leerZaehler()) === J(["unknown", "unknown"]), await leerZaehler());
await sleep(35000);
check("… auch nach dem laufenden Lesen, Ladestand bleibt", (await leerZaehler()) === J(["unknown", "unknown"]) &&
  (await zustand(wId.soc)).state === "63", `${await leerZaehler()} ${(await zustand(wId.soc)).state}`);
await dienst("kostal_wr", "setzen", { abcd: false, alte_fw: true });
await dienst("button", "press", { entity_id: knopfId });
p = await bis(async () => { const s = await zustand(probeId); return s && s.attributes.reihenfolge == null && s.state === "bestanden" ? s : null; }, 60000);
check("alte Firmware: bestanden, Hinweis Steuerung unbekannt", p && J(p.attributes.hinweise) === J(["steuerung_unbekannt"]), p ? J(p.attributes.hinweise) : "unverändert");
check("alte Firmware: Register 5 und 1080 nicht lesbar", p && p.attributes.nicht_lesbar.includes("reihenfolge: Ausnahme 2") &&
  p.attributes.nicht_lesbar.includes("steuerung: Ausnahme 2"), p && J(p.attributes.nicht_lesbar));
check("alte Firmware (ab Werk CDAB, 210 passt): Zähler wieder −420,5 W", (await zustand(wId.netz_w)).state === "-420.5", (await zustand(wId.netz_w)).state);
// G1 wie an einem echten G1 mit UI 01.30.12092 gelesen: alles lesbar, 1080 = 0 (Werte 5 und 1080 hat der Test oben gesetzt)
await dienst("kostal_wr", "setzen", { alte_fw: false, g1: true });
await dienst("button", "press", { entity_id: knopfId });
p = await bis(async () => { const s = await zustand(probeId); return s && s.attributes.reihenfolge === "CDAB" && s.attributes.modell === "PLENTICORE plus" ? s : null; }, 60000);
check("G1: bestanden, alles lesbar, nur Hinweis Steuerung nicht über Modbus", p && p.state === "bestanden" &&
  J(p.attributes.nicht_lesbar) === "[]" && J(p.attributes.hinweise) === J(["steuerung_nicht_modbus"]), p ? J([p.state, p.attributes.nicht_lesbar, p.attributes.hinweise]) : "unverändert");
check("G1: Firmware MC/IOC, Sollwert 1034 = 0, Grenzen 13 A × Spannung", p && p.attributes.firmware === "MC 01.80 · IOC 01.80" &&
  p.attributes.wert_sollwert_w === 0 && Math.abs(p.attributes.wert_lade_max_w - 13 * p.attributes.wert_spannung_v) < 0.1,
  p ? J([p.attributes.firmware, p.attributes.wert_sollwert_w, p.attributes.wert_lade_max_w, p.attributes.wert_spannung_v]) : "unverändert");
check("G1: Zähler gelesen (Wortfolge bestätigt)", (await zustand(wId.netz_w)).state === "-420.5", (await zustand(wId.netz_w)).state);
await dienst("kostal_wr", "setzen", { g1: false, stumm: true });
await dienst("button", "press", { entity_id: knopfId });
p = await bis(async () => { const s = await zustand(probeId); return s && s.state === "keine_verbindung" ? s : null; }, 60000);
check("stummes Gerät: keine Verbindung", !!p, p ? p.attributes.fehler : (await zustand(probeId)).state);
check("Wert-Sensoren dann nicht verfügbar", (await zustand(wId.soc)).state === "unavailable", (await zustand(wId.soc)).state);
await dienst("kostal_wr", "setzen", { stumm: false });
p = await bis(async () => { const s = await zustand(probeId); return s && s.state === "bestanden" ? s : null; }, 100000);
check("Gerät wieder da: Probe läuft von selbst wieder (ohne Knopf)", !!p, (await zustand(probeId)).state);
const zurueck = await bis(async () => { const s = await zustand(wId.netz_w); return s && s.state === "-420.5" ? s : null; }, 45000);
check("… und Zähler −420,5 W, Ladestand 63 %", !!zurueck && (await zustand(wId.soc)).state === "63",
  `${(await zustand(wId.netz_w)).state} ${(await zustand(wId.soc)).state}`);

// ---- Diagnose ----
const dg = await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${e.entry_id}`)).json();
const w = (dg.data || dg).wechselrichter || {};
check("Diagnose: Kostal, Adresse gesetzt, Port geschwärzt, Gerät 71, Probe dabei", w.typ === "kostal" && w.adresse_gesetzt === true &&
  w.port === "**REDACTED**" && w.geraet === 71 && !!w.probe, J(w).slice(0, 300));
check("Diagnose: Adresse steht nirgends", !J(dg).includes(ADR), J(dg).match(/.{40}127\.0\.0\.1.{20}/)?.[0] || "");

// ---- Wechsel Kostal → SMA (mit den Kostal-Werten 1502/71 → 502/3) ----
r = await wrDialog({ wr_typ: "sma", wr_host: ADR, wr_port: 1502, wr_geraet: 71 });
check("auf SMA wechseln", r.type === "create_entry", r.type);
await sleep(6000);
check("Dialog danach: SMA, 502, 3", vorgaben(await wrDialog()) === J([["wr_typ", "sma"], ["wr_host", null], ["wr_port", 502], ["wr_geraet", 3]]),
  vorgaben(await wrDialog()));
const smaId = await bis(() => id("sma_probe"), 30000);
check("SMA-Sensoren angelegt", !!smaId, smaId);
let alle = (await reg()).map((x) => x.unique_id);
check("keine Kostal-Entitäten mehr", !alle.some((u) => u.includes("_kostal_")), J(alle.filter((u) => u.includes("_kostal_"))));
let v1 = (await nachbau()).anfragen;
await sleep(35000);
let v2 = (await nachbau()).anfragen;
check("mit SMA fragt 2.0 den Kostal nicht mehr", J(v1) === J(v2), `${J(v1)} → ${J(v2)}`);

// ---- zurück auf Fronius ----
r = await wrDialog({ wr_typ: "fronius", wr_host: ADR, wr_port: 502, wr_geraet: 3 });
check("zurück auf Fronius speichern", r.type === "create_entry", r.type);
await sleep(8000);
alle = (await reg()).map((x) => x.unique_id);
check("Fronius: keine SMA- und keine Kostal-Entitäten", !alle.some((u) => /_(sma|kostal)_/.test(u)), J(alle.filter((u) => /_(sma|kostal)_/.test(u))));
e = (await eintraege(NEU))[0];
check("2.0 läuft weiter", e.state === "loaded", e.state);

n = await nachbau();
check("über den ganzen Test: keine Schreib-Anfrage, keine Seriennummer, nur 03", n.schreiben === 0 && n.serien === 0 &&
  J(Object.keys(n.anfragen)) === J(["3"]), J(n));
const log = execFileSync("sh", ["-c", `docker logs ${CONTAINER} 2>&1`], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
const fehler = log.split("\n").filter((z) => /ERROR|Traceback/.test(z) && /byd_hvs_manager|kostal_wr|sma_wr/.test(z));
check("keine Fehler im Protokoll", fehler.length === 0, fehler.slice(0, 3).join(" | ").slice(0, 400));
check("Protokoll ohne Adresse in Kostal-Zeilen", !log.split("\n").some((z) => /Kostal/.test(z) && z.includes(ADR)));

ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
