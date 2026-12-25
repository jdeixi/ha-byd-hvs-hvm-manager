// Eigene Karten und Neo 3 in zwölf Sprachen: Texte, Werkzeug und Verhalten der Karten – ohne Browser und ohne Zusatzpakete.
//   node tests/karten_sprachen_test.mjs   (mit -v jede Prüfung; läuft auch über tests/test_karten_sprachen.py)
//   KARTEN_ORDNER=<Ordner> node …         prüft die Karten eines anderen Ordners (Vorgabe: karten/)
// 1) Die echten Texte: Eine Sprache, die in einer Datei steht, muss dort ganz und nach den Regeln sein. PFLICHT nennt die,
//    die da sein müssen.
// 2) Das Werkzeug: Was es ablehnt und was es schreibt.
// 3) Die Karten mit erfundenen Texten in allen zehn Sprachen: Sprachwahl, Mehrzahl, Rückfall auf Englisch, Monate, Prozente,
//    Himmelsrichtungen. So ist das Verhalten geprüft, auch solange es eine Übersetzung noch nicht gibt.
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

// Sprachen, die in jeder der sechs Karten vollständig sein müssen
const PFLICHT = ["it", "fr", "es", "pt", "cs", "pl", "sl", "hr", "sk", "nl"];

const HIER = path.dirname(fileURLToPath(import.meta.url)),
  W = await import(pathToFileURL(path.join(HIER, "..", "werkzeuge", "karten_sprachen.mjs")));
const ORDNER = path.resolve(process.env.KARTEN_ORDNER || W.ORDNER),
  NEO = "pv-auswertung-neo3-card",
  KARTEN = Object.keys(W.KARTEN),
  ZEHN = W.SPRACHEN;
let ok = 0,
  fail = 0;
const J = JSON.stringify,
  laut = process.argv.includes("-v");
const check = (n, c, i = "") => {
  c ? ok++ : fail++;
  if (!c || laut) console.log(`${c ? "✓" : "✗"} ${n}${c ? "" : `  ${typeof i === "string" ? i : J(i)}`}`);
};
const gleich = (n, a, b) => check(n, J(a) === J(b), `${J(a)} statt ${J(b)}`);
const wirft = (n, f, s) => {
  let m = null;
  try {
    f();
  } catch (e) {
    m = e.message;
  }
  check(n, m != null && m.includes(s), `${J(m)} statt … ${J(s)} …`);
};
const lies = (k) => fs.readFileSync(path.join(ORDNER, `${k}.js`), "utf8");

/* ---------- Regeln für einen Satz Texte ---------- */
// Formen der Mehrzahl, je Sprache genau diese. „many“ gilt auf Tschechisch und Slowakisch nur für Kommazahlen, auf Polnisch
// ab 5. it, fr, es und pt kennen „many“ nur für glatte Millionen, dort darf es fehlen
const FORMEN = {
  sl: "few one other two",
  hr: "few one other",
  cs: "few many one other",
  sk: "few many one other",
  pl: "few many one other",
};
const formen = (l) => FORMEN[l] || "one other",
  FREI = { it: "many", fr: "many", es: "many", pt: "many" },
  SLAWISCH = Object.keys(FORMEN);
