// Prüfung im Wegwerf-HA 2.0 (Z-057): Karte „PV-Energiefluss“ so, wie ein neuer Nutzer sie bekommt – Reiter im Dashboard,
// Sensoren von selbst, Hinweis, Formular, Deutsch/Englisch. Fronius kommt aus dem Nachbau dev/nachbau/fronius.
//   sh dev/wegwerf_ha.sh <Ordner> start   (frischer Ordner; 2.0 richtet der Test selbst ein)
//   sh dev/chrome.sh start ; node dev/test_energiefluss_ha.mjs <Ordner> [<Ordner für Bilder>] ; sh dev/chrome.sh stop
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CPORT = process.env.CHROME_PORT || "9350";
const dir = process.argv[2], bilder = process.argv[3];
if (!dir) { console.error("Ordner fehlt"); process.exit(2); }
let ok = 0, fail = 0;
const check = (n, c, i = "") => { c ? ok++ : fail++; console.log(`${c ? "✓" : "✗"} ${n}${i !== "" ? `  (${typeof i === "string" ? i : JSON.stringify(i)})` : ""}`); return c; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms)), J = (x) => JSON.stringify(x);
for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 120) process.exit(2); await sleep(1000); }
const ha = await haTest(dir);
for (let i = 0; i < 120; i++) { if ((await ha.callWS({ type: "get_config" })).state === "RUNNING") break; await sleep(1000); }
const ver = (await ha.callWS({ type: "get_config" })).version, neuHA = !ver.startsWith("2024");
console.log(`HA ${ver}`);
const setzen = (d) => ha.callWS({ type: "call_service", domain: "fronius", service: "nachbau_setzen", service_data: d });
const zustand = (id, state, attributes = {}) => ha.api(`/api/states/${id}`, { state: String(state), attributes });

// ---- 0) 2.0 einrichten wie ein neuer Nutzer (nur OK drücken), ohne 1.x ----
const NEU = "byd_hvs_manager";
if (!(await ha.callWS({ type: "config_entries/get", domain: NEU })).length) {
  let f = await ha.api("/api/config/config_entries/flow", { handler: NEU, show_advanced_options: false });
  for (let i = 0; i < 8 && f.type === "form"; i++) {
    const d = {}; for (const x of f.data_schema || []) if (x.default !== undefined) d[x.name] = x.default;
    f = await ha.api(`/api/config/config_entries/flow/${f.flow_id}`, d);
  }
  check("2.0 eingerichtet (nur mit OK)", f.type === "create_entry", `${f.type} ${f.step_id || f.reason || ""}`);
  for (let i = 0; i < 30 && (await ha.callWS({ type: "config_entries/get", domain: NEU })).map((e) => e.state).join() !== "loaded"; i++) await sleep(1000);
}

// ---- Chrome ----
const page = await (await fetch(`http://127.0.0.1:${CPORT}/json/new?about:blank`, { method: "PUT" })).json();
const ws = new WebSocket(page.webSocketDebuggerUrl);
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
const bild = async (name) => { if (!bilder) return; fs.mkdirSync(bilder, { recursive: true }); const r = await send("Page.captureScreenshot", { format: "png" }); fs.writeFileSync(path.join(bilder, `${name}-${ver}.png`), Buffer.from(r.result.data, "base64")); };
await send("Page.enable"); await send("Runtime.enable"); await groesse(1280, 950);
const rt = JSON.parse(fs.readFileSync(path.join(dir, "testzugang.json"))).refresh_token;
await send("Page.addScriptToEvaluateOnNewDocument", { source: `try { localStorage.setItem("hassTokens", ${J(J({ access_token: "", token_type: "Bearer", expires_in: 1800, expires: 0, hassUrl: URL0, clientId: URL0 + "/", refresh_token: rt }))}); } catch (e) {}
  window.__alle = (sel, r = document) => { const o = [...r.querySelectorAll(sel)]; for (const e of r.querySelectorAll("*")) if (e.shadowRoot) o.push(...window.__alle(sel, e.shadowRoot)); return o; };
  window.__karte = () => window.__alle("pv-energiefluss-card").find((k) => k.isConnected && k.getBoundingClientRect().width > 0);
  window.__texte = (k) => { if (!k) return []; const o = [], g = (n) => { for (const c of n.childNodes) { if (c.nodeType === 3 && c.data.trim()) { const p = c.parentElement; if (p.closest("style,title,[hidden]") || p.closest("[style*='display: none']")) continue; o.push(c.data.trim()); } else if (c.childNodes) g(c); } }; g(k.shadowRoot); return o; };` });
const dash = async (u, config) => {
  if (!(await ha.callWS({ type: "lovelace/dashboards/list" })).some((d) => d.url_path === u)) await ha.callWS({ type: "lovelace/dashboards/create", url_path: u, title: u, mode: "storage", require_admin: false, show_in_sidebar: false });
  await ha.callWS({ type: "lovelace/config/save", url_path: u, config });
};
const auf = async (u) => { konsole = []; await send("Page.navigate", { url: `${URL0}/${u}` }); await bis(`document.readyState === "complete" && location.pathname.startsWith("/${u.split("/")[0]}")`); };
const fehler = () => konsole.filter((z) => /^(Ausnahme|error)/.test(z) && !/websocket|favicon|Failed to load resource|ResizeObserver/i.test(z));
const stand = `(() => { const k = __karte(); if (!k || !k._t || !k._t.ok) return null; const c = k._config, t = k._t; return { pv: t.pv, grid: t.grid, bat: t.bat, home: t.home, soc: t.soc, ok: t.ok, fehlt: c.fehlt, grid_c: c.grid, home_c: c.home, bat_c: c.battery, strings: c.strings, hint: (k.shadowRoot.querySelector(".hint:not([hidden])") || {}).textContent || null }; })()`;

