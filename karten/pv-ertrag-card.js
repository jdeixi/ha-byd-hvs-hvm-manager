/*
 * PV-Ertrag gegen Einstrahlung – bringt eine Dachfläche bei gleicher Sonne weniger als vor einem Jahr (Schmutz, Schnee, Schatten, Ausfall)?
 * type: custom:pv-ertrag-card   (ohne weitere Angaben: Die Karte sucht den Strahlungssensor und die Flächen selbst)
 *
 *   Satz     Ausbeute des letzten ganzen Monats je Fläche, daneben das Vorjahr
 *   Monate   die letzten 13 Monate: Ausbeute gegen denselben Monat im Vorjahr (Diagramm und Tabelle)
 *   Tage     die letzten 14 ganzen Tage: Ertrag, Soll (aus dem Vorjahr) und Prozent vom Soll
 * Ausbeute = Ertrag ÷ kWp ÷ Einstrahlung (ohne kWp: Ertrag ÷ Einstrahlung), für Zeiträume immer Summe ÷ Summe, nie das Mittel der
 * Tageswerte. Gibt es noch keine Werte aus dem Vorjahr, fehlen die Spalten dazu, und die Karte sagt, ab wann der Vergleich kommt.
 *
 * Woher die Werte kommen – was im YAML oder im Formular steht, hat immer Vorrang:
 *   Einstrahlung   Sensoren mit device_class irradiance, W/m² und state_class measurement; höchstens vier werden geladen, genommen wird
 *                  der mit den meisten Tagen Statistik.
 *   Flächen        jede Solar-Quelle aus dem Energie-Dashboard (energy/get_prefs), höchstens sechs.
 *
 * Einstellungen (alle freiwillig):
 *   radiation: sensor.x            Einstrahlung in W/m²
 *   radiation_name: Text           Name dieser Quelle; ohne Angabe „Einstrahlung“, bei einem selbst gefundenen Sensor dessen Name
 *   radiation_alt: sensor.y | { entity, name }   zweite Quelle zum Umschalten (die Wahl merkt sich der Browser)
 *   planes: [{ stat, name, kwp, since, hint }]
 *       stat   Statistik des Ertrags (Zähler in kWh)      name   Name der Fläche, sonst „Fläche 1“ …
 *       kwp    Modulleistung der Fläche                   since  JJJJ-MM-TT; Erträge davor zählen nicht
 *       hint   kleiner Text neben dem Namen über dem Diagramm
 *   bright_kwh: 1.0                ab so viel kWh/m² ist ein Tag hell genug für den Vergleich
 *   warn_percent: 60               helle Tage unter so viel Prozent vom Soll werden hervorgehoben
 *   title: Text                    Titelzeile, ohne Angabe keine
 *   language: auto | de | en
 *   notes: Text | [Text, …]        eigene Hinweise unter der Erklärung (nur YAML)
 *   check: sensor.z                Warnzeile oben mit dem Text aus dessen Attribut „warnung“ (nur YAML)
 *   debug_now: Zeitpunkt           nur zum Prüfen: die Karte rechnet so, als wäre jetzt dieser Zeitpunkt (nur YAML)
 *
 * Die Karte liest nur (Energie-Einstellungen und Langzeit-Statistik) und schaltet nichts. Die Rechenfunktionen stehen ohne DOM im
 * Abschnitt „Rechnen“; tests/pv_ertrag_test.mjs prüft sie. Keine Abhängigkeiten, keine Zugriffe nach außen.
 */
const PVE_VERSION = "0.1.0";

