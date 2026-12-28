// Namen nach dem Umzug (Z-199) im Wegwerf-HA, in einem FRISCHEN Ordner:
//   sh dev/wegwerf_ha.sh <neuer Ordner> start mit-alt ; node dev/test_umzug_namen.mjs <neuer Ordner>
// 1.x einrichten → umziehen → wie das letzte Fenster von HA: Raum setzen, Entitäts-IDs neu erstellen → Hinweis unter
// Reparaturen → alte Namen zurück (mit Verlauf) → noch einmal, ein Name belegt → behalten. Nur Testdaten.
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", NEU = "byd_hvs_manager", ALT = "byd_hvs_logger", dir = process.argv[2];
let ok = 0, fail = 0;
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} ${name}${info !== "" ? `  (${String(info).slice(0, 700)})` : ""}`); return cond; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms)), J = JSON.stringify;
for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 180) process.exit(2); await sleep(1000); }
const ha = await haTest(dir);
for (let i = 0; i < 120; i++) { if ((await ha.callWS({ type: "get_config" })).state === "RUNNING") break; await sleep(1000); }
const flow = (handler) => ha.api("/api/config/config_entries/flow", { handler, show_advanced_options: false });
const step = (id, data) => ha.api(`/api/config/config_entries/flow/${id}`, data);
const eintraege = (domain) => ha.callWS({ type: "config_entries/get", domain });
const warteAuf = async (domain, soll) => { for (let i = 0; i < 60; i++) { if ((await eintraege(domain)).map((e) => e.state).join() === soll) return true; await sleep(500); } return false; };
const register = () => ha.callWS({ type: "config/entity_registry/list" });
const umbenennen = (entity_id, new_entity_id) => ha.callWS({ type: "config/entity_registry/update", entity_id, new_entity_id });
const hinweis = async () => (await ha.callWS({ type: "repairs/list_issues" })).issues.find((i) => i.domain === NEU && i.issue_id === "namen_geaendert");
const oeffnen = () => ha.api("/api/repairs/issues/fix", { handler: NEU, issue_id: "namen_geaendert" });
const waehlen = (id, next_step_id) => ha.api(`/api/repairs/issues/fix/${id}`, { next_step_id });
const verlauf = async (id) => (await ha.callWS({ type: "history/history_during_period", start_time: new Date(Date.now() - 36e5).toISOString(), entity_ids: [id], minimal_response: true, no_attributes: true }))[id] || [];

if ((await eintraege(NEU)).length) { console.error("Ordner nicht frisch"); process.exit(2); }
await ha.api("/api/config/config_entries/flow", { handler: "byd_hvs" });
await sleep(2000);
let f = await flow(ALT);
await step(f.flow_id, { abfrage_s: 45, bmslog_h: 3, akku_adresse: "192.0.2.10", akku_port: 8081 });
check("1.x läuft", await warteAuf(ALT, "loaded"));
await sleep(6000);
const alt = (await eintraege(ALT))[0];
const vorher = Object.fromEntries((await register()).filter((e) => e.config_entry_id === alt.entry_id).map((e) => [e.unique_id.slice(alt.entry_id.length + 1), e.entity_id]));
await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
f = await flow(NEU);
check("der Umzugs-Dialog kommt", f.step_id === "umzug", f.step_id);
const r = await step(f.flow_id, { uebernehmen: true });
check("umgezogen", r.type === "create_entry" && await warteAuf(NEU, "loaded"), r.type);
await sleep(3000);
const neu = (await eintraege(NEU))[0];
const meine = async () => Object.fromEntries((await register()).filter((e) => e.config_entry_id === neu.entry_id && e.unique_id.slice(neu.entry_id.length + 1) in vorher).map((e) => [e.unique_id.slice(neu.entry_id.length + 1), e.entity_id]));
const anders = async () => { const m = await meine(); return Object.keys(vorher).filter((k) => m[k] !== vorher[k]); };
check(`gleich nach dem Umzug: alle ${Object.keys(vorher).length} Namen wie bei 1.x, kein Hinweis`, !(await anders()).length && !(await hinweis()), J(await anders()));

// ein einzelner Sensor von Hand umbenannt: das ist gewollt, kein Hinweis
const k1 = Object.keys(vorher).find((k) => vorher[k].startsWith("sensor."));
await umbenennen(vorher[k1], "sensor.mein_name");
await sleep(7000);
check("ein einzelner Sensor umbenannt: kein Hinweis", (await anders()).join() === k1 && !(await hinweis()));
await umbenennen("sensor.mein_name", vorher[k1]);

// das letzte Fenster von HA: Raum setzen, dann alle IDs neu erstellen (HA 2024.11 kann das noch nicht: von Hand)
const raum = await ha.callWS({ type: "config/area_registry/create", name: "Testraum" });
const dev = (await ha.callWS({ type: "config/device_registry/list" })).find((d) => d.config_entries.includes(neu.entry_id));
await ha.callWS({ type: "config/device_registry/update", device_id: dev.id, area_id: raum.area_id });
async function haBenenntUm() {
  const ids = Object.values(await meine());
  let auto;
  try { auto = await ha.callWS({ type: "config/entity_registry/get_automatic_entity_ids", entity_ids: ids }); } catch { auto = Object.fromEntries(ids.map((i) => [i, i.replace(".", ".testraum_")])); }
  await Promise.allSettled(Object.entries(auto).filter(([a, b]) => b && a !== b).map(([a, b]) => umbenennen(a, b)));
  await sleep(7000);
  return Object.entries(auto).filter(([a, b]) => b && a !== b).length;  // HA lässt Sensoren mit fester ID in Ruhe
}
const lang = vorher[k1], vorVerlauf = (await verlauf(lang)).length;
const soll = await haBenenntUm();
const n1 = (await anders()).length;
check("Raum gewählt: HA benennt sie um, der Hinweis kommt von selbst", n1 >= 10 && n1 === soll && !!(await hinweis()), `${n1} von ${Object.keys(vorher).length} · ${J(Object.values(await meine()).slice(0, 2))}`);
await ha.callWS({ type: "call_service", domain: "homeassistant", service: "reload_config_entry", service_data: { entry_id: neu.entry_id } });
await warteAuf(NEU, "loaded"); await sleep(2000);
check("nach dem Neuladen ist er noch da", !!(await hinweis()));
// Inzwischen einen dieser Sensoren mit dem neuen Namen in einem Dialog ausgewählt: Beim Zurückholen muss die Einstellung folgen.
// Die Kennzahlen (sensor.akku_…) haben eine feste ID, HA lässt sie in Ruhe: Diesen hier benennt der Nutzer selbst um.
const TZ = "tiefste_zellspannung", NEUER_NAME = "sensor.testraum_tiefste_zelle";
async function bremsen(eingabe) {
  const o = await ha.api("/api/config/config_entries/options/flow", { handler: neu.entry_id });
  const f = await ha.api(`/api/config/config_entries/options/flow/${o.flow_id}`, { next_step_id: "bremsen" });
  if (eingabe) return ha.api(`/api/config/config_entries/options/flow/${o.flow_id}`, eingabe);
  await ha.fetchWithAuth(`/api/config/config_entries/options/flow/${o.flow_id}`, { method: "DELETE" });
  return J(f.data_schema);  // was der Dialog als gewählt zeigt
}
const wahl = async () => { const s = await bremsen(); return [vorher[TZ], NEUER_NAME].filter((x) => s.includes(`"${x}"`)).join(); };
await umbenennen((await meine())[TZ], NEUER_NAME);
await sleep(7000);
const o1 = await bremsen({ lade_bremse: { lade_bremse_stufe: "aus" }, lade_grenze: { lade_grenze_stufe: "aus" },
  entlade_bremse: { entlade_bremse_stufe: "beobachten", eb_zelle_min: NEUER_NAME, eb_leistung: "sensor.test_leistung", eb_reserve: "number.test_reserve" } });
await sleep(1500);
check("im Dialog „Bremsen“ den Sensor mit dem neuen Namen gewählt", o1.type === "create_entry" && await wahl() === NEUER_NAME, `${o1.type} ${J(o1.errors || {})} ${await wahl()}`);
const n1b = (await anders()).length;
let m = await oeffnen();
check("er zeigt ein Menü mit zwei Wegen und der Liste", m.type === "menu" && J(m.menu_options) === J(["zurueck", "behalten"]) && m.description_placeholders.anzahl === String(n1b)
  && m.description_placeholders.liste.split("\n").length === n1b, J(m.description_placeholders).slice(0, 300));
m = await waehlen(m.flow_id, "zurueck");
await sleep(3000);
check("„Alte Namen zurückholen“: alle wieder da, Hinweis weg", m.type === "create_entry" && !(await anders()).length && !(await hinweis()), `${m.type} ${J(await anders())}`);
check("die Einstellung folgt: Der Dialog zeigt wieder den alten Namen", await wahl() === vorher[TZ], await wahl());
check("der Verlauf ist vollständig", vorVerlauf > 0 && (await verlauf(lang)).length >= vorVerlauf, `${(await verlauf(lang)).length} / ${vorVerlauf}`);
const zu = Object.fromEntries((await ha.callWS({ type: "get_states" })).map((s) => [s.entity_id, s.state]));
const an = (await register()).filter((e) => e.config_entry_id === neu.entry_id && !e.disabled_by).map((e) => e.entity_id);
check("alle eingeschalteten Sensoren haben einen Zustand", an.every((i) => i in zu), J(an.filter((i) => !(i in zu))));

// noch einmal, und ein alter Name gehört inzwischen einem fremden Sensor
await haBenenntUm();
const fremd = (await register()).find((e) => e.platform === "byd_hvs" && e.entity_id.startsWith("sensor.")).entity_id;
await umbenennen(fremd, vorher[k1]);
m = await oeffnen(); m = await waehlen(m.flow_id, "zurueck");
await sleep(2000);
check("ein Name ist belegt: er steht im Ergebnis, die übrigen sind zurück", m.type === "abort" && m.reason === "name_belegt" && m.description_placeholders.liste.includes(vorher[k1])
  && (await anders()).join() === k1 && !(await hinweis()), `${m.type} ${m.reason} ${J(await anders())}`);
check("der fremde Sensor hat seinen Namen behalten", (await register()).some((e) => e.platform === "byd_hvs" && e.entity_id === vorher[k1]));

// behalten: danach nie wieder
await haBenenntUm();
check("wieder umbenannt: Hinweis da", !!(await hinweis()));
m = await oeffnen(); m = await waehlen(m.flow_id, "behalten");
await sleep(1500);
const n2 = (await anders()).length;
await umbenennen((await meine())[k1], "sensor.noch_ein_name");
await sleep(7000);
check("„Neue Namen behalten“: nichts geändert, Hinweis weg und kommt nicht wieder", m.type === "create_entry" && n2 === n1 && !(await hinweis()), `${m.type} ${n2}`);
await ha.callWS({ type: "call_service", domain: "homeassistant", service: "reload_config_entry", service_data: { entry_id: neu.entry_id } });
await warteAuf(NEU, "loaded"); await sleep(2000);
check("auch nicht nach dem Neuladen", !(await hinweis()));
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
ha.close(); process.exit(fail ? 1 : 0);
