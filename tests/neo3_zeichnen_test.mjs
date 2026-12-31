// „Neo 3“ und die bisherigen Karten wirklich zeichnen lassen, in einer kleinen Browser-Nachbildung (neo3_dom.mjs) mit einer erfundenen Anlage.
//   node tests/neo3_zeichnen_test.mjs   (mit -v jede Prüfung)
//   KARTEN_ORDNER=<Ordner> NEO3_KARTE=<Datei> node …   prüft andere Fassungen, wie bei neo3_schnittstelle_test.mjs
//
// neo3_schnittstelle_test.mjs prüft, ob es die Namen aus der Liste noch gibt. Hier geht es darum, ob Neo 3 damit auch findet, was es sucht:
//   1) Jeder Selektor der Liste (neo3_schnittstelle.json, „selektoren“) trifft in der gezeichneten Karte etwas. Die Klasse allein irgendwo genügt nicht.
//   2) Jede Abfrage, die Neo 3 beim Zeichnen und Tippen an eine bisherige Karte stellt, trifft in mindestens einem Zustand etwas.
//   3) Neo 3 zeigt, was die bisherige Karte zeigt: Automatiken, Stufen, Warnungen, Zellbalken, Knöpfe, Werkzeuge, Fenster, Reiter, Dashboard.
// Nicht dabei: Aussehen (CSS wird nicht gerechnet) und die Einstrahlung. Alle Werte sind erfunden, die Uhr steht fest.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { beobachte, einrichten } from "./neo3_dom.mjs";

const HIER = path.dirname(fileURLToPath(import.meta.url));
const ORDNER = path.resolve(process.env.KARTEN_ORDNER || path.join(HIER, "..", "custom_components", "byd_hvs_manager", "frontend"));
const NEO3 = path.resolve(process.env.NEO3_KARTE || path.join(ORDNER, "pv-auswertung-neo3-card.js"));
const LISTE = JSON.parse(fs.readFileSync(path.join(HIER, "neo3_schnittstelle.json"), "utf8")), worte = (s) => String(s || "").split(/\s+/).filter(Boolean);

let ok = 0; const rot = [], sag = console.log; // die Karten sollen hier nicht mitreden
const check = (name, gut, was = "") => { if (gut) ok++; else rot.push(`${name}${was ? `: ${was}` : ""}`); if (process.argv.includes("-v")) sag(`${gut ? "✓" : "✗"} ${name}`); return gut; };

/* ---------- Uhr, Nachbildung, Karten ---------- */
const JETZT = Date.parse("2026-06-15T13:05:00Z"), Uhr = Date, los = performance.now(), jetzt = () => Math.round(JETZT + performance.now() - los);
globalThis.Date = class Date extends Uhr { constructor(...a) { if (a.length) super(...a); else super(jetzt()); } static now() { return jetzt(); } };
const dok = einrichten(), { info, warn, log, error } = console, fehler = []; console.info = console.warn = () => {}; console.log = () => {}; console.error = (...a) => fehler.push(a.map((x) => (x && x.stack) || String(x)).join(" ").slice(0, 400));
for (const k of ["unhandledRejection", "uncaughtException"]) process.on(k, (e) => fehler.push(`nicht abgefangen: ${(e && e.stack) || e}`.slice(0, 400)));
for (const n of [...fs.readdirSync(ORDNER).filter((x) => x.endsWith("-card.js") && x !== path.basename(NEO3)).sort().map((x) => path.join(ORDNER, x)), NEO3]) try { await import(pathToFileURL(n)); } catch (e) { check(`${path.basename(n)} lässt sich laden`, false, e.message); }
const warte = (ms) => new Promise((r) => setTimeout(r, ms)), bis = async (f, ms = 8000) => { const e = performance.now() + ms; for (;;) { let r = null; try { r = f(); } catch (x) { r = null; } if (r) return r; if (performance.now() > e) return null; await warte(5); } };