/* ---------- Texte ---------- Deutsch und Englisch; jede andere Sprache von Home Assistant bekommt Englisch. Nur reiner Text, kein HTML. */
const PVE_T = {
  de: {
    "card.name": "PV-Ertrag gegen Einstrahlung", "card.desc": "Ausbeute je Dachfläche, verglichen mit der gemessenen Einstrahlung und dem Vorjahr. Findet Sensor und Flächen selbst.",
    "plane": "Fläche {n}", "rad": "Einstrahlung", "rad2": "Zweite Quelle",
    "load": "Die Statistik wird geladen …", "load.err": "Die Statistik lässt sich gerade nicht laden ({e}). Die Karte versucht es in fünf Minuten wieder.", "load.no": "keine Antwort",
    "err.draw": "Fehler beim Aufbau der Karte.", "err.obj": "{k}: hier gehören Einstellungen in Klammern hin", "err.planes": "planes: hier gehört eine Liste von Flächen hin, jede mit stat",
    "err.stat": "planes[{i}]: stat (Statistik des Ertrags) angeben", "err.kwp": "planes[{i}]: kwp als Zahl über 0 angeben oder weglassen", "err.since": "planes[{i}]: since als JJJJ-MM-TT angeben", "err.rad": "{k}: hier gehört ein Sensor hin, z. B. sensor.…",
    "src.one": "Einstrahlung: {n}, {h}", "src.of": "Einstrahlung von", "src.aria": "Quelle der Einstrahlung", "src.none": "keine Statistik", "src.open": "Werte seit mindestens {d}", "src.since": "Werte ab {d}",
    "e.miss": "Zu wenig Daten: In der Langzeit-Statistik fehlt {l}.", "e.none": "Zu wenig Daten: Es gibt noch keinen ganzen Tag, an dem Ertrag und Einstrahlung vorliegen.",
    "e.soon": "Die ersten Zahlen kommen nach dem ersten ganzen Tag, die Ausbeute eines Monats ab {n} Tagen und der Vergleich mit dem Vorjahr nach etwa einem Jahr.",
    "e.class": "{n} braucht state_class: {s}, sonst legt Home Assistant keine Langzeit-Statistik an.",
    "h.rad": "Es fehlt ein Sensor für die Sonneneinstrahlung in W/m², zum Beispiel von einer Wetterstation.",
    "h.rad_how": "Binde ihn unter „Einstellungen → Geräte & Dienste“ ein, dann findet ihn die Karte selbst. Oder wähle ihn im Formular der Karte aus. Ein selbst angelegter Sensor braucht device_class: irradiance und state_class: measurement.",
    "h.sun": "Es fehlt der Ertrag der Solaranlage.", "h.sun_how": "Trage die Zähler unter „Einstellungen → Dashboards → Energie → PV-Module“ ein, dann findet sie die Karte selbst. Oder wähle sie im Formular der Karte aus.",
    "since": "Ertrag und Einstrahlung gibt es zusammen erst seit {d}; der Vergleich mit dem Vorjahr kommt ab {m}.",
    "s.few": "{n}: zu wenige Tage mit Ertrag und Einstrahlung.", "s.lead.kwp": "Im {m} holte {n} aus jeder kWh/m² Einstrahlung {a} kWh je kWp", "s.lead.abs": "Im {m} holte {n} aus jeder kWh/m² Einstrahlung {a} kWh",
    "s.next": "{n}: {a}", "s.next.kwp": "{n}: {a} kWh je kWp", "s.next.abs": "{n}: {a} kWh", "s.new": "; ein Vorjahr zum Vergleich gibt es noch nicht.", "s.new2": ", noch ohne Vorjahr.",
    "s.prev": ", vor einem Jahr {a} ", "s.low": "({c}, auffällig)", "s.none": "Für den {m} liegen zu wenige Tage mit Ertrag und Einstrahlung vor.",
    "c.month": "Monat", "c.day": "Tag", "c.rad": "Ein\u00ADstrahlung", "c.e": "Ertrag", "c.a": "Ausbeute", "c.chg": "zum Vorjahr", "c.soll": "Soll", "c.pct": "vom Soll", "c.plane": "Fläche",
    "u.kwp": "kWh je kWp aus jeder kWh/m² Einstrahlung", "u.abs": "kWh aus jeder kWh/m² Einstrahlung", "u.kwp_s": "kWh/kWp je kWh/m²", "u.abs_s": "kWh je kWh/m²",
    "k.prev": "ein Jahr zuvor", "k.run": "laufender Monat, bisher", "r.run": "bisher", "r.now": "{m}: {a}", "r.run_now": "{m} bisher: {a}", "r.prev": ", ein Jahr zuvor {a}",
    "m.title": "Monate", "m.sub": "Ausbeute je Monat und derselbe Monat ein Jahr zuvor", "m.sub0": "Ausbeute je Monat", "m.aria": "Monate: Einstrahlung, Ertrag, Ausbeute und Änderung zum Vorjahr", "m.aria0": "Monate: Einstrahlung, Ertrag und Ausbeute",
    "m.run": "„bisher“: der laufende Monat bis gestern, verglichen mit denselben Tagen des Vorjahres.", "m.run0": "„bisher“: der laufende Monat bis gestern.", "mark": "Hervorgehoben:", "m.low": "mehr als {p} unter dem Vorjahr.",
    "m.none": "„–“ beim Vorjahr: kein Vorjahr, oder in einem der beiden Monate liegen Ertrag und Einstrahlung an weniger als der Hälfte der Tage vor.",
    "m.few": "„–“ bei der Ausbeute: Ertrag und Einstrahlung liegen an weniger als der Hälfte der Tage oder an weniger als {n} Tagen vor.",
    "m.gap": "Die Einstrahlung fehlt an einzelnen Tagen ({l}). Die Ausbeute rechnet nur mit Tagen, an denen Ertrag und Einstrahlung vorliegen.", "m.gap1": "{m}: {n} von {z} Tagen", "m.more": " und weitere",
    "d.title": "Letzte {n} Tage", "d.title1": "Letzter Tag", "d.sub": "Ertrag gegen das Soll: so viel brachte die Fläche vor einem Jahr bei gleicher Einstrahlung", "d.sub0": "Ertrag und Einstrahlung je Tag",
    "d.aria": "Letzte Tage: Einstrahlung, Ertrag, Soll und Prozent vom Soll", "d.aria0": "Letzte Tage: Einstrahlung und Ertrag",
    "d.dark": "Blasse Tage: unter {g} kWh/m² Einstrahlung, zu dunkel für einen Vergleich.", "d.dark_all": "In diesen Tagen war keiner hell genug.", "d.low": "heller Tag unter {p} vom Soll.",
    "d.none": "„–“ beim Soll: kein Vorjahr (weniger als {n} brauchbare Tage rund um denselben Kalendertag vor einem Jahr).", "d.today": "Der heutige Tag fehlt, solange er nicht zu Ende ist.",
    "x.title": "Was die Zahlen bedeuten",
    "x.kwp": "sagt, wie viele kWh eine Fläche je kWp aus jeder kWh/m² Sonneneinstrahlung holt: Ertrag ÷ kWp ÷ Einstrahlung. Für einen Monat teilt die Karte die Summen, nicht die Tageswerte.",
    "x.abs": "sagt, wie viele kWh eine Fläche aus jeder kWh/m² Sonneneinstrahlung holt: Ertrag ÷ Einstrahlung. Für einen Monat teilt die Karte die Summen, nicht die Tageswerte.",
    "x.mix": "Ohne Angabe der Modulleistung (kWp): {l}. Dort steht Ertrag ÷ Einstrahlung. Diese Zahl lässt sich mit dem Vorjahr vergleichen, aber nicht mit anderen Flächen.",
    "x.add": "Mit der Modulleistung (kWp) in den Einstellungen der Karte lassen sich auch die Flächen untereinander vergleichen.",
    "x.winter.kwp": "Im Winter kann die Zahl über 1 liegen. Die Einstrahlung wird waagrecht gemessen, die Sonne steht dann aber flach: Eine steile Fläche fängt mehr Licht ein als der waagrechte Sensor.",
    "x.winter.abs": "Im Winter kann die Zahl höher sein als im Sommer. Die Einstrahlung wird waagrecht gemessen, die Sonne steht dann aber flach: Eine steile Fläche fängt mehr Licht ein als der waagrechte Sensor.",
    "x.why": "Darum zählt nicht die Zahl selbst, sondern der Vergleich mit dem Vorjahr: dieselbe Fläche, dieselbe Jahreszeit, dieselbe Einstrahlung. Holt eine Fläche deutlich weniger heraus als vor einem Jahr, liegt es meist an Schmutz, Schnee, neuem Schatten oder einem Ausfall.",
    "x.soll.kwp": "Das Soll eines Tages ist die Ausbeute des Vorjahres (derselbe Kalendertag ± {n} Tage, nur Tage ab {g} kWh/m²) mal Einstrahlung des Tages mal kWp.",
    "x.soll.abs": "Das Soll eines Tages ist die Ausbeute des Vorjahres (derselbe Kalendertag ± {n} Tage, nur Tage ab {g} kWh/m²) mal Einstrahlung des Tages.",
    "x.miss": "In der Langzeit-Statistik fehlt {l}.", "x.stand": "Statistik von {t}.", "x.stand_err": "Statistik von {t}; neu laden ist zuletzt fehlgeschlagen ({e}).", "x.clock": "{t} Uhr",
    "ed.radiation": "Einstrahlung (Sensor in W/m²)", "ed.longest": "genommen wird der mit der längsten Statistik", "ed.found": "Gefunden: {x}", "ed.none": "Nichts gefunden, bitte auswählen",
    "ed.stats": "Flächen (Zähler des Ertrags)", "ed.stats_h": "Leer = die Quellen unter „PV-Module“ im Energie-Dashboard, höchstens {n}", "ed.plane": "Fläche {n}: {x}",
    "ed.kwp": "Modulleistung (kWp)", "ed.kwp_h": "Freiwillig. Damit lassen sich die Flächen auch untereinander vergleichen", "ed.name": "Name",
    "ed.since": "Zählt ab", "ed.since_h": "JJJJ-MM-TT, zum Beispiel 2025-04-01. Erträge davor zählen nicht", "ed.since_bad": "Noch kein ganzes Datum. Bitte als JJJJ-MM-TT, zum Beispiel 2025-04-01",
    "ed.hint": "Zusatz neben dem Namen", "ed.hint_h": "Zum Beispiel „30° geneigt, Süden“", "ed.sec_more": "Weitere Einstellungen", "ed.radiation_name": "Name der Einstrahlung",
    "ed.alt": "Zweite Quelle der Einstrahlung", "ed.alt_h": "Zum Umschalten in der Karte, zum Beispiel eine zweite Wetterstation", "ed.alt_name": "Name der zweiten Quelle",
    "ed.bright_kwh": "Heller Tag ab (kWh/m²)", "ed.bright_kwh_h": "Dunklere Tage bleiben blass und zählen nicht als auffällig. Standard {x}", "ed.warn_percent": "Auffällig unter (% vom Soll)", "ed.warn_percent_h": "Gilt nur an hellen Tagen. Standard {x}", "ed.title": "Titel",
    "ed.language": "Sprache", "ed.lang_auto": "wie Home Assistant",
  },
  en: {
    "card.name": "PV yield vs. irradiance", "card.desc": "Performance of each roof area, compared with the measured irradiance and the year before. Finds the sensor and the areas by itself.",
    "plane": "Area {n}", "rad": "Irradiance", "rad2": "Second source",
    "load": "Loading the statistics …", "load.err": "The statistics cannot be loaded right now ({e}). The card tries again in five minutes.", "load.no": "no answer",
    "err.draw": "The card could not be drawn.", "err.obj": "{k}: expected settings in braces", "err.planes": "planes: expected a list of areas, each with stat",
    "err.stat": "planes[{i}]: please set stat (statistic of the yield)", "err.kwp": "planes[{i}]: kwp must be a number above 0, or leave it out", "err.since": "planes[{i}]: please write since as YYYY-MM-DD", "err.rad": "{k}: expected a sensor, for example sensor.…",
    "src.one": "Irradiance: {n}, {h}", "src.of": "Irradiance from", "src.aria": "Source of the irradiance", "src.none": "no statistics", "src.open": "values since {d} or earlier", "src.since": "values from {d}",
    "e.miss": "Not enough data: missing from the long-term statistics: {l}.", "e.none": "Not enough data: there is no full day yet with both yield and irradiance.",
    "e.soon": "The first numbers appear after the first full day, the performance of a month from {n} days on, and the comparison with the year before after about a year.",
    "e.class": "{n} needs state_class: {s}. Without it, Home Assistant keeps no long-term statistics for it.",
    "h.rad": "A sensor for solar irradiance in W/m² is missing, for example from a weather station.",
    "h.rad_how": "Add it under “Settings → Devices & services” and the card finds it by itself. Or choose it in the form of this card. A sensor you made yourself needs device_class: irradiance and state_class: measurement.",
    "h.sun": "The yield of the solar system is missing.", "h.sun_how": "Add the meters under “Settings → Dashboards → Energy → Solar panels” and the card finds them by itself. Or choose them in the form of this card.",
    "since": "Yield and irradiance have both been recorded only since {d}; the comparison with the year before starts in {m}.",
    "s.few": "{n}: too few days with yield and irradiance.", "s.lead.kwp": "In {m}, {n} made {a} kWh per kWp from each kWh/m² of irradiance", "s.lead.abs": "In {m}, {n} made {a} kWh from each kWh/m² of irradiance",
    "s.next": "{n}: {a}", "s.next.kwp": "{n}: {a} kWh per kWp", "s.next.abs": "{n}: {a} kWh", "s.new": "; there is no year before to compare with yet.", "s.new2": ", no year before yet.",
    "s.prev": ", a year earlier {a} ", "s.low": "({c}, noticeable)", "s.none": "There are too few days with yield and irradiance in {m}.",
    "c.month": "Month", "c.day": "Day", "c.rad": "Irra\u00ADdiance", "c.e": "Yield", "c.a": "Perfor\u00ADmance", "c.chg": "vs. year before", "c.soll": "Expected", "c.pct": "of expected", "c.plane": "Area",
    "u.kwp": "kWh per kWp from each kWh/m² of irradiance", "u.abs": "kWh from each kWh/m² of irradiance", "u.kwp_s": "kWh/kWp per kWh/m²", "u.abs_s": "kWh per kWh/m²",
    "k.prev": "a year earlier", "k.run": "current month so far", "r.run": "so far", "r.now": "{m}: {a}", "r.run_now": "{m} so far: {a}", "r.prev": ", a year earlier {a}",
    "m.title": "Months", "m.sub": "Performance per month and the same month a year earlier", "m.sub0": "Performance per month", "m.aria": "Months: irradiance, yield, performance and change from the year before", "m.aria0": "Months: irradiance, yield and performance",
    "m.run": "“so far”: the current month up to yesterday, compared with the same days of the year before.", "m.run0": "“so far”: the current month up to yesterday.", "mark": "Highlighted:", "m.low": "more than {p} below the year before.",
    "m.none": "“–” for the year before: no year before, or one of the two months has yield and irradiance on fewer than half of its days.",
    "m.few": "“–” for the performance: yield and irradiance exist on fewer than half of the days or on fewer than {n} days.",
    "m.gap": "The irradiance is missing on some days ({l}). The performance only uses days with both yield and irradiance.", "m.gap1": "{m}: {n} of {z} days", "m.more": " and more",
    "d.title": "Last {n} days", "d.title1": "Last day", "d.sub": "Yield against expected: what the area made a year ago at the same irradiance", "d.sub0": "Yield and irradiance per day",
    "d.aria": "Last days: irradiance, yield, expected yield and percent of expected", "d.aria0": "Last days: irradiance and yield",
    "d.dark": "Pale days: less than {g} kWh/m² of irradiance, too dark for a comparison.", "d.dark_all": "None of these days was bright enough.", "d.low": "bright day below {p} of expected.",
    "d.none": "“–” for expected: no year before (fewer than {n} usable days around the same calendar day a year ago).", "d.today": "Today is missing until the day is over.",
    "x.title": "What the numbers mean",
    "x.kwp": "says how many kWh an area makes per kWp from each kWh/m² of sunshine: yield ÷ kWp ÷ irradiance. For a month the card divides the totals, not the daily values.",
    "x.abs": "says how many kWh an area makes from each kWh/m² of sunshine: yield ÷ irradiance. For a month the card divides the totals, not the daily values.",
    "x.mix": "Without panel power (kWp): {l}. The number there is yield ÷ irradiance. It can be compared with the year before, but not with other areas.",
    "x.add": "With the panel power (kWp) in the settings of the card you can also compare the areas with each other.",
    "x.winter.kwp": "In winter the number can be above 1. The irradiance is measured on a level surface, but the sun is low then: a steep area catches more light than the level sensor.",
    "x.winter.abs": "In winter the number can be higher than in summer. The irradiance is measured on a level surface, but the sun is low then: a steep area catches more light than the level sensor.",
    "x.why": "So it is not the number itself that counts, but the comparison with the year before: the same area, the same season, the same irradiance. If an area makes clearly less than a year ago, the reason is mostly dirt, snow, new shade or a failure.",
    "x.soll.kwp": "The expected yield of a day is the performance of the year before (the same calendar day ± {n} days, only days from {g} kWh/m²) times the irradiance of the day times kWp.",
    "x.soll.abs": "The expected yield of a day is the performance of the year before (the same calendar day ± {n} days, only days from {g} kWh/m²) times the irradiance of the day.",
    "x.miss": "Missing from the long-term statistics: {l}.", "x.stand": "Statistics from {t}.", "x.stand_err": "Statistics from {t}; the last reload failed ({e}).", "x.clock": "{t}",
    "ed.radiation": "Irradiance (sensor in W/m²)", "ed.longest": "the one with the longest statistics is used", "ed.found": "Found: {x}", "ed.none": "Nothing found, please choose",
    "ed.stats": "Areas (yield meters)", "ed.stats_h": "Empty = the sources under “Solar panels” in the energy dashboard, at most {n}", "ed.plane": "Area {n}: {x}",
    "ed.kwp": "Panel power (kWp)", "ed.kwp_h": "Optional. With it you can also compare the areas with each other", "ed.name": "Name",
    "ed.since": "Counts from", "ed.since_h": "YYYY-MM-DD, for example 2025-04-01. Yield before that day does not count", "ed.since_bad": "Not a full date yet. Please write YYYY-MM-DD, for example 2025-04-01",
    "ed.hint": "Note next to the name", "ed.hint_h": "For example “30° tilt, south”", "ed.sec_more": "More settings", "ed.radiation_name": "Name of the irradiance",
    "ed.alt": "Second source of the irradiance", "ed.alt_h": "To switch between in the card, for example a second weather station", "ed.alt_name": "Name of the second source",
    "ed.bright_kwh": "Bright day from (kWh/m²)", "ed.bright_kwh_h": "Darker days stay pale and are never highlighted. Default {x}", "ed.warn_percent": "Highlight below (% of expected)", "ed.warn_percent_h": "On bright days only. Default {x}", "ed.title": "Title",
    "ed.language": "Language", "ed.lang_auto": "same as Home Assistant",
  },
};
const pveSprache = (hass, cfg) => {
  let l = (cfg && cfg.language && cfg.language !== "auto" && cfg.language) || (hass && ((hass.locale && hass.locale.language) || hass.language));
  if (!l) { try { l = JSON.parse(localStorage.getItem("selectedLanguage") || "null"); } catch (e) { l = null; } l = l || (typeof navigator !== "undefined" && navigator.language) || "en"; }
  return /^qps/.test(l) ? "qps" : /^de\b/i.test(l) ? "de" : "en";
};
// "qps" (nur Prüfung): jeder übersetzte Text steht in ⟦…⟧ – was ohne Klammern erscheint, ist nicht übersetzt
const pveText = (l, k, v) => {
  const D = PVE_T[l] || PVE_T.en, t = D[k] != null ? D[k] : PVE_T.en[k] != null ? PVE_T.en[k] : k;
  const x = t.replace(/\{(\w+)\}/g, (m, n) => (v && v[n] != null ? v[n] : m));
  return l === "qps" ? `⟦${x}⟧` : x;
};
/* Sprache der Texte (l), der Zahlen (z), der Daten (d) und der Monatsnamen mitten im Satz (s). Zahlen und Daten folgen Home Assistant;
   ist in der Karte eine andere Sprache eingestellt, stehen auch Monate und Wochentage darin. In Österreich heißt es „Jänner“. */
function pveOrt(hass, cfg) {
  const l = pveSprache(hass, cfg), t = l === "de" ? "de" : "en", eigen = !!(cfg && cfg.language && cfg.language !== "auto");
  let z = (hass && ((hass.locale && hass.locale.language) || hass.language)) || t;
  try { if (/^qps/.test(z) || !Intl.NumberFormat.supportedLocalesOf(z).length) z = "en"; } catch (e) { z = "en"; }
  const at = (x) => (x === "de" && hass && hass.config && hass.config.country === "AT" ? "de-AT" : x), gleich = z.slice(0, 2).toLowerCase() === t;
  return { l, z, d: at(gleich || !eigen ? z : t), s: at(gleich ? z : t) };
}
const pveEsc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const pveObj = (x) => !!x && typeof x === "object" && !Array.isArray(x);

/* ===== Rechnen (ohne DOM) ===== */
const PVE_DAY = 864e5;
/* months/days: Länge der beiden Listen; span/refG/refDays: Fenster im Vorjahr (± Tage), Mindest-Einstrahlung und Mindestzahl an Tagen für die Bezugs-Ausbeute;
   bright: ab dieser Einstrahlung ist ein Tag hell genug; warn: Prozent vom Soll, darunter auffällig; drop: Änderung zum Vorjahr in Prozent, darunter auffällig */
