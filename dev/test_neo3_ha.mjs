// Prüfung im Wegwerf-HA 2.0 (Z-137): die Ansicht „Neo 3“ so, wie ein neuer Nutzer sie bekommt – Auswahl „Neo 3 | Neu | Klassisch“
// im Dashboard „BYD Akku“, dieselben Zahlen, Fenster und Befehle wie in „Neu“.
//   sh dev/wegwerf_ha.sh <Ordner> start   (frischer Ordner; 2.0 richtet der Test selbst ein)
//   sh dev/chrome.sh start ; node dev/test_neo3_ha.mjs <Ordner> [<Ordner für Bilder>] [<Teile, mit Komma>] ; sh dev/chrome.sh stop
// Teile (ohne Angabe alle, die zum HA passen):
//   start    Auswahl, gemerkt nach dem Neuladen, „Klassisch“ und zurück, Handy mit ⇆
//   zahlen   Akku, Steuerung und Einstrahlung: „Neu“ und „Neo 3“ zeigen, was die erfundenen Sensoren sagen; die Automatiken stehen in
//            „Neo 3“ dort, wo sie nach 2.0 wirklich hingehören (auch in beobachten, aktiv und gast)
//   reiter   alle Reiter in allen drei Ansichten
//   formular „Dashboard bearbeiten“ mit dem Stift, speichern, weiter
//   eigen    eigenes Dashboard: reiter-neo-card und jede Karte von Neo 3 für sich
//   spaet    die Kartendatei kommt später als die Seite: „Neo 3“ steht trotzdem gleich in der Auswahl
//   fenster  Tippen auf Modul, BMS-Kopf und Zeilen der Steuerung; ✕, Esc, daneben und Zurück im Browser
//   tuerme   2 und 3 Türme
//   sprache  Englisch, Französisch, Slowenisch und Schwedisch (NEO3_SPRACHEN=en,cs … andere): kein deutsches Wort in Neo 3,
//            und die Texte stehen in der Sprache da, die Neo 3 hat – sonst auf Englisch
//   beobachten, aktiv   jede Taste in „Neu“ und in „Neo 3“ (dev/neo3_tasten.js), Befehle nur mitgeschrieben, 2.0 in dieser Stufe
//   gast     Nutzer ohne Adminrechte: dieselben Sperren wie in „Neu“
//   schalten wirklich schalten: Netzladen und Handbetrieb, Befehle am nachgebauten Wechselrichter
//   html     nur, wenn genannt (drückt rund 300 Tasten, danach steht die Anlage anders da): Jeder Name aus Home Assistant enthält HTML,
//            überall, wo Karten und Fenster ihn zeigen, bleibt er Text
//   html_texte, html_einheiten, html_auswahl   dasselbe mit Zuständen und Attributen aus Text, mit Einheiten, mit Stufen und Auswahllisten
//   html_karten   dasselbe mit den freien Texten aus der Kartenkonfiguration (Titel, Namen, Hinweise), jede Karte einzeln
//            (die Karte „PV-Statistik“ bis 0.8.5 fällt hier durch: Namen der Prognosen, gehört zu 1.x). Was nie zu sehen war, nennt er am Ende
//   ohne     nur mit OHNE_FM=1 (kein fronius_modbus): fremder Wechselrichter, keine Steuerung
// Alle Werte sind erfunden. Jeder Teil geht auch allein; der Aufbau läuft je HA nur einmal.
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CPORT = process.env.CHROME_PORT || "9350";
const [dir, bilder, wahl] = process.argv.slice(2);
if (!dir) { console.error("Ordner fehlt"); process.exit(2); }
const NEU = "byd_hvs_manager", REPO = path.resolve(path.dirname(fileURLToPath(import.meta.url)), ".."), FRONT = path.join(REPO, "custom_components", NEU, "frontend");
const J = JSON.stringify, sleep = (ms) => new Promise((r) => setTimeout(r, ms)), kurz = (x, n = 420) => (typeof x === "string" ? x : J(x) || "").slice(0, n);
let ok = 0, fail = 0; const rot = [];
const check = (n, c, i = "") => { if (c) ok++; else { fail++; rot.push(n); } console.log(`${c ? "✓" : "✗"} ${n}${i !== "" ? `  (${kurz(i, c ? 260 : 1200)})` : ""}`); return !!c; };
const info = (t) => console.log(`   ${t}`);

/* ---------- Home Assistant ---------- */
for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 180) process.exit(2); await sleep(1000); }
const ha = await haTest(dir), ws = (c) => ha.callWS(c);
for (let i = 0; i < 120 && (await ws({ type: "get_config" })).state !== "RUNNING"; i++) await sleep(1000);
const conf = await ws({ type: "get_config" }), ver = conf.version, neuHA = !ver.startsWith("2024"), tz = conf.time_zone;
const bisHA = async (f, ms = 30000, t = 500) => { const t0 = Date.now(); for (;;) { const v = await f(); if (v) return v; if (Date.now() - t0 > ms) return null; await sleep(t); } };
const svc = (domain, service, service_data = {}) => ws({ type: "call_service", domain, service, service_data });
const states = async () => Object.fromEntries((await ws({ type: "get_states" })).map((s) => [s.entity_id, s])), wert = async (id) => ((await states())[id] || {}).state;
const sensor = (id, state, attributes = {}) => ha.api(`/api/states/${id}`, { state: String(state), attributes });
const eintrag = async (d) => (await ws({ type: "config_entries/get", domain: d }))[0], geladen = (d) => bisHA(async () => ((await eintrag(d)) || {}).state === "loaded", 40000);
const mitFM = "sensor.nachbau_wr_schreiben" in (await states());
const karteDatei = path.join(FRONT, "pv-auswertung-neo3-card.js"), stand = () => { const t = fs.readFileSync(karteDatei, "utf8"); return `${(t.match(/N3_VERSION = "([\d.]+)"/) || [])[1]} ${crypto.createHash("sha256").update(t).digest("hex").slice(0, 10)}`; }, stand0 = stand();
console.log(`HA ${ver}, ${mitFM ? "mit" : "ohne"} fronius_modbus, Neo 3 ${stand0}`);

/* ---------- Erfundene Anlage ---------- */
const HVS = 32, zellen = (tief, spanne, stelle) => Array.from({ length: HVS }, (_, i) => (i === stelle ? tief : i === (stelle + 11) % HVS ? tief + spanne : tief + 1 + ((i * 7) % (spanne - 1)))); // tiefste Zelle an „stelle“, höchste elf weiter
const AKKU = { soc: 57, turm: 57.3, watt: 1240, soh: 98, tmin: 17, tmax: 22, module: { "1.1": zellen(3297, 6, 4), "1.2": zellen(3291, 14, 20) } };
const FM = { sm: "select.nachbau_wr_speicher_steuermodus", nl: "number.nachbau_wr_netz_ladeleistung", liste: "sensor.nachbau_wr_schreiben", res: "number.nachbau_wr_notstromreserve" };
const LEER = { stat_cost: null, entity_energy_price: null };
const einrichten = async (handler) => { // nur OK drücken, wie ein neuer Nutzer
  if (await eintrag(handler)) return "war da";
  let f = await ha.api("/api/config/config_entries/flow", { handler, show_advanced_options: false });
  for (let i = 0; i < 8 && f.type === "form"; i++) { const d = {}; for (const x of f.data_schema || []) if (x.default !== undefined) d[x.name] = x.default; f = await ha.api(`/api/config/config_entries/flow/${f.flow_id}`, d); }
  await geladen(handler); return f.type;
};
const akkuWerte = async (A) => {
  await svc("byd_hvs", "nachbau_setzen", { werte: { module_cell_count: HVS, soc: A.soc, turm_soc: A.turm }, zellen: A.module });
  await Promise.all([["power", A.watt, "W", "power"], ["battery_voltage", 211.2, "V", "voltage"], ["min_temperature", A.tmin, "°C", "temperature"], ["max_temperature", A.tmax, "°C", "temperature"], ["state_of_health", A.soh, "%"], ["charge_total", 1200, "kWh", "energy"], ["discharge_total", 1100, "kWh", "energy"]]
    .map(([k, v, unit_of_measurement, device_class]) => sensor(`sensor.byd_${k}`, v, { unit_of_measurement, ...(device_class ? { device_class } : {}) })));
  await sensor("sensor.byd_tower_1_balancing_status", "0000");
};
const dash = async (u, config) => {
  if (!(await ws({ type: "lovelace/dashboards/list" })).some((d) => d.url_path === u)) await ws({ type: "lovelace/dashboards/create", url_path: u, title: u, mode: "storage", require_admin: false, show_in_sidebar: true });
  await ws({ type: "lovelace/config/save", url_path: u, config });
};
const lies = (u) => ws({ type: "lovelace/config", url_path: u, force: true });
const HELFER = JSON.parse(fs.readFileSync(path.join(FRONT, "akku-steuerung-card.js"), "utf8").match(/const AKS_HELPERS = (\[.*?\]);\n/)[1]); // dieselben, die die Karte auf Knopfdruck anlegt
const STUFEN = HELFER.map(([id]) => id).filter((id) => id.startsWith("input_select.") && !id.endsWith("_modus"));
const STUFE0 = (id) => (/entlade_bremse|vollladen$/.test(id) ? 2 : /lade_grenze|einspeisen/.test(id) ? 0 : 1); // gemischt: zwei „Aktiv“, zwei „Aus“, der Rest beobachtet
const stufenHelfer = async (f) => { const S = await states(); for (const id of STUFEN) await svc("input_select", "select_option", { entity_id: id, option: S[id].attributes.options[f(id)] }); };

