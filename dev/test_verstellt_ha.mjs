// Z-211 und Z-212 im Wegwerf-HA (1.x B-246, B-253, B-264): Vollladen und Entlade-Bremse lassen keine verstellten Werte zurück, auch wenn ein
// Helfer fehlt, zu eng, zu kurz oder gerade nicht lesbar ist, und greifen nicht ein, wenn sie sich die Werte von vorher nicht merken können.
//   sh dev/wegwerf_ha.sh <Ordner> start mit-alt ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_verstellt_ha.mjs <Ordner> <Gruppe>
// Gruppen, je ein frischer Ordner: start (Start misslingt, auch durch einen Neustart), ende (Zurückstellen misslingt, Merker beschädigt),
// zelle (höchste Zelle schon vor dem Laden zu hoch), bremse (Merker-Helfer fehlt, zu kurz, im Eingriff beschädigt; dazu beides beim
// Beobachten). Je etwa 6 bis 16 Minuten: Der Takt läuft wie im Betrieb alle 10 Minuten. Alle Werte sind erfunden. Nie an einer echten Anlage.
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CONTAINER = process.env.HA_CONTAINER || "zwei-null-ha", NEU = "byd_hvs_manager";
const [dir, GRUPPE] = process.argv.slice(2);
if (!dir || !["start", "ende", "zelle", "bremse"].includes(GRUPPE)) { console.error("Ordner des Wegwerf-HA und Gruppe start|ende|zelle|bremse"); process.exit(2); }
let ok = 0, fail = 0;
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} ${name}${info !== "" ? `  (${info})` : ""}`); return cond; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const J = (x) => JSON.stringify(x);
async function verbinden() {
  for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 180) process.exit(2); await sleep(1000); }
  const h = await haTest(dir);
  for (let i = 0; i < 120; i++) { if ((await h.callWS({ type: "get_config" })).state === "RUNNING") break; await sleep(1000); }
  return h;
}
let ha = await verbinden();
const svc = (domain, service, service_data = {}) => ha.callWS({ type: "call_service", domain, service, service_data });
const zustand = async (id) => (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id === id);
const wert = async (id) => (await zustand(id))?.state;
const bis = async (fn, ms = 15000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { const v = await fn(); if (v) return v; await sleep(300); } return null; };
const nachbau = (d) => svc("fronius_modbus", "nachbau_setzen", d);
const logbuch = async (seit) => (await ha.callWS({ type: "logbook/get_events", start_time: seit })).map((e) => e.message || "");
const imLogbuch = (seit, muster, ms = 20000) => bis(async () => (await logbuch(seit)).find((m) => muster.test(m)), ms);  // kommt aus der Datenbank, einige Sekunden später
const vorlage = async (t) => (await (await ha.fetchWithAuth("/api/template", { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ template: t }) })).text()).trim();
const haJetzt = () => vorlage("{{ utcnow().isoformat() }}");
const pushes = async () => ((await zustand("sensor.nachbau_handy"))?.attributes.meldungen || []);
const zeige = (id, state, attributes = {}) => ha.fetchWithAuth(`/api/states/${id}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ state: String(state), attributes }) });

const WR = { st_steuermodus: "select.nachbau_wr_speicher_steuermodus", st_netz_laden: "number.nachbau_wr_netz_ladeleistung",
  st_netz_entladen: "number.nachbau_wr_netz_entladeleistung", st_soc: "sensor.nachbau_wr_ladestand" };
const RES = "number.nachbau_wr_notstromreserve", ZMAX = "sensor.test_zelle_max", ZMIN = "sensor.test_zelle_min", P = "sensor.test_akku_leistung";
const MODUS = "input_select.akku_modus", ZIEL = "input_number.akku_ziel_ladestand", LEISTUNG = "input_number.akku_ladeleistung", DAUER = "input_number.akku_hochstdauer";
const STUFE = "input_select.akku_vollladen", EINGRIFF = "input_boolean.akku_vollladen_eingriff", MERKER = "input_text.akku_vollladen_merker";
const ZULETZT = "input_datetime.akku_zuletzt_voll", HALTEN = "input_boolean.akku_laden_halten";
const EB_STUFE = "input_select.akku_entlade_bremse", EB_EINGRIFF = "input_boolean.akku_entlade_bremse_eingriff", EB_MERKER = "input_text.akku_entlade_bremse_merker";

