// Gemeinsamer Ablauf von dev/test_kostal_steuern_ha.mjs und dev/test_sma_steuern_ha.mjs: 2.0 steuert den Akku über den
// Nachbau des Wechselrichters, im Wegwerf-HA. Was je Hersteller anders ist, steht in den beiden Dateien.
//
// Der Nachbau läuft hier nicht in Home Assistant, sondern als eigener Prozess auf diesem Rechner (dev/nachbau_aussen.py, nur
// 127.0.0.1, freier Port). Sonst wäre er bei jedem Neustart mit weg, und niemand sähe, was 2.0 zuletzt schrieb. Aus dem
// Container ist er unter host.docker.internal erreichbar (Docker Desktop).
//
// Sieben Abschnitte, jeder richtet sich selbst ein (Eintrag, Dialoge, Speicher der Testergebnisse) und löscht den Eintrag:
//   1 Dialog und Freigabe: ohne Häkchen trocken, ohne Belege und nur mit Teil 1 abgelehnt, „Aktiv“ → „Nur beobachten“. Der
//     Knopf „sofort beenden“ schreibt ohne Gerätetest und am falschen Modell nichts
//   2 hartes Ende von Hand, Knöpfe (auch vor der Lese-Probe), Sperre übersteht den Neustart, Steuerung weg, zweites Programm
//   3 von Hand: Laden, Entladen, beide Sperren, „auto“, Pause vor der Sperre, Sperren „bis Automatik“ und „bis Freigabe“
//   4 Verbindung weg: kurz, länger als der Rückfall, länger als 15 Minuten
//   5 Ende von selbst und die 5-Minuten-Prüfung, andere Stufe mitten im Laden, der Akku-Modus beendet auch, was von Hand
//     läuft, „Alles zurücksetzen“, Eintrag mitten im Laden gelöscht
//   6 über die Akku-Steuerung: Neuladen, Neustart und hartes Ende mitten im Laden, sie nimmt jedes Mal wieder auf. Dazu
//     Neuladen und Neustart mitten im Entladen und in beiden Sperren von Hand: Nichts bleibt stehen
//   7 andere Firmware am Wechselrichter: während nichts läuft, mitten im Laden und unbemerkt kurz vor einem Befehl
// Ohne TEIL laufen alle nacheinander (gut zwei Stunden). TEIL=k/n: der k-te von n Teilen, für n Läufe nebeneinander, je in
// einem eigenen Wegwerf-HA. 1/3 sind die Abschnitte 1, 4 und 7, 2/3 sind 2 und 5, 3/3 sind 3 und 6, je 30 bis 50 Minuten.
// TEIL=k: nur Abschnitt k. Nur Testdaten.
// WAS=vollladen: stattdessen die sechs Abschnitte aus dev/steuern_vollladen_ha.mjs (Z-218).
import { execFileSync, spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import readline from "node:readline";
import { fileURLToPath } from "node:url";
import { isDeepStrictEqual } from "node:util";
import { haTest } from "./ha_test.mjs";
import { vollladen } from "./steuern_vollladen_ha.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CONTAINER = process.env.HA_CONTAINER || "zwei-null-ha";
const HIER = path.dirname(fileURLToPath(import.meta.url));
const KARTE = path.join(HIER, "../custom_components/byd_hvs_manager/frontend/akku-steuerung-card.js");
const NEU = "byd_hvs_manager", ADR = "host.docker.internal";
const LADEN = "charge_from_grid", ENTLADEN = "discharge_to_grid";
const KEIN_ENTLADEN = "block_discharging", KEIN_LADEN = "block_charging";
const MODUS = "input_select.akku_modus", AUTOMATIK = "Automatik", H_LADEN = "Laden aus Netz", H_ENTLADEN = "Entladen";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
export const J = (x) => JSON.stringify(x) ?? "undefined";

// Der Sensor darf Codes oder ihre Texte zeigen, die Vorgabe lässt das offen
const CODE = {
  bis_automatik: /bis_automatik|bis „Akku-Modus“/, bis_freigabe: /bis_freigabe|bis ein Administrator/,
  knopf: /"knopf"|sofort beenden“ gedrückt/, keine_leistung: /"keine_leistung"|keine Leistung eingestellt/,
  steuerung_weg: /"steuerung_weg"|nicht mehr auf 2\.0|keine Befehle von außen mehr/,
  soc_oben: /"soc_oben"|voll genug/, verbindung: /"verbindung"|zu lange nicht geantwortet/,
  zweites: /"(folgt_nicht|zurueckgelesen)"|(tut|tat) nicht, was 2\.0|etwas anderes, als 2\.0/,
  knopf_nichts: /"knopf_nichts_geschrieben"|hat nichts an den \S+ geschrieben/,
  freigabe_weg: /"freigabe_weg"|darf diesen Akku nicht mehr steuern/, modell: /"modell"|Steuern kann 2\.0 nur/,
  probe_fehlt: /"probe_fehlt"|Start der Integration ist die Lese-Probe noch nicht bestanden/,
  test_fehlt: /test_fehlt|noch keinen Gerätetest/, teil_2: /"(beenden|sperre)_unbelegt"|Gerätetest Teil 2 starten/,
};

/** Speicher der Testergebnisse, wie ihn die Gerätetests am Nachbau füllen. ``teil`` 1: nur Teil 1 gelaufen, 2: beide.
 * Laden ist bis 1500 W belegt, bei 3000 W folgte er nicht. ``nach_sollwert``: Befund A1 (Kostal) bzw. T1 (SMA).
 * ``voll``: Ein Vollladen ging hier schon bis zum Ende (Z-218). */
export function belege(typ, anlage, { teil, nach_sollwert, zeit_s, voll }) {
  const datum = "2026-12-22T18:00:00+00:00", fassung = 1;
  const befehl = (t, gemessen_w, urteil = "folgt") => ({ datum, urteil, grund: null, gemessen_w, teil: t, fassung });
  const rueckfall = (t) =>
    ({ datum, urteil: "faellt_zurueck", zeit_s, zeit_max_s: zeit_s, teil: t, fassung });
  const befund = (code) => ({ datum, code, zeit_s: null, zeit_max_s: null, teil: 2, fassung });
  const kostal = typ === "kostal";
  const block = {
    rahmen: kostal ? { modell: "PLENTICORE plus 5.5", firmware: "MC 01.52 · IOC 05.11", ui: "1.30", anlage } :
      { modell: "Typ 19048", firmware: "0x03270052", ui: null, anlage },
    befehle: { netzladen: { 500: befehl(1, -498) }, entladen: { 500: befehl(1, 498) },
      laden_sperren: { 0: befehl(1, 0) }, entladen_sperren: { 0: befehl(1, 0) } },
    rueckfall: { entladen_sperren: rueckfall(1) }, befunde: {},
    ...(kostal && { offen: { laden_w: 5000, entladen_w: 5000, datum } }),
    ...(voll && { voll: { datum, soc: 100, zelle_v: 3.48, dauer_s: 21600 } }),
  };
  if (teil === 2) {
    block.befehle.netzladen = { 500: befehl(2, -498), 1500: befehl(2, -1497), 3000: befehl(2, -1600, "folgt_nicht") };
    block.befehle.entladen = { 500: befehl(2, 498) };
    block.rueckfall.entladen = rueckfall(2);
    if (!kostal) block.rueckfall.netzladen = rueckfall(2);
    block.befunde = kostal ? { A1: befund(nach_sollwert), A2: befund("steht"), A3: befund("regelt_selbst"),
      A4: befund("grenze_wirkt") } : { T1: befund(nach_sollwert) };
  }
  return { version: 1, minor_version: 1, key: `${NEU}.geraetetest`, data: { [typ]: block } };
}

/** Der Nachbau als eigener Prozess → ``ruf(Auftrag, Daten)``. Endet dieser Test, endet er auch. */
async function nachbauStarten(typ) {
  const p = spawn("python3", [path.join(HIER, "nachbau_aussen.py"), typ], { stdio: ["pipe", "pipe", "inherit"] });
  const wartend = new Map();
  let nr = 0, portDa;
  const erstes = new Promise((ok) => { portDa = ok; });
  readline.createInterface({ input: p.stdout }).on("line", (zeile) => {
    const m = JSON.parse(zeile);
    if (m.port) return portDa(m.port);
    const [ok, nein] = wartend.get(m.nr);
    wartend.delete(m.nr);
    if (m.fehler) nein(new Error(`Nachbau: ${m.fehler}`)); else ok(m.antwort);
  });
  p.on("exit", (code) => { console.error(`Der Nachbau ist zu Ende (${code})`); process.exit(2); });
  const ruf = (tu, daten = {}) => new Promise((ok, nein) => {
    wartend.set(++nr, [ok, nein]);
    p.stdin.write(`${J({ nr, tu, daten })}\n`);
  });
  return { ruf, port: await erstes };
}

/** Welche der ``anzahl`` Abschnitte (ab 0) laufen, aus der Umgebungsvariable TEIL. */
export function auswahl(teil, anzahl) {
  const alle = [...Array(anzahl).keys()];
  if (!teil) return alle;
  const m = /^(\d+)(?:\/(\d+))?$/.exec(teil);
  if (!m) return [];
  const k = Number(m[1]) - 1, n = m[2] && Number(m[2]);
  return alle.filter((i) => (n ? k < n && i % n === k : i === k));
}

export async function steuern(H) {
  const dir = process.argv[2];
  if (!dir) { console.error("Ordner des Wegwerf-HA fehlt"); process.exit(2); }
  let ok = 0, fail = 0;
  const t00 = Date.now();
  const check = (name, cond, info = "") => {
    cond ? ok++ : fail++;
    const zeit = Math.round((Date.now() - t00) / 1000);
    console.log(`${cond ? "✓" : "✗"} [${zeit} s] ${name}${info !== "" ? `  (${String(info).slice(0, 900)})` : ""}`);
    return !!cond;
  };
  /** Prüft jede Sekunde, bis ``f`` etwas liefert; danach liefert es, was zuletzt kam. */
  const bis = async (f, ms = 20000) => {
    const t = Date.now();
    for (;;) { const v = await f(); if (v || Date.now() - t > ms) return v; await sleep(1000); }
  };
  const vorSekunden = (t) => `${Math.round((Date.now() - t) / 1000)} s`;

  // ---- Home Assistant ----
  let ha, e, E = {};
  async function verbinden() {
    for (let i = 0; ; i++) {
      try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ }
      if (i > 180) { console.error("Home Assistant antwortet nicht"); process.exit(2); }
      await sleep(1000);
    }
    ha = await haTest(dir);
    await bis(async () => (await ha.callWS({ type: "get_config" })).state === "RUNNING", 120000);
  }
  const eintraege = (domain) => ha.callWS({ type: "config_entries/get", domain });
  const geladen = async () => {
    e = await bis(async () => { const x = (await eintraege(NEU))[0]; return x && x.state === "loaded" ? x : null; }, 60000);
    return e;
  };
  const dienst = (d, s, data = {}) => ha.callWS({ type: "call_service", domain: d, service: s, service_data: data });
  const zustand = async (id) => (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id === id);
  const zustandSetzen = (id, state, attributes) => ha.fetchWithAuth(`/api/states/${id}`,
    { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ state, attributes }) });
  const reg = async () => (await ha.callWS({ type: "config/entity_registry/list" })).filter((x) => x.platform === NEU);
  const logbuch = async (ab) => (await ha.callWS({ type: "logbook/get_events", start_time: new Date(ab).toISOString() }))
    .map((x) => x.message || "");
  const meldungen = async () => (await ha.callWS({ type: "persistent_notification/get" }))
    .map((m) => [m.notification_id, m.created_at, m.message, m.title]).sort();
  /** Kam seit ``ab`` eine Meldung, in deren Titel und Text alle ``muster`` stehen? (5 s Spiel: zwei Uhren) */
  const kamMeldung = (ab, ...muster) => bis(async () => (await meldungen()).some(([, zeit, text, titel]) =>
    Date.parse(zeit) > ab - 5000 && muster.every((m) => m.test(`${titel} ${text}`))), 20000);
  const menue = async () =>
    (await ha.api("/api/config/config_entries/options/flow", { handler: e.entry_id })).menu_options || [];
  async function dialog(schritt, eingabe) {
    const a = await ha.api("/api/config/config_entries/options/flow", { handler: e.entry_id });
    const b = await ha.api(`/api/config/config_entries/options/flow/${a.flow_id}`, { next_step_id: schritt });
    if (!eingabe) return b;
    const r = await ha.api(`/api/config/config_entries/options/flow/${b.flow_id}`, eingabe);
    if (r.type === "create_entry") { await sleep(5000); await geladen(); }
    return r;
  }
  const versuch = async (f) => { try { await f(); return null; } catch (x) { return x; } };
  const grund = (x) =>
    x ? `${x.message || ""} ${x.translation_key || ""} ${J(x.translation_placeholders || {})}` : "nicht abgelehnt";
  const druecken = (eid) => dienst("button", "press", { entity_id: eid });

  // Dateien von Home Assistant (der Ordner ist in den Container eingebunden)
  const ablage = (name) => path.join(dir, ".storage", name);
  const DATEI = ablage(`${NEU}.geraetetest`), SPERREN = ablage(`${NEU}_steuern`), EINTRAEGE = ablage("core.config_entries");
  const lesen = (datei) => { try { return JSON.parse(fs.readFileSync(datei, "utf8")); } catch { return null; } };
  const optionen = () => lesen(EINTRAEGE)?.data.entries.find((x) => x.entry_id === e.entry_id)?.options || {};
  const gespeicherteSperre = () => lesen(SPERREN)?.data?.[e.entry_id] || null;

  // ---- Nachbau: Was 2.0 schrieb, als Sätze [Register, Wert] in der Reihenfolge, in der sie ankamen ----
  const nb = await nachbauStarten(H.typ);
  const setzen = (d) => nb.ruf("setzen", d);
  const eigenes = async (ab) => (await nb.ruf("zustand")).log.filter(([t, , , fremd]) => !fremd && t >= ab);
  async function saetze(ab = 0) {
    const aus = [];
    for (const [t, register, wert] of await eigenes(ab)) {
      const s = aus.at(-1);
      if (s && t - s.bis < 5000 && !s.satz.some(([r]) => r === register)) { s.satz.push([register, wert]); s.bis = t; }
      else aus.push({ von: t, bis: t, satz: [[register, wert]] });
    }
    return aus;
  }
  /** Beim Kostal ist die Reihenfolge der Register frei, beim SMA steht sie fest. */
  const fest = (satz) => J(H.reihenfolge ? satz : [...satz].sort());
  const gleich = (a, b) => fest(a) === fest(b);
  const kurz = (liste) => J(liste.map((s) => [new Date(s.von).toISOString().slice(11, 19), Object.fromEntries(s.satz)]));
  const kommt = (satz, ab, ms = H.frist_ms) => bis(async () => (await saetze(ab)).find((s) => gleich(s.satz, satz)), ms);
  const nichtsSeit = async (ab, was, ms = 0) => {
    await sleep(ms);
    const da = await saetze(ab);
    return check(`${was}: nichts geschrieben`, !da.length, kurz(da));
  };
  const zuletztBeendet = async (was, satz = H.satz.beenden) => {
    const s = (await saetze()).at(-1);
    check(`${was}: zuletzt steht das Beenden da`, s && gleich(s.satz, satz), kurz((await saetze()).slice(-2)));
    return s;
  };
  /** Wartet zwischen zwei Sätze: Ein Befehl mitten in einem Satz bräche ihn ab, das wäre ein anderer Test. */
  const ruhe = () => bis(async () => {
    const t = (await eigenes(0)).at(-1)?.[0], alter = Date.now() - t;
    return !t || (alter > H.satz_ms && (alter < H.takt_ms - 7000 || alter > H.takt_ms + 20000));
  }, 90000);

  // ---- 2.0 ----
  const id = async (schluessel) =>
    (await reg()).find((x) => x.unique_id === `${e.entry_id}_${H.typ}_${schluessel}`)?.entity_id;
  async function kennungen() {
    E = {};
    for (const k of ["steuermodus", "netz_laden", "netz_entladen", "probe", "probe_knopf", "steuerung", "steuerung_beenden",
      "steuerung_freigeben", "geraetetest", "geraetetest_start", "geraetetest_teil2", "geraetetest_stopp"]) {
      E[k] = await id(k);
    }
    return E;
  }
  const waehlen = (modus) => dienst("select", "select_option", { entity_id: E.steuermodus, option: modus });
  const leistung = (rolle, w) => dienst("number", "set_value", { entity_id: E[`netz_${rolle}`], value: w });
  const gewaehlt = async () => (await zustand(E.steuermodus))?.state;
  const helfer = async () => (await zustand(MODUS))?.state;
  const helferStellen = (option) => dienst("input_select", "select_option", { entity_id: MODUS, option });
  const zahlStellen = (name, value) => dienst("input_number", "set_value", { entity_id: `input_number.${name}`, value });
  /** Die Helfer der Karte anlegen, soweit sie fehlen. */
  async function helferAnlegen() {
    const da = new Set((await ha.callWS({ type: "get_states" })).map((x) => x.entity_id));
    for (const [eid, , cfg] of JSON.parse(fs.readFileSync(KARTE, "utf8").match(/const AKS_HELPERS = (\[.*?\]);\n/)[1])) {
      const [dom, name] = eid.split(".");
      if (!da.has(eid)) await ha.callWS({ type: `${dom}/create`, ...cfg, name });
    }
    await bis(async () => (await zustand(MODUS)) && (await zustand("input_datetime.akku_steuerung_ende")), 15000);
    await helferStellen(AUTOMATIK);
  }
  const lage = async () => {
    const z = await zustand(E.steuerung);
    return z ? { zustand: z.state, ...z.attributes } : null;
  };
  const lageIst = (soll, ms = 30000) =>
    bis(async () => { const l = await lage(); return l?.zustand === soll ? l : null; }, ms);
  const frei = async (was, ms = 90000) =>
    check(`${was}: Sensor „bereit“, nichts gesperrt`, await bis(async () => {
      const l = await lage(); return l?.zustand === "bereit" && !l.sperre; }, ms), J(await lage()));
  /** Wartet, bis 2.0 gesperrt ist, und prüft Sperr-Art und Grund. Fehlt auch die Freigabe, zeigt der Sensor „aus“: immer bei
   * ``OHNE_FREIGABE``, und vielleicht, wenn schon die Lese-Probe „Steuerung weg“ sagt. */
  const OHNE_FREIGABE = ["knopf_nichts", "freigabe_weg"];
  async function gesperrt(was, art, code, ms = 30000) {
    const da = (l) => (l?.zustand === (OHNE_FREIGABE.includes(code) ? "aus" : "gesperrt") ||
      (code === "steuerung_weg" && l?.zustand === "aus")) &&
      CODE[art].test(J(l.sperre));
    await bis(async () => da(await lage()), ms);
    const l = await lage() || {}, a = await gewaehlt();
    check(`${was}: gesperrt „${art}“, der Grund stimmt, Auswahl „auto“`,
      da(l) && CODE[code].test(J(l.grund)) && a === "auto", J([l.zustand, l.sperre, l.grund, a]));
  }
  const frischeProbe = () => bis(async () => { const p = await zustand(E.probe);
    return p && p.state === "bestanden" && p.attributes.zeit &&
      Date.now() - Date.parse(p.attributes.zeit) < 90000 ? p : null; }, 90000);
  async function neueProbe() {
    const t0 = (await zustand(E.probe)).attributes.zeit;
    await druecken(E.probe_knopf);
    return bis(async () => { const p = await zustand(E.probe);
      return p.attributes.zeit !== t0 && p.state === "bestanden" ? p : null; }, 60000);
  }
  const neuladen = () => ha.fetchWithAuth(`/api/config/config_entries/entry/${e.entry_id}/reload`, { method: "POST" });
  const stufe = (s) => dialog("steuerung", { steuerung_stufe: s, steuerung_ziel: "seitenleiste",
    wechselrichter: { st_steuermodus: E.steuermodus, st_netz_laden: E.netz_laden, st_netz_entladen: E.netz_entladen },
    helfer: {}, erweitert: { st_opt_auto: "auto", st_opt_laden: LADEN, st_opt_entladen: ENTLADEN,
      st_opt_sperren: KEIN_ENTLADEN } });
  const diagnose = async () => (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${e.entry_id}`)).text();
  const wirksam = async () => JSON.parse(await diagnose()).data.steuerung?.wirksam;
  async function aktivStellen() {
    const r = await stufe("aktiv");
    check("Akku-Steuerung „Aktiv“ angenommen", r.type === "create_entry", `${r.type} ${J(r.errors || {})}`);
    check("… und sie wirkt", await bis(async () => await wirksam() === "aktiv", 60000), await wirksam());
  }

  async function starten() {
    execFileSync("docker", ["start", CONTAINER]);
    await verbinden();
    await geladen();
    await kennungen();
  }
  /** Home Assistant sauber beenden (``dazwischen`` ändert Dateien) und wieder starten, bis die Lese-Probe da ist. */
  async function neustart(dazwischen) {
    ha.close();
    execFileSync("docker", ["stop", "-t", "60", CONTAINER]);
    await dazwischen?.();
    await starten();
    return check("Home Assistant neu gestartet, Lese-Probe bestanden", !!(await frischeProbe()));
  }
  const hartBeenden = () => { ha.close(); execFileSync("docker", ["kill", CONTAINER]); };

  async function loeschen() {
    const r = await ha.fetchWithAuth(`/api/config/config_entries/entry/${e.entry_id}`, { method: "DELETE" });
    check("Eintrag gelöscht", r.ok, `${r.status}`);
    check("… die Testergebnisse und die gespeicherte Sperre sind weg",
      await bis(() => !fs.existsSync(DATEI) && !gespeicherteSperre(), 15000),
      J([fs.existsSync(DATEI), lesen(SPERREN)?.data]));
  }

  /** Frisch einrichten: Nachbau, 2.0, Wechselrichter, Helfer, Gerätetest-Dialog. Dann mit ``ergebnisse`` Neustart, weil 2.0
   * den Speicher nur beim Start liest, und warten, bis 2.0 steuern darf. */
  async function einrichten({ haken = true, ergebnisse = null, zeit_s = H.zeit_s } = {}) {
    if ((await eintraege(NEU)).length) { await geladen(); await loeschen(); }
    await nb.ruf("zuruecksetzen");
    await setzen({ schreiben_erlaubt: true, ...H.nachbau(zeit_s) });
    if (!(await eintraege("byd_hvs")).length) {
      const f = await ha.api("/api/config/config_entries/flow", { handler: "byd_hvs" });
      check("Nachbau byd_hvs eingerichtet", f.type === "create_entry", f.type);
      await sleep(3000);
    }
    await dienst("byd_hvs", "nachbau_setzen", { werte: { soc: 57 } });
    const f = await ha.api("/api/config/config_entries/flow", { handler: NEU });
    const x = await ha.api(`/api/config/config_entries/flow/${f.flow_id}`, { abfrage_s: 0, bmslog_h: "0", akku_port: 8080 });
    check("2.0 eingerichtet", x.type === "create_entry" && await geladen(), x.type);
    let r = await dialog("wechselrichter", { wr_typ: H.typ, wr_host: ADR, wr_port: nb.port, wr_geraet: H.geraet });
    check("Wechselrichter gewählt", r.type === "create_entry", `${r.type} ${J(r.errors || {})}`);
    await bis(async () => (await kennungen()).probe && E.steuermodus, 30000);
    check("Lese-Probe am Nachbau bestanden", !!(await frischeProbe()), J((await zustand(E.probe))?.attributes));

    await helferAnlegen();
    await zahlStellen("akku_hochstdauer", 4);

    r = await dialog(H.test.dialog, H.test.optionen(zeit_s));
    check("Dialog des Gerätetests gespeichert", r.type === "create_entry", `${r.type} ${J(r.errors || {})}`);
    if (haken) {
      r = await dialog("wr_steuern", H.haken(true));
      check("Dialog „steuern“ gespeichert", r.type === "create_entry", `${r.type} ${J(r.errors || {})}`);
    }
    await kennungen();
    r = await stufe("beobachten");
    check("Akku-Steuerung „Nur beobachten“", r.type === "create_entry", `${r.type} ${J(r.errors || {})}`);
    if (ergebnisse) await mitErgebnissen(ergebnisse, zeit_s);
    if (haken && ergebnisse?.teil === 2) {
      await frei("eingerichtet");
      check("… Laden bis 1500 W, Entladen 500 W, beide Sperren erlaubt",
        await erlaubt() === J([1500, 500, true, true]), J((await lage())?.erlaubt));
    }
  }
  const erlaubt = async () => {
    const l = (await lage())?.erlaubt;
    return J([l?.[LADEN] ?? null, l?.[ENTLADEN] ?? null, ...[KEIN_ENTLADEN, KEIN_LADEN].map((m) => m in (l || {}))]);
  };
  /** Neustart mit vorbereitetem Speicher. ``aendern``: Optionen des Eintrags, wie sie dabei zu ändern sind. */
  async function mitErgebnissen(was, zeit_s = H.zeit_s, aendern = null) {
    const neu = belege(H.typ, optionen().wr_anlage, { ...was, zeit_s: zeit_s + 2 });
    await neustart(() => {
      fs.writeFileSync(DATEI, J(neu));
      if (!aendern) return;
      const ce = lesen(EINTRAEGE);
      aendern(ce.data.entries.find((y) => y.entry_id === e.entry_id).options);
      fs.writeFileSync(EINTRAEGE, J(ce));
    });
    await sleep(3000); // so lange dauert es, bis 2.0 Ergebnisse eines anderen Geräts aus der Datei löscht
    check(`Speicher mit Teil 1${was.teil === 2 ? " und 2" : ""} vorbereitet, 2.0 hält ihn für dieses Gerät`,
      isDeepStrictEqual(lesen(DATEI)?.data, neu.data), J({ ...lesen(DATEI)?.data?.[H.typ]?.rahmen, anlage: undefined }));
  }

  async function vonHand(modus, w) {
    await ruhe();
    const ab = Date.now();
    const x = await versuch(async () => {
      await waehlen(modus);
      if (w) await leistung(modus === LADEN ? "laden" : "entladen", w);
    });
    return { ab, x };
  }
  async function laden(w) {
    const { ab, x } = await vonHand(LADEN, w);
    const s = x ? null : await kommt(H.satz.laden(w), ab);
    check(`von Hand Laden mit ${w} W: kommt am Nachbau an`, s, x ? grund(x) : kurz(await saetze(ab)));
    return s;
  }
  async function auto(was, satz = H.satz.beenden) {
    await ruhe();
    const ab = Date.now();
    const x = await versuch(() => waehlen("auto"));
    check(`${was}, dann „auto“: das Beenden kommt an`, !x && await kommt(satz, ab), x ? grund(x) : kurz(await saetze(ab)));
    return ab;
  }
  /** Jeder Befehl wird abgelehnt, mit Grund, und nichts kommt am Nachbau an. Mit Freigabe darf 2.0 sich eine Leistung
   * merken, auch gesperrt; ohne Freigabe lehnt es auch sie ab. */
  async function allesAbgelehnt(was, muster, auchLeistung) {
    const ab = Date.now(), antworten = [];
    for (const m of [LADEN, ENTLADEN, KEIN_ENTLADEN, KEIN_LADEN]) antworten.push(await versuch(() => waehlen(m)));
    check(`${was}: Laden, Entladen und beide Sperren abgelehnt, mit Grund`,
      antworten.every((x) => x && muster.test(grund(x))), J(antworten.map(grund)));
    const zahlen = [await versuch(() => leistung("laden", 500)), await versuch(() => leistung("entladen", 500))];
    if (auchLeistung) {
      check(`${was}: auch jede Leistung abgelehnt, mit Grund`, zahlen.every((x) => x && muster.test(grund(x))),
        J(zahlen.map(grund)));
    }
    const x = await versuch(() => waehlen("auto"));
    check(`${was}: „auto“ geht, die Auswahl steht darauf`, !x && await gewaehlt() === "auto",
      `${grund(x)} ${await gewaehlt()}`);
    await nichtsSeit(ab, was, 5000);
  }

  let normal;
  /** Ein angemeldeter Benutzer ohne Admin-Rechte drückt einen Knopf → HTTP-Antwort. */
  async function alsBenutzer(eid) {
    if (!normal) {
      const un = `nutzer${Date.now()}`, pw = crypto.randomUUID();
      const nu = await ha.callWS({ type: "config/auth/create", name: "Kein Admin", group_ids: ["system-users"],
        local_only: false });
      await ha.callWS({ type: "config/auth_provider/homeassistant/create", user_id: nu.user.id, username: un,
        password: pw });
      const jpost = async (p, b) => (await fetch(URL0 + p,
        { method: "POST", headers: { "Content-Type": "application/json" }, body: J(b) })).json();
      let lf = await jpost("/auth/login_flow", {
        client_id: URL0 + "/", handler: ["homeassistant", null], redirect_uri: URL0 + "/" });
      lf = await jpost(`/auth/login_flow/${lf.flow_id}`, { client_id: URL0 + "/", username: un, password: pw });
      normal = (await (await fetch(URL0 + "/auth/token", { method: "POST", body: new URLSearchParams(
        { grant_type: "authorization_code", code: lf.result, client_id: URL0 + "/" }) })).json()).access_token;
      check("Benutzer ohne Admin-Rechte angemeldet", !!normal);
    }
    return fetch(URL0 + "/api/services/button/press", { method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${normal}` }, body: J({ entity_id: eid }) });
  }

  // ---- Dialog und Freigabe ----
  async function freigabe() {
    await einrichten({ haken: false });
    const namen = async () => {
      const aus = [];
      for (const k of ["steuermodus", "netz_laden", "netz_entladen"]) {
        aus.push((await zustand(E[k]))?.attributes.friendly_name || "fehlt");
      }
      return aus;
    };
    const trocken = async (was, sauber = true) => {
      const ab = Date.now(), da = [];
      for (const k of ["steuerung", "steuerung_beenden", "steuerung_freigeben"]) {
        if (E[k] && (sauber || ![undefined, "unavailable"].includes((await zustand(E[k]))?.state))) da.push(E[k]);
      }
      check(`${was}: kein Sensor, keine Knöpfe zum Steuern`, !da.length, J(da));
      check(`${was}: die Namen sagen „schreibt nichts“`, (await namen()).every((n) => /schreibt nichts/.test(n)),
        J(await namen()));
      const x = await versuch(async () => { await waehlen(LADEN); await leistung("laden", 700); });
      await sleep(3000);
      const lb = await logbuch(ab);
      check(`${was}: Auswahl trocken, das Logbuch sagt, was 2.0 schreiben würde`, !x && await gewaehlt() === LADEN &&
        lb.some((z) => z.startsWith(`${H.name}: würde `) && /nichts geschrieben/.test(z)), `${grund(x)} ${J(lb)}`);
      const r = await stufe("aktiv");
      check(`${was}: „Aktiv“ abgelehnt`, r.type === "form" && r.errors?.base === "steuer_trocken_aktiv",
        `${r.type} ${J(r.errors)}`);
      await waehlen("auto");
      await leistung("laden", 0);
    };
    const nullAnfragen = async (was) => {
      const n = (await nb.ruf("zustand")).schreiben;
      check(`${was}: keine einzige Schreib-Anfrage am Nachbau`, n === 0, n);
    };
    await trocken("ohne Häkchen");
    await nullAnfragen("ohne Häkchen");
    const vorher = J([E.steuermodus, E.netz_laden, E.netz_entladen]);

    check("Menüpunkt „steuern“ da", (await menue()).includes("wr_steuern"), J(await menue()));
    // Der Dialog des Gerätetests lud 2.0 neu. Vor der nächsten Lese-Probe fehlt nur sie: Mehr weiß 2.0 bis dahin nicht
    check("Lese-Probe nach dem Neuladen bestanden", !!(await frischeProbe()), J((await zustand(E.probe))?.state));
    let r = await dialog("wr_steuern");
    const felder = [...Object.keys(H.haken(true)), "wr_steuern_voll"].sort();
    check("Dialog „steuern“: die Häkchen, alle aus", J((r.data_schema || []).map((x) => x.name).sort()) === J(felder) &&
      r.data_schema.every((x) => x.default === false), J(r.data_schema));
    check("… er sagt, was fehlt", CODE.test_fehlt.test(r.description_placeholders?.fehlt || ""),
      J(r.description_placeholders));
    for (const eines of ["wr_steuern_erlaubt", "wr_steuern_allein"]) {
      r = await dialog("wr_steuern", { ...H.haken(true), [eines]: false });
      check(`Dialog ohne „${eines}“ abgelehnt`, r.type === "form" && J(r.errors).includes("beide_haekchen"), J(r.errors));
    }
    let geladenAb = Date.now();
    r = await dialog("wr_steuern", H.haken(true));
    check("Dialog mit beiden Häkchen gespeichert, auch ohne Gerätetest", r.type === "create_entry",
      `${r.type} ${J(r.errors)}`);
    await bis(async () => (await kennungen()).steuerung_freigeben, 30000);
    check("Sensor und beide Knöpfe da, die drei Steuer-Entitäten heißen wie vorher (Kennung)",
      E.steuerung && E.steuerung_beenden && E.steuerung_freigeben &&
      J([E.steuermodus, E.netz_laden, E.netz_entladen]) === vorher, J(E));
    check("ihre Namen sagen nicht mehr „schreibt nichts“",
      (await namen()).every((n) => !/schreibt nichts|fehlt/.test(n)), J(await namen()));
    await frischeProbe();

    const ohneFreigabe = async (was, code) => {
      const l = await bis(async () => { const y = await lage(); return CODE[code].test(J(y?.gruende)) ? y : null; }, 30000);
      check(`${was}: Sensor „aus“ und sagt, warum`, l?.zustand === "aus", J(await lage()));
      await allesAbgelehnt(was, /wr_steuern_abgelehnt|Gerätetest/, true);
      const y = await stufe("aktiv");
      check(`${was}: „Aktiv“ abgelehnt, mit den Gründen`, y.type === "form" && y.errors?.base === "steuer_trocken_aktiv" &&
        CODE[code].test(J(y.description_placeholders)), `${y.type} ${J(y.errors)} ${J(y.description_placeholders)}`);
      await nullAnfragen(was);
    };
    // Der Knopf beendet auch, was vor dem Start noch von 2.0 lief, aber nicht ohne Freigabe. Nur in den ersten Minuten nach
    // dem Laden könnte er überhaupt etwas schreiben
    const knopfOhneFreigabe = async (was, code) => {
      const l = await bis(async () => { const y = await lage(); return CODE[code].test(J(y?.gruende)) ? y : null; }, 60000);
      const grenze = JSON.parse(await diagnose()).data.wechselrichter.steuern.zeiten.verloren_s, ab = Date.now();
      await druecken(E.steuerung_beenden);
      check(`${was}: „sofort beenden“, solange ein Befehl von vor dem Laden noch gelten könnte`,
        l && Date.now() - geladenAb < grenze * 1000, `${vorSekunden(geladenAb)} von ${grenze} s ${J(l?.gruende)}`);
      await gesperrt(`${was}: „sofort beenden“`, "bis_freigabe", "knopf_nichts");
      check("… die Meldung sagt, dass 2.0 nichts schrieb, und warum",
        await kamMeldung(ab, CODE.knopf_nichts, CODE[code]), J(await meldungen()));
      // Home Assistant sichert das Logbuch erst nach einigen Sekunden, und seine Uhr geht etwas anders als diese
      check("… das Logbuch auch", await bis(async () => (await logbuch(ab - 5000)).some((z) =>
        CODE.knopf_nichts.test(z) && CODE[code].test(z))), J(await logbuch(ab - 5000)));
      await sleep(H.takt_ms + 5000);
      await nullAnfragen(`${was}: „sofort beenden“`);
      await druecken(E.steuerung_freigeben);
      check("… „wieder freigeben“ löst die Sperre", await bis(async () => !(await lage()).sperre, 15000), J(await lage()));
    };
    await knopfOhneFreigabe("Häkchen an, kein Gerätetest", "test_fehlt");
    await ohneFreigabe("Häkchen an, kein Gerätetest", "test_fehlt");
    await mitErgebnissen({ teil: 1 });
    await ohneFreigabe("Häkchen an, nur Teil 1 gelaufen", "teil_2");
    await setzen({ werte: H.falsch });
    geladenAb = Date.now();
    await neuladen();
    await geladen();
    await knopfOhneFreigabe("falsches Modell", "modell");
    await setzen({ werte: H.richtig });

    // Alles belegt, aber die Häkchen fehlen, und aus einer früheren Zeit steht die Stufe „Aktiv“ da
    await mitErgebnissen({ teil: 2, nach_sollwert: H.direkt }, H.zeit_s, (o) => {
      for (const k of felder) delete o[k];
      o.steuerung_stufe = "aktiv";
    });
    await kennungen();
    check("alles belegt, ohne Häkchen: eine alte Stufe „Aktiv“ gilt als „Nur beobachten“", await wirksam() === "beobachten",
      await wirksam());
    await zahlStellen("akku_ladeleistung", 700);
    await zahlStellen("akku_ziel_ladestand", 100);
    await helferStellen(H_LADEN);
    await sleep(20000);
    check("… der Akku-Modus „Laden aus Netz“ ändert die Auswahl nicht", await gewaehlt() === "auto", await gewaehlt());
    await helferStellen(AUTOMATIK);
    await trocken("alles belegt, ohne Häkchen", false); // hier nahm die Datei die Häkchen weg, nicht der Dialog
    await nullAnfragen("alles belegt, ohne Häkchen");

    if (H.netzHaken) {
      r = await dialog("wr_steuern", H.haken(true, false));
      check("Häkchen ohne „Netzladen erlaubt“ gespeichert", r.type === "create_entry", `${r.type} ${J(r.errors)}`);
      await bis(async () => (await kennungen()).steuerung, 30000);
      check("aus der Stufe „Aktiv“ wird „Nur beobachten“",
        await bis(() => optionen().steuerung_stufe === "beobachten", 30000), optionen().steuerung_stufe);
      await frei("ohne „Netzladen erlaubt“");
      check("… nur die beiden Sperren erlaubt", await erlaubt() === J([null, null, true, true]), J((await lage())?.erlaubt));
      const ab = Date.now(), y = [await versuch(() => waehlen(LADEN)), await versuch(() => waehlen(ENTLADEN))];
      check("… Laden und Entladen abgelehnt, mit Grund", y.every((x) => /wr_steuern_abgelehnt/.test(grund(x))),
        J(y.map(grund)));
      await nichtsSeit(ab, "ohne „Netzladen erlaubt“", 5000);
    }
    r = await dialog("wr_steuern", H.haken(true));
    check("alle Häkchen gespeichert", r.type === "create_entry", `${r.type} ${J(r.errors)}`);
    await bis(async () => (await kennungen()).steuerung, 30000);
    check("Stufe der Akku-Steuerung: „Nur beobachten“", await bis(() => optionen().steuerung_stufe === "beobachten", 30000),
      optionen().steuerung_stufe);
    await frei("alle Häkchen, alles belegt");
    const max = [(await zustand(E.netz_laden)).attributes.max, (await zustand(E.netz_entladen)).attributes.max];
    check("Höchstleistung aus dem Beleg: Laden 1500 W (3000 W folgte er nicht), Entladen 500 W", J(max) === J([1500, 500]),
      J(max));
    r = await dialog("wr_steuern");
    check("… sie steht auch im Dialog, und es fehlt nichts mehr", /1500/.test(r.description_placeholders?.hoechstens) &&
      /500/.test(r.description_placeholders?.hoechstens) && !/Gerätetest/.test(r.description_placeholders?.fehlt),
      J(r.description_placeholders));
    let ab = Date.now();
    for (const [was, tun] of [["2000 W laden", () => leistung("laden", 2000)],
      ["1000 W entladen", () => leistung("entladen", 1000)], ["PV-Ladegrenze", () => waehlen("pv_charge_limit")]]) {
      const x = await versuch(tun);
      check(`${was}: abgelehnt`, x, grund(x));
    }
    await nichtsSeit(ab, "nichts Erlaubtes gewählt", 3000);

    // Vom Laden direkt auf eine Sperre: Der Gerätetest zeigte, dass sie sofort wirkt
    if (await laden(500)) {
      const { ab: ab2, x } = await vonHand(KEIN_ENTLADEN);
      const s = x ? null : await kommt(H.satz.entladen_sperren, ab2);
      check("Laden → Entladen sperren: direkt, ohne Pause und ohne Beenden davor", s && (await saetze(ab2))[0].von === s.von,
        x ? grund(x) : kurz(await saetze(ab2)));
    }
    await auto("Entladen gleich nach dem Laden gesperrt"); // der Sollwert könnte noch stehen: das volle Beenden

    // Häkchen heraus, während die Akku-Steuerung lädt
    await aktivStellen();
    await zahlStellen("akku_ladeleistung", 500);
    ab = Date.now();
    await helferStellen(H_LADEN);
    check("Akku-Modus „Laden aus Netz“: 500 W kommen an", await kommt(H.satz.laden(500), ab, 60000), kurz(await saetze(ab)));
    await ruhe();
    ab = Date.now();
    r = await dialog("wr_steuern", H.haken(false));
    check("Häkchen mitten im Laden heraus: gespeichert", r.type === "create_entry", `${r.type} ${J(r.errors)}`);
    // Vor dem Neuladen schreibt 2.0 das Beenden, beim SMA rund 7 s lang. HA 2024.11 zeigt den Eintrag so lange als geladen
    check("… das Beenden kommt an", await kommt(H.satz.beenden, ab), kurz(await saetze(ab)));
    const heraus = (await saetze()).at(-1).bis + 1;
    check("… 2.0 ist neu geladen, ohne Sensor zum Steuern", await bis(async () => !(await kennungen()).steuerung, 30000),
      E.steuerung);
    await geladen();
    await zuletztBeendet("Häkchen heraus");
    check("… aus der Stufe „Aktiv“ wird „Nur beobachten“",
      await bis(() => optionen().steuerung_stufe === "beobachten", 30000), optionen().steuerung_stufe);
    await kennungen();
    await frischeProbe();
    await nichtsSeit(heraus, "Häkchen heraus, der Akku-Modus steht noch auf „Laden aus Netz“", 30000);
    await helferStellen(AUTOMATIK);
    await trocken("Häkchen wieder heraus");
    await nichtsSeit(heraus, "Häkchen wieder heraus");
    await loeschen();
  }

  // ---- von Hand ----
  async function hand() {
    await einrichten({ ergebnisse: { teil: 2, nach_sollwert: H.mit_pause } });
    const start = Date.now();
    if (!await laden(500)) return;
    const vor = await saetze(start);
    check("nach dem Start steht davor nur, was dort stehen darf", vor.slice(0, -1).every((s) =>
      H.davor.some((d) => gleich(s.satz, d))), kurz(vor));
    let l = await bis(async () => { const y = await lage(); return y?.letztes_schreiben && y.register ? y : null; }, 60000);
    check("Sensor: steuert, Laden, 500 W, mit dem letzten Schreiben", l?.zustand === "steuert" && l.modus === LADEN &&
      l.leistung_w === 500, J(await lage()));
    check("Auswahl und Zahl zeigen den Befehl", await gewaehlt() === LADEN &&
      Number((await zustand(E.netz_laden)).state) === 500, `${await gewaehlt()} ${(await zustand(E.netz_laden)).state}`);
    await ruhe(); // beide Enden zwischen zwei Sätzen, sonst fehlt einem angeschnittenen ein Register
    const abLauf = Date.now();
    await sleep(2.6 * H.takt_ms);
    await ruhe();
    const lauf = (await saetze(start)).filter((s) => gleich(s.satz, H.satz.laden(500)));
    const abstaende = lauf.slice(1).map((s, i) => s.von - lauf[i].von);
    check(`2.0 schreibt den Befehl immer wieder, alle ${H.takt_ms / 1000} s`, abstaende.length >= 2 &&
      abstaende.every((a) => a > H.takt_ms - 8000 && a < H.takt_ms + 12000), J(abstaende));
    check("… und nur ihn", (await saetze(abLauf)).every((s) => gleich(s.satz, H.satz.laden(500))),
      kurz(await saetze(abLauf)));
    check("… der Akku lädt mit 500 W", (await nb.ruf("zustand")).akku_w === -500, (await nb.ruf("zustand")).akku_w);

    for (const w of [1500, 800]) {
      await ruhe();
      const ab = Date.now();
      const x = await versuch(() => leistung("laden", w));
      const s = x ? null : await kommt(w === 800 ? H.satz.laden_gesenkt(w) : H.satz.laden(w), ab);
      check(`Leistung im Laufen auf ${w} W: gleich geschrieben`, s, x ? grund(x) : kurz(await saetze(ab)));
    }
    let x = await versuch(() => leistung("laden", 50));
    check("50 W: abgelehnt, 800 W laufen weiter", x && Number((await zustand(E.netz_laden)).state) === 800, grund(x));
    for (const k of ["geraetetest_start", "geraetetest_teil2"]) {
      x = await versuch(() => druecken(E[k]));
      check(`Gerätetest (${k}) während des Steuerns abgelehnt`, x && /steuer/i.test(grund(x)) &&
        (await zustand(E.geraetetest)).state !== "laeuft", grund(x));
    }
    x = await versuch(() => druecken(E.probe_knopf));
    check("Knopf „Lese-Probe starten“ während des Steuerns abgelehnt, mit Grund", x && /steuer/i.test(grund(x)), grund(x));
    const d = await diagnose();
    check("Diagnose ohne Adresse und ohne Kennzahl der Anlage",
      !d.includes(ADR) && !d.includes(String(optionen().wr_anlage)));

    // Laden → Entladen: Das Laden endet sofort, entladen wird erst mit einer neuen Leistung
    let { ab, x: y } = await vonHand(ENTLADEN);
    let s = y ? null : await kommt(H.satz.beenden, ab);
    check("Laden → Entladen: erst das Beenden, kein Entladen ohne Leistung", s && (await saetze(ab)).length === 1,
      y ? grund(y) : kurz(await saetze(ab)));
    ab = Date.now();
    y = await versuch(() => leistung("entladen", 500));
    s = y ? null : await kommt(H.satz.entladen(500), ab);
    check("… mit 500 W: Entladen kommt an", s && (await nb.ruf("zustand")).akku_w === 500,
      y ? grund(y) : `${(await nb.ruf("zustand")).akku_w} ${kurz(await saetze(ab))}`);

    // Entladen → Entladen sperren: Ein alter Sollwert könnte noch gelten, darum die Pause
    ({ ab, x: y } = await vonHand(KEIN_ENTLADEN));
    s = y ? null : await kommt(H.satz.beenden, ab);
    check("Entladen → Entladen sperren: erst das Beenden", s, y ? grund(y) : kurz(await saetze(ab)));
    check("… Sensor „wartet“", await lageIst("wartet", 15000), J(await lage()));
    const sperre = await kommt(H.satz.entladen_sperren, ab, H.pause_ms + 60000);
    check(`… nach der Pause (${H.pause_ms / 1000} s) die Sperre, dazwischen nichts`, s && sperre &&
      sperre.von - s.bis >= H.pause_ms - 4000 && (await saetze(ab)).findIndex((z) => z.von === sperre.von) === 1,
      s && sperre ? `${sperre.von - s.bis} ms` : kurz(await saetze(ab)));
    ({ ab, x: y } = await vonHand(KEIN_LADEN));
    check("Entladen sperren → Laden sperren: direkt", !y && await kommt(H.satz.laden_sperren, ab) &&
      gleich((await saetze(ab))[0].satz, H.satz.laden_sperren), y ? grund(y) : kurz(await saetze(ab)));
    check("… der Akku lädt nicht", (await nb.ruf("zustand")).akku_w === 0, (await nb.ruf("zustand")).akku_w);
    ab = await auto("Laden gesperrt", H.satz.beenden_nach_sperre);
    await sleep(H.takt_ms + 15000);
    check("… genau einmal, danach nichts mehr", (await saetze(ab)).length === 1, kurz(await saetze(ab)));
    await frei("nach „auto“");

    // Keine Leistung: Ende von selbst, „bis Automatik“. Solange der Akku-Modus nicht verfügbar ist, löst sich die Sperre
    // nicht. Gibt es ihn gar nicht, zählt nur die Auswahl
    const h = await zustand(MODUS);
    await zustandSetzen(MODUS, "unavailable", h.attributes);
    ({ ab, x: y } = await vonHand(LADEN));
    check("Laden gewählt, ohne Leistung: angenommen", !y, grund(y));
    await gesperrt("60 s keine Leistung", "bis_automatik", "keine_leistung", 110000);
    x = await versuch(() => waehlen(LADEN));
    check("… ein neuer Befehl abgelehnt", /wr_steuern_abgelehnt/.test(grund(x)), grund(x));
    await sleep(H.pause_ms + 80000);
    l = await lage();
    check("… Akku-Modus nicht verfügbar: bleibt gesperrt, auch nach der Pause", l?.zustand === "gesperrt", J(l));
    await ha.callWS({ type: "input_select/delete", input_select_id: MODUS.split(".")[1] });
    await frei("Akku-Modus gelöscht, die Sperre löst sich von selbst", 80000);
    await helferAnlegen();
    await nichtsSeit(ab, "Laden ohne Leistung");

    // Knopf „sofort beenden“, danach ein Gerätetest: 2.0 rechnet seine Zeiten neu, die Sperre bleibt
    if (await laden(500)) {
      await ruhe();
      ab = Date.now();
      await druecken(E.steuerung_beenden);
      check("Knopf „sofort beenden“: das Beenden kommt an", await kommt(H.satz.beenden, ab), kurz(await saetze(ab)));
      await gesperrt("Knopf „sofort beenden“", "bis_freigabe", "knopf");
      check("neue Lese-Probe während der Sperre", await neueProbe());
      // Der Kostal steht nach dem Beenden noch bis zum Ende der Wartezeit, so lange lehnt der Gerätetest ab
      x = await bis(async () => (await versuch(() => druecken(E.geraetetest_start)) ? null : "läuft"), 150000);
      check("Gerätetest während der Sperre gestartet", x === "läuft", J((await zustand(E.geraetetest))?.state));
      x = await versuch(() => waehlen(KEIN_LADEN));
      check("… solange er läuft, nimmt 2.0 keinen Befehl an", /wr_steuern_abgelehnt/.test(grund(x)), grund(x));
      await druecken(E.geraetetest_stopp);
      await bis(async () => (await zustand(E.geraetetest)).state !== "laeuft", 60000);
      await sleep(5000);
      await gesperrt("nach dem Gerätetest", "bis_freigabe", "knopf");
      await druecken(E.steuerung_freigeben);
      await frei("Knopf „wieder freigeben“");
    }
    await druecken(E.steuerung_beenden);
    await gesperrt("„sofort beenden“, obwohl nichts läuft", "bis_freigabe", "knopf");
    check("die Sperre ist gespeichert", await bis(gespeicherteSperre, 15000), J(lesen(SPERREN)?.data));
    await loeschen();
  }

  // ---- über die Akku-Steuerung: Neuladen, Neustart, hartes Ende ----
  async function wiederAuf(was, ab) {
    const s = await kommt(H.satz.laden(1500), ab, 540000);
    const seither = await saetze(ab);
    check(`${was}: die Akku-Steuerung nimmt das Laden von selbst wieder auf`, s,
      s ? `nach ${Math.round((s.von - ab) / 1000)} s` : `${kurz(seither)} ${await helfer()} ${J(await lage())}`);
    const davor = seither.filter((z) => !s || z.von < s.von);
    check(`${was}: bis dahin steht nichts anderes da`, davor.every((z) => H.davor.some((d) => gleich(z.satz, d))),
      kurz(davor));
    check(`${was}: Akku-Modus steht auf „Laden aus Netz“`, await helfer() === H_LADEN, await helfer());
  }
  async function neustarts() {
    await einrichten({ ergebnisse: { teil: 2, nach_sollwert: H.mit_pause } });
    await aktivStellen();
    await zahlStellen("akku_ladeleistung", 1500);
    await zahlStellen("akku_ziel_ladestand", 100);
    let ab = Date.now();
    await helferStellen(H_LADEN);
    if (!check("Akku-Modus „Laden aus Netz“: 1500 W kommen an", await kommt(H.satz.laden(1500), ab, 60000),
      kurz(await saetze(ab)))) return;
    await sleep(130000); // die Prüfung greift erst ein, wenn der Akku-Modus 2 Minuten steht

    await ruhe();
    await neuladen();
    ab = Date.now();
    let s = await zuletztBeendet("Neuladen mitten im Laden");
    check("… geschrieben, bevor das Neuladen fertig war", s?.bis <= ab, `${ab - s?.bis} ms davor`);
    await geladen();
    await wiederAuf("Neuladen", ab);

    await ruhe();
    ha.close();
    const anfang = Date.now();
    execFileSync("docker", ["stop", "-t", "60", CONTAINER]);
    ab = Date.now();
    s = await zuletztBeendet("Home Assistant beendet mitten im Laden");
    check("… während des Beendens geschrieben", s?.von >= anfang && s.bis <= ab, `${s?.von - anfang} ms danach`);
    await starten();
    await wiederAuf("Neustart", ab);

    // Der Akku-Modus steht nach einem harten Ende so da, wie Home Assistant ihn zuletzt sicherte: beim Beenden eben
    await sleep(5000);
    hartBeenden();
    ab = Date.now();
    s = (await saetze()).at(-1);
    check("hartes Ende: es blieb keine Zeit zum Beenden", s && s.satz.some(([, w]) => Math.abs(w) === 1500), kurz([s]));
    await starten();
    await wiederAuf("hartes Ende", ab);

    await ruhe();
    ab = Date.now();
    await helferStellen(AUTOMATIK);
    check("Akku-Modus „Automatik“: das Beenden kommt an", await kommt(H.satz.beenden, ab), kurz(await saetze(ab)));
    await frei("Akku-Modus „Automatik“");

    // Dasselbe mit den übrigen Befehlen, von Hand: Beide Male bleibt nichts stehen, und von selbst beginnt nichts wieder
    const r = await stufe("beobachten");
    check("Akku-Steuerung wieder „Nur beobachten“", r.type === "create_entry", `${r.type} ${J(r.errors || {})}`);
    for (const [was, modus, w, satz, offen] of [["Entladen", ENTLADEN, 500, H.satz.entladen(500), H.satz.beenden],
      ["Entladen sperren", KEIN_ENTLADEN, 0, H.satz.entladen_sperren, H.satz.beenden_nach_sperre],
      ["Laden sperren", KEIN_LADEN, 0, H.satz.laden_sperren, H.satz.beenden_nach_sperre]]) {
      for (const wie of ["Neuladen", "Neustart"]) {
        const { ab: ab2, x } = await vonHand(modus, w); // der Kostal wartet nach jedem Start die Pause vor einer Sperre ab
        check(`von Hand ${was}: kommt am Nachbau an`, !x && await kommt(satz, ab2, H.pause_ms + 60000),
          x ? grund(x) : kurz(await saetze(ab2)));
        await ruhe();
        if (wie === "Neuladen") await neuladen();
        else { ha.close(); execFileSync("docker", ["stop", "-t", "60", CONTAINER]); }
        ab = Date.now();
        await zuletztBeendet(`${wie} mitten in „${was}“`, offen);
        if (wie === "Neuladen") await geladen(); else await starten();
        await frei(`${wie} mitten in „${was}“`);
        check("… Auswahl „auto“", await gewaehlt() === "auto", await gewaehlt());
        await nichtsSeit(ab, `${wie} mitten in „${was}“, danach`, H.takt_ms + 5000);
      }
    }
    await loeschen();
  }

  // ---- hartes Ende von Hand, Knöpfe, Steuerung weg, zweites Programm ----
  async function stoerungen() {
    // Lange Wartezeit bzw. langer Rückfall: Nach dem harten Ende gilt der Befehl noch, wenn Home Assistant wieder da ist
    await einrichten({ ergebnisse: { teil: 2, nach_sollwert: H.mit_pause }, zeit_s: 300 });
    if (!await laden(1500)) return;
    await sleep(15000); // so lange braucht Home Assistant, bis alles in seinen Dateien steht
    hartBeenden();
    let ab = Date.now();
    await starten();
    await frei("hartes Ende, von Hand geladen");
    check("… Auswahl „auto“, 2.0 weiß nichts mehr vom Befehl", await gewaehlt() === "auto", await gewaehlt());
    await nichtsSeit(ab, "… von selbst");
    check("… am Nachbau läuft er noch", (await nb.ruf("zustand")).akku_w === -1500, (await nb.ruf("zustand")).akku_w);
    const knopf = Date.now();
    let r = await alsBenutzer(E.steuerung_beenden);
    check("„sofort beenden“ darf jeder Benutzer", r.ok, `${r.status}`);
    check("… es beendet auch, was vor dem Start noch von 2.0 lief", await kommt(H.satz.beenden, knopf),
      `${vorSekunden(ab)} nach dem harten Ende ${kurz(await saetze(ab))}`);
    await gesperrt("„sofort beenden“", "bis_freigabe", "knopf");
    check("die Sperre ist gespeichert", await bis(() => /bis_freigabe/.test(J(gespeicherteSperre())), 15000),
      J(gespeicherteSperre()));

    ab = Date.now();
    await neustart();
    await gesperrt("nach dem Neustart", "bis_freigabe", "knopf", 60000);
    await helferStellen(H_LADEN);
    await helferStellen(AUTOMATIK);
    await waehlen("auto");
    await sleep(3000);
    await gesperrt("Akku-Modus und Auswahl von Hand auf „Automatik“", "bis_freigabe", "knopf");
    await allesAbgelehnt("bis zur Freigabe gesperrt", /wr_steuern_abgelehnt/);
    r = await alsBenutzer(E.steuerung_freigeben);
    await sleep(3000);
    check("„wieder freigeben“ ohne Admin-Rechte: abgelehnt, bleibt gesperrt",
      !r.ok && (await lage())?.zustand === "gesperrt", `${r.status} ${(await lage())?.zustand}`);
    await druecken(E.steuerung_freigeben);
    await frei("„wieder freigeben“ als Admin");
    check("… die gespeicherte Sperre ist weg", await bis(() => !gespeicherteSperre(), 15000), J(gespeicherteSperre()));
    await nichtsSeit(ab, "Neustart, Sperre und Freigabe");

    // Noch einmal, und der Knopf kommt vor der bestandenen Lese-Probe. Sie scheitert hier am unmöglichen Ladestand; die
    // Verbindung steht also, und trotzdem darf 2.0 erst schreiben, wenn es Modell und Belege kennt
    if (await laden(1500)) {
      await sleep(15000);
      hartBeenden();
      ab = Date.now();
      await setzen({ werte: H.unlesbar });
      await starten();
      check("noch ein hartes Ende: Die Lese-Probe besteht nicht, 2.0 darf noch nicht steuern", await bis(async () =>
        (await zustand(E.probe))?.state === "nicht_bestanden" && (await lage())?.zustand === "aus", 90000),
        `${(await zustand(E.probe))?.state} ${J(await lage())}`);
      check("… am Nachbau läuft der Befehl noch", (await nb.ruf("zustand")).akku_w === -1500);
      r = await alsBenutzer(E.steuerung_beenden);
      check("„sofort beenden“ geht schon", r.ok, `${r.status}`);
      await nichtsSeit(ab, "… bis zur Lese-Probe", 20000);
      const lesbar = Date.now();
      await setzen({ werte: H.normal });
      check("… danach kommt das Beenden von selbst an", await kommt(H.satz.beenden, lesbar, 120000),
        `${vorSekunden(ab)} nach dem harten Ende ${kurz(await saetze(ab))}`);
      check("… und nur das", (await saetze(ab)).length === 1, kurz(await saetze(ab)));
      await gesperrt("„sofort beenden“ vor der Lese-Probe", "bis_freigabe", "knopf");
      await druecken(E.steuerung_freigeben);
      await frei("… danach freigegeben");
    }

    // Der Wechselrichter lässt sich nicht mehr steuern
    if (await laden(500)) {
      await ruhe();
      await setzen({ werte: H.weg });
      const weg = Date.now();
      await gesperrt("Steuerung am Wechselrichter abgeschaltet", "bis_automatik", "steuerung_weg", 90000);
      await nichtsSeit(weg + 10000, "Steuerung am Wechselrichter abgeschaltet", 60000);
      await setzen({ werte: H.da });
      check("Steuerung wieder an: Lese-Probe bestanden", await neueProbe());
      await nichtsSeit(weg + 10000, "… von selbst schreibt 2.0 auch jetzt nichts");
      await auto("Steuerung wieder an"); // der alte Befehl könnte noch gelten: Das Beenden holt 2.0 jetzt nach
      await frei("… und die Sperre ist gelöst", 15000);
    }

    // Ein zweites Programm schreibt dazwischen, jede Sekunde
    await setzen({ werte: H.zweites.werte });
    if (await laden(500)) {
      await nb.ruf("zweites_programm", { satz: H.zweites.satz, alle_s: 1 });
      await gesperrt("zweites Programm schreibt dazwischen", "bis_freigabe", "zweites", 300000);
      await sleep(15000);
      const s = await zuletztBeendet("zweites Programm");
      await nichtsSeit(s.bis + 1, "… 2.0 kämpft nicht dagegen an", 45000);
      await nb.ruf("zweites_programm");
      await waehlen("auto");
      await sleep(3000);
      check("… „auto“ löst diese Sperre nicht", (await lage())?.zustand === "gesperrt", J(await lage()));
      await druecken(E.steuerung_freigeben);
      await frei("nach dem zweiten Programm freigegeben");
    }
    await loeschen();
  }

  // ---- Ende von selbst, 5-Minuten-Prüfung, „Alles zurücksetzen“ ----
  /** Bis kurz nach der ``anzahl``-ten 5-Minuten-Prüfung, bei der der Akku-Modus schon über 2 Minuten steht. */
  const nachPruefung = (anzahl) =>
    sleep(Math.ceil((Date.now() + 125000) / 300000) * 300000 + (anzahl - 1) * 300000 + 60000 - Date.now());
  async function selbst() {
    await einrichten({ ergebnisse: { teil: 2, nach_sollwert: H.mit_pause } });
    await aktivStellen();
    await zahlStellen("akku_ladeleistung", 2000);
    await zahlStellen("akku_ziel_ladestand", 60);
    let ab = Date.now();
    await helferStellen(H_LADEN);
    if (!check("Akku-Modus „Laden aus Netz“, 2000 W eingestellt: 1500 W kommen an, mehr zeigte der Gerätetest nicht",
      await kommt(H.satz.laden(1500), ab, 60000), kurz(await saetze(ab)))) return;
    check("… Sensor „steuert“", await lageIst("steuert"), J(await lage()));
    await ruhe();
    ab = Date.now();
    await dienst("byd_hvs", "nachbau_setzen", { werte: { soc: 61 } });
    check("Ziel 60 % erreicht: das Beenden kommt an", await kommt(H.satz.beenden, ab), kurz(await saetze(ab)));
    check("… Akku-Modus „Automatik“, Auswahl „auto“", await bis(async () => await helfer() === AUTOMATIK &&
      await gewaehlt() === "auto", 20000), `${await helfer()} ${await gewaehlt()}`);
    await frei("Ziel erreicht");
    await dienst("byd_hvs", "nachbau_setzen", { werte: { soc: 57 } });

    await zahlStellen("akku_ziel_ladestand", 50);
    await sleep(8000);
    ab = Date.now();
    await helferStellen(H_ENTLADEN);
    check("Akku-Modus „Entladen“: 500 W kommen an, mehr gibt es nicht", await kommt(H.satz.entladen(500), ab, 60000),
      kurz(await saetze(ab)));
    await ruhe();
    ab = Date.now();
    await helferStellen(AUTOMATIK);
    check("Akku-Modus „Automatik“: das Beenden kommt an", await kommt(H.satz.beenden, ab), kurz(await saetze(ab)));
    await sleep(10000);

    // Andere Stufe mitten im Laden. Ziel und Höchstdauer prüft dann niemand mehr: Was die Akku-Steuerung begann, endet
    await zahlStellen("akku_ziel_ladestand", 100);
    for (const [s, name] of [["beobachten", "Nur beobachten"], ["aus", "Aus"]]) {
      ab = Date.now();
      await helferStellen(H_LADEN);
      check(`Akku-Modus „Laden aus Netz“, gleich kommt die Stufe „${name}“`, await kommt(H.satz.laden(1500), ab, 60000),
        kurz(await saetze(ab)));
      await ruhe();
      ab = Date.now();
      const r = await stufe(s);
      check(`Stufe „${name}“ mitten im Laden: das Beenden kommt an`,
        r.type === "create_entry" && await kommt(H.satz.beenden, ab), `${r.type} ${kurz(await saetze(ab))}`);
      check("… Auswahl „auto“, die Akku-Steuerung ist nicht mehr „Aktiv“",
        await gewaehlt() === "auto" && await wirksam() !== "aktiv", `${await gewaehlt()} ${await wirksam()}`);
      await frei(`Stufe „${name}“`);
      const ende = await zuletztBeendet(`Stufe „${name}“`);
      await nichtsSeit(ende.bis + 1, "… der Akku-Modus steht noch auf „Laden aus Netz“", H.takt_ms + 10000);
      await helferStellen(AUTOMATIK);

      // Von Hand gewählt: Das geht die Stufe nichts an. Auf „Aktiv“ endete es nur bei der 5-Minuten-Prüfung
      await aktivStellen();
      const bisPruefung = 300000 - Date.now() % 300000;
      if (bisPruefung < 150000) await sleep(bisPruefung + 10000);
      if (await laden(500)) {
        await ruhe();
        ab = Date.now();
        await stufe(s);
        await sleep(2 * H.takt_ms + 5000);
        await ruhe();
        const seither = await saetze(ab);
        check(`von Hand geladen, dann Stufe „${name}“: läuft weiter`, seither.length >= 2 &&
          seither.every((z) => gleich(z.satz, H.satz.laden(500))) && (await lage())?.zustand === "steuert",
          `${(await lage())?.zustand} ${kurz(seither)}`);
        // Der Akku-Modus tut jetzt nichts. Nur „Automatik“, von einem Menschen gewählt, beendet auch hier jeden Befehl
        await helferStellen(H_LADEN);
        await sleep(H.takt_ms);
        check("… der Akku-Modus „Laden aus Netz“ ändert daran nichts", (await saetze(ab)).every((z) =>
          gleich(z.satz, H.satz.laden(500))) && await gewaehlt() === LADEN, `${await gewaehlt()} ${kurz(await saetze(ab))}`);
        await ruhe();
        ab = Date.now();
        await helferStellen(AUTOMATIK);
        check(`Stufe „${name}“, Akku-Modus auf „Automatik“: das Beenden kommt an`, await kommt(H.satz.beenden, ab),
          kurz(await saetze(ab)));
        await frei("… nichts ist gesperrt");
      }
      await aktivStellen();
    }

    // Der Akku ist dem Wechselrichter voll genug, das Ziel ist aber noch nicht erreicht: 2.0 beendet von selbst
    ab = Date.now();
    await helferStellen(H_LADEN);
    check("noch einmal „Laden aus Netz“", await kommt(H.satz.laden(1500), ab, 60000), kurz(await saetze(ab)));
    await ruhe();
    await setzen({ werte: H.voll });
    ab = Date.now();
    await gesperrt("Akku voll genug", "bis_automatik", "soc_oben", 90000);
    await kommt(H.satz.beenden, ab);
    await zuletztBeendet("Akku voll genug");
    check("… 2.0 stellt den Akku-Modus auf „Automatik“", await bis(async () => await helfer() === AUTOMATIK, 15000),
      await helfer());
    check("… das löst die Sperre nicht gleich", CODE.bis_automatik.test(J((await lage())?.sperre)), J(await lage()));
    check("… und meldet es", await bis(async () => (await meldungen()).some(([, , m]) => /voll genug/.test(m)), 15000),
      J(await meldungen()));

    // Gleich noch einmal gewählt: abgelehnt. Die Akku-Steuerung versucht es fünfmal (2,5 Minuten), keiner davon darf laden,
    // auch nicht, wenn sich die Sperre inzwischen von selbst gelöst hat
    const nochmal = Date.now();
    await helferStellen(H_LADEN);
    check("gleich noch einmal „Laden aus Netz“: 2.0 stellt den Akku-Modus zurück",
      await bis(async () => await helfer() === AUTOMATIK, 60000), await helfer());
    check("… und meldet „Befehl nicht angenommen“ mit dem Grund, obwohl das Ende eben denselben hatte",
      await kamMeldung(nochmal, /Befehl nicht angenommen/, CODE.bis_automatik, /voll genug/), J(await meldungen()));
    await sleep(Math.max(0, nochmal + 210000 - Date.now()));
    await nichtsSeit(nochmal, "während der Sperre noch einmal gewählt");
    check("… dabei bleibt es: niemand sagt, 2.0 versuche es weiter",
      await kamMeldung(nochmal, /Befehl nicht angenommen/), J(await meldungen()));
    const gemeldet = J(await meldungen()), still = Date.now();
    await nachPruefung(2);
    await nichtsSeit(nochmal, "zwei 5-Minuten-Prüfungen später");
    check("… sie warnen nicht: keine neue Meldung", J(await meldungen()) === gemeldet, J(await meldungen()));
    check("… auch nicht im Logbuch", !(await logbuch(still)).some((z) => /ließ sich nicht/.test(z)),
      J((await logbuch(still)).slice(0, 5)));
    await frei("… und die Sperre hat sich von selbst gelöst", 5000);
    check("… Akku-Modus „Automatik“, Auswahl „auto“", await helfer() === AUTOMATIK && await gewaehlt() === "auto",
      `${await helfer()} ${await gewaehlt()}`);
    await setzen({ werte: H.normal });

    // „Alles zurücksetzen“ mitten im Laden
    ab = Date.now();
    await helferStellen(H_LADEN);
    check("wieder „Laden aus Netz“", await kommt(H.satz.laden(1500), ab, 60000), kurz(await saetze(ab)));
    await ruhe();
    ab = Date.now();
    const zurueck = (mehr = {}) => ha.callWS({ type: `${NEU}/zuruecksetzen`, ...mehr });
    await zurueck({ starten: true });
    check("„Alles zurücksetzen“ mitten im Laden: das Beenden kommt an", await kommt(H.satz.beenden, ab),
      kurz(await saetze(ab)));
    const r = await bis(async () => { const z = await zurueck(); return z.phase !== "laeuft" ? z : null; }, 420000);
    check("… fertig, nichts offen", ["fertig", "nachgeholfen"].includes(r?.phase) && !(r.offen || []).length, J(r));
    check("… Akku-Modus „Automatik“, Auswahl „auto“", await helfer() === AUTOMATIK && await gewaehlt() === "auto",
      `${await helfer()} ${await gewaehlt()}`);
    await zuletztBeendet("„Alles zurücksetzen“");
    await frei("… danach löst sich die Sperre von selbst", H.pause_ms + 90000);

    // Eintrag gelöscht, während die Akku-Steuerung lädt
    ab = Date.now();
    await helferStellen(H_LADEN);
    check("noch einmal „Laden aus Netz“", await kommt(H.satz.laden(1500), ab, 60000), kurz(await saetze(ab)));
    await ruhe();
    await loeschen();
    const s = await zuletztBeendet("Eintrag mitten im Laden gelöscht");
    await nichtsSeit(s.bis + 1, "Eintrag gelöscht", H.takt_ms + 15000);
    await helferStellen(AUTOMATIK);
  }

  // ---- Verbindung weg ----
  async function verbindung() {
    await einrichten({ ergebnisse: { teil: 2, nach_sollwert: H.mit_pause } });
    await aktivStellen();
    await zahlStellen("akku_ladeleistung", 1500);
    await zahlStellen("akku_ziel_ladestand", 100);
    let ab = Date.now();
    await helferStellen(H_LADEN);
    if (!check("Akku-Modus „Laden aus Netz“: 1500 W kommen an", await kommt(H.satz.laden(1500), ab, 60000),
      kurz(await saetze(ab)))) return;
    const wiederDa = async (was) => {
      ab = Date.now();
      await setzen({ stumm: false });
      check(`${was}: danach lädt 2.0 weiter`, await kommt(H.satz.laden(1500), ab, 90000), kurz(await saetze(ab)));
      check(`${was}: Sensor wieder „steuert“, Akku-Modus unverändert`,
        await lageIst("steuert") && await helfer() === H_LADEN, `${J(await lage())} ${await helfer()}`);
      check(`${was}: nie etwas anderes geschrieben`, (await saetze(ab)).every((s) => gleich(s.satz, H.satz.laden(1500))),
        kurz(await saetze(ab)));
    };
    await sleep(70000);
    await ruhe();
    await setzen({ stumm: true });
    check("Wechselrichter antwortet nicht: Sensor „gestört“", await lageIst("gestoert", 75000), J(await lage()));
    await wiederDa("kurz weg");
    await sleep(70000);

    await setzen({ stumm: true });
    await sleep(H.neu_ab_ms + 35000);
    check("länger weg als der Rückfall: der Akku lädt nicht mehr nach dem Befehl",
      (await nb.ruf("zustand")).akku_w !== -1500, (await nb.ruf("zustand")).akku_w);
    check("… noch kein Ende", await helfer() === H_LADEN && (await lage())?.zustand === "gestoert", J(await lage()));
    await wiederDa("länger weg");
    await sleep(70000);

    await setzen({ stumm: true });
    const weg = Date.now();
    await gesperrt("über 15 Minuten weg", "bis_automatik", "verbindung", 1200000);
    check("… nicht früher", Date.now() - weg > 840000, vorSekunden(weg));
    check("… 2.0 stellt den Akku-Modus auf „Automatik“", await bis(async () => await helfer() === AUTOMATIK, 15000),
      await helfer());
    ab = Date.now();
    await setzen({ stumm: false });
    await nachPruefung(1);
    await nichtsSeit(ab, "wieder da, auch nach der 5-Minuten-Prüfung");
    await frei("… die Sperre hat sich von selbst gelöst", 60000);
    await loeschen();
  }

  // ---- andere Firmware ----
  async function firmware() {
    await einrichten({ ergebnisse: { teil: 2, nach_sollwert: H.mit_pause } });
    await aktivStellen();
    await zahlStellen("akku_ladeleistung", 1500);
    await zahlStellen("akku_ziel_ladestand", 100);
    const anfragen = async () => (await nb.ruf("zustand")).schreiben;
    /** Wieder die alte Firmware, und Ergebnisse dafür: 2.0 löschte sie eben. */
    const zurueck = async () => {
      await setzen({ werte: H.firmware_alt });
      await mitErgebnissen({ teil: 2, nach_sollwert: H.mit_pause });
      await frei("alte Firmware, neue Ergebnisse");
      check("… die Akku-Steuerung ist wieder „Aktiv“", await bis(async () => await wirksam() === "aktiv", 60000),
        await wirksam());
    };
    const erkannt = async (was, ab) => {
      const p = await bis(async () => { const y = await zustand(E.probe);
        return y?.state === "bestanden" && Date.parse(y.attributes.zeit) > ab - 5000 && !lesen(DATEI)?.data?.[H.typ];
      }, 150000);
      check(`${was}: von selbst eine neue Lese-Probe, die Testergebnisse sind gelöscht`, p,
        J([(await zustand(E.probe))?.state, { ...lesen(DATEI)?.data?.[H.typ]?.rahmen, anlage: undefined }]));
      const l = await bis(async () => { const y = await lage();
        return y?.zustand === "aus" && CODE.test_fehlt.test(J(y.gruende)) ? y : null; }, 30000);
      check("… 2.0 darf nicht mehr steuern: Für diese Firmware fehlt der Gerätetest", l, J(await lage()));
      check("… die Akku-Steuerung beobachtet nur noch", await wirksam() === "beobachten", await wirksam());
      const x = await versuch(() => waehlen(LADEN));
      check("… „Laden“ von Hand abgelehnt, mit Grund", /wr_steuern_abgelehnt/.test(grund(x)), grund(x));
    };

    await nb.ruf("stoppen");
    check("Wechselrichter weg, während nichts läuft: 2.0 merkt es",
      await bis(async () => JSON.parse(await diagnose()).data.wechselrichter.fehler, 90000));
    let ab = Date.now(), vorher = await anfragen();
    await nb.ruf("starten", { werte: H.firmware });
    await erkannt("neue Firmware, nichts läuft", ab);
    check("… bei „Aktiv“ kommt eine Meldung mit dem Grund",
      await kamMeldung(ab, /steuert den \S+ nicht mehr/, CODE.test_fehlt), J(await meldungen()));
    await helferStellen(H_LADEN);
    await sleep(H.takt_ms + 10000);
    await helferStellen(AUTOMATIK);
    check("… auch der Akku-Modus schreibt nichts mehr: keine einzige Schreib-Anfrage", await anfragen() === vorher,
      `${vorher} → ${await anfragen()}`);

    await zurueck();
    ab = Date.now();
    await helferStellen(H_LADEN);
    if (check("Akku-Modus „Laden aus Netz“: 1500 W kommen an", await kommt(H.satz.laden(1500), ab, 60000),
      kurz(await saetze(ab)))) {
      await ruhe();
      await nb.ruf("stoppen");
      check("Wechselrichter mitten im Laden weg: Sensor „gestört“", await lageIst("gestoert", 75000), J(await lage()));
      ab = Date.now();
      await nb.ruf("starten", { werte: H.firmware });
      check("neue Firmware mitten im Laden: das Beenden kommt an", await kommt(H.satz.beenden, ab, 90000),
        kurz(await saetze(ab)));
      await gesperrt("neue Firmware mitten im Laden", "bis_automatik", "freigabe_weg");
      check("… es kommt eine Meldung", await kamMeldung(ab, CODE.freigabe_weg), J(await meldungen()));
      check("… 2.0 stellt den Akku-Modus auf „Automatik“", await bis(async () => await helfer() === AUTOMATIK, 15000),
        await helfer());
      await erkannt("neue Firmware mitten im Laden", ab);
      await sleep(H.takt_ms + 10000);
      const seither = await saetze(ab);
      check("… kein Befehl an die neue Firmware, nur das eine Beenden",
        seither.length === 1 && gleich(seither[0].satz, H.satz.beenden), kurz(seither));
    }

    // Ohne eine Lücke, die 2.0 gesehen hätte: Vor dem ersten Satz eines Befehls sieht es trotzdem nach
    await zurueck();
    vorher = await anfragen();
    await setzen({ werte: H.firmware });
    const { ab: ab2 } = await vonHand(LADEN, 500);
    await gesperrt("neue Firmware, unbemerkt bis zum nächsten Befehl", "bis_automatik", "freigabe_weg");
    await erkannt("neue Firmware beim nächsten Befehl", ab2);
    check("… keine einzige Schreib-Anfrage", await anfragen() === vorher, `${vorher} → ${await anfragen()}`);
    await loeschen();
  }

  // ---- alles zusammen ----
  const ABSCHNITTE = process.env.WAS === "vollladen" ? vollladen({ H, NEU, DATEI, J, dir, ha: () => ha, nb, check, bis, sleep, dienst,
    zustand, dialog, reg, saetze, gleich, kommt, kurz, ruhe, frei, gesperrt, setzen, helfer, helferStellen, zahlStellen, waehlen, leistung,
    versuch, grund, kamMeldung, meldungen, nichtsSeit, einrichten, aktivStellen, loeschen, lage, gewaehlt, lesen, alsBenutzer, neuladen,
    geladen, wiederAuf, neustart, druecken, stufe, wirksam, diagnose }) : [["Dialog und Freigabe", freigabe], ["Knöpfe, Steuerung weg, zweites Programm", stoerungen],
    ["von Hand", hand], ["Verbindung weg", verbindung], ["Ende von selbst, „Alles zurücksetzen“", selbst],
    ["Neuladen, Neustart, hartes Ende", neustarts], ["andere Firmware", firmware]];
  const nummern = auswahl(process.env.TEIL, ABSCHNITTE.length);
  if (!nummern.length) {
    console.error(`TEIL=${process.env.TEIL}: kein Abschnitt (es gibt ${ABSCHNITTE.length})`);
    process.exit(2);
  }
  await verbinden();
  const { version } = await ha.callWS({ type: "get_config" });
  console.log(`HA ${version}, ${H.name}, Abschnitte ${nummern.map((i) => i + 1).join(", ")}`);
  for (const i of nummern) {
    const [name, tun] = ABSCHNITTE[i], beginn = new Date().toISOString();
    console.log(`\n---- ${i + 1} ${name} ----`);
    try { await tun(); } catch (x) {
      check(`Abschnitt ${i + 1} abgebrochen`, false, x.stack || J(x));
      ha.close(); // vielleicht steht der Container gerade; über eine tote Verbindung käme nie eine Antwort
      execFileSync("docker", ["start", CONTAINER]);
      await verbinden();
    }
    const n = await nb.ruf("zustand");
    const falsch = (await saetze()).filter((s) => !H.unbedenklich(s.satz));
    check("über den ganzen Abschnitt: nur erlaubte Register und Leistungen", !falsch.length && H.gesamt(n),
      kurz(falsch.slice(0, 5)));
    const log = execFileSync("sh", ["-c", `docker logs --since ${beginn} ${CONTAINER} 2>&1`],
      { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 }).split("\n");
    const unser = new RegExp(`${NEU}|never retrieved`);
    const fehler = log.filter((z) => /ERROR|Traceback|never retrieved/.test(z) && unser.test(z));
    check("keine Fehler im Protokoll", !fehler.length, fehler.slice(0, 3).join(" | "));
    check(`Protokoll ohne Adresse in ${H.name}-Zeilen`, !log.some((z) => z.includes(H.name) && z.includes(ADR)));
    check("kein Zustand zu groß für den Recorder", !log.some((z) => /exceed maximum db size/.test(z) && z.includes(H.typ)));
  }
  ha.close();
  console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
  process.exit(fail ? 1 : 0);
}
