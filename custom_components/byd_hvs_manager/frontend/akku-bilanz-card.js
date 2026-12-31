/*
 * Akku-Bilanz für Home Assistant – was der Akku bringt, wie er altert und ob er zur Anlage passt.
 * Liest die Energie-Einstellungen von HA (Akku, Netz, Solar) und die Langzeitstatistik (Stundenwerte), dazu den
 * Ladestand und – falls vorhanden – die BMU-Zähler der Integration byd_hvs und das Tagesarchiv der Begleit-Integration
 * byd_hvs_logger (gemessene nutzbare Kapazität). Keine Abhängigkeiten, eine Datei.
 *
 * Drei Reiter:
 *   €          Bilanz je Monat und Jahr: Entladung × Bezugspreis (eingesparter Netzbezug) − Ladung aus PV × Einspeisetarif
 *              (entgangene Einspeisung) − Ladung aus dem Netz × Bezugspreis. Preise je Tag aus den Preis-Sensoren der
 *              Energie-Einstellungen (Attribut „tarife“ wie bei der PV-Statistik), sonst Festpreise. Bei mehreren
 *              Netz-Zählern (z. B. Hoch-/Niedertarif, EDF Tempo) oder einem Preis-Sensor ohne „tarife“ (z. B. Tibber,
 *              Nordpool) gilt der Bezugspreis je Stunde: aus der Kosten-Statistik, die HA im Energie-Dashboard je Netz-
 *              Zähler führt (Kosten ÷ kWh, also der damals gültige Preis), sonst aus den Stundenmitteln des Preis-Sensors
 *              oder dem heutigen Preis je Zähler (Idee und erster Code: tsrz, GitHub-Issue #1).
 *   Lebenslauf Zyklen, Wirkungsgrad, nutzbare Kapazität, SoH und Zwangsnachladungen je Monat; oben die Lebensdauerwerte
 *              (geladen, entladen, Vollzyklen, Wirkungsgrad) aus den Akku-Zählern der Energie-Einstellungen über die ganze
 *              Langzeitstatistik; die BMU-Zähler stehen dann darunter als Hinweis (Option totals).
 *   Passt?     Tage leer / voll / beides je Monat, Ø Tageshub, und eine Rechnung „wie wäre es mit einem kleineren oder
 *              größeren Akku gewesen“ aus den Stundenwerten des letzten Jahres.
 *
 * Kleinste Konfiguration (alles andere wird gesucht):
 *   type: custom:akku-bilanz-card
 *
 * Alle Optionen:
 *   title: Akku-Bilanz          # false = ohne Titel (z. B. im Fenster der Akku-Zellen-Karte)
 *   prefix: byd                 # Anfang der Entitäts-IDs von byd_hvs (Ladestand, SoH, BMU-Zähler, Typ, Module, Türme)
 *   soc: sensor.byd_state_of_charge        # Ladestand mit Langzeitstatistik (Standard sensor.<prefix>_state_of_charge)
 *   soh: sensor.byd_state_of_health        # Gesundheit (Standard sensor.<prefix>_state_of_health)
 *   charge_total / discharge_total         # BMU-Zähler (Standard sensor.<prefix>_charge_total / _discharge_total)
 *                               # ab 0.6.0 (B-119): ohne eigene Angabe (oder gleich der Vorgabe) sucht die Karte diese, Typ, Module
 *                               # und Türme wie Akku-Zellen auch unter anderer ID (Seriennummer im Namen, Endung _2, unique_id)
 *   totals: energy              # Lebensdauerwerte oben: energy = Akku-Zähler der Energie-Einstellungen (bzw. battery) seit
 *                               # Beginn der Statistik; bmu = BMU-Zähler wie bis 0.1.1 (die BMU misst bei kleiner Last zu
 *                               # wenig Strom). Ohne Akku-Zähler gelten die BMU-Zähler.
 *   capacity_kwh: 12.8          # Nennkapazität; ohne: Typ × Module × Türme (HVS 2,56 / HVM 2,76 kWh je Modul)
 *   reserve: 5                  # Mindest-Ladestand des Wechselrichters (%): Zwangsnachladung = Laden aus dem Netz von
 *                               # mehr als 1 Punkt darunter bis zu diesem Wert; „leer“ = Tagesminimum ≤ reserve + 0,5
 *   empty_soc: 5.5              # „leer“ ab diesem Tagesminimum (%)
 *   full_soc: 99.5              # „voll“ ab diesem Tagesmaximum (%)
 *   discharge_factor: 1         # Anteil der Akku-Entladung, der im Haus ankommt (DC-Zähler am Wechselrichter: ~0,94)
 *   price_import: 0.25          # Festpreise statt der Preis-Sensoren (€/kWh); price_import_entity / price_export_entity
 *   price_export: 0.08          # = andere Preis-Sensoren (mit Attribut „tarife“ oder nur dem aktuellen Preis; ein
 *                               # Bezugspreis-Sensor mit Langzeitstatistik gilt je Stunde)
 *   battery: { charge, discharge }   # Akku-Zähler statt der Energie-Einstellungen (Statistik-IDs, kWh oder Wh). Nötig, wenn dort mehrere
 *                               # Akkus stehen und nur einer zählen soll (sonst alle zusammen; Vollzyklen dann nur mit capacity_kwh
 *                               # = Größe aller zusammen). Nur einer der zwei angegeben: der andere kommt von demselben Akku
 *   archive: false              # gemessene Kapazität aus dem Tagesarchiv der Begleit-Integration nicht laden
 *   default_tab: euro           # euro | life | fit
 *   language: auto              # Sprache der Karte: auto (= HA) oder de, en, it, fr, es, pt, cs, pl, sl, hr, sk, nl
 */
