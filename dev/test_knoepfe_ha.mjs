// Baustein 5 im Wegwerf-HA (Z-036): „Knöpfe in Meldungen“ der Integration mit den Helfern von 1.x.
//   sh dev/wegwerf_ha.sh <Ordner> start mit-alt ; node dev/test_einrichten.mjs <Ordner> ; node dev/test_knoepfe_ha.mjs <Ordner>
// Prüft: Stufe aus tut nichts, Dialog „Knöpfe in Meldungen“ (Personen und Link gespeichert, Link als Vorgabe aus einer
// alten Automation „Laden & Halten“), Probelauf „Nur beobachten“ (nur „würde“, Laden & Halten bleibt an), aktiv:
// „Jetzt beenden“ schaltet Laden & Halten aus, „Heute nicht“ setzt die Prüfzeit + 1 min aus, abgelaufene Knöpfe, fremde
// Personen und niemand eingetragen tun nichts. Die Knöpfe kommen wie vom Handy als Ereignis
// mobile_app_notification_action; der Benutzer ist der des Tests (seine Person legt das Onboarding an). Zum Schluss die
// alte Automation „Akku – Knöpfe in Meldungen“ von 1.x: 2.0 beobachtet nur, Hinweis „läuft noch“, gleiches Logbuch und
// gleiche Helferwerte wie 2.0. Dauert etwa 3 Minuten.
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";

// Blueprints von 1.x aus einem festen Commit, nie aus dem Arbeitsbaum (dort arbeitet der Tab „Entwicklung“)
const BP_COMMIT = process.env.BP_COMMIT || "a8a933c"; // Paket 1.79.1
const bp1x = (n) => execFileSync("git", ["-C", path.join("..", "ha-byd-hvs-hvm-logger"), "show", `${BP_COMMIT}:blueprints/automation/${n}`]);

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200";
const NEU = "byd_hvs_manager";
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
const logbuch = async (seit) => (await ha.callWS({ type: "logbook/get_events", start_time: seit })).map((e) => e.message || "");
const vorlage = async (t) => (await (await ha.fetchWithAuth("/api/template", { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ template: t }) })).text()).trim();
const haJetzt = () => vorlage("{{ utcnow().isoformat() }}");
const epoch = async () => Math.floor(Number(await vorlage("{{ as_timestamp(utcnow()) }}")));
const vorschlag = (schema, name) => { for (const x of schema || []) { if (x.name === name) return x.description?.suggested_value ?? x.default; const y = vorschlag(x.schema, name); if (y !== undefined) return y; } return undefined; };

const HALTEN = "input_boolean.akku_laden_halten", AUSSETZEN = "input_datetime.akku_vollladen_aussetzen";
const knopf = (action) => ha.callWS({ type: "fire_event", event_type: "mobile_app_notification_action", event_data: { action } });
const beenden = (ts) => knopf(`AKKU_HALTEN_BEENDEN_${ts}`);
const heuteNicht = (ts) => knopf(`AKKU_VOLL_AUSSETZEN_${ts}`);
const aussetzenTs = async () => Number((await zustand(AUSSETZEN))?.attributes?.timestamp);

// ---- Vorbereitung: 1.x aus, Eintrag, Helfer wie in 1.x, Personen ----
for (const alt of await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_logger" })) {
  if (!alt.disabled_by) await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
}
const eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);
const diag = async () => (await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${eintrag.entry_id}`)).json()).data.knoepfe;

const HELFER = [  // wie fronius-gen24/akku_steuerung_helfer.yaml von 1.x
  ["input_boolean", { name: "akku_laden_halten" }],
  ["input_datetime", { name: "akku_vollladen_aussetzen", has_date: true, has_time: true }],
];
for (const [dom, cfg] of HELFER) {
  if (!(await zustand(`${dom}.${cfg.name}`))) await ha.callWS({ type: `${dom}/create`, ...cfg });
}
const ich = (await ha.callWS({ type: "auth/current_user" })).id;
if (!(await zustand("person.test_andere"))) await ha.callWS({ type: "person/create", name: "Test Andere" });
const ICH = await bis(async () => (await alle()).find((s) => s.entity_id.startsWith("person.") && s.attributes?.user_id === ich)?.entity_id);
const ANDERE = "person.test_andere";
check("Helfer wie in 1.x, eigene Person (vom Onboarding) und eine ohne Benutzer", (await bis(async () => (await zustand(HALTEN)) && (await zustand(AUSSETZEN))
  && (await zustand(ANDERE)), 10000)) !== null && !!ICH && !(await zustand(ANDERE)).attributes?.user_id, J({ ICH, ich }));

async function optionen(schritt, eingabe) {
  let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: schritt });
  if (f.type !== "form") return f;
  return ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, eingabe);
}
const knoepfe = (stufe, personen = [ICH], link = "") => optionen("knoepfe", { knoepfe_stufe: stufe, kn_personen: personen, kn_link: link });
const BP = path.join(dir, "blueprints", "automation", "test");
const automation = async (id, cfg) => (await ha.fetchWithAuth(`/api/config/automation/config/${id}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: J(cfg) })).status;
const issue = async (id) => (await ha.callWS({ type: "repairs/list_issues" })).issues.find((i) => i.domain === NEU && i.issue_id === id);
const automationAn = async (eid, id) => {
  const s = await bis(async () => {
    const x = await zustand(eid);
    if (!x || x.attributes?.id !== id || x.state === "unavailable") return null;
    if (x.state !== "on") { await svc("automation", "turn_on", { entity_id: eid }); return null; }
    return x;
  }, 30000);
  return s;
};
const KN_ZEILE = /^(ausgeschaltet|Vollladen um|Nur beobachten – würde)/;
const knZeilen = (l) => l.filter((x) => KN_ZEILE.test(x));

