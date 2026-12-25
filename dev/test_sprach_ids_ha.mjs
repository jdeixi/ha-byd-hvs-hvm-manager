// Entitäts-IDs auf Systemen in anderen Sprachen, im Wegwerf-HA (entity.py, IdMixin):
//   HA_TAG=2026.12.3 HA_CONTAINER=zwei-null-spr-1 HA_PORT=8220 node dev/test_sprach_ids_ha.mjs <Ordner>
// Anders als die übrigen Tests startet er Home Assistant selbst (dev/wegwerf_ha.sh), je Fall in einem neuen Ordner unter
// <Ordner>, und räumt seinen Container am Ende weg. Das Image muss schon da sein. Verglichen wird der Arbeitsstand
// (oder BAUM=<anderer Ordner mit custom_components und dev>) mit dem letzten Stand vor den Sprachen (STAND=<Commit>).
// Neue Installation:
//   en, de              alles wie am alten Stand: IDs, Namen, Kennungen, Übersetzungs-Schlüssel
//   fr, pt-BR, es-419   IDs wie auf einem englischen System, die Namen übersetzt
//   gegenprobe          alter Stand mit französischer Datei: Die IDs sind französisch. Sonst prüfte der Test nichts
// Bestand (bestand-kostal, bestand-sma): am alten Stand auf einem französischen System eingerichtet, dann kommen die
// Datei und der neue Stand dazu. Die IDs bleiben, „ID neu erzeugen“ (kennt 2024.11 noch nicht) ändert keine, und was
// danach dazukommt, ist Englisch.
// Jeder Fall richtet Kostal und SMA ein: nur lesen, dann mit Gerätetest und Steuern. Gestartet wird kein Gerätetest.
// NUR=fr,bestand-sma: nur diese Fälle. Die Sprachdateien sind nachgemacht (jeder Name bekommt ein Wort davor) und liegen
// nur im Ordner des Wegwerf-HA. Alle Fälle zusammen dauern sieben bis acht Minuten. Nur Testdaten.
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const CONTAINER = process.env.HA_CONTAINER || "zwei-null-spr-1", PORT = process.env.HA_PORT || "8220";
const TAG = process.env.HA_TAG || "2026.12.3", STAND = process.env.STAND || "676a432";
const REPO = path.join(path.dirname(fileURLToPath(import.meta.url)), ".."), BAUM = path.resolve(process.env.BAUM || REPO);
const WURZEL = process.argv[2] && path.resolve(process.argv[2]);
const URL0 = `http://127.0.0.1:${PORT}`, NEU = "byd_hvs_manager";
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
const J = (x) => JSON.stringify(x), sleep = (ms) => new Promise((r) => setTimeout(r, ms)), t0 = Date.now();
const check = (name, cond, info = "") => {
  cond ? ok++ : fail++;
  const zeit = Math.round((Date.now() - t0) / 1000);
  const dazu = ["", "[]"].includes(info) ? "" : `  (${String(info).slice(0, 700)})`;
  console.log(`${cond ? "✓" : "✗"} [${zeit} s] ${name}${dazu}`);
  return !!cond;
};
async function bis(f, ms) {
  for (const t = Date.now(); ; await sleep(700)) {
    const v = await f();
    if (v || Date.now() - t > ms) return v;
  }
}

// ---- Zwei Quellbäume: der alte Stand und der neue ----
fs.mkdirSync(WURZEL, { recursive: true });
const ORT = fs.mkdtempSync(path.join(WURZEL, `ids-${TAG}-`)), ALT = path.join(ORT, "alt"), JETZT = path.join(ORT, "jetzt");
fs.mkdirSync(ALT);
execFileSync("tar", ["-x", "-C", ALT], { input: execFileSync("git", ["-C", REPO, "archive", STAND, "custom_components",
  "dev/wegwerf_ha.sh", "dev/nachbau"], { maxBuffer: 256 * 1024 * 1024 }) });
