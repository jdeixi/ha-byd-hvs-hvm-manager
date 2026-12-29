// Kostal-Gerätetest (Stufe 4, Z-079) im Wegwerf-HA gegen den Nachbau dev/nachbau/kostal_wr – nur am Nachbau:
//   OHNE_FM=1 KOSTAL_WR=1 HA_CONTAINER=… HA_PORT=… sh dev/wegwerf_ha.sh <Ordner> start
//   HA_CONTAINER=… HA_TEST_URL=… node dev/test_kostal_geraetetest_ha.mjs <Ordner>
// Prüft: Menüpunkt nur mit Kostal; ohne Häkchen keine Knöpfe, kein Sensor, nie ein Schreiben; Dialog verlangt Bestätigung
// und Wartezeit; Vorbedingungen (1080 ≠ 2, Ladestand) lehnen den Start ab, ohne zu schreiben; ganzer Lauf (je Schritt
// 30 s): nur 1034/1038/1040, 1034 höchstens 500 W, Urteile je Schritt, zurück auf automatisch, danach kein Schreiben
// mehr; Abbruch per Knopf, bei Ausnahme des Geräts, bei falschem Zurücklesen und beim Neuladen: einmal der Rückweg, dann
// nichts mehr; Häkchen heraus → Knöpfe und Sensor weg; nie eine Seriennummer gelesen; keine Fehler im Protokoll.
// Nur Testdaten.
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

for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 180) process.exit(2); await sleep(1000); }
const ha = await haTest(dir);
for (let i = 0; i < 120; i++) { if ((await ha.callWS({ type: "get_config" })).state === "RUNNING") break; await sleep(1000); }
const eintraege = (domain) => ha.callWS({ type: "config_entries/get", domain });
const dienst = (d, s, data = {}, antwort = false) => ha.callWS({ type: "call_service", domain: d, service: s, service_data: data, ...(antwort ? { return_response: true } : {}) });
const nachbau = async () => (await dienst("kostal_wr", "zustand", {}, true)).response;
const zustand = async (id) => (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id === id);
const bis = async (f, ms = 20000) => { const t = Date.now(); for (;;) { const v = await f(); if (v || Date.now() - t > ms) return v; await sleep(1000); } };
const haJetzt = async () => (await (await ha.fetchWithAuth("/api/template", { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ template: "{{ utcnow().isoformat() }}" }) })).text()).trim();
const logbuch = async (ab) => (await ha.callWS({ type: "logbook/get_events", start_time: ab })).map((x) => x.message || "");

check("Nachbau Kostal läuft", (await nachbau()) !== undefined);
await dienst("kostal_wr", "zuruecksetzen");  // ab Werk: 1080 = 2, 514 = 57, 210 = 57,4, 582 = −800, 1038/1040 = 5000, 1042 = 5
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

check("Fronius: kein Menüpunkt „Kostal-Gerätetest“", !(await menue()).includes("kostal_geraetetest"), J(await menue()));
let r = await dialog("wechselrichter", { wr_typ: "kostal", wr_host: ADR, wr_port: PORT, wr_geraet: 71 });
check("Kostal gewählt", r.type === "create_entry", r.type);
await sleep(4000);
e = await geladen();
const probeId = await bis(() => id("kostal_probe"), 30000);
const probeKnopf = await id("kostal_probe_knopf");
const probe = await bis(async () => { const s = await zustand(probeId); return s && s.state === "bestanden" ? s : null; }, 60000);
check("Probe bestanden, ohne Hinweise (1080 = 2)", probe && J(probe.attributes.hinweise) === "[]", probe ? J(probe.attributes.hinweise) : "keine");
const m = await menue();
check("Kostal: Menüpunkt „Kostal-Gerätetest“ gleich nach „Wechselrichter“", m.indexOf("kostal_geraetetest") === m.indexOf("wechselrichter") + 1, J(m));
check("ohne Häkchen: keine Knöpfe, kein Sensor", !(await id("kostal_geraetetest_start")) && !(await id("kostal_geraetetest")));

