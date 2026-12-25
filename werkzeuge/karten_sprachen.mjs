// Texte der eigenen Karten in weiteren Sprachen: karten/<karte>.i18n.json → Block in karten/<karte>.js
//   node werkzeuge/karten_sprachen.mjs --schreiben [<karte> …]   Blöcke neu schreiben, danach werkzeuge/karten_holen.py
//   node werkzeuge/karten_sprachen.mjs --pruefen                 Ende mit 1, wenn ein Block nicht zu seiner JSON-Datei passt
//   node werkzeuge/karten_sprachen.mjs --texte                   Deutsch und Englisch aller Karten als JSON, zum Übersetzen
//
// Deutsch und Englisch stehen von Hand in der Tabelle der Karte. Die übrigen Sprachen stehen nur in der JSON-Datei:
//   { "it": { "<Schlüssel>": "Text" | { "one": "…", "few": "…", "many": "…", "other": "…" } }, "fr": { … } }
// Ein Objekt ist eine Mehrzahl, die Form wählt die Karte nach {n}. Eine leere oder fehlende Sprache kommt nicht in den
// Block: Die Karte zeigt dort Englisch, mit englischen Daten und Prozenten, wie jede Sprache, die sie nicht kennt.
// Neo 3 hat ein eigenes Werkzeug, dort stehen alle Sprachen in einer Tabelle.
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath, pathToFileURL } from "node:url";

export const ORDNER = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "karten");
// Reihenfolge im Block; Deutsch und Englisch gehören nicht hinein
export const SPRACHEN = ["it", "fr", "es", "pt", "cs", "pl", "sl", "hr", "sk", "nl"];
export const KARTEN = {
  "haus-grundlast-card": "HGL_T",
  "haus-verbraucher-card": "VB_T",
  "pv-ertrag-card": "PVE_T",
  "pv-energiefluss-card": "EFN_T",
  "dashboard-energiefluss": "FBM_D",
};
export const FORMEN = ["zero", "one", "two", "few", "many", "other"];

const fehler = (karte, was) => {
  throw new Error(`${karte}: ${was}`);
};
const block = (tab) => tab.replace(/_[A-Z]+$/, "_I18N");
const objekt = (x) => !!x && typeof x === "object" && !Array.isArray(x);

/* Die Tabelle mit Deutsch und Englisch aus dem Quelltext: { de, en }, dazu ihr Ende im Text */
export function tabelle(karte, quelle = fs.readFileSync(path.join(ORDNER, `${karte}.js`), "utf8")) {
  const m = new RegExp(`^const ${KARTEN[karte]} = (\\{\\n[\\s\\S]*?\\n\\});\\n`, "m").exec(quelle);
  if (!m) fehler(karte, `Tabelle ${KARTEN[karte]} nicht gefunden`);
  return { texte: vm.runInNewContext(`(${m[1]})`), roh: m[0], ende: m.index + m[0].length };
}

/* Die JSON-Datei, geprüft: nur bekannte Sprachen und Schlüssel, nur Text oder Mehrzahl mit „other“ */
export function quelle(karte, ordner = ORDNER) {
  const datei = path.join(ordner, `${karte}.i18n.json`);
  if (!fs.existsSync(datei)) return {};
  let d;
  try {
    d = JSON.parse(fs.readFileSync(datei, "utf8"));
  } catch (e) {
    fehler(karte, `i18n.json ist kein JSON (${e.message})`);
  }
  if (!objekt(d)) fehler(karte, "i18n.json: erwartet { Sprache: { Schlüssel: Text } }");
  const { de, en } = tabelle(karte).texte;
  for (const [l, T] of Object.entries(d)) {
    if (!SPRACHEN.includes(l)) fehler(karte, `Sprache „${l}“ gehört nicht in die JSON-Datei (${SPRACHEN.join(", ")})`);
    if (!objekt(T)) fehler(karte, `${l}: erwartet { Schlüssel: Text }`);
    for (const [k, t] of Object.entries(T)) {
      if (!Object.prototype.hasOwnProperty.call(de, k)) fehler(karte, `${l}: Den Schlüssel „${k}“ gibt es nicht`);
      const formen = objekt(t) ? Object.entries(t) : [["other", t]];
      // Leer darf ein Text nur sein, wo er es auf Englisch auch ist (die Einheit „Uhr“ gibt es dort nicht)
      const gut = ([f, x]) => FORMEN.includes(f) && typeof x === "string" && !!(x.trim() || en[k] === "");
      if (!formen.every(gut) || !formen.some(([f]) => f === "other")) {
        fehler(karte, `${l}: „${k}“ ist weder Text noch eine Mehrzahl mit „other“`);
      }
    }
  }
  return d;
}