// ---- 1) Vor Fronius: Karte allein sagt, was fehlt ----
const fronius = async () => (await ha.callWS({ type: "config_entries/get", domain: "fronius" })).length;
for (const e of await ha.callWS({ type: "config_entries/get", domain: "fronius" })) await ha.fetchWithAuth(`/api/config/config_entries/entry/${e.entry_id}`, { method: "DELETE" });
try { await ha.callWS({ type: "energy/save_prefs", energy_sources: [], device_consumption: [] }); } catch { /* noch nie angelegt */ }
await dash("test-fluss", { views: [{ title: "Test", type: "panel", cards: [{ type: "custom:pv-energiefluss-card" }] }] });
await auf("test-fluss/0");
let s = await bis(`(() => { const s = ${stand}; return s && s.hint ? s : null; })()`);
check("ohne Sensoren: Hinweis nennt Sonne und Netz", !!s && /Leistung der Sonne, Leistung am Netz/.test(s.hint) && s.fehlt.includes("pv") && s.fehlt.includes("grid"), s && s.hint.slice(0, 80));
await bild("01-leer");
// ---- 2) Fronius kommt dazu: findet die Karte sie ohne Neuladen? ----
const flow = await ha.api("/api/config/config_entries/flow", { handler: "fronius" });
check("Fronius-Nachbau eingerichtet", flow.type === "create_entry" && (await fronius()) === 1, flow.type);
await sleep(11000); await setzen({ pv: 4200, netz: -1000, akku: -1500, haus: 1700, soc: 55.5 });
s = await bis(`(() => { const s = ${stand}; return s && !s.fehlt.length && s.ok.grid && s.ok.bat ? s : null; })()`, 40000);
check("Fronius dazu: Karte findet alles selbst, ohne Neuladen", !!s && !s.hint, s ? { strings: s.strings, grid: s.grid_c } : await ev(stand));
check("Werte: Sonne 4200, Einspeisung 1000, Akku lädt 1500, Haus 1700 (aus Fronius), Ladestand 55,5", !!s && s.pv === 4200 && s.grid === -1000 && s.bat === -1500 && s.home === 1700 && s.soc === 55.5, s && [s.pv, s.grid, s.bat, s.home, s.soc]);
check("Ab Werk ausgeschaltete Sensoren werden nicht gebraucht", !!s && s.grid_c.import_entity === "sensor.solarnet_power_grid_import" && s.grid_c.export_entity === "sensor.solarnet_power_grid_export" && s.home_c.entity === "sensor.solarnet_power_load_consumed", s && s.grid_c);
await sleep(2500);
let tx = await ev(`__texte(__karte())`);
check("Im Bild: Werte und Beschriftung auf Deutsch", ["Sonne", "100 % eigener Strom", "Netz", "Akku", "↑ Einspeisung", "lädt 1,50 kW"].every((x) => tx.some((y) => y.includes(x))), tx.slice(0, 30).join(" | "));
check("ohne Geräte: kein leerer Platz unter dem Haus", (await ev(`__karte()._svg.viewBox.baseVal.height`)) === 430);
check("kein Fehler in der Konsole", !fehler().length, fehler().slice(0, 3).join(" | "));
await bild("02-fronius");
// Antippen: Akku ohne Helfer → Details des Ladestands; mit Einstellungen der Steuerung → deren Fenster
const knoten = `__karte()._svg.querySelector(".node.bat")`;
const mi = await ev(`(async () => { const k = __karte(); let id = null; k.addEventListener("hass-more-info", (e) => { id = e.detail.entityId; e.stopPropagation(); }, { once: true }); const n = ${knoten}; n.dispatchEvent(new MouseEvent("click", { bubbles: true })); return id; })()`);
check("Akku angetippt, keine Steuerung eingerichtet: Details des Ladestands", mi === "sensor.speicher_state_of_charge", mi);
const fe = await ev(`(async () => { const k = __karte(), alt = k._config.battery; k._config.battery = { ...alt, control: { mode_entity: "input_select.akku_modus", soc_entity: alt.soc_entity } }; const n = ${knoten}; n.dispatchEvent(new MouseEvent("click", { bubbles: true })); const o = !!(k._dlg && k._dlg.open && k._dlgCard); if (k._dlg) k._dlg.close(); k._config.battery = alt; return o; })()`);
check("Akku angetippt, Steuerung eingerichtet: deren Fenster", fe === true, fe);
// Nacht: Entladen und Bezug, nichts darf das Vorzeichen verlieren
await setzen({ pv: 0, netz: 200, akku: 800, haus: 1000, soc: 40 });
s = await bis(`(() => { const s = ${stand}; return s && s.grid === 200 ? s : null; })()`, 15000);
check("Nacht: Bezug 200, Entladen 800, Haus 1000", !!s && s.pv === 0 && s.bat === 800 && s.home === 1000, s && [s.pv, s.grid, s.bat, s.home]);
const fl = await ev(`(() => { const k = __karte(); return k._flows(k._t); })()`);
check("Nacht: Flüsse Netz → Haus 200, Akku → Haus 800", fl.gridHome === 200 && fl.batHome === 800 && fl.pvHome === 0, fl);
await setzen({ weg: true }); s = await bis(`(() => { const s = ${stand}; return s && !s.ok.grid ? s : null; })()`, 15000);
await sleep(1500); tx = await ev(`__texte(__karte())`);
check("Fronius nicht erreichbar: „nicht verfügbar“, keine erfundenen Werte", !!s && tx.includes("nicht verfügbar") && !tx.some((x) => /^\d.*kW$/.test(x)), tx.filter((x) => /W|verf/.test(x)).join(" | "));
await setzen({ weg: false, pv: 4200, netz: -1000, akku: -1500, haus: 1700, soc: 55.5 });
// ---- 3) Reiter im Dashboard „BYD Akku“ ----
await dash("test-akku", { strategy: { type: "custom:byd-akku" } });
await auf("test-akku");
const leiste = `(() => { const r = __alle("reiter-neo-card").find((x) => x.isConnected); return r && r._config ? r._config.tabs.map((t) => t.id) : null; })()`;
let l = await bis(leiste);
check("Dashboard: Reiter „Energiefluss“ steht vorn", !!l && l[0] === "energiefluss" && l.includes("akku"), l);
const namen = await bis(`(() => { const r = __alle("reiter-neo-card").find((x) => x.isConnected); const n = [...r.shadowRoot.querySelectorAll(".bar button span")].map((x) => x.textContent); return n.length && n.every(Boolean) ? n : null; })()`);
check("Dashboard: Name des Reiters", !!namen && namen[0] === "Energiefluss", namen);
await sleep(3000);
check("Dashboard: öffnet weiter mit „Akku“", (await ev(`(() => { const r = __alle("reiter-neo-card").find((x) => x.isConnected); return r._config.tabs[r._sel].id; })()`)) === "akku");
await ev(`__alle("reiter-neo-card").find((x) => x.isConnected).shadowRoot.querySelector(".bar button").click()`);
s = await bis(`(() => { const s = ${stand}; return s && s.ok.grid && !s.fehlt.length ? s : null; })()`);
check("Dashboard: Karte im Reiter zeigt Werte", !!s && s.pv === 4200, s && s.pv);
await sleep(2500); await bild("03-dashboard");
const ueber = `(() => { const k = __karte(), r = k.getBoundingClientRect(); return { breit: Math.round(r.width), seite: document.documentElement.scrollWidth - innerWidth, hoch: Math.round(r.height) }; })()`;
check("PC: nichts ragt seitlich hinaus", (await ev(ueber)).seite <= 0, await ev(ueber));
check("Klassische Ansicht: Karte bleibt", await (async () => { await ev(`(() => { const r = __alle("reiter-neo-card").find((x) => x.isConnected); return r._look(true); })()`); await sleep(2500); const a = await ev(`!!__karte()`); await ev(`(() => { const r = __alle("reiter-neo-card").find((x) => x.isConnected); return r._look(false); })()`); return a; })());
check("Dashboard: kein Fehler in der Konsole", !fehler().length, fehler().slice(0, 3).join(" | "));
// Akku antippen: ohne Helfer die Details, kein Fehler
await groesse(390, 844); await sleep(2500);
check("Handy: nichts ragt seitlich hinaus", (await ev(ueber)).seite <= 0, await ev(ueber)); await bild("04-handy"); await groesse(1280, 950);
// ---- 4) Schalter und „damit öffnen“ ----
await dash("test-akku", { strategy: { type: "custom:byd-akku", energiefluss: "start", energiefluss_karte: { kwp: 9.9, language: "en" } } }); await auf("test-akku");
s = await bis(`(() => { const s = ${stand}; return s && s.ok.grid ? s : null; })()`); await sleep(2500); tx = s ? await ev(`__texte(__karte())`) : [];
check("„start“: öffnet mit Energiefluss; Einstellungen kommen an (9,9 kWp, Englisch)", !!s && s.strings[0].kwp === 9.9 && tx.includes("Sun") && tx.includes("Grid") && tx.some((x) => /42% of 9[.,]9 kWp/.test(x)), tx.slice(0, 14).join(" | "));
check("Englisch: Prozent immer ohne Leerzeichen", !tx.some((x) => /\d %/.test(x)), tx.filter((x) => /%/.test(x)).join(" | "));
check("Englisch: kein deutsches Wort im Bild", !tx.some((x) => /[äöüß]|\b(Sonne|Haus|Netz|Akku|heute|Bezug|Einspeisung|lädt|ruhig|Erzeugt|Verbraucht)\b/.test(x)), tx.filter((x) => /[äöüß]/.test(x)).join(" | ")); await bild("05-englisch");
await dash("test-akku", { strategy: { type: "custom:byd-akku", energiefluss: false } }); await auf("test-akku"); l = await bis(leiste);
check("„false“: kein Reiter", !!l && !l.includes("energiefluss") && l.length >= 4, l);
// ---- 4b) „Beim Öffnen“: Der gewählte Start-Reiter zählt auch, wenn auf dem Gerät schon ein Reiter angetippt wurde (Z-124) ----
{
  const offen = `(() => { const r = __alle("reiter-neo-card").find((x) => x.isConnected); return r && r._config && r._config.tabs[r._sel] ? r._config.tabs[r._sel].id : null; })()`;
  const neu = async (c, w) => { if (c) await dash("test-akku", { strategy: { type: "custom:byd-akku", ...c } }); await auf("test-akku"); if (w) await bis(`${offen} === ${J(w)}`, 8000); else await bis(offen); await sleep(1500); return ev(offen); };
  const tipp = async (id) => { await ev(`(() => { const r = __alle("reiter-neo-card").find((x) => x.isConnected), i = r._config.tabs.findIndex((t) => t.id === ${J(id)}); r.shadowRoot.querySelectorAll(".bar button")[i].click(); })()`); await sleep(500); return ev(offen); };
  await neu({}); const t1 = await tipp("statistik"), g1 = await neu();
  check("ohne Wahl: öffnet mit dem zuletzt angetippten Reiter (wie bisher)", t1 === "statistik" && g1 === "statistik", [t1, g1]);
  const g2 = await neu({ energiefluss: "start" }), t2 = await tipp("akku"), g3 = await neu();
  check("Energiefluss gewählt: öffnet damit, obwohl schon ein Reiter angetippt war; danach zählt der angetippte", g2 === "energiefluss" && t2 === "akku" && g3 === "akku", [g2, t2, g3]);
  const g4 = await neu({ card: { default: "heatmap" } }), g5 = await neu({ energiefluss: "start" }), g6 = await neu({ card: { default: "akku" }, energiefluss: false });
  check("umgestellt und wieder zurück: jede neue Wahl zählt", g4 === "heatmap" && g5 === "energiefluss" && g6 === "akku", [g4, g5, g6]);
  // Zweites Dashboard mit anderer Wahl dazwischen geöffnet: Das erste behält seinen angetippten Reiter
  await neu({ energiefluss: "start" }); const t3 = await tipp("statistik");
  await dash("test-akku2", { strategy: { type: "custom:byd-akku", card: { default: "heatmap" } } }); await auf("test-akku2"); await bis(`${offen} === "heatmap"`, 8000); await sleep(1500); const z1 = await ev(offen), z2 = await tipp("akku"), g7 = await neu();
  await auf("test-akku2"); await bis(offen); await sleep(1500); const z3 = await ev(offen), g8 = await neu({}), g9 = (await tipp("heatmap"), await neu());
  check("zwei Dashboards: jedes behält seinen angetippten Reiter", t3 === "statistik" && z1 === "heatmap" && z2 === "akku" && g7 === "statistik" && z3 === "akku", [t3, z1, z2, g7, z3]);
  check("Wahl gelöscht: öffnet mit Akku, danach zählt der angetippte", g8 === "akku" && g9 === "heatmap", [g8, g9]);
}
// ---- 4c) Reiter samt Einstellungen von einer anderen Seite (same_as, Z-138) ----
{
  const quelle = (tabs) => dash("test-quelle", { title: "Quelle", views: [{ title: "Leer", cards: [] }, { title: "Solar", path: "solar", cards: [{ type: "vertical-stack", cards: [{ type: "custom:reiter-neo-card", default: "heatmap", tabs }] }] }] });
  const reiter = `(() => { const r = __alle("reiter-neo-card").find((x) => x.isConnected); return r && r._config && r._config.tabs[r._sel] ? { ids: r._config.tabs.map((t) => t.id), offen: r._config.tabs[r._sel].id, karte: (r._config.tabs.find((t) => t.id === "akku") || {}).card } : null; })()`;
  const A = { card: { type: "custom:akku-neo-card", soc_decimals: 2 } }, H = { card: { type: "custom:mppt-heatmap-neo-card" } };
  // der zuletzt angetippte Reiter (oben: Heatmap) gilt sonst weiter
  const vergessen = () => ev(`(() => { localStorage.removeItem("reiter-card:byd-akku:test-akku"); return true; })()`);
  await vergessen(); await quelle([H, A]); await dash("test-akku", { strategy: { type: "custom:byd-akku", same_as: "/test-quelle/solar" } }); await auf("test-akku"); let q = await bis(reiter); await sleep(1500); q = await ev(reiter);
  check("same_as: genau die Reiter der anderen Seite samt Einstellungen, geöffnet mit Akku", !!q && J(q.ids) === J(["heatmap", "akku"]) && q.offen === "akku" && q.karte.soc_decimals === 2, q); await bild("05b-uebernommen");
  await quelle([A, H, { id: "verlauf", name: "Verlauf", card: { type: "custom:pv-statistik-neo-card" } }]); await auf("test-akku"); await bis(reiter); await sleep(1500); q = await ev(reiter);
  check("same_as: Änderung dort gilt beim nächsten Öffnen", !!q && J(q.ids) === J(["akku", "heatmap", "verlauf"]), q);
  await vergessen(); await dash("test-akku", { strategy: { type: "custom:byd-akku", same_as: "/test-quelle/gibtsnicht" } }); await auf("test-akku"); await bis(reiter); await sleep(1500); q = await ev(reiter);
  check("same_as: Seite nicht gefunden – das eigene Dashboard mit Energiefluss", !!q && q.ids[0] === "energiefluss" && q.ids.includes("akku") && q.offen === "akku", q);
}
// ---- 5) Energie-Dashboard geht vor (neue HA: Leistungen, alte: nur Zähler) ----
const W = { unit_of_measurement: "W", device_class: "power", state_class: "measurement" }, K = { unit_of_measurement: "kWh", device_class: "energy", state_class: "total_increasing" };
for (const [i, v] of [["sued", 2600], ["garage", 1400], ["server", 85], ["waschmaschine", 1900]]) { await zustand(`sensor.test_${i}_power`, v, { ...W, friendly_name: `Test ${i}` }); await zustand(`sensor.test_${i}_energy`, 5, { ...K, friendly_name: `Test ${i}` }); }
const rate = (x) => (neuHA ? { stat_rate: x } : {});
const netzQ = neuHA ? { type: "grid", stat_energy_from: "sensor.smart_meter_real_energy_consumed", stat_energy_to: "sensor.smart_meter_real_energy_produced", stat_cost: null, entity_energy_price: null, number_energy_price: null, stat_compensation: null, entity_energy_price_export: null, number_energy_price_export: null, cost_adjustment_day: 0, power_config: { stat_rate_from: "sensor.solarnet_power_grid_import", stat_rate_to: "sensor.solarnet_power_grid_export" } }
  : { type: "grid", flow_from: [{ stat_energy_from: "sensor.smart_meter_real_energy_consumed", stat_cost: null, entity_energy_price: null, number_energy_price: null }], flow_to: [{ stat_energy_to: "sensor.smart_meter_real_energy_produced", stat_compensation: null, entity_energy_price: null, number_energy_price: null }], cost_adjustment_day: 0 };