// Vor {n} steht hier eine Zahl. Kleiner als 2 wird sie nur bei Texten, die schon auf Deutsch ein Objekt sind
const ZAEHLT = {
  "haus-grundlast-card": ["nights", "avg_n", "trend_ab", "dev.more", "dev.small", "dev.old", "no.night_h", "dev.n"],
  "haus-verbraucher-card": ["devn", "bad.more"],
  "pv-ertrag-card": ["d.title", "m.few", "d.none", "x.soll.kwp", "x.soll.abs", "e.soon"],
  "pv-energiefluss-card": [],
  "dashboard-energiefluss": [],
  [NEO]: ["es.warns", "es.base_days", "es.scene", "ak.m_more", "ak.in_14", "ed.intro", "ed.intro_own", "ed.max", "err.max"],
};
// Eng: Die Zeile im Bild bricht nicht um. Wie viele Zeichen es höchstens sind und was für die Platzhalter steht, sagt die
// Datei des Übersetzungswerkzeugs (werkzeuge/uebersetzen.py) – so prüfen beide dasselbe
const BSP = JSON.parse(fs.readFileSync(path.join(HIER, "..", "werkzeuge", "sprachen", "beispiele.json"), "utf8"));
const ENG = Object.fromEntries([...KARTEN, NEO].map((k) => [k, {}]));
for (const [id, max] of Object.entries(BSP.laengen)) {
  const [art, k, x] = id.split(":");
  if (art !== "karte") continue; // Dialoge und Python-Texte prüft das Werkzeug allein
  if (!ENG[k]) throw new Error(`beispiele.json, laengen: Die Karte ${k} gibt es nicht`);
  ENG[k][x] = { max, werte: { ...BSP.platzhalter, ...BSP.je_gruppe[`karte:${k}`], ...BSP.je_text[id] } };
}
const lang = (s, { werte }) => s.replace(/\{(\w+)\}/g, (m, n) => werte[n] ?? m).length;
const teile = (t) => (t && typeof t === "object" ? Object.entries(t) : [["", t]]);
const platz = (s) =>
  [...String(s).matchAll(/\{\w+\}/g)]
    .map((x) => x[0])
    .sort()
    .join(" ");
const rand = (s) => [/^\s*/.exec(s)[0], /\s*$/.exec(s)[0]].join("|");

/* Alle Verstöße einer Sprache, [] = in Ordnung. zaehlt: Texte, die in slawischen Sprachen eine Mehrzahl brauchen */
function verstoesse(l, T, de, zaehlt = [], eng = {}) {
  const O = [],
    sag = (k, was) => O.push(`${k}: ${was}`);
  for (const k of Object.keys(de)) if (!(k in T)) sag(k, "fehlt");
  for (const [k, t] of Object.entries(T)) {
    if (!(k in de)) {
      sag(k, "gibt es auf Deutsch nicht");
      continue;
    }
    const D = Object.fromEntries(teile(de[k])),
      viel = typeof t === "object",
      vor = D.other != null ? D.other : D[""];
    const da = viel
      ? Object.keys(t)
          .filter((f) => f !== FREI[l])
          .sort()
          .join(" ")
      : formen(l);
    if (da !== formen(l)) sag(k, `Formen ${da} statt ${formen(l)}`);
    // Beginnt nach {n} ein Wort, braucht es dort Formen. Steht die Zahl allein („Nächte: {n}“), genügt ein Text
    if (
      !viel &&
      SLAWISCH.includes(l) &&
      (zaehlt.includes(k) || typeof de[k] === "object") &&
      /\{n\}[\s\u00a0\u202f]+\p{L}/u.test(t)
    )
      sag(k, "braucht eine Mehrzahl");
    for (const [f, s] of teile(t)) {
      // „one“ darf die Zahl weglassen („den“), aber nicht, wo es noch andere Zahlen meint: sl 101, hr 21, fr und pt auch 0.
      // Lässt schon Deutsch sie weg, kommen diese Zahlen dort nicht vor
      const wo = f ? `${k}.${f}` : k,
        ohne = /^(sl|hr|fr|pt)$/.test(l) ? vor : vor.replace("{n}", ""),
        soll = f === "one" ? [vor, ohne, D.one != null ? D.one : vor] : [vor];
      const passt = [...new Set(soll.map(platz))];
      if (!passt.includes(platz(s))) sag(wo, `Platzhalter ${platz(s) || "keine"} statt ${passt.join(" oder ")}`);
      if (rand(s) !== rand(vor)) sag(wo, "Leerzeichen am Rand wie auf Deutsch");
      for (const c of `<>&"'`) if (s.includes(c) && !vor.includes(c)) sag(wo, `Zeichen ${c}`);
      if (eng[k] && lang(s, eng[k]) > eng[k].max) sag(wo, `${lang(s, eng[k])} Zeichen, höchstens ${eng[k].max}`);
    }
  }
  return O;
}

