/*
 * Daten-Import für Home Assistant: alte Daten in die Langzeitstatistik übernehmen – ohne Python und ohne Token.
 *   1. BYD-Logger:  Tageslogs JJJJMMTT_BYD_BMS1.log (…_BMS2, …_BMS3) → Zell-Kennzahlen, Sensoren von byd_hvs, Tagesarchiv
 *   2. Solar.web:   Excel-Export (Premium, 5-Minuten-Werte) → Zähler der Energie-Einstellungen (PV, Netz, Akku), Ladestand
 * Gerechnet wird im Browser, die Dateien verlassen den PC nicht. Home Assistant bekommt nur die Stundenwerte.
 *
 * Regeln: Ohne „Übernehmen“ wird nichts geschrieben. Geschrieben werden nur Stunden, für die es noch keinen Wert gibt;
 * Zähler nur vor dem ersten vorhandenen Wert. Ein zweiter Lauf ändert nichts. Vorher wird eine Sicherung heruntergeladen,
 * und jeder Import lässt sich auf der Karte rückgängig machen (dafür braucht es Home Assistant 2026.11 oder neuer).
 *
 * type: custom:daten-import-card
 * language: auto            # auto (= HA), de oder en
 * time_zone: Europe/Vienna  # Zeitzone der Dateien, Standard: Zeitzone von Home Assistant
 * entities:                 # nur nötig, wenn die Kennzahl-Sensoren anders heißen
 *   spread: sensor.akku_zellen_spreizung
 *   weak: sensor.akku_schwachste_zelle_abweichung
 *   lowest: sensor.akku_tiefste_zellspannung
 *   highest: sensor.akku_hochste_zellspannung
 */
const DI_VERSION = "0.3.5";

// I18N-START (von tools/i18n_merge.py erzeugt – Texte nur in daten-import.i18n.json ändern)
const DI_I18N = {
  "de":{"title":"Alte Daten übernehmen","tab.byd":"BYD-Logger","tab.sw":"Solar.web","admin":"Der Daten-Import geht nur mit einem Administrator-Konto.","pick.byd":"Wähle den Ordner mit den Tageslogs des BYD-Loggers, z. B. 20260125_BYD_BMS1.log. Es dürfen andere Dateien dabei sein.","pick.sw":"Wähle die Excel-Dateien aus Solar.web Premium (5-Minuten-Werte). Nimm alle Jahre auf einmal.","pick.local":"Gerechnet wird in diesem Browser. Die Dateien verlassen dein Gerät nicht, und bis „Übernehmen“ wird nichts geschrieben.","pick.folder":"Ordner wählen","pick.files":"Dateien wählen","pick.drop":"… oder hierher ziehen","pick.tz":"Zeitzone der Dateien","read.byd":"Lese Tageslogs: {what}","read.sw":"Lese {what}","read.ha":"Vergleiche mit Home Assistant …","stop":"Abbrechen","back":"Andere Dateien","go":"Übernehmen …","sum.byd":{"one":"{n} Tag gelesen ({from} – {to}), {t}","other":"{n} Tage gelesen ({from} – {to}), {t}"},"sum.towers":{"one":"{n} Turm","other":"{n} Türme"},"sum.skipped":{"one":"{n} Tag ausgelassen (leer oder Log eines Turms fehlt)","other":"{n} Tage ausgelassen (leer oder Log eines Turms fehlt)"},"sum.sw":"Export vom {from} bis {to}","sum.cmp":"Gegenprobe: Stunden, die in der Datei und in Home Assistant stehen, werden verglichen. Geschrieben werden nur fehlende Stunden.","sum.towers_note":"Bei mehreren Türmen werden Ladestand, Leistung, Strom und Akkuspannung ausgelassen: Im Log stehen sie nur je Turm.","grp.key":"Zell-Kennzahlen","grp.byd":"Sensoren von byd_hvs","grp.energy":"Zähler der Energie-Einstellungen","grp.soc":"Ladestand","grp.arch":"Tagesarchiv für „Tag abspielen“","k.spread":"Spreizung der Zellen","k.weak":"Schwächste Zelle","k.lowest":"Tiefste Zellspannung","k.highest":"Höchste Zellspannung","r.new":{"one":"{n} neue Stunde","other":"{n} neue Stunden"},"r.range":"{from} – {to}","r.kwh":"{v} kWh","r.none":"Schon vollständig","r.none_sum":"Schon vollständig: Home Assistant hat Werte ab {from}, davor enthält die Datei nichts.","r.no_stats":"Dieser Sensor hat noch keine Langzeitstatistik. Er muss mindestens eine volle Stunde laufen.","r.bad_unit":"Die Einheit {unit} passt nicht zu diesen Werten.","r.missing":"Sensor nicht gefunden. Anderen Sensor eintragen oder erst anlegen:","r.no_source":"Keine passende Spalte ausgewählt.","r.gap":{"one":"Zwischen Export und erstem Wert in Home Assistant fehlt {n} Tag.","other":"Zwischen Export und erstem Wert in Home Assistant fehlen {n} Tage."},"r.ids":"nicht übernehmen","cmp.ok":"Gegenprobe passt","cmp.bad":{"one":"Gegenprobe mit Home Assistant: passt nicht ({n} gemeinsame Stunde, {d}). Ist das der richtige Sensor und die richtige Spalte?","other":"Gegenprobe mit Home Assistant: passt nicht ({n} gemeinsame Stunden, {d}). Ist das der richtige Sensor und die richtige Spalte?"},"cmp.none":"Keine Gegenprobe möglich (keine gemeinsamen Stunden). Bitte prüfen, ob die Spalte stimmt, und dann den Haken setzen.","cmp.diff":"im Mittel {v} Abweichung","cmp.total":"Summe {v} %","ch.mpp":"PV MPPT {n}","ch.mpp_dev":"PV MPPT {n} – {device}","ch.pv_total":"PV gesamt","ch.ac":"Wechselrichter AC gesamt","ch.ac_dev":"Wechselrichter AC – {device}","ch.grid_in":"Netzbezug (Smart Meter)","ch.grid_out":"Einspeisung (Smart Meter)","ch.grid_in_flow":"Netzbezug (ohne Netzladung des Akkus)","ch.grid_out_flow":"Einspeisung","ch.bat_in":"Akku geladen","ch.bat_out":"Akku entladen","ch.raw":"Spalte: {name}","ch.other":"Einzelne Spalten","a.none":"Nichts zu tun – alle Tage sind schon im Archiv.","a.new":{"one":"{n} neuer Tag","other":"{n} neue Tage"},"a.missing":"Dafür braucht es die Begleit-Integration „BYD HVS/HVM Logger“ ab Version 0.6.0.","y.year":"Jahr","y.title":"Neue Werte je Jahr in kWh (zum Vergleich mit Solar.web)","old_ha":"Zum Übernehmen braucht es Home Assistant 2026.11 oder neuer. Erst ab dann lassen sich übernommene Werte wieder löschen. Die Vorschau geht auch so.","app":"Zum Übernehmen bitte Home Assistant in einem Browser am PC öffnen: Die App kann die Sicherung nicht speichern.","ask.title":"Jetzt übernehmen?","ask.text":{"one":"{n} Stundenwert wird geschrieben. Vorher lädt der Browser eine Sicherung der betroffenen Statistik herunter. Du kannst den Import später auf dieser Karte rückgängig machen.","other":"{n} Stundenwerte werden geschrieben. Vorher lädt der Browser eine Sicherung der betroffenen Statistik herunter. Du kannst den Import später auf dieser Karte rückgängig machen."},"ask.days":{"one":"Dazu kommt {n} Tag im Tagesarchiv.","other":"Dazu kommen {n} Tage im Tagesarchiv."},"ask.sum":"Bei Zählern steigt dabei die laufende Summe in Home Assistant um die alten Werte. Der Verbrauch je Stunde bleibt, wie er ist.","ask.go":"Sichern und übernehmen","w.backup":"Sichere vorhandene Statistik …","w.write":"Schreibe {name} …","w.days":"Schreibe Tagesarchiv: {a} von {b} …","w.keep":"Bitte diese Seite offen lassen.","w.undo":"Nehme Import zurück: {name} …","done":{"one":"Fertig: {n} Stundenwert übernommen und geprüft.","other":"Fertig: {n} Stundenwerte übernommen und geprüft."},"done.days":{"one":"{n} Tag ist im Tagesarchiv dazugekommen. Seine Kennzahlen rechnet die Begleit-Integration in den nächsten Nächten nach.","other":"{n} Tage sind im Tagesarchiv dazugekommen. Ihre Kennzahlen rechnet die Begleit-Integration in den nächsten Nächten nach."},"undone":"Der Import ist zurückgenommen.","runs":"Frühere Importe","runs.row":"{date}: {what}","runs.hours":{"one":"{n} Stunde","other":"{n} Stunden"},"runs.days":{"one":"{n} Archivtag","other":"{n} Archivtage"},"runs.broken":"Dieser Import wurde unterbrochen. Bitte zurücknehmen und neu starten.","runs.undo":"Rückgängig machen","runs.sure":"Alle Werte dieses Imports löschen?","runs.yes":"Ja, zurücknehmen","runs.order":"Importe werden von neu nach alt zurückgenommen.","no":"Nein","err":"Das hat nicht geklappt","err.no_logs":"Keine Tageslogs gefunden. Gesucht werden Dateien wie 20260125_BYD_BMS1.log.","err.logs_empty":"In den Logs stehen keine lesbaren Messungen.","err.stopped":"Abgebrochen.","err.not_xlsx":"{file} ist keine Excel-Datei (xlsx). Bitte in Solar.web als Excel exportieren.","err.no_xlsx":"Keine Excel-Dateien (xlsx) ausgewählt.","err.sw_format":"{file} sieht nicht wie ein Export aus Solar.web aus: In der zweiten Zeile fehlt das Datumsformat.","err.sw_no_energy":"{file} enthält keine Energie-Spalten in Wh. Bitte beim Export die Energie-Kanäle auswählen.","err.sw_step":"{file} enthält keine 5-Minuten-Werte. Bitte in Solar.web mit 5-Minuten-Auflösung exportieren.","err.tz":"Die Zeitzone {tz} gibt es nicht.","err.no_targets":"In den Energie-Einstellungen von Home Assistant sind noch keine Zähler eingetragen.","err.changed":"Die Statistik von {name} hat sich seit der Vorschau geändert. Bitte die Dateien neu einlesen.","err.timeout":"Home Assistant hat die Werte von {name} nach 10 Minuten noch nicht gespeichert. Den Import unten zurücknehmen und später neu starten.","err.undo_sum":"Die Summe von {name} wurde seit dem Import von anderer Stelle geändert. Ich habe sie nicht angefasst. Im Zweifel hilft nur eine Sicherung von Home Assistant.","err.archive":"Das Tagesarchiv ließ sich nicht schreiben: {why}","card.name":"Daten-Import","card.desc":"Alte Daten aus BYD-Logger und Fronius Solar.web in die Langzeitstatistik übernehmen","pc":"<b>Bitte am PC öffnen.</b> Der Import braucht einen Browser am PC: Er wählt einen ganzen Ordner und lädt vorher eine Sicherung herunter. Am Handy und in der App geht beides oft nicht."},
  "en":{"title":"Import old data","tab.byd":"BYD-Logger","tab.sw":"Solar.web","admin":"The data import only works with an administrator account.","pick.byd":"Choose the folder with the day logs of the BYD-Logger, e.g. 20260125_BYD_BMS1.log. Other files in it do no harm.","pick.sw":"Choose the Excel files from Solar.web Premium (5-minute values). Take all years at once.","pick.local":"Everything is calculated in this browser. The files never leave your device, and nothing is written until you press \"Import\".","pick.folder":"Choose folder","pick.files":"Choose files","pick.drop":"… or drop them here","pick.tz":"Time zone of the files","read.byd":"Reading day logs: {what}","read.sw":"Reading {what}","read.ha":"Comparing with Home Assistant …","stop":"Cancel","back":"Other files","go":"Import …","sum.byd":{"one":"{n} day read ({from} – {to}), {t}","other":"{n} days read ({from} – {to}), {t}"},"sum.towers":{"one":"{n} tower","other":"{n} towers"},"sum.skipped":{"one":"{n} day skipped (empty or log of one tower missing)","other":"{n} days skipped (empty or log of one tower missing)"},"sum.sw":"Export from {from} to {to}","sum.cmp":"Check: hours found both in the file and in Home Assistant are compared. Only missing hours are written.","sum.towers_note":"With several towers, state of charge, power, current and battery voltage are left out: the log only has them per tower.","grp.key":"Cell key figures","grp.byd":"byd_hvs sensors","grp.energy":"Meters of the energy settings","grp.soc":"State of charge","grp.arch":"Daily archive for \"play back a day\"","k.spread":"Cell spread","k.weak":"Weakest cell","k.lowest":"Lowest cell voltage","k.highest":"Highest cell voltage","r.new":{"one":"{n} new hour","other":"{n} new hours"},"r.range":"{from} – {to}","r.kwh":"{v} kWh","r.none":"Already complete","r.none_sum":"Already complete: Home Assistant has values from {from}, and the file has nothing before that.","r.no_stats":"This sensor has no long-term statistics yet. It has to run for at least one full hour.","r.bad_unit":"The unit {unit} does not fit these values.","r.missing":"Sensor not found. Enter another sensor or create it first:","r.no_source":"No matching column selected.","r.gap":{"one":"{n} day is missing between the export and the first value in Home Assistant.","other":"{n} days are missing between the export and the first value in Home Assistant."},"r.ids":"do not import","cmp.ok":"Matches Home Assistant","cmp.bad":{"one":"Check against Home Assistant: does not match ({n} shared hour, {d}). Is this the right sensor and the right column?","other":"Check against Home Assistant: does not match ({n} shared hours, {d}). Is this the right sensor and the right column?"},"cmp.none":"No check possible (no hours in common). Please make sure the column is right, then tick the box.","cmp.diff":"{v} deviation on average","cmp.total":"total {v} %","ch.mpp":"PV MPPT {n}","ch.mpp_dev":"PV MPPT {n} – {device}","ch.pv_total":"PV total","ch.ac":"Inverter AC total","ch.ac_dev":"Inverter AC – {device}","ch.grid_in":"Grid import (smart meter)","ch.grid_out":"Grid export (smart meter)","ch.grid_in_flow":"Grid import (without charging the battery from the grid)","ch.grid_out_flow":"Grid export","ch.bat_in":"Battery charged","ch.bat_out":"Battery discharged","ch.raw":"Column: {name}","ch.other":"Single columns","a.none":"Nothing to do – all days are already in the archive.","a.new":{"one":"{n} new day","other":"{n} new days"},"a.missing":"This needs the companion integration \"BYD HVS/HVM Logger\" version 0.6.0 or later.","y.year":"Year","y.title":"New values per year in kWh (to compare with Solar.web)","old_ha":"Importing needs Home Assistant 2026.11 or later. Only then can imported values be deleted again. The preview works anyway.","app":"To import, please open Home Assistant in a browser on a PC: the app cannot save the backup.","ask.title":"Import now?","ask.text":{"one":"{n} hourly value will be written. First the browser downloads a backup of the affected statistics. You can undo the import later on this card.","other":"{n} hourly values will be written. First the browser downloads a backup of the affected statistics. You can undo the import later on this card."},"ask.days":{"one":"Plus {n} day in the daily archive.","other":"Plus {n} days in the daily archive."},"ask.sum":"For meters, the running total in Home Assistant rises by the old values. The consumption per hour stays as it is.","ask.go":"Back up and import","w.backup":"Backing up existing statistics …","w.write":"Writing {name} …","w.days":"Writing daily archive: {a} of {b} …","w.keep":"Please keep this page open.","w.undo":"Undoing import: {name} …","done":{"one":"Done: {n} hourly value imported and checked.","other":"Done: {n} hourly values imported and checked."},"done.days":{"one":"{n} day was added to the daily archive. The companion integration calculates its key figures over the next nights.","other":"{n} days were added to the daily archive. The companion integration calculates their key figures over the next nights."},"undone":"The import has been undone.","runs":"Earlier imports","runs.row":"{date}: {what}","runs.hours":{"one":"{n} hour","other":"{n} hours"},"runs.days":{"one":"{n} archive day","other":"{n} archive days"},"runs.broken":"This import was interrupted. Please undo it and start again.","runs.undo":"Undo","runs.sure":"Delete all values of this import?","runs.yes":"Yes, undo","runs.order":"Imports are undone from newest to oldest.","no":"No","err":"That did not work","err.no_logs":"No day logs found. Looking for files like 20260125_BYD_BMS1.log.","err.logs_empty":"The logs contain no readable measurements.","err.stopped":"Cancelled.","err.not_xlsx":"{file} is not an Excel file (xlsx). Please export as Excel in Solar.web.","err.no_xlsx":"No Excel files (xlsx) selected.","err.sw_format":"{file} does not look like a Solar.web export: the date format in the second row is missing.","err.sw_no_energy":"{file} has no energy columns in Wh. Please select the energy channels for the export.","err.sw_step":"{file} does not have 5-minute values. Please export with a resolution of 5 minutes in Solar.web.","err.tz":"There is no time zone {tz}.","err.no_targets":"No meters are set up in the energy settings of Home Assistant yet.","err.changed":"The statistics of {name} have changed since the preview. Please read the files again.","err.timeout":"Home Assistant has not stored the values of {name} after 10 minutes. Undo the import below and start again later.","err.undo_sum":"The total of {name} was changed elsewhere since the import. It was left untouched. If in doubt, restore a Home Assistant backup.","err.archive":"The daily archive could not be written: {why}","card.name":"Data import","card.desc":"Bring old data from the BYD logger and Fronius Solar.web into the long-term statistics","pc":"<b>Please open this on a PC.</b> The import needs a browser on a PC: it picks a whole folder and downloads a backup first. On a phone and in the app, both often do not work."}
};
// I18N-END