const PVE_DEF = { months: 13, days: 14, span: 15, refG: 0.3, refDays: 5, bright: 1.0, warn: 60, drop: -10 };

const pvePad = (n) => String(n).padStart(2, "0");
/* Zahlen- und Datumsformate je Sprache, nur einmal angelegt */
const PVE_F = new Map();
const pveF = (art, loc, o) => { const k = `${art}|${loc}|${JSON.stringify(o)}`; let f = PVE_F.get(k); if (!f) PVE_F.set(k, (f = new Intl[art](loc, o))); return f; };
const pveN = (v, d = 1, z = "de") => (v == null || !isFinite(v) ? "–" : pveF("NumberFormat", z, { minimumFractionDigits: d, maximumFractionDigits: d }).format(v).replace("-", "−"));
const pveProz = (n, l) => `${n}${l === "de" ? " %" : "%"}`; // 49 % / 49%
const pvePct = (v, l = "de", z = l) => { const r = Math.round(v); return pveProz(`${r > 0 ? "+" : r < 0 ? "−" : "±"}${pveF("NumberFormat", z, { maximumFractionDigits: 0, useGrouping: false }).format(Math.abs(r))}`, l); };

/* Tag „2026-11-30“ eines Zeitpunkts (Millisekunden, UTC) nach Ortszeit: in der Zeitzone tz, ohne tz in der des Geräts */
const pveTz = {};
function pveDayKey(ms, tz) {
  if (tz) {
    let f = pveTz[tz];
    if (f === undefined) { try { f = new Intl.DateTimeFormat("en-CA", { timeZone: tz, year: "numeric", month: "2-digit", day: "2-digit" }); } catch (e) { f = null; } pveTz[tz] = f; }
    if (f) { const o = {}; for (const p of f.formatToParts(new Date(ms))) o[p.type] = p.value; return `${o.year}-${o.month}-${o.day}`; }
  }
  const d = new Date(ms); return `${d.getFullYear()}-${pvePad(d.getMonth() + 1)}-${pvePad(d.getDate())}`;
}
/* Tagesschlüssel ↔ laufende Tagesnummer (nur zum Zählen und Verschieben, ohne Zeitzone) */
const pveNum = (key) => Math.round(Date.UTC(+key.slice(0, 4), +key.slice(5, 7) - 1, +key.slice(8, 10)) / PVE_DAY);
const pveKey = (n) => new Date(n * PVE_DAY).toISOString().slice(0, 10);
const pveShift = (key, d) => pveKey(pveNum(key) + d);
/* derselbe Kalendertag im Vorjahr (29. Februar → 28. Februar) */
const pvePrevYear = (key) => (key.slice(4) === "-02-29" ? `${+key.slice(0, 4) - 1}-02-28` : `${+key.slice(0, 4) - 1}${key.slice(4)}`);
/* Monate als laufende Zahl (Jahr × 12 + Monat − 1) und zurück zu „2026-11“ */
const pveMi = (ym) => +ym.slice(0, 4) * 12 + +ym.slice(5, 7) - 1;
const pveYm = (mi) => `${Math.floor(mi / 12)}-${pvePad((mi % 12) + 1)}`;
/* Länge eines Monats „2026-11“ und alle seine Tage, auf Wunsch nur bis zum Tag upto */
const pveLen = (ym) => new Date(Date.UTC(+ym.slice(0, 4), +ym.slice(5, 7), 0)).getUTCDate();
function pveMonthKeys(ym, upto) {
  const l = [];
  for (let d = 1, n = Math.min(pveLen(ym), upto || 31); d <= n; d++) l.push(`${ym}-${pvePad(d)}`);
  return l;
}
/* Mindestzahl an Tagen für die Ausbeute eines Zeitraums von len Tagen */
const pveNeed = (len) => Math.max(PVE_DEF.refDays, Math.ceil(len / 2));

/* Datumsangaben: Deutsch wie „1.12.2026“, „Mo 1.12.“ und „Dez 2026“, sonst in der Reihenfolge der Sprache („Tue, Dec 1“).
   Persisch hätte einen Kalender mit anderen Monaten; die Zahlen gehören aber zu unseren, also stehen auch deren Namen da */
const pveKal = (loc) => (["gregory", "buddhist", "japanese", "roc"].includes(pveF("DateTimeFormat", loc, {}).resolvedOptions().calendar) ? {} : { calendar: "gregory" });
const pveDt = (key, loc, o) => pveF("DateTimeFormat", loc, { timeZone: "UTC", ...pveKal(loc), ...o }).format(new Date(pveNum(key) * PVE_DAY));
const pveIstDe = (loc) => /^de\b/i.test(loc);
const pveMonth = (ym, loc) => pveDt(`${ym}-01`, loc, { month: "long" });
const pveMonthYear = (ym, loc) => pveDt(`${ym}-01`, loc, { month: "long", year: "numeric" });
function pveMonS(ym, loc) {
  if (!pveIstDe(loc)) return pveDt(`${ym}-01`, loc, { month: "short" });
  // die Form im Datum („März“, „Juni“, „Dez.“) ohne Punkt; allein stehend schriebe Intl „Mär“ und „Jun“
  const p = pveF("DateTimeFormat", loc, { timeZone: "UTC", month: "short", day: "numeric" }).formatToParts(new Date(pveNum(`${ym}-01`) * PVE_DAY)).find((x) => x.type === "month");
  return p.value.replace(/\.$/, "");
}
const pveMonLabel = (ym, loc) => (pveIstDe(loc) ? `${pveMonS(ym, loc)} ${ym.slice(0, 4)}` : pveDt(`${ym}-01`, loc, { month: "short", year: "numeric" }));
const pveDate = (key, loc) => (pveIstDe(loc) ? `${+key.slice(8, 10)}.${+key.slice(5, 7)}.${key.slice(0, 4)}` : pveDt(key, loc, { day: "numeric", month: "short", year: "numeric" }));
const pveDayLabel = (key, loc) => (pveIstDe(loc) ? `${pveDt(key, loc, { weekday: "short" }).replace(/\.$/, "")} ${+key.slice(8, 10)}.${+key.slice(5, 7)}.` : pveDt(key, loc, { weekday: "short", day: "numeric", month: "short" }));
/* Datum aus der Konfiguration als „2025-04-01“ (YAML liefert ein Datum ohne Anführungszeichen als Date); leer = keines, null = unlesbar */
function pveIso(v) {
  if (v == null || v === "") return "";
  const s = v instanceof Date ? (isFinite(+v) ? v.toISOString() : "") : String(v);
  return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(0, 10) : null;
}

/* Statistik-Zeilen → Tage nach Ortszeit.
   rad: Zeilen der Einstrahlung (mean = Tagesmittel in W/m²); planes: [{ rows, since }] (change = Ertrag des Tages in kWh); o.f: Faktor auf W/m².
   Ergebnis: { "2026-11-30": { g: kWh/m² oder null, e: [kWh oder null je Fläche] } }, g = Tagesmittel × 24 ÷ 1000.
   Weg bleiben: der laufende Tag (sein Mittel gilt erst für einen Teil des Tages), negative Werte, Tage ohne Wert und Erträge vor „since“. */
function pveDays(rad, planes, o = {}) {
  const now = o.now == null ? Date.now() : +o.now, days = {}, n = planes.length, f = o.f || 1;
  const day = (x) => {
    const t = +new Date(x.start);
    if (!isFinite(t) || (x.end != null ? +new Date(x.end) : t + PVE_DAY) > now) return null;
    const k = pveDayKey(t, o.tz);
    return [k, days[k] || (days[k] = { g: null, e: new Array(n).fill(null) })];
  };
  for (const x of rad || []) { const v = x.mean; if (v == null || !isFinite(v) || v < 0) continue; const d = day(x); if (d) d[1].g = (v * 24 * f) / 1000; }
  planes.forEach((p, i) => {
    for (const x of p.rows || []) { const v = x.change; if (v == null || !isFinite(v) || v < 0) continue; const d = day(x); if (d && !(p.since && d[0] < p.since)) d[1].e[i] = v; }
  });
  return days;
}

/* Ausbeute der Fläche i über die Tage keys: Summe Ertrag ÷ Summe Einstrahlung ÷ kWp (ohne kWp: Ertrag ÷ Einstrahlung), nur Tage mit beidem
   (und Einstrahlung ≥ minG). Zurück { e, g, n, a }: die beiden Summen, die Zahl der gezählten Tage und die Ausbeute (null ohne Tage) */
function pveYield(days, keys, i, kwp, minG = 0) {
  let e = 0, g = 0, n = 0;
  for (const k of keys) { const d = days[k]; if (!d || d.g == null || d.e[i] == null || d.g < minG) continue; e += d.e[i]; g += d.g; n++; }
  return { e, g, n, a: !n || !(g > 0) ? null : kwp > 0 ? e / g / kwp : e / g };
}

/* Ein Monat „2026-11“ (auf Wunsch nur bis zum Tag upto).
   g/gn: Summe der Einstrahlung und Zahl ihrer Tage; je Fläche e/en: Summe des Ertrags und Zahl seiner Tage (beides für die Anzeige, alle Tage mit Wert);
   n: Tage mit Ertrag und Einstrahlung; a: Ausbeute daraus, aber nur wenn n ≥ need (mindestens der halbe Zeitraum und mindestens 5 Tage), sonst null */
function pveOneMonth(days, ym, planes, upto) {
  const keys = pveMonthKeys(ym, upto), len = keys.length, need = pveNeed(len);
  let g = 0, gn = 0;
  for (const k of keys) { const d = days[k]; if (d && d.g != null) { g += d.g; gn++; } }
  return {
    ym, len, need, g: gn ? g : null, gn,
    planes: planes.map((p, i) => {
      let e = 0, en = 0;
      for (const k of keys) { const d = days[k]; if (d && d.e[i] != null) { e += d.e[i]; en++; } }
      const y = pveYield(days, keys, i, p.kwp);
      return { e: en ? e : null, en, n: y.n, a: y.n >= need ? y.a : null };
    }),
  };
}

/* Die letzten count Monate bis zum letzten ganzen Tag vor today, neuester zuerst.
   Je Fläche kommen dazu: prev (Ausbeute desselben Monats im Vorjahr), chg (Änderung in Prozent, null = kein Vorjahr), low (chg unter drop).
   Der laufende Monat (run) zählt bis gestern und wird mit denselben Tagen des Vorjahresmonats verglichen. */
function pveMonths(days, planes, today, o = {}) {
  const count = o.count || PVE_DEF.months, drop = o.drop == null ? PVE_DEF.drop : o.drop, last = pveShift(today, -1);
  const mi = pveMi(last), run = last.slice(0, 7) === today.slice(0, 7), out = [];
  for (let k = 0; k < count; k++) {
    const part = run && k === 0, upto = part ? +last.slice(8, 10) : 0;
    const cur = pveOneMonth(days, pveYm(mi - k), planes, upto), prev = pveOneMonth(days, pveYm(mi - k - 12), planes, upto);
    out.push({ ...cur, run: part, planes: cur.planes.map((p, i) => {
      const q = prev.planes[i], chg = p.a != null && q.a != null && q.a > 0 ? (p.a / q.a - 1) * 100 : null;
      return { ...p, prev: q.a, prevN: q.n, chg, low: chg != null && chg < drop };
    }) });
  }
  return out;
}

/* Bezugs-Ausbeute der Fläche i für den Tag key: derselbe Kalendertag im Vorjahr ± span Tage, nur Tage mit Einstrahlung ≥ refG.
   Zurück { a, n }; a = null bei weniger als refDays solchen Tagen („kein Vorjahr“) */
function pveRef(days, key, i, kwp, o = {}) {
  const span = o.span == null ? PVE_DEF.span : o.span, c = pveNum(pvePrevYear(key)), keys = [];
  for (let d = -span; d <= span; d++) keys.push(pveKey(c + d));
  const y = pveYield(days, keys, i, kwp, o.refG == null ? PVE_DEF.refG : o.refG);
  return { a: y.n >= (o.refDays || PVE_DEF.refDays) ? y.a : null, n: y.n };
}
/* Soll eines Tages in kWh = Bezugs-Ausbeute × Einstrahlung des Tages × kWp (ohne kWp steckt die Größe der Fläche schon in der Ausbeute) */
const pveTarget = (ref, g, kwp) => (ref == null || g == null ? null : kwp > 0 ? ref * g * kwp : ref * g);

/* Die letzten count ganzen Tage vor today, neuester zuerst: Einstrahlung, je Fläche Ertrag, Soll und Prozent vom Soll.
   hell = Einstrahlung ≥ bright; low = heller Tag unter warn Prozent vom Soll */
