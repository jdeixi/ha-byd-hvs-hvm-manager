/* Karten von 1.x einzeln unter Ressourcen (/local/…), 2.0 lädt sie auch (Z-202, 1.x B-272): im Fenster „Paket“ nur ein grauer Hinweis.
   Die Karte erkennt 2.0 an der Falle der Lade-Datei für HA_BYD_LOGGER. Geprüft wird die echte Lade-Datei mit der echten Karte (frontend/).
     node tests/karten_doppelt_test.mjs */
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const F = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "custom_components", "byd_hvs_manager", "frontend");
const lies = (n) => fs.readFileSync(path.join(F, n), "utf8");
const LADER = lies("ha-byd-hvs-hvm-logger.js").replace(/^import .*$/gm, ""), KARTE = lies("akku-zellen-card.js");
let ok = 0, fail = 0;
const gleich = (name, ist, soll) => { ist === soll ? ok++ : (fail++, console.log(`✗ ${name}  ${ist} statt ${soll}`)); };

const speicher = { getItem: () => null, setItem() {}, removeItem() {} };
function seite(lader1x, erst1x) {
  const w = { HTMLElement: class { attachShadow() { return {}; } }, customElements: { define() {}, get() {}, whenDefined: () => new Promise(() => {}) }, console: { ...console, info() {} }, setTimeout: () => 0,
    clearTimeout() {}, setInterval: () => 0, clearInterval() {}, addEventListener() {}, location: { pathname: "/", hash: "", href: "http://test/" }, navigator: { language: "de" }, localStorage: speicher,
    sessionStorage: speicher, document: { addEventListener() {}, createElement: () => ({ style: {} }), querySelector: () => null }, performance: { getEntriesByType: () => [] }, URL, Intl, Date };
  w.window = w; w.self = w; vm.createContext(w);
  const alt = `globalThis.HA_BYD_LOGGER = { paket: "1.78.1", url: "http://test/hacsfiles/x.js" };`;
  vm.runInContext(`${lader1x && erst1x ? alt : ""}\n${LADER}\n${lader1x && !erst1x ? alt : ""}\n${KARTE}\n;globalThis.__N = { azPk20, azPkNur20 };`, w);
  return w.__N;
}
const mit20 = { config: { components: ["byd_hvs_manager"] } }, ohne20 = { config: { components: ["byd_hvs"] } };
const n = seite(false);
gleich("2.0 lädt die Karten: erkannt", n.azPk20(mit20), true);
gleich("ohne die Integration 2.0: nicht", n.azPk20(ohne20), false);
gleich("auch die Lade-Datei von 1.x läuft: eigener Hinweis", seite(true, false).azPk20(mit20), false);
gleich("… auch wenn sie zuerst lief", seite(true, true).azPk20(mit20), false);
const ein = (v) => [{ url: `/local/akku-zellen/akku-zellen-card.js?v=${v}` }];
gleich("die von 2.0 läuft, die einzelne ist älter", n.azPkNur20(["0.55.1", "0.54.4"], ein("0.54.4")), true);
gleich("gleiche Fassung", n.azPkNur20(["0.55.1", "0.55.1"], ein("0.55.1")), true);
gleich("die von 2.0 läuft, die einzelne ist neuer", n.azPkNur20(["0.55.1", "0.56.0"], ein("0.56.0")), true);
gleich("eine ältere einzelne verdeckt die von 2.0: bleibt orange", n.azPkNur20(["0.54.4", "0.55.1"], ein("0.54.4")), false);
gleich("dreimal geladen: bleibt orange", n.azPkNur20(["0.55.1", "0.54.4", "0.54.4"], ein("0.54.4")), false);
gleich("nicht unter Ressourcen eingetragen: bleibt orange", n.azPkNur20(["0.55.1", "0.54.4"], []), false);
console.log(`${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
