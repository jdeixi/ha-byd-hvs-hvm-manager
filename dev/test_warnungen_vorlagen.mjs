// Text-Orakel für Baustein 0 (Z-020): Die Vorlagen der Blueprints aus 1.x rechnen im Wegwerf-HA, warnungen_kern.py
// rechnet dieselben Fälle – beide müssen Zeichen für Zeichen gleich sein (Titel, Befunde, Meldung, schwächste Zelle).
//   sh dev/wegwerf_ha.sh <Ordner> start ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_warnungen_vorlagen.mjs <Ordner>
//   ECHT=<Fälle.json> zusätzlich echte Zustände (nie ins Repository).
// Die Blueprints kommen aus dem Karten-Paket (Commit unten, nur gelesen). Fremde Zustände (sensor.orakel_…) setzt der Test
// über die REST-Schnittstelle; Zahlen mit „.0“ werden als Kommazahl geschickt ({ f: "12.0" }).
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CONTAINER = process.env.HA_CONTAINER || "zwei-null-ha";
const QUELLE = process.env.BP_COMMIT || "24b8afc"; // v1.44.0
const REPO = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const PAKET = path.resolve(REPO, "..", "ha-byd-hvs-hvm-logger");
const dir = process.argv[2];
if (!dir) { console.error("Ordner fehlt"); process.exit(2); }
let ok = 0, fail = 0;
const check = (name, cond, info = "") => { cond ? ok++ : fail++; if (!cond || process.env.LAUT) console.log(`${cond ? "✓" : "✗"} ${name}${info ? `\n    ${info}` : ""}`); return cond; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
// Ab 2.0.0b26 (Z-151) schreibt 2.0 im Deutschen „2,79 V“, der Blueprint „2.79 V“: Nur das wird hier übersetzt, „M2.2“ und „T2.M1.1“ bleiben.
const deutsch = (s, lang) => lang === "de" ? s.replace(/(?<![\w.])(\d+)\.(\d+)(?![\w.])/g, "$1,$2") : s;
// JSON mit echten Kommazahlen: { f: "12.0" } → 12.0
const J = (x) => JSON.stringify(x).replace(/\{"f":"(-?\d+\.\d+)"\}/g, "$1");

for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 120) process.exit(2); await sleep(1000); }
const ha = await haTest(dir);
const post = async (p, body) => { const r = await ha.fetchWithAuth(p, { method: "POST", headers: { "Content-Type": "application/json" }, body: J(body) }); if (!r.ok) throw new Error(`${p}: ${r.status} ${await r.text()}`); return r.text(); };
const render = (template, variables = {}) => post("/api/template", { template, variables });
const zustand = (id, state, attributes = {}) => post(`/api/states/${id}`, { state, attributes });

// Blueprints aus 1.x als JSON (YAML im Container lesen, !input → { input: Name })
const bpDir = path.join(dir, "orakel");
fs.mkdirSync(bpDir, { recursive: true });
const bp = {};
for (const n of ["byd_akku_zellwarnung", "byd_akku_zellwarnung_en", "byd_akku_fruehwarnung", "byd_akku_fruehwarnung_en"]) {
  fs.writeFileSync(path.join(bpDir, n + ".yaml"), execFileSync("git", ["-C", PAKET, "show", `${QUELLE}:blueprints/automation/${n}.yaml`]));
  bp[n] = JSON.parse(execFileSync("docker", ["exec", CONTAINER, "python3", "-c", `
import json, yaml
class L(yaml.SafeLoader): pass
L.add_constructor("!input", lambda l, n: {"input": l.construct_scalar(n)})
print(json.dumps(yaml.load(open("/config/orakel/${n}.yaml"), Loader=L)))`]).toString());
}
const jetzt = (await render("{{ now().strftime('%Y-%m-%dT%H:%M:%S') }}")).trim();
const tag = (d) => { const t = new Date(jetzt.slice(0, 10) + "T12:00:00Z"); t.setUTCDate(t.getUTCDate() - d); return t.toISOString().slice(0, 10); };
console.log(`Blueprints aus ${QUELLE}, HA-Zeit ${jetzt}`);