/* ---------- 1) die echten Texte ---------- */
/* Tabelle aus Neo 3: dort stehen alle Sprachen in einem Block, einer je Zeile */
const neoTexte = (s) => JSON.parse(/\/\/ I18N-START[^\n]*\nconst N3_I18N = (\{\n[\s\S]*?\n\});\n\/\/ I18N-END/.exec(s)[1]);
const STAND = Object.fromEntries(KARTEN.map((k) => [k, { ...W.tabelle(k, lies(k)).texte, ...W.quelle(k, ORDNER) }]));
STAND[NEO] = neoTexte(lies(NEO));
for (const [k, T] of Object.entries(STAND)) {
  gleich(`${k}: Deutsch und Englisch haben dieselben Texte`, Object.keys(T.en).sort(), Object.keys(T.de).sort());
  for (const x of Object.keys(T.de))
    gleich(`${k}: ${x}, Platzhalter auf Englisch`, platz(teile(T.en[x]).at(-1)[1]), platz(teile(T.de[x]).at(-1)[1]));
  gleich(
    `${k}: nur bekannte Sprachen`,
    Object.keys(T).filter((l) => !["de", "en", ...ZEHN].includes(l)),
    [],
  );
  for (const l of ZEHN) {
    if (T[l] && Object.keys(T[l]).length) gleich(`${k}: ${l}`, verstoesse(l, T[l], T.de, ZAEHLT[k], ENG[k]), []);
    else check(`${k}: ${l} ist da`, !PFLICHT.includes(l), "steht in PFLICHT, die Texte fehlen");
  }
  for (const x of [...(ZAEHLT[k] || []), ...Object.keys(ENG[k] || {})])
    check(`${k}: Regel für ${x} meint einen Text`, x in T.de, "gibt es nicht mehr");
  for (const [x, e] of Object.entries(ENG[k]))
    for (const l of ["de", "en"])
      check(`${k}: ${x} hat auf ${l} Platz`, lang(T[l][x], e) <= e.max, `${lang(T[l][x], e)} Zeichen, höchstens ${e.max}`);
}
for (const k of KARTEN)
  check(
    `${k}: der Block ist auf dem Stand der JSON-Datei`,
    W.karteMit(k, lies(k), W.quelle(k, ORDNER)) === lies(k),
    "node werkzeuge/karten_sprachen.mjs --schreiben",
  );

