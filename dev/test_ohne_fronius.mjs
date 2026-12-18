// Stufe 1 für Tester mit anderem Wechselrichter: frisches Home Assistant ohne 1.x und ohne fronius_modbus, nur byd_hvs.
//   OHNE_FM=1 sh dev/wegwerf_ha.sh <Ordner> start ; node dev/test_ohne_fronius.mjs <Ordner>
// Prüft: 2.0 lässt sich ohne Umzug einrichten und läuft; Entitäten und Gerät; Warnungen speichern; der Dialog
// „Akku-Steuerung“ öffnet sich und speichert „Aus“; Diagnose lädt; Karten-Dateien werden ausgeliefert; keine Fehler von
// 2.0 im Protokoll. Nur Testdaten.
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CONTAINER = process.env.HA_CONTAINER || "zwei-null-ha";
const NEU = "byd_hvs_manager";
const dir = process.argv[2];
if (!dir) { console.error("Ordner des Wegwerf-HA fehlt"); process.exit(2); }
let ok = 0, fail = 0;
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} ${name}${info !== "" ? `  (${info})` : ""}`); return cond; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const J = (x) => JSON.stringify(x);

for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 180) process.exit(2); await sleep(1000); }
const ha = await haTest(dir);
for (let i = 0; i < 120; i++) { if ((await ha.callWS({ type: "get_config" })).state === "RUNNING") break; await sleep(1000); }
const alle = () => ha.callWS({ type: "get_states" });
const eintraege = (domain) => ha.callWS({ type: "config_entries/get", domain });

// ---- Ausgangslage: kein 1.x, kein fronius_modbus, byd_hvs da ----
// Nachbau byd_hvs einrichten (wie beim Tester: byd_hvs ist da)
if (!(await eintraege("byd_hvs")).length) {
  const f = await ha.api("/api/config/config_entries/flow", { handler: "byd_hvs" });
  check("Nachbau byd_hvs eingerichtet", f.type === "create_entry", f.type);
  await sleep(3000);
}
check("kein 1.x (byd_hvs_logger)", (await eintraege("byd_hvs_logger")).length === 0);
check("kein fronius_modbus", (await eintraege("fronius_modbus")).length === 0 && !(await alle()).some((s) => s.entity_id.startsWith("number.nachbau_wr_")));
check("byd_hvs liefert Ladestand und Module", (await alle()).some((s) => s.entity_id === "sensor.byd_state_of_charge") &&
  (await alle()).some((s) => s.entity_id.startsWith("sensor.byd_tower_")));

// ---- Einrichten ohne Umzug ----
let f = await ha.api("/api/config/config_entries/flow", { handler: NEU });
check("Dialog ohne Umzug-Frage", f.type === "form" && f.step_id === "user", `${f.type} ${f.step_id || f.reason || ""}`);
const r = await ha.api(`/api/config/config_entries/flow/${f.flow_id}`, { abfrage_s: 0, bmslog_h: "0", akku_port: 8080 });
check("2.0 lässt sich einrichten", r.type === "create_entry" && r.title === "BYD HVS/HVM Manager", `${r.type} ${r.title || ""}`);
let e = null;
for (let i = 0; i < 30; i++) { e = (await eintraege(NEU))[0]; if (e && e.state === "loaded") break; await sleep(1000); }
check("2.0 läuft", e && e.state === "loaded", e ? e.state : "kein Eintrag");

const reg = await ha.callWS({ type: "config/entity_registry/list" });
const eig = reg.filter((x) => x.platform === NEU);
check("Entitäten angelegt", eig.length >= 10, String(eig.length));
const ger = (await ha.callWS({ type: "config/device_registry/list" })).filter((d) => d.identifiers.some(([dom]) => dom === NEU));
check("ein Gerät „BYD HVS/HVM Manager“", ger.length === 1 && ger[0].name === "BYD HVS/HVM Manager", ger.map((d) => d.name).join(","));

// ---- Optionen ----
async function optionen(schritt) {
  const a = await ha.api("/api/config/config_entries/options/flow", { handler: e.entry_id });
  return ha.api(`/api/config/config_entries/options/flow/${a.flow_id}`, { next_step_id: schritt });
}
const werte = (schema) => Object.fromEntries((schema || []).map((k) => [k.name, k.type === "expandable" ? werte(k.schema) : (k.default ?? (k.description || {}).suggested_value)])
  .filter(([, v]) => v !== undefined && v !== null && v !== ""));
let w = await optionen("warnungen");
check("Dialog „Warnungen“ öffnet sich", w.type === "form", w.type);
const w2 = await ha.api(`/api/config/config_entries/options/flow/${w.flow_id}`, werte(w.data_schema));
check("Warnungen speichern (Vorgaben)", w2.type === "create_entry", `${w2.type} ${J(w2.errors || {})}`);
let s = await optionen("steuerung");
check("Dialog „Akku-Steuerung“ öffnet sich ohne fronius_modbus", s.type === "form", s.type);
const sw = { ...werte(s.data_schema), steuerung_stufe: "aus" };
const s2 = await ha.api(`/api/config/config_entries/options/flow/${s.flow_id}`, sw);
check("Akku-Steuerung „Aus“ speichern", s2.type === "create_entry", `${s2.type} ${J(s2.errors || {})}`);
await sleep(2000);
e = (await eintraege(NEU))[0];
check("2.0 läuft nach dem Speichern weiter", e.state === "loaded", e.state);

// ---- Diagnose und Karten ----
const dg = await ha.fetchWithAuth(`/api/diagnostics/config_entry/${e.entry_id}`);
check("Diagnose lädt", dg.status === 200, String(dg.status));
for (const datei of ["akku-zellen-card.js", "akku-steuerung-card.js", "akku-bilanz-card.js"]) {
  const k = await ha.fetchWithAuth(`/${NEU}/frontend/${datei}`);
  check(`Karte ${datei} wird ausgeliefert`, k.status === 200, String(k.status));
}

// ---- Protokoll ----
await sleep(3000);
const log = execFileSync("sh", ["-c", `docker logs ${CONTAINER} 2>&1`], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 }).split("\n");
const fehler = log.filter((z) => /ERROR|Traceback/.test(z) && /byd_hvs_manager/.test(z));
check("keine Fehler von 2.0 im Protokoll", fehler.length === 0, fehler.slice(0, 3).join(" | ").slice(0, 400));

ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