function pveLastDays(days, planes, today, o = {}) {
  const count = o.count || PVE_DEF.days, bright = o.bright == null ? PVE_DEF.bright : o.bright, warn = o.warn == null ? PVE_DEF.warn : o.warn, out = [];
  for (let k = 1; k <= count; k++) {
    const key = pveShift(today, -k), d = days[key] || { g: null, e: [] }, hell = d.g != null && d.g >= bright;
    out.push({ key, g: d.g, hell, planes: planes.map((p, i) => {
      const e = d.e[i] == null ? null : d.e[i], r = pveRef(days, key, i, p.kwp, o), soll = pveTarget(r.a, d.g, p.kwp), pct = e != null && soll != null && soll > 0 ? (e / soll) * 100 : null;
      return { e, ref: r.a, refN: r.n, soll, pct, low: hell && pct != null && pct < warn };
    }) });
  }
  return out;
}

/* Noch kein Vorjahr: Zeilen vor dem ersten Tag oder Monat mit Einstrahlung weglassen (neuester zuerst, mindestens eine Zeile bleibt) */
function pveTrim(rows) {
  let i = rows.length - 1;
  const g = rows.some((r) => r.g != null), da = (r) => (g ? r.g != null : r.planes.some((p) => p.e != null));
  while (i > 0 && !da(rows[i])) i--;
  return rows.slice(0, i + 1);
}
/* Erster Tag mit Ertrag und Einstrahlung und der Monat, ab dem es den Vergleich mit dem Vorjahr gibt: ein Jahr später, wenn im ersten Monat
   genug Tage übrig waren, sonst einen Monat danach. null ohne solchen Tag oder wenn der Monat schon vorbei ist (dann fehlen Werte aus anderem Grund) */
function pveStart(days, today) {
  const seit = Object.keys(days).sort().find((k) => days[k].g != null && days[k].e.some((e) => e != null));
  if (!seit) return null;
  const ym = seit.slice(0, 7), len = pveLen(ym), ab = pveYm(pveMi(ym) + (len - +seit.slice(8, 10) + 1 >= pveNeed(len) ? 12 : 13));
  return pveMi(ab) < pveMi(today) ? null : { seit, ab };
}

/* Der Satz zu einem Monat (eine Zeile aus pveMonths) als Teile [{ t, w }]; w = auffällig (Änderung zum Vorjahr unter der Schwelle).
   Z = Sprachen aus pveOrt; ohne = noch nirgends ein Vorjahr (dann sagt das ein eigener Satz) */
function pveSentence(row, planes, Z, ohne = false) {
  const T = (k, v) => pveText(Z.l, k, v), m = pveMonth(row.ym, Z.s), out = [], u = (p) => (p.kwp > 0 ? "kwp" : "abs"), gemischt = new Set(planes.map(u)).size > 1;
  let lead = false;
  row.planes.forEach((p, i) => {
    const n = planes[i].name || T("plane", { n: i + 1 }), sp = out.length ? " " : "";
    if (p.a == null) { out.push({ t: sp + T("s.few", { n }) }); return; }
    const a = pveN(p.a, 2, Z.z);
    out.push({ t: sp + (lead ? T(gemischt ? `s.next.${u(planes[i])}` : "s.next", { n, a }) : T(`s.lead.${u(planes[i])}`, { m, n, a })) });
    if (ohne) out.push({ t: "." });
    else if (p.chg == null) out.push({ t: T(lead ? "s.new2" : "s.new") });
    else { const c = pvePct(p.chg, Z.l, Z.z); out.push({ t: T("s.prev", { a: pveN(p.prev, 2, Z.z) }) }); out.push({ t: p.low ? T("s.low", { c }) : `(${c})`, w: p.low }); out.push({ t: "." }); }
    lead = true;
  });
  return lead ? out : [{ t: T("s.none", { m }) }];
}
const pvePlain = (parts) => parts.map((p) => p.t).join("");

/* runde Achsengrenzen und Schrittweite für Werte zwischen min und max (höchstens fünf Linien, nie unter 0).
   anteil: so viel vom größten Wert zeigt die Achse mindestens, damit kleine Schwankungen großer Zahlen klein aussehen (Flächen ohne kWp) */
function pveTicks(min, max, anteil = 0) {
  if (!(max - min > Math.max(0.05, anteil * max))) { const p = Math.max(0.1, (anteil * max) / 2); min = Math.max(0, min - p); max += p; }
  for (const s of [0.1, 0.2, 0.25, 0.5, 1, 2, 5, 10]) { const lo = Math.floor(min / s + 1e-9) * s, hi = Math.ceil(max / s - 1e-9) * s; if ((hi - lo) / s <= 4.001) return { lo, hi, step: s }; }
  const hi = Math.ceil(max / 20) * 20; return { lo: 0, hi, step: hi / 4 };
}

/* Erster Tag mit Messwert einer Quelle: { key, open }. open = die Reihe hat schon am Anfang des geladenen Zeitraums (from) Werte,
   ihr wirklicher Beginn liegt also davor und ist unbekannt. null = keine Werte */
function pveFirst(rows, from, tz) {
  for (const x of rows || []) if (x.mean != null && isFinite(x.mean)) { const key = pveDayKey(+new Date(x.start), tz); return { key, open: !!from && pveNum(key) - pveNum(from) <= 2 }; }
  return null;
}
/* ===== Ende Rechnen ===== */

/* ---------- Selbst finden und prüfen ---------- */
const PVE_LS = "pv-ertrag-quelle"; // gemerkte Quelle der Einstrahlung (je Gerät)
const PVE_HIST = 800; // so viele Tage Statistik lädt die Karte
const PVE_RELOAD = 30 * 60e3, PVE_NOCHMAL = 5 * 60e3; // frühestens nach 30 Minuten neu laden, nach einem Fehler oder ohne Antwort nach fünf
const PVE_SUCHE = 60e3, PVE_WARTE = 500; // solange Sensor oder Flächen fehlen, jede Minute nachsehen; beim Wiedersehen nach einer halben Sekunde
const PVE_KAND = 4, PVE_FLAECHEN = 6; // höchstens so viele Strahlungssensoren und Flächen von selbst
const pveName = (hass, id) => { const s = id && hass && hass.states && hass.states[id]; return (s && s.attributes && s.attributes.friendly_name) || ""; };
/* Strahlungssensoren mit Langzeit-Statistik; solche mit einem Messwert zuerst, sonst nach Namen, ohne den der zweiten Quelle */
function pveKandidaten(hass, ohne) {
  const S = (hass && hass.states) || {}, wert = (id) => (S[id].state !== "" && isFinite(+S[id].state) ? 0 : 1);
  const l = Object.keys(S).filter((id) => { const a = (S[id] && S[id].attributes) || {}; return id.startsWith("sensor.") && id !== ohne && a.device_class === "irradiance" && a.unit_of_measurement === "W/m²" && a.state_class === "measurement"; });
  return l.sort((a, b) => wert(a) - wert(b) || (a < b ? -1 : 1)).slice(0, PVE_KAND);
}
/* der Kandidat mit den meisten Tagen Statistik, bei Gleichstand der erste */
function pveBester(raw, ids) {
  let best = "", n = -1;
  for (const id of ids) { const c = (raw[id] || []).filter((x) => x.mean != null && isFinite(x.mean)).length; if (c > n) { best = id; n = c; } }
  return best;
}
/* je Solar-Quelle des Energie-Dashboards eine Fläche; Name aus den Einstellungen, sonst der der Entität */
function pveFlaechen(hass, prefs) {
  const out = [];
  for (const s of (prefs && Array.isArray(prefs.energy_sources) && prefs.energy_sources) || []) {
    const stat = s && s.type === "solar" && typeof s.stat_energy_from === "string" && s.stat_energy_from;
    if (!stat || out.some((p) => p.stat === stat)) continue;
    const name = (typeof s.name === "string" && s.name) || pveName(hass, stat);
    out.push({ stat, ...(name ? { name } : {}) });
  }
  return out.slice(0, PVE_FLAECHEN);
}
const pveAlt = (c) => { const a = c.radiation_alt, o = typeof a === "string" ? { entity: a } : pveObj(a) ? a : {}; return typeof o.entity === "string" && o.entity ? o : null; };
/* Ein Sensor ohne state_class bekommt nie eine Langzeit-Statistik */
const pveOhneKlasse = (hass, id) => { const s = id && hass && hass.states && hass.states[id]; return !!s && !(s.attributes && s.attributes.state_class); };

/* Zwischenspeicher je Verbindung zu Home Assistant: die letzten Energie-Einstellungen und die Statistik je Kennung (30 Minuten lang).
   Der Dialog „Karte bearbeiten“ baut die Vorschau bei jedem Tastendruck neu; so steht sie sofort wieder da, statt alles neu zu laden. */
const PVE_LAGER = new WeakMap();
const pveLager = (h) => { const k = h.connection || h.callWS; let L = PVE_LAGER.get(k); if (!L) PVE_LAGER.set(k, (L = { prefs: undefined, stat: new Map() })); return L; };
const pveFach = (q, id) => `${+q.from}|${id}`;
/* Statistik für q = { ids, from } holen, soweit sie fehlt oder zu alt ist; ein laufender Abruf zählt mit.
   Im Fach: rows = Zeilen, t = ihr Stand (0 = noch nie geladen), p und pt = laufender Abruf und sein Beginn */
async function pveHole(h, q) {
  const S = pveLager(h).stat, t = Date.now(), alt = (e) => t - e.t >= PVE_RELOAD;
  const E = q.ids.map((id) => { const k = pveFach(q, id), e = S.get(k) || { id, rows: [], t: 0, p: null, pt: 0 }; S.set(k, e); return e; });
  for (const [k, e] of S) if (alt(e) && !e.p && !E.includes(e)) S.delete(k); // braucht keine Karte mehr
  const neu = E.filter((e) => alt(e) && !(e.p && t - e.pt < PVE_NOCHMAL));
  if (neu.length) {
    const p = Promise.resolve(h.callWS({ type: "recorder/statistics_during_period", start_time: q.from.toISOString(), period: "day", statistic_ids: neu.map((e) => e.id), types: ["mean", "change"], units: { energy: "kWh" } }))
      .then((r) => { for (const e of neu) if (t >= e.t) { e.t = t; e.rows = (r && r[e.id]) || []; } }).finally(() => { for (const e of neu) if (e.p === p) e.p = null; });
    for (const e of neu) { e.p = p; e.pt = t; }
  }
  await Promise.all(E.map((e) => e.p));
}
/* Einstellungen prüfen; wirft mit übersetztem Text. Zurück: die Flächen mit Zahl und Datum in fester Form, null = keine angegeben.
   form: im Formular zählt nur der Aufbau, ein Wert darf falsch sein (er lässt sich dort berichtigen) */
function pvePruefen(c, l, form = false) {
  const fehler = (k, v) => { throw new Error(pveText(l, k, v)); };
  if (!pveObj(c)) fehler("err.obj", { k: "config" });
  if (c.radiation && typeof c.radiation !== "string") fehler("err.rad", { k: "radiation" });
  if (c.radiation_alt && typeof c.radiation_alt !== "string" && !pveObj(c.radiation_alt)) fehler("err.rad", { k: "radiation_alt" });
  if (c.planes == null || c.planes === "") return null;
  if (!Array.isArray(c.planes)) fehler("err.planes");
  const planes = c.planes.map((p, i) => {
    if (!pveObj(p) || !p.stat || typeof p.stat !== "string") fehler("err.stat", { i });
    if (form) return p;
    const ohne = p.kwp == null || p.kwp === "", since = pveIso(p.since);
    if (!ohne && !(+p.kwp > 0)) fehler("err.kwp", { i });
    if (since == null) fehler("err.since", { i });
    return { ...p, kwp: ohne ? null : +p.kwp, since };
  });
  return planes.length ? planes : null;
}

/* DOM nur dort ändern, wo sich etwas geändert hat (kein Neuaufbau: Safari/iPad springt sonst beim Scrollen) */
function pveMorph(from, to) {
  for (const a of [...from.attributes]) if (!to.hasAttribute(a.name)) from.removeAttribute(a.name);
  for (const a of [...to.attributes]) if (from.getAttribute(a.name) !== a.value) from.setAttribute(a.name, a.value);
  const fc = [...from.childNodes], tc = [...to.childNodes];
  for (let i = 0; i < tc.length; i++) {
    const f = fc[i], t = tc[i];
    if (!f) { from.appendChild(document.importNode(t, true)); continue; }
    if (f.nodeType !== t.nodeType || f.nodeName !== t.nodeName) { from.replaceChild(document.importNode(t, true), f); continue; }
    if (f.nodeType !== 1) { if (f.nodeValue !== t.nodeValue) f.nodeValue = t.nodeValue; continue; }
    pveMorph(f, t);
  }
  for (let i = fc.length - 1; i >= tc.length; i--) from.removeChild(fc[i]);
}

