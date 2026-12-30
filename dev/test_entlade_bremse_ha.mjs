// Baustein 2 im Wegwerf-HA (Z-033): Entlade-Bremse der Integration mit Nachbau fronius_modbus und den Helfern von 1.x.
//   sh dev/wegwerf_ha.sh <Ordner> start mit-alt ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_entlade_bremse_ha.mjs <Ordner>
// Prüft: Stufe aus tut nichts, Dialog „Bremsen“ (Notstromreserve ist Pflicht, leer = die von Laden & Halten), Probelauf
// „Nur beobachten“ (Reserve „würde 12“, dann „würde 5“, alles nur im Schatten), ganzer Ablauf aktiv (Reserve 5 → 12 %,
// Ladestand steigt, zurück auf 5 %), Reserve im Eingriff umgestellt (1.x B-263: bremst neu), Stufen-Helfer auf „Aus“ löst, 2.0 beim Bremsen ausgeschaltet (Hinweis „niemand
// stellt die Reserve zurück“, wieder „Aktiv“ löst beim Start), handgeschriebene alte Entlade-Bremse an (nur beobachten,
// Hinweis). Zum Schluss derselbe Ablauf mit dem Blueprint von 1.x: gleiche Schreibvorgänge und gleiches Logbuch wie 2.0.
// Steuerung, Laden & Halten und Lade-Bremse von 2.0 bleiben aus. Frischer Ordner nötig (ohne Laden & Halten). Dauert
// etwa 40 Minuten (Auslöser nach 60 s und 120 s).
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";

// Blueprints von 1.x aus einem festen Commit, nie aus dem Arbeitsbaum (dort arbeitet der Tab „Entwicklung“)
const BP_COMMIT = process.env.BP_COMMIT || "4d2dc37"; // Paket 1.79.7
const bp1x = (n) => execFileSync("git", ["-C", path.join("..", "ha-byd-hvs-hvm-logger"), "show", `${BP_COMMIT}:blueprints/automation/${n}`]);

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200";
const NEU = "byd_hvs_manager";
const dir = process.argv[2];
if (!dir) { console.error("Ordner des Wegwerf-HA fehlt"); process.exit(2); }
let ok = 0, fail = 0;
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} ${name}${info !== "" ? `  (${info})` : ""}`); return cond; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
// leer = das Feld fehlt (so schickt es die Oberfläche; ein leerer Text ist für HA 2026.12 keine gültige Entität)
const ohne = (o, k) => { const x = { ...o }; delete x[k]; return x; };
const J = (x) => JSON.stringify(x);

async function verbinden() {
  for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 180) process.exit(2); await sleep(1000); }
  const h = await haTest(dir);
  for (let i = 0; i < 120; i++) { if ((await h.callWS({ type: "get_config" })).state === "RUNNING") break; await sleep(1000); }
  return h;
}
const ha = await verbinden();
const svc = (domain, service, service_data = {}) => ha.callWS({ type: "call_service", domain, service, service_data });
const zustand = async (id) => (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id === id);
const wert = async (id) => (await zustand(id))?.state;
const bis = async (fn, ms = 15000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { const v = await fn(); if (v) return v; await sleep(300); } return null; };
const geschrieben = async () => ((await zustand("sensor.nachbau_wr_schreiben")) || { attributes: { liste: [] } }).attributes.liste;
const nachbau = (d) => svc("fronius_modbus", "nachbau_setzen", d);
const logbuch = async (seit) => (await ha.callWS({ type: "logbook/get_events", start_time: seit })).map((e) => e.message || "");
const haJetzt = async () => (await (await ha.fetchWithAuth("/api/template", { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ template: "{{ utcnow().isoformat() }}" }) })).text()).trim();

const SM = "select.nachbau_wr_speicher_steuermodus", NL = "number.nachbau_wr_netz_ladeleistung";
const NE = "number.nachbau_wr_netz_entladeleistung", SOC = "sensor.nachbau_wr_ladestand", RES = "number.nachbau_wr_notstromreserve";
const MODUS = "input_select.akku_modus", STUFE = "input_select.akku_entlade_bremse", EINGRIFF = "input_boolean.akku_entlade_bremse_eingriff";
const MERKER = "input_text.akku_entlade_bremse_merker", WERTE = "input_text.akku_entlade_bremse_werte";
const HALTEN = "input_boolean.akku_laden_halten", KALIB = "input_boolean.akku_kalibrierhilfe_eingriff";
const ZMIN = "sensor.test_zelle_min", LEISTUNG = "sensor.test_akku_leistung", ZNR = "sensor.test_zelle_min_nr", ZJM = "sensor.test_zellen_je_modul";

// ---- Vorbereitung: 1.x aus, Eintrag, Helfer wie in 1.x, Nachbau ----
for (const alt of await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_logger" })) {
  if (!alt.disabled_by) await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
}
const eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);
const diagAlle = async () => (await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${eintrag.entry_id}`)).json()).data;
const diag = async () => (await diagAlle()).entlade_bremse;

