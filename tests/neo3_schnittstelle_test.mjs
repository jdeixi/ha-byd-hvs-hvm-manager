// Wächter für „Neo 3“ (karten/pv-auswertung-neo3-card.js) – ohne Browser und ohne Zusatzpakete.
//   node tests/neo3_schnittstelle_test.mjs   (mit -v jede Prüfung)
//   KARTEN_ORDNER=<Ordner> NEO3_KARTE=<Datei> node …   prüft andere Fassungen (Vorgabe: custom_components/…/frontend und die Karte darin)
//   OHNE=pv-ertrag-card node …   für ein Paket, zu dem diese Karte nicht gehört: fehlt sie, ist das kein Fehler
//
// Neo 3 rechnet und schaltet nicht selbst, sondern liest private Teile der bisherigen Karten („Motoren“). Welche das sind, steht nur in
// tests/neo3_schnittstelle.json. Geprüft wird in beide Richtungen, am Quelltext und an den geladenen Klassen:
//   1) Karten → Liste: Jeder Eintrag muss an der angemeldeten Klasse des Motors da sein. Methoden an der Vererbungskette (mit der Zahl der
//      Pflicht-Angaben), Felder als Zuweisung im Quelltext genau dieser Klassen, Markup in den Texten, die sie zeichnen, Felder von Rückgaben in der
//      Funktion, die sie liefert. Derselbe Name in einem Kommentar oder in einer anderen Klasse zählt nicht. Ob ein Selektor als Ganzes trifft
//      (Klasse und Attribut am selben Element, Teil im richtigen Rahmen), prüft tests/neo3_zeichnen_test.mjs an den gezeichneten Karten.
//   2) Neo 3 → Liste: Jeder Zugriff auf einen Motor muss in der Liste stehen: X._name, auch öffentliche Namen, die kein Element von Haus aus hat; ganze
//      Selektoren (auch mit Elementnamen, #id und beliebigen Attributen), getAttribute und getElementById; das Stylesheet für den Motor (motorCss und
//      der gemeinsame Teil in N3Basis); Einstellungen, die Neo 3 dem Motor setzt; Kartentypen („custom:…“); Klassen in /…/.test(x.className).
// Grenzen: Richtung 2 sieht nicht, was Neo 3 erst zur Laufzeit zusammensetzt (`d.${k}`, `${s} .${klasse}`), keine Felder über Zwischenwerte
// (const x = S._now().a[0]; x.neu) und keine bloßen Elementnamen in Listen, die erst später abgefragt werden (["table"]); solche Einträge stehen von Hand in der Liste (mit -v zu sehen, soweit es ganze Namen sind). Stehen hinter einem
// Namen zwei Karten, genügt der Eintrag bei einer davon. Ob eine Methode noch dasselbe bedeutet, sieht dieser Test nicht.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { einrichten, Element } from "./neo3_dom.mjs";

const HIER = path.dirname(fileURLToPath(import.meta.url));
const ORDNER = path.resolve(process.env.KARTEN_ORDNER || path.join(HIER, "..", "custom_components", "byd_hvs_manager", "frontend"));
const NEO3 = path.resolve(process.env.NEO3_KARTE || path.join(ORDNER, "pv-auswertung-neo3-card.js"));
const LISTE = JSON.parse(fs.readFileSync(path.join(HIER, "neo3_schnittstelle.json"), "utf8"));
for (const k of (process.env.OHNE || "").split(/[\s,]+/).filter(Boolean)) { if (!LISTE.motoren[k]) { console.error(`OHNE=${k}: steht nicht in der Liste`); process.exit(2); } LISTE.motoren[k].nur_wenn_da = true; }
const worte = (s) => String(s || "").split(/\s+/).filter(Boolean);

let ok = 0; const rot = [], hinweise = [];
const check = (name, gut, was = "") => { if (gut) ok++; else rot.push(`${name}${was ? `: ${was}` : ""}`); if (process.argv.includes("-v")) console.log(`${gut ? "✓" : "✗"} ${name}`); return gut; };