/* ---------- Erfundene Anlage: 2 Module, alle Helfer der Akku-Steuerung mit ihren Vorgaben ---------- */
const HELFER = JSON.parse((/^const AKS_HELPERS = (\[.*\]);?$/m.exec(fs.readFileSync(path.join(ORDNER, "akku-steuerung-card.js"), "utf8")) || [0, "[]"])[1]);
check("Die Akku-Steuerung nennt ihre Helfer (AKS_HELPERS)", HELFER.length > 30, "daraus entsteht hier die erfundene Anlage; nachsehen, wo die Liste jetzt steht");
const ZELLEN = 32, spannung = (m, plus) => Array.from({ length: ZELLEN }, (_, i) => 3300 + ((i * 7 + m * 3) % 9) + plus + ({ "1.4": -70, "2.9": -150, "2.20": 70 }[`${m}.${i}`] || 0));
function anlage({ stufen = {}, ohne = [], admin = true, sprache = "de", log: L = [] } = {}) {
  const states = {}, z = (id, state, attributes = {}) => { states[id] = { entity_id: id, state: String(state), attributes: { friendly_name: `Beispiel ${id.split(".")[1]}`, ...attributes }, last_changed: new Date(jetzt() - 6e4).toISOString(), last_updated: new Date(jetzt() - 6e4).toISOString() }; };
  for (const [id, , o] of HELFER) { const d = id.split(".")[0]; z(id, stufen[id] ?? (d === "input_select" ? o.options[id === "input_select.akku_modus" ? 0 : 1] : d === "input_number" ? o.initial ?? o.min ?? 0 : d === "input_datetime" ? "2026-06-01 12:00:00" : d === "input_boolean" ? "off" : ""), { ...o, ...(d === "input_datetime" ? { timestamp: (JETZT - 14 * 864e5) / 1000 } : {}) }); }
  for (const m of [1, 2]) z(`sensor.byd_tower_1_module_${m}`, 105600, { cell_voltages: spannung(m, 0), cell_temperatures: [20, 21, 22, 21] });
  for (const [k, v] of Object.entries({ state_of_charge: 61, state_of_health: 97, power: -850, battery_voltage: 211, min_temperature: 20, max_temperature: 22, error: "No Error", battery_type: "HVS", towers: 1, modules: 2, tower_1_balancing_status: "8".padStart(4, "0").padEnd(32, "0") })) z(`sensor.byd_${k}`, v);
  z("select.beispiel_self_consumption_optimisation", "auto", { options: ["auto", "manual"] }); z("number.beispiel_target_feed_in", 0, { min: -5000, max: 5000, step: 10 });
  z("sensor.beispiel_ladestand", "61.4", { unit_of_measurement: "%", device_class: "battery" }); z("sensor.beispiel_bms_log", "1"); z("sun.sun", "above_horizon"); for (const id of ohne) delete states[id];
  const callWS = async (q) => { if (q.type === "energy/get_prefs") return { energy_sources: [] }; if (q.type === "logbook/get_events") return L; if (q.type === "history/history_during_period") return Object.fromEntries((q.entity_ids || []).filter((id) => /_module_\d$/.test(id)).map((id) => [id, [-22, 14].map((p) => ({ a: { cell_voltages: spannung(+id.slice(-1), p) }, lu: jetzt() / 1000 - 600 }))])); return /list|get_events/.test(q.type) ? [] : {}; };
  return { states, language: sprache, locale: { language: sprache }, config: { time_zone: "UTC", country: "DE", currency: "EUR", components: ["byd_hvs", "byd_hvs_logger"] }, user: { id: "beispiel", name: "Beispiel", is_admin: admin }, themes: { darkMode: false }, entities: {}, devices: {}, callWS, callApi: async () => { throw { status_code: 404, message: "404" }; }, callService: async (...a) => { fehler.push(`Dienst gerufen: ${a.slice(0, 2).join(".")}`); }, connection: { subscribeEvents: async () => () => {}, subscribeMessage: async () => () => {} } };
}
const STEUERUNG = { mode_entity: "input_select.akku_modus", power_entity: "input_number.akku_ladeleistung", target_entity: "input_number.akku_ziel_ladestand", duration_entity: "input_number.akku_hochstdauer", end_entity: "input_datetime.akku_steuerung_ende", soc_entity: "sensor.beispiel_ladestand", brake: true };
const AKKU = { soc_entity: "sensor.beispiel_ladestand", watch: ["M1.4"], minmax: "today", bmslog: { sensor: "sensor.beispiel_bms_log" }, control: { ...STEUERUNG, page: "steuerung" } };

/* ---------- Mitschreiben: Abfragen von Neo 3 an die bisherigen Karten, getroffene Selektoren der Liste ---------- */
const fragen = new Map(), offen = new Map(Object.entries(LISTE.motoren).map(([t, E]) => [t, new Set(E.selektoren || [])]));
const ERBT = { "reiter-neo3-card": "reiter-neo-card" }, name = (e) => ERBT[e.localName] || e.localName, wirt = (n) => { const w = n.nodeType === 11 ? n : n.getRootNode(); return w.host || null; }; // Neo 3 baut auf der Reiterkarte auf, deren Schattenbaum ist also ihrer
const mitschreiben = () => beobachte((wurzel, s, n) => { const h = wirt(wurzel); if (!h || !offen.has(name(h))) return; const wer = new Error().stack.split("\n").slice(2).find((z) => !z.includes("neo3_dom.mjs")) || ""; if (!wer.includes(path.basename(NEO3))) return; const k = `${name(h)}\t${s.replace(/["']/g, "")}`; fragen.set(k, fragen.get(k) || n > 0); }); // wer = erste Stelle außerhalb der Nachbildung, die fragt
const schau = (e) => { const M = offen.get(name(e)); beobachte(null); for (const s of M ? [...M] : []) if (e.shadowRoot.querySelector(s)) M.delete(s); mitschreiben(); };
mitschreiben();
async function karte(tag, cfg, hass) {
  const e = dok.createElement(tag); e.setConfig({ type: `custom:${tag}`, ...cfg }); dok.body.append(e); e.hass = hass;
  const gut = await bis(() => e._gut || e._weg); check(`${tag} zeichnet`, !!gut && !e._weg, e._weg ? `gibt auf und zeigt die bisherige Karte: ${fehler[fehler.length - 1] || ""}` : "wird nicht fertig, eine Grundlage in der bisherigen Karte fehlt"); return e;
}
const neuZeichnen = async (e, hass) => { e.hass = hass; await warte(0); if (e._mot._update) e._mot._update(); else if (e._mot._draw) e._mot._draw(); await warte(0); try { e._zeichne(); } catch (x) { check(`${e.localName} zeichnet`, false, x.message); } schau(e._mot); };
const alle = (e, s) => e.shadowRoot.querySelectorAll(s), eins = (e, s) => e.shadowRoot.querySelector(s), text = (e, s) => { const x = eins(e, s); return x ? x.textContent.replace(/\s+/g, " ").trim() : ""; };
const tipp = async (e, a, w = "") => { const b = dok.createElement("button"); b.dataset.a = a; b.dataset.w = w; try { e._tipp(a, w, b); } catch (x) { check(`${e.localName}: Tipp auf „${a}“`, false, x.message); } await warte(0); schau(e._mot); };
const zu = async (e) => { for (const m of [e._mot, e]) for (const d of [...m.shadowRoot.querySelectorAll("dialog[open]")]) d.close(); await warte(0); };

