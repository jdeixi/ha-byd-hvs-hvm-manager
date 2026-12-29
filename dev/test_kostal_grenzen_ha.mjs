// Kostal: Grenzen nach dem Gerätetest prüfen und zurückstellen (Z-214) im Wegwerf-HA gegen den Nachbau – nur am Nachbau:
//   OHNE_FM=1 KOSTAL_WR=1 HA_CONTAINER=… HA_PORT=… sh dev/wegwerf_ha.sh <Ordner> start
//   HA_CONTAINER=… HA_TEST_URL=… node dev/test_kostal_grenzen_ha.mjs <Ordner>
// Prüft: Knopf nur mit Häkchen; bei offenen Grenzen, ohne früheren Lauf, auf „Intern“, für normale Benutzer und solange der
// letzte Befehl gilt: abgelehnt mit Grund, nichts geschrieben; Teil 1 ohne Netzladen öffnet die Grenzen am Ende einmal; das
// Logbuch nennt die Uhrzeit für „Intern“; nach der Wartezeit das Urteil im Logbuch und im Sensor, auch nach einem Neuladen;
// der Knopf schreibt genau einmal 1034 = 0 und die Grenzen von vorher; danach kein Schreiben; keine Fehler im Protokoll.
// Der Nachbau behält geschriebene Grenzen hier auch nach der Wartezeit (``grenzen_bleiben``). Nur Testdaten.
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
/** Wartet auf die Zeile: HA schreibt das Logbuch mit einigen Sekunden Verzug. → [gefunden, alle Zeilen] */
const zeile = async (ab, muster) => { let alle = []; const da = await bis(async () => { alle = await logbuch(ab); return alle.some((y) => muster.test(y)); }, 20000); return [!!da, J(alle.slice(-4))]; };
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

let r = await dialog("wechselrichter", { wr_typ: "kostal", wr_host: ADR, wr_port: PORT, wr_geraet: 71 });
check("Kostal gewählt", r.type === "create_entry", r.type);
await sleep(4000);
e = await geladen();
const probeId = await bis(() => id("kostal_probe"), 30000), probeKnopf = await id("kostal_probe_knopf");
check("Probe bestanden", !!(await bis(async () => (await zustand(probeId))?.state === "bestanden", 60000)));
check("ohne Häkchen: kein Knopf", !(await id("kostal_grenzen_zurueck")));
const KT = { kt_erlaubt: true, kt_bestaetigt: true, kt_wartezeit: 30, kt_netzladen: false, kt_schritt: 30, kt_ui: "V01.30.00" };
r = await dialog("kostal_geraetetest", KT);
check("Dialog gespeichert", r.type === "create_entry", `${r.type} ${J(r.errors || {})}`);
await sleep(4000);
e = await geladen();
const GRENZEN = await bis(() => id("kostal_grenzen_zurueck"), 20000), START = await id("kostal_geraetetest_start");
const STOPP = await id("kostal_geraetetest_stopp"), SENSOR = await id("kostal_geraetetest");
check("mit Häkchen: Knopf da, mit Namen", /Kostal-Grenzen zurückstellen|Reset Kostal limits/.test((await zustand(GRENZEN))?.attributes.friendly_name || ""), GRENZEN);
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

const zurueck = async () => { try { await dienst("button", "press", { entity_id: GRENZEN }); return null; } catch (y) { return y; } };
const geschrieben = async () => (await nachbau()).geschrieben_werte;
const setzen = (daten) => dienst("kostal_wr", "setzen", daten);
const zu = () => setzen({ werte: { 1038: ["f32", 0], 1040: ["f32", 0] } });
const urteil = (soll, ms = 130000) => bis(async () => { const g = (await zustand(SENSOR))?.attributes.grenzen; return g?.urteil === soll ? g : null; }, ms);
const ABGELEHNT = /Die Grenzen sind nicht zurückgestellt|The limits were not reset|kostal_grenzen_nicht_moeglich/;
let s, x, z;

// ---- Ablehnen, ohne zu schreiben ----
await frischeProbe();
x = await zurueck();
check("Grenzen offen: abgelehnt, nichts zurückzustellen", x && /nichts zurückzustellen|nothing to reset/.test(grund(x)), x ? grund(x) : "nicht abgelehnt");
await setzen({ schreiben_erlaubt: true, wartezeit_s: 30, grenzen_bleiben: true, werte: { 582: ["s16", -1500] } });
await zu();
x = await zurueck();
check("Grenzen 0, noch kein Lauf: abgelehnt, frühere Grenzen unbekannt", x && ABGELEHNT.test(grund(x)) &&
  /kennt die Grenzen von vorher nicht|does not know the earlier limits/.test(grund(x)), x ? grund(x) : "nicht abgelehnt");
