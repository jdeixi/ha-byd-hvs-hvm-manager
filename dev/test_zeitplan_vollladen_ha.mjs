// Zeitplan und Vollladen zusammen im Wegwerf-HA (Z-051, 1.x B-130): Endet ein Zeitfenster genau zur Prüfzeit des Vollladens,
// darf der Zeitplan ihm das Ziel nicht wegnehmen. Steuerung, Laden & Halten, Zeitplan und Vollladen von 2.0 laufen echt.
//   sh dev/wegwerf_ha.sh <Ordner> start mit-alt ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_zeitplan_vollladen_ha.mjs <Ordner> [Fälle]
// Fälle: voll100, voll90 (Ziel danach wieder 80), naechstes (Zeitfenster beginnt beim Vollladen: setzt einmal aus),
// anschluss (Zeitfenster direkt danach, ohne Vollladen: startet), gewaehlt (von Hand „Laden aus Netz“ nach dem Fenster),
// stufe_aus (Zeitplan beim Vollladen ausgeschaltet), neustart (HA startet beim Vollladen neu), echt (der Zeitplan startet
// das Fenster selbst, 17 min), vorschau (Z-081 / 1.x 1.70.1: der Wächter lud vor 7 Tagen, voll 3 h nach dem Start → das
// Zeitfenster über der Prüfzeit setzt aus; ohne Merker des Wächters startet es, je etwa 2 min), sperre (B-156 / 1.x 1.71.1:
// nach einem Fehlversuch gestern startet das Zeitfenster; mit n = 1 und nach genau 3 Tagen setzt es aus, und zur echten
// Prüfzeit startet der Wächter, etwa 25 min). Außer bei „echt“ stellt der Test das laufende Zeitfenster über den Merker her, so wie der
// Zeitplan ihn schreibt. Alle Fälle etwa 80 Minuten; „neustart“ startet den Container neu (HA_CONTAINER).
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CONTAINER = process.env.HA_CONTAINER || "zwei-null-ha";
const NEU = "byd_hvs_manager";
const [dir, ...wahl] = process.argv.slice(2);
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
const svc = (domain, service, service_data = {}) => ha.callWS({ type: "call_service", domain, service, service_data });
const zustand = async (id) => (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id === id);
const nachbau = (d) => svc("fronius_modbus", "nachbau_setzen", d);
const vorlage = async (t) => (await (await ha.fetchWithAuth("/api/template", { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ template: t }) })).text()).trim();

for (const alt of await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_logger" }))
  if (!alt.disabled_by) await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
const eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);

const RES = "number.nachbau_wr_notstromreserve";
const E = { stufe: "input_select.akku_zeitplan", plan: "input_text.akku_zeitplan_zeiten", merker: "input_text.akku_zeitplan_merker",
  halten: "input_boolean.akku_laden_halten", bis: "input_datetime.akku_halten_bis", vorher: "input_number.akku_halten_reserve_vorher",
  modus: "input_select.akku_modus", ziel: "input_number.akku_ziel_ladestand", voll: "input_select.akku_vollladen",
  eingriff: "input_boolean.akku_vollladen_eingriff", vm: "input_text.akku_vollladen_merker", res: RES };
const VW = "input_text.akku_vollladen_werte", VL = "input_datetime.akku_zuletzt_voll", VS = "input_datetime.akku_vollladen_aussetzen";
const STUFEN = ["Aus", "Nur beobachten", "Aktiv"];
for (const [dom, cfg] of [  // wie fronius-gen24/akku_steuerung_helfer.yaml von 1.x
  ["input_select", { name: "akku_modus", options: ["Automatik", "Laden aus Netz", "Entladen"] }],
  ["input_number", { name: "akku_ladeleistung", min: 500, max: 12800, step: 100, unit_of_measurement: "W" }],
  ["input_number", { name: "akku_ziel_ladestand", min: 10, max: 100, step: 5, unit_of_measurement: "%" }],
  ["input_number", { name: "akku_hochstdauer", min: 0.5, max: 12, step: 0.5, unit_of_measurement: "h" }],
  ["input_datetime", { name: "akku_steuerung_ende", has_date: true, has_time: true }],
  ["input_datetime", { name: "akku_handbetrieb_bis", has_date: true, has_time: true }],
  ["input_boolean", { name: "akku_laden_halten" }], ["input_boolean", { name: "akku_halten_sperre_eingriff" }],
  ["input_boolean", { name: "akku_bremse_eingriff" }],
  ["input_number", { name: "akku_halten_reserve_vorher", min: 0, max: 100, step: 1, mode: "box" }],
  ["input_datetime", { name: "akku_halten_bis", has_date: true, has_time: true }],
  ["input_select", { name: "akku_zeitplan", options: STUFEN }],
  ["input_text", { name: "akku_zeitplan_zeiten", max: 255 }], ["input_text", { name: "akku_zeitplan_merker", max: 120 }],
  ["input_select", { name: "akku_vollladen", options: ["Aus", "Nur erinnern", "Aktiv"] }],
  ["input_number", { name: "akku_vollladen_tage", min: 1, max: 60, step: 1, mode: "box" }],  // wie 1.x ab 1.70.0 (B-155: ab 1 Tag)
  ["input_datetime", { name: "akku_zuletzt_voll", has_date: true, has_time: true }],
  ["input_boolean", { name: "akku_vollladen_eingriff" }], ["input_text", { name: "akku_vollladen_merker", max: 200 }],
  ["input_datetime", { name: "akku_vollladen_aussetzen", has_date: true, has_time: true }],
  ["input_text", { name: "akku_vollladen_werte", max: 255 }],
]) if (!(await zustand(`${dom}.${cfg.name}`))) await ha.callWS({ type: `${dom}/create`, ...cfg });
await sleep(1500);

