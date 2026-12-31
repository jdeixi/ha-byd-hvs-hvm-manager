// Baustein 0 im Wegwerf-HA (Z-020): Zell- und Frühwarnung der Integration mit Nachbau byd_hvs und Test-Handy.
//   sh dev/wegwerf_ha.sh <Ordner> start ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_warnungen_ha.mjs <Ordner>
// Prüft: Dialog „Zell- und Frühwarnung“, Push mit Text und Link, gemeinsame Sperrzeit, BMS-Fehler immer, „Beobachten“
// sendet nicht, Test-Push, fehlendes Handy → Meldung in HA + Reparatur, Neustart behält die Sperrzeit, Frühwarnung mit
// künstlichem Tagesarchiv (Push, gleich wie der Kern, Wiederholzeit). Startet den Container einmal neu (docker restart, Name aus HA_CONTAINER, sonst zwei-null-ha).
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CONTAINER = process.env.HA_CONTAINER || "zwei-null-ha", NEU = "byd_hvs_manager";
const dir = process.argv[2];
if (!dir) { console.error("Ordner fehlt"); process.exit(2); }
let ok = 0, fail = 0;
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} ${name}${info !== "" ? `  (${info})` : ""}`); return cond; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const J = (x) => JSON.stringify(x);

async function verbinden() {
  for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 180) process.exit(2); await sleep(1000); }
  const ha = await haTest(dir);
  for (let i = 0; i < 120; i++) { if ((await ha.callWS({ type: "get_config" })).state === "RUNNING") break; await sleep(1000); }
  return ha;
}
let ha = await verbinden();
const svc = (domain, service, service_data = {}) => ha.callWS({ type: "call_service", domain, service, service_data });
const zustand = async (id) => (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id === id);
const bis = async (fn, ms = 15000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { const v = await fn(); if (v) return v; await sleep(300); } return null; };
const pushes = async () => ((await zustand("sensor.nachbau_handy")) || { attributes: { meldungen: [] } }).attributes.meldungen;
const haZeit = async () => (await (await ha.fetchWithAuth("/api/template", { method: "POST", body: J({ template: "{{ now().strftime('%H:%M:%S') }}" }) })).text()).trim();

// Nachbau byd_hvs einrichten (einmal)
if (!(await ha.callWS({ type: "config_entries/get", domain: "byd_hvs" })).length) {
  const f = await ha.api("/api/config/config_entries/flow", { handler: "byd_hvs" });
  check("Nachbau byd_hvs eingerichtet", f.type === "create_entry", f.type);
  await sleep(3000);
}
let eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (eintrag && eintrag.disabled_by) {  // von einer früheren Prüfung abgeschaltet
  await ha.callWS({ type: "config_entries/disable", entry_id: eintrag.entry_id, disabled_by: null });
  await bis(async () => (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0].state === "loaded", 30000);
  eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
}
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);

// sauber anfangen: gesunde Werte, Handy leer, Speicher der Warnungen weg (Eintrag aus, Datei löschen, Eintrag an)
await svc("byd_hvs", "nachbau_setzen", { werte: { error_number: "0", error_string: "No error", soc: 50 }, zellen: { "1.1": Array(16).fill(3300), "1.2": Array(16).fill(3300) } });
await sleep(2000);
await ha.callWS({ type: "config_entries/disable", entry_id: eintrag.entry_id, disabled_by: "user" });
await sleep(2000);
fs.rmSync(path.join(dir, ".storage", `${NEU}.warnungen`), { force: true });
// künstliches Tagesarchiv (nur Felder der Frühwarnung): Modul 1.1 an 9 Tagen bei -200,4 mV, 30–40 Tage davor -150 mV
// → zwei Befunde (Grenze -150 mV, 50 mV schlechter). Das Archiv liest die Integration beim Laden des Eintrags.
const archiv = path.join(dir, "byd_hvs_logger", "archiv"), index = path.join(archiv, "index.json");
const indexVorher = fs.existsSync(index) ? fs.readFileSync(index) : null;
const tag = (n) => new Date(Date.now() - n * 864e5).toISOString().slice(0, 10);
fs.mkdirSync(archiv, { recursive: true });
fs.writeFileSync(index, J([...[40, 39, 38, 37, 36, 35, 34].map((n) => ({ day: tag(n), ml: [[-150, 0, -2]], msoc: 4 })),
  ...[9, 8, 7, 6, 5, 4, 3, 2, 1].map((n) => ({ day: tag(n), ml: [[-200.4, 0.6, -3]], msoc: 3 }))]));
await ha.callWS({ type: "config_entries/disable", entry_id: eintrag.entry_id, disabled_by: null });
await bis(async () => (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0].state === "loaded");
await svc("nachbau_handy", "anmelden");
await svc("nachbau_handy", "leeren");

// Entitäten über die unique_id finden (Name hängt an der Sprache)
const reg = await ha.callWS({ type: "config/entity_registry/list" });
const eid = (suffix) => (reg.find((e) => e.platform === NEU && e.unique_id === `${eintrag.entry_id}_${suffix}`) || {}).entity_id;
const E = { zs: eid("zellwarnung_stufe"), fs: eid("fruehwarnung_stufe"), z: eid("zellwarnung"), f: eid("fruehwarnung"), test: eid("test_push") };
check("Entitäten da (2 Stufen, 2 Sensoren, Test-Push)", Object.values(E).every(Boolean), J(E));
check("Vorgabe der Stufen: beobachten", (await zustand(E.zs)).state === "beobachten" && (await zustand(E.fs)).state === "beobachten");

// Dialog: Menü → „Zell- und Frühwarnung“ → speichern
async function einstellen(werte, zell = {}, frueh = {}) {
  const f0 = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  if (f0.type !== "menu") return f0;
  const f1 = await ha.api(`/api/config/config_entries/options/flow/${f0.flow_id}`, { next_step_id: "warnungen" });
  if (f1.type !== "form") return f1;
  return ha.api(`/api/config/config_entries/options/flow/${f1.flow_id}`, {
    zellwarnung_stufe: "aktiv", fruehwarnung_stufe: "beobachten", warn_ziel: "mobile_app_testhandy", warn_link: "/lovelace/akku", ...werte,
    zellwarnung: { zell_min_v: 2.8, zell_min_dauer: 0, zell_spreizung_mv: 350, zell_spreizung_dauer: 0, zell_fehler_dauer: 0, zell_sperre_h: 6, ...zell },
    fruehwarnung: { frueh_modul_mv: -150, frueh_aenderung_mv: 40, frueh_sprung: 10, frueh_kapazitaet_pct: 70, frueh_zeit: "09:00:00", frueh_max_tage: 45, frueh_wiederholen_tage: 7, ...frueh } });
}
const r0 = await einstellen({});
check("Dialog speichert", r0.type === "create_entry", r0.type + (r0.errors ? J(r0.errors) : ""));
eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
check("Stufe Zellwarnung jetzt aktiv", (await bis(async () => (await zustand(E.zs)).state === "aktiv")) === true);

// A: Zelle 1.1 Nr. 3 auf 2700 mV → Zellwarnung „tief“; Spreizung kommt gleichzeitig, aber in der Sperrzeit
await svc("byd_hvs", "nachbau_setzen", { zellen: { "1.1": [3300, 3300, 2700, ...Array(13).fill(3300)] } });
const pA = await bis(async () => { const p = await pushes(); return p.length ? p : null; });
check("A: Push kam", !!pA);
if (pA) {
  check("A: Titel und Text wie Blueprint, aber 2,7 mit Komma", pA[0].title === "Akku: Zelle schwach" && pA[0].message === "Zelle M1.3 bei 2,7 V (Ladestand 50 %).", J(pA[0]));
  check("A: Link für iPhone und Android", J(pA[0].data) === J({ url: "/lovelace/akku", clickAction: "/lovelace/akku" }), J(pA[0].data));
}
await sleep(2000);
check("A: Spreizung in der Sperrzeit – nur ein Push", (await pushes()).length === 1, String((await pushes()).length));
const zA = await zustand(E.z);
check("A: Sensor „Zellwarnung zuletzt“", zA.state !== "unknown" && zA.attributes.grund === "tief" && zA.attributes.gesendet_an === "notify.mobile_app_testhandy", J({ s: zA.state, a: zA.attributes }));

const inHA = async (art) => (await ha.callWS({ type: "persistent_notification/get" })).filter((n) => n.notification_id === `${NEU}_${art}`);
const hA = await inHA("zellwarnung");
check("A: steht auch als Meldung in Home Assistant", hA.length === 1 && hA[0].message === "Zelle M1.3 bei 2,7 V (Ladestand 50 %).", J(hA));

// B: BMS-Fehler → immer gemeldet, auch in der Sperrzeit
await svc("byd_hvs", "nachbau_setzen", { werte: { error_number: "5", error_string: "Cells voltage error" } });
const pB = await bis(async () => { const p = await pushes(); return p.length >= 2 ? p : null; });
check("B: BMS-Fehler trotz Sperrzeit", !!pB && pB[1].title === "Akku: BMS-Fehler" && pB[1].message === "BMS meldet Fehler 5: Cells voltage error.", pB ? J(pB[1]) : "kein Push");

// C: Beobachten → rechnet, sendet nicht
await svc("select", "select_option", { entity_id: E.zs, option: "beobachten" });
await svc("byd_hvs", "nachbau_setzen", { werte: { error_number: "0" } });
await sleep(500);
await svc("byd_hvs", "nachbau_setzen", { werte: { error_number: "7", error_string: "Balancing error" } });
const zC = await bis(async () => { const z = await zustand(E.z); return z.attributes.text === "BMS meldet Fehler 7: Balancing error." ? z : null; });
check("C: Beobachten merkt sich die Meldung", !!zC && zC.attributes.stufe_damals === "beobachten" && zC.attributes.gesendet_an === null, zC ? J(zC.attributes) : "");
check("C: Beobachten schickt nichts", (await pushes()).length === 2, String((await pushes()).length));

// D: Test-Push
await svc("button", "press", { entity_id: E.test });
const pD = await bis(async () => { const p = await pushes(); return p.length >= 3 ? p : null; });
check("D: Test-Push kam", !!pD && pD[2].title === "BYD HVS/HVM Manager: Test", pD ? J(pD[2]) : "");
check("D: Test-Push steht nicht zusätzlich in Home Assistant", (await inHA("test")).length === 0);

// Z-236: Beim Umschalten auf „Aktiv“ sind Zelle und BMS-Fehler noch da. Bisher kam dann nichts, es war ja beim Beobachten schon so
await svc("select", "select_option", { entity_id: E.zs, option: "aktiv" });
const pC2 = await bis(async () => { const p = await pushes(); return p.length >= 5 ? p : null; });
check("C2: auf „Aktiv“: Was noch ansteht, kommt jetzt", !!pC2 && pC2.length === 5 && /^Zelle M1\.3 bei 2,7 V/.test(pC2[3].message) && pC2[4].message === "BMS meldet Fehler 7: Balancing error.", J((await pushes()).slice(3)));
// Eine Zelle, die beim Beobachten zu tief war, sperrt die nächste echte Meldung nicht
await svc("byd_hvs", "nachbau_setzen", { werte: { error_number: "0" }, zellen: { "1.1": Array(16).fill(3200) } });
await svc("select", "select_option", { entity_id: E.zs, option: "beobachten" });
await svc("byd_hvs", "nachbau_setzen", { werte: { error_number: "7", error_string: "Balancing error" } });
await bis(async () => { const z = await zustand(E.z); return z.attributes.stufe_damals === "beobachten" ? z : null; });
await svc("byd_hvs", "nachbau_setzen", { werte: { error_number: "0" } });
await svc("select", "select_option", { entity_id: E.zs, option: "aktiv" });
await svc("byd_hvs", "nachbau_setzen", { zellen: { "1.1": [3200, 3200, 2700, ...Array(13).fill(3200)] } });
const pC3 = await bis(async () => { const p = await pushes(); return p.length >= 6 ? p : null; });
check("C3: Was nur beobachtet war, sperrt die nächste Zellwarnung nicht", !!pC3 && /^Zelle M1\.3 bei 2,7 V/.test(pC3[5].message), J((await pushes()).slice(5)));
await svc("select", "select_option", { entity_id: E.zs, option: "beobachten" });
await svc("byd_hvs", "nachbau_setzen", { werte: { error_number: "7", error_string: "Balancing error" } });

// Diagnose nach echten Pushes: Der Handy-Dienst trägt meist den Vornamen und darf nirgends drinstehen (Option, Attribute, Speicher)
const diag = await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${eintrag.entry_id}`)).text();
check("Diagnose: Warnungen drin, Name des Handys nirgends", diag.includes('"warnungen"') && !/testhandy/i.test(diag),
  /testhandy/i.test(diag) ? diag.slice(Math.max(0, diag.search(/testhandy/i) - 120), diag.search(/testhandy/i) + 40) : "");

