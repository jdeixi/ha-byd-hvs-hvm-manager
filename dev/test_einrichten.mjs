// Prüfung im Wegwerf-HA 2.0: Einrichten, Laden, Ansichten, Entitäten – und dass 2.0 nicht neben der 1.x-Begleit-Integration startet.
// Vorher: sh dev/wegwerf_ha.sh <Ordner> start mit-alt   ·   Aufruf: node dev/test_einrichten.mjs <Ordner>
import fs from "node:fs";
import path from "node:path";
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200";
const NEU = "byd_hvs_manager", ALT = "byd_hvs_logger";
const dir = process.argv[2];
if (!dir) { console.error("Ordner fehlt"); process.exit(2); }

let ok = 0, fail = 0;
const J = (x) => JSON.stringify(x);
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} ${name}${info ? `  (${info})` : ""}`); };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

for (let i = 0; ; i++) {  // warten, bis HA antwortet
  try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ }
  if (i > 120) { console.error("HA antwortet nicht"); process.exit(2); }
  await sleep(1000);
}
const ha = await haTest(dir);
const flow = (handler) => ha.api("/api/config/config_entries/flow", { handler, show_advanced_options: false });
const step = (id, data) => ha.api(`/api/config/config_entries/flow/${id}`, data);
const eintraege = async (domain) => (await ha.callWS({ type: "config_entries/get", domain }));
const zustand = async (domain) => (await eintraege(domain)).map((e) => e.state).join(",");
const sperren = (entry_id, aus) => ha.callWS({ type: "config_entries/disable", entry_id, disabled_by: aus ? "user" : null });
const neuLaden = (id) => ha.api(`/api/config/config_entries/entry/${id}/reload`, {});
const warteAuf = async (domain, soll) => { for (let i = 0; i < 30; i++) { if ((await zustand(domain)) === soll) return true; await sleep(1000); } return false; };

// 1) 1.x-Begleit-Integration einrichten (falls noch nicht da)
if (!(await eintraege(ALT)).length) {
  const f = await flow(ALT);
  const r = await step(f.flow_id, { abfrage_s: 0, bmslog_h: 0, akku_port: 8080 });
  check("1.x lässt sich einrichten", r.type === "create_entry", r.type);
}
const alt = (await eintraege(ALT))[0];
if (alt.disabled_by) await sperren(alt.entry_id, false);
check("1.x läuft", await warteAuf(ALT, "loaded"), await zustand(ALT));

// 2) 2.0 einrichten, solange 1.x läuft → Abbruch
for (const e of await eintraege(NEU)) await ha.fetchWithAuth(`/api/config/config_entries/entry/${e.entry_id}`, { method: "DELETE" });  // zweiter Lauf
let f = await flow(NEU);
check("2.0 bricht ab, solange 1.x läuft", f.type === "abort" && f.reason === "alt_aktiv", `${f.type} ${f.reason || ""}`);

// 3) 1.x deaktivieren → 2.0 einrichten → geladen
await sperren(alt.entry_id, true);
check("1.x deaktiviert", (await eintraege(ALT))[0].disabled_by === "user");
f = await flow(NEU);
check("2.0 fragt zuerst „Von 1.x übernehmen“", f.type === "form" && f.step_id === "umzug", `${f.type} ${f.step_id || f.reason || ""}`);
f = await step(f.flow_id, { uebernehmen: false });  // Umzug prüft dev/test_umzug.mjs; hier neu einrichten
check("2.0 zeigt den Dialog", f.type === "form" && f.step_id === "user", `${f.type} ${f.step_id || f.reason || ""}`);
const bmsFeld = (f.data_schema || []).find((x) => x.name === "bmslog_h") || {};
const bmsWahl = ((bmsFeld.selector || {}).select || {});
check("„BMS-Log lesen“ ist eine Auswahl mit Texten (0 = „aus“ statt leerem Feld)", J(bmsWahl.options) === J(["0", "2", "3", "6", "12", "24"]) &&
  bmsWahl.translation_key === "bmslog_h" && bmsFeld.default === "3", J(bmsFeld));
const abfFeld = (f.data_schema || []).find((x) => x.name === "abfrage_s") || {};
check("Abfrageintervall: Vorgabe 30 s bei neuer Einrichtung (Z-060)", abfFeld.default === 30, J(abfFeld.default));
let r = await step(f.flow_id, { abfrage_s: 0, bmslog_h: "0", akku_port: 8080 });
check("2.0 lässt sich einrichten", r.type === "create_entry" && r.title === "BYD HVS/HVM Manager", `${r.type} ${r.title || ""}`);
{
  const e = (await eintraege(NEU))[0];
  // HA schreibt .storage verzögert: bis zu 15 s auf den Eintrag warten
  let ce;
  for (let i = 0; i < 15 && !ce; i++) {
    try { ce = JSON.parse(fs.readFileSync(path.join(dir, ".storage", "core.config_entries"), "utf8")).data.entries.find((x) => x.entry_id === e.entry_id); } catch { /* wird gerade geschrieben */ }
    if (!ce) await sleep(1000);
  }
  check("„aus“ wird wie bisher als Zahl 0 gespeichert", ce && ce.options.bmslog_h === 0, J(ce && ce.options.bmslog_h));
  // „Konfigurieren → Allgemein“: dieselbe Auswahl; gespeichert wird die Zahl, danach wieder „aus“
  const allgemein = async (h) => {
    let o = await ha.api("/api/config/config_entries/options/flow", { handler: e.entry_id });
    o = await ha.api(`/api/config/config_entries/options/flow/${o.flow_id}`, { next_step_id: "allgemein" });
    const feld = (o.data_schema || []).find((x) => x.name === "bmslog_h") || {};
    const daten = Object.fromEntries((o.data_schema || []).map((x) => [x.name, x.default ?? (x.description || {}).suggested_value])
      .filter(([, v]) => v !== undefined && v !== null && v !== ""));
    const r2 = await ha.api(`/api/config/config_entries/options/flow/${o.flow_id}`, { ...daten, bmslog_h: h });
    let gespeichert;
    for (let i = 0; i < 15; i++) {
      try { gespeichert = JSON.parse(fs.readFileSync(path.join(dir, ".storage", "core.config_entries"), "utf8")).data.entries.find((x) => x.entry_id === e.entry_id).options.bmslog_h; } catch { /* wird geschrieben */ }
      if (gespeichert === Number(h)) break;
      await sleep(1000);
    }
    const abf = ((o.data_schema || []).find((x) => x.name === "abfrage_s") || {}).default;
    return { feld, typ: r2.type, gespeichert, abf };
  };
  let a6 = await allgemein("6");
  check("Allgemein: gespeichertes Abfrageintervall bleibt (0, nicht die Vorgabe 30)", a6.abf === 0, J(a6.abf));
  check("Allgemein: Auswahl mit Texten, „alle 6 h“ als Zahl 6 gespeichert", a6.typ === "create_entry" && a6.gespeichert === 6 &&
    ((a6.feld.selector || {}).select || {}).translation_key === "bmslog_h" && a6.feld.default === "0", J({ typ: a6.typ, gespeichert: a6.gespeichert, vorher: a6.feld.default }));
  a6 = await allgemein("0");
  check("Allgemein: zurück auf „aus“ (0)", a6.typ === "create_entry" && a6.gespeichert === 0 && a6.feld.default === "6", J({ typ: a6.typ, gespeichert: a6.gespeichert, vorher: a6.feld.default }));
  // „Modul getauscht am“ (1.x 1.6.0): freiwilliges Datum bis heute; der Haken zum Löschen erscheint nur, wenn eines drinsteht
  const OPT = "modul_getauscht_am", WEG = "modul_tausch_loeschen";
  const zeitzone = (await ha.callWS({ type: "get_config" })).time_zone;
  const tag = (d) => new Date(Date.now() + d * 864e5).toLocaleDateString("sv-SE", { timeZone: zeitzone });
  const offen = async () => {
    const o = await ha.api("/api/config/config_entries/options/flow", { handler: e.entry_id });
    return ha.api(`/api/config/config_entries/options/flow/${o.flow_id}`, { next_step_id: "allgemein" });
  };
  const feldVon = (o, n) => (o.data_schema || []).find((x) => x.name === n);
  const senden = async (mehr) => {
    const o = await offen();
    const daten = Object.fromEntries((o.data_schema || []).map((x) => [x.name, x.default ?? (x.description || {}).suggested_value])
      .filter(([, v]) => v !== undefined && v !== null && v !== ""));
    const r2 = await ha.api(`/api/config/config_entries/options/flow/${o.flow_id}`, { ...daten, ...mehr });
    if (r2.type === "create_entry") { await sleep(1500); await warteAuf(NEU, "loaded"); }
    return r2;
  };
  const inDiagnose = async () => (await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${e.entry_id}`)).json()).data.einstellungen[OPT];
  let t = await offen();
  check("Modul getauscht am: Datumsfeld, leer, ohne Haken zum Löschen", !!(feldVon(t, OPT) || {}).selector?.date && !(feldVon(t, OPT).description || {}).suggested_value && !feldVon(t, WEG), J(feldVon(t, OPT)));
  t = await senden({ [OPT]: tag(1) });
  check("Modul getauscht am: ein Tag in der Zukunft geht nicht", t.type === "form" && t.errors?.[OPT] === "tausch_bad", J(t.errors));
  t = await senden({ [OPT]: tag(0) });
  check("Modul getauscht am: heute geht", t.type === "create_entry" && (await inDiagnose()) === tag(0), J(t.type));
  t = await offen();
  check("Modul getauscht am: steht beim nächsten Öffnen da, mit Haken zum Löschen", (feldVon(t, OPT)?.description || {}).suggested_value === tag(0) && !!feldVon(t, WEG), J((t.data_schema || []).slice(-2)));
  t = await senden({ [OPT]: tag(-7) });
  check("Modul getauscht am: ein früherer Tag geht", t.type === "create_entry" && (await inDiagnose()) === tag(-7), J(t.type));
  t = await senden({ [WEG]: true });
  check("Modul getauscht am: Haken löscht das Datum", t.type === "create_entry" && !(await inDiagnose()), J(t.type));
  t = await offen();
  check("Modul getauscht am: danach wieder leer, ohne Haken", !(feldVon(t, OPT)?.description || {}).suggested_value && !feldVon(t, WEG), J((t.data_schema || []).slice(-2)));
}
check("2.0 läuft", await warteAuf(NEU, "loaded"), await zustand(NEU));
const neu = (await eintraege(NEU))[0];