async function ruhe() {  // Laden & Halten an, „aussetzen bis“ vor 30 Tagen
  await svc("input_boolean", "turn_on", { entity_id: HALTEN });
  await svc("input_datetime", "set_datetime", { entity_id: AUSSETZEN, timestamp: (await epoch()) - 30 * 86400 });
  await sleep(1000);
}

// sauber anfangen
for (const id of ["test_alte_knoepfe", "test_alte_halten"]) await ha.fetchWithAuth(`/api/config/automation/config/${id}`, { method: "DELETE" });
check("Dialog: Knöpfe aus (Anfang)", (await knoepfe("aus", [], "")).type === "create_entry");
await ruhe();

// ---- 1) Stufe „aus“: nichts läuft ----
let d = await diag();
check("Stufe aus: Knöpfe laufen nicht", d && d.laeuft === false && d.stufe === "aus", J(d));
let t = await haJetzt();
await beenden(await epoch());
await sleep(3000);
check("Stufe aus: „Jetzt beenden“ tut nichts", (await wert(HALTEN)) === "on" && knZeilen(await logbuch(t)).length === 0, J(knZeilen(await logbuch(t))));

// ---- 2) Dialog „Knöpfe in Meldungen“ (bleibt aus) ----
let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
check("Menü hat „Knöpfe in Meldungen“", (f.menu_options || []).includes("knoepfe"), J(f.menu_options));
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "knoepfe" });
check("Dialog zeigt sich (alte: –), ohne Personen und Link", f.type === "form" && f.description_placeholders?.alte_kn === "–"
  && J(vorschlag(f.data_schema, "kn_personen") || []) === "[]" && !vorschlag(f.data_schema, "kn_link"),
  J({ p: f.description_placeholders, pe: vorschlag(f.data_schema, "kn_personen"), l: vorschlag(f.data_schema, "kn_link") }));
check("Dialog: aus mit Personen (beide) und Link speichern", (await knoepfe("aus", [ICH, ANDERE], " /lovelace/akku#steuerung ")).type === "create_entry");
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "knoepfe" });
check("Dialog: gespeichert (Link ohne Leerzeichen)", J(vorschlag(f.data_schema, "kn_personen")) === J([ICH, ANDERE])
  && vorschlag(f.data_schema, "kn_link") === "/lovelace/akku#steuerung",
  J({ pe: vorschlag(f.data_schema, "kn_personen"), l: vorschlag(f.data_schema, "kn_link") }));
check("Dialog: Link leeren", (await knoepfe("aus", [ICH], "")).type === "create_entry");
// Vorgabe des Links aus einer alten Automation „Laden & Halten“ (nur gelesen, sie bleibt aus)
fs.mkdirSync(BP, { recursive: true });
fs.writeFileSync(path.join(BP, "fronius_akku_laden_halten.yaml"), bp1x("fronius_akku_laden_halten.yaml"));
fs.writeFileSync(path.join(BP, "akku_knoepfe.yaml"), bp1x("akku_knoepfe.yaml"));
await svc("automation", "reload");
check("alte „Laden & Halten“ mit Link angelegt", (await automation("test_alte_halten", { alias: "Test alte Laden Halten", initial_state: false,
  use_blueprint: { path: "test/fronius_akku_laden_halten.yaml", input: { reserve_entity: "number.test_reserve", dashboard_url: "/lovelace/alt" } } })) === 200);
