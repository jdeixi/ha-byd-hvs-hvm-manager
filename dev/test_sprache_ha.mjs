// Sprachdateien der Python-Texte im Wegwerf-HA (sprachen.py): Wer sie lädt, und was beim Umstellen der Sprache geschieht.
//   HA_TAG=2026.12.3 HA_CONTAINER=zwei-null-spr-1 HA_PORT=8220 node dev/test_sprache_ha.mjs <Ordner>
// Startet Home Assistant selbst (dev/wegwerf_ha.sh) in einem neuen Ordner unter <Ordner> und räumt seinen Container am Ende
// weg. Das Image muss schon da sein. Geprüft wird der Arbeitsstand oder BAUM=<anderer Ordner mit custom_components und dev>.
// Die zwei Sprachdateien sind nachgemacht (⟦…⟧ und ⟪…⟫ um jedes Stück Text) und liegen nur im Ordner des Wegwerf-HA.
// Nur Testdaten. Was die Treiber ins Logbuch schreiben, prüft tests/test_sprache_treiber.py.
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const CONTAINER = process.env.HA_CONTAINER || "zwei-null-spr-1", PORT = process.env.HA_PORT || "8220";
const TAG = process.env.HA_TAG || "2026.12.3", NEU = "byd_hvs_manager", URL0 = `http://127.0.0.1:${PORT}`;
const REPO = path.join(path.dirname(fileURLToPath(import.meta.url)), ".."), BAUM = path.resolve(process.env.BAUM || REPO);
const WURZEL = process.argv[2] && path.resolve(process.argv[2]);
process.env.HA_TEST_URL = URL0; // liest ha_test.mjs beim Laden
const { haTest } = await import("./ha_test.mjs");

const ende = (text) => { console.error(text); process.exit(2); };
const docker = (...a) => execFileSync("docker", a, { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] });
if (!WURZEL) ende("Ordner fehlt");
if (!/^zwei-null-spr-\w+$/.test(CONTAINER)) ende(`Nur eigene Container (zwei-null-spr-…), nicht ${CONTAINER}`);
try { docker("image", "inspect", `ghcr.io/home-assistant/home-assistant:${TAG}`); } catch { ende(`Image ${TAG} fehlt`); }
if (docker("ps", "--format", "{{.Names}} {{.Ports}}").split("\n").some((z) => z.includes(`:${PORT}->`) &&
  !z.startsWith(`${CONTAINER} `))) ende(`Port ${PORT} gehört einem anderen Container`);

let ok = 0, fail = 0;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const check = (name, cond, info = "") => {
  cond ? ok++ : fail++;
  console.log(`${cond ? "✓" : "✗"} ${name}${cond ? "" : `  (${String(info).slice(0, 600)})`}`);
};
async function bis(f, ms) {
  for (const t = Date.now(); ; await sleep(500)) {
    const v = await f();
    if (v || Date.now() - t > ms) return v;
  }
}