const statistik = async () => { // Langzeitstatistik: 430 Tage, die letzten 45 stündlich; „PV B“ bringt seit zehn Monaten ein Fünftel weniger
  const H = 36e5, jh = Math.floor(Date.now() / H) * H, std = (t) => +new Intl.DateTimeFormat("en-GB", { timeZone: tz, hour: "2-digit", hourCycle: "h23" }).format(t), fein = (t) => t >= jh - 45 * 24 * H, zeiten = [];
  for (let t = jh - 430 * 24 * H; t < jh; t += H) if (fein(t) || std(t) === 12) zeiten.push(t);
  const tag = (t) => std(t) >= 10 && std(t) < 14, sonne = (t) => (fein(t) ? (tag(t) ? 300 : 0) : 50), jahr = jh - 330 * 24 * H, proTag = (k) => (t) => (fein(t) ? (tag(t) ? k(t) / 4 : 0) : k(t));
  const Z = { dach_a: proTag(() => 6), dach_b: proTag((t) => (t < jahr ? 4 : 3.2)), netz_bezug: (t) => (fein(t) ? 0.24 : 5.76), netz_einspeisung: proTag(() => 5), akku_laden: proTag(() => 3), akku_entladen: (t) => (fein(t) ? (std(t) >= 18 ? 0.45 : 0) : 2.7), geraet_a: (t) => (fein(t) ? 0.06 : 1.44), geraet_b: (t) => (fein(t) ? 0.03 : 0.72) };
  const NAME = { dach_a: "PV A", dach_b: "PV B", netz_bezug: "Zähler 1", netz_einspeisung: "Zähler 2", akku_laden: "Zähler 3", akku_entladen: "Zähler 4", geraet_a: "Gerät A", geraet_b: "Gerät B" };
  await sensor("sensor.probe_einstrahlung", 120, { device_class: "irradiance", state_class: "measurement", unit_of_measurement: "W/m²", friendly_name: "Station 1" });
  for (const k of Object.keys(Z)) await sensor(`sensor.probe_${k}`, 100, { device_class: "energy", state_class: "total_increasing", unit_of_measurement: "kWh", friendly_name: NAME[k] });
  const sende = async (id, unit, rows, mean) => { for (let i = 0; i < rows.length; i += 1500) await ws({ type: "recorder/import_statistics", metadata: { has_mean: mean, has_sum: !mean, name: null, source: "recorder", statistic_id: id, unit_of_measurement: unit, ...(neuHA ? { mean_type: mean ? 1 : 0, unit_class: mean ? null : "energy" } : {}) }, stats: rows.slice(i, i + 1500) }); };
  await Promise.all([...Object.entries(Z).map(([k, g]) => { let s = 0; return sende(`sensor.probe_${k}`, "kWh", zeiten.map((t) => { s += g(t); return { start: new Date(t).toISOString(), state: s, sum: +s.toFixed(5) }; }), false); }),
    sende("sensor.probe_einstrahlung", "W/m²", zeiten.map((t) => ({ start: new Date(t).toISOString(), mean: sonne(t), min: sonne(t), max: sonne(t) })), true)]);
  const ids = [...Object.keys(Z).map((k) => `sensor.probe_${k}`), "sensor.probe_einstrahlung"], da = await bisHA(async () => Object.keys(await ws({ type: "recorder/statistics_during_period", start_time: new Date(jh - 5 * H).toISOString(), period: "hour", statistic_ids: ids, types: ["change", "mean"] })).length === ids.length, 90000, 1000);
  const netz = neuHA ? { type: "grid", stat_energy_from: "sensor.probe_netz_bezug", stat_energy_to: "sensor.probe_netz_einspeisung", stat_cost: null, entity_energy_price: null, number_energy_price: 0.3, stat_compensation: null, entity_energy_price_export: null, number_energy_price_export: null, cost_adjustment_day: 0 }
    : { type: "grid", flow_from: [{ stat_energy_from: "sensor.probe_netz_bezug", ...LEER, number_energy_price: 0.3 }], flow_to: [{ stat_energy_to: "sensor.probe_netz_einspeisung", stat_compensation: null, entity_energy_price: null, number_energy_price: null }], cost_adjustment_day: 0 };
  await ws({ type: "energy/save_prefs", energy_sources: [...["a", "b"].map((x) => ({ type: "solar", stat_energy_from: `sensor.probe_dach_${x}`, config_entry_solar_forecast: null })), netz, { type: "battery", stat_energy_from: "sensor.probe_akku_entladen", stat_energy_to: "sensor.probe_akku_laden" }],
    device_consumption: [{ stat_consumption: "sensor.probe_geraet_a", name: "Gerät A" }, { stat_consumption: "sensor.probe_geraet_b", name: "Gerät B" }] });
  return !!da;
};
/* Der Aufbau läuft je HA einmal; danach kann jeder Teil für sich gestartet werden */
const aufbau = async () => {
  if (await wert("sensor.probe_aufbau")) return;
  const t0 = Date.now();
  const alt = await eintrag("byd_hvs_logger"); if (alt && !alt.disabled_by) await ws({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
  check("byd_hvs (Nachbau) eingerichtet", /create_entry|war da/.test(await einrichten("byd_hvs")));
  const r = await einrichten(NEU); check("2.0 eingerichtet (nur mit OK)", /create_entry|war da/.test(r) && (await geladen(NEU)), r);
  await akkuWerte(AKKU);
  if (mitFM) {
    await svc("fronius_modbus", "nachbau_setzen", { soc: AKKU.turm }); check("fronius (Nachbau) eingerichtet", /create_entry|war da/.test(await einrichten("fronius")));
    await svc("fronius", "nachbau_setzen", { pv: 0, netz: 60, akku: AKKU.watt, haus: 1300, soc: AKKU.turm });
    for (const [id, , cfg] of HELFER) { const [dom, name] = id.split("."); await ws({ type: `${dom}/create`, ...cfg, name }); }
    await bisHA(async () => { const S = await states(); return HELFER.every(([id]) => S[id]); }, 15000);
    const zahl = (e, value) => svc("input_number", "set_value", { entity_id: `input_number.akku_${e}`, value }), zeit = (e, ms) => svc("input_datetime", "set_datetime", { entity_id: `input_datetime.akku_${e}`, timestamp: Math.round((Date.now() + ms) / 1000) }), TAG = 864e5;
    await zahl("ladeleistung", 3000); await zahl("ziel_ladestand", 80); await zahl("hochstdauer", 4); await zahl("vollladen_tage", 14); await zahl("reserve_start", 40); await zahl("reserve_untergrenze", 10);
    await zeit("zuletzt_voll", -TAG); await zeit("kalibrierhilfe_zuletzt", -3 * TAG); for (const e of ["steuerung_ende", "handbetrieb_bis", "halten_bis", "vollladen_aussetzen"]) await zeit(e, -2 * TAG);
    await stufenHelfer(STUFE0); { const S = await states(), da = HELFER.filter(([id]) => S[id]).length; check("Helfer der Akku-Steuerung angelegt", da === HELFER.length, `${da} von ${HELFER.length}`); }
  } else check("fremder Wechselrichter (Nachbau) eingerichtet", /create_entry|war da/.test(await einrichten("fremd_wr")));
  if (mitFM) check("Statistik und Energie-Dashboard da", await statistik());
  await dash("byd-akku", { strategy: { type: "custom:byd-akku" } }); // so legt „Dashboard hinzufügen → BYD Akku“ es an
  await sensor("sensor.probe_aufbau", "1"); info(`Aufbau in ${Math.round((Date.now() - t0) / 1000)} s`);
};

/* ---------- Browser: je Benutzer ein eigenes, leeres Profil ---------- */
const chrome = new WebSocket((await (await fetch(`http://127.0.0.1:${CPORT}/json/version`)).json()).webSocketDebuggerUrl);
await new Promise((r, n) => { chrome.addEventListener("open", r, { once: true }); chrome.addEventListener("error", n, { once: true }); });
let nr = 0; const offen = new Map(), seiten = new Map(), kontexte = [];
const cdp = (method, params = {}, sessionId, ms = 60000) => new Promise((r) => { const i = ++nr, z = setTimeout(() => { offen.delete(i); r({ error: { message: `keine Antwort: ${method}` } }); }, ms); offen.set(i, (m) => { clearTimeout(z); r(m); }); chrome.send(J({ id: i, method, params, ...(sessionId ? { sessionId } : {}) })); });
chrome.addEventListener("message", (e) => {
  const m = JSON.parse(e.data), S = seiten.get(m.sessionId);
  if (m.id && offen.has(m.id)) { offen.get(m.id)(m); offen.delete(m.id); }
  else if (S && m.method === "Runtime.exceptionThrown") S.konsole.push("Ausnahme: " + ((m.params.exceptionDetails.exception || {}).description || m.params.exceptionDetails.text).slice(0, 400));
  else if (S && m.method === "Runtime.consoleAPICalled") S.konsole.push(`${m.params.type}: ` + m.params.args.map((a) => a.value ?? a.description ?? "").join(" ").slice(0, 400));
});
const HILFE = `(() => { // läuft vor allem anderen auf jeder Seite
  window.__alle = (sel, r = document) => { const o = [...r.querySelectorAll(sel)]; for (const e of r.querySelectorAll("*")) if (e.shadowRoot) o.push(...window.__alle(sel, e.shadowRoot)); return o; };
  window.__da = (e) => { const r = e.getBoundingClientRect(); return e.isConnected && r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== "hidden"; };
  window.__k = (sel) => window.__alle(sel).find(window.__da) || null;
  /* sichtbarer Text; geschlossene Fenster zählen nicht */
  window.__text = (k, weg = "") => { if (typeof k === "string") k = window.__k(k); if (!k) return ""; const o = [], g = (x) => { for (const c of x.childNodes) { if (c.nodeType === 3) { if (c.data.trim()) o.push(c.data.trim()); } else if (c.nodeType === 1 && !/^(style|script|title)$/i.test(c.localName) && !c.hidden && !(c.localName === "dialog" && !c.open) && !(weg && c.matches(weg)) && getComputedStyle(c).display !== "none") { if (c.shadowRoot) g(c.shadowRoot); g(c); } } }; if (k.shadowRoot) g(k.shadowRoot); g(k); return o.join(" ").replace(/[\\u00a0\\u202f\\u2009]/g, " "); };
  window.__R = () => window.__k("reiter-neo-card,reiter-neo3-card");
  window.__reiter = (id) => { const R = window.__R(), i = R._config.tabs.findIndex((t) => t.id === id); if (i < 0) return false; R.shadowRoot.querySelectorAll(".bar button")[i].click(); return true; };
  window.__karte = () => { const R = window.__R(); return R ? [...R.shadowRoot.querySelectorAll(".body > *")].find(window.__da) || null : null; };
  /* Neo 3 wirklich gezeichnet, nicht auf die bisherige Karte zurückgefallen */
  window.__neo = (k) => !!(k && /-neo3-card$/.test(k.localName) && k._mot && k._gut && !k._weg && k.shadowRoot.querySelector(".in > .k,.in > .jetzt"));
  window.__fehlerkarten = () => [...window.__alle("hui-error-card,hui-warning,hui-error-entity-row").filter(window.__da).map((e) => "Fehlerkarte: " + (window.__text(e) || JSON.stringify(e._config || e.config || "")).slice(0, 200)), ...window.__alle(".body > .err").filter(window.__da).map((e) => e.textContent.slice(0, 200)), ...window.__alle(".msg.alt").filter(window.__da).map((e) => "Rückfall: " + e.textContent)];
  /* Text aus der Karte, die gerade da ist (nur ihr eigener Schatten) */
  window.__glatt = (t) => String(t == null ? "" : t).replace(/[\\u00a0\\u202f\\u2009]/g, " ").replace(/\\s+/g, " ").trim();
  window.__t = (q) => { const e = __karte().shadowRoot.querySelector(q); return e ? __glatt(e.textContent) : null; };
  window.__ts = (q) => [...__karte().shadowRoot.querySelectorAll(q)].map((e) => __glatt(e.textContent));
  /* offene, wirklich sichtbare Fenster: [Klasse, Text]; UNSICHTBAR = offen, aber nicht zu sehen (sperrt dann die Seite) */
  window.__fenster = () => __alle("dialog").filter((d) => d.open).map((d) => [d.className + (__da(d) ? "" : " UNSICHTBAR"), __text(d)]);
  /* liegt das ✕ des obersten Fensters wirklich obenauf? Ein Fenster kann zu sehen sein und trotzdem nichts annehmen (pointer-events: none) */
  window.__xfrei = () => { const d = window.__alle("dialog").filter((x) => x.open).at(-1), e = d && d.querySelector(".x,.dx,.adx"); if (!e) return "kein ✕"; const r = e.getBoundingClientRect(), X = r.left + r.width / 2, Y = r.top + r.height / 2; let o = document.elementFromPoint(X, Y); while (o && o.shadowRoot) { const n = o.shadowRoot.elementFromPoint(X, Y); if (!n || n === o) break; o = n; } let q = o; while (q && q !== e) q = q.parentNode || q.host; return q === e ? "" : "✕ verdeckt von " + (o ? o.localName : "nichts"); };
  window.__breit = () => document.documentElement.scrollWidth - innerWidth;
})();`;
/* Meldungen, die beim Verlassen einer Seite von Home Assistant selbst kommen, zählen nicht */
const HARMLOS = /websocket|favicon|Failed to load resource|ResizeObserver|ERR_|Connection lost|Lost connection|Service worker|AbortError/i;
const oeffne = async (refresh_token) => {
  const { browserContextId } = (await cdp("Target.createBrowserContext")).result; kontexte.push(browserContextId);
  const { targetId } = (await cdp("Target.createTarget", { url: "about:blank", browserContextId, newWindow: true, width: 1280, height: 950 })).result, { sessionId } = (await cdp("Target.attachToTarget", { targetId, flatten: true })).result;
  const S = { konsole: [], maus: "maus" }; seiten.set(sessionId, S); const send = (m, p, ms) => cdp(m, p, sessionId, ms);
  S.send = send;
  S.ev = async (x, ms) => { const r = await send("Runtime.evaluate", { expression: x, awaitPromise: true, returnByValue: true, userGesture: true }, ms); if (r.error) throw new Error(`${r.error.message} – ${x.slice(0, 160)}`); if (r.result.exceptionDetails) throw new Error(((r.result.exceptionDetails.exception || {}).description || r.result.exceptionDetails.text) + ` – ${x.slice(0, 160)}`); return r.result.result.value; };
  S.bis = async (x, ms = 30000, t = 200) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { try { const v = await S.ev(x, 20000); if (v) return v; } catch { /* lädt noch */ } await sleep(t); } return null; };
  S.groesse = async (w, h = w < 600 ? 844 : 950) => { S.maus = w < 600 ? "finger" : "maus"; await send("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 2, mobile: w < 600 }); await send("Emulation.setTouchEmulationEnabled", { enabled: w < 600, maxTouchPoints: 5 }); };
  S.bild = async (name) => { if (!bilder) return; fs.mkdirSync(bilder, { recursive: true }); const r = await send("Page.captureScreenshot", { format: "png" }); if (r.result) fs.writeFileSync(path.join(bilder, `neo3-${name}-${ver}.png`), Buffer.from(r.result.data, "base64")); };
  /* tippen wie ein Mensch: Ausdruck → Element, in die Mitte holen, prüfen, dass nichts darüber liegt, drücken */
  S.tipp = async (x) => {
    const p = await S.ev(`(async () => { const e = ${x}; if (!e) return { nein: "fehlt" }; e.scrollIntoView({ block: "center", inline: "center", behavior: "instant" }); await new Promise((r) => requestAnimationFrame(() => setTimeout(r, 60))); const r = e.getBoundingClientRect(); if (!r.width || !r.height) return { nein: "nicht zu sehen" }; const X = r.left + r.width / 2, Y = r.top + r.height / 2; let o = document.elementFromPoint(X, Y); while (o && o.shadowRoot) { const n = o.shadowRoot.elementFromPoint(X, Y); if (!n || n === o) break; o = n; } let q = o; while (q && q !== e) q = q.parentNode || q.host; return { X, Y, nein: q === e ? "" : "verdeckt von " + (o ? o.localName + "." + (o.getAttribute("class") || "") : "nichts") }; })()`);
    if (p.nein) throw new Error(`Tippen geht nicht: ${p.nein} – ${x.slice(0, 160)}`);
    if (S.maus === "finger") { await send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x: p.X, y: p.Y }] }); await send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] }); }
    else for (const type of ["mouseMoved", "mousePressed", "mouseReleased"]) await send("Input.dispatchMouseEvent", { type, x: p.X, y: p.Y, button: type === "mouseMoved" ? "none" : "left", clickCount: type === "mouseMoved" ? 0 : 1 });
    await sleep(120);
  };
  S.punkt = async (x, y) => { if (S.maus === "finger") { await send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x, y }] }); await send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] }); } else for (const type of ["mousePressed", "mouseReleased"]) await send("Input.dispatchMouseEvent", { type, x, y, button: "left", clickCount: 1 }); await sleep(150); };
  S.taste = async (key) => { const c = { Escape: 27, Enter: 13, ArrowDown: 40, ArrowUp: 38 }[key]; for (const type of ["keyDown", "keyUp"]) await send("Input.dispatchKeyEvent", { type, key, code: key, windowsVirtualKeyCode: c, ...(key === "Enter" && type === "keyDown" ? { text: "\r" } : {}) }); await sleep(150); };
  S.fehler = () => [...new Set(S.konsole.filter((z) => (/^(Ausnahme|error)/.test(z) || /neo3/i.test(z.replace(/PV-AUSWERTUNG NEO 3/, ""))) && (/neo3-card\]|Neo 3:/.test(z) || !HARMLOS.test(z))))]; // was Neo 3 selbst meldet, gilt nie als harmlos
  S.auf = async (u, da = "__R()") => { await send("Page.navigate", { url: `${URL0}/${u}` }); await sleep(150); await S.bis(`document.readyState === "complete" && location.pathname.startsWith("/${u.split(/[/#?]/)[0]}") && !!(${da}) && !document.querySelector("#ha-launch-screen")`, 40000); };
  S.neuLaden = async () => { await S.ev("window.__alteSeite = 1"); await send("Page.reload"); await S.bis(`!window.__alteSeite && !!__R() && !document.querySelector("#ha-launch-screen")`, 40000); };
  /* Reiter öffnen und warten, bis seine Karte fertig ist */
  S.reiter = async (id, ms = 25000) => { if (!(await S.ev(`__reiter(${J(id)})`))) return null; return S.bis(`(() => { const k = __karte(); if (!k) return 0; if (/-neo3-card$/.test(k.localName) && !k._weg && !__neo(k)) return 0; return __text(k).length > 15 ? k.localName : 0; })()`, ms); };
  S.ansicht = async (name) => { await S.tipp(`__R().shadowRoot.querySelector('.wahl [data-v="${{ neo3: "neo3", neu: "neu", klassisch: "alt" }[name]}"]')`); await sleep(250); };
  for (const d of ["Page", "Runtime"]) await send(`${d}.enable`); await send("Page.bringToFront"); await send("Emulation.setFocusEmulationEnabled", { enabled: true }); await S.groesse(1280);
  await send("Page.addScriptToEvaluateOnNewDocument", { source: `if (location.origin === ${J(URL0)}) { try { localStorage.setItem("hassTokens", ${J(J({ access_token: "", token_type: "Bearer", expires_in: 1800, expires: 0, hassUrl: URL0, clientId: URL0 + "/", refresh_token }))}); } catch (e) {} } ${HILFE}` });
  return S;
};
let admin; const seite = async () => (admin = admin || (await oeffne(JSON.parse(fs.readFileSync(path.join(dir, "testzugang.json"))).refresh_token)));
const NEO = { akku: "akku-neo3-card", steuerung: "akku-steuerung-neo3-card", einstrahlung: "pv-einstrahlung-neo3-card" }, BISHER = { akku: "akku-neo-card", steuerung: "akku-steuerung-neo-card", einstrahlung: "pv-ertrag-card" };
const GEDRUECKT = `[...__R().shadowRoot.querySelectorAll(".wahl [aria-pressed=true]")].map((b) => b.textContent).join()`, MERK = `localStorage.getItem("pv-auswertung-ansicht")`;
const TEILE = {};

/* ================= 1, 3, 4, 5: Auswahl ================= */
TEILE.start = async () => {
  const S = await oeffne(JSON.parse(fs.readFileSync(path.join(dir, "testzugang.json"))).refresh_token), R = "__R().shadowRoot", karte = () => S.ev("(__karte() || {}).localName");
  await S.auf("byd-akku"); await S.bis("!!__karte() && __text(__karte()).length > 60"); await sleep(1500);
  const namen = await S.ev(`[...${R}.querySelectorAll(".wahl button")].filter(__da).map((b) => b.textContent)`);
  check("frisches Gerät: Auswahl zeigt „Neo 3 | Neu | Klassisch“", J(namen) === J(["Neo 3", "Neu", "Klassisch"]), namen);
  check("frisches Gerät: öffnet mit „Neu“ auf dem Reiter „Akku“, nichts gemerkt", (await S.ev(GEDRUECKT)) === "Neu" && (await karte()) === BISHER.akku && (await S.ev(MERK)) === null && (await S.ev("__R()._config.tabs[__R()._sel].id")) === "akku", [await S.ev(GEDRUECKT), await karte(), await S.ev(MERK)]);
  await S.bild("01-neu"); await S.ansicht("neo3");
  check("„Neo 3“ angetippt: Akku zeigt Neo 3", !!(await S.bis("__neo(__karte())")) && (await karte()) === NEO.akku && (await S.ev(GEDRUECKT)) === "Neo 3", [await karte(), await S.ev(GEDRUECKT)]); await sleep(1200); await S.bild("02-neo3-akku");
  await S.neuLaden();
  check("neu geladen: „Neo 3“ ist gemerkt", !!(await S.bis("__neo(__karte())")) && (await S.ev(GEDRUECKT)) === "Neo 3" && (await S.ev(MERK)) === "neo3", await S.ev(MERK));
  await S.ev("(window.__erst = __karte()) && 1"); await S.ansicht("klassisch");
  const kl = await S.bis(`__k("akku-zellen-card") && __text("akku-zellen-card").length > 60 && !__k("akku-neo3-card") && !__k("akku-neo-card")`); check("„Klassisch“ zeigt die alten Karten", !!kl && (await S.ev(GEDRUECKT)) === "Klassisch", await karte()); await S.bild("03-klassisch");
  await S.ansicht("neo3"); check("zurück zu „Neo 3“: dieselbe Karte wie vorher, nicht neu gebaut", !!(await S.bis("__neo(__karte())")) && (await S.ev("window.__erst === __karte()")));
  await S.ansicht("neu"); check("weiter zu „Neu“: bisherige Karte, gemerkt", !!(await S.bis(`__k("akku-neo-card") && !__k("akku-neo3-card")`)) && (await S.ev(MERK)) === "neu", await S.ev(MERK));
  await S.ansicht("klassisch"); await S.neuLaden(); check("neu geladen: auch „Klassisch“ ist gemerkt", !!(await S.bis(`!!__k("akku-zellen-card")`)) && (await S.ev(GEDRUECKT)) === "Klassisch"); await S.ansicht("neu");
  // schnell hintereinander: der letzte Tipp gilt
  await S.ev(`(() => { for (const v of ["neo3", "alt", "neu", "neo3", "alt", "neo3"]) ${R}.querySelector('.wahl [data-v="' + v + '"]').click(); })()`);
  check("schnell umgeschaltet: der letzte Tipp gilt", !!(await S.bis("__neo(__karte())")) && (await S.ev(GEDRUECKT)) === "Neo 3" && (await S.ev(`${R}.querySelectorAll(".body > :not([hidden])").length`)) === 1); await S.ansicht("neu");
  // Handy: nur ⇆, dahinter die drei Namen
  await S.groesse(390); await sleep(900); const SW = `${R}.querySelector(".wahl .sw")`, MENUE = `${R}.querySelector("dialog.n3w[open]")`, menue = () => S.ev(`(() => { const d = ${MENUE}; return d ? [...d.querySelectorAll("button")].map((b) => (b.getAttribute("aria-checked") === "true" ? "*" : "") + b.textContent) : null; })()`);
  const sicht = await S.ev(`[...${R}.querySelectorAll(".wahl button")].filter(__da).map((b) => b.className)`), aria = await S.ev(`["aria-haspopup", "aria-expanded", "aria-label"].map((a) => ${SW}.getAttribute(a))`);
  check("Handy: nur ⇆ sichtbar, für Vorleseprogramme als Menü benannt", J(sicht) === J(["sw"]) && aria[0] === "menu" && aria[1] === "false" && /Neu/.test(aria[2]), { sicht, aria });
  await S.tipp(SW); check("Handy: ⇆ öffnet die drei Namen, „Neu“ markiert", J(await menue()) === J(["Neo 3", "*Neu", "Klassisch"]) && (await S.ev(`${SW}.getAttribute("aria-expanded")`)) === "true", await menue());
  const lage = await S.ev(`(() => { const r = ${MENUE}.getBoundingClientRect(); return [r.left >= 0, r.right <= innerWidth, r.top >= 0, r.bottom <= innerHeight]; })()`); check("Handy: die Auswahl liegt ganz im Bild", lage.every(Boolean), lage); await S.bild("04-handy-auswahl");
  await S.punkt(60, 780); check("Handy: Tipp daneben schließt nur", !(await menue()) && (await S.ev(MERK)) === "neu" && (await S.ev(`${SW}.getAttribute("aria-expanded")`)) === "false", await S.ev(MERK));
  await S.tipp(SW); await S.taste("Escape"); check("Handy: Esc schließt nur", !(await menue()) && (await S.ev(MERK)) === "neu");
  await S.tipp(SW); await S.tipp(`${MENUE}.querySelector('[data-n3="neo3"]')`); check("Handy: „Neo 3“ gewählt", !!(await S.bis("__neo(__karte())")) && !(await menue()) && (await S.ev(MERK)) === "neo3", await S.ev(MERK));
  await S.tipp(SW); check("Handy: danach ist „Neo 3“ markiert", J(await menue()) === J(["*Neo 3", "Neu", "Klassisch"]), await menue()); await S.taste("ArrowDown"); await S.taste("Enter"); check("Tastatur: Pfeil und Enter wählen „Neu“", !!(await S.bis(`!!__k("akku-neo-card")`)) && (await S.ev(MERK)) === "neu", await S.ev(MERK));
  await S.tipp(SW); await S.tipp(`${MENUE}.querySelector('[data-n3="neo3"]')`); await S.bis("__neo(__karte())");
  for (const id of Object.keys(NEO)) { const k = await S.reiter(id); await sleep(1200); check(`Handy: „${id}“ in Neo 3 ragt nicht seitlich hinaus`, k === NEO[id] && (await S.ev("__breit()")) <= 0, [k, await S.ev("__breit()")]); await S.bild(`05-handy-${id}`); }
  check("Auswahl: Konsole ohne Fehler", !S.fehler().length, S.fehler().slice(0, 3).join(" | "));
};