for (const alt of await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_logger" })) {
  if (!alt.disabled_by) await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
}
const eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);

const HELFER = {  // Grenzen wie in fronius-gen24/akku_steuerung_helfer.yaml von 1.x
  [MODUS]: { options: ["Automatik", "Laden aus Netz", "Entladen"] }, [STUFE]: { options: ["Aus", "Nur erinnern", "Aktiv"] },
  "input_select.akku_netzladen_sanft": { options: ["Aus", "Nur beobachten", "Aktiv"] }, [EB_STUFE]: { options: ["Aus", "Nur beobachten", "Aktiv"] },
  "input_number.akku_vollladen_tage": { min: 7, max: 60, step: 1, initial: 14 }, [LEISTUNG]: { min: 500, max: 12800, step: 100 },
  [ZIEL]: { min: 10, max: 100, step: 5 }, [DAUER]: { min: 0.5, max: 12, step: 0.5 },
  "input_datetime.akku_steuerung_ende": { has_date: true, has_time: true }, [ZULETZT]: { has_date: true, has_time: true },
  "input_datetime.akku_vollladen_aussetzen": { has_date: true, has_time: true },
  [EINGRIFF]: {}, [HALTEN]: {}, [EB_EINGRIFF]: {}, "input_boolean.akku_kalibrierhilfe_eingriff": {},
  [MERKER]: { max: 100 }, "input_text.akku_vollladen_werte": { max: 120 }, [EB_MERKER]: { max: 60 }, "input_text.akku_entlade_bremse_werte": { max: 120 },
};
const NR = {};  // Entität → Kennung des Helfers (zum Ändern und Löschen)
const teile = (id) => id.split(".");
async function anlegen(id, mehr = {}) {
  const [dom, name] = teile(id);
  NR[id] = (await ha.callWS({ type: `${dom}/create`, name, ...HELFER[id], ...mehr })).id;
  return bis(async () => { const s = await zustand(id); return s && s.state !== "unavailable" && s; });
}
const aendern = async (id, mehr) => { const [dom, name] = teile(id); await ha.callWS({ type: `${dom}/update`, [`${dom}_id`]: NR[id], name, ...HELFER[id], ...mehr }); await sleep(500); };
const loeschen = async (id) => { const [dom] = teile(id); await ha.callWS({ type: `${dom}/delete`, [`${dom}_id`]: NR[id] }); return bis(async () => !(await zustand(id))); };
for (const id of Object.keys(HELFER)) await anlegen(id);
check("Helfer wie in 1.x da", (await Promise.all(Object.keys(HELFER).map(zustand))).every(Boolean));

async function optionen(schritt, eingabe) {
  let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: schritt });
  return f.type !== "form" ? f : ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, eingabe);
}
const steuerung = (stufe) => optionen("steuerung", { steuerung_stufe: stufe, steuerung_ziel: "mobile_app_testhandy", wechselrichter: WR, helfer: {},
  erweitert: { st_opt_auto: "auto", st_opt_laden: "charge_from_grid", st_opt_entladen: "discharge_to_grid", st_opt_sperren: "block_discharging" } });
const vollladen = (stufe, pz = "01:00:00") => optionen("vollladen", { vollladen_stufe: stufe, einstellungen: { vl_pruefzeit: pz, vl_ladeleistung: 1500, vl_hoechstdauer: 10,
  vl_end_spannung: 3.45, vl_endleistung: 500, vl_abbruch: 3.7, vl_neuer_versuch: 3, vl_ankuendigen: 0, vl_voll_soc: 99.5, vl_kapazitaet: 12.8 }, entitaeten: { vl_zelle_max: ZMAX } });
