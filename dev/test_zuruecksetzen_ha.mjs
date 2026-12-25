// „Alles zurücksetzen“ der Integration (Z-046, Vorbild 1.x B-084) im Wegwerf-HA mit Nachbau fronius_modbus und den Helfern von 1.x.
//   sh dev/wegwerf_ha.sh <Ordner> start ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_zuruecksetzen_ha.mjs <Ordner>
// Prüft: Knopf da (Stand „bereit“), Notstrom sperrt (nichts geändert), ganzer Ablauf mit laufendem Laden & Halten (Reserve
// zurück ohne die 15 min von „nachholen“ – „aus“ zählt als Person), Stufen „Aktiv“ → „Aus“, Lade-Bremse, Lade-Grenze und
// Entlade-Bremse bleiben, „Nur beobachten“ bleibt, zweiter Druck „läuft schon“, Logbuch; Akku-Steuerung nur „Nur beobachten“:
// Wechselrichter weicht ab → nichts geschrieben, „nicht alles“; Akku-Steuerung „Aktiv“: nachgeholfen über ihren Treiber;
// WebSocket-Befehl liest den Stand; Netzladen nach Strompreis „Aktiv“ → Option „aus“; normaler Benutzer abgelehnt (Knopf und
// Befehl). Dauert etwa 10 Minuten.
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200";
const NEU = "byd_hvs_manager";
const dir = process.argv[2];
if (!dir) { console.error("Ordner des Wegwerf-HA fehlt"); process.exit(2); }
let ok = 0, fail = 0;
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} ${name}${info !== "" ? `  (${info})` : ""}`); return cond; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const J = (x) => JSON.stringify(x);

let ha;
for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 180) process.exit(2); await sleep(1000); }
for (let i = 0; ; i++) { try { ha = await haTest(dir); break; } catch (e) { if (i > 20) throw e; await sleep(3000); } }
for (let i = 0; i < 120; i++) { if ((await ha.callWS({ type: "get_config" })).state === "RUNNING") break; await sleep(1000); }
console.log("HA", (await ha.callWS({ type: "get_config" })).version);
const svc = (domain, service, service_data = {}) => ha.callWS({ type: "call_service", domain, service, service_data });
const nachbau = (d) => svc("fronius_modbus", "nachbau_setzen", d);
const geschrieben = async () => ((await zustand("sensor.nachbau_wr_schreiben")) || { attributes: { liste: [] } }).attributes.liste;
const zustand = async (id) => (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id === id);
// Uhr des Containers kann etwas abweichen, und der Recorder schreibt verzögert: 5 s früher anfangen, bis 15 s auf die Zeile warten
const logbuch = async (ms) => (await ha.callWS({ type: "logbook/get_events", start_time: new Date(ms - 5000).toISOString() }))
  .map((e) => `${e.name}: ${(e.message || "").replace(/\s+/g, " ")}`);
const logbuchMit = async (ms, re) => { let l = []; for (let i = 0; i < 15; i++) { l = await logbuch(ms); if (l.some((x) => re.test(x))) break; await sleep(1000); } return l; };

for (const alt of await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_logger" }))
  if (!alt.disabled_by) await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
const eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);

const RES = "number.nachbau_wr_notstromreserve", WR = "select.nachbau_wr_speicher_steuermodus";
const E = { modus: "input_select.akku_modus", halten: "input_boolean.akku_laden_halten", bis: "input_datetime.akku_halten_bis",
  vorher: "input_number.akku_halten_reserve_vorher", ziel: "input_number.akku_ziel_ladestand", res: RES, wr: WR,
  zp: "input_select.akku_zeitplan", voll: "input_select.akku_vollladen", winter: "input_select.akku_winter_schonung",
  lb: "input_select.akku_lade_bremse", lg: "input_select.akku_lade_grenze", eb: "input_select.akku_entlade_bremse" };
const STUFEN = ["Aus", "Nur beobachten", "Aktiv"];
for (const [dom, cfg] of [  // wie fronius-gen24/akku_steuerung_helfer.yaml von 1.x
  ["input_select", { name: "akku_modus", options: ["Automatik", "Laden aus Netz", "Entladen"] }],
  ["input_number", { name: "akku_ladeleistung", min: 500, max: 12800, step: 100, unit_of_measurement: "W" }],
  ["input_number", { name: "akku_ziel_ladestand", min: 10, max: 100, step: 5, unit_of_measurement: "%" }],
  ["input_number", { name: "akku_hochstdauer", min: 0.5, max: 12, step: 0.5, unit_of_measurement: "h" }],
  ["input_datetime", { name: "akku_steuerung_ende", has_date: true, has_time: true }],
  ["input_datetime", { name: "akku_handbetrieb_bis", has_date: true, has_time: true }],
  ["input_boolean", { name: "akku_laden_halten" }], ["input_boolean", { name: "akku_halten_sperre_eingriff" }],
  ["input_boolean", { name: "akku_bremse_eingriff" }], ["input_boolean", { name: "akku_halten_ladesperre" }],
  ["input_boolean", { name: "akku_ladesperre_eingriff" }],
  ["input_number", { name: "akku_halten_ziel_vorher", min: 0, max: 100, step: 1, mode: "box" }],
  ["input_number", { name: "akku_halten_reserve_vorher", min: 0, max: 100, step: 1, mode: "box" }],
  ["input_datetime", { name: "akku_halten_bis", has_date: true, has_time: true }],
  ["input_select", { name: "akku_zeitplan", options: STUFEN }], ["input_select", { name: "akku_vollladen", options: ["Aus", "Nur erinnern", "Aktiv"] }],
  ["input_select", { name: "akku_winter_schonung", options: STUFEN }], ["input_select", { name: "akku_lade_bremse", options: STUFEN }],
  ["input_select", { name: "akku_lade_grenze", options: STUFEN }], ["input_select", { name: "akku_entlade_bremse", options: STUFEN }],
  ["input_boolean", { name: "akku_vollladen_eingriff" }], ["input_boolean", { name: "akku_kalibrierhilfe_eingriff" }],
]) if (!(await zustand(`${dom}.${cfg.name}`))) await ha.callWS({ type: `${dom}/create`, ...cfg });
await sleep(1500);

const lage = async () => { const S = Object.fromEntries((await ha.callWS({ type: "get_states" })).map((x) => [x.entity_id, x.state]));
  return Object.fromEntries(Object.entries(E).map(([k, e]) => [k, S[e]])); };
const bis = async (fn, sek) => { const t0 = Date.now(); while (Date.now() - t0 < sek * 1000) { if (await fn()) return Math.round((Date.now() - t0) / 1000); await sleep(1000); } return -1; };
const waehle = (e, option) => svc("input_select", "select_option", { entity_id: e, option });
const zahl = (e, value) => svc("input_number", "set_value", { entity_id: e, value });
const zeit = (e, ms) => svc("input_datetime", "set_datetime", { entity_id: e, timestamp: Math.round(ms / 1000) });
const schalte = (e, an) => svc("input_boolean", an ? "turn_on" : "turn_off", { entity_id: e });
async function optionen(schritt, eingabe) {
  let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: schritt });
  return ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, eingabe);
}
const steuerung = (stufe) => optionen("steuerung", { steuerung_stufe: stufe, steuerung_ziel: "mobile_app_testhandy",
  wechselrichter: { st_steuermodus: WR, st_netz_laden: "number.nachbau_wr_netz_ladeleistung",
    st_netz_entladen: "number.nachbau_wr_netz_entladeleistung", st_soc: "sensor.nachbau_wr_ladestand" }, helfer: {},
  erweitert: { st_opt_auto: "auto", st_opt_laden: "charge_from_grid", st_opt_entladen: "discharge_to_grid", st_opt_sperren: "block_discharging" } });
const halten = (stufe) => optionen("laden_halten", { halten_stufe: stufe, entitaeten: { lh_reserve: RES }, notstrom: {},
  erweitert: { lh_netzladen: true, lh_sperre: false, lh_max_tage: 3, lh_reserve_max: 95, lh_vorzeichen: "discharge" },
  ladesperre: { ladesperre_stufe: "aus", ls_merker: "input_boolean.akku_ladesperre_eingriff",
    ls_ziel_vorher: "input_number.akku_halten_ziel_vorher", ls_opt_sperren: "block_charging" } });
const sensor = (id, v) => ha.fetchWithAuth(`/api/states/${id}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ state: String(v) }) });