const HELFER = [
  ["input_select", { name: "akku_modus", options: ["Automatik", "Laden aus Netz", "Entladen"] }],
  ["input_select", { name: "akku_entlade_bremse", options: ["Aus", "Nur beobachten", "Aktiv"] }],
  ["input_boolean", { name: "akku_entlade_bremse_eingriff" }],
  ["input_text", { name: "akku_entlade_bremse_merker", max: 255 }],
  ["input_text", { name: "akku_entlade_bremse_werte", max: 255 }],
  ["input_boolean", { name: "akku_laden_halten" }],
  ["input_boolean", { name: "akku_kalibrierhilfe_eingriff" }],
];
for (const [dom, cfg] of HELFER) {
  if (!(await zustand(`${dom}.${cfg.name}`))) await ha.callWS({ type: `${dom}/create`, ...cfg });
}
check("Helfer wie in 1.x da", (await bis(async () => (await zustand(STUFE)) && (await zustand(MERKER)) && (await zustand(EINGRIFF))
  && (await zustand(KALIB)), 10000)) !== null);
const sensor = (id, v, unit) => ha.fetchWithAuth(`/api/states/${id}`, { method: "POST", headers: { "Content-Type": "application/json" },
  body: J({ state: String(v), attributes: unit ? { unit_of_measurement: unit } : {} }) });
const zelle = (v) => sensor(ZMIN, v, "V");
await sensor(ZNR, 40);
await sensor(ZJM, 32);
await sensor(LEISTUNG, 800, "W");
await zelle(3.10);

async function optionen(schritt, eingabe) {
  let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: schritt });
  if (f.type !== "form") return f;
  return ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, eingabe);
}
const WR = { st_steuermodus: SM, st_netz_laden: NL, st_netz_entladen: NE, st_soc: SOC };
const steuerung = (stufe, wr = WR) => optionen("steuerung", { steuerung_stufe: stufe, steuerung_ziel: "mobile_app_testhandy", wechselrichter: wr, helfer: {},
  erweitert: { st_opt_auto: "auto", st_opt_laden: "charge_from_grid", st_opt_entladen: "discharge_to_grid", st_opt_sperren: "block_discharging" } });
const EIGEN = { eb_zelle_min: ZMIN, eb_leistung: LEISTUNG, eb_reserve: RES, eb_zelle_nr: ZNR, eb_zellen: ZJM, eb_schwelle: 3.0, eb_max_soc: 25,
  eb_ausnahme_tage: 14 };
const bremsen = (stufe, eigen = EIGEN) => optionen("bremsen", { lade_bremse: { lade_bremse_stufe: "aus" },
  entlade_bremse: { entlade_bremse_stufe: stufe, ...eigen }, lade_grenze: { lade_grenze_stufe: "aus" } });
