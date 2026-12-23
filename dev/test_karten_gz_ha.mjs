// Prüfung im Wegwerf-HA 2.0 (Z-090): Karten gehen gepackt (gzip) über die Leitung, ohne dass sich an ihnen etwas ändert.
//   NEU_KOPIE=1 sh dev/wegwerf_ha.sh <Ordner> start mit-alt ; node dev/test_einrichten.mjs <Ordner>
//   sh dev/chrome.sh start ; node dev/test_karten_gz_ha.mjs <Ordner> ; sh dev/chrome.sh stop
// NEU_KOPIE=1: Die Integration liegt als beschreibbare Kopie in <Ordner>/custom_components (wie bei einer echten
// Installation), sonst kann 2.0 keine .gz anlegen. Prüft:
// 1) Nach dem Start liegt zu jeder Karte ab 1 KB eine .gz, die genau die .js enthält.
// 2) Mit „Accept-Encoding: gzip“ kommt sie gepackt (Content-Encoding gzip, Typ JavaScript), ohne kommt die .js ungepackt.
// 3) Chrome lädt alle Karten gepackt (übertragen < entpackt), alle Elemente sind definiert, keine Fehler in der Konsole.
// 4) Update über den Ordner: eine alte .gz (andere Fassung), eine kaputte, eine verwaiste und eine Zwischendatei –
//    nach dem Neustart ist keine alte Fassung mehr zu bekommen, die .gz sind neu und passend.
import fs from "node:fs";
import path from "node:path";
import http from "node:http";
import zlib from "node:zlib";
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CPORT = process.env.CHROME_PORT || "9350";
const CONTAINER = process.env.HA_CONTAINER || "zwei-null-ha";
const NEU = "byd_hvs_manager", BASIS = `/${NEU}/frontend`, LADER = "ha-byd-hvs-hvm-logger.js";
const KARTEN = ["akku-zellen-card", "akku-steuerung-card", "akku-bilanz-card", "pv-statistik-card", "mppt-heatmap-card",
  "sonnen-vorschau-card", "reiter-card", "daten-import-card", "reiter-neo-card", "akku-neo-card", "pv-statistik-neo-card",
  "ll-strategy-dashboard-byd-akku", "pv-energiefluss-card", "haus-verbraucher-card",
  "haus-grundlast-card", "pv-ertrag-card", "fbm-dashboard-editor", "pv-einstrahlung-neo3-card", "pv-einstrahlung-neo3-editor",
  "akku-neo3-card", "akku-steuerung-neo3-card", "reiter-neo3-card", "ll-strategy-dashboard-byd-akku-neo3"];
const dir = process.argv[2];
if (!dir) { console.error("Ordner fehlt"); process.exit(2); }
const FRONT = path.join(dir, "custom_components", NEU, "frontend");