// ---- Dialog ----
const KT = { kt_erlaubt: true, kt_bestaetigt: true, kt_wartezeit: 30, kt_netzladen: true, kt_schritt: 30,
  kt_ui: "V01.30.00" };
r = await dialog("kostal_geraetetest", { ...KT, kt_bestaetigt: false });
check("Dialog: ohne Bestätigung abgelehnt", r.type === "form" && r.errors?.kt_bestaetigt === "kt_bestaetigen", J(r.errors));
const { kt_wartezeit: _w, ...ohneWarte } = KT;
r = await dialog("kostal_geraetetest", ohneWarte);
check("Dialog: ohne Wartezeit abgelehnt", r.type === "form" && r.errors?.kt_wartezeit === "kt_wartezeit", J(r.errors));
r = await dialog("kostal_geraetetest", { ...KT, kt_wartezeit: 10 });
check("Dialog: Wartezeit unter 30 s abgelehnt (2.0 schreibt alle 10 s neu)", r.type === "form" || r.errors || r.message,
  `${r.type} ${J(r.errors || r.message || {})}`);
r = await dialog("kostal_geraetetest", KT);
check("Dialog: gespeichert", r.type === "create_entry", `${r.type} ${J(r.errors || {})}`);
await sleep(4000);
e = await geladen();
const START = await bis(() => id("kostal_geraetetest_start"), 20000), STOPP = await id("kostal_geraetetest_stopp");
const SENSOR = await id("kostal_geraetetest");
check("mit Häkchen: Knöpfe und Sensor da", !!START && !!STOPP && !!SENSOR && !!(await id("kostal_grenzen_zurueck")), J([START, STOPP, SENSOR]));
let s = await bis(() => zustand(SENSOR), 10000);
check("Sensor „bereit“, Wartezeit 30 s, Schritt 30 s", s && s.state === "bereit" && s.attributes.wartezeit_s === 30 && s.attributes.schritt_s === 30,
  s ? `${s.state} ${s.attributes.wartezeit_s} ${s.attributes.schritt_s}` : "fehlt");
check("bis hier: keine einzige Schreib-Anfrage", (await nachbau()).schreiben === 0, J(await nachbau()));

const druecken = async () => { try { await dienst("button", "press", { entity_id: START }); return null; } catch (x) { return x; } };
// Ablehnung: Text der Meldung oder (falls HA nur den Schlüssel schickt) Schlüssel + Platzhalter
const grund = (x) => `${x?.message || ""} ${x?.translation_key || ""} ${J(x?.translation_placeholders || {})}`;
const STEHT = /steht nach dem letzten Lauf noch still|still stands still after the last run/;
/** Kam der Rückweg eines abgebrochenen Laufs an, steht der Akku bis zum Ende der Wartezeit (30 s + 60 s): so lange warten. */
const starten = async () => {
  for (let i = 0; ; i++) {
    const y = await druecken();
    if (!y || i >= 12 || !STEHT.test(grund(y))) return y;
    await sleep(10000);
  }
};
// nach dem Neuladen macht 2.0 selbst eine neue Probe; erst danach ist die Wortfolge bestätigt
const frischeProbe = () => bis(async () => { const p = await zustand(probeId);
  return p && p.state === "bestanden" && p.attributes.zeit && Date.now() - Date.parse(p.attributes.zeit) < 90000 ? p : null; }, 60000);
const neueProbe = async () => {
  const t0 = (await zustand(probeId)).attributes.zeit;
  await dienst("button", "press", { entity_id: probeKnopf });
  return bis(async () => { const p = await zustand(probeId); return p.attributes.zeit !== t0 && p.state === "bestanden" ? p : null; }, 60000);
};

/** Kam der Rückweg nicht an, hält der Wechselrichter vielleicht noch den Befehl: So lange (30 s Wartezeit + 60 s) startet kein
 * neuer Lauf. Danach startet der nächste wieder. */
