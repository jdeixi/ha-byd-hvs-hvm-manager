// Schreibender Zugang NUR zum Wegwerf-HA 2.0 auf diesem Rechner (dev/wegwerf_ha.sh). Legt beim ersten Mal einen Testbenutzer an.
import fs from "node:fs"; import path from "node:path"; import crypto from "node:crypto";
const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200";  // zweiter Wegwerf-HA: HA_TEST_URL setzen
const post = (p, b, t) => fetch(URL0 + p, { method: "POST", headers: { ...(typeof b === "string" ? { "Content-Type": "application/x-www-form-urlencoded" } : { "Content-Type": "application/json" }), ...(t ? { Authorization: `Bearer ${t}` } : {}) }, body: typeof b === "string" ? b : JSON.stringify(b) });
export async function haTest(dir) {
  const f = path.join(dir, "testzugang.json");
  if (!fs.existsSync(f)) {
    const r = await (await post("/api/onboarding/users", { client_id: URL0 + "/", name: "Test", username: "test", password: crypto.randomUUID(), language: "de" })).json();
    const t = await (await post("/auth/token", `grant_type=authorization_code&code=${r.auth_code}&client_id=${encodeURIComponent(URL0 + "/")}`)).json();
    fs.writeFileSync(f, JSON.stringify(t), { mode: 0o600 });
    for (const s of ["core_config", "analytics"]) await post(`/api/onboarding/${s}`, {}, t.access_token);
    await post("/api/onboarding/integration", { client_id: URL0 + "/", redirect_uri: URL0 + "/" }, t.access_token);
  }
  const rt = JSON.parse(fs.readFileSync(f)).refresh_token;
  // Ein Zugangs-Token gilt 30 Minuten; für REST nach 20 Minuten ein neues holen (die WebSocket-Verbindung bleibt angemeldet)
  let token, seit = 0;
  const frisch = async () => {
    if (Date.now() - seit > 20 * 60e3) {
      token = (await (await post("/auth/token", `grant_type=refresh_token&refresh_token=${rt}&client_id=${encodeURIComponent(URL0 + "/")}`)).json()).access_token;
      seit = Date.now();
    }
    return token;
  };
  await frisch();
  const ws = new WebSocket(URL0.replace("http", "ws") + "/api/websocket"), wait = new Map();
  let id = 0;
  await new Promise((ok, no) => {
    ws.onmessage = (e) => {
      const m = JSON.parse(e.data);
      if (m.type === "auth_required") ws.send(JSON.stringify({ type: "auth", access_token: token }));
      else if (m.type === "auth_ok") ok(); else if (m.type === "auth_invalid") no(new Error("auth"));
      else if (wait.has(m.id)) { const p = wait.get(m.id); wait.delete(m.id); m.success ? p[0](m.result) : p[1](Object.assign(new Error(m.error.message), m.error)); }
    };
    ws.onerror = no;
  });
  return {
    callWS: (c) => new Promise((ok, no) => { wait.set(++id, [ok, no]); ws.send(JSON.stringify({ id, ...c })); }),
    fetchWithAuth: async (p, o = {}) => fetch(URL0 + p, { ...o, headers: { ...o.headers, Authorization: `Bearer ${await frisch()}` } }),
    api: async (p, b) => (await post(p, b, await frisch())).json(), close: () => ws.close(),
  };
}

/* Kennung der Logbuch-Zeilen (Z-183): byd_hvs_manager/logbuch gegen logbook/get_events, zugeordnet über Entität und genau gleiche Zeit.
   Nicht auf 1 ms gerundet: 2.0 schreibt oft mehrere Zeilen in derselben Millisekunde.
   Jede Zeile von 2.0 hat genau einen Eintrag, Zeilen von 1.x und anderen keinen. Gibt [{ art, reserve, message }] zurück. */