// Die Regeln selbst: Jede muss anschlagen
{
  const de = { a: "{n} Tage", b: " am Rand", c: { one: "Eine Fläche", other: "{n} Flächen" }, d: "Text", e: "voll um {t}" };
  const gut = {
    a: { one: "{n} den", few: "{n} dny", many: "{n} dne", other: "{n} dní" },
    b: " x",
    c: { one: "Jedna", few: "{n} a", many: "{n} b", other: "{n} c" },
    d: "x",
    e: "plný {t}",
  };
  const V = (x, l = "cs") => verstoesse(l, { ...gut, ...x }, de, ["a"], { e: { max: 12, werte: { t: "~00:00" } } }),
    { d, ...ohneD } = gut;
  gleich("Regeln: ein guter Satz", V({}), []);
  gleich("Regeln: Text fehlt", verstoesse("cs", ohneD, de), ["d: fehlt"]);
  gleich("Regeln: Text zu viel", V({ z: "x" }), ["z: gibt es auf Deutsch nicht"]);
  gleich("Regeln: Form fehlt", V({ a: { one: "{n} den", other: "{n} dní" } }), [
    "a: Formen one other statt few many one other",
  ]);
  gleich("Regeln: keine Mehrzahl", V({ a: "{n} dní" }), ["a: braucht eine Mehrzahl"]);
  gleich("Regeln: Zahl steht allein", V({ a: "Dny: {n}" }), []);
  gleich("Regeln: „one“ ohne Zahl", V({ a: { ...gut.a, one: "den" } }), []);
  const hr = { a: { one: "noć", few: "{n} noći", other: "{n} noći" }, c: "Plohe: {n}" };
  gleich("Regeln: „one“ ohne Zahl, wo es auch 21 heißt", V(hr, "hr"), ["a.one: Platzhalter keine statt {n}"]);
  const fr = (one) => V({ a: { one, other: "{n} jours" }, c: "{n} x" }, "fr");
  gleich("Regeln: „one“ ohne Zahl, wo es auch 0 heißt", fr("un jour"), ["a.one: Platzhalter keine statt {n}"]);
  gleich(
    "Regeln: „many“ ist frei",
    V({ a: { one: "{n} jour", many: "{n} jours", other: "{n} jours" }, c: "{n} x" }, "fr"),
    [],
  );
  gleich("Regeln: Zahl fehlt in „few“", V({ c: { ...gut.c, few: "dvě" } }), ["c.few: Platzhalter keine statt {n}"]);
  gleich("Regeln: Rand", V({ b: "x" }), ["b: Leerzeichen am Rand wie auf Deutsch"]);
  gleich("Regeln: Zeichen", V({ d: `<b> "x"` }), ["d: Zeichen <", "d: Zeichen >", `d: Zeichen "`]);
  gleich("Regeln: zu lang", V({ e: "plně nabito {t}" }), ["e: 18 Zeichen, höchstens 12"]);
}

/* ---------- 2) Werkzeug ---------- */
const TMP = fs.mkdtempSync(path.join(os.tmpdir(), "karten-sprachen-"));
process.on("exit", () => fs.rmSync(TMP, { recursive: true, force: true }));
{
  const k = "haus-grundlast-card",
    datei = path.join(TMP, `${k}.i18n.json`),
    mit = (d) => {
      fs.writeFileSync(datei, typeof d === "string" ? d : J(d));
      return W.quelle(k, TMP);
    };
  gleich("Werkzeug: ohne Datei nichts", W.quelle(k, TMP), {});
  gleich("Werkzeug: leer wie auf Englisch", mit({ fr: { "ed.hour": "" } }), { fr: { "ed.hour": "" } });
  wirft("Werkzeug: kein JSON", () => mit("{"), "ist kein JSON");
  wirft("Werkzeug: Liste", () => mit([]), "erwartet { Sprache");
  wirft("Werkzeug: unbekannte Sprache", () => mit({ sv: {} }), "Sprache „sv“");
  wirft("Werkzeug: Deutsch gehört in die Karte", () => mit({ de: { title: "x" } }), "Sprache „de“");
  wirft("Werkzeug: unbekannter Schlüssel", () => mit({ fr: { titel: "x" } }), "Den Schlüssel „titel“ gibt es nicht");
  for (const x of ["", " ", 1, null, [], {}, { one: "x" }, { other: "x", eins: "y" }, { other: "" }])
    wirft(`Werkzeug: ${J(x)} ist kein Text`, () => mit({ fr: { title: x } }), "weder Text noch eine Mehrzahl");
  const alt = lies(k),
    leer = W.karteMit(k, alt, {}),
    d = mit({ fr: { title: "Un\u2028 texte" }, it: { title: { one: "a", other: "b" } }, es: {} }),
    neu = W.karteMit(k, alt, d);
  const zeilen = neu.split("\n").filter((z) => !leer.split("\n").includes(z));
  gleich("Werkzeug: eine Zeile je Sprache, in fester Folge, leere nicht", zeilen, [
    `  it: {"title":{"one":"a","other":"b"}},`,
    `  fr: {"title":"Un\\u2028 texte"},`,
  ]);
  check("Werkzeug: zweimal geschrieben bleibt gleich", W.karteMit(k, neu, d) === neu && W.karteMit(k, neu, {}) === leer);
  check("Werkzeug: Deutsch und Englisch bleiben", W.tabelle(k, neu).roh === W.tabelle(k, alt).roh);
  wirft(
    "Werkzeug: Block an der falschen Stelle",
    () => W.karteMit(k, alt.replace("// I18N-START", "\n// I18N-START"), {}),
    "steht nicht gleich hinter der Tabelle",
  );
  wirft("Werkzeug: Tabelle fehlt", () => W.tabelle(k, "const X = 1;"), "nicht gefunden");
}

