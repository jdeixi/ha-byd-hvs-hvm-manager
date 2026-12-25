// SMA-Gerätetest (Stufe 4) im Wegwerf-HA gegen den Nachbau dev/nachbau/sma_wr – nur am Nachbau:
//   OHNE_FM=1 SMA_WR=1 HA_CONTAINER=… HA_PORT=… sh dev/wegwerf_ha.sh <Ordner> start
//   HA_CONTAINER=… HA_TEST_URL=… [TEIL=dialog,frueh] node dev/test_sma_geraetetest_ha.mjs <Ordner>
// Teile (ohne TEIL alle nacheinander, rund 30 Minuten; je Teil ein eigener Container geht nebeneinander):
//   dialog     Menüpunkt nur mit SMA; ohne Häkchen keine Knöpfe, kein Sensor; Dialog verlangt die Bestätigung; Vorbedingungen
//              lehnen ab, ohne zu schreiben; nur Admins; Häkchen heraus bzw. anderer Wechselrichter → alles weg
//   lauf       ganzer Lauf mit 1 kW Last: nur die sechs Register, nie mehr als 500 W erzwungen (auch zwischen zwei Registern),
//              Urteile je Schritt, Rückfall gemessen, danach kein Schreiben mehr
//   frueh      Abbrüche in Schritt 1 (nichts mehr schreiben) und Schritt 2 (genau einmal „Automatik offen“, dann Stille)
//   spaet      Abbruch, weil 2290 abgelehnt wird; Abbruch wegen zu hoher Leistung
//   rueckfall  der SMA fällt nie von selbst zurück: 2.0 hebt die Sperre einmal auf; 2289 lädt nicht aus dem Netz
//   ignoriert  der SMA nimmt alles an und tut nichts: nie „folgt“, Hinweis auf ein zweites Programm
// Nur Testdaten.
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CONTAINER = process.env.HA_CONTAINER || "zwei-null-ha";
const TEIL = (process.env.TEIL || "dialog,lauf,frueh,spaet,rueckfall,ignoriert").split(",");
const NEU = "byd_hvs_manager", ADR = "127.0.0.1", PORT = 5502, FREI = 10000;
const dir = process.argv[2];
if (!dir) { console.error("Ordner des Wegwerf-HA fehlt"); process.exit(2); }
let ok = 0, fail = 0;
const t00 = Date.now();
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} [${Math.round((Date.now() - t00) / 1000)} s] ${name}${info !== "" ? `  (${info})` : ""}`); return cond; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const J = (x) => JSON.stringify(x);

for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 180) process.exit(2); await sleep(1000); }
const ha = await haTest(dir);
for (let i = 0; i < 120; i++) { if ((await ha.callWS({ type: "get_config" })).state === "RUNNING") break; await sleep(1000); }
const eintraege = (domain) => ha.callWS({ type: "config_entries/get", domain });
const dienst = (d, s, data = {}, antwort = false) => ha.callWS({ type: "call_service", domain: d, service: s, service_data: data, ...(antwort ? { return_response: true } : {}) });
const nachbau = async () => (await dienst("sma_wr", "zustand", {}, true)).response;
const setzen = (d) => dienst("sma_wr", "setzen", d);
const zustand = async (id) => (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id === id);
const bis = async (f, ms = 20000) => { const t = Date.now(); for (;;) { const v = await f(); if (v || Date.now() - t > ms) return v; await sleep(1000); } };
const haJetzt = async () => (await (await ha.fetchWithAuth("/api/template", { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ template: "{{ utcnow().isoformat() }}" }) })).text()).trim();
const logbuch = async (ab) => (await ha.callWS({ type: "logbook/get_events", start_time: ab })).map((x) => x.message || "");

check("Nachbau SMA läuft", (await nachbau()) !== undefined);
await dienst("sma_wr", "zuruecksetzen");
if (!(await eintraege("byd_hvs")).length) {
  const f = await ha.api("/api/config/config_entries/flow", { handler: "byd_hvs" });
  check("Nachbau byd_hvs eingerichtet", f.type === "create_entry", f.type);
  await sleep(3000);
}
await dienst("byd_hvs", "nachbau_setzen", { werte: { soc: 57 } });
let e = (await eintraege(NEU))[0];
if (!e) {
  const f = await ha.api("/api/config/config_entries/flow", { handler: NEU });
  const r = await ha.api(`/api/config/config_entries/flow/${f.flow_id}`, { abfrage_s: 0, bmslog_h: "0", akku_port: 8080 });
  check("2.0 eingerichtet", r.type === "create_entry", r.type);
}
const geladen = () => bis(async () => { const x = (await eintraege(NEU))[0]; return x && x.state === "loaded" ? x : null; }, 30000);
e = await geladen();
check("2.0 läuft", !!e);

const menue = async () => (await ha.api("/api/config/config_entries/options/flow", { handler: e.entry_id })).menu_options || [];
async function dialog(schritt, eingabe) {
  const a = await ha.api("/api/config/config_entries/options/flow", { handler: e.entry_id });
  const b = await ha.api(`/api/config/config_entries/options/flow/${a.flow_id}`, { next_step_id: schritt });
  if (!eingabe) return b;
  return ha.api(`/api/config/config_entries/options/flow/${b.flow_id}`, eingabe);
}
const reg = async () => (await ha.callWS({ type: "config/entity_registry/list" })).filter((x) => x.platform === NEU);
const id = async (schluessel) => ((await reg()).find((x) => x.unique_id === `${e.entry_id}_${schluessel}`) || {}).entity_id;

if (TEIL.includes("dialog")) check("Fronius: kein Menüpunkt „SMA-Gerätetest“", !(await menue()).includes("sma_geraetetest"), J(await menue()));
let r = await dialog("wechselrichter", { wr_typ: "sma", wr_host: ADR, wr_port: PORT, wr_geraet: 3 });
check("SMA gewählt", r.type === "create_entry", r.type);
await sleep(4000);
e = await geladen();
const probeId = await bis(() => id("sma_probe"), 30000), probeKnopf = await id("sma_probe_knopf");
const probe = await bis(async () => { const s = await zustand(probeId); return s && s.state === "bestanden" ? s : null; }, 60000);
check("Probe bestanden", !!probe, probe ? J(probe.attributes.hinweise) : "keine");

const SMT = { smt_erlaubt: true, smt_bestaetigt: true, smt_netzladen: true, smt_entladen: true, smt_rueckfall: 60, smt_schritt: 30 };
if (TEIL.includes("dialog")) {
  const m = await menue();
  check("SMA: Menüpunkt „SMA-Gerätetest“ gleich nach „Wechselrichter“, keiner für Kostal", m.indexOf("sma_geraetetest") === m.indexOf("wechselrichter") + 1 &&
    !m.includes("kostal_geraetetest"), J(m));
  check("ohne Häkchen: keine Knöpfe, kein Sensor", !(await id("sma_geraetetest_start")) && !(await id("sma_geraetetest")));
  const f = await dialog("sma_geraetetest");
  const vor = Object.fromEntries((f.data_schema || []).map((x) => [x.name, x.default]));
  const sortiert = (o) => J(Object.entries(o).sort());
  check("Dialog: ab Werk alles aus, Rückfall 300 s, Schritt 120 s", sortiert(vor) === sortiert({
    smt_erlaubt: false, smt_bestaetigt: false, smt_netzladen: false, smt_entladen: false, smt_hoch: false,
    smt_rueckfall: 300, smt_schritt: 120 }), J(vor));
  r = await dialog("sma_geraetetest", { ...SMT, smt_bestaetigt: false });
  check("Dialog: ohne Bestätigung abgelehnt", r.type === "form" && r.errors?.smt_bestaetigt === "smt_bestaetigen", J(r.errors));
  r = await dialog("sma_geraetetest", { ...SMT, smt_rueckfall: 20 });
  check("Dialog: Rückfallzeit unter 60 s abgelehnt", r.type !== "create_entry", `${r.type} ${J(r.errors || r.message || {})}`);
}
r = await dialog("sma_geraetetest", SMT);
check("Dialog: gespeichert", r.type === "create_entry", `${r.type} ${J(r.errors || {})}`);
await sleep(4000);
e = await geladen();
const START = await bis(() => id("sma_geraetetest_start"), 20000), STOPP = await id("sma_geraetetest_stopp"), SENSOR = await id("sma_geraetetest");
check("mit Häkchen: Knöpfe und Sensor da", !!START && !!STOPP && !!SENSOR, J([START, STOPP, SENSOR]));
let s = await bis(() => zustand(SENSOR), 10000);
check("Sensor „bereit“, Rückfall 60 s, Schritt 30 s", s && s.state === "bereit" && s.attributes.rueckfall_s === 60 && s.attributes.schritt_s === 30,
  s ? `${s.state} ${s.attributes.rueckfall_s} ${s.attributes.schritt_s}` : "fehlt");
check("bis hier: keine einzige Schreib-Anfrage", (await nachbau()).schreiben === 0);

const starten = async () => { try { await dienst("button", "press", { entity_id: START }); return null; } catch (x) { return x; } };
const grund = (x) => `${x?.message || ""} ${x?.translation_key || ""} ${J(x?.translation_placeholders || {})}`;
const frischeProbe = () => bis(async () => { const p = await zustand(probeId);
  return p && p.state === "bestanden" && p.attributes.zeit && Date.now() - Date.parse(p.attributes.zeit) < 90000 ? p : null; }, 60000);
const neueProbe = async () => {
  const t0 = (await zustand(probeId)).attributes.zeit;
  await dienst("button", "press", { entity_id: probeKnopf });
  return bis(async () => { const p = await zustand(probeId); return p.attributes.zeit !== t0 && p.state === "bestanden" ? p : null; }, 60000);
};
const eintrag = (z, name) => (z?.attributes?.protokoll || []).find((p) => p.schritt === name) || {};
const ende = (ms) => bis(async () => { const z = await zustand(SENSOR); return z && z.state !== "laeuft" && z.state !== "bereit" ? z : null; }, ms);
const letzter = (z) => (z?.attributes?.protokoll || []).slice(-1)[0] || {};
// Reihenfolge, in der 2.0 „Automatik offen“ schreibt
const OFFEN = [[41259, 1438], [40793, 0], [40797, 0], [40795, FREI], [40799, FREI], [40801, 0]];
const saetze = (n) => n.geschrieben_werte.length / 6;
async function lauf(schalter = {}) { // Nachbau frisch, 1 kW Last (Akku entlädt), Probe neu, starten
  await dienst("sma_wr", "zuruecksetzen");
  await setzen({ schreiben_erlaubt: true, rueckfall_s: 30, werte: { 31393: 0, 31395: 1000, 41193: 2506 }, ...schalter });
  if (!(await neueProbe())) check("Probe neu", false);
  const x = await starten();
  if (x) check("Lauf gestartet", false, grund(x));
}
async function still(name) { // danach darf nichts mehr geschrieben werden (auch keine abgelehnte Anfrage)
  const n = await nachbau();
  await sleep(25000);
  const n2 = await nachbau();
  check(`${name}: danach nichts mehr geschrieben`, n2.schreiben === n.schreiben, `${n.schreiben} → ${n2.schreiben}`);
}
const WARTET = /ab \d\d:\d\d Uhr neu starten|start again from \d\d:\d\d/;
/** Kam der Rückweg nicht an oder bricht Schritt 1 ab, hält der Wechselrichter vielleicht noch den Befehl: So lange (60 s
 * Rückfallzeit, oder was der Teil „lauf“ länger gemessen hat, + 60 s) startet kein neuer Lauf. Danach wieder. */
async function nachlauf(name) {
  let x = await starten();
  check(`${name}: neuer Start abgelehnt, mit der Uhrzeit, ab der es geht`, x && WARTET.test(grund(x)),
    x ? grund(x) : "nicht abgelehnt");
  const t = Date.now();
  while (x && WARTET.test(grund(x)) && Date.now() - t < 240000) { await sleep(10000); x = await starten(); }
  check("… danach nicht mehr", !x || !WARTET.test(grund(x)),
    `nach ${Math.round((Date.now() - t) / 1000)} s ${x ? grund(x) : ""}`);
  if (!x) { // er läuft: im Vorlauf wieder abbrechen
    await dienst("button", "press", { entity_id: STOPP });
    await ende(30000);
  }
}

if (TEIL.includes("dialog")) {
  check("nach dem Neuladen: frische Probe", !!(await frischeProbe()));
  await setzen({ werte: { 31061: 1130 } });
  let x = await starten();
  check("31061 = 1130: Start abgelehnt, Grund genannt", x && /31061/.test(grund(x)), x ? grund(x) : "nicht abgelehnt");
  await setzen({ werte: { 31061: 1129, 30845: 85 } });
  x = await starten();
  check("Ladestand 85 %: Start abgelehnt", x && /30 und 80|30 and 80/.test(grund(x)), x ? grund(x) : "nicht abgelehnt");
  await setzen({ werte: { 30845: 57 } });
  // Nur Admins
  const un = `nutzer${Date.now()}`, pw = crypto.randomUUID();
  const nu = await ha.callWS({ type: "config/auth/create", name: "Kein Admin", group_ids: ["system-users"], local_only: false });
  await ha.callWS({ type: "config/auth_provider/homeassistant/create", user_id: nu.user.id, username: un, password: pw });
  const jpost = async (p, b) => (await fetch(URL0 + p, { method: "POST", headers: { "Content-Type": "application/json" }, body: J(b) })).json();
  let lf = await jpost("/auth/login_flow", { client_id: URL0 + "/", handler: ["homeassistant", null], redirect_uri: URL0 + "/" });
  lf = await jpost(`/auth/login_flow/${lf.flow_id}`, { client_id: URL0 + "/", username: un, password: pw });
  const tok = (await (await fetch(URL0 + "/auth/token", { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: `grant_type=authorization_code&code=${lf.result}&client_id=${encodeURIComponent(URL0 + "/")}` })).json()).access_token;
  if (check("Normaler Benutzer angemeldet", !!tok)) {
    const druecken = (eid) => fetch(URL0 + "/api/services/button/press", { method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${tok}` }, body: J({ entity_id: eid }) });
    const r7 = await druecken(START);
    await sleep(2000);
    check("„starten“ als normaler Benutzer: abgelehnt", !r7.ok && (await zustand(SENSOR)).state !== "laeuft", `${r7.status}`);
    check("„abbrechen“ darf jeder", (await druecken(STOPP)).ok);
  }
  check("bei allen Ablehnungen: keine Schreib-Anfrage", (await nachbau()).schreiben === 0);
}