// E: Handy weg → Meldung in HA und Reparatur; wieder da → Reparatur weg
await svc("nachbau_handy", "abmelden");
await svc("button", "press", { entity_id: E.test });
await sleep(1500);
const issues = async () => (await ha.callWS({ type: "repairs/list_issues" })).issues.filter((i) => i.domain === NEU && i.issue_id === "push_fehlt");
const pn = async () => { try { return (await ha.callWS({ type: "persistent_notification/get" })).filter((n) => n.notification_id === `${NEU}_test`); } catch { return []; } };
check("E: ohne Handy – Meldung in HA", (await pn()).length === 1, J(await pn()));
check("E: ohne Handy – Hinweis unter Reparaturen", (await issues()).length === 1);
await svc("nachbau_handy", "anmelden");
await svc("button", "press", { entity_id: E.test });
await sleep(1500);
check("E: Handy wieder da – Hinweis weg", (await issues()).length === 0);

// G: Frühwarnung „Aktiv“ mit dem künstlichen Archiv: Push zur Prüfzeit; Befunde gleich wie der Kern auf den Zuständen
// der 2.0-Sensoren in HA (so hat der Abgleich mit echten Tagen gerechnet); zweite Prüfung in der Wiederholzeit ohne Push
const inMinute = async () => {
  const [h, m] = (await haZeit()).split(":").map(Number);
  return `${String((h + (m === 59 ? 1 : 0)) % 24).padStart(2, "0")}:${String((m + 1) % 60).padStart(2, "0")}:00`;
};
const sensorId = (suffix) => (reg.find((e) => e.platform === NEU && e.unique_id === `${eintrag.entry_id}_${suffix}`) || {}).entity_id;
const quelle = async (suffix) => { const s = await zustand(sensorId(suffix)); return s ? { s: s.state, a: s.attributes } : { s: "unknown", a: {} }; };
const vorG = (await pushes()).length;
// zuerst beim Beobachten: Das zählt danach nicht als gemeldet (Z-236)
let zeit = await inMinute();
await einstellen({ zellwarnung_stufe: "beobachten", fruehwarnung_stufe: "beobachten" }, {}, { frueh_zeit: zeit });
const fG0 = await bis(async () => { const z = await zustand(E.f); return z.attributes.letzte_pruefung ? z : null; }, 95000);
check(`G: Beobachten um ${zeit}: Befunde gemerkt, nichts geschickt`, !!fG0 && fG0.attributes.stufe_damals === "beobachten" && (await pushes()).length === vorG, fG0 ? J(fG0.attributes) : "nicht geprüft");
zeit = await inMinute();
await einstellen({ zellwarnung_stufe: "beobachten", fruehwarnung_stufe: "aktiv" }, {}, { frueh_zeit: zeit });
const fG = await bis(async () => { const z = await zustand(E.f); return z.attributes.letzte_pruefung !== fG0?.attributes.letzte_pruefung ? z : null; }, 95000);
const pG = (await pushes()).slice(vorG);
check(`G: Frühwarnung prüft um ${zeit} und schickt einmal`, !!fG && pG.length === 1, fG ? J(pG) : "nicht geprüft");
if (fG && pG.length === 1) {
  const q = { modul: await quelle("schwaechstes_modul"), sprung: await quelle("soc_sprung_unten"), kap: await quelle("nutzbare_kapazitaet") };
  const py = `import json,sys,importlib,types,datetime
p=types.ModuleType("fbm"); p.__path__=[sys.argv[1]]; sys.modules["fbm"]=p; K=importlib.import_module("fbm.warnungen_kern")
d=json.load(sys.stdin); weg={"friendly_name","icon","unit_of_measurement","device_class","state_class"}
a=lambda x:{k:v for k,v in x["a"].items() if k not in weg}
q=K.FruehQuellen(modul_zustand=d["modul"]["s"],modul=a(d["modul"]),sprung=a(d["sprung"]),kapazitaet_zustand=d["kap"]["s"],kapazitaet=a(d["kap"]))
b=K.frueh_befunde(q,K.FruehEinstellungen(),datetime.datetime.now(),"de")
print(json.dumps({"befunde":b,"meldung":K.frueh_meldung(b,"/lovelace/akku","de")},ensure_ascii=False))`;
  const komponente = path.resolve("custom_components/byd_hvs_manager");
  const kern = JSON.parse(execFileSync("python3", ["-c", py, komponente], { input: J(q) }).toString());
  check("G: zwei Befunde (Grenze und Verschlechterung)", fG.attributes.befunde_letzte_pruefung.length === 2, J(fG.attributes.befunde_letzte_pruefung));
  check("G: Befunde gleich wie der Kern auf den Sensorwerten", J(fG.attributes.befunde_letzte_pruefung) === J(kern.befunde), J({ ha: fG.attributes.befunde_letzte_pruefung, kern: kern.befunde }));
  check("G: Push-Text gleich wie der Kern", pG[0].title === kern.meldung[0] && pG[0].message === kern.meldung[1], J({ push: pG[0], kern: kern.meldung }));
  const erste = fG.attributes.letzte_pruefung;
  zeit = await inMinute();
  await einstellen({ zellwarnung_stufe: "beobachten", fruehwarnung_stufe: "aktiv" }, {}, { frueh_zeit: zeit });
  const fG2 = await bis(async () => { const z = await zustand(E.f); return z.attributes.letzte_pruefung !== erste ? z : null; }, 95000);
  check(`G: zweite Prüfung um ${zeit} in der Wiederholzeit ohne Push`, !!fG2 && (await pushes()).length === vorG + 1, String((await pushes()).length - vorG));
}
await einstellen({ zellwarnung_stufe: "aktiv", fruehwarnung_stufe: "beobachten" });
await sleep(3000); // Zelle und Fehler stehen noch an und kommen jetzt