/* ---------- 3) die Karten mit erfundenen Texten ---------- */
const X = (globalThis.__KARTEN_TEST = {}),
  E = (globalThis.__EFN_TEST = {}),
  reg = new Map(),
  LS = new Map();
globalThis.HTMLElement = class {
  attachShadow() {
    return (this.shadowRoot = {
      innerHTML: "",
      addEventListener() {},
      querySelector: () => null,
      querySelectorAll: () => [],
    });
  }
  dispatchEvent() {}
};
globalThis.window = globalThis;
globalThis.addEventListener = globalThis.addEventListener || (() => {});
globalThis.document = { createElement: () => ({}), addEventListener() {} };
Object.defineProperty(globalThis, "localStorage", {
  configurable: true,
  value: { getItem: (k) => LS.get(k) || null, setItem: (k, v) => LS.set(k, v), removeItem: (k) => LS.delete(k) },
});
globalThis.customElements = {
  get: (n) => reg.get(n),
  define: (n, c) => reg.set(n, c),
  whenDefined: () => new Promise(() => {}),
};

/* „fr:“ vor dem englischen Text, bei Texten mit Zahl die Form dahinter: „fr:one:“. Je Karte fehlt ein Text (LUECKE). */
const LUECKE = {
  "haus-grundlast-card": "trend",
  "haus-verbraucher-card": "sub.top",
  "pv-ertrag-card": "load.no",
  "pv-energiefluss-card": "n.home",
  "dashboard-energiefluss": "eintrag",
  [NEO]: "es.t_nofull",
};
const NEO_LUECKE = "es.base_days"; // in Neo 3 fehlt auch ein Text mit Mehrzahl
const blind = (l, k, en) =>
  Object.fromEntries(
    Object.entries(en)
      .filter(([x]) => x !== LUECKE[k] && x !== NEO_LUECKE)
      .map(([x, t]) => {
        const s = teile(t).at(-1)[1];
        return [
          x,
          (ZAEHLT[k] || []).includes(x) || typeof t === "object"
            ? Object.fromEntries(
                formen(l)
                  .split(" ")
                  .map((f) => [f, `${l}:${f}:${s}`]),
              )
            : x === "es.plane"
              ? { hr: "{n}. ploha", fr: "Surface {n}" }[l] || `${l} {n}`
              : /^\{(m|month)\}/.test(s)
                ? s
                : `${l}:${s}`,
        ];
      }),
  );
const stumm = console.info;
console.info = () => {};
for (const k of KARTEN) {
  const s = lies(k);
  let neu;
  try {
    neu = W.karteMit(k, s, Object.fromEntries(ZEHN.map((l) => [l, blind(l, k, STAND[k].en)])));
  } catch (e) {
    neu = s;
  }
  fs.writeFileSync(path.join(TMP, `${k}.mjs`), neu);
  await import(pathToFileURL(path.join(TMP, `${k}.mjs`)));
}
{
  const s = lies(NEO),
    T = { de: STAND[NEO].de, en: STAND[NEO].en, ...Object.fromEntries(ZEHN.map((l) => [l, blind(l, NEO, STAND[NEO].en)])) };
  fs.writeFileSync(
    path.join(TMP, "neo.mjs"),
    s.replace(/(const N3_I18N = )\{\n[\s\S]*?\n\}(;\n\/\/ I18N-END)/, (m, a, b) => `${a}${J(T)}${b}`),
  );
  await import(pathToFileURL(path.join(TMP, "neo.mjs")));
}
console.info = stumm;

