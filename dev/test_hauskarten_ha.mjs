// Prüfung im Wegwerf-HA 2.0 (Z-106): Verbraucher, Grundlast und Einstrahlung so, wie ein neuer Nutzer sie bekommt – Reiter nur
// mit Daten, Werte aus echter Langzeitstatistik von Home Assistant, Formulare mit dem echten ha-form, Deutsch/Englisch.
//   sh dev/wegwerf_ha.sh <Ordner> start   (frischer Ordner; 2.0 richtet der Test selbst ein)
//   sh dev/chrome.sh start ; node dev/test_hauskarten_ha.mjs <Ordner> [<Ordner für Bilder>] ; sh dev/chrome.sh stop
// Alle Zahlen sind erfunden und so gewählt, dass das Ergebnis im Kopf stimmt: Grundlast 240 W, davon 60 W Server und 30 W
// Kühlschrank; Süd bringt dieses Jahr bei gleicher Einstrahlung so viel wie im Vorjahr, West ein Fünftel weniger.
import fs from "node:fs";
import path from "node:path";
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CPORT = process.env.CHROME_PORT || "9350";
const dir = process.argv[2], bilder = process.argv[3];
if (!dir) { console.error("Ordner fehlt"); process.exit(2); }
let ok = 0, fail = 0;
const J = (x) => JSON.stringify(x), sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const check = (n, c, i = "") => { c ? ok++ : fail++; console.log(`${c ? "✓" : "✗"} ${n}${i !== "" ? `  (${typeof i === "string" ? i : J(i)})` : ""}`); return c; };
for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 120) process.exit(2); await sleep(1000); }
const ha = await haTest(dir);
for (let i = 0; i < 120; i++) { if ((await ha.callWS({ type: "get_config" })).state === "RUNNING") break; await sleep(1000); }
const conf = await ha.callWS({ type: "get_config" }), ver = conf.version, neuHA = !ver.startsWith("2024"), tz = conf.time_zone;
console.log(`HA ${ver}, ${tz}, ${conf.currency}`);

// ---- 0) 2.0 einrichten wie ein neuer Nutzer (nur OK drücken) ----
const NEU = "byd_hvs_manager";
if (!(await ha.callWS({ type: "config_entries/get", domain: NEU })).length) {
  let f = await ha.api("/api/config/config_entries/flow", { handler: NEU, show_advanced_options: false });
  for (let i = 0; i < 8 && f.type === "form"; i++) { const d = {}; for (const x of f.data_schema || []) if (x.default !== undefined) d[x.name] = x.default; f = await ha.api(`/api/config/config_entries/flow/${f.flow_id}`, d); }
  check("2.0 eingerichtet (nur mit OK)", f.type === "create_entry", `${f.type} ${f.step_id || f.reason || ""}`);
  for (let i = 0; i < 30 && (await ha.callWS({ type: "config_entries/get", domain: NEU })).map((e) => e.state).join() !== "loaded"; i++) await sleep(1000);
}