x = await starten();
check("Grenzen 0: der Gerätetest nennt den Knopf", x && /Kostal-Grenzen zurückstellen|Reset Kostal limits/.test(grund(x)), x ? grund(x) : "nicht abgelehnt");
check("… bis hier nichts geschrieben", (await geschrieben()).length === 0);

// ---- Teil 1 ohne Netzladen und ohne Entladen: Grenzen sind das Letzte, was er schreibt ----
// Mindest-Ladestand 50 % bei 57 %: genug zum Starten (5 Punkte), zu wenig für „Entladen“ (10 Punkte)
await setzen({ werte: { 1038: ["f32", 5000], 1040: ["f32", 5000], 1042: ["f32", 50] } });
const t1 = await haJetzt();
x = await starten();
check("Teil 1 ohne Netzladen: gestartet", x === null, x ? grund(x) : "");
x = await zurueck();
check("während des Laufs: Knopf abgelehnt", x && ABGELEHNT.test(grund(x)), x ? grund(x) : "nicht abgelehnt");
s = await bis(async () => { const y = await zustand(SENSOR); return y && y.state !== "laeuft" ? y : null; }, 420000);
check("… fertig", s?.state === "fertig", s ? `${s.state} ${J(s.attributes.protokoll.slice(-1))}` : "läuft noch");
z = await geschrieben();
check("… er schrieb nie einen Sollwert (1034)", z.length > 6 && !z.some(([g]) => g === 1034), J(z.slice(-5)));
check("… zuletzt 500/500 aus dem Schritt „Grenzen“, dann genau einmal die Grenzen von vorher",
  J(z.slice(-4)) === J([[1038, 500], [1040, 500], [1038, 5000], [1040, 5000]]), J(z.slice(-6)));
let [da, alle] = await zeile(t1, /^einmal 1038\/1040 wie vorher geschrieben, danach nichts mehr$/);
check("… das steht im Logbuch", da, alle);
s = await urteil("stehen");
check("… danach nachgesehen: beide offen", s && s.laden_w === 5000 && s.entladen_w === 5000 && !!s.zeit, J(s));
check("… dabei nichts mehr geschrieben", (await geschrieben()).length === z.length);
[da, alle] = await zeile(t1, /^Grenzen geprüft: 1038 = 5000 W, 1040 = 5000 W, beide sind wieder offen/);
check("… Logbuch: Ergebnis der Prüfung", da, alle);
await setzen({ werte: { 1042: ["f32", 5] } });

// ---- Knopf: Grenzen stehen auf 0 ----
await neueProbe();
await zu();
const t2 = await haJetzt(), vorher = (await geschrieben()).length, protokoll = J((await zustand(SENSOR)).attributes.protokoll);
x = await zurueck();
check("Knopf bei 0/0: angenommen", x === null, x ? grund(x) : "");
z = (await geschrieben()).slice(vorher);
check("… schreibt genau einmal 1034 = 0, 1038/1040 = 5000", J(z) === J([[1034, 0], [1038, 5000], [1040, 5000]]), J(z));
[da, alle] = await zeile(t2, /^Grenzen zurückstellen: einmal 1034 = 0 W, 1038 = 5000 W, 1040 = 5000 W geschrieben\..*Stell den Kostal erst ab \d\d:\d\d Uhr wieder auf intern/);
check("… Logbuch: was geschrieben wurde und ab wann „Intern“ geht", da, alle);
s = await zustand(SENSOR);
check("… Protokoll des letzten Tests unverändert, Sensor nennt die Uhrzeit", J(s.attributes.protokoll) === protokoll && !!s.attributes.grenzen?.intern_ab, J(s.attributes.grenzen));
x = await zurueck();
check("… gleich noch einmal: abgelehnt, mit der Uhrzeit", x && /ab \d\d:\d\d Uhr noch einmal drücken|press again from \d\d:\d\d/.test(grund(x)), x ? grund(x) : "nicht abgelehnt");
x = await druecken();
check("… ein neuer Test startet auch erst danach", x && STEHT.test(grund(x)), x ? grund(x) : "nicht abgelehnt");
r = await dialog("kostal_geraetetest", { ...KT, kt_schritt: 40 });  // lädt 2.0 neu, mitten in der Wartezeit
check("… Dialog in der Wartezeit geändert (2.0 lädt neu)", r.type === "create_entry", r.type);
await sleep(4000);
e = await geladen();
s = await urteil("stehen");
check("… nach dem Neuladen trotzdem nachgesehen: beide offen", s && s.laden_w === 5000 && s.entladen_w === 5000, J(s));
check("… insgesamt bleibt es bei drei Schreib-Anfragen", (await geschrieben()).length === vorher + 3);