const ha = (language, country = "AT") => ({
  language,
  locale: { language },
  config: { country, currency: "EUR", time_zone: "Europe/Vienna" },
  states: {},
});
/* je Karte: Sprachwahl, Text, ein Schlüssel, der überall da ist, und der fehlende */
const K = {
  "haus-grundlast-card": [X.hglSprache, X.hglText, "title"],
  "haus-verbraucher-card": [X.vbSprache, X.vbText, "title"],
  "pv-ertrag-card": [X.pveSprache, X.pveText, "rad"],
  "pv-energiefluss-card": [E.efnSprache, E.efnText, "n.grid"],
  [NEO]: [(h, c) => X.n3Sprache(c, h), X.n3Text, "es.light"],
};
for (const [k, [spr, txt, da]] of Object.entries(K)) {
  const en = STAND[k].en,
    weg = LUECKE[k];
  check(`${k}: die geprüften Texte gibt es`, typeof en[da] === "string" && typeof en[weg] === "string", [da, weg]);
  gleich(
    `${k}: jede Sprache wird erkannt`,
    ZEHN.map((l) => spr(ha(l), {})),
    ZEHN,
  );
  gleich(
    `${k}: mit Land`,
    ["fr-CA", "pt-BR", "es-419", "de-AT", "en-GB", "FR"].map((l) => spr(ha(l), {})),
    ["fr", "pt", "es", "de", "en", "fr"],
  );
  gleich(
    `${k}: unbekannte Sprache ist Englisch`,
    ["sv", "nb", "qps-ploc"].map((l) => spr(ha(l), {})),
    ["en", "en", k === NEO ? "en" : "qps"],
  );
  gleich(
    `${k}: Sprache der Karte geht vor, „auto“ nicht`,
    [spr(ha("de"), { language: "pl" }), spr(ha("cs"), { language: "auto" }), spr(ha("cs"), { language: "de" })],
    ["pl", "cs", "de"],
  );
  gleich(
    `${k}: Text je Sprache`,
    ZEHN.map((l) => txt(l, da)),
    ZEHN.map((l) => `${l}:${en[da]}`),
  );
  gleich(
    `${k}: fehlt ein Text, steht er auf Englisch da`,
    ZEHN.map((l) => txt(l, weg)),
    ZEHN.map(() => en[weg]),
  );
}
// Mehrzahl: die Form der Sprache, bei einem englischen Ersatztext die englische
const FORM = [
  ["fr", 1, "one"],
  ["fr", 5, "other"],
  ["fr", 0, "one"],
  ["it", 0, "other"],
  ["it", 1000000, "other"], // dort hieße die Form „many“, sie darf fehlen
  ["pl", 1, "one"],
  ["pl", 3, "few"],
  ["pl", 5, "many"],
  ["pl", 22, "few"],
  ["cs", 3, "few"],
  ["cs", 5, "other"],
  ["sk", 2, "few"],
  ["sl", 1, "one"],
  ["sl", 2, "two"],
  ["sl", 4, "few"],
  ["sl", 5, "other"],
  ["sl", 101, "one"],
  ["hr", 21, "one"],
  ["hr", 22, "few"],
  ["hr", 25, "other"],
  ["nl", 1, "one"],
];
for (const [k, x] of [
  ["haus-grundlast-card", "nights"],
  ["haus-verbraucher-card", "devn"],
  ["pv-ertrag-card", "d.title"],
  [NEO, "es.warns"],
]) {
  gleich(
    `${k}: Mehrzahl`,
    FORM.map(([l, n]) => K[k][1](l, x, { n })),
    FORM.map(([l, n, f]) => `${l}:${f}:${STAND[k].en[x].replace("{n}", n)}`),
  );
}
gleich(
  "Neo 3: Mehrzahl nur auf Englisch da",
  [X.n3Text("pl", "es.base_days", { n: 5 }), X.n3Text("sl", "es.base_days", { n: 2 })],
  [5, 2].map((n) => STAND[NEO].en["es.base_days"].replace("{n}", n)),
);