// 4) Ansichten unter dem neuen Namen, nur mit Anmeldung
const ohne = await fetch(URL0 + `/api/${NEU}/bmslog`);
check("Ansicht BMS-Log: ohne Anmeldung 401", ohne.status === 401, String(ohne.status));
const mit = await ha.fetchWithAuth(`/api/${NEU}/bmslog`);  // 404 = Ansicht da, aber noch keine Ereignisliste geschrieben
check("Ansicht BMS-Log: mit Anmeldung kein 401", mit.status !== 401 && mit.status !== 405, String(mit.status));

// 5) Entitäten und Gerät
const reg = await ha.callWS({ type: "config/entity_registry/list" });
const eig = reg.filter((e) => e.platform === NEU);
check("2.0 legt Entitäten an", eig.length > 0, `${eig.length}: ${eig.map((e) => e.entity_id).slice(0, 6).join(", ")} …`);
const ger = (await ha.callWS({ type: "config/device_registry/list" })).filter((d) => d.identifiers.some(([dom]) => dom === NEU));
check("Gerät heißt „BYD HVS/HVM Manager“", ger.length === 1 && ger[0].name === "BYD HVS/HVM Manager", ger.map((d) => d.name).join(","));
{ // Version von 2.0 am Gerät (Anleitung „Nach jedem Update“): genau die aus manifest.json
  const ver = JSON.parse(fs.readFileSync(new URL("../custom_components/byd_hvs_manager/manifest.json", import.meta.url), "utf8")).version;
  check("Gerät zeigt die Version von 2.0", ger.length === 1 && ger[0].sw_version === ver, `${ger.map((d) => d.sw_version).join(",")} (manifest ${ver})`);
}

// 6) 1.x wieder an → 2.0 neu laden → Fehler statt Start
await sperren(alt.entry_id, false);
check("1.x wieder an", await warteAuf(ALT, "loaded"), await zustand(ALT));
// kein Neuladen von Hand: 2.0 merkt das Einschalten von 1.x selbst und lädt sich neu (Lücke aus Z-005 geschlossen)
check("2.0 startet nicht neben 1.x", await warteAuf(NEU, "setup_error"), await zustand(NEU));
const grund = (await eintraege(NEU))[0].reason || "";
check("Grund in Klartext", /1\.x/.test(grund), grund.slice(0, 90));

// 7) 1.x wieder aus → 2.0 läuft wieder (Ausgangszustand für weitere Prüfungen)
await sperren(alt.entry_id, true);
await neuLaden(neu.entry_id);
check("2.0 läuft wieder, wenn 1.x aus ist", await warteAuf(NEU, "loaded"), await zustand(NEU));

ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
