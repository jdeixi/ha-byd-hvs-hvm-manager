// Passt der Text? Zeichnet alle Reiter des Dashboards „BYD Akku“ in echtem Chrome, 380 und 1280 px breit, und meldet Text,
// der abgeschnitten ist, übereinander liegt, aus der Karte ragt oder die Seite breiter macht. Ohne Home Assistant.
//   node dev/karten_breite.mjs <Sprache>[,<Sprache> …] [--bilder=<Ordner>] [--reiter=akku,steuerung] [--breiten=380,1280]
//   --dehnen=1.3      Fehlende Texte der eigenen Karten durch gedehntes Englisch ersetzen (Blindtext): zeigt, wo es eng ist,
//                     bevor es Übersetzungen gibt. Die Zahl sagt, wie viel länger die Wörter werden.
//   --alle            auch melden, was auf Deutsch an derselben Stelle genauso ist (sonst nur gezählt)
//   --karten=<Ordner> eine andere Fassung der Karten (Vorgabe: custom_components/byd_hvs_manager/frontend)
//   --html=<Ordner>   das gezeichnete HTML je Ansicht schreiben, zum Vergleich zweier Fassungen
//   Ende mit 1, wenn etwas gemeldet wurde, das es auf Deutsch nicht gibt.
//
// Statt Home Assistant gibt es hier ein erfundenes Haus mit fester Uhr und nachgemachte ha-card und ha-icon. Die Schrift ist
// die des Browsers, nicht Roboto: Auf ein, zwei Pixel genau ist die Prüfung nicht. Formulare (ha-form) zeichnet nur Home
// Assistant selbst, die sind nicht dabei. Chrome startet mit eigenem Profil und geht am Ende wieder zu.
import { spawn } from "node:child_process";
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HIER = path.dirname(fileURLToPath(import.meta.url)),
  J = JSON.stringify,
  args = process.argv.slice(2);
const opt = (n, std) => {
  const x = args.find((a) => a.startsWith(`--${n}=`));
  return x ? x.slice(n.length + 3) : std;
};
const KARTEN = path.resolve(opt("karten", path.join(HIER, "..", "custom_components", "byd_hvs_manager", "frontend")));
const SPRACHEN = (args.find((a) => !a.startsWith("--")) || "de").split(",").filter(Boolean),
  DEHNEN = Number(opt("dehnen", 0));
const BREITEN = opt("breiten", "380,1280").split(",").map(Number),
  BILDER = opt("bilder"),
  HTML = opt("html"),
  NUR = opt("reiter");
const ALLE = args.includes("--alle"),
  CHROME = process.env.CHROME || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/* ---------- Was gezeichnet wird: Dashboard, Reiter, Zustände ([Name, Schritt in der Karte K]) und die Uhrzeit ---------- */
const TAG = "2026-06-15T11:05:00Z",
  NACHT = "2026-06-15T20:30:00Z"; // ohne Sonne, der Akku gibt ab
const klick = (s) => `K.shadowRoot.querySelector(${J(s)}).click()`,
  tipp = (a, w = "") => `K._tipp(${J(a)}, ${J(w)}, document.createElement("b"))`;
const zeig = "K.shadowRoot.querySelector('[data-sel]').click()";
const REITER = [
  ["byd-akku", "energiefluss"],
  ["byd-akku", "energiefluss", [], NACHT],
  ["byd-akku-neo3", "energiefluss"],
  ["byd-akku-neo3", "energiefluss", [], NACHT],
  ["byd-akku", "statistik"],
  ["byd-akku", "heatmap"],
  ["byd-akku", "vorschau"],
  ["byd-akku", "akku"],
  ["byd-akku", "steuerung"],
  [
    "byd-akku",
    "verbraucher",
    [
      ["geraet", zeig],
      ["jahr", klick("[data-act='mode|year']")],
    ],
  ],
  ["byd-akku", "grundlast", [["90", klick("[data-range='90']")]]],
  ["byd-akku", "einstrahlung", [["flaeche", "const b = K.shadowRoot.querySelector('[data-pl=\"1\"]'); if (b) b.click()"]]],
  [
    "byd-akku-neo3",
    "akku",
    [
      ["alles", tipp("alles")],
      ["modul", tipp("modul", "2")],
      ["ansicht", "K._ansicht(1)"],
    ],
  ],
  ["byd-akku-neo3", "steuerung", [["automatik", tipp("teil", "res")]]],
  ["byd-akku-neo3", "einstrahlung", [["alles", tipp("alles")]]],
];
// ein Fenster je Zustand: vorher alles zu
const ZU = `for (const M of [K, K._mot]) if (M && M.shadowRoot)
  for (const d of M.shadowRoot.querySelectorAll("dialog[open]")) d.close();`;

