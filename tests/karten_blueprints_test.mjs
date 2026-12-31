/* Fenster „Paket“ unter 2.0, Zeile „Blueprints“ (Z-245, 1.x B-307): „nicht gebraucht“ nur, wenn keine Automation aus den Blueprints von 1.x mehr
   an ist. Sonst sagt die Zeile, wie viele noch an sind. Geprüft wird die echte Karte mit nachgebauten Antworten von Home Assistant.
     node tests/karten_blueprints_test.mjs          KARTE=<Datei>  eine andere Fassung der Karte */
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const F = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "custom_components", "byd_hvs_manager", "frontend", "akku-zellen-card.js");
const KARTE = fs.readFileSync(process.env.KARTE || F, "utf8");
let ok = 0, fail = 0;
const gleich = (name, ist, soll) => { JSON.stringify(ist) === JSON.stringify(soll) ? ok++ : (fail++, console.log(`✗ ${name}\n    ist  ${JSON.stringify(ist)}\n    soll ${JSON.stringify(soll)}`)); };

const speicher = { getItem: () => null, setItem() {}, removeItem() {} };
const defs = {};
const w = { HTMLElement: class { attachShadow() { return {}; } }, customElements: { define: (n, c) => { defs[n] = c; }, get: (n) => defs[n], whenDefined: () => new Promise(() => {}) }, console: { ...console, info() {} },
  setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0, clearInterval() {}, addEventListener() {},
  location: { pathname: "/", hash: "", href: "http://test/" }, navigator: { language: "de" }, localStorage: speicher, sessionStorage: speicher,
  document: { addEventListener() {}, createElement: () => ({ style: {} }), querySelector: () => null, querySelectorAll: () => [], scripts: [] }, performance: { getEntriesByType: () => [], now: () => 60000 }, URL, Intl, Date };
w.window = w; w.self = w; vm.createContext(w);
vm.runInContext(`${KARTE}\n;globalThis.__N = { azPkBpAuto, AZ_PK };`, w);
const { azPkBpAuto, AZ_PK } = w.__N, Karte = defs["akku-zellen-card"];

const M = { akku_knoepfe: "1.45.0", fronius_akku_laden_halten: "1.80.0" }; // Stände, die die Akku-Steuerung meldet
const bp = (v) => ({ metadata: { author: `ha-byd-hvs-hvm-logger ${v}` } });
const LISTE = { "ha-byd-hvs-hvm-logger/akku_knoepfe.yaml": bp("1.45.0"), "test/fronius_akku_laden_halten.yaml": bp("1.40.0"), "fremd/akku_knoepfe.yaml": { metadata: { author: "jemand" } }, "test/licht.yaml": bp("1.0.0") };

// 1. Welche Automationen gehören zu den Blueprints?
{ const gefragt = [], h = { callWS: async (m) => { gefragt.push([m.type, m.item_type, m.item_id]); return m.item_id.includes("knoepfe") ? { automation: ["automation.a", "automation.b"] } : { automation: ["automation.b"], script: ["script.x"] }; } };
  const r = await azPkBpAuto(h, LISTE, M);
  gleich("nur die eigenen Blueprints gefragt, auch in einem anderen Ordner", gefragt.sort(), [["search/related", "automation_blueprint", "ha-byd-hvs-hvm-logger/akku_knoepfe.yaml"], ["search/related", "automation_blueprint", "test/fronius_akku_laden_halten.yaml"]]);
  gleich("jede Automation einmal", [[...r.au].sort(), r.auErr], [["automation.a", "automation.b"], false]); }
{ const r = await azPkBpAuto({ callWS: async (m) => { if (m.item_id.includes("knoepfe")) throw new Error("x"); return {}; } }, LISTE, M);
  gleich("eine Antwort fehlt: gemerkt", [r.au, r.auErr], [[], true]); }

// 2. Die Zeile
const hass = ({ dom = "byd_hvs_manager", admin = true, an = [] } = {}) => ({ user: { is_admin: admin }, config: { components: ["sensor", ...(dom ? [dom] : [])] },
  states: Object.fromEntries(["automation.a", "automation.b", "automation.c", "automation.d", "automation.e"].map((id) => [id, { state: an.includes(id.slice(-1)) ? "on" : "off" }])) });
const zeile = (B, h = {}, lng = "de") => {
  w.HA_BYD_KARTEN = { "akku-steuerung": { bp: M } }; AZ_PK.bp = B;
  const k = Object.create(Karte.prototype); k._hass = hass(h); k._lng = lng;
  const r = k._pkBp(); return [r.st, k._t(r.t, r.x)];
};
const B = (x = {}) => ({ n: 18, old: 1, au: ["automation.a", "automation.b", "automation.c", "automation.weg"], auErr: false, ...x });
const NICHT = "unter 2.0 nicht in Gebrauch – keine Automation daraus ist an";
gleich("zwei an", zeile(B(), { an: ["a", "b"] }), ["info", "noch gebraucht – 2 Automationen daraus sind an"]);
gleich("eine an", zeile(B(), { an: ["c"] }), ["info", "noch gebraucht – 1 Automation daraus ist an"]);
gleich("keine an, auch wenn eine Vorlage älter ist: nur Info", zeile(B()), ["info", NICHT]);
gleich("eine fremde Automation ist an: zählt nicht", zeile(B(), { an: ["d"] }), ["info", NICHT]);
gleich("Vorabversion mit altem Namen", zeile(B(), { an: ["a"], dom: "fronius_battery_manager" }), ["info", "noch gebraucht – 1 Automation daraus ist an"]);
gleich("eine Antwort fehlt, keine an: nie „nicht in Gebrauch“", zeile(B({ auErr: true })), ["info", "Liste nicht abrufbar"]);
gleich("eine Antwort fehlt, aber eine ist an: reicht", zeile(B({ auErr: true }), { an: ["a"] }), ["info", "noch gebraucht – 1 Automation daraus ist an"]);
gleich("noch nicht gefragt: nie „nicht in Gebrauch“", zeile(B({ au: undefined, auErr: undefined }))[1] === NICHT, false);
gleich("kein Admin", zeile(B(), { admin: false, an: ["a"] }), ["info", "nur als Admin prüfbar"]);
gleich("keine Vorlagen da", zeile({ n: 0, old: 0, au: [], auErr: false }), ["off", "keine in Home Assistant"]);
gleich("ohne 2.0 wie bisher", zeile(B(), { dom: null, an: ["a"] }), ["warn", "18 in Home Assistant, 1 älter – Akku-Steuerung: „Blueprints aktualisieren“"]);
gleich("Englisch", zeile(B(), { an: ["a", "b"] }, "en"), ["info", "still needed – 2 automations made from them are on"]);
gleich("Tschechisch, eigene Mehrzahl", zeile({ ...B(), au: ["automation.a", "automation.b", "automation.c", "automation.d", "automation.e"] }, { an: ["a", "b", "c", "d", "e"] }, "cs"), ["info", "stále potřeba – 5 automatizací z nich je zapnuto"]);
console.log(`${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