class PvErtragCard extends HTMLElement {
  // Kartenauswahl: nichts eintragen – die Karte sucht Sensor und Flächen selbst
  static getStubConfig() { return {}; }
  static async getConfigElement() {
    if (!customElements.get("ha-form")) await Promise.race([customElements.whenDefined("ha-form"), new Promise((r, f) => setTimeout(() => f(new Error("ha-form")), 10000))]);
    return document.createElement("pv-ertrag-card-editor");
  }
  /* Kann die Karte etwas zeigen? Nur aus den Energie-Einstellungen (prefs, auch null) und den Zuständen, ohne Statistik; wirft nie */
  static async hatDaten(hass, prefs, config) {
    try {
      const c = config || {}, alt = pveAlt(c);
      return !!((typeof c.radiation === "string" && c.radiation) || alt || pveKandidaten(hass).length) && !!((Array.isArray(c.planes) && c.planes.some((p) => p && p.stat)) || pveFlaechen(hass, prefs).length);
    } catch (e) { return false; }
  }
  constructor() {
    super(); this.attachShadow({ mode: "open" });
    this._sig = ""; this._w = 0; this._srcId = ""; this._pl = 0; this._hov = null; this._run = 0; this._raw = null; this._auto = { rad: "", planes: [] }; this._err = ""; this._loadT = 0;
  }
  setConfig(c) {
    const planes = pvePruefen(c, pveSprache(this._hass, c)), num = (v, d) => (v != null && v !== "" && isFinite(+v) ? +v : d);
    this._config = { ...c, planes, bright_kwh: num(c.bright_kwh, PVE_DEF.bright), warn_percent: num(c.warn_percent, PVE_DEF.warn), radiation_alt: pveAlt(c), notes: [].concat(c.notes || []) };
    this._srcId = "";
    try { this._srcId = localStorage.getItem(PVE_LS) || ""; } catch (e) { /* privates Fenster */ }
    this._raw = null; this._calc = null; this._auto = { rad: "", planes: [] }; this._err = ""; this._loadT = 0; this._run++; this._sig = ""; this._leer = false;
    if (this._hass) this._start();
    this._draw();
  }
  connectedCallback() {
    this._ro = new ResizeObserver(() => { const w = Math.round(this.getBoundingClientRect().width); if (w && w !== this._w) { this._w = w; this._draw(); } });
    this._ro.observe(this);
    if (this._raw || this._offen) this._bald(); // wieder eingehängt: Vielleicht wurde inzwischen im Energie-Dashboard etwas eingerichtet
  }
  disconnectedCallback() { if (this._ro) this._ro.disconnect(); clearTimeout(this._zeit); }
  set hass(h) {
    const old = this._hass, c = this._config;
    this._hass = h;
    if (!c || !h) return;
    // Statistik: beim Aufbau, sonst höchstens alle 30 Minuten; fehlt noch ein Sensor oder eine Fläche, jede Minute und sobald neue Entitäten da sind
    const seit = Date.now() - this._loadT, neu = this._leer && (seit > PVE_SUCHE || (seit > 10000 && Object.keys(h.states || {}).length !== this._nS));
    if (!this._loadT) this._start(); else if (neu || seit > PVE_RELOAD) this._load();
    // gezeichnet wird nur, wenn sich etwas geändert hat, das die Karte zeigt; nach dem Laden zeichnet _load selbst
    if (old && this._card && old.themes === h.themes && old.locale === h.locale && old.language === h.language && (!c.check || old.states[c.check] === h.states[c.check])) return;
    this._draw();
  }
  get hass() { return this._hass; }
  getCardSize() { return 12; }
  getGridOptions() { return { columns: "full", min_columns: 6, rows: "auto" }; }
  _T(k, v) { return pveText(this._Z.l, k, v); }
  _E(k, v) { return pveEsc(this._T(k, v)); } // Text fürs HTML; Namen und Werte werden dabei mit geschützt
  _n(v, d) { return pveN(v, d, this._Z.z); }
  _s(id) { return id && this._hass && this._hass.states ? this._hass.states[id] : undefined; }
  _now() { return this._config && this._config.debug_now ? new Date(this._config.debug_now) : new Date(); }
  _tz() { return (this._hass && this._hass.config && this._hass.config.time_zone) || undefined; }
  /* Uhrzeit im Format aus dem HA-Profil: „language“ (auch ohne Angabe) nach der Sprache, „system“ nach dem Gerät, „12“, „24“ */
  _clock(ms) {
    const f = this._hass && this._hass.locale && this._hass.locale.time_format, h12 = f === "12" || (f === "system" && new Date(2023, 0, 1, 22).toLocaleTimeString().includes("10"));
    const t = new Date(ms).toLocaleTimeString(this._Z.d, { hour: "2-digit", minute: "2-digit", ...(h12 ? { hourCycle: "h12" } : f === "24" || f === "system" ? { hourCycle: "h23" } : {}) });
    return h12 ? t : this._T("x.clock", { t });
  }
  /* Quellen der Einstrahlung und Flächen, wie sie gelten: aus den Einstellungen, sonst gefunden */
  _sources() {
    const c = this._config, a = c.radiation_alt, auto = this._auto.rad, l = [];
    if (c.radiation) l.push({ id: c.radiation, name: c.radiation_name || this._T("rad") });
    else if (auto) l.push({ id: auto, name: c.radiation_name || pveName(this._hass, auto) || this._T("rad") });
    if (a && !l.some((s) => s.id === a.entity)) l.push({ id: a.entity, name: a.name || (l.length ? this._T("rad2") : pveName(this._hass, a.entity) || this._T("rad")) });
    return l;
  }
  _planes() { return (this._config.planes || this._auto.planes).map((p, i) => ({ ...p, name: String(p.name || this._T("plane", { n: i + 1 })) })); }

  /* ---------- Laden (nur lesen) ---------- */
  async _prefs(h) {
    try { return await h.callWS({ type: "energy/get_prefs" }); } catch (e) {
      if (e && ["not_found", "unknown_command"].includes(e.code)) return null; // Energie-Dashboard nicht eingerichtet
      throw e;
    }
  }
  /* Beginn: Hat eine andere Karte oder die Vorschau davor schon alles geladen, steht es sofort da und wird kurz darauf nachgesehen */
  _start() {
    const h = this._hass;
    if (h.callWS && (this._config.planes || pveLager(h).prefs !== undefined) && this._nimm(h, this._bedarf(h))) this._bald(); else this._load();
  }
  /* Gleich nachsehen, was sich geändert hat; ist die Karte dann schon wieder weg (Vorschau beim Tippen), fragt sie nichts */
  _bald() { clearTimeout(this._zeit); this._offen = true; this._zeit = setTimeout(() => this._load(), PVE_WARTE); }
  /* Was die Karte braucht: Flächen, Strahlungssensoren zur Auswahl, alle Kennungen der Statistik und der Beginn des Zeitraums; leer = etwas fehlt ganz */
  _bedarf(h) {
    const c = this._config, a = c.radiation_alt, planes = c.planes || pveFlaechen(h, pveLager(h).prefs), kand = c.radiation ? [] : pveKandidaten(h, a && a.entity), from = this._now();
    from.setHours(0, 0, 0, 0); from.setDate(from.getDate() - PVE_HIST);
    const rad = [...new Set([c.radiation, ...kand, a && a.entity].filter(Boolean))], leer = !rad.length || !planes.length;
    return { planes, kand, from, leer, ids: leer ? [] : [...new Set([...rad, ...planes.map((p) => p.stat)])] };
  }
  /* Werte aus dem Zwischenspeicher übernehmen; false, wenn dort noch etwas fehlt */
  _nimm(h, q) {
    const S = pveLager(h).stat, E = q.ids.map((id) => S.get(pveFach(q, id)));
    if (E.some((e) => !e || !e.t)) return false;
    const r = Object.fromEntries(E.map((e) => [e.id, e.rows]));
    this._auto = { rad: pveBester(r, q.kand), planes: this._config.planes ? [] : q.planes };
    this._raw = r; this._rawT = this._loadT = Math.min(Date.now(), ...E.map((e) => e.t)); this._from = pveDayKey(+q.from, this._tz());
    this._leer = q.leer; this._nS = Object.keys(h.states || {}).length; this._err = ""; this._calc = null;
    return true;
  }
  async _load() {
    const c = this._config, h = this._hass;
    clearTimeout(this._zeit); this._offen = false;
    if (!c || !h || !h.callWS) return;
    const run = ++this._run;
    this._loadT = Date.now();
    try {
      if (!c.planes) pveLager(h).prefs = (await this._prefs(h)) || null;
      if (run !== this._run) return; // inzwischen neu gefragt
      const q = this._bedarf(h);
      if (!q.leer) await pveHole(h, q);
      if (run !== this._run) return;
      this._nimm(h, q);
    } catch (e) {
      if (run !== this._run) return;
      console.warn("[pv-ertrag] Statistik", e);
      this._err = String((e && (e.message || e.code)) || "?");
      if (this._leer) { this._raw = null; this._leer = false; } // ob noch etwas fehlt, weiß die Karte jetzt nicht
      this._loadT = Date.now() - PVE_RELOAD + PVE_NOCHMAL;
    }
    this._calc = null; this._draw();
  }

  /* ---------- Modell ---------- */
  _model(S, P) {
    const c = this._config, now = this._now(), tz = this._tz(), today = pveDayKey(+now, tz), si = Math.max(0, S.findIndex((s) => s.id === this._srcId)), src = S[si];
    const sig = `${this._rawT}|${src.id}|${today}|${this._Z.l}`;
    if (this._calc && this._calc.sig === sig) return this._calc;
    const raw = this._raw || {}, has = (id) => !!(raw[id] && raw[id].length), u = this._s(src.id), f = u && u.attributes && /^BTU/i.test(u.attributes.unit_of_measurement || "") ? 3.15459 : 1; // BTU/(h⋅ft²) → W/m²
    const days = pveDays(raw[src.id], P.map((p) => ({ rows: raw[p.stat], since: p.since })), { tz, now: +now, f });
    let months = pveMonths(days, P, today), last = pveLastDays(days, P, today, { bright: c.bright_kwh, warn: c.warn_percent });
    const alt = months.some((r) => r.planes.some((p) => p.prev != null)) || last.some((r) => r.planes.some((p) => p.ref != null)); // gibt es irgendwo ein Vorjahr?
    if (!alt) { months = pveTrim(months); last = pveTrim(last); }
    // Achse: gemeinsam für alle Flächen mit kWp; ohne kWp hängt die Zahl von der Größe ab, dann hat jede Fläche ihre eigene
    const vals = (l) => months.flatMap((r) => l.flatMap((i) => [r.planes[i].a, r.planes[i].prev])).filter((v) => v != null), achse = (l, anteil) => { const v = vals(l); return v.length ? pveTicks(Math.min(...v), Math.max(...v), anteil) : null; };
    const mit = P.map((p, i) => i).filter((i) => P[i].kwp > 0), gem = achse(mit);
    return (this._calc = {
      sig, today, src, si, months, last, alt,
      full: months.find((r) => !r.run), // letzter ganzer Monat
      ticks: P.map((p, i) => (p.kwp > 0 ? gem : achse([i], 0.2))),
      linie: alt || P.some((p, i) => vals([i]).length > 1), // ein einzelner Punkt ist noch kein Diagramm
      art: mit.length === P.length ? "kwp" : mit.length ? "mix" : "abs",
      first: S.map((s) => pveFirst(raw[s.id], this._from, tz)), start: alt ? null : pveStart(days, today),
      // was in der Statistik fehlt; ks = die state_class, die einem solchen Sensor fehlt
      miss: [...(has(src.id) ? [] : [[src.name, src.id, "measurement"]]), ...P.filter((p) => !has(p.stat)).map((p) => [p.name, p.stat, "total_increasing"])].map(([n, id, ks]) => ({ n: n === id ? id : `${n} (${id})`, ks: pveOhneKlasse(this._hass, id) ? ks : "" })),
      any: Object.values(days).some((d) => d.g != null && d.e.some((e) => e != null)),
    });
  }