fs.mkdirSync(path.join(JETZT, "dev"), { recursive: true });
for (const x of ["custom_components", "dev/wegwerf_ha.sh", "dev/nachbau"]) {
  fs.cpSync(path.join(BAUM, x), path.join(JETZT, x), { recursive: true, filter: (q) => !q.includes("__pycache__") });
}
const WORT = { fr: "Français", "pt-BR": "Português", "es-419": "Español" };
const komponente = (baum) => path.join(baum, "custom_components", NEU);
const englisch = (baum) => JSON.parse(fs.readFileSync(path.join(komponente(baum), "translations/en.json"), "utf8"));
/** Nachgemachte Sprachdatei in den Ordner einer Komponente schreiben: vor jedem Entitätsnamen steht ein Wort. */
function sprachdatei(ordner, baum, sprache) {
  const d = englisch(baum);
  for (const v of Object.values(d.entity).flatMap(Object.values)) if (v.name) v.name = `${WORT[sprache]} ${v.name}`;
  fs.writeFileSync(path.join(ordner, "translations", `${sprache}.json`), J(d));
}
const NAMEN = Object.entries(englisch(JETZT).entity).flatMap(([dom, x]) => Object.keys(x).map((k) => `${dom}|${k}`));

// ---- Home Assistant ----
let ha, e, dir, nr = 0;
async function verbinden() {
  const da = async () => { try { return (await fetch(`${URL0}/manifest.json`)).ok; } catch { return false; } };
  if (!await bis(da, 240000)) throw new Error("Home Assistant antwortet nicht");
  ha = await haTest(dir);
  await bis(async () => (await ha.callWS({ type: "get_config" })).state === "RUNNING", 180000);
}
const eintrag = async (domain) => (await ha.callWS({ type: "config_entries/get", domain }))[0];
const geladen = async () => {
  e = await bis(async () => { const x = await eintrag(NEU); return x?.state === "loaded" ? x : null; }, 60000);
  if (!e) throw new Error("2.0 ist nicht geladen");
};
/** Neue Installation auf einem System in dieser Sprache. ``datei``: mit nachgemachter Sprachdatei. */
async function starten(baum, sprache, datei) {
  dir = path.join(ORT, `${++nr}-${path.basename(baum)}-${sprache}`);
  fs.mkdirSync(dir);
  fs.writeFileSync(path.join(dir, "configuration.yaml"), `homeassistant:
  name: Test 2.0
  time_zone: Europe/Vienna
  country: AT
  unit_system: metric
  language: ${sprache}
default_config:
recorder:
  commit_interval: 1
logger:
  default: warning
`);
  const ziel = path.join(komponente(baum), "translations", `${sprache}.json`);
  const echt = fs.existsSync(ziel) && fs.readFileSync(ziel);
  if (datei) sprachdatei(komponente(baum), baum, sprache); // wegwerf_ha.sh kopiert den Baum; danach steht er wie vorher da
  const env = { ...process.env, HA_CONTAINER: CONTAINER, HA_PORT: PORT, HA_TAG: TAG, NEU_KOPIE: "1", OHNE_GITHUB: "1",
    OHNE_FM: "1", KOSTAL_WR: "1", SMA_WR: "1", SUNGROW_WR: "1" };
  execFileSync("sh", [path.join(baum, "dev/wegwerf_ha.sh"), dir, "start"], { env, stdio: "ignore" });
  if (datei) { if (echt) fs.writeFileSync(ziel, echt); else fs.rmSync(ziel); }
  await verbinden();
  const cfg = await ha.callWS({ type: "get_config" });
  if (cfg.language !== sprache || cfg.version !== TAG) throw new Error(`Falsches System: ${cfg.version} ${cfg.language}`);
  await ha.api("/api/config/config_entries/flow", { handler: "byd_hvs" });
  await sleep(3000);
  const f = await ha.api("/api/config/config_entries/flow", { handler: NEU });
  const r = await ha.api(`/api/config/config_entries/flow/${f.flow_id}`, { abfrage_s: 0, bmslog_h: "0", akku_port: 8080 });
  if (r.type !== "create_entry") throw new Error(`Einrichten: ${J(r)}`);
  await geladen();
}
/** Neue Fassung hinlegen und neu starten, wie ein Update von Hand. Der Eintrag und das Register bleiben. */
async function neustart(baum, sprache) {
  ha.close();
  docker("stop", "-t", "60", CONTAINER);
  const hier = path.join(dir, "custom_components", NEU);
  fs.rmSync(hier, { recursive: true });
  fs.cpSync(komponente(baum), hier, { recursive: true });
  sprachdatei(hier, baum, sprache);
  docker("start", CONTAINER);
  await verbinden();
  await geladen();
}
async function dialog(schritt, eingabe) {
  const a = await ha.api("/api/config/config_entries/options/flow", { handler: e.entry_id });
  const b = await ha.api(`/api/config/config_entries/options/flow/${a.flow_id}`, { next_step_id: schritt });
  const r = await ha.api(`/api/config/config_entries/options/flow/${b.flow_id}`, eingabe);
  if (r.type !== "create_entry") throw new Error(`Dialog ${schritt}: ${J(r)}`);
  await sleep(1500);
  await geladen();
}
const register = async () => (await ha.callWS({ type: "config/entity_registry/list" })).filter((x) => x.platform === NEU);
const kurz = (x) => `${x.entity_id.split(".")[0]}|${x.unique_id.replace(`${e.entry_id}_`, "")}`;

