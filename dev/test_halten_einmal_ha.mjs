// „Entladesperre nur für einen Lauf“ im Wegwerf-HA (Z-150 / 1.x B-206): Ziel über der höchsten Notstromreserve, die Karte fragt beim Start.
//   sh dev/wegwerf_ha.sh <Ordner> start mit-alt ; node dev/test_einrichten.mjs <Ordner>
//   sh dev/chrome.sh start ; node dev/test_halten_einmal_ha.mjs <Ordner> [Ordner für Bilder] ; sh dev/chrome.sh stop
// Prüft: 1) die Karte bietet in 2.0 „Entladen sperren, 100 % halten“ an, der Klick hält über die Entladesperre, „e“ ist danach weg und die
// Reserve unberührt; der nächste Start mit demselben Ende hält wieder über die Reserve (95 %). 2) Wann sie nicht fragt: 2.0 beobachtet nur,
// dauerhaft Entladesperre, Obergrenze 100 %. 3) Der Merker vom letzten Lauf ist noch an: Der Start löst zuerst die Sperre – oder startet
// nicht und sagt warum. 4) „Alles zurücksetzen“ nimmt ein übrig gebliebenes „e“ heraus. 5) Die alte Automation von 1.x steuert, 2.0
// beobachtet: Beide halten über die Entladesperre, obwohl die alte „e“ meist schon herausgenommen hat, bevor 2.0 den Start sieht. Etwa 6 Minuten.
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";