const lage = async () => { const S = Object.fromEntries((await ha.callWS({ type: "get_states" })).map((x) => [x.entity_id, x.state]));
  return Object.fromEntries(Object.entries(E).map(([k, e]) => [k, S[e]])); };
const bis = async (fn, sek) => { const t0 = Date.now(); while (Date.now() - t0 < sek * 1000) { if (fn(await lage())) return Math.round((Date.now() - t0) / 1000); await sleep(500); } return -1; };
const zeig = async () => { const s = await lage(); return `Ziel ${+s.ziel}, ${s.modus}, Halten ${s.halten}, Vollladen ${s.eingriff}, Merker ${s.merker}`; };
const waehle = (e, option) => svc("input_select", "select_option", { entity_id: e, option });
const zahl = (e, value) => svc("input_number", "set_value", { entity_id: e, value });
const text = (e, value) => svc("input_text", "set_value", { entity_id: e, value });
const zeit = (e, ms) => svc("input_datetime", "set_datetime", { entity_id: e, timestamp: Math.round(ms / 1000) });
const schalte = (e, an) => svc("input_boolean", an ? "turn_on" : "turn_off", { entity_id: e });
const MIN = 60e3, TAG = 864e5;
const bisUhr = async (t) => { while (Date.now() < t) await sleep(Math.min(1000, Math.max(50, t - Date.now()))); };
const hm = (ms) => vorlage(`{{ (${Math.round(ms / 1000)} | as_datetime | as_local).strftime('%H:%M') }}`);
const logbuch = async (ms) => (await ha.callWS({ type: "logbook/get_events", start_time: new Date(ms).toISOString() }))
  .filter((e) => e.name === "Akku Zeitplan").map((e) => (e.message || "").replace(/\s+/g, " "));

async function optionen(schritt, eingabe) {
  let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: schritt });
  return ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, eingabe);
}
const steuerung = (stufe) => optionen("steuerung", { steuerung_stufe: stufe, steuerung_ziel: "mobile_app_testhandy",
  wechselrichter: { st_steuermodus: "select.nachbau_wr_speicher_steuermodus", st_netz_laden: "number.nachbau_wr_netz_ladeleistung",
    st_netz_entladen: "number.nachbau_wr_netz_entladeleistung", st_soc: "sensor.nachbau_wr_ladestand" }, helfer: {},
  erweitert: { st_opt_auto: "auto", st_opt_laden: "charge_from_grid", st_opt_entladen: "discharge_to_grid", st_opt_sperren: "block_discharging" } });
const halten = (stufe) => optionen("laden_halten", { halten_stufe: stufe, entitaeten: { lh_reserve: RES }, notstrom: {},
  erweitert: { lh_netzladen: true, lh_sperre: false, lh_max_tage: 3, lh_reserve_max: 95, lh_vorzeichen: "discharge" }, ladesperre: { ladesperre_stufe: "aus" } });
const zeitplan = (stufe) => optionen("zeitplan", { zeitplan_stufe: stufe, entitaeten: {} });
const vollladen = (stufe) => optionen("vollladen", { vollladen_stufe: stufe, entitaeten: {}, einstellungen: { vl_pruefzeit: "01:00:00",
  vl_ladeleistung: 1500, vl_hoechstdauer: 10, vl_end_spannung: 3.45, vl_endleistung: 500, vl_abbruch: 3.7, vl_neuer_versuch: 3, vl_ankuendigen: 0,
  vl_voll_soc: 99.5, vl_kapazitaet: 12.8 } });