// Prozent: nur Englisch ohne Abstand
const PZ = /\d(.?)%/u,
  luft = (s) => (PZ.exec(s) || [])[1];
const o = (l, c) => X.vbAnzeige(ha(l, c), {});
gleich(
  "Prozent mit Abstand",
  ["de", "fr", "cs"].map((l) => [luft(X.pvePct(12, l)), luft(X.n3Pct(12, l))].map((x) => !!x && !x.trim())),
  [
    [true, true],
    [true, true],
    [true, true],
  ],
);
gleich("Prozent auf Englisch", [X.pvePct(12, "en"), X.n3Pct(12, "en"), X.pvePct(12, "qps")], ["+12%", "+12%", "+12%"]);
{
  const F = Object.create((E.PvEnergieflussCard || X.HTMLElement || Object).prototype),
    p = (l) => {
      F._l = l;
      return F._pzl ? F._pzl() : null;
    };
  gleich(
    "PV-Energiefluss: Abstand vor %",
    ["de", "en", "qps", "fr", "pl"].map((l) => {
      const x = p(l);
      return x == null ? x : x.length;
    }),
    [1, 0, 0, 1, 1],
  );
}

// Verbraucher: Monate in der Sprache der Texte, im Satz und kurz unter den Balken
const monat = (l, kurz, c) => X.vbMonat(5, o(l, c), kurz);
gleich(
  "Verbraucher: Monat im Satz",
  ["de", "en", "fr", "cs", "pl", "hr"].map((l) => monat(l)),
  ["Juni", "June", "juin", "červen", "czerwiec", "lipanj"],
);
gleich(
  "Verbraucher: Monat kurz, ohne Tag",
  ["de", "en", "fr", "es", "pt", "nl"].map((l) => monat(l, true)),
  ["Juni", "Jun", "juin", "jun", "jun", "jun"],
);
gleich(
  "Verbraucher: Monate folgen der Sprache der Karte",
  [
    X.vbMonat(5, X.vbAnzeige(ha("de"), { language: "fr" })),
    X.vbMonat(5, X.vbAnzeige(ha("fr"), { language: "de" })),
    X.vbMonat(5, X.vbAnzeige(ha("sv"), {})),
  ],
  ["juin", "Juni", "June"],
);
// PV-Ertrag: Texte und Monate in einer Sprache, Satzanfang groß
gleich(
  "PV-Ertrag: Sprachen für Text, Zahl, Datum, Satz",
  [
    ["fr", "FR"],
    ["pt-BR", "BR"],
    ["sv", "SE"],
  ].map(([l, c]) => {
    const z = X.pveOrt(ha(l, c), {});
    return [z.l, z.z, z.s];
  }),
  [
    ["fr", "fr", "fr"],
    ["pt", "pt-BR", "pt-BR"],
    ["en", "sv", "en"],
  ],
);