  /* ---------- Zeichnen ---------- */
  _draw() {
    if (!this._config || !this._hass || !this.shadowRoot) return;
    this.toggleAttribute("dark", !!(this._hass.themes && this._hass.themes.darkMode));
    let html;
    try { html = this._html(); } catch (e) { console.warn("[pv-ertrag]", e); html = `<div class="msg">${this._E("err.draw")}</div>`; }
    if (html === this._sig) return;
    this._sig = html;
    if (!this._card) {
      this.shadowRoot.innerHTML = `<style>${PVE_CSS}</style><ha-card></ha-card>`;
      this._card = this.shadowRoot.querySelector("ha-card");
      this._card.addEventListener("click", (ev) => this._click(ev));
      this._card.addEventListener("pointermove", (ev) => this._hover(ev));
      this._card.addEventListener("pointerdown", (ev) => this._hover(ev));
      this._card.addEventListener("pointerleave", () => this._hover(null));
    }
    const tpl = document.createElement("template");
    tpl.innerHTML = `<ha-card>${html}</ha-card>`;
    pveMorph(this._card, tpl.content.firstElementChild);
  }
  _html() {
    this._Z = pveOrt(this._hass, this._config);
    const c = this._config, S = this._sources(), P = (this._P = this._planes()), W = this._w || 1000, n = P.length, pad = W < 640 ? 32 : 48;
    this._pl = Math.max(0, Math.min(this._pl, n - 1));
    // Platz, den eine Tabelle mit allen Flächen nebeneinander braucht; reicht er zweimal, stehen Monate und Tage nebeneinander
    const need = 180 + n * 220, two = n > 0 && W >= 2 * (need + pad), inner = (two ? W / 2 : W) - pad, side = inner >= need;
    const cap = c.title ? `<div class="cap">${pveEsc(c.title)}</div>` : "";
    let body;
    if (!this._raw) {
      body = `${cap ? `<header class="top">${cap}</header>` : ""}<div class="msg"${this._err ? ` role="alert"` : ""}>${this._err ? this._E("load.err", { e: this._err === "?" ? this._T("load.no") : this._err }) : this._E("load")}</div>`;
    } else if (!S.length || !n) {
      const h = (k) => `<p><b>${this._E(k)}</b> ${this._E(`${k}_how`)}</p>`;
      body = `<div class="hint">${cap}<h2>${this._E("card.name")}</h2>${S.length ? "" : h("h.rad")}${n ? "" : h("h.sun")}</div>`;
    } else {
      const M = this._model(S, P), satz = M.any && M.full && (M.alt || M.full.planes.some((p) => p.a != null));
      body = `<header class="top">${cap}${satz ? `<p class="lead">${pveSentence(M.full, P, this._Z, !!M.start).map((p) => (p.w ? `<span class="wa">${pveEsc(p.t)}</span>` : pveEsc(p.t))).join("")}</p>` : ""}${M.start ? `<p${satz ? "" : ` class="lead"`}>${this._E("since", { d: pveDate(M.start.seit, this._Z.d), m: pveMonthYear(M.start.ab, this._Z.s) })}</p>` : ""}${this._srcs(M, S)}</header>`;
      body += M.any ? `<div class="cols">${this._secMonths(M, side, inner)}${this._secDays(M, side)}</div>` : `<div class="msg">${this._empty(M)}</div>`;
      body += this._explain(M);
    }
    return `<div class="pe${W < 640 ? " w1" : ""}${two ? " two" : ""}">${this._alert()}${body}</div>`.replace(/(\d) (%|kWh|kWp)/g, "$1\u00A0$2"); // Zahl und Einheit nicht trennen
  }
  /* Warnzeile: Ergebnis einer eigenen Prüfung (Attribut „warnung“), nur wenn es einen Text gibt */
  _alert() {
    const s = this._s(this._config.check), w = s && s.attributes && s.attributes.warnung != null ? String(s.attributes.warnung).trim() : "";
    return w && !["unknown", "unavailable", "none"].includes(w.toLowerCase()) ? `<div class="al" role="status"><i class="dot"></i><span>${pveEsc(w)}</span></div>` : "";
  }
  /* Quelle der Einstrahlung: Umschalter (nur mit zweiter Quelle) und seit wann sie Werte hat */
  _srcs(M, S) {
    const hint = (i) => { const f = M.first[i]; return f ? this._T(f.open ? "src.open" : "src.since", { d: pveDate(f.key, this._Z.d) }) : this._T("src.none"); };
    if (S.length < 2) return `<div class="srcs">${this._E("src.one", { n: S[0].name, h: hint(0) })}</div>`;
    return `<div class="srcs"><span>${this._E("src.of")}</span><div class="seg" role="group" aria-label="${this._E("src.aria")}">${S.map((s, i) => `<button class="${i === M.si ? "on" : ""}" aria-pressed="${i === M.si}" data-src="${i}">${pveEsc(s.name)}<small>${pveEsc(hint(i))}</small></button>`).join("")}</div></div>`;
  }
  _miss(M, k) { return this._E(k, { l: M.miss.map((x) => x.n).join(", ") }); }
  _klasse(M) { return M.miss.filter((x) => x.ks).map((x) => this._E("e.class", { n: x.n, s: x.ks })); }
  /* „kommt nach dem ersten ganzen Tag“ stimmt nur, wenn die Statistik überhaupt entstehen kann */
  _empty(M) { const k = this._klasse(M); return [M.miss.length ? this._miss(M, "e.miss") : this._E("e.none"), ...(k.length ? k : [this._E("e.soon", { n: PVE_DEF.refDays })])].map((x) => `<p>${x}</p>`).join(""); }
  /* Umschalter der Fläche, wenn die Tabellen nicht alle Flächen nebeneinander fassen */
  _plSeg() {
    return `<div class="seg eq" role="group" aria-label="${this._E("c.plane")}">${this._P.map((p, i) => `<button class="${i === this._pl ? "on" : ""}" aria-pressed="${i === this._pl}" data-pl="${i}">${pveEsc(p.name)}</button>`).join("")}</div>`;
  }
  _proz(n) { return pveProz(n, this._Z.l); }
  /* Kopf und Rahmen einer Tabelle: erste Spalte, Einstrahlung, je gezeigter Fläche die Spalten aus sub(i) */
  _table(side, first, aria, n, sub, rows) {
    const show = side ? this._P.map((p, i) => i) : [this._pl], rad = `${this._E("c.rad")}<small>kWh/m²</small>`;
    const head = side
      ? `<tr><th rowspan="2">${first}</th><th rowspan="2">${rad}</th>${show.map((i) => `<th class="g" colspan="${n}"><span>${pveEsc(this._P[i].name)}</span></th>`).join("")}</tr><tr>${show.map(sub).join("")}</tr>`
      : `<tr><th>${first}</th><th>${rad}</th>${sub(this._pl)}</tr>`;
    return `<table class="tb" aria-label="${aria}"><thead>${head}</thead><tbody>${rows(show)}</tbody></table>`;
  }

  /* ---------- Monate ---------- */
  _secMonths(M, side, inner) {
    const P = this._P, cols = Math.max(1, Math.min(P.length, Math.floor((inner + 28) / 308))), cw = (inner - (cols - 1) * 28) / cols - 30;
    const key = `<div class="ky"><span><i></i>${this._E("c.a")}</span>${M.alt ? `<span><i class="kv"></i>${this._E("k.prev")}</span>` : ""}${M.months.some((r) => r.run) ? `<span><i class="kp"></i>${this._E("k.run")}</span>` : ""}</div>`;
    const charts = M.linie && M.ticks.some(Boolean) ? `${key}<div class="charts" style="--c:${cols}">${P.map((p, i) => (M.ticks[i] ? this._chart(M, i, cw) : "")).join("")}</div>` : "";
    return `<section class="sec mon"><div class="sh"><h2>${this._E("m.title")}</h2><span>${this._E(M.alt ? "m.sub" : "m.sub0")}${M.art === "mix" ? "" : ` (${this._E(`u.${M.art}`)})`}</span></div>${charts}${side || P.length < 2 ? "" : this._plSeg()}<div class="tw">${this._monTable(M, side)}</div>${this._monNotes(M)}</section>`;
  }
  /* je Fläche zwei Linien: Ausbeute der letzten 13 Monate und derselbe Monat ein Jahr zuvor */
  _chart(M, pi, cw) {
    const p = this._P[pi], loc = this._Z.d, rows = [...M.months].reverse(), n = rows.length, T = M.ticks[pi], W = 340, H = 112, R = 9;
    const X = (i) => ((i + 0.5) / n) * W, Y = (v) => R + ((T.hi - v) / (T.hi - T.lo)) * (H - 2 * R);
    const line = (get) => { let d = "", pen = false; rows.forEach((r, i) => { const v = get(r.planes[pi]); if (v == null) { pen = false; return; } d += `${pen ? "L" : "M"}${X(i).toFixed(1)} ${Y(v).toFixed(1)}`; pen = true; }); return d; };
    const dots = (get, cls) => rows.map((r, i) => { const v = get(r.planes[pi]); return v == null ? "" : `<i class="pt${cls}${r.run ? " part" : ""}" style="left:${((X(i) / W) * 100).toFixed(2)}%;top:${((Y(v) / H) * 100).toFixed(2)}%"></i>`; }).join("");
    let grid = "", yl = "";
    for (let k = 0, v = T.lo; v <= T.hi + 1e-9; v = T.lo + ++k * T.step) { grid += `<path class="gr" d="M0 ${Y(v).toFixed(1)}H${W}" vector-effect="non-scaling-stroke"/>`; yl += `<span class="yl" style="top:${((Y(v) / H) * 100).toFixed(2)}%">${this._n(v, T.step === 0.25 ? 2 : T.step >= 1 ? 0 : 1)}</span>`; }
    const every = cw / n >= 30 ? 1 : cw / n >= 15 ? 2 : 3, ax = rows.map((r, i) => ((n - 1 - i) % every ? "" : `<span style="left:${((X(i) / W) * 100).toFixed(2)}%">${pveEsc(pveMonS(r.ym, loc))}</span>`)).join("");
    const h = this._hov != null ? rows[this._hov] : null, hp = h && h.planes[pi], unit = M.art === "mix" ? this._T(p.kwp > 0 ? "u.kwp_s" : "u.abs_s") : "";
    const read = h ? this._T(h.run ? "r.run_now" : "r.now", { m: pveMonLabel(h.ym, loc), a: this._n(hp.a, 2) }) + (hp.prev != null ? this._T("r.prev", { a: this._n(hp.prev, 2) }) : "") : [p.hint, unit].filter(Boolean).join(" · ");
    const cur = line((x) => x.a), prev = line((x) => x.prev);
    return `<div class="cc"><h3>${pveEsc(p.name)} <small>${pveEsc(read)}</small></h3><div class="ch" data-n="${n}"><svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true">${grid}${prev ? `<path class="lv" d="${prev}" vector-effect="non-scaling-stroke"/>` : ""}${cur ? `<path class="lc" d="${cur}" vector-effect="non-scaling-stroke"/>` : ""}${h ? `<path class="cr" d="M${X(this._hov).toFixed(1)} 0V${H}" vector-effect="non-scaling-stroke"/>` : ""}</svg>${dots((x) => x.prev, " pv")}${dots((x) => x.a, "")}${yl}</div><div class="ax">${ax}</div></div>`;
  }
  _monTable(M, side) {
    const unit = (i) => (M.art === "mix" ? `<small>${this._E(this._P[i].kwp > 0 ? "u.kwp_s" : "u.abs_s")}</small>` : "");
    const sub = (i) => `<th class="${side ? "gl" : ""}">${this._E("c.e")}<small>kWh</small></th><th>${this._E("c.a")}${unit(i)}</th>${M.alt ? `<th>${this._E("c.chg")}</th>` : ""}`;
    const pct = (p) => pvePct(p.chg, this._Z.l, this._Z.z), chg = (p) => (p.chg == null ? "–" : p.low ? `<b class="wa">${pct(p)}</b>` : pct(p));
    return this._table(side, this._E("c.month"), this._E(M.alt ? "m.aria" : "m.aria0"), M.alt ? 3 : 2, sub, (show) => M.months.map((r) => `<tr><th scope="row">${pveEsc(pveMonLabel(r.ym, this._Z.d))}${r.run ? ` <small>${this._E("r.run")}</small>` : ""}</th><td>${this._n(r.g, 1)}${r.g != null && r.gn < r.len ? "<sup>1</sup>" : ""}</td>${show.map((i) => { const p = r.planes[i]; return `<td class="${side ? "gl" : ""}">${this._n(p.e, 1)}</td><td>${this._n(p.a, 2)}</td>${M.alt ? `<td>${chg(p)}</td>` : ""}`; }).join("")}</tr>`).join(""));
  }
  _monNotes(M) {
    const l = [], gaps = M.months.filter((r) => r.g != null && r.gn < r.len), all = M.months.flatMap((r) => r.planes);
    if (M.months.some((r) => r.run)) l.push(this._E(M.alt ? "m.run" : "m.run0"));
    if (all.some((p) => p.low)) l.push(`<span class="wa"><b>${this._E("mark")}</b></span> ${this._E("m.low", { p: this._proz(this._n(-PVE_DEF.drop, 0)) })}`);
    if (M.alt ? all.some((p) => p.chg == null) : all.some((p) => p.a == null)) l.push(M.alt ? this._E("m.none") : this._E("m.few", { n: PVE_DEF.refDays }));
    if (gaps.length) l.push(`<sup>1</sup> ${this._E("m.gap", { l: gaps.slice(0, 3).map((r) => this._T("m.gap1", { m: pveMonLabel(r.ym, this._Z.d), n: r.gn, z: r.len })).join(", ") + (gaps.length > 3 ? this._T("m.more") : "") })}`);
    return l.length ? `<div class="fn">${l.map((t) => `<p>${t}</p>`).join("")}</div>` : "";
  }

