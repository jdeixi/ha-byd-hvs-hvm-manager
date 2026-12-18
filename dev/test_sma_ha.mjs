// SMA nur lesen (Z-069) im Wegwerf-HA gegen den Nachbau dev/nachbau/sma_wr (Modbus TCP 127.0.0.1:5502 im Container).
//   OHNE_FM=1 SMA_WR=1 sh dev/wegwerf_ha.sh <Ordner> start ; node dev/test_sma_ha.mjs <Ordner>
// Prüft: Dialog „Wechselrichter“ (Fehler ohne Adresse, Speichern), Lese-Probe bestanden, laufende Werte, Knopf, Versatz,
// stummes Gerät, Diagnose ohne Adresse, zurück auf Fronius – und dass nie eine Schreib-Anfrage ankam. Nur Testdaten.
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CONTAINER = process.env.HA_CONTAINER || "zwei-null-ha";
const NEU = "byd_hvs_manager", ADR = "127.0.0.1";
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
const nachbau = async () => (await dienst("sma_wr", "zustand", {}, true)).response;
const zustand = async (id) => (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id === id);
const bis = async (f, ms = 20000) => { const t = Date.now(); for (;;) { const v = await f(); if (v || Date.now() - t > ms) return v; await sleep(1000); } };

check("Nachbau SMA läuft", (await nachbau()) !== undefined, J(await nachbau()));

// Nachbau byd_hvs einrichten (wie beim Tester: byd_hvs ist da)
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
const leer = await wrDialog();
check("Dialog „Wechselrichter“ öffnet sich", leer.type === "form" && leer.step_id === "wechselrichter", `${leer.type} ${leer.step_id}`);
check("Vorgabe Fronius, Port 502, Gerät 3", J(leer.data_schema.map((k) => [k.name, k.default ?? null])) ===
  J([["wr_typ", "fronius"], ["wr_host", null], ["wr_port", 502], ["wr_geraet", 3]]), J(leer.data_schema.map((k) => [k.name, k.default])));
let r = await wrDialog({ wr_typ: "sma", wr_host: "", wr_port: 5502, wr_geraet: 3 });
check("SMA ohne Adresse: Fehler", r.type === "form" && (r.errors || {}).wr_host === "wr_host", `${r.type} ${J(r.errors)}`);
r = await wrDialog({ wr_typ: "sma", wr_host: "kein name!", wr_port: 5502, wr_geraet: 3 });
check("SMA mit ungültiger Adresse: Fehler", r.type === "form" && (r.errors || {}).wr_host === "wr_host", `${r.type} ${J(r.errors)}`);
r = await wrDialog({ wr_typ: "sma", wr_host: ` ${ADR} `, wr_port: 5502, wr_geraet: 3 });
check("SMA speichern", r.type === "create_entry", `${r.type} ${J(r.errors || {})}`);

// ---- nach dem Neuladen: Entitäten, Probe, Werte ----
const reg = async () => (await ha.callWS({ type: "config/entity_registry/list" })).filter((x) => x.platform === NEU);
const id = async (schluessel) => ((await reg()).find((x) => x.unique_id === `${e.entry_id}_${schluessel}`) || {}).entity_id;
const probeId = await bis(() => id("sma_probe"), 30000);
check("Sensor „SMA-Lese-Probe“ angelegt", !!probeId, probeId);
const knopfId = await id("sma_probe_knopf");
check("Knopf „SMA-Lese-Probe starten“ angelegt", !!knopfId, knopfId);
const wId = {};
for (const k of ["soc", "laden_w", "entladen_w", "ac_w"]) wId[k] = await id(`sma_${k}`);
check("vier Wert-Sensoren angelegt", Object.values(wId).every(Boolean), J(wId));
let p = await bis(async () => { const s = await zustand(probeId); return s && s.state !== "unknown" && s.state !== "unavailable" ? s : null; }, 30000);
check("Probe: bestanden", p && p.state === "bestanden", p ? `${p.state} ${J(p.attributes)}` : "kein Ergebnis");
check("Probe: Modell STP5.0-3SE-40", p && p.attributes.modell === "STP5.0-3SE-40", p && p.attributes.modell);
check("Probe: Werte ohne NaN, Firmware roh", p && p.attributes.wert_soc === 57 && p.attributes.wert_spannung_v === 402.1 &&
  p.attributes.wert_firmware === "0x03270052" && J(p.attributes.nicht_lesbar) === "[]", p && J(p.attributes));
check("Probe: keine Hinweise", p && J(p.attributes.hinweise) === "[]", p && J(p.attributes.hinweise));
const soc = await zustand(wId.soc), laden = await zustand(wId.laden_w);
check("Ladestand 57 %", soc && soc.state === "57" && soc.attributes.unit_of_measurement === "%", soc && `${soc.state} ${soc.attributes.unit_of_measurement}`);
check("Ladeleistung 800 W", laden && laden.state === "800" && laden.attributes.unit_of_measurement === "W", laden && laden.state);
let n = await nachbau();
check("nur Funktion 03, keine Schreib-Anfrage", J(Object.keys(n.anfragen)) === J(["3"]) && n.schreiben === 0, J(n));
check("höchstens eine Verbindung zugleich, danach zu", n.hoechstens_offen === 1 && n.offen === 0, J(n));

