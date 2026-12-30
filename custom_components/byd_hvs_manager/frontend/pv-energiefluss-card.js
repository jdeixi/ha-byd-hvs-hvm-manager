/*
 * PV-Energiefluss (PV Neo) – die Anlage in einem Bild: Sonne, Haus, Netz, Akku und Geräte, mit Himmel und Rückblick.
 * type: custom:pv-energiefluss-card   (ohne weitere Angaben: Die Karte sucht ihre Sensoren selbst)
 *
 * Quelle: Karte „Energiefluss Neo“ 0.6.2 desselben Autors (Vorläufer von 1.x, SHA-256 6b5a0362…). Hier neu: Sensoren von
 * selbst finden (efnFinden), mehrere Sprachen, Formular, Netz mit getrennten Sensoren für Bezug und Einspeisung.
 * Eigener Name, damit beide Karten in einem Home Assistant nebeneinander laufen können.
 *
 * Woher die Sensoren kommen (efnFinden) – was im YAML oder im Formular steht, hat immer Vorrang:
 *   1. Energie-Dashboard (energy/get_prefs): Leistungen (stat_rate, HA schreibt sie schon mit dem richtigen Vorzeichen:
 *      Netz + = Bezug, Akku + = Entladen), Ladestand, Kapazität und Geräte. Ältere HA kennen dort keine Leistungen.
 *   2. Fronius-Integration von Home Assistant: Gerät „Solarnetz“ mit den ab Werk eingeschalteten Sensoren
 *      (power_photovoltaics, power_grid_import/_export, power_battery_charge/_discharge, power_load_consumed).
 *   3. Sonst das Formular. Ist etwas nicht eindeutig (z. B. zwei Anlagen), rät die Karte nicht, sondern nennt es.
 *
 * Einstellungen (alle freiwillig):
 *   pv: { entity }                       Leistung der ganzen Anlage, oder
 *   strings: [{ name, entity, kwp }]     je String; `strings: auto` = aus dem Energie-Dashboard
 *   kwp: 9.9 | [5.4, 4.5]                Modulleistung, gesamt oder je gefundenem String
 *   grid: { entity, invert }             + = Bezug, oder { import_entity, export_entity }
 *   battery: { power_entity, invert } | { charge_entity, discharge_entity }, dazu soc_entity, reserve_entity, reserve,
 *            capacity_kwh, name, soc_decimals, control (Einstellungen der Akku-Steuerung für das Fenster); false = kein Akku
 *   home: { entity }                     Hausverbrauch; sonst gerechnet
 *   consumers: [{ name, entity, icon, auto_flow, off_text, threshold, … }]; false = keine Geräte
 *   ev: { name, entity, status_entity, mode_entity, icon } · weather: weather.x | false · co2: sensor.x | false
 *   title, names, colors, max_power, sky, day_curve, energy_today, layout (wide/compact), fill, nav, language
 *   design: neo2 (Vorgabe) | neo3. Neo3 hat vier Neuerungen, jede auch einzeln an- und abschaltbar (true/false):
 *     battery_origin   Sonne oder Netz im Akku: untere Schicht, Perlen, Streifen am Haus und in „Heute“
 *     night_sky        nachts Mondbogen, Ladestand seit Sonnenuntergang und Ausblick bis zum Aufgang
 *     peak_icons       Geräte an den Verbrauchsspitzen der Tageskurve
 *     clear_labels     Schrift mit Hintergrund, ganze Gerätenamen, geplante Strings in einer Zeile
 *   Fehlen Zähler, Ladestand-Verlauf oder Vorgeschichte, bleibt der betroffene Teil weg (dann wie Neo2).
 *   Mit neo3 zeichnet und bedient sich auch der Himmel anders (Klasse PvEnergieflussNeo3): Tag und Nacht als Seiten nebeneinander,
 *   Rückblick über 24 Stunden mit Wischen ab der gezeigten Zeit, Mond mit echter Phase. neo2 mit einzelnen Schaltern bleibt bei
 *   Zeichnung und Bedienung von Neo2.
 *
 * Bildsprache: runde Knoten mit einer großen Zahl, Mengen sind Formen. Sonne = Ring mit einem Abschnitt je String,
 * Haus = Ring mit der Herkunft des Stroms, Akku = Flüssigkeit bis zum Ladestand (Strich = Reserve), Netz = Ring der
 * Leistung. Himmel mit Sonnenbogen, Tageskurve und Wetter. Laufende Geräte hängen unter dem Haus, alle stehen im Dock.
 * „Heute“: wohin der Sonnenstrom ging und woher der Hausstrom kam. Wischen über den Himmel spult den Tag zurück.
 * Keine Abhängigkeiten, keine Zugriffe nach außen.
 */
const EFN_VERSION = "0.3.2";

const EFN_COLORS = { pv: "#E8A21A", battery: "#14A38B", grid: "#5B5FD6", ev: "#C2418F" };
// Rohzustand → Text (EFN_T „st.…“)
const EFN_STATUS = {
  run: "run", running: "run", finished: "finished", ready: "ready", inactive: "off", off: "off", delayedstart: "delayed",
  pause: "pause", actionrequired: "action", error: "error",
  // Bambu Lab (Druckstatus): Drucker und Laser
  finish: "finished", failed: "error", idle: "ready", prepare: "prepare", slicing: "slicing", init: "init", offline: "offline",
};
const EFN_NEO3 = ["battery_origin", "night_sky", "peak_icons", "clear_labels"]; // Neuerungen von Neo3, einzeln schaltbar
const EFN_BUSY = ["run", "running", "pause", "delayedstart", "actionrequired", "prepare"];
const EFN_EV_STATUS = { "no car": "nocar", idle: "ready", charging: "charging", waitcar: "waitcar", complete: "finished", ready: "ready", connected: "connected", error: "error", unknown: "none", unavailable: "unreachable" };
const EFN_PROG = { machine_care: "Maschinenpflege", night_wash: "Nacht", pre_rinse: "Vorspülen", kurz: "Kurz", quick: "Quick", glas: "Glas", intensiv: "Intensiv", eco: "Eco", auto: "Auto", cotton: "Baumwolle", mix: "Mix", synthetic: "Pflegeleicht" };
// Wetterzustand → Symbol (Name: EFN_T „wx.…“)
const EFN_WX = {
  "clear-night": "mdi:weather-night", cloudy: "mdi:weather-cloudy", exceptional: "mdi:alert-circle-outline", fog: "mdi:weather-fog",
  hail: "mdi:weather-hail", lightning: "mdi:weather-lightning", "lightning-rainy": "mdi:weather-lightning-rainy",
  partlycloudy: "mdi:weather-partly-cloudy", pouring: "mdi:weather-pouring", rainy: "mdi:weather-rainy", snowy: "mdi:weather-snowy",
  "snowy-rainy": "mdi:weather-snowy-rainy", sunny: "mdi:weather-sunny", windy: "mdi:weather-windy", "windy-variant": "mdi:weather-windy-variant",
};
// Himmel je Wetterzustand: [Bewölkung 0..1, Nebel, Niederschlag "rain" | "snow"]
const EFN_SKY_WX = {
  cloudy: [0.8], fog: [0.35, true], partlycloudy: [0.45], rainy: [0.9, false, "rain"], pouring: [1, false, "rain"], snowy: [0.85, false, "snow"],
  "snowy-rainy": [0.9, false, "snow"], hail: [0.9, false, "rain"], lightning: [0.9], "lightning-rainy": [1, false, "rain"], "windy-variant": [0.6], exceptional: [1],
};
// Symbol nach Gerätename, wenn kein icon angegeben ist (Reihenfolge zählt: Pool-Wärmepumpe vor Pool)
const EFN_GUESS = [
  [/w[äa]rmepumpe|heat.?pump/i, "mdi:heat-pump"], [/pool/i, "mdi:pool"], [/sp[üu]l|dish/i, "mdi:dishwasher"], [/trock|dryer/i, "mdi:tumble-dryer"],
  [/wasch|washer|washing/i, "mdi:washing-machine"], [/backofen|ofen|oven/i, "mdi:stove"], [/koch|herd|induk|cooktop|hob/i, "mdi:pot-steam"],
  [/kaffee|coffee/i, "mdi:coffee-maker"], [/laser/i, "mdi:laser-pointer"], [/drucker|printer|\bh2c\b|\bh2d\b|\bp1s\b|\bp1p\b|\bx1c?\b|\ba1\b|bambu/i, "mdi:printer-3d-nozzle"],
  [/wattpilot|wallbox|auto\b|car\b|\bev\b/i, "mdi:car-electric"], [/k[üu]hl|fridge|gefrier/i, "mdi:fridge"], [/boiler|warmwasser/i, "mdi:water-boiler"],
  [/klima|air.?con/i, "mdi:air-conditioner"], [/server|nas\b|rack/i, "mdi:server"], [/licht|light|lamp/i, "mdi:lightbulb"],
];
// Ersatzformen (24er-Raster), falls HA-Symbole nicht verfügbar sind
const EFN_GLYPH = {
  home: "M12 3 2 12h3v8h5v-6h4v6h5v-8h3z",
  grid: "M8 2h8l-1.4 5H19v2h-4.8l3 13h-2.3L12 12.6 9.1 22H6.8l3-13H5V7h4.4zM10.2 7h3.6l.5-3H9.7z",
  pv: "M3.5 15 6 4h12l2.5 11zM8 6.2 7.4 9h4V6.2zm5.6 0V9h4l-.6-2.8zM6.9 11l-.6 2.6h5.1V11zm5.7 0v2.6h5.1l-.6-2.6zM11 16h2v3h3v2H8v-2h3z",
  ev: "M5 11l1.6-4.6A2 2 0 0 1 8.5 5h7a2 2 0 0 1 1.9 1.4L19 11v7h-2.2v-2H7.2v2H5zm2.2-1h9.6l-1-3H8.2zM7.5 14a1.3 1.3 0 1 0 0-2.6 1.3 1.3 0 0 0 0 2.6zm9 0a1.3 1.3 0 1 0 0-2.6 1.3 1.3 0 0 0 0 2.6z",
  plug: "M9 3v5H7v4a5 5 0 0 0 4 4.9V21h2v-4.1a5 5 0 0 0 4-4.9V8h-2V3h-2v5h-2V3z",
  cloud: "M6.5 19a4.5 4.5 0 0 1-.6-9A6 6 0 0 1 17.6 9 5 5 0 0 1 17.5 19z",
  arrow: "M4 11h12.2l-5.6-5.6L12 4l8 8-8 8-1.4-1.4 5.6-5.6H4z",
};
const EFN_PIN = "M16,12V4H17V2H7V4H8V12L6,14V16H11.2V22H12.8V16H18V14L16,12Z";
const EFN_PLAY = "M8 5.1v13.8L19 12z", EFN_PAUSE = "M6.5 5h4v14h-4zm7 0h4v14h-4z";
const EFN_RP_SPEED = 3600e3 / 1.25; // Abspielen: eine Stunde in 1,25 s
const EFN_RP_IDLE = 30000; // Rückblick ohne Bedienung: nach 30 s zurück zu jetzt
const EFN_RP_RANGE = 864e5; // Neo3: so weit reicht der Rückblick zurück, 24 Stunden
const EFN_ZERO = { imp: 0, exp: 0, dis: 0, chg: 0, pvHome: 0, batHome: 0, gridHome: 0, pvBat: 0, pvGrid: 0, batGrid: 0, gridBat: 0 };

const efnSvg = (tag, attrs = {}, parent) => {
  const e = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  if (parent) parent.appendChild(e);
  return e;
};
const efnClamp = (v, a, b) => Math.max(a, Math.min(b, v));
// Anteil des Verbrauchs aus eigenem Strom (0–1), wie PV-Auswertung und PV-Statistik: ganzer Netzbezug zählt, auch der für den Akku
const efnAutark = (e) => (e.home > 0 ? efnClamp(1 - e.imp / e.home, 0, 1) : 0);
// Einen Wert weich zum Ziel führen, ohne Überschwingen (gedämpfte Feder): T = Dauer in s, dt = Schritt in s → [Wert, Tempo]
const efnDamp = (x, to, v, T, dt) => { const w = 2 / T, k = w * dt, e = 1 / (1 + k + 0.48 * k * k + 0.235 * k * k * k), d = x - to, m = (v + w * d) * dt; return [to + (d + m) * e, (v - w * m) * e]; };
const efnF = (v) => (Math.round(v * 10) / 10).toString();
// Punkt auf einem Kreis; Winkel in Grad, 0 = oben, im Uhrzeigersinn
const efnPt = (cx, cy, r, a) => { const t = (a * Math.PI) / 180; return [cx + r * Math.sin(t), cy - r * Math.cos(t)]; };
const efnArc = (cx, cy, r, a0, a1) => {
  if (a1 - a0 <= 0.05) return "";
  if (a1 - a0 >= 359.95) a1 = a0 + 359.95;
  const [x0, y0] = efnPt(cx, cy, r, a0), [x1, y1] = efnPt(cx, cy, r, a1);
  return `M${efnF(x0)} ${efnF(y0)}A${r} ${r} 0 ${a1 - a0 > 180 ? 1 : 0} 1 ${efnF(x1)} ${efnF(y1)}`;
};
const efnHex = (h) => { const m = /^#?([0-9a-f]{6})$/i.exec(String(h || "").trim()); if (!m) return null; const n = parseInt(m[1], 16); return [(n >> 16) & 255, (n >> 8) & 255, n & 255]; };
const efnMix = (a, b, k) => { const x = efnHex(a), y = efnHex(b); if (!x || !y) return a; return "#" + x.map((v, i) => Math.round(v + (y[i] - v) * k).toString(16).padStart(2, "0")).join(""); };
// Mondphase 0..1 (0 = Neumond, 0,25 = erstes Viertel, 0,5 = Vollmond) aus dem Winkel zwischen Sonne und Mond, mit den größten
// Störungen der Mondbahn (nach Meeus). An Finsternissen geprüft: auf etwa eine halbe Stunde genau.
const efnMoon = (t) => {
  const R = Math.PI / 180, T = (t / 864e5 + 2440587.5 - 2451545) / 36525, s = (x) => Math.sin(x * R);
  const D = 297.8501921 + 445267.1114034 * T, M = 357.5291092 + 35999.0502909 * T, A = 134.9633964 + 477198.8675055 * T;
  const e = D + 6.289 * s(A) - 2.1 * s(M) + 1.274 * s(2 * D - A) + 0.658 * s(2 * D) + 0.214 * s(2 * A) + 0.11 * s(D);
  return (((e / 360) % 1) + 1) % 1;
};
const efnMoonLit = (ph) => (1 - Math.cos(2 * Math.PI * ph)) / 2; // beleuchteter Teil der Scheibe 0..1
// Beleuchteter Teil als Pfad, Radius r: Halbkreis am Rand (zunehmend rechts), zurück entlang der Schattengrenze (halbe Ellipse)
const efnMoonPath = (r, ph) => {
  const k = Math.cos(2 * Math.PI * ph), w = ph < 0.5 ? 1 : 0;
  return `M0 ${-r}A${r} ${r} 0 0 ${w} 0 ${r}A${(Math.abs(k) * r).toFixed(2)} ${r} 0 0 ${(k > 0) === !!w ? 0 : 1} 0 ${-r}Z`;
};
// Mondflecken, wie man sie mit freiem Auge sieht (Norden oben): [x, y, rx, ry] im Einheitskreis
const EFN_MARIA = [[-0.3, -0.45, 0.28, 0.25], [0.2, -0.42, 0.18, 0.17], [0.38, -0.12, 0.22, 0.17], [0.7, -0.28, 0.09, 0.12], [0.62, 0.1, 0.11, 0.18],
  [0.42, 0.22, 0.09, 0.1], [-0.62, -0.1, 0.2, 0.36], [-0.32, 0.05, 0.22, 0.16], [-0.16, 0.34, 0.2, 0.15], [-0.52, 0.42, 0.1, 0.1], [0.02, -0.78, 0.34, 0.05]];
// Trennstellen für lange Gerätenamen („Wasch-maschine“ statt „Waschmaschi-ne“); nach / und - darf umgebrochen werden
const efnSoft = (n) => String(n).replace(/([a-zäöüß]{3,})(maschine|schrank|pumpe|automat|heizung|spüler|drucker|platte|gerät|steckdose|fernseher|speicher)/gi, "$1\u00AD$2").replace(/([/-])(?=\S)/g, "$1\u200B");
const efnSleep = (ms) => new Promise((r) => setTimeout(r, ms));
function efnPretty(raw, lang) {
  const k = String(raw || "").split(".").pop().replace(/^.*_program_/, ""), PR = lang === "de" ? EFN_PROG : {};
  if (PR[k]) return PR[k];
  const m = /^([a-z_]+?)_(\d+)$/.exec(k);
  if (m) return `${PR[m[1]] || m[1][0].toUpperCase() + m[1].slice(1).replace(/_/g, " ")} ${m[2]}${Number(m[2]) >= 30 ? "°" : ""}`;
  return k ? k[0].toUpperCase() + k.slice(1).replace(/_/g, " ") : "";
}

/* Symbole: HA zeichnet mdi-Symbole mit <ha-icon>. Den Pfad holen wir einmal aus dessen Shadow-DOM
 * (ha-icon → ha-svg-icon.path) und zeichnen ihn selbst ins SVG – so skaliert er sauber mit. */
const EFN_ICONS = new Map(); // Name → Pfad | null | Promise
function efnIcon(name, lab) {
  if (!name) return null;
  const hit = EFN_ICONS.get(name);
  if (hit !== undefined) return Promise.resolve(hit);
  if (!lab || !lab.isConnected) return null; // später noch einmal versuchen
  const p = (async () => {
    if (!customElements.get("ha-icon")) await Promise.race([customElements.whenDefined("ha-icon"), efnSleep(4000)]);
    if (!customElements.get("ha-icon")) return null;
    const el = document.createElement("ha-icon");
    el.setAttribute("icon", name);
    el.icon = name;
    lab.appendChild(el);
    try {
      for (let i = 0; i < 50; i++) {
        await efnSleep(i < 10 ? 60 : 200);
        const sv = el.shadowRoot && el.shadowRoot.querySelector("ha-svg-icon");
        let d = sv && sv.path;
        if (!d && sv && sv.shadowRoot) { const pe = sv.shadowRoot.querySelector("path"); d = pe && pe.getAttribute("d"); }
        if (d) return d;
      }
      return null;
    } finally { el.remove(); }
  })();
  EFN_ICONS.set(name, p);
  p.then((d) => EFN_ICONS.set(name, d || null), () => EFN_ICONS.set(name, null));
  return p;
}

/* ---------- Texte ---------- Deutsch und Englisch stehen hier, die übrigen Sprachen im Block darunter (aus der JSON-Datei
   daneben). Eine Sprache, die es nicht gibt, bekommt Englisch. */
const EFN_T = {
  de: {
    "card.name": "PV-Energiefluss (PV Neo)", "card.desc": "Sonne, Haus, Netz, Akku und Geräte in einem Bild, mit Himmel, Tageskurve und Rückblick. Findet die Sensoren selbst.",
    "n.pv": "Sonne", "n.home": "Haus", "n.battery": "Akku", "n.grid": "Netz", "n.ev": "Wallbox",
    "st.run": "läuft", "st.finished": "fertig", "st.ready": "bereit", "st.off": "aus", "st.delayed": "Startzeit gesetzt", "st.pause": "Pause",
    "st.action": "Eingriff nötig", "st.error": "Fehler", "st.prepare": "bereitet vor", "st.slicing": "wird vorbereitet", "st.init": "startet",
    "st.offline": "offline", "st.nocar": "kein Auto", "st.charging": "lädt", "st.waitcar": "wartet aufs Auto", "st.connected": "Auto da",
    "st.none": "–", "st.unreachable": "nicht erreichbar",
    "wx.clear-night": "klar", "wx.cloudy": "bewölkt", "wx.exceptional": "Unwetter", "wx.fog": "Nebel", "wx.hail": "Hagel", "wx.lightning": "Gewitter",
    "wx.lightning-rainy": "Gewitter, Regen", "wx.partlycloudy": "teilweise bewölkt", "wx.pouring": "starker Regen", "wx.rainy": "Regen",
    "wx.snowy": "Schnee", "wx.snowy-rainy": "Schneeregen", "wx.sunny": "sonnig", "wx.windy": "windig", "wx.windy-variant": "windig, bewölkt",
    "dev.none": "nicht eingebunden", "dev.later": "startet später", "dev.door_open": "Tür offen", "dev.door_closed": "Tür zu",
    "dev.door_locked": "Tür verriegelt", "dev.unload": "ausräumen", "dev.hint": "Antippen: im Fluss anheften/lösen · lange drücken: Details",
    "na": "nicht verfügbar", "missing": "fehlt", "till": "bis {t}", "today": "heute", "tomorrow": "morgen", "more": "weitere", "planned": "geplant",
    "page": "Seite", "weather": "Wetter", "close": "Schließen", "flow": "Energiefluss", "rest": "übriges Haus",
    "rp.name": "Rückblick", "rp.play": "Abspielen", "rp.pause": "Anhalten", "rp.time": "Uhrzeit im Rückblick", "rp.now": "Jetzt", "rp.none": "kein Verlauf",
    "rp.aria": "Tag zurückspulen", "rp.hint": "Über den Himmel wischen oder tippen: den heutigen Tag zurückspulen",
    "rp.aria24": "Zurückspulen", "rp.hint24": "Über den Himmel wischen oder tippen: bis zu 24 Stunden zurückspulen", "rp.yest": "gestern {t}", "rp.ring": "jetzt",
    "td.gen": "Erzeugt", "td.self": "selbst genutzt", "td.use": "Verbraucht", "td.aut": "autark", "td.gb": "{v} gingen aus dem Netz in den Akku. Sie zählen als Netzbezug, nicht als eigener Strom.",
    "cv.title": "Heute: Sonne (Fläche), Prognose (gestrichelt), Hausverbrauch (Linie)", "cv.title24": "Sonne (Fläche), Prognose (gestrichelt), Hausverbrauch (Linie)",
    "cv.pv": "Sonne", "cv.fc": "Prognose", "cv.home": "Verbrauch",
    "night": "Nacht", "night_rise": "Nacht · Aufgang {t}", "of_kwp": "{p} % von {k} kWp", "expected": "erwartet {p} %", "of_fc": "{a} von ~{b}",
    "own": "{p} % eigener Strom", "import": "Bezug", "export": "Einspeisung", "idle": "ruhig",
    "bat.wait": "wartet", "bat.chg": "lädt {w}", "bat.dis": "entlädt {w}", "bat.full": "voll {t}", "bat.empty": "reicht bis {t}",
    "co2.title": "CO₂ im Netz", "co2.fossil": "{p} fossil", "co2.good": "sauber", "co2.mid": "mittel", "co2.bad": "hoch",
    "hint.miss": "Noch nicht gefunden: {l}.", "hint.many": "Mehrere gefunden, bitte auswählen: {l}.",
    "hint.how": "Wähle die Sensoren im Formular aus: im Dashboard „BYD Akku“ oben rechts auf den Stift, sonst „Karte bearbeiten“. Oder trage die Leistungssensoren im Energie-Dashboard ein, dann findet die Karte sie selbst (neuere Home-Assistant-Versionen).",
    "hint.pv": "Leistung der Sonne", "hint.grid": "Leistung am Netz", "hint.battery": "Leistung des Akkus", "hint.soc": "Ladestand",
    "err.obj": "{k}: hier gehören Einstellungen in Klammern hin, z. B. {k}: { entity: sensor.… }", "err.list": "{k}: hier gehört eine Liste hin",
    "ed.found": "Gefunden: {x}", "ed.none": "Nichts gefunden, bitte auswählen", "ed.sec_pv": "Sonne", "ed.sec_grid": "Netz und Haus", "ed.sec_bat": "Akku", "ed.sec_dev": "Geräte", "ed.sec_more": "Wetter, CO₂ und Aussehen",
    "ed.pv": "Leistung der ganzen Anlage", "ed.pv_h": "Nur nötig, wenn nichts gefunden wurde oder etwas nicht stimmt", "ed.kwp": "Modulleistung {n}",
    "ed.grid_entity": "Netz: ein Sensor", "ed.grid_entity_h": "Plus = Bezug, Minus = Einspeisung", "ed.grid_invert": "Netz: Vorzeichen umdrehen",
    "ed.grid_import": "Netz: Bezug (zwei Sensoren)", "ed.grid_export": "Netz: Einspeisung (zwei Sensoren)", "ed.home": "Hausverbrauch", "ed.home_h": "Ohne Angabe: von Fronius oder aus Sonne, Netz und Akku gerechnet",
    "ed.akku": "Akku anzeigen", "ed.bat_power": "Akku: ein Sensor", "ed.bat_power_h": "Plus = Entladen, Minus = Laden", "ed.bat_invert": "Akku: Vorzeichen umdrehen", "ed.bat_charge": "Akku: Laden (zwei Sensoren)", "ed.bat_discharge": "Akku: Entladen (zwei Sensoren)",
    "ed.soc": "Ladestand", "ed.reserve": "Notstromreserve", "ed.reserve_h": "Strich im Akku", "ed.capacity": "Nutzbare Kapazität", "ed.capacity_h": "Für „voll …“ und „reicht bis …“",
    "ed.auto": "Geräte aus dem Energie-Dashboard", "ed.devices": "Weitere Geräte (Leistung)", "ed.name": "Name", "ed.icon": "Symbol", "ed.steady": "Dauerläufer", "ed.steady_h": "Nur unten in der Leiste, hängt sich nicht von selbst unter das Haus", "ed.hidden": "Ausblenden", "ed.ev": "Wallbox (Leistung)",
    "ed.wetter": "Wetter am Himmel", "ed.weather": "Wetter-Entität", "ed.co2an": "CO₂ im Netz anzeigen", "ed.title": "Titel", "ed.sky": "Himmel", "ed.day_curve": "Tageskurve", "ed.energy_today": "Balken „heute“", "ed.fill": "Bildschirmhöhe füllen", "ed.fill_h": "Für Wanddisplays", "ed.max_power": "Größte Leistung", "ed.max_power_h": "Für die Breite der Linien, Standard 10000 W",
    "ed.language": "Sprache", "ed.lang_auto": "wie Home Assistant",
    "sun_own": "{p} % Sonnenstrom", "sun_home": "{p} % Sonnenstrom im Haus", "td.sun": "Sonnenstrom",
    "bo.sun": "{p} % Sonne", "bo.sun_l": "{p} % von der Sonne", "bo.grid": "{p} % Netz", "bo.grid_l": "{p} % aus dem Netz", "bo.aria": "{p} % davon aus dem Netz",
    "bo.tip": "Akku: {a} kWh, davon {s} kWh von der Sonne und {g} kWh aus dem Netz geladen",
    "nt.out": "Ausblick", "nt.empty": "Akku leer · Netz", "nt.grid": "~{t} · ab hier Netz", "nt.grid_s": "~{t} Netz", "nt.full": "voll ~{t}",
    "nt.rise": "Aufgang {t} · morgen ~{k}", "nt.sun": "reicht bis zur Sonne", "nt.sun_l": "reicht bis zur Sonne · dann ~{p} %",
    "moon.new": "Neumond", "moon.full": "Vollmond", "moon.q1": "Halbmond, zunehmend", "moon.q3": "Halbmond, abnehmend", "moon.wax": "zunehmend {p} %", "moon.wane": "abnehmend {p} %",
    "err.design": "design: neo2 oder neo3",
    "ed.design": "Ansicht", "ed.design_h": "Neo3 zeigt zusätzlich, woher der Akkustrom kam, nachts den Akku bis zum Morgen und die Geräte an den Verbrauchsspitzen, und spult 24 Stunden zurück", "ed.neo2": "Neo2", "ed.neo3": "Neo3 (neu)", "ed.sec_neo3": "Neuerungen von Neo3",
    "ed.battery_origin": "Herkunft des Akkustroms", "ed.battery_origin_h": "Sonne oder Netz. Braucht die Zähler von Sonne, Netz und Akku im Energie-Dashboard und einige Tage Verlauf",
    "ed.night_sky": "Nachthimmel mit Akku-Ausblick", "ed.night_sky_h": "Mond statt Sonne, dazu der Ladestand bis zum Sonnenaufgang",
    "ed.peak_icons": "Geräte an den Verbrauchsspitzen", "ed.peak_icons_h": "Braucht Geräte mit Leistungssensor", "ed.clear_labels": "Ruhigere Beschriftung", "ed.clear_labels_h": "Schrift mit Hintergrund, ganze Gerätenamen",
  },
  en: {
    "card.name": "PV energy flow (PV Neo)", "card.desc": "Sun, home, grid, battery and devices in one picture, with sky, day curve and replay. Finds its sensors by itself.",
    "n.pv": "Sun", "n.home": "Home", "n.battery": "Battery", "n.grid": "Grid", "n.ev": "Wallbox",
    "st.run": "running", "st.finished": "done", "st.ready": "ready", "st.off": "off", "st.delayed": "start time set", "st.pause": "paused",
    "st.action": "needs attention", "st.error": "error", "st.prepare": "preparing", "st.slicing": "being prepared", "st.init": "starting",
    "st.offline": "offline", "st.nocar": "no car", "st.charging": "charging", "st.waitcar": "waiting for car", "st.connected": "car connected",
    "st.none": "–", "st.unreachable": "not reachable",
    "wx.clear-night": "clear", "wx.cloudy": "cloudy", "wx.exceptional": "severe weather", "wx.fog": "fog", "wx.hail": "hail", "wx.lightning": "thunderstorm",
    "wx.lightning-rainy": "thunderstorm, rain", "wx.partlycloudy": "partly cloudy", "wx.pouring": "heavy rain", "wx.rainy": "rain",
    "wx.snowy": "snow", "wx.snowy-rainy": "sleet", "wx.sunny": "sunny", "wx.windy": "windy", "wx.windy-variant": "windy, cloudy",
    "dev.none": "not set up", "dev.later": "starts later", "dev.door_open": "door open", "dev.door_closed": "door closed",
    "dev.door_locked": "door locked", "dev.unload": "unload", "dev.hint": "Tap: pin to or remove from the flow · hold: details",
    "na": "not available", "missing": "missing", "till": "until {t}", "today": "today", "tomorrow": "tomorrow", "more": "more", "planned": "planned",
    "page": "Page", "weather": "Weather", "close": "Close", "flow": "Energy flow", "rest": "rest of home",
    "rp.name": "Replay", "rp.play": "Play", "rp.pause": "Pause", "rp.time": "Time in the replay", "rp.now": "Now", "rp.none": "no history",
    "rp.aria": "Rewind the day", "rp.hint": "Swipe or tap the sky: rewind today",
    "rp.aria24": "Rewind", "rp.hint24": "Swipe or tap the sky: rewind up to 24 hours", "rp.yest": "yesterday {t}", "rp.ring": "now",
    "td.gen": "Produced", "td.self": "used at home", "td.use": "Used", "td.aut": "self-sufficient", "td.gb": "{v} went from the grid into the battery. They count as grid import, not as your own power.",
    "cv.title": "Today: sun (area), forecast (dashed), home consumption (line)", "cv.title24": "Sun (area), forecast (dashed), home consumption (line)",
    "cv.pv": "Sun", "cv.fc": "Forecast", "cv.home": "Consumption",
    "night": "Night", "night_rise": "Night · sunrise {t}", "of_kwp": "{p}% of {k} kWp", "expected": "expected {p}%", "of_fc": "{a} of ~{b}",
    "own": "{p}% own power", "import": "Import", "export": "Export", "idle": "idle",
    "bat.wait": "idle", "bat.chg": "charging {w}", "bat.dis": "discharging {w}", "bat.full": "full {t}", "bat.empty": "lasts until {t}",
    "co2.title": "CO₂ in the grid", "co2.fossil": "{p} fossil", "co2.good": "clean", "co2.mid": "medium", "co2.bad": "high",
    "hint.miss": "Not found yet: {l}.", "hint.many": "Found more than one, please choose: {l}.",
    "hint.how": "Choose the sensors in the form: on the “BYD battery” dashboard use the pencil at the top right, otherwise “Edit card”. Or add the power sensors to the energy dashboard and the card finds them by itself (newer Home Assistant versions).",
    "hint.pv": "solar power", "hint.grid": "grid power", "hint.battery": "battery power", "hint.soc": "state of charge",
    "err.obj": "{k}: expected settings in braces, for example {k}: { entity: sensor.… }", "err.list": "{k}: expected a list",
    "ed.found": "Found: {x}", "ed.none": "Nothing found, please choose", "ed.sec_pv": "Sun", "ed.sec_grid": "Grid and home", "ed.sec_bat": "Battery", "ed.sec_dev": "Devices", "ed.sec_more": "Weather, CO₂ and look",
    "ed.pv": "Power of the whole system", "ed.pv_h": "Only needed if nothing was found or something is wrong", "ed.kwp": "Panel power {n}",
    "ed.grid_entity": "Grid: one sensor", "ed.grid_entity_h": "Plus = import, minus = export", "ed.grid_invert": "Grid: flip the sign",
    "ed.grid_import": "Grid: import (two sensors)", "ed.grid_export": "Grid: export (two sensors)", "ed.home": "Home consumption", "ed.home_h": "If empty: from Fronius, or calculated from sun, grid and battery",
    "ed.akku": "Show the battery", "ed.bat_power": "Battery: one sensor", "ed.bat_power_h": "Plus = discharging, minus = charging", "ed.bat_invert": "Battery: flip the sign", "ed.bat_charge": "Battery: charging (two sensors)", "ed.bat_discharge": "Battery: discharging (two sensors)",
    "ed.soc": "State of charge", "ed.reserve": "Backup reserve", "ed.reserve_h": "Line inside the battery", "ed.capacity": "Usable capacity", "ed.capacity_h": "For “full …” and “lasts until …”",
    "ed.auto": "Devices from the energy dashboard", "ed.devices": "More devices (power)", "ed.name": "Name", "ed.icon": "Icon", "ed.steady": "Always on", "ed.steady_h": "Only in the row at the bottom, does not attach itself below the home", "ed.hidden": "Hide", "ed.ev": "Wallbox (power)",
    "ed.wetter": "Weather in the sky", "ed.weather": "Weather entity", "ed.co2an": "Show CO₂ in the grid", "ed.title": "Title", "ed.sky": "Sky", "ed.day_curve": "Day curve", "ed.energy_today": "“today” bars", "ed.fill": "Fill the screen height", "ed.fill_h": "For wall displays", "ed.max_power": "Largest power", "ed.max_power_h": "For the width of the lines, default 10000 W",
    "ed.language": "Language", "ed.lang_auto": "same as Home Assistant",
    "sun_own": "{p}% solar power", "sun_home": "{p}% solar power at home", "td.sun": "solar power",
    "bo.sun": "{p}% sun", "bo.sun_l": "{p}% from the sun", "bo.grid": "{p}% grid", "bo.grid_l": "{p}% from the grid", "bo.aria": "{p}% of it from the grid",
    "bo.tip": "Battery: {a} kWh, of which {s} kWh charged from the sun and {g} kWh from the grid",
    "nt.out": "Outlook", "nt.empty": "Battery empty · grid", "nt.grid": "~{t} · grid from here", "nt.grid_s": "~{t} grid", "nt.full": "full ~{t}",
    "nt.rise": "Sunrise {t} · tomorrow ~{k}", "nt.sun": "lasts until sunrise", "nt.sun_l": "lasts until sunrise · then ~{p}%",
    "moon.new": "New moon", "moon.full": "Full moon", "moon.q1": "First quarter", "moon.q3": "Last quarter", "moon.wax": "waxing {p}%", "moon.wane": "waning {p}%",
    "err.design": "design: neo2 or neo3",
    "ed.design": "Look", "ed.design_h": "Neo3 also shows where the battery power came from, the battery until morning at night, and the devices at the consumption peaks, and rewinds 24 hours", "ed.neo2": "Neo2", "ed.neo3": "Neo3 (new)", "ed.sec_neo3": "What is new in Neo3",
    "ed.battery_origin": "Origin of the battery power", "ed.battery_origin_h": "Sun or grid. Needs the meters of sun, grid and battery in the energy dashboard and a few days of history",
    "ed.night_sky": "Night sky with battery outlook", "ed.night_sky_h": "Moon instead of the sun, with the state of charge until sunrise",
    "ed.peak_icons": "Devices at the consumption peaks", "ed.peak_icons_h": "Needs devices with a power sensor", "ed.clear_labels": "Calmer labels", "ed.clear_labels_h": "Text with a background, full device names",
  },
};
// I18N-START (von werkzeuge/karten_sprachen.mjs erzeugt – Texte nur in pv-energiefluss-card.i18n.json ändern)
const EFN_I18N = {
  it: {"card.name":"Flusso energia FV (PV Neo)","card.desc":"Sole, casa, rete, batteria e dispositivi in un’unica immagine, con cielo, curva giornaliera e riproduzione. Trova i sensori da sola.","n.pv":"Sole","n.home":"Casa","n.battery":"Batteria","n.grid":"Rete","n.ev":"Wallbox","st.run":"in corso","st.finished":"terminato","st.ready":"pronto","st.off":"spento","st.delayed":"avvio programmato","st.pause":"in pausa","st.action":"serve un intervento","st.error":"errore","st.prepare":"si prepara","st.slicing":"in preparazione","st.init":"in avvio","st.offline":"offline","st.nocar":"nessuna auto","st.charging":"in carica","st.waitcar":"in attesa dell’auto","st.connected":"auto collegata","st.none":"–","st.unreachable":"non raggiungibile","wx.clear-night":"sereno","wx.cloudy":"nuvoloso","wx.exceptional":"maltempo","wx.fog":"nebbia","wx.hail":"grandine","wx.lightning":"temporale","wx.lightning-rainy":"temporale, pioggia","wx.partlycloudy":"parzialmente nuvoloso","wx.pouring":"pioggia forte","wx.rainy":"pioggia","wx.snowy":"neve","wx.snowy-rainy":"nevischio","wx.sunny":"soleggiato","wx.windy":"ventoso","wx.windy-variant":"ventoso, nuvoloso","dev.none":"non configurato","dev.later":"parte più tardi","dev.door_open":"sportello aperto","dev.door_closed":"sportello chiuso","dev.door_locked":"sportello bloccato","dev.unload":"da svuotare","dev.hint":"Tocca: fissa nel flusso o togli dal flusso · tieni premuto: dettagli","na":"non disponibile","missing":"manca","till":"fino alle {t}","today":"oggi","tomorrow":"domani","more":"altri","planned":"in progetto","page":"Pagina","weather":"Meteo","close":"Chiudi","flow":"Flusso energia","rest":"resto della casa","rp.name":"Riproduzione","rp.play":"Riproduci","rp.pause":"Pausa","rp.time":"Ora nella riproduzione","rp.now":"Ora","rp.none":"nessuna cronologia","rp.aria":"Riavvolgi la giornata","rp.hint":"Scorri o tocca il cielo: riavvolgi la giornata di oggi","rp.aria24":"Riavvolgi","rp.hint24":"Scorri o tocca il cielo: riavvolgi fino a 24 ore","rp.yest":"ieri {t}","rp.ring":"ora","td.gen":"Prodotta","td.self":"autoconsumata","td.use":"Consumata","td.aut":"autosufficienza","td.gb":"{v} sono passati dalla rete alla batteria. Contano come prelievo dalla rete, non come energia propria.","cv.title":"Oggi: sole (area), previsione (tratteggiata), consumo della casa (linea)","cv.title24":"Sole (area), previsione (tratteggiata), consumo della casa (linea)","cv.pv":"Sole","cv.fc":"Previsione","cv.home":"Consumo","night":"Notte","night_rise":"Notte · alba {t}","of_kwp":"{p} % di {k} kWp","expected":"atteso {p} %","of_fc":"{a} di ~{b}","own":"{p} % autoprodotta","import":"Prelievo","export":"Immissione","idle":"a riposo","bat.wait":"in attesa","bat.chg":"in carica {w}","bat.dis":"in scarica {w}","bat.full":"piena {t}","bat.empty":"dura fino a {t}","co2.title":"CO₂ nella rete","co2.fossil":"{p} fossile","co2.good":"bassa","co2.mid":"media","co2.bad":"alta","hint.miss":"Non ancora trovato: {l}.","hint.many":"Trovato più di un sensore, scegli tu: {l}.","hint.how":"Scegli i sensori nelle impostazioni della scheda: nella dashboard «Batteria BYD» con la matita in alto a destra, altrimenti con «Modifica scheda». Oppure inserisci i sensori di potenza nella dashboard Energia, poi la scheda li trova da sola (versioni più recenti di Home Assistant).","hint.pv":"potenza solare","hint.grid":"potenza di rete","hint.battery":"potenza della batteria","hint.soc":"stato di carica","err.obj":"{k}: qui servono delle impostazioni tra parentesi graffe, ad esempio {k}: { entity: sensor.… }","err.list":"{k}: qui serve un elenco","ed.found":"Trovato: {x}","ed.none":"Nessun risultato, scegli tu","ed.sec_pv":"Sole","ed.sec_grid":"Rete e casa","ed.sec_bat":"Batteria","ed.sec_dev":"Dispositivi","ed.sec_more":"Meteo, CO₂ e aspetto","ed.pv":"Potenza dell’intero impianto","ed.pv_h":"Serve solo se non è stato trovato nulla o se qualcosa non torna","ed.kwp":"Potenza dei moduli {n}","ed.grid_entity":"Rete: un sensore","ed.grid_entity_h":"Più = prelievo, meno = immissione","ed.grid_invert":"Rete: inverti il segno","ed.grid_import":"Rete: prelievo (due sensori)","ed.grid_export":"Rete: immissione (due sensori)","ed.home":"Consumo della casa","ed.home_h":"Se vuoto: da Fronius oppure calcolato da sole, rete e batteria","ed.akku":"Mostra batteria","ed.bat_power":"Batteria: un sensore","ed.bat_power_h":"Più = scarica, meno = carica","ed.bat_invert":"Batteria: inverti il segno","ed.bat_charge":"Batteria: carica (due sensori)","ed.bat_discharge":"Batteria: scarica (due sensori)","ed.soc":"Stato di carica","ed.reserve":"Riserva di emergenza","ed.reserve_h":"Linea nella batteria","ed.capacity":"Capacità utilizzabile","ed.capacity_h":"Per «piena …» e «dura fino a …»","ed.auto":"Dispositivi dalla dashboard Energia","ed.devices":"Altri dispositivi (potenza)","ed.name":"Nome","ed.icon":"Icona","ed.steady":"Sempre acceso","ed.steady_h":"Solo nella barra in basso, non si aggancia da solo sotto la casa","ed.hidden":"Nascondi","ed.ev":"Wallbox (potenza)","ed.wetter":"Meteo nel cielo","ed.weather":"Entità meteo","ed.co2an":"Mostra CO₂ nella rete","ed.title":"Titolo","ed.sky":"Cielo","ed.day_curve":"Curva giornaliera","ed.energy_today":"Barre «oggi»","ed.fill":"Riempi l’altezza dello schermo","ed.fill_h":"Per display a parete","ed.max_power":"Potenza massima","ed.max_power_h":"Per lo spessore delle linee, predefinito 10000 W","ed.language":"Lingua","ed.lang_auto":"come Home Assistant","sun_own":"{p} % solare","sun_home":"{p} % solare in casa","td.sun":"energia solare","bo.sun":"{p} % sole","bo.sun_l":"{p} % dal sole","bo.grid":"{p} % rete","bo.grid_l":"{p} % dalla rete","bo.aria":"di cui {p} % dalla rete","bo.tip":"Batteria: {a} kWh, di cui {s} kWh caricati dal sole e {g} kWh dalla rete","nt.out":"Previsione","nt.empty":"Batteria vuota · rete","nt.grid":"~{t} · da qui rete","nt.grid_s":"~{t} rete","nt.full":"piena ~{t}","nt.rise":"Alba {t} · domani ~{k}","nt.sun":"dura fino all’alba","nt.sun_l":"dura fino all’alba · poi ~{p} %","moon.new":"Luna nuova","moon.full":"Luna piena","moon.q1":"Primo quarto","moon.q3":"Ultimo quarto","moon.wax":"crescente {p} %","moon.wane":"calante {p} %","err.design":"design: neo2 o neo3","ed.design":"Vista","ed.design_h":"Neo3 mostra anche da dove è arrivata l’energia della batteria, di notte la batteria fino al mattino e i dispositivi sui picchi di consumo, e riavvolge fino a 24 ore","ed.neo2":"Neo2","ed.neo3":"Neo3 (nuovo)","ed.sec_neo3":"Novità di Neo3","ed.battery_origin":"Origine dell’energia della batteria","ed.battery_origin_h":"Sole o rete. Richiede i contatori di sole, rete e batteria nella dashboard Energia e alcuni giorni di cronologia","ed.night_sky":"Cielo notturno con previsione della batteria","ed.night_sky_h":"Luna al posto del sole, con lo stato di carica fino all’alba","ed.peak_icons":"Dispositivi sui picchi di consumo","ed.peak_icons_h":"Richiede dispositivi con sensore di potenza","ed.clear_labels":"Etichette più pulite","ed.clear_labels_h":"Testo con sfondo, nomi completi dei dispositivi"},
  fr: {"card.name":"Flux d’énergie PV (PV Neo)","card.desc":"Soleil, maison, réseau, batterie et appareils sur une seule image, avec ciel, courbe du jour et rétrospective. Trouve ses capteurs automatiquement.","n.pv":"Soleil","n.home":"Maison","n.battery":"Batterie","n.grid":"Réseau","n.ev":"Borne de recharge","st.run":"en cours","st.finished":"terminé","st.ready":"prêt","st.off":"à l’arrêt","st.delayed":"départ programmé","st.pause":"en pause","st.action":"action requise","st.error":"erreur","st.prepare":"se prépare","st.slicing":"en préparation","st.init":"démarre","st.offline":"hors ligne","st.nocar":"aucune voiture","st.charging":"en charge","st.waitcar":"attend la voiture","st.connected":"voiture branchée","st.none":"–","st.unreachable":"injoignable","wx.clear-night":"dégagé","wx.cloudy":"nuageux","wx.exceptional":"intempéries","wx.fog":"brouillard","wx.hail":"grêle","wx.lightning":"orage","wx.lightning-rainy":"orage, pluie","wx.partlycloudy":"partiellement nuageux","wx.pouring":"forte pluie","wx.rainy":"pluie","wx.snowy":"neige","wx.snowy-rainy":"neige fondue","wx.sunny":"ensoleillé","wx.windy":"venteux","wx.windy-variant":"venteux, nuageux","dev.none":"non configuré","dev.later":"démarre plus tard","dev.door_open":"porte ouverte","dev.door_closed":"porte fermée","dev.door_locked":"porte verrouillée","dev.unload":"à vider","dev.hint":"Toucher : épingler au flux ou l’en retirer · appui long : détails","na":"indisponible","missing":"manquant","till":"jusqu’à {t}","today":"ce jour","tomorrow":"demain","more":"autres","planned":"prévu","page":"Page","weather":"Météo","close":"Fermer","flow":"Flux d’énergie","rest":"reste de la maison","rp.name":"Rétrospective","rp.play":"Lire","rp.pause":"Mettre en pause","rp.time":"Heure dans la rétrospective","rp.now":"Maintenant","rp.none":"aucun historique","rp.aria":"Rembobiner la journée","rp.hint":"Balayez ou touchez le ciel pour rembobiner la journée d’aujourd’hui","rp.aria24":"Rembobiner","rp.hint24":"Balayez ou touchez le ciel pour rembobiner jusqu’à 24 heures","rp.yest":"hier {t}","rp.ring":"maintenant","td.gen":"Produit","td.self":"autoconsommé","td.use":"Consommé","td.aut":"d’autonomie","td.gb":"{v} sont allés du réseau vers la batterie. Ils comptent comme achat au réseau, pas comme votre production.","cv.title":"Aujourd’hui : soleil (surface), prévision (pointillés), consommation de la maison (ligne)","cv.title24":"Soleil (surface), prévision (pointillés), consommation de la maison (ligne)","cv.pv":"Soleil","cv.fc":"Prévision","cv.home":"Consommation","night":"Nuit","night_rise":"Nuit · lever {t}","of_kwp":"{p} % de {k} kWp","expected":"attendu {p} %","of_fc":"{a} sur ~{b}","own":"{p} % autoproduit","import":"Soutiré","export":"Injection","idle":"au repos","bat.wait":"en attente","bat.chg":"charge {w}","bat.dis":"décharge {w}","bat.full":"pleine {t}","bat.empty":"jusqu’à {t}","co2.title":"CO₂ du réseau","co2.fossil":"{p} fossile","co2.good":"propre","co2.mid":"moyen","co2.bad":"élevé","hint.miss":"Pas encore trouvé : {l}.","hint.many":"Plusieurs trouvés, veuillez choisir : {l}.","hint.how":"Choisissez les capteurs dans le formulaire : sur le tableau de bord « Batterie BYD », avec le crayon en haut à droite, sinon avec « Edit card ». Ou ajoutez les capteurs de puissance au tableau de bord Énergie, la carte les trouvera alors automatiquement (versions récentes de Home Assistant).","hint.pv":"puissance solaire","hint.grid":"puissance du réseau","hint.battery":"puissance de la batterie","hint.soc":"état de charge","err.obj":"{k}: des réglages entre accolades sont attendus ici, p. ex. {k}: { entity: sensor.… }","err.list":"{k}: une liste est attendue ici","ed.found":"Trouvé : {x}","ed.none":"Rien trouvé, veuillez choisir","ed.sec_pv":"Soleil","ed.sec_grid":"Réseau et maison","ed.sec_bat":"Batterie","ed.sec_dev":"Appareils","ed.sec_more":"Météo, CO₂ et apparence","ed.pv":"Puissance de toute l’installation","ed.pv_h":"Nécessaire seulement si rien n’a été trouvé ou si quelque chose n’est pas correct","ed.kwp":"Puissance des panneaux {n}","ed.grid_entity":"Réseau : un capteur","ed.grid_entity_h":"Plus = soutirage, moins = injection","ed.grid_invert":"Réseau : inverser le signe","ed.grid_import":"Réseau : soutirage (deux capteurs)","ed.grid_export":"Réseau : injection (deux capteurs)","ed.home":"Consommation de la maison","ed.home_h":"Si vide : valeur de Fronius ou calculée à partir du soleil, du réseau et de la batterie","ed.akku":"Afficher la batterie","ed.bat_power":"Batterie : un capteur","ed.bat_power_h":"Plus = décharge, moins = charge","ed.bat_invert":"Batterie : inverser le signe","ed.bat_charge":"Batterie : charge (deux capteurs)","ed.bat_discharge":"Batterie : décharge (deux capteurs)","ed.soc":"État de charge","ed.reserve":"Réserve de secours","ed.reserve_h":"Trait dans la batterie","ed.capacity":"Capacité utilisable","ed.capacity_h":"Pour « pleine … » et « jusqu’à … »","ed.auto":"Appareils du tableau de bord Énergie","ed.devices":"Autres appareils (puissance)","ed.name":"Nom","ed.icon":"Icône","ed.steady":"Toujours en marche","ed.steady_h":"Seulement dans la barre en bas, ne se place pas tout seul sous la maison","ed.hidden":"Masquer","ed.ev":"Borne de recharge (puissance)","ed.wetter":"Météo dans le ciel","ed.weather":"Entité météo","ed.co2an":"Afficher le CO₂ du réseau","ed.title":"Titre","ed.sky":"Ciel","ed.day_curve":"Courbe du jour","ed.energy_today":"Barres « ce jour »","ed.fill":"Remplir la hauteur de l’écran","ed.fill_h":"Pour écrans muraux","ed.max_power":"Puissance maximale","ed.max_power_h":"Pour la largeur des lignes, par défaut 10000 W","ed.language":"Langue","ed.lang_auto":"comme Home Assistant","sun_own":"{p} % solaire","sun_home":"{p} % d’énergie solaire dans la maison","td.sun":"énergie solaire","bo.sun":"{p} % soleil","bo.sun_l":"{p} % du soleil","bo.grid":"{p} % réseau","bo.grid_l":"{p} % du réseau","bo.aria":"dont {p} % du réseau","bo.tip":"Batterie : {a} kWh, dont {s} kWh chargés grâce au soleil et {g} kWh depuis le réseau","nt.out":"Prévision","nt.empty":"Batterie vide · réseau","nt.grid":"~{t} · puis réseau","nt.grid_s":"~{t} réseau","nt.full":"pleine ~{t}","nt.rise":"Lever {t} · demain ~{k}","nt.sun":"tient jusqu’au soleil","nt.sun_l":"tient jusqu’au soleil · reste ~{p} %","moon.new":"Nouvelle lune","moon.full":"Pleine lune","moon.q1":"Premier quartier","moon.q3":"Dernier quartier","moon.wax":"croissante {p} %","moon.wane":"décroissante {p} %","err.design":"design: neo2 ou neo3","ed.design":"Affichage","ed.design_h":"Neo3 montre en plus d’où venait l’électricité de la batterie, la nuit l’état de la batterie jusqu’au matin, et les appareils aux pics de consommation ; il rembobine sur 24 heures","ed.neo2":"Neo2","ed.neo3":"Neo3 (nouveau)","ed.sec_neo3":"Nouveautés de Neo3","ed.battery_origin":"Origine de l’électricité de la batterie","ed.battery_origin_h":"Soleil ou réseau. Nécessite les compteurs du soleil, du réseau et de la batterie dans le tableau de bord Énergie et quelques jours d’historique","ed.night_sky":"Ciel nocturne avec prévision de la batterie","ed.night_sky_h":"La lune au lieu du soleil, avec l’état de charge jusqu’au lever du soleil","ed.peak_icons":"Appareils aux pics de consommation","ed.peak_icons_h":"Nécessite des appareils avec capteur de puissance","ed.clear_labels":"Libellés plus discrets","ed.clear_labels_h":"Texte sur fond, noms d’appareils complets"},
  es: {"card.name":"Flujo de energía FV (PV Neo)","card.desc":"Sol, casa, red, batería y aparatos en una sola imagen, con cielo, curva del día y retrospectiva. Encuentra los sensores por sí misma.","n.pv":"Sol","n.home":"Casa","n.battery":"Batería","n.grid":"Red","n.ev":"Wallbox","st.run":"en marcha","st.finished":"terminado","st.ready":"listo","st.off":"apagado","st.delayed":"inicio programado","st.pause":"en pausa","st.action":"acción necesaria","st.error":"error","st.prepare":"preparando","st.slicing":"en preparación","st.init":"iniciando","st.offline":"sin conexión","st.nocar":"sin coche","st.charging":"cargando","st.waitcar":"esperando al coche","st.connected":"coche conectado","st.none":"–","st.unreachable":"no accesible","wx.clear-night":"despejado","wx.cloudy":"nublado","wx.exceptional":"temporal","wx.fog":"niebla","wx.hail":"granizo","wx.lightning":"tormenta","wx.lightning-rainy":"tormenta, lluvia","wx.partlycloudy":"parcialmente nublado","wx.pouring":"lluvia intensa","wx.rainy":"lluvia","wx.snowy":"nieve","wx.snowy-rainy":"aguanieve","wx.sunny":"soleado","wx.windy":"ventoso","wx.windy-variant":"ventoso, nublado","dev.none":"sin configurar","dev.later":"empieza más tarde","dev.door_open":"puerta abierta","dev.door_closed":"puerta cerrada","dev.door_locked":"puerta bloqueada","dev.unload":"vaciar","dev.hint":"Tocar: fijar en el flujo o quitar · mantener pulsado: detalles","na":"no disponible","missing":"falta","till":"hasta {t}","today":"hoy","tomorrow":"mañana","more":"más","planned":"planificado","page":"Página","weather":"El tiempo","close":"Cerrar","flow":"Flujo de energía","rest":"resto de la casa","rp.name":"Retrospectiva","rp.play":"Reproducir","rp.pause":"Pausar","rp.time":"Hora en la retrospectiva","rp.now":"Ahora","rp.none":"sin historial","rp.aria":"Rebobinar el día","rp.hint":"Desliza el dedo por el cielo o tócalo para rebobinar el día de hoy","rp.aria24":"Rebobinar","rp.hint24":"Desliza el dedo por el cielo o tócalo para rebobinar hasta 24 horas","rp.yest":"ayer {t}","rp.ring":"ahora","td.gen":"Producido","td.self":"autoconsumido","td.use":"Consumido","td.aut":"autosuficiente","td.gb":"{v} pasaron de la red a la batería. Cuentan como consumo de red, no como energía propia.","cv.title":"Hoy: sol (área), previsión (línea discontinua), consumo de la casa (línea)","cv.title24":"Sol (área), previsión (línea discontinua), consumo de la casa (línea)","cv.pv":"Sol","cv.fc":"Previsión","cv.home":"Consumo","night":"Noche","night_rise":"Noche · amanece {t}","of_kwp":"{p} % de {k} kWp","expected":"esperado {p} %","of_fc":"{a} de ~{b}","own":"{p} % autogenerado","import":"Compra","export":"Inyección","idle":"en reposo","bat.wait":"en espera","bat.chg":"cargando {w}","bat.dis":"descargando {w}","bat.full":"llena {t}","bat.empty":"dura hasta {t}","co2.title":"CO₂ en la red","co2.fossil":"{p} fósil","co2.good":"limpio","co2.mid":"medio","co2.bad":"alto","hint.miss":"Aún sin encontrar: {l}.","hint.many":"Se han encontrado varios sensores; elige el correcto para: {l}.","hint.how":"Elige los sensores en el formulario: en el panel de control «Batería BYD», con el lápiz de arriba a la derecha; en los demás, con «Editar tarjeta». O añade los sensores de potencia en el panel de energía y la tarjeta los encontrará por sí misma (versiones más recientes de Home Assistant).","hint.pv":"potencia solar","hint.grid":"potencia de red","hint.battery":"potencia de la batería","hint.soc":"estado de carga","err.obj":"{k}: aquí deben ir ajustes entre llaves, por ejemplo {k}: { entity: sensor.… }","err.list":"{k}: aquí debe ir una lista","ed.found":"Encontrado: {x}","ed.none":"No se ha encontrado nada, selecciónalo a mano","ed.sec_pv":"Sol","ed.sec_grid":"Red y casa","ed.sec_bat":"Batería","ed.sec_dev":"Aparatos","ed.sec_more":"El tiempo, CO₂ y aspecto","ed.pv":"Potencia de toda la instalación","ed.pv_h":"Solo es necesario si no se ha encontrado nada o algo no es correcto","ed.kwp":"Potencia de los paneles: {n}","ed.grid_entity":"Red: un sensor","ed.grid_entity_h":"Positivo = compra a la red, negativo = inyección","ed.grid_invert":"Red: invertir el signo","ed.grid_import":"Red: compra (dos sensores)","ed.grid_export":"Red: inyección (dos sensores)","ed.home":"Consumo de la casa","ed.home_h":"Si se deja vacío: de Fronius o calculado a partir de sol, red y batería","ed.akku":"Mostrar la batería","ed.bat_power":"Batería: un sensor","ed.bat_power_h":"Positivo = descargar, negativo = cargar","ed.bat_invert":"Batería: invertir el signo","ed.bat_charge":"Batería: carga (dos sensores)","ed.bat_discharge":"Batería: descarga (dos sensores)","ed.soc":"Estado de carga","ed.reserve":"Reserva de emergencia","ed.reserve_h":"Línea en la batería","ed.capacity":"Capacidad útil","ed.capacity_h":"Para «llena …» y «dura hasta …»","ed.auto":"Aparatos del panel de energía","ed.devices":"Más aparatos (potencia)","ed.name":"Nombre","ed.icon":"Icono","ed.steady":"Siempre en marcha","ed.steady_h":"Solo abajo, en la barra; no se coloca automáticamente debajo de la casa","ed.hidden":"Ocultar","ed.ev":"Wallbox (potencia)","ed.wetter":"El tiempo en el cielo","ed.weather":"Entidad meteorológica","ed.co2an":"Mostrar el CO₂ en la red","ed.title":"Título","ed.sky":"Cielo","ed.day_curve":"Curva del día","ed.energy_today":"Barras «hoy»","ed.fill":"Ocupar toda la altura de la pantalla","ed.fill_h":"Para pantallas de pared","ed.max_power":"Potencia máxima","ed.max_power_h":"Para el grosor de las líneas, por defecto 10000 W","ed.language":"Idioma","ed.lang_auto":"igual que Home Assistant","sun_own":"{p} % energía solar","sun_home":"{p} % de energía solar en casa","td.sun":"energía solar","bo.sun":"{p} % sol","bo.sun_l":"{p} % del sol","bo.grid":"{p} % red","bo.grid_l":"{p} % de la red","bo.aria":"{p} % procede de la red","bo.tip":"Batería: {a} kWh, de ellos {s} kWh cargados del sol y {g} kWh de la red","nt.out":"Previsión","nt.empty":"Batería vacía · red","nt.grid":"~{t} · desde aquí, red","nt.grid_s":"~{t} red","nt.full":"llena ~{t}","nt.rise":"Amanece {t} · mañana ~{k}","nt.sun":"dura hasta el amanecer","nt.sun_l":"dura hasta el amanecer · luego ~{p} %","moon.new":"Luna nueva","moon.full":"Luna llena","moon.q1":"Cuarto creciente","moon.q3":"Cuarto menguante","moon.wax":"creciente {p} %","moon.wane":"menguante {p} %","err.design":"design: neo2 o neo3","ed.design":"Vista","ed.design_h":"Neo3 también muestra de dónde procede la energía de la batería, por la noche el estado de la batería hasta la mañana y los aparatos en los picos de consumo, y permite rebobinar 24 horas","ed.neo2":"Neo2","ed.neo3":"Neo3 (nuevo)","ed.sec_neo3":"Novedades de Neo3","ed.battery_origin":"Origen de la energía de la batería","ed.battery_origin_h":"Sol o red. Necesita los contadores de sol, red y batería en el panel de energía y unos días de historial","ed.night_sky":"Cielo nocturno con previsión de la batería","ed.night_sky_h":"Luna en lugar de sol, además del estado de carga hasta el amanecer","ed.peak_icons":"Aparatos en los picos de consumo","ed.peak_icons_h":"Necesita aparatos con sensor de potencia","ed.clear_labels":"Etiquetas más sobrias","ed.clear_labels_h":"Texto con fondo, nombres completos de los aparatos"},
  pt: {"card.name":"Fluxo de energia FV (PV Neo)","card.desc":"Sol, casa, rede, bateria e aparelhos numa só imagem, com céu, curva do dia e retrospetiva. Encontra os sensores sozinho.","n.pv":"Sol","n.home":"Casa","n.battery":"Bateria","n.grid":"Rede","n.ev":"Wallbox","st.run":"em curso","st.finished":"terminou","st.ready":"pronto","st.off":"desligado","st.delayed":"início programado","st.pause":"em pausa","st.action":"requer atenção","st.error":"erro","st.prepare":"a preparar","st.slicing":"em preparação","st.init":"a iniciar","st.offline":"sem ligação","st.nocar":"sem carro","st.charging":"a carregar","st.waitcar":"à espera do carro","st.connected":"carro conectado","st.none":"–","st.unreachable":"inacessível","wx.clear-night":"céu limpo","wx.cloudy":"nublado","wx.exceptional":"tempo severo","wx.fog":"nevoeiro","wx.hail":"granizo","wx.lightning":"trovoada","wx.lightning-rainy":"trovoada com chuva","wx.partlycloudy":"parcialmente nublado","wx.pouring":"chuva forte","wx.rainy":"chuva","wx.snowy":"neve","wx.snowy-rainy":"chuva com neve","wx.sunny":"soalheiro","wx.windy":"ventoso","wx.windy-variant":"ventoso, nublado","dev.none":"não configurado","dev.later":"começa mais tarde","dev.door_open":"porta aberta","dev.door_closed":"porta fechada","dev.door_locked":"porta trancada","dev.unload":"esvaziar","dev.hint":"Toque: fixar no fluxo ou soltar · toque longo: detalhes","na":"indisponível","missing":"em falta","till":"até {t}","today":"hoje","tomorrow":"amanhã","more":"mais","planned":"planeada","page":"Página","weather":"Meteorologia","close":"Fechar","flow":"Fluxo de energia","rest":"resto da casa","rp.name":"Retrospetiva","rp.play":"Reproduzir","rp.pause":"Pausar","rp.time":"Hora na retrospetiva","rp.now":"Agora","rp.none":"sem histórico","rp.aria":"Retroceder no dia","rp.hint":"Deslize ou toque no céu: retroceder no dia de hoje","rp.aria24":"Retroceder","rp.hint24":"Deslize ou toque no céu: retroceder até 24 horas","rp.yest":"ontem {t}","rp.ring":"agora","td.gen":"Produzido","td.self":"autoconsumida","td.use":"Consumido","td.aut":"autossuficiência","td.gb":"{v} foram da rede para a bateria. Contam como consumo da rede, não como energia própria.","cv.title":"Hoje: sol (área), previsão (tracejado), consumo da casa (linha)","cv.title24":"Sol (área), previsão (tracejado), consumo da casa (linha)","cv.pv":"Sol","cv.fc":"Previsão","cv.home":"Consumo","night":"Noite","night_rise":"Noite · sol às {t}","of_kwp":"{p} % de {k} kWp","expected":"esperado {p} %","of_fc":"{a} de ~{b}","own":"{p} % autogerada","import":"Da rede","export":"Injeção","idle":"em repouso","bat.wait":"em espera","bat.chg":"carrega {w}","bat.dis":"descarrega {w}","bat.full":"cheia {t}","bat.empty":"dura até {t}","co2.title":"CO₂ na rede","co2.fossil":"{p} fóssil","co2.good":"baixo","co2.mid":"médio","co2.bad":"alto","hint.miss":"Ainda não encontrado: {l}.","hint.many":"Foram encontrados vários, por favor selecione: {l}.","hint.how":"Selecione os sensores no formulário: no painel «Bateria BYD», com o lápis em cima à direita; noutros casos, com «Editar cartão». Ou adicione os sensores de potência no painel Energia e o cartão encontra-os sozinho (versões mais recentes do Home Assistant).","hint.pv":"potência solar","hint.grid":"potência na rede","hint.battery":"potência da bateria","hint.soc":"estado de carga","err.obj":"{k}: aqui devem estar definições entre chavetas, por exemplo {k}: { entity: sensor.… }","err.list":"{k}: aqui deve estar uma lista","ed.found":"Encontrado: {x}","ed.none":"Nada encontrado, por favor selecione","ed.sec_pv":"Sol","ed.sec_grid":"Rede e casa","ed.sec_bat":"Bateria","ed.sec_dev":"Aparelhos","ed.sec_more":"Meteorologia, CO₂ e aspeto","ed.pv":"Potência de toda a instalação","ed.pv_h":"Só é necessário se nada foi encontrado ou se algo não está certo","ed.kwp":"Potência dos painéis {n}","ed.grid_entity":"Rede: um sensor","ed.grid_entity_h":"Mais = importação, menos = injeção","ed.grid_invert":"Rede: inverter o sinal","ed.grid_import":"Rede: importação (dois sensores)","ed.grid_export":"Rede: injeção (dois sensores)","ed.home":"Consumo da casa","ed.home_h":"Se vazio: da Fronius ou calculado a partir do sol, da rede e da bateria","ed.akku":"Mostrar a bateria","ed.bat_power":"Bateria: um sensor","ed.bat_power_h":"Mais = descarga, menos = carga","ed.bat_invert":"Bateria: inverter o sinal","ed.bat_charge":"Bateria: carga (dois sensores)","ed.bat_discharge":"Bateria: descarga (dois sensores)","ed.soc":"Estado de carga","ed.reserve":"Reserva de emergência","ed.reserve_h":"Traço na bateria","ed.capacity":"Capacidade utilizável","ed.capacity_h":"Para «cheia …» e «dura até …»","ed.auto":"Aparelhos do painel Energia","ed.devices":"Outros aparelhos (potência)","ed.name":"Nome","ed.icon":"Ícone","ed.steady":"Sempre ligado","ed.steady_h":"Só na barra em baixo, não aparece automaticamente por baixo da casa","ed.hidden":"Ocultar","ed.ev":"Wallbox (potência)","ed.wetter":"Meteorologia no céu","ed.weather":"Entidade de meteorologia","ed.co2an":"Mostrar o CO₂ na rede","ed.title":"Título","ed.sky":"Céu","ed.day_curve":"Curva do dia","ed.energy_today":"Barras «hoje»","ed.fill":"Preencher a altura do ecrã","ed.fill_h":"Para ecrãs de parede","ed.max_power":"Potência máxima","ed.max_power_h":"Para a largura das linhas, predefinição 10000 W","ed.language":"Idioma","ed.lang_auto":"como o Home Assistant","sun_own":"{p} % energia solar","sun_home":"{p} % de energia solar na casa","td.sun":"energia solar","bo.sun":"{p} % sol","bo.sun_l":"{p} % do sol","bo.grid":"{p} % rede","bo.grid_l":"{p} % da rede","bo.aria":"dos quais {p} % da rede","bo.tip":"Bateria: {a} kWh, dos quais {s} kWh carregados do sol e {g} kWh da rede","nt.out":"Previsão","nt.empty":"Bateria vazia · rede","nt.grid":"~{t} · depois rede","nt.grid_s":"~{t} rede","nt.full":"cheia ~{t}","nt.rise":"Sol às {t} · amanhã ~{k}","nt.sun":"dura até haver sol","nt.sun_l":"dura até haver sol · depois ~{p} %","moon.new":"Lua nova","moon.full":"Lua cheia","moon.q1":"Quarto crescente","moon.q3":"Quarto minguante","moon.wax":"crescente {p} %","moon.wane":"minguante {p} %","err.design":"design: neo2 ou neo3","ed.design":"Vista","ed.design_h":"O Neo3 mostra também de onde veio a energia da bateria, à noite a previsão da bateria até de manhã e os aparelhos nos picos de consumo, e retrocede 24 horas","ed.neo2":"Neo2","ed.neo3":"Neo3 (novo)","ed.sec_neo3":"Novidades do Neo3","ed.battery_origin":"Origem da energia da bateria","ed.battery_origin_h":"Sol ou rede. Requer os contadores do sol, da rede e da bateria no painel Energia e alguns dias de histórico","ed.night_sky":"Céu noturno com previsão da bateria","ed.night_sky_h":"Lua em vez do sol, e o estado de carga até ao nascer do sol","ed.peak_icons":"Aparelhos nos picos de consumo","ed.peak_icons_h":"Requer aparelhos com sensor de potência","ed.clear_labels":"Legendas mais discretas","ed.clear_labels_h":"Texto com fundo, nomes completos dos aparelhos"},
  cs: {"card.name":"Tok energie FV (PV Neo)","card.desc":"Slunce, dům, síť, baterie a spotřebiče na jednom obrázku, s oblohou, denní křivkou a ohlédnutím. Senzory si najde sama.","n.pv":"Slunce","n.home":"Dům","n.battery":"Baterie","n.grid":"Síť","n.ev":"Wallbox","st.run":"běží","st.finished":"hotovo","st.ready":"připraveno","st.off":"vypnuto","st.delayed":"čas spuštění nastaven","st.pause":"pozastaveno","st.action":"nutný zásah","st.error":"chyba","st.prepare":"připravuje se","st.slicing":"probíhá příprava","st.init":"spouští se","st.offline":"offline","st.nocar":"žádné auto","st.charging":"nabíjí","st.waitcar":"čeká na auto","st.connected":"auto připojeno","st.none":"–","st.unreachable":"nedosažitelné","wx.clear-night":"jasno","wx.cloudy":"zataženo","wx.exceptional":"nebezpečné počasí","wx.fog":"mlha","wx.hail":"krupobití","wx.lightning":"bouřka","wx.lightning-rainy":"bouřka, déšť","wx.partlycloudy":"polojasno","wx.pouring":"silný déšť","wx.rainy":"déšť","wx.snowy":"sníh","wx.snowy-rainy":"déšť se sněhem","wx.sunny":"slunečno","wx.windy":"větrno","wx.windy-variant":"větrno, zataženo","dev.none":"nenastaveno","dev.later":"spustí se později","dev.door_open":"dveře otevřené","dev.door_closed":"dveře zavřené","dev.door_locked":"dveře zamčené","dev.unload":"vyprázdnit","dev.hint":"Klepnutí: připnout k toku nebo odepnout · dlouhý stisk: podrobnosti","na":"nedostupné","missing":"chybí","till":"do {t}","today":"dnes","tomorrow":"zítra","more":"další","planned":"plánováno","page":"Stránka","weather":"Počasí","close":"Zavřít","flow":"Tok energie","rest":"zbytek domu","rp.name":"Ohlédnutí","rp.play":"Přehrát","rp.pause":"Pozastavit","rp.time":"Čas v ohlédnutí","rp.now":"Teď","rp.none":"bez historie","rp.aria":"Přetočit den zpět","rp.hint":"Přejetím po obloze nebo klepnutím na ni přetočíte dnešní den zpět","rp.aria24":"Přetočit zpět","rp.hint24":"Přejetím po obloze nebo klepnutím na ni přetočíte až o 24 hodin zpět","rp.yest":"včera {t}","rp.ring":"teď","td.gen":"Vyrobeno","td.self":"využito doma","td.use":"Spotřebováno","td.aut":"soběstačnost","td.gb":"{v} šlo ze sítě do baterie. Počítá se jako odběr ze sítě, ne jako vlastní elektřina.","cv.title":"Dnes: slunce (plocha), předpověď (čárkovaně), spotřeba domu (čára)","cv.title24":"Slunce (plocha), předpověď (čárkovaně), spotřeba domu (čára)","cv.pv":"Slunce","cv.fc":"Předpověď","cv.home":"Spotřeba","night":"Noc","night_rise":"Noc · východ slunce {t}","of_kwp":"{p} % z {k} kWp","expected":"očekáváno {p} %","of_fc":"{a} z ~{b}","own":"soběstačnost {p} %","import":"Odběr","export":"Dodávka","idle":"v klidu","bat.wait":"čeká","bat.chg":"nabíjí {w}","bat.dis":"vybíjí {w}","bat.full":"plná {t}","bat.empty":"vydrží do {t}","co2.title":"CO₂ v síti","co2.fossil":"{p} fosilní","co2.good":"nízké","co2.mid":"střední","co2.bad":"vysoké","hint.miss":"Zatím nenalezeno: {l}.","hint.many":"Nalezeno více možností, vyberte prosím: {l}.","hint.how":"Vyberte senzory ve formuláři: v ovládacím panelu „Baterie BYD“ klepněte vpravo nahoře na tužku, jinde zvolte „Upravit kartu“. Nebo zadejte senzory výkonu v ovládacím panelu Energie, karta je pak najde sama (novější verze Home Assistantu).","hint.pv":"solární výkon","hint.grid":"výkon sítě","hint.battery":"výkon baterie","hint.soc":"stav nabití","err.obj":"{k}: sem patří nastavení ve složených závorkách, např. {k}: { entity: sensor.… }","err.list":"{k}: sem patří seznam","ed.found":"Nalezeno: {x}","ed.none":"Nic nenalezeno, vyberte prosím","ed.sec_pv":"Slunce","ed.sec_grid":"Síť a dům","ed.sec_bat":"Baterie","ed.sec_dev":"Spotřebiče","ed.sec_more":"Počasí, CO₂ a vzhled","ed.pv":"Výkon celé elektrárny","ed.pv_h":"Nutné jen tehdy, když se nic nenašlo nebo něco nesouhlasí","ed.kwp":"Výkon panelů: {n}","ed.grid_entity":"Síť: jeden senzor","ed.grid_entity_h":"Plus = odběr, minus = dodávka","ed.grid_invert":"Síť: obrátit znaménko","ed.grid_import":"Síť: odběr (dva senzory)","ed.grid_export":"Síť: dodávka (dva senzory)","ed.home":"Spotřeba domu","ed.home_h":"Není-li vyplněno: ze střídače Fronius, nebo výpočet ze slunce, sítě a baterie","ed.akku":"Zobrazit baterii","ed.bat_power":"Baterie: jeden senzor","ed.bat_power_h":"Plus = vybíjení, minus = nabíjení","ed.bat_invert":"Baterie: obrátit znaménko","ed.bat_charge":"Baterie: nabíjení (dva senzory)","ed.bat_discharge":"Baterie: vybíjení (dva senzory)","ed.soc":"Stav nabití","ed.reserve":"Záložní rezerva","ed.reserve_h":"Čára v baterii","ed.capacity":"Využitelná kapacita","ed.capacity_h":"Pro „plná …“ a „vydrží do …“","ed.auto":"Spotřebiče z ovládacího panelu Energie","ed.devices":"Další spotřebiče (výkon)","ed.name":"Název","ed.icon":"Ikona","ed.steady":"Stále v provozu","ed.steady_h":"Jen dole v liště, sám se pod dům nezavěsí","ed.hidden":"Skrýt","ed.ev":"Wallbox (výkon)","ed.wetter":"Počasí na obloze","ed.weather":"Entita počasí","ed.co2an":"Zobrazit CO₂ v síti","ed.title":"Název","ed.sky":"Obloha","ed.day_curve":"Denní křivka","ed.energy_today":"Sloupce „dnes“","ed.fill":"Vyplnit výšku obrazovky","ed.fill_h":"Pro nástěnné displeje","ed.max_power":"Nejvyšší výkon","ed.max_power_h":"Pro šířku čar, výchozí 10000 W","ed.language":"Jazyk","ed.lang_auto":"podle Home Assistantu","sun_own":"{p} % ze slunce","sun_home":"{p} % elektřiny v domě ze slunce","td.sun":"solární elektřina","bo.sun":"{p} % slunce","bo.sun_l":"{p} % ze slunce","bo.grid":"{p} % síť","bo.grid_l":"{p} % ze sítě","bo.aria":"{p} % z toho ze sítě","bo.tip":"Baterie: {a} kWh, z toho {s} kWh nabito ze slunce a {g} kWh ze sítě","nt.out":"Výhled","nt.empty":"Baterie prázdná · síť","nt.grid":"~{t} · odtud síť","nt.grid_s":"~{t} síť","nt.full":"plná ~{t}","nt.rise":"Východ slunce {t} · zítra ~{k}","nt.sun":"vydrží do východu slunce","nt.sun_l":"vydrží do východu slunce · pak ~{p} %","moon.new":"Nov","moon.full":"Úplněk","moon.q1":"První čtvrť","moon.q3":"Poslední čtvrť","moon.wax":"dorůstající {p} %","moon.wane":"ubývající {p} %","err.design":"design: neo2 nebo neo3","ed.design":"Zobrazení","ed.design_h":"Neo3 navíc ukazuje, odkud pochází elektřina z baterie, v noci baterii až do rána a spotřebiče u špiček spotřeby, a umí přetočit 24 hodin zpět","ed.neo2":"Neo2","ed.neo3":"Neo3 (nové)","ed.sec_neo3":"Novinky v Neo3","ed.battery_origin":"Původ elektřiny z baterie","ed.battery_origin_h":"Slunce, nebo síť. Vyžaduje měřiče slunce, sítě a baterie v ovládacím panelu Energie a několik dní historie","ed.night_sky":"Noční obloha s výhledem pro baterii","ed.night_sky_h":"Měsíc místo slunce, k tomu stav nabití až do východu slunce","ed.peak_icons":"Spotřebiče u špiček spotřeby","ed.peak_icons_h":"Vyžaduje spotřebiče se senzorem výkonu","ed.clear_labels":"Klidnější popisky","ed.clear_labels_h":"Písmo s pozadím, celé názvy spotřebičů"},
  pl: {"card.name":"Przepływ energii PV (PV Neo)","card.desc":"Słońce, dom, sieć, bateria i urządzenia na jednym obrazie, z niebem, wykresem dnia i powtórką. Karta sama znajduje czujniki.","n.pv":"Słońce","n.home":"Dom","n.battery":"Bateria","n.grid":"Sieć","n.ev":"Wallbox","st.run":"działa","st.finished":"zakończone","st.ready":"gotowe","st.off":"wyłączone","st.delayed":"ustawiono godzinę startu","st.pause":"pauza","st.action":"potrzebna interwencja","st.error":"błąd","st.prepare":"przygotowuje się","st.slicing":"w przygotowaniu","st.init":"uruchamia się","st.offline":"offline","st.nocar":"brak auta","st.charging":"ładuje","st.waitcar":"czeka na auto","st.connected":"auto podłączone","st.none":"–","st.unreachable":"brak połączenia","wx.clear-night":"bezchmurnie","wx.cloudy":"pochmurno","wx.exceptional":"groźna pogoda","wx.fog":"mgła","wx.hail":"grad","wx.lightning":"burza","wx.lightning-rainy":"burza, deszcz","wx.partlycloudy":"częściowe zachmurzenie","wx.pouring":"ulewa","wx.rainy":"deszcz","wx.snowy":"śnieg","wx.snowy-rainy":"deszcz ze śniegiem","wx.sunny":"słonecznie","wx.windy":"wietrznie","wx.windy-variant":"wietrznie, pochmurno","dev.none":"nie skonfigurowano","dev.later":"start później","dev.door_open":"drzwi otwarte","dev.door_closed":"drzwi zamknięte","dev.door_locked":"drzwi zablokowane","dev.unload":"do opróżnienia","dev.hint":"Dotknij: przypnij do przepływu lub odepnij · przytrzymaj: szczegóły","na":"niedostępne","missing":"brak","till":"do {t}","today":"dziś","tomorrow":"jutro","more":"więcej","planned":"w planach","page":"Strona","weather":"Pogoda","close":"Zamknij","flow":"Przepływ energii","rest":"reszta domu","rp.name":"Powtórka","rp.play":"Odtwórz","rp.pause":"Wstrzymaj","rp.time":"Godzina w powtórce","rp.now":"Teraz","rp.none":"brak historii","rp.aria":"Przewiń dzień wstecz","rp.hint":"Przesuń palcem po niebie lub dotknij go, aby przewinąć dzisiejszy dzień wstecz","rp.aria24":"Przewiń wstecz","rp.hint24":"Przesuń palcem po niebie lub dotknij go, aby przewinąć maksymalnie o 24 godziny wstecz","rp.yest":"wczoraj {t}","rp.ring":"teraz","td.gen":"Wyprodukowano","td.self":"zużyte w domu","td.use":"Zużyto","td.aut":"własnego prądu","td.gb":"{v} trafiło z sieci do baterii. Liczy się to jako pobór z sieci, a nie jako własna energia.","cv.title":"Dziś: słońce (obszar), prognoza (linia przerywana), zużycie domu (linia)","cv.title24":"Słońce (obszar), prognoza (linia przerywana), zużycie domu (linia)","cv.pv":"Słońce","cv.fc":"Prognoza","cv.home":"Zużycie","night":"Noc","night_rise":"Noc · wschód {t}","of_kwp":"{p} % z {k} kWp","expected":"oczekiwane {p} %","of_fc":"{a} z ~{b}","own":"Własny prąd: {p} %","import":"Pobór","export":"Oddawanie","idle":"bez przepływu","bat.wait":"czeka","bat.chg":"ładuje {w}","bat.dis":"rozładowuje {w}","bat.full":"pełna {t}","bat.empty":"starczy do {t}","co2.title":"CO₂ w sieci","co2.fossil":"{p} z paliw kopalnych","co2.good":"czysto","co2.mid":"średnio","co2.bad":"dużo","hint.miss":"Jeszcze nie znaleziono: {l}.","hint.many":"Znaleziono więcej niż jeden czujnik, wybierz: {l}.","hint.how":"Wybierz czujniki w formularzu: w panelu „Bateria BYD” dotknij ołówka w prawym górnym rogu, w innych panelach wybierz „Edytuj kartę”. Możesz też wpisać czujniki mocy w panelu Energia, wtedy karta sama je znajdzie (nowsze wersje Home Assistant).","hint.pv":"moc słońca","hint.grid":"moc sieci","hint.battery":"moc baterii","hint.soc":"stan naładowania","err.obj":"{k}: tu należy podać ustawienia w nawiasach klamrowych, np. {k}: { entity: sensor.… }","err.list":"{k}: tu należy podać listę","ed.found":"Znaleziono: {x}","ed.none":"Nic nie znaleziono, wybierz","ed.sec_pv":"Słońce","ed.sec_grid":"Sieć i dom","ed.sec_bat":"Bateria","ed.sec_dev":"Urządzenia","ed.sec_more":"Pogoda, CO₂ i wygląd","ed.pv":"Moc całej instalacji","ed.pv_h":"Potrzebne tylko wtedy, gdy nic nie znaleziono lub coś się nie zgadza","ed.kwp":"Moc paneli: {n}","ed.grid_entity":"Sieć: jeden czujnik","ed.grid_entity_h":"Plus = pobór, minus = oddawanie","ed.grid_invert":"Sieć: odwróć znak","ed.grid_import":"Sieć: pobór (dwa czujniki)","ed.grid_export":"Sieć: oddawanie (dwa czujniki)","ed.home":"Zużycie domu","ed.home_h":"Jeśli puste: z falownika Fronius albo obliczone ze słońca, sieci i baterii","ed.akku":"Pokaż baterię","ed.bat_power":"Bateria: jeden czujnik","ed.bat_power_h":"Plus = rozładowanie, minus = ładowanie","ed.bat_invert":"Bateria: odwróć znak","ed.bat_charge":"Bateria: ładowanie (dwa czujniki)","ed.bat_discharge":"Bateria: rozładowanie (dwa czujniki)","ed.soc":"Stan naładowania","ed.reserve":"Rezerwa awaryjna","ed.reserve_h":"Kreska w baterii","ed.capacity":"Pojemność użytkowa","ed.capacity_h":"Do wskazań „pełna …” i „starczy do …”","ed.auto":"Urządzenia z panelu Energia","ed.devices":"Dodatkowe urządzenia (moc)","ed.name":"Nazwa","ed.icon":"Ikona","ed.steady":"Stale włączone","ed.steady_h":"Tylko w pasku na dole, nie podpina się samo pod dom","ed.hidden":"Ukryj","ed.ev":"Wallbox (moc)","ed.wetter":"Pogoda na niebie","ed.weather":"Encja pogody","ed.co2an":"Pokaż CO₂ w sieci","ed.title":"Tytuł","ed.sky":"Niebo","ed.day_curve":"Wykres dnia","ed.energy_today":"Słupki „dziś”","ed.fill":"Wypełnij wysokość ekranu","ed.fill_h":"Do ekranów ściennych","ed.max_power":"Największa moc","ed.max_power_h":"Określa szerokość linii, domyślnie 10000 W","ed.language":"Język","ed.lang_auto":"jak w Home Assistant","sun_own":"{p} % ze słońca","sun_home":"{p} % energii w domu ze słońca","td.sun":"ze słońca","bo.sun":"słońce {p} %","bo.sun_l":"{p} % ze słońca","bo.grid":"sieć {p} %","bo.grid_l":"{p} % z sieci","bo.aria":"z tego {p} % z sieci","bo.tip":"Bateria: {a} kWh, z tego {s} kWh naładowano ze słońca, a {g} kWh z sieci","nt.out":"Prognoza","nt.empty":"Bateria pusta · sieć","nt.grid":"~{t} · odtąd sieć","nt.grid_s":"~{t} sieć","nt.full":"pełna ~{t}","nt.rise":"Wschód {t} · jutro ~{k}","nt.sun":"starczy do wschodu","nt.sun_l":"starczy do wschodu · wtedy ~{p} %","moon.new":"Nów","moon.full":"Pełnia","moon.q1":"Pierwsza kwadra","moon.q3":"Ostatnia kwadra","moon.wax":"przybywający {p} %","moon.wane":"ubywający {p} %","err.design":"design: neo2 lub neo3","ed.design":"Widok","ed.design_h":"Neo3 pokazuje dodatkowo, skąd pochodzi prąd w baterii, nocą stan baterii do rana oraz urządzenia przy szczytach zużycia; pozwala też przewinąć 24 godziny wstecz","ed.neo2":"Neo2","ed.neo3":"Neo3 (nowy)","ed.sec_neo3":"Nowości w Neo3","ed.battery_origin":"Pochodzenie energii w baterii","ed.battery_origin_h":"Słońce czy sieć. Wymaga liczników słońca, sieci i baterii w panelu Energia oraz historii z kilku dni","ed.night_sky":"Nocne niebo z prognozą baterii","ed.night_sky_h":"Księżyc zamiast słońca, do tego stan naładowania do wschodu słońca","ed.peak_icons":"Urządzenia przy szczytach zużycia","ed.peak_icons_h":"Wymaga urządzeń z czujnikiem mocy","ed.clear_labels":"Spokojniejsze opisy","ed.clear_labels_h":"Tekst na tle, pełne nazwy urządzeń"},
  sl: {"card.name":"Pretok energije FE (PV Neo)","card.desc":"Sonce, hiša, omrežje, baterija in naprave na eni sliki, z nebom, dnevno krivuljo in pogledom nazaj. Senzorje najde sama.","n.pv":"Sonce","n.home":"Hiša","n.battery":"Baterija","n.grid":"Omrežje","n.ev":"Polnilnica","st.run":"teče","st.finished":"končano","st.ready":"pripravljeno","st.off":"izklopljeno","st.delayed":"čas začetka nastavljen","st.pause":"premor","st.action":"potreben je poseg","st.error":"napaka","st.prepare":"se pripravlja","st.slicing":"v pripravi","st.init":"se zaganja","st.offline":"brez povezave","st.nocar":"ni avta","st.charging":"polni","st.waitcar":"čaka na avto","st.connected":"avto priklopljen","st.none":"–","st.unreachable":"ni dosegljivo","wx.clear-night":"jasno","wx.cloudy":"oblačno","wx.exceptional":"neurje","wx.fog":"megla","wx.hail":"toča","wx.lightning":"nevihta","wx.lightning-rainy":"nevihta, dež","wx.partlycloudy":"delno oblačno","wx.pouring":"močan dež","wx.rainy":"dež","wx.snowy":"sneg","wx.snowy-rainy":"dež s snegom","wx.sunny":"sončno","wx.windy":"vetrovno","wx.windy-variant":"vetrovno, oblačno","dev.none":"ni dodano","dev.later":"začne pozneje","dev.door_open":"vrata odprta","dev.door_closed":"vrata zaprta","dev.door_locked":"vrata zaklenjena","dev.unload":"izprazni","dev.hint":"Dotik: pripni v pretok ali odpni · dolg pritisk: podrobnosti","na":"ni na voljo","missing":"manjka","till":"do {t}","today":"danes","tomorrow":"jutri","more":"dodatno","planned":"načrtovano","page":"Stran","weather":"Vreme","close":"Zapri","flow":"Pretok energije","rest":"ostalo v hiši","rp.name":"Pogled nazaj","rp.play":"Predvajaj","rp.pause":"Začasno ustavi","rp.time":"Ura v pogledu nazaj","rp.now":"Zdaj","rp.none":"ni zgodovine","rp.aria":"Previj dan nazaj","rp.hint":"Podrsajte ali tapnite po nebu, da previjete današnji dan nazaj","rp.aria24":"Previj nazaj","rp.hint24":"Podrsajte ali tapnite po nebu, da previjete do 24 ur nazaj","rp.yest":"včeraj {t}","rp.ring":"zdaj","td.gen":"Proizvedeno","td.self":"porabljeno doma","td.use":"Porabljeno","td.aut":"samooskrba","td.gb":"{v} je šlo iz omrežja v baterijo. To šteje kot odjem iz omrežja, ne kot lastna elektrika.","cv.title":"Danes: sonce (površina), napoved (črtkano), poraba hiše (črta)","cv.title24":"Sonce (površina), napoved (črtkano), poraba hiše (črta)","cv.pv":"Sonce","cv.fc":"Napoved","cv.home":"Poraba","night":"Noč","night_rise":"Noč · vzhod {t}","of_kwp":"{p} % od {k} kWp","expected":"pričakovano {p} %","of_fc":"{a} od ~{b}","own":"{p} % samooskrbe","import":"Odjem","export":"Oddaja","idle":"miruje","bat.wait":"čaka","bat.chg":"polni {w}","bat.dis":"prazni {w}","bat.full":"polna {t}","bat.empty":"zadošča do {t}","co2.title":"CO₂ v omrežju","co2.fossil":"{p} fosilno","co2.good":"čisto","co2.mid":"srednje","co2.bad":"visoko","hint.miss":"Še ni najdeno: {l}.","hint.many":"Najdenih je več možnosti, izberite: {l}.","hint.how":"Izberite senzorje v obrazcu: na nadzorni plošči „Baterija BYD“ tapnite svinčnik zgoraj desno, sicer „Edit card“. Ali pa vpišite senzorje moči na nadzorni plošči Energija, potem jih kartica najde sama (novejše različice Home Assistanta).","hint.pv":"moč sonca","hint.grid":"moč omrežja","hint.battery":"moč baterije","hint.soc":"stanje napolnjenosti","err.obj":"{k}: sem spadajo nastavitve v zavitih oklepajih, npr. {k}: { entity: sensor.… }","err.list":"{k}: sem spada seznam","ed.found":"Najdeno: {x}","ed.none":"Nič ni najdeno, izberite","ed.sec_pv":"Sonce","ed.sec_grid":"Omrežje in hiša","ed.sec_bat":"Baterija","ed.sec_dev":"Naprave","ed.sec_more":"Vreme, CO₂ in videz","ed.pv":"Moč celotne sončne elektrarne","ed.pv_h":"Potrebno samo, če ni bilo nič najdeno ali če kaj ni prav","ed.kwp":"Moč panelov {n}","ed.grid_entity":"Omrežje: en senzor","ed.grid_entity_h":"Plus = odjem, minus = oddaja","ed.grid_invert":"Omrežje: obrni predznak","ed.grid_import":"Omrežje: odjem (dva senzorja)","ed.grid_export":"Omrežje: oddaja (dva senzorja)","ed.home":"Poraba hiše","ed.home_h":"Brez vnosa: iz razsmernika Fronius ali izračunano iz sonca, omrežja in baterije","ed.akku":"Prikaži baterijo","ed.bat_power":"Baterija: en senzor","ed.bat_power_h":"Plus = praznjenje, minus = polnjenje","ed.bat_invert":"Baterija: obrni predznak","ed.bat_charge":"Baterija: polnjenje (dva senzorja)","ed.bat_discharge":"Baterija: praznjenje (dva senzorja)","ed.soc":"Stanje napolnjenosti","ed.reserve":"Rezerva za izpad","ed.reserve_h":"Črta v bateriji","ed.capacity":"Uporabna zmogljivost","ed.capacity_h":"Za „polna …“ in „zadošča do …“","ed.auto":"Naprave z nadzorne plošče Energija","ed.devices":"Dodatne naprave (moč)","ed.name":"Ime","ed.icon":"Ikona","ed.steady":"Stalno vklopljeno","ed.steady_h":"Samo spodaj v vrstici, ne pripne se samodejno pod hišo","ed.hidden":"Skrij","ed.ev":"Polnilnica (moč)","ed.wetter":"Vreme na nebu","ed.weather":"Vremenska entiteta","ed.co2an":"Prikaži CO₂ v omrežju","ed.title":"Naslov","ed.sky":"Nebo","ed.day_curve":"Dnevna krivulja","ed.energy_today":"Stolpci „danes“","ed.fill":"Zapolni višino zaslona","ed.fill_h":"Za stenske zaslone","ed.max_power":"Največja moč","ed.max_power_h":"Za širino črt, privzeto 10000 W","ed.language":"Jezik","ed.lang_auto":"kot Home Assistant","sun_own":"{p} % iz sonca","sun_home":"{p} % elektrike v hiši iz sonca","td.sun":"iz sonca","bo.sun":"{p} % sonca","bo.sun_l":"{p} % iz sonca","bo.grid":"{p} % mreže","bo.grid_l":"{p} % iz omrežja","bo.aria":"{p} % tega iz omrežja","bo.tip":"Baterija: {a} kWh, od tega {s} kWh napolnjenih iz sonca in {g} kWh iz omrežja","nt.out":"Obeti","nt.empty":"Baterija prazna · omrežje","nt.grid":"~{t} · od tu omrežje","nt.grid_s":"~{t} omrežje","nt.full":"polna ~{t}","nt.rise":"Vzhod {t} · jutri ~{k}","nt.sun":"zadošča do sonca","nt.sun_l":"zadošča do sonca · nato ~{p} %","moon.new":"Mlaj","moon.full":"Polna luna","moon.q1":"Prvi krajec","moon.q3":"Zadnji krajec","moon.wax":"rastoča {p} %","moon.wane":"pojemajoča {p} %","err.design":"design: neo2 ali neo3","ed.design":"Pogled","ed.design_h":"Neo3 pokaže tudi izvor elektrike v bateriji, naprave ob konicah porabe in ponoči baterijo do jutra ter previje 24 ur nazaj","ed.neo2":"Neo2","ed.neo3":"Neo3 (novo)","ed.sec_neo3":"Novosti v Neo3","ed.battery_origin":"Izvor elektrike v bateriji","ed.battery_origin_h":"Sonce ali omrežje. Potrebuje števce za sonce, omrežje in baterijo na nadzorni plošči Energija ter nekaj dni zgodovine","ed.night_sky":"Nočno nebo z obeti za baterijo","ed.night_sky_h":"Luna namesto sonca, ob njej stanje napolnjenosti do sončnega vzhoda","ed.peak_icons":"Naprave ob konicah porabe","ed.peak_icons_h":"Potrebuje naprave s senzorjem moči","ed.clear_labels":"Mirnejši napisi","ed.clear_labels_h":"Besedilo z ozadjem, cela imena naprav"},
  hr: {"card.name":"Tok energije FN (PV Neo)","card.desc":"Sunce, kuća, mreža, baterija i uređaji na jednoj slici, s nebom, dnevnom krivuljom i pogledom unatrag. Senzore pronalazi sama.","n.pv":"Sunce","n.home":"Kuća","n.battery":"Baterija","n.grid":"Mreža","n.ev":"Punionica","st.run":"radi","st.finished":"gotovo","st.ready":"spremno","st.off":"isključeno","st.delayed":"vrijeme početka postavljeno","st.pause":"pauza","st.action":"potrebna intervencija","st.error":"greška","st.prepare":"priprema se","st.slicing":"u pripremi","st.init":"pokreće se","st.offline":"nije povezano","st.nocar":"nema auta","st.charging":"puni se","st.waitcar":"čeka auto","st.connected":"auto priključen","st.none":"–","st.unreachable":"nije dostupno","wx.clear-night":"vedro","wx.cloudy":"oblačno","wx.exceptional":"nevrijeme","wx.fog":"magla","wx.hail":"tuča","wx.lightning":"grmljavina","wx.lightning-rainy":"grmljavina, kiša","wx.partlycloudy":"djelomično oblačno","wx.pouring":"jaka kiša","wx.rainy":"kiša","wx.snowy":"snijeg","wx.snowy-rainy":"susnježica","wx.sunny":"sunčano","wx.windy":"vjetrovito","wx.windy-variant":"vjetrovito, oblačno","dev.none":"nije dodano","dev.later":"pokreće se kasnije","dev.door_open":"vrata otvorena","dev.door_closed":"vrata zatvorena","dev.door_locked":"vrata zaključana","dev.unload":"isprazni","dev.hint":"Dodir: prikvači u tok ili ukloni iz njega · dugi pritisak: pojedinosti","na":"nedostupno","missing":"nedostaje","till":"do {t}","today":"danas","tomorrow":"sutra","more":"ostalo","planned":"planirano","page":"Stranica","weather":"Vremenske prilike","close":"Zatvori","flow":"Tok energije","rest":"ostatak kuće","rp.name":"Pogled unatrag","rp.play":"Reproduciraj","rp.pause":"Pauziraj","rp.time":"Vrijeme u pogledu unatrag","rp.now":"Sada","rp.none":"nema povijesti","rp.aria":"Premotaj dan unatrag","rp.hint":"Prijeđite prstom preko neba ili ga dodirnite: premotajte današnji dan unatrag","rp.aria24":"Premotaj unatrag","rp.hint24":"Prijeđite prstom preko neba ili ga dodirnite: premotajte do 24 sata unatrag","rp.yest":"jučer {t}","rp.ring":"sada","td.gen":"Proizvedeno","td.self":"iskorišteno u kući","td.use":"Potrošeno","td.aut":"samodostatno","td.gb":"{v} je otišlo iz mreže u bateriju. To se računa kao preuzimanje iz mreže, a ne kao vlastita energija.","cv.title":"Danas: sunce (površina), prognoza (isprekidano), potrošnja kuće (linija)","cv.title24":"Sunce (površina), prognoza (isprekidano), potrošnja kuće (linija)","cv.pv":"Sunce","cv.fc":"Prognoza","cv.home":"Potrošnja","night":"Noć","night_rise":"Noć · izlazak sunca {t}","of_kwp":"{p} % od {k} kWp","expected":"očekivano {p} %","of_fc":"{a} od ~{b}","own":"{p} % vlastito","import":"Iz mreže","export":"U mrežu","idle":"mirno","bat.wait":"miruje","bat.chg":"punjenje {w}","bat.dis":"pražnjenje {w}","bat.full":"puna {t}","bat.empty":"traje do {t}","co2.title":"CO₂ u mreži","co2.fossil":"{p} fosilno","co2.good":"čisto","co2.mid":"srednje","co2.bad":"visoko","hint.miss":"Još nije pronađeno: {l}.","hint.many":"Pronađeno je više senzora, odaberite: {l}.","hint.how":"Odaberite senzore u obrascu: na nadzornoj ploči „Baterija BYD” olovkom gore desno, inače putem „Edit card”. Ili unesite senzore snage na nadzornu ploču Energija, pa će ih kartica sama pronaći (novije verzije Home Assistanta).","hint.pv":"snaga sunca","hint.grid":"snaga na mreži","hint.battery":"snaga baterije","hint.soc":"stanje napunjenosti","err.obj":"{k}: ovdje trebaju biti postavke u zagradama, npr. {k}: { entity: sensor.… }","err.list":"{k}: ovdje treba biti popis","ed.found":"Pronađeno: {x}","ed.none":"Ništa nije pronađeno, odaberite","ed.sec_pv":"Sunce","ed.sec_grid":"Mreža i kuća","ed.sec_bat":"Baterija","ed.sec_dev":"Uređaji","ed.sec_more":"Vremenske prilike, CO₂ i izgled","ed.pv":"Snaga cijelog sustava","ed.pv_h":"Potrebno samo ako ništa nije pronađeno ili nešto nije točno","ed.kwp":"Snaga panela {n}","ed.grid_entity":"Mreža: jedan senzor","ed.grid_entity_h":"Plus = iz mreže, minus = u mrežu","ed.grid_invert":"Mreža: obrni predznak","ed.grid_import":"Mreža: preuzimanje (dva senzora)","ed.grid_export":"Mreža: predaja (dva senzora)","ed.home":"Potrošnja kuće","ed.home_h":"Ako je prazno: od Froniusa ili izračunato iz sunca, mreže i baterije","ed.akku":"Prikaži bateriju","ed.bat_power":"Baterija: jedan senzor","ed.bat_power_h":"Plus = pražnjenje, minus = punjenje","ed.bat_invert":"Baterija: obrni predznak","ed.bat_charge":"Baterija: punjenje (dva senzora)","ed.bat_discharge":"Baterija: pražnjenje (dva senzora)","ed.soc":"Stanje napunjenosti","ed.reserve":"Rezerva za nestanak struje","ed.reserve_h":"Crta u bateriji","ed.capacity":"Iskoristivi kapacitet","ed.capacity_h":"Za „puna …” i „traje do …”","ed.auto":"Uređaji s nadzorne ploče Energija","ed.devices":"Dodatni uređaji (snaga)","ed.name":"Naziv","ed.icon":"Ikona","ed.steady":"Stalno uključen","ed.steady_h":"Samo u traci na dnu, ne dodaje se sam ispod kuće","ed.hidden":"Sakrij","ed.ev":"Punionica (snaga)","ed.wetter":"Vremenske prilike na nebu","ed.weather":"Entitet vremenske prognoze","ed.co2an":"Prikaži CO₂ u mreži","ed.title":"Naslov","ed.sky":"Nebo","ed.day_curve":"Dnevna krivulja","ed.energy_today":"Stupci „danas”","ed.fill":"Ispuni visinu zaslona","ed.fill_h":"Za zidne zaslone","ed.max_power":"Najveća snaga","ed.max_power_h":"Za širinu linija, zadano 10000 W","ed.language":"Jezik","ed.lang_auto":"kao Home Assistant","sun_own":"{p} % iz sunca","sun_home":"{p} % struje u kući iz sunca","td.sun":"iz sunca","bo.sun":"{p} % sunce","bo.sun_l":"{p} % iz sunca","bo.grid":"{p} % mreža","bo.grid_l":"{p} % iz mreže","bo.aria":"{p} % od toga iz mreže","bo.tip":"Baterija: {a} kWh, od toga {s} kWh napunjeno iz sunca, a {g} kWh iz mreže","nt.out":"Predviđanje","nt.empty":"Baterija prazna · mreža","nt.grid":"~{t} · odavde mreža","nt.grid_s":"~{t} mreža","nt.full":"puna ~{t}","nt.rise":"Izlazak sunca {t} · sutra ~{k}","nt.sun":"traje do izlaska sunca","nt.sun_l":"traje do izlaska sunca · zatim ~{p} %","moon.new":"Mlađak","moon.full":"Puni Mjesec","moon.q1":"Prva četvrt","moon.q3":"Zadnja četvrt","moon.wax":"rastući {p} %","moon.wane":"opadajući {p} %","err.design":"design: neo2 ili neo3","ed.design":"Prikaz","ed.design_h":"Neo3 dodatno prikazuje odakle potječe struja u bateriji, noću bateriju do jutra i uređaje na vrhovima potrošnje te premotava 24 sata unatrag","ed.neo2":"Neo2","ed.neo3":"Neo3 (novo)","ed.sec_neo3":"Novosti u Neo3","ed.battery_origin":"Podrijetlo struje u bateriji","ed.battery_origin_h":"Sunce ili mreža. Potrebna su brojila za sunce, mrežu i bateriju na nadzornoj ploči Energija i nekoliko dana povijesti","ed.night_sky":"Noćno nebo s predviđanjem za bateriju","ed.night_sky_h":"Mjesec umjesto sunca, uz stanje napunjenosti do izlaska sunca","ed.peak_icons":"Uređaji na vrhovima potrošnje","ed.peak_icons_h":"Potrebni su uređaji sa senzorom snage","ed.clear_labels":"Mirniji natpisi","ed.clear_labels_h":"Tekst s pozadinom, puni nazivi uređaja"},
  sk: {"card.name":"Tok energie FV (PV Neo)","card.desc":"Slnko, dom, sieť, batéria a spotrebiče na jednom obrázku, s oblohou, dennou krivkou a spätným pohľadom. Senzory si nájde sama.","n.pv":"Slnko","n.home":"Dom","n.battery":"Batéria","n.grid":"Sieť","n.ev":"Wallbox","st.run":"beží","st.finished":"hotovo","st.ready":"pripravené","st.off":"vypnuté","st.delayed":"nastavený čas začiatku","st.pause":"pauza","st.action":"treba zasiahnuť","st.error":"chyba","st.prepare":"pripravuje sa","st.slicing":"v príprave","st.init":"spúšťa sa","st.offline":"offline","st.nocar":"žiadne auto","st.charging":"nabíja sa","st.waitcar":"čaká na auto","st.connected":"auto pripojené","st.none":"–","st.unreachable":"nedosiahnuteľné","wx.clear-night":"jasno","wx.cloudy":"zamračené","wx.exceptional":"nebezpečné počasie","wx.fog":"hmla","wx.hail":"krupobitie","wx.lightning":"búrka","wx.lightning-rainy":"búrka, dážď","wx.partlycloudy":"čiastočne oblačno","wx.pouring":"silný dážď","wx.rainy":"dážď","wx.snowy":"sneh","wx.snowy-rainy":"dážď so snehom","wx.sunny":"slnečno","wx.windy":"veterno","wx.windy-variant":"veterno, zamračené","dev.none":"nenastavené","dev.later":"spustí sa neskôr","dev.door_open":"dvierka otvorené","dev.door_closed":"dvierka zatvorené","dev.door_locked":"dvierka zamknuté","dev.unload":"treba vyložiť","dev.hint":"Ťuknutie: pripnúť do toku/odopnúť · dlhé podržanie: podrobnosti","na":"nedostupné","missing":"chýba","till":"do {t}","today":"dnes","tomorrow":"zajtra","more":"ďalšie","planned":"plánované","page":"Stránka","weather":"Počasie","close":"Zavrieť","flow":"Tok energie","rest":"zvyšok domu","rp.name":"Spätný pohľad","rp.play":"Prehrať","rp.pause":"Pozastaviť","rp.time":"Čas v spätnom pohľade","rp.now":"Teraz","rp.none":"žiadna história","rp.aria":"Pretočiť deň späť","rp.hint":"Potiahnutím po oblohe alebo ťuknutím na ňu pretočíte dnešný deň späť","rp.aria24":"Pretočiť späť","rp.hint24":"Potiahnutím po oblohe alebo ťuknutím na ňu pretočíte až 24 hodín späť","rp.yest":"včera {t}","rp.ring":"teraz","td.gen":"Vyrobené","td.self":"využité doma","td.use":"Spotrebované","td.aut":"sebestačnosť","td.gb":"{v} išlo zo siete do batérie. Počíta sa to ako odber zo siete, nie ako vlastná elektrina.","cv.title":"Dnes: slnko (plocha), predpoveď (čiarkovane), spotreba domu (čiara)","cv.title24":"Slnko (plocha), predpoveď (čiarkovane), spotreba domu (čiara)","cv.pv":"Slnko","cv.fc":"Predpoveď","cv.home":"Spotreba","night":"Noc","night_rise":"Noc · východ slnka {t}","of_kwp":"{p} % z {k} kWp","expected":"očakáva sa {p} %","of_fc":"{a} z ~{b}","own":"sebestačnosť {p} %","import":"Odber","export":"Dodávka","idle":"v pokoji","bat.wait":"v pokoji","bat.chg":"nabíja sa {w}","bat.dis":"vybíja sa {w}","bat.full":"plná {t}","bat.empty":"vydrží do {t}","co2.title":"CO₂ v sieti","co2.fossil":"{p} fosílne","co2.good":"nízke","co2.mid":"stredné","co2.bad":"vysoké","hint.miss":"Zatiaľ sa nenašlo: {l}.","hint.many":"Našlo sa viac možností, vyberte, prosím: {l}.","hint.how":"Vyberte senzory vo formulári: na paneli „Batéria BYD“ ťuknite vpravo hore na ceruzku, inak zvoľte „Upraviť kartu“. Alebo zadajte senzory výkonu do energetického panela, karta ich potom nájde sama (novšie verzie Home Assistanta).","hint.pv":"výkon zo slnka","hint.grid":"výkon na sieti","hint.battery":"výkon batérie","hint.soc":"stav nabitia","err.obj":"{k}: sem patria nastavenia v zložených zátvorkách, napr. {k}: { entity: sensor.… }","err.list":"{k}: sem patrí zoznam","ed.found":"Nájdené: {x}","ed.none":"Nič sa nenašlo, vyberte, prosím","ed.sec_pv":"Slnko","ed.sec_grid":"Sieť a dom","ed.sec_bat":"Batéria","ed.sec_dev":"Spotrebiče","ed.sec_more":"Počasie, CO₂ a vzhľad","ed.pv":"Výkon celej elektrárne","ed.pv_h":"Potrebné len vtedy, keď sa nič nenašlo alebo niečo nesedí","ed.kwp":"Výkon panelov: {n}","ed.grid_entity":"Sieť: jeden senzor","ed.grid_entity_h":"Plus = odber, mínus = dodávka","ed.grid_invert":"Sieť: otočiť znamienko","ed.grid_import":"Sieť: odber (dva senzory)","ed.grid_export":"Sieť: dodávka (dva senzory)","ed.home":"Spotreba domu","ed.home_h":"Ak nič nezadáte: zo senzora Fronius alebo vypočítané zo slnka, siete a batérie","ed.akku":"Zobraziť batériu","ed.bat_power":"Batéria: jeden senzor","ed.bat_power_h":"Plus = vybíjanie, mínus = nabíjanie","ed.bat_invert":"Batéria: otočiť znamienko","ed.bat_charge":"Batéria: nabíjanie (dva senzory)","ed.bat_discharge":"Batéria: vybíjanie (dva senzory)","ed.soc":"Stav nabitia","ed.reserve":"Záložná rezerva","ed.reserve_h":"Čiara v batérii","ed.capacity":"Využiteľná kapacita","ed.capacity_h":"Pre „plná …“ a „vydrží do …“","ed.auto":"Spotrebiče z energetického panela","ed.devices":"Ďalšie spotrebiče (výkon)","ed.name":"Názov","ed.icon":"Ikona","ed.steady":"Stále zapnutý","ed.steady_h":"Len dole v lište, sám sa pod dom nepripojí","ed.hidden":"Skryť","ed.ev":"Wallbox (výkon)","ed.wetter":"Počasie na oblohe","ed.weather":"Entita počasia","ed.co2an":"Zobraziť CO₂ v sieti","ed.title":"Názov","ed.sky":"Obloha","ed.day_curve":"Denná krivka","ed.energy_today":"Pruhy „dnes“","ed.fill":"Vyplniť výšku obrazovky","ed.fill_h":"Pre nástenné displeje","ed.max_power":"Najväčší výkon","ed.max_power_h":"Určuje hrúbku čiar, predvolene 10000 W","ed.language":"Jazyk","ed.lang_auto":"ako Home Assistant","sun_own":"{p} % zo slnka","sun_home":"{p} % elektriny v dome zo slnka","td.sun":"zo slnka","bo.sun":"{p} % slnko","bo.sun_l":"{p} % zo slnka","bo.grid":"{p} % sieť","bo.grid_l":"{p} % zo siete","bo.aria":"z toho {p} % zo siete","bo.tip":"Batéria: {a} kWh, z toho {s} kWh nabitých zo slnka a {g} kWh zo siete","nt.out":"Výhľad","nt.empty":"Batéria prázdna · sieť","nt.grid":"~{t} · potom sieť","nt.grid_s":"~{t} sieť","nt.full":"plná ~{t}","nt.rise":"Východ slnka {t} · zajtra ~{k}","nt.sun":"vydrží do východu slnka","nt.sun_l":"vydrží do východu slnka · potom ~{p} %","moon.new":"Nov","moon.full":"Spln","moon.q1":"Prvá štvrť","moon.q3":"Posledná štvrť","moon.wax":"dorastajúci {p} %","moon.wane":"ubúdajúci {p} %","err.design":"design: neo2 alebo neo3","ed.design":"Zobrazenie","ed.design_h":"Neo3 navyše ukazuje, odkiaľ prišla elektrina v batérii, v noci batériu až do rána a spotrebiče pri špičkách spotreby, a dá sa pretočiť o 24 hodín späť","ed.neo2":"Neo2","ed.neo3":"Neo3 (nové)","ed.sec_neo3":"Novinky v Neo3","ed.battery_origin":"Pôvod elektriny z batérie","ed.battery_origin_h":"Slnko alebo sieť. Vyžaduje merače slnka, siete a batérie v energetickom paneli a niekoľko dní histórie","ed.night_sky":"Nočná obloha s výhľadom pre batériu","ed.night_sky_h":"Mesiac namiesto slnka a k tomu stav nabitia až do východu slnka","ed.peak_icons":"Spotrebiče pri špičkách spotreby","ed.peak_icons_h":"Vyžaduje spotrebiče so senzorom výkonu","ed.clear_labels":"Pokojnejšie popisky","ed.clear_labels_h":"Písmo s pozadím, celé názvy spotrebičov"},
  nl: {"card.name":"PV-energiestroom (PV Neo)","card.desc":"Zon, huis, net, batterij en apparaten in één beeld, met hemel, dagcurve en terugblik. Vindt de sensoren zelf.","n.pv":"Zon","n.home":"Huis","n.battery":"Batterij","n.grid":"Net","n.ev":"Laadpaal","st.run":"loopt","st.finished":"klaar","st.ready":"gereed","st.off":"uit","st.delayed":"starttijd ingesteld","st.pause":"gepauzeerd","st.action":"actie vereist","st.error":"fout","st.prepare":"bereidt voor","st.slicing":"wordt voorbereid","st.init":"start","st.offline":"offline","st.nocar":"geen auto","st.charging":"laadt","st.waitcar":"wacht op auto","st.connected":"auto aangesloten","st.none":"–","st.unreachable":"niet bereikbaar","wx.clear-night":"helder","wx.cloudy":"bewolkt","wx.exceptional":"noodweer","wx.fog":"mist","wx.hail":"hagel","wx.lightning":"onweer","wx.lightning-rainy":"onweer, regen","wx.partlycloudy":"gedeeltelijk bewolkt","wx.pouring":"hevige regen","wx.rainy":"regen","wx.snowy":"sneeuw","wx.snowy-rainy":"natte sneeuw","wx.sunny":"zonnig","wx.windy":"winderig","wx.windy-variant":"winderig, bewolkt","dev.none":"niet gekoppeld","dev.later":"start later","dev.door_open":"deur open","dev.door_closed":"deur dicht","dev.door_locked":"deur vergrendeld","dev.unload":"leeghalen","dev.hint":"Tikken: vastzetten in of losmaken van de energiestroom · lang indrukken: details","na":"niet beschikbaar","missing":"ontbreekt","till":"tot {t}","today":"vandaag","tomorrow":"morgen","more":"andere","planned":"gepland","page":"Pagina","weather":"Weer","close":"Sluiten","flow":"Energiestroom","rest":"rest van het huis","rp.name":"Terugblik","rp.play":"Afspelen","rp.pause":"Pauzeren","rp.time":"Tijd in de terugblik","rp.now":"Nu","rp.none":"geen geschiedenis","rp.aria":"Dag terugspoelen","rp.hint":"Veeg over de hemel of tik erop: de dag van vandaag terugspoelen","rp.aria24":"Terugspoelen","rp.hint24":"Veeg over de hemel of tik erop: tot 24 uur terugspoelen","rp.yest":"gisteren {t}","rp.ring":"nu","td.gen":"Opgewekt","td.self":"zelf gebruikt","td.use":"Verbruikt","td.aut":"zelfvoorzienend","td.gb":"{v} ging van het net naar de batterij. Dat telt als afname van het net, niet als eigen stroom.","cv.title":"Vandaag: zon (vlak), verwachting (gestreept), huisverbruik (lijn)","cv.title24":"Zon (vlak), verwachting (gestreept), huisverbruik (lijn)","cv.pv":"Zon","cv.fc":"Verwachting","cv.home":"Verbruik","night":"Nacht","night_rise":"Nacht · zonsopkomst {t}","of_kwp":"{p} % van {k} kWp","expected":"verwacht {p} %","of_fc":"{a} / ~{b}","own":"{p} % eigen stroom","import":"Afname","export":"Teruglevering","idle":"in rust","bat.wait":"wacht","bat.chg":"laadt {w}","bat.dis":"ontlaadt {w}","bat.full":"vol {t}","bat.empty":"genoeg tot {t}","co2.title":"CO₂ in het net","co2.fossil":"{p} fossiel","co2.good":"schoon","co2.mid":"matig","co2.bad":"hoog","hint.miss":"Nog niet gevonden: {l}.","hint.many":"Meerdere gevonden, maak een keuze: {l}.","hint.how":"Kies de sensoren in het formulier: op het dashboard “BYD-batterij” via het potlood rechtsboven, anders via “Kaart wijzigen”. Of voeg de vermogenssensoren toe aan het energiedashboard, dan vindt de kaart ze zelf (nieuwere versies van Home Assistant).","hint.pv":"zonnevermogen","hint.grid":"netvermogen","hint.battery":"batterijvermogen","hint.soc":"laadtoestand","err.obj":"{k}: hier horen instellingen tussen accolades te staan, bijv. {k}: { entity: sensor.… }","err.list":"{k}: hier hoort een lijst te staan","ed.found":"Gevonden: {x}","ed.none":"Niets gevonden, maak een keuze","ed.sec_pv":"Zon","ed.sec_grid":"Net en huis","ed.sec_bat":"Batterij","ed.sec_dev":"Apparaten","ed.sec_more":"Weer, CO₂ en uiterlijk","ed.pv":"Vermogen van de hele installatie","ed.pv_h":"Alleen nodig als er niets is gevonden of iets niet klopt","ed.kwp":"Paneelvermogen {n}","ed.grid_entity":"Net: één sensor","ed.grid_entity_h":"Plus = afname, min = teruglevering","ed.grid_invert":"Net: plus- en minteken omdraaien","ed.grid_import":"Net: afname (twee sensoren)","ed.grid_export":"Net: teruglevering (twee sensoren)","ed.home":"Huisverbruik","ed.home_h":"Indien leeg: van Fronius of berekend uit zon, net en batterij","ed.akku":"Batterij tonen","ed.bat_power":"Batterij: één sensor","ed.bat_power_h":"Plus = ontladen, min = laden","ed.bat_invert":"Batterij: plus- en minteken omdraaien","ed.bat_charge":"Batterij: laden (twee sensoren)","ed.bat_discharge":"Batterij: ontladen (twee sensoren)","ed.soc":"Laadtoestand","ed.reserve":"Noodstroomreserve","ed.reserve_h":"Streep in de batterij","ed.capacity":"Bruikbare capaciteit","ed.capacity_h":"Voor “vol …” en “genoeg tot …”","ed.auto":"Apparaten uit het energiedashboard","ed.devices":"Meer apparaten (vermogen)","ed.name":"Naam","ed.icon":"Pictogram","ed.steady":"Altijd aan","ed.steady_h":"Alleen onderaan in de balk, komt niet vanzelf onder het huis te hangen","ed.hidden":"Verbergen","ed.ev":"Laadpaal (vermogen)","ed.wetter":"Weer aan de hemel","ed.weather":"Weerentiteit","ed.co2an":"CO₂ in het net tonen","ed.title":"Titel","ed.sky":"Hemel","ed.day_curve":"Dagcurve","ed.energy_today":"Balken “vandaag”","ed.fill":"Schermhoogte vullen","ed.fill_h":"Voor wanddisplays","ed.max_power":"Maximaal vermogen","ed.max_power_h":"Voor de breedte van de lijnen, standaard 10000 W","ed.language":"Taal","ed.lang_auto":"zoals Home Assistant","sun_own":"{p} % zonnestroom","sun_home":"{p} % zonnestroom in huis","td.sun":"zonnestroom","bo.sun":"{p} % zon","bo.sun_l":"{p} % van de zon","bo.grid":"{p} % net","bo.grid_l":"{p} % uit het net","bo.aria":"{p} % daarvan uit het net","bo.tip":"Batterij: {a} kWh, waarvan {s} kWh van de zon en {g} kWh uit het net geladen","nt.out":"Vooruitblik","nt.empty":"Batterij leeg · net","nt.grid":"~{t} · vanaf hier uit het net","nt.grid_s":"~{t} net","nt.full":"vol ~{t}","nt.rise":"Zonsopkomst {t} · morgen ~{k}","nt.sun":"genoeg tot zonsopkomst","nt.sun_l":"genoeg tot zonsopkomst · dan ~{p} %","moon.new":"Nieuwe maan","moon.full":"Volle maan","moon.q1":"Eerste kwartier","moon.q3":"Laatste kwartier","moon.wax":"wassend {p} %","moon.wane":"afnemend {p} %","err.design":"design: neo2 of neo3","ed.design":"Weergave","ed.design_h":"Neo3 toont ook waar de batterijstroom vandaan kwam, ’s nachts de batterij tot de ochtend en de apparaten bij de verbruikspieken, en kan 24 uur terugspoelen","ed.neo2":"Neo2","ed.neo3":"Neo3 (nieuw)","ed.sec_neo3":"Nieuw in Neo3","ed.battery_origin":"Herkomst van de batterijstroom","ed.battery_origin_h":"Zon of net. Vereist de meters van zon, net en batterij in het energiedashboard en enkele dagen geschiedenis","ed.night_sky":"Nachthemel met vooruitblik voor de batterij","ed.night_sky_h":"Maan in plaats van zon, met de laadtoestand tot zonsopkomst","ed.peak_icons":"Apparaten bij de verbruikspieken","ed.peak_icons_h":"Vereist apparaten met een vermogenssensor","ed.clear_labels":"Rustigere labels","ed.clear_labels_h":"Tekst met achtergrond, volledige apparaatnamen"},
};
// I18N-END
Object.assign(EFN_T, EFN_I18N);
const efnSprache = (hass, cfg) => {
  let l = (cfg && cfg.language && cfg.language !== "auto" && cfg.language) || (hass && ((hass.locale && hass.locale.language) || hass.language));
  if (!l) { try { l = JSON.parse(localStorage.getItem("selectedLanguage") || "null"); } catch (e) { l = null; } l = l || (typeof navigator !== "undefined" && navigator.language) || "en"; }
  const g = String(l).toLowerCase().split(/\W/)[0]; // „pt-BR“ → pt
  return /^qps/.test(l) ? "qps" : Object.prototype.hasOwnProperty.call(EFN_T, g) ? g : "en";
};
// Fehlt ein Text in einer Sprache, steht er auf Englisch da.
// "qps" (nur Prüfung): jeder übersetzte Text steht in ⟦…⟧ – was ohne Klammern erscheint, ist nicht übersetzt
const efnText = (l, k, v) => {
  const D = EFN_T[l] || EFN_T.en, eigen = D[k] != null;
  let t = eigen ? D[k] : EFN_T.en[k] != null ? EFN_T.en[k] : k;
  if (typeof t === "object") { // Mehrzahl { one, few, many, other }: die Form zu {n} in der Sprache, aus der der Text kommt
    const s = eigen && l !== "qps" ? l : "en"; let f = "other";
    try { f = new Intl.PluralRules(s).select(Number((v || {}).n)); } catch (e) { /* alter Browser */ }
    t = t[f] != null ? t[f] : t.other;
  }
  const x = t.replace(/\{(\w+)\}/g, (m, n) => (v && v[n] != null ? v[n] : m));
  return l === "qps" ? `⟦${x}⟧` : x;
};
const efnEsc = (x) => String(x == null ? "" : x).replace(/[&<>"]/g, (m) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[m]);
const efnObj = (x) => !!x && typeof x === "object" && !Array.isArray(x);
const efnIds = (x) => (Array.isArray(x) ? x : [x]).filter((e) => typeof e === "string" && e);
// Sensor von byd_hvs? Den üblichen Namen nehmen die Akku-Karten immer – hier genauso, damit überall dieselbe Zahl steht
const efnByd = (h, id) => id === "sensor.byd_state_of_charge" || !!(h && h.entities && h.entities[id] && h.entities[id].platform === "byd_hvs");
/* Sensoren von byd_hvs zum Ladestand `o.id` finden, so wie EFN_LST sie braucht: gleicher Anfang der ID
 * (sensor.<Name>_state_of_charge → sensor.<Name>_tower_1_soc_diagnosis), sonst der einzige passende von byd_hvs. */
const EFN_BYD = { res: (o, k) => {
  if (o.u) return { id: o.u, how: "user", user: true };
  if (k === "state_of_charge") return { id: o.id, how: "ok" };
  const S = o.h.states, m = /^(sensor\..+)_state_of_charge$/.exec(o.id), def = m ? `${m[1]}_${k}` : null;
  if (def && S[def]) return { id: def, how: "ok" };
  const L = Object.keys(o.h.entities || {}).filter((x) => x.endsWith(`_${k}`) && S[x] && efnByd(o.h, x));
  return L.length === 1 ? { id: L[0], how: "alt" } : { id: def, how: "miss" };
} };
// >>> byd-ladestand (Ladestand für die Anzeige, Quelle cards/byd-sensoren/ladestand.js, eingesetzt von tools/byd_sensoren_sync.py – nicht hier ändern)
const EFN_LST = ((B) => {
  const G = globalThis.__haBydSoc;
  const M = G && G.v === 1 ? G : (globalThis.__haBydSoc = { v: 1, dez: new Set(), tw: new Map() });
  const st = (h, id) => (h && h.states && id ? h.states[id] : undefined);
  const num = (s) => { const v = s ? parseFloat(s.state) : NaN; return Number.isFinite(v) ? v : null; };
  const stellen = (n) => (n == null || n === "" || !Number.isFinite(Number(n)) ? null : Math.max(0, Math.min(2, Math.round(Number(n)))));
  // Liefert der Sensor Zehntel? streng (Vorgabe): nur ein Wert mit Nachkomma zählt, nicht schon „63.0“
  const zehntel = (h, id, streng) => {
    if (M.dez.has(id)) return true;
    const s = st(h, id), v = num(s), e = h && h.entities && h.entities[id];
    const j = v != null && (v % 1 !== 0 || (!streng && (/\.\d/.test(s.state) || !!(e && e.display_precision > 0))));
    if (j) M.dez.add(id);
    return j;
  };
  const mehrere = (o) => {
    const c = o.c || {};
    if (Array.isArray(c.towers) && c.towers.length) return c.towers.length > 1;
    const n = num(st(o.h, B.res(o, "towers").id));
    return n != null ? n > 1 : ["tower_2_module_1", "tower_2_soc_diagnosis"].some((k) => B.res(o, k).how !== "miss");
  };
  const turm = (o, id, H) => {
    if (mehrere(o)) return null;
    const now = Date.now(), t = num(st(o.h, B.res(o, "tower_1_soc_diagnosis").id));
    let m = M.tw.get(id);
    if (!m) M.tw.set(id, (m = { t: null, weg: 0, aus: 0, zu: 0 }));
    if (t != null) { m.t = t; m.weg = 0; } else { m.weg = m.weg || now; if (m.t == null || now - m.weg > 180e3) return null; } // ab dem Ausfall gerechnet
    const x = Math.min(Math.max(m.t, H), H + 0.9);
    if (Math.abs(m.t - x) <= 1 + 1e-6) m.aus = 0;
    else { m.aus = m.aus || now; if (now - m.aus > 120e3) m.zu = now + 900e3; }
    return now < m.zu ? null : x;
  };
  const zeige = (o, n) => {
    const r = B.res(o, "state_of_charge"), v = num(st(o.h, r.id)), f = stellen(n);
    if (v == null) return { v: null, d: 0 };
    if (f === 0) return { v, d: 0 };
    if (zehntel(o.h, r.id, !r.user)) return { v, d: f == null ? 1 : f };
    const x = r.user || v % 1 !== 0 ? null : turm({ ...o, u: null }, r.id, v);
    return { v: x == null ? v : x, d: f == null ? (x == null ? 0 : 1) : f };
  };
  const text = (x, lang) => {
    if (!x || x.v == null) return "–";
    const d = Number(x.v.toFixed(x.d)) >= 100 ? 0 : x.d;
    return x.v.toLocaleString(lang, { minimumFractionDigits: d, maximumFractionDigits: d });
  };
  return { zeige, text, stellen, zehntel };
})(EFN_BYD);
// <<< byd-ladestand
const efnEin = (l) => (l.length > 1 ? l : l[0]);
const efnOhneLeere = (o) => Object.fromEntries(Object.entries(o || {}).filter(([, v]) => v !== undefined && v !== null && v !== ""));
const efnNr = (id) => { const m = /(?:mppt|string|module|modul|pv)[_ ]?(?:module_|modul_)?(\d+)/i.exec(id || ""); return m ? m[1] : null; };

/* ---------- Sensoren von selbst finden ----------
 * Reine Rechnung aus dem, was Home Assistant ohnehin im Browser hat (Zustände, Register), und den Einstellungen des
 * Energie-Dashboards. Ergebnis: gefundene Teile, je Teil die Quelle („energie“ | „fronius“ | „geraet“) und was es mehrfach gibt. */
function efnFinden(hass, prefs) {
  const S = (hass && hass.states) || {}, E = (hass && hass.entities) || {}, D = (hass && hass.devices) || {};
  const F = { strings: [], grid: null, battery: null, home: null, consumers: [], weather: null, co2: null, quelle: {}, unklar: [], offen: [] };
  const da = (id) => typeof id === "string" && !!S[id]; // Statistiken ohne Entität (z. B. importiert) haben keine Leistung
  const at = (id) => (S[id] && S[id].attributes) || {}, von = (id) => (E[id] || {}).platform, tk = (id) => (E[id] || {}).translation_key || "";
  const ist = (id, dom) => id.startsWith(dom + ".");
  const jeGeraet = {};
  for (const id in E) { const d = E[id].device_id; if (d && S[id]) (jeGeraet[d] = jeGeraet[d] || []).push(id); }
  const name = (id) => { const d = D[(E[id] || {}).device_id]; return (d && (d.name_by_user || d.name)) || at(id).friendly_name || id; };
  // Leistungssensor zu einem Energiezähler: auf demselben Gerät, mit derselben MPPT-/Modul-Nummer – nur, wenn es genau einen
  // gibt. Die Wechselstrom-Leistung eines Fronius-Wechselrichters zählt nicht: Bei Hybriden steckt der Akku mit drin.
  const zumZaehler = (id, o = {}) => {
    const d = (E[id] || {}).device_id, n = efnNr(id);
    if (!d || (o.nummer && n == null)) return null;
    let k = (jeGeraet[d] || []).filter((e) => e !== id && ist(e, "sensor") && at(e).device_class === "power" && efnNr(e) === n && !(von(e) === "fronius" && /power_ac$/.test(tk(e))));
    const dc = k.filter((e) => /(^|[._])dc([._]|$)/i.test(e) || /(^|_)dc(_|$)/.test(tk(e)));
    if (dc.length) k = dc;
    if (k.length > 1 && o.aehnlich) { // z. B. mehrere Kanäle in einem Gerät: der Name mit dem längsten gleichen Anfang
      const g = (e) => { let i = 0; while (i < e.length && e[i] === id[i]) i++; return i; }, m = Math.max(...k.map(g));
      k = k.filter((e) => g(e) === m);
    }
    return k.length === 1 ? k[0] : null;
  };
  const Q = (prefs && prefs.energy_sources) || [], arten = (t) => Q.filter((x) => x && x.type === t);
  // Leistungen einer Quelle des Energie-Dashboards (stat_rate; kurzzeitig gab es beim Netz eine Liste `power`)
  const raten = (s) => { const l = [s.stat_rate, ...((s.power || []).map((x) => x && x.stat_rate))].filter(Boolean); return l.length && l.every(da) ? l : null; };
  // Fronius-Integration von Home Assistant: je Anlage ein Gerät mit den Leistungen des Hauses
  const fr = {};
  for (const id in E) if (E[id].platform === "fronius" && E[id].device_id && tk(id) && S[id]) (fr[E[id].device_id] = fr[E[id].device_id] || {})[tk(id)] = id;
  const anlagen = Object.values(fr).filter((x) => x.power_photovoltaics || x.power_grid_import || x.power_grid);
  const ausFronius = (id) => ["fronius", "fronius_modbus"].includes(von(id));

  // Sonne
  const sol = arten("solar").filter((s) => s.stat_energy_from || s.stat_rate).map((s) => { const r0 = raten(s); return { s, id: r0 ? r0[0] : zumZaehler(s.stat_energy_from) }; });
  const anl = anlagen.filter((x) => x.power_photovoltaics).map((x) => ({ name: anlagen.length > 1 ? name(x.power_photovoltaics) : null, entity: x.power_photovoltaics }));
  const nimm = (l) => { const da2 = new Set(); F.strings = l.filter((x) => x.entity && !da2.has(x.entity) && da2.add(x.entity)); };
  const benannt = sol.map((x, i) => ({ name: x.s.name || (/mppt/i.test(x.s.stat_energy_from || x.id || "") ? `MPPT ${i + 1}` : name(x.s.stat_energy_from || x.id)), entity: x.id }));
  if (sol.length && sol.every((x) => x.id)) { nimm(benannt); F.quelle.pv = "energie"; }
  else if (anl.length) {
    nimm([...anl, ...benannt.filter((x) => x.entity && !ausFronius(x.entity))]);
    F.quelle.pv = "fronius";
    F.offen = sol.filter((x) => !x.id && !ausFronius(x.s.stat_energy_from)).map((x) => x.s.name || name(x.s.stat_energy_from));
  } else if (sol.some((x) => x.id)) { nimm(benannt); F.quelle.pv = "energie"; F.offen = sol.filter((x) => !x.id).map((x) => x.s.name || name(x.s.stat_energy_from)); }

  // Netz
  const netz = arten("grid"), nr = netz.map(raten);
  if (netz.length && nr.every(Boolean)) { F.grid = { entity: efnEin(nr.flat()) }; F.quelle.grid = "energie"; }
  else {
    const g = anlagen.filter((x) => (x.power_grid_import && x.power_grid_export) || x.power_grid);
    if (g.length === 1) { F.grid = g[0].power_grid_import && g[0].power_grid_export ? { import_entity: g[0].power_grid_import, export_entity: g[0].power_grid_export } : { entity: g[0].power_grid }; F.quelle.grid = "fronius"; }
    else if (g.length > 1) F.unklar.push("grid"); // zwei Anlagen, vielleicht am selben Netzanschluss: nicht raten
  }

  // Akku: nur, wenn es eine Quelle im Energie-Dashboard oder einen Ladestand gibt
  const ak = arten("battery"), B = {};
  const soc0 = ak.map((s) => s.stat_soc).filter(da), froSoc = Object.values(fr).map((x) => x.state_of_charge).filter(Boolean);
  const eine = (plat, re) => { const l = Object.keys(E).filter((id) => E[id].platform === plat && S[id] && re.test(id)); return l.length === 1 ? l[0] : null; };
  const modSoc = Object.keys(E).filter((id) => E[id].platform === "fronius_modbus" && ist(id, "sensor") && S[id] && at(id).device_class === "battery");
  const soc = soc0.length ? soc0 : froSoc.length ? froSoc : modSoc.length === 1 ? modSoc : efnIds(eine("byd_hvs", /^sensor\..*(state_of_charge|ladestand|ladezustand)$/));
  if (ak.length || soc.length) {
    if (soc.length) B.soc_entity = efnEin(soc);
    const br = ak.map(raten), zs = ak.map((s) => [zumZaehler(s.stat_energy_to, { nummer: true }), zumZaehler(s.stat_energy_from, { nummer: true })]);
    const fb = anlagen.filter((x) => x.power_battery_charge && x.power_battery_discharge), fp = anlagen.filter((x) => x.power_battery);
    if (ak.length && br.every(Boolean)) { B.power_entity = efnEin(br.flat()); F.quelle.battery = "energie"; }
    else if (fb.length) { B.charge_entity = efnEin(fb.map((x) => x.power_battery_charge)); B.discharge_entity = efnEin(fb.map((x) => x.power_battery_discharge)); F.quelle.battery = "fronius"; }
    else if (fp.length) { B.power_entity = efnEin(fp.map((x) => x.power_battery)); F.quelle.battery = "fronius"; }
    else if (ak.length && zs.every(([a, b]) => a && b && a !== b)) { B.charge_entity = efnEin(zs.map((x) => x[0])); B.discharge_entity = efnEin(zs.map((x) => x[1])); F.quelle.battery = "geraet"; }
    const kwh = ak.map((s) => { if (Number(s.capacity) > 0) return Number(s.capacity); const v = da(s.entity_capacity) ? parseFloat(S[s.entity_capacity].state) : NaN; return v > 0 ? (String(at(s.entity_capacity).unit_of_measurement).toLowerCase() === "wh" ? v / 1000 : v) : NaN; });
    if (kwh.length && kwh.every((v) => v > 0)) B.capacity_kwh = kwh.reduce((a, b) => a + b, 0);
    else {
      const typ = eine("byd_hvs", /battery_type$/), mod = eine("byd_hvs", /_modules$/), tue = eine("byd_hvs", /_towers$/), je = typ && /HVS/i.test(S[typ].state) ? 2.56 : typ && /HVM/i.test(S[typ].state) ? 2.76 : 0;
      const n = mod ? parseFloat(S[mod].state) * (tue ? parseFloat(S[tue].state) : 1) : NaN;
      if (je && n > 0) B.capacity_kwh = Math.round(je * n * 100) / 100;
    }
    const res = Object.keys(E).filter((id) => E[id].platform === "fronius_modbus" && ist(id, "number") && S[id] && (tk(id) === "backup_reserve" || /(notstromreserve|backup_reserve)$/.test(id)));
    if (res.length === 1) B.reserve_entity = res[0];
    F.battery = B;
  }

  // Haus: eigener Zähler, sonst der Verbrauch von Fronius – aber nur, wenn der alles sieht (eine Anlage, keine fremde Sonne)
  const haus = arten("home").map((s) => s.stat_rate).find(da), A = anlagen.length === 1 ? anlagen[0] : null;
  const ausA = (ids) => !!A && ids.length > 0 && ids.every((id) => Object.values(A).includes(id));
  const netzIds = F.grid ? efnIds(F.grid.import_entity || F.grid.entity) : [], quell = netz.map((s) => (s.power_config || {}).stat_rate_from || (s.power_config || {}).stat_rate).filter(Boolean);
  if (haus) { F.home = { entity: haus }; F.quelle.home = "energie"; }
  else if (A && A.power_load_consumed && F.strings.length && !F.offen.length && F.strings.every((x) => ausFronius(x.entity)) && (ausA(netzIds) || ausA(quell))) { F.home = { entity: A.power_load_consumed }; F.quelle.home = "fronius"; }

  // Geräte des Energie-Dashboards. `part_of`: steckt schon in einem anderen Gerät (Unterzähler) und zählt nicht doppelt
  for (const g of (prefs && prefs.device_consumption) || []) {
    const id = da(g.stat_rate) ? g.stat_rate : zumZaehler(g.stat_consumption, { aehnlich: true });
    if (id && !F.consumers.some((x) => x.entity === id)) F.consumers.push({ name: g.name || name(g.stat_consumption), entity: id, stat: g.stat_consumption, part_of: g.included_in_stat || null });
  }
  for (const g of F.consumers) if (g.part_of && !F.consumers.some((x) => x.stat === g.part_of)) g.part_of = null;

  const wx = Object.keys(S).filter((id) => ist(id, "weather") && S[id].state !== "unavailable").sort();
  F.weather = wx.find((id) => /^weather\.(forecast_|home$|zuhause$)/.test(id)) || wx[0] || null;
  const co = Object.keys(E).filter((id) => E[id].platform === "co2signal" && S[id]);
  const c1 = co.find((id) => /CO2/i.test(at(id).unit_of_measurement || "")), c2 = co.find((id) => at(id).unit_of_measurement === "%");
  if (c1) F.co2 = { entity: c1, ...(c2 ? { fossil_entity: c2 } : {}) };
  return F;
}

/* Eigene Angaben + Gefundenes = was die Karte zeigt. Eigene Angaben gewinnen immer. */
function efnWirksam(raw, F, l) {
  const c = { ...raw }, f = F || { strings: [], consumers: [], quelle: {}, unklar: [] }, T = (k) => efnText(l, k);
  const eigenPv = Array.isArray(raw.strings) && raw.strings.length > 0, einePv = !!(raw.pv && raw.pv.entity);
  if (!eigenPv) c.strings = einePv ? [{ name: T("n.pv"), entity: raw.pv.entity }] : f.strings.map((x) => ({ ...x, name: x.name || T("n.pv") }));
  if (!einePv) c.pv = null;
  const kw = raw.kwp, echt = c.strings.filter((x) => x.entity);
  if (Array.isArray(kw)) c.strings = c.strings.map((x, i) => (x.kwp == null && Number(kw[i]) > 0 ? { ...x, kwp: Number(kw[i]) } : x));
  else if (Number(kw) > 0 && echt.length === 1 && echt[0].kwp == null) c.strings = c.strings.map((x) => (x === echt[0] ? { ...x, kwp: Number(kw) } : x));
  c.kwp_total = !Array.isArray(kw) && Number(kw) > 0 ? Number(kw) : 0;
  const g = efnOhneLeere(raw.grid), eigenNetz = !!(g.entity || g.import_entity || g.export_entity);
  c.grid = eigenNetz ? g : { ...(f.grid || {}), ...g };
  if (raw.battery === false) c.battery = null;
  else {
    const b = efnOhneLeere(raw.battery), q = { ...(f.battery || {}) };
    if (b.power_entity || b.charge_entity || b.discharge_entity) for (const k of ["power_entity", "charge_entity", "discharge_entity"]) delete q[k];
    const z = { ...q, ...b };
    c.battery = z.soc_entity || z.power_entity || z.charge_entity || z.discharge_entity ? z : null;
  }
  // Der Verbrauch von Fronius passt nur zu Sonne und Netz von Fronius
  const eigen = eigenPv || einePv || eigenNetz;
  c.home = raw.home && raw.home.entity ? raw.home : raw.home === false || (Array.isArray(raw.inverters) && raw.inverters.length) ? null : f.home && !(eigen && f.quelle.home === "fronius") ? f.home : null;
  // Geräte: ohne Angabe oder mit dem Eintrag `auto` die des Energie-Dashboards; eigene Angaben zum selben Sensor ergänzen sie
  const L = raw.consumers === false ? [] : Array.isArray(raw.consumers) ? raw.consumers : ["auto"], dev = [];
  for (const x of L) for (const y of x === "auto" ? f.consumers : [x]) {
    if (!efnObj(y)) continue;
    const id = efnIds(y.entity)[0], i = id ? dev.findIndex((z) => efnIds(z.entity)[0] === id) : -1;
    if (i >= 0) dev[i] = x === "auto" ? { ...y, ...dev[i] } : { ...dev[i], ...efnOhneLeere(y) }; else dev.push({ ...y });
  }
  c.consumers = dev.filter((x) => !x.hidden);
  if (raw.weather == null) c.weather = f.weather; else if (raw.weather === false) c.weather = null;
  if (raw.co2 == null) c.co2 = f.co2; else if (raw.co2 === false) c.co2 = null;
  // Was fehlt noch? (Zeile unter dem Bild, erst nach der Suche)
  const G = c.grid || {}, A = c.battery;
  c.fehlt = !F ? [] : [!c.strings.some((x) => x.entity) && "pv", !(G.entity || (G.import_entity && G.export_entity)) && "grid",
    A && !(A.power_entity || (A.charge_entity && A.discharge_entity)) && "battery", A && !A.soc_entity && "soc"].filter(Boolean);
  c.mehrfach = f.unklar.filter((k) => c.fehlt.includes(k));
  return c;
}
// Falsch geformte Angaben gleich nennen (HA zeigt die Meldung statt der Karte, im Formular den Code-Editor)
function efnPruefen(c, l) {
  const fehler = (k, v) => { throw new Error(efnText(l, k, v)); };
  if (!efnObj(c)) fehler("err.obj", { k: "config" });
  for (const k of ["pv", "grid", "ev", "names", "colors"]) if (c[k] != null && !efnObj(c[k])) fehler("err.obj", { k });
  for (const k of ["battery", "home"]) if (c[k] != null && c[k] !== false && !efnObj(c[k])) fehler("err.obj", { k });
  if (c.design != null && !["neo2", "neo3"].includes(c.design)) fehler("err.design");
  if (c.strings != null && c.strings !== "auto" && !(Array.isArray(c.strings) && c.strings.every(efnObj))) fehler("err.list", { k: "strings" });
  if (c.consumers != null && c.consumers !== false && !(Array.isArray(c.consumers) && c.consumers.every((x) => x === "auto" || efnObj(x)))) fehler("err.list", { k: "consumers" });
}
// Einstellungen der Akku-Steuerung für das Fenster beim Antippen des Akkus: die des Pakets, wenn es die Helfer gibt
function efnSteuerung(hass) {
  try { const A = customElements.get("akku-neo-card"), x = A && A.getStubConfig && A.getStubConfig(hass); return (x && x.control) || null; } catch (e) { return null; }
}

class PvEnergieflussCard extends HTMLElement {
  // Kartenauswahl: nichts eintragen – die Karte sucht ihre Sensoren selbst
  static getStubConfig() { return {}; }
  static async getConfigElement() {
    if (!customElements.get("ha-form")) await Promise.race([customElements.whenDefined("ha-form"), new Promise((r, f) => setTimeout(() => f(new Error("ha-form")), 10000))]);
    return document.createElement("pv-energiefluss-card-editor");
  }
  getCardSize() { return 10; }
  getGridOptions() { return { columns: "full", min_columns: 6 }; }

  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._uid = "n" + Math.random().toString(36).slice(2, 8);
    this._t = {};
    this._d = {};
    this._energy = null;
    this._energyAt = 0;
    this._visible = true;
    this._raf = null;
    this._last = 0;
    this._gkey = null;
    this._warned = new Set();
    this._iconUses = new Map();
    this._order = [];
    this._devState = {};
    this._rows = [];
    this._rowsById = {};
    this._ph = { wave: 0 };
    this._rp = null; // Rückblick: { t, playing, data } – Zeitpunkt, den die Karte gerade zeigt
    this._rpData = null;
    this._live = null; // nur Neo3: Werte von jetzt, während der Rückblick eine andere Zeit zeigt
    this._hist = null;   // Stundenwerte der letzten 14 Tage: Verbrauch je Uhrzeit, kWh je 100 %, Netzanteil im Akku um Mitternacht
    this._five = null;   // 5-Minuten-Werte: Ladestand (und Verbrauch vor Mitternacht) seit Sonnenuntergang bzw. Mitternacht
    this._orig = null;   // Netzanteil im Akku je 5 Minuten: { pts: [[t, q]], q, batHomeGrid }
    this._peaks = new Map(); // Verbrauchsspitzen → Geräte (Zwischenspeicher)
  }

  setConfig(config) {
    const l = efnSprache(this._hass, config);
    efnPruefen(config, l);
    this._raw = JSON.parse(JSON.stringify(config));
    if (this._hass) { this._l = l; this._use(); }
  }
  _T(k, v) { return efnText(this._l || "en", k, v); }
  _pzl() { return this._l === "en" || this._l === "qps" ? "" : " "; } // 49 % / 49%
  /* Sensoren suchen: einmal, und solange etwas fehlt noch einmal, wenn Home Assistant neue Entitäten hat (höchstens alle 10 s) */
  async _suchen() {
    const h = this._hass;
    if (!h || this._sucht) return;
    const n = Object.keys(h.states || {}).length, fehlt = this._config && this._config.fehlt.length;
    if (this._found && !(fehlt && (h.entities !== this._fE || n !== this._fN) && Date.now() - this._fAt > 10000)) return;
    this._sucht = true; this._fE = h.entities; this._fN = n; this._fAt = Date.now();
    let prefs = null;
    try { prefs = await h.callWS({ type: "energy/get_prefs" }); } catch (e) { prefs = null; /* Energie-Dashboard nicht eingerichtet */ }
    this._prefs = prefs || { energy_sources: [], device_consumption: [] };
    const neu = efnFinden(this._hass, prefs), gleich = this._found && JSON.stringify(neu) === JSON.stringify(this._found);
    this._found = neu; this._sucht = false;
    if (!gleich) { this._energyAt = 0; this._fcAt = 0; this._use(); if (this.isConnected) this.hass = this._hass; }
  }
  _use() {
    this._uk = `${this._lang()} ${this._uhr()}`;
    const c = JSON.parse(JSON.stringify(efnWirksam(this._raw, this._found, this._l)));
    c.strings = Array.isArray(c.strings) ? c.strings : [];
    c.grid = c.grid || {};
    c.battery = c.battery || null;
    c.inverters = Array.isArray(c.inverters) ? c.inverters : [];
    c.ev = c.ev || null;
    c.consumers = Array.isArray(c.consumers) ? c.consumers : [];
    c.names = { ...Object.fromEntries(["pv", "home", "battery", "grid", "ev"].map((k) => [k, this._T("n." + k)])), ...efnOhneLeere(c.names) };
    c.colors = { ...EFN_COLORS, ...(c.colors || {}) };
    c.max_power = Number(c.max_power) || 10000;
    c.energy_today = c.energy_today !== false;
    c.sky = c.sky !== false;
    c.layout = c.layout || "auto";
    c.fill = !!c.fill;
    c.fill_margin = c.fill_margin != null ? Number(c.fill_margin) : 8;
    c.design = c.design === "neo3" ? "neo3" : "neo2";
    for (const k of EFN_NEO3) c[k] = c[k] == null ? c.design === "neo3" : c[k] !== false;
    if (!c.battery) c.battery_origin = c.night_sky = false;
    this._ansicht(c.design === "neo3");
    c.nav = Array.isArray(c.nav) ? c.nav.filter((n) => n && n.path) : [];
    c.nav_show = ["always", "never"].includes(c.nav_show) ? c.nav_show : "auto";
    if (typeof c.co2 === "string") c.co2 = { entity: c.co2 };
    c.co2 = c.co2 && c.co2.entity ? { good_below: 120, bad_above: 220, ...c.co2 } : null;
    if (typeof c.weather === "string") c.weather = { entity: c.weather };
    c.weather = c.weather && c.weather.entity ? c.weather : null;
    this._config = c;
    {
      // Neo3: anderer Akku oder andere Zähler → Verlauf neu holen; Geräte der Spitzen neu zuordnen
      const hk = JSON.stringify([c.battery && [c.battery.soc_entity, c.battery.capacity_kwh], this._prefs && this._prefs.energy_sources]);
      if (hk !== this._histKey) { this._histKey = hk; this._hist = this._five = this._prev = null; this._histAt = this._fiveAt = this._prevAt = 0; }
      this._peaks.clear();
      this._calcOrigin();
    }
    const guess = (n) => { for (const [re, ic] of EFN_GUESS) if (re.test(n || "")) return ic; return "mdi:power-plug"; };
    this._devDefs = c.consumers.map((k, i) => {
      const ents = (Array.isArray(k.entity) ? k.entity : [k.entity]).filter(Boolean);
      return {
        id: "dv" + i, name: k.name || (this._hass && ents[0] && ((this._hass.states[ents[0]] || {}).attributes || {}).friendly_name) || ents[0] || k.status_entity, entity: ents[0], entities: ents, status: k.status_entity, end: k.end_entity,
        hideOff: k.hide_off === true, part: !!k.part_of, program: k.program_entity, progress: k.progress_entity, door: k.door_entity, detail: k.detail_entity,
        warn: (Array.isArray(k.warnings) ? k.warnings : []).map((w) => (typeof w === "string" ? { entity: w } : w)).filter((w) => w && w.entity),
        warnStates: Array.isArray(k.warn_states) ? k.warn_states.map(String) : ["present", "on", "true", "problem"],
        thr: k.threshold != null ? Number(k.threshold) : 30, hold: (k.hold_s != null ? Number(k.hold_s) : 120) * 1000,
        // auto_flow: false = Dauerläufer (Netzwerkschrank, Kühlgeräte): nur im Dock, in den Fluss nur per Antippen
        autoFlow: k.auto_flow !== false, offText: k.off_text != null && k.off_text !== "" ? String(k.off_text) : null,
        info: ents[0] || k.status_entity, pin: ents[0] || k.status_entity || "dv" + i, icon: k.icon || guess(k.name),
      };
    });
    if (c.ev) this._devDefs.push({
      id: "dvEv", name: c.ev.name || c.names.ev, entity: c.ev.entity, entities: c.ev.entity ? [c.ev.entity] : [], status: c.ev.status_entity,
      mode: c.ev.mode_entity, isEv: true, planned: !c.ev.entity, thr: 20, hold: 60000, warn: [], warnStates: [],
      info: c.ev.mode_entity || c.ev.entity, pin: "ev:" + (c.ev.entity || ""), icon: c.ev.icon || "mdi:car-electric",
    });
    this._devState = {};
    this._order = [];
    this._pins = this._loadPins();
    this._skel = false;
    this._gkey = null;
    this._render();
  }

  /* Neo2 oder Neo3: Neo3 ist eine Klasse über dieser (PvEnergieflussNeo3, weiter unten). Die Karte wechselt sie bei laufendem
   * Betrieb, z. B. im Formular; ein Rückblick endet dabei, und was nur zu einer der beiden gehört, wird verworfen. */
  _ansicht(neo3) {
    const P = (neo3 ? PvEnergieflussNeo3 : PvEnergieflussCard).prototype;
    if (neo3 === this instanceof PvEnergieflussNeo3) return;
    clearTimeout(this._rpIdle); clearTimeout(this._preT);
    if (this._dragH) this._dragListen(false);
    if (this._card) this._card.classList.remove("rp");
    this._dragH = this._drag = this._rp = this._rpE = this._rpData = this._live = this._prev = this._preT = this._cam = this._pg = this._pgs = this._sky = null;
    this._rpDirty = this._rpFail = this._skyDrawn = this._fogDrawn = false;
    this._prevAt = 0; this._skyKey = this._curveSig = this._preKind = null;
    Object.setPrototypeOf(this, P);
  }
  _haelt() { return !!this._rp; } // bleibt die Zeichnung trotz neuer Größe stehen?
  // Haken für Neo3; in Neo2 ohne Wirkung
  _merken() {}
  _turn() {}
  _css() { return EFN_CSS2; }
  _auchWischen() {}

  set hass(hass) {
    this._hass = hass;
    if (!this._raw) return;
    const l = efnSprache(hass, this._raw);
    if (l !== this._l || !this._config || this._uk !== `${this._lang()} ${this._uhr()}`) { this._l = l; this._use(); } // auch bei anderem Zeitformat im Profil
    this._suchen();
    const c = this._config;
    this._readTargets();
    this._merken();
    this._evalDevices();
    if (!this._G) this._render();
    else this._checkShift();
    if (this._dlg && this._dlg.open && this._dlgCard) this._dlgCard.hass = hass;
    if (c.energy_today) this._fetchEnergy();
    if (c.energy_today && c.sky && c.day_curve !== false) this._fetchForecast();
    if (this._rp) this._fetchReplay();
    this._fetchNeo3();
    this._paintSlow();
    this._kick();
  }

  connectedCallback() {
    if (!this._ro) { this._ro = new ResizeObserver(() => this._render()); this._ro.observe(this); if (this._stage) this._ro.observe(this._stage); }
    if (!this._onWin) {
      this._onWin = () => { clearTimeout(this._winT); this._winT = setTimeout(() => this._render(), 120); };
      window.addEventListener("resize", this._onWin);
      if (window.visualViewport) window.visualViewport.addEventListener("resize", this._onWin);
    }
    if (!this._io && "IntersectionObserver" in window) {
      this._io = new IntersectionObserver((en) => { this._visible = en.some((e) => e.isIntersecting); this._kick(); });
      this._io.observe(this);
    }
    this._onVis = () => this._kick();
    document.addEventListener("visibilitychange", this._onVis);
    this._render();
    this._retryIcons();
    this._kick();
  }

  disconnectedCallback() {
    if (this._ro) { this._ro.disconnect(); this._ro = null; }
    if (this._onWin) {
      window.removeEventListener("resize", this._onWin);
      if (window.visualViewport) window.visualViewport.removeEventListener("resize", this._onWin);
      this._onWin = null;
    }
    if (this._io) { this._io.disconnect(); this._io = null; }
    document.removeEventListener("visibilitychange", this._onVis);
    if (this._raf) cancelAnimationFrame(this._raf);
    this._raf = null;
    // Ansicht verlassen: beim Zurückkommen wieder „jetzt“
    clearTimeout(this._rpIdle);
    this._rp = null;
    this._rpE = null;
    this._cam = null;
    this._drag = null;
    if (this._dragH) this._dragListen(false);
    if (this._card) this._card.classList.remove("rp");
  }

  /* ---------- Werte lesen (aus energiefluss-card) ---------- */
  // Im Rückblick liefern die zeitabhängigen Entitäten ihren Stand zur Rückblick-Zeit, alle übrigen (z. B. Warnungen) den aktuellen
  _state(id) {
    if (!id || !this._hass) return undefined;
    const rp = this._rp;
    if (rp && rp.data && rp.data.ids.has(id)) return this._rpState(id, rp.t);
    return this._hass.states[id];
  }
  _now() { return this._rp ? this._rp.t : Date.now(); }
  _lang() { const h = this._hass; return (h && ((h.locale && h.locale.language) || h.language)) || "de"; }
  _fmtState(id) {
    const s = this._state(id);
    if (!s || ["unknown", "unavailable", ""].includes(s.state)) return null;
    try { if (this._hass.formatEntityState) { const t = this._hass.formatEntityState(s); if (t && t !== s.state) return t; } } catch (e) { /* ältere HA */ }
    return efnPretty(s.state, this._l);
  }
  _devPower(def) {
    if (!def.entities || def.entities.length < 2) return this._num(def.entity);
    let s = null;
    for (const e of def.entities) { const v = this._num(e); if (v != null) s = (s || 0) + v; }
    return s;
  }
  // Summe mehrerer Leistungen (z. B. zwei Akkus); fehlt eine, gibt es keine Summe
  _sumP(x) { const l = efnIds(x); if (!l.length) return null; let s = 0; for (const id of l) { const v = this._num(id); if (v == null) return null; s += v; } return s; }
  _num(id, { power = true } = {}) {
    if (!id) return null;
    const s = this._state(id);
    if (!s) { this._missing(id); return null; }
    const v = parseFloat(s.state);
    if (!isFinite(v)) return null;
    if (!power) return v;
    const u = String(s.attributes.unit_of_measurement || "").toLowerCase();
    return u === "kw" ? v * 1000 : u === "mw" ? v * 1e6 : v;
  }
  /* Ladestand eines Akkus für die Anzeige → { v, d }, d = Nachkommastellen. Regel und Merker sind die der Akku-Karten (EFN_LST),
   * damit überall dieselbe Zahl steht. Gerechnet, gefüllt und gezeichnet wird weiter mit dem Sensor selbst (t.soc).
   * Rückblick: Wert aus der Statistik; eine Kommastelle nur, wenn der Sensor selbst Zehntel liefert. */
  _socZeige(id) {
    const v = this._num(id, { power: false }), h = this._hass, n = this._config.battery.soc_decimals;
    if (v == null) return null;
    const byd = efnByd(h, id);
    if (!this._rp) return EFN_LST.zeige({ h, id, u: byd ? null : id }, n);
    const f = EFN_LST.stellen(n);
    return { v, d: f != null ? f : EFN_LST.zehntel(h, id, byd) ? 1 : 0 };
  }
  _missing(id) {
    if (this._warned.has(id)) return;
    this._warned.add(id);
    console.warn(`[pv-energiefluss-card] Entität nicht gefunden: ${id}`);
  }
  _sl() { return this._config.strings; }
  // Modulleistung zusammen (kWp): Summe der Strings, sonst die eine Angabe für die ganze Anlage
  // Gesamt nur, wenn jeder String mit Sensor seine kWp hat – sonst stünde die ganze Leistung gegen einen Teil der Module
  _kwTot() { const l = this._sl().filter((s) => s.entity); return (l.length && l.every((s) => Number(s.kwp) > 0) ? l.reduce((a, s) => a + Number(s.kwp), 0) : 0) || this._config.kwp_total || 0; }

  _readTargets() {
    const c = this._config;
    if (!c || !this._hass) return;
    const t = {}, ok = {};
    const SL = this._sl();
    const sv = SL.map((s) => (s.entity ? this._num(s.entity) : 0));
    ok.strings = sv.map((v) => v != null);
    t.strings = sv.map((v) => Math.max(0, v || 0));
    if (c.pv && c.pv.entity) { const v = this._num(c.pv.entity); ok.pv = v != null; t.pv = Math.max(0, v || 0); }
    else { ok.pv = ok.strings.some((x, i) => x && SL[i].entity); t.pv = t.strings.reduce((a, b) => a + b, 0); }
    // ein Sensor (+ = Bezug) oder zwei (Bezug und Einspeisung, beide positiv)
    let grid = null;
    if (c.grid.entity) grid = this._sumP(c.grid.entity);
    else if (c.grid.import_entity && c.grid.export_entity) { const a = this._sumP(c.grid.import_entity), b = this._sumP(c.grid.export_entity); grid = a == null || b == null ? null : Math.abs(a) - Math.abs(b); }
    ok.grid = grid != null;
    grid = grid || 0;
    if (c.grid.invert) grid = -grid;
    t.grid = grid; // + = Bezug
    let bat = 0;
    ok.bat = true;
    if (c.battery) {
      if (c.battery.power_entity) {
        const v = this._sumP(c.battery.power_entity);
        ok.bat = v != null;
        bat = (v || 0) * (c.battery.invert ? -1 : 1); // + = Entladen
      } else {
        const dv = this._sumP(c.battery.discharge_entity), cv = this._sumP(c.battery.charge_entity);
        ok.bat = dv != null && cv != null;
        bat = Math.abs(dv || 0) - Math.abs(cv || 0);
      }
      const mittel = (l) => (l.length ? l.reduce((a, b) => a + b, 0) / l.length : null), ids = efnIds(c.battery.soc_entity); // mehrere Akkus: Mittel
      t.soc = mittel(ids.map((id) => this._num(id, { power: false })).filter((v) => v != null));
      const zg = ids.map((id) => this._socZeige(id)).filter(Boolean); // angezeigte Zahl und ihre Nachkommastellen
      t.socA = mittel(zg.map((x) => x.v));
      t.socD = Math.max(0, ...zg.map((x) => x.d));
      t.reserve = c.battery.reserve_entity ? this._num(c.battery.reserve_entity, { power: false }) : (c.battery.reserve ?? null);
    }
    t.bat = bat;
    if (c.home && c.home.entity) {
      const v = this._num(c.home.entity);
      ok.home = v != null;
      t.home = Math.abs(v || 0); // Fronius meldet den Verbrauch auch negativ (power_load)
    } else if (c.inverters.length) {
      let sum = 0, invOk = true;
      c.inverters.forEach((inv, i) => {
        const v = this._num(inv.entity);
        const optional = inv.optional != null ? inv.optional : i > 0;
        if (v == null && !optional) invOk = false;
        sum += v || 0;
      });
      ok.home = ok.grid && invOk;
      t.home = Math.max(0, grid + sum);
    } else {
      ok.home = ok.grid && ok.pv && ok.bat;
      t.home = Math.max(0, t.pv + grid + bat);
    }
    t.ok = ok;
    t.ev = c.ev && c.ev.entity ? Math.max(0, this._num(c.ev.entity) || 0) : null;
    const sun = this._state(c.sun_entity || "sun.sun");
    t.elev = sun && sun.attributes && isFinite(sun.attributes.elevation) ? sun.attributes.elevation : null;
    if (this._rp) t.elev = this._rpElev(this._rp.t);
    this._t = t;
    if (!this._d.strings || this._d.strings.length !== t.strings.length) this._d = JSON.parse(JSON.stringify(t));
  }

  /* Leistung auf Flüsse aufteilen.
   * Gemessener Netzbezug geht ins Haus (außer der Akku lädt mehr, als die Sonne übrig hat – dann lädt er aus dem Netz).
   * Einspeisung kommt zuerst von der Sonne. Den Rest des Hauses deckt die Sonne, dann der Akku; übrige Sonne lädt den Akku.
   * Bis 0.1.1 kam der Netzbezug zuletzt dran: Weil Sonne und Akku als Gleichstrom (vor den Wechselrichter-
   * Verlusten) gemessen werden, deckten sie das Haus rechnerisch schon ganz, und kleiner Bezug erschien nicht. */
  _flows(d) {
    const load = Math.max(0, d.home), pv = Math.max(0, d.pv);
    const imp = Math.max(0, d.grid), exp = Math.max(0, -d.grid);
    const dis = Math.max(0, d.bat), chg = Math.max(0, -d.bat);
    const gridBat = Math.min(imp, Math.max(0, chg - Math.max(0, pv - load)));
    const gridHome = Math.min(imp - gridBat, load);
    // Einspeisung kommt zuerst von der Sonne (entlädt der Akku dabei, ist kleine Einspeisung nur Regelspiel)
    const pvGrid = Math.min(pv, exp);
    let need = load - gridHome;
    const pvHome = Math.min(pv - pvGrid, need); need -= pvHome;
    const batHome = Math.min(dis, need);
    const pvBat = Math.min(Math.max(0, pv - pvGrid - pvHome), Math.max(0, chg - gridBat));
    const batGrid = Math.min(Math.max(0, dis - batHome), Math.max(0, exp - pvGrid));
    return { imp, exp, dis, chg, pvHome, batHome, gridHome, pvBat, pvGrid, batGrid, gridBat };
  }

  /* ---------- Heutige Energie aus der HA-Statistik (Energie-Einstellungen) ---------- */
  async _fetchEnergy() {
    const now = Date.now();
    if (this._energyBusy || now - this._energyAt < 5 * 60 * 1000) return;
    this._energyBusy = true;
    this._energyAt = now;
    try {
      const ids = await this._energyIds();
      const all = [...new Set(Object.values(ids).flat().filter(Boolean))];
      const res = {};
      await Promise.all(all.map((id) => this._hass.callWS({
        type: "recorder/statistic_during_period", statistic_id: id,
        calendar: { period: "day" }, types: ["change"], units: { energy: "kWh" },
      }).then((r) => { res[id] = r && isFinite(r.change) ? r.change : 0; }).catch(() => { res[id] = null; })));
      const sum = (k) => ids[k].reduce((a, id) => a + (res[id] || 0), 0);
      const e = { pv: sum("pv"), imp: sum("imp"), exp: sum("exp"), bin: sum("bin"), bout: sum("bout") };
      e.home = Math.max(0, e.pv + e.imp + e.bout - e.exp - e.bin);
      e.has = { pv: ids.pv.length > 0, grid: ids.imp.length > 0, bat: ids.bin.length > 0 };
      try { e.split = await this._fetchSplit(ids, e); } catch (err) { e.split = null; }
      this._energy = e;
      this._calcOrigin();
      this._paintSlow();
    } catch (err) {
      console.warn("[pv-energiefluss-card] Tagesenergie nicht verfügbar", err);
    } finally {
      this._energyBusy = false;
    }
  }
  /* Wohin ging der Sonnenstrom, woher kam der Hausstrom? Je 5 Minuten nach derselben Regel wie der Fluss
   * (Sonne zuerst ins Haus, dann Akku, dann Netz) und aufsummiert – aus Tagessummen allein lässt sich das nicht
   * trennen (z. B. Akku nachts aus dem Netz geladen). Der laufende Abschnitt bis jetzt kommt aus dem Tageswert. */
  async _fetchSplit(ids, e) {
    const mid = new Date(Date.now()); mid.setHours(0, 0, 0, 0);
    const all = [...new Set(Object.values(ids).flat())];
    const st = await this._hass.callWS({ type: "recorder/statistics_during_period", start_time: mid.toISOString(), statistic_ids: all,
      period: "5minute", types: ["change"], units: { energy: "kWh" } });
    const slot = new Map();
    const get = (t) => { let o = slot.get(t); if (!o) slot.set(t, (o = { pv: 0, imp: 0, exp: 0, bin: 0, bout: 0 })); return o; };
    for (const k of ["pv", "imp", "exp", "bin", "bout"]) for (const sid of ids[k]) for (const r of (st && st[sid]) || []) get(r.start)[k] += r.change || 0;
    if (!slot.size) return null;
    const acc = { pvHome: 0, pvBat: 0, pvGrid: 0, batHome: 0, gridHome: 0, gridBat: 0, batGrid: 0 }, sum = { pv: 0, imp: 0, exp: 0, bin: 0, bout: 0 };
    const add = (o) => {
      const home = Math.max(0, o.pv + o.imp + o.bout - o.exp - o.bin);
      const f = this._flows({ home, pv: o.pv, grid: o.imp - o.exp, bat: o.bout - o.bin });
      for (const k in acc) acc[k] += f[k];
      return f;
    };
    const flo = new Map();
    for (const [t, o] of slot) { flo.set(t, add(o)); for (const k in sum) sum[k] += o[k]; }
    const rest = {};
    for (const k in sum) rest[k] = Math.max(0, (e[k] || 0) - sum[k]);
    add(rest);
    // Tageskurve: Leistung je 5 Minuten (kWh × 12 = kW), Punkt in der Mitte des Abschnitts.
    // o/f = Energie und Aufteilung des Abschnitts (für den Rückblick „bis HH:MM“)
    e.curve = [...slot.entries()].map(([t, o]) => [typeof t === "number" ? t : Date.parse(t), o, flo.get(t)]).filter((x) => isFinite(x[0])).sort((a, b) => a[0] - b[0])
      .map(([t, o, f]) => ({ t: t + 150000, pv: o.pv * 12000, home: Math.max(0, o.pv + o.imp + o.bout - o.exp - o.bin) * 12000, o, f }));
    e.curveV = Date.now();
    return acc;
  }

  /* Solarprognose aus den Energie-Einstellungen (z. B. Forecast.Solar je Fläche), alle 30 Minuten.
   * wh_hours: Zeitpunkt = Beginn des Abschnitts, Wert = Wh bis zum nächsten Zeitpunkt. */
  async _fetchForecast() {
    const now = Date.now();
    if (this._fcBusy || now - (this._fcAt || 0) < 30 * 60 * 1000) return;
    this._fcBusy = true;
    this._fcAt = now;
    try {
      await this._energyIds();
      const want = new Set();
      for (const s of this._prefs.energy_sources || []) if (s.type === "solar") (s.config_entry_solar_forecast || []).forEach((id) => want.add(id));
      if (!want.size) { this._fcData = null; return; }
      const res = await this._hass.callWS({ type: "energy/solar_forecast" });
      // je Solarquelle der Energie-Einstellungen: MPPT-/Modul-Nummer und ihre Prognose-Einträge (für die Soll-Marke je String)
      const tok = (id) => { const m = /(?:mppt|string|module|modul|pv)[_ ]?(?:module_|modul_)?(\d+)/i.exec(id || ""); return m ? m[1] : null; };
      this._fcSrc = (this._prefs.energy_sources || []).filter((x) => x.type === "solar").map((x) => ({ tok: tok(x.stat_energy_from), ids: x.config_entry_solar_forecast || [] }));
      const segs = [];
      for (const id of want) {
        const wh = res && res[id] && res[id].wh_hours;
        if (!wh) continue;
        const ks = Object.keys(wh).map((k) => [Date.parse(k), Number(wh[k]) || 0]).filter((x) => isFinite(x[0])).sort((a, b) => a[0] - b[0]);
        ks.forEach(([t0, v], i) => {
          let dur = i + 1 < ks.length ? ks[i + 1][0] - t0 : 0;
          const prev = i > 0 ? t0 - ks[i - 1][0] : 3600e3;
          if (!dur || dur > 2 * 3600e3) dur = Math.min(prev, 3600e3); // letzter Abschnitt des Tages
          segs.push({ t0, t1: t0 + dur, w: v / (dur / 3600e3), wh: v, id });
        });
      }
      this._fcData = segs.length ? { segs, v: now } : null;
    } catch (err) {
      console.warn("[pv-energiefluss-card] Solarprognose nicht verfügbar", err);
    } finally {
      this._fcBusy = false;
      this._paintCurve();
    }
  }
  _fcAt_(t, ids) { let w = 0; for (const s of this._fcData.segs) if (t >= s.t0 && t < s.t1 && (!ids || ids.includes(s.id))) w += s.w; return w; }

  /* Soll-Leistung je String laut Prognose, jetzt (höchstens alle 30 s neu). Zuordnung String ↔ Solarquelle über die
   * MPPT-/Modul-Nummer, sonst über die Reihenfolge. Teilen sich Quellen einen Prognose-Eintrag oder passt nichts,
   * wird die Gesamtprognose nach kWp aufgeteilt. */
  _expect() {
    if (!this._fcData) return null;
    const now = this._now(), rp = !!this._rp;
    if (!rp && this._exp && now - this._exp.at < 30000 && now >= this._exp.at && this._exp.v === this._fcData.v) return this._exp.w;
    if (rp && this._expRp && this._expRp.at === now && this._expRp.v === this._fcData.v) return this._expRp.w;
    const SL = this._sl(), src = this._fcSrc || [];
    const tok = (id) => { const m = /(?:mppt|string|module|modul|pv)[_ ]?(?:module_|modul_)?(\d+)/i.exec(id || ""); return m ? m[1] : null; };
    const real = SL.map((s, i) => [s, i]).filter(([s]) => s.entity);
    const used = src.flatMap((x) => x.ids), shared = used.length !== new Set(used).size;
    let map = null;
    if (!shared && src.length) {
      map = real.map(([s], k) => src.find((x) => x.tok != null && x.tok === tok(s.entity)) || (src.length === real.length ? src[k] : null));
      if (map.some((x) => !x || !x.ids.length)) map = null;
    }
    const w = SL.map(() => null);
    if (map) real.forEach(([, i], k) => { w[i] = this._fcAt_(now, map[k].ids); });
    else {
      const kw = real.reduce((a, [s]) => a + (Number(s.kwp) || 0), 0), tot = this._fcAt_(now);
      if (kw) real.forEach(([s, i]) => { w[i] = (tot * (Number(s.kwp) || 0)) / kw; });
    }
    if (rp) this._expRp = { at: now, v: this._fcData.v, w };
    else this._exp = { at: now, v: this._fcData.v, w };
    return w;
  }
  async _energyIds() {
    if (!this._prefs) this._prefs = await this._hass.callWS({ type: "energy/get_prefs" });
    const ids = { pv: [], imp: [], exp: [], bin: [], bout: [] };
    for (const s of this._prefs.energy_sources || []) {
      if (s.type === "solar") ids.pv.push(s.stat_energy_from);
      // Akku: gesamt, oder (neuere HA) je Richtung getrennt gezählt
      if (s.type === "battery") { ids.bout.push(s.stat_energy_from, s.stat_energy_to_home, s.stat_energy_to_grid); ids.bin.push(s.stat_energy_to, s.stat_energy_from_grid, s.stat_energy_from_solar); }
      if (s.type === "grid") {
        if (s.stat_energy_from) ids.imp.push(s.stat_energy_from);
        if (s.stat_energy_to) ids.exp.push(s.stat_energy_to);
        (s.flow_from || []).forEach((f) => ids.imp.push(f.stat_energy_from));
        (s.flow_to || []).forEach((f) => ids.exp.push(f.stat_energy_to));
      }
    }
    for (const k in ids) ids[k] = ids[k].filter(Boolean);
    return ids;
  }

  /* ---------- Rückblick: der heutige Tag aus der HA-Statistik ----------
   * Zahlen (Leistung, Ladestand, CO₂ …): 5-Minuten-Mittelwerte, dazwischen linear, nach dem letzten Abschnitt bis zum
   * aktuellen Wert. Alles ohne Statistik (Gerätezustand, Programm, Endzeit, Reserve …): Verlauf, als Treppe.
   * Wetter: Verlauf mit Attributen (Temperatur). Geholt beim ersten Wischen, danach höchstens alle 2 Minuten neu. */
  _rpIds() {
    const c = this._config, num = new Set(), hist = new Set();
    const add = (set, x) => { for (const id of efnIds(x)) if (id.includes(".")) set.add(id); };
    for (const s of this._sl()) add(num, s.entity);
    if (c.pv) add(num, c.pv.entity);
    for (const k of ["entity", "import_entity", "export_entity"]) add(num, c.grid[k]);
    if (c.battery) for (const k of ["power_entity", "charge_entity", "discharge_entity", "soc_entity", "reserve_entity"]) add(num, c.battery[k]);
    if (c.home) add(num, c.home.entity);
    for (const inv of c.inverters) add(num, inv && inv.entity);
    if (c.co2) { add(num, c.co2.entity); add(num, c.co2.fossil_entity); }
    for (const d of this._devDefs) {
      for (const e of d.entities || []) add(num, e);
      for (const k of ["status", "end", "program", "progress", "door", "detail", "mode"]) add(hist, d[k]);
    }
    for (const id of num) hist.delete(id);
    return { num: [...num], hist: [...hist] };
  }
  // quiet (Neo3): vorab geholt – klappt es nicht, meldet es sich erst beim Bedienen
  async _fetchReplay(quiet = false) {
    const now = Date.now(), art = this._config.design;
    if (this._rpBusy || !this._hass || (this._rpToday() && now - this._rpData.at < 120000)) return;
    this._rpBusy = true;
    try {
      const h = this._hass, c = this._config;
      const von = this._rpVon(now), iso = new Date(von).toISOString();
      const { num, hist } = this._rpIds();
      const st = num.length ? await h.callWS({ type: "recorder/statistics_during_period", start_time: iso, statistic_ids: num,
        period: "5minute", types: ["mean"], units: { power: "W" } }) : {};
      const mean = new Map(), more = [...hist];
      for (const id of num) {
        const pts = ((st && st[id]) || []).map((r) => [(typeof r.start === "number" ? r.start : Date.parse(r.start)) + 150000, r.mean])
          .filter((p) => isFinite(p[0]) && p[1] != null && isFinite(p[1])).sort((a, b) => a[0] - b[0]);
        if (pts.length) mean.set(id, pts); else more.push(id);
      }
      const hq = (ids, attrs) => (ids.length ? h.callWS({ type: "history/history_during_period", start_time: iso, entity_ids: ids,
        minimal_response: !attrs, no_attributes: !attrs, significant_changes_only: false }) : Promise.resolve({}));
      const wxId = c.weather && c.weather.entity;
      const [hs, wx] = await Promise.all([hq(more, false), wxId ? hq([wxId], true) : Promise.resolve({})]);
      // Verlauf: [Zeit ms, Zustand, Attribute] – kurze (s/a/lu) und lange Form (state/attributes/last_updated)
      const steps = (arr) => {
        let a = null;
        return (arr || []).map((x) => {
          const t = x.lu != null ? x.lu * 1000 : Date.parse(x.last_updated || x.last_changed);
          if (x.a || x.attributes) a = x.a || x.attributes;
          return [t, x.s != null ? x.s : x.state, a];
        }).filter((x) => isFinite(x[0]) && x[1] != null);
      };
      const step = new Map();
      for (const id of more) step.set(id, steps(hs && hs[id]));
      if (wxId) step.set(wxId, steps(wx && wx[wxId]));
      if (art !== this._config.design) return; // inzwischen auf die andere Ansicht umgestellt
      this._rpData = { at: now, mid: von, mean, step, ids: new Set([...mean.keys(), ...step.keys()]) };
      this._rpFail = false;
    } catch (err) {
      if (!quiet) console.warn("[pv-energiefluss-card] Rückblick: Verlauf nicht verfügbar", err);
      this._rpData = null;
      this._rpFail = true;
    } finally {
      this._rpBusy = false;
      if (this._rp) { this._rp.data = this._rpData; this._rpDirty = true; this._kick(); }
    }
  }
  _rpVon(now) { return this._midnight(now); } // ab wann der Verlauf gebraucht wird
  // Stand einer Entität zur Zeit t (als HA-Zustand, damit _num, formatEntityState usw. unverändert funktionieren)
  _rpState(id, t) {
    const D = this._rp.data, live = this._hass.states[id] || { entity_id: id, state: "unknown", attributes: {} };
    const la = live.attributes || {};
    const m = D.mean.get(id);
    if (m) {
      const power = /^(m?w|kw)$/i.test(String(la.unit_of_measurement || ""));
      let v;
      let i = -1, lo = 0, hi = m.length - 1;
      while (lo <= hi) { const k = (lo + hi) >> 1; if (m[k][0] <= t) { i = k; lo = k + 1; } else hi = k - 1; }
      if (i < 0) {
        if (m[0][0] - t > 15 * 60e3) return { ...live, entity_id: id, state: "unknown" }; // den Sensor gab es noch nicht: kein erfundener Wert
        v = m[0][1];
      }
      else if (i < m.length - 1) {
        const [t0, v0] = m[i], [t1, v1] = m[i + 1];
        v = t1 - t0 > 15 * 60e3 ? v0 : v0 + ((v1 - v0) * (t - t0)) / (t1 - t0); // Lücken (HA aus) nicht überbrücken
      } else {
        // nach dem letzten Abschnitt (bis ~10 min alt): zum aktuellen Wert hin
        const [t0, v0] = m[i], now = Date.now();
        let lv = parseFloat(live.state);
        if (power && isFinite(lv)) { const u = String(la.unit_of_measurement).toLowerCase(); lv *= u === "kw" ? 1000 : u === "mw" ? 1e6 : 1; }
        v = isFinite(lv) && now > t0 ? v0 + (lv - v0) * efnClamp((t - t0) / (now - t0), 0, 1) : v0;
      }
      return { ...live, entity_id: id, state: String(v), attributes: power ? { ...la, unit_of_measurement: "W" } : la };
    }
    const s = D.step.get(id);
    if (s && s.length && s[0][0] - t <= 15 * 60e3) {
      let e = s[0];
      for (const x of s) { if (x[0] <= t) e = x; else break; }
      return { ...live, entity_id: id, state: String(e[1]), attributes: e[2] ? { ...la, ...e[2] } : la };
    }
    return { ...live, entity_id: id, state: "unknown" };
  }
  // Sonnenhöhe zur Rückblick-Zeit, genähert (für Himmelsfarbe, Sterne, Tag/Nacht)
  _rpElev(t) {
    const dt = this._dayTimes(), cfg = (this._hass && this._hass.config) || {};
    if (!dt || dt.set <= dt.rise) return null;
    const lat = isFinite(cfg.latitude) ? cfg.latitude : 48;
    const d = new Date(t), doy = Math.round((d - new Date(d.getFullYear(), 0, 0)) / 864e5);
    const decl = 23.44 * Math.sin((2 * Math.PI * (284 + doy)) / 365);
    const emax = Math.max(5, 90 - Math.abs(lat - decl));
    if (t >= dt.rise && t <= dt.set) return emax * Math.sin((Math.PI * (t - dt.rise)) / (dt.set - dt.rise));
    return -Math.min(40, ((t < dt.rise ? dt.rise - t : t - dt.set) / 3600e3) * 11);
  }
  // Energie von Mitternacht bis t (aus den 5-Minuten-Abschnitten der Tageskurve)
  _energyUpTo(t) {
    const e = this._energy;
    if (!e || !e.curve || !e.curve.length || !e.curve[0].o) return null;
    const r = { pv: 0, imp: 0, exp: 0, bin: 0, bout: 0 }, sp = { pvHome: 0, pvBat: 0, pvGrid: 0, batHome: 0, gridHome: 0, gridBat: 0, batGrid: 0 };
    let bg = 0;
    for (const p of e.curve) {
      const k = efnClamp((t - (p.t - 150000)) / 300000, 0, 1);
      if (k <= 0) break;
      for (const x in r) r[x] += (p.o[x] || 0) * k;
      for (const x in sp) sp[x] += (p.f[x] || 0) * k;
      if (this._orig) bg += (p.f.batHome || 0) * k * this._qAt(p.t);
    }
    if (this._orig) sp.batHomeGrid = bg;
    r.home = Math.max(0, r.pv + r.imp + r.bout - r.exp - r.bin);
    r.has = e.has;
    r.split = sp;
    return r;
  }
  /* ---------- Neo3: Akku-Herkunft, Nachthimmel, Spitzen – Daten ----------
   * Alles aus der HA-Statistik der Energie-Einstellungen und des Ladestands, nur lesend.
   * _hist (alle 30 min): Stundenwerte der letzten 14 Tage – eine kleine Abfrage.
   * _five (alle 5 min):  Ladestand je 5 Minuten seit Mitternacht bzw. nachts seit Sonnenuntergang. */
  _fetchNeo3() {
    const c = this._config, now = Date.now();
    if (!c.battery || !c.battery.soc_entity || !(c.battery_origin || c.night_sky)) return;
    if (!this._histBusy && (now - (this._histAt || 0) > 30 * 60e3 || (this._hist && this._hist.mid !== this._midnight()))) this._fetchHist();
    if (!this._fiveBusy && now - (this._fiveAt || 0) > 5 * 60e3) this._fetchFive();
  }
  _midnight(t = Date.now()) { const d = new Date(t); d.setHours(0, 0, 0, 0); return d.getTime(); }
  _slots(st, ids) {
    const m = new Map();
    for (const k of ["pv", "imp", "exp", "bin", "bout"]) for (const id of ids[k]) for (const r of (st && st[id]) || []) {
      const t = typeof r.start === "number" ? r.start : Date.parse(r.start);
      let o = m.get(t); if (!o) m.set(t, (o = { pv: 0, imp: 0, exp: 0, bin: 0, bout: 0 }));
      o[k] += Math.max(0, r.change || 0);
    }
    return [...m.entries()].sort((a, b) => a[0] - b[0]);
  }
  // Mittelwerte je Abschnitt; mehrere Akkus: Mittel der Ladestände, wo alle einen Wert haben (wie bei den Werten von jetzt)
  _means(st, id) {
    const [L, ...R] = efnIds(id).map((x) => ((st && st[x]) || []).filter((r) => r.mean != null).map((r) => [typeof r.start === "number" ? r.start : Date.parse(r.start), r.mean]));
    if (!R.length) return L || [];
    const M = R.map((A) => new Map(A));
    return L.filter((p) => M.every((m) => m.has(p[0]))).map(([t, v]) => [t, M.reduce((a, m) => a + m.get(t), v) / (M.length + 1)]);
  }
  async _fetchHist() {
    this._histBusy = true;
    this._histAt = Date.now();
    const hk = this._histKey;
    try {
      const ids = await this._energyIds(), sid = this._config.battery.soc_entity, mid = this._midnight();
      const from = new Date(Date.now() - 14 * 864e5); from.setMinutes(0, 0, 0);
      const q = (list, types, units) => this._hass.callWS({ type: "recorder/statistics_during_period", start_time: from.toISOString(), period: "hour", statistic_ids: list, types, ...(units ? { units } : {}) });
      const list = [...new Set(Object.values(ids).flat())], cap = Number(this._config.battery.capacity_kwh) || 0;
      const [st, sc] = await Promise.all([list.length ? q(list, ["change"], { energy: "kWh" }) : {}, q(efnIds(sid), ["mean"])]);
      if (hk !== this._histKey) return; // inzwischen anders eingestellt
      const slots = this._slots(st, ids), soc = new Map(this._means(sc, sid));
      /* „Reicht bis“ in der Nacht: wie in der Akku-Steuerung – Median des Verbrauchs je Uhrzeit über 14 Tage; kWh je 100 % aus
       * Stunden, in denen der Akku das Haus allein versorgt hat. So nennen beide Seiten dieselbe Uhrzeit. */
      const per = Array.from({ length: 24 }, () => []);
      let sl = 0, ss = 0;
      for (const [t, o] of slots) {
        const load = Math.max(0, o.pv + o.imp + o.bout - o.exp - o.bin);
        per[new Date(t).getHours()].push(load);
        const a = soc.get(t), b = soc.get(t + 3600e3);
        if (o.pv < 0.01 && o.bin < 0.01 && load > 0.1 && o.bout >= 0.8 * load && a != null && b != null && a > b && b > 10) { sl += load; ss += a - b; }
      }
      const med = (v) => { const x = [...v].sort((p, r) => p - r), n = x.length; return n ? (n % 2 ? x[(n - 1) / 2] : (x[n / 2 - 1] + x[n / 2]) / 2) : null; };
      const voll = ids.imp.length && ids.bin.length && ids.bout.length; // ohne Zähler von Netz und Akku wäre der Verbrauch zu klein
      const prof = per.map((v) => (voll ? med(v) : null));
      const k100 = ss >= 20 ? (100 * sl) / ss : cap || null;
      /* Akku-Herkunft bis Mitternacht: Der Inhalt (Ladestand × Kapazität) ist eine Mischung. Entladen ändert die Mischung nicht,
       * Laden mischt Sonne oder Netz dazu. Der Anfang (vor 14 Tagen) ist unbekannt – ist davon noch viel übrig, zeigt die Karte nichts. */
      let m = { q: 0, u: 1 }, prev = null;
      const track = []; // letzte zwei Tage je Stunde, für den Rückblick vor Mitternacht (Neo3)
      if (k100) for (const [t, o] of slots) {
        if (t >= mid) break;
        const s1 = soc.get(t);
        m = this._mixStep(m, prev != null ? prev : s1, o, k100);
        if (s1 != null) prev = s1;
        if (t > mid - 2 * 864e5 && m.u <= 0.15) track.push([t + 3600e3, m.q]);
      }
      this._hist = { mid, track, prof: prof.every((v) => v != null) ? prof : null, k100, q: m.q, u: m.u, soc: prev };
    } catch (err) {
      console.warn("[pv-energiefluss-card] Stundenwerte nicht verfügbar", err);
    } finally {
      this._histBusy = false;
      this._calcOrigin();
      this._curveSig = null;
      this._paintSlow();
    }
  }
  // Ein Abschnitt: soc = Ladestand davor (%), o = Energie des Abschnitts (kWh); q = Netzanteil, u = noch unbekannter Anteil
  _mixStep(m, soc, o, k100) {
    const net = o.bin - o.bout;
    if (!(net > 0) || soc == null) return m;
    const home = Math.max(0, o.pv + o.imp + o.bout - o.exp - o.bin);
    const gb = this._flows({ home, pv: o.pv, grid: o.imp - o.exp, bat: -net }).gridBat;
    const E = Math.max(0, (soc / 100) * k100), sum = E + net;
    return { q: efnClamp((m.q * E + gb) / sum, 0, 1), u: (m.u * E) / sum };
  }
  async _fetchFive() {
    this._fiveBusy = true;
    this._fiveAt = Date.now();
    const hk = this._histKey;
    try {
      const ids = await this._energyIds(), sid = this._config.battery.soc_entity, mid = this._midnight();
      const nt = this._nightNow(true), from = nt && nt.a < mid ? nt.a : mid;
      const st = await this._hass.callWS({ type: "recorder/statistics_during_period", start_time: new Date(from).toISOString(), period: "5minute",
        statistic_ids: [...new Set([...efnIds(sid), ...(from < mid ? Object.values(ids).flat() : [])])], types: ["mean", "change"], units: { energy: "kWh" } });
      if (hk !== this._histKey) return;
      const soc = this._means(st, sid);
      const home = from < mid ? this._slots(st, ids).filter(([t]) => t < mid).map(([t, o]) => ({ t: t + 150e3, home: Math.max(0, o.pv + o.imp + o.bout - o.exp - o.bin) * 12000 })) : [];
      this._five = { mid, soc, home, v: Date.now() };
    } catch (err) {
      console.warn("[pv-energiefluss-card] Ladestand-Verlauf nicht verfügbar", err);
    } finally {
      this._fiveBusy = false;
      this._calcOrigin();
      this._curveSig = null;
      this._paintSlow();
    }
  }
  // Netzanteil im Akku je 5 Minuten seit Mitternacht (aus Tageskurve + Ladestand), dazu: wie viel davon ging heute ins Haus
  _calcOrigin() {
    const H = this._hist, F = this._five, e = this._energy, mid = this._midnight();
    this._orig = null;
    if (!this._config.battery_origin || !H || !H.k100 || H.mid !== mid || !e || !e.curve || !e.split) return;
    if (!(e.has.pv && e.has.grid && e.has.bat)) return; // fehlt ein Zähler, wäre die Herkunft falsch
    const soc = new Map((F && F.mid === mid ? F.soc : []).map((x) => [x[0], x[1]]));
    let m = { q: H.q, u: H.u }, prev = H.soc, used = 0, sum = 0;
    const pts = [...(H.track || []).filter((x) => x[0] < mid), [mid, m.q]];
    for (const p of e.curve) {
      if (!p.o) continue;
      const t = p.t - 150e3;
      used += (p.f.batHome || 0) * m.q; sum += p.f.batHome || 0;
      m = this._mixStep(m, prev, p.o, H.k100);
      const s1 = soc.get(t);
      if (s1 != null) prev = s1;
      pts.push([t + 300e3, m.q]);
    }
    if (m.u > 0.15) return; // zu wenig Vorgeschichte
    this._orig = { pts, q: m.q, batHomeGrid: used + Math.max(0, e.split.batHome - sum) * m.q };
  }
  // Netzanteil im Akku (0..1) zur Zeit t bzw. jetzt; null = unbekannt
  _qAt(t) {
    const O = this._orig;
    if (!O) return null;
    if (t == null) t = this._rp ? this._rp.t : null;
    if (t == null) return O.q;
    let q = O.pts[0][1];
    for (const p of O.pts) { if (p[0] <= t) q = p[1]; else break; }
    return q;
  }
  // Nacht: { a: Untergang, b: Aufgang } – sonst null. Im Rückblick bleibt der Tagesbogen (er ist dort die Zeitachse).
  _nightNow(raw = false) {
    const c = this._config;
    if (!raw && (!c.sky || !c.night_sky || this._rp)) return null;
    const dt = this._dayTimes(), now = Date.now();
    if (!dt || dt.set <= dt.rise || (now >= dt.rise && now <= dt.set)) return null;
    return now > dt.set ? { a: dt.set, b: dt.rise + 864e5 } : { a: dt.set - 864e5, b: dt.rise };
  }
  /* Ausblick des Ladestands bis zum Sonnenaufgang: bis zur vollen Stunde mit der jetzigen Entladung, danach mit dem üblichen
   * Verbrauch je Uhrzeit. kind: use (entlädt), charge (lädt aus dem Netz), hold (Akku wird gehalten), empty (an der Reserve). */
  _nightSim(nt) {
    const H = this._hist, t = this._live || this._t, now = Date.now();
    if (!H || !H.k100 || t.soc == null || !t.ok || !t.ok.bat) return null;
    const res = t.reserve != null ? t.reserve : 5, dis = Math.max(0, t.bat), chg = Math.max(0, -t.bat);
    let x = t.soc, at = now;
    const pts = [[now, x]];
    if (chg > 30) {
      const full = now + (((100 - x) / 100) * H.k100 * 3600e6) / chg;
      if (full <= nt.b) pts.push([full, 100]); else pts.push([nt.b, x + ((nt.b - now) / (full - now)) * (100 - x)]);
      return { kind: "charge", pts, full };
    }
    if (x <= res + 0.5) return { kind: "empty", pts, empty: now };
    if (dis <= 30) return { kind: "hold", pts: [...pts, [nt.b, x]], end: x };
    if (!H.prof) return null;
    for (let i = 0; i < 30 && at < nt.b; i++) {
      const end = Math.min((Math.floor(at / 3600e3) + 1) * 3600e3, nt.b), h = (end - at) / 3600e3;
      const drop = (((i ? H.prof[new Date(at).getHours()] : dis / 1000) * h) / H.k100) * 100;
      if (x - drop <= res) { const te = at + ((x - res) / drop) * h * 3600e3; pts.push([te, res]); return { kind: "use", pts, empty: te }; }
      x -= drop; at = end;
      pts.push([at, x]);
    }
    return { kind: "use", pts, end: x };
  }
  /* Spitzen: höchste Punkte der Verbrauchslinie und die Geräte dazu. Abgefragt werden nur die 20 Minuten um jede Spitze,
   * das Ergebnis bleibt gemerkt. Geräte ohne Leistungsmessung (Kochfeld, Backofen) zählen, wenn sie zu der Zeit liefen und
   * ein größerer Rest ohne Erklärung bleibt. Dauerläufer (auto_flow: false) zählen nicht. */
  _findPeaks(hp, X, max) {
    if (hp.length < 6) return [];
    const s = hp.map((p) => p.w).sort((a, b) => a - b), base = s[Math.floor(s.length / 2)], thr = Math.max(1200, base + 700);
    const seg = [];
    let cur = null;
    for (const p of hp) {
      if (p.w >= thr) { if (cur && p.t - cur.t1 <= 11 * 60e3) { cur.t1 = p.t; if (p.w > cur.w) { cur.w = p.w; cur.t = p.t; } } else seg.push((cur = { t0: p.t, t1: p.t, t: p.t, w: p.w })); }
    }
    const out = [];
    for (const p of seg.sort((a, b) => b.w - a.w)) {
      if (out.length >= max) break;
      if (out.every((q) => Math.abs(X(q.t) - X(p.t)) > (this._G.wide ? 74 : 44))) out.push({ ...p, base });
    }
    return out;
  }
  async _peakDevs(p) {
    const key = Math.round(p.t / 300e3);
    const hit = this._peaks.get(key);
    if (hit) return hit;
    const job = { ids: null };
    this._peaks.set(key, job);
    if (this._peaks.size > 60) this._peaks.delete(this._peaks.keys().next().value);
    try {
      const defs = this._devDefs.filter((d) => d.autoFlow !== false && !d.planned);
      const ents = [...new Set(defs.flatMap((d) => d.entities || []))], stat = defs.filter((d) => !(d.entities || []).length && d.status);
      const a = new Date(p.t - 10 * 60e3).toISOString(), b = new Date(p.t + 10 * 60e3).toISOString();
      const [st, hs] = await Promise.all([
        ents.length ? this._hass.callWS({ type: "recorder/statistics_during_period", start_time: a, end_time: b, statistic_ids: ents, period: "5minute", types: ["mean"], units: { power: "W" } }) : {},
        stat.length ? this._hass.callWS({ type: "history/history_during_period", start_time: a, end_time: b, entity_ids: stat.map((d) => d.status), minimal_response: true, no_attributes: true, significant_changes_only: false }) : {},
      ]);
      const need = Math.max(1, p.w - p.base), L = [];
      let known = 0;
      for (const d of defs) {
        let w = 0;
        for (const id of d.entities || []) { const v = this._means(st, id); if (v.length) w += Math.max(...v.filter((x) => Math.abs(x[0] + 150e3 - p.t) <= 6 * 60e3).map((x) => x[1]), 0); }
        if (w > 0) known += w;
        if (w >= Math.max(250, need * 0.15)) L.push([d.id, w]);
      }
      const left = need - known;
      if (left > 400) for (const d of stat) if (((hs && hs[d.status]) || []).some((x) => ["run", "running"].includes(String(x.s != null ? x.s : x.state).toLowerCase()))) L.push([d.id, left]);
      job.ids = L.sort((x, y) => y[1] - x[1]).slice(0, 3).map((x) => x[0]);
    } catch (err) {
      console.warn("[pv-energiefluss-card] Geräte zur Spitze nicht verfügbar", err);
      job.ids = [];
    }
    this._curveSig = null; this._pkV = (this._pkV || 0) + 1;
    this._paintCurve();
    return job;
  }
  _eShown() { return this._rp ? this._rpE || null : this._energy; }
  /* Zeitachse des Himmels: Bogen = Sonnenauf- bis -untergang (wie Sonne und Tageskurve), links und rechts davon die Nacht
   * (Mitternacht bis Aufgang, Untergang bis Mitternacht), zusammengedrückt. */
  _rpAxis() {
    const G = this._G, Q = this._arcQ, dt = this._dayTimes();
    const m0 = new Date(Date.now()); m0.setHours(0, 0, 0, 0);
    const mid = m0.getTime(), end = mid + 864e5;
    if (!G || !Q || !dt || dt.rise <= mid || dt.set >= end || dt.set <= dt.rise) return { mid, segs: [[0, G ? G.W : 1, mid, end]] };
    return { mid, segs: [[0, Q.x0, mid, dt.rise], [Q.x0, Q.x1, dt.rise, dt.set], [Q.x1, G.W, dt.set, end]] };
  }
  _xToT(x) {
    const { segs } = this._rpAxis();
    for (let i = 0; i < segs.length; i++) {
      const [a, b, ta, tb] = segs[i];
      if (x <= b || i === segs.length - 1) return ta + ((efnClamp(x, a, b) - a) / Math.max(1e-6, b - a)) * (tb - ta);
    }
    return Date.now();
  }
  _tToX(t) {
    const { segs } = this._rpAxis();
    for (let i = 0; i < segs.length; i++) {
      const [a, b, ta, tb] = segs[i];
      if (t <= tb || i === segs.length - 1) return a + ((efnClamp(t, ta, tb) - ta) / Math.max(1, tb - ta)) * (b - a);
    }
    return 0;
  }

  /* ---------- Geräte: Zustand, Text und wer im Fluss hängt (aus energiefluss-card) ---------- */
  _evalDevices() {
    const c = this._config;
    if (!c || !this._hass) return;
    const lang = this._lang(), W = (w) => this._fmtW(w, lang), T = (k, v) => this._T(k, v);
    const now = this._now();
    const rows = [];
    let sum = 0;
    for (const def of this._devDefs) {
      const p = def.planned ? null : this._devPower(def);
      const noPower = !def.isEv && !def.planned && !(def.entities && def.entities.length);
      let on = p != null && p > def.thr;
      if (p != null && !def.part) sum += Math.max(0, p);
      let txt = def.planned ? (c.ev && c.ev.planned) || T("dev.none") : p == null ? (noPower ? T("st.off") : "–") : on ? W(p) : def.offText || T("st.off");
      let running = false, pct = null, nodeTxt = null, tip = "", prog = null;
      if (def.isEv && def.status && this._state(def.status)) {
        const raw = String(this._state(def.status).state), ek = EFN_EV_STATUS[raw.toLowerCase()], et = ek ? T("st." + ek) : raw;
        if (!on) txt = et;
        const mode = def.mode && this._state(def.mode) ? this._fmtState(def.mode) : "";
        if (mode) prog = mode;
        tip = `${def.name}${mode ? ` · ${mode}` : ""} · ${et}`;
      } else if (def.status && this._state(def.status)) {
        const raw = String(this._state(def.status).state).toLowerCase();
        const sk = EFN_STATUS[raw], st = sk ? T("st." + sk) : raw;
        if (!on && sk !== "off" && !["unknown", "unavailable"].includes(raw)) txt = st;
        const end = def.end && this._state(def.end) ? Date.parse(this._state(def.end).state) : NaN;
        const hhmm = isFinite(end) ? this._clock(end, lang) : null;
        const busy = EFN_BUSY.includes(raw);
        prog = busy && def.program ? this._fmtState(def.program) : null;
        const pr = busy && def.progress ? this._num(def.progress, { power: false }) : null;
        if (pr != null && raw !== "delayedstart") pct = Math.max(0, Math.min(100, Math.round(pr)));
        const door = def.door && this._state(def.door) ? String(this._state(def.door).state).toLowerCase() : null;
        const det = busy && def.detail ? this._fmtState(def.detail) : null;
        if (raw === "run" || raw === "running") {
          running = true;
          const till = hhmm ? T("till", { t: hhmm }) : "";
          txt = (on ? W(p) : T("st.run")) + (det ? ` · ${det}` : "") + (hhmm ? ` · ${till}` : "");
          nodeTxt = pct != null ? `${pct}${this._pzl()}%${hhmm ? ` · ${till}` : ""}` : det ? `${det}${hhmm ? ` · ${till}` : ""}` : hhmm ? till : null;
        } else if (raw === "pause") {
          txt = `${T("st.pause")}${pct != null ? ` · ${pct}${this._pzl()}%` : ""}`;
        } else if (raw === "delayedstart") {
          txt = hhmm ? `${T("dev.later")} · ${T("till", { t: hhmm })}` : T("st.delayed");
        } else if (raw === "finished" && !on) {
          txt = T("st.finished") + (door === "open" ? ` · ${T("dev.door_open")}` : def.door ? ` · ${T("dev.unload")}` : "");
        } else if (!on && door === "open" && def.door) {
          txt = T("dev.door_open");
        }
        const parts = [prog, det, pct != null ? `${pct}${this._pzl()}%` : null, hhmm && busy ? T("till", { t: hhmm }) : null, on ? W(p) : null,
          door ? T(door === "open" ? "dev.door_open" : door === "locked" ? "dev.door_locked" : "dev.door_closed") : null].filter(Boolean);
        tip = `${def.name}: ${st}${parts.length ? " · " + parts.join(" · ") : ""}`;
      }
      if (noPower) on = running;
      const warns = (def.warn || []).filter((w) => { const ws = this._state(w.entity); return ws && def.warnStates.includes(String(ws.state).toLowerCase()); })
        .map((w) => w.text || (this._state(w.entity).attributes || {}).friendly_name || w.entity);
      if (warns.length) {
        if (!on && !running) txt = warns.join(" · ");
        tip = `${tip || def.name} · ⚠ ${warns.join(" · ")}`;
      }
      rows.push({ def, p: p || 0, hasP: p != null && !noPower, on, running, active: on || running, txt, nodeTxt, pct, prog, tip, warn: warns.length > 0 });
    }
    // Wer hängt im Fluss? Läuft, angeheftet, oder lief vor kurzem (Nachlauf gegen Flackern).
    // Im Rückblick eigene Reihenfolge ohne Nachlauf – Zeitsprünge sollen den Stand von „jetzt“ nicht verstellen.
    if (this._rp) {
      this._rpOrder = [];
      for (const r of rows) {
        r.pinned = this._pins.has(r.def.pin);
        r.inFlow = !r.def.planned && ((r.active && r.def.autoFlow !== false) || r.pinned);
        if (r.inFlow) this._rpOrder.push(r.def.id);
      }
    } else for (const r of rows) {
      const id = r.def.id, ds = this._devState[id] || (this._devState[id] = { last: 0, inFlow: false });
      if (r.active) ds.last = now;
      const pinned = this._pins.has(r.def.pin);
      const auto = r.def.autoFlow !== false;
      const want = !r.def.planned && (pinned || (auto && (r.active || (ds.inFlow && now - ds.last < r.def.hold))));
      if (want !== ds.inFlow) {
        ds.inFlow = want;
        this._order = this._order.filter((x) => x !== id);
        if (want) this._order.push(id);
      }
      r.inFlow = want;
      r.pinned = pinned;
    }
    this._rows = rows;
    this._rowsById = Object.fromEntries(rows.map((r) => [r.def.id, r]));
    this._devSum = sum;
  }

  _pinKey() { return "pv-energiefluss-pins:" + (this._config.pin_key || this._config.title || "standard"); }
  _loadPins() {
    try { return new Set(JSON.parse(localStorage.getItem(this._pinKey()) || "[]")); } catch (e) { return new Set(); }
  }
  _savePins() { try { localStorage.setItem(this._pinKey(), JSON.stringify([...this._pins])); } catch (e) { /* privates Fenster o. ä. */ } }
  _togglePin(def) {
    if (this._pins.has(def.pin)) this._pins.delete(def.pin); else this._pins.add(def.pin);
    this._savePins();
    this._evalDevices();
    this._paintSlow();
    this._kick();
  }

  /* ---------- Formate ---------- */
  _fmtW(w, lang) { const [n, u] = this._fmtWp(w, lang); return `${n} ${u}`; }
  _fmtWp(w, lang) {
    const a = Math.abs(w || 0);
    if (a < 1000) return [String(Math.round(a)), "W"];
    const dg = a < 10000 ? 2 : 1;
    return [(a / 1000).toLocaleString(lang, { minimumFractionDigits: dg, maximumFractionDigits: dg }), "kW"];
  }
  // Ein Rundungsrest knapp unter null (−0,00001) hieße sonst „-0,0“
  _fmtK(v, lang, unit = true) { const s = (Math.abs(v || 0) < 0.05 ? 0 : v).toLocaleString(lang, { minimumFractionDigits: 1, maximumFractionDigits: 1 }); return unit ? `${s} kWh` : s; }
  // Uhrzeit im Format aus dem HA-Profil: „language“ (auch ohne Angabe) nach der Sprache, „system“ nach dem Gerät, „12“, „24“
  _uhr() {
    const h = this._hass, f = h && h.locale && h.locale.time_format;
    return f === "12" || f === "24" ? f : f === "system" ? (new Date(2023, 0, 1, 22).toLocaleTimeString().includes("10") ? "12" : "24") : "";
  }
  _clock(ms, lang, uhr = this._uhr()) { return new Date(ms).toLocaleTimeString(lang, { hour: "2-digit", minute: "2-digit", ...(uhr ? { hourCycle: uhr === "12" ? "h12" : "h23" } : {}) }); }
  _txt(el, s) { if (el && el.textContent !== s) el.textContent = s; }
  // Breite eines Texts, je Text nur einmal gemessen, auch wenn er gerade ausgeblendet ist (dann mäße der Browser 0)
  _textW(e) {
    const k = e.textContent;
    if (e._wk === k && e._w) return e._w;
    const aus = e.style.display === "none";
    if (aus) e.style.display = "";
    e._w = k ? e.getComputedTextLength() : 0; e._wk = k;
    if (aus) e.style.display = "none";
    return e._w;
  }
  // „reicht bis morgen ~01:23“ für in h Stunden (höchstens 36), übermorgen mit dem Wochentag. Ragt die Zeile so über den Rand
  // der Karte (Englisch am Handy), bleibt der Tag weg
  _batBis(key, h, lang) {
    if (!isFinite(h) || h <= 0 || h > 36) return "";
    const now = Date.now(), at = now + h * 3600e3, uhr = `~${this._clock(at, lang)}`, kurz = this._T(key, { t: uhr }), tag = this._midnight(at);
    if (tag === this._midnight(now)) return kurz;
    const voll = this._T(key, { t: `${tag === this._midnight(this._midnight(now) + 36 * 3600e3) ? this._T("tomorrow") : new Date(at).toLocaleDateString(lang, { weekday: "short" })} ${uhr}` }), E = this._batL[1];
    if (!this._batW || this._batW.voll !== voll) {
      this._txt(E, voll);
      const w = this._textW(E);
      if (!w) return voll; // noch nicht zu sehen: später messen
      this._batW = { voll, passt: w <= this._batMax };
    }
    return this._batW.passt ? voll : kurz;
  }
  // Ladestand als Text: t.socD Nachkommastellen (battery.soc_decimals, sonst eine, wenn es Zehntel gibt); volle 100 % ohne Komma
  _fmtSoc(v, lang) { return EFN_LST.text({ v: Number(v), d: (this._t && this._t.socD) || 0 }, lang); }
  // Schrift des Ladestands verkleinern, wenn die Zahl zu breit für die Blase ist; die Blase bleibt gleich groß
  _fitBat(ir) {
    const v = this._batVal; if (!v || !v.t) return;
    // Ziffern sind gleich breit: Die Breite hängt nur an der Zeichenzahl (Rückblick misst nicht jedes Bild neu)
    const key = `${v.n.textContent.length}|${v.u.textContent}|${efnF(ir)}`;
    if (v.key === key) return;
    const set = (fs) => { v.t.setAttribute("font-size", efnF(fs)); v.u.setAttribute("font-size", efnF(fs * 0.55)); v.u.setAttribute("dx", efnF(fs * 0.12)); };
    set(v.base);
    let w = 0; try { w = v.t.getComputedTextLength(); } catch (_) { w = 0; }
    if (!(w > 0)) return; // unsichtbar: beim nächsten Bild erneut messen
    const max = ir * 1.45; // Luft zum Ring, der Schatten um die Ziffern zählt mit
    if (w > max) set(Math.max(v.base * 0.55, Math.floor((v.base * max * 2) / w) / 2));
    v.key = key;
  }
  _attr(el, k, v) { if (el && el.getAttribute(k) !== v) el.setAttribute(k, v); }
  _sty(el, k, v) { if (el && el.style.getPropertyValue(k) !== v) { if (v) el.style.setProperty(k, v); else el.style.removeProperty(k); } }
  _show(el, on) { if (!el) return; const v = on ? "" : "none"; if (el.style.display !== v) el.style.display = v; }
  _reduce() { return !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches); }

  /* ---------- Symbole ---------- */
  _iconTo(el, name, fb) {
    if (!el) return;
    el.dataset.icon = name || "";
    const hit = EFN_ICONS.get(name);
    el.setAttribute("d", typeof hit === "string" ? hit : EFN_GLYPH[fb] || EFN_GLYPH.plug);
    this._iconUses.set(el, { name, fb });
    if (typeof hit !== "string" && hit !== null) {
      const p = efnIcon(name, this._lab);
      if (p) p.then((d) => { if (d && el.dataset.icon === name) el.setAttribute("d", d); });
    }
  }
  _retryIcons() {
    for (const [el, u] of this._iconUses) {
      if (!el.isConnected) { this._iconUses.delete(el); continue; }
      if (typeof EFN_ICONS.get(u.name) !== "string") this._iconTo(el, u.name, u.fb);
    }
  }

  /* ---------- Aufbau ---------- */
  _rpBar(T) {
    return `<div class="rpr" hidden><button class="rpb rpplay" type="button" aria-label="${T("rp.play")}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="${EFN_PLAY}"/></svg></button>`
      + `<span class="rplbl">${T("rp.name")}</span><input class="rps" type="range" min="0" max="1440" step="5" value="0" aria-label="${T("rp.time")}">`
      + `<b class="rptm"></b><button class="rpb rpnow" type="button">${T("rp.now")}</button></div>`;
  }
  _rpRange(min) { const a = this._rpAxis(); this._rpScrub(a.mid + min * 60e3, true); }
  _buildSkeleton() {
    const c = this._config, root = this.shadowRoot, T = (k, v) => efnEsc(this._T(k, v));
    const bar = () => `<div class="tb"><i class="s-pv"></i><i class="s-bat"></i><i class="s-grid"></i></div>`;
    root.innerHTML = `<style>${EFN_CSS}${this._css()}</style><ha-card><div class="head" hidden><span class="title"></span><span class="now"></span></div>`
      + `<div class="stage"></div><div class="hint" role="status" hidden></div>`
      + this._rpBar(T)
      + `<div class="today" hidden><div class="tr gen"><div class="tl"><b>${T("td.gen")}</b><span></span></div>${bar()}<div class="tk"><b></b><span>${T("td.self")}</span></div></div>`
      + `<div class="tr use"><div class="tl"><b>${T("td.use")}</b><span></span></div>${bar()}<div class="tk"><b></b><span>${T("td.aut")}</span></div></div></div>`
      + `<div class="dock"></div><div class="lab" aria-hidden="true"></div></ha-card>`;
    const card = root.querySelector("ha-card");
    card.style.setProperty("--efn-pv", c.colors.pv);
    card.style.setProperty("--efn-bat", c.colors.battery);
    card.style.setProperty("--efn-grid", c.colors.grid);
    card.style.setProperty("--efn-ev", c.colors.ev);
    this._card = card;
    card.classList.toggle("dark", !!this._dark); // neu aufgebaut (Sensoren gefunden, Karte umgestellt): dunkles Design nicht verlieren
    card.classList.toggle("rp", !!this._rp);
    this._stage = root.querySelector(".stage");
    this._lab = root.querySelector(".lab");
    this._svg = null;
    const head = root.querySelector(".head");
    if (c.title) { head.hidden = false; head.querySelector(".title").textContent = c.title; this._headNow = head.querySelector(".now"); }
    else this._headNow = null;
    const tr = (cls) => { const r = root.querySelector(".tr." + cls); return { sum: r.querySelector(".tl span"), segs: [...r.querySelectorAll(".tb i")], kpi: r.querySelector(".tk b"), kl: r.querySelector(".tk span") }; };
    this._today = { box: root.querySelector(".today"), gen: tr("gen"), use: tr("use") };
    {
      // Rückblick-Leiste: abspielen/anhalten, Schieber über den ganzen Tag, zurück zu jetzt
      const box = root.querySelector(".rpr");
      const R = { box, play: box.querySelector(".rpplay"), icon: box.querySelector(".rpplay path"), range: box.querySelector(".rps"), time: box.querySelector(".rptm"), now: box.querySelector(".rpnow"), live: box.querySelector(".rplive") };
      R.play.addEventListener("click", () => this._rpTogglePlay());
      R.now.addEventListener("click", () => this._rpExit());
      R.range.addEventListener("input", () => this._rpRange(Number(R.range.value)));
      R.range.addEventListener("change", () => this._rpRelease());
      R.range.addEventListener("keydown", (e) => {
        if (e.key !== "Escape") return;
        e.preventDefault();
        this._rpExit();
        const h = this.shadowRoot.querySelector(".rph");
        if (h) h.focus(); // Fokus zurück auf den Himmel, die Leiste geht zu
      });
      this._rpRow = R;
    }
    const hint = root.querySelector(".hint");
    hint.hidden = !c.fehlt.length;
    if (c.fehlt.length) {
      const li = (a) => a.map((k) => this._T("hint." + k)).join(", "), x = c.fehlt.filter((k) => !c.mehrfach.includes(k));
      for (const t of [x.length && this._T("hint.miss", { l: li(x) }), c.mehrfach.length && this._T("hint.many", { l: li(c.mehrfach) })].filter(Boolean)) { const b = document.createElement("b"); b.textContent = t; hint.appendChild(b); }
      const p = document.createElement("span"); p.textContent = this._T("hint.how"); hint.appendChild(p);
    }
    this._buildDock();
    if (this._ro) this._ro.observe(this._stage);
    this._skel = true;
    this._gkey = null;
  }

  _buildDock() {
    const c = this._config, box = this.shadowRoot.querySelector(".dock");
    box.textContent = "";
    if (c.clear_labels) box.setAttribute("lang", this._l || "en");
    const mk = (cls, name, icon, fb) => {
      const el = document.createElement("div");
      el.className = "dk" + (cls ? " " + cls : "");
      el.innerHTML = `<div class="ic"><svg viewBox="0 0 24 24" aria-hidden="true"><path/></svg></div><div class="dn"></div><div class="dv"></div><svg class="pin" viewBox="0 0 24 24" aria-hidden="true"><path d="${EFN_PIN}"/></svg>`;
      el.querySelector(".dn").textContent = c.clear_labels ? efnSoft(name) : name;
      this._iconTo(el.querySelector(".ic path"), icon, fb);
      box.appendChild(el);
      return el;
    };
    this._dock = this._devDefs.map((def) => {
      const el = mk("", def.name, def.icon, def.isEv ? "ev" : "plug");
      if (def.info && !def.planned) {
        el.setAttribute("role", "button");
        el.setAttribute("tabindex", "0");
        this._pressable(el, () => this._togglePin(def), () => this._moreInfo(def.info));
      }
      return { def, el, v: el.querySelector(".dv") };
    });
    this._navEls = c.nav.map((nv) => {
      const el = mk("navt", nv.hint || this._T("page"), nv.icon || "mdi:arrow-right-circle-outline", "arrow");
      el.querySelector(".dv").textContent = `${nv.name || nv.path} ›`;
      el.setAttribute("role", "button");
      el.setAttribute("tabindex", "0");
      const go = () => this._navigate(nv.path);
      el.addEventListener("click", go);
      el.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(); } });
      el.hidden = true;
      return el;
    });
    box.hidden = !this._dock.length && !this._navEls.length;
  }

  // Wie groß wird die Zeichnung? Breit (quer) oder hoch (Handy, Display hochkant)
  _measure() {
    const c = this._config, st = this._stage;
    const wpx = (st && st.clientWidth) || 0;
    if (!wpx) return null;
    const fill = this._card.classList.contains("fill");
    const hpx = fill ? st.clientHeight : 0;
    let mode = c.layout === "wide" ? "wide" : c.layout === "compact" ? "tall" : null;
    if (!mode) mode = wpx >= 600 && (!hpx || wpx / hpx >= 1.15) ? "wide" : "tall";
    let W, H;
    if (mode === "wide") { H = 560; W = hpx ? efnClamp((560 * wpx) / hpx, 880, 1500) : 980; }
    else {
      // hoch: breitere Karten (iPad hochkant) bekommen mehr Breite statt größerer Schrift
      W = efnClamp(wpx / 1.45, 400, 640);
      H = hpx ? efnClamp((W * hpx) / wpx, 550, 1150) : 550;
      // flache Bühne (z. B. Tablet mit Seitenleiste): breiter zeichnen statt seitlich Rand zu lassen
      if (hpx && (W * hpx) / wpx < 550) W = efnClamp((550 * wpx) / hpx, 400, 780);
    }
    // ohne Geräte bliebe unten eine leere Fläche: Zeichnung gleich, nur der Ausschnitt ist niedriger
    const ohne = !hpx && (!this._devDefs.length || c.devices_in_flow === false) && !(c.consumers.length && c.devices_in_flow !== false);
    H = Math.round(H / 10) * 10;
    return { mode, W: Math.round(W / 10) * 10, H, V: ohne ? (mode === "wide" ? 430 : 420) : H };
  }

  _geom({ mode, W, H, V }) {
    const G = { mode, W, H, V, wide: mode === "wide" };
    if (G.wide) {
      // Netz und Akku haben ihre Beschriftung außen daneben (darunter ist Platz für die Geräte)
      const cx = W / 2, gx = Math.max(cx - 330, 216), aw = Math.min(W * 0.46, 560);
      Object.assign(G, {
        pv: { x: cx, y: 150, r: 54, rw: 7 }, home: { x: cx, y: 318, r: 70, rw: 9 },
        grid: { x: gx, y: 318, r: 50, rw: 6 }, bat: { x: W - gx, y: 318, r: 50, rw: 3 }, sideLbl: true,
        sat: { y: 470, r: 25, gap: 100, max: Math.max(3, Math.min(9, Math.floor((W - 160) / 100))), chars: this._config.clear_labels ? 16 : 14 },
        arc: { x0: cx - aw, x1: cx + aw, y0: 232, apex: 38 }, sky: 330,
        f: { big: 30, val: 24, small: 22, lbl: 12.5, sub: 12, tiny: 11 },
        rib: { min: 2.2, max: 13, gap: 26 },
        legend: { x: cx + 54 + 30, y: 150, w: 200, rows: 5 }, pvLbl: { x: cx - 54 - 30, y: 150 },
        chip: { y: 26 },
      });
    } else {
      // zusätzliche Höhe (iPad hochkant, Füll-Modus): Ebenen rücken auseinander, Knoten wachsen leicht mit,
      // die Geräte bleiben unten
      const ex = H - 550, s = 1 + 0.25 * efnClamp(ex / 450, 0, 1);
      const cx = W / 2, gx = Math.max(62 * s, W * 0.155), sat = Math.max(4, Math.min(7, Math.floor((W - 40) / (90 * s))));
      const py = 142 + 0.16 * ex, hy = 312 + 0.46 * ex;
      const sr = 23 * s;
      Object.assign(G, {
        pv: { x: cx, y: py, r: 44 * s, rw: 6 * s }, home: { x: cx, y: hy, r: 58 * s, rw: 8 * s },
        grid: { x: gx, y: hy - 4, r: 38 * s, rw: 5 * s }, bat: { x: W - gx, y: hy - 4, r: 38 * s, rw: 3 },
        sat: { y: H - sr - 52 * s, r: sr, gap: Math.min(100 * s, (W - 30) / sat), max: sat, chars: 11 },
        arc: { x0: cx - Math.min(136 * s, W * 0.34), x1: cx + Math.min(136 * s, W * 0.34), y0: 92 + 0.1 * ex, apex: 22 + 0.03 * ex }, sky: hy + 20,
        f: { big: 26 * s, val: 20 * s, small: 18 * s, lbl: 11.5 * s, sub: 11 * s, tiny: 10.5 * s },
        rib: { min: 2 * s, max: 10 * s, gap: 22 * s },
        legend: { x: cx + 44 * s + 18, y: py, w: 120, rows: 4 }, pvLbl: { x: cx - 44 * s - 18, y: py },
        chip: { y: 22 * s },
      });
    }
    // Namen der Satelliten nur kürzen, wenn der Platz wirklich fehlt
    if (this._config.clear_labels && !G.wide) G.sat.chars = Math.max(11, Math.floor(G.sat.gap / (G.f.tiny * 0.57)));
    return G;
  }

  _render() {
    const c = this._config;
    if (!c || !this.shadowRoot || !this._hass) return;
    if (!this._skel) this._buildSkeleton();
    this._applyFill();
    const m = this._measure();
    if (!m) return;
    const key = `${m.mode}:${m.W}x${m.H}/${m.V}`;
    // Im Rückblick bleibt die Zeichnung stehen: Die eingeblendete Leiste verkleinert im Füll-Modus die Bühne, die Zeichnung
    // wird dann nur etwas kleiner dargestellt statt neu gebaut. Beim Zurück zu „jetzt“ passt die alte Größe wieder.
    if (this._haelt() && this._G && this._gkey && key !== this._gkey) { this._applyNav(); this._kick(); return; }
    if (key !== this._gkey) {
      this._gkey = key;
      this._G = this._geom(m);
      this._buildSvg();
      this._satSig = null;
      this._curveSig = null;
      if (this._hass && this._t.ok) { this._turn(0); this._paint(0); this._paintCurve(); }
      this._paintRp();
    }
    this._applyNav();
    this._dockCols();
    this._kick();
  }

  _buildSvg() {
    const G = this._G, c = this._config, col = c.colors, u = this._uid, f = G.f;
    for (const el of [...this._iconUses.keys()]) if (!el.isConnected || (this._svg && this._svg.contains(el))) this._iconUses.delete(el);
    if (this._svg) this._svg.remove();
    const svg = efnSvg("svg", { viewBox: `0 0 ${G.W} ${G.V}`, role: "group", preserveAspectRatio: "xMidYMid meet", class: G.mode });
    this._stage.appendChild(svg);
    this._svg = svg;
    const defs = efnSvg("defs", {}, svg);
    // Himmel: Verlauf von oben, Farbe nach Sonnenhöhe und Wetter (in _paintSky)
    const sky = efnSvg("linearGradient", { id: u + "sky", x1: 0, y1: 0, x2: 0, y2: 1 }, defs);
    this._skyStops = [0, 0.55, 1].map((o) => efnSvg("stop", { offset: o, "stop-color": "#9CC8F5", "stop-opacity": 0 }, sky));
    const aura = (id, color, a = 0.42) => {
      const g = efnSvg("radialGradient", { id: u + id }, defs);
      efnSvg("stop", { offset: 0, "stop-color": color, "stop-opacity": a }, g);
      efnSvg("stop", { offset: 0.55, "stop-color": color, "stop-opacity": a * 0.3 }, g);
      efnSvg("stop", { offset: 1, "stop-color": color, "stop-opacity": 0 }, g);
    };
    aura("apv", col.pv); aura("asun", col.pv, 0.55); aura("abat", col.battery, 0.3); aura("agrid", col.grid, 0.3); aura("amoon", "#AFC0EE", 0.5);
    const disc = efnSvg("linearGradient", { id: u + "disc", x1: 0, y1: 0, x2: 0, y2: 1 }, defs);
    efnSvg("stop", { offset: 0, style: "stop-color: var(--efn-disc-a)" }, disc);
    efnSvg("stop", { offset: 1, style: "stop-color: var(--efn-disc-b)" }, disc);
    const liq = efnSvg("linearGradient", { id: u + "liq", x1: 0, y1: 0, x2: 0, y2: 1 }, defs);
    this._liqStops = [efnSvg("stop", { offset: 0, "stop-color": efnMix(col.battery, "#ffffff", 0.25) }, liq), efnSvg("stop", { offset: 1, "stop-color": col.battery }, liq)];
    const liqG = efnSvg("linearGradient", { id: u + "liqg", x1: 0, y1: 0, x2: 0, y2: 1 }, defs);
    efnSvg("stop", { offset: 0, "stop-color": efnMix(col.grid, "#ffffff", 0.22) }, liqG);
    efnSvg("stop", { offset: 1, "stop-color": col.grid }, liqG);

    /* Himmel */
    const gSky = efnSvg("g", { class: "skyl" }, svg);
    efnSvg("rect", { x: -G.W, y: 0, width: 3 * G.W, height: G.sky, fill: `url(#${u}sky)` }, gSky); // reicht über den Rand, falls die Zeichnung schmaler als die Karte ist
    this._stars = efnSvg("g", { class: "stars" }, gSky);
    let seed = 11;
    const rnd = () => (seed = (seed * 9301 + 49297) % 233280) / 233280;
    for (let i = 0; i < 30; i++) efnSvg("circle", { cx: efnF(rnd() * G.W), cy: efnF(6 + rnd() * G.sky * 0.5), r: efnF(0.5 + rnd() * 1.1), opacity: efnF(0.4 + rnd() * 0.6) }, this._stars);
    this._skyCurves(gSky, defs);
    this._fog = efnSvg("g", { class: "fog" }, gSky);
    // Nebel: weiche Schwaden (radialer Verlauf), die langsam ziehen
    const fogG = efnSvg("radialGradient", { id: u + "fog" }, defs);
    [[0, 0.9], [0.5, 0.45], [1, 0]].forEach(([o, a]) => efnSvg("stop", { offset: o, style: `stop-color: var(--efn-fog); stop-opacity: ${a}` }, fogG));
    this._fogBands = [[0.08, 0.2], [0.42, 0.3], [0.78, 0.22], [0.25, 0.48], [0.62, 0.55], [0.95, 0.42]].map(([xf, yf], i) => {
      const rx = G.W * (G.wide ? 0.2 : 0.32), ry = G.wide ? 26 : 20;
      const el = efnSvg("ellipse", { cx: 0, cy: efnF(G.sky * yf), rx: efnF(rx), ry, fill: `url(#${u}fog)` }, this._fog);
      return { el, x: xf * G.W, w: rx, v: (i % 2 ? -1 : 1) * (2.5 + (i % 3)) };
    });
    this._cloudG = efnSvg("g", { class: "clouds" }, gSky);
    this._clouds = [0.12, 0.38, 0.66, 0.9].map((xf, i) => {
      const sc = (G.wide ? 1.15 : 0.8) * (0.8 + (i % 3) * 0.18);
      const g = efnSvg("g", {}, this._cloudG);
      const b = efnSvg("g", { class: "cb", opacity: 0.8 }, g);
      efnSvg("circle", { cx: 0, cy: 0, r: 13 * sc }, b);
      efnSvg("circle", { cx: 17 * sc, cy: -8 * sc, r: 17 * sc }, b);
      efnSvg("circle", { cx: 37 * sc, cy: -1 * sc, r: 12 * sc }, b);
      efnSvg("rect", { x: 0, y: -2 * sc, width: 38 * sc, height: 15 * sc, rx: 7 * sc }, b);
      return { g, x: xf * G.W, y: (G.wide ? 52 : 40) + (i % 2) * (G.wide ? 46 : 30), w: 55 * sc, v: 4 + (i % 3) * 2.5 };
    });
    this._precipG = efnSvg("g", { class: "precip" }, gSky);
    this._drops = [];
    for (let i = 0; i < 34; i++) {
      const el = efnSvg("line", { x1: 0, y1: 0, x2: -2, y2: 8 }, this._precipG);
      this._drops.push({ el, x: rnd() * G.W, y: rnd() * G.sky, v: 0.8 + rnd() * 0.5, sway: rnd() * 6.28 });
    }
    const A = G.arc, acy = 2 * A.apex - A.y0, acx = (A.x0 + A.x1) / 2;
    this._arcQ = { x0: A.x0, y0: A.y0, cx: acx, cy: acy, x1: A.x1 };
    this._skyMarks(gSky, defs);
    this._skyCursor(gSky);

    /* Flüsse (unter den Knoten) */
    const gFlow = efnSvg("g", { class: "flows" }, svg);
    this._ribs = {};
    // Fluss: Spur, Leuchten, Kern und Perlen. Geräte-Flüsse haben drei Perlen-Spuren (Sonne/Akku/Netz),
    // damit die Perlen im Verhältnis der Herkunft gemischt laufen.
    const mkRib = (k, d, dRev, nl = 1) => {
      const g = efnSvg("g", {}, gFlow);
      const trk = efnSvg("path", { class: "trk", d }, g);
      const glow = efnSvg("path", { class: "fl glow", d }, g);
      const core = efnSvg("path", { class: "fl core", d }, g);
      const lanes = [];
      for (let i = 0; i < nl; i++) lanes.push({ halo: efnSvg("path", { class: "fl halo2", d, "stroke-dasharray": `0 ${G.rib.gap}` }, g), base: 0 });
      for (const l of lanes) l.bead = efnSvg("path", { class: "fl bead", d, "stroke-dasharray": `0 ${G.rib.gap}` }, g);
      const all = [glow, core, ...lanes.flatMap((l) => [l.halo, l.bead])];
      for (const e of all) e.style.display = "none";
      this._ribs[k] = { g, trk, glow, core, lanes, all, d, dRev, rev: false, off: 0, on: false, speed: 0 };
    };
    const off = 6;
    const link = (A1, a1, B1, b1, k = 0.42) => {
      const [x0, y0] = efnPt(A1.x, A1.y, A1.r + off, a1), [x3, y3] = efnPt(B1.x, B1.y, B1.r + off, b1);
      const dist = Math.hypot(x3 - x0, y3 - y0) * k;
      const [ux, uy] = efnPt(0, 0, 1, a1), [vx, vy] = efnPt(0, 0, 1, b1);
      return `M${efnF(x0)} ${efnF(y0)}C${efnF(x0 + ux * dist)} ${efnF(y0 + uy * dist)} ${efnF(x3 + vx * dist)} ${efnF(y3 + vy * dist)} ${efnF(x3)} ${efnF(y3)}`;
    };
    mkRib("pvHome", link(G.pv, 180, G.home, 0, 0.3));
    mkRib("pvGrid", link(G.pv, 228, G.grid, 0, 0.45));
    if (c.battery) mkRib("pvBat", link(G.pv, 132, G.bat, 0, 0.45));
    mkRib("gridHome", link(G.grid, 90, G.home, 270, 0.3));
    if (c.battery) mkRib("batHome", link(G.bat, 270, G.home, 90, 0.3), null, c.battery_origin ? 3 : 1);
    if (c.battery) {
      // Akku ↔ Netz: Bogen unter dem Haus durch
      const [sx, sy] = efnPt(G.bat.x, G.bat.y, G.bat.r + off, 252), [ex, ey] = efnPt(G.grid.x, G.grid.y, G.grid.r + off, 108);
      const target = G.home.y + G.home.r + (G.wide ? 22 : 18), cyy = (target - 0.25 * sy) / 0.75, span = sx - ex;
      const c1x = sx - 0.2 * span, c2x = ex + 0.2 * span;
      const d = `M${efnF(sx)} ${efnF(sy)}C${efnF(c1x)} ${efnF(cyy)} ${efnF(c2x)} ${efnF(cyy)} ${efnF(ex)} ${efnF(ey)}`;
      const dRev = `M${efnF(ex)} ${efnF(ey)}C${efnF(c2x)} ${efnF(cyy)} ${efnF(c1x)} ${efnF(cyy)} ${efnF(sx)} ${efnF(sy)}`;
      mkRib("batGrid", d, dRev);
    }
    for (let i = 0; i < G.sat.max; i++) mkRib("sat" + i, "M0 0", null, 3);

    /* Knoten */
    const gNodes = efnSvg("g", { class: "nodes" }, svg);
    const node = (N, key, onTap, title) => {
      const g = efnSvg("g", { class: "node " + key }, gNodes);
      (this._nodeG = this._nodeG || {})[key] = g;
      if (onTap) {
        g.setAttribute("role", "button");
        g.setAttribute("tabindex", "0");
        g.addEventListener("click", onTap);
        g.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onTap(); } });
      }
      if (title) efnSvg("title", {}, g).textContent = title;
      return g;
    };
    const icon = (g, name, fb, cx, cy, size, cls = "ico") => {
      const p = efnSvg("path", { class: cls, transform: `translate(${efnF(cx - size / 2)} ${efnF(cy - size / 2)}) scale(${(size / 24).toFixed(3)})` }, g);
      this._iconTo(p, name, fb);
      return p;
    };
    const text = (g, x, y, size, cls, anchor = "middle") => efnSvg("text", { x: efnF(x), y: efnF(y), "font-size": size, class: cls, "text-anchor": anchor }, g);
    const valText = (g, x, y, size, cls = "val") => {
      const t = text(g, x, y, size, cls);
      const n = efnSvg("tspan", {}, t), un = efnSvg("tspan", { class: "unit", "font-size": efnF(size * 0.55), dx: efnF(size * 0.12) }, t);
      return { t, n, u: un };
    };
    const firstStr = () => { const s = this._sl().find((x) => x.entity); return (c.pv && c.pv.entity) || (s && s.entity); }, gridId = () => efnIds(c.grid.entity || (this._t.grid < 0 ? c.grid.export_entity : c.grid.import_entity))[0];

    // Sonne / PV
    {
      const N = G.pv, g = node(N, "pv", () => this._moreInfo(firstStr()), c.names.pv);
      this._auchWischen(g);
      this._pvAura = efnSvg("circle", { cx: N.x, cy: N.y, r: N.r + 30, fill: `url(#${u}apv)`, opacity: 0 }, g);
      efnSvg("circle", { cx: N.x, cy: N.y, r: N.r - N.rw / 2 - 3, fill: `url(#${u}disc)`, class: "edge" }, g);
      const SL = this._sl();
      const kw = SL.map((s) => (s.entity ? Number(s.kwp) || 0 : 0));
      const real = kw.filter((x) => x > 0), avg = real.length ? real.reduce((a, b) => a + b, 0) / real.length : 1;
      const share = SL.map((s, i) => (s.entity ? kw[i] || avg : avg * 0.5));
      const tot = share.reduce((a, b) => a + b, 0) || 1;
      const gap = SL.length > 1 ? 5 : 0;
      let a = 0;
      this._pvSegs = SL.map((s, i) => {
        const span = (360 * share[i]) / tot, a0 = a + gap / 2, a1 = a + span - gap / 2;
        a += span;
        const tr = efnSvg("path", { class: "rt" + (s.entity ? "" : " planned"), d: efnArc(N.x, N.y, N.r, a0, a1), "stroke-width": N.rw }, g);
        const fl = efnSvg("path", { class: "rf", stroke: col.pv, "stroke-width": N.rw }, g);
        if (!s.entity) fl.style.display = "none";
        const mk = efnSvg("line", { class: "soll" }, g); // Soll laut Prognose
        mk.style.display = "none";
        return { a0, a1, tr, fl, mk };
      });
      icon(g, "mdi:solar-power-variant", "pv", N.x, N.y - N.r * 0.4, N.r * 0.38);
      this._pvVal = valText(g, N.x, N.y + N.r * 0.18, f.val);
      this._pvSub = text(g, N.x, N.y + N.r * 0.46, f.tiny, "sub");
      // Beschriftung links, Strings rechts
      const L = G.pvLbl;
      const lh = f.sub * 1.4;
      this._pvL = [text(gNodes, L.x, L.y - lh, f.lbl, "lbl halo-s", "end"), text(gNodes, L.x, L.y + 3, f.sub, "sub halo-s", "end"), text(gNodes, L.x, L.y + 3 + lh, f.sub, "sub halo-s", "end")];
      this._pvL[0].textContent = c.names.pv;
      this._pvL1 = [efnSvg("tspan", {}, this._pvL[1]), efnSvg("tspan", {}, this._pvL[1])];
      const LS = this._legendList(SL), gStr = efnSvg("g", { class: "strl" }, gNodes);
      const LG = G.legend, rows = SL.length > 1 ? Math.min(LS.length, LG.rows) : 0, rh = f.tiny * (G.wide ? 1.75 : 1.65);
      const y0 = LG.y - ((rows - 1) * rh) / 2 + 4;
      const barW = G.wide ? 44 : 30, minW = f.tiny * (G.wide ? 5.3 : 4.2), maxW = Math.max(minW, Math.min(f.tiny * 15, G.W - LG.x - barW - 6 - f.tiny * (G.wide ? 9 : 4.6)));
      const breit = (el, s) => { el.textContent = s; let b = 0; try { b = el.getComputedTextLength(); } catch (e) { /* nicht sichtbar */ } return b || s.length * f.tiny * 0.56; };
      const probe = text(gStr, 0, 0, f.tiny, "sub", "start");
      const kurz = LS.slice(0, rows).map(({ s, i }) => { const voll = s.name || `String ${i + 1}`, mx = maxW + (c.clear_labels && !s.entity ? barW : 0); let k = voll; while (k.length > 2 && breit(probe, k) > mx - 6) k = k.replace(/…$/, "").slice(0, -1).trimEnd() + "…"; return { voll, k, b: breit(probe, k) }; });
      // ruhigere Beschriftung: Der Name der geplanten Strings („MPPT 3 + 4“) schiebt die Balken der anderen nicht nach rechts
      const nameW = Math.max(minW, ...kurz.filter((x, i) => !c.clear_labels || LS[i].s.entity).map((x) => x.b + 6));
      const plan = LS.slice(0, rows).reduce((m, { s }, i) => Math.max(m, s.entity ? 0 : Math.max(nameW, kurz[i].b + 6) + breit(probe, s.planned || this._T("planned"))), 0);
      probe.remove();
      this._legend = LS.slice(0, rows).map(({ s, i: si }, i) => {
        const y = y0 + i * rh;
        const nm = text(gStr, LG.x, y, f.tiny, "sub halo-s", "start");
        nm.textContent = kurz[i].k;
        if (kurz[i].k !== kurz[i].voll) efnSvg("title", {}, nm).textContent = kurz[i].voll;
        const bt = efnSvg("rect", { x: LG.x + nameW, y: y - 6, width: barW, height: 5, rx: 2.5, class: "bart" }, gStr);
        const bf = efnSvg("rect", { x: LG.x + nameW, y: y - 6, width: 0, height: 5, rx: 2.5, fill: col.pv }, gStr);
        const vt = text(gStr, LG.x + nameW + barW + 6, y, f.tiny, (s.entity ? "lv" : "sub") + " halo-s", "start");
        const bm = efnSvg("line", { class: "soll", y1: y - 8.5, y2: y + 1.5 }, gStr);
        bm.style.display = "none";
        if (!s.entity) { bt.style.display = "none"; bf.style.display = "none"; vt.setAttribute("x", efnF(LG.x + Math.max(nameW, kurz[i].b + 6))); vt.textContent = s.planned || this._T("planned"); }
        return { s, i: si, bf, vt, barW, bm, bx: LG.x + nameW };
      });
      if (rows && LS.length > rows) { const more = text(gStr, LG.x, y0 + rows * rh, f.tiny, "sub", "start"); more.textContent = `+${LS.length - rows} ${this._T("more")}`; }
      if (this._plate && rows) {
        const P = this._plate.r;
        P.setAttribute("x", efnF(LG.x - 9)); P.setAttribute("y", efnF(y0 - rh * 0.5 - 7)); P.setAttribute("height", efnF(rows * rh + 8));
        P.setAttribute("width", efnF(Math.min(G.W - LG.x + 7, Math.max(nameW + barW + 6 + f.tiny * (G.wide ? 8.2 : 4.4), plan) + 18)));
      }
    }
    // Haus
    {
      const N = G.home, g = node(N, "home", () => this._moreInfo((c.home && c.home.entity) || gridId()), c.names.home);
      efnSvg("circle", { cx: N.x, cy: N.y, r: N.r - N.rw / 2 - 3, fill: `url(#${u}disc)`, class: "edge" }, g);
      efnSvg("circle", { cx: N.x, cy: N.y, r: N.r, class: "rt", "stroke-width": N.rw, fill: "none" }, g);
      this._homeSegs = ["pv", "battery", "grid"].map((k) => efnSvg("path", { class: "rf", stroke: col[k], "stroke-width": N.rw }, g));
      this._homeStripe = efnSvg("path", { class: "rf stripe", stroke: col.grid, "stroke-width": efnF(N.rw * 0.5) }, g);
      icon(g, "mdi:home-lightning-bolt-outline", "home", N.x, N.y - N.r * 0.44, N.r * 0.34);
      this._homeVal = valText(g, N.x, N.y + N.r * 0.14, f.big);
      this._homeSub = text(g, N.x, N.y + N.r * 0.42, f.tiny * (c.clear_labels && !G.wide ? 0.92 : 1), "sub");
    }
    // Netz
    {
      const N = G.grid, g = node(N, "grid", () => this._moreInfo(gridId()), c.names.grid);
      efnSvg("circle", { cx: N.x, cy: N.y, r: N.r - N.rw / 2 - 3, fill: `url(#${u}disc)`, class: "edge" }, g);
      efnSvg("circle", { cx: N.x, cy: N.y, r: N.r, class: "rt", "stroke-width": N.rw, fill: "none" }, g);
      this._gridRing = efnSvg("path", { class: "rf", "stroke-width": N.rw }, g);
      icon(g, "mdi:transmission-tower", "grid", N.x, N.y - N.r * 0.42, N.r * 0.38);
      this._gridVal = valText(g, N.x, N.y + N.r * 0.2, f.small);
      this._gridSub = text(g, N.x, N.y + N.r * 0.52, f.tiny - 0.5, "sub");
      const side = !!G.sideLbl, lx = side ? N.x - N.r - 18 : N.x, ly = side ? N.y - 4 : N.y + N.r + 18, an = side ? "end" : "middle";
      this._gridL = [text(gNodes, lx, ly, f.lbl, "lbl", an), text(gNodes, lx, ly + f.sub * 1.4, f.sub, "sub", an)];
      this._gridL[0].textContent = c.names.grid;
    }
    // Akku: Flüssigkeit bis zum Ladestand
    if (c.battery) {
      const N = G.bat, g = node(N, "bat", () => this._openBattery(), c.battery.name || c.names.battery), ir = N.r - 4;
      this._batAura = efnSvg("circle", { cx: N.x, cy: N.y, r: N.r + 26, fill: `url(#${u}abat)`, opacity: 0 }, g);
      const clip = efnSvg("clipPath", { id: u + "bclip" }, defs);
      efnSvg("circle", { cx: N.x, cy: N.y, r: ir }, clip);
      efnSvg("circle", { cx: N.x, cy: N.y, r: ir, fill: `url(#${u}disc)` }, g);
      const lq = efnSvg("g", { "clip-path": `url(#${u}bclip)` }, g);
      this._liqBack = efnSvg("path", { class: "liqb", fill: c.colors.battery }, lq);
      this._liq = efnSvg("path", { fill: `url(#${u}liq)` }, lq);
      this._liqNet = efnSvg("path", { fill: `url(#${u}liqg)` }, lq);
      this._liqNet.style.display = "none";
      this._resv = efnSvg("line", { class: "resv", x1: N.x - ir, x2: N.x + ir }, lq);
      this._batRing = efnSvg("circle", { cx: N.x, cy: N.y, r: N.r, fill: "none", "stroke-width": 2.2, stroke: c.colors.battery }, g);
      this._batVal = valText(g, N.x, N.y + N.r * 0.08, f.val, "val halo bv");
      this._batVal.base = f.val; this._batVal.key = "";
      this._batSub = text(g, N.x, N.y + N.r * 0.42, f.tiny, "sub halo");
      this._waveAmp = null;
      const side = !!G.sideLbl, lx = side ? N.x + N.r + 18 : N.x, ly = side ? N.y - 12 : N.y + N.r + 18, an = side ? "start" : "middle";
      this._batL = [text(gNodes, lx, ly, f.lbl, "lbl", an), text(gNodes, lx, ly + f.sub * 1.4, f.sub, "sub", an), text(gNodes, lx, ly + f.sub * 2.8, f.sub, "sub", an)];
      this._batRoom = side ? G.W - lx - 8 : 2 * Math.min(lx, G.W - lx) - 12; // Platz für eine Zeile am Akku
      this._batMax = side ? G.W - lx : 2 * Math.min(lx, G.W - lx); this._batW = null; // bis ganz an den Rand
      if (c.battery_origin) {
        const t = text(gNodes, lx, ly + f.sub * (side ? 4.2 : 2.8), f.sub, "sub", an);
        const sp = (cls) => efnSvg("tspan", cls ? { class: cls } : {}, t);
        this._batO = { t, dotB: sp("lg-bat"), a: sp(), dotG: sp("lg-grid"), b: sp(), room: this._batRoom };
        this._batO.dotB.textContent = "● "; this._batO.dotG.textContent = "● ";
      } else this._batO = null;
      const nm = c.battery.name || c.names.battery;
      this._batL[0].textContent = !G.wide && nm.length > 14 ? c.names.battery : nm;
    } else this._liq = null;
    // Satelliten (Geräte im Fluss)
    this._sats = [];
    for (let i = 0; i < G.sat.max; i++) {
      const S = G.sat, g = efnSvg("g", { class: "node sat" }, gNodes);
      g.style.display = "none";
      g.setAttribute("role", "button");
      g.setAttribute("tabindex", "0");
      const sat = { g, i, id: null };
      const tap = () => { const r = sat.id && this._rowsById[sat.id]; if (r) this._moreInfo(r.def.info); else if (sat.slot && sat.slot.kind === "rest") this._moreInfo((c.home && c.home.entity) || gridId()); };
      g.addEventListener("click", tap);
      g.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); tap(); } });
      sat.aura = efnSvg("circle", { r: S.r + 16, opacity: 0.0 }, g);
      sat.disc = efnSvg("circle", { r: S.r, fill: `url(#${u}disc)`, class: "satd" }, g);
      sat.mix = ["pv", "battery", "grid"].map((k) => efnSvg("path", { class: "rf", stroke: col[k], "stroke-width": 2.6 }, g));
      sat.prog = efnSvg("path", { class: "prog" }, g);
      sat.icon = efnSvg("path", { class: "ico", transform: `translate(${efnF(-S.r * 0.45)} ${efnF(-S.r * 0.45)}) scale(${((S.r * 0.9) / 24).toFixed(3)})` }, g);
      sat.more = text(g, 0, 5, f.lbl + 1, "val");
      sat.name = text(g, 0, S.r + f.tiny * 1.45, f.tiny, "lbl");
      sat.val = text(g, 0, S.r + f.tiny * 2.8, f.tiny, "sub");
      sat.prg = text(g, 0, S.r + f.tiny * 4.1, f.tiny - 0.5, "sub prg");
      this._sats.push(sat);
    }
    // CO₂ (oben links) und Wetter (oben rechts)
    this._co2 = null;
    if (c.co2) {
      const x = G.wide ? 18 : 14, y = G.chip.y;
      const g = node({}, "chip co2" + (c.clear_labels ? " clr" : ""), () => this._moreInfo(c.co2.entity), this._T("co2.title"));
      this._auchWischen(g);
      efnSvg("rect", { x: x - 6, y: y - 18, width: G.wide ? 170 : 120, height: G.wide ? 48 : 40, fill: "transparent" }, g);
      const dot = efnSvg("circle", { cx: x + 5, cy: y - 5, r: 5 }, g);
      const v = text(g, x + 16, y + 1, G.wide ? 18 : 15, "val", "start");
      const s = text(g, x, y + (G.wide ? 19 : 16), f.tiny, "sub", "start");
      this._co2 = { dot, v, s };
    }
    this._wx = null;
    if (c.weather) {
      const xr = G.W - (G.wide ? 18 : 12), y = G.chip.y, is = G.wide ? 30 : 24;
      const g = node({}, "chip wx", () => this._moreInfo(c.weather.entity), this._T("weather"));
      this._auchWischen(g);
      efnSvg("rect", { x: xr - (G.wide ? 170 : 120), y: y - 20, width: G.wide ? 176 : 124, height: G.wide ? 48 : 40, fill: "transparent" }, g);
      const ic = efnSvg("path", { class: "wxi", transform: `translate(${efnF(xr - is)} ${efnF(y - is * 0.62)}) scale(${(is / 24).toFixed(3)})` }, g);
      const v = text(g, xr - is - 8, y + 1, G.wide ? 18 : 15, "val", "end");
      const s = text(g, xr - is - 8, y + (G.wide ? 19 : 16), f.tiny, "sub", "end");
      this._wx = { ic, v, s, cond: null };
    }
    this._ariaAt = 0;
    this._skyKey = null; // neue Farbverläufe: Himmel und Niederschlag neu setzen
    this._preKind = null;
    this._skyDrawn = false;
    this._fogDrawn = false;
  }

  /* ---------- Zeichnen ---------- */
  _rib(key, p, color, dt, rev = false, mix = null, coreC = null) {
    const r = this._ribs && this._ribs[key];
    if (!r) return;
    const G = this._G, col = this._config.colors, max = this._config.max_power, g = G.rib.gap;
    const on = p >= 5;
    if (on !== r.on) {
      r.on = on;
      r.laneSig = null;
      r.trk.classList.toggle("act", on);
      for (const e of r.all) e.style.display = "none";
      if (on) { r.glow.style.display = ""; r.core.style.display = ""; }
    }
    if (r.dRev && rev !== r.rev) { r.rev = rev; const d = rev ? r.dRev : r.d; for (const e of r.all) e.setAttribute("d", d); }
    if (!on) { r.speed = 0; return; }
    const q = Math.sqrt(Math.min(1, p / max));
    const w = G.rib.min + (G.rib.max - G.rib.min) * q;
    const wk = w.toFixed(1);
    if (r.w !== wk) {
      r.w = wk;
      r.core.setAttribute("stroke-width", wk);
      r.glow.setAttribute("stroke-width", (w * 3.4 + 4).toFixed(1));
      const bw = Math.max(2.8, w * 0.55 + 1.8);
      for (const l of r.lanes) { l.bead.setAttribute("stroke-width", bw.toFixed(1)); l.halo.setAttribute("stroke-width", (bw * 2.6).toFixed(1)); }
    }
    // Perlen: eine Farbe, oder gemischt nach Herkunft (12er-Muster, Farben gleichmäßig verteilt)
    let plan = null;
    if (mix && r.lanes.length === 3) {
      const sh = [mix.pv, mix.bat, mix.grid], P = 12;
      if (sh.filter((x) => x >= 0.04).length > 1) {
        const raw = sh.map((x) => x * P);
        const cnt = raw.map((x, i) => (sh[i] >= 0.04 ? Math.max(1, Math.floor(x)) : 0));
        let left = P - cnt.reduce((a, b) => a + b, 0);
        const ord = raw.map((x, i) => [x - Math.floor(x), i]).filter(([, i]) => sh[i] >= 0.04).sort((a, b) => b[0] - a[0]);
        for (let k = 0; left > 0 && ord.length; k++, left--) cnt[ord[k % ord.length][1]]++;
        while (left < 0) { const i = cnt.indexOf(Math.max(...cnt)); cnt[i]--; left++; }
        const cur = [0, 0, 0], pos = [[], [], []];
        for (let k = 0; k < P; k++) {
          for (let i = 0; i < 3; i++) cur[i] += cnt[i];
          let b = 0;
          for (let i = 1; i < 3; i++) if (cur[i] > cur[b]) b = i;
          pos[b].push(k);
          cur[b] -= P;
        }
        const big = sh.indexOf(Math.max(...sh));
        plan = { sig: cnt.join(","), core: coreC ? coreC : sh[big] >= 0.85 ? [col.pv, col.battery, col.grid][big] : "#8d939b",
          lanes: pos.map((ps, i) => ({ color: [col.pv, col.battery, col.grid][i], dash: ps.length ? ps.map((x, j) => `0 ${efnF(((j + 1 < ps.length ? ps[j + 1] : ps[0] + P) - x) * g)}`).join(" ") : null, base: ps.length ? ps[0] * g : 0 })) };
      }
    }
    // Akku → Haus: praktisch nur eine Herkunft (ab 96 %) – Perlen in deren Farbe, das Band bleibt grün
    if (!plan && mix && coreC) { const bc = mix.grid >= 0.5 ? col.grid : col.battery; if (bc !== color) plan = { sig: bc + coreC, core: coreC, lanes: r.lanes.map((l, i) => ({ color: bc, dash: i ? null : `0 ${g}`, base: 0 })) }; }
    if (!plan) plan = { sig: color, core: color, lanes: r.lanes.map((l, i) => ({ color, dash: i ? null : `0 ${g}`, base: 0 })) };
    const sig = plan.sig + (this._dark ? "d" : "l");
    if (r.laneSig !== sig) {
      r.laneSig = sig;
      r.glow.setAttribute("stroke", plan.core);
      r.core.setAttribute("stroke", plan.core);
      r.lanes.forEach((l, i) => {
        const pl = plan.lanes[i];
        const vis = !!pl.dash;
        l.bead.style.display = vis ? "" : "none";
        l.halo.style.display = vis ? "" : "none";
        if (!vis) return;
        l.base = pl.base;
        l.halo.setAttribute("stroke", pl.color);
        l.bead.setAttribute("stroke", this._dark ? efnMix(pl.color, "#ffffff", 0.55) : efnMix(pl.color, "#ffffff", 0.2));
        l.halo.setAttribute("stroke-dasharray", pl.dash);
        l.bead.setAttribute("stroke-dasharray", pl.dash);
      });
      r.drawn = false;
    }
    r.speed = 24 + 150 * q;
    if (dt || !r.drawn) {
      r.drawn = true;
      if (dt) r.off = (r.off - r.speed * dt) % 1e5;
      for (const l of r.lanes) {
        if (l.bead.style.display === "none") continue;
        const o = (r.off - l.base).toFixed(1);
        l.bead.setAttribute("stroke-dashoffset", o);
        l.halo.setAttribute("stroke-dashoffset", o);
      }
    }
  }

  // Gemeinsame Verläufe und Ausschnitte für die Kurven im Himmel
  _skyDefs(defs) {
    const G = this._G, col = this._config.colors, u = this._uid;
    const A0 = G.arc, ccy = 2 * A0.apex - A0.y0, ccx = (A0.x0 + A0.x1) / 2;
    const dome = efnSvg("clipPath", { id: u + "dome" }, defs);
    efnSvg("path", { d: `M${efnF(A0.x0)} ${A0.y0}Q${efnF(ccx)} ${efnF(ccy)} ${efnF(A0.x1)} ${A0.y0}Z` }, dome);
    const cgr = efnSvg("linearGradient", { id: u + "cv", x1: 0, y1: 0, x2: 0, y2: 1 }, defs);
    efnSvg("stop", { offset: 0, "stop-color": col.pv, "stop-opacity": 0.42 }, cgr);
    efnSvg("stop", { offset: 1, "stop-color": col.pv, "stop-opacity": 0.04 }, cgr);
    const sky = efnSvg("clipPath", { id: u + "cvsky" }, defs);
    efnSvg("rect", { x: efnF(A0.x0), y: 3, width: efnF(A0.x1 - A0.x0), height: efnF(A0.y0 - 3) }, sky);
    const ngr = efnSvg("linearGradient", { id: u + "nv", x1: 0, y1: 0, x2: 0, y2: 1 }, defs);
    efnSvg("stop", { offset: 0, "stop-color": col.battery, "stop-opacity": 0.5 }, ngr);
    efnSvg("stop", { offset: 1, "stop-color": col.battery, "stop-opacity": 0.06 }, ngr);
  }
  // Tageskurve (Füllung in _paintCurve): Sonne und Prognose auf die Kuppel unter dem Sonnenbogen beschnitten (der
  // Maßstab passt sie darunter), der Verbrauch nur auf den Himmel zwischen Aufgang und Untergang – seine Spitzen
  // dürfen über den Bogen hinausragen (0.6.2)
  _skyCurves(gSky, defs) {
    const G = this._G, c = this._config, col = c.colors, u = this._uid, f = G.f;
    this._skyDefs(defs);
    const A0 = G.arc;
    const cg = efnSvg("g", { class: "curve", "clip-path": `url(#${u}dome)` }, gSky);
    this._cvArea = efnSvg("path", { fill: `url(#${u}cv)` }, cg);
    this._cvFc = efnSvg("path", { class: "cvfc", stroke: col.pv }, cg);
    this._cvLine = efnSvg("path", { class: "cvline", stroke: col.pv }, cg);
    const hg = efnSvg("g", { class: "curve", "clip-path": `url(#${u}cvsky)` }, gSky);
    this._cvHome = efnSvg("path", { class: "cvhome" }, hg);
    // Nacht (Neo3): Ladestand seit Untergang (Fläche), Ausblick bis zum Aufgang (gestrichelt), danach Netz
    const ng = efnSvg("g", { class: "curve night" }, gSky);
    this._nv = { g: ng, area: efnSvg("path", { fill: `url(#${u}nv)` }, ng), fcA: efnSvg("path", { fill: `url(#${u}nv)`, opacity: 0.32 }, ng),
      line: efnSvg("path", { class: "cvline", stroke: col.battery }, ng), fc: efnSvg("path", { class: "cvfc nfc", stroke: col.battery }, ng),
      net: efnSvg("path", { class: "nnet", stroke: col.grid }, ng), mark: efnSvg("line", { class: "nmark", stroke: col.grid }, ng) };
    this._nv.lbl = efnSvg("text", { class: "sub nlbl halo-s", "text-anchor": "middle", "font-size": f.tiny }, ng);
    this._pkG = c.peak_icons ? efnSvg("g", { class: "peaks" }, gSky) : null;
    this._pkSig = null;
    efnSvg("title", {}, cg).textContent = this._T("cv.title");
    this._cvLeg = null;
    this._nvLeg = null;
    if (G.wide) {
      const lgx = A0.x0 + (c.clear_labels ? f.tiny * 0.72 * (this._clock(Date.now(), this._lang()).length + 2) : 0); // neben der Uhrzeit (auch „06:06 AM“)
      const lg = efnSvg("text", { x: efnF(lgx), y: A0.y0 + 16, "font-size": f.tiny - 0.5, class: "sub cvleg" }, gSky);
      const ln = efnSvg("text", { x: efnF(lgx), y: A0.y0 + 16, "font-size": f.tiny - 0.5, class: "sub cvleg" }, gSky);
      for (const [txt, cls] of [["▬ ", "lg-bat"], [this._T("n.battery") + "  "], ["╌ ", "lg-bat"], [this._T("nt.out") + "  "], ["— ", "lg-home"], [this._T("cv.home")]]) efnSvg("tspan", cls ? { class: cls } : {}, ln).textContent = txt;
      ln.style.display = "none";
      this._nvLeg = ln;
      const ts = (txt, cls) => { const t = efnSvg("tspan", cls ? { class: cls } : {}, lg); t.textContent = txt; return t; };
      ts("▬ ", "lg-pv"); ts(this._T("cv.pv") + "  "); ts("╌ ", "lg-pv"); ts(this._T("cv.fc") + "  "); ts("— ", "lg-home"); ts(this._T("cv.home"));
      lg.style.display = "none";
      this._cvLeg = lg;
    }
  }
  // Sonnenbogen, Sonne, Mond, Uhrzeiten von Auf- und Untergang (vor den Wolken)
  _skyMarks(gSky) {
    const G = this._G, c = this._config, col = c.colors, u = this._uid, f = G.f, A = G.arc, { cx: acx, cy: acy } = this._arcQ;
    efnSvg("path", { class: "arc", d: `M${efnF(A.x0)} ${A.y0}Q${efnF(acx)} ${efnF(acy)} ${efnF(A.x1)} ${A.y0}` }, gSky);
    this._arcDone = efnSvg("path", { class: "arcd", stroke: col.pv }, gSky);
    this._sunG = efnSvg("g", { class: "sun" }, gSky);
    this._sunGlow = efnSvg("circle", { r: 34, fill: `url(#${u}asun)` }, this._sunG);
    efnSvg("circle", { r: G.wide ? 11 : 9, fill: col.pv }, this._sunG);
    {
      // Mond: dunkle Scheibe, darauf der beleuchtete Teil (echte Phase)
      const mr = G.wide ? 12 : 9;
      const g = efnSvg("g", { class: "moon" }, gSky);
      g.style.display = "none";
      efnSvg("circle", { r: mr * 3, fill: `url(#${u}amoon)` }, g);
      efnSvg("circle", { r: mr, class: "mdark" }, g);
      this._moon = { g, lit: efnSvg("path", { class: "mlit" }, g), r: mr, key: null };
    }
    if (this._pkG) gSky.appendChild(this._pkG); // Symbole der Spitzen über Wolken und Regen
    // Schriftgrund: hält die Kurve hinter „Sonne“ und den Strings zurück, damit die Schrift lesbar bleibt
    this._plate = c.clear_labels ? { l: efnSvg("rect", { class: "plate", rx: 10, width: 0, height: 0 }, gSky), r: efnSvg("rect", { class: "plate strl", rx: 10, width: 0, height: 0 }, gSky), key: "" } : null;
    // Uhrzeiten von Auf- und Untergang: unter der Grundlinie, dort läuft keine Kurve durch
    const lx = c.clear_labels ? { y: A.y0 + (G.wide ? 16 : 13), a: "start", b: "end" } : { y: A.y0 - 9, a: "middle", b: "middle" };
    this._riseT = efnSvg("text", { class: "sunlbl halo-s", x: efnF(A.x0), y: lx.y, "text-anchor": lx.a, "font-size": f.tiny }, gSky);
    this._setT = efnSvg("text", { class: "sunlbl halo-s", x: efnF(A.x1), y: lx.y, "text-anchor": lx.b, "font-size": f.tiny }, gSky);
  }
  // Rückblick: Zeiger (Linie bis zum Bogen), Uhrzeit-Etikett und die Wischfläche über dem ganzen Himmel
  _skyCursor(gSky) {
    const G = this._G, f = G.f, A = G.arc;
    const g = efnSvg("g", { class: "rpc" }, gSky);
    g.style.display = "none";
    const fs = f.tiny + 1.5, ph = Math.round(fs * 1.75);
    this._rpCur = { g, line: efnSvg("line", { class: "rpl" }, g), dot: efnSvg("circle", { class: "rpd", r: G.wide ? 3.5 : 3 }, g),
      pill: efnSvg("rect", { class: "rpp", height: ph, rx: ph / 2 }, g), txt: efnSvg("text", { class: "rpt", "text-anchor": "middle", "font-size": efnF(fs) }, g), ph, fs };
    const hit = efnSvg("rect", { class: "rph", x: 0, y: 0, width: G.W, height: efnF(A.y0 + (G.wide ? 12 : 8)), fill: "transparent",
      role: "button", tabindex: 0, "aria-label": this._T("rp.aria") }, gSky);
    efnSvg("title", {}, hit).textContent = this._T("rp.hint");
    this._bindScrub(hit);
  }

  _paint(dt) {
    const G = this._G, c = this._config;
    if (!G || !this._hass || !this._t.ok || !this._svg) return;
    const t = this._t, d = this._d.strings ? this._d : t, ok = t.ok, col = c.colors, f = G.f;
    const lang = this._lang(), T = (k, v) => this._T(k, v);
    const W = (w) => this._fmtW(w, lang), K = (v, u) => this._fmtK(v, lang, u);
    const setV = (o, w, isOk = true) => { if (!isOk) { this._txt(o.n, "–"); this._txt(o.u, ""); return; } const [n, un] = this._fmtWp(w, lang); this._txt(o.n, n); this._txt(o.u, un); };
    const bal = ok.grid && ok.home && ok.bat;
    const fl = bal ? this._flows(d) : EFN_ZERO;
    const tot = fl.pvHome + fl.batHome + fl.gridHome;
    const mix = tot > 0 ? { pv: fl.pvHome / tot, bat: fl.batHome / tot, grid: fl.gridHome / tot } : null;
    this._mix = mix;
    const NA = T("na");
    // Tageswerte: im Rückblick von Mitternacht bis zur Rückblick-Zeit
    const e = this._eShown(), rp = this._rp, hd = rp ? T("till", { t: this._clock(rp.t, lang) }) : T("today");
    // Handy im Rückblick: „bis 16:50 …“ ragte links hinaus; passt es nicht (und in Neo3 immer), steht nur die Uhrzeit davor.
    // Reicht auch das nicht (Englisch mit AM/PM), fällt die Einheit weg
    const zeile = (s, platz) => {
      if (!rp || !((!G.wide && c.design === "neo3") || s.length * f.sub * 0.46 > platz)) return s;
      const k = s.replace(hd, this._clock(rp.t, lang));
      return k.length * f.sub * 0.49 > platz ? k.replace(/\s*kWh$/, "") : k;
    };

    // Flüsse
    this._rib("pvHome", fl.pvHome, col.pv, dt);
    this._rib("pvBat", fl.pvBat, col.pv, dt);
    this._rib("pvGrid", fl.pvGrid, col.pv, dt);
    this._rib("gridHome", fl.gridHome, col.grid, dt);
    // Akku-Herkunft: q = Netzanteil im Akku; die Perlen Akku → Haus laufen im selben Verhältnis gemischt
    const q = c.battery_origin ? this._qAt() : null;
    this._rib("batHome", fl.batHome, col.battery, dt, false, q != null && q > 0.03 ? { pv: 0, bat: 1 - q, grid: q } : null, col.battery);
    const nt = this._nightNow(), sim = nt ? this._sim(nt) : null;
    // Akku ↔ Netz erst ab 30 W: darunter ist es Regel-Rauschen zwischen Gleichstrom- und Netzmessung
    if (fl.batGrid >= fl.gridBat) this._rib("batGrid", fl.batGrid >= 30 ? fl.batGrid : 0, col.battery, dt, false);
    else this._rib("batGrid", fl.gridBat >= 30 ? fl.gridBat : 0, col.grid, dt, true);
    this._paintSats(dt, mix, W);

    // Sonne / PV
    const SL = this._sl();
    const kwTot = this._kwTot(), eins = SL.filter((s) => s.entity).length === 1;
    const pvFrac = kwTot ? d.pv / (kwTot * 1000) : d.pv / c.max_power;
    setV(this._pvVal, d.pv, ok.pv);
    this._txt(this._pvSub, ok.pv && kwTot ? `${Math.round(pvFrac * 100)}${this._pzl()}%` : "");
    // Soll laut Prognose: Marke je String; deutlich darunter (< 50 % ab 100 W Soll) wird sie orange
    const ex = c.sky !== false && c.day_curve !== false ? this._expect() : null;
    let exTot = 0, low = false;
    (this._pvSegs || []).forEach((sg, i) => {
      const s = SL[i];
      if (!s || !s.entity) return;
      const p = ok.strings && ok.strings[i] ? d.strings[i] || 0 : 0;
      const q = efnClamp(s.kwp ? p / (s.kwp * 1000) : eins ? pvFrac : d.pv > 0 ? p / d.pv : 0, 0, 1);
      this._attr(sg.fl, "d", efnArc(G.pv.x, G.pv.y, G.pv.r, sg.a0, sg.a0 + (sg.a1 - sg.a0) * q));
      const e = ex && ex[i] != null && s.kwp ? ex[i] : null;
      const show = e != null && e >= Number(s.kwp) * 10; // ab 1 % der Modulleistung
      this._show(sg.mk, show);
      if (show) {
        exTot += e;
        const lo = e >= 100 && p < e * 0.5;
        const a = sg.a0 + (sg.a1 - sg.a0) * efnClamp(e / (s.kwp * 1000), 0, 1);
        const [x1, y1] = efnPt(G.pv.x, G.pv.y, G.pv.r - G.pv.rw / 2 - 3, a), [x2, y2] = efnPt(G.pv.x, G.pv.y, G.pv.r + G.pv.rw / 2 + 4, a);
        this._attr(sg.mk, "x1", efnF(x1)); this._attr(sg.mk, "y1", efnF(y1)); this._attr(sg.mk, "x2", efnF(x2)); this._attr(sg.mk, "y2", efnF(y2));
        sg.mk.classList.toggle("lo", lo);
      }
    });
    (this._legend || []).forEach((lg) => {
      const s = lg.s, i = lg.i;
      if (!s.entity) return;
      const p = ok.strings && ok.strings[i] ? d.strings[i] || 0 : 0;
      const q = s.kwp ? p / (s.kwp * 1000) : null;
      this._attr(lg.bf, "width", efnF(lg.barW * efnClamp(q != null ? q : d.pv > 0 ? p / d.pv : 0, 0, 1)));
      const e = ex && ex[i] != null && s.kwp && ex[i] >= Number(s.kwp) * 10 ? ex[i] : null;
      this._show(lg.bm, e != null);
      if (e != null) { const x = efnF(lg.bx + lg.barW * efnClamp(e / (s.kwp * 1000), 0, 1)); this._attr(lg.bm, "x1", x); this._attr(lg.bm, "x2", x); lg.bm.classList.toggle("lo", e >= 100 && p < e * 0.5); }
      this._txt(lg.vt, !this._state(s.entity) ? T("missing") : ok.strings && !ok.strings[i] ? "–" : W(p) + (q != null && G.wide ? ` · ${Math.round(q * 100)}${this._pzl()}%` : ""));
    });
    this._attr(this._pvAura, "opacity", (d.pv > 15 ? 0.25 + 0.75 * Math.min(1, pvFrac * 1.5) : 0).toFixed(2));
    const night = t.elev != null ? t.elev < -0.5 : d.pv < 5;
    const st = this._sunTimes();
    let l2 = "";
    if (!ok.pv) l2 = NA;
    else if (night && d.pv < 5) l2 = nt && G.wide && this._fcNextWh > 50 ? T("nt.rise", { t: this._clock(nt.b, lang), k: K(this._fcNextWh / 1000) }) : st ? T("night_rise", { t: this._clock(st.rise, lang) }) : T("night");
    else if (kwTot) l2 = T("of_kwp", { p: Math.round(pvFrac * 100), k: kwTot.toLocaleString(lang, { maximumFractionDigits: 1 }) });
    low = exTot >= 100 && d.pv < exTot * 0.5; // gesamt deutlich unter der Prognose
    let l2b = "";
    if (ok.pv && !(night && d.pv < 5) && kwTot && exTot > 0) {
      const ep = Math.round((100 * exTot) / (kwTot * 1000));
      l2 = G.wide ? l2 : `${Math.round(pvFrac * 100)}${this._pzl()}%`;
      l2b = ` · ${T("expected", { p: ep })}`;
    }
    this._txt(this._pvL1[0], l2);
    this._txt(this._pvL1[1], l2b);
    this._pvL1[1].classList.toggle("lo", low);
    this._txt(this._pvL[2], e && e.has.pv ? zeile(this._fcDayWh > 50 ? `${hd} ${T("of_fc", { a: K(e.pv, false), b: K(this._fcDayWh / 1000) })}` : `${hd} ${K(e.pv)}`, G.pvLbl.x) : "");

    if (this._plate) {
      const P = this._plate, key = this._pvL.map((x) => x.textContent.length).join("|") + "|" + this._gkey;
      if (P.key !== key) {
        let w = 0;
        for (const x of this._pvL) { try { w = Math.max(w, x.getComputedTextLength()); } catch (_) { /* unsichtbar */ } }
        if (w > 0) {
          P.key = key;
          const L = G.pvLbl, lh = f.sub * 1.4, mitte = !!(l2 || l2b), n = 1 + (mitte ? 1 : 0) + (this._pvL[2].textContent ? 1 : 0);
          this._attr(this._pvL[2], "y", efnF(L.y + 3 + (mitte ? lh : 0))); // ohne kWp und Prognose keine leere Zeile
          P.l.setAttribute("x", efnF(L.x - w - 9)); P.l.setAttribute("width", efnF(w + 18));
          P.l.setAttribute("y", efnF(L.y - lh - f.lbl * 1.2)); P.l.setAttribute("height", efnF(lh * n + f.lbl * 0.75));
        }
      }
    }

    // Haus: Ring = Herkunft gerade jetzt
    setV(this._homeVal, d.home, ok.home);
    const aut = d.home > 0 ? efnClamp(1 - fl.imp / d.home, 0, 1) : 1;
    // Mit bekannter Akku-Herkunft (Neo3) zählt Netzstrom aus dem Akku nicht als eigener Strom
    const own = q == null || !mix ? null : efnClamp(mix.pv + mix.bat * (1 - q), 0, 1);
    const ownT = own != null ? T("sun_own", { p: Math.round(own * 100) }) : T("own", { p: Math.round(aut * 100) });
    this._txt(this._homeSub, bal ? ownT : NA);
    {
      const N = G.home, parts = mix ? [mix.pv, mix.bat, mix.grid] : [0, 0, 0];
      const n = parts.filter((x) => x > 0.004).length, gap = n > 1 ? 4 : 0;
      let a = 0;
      parts.forEach((sh, i) => {
        const span = 360 * sh;
        this._attr(this._homeSegs[i], "d", sh > 0.004 ? efnArc(N.x, N.y, N.r, a + gap / 2, a + span - gap / 2) : "");
        if (i === 1) {
          // Streifen im Akku-Abschnitt: dieser Teil kam ursprünglich aus dem Netz
          const len = (span - gap) * (q || 0);
          this._attr(this._homeStripe, "d", q > 0.03 && len > 3 ? efnArc(N.x, N.y, N.r, a + span - gap / 2 - len, a + span - gap / 2) : "");
        }
        a += span;
      });
    }
    if (this._headNow) this._txt(this._headNow, bal ? ownT : "");

    // Netz
    {
      const N = G.grid, imp = Math.max(0, d.grid), exp = Math.max(0, -d.grid), p = Math.max(imp, exp);
      setV(this._gridVal, p, ok.grid);
      this._txt(this._gridSub, !ok.grid ? "" : exp >= 5 && exp >= imp ? `↑ ${T("export")}` : imp >= 5 ? `↓ ${T("import")}` : T("idle"));
      const q = Math.min(1, p / c.max_power), span = p >= 5 ? Math.max(4, 360 * Math.sqrt(q) * 0.999) : 0;
      const isExp = exp > imp;
      this._attr(this._gridRing, "d", span ? (isExp ? efnArc(N.x, N.y, N.r, -span, 0) : efnArc(N.x, N.y, N.r, 0, span)) : "");
      this._attr(this._gridRing, "stroke", isExp ? col.pv : col.grid);
      this._txt(this._gridL[1], e && e.has.grid ? zeile(`${hd} ↓${K(e.imp, false)} ↑${K(e.exp)}`, G.wide ? N.x - N.r - 18 : 2 * N.x) : "");
    }

    // Akku
    if (c.battery && this._liq) {
      const N = G.bat, ir = N.r - 4, soc = d.soc;
      this._txt(this._batVal.n, d.socA == null ? "–" : this._fmtSoc(d.socA, lang));
      this._txt(this._batVal.u, soc == null ? "" : "%");
      this._fitBat(ir);
      const chg = Math.max(0, -d.bat), dis = Math.max(0, d.bat);
      const moving = ok.bat && (chg > 30 || dis > 30);
      this._txt(this._batSub, !ok.bat ? "" : chg > 30 ? `▲ ${W(chg)}` : dis > 30 ? `▼ ${W(dis)}` : "");
      const low = soc != null && soc < 15;
      const lc = low ? "#E0A100" : col.battery;
      this._attr(this._batRing, "stroke", lc);
      this._attr(this._liqBack, "fill", lc);
      this._attr(this._liqStops[0], "stop-color", efnMix(lc, "#ffffff", 0.28));
      this._attr(this._liqStops[1], "stop-color", lc);
      this._attr(this._batAura, "opacity", moving ? "1" : "0");
      const amp = moving ? (G.wide ? 3.2 : 2.6) : 1.1;
      if (this._waveAmp !== amp) {
        this._waveAmp = amp;
        const lam = ir * 0.95, wave = (a) => { let s = `M${efnF(-2 * ir)} 0`; for (let x = -2 * ir, k = 0; x < 2.2 * ir; x += lam / 2, k++) s += `q${efnF(lam / 4)} ${efnF(k % 2 ? a * 2 : -a * 2)} ${efnF(lam / 2)} 0`; return s + `V${efnF(2.4 * ir)}H${efnF(-2 * ir)}Z`; };
        this._liq.setAttribute("d", wave(amp));
        this._liqBack.setAttribute("d", wave(amp * 0.8));
        if (this._liqNet) this._liqNet.setAttribute("d", wave(amp * 0.7));
        this._lam = lam;
      }
      if (dt) this._ph.wave = (this._ph.wave + dt * (moving ? 26 : 7)) % this._lam;
      const lvl = N.y + ir - (2 * ir * efnClamp(soc == null ? 0 : soc, 0, 100)) / 100;
      const ph = this._ph.wave;
      this._attr(this._liq, "transform", `translate(${efnF(N.x - ph)} ${efnF(lvl)})`);
      this._attr(this._liqBack, "transform", `translate(${efnF(N.x - this._lam + ph * 0.7)} ${efnF(lvl - 1.5)})`);
      {
        // Netzanteil als untere Schicht (Höhe = Anteil am Ladestand)
        const on = q != null && soc != null && q > 0.03;
        this._show(this._liqNet, on);
        if (on) {
          const ln = N.y + ir - (2 * ir * efnClamp(soc * q, 0, 100)) / 100;
          this._attr(this._liqNet, "transform", `translate(${efnF(N.x - this._lam * 0.5 + ph * 0.45 - this._lam * 0.5)} ${efnF(ln)})`);
        }
        if (this._batO) {
          this._show(this._batO.t, q != null && soc != null);
          if (q != null) {
            const g = Math.round(q * 100);
            // drei Fassungen je nach Platz: beide Anteile ausgeschrieben, beide kurz, nur der größere
            const fits = (a, b) => (a.length + b.length + 6) * f.sub * 0.5 <= this._batO.room;
            const sun = { p: 100 - g }, net = { p: g }, sL = T("bo.sun_l", sun), gL = T("bo.grid_l", net), sK = T("bo.sun", sun), gK = T("bo.grid", net);
            const lang2 = fits(sL, gL), kurz = fits(sK, gK), one = !lang2 && !kurz;
            const sB = g < 100 && !(one && g >= 50), sG = g > 0 && !(one && g < 50);
            this._show(this._batO.dotB, sB); this._show(this._batO.a, sB); this._show(this._batO.dotG, sG); this._show(this._batO.b, sG);
            this._txt(this._batO.a, (lang2 || one ? sL : sK) + (sB && sG ? "  " : ""));
            this._txt(this._batO.b, lang2 || one ? gL : gK);
          }
        }
      }
      const res = d.reserve;
      if (res != null && res > 0) { const ry = efnF(N.y + ir - (2 * ir * efnClamp(res, 0, 100)) / 100); this._attr(this._resv, "y1", ry); this._attr(this._resv, "y2", ry); this._show(this._resv, true); }
      else this._show(this._resv, false);
      // Zeitschätzung (wie energiefluss-card)
      const cap = (Number(c.battery.capacity_kwh) || 0) * 1000;
      let s1 = ok.bat ? T("bat.wait") : NA, s2 = "";
      if (rp) { if (ok.bat && chg > 30) s1 = T("bat.chg", { w: W(chg) }); else if (ok.bat && dis > 30) s1 = T("bat.dis", { w: W(dis) }); } // Rückblick: keine Zeitschätzung
      else if (ok.bat && chg > 30) { s1 = T("bat.chg", { w: W(chg) }); if (cap && soc != null) { s2 = this._batBis("bat.full", (((100 - soc) / 100) * cap) / chg, lang); } }
      else if (ok.bat && dis > 30) { s1 = T("bat.dis", { w: W(dis) }); if (cap && soc != null) { const r0 = res != null ? res : 5; s2 = this._batBis("bat.empty", (((soc - r0) / 100) * cap) / dis, lang); } }
      // Neo3, nachts: der Ausblick mit dem üblichen Verbrauch je Uhrzeit (wie in der Akku-Steuerung) statt der Leistung dieser Sekunde
      if (!rp && sim && sim.kind === "charge" && sim.full) s2 = this._batBis("bat.full", (sim.full - Date.now()) / 3600e3, lang) || T("bat.full", { t: `~${this._clock(sim.full, lang)}` });
      if (!rp && sim && sim.kind === "use") s2 = sim.empty ? T("bat.empty", { t: `~${this._clock(sim.empty, lang)}` }) : G.wide && T("nt.sun_l", { p: Math.round(sim.end) }).length * f.sub * 0.5 <= this._batRoom ? T("nt.sun_l", { p: Math.round(sim.end) }) : T("nt.sun");
      if (G.wide) {
        this._txt(this._batL[1], s2 || s1);
        this._txt(this._batL[2], e && e.has.bat ? zeile(`${hd} +${K(e.bin, false)} / −${K(e.bout)}`, this._batRoom + 8) : "");
      } else {
        this._txt(this._batL[1], s2 || s1);
        this._txt(this._batL[2], "");
      }
    }

    // CO₂ und Wetter
    if (this._co2) {
      const v = this._num(c.co2.entity, { power: false }), fos = c.co2.fossil_entity ? this._num(c.co2.fossil_entity, { power: false }) : null;
      const cls = v == null ? "na" : v < c.co2.good_below ? "good" : v > c.co2.bad_above ? "bad" : "mid";
      this._attr(this._co2.dot, "class", "co2 " + cls);
      this._txt(this._co2.v, v == null ? "CO₂ –" : `${Math.round(v)} g/kWh`);
      const word = cls === "na" ? NA : T("co2." + cls);
      const foss = fos != null && G.wide ? ` · ${T("co2.fossil", { p: `${Math.round(fos)}${this._pzl()}%` })}` : "";
      this._txt(this._co2.s, `${T("co2.title")} · ${word}${foss}`);
    }
    if (this._wx) {
      const s = this._state(c.weather.entity);
      const cond = s ? s.state : null, info = EFN_WX[cond] ? [T("wx." + cond), EFN_WX[cond]] : [cond && cond !== "unavailable" && cond !== "unknown" ? efnPretty(cond, this._l) : T("na"), "mdi:weather-cloudy"];
      if (this._wx.cond !== cond) { this._wx.cond = cond; this._iconTo(this._wx.ic, (night && cond === "sunny") ? "mdi:weather-night" : info[1], "cloud"); }
      const tmp = s && s.attributes ? Number(s.attributes.temperature) : NaN;
      this._txt(this._wx.v, isFinite(tmp) ? `${tmp.toLocaleString(lang, { maximumFractionDigits: 1 })} ${(s.attributes.temperature_unit || "°C")}` : "–");
      this._txt(this._wx.s, info[0]);
    }

    this._paintSky(dt, pvFrac, night, st, nt);

    // Barrierefreiheit (selten)
    if (!this._ariaAt || Date.now() - this._ariaAt > 10000) {
      this._ariaAt = Date.now();
      const parts = [`${c.names.pv} ${W(d.pv)}`, `${c.names.home} ${W(d.home)}`];
      if (c.battery && d.soc != null) parts.push(`${c.names.battery} ${this._fmtSoc(d.socA, lang)}${this._pzl()}%`);
      parts.push(`${c.names.grid} ${T(fl.exp > fl.imp ? "export" : "import")} ${W(Math.max(fl.exp, fl.imp))}`);
      if (own != null) parts.push(T("sun_home", { p: Math.round(own * 100) }));
      this._svg.setAttribute("aria-label", T("flow") + ": " + parts.join(", "));
      // dieselben Werte an den Knoten: Die Karte ist eine Gruppe mit Knöpfen, kein Bild
      const N = this._nodeG || {}, bat = c.battery ? `${c.names.battery}${d.soc != null ? ` ${this._fmtSoc(d.socA, lang)}${this._pzl()}%` : ""}` : "";
      this._attr(N.pv, "aria-label", parts[0]); this._attr(N.home, "aria-label", parts[1]);
      this._attr(N.bat, "aria-label", bat + (q != null ? `, ${T("bo.aria", { p: Math.round(q * 100) })}` : ""));
      this._attr(N.grid, "aria-label", `${c.names.grid} ${T(fl.exp > fl.imp ? "export" : "import")} ${W(Math.max(fl.exp, fl.imp))}`);
    }
  }

  // Sonnenauf- und -untergang aus sun.sun: am Tag liegt next_rising schon morgen (−24 h ≈ heute)
  _sunTimes() {
    if (this._rp) {
      // Rückblick: Sonne zur Rückblick-Zeit auf dem heutigen Bogen; „Aufgang“ ist nach Sonnenuntergang der von morgen
      const dt = this._dayTimes(), T = this._rp.t;
      if (!dt || dt.set <= dt.rise) return null;
      return { rise: T > dt.set ? dt.rise + 864e5 : dt.rise, set: dt.set, up: T >= dt.rise && T <= dt.set, frac: (T - dt.rise) / (dt.set - dt.rise) };
    }
    const s = this._state(this._config.sun_entity || "sun.sun");
    if (!s || !s.attributes) return null;
    const nr = Date.parse(s.attributes.next_rising), ns = Date.parse(s.attributes.next_setting);
    if (!isFinite(nr) || !isFinite(ns)) return null;
    const up = s.state === "above_horizon";
    const rise = up ? nr - 864e5 : nr, set = ns;
    return { rise, set, up, frac: (Date.now() - rise) / (set - rise) };
  }

  _paintSky(dt, pvFrac, night, st, nt = null) {
    const c = this._config, G = this._G, dark = this._dark;
    const el = this._t.elev;
    const wx = c.weather ? this._state(c.weather.entity) : null;
    const sw = (wx && EFN_SKY_WX[wx.state]) || [0];
    const cloud = c.sky ? sw[0] || 0 : 0, fog = c.sky && !!sw[1], pre = c.sky ? sw[2] || null : null;
    // Farbe: Nacht → Dämmerung → Tag, Wolken grauen ein
    const P = dark
      ? [[-12, [14, 22, 66], 0.85], [-3, [22, 30, 80], 0.75], [3, [140, 80, 50], 0.5], [12, [40, 92, 150], 0.55]]
      : [[-12, [122, 136, 196], 0.38], [-3, [150, 160, 210], 0.38], [3, [255, 190, 130], 0.5], [12, [140, 196, 245], 0.5]];
    const e0 = el == null ? (night ? -12 : 20) : el;
    let rgb = P[0][1], op = P[0][2];
    if (e0 >= P[P.length - 1][0]) { rgb = P[P.length - 1][1]; op = P[P.length - 1][2]; }
    else for (let i = 0; i < P.length - 1; i++) {
      if (e0 >= P[i][0] && e0 < P[i + 1][0]) {
        const k = (e0 - P[i][0]) / (P[i + 1][0] - P[i][0]);
        rgb = P[i][1].map((v, j) => v + (P[i + 1][1][j] - v) * k);
        op = P[i][2] + (P[i + 1][2] - P[i][2]) * k;
        break;
      }
    }
    const gray = dark ? [58, 64, 74] : [168, 176, 186], gk = Math.max(cloud, fog ? 0.7 : 0) * 0.65;
    rgb = rgb.map((v, j) => Math.round(v + (gray[j] - v) * gk));
    if (!c.sky) op = 0;
    const hex = "#" + rgb.map((v) => v.toString(16).padStart(2, "0")).join("");
    const key = hex + op.toFixed(2);
    if (this._skyKey !== key) {
      this._skyKey = key;
      this._skyStops.forEach((s, i) => { s.setAttribute("stop-color", hex); s.setAttribute("stop-opacity", (op * [1, 0.45, 0][i]).toFixed(3)); });
    }
    const starOp = c.sky ? efnClamp((-(e0) - 2) / 8, 0, 1) * (1 - cloud * 0.85) * (fog ? 0.3 : 1) : 0;
    this._attr(this._stars, "opacity", starOp.toFixed(2));
    // Sonne auf dem Tagesbogen
    const Q = this._arcQ;
    const lang = this._lang();
    const day = this._dayTimes();
    if (day) {
      this._txt(this._riseT, nt ? `↓ ${this._clock(nt.a, lang)}` : `↑ ${this._clock(day.rise, lang)}`);
      this._txt(this._setT, nt ? `${this._clock(nt.b, lang)} ↑` : `${this._clock(day.set, lang)} ↓`);
    } else { this._txt(this._riseT, ""); this._txt(this._setT, ""); }
    const up = st ? st.up && st.frac > 0 && st.frac < 1 : !night;
    if (st && up) {
      const tt = efnClamp(st.frac, 0, 1), m = 1 - tt;
      const bx = m * m * Q.x0 + 2 * m * tt * Q.cx + tt * tt * Q.x1, by = m * m * Q.y0 + 2 * m * tt * Q.cy + tt * tt * Q.y0;
      const qx = Q.x0 + tt * (Q.cx - Q.x0), qy = Q.y0 + tt * (Q.cy - Q.y0);
      this._attr(this._arcDone, "d", `M${efnF(Q.x0)} ${efnF(Q.y0)}Q${efnF(qx)} ${efnF(qy)} ${efnF(bx)} ${efnF(by)}`);
      this._attr(this._sunG, "transform", `translate(${efnF(bx)} ${efnF(by)})`);
      this._attr(this._sunGlow, "r", efnF((G.wide ? 22 : 17) + (G.wide ? 34 : 24) * Math.min(1, Math.sqrt(Math.max(0, pvFrac)) * 1.3)));
      this._attr(this._sunG, "opacity", (1 - cloud * 0.45).toFixed(2));
      this._show(this._sunG, true);
      this._show(this._arcDone, true);
    } else { this._show(this._sunG, false); this._show(this._arcDone, false); }
    this._show(this._moon.g, !!nt);
    if (nt) {
      const tt = efnClamp((Date.now() - nt.a) / (nt.b - nt.a), 0, 1), m = 1 - tt;
      const bx = m * m * Q.x0 + 2 * m * tt * Q.cx + tt * tt * Q.x1, by = m * m * Q.y0 + 2 * m * tt * Q.cy + tt * tt * Q.y0;
      const qx = Q.x0 + tt * (Q.cx - Q.x0), qy = Q.y0 + tt * (Q.cy - Q.y0);
      this._attr(this._arcDone, "d", `M${efnF(Q.x0)} ${efnF(Q.y0)}Q${efnF(qx)} ${efnF(qy)} ${efnF(bx)} ${efnF(by)}`);
      this._show(this._arcDone, true);
      this._attr(this._moon.g, "transform", `translate(${efnF(bx)} ${efnF(by)})`);
      this._attr(this._moon.g, "opacity", (1 - cloud * 0.35).toFixed(2));
      const p = efnMoon(Date.now()), key = p.toFixed(2);
      if (this._moon.key !== key) {
        this._moon.key = key;
        // zunehmend: rechts beleuchtet; Schattengrenze = halbe Ellipse
        const r0 = this._moon.r, k = Math.cos(2 * Math.PI * p), wax = p < 0.5;
        this._moon.lit.setAttribute("d", `M0 ${-r0}A${r0} ${r0} 0 0 1 0 ${r0}A${efnF(Math.abs(k) * r0)} ${r0} 0 0 ${k > 0 ? 0 : 1} 0 ${-r0}Z`);
        if (wax) this._moon.lit.removeAttribute("transform"); else this._moon.lit.setAttribute("transform", "scale(-1 1)");
      }
    }
    this._attr(this._arcDone, "stroke", nt ? "#8C9CD0" : c.colors.pv);
    // Wolken, Nebel, Niederschlag. Wolken und Nebel ziehen langsam: nur ca. 8× je Sekunde neu zeichnen.
    const nCl = Math.round(cloud * 4);
    this._skyAcc = (this._skyAcc || 0) + (dt || 0);
    const sdt = this._skyAcc >= 0.12 || !this._skyDrawn ? this._skyAcc : 0;
    if (sdt || !this._skyDrawn) { this._skyAcc = 0; this._skyDrawn = true; }
    this._clouds.forEach((cl, i) => {
      const vis = i < nCl;
      this._show(cl.g, vis);
      if (!vis) return;
      this._attr(cl.g, "opacity", (0.55 + cloud * 0.35).toFixed(2)); // auch bei „Bewegung reduzieren“ (sdt = 0)
      if (!sdt && cl.drawn) return;
      cl.drawn = true;
      cl.x += cl.v * sdt;
      if (cl.x > G.W + 10) cl.x = -cl.w - 10;
      this._attr(cl.g, "transform", `translate(${efnF(cl.x)} ${efnF(cl.y)})`);
    });
    this._show(this._fog, fog);
    if (fog && (sdt || !this._fogDrawn)) this._fogDrawn = true, this._fogBands.forEach((b) => { if (sdt) { b.x += b.v * sdt; if (b.x > G.W + b.w) b.x = -b.w; if (b.x < -b.w) b.x = G.W + b.w; } this._attr(b.el, "cx", efnF(b.x)); });
    this._show(this._precipG, !!pre);
    if (pre) {
      if (this._preKind !== pre) {
        this._preKind = pre;
        this._precipG.setAttribute("class", "precip " + pre);
        for (const dr of this._drops) { dr.el.setAttribute("x2", pre === "snow" ? "0" : "-2"); dr.el.setAttribute("y2", pre === "snow" ? "0.1" : "8"); }
      }
      const vy = pre === "snow" ? 22 : 150;
      for (const dr of this._drops) {
        if (dt) { dr.y += vy * dr.v * dt; dr.sway += dt; if (dr.y > G.sky * 0.85) { dr.y = -10; dr.x = Math.random() * G.W; } }
        const x = dr.x + (pre === "snow" ? Math.sin(dr.sway) * 6 : 0);
        dr.el.setAttribute("transform", `translate(${efnF(x)} ${efnF(dr.y)})`);
      }
    }
    this._wxAnim = nCl > 0 || fog || !!pre;
  }

  // Satelliten: laufende Geräte hängen unter dem Haus, ganz rechts immer „übriges Haus“
  _paintSats(dt, mix, W) {
    const G = this._G, S = G.sat, c = this._config, col = c.colors;
    if (!this._sats) return;
    const rows = this._rowsById, t = this._t, d = this._d.strings ? this._d : t;
    const inFlow = c.devices_in_flow !== false;
    const ids = inFlow ? (this._rp ? this._rpOrder || [] : this._order).filter((id) => rows[id]) : [];
    const rest = inFlow && c.consumers.length > 0 && c.consumers_rest !== false;
    const room = S.max - (rest ? 1 : 0);
    const over = ids.length > room;
    const shown = over ? ids.slice(0, room - 1) : ids;
    const slots = shown.map((id) => ({ kind: "dev", id }));
    if (over) slots.push({ kind: "more", ids: ids.slice(room - 1) });
    if (rest) slots.push({ kind: "rest" });
    const n = slots.length;
    const sig = slots.map((x) => x.kind === "dev" ? x.id : x.kind + (x.ids ? x.ids.length : "")).join(",");
    const dom = mix ? (mix.pv >= mix.bat && mix.pv >= mix.grid ? col.pv : mix.bat >= mix.grid ? col.battery : col.grid) : null;
    if (sig !== this._satSig) {
      this._satSig = sig;
      const H0 = G.home;
      this._sats.forEach((sat, i) => {
        const vis = i < n;
        this._show(sat.g, vis);
        const rib = this._ribs["sat" + i];
        if (!vis) { sat.slot = null; sat.id = null; this._show(rib.g, false); return; }
        this._show(rib.g, true);
        const sl = slots[i];
        sat.slot = sl;
        sat.id = sl.kind === "dev" ? sl.id : null;
        const x = G.W / 2 + (i - (n - 1) / 2) * S.gap, y = S.y;
        sat.g.setAttribute("transform", `translate(${efnF(x)} ${efnF(y)})`);
        const ang = 180 - (i - (n - 1) / 2) * Math.min(16, 70 / Math.max(1, n));
        const [sx, sy] = efnPt(H0.x, H0.y, H0.r + 6, ang), ey = y - S.r - 6, k = (ey - sy) * 0.55;
        const [ux, uy] = efnPt(0, 0, 1, ang);
        const dd = `M${efnF(sx)} ${efnF(sy)}C${efnF(sx + ux * k * 0.6)} ${efnF(sy + uy * k)} ${efnF(x)} ${efnF(ey - k)} ${efnF(x)} ${efnF(ey)}`;
        for (const e of [rib.trk, ...rib.all]) e.setAttribute("d", dd);
        const isMore = sl.kind === "more";
        this._show(sat.icon, !isMore);
        this._show(sat.more, isMore);
        sat.g.classList.toggle("rest", sl.kind === "rest");
        if (isMore) { this._txt(sat.more, `+${sl.ids.length}`); this._txt(sat.name, this._T("more")); }
        else if (sl.kind === "rest") { this._iconTo(sat.icon, "mdi:home-outline", "home"); this._txt(sat.name, this._T("rest")); }
        else {
          const r = rows[sat.id];
          this._iconTo(sat.icon, r.def.icon, r.def.isEv ? "ev" : "plug");
          const nm = r.def.name;
          this._txt(sat.name, nm.length > S.chars ? nm.slice(0, S.chars - 1) + "…" : nm);
        }
      });
    }
    this._sats.forEach((sat, i) => {
      const sl = sat.slot;
      if (!sl || i >= n) return;
      let p = 0, live = false, color = dom || col.pv, val = "", pct = null, prg = "";
      if (sl.kind === "more") {
        for (const id of sl.ids) p += (rows[id] && rows[id].hasP ? rows[id].p : 0);
        live = true; val = p > 0 ? W(p) : "";
      } else if (sl.kind === "rest") {
        // Ab 0.5.1 nie grau: Seit Dauerläufer (Netzwerkschrank, Kühlgeräte) mitgemessen werden, bleibt oft nur wenig übrig,
        // und mit Messabweichungen ergeben die Geräte rechnerisch kurz mehr als das Haus. Unter 15 W steht dann „≈ 0 W“.
        const ok = t.ok && t.ok.home;
        p = ok ? Math.max(0, (d.home || 0) - (this._devSum || 0)) : 0;
        live = !!ok; val = ok ? (p > 15 ? W(p) : "≈ 0 W") : "–";
      } else {
        const r = rows[sat.id];
        if (!r) return;
        p = r.hasP ? r.p : 0;
        live = r.active;
        if (r.def.isEv && live) color = col.ev;
        val = r.nodeTxt || (r.hasP && r.on ? W(r.p) : r.txt);
        pct = r.pct;
        prg = r.prog || "";
        // läuft ein Programm, steht die Leistung bei der Programmzeile (Zeile 2 hat Fortschritt/Ende)
        if (prg && r.nodeTxt && r.hasP && r.on) prg = `${prg} · ${W(r.p)}`;
      }
      this._rib("sat" + i, live ? p : 0, dom || col.pv, dt, false, mix);
      this._ribs["sat" + i].trk.classList.toggle("off", !live);
      // Ring = Herkunft des Stroms (wie am Haus); ohne Aufteilung einfarbig
      const parts = live && mix ? [mix.pv, mix.bat, mix.grid] : [0, 0, 0];
      const nz = parts.filter((x) => x > 0.004).length, gap = nz > 1 ? 10 : 0;
      let a = 0;
      parts.forEach((sh, k) => { this._attr(sat.mix[k], "d", sh > 0.004 ? efnArc(0, 0, S.r, a + gap / 2, a + 360 * sh - gap / 2) : ""); a += 360 * sh; });
      this._sty(sat.disc, "stroke", live && !mix ? color : "");
      sat.g.classList.toggle("idle", !live);
      this._sty(sat.icon, "fill", live ? color : "");
      this._txt(sat.val, val.length > S.chars + 6 ? val.slice(0, S.chars + 5) + "…" : val);
      this._txt(sat.prg, prg.length > S.chars + 6 ? prg.slice(0, S.chars + 5) + "…" : prg);
      this._attr(sat.prog, "d", pct != null && pct > 0 ? efnArc(0, 0, S.r + 4, 0, 3.6 * pct) : "");
    });
  }

  // Dock, Heute-Balken, Thema – bei jeder HA-Aktualisierung, nicht in jedem Bild
  _paintSlow() {
    const c = this._config;
    if (!c || !this._hass || !this._skel) return;
    const dark = this._isDark();
    if (dark !== this._dark) { this._dark = dark; this._card.classList.toggle("dark", dark); this._skyKey = null; }
    const lang = this._lang(), W = (w) => this._fmtW(w, lang), col = c.colors;
    const mix = this._mix;
    const dom = mix ? (mix.pv >= mix.bat && mix.pv >= mix.grid ? col.pv : mix.bat >= mix.grid ? col.battery : col.grid) : col.pv;
    for (const it of this._dock || []) {
      const r = this._rowsById[it.def.id];
      if (!r) continue;
      const el = it.el;
      const show = !it.def.hideOff || r.active || r.warn || r.pinned || r.inFlow;
      if (el.hidden === show) el.hidden = !show;
      el.classList.toggle("on", r.active);
      el.classList.toggle("inflow", !!r.inFlow);
      el.classList.toggle("pinned", !!r.pinned);
      el.classList.toggle("warn", r.warn);
      el.classList.toggle("prog", r.pct != null);
      const cc = it.def.isEv ? col.ev : dom;
      if (el.style.getPropertyValue("--dk-c") !== cc) el.style.setProperty("--dk-c", cc);
      const pg = r.pct != null ? (r.pct / 100).toFixed(3) : "";
      if (el.style.getPropertyValue("--prog") !== pg) { if (pg) el.style.setProperty("--prog", pg); else el.style.removeProperty("--prog"); }
      this._txt(it.v, c.clear_labels ? (r.active && r.inFlow ? (r.hasP && r.on ? W(r.p) : r.pct != null ? `${r.pct}${this._pzl()}%` : this._T("st.run")) : r.txt === this._T("st.off") ? "" : r.txt) : r.txt);
      const tip = (r.tip || it.def.name) + (it.def.planned ? "" : ` · ${this._T("dev.hint")}`);
      if (el.title !== tip) el.title = tip;
    }
    this._dockCols();
    this._paintToday();
    this._paintCurve();
    this._paintRp();
  }

  // Auf- und Untergang des heutigen Tages (auch nachts: vor Mitternacht der vergangene, danach der kommende Tag)
  _dayTimes() {
    const s = this._state(this._config.sun_entity || "sun.sun");
    if (!s || !s.attributes) return null;
    const nr = Date.parse(s.attributes.next_rising), ns = Date.parse(s.attributes.next_setting);
    if (!isFinite(nr) || !isFinite(ns)) return null;
    // sun.sun nennt immer das nächste Ereignis. Gleich nach dem Untergang ist das der von morgen, minus 24 h also bis zu zwei
    // Minuten daneben – die Karte sprang dann kurz wieder auf Tag (aus PV_neo3 0.2.0). Darum gilt für heute die zuletzt
    // genannte echte Zeit, und nur ohne sie die von morgen minus 24 h.
    const day = this._midnight(), C = this._dtC && this._dtC.day === day ? this._dtC : (this._dtC = { day, rise: null, set: null });
    if (this._midnight(nr) === day) C.rise = nr; else if (C.rise == null) C.rise = nr - 864e5;
    if (this._midnight(ns) === day) C.set = ns; else if (C.set == null) C.set = ns - 864e5;
    return { rise: C.rise, set: C.set };
  }

  /* Tageskurve unter dem Sonnenbogen: Zeitachse = Bogen (links Aufgang, rechts Untergang, Sonne = jetzt).
   * Fläche = PV-Leistung bis jetzt, gestrichelt = Prognose für den ganzen Tag, dünne Linie = Hausverbrauch.
   * Maßstab (0.6.2): mindestens ein Viertel der Modulleistung, und so groß, dass jeder PV- und Prognosewert unter den
   * Bogen an seiner Stelle passt – der Bogen ist zum Rand hin niedriger, vorher wurden Spitzen am Vormittag/Nachmittag
   * abgeschnitten. Ganz am Rand (unter 30 % der Bogenhöhe) zählt nur diese Höhe, sonst würde ein Wert kurz nach
   * Aufgang alles platt drücken. Der Verbrauch darf über den Bogen ragen, aber nicht über den Himmel hinaus.
   * Neu gezeichnet höchstens alle 30 s. */
  _paintCurve() {
    const G = this._G, c = this._config;
    if (!G || !this._cvArea || !this._hass) return;
    const nt = this._nightNow();
    this._card.classList.toggle("nt", !!nt);
    const dt = c.sky && c.day_curve !== false ? this._dayTimes() : null;
    const e = this._energy, fc = this._fcData;
    // Ausblick im selben Takt wie der Text am Akku, sonst nennen Schild und Text kurz verschiedene Uhrzeiten
    const sv = nt ? this._sim(nt) : null;
    const sig = [this._gkey, nt ? "n" + nt.a + (sv ? sv.kind + Math.round((sv.empty || sv.full || 0) / 60e3) : "") : "d", this._five && this._five.v, this._hist && this._hist.k100, dt && dt.rise, e && e.curveV, fc && fc.v, Math.floor(Date.now() / 30000)].join("|");
    if (sig === this._curveSig) return;
    this._curveSig = sig;
    const set = (el, d) => this._attr(el, "d", d);
    this._fcDayWh = null;
    this._fcNextWh = null;
    if (nt) { for (const el of [this._cvArea, this._cvLine, this._cvFc]) set(el, ""); this._show(this._cvLeg, false); this._fcSums(dt); this._paintNight(nt); return; }
    this._show(this._nv.g, false); this._show(this._nvLeg, false); this._show(this._riseT, true); this._show(this._setT, true);
    if (!dt || dt.set <= dt.rise) { for (const el of [this._cvArea, this._cvLine, this._cvHome, this._cvFc]) set(el, ""); this._show(this._cvLeg, false); return; }
    const Q = this._arcQ, H = (Q.y0 - Q.cy) / 2, span = dt.set - dt.rise, now = Date.now();
    const X = (t) => efnF(Q.x0 + ((t - dt.rise) / span) * (Q.x1 - Q.x0));
    const pts = ((e && e.curve) || []).filter((p) => p.t >= dt.rise - 15 * 60e3 && p.t <= Math.min(now, dt.set + 15 * 60e3));
    const t = this._t;
    // aktueller Wert als letzter Punkt (im Rückblick enthält _t die Werte der Rückblick-Zeit – dann weglassen)
    if (!this._rp && now > dt.rise && now < dt.set && t.ok && t.ok.pv && pts.length) pts.push({ t: now, pv: t.pv, home: t.ok.home ? t.home : null });
    const fpts = [];
    if (fc) {
      for (let tt = dt.rise; tt <= dt.set; tt += 10 * 60e3) fpts.push({ t: tt, w: this._fcAt_(tt) });
      fpts.push({ t: dt.set, w: 0 });
      const d0 = new Date(dt.rise); d0.setHours(0, 0, 0, 0);
      const a = d0.getTime(), b = a + 864e5;
      this._fcDayWh = fc.segs.reduce((sum, sg) => sum + (sg.t0 >= a && sg.t0 < b ? sg.wh : 0), 0);
    }
    const kw = this._kwTot();
    let pmax = kw ? kw * 250 : 1500;
    // Höhe des Bogens an der Stelle t (Anteil der Scheitelhöhe), am Rand mindestens 0,3
    const cap = (tt) => { const u = (tt - dt.rise) / span; return Math.max(0.3, 4 * u * (1 - u)); };
    const fit = (w, tt) => { if (w > 0) pmax = Math.max(pmax, w, (w * 0.9) / (0.95 * cap(tt))); };
    for (const p of pts) fit(p.pv, p.t);
    for (const p of fpts) fit(p.w, p.t);
    // Verbrauch: höchstens bis 4 px unter den oberen Rand
    const room = (Q.y0 - 4) / (H * 0.9);
    for (const p of pts) if (p.home > 0) pmax = Math.max(pmax, p.home / room);
    const Y = (w) => efnF(Q.y0 - (Math.max(0, w || 0) / pmax) * H * 0.9);
    if (pts.length >= 2) {
      const line = pts.map((p, i) => `${i ? "L" : "M"}${X(p.t)} ${Y(p.pv)}`).join("");
      set(this._cvLine, line);
      set(this._cvArea, `M${X(pts[0].t)} ${efnF(Q.y0)}` + line.replace(/^M/, "L") + `L${X(pts[pts.length - 1].t)} ${efnF(Q.y0)}Z`);
      const hp = pts.filter((p) => p.home != null);
      // Verbrauch leicht glätten (5-Minuten-Spitzen)
      const sm = hp.map((p, i) => ({ t: p.t, w: (hp[Math.max(0, i - 1)].home + p.home * 2 + hp[Math.min(hp.length - 1, i + 1)].home) / 4 }));
      set(this._cvHome, sm.length >= 2 ? sm.map((p, i) => `${i ? "L" : "M"}${X(p.t)} ${Y(p.w)}`).join("") : "");
      this._paintPeaks(sm, (t) => Number(X(t)), (w) => Number(Y(w)));
    } else { set(this._cvLine, ""); set(this._cvArea, ""); set(this._cvHome, ""); this._paintPeaks([]); }
    set(this._cvFc, fpts.length >= 2 ? fpts.map((p, i) => `${i ? "L" : "M"}${X(p.t)} ${Y(p.w)}`).join("") : "");
    this._show(this._cvLeg, pts.length >= 2 || fpts.length >= 2);
  }

  // Prognose-Summe des gezeigten Tages und (abends) des nächsten Tages
  _fcSums(dt) {
    const fc = this._fcData;
    if (!fc || !dt) return;
    const a = this._midnight(dt.rise), b = a + 864e5, sum = (x, y) => fc.segs.reduce((n, sg) => n + (sg.t0 >= x && sg.t0 < y ? sg.wh : 0), 0);
    this._fcDayWh = sum(a, b);
    if (Date.now() > dt.set) this._fcNextWh = sum(b, b + 864e5);
  }
  _sim(nt) {
    const key = `${nt.a}|${Math.floor(Date.now() / 20000)}|${this._hist ? this._hist.k100 : ""}|${Math.round(((this._live || this._t).bat || 0) / 50)}`;
    if (this._simKey !== key) { this._simKey = key; this._simV = this._nightSim(nt); }
    return this._simV;
  }
  /* Nachtkurve: Zeitachse = Mondbogen (links Untergang, rechts Aufgang, Mond = jetzt). Fläche = Ladestand bis jetzt (0–100 %),
   * gestrichelt = Ausblick, blaue Striche = ab hier Netz, dünne Linie = Hausverbrauch wie am Tag. */
  _paintNight(nt) {
    const G = this._G, Q = this._arcQ, V = this._nv, now = Date.now(), lang = this._lang(), col = this._config.colors;
    const H = ((Q.y0 - Q.cy) / 2) * (G.wide ? 0.86 : 0.74), span = nt.b - nt.a;
    const uhr = G.f.tiny * 0.72 * (this._clock(now, lang).length + 2); // Breite der Uhrzeiten links und rechts (auch „06:06 AM“)
    const X = (t) => Q.x0 + (efnClamp(t - nt.a, 0, span) / span) * (Q.x1 - Q.x0), Y = (v) => Q.y0 - (efnClamp(v, 0, 100) / 100) * H;
    const path = (L) => L.map((p, i) => `${i ? "L" : "M"}${efnF(X(p[0]))} ${efnF(Y(p[1]))}`).join("");
    const area = (L) => (L.length > 1 ? `M${efnF(X(L[0][0]))} ${efnF(Q.y0)}` + path(L).replace(/^M/, "L") + `L${efnF(X(L[L.length - 1][0]))} ${efnF(Q.y0)}Z` : "");
    const set = (el, d) => this._attr(el, "d", d);
    this._show(V.g, true);
    const past = ((this._five && this._five.soc) || []).filter((p) => p[0] + 300e3 >= nt.a && p[0] < now).map((p) => [Math.max(nt.a, p[0] + 150e3), p[1]]);
    if (past.length && this._t.soc != null) past.push([now, this._t.soc]);
    set(V.line, past.length > 1 ? path(past) : "");
    set(V.area, area(past));
    const sim = this._sim(nt);
    set(V.fc, sim && sim.pts.length > 1 ? path(sim.pts) : "");
    set(V.fcA, sim ? area(sim.pts) : "");
    const te = sim && sim.empty && sim.empty < nt.b ? sim.empty : null;
    const res = this._t.reserve != null ? this._t.reserve : 5;
    set(V.net, te ? `M${efnF(X(te))} ${efnF(Y(res))}H${efnF(Q.x1)}` : "");
    this._show(V.mark, false); this._show(V.lbl, false); this._show(this._riseT, true); this._show(this._setT, true);
    // Schild: ab wann Netz bzw. mit wie viel Prozent in den Morgen. Unter der Grundlinie, nie unter dem Haus oder den Uhrzeiten
    const flag = te ? [te, sim.kind === "empty" ? this._T("nt.empty") : this._T(G.wide ? "nt.grid" : "nt.grid_s", { t: this._clock(te, lang) })]
      : sim && sim.kind === "charge" && sim.full < nt.b ? [sim.full, this._T("nt.full", { t: this._clock(sim.full, lang) })] : null;
    if (flag) {
      const fs = G.f.tiny, w = flag[1].length * fs * 0.56, x = X(flag[0]), cx = G.W / 2;
      let lx = efnClamp(x, Q.x0 + uhr + w / 2, Q.x1 - uhr - w / 2);
      const keep = (G.wide ? 34 : 24) + w / 2; // Band Sonne → Haus und Hauskuppe freihalten
      if (Math.abs(lx - cx) < keep) lx = cx + (x < cx ? -keep : keep);
      const ly = Q.y0 + (G.wide ? 16 : 13);
      this._attr(V.lbl, "x", efnF(lx)); this._attr(V.lbl, "y", efnF(ly));
      this._txt(V.lbl, flag[1]);
      this._attr(V.mark, "x1", efnF(x)); this._attr(V.mark, "x2", efnF(x)); this._attr(V.mark, "y1", efnF(Y(te ? res : 100))); this._attr(V.mark, "y2", efnF(Q.y0 + 3));
      this._attr(V.mark, "stroke", te ? col.grid : col.battery);
      this._show(V.mark, true); this._show(V.lbl, true);
      // Handy und lange Uhrzeiten: Stößt das Schild an die Zeit am Rand, bleibt das Schild (der Aufgang steht auch bei „Sonne“)
      this._show(this._riseT, lx - w / 2 > Q.x0 + uhr * 0.8); this._show(this._setT, lx + w / 2 < Q.x1 - uhr * 0.8);
      if (this._nvLeg) this._attr(this._nvLeg, "x", efnF(lx - w / 2 < Q.x0 + uhr + fs * 27 ? Q.x1 - uhr - fs * 23 : Q.x0 + uhr));
    }
    this._show(this._nvLeg, past.length > 1);
    // Verbrauch
    // Akku ohne Zähler im Energie-Dashboard: Sein Anteil fehlte im Verbrauch, dann lieber keine Linie
    const e = this._energy, hp = (e && !e.has.bat ? [] : [...((this._five && this._five.home) || []), ...((e && e.curve) || [])]).filter((p) => p.t >= nt.a && p.t < now && p.home != null);
    if (this._t.ok && this._t.ok.home && hp.length) hp.push({ t: now, home: this._t.home });
    const sm = hp.map((p, i) => ({ t: p.t, w: (hp[Math.max(0, i - 1)].home + p.home * 2 + hp[Math.min(hp.length - 1, i + 1)].home) / 4 }));
    const pmax = Math.max(2500, ...sm.map((p) => p.w)), Yw = (w) => Q.y0 - (Math.max(0, w) / pmax) * H;
    set(this._cvHome, sm.length > 1 ? sm.map((p, i) => `${i ? "L" : "M"}${efnF(X(p.t))} ${efnF(Yw(p.w))}`).join("") : "");
    this._paintPeaks(sm, X, Yw);
  }
  // Symbole an den Verbrauchsspitzen. Antippen geht durch auf den Himmel: der Rückblick springt zu dieser Uhrzeit.
  _paintPeaks(hp, X, Y, S = this, nacht = !!this._nightNow()) {
    const g = S._pkG, G = this._G;
    if (!g) return;
    const L = hp.length ? this._findPeaks(hp, X, G.wide ? 4 : 2) : [];
    const items = [];
    for (const p of L) {
      if (Date.now() - p.t < 11 * 60e3) continue; // Mittelwerte der Geräte kommen erst nach dem Abschnitt
      const hit = this._peaks.get(Math.round(p.t / 300e3));
      if (!hit) { this._peakDevs(p); continue; }
      if (hit.ids && hit.ids.length) items.push({ ...p, ids: hit.ids });
    }
    // CO₂ links oben und Wetter rechts oben: Dort rückt ein Schild unter die Schrift
    const ecke = (o) => { try { const a = o.v.getBBox(), b = o.s.getBBox(), x = Math.min(a.x, b.x); return [x, Math.min(a.y, b.y), Math.max(a.x + a.width, b.x + b.width) - x, Math.max(a.y + a.height, b.y + b.height) - Math.min(a.y, b.y)].map(Math.round); } catch (_) { return null; } };
    const ecken = items.length ? [this._co2, this._wx].map((o) => o && ecke(o)) : [];
    const sig = JSON.stringify([items.map((p) => [Math.round(X(p.t)), Math.round(Y(p.w)), p.ids]), ecken]);
    if (sig === S._pkSig) return;
    S._pkSig = sig;
    g.textContent = "";
    const is = G.wide ? 14 : 11, ph = is + 6, lang = this._lang();
    for (const p of items) {
      const kw = G.wide ? this._fmtW(p.w, lang) : "", tw = kw ? kw.length * G.f.tiny * 0.55 + 5 : 0;
      const w = p.ids.length * (is + 3) + 5 + tw, x = efnClamp(X(p.t), w / 2 + 2, G.W - w / 2 - 2);
      let y = Y(p.w) - ph / 2 - 5, dx = 0;
      // nicht auf „Sonne“, Strings oder den Sonnen-Knoten: dann darüber
      const pl = this._plate ? [this._plate.l, ...(nacht ? [] : [this._plate.r])].map((z) => ["x", "y", "width", "height"].map((k) => Number(z.getAttribute(k)) || 0)) : [];
      pl.push([G.pv.x - G.pv.r - 6, G.pv.y - G.pv.r - 6, 2 * G.pv.r + 12, 2 * G.pv.r + 12]);
      for (const [a, b0, bw, bh] of pl) if (bw && x + w / 2 > a - 2 && x - w / 2 < a + bw + 2 && y + ph / 2 > b0 - 2 && y - ph / 2 < b0 + bh + 2) y = Math.min(y, b0 - ph / 2 - 4);
      if (y - ph / 2 < 3) { y = ph / 2 + 3; dx = w / 2 + 7; } // kein Platz darüber: daneben
      ecken.forEach((z) => {
        if (!z || !z[2] || x + dx - w / 2 > z[0] + z[2] + 4 || x + dx + w / 2 < z[0] - 4 || y - ph / 2 > z[1] + z[3] + 1 || y + ph / 2 < z[1]) return;
        y = z[1] + z[3] + ph / 2 + 2; dx = 0;
      });
      const b = efnSvg("g", { class: "pk", transform: `translate(${efnF(x + dx - w / 2)} ${efnF(y - ph / 2)})` }, g);
      efnSvg("title", {}, b).textContent = `${this._clock(p.t, lang)}: ${p.ids.map((id) => (this._devDefs.find((d) => d.id === id) || {}).name).join(" + ")}`;
      efnSvg("rect", { width: efnF(w), height: ph, rx: ph / 2, class: "pkb" }, b);
      p.ids.forEach((id, i) => {
        const d = this._devDefs.find((z) => z.id === id);
        if (d) this._iconTo(efnSvg("path", { class: "pki", transform: `translate(${efnF(4 + i * (is + 3))} 3) scale(${(is / 24).toFixed(3)})` }, b), d.icon, "plug");
      });
      if (kw) efnSvg("text", { x: efnF(w - 6), y: efnF(ph / 2 + G.f.tiny * 0.35), "text-anchor": "end", "font-size": G.f.tiny, class: "sub" }, b).textContent = kw;
    }
  }
  // Strings der Legende: mit clear_labels stehen geplante Strings zusammen in einer Zeile („MPPT 3 + 4“)
  _legendList(SL) {
    const all = SL.map((s, i) => ({ s, i }));
    if (!this._config.clear_labels) return all;
    const plan = all.filter(({ s }) => !s.entity);
    if (plan.length < 2) return all;
    const nm = plan.map(({ s, i }) => String(s.name || `String ${i + 1}`)), pre = /^(.*?)(\d+)$/.exec(nm[0]);
    const same = pre && nm.every((n) => n.startsWith(pre[1]) && /^\d+$/.test(n.slice(pre[1].length)));
    const name = same ? pre[1] + nm.map((n) => n.slice(pre[1].length)).join(" + ") : nm.join(", ");
    return [...all.filter(({ s }) => s.entity), { s: { name, planned: [...new Set(plan.map(({ s }) => s.planned || this._T("planned")))].join(" / ") }, i: plan[0].i }];
  }
  // Dock in einer Reihe, solange jedes Gerät mindestens 66 px bekommt (sonst wie bisher umbrechen)
  _dockCols() {
    const box = this.shadowRoot && this.shadowRoot.querySelector(".dock");
    if (!box) return;
    const clr = this._config.clear_labels, w = box.clientWidth;
    box.classList.toggle("clr", clr);
    if (!clr || !w) return;
    const n = [...box.children].filter((x) => !x.hidden).length, one = w >= 860 && n > 0 && w / n >= 66;
    this._sty(box, "grid-template-columns", one ? `repeat(${n}, minmax(0, ${Math.max(66, Math.min(118, Math.floor(w / n) - 4))}px))` : "");
    this._sty(box, "justify-content", one ? "space-between" : "");
  }

  _paintToday() {
    const base = this._energy, T = this._today;
    if (!T) return;
    // sichtbar nach dem heutigen Stand (sonst springt die Karte im Rückblick kurz nach Mitternacht)
    const show = !!(base && this._config.energy_today && (base.pv > 0.05 || base.home > 0.05));
    if (T.box.hidden === show) T.box.hidden = !show;
    if (!show) return;
    const e = this._eShown() || { pv: 0, imp: 0, exp: 0, bin: 0, bout: 0, home: 0, split: null };
    const lang = this._lang(), K = (v) => this._fmtK(v, lang, false);
    let pvSelf, pvBat, pvExp, fromPv, fromBat, fromGrid;
    if (e.split) {
      const s = e.split;
      pvSelf = s.pvHome; pvBat = s.pvBat; pvExp = s.pvGrid; fromPv = s.pvHome; fromBat = s.batHome; fromGrid = s.gridHome;
    } else {
      // Ersatz ohne 5-Minuten-Werte: Einspeisung und Akku-Ladung kamen von der Sonne, der Rest ging ins Haus
      pvExp = Math.min(e.exp, e.pv);
      pvBat = Math.min(e.bin, Math.max(0, e.pv - pvExp));
      pvSelf = Math.max(0, e.pv - pvExp - pvBat);
      fromGrid = Math.max(0, e.imp - Math.max(0, e.bin - pvBat));
      fromBat = Math.max(0, e.bout);
      const tot = fromGrid + fromBat;
      if (tot > e.home && tot > 0) { fromGrid *= e.home / tot; fromBat *= e.home / tot; }
      fromPv = Math.max(0, e.home - fromGrid - fromBat);
    }
    const genTot = pvSelf + pvBat + pvExp, useTot = fromPv + fromBat + fromGrid;
    const set = (row, vals, names, total) => {
      row.segs.forEach((s, i) => {
        const pc = total > (this._config.design === "neo3" ? 0.05 : 0) ? (100 * vals[i]) / total : 0;
        const w = pc.toFixed(2) + "%";
        if (s.style.width !== w) s.style.width = w;
        this._txt(s, pc >= 16 ? `${names[i]} ${K(vals[i])}` : pc >= 7 ? K(vals[i]) : "");
        s.title = `${names[i]}: ${K(vals[i])} kWh`;
      });
    };
    this._txt(T.gen.sum, `${K(e.pv)} kWh`);
    set(T.gen, [pvSelf, pvBat, pvExp], [this._T("n.home"), this._T("n.battery"), this._T("n.grid")], genTot);
    this._txt(T.gen.kpi, genTot > 0.05 ? `${Math.round((100 * (pvSelf + pvBat)) / genTot)}${this._pzl()}%` : "–");
    this._txt(T.use.sum, `${K(e.home)} kWh`);
    set(T.use, [fromPv, fromBat, fromGrid], [this._T("n.pv"), this._T("n.battery"), this._T("n.grid")], useTot);
    // Akku-Herkunft (Neo3): der Teil des Akkustroms, der aus dem Netz kam, als Streifen im Akku-Abschnitt; rechts der Sonnenanteil
    const bg = this._orig && e.split ? Math.min(fromBat, this._rp ? e.split.batHomeGrid || 0 : this._orig.batHomeGrid) : null, sB = T.use.segs[1];
    this._sty(sB, "background-size", bg != null && bg > 0.05 && fromBat > 0 ? `${((100 * bg) / fromBat).toFixed(1)}% 5px` : "0 0");
    if (bg != null && bg > 0.05) sB.title = this._T("bo.tip", { a: K(fromBat), s: K(fromBat - bg), g: K(bg) });
    // autark wie die PV-Auswertung (Z-131): (Verbrauch − Netzbezug) ÷ Verbrauch. Netzstrom, der in den Akku ging, zählt damit nicht
    // als eigener Strom; dann sagt ein Hinweis, warum die Zahl kleiner ist als der Balken. Mit Akku-Herkunft: Anteil der Sonne.
    this._txt(T.use.kpi, useTot > 0.05 ? `${Math.round(100 * (bg != null ? 1 - (fromGrid + bg) / useTot : efnAutark(e)))}${this._pzl()}%` : "–");
    this._txt(T.use.kl, this._T(bg != null ? "td.sun" : "td.aut"));
    const gb = bg == null ? e.imp - fromGrid : 0, kt = T.use.kl.parentElement, tip = gb > 0.05 && useTot > 0.05 ? this._T("td.gb", { v: `${K(gb)} kWh` }) : "";
    if (kt.title !== tip) kt.title = tip;
  }

  _isDark() {
    const h = this._hass;
    if (h && h.themes && typeof h.themes.darkMode === "boolean") return h.themes.darkMode;
    try {
      const cs = getComputedStyle(this);
      const v = (cs.getPropertyValue("--card-background-color") || cs.getPropertyValue("--primary-background-color") || "").trim();
      let rgb = null;
      const hx = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(v);
      if (hx) { const h = hx[1].length === 3 ? hx[1].split("").map((x) => x + x).join("") : hx[1]; rgb = [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16)); }
      else { const m = v.match(/\d+(\.\d+)?/g); if (m && m.length >= 3) rgb = m.slice(0, 3).map(Number); }
      if (rgb) return (0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]) / 255 < 0.45;
    } catch (e) { /* ohne Stil */ }
    return false;
  }

  /* ---------- Rückblick: Bedienung ----------
   * Waagrecht über den Himmel wischen = Zeit wählen (senkrecht scrollt die Seite weiter), Tippen = zu dieser Uhrzeit springen.
   * Loslassen hält die Zeit an; nach 30 s ohne Bedienung, mit „Jetzt“ oder ganz nach rechts gewischt geht es zurück zu jetzt. */
  /* Bewegen/Loslassen hängen während des Wischens am Fenster, nicht an der Wischfläche: Wird die Zeichnung mitten im
   * Wischen neu gebaut (Größe ändert sich), läuft das Wischen trotzdem bis zum Loslassen weiter. */
  _bindScrub(el) {
    el.addEventListener("pointerdown", (e) => {
      if (e.button > 0) return;
      this._drag = { id: e.pointerId, x: e.clientX, y: e.clientY, at: performance.now(), on: false };
      this._fetchReplay(); // Verlauf schon beim Antippen laden
      try { el.setPointerCapture(e.pointerId); } catch (err) { /* ohne Capture */ }
      this._dragListen(true);
    });
    // Safari: waagrechtes Wischen soll die Seite nicht verschieben
    el.addEventListener("touchmove", (e) => { if (this._drag && this._drag.on && e.cancelable) e.preventDefault(); }, { passive: false });
    el.addEventListener("keydown", (e) => {
      if (e.key !== "Enter" && e.key !== " ") return;
      e.preventDefault();
      this._rpScrub(Date.now() - 3600e3, false);
      this._rpRelease();
      this._paintRp(); // Leiste gleich zeigen, sonst nimmt der Regler den Fokus nicht an
      if (this._rpRow) this._rpRow.range.focus();
    });
  }
  _dragListen(on) {
    if (!this._dragH) {
      const svgX = (e) => {
        const m = this._svg && this._svg.getScreenCTM();
        return m ? new DOMPoint(e.clientX, e.clientY).matrixTransform(m.inverse()).x : null;
      };
      const move = (e) => {
        const d = this._drag;
        if (!d || d.id !== e.pointerId) return;
        if (!d.on) {
          const dx = Math.abs(e.clientX - d.x), dy = Math.abs(e.clientY - d.y);
          if (dy > 10 && dy > dx) { this._drag = null; this._dragListen(false); return; } // senkrecht: die Seite scrollt
          if (dx < 8) return;
          d.on = true;
        }
        const x = svgX(e);
        if (x != null) this._rpScrub(this._xToT(x), true);
      };
      const end = (e, cancel) => {
        const d = this._drag;
        if (!d || d.id !== e.pointerId) return;
        this._drag = null;
        this._dragListen(false);
        if (d.on) {
          const x = cancel ? null : svgX(e);
          if (x != null) this._rpScrub(this._xToT(x), false); // Stelle beim Loslassen
          this._rpRelease();
          return;
        }
        if (cancel || Math.abs(e.clientX - d.x) >= 8 || Math.abs(e.clientY - d.y) >= 8 || performance.now() - d.at > 600) return;
        const x = svgX(e);
        if (x == null) return;
        // Nachthimmel: Tippen auf den schon vergangenen Teil springt zu dieser Uhrzeit, sonst öffnet es den Tag wie gewohnt
        const nt = this._nightNow(), Q = this._arcQ;
        const tn = nt && Q && x >= Q.x0 && x <= Q.x1 ? nt.a + ((x - Q.x0) / (Q.x1 - Q.x0)) * (nt.b - nt.a) : null;
        this._rpScrub(tn != null && tn < Date.now() ? tn : this._xToT(x), false);
        this._rpRelease();
      };
      this._dragH = { move, up: (e) => end(e, false), cancel: (e) => end(e, true), on: false };
    }
    const H = this._dragH;
    if (on === H.on) return;
    H.on = on;
    const fn = on ? "addEventListener" : "removeEventListener";
    window[fn]("pointermove", H.move);
    window[fn]("pointerup", H.up);
    window[fn]("pointercancel", H.cancel);
  }
  _rpScrub(t, dragging) {
    const a = this._rpAxis(), now = Date.now();
    if (!this._rp) {
      this._rp = { t: now, playing: false, data: this._rpToday() };
      this._card.classList.add("rp");
      this._fetchReplay();
    }
    this._rp.t = efnClamp(t, a.mid, now);
    this._rp.playing = false;
    this._rp.dragging = dragging;
    this._rpArm(); // Rückweg immer gestellt – auch wenn ein Loslassen verloren geht
    this._rpDirty = true;
    this._kick();
  }
  // Rückblick-Daten nur vom heutigen Tag (nach Mitternacht nicht die von gestern verwenden)
  _rpToday() { const D = this._rpData; return D && D.mid === this._rpAxis().mid ? D : null; }
  _rpRelease() {
    const rp = this._rp;
    if (!rp) return;
    rp.dragging = false;
    if (Date.now() - rp.t < 3 * 60e3) { this._rpExit(); return; } // bis ans Ende gewischt: wieder jetzt
    this._rpArm();
  }
  _rpArm() { clearTimeout(this._rpIdle); this._rpIdle = setTimeout(() => this._rpExit(), EFN_RP_IDLE); }
  _rpExit() {
    clearTimeout(this._rpIdle);
    if (!this._rp) return;
    this._rp = null;
    this._rpE = null;
    this._rpDirty = false;
    if (this._card) this._card.classList.remove("rp");
    this._curveSig = null;
    this._readTargets();
    this._evalDevices();
    this._paintSlow();
    this._kick();
  }
  _rpTogglePlay() {
    const rp = this._rp;
    if (!rp) return;
    if (rp.playing) { rp.playing = false; this._rpArm(); this._paintRp(); return; }
    // am Ende: von Mitternacht an abspielen
    if (Date.now() - rp.t < 10 * 60e3) rp.t = this._rpAxis().mid;
    rp.playing = true;
    // Rückweg nach der Abspieldauer + 30 s, falls die Wiedergabe (z. B. Karte nicht sichtbar) nicht bis jetzt kommt
    clearTimeout(this._rpIdle);
    this._rpIdle = setTimeout(() => this._rpExit(), ((Date.now() - rp.t) / EFN_RP_SPEED) * 1000 + EFN_RP_IDLE);
    this._rpDirty = true;
    this._kick();
  }
  // Rückblick-Zeit übernehmen: Werte, Geräte, Tageswerte, Zeiger (höchstens einmal je Bild)
  _rpApply() {
    const rp = this._rp;
    if (!rp) return;
    rp.data = this._rpToday();
    this._readTargets();
    this._evalDevices();
    this._rpE = this._energyUpTo(rp.t);
    this._paintSlow();
  }
  _paintRp() {
    const rp = this._rp, C = this._rpCur, R = this._rpRow;
    if (R && R.box.hidden === !!rp) R.box.hidden = !rp;
    if (C) this._show(C.g, !!rp);
    if (!rp || !this._G) return;
    const G = this._G, Q = this._arcQ, lang = this._lang(), hh = this._clock(rp.t, lang);
    if (C && Q) {
      const x = this._tToX(rp.t);
      let ya = Q.y0;
      if (x > Q.x0 && x < Q.x1) { const u = (x - Q.x0) / (Q.x1 - Q.x0), m = 1 - u; ya = m * m * Q.y0 + 2 * m * u * Q.cy + u * u * Q.y0; }
      const day = x > Q.x0 && x < Q.x1;
      this._attr(C.line, "x1", efnF(x)); this._attr(C.line, "x2", efnF(x));
      this._attr(C.line, "y1", efnF(Q.y0)); this._attr(C.line, "y2", efnF(ya));
      this._show(C.line, day);
      this._attr(C.dot, "cx", efnF(x)); this._attr(C.dot, "cy", efnF(Q.y0));
      const label = rp.data ? hh : this._rpFail ? `${hh} · ${this._T("rp.none")}` : `${hh} …`;
      this._txt(C.txt, label);
      const w = Math.round(label.length * C.fs * 0.62 + C.fs * 1.3), off = (G.wide ? 22 : 18) + C.ph / 2;
      let yc = ya - off;
      if (yc - C.ph / 2 < 2) yc = ya + off; // oben kein Platz (Sonne im Zenit): darunter
      const xc = efnClamp(x, w / 2 + 3, G.W - w / 2 - 3);
      this._attr(C.pill, "x", efnF(xc - w / 2)); this._attr(C.pill, "y", efnF(yc - C.ph / 2)); this._attr(C.pill, "width", String(w));
      this._attr(C.txt, "x", efnF(xc)); this._attr(C.txt, "y", efnF(yc + C.fs * 0.36));
    }
    if (R) {
      const a = this._rpAxis(), max = Math.max(5, Math.ceil((Date.now() - a.mid) / 300e3) * 5);
      if (R.range.max !== String(max)) R.range.max = String(max);
      if (!(rp.dragging && this.shadowRoot.activeElement === R.range)) {
        const v = String(Math.round((rp.t - a.mid) / 300e3) * 5);
        if (R.range.value !== v) R.range.value = v;
      }
      this._txt(R.time, hh);
      this._attr(R.icon, "d", rp.playing ? EFN_PAUSE : EFN_PLAY);
      this._attr(R.play, "aria-label", this._T(rp.playing ? "rp.pause" : "rp.play"));
    }
  }

  /* ---------- Füllen, Navigation, Fenster ---------- */
  _fillBox() {
    const r = this.getBoundingClientRect();
    if (!r.width) return null;
    const vh = (window.visualViewport && window.visualViewport.height) || window.innerHeight;
    const top = r.top + (window.scrollY || 0);
    const newW = this._fillTop == null || Math.abs(r.width - (this._fillW || 0)) > 2;
    const atTop = (window.scrollY || 0) < 8 && r.top >= 0;
    if (newW || atTop) { this._fillTop = top; this._fillW = r.width; }
    else this._fillTop = Math.max(this._fillTop, top);
    if (newW || this._fillH == null || atTop) this._fillH = Math.max(360, Math.floor(vh - this._fillTop - this._config.fill_margin));
    return { w: r.width, h: this._fillH };
  }
  _applyFill() {
    const card = this._card;
    if (!card) return;
    // Füllen nur, wenn die Karte breit genug ist (Wanddisplay, iPad quer). Am Handy wächst sie mit dem Inhalt.
    const want = this._config.fill && (this.clientWidth || 0) >= 600;
    if (!want) { card.classList.remove("fill"); card.style.height = ""; return; }
    const b = this._fillBox();
    if (!b) return;
    card.classList.add("fill");
    const hv = b.h + "px";
    if (card.style.height !== hv) card.style.height = hv;
  }
  _noHeader() { const r = this.getBoundingClientRect(); return r.height > 0 && r.top + (window.scrollY || 0) < 40; }
  _applyNav() {
    const els = this._navEls || [];
    if (!els.length) return;
    const m = this._config.nav_show, show = m === "always" || (m === "auto" && this._noHeader());
    els.forEach((e) => { e.hidden = !show; });
  }
  _checkShift() {
    if (!this.isConnected || (window.scrollY || 0) > 8) return;
    const r = this.getBoundingClientRect();
    if (!r.height || r.top < 0) return;
    const top = Math.round(r.top);
    if (this._lastTop != null && Math.abs(top - this._lastTop) > 4) this._render();
    else this._applyNav();
    this._lastTop = top;
  }
  _navigate(path) {
    history.pushState(null, "", path);
    window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false }, bubbles: true, composed: true }));
  }
  _openBattery() {
    const c = this._config, ctl = c.battery.control === undefined ? efnSteuerung(this._hass) : c.battery.control;
    const fallback = () => this._moreInfo(efnIds(c.battery.soc_entity || c.battery.power_entity || c.battery.discharge_entity)[0]);
    if (!ctl || !customElements.get("akku-steuerung-card")) return fallback();
    if (!this._dlg || !this._dlg.isConnected) {
      const d = document.createElement("dialog");
      d.className = "bat";
      d.innerHTML = `<div class="dh"><button class="x" aria-label="${efnEsc(this._T("close"))}">✕</button></div>`;
      const card = document.createElement("akku-steuerung-card");
      // eigene Nachkommastellen gelten auch im Fenster (in `control` überschreibbar); ohne Angabe entscheidet die Akku-Steuerung selbst
      const sd = c.battery.soc_decimals == null ? {} : { soc_decimals: c.battery.soc_decimals };
      try { card.setConfig({ ...sd, ...(EFN_ED_SPR[c.language] ? { language: c.language } : {}), ...ctl }); } catch (e) { console.warn("[pv-energiefluss-card] Akku-Steuerung", e); return fallback(); }
      d.appendChild(card);
      d.querySelector(".x").addEventListener("click", () => d.close());
      d.addEventListener("click", (e) => { if (e.target === d) d.close(); });
      this.shadowRoot.appendChild(d);
      this._dlg = d;
      this._dlgCard = card;
    }
    this._dlgCard.hass = this._hass;
    if (!this._dlg.open) this._dlg.showModal();
  }
  _moreInfo(entityId) {
    if (!entityId) return;
    this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId }, bubbles: true, composed: true }));
  }
  _pressable(el, onTap, onLong) {
    let timer = null, fired = false;
    el.addEventListener("pointerdown", () => { fired = false; clearTimeout(timer); timer = setTimeout(() => { fired = true; onLong(); }, 550); });
    for (const ev of ["pointerup", "pointerleave", "pointercancel"]) el.addEventListener(ev, () => clearTimeout(timer));
    el.addEventListener("click", () => { if (fired) { fired = false; return; } onTap(); });
    el.addEventListener("contextmenu", (e) => { e.preventDefault(); clearTimeout(timer); if (!fired) { fired = true; onLong(); } });
    el.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onTap(); } });
  }

  /* ---------- Animation ---------- */
  _kick() {
    if (this._raf || !this._svg || !this._hass) return;
    if (!this._visible || document.visibilityState === "hidden") return;
    this._last = 0;
    this._raf = requestAnimationFrame((ts) => this._frame(ts));
  }
  _frame(ts) {
    this._raf = null;
    const reduce = this._reduce();
    // auf ca. 30 Bilder/s begrenzen (schont Wanddisplays)
    if (this._last && ts - this._last < 30 && !reduce) { this._raf = requestAnimationFrame((x) => this._frame(x)); return; }
    const raw = this._last ? (ts - this._last) / 1000 : 0.033, dt = Math.min(0.1, raw);
    this._last = ts;
    // Rückblick: abspielen (bis jetzt, dann zurück) und neue Rückblick-Zeit übernehmen.
    // Tempo nach echter Zeit – auch wenn das Gerät weniger Bilder schafft
    const rp = this._rp;
    if (rp && rp.playing) {
      rp.t += Math.min(1, raw) * EFN_RP_SPEED;
      if (rp.t >= Date.now()) this._rpExit();
      else this._rpDirty = true;
    }
    if (this._rp && this._rpDirty) { this._rpDirty = false; this._rpApply(); }
    const k = reduce ? 1 : 1 - Math.exp(-dt / 0.45);
    const t = this._t, d = this._d;
    if (t && t.strings) {
      d.strings = t.strings.map((v, i) => (d.strings && isFinite(d.strings[i]) ? d.strings[i] + (v - d.strings[i]) * k : v));
      for (const key of ["pv", "grid", "bat", "home", "ev", "soc", "socA"]) {
        if (t[key] == null) { d[key] = t[key]; continue; }
        d[key] = isFinite(d[key]) ? d[key] + (t[key] - d[key]) * k : t[key];
      }
      d.reserve = t.reserve; d.elev = t.elev; d.ok = t.ok;
    }
    this._paint(reduce ? 0 : dt);
    const moving = Object.values(this._ribs || {}).some((r) => r.speed) || this._wxAnim || !!this._liq || !!(this._rp && (this._rp.playing || this._rpDirty));
    const settling = t && t.strings && ["pv", "grid", "bat", "home"].some((key) => t[key] != null && Math.abs((t[key] || 0) - (d[key] || 0)) > 0.5);
    const playing = !!(this._rp && this._rp.playing);
    if (!this._raf && (playing || (!reduce && (moving || settling))) && this._visible && document.visibilityState !== "hidden") {
      this._raf = requestAnimationFrame((x) => this._frame(x));
    }
  }
}

const EFN_CSS = `
:host { display: block; }
ha-card { display: block; position: relative; overflow: hidden; padding: 8px 12px 10px; box-sizing: border-box; container-type: inline-size;
  --efn-track: rgba(127,127,127,.16); --efn-line: rgba(127,127,127,.22); --efn-fog: #9aa5b3;
  --efn-disc-a: var(--card-background-color, #fff); --efn-disc-b: var(--card-background-color, #fff); }
@supports (color: color-mix(in srgb, red, blue)) {
  ha-card { --efn-disc-b: color-mix(in srgb, var(--card-background-color, #fff) 93%, var(--primary-text-color, #000)); }
  ha-card.dark { --efn-fog: #7d8794; --efn-disc-a: color-mix(in srgb, var(--card-background-color, #1c1c1c) 88%, #fff); --efn-disc-b: var(--card-background-color, #1c1c1c); }
}
ha-card.fill { display: flex; flex-direction: column; }
.head { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; padding: 4px 4px 2px; }
.head[hidden] { display: none; }
.title { font-size: 16px; font-weight: 500; color: var(--primary-text-color); }
.now { font-size: 13px; color: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
.stage { position: relative; min-height: 0; }
ha-card.fill .stage { flex: 1 1 0; }
.stage > svg { display: block; width: 100%; height: auto; user-select: none; -webkit-user-select: none; border-radius: 12px; }
ha-card.fill .stage > svg { height: 100%; }
.hint { margin: 6px 4px 4px; padding: 10px 12px; border-radius: 12px; border: 1px solid var(--efn-line); background: var(--efn-track); color: var(--primary-text-color); font-size: 14px; line-height: 1.4; display: grid; gap: 4px; }
.hint[hidden] { display: none; }
.hint b { font-weight: 600; }
.hint span { color: var(--secondary-text-color); }
.lab { position: absolute; width: 0; height: 0; overflow: hidden; visibility: hidden; }
svg text { font-family: inherit; fill: var(--primary-text-color); font-variant-numeric: tabular-nums; }
.lbl { fill: var(--secondary-text-color); font-weight: 600; letter-spacing: .02em; }
.sub, .lv { fill: var(--secondary-text-color); }
.lv { font-weight: 500; fill: var(--primary-text-color); }
.val { font-weight: 600; letter-spacing: -.01em; }
.bv { font-variant-numeric: tabular-nums; }
.unit { font-weight: 500; fill: var(--secondary-text-color); }
.halo-s { paint-order: stroke fill; stroke: var(--card-background-color, #fff); stroke-width: 3px; stroke-opacity: .8; stroke-linejoin: round; }
.halo { paint-order: stroke fill; stroke: var(--card-background-color, #fff); stroke-width: 3.5px; stroke-linejoin: round; }
.edge { stroke: var(--efn-line); stroke-width: 1; }
.rt { fill: none; stroke: var(--efn-track); }
.rt.planned { stroke-dasharray: 1.5 5; stroke-linecap: round; }
.rf { fill: none; stroke-linecap: round; }
.ico { fill: var(--secondary-text-color); }
.wxi { fill: var(--secondary-text-color); }
.bart { fill: var(--efn-track); } .bart.planned { fill: none; stroke: var(--efn-track); stroke-dasharray: 2 3; }
.trk { fill: none; stroke: var(--efn-track); stroke-width: 1.5; }
.trk.off { stroke-dasharray: 2 5; }
.fl { fill: none; stroke-linecap: round; }
.glow { opacity: .10; } .core { opacity: .30; } .halo2 { opacity: .30; } .bead { opacity: 1; }
ha-card.dark .glow { opacity: .14; } ha-card.dark .core { opacity: .42; } ha-card.dark .halo2 { opacity: .35; }
.node[role=button] { cursor: pointer; outline: none; }
.node[role=button]:focus-visible .edge, .node[role=button]:focus-visible .satd { stroke: var(--primary-color, #03a9f4); stroke-width: 2; }
.liqb { opacity: .35; }
.resv { stroke: var(--primary-text-color); stroke-opacity: .45; stroke-width: 1.2; stroke-dasharray: 3 3; }
.satd { stroke: var(--efn-line); stroke-width: 1.6; transition: stroke .4s; }
.sat.idle .satd { stroke-dasharray: 3 3; }
.sat.idle .ico { fill: var(--secondary-text-color); }
.prg { opacity: .85; }
.prog { fill: none; stroke: var(--primary-color, #03a9f4); stroke-width: 2.5; stroke-linecap: round; }
.arc { fill: none; stroke: var(--efn-track); stroke-width: 1.4; stroke-dasharray: 2 6; stroke-linecap: round; }
.arcd { fill: none; stroke-width: 2; stroke-linecap: round; opacity: .55; }
.soll { stroke: var(--primary-text-color); stroke-width: 2.2; stroke-linecap: round; opacity: .85; }
.soll.lo { stroke: #F08C2E; opacity: 1; }
tspan.lo { fill: #F08C2E; font-weight: 600; }
.cvline { fill: none; stroke-width: 1.6; stroke-linejoin: round; opacity: .9; }
.cvfc { fill: none; stroke-width: 1.4; stroke-dasharray: 4 4; opacity: .7; }
.cvhome { fill: none; stroke: var(--primary-text-color); stroke-width: 1.2; stroke-linejoin: round; opacity: .28; }
.cvleg .lg-pv { fill: var(--efn-pv); } .cvleg .lg-home { fill: var(--primary-text-color); opacity: .5; }
.sunlbl { fill: var(--secondary-text-color); }
.lg-bat { fill: var(--efn-bat); } .lg-grid { fill: var(--efn-grid); } ha-card.dark .lg-grid { fill: #8387EE; }
.stripe { stroke-linecap: butt; }
.nfc { stroke-width: 1.8; opacity: .85; }
.nnet { fill: none; stroke-width: 3; stroke-dasharray: 1 6; stroke-linecap: round; opacity: .95; }
.nmark { stroke-width: 1.4; stroke-dasharray: 2 3; }
.nlbl { font-weight: 600; fill: var(--primary-text-color); }
ha-card.nt .node.pv { opacity: .62; }
.plate { fill: var(--card-background-color, #fff); opacity: .55; }
ha-card.dark .plate { fill: #171b28; opacity: .62; }
.plate, .peaks, .night, .moon { pointer-events: none; }
.strl { pointer-events: none; }
.pkb { fill: var(--card-background-color, #fff); opacity: .82; stroke: var(--efn-line); stroke-width: .8; }
.pki { fill: var(--secondary-text-color); }
.chip.clr text { paint-order: stroke fill; stroke: var(--card-background-color, #fff); stroke-width: 3px; stroke-opacity: .55; stroke-linejoin: round; }
.stars circle { fill: #5E6AA8; } ha-card.dark .stars circle { fill: #ffffff; }
.clouds .cb { fill: #ffffff; } ha-card.dark .clouds .cb { fill: #6f788a; }
.fog { opacity: .7; } ha-card.dark .fog { opacity: .45; }
.precip line { stroke-linecap: round; }
.precip.rain line { stroke: #5B8FD6; stroke-width: 1.3; opacity: .55; }
.precip.snow line { stroke: #9DB3CC; stroke-width: 3.2; opacity: .85; } ha-card.dark .precip.snow line { stroke: #ffffff; opacity: .75; }
/* Rückblick: Wischfläche, Zeiger, Uhrzeit-Etikett. Flüsse und Beschriftungen lassen Wischen und Tippen durch. */
.flows { pointer-events: none; }
.nodes > text, .nodes > rect, .nodes > line { pointer-events: none; }
.rph { cursor: ew-resize; touch-action: pan-y; outline: none; -webkit-tap-highlight-color: transparent; }
.rph:focus-visible { stroke: var(--primary-color, #03a9f4); stroke-width: 2; }
.rpl { stroke: var(--primary-text-color); stroke-width: 1.3; stroke-dasharray: 2 3; opacity: .5; }
.rpd { fill: var(--primary-text-color); opacity: .7; }
.rpp { fill: var(--primary-text-color); opacity: .86; }
.rpt { fill: var(--card-background-color, #fff); font-weight: 600; }
.rpb { flex: none; font: inherit; font-size: 13px; font-weight: 600; height: 32px; min-width: 32px; padding: 0 14px; border-radius: 16px; border: 0; background: rgba(127,127,127,.14); color: var(--primary-text-color); cursor: pointer; display: inline-grid; place-items: center; }
.rpb.rpplay { padding: 0; width: 32px; }
.rpb svg { width: 18px; height: 18px; fill: currentColor; }
.rpb:focus-visible { outline: 2px solid var(--primary-color, #03a9f4); outline-offset: 1px; }
.rplbl { font-weight: 600; letter-spacing: .02em; }
.rps { flex: 1 1 auto; min-width: 80px; margin: 0; accent-color: var(--efn-pv); }
.rptm { flex: none; min-width: 44px; text-align: right; font-size: 15px; font-weight: 600; color: var(--primary-text-color); font-variant-numeric: tabular-nums; }
.co2.good { fill: var(--success-color, #43a047); } .co2.mid { fill: #E8A21A; } .co2.bad { fill: var(--error-color, #db4437); } .co2.na { fill: var(--secondary-text-color); }
/* Heute */
.today { display: grid; gap: 6px; margin: 6px 4px 2px; font-size: 12.5px; }
.today[hidden] { display: none; }
.tr { display: grid; grid-template-columns: 168px 1fr 136px; grid-template-areas: "l b k"; gap: 4px 12px; align-items: center; }
.tl { grid-area: l; color: var(--secondary-text-color); white-space: nowrap; font-variant-numeric: tabular-nums; }
.tl b { color: var(--primary-text-color); font-weight: 600; margin-right: 6px; }
.tb { grid-area: b; display: flex; height: 18px; border-radius: 9px; overflow: hidden; background: var(--efn-track); }
.tb i { display: flex; align-items: center; justify-content: center; height: 100%; width: 0; font-style: normal; font-size: 11px; font-weight: 600; color: #fff; white-space: nowrap; overflow: hidden; transition: width .8s ease; font-variant-numeric: tabular-nums; }
.tb .s-pv { background: var(--efn-pv); } .tb .s-bat { background: linear-gradient(var(--efn-grid), var(--efn-grid)) right bottom / 0 0 no-repeat var(--efn-bat); } .tb .s-grid { background: var(--efn-grid); }
.tk { grid-area: k; text-align: right; white-space: nowrap; color: var(--secondary-text-color); }
.tk b { font-size: 15px; color: var(--primary-text-color); font-weight: 600; margin-right: 5px; font-variant-numeric: tabular-nums; }
@container (max-width: 560px) {
  .tr { grid-template-columns: 1fr auto; grid-template-areas: "l k" "b b"; gap: 2px 8px; }
}
/* Dock */
.dock { display: grid; grid-template-columns: repeat(auto-fill, minmax(76px, 1fr)); gap: 2px 4px; margin-top: 6px; }
.dock[hidden] { display: none; }
.dk { position: relative; display: flex; flex-direction: column; align-items: center; gap: 1px; padding: 6px 2px 5px; border-radius: 14px; min-width: 0; cursor: default; -webkit-touch-callout: none; user-select: none; -webkit-user-select: none; transition: background .25s; outline: none; }
.dk[role=button] { cursor: pointer; }
.dk[role=button]:hover, .dk[role=button]:focus-visible { background: rgba(127,127,127,.08); }
.dk[hidden] { display: none; }
.dk .ic { position: relative; width: 40px; height: 40px; margin-bottom: 3px; border-radius: 50%; display: grid; place-items: center; background: rgba(127,127,127,.10); color: var(--secondary-text-color); transition: background .3s, color .3s, box-shadow .3s; }
.dk .ic svg { width: 22px; height: 22px; fill: currentColor; }
.dk.on .ic { color: var(--dk-c); background: rgba(127,127,127,.12); box-shadow: 0 0 0 1.5px var(--dk-c); }
@supports (color: color-mix(in srgb, red, blue)) { .dk.on .ic { background: color-mix(in srgb, var(--dk-c) 16%, transparent); } }
.dk.prog .ic::before { content: ""; position: absolute; inset: -4px; border-radius: 50%; background: conic-gradient(var(--primary-color, #03a9f4) calc(var(--prog, 0) * 1turn), rgba(127,127,127,.18) 0);
  -webkit-mask: radial-gradient(farthest-side, transparent calc(100% - 3px), #000 calc(100% - 2.5px)); mask: radial-gradient(farthest-side, transparent calc(100% - 3px), #000 calc(100% - 2.5px)); }
.dk .dn { max-width: 100%; font-size: 11.5px; color: var(--secondary-text-color); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.dk .dv { max-width: 100%; font-size: 12px; font-weight: 500; color: var(--secondary-text-color); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; font-variant-numeric: tabular-nums; }
.dk.on .dv { color: var(--primary-text-color); }
.dk.inflow { background: rgba(127,127,127,.06); }
.dk .pin { position: absolute; top: 4px; right: 10px; width: 13px; height: 13px; fill: var(--primary-color, #03a9f4); opacity: 0; }
.dk.pinned .pin { opacity: .9; }
.dk.warn .ic::after { content: ""; position: absolute; top: 0; right: 0; width: 9px; height: 9px; border-radius: 50%; background: var(--warning-color, #ffa600); box-shadow: 0 0 0 2px var(--card-background-color, #fff); }
.dk.warn .dv { color: var(--warning-color, #ffa600); }
.dock.clr .dn { white-space: normal; display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 3; hyphens: manual; -webkit-hyphens: manual; overflow-wrap: anywhere; line-height: 1.18; text-align: center; font-size: 11px; }
.dock.clr .dv { line-height: 1.25; }
.dk.rest .ic { background: none; box-shadow: inset 0 0 0 1.5px rgba(127,127,127,.35); }
.dk.rest.on .ic { color: var(--dk-c); }
.dk.navt .ic { color: var(--primary-color, #03a9f4); }
.dk.navt .dv { color: var(--primary-color, #03a9f4); }
dialog.bat { border: 0; padding: 0; border-radius: 16px; width: min(440px, 94vw); max-height: 92vh; max-height: calc(100dvh - 24px - 2 * max(env(safe-area-inset-top, 0px), env(safe-area-inset-bottom, 0px))); overflow: auto; background: var(--card-background-color, #fff); color: var(--primary-text-color); box-shadow: 0 12px 40px rgba(0,0,0,.35); }
dialog.bat::backdrop { background: rgba(0,0,0,.45); }
dialog.bat .dh { position: sticky; top: 0; z-index: 2; display: flex; justify-content: flex-end; padding: 6px 8px 0; background: var(--card-background-color, #fff); }
dialog.bat .x { font: inherit; font-size: 18px; width: 40px; height: 40px; border-radius: 50%; border: 0; background: rgba(127,127,127,.12); color: var(--primary-text-color); cursor: pointer; }
dialog.bat akku-steuerung-card { display: block; }
`;
// Regeln, in denen sich die Ansichten unterscheiden
const EFN_CSS2 = `
.mdark { fill: #7d88ab; opacity: .55; } .mlit { fill: #FFF6DC; stroke: #b9a36a; stroke-width: .6; }
ha-card.dark .mdark { fill: #2b3350; opacity: .95; } ha-card.dark .mlit { fill: #F3EFE0; stroke: none; }
ha-card.nt .strl { display: none; }
.rpr { display: flex; align-items: center; gap: 10px; margin: 4px 6px 0; font-size: 13px; color: var(--secondary-text-color); }
.rpr[hidden] { display: none; }
@container (max-width: 420px) { .rplbl { display: none; } }
@media (prefers-reduced-motion: reduce) { .tb i, .dk, .dk .ic, .satd { transition: none; } }
`;
const EFN_CSS3 = `
.mdark { fill: #6d789f; stroke: #56618a; stroke-width: .8; } .mseaD { fill: #56618a; opacity: .35; } .msea { fill: #a8a28d; opacity: .5; } .mray { fill: #fff; opacity: .8; }
ha-card.dark .mdark { fill: #2a3252; stroke: #6d7aa8; } ha-card.dark .mseaD { fill: #1c2340; opacity: .5; } ha-card.dark .msea { fill: #98978f; opacity: .55; }
.strl, .node.pv { transition: opacity .45s; }
ha-card.nt .strl.strl { opacity: 0; }
.node.pv, .chip { touch-action: pan-y; }
.pg, .rpc { pointer-events: none; }
.rplab { transition: opacity .15s; }
.rpg circle { fill: none; stroke: var(--primary-text-color); stroke-width: 1.4; stroke-dasharray: 2.5 2.5; opacity: .6; }
/* Leiste: klappt unter der Zeichnung auf; im Füll-Modus wird die Zeichnung dafür etwas kleiner */
.rpr { position: relative; z-index: 2; height: 0; opacity: 0; overflow: hidden; pointer-events: none; transition: height .28s ease, opacity .22s; }
.rpr.on { height: 38px; opacity: 1; pointer-events: auto; }
.rpi { position: absolute; left: 6px; right: 6px; bottom: 0; height: 32px; display: flex; align-items: center; gap: 10px; font-size: 13px; color: var(--secondary-text-color); }
ha-card.rp .tb i { transition-duration: .25s; }
.rplive { font-weight: 500; opacity: .75; }
@container (max-width: 420px) { .rplbl, .rplive { display: none; } }
@media (prefers-reduced-motion: reduce) { .tb i, .dk, .dk .ic, .satd, .strl, .node.pv, .rpr { transition: none; } }
`;


/* ---------- Neo3 ----------
 * Klasse über der Karte: alles, was in Neo3 anders gezeichnet oder bedient wird (Quelle: PV_neo3 0.3.0). Tag und Nacht sind Seiten
 * nebeneinander, der Rückblick reicht 24 Stunden zurück, nachts steht der Mond mit echter Phase am Himmel. Alles Übrige – Sensoren,
 * Werte, Knoten, Flüsse, Dock, Fenster – kommt aus der Grundklasse. Sie wird nicht angemeldet: _ansicht() schaltet um. */
class PvEnergieflussNeo3 extends PvEnergieflussCard {
  _css() { return EFN_CSS3; }
  _auchWischen(g) { this._bindScrub(g, false); } // auch Sonnen-Knoten, CO₂ und Wetter; Antippen öffnet dort weiter die Details
  _merken() { if (this._rp) this._readLive(); else this._live = this._t; }
  _fetchNeo3() {
    super._fetchNeo3();
    // Verlauf kurz nach dem Öffnen einmal vorab holen, damit schon das erste Wischen echte Werte zeigt
    if (!this._rp && this._config.sky && !this._preT) this._preT = setTimeout(() => { if (this.isConnected && !this._rpData) this._fetchReplay(true); }, 5000);
  }
  // Füll-Modus: Klappt die Leiste zu, wächst die Bühne in kleinen Schritten. Die neue Größe zählt erst, wenn die Leiste ganz zu ist
  _haelt() { return !!this._rp || !!(this._rpRow && this._card && this._card.classList.contains("fill") && this._rpRow.box.getBoundingClientRect().height > 0); }
  _fetchReplay(quiet = false) { if (!this._hass) return undefined; this._fetchPrev(quiet); return super._fetchReplay(quiet); }
  _rpVon(now) { return now - EFN_RP_RANGE - 15 * 60e3; }
  _rpToday() { return this._rpOk(); }
  _rpRange(min) { this._rpGo(Date.now() - EFN_RP_RANGE + min * 60e3); }
  _rpBar(T) {
    return `<div class="rpr" inert><div class="rpi"><button class="rpb rpplay" type="button" aria-label="${T("rp.play")}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="${EFN_PLAY}"/></svg></button>`
      + `<span class="rplbl">${T("rp.name")}</span><input class="rps" type="range" min="0" max="1440" step="5" value="0" aria-label="${T("rp.time")}">`
      + `<b class="rptm"></b><button class="rpb rpnow" type="button"><span>${T("rp.now")}<span class="rplive"></span></span></button></div></div>`;
  }
  _moonText(ph) {
    const p = Math.round(efnMoonLit(ph) * 100), zu = ph < 0.5;
    if (p <= 0 || ph < 0.017 || ph > 0.983) return this._T("moon.new"); // ± 12 Stunden
    if (p >= 100 || Math.abs(ph - 0.5) < 0.017) return this._T("moon.full");
    if (Math.abs(ph - (zu ? 0.25 : 0.75)) < 0.017) return zu ? this._T("moon.q1") : this._T("moon.q3");
    return zu ? this._T("moon.wax", { p }) : this._T("moon.wane", { p });
  }

  // Zwei Seiten (Tag/Nacht); die Verläufe und Ausschnitte sind dieselben wie in Neo2
  _skyCurves(gSky, defs) {
    const G = this._G, c = this._config, col = c.colors, u = this._uid, f = G.f, A0 = G.arc;
    this._skyDefs(defs);
    const g = efnSvg("radialGradient", { id: u + "mface", cx: "42%", cy: "38%", r: "68%" }, defs);
    for (const [o, cl] of [[0, "#FFFDF4"], [0.6, "#F4EFDF"], [1, "#D8D1BC"]]) efnSvg("stop", { offset: o, "stop-color": cl }, g);
    // Zwei Seiten (Tag/Nacht), je zwei Ebenen: lo = Kurven hinter den Wolken, hi = Bogen, Sonne, Mond, Uhrzeiten davor
    this._pgs = [0, 1].map(() => {
      const lo = efnSvg("g", { class: "pg" }, gSky), S = { n: null, page: null, sig: null, main: [], lo };
      lo.style.display = "none";
      const cg = efnSvg("g", { class: "curve", "clip-path": `url(#${u}dome)` }, lo);
      S.area = efnSvg("path", { fill: `url(#${u}cv)` }, cg);
      S.fc = efnSvg("path", { class: "cvfc", stroke: col.pv }, cg);
      S.line = efnSvg("path", { class: "cvline", stroke: col.pv }, cg);
      efnSvg("title", {}, cg).textContent = this._T("cv.title24");
      S.home = efnSvg("path", { class: "cvhome" }, efnSvg("g", { class: "curve", "clip-path": `url(#${u}cvsky)` }, lo));
      const ng = efnSvg("g", { class: "curve night" }, lo);
      S.nv = { g: ng, area: efnSvg("path", { fill: `url(#${u}nv)` }, ng), fcA: efnSvg("path", { fill: `url(#${u}nv)`, opacity: 0.32 }, ng),
        line: efnSvg("path", { class: "cvline", stroke: col.battery }, ng), fc: efnSvg("path", { class: "cvfc nfc", stroke: col.battery }, ng),
        net: efnSvg("path", { class: "nnet", stroke: col.grid }, ng), mark: efnSvg("line", { class: "nmark", stroke: col.grid }, ng) };
      S.nv.lbl = efnSvg("text", { class: "sub nlbl halo-s", "text-anchor": "middle", "font-size": f.tiny }, ng);
      S.leg = S.nvLeg = null;
      if (G.wide) {
        const lgx = A0.x0 + (c.clear_labels ? f.tiny * 0.72 * (this._clock(Date.now(), this._lang()).length + 2) : 0); // neben der Uhrzeit (auch „06:06 AM“)
        const legend = (L) => {
          const g = efnSvg("text", { x: efnF(lgx), y: A0.y0 + 16, "font-size": f.tiny - 0.5, class: "sub cvleg" }, lo);
          for (const [txt, cls] of L) efnSvg("tspan", cls ? { class: cls } : {}, g).textContent = txt;
          g.style.display = "none";
          return g;
        };
        S.leg = legend([["▬ ", "lg-pv"], [this._T("cv.pv") + "  "], ["╌ ", "lg-pv"], [this._T("cv.fc") + "  "], ["— ", "lg-home"], [this._T("cv.home")]]);
        S.nvLeg = legend([["▬ ", "lg-bat"], [this._T("n.battery") + "  "], ["╌ ", "lg-bat"], [this._T("nt.out") + "  "], ["— ", "lg-home"], [this._T("cv.home")]]);
      }
      return S;
    });
    this._cam = null;
  }
  _skyMarks(gSky, defs) {
    const G = this._G, c = this._config, col = c.colors, u = this._uid, f = G.f, A = G.arc, { cx: acx, cy: acy } = this._arcQ;
    // Uhrzeiten von Auf- und Untergang: unter der Grundlinie, dort läuft keine Kurve durch
    const lx = c.clear_labels ? { y: A.y0 + (G.wide ? 16 : 13), a: "start", b: "end" } : { y: A.y0 - 9, a: "middle", b: "middle" };
    for (const S of this._pgs) {
      const hi = S.hi = efnSvg("g", { class: "pg" }, gSky);
      hi.style.display = "none";
      efnSvg("path", { class: "arc", d: `M${efnF(A.x0)} ${A.y0}Q${efnF(acx)} ${efnF(acy)} ${efnF(A.x1)} ${A.y0}` }, hi);
      S.done = efnSvg("path", { class: "arcd", stroke: col.pv }, hi);
      S.sun = efnSvg("g", { class: "sun" }, hi);
      S.glow = efnSvg("circle", { r: 34, fill: `url(#${u}asun)` }, S.sun);
      efnSvg("circle", { r: G.wide ? 11 : 9, fill: col.pv }, S.sun);
      // Mond: dunkle Scheibe, darauf der beleuchtete Teil (echte Phase) mit Mondflecken; auf der Südhalbkugel steht er kopf
      const mr = S.moonR = G.wide ? 16 : 11, south = ((this._hass && this._hass.config) || {}).latitude < 0;
      S.moon = efnSvg("g", { class: "moon" }, hi);
      S.halo = efnSvg("circle", { r: mr * 2.7, fill: `url(#${u}amoon)` }, S.moon);
      const face = efnSvg("g", south ? { transform: "rotate(180)" } : {}, S.moon), cid = `${u}ml${this._pgs.indexOf(S)}`;
      efnSvg("circle", { r: mr, class: "mdark" }, face);
      const maria = (g, cls) => EFN_MARIA.forEach(([x, y, rx, ry]) => efnSvg("ellipse", { class: cls, cx: efnF(x * mr), cy: efnF(y * mr), rx: (rx * mr).toFixed(2), ry: (ry * mr).toFixed(2) }, g));
      maria(face, "mseaD");
      S.lit = [0.35, 0.5, 1].map((o) => efnSvg("path", { class: "mlit", opacity: o, fill: `url(#${u}mface)` }, face)); // drei Lagen: weiche Schattengrenze
      S.litClip = efnSvg("path", {}, efnSvg("clipPath", { id: cid }, defs));
      const sea = efnSvg("g", { "clip-path": `url(#${cid})` }, face);
      maria(sea, "msea");
      efnSvg("circle", { class: "mray", cx: efnF(-0.1 * mr), cy: efnF(0.68 * mr), r: (0.09 * mr).toFixed(2) }, sea); // Krater Tycho
      S.moonT = efnSvg("text", { class: "sunlbl halo-s", "font-size": f.tiny }, hi);
      S.moonKey = null;
      S.moonBox = null;
      // Rückblick: blasser Ring dort, wo jetzt ist
      S.ghost = efnSvg("g", { class: "rpg" }, hi);
      efnSvg("circle", { r: G.wide ? 10 : 7 }, S.ghost);
      S.ghostT = efnSvg("text", { y: G.wide ? -16 : -13, "text-anchor": "middle", "font-size": f.tiny, class: "sunlbl halo-s" }, S.ghost);
      S.ghostT.textContent = this._T("rp.ring");
      for (const g of [S.sun, S.moon, S.moonT, S.ghost]) g.style.display = "none";
      S._pkG = c.peak_icons ? efnSvg("g", { class: "peaks" }, hi) : null; // Symbole der Spitzen über Wolken und Regen
      S._pkSig = null;
      S.riseT = efnSvg("text", { class: "sunlbl halo-s", x: efnF(A.x0), y: lx.y, "text-anchor": lx.a, "font-size": f.tiny }, hi);
      S.setT = efnSvg("text", { class: "sunlbl halo-s", x: efnF(A.x1), y: lx.y, "text-anchor": lx.b, "font-size": f.tiny }, hi);
    }
    // Schriftgrund: hält die Kurve hinter „Sonne“ und den Strings zurück, damit die Schrift lesbar bleibt
    this._plate = c.clear_labels ? { l: efnSvg("rect", { class: "plate", rx: 10, width: 0, height: 0 }, gSky), r: efnSvg("rect", { class: "plate strl", rx: 10, width: 0, height: 0 }, gSky), key: "" } : null;
  }
  _skyCursor(gSky) {
    const G = this._G, f = G.f, A = G.arc;
    const g = efnSvg("g", { class: "rpc" }, gSky);
    g.style.display = "none";
    const fs = f.tiny + 1.5, ph = Math.round(fs * 1.75);
    this._rpCur = { g, line: efnSvg("line", { class: "rpl" }, g), dot: efnSvg("circle", { class: "rpd", r: G.wide ? 3.5 : 3 }, g),
      lab: efnSvg("g", { class: "rplab" }, g), ph, fs };
    this._rpCur.pill = efnSvg("rect", { class: "rpp", height: ph, rx: ph / 2 }, this._rpCur.lab);
    this._rpCur.txt = efnSvg("text", { class: "rpt", "text-anchor": "middle", "font-size": efnF(fs) }, this._rpCur.lab);
    const hit = efnSvg("rect", { class: "rph", x: 0, y: 0, width: G.W, height: efnF(A.y0 + (G.wide ? 12 : 8)), fill: "transparent",
      role: "button", tabindex: 0, "aria-label": this._T("rp.aria24") }, gSky);
    efnSvg("title", {}, hit).textContent = this._T("rp.hint24");
    this._bindScrub(hit);
  }

  /* ---------- Zeitachse: Tag und Nacht als Seiten nebeneinander ----------
   * Jede Seite ist ein Bogen: Tag = Aufgang bis Untergang (Sonne), Nacht = Untergang bis Aufgang (Mond). Gezeigt wird die Seite
   * zur gezeigten Zeit (_viewT: jetzt oder Rückblick). Wechselt sie, gleiten beide Seiten waagrecht weiter (_turn) – live beim
   * Sonnenauf- und -untergang genauso wie beim Zurückspulen und Abspielen.
   * Nummern: ohne Nachthimmel eine Seite je Tag (Mitternacht bis Mitternacht), sonst gerade = Tag, ungerade = die Nacht danach. */
  _viewT() { return this._rp ? this._rp.t : Date.now(); }
  // Auf- und Untergang des heutigen Tages als Paar. Ist der Browser in einer anderen Zeitzone als die Anlage oder liegt sie im hohen
  // Norden, fällt der Untergang erst auf den nächsten Kalendertag. null: keiner in der Nähe (Polartag, Polarnacht) oder unbekannt
  _dayPair() {
    const dt = this._dayTimes(), mid = this._midnight(), D = 864e5;
    if (!dt || Math.abs(dt.rise - mid) > 2 * D || Math.abs(dt.set - mid) > 2 * D) return null;
    const set = dt.set > dt.rise ? dt.set : dt.set + D;
    return set > dt.rise && set - dt.rise < D ? { rise: dt.rise, set } : null;
  }
  _nights() { const c = this._config; return !!(c.sky && c.night_sky && this._dayPair()); }
  _nightNow(raw = false) {
    if (!this._dayPair()) return null;
    if (!this._nights()) return super._nightNow(raw);
    const p = raw || !this._rp ? this._pageAt(Date.now()) : null;
    return p && p.kind === "night" ? { a: p.a, b: p.b } : null;
  }
  _dayNo(t) { const d = new Date(t); return Math.round(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) / 864e5); } // Kalendertag vor Ort, auch bei Zeitumstellung fortlaufend
  _pageByN(n) {
    const dt = this._dayPair(), mid = this._midnight(), k0 = this._dayNo(mid), D = 864e5;
    if (!this._nights()) {
      const k = n - k0, a = this._midnight(mid + k * D + 432e5), p = { n, kind: "day", full: true, a, b: this._midnight(a + 1.5 * D) };
      if (!dt) return { ...p, flat: true };
      const rise = dt.rise + k * D, set = dt.set + k * D;
      if (set > p.b) { p.a = rise - (D - (set - rise)) / 2; p.b = p.a + D; } // Untergang erst morgen: der Tag steht in der Mitte
      return { ...p, rise, set };
    }
    const k = Math.floor(n / 2) - k0, rise = dt.rise + k * D, set = dt.set + k * D;
    return n % 2 === 0 ? { n, kind: "day", a: rise, b: set, rise, set } : { n, kind: "night", a: set, b: rise + D, rise: rise + D, set };
  }
  _pageAt(t) {
    let p = this._pageByN(this._nights() ? 2 * this._dayNo(t) : this._dayNo(t));
    for (let i = 0; i < 3 && t < p.a; i++) p = this._pageByN(p.n - 1);
    for (let i = 0; i < 3 && t > p.b; i++) p = this._pageByN(p.n + 1);
    return p;
  }
  // Abschnitte einer Seite: [x links, x rechts, Zeit links, Zeit rechts]; der ganze Tag hat die Nacht zusammengedrückt am Rand
  _pageSegs(p) {
    const G = this._G, Q = this._arcQ;
    if (p.flat || (p.full && (p.rise <= p.a || p.set >= p.b))) return [[0, G.W, p.a, p.b]];
    if (p.full) return [[0, Q.x0, p.a, p.rise], [Q.x0, Q.x1, p.rise, p.set], [Q.x1, G.W, p.set, p.b]];
    return [[Q.x0, Q.x1, p.a, p.b]];
  }
  _pageX(p, t) {
    const L = this._pageSegs(p), s = L.find((x) => t <= x[3]) || L[L.length - 1];
    return s[0] + ((efnClamp(t, s[2], s[3]) - s[2]) / Math.max(1, s[3] - s[2])) * (s[1] - s[0]);
  }
  // Zeit zu einer Stelle; neben dem Bogen geht es auf die Nachbarseite
  _pageT(p, x) {
    const L = this._pageSegs(p), s = L.find((q) => x <= q[1]) || L[L.length - 1];
    if (!p.full && x < s[0] - 8) return p.a - 30 * 60e3;
    if (!p.full && x > s[1] + 8) return p.b + 30 * 60e3;
    return s[2] + ((efnClamp(x, s[0], s[1]) - s[0]) / Math.max(1e-6, s[1] - s[0])) * (s[3] - s[2]);
  }
  // Zeit je Einheit beim Wischen; am Rand, wo die Nacht zusammengedrückt ist, gebremst
  _pageRate(p, t) { const L = this._pageSegs(p), s = L.find((x) => t <= x[3]) || L[L.length - 1], r = (s[3] - s[2]) / Math.max(1, s[1] - s[0]); return p.full && L.length > 1 && s !== L[1] ? Math.min(r, 4 * 60e3) : r; }
  _arcPt(u) { const Q = this._arcQ, m = 1 - u; return [m * m * Q.x0 + 2 * m * u * Q.cx + u * u * Q.x1, m * m * Q.y0 + 2 * m * u * Q.cy + u * u * Q.y0]; }
  // Seiten nachführen; dt = 0: sofort
  _turn(dt) {
    if (!this._pgs || !this._G) return;
    const pg = this._pageAt(this._viewT());
    this._pg = pg;
    if (this._cam == null || !dt || Math.abs(pg.n - this._cam) > 40) { this._cam = pg.n; this._camV = 0; }
    else if (this._cam !== pg.n) {
      const c0 = efnClamp(this._cam, pg.n - 1, pg.n + 1); // weite Sprünge blättern nur die letzte Seite
      [this._cam, this._camV] = efnDamp(c0, pg.n, this._camV || 0, this._rp ? 0.2 : 0.8, dt);
      if (Math.abs(this._cam - pg.n) < 0.002 && Math.abs(this._camV) < 0.03) { this._cam = pg.n; this._camV = 0; }
    }
    const lo = Math.floor(this._cam);
    for (const n of lo === this._cam ? [lo] : [lo, lo + 1]) {
      const S = this._pgs[((n % 2) + 2) % 2];
      if (S.n !== n) { S.n = n; S.page = this._pageByN(n); S.sig = S.mond = S.aus = null; this._paintPage(S); }
    }
    for (const S of this._pgs) {
      const d = S.n == null ? 9 : S.n - this._cam, on = Math.abs(d) < 0.999;
      for (const g of [S.lo, S.hi]) {
        this._show(g, on);
        if (!on) continue;
        this._attr(g, "transform", d ? `translate(${efnF(d * this._G.W)} 0)` : "translate(0 0)");
        this._attr(g, "opacity", efnClamp(1.1 - Math.abs(d) * 1.25, 0, 1).toFixed(2));
      }
    }
    const night = pg.kind === "night";
    if (this._card.classList.contains("nt") !== night) this._card.classList.toggle("nt", night);
  }
  // Verlauf je 5 Minuten: gestern (für den Rückblick geholt, sonst seit Sonnenuntergang) und heute
  _curvePts() {
    const P = this._prev, F = this._five, e = this._energy, old = P && P.mid === this._midnight() && P.curve.length ? P.curve : (F && F.home) || [];
    const cut = old.length ? old[old.length - 1].t : -Infinity;
    return [...old, ...((e && e.curve) || []).filter((p) => p.t > cut)];
  }
  _socPts() {
    const P = this._prev, F = this._five, old = P && P.mid === this._midnight() ? P.soc : [];
    const cut = old.length ? old[old.length - 1][0] : -Infinity;
    return [...old, ...((F && F.soc) || []).filter((p) => p[0] > cut)];
  }
  // Gestern, nur für den Rückblick: Verbrauch, Sonne, Ladestand und Tageswerte je 5 Minuten (einmal je Tag)
  async _fetchPrev(quiet = false) {
    const c = this._config, mid = this._midnight(), now = Date.now(), en = !!c.energy_today;
    if (this._prevBusy || (this._prev && this._prev.mid === mid && this._prev.en === en) || now - (this._prevAt || 0) < 20000) return;
    this._prevBusy = true;
    this._prevAt = now;
    try {
      // ohne „Heute“ zählt nur der Ladestand (für die Nachtkurve)
      const ids = en ? await this._energyIds() : { pv: [], imp: [], exp: [], bin: [], bout: [] };
      const sid = efnIds(c.battery && c.battery.soc_entity), art = c.design, hk = this._histKey, L = [...new Set([...sid, ...Object.values(ids).flat()])];
      const from = Math.min(this._midnight(now - EFN_RP_RANGE), this._pageAt(now - EFN_RP_RANGE).a); // nach der Zeitumstellung auch vorgestern
      const st = L.length ? await this._hass.callWS({ type: "recorder/statistics_during_period", start_time: new Date(from).toISOString(), period: "5minute",
        statistic_ids: L, types: ["mean", "change"], units: { energy: "kWh" } }) : {};
      if (art !== this._config.design || hk !== this._histKey) return; // inzwischen umgestellt
      const curve = this._slots(st, ids).filter(([t]) => t < mid).map(([t, o]) => {
        const home = Math.max(0, o.pv + o.imp + o.bout - o.exp - o.bin);
        return { t: t + 150000, pv: o.pv * 12000, home: home * 12000, o, f: this._flows({ home, pv: o.pv, grid: o.imp - o.exp, bat: o.bout - o.bin }) };
      });
      this._prev = { mid, en, curve, soc: this._means(st, sid).filter((x) => x[0] < mid), v: now };
    } catch (err) {
      if (!quiet) console.warn("[pv-energiefluss-card] Rückblick: gestern nicht verfügbar", err);
    } finally {
      this._prevBusy = false;
      if (this._rp) { this._rpDirty = true; this._kick(); }
    }
  }

  // Sonnenhöhe zur Rückblick-Zeit, genähert (für Himmelsfarbe, Sterne, Tag/Nacht)
  _rpElev(t) {
    const p = this._pageAt(t), cfg = (this._hass && this._hass.config) || {};
    if (p.flat) return null;
    if (p.kind === "day" && t >= p.rise && t <= p.set) {
      const lat = isFinite(cfg.latitude) ? cfg.latitude : 48;
      const d = new Date(t), doy = Math.round((d - new Date(d.getFullYear(), 0, 0)) / 864e5);
      const decl = 23.44 * Math.sin((2 * Math.PI * (284 + doy)) / 365);
      return Math.max(5, 90 - Math.abs(lat - decl)) * Math.sin((Math.PI * (t - p.rise)) / (p.set - p.rise));
    }
    const h = p.kind === "night" ? Math.min(t - p.a, p.b - t) : t < p.rise ? p.rise - t : t - p.set;
    return -efnClamp((h / 3600e3) * 11, 0, 40);
  }
  // Energie von Mitternacht bis t (aus den 5-Minuten-Abschnitten der Tageskurve), auch für gestern
  _energyUpTo(t) {
    const e = this._energy, m0 = this._midnight(t), L = e ? this._curvePts().filter((p) => p.o && p.t >= m0 && p.t - 150000 < t) : [];
    if (!L.length) return null;
    const r = { pv: 0, imp: 0, exp: 0, bin: 0, bout: 0 }, sp = { pvHome: 0, pvBat: 0, pvGrid: 0, batHome: 0, gridHome: 0, gridBat: 0, batGrid: 0 };
    let bg = 0;
    for (const p of L) {
      const k = efnClamp((t - (p.t - 150000)) / 300000, 0, 1);
      for (const x in r) r[x] += (p.o[x] || 0) * k;
      for (const x in sp) sp[x] += (p.f[x] || 0) * k;
      if (this._orig) bg += (p.f.batHome || 0) * k * this._qAt(p.t);
    }
    if (this._orig) sp.batHomeGrid = bg;
    r.home = Math.max(0, r.pv + r.imp + r.bout - r.exp - r.bin);
    r.has = e.has;
    r.split = sp;
    return r;
  }
  // Sonnenauf- und -untergang aus sun.sun: am Tag liegt next_rising schon morgen (−24 h ≈ heute)
  _sunTimes() {
    if (this._rp) {
      const p = this._pageAt(this._rp.t), T = this._rp.t;
      return p.flat ? null : { rise: p.full && T > p.set ? p.rise + 864e5 : p.rise, set: p.set };
    }
    const s = this._state(this._config.sun_entity || "sun.sun");
    if (!s || !s.attributes) return null;
    const nr = Date.parse(s.attributes.next_rising), ns = Date.parse(s.attributes.next_setting);
    if (!isFinite(nr) || !isFinite(ns)) return null;
    return { rise: s.state === "above_horizon" ? nr - 864e5 : nr, set: ns };
  }
  _paintSky(dt, pvFrac, night) {
    const c = this._config, G = this._G, dark = this._dark, k = dt ? 1 - Math.exp(-dt / 0.35) : 1;
    const wx = c.weather ? this._state(c.weather.entity) : null;
    const sw = (wx && EFN_SKY_WX[wx.state]) || [0];
    // Wetter und Sonnenhöhe weich nachführen – beim Spulen ziehen Wolken und Farben mit, statt umzuspringen
    const X = this._sky || (this._sky = { e: null, cloud: null, fog: 0, pre: 0, kind: null });
    const toCl = c.sky ? sw[0] || 0 : 0, toFog = c.sky && sw[1] ? 1 : 0, toPre = c.sky && sw[2] ? 1 : 0;
    const toE = this._t.elev == null ? (night ? -12 : 20) : efnClamp(this._t.elev, -20, 25);
    const near = (a, b, e = 0.005) => (a == null || Math.abs(b - a) < e ? b : a + (b - a) * k);
    X.e = near(X.e, toE, 0.05); X.cloud = near(X.cloud, toCl); X.fog = near(X.fog, toFog);
    if (toPre && X.kind !== sw[2]) { if (X.pre < 0.05 || !dt) X.kind = sw[2]; }
    X.pre = near(X.pre, toPre && X.kind === sw[2] ? 1 : 0);
    const cloud = X.cloud, fog = X.fog;
    // Farbe: Nacht → Dämmerung → Tag, Wolken grauen ein
    const P = dark
      ? [[-12, [14, 22, 66], 0.85], [-3, [22, 30, 80], 0.75], [3, [140, 80, 50], 0.5], [12, [40, 92, 150], 0.55]]
      : [[-12, [122, 136, 196], 0.38], [-3, [150, 160, 210], 0.38], [3, [255, 190, 130], 0.5], [12, [140, 196, 245], 0.5]];
    const e0 = X.e;
    let rgb = P[0][1], op = P[0][2];
    if (e0 >= P[P.length - 1][0]) { rgb = P[P.length - 1][1]; op = P[P.length - 1][2]; }
    else for (let i = 0; i < P.length - 1; i++) {
      if (e0 >= P[i][0] && e0 < P[i + 1][0]) {
        const q = (e0 - P[i][0]) / (P[i + 1][0] - P[i][0]);
        rgb = P[i][1].map((v, j) => v + (P[i + 1][1][j] - v) * q);
        op = P[i][2] + (P[i + 1][2] - P[i][2]) * q;
        break;
      }
    }
    const gray = dark ? [58, 64, 74] : [168, 176, 186], gk = Math.max(cloud, fog * 0.7) * 0.65;
    rgb = rgb.map((v, j) => Math.round(v + (gray[j] - v) * gk));
    if (!c.sky) op = 0;
    const hex = "#" + rgb.map((v) => v.toString(16).padStart(2, "0")).join("");
    const key = hex + op.toFixed(2);
    if (this._skyKey !== key) {
      this._skyKey = key;
      this._skyStops.forEach((s, i) => { s.setAttribute("stop-color", hex); s.setAttribute("stop-opacity", (op * [1, 0.45, 0][i]).toFixed(3)); });
    }
    const starOp = c.sky ? efnClamp((-(e0) - 2) / 8, 0, 1) * (1 - cloud * 0.85) * (1 - fog * 0.7) : 0;
    this._attr(this._stars, "opacity", starOp.toFixed(2));
    for (const S of this._pgs) if (S.n != null && S.hi.style.display !== "none") this._paintMarks(S, pvFrac, cloud);
    // Wolken, Nebel, Niederschlag. Wolken und Nebel ziehen langsam: nur ca. 8× je Sekunde neu zeichnen.
    this._skyAcc = (this._skyAcc || 0) + (dt || 0);
    const sdt = this._skyAcc >= 0.12 || !this._skyDrawn ? this._skyAcc : 0;
    if (sdt || !this._skyDrawn) { this._skyAcc = 0; this._skyDrawn = true; }
    this._clouds.forEach((cl, i) => {
      const o = efnClamp(cloud * 4 - i, 0, 1); // klarer Himmel: keine Wolke
      this._show(cl.g, o > 0.01);
      if (o <= 0.01) return;
      this._attr(cl.g, "opacity", (o * (0.55 + cloud * 0.35)).toFixed(2));
      if (!sdt && cl.drawn) return;
      cl.drawn = true;
      cl.x += cl.v * sdt;
      if (cl.x > G.W + 10) cl.x = -cl.w - 10;
      this._attr(cl.g, "transform", `translate(${efnF(cl.x)} ${efnF(cl.y)})`);
    });
    this._show(this._fog, fog > 0.01);
    this._attr(this._fog, "opacity", fog.toFixed(2));
    if (fog > 0.01 && (sdt || !this._fogDrawn)) this._fogDrawn = true, this._fogBands.forEach((b) => { if (sdt) { b.x += b.v * sdt; if (b.x > G.W + b.w) b.x = -b.w; if (b.x < -b.w) b.x = G.W + b.w; } this._attr(b.el, "cx", efnF(b.x)); });
    const pre = X.pre > 0.01 ? X.kind : null;
    this._show(this._precipG, !!pre);
    this._attr(this._precipG, "opacity", X.pre.toFixed(2));
    if (pre) {
      if (this._preKind !== pre) {
        this._preKind = pre;
        this._precipG.setAttribute("class", "precip " + pre);
        for (const dr of this._drops) { dr.el.setAttribute("x2", pre === "snow" ? "0" : "-2"); dr.el.setAttribute("y2", pre === "snow" ? "0.1" : "8"); }
      }
      const vy = pre === "snow" ? 22 : 150;
      for (const dr of this._drops) {
        if (dt) { dr.y += vy * dr.v * dt; dr.sway += dt; if (dr.y > G.sky * 0.85) { dr.y = -10; dr.x = Math.random() * G.W; } }
        const x = dr.x + (pre === "snow" ? Math.sin(dr.sway) * 6 : 0);
        dr.el.setAttribute("transform", `translate(${efnF(x)} ${efnF(dr.y)})`);
      }
    }
    this._wxAnim = Math.round(toCl * 4) > 0 || !!toFog || !!toPre || X.e !== toE || cloud !== toCl || fog !== toFog || X.pre !== toPre;
  }
  // Sonne bzw. Mond einer Seite, der zurückgelegte Bogen und im Rückblick ein blasser Ring bei jetzt
  // Zeile unter der Nacht: Uhrzeiten, Legende und Schild machen Platz, solange der Mond am Horizont steht (am Tag wie bisher).
  // Läuft mit jedem Schritt des Monds und gleich nach jedem Zeichnen der Nacht, damit ein neues Schild nie erst falsch steht
  _nightRow(S) {
    const G = this._G, Q = this._arcQ, N = G.pv, R = S.moonR, fs = G.f.tiny, [bx, by, u] = S.mond || [0, 0, 0], c = S.schild, lbl = S.nv && S.nv.lbl;
    const ly = Number(S.riseT.getAttribute("y")), mid = S.riseT.getAttribute("text-anchor") === "middle";
    const wd = (e) => this._textW(e);
    // wie tief der Mond in eine Zeile reicht (weich), und wie weit sie ausweichen muss, damit sie neben ihm steht
    const tief = (y) => (S.mond ? efnClamp((by + R - (y - fs - 10)) / 8, 0, 1) : 0), low = tief(ly);
    const lx = low && u < 0.5 ? low * Math.max(0, bx + R + 5 - (Q.x0 - (mid ? wd(S.riseT) / 2 : 0))) : 0;
    const rx = low && u >= 0.5 ? low * Math.max(0, Q.x1 + (mid ? wd(S.setT) / 2 : 0) - (bx - R - 5)) : 0;
    const right = (e) => e === S.setT || (e === S.nvLeg && Number(e.getAttribute("x")) > G.W / 2);
    for (const e of [S.riseT, S.setT, S.nvLeg]) if (e) this._attr(e, "transform", `translate(${efnF(right(e) ? -rx : lx)} 0)`);
    S.dx = [lx, -rx];
    // Das Schild weicht nur so weit aus, wie der Mond es braucht, und nie bis auf den Ring des Sonnenknotens (sx: nach rechts positiv)
    let sx = 0, aus = [false, false];
    if (c) {
      const b = (wd(lbl) || c.w) / 2, tc = tief(c.y);
      if (tc && c.x > G.W / 2 === u >= 0.5) {
        const dy = N.y - c.y - fs * 0.15, ring = Math.sqrt(Math.max(0, (N.r + N.rw / 2) ** 2 - dy * dy)) + 1;
        const max = Math.max(0, Math.abs(c.x - G.W / 2) - b - Math.max(c.haus, ring));
        sx = u < 0.5 ? efnClamp(tc * (bx + R + 5 - (c.x - b)), 0, max) : -efnClamp(tc * (c.x + b - (bx - R - 5)), 0, max);
      }
      // Stößt eine Uhrzeit ans Schild, bleibt das Schild (der Aufgang steht auch bei „Sonne“). Wieder da ist sie erst mit etwas mehr Platz, sonst blinkt sie
      const eng = (platz, i) => platz < (S.aus && S.aus[i] ? 14 : 4);
      aus = mid ? [c.frei[0] <= 0, c.frei[1] <= 0] : [eng(c.x + sx - b - (Q.x0 + lx + wd(S.riseT)), 0), eng(Q.x1 - rx - wd(S.setT) - (c.x + sx + b), 1)];
    }
    if (lbl) this._attr(lbl, "transform", `translate(${efnF(sx)} 0)`);
    this._show(S.riseT, !aus[0]); this._show(S.setT, !aus[1]);
    if (!S.aus || S.aus[0] !== aus[0] || S.aus[1] !== aus[1]) S.moonBox = null; // der Text am Mond sucht sich einen neuen Platz
    S.aus = aus;
  }
  _paintMarks(S, pvFrac, cloud) {
    const G = this._G, Q = this._arcQ, c = this._config, p = S.page, n0 = this._pg.n, now = Date.now(), t = this._viewT();
    const [a, b] = p.kind === "night" ? [p.a, p.b] : [p.rise, p.set], frac = (x) => (x - a) / (b - a);
    // die Seite, die gerade wegblättert: Sonne/Mond stehen am Horizont
    const raw = p.flat ? -1 : S.n === n0 || p.full ? frac(t) : S.n < n0 ? 1 : 0, u = efnClamp(raw, 0, 1), on = raw >= 0 && raw <= 1;
    const [bx, by] = this._arcPt(u), sun = p.kind === "day" && on, moon = p.kind === "night" && on;
    this._show(S.done, on);
    if (on) {
      const qx = Q.x0 + u * (Q.cx - Q.x0), qy = Q.y0 + u * (Q.cy - Q.y0);
      this._attr(S.done, "d", `M${efnF(Q.x0)} ${efnF(Q.y0)}Q${efnF(qx)} ${efnF(qy)} ${efnF(bx)} ${efnF(by)}`);
      this._attr(S.done, "stroke", moon ? "#8C9CD0" : c.colors.pv);
    }
    this._show(S.sun, sun);
    if (sun) {
      this._attr(S.sun, "transform", `translate(${efnF(bx)} ${efnF(by)})`);
      this._attr(S.glow, "r", efnF((G.wide ? 22 : 17) + (G.wide ? 34 : 24) * Math.min(1, Math.sqrt(Math.max(0, pvFrac)) * 1.3)));
      this._attr(S.sun, "opacity", (1 - cloud * 0.45).toFixed(2));
    }
    this._show(S.moon, moon);
    if (moon) {
      this._attr(S.moon, "transform", `translate(${efnF(bx)} ${efnF(by)})`);
      this._attr(S.moon, "opacity", (1 - cloud * 0.35).toFixed(2));
      const ph = efnMoon(t), key = ph.toFixed(3);
      if (S.moonKey !== key) {
        S.moonKey = key;
        const lit = efnMoonLit(ph), R = S.moonR;
        S.lit.forEach((e, i) => { const q = ph < 0.5 ? Math.min(0.5, ph + [0.014, 0.007, 0][i]) : Math.max(0.5, ph - [0.014, 0.007, 0][i]); e.setAttribute("d", lit < 0.004 ? "" : efnMoonPath(R, q)); });
        S.litClip.setAttribute("d", efnMoonPath(R, ph));
        S.halo.setAttribute("opacity", (0.2 + 0.8 * lit).toFixed(2));
        this._txt(S.moonT, this._moonText(ph));
        S.moonBox = null;
      }
    }
    S.mond = moon ? [bx, by, u] : null;
    if (p.kind === "night") this._nightRow(S);
    this._paintMoonText(S, moon && !this._rp && S.n === n0, bx, by); // erst jetzt: Uhrzeiten und Schild stehen, wo sie hingehören
    const un = p.flat ? -1 : frac(now), here = !!this._rp && un >= 0 && un <= 1;
    this._show(S.ghost, here);
    if (here) {
      const [gx, gy] = this._arcPt(un), dist = S.n === n0 ? Math.hypot(gx - bx, gy - by) : 999;
      this._attr(S.ghost, "transform", `translate(${efnF(gx)} ${efnF(gy)})`);
      const big = p.kind === "night" ? S.moonR - 12 : 0; // der Mond ist größer als früher: Ring erst weiter weg einblenden
      this._attr(S.ghost, "opacity", efnClamp((dist - 8 - big) / 24, 0, 1).toFixed(2));
      this._attr(S.ghostT, "opacity", efnClamp((dist - 46 - big) / 24, 0, 1).toFixed(2));
    }
  }
  // Mondphase als Text neben dem Mond, wo Platz ist: rechts, links, darunter, darüber – sonst weglassen
  _paintMoonText(S, on, x, y) {
    const T = S.moonT, G = this._G, still = this._cam === S.n;
    if (!on) { this._show(T, false); S.moonBox = null; return; }
    if (!still && !S.moonBox) return;
    const at = performance.now(), B = S.moonBox;
    if (B && (!still || (at - B.at < 2000 && Math.abs(x - B.x) + Math.abs(y - B.y) < 1))) return;
    this._show(T, true);
    const r = S.moonR, h = G.f.tiny, w = T.getComputedTextLength() || T.textContent.length * h * 0.55, N = G.pv, m = this._svg.getScreenCTM();
    if (!m || !m.a) return;
    const box = (e) => { const b = e.getBoundingClientRect(); return b.width ? { x: (b.x - m.e) / m.a, y: (b.y - m.f) / m.d, width: b.width / m.a, height: b.height / m.d } : null; };
    const pl = this._plate ? ["x", "y", "width", "height"].map((k) => Number(this._plate.l.getAttribute(k)) || 0) : null;
    const no = [...[this._co2, this._wx].filter(Boolean).flatMap((q) => [box(q.v), box(q.s)]), pl && { x: pl[0], y: pl[1], width: pl[2], height: pl[3] },
      ...this._pvL.slice(0, 3).map(box), ...[S.riseT, S.setT, S.nvLeg, S.nv && S.nv.lbl].map((e) => e && e.textContent && box(e)), { x: N.x - N.r - 8, y: N.y - N.r - 8, width: 2 * N.r + 16, height: 2 * N.r + 16 }, ...(S._pkG ? [...S._pkG.children].map(box) : [])].filter(Boolean);
    const free = (bx, by) => bx > 4 && bx + w < G.W - 4 && by > 3 && by + h < this._arcQ.y0 + 2 && !no.some((b) => bx < b.x + b.width + 8 && bx + w > b.x - 8 && by < b.y + b.height + 2 && by + h > b.y - 2);
    const go = [[x + r + 7, y - h / 2], [x - r - 7 - w, y - h / 2], [x - w / 2, y + r + 5], [x - w / 2, y - r - 5 - h]].find((q) => free(...q));
    S.moonBox = { at, x, y };
    this._show(T, !!go);
    if (go) { this._attr(T, "x", efnF(go[0])); this._attr(T, "y", efnF(go[1] + h * 0.82)); }
  }

  /* Tageskurve unter dem Sonnenbogen: Zeitachse = Bogen (links Aufgang, rechts Untergang, Sonne = jetzt).
   * Fläche = PV-Leistung bis jetzt, gestrichelt = Prognose für den ganzen Tag, dünne Linie = Hausverbrauch.
   * Maßstab (0.6.2): mindestens ein Viertel der Modulleistung, und so groß, dass jeder PV- und Prognosewert unter den
   * Bogen an seiner Stelle passt – der Bogen ist zum Rand hin niedriger, vorher wurden Spitzen am Vormittag/Nachmittag
   * abgeschnitten. Ganz am Rand (unter 30 % der Bogenhöhe) zählt nur diese Höhe, sonst würde ein Wert kurz nach
   * Aufgang alles platt drücken. Der Verbrauch darf über den Bogen ragen, aber nicht über den Himmel hinaus.
   * Neu gezeichnet höchstens alle 30 s. */
  _paintCurve() {
    if (!this._G || !this._pgs || !this._hass) return;
    this._fcSums();
    for (const S of this._pgs) if (S.n != null) { S.page = this._pageByN(S.n); this._paintPage(S); }
  }
  // Eine Seite des Himmels zeichnen (Kurven, Uhrzeiten, Spitzen) – nur wenn sich etwas geändert hat, höchstens alle 30 s
  _paintPage(S) {
    const c = this._config, p = S.page, e = this._energy, fc = this._fcData, now = Date.now(), lang = this._lang();
    const night = p.kind === "night", sim = night && now >= p.a && now < p.b ? this._sim(p) : null;
    // Ausblick im selben Takt wie der Text am Akku, sonst nennen Schild und Text kurz verschiedene Uhrzeiten
    const sig = [this._gkey, p.n, p.a, p.b, sim ? sim.kind + Math.round((sim.empty || sim.full || 0) / 60e3) : "", this._five && this._five.v, this._prev && this._prev.v,
      this._hist && this._hist.k100, e && e.curveV, fc && fc.v, this._pkV || 0, Math.floor(now / 30000)].join("|");
    if (sig === S.sig) return;
    S.sig = sig;
    S.main = [];
    this._txt(S.riseT, p.flat ? "" : night ? `↓ ${this._clock(p.a, lang)}` : `↑ ${this._clock(p.rise, lang)}`);
    this._txt(S.setT, p.flat ? "" : night ? `${this._clock(p.b, lang)} ↑` : `${this._clock(p.set, lang)} ↓`);
    this._show(S.nv.g, night); this._show(S.riseT, true); this._show(S.setT, true);
    S.schild = null; // Schild: Mitte, Zeile, geschätzte Breite, Abstand zur Mitte des Hauses, Platz bis zu den Uhrzeiten
    if (night) {
      for (const el of [S.area, S.line, S.fc]) this._attr(el, "d", "");
      this._show(S.leg, false);
      this._paintNight(S, sim);
    } else {
      this._show(S.nvLeg, false);
      this._paintDay(S, c.sky && c.day_curve !== false && !p.flat);
    }
  }
  _paintDay(S, on) {
    const p = S.page, e = this._energy, fc = this._fcData, now = Date.now(), set = (el, d) => this._attr(el, "d", d);
    if (!on) { for (const el of [S.area, S.line, S.home, S.fc]) set(el, ""); this._show(S.leg, false); this._paintPeaks([], null, null, S, false); return; }
    const Q = this._arcQ, H = (Q.y0 - Q.cy) / 2, span = p.set - p.rise;
    const X = (t) => Q.x0 + ((t - p.rise) / span) * (Q.x1 - Q.x0);
    const pts = (e ? this._curvePts() : []).filter((q) => q.pv != null && q.t >= p.rise - 15 * 60e3 && q.t <= Math.min(now, p.set + 15 * 60e3));
    // aktueller Wert als letzter Punkt – auch im Rückblick der von jetzt
    const L = this._live || this._t;
    if (now > p.rise && now < p.set && L.ok && L.ok.pv && pts.length) pts.push({ t: now, pv: L.pv, home: L.ok.home ? L.home : null });
    const fpts = [], d0 = this._midnight(p.rise);
    if (fc && fc.segs.some((sg) => sg.t0 >= d0 && sg.t0 < d0 + 864e5)) {
      for (let tt = p.rise; tt <= p.set; tt += 10 * 60e3) fpts.push({ t: tt, w: this._fcAt_(tt) });
      fpts.push({ t: p.set, w: 0 });
    }
    const kw = this._kwTot();
    let pmax = kw ? kw * 250 : 1500;
    // Höhe des Bogens an der Stelle t (Anteil der Scheitelhöhe), am Rand mindestens 0,3
    const cap = (tt) => { const u = (tt - p.rise) / span; return Math.max(0.3, 4 * u * (1 - u)); };
    const fit = (w, tt) => { if (w > 0) pmax = Math.max(pmax, w, (w * 0.9) / (0.95 * cap(tt))); };
    for (const q of pts) fit(q.pv, q.t);
    for (const q of fpts) fit(q.w, q.t);
    // Verbrauch: höchstens bis 4 px unter den oberen Rand
    const room = (Q.y0 - 4) / (H * 0.9);
    for (const q of pts) if (q.home > 0) pmax = Math.max(pmax, q.home / room);
    const Y = (w) => Q.y0 - (Math.max(0, w || 0) / pmax) * H * 0.9, xy = (t, w) => `${efnF(X(t))} ${efnF(Y(w))}`;
    if (pts.length >= 2) {
      const line = pts.map((q, i) => `${i ? "L" : "M"}${xy(q.t, q.pv)}`).join("");
      S.main = pts.map((q) => [X(q.t), Y(q.pv)]);
      set(S.line, line);
      set(S.area, `M${efnF(X(pts[0].t))} ${efnF(Q.y0)}` + line.replace(/^M/, "L") + `L${efnF(X(pts[pts.length - 1].t))} ${efnF(Q.y0)}Z`);
      const sm = this._smooth(pts);
      set(S.home, sm.length >= 2 ? sm.map((q, i) => `${i ? "L" : "M"}${xy(q.t, q.w)}`).join("") : "");
      this._paintPeaks(sm, X, Y, S, false);
    } else { for (const el of [S.line, S.area, S.home]) set(el, ""); this._paintPeaks([], null, null, S, false); }
    set(S.fc, fpts.length >= 2 ? fpts.map((q, i) => `${i ? "L" : "M"}${xy(q.t, q.w)}`).join("") : "");
    this._show(S.leg, pts.length >= 2 || fpts.length >= 2);
  }
  // Verbrauch leicht glätten (5-Minuten-Spitzen)
  _smooth(pts) {
    const hp = pts.filter((q) => q.home != null);
    return hp.map((q, i) => ({ t: q.t, w: (hp[Math.max(0, i - 1)].home + q.home * 2 + hp[Math.min(hp.length - 1, i + 1)].home) / 4 }));
  }
  // Prognose-Summe des gezeigten Tages und (abends) des nächsten Tages
  _fcSums() {
    const c = this._config, fc = this._fcData, dt = c.sky && c.day_curve !== false ? this._dayTimes() : null;
    this._fcDayWh = null;
    this._fcNextWh = null;
    if (!fc || !dt) return;
    const a = this._midnight(this._viewT()), sum = (x) => fc.segs.reduce((n, sg) => n + (sg.t0 >= x && sg.t0 < x + 864e5 ? sg.wh : 0), 0);
    this._fcDayWh = sum(a);
    if (!this._rp && Date.now() > dt.set) this._fcNextWh = sum(a + 864e5);
  }
  /* Nachtkurve: Zeitachse = Mondbogen (links Untergang, rechts Aufgang, Mond = gezeigte Zeit). Fläche = Ladestand bis jetzt (0–100 %),
   * gestrichelt = Ausblick, blaue Striche = ab hier Netz, dünne Linie = Hausverbrauch wie am Tag. */
  _paintNight(S, sim) {
    const G = this._G, Q = this._arcQ, V = S.nv, nt = S.page, now = Date.now(), lang = this._lang(), col = this._config.colors;
    const L = this._live || this._t, cur = now >= nt.a && now < nt.b;
    const uhr = G.f.tiny * 0.72 * (this._clock(now, lang).length + 2), lgx = Q.x0 + (this._config.clear_labels ? uhr : 0); // Breite der Uhrzeiten links und rechts (auch „06:06 AM“)
    const H = ((Q.y0 - Q.cy) / 2) * (G.wide ? 0.86 : 0.74), span = nt.b - nt.a;
    const X = (t) => Q.x0 + (efnClamp(t - nt.a, 0, span) / span) * (Q.x1 - Q.x0), Y = (v) => Q.y0 - (efnClamp(v, 0, 100) / 100) * H;
    const path = (A) => A.map((p, i) => `${i ? "L" : "M"}${efnF(X(p[0]))} ${efnF(Y(p[1]))}`).join("");
    const area = (A) => (A.length > 1 ? `M${efnF(X(A[0][0]))} ${efnF(Q.y0)}` + path(A).replace(/^M/, "L") + `L${efnF(X(A[A.length - 1][0]))} ${efnF(Q.y0)}Z` : "");
    const set = (el, d) => this._attr(el, "d", d);
    const soc = this._socPts(), end = Math.min(now, nt.b);
    const past = soc.filter((p) => p[0] + 150e3 >= nt.a && p[0] + 150e3 < end).map((p) => [p[0] + 150e3, p[1]]);
    // Ab Sonnenuntergang: der letzte Wert davor schließt die Lücke am Anfang (kurz danach gibt es noch keinen eigenen)
    const vor = soc.filter((p) => p[0] + 150e3 < nt.a).pop();
    if (vor && nt.a - vor[0] < 30 * 60e3 && nt.a < end) past.unshift([nt.a, vor[1]]);
    if (cur && past.length && L.soc != null) past.push([now, L.soc]);
    S.main = past.map((p) => [X(p[0]), Y(p[1])]);
    set(V.line, past.length > 1 ? path(past) : "");
    set(V.area, area(past));
    set(V.fc, sim && sim.pts.length > 1 ? path(sim.pts) : "");
    set(V.fcA, sim ? area(sim.pts) : "");
    const te = sim && sim.empty && sim.empty < nt.b ? sim.empty : null;
    const res = L.reserve != null ? L.reserve : 5;
    set(V.net, te ? `M${efnF(X(te))} ${efnF(Y(res))}H${efnF(Q.x1)}` : "");
    this._show(V.mark, false); this._show(V.lbl, false);
    // Schild: ab wann Netz bzw. mit wie viel Prozent in den Morgen. Unter der Grundlinie, nie unter dem Haus oder den Uhrzeiten
    const flag = te ? [te, sim.kind === "empty" ? this._T("nt.empty") : this._T(G.wide ? "nt.grid" : "nt.grid_s", { t: this._clock(te, lang) })]
      : sim && sim.kind === "charge" && sim.full < nt.b ? [sim.full, this._T("nt.full", { t: this._clock(sim.full, lang) })] : null;
    if (S.nvLeg) this._attr(S.nvLeg, "x", efnF(lgx));
    if (flag) {
      const fs = G.f.tiny, w = flag[1].length * fs * 0.56, x = X(flag[0]), cx = G.W / 2;
      let lx = efnClamp(x, Q.x0 + uhr + w / 2, Q.x1 - uhr - w / 2);
      const keep = (G.wide ? 34 : 24) + w / 2; // Band Sonne → Haus und Hauskuppe freihalten
      if (Math.abs(lx - cx) < keep) lx = cx + (x < cx ? -keep : keep);
      const ly = Q.y0 + (G.wide ? 16 : 13);
      this._attr(V.lbl, "x", efnF(lx)); this._attr(V.lbl, "y", efnF(ly));
      this._txt(V.lbl, flag[1]);
      this._attr(V.mark, "x1", efnF(x)); this._attr(V.mark, "x2", efnF(x)); this._attr(V.mark, "y1", efnF(Y(te ? res : 100))); this._attr(V.mark, "y2", efnF(Q.y0 + 3));
      this._attr(V.mark, "stroke", te ? col.grid : col.battery);
      this._show(V.mark, true); this._show(V.lbl, true);
      S.schild = { x: lx, y: ly, w, haus: keep - w / 2, frei: [lx - w / 2 - Q.x0 - uhr * 0.8, Q.x1 - uhr * 0.8 - lx - w / 2] };
      if (S.nvLeg && lx - w / 2 < lgx + fs * 27) this._attr(S.nvLeg, "x", efnF(Q.x1 - uhr - fs * 23));
    }
    this._show(S.nvLeg, past.length > 1);
    this._nightRow(S);
    // Verbrauch
    // Akku ohne Zähler im Energie-Dashboard: Sein Anteil fehlte im Verbrauch, dann lieber keine Linie
    const e = this._energy, hp = (e && !e.has.bat ? [] : this._curvePts()).filter((p) => p.t >= nt.a && p.t < end && p.home != null);
    if (cur && L.ok && L.ok.home && hp.length) hp.push({ t: now, home: L.home });
    const sm = this._smooth(hp);
    const pmax = Math.max(2500, ...sm.map((p) => p.w)), Yw = (w) => Q.y0 - (Math.max(0, w) / pmax) * H;
    set(S.home, sm.length > 1 ? sm.map((p, i) => `${i ? "L" : "M"}${efnF(X(p.t))} ${efnF(Yw(p.w))}`).join("") : "");
    this._paintPeaks(sm, X, Yw, S, true);
  }

  /* ---------- Rückblick: Bedienung ----------
   * Waagrecht über den Himmel wischen = Zeit verschieben: Los geht es immer bei der gezeigten Zeit, Sonne oder Mond laufen im selben
   * Maß mit dem Finger mit (nach links = früher). Mehrmals wischen geht weiter zurück, bis 24 Stunden. Senkrecht scrollt die Seite.
   * Tippen spult weich zu dieser Uhrzeit; auf den Teil nach jetzt öffnet es nur die Leiste.
   * rp.want = Ziel, rp.t = gezeigte Zeit: rp.t läuft dem Ziel weich nach (_frame), beim Wischen fast sofort.
   * Loslassen hält die Zeit an; nach 30 s ohne Bedienung, mit „Jetzt“ oder bis jetzt gewischt läuft die Zeit weich zurück. */
  /* Bewegen/Loslassen hängen während des Wischens am Fenster, nicht an der Wischfläche: Wird die Zeichnung mitten im
   * Wischen neu gebaut (Größe ändert sich), läuft das Wischen trotzdem bis zum Loslassen weiter. */
  _bindScrub(el, tap = true) {
    el.addEventListener("pointerdown", (e) => {
      if (e.button > 0 || this._drag) return;
      this._drag = { id: e.pointerId, x: e.clientX, y: e.clientY, at: performance.now(), on: false, tap, el };
      this._fetchReplay(); // Verlauf schon beim Antippen laden
      if (tap) try { el.setPointerCapture(e.pointerId); } catch (err) { /* ohne Capture */ }
      this._dragListen(true);
    });
    // Safari: waagrechtes Wischen soll die Seite nicht verschieben
    el.addEventListener("touchmove", (e) => { if (this._drag && this._drag.on && e.cancelable) e.preventDefault(); }, { passive: false });
    // auf Sonnen-Knoten, CO₂, Wetter: nach dem Wischen nicht auch noch die Details öffnen
    if (!tap) el.addEventListener("click", (e) => { if (performance.now() - (this._dragEnd || -1e4) < 400) { e.stopImmediatePropagation(); e.preventDefault(); } }, true);
    if (tap) el.addEventListener("keydown", (e) => {
      if (e.key !== "Enter" && e.key !== " ") return;
      e.preventDefault();
      this._rpGo(Date.now() - 3600e3);
      this._paintRp(); // Leiste gleich öffnen, sonst nimmt der Regler den Fokus nicht an
      if (this._rpRow) this._rpRow.range.focus();
    });
  }
  _dragListen(on) {
    if (!this._dragH) {
      const svgX = (e) => {
        const m = this._svg && this._svg.getScreenCTM();
        return m ? new DOMPoint(e.clientX, e.clientY).matrixTransform(m.inverse()).x : null;
      };
      const move = (e) => {
        const d = this._drag;
        if (!d || d.id !== e.pointerId) return;
        if (e.pointerType === "mouse" && !e.buttons) { end(e, true); return; } // Loslassen ging verloren (über einer Webseiten-Karte)
        const m = this._svg && this._svg.getScreenCTM(), x = e.clientX, at = performance.now();
        if (!d.on) {
          const dx = Math.abs(e.clientX - d.x), dy = Math.abs(e.clientY - d.y);
          if (dy > 10 && dy > dx) { this._drag = null; this._dragListen(false); return; } // senkrecht: die Seite scrollt
          if (dx < 8 || !m) return;
          d.on = true; d.px = x; d.pt = at; d.v = 0;
          if (!d.tap) try { d.el.setPointerCapture(e.pointerId); } catch (err) { /* ohne Capture */ }
          this._rpGo(this._rp && !this._rp.leaving ? this._rp.t : Date.now(), true);
          return;
        }
        if (!m) return;
        const dx = (x - d.px) / m.a, dt = Math.max(1, at - d.pt); // Weg in Einheiten der Zeichnung, auch wenn sie gerade kleiner wird
        d.px = x; d.pt = at;
        d.v += (dx / dt - d.v) * Math.min(1, dt / 40); // Tempo des Fingers (für den Schwung)
        this._rpMove(dx, true);
      };
      const end = (e, cancel) => {
        const d = this._drag;
        if (!d || d.id !== e.pointerId) return;
        this._drag = null;
        this._dragListen(false);
        if (d.on) {
          this._dragEnd = performance.now();
          // Schwung: schnell gewischt läuft die Zeit noch ein Stück weiter
          if (!cancel && performance.now() - d.pt < 60 && Math.abs(d.v) > 0.35) this._rpMove(efnClamp(d.v * 160, -0.25 * this._G.W, 0.25 * this._G.W), false);
          this._rpRelease();
          return;
        }
        if (cancel || !d.tap || Math.abs(e.clientX - d.x) >= 8 || Math.abs(e.clientY - d.y) >= 8 || performance.now() - d.at > 600) return;
        const x = svgX(e);
        if (x == null || !this._pg) return;
        const t = this._pageT(this._pg, x), now = Date.now();
        if (t < now - 3 * 60e3) this._rpGo(t);
        else if (this._rp) this._rpExit();
        else this._rpGo(now); // nur die Leiste öffnen, das Bild bleibt
      };
      this._dragH = { move, up: (e) => end(e, false), cancel: (e) => end(e, true), on: false };
    }
    const H = this._dragH;
    if (on === H.on) return;
    H.on = on;
    const fn = on ? "addEventListener" : "removeEventListener";
    window[fn]("pointermove", H.move);
    window[fn]("pointerup", H.up);
    window[fn]("pointercancel", H.cancel);
  }
  _rpClamp(t) { const now = Date.now(); return efnClamp(t, now - EFN_RP_RANGE, now); }
  _rpGo(want, dragging = false) {
    if (!this._rp) {
      const now = Date.now();
      this._live = this._t; // Stand von jetzt: Ausblick, Kurvenende und „Jetzt“-Knopf bleiben live
      this._rp = { t: now, want: now, v: 0, playing: false, data: this._rpOk() };
      this._card.classList.add("rp");
    }
    const rp = this._rp;
    this._fetchReplay();
    rp.want = this._rpClamp(want);
    rp.playing = rp.soon = rp.leaving = false;
    rp.dragging = dragging;
    this._rpArm(); // Rückweg immer gestellt – auch wenn ein Loslassen verloren geht
    this._rpDirty = true;
    this._kick();
  }
  // um dx (Einheiten der Zeichnung) verschieben, im Maß der Seite, auf der das Ziel gerade liegt
  _rpMove(dx, dragging) { const rp = this._rp; if (rp) this._rpGo(rp.want + dx * this._pageRate(this._pageAt(rp.want), rp.want), dragging); }
  // Verlauf der letzten 24 Stunden. Ein älterer Stand überbrückt nur die Sekunde, bis der frische da ist („…“ am Etikett)
  _rpOk() { const D = this._rpData; return D && Date.now() - D.at < 3 * 3600e3 ? D : null; }
  _rpRelease() {
    const rp = this._rp;
    if (!rp) return;
    rp.dragging = false;
    if (Date.now() - rp.want < 3 * 60e3) { this._rpExit(); return; } // bis ans Ende gewischt: wieder jetzt
    this._rpArm();
  }
  _rpArm() {
    clearTimeout(this._rpIdle);
    this._rpIdle = setTimeout(() => {
      const d = this._drag;
      if (d && d.on && performance.now() - d.pt < EFN_RP_IDLE) { this._rpArm(); return; } // es wird noch gewischt
      if (d && d.on) { this._drag = null; this._dragListen(false); }
      this._rpExit();
    }, EFN_RP_IDLE);
  }
  // Zurück zu jetzt: die Zeit läuft weich vor, dann endet der Rückblick
  _rpExit() {
    clearTimeout(this._rpIdle);
    const rp = this._rp;
    if (!rp) return;
    rp.playing = rp.soon = rp.dragging = false;
    rp.leaving = true;
    rp.want = Date.now();
    this._rpIdle = setTimeout(() => this._rpEnd(), 2500); // falls gerade nicht gezeichnet wird (Karte nicht sichtbar)
    this._paintRp();
    this._kick();
  }
  _rpEnd() {
    clearTimeout(this._rpIdle);
    if (!this._rp) return;
    this._rp = null;
    this._rpE = null;
    this._rpDirty = false;
    if (this._card) this._card.classList.remove("rp");
    this._readTargets();
    this._evalDevices();
    this._paintSlow();
    this._render(); // im Rückblick wird nicht neu gebaut: Größe von inzwischen (Handy gedreht) nachholen
    this._kick();
  }
  _rpTogglePlay() {
    const rp = this._rp;
    if (!rp) return;
    if (rp.playing || rp.soon) { rp.playing = rp.soon = false; rp.want = rp.t; this._rpArm(); this._paintRp(); return; }
    // am Ende: erst weich an den Anfang spulen, dann abspielen
    const from = Date.now() - rp.want < 10 * 60e3 ? Date.now() - EFN_RP_RANGE : rp.want;
    this._rpGo(from);
    rp.soon = true;
    // Rückweg nach der Abspieldauer + 30 s, falls die Wiedergabe (z. B. Karte nicht sichtbar) nicht bis jetzt kommt
    clearTimeout(this._rpIdle);
    this._rpIdle = setTimeout(() => this._rpExit(), ((Date.now() - from) / EFN_RP_SPEED) * 1000 + EFN_RP_IDLE);
  }
  // Zeit im Rückblick weiterführen (je Bild); raw = echte Sekunden seit dem letzten Bild
  _rpStep(raw, reduce) {
    const rp = this._rp, now = Date.now(), t0 = rp.t;
    if (rp.playing) {
      // Tempo nach echter Zeit – auch wenn das Gerät weniger Bilder schafft
      rp.t = rp.want = rp.t + Math.min(1, raw) * EFN_RP_SPEED;
      if (rp.t >= now) { rp.t = now; this._rpEnd(); return; }
    } else {
      rp.want = rp.leaving ? now : this._rpClamp(rp.want);
      if (reduce) rp.t = rp.want;
      else if (rp.t !== rp.want) {
        [rp.t, rp.v] = efnDamp(rp.t, rp.want, rp.v, rp.dragging ? 0.05 : 0.28, Math.min(0.1, raw));
        if (Math.abs(rp.t - rp.want) < 15e3) { rp.t = rp.want; rp.v = 0; }
      }
      rp.t = this._rpClamp(rp.t);
      if (rp.leaving && now - rp.t < 45e3) { this._rpEnd(); return; }
      if (rp.soon && Math.abs(rp.t - rp.want) < 60e3) { rp.soon = false; rp.playing = true; rp.v = 0; }
    }
    if (rp.t !== t0) this._rpDirty = true;
  }
  // Rückblick-Zeit übernehmen: Werte, Geräte, Tageswerte, Zeiger (höchstens einmal je Bild)
  _rpApply() {
    const rp = this._rp;
    if (!rp) return;
    rp.data = this._rpOk();
    this._readTargets();
    this._evalDevices();
    this._rpE = this._energyUpTo(rp.t);
    this._paintSlow();
  }
  // Stand von jetzt, während die Karte eine andere Zeit zeigt
  _readLive() {
    const rp = this._rp, t = this._t, d = this._d;
    this._rp = null;
    this._readTargets();
    this._live = this._t;
    this._rp = rp; this._t = t; this._d = d;
  }
  // Rückblick: Liegt das Etikett (links, oben, rechts, unten) auf der Uhrzeit von Auf- oder Untergang, blendet sich diese solange aus
  _rpZeiten(b) {
    const fs = this._G ? this._G.f.tiny : 0;
    for (const S of this._pgs || []) [S.riseT, S.setT].forEach((e, i) => {
      let weg = false;
      if (b && S.n != null && e.textContent) {
        const w = this._textW(e), an = e.getAttribute("text-anchor"), y = Number(e.getAttribute("y"));
        const x = Number(e.getAttribute("x")) + ((S.dx || [0, 0])[i]) + (S.n - this._cam) * this._G.W - (an === "middle" ? w / 2 : an === "end" ? w : 0);
        weg = x < b[2] + 2 && x + w > b[0] - 2 && y - fs * 0.8 < b[3] && y + fs * 0.2 > b[1];
      }
      this._sty(e, "opacity", weg ? "0" : "");
    });
  }
  _paintRp() {
    const rp = this._rp, C = this._rpCur, R = this._rpRow, open = !!rp && !rp.leaving;
    if (R && R.box.classList.contains("on") !== open) { R.box.classList.toggle("on", open); R.box.toggleAttribute("inert", !open); }
    if (C) { this._show(C.g, !!rp); if (!rp) { C.k = C.to = C.box = null; this._rpZeiten(null); } }
    if (!rp || !this._G || !this._pg) return;
    const G = this._G, Q = this._arcQ, lang = this._lang(), p = this._pg, still = this._cam === p.n;
    const m0 = this._midnight(), m1 = this._midnight(rp.t), hh = this._clock(rp.t, lang);
    // vorgestern gibt es nur in der ersten Stunde nach der Zeitumstellung: dann steht der Wochentag
    const tag = m1 >= m0 ? hh : m1 >= this._midnight(m0 - 432e5) ? this._T("rp.yest", { t: hh }) : `${new Date(rp.t).toLocaleDateString(lang, { weekday: "short" })} ${hh}`;
    const now = Date.now(), atNow = now - rp.t < 60e3;
    if (C && Q) {
      const x0 = this._pageX(p, rp.t), x = x0 + (p.n - this._cam) * G.W, on = x0 >= Q.x0 && x0 <= Q.x1 && !p.flat;
      const ya = on ? this._arcPt((x0 - Q.x0) / (Q.x1 - Q.x0))[1] : Q.y0;
      // Punkt auf der Kurve (Sonne bzw. Ladestand) zur gezeigten Zeit
      const M = (this._pgs[((p.n % 2) + 2) % 2] || {}).main || [];
      let yd = Q.y0;
      if (M.length > 1 && x0 >= M[0][0] && x0 <= M[M.length - 1][0] + 1) {
        const i = Math.max(1, M.findIndex((q) => q[0] >= x0)), a = M[i - 1], b = M[i];
        yd = a[1] + (b[1] - a[1]) * efnClamp((x0 - a[0]) / Math.max(0.01, b[0] - a[0]), 0, 1);
      }
      this._attr(C.line, "x1", efnF(x)); this._attr(C.line, "x2", efnF(x));
      this._attr(C.line, "y1", efnF(Q.y0)); this._attr(C.line, "y2", efnF(ya));
      this._show(C.line, on && still); this._show(C.dot, still);
      this._attr(C.dot, "cx", efnF(x)); this._attr(C.dot, "cy", efnF(yd));
      const label = atNow || (rp.data && (!this._rpBusy || rp.t < rp.data.at - 10 * 60e3)) ? tag : `${tag} ${this._rpFail ? `· ${this._T("rp.none")}` : "…"}`;
      this._txt(C.txt, label);
      const w = Math.round(label.length * C.fs * 0.6 + C.fs * 1.3), off = (G.wide ? (p.kind === "night" ? 25 : 22) : p.kind === "night" ? 20 : 18) + C.ph / 2;
      // Etikett über Sonne oder Mond. Kein Platz: unter CO₂/Wetter rückt es daneben, am oberen Rand wandert es weich darunter
      const at = performance.now(), cx = (v) => efnClamp(v, w / 2 + 3, G.W - w / 2 - 3), top = ya - off - C.ph / 2;
      if (!C.box || at - C.boxAt > 500) { C.boxAt = at; C.box = [this._co2, this._wx].filter(Boolean).flatMap((q) => [q.v, q.s]).map((e) => e.getBBox()).filter((b) => b.width); }
      const m = C.to ? 9 : 3, hit = C.box.some((b) => cx(x) + w / 2 > b.x - m && cx(x) - w / 2 < b.x + b.width + m && top < b.y + b.height + m);
      const to = C.to = top < (C.to === 1 ? 10 : 2) ? 1 : hit ? 0.5 : 0;
      if (C.k == null || this._reduce()) C.k = to; else C.k += (to - C.k) * (1 - Math.exp(-Math.min(0.1, (at - C.at) / 1000) / 0.09));
      if (Math.abs(to - C.k) < 0.01) C.k = to;
      C.at = at;
      const wk = Math.PI * C.k, yc = ya - off * Math.cos(wk), xc = cx(x + (x < G.W / 2 ? 1 : -1) * (w / 2 + off - C.ph / 2) * Math.sin(wk));
      // beim Umblättern kurz noch über CO₂/Wetter: ausblenden, die Uhrzeit steht auch in der Leiste
      const bad = C.box.some((b) => xc + w / 2 > b.x + 2 && xc - w / 2 < b.x + b.width - 2 && yc - C.ph / 2 < b.y + b.height - 2 && yc + C.ph / 2 > b.y + 2);
      this._sty(C.lab, "opacity", bad ? "0" : "");
      this._rpZeiten(bad ? null : [xc - w / 2, yc - C.ph / 2, xc + w / 2, yc + C.ph / 2]);
      this._attr(C.pill, "x", efnF(xc - w / 2)); this._attr(C.pill, "y", efnF(yc - C.ph / 2)); this._attr(C.pill, "width", String(w));
      this._attr(C.txt, "x", efnF(xc)); this._attr(C.txt, "y", efnF(yc + C.fs * 0.36));
    }
    if (R) {
      if (!(rp.dragging && this.shadowRoot.activeElement === R.range)) {
        const v = String(Math.round((rp.want - now + EFN_RP_RANGE) / 300e3) * 5);
        if (R.range.value !== v) R.range.value = v;
      }
      const run = rp.playing || rp.soon;
      this._attr(R.range, "aria-valuetext", tag);
      this._txt(R.time, hh);
      const L = this._live;
      this._txt(R.live, L && L.ok && L.ok.home ? ` · ${this._fmtW(L.home, lang)}` : "");
      this._attr(R.icon, "d", run ? EFN_PAUSE : EFN_PLAY);
      this._attr(R.play, "aria-label", this._T(run ? "rp.pause" : "rp.play"));
    }
  }
  _frame(ts) {
    this._raf = null;
    const reduce = this._reduce();
    // auf ca. 30 Bilder/s begrenzen (schont Wanddisplays)
    if (this._last && ts - this._last < 30 && !reduce) { this._raf = requestAnimationFrame((x) => this._frame(x)); return; }
    const raw = this._last ? (ts - this._last) / 1000 : 0.033, dt = Math.min(0.1, raw);
    this._last = ts;
    // Rückblick: Zeit weiterführen und übernehmen
    if (this._rp) this._rpStep(raw, reduce);
    if (this._rp && this._rpDirty) { this._rpDirty = false; this._rpApply(); }
    this._turn(reduce ? 0 : dt);
    if (this._rp) this._paintRp();
    const k = reduce ? 1 : 1 - Math.exp(-dt / (!this._rp ? 0.45 : this._rp.t !== this._rp.want || this._rp.playing ? 0.05 : 0.14)); // im Rückblick folgen die Zahlen der Zeit dichter
    const t = this._t, d = this._d;
    if (t && t.strings) {
      d.strings = t.strings.map((v, i) => (d.strings && isFinite(d.strings[i]) ? d.strings[i] + (v - d.strings[i]) * k : v));
      for (const key of ["pv", "grid", "bat", "home", "ev", "soc", "socA"]) {
        if (t[key] == null) { d[key] = t[key]; continue; }
        d[key] = isFinite(d[key]) ? d[key] + (t[key] - d[key]) * k : t[key];
      }
      d.reserve = t.reserve; d.elev = t.elev; d.ok = t.ok;
    }
    this._paint(reduce ? 0 : dt);
    const moving = Object.values(this._ribs || {}).some((r) => r.speed) || this._wxAnim || !!this._liq || this._cam !== (this._pg && this._pg.n) || !!(this._rp && (this._rp.playing || this._rpDirty || this._rp.t !== this._rp.want || (this._rpCur && this._rpCur.k !== this._rpCur.to)));
    const settling = t && t.strings && ["pv", "grid", "bat", "home"].some((key) => t[key] != null && Math.abs((t[key] || 0) - (d[key] || 0)) > 0.5);
    const playing = !!(this._rp && this._rp.playing);
    if (!this._raf && (playing || (!reduce && (moving || settling))) && this._visible && document.visibilityState !== "hidden") {
      this._raf = requestAnimationFrame((x) => this._frame(x));
    }
  }
}

/* ---------- Formular ----------
 * Zeigt unter jedem Feld, was die Karte selbst gefunden hat; geschrieben wird nur, was man ändert. Alles andere aus dem
 * YAML (Strings mit eigenen Sensoren, Statussensoren der Geräte, control, …) bleibt unberührt. */
const EFN_ED = { pv: ["pv", "entity"], grid_entity: ["grid", "entity"], grid_invert: ["grid", "invert"], grid_import: ["grid", "import_entity"], grid_export: ["grid", "export_entity"],
  home: ["home", "entity"], bat_power: ["battery", "power_entity"], bat_invert: ["battery", "invert"], bat_charge: ["battery", "charge_entity"], bat_discharge: ["battery", "discharge_entity"],
  soc: ["battery", "soc_entity"], reserve: ["battery", "reserve_entity"], capacity: ["battery", "capacity_kwh"], ev: ["ev", "entity"], title: ["title"], max_power: ["max_power"], language: ["language"], fill: ["fill"],
  sky: ["sky"], day_curve: ["day_curve"], energy_today: ["energy_today"], design: ["design"], ...Object.fromEntries(EFN_NEO3.map((k) => [k, [k]])) };
const EFN_ED_AN = ["sky", "day_curve", "energy_today"]; // Schalter, die ohne Angabe an sind
// Auswahl im Formular: jede Sprache mit ihrem eigenen Namen, aber nur, was die Karte auch kann
const EFN_ED_SPR = Object.fromEntries(Object.entries({
  de: "Deutsch", en: "English", it: "Italiano", fr: "Français", es: "Español", pt: "Português", cs: "Čeština", pl: "Polski",
  sl: "Slovenščina", hr: "Hrvatski", sk: "Slovenčina", nl: "Nederlands",
}).filter(([l]) => EFN_T[l]));
class PvEnergieflussEditor extends HTMLElement {
  setConfig(c) {
    const l = efnSprache(this._h, c); efnPruefen(c, l);
    if (JSON.stringify(c) !== JSON.stringify(this._c)) this._tipp = {}; // von außen geändert; Home Assistant gibt auch jede eigene Änderung zurück
    this._c = c; this._l = l; this._draw();
  }
  set hass(h) { this._h = h; if (this._c) this._l = efnSprache(h, this._c); if (!this._prefs && !this._ruft) this._holen(); this._draw(); }
  async _holen() {
    this._ruft = true;
    try { this._prefs = await this._h.callWS({ type: "energy/get_prefs" }); } catch (e) { this._prefs = { energy_sources: [], device_consumption: [] }; }
    this._ruft = false; this._F = null; this._draw();
  }
  _t(k, v) { return efnText(this._l, k, v); }
  _name(id) { const s = this._h.states[id]; return (s && s.attributes && s.attributes.friendly_name) || id; }
  _liste() { const c = this._c; return c.consumers === false ? [] : Array.isArray(c.consumers) ? c.consumers : ["auto"]; }
  // Geräte, die einzeln eingestellt werden können (mit Leistungssensor), in der Reihenfolge der Karte
  _geraete() { const l = this._liste(), m = new Map(); for (const x of l) for (const y of x === "auto" ? this._F.consumers : [x]) { const id = efnObj(y) && efnIds(y.entity)[0]; if (id) m.set(id, { ...(m.get(id) || {}), ...efnOhneLeere(y) }); } return [...m.entries()].map(([id, d]) => ({ id, d })); }
  _form() {
    const c = this._c, d = {};
    for (const [k, [a, b]] of Object.entries(EFN_ED)) { const v = b ? (efnObj(c[a]) ? c[a][b] : undefined) : c[a]; d[k] = Array.isArray(v) ? undefined : v; }
    for (const k of EFN_ED_AN) d[k] = c[k] !== false;
    d.design = c.design === "neo3" ? "neo3" : "neo2";
    for (const k of EFN_NEO3) d[k] = c[k] == null ? d.design === "neo3" : c[k] !== false;
    d.fill = !!c.fill; d.grid_invert = !!d.grid_invert; d.bat_invert = !!d.bat_invert; d.language = EFN_ED_SPR[c.language] ? c.language : "auto";
    d.akku = c.battery !== false; d.wetter = c.weather !== false; d.co2an = c.co2 !== false;
    d.weather = typeof c.weather === "string" ? c.weather : efnObj(c.weather) ? c.weather.entity : undefined;
    const W = efnWirksam(c, this._F, this._l);
    W.strings.forEach((s, i) => { d[`kwp_${i}`] = Array.isArray(c.kwp) ? c.kwp[i] || undefined : W.strings.length === 1 ? c.kwp : undefined; });
    const l = this._liste(), auto = l.includes("auto"), eigene = new Set(auto ? this._F.consumers.map((x) => x.entity) : []);
    d.auto = auto; d.devices = l.filter(efnObj).map((x) => efnIds(x.entity)[0]).filter((id) => id && !eigene.has(id));
    this._geraete().forEach(({ d: g }, i) => { d[`d${i}_name`] = g.name; d[`d${i}_icon`] = g.icon; d[`d${i}_steady`] = g.auto_flow === false; d[`d${i}_hidden`] = !!g.hidden; });
    return Object.assign(d, this._tipp);
  }
  _schema(d) {
    const T = (k, v) => this._t(k, v), an = (name) => ({ name, selector: { boolean: {} } }), w = (name) => ({ name, selector: { entity: { filter: { domain: "sensor", device_class: "power" } } } });
    const zahl = (name, unit, o) => ({ name, selector: { number: { min: 0, mode: "box", step: 0.01, unit_of_measurement: unit, ...o } } }), teil = (title, schema) => ({ name: "", type: "expandable", title, schema });
    const c = this._c, S = efnWirksam(c, this._F, this._l).strings, eigene = Array.isArray(c.strings) && c.strings.length > 0;
    return [
      { name: "design", required: true, selector: { select: { mode: "list", options: ["neo2", "neo3"].map((value) => ({ value, label: T("ed." + value) })) } } },
      ...(d.design === "neo3" ? [teil(T("ed.sec_neo3"), EFN_NEO3.filter((k) => d.akku || !["battery_origin", "night_sky"].includes(k)).map(an))] : []),
      teil(T("ed.sec_pv"), [...(eigene ? [] : S.map((s, i) => zahl(`kwp_${i}`, "kWp", { max: 1000 }))), w("pv")]),
      teil(T("ed.sec_grid"), [w("grid_entity"), an("grid_invert"), w("grid_import"), w("grid_export"), w("home")]),
      teil(T("ed.sec_bat"), [an("akku"), ...(d.akku ? [{ name: "soc", selector: { entity: { filter: { domain: "sensor", device_class: "battery" } } } }, w("bat_power"), an("bat_invert"), w("bat_charge"), w("bat_discharge"),
        { name: "reserve", selector: { entity: { filter: [{ domain: "number" }, { domain: "input_number" }, { domain: "sensor" }] } } }, zahl("capacity", "kWh", { max: 500 })] : [])]),
      teil(T("ed.sec_dev"), [an("auto"), { name: "devices", selector: { entity: { multiple: true, filter: { domain: "sensor", device_class: "power" } } } }, w("ev"),
        ...this._geraete().map(({ id, d: g }, i) => teil(g.name || this._name(id), [{ name: `d${i}_name`, selector: { text: {} } }, { name: `d${i}_icon`, selector: { icon: {} } }, an(`d${i}_steady`), an(`d${i}_hidden`)]))]),
      teil(T("ed.sec_more"), [an("wetter"), ...(d.wetter ? [{ name: "weather", selector: { entity: { filter: { domain: "weather" } } } }] : []), an("co2an"), an("sky"), ...(d.sky ? [an("day_curve")] : []), an("energy_today"), an("fill"),
        { name: "title", selector: { text: {} } }, zahl("max_power", "W", { max: 1000000, step: 100 }),
        { name: "language", selector: { select: { mode: "dropdown", options: [{ value: "auto", label: T("ed.lang_auto") }, ...Object.entries(EFN_ED_SPR).map(([value, label]) => ({ value, label }))] } } }]),
    ];
  }
  _label(x) { if (!x.name) return undefined; const k = /^kwp_(\d+)$/.exec(x.name), g = /^d\d+_(\w+)$/.exec(x.name); if (k) { const s = efnWirksam(this._c, this._F, this._l).strings[+k[1]]; return this._t("ed.kwp", { n: (s && s.name) || "" }); } return this._t(`ed.${g ? g[1] : x.name}`); }
  // Hilfe unter dem Feld: erst, was gefunden wurde, sonst die feste Erklärung
  _hilfe(x) {
    const c = this._c, F = this._F, n = (v) => efnIds(v).map((id) => this._name(id)).join(" + "), B = F.battery || {}, G = F.grid || {}, f = (v) => (v ? this._t("ed.found", { x: v }) : undefined);
    const eG = efnObj(c.grid) && (c.grid.entity || c.grid.import_entity || c.grid.export_entity), eB = efnObj(c.battery) && (c.battery.power_entity || c.battery.charge_entity || c.battery.discharge_entity);
    const fest = { pv: "pv_h", grid_entity: "grid_entity_h", bat_power: "bat_power_h", home: "home_h", reserve: "reserve_h", capacity: "capacity_h", fill: "fill_h", max_power: "max_power_h", design: "design_h", ...Object.fromEntries(EFN_NEO3.map((k) => [k, k + "_h"])) }[x.name];
    const da = { pv: !(c.pv && c.pv.entity) && F.strings.map((s) => n(s.entity)).join(" + "), grid_entity: !eG && n(G.entity), grid_import: !eG && n(G.import_entity), grid_export: !eG && n(G.export_entity), home: !(c.home && c.home.entity) && F.home && n(F.home.entity),
      soc: n(B.soc_entity), bat_power: !eB && n(B.power_entity), bat_charge: !eB && n(B.charge_entity), bat_discharge: !eB && n(B.discharge_entity), reserve: n(B.reserve_entity), capacity: B.capacity_kwh && `${B.capacity_kwh} kWh`, weather: F.weather && n(F.weather),
      auto: F.consumers.length ? F.consumers.map((g) => g.name).join(", ") : undefined }[x.name];
    if (/^d\d+_steady$/.test(x.name)) return this._t("ed.steady_h");
    return [fest && this._t(`ed.${fest}`), f(da)].filter(Boolean).join(" · ") || undefined;
  }
  _draw() {
    if (!this._c || !this._h || !this._prefs || !customElements.get("ha-form")) return;
    if (!this._F || this._Fe !== this._h.entities) { this._F = efnFinden(this._h, this._prefs); this._Fe = this._h.entities; }
    if (!this._f) {
      this._f = document.createElement("ha-form");
      this._f.computeLabel = (x) => this._label(x); this._f.computeHelper = (x) => this._hilfe(x);
      this._f.addEventListener("value-changed", (ev) => { ev.stopPropagation(); this._changed(ev.detail.value); });
      this.append(this._f);
    }
    const d = this._form(), sig = JSON.stringify([this._l, this._schema(d)]);
    this._f.hass = this._h;
    if (sig !== this._sig) { this._sig = sig; this._f.schema = this._schema(d); } // sonst klappten die Abschnitte bei jeder Änderung neu auf
    this._f.data = d;
  }
  _changed(v) {
    const c = this._c, o = this._form(), n = { ...c }, ch = (k) => JSON.stringify(v[k]) !== JSON.stringify(o[k]) && !(v[k] === "" && o[k] === undefined), leer = (x) => x === undefined || x === null || x === "";
    const setz = (a, b, x) => { if (!b) { if (leer(x)) delete n[a]; else n[a] = x; return; } const q = { ...(efnObj(n[a]) ? n[a] : {}) }; if (leer(x)) delete q[b]; else q[b] = x; if (Object.keys(q).length) n[a] = q; else delete n[a]; };
    if (ch("akku")) { if (v.akku) { if (this._bat) n.battery = this._bat; else delete n.battery; } else { this._bat = c.battery; n.battery = false; } }
    if (ch("wetter")) { if (v.wetter) delete n.weather; else n.weather = false; }
    if (ch("co2an")) { if (v.co2an) delete n.co2; else n.co2 = false; }
    if (v.wetter && ch("weather")) setz("weather", null, v.weather);
    for (const [k, [a, b]] of Object.entries(EFN_ED)) {
      if (!ch(k) || (a === "battery" && n.battery === false)) continue;
      if (k === "design") { if (v[k] === "neo3") n[k] = "neo3"; else delete n[k]; }
      else if (EFN_NEO3.includes(k)) { if (v[k] === (v.design === "neo3")) delete n[k]; else n[k] = !!v[k]; }
      else if (EFN_ED_AN.includes(k)) { if (v[k]) delete n[k]; else n[k] = false; }
      else if (k === "language") { if (v[k] === "auto") delete n[k]; else setz(a, b, v[k]); }
      else setz(a, b, v[k] === false ? undefined : v[k]);
    }
    const S = efnWirksam(c, this._F, this._l).strings;
    if (S.some((s, i) => ch(`kwp_${i}`))) { const l = S.map((s, i) => Number(v[`kwp_${i}`]) || 0); if (l.every((x) => !x)) delete n.kwp; else n.kwp = l.length === 1 ? l[0] : l; }
    // Die 0 am Anfang von „0,8“ steht nicht in den Einstellungen. Ohne sie im Feld stehen zu lassen, bliebe nur „,8“ übrig.
    this._tipp = Object.fromEntries(S.map((s, i) => [`kwp_${i}`, v[`kwp_${i}`]]).filter(([, x]) => x === 0));
    // Geräte
    const G = this._geraete();
    if (ch("auto") || ch("devices") || G.some((g, i) => ["name", "icon", "steady", "hidden"].some((k) => ch(`d${i}_${k}`)))) {
      let L = this._liste().filter(efnObj);
      const autoIds = new Set(v.auto ? this._F.consumers.map((x) => x.entity) : []), soll = new Set(v.devices || []), war = new Set(o.devices);
      L = L.filter((x) => { const id = efnIds(x.entity)[0]; return !(id && war.has(id) && !soll.has(id) && !autoIds.has(id)); });
      for (const id of soll) if (!L.some((x) => efnIds(x.entity)[0] === id)) L.push({ entity: id });
      G.forEach(({ id, d: g }, i) => {
        const neu = {};
        for (const [k, key, f] of [["name", "name", (x) => x], ["icon", "icon", (x) => x], ["steady", "auto_flow", (x) => (x ? false : undefined)], ["hidden", "hidden", (x) => x || undefined]]) if (ch(`d${i}_${k}`)) neu[key] = f(v[`d${i}_${k}`]);
        if (!Object.keys(neu).length) return;
        let j = L.findIndex((x) => efnIds(x.entity)[0] === id); if (j < 0) { L.push({ entity: id }); j = L.length - 1; }
        L[j] = efnOhneLeere({ ...L[j], ...neu });
      });
      if (!v.auto) L = L.filter((x) => !(efnIds(x.entity)[0] && Object.keys(x).length === 1 && !soll.has(efnIds(x.entity)[0]) && this._F.consumers.some((y) => y.entity === efnIds(x.entity)[0])));
      else L = L.filter((x) => !(autoIds.has(efnIds(x.entity)[0]) && Object.keys(x).length === 1)); // nur noch der Sensor: steht schon in `auto`
      if (v.auto && !L.length) delete n.consumers; else if (!v.auto && !L.length) n.consumers = false; else n.consumers = [...(v.auto ? ["auto"] : []), ...L];
    }
    this._c = n; this._draw();
    this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: n }, bubbles: true, composed: true }));
  }
}

if (!customElements.get("pv-energiefluss-card")) {
  customElements.define("pv-energiefluss-card", PvEnergieflussCard);
  if (!customElements.get("pv-energiefluss-card-editor")) customElements.define("pv-energiefluss-card-editor", PvEnergieflussEditor);
  window.customCards = window.customCards || [];
  const l = efnSprache(null, null);
  window.customCards.push({ type: "pv-energiefluss-card", name: efnText(l, "card.name"), description: efnText(l, "card.desc"), preview: true, documentationURL: "https://github.com/jdeixi/ha-byd-hvs-hvm-manager#readme" });
  console.info(`%c PV-ENERGIEFLUSS %c ${EFN_VERSION} `, "background:#14A38B;color:#fff;font-weight:600", "background:#333;color:#fff");
}
// Sensorsuche auch für die Karte „Grundlast“ (haus-grundlast-card): (hass, Energie-Einstellungen) → { home: { entity }, … }
if (!globalThis.FBM_FINDEN) globalThis.FBM_FINDEN = efnFinden;
// Für die Prüfung ohne Browser (tests/energiefluss_test.mjs)
if (typeof globalThis !== "undefined" && globalThis.__EFN_TEST) Object.assign(globalThis.__EFN_TEST, { efnFinden, efnWirksam, efnText, efnAutark, efnSprache, efnPruefen, EFN_T, PvEnergieflussCard, PvEnergieflussNeo3, PvEnergieflussEditor, efnMoon, efnMoonLit });
