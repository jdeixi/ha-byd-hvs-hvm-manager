// Kleine Browser-Nachbildung für tests/neo3_zeichnen_test.mjs: HTML lesen, Bäume umbauen, Selektoren, Ereignisse, eigene Elemente.
// Ohne Zusatzpakete und nur so viel, wie die Karten beim Zeichnen brauchen. Größen sind fest, Gestaltung (CSS) wird nicht gerechnet.
// Kennt sie einen Selektor nicht, wirft sie einen Fehler, statt still nichts zu finden.
const LEER = new Set("area base br col embed hr img input link meta source track wbr".split(" ")), ROH = new Set(["style", "script", "textarea", "title"]);
const NAMEN = { amp: "&", lt: "<", gt: ">", quot: '"', apos: "'", nbsp: "\u00a0" };
const lesbar = (s) => s.replace(/&(?:#(\d+)|#x([\da-f]+)|(\w+));/gi, (m, d, h, n) => (d ? String.fromCodePoint(+d) : h ? String.fromCodePoint(parseInt(h, 16)) : NAMEN[n] || m));
const text = (s) => String(s).replace(/[&<>\u00a0]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "\u00a0": "&nbsp;" })[c]), wert = (s) => String(s).replace(/[&"\u00a0]/g, (c) => ({ "&": "&amp;", '"': "&quot;", "\u00a0": "&nbsp;" })[c]);
const strich = (s) => s.replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`);

/* ---------- Selektoren ---------- */
const merk = new Map();
function lies(s) { // Text → Liste von Ketten [{ verb, teile: [Prüfung] }]
  if (merk.has(s)) return merk.get(s);
  let i = 0; const falsch = () => { throw new Error(`Die Nachbildung versteht den Selektor nicht: ${s} (Stelle ${i})`); }, name = () => { const m = /^-?[A-Za-z_][\w-]*|^--[\w-]+/.exec(s.slice(i)); if (!m) falsch(); i += m[0].length; return m[0]; };
  const klammer = () => { let t = 1; const a = ++i; for (; i < s.length && t; i++) if (s[i] === "(") t++; else if (s[i] === ")") t--; return s.slice(a, i - 1); };
  const einfach = () => { const T = [];
    for (;;) {
      const c = s[i];
      if (c === "*") { i++; T.push(() => true); } else if (c === ".") { i++; const n = name(); T.push((e) => { const c = e.__attr.get("class"); return !!c && c.includes(n) && c.split(/\s+/).includes(n); }); } else if (c === "#") { i++; const n = name(); T.push((e) => e.id === n); }
      else if (c === "[") { const m = /^\[\s*([\w-]+)\s*(?:([~|^$*]?=)\s*(?:"([^"]*)"|'([^']*)'|([^\]\s]+))\s*)?\]/.exec(s.slice(i)); if (!m) falsch(); i += m[0].length; const [, a, op] = m, v = m[3] ?? m[4] ?? m[5];
        T.push((e) => { const w = e.getAttribute(a); if (w == null) return false; if (!op) return true; if (op === "=") return w === v; if (op === "~=") return w.split(/\s+/).includes(v); if (op === "^=") return w.startsWith(v); if (op === "$=") return w.endsWith(v); if (op === "*=") return w.includes(v); return falsch(); }); }
      else if (c === ":") { i++; const n = name(), L = s[i] === "(" ? klammer() : null; if (n === "not") { const K = lies(L); T.push((e, w) => !trifft(e, K, w)); } else if (n === "is" || n === "where") { const K = lies(L); T.push((e, w) => trifft(e, K, w)); } else if (n === "scope") T.push((e, w) => e === w);
        else if (n === "checked") T.push((e) => !!e.checked); else if (n === "disabled") T.push((e) => e.hasAttribute("disabled")); else if (n === "modal") T.push((e) => !!e.__modal); else if (n === "first-child") T.push((e) => !e.previousElementSibling); else if (n === "last-child") T.push((e) => !e.nextElementSibling);
        else if (n === "focus-visible" || n === "hover" || n === "focus") T.push(() => false); else falsch(); }
      else if (/[A-Za-z]/.test(c || "")) { const n = name().toLowerCase(); T.push((e) => e.localName === n); } else break;
    }
    if (!T.length) falsch(); return T; };
  const O = []; let K = [], verb = "";
  for (; i < s.length;) { const m = /^\s*([>+~,])?\s*/.exec(s.slice(i)); i += m[0].length; if (i >= s.length) break; if (m[1] === ",") { O.push(K); K = []; verb = ""; } else if (K.length || m[1]) verb = m[1] || " "; K.push({ verb, teile: einfach() }); verb = ""; }
  O.push(K); merk.set(s, O); return O;
}
const passt = (e, K, k, w) => { // Kette K endet mit Glied k bei e
  if (!K[k].teile.every((f) => f(e, w))) return false; const v = K[k].verb; if (!k) return !v || (v === ">" ? e.parentNode === w : false);
  if (v === ">") return !!e.parentElement && passt(e.parentElement, K, k - 1, w); if (v === "+") return !!e.previousElementSibling && passt(e.previousElementSibling, K, k - 1, w);
  if (v === "~") { for (let p = e.previousElementSibling; p; p = p.previousElementSibling) if (passt(p, K, k - 1, w)) return true; return false; }
  for (let p = e.parentElement; p; p = p.parentElement) if (passt(p, K, k - 1, w)) return true; return false; };
const trifft = (e, O, w) => O.some((K) => passt(e, K, K.length - 1, w));

/* ---------- Ereignisse ---------- */
class Ziel {
  addEventListener(t, f, o) { if (!f) return; const L = (this.__hoerer = this.__hoerer || new Map()); L.set(t, [...(L.get(t) || []).filter((x) => x.f !== f), { f, einmal: !!(o && o.once) }]); }
  removeEventListener(t, f) { const L = this.__hoerer; if (L && L.has(t)) L.set(t, L.get(t).filter((x) => x.f !== f)); }
  dispatchEvent(ev) {
    const weg = []; for (let n = this; n;) { weg.push(n); if (!ev.bubbles && n === this) break; if (n.__wirt) { if (!ev.composed) break; n = n.__wirt; } else n = n.parentNode || (n === globalThis.document ? globalThis : null); }
    ev.target = this; ev.composedPath = () => weg; for (const n of weg) { if (n.__wirt === undefined && weg.indexOf(n) && weg.some((x) => x.__wirt === n)) ev.target = n; ev.currentTarget = n; const L = (n === globalThis ? globalThis.__hoerer : n.__hoerer); for (const x of [...((L && L.get(ev.type)) || [])]) { if (x.einmal) (n.removeEventListener || Ziel.prototype.removeEventListener).call(n, ev.type, x.f); (x.f.handleEvent || x.f).call(n, ev); if (ev.__sofort) break; } const on = n[`on${ev.type}`]; if (typeof on === "function") on.call(n, ev); if (ev.__halt) break; }
    return !ev.defaultPrevented;
  }
}
class Ereignis { constructor(type, o = {}) { Object.assign(this, { bubbles: false, composed: false, cancelable: false, detail: null, ...o, type, defaultPrevented: false }); } preventDefault() { this.defaultPrevented = true; } stopPropagation() { this.__halt = 1; } stopImmediatePropagation() { this.__halt = this.__sofort = 1; } }

/* ---------- Bäume ---------- */
const reg = new Map(), namenVon = new Map(), warten = new Map(); let abfrage = null;
/* f(Wurzel, Selektor, Treffer) wird bei jeder Abfrage gerufen (null = aus) */
export const beobachte = (f) => { abfrage = f; };
/* Elemente unter n der Reihe nach, bis f etwas zurückgibt */
const suche = (n, f) => { for (const k of n.__kinder) if (k.nodeType === 1) { const r = f(k) || suche(k, f); if (r) return r; } return null; };
const melde = (n, an) => { if (n.nodeType !== 1) return; if (an) { if (n.__ce) n.connectedCallback && n.connectedCallback(); } else if (n.__ce && n.disconnectedCallback) n.disconnectedCallback(); for (const k of [...n.__kinder, ...(n.shadowRoot ? n.shadowRoot.__kinder : [])]) melde(k, an); };
class Knoten extends Ziel {
  constructor() { super(); this.__kinder = []; this.parentNode = null; }
  get childNodes() { return this.__kinder; } get children() { return this.__kinder.filter((k) => k.nodeType === 1); }
  get firstChild() { return this.__kinder[0] || null; } get lastChild() { return this.__kinder[this.__kinder.length - 1] || null; }
  get firstElementChild() { return this.children[0] || null; } get lastElementChild() { return this.children.pop() || null; } get childElementCount() { return this.children.length; }
  get parentElement() { return this.parentNode && this.parentNode.nodeType === 1 ? this.parentNode : null; }
  __neben(d) { const L = this.parentNode ? this.parentNode.__kinder : []; return L[L.indexOf(this) + d] || null; }
  get nextSibling() { return this.__neben(1); } get previousSibling() { return this.parentNode && this.parentNode.__kinder.indexOf(this) ? this.__neben(-1) : null; }
  get nextElementSibling() { let n = this.nextSibling; while (n && n.nodeType !== 1) n = n.nextSibling; return n; } get previousElementSibling() { let n = this.previousSibling; while (n && n.nodeType !== 1) n = n.previousSibling; return n; }
  getRootNode(o) { let n = this; while (n.parentNode) n = n.parentNode; return o && o.composed && n.__wirt ? n.__wirt.getRootNode(o) : n; }
  get isConnected() { return this.getRootNode({ composed: true }) === globalThis.document; } get ownerDocument() { return globalThis.document; }
  contains(n) { for (; n; n = n.parentNode) if (n === this) return true; return false; }
  __setz(L, wo) { for (const x of L.flatMap((y) => (y instanceof Zweig && !y.__wirt ? [...y.__kinder] : [y instanceof Knoten ? y : new Text(y)]))) { const war = x.isConnected; if (x.parentNode) x.parentNode.__kinder.splice(x.parentNode.__kinder.indexOf(x), 1); if (war) melde(x, false); const i = typeof wo === "function" ? wo() : this.__kinder.length; this.__kinder.splice(i, 0, x); x.parentNode = this; if (this.isConnected) melde(x, true); } }
  append(...L) { this.__setz(L); } prepend(...L) { let n = 0; this.__setz(L, () => n++); } appendChild(x) { this.__setz([x]); return x; }
  insertBefore(x, vor) { this.__setz([x], vor ? () => this.__kinder.indexOf(vor) : null); return x; }
  before(...L) { this.parentNode.__setz(L, () => this.parentNode.__kinder.indexOf(this)); } after(...L) { let v = this; for (const x of L) { const p = this.parentNode; p.__setz([x], () => p.__kinder.indexOf(v) + 1); v = x instanceof Knoten ? x : p.__kinder[p.__kinder.indexOf(v) + 1]; } }
  remove() { const p = this.parentNode; if (!p) return; const war = this.isConnected; p.__kinder.splice(p.__kinder.indexOf(this), 1); this.parentNode = null; if (war) melde(this, false); }
  removeChild(x) { x.remove(); return x; } replaceChild(x, alt) { this.insertBefore(x, alt); alt.remove(); return alt; } hasChildNodes() { return this.__kinder.length > 0; } replaceWith(...L) { this.before(...L); this.remove(); } replaceChildren(...L) { for (const k of [...this.__kinder]) if (!L.includes(k)) k.remove(); this.append(...L); }
  querySelectorAll(s) { const O = lies(String(s)), L = []; suche(this, (e) => { if (trifft(e, O, this)) L.push(e); }); if (abfrage) abfrage(this, String(s), L.length); return L; }
  querySelector(s) { const O = lies(String(s)), r = suche(this, (e) => (trifft(e, O, this) ? e : null)); if (abfrage) abfrage(this, String(s), r ? 1 : 0); return r; }
  getElementById(id) { return this.querySelector(`[id="${id}"]`); }
  get textContent() { return this.__kinder.map((k) => (k.nodeType === 8 ? "" : k.textContent)).join(""); } set textContent(v) { for (const k of [...this.__kinder]) k.remove(); if (v != null && String(v)) this.append(new Text(v)); }
  get innerHTML() { return (this.localName === "template" ? this.content : this).__kinder.map((k) => k.outerHTML).join(""); } set innerHTML(v) { for (const k of [...this.__kinder]) k.remove(); parse(String(v ?? ""), this.localName === "template" ? this.content : this); }
  normalize() {}
}
class Text extends Knoten { constructor(v) { super(); this.nodeType = 3; this.nodeName = "#text"; this.data = String(v); } get textContent() { return this.data; } set textContent(v) { this.data = String(v); } get nodeValue() { return this.data; } set nodeValue(v) { this.data = String(v); } get outerHTML() { return this.parentNode && ROH.has(this.parentNode.localName) ? this.data : text(this.data); } cloneNode() { return new Text(this.data); } }
class Zweig extends Knoten { constructor(wirt) { super(); this.nodeType = 11; if (wirt) { this.__wirt = this.host = wirt; this.adoptedStyleSheets = []; } } get activeElement() { const a = globalThis.document.__fokus; return a && this.contains(a) ? a : null; } cloneNode(t) { const z = new Zweig(); if (t) z.append(...this.__kinder.map((k) => k.cloneNode(true))); return z; } }
class Element extends Knoten {
  constructor() { super(); this.nodeType = 1; this.__attr = new Map(); this.shadowRoot = null; if (new.target !== Element) { this.localName = namenVon.get(new.target); if (!this.localName) throw new TypeError("Illegal constructor"); this.__ce = 1; } }
  get tagName() { return this.localName.toUpperCase(); } get nodeName() { return this.tagName; }
  attachShadow() { return (this.shadowRoot = new Zweig(this)); }
  getAttribute(n) { const v = this.__attr.get(n); return v == null ? null : v; } hasAttribute(n) { return this.__attr.has(n); } get attributes() { return [...this.__attr].map(([name, value]) => ({ name, value })); } getAttributeNames() { return [...this.__attr.keys()]; }
  setAttribute(n, v) { const alt = this.getAttribute(n); this.__attr.set(n, String(v)); this.__geaendert(n, alt, String(v)); } removeAttribute(n) { if (!this.__attr.has(n)) return; const alt = this.getAttribute(n); this.__attr.delete(n); this.__geaendert(n, alt, null); }
  __geaendert(n, alt, neu) { if (this.__ce && this.attributeChangedCallback && (this.constructor.observedAttributes || []).includes(n)) this.attributeChangedCallback(n, alt, neu); }
  toggleAttribute(n, an = !this.hasAttribute(n)) { if (an) { if (!this.hasAttribute(n)) this.setAttribute(n, ""); } else this.removeAttribute(n); return an; }
  matches(s) { const r = trifft(this, lies(String(s)), this); if (abfrage) abfrage(this, String(s), r ? 1 : 0); return r; } closest(s) { const O = lies(String(s)); for (let e = this; e; e = e.parentElement) if (trifft(e, O, this)) return e; return null; }
  get classList() { const e = this, L = () => (e.getAttribute("class") || "").split(/\s+/).filter(Boolean), s = (x) => e.setAttribute("class", x.join(" ")); return { contains: (n) => L().includes(n), add: (...n) => s([...new Set([...L(), ...n])]), remove: (...n) => s(L().filter((x) => !n.includes(x))), toggle(n, an = !L().includes(n)) { if (an) this.add(n); else this.remove(n); return an; }, replace(a, b) { if (!L().includes(a)) return false; s(L().map((x) => (x === a ? b : x))); return true; }, get length() { return L().length; }, get value() { return L().join(" "); }, [Symbol.iterator]: () => L()[Symbol.iterator]() }; }
  get dataset() { const e = this; return new Proxy({}, { get: (_, k) => (typeof k === "string" ? e.getAttribute(`data-${strich(k)}`) ?? undefined : undefined), set: (_, k, v) => { e.setAttribute(`data-${strich(k)}`, v); return true; }, has: (_, k) => e.hasAttribute(`data-${strich(k)}`), deleteProperty: (_, k) => { e.removeAttribute(`data-${strich(k)}`); return true; }, ownKeys: () => e.getAttributeNames().filter((n) => n.startsWith("data-")).map((n) => n.slice(5).replace(/-(\w)/g, (m, c) => c.toUpperCase())), getOwnPropertyDescriptor: (_, k) => ({ enumerable: true, configurable: true, value: e.getAttribute(`data-${strich(k)}`) }) }); }
  get style() { const e = this, M = () => new Map((e.getAttribute("style") || "").split(";").map((x) => x.split(/:(.*)/s).slice(0, 2).map((y) => y.trim())).filter((x) => x[0] && x[1])), s = (m) => { if (m.size) e.setAttribute("style", [...m].map((x) => x.join(":")).join(";")); else e.removeAttribute("style"); };
    const F = { setProperty: (n, v) => { const m = M(); if (v == null || v === "") m.delete(n); else m.set(n, String(v)); s(m); }, removeProperty: (n) => { const m = M(); m.delete(n); s(m); }, getPropertyValue: (n) => M().get(n) || "" };
    return new Proxy(F, { get: (_, k) => (k in F ? F[k] : k === "cssText" ? e.getAttribute("style") || "" : typeof k === "string" ? M().get(strich(k)) || "" : undefined), set: (_, k, v) => { if (k === "cssText") e.setAttribute("style", v); else F.setProperty(strich(k), v); return true; } }); } set style(v) { this.setAttribute("style", v); }
  get outerHTML() { const a = this.attributes.map((x) => ` ${x.name}="${wert(x.value)}"`).join(""); return LEER.has(this.localName) ? `<${this.localName}${a}>` : `<${this.localName}${a}>${(this.localName === "template" ? this.content : this).innerHTML}</${this.localName}>`; }
  insertAdjacentHTML(wo, h) { const z = new Zweig(); parse(h, z); if (wo === "beforeend") this.append(z); else if (wo === "afterbegin") this.prepend(z); else if (wo === "beforebegin") this.before(z); else this.after(z); }
  cloneNode(tief) { const e = neu(this.localName); for (const [n, v] of this.__attr) e.__attr.set(n, v); if (tief) e.append(...this.__kinder.map((k) => k.cloneNode(true))); return e; }
  get content() { return (this.__inhalt = this.__inhalt || new Zweig()); }
  get value() { if (this.__wert != null) return this.__wert; if (this.localName === "select") { const o = this.querySelectorAll("option"), s = o.find((x) => x.selected || x.hasAttribute("selected")) || o[0]; return s ? s.value : ""; } if (this.localName === "option") return this.getAttribute("value") ?? this.textContent; return this.getAttribute("value") ?? (this.localName === "textarea" ? this.textContent : this.type === "checkbox" ? "on" : ""); } set value(v) { this.__wert = v == null ? "" : String(v); }
  get checked() { return this.__an ?? this.hasAttribute("checked"); } set checked(v) { this.__an = !!v; }
  get valueAsNumber() { return parseFloat(this.value); } stepUp(n = 1) { this.value = Math.min(+(this.max || Infinity), +this.value + n * (+this.step || 1)); } stepDown(n = 1) { this.value = Math.max(+(this.min || -Infinity), +this.value - n * (+this.step || 1)); }
  click() { this.dispatchEvent(new Ereignis("click", { bubbles: true, composed: true, cancelable: true })); } focus() { globalThis.document.__fokus = this; } blur() { if (globalThis.document.__fokus === this) globalThis.document.__fokus = null; } select() {} setSelectionRange() {}
  showModal() { if (this.localName !== "dialog") throw new TypeError(`${this.localName}.showModal is not a function`); this.__modal = 1; this.setAttribute("open", ""); } show() { this.setAttribute("open", ""); } close() { if (!this.hasAttribute("open")) return; this.__modal = 0; this.removeAttribute("open"); this.dispatchEvent(new Ereignis("close")); }
  getBoundingClientRect() { return { x: 0, y: 0, left: 0, top: 0, width: BREIT, height: HOCH, right: BREIT, bottom: HOCH }; } scrollIntoView() {} scrollTo() {} scrollBy() {} animate() { return { finished: Promise.resolve(), cancel() {}, onfinish: null }; } getContext() { return new Proxy({}, { get: (t, k) => (k in t ? t[k] : () => ({ addColorStop() {}, width: 0, data: [] })), set: (t, k, v) => { t[k] = v; return true; } }); } setPointerCapture() {} releasePointerCapture() {} getAnimations() { return []; }
  get offsetParent() { for (let e = this; e; e = e.parentElement) if (e.hasAttribute("hidden")) return null; return this.parentElement; }
  assignedNodes() { return []; } assignedElements() { return []; }
}
const BREIT = 1000, HOCH = 600;
for (const n of ["clientWidth", "offsetWidth", "scrollWidth"]) Object.defineProperty(Element.prototype, n, { configurable: true, get: () => BREIT }); for (const n of ["clientHeight", "offsetHeight", "scrollHeight"]) Object.defineProperty(Element.prototype, n, { configurable: true, get: () => HOCH }); for (const n of ["scrollTop", "scrollLeft", "offsetTop", "offsetLeft", "clientLeft", "clientTop"]) Object.defineProperty(Element.prototype, n, { configurable: true, get: () => 0, set() {} });
for (const [f, a] of Object.entries({ id: "id", className: "class", title: "title", type: "type", name: "name", min: "min", max: "max", step: "step", href: "href", src: "src", placeholder: "placeholder", htmlFor: "for", lang: "lang", role: "role", slot: "slot", width: "width", height: "height", rel: "rel", target: "target", download: "download", inputMode: "inputmode" })) Object.defineProperty(Element.prototype, f, { configurable: true, get() { return this.getAttribute(a) || ""; }, set(v) { this.setAttribute(a, v); } });
for (const a of ["hidden", "disabled", "open", "readOnly", "selected", "multiple", "inert", "required"]) Object.defineProperty(Element.prototype, a, { configurable: true, get() { return this.hasAttribute(a.toLowerCase()); }, set(v) { this.toggleAttribute(a.toLowerCase(), !!v); } });
Object.defineProperty(Element.prototype, "tabIndex", { configurable: true, get() { return +(this.getAttribute("tabindex") ?? -1); }, set(v) { this.setAttribute("tabindex", v); } });
function neu(tag) { const n = String(tag).toLowerCase(), K = reg.get(n); if (K) return new K(); const e = new Element(); e.localName = n; return e; }
/* HTML → Baum. Schließt nicht selbst: Fehlt ein Ende oder ist eines zu viel, ist das ein Fehler in der Karte oder hier */
function parse(q, wurzel) {
  const offen = [wurzel], oben = () => offen[offen.length - 1]; let i = 0; const T = (s) => { if (s) oben().__setz([new Text(lesbar(s))]); };
  while (i < q.length) {
    const a = q.indexOf("<", i); if (a < 0) { T(q.slice(i)); break; } if (a > i) { T(q.slice(i, a)); i = a; }
    if (q.startsWith("<!--", i)) { const e = q.indexOf("-->", i); i = e < 0 ? q.length : e + 3; continue; } if (/^<[!?]/.test(q.slice(i, i + 2))) { i = q.indexOf(">", i) + 1; continue; }
    let m = /^<\/([\w-]+)\s*>/.exec(q.slice(i, i + 80)); if (m) { const n = m[1].toLowerCase(); let k = offen.length - 1; while (k > 0 && (offen[k].__von || offen[k].localName) !== n) k--; if (k > 0) offen.length = k; i += m[0].length; continue; }
    m = /^<([A-Za-z][\w-]*)/.exec(q.slice(i, i + 80)); if (!m) { T("<"); i++; continue; } i += m[0].length; const e = neu(m[1]); let zu = false;
    for (;;) { const R = /\s*(?:(\/?>)|([^\s=/>]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?|\/)/y; R.lastIndex = i; const t = R.exec(q); if (!t) throw new Error(`HTML ohne Ende: ${q.slice(Math.max(0, i - 60), i + 20)}`); i = R.lastIndex; if (t[1]) { zu = t[1] === "/>"; break; } if (t[2]) e.setAttribute(t[2].toLowerCase() === "viewbox" ? "viewBox" : t[2].toLowerCase(), lesbar(t[3] ?? t[4] ?? t[5] ?? "")); }
    oben().__setz([e]); if (LEER.has(e.localName) || (zu && offen.some((x) => x.localName === "svg" || e.localName === "svg"))) continue;
    if (ROH.has(e.localName)) { const x = new RegExp(`</${e.localName}\\s*>`, "i").exec(q.slice(i)), b = x ? i + x.index : q.length; if (b > i) e.__setz([new Text(q.slice(i, b))]); i = x ? b + x[0].length : q.length; continue; }
    if (e.localName === "template") { const z = e.content; z.__von = "template"; offen.push(z); } else offen.push(e);
  }
}

/* ---------- Fenster ---------- */
export { Element, Ereignis };
export function einrichten() {
  const setz = (k, v) => Object.defineProperty(globalThis, k, { configurable: true, writable: true, value: v }), leer = () => {};
  // Was Node je nach Fassung selbst mitbringt (navigator ab 21, WebSocket ab 22, localStorage ab 25 …), kommt weg: Der Test soll überall dasselbe sehen
  for (const k of ["navigator", "localStorage", "sessionStorage", "Storage", "WebSocket", "EventSource", "CloseEvent", "CustomEvent", "BroadcastChannel"]) delete globalThis[k];
  const dok = new Knoten(); dok.nodeType = 9; dok.__fokus = null; const [html, head, body] = ["html", "head", "body"].map(neu); dok.__setz([html]); html.append(head, body);
  Object.assign(dok, { documentElement: html, head, body, createElement: neu, createElementNS: (_, n) => neu(n), createTextNode: (t) => new Text(t), createDocumentFragment: () => new Zweig(), visibilityState: "visible", hidden: false, adoptedStyleSheets: [], elementFromPoint: () => null, execCommand: () => false, importNode: (n, t) => n.cloneNode(t), fonts: { ready: Promise.resolve() } }); Object.defineProperty(dok, "activeElement", { get: () => dok.__fokus || body });
  const kv = () => { const M = new Map(); return { getItem: (k) => (M.has(k) ? M.get(k) : null), setItem: (k, v) => M.set(k, String(v)), removeItem: (k) => M.delete(k), clear: () => M.clear(), key: (i) => [...M.keys()][i] ?? null, get length() { return M.size; } }; };
  setz("window", globalThis); setz("self", globalThis); setz("document", dok); setz("HTMLElement", Element); setz("HTMLDialogElement", Element); setz("Element", Element); setz("Node", Knoten); setz("DocumentFragment", Zweig); setz("Event", Ereignis); for (const k of ["CustomEvent", "MouseEvent", "PointerEvent", "KeyboardEvent"]) setz(k, class extends Ereignis {});
  setz("navigator", { language: "de", languages: ["de"], userAgent: "Nachbildung", platform: "", maxTouchPoints: 0 }); setz("location", { pathname: "/lovelace/0", hash: "", search: "", href: "http://localhost/lovelace/0", origin: "http://localhost", host: "localhost", reload: leer }); setz("history", { pushState: leer, replaceState: leer, state: null }); setz("localStorage", kv()); setz("sessionStorage", kv());
  for (const f of ["addEventListener", "removeEventListener", "dispatchEvent"]) setz(f, Ziel.prototype[f].bind(globalThis)); setz("matchMedia", () => ({ matches: false, addEventListener: leer, removeEventListener: leer, addListener: leer })); setz("getComputedStyle", () => new Proxy({ getPropertyValue: () => "" }, { get: (t, k) => t[k] || (k === "fontSize" ? "16px" : "") })); setz("requestAnimationFrame", (f) => setTimeout(() => f(performance.now()), 0)); setz("cancelAnimationFrame", clearTimeout); setz("scrollTo", leer); setz("innerWidth", 1280); setz("innerHeight", 900); setz("devicePixelRatio", 1);
  for (const k of ["ResizeObserver", "MutationObserver", "IntersectionObserver"]) setz(k, class { observe() {} unobserve() {} disconnect() {} takeRecords() { return []; } }); setz("CSSStyleSheet", class { replaceSync(t) { this.text = t; } insertRule(t) { this.text = (this.text || "") + t; } }); setz("CSS", { escape: (s) => String(s).replace(/[^\w-]/g, (c) => `\\${c}`), supports: () => true });
  setz("customElements", { get: (n) => reg.get(n), define: (n, K) => { if (reg.has(n)) throw new Error(`${n} gibt es schon`); reg.set(n, K); namenVon.set(K, n); (warten.get(n) || []).forEach((f) => f(K)); warten.delete(n); }, whenDefined: (n) => (reg.has(n) ? Promise.resolve(reg.get(n)) : new Promise((r) => warten.set(n, [...(warten.get(n) || []), r]))), upgrade: leer });
  return dok;
}