/* ---------- Steuerung ---------- */
async function steuerung() {
  const E = LISTE.motoren["akku-steuerung-neo-card"], F = worte(Object.values(E.funktionen)[0]).filter((k) => !worte(E.ohne_thema).includes(k));
  const stufen = { "input_select.akku_zeitplan": "Aktiv", "input_select.akku_winter_schonung": "Aus" }, melden = [{ entity_id: "input_select.akku_zeitplan", when: JETZT / 1000 - 3600, message: "Achtung: Beispiel" }];
  const e = await karte("akku-steuerung-neo3-card", STEUERUNG, anlage({ stufen, log: melden })); if (!e._gut) return; const S = e._mot; await bis(() => S._rvWarn); await neuZeichnen(e, anlage({ stufen, log: melden }));
  const it = (k) => eins(e, `.it[data-w=${k}]`), weg = F.filter((k) => !it(k)); check("Steuerung: jede Automatik der bisherigen Karte steht da", !weg.length, `es fehlen ${weg.join(", ")}`);
  check("Steuerung: Name und Beschreibung", F.every((k) => it(k) && S._t(`d.${k}`) !== `d.${k}` && [S._fnName(k), S._t(`d.${k}`)].every((x) => it(k).textContent.includes(x))), "kommen nicht mehr aus der bisherigen Karte");
  // Verteilung der Gruppen auf zwei Stapel: jede Aufteilung bis zwölf Automatiken. Auf dem Handy steht alles in der gewohnten Reihenfolge (style="order")
  { const q = /^const n3Stapel = [\s\S]*?^\};$/m.exec(fs.readFileSync(NEO3, "utf8")), stapel = q && new Function(`${q[0]} return n3Stapel;`)(), arten = new Set(["d12 z11", "d12 z2", "d21 z11", "d21 z2", "d3 z11", "d3 z2"]), teile = (n, k) => (k === 1 ? [[n]] : Array.from({ length: n + 1 }, (_, i) => teile(n - i, k - 1).map((r) => [i, ...r])).flat());
    if (check("Steuerung: die Verteilung der Gruppen (n3Stapel) ist zu finden", !!stapel, "steht nicht mehr als „const n3Stapel = … };“ in der Karte")) {
      const h = (L, I, sp, kopf) => I.reduce((x, i) => x + Math.max(1, Math.ceil(L[i] / sp)) + kopf, 0), falsch = [], hoch = [];
      for (const kopf of [0.5, 0.75]) for (let n = 0; n <= 12; n++) for (let k = 1; k <= 4; k++) for (const L of teile(n, k)) { const { r, k: art } = stapel(L, kopf), I = L.map((_, i) => i), l = I.filter((i) => !r.includes(i));
        if (!arten.has(art) || r.includes(0) || r.some((i) => !I.includes(i)) || (!r.length && art !== "d3 z2")) falsch.push(JSON.stringify([L, r, art])); // „nebeneinander“ nur mit zwei Stapeln
        const breit = { d12: [1, 2], d21: [2, 1] }[art.split(" ")[0]], hier = breit ? Math.max(h(L, l, breit[0], kopf), h(L, r, breit[1], kopf)) : h(L, I, 3, kopf); if (hier > h(L, I, 3, kopf) + 1e-9) hoch.push(JSON.stringify([L, art])); }
      check("Steuerung: jede Verteilung ist gültig, die erste Gruppe steht links oben", !falsch.length, falsch.slice(0, 3).join(" ")); check("Steuerung: nie höher als alles untereinander", !hoch.length, hoch.slice(0, 3).join(" "));
      check("Steuerung: zwölf Automatiken nach Thema (2, 1, 7, 2) ohne große Lücke", stapel([2, 1, 7, 2], 0.5).r.join() === "1,2" && /d12/.test(stapel([2, 1, 7, 2], 0.5).k), JSON.stringify(stapel([2, 1, 7, 2], 0.5))); }
    const gr = alle(e, ".grs .gr"); check("Steuerung: höchstens zwei Stapel, jede Gruppe hat ihren Platz in der Reihenfolge", gr.length > 1 && gr.every((x) => x.parentElement.classList.contains("sp")) && alle(e, ".grs > .sp").length <= 2 && [...gr].map((x) => /order:\s*(\d+)/.exec(x.getAttribute("style") || "")?.[1]).sort().join() === [...gr].map((_, i) => String(i)).join(), [...gr].map((x) => x.getAttribute("style")).join()); }
  // Gruppen nach dem, was wirklich geschieht. In dieser Anlage gibt es weder 2.0 noch Automationen, darum greift nichts ein, auch nicht auf „Aktiv“
  const kopf = (g) => text(e, `.gr.${g} h4`), satz = (g) => !!eins(e, `.gr.${g}>p:not(.mu)`), lage = async (auto) => { if (auto) S._autoState = auto; else delete S._autoState; e._zeichne(); await warte(0); }, wo = (k) => ["on", "rem", "obs", "off", "unk"].find((g) => eins(e, `.gr.${g} .it.${g}[data-w=${k}]`));
  check("Steuerung: ohne Automation greift nichts ein, auch nicht auf „Aktiv“", S._autoState("zp").s === "none" && wo("zp") === "off" && kopf("on") === "Greift ein 0", `Zeitplan steht unter „${wo("zp")}“, Überschrift „${kopf("on")}“`);
  await lage(() => ({ s: "ok" })); check("Steuerung: Stufe „Aktiv“, „Nur beobachten“, „Aus“", wo("zp") === "on" && wo("res") === "obs" && wo("winter") === "off" && kopf("on") === "Greift ein 1" && satz("on") && satz("obs"), "die Werte von _fnStage haben sich geändert");
  for (const [s, zp, res, x] of [["fbm_observe", "obs", "obs"], ["fbm_unchecked", "obs", "obs"], ["fbm_inv_obs", "obs", "obs"], ["fbm_old", "obs", "obs", { ids: [] }], ["fbm_old", "on", "obs", { ids: ["automation.alt"] }], ["dup", "on", "obs"], ["fbm_conflict", "on", "obs"], ["none_ka", "on", "obs"], ["fbm_off", "off", "off"], ["fbm_unloaded", "off", "off"], ["fbm_notready", "off", "off"], ["fbm_inv", "off", "off"], ["off", "off", "off"], ["unavail", "off", "off"]]) {
    await lage(() => ({ s, bp: "beispiel", ids: [], ...x })); check(`Steuerung: Gruppe bei „${s}“${x ? ` mit ${x.ids.length} alten Automationen` : ""}`, wo("zp") === zp && wo("res") === res && wo("winter") === "off", `Zeitplan (Aktiv) unter „${wo("zp")}“ statt „${zp}“, Reserve (beobachten) unter „${wo("res")}“ statt „${res}“`); }
  // ohne Auskunft (kein Admin, noch keine Antwort) oder wenn 2.0 einen anderen Helfer liest: Stufe zeigen, aber keine Wirkung behaupten
  for (const [n, f] of [["keine Auskunft", () => null], ["fbm_helper", () => ({ s: "fbm_helper", bp: "beispiel", ids: [] })]]) { await lage(f); check(`Steuerung: ${n}: „Aktiv“ statt „Greift ein“, kein Satz zur Wirkung`, wo("zp") === "on" && kopf("on") === "Aktiv 1" && !satz("on") && !satz("obs"), `„${kopf("on")}“`); }
  await lage(null);
  // „Nur erinnern“ (Z-234): eigene Gruppe, kein Satz vom Laden, und die Uhrzeit der Meldung, solange die nächste Prüfzeit zählt
  { const ruft = [], alt = S._fnStage, rem = async (a) => { await neuZeichnen(e, anlage({ stufen: { ...stufen, "input_select.akku_vollladen": "Nur erinnern" }, log: melden })); await lage(function (k) { if (k === "full") ruft.push(this._fnStage(k).v); return a; }); }, zeile = () => text(e, ".it[data-w=full]");
    check("Steuerung: ohne „Nur erinnern“ keine Gruppe „Erinnert nur“", !eins(e, ".gr.rem"));
    await rem({ s: "ok" }); check("Steuerung: „Nur erinnern“ steht unter „Erinnert nur“", wo("full") === "rem" && kopf("rem") === "Erinnert nur 1" && satz("rem"), `„${wo("full")}“, „${kopf("rem")}“`);
    check("Steuerung: die Zeile sagt, dass eine Meldung kommt, nicht dass geladen wird", zeile().includes("kommt eine Meldung") && !zeile().includes(S._t("d.full")), zeile());
    check("Steuerung: gefragt wird so, als stünde die Stufe auf „Aktiv“, danach gilt wieder die echte", ruft.at(-1) === "Aktiv" && ruft.includes("Nur erinnern") && S._fnStage === alt && S._fnStage("full").v === "Nur erinnern", [ruft.join(), S._fnStage("full").v].join(" · "));
    for (const [n, due, soll] of [["fällig", { t: 5 }, true], ["erst später fällig", { t: 9 }, false], ["ausgesetzt", { t: 5, skip: true }, false], ["unbekannt", null, false]]) { S._fullDue = () => due; S._fullNext = () => 5; S._fullTimeTxt = () => "01:00"; e._zeichne(); check(`Steuerung: „Erinnerung um 01:00“ (${n}): ${soll ? "ja" : "nein"}`, zeile().includes("Erinnerung um 01:00") === soll, zeile()); }
    delete S._fullDue; delete S._fullNext; delete S._fullTimeTxt;
    for (const [s, soll, x] of [["fbm_observe", "obs"], ["fbm_unchecked", "obs"], ["fbm_old", "rem", { ids: ["automation.alt"] }], ["dup", "rem"], ["fbm_off", "off"], ["none", "off"]]) { await rem({ s, bp: "beispiel", ids: [], ...x }); check(`Steuerung: „Nur erinnern“ bei „${s}“`, wo("full") === soll && zeile().includes("kommt eine Meldung") === (soll === "rem"), `unter „${wo("full")}“ statt „${soll}“`); }
    await lage(() => null); check("Steuerung: „Nur erinnern“ ohne Auskunft: Gruppe ja, Satz zur Wirkung nein", wo("full") === "rem" && !satz("rem"));
    // Z-238: 2.0 darf am Wechselrichter nicht laden → auch „Aktiv“ erinnert nur; andere Automatiken betrifft das nicht
    await neuZeichnen(e, anlage({ stufen: { ...stufen, "input_select.akku_vollladen": "Aktiv" }, log: melden })); await lage(() => ({ s: "ok" })); check("Steuerung: Vollladen „Aktiv“ mit einem Fronius greift ein", wo("full") === "on" && zeile().includes(S._t("d.full")), `unter „${wo("full")}“: ${zeile()}`);
    for (const [s, soll] of [["ok", "rem"], ["fbm_observe", "obs"], ["none", "off"]]) { S._fullRem = () => true; await lage(() => ({ s, bp: "beispiel", ids: [] })); check(`Steuerung: Vollladen „Aktiv“, 2.0 darf nicht laden, bei „${s}“`, wo("full") === soll && zeile().includes("kommt eine Meldung") === (soll === "rem") && !(soll === "rem" && zeile().includes(S._t("d.full"))) && (s !== "ok" || wo("zp") === "on"), `unter „${wo("full")}“ statt „${soll}“: ${zeile()}`); delete S._fullRem; }
    await lage(null); await neuZeichnen(e, anlage({ stufen, log: melden })); }
  // Satz der bisherigen Karte unter der Kurve
  for (const [n, nt, laedt, soll] of [["ohne Prognose ja", { ok: false, at: 0 }, null, true], ["solange sie lädt nein", null, 1, false], ["mit Prognose nein", { ok: true, pv: new Map(), at: 0 }, null, false]]) {
    const alt = [S._nt, S._ntBusy]; S._capAll = () => 10; S._fpSimNow = () => null; S._nt = nt; S._ntBusy = laedt; e._zeichne(); check(`Steuerung: „Ohne Verbrauchsprofil und Solarprognose …“ unter der Kurve: ${n}`, soll === (text(e, ".kurve>p") === S._t("fp.nofc")) && soll === !!eins(e, ".kurve>p"), text(e, ".kurve>p")); [S._nt, S._ntBusy] = alt; delete S._capAll; delete S._fpSimNow; }
  e._zeichne();
  check("Steuerung: Warnung in der Statuszeile", !!eins(e, ".it[data-w=zp] small.wn") && text(e, ".it[data-w=zp] small").length > 5, "Zeitplan steht auf „Aktiv“ und hat keine Zeiten: Neo 3 zeigt den Hinweis nicht oder nicht als Warnung (Klasse warn am span in .prn)");
  check("Steuerung: Prüfstand mit Warnung", !!eins(e, ".wz [data-w=rev] small.wn"), "eine Meldung „Achtung …“ im Logbuch färbt den Prüfstand nicht (Klasse bad am span in .prn)");
  check("Steuerung: Satz, Besitzer, Eingriffe", text(e, ".jetzt h2").length > 3 && alle(e, ".ow > *").length === S._owners().length && alle(e, ".gk").length > 0);
  const werk = () => [...alle(e, ".wz button")].map((b) => b.dataset.a + (b.dataset.w ? `:${b.dataset.w}` : "")).join(" "), W = "plan teil:rev teil:eig teilseite:hand teilseite:kt teilseite:rs paket alles"; check("Steuerung: Werkzeuge", werk() === W, `„${werk()}“ statt „${W}“`);
  schau(S);
  // Blätter: das passende Fenster der bisherigen Karte geht auf und wieder zu
  await tipp(e, "teil", "full"); check("Steuerung: Automatik öffnet ihre Einstellungen", e._dlg.open && S._fn === "full" && !!S.shadowRoot.querySelector(".pg.open .pp[data-fn=full]")); await zu(e); check("Steuerung: danach wieder zu", !S.shadowRoot.querySelector(".pg.open"));
  await tipp(e, "plan"); check("Steuerung: Planen", S._fpMode === "plan", "der Knopf [data-fpm=plan] schaltet nicht mehr um"); await zu(e); check("Steuerung: Planen endet mit dem Fenster", S._fpMode !== "plan");
  const go = S.shadowRoot.querySelector("[data-go=res]"); if (go) go.click(); await warte(0); check("Steuerung: Sprung innerhalb der bisherigen Karte öffnet das Blatt", e._dlg.open && S._fn === "res", "die Karte springt nicht mehr über _go"); await zu(e); await tipp(e, "paket"); const pf = S.shadowRoot.querySelector("byd-paket-fenster"), po = () => !!(pf && pf.shadowRoot && pf.shadowRoot.querySelector("dialog[open]")); check("Steuerung: „Paket“ öffnet sein Fenster", po()); e._schliess(); check("Steuerung: Es geht mit der Seite zu, sonst bliebe der Knopf danach tot", !po()); await zu(e);
  // „Es steuert …“ und „Zurücksetzen“ nur so, wie die bisherige Karte es meint
  const now = S._now, jetzt = async (x) => { S._now = () => ({ t: "Satz", s: "Erklärung", ...x }); e._zeichne(); }; await jetzt({}); check("Steuerung: Nennt die bisherige Karte niemanden, steht auch hier niemand", !eins(e, ".jetzt .wer")); await jetzt({ by: "res" }); check("Steuerung: „Es steuert …“ mit dem Namen", text(e, ".jetzt .wer").includes(S._fnName("res")), text(e, ".jetzt .wer"));
  await jetzt({ a: [{ t: "Zurücksetzen", go: "charge", ask: "reset" }] }); check("Steuerung: unter „Zurücksetzen“ steht nicht die Beschreibung des Ladens", text(e, ".gks") === "Zurücksetzen", text(e, ".gks")); S._now = now; e._zeichne();
  const soon = S._fpSoon; S._fpSoon = () => Array.from({ length: 8 }, (_, i) => ({ t: JETZT + (i + 1) * 36e5, txt: `Termin ${i + 1}` })); e._zeichne(); check("Steuerung: bis zu sechs Termine wie in der bisherigen Karte", (text(e, ".soon").match(/Termin \d/g) || []).length === 6, text(e, ".soon")); S._fpSoon = soon; e._zeichne();
  // fehlender Helfer: derselbe Hinweis wie in der bisherigen Karte
  await neuZeichnen(e, anlage({ stufen, ohne: ["input_number.akku_ladeleistung"] })); const mi = S.shadowRoot.querySelector(".miss:not(.bydmiss)"), mt = mi && !mi.hidden ? mi.querySelector("span, p, b") || mi : null;
  check("Steuerung: Hinweis auf fehlende Helfer", !!mt && [...alle(e, ".me")].some((x) => x.textContent.replace(/\s+/g, " ").includes(mt.textContent.replace(/\s+/g, " ").trim().slice(0, 25))), "steht nicht in Neo 3");
  const li = mi && mi.querySelector("a[href]"); check("Steuerung: der Link im Hinweis bleibt ein Link", !!li && [...alle(e, ".me a")].some((a) => a.getAttribute("href") === li.getAttribute("href") && a.textContent === li.textContent.trim()));
  const an = [...alle(e, ".me [data-a=meld]")]; check("Steuerung: Knöpfe am Hinweis", an.length > 0, "der Hinweis der bisherigen Karte hat Knöpfe, der in Neo 3 nicht"); for (const b of an.map((x) => x.dataset.w)) if (!S.shadowRoot.querySelector("dialog[open]")) await tipp(e, "meld", b);
  check("Steuerung: Knopf am Hinweis öffnet das Fenster der bisherigen Karte", !!S.shadowRoot.querySelector("dialog[open]")); await zu(e);
  // ohne Verwalterrechte: was die bisherige Karte versteckt, bietet auch Neo 3 nicht an
  await neuZeichnen(e, anlage({ stufen, admin: false })); check("Steuerung: ohne Verwalterrechte keine Eingriffe", !/teilseite|plan/.test(werk()) && !alle(e, ".gk").length, `noch da: ${werk()}`);
}