async function nachlauf(name) {
  const y = await starten();
  check(`${name}: neuer Start abgelehnt, mit der Uhrzeit, ab der es geht`,
    y && /ab \d\d:\d\d Uhr neu starten|start again from \d\d:\d\d/.test(grund(y)), y ? grund(y) : "nicht abgelehnt");
  await sleep(95000);
}

/** Lehnte der Wechselrichter jeden Wert ab, gilt dort nichts: Der nächste Lauf darf sofort. Bricht ihn im Vorlauf ab. */
async function sofort(name) {
  const y = await druecken();
  check(`${name}: neuer Start geht sofort`, y === null, y ? grund(y) : "");
  await dienst("button", "press", { entity_id: STOPP });
  await bis(async () => (await zustand(SENSOR)).state === "abgebrochen", 30000);
}

// ---- Vorbedingungen: lehnen ab, schreiben nichts ----
check("nach dem Neuladen: frische Probe", !!(await frischeProbe()));
await dienst("kostal_wr", "setzen", { werte: { 1080: ["u16", 0] } });
let x = await starten();
check("1080 = 0: Start abgelehnt, Grund genannt", x && /Extern über Protokoll \(Modbus TCP\)|External via protocol \(Modbus TCP\)/.test(grund(x)), x ? grund(x) : "nicht abgelehnt");
await dienst("kostal_wr", "setzen", { werte: { 1080: ["u16", 2], 514: ["u16", 85], 210: ["f32", 85.2] } });
x = await starten();
check("Ladestand 85 %: Start abgelehnt", x && /30 und 80|30 and 80/.test(grund(x)), x ? grund(x) : "nicht abgelehnt");
await dienst("kostal_wr", "setzen", { werte: { 514: ["u16", 57], 210: ["f32", 57.4], 1042: ["f32", 55.0] } });
x = await starten();
check("Ladestand 57 % bei Mindest-Ladestand 55 %: Start abgelehnt", x && /Mindest-Ladestand|minimum state of charge/.test(grund(x)),
  x ? grund(x) : "nicht abgelehnt");
await dienst("kostal_wr", "setzen", { werte: { 1042: ["f32", 5.0] } });
x = await starten();
check("Schreiben im Nachbau aus: Start geht", x === null, x ? x.message : "");
s = await bis(async () => { const z = await zustand(SENSOR); return z.state === "abgebrochen" ? z : null; }, 90000);
const p0 = s ? s.attributes.protokoll : [];
check("… bricht beim ersten Schreiben ab (Ausnahme 1), Rückweg abgelehnt", s && p0.length && p0[p0.length - 1].grund === "schreiben_abgelehnt" &&
  J(p0[p0.length - 1].rueckweg_abgelehnt) === J(["1034", "1038", "1040"]), s ? J(p0[p0.length - 1]) : "nicht abgebrochen");
let n = await nachbau();
check("… Nachbau hat nichts übernommen", J(n.befehl) === "{}" && n.geschrieben_werte.length === 0, J(n.befehl));
await sofort("Schreiben im Nachbau aus");
await dienst("kostal_wr", "zuruecksetzen");

