// Prüfung im Wegwerf-HA 2.0 (Z-006, S-2): Karten kommen aus der Integration – und was passiert, wenn dieselben Karten
// zusätzlich als Dashboard-Ressource geladen werden (so wie heute bei allen 1.x-Nutzern).
//   sh dev/wegwerf_ha.sh <Ordner> start mit-alt ; node dev/test_einrichten.mjs <Ordner>   (2.0 eingerichtet, 1.x aus)
//   sh dev/chrome.sh start ; node dev/test_karten.mjs <Ordner> ; sh dev/chrome.sh stop
// Chrome ohne Fenster auf Port 9350 (dev/chrome.sh). Angemeldet wird mit dem Testbenutzer des Wegwerf-HA.
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CPORT = process.env.CHROME_PORT || "9350";
const NEU = "byd_hvs_manager", BASIS = `/${NEU}/frontend`, LADER = "ha-byd-hvs-hvm-logger.js";
// Elemente, die der Lader definieren muss: 9 Karten, die Neo-Fassungen (pv-auswertung-neo), die Dashboard-Strategie und
// die eigenen von 2.0 (karten/, Z-057), darunter die Ansicht „Neo 3“ (Z-137)
const KARTEN = ["akku-zellen-card", "akku-steuerung-card", "akku-bilanz-card", "pv-statistik-card", "mppt-heatmap-card",
  "sonnen-vorschau-card", "reiter-card", "daten-import-card", "reiter-neo-card", "akku-neo-card", "pv-statistik-neo-card",
  "ll-strategy-dashboard-byd-akku", "pv-energiefluss-card", "haus-verbraucher-card",
  "haus-grundlast-card", "pv-ertrag-card", "fbm-dashboard-editor", "pv-einstrahlung-neo3-card", "pv-einstrahlung-neo3-editor",
  "akku-neo3-card", "akku-steuerung-neo3-card", "reiter-neo3-card", "ll-strategy-dashboard-byd-akku-neo3"];
const REPO = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const FRONT = path.join(REPO, "custom_components", NEU, "frontend");
const dir = process.argv[2];
if (!dir) { console.error("Ordner fehlt"); process.exit(2); }

let ok = 0, fail = 0;
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} ${name}${info !== "" ? `  (${info})` : ""}`); return cond; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const J = (x) => JSON.stringify(x);

for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 120) process.exit(2); await sleep(1000); }
const ha = await haTest(dir);
for (let i = 0; i < 120; i++) { if ((await ha.callWS({ type: "get_config" })).state === "RUNNING") break; await sleep(1000); }
const ver = (await ha.callWS({ type: "get_config" })).version;
const eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);
const stand = JSON.parse(fs.readFileSync(path.join(FRONT, "stand.json"), "utf8"));
console.log(`HA ${ver}, Karten aus ${stand.tag || stand.commit.slice(0, 7)}, Stempel ${stand.stempel}`);

// 1) Dateien über den statischen Pfad, ohne Anmeldung (wie /local), ohne langen Zwischenspeicher
const lader = await fetch(`${URL0}${BASIS}/${LADER}?v=${stand.stempel}`);
check("Lader erreichbar", lader.status === 200, String(lader.status));
check("Lader als JavaScript", /javascript/.test(lader.headers.get("content-type") || ""), lader.headers.get("content-type"));
check("kein Monats-Zwischenspeicher", !/max-age=2678400/.test(lader.headers.get("cache-control") || ""), lader.headers.get("cache-control") || "ohne");
let gleich = true;
for (const f of fs.readdirSync(FRONT).filter((n) => n.endsWith(".js"))) {
  const r = await fetch(`${URL0}${BASIS}/${f}`);
  if (r.status !== 200 || Buffer.compare(Buffer.from(await r.arrayBuffer()), fs.readFileSync(path.join(FRONT, f))) !== 0) { gleich = false; console.log(`   ${f}: ${r.status}`); }
}
check("alle Kartendateien byte-gleich ausgeliefert", gleich);
const index = await (await fetch(URL0 + "/")).text();
check("Frontend bindet den Lader ein, unter dem Pfad seines Stands (Z-134)", new RegExp(`import\\("/${NEU}/karten/[0-9a-f]{12}/${LADER.replace(/\./g, "\\.")}\\?v=${stand.stempel}"\\)`).test(index));
check("keine Dashboard-Ressource angelegt", !(await ha.callWS({ type: "lovelace/resources" })).some((r) => r.url.includes(NEU)));

// ---- Chrome über das DevTools-Protokoll ----
const page = await (await fetch(`http://127.0.0.1:${CPORT}/json/new?about:blank`, { method: "PUT" })).json();
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener("open", r, { once: true }));
let id = 0; const pend = new Map(); let konsole = [];
ws.addEventListener("message", (e) => {
  const m = JSON.parse(e.data);
  if (m.id && pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); }
  else if (m.method === "Runtime.exceptionThrown") konsole.push("Ausnahme: " + ((m.params.exceptionDetails.exception || {}).description || m.params.exceptionDetails.text).slice(0, 200));
  else if (m.method === "Runtime.consoleAPICalled") konsole.push(`${m.params.type}: ` + m.params.args.map((a) => a.value ?? a.description ?? "").join(" ").slice(0, 200));
});
const send = (method, params = {}) => new Promise((res) => { const i = ++id; pend.set(i, res); ws.send(J({ id: i, method, params })); });
const ev = async (expr) => { const r = await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true }); if (r.result.exceptionDetails) throw new Error(r.result.exceptionDetails.text); return r.result.result.value; };
const bis = async (expr, ms = 30000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { try { const v = await ev(expr); if (v) return v; } catch { /* lädt noch */ } await sleep(300); } return null; };
await send("Page.enable"); await send("Runtime.enable");
const rt = JSON.parse(fs.readFileSync(path.join(dir, "testzugang.json"))).refresh_token;
await send("Page.addScriptToEvaluateOnNewDocument", { source: `try { localStorage.setItem("hassTokens", ${J(J({ access_token: "", token_type: "Bearer", expires_in: 1800, expires: 0, hassUrl: URL0, clientId: URL0 + "/", refresh_token: rt }))}); } catch (e) {}` });
const definiert = `(${J(KARTEN)}).filter((k) => customElements.get(k)).length`;
const quelle = `(() => { const K = customElements.get("akku-zellen-card"); return K ? (K.__quelle || "integration") : "fehlt"; })()`;
// Eigenes Dashboard im Speicher-Modus: Nur so lädt das Frontend die Ressourcen (ab 2026.12 führt /lovelace zur Startseite
// /home/overview, und die lädt keine Ressourcen).
if (!(await ha.callWS({ type: "lovelace/dashboards/list" })).some((d) => d.url_path === "test-karten"))
  await ha.callWS({ type: "lovelace/dashboards/create", url_path: "test-karten", title: "Test Karten", mode: "storage", require_admin: false, show_in_sidebar: false });
