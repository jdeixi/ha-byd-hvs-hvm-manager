// Neo 3, Einstrahlung: Urteil je Dachfläche (n3Flaeche), aus der Kartendatei herausgelöst und mit erfundenen Modellen geprüft.
//   node tests/neo3_urteil_test.mjs   (NEO3_KARTE=/pfad/… prüft eine andere Fassung der Karte)
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";
const KARTE = process.env.NEO3_KARTE || path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "karten", "pv-auswertung-neo3-card.js");
const t = fs.readFileSync(KARTE, "utf8"), nimm = (a, b) => t.slice(t.indexOf(a), t.indexOf(b, t.indexOf(a)));
// Alle Texte der Karte, dazu zwei erfundene Sprachen: In einer steht die Nummer vorn
const DAZU = `Object.assign(N3_I18N, { xa: { "es.plane": "Surface {n}" }, xb: { "es.plane": "{n}. ploha" } });\n`;
const TEXTE = nimm("const N3_I18N = {", "// I18N-END") + DAZU;
const code = TEXTE + nimm("const N3_KNAPP", "/* Mit pv-ertrag-card: Warum") + nimm("function n3Schatten", "\n}\n") + "\n}\nconst n3Pct=(c)=>`${c} %`; n3Flaeche";
const F = vm.runInNewContext(code), T = (k, v) => `${k} ${v ? JSON.stringify(v) : ""}`;
const mod = (pct, full, run, low = 0, n = 5) => ({ any: true, last: Array.from({ length: n }, (_, i) => ({ hell: true, planes: [{ pct: i < low ? 40 : pct, low: i < low }] })), full: full == null ? null : { ym: "2026-09", planes: [{ chg: full, low: full < -10 }] }, months: run == null ? [] : [{ ym: "2026-10", run: true, planes: [{ chg: run, low: run < -10 }] }] });
const o = { T, mon: (x) => x, minDays: 3, warnPct: 60, name: "W" }, S = [{ from: "09-01", to: "09-30" }], S2 = [{ from: "09-01", to: "10-31" }];
let z = 0, zahl = 0; const p = (n, M, soll, x = {}, text) => { zahl++; const r = F(M, 0, { ...o, ...x }), ok = r.lvl === soll && (!text || r.txt.startsWith(text)); if (!ok) { z++; console.log("✗", n, r.lvl, r.txt); } };
p("beides schwach", mod(82, -18, -17), "warn", {}, "es.t_days_month"); p("nur Monat schwach, Tage wieder gut (gereinigt)", mod(98, -18, 2), "ok", {}, "es.t_days_ok");
p("nur Tage knapp, Monate gut", mod(85, -3, -6), "ok"); p("erst der laufende Monat fällt auf", mod(82, -3, -17), "warn", {}, "es.t_days_ok");
p("Schatten im ganzen Monat, laufender gut", mod(82, -18, -5), "ok", { shade: S }); p("Schatten in beiden Monaten", mod(70, -40, -45), "ok", { shade: S2 });
p("einzelner schlechter Tag geht vor", mod(82, -18, -17, 2), "warn", {}, "es.t_days_low"); p("zu wenige helle Tage: Monat zählt", mod(98, -18, -17, 0, 2), "warn", {}, "es.t_month"); p("ohne Vorjahr", mod(82, null, null), "ok");
p("genau 90", mod(90, -18, -17), "ok"); p("tägliche Prüfung", mod(98, 1, 1), "warn", { warn: "Fläche W prüfen" });
for (const [name, w, soll] of [["Fläche 1", "Fläche 10 zu wenig", "ok"], ["Fläche 1", "Area 10 low", "ok"], ["Fläche 10", "Area 10 low", "warn"], ["Area 1", "Fläche 1: zu wenig", "warn"], ["Süd", "Südost zu wenig", "ok"],
  ["Surface 1", "Surface 10 zu wenig", "ok"], ["Surface 1", "Fläche 1 zu wenig", "warn"], ["1. ploha", "11. ploha low", "ok"], ["1. ploha", "Area 1 low", "warn"], ["Area 1", "Pozor, 1. ploha", "warn"]]) p(`Prüfung „${w}“ für ${name}`, mod(98, 1, 1), soll, { name, warn: w, alle: ["Fläche 1", "Fläche 10", "Area 1", "Süd", "Südost"].filter((x) => x === name || !x.startsWith("Area")) });
console.log(`neo3_urteil_test: ${zahl - z} bestanden, ${z} fehlgeschlagen`);
process.exit(z ? 1 : 0);