// ---- Knopf ----
const knopf = (await ha.callWS({ type: "config/entity_registry/list" })).find((e) => e.platform === NEU && e.unique_id.endsWith("_zuruecksetzen"));
if (!check("Knopf „Alles zurücksetzen“ da", !!knopf, knopf ? knopf.entity_id : "fehlt")) process.exit(1);
const K = knopf.entity_id;
const stand = async () => ((await zustand(K)) || {}).attributes || {};
check("Stand vor dem ersten Druck: „bereit“", (await stand()).phase === "bereit", J(await stand()));
const druecken = async () => { try { await svc("button", "press", { entity_id: K }); return "ok"; } catch (e) { return String(e && (e.message || e.code || J(e))); } };
const fertig = async (sek) => (await bis(async () => !["laeuft"].includes((await stand()).phase), sek)) >= 0;

const ergebnis = await steuerung("aktiv"); const e2 = await halten("aktiv");
check("Akku-Steuerung und Laden & Halten „Aktiv“", ergebnis.type === "create_entry" && e2.type === "create_entry", `${ergebnis.type} ${e2.type}`);
await nachbau({ fehler: false, weg: false, soc: 40, modus: "auto" });
await waehle(E.modus, "Automatik"); await schalte(E.halten, false); await sleep(3000);
const reserve0 = +(await lage()).res;