// ---- laufendes Lesen (alle 30 s) ----
await dienst("sma_wr", "setzen", { werte: { 30845: 63, 31393: 0, 31395: 1500 } });
const neu = await bis(async () => { const s = await zustand(wId.soc); return s && s.state === "63" ? s : null; }, 45000);
check("laufendes Lesen: Ladestand 63 %", !!neu, neu ? neu.state : (await zustand(wId.soc)).state);
check("laufendes Lesen: Entladen 1500 W", (await zustand(wId.entladen_w)).state === "1500", (await zustand(wId.entladen_w)).state);

// ---- stilles Register und Ladestand nur über Funktion 04 ----
await dienst("sma_wr", "setzen", { still: [30059], nur_04: [30845] });
await dienst("button", "press", { entity_id: knopfId });
p = await bis(async () => { const s = await zustand(probeId); return s && J(s.attributes.funktion_04) === J(["soc"]) ? s : null; }, 40000);
check("stilles Register: Probe trotzdem bestanden", p && p.state === "bestanden", p ? p.state : (await zustand(probeId)).state);
check("stilles Register steht als „keine Antwort“ da", p && p.attributes.nicht_lesbar.includes("firmware: keine Antwort"), p && J(p.attributes.nicht_lesbar));
await dienst("sma_wr", "setzen", { werte: { 30845: 71 } });
const ueber04 = await bis(async () => { const s = await zustand(wId.soc); return s && s.state === "71" ? s : null; }, 45000);
check("laufendes Lesen nimmt 04 aus der Probe: Ladestand 71 %", !!ueber04, (await zustand(wId.soc)).state);
await dienst("sma_wr", "setzen", { still: [], nur_04: [] });

// ---- Knopf: Probe mit Versatz und mit Unsinn-Werten ----
await dienst("sma_wr", "setzen", { versatz: -1 });
await dienst("button", "press", { entity_id: knopfId });
p = await bis(async () => { const s = await zustand(probeId); return s && s.state !== "bestanden" ? s : null; }, 30000);
check("Knopf + Versatz −1: nicht bestanden", p && p.state === "nicht_bestanden", p ? `${p.state} ${J(p.attributes.nicht_lesbar)}` : "unverändert");
await dienst("sma_wr", "setzen", { versatz: 0, werte: { 31061: 1130, 41193: 2506, 30845: 99 } });
await dienst("button", "press", { entity_id: knopfId });
p = await bis(async () => { const s = await zustand(probeId); return s && s.state === "bestanden" ? s : null; }, 30000);
check("Hinweise: Steuerung nicht verfügbar, Vorgabe bleibt, SOC weicht ab", p && J([...p.attributes.hinweise].sort()) ===
  J(["rueckfall_bleibt", "soc_weicht_ab", "steuerung_nicht_verfuegbar"]), p && J(p.attributes.hinweise));
await dienst("sma_wr", "setzen", { stumm: true });
await dienst("button", "press", { entity_id: knopfId });
p = await bis(async () => { const s = await zustand(probeId); return s && s.state === "keine_verbindung" ? s : null; }, 30000);
check("stummes Gerät: keine Verbindung", !!p, p ? p.attributes.fehler : (await zustand(probeId)).state);
check("Wert-Sensoren dann nicht verfügbar", (await zustand(wId.soc)).state === "unavailable", (await zustand(wId.soc)).state);
await dienst("sma_wr", "setzen", { stumm: false });

// ---- Diagnose ----
const dg = await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${e.entry_id}`)).json();
const w = (dg.data || dg).wechselrichter || {};
check("Diagnose: SMA, Adresse gesetzt, Probe dabei", w.typ === "sma" && w.adresse_gesetzt === true && !!w.probe, J(w).slice(0, 300));
check("Diagnose: Adresse steht nirgends", !J(dg).includes(ADR), J(dg).match(/.{40}127\.0\.0\.1.{20}/)?.[0] || "");

// ---- zurück auf Fronius ----
r = await wrDialog({ wr_typ: "fronius", wr_host: ADR, wr_port: 5502, wr_geraet: 3 });
check("zurück auf Fronius speichern", r.type === "create_entry", r.type);
await sleep(8000);
const nachher = await zustand(probeId);
check("SMA-Sensor danach ohne Daten", !nachher || nachher.state === "unavailable", nachher ? nachher.state : "weg");
const v1 = (await nachbau()).anfragen;
await sleep(35000);
const v2 = (await nachbau()).anfragen;
check("mit Fronius fragt 2.0 den SMA nicht mehr", J(v1) === J(v2), `${J(v1)} → ${J(v2)}`);
e = (await eintraege(NEU))[0];
check("2.0 läuft weiter", e.state === "loaded", e.state);

n = await nachbau();
check("über den ganzen Test: keine Schreib-Anfrage, nur 03 und 04", n.schreiben === 0 &&
  Object.keys(n.anfragen).every((k) => k === "3" || k === "4"), J(n));
const log = execFileSync("sh", ["-c", `docker logs ${CONTAINER} 2>&1`], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
const fehler = log.split("\n").filter((z) => /ERROR|Traceback/.test(z) && /byd_hvs_manager|sma_wr/.test(z));
check("keine Fehler im Protokoll", fehler.length === 0, fehler.slice(0, 3).join(" | ").slice(0, 400));
check("Protokoll ohne Adresse in SMA-Zeilen", !log.split("\n").some((z) => /SMA/.test(z) && z.includes(ADR)));

ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