await bis(async () => (await zustand("automation.test_alte_laden_halten")) !== undefined, 20000);
await svc("automation", "turn_off", { entity_id: "automation.test_alte_laden_halten" });
f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "knoepfe" });
check("Dialog: Link aus der alten Automation als Vorschlag", vorschlag(f.data_schema, "kn_link") === "/lovelace/alt", J(vorschlag(f.data_schema, "kn_link")));
await ha.fetchWithAuth("/api/config/automation/config/test_alte_halten", { method: "DELETE" });

// ---- 3) Probelauf „Nur beobachten“: nur „würde“, Laden & Halten bleibt an ----
check("Dialog: Nur beobachten", (await knoepfe("beobachten")).type === "create_entry");
d = await bis(async () => { const x = await diag(); return x && x.laeuft && x.wirksam === "beobachten" ? x : null; });
check("Beobachten: läuft, wirksam beobachten", d !== null, J(await diag()));
t = await haJetzt();
await beenden(await epoch());
const l3 = await bis(async () => { const l = knZeilen(await logbuch(t)); return l.length >= 2 ? l : null; }, 10000);
check("Beobachten: „würde … auf „aus“ stellen“ und Logbuch wie aktiv", l3 && l3.some((x) => x.startsWith("Nur beobachten – würde") && x.includes("„aus“"))
  && l3.includes("ausgeschaltet (Knopf „Jetzt beenden“ in der Meldung) (2.0 beobachtet)"), J(l3));
check("Beobachten: Laden & Halten bleibt an", (await wert(HALTEN)) === "on");

// ---- 4) Aktiv ----
check("Dialog: Aktiv", (await knoepfe("aktiv")).type === "create_entry");
d = await bis(async () => { const x = await diag(); return x && x.laeuft && x.wirksam === "aktiv" ? x : null; });
check("Aktiv: läuft, wirksam aktiv", d !== null, J(await diag()));
await ruhe();
t = await haJetzt();
await beenden(await epoch());
check("Aktiv: „Jetzt beenden“ schaltet Laden & Halten aus", (await bis(async () => (await wert(HALTEN)) === "off", 10000)) !== null);
await sleep(1000);
const l4 = knZeilen(await logbuch(t));
check("Aktiv: Logbuch „ausgeschaltet (Knopf …)“, kein „würde“", J(l4) === J(["ausgeschaltet (Knopf „Jetzt beenden“ in der Meldung)"]), J(l4));
await ruhe();
t = await haJetzt();
await beenden((await epoch()) - 13 * 3600);
await beenden((await epoch()) + 120);
await sleep(3000);
check("Aktiv: „Jetzt beenden“ von vor 13 h oder 2 min voraus tut nichts", (await wert(HALTEN)) === "on" && knZeilen(await logbuch(t)).length === 0,
  J(knZeilen(await logbuch(t))));
const pz = (await epoch()) + 3600;
const pzText = await vorlage(`{{ ${pz} | timestamp_custom('%H:%M') }}`);
await heuteNicht(pz);
check("Aktiv: „Heute nicht“ setzt Prüfzeit + 1 min aus", (await bis(async () => (await aussetzenTs()) === pz + 60, 10000)) !== null, String(await aussetzenTs()));
await sleep(1000);
const l4b = knZeilen(await logbuch(t));
check("Aktiv: Logbuch „Vollladen um … ausgesetzt“", J(l4b) === J([`Vollladen um ${pzText} ausgesetzt (Knopf „Heute nicht“ in der Meldung)`]), J(l4b));
t = await haJetzt();
await heuteNicht(pz - 3600 + 1800);
await sleep(3000);
check("Aktiv: zweites „Heute nicht“ mit früherer Zeit: nur Logbuch", (await aussetzenTs()) === pz + 60 && knZeilen(await logbuch(t)).length === 1,
  J({ ts: await aussetzenTs(), l: knZeilen(await logbuch(t)) }));