/* ================= 2: dieselben Zahlen ================= */
const de = (x, n = 0) => x.toLocaleString("de-AT", { minimumFractionDigits: n, maximumFractionDigits: n }), hoch = (z) => z.indexOf(Math.max(...z)), tief = (z) => z.indexOf(Math.min(...z)), spanne = (z) => Math.max(...z) - Math.min(...z);
const ZWEI = { soc: 34, turm: 34.6, watt: -2900, soh: 96, tmin: 11, tmax: 15, module: { "1.1": zellen(3352, 23, 28), "1.2": zellen(3361, 9, 9) } };
const LIES = {
  akku: { neu: `({ soc: (__t(".nhead .nbig") || "").replace(/ ?%$/, " %"), watt: __t(".nhead .nsub"), delta: __ts(".mod[data-mod] .mf span:first-child"), temp: (__text(__karte()).match(/Temperatur (\\S+) °C/) || [])[1], soh: (__text(__karte()).match(/Gesundheit (\\d+) %/) || [])[1] })`,
    neo3: `({ soc: (__t("[data-z=soc]") || "") + " %", watt: __t(".zu"), delta: __ts(".mo [data-z^=d]"), temp: (__text(__karte()).match(/(\\S+) °C/) || [])[1], soh: (__text(__karte()).match(/Gesundheit (\\d+) %/) || [])[1] })` },
  steuerung: { neu: `({ satz: __t(".pnow h2"), besitzer: [...__karte().shadowRoot.querySelectorAll(".pown > *")].map((e) => ["span", "b", "small"].map((q) => __glatt(e.querySelector(q).textContent))), stufen: Object.fromEntries([...__karte().shadowRoot.querySelectorAll(".pr[data-fn]")].filter((r) => r.querySelector(".psw")).map((r) => [r.dataset.fn, { true: "on", mixed: "obs", false: "off" }[r.querySelector(".psw").getAttribute("aria-checked")]])), zeilen: Object.fromEntries([...__karte().shadowRoot.querySelectorAll(".pr[data-fn]")].map((r) => [r.dataset.fn, __glatt(r.querySelector(".prn span").textContent)])) })`,
    neo3: `({ satz: __t(".jetzt h2"), besitzer: [...__karte().shadowRoot.querySelectorAll(".ow > *")].map((e) => ["small", "b", "span"].map((q) => __glatt(e.querySelector(q).textContent))), stufen: Object.fromEntries([...__karte().shadowRoot.querySelectorAll(".auto .it[data-w]")].filter((r) => r.closest(".gr")).map((r) => [r.dataset.w, ["on", "rem", "obs", "off", "unk"].find((k) => r.classList.contains(k))])), zeilen: Object.fromEntries([...__karte().shadowRoot.querySelectorAll(".auto .it[data-w]")].map((r) => [r.dataset.w, __glatt(r.textContent)])), helfer: Object.fromEntries([...__karte().shadowRoot.querySelectorAll(".auto .it[data-w]")].map((r) => [r.dataset.w, __karte()._mot._fnStage(r.dataset.w).id])), kopf: __ts(".auto .gr h4") })` },
  // „Neu“ aus den Tabellen: je Fläche die Abweichungen der Monate mit Vorjahr und der Schnitt der hellen Tage
  einstrahlung: { neu: `(() => { const [M, D] = [".mon", ".day"].map((q) => [...__karte().shadowRoot.querySelectorAll(q + " table tbody tr")].map((r) => ({ dim: r.classList.contains("dim"), z: [...r.children].map((e) => __glatt(e.textContent)) }))), hell = D.filter((r) => !r.dim); return { flaechen: [0, 1].map((i) => ({ monate: M.map((r) => r.z[4 + 3 * i]).filter((x) => x && x !== "–").reverse(), tage: hell.length, prozent: Math.round(hell.reduce((a, r) => a + parseFloat(r.z[4 + 3 * i]), 0) / hell.length) })), gestern: D[0].z[1] }; })()`,
    neo3: `(() => ({ flaechen: [...__karte().shadowRoot.querySelectorAll(".fla[data-i]")].map((f) => { const t = __glatt(f.querySelector(".tx").textContent).match(/An (\\d+) hellen Tagen im Schnitt (\\d+) % vom Soll/) || []; return { monate: [...f.querySelectorAll("em[data-m]")].map((e) => __glatt(e.textContent)), tage: +t[1], prozent: +t[2] }; }), gestern: __t("[data-z=gestern]") }))()` },
};
/* Soll je Automatik in „Neo 3“: Es zählt, was wirklich geschieht. Stufe des Helfers und das, was 2.0 meldet („wirksam“), das Kleinere gilt; ist 2.0 aus, tut sie nichts.
   Welche Funktion von 2.0 zu welcher Automatik gehört, steht in der Karte „Akku-Steuerung“ (AKS_AUTO_BP, AKS_AUTO_NEED). */
const AKS = fs.readFileSync(path.join(FRONT, "akku-steuerung-card.js"), "utf8"), [AUTO_BP, AUTO_NEED] = ["AKS_AUTO_BP", "AKS_AUTO_NEED"].map((n) => new Function(`return ${new RegExp(`const ${n} = (\\{[\\s\\S]*?\\});`).exec(AKS)[1]}`)());
const sollGruppen = async (S, helfer) => { const w = (await S.ev(WIRKSAM)) || {}, st = await states(), hoch = { aus: 0, beobachten: 1, aktiv: 2 };
  // „Nur erinnern“ (Vollladen, Z-234): Die Meldung kommt nur, wenn 2.0 „Aktiv“ ist; beobachtet 2.0, wird sie nur aufgeschrieben
  return Object.fromEntries(Object.entries(helfer).map(([k, id]) => { const h = Math.min(...[AUTO_BP[k], ...(AUTO_NEED[k] || [])].map((b) => hoch[w[b]] ?? 0)); return [k, st[id].state === "Nur erinnern" ? ["off", "obs", "rem"][h] : ["off", "obs", "on"][Math.min(st[id].attributes.options.indexOf(st[id].state), h)]]; })); };
const gleich = (a, b) => J(Object.entries(a).sort()) === J(Object.entries(b).sort());
/* 2.0 und die Helfer stehen verschieden: stimmt die Gruppe, stimmt die Überschrift? */
const gruppen = async (S, name) => { await S.ansicht("neo3"); await S.reiter("steuerung"); let b, soll; for (let i = 0; i < 25; i++) { b = await S.ev(LIES.steuerung.neo3); soll = await sollGruppen(S, b.helfer); if (gleich(b.stufen, soll) && !/^Aktiv /.test(b.kopf[0])) break; await sleep(600); } // „Aktiv 12“ steht dort, solange die Antwort von 2.0 noch fehlt
  const n = Object.values(soll).filter((x) => x === "on").length; check(`${name}: jede Automatik steht dort, wo sie nach 2.0 hingehört`, Object.keys(soll).length >= 10 && gleich(b.stufen, soll), gleich(b.stufen, soll) ? b.kopf : { ist: b.stufen, soll });
  check(`${name}: Überschrift „Greift ein ${n}“`, b.kopf[0] === `Greift ein ${n}`, b.kopf); await S.bild(`12-gruppen-${name.replace(/\W+/g, "_")}`); return b; };
TEILE.zahlen = async () => {
  const S = await seite(); await S.auf("byd-akku"); await sleep(1500); const ruhtFalsch = [];
  const lauf = async (name, A, wie) => {
    const L = { neu: {}, neo3: {} }, soll = { soc: `${de(A.turm, 1)} %`, watt: `${A.watt > 0 ? "Entlädt" : "Lädt"} mit ${de(Math.abs(A.watt) / 1000, 1)} kW`, delta: Object.values(A.module).map((z) => `Δ ${spanne(z)} mV`), temp: `${A.tmin}–${A.tmax}`, soh: String(A.soh) };
    for (const a of wie) { await S.ansicht(a); for (const id of Object.keys(LIES)) { const k = await S.reiter(id); if (k !== (a === "neu" ? BISHER : NEO)[id]) { check(`${name}: „${id}“ in ${a} da`, false, k); return; } await sleep(1300); L[a][id] = await S.ev(LIES[id][a]); if (id === "akku" && a === "neo3") { L.reicht = await S.ev(`__ts(".antw .an")[1]`); L.balken = await S.ev(`[...__karte().shadowRoot.querySelectorAll(".mo")].map((m) => { const h = [...m.querySelectorAll(".pl .b")].map((b) => parseFloat(b.style.height)); return [h.length, h.indexOf(Math.min(...h)), h.indexOf(Math.max(...h))]; })`); } if (a === "neo3") await S.bild(`10-${name.replace(/\W+/g, "_")}-${id}`); } }
    check(`${name}: Akku zeigt in „Neu“ die erfundenen Werte`, J(L.neu.akku) === J(soll), { ist: L.neu.akku, soll }); check(`${name}: Akku zeigt in „Neo 3“ dieselben (Ladestand, Leistung, Spreizung je Modul, Temperatur, Gesundheit)`, J(L.neo3.akku) === J(soll), { ist: L.neo3.akku, soll });
    const bs = Object.values(A.module).map((z) => [HVS, tief(z), hoch(z)]); check(`${name}: Zellbalken: tiefste und höchste Zelle an der richtigen Stelle`, J(L.balken) === J(bs), { ist: L.balken, soll: bs });
    if (/ruht/i.test(L.reicht || "")) ruhtFalsch.push(`${name}: „${L.neo3.akku.watt}“ und daneben „${L.reicht}“`);
    const a = L.neu.steuerung, b = L.neo3.steuerung, S1 = await states(), wahr = Object.fromEntries(Object.keys(a.stufen).map((k) => [k, a.stufen[k]]));
    check(`${name}: Steuerung: derselbe Satz oben`, !!a.satz && a.satz === b.satz, [a.satz, b.satz]); check(`${name}: Steuerung: dieselben vier Kästchen (Modus, Reserve, Ladeleistung, Ziel am Zähler)`, a.besitzer.length >= 3 && J(a.besitzer) === J(b.besitzer), a.besitzer.length && J(a.besitzer) === J(b.besitzer) ? b.besitzer : { neu: a.besitzer, neo3: b.besitzer });
    const zaehl = (o) => ["on", "obs", "off"].map((k) => Object.values(o).filter((x) => x === k).length), hel = STUFEN.map((id) => S1[id].attributes.options.indexOf(S1[id].state)), ausHA = [2, 1, 0].map((n) => hel.filter((x) => x === n).length);
    check(`${name}: Steuerung: „Neu“ zeigt so viele Stufen, wie in HA eingestellt sind`, Object.keys(wahr).length >= 10 && J(zaehl(wahr)) === J(ausHA), { stufen: wahr, ausHA });
    const soll2 = await sollGruppen(S, b.helfer); check(`${name}: Steuerung: „Neo 3“ sortiert nach dem, was wirklich geschieht (2.0 ist hier aus)`, Object.keys(b.stufen).sort().join() === Object.keys(wahr).sort().join() && gleich(b.stufen, soll2) && b.kopf[0] === `Greift ein ${Object.values(soll2).filter((x) => x === "on").length}`, { ist: b.stufen, soll: soll2, kopf: b.kopf });
    const ohne = Object.entries(b.zeilen).filter(([k]) => a.zeilen[k] && !b.zeilen[k].includes(a.zeilen[k]) && !["Aus", "aus"].includes(a.zeilen[k])).map(([k]) => [k, a.zeilen[k], b.zeilen[k]]); info(`Zustandszeilen, die in Neo 3 anders lauten als in „Neu“: ${ohne.length ? J(ohne).slice(0, 600) : "keine"}`);
    const e = L.neu.einstrahlung, n = L.neo3.einstrahlung; check(`${name}: Einstrahlung: dieselben Prozente je Dachfläche und derselbe Wert für gestern`, e.flaechen[0].tage > 0 && e.flaechen[0].monate.length > 0 && J(e) === J(n), J(e) === J(n) ? n : { neu: e, neo3: n });
    check(`${name}: Einstrahlung: erste Fläche 100 %, zweite 80 % vom Soll, dieser Monat ±0 % und −20 %`, n.flaechen[0].prozent === 100 && n.flaechen[1].prozent === 80 && n.flaechen[0].monate.at(-1) === "±0 %" && n.flaechen[1].monate.at(-1) === "−20 %", n.flaechen); L.S = S; return L;
  };
  const licht = (w) => sensor("sensor.probe_einstrahlung", w, { device_class: "irradiance", state_class: "measurement", unit_of_measurement: "W/m²", friendly_name: "Station 1" });
  await akkuWerte(AKKU); await svc("fronius_modbus", "nachbau_setzen", { soc: AKKU.turm }); await stufenHelfer(STUFE0); await licht(120); await sleep(1500);
  const L1 = await lauf("entlädt", AKKU, ["neu", "neo3"]); if (L1) check("Einstrahlung: „Licht jetzt“ ist der Wert des Sensors", (await S.ev(`__t("[data-z=licht]")`)) === "120 W/m²", await S.ev(`__t("[data-z=licht]")`));
  // jetzt ändern sich die Werte, während „Neo 3“ offen ist: ohne Neuladen
  await S.reiter("akku"); await akkuWerte(ZWEI); await svc("fronius_modbus", "nachbau_setzen", { soc: ZWEI.turm }); await svc("select", "select_option", { entity_id: FM.sm, option: "charge_from_grid" }); await svc("number", "set_value", { entity_id: FM.nl, value: 2900 }); await svc("input_select", "select_option", { entity_id: "input_select.akku_modus", option: "Laden aus Netz" }); await svc("input_datetime", "set_datetime", { entity_id: "input_datetime.akku_steuerung_ende", timestamp: Math.round(Date.now() / 1000) + 7200 }); await stufenHelfer((id) => 2 - STUFE0(id)); await licht(640);
  check("Werte ändern sich: „Neo 3“ zieht ohne Neuladen nach", !!(await S.bis(`__t("[data-z=soc]") === ${J(de(ZWEI.turm, 1))} && /^Lädt mit/.test(__t(".zu"))`, 20000)), await S.ev(LIES.akku.neo3));
  const L2 = await lauf("lädt aus dem Netz", ZWEI, ["neo3", "neu"]); if (L2) { check("… und die Steuerung sagt, dass aus dem Netz geladen wird", /Netz/.test(L2.neo3.steuerung.satz) && L2.neo3.steuerung.satz !== L1.neo3.steuerung.satz, L2.neo3.steuerung.satz); check("… „Licht jetzt“ auch", (await S.ansicht("neo3"), await S.reiter("einstrahlung"), await S.bis(`__t("[data-z=licht]") === "640 W/m²"`, 8000)), await S.ev(`__t("[data-z=licht]")`)); }
  check("Akku: „Reicht“ widerspricht der Leistung nicht (sagt nicht „ruht“, während er lädt oder entlädt)", !ruhtFalsch.length, ruhtFalsch);
  // wie zu Beginn
  await svc("input_select", "select_option", { entity_id: "input_select.akku_modus", option: "Automatik" }); await svc("select", "select_option", { entity_id: FM.sm, option: "auto" }); await svc("number", "set_value", { entity_id: FM.nl, value: 0 }); await svc("input_datetime", "set_datetime", { entity_id: "input_datetime.akku_steuerung_ende", timestamp: Math.round(Date.now() / 1000) - 172800 }); await stufenHelfer(STUFE0); await akkuWerte(AKKU); await svc("fronius_modbus", "nachbau_setzen", { soc: AKKU.turm }); await licht(120);
  check("Zahlen: Konsole ohne Fehler", !S.fehler().length, S.fehler().slice(0, 3).join(" | "));
};

/* ================= 6: alle Reiter in allen drei Ansichten ================= */
TEILE.reiter = async () => {
  const S = await seite(); await S.auf("byd-akku"); await sleep(1500); const alle = await S.ev("__R()._config.tabs.map((t) => t.id)"), typen = {};
  check("neun Reiter da (alles, wofür es Daten gibt)", J(alle) === J(["energiefluss", "statistik", "heatmap", "vorschau", "akku", "steuerung", "verbraucher", "grundlast", "einstrahlung"]), alle);
  for (const a of ["neo3", "neu", "klassisch"]) { await S.ansicht(a); const schlecht = []; typen[a] = {};
    for (const id of alle) { const k = await S.reiter(id); await sleep(700); const f = await S.ev("__fehlerkarten()"), b = await S.ev("__breit()"); typen[a][id] = k; if (!k || f.length || b > 0) schlecht.push({ id, k, f, b }); }
    check(`${a}: alle ${alle.length} Reiter zeigen etwas, keine Fehlerkarte, nichts ragt hinaus`, !schlecht.length, schlecht.length ? schlecht : Object.values(typen[a]).join(" ")); }
  const andere = alle.filter((id) => !NEO[id]); check("„Neo 3“ ersetzt genau Akku, Steuerung und Einstrahlung", alle.every((id) => (NEO[id] ? typen.neo3[id] === NEO[id] && typen.neu[id] === BISHER[id] : typen.neo3[id] === typen.neu[id])), andere.map((id) => typen.neo3[id]));
  await S.ansicht("neo3"); for (const id of [...alle, ...alle]) await S.ev(`__reiter(${J(id)})`); check("schnell durch alle Reiter: der letzte steht da, nur einer sichtbar", !!(await S.bis(`__neo(__karte()) && __karte().localName === "pv-einstrahlung-neo3-card" && [...__R().shadowRoot.querySelectorAll(".body > *")].filter(__da).length === 1`)));
  check("Reiter: Konsole ohne Fehler", !S.fehler().length, S.fehler().slice(0, 4).join(" | "));
};