let ok = 0, fail = 0;
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} ${name}${info !== "" ? `  (${info})` : ""}`); return cond; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const J = (x) => JSON.stringify(x);

let ha;
async function verbinden() {
  for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 180) process.exit(2); await sleep(1000); }
  ha = await haTest(dir);
  for (let i = 0; i < 120; i++) { if ((await ha.callWS({ type: "get_config" })).state === "RUNNING") break; await sleep(1000); }
  await sleep(3000);
}
// Roh über node:http (fetch entpackt von selbst): Kopfzeilen und Bytes so, wie sie über die Leitung gehen
const roh = (p, kopf = {}) => new Promise((res, rej) => {
  const u = new URL(URL0 + p);
  const q = http.get({ host: u.hostname, port: u.port, path: u.pathname + u.search, headers: kopf, timeout: 20000 }, (r) => {
    const teile = []; r.on("data", (d) => teile.push(d)); r.on("end", () => res({ status: r.statusCode, h: r.headers, body: Buffer.concat(teile) }));
  });
  q.on("timeout", () => q.destroy(new Error(`Zeitüberschreitung ${p}`))); q.on("error", rej);
});
const jsListe = () => fs.readdirSync(FRONT).filter((n) => n.endsWith(".js") && fs.statSync(path.join(FRONT, n)).size >= 1024).sort();
const gzListe = () => fs.readdirSync(FRONT).filter((n) => n.endsWith(".gz")).sort();
const passt = (n) => { try { return Buffer.compare(zlib.gunzipSync(fs.readFileSync(path.join(FRONT, n + ".gz"))), fs.readFileSync(path.join(FRONT, n))) === 0; } catch { return false; } };
const warteGz = async (ms = 90000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { if (J(gzListe()) === J(jsListe().map((n) => n + ".gz"))) return true; await sleep(1000); } return false; };

await verbinden();
const ver = (await ha.callWS({ type: "get_config" })).version;
const eintrag = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
if (!check("2.0 läuft (sonst erst test_einrichten.mjs)", eintrag && eintrag.state === "loaded", eintrag ? eintrag.state : "kein Eintrag")) process.exit(1);
if (!check("Integration als beschreibbare Kopie (NEU_KOPIE=1)", fs.existsSync(path.join(FRONT, LADER)), FRONT)) process.exit(1);
const stand = JSON.parse(fs.readFileSync(path.join(FRONT, "stand.json"), "utf8"));
console.log(`HA ${ver}, Karten aus ${stand.tag || stand.commit.slice(0, 7)}`);

// 1) .gz angelegt und passend
check("zu jeder Karte ab 1 KB eine .gz", await warteGz(), `js ${jsListe().length}, gz ${gzListe().length}`);
const falsch = jsListe().filter((n) => !passt(n));
check("jede .gz enthält genau ihre .js", !falsch.length, falsch.join(", "));
check("keine Zwischendatei übrig", !fs.readdirSync(FRONT).some((n) => n.startsWith(".packen-")));
const roh0 = jsListe().reduce((s, n) => s + fs.statSync(path.join(FRONT, n)).size, 0), gz0 = gzListe().reduce((s, n) => s + fs.statSync(path.join(FRONT, n)).size, 0);
console.log(`   ${(roh0 / 1e6).toFixed(2)} MB → ${(gz0 / 1e6).toFixed(2)} MB gepackt`);

// 2) Ausliefern: gepackt nur, wenn der Browser es annimmt
const pruefeDatei = async (n, wo = "") => {
  const js = fs.readFileSync(path.join(FRONT, n));
  const g = await roh(`${BASIS}/${n}?v=1`, { "Accept-Encoding": "gzip, deflate, br" });
  const gOk = g.status === 200 && g.h["content-encoding"] === "gzip" && /javascript/.test(g.h["content-type"] || "")
    && Buffer.compare(zlib.gunzipSync(g.body), js) === 0 && g.body.length < js.length;
  const p = await roh(`${BASIS}/${n}?v=1`, { "Accept-Encoding": "identity" });
  const pOk = p.status === 200 && !p.h["content-encoding"] && /javascript/.test(p.h["content-type"] || "") && Buffer.compare(p.body, js) === 0;
  return { n, gOk, pOk, g: [g.status, g.h["content-encoding"], g.h["content-type"], g.h.vary, g.body.length], p: [p.status, p.h["content-encoding"] || "-", p.body.length], wo };
};
const alle = await Promise.all(jsListe().map((n) => pruefeDatei(n)));
check("mit „Accept-Encoding: gzip“: gepackt, Typ JavaScript, entpackt gleich der .js", alle.every((x) => x.gOk), J(alle.filter((x) => !x.gOk).slice(0, 2)));
check("ohne: ungepackt, byte-gleich", alle.every((x) => x.pOk), J(alle.filter((x) => !x.pOk).slice(0, 2)));
const st = alle.find((x) => x.n === "akku-steuerung-card.js");
console.log(`   akku-steuerung-card.js: gepackt ${J(st.g)}, ungepackt ${J(st.p)}`);
const klein = fs.readdirSync(FRONT).filter((n) => n.endsWith(".js") && fs.statSync(path.join(FRONT, n)).size < 1024);
for (const n of klein) { const p = await roh(`${BASIS}/${n}`, { "Accept-Encoding": "gzip" }); check(`kleine Datei ${n} ungepackt`, p.status === 200 && !p.h["content-encoding"], J([p.status, p.h["content-encoding"]])); }

// 3) Chrome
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
await send("Page.enable"); await send("Runtime.enable"); await send("Network.enable"); await send("Network.setCacheDisabled", { cacheDisabled: true });
const rt = JSON.parse(fs.readFileSync(path.join(dir, "testzugang.json"))).refresh_token;
await send("Page.addScriptToEvaluateOnNewDocument", { source: `try { localStorage.setItem("hassTokens", ${J(J({ access_token: "", token_type: "Bearer", expires_in: 1800, expires: 0, hassUrl: URL0, clientId: URL0 + "/", refresh_token: rt }))}); } catch (e) {}` });
const definiert = `(${J(KARTEN)}).filter((k) => customElements.get(k)).length`;
if (!(await ha.callWS({ type: "lovelace/dashboards/list" })).some((d) => d.url_path === "test-gz"))
  await ha.callWS({ type: "lovelace/dashboards/create", url_path: "test-gz", title: "Test gz", mode: "storage", require_admin: false, show_in_sidebar: false });
await ha.callWS({ type: "lovelace/config/save", url_path: "test-gz", config: { views: [{ title: "Test", cards: [{ type: "custom:akku-zellen-card" }, { type: "markdown", content: "Test" }] }] } });
// (ohne Akku-Steuerung: die braucht mode_entity; HA 2024.11 schreibt den Einrichtungsfehler der Karte in die Konsole)
const laden = async () => { konsole = []; await send("Page.navigate", { url: `${URL0}/test-gz/0` }); await bis(`document.readyState === "complete" && location.pathname.startsWith("/test-gz")`); await bis(`${definiert} === ${KARTEN.length}`); await sleep(4000); };
const geholt = `performance.getEntriesByType("resource").filter((e) => e.name.includes("${BASIS}/") && /\\.js(\\?|$)/.test(e.name))
  .map((e) => ({ n: e.name.split("${BASIS}/")[1].split("?")[0], ueber: e.encodedBodySize, ganz: e.decodedBodySize }))`;
const browser = async (wo) => {
  await laden();
  check(`${wo}: alle ${KARTEN.length} Elemente definiert`, (await ev(definiert)) === KARTEN.length, String(await ev(definiert)));
  const fehler = konsole.filter((z) => /^(Ausnahme|error)/.test(z) && !/websocket|favicon|Failed to load resource/i.test(z));
  check(`${wo}: keine Fehler in der Konsole`, !fehler.length, fehler.slice(0, 3).join(" | "));
  const g = (await ev(geholt)).filter((x) => x.ganz >= 1024);
  const ueber = g.reduce((s, x) => s + x.ueber, 0), ganz = g.reduce((s, x) => s + x.ganz, 0);
  check(`${wo}: Chrome holt die Karten gepackt (übertragen < 40 % von entpackt)`, g.length >= 10 && g.every((x) => x.ueber > 0 && x.ueber < x.ganz) && ueber < ganz * 0.4,
    `${g.length} Dateien, ${(ganz / 1e6).toFixed(2)} MB → ${(ueber / 1e6).toFixed(2)} MB`);
  const k = await ev(`(() => { const c = document.querySelector("home-assistant"); return !!c; })()`);
  return k;
};
await browser("Chrome");

// 4) Update über den Ordner mit alten Resten, dann Neustart. Geschrieben wird im Container: Schreibt der Mac in den
// eingebundenen Ordner, sieht HA dort eine Zeit lang die alte Dateigröße (Docker Desktop) und die Antwort bleibt hängen.
const A = "akku-bilanz-card.js", B = "pv-statistik-card.js", C = "reiter-card.js";
execFileSync("docker", ["exec", CONTAINER, "python3", "-c", [
  "import gzip, pathlib", `f = pathlib.Path("/config/custom_components/${NEU}/frontend")`,
  `(f / "${A}.gz").write_bytes(gzip.compress(b"// alte Fassung\\nthrow new Error('ALTE FASSUNG');\\n" * 50))`,
  `(f / "${B}.gz").write_bytes(bytes([0x1f, 0x8b, 8, 0, 0, 0, 0, 0, 0, 3, 1, 2, 3]))`,
  `(f / "weg-card.js.gz").write_bytes(gzip.compress(b"alt"))`, `(f / ".packen-test.tmp").write_text("halb")`,
  `(f / "${C}.gz").unlink()`].join("\n")]);
const vorNeustart = await roh(`${BASIS}/${A}?v=1`, { "Accept-Encoding": "gzip" });
const ent = (r) => { try { return (r.h["content-encoding"] === "gzip" ? zlib.gunzipSync(r.body) : r.body).toString(); } catch (e) { return "kaputt: " + e.message; } };
check("vor dem Neustart: aiohttp nimmt die alte .gz ungeprüft (darum das Aufräumen)", /ALTE FASSUNG/.test(ent(vorNeustart)), J([vorNeustart.status, vorNeustart.h["content-encoding"] || "-", ent(vorNeustart).slice(0, 40)]));
ha.close(); execFileSync("docker", ["restart", CONTAINER]); await verbinden();
const e2 = (await ha.callWS({ type: "config_entries/get", domain: NEU }))[0];
check("nach dem Neustart: 2.0 läuft", e2 && e2.state === "loaded", e2 && e2.state);
const sofort = await roh(`${BASIS}/${A}?v=2`, { "Accept-Encoding": "gzip" });
const sofortText = sofort.h["content-encoding"] === "gzip" ? zlib.gunzipSync(sofort.body) : sofort.body;
check("gleich nach dem Neustart: keine alte Fassung mehr", Buffer.compare(sofortText, fs.readFileSync(path.join(FRONT, A))) === 0, J([sofort.status, sofort.h["content-encoding"] || "-"]));
check("verwaiste .gz und Zwischendatei weg", !fs.existsSync(path.join(FRONT, "weg-card.js.gz")) && !fs.existsSync(path.join(FRONT, ".packen-test.tmp")));
check("alle .gz wieder da und passend (auch die fehlende)", (await warteGz()) && jsListe().every(passt), J(gzListe().length));
const nach = await Promise.all([A, B, C].map((n) => pruefeDatei(n)));
check("die drei Dateien gehen wieder richtig gepackt raus", nach.every((x) => x.gOk && x.pOk), J(nach.filter((x) => !(x.gOk && x.pOk))));
await browser("Chrome nach dem Neustart");

ws.close(); ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
