// Gemeinsamer Ablauf von dev/test_kostal_teil2_ha.mjs und dev/test_sma_teil2_ha.mjs: Gerätetest Teil 2 im Wegwerf-HA gegen
// den Nachbau des Wechselrichters. Was je Hersteller anders ist, steht in den beiden Dateien. Reihenfolge (rund 35 Minuten):
//   1 Dialog, dritter Knopf, Vorbedingungen, nur Admins; zu kleine Last → kein einziges Schreiben
//   2 Abbruch gleich nach dem Knopfdruck, während 2.0 erst liest → kein Lauf, kein Schreiben
//   3 Rückweg abgelehnt → ein neuer Start erst nach der Frist, auch nach dem Neuladen und auch für Teil 1; die Meldung
//     nennt die Uhrzeit
//   4 Neuladen mitten im Lauf → einmal der Rückweg, was gemessen war, steht im Speicher
//   5 Eintrag aus einer älteren Fassung (ohne die neuen Felder), Speicher-Datei aus einer neueren → startet, Datei bleibt
//   6 kaputte Speicher-Datei → startet, danach wird wieder gespeichert
//   7 ganzer Lauf; mittendrin wird die Vollladen-Erinnerung („Aktiv“, 7 Tage) fällig → nur die Meldung, sonst nichts
//   8 Neustart von Home Assistant → Ergebnisse noch da; dieselbe Adresse noch einmal gespeichert → bleiben; andere → weg
//   9 Eintrag gelöscht → Datei weg; keine Fehler im Protokoll
// Nur Testdaten.
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CONTAINER = process.env.HA_CONTAINER || "zwei-null-ha";
const NEU = "byd_hvs_manager", ADR = "127.0.0.1";
export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
export const J = (x) => JSON.stringify(x);
/** Gleiche hintereinander nur einmal. */
export const folge = (liste) => liste.filter((x, i) => i === 0 || J(x) !== J(liste[i - 1]));