/* ================= 6b: Namen mit HTML bleiben Text (häufige Beanstandung bei der Aufnahme in den Marketplace) ================= */
const HTML = `"'><img src=x onerror=window.__x++>`;
/* Hilfen für die Teile „html…“. Was Home Assistant über die Verbindung schickt, bekommt je nach Art an Namen, Texte, Einheiten oder Stufen ein Bild, das
   beim Einsetzen als HTML ein Skript startet. „karten“ ändert nichts daran: Dort steht es in der Kartenkonfiguration */
const HTML_HILFE = (art) => `(() => { window.__x = 0; const ART = ${J(art)}, HTML = ${J(HTML)}, FELD = new Set(["friendly_name", "name", "name_by_user", "title", "model", "manufacturer", "message"]);
  const dran = (t) => (t && !t.includes("<img src=x") ? t + HTML : t), wort = (t) => typeof t === "string" && /[a-zäöüß%€]/i.test(t) && !/^(unknown|unavailable|on|off|[a-z_]+\\.[a-z0-9_]+|\\d{4}-\\d\\d-\\d\\d.*|[{[].*)$/i.test(t);
  const FEST = new Set(["device_class", "state_class", "unit_of_measurement", "icon", "entity_picture", "options", "mode", "editable", "restored", "attribution", "last_triggered", "id", "friendly_name", "event_type"]);
  const zustand = (id, s, a, set) => { if (ART === "texte" && /^(sensor|text|input_text|weather|update|event)\\./.test(id)) { if (wort(s)) set(dran(s)); for (const k of Object.keys(a || {})) if (!FEST.has(k) && wort(a[k])) a[k] = dran(a[k]); }
    if (ART === "einheiten" && a && a.unit_of_measurement) a.unit_of_measurement = dran(a.unit_of_measurement);
    if (ART === "auswahl" && /^(input_)?select\\./.test(id)) { if (wort(s)) set(dran(s)); if (a && Array.isArray(a.options)) a.options = a.options.map(dran); } };
  const mit = (o) => { if (Array.isArray(o)) o.forEach(mit); else if (o && typeof o === "object") {
    if (ART !== "namen") { if (o.entity_id && "state" in o) zustand(String(o.entity_id), o.state, o.attributes, (v) => (o.state = v));
      for (const [id, x] of Object.entries(o)) if (/^[a-z_]+\\.[a-z0-9_]+$/.test(id) && x && typeof x === "object") { const y = x["+"] || x; if ("s" in y || "a" in y) zustand(id, y.s, typeof y.a === "object" ? y.a : null, (v) => (y.s = v)); }
      if (ART === "einheiten") for (const k of ["statistics_unit_of_measurement", "display_unit_of_measurement"]) if (typeof o[k] === "string") o[k] = dran(o[k]); }
    for (const k of Object.keys(o)) { if (typeof o[k] === "string") { if (ART === "namen" && FELD.has(k)) o[k] = dran(o[k]); } else mit(o[k]); } } return o; };
  const d = Object.getOwnPropertyDescriptor(MessageEvent.prototype, "data"), fertig = new WeakMap();
  if (ART !== "karten") Object.defineProperty(MessageEvent.prototype, "data", { ...d, get() { const v = d.get.call(this); if (typeof v !== "string" || !(this.target instanceof WebSocket) || v.startsWith('{"type":"auth')) return v; if (!fertig.has(this)) { let n = v; try { n = JSON.stringify(mit(JSON.parse(v))); } catch (e) { /* kein JSON */ } fertig.set(this, n); } return fertig.get(this); } });
  if (ART === "karten") { // Hauptprognose für heute und morgen, wie Forecast.Solar sie über die Energie-Einstellungen liefert
    const frage = new Set(), an = (o) => (Array.isArray(o) ? o.forEach(an) : o && o.type === "energy/solar_forecast" && frage.add(o.id)), S0 = WebSocket.prototype.send; WebSocket.prototype.send = function (t) { try { an(JSON.parse(t)); } catch (e) { /* kein JSON */ } return S0.call(this, t); };
    const t0 = new Date(); t0.setHours(0, 0, 0, 0); const wh = Object.fromEntries(Array.from({ length: 48 }, (_, h) => [new Date(+t0 + h * 36e5).toISOString(), h % 24 > 7 && h % 24 < 17 ? 1500 : 0]));
    const rein = (o) => { if (Array.isArray(o)) o.forEach(rein); else if (o && typeof o === "object") { if (frage.has(o.id) && o.type === "result") { o.success = true; delete o.error; o.result = { probe: { wh_hours: wh } }; } const Q = o.result && o.result.energy_sources; if (Array.isArray(Q)) { const q = Q.find((x) => x.type === "solar"); if (q) q.config_entry_solar_forecast = ["probe"]; } } return o; };
    Object.defineProperty(MessageEvent.prototype, "data", { ...d, get() { const v = d.get.call(this); if (typeof v !== "string" || !(this.target instanceof WebSocket) || v.startsWith('{"type":"auth')) return v; if (!fertig.has(this)) { let n = v; try { n = JSON.stringify(rein(JSON.parse(v))); } catch (e) { /* kein JSON */ } fertig.set(this, n); } return fertig.get(this); } });
  }
  window.__boese = () => window.__alle('img[src="x"]').map((e) => { const h = e.getRootNode().host, p = e.parentElement; return (h ? h.localName : "Seite") + " " + (p ? [...(p.closest("[class]:not(span)") || p).classList].join(".") + " " + p.localName + ": " + p.textContent.trim().slice(0, 60) : ""); });
  window.__druck = (k = window.__karte()) => window.__alle("button,summary,[role=button],[data-w],[data-m]", k.shadowRoot).filter((e) => window.__da(e) && !e.disabled); })();`;