const BP_COMMIT = process.env.BP_COMMIT || "a8a933c"; // Paket 1.79.1 (28.12., vor der Veröffentlichung); aus dem Commit, nie aus dem Arbeitsbaum
const bp1x = (n) => execFileSync("git", ["-C", path.join("..", "ha-byd-hvs-hvm-logger"), "show", `${BP_COMMIT}:blueprints/automation/${n}`]);
const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CPORT = process.env.CHROME_PORT || "9350", NEU = "byd_hvs_manager";
const [dir, bilder] = process.argv.slice(2);
if (!dir) { console.error("Ordner fehlt"); process.exit(2); }
let ok = 0, fail = 0;
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} ${name}${info !== "" ? `  (${info})` : ""}`); return cond; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const J = (x) => JSON.stringify(x);

for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 180) process.exit(2); await sleep(1000); }
const ha = await haTest(dir);
for (let i = 0; i < 120; i++) { if ((await ha.callWS({ type: "get_config" })).state === "RUNNING") break; await sleep(1000); }
const ver = (await ha.callWS({ type: "get_config" })).version;
const svc = (domain, service, service_data = {}) => ha.callWS({ type: "call_service", domain, service, service_data });
const zustand = async (id) => (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id === id);
const bis = async (fn, ms = 20000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { try { const v = await fn(); if (v) return v; } catch { /* lädt noch */ } await sleep(300); } return null; };
const haJetzt = async () => (await (await ha.fetchWithAuth("/api/template", { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ template: "{{ utcnow().isoformat() }}" }) })).text()).trim();
const logbuch = async (seit) => (await ha.callWS({ type: "logbook/get_events", start_time: seit })).map((e) => e.message || "");
const nachbau = (d) => svc("fronius_modbus", "nachbau_setzen", d);

const E = { sm: "select.nachbau_wr_speicher_steuermodus", res: "number.nachbau_wr_notstromreserve", modus: "input_select.akku_modus", halten: "input_boolean.akku_laden_halten",
  bis: "input_datetime.akku_halten_bis", vorher: "input_number.akku_halten_reserve_vorher", ziel: "input_number.akku_ziel_ladestand",
  merker: "input_boolean.akku_halten_sperre_eingriff", werte: "input_text.akku_halten_werte", not: "binary_sensor.test_notstrom", soc: "sensor.nachbau_wr_ladestand" };
const lage = async () => { const S = Object.fromEntries((await ha.callWS({ type: "get_states" })).map((x) => [x.entity_id, x.state]));
  return Object.fromEntries(Object.entries(E).map(([k, e]) => [k, k === "res" || k === "vorher" ? Number(S[e]) : S[e]])); };
const pushes = async () => (((await zustand("sensor.nachbau_handy")) || { attributes: {} }).attributes.meldungen || []).map((m) => m.message || "");
const geschrieben = async () => ((await zustand("sensor.nachbau_wr_schreiben")) || { attributes: { liste: [] } }).attributes.liste;

// ---- Vorbereitung ----
for (const alt of await ha.callWS({ type: "config_entries/get", domain: "byd_hvs_logger" }))
  if (!alt.disabled_by) await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
const eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);
for (const [dom, cfg] of [
  ["input_select", { name: "akku_modus", options: ["Automatik", "Laden aus Netz", "Entladen"] }],
  ["input_number", { name: "akku_ladeleistung", min: 500, max: 12800, step: 100, mode: "slider", unit_of_measurement: "W" }],
  ["input_number", { name: "akku_ziel_ladestand", min: 10, max: 100, step: 5, mode: "slider", unit_of_measurement: "%" }],
  ["input_number", { name: "akku_hochstdauer", min: 0.5, max: 12, step: 0.5, mode: "slider", unit_of_measurement: "h" }],
  ["input_datetime", { name: "akku_steuerung_ende", has_date: true, has_time: true }], ["input_datetime", { name: "akku_halten_bis", has_date: true, has_time: true }],
  ["input_boolean", { name: "akku_laden_halten" }], ["input_boolean", { name: "akku_halten_sperre_eingriff" }],
  ["input_boolean", { name: "akku_bremse_eingriff" }], ["input_boolean", { name: "akku_halten_ladesperre" }],
  ["input_number", { name: "akku_halten_reserve_vorher", min: 0, max: 100, step: 1, mode: "box" }], ["input_text", { name: "akku_halten_werte", max: 120 }],
]) if (!(await zustand(`${dom}.${cfg.name}`))) await ha.callWS({ type: `${dom}/create`, ...cfg });
const werte = (value) => svc("input_text", "set_value", { entity_id: E.werte, value });
const schalte = (e, an) => svc("input_boolean", an ? "turn_on" : "turn_off", { entity_id: e });
const automation = async (id, cfg) => (await ha.fetchWithAuth(`/api/config/automation/config/${id}`, cfg ? { method: "POST", headers: { "Content-Type": "application/json" }, body: J(cfg) } : { method: "DELETE" })).status;
async function optionen(schritt, eingabe) {
  let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: schritt });
  return ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, eingabe);
}
const steuerung = (stufe) => optionen("steuerung", { steuerung_stufe: stufe, steuerung_ziel: "mobile_app_testhandy", helfer: {},
  wechselrichter: { st_steuermodus: E.sm, st_netz_laden: "number.nachbau_wr_netz_ladeleistung", st_netz_entladen: "number.nachbau_wr_netz_entladeleistung", st_soc: E.soc },
  erweitert: { st_opt_auto: "auto", st_opt_laden: "charge_from_grid", st_opt_entladen: "discharge_to_grid", st_opt_sperren: "block_discharging" } });
const halten = async (stufe, erweitert = {}, notstrom = {}) => { const r = await optionen("laden_halten", { halten_stufe: stufe, entitaeten: { lh_reserve: E.res }, notstrom,
  erweitert: { lh_netzladen: true, lh_sperre: false, lh_max_tage: 3, lh_reserve_max: 95, lh_vorzeichen: "discharge", ...erweitert }, ladesperre: { ladesperre_stufe: "aus" } }); await sleep(1500); return r.type; };
const BIS_IN = 6 * 3600, ruhe = async () => {
  await schalte(E.halten, false); await sleep(1500);
  await nachbau({ fehler: false, weg: false, modus: "auto", soc: 100 });
  await schalte(E.merker, false); await werte("{}");
  await svc("input_select", "select_option", { entity_id: E.modus, option: "Automatik" });
  await svc("number", "set_value", { entity_id: E.res, value: 5 });
  await svc("input_number", "set_value", { entity_id: E.vorher, value: 0 });
  await svc("input_number", "set_value", { entity_id: E.ziel, value: 100 });
  await svc("input_datetime", "set_datetime", { entity_id: E.bis, timestamp: Math.floor(Date.now() / 60000) * 60 + BIS_IN });
  await sleep(1500); await nachbau({ liste_leeren: true }); await svc("nachbau_handy", "leeren");
};
await ha.fetchWithAuth(`/api/states/${E.not}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: J({ state: "off" }) });
for (const id of ["test_alte_halten"]) await automation(id);
check("Dialoge: Akku-Steuerung und Laden & Halten „Aktiv“", (await steuerung("aktiv")).type === "create_entry" && (await halten("aktiv")) === "create_entry");
await ruhe();