await ha.callWS({ type: "lovelace/config/save", url_path: "test-karten", config: { views: [{ title: "Test", cards: [{ type: "markdown", content: "Test" }] }] } });
const laden = async () => { konsole = []; await send("Page.navigate", { url: `${URL0}/test-karten/0` }); await bis(`document.readyState === "complete" && location.pathname.startsWith("/test-karten")`); await bis(`${definiert} === ${KARTEN.length}`); await sleep(3000); };

// 2) Nur aus der Integration
await laden();
check(`alle ${KARTEN.length} Elemente definiert, nur aus der Integration`, (await ev(definiert)) === KARTEN.length, String(await ev(definiert)));
check("Karte stammt aus der Integration", (await ev(quelle)) === "integration", await ev(quelle));
const fehler = konsole.filter((z) => /^(Ausnahme|error)/.test(z) && !/websocket|favicon|Failed to load resource/i.test(z));
check("keine Fehler in der Konsole", !fehler.length, fehler.slice(0, 3).join(" | "));
const banner = konsole.filter((z) => /AKKU-ZELLEN-CARD/.test(z)).length;
check("Karte meldet sich einmal", banner === 1, String(banner));
const doppelteAuswahl = `(() => { const t = (window.customCards || []).map((c) => c.type); return t.filter((x, i) => t.indexOf(x) !== i); })()`;
check("Kartenauswahl ohne doppelte Einträge", !(await ev(doppelteAuswahl)).length, J(await ev(doppelteAuswahl)));
// B-072 (ab v1.44.1): Die Karten finden die Begleit-Integration auch unter dem Namen von 2.0 (1.x ist hier aus)
const domain = `(() => { const c = document.createElement("akku-zellen-card"); c._hass = document.querySelector("home-assistant").hass; return c._lgDom(); })()`;
check("Karte erkennt 2.0 als Begleit-Integration (B-072)", (await ev(domain)) === "byd_hvs_manager", await ev(domain));
// B-089 (ab v1.49.0): Der Lader von 1.x meldet die Paketversion von 1.x (globalThis.HA_BYD_LOGGER). Für 2.0 nimmt
// werkzeuge/karten_holen.py die Zeile heraus: „Akku-Info“ zeigt nur die Kartenversion, keine Nummer von 1.x, keine Prüfung.
const verZeile = `(() => { const c = document.createElement("akku-zellen-card"); c._hass = document.querySelector("home-assistant").hass;
  return { g: typeof globalThis.HA_BYD_LOGGER, zeile: c._verLine(), alt: (globalThis.FBM_LADER_1X || {}).paket || null }; })()`;