/* Gegenprobe: Setzt eine Karte so einen Text ungeschützt ein, muss der Test das sehen */
const gegenprobe = async (S, wert, wo) => { const p = await S.ev(`(async () => { const n = ${wert}, d = document.createElement("div"); d.innerHTML = "<b title='" + n + "'>" + n + "</b>"; (${wo}).append(d); await new Promise((r) => setTimeout(r, 800)); const o = [window.__x, __boese().length]; d.remove(); window.__x = 0; return [...o, __boese().length]; })()`); check("Gegenprobe: ein ungeschützt eingesetzter Text fällt auf", p[0] > 0 && p[1] > 0 && p[2] === 0, p); };
const html = async (art) => {
  const S = await oeffne(JSON.parse(fs.readFileSync(path.join(dir, "testzugang.json"))).refresh_token); await S.send("Page.addScriptToEvaluateOnNewDocument", { source: HTML_HILFE(art) });
  await S.auf("byd-akku"); await sleep(1500); const alle = await S.ev("__R()._config.tabs.map((t) => t.id)"), schlecht = [], gesehen = {}; let tasten = 0;
  const Q = "document.querySelector('home-assistant').hass.states"; await gegenprobe(S, { namen: `${Q}["sun.sun"].attributes.friendly_name`, texte: `Object.values(${Q}).find((s) => s.entity_id.startsWith("sensor.") && s.state.includes("<img")).state`, einheiten: `${Q}["sensor.byd_power"].attributes.unit_of_measurement`, auswahl: `${Q}["input_select.akku_modus"].state` }[art], "__karte().shadowRoot");
  const pruefe = async (wo) => { const f = await S.ev("[window.__x, __boese()]"); if (f[0] || f[1].length) { schlecht.push(`${wo}: ${f[0]}× ausgeführt, ${[...new Set(f[1])].slice(0, 3).join(" · ")}`); await S.auf("byd-akku"); await sleep(1200); return false; } return true; };
  for (const a of ["neo3", "neu", "klassisch"]) for (const id of alle) {
    const da = async () => { await S.ansicht(a); const k = await S.reiter(id); await sleep(700); return k; };
    const k = await da(); if (!k) { schlecht.push(`${a}/${id}: nichts zu sehen`); continue; }
    if (await S.ev(`/<img src=x/.test(__text(__karte()))`)) gesehen[k] = (gesehen[k] || 0) + 1;
    if (!(await pruefe(`${a}/${id}`))) await da();
    const n = Math.min(60, await S.ev("__druck().length"));  // Wegwerf-HA mit Nachbau: hier darf jede Taste gedrückt werden
    for (let i = 0; i < n; i++) {
      const was = await S.ev(`(() => { const b = __karte() && __druck()[${i}]; if (!b) return null; const t = (b.className + " " + b.textContent).replace(/\\s+/g, " ").trim().slice(0, 50); b.click(); return t; })()`).catch(() => null);
      if (was === null) continue; tasten++; await sleep(140);
      if (!(await S.bis("!!window.__boese && !!__karte()", 8000))) { await S.auf("byd-akku"); await sleep(1200); await da(); continue; }
      if (await S.ev(`__alle("dialog").some((d) => d.open && /<img src=x/.test(__text(d)))`)) gesehen[`${k} (Fenster)`] = (gesehen[`${k} (Fenster)`] || 0) + 1;
      if (!(await pruefe(`${a}/${id} nach „${was}“`))) { await da(); continue; }
      await S.taste("Escape"); await S.ev(`(__alle("dialog").forEach((d) => d.open && d.close()), 1)`);
    }
  }
  const NAME = { namen: "Namen", texte: "Zustände und Attribute aus Text", einheiten: "Einheiten", auswahl: "Stufen und Auswahllisten" }[art], wo = Object.keys(gesehen).map((x) => x.replace("-card", ""));
  check(`${NAME} mit HTML bleiben in allen Karten und Fenstern Text`, !schlecht.length, schlecht.length ? schlecht.slice(0, 12) : `${tasten} Tasten gedrückt`);
  if (art === "namen") check("… und sie kamen in den Karten auch an", wo.length >= 5, wo.join(" ")); else info(`als Text zu sehen in: ${wo.join(" ") || "keiner Karte"}`);
};
TEILE.html = () => html("namen"); TEILE.html_texte = () => html("texte"); TEILE.html_einheiten = () => html("einheiten"); TEILE.html_auswahl = () => html("auswahl");
/* Freie Texte aus der Kartenkonfiguration: jede Karte einzeln, jedes Feld mit eigener Marke („·Feld·“), damit auffällt, welches nie zu sehen war */
TEILE.html_karten = async () => {
  const S = await oeffne(JSON.parse(fs.readFileSync(path.join(dir, "testzugang.json"))).refresh_token); await S.send("Page.addScriptToEvaluateOnNewDocument", { source: HTML_HILFE("karten") });
  await S.auf("byd-akku"); await sleep(1500); const B = await S.ev("JSON.parse(JSON.stringify(Object.fromEntries(__R()._config.tabs.map((t) => [t.id, t.card]))))"), x = (f) => `·${f}·${HTML}`;
  // Vergleichsprognose für heute und morgen, wie Open-Meteo sie als Sensor liefert; dazu ein Sensor mit Warntext
  const tag0 = new Date(); tag0.setHours(0, 0, 0, 0); const PG = ["sensor.probe_prognose_1", "sensor.probe_prognose_2"];
  for (const [i, id] of PG.entries()) await sensor(id, 12, { unit_of_measurement: "kWh", watts: Object.fromEntries(Array.from({ length: 24 }, (_, h) => [new Date(+tag0 + i * 864e5 + h * 36e5).toISOString(), h > 7 && h < 17 ? 1800 : 0])) });
  await sensor("sensor.probe_warnung", "x", { warnung: x("Warnung") });
  const PV = "sensor.probe_leistung"; await sensor(PV, 900, { unit_of_measurement: "W", device_class: "power", state_class: "measurement" });
  const st = { title: x("Titel"), default_view: "tag", forecast_name: x("Prognose"), forecast_compare: { entities: PG, name: x("Vergleich") } }, hm = { title: x("Titel"), string_names: [x("String1"), x("String2")], inverter_names: [x("WR1"), x("WR2")] }, vo = { title: x("Titel"), string_names: [x("String1"), x("String2")], forecast_name: x("Prognose"), compare: { entities: PG, name: x("Vergleich") } };
  const er = { title: x("Titel"), radiation: "sensor.probe_einstrahlung", radiation_name: x("Licht"), radiation_alt: { entity: "sensor.probe_einstrahlung", name: x("Licht2") }, planes: ["a", "b"].map((k) => ({ stat: `sensor.probe_dach_${k}`, name: x(`Dach${k}`), kwp: 5, hint: x(`Hinweis${k}`) })), notes: [x("Notiz")], check: "sensor.probe_warnung" }, ti = { title: x("Titel") };
  const hs = { title: x("Titel"), strings: ["a", "b"].map((k) => ({ statistic: `sensor.probe_dach_${k}`, name: x(`String${k}`), inverter: x(`WR${k}`), note: x(`Notiz${k}`), kwp: 5 })) }, weg = { ...er, radiation: "sensor.probe_ohne_licht", radiation_alt: undefined, check: undefined, planes: er.planes.map((q, i) => ({ ...q, stat: `sensor.probe_ohne_${i}` })) };
  // „heute“: Der Tag mit Prognose zeigt Legende, Kennzahlen und den Text am Zeiger
  const KARTEN = [["pv-statistik-card", B.statistik, { ...st, forecast_compare: undefined }], ["pv-statistik-card", B.statistik, st], ["pv-statistik-neo-card", B.statistik, st], ["mppt-heatmap-card", B.heatmap, hs], ["mppt-heatmap-neo-card", B.heatmap, hs], ["pv-ertrag-card", B.einstrahlung, weg], ["pv-einstrahlung-neo3-card", { ...B.einstrahlung, engine: "pv-ertrag-card" }, weg], ["mppt-heatmap-card", B.heatmap, hm], ["mppt-heatmap-neo-card", B.heatmap, hm], ["sonnen-vorschau-card", B.vorschau, vo], ["sonnen-vorschau-neo-card", B.vorschau, vo],
    ["akku-zellen-card", B.akku, ti], ["akku-neo-card", B.akku, ti], ["akku-neo3-card", B.akku, ti], ["akku-steuerung-card", B.steuerung, ti], ["akku-steuerung-neo-card", B.steuerung, ti], ["akku-steuerung-neo3-card", B.steuerung, ti], ["akku-bilanz-card", {}, ti],
    ["pv-energiefluss-card", B.energiefluss, { title: x("Titel"), names: { pv: x("Sonne"), home: x("Haus"), grid: x("Netz"), battery: x("Akku"), ev: x("Auto") }, battery: { ...((B.energiefluss || {}).battery || {}), name: x("Speicher") }, strings: [{ name: x("String1"), entity: PV }, { name: x("String2"), entity: PV }], ev: { name: x("Wagen"), entity: PV }, consumers: [{ name: x("Boiler"), entity: PV, off_text: x("Ruhe") }, { name: x("Pumpe"), entity: PV }] }],
    ["haus-verbraucher-card", B.verbraucher, { title: x("Titel"), extra: [{ stat: "sensor.probe_geraet_a", name: x("Boiler"), group: x("Gruppe") }, { stat: "sensor.probe_geraet_b", name: x("Pumpe"), part_of: x("Boiler") }] }], ["haus-grundlast-card", B.grundlast, { title: x("Titel"), consumers: [{ entity: "sensor.probe_leistung", name: x("Boiler") }, { entity: "sensor.probe_geraet_a", name: x("Pumpe") }] }],
    ["pv-ertrag-card", B.einstrahlung, er], ["pv-einstrahlung-neo3-card", { ...B.einstrahlung, engine: "pv-ertrag-card" }, er], ["reiter-card", {}, { back: { name: x("Zurueck"), path: "/byd-akku" }, tabs: [{ id: "a", name: x("Reiter1"), icon: "mdi:sun", card: { type: "markdown", content: "a" } }, { id: "b", name: x("Reiter2"), card: { type: `gibtesnicht-${HTML}` } }] }],
    ["reiter-neo-card", {}, { title: x("Titel"), tabs: [{ id: "a", name: x("Reiter1"), icon: "mdi:sun", card: { type: "custom:akku-neo-card" } }, { id: "b", name: x("Reiter2"), card: { type: "custom:pv-statistik-neo-card", ...st } }] }], ["daten-import-card", {}, ti]];
  await dash("byd-html", { views: KARTEN.map(([typ, b, t], i) => ({ title: `K${i}`, path: `k${i}`, cards: [{ ...b, ...t, type: `custom:${typ}` }] })) }); const schlecht = new Set(), nie = [], leer = []; let tasten = 0;
  await S.auf("byd-akku"); await sleep(1200); await gegenprobe(S, J(x("Probe")), "document.body");
  for (const [i, [typ, , t]] of KARTEN.entries()) {
    const auf = async () => { await S.auf(`byd-html/k${i}`, `__k("${typ}")`); await S.bis(`__text("${typ}").length > 15`, 15000); await sleep(1300); }; await auf();
    if (!(await S.ev(`__text("${typ}").length > 15`))) { leer.push(`${typ}: ${(await S.ev("__fehlerkarten()")).join(" ")}`); continue; }
    const marken = [...new Set(J(t).match(/·[^·"]+·/g) || [])], da = new Set(), schau = async () => { const T = await S.ev(`__text("${typ}") + __alle("dialog").filter((d) => d.open).map((d) => __text(d)).join(" ")`); for (const m of marken) if (T.includes(m)) da.add(m); };
    const pruefe = async (wo) => { await schau(); const f = await S.ev("[window.__x, __boese()]"); if (!f[0] && !f[1].length) return true; for (const y of f[1].length ? f[1] : [`ausgeführt${wo}`]) schlecht.add(`${typ}: ${y}`); await S.ev("(window.__x = 0, 1)"); return false; };
    await pruefe(""); const n = Math.min(40, await S.ev(`__druck(__k("${typ}")).length`));
    for (let j = 0; j < n; j++) {
      const was = await S.ev(`(() => { const b = __k("${typ}") && __druck(__k("${typ}"))[${j}]; if (!b) return null; const t = (b.className + " " + b.textContent).replace(/\\s+/g, " ").trim().slice(0, 40); b.click(); return t; })()`).catch(() => null);
      if (was === null) continue; tasten++; await sleep(160); if (!(await S.bis(`!!window.__boese && !!__k("${typ}")`, 5000))) { await auf(); continue; }
      await pruefe(` nach „${was}“`); await S.taste("Escape"); await S.ev(`(__alle("dialog").forEach((d) => d.open && d.close()), 1)`);
    }
    // Zeiger über die Diagramme: der Text am Zeiger
    await auf(); for (const q of [0.3, 0.45, 0.6, 0.8]) { const P = await S.ev(`__alle("svg,canvas", __k("${typ}").shadowRoot).filter((e) => __da(e) && e.getBoundingClientRect().width > 200).slice(0, 3).map((e) => { e.scrollIntoView({ block: "center" }); const r = e.getBoundingClientRect(); return [r.left + r.width * ${q}, r.top + r.height / 2]; }).slice(-1)`); for (const [X, Y] of P) await S.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: X, y: Y, button: "none" }); await sleep(150); await pruefe(" am Zeiger"); }
    const f = marken.filter((m) => !da.has(m)); if (f.length) nie.push(`${typ.replace("-card", "")}: ${f.join(" ")}`);
  }
  check("jede Karte zeigt sich mit diesen Einstellungen", !leer.length, leer); check("Texte mit HTML aus der Kartenkonfiguration bleiben in jeder Karte Text", !schlecht.size, schlecht.size ? [...schlecht] : `${KARTEN.length} Karten, ${tasten} Tasten gedrückt`); info(`nie zu sehen, also nicht geprüft: ${nie.join(" | ") || "nichts"}`);
};

/* ================= 7: Formular „Dashboard bearbeiten“ ================= */
TEILE.formular = async () => {
  await dash("byd-formular", { strategy: { type: "custom:byd-akku" } }); const S = await seite(); await S.auf("byd-formular"); await sleep(1500); await S.ansicht("neo3"); await S.bis("__neo(__karte())");
  const DLG = `__alle("dialog-dashboard-strategy-editor,hui-dialog-dashboard-strategy-editor")[0]`, STIFT = `__alle("ha-icon-button,ha-button", __k("hui-root").shadowRoot).find((x) => __da(x) && [x.label, x.getAttribute("aria-label"), x.title, x.textContent].some((t) => /^Dashboard bearbeiten$/.test(String(t || "").trim())))`;
  await S.tipp(STIFT); const ed = await S.bis(`(() => { const e = __alle("fbm-dashboard-editor").find((x) => x.isConnected && x._f && x._o && x._o._f); if (!e) return 0; window.__ed = e; return { oben: e._o._f.schema.map((x) => x.name), unten: e._f.schema.map((x) => x.name) }; })()`, 25000);
  if (!check("Stift „Dashboard bearbeiten“ öffnet das Formular", !!ed && ["energiefluss", "verbraucher", "grundlast", "einstrahlung"].every((x) => ed.unten.includes(x)), ed || (await S.ev("__fenster()")))) return; await sleep(900); await S.bild("20-formular");
  const feld = (f, v) => S.ev(`(() => { const F = ${f}; F.dispatchEvent(new CustomEvent("value-changed", { detail: { value: { ...F.data, ...${J(v)} } }, bubbles: true, composed: true })); return 1; })()`);
  await feld("__ed._o._f", { soc_decimals: 0 }); await sleep(500); await feld("__ed._f", { grundlast: "aus" }); await sleep(600);
  await S.tipp(`__alle("ha-button,mwc-button", ${DLG}.shadowRoot).find((x) => __da(x) && /^Speichern$/.test((x.textContent || x.label || "").trim()))`);
  const c = await bisHA(async () => { const x = await lies("byd-formular"); return x.strategy && x.strategy.grundlast === false ? x : null; }, 15000); check("Formular gespeichert", !!c && c.strategy.type === "custom:byd-akku" && c.strategy.akku.soc_decimals === 0, c || (await lies("byd-formular")));
  // HA 2024.11 meldet dieses Fenster zweimal als geschlossen und geht dann manchmal zweimal zurück, in jeder Ansicht: wieder hin, wie ein Nutzer es täte
  await sleep(2500); if (!(await S.ev(`location.pathname.startsWith("/byd-formular")`))) { info("Home Assistant ist nach dem Speichern eine Seite zu weit zurückgegangen: " + (await S.ev("location.pathname"))); await S.auf("byd-formular"); }
  const nach = async (wo) => { await S.bis("!!__R() && !!__karte()"); const k = await S.reiter("akku"); await sleep(900); check(`${wo}: „Neo 3“ ist noch gewählt, Reiter „Grundlast“ weg, Ladestand ohne Kommastelle`, k === NEO.akku && !(await S.ev(`__R()._config.tabs.some((t) => t.id === "grundlast")`)) && (await S.ev(`__t("[data-z=soc]")`)) === "57", [k, await S.ev(`__t("[data-z=soc]")`), await S.ev("__R()._config.tabs.map((t) => t.id).join()"), await S.ev("location.pathname + location.hash + ' ' + JSON.stringify(history.state)")]); check(`${wo}: kein Fenster offen, keine Fehlerkarte`, !(await S.ev("__fenster()")).length && !(await S.ev("__fehlerkarten()")).length, [await S.ev("__fenster().map((x) => x[0])"), await S.ev("__fehlerkarten()")]); };
  await nach("nach dem Speichern"); await S.neuLaden(); await nach("nach dem Neuladen"); for (const id of ["steuerung", "einstrahlung"]) { const k = await S.reiter(id); check(`nach dem Speichern: „${id}“ geht`, k === NEO[id], k); }
  await S.ansicht("neu"); check("nach dem Speichern: „Neu“ geht, auch dort ohne Kommastelle", (await S.reiter("akku")) === BISHER.akku && (await S.ev(LIES.akku.neu)).soc === "57 %", await S.ev(LIES.akku.neu));
  check("Formular: Konsole ohne Fehler", !S.fehler().length, S.fehler().slice(0, 3).join(" | "));
};

/* ================= 8: eigenes Dashboard ================= */
TEILE.eigen = async () => {
  const S = await seite(), ansicht = (title, cards, mehr = {}) => ({ title, path: title, cards, ...mehr });
  // was „Karte hinzufügen“ einträgt, dazu der Reiter „Einstrahlung“
  await S.auf("byd-akku"); await S.bis("!!(window.customCards || []).length"); const V = await S.ev(`(() => { const h = document.querySelector("home-assistant").hass, v = (t) => customElements.get(t).getStubConfig(h); return { reiter: v("reiter-neo-card"), akku: v("akku-neo-card"), steuerung: v("akku-steuerung-card") }; })()`), { compact, ...st } = V.steuerung;
  const tabs = [...V.reiter.tabs, { id: "einstrahlung", card: { type: "custom:pv-ertrag-card" } }], leistung = { discharge_entity: "sensor.solarnet_power_battery_discharge", charge_entity: "sensor.solarnet_power_battery_charge" };
  await dash("eigenes-dash", { views: [ansicht("reiter", [{ ...V.reiter, tabs, type: "custom:reiter-neo-card" }], { type: "panel" }), ansicht("drei", [{ ...V.reiter, tabs, type: "custom:reiter-neo3-card" }], { type: "panel" }), ansicht("sonne", [{ type: "custom:pv-einstrahlung-neo3-card" }]), ansicht("akku", [{ type: "custom:akku-neo3-card" }]), ansicht("steuerung", [{ ...st, type: "custom:akku-steuerung-neo3-card" }]),
    ansicht("alle", [{ type: "custom:pv-einstrahlung-neo3-card" }, { ...V.akku, type: "custom:akku-neo3-card", control: { ...V.akku.control, ...leistung } }, { ...st, type: "custom:akku-steuerung-neo3-card" }]), ansicht("leer-neu", [{ type: "custom:akku-steuerung-neo-card" }]), ansicht("leer-neo3", [{ type: "custom:akku-steuerung-neo3-card" }])] });
  await S.auf("eigenes-dash/reiter"); await S.ev(`(localStorage.removeItem("pv-auswertung-ansicht"), 1)`); await S.neuLaden(); await sleep(1500);
  check("reiter-neo-card von Hand: öffnet mit „Neu“, drei Namen", (await S.ev(GEDRUECKT)) === "Neu" && (await S.ev(`[...__R().shadowRoot.querySelectorAll(".wahl button")].filter(__da).map((b) => b.textContent).join()`)) === "Neo 3,Neu,Klassisch", await S.ev(GEDRUECKT));
  await S.ansicht("neo3"); for (const id of Object.keys(NEO)) { const k = await S.reiter(id); check(`reiter-neo-card von Hand: „${id}“ in Neo 3`, k === NEO[id] && !(await S.ev("__fehlerkarten()")).length, [k, await S.ev("__fehlerkarten()")]); }
  await S.ansicht("klassisch"); await S.reiter("akku"); check("reiter-neo-card von Hand: „Klassisch“ geht", !!(await S.bis(`!!__k("akku-zellen-card")`)) && !(await S.ev("__fehlerkarten()")).length, await S.ev("__fehlerkarten()"));
  await S.auf("eigenes-dash/drei"); for (const id of Object.keys(NEO)) { const k = await S.reiter(id); check(`reiter-neo3-card: „${id}“ in Neo 3, obwohl auf dem Gerät „Klassisch“ gemerkt ist`, k === NEO[id], k); } check("reiter-neo3-card: ohne Auswahl, wenn look_switch nicht gesetzt ist", !(await S.ev(`!!__k("reiter-neo3-card").shadowRoot.querySelector(".wahl") && __da(__k("reiter-neo3-card").shadowRoot.querySelector(".wahl"))`)));
  for (const [v, k] of [["sonne", NEO.einstrahlung], ["akku", NEO.akku], ["steuerung", NEO.steuerung]]) { await S.auf(`eigenes-dash/${v}`, `__k(${J(k)})`); const da = await S.bis(`__neo(__k(${J(k)}))`, 25000); await sleep(1200); const t = await S.ev(`__text(${J(k)})`); check(`${k} für sich: gezeichnet, Werte da`, !!da && !(await S.ev("__fehlerkarten()")).length && { sonne: /im Schnitt 80 % vom Soll/, akku: /57,3 %/, steuerung: /Notstromreserve 5 %/ }[v].test(t), da ? t.slice(0, 200) : [await S.ev("__fehlerkarten()"), t.slice(0, 300)]); await S.bild(`30-eigen-${v}`); }
  await S.auf("eigenes-dash/alle", `__k("akku-steuerung-neo3-card")`); check("alle drei auf einer Seite: gezeichnet", !!(await S.bis(Object.values(NEO).map((k) => `__neo(__k(${J(k)}))`).join(" && "), 25000)) && !(await S.ev("__fehlerkarten()")).length, await S.ev("__fehlerkarten()")); await sleep(1200); await S.bild("31-eigen-alle");
  const re = await S.bis(`(() => { const e = [...__k("akku-neo3-card").shadowRoot.querySelectorAll(".antw .an")][1], t = e ? __glatt(e.textContent) : ""; return /versorgt/i.test(t) ? t : 0; })()`, 8000); check("Akku-Karte mit eingetragener Lade- und Entladeleistung: „Reicht“ sagt, dass er das Haus versorgt und wie lange", !!re, re || (await S.ev(`__glatt([...__k("akku-neo3-card").shadowRoot.querySelectorAll(".antw .an")][1].textContent)`)));
  // nur „type“, ohne den Helfer für den Modus: „Neu“ sagt, was fehlt
  const leer = {}; for (const v of ["leer-neu", "leer-neo3"]) { await S.auf(`eigenes-dash/${v}`, `__k("hui-root")`); await sleep(5000); leer[v] = await S.ev(`(() => { const f = __alle("hui-error-card").filter(__da); return f.length ? "Fehlerkarte: " + JSON.stringify([f[0].textContent.trim(), __text(f[0]), (f[0]._config || {}).error || (f[0]._config || {}).message || ""]) : __text(__k("akku-steuerung-neo3-card") || __k("akku-steuerung-neo-card")); })()`); } S.konsole = S.konsole.filter((z) => !/mode_entity fehlt/.test(z));
  check("Steuerung nur mit „type“: Neo 3 nennt den Grund wie „Neu“, statt weiter „Werte werden geladen …“ zu zeigen", !/Werte werden geladen/.test(leer["leer-neo3"]), leer);
  await dash("byd-neo3", { strategy: { type: "custom:byd-akku-neo3" } }); await S.auf("byd-neo3"); const n3 = !!(await S.bis("__neo(__karte())"));
  check("Dashboard byd-akku-neo3: öffnet mit Neo 3, auf dem zuletzt angetippten Reiter", n3 && (await S.ev("__R().localName")) === "reiter-neo3-card", await S.ev(`[location.pathname, (__R() || {}).localName, (__karte() || {}).localName, __fehlerkarten(), __text(__k("home-assistant-main") || document.body).slice(0, 300)]`));
  if (n3) for (const id of Object.keys(NEO)) { const k = await S.reiter(id); check(`Dashboard byd-akku-neo3: „${id}“ in Neo 3`, k === NEO[id] && !(await S.ev("__fehlerkarten()")).length, k); }
  // „Karte hinzufügen“: Was dort zur Wahl steht, muss es als Karte geben, mit einer Vorgabe, die sie annimmt
  const auswahl = await S.ev(`(window.customCards || []).filter((c) => /neo3|^reiter-neo/.test(c.type)).map((c) => { const K = customElements.get(c.type); let f = K ? "" : "fehlt"; try { if (K) { const e = document.createElement(c.type); e.setConfig({ type: "custom:" + c.type, ...((K.getStubConfig && K.getStubConfig(document.querySelector("home-assistant").hass)) || {}) }); } } catch (x) { f = String(x.message || x); } return [c.type, c.name || "", f]; })`); check("„Karte hinzufügen“: Reiter Neo steht zur Wahl, die Vorgabe nimmt die Karte an", auswahl.some((x) => x[0] === "reiter-neo-card") && auswahl.every((x) => !x[2]), auswahl);
  await S.ev(`(localStorage.removeItem("pv-auswertung-ansicht"), 1)`); check("Eigenes Dashboard: Konsole ohne Fehler", !S.fehler().length, S.fehler().slice(0, 3).join(" | "));
};

/* ================= 11: Fenster ================= */
TEILE.fenster = async () => {
  const S = await seite(); await S.auf("byd-akku"); await sleep(1200); await S.ansicht("neo3"); const Q = (q, i = 0) => `__karte().shadowRoot.querySelectorAll(${J(q)})[${i}]`, offenF = () => S.ev("__fenster()"), modus = () => wert("input_select.akku_modus");
  const zu = { "✕": async () => S.tipp(`(() => { const d = __alle("dialog").filter((x) => x.open).at(-1); return d.querySelector(".x,.dx"); })()`), Esc: async () => S.taste("Escape"), daneben: async () => S.punkt(630, 8) }, WEGE = Object.keys(zu); let n = 0;
  const probe = async (name, wo, soll, weg) => { // öffnen, prüfen, schließen
    await S.tipp(wo); const f = await S.bis("__fenster().length ? __fenster() : 0", 5000); await sleep(350); const g = await offenF(), da = g.length === 1 && !/UNSICHTBAR/.test(g[0][0]) && soll.test(g[0][1]), w = weg || WEGE[n++ % 3], x = g.length ? await S.ev("__xfrei()") : ""; if (x) await S.taste("Escape"); else await zu[w](); await sleep(300); const rest = await offenF(); return { name, da: !!f && da, w: x || w, zu: !rest.length && !x, text: (g[0] || [""])[1] ? g[0][1].slice(0, 90) : "kein Fenster", kl: (g[0] || [""])[0] };
  };
  const melde = (was, L) => { const f = L.filter((x) => !x.da || !x.zu); check(was, L.length > 0 && !f.length, f.length ? f : L.map((x) => `${x.name} (${x.w})`).join(", ")); };
  await S.reiter("akku"); await sleep(1200); let L = [];
  for (const m of [1, 2]) { L.push(await probe(`Bild, Modul ${m}`, `__karte().shadowRoot.querySelector('.mk1[data-w="${m}"]')`, new RegExp(`Modul ${m}\\b`))); L.push(await probe(`Kachel Modul ${m}`, `__karte().shadowRoot.querySelector('.mo[data-w="${m}"]')`, new RegExp(`Modul ${m}\\b`))); }
  for (const w of WEGE) L.push(await probe(`Modul 2 mit ${w}`, `__karte().shadowRoot.querySelector('.mo[data-w="2"]')`, /Modul 2\b/, w)); melde("Tippen auf ein Modul (Bild und Kachel) öffnet sein Fenster; ✕, Esc und daneben schließen es", L);
  await S.tipp(Q('.mo[data-w="2"]')); await sleep(500); const z2 = await S.ev(`(() => { const d = __alle("dialog").find((x) => x.open); return { zahl: new Set([...d.querySelectorAll("[data-cell]")].map((e) => e.dataset.cell)).size, text: __text(d) }; })()`), t2 = AKKU.module["1.2"]; await S.bild("40-modul"); check("Modul-Fenster: Zellwerte wie erfunden (tiefste, höchste, Spreizung, 32 Zellen)", z2.zahl === HVS && [`${de(Math.min(...t2) / 1000, 3)} V M2.${tief(t2) + 1}`, `${de(Math.max(...t2) / 1000, 3)} V M2.${hoch(t2) + 1}`, `${spanne(t2)} mV`].every((x) => z2.text.includes(x)), [z2.zahl, z2.text.slice(0, 260)]);
  await S.ev(`(() => { __alle("dialog").find((x) => x.open).querySelector('[data-nav="1"]').click(); })()`); await sleep(400); check("Modul-Fenster: der Pfeil geht zum Nachbarmodul", (await offenF()).length === 1 && /Modul 1\b/.test((await offenF())[0][1]), (await offenF()).map((x) => x[1].slice(0, 60))); await S.taste("Escape");
  const knopf = await S.ev(`(() => { const A = __karte()._mot; return !!A.shadowRoot.querySelector(".ntop [data-bms-open]"); })()`); check("BMS-Kopf im Bild: Tippfläche da, weil „Neu“ die Taste „BMS-Log“ zeigt", knopf && (await S.ev(`!!${Q(".bmsk")}`)), knopf); melde("Tippen auf den BMS-Kopf öffnet das BMS-Log", [await probe("BMS-Kopf", Q(".bmsk"), /BMS-Ereignislog/)]);
  L = []; const SOLL = { Ansicht: /Bild vom Akku/, "Alle Werte": /Spannung 211,2 V/, "BMS-Log": /BMS-Ereignislog/, "Akku-Info": /Seriennummer/, Bilanz: /Akku-Bilanz/, Verlauf: /Verlauf & Bericht/, Paket: /Karten/ }, namen = await S.ev(`__ts(".kn button")`); for (const [i, x] of namen.entries()) if (SOLL[x]) L.push(await probe(x, Q(".kn button", i), SOLL[x])); check("Knöpfe unter dem Akku: alle sieben Fenster da", L.length === 7, namen); melde("… jeder öffnet sein Fenster", L);
  // zurück im Browser: vom Akku in die Steuerung, dort ein Fenster öffnen (erst ein anderer Reiter, damit der Akku in der Adresse steht)
  await S.reiter("statistik"); await S.reiter("akku"); await sleep(700);
  await S.tipp(Q(".kn button", namen.length - 1)); check("„Zur Steuerung“ wechselt den Reiter", !!(await S.bis(`__neo(__karte()) && __karte().localName === "akku-steuerung-neo3-card"`))); await sleep(700); await S.tipp(Q('.it[data-w="full"]')); await sleep(500); const vor = (await offenF()).length; await S.ev("(history.back(), 1)"); await sleep(1200);
  check("Zurück im Browser schließt das Fenster und geht zum Akku", vor === 1 && !(await offenF()).length && (await S.ev("__karte().localName")) === NEO.akku, [vor, await offenF(), await S.ev("location.hash")]);
  await S.reiter("steuerung"); await sleep(1000); await svc("fronius_modbus", "nachbau_setzen", { liste_leeren: true }); L = [];
  const zeilen = await S.ev(`[...__karte().shadowRoot.querySelectorAll(".auto .it[data-w]")].map((e) => [e.dataset.w, __glatt(e.querySelector("b").textContent)])`), pane = `(() => { const K = __karte(), S = K._mot; return [...S.shadowRoot.querySelectorAll(".pp")].filter((x) => !x.hidden && __da(x)).map((x) => x.dataset.fn).join(); })()`; const falsch = [];
  for (const [fn, name] of zeilen) { const q = `.auto .it[data-w="${fn}"]`; await S.tipp(Q(q)); await sleep(450); const p = await S.ev(pane), g = await offenF(); if (p !== fn || g.length !== 1 || !g[0][1].startsWith(name)) falsch.push([fn, name, p, g.map((x) => x[1].slice(0, 60))]); if (fn === "full") await S.bild("41-vollladen"); await zu[WEGE[n++ % 3]](); await sleep(250); if ((await offenF()).length) falsch.push([fn, "bleibt offen"]); }
  check(`Tippen auf jede Zeile der Automatiken (${zeilen.length}) öffnet genau diese Funktion und lässt sich schließen`, zeilen.length >= 10 && !falsch.length, falsch.length ? falsch : zeilen.map((x) => x[1]).join(", "));
  L = []; const wz = await S.ev(`__ts(".werk button")`), wsoll = { "Laden & Halten planen": /Fahrplan/, Prüfstand: /Prüfstand/, "Ziel am Zähler": /hält der Wechselrichter den Netzanschluss auf 0 W/, "Alles zurücksetzen": /Beendet, was läuft/, Paket: /Karten/, "Alles auf einer Seite": /Der Wechselrichter regelt selbst/, Handbetrieb: /Handbetrieb/ }; for (const [i, x] of wz.entries()) { const k = Object.keys(wsoll).find((y) => x.startsWith(y)); L.push(k ? await probe(k, Q(".werk button", i), wsoll[k]) : { name: x, da: false, zu: true, text: "unbekanntes Werkzeug" }); } melde("Werkzeuge: jedes öffnet sein Fenster", L);
  L = []; for (const w of ["charge", "hold"]) L.push(await probe(w, Q(`.gk[data-w="${w}"]`), w === "charge" ? /Laden aus Netz/ : /Laden & Halten/)); melde("„Aus dem Netz laden“ und „Laden & Halten“ öffnen erst das Fenster", L); L = []; const ev = await S.ev(`[...__karte().shadowRoot.querySelectorAll(".soon .ev")].length`); if (ev) L.push(await probe("Demnächst", Q(".soon .ev"), /./)); melde("„Demnächst“: Zeile öffnet ihre Funktion", L);
  const w = ((await states())[FM.liste].attributes || {}).liste || []; check("Fenster öffnen und schließen schaltet nichts", (await modus()) === "Automatik" && !w.length, [await modus(), w]);
  await S.reiter("einstrahlung"); await sleep(900); melde("Einstrahlung: „Alle Zahlen“ öffnet die Tabellen", [await probe("Alle Zahlen", Q(".weiter"), /Letzte 14 Tage/)]);
  // „Paket“ liegt in Neo 3 eine Ebene tiefer (eigenes Element im Motor): Bis 0.5.7 war es zu sehen, nahm aber weder Klick noch Rad an
  const paket = Q(".werk button", wz.findIndex((x) => x.startsWith("Paket"))), rolle = `(() => { const d = __alle("dialog").find((x) => x.open), k = [d, ...d.querySelectorAll("*")].filter((e) => e.scrollHeight > e.clientHeight + 20 && /auto|scroll/.test(getComputedStyle(e).overflowY)); return k.length ? Math.max(...k.map((e) => e.scrollTop)) : -1; })()`;
  await S.reiter("steuerung"); await sleep(700); L = []; for (const w of WEGE) L.push(await probe(`Paket mit ${w}`, paket, /Karten/, w)); melde("Steuerung, „Paket“: ✕, Esc und daneben schließen es", L);
  for (const [was, w, h] of [["Rad", 1280, 460], ["Finger", 390, 700]]) {
    await S.groesse(w, h); await sleep(900); await S.tipp(paket); await sleep(700); const vorher = await S.ev(rolle), x = w / 2, y = h * 0.65;
    if (was === "Rad") await S.send("Input.dispatchMouseEvent", { type: "mouseWheel", x, y, deltaX: 0, deltaY: 160 });
    else { await S.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x, y }] }); for (let i = 1; i <= 10; i++) await S.send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: [{ x, y: y - i * 20 }] }); await S.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] }); }
    await sleep(700); const nachher = await S.ev(rolle), frei = await S.ev("__xfrei()"); await S.bild(`43-paket-${was}`); if (frei) await S.taste("Escape"); else await zu["✕"](); await sleep(300);
    check(`Steuerung, „Paket“ (${was}, ${w} × ${h}): lässt sich scrollen und mit ✕ schließen`, vorher >= 0 && nachher > vorher + 30 && !frei && !(await offenF()).length, [vorher, nachher, frei, (await offenF()).length]);
  }
  await S.groesse(1280);
  // Handy: dieselben Fenster, mit dem Finger
  await S.groesse(390); await sleep(900); const breit = []; L = []; const handy = async (id, q, soll) => { await S.reiter(id); await sleep(700); await S.tipp(Q(q)); await sleep(600); const b = await S.ev(`(() => { const d = __alle("dialog").find((x) => x.open); if (!d) return "kein Fenster"; const r = d.getBoundingClientRect(); return r.left < -1 || r.right > innerWidth + 1 ? [Math.round(r.left), Math.round(r.right)].join("–") : ""; })()`); if (b) breit.push([id, q, b]); const g = await offenF(), x = await S.ev("__xfrei()"); if (x) breit.push([id, q, x]); await S.bild(`42-handy-${id}-fenster`); await S.taste("Escape"); await sleep(250); L.push({ name: `${id} ${q}`, w: "Esc", da: g.length === 1 && soll.test(g[0][1]), zu: !(await offenF()).length, text: g.length ? g[0][1].slice(0, 80) : "" }); };
  await handy("akku", '.mo[data-w="1"]', /Modul 1\b/); await handy("steuerung", '.auto .it[data-w="full"]', /Vollladen/); await handy("einstrahlung", ".weiter", /Letzte 14 Tage/); melde("Handy: Modul, Automatik und Tabellen öffnen und schließen", L); check("Handy: Fenster ragen nicht seitlich hinaus, das ✕ ist zu treffen", !breit.length, breit); await S.groesse(1280);
  check("Fenster: Konsole ohne Fehler", !S.fehler().length, S.fehler().slice(0, 3).join(" | "));
};