// ---- Karte im Browser ----
const page = await (await fetch(`http://127.0.0.1:${CPORT}/json/new?about:blank`, { method: "PUT" })).json();
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener("open", r, { once: true }));
let id = 0; const pend = new Map(), konsole = [];
ws.addEventListener("message", (e) => {
  const m = JSON.parse(e.data);
  if (m.id && pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); }
  else if (m.method === "Runtime.exceptionThrown") konsole.push("Ausnahme: " + ((m.params.exceptionDetails.exception || {}).description || m.params.exceptionDetails.text).slice(0, 300));
  else if (m.method === "Runtime.consoleAPICalled") konsole.push(`${m.params.type}: ` + m.params.args.map((a) => a.value ?? a.description ?? "").join(" ").slice(0, 300));
});
const send = (method, params = {}) => new Promise((res) => { const i = ++id; pend.set(i, res); ws.send(J({ id: i, method, params })); });
const ev = async (expression) => { const r = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true }); if (r.result.exceptionDetails) throw new Error((r.result.exceptionDetails.exception || {}).description || r.result.exceptionDetails.text); return r.result.result.value; };
const bild = async (name) => { if (!bilder) return; fs.mkdirSync(bilder, { recursive: true }); const r = await send("Page.captureScreenshot", { format: "png" }); fs.writeFileSync(path.join(bilder, `${name}-${ver}.png`), Buffer.from(r.result.data, "base64")); };
await send("Page.enable"); await send("Runtime.enable"); await send("Emulation.setDeviceMetricsOverride", { width: 700, height: 1100, deviceScaleFactor: 1, mobile: false });
const rt = JSON.parse(fs.readFileSync(path.join(dir, "testzugang.json"))).refresh_token;
await send("Page.addScriptToEvaluateOnNewDocument", { source: `try { localStorage.setItem("hassTokens", ${J(J({ access_token: "", token_type: "Bearer", expires_in: 1800, expires: 0, hassUrl: URL0, clientId: URL0 + "/", refresh_token: rt }))}); } catch (e) {}
  window.__alle = (sel, r = document) => { const o = [...r.querySelectorAll(sel)]; for (const e of r.querySelectorAll("*")) if (e.shadowRoot) o.push(...window.__alle(sel, e.shadowRoot)); return o; };
  window.__k = () => window.__alle("akku-steuerung-card").find((x) => x.isConnected && x.shadowRoot && x.shadowRoot.querySelector(".hbtn"));
  window.__frage = () => { const r = window.__k().shadowRoot, b = r.querySelector(".hconfirm"), q = (s) => b.querySelector(s), t = (e) => (e.hidden ? null : e.textContent.trim());
    return { offen: !b.hidden, ja: t(q(".hge")), geht: !q(".hge").disabled, nein: t(q(".hgo")), hinweis: t(q(".note")), warnung: t(q(".warn")) }; };` });
const u = "test-einmal";
if (!(await ha.callWS({ type: "lovelace/dashboards/list" })).some((d) => d.url_path === u)) await ha.callWS({ type: "lovelace/dashboards/create", url_path: u, title: u, mode: "storage", require_admin: false, show_in_sidebar: false });
await ha.callWS({ type: "lovelace/config/save", url_path: u, config: { views: [{ title: "Test", path: "t", cards: [{ type: "custom:akku-steuerung-card", mode_entity: E.modus, soc_entity: E.soc,
  power_entity: "input_number.akku_ladeleistung", target_entity: E.ziel, duration_entity: "input_number.akku_hochstdauer", storage_mode_entity: E.sm, hold: { reserve: E.res } }] }] } });
await send("Page.navigate", { url: `${URL0}/${u}/t` });
check("Karte steht", !!(await bis(() => ev("!!window.__k()"), 60000)));
// die Rückfrage zu- und wieder aufmachen und warten, bis die Karte weiß, was 2.0 kann
const frage = async (soll) => {
  await bis(async () => (await ev("window.__frage().offen")) === false || (await ev(`(window.__k().shadowRoot.querySelector(".hno").click(), false)`)));
  await ev(`window.__k().shadowRoot.querySelector(".hbtn").click()`);
  const r = await bis(async () => { const f = await ev("window.__frage()"); return f.offen && f.geht && !f.warnung && !!f.ja === soll ? f : null; }, 12000);
  if (!soll) await sleep(4000); // die Karte fragt höchstens 3 s lang nach: Danach darf der Knopf auch nicht mehr kommen
  return soll ? r : ev("window.__frage()");
};
const klick = (sel) => ev(`window.__k().shadowRoot.querySelector("${sel}").click()`);