const bremsen = (stufe) => optionen("bremsen", { lade_bremse: { lade_bremse_stufe: "aus" }, lade_grenze: { lade_grenze_stufe: "aus" },
  entlade_bremse: { entlade_bremse_stufe: stufe, eb_zelle_min: ZMIN, eb_leistung: P, eb_reserve: RES, eb_schwelle: 3.0, eb_max_soc: 25, eb_ausnahme_tage: 14 } });
// Prüfzeit: die nächste volle Minute in der Ortszeit von HA, mindestens 20 s Luft
const pruefzeit = () => vorlage("{% set n = now() + timedelta(seconds=120 - (1 if now().second < 40 else 0) * 60) %}{{ n.strftime('%H:%M') }}:00");
const bisUhr = async (pz) => sleep(Math.max(0, Number(await vorlage(`{% set c = today_at('${pz.slice(0, 5)}') %}{{ (as_timestamp(c if c > now() else c + timedelta(days=1)) - as_timestamp(now())) * 1000 }}`))));

const werte = async () => `${(await Promise.all([ZIEL, LEISTUNG, DAUER].map(wert))).map((x) => (x === undefined ? "fehlt" : Number.isNaN(+x) ? x : +x)).join("/")} ${await wert(EINGRIFF)}`;
const merker = async () => { try { return JSON.parse(await wert(MERKER)); } catch { return null; } };
const schluessel = async () => Object.keys((await merker()) || {}).join("");
const zahl = (id, value) => svc("input_number", "set_value", { entity_id: id, value });
const wahl = (id, option) => svc("input_select", "select_option", { entity_id: id, option });
async function grund() {
  await vollladen("aus");
  for (const id of [ZIEL, LEISTUNG, DAUER]) if (await zustand(id)) await aendern(id, {}); else await anlegen(id);
  if (await zustand(MERKER)) await aendern(MERKER, {}); else await anlegen(MERKER);
  await wahl(STUFE, "Aktiv"); await wahl(MODUS, "Automatik");
  await svc("input_boolean", "turn_off", { entity_id: [EINGRIFF, HALTEN] });
  await zahl(ZIEL, 80); await zahl(LEISTUNG, 2000); await zahl(DAUER, 2);
  await svc("input_text", "set_value", { entity_id: MERKER, value: "" });
  const tage = async (n) => Number(await vorlage(`{{ (as_timestamp(now()) - ${n} * 86400) | int }}`));
  await svc("input_datetime", "set_datetime", { entity_id: ZULETZT, timestamp: await tage(20) });
  await svc("input_datetime", "set_datetime", { entity_id: "input_datetime.akku_vollladen_aussetzen", timestamp: await tage(30) });
  await zeige(ZMAX, 3.35, { unit_of_measurement: "V" });
  await nachbau({ fehler: false, weg: false, modus: "auto", soc: 60 });
  await sleep(1500);
  await svc("nachbau_handy", "leeren");
}
const text = async () => (await pushes()).map((x) => `${x.title}: ${x.message}`).join(" | ");
const meldung = (muster, ms = 130000) => bis(async () => (await pushes()).find((x) => muster.test(`${x.title}: ${x.message}`)), ms);
const laedt = () => bis(async () => (await wert(EINGRIFF)) === "on" && (await wert(MODUS)) === "Laden aus Netz", 130000);
const NICHT = /^Akku – Vollladen nicht gestartet: /, ENDE = /^Akku – Vollladen beendet: /, WIEDER = /sind wieder wie vorher\./;
const ohneSpur = async () => (await wert(MODUS)) === "Automatik" && (await wert(EINGRIFF)) === "off";

await steuerung("aus"); await bremsen("aus"); await vollladen("aus");