/** Alle Entitäten von 2.0, sobald ``kennung`` mit diesem Schlüssel da ist: ID, Name, Anzeigename, Schlüssel, und welche ID
 * „ID neu erzeugen“ vorschlägt (null, wenn Home Assistant den Befehl nicht kennt). */
async function stand(kennung, schluessel) {
  const da = await bis(async () => (await register()).some((x) => kurz(x) === kennung && x.translation_key === schluessel),
    60000);
  if (!da) throw new Error(`${kennung} (${schluessel}) fehlt: ${J((await register()).map(kurz))}`);
  let L, vorher;
  do { vorher = J(L); await sleep(2000); L = await register(); } while (J(L) !== vorher);
  const S = new Map((await ha.callWS({ type: "get_states" })).map((s) => [s.entity_id, s.attributes.friendly_name ?? null]));
  let neu = null;
  try {
    const entity_ids = L.map((x) => x.entity_id);
    neu = await ha.callWS({ type: "config/entity_registry/get_automatic_entity_ids", entity_ids });
  } catch (x) { if (x.code !== "unknown_command") throw x; }
  return Object.fromEntries(L.map((x) => [kurz(x), { id: x.entity_id, name: x.original_name, tk: x.translation_key,
    anzeige: S.get(x.entity_id) ?? null, neu: neu && neu[x.entity_id] }]));
}
const WR = {
  kostal: { port: 6502, geraet: 71, test: { kt_erlaubt: true, kt_bestaetigt: true, kt_wartezeit: 60, kt_netzladen: true,
    kt_schritt: 60, kt_ui: "V01.30.00", kt_hoch: false } },
  sma: { port: 5502, geraet: 3, test: { smt_erlaubt: true, smt_bestaetigt: true, smt_netzladen: true, smt_entladen: true,
    smt_rueckfall: 60, smt_schritt: 60, smt_hoch: false } },
  sungrow: { port: 7502, geraet: 1 },
};
const waehlen = (typ) => dialog("wechselrichter", { wr_typ: typ, wr_host: "127.0.0.1", wr_port: WR[typ].port,
  wr_geraet: WR[typ].geraet });
async function steuern(typ) {
  await dialog(`${typ}_geraetetest`, WR[typ].test);
  await dialog("wr_steuern", { wr_steuern_erlaubt: true, wr_steuern_allein: true,
    ...(typ === "kostal" && { wr_steuern_netz: true }) });
}
const nurLesen = (typ) => stand(`select|${typ}_steuermodus`, `${typ}_steuermodus`);
const mitSteuern = (typ) => stand(`select|${typ}_steuermodus`, `${typ}_steuermodus_frei`);