const DI_H = 3600000;
const diIso = (ms) => new Date(ms).toISOString();

/* =====================================================================================================================
 * Rechenkern – ohne Home Assistant und ohne Oberfläche (läuft auch in Node, siehe dev/daten-import/)
 * =================================================================================================================== */

// Fehler mit übersetzbarem Text: key = Schlüssel in daten-import.i18n.json
class DiError extends Error {
  constructor(key, vars) { super(key); this.key = key; this.vars = vars || {}; }
}

// Zwischendurch dem Browser Luft lassen (MessageChannel statt setTimeout: wird im Hintergrund-Reiter nicht gedrosselt)
function diBreath() {
  return new Promise((ok) => {
    const c = new MessageChannel();
    c.port1.onmessage = () => { c.port1.close(); ok(); };
    c.port2.postMessage(0);
  });
}

/* ---------- Ortszeit → UTC ---------- */
// naive = Ortszeit als Zahl, so als wäre sie UTC. Springt die Uhr zurück (Ende der Sommerzeit), gehören die doppelten
// Zeiten zur zweiten Stunde.
class DiClock {
  constructor(tz) {
    this.f = new Intl.DateTimeFormat("en-US", { timeZone: tz, hourCycle: "h23", year: "numeric", month: "numeric", day: "numeric", hour: "numeric", minute: "numeric", second: "numeric" });
    this.cache = new Map();
    this.restart();
  }
  restart() { this.prev = null; this.fold = false; } // neue Datei
  _off(ms) {
    const p = {};
    for (const x of this.f.formatToParts(new Date(ms))) p[x.type] = x.value;
    return Date.UTC(+p.year, +p.month - 1, +p.day, +p.hour, +p.minute, +p.second) - Math.floor(ms / 1000) * 1000;
  }
  _offs(naive) {
    const k = Math.floor(naive / 1800000);
    let o = this.cache.get(k);
    if (!o) {
      const n = k * 1800000, a = this._off(n - 86400000), b = this._off(n + 86400000);
      const va = this._off(n - a) === a, vb = this._off(n - b) === b;
      o = a === b || va === vb ? (va && a !== b ? [a, b] : [a, a]) : va ? [a, a] : [b, b];
      this.cache.set(k, o);
    }
    return o;
  }
  utc(naive) {
    const [a, b] = this._offs(naive);
    if (this.prev !== null && naive < this.prev - 60000) this.fold = true;
    if (a === b) this.fold = false;
    this.prev = naive;
    return naive - (this.fold ? b : a);
  }
  doubled(naive) { const [a, b] = this._offs(naive); return a !== b; } // Stunde, die es an diesem Tag zweimal gibt
}

/* ---------- BYD-Logger: Tageslogs ---------- */
const DI_LOG = /^(\d{8})_BYD_BMS(\d)\.log$/i;
const DI_SEC = /^(\d{8})_BYD_BMS(\d)_SEC\.log$/i;
const diStamp = (s) => Date.UTC(+s.slice(0, 4), +s.slice(5, 7) - 1, +s.slice(8, 10), +s.slice(11, 13), +s.slice(14, 16), +s.slice(17, 19));

// Dateiliste → [{ day: "JJJJMMTT", bms: {1: Datei, …}, sec: {1: Datei, …} }]
function diLogDays(files) {
  const days = new Map();
  for (const f of files) {
    const m = DI_LOG.exec(f.name) || DI_SEC.exec(f.name);
    if (!m) continue;
    if (!days.has(m[1])) days.set(m[1], { day: m[1], bms: {}, sec: {} });
    days.get(m[1])[DI_SEC.test(f.name) ? "sec" : "bms"][m[2]] = f;
  }
  return [...days.values()].filter((d) => Object.keys(d.bms).length).sort((a, b) => (a.day < b.day ? -1 : 1));
}

// Eine BMS-Logdatei → { mods, rows: [{ t, cells (V), soc, p (W, + = Entladen), u, tmin, tmax }] }. Die Spalten werden über
// die Kopfzeile gefunden, damit HVS (32 Zellen je Modul) und HVM (16) mit beliebig vielen Modulen gehen.
function diParseBms(text, clock) {
  clock.restart();
  const rows = [];
  let cols = null, x = null, mods = 0;
  for (let ln of text.split("\n")) {
    if (ln.charCodeAt(ln.length - 1) === 13) ln = ln.slice(0, -1);
    if (ln.startsWith("date\t")) {
      const h = ln.split("\t");
      cols = h.map((c, i) => [/^Ucell(\d+)$/.exec(c), i]).filter((c) => c[0]).sort((a, b) => a[0][1] - b[0][1]).map((c) => c[1]);
      x = Object.fromEntries([["soc", "SOC"], ["p", "P"], ["u", "U"], ["tmin", "tmin"], ["tmax", "tmax"]].map(([k, n]) => [k, h.indexOf(n)]));
      mods = h.filter((c) => /^Um_Av\d+$/.test(c)).length;
      continue;
    }
    const c0 = ln.charCodeAt(0);
    if (!cols || !cols.length || c0 < 48 || c0 > 57) continue;
    const f = (ln.includes(",") ? ln.replace(/,/g, ".") : ln).split("\t");
    const naive = diStamp(f[0]);
    if (f.length <= cols[cols.length - 1] || !Number.isFinite(naive)) continue;
    const cells = new Array(cols.length);
    let lo = Infinity, hi = -Infinity;
    for (let i = 0; i < cols.length; i++) {
      const v = f[cols[i]] === "" ? NaN : +f[cols[i]];
      cells[i] = v;
      if (!(v >= lo)) lo = v;
      if (!(v <= hi)) hi = v;
    }
    if (!(lo >= 2) || !(hi <= 4)) continue; // Lesefehler oder leere Zeile
    const num = (k) => { const v = x[k] < 0 || f[x[k]] === "" ? NaN : +f[x[k]]; return Number.isFinite(v) ? v : null; };
    rows.push({ t: clock.utc(naive), cells, lo, hi, soc: num("soc"), p: num("p"), u: num("u"), tmin: num("tmin"), tmax: num("tmax") });
  }
  return { mods, rows };
}

// Ausgleich aus …_SEC.log: Map(2-Minuten-Schritt → 16-Bit-Worte BAL0…); dazu out.ul: Map(Schritt → Link-Spannung in V)
function diParseSec(text, clock, step) {
  clock.restart();
  const out = new Map();
  out.ul = new Map();
  for (const ln of text.split("\n")) {
    const c0 = ln.charCodeAt(0);
    if (c0 < 48 || c0 > 57) continue;
    const f = ln.trimEnd().split("\t"), naive = diStamp(f[0]);
    if (!Number.isFinite(naive)) continue;
    const k = Math.floor(clock.utc(naive) / 1000 / step), ul = f[1] === undefined || f[1] === "" ? NaN : +f[1].replace(",", ".");
    out.set(k, f.slice(4).filter((v) => v !== "").map(Number));
    if (Number.isFinite(ul)) out.ul.set(k, ul);
  }
  return out;
}

// Zeilen mehrerer Türme zeitlich zusammenführen: zu jeder Zeile des ersten die nächste der anderen (±15 s)
function diMergeTowers(per) {
  const nr = Object.keys(per).sort(), base = per[nr[0]].rows, others = nr.slice(1).map((n) => per[n].rows);
  if (!others.length) return base.map((r) => ({ ...r, tw: [r] }));
  const ptr = others.map(() => 0), out = [];
  for (const r of base) {
    const tw = [r];
    for (let j = 0; j < others.length; j++) {
      const rows = others[j];
      let p = ptr[j];
      while (p + 1 < rows.length && Math.abs(rows[p + 1].t - r.t) <= Math.abs(rows[p].t - r.t)) p++;
      ptr[j] = p;
      if (!rows.length || Math.abs(rows[p].t - r.t) > 15000) break;
      tw.push(rows[p]);
    }
    if (tw.length === nr.length) {
      out.push({ ...r, tw, cells: [].concat(...tw.map((x) => x.cells)), lo: Math.min(...tw.map((x) => x.lo)), hi: Math.max(...tw.map((x) => x.hi)) });
    }
  }
  return out;
}