// ---- ganzer Lauf ----
// Akku lädt vorher mit 1500 W (ab Werk 800 W): bei 200–800 W wäre „Netzladen −500“ nicht prüfbar (wie_vorher)
await dienst("kostal_wr", "setzen", { schreiben_erlaubt: true, wartezeit_s: 30, werte: { 582: ["s16", -1500] } });
check("Probe neu", !!(await neueProbe()));
const t1 = await haJetzt();
x = await starten();
check("ganzer Lauf: gestartet", x === null, x ? x.message : "");
s = await bis(async () => { const z = await zustand(SENSOR); return z && z.state !== "laeuft" ? z : null; }, 420000);
const P = s ? s.attributes.protokoll : [];
const erg = Object.fromEntries(P.map((p) => [p.schritt, p.ergebnis]));
check("ganzer Lauf: fertig", s && s.state === "fertig", s ? `${s.state} ${J(P.slice(-1))}` : "läuft noch");
check("Laden sperren: folgt (lud vorher mit 1500 W)", erg.laden_sperren === "folgt", J(P.find((p) => p.schritt === "laden_sperren")));
check("Entladen sperren: nicht prüfbar (entlud vorher nicht)", erg.entladen_sperren === "nicht_pruefbar", J(P.find((p) => p.schritt === "entladen_sperren")));
check("Grenzen 500 W: folgt", erg.grenzen === "folgt", J(P.find((p) => p.schritt === "grenzen")));
check("Netzladen 500 W: folgt", erg.netzladen === "folgt", J(P.find((p) => p.schritt === "netzladen")));
check("Entladen 500 W: folgt", erg.entladen === "folgt", J(P.find((p) => p.schritt === "entladen")));
check("Zurück auf automatisch: folgt", erg.zurueck === "folgt", J(P.find((p) => p.schritt === "zurueck")));
// Z-091: Jeder Schritt notiert, was die Register beim Zurücklesen zeigten (der Nachbau zeigt genau das Geschriebene)
const gl = (name) => (P.find((p) => p.schritt === name) || {}).zurueck_gelesen;
check("Protokoll: zurückgelesen je Schritt (Grenzen 1038/1040 = 500, Netzladen 1034 = −500)",
  J(gl("grenzen")) === J({ 1038: [500, 500], 1040: [500, 500] }) && J((gl("netzladen") || {})[1034]) === J([-500, -500])
  && Object.keys(gl("netzladen") || {}).length === 3 && J((gl("laden_sperren") || {})[1038]) === J([0, 0]), J({ grenzen: gl("grenzen"), netzladen: gl("netzladen"), laden_sperren: gl("laden_sperren") }));
n = await nachbau();
const regs = new Set(n.geschrieben_werte.map(([reg]) => reg));
check("nur 1034/1038/1040 geschrieben, 1034 höchstens 500 W", [...regs].every((g) => [1034, 1038, 1040].includes(g)) &&
  n.geschrieben_werte.every(([reg, w]) => reg !== 1034 || Math.abs(w) <= 500), J([...regs]));
check("1034 = −500 und +500 kamen an", n.geschrieben_werte.some(([g, w]) => g === 1034 && w === -500) &&
  n.geschrieben_werte.some(([g, w]) => g === 1034 && w === 500));
check("Nachbau regelt wieder intern", n.extern === false, J(n.wirkt));
const zahl = n.geschrieben_werte.length;
await sleep(15000);
check("nach dem Ende: kein Schreiben mehr", (await nachbau()).geschrieben_werte.length === zahl);
const lb = await logbuch(t1);
check("Logbuch: Start, Schritte, fertig", lb.some((z) => /startet/.test(z)) && lb.some((z) => /„Netzladen 500 W“: folgt/.test(z)) &&
  lb.some((z) => z === "fertig"), J(lb.filter((z) => /Gerätetest|folgt|fertig|startet/.test(z)).slice(0, 4)));
const st = await zustand("select.kostal_speicher_steuermodus");
check("trockener Steuermodus unberührt („auto“)", st && st.state === "auto", st ? st.state : "fehlt");

// ---- Abbruch per Knopf ----
await dienst("kostal_wr", "zuruecksetzen");
await dienst("kostal_wr", "setzen", { schreiben_erlaubt: true, wartezeit_s: 30 });
await neueProbe();
x = await starten();
check("Abbruch-Lauf gestartet", x === null, x ? x.message : "");
await bis(async () => (await nachbau()).geschrieben_werte.length >= 2, 90000);
await dienst("button", "press", { entity_id: STOPP });
s = await bis(async () => { const z = await zustand(SENSOR); return z.state === "abgebrochen" ? z : null; }, 30000);
const pa = s ? s.attributes.protokoll.slice(-1)[0] : {};
check("Knopf: abgebrochen, Grund „knopf“, Rückweg 1034 = 0, Grenzen wie vorher", s && pa.grund === "knopf" &&
  J(pa.rueckweg) === J({ 1034: 0, 1038: 5000, 1040: 5000 }), J(pa));