// ---- Frühwarnung ----
const E0 = { module_limit_mv: -150, module_change_mv: 40, jump_limit: 10, capacity_limit_pct: 70, max_age_days: 45, repeat_days: 7 };
const Q0 = () => ({
  modul_zustand: "-160", modul: { modul: 1, turm: 1, letzter_tag: tag(8), aenderung_mv: -45.5, vergleich_mv: -110, module_mv: [[-160], [-10]] },
  sprung: { mittel_letzte_5: 12.4, zeit: tag(4) + "T06:10:00", soc_vorher: 9, ziel: 1 },
  kapazitaet_zustand: "8.9", kapazitaet: { anteil_nenn_prozent: 66, gemessen_am: tag(5), nenn_kwh: 13.8, richtung: "entladen", geladen_kwh: 0 },
});
const FRUEH = [];
for (const lang of ["de", "en"]) {
  FRUEH.push({ name: `alle vier ${lang}`, lang, quellen: Q0(), einstellungen: E0, url: "/akku/zellen" });
  FRUEH.push({ name: `abgeschaltet ${lang}`, lang, quellen: Q0(), einstellungen: { ...E0, module_limit_mv: 0, module_change_mv: 0, jump_limit: 0, capacity_limit_pct: 0 }, url: "" });
  FRUEH.push({ name: `zu alt ${lang}`, lang, quellen: Q0(), einstellungen: { ...E0, max_age_days: 7 }, url: "" });
  const q1 = Q0(); q1.modul = { modul: 0, turm: 2, letzter_tag: tag(1) + "T00:20:00", aenderung_mv: { f: "-40.0" }, vergleich_mv: null, module_mv: [[-1]] };
  q1.modul_zustand = "unknown"; q1.sprung = { mittel_letzte_5: 10, zeit: tag(2), soc_vorher: { f: "12.0" }, ziel: 1 };
  q1.kapazitaet = { anteil_nenn_prozent: 70, gemessen_am: tag(3), nenn_kwh: { f: "10.24" }, richtung: "geladen", geladen_kwh: 12.34 };
  FRUEH.push({ name: `Grenzfälle ${lang}`, lang, quellen: q1, einstellungen: { ...E0, module_change_mv: { f: "39.9" }, jump_limit: { f: "10.0" } }, url: "" });
  const q2 = Q0(); q2.kapazitaet = { ...q2.kapazitaet, anteil_nenn_prozent: { f: "55.5" }, richtung: "geladen", geladen_kwh: 9.1 }; q2.modul_zustand = "-151.7";
  FRUEH.push({ name: `Kommazahlen ${lang}`, lang, quellen: q2, einstellungen: { ...E0, module_limit_mv: { f: "-150.0" }, capacity_limit_pct: 60 }, url: "" });
  FRUEH.push({ name: `leer ${lang}`, lang, quellen: { modul_zustand: "unavailable", modul: {}, sprung: {}, kapazitaet_zustand: "unknown", kapazitaet: {} }, einstellungen: E0, url: "" });
}
// echte Fälle (ECHT=<Datei>, außerhalb des Repositorys): Zustände aus dem Verlauf eines echten HA, Kommazahlen als { f: "…" }
if (process.env.ECHT) FRUEH.push(...JSON.parse(fs.readFileSync(process.env.ECHT, "utf8")));
// ---- Zellwarnung ----
const M1 = { "1.1": [3300, 3290, 3301], "1.2": [3310, 3280, 3280] }, M2 = { "1.1": [3300, 3290], "1.2": [3300, 3299], "2.1": [3250, 3400], "2.2": [3250, 3251] };
const W = { tief: "2.79", spreizung: "412", abweichung: "-38", soc: "8", fehler: "5", fehler_text: "Cells voltage error" };
const ZELL = [];
for (const lang of ["de", "en"]) for (const grund of ["tief", "spreizung", "fehler"]) {
  ZELL.push({ name: `${grund} ${lang} ein Turm`, grund, lang, werte: W, module: M1, tuerme: 1, je_turm: 2 });
  ZELL.push({ name: `${grund} ${lang} zwei Türme`, grund, lang, werte: { ...W, tief: "2.8", soc: "unknown" }, module: M2, tuerme: 2, je_turm: 2 });
}
ZELL.push({ name: "ohne Module", grund: "tief", lang: "de", werte: W, module: {}, tuerme: 1, je_turm: 0 });

// Python rechnet
const py = JSON.parse(execFileSync("python3", [path.join(REPO, "dev", "warnungen_orakel.py")], { input: J({ jetzt, frueh: FRUEH, zell: ZELL }) }).toString());

