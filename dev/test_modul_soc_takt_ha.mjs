// „Rückstand je Modul“ nennt den Grund, wenn er nicht lernen kann (Z-055/Z-056, 1.x B-134/B-135) im Wegwerf-HA: Der Sensor zeigt den üblichen
// Abstand der Abfragen; nach einer Änderung des Abfrageintervalls gelten die alten Abstände nicht mehr – auch bei ausgeschaltetem
// Sensor und nach einem Neustart. Nur erfundene Daten (dev/modul_soc_stand.py, hier mit Abfrage alle 120 s; bis 80 s lernt er).
//   sh dev/wegwerf_ha.sh <Ordner> start ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_modul_soc_takt_ha.mjs <Ordner>
// Etwa 6 Minuten; startet den Container einmal neu (HA_CONTAINER).
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CONTAINER = process.env.HA_CONTAINER || "zwei-null-ha";
const NEU = "fronius_battery_manager", dir = process.argv[2];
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
const REPO = path.resolve(path.dirname(new URL(import.meta.url).pathname.replace(/%20/g, " ")), "..");
const komp = process.env.KOMPONENTE || path.join(REPO, "custom_components", NEU);
const datei = path.join(dir, ".storage", `${NEU}.modul_soc`);
const speicher = () => { try { return JSON.parse(fs.readFileSync(datei, "utf8")).data; } catch { return null; } };
const reg = async (uid) => (await ha.callWS({ type: "config/entity_registry/list" })).find((e) => e.platform === NEU && e.unique_id.endsWith(uid));
const zustand = async (id) => (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id === id);
const bis = async (f, s) => { const t0 = Date.now(); while (Date.now() - t0 < s * 1000) { const v = await f().catch(() => null); if (v) return v; await sleep(1500); } return null; };
const jetzt = () => Date.now() / 1000;

for (const alt of await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_logger" }))
  if (!alt.disabled_by) await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
const eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);
const num = (await reg("_abfrage_s")).entity_id, ml = await reg("_modul_rueckstand");
const stelle = async (v) => { await ha.callWS({ type: "call_service", domain: "number", service: "set_value", service_data: { entity_id: num, value: v } }); await sleep(2500); };
check("Sensor ist ab Werk aus", !!ml && ml.disabled_by === "integration", ml && ml.disabled_by);

// 1) Sensor aus: eine echte Änderung wird gemerkt, derselbe Wert nicht
await stelle(40);
const s1 = speicher();
check("Sensor aus, Intervall geändert: Zeitpunkt gemerkt, sonst nichts", !!s1 && s1.takt_seit > jetzt() - 30 && s1.zustand === null && s1.letzter_lauf === null, J(s1));
await sleep(2000); await stelle(40);
check("derselbe Wert noch einmal: nichts neu gemerkt", J(speicher()) === J(s1), J(speicher()));

// 2) Stand aus Abfragen alle 120 s, dann den Sensor einschalten (HA lädt 2.0 nach etwa 30 s neu)
const stand = JSON.parse(execFileSync("python3", [path.join(REPO, "dev", "modul_soc_stand.py"), komp, String(jetzt()), "120"], { encoding: "utf8" }));
fs.writeFileSync(datei, J({ version: 1, minor_version: 1, key: `${NEU}.modul_soc`, data: stand }));
await ha.callWS({ type: "config/entity_registry/update", entity_id: ml.entity_id, disabled_by: null });
const A = ((await bis(async () => { const z = await zustand(ml.entity_id); return z && z.attributes.abfrage_abstand_s && z.attributes.abfrage_abstand_s.length ? z : null; }, 90)) || { attributes: {} }).attributes;
check("Abfrage alle 120 s: der Sensor nennt 120 s (höchstens 80), lernt 0 Sprünge", J(A.abfrage_abstand_s) === "[120]" && A.abfrage_abstand_max_s === 80
  && J(A.widerstand_spruenge) === "[0]" && J(A.status) === J([["lernt", "lernt", "lernt"]]), J({ ab: A.abfrage_abstand_s, max: A.abfrage_abstand_max_s, n: A.widerstand_spruenge, st: A.status }));
const diag = (await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${eintrag.entry_id}`)).json()).data.modul_rueckstand;
check("Diagnose nennt den Abstand, keine Messwerte", !!diag && diag.tuerme[0].abfrage_abstand_s === 120 && !/"ah"|rueckstand_ah|messwert|cell_voltages/.test(J(diag)), J(diag && diag.tuerme));

// 3) Intervall auf 20 s: sofort „noch offen“, Gelerntes bleibt
await stelle(20);
const B = (await zustand(ml.entity_id)).attributes, s2 = speicher();
check("Intervall geändert: Abstand sofort wieder offen", J(B.abfrage_abstand_s) === "[null]" && B.letzter_lauf === A.letzter_lauf, J(B.abfrage_abstand_s));
check("Gelerntes und letzter Lauf bleiben gespeichert", !!s2 && s2.takt_seit > jetzt() - 30 && J(s2.zustand) === J(stand.zustand) && Date.parse(s2.letzter_lauf) === Date.parse(stand.letzter_lauf), J({ t: s2 && s2.takt_seit, l: s2 && s2.letzter_lauf }));

// 4) Neustart: aus dem Speicher weiter offen; der erste Lauf (nach 2 min) ohne Fehler, der Zeitpunkt bleibt
ha.close(); execFileSync("docker", ["restart", "-t", "30", CONTAINER]); await verbinden();
const C = await bis(async () => { const z = await zustand(ml.entity_id); return z && z.attributes.abfrage_abstand_s && z.attributes.abfrage_abstand_s.length ? z : null; }, 60);
check("nach dem Neustart: weiter offen, Intervall 20 s", !!C && J(C.attributes.abfrage_abstand_s) === "[null]" && Number((await zustand(num)).state) === 20, J(C && C.attributes.abfrage_abstand_s));
const L = await bis(async () => { const z = await zustand(ml.entity_id); return z && z.attributes.letzter_lauf && z.attributes.letzter_lauf !== A.letzter_lauf ? z : null; }, 240);
check("erster Lauf danach ohne Fehler, Zeitpunkt der Änderung unverändert", !!L && L.attributes.fehler === null && speicher().takt_seit === s2.takt_seit, J(L && { f: L.attributes.fehler, ab: L.attributes.abfrage_abstand_s }));
const log = (await ha.callWS({ type: "system_log/list" })).filter((l) => J(l).includes(NEU) && !/companion integration from 1\.x/.test(J(l)) && /Rückstand|modul_soc/.test(J(l)));
check("keine Warnung zu „Rückstand je Modul“ im Protokoll", log.length === 0, J(log).slice(0, 300));

await ha.callWS({ type: "config/entity_registry/update", entity_id: ml.entity_id, disabled_by: "user" });
ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