check("Dialog: nur die andere Person (ohne Benutzer)", (await knoepfe("aktiv", [ANDERE])).type === "create_entry");
await sleep(1500);
t = await haJetzt();
await beenden(await epoch());
await sleep(3000);
check("Aktiv: fremde Person – nichts", (await wert(HALTEN)) === "on" && knZeilen(await logbuch(t)).length === 0, J(knZeilen(await logbuch(t))));
check("Dialog: niemand eingetragen", (await knoepfe("aktiv", [])).type === "create_entry");
await sleep(1500);
t = await haJetzt();
await beenden(await epoch());
await sleep(3000);
check("Aktiv: niemand eingetragen – nichts", (await wert(HALTEN)) === "on" && knZeilen(await logbuch(t)).length === 0, J(knZeilen(await logbuch(t))));
check("Dialog: wieder ich", (await knoepfe("aktiv")).type === "create_entry");
await sleep(1500);
t = await haJetzt();
const jetzt = await epoch();
await Promise.all([beenden(jetzt), beenden(jetzt)]);
await sleep(3000);
check("Aktiv: zweimal „Jetzt beenden“ gleichzeitig – aus, höchstens zwei Einträge", (await wert(HALTEN)) === "off"
  && [1, 2].includes(knZeilen(await logbuch(t)).length), J(knZeilen(await logbuch(t))));
const ende4 = { halten: await wert(HALTEN), aussetzen: await aussetzenTs() };

// ---- 5) Alte Automation „Akku – Knöpfe in Meldungen“ an: 2.0 beobachtet, Hinweis, gleiches Ergebnis wie 2.0 ----
await ruhe();
check("alte Knöpfe angelegt", (await automation("test_alte_knoepfe", { alias: "Test alte Knoepfe",
  use_blueprint: { path: "test/akku_knoepfe.yaml", input: { people: [ICH], hold_entity: HALTEN, skip_entity: AUSSETZEN } } })) === 200);
const ALT = "automation.test_alte_knoepfe";
check("alte Knöpfe an", (await automationAn(ALT, "test_alte_knoepfe")) !== null, J(await zustand(ALT)));
d = await bis(async () => { const x = await diag(); return x && x.wirksam === "beobachten" && x.alte_an === 1 ? x : null; }, 20000);
check("alte an: 2.0 wirksam beobachten", d !== null, J(await diag()));
// die erste Prüfung nach dem Start kommt erst nach einer Frist, dann entprellt nach jedem Ein-/Ausschalten
check("Hinweis „läuft noch“ unter Reparaturen", (await bis(async () => issue("knoepfe_doppelt"), 200000)) !== null);
check("Hinweis nennt die alte Automation", ((await issue("knoepfe_doppelt"))?.translation_placeholders?.knoepfe_links || "").includes(ALT),
  J((await issue("knoepfe_doppelt"))?.translation_placeholders));
t = await haJetzt();
await beenden(await epoch());
check("1.x: „Jetzt beenden“ schaltet aus", (await bis(async () => (await wert(HALTEN)) === "off", 10000)) !== null);
await heuteNicht(pz);
await bis(async () => (await aussetzenTs()) === pz + 60, 10000);
await sleep(1500);
const l5 = knZeilen(await logbuch(t));
// 1.x und 2.0 (beobachtend) schreiben je dieselbe Zeile ins Logbuch, 2.0 mit dem Zusatz „(2.0 beobachtet)“ und dazu sein „würde“
const alt5 = l5.filter((x) => !x.startsWith("Nur beobachten")).sort();
const soll5 = ["ausgeschaltet (Knopf „Jetzt beenden“ in der Meldung)", `Vollladen um ${pzText} ausgesetzt (Knopf „Heute nicht“ in der Meldung)`];
check("1.x: gleiches Logbuch wie 2.0 (je zweimal: 1.x und 2.0 beobachtend)",
  J(alt5) === J(soll5.flatMap((x) => [x, `${x} (2.0 beobachtet)`]).sort()), J(l5));
check("1.x: 2.0 hat nur beobachtet („würde“ für beide)", l5.filter((x) => x.startsWith("Nur beobachten – würde")).length === 2, J(l5));
check("1.x: gleiche Helferwerte wie 2.0", J({ halten: await wert(HALTEN), aussetzen: await aussetzenTs() }) === J({ ...ende4, aussetzen: pz + 60 }),
  J({ halten: await wert(HALTEN), aussetzen: await aussetzenTs(), ende4 }));
await svc("automation", "turn_off", { entity_id: ALT });
check("alte aus: Hinweis weg, 2.0 wieder aktiv", (await bis(async () => !(await issue("knoepfe_doppelt")) && (await diag())?.wirksam === "aktiv", 200000)) !== null);

// ---- aufräumen ----
await knoepfe("aus", [], "");
for (const id of ["test_alte_knoepfe"]) await ha.fetchWithAuth(`/api/config/automation/config/${id}`, { method: "DELETE" });
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
ha.close();
process.exit(fail ? 1 : 0);
