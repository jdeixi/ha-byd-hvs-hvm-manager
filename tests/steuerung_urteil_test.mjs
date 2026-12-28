/* Prüfstand der Karte „Akku-Steuerung“, wenn 2.0 eine Funktion nur beobachtet, ihr Helfer aber auf „Aktiv“ steht (Z-189, 1.x B-256):
   Der Satz darf nicht „kein Eingriff nötig“ sagen. Echte Karte (frontend/) mit der echten Antwort von 2.0 (funktionen_kern.py).
     node tests/steuerung_urteil_test.mjs */
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const K = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "custom_components", "byd_hvs_manager");
let ok = 0, fail = 0;
const gleich = (name, ist, soll) => { const a = JSON.stringify(ist), b = JSON.stringify(soll); a === b ? ok++ : (fail++, console.log(`✗ ${name}  ${a} statt ${b}`)); };

class El { attachShadow() { return {}; } addEventListener() {} }
const speicher = { getItem: () => null, setItem() {}, removeItem() {} };
const w = { HTMLElement: El, customElements: { define() {}, get() {}, whenDefined: () => new Promise(() => {}) }, console: { ...console, info() {} }, setTimeout, clearTimeout,
  setInterval: () => 0, clearInterval() {}, addEventListener() {}, location: { pathname: "/", hash: "" }, navigator: { language: "de" }, localStorage: speicher, sessionStorage: speicher,
  document: { addEventListener() {}, createElement: () => ({ style: {} }) }, performance: { getEntriesByType: () => [] }, Intl, Date };
w.window = w; w.globalThis = w; w.self = w; vm.createContext(w);
vm.runInContext(fs.readFileSync(path.join(K, "frontend", "akku-steuerung-card.js"), "utf8") + "\n;globalThis.__N = { K: AkkuSteuerungCard, FBM: AKS_FBM, AUTO: AKS_AUTO, BP: AKS_AUTO_BP };", w);
const N = w.__N;

/* Antwort von 2.0 je Fall: [Stufe im Menü, wirksam, alte Automationen] */
const FAELLE = { beobachtet: ["beobachten", "beobachten", []], aktiv: ["aktiv", "aktiv", []], alte: ["beobachten", "beobachten", ["automation.alt"]], menue_aus: ["aus", "aus", []] };
const antwort = JSON.parse(execFileSync("python3", ["-B", "-c", `
import importlib.util, json, sys
s = importlib.util.spec_from_file_location("funktionen_kern", sys.argv[1]); F = importlib.util.module_from_spec(s); sys.modules["funktionen_kern"] = F; s.loader.exec_module(F)
bp, faelle = json.loads(sys.argv[2]), json.loads(sys.argv[3])
print(json.dumps({n: F.stand(True, {b: F.eintrag(st, True, wi, al, ["input_select." + k]) for k, b in bp.items()}) for n, (st, wi, al) in faelle.items()}))`,
path.join(K, "funktionen_kern.py"), JSON.stringify(N.BP), JSON.stringify(FAELLE)], { encoding: "utf8" }));

const TAG = 86400000, jetzt = Date.now(), Z = (n) => Array.from({ length: n }, (_, i) => ({ t: jetzt - (i + 1) * TAG }));
function urteil(fall, k, stufe, did, would) {
  Object.assign(N.FBM, { res: antwort[fall], last: antwort[fall] });
  Object.assign(N.AUTO, { at: jetzt, res: { name: {}, bp: {}, hl: { ["input_select." + k]: [] }, warn: {} } });
  const id = "input_select." + k, c = Object.create(N.K.prototype);
  Object.assign(c, { _hass: { states: { [id]: { state: stufe, attributes: {} }, "automation.alt": { state: "on", attributes: {} } }, config: { components: ["byd_hvs_manager"] } }, _t: (x) => x,
    _fnStage: () => ({ id, v: stufe }), _fnName: (x) => x, _fnObj: () => ({}), _fineOk: () => true, _haStarting: () => false, _xVal: () => ({ la: true, ka: false }), _kdOn: () => false });
  const V = c._rvVerdict({ k, mode: id }, { warn: [], did: Z(did), would: Z(would), ack: [], sw: [], last: null });
  return [V.t, V.n || 0, V.z || ""];
}
for (const k of Object.keys(N.BP)) {
  if (k === "balance") continue; // hängt zusätzlich an Laden & Halten, siehe unten
  gleich(`${k}: Helfer „Aktiv“, 2.0 beobachtet, dreimal „hätte“`, urteil("beobachtet", k, "Aktiv", 0, 3), ["chk.noact", 3, "obs"]);
  gleich(`${k}: Helfer „Aktiv“, 2.0 beobachtet, nichts zu tun`, urteil("beobachtet", k, "Aktiv", 0, 0), ["chk.noact0", 0, "obs"]);
  gleich(`${k}: Helfer und 2.0 „Aktiv“`, urteil("aktiv", k, "Aktiv", 2, 0), ["chk.acts", 2, ""]);
  gleich(`${k}: 2.0 beobachtet, die alte Automation steuert`, urteil("alte", k, "Aktiv", 2, 0), ["chk.acts", 2, ""]);
  gleich(`${k}: im Menü „Aus“, keine alte Automation`, urteil("menue_aus", k, "Aktiv", 0, 0), ["chk.noact0", 0, "off"]);
  gleich(`${k}: Helfer „Aus“`, urteil("beobachtet", k, "Aus", 0, 3), ["chk.off", 0, ""]);
}
console.log(`${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