// ---- Quellbaum mit zwei nachgemachten Sprachdateien ----
fs.mkdirSync(WURZEL, { recursive: true });
const ORT = fs.mkdtempSync(path.join(WURZEL, `sprache-${TAG}-`)), KOPIE = path.join(ORT, "baum"), dir = path.join(ORT, "ha");
fs.mkdirSync(path.join(KOPIE, "dev"), { recursive: true });
fs.mkdirSync(dir);
for (const x of ["custom_components", "dev/wegwerf_ha.sh", "dev/nachbau"]) {
  fs.cpSync(path.join(BAUM, x), path.join(KOPIE, x), { recursive: true, filter: (q) => !q.includes("__pycache__") });
}
const TEXTE = path.join(KOPIE, "custom_components", NEU, "uebersetzungen");
fs.rmSync(TEXTE, { recursive: true, force: true });
fs.mkdirSync(TEXTE);
const katalog = execFileSync("python3", ["-c", `
import json, sys
sys.path[:0] = [sys.argv[1] + "/tests", sys.argv[1] + "/dev/s1"]
import test_sprachen as TS
k = TS._katalog()
quelle = (TS._ORDNER / "__init__.py").read_text(encoding="utf-8")
k["__init__"] = {en: TS._klammern(en) for paare in TS._texte_lesen(quelle) for _, en in paare}
print(json.dumps(k, ensure_ascii=False))`, REPO], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
fs.writeFileSync(path.join(TEXTE, "it.json"), katalog);
fs.writeFileSync(path.join(TEXTE, "fr.json"), katalog.replaceAll("⟦", "⟪").replaceAll("⟧", "⟫"));

fs.writeFileSync(path.join(dir, "configuration.yaml"), `homeassistant:
  name: Test 2.0
  time_zone: Europe/Vienna
  country: AT
  unit_system: metric
  language: it
default_config:
recorder:
  commit_interval: 1
logger:
  default: warning
`);

let ha, e;
async function verbinden() {
  const da = async () => { try { return (await fetch(`${URL0}/manifest.json`)).ok; } catch { return false; } };
  if (!await bis(da, 240000)) throw new Error("Home Assistant antwortet nicht");
  ha = await haTest(dir);
  await bis(async () => (await ha.callWS({ type: "get_config" })).state === "RUNNING", 180000);
}
async function geladen() {
  const alle = () => ha.callWS({ type: "config_entries/get", domain: NEU });
  e = await bis(async () => (await alle()).find((x) => x.state === "loaded"), 60000);
  if (!e) throw new Error("2.0 ist nicht geladen");
}
async function einrichten() {
  const f = await ha.api("/api/config/config_entries/flow", { handler: NEU });
  const r = await ha.api(`/api/config/config_entries/flow/${f.flow_id}`, { abfrage_s: 0, bmslog_h: "0", akku_port: 8080 });
  if (r.type !== "create_entry") throw new Error(`Einrichten: ${JSON.stringify(r)}`);
  await geladen();
}
/** Text aus einem Dialog: die Liste „Aufräumen“. */
const dialog = async () => {
  const a = await ha.api("/api/config/config_entries/options/flow", { handler: e.entry_id });
  const b = await ha.api(`/api/config/config_entries/options/flow/${a.flow_id}`, { next_step_id: "aufraeumen" });
  return b.description_placeholders?.liste || JSON.stringify(b);
};
/** Text aus __init__.py: die Antwort auf einen Import, der keiner ist. */
const antwort = async () => (await ha.api(`/api/${NEU}/archiv_import`, { nichts: 1 })).message;
const seit = async () => {
  const register = await ha.callWS({ type: "config/entity_registry/list" });
  const L = register.filter((x) => x.platform === NEU).map((x) => x.entity_id);
  return JSON.stringify((await ha.callWS({ type: "get_states" })).filter((s) => L.includes(s.entity_id))
    .map((s) => [s.entity_id, s.last_changed]).sort());
};
const FORMAT = "The data does not have the expected format.";

try {
  const env = { ...process.env, HA_CONTAINER: CONTAINER, HA_PORT: PORT, HA_TAG: TAG, NEU_KOPIE: "1", OHNE_GITHUB: "1",
    OHNE_FM: "1" };
  execFileSync("sh", [path.join(KOPIE, "dev/wegwerf_ha.sh"), dir, "start"], { env, stdio: "ignore" });
  await verbinden();
  const cfg = await ha.callWS({ type: "get_config" });
  check(`Home Assistant ${TAG} auf Italienisch`, cfg.language === "it" && cfg.version === TAG, JSON.stringify(cfg));
  await ha.api("/api/config/config_entries/flow", { handler: "byd_hvs" });
  await sleep(3000);
  await einrichten();
  ha.close();
  docker("restart", "-t", "60", CONTAINER); // danach hat noch kein Dialog die Datei geladen
  await verbinden();
  await geladen();

  let kurz = await antwort();
  check("Nach dem Start: Text aus __init__.py in der eingestellten Sprache", kurz === `⟦${FORMAT}⟧`, kurz);
  let text = await dialog();
  check("Nach dem Start: Dialog", text.includes("⟦") && !text.includes("⟪"), text);

  await sleep(5000); // erste Werte abwarten
  const vorher = await seit();
  await ha.callWS({ type: "config/core/update", language: "fr" });
  await bis(async () => (kurz = await antwort()) === `⟪${FORMAT}⟫`, 15000);
  check("Sprache umgestellt: neue Texte ohne Neustart", kurz === `⟪${FORMAT}⟫`, kurz);
  text = await dialog();
  check("Sprache umgestellt: Dialog", text.includes("⟪") && !text.includes("⟦"), text);
  const nachher = await seit();
  check("Sprache umgestellt: Der Eintrag wurde nicht neu geladen", vorher.length > 100 && vorher === nachher, nachher);

  await ha.callWS({ type: "config/core/update", language: "sv" });
  await sleep(2000);
  text = await dialog();
  check("Sprache ohne Datei: Englisch", await antwort() === FORMAT && !/[⟦⟪]/.test(text) && /\bthe\b/.test(text), text);
  await ha.callWS({ type: "config/core/update", language: "de" });
  await sleep(1000);
  text = await dialog();
  check("Zurück auf Deutsch", await antwort() === "Die Daten haben nicht das erwartete Format." && !/[⟦⟪]/.test(text) &&
    /\bder\b|\bdie\b/.test(text), text);

  const log = execFileSync("sh", ["-c", `docker logs ${CONTAINER} 2>&1`], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
  // Stellt jemand die Sprache um, warnt Home Assistant selbst für jede Integration mit Entitäten („Invalid domain …“)
  const schlimm = log.split("\n").filter((z) => /ERROR|WARNING|Traceback|Detected/.test(z) && z.includes(NEU) &&
    !/We found a custom integration|Failed to load integration for translation: Invalid domain/.test(z));
  check("Protokoll: keine Fehler, kein blockierender Zugriff auf die Platte", !schlimm.length, schlimm.join(" · "));
  ha.close();
} catch (x) {
  check("ohne Abbruch", false, x.stack);
} finally {
  try { docker("rm", "-f", CONTAINER); } catch { /* lief nie */ }
}
console.log(`${ok} bestanden, ${fail} nicht (Home Assistant ${TAG}, ${ORT})`);
process.exit(fail ? 1 : 0);