/* ================= 14: 2 und 3 Türme ================= */
TEILE.tuerme = async () => {
  const S = await seite(), M = { 1: [6, 14], 2: [9, 31], 3: [12, 17] }, SOCS = { 1: 57.3, 2: 61.4, 3: 48.8 }, weg = async (id) => { await ha.fetchWithAuth(`/api/states/${id}`, { method: "DELETE" }); };
  const turm = async (t) => { for (const m of [1, 2]) { const cv = zellen(3290 + t + m, M[t][m - 1], (5 * t + 9 * m) % 21); await sensor(`sensor.byd_tower_${t}_module_${m}`, Math.min(...cv), { unit_of_measurement: "mV", cell_voltages: cv, friendly_name: `T${t} M${m}` }); } await sensor(`sensor.byd_tower_${t}_soc_diagnosis`, SOCS[t], { unit_of_measurement: "%" }); await sensor(`sensor.byd_tower_${t}_balancing_status`, "0000"); };
  await akkuWerte({ ...AKKU, soc: 56 });
  for (const n of [2, 3]) {
    await svc("byd_hvs", "nachbau_setzen", { werte: { towers: n } }); for (let t = 2; t <= n; t++) await turm(t); await sleep(1500); await S.auf("byd-akku"); await sleep(1500); const soll = Array.from({ length: n }, (_, i) => M[i + 1]).flat().map((x) => `Δ ${x} mV`), L = {};
    for (const a of ["neu", "neo3"]) { await S.ansicht(a); await S.reiter("akku"); await sleep(1500); L[a] = await S.ev(LIES.akku[a]); if (a === "neo3") { L.bild = await S.ev(`["g.mk1[data-w]", "g.bmsk", ".mo[data-w]"].map((q) => new Set([...__karte().shadowRoot.querySelectorAll(q)].map((e) => e.dataset.w || e.dataset.t || Math.random())).size)`); L.turm = await S.ev(`__ts("[data-z]").length && [...__karte().shadowRoot.querySelectorAll("[data-z]")].filter((e) => /^t\\d/.test(e.dataset.z)).map((e) => __glatt(e.textContent))`); L.text = await S.ev("__text(__karte())"); } }
    check(`${n} Türme: „Neu“ zeigt alle ${2 * n} Module`, J(L.neu.delta) === J(soll), L.neu.delta); check(`${n} Türme: „Neo 3“ zeigt dieselben Module und denselben Ladestand`, J(L.neo3.delta) === J(soll) && L.neo3.soc === L.neu.soc && L.neo3.watt === L.neu.watt, { neo3: L.neo3, neu: L.neu }); check(`${n} Türme: alle Module im Bild antippbar, je Turm ein BMS-Kopf`, L.bild[0] === 2 * n && L.bild[1] === n, L.bild); info(`Ladestand je Turm in Neo 3: ${J(L.turm)}`);
    check(`${n} Türme: Ladestand jedes Turms steht da`, Array.from({ length: n }, (_, i) => SOCS[i + 1]).every((x) => L.turm.some((t) => t.includes(de(x, 1)) || t.includes(de(x, 0)))), L.turm); await S.bild(`50-tuerme-${n}`);
    const gi = 2 * n, q = `__karte().shadowRoot.querySelector('.mo[data-w="${gi}"]')`; await S.tipp(q); await sleep(600); let f = await S.ev("__fenster()"); check(`${n} Türme: letztes Modul öffnet Turm ${n}, Modul 2`, f.length === 1 && new RegExp(`T(urm )?${n}\\D+(M|Modul )2`).test(f[0][1].slice(0, 80)), f.map((x) => x[1].slice(0, 80))); await S.taste("Escape"); await S.tipp(`__karte().shadowRoot.querySelector('g.mk1[data-w="${gi}"]')`); await sleep(500); f = await S.ev("__fenster()"); check(`${n} Türme: dasselbe Modul im Bild`, f.length === 1 && new RegExp(`T(urm )?${n}\\D+(M|Modul )2`).test(f[0][1].slice(0, 80)), f.map((x) => x[1].slice(0, 80))); await S.taste("Escape");
    for (let i = 0; i < n; i++) { await S.tipp(`__karte().shadowRoot.querySelectorAll("g.bmsk")[${i}]`); await sleep(500); f = await S.ev("__fenster()"); await S.taste("Escape"); if (f.length !== 1 || !/BMS-Ereignislog/.test(f[0][1])) { check(`${n} Türme: BMS-Kopf ${i + 1} öffnet das BMS-Log`, false, f); break; } if (i === n - 1) check(`${n} Türme: jeder BMS-Kopf öffnet das BMS-Log`, true); }
    await S.groesse(390); await sleep(900); check(`${n} Türme, Handy: nichts ragt hinaus`, (await S.ev("__breit()")) <= 0, await S.ev("__breit()")); await S.bild(`51-tuerme-${n}-handy`); await S.groesse(1280);
  }
  await svc("byd_hvs", "nachbau_setzen", { werte: { towers: 1 } }); for (const t of [2, 3]) for (const x of ["module_1", "module_2", "soc_diagnosis", "balancing_status"]) await weg(`sensor.byd_tower_${t}_${x}`); await akkuWerte(AKKU); await sleep(1000);
  await S.auf("byd-akku"); await sleep(1200); await S.reiter("akku"); check("zurück auf einen Turm: wieder zwei Module", (await S.ev(LIES.akku.neo3)).delta.length === 2, (await S.ev(LIES.akku.neo3)).delta); check("Türme: Konsole ohne Fehler", !S.fehler().length, S.fehler().slice(0, 3).join(" | "));
};