// ---- 1) Notstrom sperrt (ohne eigene Liste: Suche wie die Karte) ----
await waehle(E.zp, "Aktiv");
await sensor("binary_sensor.test_backup_mode", "on");
const nf = await druecken();
check("Notstrom: Druck abgelehnt", nf !== "ok", nf);
await sleep(2000);
check("Notstrom: nichts geändert (Stufe Zeitplan bleibt „Aktiv“, Stand „bereit“)", (await lage()).zp === "Aktiv" && (await stand()).phase === "bereit");
await sensor("binary_sensor.test_backup_mode", "off");

// ---- 2) Ganzer Ablauf: Laden & Halten hält auf 40 %, Stufen gemischt ----
await zahl(E.ziel, 40); await zeit(E.bis, Date.now() + 2 * 3600e3); await schalte(E.halten, true);
const auf = await bis(async () => { const s = await lage(); return +s.res === 40 && +s.vorher >= 5 && s.modus === "Automatik"; }, 120);
await waehle(E.voll, "Aktiv"); await waehle(E.winter, "Nur beobachten");
for (const e of [E.lb, E.lg, E.eb]) await waehle(e, "Aktiv");
const vor = await lage();
check("Aufbau: Laden & Halten hält (Reserve 40 %), Zeitplan und Vollladen „Aktiv“", auf >= 0 && vor.halten === "on", J(vor));
const t0 = Date.now();
const d1 = await druecken();
check("Druck angenommen", d1 === "ok", d1);
const zurueck = await bis(async () => { const s = await lage(); return +s.res === reserve0 && +s.vorher < 5; }, 300);
check("Reserve zurück ohne „nachholen“ (unter 5 min – „aus“ zählt als Person)", zurueck >= 0, `${zurueck} s, Reserve ${(await lage()).res} statt ${reserve0}`);
check("Ablauf endet", await fertig(420), J(await stand()));
const s1 = await stand(), l1 = await lage();
check("Ergebnis „Zurückgesetzt“", ["fertig", "nachgeholfen"].includes(s1.phase), J(s1));
check("Laden & Halten aus, Modus „Automatik“, Wechselrichter „auto“", l1.halten === "off" && l1.modus === "Automatik" && l1.wr === "auto", J(l1));
check("Zeitplan und Vollladen „Aktiv“ → „Aus“", l1.zp === "Aus" && l1.voll === "Aus" && J(s1.gestellt) === J(["zp", "full"]), `${l1.zp} ${l1.voll} ${J(s1.gestellt)}`);
check("„Nur beobachten“ bleibt", l1.winter === "Nur beobachten", l1.winter);
check("Lade-Bremse, Lade-Grenze, Entlade-Bremse bleiben „Aktiv“", [l1.lb, l1.lg, l1.eb].every((x) => x === "Aktiv"), `${l1.lb} ${l1.lg} ${l1.eb}`);
check("Stand: lief „hold“, Notstrom-Quelle die Suche", (s1.lief || []).includes("hold") && s1.notstrom_quelle === "binary_sensor.test_backup_mode", J(s1));
const lb1 = await logbuchMit(t0, /: (Zurückgesetzt|Reset done)/);
check("Logbuch: gestartet (lief, Stufen vorher) und zurückgesetzt",
  lb1.some((x) => /(Zurücksetzen gestartet|Reset started).*(Laden & Halten|Charge & hold)/.test(x) && /Zeitplan Aktiv|Schedule Active/.test(x))
  && lb1.some((x) => /: (Zurückgesetzt|Reset done)/.test(x)), lb1.filter((x) => /zurück|Reset/i.test(x)).join(" | "));