/* ---------- Akku ---------- */
async function akku() {
  const e = await karte("akku-neo3-card", AKKU, anlage()); if (!e._gut) return; const A = e._mot; await bis(() => A._mmD && A.shadowRoot.querySelector(".b.mm")); await neuZeichnen(e, anlage()); const n = 2 * ZELLEN;
  const balken = () => alle(e, ".mr .mo .pl > .b").length; check("Akku: ein Balken je Zelle", balken() === n, `${balken()} statt ${n}`); check("Akku: Balken mit Tiefst- und Höchstwert", alle(e, ".mr .b.mm").length === n && /--a:/.test(A.shadowRoot.querySelector(".b.mm").getAttribute("style")));
  check("Akku: auffällige Zellen markiert", alle(e, ".mr .b.hit").length === 2, `${alle(e, ".mr .b.hit").length} statt 2`);
  { const V = () => [...alle(e, ".mr .mo")].map((m) => { const u = m.querySelector(".uv"); return u ? u.textContent : "–"; }), z = (x) => parseFloat(x.replace(",", ".")), M = [...A.shadowRoot.querySelectorAll(".mod .mi:not(.mg) span:first-child")].map((x) => x.textContent), u = V();
    check("Akku: Spannung je Modul wie in der bisherigen Karte, mit zwei Kommastellen", u.length === 2 && M.length === 2 && u.every((x, i) => /^\d+,\d\d V$/.test(x) && x === M[i]), `„${u.join(", ")}“ statt „${M.join(", ")}“`);
    const D = A._data, fehlt = () => { const d = D.call(A); d.mods[1] = { ...d.mods[1], cv: d.mods[1].cv.map((v, k) => (k === 3 ? 0 : v)) }; return d; }; A._data = fehlt; e._zeichne(); check("Akku: fehlt eine Zelle, steht keine zu kleine Spannung da", V().join() === `${u[0]},–`, V().join()); A._data = D; e._zeichne(); check("Akku: danach wieder beide Spannungen", V().join() === u.join(), V().join()); }
  check("Akku: Ladestand mit Überschrift und Leistung", text(e, ".soc b") === "61,4" && text(e, ".az > small").length > 3 && text(e, ".zu").includes("850"), `„${text(e, ".az")}“`);
  const kn = [...alle(e, ".kn [data-a=alt]")].map((b) => b.textContent), soll = [...A.shadowRoot.querySelectorAll("button")].filter((b) => b.matches("[data-bms-open], [data-info-open], [data-nhist], [data-pk-open]")).map((b) => b.textContent.trim());
  check("Akku: Knöpfe der bisherigen Karte", soll.length === 4 && soll.every((x) => kn.includes(x)), `„${kn.join(", ")}“ statt „${soll.join(", ")}“`); check("Akku: „Reicht“ kommt aus der Akku-Steuerung", !!A._ctl && alle(e, ".antw .an").length >= 3, "die Karte hat keine Steuerung mehr (control, _ctl)");
  await tipp(e, "bms"); check("Akku: Tipp auf das BMS öffnet den Log", !!A.shadowRoot.querySelector("dialog[open]")); await zu(e); await tipp(e, "modul", "2"); check("Akku: Tipp auf ein Modul öffnet es", !!A.shadowRoot.querySelector("dialog[open]")); await zu(e); await tipp(e, "alt", "0"); await zu(e);
  // „Alle Werte“: dasselbe Bild neben den Werten der bisherigen Karte, es folgt der Zahl daneben (Verlauf, abgespielter Tag); ohne Bild und nach dem Schließen ist alles wie vorher
  const hoch = (s = ".fb .fu rect") => Math.round(alle(e, s).reduce((x, r) => x + +r.getAttribute("height"), 0)), bild = () => { const f = eins(e, ".fb"); return !!f && !f.hidden && !!f.querySelector("svg") && A.hasAttribute("n3b"); }, zahl = A.shadowRoot.querySelector(".nhead .nbig"), war = zahl.textContent;
  await tipp(e, "alles"); const jetzt = hoch(); check("Akku: „Alle Werte“ zeigt das Akku-Bild", bild() && jetzt > 0 && jetzt === hoch(".oben .akb .fu rect"), `Bild ${bild()}, Füllung ${jetzt} statt ${hoch(".oben .akb .fu rect")}`);
  A._hi = 0; zahl.textContent = "20%"; e._fenster(); check("Akku: das Bild folgt dem Verlauf", hoch() > 0 && Math.abs(hoch() / jetzt - 20 / 61.4) < 0.03, `${hoch()} statt ${Math.round((jetzt * 20) / 61.4)}`); A._hi = null; zahl.textContent = war;
  const D0 = A._data(); A._rp = { day: "2026-10-05", idx: 0, samples: [{ t: JETZT - 864e5, soc: 40, p: -500, cv: Object.fromEntries(D0.mods.map((m) => [m.id, m.cv])), ct: {} }] }; e._fenster(); check("Akku: das Bild folgt dem abgespielten Tag", Math.abs(hoch() / jetzt - 40 / 61.4) < 0.03, `${hoch()} statt ${Math.round((jetzt * 40) / 61.4)}`); A._rp = null; e._fenster(); check("Akku: danach wieder der Stand von jetzt", hoch() === jetzt, `${hoch()} statt ${jetzt}`);
  e._setz("picture", "none"); check("Akku: ohne Bild auch in „Alle Werte“ keins", !bild() && !A.hasAttribute("n3b")); e._setz(); check("Akku: Bild wieder da", bild());
  const zwei = { ...D0, towers: [D0.towers[0], { ...D0.towers[0], t: 2 }] }, unter = (o) => [...e._turm(zwei, e._fz.ML, { V: e._an(), fw: { chg: 0, dis: 0 }, ...o }).matchAll(/<b data-z="t\d">([^<]*)</g)].map((m) => m[1]).join("|"); check("Akku: Verlauf mit zwei Türmen: kein Ladestand je Turm, er ist dort nicht bekannt", unter({ hier: 20 }) === "–|–" && /61.*\|.*61/.test(unter({})), `${unter({ hier: 20 })} und ${unter({})}`);
  A._rpCal = true; A._sig = ""; A._draw(); schau(A); e._fenster(); A._rp = { day: "2026-10-05", idx: 0, samples: [{ t: JETZT - 864e5, soc: 40, p: -500, cv: {}, ct: {} }] }; const laeuft = (A._rpTimer = setInterval(() => {}, 1e6));
  await zu(e); check("Akku: Schließen beendet die Wiedergabe", !A._rp && !A._rpTimer && !A._rpCal); clearInterval(laeuft); check("Akku: nach dem Schließen ist das Bild weg", !bild() && !A.hasAttribute("n3b") && !A.hasAttribute("n3"));
  // ein Tag im Fenster eines Moduls: Die Seite dahinter zeigt weiter jetzt
  await tipp(e, "modul", "2"); const vor = text(e, ".gross"); A._rp = { day: "2026-10-05", idx: 0, samples: [{ t: JETZT - 864e5, soc: 40, p: -500, cv: {}, ct: {} }] }; e._zeichne(); check("Akku: der Tag im Fenster eines Moduls bleibt im Fenster", !!A._rp && text(e, ".gross") === vor); await zu(e); e._zeichne(); check("Akku: danach zeigt die Seite jetzt", !A._rp && text(e, ".gross") === vor, text(e, ".gross"));
  // Tastatur im Blatt „Ansicht“, und es geht mit dem Reiter zu
  e._ansicht(1); check("Akku: „Ansicht“ merkt sich den Ort", e._ad.open && !!e._wo); e._schliess(); check("Akku: und geht mit dem Reiter zu", !e._ad.open);
  // andere Balken: Spanne, ohne Tiefst- und Höchstwerte
  localStorage.setItem("akku-zellen-card:mm", JSON.stringify({ m: "today", l: ["lo", "hi"] })); A._mms = null; await neuZeichnen(e, anlage()); check("Akku: Balken als Spanne", alle(e, ".mr .b.mm.span").length === n);
  localStorage.setItem("akku-zellen-card:mm", JSON.stringify({ m: "off" })); A._mms = null; await neuZeichnen(e, anlage()); check("Akku: Balken ohne Tiefst- und Höchstwerte", balken() === n && !alle(e, ".mr .b.mm").length && [".b.bad", ".b.warn", ".b.hi"].every((s) => eins(e, `.mr ${s}`))); localStorage.removeItem("akku-zellen-card:mm");
}