  /* ---------- Letzte 14 Tage ---------- */
  _secDays(M, side) {
    const n = M.last.length;
    return `<section class="sec day"><div class="sh"><h2>${this._E(n === 1 ? "d.title1" : "d.title", { n })}</h2><span>${this._E(M.alt ? "d.sub" : "d.sub0")}</span></div>${side || this._P.length < 2 ? "" : this._plSeg()}<div class="tw">${this._dayTable(M, side)}</div>${this._dayNotes(M)}</section>`;
  }
  _dayTable(M, side) {
    const sub = () => `<th class="${side ? "gl" : ""}">${this._E("c.e")}<small>kWh</small></th>${M.alt ? `<th>${this._E("c.soll")}<small>kWh</small></th><th>${this._E("c.pct")}</th>` : ""}`;
    const pc = (p) => (p.pct == null ? "–" : p.low ? `<b class="wa">${this._proz(this._n(p.pct, 0))}</b>` : this._proz(this._n(p.pct, 0)));
    return this._table(side, this._E("c.day"), this._E(M.alt ? "d.aria" : "d.aria0"), M.alt ? 3 : 1, sub, (show) => M.last.map((r) => `<tr${r.hell || !M.alt ? "" : ` class="dim"`}><th scope="row">${pveEsc(pveDayLabel(r.key, this._Z.d))}</th><td>${this._n(r.g, 2)}</td>${show.map((i) => { const p = r.planes[i]; return `<td class="${side ? "gl" : ""}">${this._n(p.e, 1)}</td>${M.alt ? `<td>${this._n(p.soll, 1)}</td><td>${pc(p)}</td>` : ""}`; }).join("")}</tr>`).join(""));
  }
  _dayNotes(M) {
    const c = this._config, l = [], dark = M.last.filter((r) => !r.hell).length, all = M.last.flatMap((r) => r.planes);
    if (M.alt && dark) l.push(this._E("d.dark", { g: this._n(c.bright_kwh, 1) }) + (dark === M.last.length ? ` ${this._E("d.dark_all")}` : ""));
    if (all.some((p) => p.low)) l.push(`<span class="wa"><b>${this._E("mark")}</b></span> ${this._E("d.low", { p: this._proz(this._n(c.warn_percent, 0)) })}`);
    if (M.alt && M.last.some((r) => r.g != null && r.planes.some((p) => p.ref == null))) l.push(this._E("d.none", { n: PVE_DEF.refDays }));
    l.push(this._E("d.today"));
    return `<div class="fn">${l.map((t) => `<p>${t}</p>`).join("")}</div>`;
  }

  /* ---------- Erklärung ---------- */
  _explain(M) {
    const c = this._config, P = this._P, t = this._rawT ? this._clock(this._rawT) : "", art = M.art === "abs" ? "abs" : "kwp", p = (s, cls = "") => `<p${cls ? ` class="${cls}"` : ""}>${s}</p>`;
    return `<section class="sec exp"><h2>${this._E("x.title")}</h2>` + p(`<b>${this._E("c.a").replace("\u00AD", "")}</b> ${this._E(`x.${art}`)}`) +
      (M.art === "mix" ? p(this._E("x.mix", { l: P.filter((x) => !(x.kwp > 0)).map((x) => x.name).join(", ") })) : "") + (M.art !== "kwp" && P.length > 1 ? p(this._E("x.add")) : "") +
      p(this._E(`x.winter.${art}`)) + p(this._E("x.why")) + (M.alt ? p(this._E(`x.soll.${art}`, { n: PVE_DEF.span, g: this._n(PVE_DEF.refG, 1) })) : "") +
      (c.notes.length ? `<ul>${c.notes.map((x) => `<li>${pveEsc(x)}</li>`).join("")}</ul>` : "") + (M.any && M.miss.length ? p([this._miss(M, "x.miss"), ...this._klasse(M)].join(" "), "wa") : "") +
      `${p(this._err ? this._E("x.stand_err", { t, e: this._err === "?" ? this._T("load.no") : this._err }) : this._E("x.stand", { t }), "mu")}</section>`;
  }

  /* ---------- Bedienung ---------- */
  _click(ev) {
    const t = ev.target.closest("[data-src], [data-pl]");
    if (!t) return;
    if (t.dataset.pl != null) { this._pl = +t.dataset.pl; return this._draw(); }
    const i = +t.dataset.src, S = this._sources();
    if (!S[i] || (this._calc && i === this._calc.si)) return;
    this._srcId = S[i].id; this._hov = null;
    try { localStorage.setItem(PVE_LS, S[i].id); } catch (e) { /* privates Fenster */ }
    this._draw(); // sofort mit den vorhandenen Werten, dann nachgesehen
    this._load();
  }
  /* Maus oder Finger über einem Diagramm: der Monat darunter wird in allen Diagrammen abgelesen */
  _hover(ev) {
    const ch = ev && ev.composedPath().find((n) => n.classList && n.classList.contains("ch"));
    let i = null;
    if (ch) { const r = ch.getBoundingClientRect(), n = +ch.dataset.n; i = Math.max(0, Math.min(n - 1, Math.floor(((ev.clientX - r.left) / r.width) * n))); }
    if (i === this._hov) return;
    this._hov = i;
    if (!this._raf) this._raf = requestAnimationFrame(() => { this._raf = null; this._draw(); });
  }
}

const PVE_CSS = `
:host { display: block; --fg: var(--primary-text-color, #191919); --mu: var(--secondary-text-color, #666); --card: var(--ha-card-background, var(--card-background-color, #fff)); --pri: var(--primary-color, #03a9f4);
  --ln: 1px solid var(--divider-color, rgba(127,127,127,.25)); --btn: color-mix(in srgb, var(--fg) 4%, transparent);
  --line: #5B5FD6; --prev: color-mix(in srgb, var(--fg) 36%, var(--card)); --amb: #E8A21A; --cwa: #8a5a00; }
:host([dark]) { --line: #8b8ef2; --cwa: #f2b33d; }
ha-card { display: block; overflow: hidden; color: var(--fg); }
.msg, .hint, .fn, .exp ul { display: grid; grid-template-columns: minmax(0, 1fr); } .msg, .hint, .fn, .exp ul, .al, .srcs, .pe h3 { overflow-wrap: anywhere; } /* eine lange Entitäts-ID bricht um, statt alles breiter zu machen */
.msg { padding: 32px; text-align: center; color: var(--mu); gap: 8px; }
.pe, .pe * { box-sizing: border-box; } .pe { font-size: 14px; line-height: 1.4; font-variant-numeric: tabular-nums; overflow-wrap: break-word; }
.pe button { font: inherit; color: inherit; background: none; border: 0; padding: 0; margin: 0; text-align: inherit; cursor: pointer; -webkit-tap-highlight-color: transparent; } .pe button:focus-visible { outline: 2px solid var(--pri); outline-offset: 2px; }
.pe h2 { font-size: 18px; font-weight: 600; margin: 0; } .pe h3 { font-size: 14px; font-weight: 600; margin: 0 0 8px; display: flex; flex-wrap: wrap; justify-content: space-between; gap: 2px 12px; align-items: baseline; } .pe h3 small { font-weight: 400; }
.pe small { font-size: 13px; color: var(--mu); } .pe p { margin: 0; } .mu { color: var(--mu); font-size: 13px; } .pe .wa { color: var(--cwa); } .pe b { font-weight: 600; }
.dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; background: var(--amb); flex: none; }

.al { display: flex; gap: 10px; align-items: baseline; padding: 12px 24px; border-bottom: var(--ln); background: color-mix(in srgb, var(--amb) 14%, transparent); font-weight: 600; }
.top { display: grid; grid-template-columns: minmax(0, 1fr); gap: 12px; padding: 20px 24px; border-bottom: var(--ln); } .cap { color: var(--mu); }
.hint { gap: 12px; padding: 24px; } .hint p { color: var(--mu); max-width: 62em; } .hint b { color: var(--fg); }
.lead { font-size: 20px; font-weight: 600; line-height: 1.3; letter-spacing: -.01em; text-wrap: pretty; max-width: 60em; }
.srcs { display: flex; flex-wrap: wrap; gap: 8px 12px; align-items: center; color: var(--mu); font-size: 13px; }
.seg { display: flex; flex-wrap: wrap; gap: 6px; } .pe .seg button { min-height: 40px; padding: 4px 12px; text-align: center; border: var(--ln); border-radius: 11px; background: var(--btn); color: var(--fg); display: grid; align-content: center; }
.pe .seg .on { background: color-mix(in srgb, var(--pri) 18%, transparent); border-color: var(--pri); font-weight: 600; } .seg small { display: block; font-size: 12px; font-weight: 400; line-height: 1.25; } .pe .seg.eq button { flex: 1 1 30%; min-width: 0; overflow-wrap: anywhere; }

.cols { display: grid; grid-template-columns: minmax(0, 1fr); } .two .cols { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); }
.sec { display: grid; grid-template-columns: minmax(0, 1fr); gap: 14px; align-content: start; padding: 20px 24px; min-width: 0; border-bottom: var(--ln); } .two .day { border-left: var(--ln); } .exp { border-bottom: 0; }
.sh { display: grid; gap: 2px; } .sh span { color: var(--mu); }
.charts { display: grid; gap: 18px 28px; grid-template-columns: repeat(var(--c), minmax(0, 1fr)); } .cc { min-width: 0; }
.ch { position: relative; margin-left: 30px; touch-action: pan-y; cursor: crosshair; } .ch svg { display: block; width: 100%; height: 112px; } .ch path { fill: none; }
.gr { stroke: color-mix(in srgb, var(--fg) 11%, transparent); stroke-width: 1; } .lc, .lv { stroke-width: 2; stroke-linejoin: round; stroke-linecap: round; } .lc { stroke: var(--line); } .lv { stroke: var(--prev); } .cr { stroke: color-mix(in srgb, var(--fg) 35%, transparent); stroke-width: 1; }
.pt { position: absolute; width: 8px; height: 8px; margin: -4px 0 0 -4px; border-radius: 50%; background: var(--line); box-shadow: 0 0 0 2px var(--card); pointer-events: none; } .pt.pv { width: 6px; height: 6px; margin: -3px 0 0 -3px; background: var(--prev); box-shadow: 0 0 0 1.5px var(--card); } .pt.part:not(.pv) { background: var(--card); border: 2px solid var(--line); box-shadow: none; }
.yl { position: absolute; right: calc(100% + 6px); white-space: nowrap; font-size: 12px; line-height: 1; color: var(--mu); transform: translateY(-50%); pointer-events: none; }
.ax { position: relative; height: 18px; margin: 4px 0 0 30px; font-size: 12px; color: var(--mu); } .ax span { position: absolute; transform: translateX(-50%); white-space: nowrap; }
.ky { display: flex; flex-wrap: wrap; gap: 4px 16px; font-size: 13px; color: var(--mu); } .ky span { display: inline-flex; gap: 6px; align-items: center; } .ky i { width: 16px; height: 0; border-top: 2px solid var(--line); } .ky .kv { border-top-color: var(--prev); } .ky .kp { width: 8px; height: 8px; border: 2px solid var(--line); border-radius: 50%; }

.tw { overflow-x: auto; min-width: 0; }
.tb { width: 100%; border-collapse: collapse; font-size: 13px; } .tb th, .tb td { padding: 6px 0 6px 12px; text-align: right; white-space: nowrap; font-weight: 400; border-bottom: var(--ln); } .tb :is(th, td):first-child { text-align: left; padding-left: 0; }
.tb thead th { font-size: 12px; line-height: 1.25; color: var(--mu); vertical-align: bottom; white-space: normal; } .tb thead small { display: block; font-size: 11px; } .tb tbody small { font-size: 12px; } .tb sup { color: var(--mu); line-height: 0; }
.tb thead .g { padding: 0 0 0 24px; border-bottom: 0; } .tb .g span { display: block; padding: 4px 0; border-bottom: var(--ln); text-align: center; font-size: 13px; font-weight: 600; color: var(--fg); } .tb .gl { padding-left: 24px; } .tb thead th.gl { text-align: right; padding-left: 24px; }
.tb tbody tr:last-child > * { border-bottom: 0; } .tb .dim > * { color: color-mix(in srgb, var(--fg) 45%, transparent); }
.fn { gap: 4px; color: var(--mu); font-size: 13px; } .fn sup { line-height: 0; }
.exp p, .exp ul { max-width: 62em; } .exp ul { margin: 0; padding-left: 18px; gap: 4px; }

.w1 .al { padding: 12px 16px; } .w1 :is(.top, .sec, .hint) { padding: 16px; } .w1 .lead { font-size: 18px; } .w1 .tb :is(th, td) { padding-left: 8px; } .w1 .tb :is(th, td):first-child { padding-left: 0; } .w1 .tb tbody th small { display: block; line-height: 1.2; }
`;