const diRnd = (v) => { const r = Math.round(v); return Math.abs(v % 1) === 0.5 && r % 2 ? r - 1 : r; }; // wie Python: ,5 zur geraden Zahl
// Ladestand des ganzen Akkus aus dem Ladestand je Turm, gewichtet nach Modulzahl (ab 0.3.1); null, wenn ein Turm keinen
// Wert hat. In Zehntelprozent gerechnet, ,5 zur geraden Zahl – gleich wie soc_mean in byd_log_import.py.
const diSocMean = (s, m) => (s.length && s.length === m.length && s.every((v) => v !== null && v !== undefined)
  ? diRnd(s.reduce((a, v, i) => a + diRnd(v * 10) * m[i], 0) / m.reduce((a, v) => a + v, 0)) / 10 : null);
const diMedian = (a) => { const s = Float64Array.from(a).sort(), n = s.length; return n % 2 ? s[n >> 1] : (s[n / 2 - 1] + s[n / 2]) / 2; };

// Werte einer Messung je Ziel. Rundung wie byd_hvs: Ladestand ganze Prozent abgerundet, Zellspannung in V auf 10 mV
// abgerundet. Ladestand, Leistung, Strom und Spannung der Anlage stehen nur bei einem Turm eindeutig im Log.
function diByd(r) {
  const med = diMedian(r.cells), hi = Math.round(r.hi * 1000), lo = Math.round(r.lo * 1000), one = r.tw.length === 1;
  const v = {
    spread: (r.hi - r.lo) * 1000, weak: (r.lo - med) * 1000, lowest: r.lo, highest: r.hi,
    max_voltage: Math.floor(hi / 10) / 100, min_voltage: Math.floor(lo / 10) / 100, voltage_difference: (Math.floor(hi / 10) - Math.floor(lo / 10)) / 100,
    min_temperature: null, max_temperature: null,
  };
  const t = r.tw.filter((x) => x.tmin !== null && x.tmax !== null);
  if (t.length === r.tw.length) { v.min_temperature = Math.min(...t.map((x) => x.tmin)); v.max_temperature = Math.max(...t.map((x) => x.tmax)); }
  if (one) {
    v.soc = r.soc === null ? null : Math.floor(r.soc);
    v.power = r.p;
    v.current = r.p === null || !r.u ? null : r.p / r.u;
    v.battery_voltage = r.u;
  }
  r.tw.forEach((x, i) => { v[`max_cell_voltage_mv_${i + 1}`] = Math.round(x.hi * 1000); v[`min_cell_voltage_mv_${i + 1}`] = Math.round(x.lo * 1000); });
  return v;
}

// Sammelt Messwerte je Stunde: Schlüssel → Map(Stunde → [n, Summe, Min, Max])
class DiHours {
  constructor() { this.k = {}; }
  add(h, vals) {
    for (const key in vals) {
      const v = vals[key];
      if (v === null || v === undefined) continue;
      const m = this.k[key] || (this.k[key] = new Map()), a = m.get(h);
      if (!a) m.set(h, [1, v, v, v]);
      else { a[0]++; a[1] += v; if (v < a[2]) a[2] = v; if (v > a[3]) a[3] = v; }
    }
  }
  // Schlüssel → Map(Stunde → {mean, min, max}); Stunden mit zu wenigen Messungen (Lücke im Log) fallen weg
  result() {
    const out = {};
    for (const key in this.k) {
      const m = this.k[key], typ = diMedian([...m.values()].map((a) => a[0])), need = Math.max(3, Math.min(30, typ * 0.1));
      out[key] = new Map([...m].filter(([, a]) => a[0] >= need).sort((a, b) => a[0] - b[0]).map(([h, a]) => [h, { mean: a[1] / a[0], min: a[2], max: a[3] }]));
    }
    return out;
  }
}

/* ---------- Tagesarchiv („Tag abspielen“) – gleiches Format wie archiv/akku_archiv.py ---------- */
const DI_B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
const diEnc = (cells) => cells.map((v) => { const x = Math.max(0, Math.min(4095, diRnd(v * 1000) - 2000)); return DI_B64[x >> 6] + DI_B64[x & 63]; }).join("");
// Logger: Wort w, Bit b (LSB) = Zelle w·16+b+1 → Hex in der Schreibweise importierter Tage: Zeichen 0 = Zellen 1–4,
// höchstes Bit = niedrigste Zelle. Das ist NICHT die Schreibweise von byd_hvs (dort stehen die 16-Bit-Worte roh).
// Die Karte Akku-Zellen rechnet Tage mit src „logger“ beim Laden um (ab 0.26.1), das Archiv-Skript beim Zusammenführen
// (ab 1.6.1) – hier also nichts ändern, sonst stimmen schon importierte Tage nicht mehr.
function diBal(words, n) {
  const bits = new Array(n).fill(0);
  (words || []).forEach((w, i) => { for (let b = 0; b < 16; b++) if (i * 16 + b < n && (w >> b) & 1) bits[i * 16 + b] = 1; });
  if (!bits.includes(1)) return "";
  while (bits.length % 4) bits.push(0);
  let s = "";
  for (let i = 0; i < bits.length; i += 4) s += ((bits[i] << 3) | (bits[i + 1] << 2) | (bits[i + 2] << 1) | bits[i + 3]).toString(16);
  return s;
}
// Ein Tag → { file: Tagesdatei, entry: Zeile für index.json } oder null (zu wenige Messungen)
function diArchiveDay(day, per, rows, secs, step = 120) {
  if (rows.length < 30) return null;
  const nr = Object.keys(per).sort(), meta = nr.map((n) => { const c = per[n].rows[0].cells.length, m = per[n].mods || 1; return { t: +n, modules: m, per: Math.floor(c / m), cells: c }; });
  let sp = 0, sw = 0, lo = Infinity;
  const W = new Map();
  for (const r of rows) {
    const k = Math.floor(r.t / 1000 / step), w = W.get(k);
    sp = Math.max(sp, (r.hi - r.lo) * 1000); sw = Math.min(sw, (r.lo - diMedian(r.cells)) * 1000); lo = Math.min(lo, r.lo * 1000);
    W.set(k, { r, lo: Math.min(w ? w.lo : Infinity, r.lo * 1000) });
  }
  const keys = [...W.keys()].sort((a, b) => a - b), t0 = Math.floor(W.get(keys[0]).r.t / 1000), multi = meta.length > 1;
  // Ladestand: bei einem Turm der Wert aus dem Log, bei mehreren das Mittel nach Modulzahl (im Log steht je BMS nur der
  // Ladestand seines Turms; bis 0.3.0 stand hier der von Turm 1)
  const mods = meta.map((m) => m.modules), socOf = (r) => (multi ? diSocMean(r.tw.map((x) => x.soc), mods) : r.soc);
  // Temperaturen: bei mehreren Türmen die tiefste/höchste aller Türme (ab 0.3.2, bis 0.3.1 Turm 1), null, wenn ein Turm keinen
  // Wert hat. Spannung u bleibt die von Turm 1 (welche Spannung die Anlage meldet, steht nicht im Log).
  const tOf = (r, k, f) => (!multi ? r[k] : r.tw.some((x) => x[k] === null) ? null : f(...r.tw.map((x) => x[k])));
  const iso = `${day.slice(0, 4)}-${day.slice(4, 6)}-${day.slice(6, 8)}`;
  const o = { v: multi ? 2 : 1, day: iso, step, cells: meta.reduce((a, m) => a + m.cells, 0), per: meta[0].per, t0, dt: [], soc: [], p: [], u: [], tmin: [], tmax: [], lo: [], cv: [], bal: [] };
  if (multi) o.towers = meta.map((m) => ({ t: m.t, modules: m.modules, per: m.per }));
  const tw = { ts: [], ul: [] }; // ab 0.3.0, nur bei mehreren Türmen: Ladestand (%) und Link-Spannung (×10 V) je Turm
  for (const k of keys) {
    const { r, lo: l } = W.get(k), b = meta.map((m) => diBal(secs[m.t] && secs[m.t].get(k), m.cells));
    o.dt.push(Math.floor(r.t / 1000) - t0);
    const s = socOf(r);
    o.soc.push(s === null ? null : Math.round(s * 10) / 10);
    o.p.push(r.p === null ? null : diRnd(r.p));
    o.u.push(r.u === null ? null : diRnd(r.u * 10));
    o.tmin.push(tOf(r, "tmin", Math.min)); o.tmax.push(tOf(r, "tmax", Math.max)); o.lo.push(diRnd(l)); o.cv.push(diEnc(r.cells)); o.bal.push(multi ? b.join("|") : b[0]);
    if (multi) {
      tw.ts.push(r.tw.map((x) => (x.soc === null ? null : Math.round(x.soc * 10) / 10)));
      tw.ul.push(meta.map((m) => { const u = secs[m.t] && secs[m.t].ul && secs[m.t].ul.get(k); return u === undefined ? null : diRnd(u * 10); }));
    }
  }
  for (const key of ["ts", "ul"]) if (tw[key].some((r) => r.some((v) => v !== null))) o[key] = tw[key].map((r) => (r.length === meta.length ? r : meta.map(() => null)));
  const soc = rows.map(socOf).filter((v) => v !== null);
  return { file: o, entry: { day: iso, n: keys.length, socMin: soc.length ? soc.reduce((a, b) => Math.min(a, b)) : null, socMax: soc.length ? soc.reduce((a, b) => Math.max(a, b)) : null, spMax: diRnd(sp), lo: diRnd(lo), swMin: diRnd(sw), src: "logger" } };
}

// Alle Tageslogs lesen. onDay(Archivtag) bekommt je Tag die Tagesdatei; Ergebnis: Stundenwerte je Ziel
async function diReadLogs(files, tz, { onDay, progress, stop } = {}) {
  const days = diLogDays(files);
  if (!days.length) throw new DiError("err.no_logs");
  const towers = [...new Set(days.flatMap((d) => Object.keys(d.bms)))].sort(), clock = new DiClock(tz), H = new DiHours();
  const info = { days: 0, rows: 0, towers: towers.length, missing: [], empty: [], first: null, last: null };
  for (let i = 0; i < days.length; i++) {
    const d = days[i];
    if (stop && stop()) throw new DiError("err.stopped");
    if (progress) progress(i / days.length, d.day);
    if (towers.some((n) => !d.bms[n])) { info.missing.push(d.day); continue; } // Log eines Turms fehlt
    const per = {}, secs = {};
    for (const n of towers) per[n] = diParseBms(await d.bms[n].text(), clock);
    const rows = towers.some((n) => !per[n].rows.length) ? [] : diMergeTowers(per);
    if (!rows.length) { info.empty.push(d.day); continue; }
    for (const r of rows) H.add(Math.floor(r.t / DI_H) * DI_H, diByd(r));
    info.days++; info.rows += rows.length; info.first = info.first || d.day; info.last = d.day;
    if (onDay) {
      for (const n of towers) if (d.sec[n]) secs[n] = diParseSec(await d.sec[n].text(), clock, 120);
      const a = diArchiveDay(d.day, per, rows, secs);
      if (a) await onDay(a);
    }
    await diBreath();
  }
  if (!info.rows) throw new DiError("err.logs_empty");
  return { hours: H.result(), info };
}