let reserve0;  // Notstromreserve vor dem ersten Fall
async function ruhe() {
  for (const e of [E.stufe, E.voll]) await waehle(e, "Aus");
  await text(E.plan, ""); await text(E.merker, "");
  await schalte(E.halten, false); await waehle(E.modus, "Automatik");
  if (reserve0 !== undefined) await bis((s) => +s.res === reserve0 && +s.vorher < 5, 90);
  await schalte(E.eingriff, false); await text(E.vm, ""); await text(VW, "");
  await zahl(E.ziel, 80); await zahl("input_number.akku_ladeleistung", 2000); await zahl("input_number.akku_hochstdauer", 6);
  await zahl("input_number.akku_vollladen_tage", 14); await zeit(VS, Date.now() - 30 * TAG); await zeit(VL, Date.now() - TAG);
  await nachbau({ fehler: false, weg: false, soc: 60 });
  await sleep(2000);
}

const faellig = async (ende) => { await zeit(VL, Date.now() - 30 * TAG); await text(VW, J({ u: await hm(ende) })); await waehle(E.voll, "Aktiv"); };
// Laufendes Zeitfenster mit Ziel g, endet in gut 5 min. laedt: lädt bis zum Ende, sonst hält es nur noch. weitere(ende) → zusätzliche Zeitfenster
async function fenster(g, { laedt = false, voll = true, weitere = async () => "" } = {}) {
  await ruhe();
  const ende = Math.ceil((Date.now() + 330e3) / MIN) * MIN, von = ende - 60 * MIN;
  if (voll) await faellig(ende);
  await text(E.plan, `${await hm(von)}-${await hm(ende)} ${g} 1234567${await weitere(ende)}`);
  await zahl(E.ziel, g); await zeit(E.bis, ende); await schalte(E.halten, true);
  await bis((s) => s.modus === "Laden aus Netz", 45);
  if (!laedt) { await waehle(E.modus, "Automatik"); await bis((s) => +s.res > 50, 60); }
  await text(E.merker, J({ t: von / 1000, e: ende / 1000, s: "an", z: 80, g })); await waehle(E.stufe, "Aktiv");
  await sleep(65e3);
  const s = await lage();
  check(`Aufbau: Zeitfenster läuft und ${laedt ? "lädt" : "hält nur noch"}`, s.halten === "on" && /"an"/.test(s.merker) && +s.ziel === g
    && s.modus === (laedt ? "Laden aus Netz" : "Automatik") && Date.now() < ende - 20e3, await zeig());
  return ende;
}
async function vollStartet(w, ende) {
  await bisUhr(ende);
  const t = await bis((s) => s.eingriff === "on" && s.modus === "Laden aus Netz" && +s.ziel === 100, 55);
  check(`${w}: Laden & Halten endet, das Vollladen startet mit Ziel 100`, t >= 0 && (await lage()).halten === "off", `${t} s · ${await zeig()}`);
}
async function laedtWeiter(w, ende, min = 3) {
  await bisUhr(ende + min * MIN + 8e3);
  let s = await lage();
  check(`${w}: ${min} min später lädt es weiter, Ziel 100`, s.modus === "Laden aus Netz" && +s.ziel === 100, await zeig());
  await nachbau({ soc: 85 }); await sleep(20e3);
  s = await lage();
  check(`${w}: auch bei 85 % Ladestand`, s.modus === "Laden aus Netz" && +s.ziel === 100, await zeig());
}
async function fertig(w) {
  await nachbau({ soc: 100 });
  const a = await bis((s) => s.modus === "Automatik" && s.eingriff === "off", 240);
  const b = await bis((s) => +s.ziel === 80 && !/"an"/.test(s.merker), 170);
  check(`${w}: bei 100 % endet das Vollladen, danach steht das Ziel wieder auf 80`, a >= 0 && b >= 0, `${a} + ${b} s · ${await zeig()}`);
  await sleep(65e3);
  check(`${w}: und bleibt dort`, +(await lage()).ziel === 80, await zeig());
}