/* Home Assistant hängt eine Seite nach fünf Minuten im Hintergrund aus und danach dasselbe Element wieder ein. Stand im Fenster eines Moduls ein
   früherer Tag, ist das Fenster dann weg, gilt aber weiter als offen: Die Seite darf nicht auf dem alten Stand stehen bleiben */
async function akkuWieder() {
  const e = await karte("akku-neo3-card", AKKU, anlage()); if (!e._gut) return; const A = e._mot, vor = text(e, ".gross");
  await tipp(e, "modul", "2"); A._rp = { day: "2026-10-05", idx: 0, samples: [{ t: JETZT - 864e5, soc: 40, p: -500, cv: Object.fromEntries(A._data().mods.map((m) => [m.id, m.cv])), ct: {} }] }; e._zeichne(); check("Akku: ein Tag läuft im Fenster eines Moduls", !!A._rp && A._dlg.open);
  const wirt = e.parentNode; e.remove(); await warte(0); wirt.append(e); await warte(0); A._sig = ""; await neuZeichnen(e, anlage()); // _sig leer: ein neuer Wert ist da, erst dann baut die bisherige Karte neu auf
  check("Akku: wieder eingehängt zeigt die Seite jetzt, nicht den Tag von vorher", !A._rp && text(e, ".gross") === vor, A._rp ? "der Tag spielt ohne Fenster weiter" : text(e, ".gross")); e.remove();
}