if (GRUPPE === "start") {
  await grund(); await aendern(ZIEL, { max: 95 });
  await vollladen("aktiv", await pruefzeit());
  let m = await meldung(NICHT);
  check("Ziel-Helfer geht nur bis 95 %: „nicht gestartet“, die drei Werte sind wieder wie vorher", m && /ließen sich nicht einstellen.*Die drei Werte sind wieder wie vorher/.test(m.message), await text());
  check("… und stehen auch so da, der Merker kennt nur noch den Versuch", (await bis(async () => (await werte()) === "80/2000/2 off")) && (await schluessel()) === "t" && (await ohneSpur()), `${await werte()} ${await wert(MERKER)}`);

  await grund(); await loeschen(LEISTUNG);
  await vollladen("aktiv", await pruefzeit());
  m = await meldung(NICHT, 200000);
  check("Leistungs-Helfer fehlt: „nicht lesbar“, nichts verstellt", m && /sind nicht lesbar – nichts gestartet/.test(m.message) && (await werte()) === "80/fehlt/2 off" && (await ohneSpur()), `${await werte()} ${await text()}`);

  await grund(); await loeschen(MERKER);
  await vollladen("aktiv", await pruefzeit());
  m = await meldung(NICHT);
  check("Merker-Helfer fehlt: „lassen sich nicht merken“, nennt den Helfer, nichts verstellt", m && /lassen sich nicht merken/.test(m.message) && m.message.includes(MERKER)
    && (await werte()) === "80/2000/2 off" && (await ohneSpur()), `${await werte()} ${await text()}`);

  await grund(); await aendern(MERKER, { max: 40 });
  await vollladen("aktiv", await pruefzeit());
  m = await meldung(NICHT);
  check("Merker-Helfer zu kurz (40 Zeichen): ebenso", m && /lassen sich nicht merken/.test(m.message) && (await werte()) === "80/2000/2 off" && (await ohneSpur()), `${await werte()} ${await text()}`);

  await grund();
  const vorher = await zustand(LEISTUNG), pz = await pruefzeit();
  await zeige(LEISTUNG, "unavailable");
  await vollladen("aktiv", pz); await bisUhr(pz); await sleep(12000);
  const wartet = await wert(EINGRIFF);
  await zeige(LEISTUNG, vorher.state, vorher.attributes);
  check("Leistung zur Prüfzeit kurz nicht lesbar: wartet und startet mit dem echten Wert", wartet === "off" && (await laedt()) && (await merker())?.p === 2000, `${await werte()} ${await wert(MERKER)}`);

  await grund();  // was ein Absturz mitten im Einstellen hinterlässt: die Werte des Wächters, der Merker mit „r“, noch kein Eingriff
  await vollladen("aktiv", "01:00:00");
  const t = Number(await vorlage("{{ as_timestamp(now()) | int }}"));
  await svc("input_text", "set_value", { entity_id: MERKER, value: J({ z: 80, p: 2000, d: 2, t, ps: 1500, ds: 10, r: t }) });
  await zahl(ZIEL, 100); await zahl(LEISTUNG, 1500); await zahl(DAUER, 10);
  const mitte = await werte(), ab = await haJetzt();
  ha.close(); execFileSync("docker", ["restart", "-t", "30", CONTAINER]); ha = await verbinden();
  check("Neustart mitten im Einstellen: danach zurückgestellt", mitte === "100/1500/10 off" && (await bis(async () => (await werte()) === "80/2000/2 off", 90000)), `${mitte} → ${await werte()} ${await wert(MERKER)}`);
  check("… mit Zeile im Logbuch, ohne Meldung", (await imLogbuch(ab, /^Ziel, Leistung und Höchstdauer der Akku-Steuerung nachträglich zurückgestellt/)) && (await schluessel()) === "t", `${await wert(MERKER)} ${await text()}`);
}