/* ---------- Das Haus. Läuft im Browser, alle Werte sind erfunden ---------- */
function haus(l, helfer) {
  const H = 36e5,
    T = 864e5,
    jetzt = () => Date.now(),
    S = {},
    E = {},
    G = {};
  const z = (id, state, a = {}) => {
    const t = new Date(jetzt() - 6e4).toISOString();
    S[id] = {
      entity_id: id,
      state: String(state),
      last_changed: t,
      last_updated: t,
      attributes: { friendly_name: id, ...a },
    };
  };
  const reg = (id, platform, key, dev) => {
    E[id] = { entity_id: id, platform, translation_key: key, device_id: dev || null };
  };
  const welle = (t, n) => (Math.sin(t / 7.3e6 + n * 2.1) + 1) / 2,
    stunde = (t) => new Date(t).getHours();
  const sonne = (t) => {
    const h = stunde(t) + new Date(t).getMinutes() / 60,
      d = new Date(t),
      m = (d.getMonth() + d.getDate() / 31) / 12;
    const jahr = 0.55 - 0.45 * Math.cos(2 * Math.PI * (m - 0.03)),
      wolke = 0.35 + 0.65 * welle(Math.floor(t / T) * T, 3);
    return Math.max(0, Math.sin(((h - 6) / 14) * Math.PI)) * jahr * wolke;
  };
  const ab2025 = (t) => (t > Date.UTC(2025, 5, 1) ? 1 : 0.84);
  // je Zähler: kWh in der Stunde, die bei t beginnt
  const Z = {
    "sensor.haus_carport": (t) => 5.1 * sonne(t),
    "sensor.haus_garage": (t) => 3.8 * sonne(t) * (2 - ab2025(t)),
    "sensor.haus_bezug": (t) => 0.21 + 0.5 * welle(t, 1) * (sonne(t) > 0.1 ? 0.1 : 1),
    "sensor.haus_einspeisung": (t) => 4 * sonne(t),
    "sensor.haus_akku_rein": (t) => 1.6 * sonne(t),
    "sensor.haus_akku_raus": (t) => (sonne(t) > 0.05 ? 0.05 : 0.45),
  };
  const geraete = [
    ["Server", 0.06],
    ["Boiler", 0.31],
    ["Aquarium", 0.04],
    ["Router", 0.012],
    ["TV", 0.09],
    ["Wallbox", 0.6],
    ["Pool", 0.25],
  ];
  geraete.forEach(([n, k], i) => {
    Z[`sensor.haus_${n.toLowerCase()}`] = (t) => (i % 3 && stunde(t) < 6 ? 0.2 : 1) * k * (0.4 + welle(t, i));
  });
  const W = (kw) => (t) => kw * 1000 * sonne(t),
    M = {
      // Messwerte
      "sensor.haus_einstrahlung": (t) => 950 * sonne(t),
      "sensor.haus_carport_w": W(5.1),
      "sensor.haus_garage_w": W(3.8),
      "sensor.haus_netz_w": (t) => 700 * welle(t, 1) - 3800 * sonne(t),
      "sensor.haus_akku_w": (t) => (sonne(t) > 0.05 ? -1600 * sonne(t) : 450),
      "sensor.haus_ladestand": (t) => 25 + 60 * Math.max(0, Math.sin(((stunde(t) - 7) / 18) * Math.PI)),
      "sensor.haus_temperatur": () => 24.6,
    };
  for (const id of Object.keys(Z)) {
    const n = geraete.find(([x]) => id.endsWith(`_${x.toLowerCase()}`));
    z(id, 4321.5, {
      friendly_name: n ? n[0] : id.slice(12),
      device_class: "energy",
      unit_of_measurement: "kWh",
      state_class: "total_increasing",
    });
  }
  for (const [id, f] of Object.entries(M)) {
    const [dc, u] = /_w$/.test(id)
      ? ["power", "W"]
      : /strahlung/.test(id)
        ? ["irradiance", "W/m²"]
        : /stand/.test(id)
          ? ["battery", "%"]
          : ["temperature", "°C"];
    z(id, f(jetzt()).toFixed(1), { device_class: dc, unit_of_measurement: u, state_class: "measurement" });
  }
  for (const [n, k] of geraete)
    z(`sensor.haus_${n.toLowerCase()}_w`, Math.round(k * 900), {
      friendly_name: n,
      device_class: "power",
      unit_of_measurement: "W",
      state_class: "measurement",
    });
  // Akku wie von byd_hvs: zwei Module, darin eine Zelle weit und zwei etwas daneben
  const zelle = (m, i, plus = 0) =>
    3300 + ((i * 7 + m * 3) % 9) + plus + ({ 1.4: -70, 2.9: -150, "2.20": 70 }[`${m}.${i}`] || 0);
  const zellen = (m, plus) => Array.from({ length: 32 }, (_, i) => zelle(m, i, plus));
  for (const m of [1, 2])
    z(`sensor.byd_tower_1_module_${m}`, 105600, { cell_voltages: zellen(m, 0), cell_temperatures: [20, 21, 22, 21] });
  const byd = {
    state_of_charge: 61,
    state_of_health: 97,
    power: -850,
    battery_voltage: 211,
    min_temperature: 20,
    max_temperature: 22,
    error: "No Error",
    battery_type: "HVS",
    towers: 1,
    modules: 2,
    tower_1_balancing_status: "8".padStart(4, "0").padEnd(32, "0"),
  };
  for (const [k, v] of Object.entries(byd)) {
    z(`sensor.byd_${k}`, v);
    reg(`sensor.byd_${k}`, "byd_hvs", k, "akku");
  }
  z("sensor.byd_bms_log", "1");
  for (const [id, , o] of helfer) {
    const d = id.split(".")[0],
      start = {
        input_select: (o.options || [])[id === "input_select.akku_modus" ? 0 : 1],
        input_number: o.initial ?? o.min ?? 0,
        input_datetime: "2026-06-01 12:00:00",
        input_boolean: "off",
      }[d];
    z(id, start ?? "", { ...o, ...(d === "input_datetime" ? { timestamp: Date.UTC(2026, 5, 1, 12) / 1000 } : {}) });
  }
  z("input_select.akku_zeitplan", "Aktiv", { options: ["Aus", "Nur beobachten", "Aktiv"] });
  z("select.haus_steuermodus", "auto", { options: ["auto", "manual"] });
  z("weather.home", "partlycloudy", { temperature: 24.6, temperature_unit: "°C", humidity: 51, cloud_coverage: 40 });
  const hell = sonne(jetzt()) > 0;
  z("sun.sun", hell ? "above_horizon" : "below_horizon", {
    elevation: hell ? 58 : -12,
    azimuth: hell ? 210 : 325,
    next_rising: "2026-06-16T02:54:00Z",
    next_setting: `2026-06-${hell ? 15 : 16}T18:56:00Z`,
  });
  const solar = (n) => ({
    type: "solar",
    stat_energy_from: `sensor.haus_${n}`,
    stat_rate: `sensor.haus_${n}_w`,
    name: n === "carport" ? "Carport" : "Garage",
    config_entry_solar_forecast: ["prognose"],
  });
  const prefs = {
    energy_sources: [
      solar("carport"),
      solar("garage"),
      {
        type: "grid",
        stat_energy_from: "sensor.haus_bezug",
        stat_energy_to: "sensor.haus_einspeisung",
        stat_rate: "sensor.haus_netz_w",
        number_energy_price: 0.3,
        number_energy_price_export: 0.08,
        cost_adjustment_day: 0,
      },
      {
        type: "battery",
        stat_energy_from: "sensor.haus_akku_raus",
        stat_energy_to: "sensor.haus_akku_rein",
        stat_rate: "sensor.haus_akku_w",
        stat_soc: "sensor.haus_ladestand",
        capacity: 5.12,
      },
    ],
    device_consumption: geraete.map(([n]) => ({
      stat_consumption: `sensor.haus_${n.toLowerCase()}`,
      stat_rate: `sensor.haus_${n.toLowerCase()}_w`,
      name: n,
    })),
  };
  // Langzeitstatistik ab Oktober 2024
  const AB = Date.UTC(2024, 9, 1),
    anfang = { "5minute": (t) => t - (t % 3e5), hour: (t) => t - (t % H) };
  const datum = (f) => (t) => {
    const d = new Date(t);
    d.setHours(0, 0, 0, 0);
    f(d);
    return +d;
  };
  Object.assign(anfang, {
    day: datum(() => {}),
    week: datum((d) => d.setDate(d.getDate() - ((d.getDay() + 6) % 7))),
    month: datum((d) => d.setDate(1)),
  });
  const summe = {}; // je Zähler die laufende Summe zu Beginn jeder Stunde
  const bis = (id, t) => {
    const L = (summe[id] = summe[id] || [0]),
      n = Math.max(0, Math.floor((t - AB) / H));
    while (L.length <= n) L.push(L[L.length - 1] + Z[id](AB + (L.length - 1) * H));
    return L[n] + Z[id](AB + n * H) * (Math.max(0, t - AB - n * H) / H);
  };
  const statistik = (q) => {
    const von = Math.max(AB, Date.parse(q.start_time)),
      ende = Math.min(jetzt(), q.end_time ? Date.parse(q.end_time) : Infinity),
      out = {},
      an = anfang[q.period || "hour"];
    for (const id of q.statistic_ids || []) {
      if (!Z[id] && !M[id]) continue;
      const L = (out[id] = []);
      for (let a = an(von); a < ende;) {
        let e = an(a + { "5minute": 3e5, hour: H, day: 25.5 * H, week: 7.1 * T, month: 31.5 * T }[q.period || "hour"]);
        if (e <= a) e = a + H;
        if (Z[id]) {
          const x = bis(id, a),
            y = bis(id, Math.min(e, jetzt()));
          L.push({ start: a, end: e, change: y - x, sum: y, state: y });
        } else {
          const w = Math.max(1, Math.round((e - a) / H)),
            v = Array.from({ length: Math.min(w, 24 * 31) }, (_, i) => M[id](a + i * H));
          L.push({
            start: a,
            end: e,
            mean: v.reduce((x, y) => x + y, 0) / v.length,
            min: Math.min(...v),
            max: Math.max(...v),
          });
        }
        a = e;
      }
    }
    return out;
  };
  const verlauf = (q) => {
    const von = Date.parse(q.start_time),
      ende = Math.min(jetzt(), q.end_time ? Date.parse(q.end_time) : Infinity),
      out = {};
    for (const id of q.entity_ids || []) {
      const f = M[id] || M[id.replace(/^sensor\.byd_state_of_charge$/, "sensor.haus_ladestand")],
        m = /_module_(\d)$/.exec(id);
      if (m) {
        out[id] = Array.from({ length: Math.max(2, Math.floor((ende - von) / 18e5)) }, (_, i) => ({
          s: "105600",
          a: { cell_voltages: zellen(+m[1], Math.round(18 * Math.sin(i / 5)) - 4), cell_temperatures: [20, 21, 22, 21] },
          lu: von / 1000 + i * 1800,
        }));
        continue;
      }
      out[id] = f ? [] : S[id] ? [{ s: S[id].state, a: S[id].attributes, lu: von / 1000 }] : [];
      for (let t = von; f && t < ende; t += 3e5)
        out[id].push({ s: f(t).toFixed(1), lu: t / 1000, ...(t === von ? { a: S[id].attributes } : {}) });
    }
    return out;
  };
  const antwort = {
    "energy/get_prefs": () => prefs,
    "energy/info": () => ({ cost_sensors: {}, solar_forecast_domains: [] }),
    "energy/solar_forecast": () => ({
      prognose: {
        wh_hours: Object.fromEntries(
          Array.from({ length: 72 }, (_, i) => {
            const t = anfang.day(jetzt()) + i * H;
            return [new Date(t).toISOString(), 8900 * sonne(t)];
          }),
        ),
      },
    }),
    "recorder/statistics_during_period": statistik,
    "history/history_during_period": verlauf,
    "frontend/get_user_data": () => ({ value: null }),
    "recorder/statistic_during_period": (q) => {
      const r =
        statistik({
          ...q,
          ...(q.fixed_period || q.calendar || {}),
          start_time: new Date(jetzt() - T).toISOString(),
          statistic_ids: [q.statistic_id],
        })[q.statistic_id] || [];
      return { change: r.reduce((a, x) => a + (x.change || 0), 0) };
    },
    "recorder/get_statistics_metadata": (q) =>
      (q.statistic_ids || [])
        .filter((id) => S[id])
        .map((id) => ({
          statistic_id: id,
          has_sum: !!Z[id],
          has_mean: !!M[id],
          statistics_unit_of_measurement: S[id].attributes.unit_of_measurement,
        })),
    "config/entity_registry/list": () => Object.values(E),
    "logbook/get_events": () => [{ entity_id: "input_select.akku_zeitplan", when: jetzt() / 1000 - 3600, message: "Test" }],
  };
  return {
    states: S,
    entities: E,
    devices: { akku: { id: "akku", name: "BYD" } },
    areas: {},
    services: {},
    language: l,
    locale: { language: l, number_format: "language", time_format: "language", time_zone: "local" },
    themes: { darkMode: false },
    panels: {},
    config: {
      time_zone: "Europe/Vienna",
      country: G.land || "DE",
      currency: "EUR",
      latitude: 48.2,
      longitude: 16.4,
      components: ["byd_hvs", "energy", "recorder", "history"],
      state: "RUNNING",
      version: "2026.12.3",
    },
    user: { id: "test", name: "Test", is_admin: true, is_owner: true },
    formatEntityState: (x) => x.state,
    localize: () => "",
    hassUrl: (p) => p,
    callWS: async (q) => (antwort[q.type] ? antwort[q.type](q) : /list$/.test(q.type) ? [] : {}),
    callApi: async () => {
      throw { status_code: 404, message: "404" };
    },
    callService: async () => {
      throw new Error("hier wird nichts geschaltet");
    },
    connection: {
      subscribeEvents: async () => () => {},
      subscribeMessage: async () => () => {},
      addEventListener() {},
      removeEventListener() {},
    },
  };
}