const F = {
  async voll100() { const w = "Ziel 100", t0 = Date.now(), e = await fenster(100); await vollStartet(w, e); await laedtWeiter(w, e); await fertig(w);
    const L = await logbuch(t0); check(`${w}: Logbuch nur „beendet · Ziel wieder 80 %“`, J(L) === J(["beendet · Ziel wieder 80 %"]), J(L)); },
  async voll90() { const w = "Ziel 90", e = await fenster(90); await vollStartet(w, e); await laedtWeiter(w, e, 2); await fertig(w); },
  async naechstes() {
    const w = "Nächstes Zeitfenster beim Vollladen", t0 = Date.now();
    const e = await fenster(100, { weitere: async (x) => `; ${await hm(x + 2 * MIN)}-${await hm(x + 90 * MIN)} 60 1234567` });
    await vollStartet(w, e); await laedtWeiter(w, e, 4);
    const L = (await logbuch(t0)).filter((x) => x.startsWith("setzt aus"));
    check(`${w}: setzt genau einmal aus`, J(L) === J(["setzt aus: Akku-Modus ist „Laden aus Netz“"]), J(L));
    const m = JSON.parse((await lage()).merker);
    check(`${w}: Merker „an“ mit Grund, altes Ziel gemerkt`, m.s === "an" && m.w === "modus" && m.z === 80 && m.g === 100 && m.t === (e + 2 * MIN) / 1000, J(m));
    await fertig(w); await sleep(65e3);
    const s = await lage(), n = JSON.parse(s.merker);
    check(`${w}: startet auch danach nicht, Merker „aus“`, s.halten === "off" && +s.ziel === 80 && n.s === "aus" && n.w === "modus", await zeig());
  },
  async anschluss() {
    const w = "Zeitfenster direkt danach, ohne Vollladen";
    const e = await fenster(90, { laedt: true, voll: false, weitere: async (x) => `; ${await hm(x)}-${await hm(x + 60 * MIN)} 70 1234567` });
    await bisUhr(e + 3e3);
    const t = await bis((s) => s.halten === "on" && +s.ziel === 70, 200), m = JSON.parse((await lage()).merker);
    check(`${w}: startet und merkt sich 80 als altes Ziel`, t >= 0 && m.s === "an" && m.z === 80 && !m.w, `${t + 3} s nach dem Ende · ${await zeig()}`);
    await sleep(15e3); await schalte(E.halten, false);
    const b = await bis((s) => +s.ziel === 80 && /"fertig"/.test(s.merker), 170);
    check(`${w}: von Hand beendet, Ziel wieder 80`, b >= 0, `${b} s · ${await zeig()}`);
  },
  async gewaehlt() {
    const w = "Nach dem Fenster von Hand „Laden aus Netz“", e = await fenster(90, { voll: false });
    await bisUhr(e + 2e3); await bis((s) => s.halten === "off", 30); await waehle(E.modus, "Laden aus Netz"); await bisUhr(e + 130e3);
    const s = await lage();
    check(`${w}: das Ziel bleibt beim Laden auf 90`, +s.ziel === 90 && s.modus === "Laden aus Netz", await zeig());
    await waehle(E.modus, "Automatik");
    const b = await bis((x) => +x.ziel === 80, 130);
    check(`${w}: auf „Automatik“ nach mindestens 30 s wieder 80`, b >= 28, `${b} s · ${await zeig()}`);
  },
  async stufe_aus() {
    const w = "Zeitplan beim Vollladen ausgeschaltet", e = await fenster(100);
    await vollStartet(w, e); await waehle(E.stufe, "Aus"); await laedtWeiter(w, e, 2); await fertig(w);
  },
  async neustart() {
    const w = "Neustart beim Vollladen", e = await fenster(100);
    await vollStartet(w, e); await sleep(10e3); ha.close();
    execFileSync("docker", ["restart", "-t", "30", CONTAINER]);
    await verbinden(); await sleep(130e3);
    const s = await lage();
    check(`${w}: lädt weiter, Ziel 100`, s.modus === "Laden aus Netz" && +s.ziel === 100, await zeig());
    await fertig(w);
  },
  async vorschau() {  // Z-081 (1.x 1.70.1): „fällig“ wie der Wächter – ab dem Start seiner letzten Ladung
    for (const [mit, w] of [[true, "Vorschau, der Wächter lud vor 7 Tagen (voll 3 h nach dem Start)"], [false, "Vorschau ohne Merker des Wächters"]]) {
      await ruhe();
      const von = Math.ceil((Date.now() + 40e3) / MIN) * MIN, ende = von + 20 * MIN, pz = von + 15 * MIN;
      await zahl("input_number.akku_vollladen_tage", 7); await zeit(VL, pz - 7 * TAG + 3 * 3600e3);
      await text(E.vm, mit ? J({ t: Math.round(pz / 1000) - 7 * 86400 }) : "");
      await text(VW, J({ u: await hm(pz) })); await waehle(E.voll, "Aktiv");
      await text(E.plan, `${await hm(von)}-${await hm(ende)} 60 1234567`); await waehle(E.stufe, "Aktiv");
      await bisUhr(von);
      if (mit) {
        const t = await bis((s) => /"w":"voll"/.test(s.merker), 120);
        check(`${w}: setzt aus (Merker „voll“), startet nicht`, t >= 0 && (await lage()).halten === "off", await zeig());
      } else {
        const t = await bis((s) => s.halten === "on" && /"an"/.test(s.merker), 120);
        check(`${w}: startet Laden & Halten`, t >= 0, await zeig());
      }
    }
  },
  async sperre() {  // B-156 (1.x 1.71.1): Sperre „Neuer Versuch“ nach einem Fehlversuch – Zeitplan und Wächter rechnen gleich
    const H = 3600, faelle = [
      ["Fehlversuch gestern (Sperre 3 Tage)", 1 * 86400, {}, "startet"],
      ["Feinwert n = 1, Fehlversuch vor 25 h", 25 * H, { n: 1 }, "setzt aus"],
      ["Fehlversuch vor genau 3 Tagen (Sperre vorbei)", 3 * 86400, {}, "voll"],
    ];
    for (const [w, vor, fein, soll] of faelle) {
      await ruhe();
      const von = Math.ceil((Date.now() + 40e3) / MIN) * MIN, ende = von + 20 * MIN, pz = von + 15 * MIN;
      const t = Math.round(pz / 1000) - vor;  // Start des Fehlversuchs; voll war der Akku zuletzt einen Tag davor
      await zahl("input_number.akku_vollladen_tage", 1); await zeit(VL, (t - 86400) * 1000);
      await text(E.vm, J({ t })); await text(VW, J({ u: await hm(pz), ...fein })); await waehle(E.voll, "Aktiv");
      await text(E.plan, `${await hm(von)}-${await hm(ende)} 60 1234567`); await waehle(E.stufe, "Aktiv");
      await bisUhr(von);
      if (soll === "startet") {
        const x = await bis((s) => s.halten === "on" && /"an"/.test(s.merker), 120);
        check(`${w}: der Zeitplan startet Laden & Halten`, x >= 0, await zeig());
        continue;
      }
      const x = await bis((s) => /"w":"voll"/.test(s.merker), 120);
      check(`${w}: der Zeitplan setzt aus (Merker „voll“)`, x >= 0 && (await lage()).halten === "off", await zeig());
      if (soll === "voll") {  // zur echten Prüfzeit startet der Wächter wirklich – wie vorhergesagt
        await bisUhr(pz);
        const y = await bis((s) => s.eingriff === "on" && s.modus === "Laden aus Netz" && +s.ziel === 100, 90);
        check(`${w}: zur Prüfzeit startet das Vollladen mit Ziel 100`, y >= 0, `${y} s · ${await zeig()}`);
        await fertig(w);
      }
    }
  },
  async echt() {
    const w = "Echter Start", t0 = Date.now();
    await ruhe();
    const von = Math.ceil((Date.now() + 20e3) / MIN) * MIN, ende = von + 17 * MIN;
    await faellig(ende); await text(E.plan, `${await hm(von)}-${await hm(ende)} 100 1234567`); await waehle(E.stufe, "Aktiv");
    const t = await bis((s) => s.halten === "on" && +s.ziel === 100 && s.modus === "Laden aus Netz", 150);
    check(`${w}: der Zeitplan startet Laden & Halten`, t >= 0, await zeig());
    await waehle(E.modus, "Automatik");  // wie am Ende der Höchstdauer: hält nur noch
    await vollStartet(w, ende); await laedtWeiter(w, ende); await fertig(w);
    const L = await logbuch(t0);
    check(`${w}: Logbuch startet, beendet`, L.length === 2 && L[0].startsWith("startet: lädt bis 100 %") && L[1] === "beendet · Ziel wieder 80 %", J(L));
  },
};

for (const x of wahl) if (!F[x]) { console.error(`Fall unbekannt: ${x}`); process.exit(2); }
await ruhe();
reserve0 = +(await lage()).res;
check("Steuerung, Laden & Halten, Zeitplan und Vollladen „Aktiv“ gespeichert",
  [await steuerung("aktiv"), await halten("aktiv"), await zeitplan("aktiv"), await vollladen("aktiv")].every((f) => f.type === "create_entry"), `Notstromreserve ${reserve0} %`);
await sleep(3000);
for (const x of wahl.length ? wahl : Object.keys(F)) {
  console.log(`--- ${x}`);
  try { await F[x](); } catch (e) { check(x, false, String((e && e.stack) || e).slice(0, 400)); }
}

// ---- aufräumen ----
await ruhe();
await vollladen("aus"); await zeitplan("aus"); await halten("aus"); await steuerung("aus");
ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
