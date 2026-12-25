// Kostal, Teststufe 3 „Nur beobachten“ im Wegwerf-HA gegen den Nachbau dev/nachbau/kostal_wr – der Weg eines Kostal-Testers:
// ohne fronius_modbus, Kostal im Dialog „Wechselrichter“, Helfer anlegen, in der Akku-Steuerung die trockenen
// Kostal-Steuer-Entitäten eintragen, Stufe „Nur beobachten“, Akku-Modus „Laden aus Netz“, Logbuch lesen.
//   OHNE_FM=1 SMA_WR=1 KOSTAL_WR=1 sh dev/wegwerf_ha.sh <Ordner> start ; node dev/test_kostal_beobachten_ha.mjs <Ordner>
// Prüft: trockene Entitäten je Art (SMA hat eigene, beim Wechsel auf Kostal weg), Dialog schlägt sie vor, lehnt fremde Entitäten von 2.0 und „Aktiv“
// ab; Logbuch „würde 1034 = −500 W, 1038 = 5227 W, 1040 = 5227 W schreiben“ (wie beim Steuern) samt Hinweis bei
// 1080 ≠ 2; von Hand gestellt dieselbe Zeile; Wechsel auf
// Fronius räumt die Verweise weg – und dass über den ganzen Test keine einzige Schreib-Anfrage am Nachbau ankam. Dazu:
// Helfer genau wie die Karte (Liste AKS_HELPERS aus akku-steuerung-card.js), „Sanftes Netzladen“ auf „Aktiv“ bleibt
// wirksam „beobachten“ (arbeitet mit dem trockenen Steuermodus), „Knöpfe“ auf „Aktiv“ bleibt „Aktiv“; keine Reparatur von
// 2.0; Neustart: trockene Entitäten wieder auf auto/0, Steuerung beobachtet weiter, nichts geschrieben. Nur Testdaten.
import fs from "node:fs";
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CONTAINER = process.env.HA_CONTAINER || "zwei-null-ha";
const NEU = "byd_hvs_manager", ADR = "127.0.0.1", PORT = 6502;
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
let ha = await verbinden();
const eintraege = (domain) => ha.callWS({ type: "config_entries/get", domain });
const dienst = (d, s, data = {}, antwort = false) => ha.callWS({ type: "call_service", domain: d, service: s, service_data: data, ...(antwort ? { return_response: true } : {}) });
const nachbau = async () => (await dienst("kostal_wr", "zustand", {}, true)).response;
const zustand = async (id) => (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id === id);
const wert = async (id) => (await zustand(id))?.state;
const bis = async (f, ms = 20000) => { const t = Date.now(); for (;;) { const v = await f(); if (v || Date.now() - t > ms) return v; await sleep(1000); } };
const haJetzt = async () => (await (await ha.fetchWithAuth("/api/template", { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ template: "{{ utcnow().isoformat() }}" }) })).text()).trim();
const logbuch = async (ab) => (await ha.callWS({ type: "logbook/get_events", start_time: ab })).map((x) => x.message || "");

check("Nachbau Kostal läuft", (await nachbau()) !== undefined);
await dienst("kostal_wr", "zuruecksetzen");
await dienst("kostal_wr", "setzen", { g1: true });  // wie beim Tester: G1, Batteriesteuerung intern (1080 = 0)
if (!(await eintraege("byd_hvs")).length) {
  const f = await ha.api("/api/config/config_entries/flow", { handler: "byd_hvs" });
  check("Nachbau byd_hvs eingerichtet", f.type === "create_entry", f.type);
  await sleep(3000);
}
await dienst("byd_hvs", "nachbau_setzen", { werte: { soc: 55 } });

// ---- 2.0 einrichten (ohne 1.x, ohne fronius_modbus) ----
let e = (await eintraege(NEU))[0];
if (!e) {
  const f = await ha.api("/api/config/config_entries/flow", { handler: NEU });
  const r = await ha.api(`/api/config/config_entries/flow/${f.flow_id}`, { abfrage_s: 0, bmslog_h: "0", akku_port: 8080 });
  check("2.0 eingerichtet", r.type === "create_entry", r.type);
}
const geladen = () => bis(async () => { const x = (await eintraege(NEU))[0]; return x && x.state === "loaded" ? x : null; }, 30000);
e = await geladen();
check("2.0 läuft", !!e);
check("ohne fronius_modbus (Weg eines Kostal-Testers)", !(await eintraege("fronius_modbus")).length);