await ha.callWS({ type: "energy/save_prefs", energy_sources: [{ type: "solar", stat_energy_from: "sensor.test_sued_energy", config_entry_solar_forecast: null, ...rate("sensor.test_sued_power") }, { type: "solar", stat_energy_from: "sensor.test_garage_energy", config_entry_solar_forecast: null, ...rate("sensor.test_garage_power") }, netzQ],
  device_consumption: [{ stat_consumption: "sensor.test_waschmaschine_energy", name: "Waschmaschine", ...rate("sensor.test_waschmaschine_power") }, { stat_consumption: "sensor.test_server_energy", name: "Server", ...rate("sensor.test_server_power") }] });
await sleep(3000);
await dash("test-fluss", { views: [{ title: "Test", type: "panel", cards: [{ type: "custom:pv-energiefluss-card", consumers: ["auto", { entity: "sensor.test_server_power", name: "Server", auto_flow: false }] }] }] }); await auf("test-fluss/0");
s = await bis(`(() => { const s = ${stand}; return s && s.ok.grid && !s.fehlt.length ? s : null; })()`);
const geraete = await ev(`(() => { const k = __karte(); return k._devDefs.map((d) => [d.name, d.entity, d.autoFlow, d.icon]); })()`);
if (neuHA) {
  check("Energie-Dashboard: zwei Strings, Netz aus dem von HA gebildeten Sensor, richtiges Vorzeichen", !!s && s.strings.map((x) => x.entity).join() === "sensor.test_sued_power,sensor.test_garage_power" && s.pv === 4000 && s.grid === -1000 && !!s.grid_c.entity, s && { pv: s.pv, grid: s.grid, g: s.grid_c });
  check("Energie-Dashboard: fremde Sonne – Haus wird gerechnet (4000 − 1000 − 1500)", !!s && s.home_c === null && s.home === 1500, s && s.home);
  check("Energie-Dashboard: Geräte mit Symbol, Server nur im Dock", geraete.length === 2 && geraete[0][0] === "Waschmaschine" && geraete[0][3] === "mdi:washing-machine" && geraete[1][2] === false, geraete);
} else check("alte HA ohne Leistungen im Energie-Dashboard: Sonne und Netz von Fronius, fremde Zähler genannt", !!s && s.pv === 4200 && s.grid === -1000 && s.home_c === null, s && { pv: s.pv, grid: s.grid, home: s.home_c });
await sleep(3000); await bild("06-energie");
// Lange Namen der Strings, PC und Handy: Name, Balken und Wert nebeneinander, nichts ragt hinaus
const lang = { type: "custom:pv-energiefluss-card", battery: false, strings: [{ name: "Garagendach hinten Südost", entity: "sensor.test_sued_power", kwp: 12.5 }, { name: "Süd", entity: "sensor.test_garage_power" }] };
await dash("test-fluss", { views: [{ title: "Test", type: "panel", cards: [lang] }] });
for (const [w, h] of [[1280, 950], [390, 844]]) {
  await groesse(w, h); await auf("test-fluss/0"); await bis(`(() => { const s = ${stand}; return s && s.ok.grid ? s : null; })()`); await sleep(2500);
  const l = await ev(`(() => { const k = __karte(), b = k._svg.getBoundingClientRect(); return k._legend.map((x) => { const n = x.bf.previousSibling.previousSibling.getBoundingClientRect(), t = x.bf.previousSibling.getBoundingClientRect(), v = x.vt.getBoundingClientRect(); return { frei: +(t.left - n.right).toFixed(1), wert: +(v.left - t.right).toFixed(1), rand: +(b.right - v.right).toFixed(1) }; }); })()`);
  check(`lange String-Namen (${w} px): nichts überdeckt sich`, l.length === 2 && l.every((x) => x.frei >= 0 && x.wert >= 0 && x.rand >= 0), l);
  check(`kWp nur bei einem von zwei Strings (${w} px): keine falsche Prozentzahl`, !(await ev(`__texte(__karte())`)).some((x) => /kWp/.test(x)));
  check(`ohne Akku (${w} px): keine Leitungen ins Leere`, J(await ev(`Object.keys(__karte()._ribs).filter((x) => /[bB]at/.test(x))`)) === "[]"); await bild(`09-ohne-akku-${w}`);
}
await groesse(1280, 950);
// ---- 6) Alles übersetzt? Mit der Prüfsprache steht jeder Text der Karte in ⟦…⟧ ----
await dash("test-fluss", { views: [{ title: "Test", type: "panel", cards: [{ type: "custom:pv-energiefluss-card", language: "qps", weather: "weather.test", title: "Titel" }] }] });
await zustand("weather.test", "rainy", { temperature: 7.5, temperature_unit: "°C", friendly_name: "Test" }); await auf("test-fluss/0");
await bis(`(() => { const s = ${stand}; return s && s.ok.grid ? s : null; })()`); await sleep(3000);
const roh = await ev(`(() => { const k = __karte(); k._rpScrub(Date.now() - 36e5, false); return new Promise((r) => setTimeout(() => { const a = __texte(k).concat([...k.shadowRoot.querySelectorAll("[aria-label]")].map((e) => e.getAttribute("aria-label")), [...k.shadowRoot.querySelectorAll("title")].map((e) => e.textContent), [...k.shadowRoot.querySelectorAll("[title]")].map((e) => e.title)); k._rpExit(); r(a); }, 2500)); })()`);
const offen = [...new Set(roh)].map((x) => x.replace(/(?<=\d )kWh\b/g, "")).filter((x) => !/⟦/.test(x) && /[A-Za-zÄÖÜäöüß]{3,}/.test(x) && !/^(Titel|Test .*|Waschmaschine|Server|MPPT \d+|kWh|kWp)$/.test(x));
check("kein unübersetzter Text (Anzeige, Vorlesetexte, Hinweise)", roh.length > 20 && !offen.length, offen.slice(0, 8).join(" | ") || `${roh.length} Texte`);
// Dunkles Design: Die Karte baut sich neu auf, sobald sie die Sensoren gefunden hat, und muss dabei dunkel bleiben
const dunkel = (an) => send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value: an ? "dark" : "light" }] });
await zustand("weather.test", "sunny", { temperature: 7.5, temperature_unit: "°C", friendly_name: "Test" });
for (const design of ["neo2", "neo3"]) {
  await dunkel(true); await dash("test-fluss", { views: [{ title: "Test", type: "panel", cards: [{ type: "custom:pv-energiefluss-card", design, weather: "weather.test" }] }] }); await auf("test-fluss/0"); await bis(`(() => { const s = ${stand}; return s && s.ok.grid ? s : null; })()`); await sleep(2500);
  const d = await ev(`(() => { const k = __karte(); return [k._hass.themes.darkMode, k._isDark(), k._card.classList.contains("dark"), k._clouds.filter((c) => c.g.style.display !== "none").length]; })()`); await dunkel(false); await sleep(1500);
  check(`${design}: dunkles Design kommt an, helles auch; klarer Himmel ohne Wolke`, J(d) === "[true,true,true,0]" && (await ev(`__karte()._card.classList.contains("dark")`)) === false, d);
}
// ---- 7) Ansicht Neo3: erst ohne Verlauf (sieht dann aus wie Neo2), dann mit eingespielter Statistik ----
{
  const neo3 = async (o = {}) => { await dash("test-fluss", { views: [{ title: "Test", type: "panel", cards: [{ type: "custom:pv-energiefluss-card", design: "neo3", ...o }] }] }); await auf("test-fluss/0"); await bis(`(() => { const s = ${stand}; return s && s.ok.grid ? s : null; })()`); await sleep(3500); };
  await neo3(); check("Neo3 ohne Verlauf: keine Herkunft, kein Fehler", (await ev(`(() => { const k = __karte(); return [k._config.design, k._orig, k._batO ? k._batO.t.style.display : ""]; })()`)).join("|") === "neo3||none" && !fehler().length, fehler().slice(0, 3).join(" | "));
  const vorher = await ha.callWS({ type: "energy/get_prefs" });
  // 15 Tage Stundenwerte: nachts 6 kWh aus dem Netz in den Akku, mittags 4 kWh von der Sonne, abends 10 kWh ans Haus
  const std = new Date(); std.setMinutes(0, 0, 0); const n = 15 * 24, soc = "sensor.speicher_state_of_charge", Z = ["test_neo_sonne", "test_neo_bezug", "test_neo_einspeisung", "test_neo_rein", "test_neo_raus"].map((x) => "sensor." + x), sum = [0, 0, 0, 0, 0], L = Z.map(() => []), S = [], jetzt = Date.now(), fuenf = Object.fromEntries([soc, ...Z].map((x) => [x, []]));
  const stand5 = (h) => Math.max(1, 10 * (h < 1 ? 0 : h < 4 ? (h - 1) * 2 : h < 10 ? 6 : h < 14 ? h - 4 : h < 18 ? 10 : 10 - ((h - 18) * 10) / 6));
  for (let i = n; i >= 0; i--) {
    const t = new Date(std - i * 36e5), h = t.getHours(), z = [h >= 10 && h < 14 ? 1.5 : 0, h >= 1 && h < 4 ? 2.5 : h < 10 || (h >= 14 && h < 18) ? 0.5 : 0, 0, h >= 1 && h < 4 ? 2 : h >= 10 && h < 14 ? 1 : 0, h >= 18 ? 10 / 6 : 0];
    // die letzten 24 Stunden auch in 5-Minuten-Schritten, bis kurz vor jetzt (die laufende Stunde nur so)
    if (i <= 24) for (let m = 0; m < 12 && +t + (m + 1) * 3e5 < jetzt; m++) { const st = (+t + m * 3e5) / 1000; z.forEach((v, k) => fuenf[Z[k]].push([st, null, sum[k] + (v * (m + 1)) / 12])); fuenf[soc].push([st, stand5(h + m / 12), null]); }
    if (!i) { z.forEach((v, k) => { sum[k] = fuenf[Z[k]].length ? fuenf[Z[k]][fuenf[Z[k]].length - 1][2] : sum[k]; }); break; }
    z.forEach((v, k) => { sum[k] += v; L[k].push({ start: t.toISOString(), state: sum[k], sum: sum[k] }); }); const x = h < 1 ? 0 : h < 4 ? (h - 1) * 2 : h < 10 ? 6 : h < 14 ? h - 4 : h < 18 ? 10 : 10 - ((h - 18) * 10) / 6; S.push({ start: t.toISOString(), mean: Math.max(1, x * 10), min: 0, max: 100 });
  }
  for (const [k, id] of Z.entries()) await zustand(id, sum[k].toFixed(3), { ...K, friendly_name: id });
  const imp = (id, unit, stats, summe) => ha.callWS({ type: "recorder/import_statistics", metadata: { has_mean: !summe, has_sum: summe, mean_type: summe ? 0 : 1, unit_class: summe ? "energy" : null, name: null, source: "recorder", statistic_id: id, unit_of_measurement: unit }, stats }).catch(() => ha.callWS({ type: "recorder/import_statistics", metadata: { has_mean: !summe, has_sum: summe, name: null, source: "recorder", statistic_id: id, unit_of_measurement: unit }, stats }));
  for (const [k, id] of Z.entries()) await imp(id, "kWh", L[k], true);
  await imp(soc, "%", S, false);
  // 5-Minuten-Werte lassen sich nicht einspielen: direkt in die Datenbank des Wegwerf-HA
  await sleep(4000); execFileSync("docker", ["exec", "-i", process.env.HA_CONTAINER || "zwei-null-ha", "python3", "-c", `import json, sqlite3, sys, time
c = sqlite3.connect("/config/home-assistant_v2.db", timeout=30)
for sid, zeilen in json.load(sys.stdin).items():
    m = c.execute("select id from statistics_meta where statistic_id = ?", (sid,)).fetchone()[0]
    c.executemany("insert or replace into statistics_short_term (created_ts, metadata_id, start_ts, mean, state, sum) values (?, ?, ?, ?, ?, ?)", [(time.time(), m, s, w, x, x) for s, w, x in zeilen])
c.commit()`], { input: J(fuenf) });
  const grid = neuHA ? { type: "grid", stat_energy_from: Z[1], stat_energy_to: Z[2], stat_cost: null, entity_energy_price: null, number_energy_price: null, stat_compensation: null, entity_energy_price_export: null, number_energy_price_export: null, cost_adjustment_day: 0 } : { type: "grid", flow_from: [{ stat_energy_from: Z[1], stat_cost: null, entity_energy_price: null, number_energy_price: null }], flow_to: [{ stat_energy_to: Z[2], stat_compensation: null, entity_energy_price: null, number_energy_price: null }], cost_adjustment_day: 0 };
  await ha.callWS({ type: "energy/save_prefs", energy_sources: [{ type: "solar", stat_energy_from: Z[0], config_entry_solar_forecast: null }, grid, { type: "battery", stat_energy_from: Z[4], stat_energy_to: Z[3] }] }); await sleep(4000);
  await neo3();
  const o = await bis(`(() => { const k = __karte(); return k && k._hist ? { q: k._hist.q, u: k._hist.u, k100: k._hist.k100, prof: !!k._hist.prof } : null; })()`, 20000);
  // Rechnung: Jeden Tag kommen 6 kWh aus dem Netz und 4 kWh von der Sonne dazu, der Rest vom Vortag ist fast leer
  check("Neo3 mit Verlauf: rund 60 % aus dem Netz, Kapazität rund 10 kWh aus dem Verlauf", !!o && Math.abs(o.q - 0.6) < 0.05 && o.u < 0.01 && Math.abs(o.k100 - 10) < 1 && o.prof, o);
  // Herkunft jetzt: seit Mitternacht 2 kWh je Stunde aus dem Netz (1–4 Uhr), 1 kWh je Stunde von der Sonne (10–14 Uhr), davor fast leer
  const jh = new Date().getHours() + new Date().getMinutes() / 60, netzK = 2 * Math.min(3, Math.max(0, jh - 1)), sonneK = Math.min(4, Math.max(0, jh - 10)), q0 = (netzK + 0.06) / (netzK + sonneK + 0.1);
  const h1 = await bis(`(() => { const k = __karte(); return k && k._orig ? { q: k._orig.q, stufen: k._orig.pts.length, t: k._batO.t.textContent, zu: k._batO.t.style.display } : null; })()`, 20000);
  check("Neo3 mit 5-Minuten-Werten: Herkunft des Akkustroms stimmt und steht am Akku", !!h1 && Math.abs(h1.q - q0) < 0.05 && h1.stufen > Math.max(1, jh * 10) && h1.zu !== "none" && h1.t.includes(`${Math.round((1 - h1.q) * 100)} % von der Sonne`), { erwartet: +q0.toFixed(3), ...h1 });
  check("Neo3: kein Fehler in der Konsole", !fehler().length, fehler().slice(0, 3).join(" | ")); await bild("11-neo3");
  // „autark“ (Neo2) wie die PV-Statistik daneben: Netzstrom für den Akku zählt nicht als eigener Strom (Z-131)
  await dash("test-fluss", { views: [{ title: "Test", cards: [{ type: "custom:pv-energiefluss-card" }, { type: "custom:pv-statistik-neo-card" }] }] }); await auf("test-fluss/0");
  const autark = () => bis(`(() => { const k = __karte(), t = k && k._today && k._today.use, e = k && k._energy, p = __alle("pv-statistik-neo-card").find((x) => x.isConnected), h = p && p.shadowRoot && p.shadowRoot.querySelector(".nhead"); if (!t || !e || !/\\d/.test(t.kpi.textContent) || !h || !/\\d+\\s?%/.test(h.textContent)) return null;
    return { fluss: parseInt(t.kpi.textContent), wort: t.kl.textContent, hinweis: t.kl.parentElement.title, auswertung: +/(\\d+)\\s?%/.exec(h.textContent)[1], kopf: h.textContent, bin: e.bin, imp: e.imp, home: e.home }; })()`, 30000);
  const au = await autark();
  check("„autark“ im Energiefluss = PV-Auswertung (Tag mit Netzladen)", !!au && au.wort === "autark" && Math.abs(au.fluss - au.auswertung) <= 1, au);
  check("Hinweis nennt den Netzstrom im Akku", !!au && (jh < 1.5 || /kWh gingen aus dem Netz in den Akku/.test(au.hinweis)), au); await bild("11b-autark");
  // Oben steht je nach Uhrzeit 0 = 0. Mit 10 kWh mehr Sonne liegt der Wert dazwischen: Erst da unterscheiden sich die Rechnungen
  const mehrSonne = (kwh) => { const h0 = new Date(); h0.setHours(0, 0, 0, 0); return ha.callWS({ type: "recorder/adjust_sum_statistics", statistic_id: Z[0], start_time: h0.toISOString(), adjustment: kwh, adjustment_unit_of_measurement: "kWh" }); };
  await mehrSonne(10); await sleep(3000); await auf("test-fluss/0"); const a2 = await autark();
  check("„autark“ = PV-Auswertung, auch zwischen 0 und 100 %", !!a2 && a2.fluss > 0 && a2.fluss < 100 && Math.abs(a2.fluss - a2.auswertung) <= 1 && Math.abs(a2.fluss - 100 * (1 - a2.imp / a2.home)) <= 1, a2);
  await mehrSonne(-10); await sleep(2000);
  await neo3();
  // Rückblick: Wischen spult, höchstens 24 Stunden; die Herkunft stimmt auch gestern (jeden Tag dieselbe Rechnung)
  const maus = (type, x, y) => send("Input.dispatchMouseEvent", { type, x, y, button: "left", buttons: type === "mouseReleased" ? 0 : 1, clickCount: 1 }), F = await ev(`(() => { const b = __karte()._svg.getBoundingClientRect(); return [b.x, b.width, b.y + b.height * 0.06]; })()`);
  const wisch = async (a, b) => { await maus("mousePressed", F[0] + F[1] * a, F[2]); for (let i = 1; i <= 10; i++) { await maus("mouseMoved", F[0] + F[1] * (a + ((b - a) * i) / 10), F[2]); await sleep(16); } await sleep(80); await maus("mouseReleased", F[0] + F[1] * b, F[2]); };
  const zurueck = `(() => { const k = __karte(), r = k._rp; return { std: r ? +((Date.now() - r.t) / 36e5).toFixed(2) : null, leiste: k.shadowRoot.querySelector(".rpr").classList.contains("on"), text: k._rpCur.txt.textContent }; })()`;
  await wisch(0.7, 0.5); await sleep(900); const z1 = await ev(zurueck); for (let i = 0; i < 9; i++) { await wisch(0.9, 0.1); await sleep(80); } await sleep(1200); const z2 = await ev(zurueck);
  check("Neo3: Wischen spult zurück, höchstens 24 Stunden bis gestern", z1.std > 0.3 && z1.std < 20 && z1.leiste && Math.abs(z2.std - 24) < 0.1 && /^gestern \d/.test(z2.text), [z1, z2]);
  // vor Mitternacht kennt die Karte nur Stundenwerte: Dort gilt der Stand der letzten vollen Stunde
  const proben = []; for (let x = 23; x > 0; x--) { const d = new Date(Date.now() - x * 36e5), h = d.getHours() + d.getMinutes() / 60; if (h >= 4 && h <= 22 && x % 4 === 3) { const u = d.getDate() === new Date().getDate() ? h : Math.floor(h), a = 2 * Math.min(3, Math.max(0, u - 1)), b = Math.min(4, Math.max(0, u - 10)), soll = Math.round((1 - (a + 0.06) / (a + b + 0.1)) * 100); await ev(`__karte()._rpGo(${+d}); 0`); await sleep(1300); const t = await ev(`(() => { const k = __karte(); return k._batO.t.style.display === "none" ? "" : k._batO.t.textContent; })()`), m = /(\d+) % (?:von der )?Sonne/.exec(t); proben.push([+h.toFixed(1), soll, m ? +m[1] : t]); } }
  check("Neo3 im Rückblick: Herkunft wie gerechnet", proben.length >= 3 && proben.every(([, a, b]) => typeof b === "number" && Math.abs(a - b) <= 5), proben); await bild("14-neo3-zurueck");
  await ev(`__karte()._rpExit(); 0`); await sleep(2800); const z3 = await ev(zurueck); check("Neo3: „Jetzt“ schließt den Rückblick, kein Fehler", z3.std === null && !z3.leiste && !fehler().length, [z3, fehler().slice(0, 2)]);
  // Füll-Modus: Die Leiste klappt auf und zu, die Zeichnung wird dabei nicht neu gebaut
  await neo3({ fill: true }); await sleep(1500);
  const bau = await ev(`(async () => { const k = __karte(), b = k._buildSvg, w = (ms) => new Promise((r) => setTimeout(r, ms)), hoch = () => k._rpRow.box.getBoundingClientRect().height; let n = 0; k._buildSvg = function () { n++; return b.call(this); };
    k._rpGo(Date.now()); await w(700); const auf = hoch(); k._rpExit(); await w(1500); delete k._buildSvg; return [k._card.classList.contains("fill"), auf > 30, n, k._rp, hoch()]; })()`);
  check("Neo3 im Füll-Modus: Leiste auf und zu ohne Neubau", bau.join() === "true,true,0,,0", bau);
  await groesse(390, 844); await neo3({ language: "en" }); check("Neo3 am Handy: nichts ragt seitlich hinaus", (await ev(ueber)).seite <= 0, await ev(ueber)); await bild("12-neo3-handy"); await groesse(1280, 950);
  // Prüfsprache auch im Rückblick: heute, die Nacht und gestern, samt Vorlesetexten
  const gespult = async (n) => { const a = await ev(`(async () => { const k = __karte(), o = [], z = (ms) => new Promise((r) => setTimeout(r, ms)); for (const h of [0.5, 5, 10, 15, 20, 23.8]) { k._rpGo(Date.now() - h * 36e5); await z(1100); o.push(...__texte(k), ...[...k.shadowRoot.querySelectorAll("[aria-label]")].map((e) => e.getAttribute("aria-label")), ...[...k.shadowRoot.querySelectorAll("title")].map((e) => e.textContent), ...[...k.shadowRoot.querySelectorAll("[title]")].map((e) => e.title)); } k._rpExit(); await z(2800); return o; })()`);
    const r = [...new Set(a)].map((x) => x.replace(/\u00ad/g, "").replace(/(?<=\d )kWh\b/g, "")).filter((x) => !/⟦/.test(x) && /[A-Za-zÄÖÜäöüß]{3,}/.test(x) && !/^(Titel|Test .*|Waschmaschine|Server|MPPT \d+|kWh|kWp|test_neo.*|sensor\..*)$/.test(x)); check(`${n}: kein unübersetzter Text im Rückblick`, a.length > 100 && !r.length, r.slice(0, 8).join(" | ") || `${a.length} Texte`); };
  await neo3({ language: "qps" }); await gespult("Neo3"); const r3 = [...new Set(await ev(`__texte(__karte())`))].map((x) => x.replace(/\u00ad/g, "").replace(/^[\d.,]+ kWh$/, "")).filter((x) => !/⟦/.test(x) && /[A-Za-zÄÖÜäöüß]{3,}/.test(x) && !/^(Titel|Test .*|Waschmaschine|Server|MPPT \d+|kWh|kWp|test_neo.*|sensor\..*)$/.test(x)); check("Neo3: kein unübersetzter Text", !r3.length, r3.slice(0, 8).join(" | "));
  // Nacht (Sonne gesetzt vor 2 Stunden, Aufgang in 10 Stunden), der Akku versorgt das Haus mit 800 W
  // Eigene Sonne: sun.sun überschreibt Home Assistant tagsüber mit der echten, und die Karte merkt sich deren Zeiten für den Tag
  const NACHT = { sun_entity: "sun.test_nacht" };
  const sonne = () => zustand(NACHT.sun_entity, "below_horizon", { friendly_name: "Sun", next_rising: new Date(Date.now() + 10 * 36e5).toISOString(), next_setting: new Date(Date.now() + 22 * 36e5).toISOString() });
  await setzen({ pv: 0, netz: 0, akku: 800, haus: 800, soc: 50 }); await sonne(); await neo3(NACHT); await sleep(2500);
  const n1 = await bis(`(() => { const k = __karte(), nt = k && k._nightNow(); if (!nt || !k._hist) return null; const s = k._nightSim(nt); return s ? { kind: s.kind, leer: s.empty ? (s.empty - Date.now()) / 36e5 : null, ende: s.end ?? null, k100: k._hist.k100, res: k._t.reserve ?? 5, text: __texte(k).filter((x) => /reicht|Netz/.test(x)) } : null; })()`, 20000);
  // Gegenrechnung in Minuten: bis zur vollen Stunde 800 W, danach der übliche Verbrauch (ab 18 Uhr 1,67 kW, sonst 0,5 kW)
  let inh = 50, min = 0; if (n1) for (const b = Date.now(), voll = 60 - new Date().getMinutes(); min < 600 && inh > n1.res; min++) inh -= ((min < voll ? 0.8 : new Date(b + min * 6e4).getHours() >= 18 ? 10 / 6 : 0.5) / 60 / n1.k100) * 100;
  check("Neo3 nachts: Ausblick wie gegengerechnet und als Text am Akku", !!n1 && n1.kind === "use" && (min < 600 ? n1.leer != null && Math.abs(n1.leer - min / 60) < 0.15 : n1.ende != null && Math.abs(n1.ende - inh) < 1.5) && n1.text.some((x) => /^reicht bis/.test(x)), { minuten: min, rest: +inh.toFixed(1), ...n1 }); await bild("13-neo3-nacht");
  await neo3({ ...NACHT, language: "qps" }); await sleep(2500);
  const r4 = (await ev(`(() => { const k = __karte(); return __texte(k).concat([...k.shadowRoot.querySelectorAll("[aria-label]")].map((e) => e.getAttribute("aria-label"))); })()`)).map((x) => x.replace(/\u00ad/g, "").replace(/^[\d.,]+ kWh$/, ""));
  const r5 = [...new Set(r4)].filter((x) => !/⟦/.test(x) && /[A-Za-zÄÖÜäöüß]{3,}/.test(x) && !/^(Titel|Test .*|Waschmaschine|Server|MPPT \d+|kWh|kWp|test_neo.*|sensor\..*)$/.test(x)); check("Neo3 nachts mit Herkunft: kein unübersetzter Text", r4.length > 20 && !r5.length, r5.slice(0, 8).join(" | ") || `${r4.length} Texte`);
  await gespult("Neo3 nachts"); check("Neo3 nachts: kein Fehler in der Konsole", !fehler().length, fehler().slice(0, 3).join(" | ")); await setzen({ pv: 4200, netz: -1000, akku: -1500, haus: 1700, soc: 55.5 });
  await ha.callWS({ type: "energy/save_prefs", energy_sources: vorher.energy_sources, device_consumption: vorher.device_consumption }); await sleep(3000);
}
// ---- 8) Formular ----
await dash("test-fluss", { views: [{ title: "Test", cards: [{ type: "custom:pv-energiefluss-card" }] }] }); await auf("test-fluss/0"); await bis(stand);
await ev(`(async () => { const H = await loadCardHelpers(); const e = await H.createCardElement({ type: "entities", entities: [] }); await e.constructor.getConfigElement(); await customElements.whenDefined("ha-form"); const K = customElements.get("pv-energiefluss-card"), ed = await K.getConfigElement(); window.__ed = ed; window.__cfg = null;
  ed.addEventListener("config-changed", (x) => { window.__cfg = x.detail.config; }); ed.setConfig({ type: "custom:pv-energiefluss-card" }); ed.hass = document.querySelector("home-assistant").hass;
  const b = document.createElement("div"); b.id = "edbox"; b.style.cssText = "position:fixed;z-index:99;inset:0;overflow:auto;background:var(--primary-background-color,#fafafa);padding:16px"; b.append(ed); document.querySelector("home-assistant").shadowRoot.append(b); })()`);