/* ---------- Messen. Läuft im Browser ---------- */
function messen(K) {
  const wurzel =
    [
      ...(function* f(r) {
        for (const e of r.querySelectorAll("dialog[open]")) yield e;
        for (const e of r.querySelectorAll("*")) if (e.shadowRoot) yield* f(e.shadowRoot);
      })(document),
    ].pop() || K;
  const rahmen = wurzel.getBoundingClientRect(),
    T = [],
    F = [],
    kreise = [];
  const hoch = (e) => e.assignedSlot || e.parentElement || (e.getRootNode() || {}).host || null;
  const wo = (e) =>
    [e.parentElement, e]
      .filter(Boolean)
      .map((x) => (x.getAttribute("class") || x.localName).split(/\s+/).slice(0, 2).join("."))
      .join(">")
      .slice(0, 60);
  const sammeln = (n) => {
    if (n.shadowRoot) sammeln(n.shadowRoot);
    if (n.localName === "circle") {
      const b = n.getBoundingClientRect();
      if (b.width >= 40) kreise.push({ x: b.left + b.width / 2, y: b.top + b.height / 2, r: b.width / 2 });
    }
    for (const c of n.childNodes) {
      if (c.nodeType !== 3) {
        if (c.nodeType === 1 && !/^(style|script|title|ha-icon)$/i.test(c.localName)) sammeln(c);
        continue;
      }
      const p = c.parentElement || c.getRootNode().host;
      if (!c.data.trim() || !p) continue;
      if (!p.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })) continue; // auch zugeklapptes <details>
      const r = document.createRange();
      r.selectNodeContents(c);
      const b = [...r.getClientRects()].filter((x) => x.width > 0.5 && x.height > 0.5);
      if (b.length) T.push({ t: c.data.trim(), p, b });
    }
  };
  sammeln(wurzel);
  for (const x of T) {
    let klemmt = null,
      stil = null,
      teils = false;
    for (let e = x.p; e; e = hoch(e)) {
      const cs = getComputedStyle(e),
        r = e.getBoundingClientRect(),
        da = cs.display !== "inline" && cs.display !== "contents";
      if (da && /auto|scroll/.test(cs.overflowX) && e.scrollWidth > e.clientWidth + 1) {
        x.rollt = true;
        break;
      }
      if (
        da &&
        !klemmt &&
        /hidden|clip/.test(cs.overflowX) &&
        x.b.some((b) => b.right > r.right + 1.5 || b.left < r.left - 1.5)
      ) {
        klemmt = e;
        stil = cs;
      }
      if (da && cs.overflowY !== "visible") {
        // was oben und unten übersteht, ist nicht zu sehen; beim Rollen ist das in Ordnung
        const da2 = x.b.filter((b) => Math.min(b.bottom, r.bottom) - Math.max(b.top, r.top) > b.height / 2);
        if (da2.length < x.b.length && /hidden|clip/.test(cs.overflowY)) teils = true;
        x.b = da2;
        if (!da2.length) break;
      }
      if (e === wurzel || e.localName === "dialog") break;
    }
    if (x.rollt || !x.b.length) {
      x.weg = true;
      continue;
    } // ganz verdeckt: zugeklappt oder weggerollt
    if (teils) F.push(["Zeilen fehlen", wo(x.p), x.t]);
    if (klemmt) {
      F.push([stil.textOverflow === "ellipsis" ? "gekürzt mit …" : "abgeschnitten", wo(x.p), x.t]);
      x.weg = true;
      continue;
    }
    const drueber = Math.max(...x.b.map((b) => Math.max(b.right - rahmen.right, rahmen.left - b.left)));
    if (drueber > 1.5) F.push([`ragt ${Math.round(drueber)} px hinaus`, wo(x.p), x.t]);
  }
  const sicht = T.filter((x) => !x.weg);
  for (let i = 0; i < sicht.length; i++)
    for (let j = i + 1; j < sicht.length; j++) {
      const a = sicht[i],
        c = sicht[j];
      const trifft = a.b.some((x) =>
        c.b.some(
          (y) =>
            Math.min(x.right, y.right) - Math.max(x.left, y.left) > 2 &&
            Math.min(x.bottom, y.bottom) - Math.max(x.top, y.top) > 4,
        ),
      );
      if (trifft) F.push(["übereinander", `${wo(a.p)} / ${wo(c.p)}`, `${a.t} | ${c.t}`]);
    }
  // Text mitten in einem gezeichneten Kreis darf nicht über dessen Rand laufen. Es zählt der kleinste Kreis um den Text
  kreise.sort((a, b) => a.r - b.r);
  for (const x of sicht)
    for (const b of x.b) {
      const mx = b.left + b.width / 2,
        my = b.top + b.height / 2,
        k = kreise.find((c) => Math.abs(mx - c.x) < c.r * 0.2 && Math.abs(my - c.y) < c.r * 0.8);
      const mehr = k ? b.width / 2 + Math.abs(mx - k.x) - Math.sqrt(k.r ** 2 - (my - k.y) ** 2) : 0;
      if (mehr > 1.5) F.push([`ragt ${Math.round(mehr)} px aus dem Kreis`, wo(x.p), x.t]);
    }
  const breit = document.documentElement.scrollWidth - innerWidth;
  if (breit > 0) F.push([`Seite ${breit} px zu breit`, "", ""]);
  return {
    texte: T.map((x) => x.t),
    funde: F,
    hoehe: Math.round(Math.max(K.getBoundingClientRect().height, rahmen.height)),
  };
}
/* Was gerade zu sehen ist, als Text: Schattenbäume ausgeschrieben, ohne Stil */
function abzug(K) {
  const offen = function* f(r) {
    for (const e of r.querySelectorAll("dialog[open]")) yield e;
    for (const e of r.querySelectorAll("*")) if (e.shadowRoot) yield* f(e.shadowRoot);
  };
  const g = (n, tief) => {
    if (n.nodeType === 3) return n.data.trim() ? `${tief}${n.data.trim()}\n` : "";
    if (n.nodeType !== 1 && n.nodeType !== 11) return "";
    if (/^(style|script)$/i.test(n.localName || "")) {
      const summe = [...n.textContent].reduce((h, c) => (h * 31 + c.charCodeAt(0)) | 0, 7);
      return `${tief}<${n.localName}> ${n.textContent.length}:${summe}\n`;
    }
    const kopf =
        n.nodeType === 11
          ? ""
          : `${tief}<${n.localName}${[...n.attributes].map((a) => ` ${a.name}="${a.value}"`).join("")}>\n`,
      t2 = `${tief} `;
    return kopf + (n.shadowRoot ? g(n.shadowRoot, t2) : "") + [...n.childNodes].map((c) => g(c, t2)).join("");
  };
  return g([...offen(document)].pop() || K, "");
}