check("Logbuch englisch: Stufen englisch (Active, Observe), kein deutscher Wert", !lb1.some((x) => /Reset started/.test(x)
  && (/ (Aus|Nur beobachten|Nur erinnern|Aktiv)(,|$)/.test(x) || !/Winter care Observe/.test(x))), lb1.filter((x) => /Reset started/.test(x)).join(" | "));
for (const e of [E.lb, E.lg, E.eb]) await waehle(e, "Aus");

// ---- 3) Akku-Steuerung „Nur beobachten“, Wechselrichter von außen gesperrt: nichts schreiben ----
await steuerung("beobachten");
await sleep(2000);
await nachbau({ modus: "block_discharging" }); await sleep(1500); await nachbau({ liste_leeren: true });
const t3 = Date.now();
check("Druck (Nur beobachten)", (await druecken()) === "ok");
const d2 = await druecken();  // dieser Ablauf dauert gut 60 s (wartet nach dem Nachhelfen)
check("Zweiter Druck während des Ablaufs: „läuft schon“", d2 !== "ok" && (await stand()).phase === "laeuft", d2);
check("Ablauf endet", await fertig(240), J(await stand()));
const s3 = await stand();
check("Ergebnis „nicht alles“, offen: Wechselrichter", s3.phase === "fehlgeschlagen" && J(s3.offen) === J(["inv"]), J(s3));
check("Nichts in den Wechselrichter geschrieben", (await geschrieben()).length === 0, J(await geschrieben()));
check("Wechselrichter bleibt, wie er war", (await lage()).wr === "block_discharging", (await lage()).wr);
const lb3 = await logbuchMit(t3, /Nicht alles zurückgesetzt|Not everything reset/);
check("Logbuch: „Nicht alles zurückgesetzt“, kein „würde“ vom Zurücksetzen", lb3.some((x) => /Nicht alles zurückgesetzt|Not everything reset/.test(x))
  && !lb3.some((x) => /^(Alles zurücksetzen|Reset everything):.*(würde|would)/.test(x)), lb3.filter((x) => /zurück|Reset|würde|would/i.test(x)).join(" | "));

// ---- 4) Akku-Steuerung „Aktiv“: nachhelfen über ihren Treiber ----
await steuerung("aktiv");
await sleep(2000);
await nachbau({ modus: "block_discharging" }); await sleep(1500); await nachbau({ liste_leeren: true });
check("Druck (Aktiv)", (await druecken()) === "ok");
check("Ablauf endet", await fertig(240), J(await stand()));
const s4 = await stand(), w4 = await geschrieben();
check("Ergebnis „Zurückgesetzt“, Wechselrichter „auto“", ["fertig", "nachgeholfen"].includes(s4.phase) && (await lage()).wr === "auto", J(s4));
check("Geschrieben hat 2.0 (Steuermodus auto)", J(w4).includes("auto"), `${J(w4)} · nachgeholfen: ${J(s4.nachgeholfen)}`);

// ---- 5) WebSocket-Befehl ----
const ws = await ha.callWS({ type: `${NEU}/zuruecksetzen` });
check("WebSocket: Stand des letzten Ablaufs", ws && ws.phase === s4.phase && ws.start === s4.start, J(ws));

// ---- 6) Netzladen nach Strompreis „Aktiv“ (lädt nicht): Option geht auf „aus“ ----
const pl = (await ha.callWS({ type: "config/entity_registry/list" })).find((e) => e.platform === NEU && e.unique_id === `${eintrag.entry_id}_preisladen_stufe`);
// Quellen wie in test_preisladen_ha; Fenster nachts und Prognose hoch: lädt nicht
await ha.fetchWithAuth("/api/states/sensor.test_strompreis", { method: "POST", headers: { "Content-Type": "application/json" },
  body: J({ state: "0.25", attributes: { unit_of_measurement: "€/kWh" } }) });
