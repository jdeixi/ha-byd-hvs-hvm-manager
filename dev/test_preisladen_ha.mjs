// Netzladen nach Strompreis (Z-047, neu in 2.0) im Wegwerf-HA – ohne Blueprint in 1.x, also ohne Vergleich mit 1.x.
//   sh dev/wegwerf_ha.sh <Ordner> start mit-alt ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_preisladen_ha.mjs <Ordner>
// Prüft: Merker-Entität (versteckt) und Stufen-Auswahl da; Stufe ohne Preis-Sensor lässt sich nicht einschalten (Auswahl
// und Dialog); „Nur beobachten“: setzt aus (Prognose zu hoch), nach geänderter Einstellung neu geplant, am Blockbeginn
// „würde starten“, 30 s nach dem Blockende „beendet“ ohne „Achtung“-Zeile und ohne „würde … ausschalten“ – Helfer und
// echter Merker unberührt; „Aktiv“ (über die Auswahl): plant den zweiten billigen Block, startet Laden & Halten (Ziel,
// „Halten bis“ = Blockende, Schalter an), beendet → Ziel wieder wie vorher; kein weiterer Plan im selben Fenster. Das
// Fenster liegt um die Zeit von HA; die Preisliste (EPEX-Spot-Format, Viertelstunden) hat zwei billige Blöcke von je
// 30 Minuten (A, 15 Minuten später B). Laden & Halten selbst läuft hier nicht (Stufe aus); sein Ende spielt der Test von
// Hand. Dauert 60–80 Minuten.
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200";
const NEU = "fronius_battery_manager";
const dir = process.argv[2];
if (!dir) { console.error("Ordner des Wegwerf-HA fehlt"); process.exit(2); }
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
const ha = await verbinden();
const svc = (domain, service, service_data = {}) => ha.callWS({ type: "call_service", domain, service, service_data });
const alle = () => ha.callWS({ type: "get_states" });
const zustand = async (id) => (await alle()).find((s) => s.entity_id === id);
const wert = async (id) => (await zustand(id))?.state;
const bis = async (fn, ms = 15000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { const v = await fn(); if (v) return v; await sleep(300); } return null; };
const nachbau = (d) => svc("fronius_modbus", "nachbau_setzen", d);
const vorlage = async (t) => (await (await ha.fetchWithAuth("/api/template", { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ template: t }) })).text()).trim();
const haJetzt = () => vorlage("{{ utcnow().isoformat() }}");
const epoch = async () => Math.floor(Number(await vorlage("{{ as_timestamp(utcnow()) }}")));
const uhr = (ts, f = "%H:%M") => vorlage(`{{ ${ts} | timestamp_custom('${f}') }}`);
const logbuch = async (seit) => (await ha.callWS({ type: "logbook/get_events", start_time: seit }))
  .filter((e) => e.name === "Netzladen nach Strompreis").map((e) => e.message || "");
const bisLog = async (seit, re, ms = 150000) => bis(async () => (await logbuch(seit)).find((m) => re.test(m)) || null, ms);

const SOC = "sensor.nachbau_wr_ladestand", RES = "number.nachbau_wr_notstromreserve";
const MODUS = "input_select.akku_modus", HALTEN = "input_boolean.akku_laden_halten", VORHER = "input_number.akku_halten_reserve_vorher";
const ZIEL = "input_number.akku_ziel_ladestand", BIS = "input_datetime.akku_halten_bis", KALIB = "input_boolean.akku_kalibrierhilfe_eingriff";
const SM = "select.nachbau_wr_speicher_steuermodus", NL = "number.nachbau_wr_netz_ladeleistung", NE = "number.nachbau_wr_netz_entladeleistung";
const PREIS = "sensor.test_strompreis", HEUTE = "sensor.test_pv_heute", MORGEN = "sensor.test_pv_morgen";