if (TEIL.includes("lauf")) {
  const t1 = await haJetzt();
  await lauf({ stoss_w: 3000, rueckfall_s: 100 });  // später Rückfall: 40 s nach dem Wert im Dialog (60 s)
  s = await ende(600000);
  const P = s ? s.attributes.protokoll : [];
  check("ganzer Lauf: fertig, acht Schritte", s && s.state === "fertig" && P.length === 8, s ? `${s.state} ${P.length}` : "läuft noch");
  const erwartet = { automatik: "folgt", entladen_sperren: "folgt", laden_sperren: "nicht_pruefbar", grenzen: "folgt", netzladen: "folgt",
    entladen: "folgt", zurueck: "folgt", rueckfall: "folgt" };
  for (const [name, erg] of Object.entries(erwartet)) check(`„${name}“: ${erg}`, eintrag(s, name).ergebnis === erg, J(eintrag(s, name)).slice(0, 420));
  check("Laden sperren: Grund „lud vorher nicht“", eintrag(s, "laden_sperren").grund === "lud_nicht");
  const g = eintrag(s, "rueckfall").rueckfall_gemessen_s;
  check("später Rückfall gemessen: rund 100 s nach dem letzten Schreiben (Raster 10 s), nichts mehr geschrieben", g >= 98 && g <= 118 &&
    eintrag(s, "rueckfall").aufgehoben === false, `${g} s`);
  check("Spitze nach 2290 → 1438 im Protokoll, Urteil unberührt", eintrag(s, "zurueck").spitze_w === 3000, J(eintrag(s, "zurueck").verlauf_w));
  let n = await nachbau();
  const W = n.geschrieben_werte, regs = new Set(W.map(([a]) => a));
  check("nur 41259 und 40793–40801 geschrieben", J([...regs].sort()) === J([40793, 40795, 40797, 40799, 40801, 41259]), J([...regs]));
  check("jede Schreib-Anfrage angenommen, nur ganze Sätze", n.schreiben === W.length && Number.isInteger(saetze(n)), `${n.schreiben} ${saetze(n)}`);
  check("Betriebsart nur 1438/2289/2290, kleinste Leistung höchstens 500, 40801 immer 0", W.every(([a, w]) => a === 41259 ? [1438, 2289, 2290].includes(w)
    : a === 40801 ? w === 0 : [40793, 40797].includes(a) ? w <= 500 : w <= FREI));
  check("nie mehr als 500 W erzwungen, auch nicht zwischen zwei Registern", n.zwang_max_w === 500, `${n.zwang_max_w} W`);
  const letzte = W.slice(-12);
  check("Schritt 7 schreibt genau einmal „Automatik offen“, Schritt 8 genau einmal die Sperre", J(letzte.slice(0, 6)) === J(OFFEN) &&
    letzte.slice(6).some(([a, w]) => a === 40799 && w === 0) && J(W.slice(-18, -12)) !== J(OFFEN), J(letzte));
  check("Nachbau regelt am Ende wieder selbst", n.fenster_gilt === false);
  const v = s.attributes.vorher;
  check("Vorher: Ladestand, Vorlauf 1000 W, 41193, Firmware, Schreib-Register roh", v.soc === 57 && v.akku_w_vorlauf === 1000 && v.rueckfall_art === 2506 && !!v.firmware &&
    v.roh?.["41259"] === 0 && v.roh?.["40151"] === 0x00FFFFFD, J(v));
  check("Zahl der Schreib-Anfragen stimmt mit dem Nachbau überein", s.attributes.schreib_anfragen === n.schreiben, `${s.attributes.schreib_anfragen} ${n.schreiben}`);
  check("Attribute unter 16 KB (sonst merkt sie sich der Recorder nicht)", J(s.attributes).length < 12000, `${J(s.attributes).length}`);
  const dt = await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${e.entry_id}`)).text(), D = JSON.parse(dt).data;
  const suche = (o) => o && typeof o === "object" ? (o.geraetetest || Object.values(o).map(suche).find(Boolean)) : null;
  const dg = suche(D);
  check("Diagnose: ganzes Protokoll mit Vorher-Werten, ohne Adresse", dg?.zustand === "fertig" && dg.protokoll?.length === 8 && dg.vorher?.soc === 57 &&
    !dt.includes(ADR), `${dg?.zustand} ${dg?.protokoll?.length} ${dt.length} Zeichen`);
  await still("ganzer Lauf");
  const lb = await logbuch(t1);
  check("Logbuch: Start, Satz, Urteil, Rückfallzeit, fertig", lb.some((z) => /startet/.test(z)) &&
    lb.some((z) => /41259 = 2289, 40793 = 500 W, 40795 = 500 W, 40797 = 0 W/.test(z)) && lb.some((z) => /„Netzladen 500 W“: folgt/.test(z)) &&
    lb.some((z) => /„Rückfall ohne Schreiben“: folgt, nach \d+ s/.test(z)) && lb.includes("fertig"), J(lb.filter((z) => /„|fertig|startet/.test(z))).slice(0, 1500));
  const st = await zustand("select.sma_speicher_steuermodus");
  check("trockener Steuermodus unberührt („auto“)", st && st.state === "auto", st ? st.state : "fehlt");
}

const inSchritt = (nr) => bis(async () => { const z = await zustand(SENSOR); return z && (z.attributes.schritt_nr >= nr || z.state !== "laeuft") ? z : null; }, 400000);
const inSatz = (k) => bis(async () => saetze(await nachbau()) >= k, 90000);

if (TEIL.includes("frueh")) {
  // „offen“ wirkt als Sperre: Abbruch nach Schritt 1, kein Rückweg
  await lauf({ offen_ist_null: true });
  s = await ende(120000);
  let n = await nachbau(), p = letzter(s);
  check("offene Grenze wirkt als 0: abgebrochen in Schritt 1, Grund genannt", s?.state === "abgebrochen" && p.grund === "offen_null" && p.schritt === "automatik" &&
    eintrag(s, "automatik").ergebnis === "folgt_nicht", J(p));
  check("… kein Rückweg, nur „Automatik offen“ geschrieben", p.rueckweg === "gesperrt" && J(n.geschrieben_werte.slice(-6)) === J(OFFEN) &&
    n.geschrieben_werte.length === 6 * OFFEN.length / 2, `${p.rueckweg} ${saetze(n)}`);
  await still("offene Grenze wirkt als 0");
  await nachlauf("offene Grenze wirkt als 0");
  // „offen“ wird abgelehnt
  await lauf({ ablehnen_ab: FREI });
  s = await ende(120000);
  n = await nachbau(); p = letzter(s);
  check("offene Grenze abgelehnt: abgebrochen, Register genannt, kein Rückweg", s?.state === "abgebrochen" && p.grund === "schreiben_abgelehnt" &&
    /^40795: Modbus 3/.test(p.info) && p.rueckweg === "nicht_noetig" && n.schreiben === 4 && n.geschrieben_werte.length === 3, `${J(p)} ${n.schreiben}`);
  await still("offene Grenze abgelehnt");
  await nachlauf("offene Grenze abgelehnt");
  // Knopf in Schritt 1
  await lauf();
  await inSatz(1);
  await dienst("button", "press", { entity_id: STOPP });
  s = await ende(30000);
  n = await nachbau(); p = letzter(s);
  check("Knopf in Schritt 1: abgebrochen, kein Rückweg nötig", s?.state === "abgebrochen" && p.grund === "knopf" && p.rueckweg === "nicht_noetig", `${J(p)} ${saetze(n)}`);
  await nachlauf("Knopf in Schritt 1");  // niemand hat belegt, dass „Automatik offen“ hier nichts sperrt
  // Knopf in Schritt 2: genau einmal zurück
  await lauf();
  await inSchritt(2);
  await bis(async () => (await nachbau()).fenster?.["40799"] === 0, 30000);
  await sleep(3000);
  const vor = saetze(await nachbau());
  await dienst("button", "press", { entity_id: STOPP });
  s = await ende(30000);
  n = await nachbau(); p = letzter(s);
  check("Knopf in Schritt 2: genau einmal „Automatik offen“", s?.state === "abgebrochen" && p.grund === "knopf" && p.rueckweg === "geschrieben" &&
    J(n.geschrieben_werte.slice(-6)) === J(OFFEN) && saetze(n) - Math.floor(vor) <= 2, `${J(p)} ${vor} → ${saetze(n)}`);
  await still("Knopf in Schritt 2");
  // Ladestand
  await lauf();
  await inSchritt(2);
  await setzen({ werte: { 30845: 20 } });
  s = await ende(60000); p = letzter(s);
  check("Ladestand 20 %: abgebrochen, Rückweg geschrieben", p.grund === "ladestand_abbruch" && p.rueckweg === "geschrieben", J(p));
  // Rückweg selbst abgelehnt: kein zweiter Versuch, keine offene Grenze mehr
  await lauf();
  await inSchritt(2);
  await bis(async () => (await nachbau()).fenster?.["40799"] === 0, 30000);
  await setzen({ ablehnen: { 41259: [1438] } });
  s = await ende(60000);
  n = await nachbau(); p = letzter(s);
  check("Wechselrichter lehnt 1438 plötzlich ab: Abbruch, Rückweg hört beim ersten Nein auf", p.grund === "schreiben_abgelehnt" && p.rueckweg === "abgelehnt" &&
    /^41259/.test(p.rueckweg_info) && n.schreiben - n.geschrieben_werte.length === 2, `${J(p)} ${n.schreiben - n.geschrieben_werte.length}`);
  await still("Rückweg abgelehnt");
  await nachlauf("Rückweg abgelehnt");
  // Verbindung hängt. Die Läufe davor haben belegt, dass „Automatik offen“ hier nichts sperrt: Der nächste startet gleich
  await lauf({ stumm_nach: 2 });
  s = await ende(180000); p = letzter(s);
  check("Verbindung hängt in Schritt 1: abgebrochen „lesefehler“", p.grund === "lesefehler" && p.rueckweg === "nicht_noetig", J(p));
  const x = await starten();
  check("… danach nicht „läuft schon“", !x || !/läuft schon|already running/.test(grund(x)), x ? grund(x) : "");
  // „Alles zurücksetzen“
  await lauf();
  await inSchritt(2);
  await bis(async () => (await nachbau()).fenster?.["40799"] === 0, 30000);
  await ha.callWS({ type: `${NEU}/zuruecksetzen`, starten: true }).catch(() => null);
  s = await ende(30000); p = letzter(s);
  check("„Alles zurücksetzen“: abgebrochen, Rückweg geschrieben", p.grund === "zuruecksetzen" && p.rueckweg === "geschrieben", J(p));
  await bis(async () => { const z = await ha.callWS({ type: `${NEU}/zuruecksetzen` }); return z && z.phase !== "laeuft" ? z : null; }, 180000);
  await sleep(3000);
  e = await geladen();
  // Neuladen (Dialog während des Tests geändert)
  await lauf();
  await inSchritt(2);
  await bis(async () => (await nachbau()).fenster?.["40799"] === 0, 30000);
  r = await dialog("sma_geraetetest", { ...SMT, smt_schritt: 40 });
  check("Dialog während des Tests geändert", r.type === "create_entry", r.type);
  await sleep(6000);
  e = await geladen();
  await frischeProbe();
  n = await nachbau();
  check("Neuladen: Rückweg geschrieben", J(n.geschrieben_werte.slice(-6)) === J(OFFEN), J(n.geschrieben_werte.slice(-7)));
  await still("Neuladen");
  s = await bis(() => zustand(SENSOR), 10000);
  check("… neuer Sensor „bereit“, Schritt 40 s", s && s.state === "bereit" && s.attributes.schritt_s === 40, s ? `${s.state} ${s.attributes.schritt_s}` : "fehlt");
  await dialog("sma_geraetetest", SMT);
  await sleep(5000);
  e = await geladen();
  await frischeProbe();
}

if (TEIL.includes("spaet")) {
  await lauf({ ablehnen: { 41259: [2290] } });
  s = await ende(400000);
  let n = await nachbau(), p = letzter(s);
  check("2290 abgelehnt: abgebrochen in „Entladen“, einmal „Automatik offen“", s?.state === "abgebrochen" && p.schritt === "entladen" && /^41259: Modbus 3/.test(p.info) &&
    p.rueckweg === "geschrieben" && J(n.geschrieben_werte.slice(-6)) === J(OFFEN), J(p));
  check("… vor 2290 stand schon die Grenze 500 W, nie mehr erzwungen", n.zwang_max_w === 500, `${n.zwang_max_w} W`);
  await still("2290 abgelehnt");
  await lauf({ zu_viel_w: 4000 });
  s = await ende(400000);
  n = await nachbau(); p = letzter(s);
  check("Akku lädt mit 4000 statt 500 W: Abbruch „leistung_zu_hoch“, Rückweg geschrieben", s?.state === "abgebrochen" && p.schritt === "netzladen" &&
    p.grund === "leistung_zu_hoch" && p.rueckweg === "geschrieben", J(p));
  await still("zu hohe Leistung");
}

if (TEIL.includes("rueckfall")) {
  await lauf({ kein_rueckfall: true, kein_netzladen: true });
  s = await ende(700000);
  const n = await nachbau(), p = eintrag(s, "rueckfall");
  check("2289 lädt nicht aus dem Netz: „Netzladen“ folgt nicht, Rest läuft weiter", eintrag(s, "netzladen").ergebnis === "folgt_nicht" &&
    eintrag(s, "entladen").ergebnis === "folgt", J([eintrag(s, "netzladen").mittel_w, eintrag(s, "entladen").mittel_w]));
  check("kein Rückfall: „folgt nicht“, Sperre am Ende aufgehoben", s?.state === "fertig" && p.ergebnis === "folgt_nicht" && p.grund === "kein_rueckfall" &&
    p.aufgehoben === true && p.danach_w === 1000, J(p));
  check("… genau einmal „Automatik offen“ nach der Sperre", J(n.geschrieben_werte.slice(-6)) === J(OFFEN) &&
    J(n.geschrieben_werte.slice(-12, -6)) === J([[41259, 1438], [40793, 0], [40797, 0], [40795, FREI], [40799, 0], [40801, 0]]), J(n.geschrieben_werte.slice(-12)));
  await still("kein Rückfall");
}

if (TEIL.includes("ignoriert")) {
  r = await dialog("sma_geraetetest", { ...SMT, smt_entladen: false });
  await sleep(5000);
  e = await geladen();
  await frischeProbe();
  await lauf({ folgt_nicht: true });
  s = await ende(700000);
  const P = s ? s.attributes.protokoll : [];
  check("SMA ignoriert alles: fertig, kein Befehl „folgt“", s?.state === "fertig" && P.filter((p) => ["entladen_sperren", "grenzen", "netzladen"].includes(p.schritt))
    .every((p) => p.ergebnis === "folgt_nicht"), J(P.map((p) => [p.schritt, p.ergebnis, p.grund])));
  check("… „Entladen“ ohne Häkchen übersprungen, 2290 nie geschrieben", eintrag(s, "entladen").grund === "entladen_nicht_erlaubt" &&
    !(await nachbau()).geschrieben_werte.some(([, w]) => w === 2290));
  check("… Rückfall nicht prüfbar (Sperre wirkte nicht), Hinweis auf ein zweites Programm", eintrag(s, "rueckfall").grund === "sperre_wirkte_nicht" &&
    /anderes Programm|another program/.test(s.attributes.hinweis || ""), `${J(eintrag(s, "rueckfall"))} ${s?.attributes.hinweis}`);
  await dialog("sma_geraetetest", SMT);
  await sleep(5000);
  e = await geladen();
}

if (TEIL.includes("dialog")) {
  r = await dialog("wechselrichter", { wr_typ: "fronius", wr_host: "", wr_port: 502, wr_geraet: 3 });
  await sleep(5000);
  e = await geladen();
  check("Wechsel auf Fronius: Knöpfe und Sensor weg", !!(await bis(async () => !(await id("sma_geraetetest_start")) &&
    !(await id("sma_geraetetest_stopp")) && !(await id("sma_geraetetest")), 15000)));
  await dialog("wechselrichter", { wr_typ: "sma", wr_host: ADR, wr_port: PORT, wr_geraet: 3 });
  await sleep(5000);
  e = await geladen();
  const f = await dialog("sma_geraetetest");
  check("… zurück auf SMA: neu erlauben nötig", (f.data_schema || []).find((x) => x.name === "smt_erlaubt")?.default === false && !(await id("sma_geraetetest_start")));
  await dialog("sma_geraetetest", SMT);
  await sleep(5000);
  check("… wieder erlaubt: Knöpfe da", !!(await bis(() => id("sma_geraetetest_start"), 15000)));
}
r = await dialog("sma_geraetetest", { ...SMT, smt_erlaubt: false });
await sleep(5000);
e = await geladen();
check("Häkchen heraus: Knöpfe und Sensor weg", !!(await bis(async () => !(await id("sma_geraetetest_start")) &&
  !(await id("sma_geraetetest_stopp")) && !(await id("sma_geraetetest")), 15000)));
{
  const f = await dialog("sma_geraetetest"), v = (k) => (f.data_schema || []).find((x) => x.name === k)?.default;
  check("… auch die Bestätigung ist weg, die Zeiten bleiben", v("smt_bestaetigt") === false && v("smt_rueckfall") === 60 && v("smt_schritt") === 30);
}

await dienst("sma_wr", "zuruecksetzen");
const log = execFileSync("sh", ["-c", `docker logs ${CONTAINER} 2>&1`], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
const fehler = log.split("\n").filter((z) => /ERROR|Traceback|never retrieved/.test(z) && /byd_hvs_manager|sma_wr|never retrieved/.test(z));
check("keine Fehler im Protokoll", fehler.length === 0, fehler.slice(0, 3).join(" | ").slice(0, 400));
check("Protokoll ohne Adresse in SMA-Zeilen", !log.split("\n").some((z) => /SMA/.test(z) && z.includes(ADR)));

ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