async function dialog(schritt, eingabe) {
  const a = await ha.api("/api/config/config_entries/options/flow", { handler: e.entry_id });
  const b = await ha.api(`/api/config/config_entries/options/flow/${a.flow_id}`, { next_step_id: schritt });
  if (!eingabe) return b;
  return ha.api(`/api/config/config_entries/options/flow/${b.flow_id}`, eingabe);
}
const reg = async () => (await ha.callWS({ type: "config/entity_registry/list" })).filter((x) => x.platform === NEU);
const id = async (schluessel) => ((await reg()).find((x) => x.unique_id === `${e.entry_id}_${schluessel}`) || {}).entity_id;
const wrWahl = async (typ) => {
  const r = await dialog("wechselrichter", { wr_typ: typ, wr_host: ADR, wr_port: typ === "kostal" ? PORT : 502, wr_geraet: typ === "kostal" ? 71 : 3 });
  await sleep(4000);
  e = await geladen();
  return r;
};

// ---- SMA: eigene trockene Steuer-Entitäten (test_sma_beobachten_ha.mjs), keine von Kostal ----
let r = await wrWahl("sma");
check("SMA gewählt", r.type === "create_entry", r.type);
await bis(() => id("sma_probe"), 30000);
check("SMA: nur die trockenen SMA-Steuer-Entitäten", (await bis(() => id("sma_steuermodus"), 20000)) &&
  !(await reg()).some((x) => /_kostal_(steuermodus|netz_laden|netz_entladen)$/.test(x.unique_id)));

// ---- Kostal wählen: Probe, trockene Entitäten ----
r = await wrWahl("kostal");
check("Kostal gewählt", r.type === "create_entry", r.type);
const probeId = await bis(() => id("kostal_probe"), 30000);
const probe = await bis(async () => { const s = await zustand(probeId); return s && s.state === "bestanden" ? s : null; }, 60000);
check("Probe bestanden, Hinweis Steuerung nicht über Modbus", probe && J(probe.attributes.hinweise) === J(["steuerung_nicht_modbus"]),
  probe ? J(probe.attributes.hinweise) : "keine Probe");
const SM = await bis(() => id("kostal_steuermodus"), 20000);
check("Wechsel auf Kostal: SMA-Steuer-Entitäten weg", !(await reg()).some((x) => /_sma_(steuermodus|netz_laden|netz_entladen)$/.test(x.unique_id)));
const NL = await id("kostal_netz_laden"), NE = await id("kostal_netz_entladen");
check("trockene Entitäten angelegt, IDs enden wie bei fronius_modbus (Karten finden sie)", J([SM, NL, NE]) ===
  J(["select.kostal_speicher_steuermodus", "number.kostal_netz_ladeleistung", "number.kostal_netz_entladeleistung"]), J([SM, NL, NE]));
const sm0 = await zustand(SM);
check("Steuermodus: acht Werte wie fronius_modbus, steht auf „auto“", sm0 && sm0.state === "auto" && J(sm0.attributes.options) ===
  J(["auto", "pv_charge_limit", "discharge_limit", "charge_and_discharge_limit", "charge_from_grid", "discharge_to_grid", "block_discharging", "block_charging"]),
  sm0 ? `${sm0.state} ${J(sm0.attributes.options)}` : "fehlt");
const nl0 = await zustand(NL);
check("Netz-Ladeleistung: 0 W, max 10000", nl0 && Number(nl0.state) === 0 && nl0.attributes.max === 10000 && nl0.attributes.unit_of_measurement === "W",
  nl0 ? `${nl0.state} ${J(nl0.attributes)}` : "fehlt");