if (GRUPPE === "ende") {
  await grund(); await vollladen("aktiv", await pruefzeit());
  check("lädt (1)", await laedt(), await werte());
  await aendern(LEISTUNG, { max: 1800 }); await svc("nachbau_handy", "leeren");
  await wahl(MODUS, "Automatik");
  let m = await meldung(ENDE);
  check("Leistungs-Helfer geht nur noch bis 1800 W: darauf begrenzt, alles andere zurück", m && WIEDER.test(m.message) && (await werte()) === "80/1800/2 off", `${await werte()} ${await text()}`);

  await grund(); await vollladen("aktiv", await pruefzeit());
  check("lädt (2)", await laedt(), await werte());
  await sleep(1500); await svc("nachbau_handy", "leeren");
  const ziel = await zustand(ZIEL);
  await zeige(ZIEL, "unavailable");
  await wahl(MODUS, "Automatik");
  m = await meldung(ENDE);
  check("Ziel am Ende nicht lesbar: Die Meldung nennt es und sagt nicht „wieder wie vorher“", m && /Noch nicht zurückgestellt: Ziel\. Das wird alle 10 Minuten versucht/.test(m.message) && !WIEDER.test(m.message), await text());
  check("… Leistung und Höchstdauer sind zurück, der Merker kennt nur noch das Ziel", (await werte()) === "unavailable/2000/2 off" && /^z/.test(await schluessel()) && !/[pd](?!s)/.test((await schluessel()).replace(/ps|ds/g, "")), `${await werte()} ${await wert(MERKER)}`);
  const ab = await haJetzt();
  await zeige(ZIEL, ziel.state, ziel.attributes);
  check("… der nächste Takt holt es nach", (await bis(async () => (await werte()) === "80/2000/2 off", 660000)) && (await schluessel()) === "t", `${await werte()} ${await wert(MERKER)}`);
  check("… mit Zeile im Logbuch", await imLogbuch(ab, /nachträglich zurückgestellt/));

  await grund(); await vollladen("aktiv", await pruefzeit());
  check("lädt (3)", await laedt(), await werte());
  await sleep(1500); await svc("nachbau_handy", "leeren");
  await svc("input_text", "set_value", { entity_id: MERKER, value: '{"z": 80.0, "p"' });
  await wahl(MODUS, "Automatik");
  m = await meldung(ENDE);
  check("Merker im Laden beschädigt: Die Meldung bittet, die drei Werte zu prüfen, und behauptet nicht „voll“", m && /Bitte Ziel, Leistung und Höchstdauer der Akku-Steuerung prüfen/.test(m.message)
    && !WIEDER.test(m.message) && !/ist voll|war voll/.test(m.message), await text());
  check("… Eingriff aus, der Merker ist wieder heil", (await wert(EINGRIFF)) === "off" && (await schluessel()) === "t", `${await werte()} ${await wert(MERKER)}`);
}

if (GRUPPE === "zelle") {
  await grund(); await zeige(ZMAX, 3.5, { unit_of_measurement: "V" }); await sleep(62000);
  let ab = await haJetzt();
  await vollladen("aktiv", await pruefzeit());
  check("lädt (1)", await laedt(), await werte());
  check("Zelle schon vorher über der Bremsspannung: nach etwa 2 Minuten Endleistung", await bis(async () => +(await wert(LEISTUNG)) === 500, 150000), await werte());
  check("… mit Zeile im Logbuch, einmal", (await imLogbuch(ab, /^höchste Zelle 3\.5 V – Ladeleistung auf 500 W gesenkt/)) && (await merker())?.q === 1, await wert(MERKER));
  await zahl(LEISTUNG, 1500);
  check("Von Hand wieder auf den Startwert: bleibt auch nach dem nächsten Takt", !(await bis(async () => +(await wert(LEISTUNG)) !== 1500, 690000)), await werte());

  await grund(); await zeige(ZMAX, 3.72, { unit_of_measurement: "V" }); await sleep(62000);
  ab = await haJetzt();
  await vollladen("aktiv", await pruefzeit());
  check("lädt (2)", await laedt(), await werte());
  await svc("nachbau_handy", "leeren");
  const m = await meldung(ENDE, 200000);
  check("Zelle schon vorher über der Abbruchspannung: beendet, alles wie vorher", m && WIEDER.test(m.message) && (await werte()) === "80/2000/2 off" && (await ohneSpur()), `${await werte()} ${await text()}`);
  check("… mit Zeile im Logbuch", await imLogbuch(ab, /^beendet: höchste Zelle 3\.72 V über 3\.7 V/));
}