n = await nachbau();
check("… die letzten drei Schreib-Anfragen sind der Rückweg", J(n.geschrieben_werte.slice(-3)) === J([[1034, 0], [1038, 5000], [1040, 5000]]),
  J(n.geschrieben_werte.slice(-4)));
const z2 = n.geschrieben_werte.length;
await sleep(25000);
check("… danach nichts mehr geschrieben", (await nachbau()).geschrieben_werte.length === z2);
await neueProbe();
x = await druecken();
check("… neuer Start erst, wenn der Akku nicht mehr steht: abgelehnt, mit der Uhrzeit",
  x && STEHT.test(grund(x)) && /ab \d\d:\d\d Uhr neu starten|start again from \d\d:\d\d/.test(grund(x)), x ? grund(x) : "nicht abgelehnt");

// ---- Wolken (Z-094): Überschuss fällt während des Tests ----
const eintrag = (z, name) => (z?.attributes?.protokoll || []).find((p) => p.schritt === name);
const bisEintrag = (name) => bis(async () => { const z = await zustand(SENSOR); return z && (z.state !== "laeuft" || eintrag(z, name)) ? z : null; }, 200000);
await dienst("kostal_wr", "zuruecksetzen");
await dienst("kostal_wr", "setzen", { schreiben_erlaubt: true, wartezeit_s: 30, werte: { 582: ["s16", -1500] } });
await neueProbe();
const t2 = await haJetzt();
await starten();
await bis(async () => (await nachbau()).geschrieben_werte.some(([g, w]) => g === 1038 && w === 0), 90000);
await dienst("kostal_wr", "setzen", { werte: { 582: ["s16", -20] } }); // Sonne weg, noch während „Laden sperren“
s = await bisEintrag("laden_sperren");
check("Sonne weg: „Laden sperren“ zuerst „folgt“", eintrag(s, "laden_sperren")?.ergebnis === "folgt", J(eintrag(s, "laden_sperren")));
s = await bisEintrag("grenzen");
const lw = eintrag(s, "laden_sperren") || {}, gw = eintrag(s, "grenzen") || {};
check("… nach dem Freigeben lud er nicht: zurückgenommen auf „nicht prüfbar“", lw.ergebnis === "nicht_pruefbar" &&
  lw.grund === "lud_danach_nicht" && lw.zuerst === "folgt", J(lw));
check("… „Grenzen“ nicht prüfbar, obwohl der Vorlauf mit 1500 W lud", gw.ergebnis === "nicht_pruefbar" && gw.grund === "unter_grenze", J(gw));
await dienst("button", "press", { entity_id: STOPP });
await bis(async () => (await zustand(SENSOR)).state === "abgebrochen", 30000);
check("… Logbuch nennt die Nachprüfung", (await logbuch(t2)).some((z) => /„Laden sperren“ nachgeprüft: nicht prüfbar/.test(z)));
await dienst("kostal_wr", "zuruecksetzen");
await dienst("kostal_wr", "setzen", { schreiben_erlaubt: true, wartezeit_s: 30, werte: { 582: ["s16", -1500] } });
await neueProbe();
await starten();
await bisEintrag("entladen_sperren");
await dienst("kostal_wr", "setzen", { werte: { 582: ["s16", -460] } }); // Überschuss fällt knapp unter die Grenze
s = await bisEintrag("netzladen");
check("Überschuss fällt auf 460 W: „Grenzen“ nicht prüfbar (gefallen), „Laden sperren“ bleibt „folgt“",
  eintrag(s, "grenzen")?.grund === "gefallen" && eintrag(s, "grenzen")?.ergebnis === "nicht_pruefbar" &&
  eintrag(s, "laden_sperren")?.ergebnis === "folgt", J([eintrag(s, "laden_sperren"), eintrag(s, "grenzen")]));