/* ---------- Solar.web: Excel-Export ---------- */
// Minimaler xlsx-Leser: ZIP-Verzeichnis aus dem Dateiende, Inhalte als Datenstrom entpacken (ein Jahr mit allen Kanälen hat
// entpackt über 700 MB – darum nie die ganze Tabelle in den Speicher).
async function diZip(file) {
  const tail = new DataView(await file.slice(Math.max(0, file.size - 65557)).arrayBuffer());
  let e = tail.byteLength - 22;
  while (e >= 0 && tail.getUint32(e, true) !== 0x06054b50) e--;
  if (e < 0) throw new DiError("err.not_xlsx", { file: file.name });
  const n = tail.getUint16(e + 10, true), size = tail.getUint32(e + 12, true), off = tail.getUint32(e + 16, true);
  const dir = new DataView(await file.slice(off, off + size).arrayBuffer()), td = new TextDecoder(), out = new Map();
  for (let i = 0, p = 0; i < n && p + 46 <= dir.byteLength && dir.getUint32(p, true) === 0x02014b50; i++) {
    const nl = dir.getUint16(p + 28, true), name = td.decode(new Uint8Array(dir.buffer, p + 46, nl));
    out.set(name, { method: dir.getUint16(p + 10, true), csize: dir.getUint32(p + 20, true), size: dir.getUint32(p + 24, true), at: dir.getUint32(p + 42, true) });
    p += 46 + nl + dir.getUint16(p + 30, true) + dir.getUint16(p + 32, true);
  }
  return {
    names: [...out.keys()],
    size: (name) => out.get(name).size,
    async stream(name) {
      const x = out.get(name), h = new DataView(await file.slice(x.at, x.at + 30).arrayBuffer());
      const from = x.at + 30 + h.getUint16(26, true) + h.getUint16(28, true), s = file.slice(from, from + x.csize).stream();
      return x.method === 0 ? s : s.pipeThrough(new DecompressionStream("deflate-raw"));
    },
  };
}
async function* diText(stream) {
  const rd = stream.getReader(), td = new TextDecoder();
  for (;;) {
    const { done, value } = await rd.read();
    if (done) break;
    yield td.decode(value, { stream: true });
  }
}
const diXml = (s) => s.replace(/&#(x?)([0-9a-f]+);/gi, (m, x, n) => String.fromCodePoint(parseInt(n, x ? 16 : 10))).replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&apos;/g, "'").replace(/&amp;/g, "&");

// Zeilen der ersten Tabelle als Arrays; keep(Spalte) = false überspringt Zellen (spart Zeit bei vielen Kanälen)
async function* diXlsxRows(file, keep, progress) {
  const zip = await diZip(file), sheet = zip.names.filter((n) => /^xl\/worksheets\/[^/]+\.xml$/.test(n)).sort()[0];
  if (!sheet) throw new DiError("err.not_xlsx", { file: file.name });
  const shared = [];
  if (zip.names.includes("xl/sharedStrings.xml")) {
    let buf = "";
    for await (const c of diText(await zip.stream("xl/sharedStrings.xml"))) {
      const parts = (buf + c).split("</si>");
      buf = parts.pop();
      for (const p of parts) shared.push(diXml((p.match(/<t[^>]*>[^<]*<\/t>/g) || []).map((t) => t.replace(/<[^>]*>/g, "")).join("")));
    }
  }
  const total = zip.size(sheet) || 1, colNo = new Map(), re = /<c r="([A-Z]+)\d+"([^>]*?)(?:\/>|>(.*?)<\/c>)/gs;
  let buf = "", read = 0, seen = 0;
  for await (const c of diText(await zip.stream(sheet))) {
    read += c.length;
    const parts = (buf + c).split("</row>");
    buf = parts.pop();
    for (const p of parts) {
      const row = [];
      let m;
      re.lastIndex = 0;
      while ((m = re.exec(p))) {
        let i = colNo.get(m[1]);
        if (i === undefined) { i = 0; for (const ch of m[1]) i = i * 26 + ch.charCodeAt(0) - 64; colNo.set(m[1], --i); }
        if (m[3] === undefined || (keep && !keep(i))) continue;
        const v = /<v>([^<]*)<\/v>/.exec(m[3]);
        row[i] = v ? (m[2].includes('t="s"') ? shared[+v[1]] : diXml(v[1])) : diXml((m[3].match(/<t[^>]*>[^<]*/g) || []).map((t) => t.replace(/<[^>]*>/, "")).join(""));
      }
      yield row;
    }
    if (read - seen > 8e6) { seen = read; if (progress) progress(Math.min(1, read / total)); await diBreath(); }
  }
}

// Datum lesen nach der Vorgabe in Zeile 2, z. B. „dd.MM.yyyy HH:mm“ oder „M/d/yyyy h:mm a“. Liefert Ortszeit „als wäre sie UTC“
function diDateReader(format) {
  const tok = (format || "").match(/d+|M+|y+|H+|h+|m+|s+|a+|t+/g);
  if (!tok || !/d/.test(format) || !/M/.test(format) || !/y/.test(format) || !/[Hh]/.test(format)) return null;
  return (s) => {
    if (/^\d+(\.\d+)?$/.test(s)) return Math.round((+s - 25569) * 86400) * 1000; // echtes Excel-Datum
    const n = s.match(/\d+/g) || [], v = { y: 0, M: 1, d: 1, H: 0, m: 0, s: 0 };
    let i = 0;
    for (const t of tok) {
      if (t[0] === "a" || t[0] === "t") continue;
      v[t[0] === "h" ? "H" : t[0]] = +n[i++];
    }
    if (tok.some((t) => t[0] === "h")) v.H = (v.H % 12) + (/p\.?\s?m/i.test(s) ? 12 : 0);
    return i > n.length ? NaN : Date.UTC(v.y < 100 ? v.y + 2000 : v.y, v.M - 1, v.d, v.H, v.m, v.s);
  };
}

// Welche Rolle hat eine Energie-Spalte? Deutsch ist geprüft, andere Sprachen sind eine Vermutung – die Zuordnung prüft und
// ändert man in der Vorschau, und wo es geht, vergleicht die Karte sie mit den Werten von Home Assistant.
function diRole(name, device) {
  const s = name.toLowerCase();
  if (/wattpilot|ohmpilot|heat/.test(s)) return null;
  const mpp = /\bmppt?\s*([1-9])\b/.exec(s);
  if (mpp) return `mpp${mpp[1]}`;
  const bat = /batter|akku|accu|bateri/.test(s), grid = /netz|grid|\bnet\b|rete|réseau|reseau|\bred\b/.test(s);
  if (bat || grid) {
    const from = /\baus\b|\bvom\b|\bfrom\b|\bdalla\b|\bdu\b|\bdesde\b|\buit\b|\bvan\b/.test(s), to = /\bin\b|\bins\b|\binto\b|\bto\b|\balla\b|\bfed\b|\bau\b|\bnaar\b|gespeichert|stored/.test(s);
    if (from === to) return null;
    return bat ? (from ? "bat_out" : "bat_in") : from ? "grid_in" : "grid_out";
  }
  if (!device && /pv|solar/.test(s) && /prod/.test(s)) return "pv";
  if (device && /^(energie|energy|energia|énergie|energía)$/.test(s)) return "ac";
  return null;
}

// Solar.web-Exporte → Stundenwerte je Kanal. Zeitstempel: Zählerwerte (Netz) tragen das Ende des 5-Minuten-Intervalls, PV und
// Akku den Anfang (an einer Anlage gegen Home Assistant geprüft). Darum wird je Spalte beides gesammelt: [Anfang, Ende].
async function diReadSolarweb(files, tz, { progress, stop } = {}) {
  const chan = new Map(), clock = new DiClock(tz), seen = new Set(), info = { files: files.length, times: 0, first: null, last: null };
  const add = (c, h, i, v) => { let a = c.h.get(h); if (!a) c.h.set(h, (a = [0, 0, 0])); a[i] += v; };
  const list = [...files].sort((a, b) => (a.name < b.name ? -1 : 1));
  for (let k = 0; k < list.length; k++) {
    const file = list[k];
    let head = null, cols = null, date = null, cur = null, naive0 = NaN, n = 0, stepOk = 0, stepBad = 0, use = null;
    clock.restart();
    const flush = () => {
      if (!cur) return;
      if (!seen.has(cur.t)) {
        seen.add(cur.t);
        const hb = Math.floor(cur.t / DI_H) * DI_H, he = Math.floor((cur.t - 1) / DI_H) * DI_H;
        for (const [c, v] of cur.v) {
          if (c.unit === "%") { if (!cur.doubled && v >= 0 && v <= 100) c.pct.add(hb, { v }); } else { add(c, hb, 0, v); add(c, he, 1, v); c.h.get(hb)[2]++; }
        }
        info.first = info.first === null ? cur.t : Math.min(info.first, cur.t);
        info.last = info.last === null ? cur.t : Math.max(info.last, cur.t);
      }
      cur = null;
    };
    for await (const row of diXlsxRows(file, (i) => !use || use.has(i), (p) => progress && progress((k + p) / list.length, file.name))) {
      if (stop && stop()) throw new DiError("err.stopped");
      n++;
      if (n === 1) { head = row.map((v) => String(v ?? "").trim()); continue; }
      if (n === 2) {
        const unit = row.map((v) => String(v ?? "").replace(/[[\]]/g, "").trim());
        date = diDateReader(unit[0]);
        if (!date) throw new DiError("err.sw_format", { file: file.name });
        cols = head.map((h, i) => {
          if (!i || !/^(k|M)?Wh$|^%$/.test(unit[i] || "")) return null;
          if (!chan.has(h)) {
            const [name, device] = h.split(" | ");
            chan.set(h, { name: h, device: device || null, role: unit[i] === "%" ? (/charge|ladestand|ladezustand|\bsoc\b|carica|carga|\bladetilstand\b/i.test(name) ? "soc" : null) : diRole(name, device), unit: unit[i] === "%" ? "%" : "Wh", h: new Map(), pct: new DiHours() });
          }
          return { c: chan.get(h), f: { kWh: 1000, MWh: 1e6 }[unit[i]] || 1 };
        });
        if (!cols.some((c) => c && c.c.unit === "Wh")) throw new DiError("err.sw_no_energy", { file: file.name });
        use = new Set([0, ...cols.map((c, i) => (c ? i : 0))]);
        continue;
      }
      if (!row[0]) continue;
      const naive = date(row[0]);
      if (!Number.isFinite(naive)) continue;
      if (naive !== naive0) {
        flush();
        if (Number.isFinite(naive0)) { if (naive - naive0 === 300000) stepOk++; else stepBad++; }
        naive0 = naive;
        cur = { t: clock.utc(naive), doubled: clock.doubled(naive), v: new Map() };
        info.times++;
      }
      for (let i = 1; i < row.length; i++) {
        const c = cols[i];
        if (!c || row[i] === undefined || row[i] === "" || cur.v.has(c.c)) continue; // je Zeitpunkt zählt der erste Wert
        const v = +row[i];
        if (Number.isFinite(v)) cur.v.set(c.c, v * c.f);
      }
    }
    flush();
    if (!stepOk || stepBad > stepOk) throw new DiError("err.sw_step", { file: file.name });
  }
  return { channels: diChannels(chan), info };
}

// Aus den Spalten werden Kanäle zum Auswählen: Map id → { id, role, name, hours: Map(Stunde → Wh) } (bzw. Mittel/Min/Max bei %)
function diChannels(chan) {
  const out = new Map(), raw = [...chan.values()].filter((c) => c.unit === "Wh" && c.h.size), pick = (c, i) => new Map([...c.h].map(([h, a]) => [h, a[i]]));
  const sum = (list, i) => { const m = new Map(); for (const c of list) for (const [h, a] of c.h) m.set(h, (m.get(h) || 0) + a[i]); return m; };
  const put = (id, role, name, hours, vars) => out.set(id, { id, role, name, vars, hours });
  const site = (role) => raw.find((c) => c.role === role && !c.device), meter = (role) => raw.find((c) => c.role === role && c.device);

  // PV je MPPT: Wurde der Wechselrichter getauscht, laufen die Geräte nacheinander → zusammen ein Kanal. Laufen sie
  // gleichzeitig, sind es mehrere Wechselrichter → zusätzlich je Gerät.
  const mpp = raw.filter((c) => /^mpp\d$/.test(c.role || "")), devs = [...new Set(mpp.map((c) => c.device))];
  const span = devs.map((d) => new Set(mpp.filter((c) => c.device === d).flatMap((c) => [...c.h].filter(([, a]) => a[2] && a[0] > 0).map(([h]) => h))));
  const parallel = span.some((a, i) => span.some((b, j) => { if (j <= i) return false; let n = 0; for (const h of a) if (b.has(h)) n++; return n > 24; }));
  for (const r of [...new Set(mpp.map((c) => c.role))].sort()) {
    const list = mpp.filter((c) => c.role === r);
    if (!parallel) put(r, "pv", "ch.mpp", sum(list, 0), { n: r.slice(3) });
    else list.forEach((c) => put(`${r}|${c.device}`, "pv", "ch.mpp_dev", pick(c, 0), { n: r.slice(3), device: c.device }));
  }
  const pv = site("pv");
  if (pv) put("pv", "pv_total", "ch.pv_total", pick(pv, 0));
  else if (mpp.length) put("pv", "pv_total", "ch.pv_total", sum(mpp, 0));
  const ac = raw.filter((c) => c.role === "ac");
  if (ac.length) put("ac", "pv_ac", "ch.ac", sum(ac, 0));
  if (parallel) ac.forEach((c) => put(`ac|${c.device}`, "pv_ac", "ch.ac_dev", pick(c, 0), { device: c.device }));

  // Netz: Zähler (Smart Meter) vor Energiefluss – der Fluss „vom Netz bezogen“ enthält die Netzladung des Akkus nicht
  for (const [role, name] of [["grid_in", "ch.grid_in"], ["grid_out", "ch.grid_out"]]) {
    const m = meter(role), s = site(role);
    if (m || s) put(role, role, m ? name : `${name}_flow`, pick(m || s, 1));
  }
  // Akku laden = Fluss „gespeichert“ (nur PV) + Netzladung (Zähler-Bezug − Fluss-Bezug, je Stunde)
  const bi = site("bat_in"), bo = site("bat_out"), mi = meter("grid_in"), si = site("grid_in");
  if (bi) {
    const h = pick(bi, 0);
    if (mi && si) for (const t of h.keys()) h.set(t, h.get(t) + Math.max(0, ((mi.h.get(t) || [0, 0])[1]) - ((si.h.get(t) || [0, 0])[1])));
    put("bat_in", "bat_in", "ch.bat_in", h);
  }
  if (bo) put("bat_out", "bat_out", "ch.bat_out", pick(bo, 0));
  // alle übrigen Energie-Spalten zum Auswählen von Hand (z. B. bei einer anderen Sprache)
  for (const c of raw) put(`raw:${c.name}`, "raw", "ch.raw", pick(c, /^grid/.test(c.role || "") && c.device ? 1 : 0), { name: c.name });
  // Ladestand
  for (const c of chan.values()) {
    if (c.role !== "soc" || !c.pct.k.v) continue;
    put(`pct:${c.name}`, "soc", "ch.raw", c.pct.result().v, { name: c.name });
  }
  return out;
}

/* =====================================================================================================================
 * Home Assistant – ha = Objekt mit callWS(cmd), hass.callWS passt direkt
 * =================================================================================================================== */

const DI_UNITS = { Wh: ["e", 1], kWh: ["e", 1e-3], MWh: ["e", 1e-6], V: ["v", 1], mV: ["v", 1e3], W: ["w", 1], kW: ["w", 1e-3], A: ["a", 1], mA: ["a", 1e3], "%": ["p", 1], "°C": ["t", 1], "°F": ["t", 1.8] };
// Umrechnung zwischen zwei Einheiten als Funktion, null = passt nicht zusammen
function diConv(from, to) {
  const a = DI_UNITS[from], b = DI_UNITS[to];
  if (!a || !b || a[0] !== b[0]) return null;
  if (from === to) return (v) => v;
  if (a[0] === "t") return from === "°C" ? (v) => v * 1.8 + 32 : (v) => (v - 32) / 1.8;
  return (v) => (v / a[1]) * b[1];
}
const diMetaUnit = (m) => m.statistics_unit_of_measurement;

async function diMeta(ha, ids) {
  return new Map((ids.length ? await ha.callWS({ type: "recorder/get_statistics_metadata", statistic_ids: ids }) : []).map((m) => [m.statistic_id, m]));
}
// Statistikwerte in der gespeicherten Einheit (nicht in der Anzeige-Einheit), in Halbjahren abgefragt
async function diStats(ha, m, from, to, types, period = "hour") {
  const out = [], uc = m.unit_class, units = uc && DI_UNITS[diMetaUnit(m)] && uc !== "unitless" ? { units: { [uc]: diMetaUnit(m) } } : {};
  for (let a = from; a < to; a += 183 * 86400000) {
    const r = await ha.callWS({ type: "recorder/statistics_during_period", start_time: diIso(a), end_time: diIso(Math.min(to, a + 183 * 86400000)), period, statistic_ids: [m.statistic_id], types, ...units });
    for (const x of r[m.statistic_id] || []) out.push({ ...x, start: typeof x.start === "number" ? x.start : Date.parse(x.start) });
  }
  return out;
}
// Erste vorhandene Stunde eines Zählers: { h, sum } oder null
async function diFirst(ha, m) {
  const r = await ha.callWS({ type: "recorder/statistics_during_period", start_time: "2000-01-01T00:00:00Z", period: "month", statistic_ids: [m.statistic_id], types: ["sum"] });
  const mon = (r[m.statistic_id] || [])[0];
  if (!mon) return null;
  const a = typeof mon.start === "number" ? mon.start : Date.parse(mon.start);
  const x = (await diStats(ha, m, a - 2 * 86400000, a + 45 * 86400000, ["sum"])).find((v) => v.sum !== null && v.sum !== undefined);
  return x ? { h: x.start, sum: x.sum } : null;
}

// Ziele für die BYD-Logs: Kennzahl-Sensoren des Pakets (feste Namen oder entities) und die Sensoren von byd_hvs (über unique_id)
const DI_KEYS = { spread: ["mV", "sensor.akku_zellen_spreizung"], weak: ["mV", "sensor.akku_schwachste_zelle_abweichung"], lowest: ["V", "sensor.akku_tiefste_zellspannung"], highest: ["V", "sensor.akku_hochste_zellspannung"] };
const DI_BYD = { soc: "%", power: "W", current: "A", battery_voltage: "V", min_temperature: "°C", max_temperature: "°C", max_voltage: "V", min_voltage: "V", voltage_difference: "V" };
const DI_BYD_RE = /^byd_.*?_(soc|power|current|battery_voltage|(?:min|max)_temperature|(?:min|max)_voltage|voltage_difference|(?:min|max)_cell_voltage_mv_\d)$/;

async function diBydTargets(ha, keys, entities = {}) {
  const reg = await ha.callWS({ type: "config/entity_registry/list" }), by = new Map(reg.map((e) => [e.entity_id, e])), out = [];
  const found = {};
  for (const e of reg) {
    const m = e.platform === "byd_hvs" && !e.disabled_by && DI_BYD_RE.exec(e.unique_id || "");
    if (m && !found[m[1]]) found[m[1]] = e.entity_id;
  }
  for (const key of keys) {
    const k = DI_KEYS[key], sid = entities[key] || (k ? k[1] : found[key]);
    if (!sid) continue; // Sensor dieser Anlage nicht vorhanden oder abgeschaltet
    const e = by.get(sid), c = e && e.created_at;
    out.push({ key, group: k ? "key" : "byd", sid, unit: k ? k[0] : DI_BYD[key] || "mV", created: typeof c === "number" ? c * 1000 : c ? Date.parse(c) : 0 });
  }
  return out;
}

// Messwert-Sensor (Mittel/Min/Max): nur Stunden ohne Wert, und nur vor dem Anlegen des Sensors bzw. der ersten HA-Stunde
async function diPlanMean(ha, t, hours, m) {
  const out = { ...t, kind: "mean", rows: [], state: "ok" };
  if (!m) return { ...out, state: "no_stats" };
  const conv = diConv(t.unit, diMetaUnit(m));
  if (!conv || m.has_sum || m.mean_type === 0 || m.has_mean === false) return { ...out, state: "bad_unit", unit_ha: diMetaUnit(m) };
  out.meta = m;
  if (!hours || !hours.size) return { ...out, state: "none" };
  const a = Math.min(...hours.keys()), now = Math.floor(Date.now() / DI_H) * DI_H;
  const have = new Map((await diStats(ha, m, a, now + DI_H, ["mean"])).map((x) => [x.start, x.mean]));
  const first = have.size ? Math.min(...have.keys()) : now;
  const cut = Math.min(now, Math.max(first, Math.floor((t.created || 0) / DI_H) * DI_H));
  let n = 0, d = 0, ref = 0;
  for (const [h, v] of hours) {
    const w = have.get(h);
    if (w === undefined) { if (h < cut) out.rows.push([h, conv(v.mean), conv(v.min), conv(v.max)]); } else if (w !== null) { n++; d += Math.abs(conv(v.mean) - w); ref += Math.abs(w); }
  }
  out.rows.sort((x, y) => x[0] - y[0]);
  out.ranges = diRanges(out.rows.map((r) => r[0]), [...have.keys()]);
  // Als „passt“ gelten im Mittel 5 % des üblichen Werts, mindestens die Auflösung der Sensoren
  if (n) out.cmp = { n, diff: d / n, ok: d / n <= Math.max(0.05 * (ref / n), conv(1) === 1 ? { "%": 1.5, V: 0.011, A: 0.3, W: 80, mV: 6, "°C": 1 }[t.unit] || 0 : 0) };
  if (!out.rows.length) out.state = "none";
  return out;
}

// Zusammenhängende Bereiche der neuen Stunden, unterbrochen nur dort, wo HA schon Werte hat (für den Rückweg)
function diRanges(hours, have) {
  const all = [...hours.map((h) => [h, 1]), ...have.map((h) => [h, 0])].sort((a, b) => a[0] - b[0]), out = [];
  let cur = null;
  for (const [h, neu] of all) {
    if (!neu) { cur = null; continue; }
    if (!cur) out.push((cur = [h, h + DI_H])); else cur[1] = h + DI_H;
  }
  return out;
}

// Zähler aus den Energie-Einstellungen (beide Formate: flach und mit flow_from/flow_to)
function diEnergyTargets(prefs) {
  const out = [], put = (role, sid) => { if (sid && !out.some((t) => t.sid === sid)) out.push({ role, sid, group: "energy", unit: "Wh" }); };
  for (const s of (prefs && prefs.energy_sources) || []) {
    if (s.type === "solar") put("pv", s.stat_energy_from);
    if (s.type === "grid") {
      put("grid_in", s.stat_energy_from); put("grid_out", s.stat_energy_to);
      for (const f of s.flow_from || []) put("grid_in", f.stat_energy_from);
      for (const f of s.flow_to || []) put("grid_out", f.stat_energy_to);
    }
    if (s.type === "battery") { put("bat_in", s.stat_energy_to); put("bat_out", s.stat_energy_from); }
  }
  return out;
}

// Vergleich Kanal ↔ HA über die gemeinsamen Stunden: err = Summe der Abweichungen / Summe HA, tot = Abweichung der Summe in %
function diCompare(hours, ha) {
  let n = 0, d = 0, a = 0, b = 0;
  for (const [h, v] of ha) {
    const w = hours.get(h);
    if (w === undefined) continue;
    n++; d += Math.abs(v - w); a += v; b += w;
  }
  return n >= 24 && a > 500 ? { n, err: d / a, tot: (b / a - 1) * 100, ok: d / a < 0.1 } : null;
}

// Vorhandene Werte aller Zähler lesen (für Gegenprobe und Zuordnung): ergänzt t um meta, first, ha (Map Stunde → Wh)
async function diLoadSums(ha, targets, from, to) {
  const meta = await diMeta(ha, targets.map((t) => t.sid));
  for (const t of targets) {
    const m = meta.get(t.sid), conv = m && diConv(diMetaUnit(m), "Wh");
    t.state = !m ? "no_stats" : !conv || !m.has_sum ? "bad_unit" : "ok";
    t.unit_ha = m && diMetaUnit(m);
    if (t.state !== "ok") continue;
    t.meta = m;
    t.first = await diFirst(ha, m);
    if (!t.first) { t.state = "no_stats"; continue; }
    t.ha = new Map();
    if (t.first.h < to) for (const x of await diStats(ha, m, Math.max(from, t.first.h + DI_H), to, ["change"])) if (x.change !== null && x.change !== undefined) t.ha.set(x.start, conv(x.change));
  }
  return targets;
}

// Welcher Kanal gehört zu welchem Zähler? Zuerst nach der Gegenprobe mit HA, sonst nach Art und Reihenfolge
function diAssign(targets, channels) {
  const list = [...channels.values()].filter((c) => c.role !== "soc"), used = new Set();
  const roles = { pv: ["pv", "pv_total", "pv_ac"] };
  for (const t of targets) {
    const own = list.filter((c) => (roles[t.role] || [t.role]).includes(c.role));
    const best = (l) => l.map((c) => ({ c, x: t.ha ? diCompare(c.hours, t.ha) : null })).filter((o) => o.x).sort((a, b) => a.x.err - b.x.err)[0];
    const a = best(own), r = best(list.filter((c) => c.role === "raw"));
    t.ch = a && a.x.ok ? a.c.id : r && r.x.ok && r.x.err < 0.05 ? r.c.id : null;
    if (t.ch) used.add(t.ch);
  }
  for (const t of targets) {
    if (t.ch) continue;
    const same = targets.filter((x) => x.role === t.role), own = list.filter((c) => c.role === t.role && !used.has(c.id));
    if (t.role === "pv" && same.length === 1 && !t.ha?.size) t.ch = channels.has("pv") ? "pv" : null; // ein Zähler für die ganze Anlage
    else if (t.role === "pv" ? own.length : same.length === 1 && own.length) t.ch = own[0].id;
    t.ch = t.ch || null;
    const x = t.ch && t.ha ? diCompare(channels.get(t.ch).hours, t.ha) : null;
    if (x && !x.ok) t.ch = null; // passt nachweislich nicht – lieber nichts vorschlagen
    if (t.ch) used.add(t.ch);
  }
}

// Zähler: nur der Block vor dem ersten vorhandenen Wert, ab der ersten Stunde mit Energie
function diPlanSum(t, channels) {
  const out = { ...t, kind: "sum", rows: [], total: 0 };
  delete out.cmp; delete out.gap;
  if (t.state !== "ok") return out;
  const c = t.ch && channels.get(t.ch);
  if (!c) return { ...out, state: "no_source", meta: t.meta };
  const hs = [...c.hours.keys()].filter((h) => h < t.first.h).sort((a, b) => a - b), i = hs.findIndex((h) => c.hours.get(h) > 0);
  out.cmp = t.ha ? diCompare(c.hours, t.ha) : null;
  if (i < 0) return { ...out, state: "none" };
  const conv = diConv("Wh", diMetaUnit(t.meta));
  let sum = 0;
  out.rows = hs.slice(i).map((h) => [h, (sum += Math.max(0, c.hours.get(h)))]).map(([h, s]) => [h, Math.round(conv(s) * 1e6) / 1e6]);
  out.total = sum;
  out.ranges = [[out.rows[0][0], out.rows[out.rows.length - 1][0] + DI_H]];
  out.gap = Math.floor((t.first.h - out.ranges[0][1]) / 86400000);
  return out;
}

/* ---------- Schreiben und zurücknehmen ---------- */
const DI_LOGKEY = "daten_import"; // Verzeichnis der Importe in HA (.storage), damit der Rückweg auf jedem Gerät geht
async function diRuns(ha) { const r = await ha.callWS({ type: "frontend/get_system_data", key: DI_LOGKEY }); return (r && r.value && r.value.runs) || []; }
async function diSaveRuns(ha, runs) { await ha.callWS({ type: "frontend/set_system_data", key: DI_LOGKEY, value: { runs } }); }
const diWait = (ms) => new Promise((ok) => setTimeout(ok, ms));
async function diUntil(test, name) { // der Recorder arbeitet die Aufträge nacheinander ab
  for (const end = Date.now() + 600000; ;) {
    if (await test()) return;
    if (Date.now() > end) throw new DiError("err.timeout", { name });
    await diWait(1000);
  }
}
const diNear = (a, b, scale) => Math.abs(a - b) <= Math.max(1e-3, Math.abs(scale) * 1e-6);

// Eintrag für das Verzeichnis: alles, was der Rückweg braucht
function diItem(p) {
  const it = { sid: p.sid, n: p.rows.length, ranges: p.ranges };
  if (p.kind === "sum") Object.assign(it, { h0: p.first.h, s0: p.first.sum, T: p.rows[p.rows.length - 1][1] });
  return it;
}

// Sicherung: alle vorhandenen Stundenwerte und die 5-Minuten-Werte der betroffenen Sensoren, dazu der Eintrag für den Rückweg
async function diBackup(ha, run, plans) {
  const now = Date.now(), stats = {};
  for (const p of plans) {
    const types = p.kind === "sum" ? ["sum", "state"] : ["mean", "min", "max"];
    stats[p.sid] = { metadata: p.meta, hours: await diStats(ha, p.meta, Math.min(p.ranges[0][0], p.first ? p.first.h : now), now + DI_H, types), five_minutes: await diStats(ha, p.meta, now - 11 * 86400000, now + DI_H, types, "5minute") };
  }
  return { what: "Home Assistant – daten-import-card", version: DI_VERSION, run, statistics: stats };
}

async function diWrite(ha, p, name) {
  const m = p.meta, end = p.ranges[p.ranges.length - 1][1], sum = p.kind === "sum";
  if (sum) { // seit der Vorschau nichts verändert?
    const f = await diFirst(ha, m);
    if (!f || f.h !== p.first.h || !diNear(f.sum, p.first.sum, f.sum)) throw new DiError("err.changed", { name });
  } else {
    const have = new Set((await diStats(ha, m, p.ranges[0][0], end, ["mean"])).map((x) => x.start));
    if (p.rows.some((r) => have.has(r[0]))) throw new DiError("err.changed", { name });
  }
  const md = { source: m.source, statistic_id: p.sid, name: m.name ?? null, unit_of_measurement: diMetaUnit(m), unit_class: m.unit_class ?? null, mean_type: m.mean_type ?? (sum ? 0 : 1), has_sum: sum };
  const rows = p.rows.map(([h, a, b, c]) => (sum ? { start: diIso(h), sum: a } : { start: diIso(h), mean: a, min: b, max: c }));
  for (let i = 0; i < rows.length; i += 1000) await ha.callWS({ type: "recorder/import_statistics", metadata: md, stats: rows.slice(i, i + 1000) });
  const last = p.rows[p.rows.length - 1][0];
  await diUntil(async () => (await diStats(ha, m, last, last + DI_H, [sum ? "sum" : "mean"])).length > 0, name);
  if (sum) {
    // HA rechnet die Änderung der allerersten Zeile gegen 0. Darum beginnen die neuen Summen bei 0, und alles Vorhandene wird um
    // ihre Gesamtsumme angehoben – die Änderung je Stunde bleibt dabei gleich.
    const T = p.rows[p.rows.length - 1][1];
    await ha.callWS({ type: "recorder/adjust_sum_statistics", statistic_id: p.sid, start_time: diIso(p.first.h), adjustment: T, adjustment_unit_of_measurement: diMetaUnit(m) });
    await diUntil(async () => { const x = (await diStats(ha, m, p.first.h, p.first.h + DI_H, ["sum"]))[0]; return x && diNear(x.sum, p.first.sum + T, p.first.sum + T); }, name);
  }
  const got = new Set((await diStats(ha, m, p.ranges[0][0], end, [sum ? "sum" : "mean"])).map((x) => x.start));
  if (p.rows.some((r) => !got.has(r[0]))) throw new DiError("err.timeout", { name });
}

// Einen Sensor zurücknehmen. Geht auch nach einer Unterbrechung an jeder Stelle: Ob die Summen schon angehoben sind, zeigt die
// erste HA-Stunde – und zwar erst nach dem Löschen. Der Recorder arbeitet der Reihe nach, ein noch wartendes Anheben ist dann durch.
async function diUndoItem(ha, it, name) {
  const m = (await diMeta(ha, [it.sid])).get(it.sid);
  if (!m) return;
  const read = async () => { const x = (await diStats(ha, m, it.h0, it.h0 + DI_H, ["sum"]))[0]; return x ? x.sum : null; };
  const isUp = (x) => x !== null && diNear(x, it.s0 + it.T, it.s0 + it.T), isOld = (x) => x === null || diNear(x, it.s0, it.s0 + it.T);
  const sum = it.T !== undefined, x = sum ? await read() : null;
  if (sum && !isUp(x) && !isOld(x)) throw new DiError("err.undo_sum", { name });
  for (const [a, b] of it.ranges) await ha.callWS({ type: "recorder/clear_statistics", statistic_ids: [it.sid], start_time: diIso(a), end_time: diIso(b) });
  for (const [a, b] of it.ranges) await diUntil(async () => !(await diStats(ha, m, a, b, [sum ? "sum" : "mean"])).length, name);
  if (!sum) return;
  if (isUp(await read())) await ha.callWS({ type: "recorder/adjust_sum_statistics", statistic_id: it.sid, start_time: diIso(it.h0), adjustment: -it.T, adjustment_unit_of_measurement: diMetaUnit(m) });
  await diUntil(async () => isOld(await read()), name);
}

/* ---------- Tagesarchiv: nimmt die Begleit-Integration an (ab 0.6.0) ---------- */
// ab 0.3.3 (B-072): in 2.0 heißt die Begleit-Integration byd_hvs_manager (ab 0.3.5, B-145; Vorabversionen bis b10:
// fronius_battery_manager), gleicher Pfad dahinter. Sind beide geladen
// (Umstieg ohne Neustart), gilt die mit Entitäten; ist nichts bekannt, byd_hvs_logger
const DI_LOGGERS = ["byd_hvs_logger", "byd_hvs_manager", "fronius_battery_manager"];
const DI_ARCH = (ha) => {
  const c = ha && ha.config && ha.config.components, da = Array.isArray(c) ? DI_LOGGERS.filter((d) => c.includes(d)) : [];
  const E = da.length > 1 && ha.entities ? Object.values(ha.entities) : [];
  return `/api/${da.find((d) => E.some((e) => e.platform === d)) || da[0] || DI_LOGGERS[0]}/archiv_import`;
};
async function diArchiveDays(ha) { // Tage, die es schon gibt; null = Integration fehlt oder ist zu alt
  if (!ha.fetchWithAuth) return null;
  const r = await ha.fetchWithAuth(DI_ARCH(ha)).catch(() => null);
  if (!r || !r.ok) return null;
  const j = await r.json(), s = new Set(j.days);
  s.tw = j.tw === true; // Integration nimmt Ladestand und Link-Spannung je Turm an (ab 1.1.0); ältere lehnen den Tag sonst ab
  return s;
}
// Tag → Text für die Integration; ohne „tw“ ohne die Listen je Turm
const diDayBlob = (a, tw) => new Blob([JSON.stringify(tw || !("ts" in a.file || "ul" in a.file) ? a : { ...a, file: Object.fromEntries(Object.entries(a.file).filter(([k]) => k !== "ts" && k !== "ul")) })]);
async function diArchivePost(ha, body) {
  const r = await ha.fetchWithAuth(DI_ARCH(ha), { method: "POST", headers: { "Content-Type": "application/json" }, body }), t = await r.text();
  let j = {};
  try { j = JSON.parse(t); } catch (e) { /* Fehlerseite */ }
  if (!r.ok) throw new DiError("err.archive", { why: j.message || `HTTP ${r.status}` });
  return j;
}
// Tage in Päckchen unter 8 MB schicken (Home Assistant nimmt höchstens 16 MB je Anfrage)
async function diArchiveWrite(ha, days, progress) {
  const done = [];
  for (let i = 0; i < days.length;) {
    const part = [];
    let size = 0;
    while (i < days.length && (!part.length || size + days[i].blob.size < 8e6)) { size += days[i].blob.size; part.push(days[i++]); }
    const j = await diArchivePost(ha, new Blob(['{"days":[', ...part.flatMap((d, k) => [k ? "," : "", d.blob]), "]}"]));
    done.push(...j.days);
    if (progress) progress(i, days.length);
  }
  return done;
}

/* =====================================================================================================================
 * Karte
 * =================================================================================================================== */
function diLang(config, hass) { // unbekannte Sprache → Englisch
  const want = String((config && config.language && config.language !== "auto" ? config.language : hass && ((hass.locale && hass.locale.language) || hass.language)) || "de").toLowerCase();
  const base = want.split(/[-_]/)[0];
  return base === "qps" ? "qps" : DI_I18N[base] ? base : "en";
}
function diT(lang, key, vars, num = String) {
  let v = (DI_I18N[lang] && DI_I18N[lang][key]) ?? DI_I18N.de[key];
  if (v == null) return key;
  if (typeof v === "object") v = v[new Intl.PluralRules(lang === "qps" ? "de" : lang).select(Number(vars && vars.n))] ?? v.other;
  const s = String(v).replace(/\{(\w+)\}/g, (m, k) => (vars && vars[k] != null ? (typeof vars[k] === "number" ? num(vars[k]) : vars[k]) : m));
  return lang === "qps" ? `⟦${s}⟧` : s;
}
// Haken vorbelegen: nur wo die Gegenprobe passt. Ohne Gegenprobe bei Zählern erst, wenn die Spalte von Hand gewählt ist
const diTick = (p, chosen) => p.rows.length > 0 && (p.cmp ? p.cmp.ok : (p.kind === "mean" && p.group !== "soc") || !!chosen);
// Hineingezogene Dateien, auch aus Ordnern
async function diDropped(dt) {
  const out = [], list = [...dt.items].map((i) => i.webkitGetAsEntry && i.webkitGetAsEntry()).filter(Boolean), files = [...dt.files];
  const walk = async (e) => {
    if (e.isFile) return void out.push(await new Promise((ok, no) => e.file(ok, no)));
    const rd = e.createReader();
    for (let l; (l = await new Promise((ok, no) => rd.readEntries(ok, no))).length;) for (const x of l) await walk(x);
  };
  for (const e of list) await walk(e);
  return list.length ? out : files;
}
const diEsc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

class DatenImportCard extends (globalThis.HTMLElement || Object) {
  static getStubConfig() { return {}; }

  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._tab = "byd"; // byd | sw
    this._view = "pick"; // pick | read | plan | write | done
    this._ent = {};
    this._runs = [];
    this.shadowRoot.addEventListener("click", (e) => this._click(e));
    this.shadowRoot.addEventListener("change", (e) => this._change(e));
    this.shadowRoot.addEventListener("dragover", (e) => { if (e.target.closest(".drop")) e.preventDefault(); });
    this.shadowRoot.addEventListener("drop", (e) => { if (e.target.closest(".drop")) { e.preventDefault(); diDropped(e.dataTransfer).then((f) => this._read(f)); } });
    this._leave = (e) => e.preventDefault();
  }

  setConfig(config) { this._config = { ...config }; this._ent = { ...(config && config.entities) }; if (this._hass) this._render(); }
  getCardSize() { return 6; }
  getGridOptions() { return { columns: 12, min_columns: 6, rows: "auto" }; }

  set hass(hass) {
    const first = !this._hass, lng = diLang(this._config, hass), neu = lng !== this._lng;
    this._hass = hass;
    this._lng = lng;
    if (first) this._loadRuns();
    if (first || neu) this._render();
  }

  disconnectedCallback() { this._stopped = true; } // Lesen abbrechen; ein laufendes Schreiben geht weiter

  _t(key, vars) { return diT(this._lng || "de", key, vars, (v) => this._num(v)); }
  _num(v, d = 0) { return Number(v).toLocaleString(this._hass.locale?.language || this._lng, { maximumFractionDigits: d, minimumFractionDigits: d }); }
  _date(ms) { return new Date(ms).toLocaleDateString(this._hass.locale?.language || this._lng, { timeZone: this._tz(), day: "2-digit", month: "2-digit", year: "numeric" }); }
  _day(s) { return this._date(Date.UTC(+s.slice(0, 4), +s.slice(4, 6) - 1, +s.slice(6, 8), 12)); }
  _tz() { return this._zone || (this._config && this._config.time_zone) || this._hass.config?.time_zone || "Europe/Vienna"; }
  _name(sid) { return this._hass.states?.[sid]?.attributes?.friendly_name || sid; }
  _app() { return !!(window.externalApp || window.externalAppV2 || window.webkit?.messageHandlers?.getExternalAuth); } // HA-App
  _canWrite() { const v = String(this._hass.config?.version || "").split(".").map(Number); return v[0] > 2026 || (v[0] === 2026 && v[1] >= 11); }

  async _loadRuns() {
    if (!this._hass.user?.is_admin) return;
    try { this._runs = await diRuns(this._hass); this._render(); } catch (e) { /* älteres HA: kein Verzeichnis */ }
  }

  _fail(e) {
    if (!(e instanceof DiError)) console.error("daten-import-card", e);
    this._error = e instanceof DiError ? this._t(e.key, e.vars) : (e && (e.message || e.code)) || String(e);
  }

  /* ---------- Einlesen und Vorschau ---------- */
  async _read(files) {
    this._error = null; this._stopped = false; this._view = "read"; this._prog = 0; this._what = "";
    const tab = this._tab, stop = () => this._stopped, t0 = Date.now();
    const progress = (p, what) => { this._prog = p; this._what = what; if (Date.now() - (this._drawn || 0) > 150) { this._drawn = Date.now(); this._bar(this._t(`read.${tab}`, { what: tab === "byd" ? this._day(what) : what })); } };
    this._render();
    try {
      try { new Intl.DateTimeFormat("en", { timeZone: this._tz() }); } catch (e) { throw new DiError("err.tz", { tz: this._tz() }); }
      const ha = this._hass;
      if (tab === "byd") {
        const known = await diArchiveDays(ha), days = [];
        const r = await diReadLogs(files, this._tz(), { progress, stop, onDay: known && ((a) => { if (!known.has(a.entry.day)) days.push({ day: a.entry.day, blob: diDayBlob(a, known.tw) }); }) });
        this._bar(this._t("read.ha"));
        this._src = { ...r, arch: known && days, archOn: !!days.length };
        const targets = await diBydTargets(ha, Object.keys(r.hours), this._ent), meta = await diMeta(ha, targets.map((t) => t.sid));
        this._plan = [];
        for (const t of targets) this._plan.push(await diPlanMean(ha, t, r.hours[t.key], meta.get(t.sid)));
      } else {
        const x = files.filter((f) => /\.xlsx$/i.test(f.name));
        if (!x.length) throw new DiError("err.no_xlsx");
        const r = await diReadSolarweb(x, this._tz(), { progress, stop });
        this._bar(this._t("read.ha"));
        this._src = r;
        const targets = diEnergyTargets(await ha.callWS({ type: "energy/get_prefs" }).catch(() => null));
        if (!targets.length) throw new DiError("err.no_targets");
        await diLoadSums(ha, targets, r.info.first, r.info.last + DI_H);
        diAssign(targets, r.channels);
        this._plan = targets.map((t) => diPlanSum(t, r.channels));
        await this._planSoc();
      }
      if (stop()) throw new DiError("err.stopped");
      for (const p of this._plan) p.on = diTick(p);
      this._view = "plan";
      console.info(`daten-import-card: ${Math.round((Date.now() - t0) / 1000)} s`);
    } catch (e) { this._fail(e); this._view = "pick"; }
    this._render();
  }

  // Ladestand aus Solar.web in den Ladestand-Sensor von byd_hvs (Stunden aus den BYD-Logs sind genauer und bleiben)
  async _planSoc() {
    const list = [...this._src.channels.values()].filter((c) => c.role === "soc" && c.hours.size), c = list[0];
    const t = c && (await diBydTargets(this._hass, ["soc"], this._ent))[0];
    if (t) this._plan.push({ ...(await diPlanMean(this._hass, t, c.hours, (await diMeta(this._hass, [t.sid])).get(t.sid))), group: "soc" });
  }

  _sel() { return this._plan.filter((p) => p.on && p.rows.length); }
  _count() { return this._sel().reduce((a, p) => a + p.rows.length, 0); }
  _arch() { return this._tab === "byd" && this._src.archOn ? this._src.arch : []; }

  /* ---------- Übernehmen und zurücknehmen ---------- */
  async _write() {
    const ha = this._hass, sel = this._sel(), arch = this._arch(), hours = this._count();
    const run = { id: Date.now(), kind: this._tab, done: false, items: sel.map(diItem), days: arch.map((d) => d.day) };
    this._error = null; this._ask = false; this._view = "write"; this._prog = 0;
    this._render();
    window.addEventListener("beforeunload", this._leave);
    try {
      this._bar(this._t("w.backup"));
      const b = await diBackup(ha, run, sel), a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([JSON.stringify(b)], { type: "application/json" }));
      a.download = `ha-statistik-sicherung-${diIso(run.id).slice(0, 19).replace(/[-:]/g, "").replace("T", "-")}.json`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 60000);
      // erst ins Verzeichnis, dann schreiben: So geht der Rückweg auch nach einer Unterbrechung
      this._runs = [run, ...(await diRuns(ha))];
      await diSaveRuns(ha, this._runs);
      for (let i = 0; i < sel.length; i++) {
        this._prog = i / (sel.length + (arch.length ? 1 : 0));
        this._bar(this._t("w.write", { name: this._name(sel[i].sid) }));
        await diWrite(ha, sel[i], this._name(sel[i].sid));
      }
      if (arch.length) run.days = await diArchiveWrite(ha, arch, (x, y) => { this._prog = x / y; this._bar(this._t("w.days", { a: x, b: y })); });
      run.done = true;
      await diSaveRuns(ha, this._runs);
      this._msg = [hours ? this._t("done", { n: hours }) : "", run.days.length ? this._t("done.days", { n: run.days.length }) : ""].filter(Boolean);
      this._view = "done";
    } catch (e) { this._fail(e); this._view = "done"; this._msg = []; }
    window.removeEventListener("beforeunload", this._leave);
    this._src = this._plan = null;
    this._render();
  }

  async _undo(id) {
    const ha = this._hass, run = this._runs.find((r) => r.id === id);
    this._error = null; this._sure = null; this._view = "write"; this._prog = 0; this._msg = [];
    this._render();
    window.addEventListener("beforeunload", this._leave);
    try {
      for (let i = 0; i < run.items.length; i++) {
        this._prog = i / run.items.length;
        this._bar(this._t("w.undo", { name: this._name(run.items[i].sid) }));
        await diUndoItem(ha, run.items[i], this._name(run.items[i].sid));
      }
      if (run.days.length) await diArchivePost(ha, JSON.stringify({ delete: run.days }));
      this._runs = (await diRuns(ha)).filter((r) => r.id !== id);
      await diSaveRuns(ha, this._runs);
      this._msg = [this._t("undone")];
    } catch (e) { this._fail(e); }
    window.removeEventListener("beforeunload", this._leave);
    this._view = "done";
    this._render();
  }

  /* ---------- Bedienung ---------- */
  _click(e) {
    const b = e.target.closest("[data-a]");
    if (!b) return;
    const a = b.dataset.a, v = b.dataset.v;
    if (a === "tab") { this._tab = v; this._view = "pick"; this._error = null; this._src = this._plan = null; }
    else if (a === "pick") return this.shadowRoot.querySelector(`#${v}`).click();
    else if (a === "stop") { this._stopped = true; return; }
    else if (a === "back") { this._view = "pick"; this._error = null; this._ask = false; this._src = this._plan = null; }
    else if (a === "ask") this._ask = true;
    else if (a === "no") { this._ask = false; this._sure = null; }
    else if (a === "go") { this._write(); return; }
    else if (a === "sure") this._sure = +v;
    else if (a === "undo") { this._undo(+v); return; }
    this._render();
  }

  async _change(e) {
    const el = e.target, k = el.dataset.c, i = +el.dataset.i;
    if (el.type === "file") { const f = [...el.files]; el.value = ""; if (f.length) this._read(f); return; }
    this._ask = false;
    if (k === "tz") { this._zone = el.value.trim(); return; }
    if (k === "on") this._plan[i].on = el.checked;
    if (k === "arch") this._src.archOn = el.checked;
    if (k === "ch") { const t = this._plan[i]; t.ch = el.value || null; if (t.state === "no_source" || t.state === "none") t.state = "ok"; this._plan[i] = diPlanSum(t, this._src.channels); this._plan[i].on = diTick(this._plan[i], true); }
    if (k === "sid") { // anderer Sensor für eine Kennzahl
      const p = this._plan[i], sid = el.value.trim();
      if (!sid) return;
      this._ent[p.key] = sid;
      const t = (await diBydTargets(this._hass, [p.key], this._ent))[0];
      this._plan[i] = await diPlanMean(this._hass, t, this._src.hours[p.key], (await diMeta(this._hass, [sid])).get(sid));
      this._plan[i].on = diTick(this._plan[i]);
    }
    this._render();
  }

  /* ---------- Anzeige ---------- */
  _bar(text) {
    const r = this.shadowRoot, b = r.querySelector(".bar i"), t = r.querySelector(".ptxt");
    if (b) b.style.width = `${Math.round((this._prog || 0) * 100)}%`;
    if (t) t.textContent = text;
  }

  _rowHtml(p, i) {
    const t = (k, v) => this._t(k, v), can = p.rows.length > 0, title = p.group === "key" ? t(`k.${p.key}`) : this._name(p.sid);
    const lines = [];
    if (p.kind === "sum" && p.state !== "no_stats" && p.state !== "bad_unit") {
      const own = [...this._src.channels.values()].filter((c) => c.role !== "soc"), taken = new Set(this._plan.filter((x) => x !== p && x.ch).map((x) => x.ch));
      const opt = (c) => `<option value="${diEsc(c.id)}"${c.id === p.ch ? " selected" : taken.has(c.id) ? " disabled" : ""}>${diEsc(t(c.name, c.vars))}</option>`;
      lines.push(`<select data-c="ch" data-i="${i}" aria-label="${diEsc(title)}"><option value="">${t("r.ids")}</option>${own.filter((c) => c.role !== "raw").map(opt).join("")}<optgroup label="${t("ch.other")}">${own.filter((c) => c.role === "raw").map(opt).join("")}</optgroup></select>`);
    }
    if (can) {
      const a = p.rows[0][0], b = p.rows[p.rows.length - 1][0];
      lines.push(`<b>${t("r.new", { n: p.rows.length })}</b> · ${t("r.range", { from: this._date(a), to: this._date(b) })}${p.kind === "sum" ? ` · ${t("r.kwh", { v: this._num(p.total / 1000) })}` : ""}`);
      if (p.gap > 0) lines.push(`<span class="warn">${t("r.gap", { n: p.gap })}</span>`);
    } else if (p.state === "no_stats" && p.group === "key" && !this._hass.states?.[p.sid]) {
      lines.push(`${t("r.missing")}<br><input data-c="sid" data-i="${i}" value="${diEsc(p.sid)}" aria-label="${diEsc(title)}">`);
    } else if (p.state === "bad_unit") lines.push(`<span class="warn">${t("r.bad_unit", { unit: diEsc(p.unit_ha ?? "–") })}</span>`);
    else lines.push(t(`r.${p.state === "none" ? (p.kind === "sum" ? "none_sum" : "none") : p.state}`, p.first ? { from: this._date(p.first.h) } : {}));
    if (p.cmp) {
      const d = p.kind === "sum" ? t("cmp.total", { v: `${p.cmp.tot >= 0 ? "+" : "−"}${this._num(Math.abs(p.cmp.tot), 1)}` }) : t("cmp.diff", { v: `${this._num(p.cmp.diff, p.cmp.diff >= 10 ? 0 : p.cmp.diff >= 0.1 ? 1 : 3)} ${diMetaUnit(p.meta)}` });
      lines.push(`<span class="${p.cmp.ok ? "good" : "bad"}">${p.cmp.ok ? `✓ ${t("cmp.ok")}${p.kind === "sum" ? ` (${d})` : ""}` : `! ${t("cmp.bad", { n: p.cmp.n, d })}`}</span>`);
    } else if (can && (p.kind === "sum" || p.group === "soc")) lines.push(`<span class="warn">${t("cmp.none")}</span>`);
    return `<div class="row${can ? "" : " off"}"><label><input type="checkbox" data-c="on" data-i="${i}"${can ? "" : " disabled"}${p.on && can ? " checked" : ""}><span><b>${diEsc(title)}</b><small>${diEsc(p.sid)}</small></span></label><div class="txt">${lines.map((l) => `<div>${l}</div>`).join("")}</div></div>`;
  }

  // Jahressummen der neuen Werte – der schnellste Vergleich mit dem Portal
  _yearsHtml() {
    const sel = this._sel().filter((p) => p.kind === "sum");
    if (!sel.length) return "";
    const f = new Intl.DateTimeFormat("en-CA", { timeZone: this._tz(), year: "numeric" }), y = new Map(), yc = new Map();
    const year = (h) => { const k = Math.floor(h / 86400000); if (!yc.has(k)) yc.set(k, f.format(new Date(k * 86400000 + 43200000))); return yc.get(k); };
    sel.forEach((p, j) => { let last = 0; const conv = diConv(diMetaUnit(p.meta), "kWh"); for (const [h, s] of p.rows) { const k = year(h); if (!y.has(k)) y.set(k, sel.map(() => 0)); y.get(k)[j] += conv(s - last); last = s; } });
    return `<h4>${this._t("y.title")}</h4><div class="tx"><table><tr><th>${this._t("y.year")}</th>${sel.map((p) => { const c = this._src.channels.get(p.ch); return `<th>${diEsc(this._t(c.name, c.vars))}</th>`; }).join("")}</tr>${[...y].sort().map(([k, v]) => `<tr><td>${k}</td>${v.map((x) => `<td>${this._num(x)}</td>`).join("")}</tr>`).join("")}</table></div>`;
  }

  _planHtml() {
    const t = (k, v) => this._t(k, v), out = [], byd = this._tab === "byd", i = this._src.info, groups = [...new Set(this._plan.map((p) => p.group))];
    out.push(`<p>${byd ? t("sum.byd", { n: i.days, from: this._day(i.first), to: this._day(i.last), t: t("sum.towers", { n: i.towers }) }) : t("sum.sw", { from: this._date(i.first), to: this._date(i.last) })}</p>`);
    out.push(`<p class="sub">${t("sum.cmp")}</p>`);
    if (byd && i.missing.length + i.empty.length) out.push(`<p class="warn">${t("sum.skipped", { n: i.missing.length + i.empty.length })}</p>`);
    if (byd && i.towers > 1) out.push(`<p class="sub">${t("sum.towers_note")}</p>`);
    for (const g of groups) out.push(`<h4>${t(`grp.${g}`)}</h4>${this._plan.map((p, k) => (p.group === g ? this._rowHtml(p, k) : "")).join("")}`);
    if (byd) {
      const a = this._src.arch, n = a ? a.length : 0;
      out.push(`<h4>${t("grp.arch")}</h4><div class="row${n ? "" : " off"}"><label><input type="checkbox" data-c="arch"${n ? "" : " disabled"}${n && this._src.archOn ? " checked" : ""}><span><b>${n ? t("a.new", { n }) : t(a ? "a.none" : "a.missing")}</b></span></label></div>`);
    } else out.push(this._yearsHtml());
    const n = this._count(), d = this._arch().length;
    if (!this._canWrite()) out.push(`<p class="warn">${t("old_ha")}</p>`);
    else if (this._app()) out.push(`<p class="warn">${t("app")}</p>`);
    if (this._ask) {
      out.push(`<div class="ask"><b>${t("ask.title")}</b>${n ? `<p>${t("ask.text", { n })}</p>` : ""}${d ? `<p>${t("ask.days", { n: d })}</p>` : ""}${this._sel().some((p) => p.kind === "sum") ? `<p>${t("ask.sum")}</p>` : ""}<div class="btns"><button class="pri" data-a="go">${t("ask.go")}</button><button data-a="no">${t("stop")}</button></div></div>`);
    } else out.push(`<div class="btns"><button class="pri" data-a="ask"${(n || d) && this._canWrite() && !this._app() ? "" : " disabled"}>${t("go")}</button><button data-a="back">${t("back")}</button></div>`);
    return out.join("");
  }

  _runsHtml() {
    if (!this._runs.length) return "";
    const t = (k, v) => this._t(k, v);
    const row = (r, i) => {
      const n = r.items.reduce((a, x) => a + x.n, 0), what = [t(`tab.${r.kind}`), n ? t("runs.hours", { n }) : "", r.days.length ? t("runs.days", { n: r.days.length }) : ""].filter(Boolean).join(" · ");
      const btn = i ? "" : this._sure === r.id ? `<span>${t("runs.sure")}</span> <button data-a="undo" data-v="${r.id}">${t("runs.yes")}</button> <button data-a="no">${t("no")}</button>` : `<button data-a="sure" data-v="${r.id}">${t("runs.undo")}</button>`;
      return `<div class="run"><span>${t("runs.row", { date: new Date(r.id).toLocaleString(this._hass.locale?.language || this._lng, { dateStyle: "medium", timeStyle: "short" }), what })}${r.done ? "" : `<br><span class="bad">${t("runs.broken")}</span>`}</span><span>${btn}</span></div>`;
    };
    return `<div class="runs"><h4>${t("runs")}</h4>${this._runs.map(row).join("")}${this._runs.length > 1 ? `<p class="sub">${t("runs.order")}</p>` : ""}</div>`;
  }

  _render() {
    if (!this._hass) return;
    // Handy oder App (ab 0.2.0, P20): nur ein Hinweis, die Karte bleibt bedienbar
    const t = (k, v) => this._t(k, v), busy = this._view === "read" || this._view === "write", byd = this._tab === "byd";
    let body;
    if (!this._hass.user?.is_admin) body = `<p>${t("admin")}</p>`;
    else if (busy) body = `<p class="ptxt"></p><div class="bar"><i></i></div>${this._view === "read" ? `<div class="btns"><button data-a="stop">${t("stop")}</button></div>` : `<p class="sub">${t("w.keep")}</p>`}`;
    else if (this._view === "plan") body = this._planHtml();
    else if (this._view === "done") body = `${(this._msg || []).map((m) => `<p>${m}</p>`).join("")}<div class="btns"><button data-a="back">${t("back")}</button></div>`;
    else body = `<p>${t(`pick.${this._tab}`)}</p><div class="drop"><div class="btns">${byd ? `<button class="pri" data-a="pick" data-v="dir">${t("pick.folder")}</button>` : ""}<button${byd ? "" : ' class="pri"'} data-a="pick" data-v="fil">${t("pick.files")}</button></div><span class="sub">${t("pick.drop")}</span></div><input type="file" id="dir" webkitdirectory multiple hidden><input type="file" id="fil" multiple accept="${byd ? ".log" : ".xlsx"}" hidden><p class="sub">${t("pick.local")}</p><label class="sub">${t("pick.tz")} <input data-c="tz" value="${diEsc(this._tz())}"></label>`;
    this.shadowRoot.innerHTML = `<style>${DI_CSS}</style><ha-card><div class="head"><h3>${t("title")}</h3><div class="seg" role="tablist">${["byd", "sw"].map((k) => `<button role="tab" aria-selected="${this._tab === k}" data-a="tab" data-v="${k}"${busy ? " disabled" : ""}>${t(`tab.${k}`)}</button>`).join("")}</div></div>${this._error ? `<div class="err"><b>${t("err")}</b><br>${diEsc(this._error)}</div>` : ""}${this._hass.user?.is_admin && !busy && this._view !== "done" && diMobil() ? `<div class="pc">${t("pc")}</div>` : ""}<div class="body">${body}</div>${busy || this._view === "plan" || !this._hass.user?.is_admin ? "" : this._runsHtml()}</ha-card>`;
  }
}

