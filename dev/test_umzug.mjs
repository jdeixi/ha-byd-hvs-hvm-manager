// Umzug 1.x → 2.0 im Wegwerf-HA (Z-005), in einem FRISCHEN Ordner (2.0 war dort nie eingerichtet):
//   sh dev/wegwerf_ha.sh <neuer Ordner> start mit-alt ; node dev/test_umzug.mjs <neuer Ordner>
// Ablauf: 1.x mit eigenen Einstellungen und Zustand → 1.x deaktivieren → 2.0 hinzufügen mit „übernehmen“ → gleiche IDs,
// Plattform 2.0, Einstellungen, Zustand, Verlauf → Rückweg gemessen (2.0 löschen, 1.x an) → zweiter Umzug → Sperre, wenn
// 1.x wieder angeht → 1.x löschen → Neustart. Startet den Container dreimal neu. Nur Testdaten (Adresse aus TEST-NET-1).
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import crypto from "node:crypto";
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CONTAINER = process.env.HA_CONTAINER || "zwei-null-ha";
const NEU = "fronius_battery_manager", ALT = "byd_hvs_logger";
const REPO = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const KOMP = process.env.KOMPONENTE || path.join(REPO, "custom_components", NEU);
const dir = process.argv[2];
if (!dir) { console.error("Ordner fehlt"); process.exit(2); }
let ok = 0, fail = 0;
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} ${name}${info !== "" ? `  (${info})` : ""}`); return cond; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const J = (x) => JSON.stringify(x);
const messung = [];  // Rückweg: was herauskommt, nicht was herauskommen soll

let ha;
async function verbinden() {
  for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 180) process.exit(2); await sleep(1000); }
  ha = await haTest(dir);
  for (let i = 0; i < 120; i++) { if ((await ha.callWS({ type: "get_config" })).state === "RUNNING") break; await sleep(1000); }
  await sleep(3000);
}
async function neustart() { ha.close(); execFileSync("docker", ["restart", CONTAINER]); await verbinden(); }
await verbinden();
const flow = (handler) => ha.api("/api/config/config_entries/flow", { handler, show_advanced_options: false });
const step = (id, data) => ha.api(`/api/config/config_entries/flow/${id}`, data);
const eintraege = (domain) => ha.callWS({ type: "config_entries/get", domain });
const zustandE = async (domain) => (await eintraege(domain)).map((e) => e.state).join(",");
const warteAuf = async (domain, soll, s = 40) => { for (let i = 0; i < s; i++) { if ((await zustandE(domain)) === soll) return true; await sleep(1000); } return false; };
const sperren = (entry_id, aus) => ha.callWS({ type: "config_entries/disable", entry_id, disabled_by: aus ? "user" : null });
const loeschen = (entry_id) => ha.fetchWithAuth(`/api/config/config_entries/entry/${entry_id}`, { method: "DELETE" });
const register = () => ha.callWS({ type: "config/entity_registry/list" });
const geraete = () => ha.callWS({ type: "config/device_registry/list" });
const zustaende = async () => Object.fromEntries((await ha.callWS({ type: "get_states" })).map((s) => [s.entity_id, s.state]));
const vorlage = async (tpl) => (await (await ha.fetchWithAuth("/api/template", { method: "POST", body: J({ template: tpl }) })).text()).trim();
// Dateien eines Ordners mit Prüfsumme (Tagesarchiv, Tageslogs): darf sich durch den Umzug nicht ändern
const abbild = (d) => { const out = {}; const lauf = (x) => { if (!fs.existsSync(x)) return; for (const n of fs.readdirSync(x)) { const q = path.join(x, n); if (fs.statSync(q).isDirectory()) lauf(q); else out[path.relative(d, q)] = crypto.createHash("sha1").update(fs.readFileSync(q)).digest("hex"); } }; lauf(d); return out; };
const speicher = (name) => { const q = path.join(dir, ".storage", name); return fs.existsSync(q) ? JSON.parse(fs.readFileSync(q, "utf8")) : null; };
const speichern = (name, data) => { const q = path.join(dir, ".storage", name); const alt = speicher(name) || { version: 1, minor_version: 1, key: name, data: {} }; alt.data = { ...alt.data, ...data }; fs.writeFileSync(q, J(alt)); };
const ARCHIV = path.join(dir, "byd_hvs_logger", "archiv"), LOGS = path.join(dir, "tageslogs_test");

if ((await eintraege(NEU)).length) { console.error("Ordner nicht frisch: 2.0 ist schon eingerichtet"); process.exit(2); }

// 1) Nachbau byd_hvs und 1.x mit eigenen Einstellungen
if (!(await eintraege("byd_hvs")).length) await ha.api("/api/config/config_entries/flow", { handler: "byd_hvs" });
await sleep(3000);
const OPT1 = { abfrage_s: 45, bmslog_h: 3, akku_adresse: "192.0.2.10", akku_port: 8081 };
let f = await flow(ALT), r = await step(f.flow_id, OPT1);
check("1.x eingerichtet (Abfrage 45 s, BMS-Log 3 h, Adresse, Port 8081)", r.type === "create_entry", r.type);
check("1.x läuft", await warteAuf(ALT, "loaded"));
await sleep(5000);  // Kennzahl-Sensoren legt 1.x erst nach dem Start an
const alt1 = (await eintraege(ALT))[0];
// Tageslogs-Ordner in 1.x einstellen (Formular von 1.x mit seinen Werten, nur der Ordner neu)
fs.mkdirSync(LOGS, { recursive: true });
{
  const of = await ha.api("/api/config/config_entries/options/flow", { handler: alt1.entry_id });
  const eingabe = {};
  for (const s of of.data_schema || []) { const v = s.description && s.description.suggested_value !== undefined ? s.description.suggested_value : s.default; if (v !== undefined && v !== null && v !== "") eingabe[s.name] = v; }
  eingabe.tageslogs_ordner = "/config/tageslogs_test";
  const or = await ha.api(`/api/config/config_entries/options/flow/${of.flow_id}`, eingabe);
  check("1.x: Tageslogs-Ordner eingestellt", or.type === "create_entry", J(or.errors || or.type));
  OPT1.tageslogs_ordner = "/config/tageslogs_test";
  await sleep(8000);  // 1.x schreibt nach dem Einstellen gleich die letzten Tage (eigener Lauf, gehört zu 1.x)
}
// Variante AUSGLEICH_AN=1 (1.x ab 1.2.0, B-095): Der Nutzer hat „Ausgleich aufgeholt“ in 1.x eingeschaltet – der Sensor
// muss in 2.0 eingeschaltet bleiben und einen Zustand haben. Ohne die Variante bleibt er ab Werk aus (Prüfung unten).
const AUSGLEICH_AN = process.env.AUSGLEICH_AN === "1";
if (AUSGLEICH_AN) {
  const ag1 = (await register()).find((e) => e.config_entry_id === alt1.entry_id && e.unique_id === `${alt1.entry_id}_ausgleich_aufgeholt`);
  check("Variante: 1.x hat „Ausgleich aufgeholt“, ab Werk aus", !!ag1 && ag1.disabled_by === "integration", J(ag1 && [ag1.entity_id, ag1.disabled_by]));
  if (ag1) {
    await ha.callWS({ type: "config/entity_registry/update", entity_id: ag1.entity_id, disabled_by: null });  // HA lädt 1.x nach ~30 s neu
    const t0 = Date.now();
    while (Date.now() - t0 < 90000 && [undefined, "unavailable"].includes((await zustaende())[ag1.entity_id])) await sleep(2000);
    await sleep(5000);
    check("Variante: in 1.x eingeschaltet, mit Zustand", (await zustaende())[ag1.entity_id] !== undefined, (await zustaende())[ag1.entity_id]);
  }
}
// Variante MODUL_AN=1 (1.x ab 1.3.0, B-096): „Rückstand je Modul“ in 1.x eingeschaltet (so beim Nutzer). Gefährlich wäre
// ein Lauf von 2.0, der nicht auf dem übernommenen Stand aufsetzt. Darum bekommt der Stand einen zweiten Turm, den es im
// Recorder nicht gibt: Den fasst ein Lauf nie an – er muss nach jedem Lauf von 2.0 noch genau so im Speicher stehen.
const MODUL_AN = process.env.MODUL_AN === "1";
if (MODUL_AN) {
  const ml1 = (await register()).find((e) => e.config_entry_id === alt1.entry_id && e.unique_id === `${alt1.entry_id}_modul_rueckstand`);
  check("Variante: 1.x hat „Rückstand je Modul“, ab Werk aus", !!ml1 && ml1.disabled_by === "integration", J(ml1 && [ml1.entity_id, ml1.disabled_by]));
  if (ml1) {
    await ha.callWS({ type: "config/entity_registry/update", entity_id: ml1.entity_id, disabled_by: null });  // HA lädt 1.x nach ~30 s neu
    const t0 = Date.now();
    while (Date.now() - t0 < 90000 && [undefined, "unavailable"].includes((await zustaende())[ml1.entity_id])) await sleep(2000);
    await sleep(5000);
    check("Variante: „Rückstand je Modul“ in 1.x eingeschaltet, mit Zustand", (await zustaende())[ml1.entity_id] !== undefined, (await zustaende())[ml1.entity_id]);
  }
}
const von1 = (await register()).filter((e) => e.config_entry_id === alt1.entry_id);
const ids = von1.map((e) => e.entity_id).sort(), schluessel = Object.fromEntries(von1.map((e) => [e.entity_id, e.unique_id.slice(alt1.entry_id.length + 1)]));
check("1.x hat Entitäten, darunter die Kennzahlen", ids.length >= 14 && ids.includes("sensor.akku_tiefste_zellspannung"), `${ids.length}`);
const vomNutzerAus = ids.find((i) => i.startsWith("button.") && i.includes("tageslogs"));
// ab Werk aus (1.x ab 1.2.0: „Ausgleich aufgeholt“, experimentell): bleibt beim Umzug aus, hat keinen Zustand
// (mit AUSGLEICH_AN=1 ist er schon vor dieser Zeile eingeschaltet und zählt wie jede andere Entität)
const abWerkAus = new Set(von1.filter((e) => e.disabled_by === "integration").map((e) => e.entity_id));
const sollAus = (i, sonst) => (i === vomNutzerAus ? "user" : abWerkAus.has(i) ? "integration" : sonst);
const ohneZustand = (i) => i === vomNutzerAus || abWerkAus.has(i);
await ha.callWS({ type: "config/entity_registry/update", entity_id: vomNutzerAus, disabled_by: "user" });
const zVorher = await zustaende();
check("Kennzahl von 1.x zeigt den Nachbau (3,3 V)", zVorher["sensor.akku_tiefste_zellspannung"] === "3.3", zVorher["sensor.akku_tiefste_zellspannung"]);
const t0 = new Date().toISOString();
await sleep(2000);

// 2) 1.x deaktivieren, Zustand des BMS-Logs setzen (zuletzt vor 1 h), neu starten (HA liest .storage beim Start)
await sperren(alt1.entry_id, true);
await sleep(2000);
const regAus = await register();
check("deaktiviert: Entitäten von 1.x „vom Eintrag“ aus, eine „vom Nutzer“", regAus.filter((e) => ids.includes(e.entity_id)).every((e) => e.disabled_by === sollAus(e.entity_id, "config_entry")));
let zuletzt = new Date(Math.floor(Date.now() / 1000) * 1000 - 3600e3);
const datei = path.join(dir, ".storage", `${ALT}.bmslog`);
const inhalt = fs.existsSync(datei) ? JSON.parse(fs.readFileSync(datei, "utf8")) : { version: 1, minor_version: 1, key: `${ALT}.bmslog`, data: {} };
inhalt.data.last = zuletzt.toISOString();
fs.writeFileSync(datei, J(inhalt));
// Tagesarchiv: lief „heute 00:25“ erfolgreich (dann ist bis morgen nichts fällig); dazu ein Tag im Archiv
const archivZuletzt = await vorlage("{{ now().replace(hour=0, minute=25, second=0, microsecond=0).isoformat() }}");
speichern(`${ALT}.archiv`, { last: archivZuletzt, ok: true, result: "Test" });
// 1.x liegt im Ordner alt-<Zeit> (dev/wegwerf_ha.sh bindet es von dort ein)
const altKomp = () => path.join(dir, fs.readdirSync(dir).filter((n) => /^alt-\d+$/.test(n)).sort().pop(), "custom_components", ALT);
// Rückstand je Modul (1.x ab 1.3.0, B-096): Stand im Speicher von 1.x aus erfundenen Daten, letzter Lauf vor 1 h. Gerechnet
// mit dem Kern der eingerichteten 1.x – bis 1.3.2 fehlt darin „verlust“, den 2.0 beim ersten Lauf selbst anlegt.
const mitModulSoc = Object.values(schluessel).includes("modul_rueckstand");
let modulSocZuletzt = new Date(Math.floor(Date.now() / 1000) * 1000 - 3600e3).toISOString();
const modulSocStand = mitModulSoc ? JSON.parse(execFileSync("python3", [path.join(REPO, "dev", "modul_soc_stand.py"), altKomp(), String(Date.now() / 1000)], { encoding: "utf8" })).zustand : null;
if (MODUL_AN && modulSocStand) modulSocStand.towers["2"] = JSON.parse(J(modulSocStand.towers["1"]));  // Turm ohne Recorder-Daten
const nachLauf = (ms) => !!ms.zustand && J((ms.zustand.towers || {})["2"]) === J(modulSocStand.towers["2"]) && Date.parse(ms.letzter_lauf) >= Date.parse(modulSocZuletzt);
// ab 1.x 1.4.1 (B-134) steht dort auch, seit wann das Abfrageintervall gilt; der Umzug nimmt es mit, 2.0 stellt es nicht neu
const modulSocTakt = Math.floor(Date.now() / 1000) - 7200;
if (mitModulSoc) speichern(`${ALT}.modul_soc`, { zustand: modulSocStand, letzter_lauf: modulSocZuletzt, takt_seit: modulSocTakt });
fs.mkdirSync(ARCHIV, { recursive: true });
if (!fs.existsSync(path.join(ARCHIV, "20260102.json"))) fs.writeFileSync(path.join(ARCHIV, "20260102.json"), J({ day: "2026-01-02", test: true }));
await neustart();
const archivVorher = abbild(ARCHIV), logsVorher = abbild(LOGS);
console.log(`   (Tagesarchiv ${Object.keys(archivVorher).length} Dateien, Tageslogs ${Object.keys(logsVorher).length} Dateien vor dem Umzug)`);

// 3) 2.0 hinzufügen: Schritt „Von 1.x übernehmen“
async function umziehen(name) {
  f = await flow(NEU);
  check(`${name}: Dialog fragt „Von 1.x übernehmen“ mit Zahl der Entitäten`, f.type === "form" && f.step_id === "umzug" && f.description_placeholders && f.description_placeholders.anzahl === String(ids.length), `${f.type} ${f.step_id || f.reason || ""} ${J(f.description_placeholders || {})}`);
  r = await step(f.flow_id, { uebernehmen: true });
  check(`${name}: eingerichtet`, r.type === "create_entry", r.type);
  check(`${name}: 2.0 läuft`, await warteAuf(NEU, "loaded"));
  await sleep(4000);
  return (await eintraege(NEU))[0];
}
async function pruefen(name, neu, mitAlt = true) {
  const reg = await register(), z = await zustaende(), dev = (await geraete()).find((d) => d.config_entries.includes(neu.entry_id));
  const meine = ids.map((i) => reg.find((e) => e.entity_id === i));
  check(`${name}: alle ${ids.length} IDs noch da`, meine.every(Boolean), ids.filter((i, k) => !meine[k]).join(", "));
  check(`${name}: gehören jetzt 2.0 (Plattform, Eintrag, unique_id)`, meine.every((e) => e && e.platform === NEU && e.config_entry_id === neu.entry_id && e.unique_id === `${neu.entry_id}_${schluessel[e.entity_id]}`),
    J(meine.filter((e) => e && (e.platform !== NEU || e.unique_id !== `${neu.entry_id}_${schluessel[e.entity_id]}`)).map((e) => [e.entity_id, e.platform, e.unique_id])));
  check(`${name}: eingeschaltet, nur die vom Nutzer ausgeschaltete bleibt aus`, meine.every((e) => e && e.disabled_by === sollAus(e.entity_id, null)), J(meine.filter((e) => e && e.disabled_by).map((e) => [e.entity_id, e.disabled_by])));
  check(`${name}: am Gerät „Fronius Battery Manager“`, !!dev && dev.name === "Fronius Battery Manager" && meine.filter((e) => e && !e.disabled_by).every((e) => e.device_id === dev.id), dev ? dev.name : "kein Gerät");
  check(`${name}: keine ID mit „_2“ von 2.0`, !reg.some((e) => e.platform === NEU && /_2$/.test(e.entity_id)), reg.filter((e) => e.platform === NEU && /_2$/.test(e.entity_id)).map((e) => e.entity_id).join(", "));
  check(`${name}: Werte da (Kennzahl 3,3 V)`, z["sensor.akku_tiefste_zellspannung"] === "3.3" && ids.filter((i) => !ohneZustand(i)).every((i) => z[i] !== undefined && z[i] !== "unavailable"),
    J(ids.filter((i) => !ohneZustand(i) && (z[i] === undefined || z[i] === "unavailable"))));
  if (Object.values(schluessel).includes("ausgleich_aufgeholt")) {  // 1.x ab 1.2.0 (B-095): 2.0 kennt den Sensor auch
    const ag = reg.filter((e) => e.platform === NEU && e.unique_id === `${neu.entry_id}_ausgleich_aufgeholt`);
    const soll = AUSGLEICH_AN ? null : "integration";
    check(`${name}: „Ausgleich aufgeholt“ übernommen, eine Entität, ${AUSGLEICH_AN ? "weiter eingeschaltet, mit Zustand" : "weiter ab Werk aus"}`,
      ag.length === 1 && ag[0].disabled_by === soll && ids.includes(ag[0].entity_id) && (!AUSGLEICH_AN || (z[ag[0].entity_id] !== undefined && z[ag[0].entity_id] !== "unavailable")),
      J(ag.map((e) => [e.entity_id, e.disabled_by, z[e.entity_id]])));
  }
  if (mitModulSoc) {  // 1.x ab 1.3.0 (B-096): Entität zieht um und bleibt aus oder an, der Stand geht mit
    const ml = reg.filter((e) => e.platform === NEU && e.unique_id === `${neu.entry_id}_modul_rueckstand`);
    check(`${name}: „Rückstand je Modul“ übernommen, eine Entität, ${MODUL_AN ? "weiter eingeschaltet, mit Zustand" : "weiter ab Werk aus"}`,
      ml.length === 1 && ml[0].disabled_by === (MODUL_AN ? null : "integration") && ids.includes(ml[0].entity_id)
      && (!MODUL_AN || (z[ml[0].entity_id] !== undefined && z[ml[0].entity_id] !== "unavailable")),
      J(ml.map((e) => [e.entity_id, e.disabled_by, z[e.entity_id]])));
    const ms = (speicher(`${NEU}.modul_soc`) || {}).data || {};
    // gleich nach dem Umzug (vor dem ersten Lauf, 120 s nach dem Laden) genau der Stand von 1.x; eingeschaltet danach der
    // Stand eines Laufs, der darauf aufsetzt (Turm 2 unverändert, letzter Lauf nicht älter)
    const frisch = name === "Umzug" || name === "Zweiter Umzug";
    check(`${name}: Stand „Rückstand je Modul“ ${frisch || !MODUL_AN ? "von 1.x übernommen (der jüngere letzte Lauf)" : "baut auf dem übernommenen auf"}`,
      frisch || !MODUL_AN ? ms.letzter_lauf === modulSocZuletzt && J(ms.zustand) === J(modulSocStand) : nachLauf(ms),
      J({ letzter_lauf: ms.letzter_lauf, soll: modulSocZuletzt, tuerme: Object.keys((ms.zustand || {}).towers || {}) }));
    check(`${name}: „seit wann gilt das Abfrageintervall“ übernommen (B-134)`, ms.takt_seit === modulSocTakt, `${ms.takt_seit} / ${modulSocTakt}`);
  }
  const lz = z[ids.find((i) => /bms_log_zuletzt/.test(i))], nx = z[ids.find((i) => /bms_log_nachster/.test(i))];
  check(`${name}: BMS-Log zuletzt wie bei 1.x, nächstes Lesen 3 h danach (nicht sofort)`, Date.parse(lz) === zuletzt.getTime() && Date.parse(nx) === zuletzt.getTime() + 3 * 3600e3, `${lz} / ${nx}`);
  const az = (speicher(`${NEU}.archiv`) || {}).data || {};
  check(`${name}: Tagesarchiv-Zustand übernommen (letzter Lauf heute 00:25)`, az.last === archivZuletzt && az.ok === true, J(az));
  check(`${name}: Tagesarchiv und Tageslogs unverändert`, J(abbild(ARCHIV)) === J(archivVorher) && J(abbild(LOGS)) === J(logsVorher),
    `${Object.keys(abbild(ARCHIV)).length}/${Object.keys(archivVorher).length} · ${Object.keys(abbild(LOGS)).length}/${Object.keys(logsVorher).length}`);
  if (mitAlt) check(`${name}: 1.x-Eintrag bleibt, deaktiviert`, (await eintraege(ALT)).length === 1 && (await eintraege(ALT))[0].disabled_by === "user");
}
let neu = await umziehen("Umzug");
await pruefen("Umzug", neu);
if (MODUL_AN) {  // erster Lauf von 2.0 (120 s nach dem Laden) auf dem übernommenen Stand
  const mlId = ids.find((i) => schluessel[i] === "modul_rueckstand");
  const t0 = Date.now();
  let st = null;
  while (Date.now() - t0 < 240000) {
    st = (await ha.callWS({ type: "get_states" })).find((x) => x.entity_id === mlId);
    if (st && st.attributes.letzter_lauf && Date.parse(st.attributes.letzter_lauf) > Date.parse(modulSocZuletzt)) break;
    await sleep(5000);
  }
  const ms = (speicher(`${NEU}.modul_soc`) || {}).data || {};
  check("Umzug: erster Lauf von 2.0 setzt auf dem übernommenen Stand auf (Turm 2 unverändert, ohne Fehler)",
    !!st && st.attributes.fehler === null && Date.parse(st.attributes.letzter_lauf) > Date.parse(modulSocZuletzt) && nachLauf(ms) && ms.letzter_lauf === st.attributes.letzter_lauf,
    J({ letzter_lauf: st && st.attributes.letzter_lauf, fehler: st && st.attributes.fehler, gespeichert: ms.letzter_lauf, tuerme: Object.keys((ms.zustand || {}).towers || {}) }));
  const t1 = ((ms.zustand || {}).towers || {})["1"] || {};
  messung.push(`Dauerverlust: Stand von 1.x ${"verlust" in modulSocStand.towers["1"] ? "mit" : "ohne"} Merker, nach dem Lauf Turm 1 ${"verlust" in t1 ? "mit" : "ohne"}; Status ${J(st && st.attributes.verlust_status)}`);
  messung.push(`Rückstand je Modul nach dem ersten Lauf von 2.0: Turm 1 ${J(t1.layout) === J(modulSocStand.towers["1"].layout) ? "wie übernommen" : `neu angefangen (Recorder hat ${J(t1.layout)})`}, Zustand ${st && st.state}`);
}
// Einstellungen: im Formular „Allgemein“ von 2.0 stehen die Werte von 1.x
f = await ha.api("/api/config/config_entries/options/flow", { handler: neu.entry_id });
const allg = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "allgemein" });
const wert = (name) => { const s = (allg.data_schema || []).find((x) => x.name === name); return s ? (s.description && s.description.suggested_value !== undefined ? s.description.suggested_value : s.default) : undefined; };
const gesehen = Object.fromEntries(Object.keys(OPT1).map((k) => [k, wert(k)]));
check("Umzug: Einstellungen von 1.x im Formular von 2.0", Object.keys(OPT1).every((k) => String(gesehen[k]) === String(OPT1[k])), J(gesehen));
await ha.fetchWithAuth(`/api/config/config_entries/options/flow/${allg.flow_id}`, { method: "DELETE" });
// Verlauf: dieselbe ID hat Werte von vor dem Umzug
const verlauf = await ha.callWS({ type: "history/history_during_period", start_time: t0.replace(/\.\d+Z$/, "Z"), entity_ids: ["sensor.akku_tiefste_zellspannung"], minimal_response: true, no_attributes: true });
const zeilen = (verlauf["sensor.akku_tiefste_zellspannung"] || []);
check("Umzug: Verlauf der Kennzahl reicht über den Umzug zurück", zeilen.length >= 1 && zeilen.some((z) => z.s === "3.3"), `${zeilen.length} Zeilen`);

// 4) Rückweg (gemessen): 2.0 löschen, 1.x wieder einschalten
await loeschen(neu.entry_id);
await sleep(2000);
await sperren(alt1.entry_id, false);
check("Rückweg: 1.x läuft wieder", await warteAuf(ALT, "loaded"));
await sleep(5000);
{
  const reg = await register(), z = await zustaende();
  const von = reg.filter((e) => e.config_entry_id === alt1.entry_id), gleich = ids.filter((i) => von.some((e) => e.entity_id === i));
  messung.push(`Rückweg: 1.x hat ${von.length} Entitäten, ${gleich.length} von ${ids.length} mit der alten ID; `
    + `andere: ${von.filter((e) => !ids.includes(e.entity_id)).map((e) => e.entity_id).join(", ") || "–"}; `
    + `Kennzahl ${z["sensor.akku_tiefste_zellspannung"]}; vom Nutzer aus: ${(von.find((e) => e.entity_id === vomNutzerAus) || {}).disabled_by ?? "nicht da"}`);
}

// 5) zweiter Umzug (nach dem Rückweg): 1.x hat inzwischen später gelesen → der jüngere Stand gilt, nicht der alte von 2.0
await sperren(alt1.entry_id, true);
await sleep(2000);
zuletzt = new Date(Math.floor(Date.now() / 1000) * 1000 - 1800e3);
speichern(`${ALT}.bmslog`, { last: zuletzt.toISOString() });
// (mit MODUL_AN hat 2.0 inzwischen selbst gerechnet – 1.x muss jünger sein, sonst gilt zu Recht der Stand von 2.0)
if (mitModulSoc) { modulSocZuletzt = MODUL_AN ? new Date(Math.floor(Date.now() / 1000) * 1000 - 2e3).toISOString() : zuletzt.toISOString(); speichern(`${ALT}.modul_soc`, { letzter_lauf: modulSocZuletzt }); }
await neustart();
neu = await umziehen("Zweiter Umzug");
const vomNutzerNachRueckweg = ((await register()).find((e) => e.entity_id === vomNutzerAus) || {}).disabled_by;
if (vomNutzerNachRueckweg !== "user") messung.push(`Zweiter Umzug: „${vomNutzerAus}“ ist ${vomNutzerNachRueckweg ?? "an"} (nach dem Rückweg)`);
await ha.callWS({ type: "config/entity_registry/update", entity_id: vomNutzerAus, disabled_by: "user" });
for (const [an, sch] of [[AUSGLEICH_AN, "ausgleich_aufgeholt"], [MODUL_AN, "modul_rueckstand"]]) {
  if (!an) continue;  // wie oben: Der Rückweg legt die Entitäten von 1.x neu an, der Sensor ist dann wieder ab Werk aus
  const agId = ids.find((i) => schluessel[i] === sch);
  const vorher = ((await register()).find((e) => e.entity_id === agId) || {}).disabled_by;
  if (vorher !== null) {
    messung.push(`Zweiter Umzug: „${agId}“ ist ${vorher ?? "nicht da"} (nach dem Rückweg)`);
    await ha.callWS({ type: "config/entity_registry/update", entity_id: agId, disabled_by: null });  // HA lädt 2.0 nach ~30 s neu
    const t0 = Date.now();  // erst ein echter Zustand zählt: beim Neuladen steht kurz „unavailable“ da
    while (Date.now() - t0 < 90000 && [undefined, "unavailable"].includes((await zustaende())[agId])) await sleep(2000);
    await sleep(5000);
  }
}
await sleep(1000);
await pruefen("Zweiter Umzug", neu);

// 6) Sperre: 1.x wird eingeschaltet, während 2.0 läuft → 2.0 hält an; 1.x aus, 2.0 neu laden → läuft
await sperren(alt1.entry_id, false);
check("Sperre: 2.0 hält an, wenn 1.x eingeschaltet wird", await warteAuf(NEU, "setup_error", 30), await zustandE(NEU));
await sleep(4000);
{
  const reg = await register();
  const zwei = reg.filter((e) => e.config_entry_id === alt1.entry_id);
  messung.push(`1.x wieder an nach dem Umzug: ${zwei.length} neue Entitäten von 1.x, z. B. ${zwei.slice(0, 3).map((e) => e.entity_id).join(", ") || "–"}`);
}
await sperren(alt1.entry_id, true);
await sleep(2000);
await ha.api(`/api/config/config_entries/entry/${neu.entry_id}/reload`, {});
check("Sperre: 1.x aus, 2.0 neu geladen → läuft", await warteAuf(NEU, "loaded"));

// 7) 1.x löschen → die übernommenen Entitäten bleiben; Neustart → alles noch da, Umzug nicht wiederholt
await loeschen(alt1.entry_id);
await sleep(3000);
check("1.x gelöscht", (await eintraege(ALT)).length === 0);
check("nach dem Löschen kein Gerät von 1.x mehr", !(await geraete()).some((d) => d.identifiers.some((i) => i[0] === ALT)));
await pruefen("Nach dem Löschen von 1.x", neu, false);
check("Reste von 1.x („_2“) mit 1.x verschwunden", !(await register()).some((e) => e.platform === ALT));
await neustart();
await pruefen("Nach dem Neustart", neu, false);
console.log("   (warte 5,5 min: erster Takt des Tagesarchivs und des BMS-Logs nach dem Start)");
await sleep(330e3);
await pruefen("5,5 min nach dem Neustart", neu, false);

ha.close();
console.log("\nGemessen:\n" + messung.map((m) => "  · " + m).join("\n"));
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