// ---- 1) Fragen, für einen Lauf sperren, danach wieder über die Reserve ----
let f = await frage(true);
check("Karte fragt: „Entladen sperren, 100 % halten“ und „Mit Reserve starten, höchstens 95 %“", !!f && /100\s*%/.test(f.ja) && /95\s*%/.test(f.nein), J(f || (await ev("window.__frage()"))));
check("Hinweis: kein Sensor für den Stromausfall eingetragen", !!f && /kein Sensor|no sensor/i.test(f.hinweis), f?.hinweis);
await bild("frage");
const ende = (await zustand(E.bis)).state;
await klick(".hge");
const an = await bis(async () => { const l = await lage(); return l.halten === "on" && l.merker === "on" && l.sm === "block_discharging" ? l : null; }, 30000);
check("Klick: hält über die Entladesperre (Merker an, Entladen gesperrt)", !!an, J(an || (await lage())));
check("„e“ ist verbraucht, „Halten bis“ unverändert", !!(await bis(async () => (await lage()).werte === "{}")) && (await lage()).bis === ende, J([await lage(), ende]));
check("Push „Hält 100 % … (Entladen gesperrt)“", !!(await bis(async () => (await pushes()).some((m) => m.startsWith("Hält 100 %") && m.includes("Entladen gesperrt")))), J(await pushes()));
check("Die Notstromreserve blieb unberührt", (await lage()).res === 5 && (await lage()).vorher === 0 && !(await geschrieben()).some((x) => x[0] === "notstromreserve"), J(await geschrieben()));
await bild("haelt");
await schalte(E.halten, false);
check("Aus: Entladen wieder frei, Merker aus", !!(await bis(async () => { const l = await lage(); return l.sm === "auto" && l.merker === "off"; }, 30000)), J(await lage()));
f = await frage(true);
check("Beim nächsten Start fragt sie wieder", !!f, J(f));
await klick(".hgo");
check("„Mit Reserve starten“, dasselbe Ende: hält bei 95 % über die Reserve", !!(await bis(async () => { const l = await lage(); return l.res === 95 && l.merker === "off" && l.sm === "auto"; }, 45000)) && (await lage()).bis === ende, J(await lage()));
await ruhe();

// ---- 2) Wann die Karte nicht fragt ----
await halten("aktiv", {}, { lh_backup: [E.not] });
f = await frage(true);
check("Mit Sensor für den Stromausfall: Hinweis darauf ist weg", !!f && !/Sensor/.test(f.hinweis), f?.hinweis);
for (const [name, stufe, erw] of [["2.0 beobachtet nur", "beobachten", {}], ["dauerhaft „Halten über Entladesperre“", "aktiv", { lh_sperre: true }], ["Höchste Notstromreserve 100 %", "aktiv", { lh_reserve_max: 100 }]]) {
  await halten(stufe, erw);
  f = await frage(false);
  check(`Keine Rückfrage: ${name}`, f.offen && f.ja === null, J(f));
}
await ev(`window.__k().shadowRoot.querySelector(".hno").click()`);
await halten("aktiv");

// ---- 3) Der Merker vom letzten Lauf ist noch an ----
await ruhe(); await nachbau({ modus: "block_discharging" }); await schalte(E.merker, true); await nachbau({ liste_leeren: true });
await schalte(E.halten, true);
check("Alte Sperre: Der Start löst sie zuerst und hält dann über die Reserve", !!(await bis(async () => { const l = await lage(); return l.res === 95 && l.merker === "off" && l.sm === "auto"; }, 60000)), J(await lage()));
const l3 = await geschrieben();
check("Alte Sperre: erst „auto“, dann die Reserve", l3.findIndex((x) => x[1] === "auto") >= 0 && l3.findIndex((x) => x[1] === "auto") < l3.findIndex((x) => x[0] === "notstromreserve"), J(l3));
await ruhe(); await nachbau({ modus: "block_discharging" }); await schalte(E.merker, true); await nachbau({ fehler: true, liste_leeren: true });
await schalte(E.halten, true);
const p3 = await bis(async () => (await pushes()).find((m) => m.includes("vom letzten Lauf ist noch nicht gelöst")), 200000);
check("Alte Sperre geht nicht weg: startet nicht und sagt warum", !!p3 && (await lage()).halten === "off" && (await lage()).merker === "on" && (await lage()).res === 5, J([await pushes(), await lage()]));
await ruhe();