// Neo 3: Monat am Satzanfang groß, sonst wie die Sprache ihn schreibt; ein Punkt am Ende nicht doppelt
gleich(
  "Neo 3: Monat am Satzanfang",
  [
    X.n3Text("fr", "es.run", { month: "juin", chg: "x" }),
    X.n3Text("cs", "es.t_days_month", { month: "červen", n: 3, p: 90, chg: "x" }),
    X.n3Text("fr", "es.base_month", { month: "juin" }),
  ],
  [
    "Juin so far x",
    "cs:few:On 3 bright days 90% of target on average. Červen: x against the previous year.",
    "fr:It has been too dark for a daily verdict. Based on juin.",
  ],
);
gleich(
  "Neo 3: kein doppelter Punkt",
  [
    X.n3Text("hr", "es.base_month", { month: "lipanj 2026." }),
    X.n3Text("de", "es.base_month", { month: "x." }),
    X.n3Text("en", "es.base_month", { month: "x." }),
  ].map((s) => s.slice(-3)),
  ["26.", "x..", "x.."],
);
gleich(
  "Neo 3: Zahlen im Formular",
  ["de", "en", "fr", "pl"].map((l) => X.n3Komma(7.5, l)),
  ["7,5", "7.5", "7,5", "7,5"],
);

/* Himmelsrichtungen. Je Sprache die 16 Kürzel, wie sie Wetterdienste und Nachschlagewerke dort schreiben, von Norden im
   Uhrzeigersinn. Sie stehen hier ausgeschrieben, weil derselbe Buchstabe je Sprache eine andere Richtung meint: S ist auf
   Tschechisch Norden, auf Italienisch Süden. */
const WIND = {
  de: "N NNO NO ONO O OSO SO SSO S SSW SW WSW W WNW NW NNW",
  en: "N NNE NE ENE E ESE SE SSE S SSW SW WSW W WNW NW NNW",
  pl: "N NNE NE ENE E ESE SE SSE S SSW SW WSW W WNW NW NNW",
  nl: "N NNO NO ONO O OZO ZO ZZO Z ZZW ZW WZW W WNW NW NNW",
  fr: "N NNE NE ENE E ESE SE SSE S SSO SO OSO O ONO NO NNO",
  it: "N NNE NE ENE E ESE SE SSE S SSO SO OSO O ONO NO NNO",
  es: "N NNE NE ENE E ESE SE SSE S SSO SO OSO O ONO NO NNO",
  pt: "N NNE NE ENE E ESE SE SSE S SSO SO OSO O ONO NO NNO",
  cs: "S SSV SV VSV V VJV JV JJV J JJZ JZ ZJZ Z ZSZ SZ SSZ",
  sk: "S SSV SV VSV V VJV JV JJV J JJZ JZ ZJZ Z ZSZ SZ SSZ",
  sl: "S SSV SV VSV V VJV JV JJV J JJZ JZ ZJZ Z ZSZ SZ SSZ",
  hr: "S SSI SI ISI I IJI JI JJI J JJZ JZ ZJZ Z ZSZ SZ SSZ",
};
gleich("Himmelsrichtungen: alle Sprachen", Object.keys(WIND).sort(), ["de", "en", ...ZEHN].sort());
const R = WIND.de.split(" ");
for (const [l, s] of Object.entries(WIND)) gleich(`Himmelsrichtungen: ${l}`, R.map((x) => X.n3Richtung(x, l)).join(" "), s);
gleich(
  "Himmelsrichtungen: englisch eingetragen, anderes bleibt",
  [X.n3Richtung("SE", "cs"), X.n3Richtung("se", "fr"), X.n3Richtung("Garage", "cs"), X.n3Richtung("", "fr")],
  ["JV", "SE", "Garage", ""],
);
gleich(
  "Neo 3: Zeile unter der Fläche",
  ["de", "en", "cs", "nl"].map((l) => X.n3Hinweis({ dir: "SO", tilt: 32.5, kwp: 7.5 }, l, 1)),
  ["SO · 32,5° · 7,5 kWp", "SE · 32.5° · 7.5 kWp", "JV · 32,5° · 7,5 kWp", "ZO · 32,5° · 7,5 kWp"],
);

fs.rmSync(TMP, { recursive: true, force: true });
console.log(`karten_sprachen_test: ${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