// ---- Vorbereitung: 1.x aus, Eintrag, Helfer wie in 1.x ----
for (const alt of await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_logger" })) {
  if (!alt.disabled_by) await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
}
const eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);
const diag = async () => (await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${eintrag.entry_id}`)).json()).data.preisladen;

const HELFER = [  // wie fronius-gen24/akku_steuerung_helfer.yaml von 1.x (nur, was Laden & Halten braucht)
  ["input_select", { name: "akku_modus", options: ["Automatik", "Laden aus Netz", "Entladen"] }],
  ["input_number", { name: "akku_ziel_ladestand", min: 10, max: 100, step: 5, mode: "slider" }],
  ["input_number", { name: "akku_halten_reserve_vorher", min: 0, max: 100, step: 1, mode: "box" }],
  ["input_datetime", { name: "akku_halten_bis", has_date: true, has_time: true }],
  ["input_boolean", { name: "akku_laden_halten" }],
  ["input_boolean", { name: "akku_kalibrierhilfe_eingriff" }],
];
for (const [dom, cfg] of HELFER) {
  if (!(await zustand(`${dom}.${cfg.name}`))) await ha.callWS({ type: `${dom}/create`, ...cfg });
}
check("Helfer wie in 1.x da", (await bis(async () => (await zustand(ZIEL)) && (await zustand(BIS)) && (await zustand(VORHER))
  && (await zustand(HALTEN)) && (await zustand(KALIB)), 10000)) !== null);
const setzen = (id, v, attributes = {}) => ha.fetchWithAuth(`/api/states/${id}`, { method: "POST", headers: { "Content-Type": "application/json" },
  body: J({ state: String(v), attributes }) });

async function optionen(schritt, eingabe) {
  let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: schritt });
  if (f.type !== "form") return f;
  return ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, eingabe);
}
const WR = { st_steuermodus: SM, st_netz_laden: NL, st_netz_entladen: NE, st_soc: SOC };
check("Dialog Akku-Steuerung (Stufe aus)", (await optionen("steuerung", { steuerung_stufe: "aus", steuerung_ziel: "mobile_app_testhandy",
  wechselrichter: WR, helfer: {}, erweitert: { st_opt_auto: "auto", st_opt_laden: "charge_from_grid", st_opt_entladen: "discharge_to_grid",
    st_opt_sperren: "block_discharging" } })).type === "create_entry");
check("Dialog Laden & Halten (Stufe aus, Notstromreserve)", (await optionen("laden_halten", { halten_stufe: "aus", entitaeten: { lh_reserve: RES },
  notstrom: {}, erweitert: { lh_netzladen: true, lh_sperre: false, lh_max_tage: 3, lh_reserve_max: 95, lh_vorzeichen: "discharge" },
  ladesperre: { ladesperre_stufe: "aus" } })).type === "create_entry");

async function ruhe() {  // Ziel 50, Laden & Halten aus, Automatik, Ladestand 35 %
  await svc("input_boolean", "turn_off", { entity_id: HALTEN });
  await svc("input_number", "set_value", { entity_id: VORHER, value: 0 });
  await svc("input_number", "set_value", { entity_id: ZIEL, value: 50 });
  await svc("input_datetime", "set_datetime", { entity_id: BIS, timestamp: 1796000000 });
  await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
  await svc("input_boolean", "turn_off", { entity_id: KALIB });
  await nachbau({ fehler: false, weg: false, modus: "auto", soc: 35 });
  await svc("number", "set_value", { entity_id: RES, value: 5 });
  await sleep(1500);
}
await ruhe();

// ---- Entitäten ----
const reg = await ha.callWS({ type: "config/entity_registry/list" });
const rM = reg.find((e) => e.platform === NEU && e.unique_id === `${eintrag.entry_id}_preisladen_merker`);
const rS = reg.find((e) => e.platform === NEU && e.unique_id === `${eintrag.entry_id}_preisladen_stufe`);
check("Merker-Entität da, versteckt, Diagnose", rM && rM.entity_id.startsWith("text.") && rM.hidden_by === "integration" && rM.entity_category === "diagnostic",
  J(rM && { id: rM.entity_id, hidden: rM.hidden_by, cat: rM.entity_category }));
check("Stufen-Auswahl da, steht auf aus", rS && (await wert(rS.entity_id)) === "aus", J(rS && { id: rS.entity_id, s: await wert(rS.entity_id) }));
const MERKER = rM.entity_id, STUFE = rS.entity_id;
const merker = async () => { const t = await wert(MERKER); try { return JSON.parse(t); } catch { return t; } };
const merkerVorher = await wert(MERKER);

// ---- ohne Preis-Sensor: nicht einschaltbar ----
let fehler = null;
try { await svc("select", "select_option", { entity_id: STUFE, option: "beobachten" }); } catch (e) { fehler = e; }
check("Auswahl „beobachten“ ohne Preis-Sensor → Fehler", fehler !== null && (await wert(STUFE)) === "aus", J(fehler));
const EINST = (t) => ({ pl_von: t.von, pl_bis: t.bis, pl_stunden: 0.5, pl_ziel: 80, pl_prognose_max: t.max ?? 10, pl_abstand: 20 });
const dialog = (stufe, quellen, t) => optionen("preisladen", { preisladen_stufe: stufe, quellen, einstellungen: EINST(t) });
let r = await dialog("beobachten", { pl_prognose_heute: HEUTE }, { von: "22:00:00", bis: "06:00:00" });
check("Dialog „beobachten“ ohne Preis-Sensor → Fehler", r.type === "form" && r.errors?.base === "preisladen_unvollstaendig", J(r.errors || r.type));

// ---- Fenster und Preisliste um die Zeit von HA ----
const t0 = await epoch();
const a1 = Math.ceil((t0 + 240) / 900) * 900;  // Block A: nächste Viertelstunde, mindestens 4 Minuten weg
const a2 = a1 + 2700;  // Block B: 15 Minuten nach dem Ende von A
const von = Math.floor(t0 / 60) * 60 - 60, ende = a2 + 1800 + 1200;
const billig = (s) => (s >= a1 && s < a1 + 1800) || (s >= a2 && s < a2 + 1800);
const daten = [];
for (let s = Math.floor(von / 900) * 900 - 3600; s < a1 + 8 * 3600; s += 900) {
  daten.push({ start_time: new Date(s * 1000).toISOString(), end_time: new Date((s + 900) * 1000).toISOString(),
    price_per_kwh: billig(s) ? 0.05 : 0.3 });
}
// Abstand zum Mittel danach (wie im Kern, zeitgewichtet; alle Abschnitte gleich lang)
const proz = (e) => { const n = daten.filter((x) => Date.parse(x.start_time) / 1000 >= e).map((x) => x.price_per_kwh);
  const m = n.reduce((a, b) => a + b, 0) / n.length; return Math.round((m - 0.05) / m * 100); };
await setzen(PREIS, 0.3, { unit_of_measurement: "EUR/kWh", data: daten, price_per_kwh: 0.3 });
await setzen(HEUTE, 30, { unit_of_measurement: "kWh" });
await setzen(MORGEN, 30, { unit_of_measurement: "kWh" });
const T = { von: await uhr(von, "%H:%M:00"), bis: await uhr(ende, "%H:%M:00") };
const A1 = await uhr(a1), E1 = await uhr(a1 + 1800), A2 = await uhr(a2), E2 = await uhr(a2 + 1800);
console.log(`  Fenster ${T.von}–${T.bis}, billig ${A1}–${E1} und ${A2}–${E2}`);
const QUELLEN = { pl_preis: PREIS, pl_prognose_heute: HEUTE, pl_prognose_morgen: MORGEN };

// ---- Nur beobachten ----
let seit = await haJetzt();
r = await dialog("beobachten", QUELLEN, T);
check("Dialog „beobachten“ gespeichert", r.type === "create_entry", J(r.errors || r.type));
check("Auswahl folgt dem Dialog", (await bis(async () => (await wert(STUFE)) === "beobachten", 5000)) !== null);
let z = await bisLog(seit, /setzt aus/, 90000);
check("beobachten: setzt aus, Prognose zu hoch", z === "Nur beobachten – setzt aus: Prognose 30 kWh (lädt erst unter 10 kWh)", z);

seit = await haJetzt();
r = await dialog("beobachten", QUELLEN, { ...T, max: 40 });
check("Dialog: Prognose-Grenze 40 kWh", r.type === "create_entry", J(r.errors || r.type));
z = await bisLog(seit, /plant/, 90000);
check("beobachten: nach der Änderung neu geplant",
  z === `Nur beobachten – plant ${A1}–${E1}: lädt bis 80 % (Ø 0,050 EUR/kWh, ${proz(a1 + 1800)} % unter dem Mittel danach; Prognose 30 kWh)`, z);
check("beobachten: echter Merker unberührt", (await wert(MERKER)) === merkerVorher, J(await wert(MERKER)));
const d1 = await diag();
check("Diagnose: Netzladen nach Strompreis da (Stufe beobachten)", d1 && J(d1).includes("beobachten"), J(d1).slice(0, 300));

const warten = Math.max(0, a1 - (await epoch()) + 5);
console.log(`  warte ${warten} s auf den Blockbeginn`);
await sleep(warten * 1000);
z = await bisLog(seit, /würde starten/, 120000);
check("beobachten: am Blockbeginn „würde starten“", z === `Nur beobachten – würde starten: lädt bis 80 % bis ${E1} (Ladestand 35 %)`, z);
check("beobachten: Helfer unberührt", (await wert(HALTEN)) === "off" && Number(await wert(ZIEL)) === 50, J({ h: await wert(HALTEN), z: await wert(ZIEL) }));
check("beobachten: echter Merker weiter unberührt", (await wert(MERKER)) === merkerVorher);

// ---- Nur beobachten: Blockende (Laden & Halten läuft nicht wirklich) ----
const seitA = seit;
let warten2 = Math.max(0, a1 + 1800 + 30 - (await epoch()));
console.log(`  warte ${warten2} s auf das Ende von Block A`);
await sleep(warten2 * 1000);
z = await bisLog(seitA, /beendet/, 120000);
check("beobachten: 30 s nach dem Blockende „beendet“", z === "Nur beobachten – beendet · Ziel wieder 50 %", z);
const logA = await logbuch(seitA);
check("beobachten: keine „Achtung“-Zeile, kein „würde … auf „aus“ stellen“, kein „läuft weiter“",
  !logA.some((x) => /Achtung|auf „aus“ stellen|läuft nach dem Blockende/.test(x)), J(logA));
check("beobachten: echte Helfer und Merker unberührt", (await wert(HALTEN)) === "off" && Number(await wert(ZIEL)) === 50
  && (await wert(MERKER)) === merkerVorher, J({ h: await wert(HALTEN), z: await wert(ZIEL), m: await wert(MERKER) }));

// ---- Aktiv (über die Auswahl): plant Block B und startet ----
seit = await haJetzt();
await svc("select", "select_option", { entity_id: STUFE, option: "aktiv" });
const opt = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
check("Auswahl „aktiv“ gespeichert", (await wert(STUFE)) === "aktiv", J(opt && opt.state));
z = await bisLog(seit, /^plant/, 90000);
check("aktiv: plant Block B", z === `plant ${A2}–${E2}: lädt bis 80 % (Ø 0,050 EUR/kWh, ${proz(a2 + 1800)} % unter dem Mittel danach; Prognose 30 kWh)`, z);
warten2 = Math.max(0, a2 - (await epoch()) + 5);
console.log(`  warte ${warten2} s auf den Beginn von Block B`);
await sleep(warten2 * 1000);
z = await bisLog(seit, /^startet/, 120000);
check("aktiv: startet Laden & Halten", z === `startet: lädt bis 80 % bis ${E2} (Ladestand 35 %)`, z);
const bisTs = Number((await zustand(BIS))?.attributes?.timestamp);
check("aktiv: Ziel 80, „Halten bis“ = Blockende, Laden & Halten an",
  Number(await wert(ZIEL)) === 80 && bisTs === a2 + 1800 && (await wert(HALTEN)) === "on", J({ z: await wert(ZIEL), bis: bisTs - a2, h: await wert(HALTEN) }));
let m = await merker();
const ma = (await zustand(MERKER))?.attributes || {};
check("aktiv: Merker „an“ mit Ziel vorher 50 (Attribute lesbar)", m.s === "an" && m.z === 50 && m.g === 80 && m.a === a2 && ma.status === "an"
  && ma.ziel === 80, J({ m, ma }));

// ---- Ende: Laden & Halten aus (sonst macht es das selbst am Blockende) → Ziel wieder 50 ----
seit = await haJetzt();
await svc("input_boolean", "turn_off", { entity_id: HALTEN });
z = await bisLog(seit, /^beendet/, 150000);
check("aktiv: beendet, Ziel wieder wie vorher", z === "beendet · Ziel wieder 50 %" && Number(await wert(ZIEL)) === 50, J({ z, ziel: await wert(ZIEL) }));
m = await merker();
check("aktiv: Merker „fertig“", m.s === "fertig", J(m));
await sleep(65000);
check("kein weiterer Plan im selben Fenster", !(await logbuch(seit)).some((x) => /^plant/.test(x)), J(await logbuch(seit)));

// ---- aufräumen ----
await svc("select", "select_option", { entity_id: STUFE, option: "aus" });
check("Auswahl „aus“", (await wert(STUFE)) === "aus");
await ruhe();
ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