/* Handy oder Home-Assistant-App: Ordnerwahl und Herunterladen der Sicherung klappen dort oft nicht (ab 0.2.0, P20) */
const diMobil = () => {
  try {
    const w = window, ua = navigator.userAgent || "";
    return /Home ?Assistant\//i.test(ua) || !!w.externalApp || !!(w.webkit && w.webkit.messageHandlers && w.webkit.messageHandlers.externalBus) || w.matchMedia("(hover: none) and (pointer: coarse)").matches;
  } catch (e) { return false; }
};
const DI_CSS = `
.pc { border: 1px solid var(--warning-color, #f2a900); border-radius: 8px; padding: 10px 12px; margin-bottom: 12px; background: color-mix(in srgb, var(--warning-color, #f2a900) 10%, transparent); }
ha-card { padding: 16px; color: var(--primary-text-color); font-size: 14px; line-height: 1.5; }
.head { display: flex; flex-wrap: wrap; gap: 8px 16px; align-items: center; justify-content: space-between; margin-bottom: 10px; }
h3 { margin: 0; font-size: 18px; font-weight: 500; }
h4 { margin: 18px 0 6px; font-size: 14px; font-weight: 600; }
p { margin: 8px 0; }
.sub, small { color: var(--secondary-text-color); font-size: 12.5px; }
button { font: inherit; color: var(--primary-text-color); background: none; border: 1px solid var(--divider-color); border-radius: 8px; padding: 7px 14px; cursor: pointer; min-height: 36px; }
button:hover:not(:disabled) { border-color: var(--primary-color); }
button:focus-visible, input:focus-visible, select:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 1px; }
button:disabled { opacity: .45; cursor: default; }
button.pri { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
.seg { display: flex; gap: 4px; }
.seg button { padding: 4px 12px; min-height: 32px; }
.seg button[aria-selected=true] { border-color: var(--primary-color); color: var(--primary-color); font-weight: 600; }
.btns { display: flex; flex-wrap: wrap; gap: 8px; margin: 12px 0 4px; }
.drop { border: 1.5px dashed var(--divider-color); border-radius: 12px; padding: 14px 16px; text-align: center; margin: 12px 0; }
.drop .btns { justify-content: center; margin-top: 0; margin-bottom: 8px; }
input:not([type]), select { font: inherit; color: var(--primary-text-color); background: var(--card-background-color); border: 1px solid var(--divider-color); border-radius: 6px; padding: 5px 8px; max-width: 100%; box-sizing: border-box; }
.row { display: grid; grid-template-columns: minmax(200px, 5fr) 7fr; gap: 4px 16px; padding: 10px 0; border-top: 1px solid var(--divider-color); }
.row label { display: flex; gap: 10px; align-items: flex-start; min-width: 0; }
.row label span { min-width: 0; overflow-wrap: anywhere; }
.row label small { display: block; }
.row input[type=checkbox] { width: 18px; height: 18px; margin: 2px 0 0; flex: none; accent-color: var(--primary-color); }
.row.off { color: var(--secondary-text-color); }
.txt { display: grid; gap: 4px; min-width: 0; align-content: start; }
.txt input { width: 100%; margin-top: 4px; }
.good { color: var(--success-color, #2e7d32); }
.bad { color: var(--error-color, #c62828); }
.warn { color: var(--warning-color, #b26a00); }
.err { border: 1px solid var(--error-color, #c62828); border-radius: 8px; padding: 10px 12px; margin-bottom: 12px; }
.ask { border: 1px solid var(--primary-color); border-radius: 12px; padding: 12px 16px; margin-top: 16px; }
.bar { height: 8px; border-radius: 4px; background: var(--divider-color); overflow: hidden; }
.bar i { display: block; height: 100%; width: 0; background: var(--primary-color); transition: width .2s; }
.ptxt { min-height: 1.5em; }
.tx { overflow-x: auto; }
table { border-collapse: collapse; font-size: 13px; font-variant-numeric: tabular-nums; }
th, td { text-align: right; padding: 4px 10px; border-bottom: 1px solid var(--divider-color); }
th { font-weight: 500; color: var(--secondary-text-color); vertical-align: bottom; }
th:first-child, td:first-child { text-align: left; padding-left: 0; }
.runs { margin-top: 18px; border-top: 1px solid var(--divider-color); }
.run { display: flex; flex-wrap: wrap; gap: 6px 16px; justify-content: space-between; align-items: center; padding: 6px 0; }
@media (max-width: 560px) { .row { grid-template-columns: 1fr; } .txt { padding-left: 28px; } }
`;

