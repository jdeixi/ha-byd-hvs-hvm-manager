// Die Karte „Akku-Steuerung“ sichert Stufen und Werte (Z-222 (1), 1.x B-266): Sie überstehen einen Absturz von Home Assistant.
//   sh dev/wegwerf_ha.sh <Ordner> start mit-alt ; node dev/test_einrichten.mjs <Ordner> ; sh dev/chrome.sh start ; node dev/test_karte_sichern_ha.mjs <Ordner>
// 1. Stufe in der Karte wählen → 5 s später gesichert. 2. Stufe wählen und die Seite gleich verlassen → sofort gesichert. 3. docker kill → beides ist noch da.
// Startet den Container (HA_CONTAINER) einmal hart neu. Etwa 4 Minuten. Nur Testdaten.
import fs from "node:fs";
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CPORT = process.env.CHROME_PORT || "9350", CONTAINER = process.env.HA_CONTAINER || "zwei-null-ha";
const dir = process.argv[2];
if (!dir) { console.error("Ordner fehlt"); process.exit(2); }
let ok = 0, fail = 0, ha;
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} ${name}${info !== "" ? `  (${info})` : ""}`); };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms)), J = (x) => JSON.stringify(x);
const verbinden = async () => {
  for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 180) process.exit(2); await sleep(1000); }
  for (let i = 0; ; i++) { try { ha = await haTest(dir); break; } catch (e) { if (i > 40) throw e; await sleep(1000); } }
  for (let i = 0; i < 120; i++) { if ((await ha.callWS({ type: "get_config" })).state === "RUNNING") break; await sleep(1000); }
};
await verbinden();
const svc = (domain, service, service_data = {}) => ha.callWS({ type: "call_service", domain, service, service_data });
const wert = async (id) => (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id === id)?.state;
const lies = (name) => { try { return fs.readFileSync(`${dir}/.storage/${name}`, "utf8"); } catch { return ""; } };
const platte = (id) => { try { return JSON.parse(lies("core.restore_state")).data.find((x) => x.state.entity_id === id)?.state.state; } catch { return undefined; } };
const BREMSE = "input_select.akku_lade_bremse", KALIB = "input_select.akku_kalibrierhilfe", STUFEN = ["Aus", "Nur beobachten", "Aktiv"];
const HELFER = [["input_select", { name: "akku_modus", options: ["Automatik", "Laden aus Netz", "Entladen"] }],
  ["input_select", { name: "akku_lade_bremse", options: STUFEN }], ["input_select", { name: "akku_kalibrierhilfe", options: STUFEN }],
  ["input_number", { name: "akku_ladeleistung", min: 500, max: 5000, step: 100, mode: "slider" }], ["input_number", { name: "akku_ziel_ladestand", min: 10, max: 100, step: 5, mode: "slider" }],
  ["input_number", { name: "akku_hochstdauer", min: 0.5, max: 12, step: 0.5, mode: "slider" }], ["input_datetime", { name: "akku_steuerung_ende", has_date: true, has_time: true }]];
for (const [dom, cfg] of HELFER) if ((await wert(`${dom}.${cfg.name}`)) === undefined) await ha.callWS({ type: `${dom}/create`, ...cfg });
// Ab HA 2026.12 hängt der gesicherte Stand an der Registry, die HA verzögert schreibt
for (let i = 0; i < 100 && !lies("core.entity_registry").includes(KALIB); i++) await sleep(500);
for (const e of [BREMSE, KALIB]) await svc("input_select", "select_option", { entity_id: e, option: "Aus" });
await svc("homeassistant", "save_persistent_states"); await sleep(1000);
check("Anfang: beide „Aus“ und gesichert", platte(BREMSE) === "Aus" && platte(KALIB) === "Aus", J([platte(BREMSE), platte(KALIB)]));

const u = "test-sichern";
await ha.callWS({ type: "lovelace/dashboards/create", url_path: u, title: u, mode: "storage", require_admin: false, show_in_sidebar: false });
await ha.callWS({ type: "lovelace/config/save", url_path: u, config: { views: [{ title: "Test", path: "t", panel: true, cards: [{ type: "custom:akku-steuerung-card", mode_entity: "input_select.akku_modus",
  power_entity: "input_number.akku_ladeleistung", target_entity: "input_number.akku_ziel_ladestand", duration_entity: "input_number.akku_hochstdauer", end_entity: "input_datetime.akku_steuerung_ende",
  soc_entity: "sensor.byd_state_of_charge", brake: true }] }] } });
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
await send("Page.enable"); await send("Runtime.enable"); await send("Emulation.setDeviceMetricsOverride", { width: 1200, height: 1600, deviceScaleFactor: 1, mobile: false });
const rt = JSON.parse(lies("../testzugang.json")).refresh_token;
await send("Page.addScriptToEvaluateOnNewDocument", { source: `try { localStorage.setItem("hassTokens", ${J(J({ access_token: "", token_type: "Bearer", expires_in: 1800, expires: 0, hassUrl: URL0, clientId: URL0 + "/", refresh_token: rt }))}); } catch {}
  window.__k = () => { const q = [document]; while (q.length) { const n = q.shift(), e = n.querySelector("akku-steuerung-card"); if (e) return e; for (const c of n.querySelectorAll("*")) if (c.shadowRoot) q.push(c.shadowRoot); } return null; };` });
await send("Page.navigate", { url: `${URL0}/${u}/t` });
const da = (sel) => ev(`!!(window.__k()?._hass && window.__k().shadowRoot.querySelector(${J(sel)}))`).catch(() => false);
const druecken = (sel) => ev(`(() => { const b = window.__k()?.shadowRoot?.querySelector(${J(sel)}); if (!b) return false; b.click(); return true; })()`);
const B1 = '.bseg button[data-b="Nur beobachten"]', B2 = '.cseg:not(.dseg):not(.gseg) button[data-k="Nur beobachten"]';
for (let i = 0; i < 120 && !(await da(B1)); i++) await sleep(500);
await sleep(2000);
check("Die Karte kommt aus 2.0", (await ev(`performance.getEntriesByType("resource").map((x) => x.name).filter((x) => x.includes("akku-steuerung-card")).join(" ")`)).includes("byd_hvs_manager"));

check("1: Knopf „Beobachten“ der Lade-Bremse gedrückt", await druecken(B1)); await sleep(2000);
check("1: Stufe steht in Home Assistant, noch nicht gesichert", (await wert(BREMSE)) === "Nur beobachten" && platte(BREMSE) === "Aus", J([await wert(BREMSE), platte(BREMSE)]));
await sleep(7000); check("1: nach 5 Sekunden gesichert", platte(BREMSE) === "Nur beobachten", platte(BREMSE));
check("2: Knopf „Beobachten“ der Kalibrierhilfe gedrückt", await druecken(B2)); await sleep(1000);
await ev(`Object.defineProperty(document, "hidden", { get: () => true, configurable: true }); document.dispatchEvent(new Event("visibilitychange")); 1`); await sleep(1500);
check("2: beim Verlassen der Seite gleich gesichert", (await wert(KALIB)) === "Nur beobachten" && platte(KALIB) === "Nur beobachten", J([await wert(KALIB), platte(KALIB)]));
execFileSync("docker", ["kill", CONTAINER]); await sleep(1500); execFileSync("docker", ["start", CONTAINER]); await sleep(3000); await verbinden();
check("3: nach dem Absturz stehen beide Stufen noch da", (await wert(BREMSE)) === "Nur beobachten" && (await wert(KALIB)) === "Nur beobachten", J([await wert(BREMSE), await wert(KALIB)]));
const fehler = konsole.filter((z) => /^Ausnahme/.test(z) && /akku-steuerung/.test(z));
check("keine Fehler der Karte in der Konsole", !fehler.length, fehler.slice(0, 2).join(" | "));
console.log(`${ok} bestanden, ${fail} fehlgeschlagen – HA ${(await ha.callWS({ type: "get_config" })).version}`);
await send("Page.close"); process.exit(fail ? 1 : 0);