/* ================= 10: Sprachen ================= */
const NEO_JS = fs.readFileSync(path.join(FRONT, "pv-auswertung-neo3-card.js"), "utf8");
const NEO_T = JSON.parse(/const N3_I18N = (\{\n[\s\S]*?\n\});\n\/\/ I18N-END/.exec(NEO_JS)[1]);
// Diese Texte stehen immer da
const NEO_DA = { akku: ["ak.all", "ak.in_now"], steuerung: ["st.auto", "st.tools"], einstrahlung: ["es.all", "es.light"] };
// Wörter, die nur in den deutschen Texten der Karten vorkommen, nicht auf Englisch und nicht in der Sprache l
const woerter = (l) => {
  const D = new Set(), E = new Set(), zerlege = (o, M) => { for (const v of Object.values(o)) typeof v === "string" ? (v.toLowerCase().match(/[a-zäöüß]{3,}/g) || []).forEach((w) => M.add(w)) : v && typeof v === "object" && zerlege(v, M); };
  for (const f of fs.readdirSync(FRONT).filter((x) => x.endsWith(".js"))) for (const m of fs.readFileSync(path.join(FRONT, f), "utf8").matchAll(/const \w+ = (\{\n[\s\S]*?\n\s*\});?\n/g)) { if (!/["']?de["']?: ?\{/.test(m[1].slice(0, 400))) continue; try { const o = new Function(`return ${m[1]}`)(); if (o.de && o.en) { zerlege(o.de, D); zerlege(o.en, E); if (o[l]) zerlege(o[l], E); } } catch { /* anderes Objekt */ } }
  // Die Texte unserer Karten in den übrigen Sprachen stehen in einem eigenen Block, je Sprache eine Zeile
  const zeile = new RegExp(`^ {2}"?${l}"?: ?(\\{".*\\}),?$`, "gm");
  for (const f of fs.readdirSync(FRONT).filter((x) => x.endsWith(".js"))) {
    for (const m of fs.readFileSync(path.join(FRONT, f), "utf8").matchAll(zeile)) zerlege(JSON.parse(m[1]), E);
  }
  for (const w of E) D.delete(w); return D;
};
TEILE.sprache = async () => {
  let WOERTER = woerter("en"); check("Wortliste aus den deutschen Texten der Karten", WOERTER.size > 800 && ["wechselrichter", "steuerung", "lädt"].every((w) => WOERTER.has(w)), WOERTER.size); const S = await seite(), setze = (language) => ws({ type: "frontend/set_user_data", key: "language", value: { language, number_format: "language", time_format: "language", date_format: "language", first_weekday: "language", time_zone: "local" } }), namen = new Set(["probe"]);
  // Text samt Erklärungen (title, aria-label, placeholder) der sichtbaren Elemente
  const ALLES = (wo) => `(() => { const o = [], w = ${wo}; if (!w) return ""; o.push(__text(w)); for (const e of __alle("[title],[aria-label],[placeholder],title", w.shadowRoot || w)) if (e.localName === "title" || __da(e)) for (const a of ["title", "aria-label", "placeholder"]) if (e.getAttribute(a)) o.push(e.getAttribute(a)); else if (e.localName === "title") o.push(e.textContent); return o.join(" ¦ "); })()`, deutsch = (t) => [...new Set((t.replace(/\/config\/\S+|Nachbau \w+ \([^)]*\)/g, "") /* Dateinamen und die Namen der Nachbauten */.toLowerCase().match(/[a-zäöüß]{3,}/g) || []).filter((w) => WOERTER.has(w) && !namen.has(w)))];
  const NAME = { en: "Englisch", fr: "Französisch", sl: "Slowenisch", sv: "Schwedisch" };
  const ZWOELF = "de en it fr es pt cs pl sl hr sk nl".split(" ");
  const LNG = (process.env.NEO3_SPRACHEN || "en,fr,sl,sv").split(",");
  const soll = {}; try { for (const [lng, name] of LNG.map((l) => [l, NAME[l] || l])) {
    WOERTER = woerter(lng); await setze(lng); await S.auf("byd-akku"); await S.ev(`(localStorage.setItem("selectedLanguage", ${J(J(lng))}), 1)`); await S.neuLaden(); await sleep(1500); const ist = await S.ev(`document.querySelector("home-assistant").hass.language`); check(`${name}: Home Assistant läuft in dieser Sprache`, ist === lng, ist);
    const tasten = `[...__R().shadowRoot.querySelectorAll(".wahl button")].filter(__da)`;
    const wahlN = await S.ev(`${tasten}.map((b) => b.textContent)`);
    info(`${name}: Auswahl ${J(wahlN)}`);
    const wahlD = deutsch(await S.ev(ALLES(`__R().shadowRoot.querySelector(".wahl")`)));
    // Die Auswahl steht in der Karte aus 1.x: Sprachen, die es dort nicht gibt, bekommen Deutsch
    if (ZWOELF.includes(lng)) check(`${name}: die Auswahl selbst ist nicht deutsch`, !wahlD.length, wahlN);
    else if (wahlD.length) info(`${name}: die Auswahl selbst ist deutsch (${wahlD.join(", ")})`);
    await S.ansicht("neo3"); const F = {}, T = {};
    const pruefe = async (wo, x) => { const t = await S.ev(ALLES(x)), d = deutsch(t); T[wo] = t; if (d.length || t.length < 30) F[wo] = d.length ? `${d.join(", ")} … in: ${(t.match(new RegExp(`.{0,60}${d[0]}.{0,60}`, "i")) || [""])[0]}` : "leer"; };
    for (const id of Object.keys(NEO)) { await S.reiter(id); await sleep(1300); await pruefe(id, "__karte()"); await S.bild(`60-${lng}-${id}`); }
    // {name} und Zahlen sind gefüllt: verglichen wird das längste Stück dazwischen
    const inS = NEO_T[lng] ? lng : "en", text = (k) => String((NEO_T[lng] || {})[k] || NEO_T.en[k]);
    const stueck = (k) => text(k).split(/\{\w+\}/).sort((a, b) => b.length - a.length)[0].trim();
    const fehlt = (id) => (k) => !T[id].toLowerCase().includes(stueck(k).toLowerCase());
    const ohne = Object.entries(NEO_DA).flatMap(([id, K]) => K.filter(fehlt(id)).map((k) => `${id}: ${stueck(k)}`));
    check(`${name}: Neo 3 steht auf ${NAME[inS] || inS}`, !ohne.length, ohne);
    check(`${name}: kein deutsches Wort in Akku, Steuerung und Einstrahlung von Neo 3`, !Object.keys(F).length, F); const G = { ...F }; for (const k of Object.keys(F)) delete F[k];
    const FEN = `__alle("dialog").filter((d) => d.open).at(-1)`; for (const [id, q] of [["akku", ".kn button:not([data-a=steuerung])"], ["akku", ".mo[data-w='1']"], ["steuerung", ".auto .it"], ["steuerung", ".werk button"], ["steuerung", ".gk"], ["einstrahlung", ".weiter"]]) { await S.reiter(id); await sleep(300); const n = await S.ev(`__karte().shadowRoot.querySelectorAll(${J(q)}).length`); for (let i = 0; i < n; i++) { const nm = await S.ev(`__glatt((__karte().shadowRoot.querySelectorAll(${J(q)})[${i}].querySelector("b") || __karte().shadowRoot.querySelectorAll(${J(q)})[${i}]).textContent)`); await S.ev(`(__karte().shadowRoot.querySelectorAll(${J(q)})[${i}].click(), 1)`); await sleep(700); await pruefe(`Fenster ${nm}`, FEN); for (let j = 0; j < 3 && (await S.ev("__fenster().length")); j++) await S.taste("Escape"); } }
    check(`${name}: kein deutsches Wort in den Fenstern dahinter (${Object.keys(T).length - 3})`, Object.keys(T).length > 20 && !Object.keys(F).length, F);
    if (lng === "en") Object.assign(soll, T);
    else if (!NEO_T[lng] && soll.akku) {
      const zahl = (t) => t.replace(/\b[AP]M\b/g, "").replace(/[\d.,:\s–−+%-]+/g, "").toLowerCase(), an = [];
      for (const k of Object.keys(NEO)) {
        const a = zahl(T[k]), b = zahl(soll[k]); let i = 0; while (i < a.length && a[i] === b[i]) i++;
        const stelle = (t) => t.slice(Math.max(0, i - 20), i + 40);
        if (a !== b) an.push(`${k}: „${stelle(a)}“ statt „${stelle(b)}“`);
      }
      info(`${name}: Neo 3 ist Englisch: ${an.length ? `Abweichung in ${an.join(", ")}` : "ja, Wort für Wort"}`);
    }
  } } finally { await setze("de"); await S.ev(`(localStorage.setItem("selectedLanguage", '"de"'), 1)`); }
  check("Sprachen: Konsole ohne Fehler", !S.fehler().length, S.fehler().slice(0, 3).join(" | "));
};

/* ================= 12: gleiche Tasten, gleiche Befehle (nur mitgeschrieben) ================= */
const SCHRITTE = ["steuerung", "laden_halten", "bremsen", "vollladen", "netzladen_sanft", "zeitplan", "netzziel", "lastspitzen", "reserve", "winter", "kalibrierhilfe", "ausgleich", "warnungen", "wochenbericht"];
const vorgabe = (x) => (x.description && x.description.suggested_value != null && x.description.suggested_value !== "" ? x.description.suggested_value : x.default), stufig = (x) => { const o = x.selector && x.selector.select && x.selector.select.options; return !!o && o.some((y) => (y.value || y) === "beobachten"); };
// was 2.0 nicht selbst vorschlagen kann: die Entitäten des Wechselrichters
const WR = (n) => (/_reserve$/.test(n) ? FM.res : { st_steuermodus: FM.sm, st_netz_laden: FM.nl, st_netz_entladen: "number.nachbau_wr_netz_entladeleistung", lb_pv_grenze: "number.nachbau_wr_pv_ladegrenze", kh_entladegrenze: "number.nachbau_wr_entladegrenze", nz_optimierung: "select.nachbau_wr_eigenverbrauchs_optimierung", nz_einspeisung: "number.nachbau_wr_ziel_einspeisung", sp_zaehler: "sensor.probe_netz_bezug", sp_netzleistung: "sensor.solarnet_power_grid_import" }[n]);
const fuelle = (schema, stufe) => { const o = {}; for (const x of schema) { if (x.type === "expandable") { o[x.name] = fuelle(x.schema, stufe); continue; } const v = stufig(x) ? stufe : vorgabe(x) || WR(x.name); if (v !== undefined && v !== null && v !== "") o[x.name] = v; } return o; };
/* 2.0 wie der Nutzer umstellen: „Konfigurieren“, jeden Dialog öffnen, Wechselrichter eintragen, Stufe wählen; dazu die Helfer der Karte */
const alleStufen = async (st) => {
  const F = []; for (const next_step_id of SCHRITTE) { const a = await ha.api("/api/config/config_entries/options/flow", { handler: (await eintrag(NEU)).entry_id }), b = await ha.api(`/api/config/config_entries/options/flow/${a.flow_id}`, { next_step_id }), e = await ha.api(`/api/config/config_entries/options/flow/${b.flow_id}`, fuelle(b.data_schema || [], st)); await sleep(700); await geladen(NEU); if (e.type !== "create_entry") F.push(`${next_step_id}: ${J(e.errors || e).slice(0, 200)}`); }
  await stufenHelfer(() => ({ aus: 0, beobachten: 1, aktiv: 2 })[st]); await sleep(2500); return F;
};
const WIRKSAM = `(async () => { const c = document.querySelector("home-assistant").hass.connection; return new Promise(async (r) => { const a = await c.subscribeMessage((m) => { if (m && m.geladen !== false) { r(Object.fromEntries(Object.entries(m.funktionen || m).filter(([k, v]) => v && v.stufe).map(([k, v]) => [k, v.wirksam]))); setTimeout(() => a(), 0); } }, { type: "${NEU}/funktionen" }); setTimeout(() => r(null), 8000); }); })()`;
const TASTEN = fs.readFileSync(path.join(REPO, "dev", "neo3_tasten.js"), "utf8");
const inZeit = (ms) => { const d = new Date(Date.now() + ms), z = (x) => String(x).padStart(2, "0"); return { state: `${d.getFullYear()}-${z(d.getMonth() + 1)}-${z(d.getDate())} ${z(d.getHours())}:${z(d.getMinutes())}:00`, attributes: { timestamp: Math.round(+d / 1000), has_date: true, has_time: true } }; };
const ZUSTAND = () => ({ bereit: { "input_datetime.akku_halten_bis": inZeit(8 * 36e5) }, laedt: { "input_select.akku_modus": "Laden aus Netz", "input_datetime.akku_steuerung_ende": inZeit(2 * 36e5), [FM.sm]: "charge_from_grid", [FM.nl]: "2900", "number.nachbau_wr_netz_entladeleistung": "0", "sensor.byd_power": "-2900" }, haelt: { "input_boolean.akku_laden_halten": "on", "input_datetime.akku_halten_bis": inZeit(8 * 36e5), "input_number.akku_halten_reserve_vorher": "5", [FM.res]: "57" }, hand: { "input_datetime.akku_handbetrieb_bis": inZeit(3 * 36e5) } });
const CFG3 = async (S) => { await S.auf("byd-akku"); await sleep(1500); return S.ev(`(() => { const { type, key, default: d, ...o } = JSON.parse(JSON.stringify(__R()._config)); o.tabs = o.tabs.filter((t) => ["akku", "steuerung", "einstrahlung"].includes(t.id)); return o; })()`); };
/* Seiten nebeneinander: Es wird nur mitgeschrieben, die Läufe stören einander nicht */
const druecke = async (S, CFG, { teil, zustand = {}, neuerst = 0, gast = 0 }) => { await S.groesse(1280, 1400); await S.auf("byd-akku"); await sleep(1500); return S.ev(`(async () => { window.CFG = ${J(CFG)}; window.TEIL = ${J(teil)}; window.ZUSTAND = ${J(zustand)}; window.NEUERST = ${neuerst}; window.GAST = ${gast}; window.GRENZE = 480e3; ${TASTEN} })()`, 500e3); };
const tasten = async (st, L) => {
  const rt = JSON.parse(fs.readFileSync(path.join(dir, "testzugang.json"))).refresh_token, S0 = await oeffne(rt), CFG = await CFG3(S0), w = await S0.ev(WIRKSAM), n = Object.values(w || {}).filter((x) => x === st).length, hel = await states(), hs = STUFEN.map((id) => hel[id].attributes.options.indexOf(hel[id].state));
  check(`2.0 steht auf „${st}“, die Helfer der Karte auch`, n >= 10 && hs.every((x) => x === (st === "aktiv" ? 2 : 1)), w); info(`in 2.0 ${n} von ${Object.keys(w || {}).length} Funktionen ${st}${n < Object.keys(w || {}).length ? `, anders: ${J(Object.entries(w).filter(([, v]) => v !== st))}` : ""}`);
  const vor = J((await states())[FM.liste].attributes.liste || []); let i = 0; const arten = new Set(), fehlt = [], seiten3 = [S0, await oeffne(rt), await oeffne(rt)];
  await Promise.all(seiten3.map(async (S) => { while (i < L.length) { const l = L[i++], t0 = Date.now(); let r; try { r = await druecke(S, CFG, l); } catch (e) { r = String(e.message || e); } const g = r && typeof r === "object";
    check(`${st}, ${l.name}: „Neo 3“ schickt dieselben Befehle wie „Neu“`, g && r.fehler === 0 && r.bedient > 0 && !r.leck.length, g ? `${r.bedient} Bedienungen, ${r.befehle} Befehle, ${r.fehler} Abweichungen${r.leck.length ? `, vorbei gesendet: ${r.leck.join()}` : ""}, ${Math.round((Date.now() - t0) / 1000)} s` : r); if (g) { for (const x of r.arten) arten.add(x.split(" ×")[0]); for (const f of r.F.slice(0, 8)) info(`  ${J(f).slice(0, 700)}`); info(`  ${l.name}: ${r.arten.join(", ") || "keine Befehle"}`); info(`  ${l.name}: ${J(r.L).slice(0, 700)}`); } await S.bild(`70-tasten-${st}-${l.name.replace(/\W+/g, "_")}`); } }));
  for (const x of ["dienst button.press", "dienst input_boolean.turn_on", "dienst input_boolean.turn_off", "ws byd_hvs_manager/zuruecksetzen", "dienst input_select.select_option", "dienst input_datetime.set_datetime", "dienst input_number.set_value", "dienst input_text.set_value"]) if (!arten.has(x)) fehlt.push(x); check(`${st}: „Jetzt lesen“, Starten und Beenden, Stufen, Regler, Uhrzeiten und Zurücksetzen waren dabei`, !fehlt.length, fehlt.length ? { fehlt } : [...arten]);
  if (st !== "aktiv") check(`${st}: beim Mitschreiben ging nichts wirklich an den Wechselrichter`, J((await states())[FM.liste].attributes.liste || []) === vor); // auf „Aktiv“ schreibt 2.0 selbst const f = seiten3.flatMap((S) => S.fehler()); check(`Tasten „${st}“: Konsole ohne Fehler`, !f.length, f.slice(0, 3).join(" | "));
};
const FUNKTIONEN = [["charge", "hold"], ["zp", "full", "res"], ["brk", "dis", "gr"], ["cal", "winter", "balance"], ["peaks", "charge_cap", "feed_in", "eig", "rev"]];
TEILE.beobachten = async () => { const F = await alleStufen("beobachten"); check("2.0 auf „Nur beobachten“ gestellt", !F.length, F); { const S = await seite(); await S.auf("byd-akku"); await sleep(1500); await stufenHelfer(() => 2); await gruppen(S, "2.0 beobachtet, die Helfer stehen auf „Aktiv“"); await stufenHelfer(() => 1); await sleep(1500); const b = await gruppen(S, "2.0 beobachtet, die Helfer auch"); check("„Nur erinnern“, 2.0 beobachtet: keine Gruppe „Erinnert nur“, keine Erinnerung versprochen", b.stufen.full === "obs" && !b.kopf.some((x) => /^Erinnert nur/.test(x)) && !/Erinnerung um/.test(b.zeilen.full), b.zeilen.full); } const Z = ZUSTAND(); await tasten("beobachten", [{ name: "Laden und Akku", teil: ["laden", "akku"] }, ...FUNKTIONEN.map((teil) => ({ name: teil.join(" "), teil, zustand: Z.bereit })), { name: "ganze Seite", teil: ["seite"], zustand: Z.bereit }, { name: "Netzladen läuft", teil: ["seite", "charge"], zustand: Z.laedt }, { name: "Laden & Halten läuft", teil: ["seite", "hold"], zustand: Z.haelt }, { name: "Handbetrieb", teil: ["seite"], zustand: Z.hand }]); };
TEILE.aktiv = async () => { const F = await alleStufen("aktiv"); check("2.0 auf „Aktiv“ gestellt", !F.length, F); { const S = await seite(); await S.auf("byd-akku"); await sleep(1500); await gruppen(S, "2.0 und Helfer auf „Aktiv“"); await stufenHelfer(STUFE0); await gruppen(S, "2.0 auf „Aktiv“, Helfer gemischt"); await svc("input_select", "select_option", { entity_id: "input_select.akku_vollladen", option: "Nur erinnern" }); await svc("input_datetime", "set_datetime", { entity_id: "input_datetime.akku_zuletzt_voll", timestamp: Math.round(Date.now() / 1000) - 40 * 86400 }); await sleep(1500); { const b = await gruppen(S, "2.0 auf „Aktiv“, Vollladen erinnert nur"); check("„Nur erinnern“: eigene Gruppe, die Zeile sagt „fällig“ und wann die Erinnerung kommt, nichts vom Laden aus dem Netz", b.stufen.full === "rem" && b.kopf.includes("Erinnert nur 1") && /fällig.*Erinnerung um \d\d:\d\d/.test(b.zeilen.full) && !/aus dem Netz/.test(b.zeilen.full), b.zeilen.full); } await stufenHelfer(() => 2); await sleep(1500); } const Z = ZUSTAND(); await tasten("aktiv", [{ name: "Laden und Akku", teil: ["laden", "akku"] }, ...FUNKTIONEN.map((teil) => ({ name: teil.join(" "), teil, zustand: Z.bereit })), { name: "ganze Seite", teil: ["seite"], zustand: Z.bereit }, { name: "Neo 3 zuerst gedrückt", teil: ["charge", "hold", "seite"], zustand: Z.bereit, neuerst: 1 }, { name: "Netzladen läuft", teil: ["seite", "charge"], zustand: Z.laedt }, { name: "Laden & Halten läuft", teil: ["seite", "hold"], zustand: Z.haelt }, { name: "Handbetrieb", teil: ["seite"], zustand: Z.hand }]); await alleStufen("beobachten"); };

/* ================= 9: Nutzer ohne Adminrechte ================= */
TEILE.gast = async () => {
  const un = `gast_${crypto.randomBytes(4).toString("hex")}`, pw = crypto.randomBytes(18).toString("base64url"), nu = await ws({ type: "config/auth/create", name: "Kein Admin", group_ids: ["system-users"], local_only: false }); await ws({ type: "config/auth_provider/homeassistant/create", user_id: nu.user.id, username: un, password: pw });
  try {
    const post = async (u, b) => (await fetch(URL0 + u, { method: "POST", headers: { "Content-Type": "application/json" }, body: J(b) })).json(); let f = await post("/auth/login_flow", { client_id: URL0 + "/", handler: ["homeassistant", null], redirect_uri: URL0 + "/" }); f = await post(`/auth/login_flow/${f.flow_id}`, { client_id: URL0 + "/", username: un, password: pw });
    const t = await (await fetch(URL0 + "/auth/token", { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" }, body: new URLSearchParams({ grant_type: "authorization_code", code: f.result, client_id: URL0 + "/" }) })).json(), S = await oeffne(t.refresh_token);
    await S.auf("byd-akku"); await sleep(1500); const u = await S.ev(`(({ is_admin, is_owner }) => [is_admin, is_owner])(document.querySelector("home-assistant").hass.user)`); check("angemeldet als Nutzer ohne Adminrechte, öffnet mit „Neu“", u[0] === false && u[1] === false && (await S.ev(GEDRUECKT)) === "Neu", u);
    // Deutsch wie beim ersten Nutzer
    await S.ev(`document.querySelector("home-assistant").hass.callWS({ type: "frontend/set_user_data", key: "language", value: { language: "de", number_format: "language", time_format: "language", date_format: "language", first_weekday: "language", time_zone: "local" } }).then(() => { localStorage.setItem("selectedLanguage", '"de"'); return 1; })`); await S.neuLaden(); await sleep(1200); const G = {};
    for (const a of ["neu", "neo3"]) { await S.ansicht(a); G[a] = {}; for (const id of Object.keys(NEO)) { const k = await S.reiter(id); await sleep(1000); G[a][id] = [k, (await S.ev("__fehlerkarten()")).length]; if (id === "steuerung") G[a].s = await S.ev(a === "neu" ? `({ sperre: __karte()._readOnly(), oben: __ts(".pnow .pa button"), hinweis: __ts(".ro").join(" ") })` : `({ sperre: __karte()._mot._readOnly(), oben: __ts(".gk"), hinweis: __t(".tun p.mu") })`); await S.bild(`80-gast-${a}-${id}`); } }
    check("ohne Adminrechte: alle drei Reiter gehen in beiden Ansichten", Object.keys(NEO).every((id) => G.neu[id][0] === BISHER[id] && G.neo3[id][0] === NEO[id] && !G.neu[id][1] && !G.neo3[id][1]), G); check("ohne Adminrechte: Steuerung gesperrt, oben keine Taste zum Eingreifen, in „Neo 3“ wie in „Neu“", G.neu.s.sperre === true && G.neo3.s.sperre === true && !G.neu.s.oben.length && !G.neo3.s.oben.length && !!G.neo3.s.hinweis, [G.neu.s, G.neo3.s]);
    // Ob 2.0 etwas tut, erfahren nur Admins: hier steht die Stufe, ohne zu behaupten, dass sie eingreift
    { const vorher = Object.fromEntries((await Promise.all(STUFEN.map(async (id) => [id, await wert(id)])))); await stufenHelfer(STUFE0); await S.ansicht("neo3"); await S.reiter("steuerung"); const n = STUFEN.filter((id) => STUFE0(id) === 2).length, k = await S.bis(`__ts(".auto .gr h4")[0] === "Aktiv ${n}"`, 15000); check("ohne Adminrechte: „Aktiv“ statt „Greift ein“, kein Satz zur Wirkung", !!k && !/ändert selbst etwas|schreibt nur mit/.test(await S.ev(`__t(".auto")`)), await S.ev(`__ts(".auto .gr h4")`)); for (const [id, option] of Object.entries(vorher)) await svc("input_select", "select_option", { entity_id: id, option }); }
    // jede Taste drücken: kein einziger Befehl, auf keiner Seite; dazu dieselben Bedienelemente
    const CFG = await CFG3(S), t0 = Date.now(), seiten2 = [S, await oeffne(t.refresh_token)], T = [["charge", "hold", "zp", "full", "res", "brk", "dis", "gr"], ["cal", "winter", "balance", "peaks", "charge_cap", "feed_in", "eig", "rev", "seite", "akku"]], R = await Promise.all(T.map((teil, i) => druecke(seiten2[i], CFG, { teil }).catch((e) => String(e.message || e))));
    for (const [i, r] of R.entries()) { const g = r && typeof r === "object"; check(`ohne Adminrechte (${T[i].slice(0, 3).join(" ")} …): jede Taste gedrückt, dieselben Sperren, kein Befehl`, g && r.fehler === 0 && r.befehle === 0 && !r.arten.length && !r.leck.length && r.bedient > 0, g ? `${r.bedient} Bedienungen, Befehle: ${r.arten.join(", ") || "keine"}, ${r.fehler} Abweichungen` : r); if (g) for (const x of r.F.slice(0, 6)) info(`  ${J(x).slice(0, 700)}`); } info(`${Math.round((Date.now() - t0) / 1000)} s`);
    const fe = seiten2.flatMap((x) => x.fehler()); check("ohne Adminrechte: Konsole ohne Fehler", !fe.length, fe.slice(0, 3).join(" | "));
  } finally { await ws({ type: "config/auth/delete", user_id: nu.user.id }); }
};

/* ================= 12: wirklich schalten ================= */
TEILE.schalten = async () => {
  const mit = [], tok = (await (await fetch(URL0 + "/auth/token", { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" }, body: new URLSearchParams({ grant_type: "refresh_token", refresh_token: JSON.parse(fs.readFileSync(path.join(dir, "testzugang.json"))).refresh_token, client_id: URL0 + "/" }) })).json()).access_token, w2 = new WebSocket(URL0.replace("http", "ws") + "/api/websocket");
  await new Promise((r) => { w2.onmessage = (e) => { const m = JSON.parse(e.data); if (m.type === "auth_required") w2.send(J({ type: "auth", access_token: tok })); else if (m.type === "auth_ok") { w2.send(J({ id: 1, type: "subscribe_events", event_type: "call_service" })); r(); } else if (m.type === "event") { const d = m.event.data; if (m.event.context.user_id && !["system_log", "logbook"].includes(d.domain) && d.service !== "save_persistent_states") /* nur, was die Karte schickt; was 2.0 daraufhin tut, steht in der Liste des Wechselrichters */ mit.push(`${d.domain}.${d.service} ${J(d.service_data)}`.replace(/\d{4}-\d\d-\d\d[ T]\d\d:\d\d(:\d\d)?/g, "ZEIT").replace(/\d{10}(\.\d+)?/g, "TS")); } }; });
  const S = await seite(), liste = async () => ((await states())[FM.liste].attributes || {}).liste || [], hand = async () => +new Date(String(await wert("input_datetime.akku_handbetrieb_bis")).replace(" ", "T")) > Date.now();
  const ruhe = async () => { await svc("input_datetime", "set_datetime", { entity_id: "input_datetime.akku_handbetrieb_bis", timestamp: Math.round(Date.now() / 1000) - 86400 }); await svc("input_boolean", "turn_off", { entity_id: "input_boolean.akku_laden_halten" }); await svc("input_select", "select_option", { entity_id: "input_select.akku_modus", option: "Automatik" }); await bisHA(async () => (await wert(FM.sm)) === "auto", 30000); await sleep(3000); await svc("fronius_modbus", "nachbau_setzen", { liste_leeren: true }); await sleep(400); };
  // das Bedienfeld einer Funktion: in „Neu“ auf der Seite, in „Neo 3“ im Fenster
  const FELD = `(() => { const K = __karte(), S = K._mot || K; return S.shadowRoot; })()`, knopf = (wo, re) => `[...${wo}.querySelectorAll("button")].find((b) => __da(b) && !b.disabled && ${re}.test(__glatt(b.textContent)))`;
  const teil = async (tun, ziel) => { const a = mit.length; await tun(); const da = await bisHA(ziel, 25000, 400); await sleep(2500); return { da: !!da, ha: mit.slice(a).sort(), wr: await liste() }; };
  const zu = () => S.ev("((__karte()._dlg || { close() {} }).close(), 1)"), O = {};
  const einmal = async (a) => {
    const o = {}, neo = a === "neo3"; await ruhe(); await S.auf("byd-akku"); await sleep(1200); await S.ansicht(a); await S.reiter("steuerung"); await sleep(1500);
    o["Netzladen starten"] = await teil(async () => { await S.tipp(neo ? `__karte().shadowRoot.querySelector('.gk[data-w="charge"]')` : `[...__karte().shadowRoot.querySelectorAll(".pnow .pa button")].find((b) => b.dataset.go === "charge")`); await sleep(700); const w = knopf(`${FELD}.querySelector('.pp[data-fn="charge"]')`, "/^(Starten|Ja|Laden starten|Bestätigen)/"); await S.bis(`!!(${w})`, 5000); await S.bild(`90-schalten-${a}-frage`); await S.tipp(w); }, async () => (await wert(FM.sm)) === "charge_from_grid");
    await S.ev("1"); if (neo) await zu(); await S.reiter("steuerung"); await sleep(1200); o.satz1 = await S.ev(`__t(${J(neo ? ".jetzt h2" : ".pnow h2")})`); await S.bild(`91-schalten-${a}-laedt`);
    o["Netzladen beenden"] = await teil(async () => { if (neo) { await S.tipp(`__karte().shadowRoot.querySelector('.gk.halt[data-w="charge"]')`); const f = await liste(); await sleep(500); o.nachfrage = (await S.ev(`!!__karte().shadowRoot.querySelector(".gk.halt.ja")`)) && (await wert("input_select.akku_modus")) === "Laden aus Netz" && f.length === (await liste()).length; await S.tipp(`__karte().shadowRoot.querySelector(".gk.halt.ja")`); } else await S.tipp(`__karte().shadowRoot.querySelector('.pnow .pa button[data-act="charge"]')`); }, async () => (await wert(FM.sm)) === "auto"); o.modus2 = await wert("input_select.akku_modus");
    await ruhe(); await S.auf("byd-akku"); await sleep(1000); await S.reiter("steuerung"); await sleep(1200); if (neo) { await S.tipp(`__karte().shadowRoot.querySelector('.werk [data-w="hand"]')`); await sleep(600); }
    o["Handbetrieb ein"] = await teil(async () => S.tipp(`${FELD}.querySelector('.phd [data-hand="1"]')`), hand); if (neo) await zu(); await sleep(800); o.satz3 = await S.ev(`__t(${J(neo ? ".jetzt h2" : ".pnow h2")})`); await S.bild(`92-schalten-${a}-hand`);
    o["Handbetrieb aus"] = await teil(async () => { if (neo) await S.tipp(`[...__karte().shadowRoot.querySelectorAll(".me button")].find((b) => (b.dataset.w || "").startsWith(".hand"))`); else await S.tipp(`[...${FELD}.querySelectorAll(".hand button")].find(__da)`); }, async () => !(await hand())); await ruhe(); return o;
  };
  try { const F = await alleStufen("aktiv"); check("2.0 auf „Aktiv“ gestellt", !F.length, F); for (const a of ["neu", "neo3"]) O[a] = await einmal(a); } finally { await ruhe(); await alleStufen("beobachten"); w2.close(); }
  for (const k of ["Netzladen starten", "Netzladen beenden", "Handbetrieb ein", "Handbetrieb aus"]) { const a = O.neu[k], b = O.neo3[k]; check(`wirklich geschaltet, ${k}: wirkt in beiden Ansichten, dieselben Befehle der Karte und dieselben am Wechselrichter`, a.da && b.da && b.ha.length > 0 && J(a.ha) === J(b.ha) && J(a.wr) === J(b.wr), J(a) === J(b) ? { ha: b.ha.length, wr: b.wr } : { neu: a, neo3: b }); }
  check("„Beenden“ fragt in „Neo 3“ einmal nach, vorher geschieht nichts", O.neo3.nachfrage === true); check("dazwischen derselbe Satz oben", O.neu.satz1 === O.neo3.satz1 && O.neu.satz3 === O.neo3.satz3 && O.neu.modus2 === O.neo3.modus2, [O.neo3.satz1, O.neo3.satz3, O.neo3.modus2, O.neu.satz1, O.neu.satz3]); check("Schalten: Konsole ohne Fehler", !S.fehler().length, S.fehler().slice(0, 3).join(" | "));
};

/* ================= 14: fremder Wechselrichter, keine Steuerung ================= */
TEILE.ohne = async () => {
  const S = await seite(); await S.auf("byd-akku"); await S.bis("!!__karte() && __text(__karte()).length > 60"); await sleep(1500); const alle = await S.ev("__R()._config.tabs.map((t) => t.id)");
  check("ohne Fronius: kein Reiter „Steuerung“, öffnet mit „Neu“ auf dem Akku", alle.includes("akku") && !alle.includes("steuerung") && (await S.ev(GEDRUECKT)) === "Neu" && (await S.ev("(__karte() || {}).localName")) === BISHER.akku, alle); const L = {};
  for (const a of ["neu", "neo3", "klassisch"]) { await S.ansicht(a); const schlecht = []; for (const id of alle) { const k = await S.reiter(id); await sleep(700); const f = await S.ev("__fehlerkarten()"); if (!k || f.length || (NEO[id] && a === "neo3" && k !== NEO[id])) schlecht.push([id, k, f]); if (id === "akku" && LIES.akku[a]) { L[a] = await S.ev(LIES.akku[a]); L[`${a}Text`] = await S.ev("__text(__karte())"); if (a === "neo3") { L.kn = await S.ev(`__ts(".kn button")`); L.reicht = await S.ev(`__ts(".antw .an")`); } await S.bild(`95-ohne-${a}`); } } check(`ohne Fronius, ${a}: alle Reiter gehen (${alle.join(", ")})`, !schlecht.length, schlecht); }
  const soll = { soc: `${de(AKKU.turm, 1)} %`, watt: "Entlädt mit 1,2 kW", delta: ["Δ 6 mV", "Δ 14 mV"], temp: "17–22", soh: "98" }; check("ohne Fronius: Akku zeigt in beiden Ansichten die erfundenen Werte", J(L.neu) === J(soll) && J(L.neo3) === J(soll), [L.neu, L.neo3]);
  check("ohne Fronius: „Neo 3“ bietet keine Steuerung an und behauptet nichts über sie", !L.kn.some((x) => /Steuerung/.test(x)) && !/Wechselrichter regelt|ruht/i.test(L.neo3Text), [L.kn, L.reicht]);
  await S.ansicht("neo3"); await S.reiter("akku"); const lauter = []; for (const [i, x] of L.kn.entries()) { await S.tipp(`__karte().shadowRoot.querySelectorAll(".kn button")[${i}]`); await sleep(600); const f = await S.ev("__fenster()"); if (f.length !== 1 || /UNSICHTBAR/.test(f[0][0]) || f[0][1].length < 40) lauter.push([x, f.map((y) => y[1].slice(0, 60))]); await S.taste("Escape"); await sleep(200); } check("ohne Fronius: jeder Knopf unter dem Akku öffnet sein Fenster", !lauter.length, lauter.length ? lauter : L.kn);
  await S.groesse(390); await sleep(800); check("ohne Fronius, Handy: nichts ragt hinaus", (await S.ev("__breit()")) <= 0); await S.bild("96-ohne-handy"); await S.groesse(1280); check("ohne Fronius: Konsole ohne Fehler", !S.fehler().length, S.fehler().slice(0, 3).join(" | "));
};

/* ================= 15: Kartendatei kommt später als die Seite ================= */
TEILE.spaet = async () => {
  const S0 = await seite(); await S0.auf("byd-akku"); await S0.bis("!!(window.customCards || []).length"); const V = await S0.ev(`customElements.get("reiter-neo-card").getStubConfig(document.querySelector("home-assistant").hass)`);
  await dash("spaet-dash", { views: [{ title: "r", path: "r", type: "panel", cards: [{ ...V, type: "custom:reiter-neo-card" }] }] });
  const zugang = JSON.parse(fs.readFileSync(path.join(dir, "testzugang.json"))).refresh_token; let halt = 0;
  chrome.addEventListener("message", (e) => { const m = JSON.parse(e.data); if (m.method === "Fetch.requestPaused") setTimeout(() => cdp("Fetch.continueRequest", { requestId: m.params.requestId }, m.sessionId), halt); });
  const namen = `[...__R().shadowRoot.querySelectorAll(".wahl button")].filter(__da).map((b) => b.textContent).join()`;
  for (const [weg, name] of [["spaet-dash/r", "reiter-neo-card von Hand"], ["byd-akku", "„BYD Akku“"]]) for (const ms of [700, 2000]) { halt = ms;
    const zeiten = await Promise.all([1, 2, 3, 4].map(async () => { const P = await oeffne(zugang); await P.send("Fetch.enable", { patterns: [{ urlPattern: "*ha-byd-hvs-hvm-logger.js*" }] }); await P.auf(weg); await P.bis(`!!__R() && !!__R().shadowRoot && !!__R().shadowRoot.querySelector(".wahl")`, 20000); // frischer Browser
      const t0 = Date.now(); while (Date.now() - t0 < 8000) { if ((await P.ev(namen)) === "Neo 3,Neu,Klassisch") return Date.now() - t0; await sleep(100); } return -1; }));
    check(`${name}: Karten ${ms} ms später, „Neo 3“ steht binnen 1 s in der Auswahl`, zeiten.every((t) => t >= 0 && t < 1000), zeiten); }
};

/* ---------- Ablauf ---------- */
const MOEGLICH = mitFM ? Object.keys(TEILE).filter((t) => t !== "ohne") : ["ohne", "tuerme"], LAUF = wahl ? wahl.split(",").filter(Boolean) : MOEGLICH.filter((t) => !t.startsWith("html"));
for (const t of LAUF) if (!MOEGLICH.includes(t)) { console.error(`Teil „${t}“ gibt es hier nicht (${MOEGLICH.join(", ")})`); process.exit(2); }
try {
  await aufbau();
  for (const t of LAUF) {
    const t0 = Date.now(), f0 = fail; console.log(`\n== ${t}`);
    try { await TEILE[t](); } catch (e) { check(`${t}: läuft durch`, false, String((e && e.stack) || e)); }
    info(`${t}: ${Math.round((Date.now() - t0) / 1000)} s${fail > f0 ? `, ${fail - f0} rot` : ""}`);
  }
} finally { for (const browserContextId of kontexte) await cdp("Target.disposeBrowserContext", { browserContextId }, undefined, 5000); }
check("Neo-3-Datei während des Laufs unverändert", stand() === stand0, stand());
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen${rot.length ? `: ${rot.join(" | ")}` : ""}`);
chrome.close(); ha.close(); process.exit(fail ? 1 : 0);