/* ---------- Reiter und Dashboard ---------- */
/* Kartenfabrik von Home Assistant, soweit die Reiterkarte sie braucht: „Klassisch“ ist ein Stapel (vertical-stack) */
globalThis.loadCardHelpers = async () => ({ createCardElement(c) { if (String(c.type).startsWith("custom:")) { const e = dok.createElement(c.type.slice(7)); e.setConfig(c); return e; } const e = dok.createElement("div"), K = (c.cards || []).map((k) => this.createCardElement(k)); e.append(...K); Object.defineProperty(e, "hass", { set: (h) => { for (const k of K) k.hass = h; } }); return e; } });
async function reiter() {
  const e = dok.createElement("reiter-neo3-card"); if (!check("reiter-neo3-card ist angemeldet", !!e.setConfig)) return;
  e.setConfig({ type: "custom:reiter-neo3-card", look_switch: true, tabs: [{ id: "akku", card: { type: "custom:akku-neo-card", ...AKKU } }, { id: "steuerung", card: { type: "custom:akku-steuerung-neo-card" } }] }); dok.body.append(e); e.hass = anlage();
  const da = (t) => bis(() => [...e.shadowRoot.querySelectorAll(".body > *")].find((x) => x.localName === t && !x.hidden)), taste = async (v) => { const b = eins(e, `.wahl [data-v=${v}]`); if (b) b.click(); await warte(60); };
  check("Reiter: zeigt Neo 3", !!(await da("akku-neo3-card"))); await bis(() => eins(e, ".wahl [data-v=neo3]")); schau(e); check("Reiter: Auswahl mit drei Ansichten", ["neo3", "neu", "alt"].every((v) => eins(e, `.wahl [data-v=${v}]`)));
  await taste("neu"); check("Reiter: „Neu“ zeigt die bisherige Karte", !!(await da("akku-neo-card"))); await taste("alt"); check("Reiter: „Klassisch“ zeigt die Karte davor", !!(await bis(() => { const x = eins(e, ".body akku-zellen-card"); return x && x.offsetParent; }))); await taste("neo3"); check("Reiter: zurück zu Neo 3", !!(await da("akku-neo3-card"))); schau(e);
}
async function dashboard() {
  const D = customElements.get("ll-strategy-dashboard-byd-akku"), N = customElements.get("ll-strategy-dashboard-byd-akku-neo3"); if (!check("Beide Dashboards sind angemeldet", !!(D && N))) return; const karten = (x) => (x.views || []).flatMap((v) => v.cards || []), h = anlage();
  const alt = await D.generate({ type: "custom:byd-akku" }, h), neu = await N.generate({ type: "custom:byd-akku-neo3" }, h);
  check("Dashboard: die Reiterkarte steht in views[].cards[]", karten(alt).some((k) => k.type === "custom:reiter-neo-card"), "Neo 3 findet sie dort nicht und zeigt das bisherige Dashboard"); check("Dashboard: Neo 3 setzt seine Reiterkarte ein", karten(neu).some((k) => k.type === "custom:reiter-neo3-card"));
}