const felder = await bis(`(() => { const f = __ed._f; return f && f.shadowRoot && f.schema ? f.schema.map((x) => [x.title || x.name, (x.schema || []).length]) : null; })()`);
check("Formular: Auswahl der Ansicht und fünf Abschnitte", !!felder && felder.length === 6 && felder[0][1] === 0, felder);
const hilfe = await ev(`["grid_import", "soc", "auto"].map((n) => __ed._hilfe({ name: n }))`);
check("Formular: nennt, was gefunden wurde", /^Gefunden: /.test(hilfe[neuHA ? 1 : 0] || "") && /^Gefunden: /.test(hilfe[1] || ""), hilfe);
const tippen = (n, v) => ev(`(() => { const f = __ed._f; f.dispatchEvent(new CustomEvent("value-changed", { detail: { value: { ...f.data, ${J(n)}: ${J(v)} } } })); return JSON.parse(JSON.stringify(window.__cfg)); })()`);
const T = "custom:pv-energiefluss-card";
const soll = async (n, f, v, w) => { const r = await tippen(f, v); check(`Formular: ${n}`, J(r) === J({ type: T, ...w }), r); };
await soll("nur Geändertes wird geschrieben", "kwp_0", 9.9, { kwp: neuHA ? [9.9, 0] : 9.9 });
await soll("zurücksetzen räumt auf", "kwp_0", undefined, {});
await soll("Akku aus", "akku", false, { battery: false }); await soll("Akku an", "akku", true, {});
await soll("Neo3 wählen", "design", "neo3", { design: "neo3" }); await soll("Neo3 ohne Nachthimmel", "night_sky", false, { design: "neo3", night_sky: false });
check("Formular: vier Neuerungen von Neo3", (await ev(`__ed._f.schema[1].schema.map((x) => x.name)`)).join() === "battery_origin,night_sky,peak_icons,clear_labels"); await sleep(800); await bild("10-formular-neo3");
await soll("Nachthimmel wieder an", "night_sky", true, { design: "neo3" }); await soll("zurück auf Neo2", "design", "neo2", {});
await soll("Himmel aus", "sky", false, { sky: false }); await soll("Himmel an", "sky", true, {});
await soll("Netz von Hand", "grid_entity", "sensor.x", { grid: { entity: "sensor.x" } }); await soll("Netz wieder leer", "grid_entity", undefined, {});
await soll("weiteres Gerät", "devices", ["sensor.test_server_power"].slice(0, neuHA ? 0 : 1), neuHA ? {} : { consumers: ["auto", { entity: "sensor.test_server_power" }] }).catch(() => {});
if (neuHA) { await soll("Dauerläufer", "d1_steady", true, { consumers: ["auto", { entity: "sensor.test_server_power", auto_flow: false }] }); await soll("kein Dauerläufer", "d1_steady", false, {}); }
else await soll("Gerät wieder weg", "devices", [], {});
await ev(`(() => { for (const e of __alle("ha-expansion-panel", __ed._f.shadowRoot)) e.expanded = true; })()`); await sleep(1500);
// wirklich tippen: Das Feld von Home Assistant leert sich, wenn die getippte Zahl nicht in den Daten steht
await ev(`(() => { const i = __alle("input", __alle("ha-selector-number", __ed._f.shadowRoot)[0].shadowRoot)[0]; i.focus(); i.select(); })()`);
const getippt = []; for (const text of "0.8") { await send("Input.insertText", { text }); await sleep(200); getippt.push(await ev(`(() => { let a = document.activeElement; while (a && a.shadowRoot && a.shadowRoot.activeElement) a = a.shadowRoot.activeElement; return a ? a.value : null; })()`)); }
const kwp = await ev(`window.__cfg && window.__cfg.kwp`); check("Formular: 0.8 kWp getippt, 0.8 gespeichert", (Array.isArray(kwp) ? kwp[0] : kwp) === 0.8 && getippt[2] === "0.8", { getippt, kwp }); await tippen("kwp_0", undefined);
const leer = await ev(`(() => { const t = []; for (const s of __ed._schema(__ed._form())) for (const f of s.schema || [s]) if (f.name) t.push([f.name, __ed._label(f)]); return t.filter(([n, l]) => !l || /^ed\\./.test(l)); })()`);
check("Formular: jedes Feld hat einen Namen", !leer.length, leer); await bild("07-formular");
check("Formular: kein Fehler in der Konsole", !fehler().length, fehler().slice(0, 3).join(" | "));
// Formular des Dashboards: unten der Reiter, oben das bisherige
await ev(`(async () => { document.querySelector("home-assistant").shadowRoot.querySelector("#edbox").remove(); const S = customElements.get("ll-strategy-dashboard-byd-akku"), ed = await S.getConfigElement(); window.__ed = ed; window.__cfg = null; ed.addEventListener("config-changed", (x) => { window.__cfg = x.detail.config; });
  ed.setConfig({ type: "custom:byd-akku", title: "Mein Akku" }); ed.hass = document.querySelector("home-assistant").hass; const b = document.createElement("div"); b.id = "edbox"; b.style.cssText = "position:fixed;z-index:99;inset:0;overflow:auto;background:var(--primary-background-color,#fafafa);padding:16px"; b.append(ed); document.querySelector("home-assistant").shadowRoot.append(b); })()`);