check("… „Netzladen“ trifft 500 W genau: folgt", eintrag(s, "netzladen")?.ergebnis === "folgt", J(eintrag(s, "netzladen")));
await dienst("button", "press", { entity_id: STOPP });
await bis(async () => (await zustand(SENSOR)).state === "abgebrochen", 30000);

// ---- 1038/1040 zeigen den Wert ab Werk (vielleicht wie am G1): notiert, kein Abbruch; 582 entscheidet ----
await dienst("kostal_wr", "zuruecksetzen");
await dienst("kostal_wr", "setzen", { schreiben_erlaubt: true, wartezeit_s: 30, zeigt_grenze: true });
await neueProbe();
await starten();
s = await bis(async () => { const z = await zustand(SENSOR);
  return z && (z.state !== "laeuft" || (z.attributes.protokoll || []).some((p) => p.schritt === "laden_sperren")) ? z : null; }, 120000);
const pg = s ? (s.attributes.protokoll || []).find((p) => p.schritt === "laden_sperren") || {} : {};
check("1038 zeigt 5000 statt 0: Schritt notiert es, läuft weiter, Urteil aus 582", s && s.state === "laeuft" &&
  pg.ergebnis === "folgt" && J(pg.zurueck_abweichend) === J({ 1038: 5000 }), s ? `${s.state} ${J(pg)}` : "");
await dienst("button", "press", { entity_id: STOPP });
await bis(async () => (await zustand(SENSOR)).state === "abgebrochen", 30000);

// ---- Abbruch: Sollwert 1034 zeigt nicht den Befehl (streng) ----
await dienst("kostal_wr", "zuruecksetzen");
await dienst("kostal_wr", "setzen", { schreiben_erlaubt: true, wartezeit_s: 30, zeigt_sollwert: true });
await neueProbe();
await starten();
s = await bis(async () => { const z = await zustand(SENSOR); return z.state === "abgebrochen" ? z : null; }, 240000);
const pz = s ? s.attributes.protokoll.slice(-1)[0] : {};
check("1034 zeigt NaN statt −500: abgebrochen in „Netzladen“, Rückweg geschrieben", s && pz.grund === "zurueckgelesen" &&
  pz.schritt === "netzladen" && J(pz.rueckweg) === J({ 1034: 0, 1038: 5000, 1040: 5000 }), J(pz));

// ---- Abbruch: Ladestand fällt unter 25 % ----
await dienst("kostal_wr", "zuruecksetzen");
await dienst("kostal_wr", "setzen", { schreiben_erlaubt: true, wartezeit_s: 30 });
await neueProbe();
await starten();
await bis(async () => (await nachbau()).geschrieben_werte.length >= 2, 90000);
await dienst("kostal_wr", "setzen", { werte: { 514: ["u16", 20], 210: ["f32", 20.3] } });
s = await bis(async () => { const z = await zustand(SENSOR); return z.state === "abgebrochen" ? z : null; }, 60000);
const ps = s ? s.attributes.protokoll.slice(-1)[0] : {};
check("Ladestand 20 %: abgebrochen, Rückweg geschrieben", s && ps.grund === "ladestand_abbruch" &&
  J(ps.rueckweg) === J({ 1034: 0, 1038: 5000, 1040: 5000 }), J(ps));

// ---- Abbruch: Verbindung hängt (antwortet nach 2 Schreib-Anfragen nicht mehr) ----
await dienst("kostal_wr", "zuruecksetzen");
await dienst("kostal_wr", "setzen", { schreiben_erlaubt: true, wartezeit_s: 30, stumm_nach: 2 });
await neueProbe();
const t9 = Date.now();
await starten();
s = await bis(async () => { const z = await zustand(SENSOR); return z.state === "abgebrochen" ? z : null; }, 180000);
const ph = s ? s.attributes.protokoll.slice(-1)[0] : {};
check("Verbindung hängt: abgebrochen „lesefehler“, Rückweg versucht", s && ph.grund === "lesefehler" && !!ph.rueckweg_fehler,
  `${Math.round((Date.now() - t9) / 1000)} s ${J(ph)}`);