/* ---------- Blindtext: Englisch, jedes Wort gedehnt; Platzhalter und einzelne Zeichen bleiben ---------- */
function dehnen(L, l, f) {
  const wort = (w) => (w.length < 3 ? w : w + w.slice(1, 1 + Math.max(1, Math.round(w.length * (f - 1)))));
  const satz = (t) =>
    typeof t === "object"
      ? Object.fromEntries(Object.entries(t).map(([k, x]) => [k, satz(x)]))
      : t
          .split(/(\{\w+\})/)
          .map((x, i) => (i % 2 ? x : x.replace(/[A-Za-z]+/g, wort)))
          .join("");
  for (const T of L)
    if (T) {
      const alt = T[l] || {};
      T[l] = {};
      for (const [k, t] of Object.entries(T.en)) T[l][k] = alt[k] ?? satz(t);
    }
}

/* ---------- Seite und kleiner Server ---------- */
const HELFER = JSON.parse(
  (/^const AKS_HELPERS = (\[.*\]);?$/m.exec(fs.readFileSync(path.join(KARTEN, "akku-steuerung-card.js"), "utf8")) || [
    0,
    "[]",
  ])[1],
);
const lader = fs.readFileSync(path.join(KARTEN, "ha-byd-hvs-hvm-logger.js"), "utf8"),
  DATEIEN = [...lader.matchAll(/import "\.\/([\w-]+\.js)/g)].map((m) => m[1]);
/* Läuft im Browser vor den Karten: feste Uhr, Fehler sammeln, nachgemachte Bausteine von Home Assistant */
const vorweg = function (beginn) {
  const Uhr = Date,
    los = performance.now(),
    start = Uhr.parse(beginn),
    jetzt = () => Math.round(start + performance.now() - los);
  window.Date = class Date extends Uhr {
    constructor(...a) {
      if (a.length) super(...a);
      else super(jetzt());
    }
    static now() {
      return jetzt();
    }
  };
  window.__KARTEN_TEST = {};
  window.__EFN_TEST = {};
  window.__fehler = [];
  const merke = (e) => {
    const grund = e.reason || {};
    window.__fehler.push(String(grund.stack || grund.message || e.message || e.reason));
  };
  addEventListener("error", merke);
  addEventListener("unhandledrejection", merke);
  const teil = (name, css, innen) =>
    customElements.define(
      name,
      class extends HTMLElement {
        constructor() {
          super();
          this.attachShadow({ mode: "open" }).innerHTML = `<style>:host{${css}}</style>${innen}`;
        }
      },
    );
  const rand = "background:#fff;border:1px solid #e0e0e0;border-radius:12px;color:#212121";
  teil("ha-card", `display:block;position:relative;box-sizing:border-box;${rand}`, "<slot></slot>");
  const gross = "width:var(--mdc-icon-size,24px);height:var(--mdc-icon-size,24px)";
  teil("ha-icon", `display:inline-flex;${gross};vertical-align:middle;flex:none`, "");
  const createCardElement = (c) => {
    const e = document.createElement(String(c.type).replace("custom:", ""));
    e.setConfig(c);
    return e;
  };
  window.loadCardHelpers = async () => ({ createCardElement });
};
const FARBEN = {
  "primary-text-color": "#212121",
  "secondary-text-color": "#727272",
  "primary-color": "#03a9f4",
  "divider-color": "rgba(0,0,0,.12)",
  "card-background-color": "#fff",
  "primary-background-color": "#fafafa",
  "ha-card-background": "#fff",
  "secondary-background-color": "#e5e5e5",
};
const seite = (l, uhr) => `<!doctype html><html lang="${l}"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><style>
:root{${Object.entries(FARBEN)
  .map(([k, v]) => `--${k}:${v}`)
  .join(";")}}
body{margin:0;padding:8px;background:#fafafa;color:#212121;-webkit-text-size-adjust:100%;
  font:14px/20px Roboto,Noto,"Helvetica Neue",Arial,sans-serif}</style>
<div id="platz"></div><script>(${vorweg})(${J(uhr)});
const haus = ${haus}, messen = ${messen}, abzug = ${abzug}, dehnen = ${dehnen};
</script><script type="module">
for (const n of ${J(DATEIEN.filter((n) => !/blueprints/.test(n)))}) {
  try { await import("/karten/" + n); } catch (e) { __fehler.push(n + ": " + e.message); }
}
await customElements.whenDefined("reiter-neo-card"); await new Promise((r) => setTimeout(r, 50));
const K = { ...__KARTEN_TEST, ...__EFN_TEST };
if (${DEHNEN} && ${J(l)} !== "de") dehnen([K.HGL_T, K.VB_T, K.PVE_T, K.EFN_T, K.FBM_D, K.N3_I18N], ${J(l)}, ${DEHNEN});
window.__hass = haus(${J(l)}, ${J(HELFER)}); window.__bereit = true;
</script></html>`;
const server = http.createServer((q, a) => {
  const u = new URL(q.url, "http://x"),
    js = /^\/karten\/([\w-]+\.js)$/.exec(u.pathname);
  if (js && DATEIEN.includes(js[1])) {
    a.setHeader("content-type", "text/javascript");
    a.end(fs.readFileSync(path.join(KARTEN, js[1])));
    return;
  }
  if (/^\/[\w-]+$/.test(u.pathname)) {
    a.setHeader("content-type", "text/html; charset=utf-8");
    a.end(seite(u.searchParams.get("l") || "de", u.searchParams.get("uhr") || TAG));
    return;
  }
  a.statusCode = 404;
  a.end();
});
await new Promise((r) => server.listen(0, "127.0.0.1", r));
const BASIS = `http://127.0.0.1:${server.address().port}`;

/* ---------- Chrome ---------- */
const profil = fs.mkdtempSync(path.join(os.tmpdir(), "karten-breite-"));
const chrome = spawn(
  CHROME,
  [
    "--headless=new",
    "--remote-debugging-port=0",
    `--user-data-dir=${profil}`,
    "--no-first-run",
    "--no-default-browser-check",
    "--hide-scrollbars",
    "about:blank",
  ],
  { stdio: ["ignore", "ignore", "pipe"] },
);
const ende = async (code) => {
  server.close();
  if (chrome.exitCode == null) {
    const zu = new Promise((r) => chrome.once("exit", r));
    chrome.kill();
    await Promise.race([zu, sleep(5000)]);
  }
  try {
    fs.rmSync(profil, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
  } catch {
    /* Chrome räumt noch */
  }
  process.exit(code);
};
const port = await new Promise((r) => {
  let s = "";
  const t = setTimeout(() => r(null), 20000);
  chrome.on("error", () => r(null));
  chrome.stderr.on("data", (d) => {
    s += d;
    const m = /ws:\/\/127\.0\.0\.1:(\d+)\//.exec(s);
    if (m) {
      clearTimeout(t);
      r(m[1]);
    }
  });
});
if (!port) {
  console.error(`Chrome startet nicht (${CHROME}); mit CHROME=<Pfad> ein anderer`);
  await ende(2);
}
const tab = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json(),
  ws = new WebSocket(tab.webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener("open", r, { once: true }));
let nr = 0;
const offen = new Map();
ws.addEventListener("message", (e) => {
  const m = JSON.parse(e.data);
  if (m.id && offen.has(m.id)) {
    offen.get(m.id)(m);
    offen.delete(m.id);
  }
});
const send = (method, params = {}) =>
  new Promise((r) => {
    const i = ++nr;
    offen.set(i, r);
    ws.send(J({ id: i, method, params }));
  });
const ev = async (x) => {
  const r = await send("Runtime.evaluate", { expression: x, awaitPromise: true, returnByValue: true }),
    f = r.result && r.result.exceptionDetails;
  if (f) throw new Error((f.exception || {}).description || f.text);
  return r.result.result.value;
};
const bis = async (x, ms = 20000) => {
  for (const t = Date.now(); Date.now() - t < ms;) {
    try {
      const v = await ev(x);
      if (v) return v;
    } catch {
      /* lädt noch */
    }
    await sleep(100);
  }
  return null;
};
await send("Page.enable");
await send("Emulation.setTimezoneOverride", { timezoneId: "Europe/Vienna" });
await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });

const BAU = (d, r) => `(async () => {
  const S = customElements.get("ll-strategy-dashboard-${d}");
  const bmslog = { sensor: "sensor.byd_bms_log" };
  const akku = { soc_entity: "sensor.haus_ladestand", watch: ["M1.4"], minmax: "today", bmslog };
  const an = { energiefluss: true, verbraucher: true, grundlast: true, einstrahlung: true };
  if (${J(d)} === "byd-akku-neo3") an.energiefluss_karte = { design: "neo3" };
  const k = (await S.generate({ type: "custom:${d}", akku, ...an }, __hass)).views[0].cards[0];
  localStorage.clear(); const e = document.createElement(k.type.replace("custom:", ""));
  e.setConfig({ ...k, default: ${J(r)}, key: "breite" }); e.hass = __hass;
  document.querySelector("#platz").replaceChildren(e); window.__R = e; return k.tabs ? k.tabs.length : -1; })()`;
const KARTE = `[...__R.shadowRoot.querySelectorAll(".body > *")]
  .find((e) => e.getBoundingClientRect().height > 0 && !e.hidden)`;
const ruhig = async () => {
  let war = null,
    gleich = 0;
  for (let i = 0; i < 60 && gleich < 4; i++) {
    await sleep(150);
    const x = await ev(`(() => { const k = ${KARTE}; if (!k) return "";
      return k.localName + Math.round(k.getBoundingClientRect().height) + "/" + abzug(k).length; })()`).catch(() => "");
    gleich = x && x === war ? gleich + 1 : 0;
    war = x;
  }
};

async function zeichne(l, w) {
  const out = new Map(),
    fehler = [];
  await send("Emulation.setDeviceMetricsOverride", {
    width: w,
    height: w < 600 ? 844 : 1000,
    deviceScaleFactor: 1,
    mobile: w < 600,
  });
  for (const [d, r, mehr = [], uhr = TAG] of REITER) {
    if (NUR && !NUR.split(",").includes(r)) continue;
    await send("Page.navigate", { url: `${BASIS}/byd?l=${encodeURIComponent(l)}&uhr=${uhr}` });
    const name = `${d === "byd-akku" ? "neu" : "neo3"}-${r}${uhr === NACHT ? "-nacht" : ""}`;
    if (!(await bis("window.__bereit"))) {
      fehler.push(`${name}: Seite lädt nicht: ${await ev("(window.__fehler || []).join(' | ')").catch(() => "")}`);
      continue;
    }
    try {
      await ev(BAU(d, r));
    } catch (e) {
      fehler.push(`${name}: ${e.message.slice(0, 200)}`);
      continue;
    }
    await bis(KARTE + " ? 1 : 0");
    await ruhig();
    for (const [zustand, schritt] of [["", ""], ...mehr]) {
      const n = zustand ? `${name}-${zustand}` : name;
      if (schritt)
        try {
          await ev(`(async () => { const K = ${KARTE}; ${ZU} ${schritt}; })()`);
          await ruhig();
        } catch (e) {
          fehler.push(`${n}: ${e.message.split("\n")[0]}`);
          continue;
        }
      const m = await ev(`(() => { const K = ${KARTE}; return K ? { tag: K.localName, ...messen(K) } : null; })()`);
      if (!m || m.texte.length < 5) {
        fehler.push(`${n}: nichts gezeichnet`);
        continue;
      }
      out.set(n, m);
      const datei = (o, e) => {
        fs.mkdirSync(o, { recursive: true });
        return path.join(o, `${l}-${w}-${n}.${e}`);
      };
      if (HTML) fs.writeFileSync(datei(HTML, "txt"), await ev(`(() => { const K = ${KARTE}; return abzug(K); })()`));
      if (BILDER) {
        const h = Math.min(6000, Math.max(await ev("document.documentElement.scrollHeight"), 844)),
          b = await send("Page.captureScreenshot", {
            format: "png",
            captureBeyondViewport: true,
            clip: { x: 0, y: 0, width: w, height: h, scale: 1 },
          });
        if (b.result) fs.writeFileSync(datei(BILDER, "png"), Buffer.from(b.result.data, "base64"));
      }
    }
    const f = (await ev("window.__fehler")).filter((x) => !/^ResizeObserver loop/.test(x));
    if (f.length) fehler.push(`${name}: ${f[0].slice(0, 200)}`);
  }
  return { out, fehler };
}

/* ---------- Lauf: Deutsch zum Vergleich, dann die gewählten Sprachen ---------- */
let schlecht = 0;
try {
  for (const w of BREITEN) {
    const grund = await zeichne("de", w),
      stelle = (f) => `${f[0].replace(/\d+ px/, "")}|${f[1]}`,
      mass = (f) => Number((/(\d+) px/.exec(f[0]) || [0, 0])[1]);
    for (const l of SPRACHEN) {
      const { out, fehler } = l === "de" ? grund : await zeichne(l, w);
      let neu = 0,
        gleich = 0,
        texte = 0;
      const L = [];
      for (const f of fehler) {
        L.push(`  FEHLER ${f}`);
        neu++;
      }
      for (const [n, m] of out) {
        const da = new Map(((grund.out.get(n) || {}).funde || []).map((f) => [stelle(f), mass(f)]));
        texte += m.texte.length;
        for (const f of m.funde) {
          const alt = da.has(stelle(f)) && mass(f) <= da.get(stelle(f)) + 3; // weiter hinaus als auf Deutsch ist neu
          if (alt) gleich++;
          else neu++;
          if (!alt || ALLE) L.push(`  ${n}: ${f[0]} · ${f[1]} · ${f[2].slice(0, 90)}${alt ? "  (auf Deutsch auch)" : ""}`);
        }
      }
      console.log(`${l}, ${w} px: ${out.size} Ansichten, ${texte} Texte, ${neu} neue Funde, ${gleich} wie auf Deutsch`);
      if (L.length) console.log(L.join("\n"));
      schlecht += neu;
    }
  }
} catch (e) {
  console.error(e);
  schlecht++;
}
await ende(schlecht ? 1 : 0);
