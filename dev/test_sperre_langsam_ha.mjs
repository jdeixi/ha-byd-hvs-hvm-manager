// Entladesperre von „Laden & Halten“ an einem Wechselrichter, der jeden Befehl erst nach 4 s annimmt (Z-125):
// 1. Normal: Am Ziel sperrt die Akku-Steuerung direkt, die Sperre bleibt.
// 2. „Laden & Halten“ endet, während die Sperre gerade geschrieben wird: Sie darf nicht stehen bleiben.
// 3. … und wird gleich wieder eingeschaltet: Die neue Sperre darf kein spätes „auto“ mehr aufheben.
// Wegwerf-HA wie test_halten_ha.mjs (Nachbau fronius_modbus, nach test_einrichten.mjs):  node dev/test_sperre_langsam_ha.mjs <Ordner>
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", NEU = "byd_hvs_manager", dir = process.argv[2];
if (!dir) { console.error("Ordner fehlt"); process.exit(2); }
let ok = 0, fail = 0;
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} ${name}${info !== "" ? `  (${info})` : ""}`); return cond; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const J = (x) => JSON.stringify(x);
for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 180) process.exit(2); await sleep(1000); }
const ha = await haTest(dir);
for (let i = 0; i < 120; i++) { if ((await ha.callWS({ type: "get_config" })).state === "RUNNING") break; await sleep(1000); }
const svc = (domain, service, service_data = {}) => ha.callWS({ type: "call_service", domain, service, service_data });
const zustand = async (id) => (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id === id);
const wert = async (id) => (await zustand(id))?.state;
const bis = async (fn, ms = 15000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { const v = await fn(); if (v) return v; await sleep(200); } return null; };
const geschrieben = async () => ((await zustand("sensor.nachbau_wr_schreiben"))?.attributes.liste || []).filter((x) => x[0] === "steuermodus").map((x) => x[1]);
const nachbau = (d) => svc("fronius_modbus", "nachbau_setzen", d);

const SM = "select.nachbau_wr_speicher_steuermodus", SOC = "sensor.nachbau_wr_ladestand", RES = "number.nachbau_wr_notstromreserve";
const MODUS = "input_select.akku_modus", HALTEN = "input_boolean.akku_laden_halten", BIS = "input_datetime.akku_halten_bis";
const MERKER = "input_boolean.akku_halten_sperre_eingriff", SPERRE = "block_discharging";

for (const alt of await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_logger" })) {
  if (!alt.disabled_by) await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
}
const eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);
for (const [dom, cfg] of [
  ["input_select", { name: "akku_modus", options: ["Automatik", "Laden aus Netz", "Entladen"] }],
  ["input_number", { name: "akku_ladeleistung", min: 500, max: 12800, step: 100 }], ["input_number", { name: "akku_ziel_ladestand", min: 10, max: 100, step: 5 }],
  ["input_number", { name: "akku_hochstdauer", min: 0.5, max: 12, step: 0.5 }], ["input_datetime", { name: "akku_steuerung_ende", has_date: true, has_time: true }],
  ["input_boolean", { name: "akku_laden_halten" }], ["input_boolean", { name: "akku_halten_sperre_eingriff" }], ["input_boolean", { name: "akku_bremse_eingriff" }],
  ["input_boolean", { name: "akku_halten_ladesperre" }], ["input_datetime", { name: "akku_halten_bis", has_date: true, has_time: true }],
  ["input_number", { name: "akku_halten_reserve_vorher", min: 0, max: 100, step: 1, mode: "box" }], ["input_text", { name: "akku_halten_werte", max: 255 }]]) {
  if (!(await zustand(`${dom}.${cfg.name}`))) await ha.callWS({ type: `${dom}/create`, ...cfg });
}
await bis(async () => (await zustand(MODUS)) && (await zustand(BIS)), 10000);
for (const [e, v] of [["akku_ladeleistung", 2500], ["akku_ziel_ladestand", 60], ["akku_hochstdauer", 1], ["akku_halten_reserve_vorher", 0]]) {
  await svc("input_number", "set_value", { entity_id: `input_number.${e}`, value: v });
}
async function optionen(schritt, eingabe) {
  let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: schritt });
  return f.type !== "form" ? f : ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, eingabe);
}
let r = await optionen("steuerung", { steuerung_stufe: "aktiv", steuerung_ziel: "mobile_app_testhandy", helfer: {},
  wechselrichter: { st_steuermodus: SM, st_netz_laden: "number.nachbau_wr_netz_ladeleistung", st_netz_entladen: "number.nachbau_wr_netz_entladeleistung", st_soc: SOC },
  erweitert: { st_opt_auto: "auto", st_opt_laden: "charge_from_grid", st_opt_entladen: "discharge_to_grid", st_opt_sperren: SPERRE } });
check("Akku-Steuerung „Aktiv“", r.type === "create_entry", `${r.type} ${J(r.errors || {})}`);
r = await optionen("laden_halten", { halten_stufe: "aktiv", entitaeten: { lh_reserve: RES }, notstrom: {},
  erweitert: { lh_netzladen: true, lh_sperre: true, lh_max_tage: 3, lh_reserve_max: 95, lh_vorzeichen: "discharge" }, ladesperre: { ladesperre_stufe: "aus" } });
check("Laden & Halten „Aktiv“, hält über die Entladesperre", r.type === "create_entry", `${r.type} ${J(r.errors || {})}`);

/** Zurück auf Anfang, dann mit langsamem Wechselrichter laden bis kurz vor das Ziel. */
async function laden() {
  await svc("input_boolean", "turn_off", { entity_id: HALTEN });
  await nachbau({ verzoegern: {}, soc: 40 });
  await svc("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
  await sleep(8000);
  await nachbau({ modus: "auto" });
  // Der Abgleich alle 5 min setzte eine fehlende Sperre neu und verdeckte den Fehler: genug Abstand halten (Fall dauert rund 100 s)
  while (Date.now() / 1000 % 300 > 170 || Date.now() / 1000 % 300 < 5) await sleep(1000);
  await nachbau({ verzoegern: { steuermodus: 4 }, liste_leeren: true });
  await svc("input_datetime", "set_datetime", { entity_id: BIS, timestamp: Math.floor(Date.now() / 1000) + 7200 });
  await svc("input_boolean", "turn_on", { entity_id: HALTEN });
  return bis(async () => (await wert(SM)) === "charge_from_grid" && (await wert(MERKER)) === "on", 25000);
}
/** Beobachtet den Steuermodus `s` Sekunden. → Liste [Sekunde, Zustand] der Wechsel */
async function beobachten(s) {
  const t0 = Date.now(), l = [];
  while (Date.now() - t0 < s * 1000) { const w = await wert(SM); if (!l.length || l[l.length - 1][1] !== w) l.push([Math.round((Date.now() - t0) / 100) / 10, w]); await sleep(250); }
  return l;
}

// ---- 1) normal ----
check("1: lädt", !!(await laden()), await wert(SM));
await nachbau({ soc: 60.5 });
let v = await beobachten(50);
check("1: am Ziel gesperrt, die Sperre bleibt, nie „auto“", v[v.length - 1][1] === SPERRE && !v.some((x) => x[1] === "auto"), `${J(v)} ${J(await geschrieben())}`);

// ---- 2) endet, während die Sperre geschrieben wird ----
check("2: lädt", !!(await laden()), await wert(SM));
await nachbau({ soc: 60.5 });
await sleep(1500);
await svc("input_boolean", "turn_off", { entity_id: HALTEN });
v = await beobachten(60);
check("2: beendet, während die Sperre geschrieben wird: am Ende „auto“, Merker aus", v[v.length - 1][1] === "auto" && (await wert(MERKER)) === "off",
  `${J(v)} ${J(await geschrieben())} Merker ${await wert(MERKER)}`);

// ---- 3) … und gleich wieder eingeschaltet ----
for (const nach of [2, 4, 6]) {
  check(`3: lädt (wieder an nach ${nach} s)`, !!(await laden()), await wert(SM));
  await nachbau({ soc: 60.5 });
  await sleep(1500);
  await svc("input_boolean", "turn_off", { entity_id: HALTEN });
  await sleep(nach * 1000);
  await svc("input_boolean", "turn_on", { entity_id: HALTEN });
  v = await beobachten(70);
  const i = v.findIndex((x) => x[0] > 20), spaet = i < 0 ? [] : v.slice(i);
  check(`3: nach ${nach} s wieder an: die Sperre steht und bleibt`, v[v.length - 1][1] === SPERRE && !spaet.some((x) => x[1] !== SPERRE) && (await wert(MERKER)) === "on",
    `${J(v)} ${J(await geschrieben())}`);
}
await svc("input_boolean", "turn_off", { entity_id: HALTEN });
check("Laden & Halten aus: Steuermodus „auto“", !!(await bis(async () => (await wert(SM)) === "auto" && (await wert(MERKER)) === "off", 60000)), `${await wert(SM)}`);
await nachbau({ verzoegern: {}, soc: 40 });
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