if (GRUPPE === "bremse") {
  const res = async () => +(await wert(RES));
  const ruhe = async () => {
    await bremsen("aus");
    if (await zustand(EB_MERKER)) await aendern(EB_MERKER, {}); else await anlegen(EB_MERKER);
    await wahl(EB_STUFE, "Aktiv"); await wahl(MODUS, "Automatik");
    await svc("input_boolean", "turn_off", { entity_id: [EB_EINGRIFF, HALTEN] });
    await svc("input_text", "set_value", { entity_id: EB_MERKER, value: "" });
    await zeige(ZMIN, "3.10", { unit_of_measurement: "V" }); await zeige(P, 800, { unit_of_measurement: "W" });
    await nachbau({ fehler: false, weg: false, modus: "auto", soc: 12 });
    await svc("number", "set_value", { entity_id: RES, value: 5 }); await sleep(1500);
  };
  const tief = () => zeige(ZMIN, "2.98", { unit_of_measurement: "V" });
  const NICHT_EB = /^Achtung: bremst nicht, weil sich der alte Wert der Notstromreserve nicht merken lässt/;
  for (const [name, tu] of [["fehlt", () => loeschen(EB_MERKER)], ["ist zu kurz (20 Zeichen)", () => aendern(EB_MERKER, { max: 20 })]]) {
    await ruhe(); await tu(); await bremsen("aktiv"); await sleep(1500);
    const ab = await haJetzt(); await tief();
    const zeile = await imLogbuch(ab, NICHT_EB, 90000);
    check(`Merker-Helfer ${name}: greift nicht ein und sagt es`, zeile && zeile.includes(EB_MERKER) && (await res()) === 5 && (await wert(EB_EINGRIFF)) === "off", `Reserve ${await res()}; ${zeile}`);
  }
  await ruhe(); await loeschen(EB_MERKER); await bremsen("beobachten"); await sleep(1500);
  let ab = await haJetzt(); await tief();
  const b = await imLogbuch(ab, NICHT_EB, 90000);
  check("Beobachten, Merker-Helfer fehlt: ebenso, ohne „würde … Notstromreserve“ (Schatten)", b && !(await logbuch(ab)).some((x) => /würde .*Notstromreserve/.test(x)), String(b));

  await ruhe(); await bremsen("aktiv"); await sleep(1500); ab = await haJetzt(); await tief();
  check("heile Helfer: bremst", await bis(async () => (await res()) === 12 && (await wert(EB_EINGRIFF)) === "on", 90000), `Reserve ${await res()} ${await wert(EB_MERKER)}`);
  await sleep(3000);
  await svc("input_text", "set_value", { entity_id: EB_MERKER, value: '{"v": 5, "g"' });
  await zeige(ZMIN, "3.10", { unit_of_measurement: "V" }); await nachbau({ soc: 15 });
  // „erholt“ braucht den Merker; ohne ihn gibt der nächste Takt frei
  check("Merker im Eingriff beschädigt: gibt beim nächsten Takt trotzdem frei", await bis(async () => (await wert(EB_EINGRIFF)) === "off", 660000), `Reserve ${await res()} „${await wert(EB_MERKER)}“`);
  const h = await imLogbuch(ab, /^Achtung: Der Merker der Entlade-Bremse ist leer oder beschädigt.*von Hand/);
  check("… und sagt, dass die Reserve von Hand zurückmuss", !!h, String(h));

  // Vollladen beim Beobachten: Fehlt der Merker, meldet 2.0 „nicht gestartet“ statt eines Starts, den es mit „Aktiv“ nicht gäbe
  await bremsen("aus"); await grund(); await loeschen(MERKER);
  ab = await haJetzt();
  await vollladen("beobachten", await pruefzeit());
  const w = await imLogbuch(ab, /würde melden: Akku – Vollladen/, 150000);
  check("Vollladen beobachten, Merker-Helfer fehlt: „würde melden: … nicht gestartet“, sonst nichts", w && /nicht gestartet: .*nicht merken/.test(w)
    && !(await logbuch(ab)).some((x) => /würde .*(Ziel|Laden aus Netz“)/i.test(x) && !/würde melden/.test(x)), String(w));
}

await vollladen("aus"); await bremsen("aus");
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
ha.close();
process.exit(fail ? 1 : 0);