await ha.fetchWithAuth("/api/states/sensor.test_pv_heute", { method: "POST", headers: { "Content-Type": "application/json" },
  body: J({ state: "30", attributes: { unit_of_measurement: "kWh" } }) });
const r6 = await optionen("preisladen", { preisladen_stufe: "aktiv",
  quellen: { pl_preis: "sensor.test_strompreis", pl_prognose_heute: "sensor.test_pv_heute" },
  einstellungen: { pl_von: "03:00:00", pl_bis: "04:00:00", pl_stunden: 0.5, pl_ziel: 80, pl_prognose_max: 10, pl_abstand: 20 } });
check("Dialog „Netzladen nach Strompreis“ gespeichert", r6.type === "create_entry", J(r6.errors || r6.message || r6.type));
await sleep(3000);
check("Netzladen nach Strompreis „Aktiv“", (await zustand(pl.entity_id)).state === "aktiv", (await zustand(pl.entity_id)).state);
check("Druck (Strompreis)", (await druecken()) === "ok");
check("Ablauf endet", await fertig(240), J(await stand()));
const s6 = await stand();
check("Strompreis: Option „aus“, gestellt „preis“", (await zustand(pl.entity_id)).state === "aus" && (s6.gestellt || []).includes("preis")
  && ["fertig", "nachgeholfen"].includes(s6.phase), `${(await zustand(pl.entity_id)).state} ${J(s6)}`);
const pl2 = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
check("Eintrag danach geladen", pl2 && pl2.state === "loaded", pl2 && pl2.state);

// ---- 7) Nur Admins: Knopf und Befehl lehnen einen normalen Benutzer ab (Testbenutzer im Wegwerf-HA) ----
const un = `nutzer${Date.now()}`, pw = crypto.randomUUID();
const nu = await ha.callWS({ type: "config/auth/create", name: "Kein Admin", group_ids: ["system-users"], local_only: false });
await ha.callWS({ type: "config/auth_provider/homeassistant/create", user_id: nu.user.id, username: un, password: pw });
const jpost = async (p, b) => (await fetch(URL0 + p, { method: "POST", headers: { "Content-Type": "application/json" }, body: J(b) })).json();
let lf = await jpost("/auth/login_flow", { client_id: URL0 + "/", handler: ["homeassistant", null], redirect_uri: URL0 + "/" });
lf = await jpost(`/auth/login_flow/${lf.flow_id}`, { client_id: URL0 + "/", username: un, password: pw });
const tok = (await (await fetch(URL0 + "/auth/token", { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" },
  body: `grant_type=authorization_code&code=${lf.result}&client_id=${encodeURIComponent(URL0 + "/")}` })).json()).access_token;
if (check("Normaler Benutzer angemeldet", !!tok, J(lf).slice(0, 200))) {
  const vorher7 = await stand();
  const r7 = await fetch(URL0 + "/api/services/button/press", { method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${tok}` }, body: J({ entity_id: K }) });
  const t7 = await r7.text(); await sleep(2000);
  const nach7 = await stand();
  check("Knopf als normaler Benutzer: abgelehnt, nichts gestartet", !r7.ok && nach7.start === vorher7.start && nach7.phase === vorher7.phase,
    `${r7.status} ${t7.slice(0, 200)}`);
  const w7 = await new Promise((ok) => {
    const s = new WebSocket(URL0.replace("http", "ws") + "/api/websocket");
    s.onmessage = (e) => { const m = JSON.parse(e.data);
      if (m.type === "auth_required") s.send(J({ type: "auth", access_token: tok }));
      else if (m.type === "auth_ok") s.send(J({ id: 1, type: `${NEU}/zuruecksetzen`, starten: true }));
      else if (m.id === 1) { s.close(); ok(m); } };
    s.onerror = () => ok({ success: false, error: { code: "verbindung" } });
  });
  check("Befehl als normaler Benutzer: abgelehnt", w7 && w7.success === false && (await stand()).start === vorher7.start, J(w7));
}

// aufräumen
await steuerung("aus"); await halten("aus");
console.log(`${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