const BP = path.join(dir, "blueprints", "automation", "test");
const automation = async (id, cfg) => (await ha.fetchWithAuth(`/api/config/automation/config/${id}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: J(cfg) })).status;
const issue = async (id) => (await ha.callWS({ type: "repairs/list_issues" })).issues.find((i) => i.domain === NEU && i.issue_id === id);
// Alte Automation sicher einschalten (nach einem Start steht vorher ein Platzhalter da)
const automationAn = async (eid, id) => {
  let erster, n = 0;
  const s = await bis(async () => {
    const x = await zustand(eid);
    if (erster === undefined) erster = x ? `${x.state}${x.attributes?.restored ? " (Platzhalter)" : ""}${x.attributes?.id ? "" : " ohne id"}` : "fehlt";
    if (!x || x.attributes?.id !== id || x.state === "unavailable") return null;
    if (x.state !== "on") { n++; await svc("automation", "turn_on", { entity_id: eid }); return null; }
    return x;
  }, 30000);
  console.log(`  (${eid}: zuerst ${erster}, ${n}× eingeschaltet)`);
  return s;
};
// Logbuch-Zeilen der Bremse (ohne die „würde …“ des Treibers), für den Vergleich mit 1.x
const bremsZeilen = (log) => log.filter((m) => /^(bremst|gelöst|würde bremsen|nichts zu tun|lässt leer|aufgeräumt|Achtung|Notstromreserve ließ)/.test(m));
const reserveWerte = async () => (await geschrieben()).filter((x) => x[0] === "notstromreserve").map((x) => Number(x[1]));
// Nach dem Lösen bleibt der Merker mindestens 5 Minuten stehen (1.x B-239): Kommt die angehobene Reserve verspätet an, räumt der Takt sie weg
const merkerSteht = async () => { try { const x = JSON.parse(await wert(MERKER)); return x.v === 5 && x.g === 12; } catch { return false; } };
const istReserve = async (v) => Number(await wert(RES)) === v;

async function ruhe() {  // alles zurück: Zelle gut, Ladestand 12 %, Entladen 800 W, Reserve 5 %, Merker leer
  await zelle(3.10);
  await sensor(LEISTUNG, 800, "W");
  await svc("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
  await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
  await svc("input_boolean", "turn_off", { entity_id: EINGRIFF });
  await svc("input_boolean", "turn_off", { entity_id: HALTEN });
  await svc("input_boolean", "turn_off", { entity_id: KALIB });
  await svc("input_text", "set_value", { entity_id: MERKER, value: "" });
  await nachbau({ fehler: false, weg: false, modus: "auto", soc: 12 });
  await svc("number", "set_value", { entity_id: RES, value: 5 });
  await sleep(1500);
  await nachbau({ liste_leeren: true });
}

// sauber anfangen
await ha.fetchWithAuth("/api/config/automation/config/test_alte_entlade_bremse", { method: "DELETE" });
await ha.fetchWithAuth("/api/config/automation/config/test_hand_entlade_bremse", { method: "DELETE" });
await steuerung("aus");
await bremsen("aus");
await ruhe();

// ---- 1) Stufe „aus“: nichts läuft ----
let d = await diag();
check("Stufe aus: Entlade-Bremse läuft nicht", d && d.laeuft === false && d.stufe === "aus", J(d));
await zelle(2.98);
await sleep(70000);
check("Stufe aus: kein Schreiben", (await geschrieben()).length === 0 && (await istReserve(5)) && (await wert(EINGRIFF)) === "off", J(await geschrieben()));
await ruhe();

// ---- 2) Dialog „Bremsen“: Notstromreserve ist Pflicht ----
let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
check("Menü hat „Bremsen“", (f.menu_options || []).includes("bremsen"), J(f.menu_options));
await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "allgemein" }).catch(() => null);
let r = await bremsen("aktiv", ohne(EIGEN, "eb_reserve"));
check("Dialog: ohne Notstromreserve Fehler", r.type === "form" && r.errors?.base === "entlade_bremse_unvollstaendig", J(r.errors));
r = await bremsen("aus", ohne(EIGEN, "eb_reserve"));
check("Dialog: Stufe aus geht auch ohne Notstromreserve", r.type === "create_entry", J(r.errors));

// ---- 3) Probelauf „Nur beobachten“: Reserve „würde 12“, dann „würde 5“, nur im Schatten ----
check("Dialog: Entlade-Bremse beobachten", (await bremsen("beobachten")).type === "create_entry");
await sleep(1500);
d = await diag();
check("Beobachten: läuft, wirksam beobachten", d.laeuft && d.wirksam === "beobachten", J(d));
const t3 = await haJetzt();
await zelle(2.98);
const wuerdeRes = (log) => log.filter((m) => m.startsWith("Nur beobachten – würde Nachbau WR Notstromreserve auf"));
await bis(async () => wuerdeRes(await logbuch(t3)).length >= 1, 90000);
let log = await logbuch(t3);
check("Probelauf: „würde Notstromreserve auf 12“", J(wuerdeRes(log)) === J(["Nur beobachten – würde Nachbau WR Notstromreserve auf „12“ stellen"]),
  J(log.filter((m) => m.startsWith("Nur beobachten"))));
await zelle(3.10);
await nachbau({ soc: 15 });
await bis(async () => wuerdeRes(await logbuch(t3)).length >= 2, 150000);
log = await logbuch(t3);
check("Probelauf: Lösen „würde Notstromreserve auf 5“", J(wuerdeRes(log)) === J(["Nur beobachten – würde Nachbau WR Notstromreserve auf „12“ stellen",
  "Nur beobachten – würde Nachbau WR Notstromreserve auf „5“ stellen"]), J(wuerdeRes(log)));
check("Probelauf: Wechselrichter und Helfer unberührt", (await geschrieben()).length === 0 && (await istReserve(5))
      && (await wert(EINGRIFF)) === "off" && (await wert(MERKER)) === "",
      J({ wr: await geschrieben(), merker: await wert(MERKER), eingriff: await wert(EINGRIFF) }));
await bremsen("aus");
await ruhe();

// ---- 4) Aktiv: Reserve 5 → 12 %, Ladestand steigt, zurück auf 5 % ----
check("Dialog: Entlade-Bremse aktiv", (await bremsen("aktiv")).type === "create_entry");
await sleep(1500);
d = await diag();
check("Aktiv: wirksam aktiv", d.wirksam === "aktiv", J(d));
const t4 = await haJetzt();
await zelle(2.98);
check("Aktiv: Reserve 12 %, Eingriff an", (await bis(async () => (await istReserve(12)) && (await wert(EINGRIFF)) === "on", 90000)) !== null,
  J({ res: await wert(RES), eingriff: await wert(EINGRIFF) }));
let m = {};
try { m = JSON.parse(await wert(MERKER)); } catch { /* leer */ }
check("Aktiv: Merker {v: 5, g: 12, t}", m.v === 5 && m.g === 12 && typeof m.t === "number", await wert(MERKER));
await zelle(3.10);
await nachbau({ soc: 15 });
check("Lösen: Reserve 5 %, Eingriff aus, Merker bleibt noch stehen", (await bis(async () => (await istReserve(5)) && (await wert(EINGRIFF)) === "off"
  && (await merkerSteht()), 150000)) !== null, J({ res: await wert(RES), eingriff: await wert(EINGRIFF), merker: await wert(MERKER) }));
await sleep(1500);
const liste4 = await geschrieben();
check("Schreibvorgänge: Reserve 12, dann 5", J(await reserveWerte()) === J([12, 5]), J(liste4));
const log4 = bremsZeilen(await logbuch(t4));
check("Logbuch: „bremst: Notstromreserve 5 → 12 % · tiefste Zelle M2.8 2.980 V · Entladen 0.8 kW · Ladestand 12 %“",
  log4[0] === "bremst: Notstromreserve 5 → 12 % · tiefste Zelle M2.8 2.980 V · Entladen 0.8 kW · Ladestand 12 %", J(log4));
check("Logbuch: „gelöst (Ladestand 15 % – wieder über der Reserve) · Notstromreserve wieder 5 % · tiefste Zelle M2.8 3.100 V“",
  log4[log4.length - 1] === "gelöst (Ladestand 15 % – wieder über der Reserve) · Notstromreserve wieder 5 % · tiefste Zelle M2.8 3.100 V", J(log4));
check("der nächste 10-min-Takt nach 5 Minuten leert den Merker, Reserve bleibt 5 %", (await bis(async () => (await wert(MERKER)) === "", 960000)) !== null && (await istReserve(5))
  && J(await reserveWerte()) === J([12, 5]), J({ merker: await wert(MERKER), wr: await reserveWerte() }));
await ruhe();

// ---- 4b) Jemand stellt die Reserve im Eingriff um (1.x B-263): Der nächste 10-min-Takt bremst neu, am Ende gilt der neue Wert ----
async function umgestellt() {  // derselbe Ablauf für 2.0 und 1.x; gibt Merker und Schreibvorgänge zurück
  const s = {};
  await zelle(2.98);
  s.gebremst = (await bis(async () => (await istReserve(12)) && (await wert(EINGRIFF)) === "on", 90000)) !== null;
  await sleep(3000);
  await svc("number", "set_value", { entity_id: RES, value: 8 });
  s.acht = (await bis(async () => istReserve(8), 10000)) !== null;
  s.wieder = (await bis(async () => istReserve(12), 780000)) !== null;
  await sleep(2000);
  try { const x = JSON.parse(await wert(MERKER)); s.v = x.v; s.g = x.g; } catch { s.v = await wert(MERKER); }
  await zelle(3.10);
  await nachbau({ soc: 15 });
  s.frei = (await bis(async () => (await istReserve(8)) && (await wert(EINGRIFF)) === "off", 150000)) !== null;
  await sleep(1500);
  s.reserven = await reserveWerte();
  return s;
}
const t4b = await haJetzt(), s4b = await umgestellt(), log4b = bremsZeilen(await logbuch(t4b));
check("Reserve im Eingriff auf 8 %: bremst neu, Merker nennt 8 %, löst auf 8 %", J(s4b) === J({ gebremst: true, acht: true, wieder: true, v: 8, g: 12, frei: true,
  reserven: [12, 8, 12, 8] }), J(s4b));
check("Logbuch nennt den Grund", log4b.some((x) => x.startsWith("bremst: Notstromreserve 8 → 12 % · die Reserve wurde im Eingriff umgestellt")), J(log4b));
await ruhe();

// ---- 5) Stufen-Helfer auf „Aus“ während des Eingriffs: löst sofort ----
const t5 = await haJetzt();
await zelle(2.98);
await bis(async () => (await istReserve(12)) && (await wert(EINGRIFF)) === "on", 90000);
await sleep(3000);
await svc("input_select", "select_option", { entity_id: STUFE, option: "Aus" });
check("Helfer „Aus“: gelöst", (await bis(async () => (await istReserve(5)) && (await wert(EINGRIFF)) === "off", 15000)) !== null, await wert(RES));
// das Logbuch kommt aus der Datenbank (bis ~1 s nach dem Schreiben): darauf warten
check("Logbuch „gelöst (Stufe „Aus“) · Notstromreserve wieder 5 %“", (await bis(async () => (await logbuch(t5)).some((x) => x.startsWith("gelöst (Stufe „Aus“) · Notstromreserve wieder 5 %")), 15000)) !== null,
  J(bremsZeilen(await logbuch(t5))));
await ruhe();

// ---- 6) 2.0 beim Eingriff ausgeschaltet: Hinweis „niemand stellt die Reserve zurück“; wieder „Aktiv“ löst beim Start ----
await zelle(2.98);
await bis(async () => (await istReserve(12)) && (await wert(EINGRIFF)) === "on", 90000);
await sleep(3000);
await bremsen("aus");
await sleep(5000);
check("2.0 aus: Reserve bleibt oben", (await istReserve(12)) && (await wert(EINGRIFF)) === "on", await wert(RES));
const i6 = await bis(async () => issue("entlade_bremse_haengt"), 120000);
check("Hinweis „Entlade-Bremse: niemand stellt die Reserve zurück“", !!i6, J((await diagAlle()).hinweise));
await zelle(3.10);
await nachbau({ soc: 15 });
await bremsen("aktiv");
check("wieder aktiv: beim Start gelöst", (await bis(async () => (await istReserve(5)) && (await wert(EINGRIFF)) === "off", 20000)) !== null, await wert(RES));
check("wieder aktiv: Hinweis weg", (await bis(async () => !(await issue("entlade_bremse_haengt")), 60000)) !== null);
await ruhe();

// ---- 7) Handgeschriebene alte Entlade-Bremse an: 2.0 beobachtet, Hinweis unter „Reparaturen“ ----
check("handgeschriebene Entlade-Bremse angelegt", (await automation("test_hand_entlade_bremse", { alias: "Test Hand Entlade-Bremse",
  triggers: [{ trigger: "state", entity_id: ZMIN }], conditions: [{ condition: "template", value_template: "{{ false }}" }],
  actions: [{ action: "input_text.set_value", target: { entity_id: MERKER }, data: { value: "" } }] })) === 200);
const HAND = "automation.test_hand_entlade_bremse";
check("handgeschriebene an", (await automationAn(HAND, "test_hand_entlade_bremse")) !== null, J(await zustand(HAND)));
check("handgeschriebene an: 2.0 wirksam beobachten", (await bis(async () => { const x = await diag(); return x.wirksam === "beobachten" && x.alte_an === 1; }, 10000)) !== null,
  J(await diag()));
const i7 = await bis(async () => issue("entlade_bremse_doppelt"), 200000);
check("Hinweis „Entlade-Bremse läuft noch“", !!i7, J((await diagAlle()).hinweise));
check("Hinweis nennt die handgeschriebene", ((await issue("entlade_bremse_doppelt"))?.translation_placeholders?.entlade_bremse_links || "").includes(HAND));
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "bremsen" });
check("Dialog nennt sie („Gerade eingeschaltet“)", (f.description_placeholders?.alte_eb || "").includes(HAND), J(f.description_placeholders));
await svc("automation", "turn_off", { entity_id: HAND });
check("handgeschriebene aus: Hinweis weg", (await bis(async () => !(await issue("entlade_bremse_doppelt")), 30000)) !== null);
check("handgeschriebene aus: wirksam aktiv", (await diag()).wirksam === "aktiv", J(await diag()));
await ha.fetchWithAuth("/api/config/automation/config/test_hand_entlade_bremse", { method: "DELETE" });

// ---- 8) Derselbe Ablauf wie 4) mit dem Blueprint von 1.x: gleiche Schreibvorgänge, gleiches Logbuch ----
await bremsen("aus");
fs.mkdirSync(BP, { recursive: true });
fs.writeFileSync(path.join(BP, "fronius_akku_entlade_bremse.yaml"), bp1x("fronius_akku_entlade_bremse.yaml"));
await svc("automation", "reload");
const EIN = { cell_min_entity: ZMIN, power_entity: LEISTUNG, soc_entity: SOC, cell_min_no_entity: ZNR, cells_per_module_entity: ZJM,
  last_empty_entity: "sensor.test_leer_gibt_es_nicht", backup_entities: [], grid_status_entities: [], stage_entity: STUFE,
  active_entity: EINGRIFF, memo_entity: MERKER, values_entity: WERTE, mode_entity: MODUS, hold_entity: HALTEN, cal_active_entity: KALIB,
  reserve_entity: RES, stop_voltage: 3.0, max_soc: 25, exception_days: 14 };
check("alte Entlade-Bremse angelegt", (await automation("test_alte_entlade_bremse", { alias: "Test alte Entlade-Bremse",
  use_blueprint: { path: "test/fronius_akku_entlade_bremse.yaml", input: EIN } })) === 200);
const ALT = "automation.test_alte_entlade_bremse";
check("alte Entlade-Bremse an", (await automationAn(ALT, "test_alte_entlade_bremse")) !== null, J(await zustand(ALT)));
await ruhe();
const t8 = await haJetzt();
await zelle(2.98);
await bis(async () => (await istReserve(12)) && (await wert(EINGRIFF)) === "on", 90000);
await zelle(3.10);
await nachbau({ soc: 15 });
check("1.x: gelöst, Merker bleibt noch stehen wie in 2.0", (await bis(async () => (await istReserve(5)) && (await wert(EINGRIFF)) === "off" && (await merkerSteht()), 150000)) !== null, await wert(MERKER));
await sleep(1500);
check("1.x: gleiche Schreibvorgänge wie 2.0", J(await geschrieben()) === J(liste4), J(await geschrieben()));
check("1.x: gleiches Logbuch wie 2.0", J(bremsZeilen(await logbuch(t8))) === J(log4), J({ bp: bremsZeilen(await logbuch(t8)), neu: log4 }));
await ruhe();
const t8b = await haJetzt(), s8b = await umgestellt(), log8b = bremsZeilen(await logbuch(t8b));
check("1.x: Reserve umgestellt, gleicher Ablauf wie 2.0", J(s8b) === J(s4b), J({ bp: s8b, neu: s4b }));
check("1.x: Reserve umgestellt, gleiches Logbuch wie 2.0", J(log8b) === J(log4b), J({ bp: log8b, neu: log4b }));
await svc("automation", "turn_off", { entity_id: ALT });
await ruhe();

// ---- aufräumen ----
await ha.fetchWithAuth("/api/config/automation/config/test_alte_entlade_bremse", { method: "DELETE" });
fs.rmSync(path.join(BP, "fronius_akku_entlade_bremse.yaml"), { force: true });
await svc("automation", "reload");
await bremsen("aus");
ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