// ---- Helfer wie die Karte „Steuerung“ (Ansehen → Anlegen): dieselbe Liste wie die Karte ----
const karte = fs.readFileSync("custom_components/byd_hvs_manager/frontend/akku-steuerung-card.js", "utf8");
const HELFER = JSON.parse(karte.match(/const AKS_HELPERS = (\[.*?\]);\n/)[1]);
const vorhanden = new Set((await ha.callWS({ type: "get_states" })).map((x) => x.entity_id));
for (const [eid, , cfg] of HELFER) {
  const [dom, name] = eid.split(".");
  if (!vorhanden.has(eid)) await ha.callWS({ type: `${dom}/create`, ...cfg, name });
}
check(`Helfer der Karte angelegt (${HELFER.length})`, (await bis(async () => {
  const da = new Set((await ha.callWS({ type: "get_states" })).map((x) => x.entity_id)); return HELFER.every(([eid]) => da.has(eid));
}, 15000)) !== null);
const MODUS = "input_select.akku_modus";
check("Helfer da", (await bis(async () => (await zustand(MODUS)) && (await zustand("input_datetime.akku_steuerung_ende")), 10000)) !== null);
await dienst("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
await dienst("input_number", "set_value", { entity_id: "input_number.akku_ladeleistung", value: 500 });
await dienst("input_number", "set_value", { entity_id: "input_number.akku_ziel_ladestand", value: 60 });
await dienst("input_number", "set_value", { entity_id: "input_number.akku_hochstdauer", value: 1 });
check("Ladestand vom byd_hvs-Nachbau", (await wert("sensor.byd_state_of_charge")) === "55", await wert("sensor.byd_state_of_charge"));

// ---- Dialog „Akku-Steuerung“ ----
const leer = await dialog("steuerung");
const abschnitt = (leer.data_schema.find((k) => k.name === "wechselrichter") || {}).schema || [];
const vorschlag = (n) => ((abschnitt.find((k) => k.name === n) || {}).description || {}).suggested_value;
check("Dialog schlägt die trockenen Entitäten vor", vorschlag("st_steuermodus") === SM && vorschlag("st_netz_laden") === NL &&
  vorschlag("st_netz_entladen") === NE, J(abschnitt.map((k) => [k.name, (k.description || {}).suggested_value])));
const auswahl = ((abschnitt.find((k) => k.name === "st_steuermodus") || {}).selector || {}).entity || {};
check("Auswahl bietet nur den trockenen Steuermodus an", J(auswahl.include_entities) === J([SM]), J(auswahl));
const skript = ((leer.data_schema.find((k) => k.name === "erweitert") || {}).schema || []).find((k) => k.name === "steuerung_skript") || {};
check("Skript-Feld ohne leeren Vorschlag (sonst lehnt HA das Speichern in der Oberfläche ab)",
  !(skript.description && skript.description.suggested_value === ""), J(skript.description));
const WR = { st_steuermodus: SM, st_netz_laden: NL, st_netz_entladen: NE };
const eingabe = (stufe, wr = WR) => ({ steuerung_stufe: stufe, steuerung_ziel: "seitenleiste", wechselrichter: wr, helfer: {},
  erweitert: { st_opt_auto: "auto", st_opt_laden: "charge_from_grid", st_opt_entladen: "discharge_to_grid", st_opt_sperren: "block_discharging" } });
const bmsSelect = await id("bmslog_h");
r = await dialog("steuerung", eingabe("beobachten", { ...WR, st_steuermodus: bmsSelect }));
// abgelehnt schon von der Auswahl (nur die trockene Entität, 400) oder sonst von der eigenen Prüfung „steuer_fremd“
const abgelehnt = (x) => x.type !== "create_entry" && (x.errors?.base === "steuer_fremd" || J(x.errors || {}).includes("value must be one of"));
check("fremde Entität von 2.0 („BMS-Log lesen“) abgelehnt", abgelehnt(r), `${bmsSelect} ${r.type} ${J(r.errors)}`);
r = await dialog("steuerung", eingabe("beobachten", { ...WR, st_netz_laden: NE }));
check("trockene Entität in falscher Rolle abgelehnt", abgelehnt(r), `${r.type} ${J(r.errors)}`);
r = await dialog("steuerung", eingabe("aktiv"));
check("„Aktiv“ mit trockenen Entitäten abgelehnt", r.type === "form" && r.errors?.base === "steuer_trocken_aktiv", `${r.type} ${J(r.errors)}`);
r = await dialog("steuerung", eingabe("beobachten"));
check("„Nur beobachten“ gespeichert", r.type === "create_entry", `${r.type} ${J(r.errors || {})}`);
e = await geladen();
await sleep(2000);
const diagAlle = async () => (await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${e.entry_id}`)).json()).data;
const diag = async () => (await diagAlle()).steuerung;
let d = await diag();
check("Steuerung läuft, wirksam „beobachten“", d && d.laeuft && d.wirksam === "beobachten", J(d));

// ---- andere Funktionen auf „Aktiv“: nur wer mit den trockenen Entitäten arbeitet, bleibt beim Beobachten ----
const SANFT = { ns_stufe1_spannung: 3.4, ns_stufe1_leistung: 1200, ns_stufe2_spannung: 3.41, ns_stufe2_leistung: 600, ns_hinweis: 45 };
r = await dialog("netzladen_sanft", { sanft_stufe: "aktiv", einstellungen: SANFT, entitaeten: {} });
check("Sanftes Netzladen „Aktiv“ gespeichert", r.type === "create_entry", `${r.type} ${J(r.errors || {})}`);
e = await geladen();
r = await dialog("knoepfe", { knoepfe_stufe: "aktiv", kn_personen: [], kn_link: "" });
check("Knöpfe „Aktiv“ gespeichert", r.type === "create_entry", `${r.type} ${J(r.errors || {})}`);
e = await geladen();
await sleep(3000);
let alle = await diagAlle();
check("Sanftes Netzladen: läuft, Stufe aktiv, wirksam „beobachten“ (trockener Steuermodus)",
  alle.sanft && alle.sanft.laeuft && alle.sanft.stufe === "aktiv" && alle.sanft.wirksam === "beobachten", J(alle.sanft));
check("Knöpfe: läuft, wirksam „aktiv“ (ohne trockene Entitäten)",
  alle.knoepfe && alle.knoepfe.laeuft && alle.knoepfe.wirksam === "aktiv", J(alle.knoepfe));
check("Steuerung weiter wirksam „beobachten“", alle.steuerung && alle.steuerung.wirksam === "beobachten", J(alle.steuerung));

// ---- Stand der Funktionen für die Karte (1.x B-153): grund „wechselrichter“, oben „wr“ ----
// Abo byd_hvs_manager/funktionen über eine eigene Verbindung (ha_test.mjs kennt nur Antworten); erstes Ereignis genügt
const funktionenStand = async () => {
  const rt = JSON.parse(fs.readFileSync(`${dir}/testzugang.json`)).refresh_token;
  const tok = (await (await fetch(URL0 + "/auth/token", { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: `grant_type=refresh_token&refresh_token=${rt}&client_id=${encodeURIComponent(URL0 + "/")}` })).json()).access_token;
  const ws = new WebSocket(URL0.replace("http", "ws") + "/api/websocket");
  return await new Promise((ok_, no) => {
    const t = setTimeout(() => { ws.close(); no(new Error("kein Stand")); }, 10000);
    ws.onmessage = (m) => {
      const x = JSON.parse(m.data);
      if (x.type === "auth_required") ws.send(J({ type: "auth", access_token: tok }));
      else if (x.type === "auth_ok") ws.send(J({ id: 1, type: `${NEU}/funktionen` }));
      else if (x.type === "event" && x.id === 1) { clearTimeout(t); ws.close(); ok_(x.event); }
    };
    ws.onerror = no;
  });
};
const fs0 = await funktionenStand();
const F = (k) => (fs0.funktionen || {})[k] || {};
check("Funktionen: oben „wr“ = kostal", fs0.wr === "kostal", J(fs0.wr));
check("Funktionen: Laden & Halten ohne Notstromreserve → grund „wechselrichter“, wirksam aus (auch bei Stufe aus)",
  F("fronius_akku_laden_halten").grund === "wechselrichter" && F("fronius_akku_laden_halten").wirksam === "aus" &&
  F("fronius_akku_laden_halten").an === false, J(F("fronius_akku_laden_halten")));
check("Funktionen: Zeitplan, Reserve nachführen, Entlade-Bremse, Lade-Bremse, Kalibrierhilfe, Netzziel → „wechselrichter“",
  ["fronius_akku_zeitplan", "akku_reserve_nachfuehren", "fronius_akku_entlade_bremse", "fronius_akku_lade_bremse", "fronius_akku_kalibrierhilfe",
    "fronius_akku_netzziel", "fronius_akku_winter_schonung", "fronius_akku_ausgleich"].every((k) => F(k).grund === "wechselrichter"),
  J(Object.fromEntries(Object.entries(fs0.funktionen || {}).map(([k, v]) => [k, v.grund]))));
check("Funktionen: Sanftes Netzladen „Aktiv“ mit trockenem Steuermodus → wirksam beobachten, grund „wechselrichter“",
  F("fronius_akku_netzladen_sanft").stufe === "aktiv" && F("fronius_akku_netzladen_sanft").wirksam === "beobachten" &&
  F("fronius_akku_netzladen_sanft").grund === "wechselrichter", J(F("fronius_akku_netzladen_sanft")));
check("Funktionen: Steuerung „Nur beobachten“ ohne Grund, Vollladen (aus) ohne Grund",
  F("fronius_akku_steuerung").wirksam === "beobachten" && F("fronius_akku_steuerung").grund === null &&
  F("fronius_akku_vollladen").grund === null, J([F("fronius_akku_steuerung"), F("fronius_akku_vollladen")]));

// ---- Laden aus Netz 500 W bis 60 % ----
const t1 = await haJetzt();
await dienst("input_select", "select_option", { entity_id: MODUS, option: "Laden aus Netz" });
await sleep(6000);
let texte = await logbuch(t1);
const steuerTexte = texte.filter((m) => m.includes("Nur beobachten"));
// Die Steuerung stellt erst den Modus, dann die Leistung: dazwischen stünde 1034 kurz auf 0 W (wie bei fronius_modbus)
check("Logbuch: würde Steuermodus auf „charge_from_grid“ – Kostal: würde 1034 = … schreiben",
  steuerTexte.some((m) => m.includes("„charge_from_grid“") && m.includes("Kostal: würde 1034 = ")), J(steuerTexte));
const kostal = steuerTexte.filter((m) => m.includes("Kostal: "));
check("zuletzt: Kostal: würde 1034 = −500 W, beide Grenzen offen schreiben, alle 15 s neu",
  kostal.length > 0
  && kostal[kostal.length - 1].includes(
    "Kostal: würde 1034 = −500 W, 1038 = 5227 W, 1040 = 5227 W schreiben, alle 15 s neu"),
  J(kostal.slice(-1)));
check("Logbuch: Hinweis „Extern über Protokoll (Modbus TCP)“ (1080 = 0)", steuerTexte.some((m) => m.includes("1034 = −500 W") && m.includes("„Extern über Protokoll (Modbus TCP)“")));
check("Logbuch: würde Netz-Ladeleistung auf „500…“", steuerTexte.some((m) => m.includes("Netz-Ladeleistung") && /„500(\.0)?“/.test(m)), J(steuerTexte));
check("trockene Entitäten unberührt (auto, 0)", (await wert(SM)) === "auto" && Number(await wert(NL)) === 0, `${await wert(SM)} ${await wert(NL)}`);
await dienst("byd_hvs", "nachbau_setzen", { werte: { soc: 61 } });
await sleep(8000);
texte = (await logbuch(t1)).filter((m) => m.includes("Nur beobachten"));
check("am Ziel: würde „auto“ – Kostal würde nichts mehr schreiben", texte.some((m) => m.includes("„auto“") && m.includes("würde nichts mehr schreiben")), J(texte.slice(-4)));
check("Akku-Modus bleibt „Laden aus Netz“ (beobachten)", (await wert(MODUS)) === "Laden aus Netz");
let n = await nachbau();
check("keine Schreib-Anfrage am Nachbau", n.schreiben === 0, J(n));
await dienst("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
await dienst("byd_hvs", "nachbau_setzen", { werte: { soc: 55 } });
await sleep(2000);

// ---- von Hand: dieselbe Zeile im Logbuch, nichts geschrieben; mit 1080 = 2 ohne Hinweis ----
let t2 = await haJetzt();
await dienst("number", "set_value", { entity_id: NE, value: 700 });
await dienst("select", "select_option", { entity_id: SM, option: "discharge_to_grid" });
await sleep(2000);
texte = await logbuch(t2);
check("von Hand: „Kostal: würde 1034 = 700 W … schreiben … Stufe 3, nichts geschrieben“",
  texte.some((m) => m.startsWith("Kostal: würde 1034 = 700 W, 1038 = 5227 W, 1040 = 5227 W schreiben, alle 15 s neu")
    && m.endsWith("Stufe 3, nichts geschrieben")), J(texte));
check("von Hand: Zustand übernommen", (await wert(SM)) === "discharge_to_grid" && Number(await wert(NE)) === 700);
await dienst("kostal_wr", "setzen", { werte: { 1080: ["u16", 2] } });
await dienst("button", "press", { entity_id: await id("kostal_probe_knopf") });
await bis(async () => { const s = await zustand(probeId); return s && J(s.attributes.hinweise) === "[]"; }, 30000);
t2 = await haJetzt();
await dienst("select", "select_option", { entity_id: SM, option: "block_discharging" });
await sleep(2000);
texte = await logbuch(t2);
check("1080 = 2: „Kostal: würde 1038 = 5227 W, 1040 = 0 W schreiben“ ohne Hinweis",
  texte.some((m) => m === "Kostal: würde 1038 = 5227 W, 1040 = 0 W schreiben, alle 15 s neu – Stufe 3, nichts geschrieben"),
  J(texte));
// „Alles zurücksetzen“, solange die Test-Auswahl von Hand auf „Entladen sperren“ steht: Am Wechselrichter weicht nichts ab
await ha.callWS({ type: `${NEU}/zuruecksetzen`, starten: true });
const zr = await bis(async () => { const z = await ha.callWS({ type: `${NEU}/zuruecksetzen` }); return z && z.phase !== "laeuft" ? z : null; }, 150000);
check("„Alles zurücksetzen“ zählt die Test-Auswahl nicht als Wechselrichter", zr && zr.phase === "fertig" && zr.offen.length === 0 &&
  (await wert(SM)) === "block_discharging", J(zr));
await dienst("select", "select_option", { entity_id: SM, option: "auto" });
await dienst("number", "set_value", { entity_id: NE, value: 0 });
await sleep(1000);
n = await nachbau();
check("auch von Hand: keine Schreib-Anfrage", n.schreiben === 0, J(n));

// ---- keine Reparatur von 2.0 (z. B. „hängt“ wegen eines Steuermodus, der auf „auto“ bleibt) ----
const reparaturen = (await ha.callWS({ type: "repairs/list_issues" })).issues.filter((i) => i.domain === NEU);
check("keine Reparatur von 2.0", reparaturen.length === 0, J(reparaturen.map((i) => i.issue_id)));

// ---- Neustart mit „Nur beobachten“ und Akku-Modus „Laden aus Netz“ ----
await dienst("input_select", "select_option", { entity_id: MODUS, option: "Laden aus Netz" });
await sleep(3000);
execFileSync("docker", ["restart", "-t", "30", CONTAINER]);
ha.close();
ha = await verbinden();
e = await geladen();
await bis(async () => (await zustand(SM))?.state === "auto", 30000);
await sleep(8000);
check("nach Neustart: trockene Entitäten auf auto / 0", (await wert(SM)) === "auto" && Number(await wert(NL)) === 0 && Number(await wert(NE)) === 0,
  `${await wert(SM)} ${await wert(NL)} ${await wert(NE)}`);
d = await diag();
check("nach Neustart: Steuerung läuft, wirksam „beobachten“", d && d.laeuft && d.wirksam === "beobachten", J(d));
n = await nachbau();
check("nach Neustart: keine Schreib-Anfrage (Nachbau neu gestartet)", n.schreiben === 0, J(n));
await dienst("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
await dialog("netzladen_sanft", { sanft_stufe: "aus", einstellungen: SANFT, entitaeten: {} });
e = await geladen();
await dialog("knoepfe", { knoepfe_stufe: "aus", kn_personen: [], kn_link: "" });
e = await geladen();

// ---- zurück auf Fronius: trockene Entitäten weg, Verweise in der Akku-Steuerung auch ----
r = await wrWahl("fronius");
check("zurück auf Fronius", r.type === "create_entry", r.type);
await sleep(4000);
check("keine Kostal-Entitäten mehr", !(await reg()).some((x) => x.unique_id.includes("_kostal_")));
const nachher = await dialog("steuerung");
const ab2 = (nachher.data_schema.find((k) => k.name === "wechselrichter") || {}).schema || [];
const sv = (nm) => ((ab2.find((k) => k.name === nm) || {}).description || {}).suggested_value;
check("Akku-Steuerung zeigt nicht mehr auf die entfernten Entitäten", ![SM, NL, NE].includes(sv("st_steuermodus")) &&
  ![SM, NL, NE].includes(sv("st_netz_laden")) && ![SM, NL, NE].includes(sv("st_netz_entladen")), J(ab2.map((k) => [k.name, (k.description || {}).suggested_value])));
await dialog("steuerung", { ...eingabe("aus", {}), wechselrichter: {} });

n = await nachbau();
check("über den ganzen Test: keine Schreib-Anfrage, keine Seriennummer, nur 03", n.schreiben === 0 && n.serien === 0 &&
  J(Object.keys(n.anfragen)) === J(["3"]), J(n));
await dienst("kostal_wr", "zuruecksetzen");  // Nachbau wieder wie ab Werk (kein G1) für die anderen Tests
const log = execFileSync("sh", ["-c", `docker logs ${CONTAINER} 2>&1`], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
const fehler = log.split("\n").filter((z) => /ERROR|Traceback/.test(z) && /byd_hvs_manager|kostal_wr|sma_wr/.test(z));
check("keine Fehler im Protokoll", fehler.length === 0, fehler.slice(0, 3).join(" | ").slice(0, 400));

ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