await bis(`__ed._f && __ed._k && __ed._k.energiefluss.ed._f && __ed._o._f`);
const dform = async (wahl) => ev(`(() => { __ed._f.dispatchEvent(new CustomEvent("value-changed", { detail: { value: { energiefluss: ${J(wahl)} } } })); return JSON.parse(JSON.stringify(window.__cfg)); })()`);
check("Dashboard-Formular: ausschalten, damit öffnen, anzeigen", J([await dform("aus"), await dform("start"), await dform("an")]) === J([{ type: "custom:byd-akku", title: "Mein Akku", energiefluss: false }, { type: "custom:byd-akku", title: "Mein Akku", energiefluss: "start" }, { type: "custom:byd-akku", title: "Mein Akku" }]));
const dk = await ev(`(() => { const f = __ed._k.energiefluss.ed._f; f.dispatchEvent(new CustomEvent("value-changed", { detail: { value: { ...f.data, sky: false } } })); return JSON.parse(JSON.stringify(window.__cfg)); })()`);
check("Dashboard-Formular: Einstellungen der Karte", J(dk) === J({ type: "custom:byd-akku", title: "Mein Akku", energiefluss_karte: { sky: false } }), dk);
const dt = await ev(`(() => { const f = __ed._o._f; f.dispatchEvent(new CustomEvent("value-changed", { detail: { value: { ...f.data, title: "Neu" } } })); return JSON.parse(JSON.stringify(window.__cfg)); })()`);
check("Dashboard-Formular: das bisherige Formular schreibt weiter und behält den Rest", dt && dt.title === "Neu" && dt.energiefluss_karte && dt.energiefluss_karte.sky === false, dt);
// Reiter übernehmen (Z-138): zur Wahl stehen die Seiten mit einer Reiter-Karte
const sa = async (v) => ev(`(() => { const f = __ed._f; f.dispatchEvent(new CustomEvent("value-changed", { detail: { value: { ...f.data, same_as: ${J(v)} } } })); return { c: JSON.parse(JSON.stringify(window.__cfg)), felder: f.schema.map((x) => x.name), oben: __ed._o._f.schema.map((x) => x.name), karten: Object.values(__ed._k).filter((x) => !x.d.hidden).length, name: f.computeLabel(f.schema[0]), hilfe: f.computeHelper(f.schema[0]) }; })()`);
const sw = await bis(`(() => { const x = (__ed._f.schema || []).find((y) => y.name === "same_as"); return x ? x.selector.select.options : null; })()`);
check("Dashboard-Formular: „Reiter übernehmen von“ nennt die Seite", !!sw && sw[0].label === "nichts übernehmen" && sw.some((x) => x.value === "/test-quelle/solar" && / – Solar$/.test(x.label)), sw);
await ev(`__ed.setConfig({ type: "custom:byd-akku", title: "Mein Akku" })`); const s1 = await sa("/test-quelle/solar"); await sleep(500); await bild("08a-uebernehmen"); const s2 = await sa("-");
check("Dashboard-Formular: gewählt gilt nur noch die Übernahme", J(s1.c) === J({ type: "custom:byd-akku", title: "Mein Akku", same_as: "/test-quelle/solar" }) && J(s1.felder) === J(["same_as"]) && J(s1.oben) === J(["title", "default"]) && s1.karten === 0 && s1.name === "Reiter übernehmen von" && /bei jedem Öffnen neu/.test(s1.hilfe), s1);
check("Dashboard-Formular: „nichts übernehmen“ stellt alles zurück", J(s2.c) === J({ type: "custom:byd-akku", title: "Mein Akku" }) && s2.felder.length > 3 && s2.oben.length === 4 && s2.karten > 0, s2);
// oben bei „Beim Öffnen“: Energiefluss (Z-124). Wie im echten Dialog kommt jede Änderung als setConfig zurück; gewählt wird
// am Auswahlfeld selbst, damit auch das Ereignis aus dem Inneren von ha-form vorbeikommt
await ev(`(() => { __ed.addEventListener("config-changed", (x) => __ed.setConfig(JSON.parse(JSON.stringify(x.detail.config)))); __ed.setConfig({ type: "custom:byd-akku", title: "Mein Akku" }); })()`); await sleep(500);
const oben = async (was) => { await ev(`(() => { const e = __alle("ha-selector-select", __ed._o._f.shadowRoot)[0]; e.dispatchEvent(new CustomEvent("value-changed", { detail: { value: ${J(was)} }, bubbles: true, composed: true })); })()`); await sleep(300); };
const titel = async (t) => { await ev(`(() => { const e = __alle("ha-selector-text", __ed._o._f.shadowRoot)[0]; e.dispatchEvent(new CustomEvent("value-changed", { detail: { value: ${J(t)} }, bubbles: true, composed: true })); })()`); await sleep(300); };
const lage = () => ev(`(() => { const s = __ed._o._f.schema.find((x) => x.name === "default"), { type, ...c } = JSON.parse(JSON.stringify(window.__cfg)); return { c, wahl: s.selector.select.options.map((o) => o.value), oben: __ed._o._f.data.default || null, unten: __ed._f.data.energiefluss, hilfe: __ed._o._f.computeHelper(s) }; })()`);
await titel("A"); let g = await lage();
check("„Beim Öffnen“: Energiefluss steht zur Wahl, vor den anderen", g.wahl[0] === "energiefluss" && g.wahl.includes("akku") && g.wahl.length === new Set(g.wahl).size && J(g.c) === J({ title: "A" }) && /Danach merkt sich/.test(g.hilfe), g);
await oben("energiefluss"); g = await lage(); check("oben gewählt: gespeichert als energiefluss: start, unten steht es auch", J(g.c) === J({ title: "A", energiefluss: "start" }) && g.oben === "energiefluss" && g.unten === "start", g); await bild("08b-beim-oeffnen");
await titel("B"); g = await lage(); check("danach der Titel: die Wahl bleibt", J(g.c) === J({ title: "B", energiefluss: "start" }) && g.oben === "energiefluss", g);
await oben("heatmap"); g = await lage(); check("oben anderer Reiter: start ist weg", J(g.c) === J({ title: "B", card: { default: "heatmap" } }) && g.oben === "heatmap" && g.unten === "an", g);
await dform("start"); await sleep(300); g = await lage(); check("unten gewählt: oben steht es auch", g.c.energiefluss === "start" && g.oben === "energiefluss", g);
await titel("C"); g = await lage(); check("danach der Titel: beides bleibt", g.c.title === "C" && g.c.energiefluss === "start" && g.oben === "energiefluss", g);
await oben("akku"); g = await lage(); check("oben Akku: start ist weg", J(g.c) === J({ title: "C", card: { default: "akku" } }) && g.oben === "akku", g);
await oben("energiefluss"); await oben(undefined); g = await lage(); check("oben geleert: beides ist weg", J(g.c) === J({ title: "C" }) && !g.oben && g.unten === "an", g);
await oben("akku"); await dform("aus"); await sleep(300); g = await lage(); check("Reiter ausgeschaltet: oben nicht mehr zur Wahl", !g.wahl.includes("energiefluss") && g.c.energiefluss === false && g.oben === "akku", g);
await dform("an"); await sleep(300); await ev(`__ed.setConfig({ type: "custom:byd-akku", card: { tabs: [{ card: { type: "custom:akku-neo-card" } }] } })`); await sleep(300);
check("selbst festgelegte Reiter: oben nicht zur Wahl", !(await ev(`__ed._o._f.schema.find((x) => x.name === "default").selector.select.options.map((o) => o.value)`)).includes("energiefluss"));
await ev(`__ed.setConfig({ type: "custom:byd-akku", title: "Mein Akku", energiefluss_karte: { sky: false } })`);
await ev(`(() => { for (const d of __alle("details", __ed)) d.open = true; })()`); await sleep(1200); await bild("08-dashboard-formular");
check("am Ende kein Fehler in der Konsole", !fehler().length, fehler().slice(0, 3).join(" | "));
console.log(`${ok} bestanden, ${fail} fehlgeschlagen`);
await fetch(`http://127.0.0.1:${CPORT}/json/close/${page.id}`).catch(() => {});
ha.close(); process.exit(fail ? 1 : 0);