// ---- Chrome ----
const page = await (await fetch(`http://127.0.0.1:${CPORT}/json/new?about:blank`, { method: "PUT" })).json(), ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener("open", r, { once: true }));
let id = 0; const pend = new Map(); let konsole = [];
ws.addEventListener("message", (e) => {
  const m = JSON.parse(e.data);
  if (m.id && pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); }
  else if (m.method === "Runtime.exceptionThrown") konsole.push("Ausnahme: " + ((m.params.exceptionDetails.exception || {}).description || m.params.exceptionDetails.text).slice(0, 300));
  else if (m.method === "Runtime.consoleAPICalled") konsole.push(`${m.params.type}: ` + m.params.args.map((a) => a.value ?? a.description ?? "").join(" ").slice(0, 300));
});
const send = (method, params = {}) => new Promise((res) => { const i = ++id; pend.set(i, res); ws.send(J({ id: i, method, params })); });
const ev = async (expr) => { const r = await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true }); if (r.result.exceptionDetails) throw new Error((r.result.exceptionDetails.exception || {}).description || r.result.exceptionDetails.text); return r.result.result.value; };
const bis = async (expr, ms = 30000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { try { const v = await ev(expr); if (v) return v; } catch { /* lädt noch */ } await sleep(300); } return null; };
const groesse = (w, h) => send("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 2, mobile: w < 600 });
const bild = async (name) => { if (!bilder) return; fs.mkdirSync(bilder, { recursive: true }); const r = await send("Page.captureScreenshot", { format: "png" }); fs.writeFileSync(path.join(bilder, `haus-${name}-${ver}.png`), Buffer.from(r.result.data, "base64")); };
await send("Page.enable"); await send("Runtime.enable"); await groesse(1280, 950);
const rt = JSON.parse(fs.readFileSync(path.join(dir, "testzugang.json"))).refresh_token;
await send("Page.addScriptToEvaluateOnNewDocument", { source: `try { localStorage.setItem("hassTokens", ${J(J({ access_token: "", token_type: "Bearer", expires_in: 1800, expires: 0, hassUrl: URL0, clientId: URL0 + "/", refresh_token: rt }))}); } catch (e) {}
  window.__alle = (sel, r = document) => { const o = [...r.querySelectorAll(sel)]; for (const e of r.querySelectorAll("*")) if (e.shadowRoot) o.push(...window.__alle(sel, e.shadowRoot)); return o; };
  window.__k = (n) => window.__alle(n).find((k) => k.isConnected && k.getBoundingClientRect().width > 0);
  window.__tx = (n) => { const k = window.__k(n); if (!k) return ""; const o = [], g = (x) => { for (const c of x.childNodes) { if (c.nodeType === 3 && c.data.trim()) { if (!c.parentElement.closest("style,title,[hidden]")) o.push(c.data.trim()); } else if (c.childNodes) g(c); } }; g(k.shadowRoot); return o.join(" ").replace(/[\\u00a0\\u202f]/g, " "); };` });
const dash = async (u, config) => {
  if (!(await ha.callWS({ type: "lovelace/dashboards/list" })).some((d) => d.url_path === u)) await ha.callWS({ type: "lovelace/dashboards/create", url_path: u, title: u, mode: "storage", require_admin: false, show_in_sidebar: false });
  await ha.callWS({ type: "lovelace/config/save", url_path: u, config });
};
const auf = async (u) => { konsole = []; await send("Page.navigate", { url: "about:blank" }); await send("Page.navigate", { url: `${URL0}/${u}` }); await bis(`document.readyState === "complete" && location.pathname.startsWith("/${u.split("/")[0]}")`); };
const fehler = () => konsole.filter((z) => /^(Ausnahme|error)/.test(z) && !/websocket|favicon|Failed to load resource|ResizeObserver/i.test(z));
const K = { verbraucher: "haus-verbraucher-card", grundlast: "haus-grundlast-card", einstrahlung: "pv-ertrag-card" };
const leiste = `(() => { const r = __alle("reiter-neo-card").find((x) => x.isConnected); return r && r._config ? r._config.tabs.map((t) => t.id) : null; })()`;
const reiter = async (n) => { await ev(`(() => { const r = __alle("reiter-neo-card").find((x) => x.isConnected), i = r._config.tabs.findIndex((t) => t.id === ${J(n)}); r.shadowRoot.querySelectorAll(".bar button")[i].click(); })()`); return bis(`!!__k(${J(K[n])})`); };

// ---- 1) Nichts eingerichtet: Hinweise statt Fehler, keine neuen Reiter ----
try { await ha.callWS({ type: "energy/save_prefs", energy_sources: [], device_consumption: [] }); } catch { /* noch nie angelegt */ }
await dash("test-haus", { views: [{ title: "Test", cards: Object.values(K).map((n) => ({ type: `custom:${n}` })) }] });
await auf("test-haus/0"); await bis(`__k("pv-ertrag-card")`); await sleep(4000);
for (const [n, t] of Object.entries(K)) { const s = await ev(`__tx(${J(t)})`); check(`leer: ${n} sagt, was fehlt`, s.length > 30 && !/undefined|NaN|\[object|⟦/.test(s), s.slice(0, 160)); }
check("leer: kein Fehler in der Konsole", !fehler().length, fehler().slice(0, 3).join(" | ")); await bild("01-leer");
await dash("test-byd", { strategy: { type: "custom:byd-akku" } }); await auf("test-byd");
let l = await bis(leiste); check("leer: das Dashboard bekommt keine neuen Reiter", !!l && !Object.keys(K).some((k) => l.includes(k)), l);

// ---- 2) Langzeitstatistik: 430 Tage, die letzten 45 Tage stündlich, davor ein Wert je Tag ----
const H = 36e5, jetztH = Math.floor(Date.now() / H) * H, stunde = (t) => +new Intl.DateTimeFormat("en-GB", { timeZone: tz, hour: "2-digit", hourCycle: "h23" }).format(t), alt = jetztH - 45 * 24 * H, jahr = jetztH - 330 * 24 * H;
const zeiten = []; for (let t = jetztH - 430 * 24 * H; t < jetztH; t += H) if (t >= alt || stunde(t) === 12) zeiten.push(t);
const fein = (t) => t >= alt, sonne = (t) => { const h = stunde(t); return fein(t) ? (h >= 10 && h < 14 ? 300 : 0) : 50; }; // W/m²; Tagesmittel immer 50 → 1,2 kWh/m²
// Ertrag je Tag: Süd 6 kWh; West 4 kWh, seit zehn Monaten 3,2 kWh
const tagWh = (kwh) => (t) => (fein(t) ? (sonne(t) ? kwh(t) / 4 : 0) : kwh(t));
const Z = { "sensor.test_sued": tagWh(() => 6), "sensor.test_west": tagWh((t) => (t < jahr ? 4 : 3.2)), "sensor.test_bezug": (t) => (fein(t) ? 0.24 : 5.76), "sensor.test_einspeisung": tagWh((t) => (t < jahr ? 10 : 9.2)),
  "sensor.test_server": (t) => (fein(t) ? 0.06 : 1.44), "sensor.test_kuehl": (t) => (fein(t) ? 0.03 : 0.72), "sensor.test_router": (t) => (fein(t) ? 0.01 : 0.24) };
const senden = async (sid, name, unit, rows, mean) => { for (let i = 0; i < rows.length; i += 1500) await ha.callWS({ type: "recorder/import_statistics", metadata: { has_mean: mean, has_sum: !mean, name, source: "recorder", statistic_id: sid, unit_of_measurement: unit, ...(neuHA ? { mean_type: mean ? 1 : 0, unit_class: mean ? null : "energy" } : {}) }, stats: rows.slice(i, i + 1500) }); };
await ha.api("/api/states/sensor.test_einstrahlung", { state: "120", attributes: { device_class: "irradiance", state_class: "measurement", unit_of_measurement: "W/m²", friendly_name: "Test Wetterstation" } });
for (const [n, name] of [["sued", "Süd"], ["west", "West"], ["bezug", "Bezug"], ["einspeisung", "Einspeisung"], ["server", "Server"], ["kuehl", "Kühlschrank <b>1</b>"], ["router", "Router"]]) await ha.api(`/api/states/sensor.test_${n}`, { state: "100", attributes: { device_class: "energy", state_class: "total_increasing", unit_of_measurement: "kWh", friendly_name: name } });
const t0 = Date.now();
await Promise.all([...Object.entries(Z).map(([sid, f]) => { let sum = 0; return senden(sid, null, "kWh", zeiten.map((t) => { sum += f(t); return { start: new Date(t).toISOString(), state: sum, sum: +sum.toFixed(5) }; }), false); }),
  senden("sensor.test_einstrahlung", null, "W/m²", zeiten.map((t) => ({ start: new Date(t).toISOString(), mean: sonne(t), min: sonne(t), max: sonne(t) })), true)]);
for (let i = 0; i < 90; i++) { const r = await ha.callWS({ type: "recorder/statistics_during_period", start_time: new Date(jetztH - 5 * H).toISOString(), period: "hour", statistic_ids: [...Object.keys(Z), "sensor.test_einstrahlung"], types: ["change", "mean"] }); if (Object.keys(r).length === 8) break; await sleep(1000); }
console.log(`   Statistik in ${Math.round((Date.now() - t0) / 1000)} s (${zeiten.length} Werte je Zähler)`);
const leer = { stat_cost: null, entity_energy_price: null };
const netz = neuHA ? { type: "grid", stat_energy_from: "sensor.test_bezug", stat_energy_to: "sensor.test_einspeisung", stat_cost: null, entity_energy_price: null, number_energy_price: 0.3, stat_compensation: null, entity_energy_price_export: null, number_energy_price_export: null, cost_adjustment_day: 0 }
  : { type: "grid", flow_from: [{ stat_energy_from: "sensor.test_bezug", ...leer, number_energy_price: 0.3 }], flow_to: [{ stat_energy_to: "sensor.test_einspeisung", stat_compensation: null, entity_energy_price: null, number_energy_price: null }], cost_adjustment_day: 0 };
await ha.callWS({ type: "energy/save_prefs", energy_sources: [...["sued", "west"].map((n) => ({ type: "solar", stat_energy_from: `sensor.test_${n}`, config_entry_solar_forecast: null })), netz],
  device_consumption: [{ stat_consumption: "sensor.test_server", name: "Server" }, { stat_consumption: "sensor.test_kuehl" }, { stat_consumption: "sensor.test_router", name: "Router", ...(neuHA ? { included_in_stat: "sensor.test_server" } : {}) }] });

// ---- 3) Reiter und Werte ----
await auf("test-byd"); l = await bis(leiste);
check("mit Daten: drei neue Reiter am Ende, Energiefluss vorn", !!l && l[0] === "energiefluss" && J(l.slice(-3)) === J(Object.keys(K)), l);
await sleep(2500); check("mit Daten: das Dashboard öffnet weiter mit „Akku“", (await ev(`(() => { const r = __alle("reiter-neo-card").find((x) => x.isConnected); return r._config.tabs[r._sel].id; })()`)) === "akku");
const warte = async (n, re) => { await reiter(n); await bis(`${re}.test(__tx(${J(K[n])}))`, 25000); await sleep(1200); return ev(`__tx(${J(K[n])})`); };
let s = await warte("grundlast", "/240 W/");
check("Grundlast: 240 W aus den Zählern, Server 60 W, Kühlschrank 30 W", /240 W/.test(s) && /60 W/.test(s) && /30 W/.test(s), s.slice(0, 420));
check("Grundlast: aufs Jahr 2.102 kWh und 631 €", /2\.10[0-9] kWh/.test(s) && /63[01](,\d+)? €/.test(s), (s.match(/[\d.,]+ (kWh|€)/g) || []).slice(0, 8)); await bild("02-grundlast");
s = await warte("verbraucher", "/Server/");
check("Verbraucher: Server vor Kühlschrank, Kosten in Euro, Rest nicht einzeln gemessen", s.indexOf("Server") > 0 && s.indexOf("Server") < s.indexOf("Kühlschrank") && /\d,\d\d €/.test(s) && /[Nn]icht einzeln gemessen/.test(s), s.slice(0, 420));
check("Verbraucher: Name mit HTML bleibt Text", /Kühlschrank <b>1<\/b>/.test(s) && (await ev(`!__k("haus-verbraucher-card").shadowRoot.querySelector("b > b, .row b b")`))); await bild("03-verbraucher");
s = await warte("einstrahlung", "/West/");
check("Einstrahlung: Sensor und Flächen selbst gefunden, West ein Fünftel weniger, Süd gleich", /Süd/.test(s) && /West/.test(s) && /[−-]20 %/.test(s) && /[±+]0 %/.test(s), s.slice(0, 520)); await bild("04-einstrahlung");
const ueber = "document.documentElement.scrollWidth - innerWidth";
check("PC: nichts ragt seitlich hinaus", (await ev(ueber)) <= 0); check("Reiter: kein Fehler in der Konsole", !fehler().length, fehler().slice(0, 3).join(" | "));

// ---- 4) Handy, dunkel, Englisch, Prüfsprache ----
await groesse(390, 844);
for (const n of Object.keys(K)) { await reiter(n); await sleep(1800); const u = await ev(`(() => { const k = __k(${J(K[n])}), r = k.getBoundingClientRect(); const L = [...k.shadowRoot.querySelectorAll("*")].filter((e) => { const b = e.getBoundingClientRect(); return b.width && b.right > r.right + 1 && !e.closest("svg") && ![...(function* (x) { while ((x = x.parentElement)) yield x; })(e)].some((x) => ["auto", "scroll", "hidden"].includes(getComputedStyle(x).overflowX)); }); return [${ueber}, L.length, L[0] && (L[0].className || L[0].tagName)]; })()`); check(`Handy: ${n} bleibt in der Breite`, u[0] <= 0 && !u[1], u); await bild(`05-handy-${n}`); }
await groesse(1280, 950);
await dash("test-haus", { views: [{ title: "Test", type: "panel", cards: [{ type: "vertical-stack", cards: Object.values(K).map((n) => ({ type: `custom:${n}`, language: "en" })) }] }] });
await auf("test-haus/0"); await bis(`/West/.test(__tx("pv-ertrag-card")) && /Server/.test(__tx("haus-verbraucher-card")) && /240 W/.test(__tx("haus-grundlast-card"))`); await sleep(1500);
for (const [n, t] of Object.entries(K)) { const x = (await ev(`__tx(${J(t)})`)).replace(/Süd|Kühlschrank|Bezug/g, ""); check(`Englisch: kein deutsches Wort (${n})`, x.length > 100 && !/[äöüß]|\b(und|nicht|Verbrauch|Monat|Jahr|Nacht|Tage|Ertrag|Einstrahlung|Netz|Akku|heute|bisher)\b/i.test(x), (x.match(/\S*[äöüß]\S*|\b(und|nicht|Verbrauch|Monat|Jahr|Nacht|Tage|Ertrag|Einstrahlung|Netz|Akku|heute|bisher)\b/gi) || []).slice(0, 6)); }
await bild("06-englisch"); check("Englisch: kein Fehler in der Konsole", !fehler().length, fehler().slice(0, 3).join(" | "));

// ---- 5) Schalter im Dashboard und Formulare ----
await dash("test-byd", { strategy: { type: "custom:byd-akku", verbraucher: false, grundlast_karte: { title: "Nachts" } } }); await auf("test-byd"); l = await bis(leiste);
check("Dashboard: Verbraucher aus, die anderen bleiben", !!l && !l.includes("verbraucher") && l.includes("grundlast") && l.includes("einstrahlung"), l);
s = await warte("grundlast", "/Nachts/"); check("Dashboard: Einstellungen der Karte kommen an", /Nachts/.test(s), s.slice(0, 60));
await auf("test-haus/0"); await bis(`__k("haus-verbraucher-card")`);
await ev(`(async () => { const H = await loadCardHelpers(); const e = await H.createCardElement({ type: "entities", entities: [] }); await e.constructor.getConfigElement(); await customElements.whenDefined("ha-form"); })()`);
for (const [n, t] of Object.entries(K)) {
  const r = await ev(`(async () => { const h = document.querySelector("home-assistant"), alt = h.shadowRoot.querySelector("#edbox"); if (alt) alt.remove(); const ed = await customElements.get(${J(t)}).getConfigElement(); window.__ed = ed; window.__cfg = null; ed.addEventListener("config-changed", (x) => { window.__cfg = x.detail.config; });
    ed.setConfig({ type: ${J("custom:" + t)}, unbekannt: { a: 1 } }); ed.hass = h.hass; const b = document.createElement("div"); b.id = "edbox"; b.style.cssText = "position:fixed;z-index:99;inset:0;overflow:auto;background:var(--primary-background-color,#fafafa);padding:16px"; b.append(ed); h.shadowRoot.append(b); await new Promise((f) => setTimeout(f, 2500)); return !!ed._f; })()`);
  await ev(`(() => { for (const e of __alle("ha-expansion-panel", __ed)) e.expanded = true; })()`); await sleep(1500);
  const f = await ev(`(() => { const F = __ed._f, l = [], g = (S) => { for (const x of S) { if (x.schema) g(x.schema); else if (x.name) l.push([x.name, F.computeLabel(x)]); } }; g(F.schema); return { n: l.length, ohne: l.filter(([a, b]) => !b || /^ed\\./.test(b)), datum: __alle("input[type=date],input[type=time],input[type=datetime-local],ha-date-input,ha-time-input", __ed).length }; })()`);
  check(`Formular ${n}: jedes Feld hat einen Namen, kein Datumsfeld des Browsers`, r && f.n > 3 && !f.ohne.length && !f.datum, f); await bild(`07-formular-${n}`);
  const c = await ev(`(() => { const F = __ed._f; F.dispatchEvent(new CustomEvent("value-changed", { detail: { value: { ...F.data, title: "Neu" } } })); const a = window.__cfg; F.dispatchEvent(new CustomEvent("value-changed", { detail: { value: { ...F.data, title: "" } } })); return [a, window.__cfg]; })()`);
  check(`Formular ${n}: schreibt nur Geändertes, Unbekanntes bleibt, leer räumt auf`, J(c) === J([{ type: `custom:${t}`, unbekannt: { a: 1 }, title: "Neu" }, { type: `custom:${t}`, unbekannt: { a: 1 } }]), c);
}
check("Formulare: kein Fehler in der Konsole", !fehler().length, fehler().slice(0, 3).join(" | "));
console.log(`${ok} bestanden, ${fail} fehlgeschlagen`);
await fetch(`http://127.0.0.1:${CPORT}/json/close/${page.id}`).catch(() => {});
ha.close(); process.exit(fail ? 1 : 0);