const probleme = [];
function protokoll(was) {
  const log = execFileSync("sh", ["-c", `docker logs ${CONTAINER} 2>&1`], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
  probleme.push(...log.split("\n").filter((z) => /ERROR|Traceback|Detected that|suggested_object_id/.test(z) &&
    z.includes(NEU)).map((z) => `${was}: ${z}`));
}
/** Eine neue Installation, der Reihe nach mit allen Wechselrichtern → { Abschnitt: { Kennung: … } }. */
const fertig = new Map();
async function neu(baum, sprache, datei = false) {
  const was = `${path.basename(baum)} ${sprache}${datei ? " mit Datei" : ""}`;
  if (fertig.has(was)) return fertig.get(was);
  await starten(baum, sprache, datei);
  const E = { grund: await stand("sensor|zellen_spreizung", "zellen_spreizung") };
  for (const typ of ["kostal", "sma"]) {
    await waehlen(typ);
    E[typ] = await nurLesen(typ);
    await steuern(typ);
    E[`${typ}_steuern`] = await mitSteuern(typ);
  }
  await waehlen("sungrow");
  E.sungrow = await stand("sensor|sungrow_probe", "sungrow_probe");
  // Was die Karten sehen: hass.entities kommt aus dieser Liste. Ohne „tk“ fänden sie unsere Entitäten nicht
  const L = (await ha.callWS({ type: "config/entity_registry/list_for_display" })).entities.filter((x) => x.pl === NEU);
  check(`${was}: jede Entität kommt mit translation_key bei den Karten an`, L.length > 20 && L.every((x) => x.tk), L.length);
  protokoll(was);
  ha.close();
  fs.writeFileSync(path.join(ORT, `${was.replaceAll(" ", "-")}.json`), JSON.stringify(E, null, 1));
  fertig.set(was, E);
  return E;
}

// ---- Vergleiche ----
const zeilen = (E) => Object.entries(E).flatMap(([ab, x]) => Object.entries(x).map(([k, v]) => [`${ab} ${k}`, v]));
/** Unterschiede in ``felder``. Was im alten Stand fehlt, ist eine neue Entität und kein Unterschied. */
function anders(A, B, felder) {
  const b = new Map(zeilen(B));
  return zeilen(A).filter(([k, v]) => !b.has(k) || felder.some((f) => v[f] !== b.get(k)[f]))
    .map(([k, v]) => `${k}: ${J(felder.map((f) => v[f]))} → ${b.has(k) ? J(felder.map((f) => b.get(k)[f])) : "fehlt"}`);
}
const gleich = (was, A, B, felder) => {
  const u = anders(A, B, felder);
  check(`${was}: ${zeilen(A).length} Einträge verglichen, ${u.length} anders`, !u.length, u.slice(0, 3).join(" · "));
};
const erzeugt = (was, E) => {
  const alle = zeilen(E), falsch = alle.filter(([, v]) => v.neu !== v.id);
  if (alle.every(([, v]) => v.neu === null)) return console.log(`– ${was}: „ID neu erzeugen“ gibt es in ${TAG} nicht`);
  return check(`${was}: „ID neu erzeugen“ ändert ${falsch.length} von ${alle.length}`, !falsch.length,
    J(falsch.slice(0, 2)));
};
const uebersetzt = (was, E, sprache, en) => {
  const EN = new Map(zeilen(en)), falsch = zeilen(E).filter(([k, v]) => v.name !== `${WORT[sprache]} ${EN.get(k)?.name}` ||
    (v.anzeige !== null && !v.anzeige.includes(`${WORT[sprache]} `)));
  check(`${was}: alle Namen übersetzt`, zeilen(E).length > 0 && !falsch.length, J(falsch.slice(0, 2)));
};

const FAELLE = {
  async en() {
    const alt = await neu(ALT, "en"), jetzt = await neu(JETZT, "en");
    gleich("en: IDs, Namen und Schlüssel wie am alten Stand", alt, jetzt, ["id", "name", "anzeige", "tk", "neu"]);
    erzeugt("en", jetzt);
    const da = new Set(zeilen(jetzt).map(([k, v]) => `${k.split(" ")[1].split("|")[0]}|${v.tk}`));
    const nie = NAMEN.filter((k) => !da.has(k));
    check(`en: Jeder der ${NAMEN.length} Namen aus en.json kam vor`, !nie.length, nie.join(", "));
  },
  async de() {
    const jetzt = await neu(JETZT, "de");
    const alt = await neu(ALT, "de");
    gleich("de: IDs, Namen und Schlüssel wie am alten Stand", alt, jetzt, ["id", "name", "anzeige", "tk", "neu"]);
    erzeugt("de", jetzt);
  },
  async gegenprobe() {
    const u = anders(await neu(ALT, "en"), await neu(ALT, "fr", true), ["id"]);
    check(`Gegenprobe, alter Stand mit fr.json: ${u.length} IDs wären französisch`, u.length > 20, u[0]);
  },
};
for (const s of Object.keys(WORT)) {
  FAELLE[s] = async () => {
    const en = await neu(ALT, "en"), jetzt = await neu(JETZT, s, true);
    gleich(`${s}: IDs und Schlüssel wie auf einem englischen System am alten Stand`, en, jetzt, ["id", "tk", "neu"]);
    uebersetzt(s, jetzt, s, en);
    erzeugt(s, jetzt);
  };
}
for (const [typ, danach] of [["kostal", "sma"], ["sma", "kostal"]]) {
  FAELLE[`bestand-${typ}`] = async () => {
    const was = `Bestand mit ${typ}`, lesen = async () => ({ [typ]: await mitSteuern(typ) });
    await starten(ALT, "fr", false);
    await stand("sensor|zellen_spreizung", "zellen_spreizung");
    await waehlen(typ);
    await steuern(typ);
    const vorher = await lesen();
    check(`${was}: vorher englisch`, zeilen(vorher).every(([, v]) => !/^fran/i.test(v.name)), zeilen(vorher).length);
    await neustart(ALT, "fr"); // die Datei allein: So liefe es ohne die neue Basisklasse
    const nurDatei = await lesen();
    gleich(`${was}, nur die Datei: IDs`, vorher, nurDatei, ["id"]);
    const weg = zeilen(nurDatei).filter(([, v]) => v.neu !== null && v.neu !== v.id);
    if (zeilen(nurDatei).some(([, v]) => v.neu !== null)) {
      check(`${was}, nur die Datei (Gegenprobe): „ID neu erzeugen“ machte ${weg.length} französisch`, weg.length > 20,
        J(weg[0]));
    }
    await neustart(JETZT, "fr");
    const jetzt = await lesen();
    gleich(`${was}, Datei und neuer Stand: IDs und Schlüssel`, vorher, jetzt, ["id", "tk"]);
    uebersetzt(was, jetzt, "fr", vorher);
    erzeugt(was, jetzt);
    await waehlen(danach);
    await steuern(danach);
    const dazu = { [danach]: await mitSteuern(danach) };
    const frz = zeilen(dazu).filter(([, v]) => /franc/i.test(v.id));
    check(`${was}: Was mit ${danach} dazukommt, bekommt eine englische ID`, zeilen(dazu).length > 20 && !frz.length,
      J(frz[0]));
    uebersetzt(`${was}, dann ${danach}`, dazu, "fr", { [danach]: await englischeNamen() });
    erzeugt(`${was}, dann ${danach}`, dazu);
    protokoll(was);
    ha.close();
  };
}
/** Die englischen Namen zu dem, was gerade im Register steht (aus en.json). */
async function englischeNamen() {
  const en = englisch(JETZT).entity;
  return Object.fromEntries((await register()).map((x) =>
    [kurz(x), { name: en[x.entity_id.split(".")[0]][x.translation_key].name }]));
}

const nur = process.env.NUR ? process.env.NUR.split(",") : Object.keys(FAELLE);
for (const f of nur) if (!FAELLE[f]) ende(`Unbekannter Fall ${f}: ${Object.keys(FAELLE).join(", ")}`);
try {
  for (const f of nur) {
    try { await FAELLE[f](); } catch (x) { check(`${f}: ohne Abbruch`, false, x.stack); }
  }
} finally {
  try { docker("rm", "-f", CONTAINER); } catch { /* lief nie */ }
}
check("Keine Fehler oder Warnungen zu 2.0 im Protokoll von Home Assistant", !probleme.length,
  probleme.slice(0, 3).join(" · "));
console.log(`${ok} bestanden, ${fail} nicht (Home Assistant ${TAG}, ${ORT})`);
process.exit(fail ? 1 : 0);