const AB_VERSION = "0.6.8";
const AB_LOGGER = "byd_hvs_logger";
// ab B-072: Die Begleit-Integration heißt in 2.0 byd_hvs_manager (B-145; Vorabversionen bis b10: fronius_battery_manager) – gleiche Pfade unter /api/<Domain>/, gleiche
// translation_keys. Erkannt wird die geladene. Sind beide geladen (Umstieg ohne Neustart: 1.x-Eintrag deaktiviert, 2.0
// eingerichtet – Home Assistant führt 1.x bis zum Neustart weiter als geladen), gilt die mit Entitäten, sonst byd_hvs_logger.
const AB_LOGGERS = [AB_LOGGER, "byd_hvs_manager", "fronius_battery_manager"];
const abLgDom = (h) => {
  const c = h && h.config && h.config.components;
  if (!Array.isArray(c)) return null;
  const da = AB_LOGGERS.filter((d) => c.includes(d)), E = da.length > 1 && h.entities ? Object.values(h.entities) : [];
  return da.find((d) => E.some((e) => e.platform === d)) || da[0] || null;
};
const AB_KWH = { HVS: 2.56, HVM: 2.76, LVS: 4.0 }; // Modulkapazität je BYD-Typ
// B-119 (0.6.0): Sensoren von byd_hvs auch unter anderer Entitäts-ID finden – wie Akku-Zellen (B-111). Optionen → Ende der ID
const AB_ENT = { soc: "state_of_charge", soh: "state_of_health", charge_total: "charge_total", discharge_total: "discharge_total" };
const AB_ENT_KEY = Object.fromEntries(Object.entries(AB_ENT).map(([a, b]) => [b, a]));
// >>> byd-sensoren (Sensoren von byd_hvs finden, Quelle cards/byd-sensoren/byd-sensoren.js, eingesetzt von tools/byd_sensoren_sync.py – nicht hier ändern)
const AB_BYD = (() => {
  // Schlüssel = Ende der alten ID sensor.<prefix>_<k>, Wert = Kennung im unique_id (in allen byd_hvs-Fassungen gleich)
  const UID = { state_of_charge: "soc", state_of_health: "soh", power: "power", battery_voltage: "battery_voltage",
    output_voltage: "output_voltage", current: "current", min_temperature: "min_temperature", max_temperature: "max_temperature",
    battery_temperature: "battery_temperature", charge_total: "charge_total", discharge_total: "discharge_total", eta: "eta",
    error_string: "error_string", serial_number: "serial_number", bmu_firmware: "bmu_firmware", bms_firmware: "bms_firmware",
    param_t: "param_t", battery_type: "battery_type", inverter_type: "inverter_type", grid_type: "grid_type",
    battery_type_string: "battery_type_string", battery_type_from_serial: "battery_type_from_serial", modules: "modules",
    towers: "towers", modulecellcount: "module_cell_count" };
  // je Turm: tower_<t>_<k> → <Kennung>_<t>
  const TUID = { soc_diagnosis: "hvs_soc_diagnosis", state_of_health: "soh", battery_voltage: "battery_volt", output_voltage: "out_volt",
    current: "current", charge_total: "charge_total", discharge_total: "discharge_total", eta: "eta", state_string: "state_string",
    voltage_min_cell_no: "min_cell_voltage_cell", voltage_max_cell_no: "max_cell_voltage_cell" };
  // Entitäten-Registry (nur Einträge von byd_hvs: entity_id, unique_id, disabled_by) – wird nie angezeigt oder kopiert
  const G = globalThis.__haBydReg;
  const REG = G && G.v === 1 ? G : (globalThis.__haBydReg = { v: 1, list: null, at: 0, try: 0, busy: null, ent: null, fail: null, cb: new Set() });
  const st = (h, id) => (h && h.states && id ? h.states[id] : undefined);
  const ok = (h, id) => { const s = st(h, id); return !!s && !["unknown", "unavailable", ""].includes(s.state); };
  // erster Modul-Sensor: eigene Angabe (towers/modules der Akku-Zellen-Karte), sonst sensor.<prefix>_tower_1_module_1
  const first = (c) => (Array.isArray(c.towers) && c.towers[0] && Array.isArray(c.towers[0].modules) && c.towers[0].modules[0])
    || (Array.isArray(c.modules) && c.modules[0]) || `sensor.${c.prefix || "byd"}_tower_1_module_1`;
  // byd_hvs liefert Module (sonst ist ein fehlender Kennwert kein eigener Fehler: Start von HA, Akku nicht erreichbar)
  const live = (h, c) => { const s = st(h, first(c)); return !!s && !["unknown", "unavailable"].includes(s.state); };
  // Gerät der Modul-Sensoren (bei zwei Akkus mit byd_hvs zuerst dessen Sensoren)
  const dev = (h, c) => { const e = h && h.entities && h.entities[first(c)]; return e ? e.device_id : null; };
  // Registry laden (höchstens jede Minute versucht; force: Fenster „Paket“). Die ganze Registry ist groß (mehrere MB): neu nur,
  // wenn sich die Entitätenliste von HA geändert hat – nicht nach der Uhr; nach einem Fehler erst bei geänderter Liste oder mit force
  const reg = (o, force) => {
    const h = o.h, now = Date.now(), ent = h && h.entities;
    if (REG.list && (REG.ent === ent || now - REG.at < 60e3)) return REG.list;
    if (!REG.busy && h && h.callWS && (force || (now - REG.try > 60e3 && REG.fail !== ent)) && live(h, o.c)) {
      REG.try = now;
      REG.busy = h.callWS({ type: "config/entity_registry/list" })
        .then((l) => {
          REG.list = (Array.isArray(l) ? l : []).filter((e) => e && e.platform === "byd_hvs")
            .map((e) => ({ entity_id: e.entity_id, unique_id: e.unique_id, disabled_by: e.disabled_by || null }));
          REG.at = Date.now(); REG.ent = ent; REG.fail = null;
        })
        .catch((e) => { REG.fail = ent; console.warn(`[${o.tag || "byd"}] Entitäten-Registry`, e); })
        .finally(() => {
          REG.busy = null;
          const f = [...REG.cb];
          REG.cb.clear();
          for (const x of f) { try { x(); } catch (e) { console.warn("[byd]", e); } }
        });
    }
    if (REG.busy && o.done) REG.cb.add(o.done); // jede Karte, die gefragt hat, zeichnet danach neu
    return REG.list;
  };
  const find = (o, k, def) => {
    const h = o.h, tw = /^tower_(\d+)_(.+)$/.exec(k);
    const uid = tw ? (TUID[tw[2]] ? `${TUID[tw[2]]}_${tw[1]}` : null) : UID[k] || null;
    const d = dev(h, o.c), cand = [];
    for (const e of h.entities ? Object.values(h.entities) : []) {
      if (!e || e.platform !== "byd_hvs" || typeof e.entity_id !== "string" || !e.entity_id.startsWith("sensor.")) continue;
      const x = e.entity_id.slice(7).replace(/_\d+$/, (m) => (/(^|_)tower_\d+$/.test(e.entity_id.slice(7, -m.length)) ? m : "")); // auch …_2
      if (x !== k && !x.endsWith(`_${k}`)) continue;
      if (!tw && /(^|_)tower_\d+_/.test(x)) continue; // Turm-Sensoren nicht für den ganzen Akku
      cand.push(e);
    }
    cand.sort((a, b) => (b.device_id === d) - (a.device_id === d));
    const good = cand.find((e) => ok(h, e.entity_id));
    if (good) return { id: good.entity_id, how: good.entity_id === def ? "ok" : "alt", def };
    const R = uid ? (o.load && o.load(k) ? reg(o) : REG.list) : null;
    if (R) {
      const re = new RegExp(`^byd_[A-Za-z0-9]*_${uid}$`), hits = R.filter((e) => re.test(e.unique_id || ""));
      const on = hits.find((e) => !e.disabled_by && ok(h, e.entity_id));
      if (on) return { id: on.entity_id, how: on.entity_id === def ? "ok" : "alt", def };
      if (hits.length && hits.every((e) => e.disabled_by || !st(h, e.entity_id))) {
        const off = hits.find((e) => e.disabled_by);
        if (off) return { id: def, how: "dis", def, dis: off.entity_id };
      }
    }
    return { id: def, how: st(h, def) ? "unav" : "miss", def };
  };
  const res = (o, k) => {
    const h = o.h, def = `sensor.${(o.c && o.c.prefix) || "byd"}_${k}`;
    if (o.u) return { id: o.u, how: ok(h, o.u) ? "user" : st(h, o.u) ? "unav" : "miss", def, user: true };
    if (!h || ok(h, def)) return { id: def, how: "ok", def };
    const C = o.cache, x = C && C.get(k);
    if (x && x.sig === h.entities && x.reg === REG.at && (x.how === "alt" ? ok(h, x.id) : Date.now() - x.at < 10000)) return x;
    const r = find(o, k, def);
    if (C) C.set(k, { ...r, sig: h.entities, reg: REG.at, at: Date.now() });
    return r;
  };
  // lädt die Registry gerade (für eine andere Karte)? Dann f danach aufrufen – für Karten, die selbst nicht gefragt haben
  const wait = (f) => { if (REG.busy && f) REG.cb.add(f); return !!REG.busy; };
  return { UID, TUID, REG, ok, live, reg, res, wait };
})();
// <<< byd-sensoren
const AB_TABS = [["euro", "tab.euro"], ["life", "tab.life"], ["fit", "tab.fit"]]; // Werte nicht übersetzen
const AB_RANGES = [12, 24, 0];          // Monate im Diagramm (0 = alle)
const AB_SIZES = [0, 0.5, 1, 1.5, 2];   // Faktoren der nutzbaren Kapazität für „Passt?“
const AB_COL = { save: "#14A38B", lost: "#E8A21A", grid: "#e53935", cyc: "#1e88e5", empty: "#e53935", full: "#43a047", both: "#8e24aa" };
const AB_MON_DE = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"];
const AB_H = 3600e3;
// I18N-START (von tools/i18n_merge.py erzeugt – Texte nur in akku-bilanz.i18n.json ändern)
const AB_I18N = {
  "de":{"title":"Akku-Bilanz","tab.euro":"Bilanz","tab.life":"Lebenslauf","tab.fit":"Passt der Akku?","msg.loading":"Statistik wird geladen …","msg.loading_part":"{what} wird geladen … ({i}/{n})","msg.what_energy":"Energie-Statistik","msg.what_soc":"Ladestand","msg.what_price":"Preis-Statistik","msg.error":"Daten konnten nicht geladen werden.","msg.no_battery":"Kein Akku in den Energie-Einstellungen (oder noch keine Statistik dazu).","msg.no_prefs":"Das Energie-Dashboard von Home Assistant ist noch leer. Diese Karte liest daraus Akku, Netz und PV-Anlage.","msg.open_energy":"Energie-Einstellungen öffnen","msg.no_price":"Keine Strompreise: In den Energie-Einstellungen Preise für Bezug und Einspeisung eintragen oder price_import / price_export setzen.","msg.no_soc":"Keine Langzeitstatistik zum Ladestand gefunden (Option soc).","range.months":{"one":"{n} Monat","other":"{n} Monate"},"range.all":"Alle","per.months":"Monate","per.years":"Jahre","eur.tip":"{p}\ngespart {save}\nentgangene Einspeisung −{lost}\nNetzladung −{grid}\nBilanz {net}","eur.k_year":"Bilanz {y}","eur.k_total":"Bilanz gesamt","eur.since":"seit {d}","eur.k_save":"Netzbezug gespart","eur.k_grid":"Aus dem Netz geladen","eur.l_save":"gesparter Netzbezug (Entladung × Bezugspreis)","eur.l_lost":"entgangene Einspeisung (PV-Ladung × Einspeisetarif)","eur.l_grid":"Netzladung (× Bezugspreis)","eur.l_net":"Bilanz","eur.note":"Grundlage: Akku-, Netz- und Solar-Zähler der Energie-Einstellungen (Stundenwerte ab {d}) und der Preis je Tag. Eine Ladung zählt als Netzladung, wenn die PV sie in der Stunde nicht decken konnte.","eur.note_hourly":"Grundlage: Akku-, Netz- und Solar-Zähler der Energie-Einstellungen (Stundenwerte ab {d}), der Bezugspreis je Stunde und der Einspeisetarif je Tag. Eine Ladung zählt als Netzladung, wenn die PV sie in der Stunde nicht decken konnte.","eur.note_hours":"Grundlage: Akku-, Netz- und Solar-Zähler der Energie-Einstellungen (Stundenwerte ab {d}), die Preise je Stunde für Bezug und Einspeisung. Eine Ladung zählt als Netzladung, wenn die PV sie in der Stunde nicht decken konnte.","eur.note_cost":"Bezugspreis je Stunde aus den Kosten, die Home Assistant je Netz-Zähler aufzeichnet (ab {d}): Kosten ÷ kWh, also der damals gültige Preis.","eur.note_mean":"Wo Kosten fehlen, gilt der Stundenmittelwert des Preis-Sensors.","eur.note_now":"Wo Kosten fehlen, gilt der Preis, der heute beim jeweiligen Netz-Zähler eingetragen ist.","eur.note_exp":"Einspeisepreis je Stunde aus der Vergütung, die Home Assistant aufzeichnet: Vergütung ÷ kWh, also der damals gültige Preis. Wo sie fehlt, gilt der Stundenmittelwert des Preis-Sensors, sonst der Preis von heute.","eur.note_dc":"Die Akku-Zähler vieler Hybrid-Wechselrichter messen auf der Gleichstromseite; im Haus kommen davon ~94–96 % an. Mit discharge_factor: 0.95 rechnet die Karte das heraus.","eur.note_factor":"Gerechnet mit {f} % der Entladung (discharge_factor).","note.partial":"* Monat nicht vollständig in der Statistik.","col.year":"Jahr","col.month":"Monat","col.dis_kwh":"entladen kWh","col.save":"gespart","col.pv_kwh":"PV-Ladung kWh","col.lost":"entg. Einspeisung","col.grid_kwh":"Netzladung kWh","col.grid_eur":"Netzladung","col.net":"Bilanz","life.k_in":"Geladen","life.k_out":"Entladen","life.bmu":"laut BMU, seit Inbetriebnahme","life.k_cyc":"Vollzyklen","life.cyc_sub":"Entladung ÷ {k} kWh","life.cyc_sub_bmu":"nur der BYD, laut BMU ÷ {k} kWh","life.k_eta":"Wirkungsgrad","life.eta_sub":"laut BMU-Zählern","life.eta_sub_e":"laut Energie-Einstellungen","life.k_soh":"Gesundheit (SoH)","life.k_forced":"Zwangsnachladungen","life.forced_sub":"seit {d} · {k} kWh","life.tip":"{p}\n{c} Zyklen · Wirkungsgrad {eta}\nZwangsnachladungen: {zn}","life.chart":"Vollzyklen je Monat (Zahl darüber: Zwangsnachladungen)","life.l_cyc":"Vollzyklen","life.l_forced":"Zwangsnachladungen","col.cycles":"Zyklen","col.in_kwh":"geladen kWh","col.out_kwh":"entladen kWh","col.eta":"Wirkungsgrad","col.cap":"nutzbar kWh (entn. / gel.)","col.soh":"SoH","col.forced":"Zwangsnachl.","life.note_eta":"Wirkungsgrad je Monat: entladen ÷ geladen aus den Zählern der Energie-Einstellungen, bereinigt um die Änderung des Ladestands ({k} kWh je 100 %, aus der Statistik gelernt). Der Lebensdauer-Wert oben stammt aus den BMU-Zählern des Akkus (andere Messstelle) und kann davon abweichen.","life.note_eta_e":"Wirkungsgrad je Monat: entladen ÷ geladen aus den Zählern der Energie-Einstellungen, bereinigt um die Änderung des Ladestands ({k} kWh je 100 %, aus der Statistik gelernt). Die Werte oben kommen aus denselben Zählern, über die ganze Statistik.","life.note_forced":"Zwangsnachladung: Der Ladestand fiel mehr als einen Punkt unter die Reserve ({r} %), und der Wechselrichter lud aus dem Netz bis zur Reserve nach (geschätzt aus Stundenwerten; Option reserve).","life.note_bmu":"Geladen, entladen und Vollzyklen zählt die BMU des Akkus seit der Inbetriebnahme; die Monatswerte kommen aus den Zählern der Energie-Einstellungen.","life.note_bmu_e":"Die BMU des Akkus zählt seit der Inbetriebnahme {c} kWh geladen und {d} kWh entladen ({eta}). Sie misst bei kleiner Last zu wenig Strom; deshalb stehen oben die Zähler der Energie-Einstellungen (Option totals: bmu zeigt die BMU-Werte).","life.note_cap":"Nutzbar: gemessene Energie zwischen voll und leer laut Tagesarchiv der Begleit-Integration (Mittel der Messungen im Monat).","fit.k_empty":"Tage leer","fit.of_days":{"one":"von {n} Tag (12 Monate)","other":"von {n} Tagen (12 Monate)"},"fit.k_full":"Tage voll","fit.k_both":"Voll und leer","fit.both_sub":"am selben Tag – mehr Akku hätte geholfen","fit.k_hub":"Ø Tageshub","fit.hub_sub":"≈ {k} kWh je Tag","fit.tip":"{p}: {n} Tage\nleer {e} · voll {f} · beides {b}\nØ Tageshub {h} %","fit.l_empty":"leer (≤ {v} %)","fit.l_full":"voll (≥ {v} %)","fit.l_both":"Tage voll und leer","fit.s_none":"ohne Akku","fit.s_now":"wie jetzt","fit.s_pct":"{p} %","fit.v_ok":"Der Akku passt: Die zweite Hälfte der jetzigen Größe bringt {l} im Jahr, 50 % mehr brächten nur noch {g}.","fit.v_more":"50 % mehr Akku brächten noch {g} im Jahr – fast so viel wie die zweite Hälfte der jetzigen Größe ({l}). Mehr Kapazität würde hier noch spürbar helfen.","fit.sim_h":"Rechnung mit anderer Akkugröße (Stundenwerte der letzten {n} Tage, aufs Jahr gerechnet)","fit.c_size":"Größe","fit.c_cap":"nutzbar","fit.c_imp":"Netzbezug im Jahr","fit.c_dimp":"Unterschied","fit.c_deur":"Kosten im Jahr","fit.sim_note":"Vereinfacht: Der Akku lädt nur PV-Überschuss und deckt jeden Bedarf bis leer, Wirkungsgrad {eta} %, ohne Leistungsgrenze und ohne Netzladungen; jetzige nutzbare Größe {k} kWh (aus der Statistik). Die Unterschiede sagen mehr als die absoluten Werte.","fit.sim_none":"Für die Rechnung mit anderer Größe braucht es mindestens 60 Tage Stundenwerte von Akku, Netz und Solar.","col.days":"Tage","col.empty":"leer","col.full":"voll","col.both":"beides","col.hub":"Ø Tageshub","col.unused":"ungenutzt","fit.tab_h":"Je Monat","fit.note":"Leer/voll aus dem Tagesminimum bzw. -maximum des Ladestands (Statistik ab {d}). Tageshub = Maximum − Minimum eines Tages; ungenutzt = der Rest bis 100 %.","card.name":"Akku-Bilanz","card.desc":"Was der Akku bringt (€), sein Lebenslauf und ob er zur Anlage passt – aus der Energie-Statistik","life.eta_bad_sub":"Statistik prüfen","life.eta_young_sub":"noch zu wenig Daten","life.note_eta_bad":"Wirkungsgrad „–“: Mehr raus als rein: {o} kWh entladen, aber nur {c} kWh geladen (seit {d}) – so viel kann der Akku nicht abgeben, auch wenn er zu Beginn voll war. Meist fehlt ein Stück der Langzeitstatistik oder ein Zähler wurde gewechselt. Prüfen unter Einstellungen → Werkzeuge → Statistik (ältere Versionen: Entwicklerwerkzeuge → Statistik).","life.note_eta_young":"Wirkungsgrad „–“: {o} kWh entladen und {c} kWh geladen (seit {d}): Der Akku war beim Beginn der Statistik geladen. Der Wirkungsgrad sagt erst nach weiteren Ladungen etwas aus.","life.note_months":"Monate, in denen mehr herauskam als hinein – mehr, als ein voller Akku hergibt: {list}.","life.note_months_ok":"Dort stimmt die Langzeitstatistik nicht; der Wirkungsgrad ist darum unsicher – ohne diese Monate geschätzt {eta}. Prüfen unter Einstellungen → Werkzeuge → Statistik (ältere Versionen: Entwicklerwerkzeuge → Statistik).","byd.miss":"Kein Ladestand von byd_hvs.","byd.miss_dis":"Der Ladestand-Sensor ist in Home Assistant ausgeschaltet – bei byd_hvs unter Entitäten einschalten.","byd.miss_id":"Erwartet als {id}. Heißt er bei dir anders, in der Karte unter {opt} eintragen.","byd.miss_user":"{opt} {id} liefert keinen Wert – Schreibweise prüfen.","byd.link":"Fehlersuche","multi.sub":{"one":"{n} Akku zusammen","other":"{n} Akkus zusammen"},"multi.note":"In den Energie-Einstellungen stehen {n} Akkus, die Karte zählt sie zusammen. Der Ladestand kommt nur vom BYD.","multi.how":"Nur ein Akku: in der YAML der Karte battery: { charge: …, discharge: … } mit seinen zwei Energiezählern eintragen. Im Fenster der Akku-Zellen-Karte gilt deren Einstellung „Energiezähler dieses Akkus“.","multi.cyc":"Vollzyklen je Monat fehlen darum: Die Karte kennt nur die Größe des BYD. Nur ein Akku: in der YAML der Karte battery: { charge: …, discharge: … } mit seinen zwei Energiezählern eintragen. Im Fenster der Akku-Zellen-Karte gilt deren Einstellung „Energiezähler dieses Akkus“. Für alle zusammen: capacity_kwh mit der Größe aller Akkus."},
  "en":{"title":"Battery balance","tab.euro":"Balance","tab.life":"Lifetime","tab.fit":"Right size?","msg.loading":"Loading statistics…","msg.loading_part":"Loading {what}… ({i}/{n})","msg.what_energy":"energy statistics","msg.what_soc":"state of charge","msg.what_price":"electricity prices","msg.error":"Data could not be loaded.","msg.no_battery":"No battery in the energy settings (or no statistics for it yet).","msg.no_prefs":"The Energy dashboard of Home Assistant is still empty. This card reads battery, grid and PV system from it.","msg.open_energy":"Open energy settings","msg.no_price":"No electricity prices: enter prices for import and export in the energy settings or set price_import / price_export.","msg.no_soc":"No long-term statistics for the state of charge found (option soc).","range.months":{"one":"{n} month","other":"{n} months"},"range.all":"All","per.months":"Months","per.years":"Years","eur.tip":"{p}\nsaved {save}\nlost feed-in −{lost}\ngrid charging −{grid}\nbalance {net}","eur.k_year":"Balance {y}","eur.k_total":"Balance total","eur.since":"since {d}","eur.k_save":"Grid import saved","eur.k_grid":"Charged from the grid","eur.l_save":"grid import saved (discharge × import price)","eur.l_lost":"lost feed-in (PV charging × feed-in tariff)","eur.l_grid":"grid charging (× import price)","eur.l_net":"balance","eur.note":"Based on the battery, grid and solar meters of the energy settings (hourly values from {d}) and the price of each day. Charging counts as grid charging when PV could not cover it in that hour.","eur.note_hourly":"Based on the battery, grid and solar meters of the energy settings (hourly values from {d}), the import price of each hour and the feed-in tariff of each day. Charging counts as grid charging when PV could not cover it in that hour.","eur.note_hours":"Based on the battery, grid and solar meters of the energy settings (hourly values from {d}), the import and feed-in prices of each hour. Charging counts as grid charging when PV could not cover it in that hour.","eur.note_cost":"Import price of each hour from the costs Home Assistant records for each grid meter (from {d}): cost ÷ kWh, i.e. the price valid at that time.","eur.note_mean":"Where costs are missing, the hourly mean of the price sensor is used.","eur.note_now":"Where costs are missing, the price currently set for that grid meter is used.","eur.note_exp":"Feed-in price of each hour from the compensation Home Assistant records: compensation ÷ kWh, i.e. the price valid at that time. Where it is missing, the hourly mean of the price sensor is used, otherwise today's price.","eur.note_dc":"Many hybrid inverters measure the battery on the DC side; about 94–96 % of it reaches the house. With discharge_factor: 0.95 the card takes that into account.","eur.note_factor":"Calculated with {f} % of the discharge (discharge_factor).","note.partial":"* Month not complete in the statistics.","col.year":"Year","col.month":"Month","col.dis_kwh":"discharged kWh","col.save":"saved","col.pv_kwh":"PV charging kWh","col.lost":"lost feed-in","col.grid_kwh":"grid charging kWh","col.grid_eur":"grid charging","col.net":"balance","life.k_in":"Charged","life.k_out":"Discharged","life.bmu":"per BMU, since commissioning","life.k_cyc":"Full cycles","life.cyc_sub":"discharge ÷ {k} kWh","life.cyc_sub_bmu":"BYD only, per BMU ÷ {k} kWh","life.k_eta":"Efficiency","life.eta_sub":"per BMU counters","life.eta_sub_e":"per energy settings","life.k_soh":"Health (SoH)","life.k_forced":"Forced recharges","life.forced_sub":"since {d} · {k} kWh","life.tip":"{p}\n{c} cycles · efficiency {eta}\nforced recharges: {zn}","life.chart":"Full cycles per month (number above: forced recharges)","life.l_cyc":"full cycles","life.l_forced":"forced recharges","col.cycles":"cycles","col.in_kwh":"charged kWh","col.out_kwh":"discharged kWh","col.eta":"efficiency","col.cap":"usable kWh (out / in)","col.soh":"SoH","col.forced":"forced rech.","life.note_eta":"Efficiency per month: discharged ÷ charged from the meters of the energy settings, corrected for the change in state of charge ({k} kWh per 100 %, learned from the statistics). The lifetime value above comes from the battery's BMU counters (a different measuring point) and can differ.","life.note_eta_e":"Efficiency per month: discharged ÷ charged from the meters of the energy settings, corrected for the change in state of charge ({k} kWh per 100 %, learned from the statistics). The values above come from the same meters, over the whole statistics.","life.note_forced":"Forced recharge: the state of charge fell more than one point below the reserve ({r} %) and the inverter charged from the grid back up to the reserve (estimated from hourly values; option reserve).","life.note_bmu":"Charged, discharged and full cycles are counted by the battery's BMU since commissioning; the monthly values come from the meters of the energy settings.","life.note_bmu_e":"The battery's BMU has counted {c} kWh charged and {d} kWh discharged since commissioning ({eta}). It measures too little current at low load, so the meters of the energy settings are shown above (option totals: bmu shows the BMU values).","life.note_cap":"Usable: measured energy between full and empty from the daily archive of the companion integration (average of the measurements in the month).","fit.k_empty":"Days empty","fit.of_days":{"one":"of {n} day (12 months)","other":"of {n} days (12 months)"},"fit.k_full":"Days full","fit.k_both":"Full and empty","fit.both_sub":"on the same day – more battery would have helped","fit.k_hub":"Avg. daily swing","fit.hub_sub":"≈ {k} kWh per day","fit.tip":"{p}: {n} days\nempty {e} · full {f} · both {b}\navg. daily swing {h} %","fit.l_empty":"empty (≤ {v} %)","fit.l_full":"full (≥ {v} %)","fit.l_both":"days full and empty","fit.s_none":"no battery","fit.s_now":"as now","fit.s_pct":"{p} %","fit.v_ok":"The battery fits: the second half of its current size brings {l} a year, 50 % more would only add {g}.","fit.v_more":"50 % more battery would still bring {g} a year – almost as much as the second half of the current size ({l}). More capacity would still help noticeably here.","fit.sim_h":"Calculation with a different battery size (hourly values of the last {n} days, scaled to a year)","fit.c_size":"Size","fit.c_cap":"usable","fit.c_imp":"grid import per year","fit.c_dimp":"difference","fit.c_deur":"cost per year","fit.sim_note":"Simplified: the battery only charges PV surplus and covers any demand until empty, efficiency {eta} %, no power limit and no grid charging; current usable size {k} kWh (from the statistics). The differences say more than the absolute values.","fit.sim_none":"The calculation with a different size needs at least 60 days of hourly values for battery, grid and solar.","col.days":"days","col.empty":"empty","col.full":"full","col.both":"both","col.hub":"avg. daily swing","col.unused":"unused","fit.tab_h":"Per month","fit.note":"Empty/full from the daily minimum or maximum of the state of charge (statistics from {d}). Daily swing = maximum − minimum of a day; unused = the rest up to 100 %.","card.name":"Battery balance","card.desc":"What the battery earns (€), its life story and whether it suits the system – from the energy statistics","life.eta_bad_sub":"check statistics","life.eta_young_sub":"not enough data yet","life.note_eta_bad":"Efficiency “–”: More out than in: {o} kWh discharged but only {c} kWh charged (since {d}) – the battery cannot deliver that much, even if it was full at the start. Usually a piece of the long-term statistics is missing or a meter was replaced. Check under Settings → Tools → Statistics (older versions: Developer tools → Statistics).","life.note_eta_young":"Efficiency “–”: {o} kWh discharged and {c} kWh charged (since {d}): the battery was charged when the statistics started. The efficiency only means something after more charging.","life.note_months":"Months in which more came out than went in – more than a full battery can give: {list}.","life.note_months_ok":"The long-term statistics are wrong there, so the efficiency is uncertain – without these months an estimated {eta}. Check under Settings → Tools → Statistics (older versions: Developer tools → Statistics).","byd.miss":"No state of charge from byd_hvs.","byd.miss_dis":"The state of charge sensor is disabled in Home Assistant – enable it under byd_hvs → Entities.","byd.miss_id":"Expected as {id}. If it is named differently on your system, set {opt} in the card.","byd.miss_user":"{opt} {id} returns no value – check the spelling.","byd.link":"Troubleshooting","multi.sub":{"one":"{n} battery combined","other":"{n} batteries combined"},"multi.note":"There are {n} batteries in the energy settings, and the card adds them up. The SOC comes from the BYD only.","multi.how":"For one battery only: enter battery: { charge: …, discharge: … } with its two energy meters in the card's YAML. In the window of the battery cells card, that card's setting “Energy meters of this battery” applies.","multi.cyc":"That is why full cycles per month are missing: the card only knows the size of the BYD. For one battery only: enter battery: { charge: …, discharge: … } with its two energy meters in the card's YAML. In the window of the battery cells card, that card's setting “Energy meters of this battery” applies. For all of them together: capacity_kwh with the size of all batteries."},
  "it":{"title":"Bilancio batteria","tab.euro":"Bilancio","tab.life":"Storia","tab.fit":"Dimensione giusta?","msg.loading":"Caricamento statistiche…","msg.loading_part":"Caricamento {what}… ({i}/{n})","msg.what_energy":"statistiche energia","msg.what_soc":"stato di carica","msg.what_price":"prezzi dell'energia","msg.error":"Impossibile caricare i dati.","msg.no_battery":"Nessuna batteria nelle impostazioni energia (o ancora nessuna statistica).","msg.no_prefs":"La dashboard Energia di Home Assistant è ancora vuota. Questa scheda ne ricava batteria, rete e impianto fotovoltaico.","msg.open_energy":"Apri le impostazioni energia","msg.no_price":"Nessun prezzo dell'energia: inserisci i prezzi di prelievo e immissione nelle impostazioni energia oppure imposta price_import / price_export.","msg.no_soc":"Nessuna statistica a lungo termine dello stato di carica (opzione soc).","range.months":{"one":"{n} mese","other":"{n} mesi"},"range.all":"Tutti","per.months":"Mesi","per.years":"Anni","eur.tip":"{p}\nrisparmiato {save}\nimmissione persa −{lost}\ncarica da rete −{grid}\nbilancio {net}","eur.k_year":"Bilancio {y}","eur.k_total":"Bilancio totale","eur.since":"dal {d}","eur.k_save":"Prelievo risparmiato","eur.k_grid":"Caricato dalla rete","eur.l_save":"prelievo risparmiato (scarica × prezzo prelievo)","eur.l_lost":"immissione persa (carica FV × tariffa immissione)","eur.l_grid":"carica da rete (× prezzo prelievo)","eur.l_net":"bilancio","eur.note":"Basato sui contatori di batteria, rete e solare delle impostazioni energia (valori orari dal {d}) e sul prezzo di ogni giorno. Una carica conta come carica da rete se il FV non riusciva a coprirla in quell'ora.","eur.note_hourly":"Basato sui contatori di batteria, rete e solare delle impostazioni energia (valori orari dal {d}), sul prezzo di prelievo di ogni ora e sulla tariffa di immissione di ogni giorno. Una carica conta come carica da rete se il FV non riusciva a coprirla in quell'ora.","eur.note_hours":"Basato sui contatori di batteria, rete e solare delle impostazioni energia (valori orari dal {d}), sui prezzi di prelievo e di immissione di ogni ora. Una carica conta come carica da rete se il FV non riusciva a coprirla in quell'ora.","eur.note_cost":"Prezzo di prelievo di ogni ora dai costi che Home Assistant registra per ogni contatore di rete (dal {d}): costo ÷ kWh, cioè il prezzo valido allora.","eur.note_mean":"Dove mancano i costi, vale la media oraria del sensore di prezzo.","eur.note_now":"Dove mancano i costi, vale il prezzo impostato oggi per quel contatore di rete.","eur.note_exp":"Prezzo di immissione di ogni ora dal compenso che Home Assistant registra: compenso ÷ kWh, cioè il prezzo valido allora. Dove manca, vale la media oraria del sensore di prezzo, altrimenti il prezzo di oggi.","eur.note_dc":"Molti inverter ibridi misurano la batteria lato corrente continua; in casa ne arriva circa il 94–96 %. Con discharge_factor: 0.95 la scheda ne tiene conto.","eur.note_factor":"Calcolato con il {f} % della scarica (discharge_factor).","note.partial":"* Mese non completo nelle statistiche.","col.year":"Anno","col.month":"Mese","col.dis_kwh":"scaricati kWh","col.save":"risparmiato","col.pv_kwh":"carica FV kWh","col.lost":"immissione persa","col.grid_kwh":"carica rete kWh","col.grid_eur":"carica rete","col.net":"bilancio","life.k_in":"Caricati","life.k_out":"Scaricati","life.bmu":"secondo il BMU, dalla messa in servizio","life.k_cyc":"Cicli completi","life.cyc_sub":"scarica ÷ {k} kWh","life.cyc_sub_bmu":"solo la BYD, secondo BMU ÷ {k} kWh","life.k_eta":"Rendimento","life.eta_sub":"secondo i contatori BMU","life.eta_sub_e":"secondo le impostazioni energia","life.k_soh":"Salute (SoH)","life.k_forced":"Ricariche forzate","life.forced_sub":"dal {d} · {k} kWh","life.tip":"{p}\n{c} cicli · rendimento {eta}\nricariche forzate: {zn}","life.chart":"Cicli completi al mese (numero sopra: ricariche forzate)","life.l_cyc":"cicli completi","life.l_forced":"ricariche forzate","col.cycles":"cicli","col.in_kwh":"caricati kWh","col.out_kwh":"scaricati kWh","col.eta":"rendimento","col.cap":"utilizzabili kWh (scar. / car.)","col.soh":"SoH","col.forced":"ric. forzate","life.note_eta":"Rendimento al mese: scaricati ÷ caricati dai contatori delle impostazioni energia, corretto per la variazione dello stato di carica ({k} kWh per 100 %, appreso dalle statistiche). Il valore a vita in alto viene dai contatori BMU della batteria (altro punto di misura) e può differire.","life.note_eta_e":"Rendimento al mese: scaricati ÷ caricati dai contatori delle impostazioni energia, corretto per la variazione dello stato di carica ({k} kWh per 100 %, appreso dalle statistiche). I valori in alto vengono dagli stessi contatori, su tutte le statistiche.","life.note_forced":"Ricarica forzata: lo stato di carica è sceso di oltre un punto sotto la riserva ({r} %) e l'inverter ha ricaricato dalla rete fino alla riserva (stimato dai valori orari; opzione reserve).","life.note_bmu":"Caricati, scaricati e cicli completi li conta il BMU della batteria dalla messa in servizio; i valori mensili vengono dai contatori delle impostazioni energia.","life.note_bmu_e":"Il BMU della batteria conta dalla messa in servizio {c} kWh caricati e {d} kWh scaricati ({eta}). A basso carico misura troppo poca corrente, perciò in alto ci sono i contatori delle impostazioni energia (l'opzione totals: bmu mostra i valori del BMU).","life.note_cap":"Utilizzabili: energia misurata tra pieno e vuoto secondo l'archivio giornaliero dell'integrazione di supporto (media delle misure del mese).","fit.k_empty":"Giorni vuota","fit.of_days":{"one":"su {n} giorno (12 mesi)","other":"su {n} giorni (12 mesi)"},"fit.k_full":"Giorni piena","fit.k_both":"Piena e vuota","fit.both_sub":"nello stesso giorno – più batteria avrebbe aiutato","fit.k_hub":"Escursione media","fit.hub_sub":"≈ {k} kWh al giorno","fit.tip":"{p}: {n} giorni\nvuota {e} · piena {f} · entrambi {b}\nescursione media {h} %","fit.l_empty":"vuota (≤ {v} %)","fit.l_full":"piena (≥ {v} %)","fit.l_both":"giorni piena e vuota","fit.s_none":"senza batteria","fit.s_now":"come ora","fit.s_pct":"{p} %","fit.v_ok":"La batteria è adatta: la seconda metà della dimensione attuale porta {l} all'anno, un 50 % in più porterebbe solo {g}.","fit.v_more":"Il 50 % di batteria in più porterebbe ancora {g} all'anno – quasi quanto la seconda metà della dimensione attuale ({l}). Più capacità aiuterebbe ancora in modo evidente.","fit.sim_h":"Calcolo con un'altra dimensione della batteria (valori orari degli ultimi {n} giorni, riportati a un anno)","fit.c_size":"Dimensione","fit.c_cap":"utilizzabile","fit.c_imp":"prelievo all'anno","fit.c_dimp":"differenza","fit.c_deur":"costi all'anno","fit.sim_note":"Semplificato: la batteria carica solo il surplus FV e copre ogni fabbisogno fino a vuota, rendimento {eta} %, senza limite di potenza e senza carica da rete; dimensione utilizzabile attuale {k} kWh (dalle statistiche). Le differenze dicono più dei valori assoluti.","fit.sim_none":"Il calcolo con un'altra dimensione richiede almeno 60 giorni di valori orari di batteria, rete e solare.","col.days":"giorni","col.empty":"vuota","col.full":"piena","col.both":"entrambi","col.hub":"escursione media","col.unused":"inutilizzata","fit.tab_h":"Per mese","fit.note":"Vuota/piena dal minimo o massimo giornaliero dello stato di carica (statistiche dal {d}). Escursione = massimo − minimo di un giorno; inutilizzata = il resto fino al 100 %.","card.name":"Bilancio batteria","card.desc":"Quanto rende la batteria (€), la sua storia e se è adatta all'impianto – dalle statistiche energetiche","life.eta_bad_sub":"controlla le statistiche","life.eta_young_sub":"ancora pochi dati","life.note_eta_bad":"Rendimento «–»: Più energia in uscita che in entrata: {o} kWh scaricati ma solo {c} kWh caricati (dal {d}) – la batteria non può erogare così tanto, nemmeno se all'inizio era piena. Di solito manca una parte delle statistiche a lungo termine oppure è stato sostituito un contatore. Verifica in Impostazioni → Strumenti → Statistiche (versioni precedenti: Strumenti per sviluppatori → Statistiche).","life.note_eta_young":"Rendimento «–»: {o} kWh scaricati e {c} kWh caricati (dal {d}): all'inizio delle statistiche la batteria era carica. Il rendimento diventa significativo solo dopo altre ricariche.","life.note_months":"Mesi in cui è uscita più energia di quanta ne sia entrata – più di quanto possa dare una batteria piena: {list}.","life.note_months_ok":"Lì le statistiche a lungo termine non sono corrette, quindi il rendimento è incerto – senza questi mesi circa {eta}. Verifica in Impostazioni → Strumenti → Statistiche (versioni precedenti: Strumenti per sviluppatori → Statistiche).","byd.miss":"Nessuno stato di carica da byd_hvs.","byd.miss_dis":"Il sensore dello stato di carica è disattivato in Home Assistant – attivalo in byd_hvs → Entità.","byd.miss_id":"Previsto come {id}. Se da te ha un altro nome, imposta {opt} nella scheda.","byd.miss_user":"{opt} {id} non fornisce alcun valore – controlla l'ortografia.","byd.link":"Risoluzione dei problemi","multi.sub":{"one":"{n} batteria insieme","other":"{n} batterie insieme"},"multi.note":"Nelle impostazioni energia ci sono {n} batterie e la scheda le somma. Il SOC viene solo dalla BYD.","multi.how":"Solo una batteria: inserisci battery: { charge: …, discharge: … } con i suoi due contatori di energia nello YAML della scheda. Nella finestra della scheda Celle batteria vale la sua impostazione «Contatori di energia di questa batteria».","multi.cyc":"Per questo mancano i cicli completi al mese: la scheda conosce solo la capacità della BYD. Solo una batteria: inserisci battery: { charge: …, discharge: … } con i suoi due contatori di energia nello YAML della scheda. Nella finestra della scheda Celle batteria vale la sua impostazione «Contatori di energia di questa batteria». Per tutte insieme: capacity_kwh con la capacità di tutte le batterie."},
  "fr":{"title":"Bilan batterie","tab.euro":"Bilan","tab.life":"Historique","tab.fit":"Bonne taille ?","msg.loading":"Chargement des statistiques…","msg.loading_part":"Chargement : {what}… ({i}/{n})","msg.what_energy":"statistiques d'énergie","msg.what_soc":"état de charge","msg.what_price":"prix de l'électricité","msg.error":"Impossible de charger les données.","msg.no_battery":"Aucune batterie dans les réglages énergie (ou pas encore de statistiques).","msg.no_prefs":"Le tableau de bord Énergie de Home Assistant est encore vide. Cette carte y lit la batterie, le réseau et l'installation photovoltaïque.","msg.open_energy":"Ouvrir les réglages énergie","msg.no_price":"Aucun prix de l'électricité : saisissez les prix de soutirage et d'injection dans les réglages énergie ou définissez price_import / price_export.","msg.no_soc":"Aucune statistique à long terme de l'état de charge (option soc).","range.months":{"one":"{n} mois","other":"{n} mois"},"range.all":"Tout","per.months":"Mois","per.years":"Années","eur.tip":"{p}\néconomisé {save}\ninjection perdue −{lost}\ncharge réseau −{grid}\nbilan {net}","eur.k_year":"Bilan {y}","eur.k_total":"Bilan total","eur.since":"depuis {d}","eur.k_save":"Soutirage économisé","eur.k_grid":"Chargé depuis le réseau","eur.l_save":"soutirage économisé (décharge × prix d'achat)","eur.l_lost":"injection perdue (charge PV × tarif d'injection)","eur.l_grid":"charge réseau (× prix d'achat)","eur.l_net":"bilan","eur.note":"Basé sur les compteurs batterie, réseau et solaire des réglages énergie (valeurs horaires depuis {d}) et le prix de chaque jour. Une charge compte comme charge réseau si le PV ne pouvait pas la couvrir dans cette heure.","eur.note_hourly":"Basé sur les compteurs batterie, réseau et solaire des réglages énergie (valeurs horaires depuis {d}), le prix de soutirage de chaque heure et le tarif d'injection de chaque jour. Une charge compte comme charge réseau si le PV ne pouvait pas la couvrir dans cette heure.","eur.note_hours":"Basé sur les compteurs batterie, réseau et solaire des réglages énergie (valeurs horaires depuis {d}), les prix de soutirage et d'injection de chaque heure. Une charge compte comme charge réseau si le PV ne pouvait pas la couvrir dans cette heure.","eur.note_cost":"Prix de soutirage de chaque heure d'après les coûts que Home Assistant enregistre pour chaque compteur réseau (depuis {d}) : coût ÷ kWh, donc le prix en vigueur à ce moment-là.","eur.note_mean":"Là où les coûts manquent, la moyenne horaire du capteur de prix est utilisée.","eur.note_now":"Là où les coûts manquent, le prix actuellement saisi pour ce compteur réseau est utilisé.","eur.note_exp":"Prix d'injection de chaque heure d'après la compensation enregistrée par Home Assistant : compensation ÷ kWh, donc le prix valable à ce moment-là. Là où elle manque, la moyenne horaire du capteur de prix est utilisée, sinon le prix d'aujourd'hui.","eur.note_dc":"Beaucoup d'onduleurs hybrides mesurent la batterie côté courant continu ; environ 94–96 % arrivent dans la maison. Avec discharge_factor: 0.95 la carte en tient compte.","eur.note_factor":"Calculé avec {f} % de la décharge (discharge_factor).","note.partial":"* Mois incomplet dans les statistiques.","col.year":"Année","col.month":"Mois","col.dis_kwh":"déchargé kWh","col.save":"économisé","col.pv_kwh":"charge PV kWh","col.lost":"injection perdue","col.grid_kwh":"charge réseau kWh","col.grid_eur":"charge réseau","col.net":"bilan","life.k_in":"Chargé","life.k_out":"Déchargé","life.bmu":"selon le BMU, depuis la mise en service","life.k_cyc":"Cycles complets","life.cyc_sub":"décharge ÷ {k} kWh","life.cyc_sub_bmu":"BYD seule, selon BMU ÷ {k} kWh","life.k_eta":"Rendement","life.eta_sub":"selon les compteurs du BMU","life.eta_sub_e":"selon les réglages énergie","life.k_soh":"Santé (SoH)","life.k_forced":"Recharges forcées","life.forced_sub":"depuis {d} · {k} kWh","life.tip":"{p}\n{c} cycles · rendement {eta}\nrecharges forcées : {zn}","life.chart":"Cycles complets par mois (nombre au-dessus : recharges forcées)","life.l_cyc":"cycles complets","life.l_forced":"recharges forcées","col.cycles":"cycles","col.in_kwh":"chargé kWh","col.out_kwh":"déchargé kWh","col.eta":"rendement","col.cap":"utilisable kWh (déch. / ch.)","col.soh":"SoH","col.forced":"rech. forcées","life.note_eta":"Rendement par mois : déchargé ÷ chargé d'après les compteurs des réglages énergie, corrigé de la variation de l'état de charge ({k} kWh pour 100 %, appris des statistiques). La valeur à vie en haut vient des compteurs BMU de la batterie (autre point de mesure) et peut différer.","life.note_eta_e":"Rendement par mois : déchargé ÷ chargé d'après les compteurs des réglages énergie, corrigé de la variation de l'état de charge ({k} kWh pour 100 %, appris des statistiques). Les valeurs en haut viennent des mêmes compteurs, sur toutes les statistiques.","life.note_forced":"Recharge forcée : l'état de charge est tombé de plus d'un point sous la réserve ({r} %) et l'onduleur a rechargé depuis le réseau jusqu'à la réserve (estimé à partir des valeurs horaires ; option reserve).","life.note_bmu":"Chargé, déchargé et cycles complets sont comptés par le BMU de la batterie depuis la mise en service ; les valeurs mensuelles viennent des compteurs des réglages énergie.","life.note_bmu_e":"Le BMU de la batterie compte depuis la mise en service {c} kWh chargés et {d} kWh déchargés ({eta}). À faible charge, il mesure trop peu de courant ; c'est pourquoi les compteurs des réglages énergie figurent en haut (l'option totals: bmu affiche les valeurs du BMU).","life.note_cap":"Utilisable : énergie mesurée entre plein et vide selon l'archive journalière de l'intégration associée (moyenne des mesures du mois).","fit.k_empty":"Jours vide","fit.of_days":{"one":"sur {n} jour (12 mois)","other":"sur {n} jours (12 mois)"},"fit.k_full":"Jours pleine","fit.k_both":"Pleine et vide","fit.both_sub":"le même jour – plus de batterie aurait aidé","fit.k_hub":"Amplitude moy.","fit.hub_sub":"≈ {k} kWh par jour","fit.tip":"{p} : {n} jours\nvide {e} · pleine {f} · les deux {b}\namplitude moy. {h} %","fit.l_empty":"vide (≤ {v} %)","fit.l_full":"pleine (≥ {v} %)","fit.l_both":"jours pleine et vide","fit.s_none":"sans batterie","fit.s_now":"comme maintenant","fit.s_pct":"{p} %","fit.v_ok":"La batterie convient : la seconde moitié de sa taille actuelle apporte {l} par an, 50 % de plus n'ajouteraient que {g}.","fit.v_more":"50 % de batterie en plus apporteraient encore {g} par an – presque autant que la seconde moitié de la taille actuelle ({l}). Plus de capacité aiderait encore nettement.","fit.sim_h":"Calcul avec une autre taille de batterie (valeurs horaires des {n} derniers jours, ramenées à un an)","fit.c_size":"Taille","fit.c_cap":"utilisable","fit.c_imp":"soutirage par an","fit.c_dimp":"différence","fit.c_deur":"coût par an","fit.sim_note":"Simplifié : la batterie ne charge que le surplus PV et couvre tout besoin jusqu'à vide, rendement {eta} %, sans limite de puissance ni charge réseau ; taille utilisable actuelle {k} kWh (d'après les statistiques). Les différences en disent plus que les valeurs absolues.","fit.sim_none":"Le calcul avec une autre taille nécessite au moins 60 jours de valeurs horaires de batterie, réseau et solaire.","col.days":"jours","col.empty":"vide","col.full":"pleine","col.both":"les deux","col.hub":"amplitude moy.","col.unused":"inutilisé","fit.tab_h":"Par mois","fit.note":"Vide/pleine d'après le minimum ou maximum journalier de l'état de charge (statistiques depuis {d}). Amplitude = maximum − minimum d'un jour ; inutilisé = le reste jusqu'à 100 %.","card.name":"Bilan batterie","card.desc":"Ce que rapporte la batterie (€), son historique et si elle convient à l'installation – depuis les statistiques d'énergie","life.eta_bad_sub":"vérifier les statistiques","life.eta_young_sub":"pas encore assez de données","life.note_eta_bad":"Rendement « – » : Plus de sortie que d'entrée : {o} kWh déchargés mais seulement {c} kWh chargés (depuis {d}) – la batterie ne peut pas fournir autant, même si elle était pleine au départ. En général, il manque une partie des statistiques à long terme ou un compteur a été remplacé. Vérifier sous Paramètres → Outils → Statistiques (anciennes versions : Outils de développement → Statistiques).","life.note_eta_young":"Rendement « – » : {o} kWh déchargés et {c} kWh chargés (depuis {d}) : la batterie était chargée au début des statistiques. Le rendement ne devient parlant qu'après d'autres charges.","life.note_months":"Mois où il est sorti plus qu'entré – plus qu'une batterie pleine ne peut fournir : {list}.","life.note_months_ok":"Les statistiques à long terme y sont fausses, le rendement est donc incertain – sans ces mois, environ {eta}. Vérifier sous Paramètres → Outils → Statistiques (anciennes versions : Outils de développement → Statistiques).","byd.miss":"Aucun état de charge de byd_hvs.","byd.miss_dis":"Le capteur d'état de charge est désactivé dans Home Assistant – activez-le dans byd_hvs → Entités.","byd.miss_id":"Attendu sous {id}. S'il porte un autre nom chez vous, renseignez {opt} dans la carte.","byd.miss_user":"{opt} {id} ne fournit aucune valeur – vérifiez l'orthographe.","byd.link":"Dépannage","multi.sub":{"one":"{n} batterie ensemble","other":"{n} batteries ensemble"},"multi.note":"Les réglages énergie contiennent {n} batteries, la carte les additionne. Le SOC vient uniquement de la BYD.","multi.how":"Pour une seule batterie : saisir battery: { charge: …, discharge: … } avec ses deux compteurs d'énergie dans le YAML de la carte. Dans la fenêtre de la carte Cellules de batterie, son réglage « Compteurs d'énergie de cette batterie » s'applique.","multi.cyc":"C'est pourquoi les cycles complets par mois manquent : la carte ne connaît que la capacité de la BYD. Pour une seule batterie : saisir battery: { charge: …, discharge: … } avec ses deux compteurs d'énergie dans le YAML de la carte. Dans la fenêtre de la carte Cellules de batterie, son réglage « Compteurs d'énergie de cette batterie » s'applique. Pour toutes ensemble : capacity_kwh avec la capacité de toutes les batteries."},
  "es":{"title":"Balance de la batería","tab.euro":"Balance","tab.life":"Historial","tab.fit":"¿Tamaño adecuado?","msg.loading":"Cargando estadísticas…","msg.loading_part":"Cargando {what}… ({i}/{n})","msg.what_energy":"estadísticas de energía","msg.what_soc":"estado de carga","msg.what_price":"precios de la electricidad","msg.error":"No se han podido cargar los datos.","msg.no_battery":"No hay batería en los ajustes de energía (o todavía no hay estadísticas).","msg.no_prefs":"El panel de Energía de Home Assistant todavía está vacío. Esta tarjeta lee de él la batería, la red y la instalación fotovoltaica.","msg.open_energy":"Abrir los ajustes de energía","msg.no_price":"No hay precios de electricidad: introduce los precios de consumo y vertido en los ajustes de energía o define price_import / price_export.","msg.no_soc":"No se han encontrado estadísticas a largo plazo del estado de carga (opción soc).","range.months":{"one":"{n} mes","other":"{n} meses"},"range.all":"Todo","per.months":"Meses","per.years":"Años","eur.tip":"{p}\nahorrado {save}\nvertido perdido −{lost}\ncarga desde red −{grid}\nbalance {net}","eur.k_year":"Balance {y}","eur.k_total":"Balance total","eur.since":"desde {d}","eur.k_save":"Consumo de red ahorrado","eur.k_grid":"Cargado desde la red","eur.l_save":"consumo de red ahorrado (descarga × precio de compra)","eur.l_lost":"vertido perdido (carga FV × tarifa de vertido)","eur.l_grid":"carga desde red (× precio de compra)","eur.l_net":"balance","eur.note":"Basado en los contadores de batería, red y solar de los ajustes de energía (valores horarios desde {d}) y el precio de cada día. Una carga cuenta como carga desde red si la FV no podía cubrirla en esa hora.","eur.note_hourly":"Basado en los contadores de batería, red y solar de los ajustes de energía (valores horarios desde {d}), el precio de consumo de cada hora y la tarifa de vertido de cada día. Una carga cuenta como carga desde red si la FV no podía cubrirla en esa hora.","eur.note_hours":"Basado en los contadores de batería, red y solar de los ajustes de energía (valores horarios desde {d}), los precios de consumo y de vertido de cada hora. Una carga cuenta como carga desde red si la FV no podía cubrirla en esa hora.","eur.note_cost":"Precio de consumo de cada hora a partir de los costes que Home Assistant registra para cada contador de red (desde {d}): coste ÷ kWh, es decir, el precio vigente entonces.","eur.note_mean":"Donde faltan costes, se usa la media horaria del sensor de precio.","eur.note_now":"Donde faltan costes, se usa el precio configurado hoy para ese contador de red.","eur.note_exp":"Precio de vertido de cada hora a partir de la compensación que registra Home Assistant: compensación ÷ kWh, es decir, el precio vigente en ese momento. Donde falta, se usa la media horaria del sensor de precio; si no, el precio de hoy.","eur.note_dc":"Muchos inversores híbridos miden la batería en el lado de corriente continua; a la casa llega aprox. el 94–96 %. Con discharge_factor: 0.95 la tarjeta lo tiene en cuenta.","eur.note_factor":"Calculado con el {f} % de la descarga (discharge_factor).","note.partial":"* Mes incompleto en las estadísticas.","col.year":"Año","col.month":"Mes","col.dis_kwh":"descargado kWh","col.save":"ahorrado","col.pv_kwh":"carga FV kWh","col.lost":"vertido perdido","col.grid_kwh":"carga red kWh","col.grid_eur":"carga red","col.net":"balance","life.k_in":"Cargado","life.k_out":"Descargado","life.bmu":"según el BMU, desde la puesta en marcha","life.k_cyc":"Ciclos completos","life.cyc_sub":"descarga ÷ {k} kWh","life.cyc_sub_bmu":"solo la BYD, según BMU ÷ {k} kWh","life.k_eta":"Rendimiento","life.eta_sub":"según los contadores del BMU","life.eta_sub_e":"según los ajustes de energía","life.k_soh":"Salud (SoH)","life.k_forced":"Recargas forzadas","life.forced_sub":"desde {d} · {k} kWh","life.tip":"{p}\n{c} ciclos · rendimiento {eta}\nrecargas forzadas: {zn}","life.chart":"Ciclos completos por mes (número encima: recargas forzadas)","life.l_cyc":"ciclos completos","life.l_forced":"recargas forzadas","col.cycles":"ciclos","col.in_kwh":"cargado kWh","col.out_kwh":"descargado kWh","col.eta":"rendimiento","col.cap":"utilizable kWh (desc. / carg.)","col.soh":"SoH","col.forced":"recarg. forzadas","life.note_eta":"Rendimiento por mes: descargado ÷ cargado de los contadores de los ajustes de energía, corregido por el cambio del estado de carga ({k} kWh por 100 %, aprendido de las estadísticas). El valor de vida de arriba viene de los contadores BMU de la batería (otro punto de medida) y puede diferir.","life.note_eta_e":"Rendimiento por mes: descargado ÷ cargado de los contadores de los ajustes de energía, corregido por el cambio del estado de carga ({k} kWh por 100 %, aprendido de las estadísticas). Los valores de arriba vienen de los mismos contadores, sobre todas las estadísticas.","life.note_forced":"Recarga forzada: el estado de carga bajó más de un punto por debajo de la reserva ({r} %) y el inversor recargó desde la red hasta la reserva (estimado con valores horarios; opción reserve).","life.note_bmu":"Cargado, descargado y ciclos completos los cuenta el BMU de la batería desde la puesta en marcha; los valores mensuales vienen de los contadores de los ajustes de energía.","life.note_bmu_e":"El BMU de la batería cuenta desde la puesta en marcha {c} kWh cargados y {d} kWh descargados ({eta}). Con carga baja mide demasiado poca corriente; por eso arriba están los contadores de los ajustes de energía (la opción totals: bmu muestra los valores del BMU).","life.note_cap":"Utilizable: energía medida entre lleno y vacío según el archivo diario de la integración complementaria (media de las mediciones del mes).","fit.k_empty":"Días vacía","fit.of_days":{"one":"de {n} día (12 meses)","other":"de {n} días (12 meses)"},"fit.k_full":"Días llena","fit.k_both":"Llena y vacía","fit.both_sub":"el mismo día – más batería habría ayudado","fit.k_hub":"Recorrido medio","fit.hub_sub":"≈ {k} kWh por día","fit.tip":"{p}: {n} días\nvacía {e} · llena {f} · ambos {b}\nrecorrido medio {h} %","fit.l_empty":"vacía (≤ {v} %)","fit.l_full":"llena (≥ {v} %)","fit.l_both":"días llena y vacía","fit.s_none":"sin batería","fit.s_now":"como ahora","fit.s_pct":"{p} %","fit.v_ok":"La batería encaja: la segunda mitad de su tamaño actual aporta {l} al año, un 50 % más solo añadiría {g}.","fit.v_more":"Un 50 % más de batería aportaría aún {g} al año – casi tanto como la segunda mitad del tamaño actual ({l}). Más capacidad aún ayudaría notablemente.","fit.sim_h":"Cálculo con otro tamaño de batería (valores horarios de los últimos {n} días, llevados a un año)","fit.c_size":"Tamaño","fit.c_cap":"utilizable","fit.c_imp":"consumo de red al año","fit.c_dimp":"diferencia","fit.c_deur":"coste al año","fit.sim_note":"Simplificado: la batería solo carga el excedente FV y cubre toda demanda hasta vaciarse, rendimiento {eta} %, sin límite de potencia ni carga desde red; tamaño utilizable actual {k} kWh (de las estadísticas). Las diferencias dicen más que los valores absolutos.","fit.sim_none":"El cálculo con otro tamaño necesita al menos 60 días de valores horarios de batería, red y solar.","col.days":"días","col.empty":"vacía","col.full":"llena","col.both":"ambos","col.hub":"recorrido medio","col.unused":"sin usar","fit.tab_h":"Por mes","fit.note":"Vacía/llena según el mínimo o máximo diario del estado de carga (estadísticas desde {d}). Recorrido = máximo − mínimo de un día; sin usar = el resto hasta el 100 %.","card.name":"Balance de la batería","card.desc":"Lo que aporta la batería (€), su historial y si encaja con la instalación – a partir de las estadísticas de energía","life.eta_bad_sub":"revisar estadísticas","life.eta_young_sub":"aún pocos datos","life.note_eta_bad":"Rendimiento «–»: Más salida que entrada: {o} kWh descargados pero solo {c} kWh cargados (desde {d}) – la batería no puede entregar tanto, aunque estuviera llena al principio. Normalmente falta una parte de las estadísticas a largo plazo o se cambió un contador. Revisar en Configuración → Herramientas → Estadísticas (versiones anteriores: Herramientas para desarrolladores → Estadísticas).","life.note_eta_young":"Rendimiento «–»: {o} kWh descargados y {c} kWh cargados (desde {d}): la batería estaba cargada al empezar las estadísticas. El rendimiento solo es significativo tras más cargas.","life.note_months":"Meses en los que salió más de lo que entró – más de lo que puede dar una batería llena: {list}.","life.note_months_ok":"Ahí las estadísticas a largo plazo no son correctas, por eso el rendimiento es incierto – sin estos meses, aprox. {eta}. Revisar en Configuración → Herramientas → Estadísticas (versiones anteriores: Herramientas para desarrolladores → Estadísticas).","byd.miss":"Sin estado de carga de byd_hvs.","byd.miss_dis":"El sensor del estado de carga está desactivado en Home Assistant: actívalo en byd_hvs → Entidades.","byd.miss_id":"Se esperaba como {id}. Si en tu caso se llama distinto, indica {opt} en la tarjeta.","byd.miss_user":"{opt} {id} no da ningún valor – revisa cómo está escrito.","byd.link":"Solución de problemas","multi.sub":{"one":"{n} batería en conjunto","other":"{n} baterías en conjunto"},"multi.note":"En los ajustes de energía hay {n} baterías y la tarjeta las suma. El SOC procede solo de la BYD.","multi.how":"Solo una batería: introduce battery: { charge: …, discharge: … } con sus dos contadores de energía en el YAML de la tarjeta. En la ventana de la tarjeta Celdas de batería vale su ajuste «Contadores de energía de esta batería».","multi.cyc":"Por eso faltan los ciclos completos por mes: la tarjeta solo conoce el tamaño de la BYD. Solo una batería: introduce battery: { charge: …, discharge: … } con sus dos contadores de energía en el YAML de la tarjeta. En la ventana de la tarjeta Celdas de batería vale su ajuste «Contadores de energía de esta batería». Para todas juntas: capacity_kwh con el tamaño de todas las baterías."},
  "pt":{"title":"Balanço da bateria","tab.euro":"Balanço","tab.life":"Histórico","tab.fit":"Tamanho certo?","msg.loading":"A carregar estatísticas…","msg.loading_part":"A carregar {what}… ({i}/{n})","msg.what_energy":"estatísticas de energia","msg.what_soc":"estado de carga","msg.what_price":"preços da eletricidade","msg.error":"Não foi possível carregar os dados.","msg.no_battery":"Nenhuma bateria nas definições de energia (ou ainda sem estatísticas).","msg.no_prefs":"O painel Energia do Home Assistant ainda está vazio. Este cartão lê dele a bateria, a rede e a instalação fotovoltaica.","msg.open_energy":"Abrir as definições de energia","msg.no_price":"Sem preços de eletricidade: introduza os preços de consumo e injeção nas definições de energia ou defina price_import / price_export.","msg.no_soc":"Não foram encontradas estatísticas de longo prazo do estado de carga (opção soc).","range.months":{"one":"{n} mês","other":"{n} meses"},"range.all":"Tudo","per.months":"Meses","per.years":"Anos","eur.tip":"{p}\npoupado {save}\ninjeção perdida −{lost}\ncarga da rede −{grid}\nbalanço {net}","eur.k_year":"Balanço {y}","eur.k_total":"Balanço total","eur.since":"desde {d}","eur.k_save":"Consumo da rede poupado","eur.k_grid":"Carregado da rede","eur.l_save":"consumo da rede poupado (descarga × preço de compra)","eur.l_lost":"injeção perdida (carga FV × tarifa de injeção)","eur.l_grid":"carga da rede (× preço de compra)","eur.l_net":"balanço","eur.note":"Baseado nos contadores de bateria, rede e solar das definições de energia (valores horários desde {d}) e no preço de cada dia. Uma carga conta como carga da rede se o FV não a conseguia cobrir nessa hora.","eur.note_hourly":"Baseado nos contadores de bateria, rede e solar das definições de energia (valores horários desde {d}), no preço de consumo de cada hora e na tarifa de injeção de cada dia. Uma carga conta como carga da rede se o FV não a conseguia cobrir nessa hora.","eur.note_hours":"Baseado nos contadores de bateria, rede e solar das definições de energia (valores horários desde {d}), nos preços de consumo e de injeção de cada hora. Uma carga conta como carga da rede se o FV não a conseguia cobrir nessa hora.","eur.note_cost":"Preço de consumo de cada hora a partir dos custos que o Home Assistant regista para cada contador de rede (desde {d}): custo ÷ kWh, ou seja, o preço em vigor na altura.","eur.note_mean":"Onde faltam custos, usa-se a média horária do sensor de preço.","eur.note_now":"Onde faltam custos, usa-se o preço definido hoje para esse contador de rede.","eur.note_exp":"Preço de injeção de cada hora a partir da compensação que o Home Assistant regista: compensação ÷ kWh, ou seja, o preço válido nessa altura. Onde falta, usa-se a média horária do sensor de preço; caso contrário, o preço de hoje.","eur.note_dc":"Muitos inversores híbridos medem a bateria do lado de corrente contínua; à casa chegam cerca de 94–96 %. Com discharge_factor: 0.95 o cartão tem isso em conta.","eur.note_factor":"Calculado com {f} % da descarga (discharge_factor).","note.partial":"* Mês incompleto nas estatísticas.","col.year":"Ano","col.month":"Mês","col.dis_kwh":"descarregado kWh","col.save":"poupado","col.pv_kwh":"carga FV kWh","col.lost":"injeção perdida","col.grid_kwh":"carga rede kWh","col.grid_eur":"carga rede","col.net":"balanço","life.k_in":"Carregado","life.k_out":"Descarregado","life.bmu":"segundo o BMU, desde a instalação","life.k_cyc":"Ciclos completos","life.cyc_sub":"descarga ÷ {k} kWh","life.cyc_sub_bmu":"só a BYD, segundo a BMU ÷ {k} kWh","life.k_eta":"Rendimento","life.eta_sub":"segundo os contadores do BMU","life.eta_sub_e":"segundo as definições de energia","life.k_soh":"Saúde (SoH)","life.k_forced":"Recargas forçadas","life.forced_sub":"desde {d} · {k} kWh","life.tip":"{p}\n{c} ciclos · rendimento {eta}\nrecargas forçadas: {zn}","life.chart":"Ciclos completos por mês (número acima: recargas forçadas)","life.l_cyc":"ciclos completos","life.l_forced":"recargas forçadas","col.cycles":"ciclos","col.in_kwh":"carregado kWh","col.out_kwh":"descarregado kWh","col.eta":"rendimento","col.cap":"utilizável kWh (desc. / carr.)","col.soh":"SoH","col.forced":"recarg. forçadas","life.note_eta":"Rendimento por mês: descarregado ÷ carregado dos contadores das definições de energia, corrigido pela variação do estado de carga ({k} kWh por 100 %, aprendido das estatísticas). O valor de vida acima vem dos contadores BMU da bateria (outro ponto de medição) e pode diferir.","life.note_eta_e":"Rendimento por mês: descarregado ÷ carregado dos contadores das definições de energia, corrigido pela variação do estado de carga ({k} kWh por 100 %, aprendido das estatísticas). Os valores acima vêm dos mesmos contadores, sobre todas as estatísticas.","life.note_forced":"Recarga forçada: o estado de carga desceu mais de um ponto abaixo da reserva ({r} %) e o inversor recarregou da rede até à reserva (estimado a partir de valores horários; opção reserve).","life.note_bmu":"Carregado, descarregado e ciclos completos são contados pelo BMU da bateria desde a instalação; os valores mensais vêm dos contadores das definições de energia.","life.note_bmu_e":"O BMU da bateria conta desde a instalação {c} kWh carregados e {d} kWh descarregados ({eta}). Com carga baixa mede corrente de menos; por isso acima estão os contadores das definições de energia (a opção totals: bmu mostra os valores do BMU).","life.note_cap":"Utilizável: energia medida entre cheia e vazia segundo o arquivo diário da integração complementar (média das medições do mês).","fit.k_empty":"Dias vazia","fit.of_days":{"one":"de {n} dia (12 meses)","other":"de {n} dias (12 meses)"},"fit.k_full":"Dias cheia","fit.k_both":"Cheia e vazia","fit.both_sub":"no mesmo dia – mais bateria teria ajudado","fit.k_hub":"Amplitude média","fit.hub_sub":"≈ {k} kWh por dia","fit.tip":"{p}: {n} dias\nvazia {e} · cheia {f} · ambos {b}\namplitude média {h} %","fit.l_empty":"vazia (≤ {v} %)","fit.l_full":"cheia (≥ {v} %)","fit.l_both":"dias cheia e vazia","fit.s_none":"sem bateria","fit.s_now":"como agora","fit.s_pct":"{p} %","fit.v_ok":"A bateria é adequada: a segunda metade do tamanho atual traz {l} por ano, 50 % a mais só acrescentaria {g}.","fit.v_more":"50 % mais bateria ainda traria {g} por ano – quase tanto como a segunda metade do tamanho atual ({l}). Mais capacidade ainda ajudaria visivelmente.","fit.sim_h":"Cálculo com outro tamanho de bateria (valores horários dos últimos {n} dias, extrapolados para um ano)","fit.c_size":"Tamanho","fit.c_cap":"utilizável","fit.c_imp":"consumo da rede por ano","fit.c_dimp":"diferença","fit.c_deur":"custo por ano","fit.sim_note":"Simplificado: a bateria só carrega excedente FV e cobre toda a necessidade até vazia, rendimento {eta} %, sem limite de potência nem carga da rede; tamanho utilizável atual {k} kWh (das estatísticas). As diferenças dizem mais do que os valores absolutos.","fit.sim_none":"O cálculo com outro tamanho precisa de pelo menos 60 dias de valores horários de bateria, rede e solar.","col.days":"dias","col.empty":"vazia","col.full":"cheia","col.both":"ambos","col.hub":"amplitude média","col.unused":"não usado","fit.tab_h":"Por mês","fit.note":"Vazia/cheia a partir do mínimo ou máximo diário do estado de carga (estatísticas desde {d}). Amplitude = máximo − mínimo de um dia; não usado = o resto até 100 %.","card.name":"Balanço da bateria","card.desc":"O que a bateria rende (€), o seu historial e se se adequa à instalação – a partir das estatísticas de energia","life.eta_bad_sub":"verificar estatísticas","life.eta_young_sub":"ainda poucos dados","life.note_eta_bad":"Rendimento «–»: Mais saída do que entrada: {o} kWh descarregados mas apenas {c} kWh carregados (desde {d}) – a bateria não consegue fornecer tanto, mesmo que estivesse cheia no início. Normalmente falta uma parte das estatísticas de longo prazo ou um contador foi trocado. Verificar em Configuração → Ferramentas → Estatísticas (versões anteriores: Ferramentas de programação → Estatísticas).","life.note_eta_young":"Rendimento «–»: {o} kWh descarregados e {c} kWh carregados (desde {d}): a bateria estava carregada no início das estatísticas. O rendimento só é significativo após mais cargas.","life.note_months":"Meses em que saiu mais do que entrou – mais do que uma bateria cheia consegue dar: {list}.","life.note_months_ok":"Aí as estatísticas de longo prazo não estão certas, por isso o rendimento é incerto – sem estes meses, cerca de {eta}. Verificar em Configuração → Ferramentas → Estatísticas (versões anteriores: Ferramentas de programação → Estatísticas).","byd.miss":"Sem estado de carga do byd_hvs.","byd.miss_dis":"O sensor do estado de carga está desativado no Home Assistant – ative-o em byd_hvs → Entidades.","byd.miss_id":"Esperado como {id}. Se no seu caso tiver outro nome, defina {opt} no cartão.","byd.miss_user":"{opt} {id} não devolve nenhum valor – verifique a grafia.","byd.link":"Resolução de problemas","multi.sub":{"one":"{n} bateria em conjunto","other":"{n} baterias em conjunto"},"multi.note":"Nas definições de energia há {n} baterias e o cartão soma-as. O SOC vem apenas da BYD.","multi.how":"Só uma bateria: introduza battery: { charge: …, discharge: … } com os seus dois contadores de energia no YAML do cartão. Na janela do cartão Células da bateria vale a definição «Contadores de energia desta bateria» desse cartão.","multi.cyc":"Por isso faltam os ciclos completos por mês: o cartão só conhece o tamanho da BYD. Só uma bateria: introduza battery: { charge: …, discharge: … } com os seus dois contadores de energia no YAML do cartão. Na janela do cartão Células da bateria vale a definição «Contadores de energia desta bateria» desse cartão. Para todas em conjunto: capacity_kwh com o tamanho de todas as baterias."},
  "cs":{"title":"Bilance baterie","tab.euro":"Bilance","tab.life":"Životopis","tab.fit":"Správná velikost?","msg.loading":"Načítání statistik…","msg.loading_part":"Načítání: {what}… ({i}/{n})","msg.what_energy":"statistiky energie","msg.what_soc":"stav nabití","msg.what_price":"ceny elektřiny","msg.error":"Data se nepodařilo načíst.","msg.no_battery":"V nastavení energie není baterie (nebo k ní zatím nejsou statistiky).","msg.no_prefs":"Energetický panel Home Assistantu je zatím prázdný. Tato karta z něj čte baterii, síť a fotovoltaiku.","msg.open_energy":"Otevřít nastavení energie","msg.no_price":"Chybí ceny elektřiny: zadejte v nastavení energie ceny odběru a dodávky nebo nastavte price_import / price_export.","msg.no_soc":"Nenalezeny dlouhodobé statistiky stavu nabití (volba soc).","range.months":{"one":"{n} měsíc","few":"{n} měsíce","many":"{n} měsíců","other":"{n} měsíců"},"range.all":"Vše","per.months":"Měsíce","per.years":"Roky","eur.tip":"{p}\nušetřeno {save}\nušlá dodávka −{lost}\nnabíjení ze sítě −{grid}\nbilance {net}","eur.k_year":"Bilance {y}","eur.k_total":"Bilance celkem","eur.since":"od {d}","eur.k_save":"Ušetřený odběr","eur.k_grid":"Nabito ze sítě","eur.l_save":"ušetřený odběr (vybití × cena odběru)","eur.l_lost":"ušlá dodávka (nabití z FV × výkupní cena)","eur.l_grid":"nabíjení ze sítě (× cena odběru)","eur.l_net":"bilance","eur.note":"Podklad: měřiče baterie, sítě a FV z nastavení energie (hodinové hodnoty od {d}) a cena každého dne. Nabíjení se počítá jako ze sítě, pokud ho FV v dané hodině nemohla pokrýt.","eur.note_hourly":"Podklad: měřiče baterie, sítě a FV z nastavení energie (hodinové hodnoty od {d}), cena odběru v každé hodině a výkupní cena každého dne. Nabíjení se počítá jako ze sítě, pokud ho FV v dané hodině nemohla pokrýt.","eur.note_hours":"Podklad: měřiče baterie, sítě a FV z nastavení energie (hodinové hodnoty od {d}), cena odběru a výkupní cena v každé hodině. Nabíjení se počítá jako ze sítě, pokud ho FV v dané hodině nemohla pokrýt.","eur.note_cost":"Cena odběru v každé hodině z nákladů, které Home Assistant zaznamenává pro každý síťový měřič (od {d}): náklady ÷ kWh, tedy tehdy platná cena.","eur.note_mean":"Kde náklady chybí, platí hodinový průměr cenového senzoru.","eur.note_now":"Kde náklady chybí, platí cena, která je dnes zadaná u daného síťového měřiče.","eur.note_exp":"Výkupní cena v každé hodině z odměny, kterou Home Assistant zaznamenává: odměna ÷ kWh, tedy cena platná v té době. Kde chybí, platí hodinový průměr cenového senzoru, jinak dnešní cena.","eur.note_dc":"Mnoho hybridních střídačů měří baterii na stejnosměrné straně; do domu z toho dorazí asi 94–96 %. S discharge_factor: 0.95 to karta zohlední.","eur.note_factor":"Počítáno s {f} % vybití (discharge_factor).","note.partial":"* Měsíc není ve statistikách úplný.","col.year":"Rok","col.month":"Měsíc","col.dis_kwh":"vybito kWh","col.save":"ušetřeno","col.pv_kwh":"nabití FV kWh","col.lost":"ušlá dodávka","col.grid_kwh":"nabití ze sítě kWh","col.grid_eur":"nabití ze sítě","col.net":"bilance","life.k_in":"Nabito","life.k_out":"Vybito","life.bmu":"podle BMU, od uvedení do provozu","life.k_cyc":"Plné cykly","life.cyc_sub":"vybití ÷ {k} kWh","life.cyc_sub_bmu":"jen BYD, podle BMU ÷ {k} kWh","life.k_eta":"Účinnost","life.eta_sub":"podle čítačů BMU","life.eta_sub_e":"podle nastavení energie","life.k_soh":"Zdraví (SoH)","life.k_forced":"Nucená dobíjení","life.forced_sub":"od {d} · {k} kWh","life.tip":"{p}\n{c} cyklů · účinnost {eta}\nnucená dobíjení: {zn}","life.chart":"Plné cykly za měsíc (číslo nad sloupcem: nucená dobíjení)","life.l_cyc":"plné cykly","life.l_forced":"nucená dobíjení","col.cycles":"cykly","col.in_kwh":"nabito kWh","col.out_kwh":"vybito kWh","col.eta":"účinnost","col.cap":"využitelné kWh (vyb. / nab.)","col.soh":"SoH","col.forced":"nuc. dobíjení","life.note_eta":"Účinnost za měsíc: vybito ÷ nabito z měřičů v nastavení energie, opraveno o změnu stavu nabití ({k} kWh na 100 %, naučeno ze statistik). Celoživotní hodnota nahoře pochází z čítačů BMU baterie (jiné místo měření) a může se lišit.","life.note_eta_e":"Účinnost za měsíc: vybito ÷ nabito z měřičů v nastavení energie, opraveno o změnu stavu nabití ({k} kWh na 100 %, naučeno ze statistik). Hodnoty nahoře pocházejí ze stejných měřičů, za celou statistiku.","life.note_forced":"Nucené dobíjení: stav nabití klesl o více než jeden bod pod rezervu ({r} %) a střídač dobil ze sítě zpět na rezervu (odhad z hodinových hodnot; volba reserve).","life.note_bmu":"Nabito, vybito a plné cykly počítá BMU baterie od uvedení do provozu; měsíční hodnoty pocházejí z měřičů v nastavení energie.","life.note_bmu_e":"BMU baterie napočítalo od uvedení do provozu {c} kWh nabito a {d} kWh vybito ({eta}). Při malé zátěži měří příliš malý proud, proto jsou nahoře měřiče z nastavení energie (volba totals: bmu ukáže hodnoty BMU).","life.note_cap":"Využitelné: naměřená energie mezi plnou a prázdnou podle denního archivu doprovodné integrace (průměr měření v měsíci).","fit.k_empty":"Dny prázdná","fit.of_days":{"one":"z {n} dne (12 měsíců)","few":"z {n} dnů (12 měsíců)","many":"z {n} dnů (12 měsíců)","other":"z {n} dnů (12 měsíců)"},"fit.k_full":"Dny plná","fit.k_both":"Plná i prázdná","fit.both_sub":"tentýž den – větší baterie by pomohla","fit.k_hub":"Prům. denní zdvih","fit.hub_sub":"≈ {k} kWh za den","fit.tip":"{p}: {n} dnů\nprázdná {e} · plná {f} · obojí {b}\nprům. denní zdvih {h} %","fit.l_empty":"prázdná (≤ {v} %)","fit.l_full":"plná (≥ {v} %)","fit.l_both":"dny plná i prázdná","fit.s_none":"bez baterie","fit.s_now":"jako nyní","fit.s_pct":"{p} %","fit.v_ok":"Baterie odpovídá: druhá polovina současné velikosti přináší {l} ročně, o 50 % více by přidalo jen {g}.","fit.v_more":"O 50 % větší baterie by přinesla ještě {g} ročně – skoro tolik jako druhá polovina současné velikosti ({l}). Větší kapacita by zde ještě znatelně pomohla.","fit.sim_h":"Výpočet s jinou velikostí baterie (hodinové hodnoty posledních {n} dnů, přepočteno na rok)","fit.c_size":"Velikost","fit.c_cap":"využitelné","fit.c_imp":"odběr za rok","fit.c_dimp":"rozdíl","fit.c_deur":"náklady za rok","fit.sim_note":"Zjednodušeno: baterie nabíjí jen přebytek FV a pokryje každou potřebu až do vybití, účinnost {eta} %, bez omezení výkonu a bez nabíjení ze sítě; současná využitelná velikost {k} kWh (ze statistik). Rozdíly vypovídají víc než absolutní hodnoty.","fit.sim_none":"Výpočet s jinou velikostí potřebuje alespoň 60 dnů hodinových hodnot baterie, sítě a FV.","col.days":"dny","col.empty":"prázdná","col.full":"plná","col.both":"obojí","col.hub":"prům. denní zdvih","col.unused":"nevyužito","fit.tab_h":"Po měsících","fit.note":"Prázdná/plná podle denního minima či maxima stavu nabití (statistiky od {d}). Denní zdvih = maximum − minimum dne; nevyužito = zbytek do 100 %.","card.name":"Bilance baterie","card.desc":"Co baterie přináší (€), její životopis a zda se hodí k elektrárně – ze statistiky energie","life.eta_bad_sub":"zkontrolovat statistiky","life.eta_young_sub":"zatím málo dat","life.note_eta_bad":"Účinnost „–“: Víc ven než dovnitř: vybito {o} kWh, ale nabito jen {c} kWh (od {d}) – tolik baterie dodat nemůže, ani kdyby byla na začátku plná. Obvykle chybí část dlouhodobých statistik nebo byl vyměněn měřič. Zkontrolujte v Nastavení → Nástroje → Statistiky (starší verze: Nástroje pro vývojáře → Statistiky).","life.note_eta_young":"Účinnost „–“: Vybito {o} kWh a nabito {c} kWh (od {d}): baterie byla na začátku statistik nabitá. Účinnost bude vypovídající až po dalších nabíjeních.","life.note_months":"Měsíce, kdy víc vyšlo než vešlo – víc, než může dát plná baterie: {list}.","life.note_months_ok":"Dlouhodobé statistiky tam nesedí, účinnost je proto nejistá – bez těchto měsíců odhadem {eta}. Zkontrolujte v Nastavení → Nástroje → Statistiky (starší verze: Nástroje pro vývojáře → Statistiky).","byd.miss":"Žádný stav nabití z byd_hvs.","byd.miss_dis":"Senzor stavu nabití je v Home Assistantu vypnutý – zapněte ho u byd_hvs → Entity.","byd.miss_id":"Očekáváno jako {id}. Pokud se u vás jmenuje jinak, nastavte {opt} v kartě.","byd.miss_user":"{opt} {id} nevrací žádnou hodnotu – zkontrolujte zápis.","byd.link":"Řešení problémů","multi.sub":{"one":"{n} baterie dohromady","few":"{n} baterie dohromady","many":"{n} baterie dohromady","other":"{n} baterií dohromady"},"multi.note":"V nastavení energie jsou baterie: {n}. Karta je sčítá. SOC pochází jen z BYD.","multi.how":"Jen jedna baterie: do YAML karty zapiš battery: { charge: …, discharge: … } s jejími dvěma měřiči energie. V okně karty Články baterie platí její nastavení „Měřiče energie této baterie“.","multi.cyc":"Proto chybí plné cykly za měsíc: karta zná jen velikost BYD. Jen jedna baterie: do YAML karty zapiš battery: { charge: …, discharge: … } s jejími dvěma měřiči energie. V okně karty Články baterie platí její nastavení „Měřiče energie této baterie“. Pro všechny dohromady: capacity_kwh s velikostí všech baterií."},
  "pl":{"title":"Bilans baterii","tab.euro":"Bilans","tab.life":"Historia","tab.fit":"Dobry rozmiar?","msg.loading":"Wczytywanie statystyk…","msg.loading_part":"Wczytywanie: {what}… ({i}/{n})","msg.what_energy":"statystyki energii","msg.what_soc":"stan naładowania","msg.what_price":"ceny energii","msg.error":"Nie udało się wczytać danych.","msg.no_battery":"Brak baterii w ustawieniach energii (lub jeszcze brak statystyk).","msg.no_prefs":"Panel Energia w Home Assistant jest jeszcze pusty. Ta karta odczytuje z niego baterię, sieć i instalację fotowoltaiczną.","msg.open_energy":"Otwórz ustawienia energii","msg.no_price":"Brak cen energii: wpisz ceny poboru i oddawania w ustawieniach energii albo ustaw price_import / price_export.","msg.no_soc":"Nie znaleziono długoterminowych statystyk stanu naładowania (opcja soc).","range.months":{"one":"{n} miesiąc","few":"{n} miesiące","many":"{n} miesięcy","other":"{n} miesiąca"},"range.all":"Wszystko","per.months":"Miesiące","per.years":"Lata","eur.tip":"{p}\nzaoszczędzono {save}\nutracone oddawanie −{lost}\nładowanie z sieci −{grid}\nbilans {net}","eur.k_year":"Bilans {y}","eur.k_total":"Bilans łącznie","eur.since":"od {d}","eur.k_save":"Zaoszczędzony pobór","eur.k_grid":"Naładowano z sieci","eur.l_save":"zaoszczędzony pobór (rozładowanie × cena poboru)","eur.l_lost":"utracone oddawanie (ładowanie z PV × taryfa za oddawanie)","eur.l_grid":"ładowanie z sieci (× cena poboru)","eur.l_net":"bilans","eur.note":"Podstawa: liczniki baterii, sieci i PV z ustawień energii (wartości godzinowe od {d}) i cena każdego dnia. Ładowanie liczy się jako z sieci, gdy PV nie mogło go pokryć w danej godzinie.","eur.note_hourly":"Podstawa: liczniki baterii, sieci i PV z ustawień energii (wartości godzinowe od {d}), cena poboru w każdej godzinie i stawka za oddawanie każdego dnia. Ładowanie liczy się jako z sieci, gdy PV nie mogło go pokryć w danej godzinie.","eur.note_hours":"Podstawa: liczniki baterii, sieci i PV z ustawień energii (wartości godzinowe od {d}), ceny poboru i oddawania w każdej godzinie. Ładowanie liczy się jako z sieci, gdy PV nie mogło go pokryć w danej godzinie.","eur.note_cost":"Cena poboru w każdej godzinie z kosztów, które Home Assistant zapisuje dla każdego licznika sieci (od {d}): koszt ÷ kWh, czyli cena obowiązująca wtedy.","eur.note_mean":"Gdzie brakuje kosztów, obowiązuje średnia godzinowa czujnika ceny.","eur.note_now":"Gdzie brakuje kosztów, obowiązuje cena wpisana dziś dla danego licznika sieci.","eur.note_exp":"Cena za oddaną energię w każdej godzinie z wynagrodzenia zapisywanego przez Home Assistant: wynagrodzenie ÷ kWh, czyli cena obowiązująca w tamtym czasie. Gdzie go brakuje, obowiązuje średnia godzinowa czujnika ceny, a w przeciwnym razie cena dzisiejsza.","eur.note_dc":"Wiele falowników hybrydowych mierzy baterię po stronie prądu stałego; do domu dociera ok. 94–96 %. Z discharge_factor: 0.95 karta to uwzględnia.","eur.note_factor":"Liczone z {f} % rozładowania (discharge_factor).","note.partial":"* Miesiąc niepełny w statystykach.","col.year":"Rok","col.month":"Miesiąc","col.dis_kwh":"rozładowano kWh","col.save":"zaoszczędzono","col.pv_kwh":"ładowanie PV kWh","col.lost":"utracone oddawanie","col.grid_kwh":"ładowanie z sieci kWh","col.grid_eur":"ładowanie z sieci","col.net":"bilans","life.k_in":"Naładowano","life.k_out":"Rozładowano","life.bmu":"wg BMU, od uruchomienia","life.k_cyc":"Pełne cykle","life.cyc_sub":"rozładowanie ÷ {k} kWh","life.cyc_sub_bmu":"tylko BYD, według BMU ÷ {k} kWh","life.k_eta":"Sprawność","life.eta_sub":"wg liczników BMU","life.eta_sub_e":"wg ustawień energii","life.k_soh":"Kondycja (SoH)","life.k_forced":"Wymuszone doładowania","life.forced_sub":"od {d} · {k} kWh","life.tip":"{p}\n{c} cykli · sprawność {eta}\nwymuszone doładowania: {zn}","life.chart":"Pełne cykle na miesiąc (liczba nad słupkiem: wymuszone doładowania)","life.l_cyc":"pełne cykle","life.l_forced":"wymuszone doładowania","col.cycles":"cykle","col.in_kwh":"naładowano kWh","col.out_kwh":"rozładowano kWh","col.eta":"sprawność","col.cap":"użyteczne kWh (rozł. / nał.)","col.soh":"SoH","col.forced":"wym. doład.","life.note_eta":"Sprawność na miesiąc: rozładowano ÷ naładowano z liczników ustawień energii, skorygowane o zmianę stanu naładowania ({k} kWh na 100 %, wyuczone ze statystyk). Wartość z całego życia u góry pochodzi z liczników BMU baterii (inne miejsce pomiaru) i może się różnić.","life.note_eta_e":"Sprawność na miesiąc: rozładowano ÷ naładowano z liczników ustawień energii, skorygowane o zmianę stanu naładowania ({k} kWh na 100 %, wyuczone ze statystyk). Wartości u góry pochodzą z tych samych liczników, z całej statystyki.","life.note_forced":"Wymuszone doładowanie: stan naładowania spadł o więcej niż jeden punkt poniżej rezerwy ({r} %), a falownik doładował z sieci do rezerwy (szacowane z wartości godzinowych; opcja reserve).","life.note_bmu":"Naładowano, rozładowano i pełne cykle liczy BMU baterii od uruchomienia; wartości miesięczne pochodzą z liczników ustawień energii.","life.note_bmu_e":"BMU baterii naliczyło od uruchomienia {c} kWh naładowania i {d} kWh rozładowania ({eta}). Przy małym obciążeniu mierzy za mały prąd, dlatego u góry są liczniki z ustawień energii (opcja totals: bmu pokazuje wartości BMU).","life.note_cap":"Użyteczne: zmierzona energia między pełną a pustą wg dziennego archiwum integracji towarzyszącej (średnia pomiarów w miesiącu).","fit.k_empty":"Dni pusta","fit.of_days":{"one":"z {n} dnia (12 miesięcy)","few":"z {n} dni (12 miesięcy)","many":"z {n} dni (12 miesięcy)","other":"z {n} dni (12 miesięcy)"},"fit.k_full":"Dni pełna","fit.k_both":"Pełna i pusta","fit.both_sub":"tego samego dnia – większa bateria by pomogła","fit.k_hub":"Śr. dzienny zakres","fit.hub_sub":"≈ {k} kWh dziennie","fit.tip":"{p}: {n} dni\npusta {e} · pełna {f} · oba {b}\nśr. dzienny zakres {h} %","fit.l_empty":"pusta (≤ {v} %)","fit.l_full":"pełna (≥ {v} %)","fit.l_both":"dni pełna i pusta","fit.s_none":"bez baterii","fit.s_now":"jak teraz","fit.s_pct":"{p} %","fit.v_ok":"Bateria pasuje: druga połowa obecnej wielkości daje {l} rocznie, o 50 % więcej dałoby już tylko {g}.","fit.v_more":"O 50 % większa bateria dałaby jeszcze {g} rocznie – prawie tyle, co druga połowa obecnej wielkości ({l}). Większa pojemność wciąż wyraźnie by pomogła.","fit.sim_h":"Obliczenie z inną wielkością baterii (wartości godzinowe z ostatnich {n} dni, przeliczone na rok)","fit.c_size":"Wielkość","fit.c_cap":"użyteczne","fit.c_imp":"pobór rocznie","fit.c_dimp":"różnica","fit.c_deur":"koszt rocznie","fit.sim_note":"Uproszczone: bateria ładuje tylko nadwyżkę PV i pokrywa każde zapotrzebowanie do rozładowania, sprawność {eta} %, bez limitu mocy i bez ładowania z sieci; obecna użyteczna wielkość {k} kWh (ze statystyk). Różnice mówią więcej niż wartości bezwzględne.","fit.sim_none":"Obliczenie z inną wielkością wymaga co najmniej 60 dni wartości godzinowych baterii, sieci i PV.","col.days":"dni","col.empty":"pusta","col.full":"pełna","col.both":"oba","col.hub":"śr. dzienny zakres","col.unused":"niewykorzystane","fit.tab_h":"Według miesięcy","fit.note":"Pusta/pełna wg dziennego minimum lub maksimum stanu naładowania (statystyki od {d}). Dzienny zakres = maksimum − minimum dnia; niewykorzystane = reszta do 100 %.","card.name":"Bilans baterii","card.desc":"Ile daje bateria (€), jej historia i czy pasuje do instalacji – ze statystyk energii","life.eta_bad_sub":"sprawdź statystyki","life.eta_young_sub":"jeszcze za mało danych","life.note_eta_bad":"Sprawność „–”: Więcej wyszło niż weszło: rozładowano {o} kWh, a naładowano tylko {c} kWh (od {d}) – bateria nie może oddać tyle, nawet jeśli na początku była pełna. Zwykle brakuje części statystyk długoterminowych albo wymieniono licznik. Sprawdź w Ustawienia → Narzędzia → Statystyki (starsze wersje: Narzędzia deweloperskie → Statystyki).","life.note_eta_young":"Sprawność „–”: Rozładowano {o} kWh i naładowano {c} kWh (od {d}): na początku statystyk bateria była naładowana. Sprawność nabierze znaczenia dopiero po kolejnych ładowaniach.","life.note_months":"Miesiące, w których więcej wyszło niż weszło – więcej, niż może oddać pełna bateria: {list}.","life.note_months_ok":"Statystyki długoterminowe są tam błędne, dlatego sprawność jest niepewna – bez tych miesięcy szacunkowo {eta}. Sprawdź w Ustawienia → Narzędzia → Statystyki (starsze wersje: Narzędzia deweloperskie → Statystyki).","byd.miss":"Brak stanu naładowania z byd_hvs.","byd.miss_dis":"Czujnik stanu naładowania jest wyłączony w Home Assistant – włącz go w byd_hvs → Encje.","byd.miss_id":"Oczekiwano jako {id}. Jeśli u ciebie nazywa się inaczej, ustaw {opt} w karcie.","byd.miss_user":"{opt} {id} nie zwraca wartości – sprawdź pisownię.","byd.link":"Rozwiązywanie problemów","multi.sub":{"one":"{n} bateria razem","few":"{n} baterie razem","many":"{n} baterii razem","other":"{n} baterii razem"},"multi.note":"W ustawieniach energii są baterie: {n}. Karta je sumuje. SOC pochodzi tylko z BYD.","multi.how":"Tylko jedna bateria: wpisz w YAML karty battery: { charge: …, discharge: … } z jej dwoma licznikami energii. W oknie karty Ogniwa baterii obowiązuje jej ustawienie „Liczniki energii tej baterii”.","multi.cyc":"Dlatego brakuje pełnych cykli w miesiącu: karta zna tylko pojemność BYD. Tylko jedna bateria: wpisz w YAML karty battery: { charge: …, discharge: … } z jej dwoma licznikami energii. W oknie karty Ogniwa baterii obowiązuje jej ustawienie „Liczniki energii tej baterii”. Dla wszystkich razem: capacity_kwh z pojemnością wszystkich baterii."},
  "sl":{"title":"Bilanca baterije","tab.euro":"Bilanca","tab.life":"Življenjepis","tab.fit":"Prava velikost?","msg.loading":"Nalaganje statistike…","msg.loading_part":"Nalaganje: {what}… ({i}/{n})","msg.what_energy":"statistika energije","msg.what_soc":"stanje napolnjenosti","msg.what_price":"cene elektrike","msg.error":"Podatkov ni bilo mogoče naložiti.","msg.no_battery":"V nastavitvah energije ni baterije (ali zanjo še ni statistike).","msg.no_prefs":"Nadzorna plošča Energija v Home Assistantu je še prazna. Ta kartica iz nje bere baterijo, omrežje in sončno elektrarno.","msg.open_energy":"Odpri nastavitve energije","msg.no_price":"Ni cen elektrike: v nastavitvah energije vnesite ceni odjema in oddaje ali nastavite price_import / price_export.","msg.no_soc":"Ni dolgoročne statistike stanja napolnjenosti (možnost soc).","range.months":{"one":"{n} mesec","two":"{n} meseca","few":"{n} meseci","other":"{n} mesecev"},"range.all":"Vse","per.months":"Meseci","per.years":"Leta","eur.tip":"{p}\nprihranjeno {save}\nizgubljena oddaja −{lost}\npolnjenje iz omrežja −{grid}\nbilanca {net}","eur.k_year":"Bilanca {y}","eur.k_total":"Bilanca skupaj","eur.since":"od {d}","eur.k_save":"Prihranjen odjem","eur.k_grid":"Napolnjeno iz omrežja","eur.l_save":"prihranjen odjem (praznjenje × cena odjema)","eur.l_lost":"izgubljena oddaja (polnjenje iz FE × tarifa oddaje)","eur.l_grid":"polnjenje iz omrežja (× cena odjema)","eur.l_net":"bilanca","eur.note":"Osnova: števci baterije, omrežja in sončne elektrarne iz nastavitev energije (urne vrednosti od {d}) in cena vsakega dne. Polnjenje šteje kot iz omrežja, če ga FE v tisti uri ni mogla pokriti.","eur.note_hourly":"Osnova: števci baterije, omrežja in sončne elektrarne iz nastavitev energije (urne vrednosti od {d}), cena odjema v vsaki uri in odkupna cena vsakega dne. Polnjenje šteje kot iz omrežja, če ga FE v tisti uri ni mogla pokriti.","eur.note_hours":"Osnova: števci baterije, omrežja in sončne elektrarne iz nastavitev energije (urne vrednosti od {d}), cena odjema in odkupna cena v vsaki uri. Polnjenje šteje kot iz omrežja, če ga FE v tisti uri ni mogla pokriti.","eur.note_cost":"Cena odjema v vsaki uri iz stroškov, ki jih Home Assistant beleži za vsak omrežni števec (od {d}): stroški ÷ kWh, torej takrat veljavna cena.","eur.note_mean":"Kjer stroški manjkajo, velja urno povprečje senzorja cene.","eur.note_now":"Kjer stroški manjkajo, velja cena, ki je danes vpisana pri tem omrežnem števcu.","eur.note_exp":"Odkupna cena v vsaki uri iz nadomestila, ki ga beleži Home Assistant: nadomestilo ÷ kWh, torej cena, ki je veljala takrat. Kjer manjka, velja urno povprečje senzorja cene, sicer današnja cena.","eur.note_dc":"Mnogi hibridni razsmerniki merijo baterijo na enosmerni strani; v hišo pride okoli 94–96 %. Z discharge_factor: 0.95 kartica to upošteva.","eur.note_factor":"Izračunano s {f} % praznjenja (discharge_factor).","note.partial":"* Mesec v statistiki ni popoln.","col.year":"Leto","col.month":"Mesec","col.dis_kwh":"izpraznjeno kWh","col.save":"prihranjeno","col.pv_kwh":"polnjenje FE kWh","col.lost":"izgubljena oddaja","col.grid_kwh":"polnjenje iz omrežja kWh","col.grid_eur":"polnjenje iz omrežja","col.net":"bilanca","life.k_in":"Napolnjeno","life.k_out":"Izpraznjeno","life.bmu":"po BMU, od zagona","life.k_cyc":"Polni cikli","life.cyc_sub":"praznjenje ÷ {k} kWh","life.cyc_sub_bmu":"samo BYD, po BMU ÷ {k} kWh","life.k_eta":"Izkoristek","life.eta_sub":"po števcih BMU","life.eta_sub_e":"po nastavitvah energije","life.k_soh":"Zdravje (SoH)","life.k_forced":"Prisilna dopolnjevanja","life.forced_sub":"od {d} · {k} kWh","life.tip":"{p}\n{c} ciklov · izkoristek {eta}\nprisilna dopolnjevanja: {zn}","life.chart":"Polni cikli na mesec (število nad stolpcem: prisilna dopolnjevanja)","life.l_cyc":"polni cikli","life.l_forced":"prisilna dopolnjevanja","col.cycles":"cikli","col.in_kwh":"napolnjeno kWh","col.out_kwh":"izpraznjeno kWh","col.eta":"izkoristek","col.cap":"uporabno kWh (izpr. / napol.)","col.soh":"SoH","col.forced":"pris. dopoln.","life.note_eta":"Izkoristek na mesec: izpraznjeno ÷ napolnjeno iz števcev v nastavitvah energije, popravljeno za spremembo stanja napolnjenosti ({k} kWh na 100 %, naučeno iz statistike). Življenjska vrednost zgoraj je iz števcev BMU baterije (drugo merilno mesto) in se lahko razlikuje.","life.note_eta_e":"Izkoristek na mesec: izpraznjeno ÷ napolnjeno iz števcev v nastavitvah energije, popravljeno za spremembo stanja napolnjenosti ({k} kWh na 100 %, naučeno iz statistike). Vrednosti zgoraj so iz istih števcev, za vso statistiko.","life.note_forced":"Prisilno dopolnjevanje: stanje napolnjenosti je padlo za več kot eno točko pod rezervo ({r} %) in razsmernik je dopolnil iz omrežja do rezerve (ocena iz urnih vrednosti; možnost reserve).","life.note_bmu":"Napolnjeno, izpraznjeno in polne cikle šteje BMU baterije od zagona; mesečne vrednosti so iz števcev v nastavitvah energije.","life.note_bmu_e":"BMU baterije je od zagona naštel {c} kWh napolnjeno in {d} kWh izpraznjeno ({eta}). Pri majhni obremenitvi izmeri premalo toka, zato so zgoraj števci iz nastavitev energije (možnost totals: bmu pokaže vrednosti BMU).","life.note_cap":"Uporabno: izmerjena energija med polno in prazno po dnevnem arhivu spremljevalne integracije (povprečje meritev v mesecu).","fit.k_empty":"Dnevi prazna","fit.of_days":{"one":"od {n} dneva (12 mesecev)","two":"od {n} dni (12 mesecev)","few":"od {n} dni (12 mesecev)","other":"od {n} dni (12 mesecev)"},"fit.k_full":"Dnevi polna","fit.k_both":"Polna in prazna","fit.both_sub":"isti dan – večja baterija bi pomagala","fit.k_hub":"Povpr. dnevni hod","fit.hub_sub":"≈ {k} kWh na dan","fit.tip":"{p}: {n} dni\nprazna {e} · polna {f} · oboje {b}\npovpr. dnevni hod {h} %","fit.l_empty":"prazna (≤ {v} %)","fit.l_full":"polna (≥ {v} %)","fit.l_both":"dnevi polna in prazna","fit.s_none":"brez baterije","fit.s_now":"kot zdaj","fit.s_pct":"{p} %","fit.v_ok":"Baterija ustreza: druga polovica sedanje velikosti prinese {l} na leto, 50 % več bi dodalo le še {g}.","fit.v_more":"50 % več baterije bi prineslo še {g} na leto – skoraj toliko kot druga polovica sedanje velikosti ({l}). Več zmogljivosti bi tu še opazno pomagalo.","fit.sim_h":"Izračun z drugo velikostjo baterije (urne vrednosti zadnjih {n} dni, preračunano na leto)","fit.c_size":"Velikost","fit.c_cap":"uporabno","fit.c_imp":"odjem na leto","fit.c_dimp":"razlika","fit.c_deur":"stroški na leto","fit.sim_note":"Poenostavljeno: baterija polni le presežek FE in pokrije vsako potrebo do praznega, izkoristek {eta} %, brez omejitve moči in brez polnjenja iz omrežja; trenutna uporabna velikost {k} kWh (iz statistike). Razlike povedo več kot absolutne vrednosti.","fit.sim_none":"Izračun z drugo velikostjo potrebuje vsaj 60 dni urnih vrednosti baterije, omrežja in FE.","col.days":"dni","col.empty":"prazna","col.full":"polna","col.both":"oboje","col.hub":"povpr. dnevni hod","col.unused":"neizkoriščeno","fit.tab_h":"Po mesecih","fit.note":"Prazna/polna po dnevnem minimumu oz. maksimumu stanja napolnjenosti (statistika od {d}). Dnevni hod = maksimum − minimum dneva; neizkoriščeno = ostanek do 100 %.","card.name":"Bilanca baterije","card.desc":"Kaj prinaša baterija (€), njen življenjepis in ali ustreza sistemu – iz energijske statistike","life.eta_bad_sub":"preverite statistiko","life.eta_young_sub":"še premalo podatkov","life.note_eta_bad":"Izkoristek »–«: Več ven kot noter: izpraznjeno {o} kWh, napolnjeno pa le {c} kWh (od {d}) – toliko baterija ne more oddati, tudi če je bila na začetku polna. Običajno manjka del dolgoročne statistike ali pa je bil zamenjan števec. Preverite v Nastavitve → Orodja → Statistics (starejše različice: Orodja za razvijalce → Statistika).","life.note_eta_young":"Izkoristek »–«: Izpraznjeno {o} kWh in napolnjeno {c} kWh (od {d}): baterija je bila ob začetku statistike napolnjena. Izkoristek postane povedan šele po nadaljnjih polnjenjih.","life.note_months":"Meseci, ko je več šlo ven kot noter – več, kot lahko da polna baterija: {list}.","life.note_months_ok":"Tam dolgoročna statistika ni pravilna, zato je izkoristek negotov – brez teh mesecev ocenjeno {eta}. Preverite v Nastavitve → Orodja → Statistics (starejše različice: Orodja za razvijalce → Statistika).","byd.miss":"Ni stanja napolnjenosti iz byd_hvs.","byd.miss_dis":"Senzor stanja napolnjenosti je v Home Assistantu izklopljen – vklopite ga pri byd_hvs → Entitete.","byd.miss_id":"Pričakovano kot {id}. Če se pri vas imenuje drugače, nastavite {opt} v kartici.","byd.miss_user":"{opt} {id} ne vrača vrednosti – preverite zapis.","byd.link":"Odpravljanje težav","multi.sub":{"one":"{n} baterija skupaj","two":"{n} bateriji skupaj","few":"{n} baterije skupaj","other":"{n} baterij skupaj"},"multi.note":"Baterije v nastavitvah energije: {n}. Kartica jih sešteje. SOC je samo od BYD.","multi.how":"Samo ena baterija: v YAML kartice vpiši battery: { charge: …, discharge: … } z njenima števcema energije. V oknu kartice Celice baterije velja njena nastavitev »Števca energije te baterije«.","multi.cyc":"Zato manjkajo polni cikli na mesec: kartica pozna le velikost BYD. Samo ena baterija: v YAML kartice vpiši battery: { charge: …, discharge: … } z njenima števcema energije. V oknu kartice Celice baterije velja njena nastavitev »Števca energije te baterije«. Za vse skupaj: capacity_kwh z velikostjo vseh baterij."},
  "hr":{"title":"Bilanca baterije","tab.euro":"Bilanca","tab.life":"Životopis","tab.fit":"Prava veličina?","msg.loading":"Učitavanje statistike…","msg.loading_part":"Učitavanje: {what}… ({i}/{n})","msg.what_energy":"statistika energije","msg.what_soc":"stanje napunjenosti","msg.what_price":"cijene struje","msg.error":"Podatke nije bilo moguće učitati.","msg.no_battery":"U postavkama energije nema baterije (ili za nju još nema statistike).","msg.no_prefs":"Nadzorna ploča Energija u Home Assistantu još je prazna. Ova kartica iz nje čita bateriju, mrežu i fotonaponsku elektranu.","msg.open_energy":"Otvori postavke energije","msg.no_price":"Nema cijena struje: u postavkama energije unesite cijene preuzimanja i predaje ili postavite price_import / price_export.","msg.no_soc":"Nije pronađena dugoročna statistika stanja napunjenosti (opcija soc).","range.months":{"one":"{n} mjesec","few":"{n} mjeseca","other":"{n} mjeseci"},"range.all":"Sve","per.months":"Mjeseci","per.years":"Godine","eur.tip":"{p}\nušteđeno {save}\nizgubljena predaja −{lost}\npunjenje iz mreže −{grid}\nbilanca {net}","eur.k_year":"Bilanca {y}","eur.k_total":"Bilanca ukupno","eur.since":"od {d}","eur.k_save":"Ušteđeno preuzimanje","eur.k_grid":"Napunjeno iz mreže","eur.l_save":"ušteđeno preuzimanje (pražnjenje × cijena preuzimanja)","eur.l_lost":"izgubljena predaja (punjenje iz FN × tarifa predaje)","eur.l_grid":"punjenje iz mreže (× cijena preuzimanja)","eur.l_net":"bilanca","eur.note":"Osnova: brojila baterije, mreže i FN iz postavki energije (satne vrijednosti od {d}) i cijena svakog dana. Punjenje se računa kao iz mreže ako ga FN u tom satu nije mogla pokriti.","eur.note_hourly":"Osnova: brojila baterije, mreže i FN iz postavki energije (satne vrijednosti od {d}), cijena preuzimanja u svakom satu i otkupna cijena svakog dana. Punjenje se računa kao iz mreže ako ga FN u tom satu nije mogla pokriti.","eur.note_hours":"Osnova: brojila baterije, mreže i FN iz postavki energije (satne vrijednosti od {d}), cijena preuzimanja i otkupna cijena u svakom satu. Punjenje se računa kao iz mreže ako ga FN u tom satu nije mogla pokriti.","eur.note_cost":"Cijena preuzimanja u svakom satu iz troškova koje Home Assistant bilježi za svako mrežno brojilo (od {d}): trošak ÷ kWh, dakle tada važeća cijena.","eur.note_mean":"Gdje troškovi nedostaju, vrijedi satni prosjek senzora cijene.","eur.note_now":"Gdje troškovi nedostaju, vrijedi cijena koja je danas upisana za to mrežno brojilo.","eur.note_exp":"Otkupna cijena u svakom satu iz naknade koju bilježi Home Assistant: naknada ÷ kWh, dakle cijena koja je tada vrijedila. Gdje nedostaje, vrijedi satni prosjek senzora cijene, inače današnja cijena.","eur.note_dc":"Mnogi hibridni izmjenjivači mjere bateriju na istosmjernoj strani; u kuću stigne oko 94–96 %. S discharge_factor: 0.95 kartica to uzima u obzir.","eur.note_factor":"Izračunano s {f} % pražnjenja (discharge_factor).","note.partial":"* Mjesec u statistici nije potpun.","col.year":"Godina","col.month":"Mjesec","col.dis_kwh":"ispražnjeno kWh","col.save":"ušteđeno","col.pv_kwh":"punjenje FN kWh","col.lost":"izgubljena predaja","col.grid_kwh":"punjenje iz mreže kWh","col.grid_eur":"punjenje iz mreže","col.net":"bilanca","life.k_in":"Napunjeno","life.k_out":"Ispražnjeno","life.bmu":"prema BMU-u, od puštanja u rad","life.k_cyc":"Puni ciklusi","life.cyc_sub":"pražnjenje ÷ {k} kWh","life.cyc_sub_bmu":"samo BYD, prema BMU ÷ {k} kWh","life.k_eta":"Učinkovitost","life.eta_sub":"prema brojilima BMU-a","life.eta_sub_e":"prema postavkama energije","life.k_soh":"Zdravlje (SoH)","life.k_forced":"Prisilna dopunjavanja","life.forced_sub":"od {d} · {k} kWh","life.tip":"{p}\n{c} ciklusa · učinkovitost {eta}\nprisilna dopunjavanja: {zn}","life.chart":"Puni ciklusi po mjesecu (broj iznad stupca: prisilna dopunjavanja)","life.l_cyc":"puni ciklusi","life.l_forced":"prisilna dopunjavanja","col.cycles":"ciklusi","col.in_kwh":"napunjeno kWh","col.out_kwh":"ispražnjeno kWh","col.eta":"učinkovitost","col.cap":"iskoristivo kWh (ispr. / nap.)","col.soh":"SoH","col.forced":"pris. dopun.","life.note_eta":"Učinkovitost po mjesecu: ispražnjeno ÷ napunjeno iz brojila u postavkama energije, ispravljeno za promjenu stanja napunjenosti ({k} kWh na 100 %, naučeno iz statistike). Životna vrijednost gore dolazi iz brojila BMU-a baterije (drugo mjerno mjesto) i može se razlikovati.","life.note_eta_e":"Učinkovitost po mjesecu: ispražnjeno ÷ napunjeno iz brojila u postavkama energije, ispravljeno za promjenu stanja napunjenosti ({k} kWh na 100 %, naučeno iz statistike). Vrijednosti gore dolaze iz istih brojila, za cijelu statistiku.","life.note_forced":"Prisilno dopunjavanje: stanje napunjenosti palo je više od jednog boda ispod rezerve ({r} %), a izmjenjivač je dopunio iz mreže do rezerve (procjena iz satnih vrijednosti; opcija reserve).","life.note_bmu":"Napunjeno, ispražnjeno i pune cikluse broji BMU baterije od puštanja u rad; mjesečne vrijednosti dolaze iz brojila u postavkama energije.","life.note_bmu_e":"BMU baterije od puštanja u rad broji {c} kWh napunjeno i {d} kWh ispražnjeno ({eta}). Pri malom opterećenju mjeri premalo struje, zato su gore brojila iz postavki energije (opcija totals: bmu prikazuje vrijednosti BMU-a).","life.note_cap":"Iskoristivo: izmjerena energija između pune i prazne prema dnevnoj arhivi prateće integracije (prosjek mjerenja u mjesecu).","fit.k_empty":"Dani prazna","fit.of_days":{"one":"od {n} dana (12 mjeseci)","few":"od {n} dana (12 mjeseci)","other":"od {n} dana (12 mjeseci)"},"fit.k_full":"Dani puna","fit.k_both":"Puna i prazna","fit.both_sub":"isti dan – veća baterija bi pomogla","fit.k_hub":"Prosj. dnevni hod","fit.hub_sub":"≈ {k} kWh dnevno","fit.tip":"{p}: {n} dana\nprazna {e} · puna {f} · oboje {b}\nprosj. dnevni hod {h} %","fit.l_empty":"prazna (≤ {v} %)","fit.l_full":"puna (≥ {v} %)","fit.l_both":"dani puna i prazna","fit.s_none":"bez baterije","fit.s_now":"kao sada","fit.s_pct":"{p} %","fit.v_ok":"Baterija odgovara: druga polovica sadašnje veličine donosi {l} godišnje, 50 % više donijelo bi još samo {g}.","fit.v_more":"50 % više baterije donijelo bi još {g} godišnje – gotovo koliko i druga polovica sadašnje veličine ({l}). Veći kapacitet ovdje bi još primjetno pomogao.","fit.sim_h":"Izračun s drugom veličinom baterije (satne vrijednosti zadnjih {n} dana, preračunato na godinu)","fit.c_size":"Veličina","fit.c_cap":"iskoristivo","fit.c_imp":"preuzimanje godišnje","fit.c_dimp":"razlika","fit.c_deur":"trošak godišnje","fit.sim_note":"Pojednostavljeno: baterija puni samo višak FN i pokriva svaku potrebu do pražnjenja, učinkovitost {eta} %, bez ograničenja snage i bez punjenja iz mreže; trenutna iskoristiva veličina {k} kWh (iz statistike). Razlike govore više od apsolutnih vrijednosti.","fit.sim_none":"Izračun s drugom veličinom treba barem 60 dana satnih vrijednosti baterije, mreže i FN.","col.days":"dani","col.empty":"prazna","col.full":"puna","col.both":"oboje","col.hub":"prosj. dnevni hod","col.unused":"neiskorišteno","fit.tab_h":"Po mjesecima","fit.note":"Prazna/puna prema dnevnom minimumu odnosno maksimumu stanja napunjenosti (statistika od {d}). Dnevni hod = maksimum − minimum dana; neiskorišteno = ostatak do 100 %.","card.name":"Bilanca baterije","card.desc":"Što baterija donosi (€), njezin životopis i odgovara li sustavu – iz statistike energije","life.eta_bad_sub":"provjerite statistiku","life.eta_young_sub":"još premalo podataka","life.note_eta_bad":"Učinkovitost „–”: Više van nego unutra: ispražnjeno {o} kWh, a napunjeno samo {c} kWh (od {d}) – toliko baterija ne može predati, čak ni ako je na početku bila puna. Obično nedostaje dio dugoročne statistike ili je zamijenjeno brojilo. Provjerite pod Postavke → Alati → Statistics (starije verzije: Razvojni alati → Statistika).","life.note_eta_young":"Učinkovitost „–”: Ispražnjeno {o} kWh i napunjeno {c} kWh (od {d}): baterija je na početku statistike bila napunjena. Učinkovitost postaje smislena tek nakon daljnjih punjenja.","life.note_months":"Mjeseci u kojima je više izašlo nego ušlo – više nego što puna baterija može dati: {list}.","life.note_months_ok":"Ondje dugoročna statistika nije točna, pa je učinkovitost nesigurna – bez tih mjeseci procjena {eta}. Provjerite pod Postavke → Alati → Statistics (starije verzije: Razvojni alati → Statistika).","byd.miss":"Nema stanja napunjenosti iz byd_hvs.","byd.miss_dis":"Senzor stanja napunjenosti isključen je u Home Assistantu – uključite ga kod byd_hvs → Entiteti.","byd.miss_id":"Očekivano kao {id}. Ako se kod vas zove drukčije, postavite {opt} u kartici.","byd.miss_user":"{opt} {id} ne vraća vrijednost – provjerite pravopis.","byd.link":"Rješavanje problema","multi.sub":{"one":"{n} baterija zajedno","few":"{n} baterije zajedno","other":"{n} baterija zajedno"},"multi.note":"Baterije u postavkama energije: {n}. Kartica ih zbraja. SOC dolazi samo od BYD-a.","multi.how":"Samo jedna baterija: u YAML kartice upiši battery: { charge: …, discharge: … } s njezina dva brojila energije. U prozoru kartice Ćelije baterije vrijedi njezina postavka „Brojila energije ove baterije”.","multi.cyc":"Zato nedostaju puni ciklusi po mjesecu: kartica zna samo veličinu BYD-a. Samo jedna baterija: u YAML kartice upiši battery: { charge: …, discharge: … } s njezina dva brojila energije. U prozoru kartice Ćelije baterije vrijedi njezina postavka „Brojila energije ove baterije”. Za sve zajedno: capacity_kwh s veličinom svih baterija."},
  "sk":{"title":"Bilancia batérie","tab.euro":"Bilancia","tab.life":"Životopis","tab.fit":"Správna veľkosť?","msg.loading":"Načítavajú sa štatistiky…","msg.loading_part":"Načítava sa: {what}… ({i}/{n})","msg.what_energy":"štatistiky energie","msg.what_soc":"stav nabitia","msg.what_price":"ceny elektriny","msg.error":"Údaje sa nepodarilo načítať.","msg.no_battery":"V nastaveniach energie nie je batéria (alebo k nej zatiaľ nie sú štatistiky).","msg.no_prefs":"Energetický panel Home Assistanta je zatiaľ prázdny. Táto karta z neho číta batériu, sieť a fotovoltiku.","msg.open_energy":"Otvoriť nastavenia energie","msg.no_price":"Chýbajú ceny elektriny: zadajte v nastaveniach energie ceny odberu a dodávky alebo nastavte price_import / price_export.","msg.no_soc":"Nenašli sa dlhodobé štatistiky stavu nabitia (voľba soc).","range.months":{"one":"{n} mesiac","few":"{n} mesiace","many":"{n} mesiacov","other":"{n} mesiacov"},"range.all":"Všetko","per.months":"Mesiace","per.years":"Roky","eur.tip":"{p}\nušetrené {save}\nušlá dodávka −{lost}\nnabíjanie zo siete −{grid}\nbilancia {net}","eur.k_year":"Bilancia {y}","eur.k_total":"Bilancia celkom","eur.since":"od {d}","eur.k_save":"Ušetrený odber","eur.k_grid":"Nabité zo siete","eur.l_save":"ušetrený odber (vybitie × cena odberu)","eur.l_lost":"ušlá dodávka (nabitie z FV × výkupná cena)","eur.l_grid":"nabíjanie zo siete (× cena odberu)","eur.l_net":"bilancia","eur.note":"Podklad: merače batérie, siete a FV z nastavení energie (hodinové hodnoty od {d}) a cena každého dňa. Nabíjanie sa počíta ako zo siete, ak ho FV v danej hodine nemohla pokryť.","eur.note_hourly":"Podklad: merače batérie, siete a FV z nastavení energie (hodinové hodnoty od {d}), cena odberu v každej hodine a výkupná cena každého dňa. Nabíjanie sa počíta ako zo siete, ak ho FV v danej hodine nemohla pokryť.","eur.note_hours":"Podklad: merače batérie, siete a FV z nastavení energie (hodinové hodnoty od {d}), cena odberu a výkupná cena v každej hodine. Nabíjanie sa počíta ako zo siete, ak ho FV v danej hodine nemohla pokryť.","eur.note_cost":"Cena odberu v každej hodine z nákladov, ktoré Home Assistant zaznamenáva pre každý sieťový merač (od {d}): náklady ÷ kWh, teda vtedy platná cena.","eur.note_mean":"Kde náklady chýbajú, platí hodinový priemer cenového senzora.","eur.note_now":"Kde náklady chýbajú, platí cena, ktorá je dnes zadaná pri danom sieťovom merači.","eur.note_exp":"Výkupná cena v každej hodine z odmeny, ktorú Home Assistant zaznamenáva: odmena ÷ kWh, teda cena platná v tom čase. Kde chýba, platí hodinový priemer cenového senzora, inak dnešná cena.","eur.note_dc":"Mnohé hybridné meniče merajú batériu na jednosmernej strane; do domu z toho dorazí asi 94–96 %. S discharge_factor: 0.95 to karta zohľadní.","eur.note_factor":"Počítané s {f} % vybitia (discharge_factor).","note.partial":"* Mesiac nie je v štatistikách úplný.","col.year":"Rok","col.month":"Mesiac","col.dis_kwh":"vybité kWh","col.save":"ušetrené","col.pv_kwh":"nabitie FV kWh","col.lost":"ušlá dodávka","col.grid_kwh":"nabitie zo siete kWh","col.grid_eur":"nabitie zo siete","col.net":"bilancia","life.k_in":"Nabité","life.k_out":"Vybité","life.bmu":"podľa BMU, od uvedenia do prevádzky","life.k_cyc":"Plné cykly","life.cyc_sub":"vybitie ÷ {k} kWh","life.cyc_sub_bmu":"len BYD, podľa BMU ÷ {k} kWh","life.k_eta":"Účinnosť","life.eta_sub":"podľa počítadiel BMU","life.eta_sub_e":"podľa nastavení energie","life.k_soh":"Zdravie (SoH)","life.k_forced":"Nútené dobíjania","life.forced_sub":"od {d} · {k} kWh","life.tip":"{p}\n{c} cyklov · účinnosť {eta}\nnútené dobíjania: {zn}","life.chart":"Plné cykly za mesiac (číslo nad stĺpcom: nútené dobíjania)","life.l_cyc":"plné cykly","life.l_forced":"nútené dobíjania","col.cycles":"cykly","col.in_kwh":"nabité kWh","col.out_kwh":"vybité kWh","col.eta":"účinnosť","col.cap":"využiteľné kWh (vyb. / nab.)","col.soh":"SoH","col.forced":"nút. dobíjania","life.note_eta":"Účinnosť za mesiac: vybité ÷ nabité z meračov v nastaveniach energie, opravené o zmenu stavu nabitia ({k} kWh na 100 %, naučené zo štatistík). Celoživotná hodnota hore pochádza z počítadiel BMU batérie (iné miesto merania) a môže sa líšiť.","life.note_eta_e":"Účinnosť za mesiac: vybité ÷ nabité z meračov v nastaveniach energie, opravené o zmenu stavu nabitia ({k} kWh na 100 %, naučené zo štatistík). Hodnoty hore pochádzajú z tých istých meračov, za celú štatistiku.","life.note_forced":"Nútené dobíjanie: stav nabitia klesol o viac ako jeden bod pod rezervu ({r} %) a menič dobil zo siete späť na rezervu (odhad z hodinových hodnôt; voľba reserve).","life.note_bmu":"Nabité, vybité a plné cykly počíta BMU batérie od uvedenia do prevádzky; mesačné hodnoty pochádzajú z meračov v nastaveniach energie.","life.note_bmu_e":"BMU batérie napočítalo od uvedenia do prevádzky {c} kWh nabité a {d} kWh vybité ({eta}). Pri malej záťaži meria príliš malý prúd, preto sú hore merače z nastavení energie (voľba totals: bmu ukáže hodnoty BMU).","life.note_cap":"Využiteľné: nameraná energia medzi plnou a prázdnou podľa denného archívu sprievodnej integrácie (priemer meraní v mesiaci).","fit.k_empty":"Dni prázdna","fit.of_days":{"one":"z {n} dňa (12 mesiacov)","few":"z {n} dní (12 mesiacov)","many":"z {n} dní (12 mesiacov)","other":"z {n} dní (12 mesiacov)"},"fit.k_full":"Dni plná","fit.k_both":"Plná aj prázdna","fit.both_sub":"v ten istý deň – väčšia batéria by pomohla","fit.k_hub":"Priem. denný zdvih","fit.hub_sub":"≈ {k} kWh za deň","fit.tip":"{p}: {n} dní\nprázdna {e} · plná {f} · oboje {b}\npriem. denný zdvih {h} %","fit.l_empty":"prázdna (≤ {v} %)","fit.l_full":"plná (≥ {v} %)","fit.l_both":"dni plná aj prázdna","fit.s_none":"bez batérie","fit.s_now":"ako teraz","fit.s_pct":"{p} %","fit.v_ok":"Batéria zodpovedá: druhá polovica súčasnej veľkosti prináša {l} ročne, o 50 % viac by pridalo už len {g}.","fit.v_more":"O 50 % väčšia batéria by priniesla ešte {g} ročne – takmer toľko ako druhá polovica súčasnej veľkosti ({l}). Väčšia kapacita by tu ešte citeľne pomohla.","fit.sim_h":"Výpočet s inou veľkosťou batérie (hodinové hodnoty posledných {n} dní, prepočítané na rok)","fit.c_size":"Veľkosť","fit.c_cap":"využiteľné","fit.c_imp":"odber za rok","fit.c_dimp":"rozdiel","fit.c_deur":"náklady za rok","fit.sim_note":"Zjednodušené: batéria nabíja len prebytok FV a pokryje každú potrebu až do vybitia, účinnosť {eta} %, bez obmedzenia výkonu a bez nabíjania zo siete; súčasná využiteľná veľkosť {k} kWh (zo štatistík). Rozdiely vypovedajú viac ako absolútne hodnoty.","fit.sim_none":"Výpočet s inou veľkosťou potrebuje aspoň 60 dní hodinových hodnôt batérie, siete a FV.","col.days":"dni","col.empty":"prázdna","col.full":"plná","col.both":"oboje","col.hub":"priem. denný zdvih","col.unused":"nevyužité","fit.tab_h":"Po mesiacoch","fit.note":"Prázdna/plná podľa denného minima či maxima stavu nabitia (štatistiky od {d}). Denný zdvih = maximum − minimum dňa; nevyužité = zvyšok do 100 %.","card.name":"Bilancia batérie","card.desc":"Čo batéria prináša (€), jej životopis a či sa hodí k elektrárni – zo štatistiky energie","life.eta_bad_sub":"skontrolovať štatistiky","life.eta_young_sub":"zatiaľ málo údajov","life.note_eta_bad":"Účinnosť „–“: Viac von ako dnu: vybité {o} kWh, ale nabité len {c} kWh (od {d}) – toľko batéria dodať nemôže, ani keby bola na začiatku plná. Zvyčajne chýba časť dlhodobých štatistík alebo bol vymenený merač. Skontrolujte v časti Nastavenia → Nástroje → Štatistiky (staršie verzie: Vývojárske nástroje → Štatistika).","life.note_eta_young":"Účinnosť „–“: Vybité {o} kWh a nabité {c} kWh (od {d}): batéria bola na začiatku štatistík nabitá. Účinnosť bude vypovedať až po ďalších nabíjaniach.","life.note_months":"Mesiace, keď viac vyšlo ako vošlo – viac, než môže dať plná batéria: {list}.","life.note_months_ok":"Dlhodobé štatistiky tam nesedia, účinnosť je preto neistá – bez týchto mesiacov odhadom {eta}. Skontrolujte v časti Nastavenia → Nástroje → Štatistiky (staršie verzie: Vývojárske nástroje → Štatistika).","byd.miss":"Žiadny stav nabitia z byd_hvs.","byd.miss_dis":"Senzor stavu nabitia je v Home Assistante vypnutý – zapnite ho pri byd_hvs → Entity.","byd.miss_id":"Očakávané ako {id}. Ak sa u vás volá inak, nastavte {opt} v karte.","byd.miss_user":"{opt} {id} nevracia žiadnu hodnotu – skontrolujte zápis.","byd.link":"Riešenie problémov","multi.sub":{"one":"{n} batéria spolu","few":"{n} batérie spolu","many":"{n} batérie spolu","other":"{n} batérií spolu"},"multi.note":"V nastavení energie sú batérie: {n}. Karta ich sčítava. SOC pochádza len z BYD.","multi.how":"Len jedna batéria: do YAML karty zapíš battery: { charge: …, discharge: … } s jej dvoma meračmi energie. V okne karty Články batérie platí jej nastavenie „Merače energie tejto batérie“.","multi.cyc":"Preto chýbajú plné cykly za mesiac: karta pozná len veľkosť BYD. Len jedna batéria: do YAML karty zapíš battery: { charge: …, discharge: … } s jej dvoma meračmi energie. V okne karty Články batérie platí jej nastavenie „Merače energie tejto batérie“. Pre všetky spolu: capacity_kwh s veľkosťou všetkých batérií."},
  "nl":{"title":"Batterijbalans","tab.euro":"Balans","tab.life":"Levensloop","tab.fit":"Juiste grootte?","msg.loading":"Statistieken laden…","msg.loading_part":"{what} laden… ({i}/{n})","msg.what_energy":"Energiestatistieken","msg.what_soc":"Laadtoestand","msg.what_price":"Stroomprijzen","msg.error":"Gegevens konden niet worden geladen.","msg.no_battery":"Geen batterij in de energie-instellingen (of nog geen statistieken).","msg.no_prefs":"Het energiedashboard van Home Assistant is nog leeg. Deze kaart leest daaruit de batterij, het net en de zonnepanelen.","msg.open_energy":"Energie-instellingen openen","msg.no_price":"Geen stroomprijzen: vul prijzen voor afname en teruglevering in bij de energie-instellingen of stel price_import / price_export in.","msg.no_soc":"Geen langetermijnstatistieken van de laadtoestand gevonden (optie soc).","range.months":{"one":"{n} maand","other":"{n} maanden"},"range.all":"Alles","per.months":"Maanden","per.years":"Jaren","eur.tip":"{p}\nbespaard {save}\ngemiste teruglevering −{lost}\nladen uit net −{grid}\nbalans {net}","eur.k_year":"Balans {y}","eur.k_total":"Balans totaal","eur.since":"sinds {d}","eur.k_save":"Netafname bespaard","eur.k_grid":"Uit het net geladen","eur.l_save":"bespaarde netafname (ontlading × afnameprijs)","eur.l_lost":"gemiste teruglevering (PV-lading × terugleververgoeding)","eur.l_grid":"laden uit net (× afnameprijs)","eur.l_net":"balans","eur.note":"Gebaseerd op de batterij-, net- en zonnemeters van de energie-instellingen (uurwaarden vanaf {d}) en de prijs van elke dag. Een lading telt als laden uit het net als PV ze in dat uur niet kon dekken.","eur.note_hourly":"Gebaseerd op de batterij-, net- en zonnemeters van de energie-instellingen (uurwaarden vanaf {d}), de afnameprijs van elk uur en het terugleveringstarief van elke dag. Een lading telt als laden uit het net als PV ze in dat uur niet kon dekken.","eur.note_hours":"Gebaseerd op de batterij-, net- en zonnemeters van de energie-instellingen (uurwaarden vanaf {d}), de afname- en terugleverprijs van elk uur. Een lading telt als laden uit het net als PV ze in dat uur niet kon dekken.","eur.note_cost":"Afnameprijs van elk uur uit de kosten die Home Assistant per netmeter vastlegt (vanaf {d}): kosten ÷ kWh, dus de prijs die toen gold.","eur.note_mean":"Waar kosten ontbreken, geldt het uurgemiddelde van de prijssensor.","eur.note_now":"Waar kosten ontbreken, geldt de prijs die vandaag bij die netmeter is ingevuld.","eur.note_exp":"Terugleverprijs van elk uur uit de vergoeding die Home Assistant bijhoudt: vergoeding ÷ kWh, dus de prijs die toen gold. Waar die ontbreekt, geldt het uurgemiddelde van de prijssensor, anders de prijs van vandaag.","eur.note_dc":"Veel hybride omvormers meten de batterij aan de gelijkstroomzijde; in huis komt daarvan ongeveer 94–96 % aan. Met discharge_factor: 0.95 houdt de kaart daar rekening mee.","eur.note_factor":"Berekend met {f} % van de ontlading (discharge_factor).","note.partial":"* Maand niet volledig in de statistieken.","col.year":"Jaar","col.month":"Maand","col.dis_kwh":"ontladen kWh","col.save":"bespaard","col.pv_kwh":"PV-lading kWh","col.lost":"gemiste teruglev.","col.grid_kwh":"laden net kWh","col.grid_eur":"laden net","col.net":"balans","life.k_in":"Geladen","life.k_out":"Ontladen","life.bmu":"volgens BMU, sinds ingebruikname","life.k_cyc":"Volle cycli","life.cyc_sub":"ontlading ÷ {k} kWh","life.cyc_sub_bmu":"alleen de BYD, volgens BMU ÷ {k} kWh","life.k_eta":"Rendement","life.eta_sub":"volgens BMU-tellers","life.eta_sub_e":"volgens de energie-instellingen","life.k_soh":"Gezondheid (SoH)","life.k_forced":"Gedwongen bijladingen","life.forced_sub":"sinds {d} · {k} kWh","life.tip":"{p}\n{c} cycli · rendement {eta}\ngedwongen bijladingen: {zn}","life.chart":"Volle cycli per maand (getal erboven: gedwongen bijladingen)","life.l_cyc":"volle cycli","life.l_forced":"gedwongen bijladingen","col.cycles":"cycli","col.in_kwh":"geladen kWh","col.out_kwh":"ontladen kWh","col.eta":"rendement","col.cap":"bruikbaar kWh (ontl. / gel.)","col.soh":"SoH","col.forced":"gedw. bijl.","life.note_eta":"Rendement per maand: ontladen ÷ geladen uit de meters van de energie-instellingen, gecorrigeerd voor de verandering van de laadtoestand ({k} kWh per 100 %, geleerd uit de statistieken). De levensduurwaarde bovenaan komt uit de BMU-tellers van de batterij (ander meetpunt) en kan afwijken.","life.note_eta_e":"Rendement per maand: ontladen ÷ geladen uit de meters van de energie-instellingen, gecorrigeerd voor de verandering van de laadtoestand ({k} kWh per 100 %, geleerd uit de statistieken). De waarden bovenaan komen uit dezelfde meters, over de hele statistiek.","life.note_forced":"Gedwongen bijlading: de laadtoestand zakte meer dan één punt onder de reserve ({r} %) en de omvormer laadde uit het net bij tot de reserve (geschat uit uurwaarden; optie reserve).","life.note_bmu":"Geladen, ontladen en volle cycli telt de BMU van de batterij sinds de ingebruikname; de maandwaarden komen uit de meters van de energie-instellingen.","life.note_bmu_e":"De BMU van de batterij telt sinds de ingebruikname {c} kWh geladen en {d} kWh ontladen ({eta}). Bij lage belasting meet hij te weinig stroom; daarom staan bovenaan de meters van de energie-instellingen (optie totals: bmu toont de BMU-waarden).","life.note_cap":"Bruikbaar: gemeten energie tussen vol en leeg volgens het dagarchief van de begeleidende integratie (gemiddelde van de metingen in de maand).","fit.k_empty":"Dagen leeg","fit.of_days":{"one":"van {n} dag (12 maanden)","other":"van {n} dagen (12 maanden)"},"fit.k_full":"Dagen vol","fit.k_both":"Vol en leeg","fit.both_sub":"op dezelfde dag – meer batterij had geholpen","fit.k_hub":"Gem. dagslag","fit.hub_sub":"≈ {k} kWh per dag","fit.tip":"{p}: {n} dagen\nleeg {e} · vol {f} · beide {b}\ngem. dagslag {h} %","fit.l_empty":"leeg (≤ {v} %)","fit.l_full":"vol (≥ {v} %)","fit.l_both":"dagen vol en leeg","fit.s_none":"zonder batterij","fit.s_now":"zoals nu","fit.s_pct":"{p} %","fit.v_ok":"De batterij past: de tweede helft van de huidige grootte levert {l} per jaar op, 50 % meer zou nog maar {g} toevoegen.","fit.v_more":"50 % meer batterij zou nog {g} per jaar opleveren – bijna evenveel als de tweede helft van de huidige grootte ({l}). Meer capaciteit zou hier nog merkbaar helpen.","fit.sim_h":"Berekening met een andere batterijgrootte (uurwaarden van de laatste {n} dagen, omgerekend naar een jaar)","fit.c_size":"Grootte","fit.c_cap":"bruikbaar","fit.c_imp":"netafname per jaar","fit.c_dimp":"verschil","fit.c_deur":"kosten per jaar","fit.sim_note":"Vereenvoudigd: de batterij laadt alleen PV-overschot en dekt elke vraag tot leeg, rendement {eta} %, zonder vermogensgrens en zonder laden uit het net; huidige bruikbare grootte {k} kWh (uit de statistieken). De verschillen zeggen meer dan de absolute waarden.","fit.sim_none":"De berekening met een andere grootte heeft minstens 60 dagen uurwaarden van batterij, net en zon nodig.","col.days":"dagen","col.empty":"leeg","col.full":"vol","col.both":"beide","col.hub":"gem. dagslag","col.unused":"ongebruikt","fit.tab_h":"Per maand","fit.note":"Leeg/vol uit het dagminimum of -maximum van de laadtoestand (statistieken vanaf {d}). Dagslag = maximum − minimum van een dag; ongebruikt = de rest tot 100 %.","card.name":"Batterijbalans","card.desc":"Wat de batterij oplevert (€), haar levensloop en of ze bij de installatie past – uit de energiestatistieken","life.eta_bad_sub":"statistieken controleren","life.eta_young_sub":"nog te weinig gegevens","life.note_eta_bad":"Rendement „–”: Meer eruit dan erin: {o} kWh ontladen maar slechts {c} kWh geladen (sinds {d}) – zoveel kan de batterij niet leveren, ook niet als hij aan het begin vol was. Meestal ontbreekt een stuk van de langetermijnstatistieken of is een meter vervangen. Controleer onder Instellingen → Hulpmiddelen → Statistieken (oudere versies: Ontwikkelhulpmiddelen → Statistieken).","life.note_eta_young":"Rendement „–”: {o} kWh ontladen en {c} kWh geladen (sinds {d}): de batterij was geladen toen de statistieken begonnen. Het rendement zegt pas iets na meer laadbeurten.","life.note_months":"Maanden waarin er meer uit kwam dan erin ging – meer dan een volle batterij kan leveren: {list}.","life.note_months_ok":"Daar kloppen de langetermijnstatistieken niet, dus het rendement is onzeker – zonder deze maanden naar schatting {eta}. Controleer onder Instellingen → Hulpmiddelen → Statistieken (oudere versies: Ontwikkelhulpmiddelen → Statistieken).","byd.miss":"Geen laadtoestand van byd_hvs.","byd.miss_dis":"De laadtoestand-sensor is in Home Assistant uitgeschakeld – schakel hem in bij byd_hvs → Entiteiten.","byd.miss_id":"Verwacht als {id}. Heet hij bij jou anders, stel dan {opt} in de kaart in.","byd.miss_user":"{opt} {id} geeft geen waarde – controleer de schrijfwijze.","byd.link":"Probleemoplossing","multi.sub":{"one":"{n} batterij samen","other":"{n} batterijen samen"},"multi.note":"In de energie-instellingen staan {n} batterijen, de kaart telt ze op. De SOC komt alleen van de BYD.","multi.how":"Alleen één batterij: vul in de YAML van de kaart battery: { charge: …, discharge: … } in met de twee energiemeters ervan. In het venster van de kaart Batterijcellen geldt de instelling ‘Energiemeters van deze batterij’ van die kaart.","multi.cyc":"Daarom ontbreken de volledige cycli per maand: de kaart kent alleen de grootte van de BYD. Alleen één batterij: vul in de YAML van de kaart battery: { charge: …, discharge: … } in met de twee energiemeters ervan. In het venster van de kaart Batterijcellen geldt de instelling ‘Energiemeters van deze batterij’ van die kaart. Voor alle samen: capacity_kwh met de grootte van alle batterijen."}
};
// I18N-END
// Sprache: Konfiguration `language` (auto = HA), sonst hass.locale.language; Grundsprache; unbekannt → en (B-202, vorher de); qps = Prüfsprache
function abLang(config, hass) {
  const want = String((config && config.language && config.language !== "auto" ? config.language
    : hass && ((hass.locale && hass.locale.language) || hass.language)) || "de").toLowerCase();
  const base = want.split(/[-_]/)[0];
  return base === "qps" ? "qps" : AB_I18N[base] ? base : "en";
}
function abT(lang, key, vars) {
  let v = (AB_I18N[lang] && AB_I18N[lang][key]) ?? (AB_I18N.de && AB_I18N.de[key]);
  if (v == null) return key;
  if (typeof v === "object") {
    let cat = "other";
    try { cat = new Intl.PluralRules(lang === "qps" ? "de" : lang).select(Number(vars && vars.n)); } catch (e) { /* egal */ }
    v = v[cat] ?? v.other;
  }
  const s = String(v).replace(/\{(\w+)\}/g, (m, k) => (vars && vars[k] != null ? vars[k] : m));
  return lang === "qps" ? `⟦${s}⟧` : s;
}
const abEsc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
// Kurze Monatsnamen: Deutsch wie in den anderen Karten (Österreich: Jän), andere Sprachen über Intl
function abMonths(lang, at) {
  if (lang !== "de" && lang !== "qps") {
    try { const x = new Intl.DateTimeFormat(lang, { month: "short", timeZone: "UTC" }); return Array.from({ length: 12 }, (_, i) => x.format(new Date(Date.UTC(2024, i, 1)))); }
    catch (e) { /* unbekannt → Deutsch */ }
  }
  return at ? ["Jän", ...AB_MON_DE.slice(1)] : AB_MON_DE;
}
/* ---------- Datum in der HA-Zeitzone ---------- */
const abFmt = new Map();
function abKey(ms, tz) {
  let f = abFmt.get(tz);
  if (!f) { f = new Intl.DateTimeFormat("en-CA", { timeZone: tz, year: "numeric", month: "2-digit", day: "2-digit" }); abFmt.set(tz, f); }
  return f.format(new Date(ms));
}
function abOffsetMin(ms, tz) {
  const p = {};
  for (const x of new Intl.DateTimeFormat("en-US", { timeZone: tz, hourCycle: "h23", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit" }).formatToParts(new Date(ms))) p[x.type] = x.value;
  return (Date.UTC(+p.year, +p.month - 1, +p.day, +p.hour, +p.minute, +p.second) - ms) / 60000;
}
function abMidnight(key, tz) {
  const [y, m, d] = key.split("-").map(Number);
  const guess = Date.UTC(y, m - 1, d || 1);
  let ms = guess - abOffsetMin(guess, tz) * 60000;
  ms = guess - abOffsetMin(ms, tz) * 60000;
  return ms;
}
const abNextMonth = (mk) => { let [y, m] = mk.split("-").map(Number); m++; if (m > 12) { m = 1; y++; } return `${y}-${String(m).padStart(2, "0")}`; };
const abDaysIn = (mk) => { const [y, m] = mk.split("-").map(Number); return new Date(Date.UTC(y, m, 0)).getUTCDate(); };
const abNice = (v) => { if (v <= 0) return 1; const e = Math.pow(10, Math.floor(Math.log10(v))), f = v / e; return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * e; };
// >>> stundenpreis (Bezugspreis je Stunde, Quelle cards/stundenpreis/stundenpreis.js, eingesetzt von tools/stundenpreis_sync.py – nicht hier ändern)
const AB_HP = (() => {
  const fmtD = new Map(), fmtH = new Map(), DOW = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
  const key = (ms, tz) => {
    let f = fmtD.get(tz);
    if (!f) { f = new Intl.DateTimeFormat("en-CA", { timeZone: tz, year: "numeric", month: "2-digit", day: "2-digit" }); fmtD.set(tz, f); }
    return f.format(new Date(ms));
  };
  // Uhrzeit (0–23) und Wochentag (0 = So) in der HA-Zeitzone; ein Format je Zeitzone (neu anlegen je Aufruf wäre ~50× langsamer)
  const hourDow = (ms, tz) => {
    let f = fmtH.get(tz);
    if (!f) { f = new Intl.DateTimeFormat("en-US", { timeZone: tz, hourCycle: "h23", hour: "2-digit", weekday: "short" }); fmtH.set(tz, f); }
    let h = 0, w = 0;
    for (const p of f.formatToParts(new Date(ms))) { if (p.type === "hour") h = Number(p.value) % 24; else if (p.type === "weekday") w = DOW.indexOf(p.value); }
    return [h, w];
  };
  // Einheit eines Preis-Sensors → Faktor auf Währung je kWh (ct/kWh → 0,01; EUR/MWh → 0,001); null = nicht umrechenbar
  const factor = (unit) => {
    const [cur, en] = String(unit || "").split("/").map((s) => s.trim());
    const ef = { wh: 1000, kwh: 1, mwh: 0.001 }[String(en || "").toLowerCase()];
    if (ef == null || !cur) return null;
    return ef * (/^(c|ct|cts|cent|cents|c€|€c|¢|öre|øre|ore|p|pence|rp)$/i.test(cur) ? 0.01 : 1);
  };
  // Aktueller Preis eines Sensors je kWh; ohne oder mit unbekannter Einheit gilt die Zahl, wie sie ist
  const jetzt = (st) => {
    const v = st ? parseFloat(st.state) : NaN;
    return Number.isFinite(v) ? v * (factor((st.attributes || {}).unit_of_measurement) ?? 1) : null;
  };
  // Für Stunden ohne Netzbezug: Preis derselben Uhrzeit am nächsten ähnlichen Tag (Mo–Fr / Sa / So; gibt es keinen,
  // am nächsten Tag überhaupt). Index Uhrzeit|Tagesart → sortierte Stunden mit Preis.
  const dayCls = (w) => (w === 0 || w === 6 ? w : 1);
  const hourIndex = (map, tz) => {
    const idx = new Map(), add = (k, t) => { let a = idx.get(k); if (!a) idx.set(k, (a = [])); a.push(t); };
    for (const t of map.keys()) { const [h, w] = hourDow(t, tz); add(`${h}|${dayCls(w)}`, t); add(`${h}`, t); }
    for (const a of idx.values()) a.sort((x, y) => x - y);
    return idx;
  };
  const lower = (a, t) => { let lo = 0, hi = a.length; while (lo < hi) { const mid = (lo + hi) >> 1; if (a[mid] < t) lo = mid + 1; else hi = mid; } return lo; }; // erster Index ≥ t
  const nearest = (a, t) => {
    if (!a || !a.length) return null;
    const i = lower(a, t);
    return i === 0 ? a[0] : i === a.length ? a[i - 1] : t - a[i - 1] <= a[i] - t ? a[i - 1] : a[i];
  };
  const sameHour = (map, idx, t, tz) => {
    const [h, w] = hourDow(t, tz), u = nearest(idx.get(`${h}|${dayCls(w)}`), t) ?? nearest(idx.get(`${h}`), t);
    return u == null ? null : map.get(u);
  };
  // Von t aus nach außen die nächste Stunde der Liste a, deren Hauptzähler in ok liegt → dieser Zähler (oder null);
  // höchstens 400 Schritte (ein gutes Jahr gleicher Uhrzeit)
  const pickMeter = (a, t, dom, ok) => {
    if (!a || !a.length) return null;
    let r = lower(a, t), l = r - 1, n = 0;
    while ((l >= 0 || r < a.length) && n++ < 400) {
      const L = l >= 0 ? a[l] : null, R = r < a.length ? a[r] : null, x = R == null || (L != null && t - L <= R - t) ? L : R;
      if (x === L) l--; else r++;
      const j = dom.get(x);
      if (ok.has(j)) return j;
    }
    return null;
  };

  // Bezugszähler mit ihrem eigenen Preis und ihrer Kosten-Statistik (neues und altes Format der Energie-Einstellungen)
  // Womit die Kosten-Statistik, die HA aus einem Preis-Sensor rechnet, mal genommen werden muss (1 = stimmt). HA wertet nur den Teil
  // hinter dem „/“ aus, und nur in genauer Schreibweise: 8 ct/kWh zählen dort als 8 € je kWh, 80 „EUR / MWh“ als 80 € (gemessen mit
  // 2026.12.3, dev/b281)
  const haKorr = (unit) => {
    const f = factor(unit), u = String(unit || "");
    return f == null ? 1 : f / ({ Wh: 1000, kWh: 1, MWh: 0.001 }[u.slice(u.indexOf("/") + 1)] ?? 1);
  };
  // Kosten zurechtrücken, aber nur an Tagen, an denen sie wirklich zu hoch sind. So bleiben richtige Tage, wie sie sind: aus der Zeit vor
  // einem Wechsel der Einheit oder wenn HA einmal richtig rechnet. Mit Stundenmittel des Sensors entscheidet, was näher daran liegt. Ohne
  // gilt der übliche Preis der letzten 30 Tage (der gilt als zu hoch, außer der Preis von jetzt liegt in seiner Nähe), Ausreißer folgen den Nachbartagen
  const richten = (cost, kwh, dk, f, mean, nowP) => {
    const D = new Map(), g = Math.sqrt(1 / f), je = (x) => Math.abs(x.c / x.k);
    for (const [t, c] of cost) {
      const k = kwh.get(t) || 0, d = dk.get(t);
      if (k <= 0 || !c || d == null) continue;
      let x = D.get(d);
      if (!x) D.set(d, (x = { d, k: 0, c: 0, mk: 0, mc: 0, m: 0 }));
      x.k += k; x.c += c;
      if (mean && mean.has(t)) { x.mk += k; x.mc += c; x.m += k * mean.get(t); }
    }
    const L = [...D.values()].sort((a, b) => (a.d < b.d ? -1 : 1));
    if (!L.length) return;
    const Z = L.slice(-30).map(je).sort((a, b) => a - b), r = Z[Z.length >> 1], p = nowP && r / Math.abs(nowP) < 3 ? r : r * f;
    const hoch = L.map((x) => (x.mk > 0 ? Math.abs(x.mc * f - x.m) <= Math.abs(x.mc - x.m) : je(x) >= p * g)), schief = new Set();
    L.forEach((x, i) => {
      const w = x.mk > 0 ? 0 : Math.min(10, i, L.length - 1 - i);
      if (hoch.slice(i - w, i + w + 1).filter(Boolean).length > w) schief.add(x.d);
    });
    for (const [t, c] of cost) if (schief.has(dk.get(t))) cost.set(t, c * f);
  };
  const grids = (prefs, exp) => {
    const out = [], [stat, cost, flow, end] = exp ? ["stat_energy_to", "stat_compensation", "flow_to", "_export"] : ["stat_energy_from", "stat_cost", "flow_from", ""];
    const add = (x, e) => { // im neuen Format heißen die Preise der Einspeisung …_export, im alten (flow_to) wie beim Bezug
      const n = x["number_energy_price" + e];
      if (x[stat]) out.push({ stat: x[stat], cost: x[cost] || null, own: !!x[cost], ent: x["entity_energy_price" + e] || null, num: n != null && Number.isFinite(Number(n)) ? Number(n) : null });
    };
    for (const s of (prefs && prefs.energy_sources) || []) if (s.type === "grid") { add(s, end); (s[flow] || []).forEach((f) => add(f, "")); }
    return out;
  };
  const plan = (gs, o) => {
    if (o.fixed) return null;
    if (o.entity) return o.tarife(o.entity) ? null : { manual: true, srcs: [{ stat: null, cost: null, ent: o.entity, num: null }] };
    const srcs = (gs || []).filter((g) => g.stat && (g.ent || g.num != null));
    if (!srcs.length) return null;
    if (srcs.length === 1 && (!srcs[0].ent || o.tarife(srcs[0].ent))) return null;
    const keys = new Set(srcs.map((g) => (g.ent ? (o.tarife(g.ent) ? `t:${g.ent}` : null) : `n:${g.num}`)));
    if (keys.size === 1 && !keys.has(null)) return null;
    return { manual: false, srcs };
  };
  const prepare = async (ws, P, tarife) => {
    const meanUnit = {};
    if (!P.manual && P.srcs.some((g) => !g.cost && !(g.ent && tarife(g.ent)))) {
      try { const cs = ((await ws({ type: "energy/info" })) || {}).cost_sensors || {}; for (const g of P.srcs) if (!g.cost && cs[g.stat]) g.cost = cs[g.stat]; } catch (e) { /* ohne Kosten-Sensoren */ }
    }
    const ents = [...new Set(P.srcs.map((g) => g.ent).filter((e) => e && !tarife(e)))];
    if (ents.length) {
      try {
        for (const m of (await ws({ type: "recorder/get_statistics_metadata", statistic_ids: ents })) || []) {
          const f = factor(m.statistics_unit_of_measurement), hasMean = m.mean_type != null ? m.mean_type === 1 : !!m.has_mean;
          if (hasMean && f != null) meanUnit[m.statistic_id] = f;
        }
      } catch (e) { /* ohne Stundenmittel */ }
    }
    return { costIds: P.srcs.map((g) => g.cost).filter(Boolean), meanIds: Object.keys(meanUnit), meanUnit };
  };
  // Kosten ÷ kWh einer Stunde mit wenig Bezug (< 0,05 kWh) zählt nur, wenn er grob in den Preisbereich des Zählers passt
  // (ein Neustart von HA oder die Stundengrenze verschiebt Kosten; bei festen Zählerpreisen fällt das auf).
  const prices = (I) => {
    const tz = I.tz, P = I.plan, out = new Map(), T = Array.isArray(I.hours) ? I.hours : [...I.hours];
    const meanOf = (id) => {
      const f = I.meanUnit && I.meanUnit[id];
      if (f == null) return null;
      const m = new Map();
      for (const r of I.mean(id) || []) if (r.mean != null && Number.isFinite(r.mean)) m.set(r.start, r.mean * f);
      return m.size ? m : null;
    };
    if (P.manual) {
      const m = meanOf(P.srcs[0].ent);
      if (m) for (const t of T) if (m.has(t)) out.set(t, m.get(t));
      return { map: out, costFrom: null, now: 0, mean: !!m };
    }
    const dk = new Map();
    for (const t of T) dk.set(t, key(t, tz));
    const S = P.srcs.map((g) => {
      const tab = g.ent ? I.tarife(g.ent) : null, st = g.ent ? I.state(g.ent) : null;
      const nowP = g.ent ? jetzt(st) : g.num;
      const kwh = I.kwh(g.stat), cost = new Map();
      if (g.cost && !tab) for (const r of I.cost(g.cost) || []) if (r.change != null && Number.isFinite(r.change)) cost.set(r.start, r.change);
      const mean = g.ent && !tab ? meanOf(g.ent) : null, f = g.own || !st ? 1 : haKorr((st.attributes || {}).unit_of_measurement);
      if (f !== 1 && cost.size) richten(cost, kwh, dk, f, mean, nowP);
      // je Tag: Summe Kosten und kWh; Bereich der Stundenpreise mit merklichem Bezug (für die Prüfung kleiner Stunden)
      const day = new Map();
      let lo = Infinity, hi = -Infinity;
      for (const t of T) {
        const k = kwh.get(t) || 0;
        if (k <= 0 || !cost.has(t)) continue;
        const d = dk.get(t), x = day.get(d) || { k: 0, c: 0 };
        x.k += k; x.c += cost.get(t); day.set(d, x);
        if (k >= 0.05) { const p = cost.get(t) / k; lo = Math.min(lo, p); hi = Math.max(hi, p); }
      }
      const pad = 0.5 * (hi - lo) + 0.25 * Math.max(Math.abs(lo), Math.abs(hi)) + 0.01;
      return { tab, nowP, kwh, cost, day, lo: lo - pad, hi: hi + pad, mean };
    });
    const price = (s, t, d, k) => {
      if (s.tab) { const r = s.tab.find((x) => x.von <= d && d <= x.bis); return r ? [Number(r.preis), "tab"] : null; }
      const x = s.day.get(d), avg = x && x.k >= 0.001 ? x.c / x.k : null;
      if (s.cost.has(t)) {
        const p = s.cost.get(t) / k;
        if (k >= 0.05 || !(s.hi >= s.lo) || (p >= s.lo && p <= s.hi)) return [p, "cost"];
      }
      if (s.mean && s.mean.has(t)) return [s.mean.get(t), "mean"];
      if (avg != null) return [avg, "cost"];
      return s.nowP != null ? [s.nowP, "now"] : null;
    };
    let costFrom = null, now = 0, mean = false;
    const dom = new Map(), used = new Map(); // Stunde → Zähler mit dem meisten Bezug; Tag → Zähler mit Bezug an diesem Tag
    for (const t of T) {
      const d = dk.get(t);
      let w = 0, sum = 0, n = 0, one = null, bad = false, isNow = false, top = -1, topK = 0;
      for (let j = 0; j < S.length; j++) {
        const s = S[j], k = s.kwh.get(t) || 0;
        if (k <= 0) continue;
        let u = used.get(d);
        if (!u) used.set(d, (u = new Set()));
        u.add(j);
        if (k > topK) { top = j; topK = k; }
        const r = price(s, t, d, k);
        if (!r) { bad = true; break; }
        w += k; sum += k * r[0]; n++; one = r[0];
        if (r[1] === "now") isNow = true;
        else if (r[1] === "mean") mean = true;
        else if (r[1] === "cost" && (costFrom == null || t < costFrom)) costFrom = t;
      }
      if (!bad && w > 0) { out.set(t, n === 1 ? one : sum / w); dom.set(t, top); if (isNow) now++; }
    }
    // Preis eines Zählers für den ganzen Tag (Stunde ohne eigenen Bezug): Tariftabelle → Kosten ÷ kWh des Tages → heute
    const dayPrice = (s, d) => {
      if (s.tab) { const r = s.tab.find((x) => x.von <= d && d <= x.bis); return r ? Number(r.preis) : null; }
      const x = s.day.get(d);
      return x && x.k >= 0.001 ? x.c / x.k : s.nowP;
    };
    const base = new Map(out);
    let idx = null;
    for (const t of T) {
      if (out.has(t)) continue;
      if (S.length === 1 && S[0].mean && S[0].mean.has(t)) { out.set(t, S[0].mean.get(t)); mean = true; continue; }
      if (!base.size) continue;
      idx = idx || hourIndex(base, tz);
      // mehrere Zähler: welcher hätte gezählt? Derselbe wie zur gleichen Uhrzeit am nächsten ähnlichen Tag, an dem dieser
      // Zähler zu den Zählern gehört, die heute Bezug hatten (EDF Tempo: Farbe des Tages, HP/HC der Uhrzeit). Preis dieses
      // Zählers an diesem Tag; fehlt er, wie bisher der Preis der gleichen Uhrzeit am nächsten ähnlichen Tag.
      const u = S.length > 1 && used.get(dk.get(t));
      if (u && u.size) {
        const [h, w] = hourDow(t, tz), j = pickMeter(idx.get(`${h}|${dayCls(w)}`), t, dom, u) ?? pickMeter(idx.get(`${h}`), t, dom, u);
        const p = j != null ? dayPrice(S[j], dk.get(t)) : null;
        if (p != null) { out.set(t, p); continue; }
      }
      const p = sameHour(base, idx, t, tz);
      if (p != null) out.set(t, p);
    }
    return { map: out, costFrom, now, mean };
  };
  return { grids, plan, prepare, prices, key, factor, jetzt };
})();
// <<< stundenpreis

/* ---------- Rechnungen (ohne DOM; auch für Tests) ---------- */
// Netzanteil einer Akku-Ladung in einer Stunde (kWh): nur wenn die PV die Ladung nicht decken konnte; dann der Teil,
// den der Netzbezug über den Hausbedarf hinaus geliefert haben kann.
const abGridCharge = (c, d, i, e, pv) => (c > pv + 0.02 ? Math.max(0, Math.min(c, i, i + d - e)) : 0);
// Zwangsnachladungen aus Stundenwerten: der Ladestand war mehr als 1,2 Punkte unter der Reserve, der Akku wurde aus dem Netz
// geladen und steht danach an der Reserve (bleibt dort stehen). Anzahl je Stunde aus der Energie (eine Nachladung ≈ Abstand
// bis zur Reserve × kWh je Punkt). Liefert [{t, n, kwh}]
function abForced(hours, soc, res, kwh100) {
  const out = [];
  for (const [t, x] of hours) {
    const r = soc.get(t), nx = soc.get(t + AB_H);
    if (!r || !nx || x.c < 0.08 || r.mn > res - 1.2 || nx.mx > res + 0.8 || Math.max(r.mx, nx.mx) < res - 0.4) continue;
    if (!(x.c > x.pv + 0.02 || x.i >= 0.8 * x.c)) continue;     // die Ladung kam aus dem Netz
    const one = Math.max(0.5, res - r.mn) * kwh100 / 100, n = Math.max(1, Math.round(x.c / one)), p = out[out.length - 1];
    if (p && t - p.t === AB_H && p.n === 1 && n === 1 && p.kwh + x.c < 1.4 * one) { p.kwh += x.c; p.t2 = t; continue; } // eine Nachladung über die volle Stunde
    out.push({ t, t2: t, n, kwh: x.c });
  }
  return out;
}
// kWh je 100 % Ladestand aus Stunden mit reiner Entladung (Entladung ÷ Abnahme des Ladestands)
function abKwh100(hours, soc, res) {
  let e = 0, s = 0;
  const list = [...hours].slice(-24 * 120);
  for (const [t, x] of list) {
    const a = soc.get(t), b = soc.get(t + AB_H);
    if (!a || !b || x.c > 0.01 || x.d < 0.05 || a.mn < res + 3 || b.mn < res + 3 || !(a.mean > b.mean)) continue;
    e += x.d; s += a.mean - b.mean;
  }
  return s >= 30 ? (100 * e) / s : null;
}
// Akku einer anderen Größe über die Stundenwerte simulieren (PV-Überschuss laden, Bedarf entladen).
// cap = nutzbare kWh, eta = Wirkungsgrad Laden × Entladen. Liefert {imp, exp, cost, byMonth}
function abSimulate(rows, cap, eta) {
  const ec = Math.sqrt(eta), ed = Math.sqrt(eta);
  let e = cap / 2, imp = 0, exp = 0, cost = 0;
  const byMonth = new Map();
  for (const r of rows) {
    const net = r.pv - r.load;
    let gi = 0, ge = 0;
    if (net >= 0) { const ch = Math.min(net, (cap - e) / ec); e += ch * ec; ge = net - ch; }
    else { const need = -net, dis = Math.min(need, e * ed); e -= dis / ed; gi = need - dis; }
    imp += gi; exp += ge; cost += gi * (r.pb || 0) - ge * (r.pe || 0);
    const m = byMonth.get(r.mk) || { imp: 0, exp: 0 }; m.imp += gi; m.exp += ge; byMonth.set(r.mk, m);
  }
  return { imp, exp, cost, byMonth };
}

class AkkuBilanzCard extends HTMLElement {
  static getStubConfig() { return {}; }

  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._busy = false; this._D = null; this._err = null; this._loadedAt = 0; this._prog = "";
  }

  setConfig(config) {
    const c = JSON.parse(JSON.stringify(config || {}));
    c.prefix = c.prefix || "byd";
    c.reserve = Number.isFinite(Number(c.reserve)) && c.reserve !== null && c.reserve !== "" ? Number(c.reserve) : 5;
    c.empty_soc = Number.isFinite(Number(c.empty_soc)) && c.empty_soc != null ? Number(c.empty_soc) : c.reserve + 0.5;
    c.full_soc = Number.isFinite(Number(c.full_soc)) && c.full_soc != null ? Number(c.full_soc) : 99.5;
    c.discharge_factor = Number(c.discharge_factor) > 0 ? Math.min(1, Number(c.discharge_factor)) : 1;
    this._config = c;
    this._tab = AB_TABS.some(([v]) => v === c.default_tab) ? c.default_tab : this._tab || "euro";
    this._sel = this._sel || { per: "m", range: 12 };
    this._D = null; this._ids = null; this._loadedAt = 0; this._bydC = null; this._socUsed = null;
    if (this._hass) this._render();
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    this._tz = (hass.config && hass.config.time_zone) || Intl.DateTimeFormat().resolvedOptions().timeZone;
    this._lang = (hass.locale && hass.locale.language) || hass.language || "de";
    const lng = abLang(this._config, hass), at = !!(hass.config && hass.config.country === "AT");
    if (lng !== this._lng || at !== this._at) { this._lng = lng; this._at = at; this._mons = abMonths(lng, at); if (!first) this._render(); }
    this._cur = (hass.config && hass.config.currency) || "EUR";
    try { this._curSym = new Intl.NumberFormat(this._lang, { style: "currency", currency: this._cur }).formatToParts(0).find((x) => x.type === "currency").value; }
    catch (e) { this._curSym = this._cur; }
    if (first) { this._render(); this._load(); }
    else if (Date.now() - this._loadedAt > 3600e3) this._load(true);
    else this._bydSee(); // B-119
  }

  // Diagramme in der echten Breite zeichnen: bei merklicher Änderung der Breite neu
  connectedCallback() {
    if (!this._ro) {
      this._ro = new ResizeObserver(() => { const w = this.clientWidth; if (w && Math.abs(w - (this._w || 0)) > 30) { this._w = w; if (this._D) this._render(); } });
      this._ro.observe(this);
    }
  }
  disconnectedCallback() { if (this._ro) { this._ro.disconnect(); this._ro = null; } }
  getCardSize() { return 8; }
  getGridOptions() { return { columns: 12, min_columns: 6, rows: "auto" }; }

  _t(key, vars) { return abT(this._lng || "de", key, vars); }
  _e(key, vars) { return abEsc(this._t(key, vars)); }
  _s(id) { return id && this._hass ? this._hass.states[id] : undefined; }
  _v(id) { const s = this._s(id), v = s ? parseFloat(s.state) : NaN; return Number.isFinite(v) ? v : null; }
  _n(v, d = 0) { return v == null || !Number.isFinite(v) ? "–" : Number(v).toLocaleString(this._lang, { minimumFractionDigits: d, maximumFractionDigits: d }); }
  _kwh(v) { return v == null ? "–" : `${this._n(v, Math.abs(v) >= 100 ? 0 : 1)} kWh`; }
  _eur(v, d) { return v == null ? "–" : `${this._n(v, d != null ? d : Math.abs(v) >= 100 ? 0 : 2)} ${this._curSym || "€"}`; }
  _pct(v, d = 0) { return v == null ? "–" : `${this._n(v, d)} %`; }
  _mLabel(mk, year) { const [y, m] = mk.split("-").map(Number); return year ? `${this._mons[m - 1]} ${String(y).slice(2)}` : this._mons[m - 1]; }
  _dLabel(ms) { return new Date(ms).toLocaleDateString(this._lang, { day: "2-digit", month: "2-digit", year: "numeric", timeZone: this._tz }); }
  _ent(key) { return this._bydR(AB_ENT[key]).id; }
  // B-119: Sensor von byd_hvs (Ende der ID wie in sensor.<prefix>_<k>) – eigene Angabe (soc, soh, charge_total, discharge_total;
  // gleich der Vorgabe zählt nicht) gilt immer, sonst Suche wie in Akku-Zellen (gemeinsamer Baustein AB_BYD). Gefundene IDs
  // enthalten oft die Seriennummer: nur zum Lesen, nie anzeigen. Die Entitäten-Registry nur für den Ladestand.
  _bydR(k) {
    const c = this._config, key = AB_ENT_KEY[k], u = key && c[key] && c[key] !== `sensor.${c.prefix}_${k}` ? c[key] : null;
    return AB_BYD.res({ h: this._hass, c, u, cache: this._bydC || (this._bydC = new Map()), load: (x) => x === "state_of_charge",
      tag: "akku-bilanz-card", done: this._bydDoneF() }, k);
  }
  _bydDoneF() { return this._bydDone || (this._bydDone = () => { this._bydC = null; this._bydSee(); }); }
  // Ladestand jetzt unter einer anderen ID gefunden (z. B. erst über die Entitäten-Registry): Statistik neu laden; Hinweis neu
  _bydSee() {
    if (!this._hass || !this._config) return;
    const r = this._bydR("state_of_charge");
    if (this._socUsed && r.id !== this._socUsed && ["ok", "alt", "user"].includes(r.how) && !this._busy) this._load(true);
    if (this._bydMissHtml() !== this._bydM) this._render();
  }
  // Hinweis „Ladestand fehlt“: nur Admins, nur wenn byd_hvs Module liefert und die Registry nicht gerade lädt
  _bydMissHtml() {
    const h = this._hass;
    if (!h || !h.user || !h.user.is_admin || !AB_BYD.live(h, this._config) || AB_BYD.wait(this._bydDoneF())) return "";
    // im Fenster der Akku-Zellen-Karte nicht: Die nennt fehlende Werte schon unter ihren Kacheln
    const host = this.getRootNode && this.getRootNode().host;
    if (host && host.localName === "akku-zellen-card") return "";
    const r = this._bydR("state_of_charge");
    if (!["dis", "unav", "miss"].includes(r.how)) return "";
    const w = r.how === "dis" ? "byd.miss_dis" : r.user ? "byd.miss_user" : "byd.miss_id";
    // B-149: unter 2.0 (BYD HVS/HVM Manager) in dessen Anleitung; dort heißt die Fehlersuche im Guide anders
    const zw = ["byd_hvs_manager", "fronius_battery_manager"].some((d) => (h.config && Array.isArray(h.config.components) ? h.config.components : []).includes(d));
    const url = zw ? (this._lng === "de" ? "https://github.com/jdeixi/ha-byd-hvs-hvm-manager/blob/main/docs/anleitung.md#wenn-etwas-nicht-klappt"
      : "https://github.com/jdeixi/ha-byd-hvs-hvm-manager/blob/main/docs/guide.md#if-something-does-not-work")
      : this._lng === "de" ? "https://github.com/jdeixi/ha-byd-hvs-hvm-logger/blob/main/docs/anleitung.md#wenn-etwas-nicht-klappt"
      : "https://github.com/jdeixi/ha-byd-hvs-hvm-logger/blob/main/docs/guide.md#troubleshooting";
    return `<div class="bydmiss">${this._e("byd.miss")} ${this._e(w, { id: r.user ? r.id : r.def, opt: "soc:" })} <a href="${url}" target="_blank" rel="noopener">${this._e("byd.link")}</a></div>`;
  }
  _hasLogger() { return !!this._lgDom(); }
  // Domain der geladenen Begleit-Integration (byd_hvs_logger, in 2.0 byd_hvs_manager bzw. Vorabversionen fronius_battery_manager) oder null
  _lgDom() { return abLgDom(this._hass); }
  // Nennkapazität: capacity_kwh oder Typ × Module × Türme (byd_hvs)
  _nom() {
    const c = this._config;
    if (Number(c.capacity_kwh) > 0) return Number(c.capacity_kwh);
    const B = (k) => this._bydR(k).id, typ = (this._s(B("battery_type")) || {}).state, m = this._v(B("modules")), t = this._v(B("towers")) || 1; // B-119
    return AB_KWH[typ] && m > 0 ? AB_KWH[typ] * m * t : null;
  }
  // Preis an einem Tag (JJJJ-MM-TT): Tariftabelle des Preis-Sensors (Attribut „tarife“), sonst aktueller Preis, sonst Festpreis
  _price(kind, key) {
    const c = this._config, ids = this._ids || {};
    const fix = kind === "imp" ? c.price_import : c.price_export;
    if (fix != null && Number.isFinite(Number(fix))) return Number(fix);
    const ent = kind === "imp" ? c.price_import_entity || ids.priceImpEntity : c.price_export_entity || ids.priceExpEntity;
    const st = this._s(ent), tab = st && st.attributes && Array.isArray(st.attributes.tarife) ? st.attributes.tarife : null;
    if (tab) { const r = tab.find((x) => x.von <= key && key <= x.bis); return r ? Number(r.preis) : null; }
    const jetzt = AB_HP.jetzt(st); // in der Einheit des Sensors (ct/kWh, EUR/MWh) → je kWh
    if (jetzt != null) return jetzt;
    const n = kind === "imp" ? ids.priceImp : ids.priceExp;
    return n != null ? Number(n) : null;
  }
  _tarife(ent) { const st = this._s(ent); return st && st.attributes && Array.isArray(st.attributes.tarife) ? st.attributes.tarife : null; }
  // Bezugs- und Einspeisepreis je Stunde: gemeinsamer Baustein AB_HP (cards/stundenpreis/stundenpreis.js), siehe dort
  _hourlyPlan(ids, exp) {
    const c = this._config, fix = exp ? c.price_export : c.price_import;
    return AB_HP.plan(exp ? ids.gridsE : ids.grids, { fixed: fix != null && Number.isFinite(Number(fix)), entity: (exp ? c.price_export_entity : c.price_import_entity) || null, tarife: (e) => this._tarife(e) });
  }
  _hourPrices(R, hours, val, plan) {
    return AB_HP.prices({ plan, hours: [...hours.keys()], kwh: val, cost: (id) => R.hE && R.hE[id], mean: (id) => R.hM && R.hM[id], meanUnit: R.meanUnit, tz: this._tz, tarife: (e) => this._tarife(e), state: (e) => this._s(e) });
  }

  /* ---------- Daten ---------- */
  async _prefs() {
    // Wer das Energie-Dashboard nie eingerichtet hat, bekommt von Home Assistant einen Fehler statt einer leeren Liste (B-258)
    const prefs = await this._hass.callWS({ type: "energy/get_prefs" }).catch((e) => { if (e && e.code === "not_found") return {}; throw e; });
    const ids = { pv: [], imp: [], exp: [], bin: [], bout: [], priceImp: null, priceExp: null, priceImpEntity: null, priceExpEntity: null, grids: [] };
    for (const s of prefs.energy_sources || []) {
      if (s.type === "solar" && s.stat_energy_from) ids.pv.push(s.stat_energy_from);
      if (s.type === "grid") {
        if (s.stat_energy_from) ids.imp.push(s.stat_energy_from);
        if (s.stat_energy_to) ids.exp.push(s.stat_energy_to);
        (s.flow_from || []).forEach((f) => { ids.imp.push(f.stat_energy_from); if (!ids.priceImpEntity && f.entity_energy_price) ids.priceImpEntity = f.entity_energy_price; if (ids.priceImp == null && f.number_energy_price != null) ids.priceImp = f.number_energy_price; });
        (s.flow_to || []).forEach((f) => { ids.exp.push(f.stat_energy_to); if (!ids.priceExpEntity && f.entity_energy_price) ids.priceExpEntity = f.entity_energy_price; if (ids.priceExp == null && f.number_energy_price != null) ids.priceExp = f.number_energy_price; });
        if (s.entity_energy_price) ids.priceImpEntity = s.entity_energy_price;
        if (s.entity_energy_price_export) ids.priceExpEntity = s.entity_energy_price_export;
        if (s.number_energy_price != null) ids.priceImp = s.number_energy_price;
        if (s.number_energy_price_export != null) ids.priceExp = s.number_energy_price_export;
      }
    }
    ids.grids = AB_HP.grids(prefs); // Bezugszähler mit eigenem Preis und Kosten-Statistik (für den Preis je Stunde)
    ids.gridsE = AB_HP.grids(prefs, true); // Einspeise-Zähler mit Preis und Vergütung
    // Akku-Zähler: battery: der Karte, sonst alle Akkus der Energie-Einstellungen. Ist nur einer der zwei Zähler gewählt, kommt der andere
    // von demselben Akku, nicht von allen. bats: so viele Akkus zählt die Karte zusammen (B-292, wie in Akku-Zellen seit B-290)
    const b = this._config.battery || {}, all = (prefs.energy_sources || []).filter((s) => s.type === "battery");
    const own = all.find((s) => (b.charge && s.stat_energy_to === b.charge) || (b.discharge && s.stat_energy_from === b.discharge)), src = own ? [own] : all;
    ids.bin = b.charge ? [b.charge] : src.map((s) => s.stat_energy_to).filter(Boolean);
    ids.bout = b.discharge ? [b.discharge] : src.map((s) => s.stat_energy_from).filter(Boolean);
    ids.bats = b.charge && b.discharge ? 1 : Math.max(1, new Set(src.map((s) => `${s.stat_energy_to}|${s.stat_energy_from}`)).size);
    ids.none = !(prefs.energy_sources || []).length;
    return ids;
  }
  // Energie-Dashboard noch leer: sagen, was fehlt, und Administratoren hinführen. /config/energy gibt es in jeder Fassung,
  // der Menüweg dorthin hat sich geändert (B-258)
  _noPrefs() {
    const u = this._hass && this._hass.user;
    return `<div class="msg">${this._e("msg.no_prefs")}${!u || u.is_admin ? `<br><a class="elink" href="/config/energy">${this._e("msg.open_energy")}</a>` : ""}</div>`;
  }
  _noBat() { const i = this._ids; return i && i.none && !i.bin.length && !i.bout.length ? this._noPrefs() : `<div class="msg">${this._e("msg.no_battery")}</div>`; }
  _ws(cmd) { return this._hass.callWS(cmd); }
  // Statistik in Abschnitten von 3 Monaten holen (große Antworten brechen sonst ab)
  async _statChunks(ids, period, from, types, units, label) {
    const out = {};
    if (!ids.length) return out;
    const now = Date.now(), steps = [];
    let t = from;
    while (t < now) { const d = new Date(t); const nx = Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 3, 1); steps.push([t, Math.min(nx, now + AB_H)]); t = nx; }
    let i = 0;
    for (const [a, z] of steps) {
      this._prog = this._t("msg.loading_part", { what: this._t(label), i: ++i, n: steps.length }); this._render();
      const r = await this._ws({ type: "recorder/statistics_during_period", start_time: new Date(a).toISOString(), end_time: new Date(z).toISOString(), period, statistic_ids: ids, types, ...(units ? { units } : {}) });
      for (const id of ids) (out[id] = out[id] || []).push(...(r[id] || []));
    }
    return out;
  }
  async _load(quiet) {
    if (this._busy || !this._hass) return;
    this._busy = true;
    this._socUsed = this._ent("soc"); // B-119: mit dieser ID geladen (auch wenn das Laden scheitert) – neu, sobald eine andere gefunden ist
    if (!quiet) { this._err = null; this._render(); }
    try {
      const ids = (this._ids = await this._prefs());
      const socId = this._socUsed, sohId = this._ent("soh");
      const E = { energy: "kWh" };
      // 1) Monatswerte der Akku-Zähler: ab wann gibt es Akku-Energie?
      const bIds = [...ids.bin, ...ids.bout];
      const mon = bIds.length ? await this._ws({ type: "recorder/statistics_during_period", start_time: "2015-01-01T00:00:00Z", period: "month", statistic_ids: bIds, types: ["change"], units: E }) : {};
      let first = null;
      for (const id of [...ids.bin, ...ids.bout]) for (const r of mon[id] || []) if ((r.change || 0) > 0) { first = first == null ? r.start : Math.min(first, r.start); break; }
      // 2) Ladestand: Tageswerte für „Passt?“, SoH je Monat
      const daySoc = await this._ws({ type: "recorder/statistics_during_period", start_time: "2015-01-01T00:00:00Z", period: "day", statistic_ids: [socId], types: ["min", "max", "mean"] });
      let sohM = {};
      try { sohM = await this._ws({ type: "recorder/statistics_during_period", start_time: "2015-01-01T00:00:00Z", period: "month", statistic_ids: [sohId], types: ["mean"] }); } catch (e) { /* ohne SoH */ }
      // 3) Stundenwerte ab dem ersten Akku-Monat (Energie) bzw. der letzten 13 Monate ohne Akku-Zähler
      const from = first != null ? first : Date.now() - 400 * 86400e3;
      // Bezugspreis je Stunde: Kosten-Statistik je Netz-Zähler (stat_cost oder die Kosten-Sensoren, die HA selbst anlegt)
      // kommt mit den Energie-Abfragen mit; Stundenmittel nur von Preis-Sensoren, die Langzeitstatistik haben
      const plan = this._hourlyPlan(ids), planE = this._hourlyPlan(ids, true); // planE: ebenso für die Einspeisung (B-279)
      const prep = async (p) => (p ? AB_HP.prepare((cmd) => this._ws(cmd), p, (e) => this._tarife(e)) : { costIds: [], meanIds: [], meanUnit: {} });
      const A = await prep(plan), B = await prep(planE), meanUnit = { ...A.meanUnit, ...B.meanUnit }, costIds = [...A.costIds, ...B.costIds], meanIds = [...new Set([...A.meanIds, ...B.meanIds])];
      const eIds = [...new Set([...ids.bin, ...ids.bout, ...ids.imp, ...ids.exp, ...ids.pv, ...costIds].filter(Boolean))];
      const hE = await this._statChunks(eIds, "hour", from, ["change"], E, "msg.what_energy");
      const hS = await this._statChunks([socId], "hour", from - 86400e3, ["min", "max", "mean"], null, "msg.what_soc");
      const hM = meanIds.length ? await this._statChunks(meanIds, "hour", from, ["mean"], null, "msg.what_price") : {};
      // 4) gemessene nutzbare Kapazität aus dem Tagesarchiv (Begleit-Integration), wenn vorhanden
      let idx = null;
      if (this._config.archive !== false && this._hasLogger()) { try { idx = await this._hass.callApi("GET", `${this._lgDom()}/archiv/index.json`); } catch (e) { /* ohne Archiv */ } }
      this._D = this._compute({ ids, first, mon, daySoc: daySoc[socId] || [], sohM: sohM[sohId] || [], hE, hS: hS[socId] || [], idx, plan, planE, hM, meanUnit });
      this._err = null;
    } catch (e) {
      console.warn("[akku-bilanz-card]", e);
      if (!this._D) this._err = "msg.error";
    } finally {
      this._loadedAt = Date.now(); this._busy = false; this._prog = "";
      this._render();
      this._bydSee(); // B-119: während des Ladens unter anderer ID gefunden? Dann gleich noch einmal
    }
  }

  _compute(R) {
    const tz = this._tz, c = this._config, ids = R.ids, res = c.reserve;
    const val = (id) => { const m = new Map(); for (const r of R.hE[id] || []) m.set(r.start, Math.max(0, r.change || 0)); return m; };
    const sumOf = (list) => { const maps = list.map(val), out = new Map(); for (const m of maps) for (const [t, v] of m) out.set(t, (out.get(t) || 0) + v); return out; };
    const C = sumOf(ids.bin), Dd = sumOf(ids.bout), I = sumOf(ids.imp), Ex = sumOf(ids.exp), PV = sumOf(ids.pv);
    const hasBat = C.size > 0 || Dd.size > 0, hasGrid = I.size > 0;
    // Stunden mit Akku-Werten (Grundlage aller Energie-Rechnungen)
    const hours = new Map();
    for (const t of [...new Set([...C.keys(), ...Dd.keys()])].sort((a, b) => a - b)) {
      hours.set(t, { c: C.get(t) || 0, d: Dd.get(t) || 0, i: I.get(t) || 0, e: Ex.get(t) || 0, pv: PV.get(t) || 0 });
    }
    const soc = new Map();
    for (const r of R.hS) if (r.min != null && r.max != null) soc.set(r.start, { mn: r.min, mx: r.max, mean: r.mean != null ? r.mean : (r.min + r.max) / 2 });
    const nom = this._nom(), bats = ids.bats || 1;
    // Vollzyklen = Entladung ÷ Nennkapazität geht nur, wenn beides zum selben Akku gehört: Bei mehreren Akkus kennt die Karte nur die Größe des
    // BYD. Es sei denn, capacity_kwh nennt die Größe aller zusammen (B-292)
    const cycOk = bats === 1 || Number(c.capacity_kwh) > 0;
    // Sensor „nutzbare Kapazität“ der Begleit-Integration: über Plattform + translation_key (die Entitäts-ID hängt am Gerätenamen
    // und an der Sprache beim Anlegen), sonst die üblichen IDs
    const d = this._lgDom() || AB_LOGGER, E = this._hass && this._hass.entities ? Object.values(this._hass.entities).find((e) => e.platform === d && e.translation_key === "nutzbare_kapazitaet") : null;
    const nu = (E && this._s(E.entity_id)) || this._s("sensor.byd_hvs_hvm_logger_nutzbare_kapazitat") || this._s(`sensor.${AB_LOGGER}_nutzbare_kapazitat`) || this._s("sensor.byd_hvs_hvm_manager_nutzbare_kapazitat") || this._s("sensor.fronius_battery_manager_nutzbare_kapazitat");
    const soh = this._v(this._ent("soh"));
    const k100 = abKwh100(hours, soc, res) || (nu && Number(nu.attributes.kwh_je_100_soc)) || (nom ? (nom * (soh || 100)) / 100 : null) || 10;
    const mk = (t) => abKey(t, tz).slice(0, 7);
    // je Monat: Energie, Geld, Zwangsnachladungen
    const M = new Map(), get = (k) => { let m = M.get(k); if (!m) M.set(k, (m = { mk: k, c: 0, d: 0, cg: 0, cpv: 0, save: 0, lost: 0, grid: 0, hrs: 0, money: true, zn: 0, znk: 0 })); return m; };
    const f = c.discharge_factor;
    const HP = R.plan ? this._hourPrices(R, hours, val, R.plan) : null, hp = HP && HP.map.size ? HP.map : null;
    const HE = R.planE ? this._hourPrices(R, hours, val, R.planE) : null, he = HE && HE.map.size ? HE.map : null;
    const pExp = (t, day) => (he && he.has(t) ? he.get(t) : this._price("exp", day));
    const pImp = (t, day) => (hp && hp.has(t) ? hp.get(t) : this._price("imp", day));
    for (const [t, x] of hours) {
      const day = abKey(t, tz), m = get(day.slice(0, 7));
      const cg = hasGrid ? abGridCharge(x.c, x.d, x.i, x.e, x.pv) : 0, cpv = x.c - cg;
      m.c += x.c; m.d += x.d; m.cg += cg; m.cpv += cpv; m.hrs++;
      const pb = pImp(t, day), pe = pExp(t, day);
      if (pb == null || (pe == null && cpv > 0)) { m.money = false; continue; }
      m.save += x.d * f * pb; m.lost += cpv * (pe || 0); m.grid += cg * pb;
    }
    const forced = hasGrid ? abForced(hours, soc, res, k100) : [];
    for (const z of forced) { const m = get(mk(z.t)); m.zn += z.n; m.znk += z.kwh; }
    // Wirkungsgrad je Monat, bereinigt um die Änderung des Ladestands (Anfang → Anfang des nächsten Monats)
    const socAt = (ms) => { for (let k = 0; k < 6; k++) { const r = soc.get(ms + k * AB_H); if (r) return r.mean; } return null; };
    for (const m of M.values()) {
      m.full = m.hrs >= abDaysIn(m.mk) * 24 * 0.9;
      const a = socAt(abMidnight(m.mk + "-01", tz)), b = socAt(abMidnight(abNextMonth(m.mk) + "-01", tz));
      m.eta = m.c > 5 && a != null && b != null ? (m.d + ((b - a) / 100) * k100) / m.c : null;
      if (m.eta != null && (m.eta < 0.5 || m.eta > 1.05)) m.eta = null;
      m.cyc = nom && cycOk ? m.d / nom : null;
    }
    // SoH je Monat (Mittel) und gemessene nutzbare Kapazität (Archiv: km je Tag)
    for (const r of R.sohM) if (r.mean != null) { const m = M.get(mk(r.start)); if (m) m.soh = r.mean; else get(mk(r.start)).soh = r.mean; }
    const capM = new Map();
    for (const e of Array.isArray(R.idx) ? R.idx : []) for (const k of e.km || []) {
      if (!e.day || !Number.isFinite(k.e)) continue;
      const key = e.day.slice(0, 7), x = capM.get(key) || { v: [], l: [] };
      (k.k === "l" ? x.l : x.v).push(k.e / 1000); capM.set(key, x);
    }
    for (const [key, x] of capM) { const m = M.get(key) || get(key); const avg = (a) => (a.length ? a.reduce((s, v) => s + v, 0) / a.length : null); m.capV = avg(x.v); m.capL = avg(x.l); }
    // Tage: leer / voll / beides (Ladestand je Tag)
    const days = new Map();
    for (const r of R.daySoc) if (r.min != null && r.max != null) days.set(abKey(r.start + 12 * AB_H, tz), { mn: r.min, mx: r.max });
    const F = new Map();
    for (const [day, x] of days) {
      const k = day.slice(0, 7), m = F.get(k) || { mk: k, n: 0, empty: 0, full: 0, both: 0, hub: 0 };
      const em = x.mn <= c.empty_soc, fu = x.mx >= c.full_soc;
      m.n++; m.empty += em; m.full += fu; m.both += em && fu; m.hub += Math.max(0, x.mx - x.mn); F.set(k, m);
    }
    // Größe: Stundenwerte des letzten Jahres (Hausverbrauch = PV + Bezug + Entladung − Einspeisung − Ladung)
    let sim = null;
    if (hasBat && hasGrid && PV.size) {
      const last = [...hours.keys()].pop(), from = last - 365 * 86400e3, rows = [];
      let cSum = 0, dSum = 0;
      for (const [t, x] of hours) {
        if (t < from) continue;
        const day = abKey(t, tz);
        rows.push({ pv: x.pv, load: Math.max(0, x.pv + x.i + x.d - x.e - x.c), mk: day.slice(0, 7), pb: pImp(t, day), pe: pExp(t, day) });
        cSum += x.c; dSum += x.d;
      }
      if (rows.length >= 24 * 60) {
        const etaAll = [...M.values()].filter((m) => m.eta != null), eta = etaAll.length ? Math.min(0.98, Math.max(0.75, etaAll.reduce((s, m) => s + m.eta * m.c, 0) / etaAll.reduce((s, m) => s + m.c, 0))) : 0.9;
        const cap = (k100 * (100 - res)) / 100;
        sim = { days: rows.length / 24, cap, eta, from: rows.length ? from : null, money: rows.every((r) => r.pb != null),
          runs: AB_SIZES.map((x) => ({ f: x, cap: cap * x, ...abSimulate(rows, cap * x, eta) })) };
      }
    }
    // Lebensdauer laut BMU (byd_hvs) bzw. Summe der Akku-Zähler über alle Monate der Statistik (wie in der Akku-Zellen-Karte)
    const ct = this._v(this._ent("charge_total")), dt = this._v(this._ent("discharge_total"));
    const life = { c: 0, d: 0, from: null }, lmon = new Map(); // lmon: rein/raus je Monat (B-092)
    for (const [k, list] of [["c", ids.bin], ["d", ids.bout]]) for (const id of list) for (const r of (R.mon && R.mon[id]) || []) {
      const v = Math.max(0, r.change || 0), s = typeof r.start === "number" ? r.start : Date.parse(r.start);
      life[k] += v;
      if (v > 0 && isFinite(s)) life.from = life.from == null ? s : Math.min(life.from, s);
      if (isFinite(s)) { const m = lmon.get(s) || { mk: mk(s), c: 0, d: 0 }; m[k] += v; lmon.set(s, m); }
    }
    // B-092: Monate mit mehr raus als rein um mehr als einen vollen Akku – geht in keinem Monat (wie in der Akku-Zellen-Karte). Je weiterem
    // Akku 100 kWh mehr, seine Größe kennt die Karte nicht (B-292)
    const voll = (nom || 30) + 100 * (bats - 1);
    life.months = [...lmon.entries()].sort((a, b) => a[0] - b[0]).map((e) => e[1]).filter((m) => m.d - m.c > voll);
    const tot = [...M.values()].reduce((s, m) => ({ c: s.c + m.c, d: s.d + m.d, zn: s.zn + m.zn, znk: s.znk + m.znk }), { c: 0, d: 0, zn: 0, znk: 0 });
    return { M, F, hasBat, hasGrid, hasPv: PV.size > 0, first: R.first, hourly: hp || he ? { ...(hp ? { costFrom: HP.costFrom, now: HP.now, mean: HP.mean } : {}), ...(he ? { exp: true } : {}) } : null, firstDay: days.size ? [...days.keys()].sort()[0] : null, k100, nom, multi: bats > 1 ? { n: bats, cyc: cycOk } : undefined, soh, sim, forced, tot,
      bmu: ct != null && dt != null && ct > 0 ? { c: ct, d: dt } : null, life: life.c > 0 && life.d > 0 ? { ...life, mk: mk(life.from) } : null, money: [...M.values()].some((m) => m.money && m.hrs) };
  }

  /* ---------- Anzeige ---------- */
  _render() {
    if (!this._config) return;
    const root = this.shadowRoot;
    if (!root.querySelector("ha-card")) {
      root.innerHTML = `<style>${AB_CSS}</style><ha-card><div class="head"><div class="title"></div><div class="tabs" role="tablist"></div></div><div class="body"></div></ha-card>`;
      root.addEventListener("click", (ev) => this._click(ev));
    }
    const ti = root.querySelector(".title");
    ti.textContent = this._config.title === false ? "" : this._config.title || this._t("title");
    ti.hidden = this._config.title === false; // im Fenster der Akku-Zellen-Karte steht der Titel schon im Fensterkopf
    root.querySelector(".tabs").innerHTML = AB_TABS.map(([v, k]) => `<button role="tab" data-tab="${v}" aria-selected="${this._tab === v}">${this._e(k)}</button>`).join("");
    const body = root.querySelector(".body");
    let html;
    if (this._err && !this._D) html = `<div class="msg">${this._e(this._err)}</div>`;
    else if (!this._D) html = `<div class="msg">${this._prog ? abEsc(this._prog) : this._e("msg.loading")}</div>`;
    else html = this._tab === "life" ? this._lifeHtml() : this._tab === "fit" ? this._fitHtml() : this._euroHtml();
    html = (this._bydM = this._bydMissHtml()) + html; // B-119
    if (body.innerHTML !== html) body.innerHTML = html;
  }
  _click(ev) {
    const b = ev.target.closest("[data-tab],[data-per],[data-range]");
    if (!b) return;
    if (b.dataset.tab) this._tab = b.dataset.tab;
    if (b.dataset.per) this._sel.per = b.dataset.per;
    if (b.dataset.range != null) this._sel.range = Number(b.dataset.range);
    this._render();
  }
  _seg(attr, list, cur) { return `<span class="seg">${list.map(([v, l]) => `<button data-${attr}="${v}" aria-pressed="${String(cur) === String(v)}">${abEsc(l)}</button>`).join("")}</span>`; }
  _rangeSeg() { return this._seg("range", AB_RANGES.map((r) => [r, r ? this._t("range.months", { n: r }) : this._t("range.all")]), this._sel.range); }
  _kpis(list) { return `<div class="kpis">${list.map((k) => `<div class="kpi"><span>${abEsc(k.l)}</span><b${k.cls ? ` class="${k.cls}"` : ""}>${abEsc(k.v)}</b>${k.s ? `<small>${abEsc(k.s)}</small>` : ""}</div>`).join("")}</div>`; }
  _legend(items) { return `<div class="legend">${items.map(([col, l, kind]) => `<span><i class="${kind || "sw"}" style="${kind === "dot" ? `background:${col}` : `background:${col}`}"></i>${abEsc(l)}</span>`).join("")}</div>`; }
  // Monate im gewählten Zeitraum (älteste zuerst)
  _months(keys) { const all = [...keys].sort(), r = this._sel.range; return r ? all.slice(-r) : all; }
  // Balkendiagramm: cats [{label, tip, v: {key: Wert}}], layers [{key, col, neg}] (gestapelt nach oben bzw. unten),
  // dots [{key, col}] Punkte, top: Text über dem Balken
  _bars(cats, layers, opts = {}) {
    if (!cats.length) return "";
    const W = Math.round(Math.min(900, Math.max(300, (this._w || this.clientWidth || 900) - 28))), H = opts.h || (W < 520 ? 180 : 220);
    const pl = W < 520 ? 36 : 46, pr = 6, pt = 14, pb = 22, w = W - pl - pr, h = H - pt - pb;
    let hi = 0, lo = 0;
    for (const c of cats) {
      let up = 0, dn = 0;
      for (const l of layers) { const v = c.v[l.key] || 0; if (l.neg) dn -= Math.abs(v); else up = opts.group ? Math.max(up, v) : up + v; }
      for (const d of opts.dots || []) { const v = c.v[d.key]; if (v != null) { hi = Math.max(hi, v); lo = Math.min(lo, v); } }
      hi = Math.max(hi, up); lo = Math.min(lo, dn);
    }
    if (hi === lo) hi = lo + 1;
    const step = abNice((hi - lo) / 5);
    hi = Math.ceil(hi / step) * step; lo = Math.floor(lo / step) * step;
    const Y = (v) => pt + ((hi - v) / (hi - lo)) * h, bw = w / cats.length, gap = Math.min(6, bw * 0.25);
    let g = "";
    for (let v = lo; v <= hi + step / 2; v += step) {
      const y = Y(v).toFixed(1), z = Math.abs(v) < step / 2;
      g += `<line x1="${pl}" x2="${W - pr}" y1="${y}" y2="${y}" class="${z ? "zero" : "grid"}"/><text x="${pl - 5}" y="${(Y(v) + 3.5).toFixed(1)}" text-anchor="end" class="ax">${this._n(v, step < 1 ? 1 : 0)}</text>`;
    }
    const every = Math.ceil(cats.length / (opts.narrow ? 8 : 14));
    let b = "";
    cats.forEach((c, i) => {
      const x0 = pl + i * bw + gap / 2, bwi = bw - gap;
      let up = 0, dn = 0, parts = "";
      layers.forEach((l, li) => {
        const v = Math.abs(c.v[l.key] || 0);
        if (!v) return;
        if (opts.group) { // nebeneinander statt gestapelt
          const sw = bwi / layers.length, xs = x0 + li * sw;
          parts += `<rect x="${xs.toFixed(1)}" y="${Y(v).toFixed(1)}" width="${Math.max(1, sw - 1).toFixed(1)}" height="${(Y(0) - Y(v)).toFixed(1)}" fill="${l.col}"${l.alpha ? ` fill-opacity="${l.alpha}"` : ""}/>`;
          up = Math.max(up, v); return;
        }
        if (l.neg) { parts += `<rect x="${x0.toFixed(1)}" y="${Y(dn).toFixed(1)}" width="${bwi.toFixed(1)}" height="${(Y(dn - v) - Y(dn)).toFixed(1)}" fill="${l.col}"/>`; dn -= v; }
        else { parts += `<rect x="${x0.toFixed(1)}" y="${Y(up + v).toFixed(1)}" width="${bwi.toFixed(1)}" height="${(Y(up) - Y(up + v)).toFixed(1)}" fill="${l.col}"${l.alpha ? ` fill-opacity="${l.alpha}"` : ""}/>`; up += v; }
      });
      for (const d of opts.dots || []) { const v = c.v[d.key]; if (v != null) parts += `<circle cx="${(x0 + bwi / 2).toFixed(1)}" cy="${Y(v).toFixed(1)}" r="3.6" fill="${d.col}" stroke="var(--card-background-color,#fff)" stroke-width="1.2"/>`; }
      if (c.top) parts += `<text x="${(x0 + bwi / 2).toFixed(1)}" y="${(Y(up) - 4).toFixed(1)}" text-anchor="middle" class="topt">${abEsc(c.top)}</text>`;
      const lab = i % every === 0 || i === cats.length - 1 ? `<text x="${(x0 + bwi / 2).toFixed(1)}" y="${H - 6}" text-anchor="middle" class="ax">${abEsc(c.label)}</text>` : "";
      b += `<g><title>${abEsc(c.tip)}</title><rect x="${(pl + i * bw).toFixed(1)}" y="${pt}" width="${bw.toFixed(1)}" height="${h}" fill="transparent"/>${parts}${lab}</g>`;
    });
    return `<div class="chart"><svg viewBox="0 0 ${W} ${H}" xmlns="http://www.w3.org/2000/svg">${g}${b}</svg></div>`;
  }
  _table(head, rows) { return `<div class="tx"><table><tr>${head.map((h) => `<th>${abEsc(h)}</th>`).join("")}</tr>${rows.join("")}</table></div>`; }
  _note(t) { return `<div class="note">${abEsc(t)}</div>`; }

  /* ---------- Reiter € ---------- */
  _euroHtml() {
    const D = this._D;
    if (!D.hasBat) return this._noBat();
    if (!D.money) return `<div class="msg">${this._e("msg.no_price")}</div>`;
    const ms = [...D.M.values()].filter((m) => m.hrs).sort((a, b) => (a.mk < b.mk ? -1 : 1));
    const bal = (m) => m.save - m.lost - m.grid;
    const per = this._sel.per === "y" ? "y" : "m";
    let rows = ms;
    if (per === "y") {
      const Y = new Map();
      for (const m of ms) { const y = m.mk.slice(0, 4), a = Y.get(y) || { mk: y, c: 0, d: 0, cg: 0, cpv: 0, save: 0, lost: 0, grid: 0, n: 0, full: true }; for (const k of ["c", "d", "cg", "cpv", "save", "lost", "grid"]) a[k] += m[k]; a.n++; a.full = a.full && m.full; Y.set(y, a); }
      rows = [...Y.values()];
    } else { const keep = new Set(this._months(ms.map((m) => m.mk))); rows = ms.filter((m) => keep.has(m.mk)); }
    const label = (r) => (per === "y" ? r.mk : this._mLabel(r.mk, true));
    const cats = rows.map((r) => ({ label: per === "y" ? r.mk : this._mLabel(r.mk), v: { save: r.save, lost: r.lost, grid: r.grid, net: bal(r) },
      tip: this._t("eur.tip", { p: label(r), save: this._eur(r.save), lost: this._eur(r.lost), grid: this._eur(r.grid), net: this._eur(bal(r)) }) }));
    const yNow = String(new Date().getFullYear()), cy = ms.filter((m) => m.mk.startsWith(yNow)), sum = (a, f) => a.reduce((s, m) => s + f(m), 0);
    const total = sum(ms, bal), first = ms[0];
    const kp = this._kpis([
      { l: this._t("eur.k_year", { y: yNow }), v: this._eur(sum(cy, bal), 0), cls: sum(cy, bal) < 0 ? "neg" : "" },
      { l: this._t("eur.k_total"), v: this._eur(total, 0), s: this._t("eur.since", { d: this._mLabel(first.mk, true) }) },
      { l: this._t("eur.k_save"), v: this._eur(sum(ms, (m) => m.save), 0), s: this._kwh(sum(ms, (m) => m.d)) },
      { l: this._t("eur.k_grid"), v: this._kwh(sum(ms, (m) => m.cg)), s: this._eur(sum(ms, (m) => m.grid), 0) },
    ]);
    const ctl = `<div class="ctl">${this._seg("per", [["m", this._t("per.months")], ["y", this._t("per.years")]], per)}${per === "m" ? this._rangeSeg() : ""}</div>`;
    const chart = this._bars(cats, [{ key: "save", col: AB_COL.save }, { key: "lost", col: AB_COL.lost, neg: true }, { key: "grid", col: AB_COL.grid, neg: true }],
      { dots: [{ key: "net", col: "var(--primary-text-color)" }], narrow: this.clientWidth && this.clientWidth < 520 });
    const leg = this._legend([[AB_COL.save, this._t("eur.l_save")], [AB_COL.lost, this._t("eur.l_lost")], [AB_COL.grid, this._t("eur.l_grid")], ["var(--primary-text-color)", this._t("eur.l_net"), "dot"]]);
    const tr = [...rows].reverse().map((r) => `<tr><th>${abEsc(label(r))}${r.full === false ? "*" : ""}</th><td>${this._n(r.d, 0)}</td><td>${this._eur(r.save)}</td><td>${this._n(r.cpv, 0)}</td><td>${this._eur(r.lost)}</td><td>${this._n(r.cg, 1)}</td><td>${this._eur(r.grid)}</td><td class="${bal(r) < 0 ? "neg" : ""}"><b>${this._eur(bal(r))}</b></td></tr>`);
    const tab = this._table([per === "y" ? this._t("col.year") : this._t("col.month"), this._t("col.dis_kwh"), this._t("col.save"), this._t("col.pv_kwh"), this._t("col.lost"), this._t("col.grid_kwh"), this._t("col.grid_eur"), this._t("col.net")], tr);
    const H = D.hourly, notes = [this._t(!H ? "eur.note" : H.exp ? "eur.note_hours" : "eur.note_hourly", { d: this._dLabel(D.first) })];
    if (H && H.costFrom != null) notes.push(this._t("eur.note_cost", { d: this._dLabel(H.costFrom) }));
    if (H && H.mean) notes.push(this._t("eur.note_mean"));
    if (H && H.now) notes.push(this._t("eur.note_now"));
    if (H && H.exp) notes.push(this._t("eur.note_exp"));
    if (D.multi) notes.push(this._t("multi.note", { n: D.multi.n }));
    notes.push(this._config.discharge_factor < 1 ? this._t("eur.note_factor", { f: this._n(this._config.discharge_factor * 100) }) : this._t("eur.note_dc"));
    if (rows.some((r) => r.full === false)) notes.push(this._t("note.partial"));
    return `${kp}${ctl}${chart}${leg}${tab}${notes.map((t) => this._note(t)).join("")}`;
  }

  /* ---------- Reiter Lebenslauf ---------- */
  _lifeHtml() {
    const D = this._D;
    const ms = [...D.M.values()].filter((m) => m.hrs || m.soh != null || m.capV != null).sort((a, b) => (a.mk < b.mk ? -1 : 1));
    const kp = [], useE = this._config.totals !== "bmu" && D.life;
    let overNote = "";
    const X = D.multi || { n: 1, cyc: true }, multi = D.multi ? this._t("multi.sub", { n: X.n }) : "", mit = (s) => (multi ? `${s} · ${multi}` : s);
    // Vollzyklen: bei mehreren Akkus die BMU (nur der BYD), sonst „–“ statt einer falschen Zahl
    const cyc = (d) => (X.cyc ? { l: this._t("life.k_cyc"), v: this._n(d / D.nom), s: this._t("life.cyc_sub", { k: this._n(D.nom, 1) }) }
      : D.bmu ? { l: this._t("life.k_cyc"), v: this._n(D.bmu.d / D.nom), s: this._t("life.cyc_sub_bmu", { k: this._n(D.nom, 1) }) } : { l: this._t("life.k_cyc"), v: "–", s: multi });
    if (useE) {
      const since = mit(this._t("eur.since", { d: this._mLabel(D.life.mk, true) }));
      kp.push({ l: this._t("life.k_in"), v: this._kwh(D.life.c), s: since }, { l: this._t("life.k_out"), v: this._kwh(D.life.d), s: since });
      if (D.nom) kp.push(cyc(D.life.d));
      // B-090: mehr raus als rein – kein Wirkungsgrad über 100 %, sondern „–“ und ein Hinweis (wie in der Akku-Zellen-Karte):
      // erklärt ein zu Beginn voller Akku das Mehr (raus − 97 % von rein ≤ Nennkapazität), "young", sonst stimmt die
      // Statistik nicht ("bad")
      // B-092: Monate mit mehr raus als rein um mehr als einen vollen Akku → Wert bleibt (gelb), der Hinweis nennt sie
      const L = D.life, M = L.months || [];
      let over = L.d <= L.c ? null : L.d - 0.97 * L.c > (D.nom || 30) + 100 * (X.n - 1) ? "bad" : "young";
      if (over === "young" && M.length) over = "bad";
      kp.push(over ? { l: this._t("life.k_eta"), v: "–", s: this._t(`life.eta_${over}_sub`), cls: over === "bad" ? "warn" : "" }
        : { l: this._t("life.k_eta"), v: this._pct((100 * L.d) / L.c, 1), s: M.length ? this._t("life.eta_bad_sub") : multi || this._t("life.eta_sub_e"), cls: M.length ? "warn" : "" });
      if (over) overNote = this._t(`life.note_eta_${over}`, { d: this._mLabel(L.mk, true), c: this._n(L.c), o: this._n(L.d) });
      if (M.length) {
        const list = M.map((m) => this._mLabel(m.mk, true)).join(", ");
        const xc = L.c - M.reduce((a, m) => a + m.c, 0), xd = L.d - M.reduce((a, m) => a + m.d, 0);
        overNote = [overNote || this._t("life.k_eta") + " – " + this._t("life.eta_bad_sub") + ":", this._t("life.note_months", { list }),
          ...(over ? [] : [this._t("life.note_months_ok", { eta: xc > 0 && xd > 0 ? this._pct((100 * xd) / xc, 1) : "–" })])].join(" ");
      }
    } else if (D.bmu) {
      kp.push({ l: this._t("life.k_in"), v: this._kwh(D.bmu.c), s: this._t("life.bmu") }, { l: this._t("life.k_out"), v: this._kwh(D.bmu.d), s: this._t("life.bmu") });
      if (D.nom) kp.push({ l: this._t("life.k_cyc"), v: this._n(D.bmu.d / D.nom), s: this._t("life.cyc_sub", { k: this._n(D.nom, 1) }) });
      kp.push({ l: this._t("life.k_eta"), v: this._pct((100 * D.bmu.d) / D.bmu.c, 1), s: this._t("life.eta_sub") });
    } else if (D.hasBat) {
      const since = mit(this._t("eur.since", { d: this._mLabel(ms[0].mk, true) }));
      kp.push({ l: this._t("life.k_in"), v: this._kwh(D.tot.c), s: since }, { l: this._t("life.k_out"), v: this._kwh(D.tot.d), s: since });
      if (D.nom) kp.push(cyc(D.tot.d));
    }
    if (D.soh != null) kp.push({ l: this._t("life.k_soh"), v: this._pct(D.soh) });
    if (D.hasBat && D.hasGrid) kp.push({ l: this._t("life.k_forced"), v: this._n(D.tot.zn), s: this._t("life.forced_sub", { d: this._mLabel(ms.find((m) => m.hrs).mk, true), k: this._n(D.tot.znk, 1) }) });
    if (!ms.length && !kp.length) return this._noBat();
    const keep = new Set(this._months(ms.map((m) => m.mk))), rows = ms.filter((m) => keep.has(m.mk));
    const cats = rows.map((m) => ({ label: this._mLabel(m.mk), v: { cyc: m.cyc || 0 }, top: m.zn ? `${m.zn}×` : "",
      tip: this._t("life.tip", { p: this._mLabel(m.mk, true), c: this._n(m.cyc, 1), eta: m.eta != null ? this._pct(100 * m.eta, 1) : "–", zn: m.zn }) }));
    const chart = D.nom && rows.some((m) => m.cyc) ? `<div class="cap">${this._e("life.chart")}</div>${this._bars(cats, [{ key: "cyc", col: AB_COL.cyc }], { narrow: this.clientWidth && this.clientWidth < 520 })}${this._legend([[AB_COL.cyc, this._t("life.l_cyc")], [AB_COL.grid, this._t("life.l_forced"), "txt"]])}` : "";
    const cap = (m) => (m.capV != null || m.capL != null ? `${m.capV != null ? this._n(m.capV, 1) : "–"} / ${m.capL != null ? this._n(m.capL, 1) : "–"}` : "–");
    const tr = [...rows].reverse().map((m) => `<tr><th>${abEsc(this._mLabel(m.mk, true))}${m.hrs && !m.full ? "*" : ""}</th><td>${m.cyc != null && m.hrs ? this._n(m.cyc, 1) : "–"}</td><td>${m.hrs ? this._n(m.c, 0) : "–"}</td><td>${m.hrs ? this._n(m.d, 0) : "–"}</td><td>${m.eta != null ? this._pct(100 * m.eta, 1) : "–"}</td><td>${cap(m)}</td><td>${m.soh != null ? this._pct(m.soh) : "–"}</td><td>${m.hrs && D.hasGrid ? (m.zn ? `${m.zn} · ${this._n(m.znk, 1)} kWh` : "0") : "–"}</td></tr>`);
    const tab = this._table([this._t("col.month"), this._t("col.cycles"), this._t("col.in_kwh"), this._t("col.out_kwh"), this._t("col.eta"), this._t("col.cap"), this._t("col.soh"), this._t("col.forced")], tr);
    const notes = [...(overNote ? [overNote] : []), ...(multi ? [this._t("multi.note", { n: X.n }), this._t(X.cyc || !D.nom ? "multi.how" : "multi.cyc")] : []), this._t(useE ? "life.note_eta_e" : "life.note_eta", { k: this._n(D.k100, 1) }), this._t("life.note_forced", { r: this._n(this._config.reserve, 1) })];
    if (useE && D.bmu) notes.push(this._t("life.note_bmu_e", { c: this._n(D.bmu.c), d: this._n(D.bmu.d), eta: this._pct((100 * D.bmu.d) / D.bmu.c, 1) }));
    else if (D.bmu) notes.push(this._t("life.note_bmu"));
    if (rows.some((m) => m.capV != null || m.capL != null)) notes.push(this._t("life.note_cap"));
    if (rows.some((m) => m.hrs && !m.full)) notes.push(this._t("note.partial"));
    return `${this._kpis(kp)}<div class="ctl">${this._rangeSeg()}</div>${chart}${tab}${notes.map((t) => this._note(t)).join("")}`;
  }

  /* ---------- Reiter Passt? ---------- */
  _fitHtml() {
    const D = this._D, c = this._config;
    const fs = [...D.F.values()].sort((a, b) => (a.mk < b.mk ? -1 : 1));
    if (!fs.length) return `<div class="msg">${this._e("msg.no_soc")}</div>`;
    const keep = new Set(this._months(fs.map((m) => m.mk))), rows = fs.filter((m) => keep.has(m.mk));
    const y = fs.slice(-12), s = (k) => y.reduce((a, m) => a + m[k], 0), n = s("n");
    const kp = this._kpis([
      { l: this._t("fit.k_empty"), v: this._n(s("empty")), s: this._t("fit.of_days", { n }) },
      { l: this._t("fit.k_full"), v: this._n(s("full")), s: this._t("fit.of_days", { n }) },
      { l: this._t("fit.k_both"), v: this._n(s("both")), s: this._t("fit.both_sub") },
      { l: this._t("fit.k_hub"), v: this._pct(s("hub") / n), s: this._t("fit.hub_sub", { k: this._n((s("hub") / n / 100) * D.k100, 1) }) },
    ]);
    const cats = rows.map((m) => ({ label: this._mLabel(m.mk), v: { empty: m.empty, full: m.full }, top: m.both ? String(m.both) : "",
      tip: this._t("fit.tip", { p: this._mLabel(m.mk, true), n: m.n, e: m.empty, f: m.full, b: m.both, h: this._n(m.hub / m.n) }) }));
    const chart = this._bars(cats, [{ key: "empty", col: AB_COL.empty }, { key: "full", col: AB_COL.full }], { group: true, narrow: this.clientWidth && this.clientWidth < 520 });
    const leg = this._legend([[AB_COL.empty, this._t("fit.l_empty", { v: this._n(c.empty_soc, 1) })], [AB_COL.full, this._t("fit.l_full", { v: this._n(c.full_soc, 1) })], [AB_COL.both, this._t("fit.l_both"), "txt"]]);
    // Rechnung mit anderer Größe
    let simH = "";
    const S = D.sim;
    if (S) {
      const base = S.runs.find((r) => r.f === 1), yr = 365 / S.days;
      const tr = S.runs.map((r) => {
        const di = (r.imp - base.imp) * yr, dc = (r.cost - base.cost) * yr;
        const name = r.f === 0 ? this._t("fit.s_none") : r.f === 1 ? this._t("fit.s_now") : this._t("fit.s_pct", { p: (r.f > 1 ? "+" : "−") + this._n(Math.abs(r.f - 1) * 100) });
        return `<tr${r.f === 1 ? ' class="cur"' : ""}><th>${abEsc(name)}</th><td>${this._n(r.cap, 1)} kWh</td><td>${this._n(r.imp * yr, 0)} kWh</td><td>${r.f === 1 ? "–" : (di > 0 ? "+" : "−") + this._n(Math.abs(di), 0) + " kWh"}</td><td>${r.f === 1 || !S.money ? "–" : (dc > 0 ? "+" : "−") + this._eur(Math.abs(dc), 0)}</td></tr>`;
      });
      const up = S.runs.find((r) => r.f === 1.5), dn = S.runs.find((r) => r.f === 0.5);
      const gain = (base.cost - up.cost) * yr, loss = (dn.cost - base.cost) * yr;
      // abnehmender Nutzen: bringen 50 % mehr deutlich weniger als die zweite Hälfte der jetzigen Größe, passt sie
      const verdict = S.money && loss > 0 ? this._t(gain < 0.5 * loss ? "fit.v_ok" : "fit.v_more", { g: this._eur(gain, 0), l: this._eur(loss, 0) }) : "";
      simH = `<div class="cap">${this._e("fit.sim_h", { n: Math.round(S.days) })}</div>${verdict ? `<div class="verdict">${abEsc(verdict)}</div>` : ""}${this._table([this._t("fit.c_size"), this._t("fit.c_cap"), this._t("fit.c_imp"), this._t("fit.c_dimp"), this._t("fit.c_deur")], tr)}${this._note(this._t("fit.sim_note", { eta: this._n(S.eta * 100), k: this._n(S.cap, 1) }))}`;
    } else if (D.hasBat) simH = this._note(this._t("fit.sim_none"));
    const tr2 = [...rows].reverse().map((m) => `<tr><th>${abEsc(this._mLabel(m.mk, true))}</th><td>${m.n}</td><td>${m.empty}</td><td>${m.full}</td><td>${m.both}</td><td>${this._pct(m.hub / m.n)}</td><td>${this._pct(100 - m.hub / m.n)}</td></tr>`);
    const tab = this._table([this._t("col.month"), this._t("col.days"), this._t("col.empty"), this._t("col.full"), this._t("col.both"), this._t("col.hub"), this._t("col.unused")], tr2);
    return `${kp}<div class="ctl">${this._rangeSeg()}</div>${chart}${leg}${simH}<div class="cap">${this._e("fit.tab_h")}</div>${tab}${D.multi ? this._note(this._t("multi.note", { n: D.multi.n })) : ""}${this._note(this._t("fit.note", { d: D.firstDay ? this._dLabel(abMidnight(D.firstDay, this._tz)) : "–" }))}`;
  }
}

const AB_CSS = `
:host { display: block; }
ha-card { display: block; padding: 12px 14px 12px; overflow: hidden; container-type: inline-size; }
.head { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 10px; }
.title { font-size: 16px; font-weight: 500; color: var(--primary-text-color); margin: 0 2px; }
.title[hidden] { display: none; }
.head:has(.title[hidden]) { justify-content: flex-end; }
.tabs, .seg { display: inline-flex; padding: 2px; border-radius: 10px; background: rgba(127,127,127,.1); }
.tabs button, .seg button { font: inherit; color: var(--secondary-text-color); background: none; border: 0; cursor: pointer; padding: 5px 11px; border-radius: 8px; font-size: 13px; }
.seg button { padding: 3px 9px; font-size: 12px; }
.tabs button[aria-selected=true], .seg button[aria-pressed=true] { background: var(--card-background-color); color: var(--primary-text-color); box-shadow: 0 1px 2px rgba(0,0,0,.15); }
button:focus-visible { outline: 2px solid var(--primary-color, #03a9f4); outline-offset: 1px; }
.ctl { display: flex; flex-wrap: wrap; gap: 8px; margin: 8px 0 6px; }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: 1px; background: var(--divider-color, rgba(127,127,127,.2)); border: 1px solid var(--divider-color, rgba(127,127,127,.2)); border-radius: 10px; overflow: hidden; margin-bottom: 6px; }
.kpi { background: var(--card-background-color); padding: 7px 10px; display: flex; flex-direction: column; gap: 1px; min-width: 0; }
.kpi span, .kpi small { font-size: 11.5px; color: var(--secondary-text-color); text-wrap: balance; }
.kpi small { font-size: 11px; }
.kpi b { font-size: 15px; font-weight: 500; color: var(--primary-text-color); font-variant-numeric: tabular-nums; white-space: nowrap; }
.kpi b.warn { color: var(--warning-color, #db8b00); }
.neg, b.neg { color: var(--error-color, #db4437); }
.chart svg { display: block; width: 100%; height: auto; }
text.ax { font-size: 10.5px; fill: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
text.topt { font-size: 10px; fill: ${AB_COL.grid}; font-weight: 600; }
line.grid { stroke: var(--divider-color, rgba(127,127,127,.2)); stroke-width: 1; }
line.zero { stroke: var(--secondary-text-color); stroke-width: 1; opacity: .6; }
.legend { display: flex; flex-wrap: wrap; gap: 4px 14px; font-size: 12px; color: var(--secondary-text-color); margin: 4px 0 10px; }
.legend span { display: inline-flex; align-items: center; gap: 6px; }
.legend i.sw { width: 11px; height: 11px; border-radius: 3px; display: inline-block; }
.legend i.dot { width: 9px; height: 9px; border-radius: 50%; display: inline-block; }
.legend i.txt { width: 11px; height: 11px; display: inline-block; background: none !important; }
.legend i.txt::before { content: "3×"; font-style: normal; font-size: 10px; font-weight: 600; color: ${AB_COL.grid}; }
.cap { font-size: 12px; color: var(--secondary-text-color); margin: 10px 0 2px; }
.verdict { font-size: 13.5px; color: var(--primary-text-color); margin: 4px 0 6px; line-height: 1.45; }
.tx { max-width: 100%; overflow-x: auto; margin: 4px 0 6px; }
table { border-collapse: collapse; font-size: 12.5px; font-variant-numeric: tabular-nums; }
th, td { padding: 3px 9px; text-align: right; white-space: nowrap; border-bottom: 1px solid var(--divider-color, rgba(127,127,127,.15)); }
th:first-child { text-align: left; font-weight: 500; }
tr:first-child th { font-size: 11.5px; font-weight: 500; color: var(--secondary-text-color); text-align: right; white-space: normal; vertical-align: bottom; }
tr:first-child th:first-child { text-align: left; }
tr.cur th, tr.cur td { font-weight: 600; }
td b { font-weight: 600; }
.bydmiss { margin: 0 0 10px; padding: 8px 10px; border-radius: 8px; font-size: 12.5px; line-height: 1.4; color: var(--primary-text-color); background: color-mix(in srgb, var(--warning-color, #d68b00) 14%, transparent); border: 1px solid color-mix(in srgb, var(--warning-color, #d68b00) 45%, transparent); overflow-wrap: anywhere; }
.bydmiss a { color: var(--primary-color, #03a9f4); white-space: nowrap; }
.note { font-size: 11.5px; color: var(--secondary-text-color); margin-top: 6px; line-height: 1.45; }
.msg { padding: 50px 0; text-align: center; color: var(--secondary-text-color); font-size: 14px; }
.msg a.elink { display: inline-block; margin-top: 4px; padding: 12px; color: var(--primary-color); font-weight: 500; text-decoration: none; }
.msg a.elink:hover, .msg a.elink:focus-visible { text-decoration: underline; }
`;

// B-110: laufende Fassung melden (Fenster „Paket“ in Akku-Zellen). Die zuerst geladene Fassung definiert die Karte und
// trägt sich als v ein; jede weitere Kopie (zweite Ressource, alte Datei) kommt nur in die Liste alle.
try { const K = (globalThis.HA_BYD_KARTEN = globalThis.HA_BYD_KARTEN || {}), e = (K["akku-bilanz"] = K["akku-bilanz"] || { alle: [] }); e.alle.push(AB_VERSION); if (!customElements.get("akku-bilanz-card")) { e.v = AB_VERSION; } } catch (e) { /* ohne globalThis/customElements */ }
if (!customElements.get("akku-bilanz-card")) {
  customElements.define("akku-bilanz-card", AkkuBilanzCard);
  window.customCards = window.customCards || [];
  const pl = ((I) => { try { let l = ""; try { l = JSON.parse(localStorage.getItem("selectedLanguage") || '""') || ""; } catch (e) { l = ""; } l = String(l || navigator.language || "en").toLowerCase().split(/[-_]/)[0]; return I[l] ? l : "en"; } catch (e) { return "en"; } })(AB_I18N); // Kartenauswahl in der Sprache von HA (gespeichert, sonst Browser) – hass gibt es hier noch nicht
  window.customCards.push({ type: "akku-bilanz-card", name: abT(pl, "card.name"), description: abT(pl, "card.desc"), preview: false });
  console.info(`%c AKKU-BILANZ-CARD %c ${AB_VERSION} `, "background:#14A38B;color:#fff;font-weight:600", "background:#333;color:#fff");
}