const vz = await ev(verZeile);
check("keine Paketversion von 1.x in 2.0, Akku-Info nur mit Kartenversion (B-089)", vz.g === "undefined" && /^Akku-Zellen \d+\.\d+\.\d+$/.test(vz.zeile) && vz.alt === null, J(vz));
// B-095 (ab v1.51.0, Integration 1.2.0): Sensor „Ausgleich aufgeholt“ (experimentell, ab Werk aus). Die Karte findet den von
// 2.0 über Plattform und Übersetzungsschlüssel – und zeigt etwas erst, wenn er aktiviert ist und einen Zustand hat.
// Für einen echten Wert legt der Test ein Tagesarchiv mit 30 Tagen Ausgleichsminuten [10, 20, 30] an (1 Turm, 3 Module):
// Modul 1 holt je Tag 10 min × 66 mA = 0,011 Ah gegenüber dem Median auf → 30 Tage 0,33 Ah (wie tests/test_health_ausgleich.py).
// Hinweis: Danach bleibt der Sensor „vom Nutzer“ aus (HA lässt „integration“ nicht setzen) – jeder Lauf braucht einen frischen Ordner.
{
  const ag = (await ha.callWS({ type: "config/entity_registry/list" })).find((e) => e.platform === "byd_hvs_manager" && e.unique_id.endsWith("_ausgleich_aufgeholt"));
  const lg = `(() => { const c = document.createElement("akku-zellen-card"); c._hass = document.querySelector("home-assistant").hass; const id = c._lgEnt("ausgleich_aufgeholt"); c._config = {}; const g = id && c._s(id) ? c._bgain(1, 1) : null; return { id, s: !!c._s(id), g }; })()`;
  const vorher = await ev(lg);
  let nachher = null, zustand = null;
  const idxA = path.join(dir, "byd_hvs_logger", "archiv", "index.json"), idxAVorher = fs.existsSync(idxA) ? fs.readFileSync(idxA) : null;
  if (ag) {
    fs.mkdirSync(path.dirname(idxA), { recursive: true });
    fs.writeFileSync(idxA, J(Array.from({ length: 30 }, (_, i) => ({ day: `2026-11-${String(i + 1).padStart(2, "0")}`, bm: [[10, 20, 30]] }))));
    await ha.callWS({ type: "config/entity_registry/update", entity_id: ag.entity_id, disabled_by: null });  // HA lädt den Eintrag nach ~30 s neu
    const t0 = Date.now();
    while (Date.now() - t0 < 90000 && !((zustand = (await ha.callWS({ type: "get_states" })).find((z) => z.entity_id === ag.entity_id)) && zustand.state === "0.33")) await sleep(2000);
    await laden();
    nachher = await ev(lg);
    if (idxAVorher) fs.writeFileSync(idxA, idxAVorher); else fs.rmSync(idxA);
    await ha.callWS({ type: "config/entity_registry/update", entity_id: ag.entity_id, disabled_by: "user" });
    // wieder aus: HA lädt den Eintrag erneut neu – abwarten, sonst fällt das Neuladen in die Prüfungen danach
    const t1 = Date.now();
    while (Date.now() - t1 < 90000 && (await ha.callWS({ type: "get_states" })).some((z) => z.entity_id === ag.entity_id)) await sleep(2000);
    await sleep(5000);
    await laden();
  }
  const A = zustand ? zustand.attributes : {};
  check("„Ausgleich aufgeholt“: Wert aus dem Tagesarchiv 0,33 Ah, Modul 1/1, je Modul und Tage wie gerechnet (B-095)",
    !!zustand && zustand.state === "0.33" && A.unit_of_measurement === "Ah" && A.turm === 1 && A.modul === 1 && A.bis === "2026-11-30"
    && J(A.module_ah_30) === J([[0.33, 0, -0.33]]) && J(A.module_ah_7) === J([[0.08, 0, -0.08]]) && J(A.tage_30) === J([30]) && !("state_class" in A),
    J(zustand && { state: zustand.state, ...A }));
  check("„Ausgleich aufgeholt“: Karte rechnet daraus Modul 1 = +0,33 Ah (30 Tage), 30 Tage gezählt (B-095)",
    !!nachher && !!nachher.g && nachher.g.v30 === 0.33 && nachher.g.v7 === 0.08 && nachher.g.d30 === 30 && nachher.g.bis === "2026-11-30", J(nachher && nachher.g));
  check("„Ausgleich aufgeholt“: in 2.0 ab Werk aus; Karte findet ihn erst aktiviert (B-095)", !!ag && ag.disabled_by === "integration" && !vorher.s && !!nachher && nachher.id === ag.entity_id && nachher.s,
    J({ registry: ag && [ag.entity_id, ag.disabled_by], vorher, nachher }));
}
// B-096/B-097 (ab v1.52.1, Integration 1.3.1): Sensor „Rückstand je Modul“ (experimentell, ab Werk aus). Er rechnet stündlich aus
// dem Recorder, aber nur aktiviert; den Stand hält er in .storage/byd_hvs_manager.modul_soc. Für einen echten Wert
// legt der Test dort einen Stand aus erfundenen Daten an (dev/modul_soc_stand.py: 1 Turm, 3 Module, Rückstand 0 / +0,5 /
// −0,3 Ah) und aktiviert den Sensor: Beim Neuladen liest 2.0 den Stand, Sensor und Karte zeigen ihn – vor dem ersten Lauf
// (120 s nach dem Laden). Danach läuft der erste Lauf wirklich gegen den Recorder des Wegwerf-HA (ohne Fehler, Diagnose
// ohne Messwerte). B-097: Der Sensor nennt die Turmnummer je Listenplatz (`tuerme`), ob er rechnet und warum ein Turm
// kein Ergebnis hat; die Karte zeigt dann „noch offen“ / „keine Daten“ statt nichts (hier an Turm 9, den es nicht gibt).
// Hinweis wie oben: Danach bleibt der Sensor „vom Nutzer“ aus.
{
  const ml = (await ha.callWS({ type: "config/entity_registry/list" })).find((e) => e.platform === "byd_hvs_manager" && e.unique_id.endsWith("_modul_rueckstand"));
  const lg = `(() => { const c = document.createElement("akku-zellen-card"); c._hass = document.querySelector("home-assistant").hass; const id = c._lgEnt("modul_rueckstand"); c._config = {};
    const m = (k) => (id && c._s(id) ? c._mlag(1, k) : null); const x = m(2); const vl = [1, 2, 3].map((k) => { const y = m(k), l = y && y.loss; return l ? { st: l.st, v: l.v, sub: c._mlagLossSub(l), tip: c._mlagLossTip(l) } : null; });
    return { id, s: !!c._s(id), m1: m(1), m2: x, wert: x ? c._mlagVal(x) : null, verlust: vl }; })()`;
  const vorher = await ev(lg);
  let nachher = null, zustand = null, gelaufen = null, diag = null, kein = null, takt = null;
  const datei = path.join(dir, ".storage", `${NEU}.modul_soc`), dateiVorher = fs.existsSync(datei) ? fs.readFileSync(datei) : null;
  const komp = process.env.KOMPONENTE || path.join(REPO, "custom_components", NEU);
  const stand = JSON.parse(execFileSync("python3", [path.join(REPO, "dev", "modul_soc_stand.py"), komp, String(Date.now() / 1000)], { encoding: "utf8" }));
  stand.zustand.towers["1"].verlust.erg = { r: [0.002, 0.05, 0.01], sd: [0.008, 0.009, 0.03], k: 0.9, status: ["keiner", "gelernt", "lernt"], n: 9, tage: 30 };
  if (ml) {
    fs.writeFileSync(datei, J({ version: 1, minor_version: 1, key: `${NEU}.modul_soc`, data: stand }));
    await ha.callWS({ type: "config/entity_registry/update", entity_id: ml.entity_id, disabled_by: null });  // HA lädt den Eintrag nach ~30 s neu
    const t0 = Date.now();
    while (Date.now() - t0 < 90000 && !((zustand = (await ha.callWS({ type: "get_states" })).find((z) => z.entity_id === ml.entity_id)) && zustand.state === "0.5")) await sleep(2000);
    await laden();
    nachher = await ev(lg);
    // B-134 (ab Akku-Zellen 0.51.2, 1.x 1.4.1): Der Stand ist alle 10 s abgefragt. Danach stellt die Zahl-Entität von 2.0 das
    // Intervall um (der Sensor vergisst den Abstand), und die Karte bekommt einen Sensor „lernt“ mit 120 s Abstand
    // (bis 80 s lernt er, B-135)
    const num = (await ha.callWS({ type: "config/entity_registry/list" })).find((e) => e.platform === NEU && e.unique_id.endsWith("_abfrage_s")).entity_id;
    const zst = async (id) => (await ha.callWS({ type: "get_states" })).find((z) => z.entity_id === id);
    const stelle = async (v) => { await ha.callWS({ type: "call_service", domain: "number", service: "set_value", service_data: { entity_id: num, value: v } }); await sleep(3000); };
    const karteAb = (ab) => ev(`(() => { const c = document.createElement("akku-zellen-card"), h = document.querySelector("home-assistant").hass, s = h.states["${ml.entity_id}"];
      const a = { ...s.attributes, status: [["lernt", "lernt", "lernt"]], widerstand_spruenge: [0], abfrage_abstand_s: [${J(ab)}] }; if (${ab === undefined}) { delete a.abfrage_abstand_s; delete a.abfrage_abstand_max_s; }
      c._hass = { ...h, states: { ...h.states, [s.entity_id]: { ...s, attributes: a } } }; c._config = {}; return { intervall: c._pollCur(), wert: c._mlagVal(c._mlag(1, 1)) }; })()`);
    const alt = Number((await zst(num)).state);
    takt = { vorher: zustand.attributes.abfrage_abstand_s, max: zustand.attributes.abfrage_abstand_max_s };
    await stelle(60); takt.danach = (await zst(ml.entity_id)).attributes.abfrage_abstand_s; takt.selten = await karteAb(120); takt.ohne = await karteAb(undefined); takt.gut = await karteAb(60);
    await stelle(20); takt.lang = await karteAb(120); await stelle(alt);
    // erster echter Lauf (120 s nach dem Neuladen): letzter_lauf neu, kein Fehler
    const t1 = Date.now();
    while (Date.now() - t1 < 180000) {
      const z = (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id === ml.entity_id);
      if (z && z.attributes.letzter_lauf && z.attributes.letzter_lauf !== stand.letzter_lauf) { gelaufen = z; break; }
      await sleep(3000);
    }
    kein = await ev(`(() => { const c = document.createElement("akku-zellen-card"); c._hass = document.querySelector("home-assistant").hass; c._config = {};
      const x = c._mlag(9, 1); return { x, wert: x ? c._mlagVal(x) : null }; })()`);
    diag = (await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${eintrag.entry_id}`)).json()).data.modul_rueckstand;
    await ha.callWS({ type: "config/entity_registry/update", entity_id: ml.entity_id, disabled_by: "user" });
    const t2 = Date.now();
    while (Date.now() - t2 < 90000 && (await ha.callWS({ type: "get_states" })).some((z) => z.entity_id === ml.entity_id)) await sleep(2000);
    await sleep(5000);
    if (dateiVorher) fs.writeFileSync(datei, dateiVorher); else fs.rmSync(datei, { force: true });
    await laden();
  }
  const A = zustand ? zustand.attributes : {};
  const nah = (ist, soll) => Array.isArray(ist) && ist.length === 1 && Array.isArray(ist[0]) && ist[0].length === soll.length
    && ist[0].every((x, i) => typeof x === "number" && Math.abs(x - soll[i]) <= 0.02);
  check("„Rückstand je Modul“: Stand aus dem Speicher – 0,5 Ah, Turm 1 Modul 2, je Modul 0 / +0,5 / −0,3, gemessen, Widerstand gelernt (B-096)",
    !!zustand && zustand.state === "0.5" && A.unit_of_measurement === "Ah" && A.turm === 1 && A.modul === 2 && nah(A.rueckstand_ah, [0, 0.5, -0.3])
    && J(A.status) === J([["gemessen", "gemessen", "gemessen"]]) && J(A.widerstand_bereit) === J([true]) && J(A.ah_zelle) === J([25])
    && A.fehler === null && !("state_class" in A) && J(A.tuerme) === J([1]) && A.rechnet === false && J(A.ohne_ergebnis) === "{}" && A.hinweis === null,
    J(zustand && { state: zustand.state, rueckstand_ah: A.rueckstand_ah, status: A.status, turm: A.turm, modul: A.modul, fehler: A.fehler, tuerme: A.tuerme, rechnet: A.rechnet, ohne: A.ohne_ergebnis, hinweis: A.hinweis }));
  // Dauerverlust (1.x 1.4.0): im Stand steht ein gelerntes Ergebnis, je Modul ein anderer Status
  check("„Rückstand je Modul“: Dauerverlust aus dem Speicher – keiner / 0,05 Ah am Tag gelernt / lernt (ohne Zahl); Diagnose nur Status und Zähler",
    J(A.verlust_status) === J([["keiner", "gelernt", "lernt"]]) && J(A.verlust_ah_tag) === J([[0, 0.05, null]]) && J(A.verlust_unsicherheit) === J([[0.008, 0.009, null]])
    && J(A.verlust_messungen) === "[9]" && J(A.verlust_tage) === "[30]" && J(A.verlust_grenze_ah_tag) === "[0.03]" && J(A.verlust_min) === J({ messungen: 5, tage: 21 })
    && J(A.ausgleich_ma) === "[59]" && !!diag && diag.tuerme.every((t) => Array.isArray(t.verlust_status) && typeof t.verlust_messungen === "number") && !/verlust_ah_tag|verlust_unsicherheit|ausgleich_ma/.test(J(diag)),
    J({ status: A.verlust_status, ah_tag: A.verlust_ah_tag, sd: A.verlust_unsicherheit, messungen: A.verlust_messungen, tage: A.verlust_tage, grenze: A.verlust_grenze_ah_tag, min: A.verlust_min, ma: A.ausgleich_ma }));
  check("„Rückstand je Modul“: Karte zeigt den Dauerverlust – Modul 2 mit 50 mAh am Tag, Modul 1 keinen, Modul 3 nach 30 Tagen und 9 Messungen „noch unklar“ (ab Akku-Zellen 0.51.1)",
    !!nachher && Array.isArray(nachher.verlust) && J(nachher.verlust.map((x) => x && x.st)) === J(["keiner", "gelernt", "lernt"]) && nachher.verlust[1].v === 50
    && /50/.test(nachher.verlust[1].sub) && /noch unklar/.test(nachher.verlust[2].sub) && nachher.verlust.every((x) => x.sub && x.tip && !/ml[._]loss|undefined|NaN/.test(x.sub + x.tip)),
    J(nachher && nachher.verlust));
  check("„Rückstand je Modul“: Karte zeigt Modul 2 mit +0,5 Ah ±Spanne, Modul 1 ausgeglichen (B-096)",
    !!nachher && !!nachher.m2 && nachher.m2.st === "gemessen" && Math.abs(nachher.m2.ah - 0.5) <= 0.02 && nachher.m2.sp > 0 && /Ah/.test(nachher.wert || "")
    && !!nachher.m1 && Math.abs(nachher.m1.ah) <= 0.02, J(nachher));
  check("„Rückstand je Modul“: Sensor nennt den Abstand der Abfragen, nach einer Änderung des Intervalls sofort offen (B-134)",
    !!takt && J(takt.vorher) === "[10]" && takt.max === 80 && J(takt.danach) === "[null]", J(takt && { vorher: takt.vorher, max: takt.max, danach: takt.danach }));
  check("„Rückstand je Modul“: Karte sagt bei 120 s „Abfrage zu selten“ (Intervall 60 s) bzw. „Auslesen zu lang“ (20 s), bei 60 s „lernt 0/100“ (B-134, B-135)",
    !!takt && takt.selten.intervall === 60 && /Abfrage zu selten/.test(takt.selten.wert) && takt.lang.intervall === 20 && /Auslesen zu lang/.test(takt.lang.wert)
    && /lernt 0\/100/.test(takt.ohne.wert) && /lernt 0\/100/.test(takt.gut.wert), J(takt && { selten: takt.selten, lang: takt.lang, ohne: takt.ohne, gut: takt.gut }));
  check("„Rückstand je Modul“: in 2.0 ab Werk aus; Karte findet ihn erst aktiviert (B-096)", !!ml && ml.disabled_by === "integration" && !vorher.s && !!nachher && nachher.id === ml.entity_id && nachher.s,
    J({ registry: ml && [ml.entity_id, ml.disabled_by], vorher: { id: vorher.id, s: vorher.s } }));
  check("„Rückstand je Modul“: erster Lauf gegen den Recorder ohne Fehler; Diagnose nur Status und Zähler (B-096)",
    !!gelaufen && gelaufen.attributes.fehler === null && !!diag && diag.sensor_aktiv === true && diag.fehler === null && diag.letzter_lauf === gelaufen.attributes.letzter_lauf
    && Array.isArray(diag.tuerme) && !/"ah"|rueckstand_ah|messwert|cell_voltages/.test(J(diag))
    && gelaufen.attributes.rechnet === false && Array.isArray(gelaufen.attributes.tuerme) && diag.rechnet === false && Array.isArray(diag.tuerme_gefunden)
    && !!diag.ohne_ergebnis && typeof diag.ohne_ergebnis === "object",
    J({ gelaufen: gelaufen && { letzter_lauf: gelaufen.attributes.letzter_lauf, fehler: gelaufen.attributes.fehler, status: gelaufen.attributes.status }, diag }));
  check("„Rückstand je Modul“: Turm ohne Ergebnis – Karte sagt „noch offen“ oder „keine Daten“ statt nichts (B-097)",
    !!kein && !!kein.x && kein.x.st === "kein" && ["none", "nomod", "nocell"].includes(kein.x.why) && /class="mgp"/.test(kein.wert || "") && !/undefined|ml\./.test(kein.wert || ""),
    J(kein));
}
// B-087 (ab v1.46.1): Die Akku-Steuerung erkennt 2.0 an seinen Entitäten und blendet „Alles zurücksetzen“ aus (der Knopf kennt
// nur die Automationen von 1.x). Gegenprobe: dieselbe Karte ohne die Entitäten von 2.0 zeigt ihn.
const rs20 = `(() => { const h = document.querySelector("home-assistant").hass, mk = (hh) => { const c = document.createElement("akku-steuerung-card"); c._hass = hh; return c._rs20(); };
  const ohne = Object.fromEntries(Object.entries(h.entities).filter(([, e]) => e.platform !== "byd_hvs_manager"));
  return { mit: mk(h), ohne: mk({ ...h, entities: ohne }), zahl: Object.keys(h.entities).length - Object.keys(ohne).length }; })()`;
const r20 = await ev(rs20);
check("Akku-Steuerung erkennt 2.0, „Alles zurücksetzen“ ausgeblendet; ohne 2.0 nicht (B-087)", r20.mit === true && r20.ohne === false && r20.zahl > 0, J(r20));
// … und holt ihre Daten wirklich dort: Tagesarchiv-Index über den eigenen Weg der Karte (_rpBase/_apiGet, mit Anmeldung)
const idx = path.join(dir, "byd_hvs_logger", "archiv", "index.json"), idxVorher = fs.existsSync(idx) ? fs.readFileSync(idx) : null;
fs.mkdirSync(path.dirname(idx), { recursive: true });
fs.writeFileSync(idx, J([{ day: "2026-01-02", ml: [[-1, 0]], msoc: 5 }]));
const abruf = `(async () => { const c = document.createElement("akku-zellen-card"); c._hass = document.querySelector("home-assistant").hass; c._config = {};
  const base = c._rpBase(); try { const r = await c._apiGet(base + "/index.json"); return { base, tage: (r || []).map((e) => e.day) }; } catch (e) { return { base, fehler: String(e && (e.status_code || e.message || e.error || e)) }; } })()`;
const ab = await ev(abruf);
check("Karte holt das Tagesarchiv bei 2.0 (/api/byd_hvs_manager/archiv/…)", ab.base === "byd_hvs_manager/archiv" && J(ab.tage) === J(["2026-01-02"]), J(ab));
if (idxVorher) fs.writeFileSync(idx, idxVorher); else fs.rmSync(idx, { force: true });
// gezählt wird der import(…): die Seite nennt die Adresse ein zweites Mal in ihrer Fehlermeldung
const imIndex = async () => (await (await fetch(URL0 + "/")).text()).split("import(").filter((z) => z.startsWith(`"/${NEU}/`) && z.includes(LADER)).length; // unter jedem Pfad
check("Lader genau einmal im Frontend", (await imIndex()) === 1, String(await imIndex()));

// Z-007: Aufräum-Liste (Optionen → „aufraeumen“) nennt das Karten-Paket von 1.x erst, wenn ein Browser dessen Lader gemeldet hat
const aufraeumListe = async () => {
  let f = await ha.api("/api/config/config_entries/options/flow", { handler: eintrag.entry_id });
  f = await ha.api(`/api/config/config_entries/options/flow/${f.flow_id}`, { next_step_id: "aufraeumen" });
  await ha.fetchWithAuth(`/api/config/config_entries/options/flow/${f.flow_id}`, { method: "DELETE" });
  return ((f.description_placeholders || {}).liste) || "";
};
const KP = /Karten-Paket von 1\.x|Card package from 1\.x/;
const l0 = await aufraeumListe();
check("ohne Lader von 1.x: Aufräum-Liste ohne Karten-Paket (Z-007)", l0.length > 0 && !KP.test(l0), l0.slice(0, 120));
// Der Befehl nimmt nur eine Versionsnummer an (kommt aus dem Browser, auch von Nicht-Admins)
const wsFehler = async (m) => { try { await ha.callWS({ type: `${NEU}/karten_1x`, ...m }); return "angenommen"; } catch (e) { return (e && e.code) || "Fehler"; } };
const abgelehnt = [await wsFehler({ paket: "1.50" }), await wsFehler({ paket: "1.50.0; x" }), await wsFehler({ paket: "1.50.0", url: "http://x" }), await wsFehler({})];
check("karten_1x: falsche Eingaben abgelehnt (keine Adresse, nur x.y.z)", abgelehnt.every((x) => x !== "angenommen"), J(abgelehnt));
check("karten_1x: danach weiter ohne Karten-Paket in der Liste", !KP.test(await aufraeumListe()));

// 3) S-2: dieselben Karten zusätzlich als Ressource (1.x-Weg), mit Marke in der Klasse
const www = path.join(dir, "www", "karten-alt");
fs.mkdirSync(www, { recursive: true });
for (const f of fs.readdirSync(FRONT).filter((n) => n.endsWith(".js"))) {
  let t = fs.readFileSync(path.join(FRONT, f), "utf8");
  if (f === "akku-zellen-card.js") t = t.replace("class AkkuZellenCard extends HTMLElement {", 'class AkkuZellenCard extends HTMLElement {\n  static __quelle = "ressource";');
  // so wie der Lader von 1.x ab v1.49.0 (B-089): Er meldet die Paketversion von 1.x im globalen Objekt
  if (f === LADER) t += '\nglobalThis.HA_BYD_LOGGER = { paket: "1.50.0", url: import.meta.url };\n';
  fs.writeFileSync(path.join(www, f), t);
}
for (const r of await ha.callWS({ type: "lovelace/resources" })) if (r.url.includes("karten-alt")) await ha.callWS({ type: "lovelace/resources/delete", resource_id: r.id });
const res = await ha.callWS({ type: "lovelace/resources/create", res_type: "module", url: `/local/karten-alt/${LADER}?v=test-${Date.now()}` });
await laden();
const sieger = await ev(quelle);
const geladen = await ev(`performance.getEntriesByType("resource").filter((e) => e.name.includes("/local/karten-alt/akku-zellen-card.js")).map((e) => e.responseStatus)`);
check("Ressource wirklich geladen (sonst sagt S-2 nichts)", Array.isArray(geladen) && geladen.includes(200), J(geladen));
check(`mit Ressource: alle ${KARTEN.length} Elemente definiert`, (await ev(definiert)) === KARTEN.length, String(await ev(definiert)));
console.log(`   S-2: Es gewinnt die Fassung aus: ${sieger}`);
check("S-2: Integration gewinnt vor der Ressource", sieger === "integration", sieger);
check("mit Ressource: Reiter „Energiefluss“ hängt im Dashboard (Z-057)", (await ev(`customElements.get("ll-strategy-dashboard-byd-akku").generate({ type: "custom:byd-akku" }, document.querySelector("home-assistant").hass).then((o) => o.views[0].cards[0].tabs[0].card.type)`)) === "custom:pv-energiefluss-card");
const banner2 = konsole.filter((z) => /AKKU-ZELLEN-CARD/.test(z)).length;
check("beide Fassungen laufen, nur eine wird definiert", banner2 === 2, `Banner „AKKU-ZELLEN-CARD“ ${banner2}×`);
check("mit Ressource: Kartenauswahl ohne doppelte Einträge", !(await ev(doppelteAuswahl)).length, J(await ev(doppelteAuswahl)));
const vz2 = await ev(verZeile);
check("mit Lader von 1.x (ab v1.49.0) daneben: Akku-Info ohne Paketversion von 1.x, Meldung abgefangen und gemerkt (B-089, Z-007)", vz2.g === "undefined" && /^Akku-Zellen \d+\.\d+\.\d+$/.test(vz2.zeile) && vz2.alt === "1.50.0", J(vz2));
const fehler2 = konsole.filter((z) => /^(Ausnahme|error)/.test(z) && !/websocket|favicon|Failed to load resource/i.test(z));
check("mit Ressource: keine Fehler in der Konsole", !fehler2.length, fehler2.slice(0, 3).join(" | "));
// Z-007: Der Lader von 2.0 hat die Paketversion an die Integration gemeldet (3 s nach dem Abfangen)
let l1 = "";
for (let i = 0; i < 30 && !KP.test(l1); i++) { l1 = await aufraeumListe(); if (!KP.test(l1)) await sleep(1000); }
const stand1x = stand.version ? new RegExp(`(Stand|as of) ${stand.version.replace(/\./g, "\\.")}`) : null;
check("Z-007: Aufräum-Liste nennt das Karten-Paket von 1.x mit Fassung 1.50.0 und dem Stand der Kopie",
  KP.test(l1) && /(Fassung|version) 1\.50\.0/.test(l1) && (!stand1x || stand1x.test(l1)) && !/neuer als|newer than/.test(l1) && !/karten-alt|127\.0\.0\.1|http/.test(l1),
  (l1.match(/\*\*(Karten-Paket|Card package)[^]*?(?=\n\n)/) || [l1.slice(-300)])[0]);

// aufräumen: Ressource weg, Kopie weg
await ha.callWS({ type: "lovelace/resources/delete", resource_id: res.id });
fs.rmSync(www, { recursive: true, force: true });

// 3b) Z-202: Karten von 1.x einzeln unter Ressourcen (wie beim Umzug von Hand eingetragener Karten), ohne die Lade-Datei von 1.x: Fenster „Paket“ grau
const EINZELN = ["akku-zellen", "akku-steuerung"], ids1 = [];
for (const k of EINZELN) {
  fs.mkdirSync(path.join(dir, "www", k), { recursive: true });
  const alt = fs.readFileSync(path.join(FRONT, `${k}-card.js`), "utf8").replace(/const (AZ|AKS)_VERSION = "[^"]*"/, 'const $1_VERSION = "0.1.0"');
  if (!alt.includes('_VERSION = "0.1.0"')) check(`${k}: Fassung für den Test ersetzt`, false);
  fs.writeFileSync(path.join(dir, "www", k, `${k}-card.js`), alt);
  ids1.push((await ha.callWS({ type: "lovelace/resources/create", res_type: "module", url: `/local/${k}/${k}-card.js?v=0.1.0` })).id);
}
await laden();
await ev(`(() => { const c = document.createElement("akku-zellen-card"); c.setConfig({ type: "custom:akku-zellen-card" }); c.hass = document.querySelector("home-assistant").hass; document.body.append(c); globalThis.__pk = c; c._openPk(); })()`);
const pkText = await bis(`(() => { const R = [__pk.shadowRoot, document]; for (const r of R) { const d = r && [...r.querySelectorAll(".pkd")].find((x) => x.querySelector(".pksum")); if (!d) continue;
  const z = [...d.querySelectorAll("tr")].map((x) => [x.className, x.querySelector("b")?.textContent, x.querySelector(".pks")?.textContent]).filter((x) => x[2]);
  const kopf = [...d.querySelectorAll(".pksum")].map((x) => [x.className, x.textContent]); if (kopf.some((x) => /Ressourcen|Resources/.test(x[1]))) return { kopf, z }; } return null; })()`, 40000);
const doppelt = (pkText?.z || []).filter((x) => /zweimal geladen|loaded twice/.test(x[2]));
check("Karten von 1.x einzeln eingetragen: Fenster „Paket“ grau statt orange, Hinweis nennt die zwei Dateien (Z-202)", doppelt.length === 2 && doppelt.every((x) => /info/.test(x[0]))
  && pkText.kopf.some((x) => /pk1x/.test(x[0]) && EINZELN.every((k) => x[1].includes(`${k}-card.js`))) && !pkText.z.some((x) => /mehrfach geladen|more than once/.test(x[2])), J(pkText).slice(0, 900));
for (const i of ids1) await ha.callWS({ type: "lovelace/resources/delete", resource_id: i });
for (const k of EINZELN) fs.rmSync(path.join(dir, "www", k), { recursive: true, force: true });

// 4) Entladen nimmt den Lader aus dem Frontend, Laden bringt ihn genau einmal zurück
await ha.callWS({ type: "config_entries/disable", entry_id: eintrag.entry_id, disabled_by: "user" });
await sleep(3000);
check("deaktiviert: Lader nicht mehr im Frontend", (await imIndex()) === 0, String(await imIndex()));
await ha.callWS({ type: "config_entries/disable", entry_id: eintrag.entry_id, disabled_by: null });
for (let i = 0; i < 30; i++) { if ((await ha.callWS({ type: "config_entries/get", domain: NEU }))[0].state === "loaded") break; await sleep(1000); }
check("wieder aktiv: Lader genau einmal im Frontend", (await imIndex()) === 1, String(await imIndex()));
await send("Page.close").catch(() => {});
ws.close(); ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