/* So steht der Block in der Karte: eine Zeile je Sprache. U+2028 und U+2029 wären in älteren Browsern ein Zeilenende. */
export function bauen(karte, d) {
  const tab = KARTEN[karte],
    js = (x) =>
      JSON.stringify(x)
        .replace(/\u2028/g, "\\u2028")
        .replace(/\u2029/g, "\\u2029");
  const L = SPRACHEN.filter((l) => d[l] && Object.keys(d[l]).length).map((l) => `  ${l}: ${js(d[l])},\n`);
  return (
    `// I18N-START (von werkzeuge/karten_sprachen.mjs erzeugt – Texte nur in ${karte}.i18n.json ändern)\n` +
    `const ${block(tab)} = {\n${L.join("")}};\n// I18N-END\nObject.assign(${tab}, ${block(tab)});\n`
  );
}

/* Quelltext der Karte mit dem Block, wie er sein soll. Der Block steht gleich hinter der Tabelle. */
export function karteMit(karte, text, d) {
  const { ende } = tabelle(karte, text),
    rest = text.slice(ende);
  const alt = /^\/\/ I18N-START[^\n]*\n[\s\S]*?\n\/\/ I18N-END\nObject\.assign\(\w+, \w+\);\n/.exec(rest);
  if (!alt && /^\/\/ I18N-(START|END)/m.test(text))
    fehler(karte, "I18N-Block steht nicht gleich hinter der Tabelle oder ist unvollständig");
  return text.slice(0, ende) + bauen(karte, d) + (alt ? rest.slice(alt[0].length) : rest);
}

function lauf(args) {
  const was = args.find((a) => a.startsWith("--")),
    nur = args.filter((a) => !a.startsWith("--")),
    alle = Object.keys(KARTEN);
  const falsch = nur.filter((k) => !alle.includes(k));
  if (!["--schreiben", "--pruefen", "--texte"].includes(was) || falsch.length) {
    console.error(
      falsch.length ? `Unbekannte Karte: ${falsch.join(", ")}` : "Aufruf: --schreiben [<karte> …] | --pruefen | --texte",
    );
    return 2;
  }
  if (was === "--texte") {
    console.log(JSON.stringify(Object.fromEntries(alle.map((k) => [k, tabelle(k).texte])), null, 1));
    return 0;
  }
  let schlecht = 0;
  for (const karte of nur.length ? nur : alle) {
    const datei = path.join(ORDNER, `${karte}.js`),
      text = fs.readFileSync(datei, "utf8"),
      d = quelle(karte),
      neu = karteMit(karte, text, d);
    const da = SPRACHEN.filter((l) => d[l] && Object.keys(d[l]).length),
      info = `${2 + da.length} Sprachen (${["de", "en", ...da].join(" ")})`;
    if (neu === text) {
      console.log(`${karte}: passt, ${info}`);
      continue;
    }
    if (was === "--pruefen") {
      console.log(`${karte}: der Block passt nicht zu ${karte}.i18n.json, mit --schreiben neu bauen`);
      schlecht++;
      continue;
    }
    fs.writeFileSync(datei, neu);
    console.log(`${karte}: geschrieben, ${info}`);
  }
  return schlecht ? 1 : 0;
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try {
    process.exitCode = lauf(process.argv.slice(2));
  } catch (e) {
    console.error(e.message);
    process.exitCode = 1;
  }
}