x = await starten();
check("… danach nicht „läuft schon“", !x || !/läuft schon|already running/.test(grund(x)), x ? grund(x) : "");
await nachlauf("Verbindung hängt");

// ---- Abbruch: Verbindung reißt mitten in der Antwort ab (nach 2 Schreib-Anfragen, dann immer; Z-099) ----
await dienst("kostal_wr", "zuruecksetzen");
await dienst("kostal_wr", "setzen", { schreiben_erlaubt: true, wartezeit_s: 30, kappt_nach: 2 });
await neueProbe();
await starten();
s = await bis(async () => { const z = await zustand(SENSOR); return z.state === "abgebrochen" ? z : null; }, 180000);
const pk = s ? s.attributes.protokoll.slice(-1)[0] : {};
check("Verbindung reißt ab: „lesefehler“ statt „fehler“, Eintrag im Protokoll", s && pk.grund === "lesefehler" &&
  pk.ergebnis === "abgebrochen" && pk.rueckweg_fehler === "IncompleteReadError", J(pk));
await nachlauf("Verbindung reißt ab");

// ---- Abbruch: Gerät lehnt ab (Ausnahme 4) ----
await dienst("kostal_wr", "zuruecksetzen");
await dienst("kostal_wr", "setzen", { schreiben_erlaubt: true, ausnahme_schreiben: 4 });
await neueProbe();
await starten();
s = await bis(async () => { const z = await zustand(SENSOR); return z.state === "abgebrochen" ? z : null; }, 90000);
const pe = s ? s.attributes.protokoll.slice(-1)[0] : {};
check("Ausnahme 4: abgebrochen „schreiben_abgelehnt“, nichts übernommen", s && pe.grund === "schreiben_abgelehnt" &&
  J((await nachbau()).befehl) === "{}", J(pe));
await sofort("Ausnahme 4");

// ---- Abbruch beim Neuladen (Dialog geändert) ----
await dienst("kostal_wr", "zuruecksetzen");
await dienst("kostal_wr", "setzen", { schreiben_erlaubt: true, wartezeit_s: 30 });
await neueProbe();
await starten();
await bis(async () => (await nachbau()).geschrieben_werte.length >= 2, 90000);
r = await dialog("kostal_geraetetest", { ...KT, kt_schritt: 40 });
check("Dialog während des Tests geändert", r.type === "create_entry", r.type);
await sleep(6000);
e = await geladen();
await frischeProbe();
n = await nachbau();
check("Neuladen: Rückweg geschrieben", J(n.geschrieben_werte.slice(-3)) === J([[1034, 0], [1038, 5000], [1040, 5000]]), J(n.geschrieben_werte.slice(-4)));
const z3 = n.geschrieben_werte.length;
await sleep(25000);
check("… danach nichts mehr geschrieben", (await nachbau()).geschrieben_werte.length === z3);
s = await bis(() => zustand(SENSOR), 10000);
check("… neuer Sensor „bereit“, Schritt 40 s", s && s.state === "bereit" && s.attributes.schritt_s === 40, s ? `${s.state} ${s.attributes.schritt_s}` : "fehlt");

// ---- „Alles zurücksetzen“ bricht den Test ab ----
await dienst("kostal_wr", "zuruecksetzen");
await dienst("kostal_wr", "setzen", { schreiben_erlaubt: true, wartezeit_s: 30 });
await neueProbe();
x = await starten();
check("Zurücksetzen-Lauf gestartet", x === null, x ? grund(x) : "");
await bis(async () => (await nachbau()).geschrieben_werte.length >= 2, 90000);
const zr = await ha.callWS({ type: `${NEU}/zuruecksetzen`, starten: true }).catch((y) => ({ fehler: y.message || y.code }));
s = await bis(async () => { const z = await zustand(SENSOR); return z && z.state === "abgebrochen" ? z : null; }, 30000);
const pr = s ? s.attributes.protokoll.slice(-1)[0] : {};
check("„Alles zurücksetzen“: Test abgebrochen, Rückweg geschrieben", s && pr.grund === "zuruecksetzen" &&
  J(pr.rueckweg) === J({ 1034: 0, 1038: 5000, 1040: 5000 }), `${J(zr).slice(0, 200)} ${J(pr)}`);