export async function teil2(H) {
  const dir = process.argv[2];
  if (!dir) { console.error("Ordner des Wegwerf-HA fehlt"); process.exit(2); }
  let ok = 0, fail = 0;
  const t00 = Date.now();
  const check = (name, cond, info = "") => {
    cond ? ok++ : fail++;
    const zeit = Math.round((Date.now() - t00) / 1000);
    console.log(`${cond ? "✓" : "✗"} [${zeit} s] ${name}${info !== "" ? `  (${info})` : ""}`);
    return cond;
  };
  const bis = async (f, ms = 20000) => {
    const t = Date.now();
    for (;;) { const v = await f(); if (v || Date.now() - t > ms) return v; await sleep(1000); }
  };

  let ha, e;
  async function verbinden() {
    for (let i = 0; ; i++) {
      try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ }
      if (i > 180) { console.error("Home Assistant antwortet nicht"); process.exit(2); }
      await sleep(1000);
    }
    ha = await haTest(dir);
    await bis(async () => (await ha.callWS({ type: "get_config" })).state === "RUNNING", 120000);
  }
  await verbinden();
  const eintraege = (domain) => ha.callWS({ type: "config_entries/get", domain });
  const geladen = async () => {
    e = await bis(async () => { const x = (await eintraege(NEU))[0]; return x && x.state === "loaded" ? x : null; }, 60000);
    return e;
  };
  const dienst = (d, s, data = {}, antwort = false) =>
    ha.callWS({ type: "call_service", domain: d, service: s, service_data: data,
      ...(antwort && { return_response: true }) });
  const nachbau = async () => (await dienst(H.nb, "zustand", {}, true)).response;
  const setzen = (d) => dienst(H.nb, "setzen", d);
  const zustand = async (id) => (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id === id);
  const vorlage = async (template) => (await (await ha.fetchWithAuth("/api/template",
    { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ template }) })).text()).trim();
  const logbuch = async (ab) =>
    (await ha.callWS({ type: "logbook/get_events", start_time: ab })).map((x) => x.message || "");
  const reg = async () => (await ha.callWS({ type: "config/entity_registry/list" })).filter((x) => x.platform === NEU);
  const id = async (schluessel) =>
    (await reg()).find((x) => x.unique_id === `${e.entry_id}_${H.typ}_${schluessel}`)?.entity_id;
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
  // Dateien von Home Assistant (der Ordner ist in den Container eingebunden)
  const ablage = (name) => path.join(dir, ".storage", name), DATEI = ablage(`${NEU}.geraetetest`);
  // null: fehlt oder wird gerade geschrieben
  const lesen = (datei) => { try { return JSON.parse(fs.readFileSync(datei, "utf8")); } catch { return null; } };
  const speicher = () => lesen(DATEI)?.data?.[H.typ] || null;
  const optionen = () =>
    lesen(ablage("core.config_entries"))?.data.entries.find((x) => x.entry_id === e.entry_id)?.options || {};
  const diagnose = async () => {
    const t = await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${e.entry_id}`)).text();
    const suche = (o) => o && typeof o === "object" ? (o.geraetetest || Object.values(o).map(suche).find(Boolean)) : null;
    return { text: t, gt: suche(JSON.parse(t).data) || {} };
  };

  // ---- 1) Einrichten, Dialog, Knöpfe, Vorbedingungen ----
  check("Nachbau läuft", (await nachbau()) !== undefined);
  await dienst(H.nb, "zuruecksetzen");
  if (!(await eintraege("byd_hvs")).length) {
    const f = await ha.api("/api/config/config_entries/flow", { handler: "byd_hvs" });
    check("Nachbau byd_hvs eingerichtet", f.type === "create_entry", f.type);
    await sleep(3000);
  }
  await dienst("byd_hvs", "nachbau_setzen", { werte: { soc: 57 } });
  if (!(await eintraege(NEU)).length) {
    const f = await ha.api("/api/config/config_entries/flow", { handler: NEU });
    const x = await ha.api(`/api/config/config_entries/flow/${f.flow_id}`, { abfrage_s: 0, bmslog_h: "0", akku_port: 8080 });
    check("2.0 eingerichtet", x.type === "create_entry", x.type);
  }
  check("2.0 läuft", !!(await geladen()));
  const WR = { wr_typ: H.typ, wr_host: ADR, wr_port: H.port, wr_geraet: H.geraet };
  let r = await dialog("wechselrichter", WR);
  check("Wechselrichter gewählt", r.type === "create_entry", r.type);
  const frischeProbe = () => bis(async () => { const p = await zustand(await id("probe"));
    return p && p.state === "bestanden" && p.attributes.zeit &&
      Date.now() - Date.parse(p.attributes.zeit) < 90000 ? p : null; }, 90000);
  const neueProbe = async () => {
    const pid = await id("probe"), t0 = (await zustand(pid)).attributes.zeit;
    await dienst("button", "press", { entity_id: await id("probe_knopf") });
    return bis(async () => { const p = await zustand(pid);
      return p.attributes.zeit !== t0 && p.state === "bestanden" ? p : null; }, 60000);
  };
  check("Lese-Probe bestanden", !!(await frischeProbe()));
  const anlage = await bis(() => optionen().wr_anlage, 30000);
  check("Kennzahl der Anlage gewürfelt", Number.isInteger(anlage) && anlage > 0 && anlage < 2 ** 31, `${anlage}`);
  check("noch keine Speicher-Datei", !fs.existsSync(DATEI));

  check("Menüpunkt da", (await menue()).includes(H.dialog));
  await H.dialogPruefen({ dialog: (eingabe) => dialog(H.dialog, eingabe), check,
    mitWerten: async (werte, tun) => { // Dialog nach einer Lese-Probe mit anderen Werten am Nachbau
      await setzen({ werte });
      check("Probe mit anderen Werten", !!(await neueProbe()));
      await tun();
      await dienst(H.nb, "zuruecksetzen");
      check("Probe mit den alten Werten", !!(await neueProbe()));
    } });
  r = await dialog(H.dialog, H.optionen);
  check("Dialog gespeichert", r.type === "create_entry", `${r.type} ${J(r.errors || {})}`);
  const knoepfe = async () => ({ t1: await id("geraetetest_start"), t2: await id("geraetetest_teil2"),
    stopp: await id("geraetetest_stopp"), sensor: await id("geraetetest") });
  let K = await bis(async () => { const k = await knoepfe(); return Object.values(k).every(Boolean) ? k : null; }, 30000) ||
    await knoepfe();
  check("Knöpfe „starten“, „Teil 2 starten“, „abbrechen“ und Sensor da", Object.values(K).every(Boolean), J(K));
  const name = async (eid) => (await zustand(eid))?.attributes.friendly_name || "";
  check("Namen der Knöpfe", (await name(K.t2)).endsWith(`${H.name}-Gerätetest Teil 2 starten`) &&
    (await name(K.t1)).endsWith(`${H.name}-Gerätetest starten`),
    `${await name(K.t1)} · ${await name(K.t2)}`);

  const druecken = async (eid) => {
    try { await dienst("button", "press", { entity_id: eid }); return null; } catch (x) { return x; }
  };
  const grund = (x) =>
    x ? `${x.message || ""} ${x.translation_key || ""} ${J(x.translation_placeholders || {})}` : "nicht abgelehnt";
  const sensor = () => zustand(K.sensor);
  const imSchritt = (schritt, ms = 400000) => bis(async () => { const z = await sensor();
    return z && (z.attributes.schritt === schritt || z.state !== "laeuft") ? z : null; }, ms);
  const ende = (ms) => bis(async () => { const z = await sensor();
    return z && !["laeuft", "bereit"].includes(z.state) ? z : null; }, ms);
  const still = async (was) => {
    const n = (await nachbau()).schreiben;
    await sleep(25000);
    const n2 = (await nachbau()).schreiben;
    check(`${was}: danach nichts mehr geschrieben`, n === n2, `${n} → ${n2}`);
  };

  r = await dialog(H.dialog, { ...H.optionen, [H.netzladen]: false });
  check("nach dem Neuladen: frische Probe", !!(await frischeProbe()));
  const nichts = async () => (await nachbau()).schreiben === 0;  // jeweils vor dem Zurücksetzen des Zählers
  let x = await druecken(K.t2);
  check("ohne „Netzladen erlaubt“: Teil 2 abgelehnt, Grund genannt, nichts geschrieben",
    x && /Netzladen/.test(grund(x)) && await nichts(), grund(x));
  for (const [was, kurz, muster] of H.zuKurz) { // für Teil 1 reicht es, darum nimmt der Dialog es an
    r = await dialog(H.dialog, { ...H.optionen, ...kurz });
    await frischeProbe();
    x = await druecken(K.t2);
    check(`${was}: im Dialog erlaubt, Teil 2 abgelehnt, nichts geschrieben`,
      r.type === "create_entry" && x && muster.test(grund(x)) && await nichts(), grund(x));
  }
  await dialog(H.dialog, H.optionen);
  await frischeProbe();
  for (const [was, werte, muster] of H.ablehnungen) {
    await setzen({ werte });
    x = await druecken(K.t2);
    check(`${was}: Teil 2 abgelehnt, nichts geschrieben`, x && muster.test(grund(x)) && await nichts(), grund(x));
    await dienst(H.nb, "zuruecksetzen");
  }
  { // Nur Admins
    const un = `nutzer${Date.now()}`, pw = crypto.randomUUID();
    const nu = await ha.callWS({ type: "config/auth/create", name: "Kein Admin", group_ids: ["system-users"],
      local_only: false });
    await ha.callWS({ type: "config/auth_provider/homeassistant/create", user_id: nu.user.id, username: un, password: pw });
    const jpost = async (p, b) => (await fetch(URL0 + p,
      { method: "POST", headers: { "Content-Type": "application/json" }, body: J(b) })).json();
    let lf = await jpost("/auth/login_flow", {
      client_id: URL0 + "/", handler: ["homeassistant", null], redirect_uri: URL0 + "/" });
    lf = await jpost(`/auth/login_flow/${lf.flow_id}`, { client_id: URL0 + "/", username: un, password: pw });
    const tok = (await (await fetch(URL0 + "/auth/token", { method: "POST",
      body: new URLSearchParams({ grant_type: "authorization_code", code: lf.result, client_id: URL0 + "/" }) })).json())
      .access_token;
    const r7 = await fetch(URL0 + "/api/services/button/press", { method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${tok}` }, body: J({ entity_id: K.t2 }) });
    await sleep(2000);
    check("„Teil 2 starten“ als normaler Benutzer: abgelehnt", !!tok && !r7.ok && (await sensor()).state !== "laeuft",
      `${r7.status}`);
  }
  await setzen(H.last(700));
  await setzen({ schreiben_erlaubt: true });
  await neueProbe();
  x = await druecken(K.t2);
  check("700 W Last: Teil 2 startet und misst zuerst", x === null, grund(x));
  let s = await ende(90000);
  check("… hört auf, ohne etwas zu schreiben, und sagt, was fehlt",
    s?.state === "abgebrochen" && J(s.attributes.gruende) === J(["last_klein"]) &&
    /800 W/.test((s.attributes.gruende_text || []).join(" ")), J([s?.state, s?.attributes.gruende_text]));
  check("… keine einzige Schreib-Anfrage", await nichts());

  // Nachbau frisch, 1,5 kW Last, Probe neu
  async function bereit() {
    await dienst(H.nb, "zuruecksetzen");
    await setzen({ schreiben_erlaubt: true, ...H.nachbau });
    await setzen(H.last(1500));
    check("Probe neu", !!(await neueProbe()));
  }
  async function lauf() {
    await bereit();
    const y = await druecken(K.t2);
    return check("Teil 2 gestartet", y === null, grund(y));
  }

  // ---- 2) Abbruch, während 2.0 nach dem Knopfdruck erst liest ----
  const neuladen = () =>
    ha.fetchWithAuth(`/api/config/config_entries/entry/${e.entry_id}/reload`, { method: "POST" });
  const allesZurueck = async () =>
    druecken((await reg()).find((y) => y.unique_id === `${e.entry_id}_zuruecksetzen`).entity_id);
  for (const [was, tun, muster] of [["„abbrechen“", () => druecken(K.stopp), /Knopf „(Kostal|SMA)-Gerätetest abbrechen“/],
    ["Neuladen", neuladen, /neu geladen/], ["„Alles zurücksetzen“", allesZurueck, /„Alles zurücksetzen“/]]) {
    await bereit();
    const start = druecken(K.t2);
    await sleep(20);
    const getan = tun();
    x = await start;
    check(`${was}, während 2.0 noch liest: Teil 2 startet nicht, Grund genannt`, x && muster.test(grund(x)), grund(x));
    await getan;
    await geladen();
    await sleep(8000);
    s = await sensor();
    check("… läuft auch danach nicht, nichts geschrieben", s && s.state !== "laeuft" && await nichts(), s?.state);
    await frischeProbe();
  }

  // ---- 3) Rückweg abgelehnt: Am Wechselrichter gilt vielleicht noch ein Befehl ----
  const tn = await vorlage("{{ utcnow().isoformat() }}");
  await lauf();
  await bis(async () => (await nachbau()).schreiben >= 2 * H.rueckweg.length, 120000);
  await setzen({ schreiben_erlaubt: false });
  s = await ende(60000);
  const abgebrochen = Date.now();
  check("Schreiben mitten im Lauf gesperrt: abgebrochen", s?.state === "abgebrochen" &&
    s.attributes.gruende[0] === "schreiben_abgelehnt", J(s?.attributes.protokoll?.slice(-1)));
  await sleep(3000);
  const satz = (await logbuch(tn)).find((z) => /^abgebrochen/.test(z)) || "";
  check("… das Logbuch sagt, was gilt: „sollte“ (nicht gemessen), mit der Frist und was zu tun ist",
    /sollte nach seiner \S+ \(60 s\) von selbst zurückfallen, gemessen ist das nicht: danach nachsehen/.test(satz), satz);
  await setzen({ schreiben_erlaubt: true });
  await neueProbe();
  const nochNicht = async (was, knopf) => {
    const y = await druecken(knopf);
    check(`${was}: abgelehnt, mit der Uhrzeit, ab der es geht`, y && /ab \d\d:\d\d Uhr neu starten/.test(grund(y)), grund(y));
  };
  await nochNicht("neuer Start gleich danach", K.t2);
  await neuladen();
  await sleep(4000);
  await geladen();
  await frischeProbe();
  await nochNicht("… auch nach dem Neuladen", K.t2);
  await nochNicht("… auch Teil 1", K.t1);
  await sleep(Math.max(0, 125000 - (Date.now() - abgebrochen))); // danach startet der nächste Lauf wieder

  // ---- 4) Neuladen mitten im Lauf ----
  await lauf();
  await imSchritt(H.schritte[1]);
  await sleep(12000);
  r = await dialog(H.dialog, { ...H.optionen, [H.schrittdauer]: 40 });
  check("Dialog während des Laufs geändert", r.type === "create_entry", r.type);
  let n = await nachbau();
  check("Neuladen: zuletzt steht genau der Rückweg da", J(n.geschrieben_werte.slice(-H.rueckweg.length)) === J(H.rueckweg),
    J(n.geschrieben_werte.slice(-H.rueckweg.length - 1)));
  await still("Neuladen");
  s = await sensor();
  check("… neuer Sensor „bereit“", s?.state === "bereit", s?.state);
  let sp = await bis(speicher, 10000);
  check("… was gemessen war, steht im Speicher: Netzladen 500 W folgt", sp?.befehle?.netzladen?.["500"]?.urteil === "folgt",
    J(sp));
  await frischeProbe();
  s = await sensor();
  check("… und im Sensor", J(s?.attributes.ergebnisse || []).includes("netzladen"), J(s?.attributes.ergebnisse));
  await dialog(H.dialog, H.optionen);

  // ---- 5) alter Eintrag, Speicher-Datei aus einer neueren Fassung ----
  const neustart = async (dazwischen) => {
    ha.close();
    execFileSync("docker", ["stop", "-t", "60", CONTAINER]);
    await dazwischen?.();
    execFileSync("docker", ["start", CONTAINER]);
    await verbinden();
    await geladen();
    return !!(await frischeProbe());
  };
  const neuer = J({ version: 99, minor_version: 1, key: `${NEU}.geraetetest`, data: { neu: true } });
  check("Neustart mit altem Eintrag und neuerer Datei: 2.0 läuft, Probe bestanden", await neustart(() => {
    const ce = lesen(ablage("core.config_entries"));
    const o = ce.data.entries.find((y) => y.entry_id === e.entry_id).options;
    for (const k of H.neueFelder) delete o[k];
    fs.writeFileSync(ablage("core.config_entries"), J(ce));
    fs.writeFileSync(DATEI, neuer);
  }));
  K = await knoepfe();
  check("… alle Knöpfe und der Sensor noch da, nichts gilt als belegt",
    Object.values(K).every(Boolean) && !((await sensor()).attributes.ergebnisse || []).length, J(K));
  if (H.altAbgelehnt) {
    x = await druecken(K.t2);
    check("… Teil 2 verlangt erst das neue Feld", x && H.altAbgelehnt.test(grund(x)), grund(x));
  }
  x = await druecken(K.t1);
  check("… Teil 1 startet", x === null, grund(x));
  const neu = await bis(() => optionen().wr_anlage, 25000);
  s = await sensor();
  check("… die Kennzahl der Anlage kommt dazu, der Lauf läuft weiter", Number.isInteger(neu) && s?.state === "laeuft",
    `${neu} ${s?.state}`);
  await druecken(K.stopp);
  await ende(30000);
  await sleep(3000);
  check("… die neuere Datei ist unangetastet", fs.readFileSync(DATEI, "utf8") === neuer);

  // ---- 6) kaputte Speicher-Datei ----
  check("Neustart mit kaputter Datei: 2.0 läuft, Probe bestanden", await neustart(() => fs.writeFileSync(DATEI, "{kaputt")));
  s = await sensor();
  check("… Sensor „bereit“, keine Ergebnisse", s?.state === "bereit" && !(s.attributes.ergebnisse || []).length, s?.state);
  r = await dialog(H.dialog, H.optionen);
  check("… Dialog mit den neuen Feldern gespeichert", r.type === "create_entry", `${r.type} ${J(r.errors || {})}`);
  await frischeProbe();

  // ---- 7) ganzer Lauf, mittendrin die Erinnerung ----
  const karte = fs.readFileSync("custom_components/byd_hvs_manager/frontend/akku-steuerung-card.js", "utf8");
  const da = new Set((await ha.callWS({ type: "get_states" })).map((y) => y.entity_id));
  for (const [eid, , cfg] of JSON.parse(karte.match(/const AKS_HELPERS = (\[.*?\]);\n/)[1])) {
    const [dom, kurz] = eid.split(".");
    if (!da.has(eid)) await ha.callWS({ type: `${dom}/create`, ...cfg, name: kurz });
  }
  const MODUS = "input_select.akku_modus", STUFE = "input_select.akku_vollladen",
    ZULETZT = "input_datetime.akku_zuletzt_voll";
  check("Helfer der Karte da", !!(await bis(async () => (await zustand(MODUS)) && (await zustand(STUFE)) &&
    (await zustand(ZULETZT)), 15000)));
  await dienst("input_select", "select_option", { entity_id: MODUS, option: "Automatik" });
  await dienst("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
  await dienst("input_number", "set_value", { entity_id: "input_number.akku_vollladen_tage", value: 7 });
  await dienst("input_datetime", "set_datetime",
    { entity_id: ZULETZT, timestamp: Number(await vorlage("{{ (as_timestamp(now()) - 8 * 86400) | int }}")) });
  const pruefzeit = await vorlage("{{ (now() + timedelta(minutes=5)).strftime('%H:%M') }}:00");
  r = await dialog("vollladen", { vollladen_stufe: "aktiv", entitaeten: {},
    einstellungen: { vl_pruefzeit: pruefzeit, vl_ladeleistung: 1500, vl_hoechstdauer: 1, vl_end_spannung: 3.45,
      vl_endleistung: 500, vl_abbruch: 3.7, vl_neuer_versuch: 3, vl_ankuendigen: 0, vl_voll_soc: 99.5,
      vl_kapazitaet: 12.8 } });
  check(`Vollladen „Aktiv“, Erinnerung um ${pruefzeit}`, r.type === "create_entry", `${r.type} ${J(r.errors || {})}`);
  await frischeProbe();
  const meldung = async () => (await ha.callWS({ type: "persistent_notification/get" })).find((m) =>
    m.notification_id.startsWith("akku_vollladen"));
  check("noch keine Meldung", !(await meldung()));
  const t1 = await vorlage("{{ utcnow().isoformat() }}");
  await lauf();
  const m = await bis(async () => (await sensor()).state === "laeuft" ? await meldung() : true, 420000);
  check("Erinnerung mitten im Lauf: die Meldung kommt, der Lauf läuft weiter",
    m && m !== true && /voll laden/.test(m.title) && (await sensor()).state === "laeuft",
    J(m === true ? "Lauf zu früh zu Ende" : m?.title));
  check("… Akku-Modus unberührt", (await zustand(MODUS)).state === "Automatik");
  s = await ende(2400000);
  const P = s?.attributes.protokoll || [];
  check("ganzer Lauf: fertig, jeder Schritt mit Eintrag",
    s?.state === "fertig" && J(P.map((p) => p.schritt)) === J(H.schritte), `${s?.state} ${J(P.slice(-1))}`);
  check("Sensor: Teil 2, gespeichert", s?.attributes.teil === 2 && s.attributes.schritte === H.schritte.length &&
    s.attributes.gespeichert === "gespeichert",
    J([s?.attributes.teil, s?.attributes.schritte, s?.attributes.gespeichert]));
  for (const [schritt, feld, wert] of H.erwartet) {
    const p = P.find((y) => y.schritt === schritt) || {};
    check(`„${schritt}“: ${wert}`, p[feld] === wert, J(p).slice(0, 400));
  }
  n = await nachbau();
  check("jede Schreib-Anfrage angenommen und gezählt",
    n.schreiben === n.geschrieben_werte.length && s?.attributes.schreib_anfragen === n.schreiben,
    `${n.schreiben} ${s?.attributes.schreib_anfragen}`);
  H.schreibfolge(n, check);
  await still("ganzer Lauf");
  sp = await bis(() => { const y = speicher(); return y?.befehle?.netzladen?.["3000"] ? y : null; }, 10000) || speicher();
  H.gespeichert(sp || {}, check);
  const lb = await logbuch(t1);
  check("Logbuch: Start, Schritte, fertig",
    lb.some((z) => /startet/.test(z)) && lb.some((z) => new RegExp(`/${H.schritte.length} „`).test(z)) &&
    lb.some((z) => (H.fertig || /^fertig$/).test(z)),
    J(lb.filter((z) => /fertig|startet/.test(z))).slice(0, 1500));
  H.logbuch?.(lb, check);

  // ---- 8) Neustart, Adresse ----
  const vorher = J(sp);
  check("Neustart: 2.0 läuft, Probe bestanden", await neustart());
  s = await sensor();
  check("Neustart: Ergebnisse noch da", J(speicher()) === vorher && s?.state === "bereit" &&
    (s.attributes.ergebnisse || []).length > 0, `${s?.state} ${J(s?.attributes.ergebnisse).slice(0, 300)}`);
  let d = await diagnose();
  const merkzahl = optionen().wr_anlage;
  check("Diagnose: Ergebnisse, sie passen zum Gerät; ohne Adresse und ohne Kennzahl der Anlage",
    J(d.gt.gespeicherte_ergebnisse || []).includes("netzladen") && d.gt.rahmen_passt === true &&
    !d.text.includes(ADR) && !d.text.includes(String(merkzahl)),
    J([d.gt.rahmen_passt, d.gt.gespeicherte_ergebnisse]).slice(0, 400));
  await dialog("wechselrichter", WR);
  await neueProbe();
  check("dieselbe Adresse noch einmal gespeichert: Ergebnisse bleiben",
    optionen().wr_anlage === merkzahl && J(speicher()) === vorher);
  const t2 = await vorlage("{{ utcnow().isoformat() }}");
  r = await dialog("wechselrichter", { ...WR, wr_host: "localhost" });
  check("andere Adresse gespeichert", r.type === "create_entry", `${r.type} ${J(r.errors || {})}`);
  check("… Probe dort bestanden", !!(await frischeProbe()));
  check("… Ergebnisse weg, neue Kennzahl der Anlage",
    await bis(() => fs.existsSync(DATEI) && !speicher() && optionen().wr_anlage !== merkzahl, 30000), J(speicher()));
  s = await sensor();
  check("… auch im Sensor, und das Logbuch sagt es",
    !(s?.attributes.ergebnisse || []).length &&
    (await logbuch(t2)).some((z) => /gespeicherte Testergebnisse gelöscht/.test(z)));

  // ---- 9) Eintrag gelöscht ----
  check("Speicher-Datei vor dem Löschen da", fs.existsSync(DATEI));
  const weg = await ha.fetchWithAuth(`/api/config/config_entries/entry/${e.entry_id}`, { method: "DELETE" });
  check("Eintrag gelöscht", weg.ok, `${weg.status}`);
  check("… Datei weg", await bis(() => !fs.existsSync(DATEI), 15000));
  await sleep(5000);
  check("… und kommt nicht wieder", !fs.existsSync(DATEI));

  await dienst(H.nb, "zuruecksetzen");
  const log = execFileSync("sh", ["-c", `docker logs ${CONTAINER} 2>&1`],
    { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 }).split("\n");
  // Die kaputte Datei meldet Home Assistant selbst, erst beim Lesen der Datei, dann beim Aufgeben
  const meldungen = [`Could not parse JSON content: /config/.storage/${NEU}.geraetetest`,
    `Unrecoverable error decoding storage ${NEU}.geraetetest`];
  const kaputt = (z) => meldungen.some((m) => z.includes(m));
  const oft = meldungen.map((m) => log.filter((z) => z.includes(m)).length);
  check("die kaputte Datei meldet Home Assistant genau einmal", J(oft) === J([1, 1]), J(oft));
  const fehler = log.filter((z) => /ERROR|Traceback|never retrieved/.test(z) &&
    new RegExp(`${NEU}|${H.nb}|never retrieved`).test(z) && !kaputt(z));
  check("sonst keine Fehler im Protokoll", fehler.length === 0, fehler.slice(0, 3).join(" | ").slice(0, 600));
  check("kein Zustand zu groß für den Recorder",
    !log.some((z) => /exceed maximum db size/.test(z) && /geratetest|geraetetest/.test(z)));
  check(`Protokoll ohne Adresse in ${H.name}-Zeilen`, !log.some((z) => z.includes(H.name) && z.includes(ADR)));
  ha.close();
  console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
  process.exit(fail ? 1 : 0);
}