/* ---------- Lauf ---------- */
for (const f of [steuerung, akku, akkuWieder, reiter, dashboard]) try { await f(); } catch (e) { check(`${f.name} läuft durch`, false, (e && e.stack ? e.stack.split("\n").slice(0, 3).join(" ") : String(e))); }
beobachte(null);
for (const [t, M] of offen) for (const s of LISTE.motoren[t].selektoren || []) check(`${t}: Selektor ${s}`, !M.has(s), "trifft in der gezeichneten Karte nichts mehr. Neo 3 sucht genau diese Verbindung (Klasse und Attribut am selben Element, Teil im richtigen Rahmen)");
for (const [k, da] of fragen) { const [t, s] = k.split("\t"); check(`Neo 3 fragt ${t} nach ${s}`, da, "in keinem der Zustände war etwas zu finden"); }
check("Neo 3 stellt Abfragen", fragen.size > 45, `nur ${fragen.size} mitgeschrieben`);
check("Keine Fehler beim Zeichnen", !fehler.length, [...new Set(fehler)].slice(0, 3).join(" | "));
Object.assign(console, { info, warn, log, error });
if (rot.length) console.log([...new Set(rot)].map((x) => `✗ ${x}`).join("\n") + "\n\nWas tun: Hat sich eine bisherige Karte geändert, Neo 3 anpassen und die Liste tests/neo3_schnittstelle.json nachziehen. Nennt eine Meldung die Nachbildung, fehlt ihr etwas, das der Browser kann: tests/neo3_dom.mjs ergänzen.");
console.log(`neo3_zeichnen_test: ${ok} geprüft, ${new Set(rot).size} fehlgeschlagen`);
process.exit(rot.length ? 1 : 0);