await bis(async () => { const z = await ha.callWS({ type: `${NEU}/zuruecksetzen` }); return z && z.phase !== "laeuft" ? z : null; }, 180000);
await sleep(3000);
e = await geladen();

// ---- Nur Admins: Knopf „starten“ als normaler Benutzer abgelehnt ----
await dienst("kostal_wr", "zuruecksetzen");
await dienst("kostal_wr", "setzen", { schreiben_erlaubt: true, wartezeit_s: 30 });
await neueProbe();
const un = `nutzer${Date.now()}`, pw = crypto.randomUUID();
const nu = await ha.callWS({ type: "config/auth/create", name: "Kein Admin", group_ids: ["system-users"], local_only: false });
await ha.callWS({ type: "config/auth_provider/homeassistant/create", user_id: nu.user.id, username: un, password: pw });
const jpost = async (p, b) => (await fetch(URL0 + p, { method: "POST", headers: { "Content-Type": "application/json" }, body: J(b) })).json();
let lf = await jpost("/auth/login_flow", { client_id: URL0 + "/", handler: ["homeassistant", null], redirect_uri: URL0 + "/" });
lf = await jpost(`/auth/login_flow/${lf.flow_id}`, { client_id: URL0 + "/", username: un, password: pw });
const tok = (await (await fetch(URL0 + "/auth/token", { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" },
  body: `grant_type=authorization_code&code=${lf.result}&client_id=${encodeURIComponent(URL0 + "/")}` })).json()).access_token;
if (check("Normaler Benutzer angemeldet", !!tok, J(lf).slice(0, 200))) {
  const z0 = (await nachbau()).geschrieben_werte.length;
  const r7 = await fetch(URL0 + "/api/services/button/press", { method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${tok}` }, body: J({ entity_id: START }) });
  const t7 = await r7.text(); await sleep(3000);
  check("Knopf als normaler Benutzer: abgelehnt, nichts geschrieben", !r7.ok && (await zustand(SENSOR)).state !== "laeuft" &&
    (await nachbau()).geschrieben_werte.length === z0, `${r7.status} ${t7.slice(0, 200)}`);
  const r8 = await fetch(URL0 + "/api/services/button/press", { method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${tok}` }, body: J({ entity_id: STOPP }) });
  check("Knopf „abbrechen“ darf jeder", r8.ok, `${r8.status}`);
}

// ---- Häkchen heraus ----
r = await dialog("kostal_geraetetest", { ...KT, kt_erlaubt: false });
check("Häkchen heraus gespeichert", r.type === "create_entry", r.type);
await sleep(5000);
e = await geladen();
check("Häkchen heraus: Knöpfe und Sensor weg", !!(await bis(async () => !(await id("kostal_geraetetest_start")) &&
  !(await id("kostal_geraetetest_stopp")) && !(await id("kostal_grenzen_zurueck")) && !(await id("kostal_geraetetest")), 15000)));

n = await nachbau();
check("nie eine Seriennummer gelesen", n.serien === 0, J(n.serien));
await dienst("kostal_wr", "zuruecksetzen");
const log = execFileSync("sh", ["-c", `docker logs ${CONTAINER} 2>&1`], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
const fehler = log.split("\n").filter((z) => /ERROR|Traceback/.test(z) && /byd_hvs_manager|kostal_wr/.test(z));
check("keine Fehler im Protokoll", fehler.length === 0, fehler.slice(0, 3).join(" | ").slice(0, 400));
check("Protokoll ohne Adresse in Kostal-Zeilen", !log.split("\n").some((z) => /Kostal/.test(z) && z.includes(ADR)));

ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
