// Prüfung im Wegwerf-HA 2.0: Jeder Dialog der Optionen lässt sich so speichern, wie ihn die Oberfläche abschickt – mit den
// Vorschlägen und Vorgaben, ohne etwas anzufassen. Anlass: „Akku-Steuerung“ schlug für das leere Skript "" vor, die
// Oberfläche schickte "" zurück, HA lehnte mit 400 ab („Entity  is neither a valid entity ID …“). Die anderen HA-Tests
// schicken das Feld nicht mit und merkten es nicht.
// Vorher: test_einrichten (lauf.sh)   ·   Aufruf: node dev/test_vorschlaege_ha.mjs <Ordner>
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200";
const dir = process.argv[2];
if (!dir) { console.error("Ordner fehlt"); process.exit(2); }
let ok = 0, fail = 0;
const J = (x) => JSON.stringify(x);
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} ${name}${info ? `  (${info})` : ""}`); };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
for (let i = 0; ; i++) {
  try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ }
  if (i > 120) { console.error("HA antwortet nicht"); process.exit(2); }
  await sleep(1000);
}
const ha = await haTest(dir);
const [e] = await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_manager" });
check("Eintrag geladen", e && e.state === "loaded", e && e.state);
const oeffnen = async (schritt) => {
  const o = await ha.api("/api/config/config_entries/options/flow", { handler: e.entry_id });
  return [o, await ha.api(`/api/config/config_entries/options/flow/${o.flow_id}`, { next_step_id: schritt })];
};

// Wie das Formular der Oberfläche: Vorschlag, sonst Vorgabe; Felder ohne beides schickt sie nicht. Abschnitte verschachtelt.
const leereVorschlaege = [];
const ausfuellen = (schema, pfad = "") => {
  const d = {};
  for (const f of schema || []) {
    if (f.type === "expandable") { d[f.name] = ausfuellen(f.schema, `${pfad}${f.name}.`); continue; }
    const sv = f.description && f.description.suggested_value;
    const ent = f.selector && f.selector.entity;
    if (ent && !ent.multiple && sv === "") leereVorschlaege.push(pfad + f.name);
    if (sv !== undefined && sv !== null) d[f.name] = sv;
    else if (f.default !== undefined) d[f.name] = f.default;
  }
  return d;
};

const init = await ha.api("/api/config/config_entries/options/flow", { handler: e.entry_id });  // zeigt gleich das Menü
const schritte = (init && init.menu_options) || [];
check("Menü der Optionen", schritte.length >= 10, J(schritte));
const ohne = new Set(["aufraeumen"]);  // nur Anzeige bzw. eigene Folge-Schritte, keine Einstellungen mit Vorschlägen
for (const s of schritte) {
  if (ohne.has(s)) continue;
  const [o, f] = await oeffnen(s);
  if (!f || f.type !== "form") { check(`${s}: Formular`, false, J(f).slice(0, 200)); continue; }
  const vorher = leereVorschlaege.length;
  const daten = ausfuellen(f.data_schema);
  check(`${s}: kein Entitäts-Feld mit leerem Vorschlag`, leereVorschlaege.length === vorher,
    leereVorschlaege.slice(vorher).join(", "));
  const r = await ha.api(`/api/config/config_entries/options/flow/${o.flow_id}`, daten);
  const gespeichert = r && (r.type === "create_entry" || (r.type === "form" && r.step_id !== s) || r.type === "menu");
  const mitFehler = r && r.type === "form" && r.step_id === s && r.errors && Object.keys(r.errors).length;
  check(`${s}: speichern wie die Oberfläche (kein 400)`, gespeichert || mitFehler,
    r && r.message ? r.message.slice(0, 200) : `${r && r.type} ${r && r.step_id || ""} ${J(r && r.errors || {})}`);
  if (mitFehler) console.log(`  (${s}: Formular meldet ${J(r.errors)} – Vorgaben unvollständig, aber kein Schema-Fehler)`);
  await sleep(300);
}
const [e2] = await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_manager" });
check("Eintrag danach geladen", e2 && e2.state === "loaded", e2 && e2.state);
console.log(`${ok} bestanden, ${fail} fehlgeschlagen`);
ha.close();
process.exit(fail ? 1 : 0);