// B-110: laufende Fassung melden (Fenster „Paket“ in Akku-Zellen). Die zuerst geladene Fassung definiert die Karte und
// trägt sich als v ein; jede weitere Kopie (zweite Ressource, alte Datei) kommt nur in die Liste alle.
try { const K = (globalThis.HA_BYD_KARTEN = globalThis.HA_BYD_KARTEN || {}), e = (K["daten-import"] = K["daten-import"] || { alle: [] }); e.alle.push(DI_VERSION); if (!customElements.get("daten-import-card")) { e.v = DI_VERSION; } } catch (e) { /* ohne globalThis/customElements */ }
if (typeof window !== "undefined" && !customElements.get("daten-import-card")) {
  customElements.define("daten-import-card", DatenImportCard);
  window.customCards = window.customCards || [];
  const pl = ((I) => { try { let l = ""; try { l = JSON.parse(localStorage.getItem("selectedLanguage") || '""') || ""; } catch (e) { l = ""; } l = String(l || navigator.language || "en").toLowerCase().split(/[-_]/)[0]; return I[l] ? l : "en"; } catch (e) { return "en"; } })(DI_I18N); // Kartenauswahl in der Sprache von HA (gespeichert, sonst Browser) – hass gibt es hier noch nicht
  window.customCards.push({ type: "daten-import-card", name: diT(pl, "card.name"), description: diT(pl, "card.desc"), preview: false });
  console.info(`%c DATEN-IMPORT-CARD %c ${DI_VERSION} `, "background:#5B5FD6;color:#fff;font-weight:600", "background:#333;color:#fff");
}

// Für Tests in Node; im Browser bleibt nichts global
if (typeof window === "undefined") globalThis.DatenImport = { diArchiveDays, diDayBlob, diParseSec, diArchiveWrite, diArchivePost, DiError, DiClock, diLogDays, diParseBms, diReadLogs, diArchiveDay, diXlsxRows, diDateReader, diRole, diReadSolarweb, diChannels,
  diConv, diMeta, diStats, diFirst, diBydTargets, diPlanMean, diEnergyTargets, diLoadSums, diCompare, diAssign, diPlanSum, diItem, diBackup, diWrite, diUndoItem, diRuns, diSaveRuns };