/* ---------- Formular ----------
 * Unter jedem Feld steht, was die Karte selbst gefunden hat; geschrieben wird nur, was man ändert. Alles andere aus dem YAML (check, notes,
 * eigene Angaben je Fläche) bleibt unberührt. Wer eine gefundene Fläche ändert, legt damit die Liste der Flächen fest; leeren hebt das auf. */
const PVE_ED_SPR = { de: "Deutsch", en: "English" }, PVE_ED_STD = { bright_kwh: PVE_DEF.bright, warn_percent: PVE_DEF.warn };
class PvErtragEditor extends HTMLElement {
  setConfig(c) {
    const l = pveSprache(this._h, c); pvePruefen(c, l, true);
    if (JSON.stringify(c) !== JSON.stringify(this._c)) this._tipp = {}; // von außen geändert; Home Assistant gibt auch jede eigene Änderung zurück
    this._c = c; this._l = l; this._draw();
  }
  set hass(h) { this._h = h; if (this._c) this._l = pveSprache(h, this._c); if (!this._prefs && !this._ruft) this._holen(); this._draw(); }
  async _holen() {
    this._ruft = true;
    try { this._prefs = (await this._h.callWS({ type: "energy/get_prefs" })) || {}; } catch (e) { this._prefs = {}; }
    this._ruft = false; this._draw();
  }
  _t(k, v) { return pveText(this._l, k, v); }
  _nm(id) { return pveName(this._h, id) || id || ""; }
  _found() { return pveFlaechen(this._h, this._prefs); }
  _planes() { const p = this._c.planes; return Array.isArray(p) && p.length ? p : this._found(); }
  _form() {
    // was gerade im Feld steht, aber so nicht in den Einstellungen (Standardwert, 0 kWp, angefangenes Datum): Sonst leerte sich das Feld mitten im Tippen
    const c = this._c, T = this._tipp, wert = (k, x) => (k in T ? T[k] : x), a = pveAlt(c) || {}, d = { stats: Array.isArray(c.planes) ? c.planes.map((p) => p.stat) : [], alt: a.entity, alt_name: a.name, language: PVE_ED_SPR[c.language] ? c.language : "auto" };
    for (const k of ["radiation", "radiation_name", "bright_kwh", "warn_percent", "title"]) d[k] = wert(k, c[k]);
    this._planes().forEach((p, i) => Object.assign(d, { [`p${i}_name`]: p.name, [`p${i}_kwp`]: wert(`${p.stat}|kwp`, p.kwp), [`p${i}_since`]: wert(`${p.stat}|since`, (pveIso(p.since) == null ? String(p.since) : pveIso(p.since)) || undefined), [`p${i}_hint`]: p.hint }));
    return d;
  }
  _schema() {
    const s = (name, device_class, multiple) => ({ name, selector: { entity: { ...(multiple ? { multiple } : {}), filter: { domain: "sensor", device_class } } } }), text = (name) => ({ name, selector: { text: {} } });
    const zahl = (name, o) => ({ name, selector: { number: { min: 0, mode: "box", ...o } } }), teil = (title, schema) => ({ name: "", type: "expandable", title, schema });
    return [
      s("radiation", "irradiance"), s("stats", "energy", true),
      ...this._planes().map((p, i) => teil(this._t("ed.plane", { n: i + 1, x: this._nm(p.stat) }), [text(`p${i}_name`), zahl(`p${i}_kwp`, { max: 100000, step: 0.01 }), text(`p${i}_since`), text(`p${i}_hint`)])),
      teil(this._t("ed.sec_more"), [text("radiation_name"), s("alt", "irradiance"), ...(pveAlt(this._c) ? [text("alt_name")] : []), zahl("bright_kwh", { max: 12, step: 0.1 }), zahl("warn_percent", { max: 100, step: 1 }), text("title"),
        { name: "language", selector: { select: { mode: "dropdown", options: [{ value: "auto", label: this._t("ed.lang_auto") }, ...Object.entries(PVE_ED_SPR).map(([value, label]) => ({ value, label }))] } } }]),
    ];
  }
  _label(x) { return x.name ? this._t(`ed.${x.name.replace(/^p\d+_/, "")}`) : undefined; }
  // Hilfe unter dem Feld: feste Erklärung und dahinter, was die Karte gefunden hat
  _hilfe(x) {
    const c = this._c, p = /^p(\d+)_(\w+)$/.exec(x.name || ""), kl = (l, s) => l.filter((id) => pveOhneKlasse(this._h, id)).map((id) => this._t("e.class", { n: this._nm(id), s })).join(" "), f = (l) => (l.length ? this._t("ed.found", { x: l.join(", ") }) : this._t("ed.none"));
    if (p) { const q = this._planes()[+p[1]]; return p[2] === "name" ? undefined : this._t(p[2] === "since" && q && `${q.stat}|since` in this._tipp ? "ed.since_bad" : `ed.${p[2]}_h`); }
    if (x.name === "radiation") { if (c.radiation) return kl([c.radiation], "measurement") || undefined; const l = pveKandidaten(this._h, (pveAlt(c) || {}).entity).map((id) => this._nm(id)); return f(l) + (l.length > 1 ? `; ${this._t("ed.longest")}` : ""); }
    if (x.name === "alt") return kl([(pveAlt(c) || {}).entity], "measurement") || this._t("ed.alt_h");
    if (x.name === "stats") return [this._t("ed.stats_h", { n: PVE_FLAECHEN }), Array.isArray(c.planes) && c.planes.length ? "" : f(this._found().map((q) => q.name || q.stat)), kl(this._planes().map((q) => q.stat), "total_increasing")].filter(Boolean).join(" · ");
    return ["bright_kwh", "warn_percent"].includes(x.name) ? this._t(`ed.${x.name}_h`, { x: x.name === "bright_kwh" ? pveN(PVE_DEF.bright, 1, pveOrt(this._h, c).z) : PVE_DEF.warn }) : undefined;
  }
  _draw() {
    if (!this._c || !this._h || !this._prefs || !customElements.get("ha-form")) return;
    if (!this._f) {
      this._f = document.createElement("ha-form");
      this._f.computeLabel = (x) => this._label(x); this._f.computeHelper = (x) => this._hilfe(x);
      this._f.addEventListener("value-changed", (ev) => { ev.stopPropagation(); this._changed(ev.detail.value); });
      this.append(this._f);
    }
    const s = this._schema(), sig = JSON.stringify([this._l, s]);
    this._f.hass = this._h;
    if (sig !== this._sig) { this._sig = sig; this._f.schema = s; } // sonst klappten die Abschnitte bei jeder Änderung neu auf
    this._f.data = this._form();
  }
  _changed(v) {
    const c = this._c, o = this._form(), n = { ...c }, leer = (x) => x === undefined || x === null || x === "", ch = (k) => k in v && JSON.stringify(v[k]) !== JSON.stringify(o[k]) && !(leer(v[k]) && leer(o[k]));
    const setz = (z, k, x) => { if (leer(x)) delete z[k]; else z[k] = x; };
    const merk = (k, x, gilt) => { const { [k]: _, ...T } = this._tipp; this._tipp = gilt || leer(x) ? T : { ...T, [k]: x }; }; // gilt = steht so in den Einstellungen
    for (const k of ["title", "radiation_name", "bright_kwh", "warn_percent"]) if (ch(k)) { const std = v[k] === PVE_ED_STD[k]; setz(n, k, std ? "" : v[k]); merk(k, v[k], !std); }
    if (ch("language")) setz(n, "language", v.language === "auto" ? "" : v.language);
    // mit dem Sensor kommt sein Name mit, solange niemand einen eigenen eingetragen hat
    const mitName = (z, key, k, alt) => { if (leer(z[k]) || z[k] === this._nm(alt)) setz(z, k, leer(v[key]) ? "" : pveName(this._h, v[key])); };
    if (ch("radiation")) { setz(n, "radiation", v.radiation); mitName(n, "radiation", "radiation_name", c.radiation); }
    if (ch("alt") || ch("alt_name")) {
      const a = { ...(pveAlt(c) || {}) };
      if (ch("alt_name")) setz(a, "name", v.alt_name);
      if (ch("alt")) { mitName(a, "alt", "name", a.entity); setz(a, "entity", v.alt); }
      if (a.entity) n.radiation_alt = a; else delete n.radiation_alt;
    }
    // Flächen
    let P = this._planes().map((p) => ({ ...p })), neu = false;
    P.forEach((p, i) => {
      for (const k of ["name", "kwp", "hint"]) if (ch(`p${i}_${k}`)) { const x = v[`p${i}_${k}`], gilt = k !== "kwp" || x > 0; setz(p, k, gilt ? x : ""); merk(`${p.stat}|${k}`, x, gilt); neu = true; }
      const s = `p${i}_since`;
      if (!ch(s)) return;
      const x = String(v[s] == null ? "" : v[s]).trim(), ganz = /^\d{4}-\d{2}-\d{2}$/.test(x) && +x.slice(5, 7) >= 1 && +x.slice(5, 7) <= 12 && pveKey(pveNum(x)) === x;
      merk(`${p.stat}|since`, x, ganz);
      if (!x || ganz) { setz(p, "since", x); neu = true; }
    });
    if (ch("stats")) {
      const soll = v.stats || [], F = this._found();
      this._tipp = Object.fromEntries(Object.entries(this._tipp).filter(([k]) => !k.includes("|") || soll.includes(k.slice(0, k.lastIndexOf("|")))));
      P = (Array.isArray(c.planes) ? P : []).filter((p) => soll.includes(p.stat)); neu = true;
      for (const stat of soll) if (!P.some((p) => p.stat === stat)) { const name = (F.find((p) => p.stat === stat) || {}).name || pveName(this._h, stat); P.push({ stat, ...(name ? { name } : {}) }); }
    }
    // genau das, was die Karte selbst findet, braucht keine Einstellung
    if (neu) { if (!P.length || JSON.stringify(P) === JSON.stringify(this._found())) delete n.planes; else n.planes = P; }
    const anders = JSON.stringify(n) !== JSON.stringify(c);
    this._c = n; this._draw();
    if (anders) this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: n }, bubbles: true, composed: true }));
  }
}

if (!customElements.get("pv-ertrag-card")) {
  customElements.define("pv-ertrag-card", PvErtragCard);
  if (!customElements.get("pv-ertrag-card-editor")) customElements.define("pv-ertrag-card-editor", PvErtragEditor);
  window.customCards = window.customCards || [];
  const l = pveSprache(null, null);
  window.customCards.push({ type: "pv-ertrag-card", name: pveText(l, "card.name"), description: pveText(l, "card.desc"), preview: false, documentationURL: "https://github.com/jdeixi/ha-byd-hvs-hvm-manager#readme" });
  console.info(`%c PV-ERTRAG %c ${PVE_VERSION} `, "background:#5B5FD6;color:#fff;font-weight:600", "background:#333;color:#fff");
}
// Für die Prüfung ohne Browser (tests/pv_ertrag_test.mjs)
if (typeof globalThis !== "undefined" && globalThis.__KARTEN_TEST) Object.assign(globalThis.__KARTEN_TEST, { PVE_T, PVE_DEF, PvErtragCard, PvErtragEditor, pveSprache, pveText, pveOrt, pveN, pvePct, pveDayKey, pveNum, pveKey, pveShift, pvePrevYear, pveMonthKeys, pveMonth, pveMonthYear, pveMonS, pveMonLabel, pveDate, pveDayLabel, pveIso, pveDays, pveYield, pveOneMonth, pveMonths, pveRef, pveTarget, pveLastDays, pveTrim, pveStart, pveSentence, pvePlain, pveTicks, pveFirst, pveKandidaten, pveBester, pveFlaechen, pvePruefen });