// F: Neustart – Sperrzeit bleibt (Zelle immer noch tief: kein Push), anstehender BMS-Fehler kommt (immer gemeldet)
const vorher = (await pushes()).length, zVorher = (await zustand(E.z)).state;
ha.close();
execFileSync("docker", ["restart", CONTAINER]);
ha = await verbinden();
await sleep(8000);
const nachher = await pushes();
check("F: nach Neustart nur der anstehende BMS-Fehler", nachher.length === 1 && nachher[0].message === "BMS meldet Fehler 7: Balancing error.", J(nachher));
check("F: Sensor überlebt den Neustart", (await zustand(E.z)).state !== "unknown" && (await zustand(E.z)).state >= zVorher, `${zVorher} → ${(await zustand(E.z)).state}`);
console.log(`   (vor dem Neustart ${vorher} Pushes; das Test-Handy zählt nach dem Neustart von vorn)`);

// aufräumen: Archiv wie vorher, gesunde Werte, Stufen zurück auf beobachten
if (indexVorher) fs.writeFileSync(index, indexVorher); else fs.rmSync(index, { force: true });
await svc("byd_hvs", "nachbau_setzen", { werte: { error_number: "0", error_string: "No error" }, zellen: { "1.1": Array(16).fill(3300) } });
await svc("select", "select_option", { entity_id: E.zs, option: "beobachten" });
ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