/* ---------- Zerleger: JavaScript → Teile { a: id | p | s | t | r | n, v }. Kommentare fallen weg, bei Vorlagen (t) steht in teile abwechselnd Text und Code ---------- */
const VOR_REGEX = new Set("return typeof case in of delete void throw new else do instanceof yield await".split(" "));
const ID = /[\p{L}\p{Nl}$_#][\p{L}\p{N}$_\u200c\u200d]*/uy, ZAHL = /(?:0[xXbBoO][\da-fA-F_]+|(?:\d[\d_]*)?\.?\d[\d_]*\.?(?:[eE][+-]?\d+)?)n?/y, ZEICHEN = /=>|\?\.(?!\d)|\?\?=|\|\|=|&&=|\*\*=?|===|!==|>>>?=?|<<=?|[-+*/%&|^]=|==|!=|<=|>=|\?\?|\|\||&&|\+\+|--|\.\.\.|[^\s]/uy;
function zerlege(q) {
  let i = 0;
  const nimm = (re) => { re.lastIndex = i; const m = re.exec(q); if (m) i = re.lastIndex; return m && m[0]; };
  const text = (e) => { const p = ++i; for (; i < q.length && q[i] !== e; i++) if (q[i] === "\\") i++; return q.slice(p, i++).replace(/\\(["'`])/g, "$1"); };
  const regex = () => { let k = false; for (i++; i < q.length; i++) { const c = q[i]; if (c === "\\") i++; else if (c === "[") k = true; else if (c === "]") k = false; else if (c === "/" && !k) break; else if (c === "\n") throw new Error(`Regex ohne Ende bei ${i}`); } i++; while (/[a-z]/.test(q[i] || "")) i++; };
  const vorlage = () => { const teile = []; let p = ++i; for (; i < q.length; i++) { if (q[i] === "\\") i++; else if (q[i] === "`") { teile.push(q.slice(p, i++)); return teile; } else if (q[i] === "$" && q[i + 1] === "{") { teile.push(q.slice(p, i)); i += 2; teile.push(code(true)); p = i + 1; } } throw new Error("Vorlage ohne Ende"); };
  function code(innen) {
    const L = []; let tief = 0;
    while (i < q.length) {
      const c = q[i], d = q[i + 1], v = L[L.length - 1];
      if (/\s/.test(c)) { i++; continue; }
      if (c === "/" && d === "/") { const n = q.indexOf("\n", i); i = n < 0 ? q.length : n; continue; }
      if (c === "/" && d === "*") { i = q.indexOf("*/", i + 2) + 2; continue; }
      const o = i;
      if (c === '"' || c === "'") { L.push({ a: "s", v: text(c), o }); continue; }
      if (c === "`") { L.push({ a: "t", teile: vorlage(), o }); continue; }
      if (c === "/" && (!v || (v.a === "p" && ![")", "]", "}"].includes(v.v)) || (v.a === "id" && VOR_REGEX.has(v.v)))) { regex(); L.push({ a: "r", v: q.slice(o, i), o }); continue; }
      if (/\d/.test(c) || (c === "." && /\d/.test(d || ""))) { L.push({ a: "n", v: nimm(ZAHL), o }); continue; }
      const id = nimm(ID); if (id) { L.push({ a: "id", v: id, o }); continue; }
      if (innen && c === "}" && !tief) return L; // die Klammer selbst überspringt vorlage()
      const p = nimm(ZEICHEN); if (p === "{") tief++; else if (p === "}") tief--;
      L.push({ a: "p", v: p, o });
    }
    return L;
  }
  return code(false);
}
const ist = (t, v) => !!t && (t.a === "p" || t.a === "id") && t.v === v;
const AUF = { "(": ")", "[": "]", "{": "}" };
/* Index hinter der Klammer, die bei i aufgeht */
const bis = (L, i) => { let t = 0; for (let k = i; k < L.length; k++) if (L[k].a === "p") { if (AUF[L[k].v]) t++; else if (")]}".includes(L[k].v) && !--t) return k + 1; } return L.length; };
/* alle Stücke einer Folge, auch die im Code von Vorlagen: ruft f(L, i) je Folge auf */
const ueberall = (L, f) => { L.forEach((t, i) => { f(L, i); if (t.a === "t") t.teile.forEach((x) => Array.isArray(x) && ueberall(x, f)); }); };
/* Text einer Zeichenkette oder Vorlage; Code darin wird zu seinen eigenen Texten, Namen stehen als \u0001name\u0002 */
const flach = (t) => (t.a === "s" ? t.v : t.teile.map((x) => (Array.isArray(x) ? x.map((y) => (y.a === "s" || y.a === "t" ? flach(y) : y.a === "id" ? `\u0001${y.v}\u0002` : "")).join("") : x)).join(""));

/* ---------- Dateien: Bausteine auf oberster Ebene (Klassen, Funktionen, Konstanten) ---------- */
function bausteine(L) {
  const M = new Map(); let i = 0;
  while (i < L.length) {
    let e = i, name = null; const w = L[i].v;
    if (w === "export" || w === "async") { i++; continue; }
    if (L[i].a === "id" && (w === "class" || w === "function")) { name = L[ist(L[i + 1], "*") ? i + 2 : i + 1].v; e = i; while (!ist(L[e], "{")) e = ist(L[e], "(") ? bis(L, e) : e + 1; e = bis(L, e); M.set(name, L.slice(i, e)); i = e; continue; }
    const st = L[i].a === "id" && ["const", "let", "var"].includes(w);
    if (st) { // const a = …, b = …;
      let k = i + 1;
      while (k < L.length) { const p = k; name = L[k].v; let x = k; while (x < L.length && !ist(L[x], ",") && !ist(L[x], ";") && !neuZeile(L, x, p)) x = AUF[L[x].a === "p" && L[x].v] ? bis(L, x) : x + 1; if (L[p].a === "id") M.set(name, L.slice(p, x)); k = x; if (!ist(L[k], ",")) break; k++; }
      i = ist(L[k], ";") ? k + 1 : k; continue;
    }
    while (e < L.length && !ist(L[e], ";")) { const k = L[e].a === "p" && AUF[L[e].v]; e = k ? bis(L, e) : e + 1; if (k === "}") break; } // Anweisung (if, for, try, Ausdruck)
    const z = L[i].a === "id" && ist(L[i + 1], ".") && ist(L[i + 3], "=") ? `${w}.${L[i + 2].v}` : `(Zeile ${i})`; M.set(z, L.slice(i, Math.max(e, i + 1))); i = Math.max(e, i + 1); if (ist(L[i], ";")) i++;
  }
  return M;
}
const ENDE = new Set(["class", "function", "const", "let", "var", "if", "for", "try", "window", "customElements", "console"]);
const neuZeile = (L, x, p) => x > p + 2 && L[x].a === "id" && ENDE.has(L[x].v) && L[x - 1].a !== "p" && L[x - 1].v !== "async"; // const ohne Strichpunkt
/* Klassenkörper → Methoden und Felder: name → Teile (Rumpf samt Angaben); get/set hängen unter demselben Namen zusammen */
function glieder(L) {
  const M = new Map(); let i = L.findIndex((t, k) => ist(t, "class") && !ist(L[k - 1], ".")); if (i < 0) return M;
  while (!ist(L[i], "{")) i = ist(L[i], "(") ? bis(L, i) : i + 1; const e = bis(L, i) - 1; i++;
  while (i < e) {
    if (ist(L[i], ";")) { i++; continue; }
    while (["static", "async", "get", "set", "*"].includes(L[i].v) && !ist(L[i + 1], "(") && !ist(L[i + 1], "=")) i++;
    const n = L[i].v, a = i; i++; while (i < e && !ist(L[i], ";") && !ist(L[i], "(") && !ist(L[i], "=")) i++;
    if (ist(L[i], "(")) { i = bis(L, i); if (ist(L[i], "{")) i = bis(L, i); } else while (i < e && !ist(L[i], ";")) i = AUF[L[i].a === "p" && L[i].v] ? bis(L, i) : i + 1;
    M.set(n, [...(M.get(n) || []), ...L.slice(a, i)]);
  }
  return M;
}

/* ---------- Karten laden ---------- */
einrichten(); const leer = () => {};
/* Erst die bisherigen Karten, dann Neo 3: So sieht der Wächter sie, bevor Neo 3 selbst etwas an ihnen ändert */
const dateien = fs.readdirSync(ORDNER).filter((n) => n.endsWith("-card.js") && n !== path.basename(NEO3)).sort(), quell = new Map();
async function lade(L) {
  const { info, warn, log } = console; console.info = console.warn = console.log = leer;
  for (const n of L) { quell.set(n, fs.readFileSync(n, "utf8")); try { await import(pathToFileURL(n)); } catch (e) { check(`${path.basename(n)} lässt sich laden`, false, e.message); } }
  await new Promise((r) => setTimeout(r, 20)); Object.assign(console, { info, warn, log });
}
const zerlegt = new Map(), dateiVon = (K) => { const t = Function.prototype.toString.call(K); for (const [n, q] of quell) if (q.includes(t)) return n; return null; };
const obenIn = (n) => { if (!zerlegt.has(n)) zerlegt.set(n, bausteine(zerlege(quell.get(n)))); return zerlegt.get(n); };

/* ---------- Ein Motor: Klassenkette, Quelltext, Markup ---------- */
function motor(tag) {
  const K = customElements.get(tag); if (!K) return null;
  const kette = []; for (let k = K; k && k !== Element && k !== Function.prototype; k = Object.getPrototypeOf(k)) kette.push(k);
  const teile = kette.map((k) => ({ k, L: zerlege(Function.prototype.toString.call(k)), oben: obenIn(dateiVon(k)) })); 
  for (const t of teile) { // dazu Methoden, die erst nach der Klasse an sie gehängt werden (Object.assign(Karte.prototype, { … }))
    t.g = glieder(t.L); const text = Function.prototype.toString.call(t.k);
    for (const [n, d] of Object.entries(Object.getOwnPropertyDescriptors(t.k.prototype))) for (const f of [d.value, d.get, d.set]) if (typeof f === "function" && f !== t.k && !text.includes(Function.prototype.toString.call(f))) { const L = zerlege(Function.prototype.toString.call(f)); t.g.set(n, L); t.L = [...t.L, ...L]; }
  }
  /* Funktionen und Konstanten der Datei, die diese Klassen (auch über andere) benutzen; Übersetzungen nicht */
  const helfer = new Map(); { const offen = teile.map((t) => [t.L, t.oben]); while (offen.length) { const [L, oben] = offen.pop(); ueberall(L, (F, i) => { const n = F[i].v; if (F[i].a === "id" && !ist(F[i - 1], ".") && oben.has(n) && !helfer.has(n) && !/I18N$/.test(n)) { helfer.set(n, oben.get(n)); offen.push([oben.get(n), oben]); } }); } }
  const da = Object.assign(Object.create(null), ...kette.map((k) => Object.getOwnPropertyDescriptors(k.prototype)).reverse()), statisch = new Set(Object.getOwnPropertyNames(kette[0]));
  const zuweisung = new Map(); // Feld → Methoden, die es setzen
  for (const t of teile) for (const [n, L] of t.g) { if (!zuweisung.has(n) && !L.some((x) => ist(x, "(")) ) zuweisung.set(n, new Set([n])); ueberall(L, (F, i) => { if (F[i].a === "id" && ist(F[i - 1], ".") && ist(F[i - 2], "this") && F[i + 1] && F[i + 1].a === "p" && /^(=|\?\?=|\|\|=|&&=|\+=)$/.test(F[i + 1].v)) zuweisung.set(F[i].v, (zuweisung.get(F[i].v) || new Set()).add(n)); }); }
  const alle = [...teile.map((t) => t.L), ...helfer.values()];
  return { tag, kette, helfer, alle, statisch, methode: (n) => da[n] || null, zuweisung, glied: (n) => teile.filter((t) => t.g.has(n)).map((t) => t.g.get(n)), markup: markup(alle) };
}
/* Markup, das diese Teile schreiben: Klassen (auch über className, classList und Variablen wie class="b ${cls}"), data-Attribute, CSS-Variablen, Elemente */
function markup(alle) {
  const M = new Set(), namen = new Set(), wort = (s) => { for (const w of s.split(/[\s\u0001\u0002]+/)) if (/^[A-Za-z][\w-]*$/.test(w)) M.add(`.${w}`); };
  const texteBis = (L, i) => { const o = []; for (let k = i; k < L.length && !ist(L[k], ";") && !ist(L[k], ","); k++) { if (L[k].a === "s" || L[k].a === "t") o.push(flach(L[k]).replace(/\u0001[^\u0002]*\u0002/g, " ")); if (L[k].a === "p" && AUF[L[k].v]) { const e = bis(L, k); for (const x of L.slice(k + 1, e - 1)) if (x.a === "s") o.push(x.v); k = e - 1; } } return o; };
  for (const L of alle) ueberall(L, (F, i) => {
    const t = F[i];
    if (t.a === "s" || t.a === "t") {
      const s = flach(t);
      for (const m of s.matchAll(/\bclass=(?:\\?"([^"\\]*)|'([^']*))/g)) { const c = m[1] || m[2] || ""; for (const n of c.matchAll(/\u0001([^\u0002]*)\u0002/g)) namen.add(n[1]); wort(c.replace(/\u0001[^\u0002]*\u0002/g, "")); }
      for (const m of s.matchAll(/(?:^|[\s"'\u0002])(data-[a-z][\w-]*)(?:=\\?"?([\w-]*))?/g)) { M.add(`[${m[1]}]`); if (m[2]) M.add(`[${m[1]}=${m[2]}]`); }
      for (const m of s.matchAll(/(--[\w-]+)\s*:/g)) M.add(m[1]); for (const m of s.matchAll(/<([a-z][\w-]*)/g)) M.add(m[1]);
    } else if (t.a === "id" && ist(F[i - 1], ".")) {
      if (t.v === "className" && ist(F[i + 1], "=")) texteBis(F, i + 2).forEach(wort);
      if (t.v === "classList" && ist(F[i + 1], ".") && ["add", "toggle", "replace"].includes(F[i + 2].v)) for (const x of F.slice(i + 3, bis(F, i + 3))) if (x.a === "s") wort(x.v);
      if (t.v === "createElement" && F[i + 2] && F[i + 2].a === "s") M.add(F[i + 2].v);
      if (ist(F[i - 2], "dataset") && ist(F[i + 1], "=")) M.add(`[data-${t.v.replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`)}]`);
    }
  });
  for (const L of alle) ueberall(L, (F, i) => { if (F[i].a === "id" && namen.has(F[i].v) && !ist(F[i - 1], ".") && ist(F[i + 1], "=")) texteBis(F, i + 2).forEach(wort); });
  return M;
}
/* Kommt „feld“ in L als Schlüssel eines Objekts vor ({ feld: … }, { feld }) oder als Zuweisung (x.feld = …)? les: auch als x.feld */
const alsFeld = (L, feld, les) => { let j = false; ueberall(L, (F, i) => { const t = F[i], v = F[i - 1], n = F[i + 1]; if (t.v !== feld || (t.a !== "id" && t.a !== "s")) return; if ((ist(v, "{") || ist(v, ",")) && (ist(n, ":") || ist(n, ",") || ist(n, "}"))) j = true; if (ist(v, ".") && (les || ist(n, "="))) j = true; }); return j; };

/* ---------- Selektoren ---------- */
const trenne = (s) => { const o = [""]; let t = 0; for (const c of s) { if ("([".includes(c)) t++; else if (")]".includes(c)) t--; if (c === "," && !t) o.push(""); else o[o.length - 1] += c; } return o.map((x) => x.trim()).filter(Boolean); };
/* ganze Selektoren einer Abfrage, einheitlich geschrieben: ohne Anführungszeichen, ohne Leerzeichen um „>“, Werte aus dem Code ([data-fn="${k}"]) fallen weg */
const ganze = (s) => trenne(s.replace(/=["']?(?:\u0001[^\u0002]*\u0002)*["']?\]/g, "]").replace(/=["']([^"'\]]*)["']\]/g, "=$1]").replace(/\s*>\s*/g, ">").replace(/\s+/g, " "));
/* Teile eines Selektors: .klasse, #id, [attribut], [attribut=wert], elementname */
function teile(s) { const o = []; for (const m of s.replace(/::?[a-z-]+(?![\w(-])/g, "").matchAll(/([.#])([A-Za-z_][\w-]*)|\[([\w-]+)[~|^$*]?(=)?["']?([^"'\]]*)["']?\]|:[a-z-]+\(|(?<![\w-])([a-z][\w-]*)/g)) if (m[1]) o.push(m[1] + m[2]); else if (m[3]) o.push(m[5] ? `[${m[3]}=${m[5]}]` : `[${m[3]}]`); else if (m[6]) o.push(m[6]); return o; }
/* :is(a,b) → beide, :not(a) → a: Auch was eine Regel ausnimmt, muss es an dieser Stelle geben, sonst nimmt sie nichts mehr aus */
const offenlegen = (s) => { const m = /:(?:is|where|not)\(/.exec(s); if (!m) return [s]; const a = m.index + m[0].length; let k = a, t = 1; for (; t && k < s.length; k++) if (s[k] === "(") t++; else if (s[k] === ")") t--; return trenne(s.slice(a, k - 1)).flatMap((x) => offenlegen(s.slice(0, m.index) + x + s.slice(k))); };
/* Stylesheet für den Schattenbaum einer Karte → ganze Selektoren ohne „:host(…)“ */
const regeln = (css) => { const o = new Set(); for (const m of css.replace(/\/\*[\s\S]*?\*\//g, " ").replace(/\u0001[^\u0002]*\u0002/g, "").matchAll(/([^{}]+)\{/g)) if (!/^\s*@/.test(m[1])) for (let s of trenne(m[1])) { if (s.startsWith(":host")) { let k = 5, t = 0; for (; k < s.length; k++) { if (s[k] === "(") t++; else if (s[k] === ")") t--; else if (!t) break; } s = s.slice(k); } for (const x of offenlegen(s)) for (const y of ganze(x.replace(/::?(?:before|after|hover|active|focus-visible|focus)\b/g, ""))) o.add(y); } return o; };
const wortteile = (E) => new Set([...(E.selektoren || []).flatMap(teile), ...worte(E.markup)]);

/* ---------- Richtung 1: Karten → Liste ---------- */
const MOT = new Map(), stelle = new Map(), wo = (tag, n) => { const s = stelle.get(`${tag}\t${n}`); return s ? ` (benutzt in ${[...s].join(", ")})` : ""; };
function vorwaerts() {
  for (const [tag, E] of Object.entries(LISTE.motoren)) {
    const M = MOT.get(tag), nein = (art, n, was) => check(`${tag}: ${art} ${n}`, false, was + wo(tag, n));
    if (!M) { if (!E.nur_wenn_da) check(`${tag} ist angemeldet`, false, `keine der Dateien in ${path.basename(ORDNER)}/ meldet diese Karte an`); continue; }
    check(`${tag} ist angemeldet`, true);
    for (const [n, zahl] of Object.entries(E.methoden || {})) {
      const d = M.methode(n);
      if (!d || typeof d.value !== "function") nein("Methode", n, d ? "ist keine Methode mehr" : M.zuweisung.has(n) ? "ist jetzt ein Feld" : "fehlt");
      else check(`${tag}: Methode ${n}`, d.value.length === zahl, `hat jetzt ${d.value.length} statt ${zahl} Pflicht-Angaben${wo(tag, n)}. Aufruf in Neo 3 ansehen, dann die Zahl in der Liste ändern`);
    }
    for (const n of worte(E.klasse)) check(`${tag}: ${n} an der Klasse selbst`, M.statisch.has(n) && typeof M.kette[0][n] === "function", `fehlt${wo(tag, n)}`);
    for (const n of worte(E.felder)) { const d = M.methode(n); if (d && typeof d.value === "function") nein("Feld", n, "ist jetzt eine Methode"); else check(`${tag}: Feld ${n}`, !!(d && d.set) || M.zuweisung.has(n), `wird nirgends mehr gesetzt${wo(tag, n)}`); }
    for (const [von, W] of Object.entries(E.werte || {})) {
      const aus = [von, ...worte(W.aus)], stuecke = (n) => [...M.glied(n), ...(M.helfer.has(n) ? [M.helfer.get(n)] : []), ...[...(M.zuweisung.get(n) || [])].flatMap(M.glied)], L = aus.flatMap(stuecke);
      for (const n of aus) check(`${tag}: ${n} (Quelle von ${von})`, stuecke(n).length > 0, `gibt es nicht mehr. Nachsehen, wo ${von} jetzt entsteht, und „aus“ in der Liste ändern`);
      for (const f of worte(W.felder)) check(`${tag}: ${f} in ${von}`, L.some((x) => alsFeld(x, f)) || ((W.eingabe || von === "_config") && M.alle.some((x) => alsFeld(x, f, true))), `kommt dort nicht mehr vor${wo(tag, `${von}.${f}`)}`);
    }
    for (const n of wortteile(E)) if (/^(\.|--|\[data-|[a-z])/.test(n) && !n.startsWith("[data-fn=")) check(`${tag}: Markup ${n}`, M.markup.has(n), `schreibt die Karte nicht mehr${wo(tag, n)}`); // [data-fn=…] steht bei funktionen
    for (const [n, w] of Object.entries(E.setzt || {})) { let da = false; for (const L of M.alle) ueberall(L, (F, i) => { if (F[i].a === "id" && F[i].v === n && ist(F[i - 1], ".") && ((ist(F[i + 1], "===") && F[i + 2].v === w) || (ist(F[i + 1], ")") && F.slice(Math.max(0, i - 12), i).some((x) => x.a === "s" && x.v === w)))) da = true; }); check(`${tag}: Einstellung ${n}: ${w}`, da, "kennt die Karte nicht mehr, Neo 3 setzt sie ihr"); }
    for (const n of worte(E.kennwerte)) check(`${tag}: Kennwert ${n}`, M.alle.some((x) => alsFeld(x, n)), `kennt die Karte nicht mehr${wo(tag, n)}`);
    const text = (l, k) => { const x = Object.create(M.kette[0].prototype); x._lng = l; x._config = {}; return x._t(k, {}); };
    for (const n of worte(E.texte)) for (const l of ["de", "en"]) { let t = n; try { t = text(l, n); } catch (e) { t = n; } check(`${tag}: Text ${n} (${l})`, t !== n && !!t, `fehlt${wo(tag, n)}`); }
    if (E.funktionen) { // neue Automatik im Motor: Neo 3 zeigte sie unter „Nach Thema“ sonst gar nicht
      const [name, L] = Object.entries(E.funktionen)[0], F = M.helfer.get(name), da = new Set(); if (F) for (let i = 2, t = 0; i < F.length; i++) { if (F[i].a === "p" && AUF[F[i].v]) t++; else if (F[i].a === "p" && ")]}".includes(F[i].v)) t--; if (t === 1 && ist(F[i + 1], ":")) da.add(F[i].v); }
      const soll = new Set(worte(L)), T = bausteine(zerlege(quell.get(NEO3))).get("N3_THEMA") || [], thema = new Set([...T.filter((t) => t.a === "s").map((t) => t.v), ...worte(E.ohne_thema)]);
      const fehlt = [...soll].filter((x) => !thema.has(x)); check(`${tag}: N3_THEMA in Neo 3`, !fehlt.length, `kennt ${fehlt.join(", ")} nicht, unter „Nach Thema“ wäre das nicht zu sehen`); check(`${tag}: Funktionen in ${name}`, da.size === soll.size && [...da].every((x) => soll.has(x)), `${[...da].filter((x) => !soll.has(x)).map((x) => `neu ${x}`).concat([...soll].filter((x) => !da.has(x)).map((x) => `weg ${x}`)).join(", ")}. N3_THEMA in Neo 3 und die Liste ansehen`);
    }
    for (const n of worte(E.eigene)) check(`${tag}: ${n} gehört Neo 3`, !M.methode(n) && !M.zuweisung.has(n), "diesen Namen benutzt die bisherige Karte jetzt selbst, Neo 3 würde ihn überschreiben");
  }
}

/* ---------- Richtung 2: Neo 3 → Liste ---------- */
const BUILTIN = new Set("length map filter find findIndex some every forEach reduce slice sort includes indexOf join at flat flatMap concat reverse keys values entries has get size push toFixed trim replace call bind charAt slice split match test toUpperCase toLowerCase startsWith endsWith padStart toString toLocaleString".split(" "));
const HAUS = new Set("offsetWidth offsetHeight clientWidth clientHeight attachShadow prototype name setConfig hass".split(" ")); for (let e = new Element("div"); e && e !== Object.prototype; e = Object.getPrototypeOf(e)) for (const n of Object.getOwnPropertyNames(e)) HAUS.add(n); // Namen, die jedes Element oder jede Karte hat
const RUF = new Set("map filter find findIndex some every forEach reduce flatMap".split(" "));
function rueckwaerts() {
  const L = zerlege(quell.get(NEO3)), oben = bausteine(L), eigeneMethoden = new Set(), M = LISTE.motoren, neo = markup([L]);
  for (const [, T] of oben) if (ist(T[0], "class")) for (const n of glieder(T).keys()) eigeneMethoden.add(n);
  const melde = (tags, art, n, ort) => { // n muss bei einem der Motoren in der Liste stehen
    for (const t of tags) stelle.set(`${t}\t${n}`, (stelle.get(`${t}\t${n}`) || new Set()).add(ort));
    const da = tags.some((t) => { const E = M[t], eigen = worte(E.eigene_markup); if (art === "Zugriff") return n in (E.methoden || {}) || worte(`${E.felder} ${E.eigene}`).includes(n); if (art === "Wert") { const [v, f] = n.split("."), W = v === "klasse" ? { felder: E.klasse } : (E.werte || {})[v]; return !!W && worte(`${W.felder} ${W.eigene}`).includes(f); }
      if (art === "Einstellung") return n in (E.setzt || {}) || worte(((E.werte || {})._config || {}).felder).includes(n);
      if (art === "Selektor") { const gut = (s) => { if (!s || (E.selektoren || []).includes(s)) return true; const m = /^(?:(.*)[ >])?([^ >]+)$/.exec(s); return !!m && teile(m[2]).some((x) => eigen.includes(x)) && gut(m[1]); }; return gut(n); } // eigene Teile dürfen in einem bekannten Rahmen stehen
      const fn = /^\[data-fn=(.+)\]$/.exec(n); if (fn && wortteile(E).has("[data-fn]")) return Object.values(E.funktionen || {}).some((x) => worte(x).includes(fn[1])); return art === "Markup" ? wortteile(E).has(n) || eigen.includes(n) : worte(E[art.toLowerCase()]).includes(n); });
    return check(`Neo 3 → Liste: ${art} ${n} in ${ort}`, da, `steht nicht in tests/neo3_schnittstelle.json bei ${tags.join(" oder ")}${art === "Selektor" ? " (selektoren, genau so geschrieben)" : ""}`);
  };
  const ort1 = (n, g) => (g ? `${n}.${g}` : n), orte = []; for (const [n, T] of oben) { const G = ist(T[0], "class") ? glieder(T) : new Map(); if (G.size) for (const [g, X] of G) orte.push([n, g, X]); else orte.push([n, "", T]); }
  for (const [n, g, T] of orte) {
    const ort = ort1(n, g), kz = { ...(LISTE.kuerzel[n] || {}), ...(g ? LISTE.kuerzel[ort] : {}) }, V = new Map(), W = new Map(), S = new Map(), listeAus = (x) => [].concat(x);
    // V: Name → Motoren, W: Name → [Motoren, Rückgabe], S: Name → [Motoren, Weg], deren Schattenbaum er ist oder ein Teil davon (Weg = Selektor bis dorthin, null = unbekannt)
    for (const [k, x] of Object.entries(kz)) { const [m, w] = [listeAus(x).map((y) => y.split(":")[0]), listeAus(x)[0].split(":")[1]]; if (w === "markup") S.set(k, [m, null]); else if (w) W.set(k, [m, w]); else V.set(k, m); }
    const angaben = new Set(); { const a = T.findIndex((t) => ist(t, "(")); if (a >= 0) for (const t of T.slice(a, bis(T, a))) if (t.a === "id") angaben.add(t.v); }
    for (const k of Object.keys(LISTE.kuerzel[ort] || {})) if (!k.includes(".")) check(`Kürzel ${k} in ${ort}`, angaben.has(k) || T.some((t) => t.a === "id" && t.v === k), "gibt es dort nicht mehr, die Liste (kuerzel) nachziehen");
    /* Empfänger vor dem Punkt bei i: „this._mot“, „A“, „x[…].prototype“ … */
    const kopf = (F, i) => { let k = i - 1, s = ""; for (;;) { const t = F[k]; if (!t) break; if (t.a === "p" && ")]".includes(t.v)) { let d = 0, e = k; for (; e >= 0; e--) if (F[e].a === "p") { if (")]}".includes(F[e].v)) d++; else if (AUF[F[e].v] && !--d) break; } s = (t.v === ")" ? "()" : "[]") + s; k = e - 1; if (F[k] && (F[k].a === "id" || (F[k].a === "p" && ")]".includes(F[k].v)))) continue; break; } if (t.a !== "id") break; s = t.v + s; if (ist(F[k - 1], ".") || ist(F[k - 1], "?.")) { s = "." + s; k -= 2; continue; } break; } return s; };
    /* Motoren, für die ein Empfänger steht; null = keiner */
    const mot = (r) => { if (V.has(r)) return V.get(r); for (const [k, u] of Object.entries(LISTE.ueber)) if (r.endsWith(`.${k}`)) { const v = mot(r.slice(0, -k.length - 1)); if (v) return [u]; } return null; };
    const baum = (r) => { if (S.has(r)) return S.get(r); const m = /^(.*)\.shadowRoot$/.exec(r); const v = m && mot(m[1]); return v ? [v, ""] : null; };
    /* Selektoren einer Abfrage ab einem Teil des Schattenbaums, vom Schattenbaum aus geschrieben */
    const ab = (weg, s) => (weg == null ? null : ganze(s).map((x) => (weg ? `${weg} ${x}` : x)));
    for (let runde = 0; runde < 3; runde++) ueberall(T, (F, i) => { // Kürzel sammeln (mehrere Runden: C = A._ctl nach A = this._mot)
      if (!(F[i].a === "id" && ist(F[i + 1], "=") && !ist(F[i - 1], "."))) return; const x = F[i].v; let k = i + 2;
      if (F[k] && F[k].a === "id" && ist(F[k + 1], "?")) k += 2; // da ? S._fpPlan() : null
      else if (F[k] && F[k].a === "id" && ist(F[k + 1], "&&")) k += 2; // kopf && kopf.querySelector(…)
      let e = k; while (F[e] && F[e].a === "id" && ist(F[e + 1], ".")) e += 2; const r = kopf(F, e + 1), nach = F[e + 1], end = !nach || (nach.a === "p" && [",", ";", ")", "&&", "||", ":", "?"].includes(nach.v)), p = r.lastIndexOf("."), vor = r.slice(0, p), lz = r.slice(p + 1);
      if (end && mot(r)) V.set(x, mot(r)); else if (end && baum(r)) S.set(x, baum(r)); else if (r === "this" && end) V.set(x, V.get("this") || null);
      if (/^(querySelector(All)?|getElementById)$/.test(lz) && baum(vor)) { const a = ist(nach, "(") && F[e + 2], w = a && (a.a === "s" || a.a === "t") ? ab(baum(vor)[1], (lz === "getElementById" ? "#" : "") + flach(a)) : null; S.set(x, [baum(vor)[0], w && w.length === 1 ? w[0] : null]); }
      if (p > 0 && mot(vor) && mot(vor).some((t) => (M[t].werte || {})[lz])) W.set(x, [mot(vor), lz]);
    });
    const felder = (F, i, tags, w, ab) => { // Kette hinter einem Rückgabe-Wert: X.a.b.map((x) => x.c …)
      for (let k = ab; F[k];) {
        if (ist(F[k], "[") || ist(F[k], "(")) { k = bis(F, k); continue; } if (!ist(F[k], ".") && !ist(F[k], "?.")) break; const n = F[k + 1]; if (!n || n.a !== "id") break;
        if (RUF.has(n.v) && ist(F[k + 2], "(")) { const e = bis(F, k + 2), q = ist(F[k + 3], "(") ? k + 4 : k + 3, p = F[q]; if (p && p.a === "id") ueberall(F.slice(q + 1, e), (H, j) => { if (H[j].a === "id" && H[j].v === p.v && !ist(H[j - 1], ".") && ist(H[j + 1], ".") && !BUILTIN.has(H[j + 2].v)) melde(tags, "Wert", `${w}.${H[j + 2].v}`, ort); }); k = e; continue; }
        if (!BUILTIN.has(n.v)) melde(tags, "Wert", `${w}.${n.v}`, ort); k += 2;
      }
    };
    ueberall(T, (F, i) => {
      const t = F[i], punkt = ist(F[i - 1], ".") || ist(F[i - 1], "?.");
      if (t.a === "id" && punkt && /^_[A-Za-z]/.test(t.v)) { // X._name
        const r = kopf(F, i - 1), m = mot(r);
        if (m) {
          melde(m, "Zugriff", t.v, ort); const ruf = ist(F[i + 1], "("), nach = ruf ? bis(F, i + 1) : i + 1;
          if (m.some((x) => (M[x].werte || {})[t.v]) && !LISTE.ueber[t.v]) felder(F, i, m, t.v, nach); const a = F.slice(i + 2, nach - 1);
          if (ruf && ["_t", "_tv"].includes(t.v) && a.length && a[0].a === "s") melde(m, "Texte", a[0].v + (t.v === "_tv" && a[2] && a[2].a === "s" ? a[2].v : ""), ort);
          else if (ruf && a.length === 1 && a[0].a === "s" && ["_v", "_t2", "_ent", "_bid"].includes(t.v)) melde(m, "Kennwerte", a[0].v, ort);
        } else if (r === "this" || r === "super" || V.has(r)) check(`Neo 3: ${r}.${t.v} in ${ort}`, ist(oben.get(n) && oben.get(n)[0], "class") || V.has(r), `„${r}“ ist hier vermutlich eine der bisherigen Karten: „${n}“ in tests/neo3_schnittstelle.json unter kuerzel eintragen`);
        else if (!(oben.has(r) || (/\.prototype$/.test(r) && eigeneMethoden.has(t.v)) || worte(LISTE.eigene_merker).includes(t.v))) check(`Neo 3: ${r}.${t.v} in ${ort}`, false, `unbekannter Empfänger „${r}“. Ist es eine der bisherigen Karten, in tests/neo3_schnittstelle.json unter kuerzel eintragen`);
      }
      if (t.a === "id" && punkt && !/^_/.test(t.v) && !HAUS.has(t.v)) { // X.name ohne Unterstrich: was kein Element von Haus aus hat, gehört der bisherigen Karte
        const r = kopf(F, i - 1), m = mot(r); if (m && !(r === "this" && eigeneMethoden.has(t.v))) melde(m, "Zugriff", t.v, ort);
      }
      if (t.a === "id" && punkt && ist(F[i + 1], "(") && F[i + 2] && F[i + 2].a === "s") { // x.getAttribute("aria-label"), x.classList.contains("warn")
        const r = kopf(F, i - 1), b = baum(r.replace(/\.classList$/, "")) || (mot(r) ? [mot(r)] : null); if (b && /^(get|has)Attribute$/.test(t.v)) melde(b[0], "Markup", `[${F[i + 2].v}]`, ort); if (b && t.v === "contains" && /\.classList$/.test(r)) melde(b[0], "Markup", `.${F[i + 2].v}`, ort);
      }
      if (t.a === "r" && ist(F[i + 1], ".") && ["test", "exec"].includes(F[i + 2].v) && ist(F[i + 3], "(")) { let e = i + 4; while (ist(F[e + 1], ".")) e += 2; const r = kopf(F, e + 1), b = /\.className$/.test(r) && baum(r.slice(0, -10)); if (b) for (const w of t.v.replace(/\/[a-z]*$/, "").replace(/\\[a-zA-Z]/g, " ").match(/[A-Za-z][\w-]*/g) || []) melde(b[0], "Markup", `.${w}`, ort); }
      if (V.get("this") && ((t.a === "id" && !punkt && /^_[A-Za-z]/.test(t.v) && ist(F[i + 1], "(")) || (t.a === "s" && /^_[A-Za-z]\w*$/.test(t.v)))) melde(V.get("this"), "Zugriff", t.v, ort);
      if (t.a === "id" && W.has(t.v) && !punkt) felder(F, i, ...W.get(t.v), i + 1);
      if (t.a === "p" && t.v === "[" && !V.get("this") && F[i - 1] && F[i - 1].a === "id" && mot(kopf(F, i))) check(`Neo 3: ${F[i - 1].v}[…] in ${ort}`, false, "Zugriff über einen berechneten Namen, den kann der Wächter nicht prüfen");
      if (t.a === "p" && t.v === "}" && ist(F[i + 1], "=") && F[i + 2]) { let e = i + 2; while (ist(F[e + 1], ".")) e += 2; if (mot(kopf(F, e + 1))) check(`Neo 3: { … } = ${kopf(F, e + 1)} in ${ort}`, false, "bitte X._name schreiben, Zerlegtes sieht der Wächter nicht"); }
      // Selektoren und data-Attribute
      const tags = [...new Set([...V.values(), ...[...S.values()].map((x) => x[0])].flat().filter(Boolean))]; if (!tags.length) return;
      if (t.a === "id" && punkt && ist(F[i - 2], "dataset") && !neo.has(`[data-${t.v}]`)) melde(tags, "Markup", `[data-${t.v}]`, ort);
      if ((t.a === "s" || t.a === "t") && !(ist(F[i - 1], "(") && F[i - 2] && F[i - 2].v === "replaceSync")) {
        const s = flach(t), art = ist(F[i - 1], "(") && F[i - 2] && /^(querySelector(All)?|closest|matches|getElementById)$/.test(F[i - 2].v) ? F[i - 2].v : "", b = art && baum(kopf(F, i - 3)), w = b && /^(query|getE)/.test(art) ? ab(b[1], (art === "getElementById" ? "#" : "") + s) : null;
        if (w) for (const x of w) melde(b[0], "Selektor", x, ort); // Abfrage im Schattenbaum einer bisherigen Karte: genau so in der Liste
        else if (art || /^(\.[a-z]|\[data-|ha-card$)/.test(s)) for (const x of ganze(s)) { const drin = !b && tags.filter((y) => (M[y].selektoren || []).includes(x)); if (drin && drin.length) { melde(drin, "Selektor", x, ort); continue; } const fremd = teile(x).filter((y) => b || !(neo.has(y) || neo.has(y.replace(/=.*\]/, "]")))); for (const y of fremd) melde(b ? b[0] : tags, "Markup", y, ort); }
      }
    });
  }
  // Stylesheets, die Neo 3 in den Schattenbaum der bisherigen Karten legt: X.motorCss (in oder nach der Klasse) und der gemeinsame Teil (replaceSync)
  const texte = (T) => { const o = []; ueberall(T, (F, i) => { if (F[i].a === "s" || F[i].a === "t") o.push(flach(F[i])); }); return o; }, motorVon = (k) => [].concat((LISTE.kuerzel[k] || {})["this._mot"] || []), legt = (tags, css, ort) => { for (const x of regeln(css)) melde(tags, "Selektor", x, ort); };
  for (const [n, g, T] of [...orte, ...[...oben].filter(([n]) => /\.motorCss$/.test(n)).map(([n, T]) => [n.split(".")[0], "motorCss", T])]) if (g === "motorCss") { const m = motorVon(n); if (check(`Kürzel für ${n}.motorCss`, m.length > 0, `„${n}“ mit this._mot in tests/neo3_schnittstelle.json unter kuerzel eintragen`)) for (const c of texte(T)) legt(m, c, `${n}.motorCss`); }
  const jeder = [...new Set(Object.keys(LISTE.kuerzel).flatMap(motorVon))].filter((t) => !M[t].nur_wenn_da && !M[t].vorab);
  for (const [n, g, T] of orte) ueberall(T, (F, i) => { if (F[i].a === "id" && F[i].v === "replaceSync" && ist(F[i + 1], "(")) for (const t of jeder) for (const c of F.slice(i + 2, bis(F, i + 1) - 1)) if (c.a === "s" || c.a === "t") legt([t], flach(c), `${n}.${g}`); });
  // Welche Karte hinter einer Klasse steckt (static motor), muss zum Kürzel passen; Einstellungen, die Neo 3 ihr gibt; Kartentypen
  for (const [n, g, T] of orte) if (g === "motor") { const w = T.flatMap((x, i) => (x.a === "s" ? [x.v] : i && x.a === "id" && oben.has(x.v) ? texte(oben.get(x.v)) : [])); check(`${n}: static motor ist das Kürzel this._mot`, w.length > 0 && w.every((x) => motorVon(n).includes(x)), `Neo 3 legt „${w.join(" oder ") || "?"}“ an, die Liste (kuerzel) meint „${motorVon(n).join(" oder ") || "nichts"}“`); }
  for (const [n, g, T] of orte) if (g === "_motorConfig" && motorVon(n).length) { const r = T.findIndex((t, i) => ist(t, "return") && ist(T[i + 1], "{")); if (r >= 0) for (let k = r + 2, e = bis(T, r + 1) - 1; k < e; k = AUF[T[k].a === "p" && T[k].v] ? bis(T, k) : k + 1) if (T[k].a === "id" && ist(T[k + 1], ":") && T[k].v !== "type") { const W = T[k + 2]; melde(motorVon(n), "Einstellung", T[k].v, ort1(n, g)); const s = (M[motorVon(n)[0]].setzt || {})[T[k].v]; if (s != null) check(`${n}: ${T[k].v} ist „${s}“`, W.a === "s" && W.v === s, "Wert in Neo 3 und in der Liste (setzt) verschieden"); }
    T.forEach((t, i) => { if (ist(t, ".") && T[i + 1].a === "id" && ist(T[i + 2], "=") && T[i - 1].a === "id" && T[i - 1].v !== "this") melde(motorVon(n), "Einstellung", T[i + 1].v, ort1(n, g)); }); }
  const bekannt = new Set([...Object.keys(M), ...worte(LISTE.meldet_an)].flatMap((t) => [t, t.replace(/^ll-strategy-(dashboard|view)-/, "")])), typen = new Map();
  for (const [n, g, T] of orte) for (const s of texte(T)) for (const m of s.matchAll(/custom:([a-z][\w-]*)|^((?!ha-)[a-z]\w*(?:-\w+)*-(?:card|editor)|ll-strategy-[\w-]+)$/g)) typen.set(m[1] || m[2], ort1(n, g));
  for (const [t, ort] of typen) check(`Neo 3 → Liste: Karte ${t} in ${ort}`, bekannt.has(t), "weder unter motoren noch unter meldet_an");
  // Kopiertes Markup: Was Neo 3 darin gestaltet, muss die bisherige Karte dort schreiben
  const css = [...oben].filter(([n]) => /_CSS$/.test(n)).flatMap(([, T]) => T.filter((t) => t.a === "t")).map((t) => flach(t).replace(/\/\*[\s\S]*?\*\//g, " ")).join("\n"), K = LISTE.kopiertes_markup; let kopien = 0;
  for (const x of regeln(css)) { const m = new RegExp(`(?:^|[\\s>])\\${K.in}([\\s>].+)$`).exec(x); if (m) { kopien++; melde([K.karte], "Selektor", `${K.aus}>${m[1].slice(1).replace(/\.(hit|arg)\b/g, (y) => (worte(M[K.karte].eigene_markup).includes(y) ? "" : y))}`, "N3_CSS"); } }
  check("Neo 3 gestaltet das kopierte Markup", kopien > 3, `in N3_CSS gibt es keine Regeln für „${K.in}“ mehr, kopiertes_markup in der Liste nachziehen`);
  for (const m of new Set([...css.matchAll(/var\((--[\w-]+)\)/g)].map((x) => x[1]))) if (!neo.has(m)) melde([K.karte], "Markup", m, "N3_CSS");
  // Einträge, die niemand mehr braucht: nur ein Hinweis
  for (const [tag, E] of Object.entries(M)) if (!E.vorab) { const z = [...Object.keys(E.methoden || {}), ...worte(`${E.felder || ""} ${E.markup || ""} ${E.kennwerte || ""}`), ...(E.selektoren || []), ...Object.entries(E.werte || {}).flatMap(([v, W]) => (worte(W.felder).some((f) => stelle.has(`${tag}\t${v}.${f}`)) ? [] : [v]))].filter((n) => !["setConfig", "hass"].includes(n) && ![...stelle.keys()].some((k) => k === `${tag}\t${n}` || k.startsWith(`${tag}\t${n}.`))); if (z.length) hinweise.push(`${tag}: steht in der Liste, in Neo 3 aber nicht so zu finden, dass Richtung 2 es sieht (von Hand eingetragen oder nicht mehr gebraucht): ${z.join(" ")}`); }
  return oben.size;
}
/* ---------- Lauf ---------- */
await lade(dateien.map((d) => path.join(ORDNER, d))); for (const tag of Object.keys(LISTE.motoren)) MOT.set(tag, motor(tag));
await lade([NEO3]);
for (const n of worte(LISTE.meldet_an)) check(`Neo 3 meldet ${n} an`, !!customElements.get(n), "fehlt nach dem Laden aller Karten");
check("Neo 3 ist gelesen", rueckwaerts() > 10); vorwaerts();
if (process.argv.includes("-v")) for (const h of hinweise) console.log(`· ${h}`); const offen = Object.keys(LISTE.motoren).filter((t) => !MOT.get(t) && LISTE.motoren[t].nur_wenn_da);
if (rot.length) console.log([...new Set(rot)].map((x) => `✗ ${x}`).join("\n") + "\n\nWas tun: Passt Neo 3 (karten/pv-auswertung-neo3-card.js) nicht mehr zu einer Karte, erst Neo 3 anpassen, dann die Liste tests/neo3_schnittstelle.json.");
console.log(`neo3_schnittstelle_test: ${ok} geprüft, ${new Set(rot).size} fehlgeschlagen${offen.length ? ` · nicht geprüft, weil die Karte hier nicht liegt: ${offen.join(", ")}` : ""}`);
process.exit(rot.length ? 1 : 0);