export async function kennungen(ha, check, seit, ids) {
  const D = "byd_hvs_manager", J = JSON.stringify;
  // Der Recorder schreibt nur alle paar Sekunden: warten, bis beide Antworten zur selben Datenbank gehören
  let zeilen = [], arten = [];
  for (let i = 0; i < 3; i++) {
    await new Promise((r) => setTimeout(r, 7000));
    zeilen = (await ha.callWS({ type: "logbook/get_events", start_time: seit, entity_ids: ids })).filter((e) => e.message);
    arten = (await ha.callWS({ type: `${D}/logbuch`, start_time: seit, entity_ids: ids })).eintraege;
    if (zeilen.filter((e) => e.domain === D).length === arten.length) break;
  }
  const passt = (e) => arten.filter((a) => a.entity_id === e.entity_id && a.when === e.when);
  const unsere = zeilen.filter((e) => e.domain === D), fremde = zeilen.filter((e) => e.domain !== D);
  check(`Kennung: jede der ${unsere.length} Zeilen von 2.0 hat genau eine`, unsere.length > 0 && unsere.every((e) => passt(e).length === 1) && arten.length === unsere.length,
    J({ arten: arten.length, ohne: unsere.filter((e) => passt(e).length !== 1).slice(0, 5) }));
  check(`Kennung: ${fremde.length} Zeilen anderer Herkunft ohne`, fremde.every((e) => passt(e).length === 0));
  const ms = unsere.map((e) => `${e.entity_id}|${Math.round(e.when * 1000)}`);
  console.log(`  (${ms.length - new Set(ms).size} Zeilen teilen sich die Millisekunde mit einer anderen)`);
  check("Kennung: nur bekannte Arten", arten.every((a) => ["warnung", "haette", "eingriff", "info"].includes(a.art)), J([...new Set(arten.map((a) => a.art))]));
  const fehler = await ha.callWS({ type: `${D}/logbuch`, start_time: "gestern", entity_ids: ids }).then(() => "", (e) => e.code);
  const leer = await ha.callWS({ type: `${D}/logbuch`, start_time: seit, entity_ids: [] });
  check("Kennung: falsche Zeit gibt einen Fehler, ohne Entitäten kommt nichts", fehler === "invalid_start_time" && J(leer) === '{"eintraege":[]}', J({ fehler, leer }));
  return unsere.map((e) => ({ art: (passt(e)[0] || {}).art, reserve: (passt(e)[0] || {}).reserve, message: e.message }));
}

/* Was die mitgelieferte Karte „Akku-Steuerung“ im Prüfstand zählt (1.x B-201): ihr eigener Code (Kennungen holen, zuordnen, einordnen) mit den
   Antworten dieses Home Assistant. defs = [{ k, mode, on? }] wie in der Karte. Gibt je k { did, would, warn } zurück, einmal mit dem echten Wortlaut
   und einmal mit unkenntlichen Meldungen (nur: gleiche Zahlen heißt, die Kennung entscheidet und nicht der Wortlaut). */
export async function karteZaehlt(ha, seit, defs) {
  const vm = await import("node:vm"), D = "byd_hvs_manager", ids = defs.flatMap((d) => (d.on ? [d.mode, d.on] : [d.mode]));
  const F = new URL(`../custom_components/${D}/frontend/akku-steuerung-card.js`, import.meta.url);
  class El { attachShadow() { return {}; } addEventListener() {} }
  const speicher = { getItem: () => null, setItem() {}, removeItem() {} };
  const w = { HTMLElement: El, customElements: { define() {}, get() {}, whenDefined: () => new Promise(() => {}) }, console: { ...console, info() {} },
    setTimeout, clearTimeout, setInterval: () => 0, clearInterval() {}, addEventListener() {}, location: { pathname: "/", hash: "" }, navigator: { language: "de" },
    document: { addEventListener() {}, createElement: () => ({ style: {} }) }, localStorage: speicher, sessionStorage: speicher, performance: { getEntriesByType: () => [] }, Intl, Date };
  w.window = w; w.globalThis = w; w.self = w; vm.createContext(w);
  vm.runInContext(fs.readFileSync(F, "utf8") + "\n;globalThis.__N = { K: AkkuSteuerungCard, aksRevScan, aksLogArt, aksLogMerge };", w);
  const N = w.__N, at = (e) => (typeof e.when === "number" ? e.when * 1000 : Date.parse(e.when));
  const h = { config: await ha.callWS({ type: "get_config" }), callWS: ha.callWS };
  let zeilen = [], arten = [];
  for (let i = 0; i < 3; i++) {  // der Recorder schreibt nur alle paar Sekunden
    await new Promise((r) => setTimeout(r, 7000));
    zeilen = (await ha.callWS({ type: "logbook/get_events", start_time: seit, entity_ids: ids })).sort((x, y) => at(x) - at(y));
    arten = await N.aksLogArt(h, seit, ids);
    if (arten && zeilen.filter((e) => e.message && e.domain === D).length === arten.length) break;
  }
  const zahl = (rows) => Object.fromEntries(Object.entries(N.aksRevScan(N.aksLogMerge(rows, arten, at), defs, Date.parse(seit)))
    .map(([k, R]) => [k, { did: R.did.length, would: R.would.length, warn: R.warn.length }]));
  return { fragt: N.K.prototype._fbm20.call({ _hass: h }), echt: zahl(zeilen.map((e) => ({ ...e }))), nur: zahl(zeilen.map((e) => (e.message ? { ...e, message: "…" } : { ...e }))) };
}