// HA rechnet die Vorlagen der Blueprints
const vars = (b) => b.variables;
for (const lang of ["de", "en"]) {
  const v = vars(bp[lang === "de" ? "byd_akku_fruehwarnung" : "byd_akku_fruehwarnung_en"]);
  check(`Frühwarnung ${lang}: Titel`, v.title === py.frueh.find((_, i) => FRUEH[i].lang === lang).titel, `${v.title}`);
}
for (const [i, f] of FRUEH.entries()) {
  const v = vars(bp[f.lang === "de" ? "byd_akku_fruehwarnung" : "byd_akku_fruehwarnung_en"]);
  await zustand("sensor.orakel_modul", f.quellen.modul_zustand, f.quellen.modul);
  await zustand("sensor.orakel_sprung", "1", f.quellen.sprung);
  await zustand("sensor.orakel_kap", f.quellen.kapazitaet_zustand, f.quellen.kapazitaet);
  const e = f.einstellungen, va = { module_entity: "sensor.orakel_modul", jump_entity: "sensor.orakel_sprung", capacity_entity: "sensor.orakel_kap",
    module_limit: e.module_limit_mv, module_change: e.module_change_mv, jump_limit: e.jump_limit, capacity_limit: e.capacity_limit_pct,
    max_age_days: e.max_age_days, repeat_days: e.repeat_days, url: f.url };
  const t = v.befunde.trim();
  if (!t.endsWith("{{ out.l }}")) { check("Vorlage befunde endet mit {{ out.l }}", false); break; }
  const roh = JSON.parse(await render(t.slice(0, -"{{ out.l }}".length) + "{{ out.l | tojson }}", va)), befunde = roh.map((x) => deutsch(x, f.lang));
  check(`Frühwarnung ${f.name}: Befunde`, J(befunde) === J(py.frueh[i].befunde), `HA: ${J(befunde)}\n    Py: ${J(py.frueh[i].befunde)}`);
  if (befunde.length) {
    const msg = deutsch(await render(v.message, { ...va, befunde: roh }), f.lang);
    check(`Frühwarnung ${f.name}: Meldung`, msg.trim() === py.frueh[i].text, `HA: ${J(msg)}\n    Py: ${J(py.frueh[i].text)}`);
  }
}
for (const [i, f] of ZELL.entries()) {
  const a = bp[f.lang === "de" ? "byd_akku_zellwarnung" : "byd_akku_zellwarnung_en"].actions[0].variables;
  await zustand("sensor.orakel_towers", String(f.tuerme), {});
  await zustand("sensor.orakel_modules", String(f.je_turm), {});
  for (let t = 1; t <= 2; t++) for (let m = 1; m <= 2; m++) await zustand(`sensor.orakel_tower_${t}_module_${m}`, "1", { cell_voltages: f.module[`${t}.${m}`] || [] });
  for (const [k, w] of Object.entries({ tief: f.werte.tief, spreizung: f.werte.spreizung, abweichung: f.werte.abweichung, soc: f.werte.soc, fehler: f.werte.fehler, fehler_text: f.werte.fehler_text }))
    await zustand(`sensor.orakel_w_${k}`, w, {});
  const va = { p: "orakel", lowest_entity: "sensor.orakel_w_tief", spread_entity: "sensor.orakel_w_spreizung", weak_entity: "sensor.orakel_w_abweichung",
    soc_entity: "sensor.orakel_w_soc", error_entity: "sensor.orakel_w_fehler", error_text_entity: "sensor.orakel_w_fehler_text", trigger: { id: f.grund } };
  const zelle = (await render(a.zelle, va)).trim();
  const titel = (await render(a.title, { ...va, zelle })).trim();
  const msg = deutsch((await render(a.message, { ...va, zelle })).trim(), f.lang);
  check(`Zellwarnung ${f.name}: Zelle`, zelle === py.zell[i].zelle, `HA: ${zelle}  Py: ${py.zell[i].zelle}`);
  check(`Zellwarnung ${f.name}: Titel`, titel === py.zell[i].titel, `HA: ${titel}  Py: ${py.zell[i].titel}`);
  check(`Zellwarnung ${f.name}: Meldung`, msg === py.zell[i].text, `HA: ${J(msg)}\n    Py: ${J(py.zell[i].text)}`);
}
// aufräumen: fremde Zustände weg
for (const s of await ha.callWS({ type: "get_states" })) if (s.entity_id.startsWith("sensor.orakel_")) await ha.fetchWithAuth(`/api/states/${s.entity_id}`, { method: "DELETE" });
fs.rmSync(bpDir, { recursive: true, force: true });
ha.close();
console.log(`${ok} bestanden, ${fail} fehlgeschlagen (${FRUEH.length} Frühwarnungs- und ${ZELL.length} Zellwarnungs-Fälle)`);
process.exit(fail ? 1 : 0);
