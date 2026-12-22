// Prüfung im Wegwerf-HA 2.0 (Z-109, 1.x B-167): Ladestand mit einer Kommastelle. byd_hvs nennt ihn nur in ganzen Prozent, die
// Zehntel stehen beim Turm. Akku-Zellen, Akku-Karte (neue Ansicht), Akku-Steuerung und PV-Energiefluss müssen nebeneinander
// dieselbe Zahl zeigen – auch wenn der Turm knapp danebenliegt, ausfällt oder es mehrere Türme gibt.
//   sh dev/wegwerf_ha.sh <Ordner> start ; sh dev/chrome.sh start ; node dev/test_ladestand_ha.mjs <Ordner> [<Ordner für Bilder>]
import fs from "node:fs";
import path from "node:path";
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CPORT = process.env.CHROME_PORT || "9350", NEU = "byd_hvs_manager";
const dir = process.argv[2], bilder = process.argv[3];
if (!dir) { console.error("Ordner fehlt"); process.exit(2); }
let ok = 0, fail = 0;
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} ${name}${info !== "" ? `  (${info})` : ""}`); };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms)), J = (x) => JSON.stringify(x);
for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 120) process.exit(2); await sleep(1000); }
const ha = await haTest(dir);
for (let i = 0; i < 120; i++) { if ((await ha.callWS({ type: "get_config" })).state === "RUNNING") break; await sleep(1000); }
const ver = (await ha.callWS({ type: "get_config" })).version;

// 2.0 einrichten (nur mit OK) und den Akku-Nachbau dazu
for (const handler of [NEU, "byd_hvs"]) {
  if ((await ha.callWS({ type: "config_entries/get", domain: handler })).length) continue;
  let f = await ha.api("/api/config/config_entries/flow", { handler });
  for (let i = 0; i < 8 && f.type === "form"; i++) {
    const d = {}; for (const x of f.data_schema || []) if (x.default !== undefined) d[x.name] = x.default;
    f = await ha.api(`/api/config/config_entries/flow/${f.flow_id}`, d);
  }
  check(`${handler} eingerichtet`, f.type === "create_entry", `${f.type} ${f.step_id || f.reason || ""}`);
}
const setz = (werte) => ha.callWS({ type: "call_service", domain: "byd_hvs", service: "nachbau_setzen", service_data: { werte } });
for (let i = 0; i < 30; i++) { try { await setz({ towers: 1, soc: 63, turm_soc: 63.4 }); break; } catch { await sleep(1000); } }

// Chrome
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
await send("Page.enable"); await send("Runtime.enable"); await send("Emulation.setDeviceMetricsOverride", { width: 1500, height: 1300, deviceScaleFactor: 1, mobile: false });
const rt = JSON.parse(fs.readFileSync(path.join(dir, "testzugang.json"))).refresh_token;
const KARTEN = ["akku-zellen-card", "akku-neo-card", "akku-steuerung-card", "pv-energiefluss-card"];
// Je Karte die erste Zahl von 60 bis 69 vor einem %-Zeichen: der große Ladestand. (Die Kacheln je Modul darunter zeigen mit
// Absicht ganze Prozent; 50 %- und 100 %-Linien der Grafiken zählen nicht.)
await send("Page.addScriptToEvaluateOnNewDocument", { source: `try { localStorage.setItem("hassTokens", ${J(J({ access_token: "", token_type: "Bearer", expires_in: 1800, expires: 0, hassUrl: URL0, clientId: URL0 + "/", refresh_token: rt }))}); } catch (e) {}
  window.__alle = (sel, r = document) => { const o = [...r.querySelectorAll(sel)]; for (const e of r.querySelectorAll("*")) if (e.shadowRoot) o.push(...window.__alle(sel, e.shadowRoot)); return o; };
  window.__text = (n) => [...n.childNodes].map((x) => (x.nodeType === 3 ? x.data : x.nodeType === 1 && !/^(style|script|title)$/i.test(x.tagName) && !x.hidden ? (x.shadowRoot ? window.__text(x.shadowRoot) + " " : "") + window.__text(x) : "")).join(" ");
  window.__zahlen = () => Object.fromEntries(${J(KARTEN)}.map((n) => { const k = window.__alle(n).find((x) => x.isConnected && x.getBoundingClientRect().width > 0);
    const m = k && /\\b6\\d(?:[.,]\\d+)?(?=\\s*%)/.exec(window.__text(k.shadowRoot)); return [n, m && m[0].replace(",", ".")]; }));` });
const u = "test-ladestand", F = { soc_entity: "sensor.byd_state_of_charge" }, ST = { mode_entity: "input_select.akku_modus" };
await ha.api(`/api/states/${ST.mode_entity}`, { state: "Automatik", attributes: { options: ["Automatik"] } });
if (!(await ha.callWS({ type: "lovelace/dashboards/list" })).some((d) => d.url_path === u)) await ha.callWS({ type: "lovelace/dashboards/create", url_path: u, title: u, mode: "storage", require_admin: false, show_in_sidebar: false });
const auf = async (extra = {}) => {
  await ha.callWS({ type: "lovelace/config/save", url_path: u, config: { views: [{ title: "Test", path: "t", cards: KARTEN.map((n) => ({ type: `custom:${n}`, ...(n === "pv-energiefluss-card" ? { battery: { ...F, ...extra } } : n === "akku-steuerung-card" ? { ...ST, ...extra } : extra) })) }] } });
  await send("Page.navigate", { url: `${URL0}/${u}/t` });
};
// wartet, bis alle Karten genau die erwartete Zahl zeigen (die Karte zählt weich hin), höchstens ms
const zeigt = async (name, soll, ms = 20000) => { let z = null; const t0 = Date.now(); do { try { z = await ev("window.__zahlen()"); } catch { z = null; } if (z && KARTEN.every((n) => z[n] === soll)) break; await sleep(300); } while (Date.now() - t0 < ms);
  check(name, !!z && KARTEN.every((n) => z[n] === soll), J(z)); };

await auf();
await zeigt("63 % vom Akku, 63,4 % vom Turm: alle Karten zeigen 63,4 %", "63.4", 45000); await bild("ladestand-634");
await setz({ soc: 64, turm_soc: 63.9 }); await zeigt("Turm knapp darunter: 64,0 % – nie andere ganze Prozent als der Akku", "64.0");
await setz({ soc: 64, turm_soc: 65.0 }); await zeigt("Turm knapp darüber: 64,9 %", "64.9");
await setz({ soc: 65, turm_soc: null }); await zeigt("Turm fällt kurz aus: die Kommastelle bleibt stehen", "65.0");
await setz({ soc: 66, turm_soc: 66.4, towers: 2 }); await zeigt("zwei Türme: ganze Prozent", "66"); await bild("ladestand-66");
await setz({ soc: 67, turm_soc: 67.3, towers: 1 }); await zeigt("wieder ein Turm: Zehntel kommen ohne Neuladen zurück", "67.3");
await auf({ soc_decimals: 0 }); await zeigt("Nachkommastellen auf 0 gestellt: ganze Prozent", "67", 45000);
const fehler = konsole.filter((z) => /^(Ausnahme|error)/.test(z) && !/websocket|favicon|Failed to load resource|ResizeObserver/i.test(z));
check("keine Fehler in der Konsole", !fehler.length, fehler.slice(0, 3).join(" | "));
await setz({ soc: 50, turm_soc: null, towers: 1 });
console.log(`${ok} bestanden, ${fail} fehlgeschlagen – HA ${ver}`);
await send("Page.close"); process.exit(fail ? 1 : 0);