// ---- Der Kostal stellt danach wieder auf 0: Urteil „zu wenig“ ----
await neueProbe();
await zu();
const t3 = await haJetzt();
x = await zurueck();
check("Knopf noch einmal (Werte aus dem letzten Test): angenommen", x === null, x ? grund(x) : "");
await sleep(35000);
await zu();
s = await urteil("klein");
check("… wieder 0/0: Urteil „klein“", s && s.laden_w === 0 && s.entladen_w === 0, J(s));
[da, alle] = await zeile(t3, /^Grenzen geprüft: 1038 = 0 W, 1040 = 0 W\. Das ist zu wenig, .*„Kostal-Grenzen zurückstellen“/);
check("… Logbuch: zu wenig, mit dem Knopf", da, alle);

// ---- Gerät lehnt ab; auf „Intern“; normaler Benutzer ----
await neueProbe();
await setzen({ ausnahme_schreiben: 4 });
x = await zurueck();
check("Kostal lehnt ab: der Knopf meldet es", x && ABGELEHNT.test(grund(x)), x ? grund(x) : "keine Meldung");
await setzen({ ausnahme_schreiben: null });
const z1 = (await geschrieben()).length;
await setzen({ werte: { 1080: ["u16", 0] } });
x = await zurueck();
check("auf „Intern“: abgelehnt, Grund genannt", x && /Extern über Protokoll \(Modbus TCP\)|External via protocol \(Modbus TCP\)/.test(grund(x)), x ? grund(x) : "nicht abgelehnt");
await setzen({ werte: { 1080: ["u16", 2] } });
const un = `nutzer${Date.now()}`, pw = crypto.randomUUID();
const nu = await ha.callWS({ type: "config/auth/create", name: "Kein Admin", group_ids: ["system-users"], local_only: false });
await ha.callWS({ type: "config/auth_provider/homeassistant/create", user_id: nu.user.id, username: un, password: pw });
const jpost = async (p, b) => (await fetch(URL0 + p, { method: "POST", headers: { "Content-Type": "application/json" }, body: J(b) })).json();
let lf = await jpost("/auth/login_flow", { client_id: URL0 + "/", handler: ["homeassistant", null], redirect_uri: URL0 + "/" });
lf = await jpost(`/auth/login_flow/${lf.flow_id}`, { client_id: URL0 + "/", username: un, password: pw });
const tok = (await (await fetch(URL0 + "/auth/token", { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" },
  body: `grant_type=authorization_code&code=${lf.result}&client_id=${encodeURIComponent(URL0 + "/")}` })).json()).access_token;
if (check("Normaler Benutzer angemeldet", !!tok, J(lf).slice(0, 200))) {
  const r7 = await fetch(URL0 + "/api/services/button/press", { method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${tok}` }, body: J({ entity_id: GRENZEN }) });
  await r7.text();
  check("Knopf als normaler Benutzer: abgelehnt", !r7.ok, `${r7.status}`);
}
check("… beides hat nichts geschrieben", (await geschrieben()).length === z1);

// ---- Häkchen heraus ----
r = await dialog("kostal_geraetetest", { ...KT, kt_erlaubt: false });
check("Häkchen heraus gespeichert", r.type === "create_entry", r.type);
await sleep(5000);
e = await geladen();
check("Häkchen heraus: Knopf weg", !!(await bis(async () => !(await id("kostal_grenzen_zurueck")), 15000)));

const n = await nachbau();
check("nur 1034/1038/1040 geschrieben", n.geschrieben_werte.every(([g]) => [1034, 1038, 1040].includes(g)));
check("nie eine Seriennummer gelesen", n.serien === 0, J(n.serien));
await dienst("kostal_wr", "zuruecksetzen");
const log = execFileSync("sh", ["-c", `docker logs ${CONTAINER} 2>&1`], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
const fehler = log.split("\n").filter((z) => /ERROR|Traceback/.test(z) && /byd_hvs_manager|kostal_wr/.test(z));
check("keine Fehler im Protokoll", fehler.length === 0, fehler.slice(0, 3).join(" | ").slice(0, 400));
check("Protokoll ohne Adresse in Kostal-Zeilen", !log.split("\n").some((z) => /Kostal/.test(z) && z.includes(ADR)));

ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