// ---- 4) „Alles zurücksetzen“ ----
const K = (await ha.callWS({ type: "config/entity_registry/list" })).find((e) => e.platform === NEU && e.unique_id.endsWith("_zuruecksetzen")).entity_id;
await werte(`{"s":0,"e":"${ende}","o":90}`);
await svc("button", "press", { entity_id: K });
check("Alles zurücksetzen: „e“ ist weg, die anderen Feineinstellungen bleiben", !!(await bis(async () => (await lage()).werte === '{"s":0,"o":90}')), (await lage()).werte);
check("Alles zurücksetzen: fertig", !!(await bis(async () => (await zustand(K)).attributes.phase === "fertig", 90000)), J((await zustand(K)).attributes));
await ruhe();

// ---- 5) Die alte Automation steuert, 2.0 beobachtet ----
const BP = path.join(dir, "blueprints", "automation", "test");
fs.mkdirSync(BP, { recursive: true });
fs.writeFileSync(path.join(BP, "fronius_akku_laden_halten.yaml"), bp1x("fronius_akku_laden_halten.yaml"));
await svc("automation", "reload");
check("alte Automation angelegt", (await automation("test_alte_halten", { alias: "Test alte Laden Halten", use_blueprint: { path: "test/fronius_akku_laden_halten.yaml", input: {
  hold_entity: E.halten, until_entity: E.bis, before_entity: E.vorher, mode_entity: E.modus, target_entity: E.ziel, block_marker_entity: E.merker,
  charge_lock_entity: "input_boolean.akku_halten_ladesperre", brake_active_entity: "input_boolean.akku_bremse_eingriff", values_entity: E.werte, soc_entity: E.soc,
  reserve_entity: E.res, storage_mode_entity: E.sm, notify_actions: [] } } })) === 200);
const ALT = "automation.test_alte_laden_halten";
check("alte Automation an", !!(await bis(async () => { const x = await zustand(ALT); if (!x || x.attributes.id !== "test_alte_halten") return null; if (x.state !== "on") { await svc("automation", "turn_on", { entity_id: ALT }); return null; } return x; }, 30000)));
const diag = async () => (await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${eintrag.entry_id}`)).json()).data.halten;
check("2.0 beobachtet", !!(await bis(async () => (await diag()).wirksam === "beobachten")));
for (const lauf of [1, 2]) { // „Halten bis“ und „e“ wie die Karte: „e“, dann der Schalter
  await ruhe(); const t5 = await haJetzt();
  await werte(`{"e":"${(await zustand(E.bis)).state}"}`); await schalte(E.halten, true);
  check(`1.x steuert (${lauf}): hält über die Entladesperre`, !!(await bis(async () => { const l = await lage(); return l.merker === "on" && l.sm === "block_discharging" && l.werte === "{}"; }, 30000)), J(await lage()));
  const w = await bis(async () => { const l = (await logbuch(t5)).filter((m) => m.startsWith("Nur beobachten")); return l.some((m) => m.includes("würde melden")) ? l : null; }, 40000) || (await logbuch(t5));
  check(`2.0 beobachtet (${lauf}): „würde“ dasselbe – Entladen sperren, nie die Reserve`, w.some((m) => m.includes("„block_discharging“")) && !w.some((m) => /Notstromreserve/.test(m) && /„95“/.test(m)) && !w.some((m) => m.includes("„auto“")), J(w));
}
await automation("test_alte_halten");
await ruhe(); await halten("aus"); await steuerung("aus");

const fehler = konsole.filter((z) => /^(Ausnahme|error)/.test(z) && !/websocket|favicon|Failed to load resource|ResizeObserver/i.test(z));
check("keine Fehler in der Konsole", !fehler.length, fehler.slice(0, 3).join(" | "));
console.log(`${ok} bestanden, ${fail} fehlgeschlagen – HA ${ver}`);
await send("Page.close"); process.exit(fail ? 1 : 0);
