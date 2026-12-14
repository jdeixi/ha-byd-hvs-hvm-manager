/*
 * Akku-Zellen für Home Assistant – BYD Battery-Box HVS / HVM (1–3 Türme) über die Integration byd_hvs
 * mit der Option „Module zusammenfassen“ (aggregate_modules).
 * Oben Kennzahlen, darunter je Modul alle Zellen als Balken: Höhe = Spannung, Farbe = Abweichung vom Median,
 * türkiser Punkt = Zelle wird gerade ausgeglichen. Beobachtete Zellen (watch) werden hervorgehoben.
 *
 * Kleinste Konfiguration (Türme, Module und Zellen werden erkannt):
 *   type: custom:akku-zellen-card
 *
 * Alle Optionen:
 *   title: Akku · BYD HVS 12,8 kWh   # ohne: „BYD <Typ> <kWh>“ aus sensor.byd_battery_type und Modulzahl
 *   prefix: byd                       # Anfang der Entitäts-IDs der Integration (Standard byd)
 *   modules: [sensor.byd_tower_1_module_1, …]      # nur 1 Turm: Modul-Sensoren von Hand (Attribut cell_voltages in mV)
 *   balancing: sensor.byd_tower_1_balancing_status  # dazu der Ausgleich (Hex von byd_hvs: 16-Bit-Worte, niedrigstes Bit = erste Zelle)
 *   towers:                           # mehrere Türme von Hand (statt modules/balancing)
 *     - { modules: [sensor.byd_tower_1_module_1, …], balancing: sensor.byd_tower_1_balancing_status }
 *     - { modules: [sensor.byd_tower_2_module_1, …], balancing: sensor.byd_tower_2_balancing_status }
 *   entities: { soc, soh, power, voltage, temp_min, temp_max, charge_total, discharge_total, eta, error, min_cell_no, max_cell_no }
 *                            # fehlende Einträge werden mit sensor.<prefix>_… ergänzt; min/max_cell_no gelten für Turm 1;
 *                            # charge_total/discharge_total/eta sind die Zähler der BMU (siehe totals)
 *   totals: energy           # Kacheln „rein / raus“ und „Wirkungsgrad“ (und „Akku-Info“): energy = Akku-Zähler der
 *                            # Energie-Einstellungen über die ganze Langzeitstatistik (mit „seit …“), die BMU-Werte stehen
 *                            # dann in „Akku-Info“; bmu = Zähler der BMU wie bis 0.22.0. Ohne Akku in den
 *                            # Energie-Einstellungen gelten die BMU-Zähler (mit „gesamt“ dahinter: Summe über die ganze
 *                            # Laufzeit des Akkus, kein Tageswert). Die BMU misst bei kleiner Last zu wenig Strom.
 *                            # Ab 0.29.0 zeigt „rein / raus“ groß den Tag (heute oder den Tag aus der Tag-Leiste) aus
 *                            # der Statistik derselben Zähler, die Summe klein darunter – ohne Statistik nur die Summe.
 *   battery: { charge: sensor.…, discharge: sensor.… }   # andere Akku-Zähler als die der Energie-Einstellungen
 *                            # (Statistik-IDs, kWh oder Wh)
 *   watch: [15, "T2.M1.15"]  # beobachtete Zellen: Zahl = Zelle im Turm 1 (1…160), sonst „M1.15“, „T2.M1.15“ oder „T2.47“
 *   warn_mv: 60              # ab so viel unter dem Median gelb, ab alarm_mv rot
 *   alarm_mv: 120
 *   power_positive: discharge  # Vorzeichen der Leistung: discharge (+ = entladen, so liefert es byd_hvs) oder charge
 *   trend: { entity: sensor.akku_schwachste_zelle_abweichung, days: 90 }   # Tagesminimum aus der Langzeitstatistik
 *   poll_options: [10, 15, 20, 30, 45, 60]   # Auswahl im Admin-Knopf „Abfrage“ unten (dazu „Aus“); stellt die
 *                            # Begleit-Integration byd_hvs_logger ein; Werte unter poll_min (10 s) werden ausgegraut
 *   balancing_style: dots    # Ausgleich als „dots“ (Punkt über der Zelle) oder „bars“ (türkiser Streifen im Balken);
 *                            # umschaltbar unten in der Legende, je Gerät gemerkt
 *   archive: false           # ohne Tagesarchiv. Sonst kommt es von der Begleit-Integration byd_hvs_logger (nur mit
 *                            # Anmeldung) aus /config/byd_hvs_logger/archiv (index.json + JJJJMMTT.json, geschrieben von
 *                            # der Integration ab 0.4.0 oder archiv/akku_archiv.py); ohne die Integration nur HA-Verlauf
 *   history_days: 10         # so viele Tage hält der HA-Verlauf (recorder purge_keep_days)
 *   replay: true             # Wiedergabe-Leiste (Tag wählen, abspielen, Tagesgrafik); false = ausblenden
 *   scale: auto              # Skala der Zellbalken: auto | day (fest auf den abgespielten Tag) | [3.0, 3.5] (fest, Volt);
 *                            # umschaltbar unten mit „Skala“ (Auto, Tag, 3,00–3,50 V, 2,70–3,75 V, Eigene), je Gerät gemerkt
 *   soc_estimate: true       # geschätzten Modul-SOC zeigen (nur in Ruhe und unter 10 % / über 95 %); false = aus
 *   balance_gain: true       # experimentell (ab 0.38.0): Zeile „Ausgleich ‹exp.› 30 T …“ im Modulkasten und im Modul-Fenster – erscheint
 *                            # nur, wenn der Sensor „Ausgleich aufgeholt (experimentell)“ der Begleit-Integration (ab 1.2.0,
 *                            # standardmäßig deaktiviert) in HA aktiviert ist; false = trotzdem ausblenden
 *   module_lag: true         # experimentell (ab 0.39.0): Zeile „Rückstand ‹exp.› …“ im Modulkasten und im Modul-Fenster – nur mit
 *                            # dem Sensor „Rückstand je Modul (experimentell)“ der Begleit-Integration (ab 1.3.0, ab Werk
 *                            # deaktiviert); gemessen beim Laden an der Stufe um 3,34 V, dazwischen gerechnet, mit Spanne
 *   guides: [2.8]            # Hilfslinien bei fester Skala (Volt); Standard 2,80 V + Start der Lade-Bremse
 *                            # (input_number.akku_bremse_start, falls vorhanden); false = keine
 *   language: auto           # Sprache der Karte: auto (= HA) oder de, en, it, fr, es, pt, cs, pl, sl, hr, sk, nl
 *   minmax: off              # Min/Max je Zelle als Startwert: off | today | 24h (umschaltbar unter „Skala“, je Gerät gemerkt)
 *   bmslog: { sensor }       # Knopf „BMS-Log“ oben rechts: Ereignislog des Akkus (Paketteil bmslog, Option --json-out).
 *                            # Erscheint mit der Begleit-Integration byd_hvs_logger, sobald der Sensor existiert (Standard
 *                            # sensor.akku_letzte_kalibrierung_bms); Liste über /api/byd_hvs_logger/bmslog; false = ausblenden
 *   history_marks:           # eigene Markierungen in „Verlauf & Bericht“ (z. B. Modultausch, neue Firmware);
 *     - { date: 2026-12-05, text: Modul 1 getauscht }   # Firmware, Seriennummer und Fehler kommen aus dem BMS-Log
 *   bilanz: true             # Knopf „Bilanz“ oben rechts: die Akku-Bilanz-Karte (akku-bilanz-card) in einem Fenster; erscheint,
 *                            # wenn die Karte geladen ist (im Paket immer); { … } = deren Optionen, false = ausblenden;
 *                            # totals und battery gehen mit, wenn sie dort nicht stehen
 *   steuerung: { mode_entity: …, … }   # Knopf „Steuerung“: die Akku-Steuerung (akku-steuerung-card) mit diesen Optionen
 *                            # in einem Fenster (ohne die Option kein Knopf)
 *   paket: true              # Knopf „Paket“ ganz rechts (ab 0.43.0): alle Karten des Pakets mit Version im Browser und auf
 *                            # dem Server, Integrationen, Umgebung, „Für Fehlersuche kopieren“; oranger Punkt, wenn etwas
 *                            # nicht passt (alte oder doppelt geladene Fassung, Integration fehlt …); false = ausblenden
 *   forced: { reserve: 5 }   # Zwangsnachladungen markieren (Wechselrichter lädt unter seinem Mindest-Ladestand aus dem
 *                            # Netz nach): rote Punkte in „Verlauf & Bericht“ (aus der Langzeitstatistik, Akku und Netz
 *                            # der Energie-Einstellungen) und rote Bänder in der Tagesgrafik; reserve = Mindest-Ladestand
 *                            # in %; forced: false = aus
 *   ⏱ Abfrage (Admins): stellt die Zahl-Entität „Abfrageintervall“ der Begleit-Integration; ohne sie ein Link zu byd_hvs
 *
 * Zellnamen: „M1.15“ = Modul 1, Zelle 15; bei mehreren Türmen „T2.M1.15“. Zellnummern zählen je Turm
 * (wie min_cell_no und der Ausgleich der Integration).
 *
 * Antippen eines Moduls öffnet die Detailansicht: große Zellbalken mit Spannungsachse, 24-h-Verlauf je Zelle
 * (aus dem HA-Verlauf der Modul-Sensoren des Turms) mit Zeitschieber, Zellraster und Temperaturen.
 * Bei mehreren Türmen bezieht sich die Detailansicht auf den Median des jeweiligen Turms.
 * Über dem Verlauf eine Tag-Leiste: „Letzte 24 h“ (live), die letzten 7 Tage und 📅 (Kalender des Tagesarchivs); ein Tag
 * öffnet dieselbe Wiedergabe wie die Leiste „Tag abspielen“ (‹ ▶ ›, Zeitschieber), „Letzte 24 h“ beendet sie.
 *
 * Wiedergabe: Leiste oben – Tag wählen (Heute, Vortage, Kalender aus dem Archiv) und abspielen. Karte, Kennzahlen,
 * Trend-Markierung und Detailfenster zeigen dann den gewählten Zeitpunkt. Ein Punkt im Trend öffnet seinen Tag.
 *
 * Aktualisiert das DOM nur an geänderten Stellen. Keine Abhängigkeiten, eine Datei.
 */
const AZ_VERSION = "0.43.1";
const AZ_FINE_COL = "#7e57c2"; // Feinkalibrierung im Diagramm „Sprung des Ladestands“ (B-086)
// Begleit-Integration „BYD HVS/HVM Logger“ (byd_hvs_logger): Abfrageintervall, Tagesarchiv und BMS-Log – nur mit Anmeldung
const AZ_LOGGER = "byd_hvs_logger";
// ab B-072: Die Begleit-Integration heißt in 2.0 fronius_battery_manager – gleiche Pfade unter /api/<Domain>/, gleiche
// translation_keys. Erkannt wird die geladene. Sind beide geladen (Umstieg ohne Neustart: 1.x-Eintrag deaktiviert, 2.0
// eingerichtet – Home Assistant führt 1.x bis zum Neustart weiter als geladen), gilt die mit Entitäten, sonst byd_hvs_logger.
const AZ_LOGGERS = [AZ_LOGGER, "fronius_battery_manager"];
const azLgDom = (h) => {
  const c = h && h.config && h.config.components;
  if (!Array.isArray(c)) return null;
  const da = AZ_LOGGERS.filter((d) => c.includes(d)), E = da.length > 1 && h.entities ? Object.values(h.entities) : [];
  return da.find((d) => E.some((e) => e.platform === d)) || da[0] || null;
};
const AZ_BMS = { sensor: "sensor.akku_letzte_kalibrierung_bms" };
// feste Skalen (mV) für die Zellbalken
const AZ_SCALES = { work: [3000, 3500], full: [2700, 3750] };
const AZ_SC_MIN = 2700, AZ_SC_MAX = 3750;
// Steigung der Ruhespannung (mV je % SOC) an den Enden, gemessen an einer BYD HVS (Logger-Daten 01–11/2026):
// unter 10 % ≈ 6 mV/%, über 95 % ≈ 3 mV/%; dazwischen ist LFP zu flach (3,25–3,29 V über 15–90 %) für eine Schätzung
const AZ_SOC_SLOPE = (soc) => (soc <= 10 ? 6 : soc >= 95 ? 3 : null);
// Modulkapazität (kWh) je Akkutyp für den automatischen Titel
const AZ_KWH = { HVS: 2.56, HVM: 2.76, LVS: 4.0 };
const azK = (t, n) => t * 1000 + n; // Schlüssel einer Zelle: Turm t, Zelle n im Turm
// I18N-START (von tools/i18n_merge.py erzeugt – Texte nur in akku-zellen.i18n.json ändern)
const AZ_I18N = {
  "de":{"title":"Akku-Zellen","title.towers":{"one":"{n} Turm","other":"{n} Türme"},"no_data":"keine Daten","tower":"Turm {t}","src.battery":"Akku","soc.val":"SOC {soc} %","msg.no_cells":"Keine Zelldaten – ist die Integration byd_hvs mit „Module zusammenfassen“ (aggregate_modules) eingerichtet?","msg.expected":" Erwartet werden Sensoren wie {id}.","msg.silent":"Keine Zelldaten: Die Sensoren von byd_hvs sind da, liefern aber gerade nichts. Ist der Akku erreichbar? Nach einem Neustart von Home Assistant dauert es ein paar Minuten.","msg.no_byd":"Keine Zelldaten: Die Integration byd_hvs ist nicht eingerichtet. Installieren, dann unter Einstellungen → Geräte & Dienste hinzufügen.","msg.no_modules":"Keine Zelldaten: byd_hvs ist eingerichtet, aber Sensoren wie {id} fehlen oder sind deaktiviert. In den Optionen von byd_hvs „Module zusammenfassen“ (aggregate_modules) einschalten.","msg.open_byd":"byd_hvs öffnen","msg.error":"Fehler beim Aufbau der Karte.","kpi.soc":"Ladestand","kpi.power":"Leistung","kpi.voltage":"Spannung","kpi.spread":"Zellen Δ","kpi.min":"tiefste Zelle","kpi.max":"höchste Zelle","kpi.temp":"Temperatur","kpi.soh":"Gesundheit","kpi.energy":"rein / raus (kWh)","kpi.eta":"Wirkungsgrad","kpi.since":"seit {d}","kpi.tot_src":"Akku-Zähler der Energie-Einstellungen seit {d}","kpi.tot_bmu":"BMU des Akkus: {c} / {o} kWh, {eta} % – misst bei kleiner Last zu wenig","kpi.total":"gesamt","kpi.day_today":"heute","kpi.day_yesterday":"gestern","kpi.day_tip":"Oben: rein / raus am {day} (Statistik von Home Assistant). Darunter: gesamt.","kpi.tot_bmu_life":"Gesamt: Zähler der BMU über die ganze Laufzeit des Akkus – misst bei kleiner Last zu wenig.","kpi.tot_bmu_only":"Zähler der BMU über die ganze Laufzeit des Akkus – kein Tageswert. Tageswerte zeigt das Energie-Dashboard, sobald der Akku in den Energie-Einstellungen eingetragen ist.","pw.idle":"Ruhe","pw.charge":"lädt {p}","pw.discharge":"entlädt {p}","watch.label":"Beobachtet:","watch.cell":"Zelle {name}","trend.title_short":"Trend schwächste Zelle (Tagesminimum)","trend.collecting":"Sammelt ab heute – nach ein paar Tagen erscheint hier der Verlauf.","trend.title":"Trend schwächste Zelle (Tagesminimum, mV zum Median)","trend.now":"jetzt {v} mV","trend.point":"{date}: {v} mV – antippen: Tag abspielen","mod.name":"Modul {m}","mod.name_tower":"Turm {t} · Modul {m}","mod.tip":"Antippen: Detailansicht {name}","mi.sum":{"one":"Modulspannung = Summe der {n} Zelle.","other":"Modulspannung = Summe der {n} Zellen."},"mi.soc_src":" SOC {soc} vom BMS ({src}) – je Modul liefert BYD keinen SOC.","mi.est":" Geschätzt ≈ {v} %: {why}.","mi.est_none":" Schätzung: {why}.","mg.lbl":"Ausgleich","mg.per":"30 T","mg.exp":"exp.","mg.tip":"Experimentell – Sensor „Ausgleich aufgeholt“ der Begleit-Integration. In 30 Tagen hat dieses Modul durch den Ausgleich {v30} gegenüber dem Median seines Turms aufgeholt (7 Tage: {v7}, 90 Tage: {v90}; gezählt: {d} Tage, Stand {bis}). Gerechnet aus den Ausgleichsminuten im Tagesarchiv × {ma} mA, keine Messung – wo das Modul steht, sagt das nicht. + = aufgeholt, − = mehr ausgeglichen als der Median.","est.rest_only":"nur in Ruhe (mind. 10 min ohne Laden/Entladen)","est.rest_unknown":"Ruhe nicht erkennbar","est.flat":"zwischen 10 und 95 % ist die Ruhespannung von LFP zu flach","est.calc":"{soc} % vom BMS {sign} {d} mV ÷ {k} mV/% (Ruhespannung, nur an den Enden aussagekräftig)","cell.tip":"{name} (Zelle {n}): {v} V · {dev} mV zum Median","cell.tip_tower":"{name} (Turm {t}, Zelle {n}): {v} V · {dev} mV zum Median","cell.bal":" · wird ausgeglichen","tw.bal":"{n} im Ausgleich","tw.no_bal":"kein Ausgleich","bal.show_as":"Ausgleich anzeigen als","bal.dots":"Punkte","bal.bars":"Balken","bal.count":{"one":"{n} Zelle wird ausgeglichen","other":"{n} Zellen werden ausgeglichen"},"bal.none":"kein Ausgleich aktiv","bal.unknown":"Ausgleich unbekannt (Sensor aus)","bal.unknown_tip":"In byd_hvs ist der Sensor „Tower 1 Balancing Status“ standardmäßig deaktiviert – unter Geräte & Dienste aktivieren","leg.normal":"normal","leg.lower":"≥ {mv} mV tiefer","leg.median":"— Median {v} V","age.none":"Stand –","age.s":"Stand vor {n} s","age.min":"Stand vor {n} min","age.replay":"Wiedergabe {t}","guide.warn":"{v} V Warngrenze","guide.brake":"{v} V Start Lade-Bremse","scale.title":"Skala der Zellbalken","scale.btn":"⇕ Skala: {label}","scale.auto":"Auto","scale.day":"Tag","scale.day_range":"Tag {lo}–{hi} V","scale.custom":"Eigene","scale.lo":"Skala unten","scale.hi":"Skala oben","scale.hint_auto":"Knapp unter der tiefsten bis knapp über der höchsten Zelle: zeigt kleinste Unterschiede, springt aber mit den Werten.","scale.hint_day":"Fest auf tiefste und höchste Zelle des abgespielten Tages – beim Abspielen springt nichts.","scale.hint_day_wait":"Gilt, sobald oben ein Tag abgespielt wird; bis dahin wie Auto.","scale.hint_fixed":"Fest: zeigt, wo der Akku absolut steht. Unterschiede unter etwa 10 mV erkennt man dann nur noch an den Farben.","poll.btn":"⏱ Abfrage","poll.btn_cur":"⏱ Abfrage alle {s} s","poll.label":"Akku abfragen alle","poll.min_tip":"Die BYD-Integration erlaubt mindestens {min} s","poll.busy":"wird geändert …","poll.cur":"aktuell alle {s} s","poll.hint":"Kürzer = genauer, aber mehr Last am Akku-Steuergerät. Läuft daneben noch ein Logger, stören sich beide eher bei kurzen Abständen; unter {min} s nicht möglich. Die Einstellungen von byd_hvs bleiben unverändert.","dlg.prev":"vorheriges Modul","dlg.next":"nächstes Modul","dlg.close":"Schließen","dlg.cells":"Zellen","dlg.hist24":"Verlauf 24 h","dlg.hist_day":"Verlauf {day}","dlg.last24":"Letzte 24 h","dlg.pick_time":"Zeitpunkt wählen","dlg.now_btn":"Jetzt","dlg.grid":"Zellen im Überblick","dlg.grid_hint":"antippen = im Verlauf hervorheben","dlg.temps":"Temperaturen","dlg.live":"jetzt","dlg.at":"Stand {time}","dlg.at_soc":"Stand {time} · Ladestand {soc} %","dlg.no_cells":"Keine Zelldaten für dieses Modul – der Sensor {id} liefert gerade nichts.","dlg.median":"Median {v} V","dlg.median_tower":"Median Turm {v} V","dlg.sel_hint":"Zelle antippen für Details","dlg.sel_ext":" · 24 h: min {min} V ({tmin}), max {max} V ({tmax})","dlg.sensors":{"one":"{n} Fühler","other":"{n} Fühler"},"dk.avg":"Ø Spannung","dk.vs_all":"zum Median aller Zellen","dk.vs_tower":"zum Median des Turms","dk.delta":"Δ im Modul","dk.bal":"Ausgleich","dk.bal_n":{"one":"{n} Zelle","other":"{n} Zellen"},"dk.bal_none":"keiner","dk.mod_v":"Modulspannung","dk.soc":"SOC (BMS)","dk.soc_tip":"vom BMS ({src}) – je Modul liefert BYD keinen SOC","dk.soc_est":"SOC geschätzt","dk.mg":"Ausgleich 30 T (exp.)","dk.mg_sub":"7 T {v7} · 90 T {v90}","dcell.tip":"{name}: {v} V · {dev} mV zum Median","hist.loading":"Verlauf wird geladen …","hist.err":"Verlauf nicht verfügbar","hist.empty":"Noch kein Verlauf gespeichert – HA sammelt die Werte bei jeder Abfrage.","line.watch":"beobachtet","line.weakest":"schwächste","line.selected":"gewählt","leg.all":"alle Zellen","leg.med":"Median","leg.med_tower":"Median Turm","leg.since":"seit {time}","rp.play":"Tag abspielen","rp.pause":"Pause","rp.prev":"Vortag","rp.next":"Folgetag","rp.live":"Live","rp.slider":"Zeitpunkt im Tag","rp.hint":"Tag wählen und abspielen – Zellen, Kennzahlen und Detailansicht zeigen dann den gewählten Zeitpunkt.","rp.today":"Heute","rp.yesterday":"Gestern","rp.today_tip":"heute bis jetzt","rp.chip_tip":"Spreizung bis {sp} mV · tiefste Zelle {lo} V","rp.cal":"Kalender: alle Tage im Archiv","rp.loading":"lade {day} …","rp.no_data":"Für {day} gibt es keine Zellwerte.","rp.err_load":"Tag nicht ladbar","cal.prev":"Vormonat","cal.next":"Folgemonat","cal.tip":"Spreizung bis {sp} mV · tiefste Zelle {lo} V · Ladestand {a}–{b} %","cal.ok":"Spreizung < 200 mV","cal.ha":"nur HA-Verlauf","mm.title":"Min/Max je Zelle","mm.off":"Aus","mm.today":"Heute","mm.24h":"24 h","mm.reset":"Seit Zurücksetzen","mm.reset_btn":"Jetzt zurücksetzen","mm.hint":"Rot bis zum Tiefstwert, gelb bis zum aktuellen Wert, grün bis zum Höchstwert im Zeitraum.","mm.lo":"Tiefstwert","mm.cur":"jetzt","mm.hi":"Höchstwert","mm.p_today":"Min/Max seit Mitternacht","mm.p_24h":"Min/Max der letzten 24 h","mm.p_reset":"Min/Max seit {when}","mm.p_replay":"Min/Max des abgespielten Tags","mm.loading":"Min/Max wird geladen …","cell.mm":" · Tiefstwert {lo} V · Höchstwert {hi} V","bms.btn":"BMS-Log","bms.title":"BMS-Ereignislog","bms.loading":"lädt …","bms.missing":"Noch keine Ereignisliste ({url}). Sie entsteht, sobald die Begleit-Integration das BMS-Log zum ersten Mal gelesen hat.","bms.count":"{n} Ereignisse · Stand {t}","bms.cal_last":"Letzte SOC-Feinkalibrierung: {t} ({soc}) · {n} in 30 Tagen","bms.fault_last":"Letzter Fehler: {t}","bms.no_fault":"Kein Fehler im Log","bms.clock_ahead":"Akku-Uhr geht {d} vor","bms.clock_behind":"Akku-Uhr geht {d} nach","bms.run":"Letzter Lesevorgang: {t}","bms.f.all":"Alle","bms.f.cal":"Kalibrierung","bms.f.chg":"Laden/Entladen","bms.f.bal":"Ausgleich","bms.f.err":"Fehler","bms.f.sys":"System","bms.p.7":"7 Tage","bms.p.30":"30 Tage","bms.p.90":"90 Tage","bms.p.all":"Alles","bms.p_note":"Vor den letzten {d} Tagen enthält die Liste nur Feinkalibrierungen, Fehler, Ein/Aus und Firmware.","bms.more":"{n} weitere anzeigen","bms.none":"Keine Ereignisse in dieser Auswahl.","bms.raw":"Rohdaten","bms.offset":"Zeit um {d} korrigiert (Akku-Uhr)","bms.note":"Zeiten in Ortszeit. Einträge der letzten Tage sind um die Abweichung der Akku-Uhr korrigiert, ältere stehen in Akku-Uhrzeit. Eintrag antippen zeigt die Rohdaten. Feinkalibrierung: Der Ladestand springt nicht. „angezeigt“ ist der Ladestand des BMS (ganze Zahl), „Ziel“ der Wert laut Zellspannung. Das BMS führt die Anzeige danach schrittweise nach. „Rest“ beim Ende einer Kalibrierung blieb offen.","bms.soc":"SOC {v} %","bms.soc_cal":"angezeigt {a} % · Ziel {b} %","bms.soc_cal_rest":"angezeigt {a} % · Ziel {b} % (Rest)","bms.soc_jump":"SOC {a} → {b} %","bms.clock_set":"Uhr gestellt auf {t}","bms.warn":"Warnung {n}: {w}","bms.fault":"Fehlerwort {v}","bms.nr_u":"höchste Zelle Nr. {a} · tiefste Nr. {b}","bms.nr_t":"wärmster Fühler Nr. {a} · kältester Nr. {b}","bms.nr_mod":"{n} (Modul {m})","poll.off":"Aus","poll.cur_off":"aus – es gilt das Intervall von byd_hvs","poll.no_logger":"Das Abfrageintervall stellt die Begleit-Integration „BYD HVS/HVM Logger“ ein. Ohne sie gilt das Intervall aus den Optionen von byd_hvs.","poll.open_opts":"Optionen von byd_hvs öffnen","info.btn":"Akku-Info","info.title":"Akku-Info","info.total":"Gesamt","info.bms":"BMS {t}","info.serial":"Seriennummer","info.type":"Typ","info.type_val":"{type} · {t} × {m} Module · {kwh} kWh","info.soc":"SOC","info.soh":"SOH","info.u_int":"Spannung (intern)","info.u_link":"Spannung (Link)","info.current":"Strom","info.power":"Lade-/Entladeleistung","info.uminmax":"Umin / Umax","info.uavdiff":"Uav / Udiff","info.temps":"Tmin / Tmax","info.t_bat":"Temperatur Akku","info.charged":"total geladen","info.discharged":"total entladen","info.eta":"Wirkungsgrad","info.src_since":"Energie-Einstellungen, seit {d}","info.src_energy":"Energie-Einstellungen","info.bmu_charged":"total geladen (BMU)","info.bmu_discharged":"total entladen (BMU)","info.bmu_eta":"Wirkungsgrad (BMU)","info.bal":"Zellen im Ausgleich","info.fw":"Firmware BMU / BMS","info.pt":"Parameter-Tabelle (PT)","info.state":"Status","info.inverter":"Wechselrichter","info.modules":"Module","info.mod":"Modul","info.col_u":"U","info.col_minmax":"Umin / Umax (V)","info.col_avdiff":"Uav / Udiff","info.col_t":"T","info.col_bal":"Ausgl.","info.col_soc":"SOC","info.copy":"Als Text kopieren","info.copied":"kopiert ✓","info.soc_tip":"SOC je Modul nur geschätzt – in Ruhe und unter 10 % bzw. über 95 %; dazwischen ist die Spannung von LFP zu flach.","info.no_logger":"Begleit-Integration „BYD HVS/HVM Logger“ nicht gefunden: Ohne sie gibt es keinen Knopf BMS-Log und keinen Verlauf. Installieren, dann unter Einstellungen → Geräte & Dienste hinzufügen. Erscheint sie dort nicht, Home Assistant einmal neu starten.","info.no_logger_link":"Anleitung","info.no_bal":"Der Sensor {id} fehlt oder ist deaktiviert (bei byd_hvs ab Werk aus). Ohne ihn zeigt die Karte nicht, welche Zellen gerade ausgeglichen werden. Bei den Entitäten von byd_hvs aktivieren, je Turm einer.","bms.read_off":"Lesen aus (Begleit-Integration)","bms.next":"Nächster Lesevorgang {t} (alle {h} h)","bms.reading":"Lesevorgang läuft seit {t}","bms.next_soon":"in Kürze","bms.read_recent":"zuletzt vor {m} min angestoßen – unter 2 h kommt meist nichts Neues","bms.read_now":"Jetzt lesen","bms.read_started":"Lesevorgang gestartet – neue Einträge erscheinen in ein paar Minuten.","bms.read_failed":"Lesen nicht möglich","rpg.power":"Leistung (− = Laden)","rpg.tip":"Antippen oder ziehen: Zeitpunkt wählen","rpg.aria":"Tagesverlauf von Leistung, Ladestand und Ausgleich","info.retro":"Modul nachrüsten …","rf.title":"Modul nachrüsten oder tauschen","rf.rule":"BYD: Ein neues Modul nur einsetzen, wenn der Akku zwischen 25 und 35 % steht. Alle Module eines Turms dürfen höchstens 5 % auseinanderliegen; neue Module kommen mit etwa 30 %. Sonst drohen vorübergehender Kapazitätsverlust und Sprünge im Ladestand. Gilt auch beim Tausch eines Moduls.","rf.src":"Quelle: BYD Battery-Box Premium HVS/HVM Service Guideline V1.5, Abschnitte 2.7 und 3.2.","rf.tower":"Turm","rf.target":"Ziel-Ladestand","rf.target_hint":"Wert aus der Tabelle deiner BYD-Anleitung (Spannung des neuen Moduls → Ladestand), sonst 30 %. Fenster: Ziel ± 5 %.","rf.meas":"Neues Modul, gemessen (optional)","rf.meas_hint":"Spannung des neuen Moduls mit dem Multimeter – nur zum Vergleich","rf.ready":"Bereit zum Einbau – {tower} steht bei {soc} % (Fenster {lo}–{hi} %)","rf.down":"Noch nicht bereit: {tower} steht bei {soc} % – auf {ziel} % entladen{kwh}","rf.up":"Noch nicht bereit: {tower} steht bei {soc} % – auf {ziel} % laden{kwh}","rf.kwh":" (≈ {kwh} kWh)","rf.nosoc":"Ladestand nicht lesbar","rf.c_soc":"Ladestand {tower}","rf.c_soc_val":"{soc} % · Ziel {ziel} % ({lo}–{hi} %)","rf.c_state":"Zustand","rf.st_rest":"in Ruhe – Spannungen vergleichbar","rf.st_short":"erst kurz in Ruhe – Spannungen nach 10 min vergleichbar","rf.st_flow":"{pw} – Spannungen erst nach 10 min Ruhe vergleichbar","rf.unknown":"unbekannt","rf.c_full":"Zuletzt voll geladen","rf.full_now":"gerade voll","rf.full_today":"heute, {time}","rf.full_ago":{"one":"vor {n} Tag ({date})","other":"vor {n} Tagen ({date})"},"rf.full_none":"nicht in den letzten {n} Tagen","rf.full_tip":"Vorher einmal auf 100 % laden – dann stimmt der Ladestand des BMS am besten.","rf.c_mods":"Module untereinander","rf.c_mods_val":"{lo}–{hi} V je Zelle (Spanne {d} mV)","rf.new_row":"neu (gemessen)","rf.col_u":"Spannung","rf.col_avg":"Ø je Zelle","rf.col_d":"zum Turm-Ø","rf.meas_warn":"Die gemessene Spannung weicht deutlich vom Bestand ab – Messung und Ladestand prüfen.","rf.meas_note":"Spannungen nur als Gegenprobe: Zwischen 10 und 95 % ist die Ruhespannung von LFP sehr flach, und Multimeter haben oft 0,5 % Toleranz oder mehr. Entscheidend ist der Ladestand. Vergleichbar sind Spannungen nur in Ruhe.","rf.steps_h":"So geht's","rf.s1":"Ein paar Tage vorher einmal auf 100 % laden.","rf.s2":"Auf das Ziel bringen: mit „Anfahren und halten“ (Fronius GEN24), mit der Akku-Steuerung („Entladen“ bzw. „Laden aus Netz“ mit Ziel-Ladestand) – oder warten, bis der Hausverbrauch den Akku leert.","rf.s3":"Steht hier „Bereit zum Einbau“: Einbau nach der BYD-Anleitung, am besten durch den Installateur. Danach die Modulzahl in BYD Be Connect anpassen (laut BYD nach jeder Änderung der Modulzahl).","rf.s4":"Danach in dieser Karte prüfen, ob die Zellen des neuen Moduls zu den anderen passen, und den Akku einmal voll laden. Den Verlauf zeigt „Verlauf & Bericht“.","rf.ready_out":"Im Ziel-Fenster ({lo}–{hi} %), aber außerhalb von 25–35 % – BYD nennt 25–35 %. Nur so einbauen, wenn deine BYD-Anleitung diesen Wert vorgibt. ({tower}: {soc} %)","rf.ctl_h":"Anfahren und halten (Fronius GEN24)","rf.ctl_info_down":"Der Hausverbrauch entlädt den Akku bis {ziel} % (≈ {kwh} kWh – je nach Verbrauch einige Stunden), dann hält ihn die Notstromreserve dort. Das Laden (PV und Netz) bleibt bis zur gewählten Zeit gesperrt.","rf.ctl_info_up":"Lädt aus dem Netz auf {ziel} % (≈ {kwh} kWh, Leistung der Akku-Steuerung), dann hält die Notstromreserve den Stand, und das Laden bleibt bis zur gewählten Zeit gesperrt.","rf.ctl_info_ok":"Hält den Akku bei {ziel} %: Notstromreserve nach unten, Ladesperre nach oben – bis zur gewählten Zeit.","rf.ctl_until":"Halten bis","rf.ctl_start":"Starten …","rf.ctl_confirm":"Laden & Halten mit Ladesperre starten – Ziel {ziel} %, bis {until}? Die Ladesperre ist eine Modbus-Einstellung: Fällt Home Assistant aus, bleibt das Laden gesperrt. Bei Stromausfall gibt der Wechselrichter nur das Entladen frei. An einer echten Anlage noch nicht getestet – vorher den Test aus der Anleitung machen.","rf.ctl_until_bad":"„Halten bis“ muss mindestens 5 Minuten in der Zukunft liegen.","rf.ctl_yes":"Ja, starten","rf.ctl_no":"Abbrechen","rf.ctl_busy_btn":"Wird gestartet …","rf.ctl_run":"Läuft – Ziel {ziel} %, hält bis {until}.","rf.ctl_ph_charge":"Lädt gerade aus dem Netz auf {ziel} % – danach wird das Laden gesperrt.","rf.ctl_ph_block":"✓ Laden gesperrt (PV und Netz), nach unten hält die Notstromreserve.","rf.ctl_ph_leak":"Achtung: Der Akku lädt trotz Ladesperre – die Sperre wirkt an diesem Wechselrichter offenbar nicht.","rf.ctl_ph_wait":"Ladesperre wird gesetzt …","rf.ctl_stop":"Beenden","rf.ctl_busy":"Laden & Halten läuft bereits ohne Ladesperre (bis {until}) – erst in der Akku-Steuerung beenden.","rf.ctl_stale":"Die Ladesperre vom letzten Lauf ist noch aktiv – die Automation „Ladesperre“ löst sie gleich.","rf.ctl_admin":"Starten und beenden können nur Administratoren.","rf.ctl_multi":"Gesteuert wird nach dem Ladestand des ganzen Akkus, nicht nur des gewählten Turms.","rf.ctl_err":"Nicht gestartet: {e}","rf.ctl_not_set":"Ziel, „Halten bis“ oder Ladesperre kamen in Home Assistant nicht an.","rf.ctl_ph_stuck":"Die Ladesperre greift seit 3 Minuten nicht – ist die Automation „Ladesperre“ (fronius_akku_ladesperre) eingerichtet und an? Bis dahin kann PV den Akku laden.","info.hist":"Verlauf & Bericht …","hist.title":"Verlauf & Bericht","hist.intro":"Abstand jedes Moduls zum Median seines Turms beim tiefsten Ladestand jedes Tages – dort zeigen sich schwache Module und Zellen. Ein neues oder getauschtes Modul sollte sich nach dem Einbau an die anderen angleichen.","hist.kind_min":"tiefste Zelle","hist.kind_avg":"Ø Modul","hist.days":{"one":"{n} Tag","other":"{n} Tage"},"hist.all":"alle","hist.no_logger":"Der Verlauf braucht das Tagesarchiv (Begleit-Integration „BYD HVS/HVM Logger“ ab 0.4.0 – oder archiv/akku_archiv.py).","hist.no_data":"Noch keine Modul-Kennzahlen im Archiv. Sie entstehen ab der nächsten Nacht (Archiv-Skript ab Version 1.1.0); ältere Tage rechnet das Skript nach und nach nach.","hist.no_range":"Keine Werte in diesem Zeitraum.","hist.y_min":"tiefste Zelle des Moduls zum Turm-Median (mV)","hist.y_avg":"Ø der Modulzellen zum Turm-Median (mV)","hist.tip":"{date}: {name} {v} mV (Ladestand {soc} %)","hist.count":{"one":"{n} Tag","other":"{n} Tage"},"hist.first":"Beginn","hist.last":"zuletzt","hist.change":"Änderung","hist.rep_h":"Zustandsbericht","hist.rep_text":"Für Installateur oder BYD: aktuelle Werte, Module, Verlauf je Modul, schwächste Zellen, Ausgleich, Kapazität, Trend der schwächsten Zelle und BMS-Log in einer Datei. Im Browser öffnen und als PDF drucken.","hist.rep_dl":"Bericht herunterladen (HTML)","rep.title":"Akku-Zustandsbericht","rep.created":"Erstellt am {t}","rep.now":"Aktuelle Werte","rep.hist":"Module beim tiefsten Ladestand des Tages","rep.hist_min":"Tiefste Zelle je Modul zum Median des Turms (mV)","rep.hist_avg":"Ø der Modulzellen zum Median des Turms (mV)","rep.table":"Werte der letzten {n} Tage – tiefste Zelle je Modul zum Turm-Median (mV)","rep.day":"Tag","rep.soc":"Ladestand","rep.trend_val":"Am {da}: {a} mV, am {db}: {b} mV.","rep.bms":"BMS-Ereignislog","rep.errors":"Fehler (letzte {n} Tage)","rep.no_errors":"keine","rep.footer":"Erstellt mit HA BYD HVS/HVM Logger (Akku-Zellen-Karte {v}). Werte vom BMS über die Integration byd_hvs; Kennzahlen je Modul zum Zeitpunkt des tiefsten Ladestands des Tages (Tagesarchiv).","rep.xh_hint":"Tipp: Mit der Maus über ein Diagramm fahren (am Handy antippen oder mit dem Finger darüberwischen) – ein Kästchen zeigt alle Werte dieses Tages. Gepunktet unterstrichene Begriffe und die Zahlen in ihren Zeilen und Spalten erklären sich genauso.","rx.type":"Akku-Typ laut BMS, Türme × Module je Turm und die Nennkapazität daraus (Nennwert des Typs × Zahl der Module).","rx.soc":"Ladestand (State of Charge) laut BMS.","rx.soh":"Gesundheit (State of Health) laut BMS: geschätzter Anteil der Nennkapazität, der noch nutzbar ist.","rx.uminmax":"Tiefste und höchste Zellspannung; darunter, welche Zelle es ist (z. B. M2.7 = Modul 2, Zelle 7).","rx.uavdiff":"Mittel aller Zellspannungen / Abstand zwischen höchster und tiefster Zelle.","rx.temps":"Tiefste und höchste Temperatur, die das BMS in den Modulen misst.","rx.e_in":"Energie in den Akku laut Akku-Zähler der Energie-Einstellungen von Home Assistant, seit dem genannten Monat.","rx.e_out":"Energie aus dem Akku laut Akku-Zähler der Energie-Einstellungen von Home Assistant, seit dem genannten Monat.","rx.e_eta":"Entladen geteilt durch geladen, aus denselben Zählern.","rx.bmu_in":"Energie in den Akku laut Zähler der BMU über die ganze Laufzeit des Akkus. Misst bei kleiner Last zu wenig.","rx.bmu_out":"Energie aus dem Akku laut Zähler der BMU über die ganze Laufzeit des Akkus. Misst bei kleiner Last zu wenig.","rx.bmu_eta":"Entladen geteilt durch geladen nach den Zählern der BMU, die bei kleiner Last zu wenig messen.","rx.bal":"Zellen, die das BMS gerade ausgleicht: Es entlädt Zellen, die höher stehen als die übrigen, über Widerstände, damit alle gleich hoch stehen.","rx.fw":"BMU: Steuerung des ganzen Akkus. BMS: Steuerung je Turm.","rx.col_u":"Spannung des Moduls: Summe seiner Zellspannungen.","rx.col_minmax":"Tiefste und höchste Zellspannung im Modul.","rx.col_avdiff":"Mittel der Zellspannungen des Moduls / Abstand zwischen höchster und tiefster Zelle.","rx.col_t":"Tiefste bis höchste Temperatur im Modul.","rx.h_day":"Alle Werte der Zeile stammen vom Zeitpunkt mit dem tiefsten Ladestand dieses Tages.","rx.h_soc":"Tiefster Ladestand des Tages.","rx.h_mod":"Modul {m}: tiefste Zelle des Moduls zum Median aller Zellen des Turms, in mV. Gelb ab {w} mV darunter, rot ab {a} mV.","rx.h_lo":"Tiefste Zelle {v} mV unter dem Median des Turms, beim tiefsten Ladestand des Tages ({soc}).","rx.h_hi":"Tiefste Zelle {v} mV über dem Median des Turms, beim tiefsten Ladestand des Tages ({soc}).","rx.h_eq":"Tiefste Zelle genau auf dem Median des Turms, beim tiefsten Ladestand des Tages ({soc}).","rx.h_ok":"Unauffällig: gelb erst ab {w} mV unter dem Median.","rx.c_cell":"Zelle (z. B. M2.7 = Modul 2, Zelle 7), die schwächsten zuerst.","rx.c_first":"Median am Anfang des Zeitraums (Zahl der Tage im Spaltenkopf): Abstand der Zelle zum Median des Turms.","rx.c_last":"Median am Ende des Zeitraums (Zahl der Tage im Spaltenkopf): Abstand der Zelle zum Median des Turms.","rx.c_change":"Zuletzt minus Beginn. Gelb ab 20 mV Rückgang, rot ab 50 mV: Die Zelle fällt gegenüber dem Turm zurück.","rx.b_avg":"Wie viele Minuten jede Zelle des Moduls im Schnitt an einem Tag ausgeglichen wurde, über alle Tage des Zeitraums.","rx.b_days":"Anteil der Tage, an denen das BMS in diesem Modul überhaupt ausgeglichen hat.","rx.b_cells":"An Tagen mit Ausgleich: wie viele Zellen des Moduls im Schnitt dabei waren.","rx.k_date":"Tag, an dem die Messung endete.","rx.k_dir":"Geladen von leer bis voll oder entnommen von voll bis leer.","rx.k_kwh":"Gemessene Energie zwischen leer und voll; die Energie in die Gegenrichtung ist schon abgezogen.","rx.k_pct":"Gemessene Energie geteilt durch die Nennkapazität.","rx.k_h":"Wie lange die Messung von leer bis voll bzw. von voll bis leer dauerte.","rx.k_soc":"Ladestand laut BMS, als „leer“ bzw. „voll“ erkannt wurde. Liegt er weit weg von 1 % bzw. 100 %, lag die Anzeige daneben.","rx.k_other":"Energie in die Gegenrichtung während der Messung – in kWh schon abgezogen.","rx.cap_min":"Je Modul die tiefste Zelle minus Median aller Zellen des Turms. Der Median ist der mittlere Wert – eine einzelne schwache Zelle zieht ihn kaum mit.","rx.cap_avg":"Mittel aller Zellen des Moduls minus Median des Turms. Steht ein ganzes Modul tiefer, zeigt es sich hier; eine einzelne schwache Zelle eher bei „{k}“.","rx.cap_bal":"Ausgleich (Balancing): Das BMS entlädt Zellen, die höher stehen als die übrigen, über Widerstände, damit alle gleich hoch stehen.","rx.cap_cap":"Leer: Die tiefste Zelle erreicht ≈ 2,85 V, das BMS setzt 1 %. Voll: Die höchste Zelle erreicht ≈ 3,65 V, das BMS setzt 100 %.","rx.cap_jump":"Um wie viele Prozentpunkte das BMS seinen Ladestand versetzt, wenn es „leer“ (rot) oder „voll“ (grün) erkennt – z. B. von 13 auf 1 %. Je größer, desto weiter lag die Anzeige vorher daneben.","rx.trend":"Tagesminimum der schwächsten Zelle zum Median, aus der Langzeitstatistik von Home Assistant. Gestrichelt: Warnschwelle (gelb) und Alarmschwelle (rot).","rep.tip_warn":"Gelb: {v} mV oder mehr unter dem Median des Turms (Warnschwelle)","rep.tip_bad":"Rot: {v} mV oder mehr unter dem Median des Turms (Alarmschwelle)","hist.v_mod":"Module","hist.v_bal":"Ausgleich","hist.v_cap":"Kapazität","hist.bal_intro":"Beim Ausgleich (Balancing) entlädt das BMS einzelne Zellen über Widerstände, damit alle gleich hoch stehen – es sind die Zellen, die höher stehen als die übrigen. Gezeigt ist je Modul, wie viele Minuten am Tag seine Zellen im Schnitt ausgeglichen wurden (gleitend über 7 Tage). Ein Modul, das kaum ausgeglichen wird, während die anderen viel ausgeglichen werden, steht tiefer als die übrigen.","hist.cap_intro":"Gemessen wird die Energie, die zwischen leer und voll wirklich in den Akku hinein- oder aus ihm herausging. Leer: Die tiefste Zelle erreicht ≈ 2,85 V – das BMS setzt den Ladestand auf 1 %. Voll: Die höchste Zelle erreicht ≈ 3,65 V – das BMS setzt ihn auf 100 %. Die tiefste bzw. höchste Zelle bestimmt also, was nutzbar ist. Zum Vergleich die Nennkapazität und gestrichelt die Energie, die beim Entladen je 100 % der SOC-Anzeige herauskam (zwischen 30 und 95 %) – stimmt die Anzeige, liegt sie bei der nutzbaren Kapazität. Liegt das BMS daneben, springt sein Ladestand an den Enden (unteres Diagramm).","hist.mk_fw":"FW","hist.mk_fw_l":"Firmware-Update","hist.mk_sn":"SN","hist.mk_sn_l":"Seriennummer geändert (Modul getauscht?)","hist.mk_err":"!","hist.mk_err_l":"Fehler laut BMS","hist.mk_fail":"fehlgeschlagen","hist.mk_own":"braun: eigene Markierung","hist.mk_ends_u":"Striche unten: leer laut BMS","hist.mk_ends_o":"Striche oben: voll laut BMS","hist.mk_u":"leer laut BMS ({a} → {b} %)","hist.mk_o":"voll laut BMS ({a} → {b} %)","hist.bal_y":"Ausgleich je Zelle (Minuten am Tag, gleitend über 7 Tage)","hist.bal_tip":"{date}: {name} {v} min je Zelle (an dem Tag {d} min)","hist.bal_avg":"Ø Minuten je Zelle und Tag","hist.bal_days":"Tage mit Ausgleich","hist.bal_cells":"Zellen mit Ausgleich (Ø)","hist.bal_low":"Modul {m} wird deutlich seltener ausgeglichen als die übrigen – seine Zellen stehen tiefer als die der anderen Module.","hist.ix_none":"Noch keine Werte – das Tagesarchiv-Skript ab Version 1.2.0 rechnet sie für alle Tage nach (bis zu 25 s je Lauf).","hist.cap_l":"geladen leer → voll","hist.cap_v":"entnommen voll → leer","hist.cap_scale":"je 100 % SOC-Anzeige (Entladung 30–95 %)","hist.cap_scale_tip":"{date}: {v} kWh je 100 % der SOC-Anzeige (Entladung zwischen 30 und 95 %, Mittel über 30 Tage)","hist.cap_tip":"{date}: {dir} {v} kWh ({p} % der Nennkapazität)","hist.cap_nom":"Nennkapazität {v} kWh","hist.cap_last":"Zuletzt {dir}: {v} kWh am {date} – {p} % der Nennkapazität ({n} kWh).","hist.cap_scale_last":"Beim Entladen zwischen 30 und 95 % kamen zuletzt ≈ {v} kWh je 100 % der SOC-Anzeige heraus.","hist.cap_thru":"Im Zeitraum entnommen: {v} kWh ≈ {c} volle Zyklen.","hist.cap_src_wr":"Energie aus den Akku-Zählern des Wechselrichters ({n} von {m} Tagen) – laut BMS wären es {p} % weniger.","hist.cap_src_bms":"Energie laut BMS (byd_hvs). Das BMS kann bei kleiner Last zu wenig Strom melden (gemessen an einer HVS 12,8) – genauer sind die Akku-Zähler des Wechselrichters (Begleit-Integration ab 0.5.0).","hist.cap_none":"Noch keine Messung im Zeitraum: Dafür braucht es einmal leer (tiefste Zelle ≤ 2,865 V unter 30 % oder Ladestand ≤ 2 % – dort setzt das BMS auf 1 %) und danach voll (höchste Zelle ≥ 3,64 V oder Ladestand ≥ 99,5 %) – oder umgekehrt – mit vollständigen Archivtagen dazwischen und kaum Energie in der Gegenrichtung.","hist.cap_how":"So kommt eine Messung zustande: den Akku einmal ganz leer fahren – am besten mit kleinem, gleichmäßigem Strom (≈ 0,2 C{kw}), bis das BMS auf 1 % springt – und danach ohne Unterbrechung voll laden, oder umgekehrt. Stoppt der Wechselrichter vorher an seinem Mindest-Ladestand oder an der Notstromreserve, entsteht kein Leer-Punkt – wer sie dafür senkt, stellt sie danach wieder zurück.","hist.cap_y":"Energie zwischen leer und voll (kWh)","hist.jump_y":"Sprung des Ladestands an den Enden laut BMS (Prozentpunkte)","hist.jump_u":"unten (leer)","hist.jump_o":"oben (voll)","hist.jump_tip":"{date}: {kind} {a} → {b} % ({v} Punkte)","hist.jump_last":"Zuletzt leer am {date}: Das BMS zeigte noch {a} % und setzte auf {b} % ({v} Punkte; Ø der letzten fünf {m}).","hist.jump_none":"Keine Sprünge und keine Feinkalibrierungen – sie kommen aus dem BMS-Log (Paketteil bmslog oder Begleit-Integration ab 0.3.0).","hist.col_date":"Datum","hist.col_dir":"Messung","hist.col_pct":"der Nennkapazität","hist.col_h":"Dauer","hist.col_soc":"SOC laut BMS","hist.col_other":"Gegenrichtung (kWh)","rep.bal":"Ausgleich (Balancing) – letzte 365 Tage","rep.cap":"Kapazität","rep.marks":"Markierungen","hist.cap_soh":"Gesundheit laut BMS (SoH): {v} % – das wären ≈ {k} kWh.","hist.v_cell":"Zellen","hist.cell_intro":"Abstand jeder Zelle des gewählten Moduls zum Median ihres Turms beim tiefsten Ladestand des Tages. Standardmäßig nur Tage, an denen der Ladestand bis 10 % fiel – nur sie sind vergleichbar, denn je tiefer der Ladestand, desto größer die Abstände. Farbig die vier schwächsten Zellen, die Tabelle vergleicht den Median der ersten und der letzten 7 Tage.","hist.cell_y":"Zelle zum Turm-Median beim tiefsten Ladestand (mV)","hist.cell_cmp":"Tage bis 10 %","hist.cell_all":"alle Tage","hist.cell_rest":"übrige Zellen","hist.cell_tip":"{date}: {name} {v} mV (Ladestand {soc} %)","hist.cell_first":"Beginn (Median 7 Tage)","hist.cell_last":"zuletzt (Median 7 Tage)","hist.cell_none_cmp":"Im Zeitraum gibt es keine Tage, an denen der Ladestand bis 10 % fiel – gezeigt werden alle Tage.","hist.col_cell":"Zelle","hist.cd_none":"Noch keine Werte je Zelle – das Tagesarchiv-Skript ab Version 1.3.0 rechnet sie für alle Tage nach (bis zu 25 s je Lauf).","rep.cells":"Schwächste Zellen – {name} (Tage mit Ladestand bis 10 %)","hist.zn_tip":{"one":"Zwangsnachladung aus dem Netz","other":"{n} Zwangsnachladungen aus dem Netz"},"hist.zn_leg":{"one":"roter Punkt: {n} Zwangsnachladung im Zeitraum (Wechselrichter lädt unter der Reserve aus dem Netz nach; aus Stundenwerten)","other":"rote Punkte: {n} Zwangsnachladungen im Zeitraum (Wechselrichter lädt unter der Reserve aus dem Netz nach; aus Stundenwerten)"},"rpg.forced":"Zwangsnachladung","rpg.forced_tip":"Nachladung bis zur Reserve {a}–{b} · ~{wh} Wh","bms.v.list":"Liste","bms.v.months":"Monate","bms.m.months":{"one":"{n} Monat","other":"{n} Monate"},"bms.m.month":"Monat","bms.m.cal":"Feinkalibrierung","bms.m.rough":"Grobkalibrierung","bms.m.ju":"Sprung unten (Anzahl · Ø Punkte)","bms.m.jo":"Sprung oben (Anzahl · Ø Punkte)","bms.m.bal":"Ausgleich Ø min je Zelle und Tag","bms.m.err":"Fehler","bms.m.fw":"Firmware (Tage)","bms.m.on":"Einschalten","bms.m.none":"Noch keine Ereignisse im BMS-Log.","bms.m.note":"Je Monat aus dem ganzen BMS-Log: Feinkalibrierungen, Sprünge des Ladestands an den Enden, Fehler, Firmware-Updates und Einschalten. Ausgleich kommt aus dem Tagesarchiv (Ø über alle Module), weil das BMS-Log Ausgleichs-Ereignisse nur für die letzten {d} Tage liefert.","pop.bilanz":"Bilanz","pop.bilanz_t":"Akku-Bilanz","pop.steuerung":"Steuerung","pop.steuerung_t":"Akku-Steuerung","card.name":"Akku-Zellen (BYD HVS/HVM)","card.desc":"Alle Zellen eines BYD-Akkus (1–3 Türme) je Modul mit Abweichung, Ausgleich und 24-h-Verlauf","tw.link":"Link {v} V","tw.link_tip":"Spannung am Link (Ausgang des Turms zum Wechselrichter)","tw.cut":"getrennt","tw.cut_tip":"Der Link dieses Turms hat fast keine Spannung, ein anderer Turm schon: Der Turm ist vom Bus getrennt (z. B. voll oder eine Zelle zu hoch) und lädt und entlädt gerade nicht.","rpg.tsoc":"Turm {t}","ed.title":"Überschrift","ed.title_h":"leer = Akku-Typ und Größe","ed.watch":"Beobachtete Zellen","ed.watch_h":"Zahl = Zelle im Turm 1, sonst M1.15, T2.M1.15 oder T2.47","ed.trend":"Trend der schwächsten Zelle","ed.entity":"Sensor","ed.days":"Tage","ed.warn_mv":"Gelb ab (unter dem Median)","ed.alarm_mv":"Rot ab (unter dem Median)","ed.scale":"Skala","ed.minmax":"Min/Max je Zelle","ed.balancing_style":"Ausgleich zeigen als","ed.start_h":"Skala, Min/Max und Ausgleich sind Startwerte – unten an der Karte je Gerät umschaltbar","ed.soc_estimate":"Modul-SOC schätzen","ed.balance_gain":"Ausgleich je Modul (experimentell)","ed.balance_gain_h":"Nur mit dem Sensor „Ausgleich aufgeholt (experimentell)“ der Begleit-Integration ab 1.2.0 – der ist ab Werk deaktiviert und muss in HA aktiviert werden.","ed.replay":"Wiedergabe-Leiste","ed.info":"Akku-Info","ed.more":"Weitere Einstellungen","ed.language":"Sprache","ed.lang_auto":"wie Home Assistant","ed.totals":"Zähler für „rein / raus“","ed.totals_h":"Energie-Einstellungen: ganze Langzeitstatistik; BMU: Zähler des Akkus","ed.tot_energy":"Energie-Einstellungen","ed.tot_bmu":"BMU des Akkus","ed.power_positive":"Leistung positiv beim","ed.pw_discharge":"Entladen (wie byd_hvs)","ed.pw_charge":"Laden","ed.history_days":"Tage im HA-Verlauf","ed.history_h":"wie lange der Recorder aufhebt (Standard 10)","ed.prefix":"Anfang der Entitäts-IDs","ed.prefix_h":"Standard byd","ed.yaml":"„{key}“ lässt sich nur im Code-Editor einstellen","hist.fine_leg":"Feinkalibrierung (angezeigt − Ziel)","hist.fine_tip":"{date}: Feinkalibrierung – angezeigt {a} %, Ziel {b} % ({v} Punkte)","hist.fine_rest":"Nachführen endete bei {a} % (Ziel {b} %)","hist.fine_low":"binnen 24 h doch leer: {a} → {b} %","hist.fine_last":"Zuletzt Feinkalibrierung am {date}: angezeigt {a} % · Ziel {b} % ({v} Punkte; Ø der letzten fünf {m}).","hist.fine_note":"Feinkalibrierung: Bei kleinem Strom schätzt das BMS den Ladestand neu (Ziel) und führt die Anzeige langsam nach. Plus heißt wie bei „unten“: Es zeigte mehr, als drin war. Ein Hinweis, keine Messung der Kapazität – das Ziel stimmt nicht immer, manchmal folgt binnen eines Tages doch noch „leer“.","hist.jump_y2":"Sprung an den Enden und Abweichung bei Feinkalibrierung laut BMS (Prozentpunkte)","kpi.eta_bad_sub":"Statistik prüfen","kpi.eta_young_sub":"noch zu wenig Daten","kpi.eta_bad_tip":"Mehr raus als rein: {o} kWh entladen, aber nur {c} kWh geladen (seit {d}) – so viel kann der Akku nicht abgeben, auch wenn er zu Beginn voll war. Meist fehlt ein Stück der Langzeitstatistik oder ein Zähler wurde gewechselt. Prüfen unter Einstellungen → Werkzeuge → Statistik (ältere Versionen: Entwicklerwerkzeuge → Statistik).","kpi.eta_young_tip":"{o} kWh entladen und {c} kWh geladen (seit {d}): Der Akku war beim Beginn der Statistik geladen. Der Wirkungsgrad sagt erst nach weiteren Ladungen etwas aus.","kpi.tot_meter":"Zählerstand der Sensoren: {c} / {o} kWh, {eta} %","kpi.eta_months":"Monate, in denen mehr herauskam als hinein – mehr, als ein voller Akku hergibt: {list}.","kpi.eta_months_ok":"Dort stimmt die Langzeitstatistik nicht; der Wirkungsgrad ist darum unsicher – ohne diese Monate geschätzt {eta}. Prüfen unter Einstellungen → Werkzeuge → Statistik (ältere Versionen: Entwicklerwerkzeuge → Statistik).","ver.pkg":"Paket {v}","ver.stale":"Paket {neu} ist installiert, dieser Browser führt aber noch {alt} aus seinem Zwischenspeicher aus. Die neue Fassung ist jetzt geholt: Seite neu laden. Zeigt „Akku-Info“ danach noch {alt}: Strg+F5 (Mac: Cmd+Shift+R, Safari: Option+Cmd+R), sonst den Browser-Cache leeren; in der Companion-App „Frontend-Cache zurücksetzen“.","bms.p.14":"14 Tage","hist.cell_first_n":"Beginn (Median {d})","hist.cell_last_n":"zuletzt (Median {d})","hist.cell_first_none":"Beginn","hist.cell_short":"Im Zeitraum sind nur {n} Tage – die Tabelle vergleicht deshalb Anfang und Ende (Median: {d}).","hist.cell_one":"Im Zeitraum ist nur ein Tag – es gibt noch nichts zu vergleichen.","ml.lbl":"Rückstand","ml.even":"gleichauf","ml.learn":"lernt {n}/{min}","ml.wait":"wartet","ml.old":"zu alt","ml.unk":"unbekannt","ml.tip":"Experimentell – Sensor „Rückstand je Modul“ der Begleit-Integration.","ml.tip_val":"Rückstand gegen den Median der Module seines Turms: {v} (≈ {p} % der Zellkapazität, Spanne ±{sp} Ah; + = weniger geladen, − = mehr).","ml.tip_meas":"Gemessen am {d} beim Laden an der Stufe um 3,34 V ({a} A), die Zellspannung um Strom × gelernten Widerstand je Zelle berichtigt.","ml.tip_calc":"Zuletzt gemessen am {d} ({mw}), seither mit den Ausgleichsminuten weitergerechnet – darum wächst die Spanne mit jedem Tag.","ml.tip_learn":"Lernt noch den Widerstand je Zelle aus Stromsprüngen: {n} von {min}. Danach misst es beim nächsten Laden durch etwa 60 % mit höchstens {a} A.","ml.tip_wait":"Widerstand je Zelle gelernt ({n} Sprünge). Wartet auf ein Laden durch etwa 60 % mit höchstens {a} A.","ml.tip_old":"Die letzte Messung ({d}) ist über 6 Wochen alt – keine Zahl bis zur nächsten Messung beim Laden durch etwa 60 % mit höchstens {a} A.","ml.tip_unk":"Nach einer Lücke von über 2 Stunden in den Daten ist der Stand unbekannt – bis zur nächsten Messung.","ml.why_strom":"Die letzte Ladung durch die Stufe hatte mehr als {a} A – da ist die Messung nicht geprüft.","ml.why_zellen":"Bei der letzten Ladung haben zu wenige Zellen die Stufe sauber gekreuzt.","ml.none":"noch offen","ml.run":"rechnet …","ml.err":"Fehler","ml.nodata":"keine Daten","ml.tip_first":"Noch kein Lauf: Der erste startet etwa 3 Minuten nach dem Einschalten des Sensors oder einem Neustart von Home Assistant und liest bis zu 10 Tage aus dem Recorder.","ml.tip_run":"Rechnet gerade. Der erste Lauf liest bis zu 10 Tage aus dem Recorder und kann ein paar Minuten dauern.","ml.tip_err":"Der letzte Lauf ({d}) ist fehlgeschlagen: {f}. Nächster Versuch in einer Stunde, mehr im Protokoll von Home Assistant.","ml.tip_nomod":"Im Recorder gibt es keine Modul-Sensoren von byd_hvs (sensor.byd_tower_…_module_…) – deaktiviert oder vom Recorder ausgeschlossen? Letzter Lauf: {d}.","ml.tip_nocell":"Turm {t} ausgelassen: Mindestens ein Modul hatte in der letzten Stunde keine Zellwerte im Recorder. Nächster Versuch in einer Stunde (letzter Lauf: {d}).","ml.tip_none":"Letzter Lauf {d}: für dieses Modul noch kein Ergebnis. Nächster Lauf in einer Stunde.","dk.ml":"Rückstand (exp.)","dk.ml_meas":"gemessen {d}","dk.ml_calc":"gerechnet seit {d}","ed.module_lag":"Rückstand je Modul (experimentell)","ed.module_lag_h":"Nur mit dem Sensor „Rückstand je Modul (experimentell)“ der Begleit-Integration ab 1.3.0 – der ist ab Werk deaktiviert; erst nach dem Aktivieren lernt er (stündlich, aus dem Recorder).","pk.btn":"Paket","pk.title":"Paket","pk.tip":"Alle Karten und Integrationen des Pakets mit Version – für die Fehlersuche","pk.dot":"Etwas passt nicht – Einzelheiten im Fenster","pk.wait_all":"Wird geprüft …","pk.wait":"wird geprüft …","pk.sum_ok":"Alles passt: keine alte oder doppelt geladene Karte, Integrationen eingerichtet.","pk.sum_warn":{"one":"1 Punkt passt nicht – Einzelheiten unten in Orange.","other":"{n} Punkte passen nicht – Einzelheiten unten in Orange."},"pk.sec_cards":"Karten","pk.sec_ints":"Integrationen","pk.sec_env":"Umgebung","pk.h_card":"Karte · Inhalt","pk.h_browser":"Browser","pk.h_server":"Server","pk.h_status":"Status","pk.h_int":"Integration · Inhalt","pk.h_ver":"Version","pk.need_self":"diese Karte","pk.need_btn":"Knopf „{b}“","pk.need_req":"nötig","pk.need_log":"für BMS-Log und Verlauf","pk.v_unk":"unbekannt","pk.st_ok":"aktuell","pk.st_old":"alt – Seite neu laden","pk.st_diff":"anders als auf dem Server – Seite neu laden","pk.st_off":"nicht eingebunden","pk.st_miss":"fehlt – der Knopf braucht sie","pk.st_dup":"mehrfach geladen ({v}), die erste läuft – Ressourcen prüfen: das Paket nur einmal eintragen","pk.st_unk":"läuft, meldet keine Version (vor Paket 1.55.0)","pk.st_run":"läuft","pk.bp_na":"nur mit der Akku-Steuerung prüfbar","pk.bp_admin":"nur als Admin prüfbar","pk.bp_err":"Liste nicht abrufbar","pk.bp_none":"keine in Home Assistant","pk.bp_ok":"{n} in Home Assistant, alle aktuell","pk.bp_old":"{n} in Home Assistant, {o} älter – Akku-Steuerung: „Blueprints aktualisieren“","pk.ist_ok":"eingerichtet","pk.ist_none":"nicht installiert","pk.ist_nosetup":"installiert, nicht eingerichtet","pk.ist_noent":"geladen, aber ohne Entitäten","pk.ist_upd":"{v} verfügbar","pk.i_byd":"liefert die Zelldaten","pk.i_log":"BMS-Log, Tagesarchiv, Abfrageintervall","pk.i_fbm":"2.0: BMS-Log, Tagesarchiv und Steuerung","pk.e_ha":"Home Assistant","pk.e_view":"Ansicht","pk.e_load":"Karten geladen über","pk.e_loader":"Lade-Datei ({p})","pk.e_both":{"one":"Lade-Datei ({p}) und 1 einzelne Ressource","other":"Lade-Datei ({p}) und {n} einzelne Ressourcen"},"pk.e_single":{"one":"1 einzelne Ressource ({p})","other":"{n} einzelne Ressourcen ({p})"},"pk.e_bat":"Akku","pk.e_admin":"Admin","pk.e_user":"kein Admin","pk.e_app":"Companion-App","pk.copy":"Für Fehlersuche kopieren","pk.copied":"Kopiert ✓","pk.copy_fail":"Kopieren nicht möglich","pk.reload":"Seite neu laden","pk.copy_note":"Ohne Seriennummer, Adressen, Namen und Entitäts-IDs – darf so ins Forum.","pk.n.akku-zellen":"Akku-Zellen","pk.n.akku-steuerung":"Akku-Steuerung","pk.n.akku-bilanz":"Akku-Bilanz","pk.n.pv-auswertung-neo":"PV-Auswertung Neo","pk.n.pv-statistik":"PV-Statistik","pk.n.mppt-heatmap":"MPPT-Heatmap","pk.n.sonnen-vorschau":"Sonnen-Vorschau","pk.n.reiter":"Reiter","pk.n.byd-akku-dashboard":"Dashboard „BYD Akku“","pk.n.daten-import":"Daten-Import","pk.n.blueprints":"Blueprints","pk.d.akku-zellen":"Zellen je Modul, Abweichung, Ausgleich, Verlauf & Bericht","pk.d.akku-steuerung":"Automatik, Laden aus Netz, Entladen, Funktionen und Einrichtung","pk.d.akku-bilanz":"Was der Akku bringt (€), Lebenslauf, passt er zur Anlage","pk.d.pv-auswertung-neo":"Neue Oberfläche: Energiefluss, Tage, Monate, Akku und Reiter","pk.d.pv-statistik":"Produktion, Verbrauch und Ersparnis: Tag, Monat, Jahr","pk.d.mppt-heatmap":"Stündlicher Ertrag je String","pk.d.sonnen-vorschau":"Solarertrag der nächsten Tage, beste Zeit für Geräte","pk.d.reiter":"Mehrere Karten mit Reitern zum Umschalten","pk.d.byd-akku-dashboard":"Akku, PV-Auswertung und Steuerung in einer Ansicht","pk.d.daten-import":"Alte Daten aus BYD-Logger und Solar.web übernehmen","pk.d.blueprints":"Vorlagen für die Automationen der Akku-Steuerung","ed.paket":"Knopf „Paket“"},
  "en":{"title":"Battery cells","title.towers":{"one":"{n} tower","other":"{n} towers"},"no_data":"no data","tower":"Tower {t}","src.battery":"battery","soc.val":"SOC {soc} %","msg.no_cells":"No cell data – is the byd_hvs integration set up with “Aggregate modules” (aggregate_modules)?","msg.expected":" Sensors such as {id} are expected.","msg.silent":"No cell data: the byd_hvs sensors exist but deliver nothing right now. Is the battery reachable? After a Home Assistant restart it takes a few minutes.","msg.no_byd":"No cell data: the byd_hvs integration is not set up. Install it, then add it under Settings → Devices & services.","msg.no_modules":"No cell data: byd_hvs is set up, but sensors such as {id} are missing or disabled. Switch on “Aggregate modules” (aggregate_modules) in the byd_hvs options.","msg.open_byd":"Open byd_hvs","msg.error":"Error while building the card.","kpi.soc":"SOC","kpi.power":"Power","kpi.voltage":"Voltage","kpi.spread":"Cell Δ","kpi.min":"lowest cell","kpi.max":"highest cell","kpi.temp":"Temperature","kpi.soh":"Health (SoH)","kpi.energy":"in / out (kWh)","kpi.eta":"Efficiency","kpi.since":"since {d}","kpi.tot_src":"Battery meters of the energy settings since {d}","kpi.tot_bmu":"Battery BMU: {c} / {o} kWh, {eta} % – measures too little at low load","kpi.total":"total","kpi.day_today":"today","kpi.day_yesterday":"yesterday","kpi.day_tip":"Top: in / out on {day} (Home Assistant statistics). Below: total.","kpi.tot_bmu_life":"Total: the BMU counters over the whole life of the battery – they read too low at small loads.","kpi.tot_bmu_only":"BMU counters over the battery's whole lifetime – not a daily value. The Energy dashboard shows daily values once the battery is added to the energy settings.","pw.idle":"idle","pw.charge":"charging {p}","pw.discharge":"discharging {p}","watch.label":"Watched:","watch.cell":"Cell {name}","trend.title_short":"Weakest cell trend (daily minimum)","trend.collecting":"Collecting from today – the history will appear here after a few days.","trend.title":"Weakest cell trend (daily minimum, mV vs. median)","trend.now":"now {v} mV","trend.point":"{date}: {v} mV – tap to play back this day","mod.name":"Module {m}","mod.name_tower":"Tower {t} · Module {m}","mod.tip":"Tap for details: {name}","mi.sum":{"one":"Module voltage = sum of {n} cell.","other":"Module voltage = sum of the {n} cells."},"mi.soc_src":" SOC {soc} from the BMS ({src}) – BYD does not provide a SOC per module.","mi.est":" Estimated ≈ {v} %: {why}.","mi.est_none":" Estimate: {why}.","mg.lbl":"Balancing","mg.per":"30 d","mg.exp":"exp.","mg.tip":"Experimental – sensor “Balancing caught up” of the companion integration. In 30 days this module caught up {v30} with its tower's median through balancing (7 days: {v7}, 90 days: {v90}; counted: {d} days, as of {bis}). Calculated from the balancing minutes in the daily archive × {ma} mA, not a measurement – it does not tell where the module stands. + = caught up, − = balanced more than the median.","est.rest_only":"only at rest (at least 10 min without charging/discharging)","est.rest_unknown":"rest state not detectable","est.flat":"between 10 and 95 % the resting voltage of LFP is too flat","est.calc":"{soc} % from the BMS {sign} {d} mV ÷ {k} mV/% (resting voltage, only meaningful near empty or full)","cell.tip":"{name} (cell {n}): {v} V · {dev} mV vs. median","cell.tip_tower":"{name} (tower {t}, cell {n}): {v} V · {dev} mV vs. median","cell.bal":" · being balanced","tw.bal":"{n} balancing","tw.no_bal":"no balancing","bal.show_as":"Show balancing as","bal.dots":"Dots","bal.bars":"Bars","bal.count":{"one":"{n} cell is being balanced","other":"{n} cells are being balanced"},"bal.none":"no balancing active","bal.unknown":"Balancing unknown (sensor off)","bal.unknown_tip":"In byd_hvs, the sensor “Tower 1 Balancing Status” is disabled by default – enable it under Devices & services","leg.normal":"normal","leg.lower":"≥ {mv} mV lower","leg.median":"— Median {v} V","age.none":"Updated –","age.s":"Updated {n} s ago","age.min":"Updated {n} min ago","age.replay":"Playback {t}","guide.warn":"{v} V warning limit","guide.brake":"{v} V charge brake start","scale.title":"Cell bar scale","scale.btn":"⇕ Scale: {label}","scale.auto":"Auto","scale.day":"Day","scale.day_range":"Day {lo}–{hi} V","scale.custom":"Custom","scale.lo":"Scale bottom","scale.hi":"Scale top","scale.hint_auto":"From just below the lowest to just above the highest cell: shows the smallest differences, but jumps with the values.","scale.hint_day":"Fixed to the lowest and highest cell of the day being played back – nothing jumps during playback.","scale.hint_day_wait":"Applies as soon as a day is played back above; until then same as Auto.","scale.hint_fixed":"Fixed: shows where the battery stands in absolute terms. Differences below about 10 mV can then only be seen from the colors.","poll.btn":"⏱ Polling","poll.btn_cur":"⏱ Polling every {s} s","poll.label":"Poll battery every","poll.min_tip":"The BYD integration allows no less than {min} s","poll.busy":"changing …","poll.cur":"currently every {s} s","poll.hint":"Shorter = more precise, but more load on the battery controller. If a logger runs alongside, short intervals make them clash more often; below {min} s is not possible. The byd_hvs settings stay unchanged.","dlg.prev":"previous module","dlg.next":"next module","dlg.close":"Close","dlg.cells":"Cells","dlg.hist24":"History 24 h","dlg.hist_day":"History {day}","dlg.last24":"Last 24 h","dlg.pick_time":"Choose time","dlg.now_btn":"Now","dlg.grid":"Cell overview","dlg.grid_hint":"tap = highlight in history","dlg.temps":"Temperatures","dlg.live":"now","dlg.at":"As of {time}","dlg.at_soc":"As of {time} · SOC {soc} %","dlg.no_cells":"No cell data for this module – the sensor {id} is currently not providing anything.","dlg.median":"Median {v} V","dlg.median_tower":"Tower median {v} V","dlg.sel_hint":"Tap a cell for details","dlg.sel_ext":" · 24 h: min {min} V ({tmin}), max {max} V ({tmax})","dlg.sensors":{"one":"{n} sensor","other":"{n} sensors"},"dk.avg":"Ø voltage","dk.vs_all":"vs. median of all cells","dk.vs_tower":"vs. tower median","dk.delta":"Δ in module","dk.bal":"Balancing","dk.bal_n":{"one":"{n} cell","other":"{n} cells"},"dk.bal_none":"none","dk.mod_v":"Module voltage","dk.soc":"SOC (BMS)","dk.soc_tip":"from the BMS ({src}) – BYD does not provide a SOC per module","dk.soc_est":"Estimated SOC","dk.mg":"Balancing 30 d (exp.)","dk.mg_sub":"7 d {v7} · 90 d {v90}","dcell.tip":"{name}: {v} V · {dev} mV vs. median","hist.loading":"Loading history …","hist.err":"History not available","hist.empty":"No history stored yet – HA collects the values with every poll.","line.watch":"watched","line.weakest":"weakest","line.selected":"selected","leg.all":"all cells","leg.med":"Median","leg.med_tower":"Tower median","leg.since":"since {time}","rp.play":"Play back a day","rp.pause":"Pause","rp.prev":"Previous day","rp.next":"Next day","rp.live":"Live","rp.slider":"Time of day","rp.hint":"Choose a day and play it back – cells, key figures and the detail view then show the selected time.","rp.today":"Today","rp.yesterday":"Yesterday","rp.today_tip":"today until now","rp.chip_tip":"Spread up to {sp} mV · lowest cell {lo} V","rp.cal":"Calendar: all days in the archive","rp.loading":"loading {day} …","rp.no_data":"There are no cell values for {day}.","rp.err_load":"Day could not be loaded","cal.prev":"Previous month","cal.next":"Next month","cal.tip":"Spread up to {sp} mV · lowest cell {lo} V · state of charge {a}–{b} %","cal.ok":"Spread < 200 mV","cal.ha":"HA history only","mm.title":"Min/max per cell","mm.off":"Off","mm.today":"Today","mm.24h":"24 h","mm.reset":"Since reset","mm.reset_btn":"Reset now","mm.hint":"Red up to the lowest value, yellow up to the current value, green up to the highest value in the period.","mm.lo":"Lowest","mm.cur":"now","mm.hi":"Highest","mm.p_today":"Min/max since midnight","mm.p_24h":"Min/max of the last 24 h","mm.p_reset":"Min/max since {when}","mm.p_replay":"Min/max of the replayed day","mm.loading":"Loading min/max…","cell.mm":" · lowest {lo} V · highest {hi} V","bms.btn":"BMS log","bms.title":"BMS event log","bms.loading":"loading …","bms.missing":"No event list yet ({url}). It is created once the companion integration has read the BMS log for the first time.","bms.count":"{n} events · as of {t}","bms.cal_last":"Last SOC fine calibration: {t} ({soc}) · {n} in 30 days","bms.fault_last":"Last fault: {t}","bms.no_fault":"No fault in the log","bms.clock_ahead":"Battery clock is {d} fast","bms.clock_behind":"Battery clock is {d} slow","bms.run":"Last read: {t}","bms.f.all":"All","bms.f.cal":"Calibration","bms.f.chg":"Charge/discharge","bms.f.bal":"Balancing","bms.f.err":"Faults","bms.f.sys":"System","bms.p.7":"7 days","bms.p.30":"30 days","bms.p.90":"90 days","bms.p.all":"All","bms.p_note":"Before the last {d} days the list only contains fine calibrations, faults, power on/off and firmware.","bms.more":"Show {n} more","bms.none":"No events in this selection.","bms.raw":"Raw data","bms.offset":"time corrected by {d} (battery clock)","bms.note":"Times in local time. Entries from the last few days are corrected for the battery clock offset, older ones are in battery clock time. Tap an entry to see the raw data. Fine calibration: the state of charge does not jump. “shown” is the BMS state of charge (whole number), “target” the value from the cell voltage. The BMS then moves the display there step by step. “remainder” at the end of a calibration was left open.","bms.soc":"SOC {v} %","bms.soc_cal":"shown {a} % · target {b} %","bms.soc_cal_rest":"shown {a} % · target {b} % (remainder)","bms.soc_jump":"SOC {a} → {b} %","bms.clock_set":"clock set to {t}","bms.warn":"Warning {n}: {w}","bms.fault":"Fault word {v}","bms.nr_u":"highest cell no. {a} · lowest no. {b}","bms.nr_t":"warmest sensor no. {a} · coldest no. {b}","bms.nr_mod":"{n} (module {m})","poll.off":"Off","poll.cur_off":"off – the byd_hvs interval applies","poll.no_logger":"The polling interval is set by the companion integration “BYD HVS/HVM Logger”. Without it, the interval from the byd_hvs options applies.","poll.open_opts":"Open byd_hvs options","info.btn":"Battery info","info.title":"Battery info","info.total":"Total","info.bms":"BMS {t}","info.serial":"Serial number","info.type":"Type","info.type_val":"{type} · {t} × {m} modules · {kwh} kWh","info.soc":"SOC","info.soh":"SOH","info.u_int":"Voltage (internal)","info.u_link":"Voltage (link)","info.current":"Current","info.power":"Charge/discharge power","info.uminmax":"Umin / Umax","info.uavdiff":"Uav / Udiff","info.temps":"Tmin / Tmax","info.t_bat":"Battery temperature","info.charged":"total charged","info.discharged":"total discharged","info.eta":"Efficiency","info.src_since":"energy settings, since {d}","info.src_energy":"energy settings","info.bmu_charged":"total charged (BMU)","info.bmu_discharged":"total discharged (BMU)","info.bmu_eta":"Efficiency (BMU)","info.bal":"Cells balancing","info.fw":"Firmware BMU / BMS","info.pt":"Parameter table (PT)","info.state":"Status","info.inverter":"Inverter","info.modules":"Modules","info.mod":"Module","info.col_u":"U","info.col_minmax":"Umin / Umax (V)","info.col_avdiff":"Uav / Udiff","info.col_t":"T","info.col_bal":"Bal.","info.col_soc":"SOC","info.copy":"Copy as text","info.copied":"copied ✓","info.soc_tip":"SOC per module is only an estimate – at rest and below 10 % or above 95 %; in between the LFP voltage is too flat.","info.no_logger":"Companion integration “BYD HVS/HVM Logger” not found: without it there is no BMS log button and no history. Install it, then add it under Settings → Devices & services. If it is not offered there, restart Home Assistant once.","info.no_logger_link":"Guide","info.no_bal":"The sensor {id} is missing or disabled (off by default in byd_hvs). Without it the card cannot show which cells are being balanced. Enable it among the byd_hvs entities, one per tower.","bms.read_off":"Reading off (companion integration)","bms.next":"Next read {t} (every {h} h)","bms.reading":"Reading since {t}","bms.next_soon":"shortly","bms.read_recent":"last triggered {m} min ago – under 2 h there is usually nothing new","bms.read_now":"Read now","bms.read_started":"Read started – new entries appear in a few minutes.","bms.read_failed":"Reading not possible","rpg.power":"Power (− = charging)","rpg.tip":"Tap or drag to pick a time","rpg.aria":"Daily chart of power, state of charge and balancing","info.retro":"Add a module …","rf.title":"Add or replace a module","rf.rule":"BYD: only add a new module when the battery is between 25 and 35 %. All modules of a tower must be within 5 % of each other; new modules ship at about 30 %. Otherwise temporary capacity loss and SOC jumps may occur. This also applies when replacing a module.","rf.src":"Source: BYD Battery-Box Premium HVS/HVM Service Guideline V1.5, sections 2.7 and 3.2.","rf.tower":"Tower","rf.target":"Target SOC","rf.target_hint":"Value from the table in your BYD manual (voltage of the new module → SOC), otherwise 30 %. Window: target ± 5 %.","rf.meas":"New module, measured (optional)","rf.meas_hint":"Voltage of the new module from a multimeter – for comparison only","rf.ready":"Ready to install – {tower} is at {soc} % (window {lo}–{hi} %)","rf.down":"Not ready yet: {tower} is at {soc} % – discharge to {ziel} %{kwh}","rf.up":"Not ready yet: {tower} is at {soc} % – charge to {ziel} %{kwh}","rf.kwh":" (≈ {kwh} kWh)","rf.nosoc":"SOC not readable","rf.c_soc":"SOC {tower}","rf.c_soc_val":"{soc} % · target {ziel} % ({lo}–{hi} %)","rf.c_state":"State","rf.st_rest":"at rest – voltages comparable","rf.st_short":"only briefly at rest – voltages comparable after 10 min","rf.st_flow":"{pw} – voltages comparable only after 10 min at rest","rf.unknown":"unknown","rf.c_full":"Last full charge","rf.full_now":"full right now","rf.full_today":"today, {time}","rf.full_ago":{"one":"{n} day ago ({date})","other":"{n} days ago ({date})"},"rf.full_none":"not in the last {n} days","rf.full_tip":"Charge to 100 % once beforehand – that is when the BMS SOC is most accurate.","rf.c_mods":"Modules compared","rf.c_mods_val":"{lo}–{hi} V per cell (spread {d} mV)","rf.new_row":"new (measured)","rf.col_u":"Voltage","rf.col_avg":"Avg per cell","rf.col_d":"vs tower avg","rf.meas_warn":"The measured voltage differs clearly from the existing modules – check the measurement and the SOC.","rf.meas_note":"Voltages are only a cross-check: between 10 and 95 % the rest voltage of LFP is very flat, and multimeters often have a tolerance of 0.5 % or more. The SOC is what counts. Voltages are only comparable at rest.","rf.steps_h":"How to","rf.s1":"A few days before, charge to 100 % once.","rf.s2":"Bring it to the target: with “Bring to target and hold” (Fronius GEN24), with the battery control (“Discharge” or “Charge from grid” with a target SOC) – or wait until the house load empties the battery.","rf.s3":"When this shows “Ready to install”: install according to the BYD manual, ideally by your installer. Afterwards adjust the number of modules in BYD Be Connect (BYD: after every change of the module count).","rf.s4":"Then check in this card whether the cells of the new module match the others, and charge the battery to 100 % once. “History & report” shows the course.","rf.ready_out":"Within the target window ({lo}–{hi} %), but outside 25–35 % – BYD states 25–35 %. Only install like this if your BYD manual gives this value. ({tower}: {soc} %)","rf.ctl_h":"Bring to target and hold (Fronius GEN24)","rf.ctl_info_down":"The house load discharges the battery to {ziel} % (≈ {kwh} kWh – a few hours depending on consumption), then the backup reserve holds it there. Charging (PV and grid) stays blocked until the chosen time.","rf.ctl_info_up":"Charges from the grid to {ziel} % (≈ {kwh} kWh, power of the battery control), then the backup reserve holds the level and charging stays blocked until the chosen time.","rf.ctl_info_ok":"Holds the battery at {ziel} %: backup reserve downwards, charge block upwards – until the chosen time.","rf.ctl_until":"Hold until","rf.ctl_start":"Start …","rf.ctl_confirm":"Start charge & hold with charge block – target {ziel} %, until {until}? The charge block is a Modbus setting: if Home Assistant fails, charging stays blocked. During a power outage the inverter only releases discharging. Not yet tested on a real system – do the test from the guide first.","rf.ctl_until_bad":"“Hold until” must be at least 5 minutes in the future.","rf.ctl_yes":"Yes, start","rf.ctl_no":"Cancel","rf.ctl_busy_btn":"Starting …","rf.ctl_run":"Running – target {ziel} %, holding until {until}.","rf.ctl_ph_charge":"Charging from the grid to {ziel} % – charging will be blocked afterwards.","rf.ctl_ph_block":"✓ Charging blocked (PV and grid), the backup reserve holds downwards.","rf.ctl_ph_leak":"Warning: the battery is charging despite the charge block – the block apparently does not work on this inverter.","rf.ctl_ph_wait":"Setting the charge block …","rf.ctl_stop":"Stop","rf.ctl_busy":"Charge & hold is already running without charge block (until {until}) – stop it in the battery control first.","rf.ctl_stale":"The charge block from the last run is still active – the “charge block” automation will release it shortly.","rf.ctl_admin":"Only administrators can start and stop.","rf.ctl_multi":"Control uses the SOC of the whole battery, not just the selected tower.","rf.ctl_err":"Not started: {e}","rf.ctl_not_set":"Target, “hold until” or charge block did not reach Home Assistant.","rf.ctl_ph_stuck":"The charge block has not taken effect for 3 minutes – is the “charge block” automation (fronius_akku_ladesperre) set up and enabled? Until then PV can charge the battery.","info.hist":"History & report …","hist.title":"History & report","hist.intro":"Distance of each module from the median of its tower at the lowest SOC of each day – that is where weak modules and cells show. A new or replaced module should catch up with the others after installation.","hist.kind_min":"lowest cell","hist.kind_avg":"module avg","hist.days":{"one":"{n} day","other":"{n} days"},"hist.all":"all","hist.no_logger":"The history needs the daily archive (companion integration “BYD HVS/HVM Logger” 0.4.0 or later – or archiv/akku_archiv.py).","hist.no_data":"No module figures in the archive yet. They are created from the next night (archive script version 1.1.0 or later); the script fills in older days bit by bit.","hist.no_range":"No values in this period.","hist.y_min":"lowest cell of the module vs tower median (mV)","hist.y_avg":"average of the module cells vs tower median (mV)","hist.tip":"{date}: {name} {v} mV (SOC {soc} %)","hist.count":{"one":"{n} day","other":"{n} days"},"hist.first":"start","hist.last":"latest","hist.change":"change","hist.rep_h":"Condition report","hist.rep_text":"For your installer or BYD: current values, modules, history per module, weakest cells, balancing, capacity, trend of the weakest cell and BMS log in one file. Open it in the browser and print it as PDF.","hist.rep_dl":"Download report (HTML)","rep.title":"Battery condition report","rep.created":"Created on {t}","rep.now":"Current values","rep.hist":"Modules at the lowest SOC of the day","rep.hist_min":"Lowest cell per module vs tower median (mV)","rep.hist_avg":"Average of the module cells vs tower median (mV)","rep.table":"Values of the last {n} days – lowest cell per module vs tower median (mV)","rep.day":"Day","rep.soc":"SOC","rep.trend_val":"On {da}: {a} mV, on {db}: {b} mV.","rep.bms":"BMS event log","rep.errors":"Errors (last {n} days)","rep.no_errors":"none","rep.footer":"Created with HA BYD HVS/HVM Logger (battery cells card {v}). Values from the BMS via the byd_hvs integration; module figures at the time of the lowest SOC of the day (daily archive).","rep.xh_hint":"Tip: move the mouse over a chart (on a phone, tap or slide your finger across) – a box shows all values of that day. Terms with a dotted underline, and the numbers in their rows and columns, explain themselves the same way.","rx.type":"Battery type per BMS, towers × modules per tower and the rated capacity from it (rating of the type × number of modules).","rx.soc":"State of charge (SOC) per BMS.","rx.soh":"State of health (SOH) per BMS: estimated share of the rated capacity that is still usable.","rx.uminmax":"Lowest and highest cell voltage; below, which cell it is (e.g. M2.7 = module 2, cell 7).","rx.uavdiff":"Average of all cell voltages / difference between the highest and the lowest cell.","rx.temps":"Lowest and highest temperature the BMS measures in the modules.","rx.e_in":"Energy into the battery per the battery meter in Home Assistant's energy settings, since the month shown.","rx.e_out":"Energy out of the battery per the battery meter in Home Assistant's energy settings, since the month shown.","rx.e_eta":"Discharged divided by charged, from the same meters.","rx.bmu_in":"Energy into the battery per the BMU counter over the whole life of the battery. Reads too low at small loads.","rx.bmu_out":"Energy out of the battery per the BMU counter over the whole life of the battery. Reads too low at small loads.","rx.bmu_eta":"Discharged divided by charged per the BMU counters, which read too low at small loads.","rx.bal":"Cells the BMS is balancing right now: it discharges cells that are higher than the rest through resistors so that all cells are level.","rx.fw":"BMU: control unit of the whole battery. BMS: control unit of each tower.","rx.col_u":"Module voltage: sum of its cell voltages.","rx.col_minmax":"Lowest and highest cell voltage in the module.","rx.col_avdiff":"Average of the module's cell voltages / difference between the highest and the lowest cell.","rx.col_t":"Lowest to highest temperature in the module.","rx.h_day":"All values in the row are from the moment of the lowest SOC of that day.","rx.h_soc":"Lowest SOC of the day.","rx.h_mod":"Module {m}: lowest cell of the module vs the median of all cells in the tower, in mV. Yellow from {w} mV below, red from {a} mV.","rx.h_lo":"Lowest cell {v} mV below the tower median, at the lowest SOC of the day ({soc}).","rx.h_hi":"Lowest cell {v} mV above the tower median, at the lowest SOC of the day ({soc}).","rx.h_eq":"Lowest cell exactly at the tower median, at the lowest SOC of the day ({soc}).","rx.h_ok":"Unremarkable: yellow only from {w} mV below the median.","rx.c_cell":"Cell (e.g. M2.7 = module 2, cell 7), weakest first.","rx.c_first":"Median at the start of the period (number of days in the column heading): distance of the cell from the tower median.","rx.c_last":"Median at the end of the period (number of days in the column heading): distance of the cell from the tower median.","rx.c_change":"Latest minus start. Yellow from a drop of 20 mV, red from 50 mV: the cell is falling behind the tower.","rx.b_avg":"How many minutes each cell of the module was balanced per day on average, over all days of the period.","rx.b_days":"Share of days on which the BMS balanced anything in this module.","rx.b_cells":"On days with balancing: how many cells of the module took part on average.","rx.k_date":"Day on which the measurement ended.","rx.k_dir":"Charged from empty to full or discharged from full to empty.","rx.k_kwh":"Measured energy between empty and full; energy in the opposite direction is already subtracted.","rx.k_pct":"Measured energy divided by the rated capacity.","rx.k_h":"How long the measurement from empty to full or from full to empty took.","rx.k_soc":"State of charge per BMS when empty or full was detected. Far from 1 % or 100 % means the display was off.","rx.k_other":"Energy in the opposite direction during the measurement – already subtracted in kWh.","rx.cap_min":"For each module the lowest cell minus the median of all cells in the tower. The median is the middle value – a single weak cell hardly pulls it.","rx.cap_avg":"Average of all cells in the module minus the tower median. If a whole module is lower, it shows here; a single weak cell rather under “{k}”.","rx.cap_bal":"Balancing: the BMS discharges cells that are higher than the rest through resistors so that all cells are level.","rx.cap_cap":"Empty: the lowest cell reaches ≈ 2.85 V, the BMS sets 1 %. Full: the highest cell reaches ≈ 3.65 V, the BMS sets 100 %.","rx.cap_jump":"By how many percentage points the BMS shifts its state of charge when it detects empty (red) or full (green) – e.g. from 13 to 1 %. The larger, the further off the display was before.","rx.trend":"Daily minimum of the weakest cell vs the median, from Home Assistant's long-term statistics. Dashed: warning threshold (yellow) and alarm threshold (red).","rep.tip_warn":"Yellow: {v} mV or more below the tower median (warning threshold)","rep.tip_bad":"Red: {v} mV or more below the tower median (alarm threshold)","hist.v_mod":"Modules","hist.v_bal":"Balancing","hist.v_cap":"Capacity","hist.bal_intro":"When balancing, the BMS discharges individual cells through resistors so that all cells are level – these are the cells that are higher than the rest. Shown for each module is how many minutes per day its cells were balanced on average (rolling over 7 days). A module that is hardly balanced while the others are balanced a lot is lower than the rest.","hist.cap_intro":"This measures the energy that really went into or came out of the battery between empty and full. Empty: the lowest cell reaches ≈ 2.85 V – the BMS sets the state of charge to 1 %. Full: the highest cell reaches ≈ 3.65 V – the BMS sets it to 100 %. So the lowest and the highest cell decide what is usable. For comparison: the nominal capacity and, dashed, the energy that came out per 100 % of the SOC display when discharging (between 30 and 95 %) – if the display is right, it is close to the usable capacity. If the BMS is off, its state of charge jumps at the ends (lower chart).","hist.mk_fw":"FW","hist.mk_fw_l":"firmware update","hist.mk_sn":"SN","hist.mk_sn_l":"serial number changed (module replaced?)","hist.mk_err":"!","hist.mk_err_l":"fault reported by the BMS","hist.mk_fail":"failed","hist.mk_own":"brown: your own mark","hist.mk_ends_u":"ticks at the bottom: empty according to the BMS","hist.mk_ends_o":"ticks at the top: full according to the BMS","hist.mk_u":"empty according to the BMS ({a} → {b} %)","hist.mk_o":"full according to the BMS ({a} → {b} %)","hist.bal_y":"Balancing per cell (minutes per day, rolling over 7 days)","hist.bal_tip":"{date}: {name} {v} min per cell (that day {d} min)","hist.bal_avg":"Ø minutes per cell and day","hist.bal_days":"Days with balancing","hist.bal_cells":"Cells balanced (Ø)","hist.bal_low":"Module {m} is balanced much less often than the others – its cells are lower than those of the other modules.","hist.ix_none":"No values yet – the daily archive script from version 1.2.0 calculates them for all days (up to 25 s per run).","hist.cap_l":"charged empty → full","hist.cap_v":"discharged full → empty","hist.cap_scale":"per 100 % of SOC display (discharge 30–95 %)","hist.cap_scale_tip":"{date}: {v} kWh per 100 % of the SOC display (discharge between 30 and 95 %, mean over 30 days)","hist.cap_tip":"{date}: {dir} {v} kWh ({p} % of the nominal capacity)","hist.cap_nom":"nominal capacity {v} kWh","hist.cap_last":"Last {dir}: {v} kWh on {date} – {p} % of the nominal capacity ({n} kWh).","hist.cap_scale_last":"When discharging between 30 and 95 %, recently ≈ {v} kWh came out per 100 % of the SOC display.","hist.cap_thru":"Discharged in this period: {v} kWh ≈ {c} full cycles.","hist.cap_src_wr":"Energy from the inverter's battery counters ({n} of {m} days) – according to the BMS it would be {p} % less.","hist.cap_src_bms":"Energy according to the BMS (byd_hvs). The BMS can report too little current at low load (measured on an HVS 12.8) – the inverter's battery counters are more accurate (companion integration 0.5.0 or later).","hist.cap_none":"No measurement in this period yet: it needs the battery empty once (lowest cell ≤ 2.865 V below 30 % or SOC ≤ 2 % – where the BMS sets 1 %) and then full (highest cell ≥ 3.64 V or SOC ≥ 99.5 %) – or the other way round – with complete archive days in between and hardly any energy in the opposite direction.","hist.cap_how":"How a measurement comes about: run the battery fully empty once – ideally with a small, steady current (≈ 0.2 C{kw}) until the BMS jumps to 1 % – and then charge it to full without interruption, or the other way round. If the inverter stops earlier at its minimum state of charge or at the backup reserve, there is no empty point – if you lower them for this, set them back afterwards.","hist.cap_y":"Energy between empty and full (kWh)","hist.jump_y":"Jump of the state of charge at the ends according to the BMS (percentage points)","hist.jump_u":"bottom (empty)","hist.jump_o":"top (full)","hist.jump_tip":"{date}: {kind} {a} → {b} % ({v} points)","hist.jump_last":"Last empty on {date}: the BMS still showed {a} % and set it to {b} % ({v} points; mean of the last five {m}).","hist.jump_none":"No jumps and no fine calibrations – they come from the BMS log (bmslog package part or companion integration 0.3.0 or later).","hist.col_date":"Date","hist.col_dir":"Measurement","hist.col_pct":"of nominal","hist.col_h":"Duration","hist.col_soc":"SOC per BMS","hist.col_other":"Opposite direction (kWh)","rep.bal":"Balancing – last 365 days","rep.cap":"Capacity","rep.marks":"Marks","hist.cap_soh":"Health according to the BMS (SoH): {v} % – that would be ≈ {k} kWh.","hist.v_cell":"Cells","hist.cell_intro":"Distance of each cell of the selected module from its tower's median at the lowest SOC of the day. By default only days on which the SOC fell to 10 % – only those are comparable, because the lower the SOC, the larger the distances. In colour the four weakest cells; the table compares the median of the first and the last 7 days.","hist.cell_y":"Cell vs tower median at the lowest SOC (mV)","hist.cell_cmp":"days down to 10 %","hist.cell_all":"all days","hist.cell_rest":"other cells","hist.cell_tip":"{date}: {name} {v} mV (SOC {soc} %)","hist.cell_first":"start (median of 7 days)","hist.cell_last":"latest (median of 7 days)","hist.cell_none_cmp":"There are no days in this period on which the SOC fell to 10 % – all days are shown.","hist.col_cell":"Cell","hist.cd_none":"No values per cell yet – the daily archive script from version 1.3.0 calculates them for all days (up to 25 s per run).","rep.cells":"Weakest cells – {name} (days with the SOC down to 10 %)","hist.zn_tip":{"one":"forced recharge from the grid","other":"{n} forced recharges from the grid"},"hist.zn_leg":{"one":"red dot: {n} forced recharge in this period (the inverter recharges from the grid below its reserve; from hourly values)","other":"red dots: {n} forced recharges in this period (the inverter recharges from the grid below its reserve; from hourly values)"},"rpg.forced":"forced recharge","rpg.forced_tip":"recharge up to the reserve {a}–{b} · ~{wh} Wh","bms.v.list":"List","bms.v.months":"Months","bms.m.months":{"one":"{n} month","other":"{n} months"},"bms.m.month":"Month","bms.m.cal":"Fine calibration","bms.m.rough":"Rough calibration","bms.m.ju":"Jump at the bottom (count · avg. points)","bms.m.jo":"Jump at the top (count · avg. points)","bms.m.bal":"Balancing avg. min per cell and day","bms.m.err":"Faults","bms.m.fw":"Firmware (days)","bms.m.on":"Power on","bms.m.none":"No events in the BMS log yet.","bms.m.note":"Per month from the whole BMS log: fine calibrations, state-of-charge jumps at the ends, faults, firmware updates and power-ons. Balancing comes from the daily archive (average over all modules) because the BMS log only has balancing events for the last {d} days.","pop.bilanz":"Balance","pop.bilanz_t":"Battery balance","pop.steuerung":"Control","pop.steuerung_t":"Battery control","card.name":"Battery cells (BYD HVS/HVM)","card.desc":"All cells of a BYD battery (1–3 towers) per module with deviation, balancing and 24-h history","tw.link":"Link {v} V","tw.link_tip":"Voltage at the link (tower output to the inverter)","tw.cut":"disconnected","tw.cut_tip":"This tower's link has almost no voltage while another tower has: the tower is disconnected from the bus (e.g. full or a cell too high) and is not charging or discharging right now.","rpg.tsoc":"Tower {t}","ed.title":"Title","ed.title_h":"empty = battery type and size","ed.watch":"Watched cells","ed.watch_h":"number = cell in tower 1, otherwise M1.15, T2.M1.15 or T2.47","ed.trend":"Trend of the weakest cell","ed.entity":"Sensor","ed.days":"Days","ed.warn_mv":"Yellow from (below median)","ed.alarm_mv":"Red from (below median)","ed.scale":"Scale","ed.minmax":"Min/max per cell","ed.balancing_style":"Show balancing as","ed.start_h":"Scale, min/max and balancing are start values – switchable per device at the bottom of the card","ed.soc_estimate":"Estimate module SOC","ed.balance_gain":"Balancing per module (experimental)","ed.balance_gain_h":"Only with the sensor “Balancing caught up (experimental)” of the companion integration 1.2.0 or later – it is disabled by default and has to be enabled in HA.","ed.replay":"Replay bar","ed.info":"Battery info","ed.more":"More settings","ed.language":"Language","ed.lang_auto":"as Home Assistant","ed.totals":"Counters for “in / out”","ed.totals_h":"Energy settings: whole long-term statistics; BMU: the battery's counters","ed.tot_energy":"Energy settings","ed.tot_bmu":"Battery BMU","ed.power_positive":"Power positive when","ed.pw_discharge":"discharging (as byd_hvs)","ed.pw_charge":"charging","ed.history_days":"Days in HA history","ed.history_h":"how long the recorder keeps data (default 10)","ed.prefix":"Start of the entity IDs","ed.prefix_h":"default byd","ed.yaml":"“{key}” can only be set in the code editor","hist.fine_leg":"fine calibration (shown − target)","hist.fine_tip":"{date}: fine calibration – shown {a} %, target {b} % ({v} points)","hist.fine_rest":"catching up ended at {a} % (target {b} %)","hist.fine_low":"empty after all within 24 h: {a} → {b} %","hist.fine_last":"Last fine calibration on {date}: shown {a} % · target {b} % ({v} points; mean of the last five {m}).","hist.fine_note":"Fine calibration: at low current the BMS re-estimates the state of charge (target) and slowly moves the display towards it. Plus means, as for “bottom”: it showed more than was in the battery. A hint, not a measurement of the capacity – the target is not always right; sometimes “empty” still follows within a day.","hist.jump_y2":"Jump at the ends and deviation at fine calibration according to the BMS (percentage points)","kpi.eta_bad_sub":"check statistics","kpi.eta_young_sub":"not enough data yet","kpi.eta_bad_tip":"More out than in: {o} kWh discharged but only {c} kWh charged (since {d}) – the battery cannot deliver that much, even if it was full at the start. Usually a piece of the long-term statistics is missing or a meter was replaced. Check under Settings → Tools → Statistics (older versions: Developer tools → Statistics).","kpi.eta_young_tip":"{o} kWh discharged and {c} kWh charged (since {d}): the battery was charged when the statistics started. The efficiency only means something after more charging.","kpi.tot_meter":"Meter reading of the sensors: {c} / {o} kWh, {eta} %","kpi.eta_months":"Months in which more came out than went in – more than a full battery can give: {list}.","kpi.eta_months_ok":"The long-term statistics are wrong there, so the efficiency is uncertain – without these months an estimated {eta}. Check under Settings → Tools → Statistics (older versions: Developer tools → Statistics).","ver.pkg":"Package {v}","ver.stale":"Package {neu} is installed, but this browser still runs {alt} from its cache. The new version has now been fetched: reload the page. If “Battery info” still shows {alt} afterwards: Ctrl+F5 (Mac: Cmd+Shift+R, Safari: Option+Cmd+R), otherwise clear the browser cache; in the companion app “Reset frontend cache”.","bms.p.14":"14 days","hist.cell_first_n":"start (median of {d})","hist.cell_last_n":"latest (median of {d})","hist.cell_first_none":"start","hist.cell_short":"Only {n} days in this period – so the table compares start and end (median: {d}).","hist.cell_one":"Only one day in this period – nothing to compare yet.","ml.lbl":"Lag","ml.even":"on par","ml.learn":"learning {n}/{min}","ml.wait":"waiting","ml.old":"too old","ml.unk":"unknown","ml.tip":"Experimental – sensor “Module lag” of the companion integration.","ml.tip_val":"Lag behind the median of the modules in its tower: {v} (≈ {p} % of cell capacity, range ±{sp} Ah; + = less charged, − = more).","ml.tip_meas":"Measured on {d} while charging through the step at about 3.34 V ({a} A), with the cell voltage corrected by current × the learned resistance per cell.","ml.tip_calc":"Last measured on {d} ({mw}), since then carried forward with the balancing minutes – so the range grows every day.","ml.tip_learn":"Still learning the resistance per cell from current steps: {n} of {min}. After that it measures on the next charge through about 60 % at no more than {a} A.","ml.tip_wait":"Resistance per cell learned ({n} steps). Waiting for a charge through about 60 % at no more than {a} A.","ml.tip_old":"The last measurement ({d}) is more than 6 weeks old – no number until the next measurement on a charge through about 60 % at no more than {a} A.","ml.tip_unk":"After a gap of more than 2 hours in the data the state is unknown – until the next measurement.","ml.why_strom":"The last charge through the step was above {a} A – the measurement is not tested there.","ml.why_zellen":"On the last charge too few cells crossed the step cleanly.","ml.none":"pending","ml.run":"computing …","ml.err":"error","ml.nodata":"no data","ml.tip_first":"No run yet: the first one starts about 3 minutes after the sensor is enabled or Home Assistant restarts and reads up to 10 days from the recorder.","ml.tip_run":"Computing right now. The first run reads up to 10 days from the recorder and can take a few minutes.","ml.tip_err":"The last run ({d}) failed: {f}. Next try in an hour, more in the Home Assistant log.","ml.tip_nomod":"The recorder holds no byd_hvs module sensors (sensor.byd_tower_…_module_…) – disabled or excluded from the recorder? Last run: {d}.","ml.tip_nocell":"Tower {t} skipped: at least one module had no cell values in the recorder during the last hour. Next try in an hour (last run: {d}).","ml.tip_none":"Last run {d}: no result for this module yet. Next run in an hour.","dk.ml":"Lag (exp.)","dk.ml_meas":"measured {d}","dk.ml_calc":"calculated since {d}","ed.module_lag":"Lag per module (experimental)","ed.module_lag_h":"Only with the sensor “Module lag (experimental)” of the companion integration 1.3.0 or later – it is disabled by default; it only starts learning once enabled (hourly, from the recorder).","pk.btn":"Package","pk.title":"Package","pk.tip":"All cards and integrations of the package with their versions – for troubleshooting","pk.dot":"Something doesn't match – details in the window","pk.wait_all":"Checking …","pk.wait":"checking …","pk.sum_ok":"All good: no outdated or duplicate card, integrations set up.","pk.sum_warn":{"one":"1 item doesn't match – details below in orange.","other":"{n} items don't match – details below in orange."},"pk.sec_cards":"Cards","pk.sec_ints":"Integrations","pk.sec_env":"Environment","pk.h_card":"Card · content","pk.h_browser":"Browser","pk.h_server":"Server","pk.h_status":"Status","pk.h_int":"Integration · content","pk.h_ver":"Version","pk.need_self":"this card","pk.need_btn":"button “{b}”","pk.need_req":"required","pk.need_log":"for BMS log and history","pk.v_unk":"unknown","pk.st_ok":"up to date","pk.st_old":"outdated – reload the page","pk.st_diff":"differs from the server – reload the page","pk.st_off":"not added","pk.st_miss":"missing – the button needs it","pk.st_dup":"loaded more than once ({v}), the first one runs – check the resources: add the package only once","pk.st_unk":"running, reports no version (before package 1.55.0)","pk.st_run":"running","pk.bp_na":"can only be checked with the battery control","pk.bp_admin":"can only be checked as admin","pk.bp_err":"list not available","pk.bp_none":"none in Home Assistant","pk.bp_ok":"{n} in Home Assistant, all up to date","pk.bp_old":"{n} in Home Assistant, {o} outdated – battery control: “Update blueprints”","pk.ist_ok":"set up","pk.ist_none":"not installed","pk.ist_nosetup":"installed, not set up","pk.ist_noent":"loaded, but without entities","pk.ist_upd":"{v} available","pk.i_byd":"provides the cell data","pk.i_log":"BMS log, daily archive, polling interval","pk.i_fbm":"2.0: BMS log, daily archive and control","pk.e_ha":"Home Assistant","pk.e_view":"View","pk.e_load":"Cards loaded via","pk.e_loader":"loader file ({p})","pk.e_both":{"one":"loader file ({p}) and 1 single resource","other":"loader file ({p}) and {n} single resources"},"pk.e_single":{"one":"1 single resource ({p})","other":"{n} single resources ({p})"},"pk.e_bat":"Battery","pk.e_admin":"admin","pk.e_user":"not admin","pk.e_app":"Companion app","pk.copy":"Copy for troubleshooting","pk.copied":"Copied ✓","pk.copy_fail":"Copying not possible","pk.reload":"Reload page","pk.copy_note":"No serial number, addresses, names or entity IDs – fine to post in a forum as is.","pk.n.akku-zellen":"Battery cells","pk.n.akku-steuerung":"Battery control","pk.n.akku-bilanz":"Battery balance","pk.n.pv-auswertung-neo":"PV analysis Neo","pk.n.pv-statistik":"PV statistics","pk.n.mppt-heatmap":"MPPT heatmap","pk.n.sonnen-vorschau":"Solar outlook","pk.n.reiter":"Tabs","pk.n.byd-akku-dashboard":"Dashboard “BYD battery”","pk.n.daten-import":"Data import","pk.n.blueprints":"Blueprints","pk.d.akku-zellen":"Cells per module, deviation, balancing, history & report","pk.d.akku-steuerung":"Automatic, charge from grid, discharge, functions and setup","pk.d.akku-bilanz":"What the battery earns (€), its history, does it suit the system","pk.d.pv-auswertung-neo":"New look: energy flow, days, months, battery and tabs","pk.d.pv-statistik":"Production, consumption and savings: day, month, year","pk.d.mppt-heatmap":"Hourly yield per string","pk.d.sonnen-vorschau":"Solar yield of the next days, best time for appliances","pk.d.reiter":"Several cards with tabs to switch","pk.d.byd-akku-dashboard":"Battery, PV analysis and control in one view","pk.d.daten-import":"Import old data from BYD-Logger and Solar.web","pk.d.blueprints":"Templates for the automations of the battery control","ed.paket":"“Package” button"},
  "it":{"title":"Celle batteria","title.towers":{"one":"{n} torre","other":"{n} torri"},"no_data":"nessun dato","tower":"Torre {t}","src.battery":"batteria","soc.val":"SOC {soc} %","msg.no_cells":"Nessun dato delle celle – l'integrazione byd_hvs è configurata con «Aggrega moduli» (aggregate_modules)?","msg.expected":" Sono previsti sensori come {id}.","msg.silent":"Nessun dato delle celle: i sensori di byd_hvs ci sono, ma al momento non forniscono nulla. La batteria è raggiungibile? Dopo un riavvio di Home Assistant servono alcuni minuti.","msg.no_byd":"Nessun dato delle celle: l'integrazione byd_hvs non è configurata. Installala, poi aggiungila in Impostazioni → Dispositivi e servizi.","msg.no_modules":"Nessun dato delle celle: byd_hvs è configurata, ma sensori come {id} mancano o sono disattivati. Attiva «Aggrega moduli» (aggregate_modules) nelle opzioni di byd_hvs.","msg.open_byd":"Apri byd_hvs","msg.error":"Errore durante la creazione della scheda.","kpi.soc":"SOC","kpi.power":"Potenza","kpi.voltage":"Tensione","kpi.spread":"Δ celle","kpi.min":"cella minima","kpi.max":"cella massima","kpi.temp":"Temperatura","kpi.soh":"Salute (SoH)","kpi.energy":"entra / esce (kWh)","kpi.eta":"Efficienza","kpi.since":"dal {d}","kpi.tot_src":"Contatori batteria delle impostazioni energia dal {d}","kpi.tot_bmu":"BMU della batteria: {c} / {o} kWh, {eta} % – misura troppo poco a basso carico","kpi.total":"totale","kpi.day_today":"oggi","kpi.day_yesterday":"ieri","kpi.day_tip":"Sopra: entra / esce il {day} (statistiche di Home Assistant). Sotto: totale.","kpi.tot_bmu_life":"Totale: contatori del BMU per tutta la vita della batteria – misurano troppo poco a basso carico.","kpi.tot_bmu_only":"Contatori della BMU sull'intera vita della batteria – non è un valore giornaliero. La dashboard Energia mostra i valori giornalieri non appena la batteria è inserita nelle impostazioni energia.","pw.idle":"a riposo","pw.charge":"in carica {p}","pw.discharge":"in scarica {p}","watch.label":"Osservate:","watch.cell":"Cella {name}","trend.title_short":"Andamento cella più debole (minimo giornaliero)","trend.collecting":"Raccolta dati da oggi – dopo qualche giorno qui comparirà l'andamento.","trend.title":"Andamento cella più debole (minimo giornaliero, mV dalla mediana)","trend.now":"ora {v} mV","trend.point":"{date}: {v} mV – tocca per riprodurre il giorno","mod.name":"Modulo {m}","mod.name_tower":"Torre {t} · Modulo {m}","mod.tip":"Tocca per i dettagli: {name}","mi.sum":{"one":"Tensione del modulo = somma di {n} cella.","other":"Tensione del modulo = somma delle {n} celle."},"mi.soc_src":" SOC {soc} dal BMS ({src}) – BYD non fornisce un SOC per singolo modulo.","mi.est":" Stimato ≈ {v} %: {why}.","mi.est_none":" Stima: {why}.","mg.lbl":"Bilanciamento","mg.per":"30 g","mg.exp":"sper.","mg.tip":"Sperimentale – sensore «Balancing caught up» dell'integrazione di supporto. In 30 giorni questo modulo ha recuperato {v30} rispetto alla mediana della sua torre grazie al bilanciamento (7 giorni: {v7}, 90 giorni: {v90}; contati: {d} giorni, aggiornato al {bis}). Calcolato dai minuti di bilanciamento nell'archivio giornaliero × {ma} mA, non è una misura – non dice a che punto si trova il modulo. + = recuperato, − = bilanciato più della mediana.","est.rest_only":"solo a riposo (almeno 10 min senza carica/scarica)","est.rest_unknown":"riposo non rilevabile","est.flat":"tra il 10 e il 95 % la tensione a riposo delle celle LFP è troppo piatta","est.calc":"{soc} % dal BMS {sign} {d} mV ÷ {k} mV/% (tensione a riposo, significativa solo agli estremi)","cell.tip":"{name} (cella {n}): {v} V · {dev} mV dalla mediana","cell.tip_tower":"{name} (torre {t}, cella {n}): {v} V · {dev} mV dalla mediana","cell.bal":" · in bilanciamento","tw.bal":"{n} in bilanciamento","tw.no_bal":"nessun bilanciamento","bal.show_as":"Mostra bilanciamento come","bal.dots":"Punti","bal.bars":"Barre","bal.count":{"one":"{n} cella in bilanciamento","other":"{n} celle in bilanciamento"},"bal.none":"nessun bilanciamento attivo","bal.unknown":"Bilanciamento sconosciuto (sensore disattivato)","bal.unknown_tip":"In byd_hvs il sensore «Tower 1 Balancing Status» è disattivato per impostazione predefinita – attivalo in Dispositivi e servizi","leg.normal":"normale","leg.lower":"≥ {mv} mV sotto","leg.median":"— Mediana {v} V","age.none":"Aggiornato –","age.s":"Aggiornato {n} s fa","age.min":"Aggiornato {n} min fa","age.replay":"Riproduzione {t}","guide.warn":"{v} V soglia di avviso","guide.brake":"{v} V avvio freno di carica","scale.title":"Scala delle barre delle celle","scale.btn":"⇕ Scala: {label}","scale.auto":"Auto","scale.day":"Giorno","scale.day_range":"Giorno {lo}–{hi} V","scale.custom":"Manuale","scale.lo":"Limite inferiore scala","scale.hi":"Limite superiore scala","scale.hint_auto":"Da poco sotto la cella più bassa a poco sopra la più alta: mostra anche le differenze più piccole, ma salta con i valori.","scale.hint_day":"Fissa sulla cella più bassa e più alta del giorno riprodotto – durante la riproduzione non salta nulla.","scale.hint_day_wait":"Vale non appena sopra viene riprodotto un giorno; fino ad allora come Auto.","scale.hint_fixed":"Fissa: mostra dove si trova la batteria in assoluto. Le differenze sotto circa 10 mV si riconoscono allora solo dai colori.","poll.btn":"⏱ Polling","poll.btn_cur":"⏱ Polling ogni {s} s","poll.label":"Interroga la batteria ogni","poll.min_tip":"L'integrazione BYD consente non meno di {min} s","poll.busy":"modifica in corso …","poll.cur":"attualmente ogni {s} s","poll.hint":"Più breve = più preciso, ma più carico sul controller della batteria. Se in parallelo gira un logger, con intervalli brevi si disturbano più spesso; sotto {min} s non è possibile. Le impostazioni di byd_hvs restano invariate.","dlg.prev":"modulo precedente","dlg.next":"modulo successivo","dlg.close":"Chiudi","dlg.cells":"Celle","dlg.hist24":"Cronologia 24 h","dlg.hist_day":"Cronologia {day}","dlg.last24":"Ultime 24 h","dlg.pick_time":"Scegli l'istante","dlg.now_btn":"Ora","dlg.grid":"Panoramica celle","dlg.grid_hint":"tocca = evidenzia nella cronologia","dlg.temps":"Temperature","dlg.live":"ora","dlg.at":"Alle {time}","dlg.at_soc":"Alle {time} · SOC {soc} %","dlg.no_cells":"Nessun dato delle celle per questo modulo – il sensore {id} al momento non fornisce nulla.","dlg.median":"Mediana {v} V","dlg.median_tower":"Mediana torre {v} V","dlg.sel_hint":"Tocca una cella per i dettagli","dlg.sel_ext":" · 24 h: min {min} V ({tmin}), max {max} V ({tmax})","dlg.sensors":{"one":"{n} sensore","other":"{n} sensori"},"dk.avg":"Ø tensione","dk.vs_all":"dalla mediana globale","dk.vs_tower":"dalla mediana torre","dk.delta":"Δ nel modulo","dk.bal":"Bilanciamento","dk.bal_n":{"one":"{n} cella","other":"{n} celle"},"dk.bal_none":"nessuno","dk.mod_v":"Tensione modulo","dk.soc":"SOC (BMS)","dk.soc_tip":"dal BMS ({src}) – BYD non fornisce un SOC per singolo modulo","dk.soc_est":"SOC stimato","dk.mg":"Bilanciamento 30 g (sper.)","dk.mg_sub":"7 g {v7} · 90 g {v90}","dcell.tip":"{name}: {v} V · {dev} mV dalla mediana","hist.loading":"Caricamento cronologia …","hist.err":"Cronologia non disponibile","hist.empty":"Nessuna cronologia ancora salvata – HA raccoglie i valori a ogni interrogazione.","line.watch":"osservata","line.weakest":"più debole","line.selected":"selezionata","leg.all":"tutte le celle","leg.med":"Mediana","leg.med_tower":"Mediana torre","leg.since":"dalle {time}","rp.play":"Riproduci giorno","rp.pause":"Pausa","rp.prev":"Giorno precedente","rp.next":"Giorno successivo","rp.live":"Live","rp.slider":"Istante del giorno","rp.hint":"Scegli un giorno e riproducilo – celle, indicatori e vista dettagliata mostrano allora l'istante scelto.","rp.today":"Oggi","rp.yesterday":"Ieri","rp.today_tip":"oggi fino ad ora","rp.chip_tip":"Scarto fino a {sp} mV · cella più bassa {lo} V","rp.cal":"Calendario: tutti i giorni nell'archivio","rp.loading":"caricamento {day} …","rp.no_data":"Per {day} non ci sono valori delle celle.","rp.err_load":"Giorno non caricabile","cal.prev":"Mese precedente","cal.next":"Mese successivo","cal.tip":"Scarto fino a {sp} mV · cella più bassa {lo} V · stato di carica {a}–{b} %","cal.ok":"Scarto < 200 mV","cal.ha":"solo cronologia HA","mm.title":"Min/max per cella","mm.off":"Off","mm.today":"Oggi","mm.24h":"24 h","mm.reset":"Dal reset","mm.reset_btn":"Azzera ora","mm.hint":"Rosso fino al valore minimo, giallo fino al valore attuale, verde fino al valore massimo nel periodo.","mm.lo":"Minimo","mm.cur":"ora","mm.hi":"Massimo","mm.p_today":"Min/max da mezzanotte","mm.p_24h":"Min/max delle ultime 24 h","mm.p_reset":"Min/max dal {when}","mm.p_replay":"Min/max del giorno riprodotto","mm.loading":"Caricamento min/max…","cell.mm":" · minimo {lo} V · massimo {hi} V","bms.btn":"Log BMS","bms.title":"Registro eventi BMS","bms.loading":"caricamento …","bms.missing":"Ancora nessun elenco eventi ({url}). Viene creato non appena l'integrazione complementare ha letto il log BMS per la prima volta.","bms.count":"{n} eventi · aggiornato {t}","bms.cal_last":"Ultima calibrazione fine del SOC: {t} ({soc}) · {n} in 30 giorni","bms.fault_last":"Ultimo errore: {t}","bms.no_fault":"Nessun errore nel registro","bms.clock_ahead":"L'orologio della batteria è avanti di {d}","bms.clock_behind":"L'orologio della batteria è indietro di {d}","bms.run":"Ultima lettura: {t}","bms.f.all":"Tutti","bms.f.cal":"Calibrazione","bms.f.chg":"Carica/scarica","bms.f.bal":"Bilanciamento","bms.f.err":"Errori","bms.f.sys":"Sistema","bms.p.7":"7 giorni","bms.p.30":"30 giorni","bms.p.90":"90 giorni","bms.p.all":"Tutto","bms.p_note":"Prima degli ultimi {d} giorni l'elenco contiene solo calibrazioni fini, errori, accensioni/spegnimenti e firmware.","bms.more":"Mostra altri {n}","bms.none":"Nessun evento in questa selezione.","bms.raw":"Dati grezzi","bms.offset":"ora corretta di {d} (orologio batteria)","bms.note":"Orari in ora locale. Le voci degli ultimi giorni sono corrette per lo scarto dell'orologio della batteria, quelle più vecchie sono nell'ora della batteria. Tocca una voce per i dati grezzi. Calibrazione fine: lo stato di carica non salta. «mostrato» è lo stato di carica del BMS (numero intero), «obiettivo» il valore secondo la tensione delle celle. Poi il BMS adegua l'indicazione passo dopo passo. Il «resto» alla fine di una calibrazione è rimasto aperto.","bms.soc":"SOC {v} %","bms.soc_cal":"mostrato {a} % · obiettivo {b} %","bms.soc_cal_rest":"mostrato {a} % · obiettivo {b} % (resto)","bms.soc_jump":"SOC {a} → {b} %","bms.clock_set":"orologio impostato su {t}","bms.warn":"Avviso {n}: {w}","bms.fault":"Parola di errore {v}","bms.nr_u":"cella più alta n. {a} · più bassa n. {b}","bms.nr_t":"sensore più caldo n. {a} · più freddo n. {b}","bms.nr_mod":"{n} (modulo {m})","poll.off":"Off","poll.cur_off":"off – vale l'intervallo di byd_hvs","poll.no_logger":"L'intervallo di interrogazione è impostato dall'integrazione complementare «BYD HVS/HVM Logger». Senza di essa vale l'intervallo delle opzioni di byd_hvs.","poll.open_opts":"Apri le opzioni di byd_hvs","info.btn":"Info batteria","info.title":"Info batteria","info.total":"Totale","info.bms":"BMS {t}","info.serial":"Numero di serie","info.type":"Tipo","info.type_val":"{type} · {t} × {m} moduli · {kwh} kWh","info.soc":"SOC","info.soh":"SOH","info.u_int":"Tensione (interna)","info.u_link":"Tensione (link)","info.current":"Corrente","info.power":"Potenza di carica/scarica","info.uminmax":"Umin / Umax","info.uavdiff":"Umed / Udiff","info.temps":"Tmin / Tmax","info.t_bat":"Temperatura batteria","info.charged":"totale caricato","info.discharged":"totale scaricato","info.eta":"Rendimento","info.src_since":"impostazioni energia, dal {d}","info.src_energy":"impostazioni energia","info.bmu_charged":"totale caricato (BMU)","info.bmu_discharged":"totale scaricato (BMU)","info.bmu_eta":"Rendimento (BMU)","info.bal":"Celle in bilanciamento","info.fw":"Firmware BMU / BMS","info.pt":"Tabella parametri (PT)","info.state":"Stato","info.inverter":"Inverter","info.modules":"Moduli","info.mod":"Modulo","info.col_u":"U","info.col_minmax":"Umin / Umax (V)","info.col_avdiff":"Umed / Udiff","info.col_t":"T","info.col_bal":"Bil.","info.col_soc":"SOC","info.copy":"Copia come testo","info.copied":"copiato ✓","info.soc_tip":"Il SOC per modulo è solo una stima – a riposo e sotto il 10 % o sopra il 95 %; in mezzo la tensione LFP è troppo piatta.","info.no_logger":"Integrazione complementare «BYD HVS/HVM Logger» non trovata: senza di essa mancano il pulsante Log BMS e l'andamento. Installala, poi aggiungila in Impostazioni → Dispositivi e servizi. Se lì non compare, riavvia Home Assistant una volta.","info.no_logger_link":"Guida","info.no_bal":"Il sensore {id} manca o è disattivato (in byd_hvs è disattivato per impostazione predefinita). Senza di esso la scheda non mostra quali celle sono in bilanciamento. Attivalo tra le entità di byd_hvs, uno per torre.","bms.read_off":"Lettura disattivata (integrazione complementare)","bms.next":"Prossima lettura {t} (ogni {h} h)","bms.reading":"Lettura in corso dalle {t}","bms.next_soon":"a breve","bms.read_recent":"avviata {m} min fa – sotto le 2 h di solito non c'è nulla di nuovo","bms.read_now":"Leggi ora","bms.read_started":"Lettura avviata – le nuove voci compaiono tra qualche minuto.","bms.read_failed":"Lettura non possibile","rpg.power":"Potenza (− = carica)","rpg.tip":"Tocca o trascina per scegliere l'ora","rpg.aria":"Andamento giornaliero di potenza, stato di carica e bilanciamento","info.retro":"Aggiungere un modulo …","rf.title":"Aggiungere o sostituire un modulo","rf.rule":"BYD: inserire un nuovo modulo solo quando la batteria è tra il 25 e il 35 %. Tutti i moduli di una torre devono differire al massimo del 5 %; i moduli nuovi arrivano a circa il 30 %. Altrimenti possono verificarsi perdita temporanea di capacità e salti del SOC. Vale anche per la sostituzione di un modulo.","rf.src":"Fonte: BYD Battery-Box Premium HVS/HVM Service Guideline V1.5, sezioni 2.7 e 3.2.","rf.tower":"Torre","rf.target":"SOC obiettivo","rf.target_hint":"Valore dalla tabella del tuo manuale BYD (tensione del nuovo modulo → SOC), altrimenti 30 %. Finestra: obiettivo ± 5 %.","rf.meas":"Nuovo modulo, misurato (facoltativo)","rf.meas_hint":"Tensione del nuovo modulo misurata con il multimetro – solo per confronto","rf.ready":"Pronto per l'installazione – {tower} è al {soc} % (finestra {lo}–{hi} %)","rf.down":"Non ancora pronto: {tower} è al {soc} % – scaricare al {ziel} %{kwh}","rf.up":"Non ancora pronto: {tower} è al {soc} % – caricare al {ziel} %{kwh}","rf.kwh":" (≈ {kwh} kWh)","rf.nosoc":"SOC non leggibile","rf.c_soc":"SOC {tower}","rf.c_soc_val":"{soc} % · obiettivo {ziel} % ({lo}–{hi} %)","rf.c_state":"Stato","rf.st_rest":"a riposo – tensioni confrontabili","rf.st_short":"a riposo solo da poco – tensioni confrontabili dopo 10 min","rf.st_flow":"{pw} – tensioni confrontabili solo dopo 10 min di riposo","rf.unknown":"sconosciuto","rf.c_full":"Ultima carica completa","rf.full_now":"carica proprio ora","rf.full_today":"oggi, {time}","rf.full_ago":{"one":"{n} giorno fa ({date})","other":"{n} giorni fa ({date})"},"rf.full_none":"non negli ultimi {n} giorni","rf.full_tip":"Prima caricare una volta al 100 % – così il SOC del BMS è più preciso.","rf.c_mods":"Confronto moduli","rf.c_mods_val":"{lo}–{hi} V per cella (scarto {d} mV)","rf.new_row":"nuovo (misurato)","rf.col_u":"Tensione","rf.col_avg":"Ø per cella","rf.col_d":"rispetto a Ø torre","rf.meas_warn":"La tensione misurata si discosta nettamente dai moduli esistenti – controllare misura e SOC.","rf.meas_note":"Le tensioni servono solo come verifica: tra il 10 e il 95 % la tensione a riposo delle LFP è molto piatta e i multimetri hanno spesso una tolleranza dello 0,5 % o più. Conta il SOC. Le tensioni sono confrontabili solo a riposo.","rf.steps_h":"Come fare","rf.s1":"Qualche giorno prima caricare una volta al 100 %.","rf.s2":"Portare all'obiettivo: con «Portare all'obiettivo e mantenere» (Fronius GEN24), con il controllo batteria («Scarica» o «Carica da rete» con SOC obiettivo) – oppure attendere che i consumi di casa scarichino la batteria.","rf.s3":"Quando qui appare «Pronto per l'installazione»: installare secondo il manuale BYD, meglio tramite l'installatore. Poi adeguare il numero di moduli in BYD Be Connect (secondo BYD dopo ogni modifica del numero di moduli).","rf.s4":"Poi verificare in questa scheda se le celle del nuovo modulo corrispondono alle altre e caricare la batteria una volta al 100 %. L'andamento è in «Andamento e rapporto».","rf.ready_out":"Nella finestra obiettivo ({lo}–{hi} %), ma fuori da 25–35 % – BYD indica 25–35 %. Installare così solo se il tuo manuale BYD indica questo valore. ({tower}: {soc} %)","rf.ctl_h":"Portare all'obiettivo e mantenere (Fronius GEN24)","rf.ctl_info_down":"I consumi di casa scaricano la batteria fino al {ziel} % (≈ {kwh} kWh – alcune ore secondo i consumi), poi la riserva di emergenza la mantiene lì. La carica (FV e rete) resta bloccata fino all'ora scelta.","rf.ctl_info_up":"Carica dalla rete fino al {ziel} % (≈ {kwh} kWh, potenza del controllo batteria), poi la riserva di emergenza mantiene il livello e la carica resta bloccata fino all'ora scelta.","rf.ctl_info_ok":"Mantiene la batteria al {ziel} %: riserva di emergenza verso il basso, blocco di carica verso l'alto – fino all'ora scelta.","rf.ctl_until":"Mantieni fino a","rf.ctl_start":"Avvia …","rf.ctl_confirm":"Avviare carica e mantenimento con blocco di carica – obiettivo {ziel} %, fino a {until}? Il blocco di carica è un'impostazione Modbus: se Home Assistant si guasta, la carica resta bloccata. In caso di blackout l'inverter sblocca solo la scarica. Non ancora testato su un impianto reale – prima eseguire il test della guida.","rf.ctl_until_bad":"«Mantieni fino a» deve essere almeno 5 minuti nel futuro.","rf.ctl_yes":"Sì, avvia","rf.ctl_no":"Annulla","rf.ctl_busy_btn":"Avvio …","rf.ctl_run":"In corso – obiettivo {ziel} %, mantiene fino a {until}.","rf.ctl_ph_charge":"Sta caricando dalla rete fino al {ziel} % – poi la carica verrà bloccata.","rf.ctl_ph_block":"✓ Carica bloccata (FV e rete), verso il basso mantiene la riserva di emergenza.","rf.ctl_ph_leak":"Attenzione: la batteria si carica nonostante il blocco – a quanto pare il blocco non funziona con questo inverter.","rf.ctl_ph_wait":"Impostazione del blocco di carica …","rf.ctl_stop":"Termina","rf.ctl_busy":"Carica e mantenimento è già attivo senza blocco di carica (fino a {until}) – prima terminarlo nel controllo batteria.","rf.ctl_stale":"Il blocco di carica dell'ultima esecuzione è ancora attivo – l'automazione «blocco di carica» lo rilascia a breve.","rf.ctl_admin":"Solo gli amministratori possono avviare e terminare.","rf.ctl_multi":"Il controllo usa il SOC dell'intera batteria, non solo della torre scelta.","rf.ctl_err":"Non avviato: {e}","rf.ctl_not_set":"Obiettivo, «mantieni fino a» o blocco di carica non sono arrivati in Home Assistant.","rf.ctl_ph_stuck":"Il blocco di carica non è attivo da 3 minuti – l'automazione «blocco di carica» (fronius_akku_ladesperre) è configurata e attiva? Fino ad allora il FV può caricare la batteria.","info.hist":"Andamento e rapporto …","hist.title":"Andamento e rapporto","hist.intro":"Distanza di ogni modulo dalla mediana della sua torre al SOC più basso di ogni giorno – lì si vedono moduli e celle deboli. Un modulo nuovo o sostituito dovrebbe allinearsi agli altri dopo l'installazione.","hist.kind_min":"cella più bassa","hist.kind_avg":"Ø modulo","hist.days":{"one":"{n} giorno","other":"{n} giorni"},"hist.all":"tutti","hist.no_logger":"L'andamento richiede l'archivio giornaliero (integrazione complementare «BYD HVS/HVM Logger» dalla 0.4.0 – oppure archiv/akku_archiv.py).","hist.no_data":"Ancora nessun valore per modulo nell'archivio. Nascono dalla prossima notte (script archivio dalla versione 1.1.0); i giorni più vecchi vengono calcolati poco alla volta.","hist.no_range":"Nessun valore in questo periodo.","hist.y_min":"cella più bassa del modulo rispetto alla mediana della torre (mV)","hist.y_avg":"Ø delle celle del modulo rispetto alla mediana della torre (mV)","hist.tip":"{date}: {name} {v} mV (SOC {soc} %)","hist.count":{"one":"{n} giorno","other":"{n} giorni"},"hist.first":"inizio","hist.last":"ultimo","hist.change":"variazione","hist.rep_h":"Rapporto sullo stato","hist.rep_text":"Per l'installatore o BYD: valori attuali, moduli, andamento per modulo, celle più deboli, bilanciamento, capacità, tendenza della cella più debole e log del BMS in un unico file. Aprilo nel browser e stampalo come PDF.","hist.rep_dl":"Scarica rapporto (HTML)","rep.title":"Rapporto sullo stato della batteria","rep.created":"Creato il {t}","rep.now":"Valori attuali","rep.hist":"Moduli al SOC più basso del giorno","rep.hist_min":"Cella più bassa per modulo rispetto alla mediana della torre (mV)","rep.hist_avg":"Ø delle celle del modulo rispetto alla mediana della torre (mV)","rep.table":"Valori degli ultimi {n} giorni – cella più bassa per modulo rispetto alla mediana (mV)","rep.day":"Giorno","rep.soc":"SOC","rep.trend_val":"Il {da}: {a} mV, il {db}: {b} mV.","rep.bms":"Log eventi BMS","rep.errors":"Errori (ultimi {n} giorni)","rep.no_errors":"nessuno","rep.footer":"Creato con HA BYD HVS/HVM Logger (scheda celle batteria {v}). Valori del BMS tramite l'integrazione byd_hvs; valori per modulo al momento del SOC più basso del giorno (archivio giornaliero).","rep.xh_hint":"Suggerimento: passa il mouse su un grafico (sul telefono tocca o fai scorrere il dito) – un riquadro mostra tutti i valori di quel giorno. I termini sottolineati a puntini e i numeri nelle loro righe e colonne si spiegano allo stesso modo.","rx.type":"Tipo di batteria secondo il BMS, torri × moduli per torre e la capacità nominale che ne risulta (valore nominale del tipo × numero di moduli).","rx.soc":"Stato di carica (SOC) secondo il BMS.","rx.soh":"Stato di salute (SOH) secondo il BMS: quota stimata della capacità nominale ancora utilizzabile.","rx.uminmax":"Tensione di cella più bassa e più alta; sotto, di quale cella si tratta (es. M2.7 = modulo 2, cella 7).","rx.uavdiff":"Media di tutte le tensioni di cella / differenza tra la cella più alta e la più bassa.","rx.temps":"Temperatura più bassa e più alta che il BMS misura nei moduli.","rx.e_in":"Energia entrata nella batteria secondo il contatore della batteria nelle impostazioni energia di Home Assistant, dal mese indicato.","rx.e_out":"Energia uscita dalla batteria secondo il contatore della batteria nelle impostazioni energia di Home Assistant, dal mese indicato.","rx.e_eta":"Scaricato diviso caricato, dagli stessi contatori.","rx.bmu_in":"Energia entrata nella batteria secondo il contatore del BMU per tutta la vita della batteria. A basso carico misura troppo poco.","rx.bmu_out":"Energia uscita dalla batteria secondo il contatore del BMU per tutta la vita della batteria. A basso carico misura troppo poco.","rx.bmu_eta":"Scaricato diviso caricato secondo i contatori del BMU, che a basso carico misurano troppo poco.","rx.bal":"Celle che il BMS sta bilanciando ora: scarica tramite resistenze le celle più alte delle altre, in modo che tutte siano allo stesso livello.","rx.fw":"BMU: controllo dell'intera batteria. BMS: controllo di ogni torre.","rx.col_u":"Tensione del modulo: somma delle sue tensioni di cella.","rx.col_minmax":"Tensione di cella più bassa e più alta nel modulo.","rx.col_avdiff":"Media delle tensioni di cella del modulo / differenza tra la cella più alta e la più bassa.","rx.col_t":"Dalla temperatura più bassa alla più alta nel modulo.","rx.h_day":"Tutti i valori della riga si riferiscono al momento con lo stato di carica più basso di quel giorno.","rx.h_soc":"Stato di carica più basso del giorno.","rx.h_mod":"Modulo {m}: cella più bassa del modulo rispetto alla mediana di tutte le celle della torre, in mV. Giallo da {w} mV sotto, rosso da {a} mV.","rx.h_lo":"Cella più bassa {v} mV sotto la mediana della torre, allo stato di carica più basso del giorno ({soc}).","rx.h_hi":"Cella più bassa {v} mV sopra la mediana della torre, allo stato di carica più basso del giorno ({soc}).","rx.h_eq":"Cella più bassa esattamente sulla mediana della torre, allo stato di carica più basso del giorno ({soc}).","rx.h_ok":"Nella norma: giallo solo da {w} mV sotto la mediana.","rx.c_cell":"Cella (es. M2.7 = modulo 2, cella 7), prima le più deboli.","rx.c_first":"Mediana all'inizio del periodo (numero di giorni nell'intestazione): distanza della cella dalla mediana della torre.","rx.c_last":"Mediana alla fine del periodo (numero di giorni nell'intestazione): distanza della cella dalla mediana della torre.","rx.c_change":"Ultimo valore meno inizio. Giallo da un calo di 20 mV, rosso da 50 mV: la cella resta indietro rispetto alla torre.","rx.b_avg":"Quanti minuti al giorno ogni cella del modulo è stata bilanciata in media, su tutti i giorni del periodo.","rx.b_days":"Quota dei giorni in cui il BMS ha bilanciato qualcosa in questo modulo.","rx.b_cells":"Nei giorni con bilanciamento: quante celle del modulo vi hanno partecipato in media.","rx.k_date":"Giorno in cui la misura è terminata.","rx.k_dir":"Caricata da vuota a piena o prelevata da piena a vuota.","rx.k_kwh":"Energia misurata tra vuota e piena; l'energia nella direzione opposta è già sottratta.","rx.k_pct":"Energia misurata divisa per la capacità nominale.","rx.k_h":"Quanto è durata la misura da vuota a piena o da piena a vuota.","rx.k_soc":"Stato di carica secondo il BMS quando è stata rilevata vuota o piena. Se è lontano dall'1 % o dal 100 %, l'indicazione era sbagliata.","rx.k_other":"Energia nella direzione opposta durante la misura – già sottratta nei kWh.","rx.cap_min":"Per ogni modulo la cella più bassa meno la mediana di tutte le celle della torre. La mediana è il valore centrale – una singola cella debole la sposta appena.","rx.cap_avg":"Media di tutte le celle del modulo meno la mediana della torre. Se un intero modulo è più basso, si vede qui; una singola cella debole piuttosto in «{k}».","rx.cap_bal":"Bilanciamento: il BMS scarica tramite resistenze le celle più alte delle altre, in modo che tutte siano allo stesso livello.","rx.cap_cap":"Vuota: la cella più bassa raggiunge ≈ 2,85 V, il BMS imposta l'1 %. Piena: la cella più alta raggiunge ≈ 3,65 V, il BMS imposta il 100 %.","rx.cap_jump":"Di quanti punti percentuali il BMS sposta il suo stato di carica quando rileva vuota (rosso) o piena (verde) – ad es. da 13 a 1 %. Più è grande, più l'indicazione era sbagliata prima.","rx.trend":"Minimo giornaliero della cella più debole rispetto alla mediana, dalle statistiche a lungo termine di Home Assistant. Tratteggiate: soglia di avviso (giallo) e soglia di allarme (rosso).","rep.tip_warn":"Giallo: {v} mV o più sotto la mediana della torre (soglia di avviso)","rep.tip_bad":"Rosso: {v} mV o più sotto la mediana della torre (soglia di allarme)","hist.v_mod":"Moduli","hist.v_bal":"Bilanciamento","hist.v_cap":"Capacità","hist.bal_intro":"Durante il bilanciamento il BMS scarica singole celle tramite resistenze, in modo che tutte siano allo stesso livello – sono le celle più alte delle altre. Per ogni modulo è indicato quanti minuti al giorno le sue celle sono state bilanciate in media (media mobile su 7 giorni). Un modulo bilanciato appena, mentre gli altri lo sono molto, è più basso degli altri.","hist.cap_intro":"Si misura l'energia che è davvero entrata nella batteria o uscita da essa tra vuota e piena. Vuota: la cella più bassa raggiunge ≈ 2,85 V – il BMS imposta lo stato di carica all'1 %. Piena: la cella più alta raggiunge ≈ 3,65 V – il BMS lo imposta al 100 %. Sono quindi la cella più bassa e quella più alta a decidere ciò che è utilizzabile. Per confronto la capacità nominale e, tratteggiata, l'energia uscita in scarica per ogni 100 % dell'indicazione SOC (tra 30 e 95 %) – se l'indicazione è giusta, è vicina alla capacità utilizzabile. Se il BMS sbaglia, il suo stato di carica salta agli estremi (grafico in basso).","hist.mk_fw":"FW","hist.mk_fw_l":"aggiornamento firmware","hist.mk_sn":"SN","hist.mk_sn_l":"numero di serie cambiato (modulo sostituito?)","hist.mk_err":"!","hist.mk_err_l":"guasto segnalato dal BMS","hist.mk_fail":"non riuscito","hist.mk_own":"marrone: contrassegno proprio","hist.mk_ends_u":"trattini in basso: vuota secondo il BMS","hist.mk_ends_o":"trattini in alto: piena secondo il BMS","hist.mk_u":"vuota secondo il BMS ({a} → {b} %)","hist.mk_o":"piena secondo il BMS ({a} → {b} %)","hist.bal_y":"Bilanciamento per cella (minuti al giorno, media mobile su 7 giorni)","hist.bal_tip":"{date}: {name} {v} min per cella (quel giorno {d} min)","hist.bal_avg":"Ø minuti per cella e giorno","hist.bal_days":"Giorni con bilanciamento","hist.bal_cells":"Celle bilanciate (Ø)","hist.bal_low":"Il modulo {m} viene bilanciato molto meno spesso degli altri – le sue celle sono più basse di quelle degli altri moduli.","hist.ix_none":"Ancora nessun valore – lo script dell'archivio giornaliero dalla versione 1.2.0 li calcola per tutti i giorni (fino a 25 s per esecuzione).","hist.cap_l":"caricata vuota → piena","hist.cap_v":"prelevata piena → vuota","hist.cap_scale":"per 100 % dell'indicazione SOC (scarica 30–95 %)","hist.cap_scale_tip":"{date}: {v} kWh per 100 % dell'indicazione SOC (scarica tra 30 e 95 %, media su 30 giorni)","hist.cap_tip":"{date}: {dir} {v} kWh ({p} % della capacità nominale)","hist.cap_nom":"capacità nominale {v} kWh","hist.cap_last":"Ultima volta {dir}: {v} kWh il {date} – {p} % della capacità nominale ({n} kWh).","hist.cap_scale_last":"In scarica tra 30 e 95 % sono usciti di recente ≈ {v} kWh per 100 % dell'indicazione SOC.","hist.cap_thru":"Prelevati nel periodo: {v} kWh ≈ {c} cicli completi.","hist.cap_src_wr":"Energia dai contatori della batteria dell'inverter ({n} di {m} giorni) – secondo il BMS sarebbe il {p} % in meno.","hist.cap_src_bms":"Energia secondo il BMS (byd_hvs). Con carico basso il BMS può misurare troppa poca corrente (misurato su una HVS 12,8) – più precisi sono i contatori della batteria dell'inverter (integrazione complementare dalla 0.5.0).","hist.cap_none":"Ancora nessuna misura nel periodo: serve che la batteria sia una volta vuota (cella minima ≤ 2,865 V sotto il 30 % o SOC ≤ 2 % – lì il BMS imposta 1 %) e poi piena (cella massima ≥ 3,64 V o SOC ≥ 99,5 %) – o viceversa – con giorni d'archivio completi in mezzo e quasi nessuna energia nella direzione opposta.","hist.cap_how":"Come nasce una misura: scaricare del tutto la batteria una volta – meglio con una corrente piccola e costante (≈ 0,2 C{kw}) finché il BMS salta all'1 % – e poi caricarla fino a piena senza interruzioni, o viceversa. Se l'inverter si ferma prima al suo stato di carica minimo o alla riserva di emergenza, non c'è un punto «vuota» – chi li abbassa per questo, li ripristini dopo.","hist.cap_y":"Energia tra vuota e piena (kWh)","hist.jump_y":"Salto dello stato di carica agli estremi secondo il BMS (punti percentuali)","hist.jump_u":"in basso (vuota)","hist.jump_o":"in alto (piena)","hist.jump_tip":"{date}: {kind} {a} → {b} % ({v} punti)","hist.jump_last":"Ultima volta vuota il {date}: il BMS mostrava ancora {a} % e ha impostato {b} % ({v} punti; Ø degli ultimi cinque {m}).","hist.jump_none":"Nessun salto e nessuna calibrazione fine – provengono dal log del BMS (parte bmslog del pacchetto o integrazione di accompagnamento dalla 0.3.0).","hist.col_date":"Data","hist.col_dir":"Misura","hist.col_pct":"della nominale","hist.col_h":"Durata","hist.col_soc":"SOC secondo il BMS","hist.col_other":"Direzione opposta (kWh)","rep.bal":"Bilanciamento – ultimi 365 giorni","rep.cap":"Capacità","rep.marks":"Contrassegni","hist.cap_soh":"Stato di salute secondo il BMS (SoH): {v} % – sarebbero ≈ {k} kWh.","hist.v_cell":"Celle","hist.cell_intro":"Distanza di ogni cella del modulo scelto dalla mediana della sua torre allo stato di carica più basso del giorno. Di default solo i giorni in cui lo stato di carica è sceso fino al 10 % – solo questi sono confrontabili, perché più è basso lo stato di carica, più sono grandi le distanze. A colori le quattro celle più deboli; la tabella confronta la mediana dei primi e degli ultimi 7 giorni.","hist.cell_y":"Cella rispetto alla mediana della torre allo stato di carica più basso (mV)","hist.cell_cmp":"giorni fino al 10 %","hist.cell_all":"tutti i giorni","hist.cell_rest":"altre celle","hist.cell_tip":"{date}: {name} {v} mV (stato di carica {soc} %)","hist.cell_first":"inizio (mediana 7 giorni)","hist.cell_last":"ultimo (mediana 7 giorni)","hist.cell_none_cmp":"Nel periodo non ci sono giorni in cui lo stato di carica sia sceso fino al 10 % – vengono mostrati tutti i giorni.","hist.col_cell":"Cella","hist.cd_none":"Ancora nessun valore per cella – lo script dell'archivio giornaliero dalla versione 1.3.0 li calcola per tutti i giorni (fino a 25 s per esecuzione).","rep.cells":"Celle più deboli – {name} (giorni con stato di carica fino al 10 %)","hist.zn_tip":{"one":"ricarica forzata dalla rete","other":"{n} ricariche forzate dalla rete"},"hist.zn_leg":{"one":"punto rosso: {n} ricarica forzata nel periodo (l'inverter ricarica dalla rete sotto la riserva; da valori orari)","other":"punti rossi: {n} ricariche forzate nel periodo (l'inverter ricarica dalla rete sotto la riserva; da valori orari)"},"rpg.forced":"ricarica forzata","rpg.forced_tip":"ricarica fino alla riserva {a}–{b} · ~{wh} Wh","bms.v.list":"Elenco","bms.v.months":"Mesi","bms.m.months":{"one":"{n} mese","other":"{n} mesi"},"bms.m.month":"Mese","bms.m.cal":"Calibrazione fine","bms.m.rough":"Calibrazione grossolana","bms.m.ju":"Salto in basso (numero · media punti)","bms.m.jo":"Salto in alto (numero · media punti)","bms.m.bal":"Bilanciamento media min per cella e giorno","bms.m.err":"Errori","bms.m.fw":"Firmware (giorni)","bms.m.on":"Accensioni","bms.m.none":"Ancora nessun evento nel log BMS.","bms.m.note":"Per mese da tutto il log BMS: calibrazioni fini, salti dello stato di carica agli estremi, errori, aggiornamenti firmware e accensioni. Il bilanciamento viene dall'archivio giornaliero (media su tutti i moduli), perché il log BMS fornisce eventi di bilanciamento solo per gli ultimi {d} giorni.","pop.bilanz":"Bilancio","pop.bilanz_t":"Bilancio batteria","pop.steuerung":"Controllo","pop.steuerung_t":"Controllo batteria","card.name":"Celle batteria (BYD HVS/HVM)","card.desc":"Tutte le celle di una batteria BYD (1–3 torri) per modulo, con scostamento, bilanciamento e andamento 24 h","tw.link":"Link {v} V","tw.link_tip":"Tensione sul link (uscita della torre verso l'inverter)","tw.cut":"scollegata","tw.cut_tip":"Il link di questa torre non ha quasi tensione, un'altra torre sì: la torre è scollegata dal bus (ad es. piena o una cella troppo alta) e al momento non carica né scarica.","rpg.tsoc":"Torre {t}","ed.title":"Titolo","ed.title_h":"vuoto = tipo e capacità della batteria","ed.watch":"Celle osservate","ed.watch_h":"numero = cella nella torre 1, altrimenti M1.15, T2.M1.15 o T2.47","ed.trend":"Andamento della cella più debole","ed.entity":"Sensore","ed.days":"Giorni","ed.warn_mv":"Giallo da (sotto la mediana)","ed.alarm_mv":"Rosso da (sotto la mediana)","ed.scale":"Scala","ed.minmax":"Min/max per cella","ed.balancing_style":"Mostra bilanciamento come","ed.start_h":"Scala, min/max e bilanciamento sono valori iniziali – modificabili per dispositivo in fondo alla scheda","ed.soc_estimate":"Stima SOC del modulo","ed.balance_gain":"Bilanciamento per modulo (sperimentale)","ed.balance_gain_h":"Solo con il sensore «Balancing caught up» dell'integrazione di supporto dalla 1.2.0 – è disattivato di fabbrica e va attivato in HA.","ed.replay":"Barra di riproduzione","ed.info":"Info batteria","ed.more":"Altre impostazioni","ed.language":"Lingua","ed.lang_auto":"come Home Assistant","ed.totals":"Contatori per «entrata / uscita»","ed.totals_h":"Impostazioni energia: intera statistica a lungo termine; BMU: contatori della batteria","ed.tot_energy":"Impostazioni energia","ed.tot_bmu":"BMU della batteria","ed.power_positive":"Potenza positiva in","ed.pw_discharge":"scarica (come byd_hvs)","ed.pw_charge":"carica","ed.history_days":"Giorni nella cronologia HA","ed.history_h":"quanto a lungo il recorder conserva i dati (predefinito 10)","ed.prefix":"Inizio degli ID entità","ed.prefix_h":"predefinito byd","ed.yaml":"«{key}» si può impostare solo nell'editor di codice","hist.fine_leg":"calibrazione fine (mostrato − obiettivo)","hist.fine_tip":"{date}: calibrazione fine – mostrato {a} %, obiettivo {b} % ({v} punti)","hist.fine_rest":"allineamento terminato a {a} % (obiettivo {b} %)","hist.fine_low":"entro 24 h comunque vuota: {a} → {b} %","hist.fine_last":"Ultima calibrazione fine il {date}: mostrato {a} % · obiettivo {b} % ({v} punti; Ø degli ultimi cinque {m}).","hist.fine_note":"Calibrazione fine: con corrente bassa il BMS stima di nuovo lo stato di carica (obiettivo) e vi avvicina lentamente l'indicazione. Più significa, come per «in basso»: mostrava più di quanto c'era. Un'indicazione, non una misura della capacità – l'obiettivo non è sempre giusto; a volte entro un giorno arriva comunque «vuota».","hist.jump_y2":"Salto agli estremi e scostamento nella calibrazione fine secondo il BMS (punti percentuali)","kpi.eta_bad_sub":"controlla le statistiche","kpi.eta_young_sub":"ancora pochi dati","kpi.eta_bad_tip":"Più energia in uscita che in entrata: {o} kWh scaricati ma solo {c} kWh caricati (dal {d}) – la batteria non può erogare così tanto, nemmeno se all'inizio era piena. Di solito manca una parte delle statistiche a lungo termine oppure è stato sostituito un contatore. Verifica in Impostazioni → Strumenti → Statistiche (versioni precedenti: Strumenti per sviluppatori → Statistiche).","kpi.eta_young_tip":"{o} kWh scaricati e {c} kWh caricati (dal {d}): all'inizio delle statistiche la batteria era carica. Il rendimento diventa significativo solo dopo altre ricariche.","kpi.tot_meter":"Lettura dei contatori: {c} / {o} kWh, {eta} %","kpi.eta_months":"Mesi in cui è uscita più energia di quanta ne sia entrata – più di quanto possa dare una batteria piena: {list}.","kpi.eta_months_ok":"Lì le statistiche a lungo termine non sono corrette, quindi il rendimento è incerto – senza questi mesi circa {eta}. Verifica in Impostazioni → Strumenti → Statistiche (versioni precedenti: Strumenti per sviluppatori → Statistiche).","ver.pkg":"Pacchetto {v}","ver.stale":"È installato il pacchetto {neu}, ma questo browser esegue ancora {alt} dalla sua cache. La nuova versione è stata appena scaricata: ricarica la pagina. Se poi «Info batteria» mostra ancora {alt}: Ctrl+F5 (Mac: Cmd+Shift+R, Safari: Option+Cmd+R), altrimenti svuota la cache del browser; nell'app companion «Reset frontend cache».","bms.p.14":"14 giorni","hist.cell_first_n":"inizio (mediana {d})","hist.cell_last_n":"ultimo (mediana {d})","hist.cell_first_none":"inizio","hist.cell_short":"Nel periodo ci sono solo {n} giorni – la tabella confronta quindi inizio e fine (mediana: {d}).","hist.cell_one":"Nel periodo c'è un solo giorno – non c'è ancora nulla da confrontare.","ml.lbl":"Ritardo","ml.even":"alla pari","ml.learn":"impara {n}/{min}","ml.wait":"in attesa","ml.old":"troppo vecchio","ml.unk":"sconosciuto","ml.tip":"Sperimentale – sensore «Module lag» dell'integrazione di supporto.","ml.tip_val":"Ritardo rispetto alla mediana dei moduli della sua torre: {v} (≈ {p} % della capacità della cella, intervallo ±{sp} Ah; + = meno carico, − = più carico).","ml.tip_meas":"Misurato il {d} durante la carica al gradino di circa 3,34 V ({a} A), con la tensione di cella corretta di corrente × resistenza appresa per cella.","ml.tip_calc":"Ultima misura il {d} ({mw}), da allora calcolato con i minuti di bilanciamento – per questo l'intervallo cresce ogni giorno.","ml.tip_learn":"Sta ancora imparando la resistenza per cella dai salti di corrente: {n} di {min}. Poi misura alla prossima carica attraverso circa il 60 % con al massimo {a} A.","ml.tip_wait":"Resistenza per cella appresa ({n} salti). In attesa di una carica attraverso circa il 60 % con al massimo {a} A.","ml.tip_old":"L'ultima misura ({d}) ha più di 6 settimane – nessun valore fino alla prossima misura durante una carica attraverso circa il 60 % con al massimo {a} A.","ml.tip_unk":"Dopo un'interruzione dei dati di oltre 2 ore lo stato è sconosciuto – fino alla prossima misura.","ml.why_strom":"L'ultima carica attraverso il gradino superava {a} A – lì la misura non è verificata.","ml.why_zellen":"Nell'ultima carica troppe poche celle hanno attraversato il gradino in modo pulito.","ml.none":"in sospeso","ml.run":"calcolo …","ml.err":"errore","ml.nodata":"nessun dato","ml.tip_first":"Nessuna esecuzione finora: la prima parte circa 3 minuti dopo l'attivazione del sensore o un riavvio di Home Assistant e legge fino a 10 giorni dal recorder.","ml.tip_run":"Calcolo in corso. La prima esecuzione legge fino a 10 giorni dal recorder e può durare qualche minuto.","ml.tip_err":"L'ultima esecuzione ({d}) non è riuscita: {f}. Nuovo tentativo tra un'ora, dettagli nel registro di Home Assistant.","ml.tip_nomod":"Nel recorder non ci sono sensori dei moduli di byd_hvs (sensor.byd_tower_…_module_…) – disattivati o esclusi dal recorder? Ultima esecuzione: {d}.","ml.tip_nocell":"Torre {t} saltata: almeno un modulo non aveva valori delle celle nel recorder nell'ultima ora. Nuovo tentativo tra un'ora (ultima esecuzione: {d}).","ml.tip_none":"Ultima esecuzione {d}: ancora nessun risultato per questo modulo. Prossima esecuzione tra un'ora.","dk.ml":"Ritardo (sper.)","dk.ml_meas":"misurato {d}","dk.ml_calc":"calcolato dal {d}","ed.module_lag":"Ritardo per modulo (sperimentale)","ed.module_lag_h":"Solo con il sensore «Module lag» dell'integrazione di supporto dalla 1.3.0 – è disattivato di fabbrica; inizia a imparare solo dopo l'attivazione (ogni ora, dal recorder).","pk.btn":"Pacchetto","pk.title":"Pacchetto","pk.tip":"Tutte le schede e integrazioni del pacchetto con la versione – per la ricerca guasti","pk.dot":"Qualcosa non va – dettagli nella finestra","pk.wait_all":"Verifica in corso …","pk.wait":"verifica …","pk.sum_ok":"Tutto a posto: nessuna scheda vecchia o caricata due volte, integrazioni configurate.","pk.sum_warn":{"one":"1 punto non va – dettagli sotto in arancione.","other":"{n} punti non vanno – dettagli sotto in arancione."},"pk.sec_cards":"Schede","pk.sec_ints":"Integrazioni","pk.sec_env":"Ambiente","pk.h_card":"Scheda · contenuto","pk.h_browser":"Browser","pk.h_server":"Server","pk.h_status":"Stato","pk.h_int":"Integrazione · contenuto","pk.h_ver":"Versione","pk.need_self":"questa scheda","pk.need_btn":"pulsante «{b}»","pk.need_req":"necessaria","pk.need_log":"per log BMS e cronologia","pk.v_unk":"sconosciuta","pk.st_ok":"aggiornata","pk.st_old":"vecchia – ricarica la pagina","pk.st_diff":"diversa dal server – ricarica la pagina","pk.st_off":"non inclusa","pk.st_miss":"manca – serve al pulsante","pk.st_dup":"caricata più volte ({v}), è attiva la prima – controlla le risorse: inserisci il pacchetto una sola volta","pk.st_unk":"attiva, non indica la versione (prima del pacchetto 1.55.0)","pk.st_run":"attiva","pk.bp_na":"verificabile solo con il controllo batteria","pk.bp_admin":"verificabile solo come amministratore","pk.bp_err":"elenco non disponibile","pk.bp_none":"nessuno in Home Assistant","pk.bp_ok":"{n} in Home Assistant, tutti aggiornati","pk.bp_old":"{n} in Home Assistant, {o} vecchi – controllo batteria: «Aggiorna blueprint»","pk.ist_ok":"configurata","pk.ist_none":"non installata","pk.ist_nosetup":"installata, non configurata","pk.ist_noent":"caricata, ma senza entità","pk.ist_upd":"{v} disponibile","pk.i_byd":"fornisce i dati delle celle","pk.i_log":"log BMS, archivio giornaliero, intervallo di lettura","pk.i_fbm":"2.0: log BMS, archivio giornaliero e controllo","pk.e_ha":"Home Assistant","pk.e_view":"Visualizzazione","pk.e_load":"Schede caricate tramite","pk.e_loader":"file di caricamento ({p})","pk.e_both":{"one":"file di caricamento ({p}) e 1 risorsa singola","other":"file di caricamento ({p}) e {n} risorse singole"},"pk.e_single":{"one":"1 risorsa singola ({p})","other":"{n} risorse singole ({p})"},"pk.e_bat":"Batteria","pk.e_admin":"amministratore","pk.e_user":"non amministratore","pk.e_app":"app Companion","pk.copy":"Copia per ricerca guasti","pk.copied":"Copiato ✓","pk.copy_fail":"Copia non possibile","pk.reload":"Ricarica pagina","pk.copy_note":"Senza numero di serie, indirizzi, nomi e ID delle entità – si può pubblicare così nel forum.","pk.n.akku-zellen":"Celle batteria","pk.n.akku-steuerung":"Controllo batteria","pk.n.akku-bilanz":"Bilancio batteria","pk.n.pv-auswertung-neo":"Analisi FV Neo","pk.n.pv-statistik":"Statistiche FV","pk.n.mppt-heatmap":"Mappa di calore MPPT","pk.n.sonnen-vorschau":"Previsioni solari","pk.n.reiter":"Linguette","pk.n.byd-akku-dashboard":"Dashboard «Batteria BYD»","pk.n.daten-import":"Importazione dati","pk.n.blueprints":"Blueprints","pk.d.akku-zellen":"Celle per modulo, scostamento, bilanciamento, cronologia e rapporto","pk.d.akku-steuerung":"Automatico, carica dalla rete, scarica, funzioni e configurazione","pk.d.akku-bilanz":"Quanto rende la batteria (€), storia, è adatta all'impianto","pk.d.pv-auswertung-neo":"Nuovo aspetto: flusso di energia, giorni, mesi, batteria e linguette","pk.d.pv-statistik":"Produzione, consumo e risparmio: giorno, mese, anno","pk.d.mppt-heatmap":"Resa oraria per stringa","pk.d.sonnen-vorschau":"Resa solare dei prossimi giorni, momento migliore per gli elettrodomestici","pk.d.reiter":"Più schede con linguette per passare dall'una all'altra","pk.d.byd-akku-dashboard":"Batteria, analisi FV e controllo in un'unica vista","pk.d.daten-import":"Importa dati vecchi da BYD-Logger e Solar.web","pk.d.blueprints":"Modelli per le automazioni del controllo batteria","ed.paket":"Pulsante «Pacchetto»"},
  "fr":{"title":"Cellules de batterie","title.towers":{"one":"{n} tour","other":"{n} tours"},"no_data":"aucune donnée","tower":"Tour {t}","src.battery":"batterie","soc.val":"SOC {soc} %","msg.no_cells":"Aucune donnée de cellule – l'intégration byd_hvs est-elle configurée avec « Regrouper les modules » (aggregate_modules) ?","msg.expected":" Des capteurs tels que {id} sont attendus.","msg.silent":"Aucune donnée de cellule : les capteurs de byd_hvs existent, mais ne fournissent rien pour l'instant. La batterie est-elle joignable ? Après un redémarrage de Home Assistant, cela prend quelques minutes.","msg.no_byd":"Aucune donnée de cellule : l'intégration byd_hvs n'est pas configurée. Installez-la, puis ajoutez-la sous Paramètres → Appareils et services.","msg.no_modules":"Aucune donnée de cellule : byd_hvs est configurée, mais des capteurs tels que {id} sont absents ou désactivés. Activez « Regrouper les modules » (aggregate_modules) dans les options de byd_hvs.","msg.open_byd":"Ouvrir byd_hvs","msg.error":"Erreur lors de la construction de la carte.","kpi.soc":"SOC","kpi.power":"Puissance","kpi.voltage":"Tension","kpi.spread":"Δ cellules","kpi.min":"cellule basse","kpi.max":"cellule haute","kpi.temp":"Température","kpi.soh":"Santé (SoH)","kpi.energy":"entrée/sortie (kWh)","kpi.eta":"Rendement","kpi.since":"depuis {d}","kpi.tot_src":"Compteurs batterie des réglages énergie depuis {d}","kpi.tot_bmu":"BMU de la batterie : {c} / {o} kWh, {eta} % – mesure trop peu à faible charge","kpi.total":"total","kpi.day_today":"aujourd'hui","kpi.day_yesterday":"hier","kpi.day_tip":"En haut : entrée/sortie le {day} (statistiques de Home Assistant). En dessous : total.","kpi.tot_bmu_life":"Total : compteurs du BMU sur toute la durée de vie de la batterie – ils mesurent trop peu à faible charge.","kpi.tot_bmu_only":"Compteurs de la BMU sur toute la durée de vie de la batterie – pas une valeur journalière. Le tableau de bord Énergie affiche les valeurs journalières dès que la batterie est ajoutée dans les réglages énergie.","pw.idle":"au repos","pw.charge":"charge {p}","pw.discharge":"décharge {p}","watch.label":"Surveillées :","watch.cell":"Cellule {name}","trend.title_short":"Tendance de la cellule la plus faible (minimum journalier)","trend.collecting":"Collecte à partir d'aujourd'hui – l'historique apparaîtra ici après quelques jours.","trend.title":"Tendance de la cellule la plus faible (minimum journalier, mV par rapport à la médiane)","trend.now":"actuel {v} mV","trend.point":"{date} : {v} mV – touchez pour rejouer ce jour","mod.name":"Module {m}","mod.name_tower":"Tour {t} · Module {m}","mod.tip":"Touchez pour les détails : {name}","mi.sum":{"one":"Tension du module = somme de {n} cellule.","other":"Tension du module = somme des {n} cellules."},"mi.soc_src":" SOC {soc} issu du BMS ({src}) – BYD ne fournit pas de SOC par module.","mi.est":" Estimé ≈ {v} % : {why}.","mi.est_none":" Estimation : {why}.","mg.lbl":"Équilibrage","mg.per":"30 j","mg.exp":"exp.","mg.tip":"Expérimental – capteur « Balancing caught up » de l'intégration compagnon. En 30 jours, ce module a rattrapé {v30} par rapport à la médiane de sa tour grâce à l'équilibrage (7 jours : {v7}, 90 jours : {v90} ; comptés : {d} jours, état au {bis}). Calculé à partir des minutes d'équilibrage de l'archive journalière × {ma} mA, ce n'est pas une mesure – cela ne dit pas où en est le module. + = rattrapé, − = plus équilibré que la médiane.","est.rest_only":"uniquement au repos (au moins 10 min sans charge/décharge)","est.rest_unknown":"repos non détectable","est.flat":"entre 10 et 95 %, la tension au repos des cellules LFP est trop plate","est.calc":"{soc} % du BMS {sign} {d} mV ÷ {k} mV/% (tension au repos, significative seulement aux extrémités)","cell.tip":"{name} (cellule {n}) : {v} V · {dev} mV par rapport à la médiane","cell.tip_tower":"{name} (tour {t}, cellule {n}) : {v} V · {dev} mV par rapport à la médiane","cell.bal":" · en cours d'équilibrage","tw.bal":"{n} en équilibrage","tw.no_bal":"aucun équilibrage","bal.show_as":"Afficher l'équilibrage comme","bal.dots":"Points","bal.bars":"Barres","bal.count":{"one":"{n} cellule en cours d'équilibrage","other":"{n} cellules en cours d'équilibrage"},"bal.none":"aucun équilibrage actif","bal.unknown":"Équilibrage inconnu (capteur désactivé)","bal.unknown_tip":"Dans byd_hvs, le capteur « Tower 1 Balancing Status » est désactivé par défaut – activez-le sous Appareils et services","leg.normal":"normale","leg.lower":"≥ {mv} mV en dessous","leg.median":"— Médiane {v} V","age.none":"Mis à jour –","age.s":"Mis à jour il y a {n} s","age.min":"Mis à jour il y a {n} min","age.replay":"Relecture {t}","guide.warn":"{v} V seuil d'alerte","guide.brake":"{v} V début du frein de charge","scale.title":"Échelle des barres de cellules","scale.btn":"⇕ Échelle : {label}","scale.auto":"Auto","scale.day":"Jour","scale.day_range":"Jour {lo}–{hi} V","scale.custom":"Manuelle","scale.lo":"Bas de l'échelle","scale.hi":"Haut de l'échelle","scale.hint_auto":"De juste sous la cellule la plus basse à juste au-dessus de la plus haute : montre les plus petites différences, mais saute avec les valeurs.","scale.hint_day":"Fixée sur la cellule la plus basse et la plus haute du jour rejoué – rien ne saute pendant la relecture.","scale.hint_day_wait":"S'applique dès qu'un jour est rejoué ci-dessus ; d'ici là, comme Auto.","scale.hint_fixed":"Fixe : montre où en est la batterie en valeur absolue. Les différences inférieures à environ 10 mV ne se voient alors plus qu'aux couleurs.","poll.btn":"⏱ Interrogation","poll.btn_cur":"⏱ Interrogation toutes les {s} s","poll.label":"Interroger la batterie toutes les","poll.min_tip":"L'intégration BYD autorise au minimum {min} s","poll.busy":"modification …","poll.cur":"actuellement toutes les {s} s","poll.hint":"Plus court = plus précis, mais plus de charge pour le contrôleur de la batterie. Si un logger tourne en parallèle, ils se gênent davantage avec des intervalles courts ; en dessous de {min} s ce n'est pas possible. Les réglages de byd_hvs restent inchangés.","dlg.prev":"module précédent","dlg.next":"module suivant","dlg.close":"Fermer","dlg.cells":"Cellules","dlg.hist24":"Historique 24 h","dlg.hist_day":"Historique {day}","dlg.last24":"Dernières 24 h","dlg.pick_time":"Choisir l'instant","dlg.now_btn":"Maintenant","dlg.grid":"Vue d'ensemble des cellules","dlg.grid_hint":"toucher = mettre en évidence dans l'historique","dlg.temps":"Températures","dlg.live":"maintenant","dlg.at":"État à {time}","dlg.at_soc":"État à {time} · SOC {soc} %","dlg.no_cells":"Aucune donnée de cellule pour ce module – le capteur {id} ne fournit rien pour le moment.","dlg.median":"Médiane {v} V","dlg.median_tower":"Médiane tour {v} V","dlg.sel_hint":"Touchez une cellule pour les détails","dlg.sel_ext":" · 24 h : min {min} V ({tmin}), max {max} V ({tmax})","dlg.sensors":{"one":"{n} sonde","other":"{n} sondes"},"dk.avg":"Ø tension","dk.vs_all":"vs médiane globale","dk.vs_tower":"vs médiane de la tour","dk.delta":"Δ dans le module","dk.bal":"Équilibrage","dk.bal_n":{"one":"{n} cellule","other":"{n} cellules"},"dk.bal_none":"aucun","dk.mod_v":"Tension du module","dk.soc":"SOC (BMS)","dk.soc_tip":"issu du BMS ({src}) – BYD ne fournit pas de SOC par module","dk.soc_est":"SOC estimé","dk.mg":"Équilibrage 30 j (exp.)","dk.mg_sub":"7 j {v7} · 90 j {v90}","dcell.tip":"{name} : {v} V · {dev} mV par rapport à la médiane","hist.loading":"Chargement de l'historique …","hist.err":"Historique non disponible","hist.empty":"Aucun historique enregistré pour l'instant – HA collecte les valeurs à chaque interrogation.","line.watch":"surveillée","line.weakest":"la plus faible","line.selected":"sélectionnée","leg.all":"toutes les cellules","leg.med":"Médiane","leg.med_tower":"Médiane tour","leg.since":"depuis {time}","rp.play":"Rejouer un jour","rp.pause":"Pause","rp.prev":"Jour précédent","rp.next":"Jour suivant","rp.live":"Direct","rp.slider":"Moment de la journée","rp.hint":"Choisissez un jour et rejouez-le – les cellules, les indicateurs et la vue détaillée affichent alors l'instant choisi.","rp.today":"Aujourd'hui","rp.yesterday":"Hier","rp.today_tip":"aujourd'hui jusqu'à maintenant","rp.chip_tip":"Écart jusqu'à {sp} mV · cellule la plus basse {lo} V","rp.cal":"Calendrier : tous les jours de l'archive","rp.loading":"chargement de {day} …","rp.no_data":"Aucune valeur de cellule pour {day}.","rp.err_load":"Impossible de charger le jour","cal.prev":"Mois précédent","cal.next":"Mois suivant","cal.tip":"Écart jusqu'à {sp} mV · cellule la plus basse {lo} V · état de charge {a}–{b} %","cal.ok":"Écart < 200 mV","cal.ha":"historique HA uniquement","mm.title":"Min/max par cellule","mm.off":"Désactivé","mm.today":"Aujourd'hui","mm.24h":"24 h","mm.reset":"Depuis la remise à zéro","mm.reset_btn":"Remettre à zéro","mm.hint":"Rouge jusqu'à la valeur minimale, jaune jusqu'à la valeur actuelle, vert jusqu'à la valeur maximale sur la période.","mm.lo":"Minimum","mm.cur":"maintenant","mm.hi":"Maximum","mm.p_today":"Min/max depuis minuit","mm.p_24h":"Min/max des dernières 24 h","mm.p_reset":"Min/max depuis le {when}","mm.p_replay":"Min/max du jour rejoué","mm.loading":"Chargement du min/max…","cell.mm":" · minimum {lo} V · maximum {hi} V","bms.btn":"Journal BMS","bms.title":"Journal d'événements BMS","bms.loading":"chargement …","bms.missing":"Pas encore de liste d'événements ({url}). Elle est créée dès que l'intégration complémentaire a lu le journal BMS pour la première fois.","bms.count":"{n} événements · état {t}","bms.cal_last":"Dernier étalonnage fin du SOC : {t} ({soc}) · {n} en 30 jours","bms.fault_last":"Dernier défaut : {t}","bms.no_fault":"Aucun défaut dans le journal","bms.clock_ahead":"L'horloge de la batterie avance de {d}","bms.clock_behind":"L'horloge de la batterie retarde de {d}","bms.run":"Dernière lecture : {t}","bms.f.all":"Tous","bms.f.cal":"Étalonnage","bms.f.chg":"Charge/décharge","bms.f.bal":"Équilibrage","bms.f.err":"Défauts","bms.f.sys":"Système","bms.p.7":"7 jours","bms.p.30":"30 jours","bms.p.90":"90 jours","bms.p.all":"Tout","bms.p_note":"Avant les {d} derniers jours, la liste ne contient que les étalonnages fins, défauts, mises en marche/arrêts et firmware.","bms.more":"Afficher {n} de plus","bms.none":"Aucun événement dans cette sélection.","bms.raw":"Données brutes","bms.offset":"heure corrigée de {d} (horloge batterie)","bms.note":"Heures en heure locale. Les entrées des derniers jours sont corrigées de l'écart de l'horloge de la batterie, les plus anciennes sont à l'heure de la batterie. Touchez une entrée pour voir les données brutes. Calibrage fin : l'état de charge ne saute pas. « affiché » est l'état de charge du BMS (nombre entier), « cible » la valeur selon la tension des cellules. Ensuite, le BMS ajuste l'affichage pas à pas. Le « reste » à la fin d'un calibrage est resté ouvert.","bms.soc":"SOC {v} %","bms.soc_cal":"affiché {a} % · cible {b} %","bms.soc_cal_rest":"affiché {a} % · cible {b} % (reste)","bms.soc_jump":"SOC {a} → {b} %","bms.clock_set":"horloge réglée sur {t}","bms.warn":"Avertissement {n} : {w}","bms.fault":"Mot de défaut {v}","bms.nr_u":"cellule la plus haute n° {a} · la plus basse n° {b}","bms.nr_t":"capteur le plus chaud n° {a} · le plus froid n° {b}","bms.nr_mod":"{n} (module {m})","poll.off":"Désactivé","poll.cur_off":"désactivé – l'intervalle de byd_hvs s'applique","poll.no_logger":"L'intervalle d'interrogation est réglé par l'intégration complémentaire « BYD HVS/HVM Logger ». Sans elle, l'intervalle des options de byd_hvs s'applique.","poll.open_opts":"Ouvrir les options de byd_hvs","info.btn":"Infos batterie","info.title":"Infos batterie","info.total":"Total","info.bms":"BMS {t}","info.serial":"Numéro de série","info.type":"Type","info.type_val":"{type} · {t} × {m} modules · {kwh} kWh","info.soc":"SOC","info.soh":"SOH","info.u_int":"Tension (interne)","info.u_link":"Tension (liaison)","info.current":"Courant","info.power":"Puissance de charge/décharge","info.uminmax":"Umin / Umax","info.uavdiff":"Umoy / Udiff","info.temps":"Tmin / Tmax","info.t_bat":"Température batterie","info.charged":"total chargé","info.discharged":"total déchargé","info.eta":"Rendement","info.src_since":"réglages énergie, depuis {d}","info.src_energy":"réglages énergie","info.bmu_charged":"total chargé (BMU)","info.bmu_discharged":"total déchargé (BMU)","info.bmu_eta":"Rendement (BMU)","info.bal":"Cellules en équilibrage","info.fw":"Firmware BMU / BMS","info.pt":"Table des paramètres (PT)","info.state":"État","info.inverter":"Onduleur","info.modules":"Modules","info.mod":"Module","info.col_u":"U","info.col_minmax":"Umin / Umax (V)","info.col_avdiff":"Umoy / Udiff","info.col_t":"T","info.col_bal":"Équil.","info.col_soc":"SOC","info.copy":"Copier en texte","info.copied":"copié ✓","info.soc_tip":"Le SOC par module n'est qu'une estimation – au repos et sous 10 % ou au-dessus de 95 % ; entre les deux, la tension LFP est trop plate.","info.no_logger":"Intégration complémentaire « BYD HVS/HVM Logger » introuvable : sans elle, pas de bouton Journal BMS ni d'historique. Installez-la, puis ajoutez-la sous Paramètres → Appareils et services. Si elle n'y apparaît pas, redémarrez Home Assistant une fois.","info.no_logger_link":"Guide","info.no_bal":"Le capteur {id} est absent ou désactivé (désactivé par défaut dans byd_hvs). Sans lui, la carte n'indique pas quelles cellules sont en cours d'équilibrage. Activez-le parmi les entités de byd_hvs, un par tour.","bms.read_off":"Lecture désactivée (intégration complémentaire)","bms.next":"Prochaine lecture {t} (toutes les {h} h)","bms.reading":"Lecture en cours depuis {t}","bms.next_soon":"bientôt","bms.read_recent":"lancée il y a {m} min – en dessous de 2 h il n'y a généralement rien de nouveau","bms.read_now":"Lire maintenant","bms.read_started":"Lecture lancée – les nouvelles entrées apparaissent dans quelques minutes.","bms.read_failed":"Lecture impossible","rpg.power":"Puissance (− = charge)","rpg.tip":"Toucher ou glisser pour choisir l'instant","rpg.aria":"Courbe journalière de la puissance, de l'état de charge et de l'équilibrage","info.retro":"Ajouter un module …","rf.title":"Ajouter ou remplacer un module","rf.rule":"BYD : n'ajouter un nouveau module que lorsque la batterie est entre 25 et 35 %. Tous les modules d'une tour doivent être à 5 % près ; les modules neufs sont livrés à environ 30 %. Sinon, perte de capacité temporaire et sauts de SOC possibles. Valable aussi pour le remplacement d'un module.","rf.src":"Source : BYD Battery-Box Premium HVS/HVM Service Guideline V1.5, sections 2.7 et 3.2.","rf.tower":"Tour","rf.target":"SOC cible","rf.target_hint":"Valeur du tableau de votre notice BYD (tension du nouveau module → SOC), sinon 30 %. Fenêtre : cible ± 5 %.","rf.meas":"Nouveau module, mesuré (facultatif)","rf.meas_hint":"Tension du nouveau module au multimètre – pour comparaison uniquement","rf.ready":"Prêt pour le montage – {tower} est à {soc} % (fenêtre {lo}–{hi} %)","rf.down":"Pas encore prêt : {tower} est à {soc} % – décharger à {ziel} %{kwh}","rf.up":"Pas encore prêt : {tower} est à {soc} % – charger à {ziel} %{kwh}","rf.kwh":" (≈ {kwh} kWh)","rf.nosoc":"SOC illisible","rf.c_soc":"SOC {tower}","rf.c_soc_val":"{soc} % · cible {ziel} % ({lo}–{hi} %)","rf.c_state":"État","rf.st_rest":"au repos – tensions comparables","rf.st_short":"au repos depuis peu – tensions comparables après 10 min","rf.st_flow":"{pw} – tensions comparables seulement après 10 min de repos","rf.unknown":"inconnu","rf.c_full":"Dernière charge complète","rf.full_now":"pleine en ce moment","rf.full_today":"aujourd'hui, {time}","rf.full_ago":{"one":"il y a {n} jour ({date})","other":"il y a {n} jours ({date})"},"rf.full_none":"pas dans les {n} derniers jours","rf.full_tip":"Charger une fois à 100 % avant – c'est là que le SOC du BMS est le plus juste.","rf.c_mods":"Comparaison des modules","rf.c_mods_val":"{lo}–{hi} V par cellule (écart {d} mV)","rf.new_row":"nouveau (mesuré)","rf.col_u":"Tension","rf.col_avg":"Moy. par cellule","rf.col_d":"vs moy. tour","rf.meas_warn":"La tension mesurée diffère nettement des modules existants – vérifier la mesure et le SOC.","rf.meas_note":"Les tensions ne servent que de contrôle : entre 10 et 95 %, la tension au repos des LFP est très plate et les multimètres ont souvent une tolérance de 0,5 % ou plus. C'est le SOC qui compte. Les tensions ne sont comparables qu'au repos.","rf.steps_h":"Marche à suivre","rf.s1":"Quelques jours avant, charger une fois à 100 %.","rf.s2":"Amener à la cible : avec « Amener à la cible et maintenir » (Fronius GEN24), avec le pilotage batterie (« Décharge » ou « Charge réseau » avec SOC cible) – ou attendre que la consommation de la maison vide la batterie.","rf.s3":"Quand « Prêt pour le montage » s'affiche : montage selon la notice BYD, idéalement par l'installateur. Ensuite, adapter le nombre de modules dans BYD Be Connect (selon BYD après chaque changement du nombre de modules).","rf.s4":"Ensuite, vérifier dans cette carte si les cellules du nouveau module correspondent aux autres et charger la batterie une fois à 100 %. L'évolution se voit dans « Historique et rapport ».","rf.ready_out":"Dans la fenêtre cible ({lo}–{hi} %), mais hors de 25–35 % – BYD indique 25–35 %. Ne monter ainsi que si votre notice BYD donne cette valeur. ({tower} : {soc} %)","rf.ctl_h":"Amener à la cible et maintenir (Fronius GEN24)","rf.ctl_info_down":"La consommation de la maison décharge la batterie jusqu'à {ziel} % (≈ {kwh} kWh – quelques heures selon la consommation), puis la réserve de secours l'y maintient. La charge (PV et réseau) reste bloquée jusqu'à l'heure choisie.","rf.ctl_info_up":"Charge depuis le réseau jusqu'à {ziel} % (≈ {kwh} kWh, puissance du pilotage batterie), puis la réserve de secours maintient le niveau et la charge reste bloquée jusqu'à l'heure choisie.","rf.ctl_info_ok":"Maintient la batterie à {ziel} % : réserve de secours vers le bas, blocage de charge vers le haut – jusqu'à l'heure choisie.","rf.ctl_until":"Maintenir jusqu'à","rf.ctl_start":"Démarrer …","rf.ctl_confirm":"Démarrer charge et maintien avec blocage de charge – cible {ziel} %, jusqu'à {until} ? Le blocage de charge est un réglage Modbus : si Home Assistant tombe en panne, la charge reste bloquée. En cas de coupure, l'onduleur ne libère que la décharge. Pas encore testé sur une vraie installation – faire d'abord le test de la notice.","rf.ctl_until_bad":"« Maintenir jusqu'à » doit être au moins 5 minutes dans le futur.","rf.ctl_yes":"Oui, démarrer","rf.ctl_no":"Annuler","rf.ctl_busy_btn":"Démarrage …","rf.ctl_run":"En cours – cible {ziel} %, maintien jusqu'à {until}.","rf.ctl_ph_charge":"Charge depuis le réseau jusqu'à {ziel} % – la charge sera ensuite bloquée.","rf.ctl_ph_block":"✓ Charge bloquée (PV et réseau), la réserve de secours maintient vers le bas.","rf.ctl_ph_leak":"Attention : la batterie charge malgré le blocage – le blocage ne fonctionne apparemment pas sur cet onduleur.","rf.ctl_ph_wait":"Mise en place du blocage de charge …","rf.ctl_stop":"Arrêter","rf.ctl_busy":"Charge et maintien est déjà actif sans blocage de charge (jusqu'à {until}) – l'arrêter d'abord dans le pilotage batterie.","rf.ctl_stale":"Le blocage de charge du dernier passage est encore actif – l'automatisation « blocage de charge » va le lever.","rf.ctl_admin":"Seuls les administrateurs peuvent démarrer et arrêter.","rf.ctl_multi":"Le pilotage utilise le SOC de toute la batterie, pas seulement de la tour choisie.","rf.ctl_err":"Non démarré : {e}","rf.ctl_not_set":"La cible, « maintenir jusqu'à » ou le blocage de charge ne sont pas arrivés dans Home Assistant.","rf.ctl_ph_stuck":"Le blocage de charge n'agit pas depuis 3 minutes – l'automatisation « blocage de charge » (fronius_akku_ladesperre) est-elle installée et active ? En attendant, le PV peut charger la batterie.","info.hist":"Historique et rapport …","hist.title":"Historique et rapport","hist.intro":"Écart de chaque module par rapport à la médiane de sa tour au SOC le plus bas de chaque jour – c'est là que se montrent les modules et cellules faibles. Un module neuf ou remplacé devrait rejoindre les autres après le montage.","hist.kind_min":"cellule la plus basse","hist.kind_avg":"moy. module","hist.days":{"one":"{n} jour","other":"{n} jours"},"hist.all":"tous","hist.no_logger":"L'historique a besoin de l'archive journalière (intégration complémentaire « BYD HVS/HVM Logger » 0.4.0 ou plus – ou archiv/akku_archiv.py).","hist.no_data":"Pas encore de valeurs par module dans l'archive. Elles apparaissent dès la nuit prochaine (script d'archive à partir de la version 1.1.0) ; les jours plus anciens sont recalculés petit à petit.","hist.no_range":"Aucune valeur sur cette période.","hist.y_min":"cellule la plus basse du module vs médiane de la tour (mV)","hist.y_avg":"moyenne des cellules du module vs médiane de la tour (mV)","hist.tip":"{date} : {name} {v} mV (SOC {soc} %)","hist.count":{"one":"{n} jour","other":"{n} jours"},"hist.first":"début","hist.last":"dernier","hist.change":"variation","hist.rep_h":"Rapport d'état","hist.rep_text":"Pour l'installateur ou BYD : valeurs actuelles, modules, historique par module, cellules les plus faibles, équilibrage, capacité, tendance de la cellule la plus faible et journal du BMS dans un seul fichier. À ouvrir dans le navigateur et à imprimer en PDF.","hist.rep_dl":"Télécharger le rapport (HTML)","rep.title":"Rapport d'état de la batterie","rep.created":"Créé le {t}","rep.now":"Valeurs actuelles","rep.hist":"Modules au SOC le plus bas du jour","rep.hist_min":"Cellule la plus basse par module vs médiane de la tour (mV)","rep.hist_avg":"Moyenne des cellules du module vs médiane de la tour (mV)","rep.table":"Valeurs des {n} derniers jours – cellule la plus basse par module vs médiane (mV)","rep.day":"Jour","rep.soc":"SOC","rep.trend_val":"Le {da} : {a} mV, le {db} : {b} mV.","rep.bms":"Journal d'événements BMS","rep.errors":"Erreurs ({n} derniers jours)","rep.no_errors":"aucune","rep.footer":"Créé avec HA BYD HVS/HVM Logger (carte cellules {v}). Valeurs du BMS via l'intégration byd_hvs ; valeurs par module au moment du SOC le plus bas du jour (archive journalière).","rep.xh_hint":"Astuce : survolez un graphique avec la souris (sur un téléphone, touchez-le ou faites glisser le doigt dessus) – un encadré affiche toutes les valeurs de ce jour. Les termes soulignés en pointillés et les nombres de leurs lignes et colonnes s'expliquent de la même façon.","rx.type":"Type de batterie selon le BMS, tours × modules par tour et la capacité nominale qui en découle (valeur nominale du type × nombre de modules).","rx.soc":"État de charge (SOC) selon le BMS.","rx.soh":"État de santé (SOH) selon le BMS : part estimée de la capacité nominale encore utilisable.","rx.uminmax":"Tension de cellule la plus basse et la plus haute ; en dessous, de quelle cellule il s'agit (p. ex. M2.7 = module 2, cellule 7).","rx.uavdiff":"Moyenne de toutes les tensions de cellule / écart entre la cellule la plus haute et la plus basse.","rx.temps":"Température la plus basse et la plus haute que le BMS mesure dans les modules.","rx.e_in":"Énergie entrée dans la batterie selon le compteur de batterie des paramètres d'énergie de Home Assistant, depuis le mois indiqué.","rx.e_out":"Énergie sortie de la batterie selon le compteur de batterie des paramètres d'énergie de Home Assistant, depuis le mois indiqué.","rx.e_eta":"Déchargé divisé par chargé, avec les mêmes compteurs.","rx.bmu_in":"Énergie entrée dans la batterie selon le compteur du BMU sur toute la durée de vie de la batterie. Mesure trop peu à faible charge.","rx.bmu_out":"Énergie sortie de la batterie selon le compteur du BMU sur toute la durée de vie de la batterie. Mesure trop peu à faible charge.","rx.bmu_eta":"Déchargé divisé par chargé selon les compteurs du BMU, qui mesurent trop peu à faible charge.","rx.bal":"Cellules que le BMS équilibre en ce moment : il décharge à travers des résistances les cellules plus hautes que les autres, pour que toutes soient au même niveau.","rx.fw":"BMU : commande de toute la batterie. BMS : commande de chaque tour.","rx.col_u":"Tension du module : somme de ses tensions de cellule.","rx.col_minmax":"Tension de cellule la plus basse et la plus haute du module.","rx.col_avdiff":"Moyenne des tensions de cellule du module / écart entre la cellule la plus haute et la plus basse.","rx.col_t":"De la température la plus basse à la plus haute du module.","rx.h_day":"Toutes les valeurs de la ligne datent du moment où l'état de charge de ce jour était le plus bas.","rx.h_soc":"État de charge le plus bas du jour.","rx.h_mod":"Module {m} : cellule la plus basse du module par rapport à la médiane de toutes les cellules de la tour, en mV. Jaune à partir de {w} mV en dessous, rouge à partir de {a} mV.","rx.h_lo":"Cellule la plus basse {v} mV sous la médiane de la tour, à l'état de charge le plus bas du jour ({soc}).","rx.h_hi":"Cellule la plus basse {v} mV au-dessus de la médiane de la tour, à l'état de charge le plus bas du jour ({soc}).","rx.h_eq":"Cellule la plus basse exactement sur la médiane de la tour, à l'état de charge le plus bas du jour ({soc}).","rx.h_ok":"Rien de particulier : jaune seulement à partir de {w} mV sous la médiane.","rx.c_cell":"Cellule (p. ex. M2.7 = module 2, cellule 7), les plus faibles d'abord.","rx.c_first":"Médiane au début de la période (nombre de jours dans l'en-tête) : écart de la cellule par rapport à la médiane de la tour.","rx.c_last":"Médiane à la fin de la période (nombre de jours dans l'en-tête) : écart de la cellule par rapport à la médiane de la tour.","rx.c_change":"Dernière valeur moins début. Jaune à partir d'une baisse de 20 mV, rouge à partir de 50 mV : la cellule prend du retard sur la tour.","rx.b_avg":"Combien de minutes par jour chaque cellule du module a été équilibrée en moyenne, sur tous les jours de la période.","rx.b_days":"Part des jours où le BMS a équilibré quelque chose dans ce module.","rx.b_cells":"Les jours avec équilibrage : combien de cellules du module y ont pris part en moyenne.","rx.k_date":"Jour où la mesure s'est terminée.","rx.k_dir":"Chargé de vide à plein ou prélevé de plein à vide.","rx.k_kwh":"Énergie mesurée entre vide et plein ; l'énergie dans le sens opposé est déjà déduite.","rx.k_pct":"Énergie mesurée divisée par la capacité nominale.","rx.k_h":"Durée de la mesure de vide à plein ou de plein à vide.","rx.k_soc":"État de charge selon le BMS au moment où vide ou plein a été détecté. Loin de 1 % ou de 100 %, l'affichage était faux.","rx.k_other":"Énergie dans le sens opposé pendant la mesure – déjà déduite des kWh.","rx.cap_min":"Pour chaque module, la cellule la plus basse moins la médiane de toutes les cellules de la tour. La médiane est la valeur du milieu – une seule cellule faible la déplace à peine.","rx.cap_avg":"Moyenne de toutes les cellules du module moins la médiane de la tour. Si un module entier est plus bas, cela se voit ici ; une seule cellule faible plutôt sous « {k} ».","rx.cap_bal":"Équilibrage : le BMS décharge à travers des résistances les cellules plus hautes que les autres, pour que toutes soient au même niveau.","rx.cap_cap":"Vide : la cellule la plus basse atteint ≈ 2,85 V, le BMS met 1 %. Plein : la cellule la plus haute atteint ≈ 3,65 V, le BMS met 100 %.","rx.cap_jump":"De combien de points de pourcentage le BMS décale son état de charge lorsqu'il détecte vide (rouge) ou plein (vert) – p. ex. de 13 à 1 %. Plus c'est grand, plus l'affichage était faux avant.","rx.trend":"Minimum journalier de la cellule la plus faible par rapport à la médiane, issu des statistiques à long terme de Home Assistant. En pointillés : seuil d'avertissement (jaune) et seuil d'alarme (rouge).","rep.tip_warn":"Jaune : {v} mV ou plus sous la médiane de la tour (seuil d’avertissement)","rep.tip_bad":"Rouge : {v} mV ou plus sous la médiane de la tour (seuil d’alarme)","hist.v_mod":"Modules","hist.v_bal":"Équilibrage","hist.v_cap":"Capacité","hist.bal_intro":"Lors de l'équilibrage, le BMS décharge certaines cellules à travers des résistances pour que toutes soient au même niveau – ce sont les cellules plus hautes que les autres. Pour chaque module, on voit combien de minutes par jour ses cellules ont été équilibrées en moyenne (moyenne glissante sur 7 jours). Un module à peine équilibré alors que les autres le sont beaucoup est plus bas que les autres.","hist.cap_intro":"On mesure l'énergie réellement entrée dans la batterie ou sortie de celle-ci entre vide et plein. Vide : la cellule la plus basse atteint ≈ 2,85 V – le BMS met l'état de charge à 1 %. Plein : la cellule la plus haute atteint ≈ 3,65 V – le BMS le met à 100 %. Ce sont donc la cellule la plus basse et la plus haute qui décident de ce qui est utilisable. À titre de comparaison : la capacité nominale et, en pointillés, l'énergie sortie à la décharge pour 100 % de l'affichage SOC (entre 30 et 95 %) – si l'affichage est juste, elle est proche de la capacité utilisable. Si le BMS se trompe, son état de charge saute aux extrémités (graphique du bas).","hist.mk_fw":"FW","hist.mk_fw_l":"mise à jour du firmware","hist.mk_sn":"SN","hist.mk_sn_l":"numéro de série modifié (module remplacé ?)","hist.mk_err":"!","hist.mk_err_l":"défaut signalé par le BMS","hist.mk_fail":"échouée","hist.mk_own":"marron : repère personnel","hist.mk_ends_u":"traits en bas : vide selon le BMS","hist.mk_ends_o":"traits en haut : plein selon le BMS","hist.mk_u":"vide selon le BMS ({a} → {b} %)","hist.mk_o":"plein selon le BMS ({a} → {b} %)","hist.bal_y":"Équilibrage par cellule (minutes par jour, moyenne glissante sur 7 jours)","hist.bal_tip":"{date} : {name} {v} min par cellule (ce jour-là {d} min)","hist.bal_avg":"Ø minutes par cellule et par jour","hist.bal_days":"Jours avec équilibrage","hist.bal_cells":"Cellules équilibrées (Ø)","hist.bal_low":"Le module {m} est équilibré bien moins souvent que les autres – ses cellules sont plus basses que celles des autres modules.","hist.ix_none":"Pas encore de valeurs – le script d'archive journalière à partir de la version 1.2.0 les calcule pour tous les jours (jusqu'à 25 s par exécution).","hist.cap_l":"chargé vide → plein","hist.cap_v":"prélevé plein → vide","hist.cap_scale":"pour 100 % d'affichage SOC (décharge 30–95 %)","hist.cap_scale_tip":"{date} : {v} kWh pour 100 % de l'affichage SOC (décharge entre 30 et 95 %, moyenne sur 30 jours)","hist.cap_tip":"{date} : {dir} {v} kWh ({p} % de la capacité nominale)","hist.cap_nom":"capacité nominale {v} kWh","hist.cap_last":"Dernière fois {dir} : {v} kWh le {date} – {p} % de la capacité nominale ({n} kWh).","hist.cap_scale_last":"En décharge entre 30 et 95 %, il est sorti récemment ≈ {v} kWh pour 100 % de l'affichage SOC.","hist.cap_thru":"Prélevé sur la période : {v} kWh ≈ {c} cycles complets.","hist.cap_src_wr":"Énergie issue des compteurs de batterie de l'onduleur ({n} jours sur {m}) – selon le BMS, ce serait {p} % de moins.","hist.cap_src_bms":"Énergie selon le BMS (byd_hvs). À faible charge, le BMS peut mesurer un courant trop faible (mesuré sur une HVS 12,8) – les compteurs de batterie de l'onduleur sont plus précis (intégration complémentaire 0.5.0 ou plus).","hist.cap_none":"Pas encore de mesure sur la période : il faut que la batterie soit une fois vide (cellule basse ≤ 2,865 V sous 30 % ou SOC ≤ 2 % – le BMS y met 1 %) puis pleine (cellule haute ≥ 3,64 V ou SOC ≥ 99,5 %) – ou l'inverse – avec des jours d'archive complets entre les deux et presque pas d'énergie dans le sens opposé.","hist.cap_how":"Comment naît une mesure : vider complètement la batterie une fois – de préférence avec un courant faible et régulier (≈ 0,2 C{kw}) jusqu'à ce que le BMS saute à 1 % – puis la charger jusqu'au plein sans interruption, ou l'inverse. Si l'onduleur s'arrête avant, à son état de charge minimal ou à la réserve de secours, il n'y a pas de point « vide » – si vous les abaissez pour cela, rétablissez-les ensuite.","hist.cap_y":"Énergie entre vide et plein (kWh)","hist.jump_y":"Saut de l'état de charge aux extrémités selon le BMS (points de pourcentage)","hist.jump_u":"en bas (vide)","hist.jump_o":"en haut (plein)","hist.jump_tip":"{date} : {kind} {a} → {b} % ({v} points)","hist.jump_last":"Dernière fois vide le {date} : le BMS affichait encore {a} % et l'a mis à {b} % ({v} points ; Ø des cinq derniers {m}).","hist.jump_none":"Aucun saut ni étalonnage fin – ils viennent du journal du BMS (partie bmslog du paquet ou intégration d'accompagnement à partir de 0.3.0).","hist.col_date":"Date","hist.col_dir":"Mesure","hist.col_pct":"de la nominale","hist.col_h":"Durée","hist.col_soc":"SOC selon le BMS","hist.col_other":"Sens opposé (kWh)","rep.bal":"Équilibrage – 365 derniers jours","rep.cap":"Capacité","rep.marks":"Repères","hist.cap_soh":"État de santé selon le BMS (SoH) : {v} % – soit ≈ {k} kWh.","hist.v_cell":"Cellules","hist.cell_intro":"Écart de chaque cellule du module choisi par rapport à la médiane de sa tour à l'état de charge le plus bas de la journée. Par défaut, seulement les jours où l'état de charge est descendu jusqu'à 10 % – seuls ceux-ci sont comparables, car plus l'état de charge est bas, plus les écarts sont grands. En couleur les quatre cellules les plus faibles ; le tableau compare la médiane des 7 premiers et des 7 derniers jours.","hist.cell_y":"Cellule par rapport à la médiane de la tour à l'état de charge le plus bas (mV)","hist.cell_cmp":"jours jusqu'à 10 %","hist.cell_all":"tous les jours","hist.cell_rest":"autres cellules","hist.cell_tip":"{date} : {name} {v} mV (état de charge {soc} %)","hist.cell_first":"début (médiane 7 jours)","hist.cell_last":"dernier (médiane 7 jours)","hist.cell_none_cmp":"Aucun jour de la période où l'état de charge est descendu jusqu'à 10 % – tous les jours sont affichés.","hist.col_cell":"Cellule","hist.cd_none":"Pas encore de valeurs par cellule – le script d'archive journalière à partir de la version 1.3.0 les calcule pour tous les jours (jusqu'à 25 s par exécution).","rep.cells":"Cellules les plus faibles – {name} (jours avec un état de charge jusqu'à 10 %)","hist.zn_tip":{"one":"recharge forcée depuis le réseau","other":"{n} recharges forcées depuis le réseau"},"hist.zn_leg":{"one":"point rouge : {n} recharge forcée sur la période (l'onduleur recharge depuis le réseau sous sa réserve ; d'après les valeurs horaires)","other":"points rouges : {n} recharges forcées sur la période (l'onduleur recharge depuis le réseau sous sa réserve ; d'après les valeurs horaires)"},"rpg.forced":"recharge forcée","rpg.forced_tip":"recharge jusqu'à la réserve {a}–{b} · ~{wh} Wh","bms.v.list":"Liste","bms.v.months":"Mois","bms.m.months":{"one":"{n} mois","other":"{n} mois"},"bms.m.month":"Mois","bms.m.cal":"Calibrage fin","bms.m.rough":"Calibrage grossier","bms.m.ju":"Saut en bas (nombre · moy. points)","bms.m.jo":"Saut en haut (nombre · moy. points)","bms.m.bal":"Équilibrage moy. min par cellule et jour","bms.m.err":"Défauts","bms.m.fw":"Firmware (jours)","bms.m.on":"Mises sous tension","bms.m.none":"Pas encore d'événements dans le journal BMS.","bms.m.note":"Par mois sur tout le journal BMS : calibrages fins, sauts de l'état de charge aux extrémités, défauts, mises à jour du firmware et mises sous tension. L'équilibrage vient de l'archive journalière (moyenne sur tous les modules), car le journal BMS ne fournit les événements d'équilibrage que pour les {d} derniers jours.","pop.bilanz":"Bilan","pop.bilanz_t":"Bilan batterie","pop.steuerung":"Pilotage","pop.steuerung_t":"Pilotage batterie","card.name":"Cellules de batterie (BYD HVS/HVM)","card.desc":"Toutes les cellules d'une batterie BYD (1 à 3 tours) par module, avec écart, équilibrage et historique sur 24 h","tw.link":"Liaison {v} V","tw.link_tip":"Tension sur la liaison (sortie de la tour vers l'onduleur)","tw.cut":"déconnectée","tw.cut_tip":"La liaison de cette tour n'a presque pas de tension, une autre tour oui : la tour est déconnectée du bus (p. ex. pleine ou une cellule trop haute) et ne charge ni ne décharge en ce moment.","rpg.tsoc":"Tour {t}","ed.title":"Titre","ed.title_h":"vide = type et taille de la batterie","ed.watch":"Cellules surveillées","ed.watch_h":"nombre = cellule de la tour 1, sinon M1.15, T2.M1.15 ou T2.47","ed.trend":"Tendance de la cellule la plus faible","ed.entity":"Capteur","ed.days":"Jours","ed.warn_mv":"Jaune à partir de (sous la médiane)","ed.alarm_mv":"Rouge à partir de (sous la médiane)","ed.scale":"Échelle","ed.minmax":"Min/max par cellule","ed.balancing_style":"Afficher l'équilibrage en","ed.start_h":"Échelle, min/max et équilibrage sont des valeurs de départ – modifiables par appareil en bas de la carte","ed.soc_estimate":"Estimer le SOC du module","ed.balance_gain":"Équilibrage par module (expérimental)","ed.balance_gain_h":"Uniquement avec le capteur « Balancing caught up » de l'intégration compagnon 1.2.0 ou plus – désactivé par défaut, il faut l'activer dans HA.","ed.replay":"Barre de lecture","ed.info":"Infos batterie","ed.more":"Autres réglages","ed.language":"Langue","ed.lang_auto":"comme Home Assistant","ed.totals":"Compteurs pour « entrée / sortie »","ed.totals_h":"Réglages énergie : toutes les statistiques à long terme ; BMU : compteurs de la batterie","ed.tot_energy":"Réglages énergie","ed.tot_bmu":"BMU de la batterie","ed.power_positive":"Puissance positive en","ed.pw_discharge":"décharge (comme byd_hvs)","ed.pw_charge":"charge","ed.history_days":"Jours dans l'historique HA","ed.history_h":"durée de conservation du recorder (10 par défaut)","ed.prefix":"Début des ID d'entité","ed.prefix_h":"byd par défaut","ed.yaml":"« {key} » ne se règle que dans l'éditeur de code","hist.fine_leg":"étalonnage fin (affiché − cible)","hist.fine_tip":"{date} : étalonnage fin – affiché {a} %, cible {b} % ({v} points)","hist.fine_rest":"rattrapage terminé à {a} % (cible {b} %)","hist.fine_low":"vide malgré tout en moins de 24 h : {a} → {b} %","hist.fine_last":"Dernier étalonnage fin le {date} : affiché {a} % · cible {b} % ({v} points ; Ø des cinq derniers {m}).","hist.fine_note":"Étalonnage fin : à faible courant, le BMS réestime l'état de charge (cible) et en rapproche lentement l'affichage. Plus signifie, comme pour « en bas » : il affichait plus qu'il n'y avait. Une indication, pas une mesure de la capacité – la cible n'est pas toujours juste ; parfois « vide » suit quand même dans la journée.","hist.jump_y2":"Saut aux extrémités et écart lors de l'étalonnage fin selon le BMS (points de pourcentage)","kpi.eta_bad_sub":"vérifier les statistiques","kpi.eta_young_sub":"pas encore assez de données","kpi.eta_bad_tip":"Plus de sortie que d'entrée : {o} kWh déchargés mais seulement {c} kWh chargés (depuis {d}) – la batterie ne peut pas fournir autant, même si elle était pleine au départ. En général, il manque une partie des statistiques à long terme ou un compteur a été remplacé. Vérifier sous Paramètres → Outils → Statistiques (anciennes versions : Outils de développement → Statistiques).","kpi.eta_young_tip":"{o} kWh déchargés et {c} kWh chargés (depuis {d}) : la batterie était chargée au début des statistiques. Le rendement ne devient parlant qu'après d'autres charges.","kpi.tot_meter":"Index des capteurs : {c} / {o} kWh, {eta} %","kpi.eta_months":"Mois où il est sorti plus qu'entré – plus qu'une batterie pleine ne peut fournir : {list}.","kpi.eta_months_ok":"Les statistiques à long terme y sont fausses, le rendement est donc incertain – sans ces mois, environ {eta}. Vérifier sous Paramètres → Outils → Statistiques (anciennes versions : Outils de développement → Statistiques).","ver.pkg":"Paquet {v}","ver.stale":"Le paquet {neu} est installé, mais ce navigateur exécute encore {alt} depuis son cache. La nouvelle version vient d'être récupérée : rechargez la page. Si « Infos batterie » affiche encore {alt} ensuite : Ctrl+F5 (Mac : Cmd+Maj+R, Safari : Option+Cmd+R), sinon videz le cache du navigateur ; dans l'application compagnon « Reset frontend cache ».","bms.p.14":"14 jours","hist.cell_first_n":"début (médiane {d})","hist.cell_last_n":"dernier (médiane {d})","hist.cell_first_none":"début","hist.cell_short":"Seulement {n} jours dans la période – le tableau compare donc le début et la fin (médiane : {d}).","hist.cell_one":"Un seul jour dans la période – rien à comparer pour l'instant.","ml.lbl":"Retard","ml.even":"à égalité","ml.learn":"apprend {n}/{min}","ml.wait":"en attente","ml.old":"trop ancien","ml.unk":"inconnu","ml.tip":"Expérimental – capteur « Module lag » de l'intégration compagnon.","ml.tip_val":"Retard par rapport à la médiane des modules de sa tour : {v} (≈ {p} % de la capacité d'une cellule, marge ±{sp} Ah ; + = moins chargé, − = plus).","ml.tip_meas":"Mesuré le {d} pendant la charge, à la marche vers 3,34 V ({a} A), la tension de cellule corrigée de courant × résistance apprise par cellule.","ml.tip_calc":"Dernière mesure le {d} ({mw}), depuis calculé avec les minutes d'équilibrage – la marge grandit donc chaque jour.","ml.tip_learn":"Apprend encore la résistance par cellule à partir des sauts de courant : {n} sur {min}. Ensuite, mesure à la prochaine charge passant par environ 60 % à {a} A au plus.","ml.tip_wait":"Résistance par cellule apprise ({n} sauts). Attend une charge passant par environ 60 % à {a} A au plus.","ml.tip_old":"La dernière mesure ({d}) date de plus de 6 semaines – pas de valeur jusqu'à la prochaine mesure lors d'une charge passant par environ 60 % à {a} A au plus.","ml.tip_unk":"Après une interruption des données de plus de 2 heures, l'état est inconnu – jusqu'à la prochaine mesure.","ml.why_strom":"La dernière charge passant par la marche dépassait {a} A – la mesure n'y est pas vérifiée.","ml.why_zellen":"Lors de la dernière charge, trop peu de cellules ont franchi la marche proprement.","ml.none":"en suspens","ml.run":"calcul …","ml.err":"erreur","ml.nodata":"pas de données","ml.tip_first":"Aucun passage encore : le premier démarre environ 3 minutes après l'activation du capteur ou un redémarrage de Home Assistant et lit jusqu'à 10 jours dans l'enregistreur.","ml.tip_run":"Calcul en cours. Le premier passage lit jusqu'à 10 jours dans l'enregistreur et peut prendre quelques minutes.","ml.tip_err":"Le dernier passage ({d}) a échoué : {f}. Nouvel essai dans une heure, détails dans le journal de Home Assistant.","ml.tip_nomod":"L'enregistreur ne contient aucun capteur de module de byd_hvs (sensor.byd_tower_…_module_…) – désactivés ou exclus de l'enregistreur ? Dernier passage : {d}.","ml.tip_nocell":"Tour {t} ignorée : au moins un module n'avait pas de valeurs de cellules dans l'enregistreur au cours de la dernière heure. Nouvel essai dans une heure (dernier passage : {d}).","ml.tip_none":"Dernier passage {d} : pas encore de résultat pour ce module. Prochain passage dans une heure.","dk.ml":"Retard (exp.)","dk.ml_meas":"mesuré {d}","dk.ml_calc":"calculé depuis {d}","ed.module_lag":"Retard par module (expérimental)","ed.module_lag_h":"Uniquement avec le capteur « Module lag » de l'intégration compagnon 1.3.0 ou plus – désactivé par défaut ; il ne commence à apprendre qu'une fois activé (toutes les heures, depuis l'enregistreur).","pk.btn":"Paquet","pk.title":"Paquet","pk.tip":"Toutes les cartes et intégrations du paquet avec leur version – pour le dépannage","pk.dot":"Quelque chose ne va pas – détails dans la fenêtre","pk.wait_all":"Vérification …","pk.wait":"vérification …","pk.sum_ok":"Tout est en ordre : aucune carte ancienne ou chargée deux fois, intégrations configurées.","pk.sum_warn":{"one":"1 point ne va pas – détails ci-dessous en orange.","other":"{n} points ne vont pas – détails ci-dessous en orange."},"pk.sec_cards":"Cartes","pk.sec_ints":"Intégrations","pk.sec_env":"Environnement","pk.h_card":"Carte · contenu","pk.h_browser":"Navigateur","pk.h_server":"Serveur","pk.h_status":"État","pk.h_int":"Intégration · contenu","pk.h_ver":"Version","pk.need_self":"cette carte","pk.need_btn":"bouton « {b} »","pk.need_req":"nécessaire","pk.need_log":"pour journal BMS et historique","pk.v_unk":"inconnue","pk.st_ok":"à jour","pk.st_old":"ancienne – rechargez la page","pk.st_diff":"différente du serveur – rechargez la page","pk.st_off":"non incluse","pk.st_miss":"manquante – le bouton en a besoin","pk.st_dup":"chargée plusieurs fois ({v}), la première s'exécute – vérifiez les ressources : n'ajoutez le paquet qu'une fois","pk.st_unk":"active, n'indique pas de version (avant le paquet 1.55.0)","pk.st_run":"active","pk.bp_na":"vérifiable uniquement avec le pilotage batterie","pk.bp_admin":"vérifiable uniquement en tant qu'administrateur","pk.bp_err":"liste indisponible","pk.bp_none":"aucun dans Home Assistant","pk.bp_ok":"{n} dans Home Assistant, tous à jour","pk.bp_old":"{n} dans Home Assistant, {o} anciens – pilotage batterie : « Mettre à jour les blueprints »","pk.ist_ok":"configurée","pk.ist_none":"non installée","pk.ist_nosetup":"installée, non configurée","pk.ist_noent":"chargée, mais sans entités","pk.ist_upd":"{v} disponible","pk.i_byd":"fournit les données des cellules","pk.i_log":"journal BMS, archive journalière, intervalle d'interrogation","pk.i_fbm":"2.0 : journal BMS, archive journalière et pilotage","pk.e_ha":"Home Assistant","pk.e_view":"Affichage","pk.e_load":"Cartes chargées via","pk.e_loader":"fichier de chargement ({p})","pk.e_both":{"one":"fichier de chargement ({p}) et 1 ressource séparée","other":"fichier de chargement ({p}) et {n} ressources séparées"},"pk.e_single":{"one":"1 ressource séparée ({p})","other":"{n} ressources séparées ({p})"},"pk.e_bat":"Batterie","pk.e_admin":"administrateur","pk.e_user":"pas administrateur","pk.e_app":"app Companion","pk.copy":"Copier pour le dépannage","pk.copied":"Copié ✓","pk.copy_fail":"Copie impossible","pk.reload":"Recharger la page","pk.copy_note":"Sans numéro de série, adresses, noms ni ID d'entités – publiable tel quel sur un forum.","pk.n.akku-zellen":"Cellules de batterie","pk.n.akku-steuerung":"Pilotage batterie","pk.n.akku-bilanz":"Bilan batterie","pk.n.pv-auswertung-neo":"Analyse PV Neo","pk.n.pv-statistik":"Statistiques PV","pk.n.mppt-heatmap":"Carte de chaleur MPPT","pk.n.sonnen-vorschau":"Prévisions solaires","pk.n.reiter":"Onglets","pk.n.byd-akku-dashboard":"Tableau de bord « Batterie BYD »","pk.n.daten-import":"Import de données","pk.n.blueprints":"Blueprints","pk.d.akku-zellen":"Cellules par module, écart, équilibrage, historique et rapport","pk.d.akku-steuerung":"Automatique, charge depuis le réseau, décharge, fonctions et configuration","pk.d.akku-bilanz":"Ce que rapporte la batterie (€), historique, convient-elle à l'installation","pk.d.pv-auswertung-neo":"Nouvel aspect : flux d'énergie, jours, mois, batterie et onglets","pk.d.pv-statistik":"Production, consommation et économies : jour, mois, année","pk.d.mppt-heatmap":"Rendement horaire par string","pk.d.sonnen-vorschau":"Rendement solaire des prochains jours, meilleur moment pour les appareils","pk.d.reiter":"Plusieurs cartes avec des onglets pour basculer","pk.d.byd-akku-dashboard":"Batterie, analyse PV et pilotage dans une seule vue","pk.d.daten-import":"Reprendre d'anciennes données de BYD-Logger et Solar.web","pk.d.blueprints":"Modèles pour les automatisations du pilotage batterie","ed.paket":"Bouton « Paquet »"},
  "es":{"title":"Celdas de batería","title.towers":{"one":"{n} torre","other":"{n} torres"},"no_data":"sin datos","tower":"Torre {t}","src.battery":"batería","soc.val":"SOC {soc} %","msg.no_cells":"No hay datos de celdas – ¿está configurada la integración byd_hvs con «Agrupar módulos» (aggregate_modules)?","msg.expected":" Se esperan sensores como {id}.","msg.silent":"No hay datos de celdas: los sensores de byd_hvs existen, pero ahora no entregan nada. ¿Está accesible la batería? Tras reiniciar Home Assistant tarda unos minutos.","msg.no_byd":"No hay datos de celdas: la integración byd_hvs no está configurada. Instálala y añádela en Ajustes → Dispositivos y servicios.","msg.no_modules":"No hay datos de celdas: byd_hvs está configurada, pero faltan sensores como {id} o están desactivados. Activa «Agrupar módulos» (aggregate_modules) en las opciones de byd_hvs.","msg.open_byd":"Abrir byd_hvs","msg.error":"Error al crear la tarjeta.","kpi.soc":"SOC","kpi.power":"Potencia","kpi.voltage":"Tensión","kpi.spread":"Δ celdas","kpi.min":"celda mínima","kpi.max":"celda máxima","kpi.temp":"Temperatura","kpi.soh":"Salud (SoH)","kpi.energy":"entra / sale (kWh)","kpi.eta":"Eficiencia","kpi.since":"desde {d}","kpi.tot_src":"Contadores de batería de los ajustes de energía desde {d}","kpi.tot_bmu":"BMU de la batería: {c} / {o} kWh, {eta} % – mide demasiado poco con carga baja","kpi.total":"total","kpi.day_today":"hoy","kpi.day_yesterday":"ayer","kpi.day_tip":"Arriba: entra / sale el {day} (estadísticas de Home Assistant). Debajo: total.","kpi.tot_bmu_life":"Total: contadores del BMU durante toda la vida de la batería – miden de menos con poca carga.","kpi.tot_bmu_only":"Contadores de la BMU durante toda la vida de la batería – no es un valor diario. El panel de Energía muestra los valores diarios en cuanto la batería está añadida en los ajustes de energía.","pw.idle":"en reposo","pw.charge":"cargando {p}","pw.discharge":"descargando {p}","watch.label":"Observadas:","watch.cell":"Celda {name}","trend.title_short":"Tendencia de la celda más débil (mínimo diario)","trend.collecting":"Recopilando desde hoy – en unos días aparecerá aquí la evolución.","trend.title":"Tendencia de la celda más débil (mínimo diario, mV respecto a la mediana)","trend.now":"ahora {v} mV","trend.point":"{date}: {v} mV – toque para reproducir el día","mod.name":"Módulo {m}","mod.name_tower":"Torre {t} · Módulo {m}","mod.tip":"Toque para ver detalles: {name}","mi.sum":{"one":"Tensión del módulo = suma de {n} celda.","other":"Tensión del módulo = suma de las {n} celdas."},"mi.soc_src":" SOC {soc} del BMS ({src}) – BYD no proporciona SOC por módulo.","mi.est":" Estimado ≈ {v} %: {why}.","mi.est_none":" Estimación: {why}.","mg.lbl":"Equilibrado","mg.per":"30 d","mg.exp":"exp.","mg.tip":"Experimental – sensor «Balancing caught up» de la integración complementaria. En 30 días este módulo ha recuperado {v30} respecto a la mediana de su torre gracias al equilibrado (7 días: {v7}, 90 días: {v90}; contados: {d} días, a fecha de {bis}). Calculado a partir de los minutos de equilibrado del archivo diario × {ma} mA, no es una medición: no dice dónde está el módulo. + = recuperado, − = más equilibrado que la mediana.","est.rest_only":"solo en reposo (mín. 10 min sin carga/descarga)","est.rest_unknown":"reposo no detectable","est.flat":"entre el 10 y el 95 % la tensión en reposo de las celdas LFP es demasiado plana","est.calc":"{soc} % del BMS {sign} {d} mV ÷ {k} mV/% (tensión en reposo, solo significativa en los extremos)","cell.tip":"{name} (celda {n}): {v} V · {dev} mV respecto a la mediana","cell.tip_tower":"{name} (torre {t}, celda {n}): {v} V · {dev} mV respecto a la mediana","cell.bal":" · en balanceo","tw.bal":"{n} en balanceo","tw.no_bal":"sin balanceo","bal.show_as":"Mostrar balanceo como","bal.dots":"Puntos","bal.bars":"Barras","bal.count":{"one":"{n} celda en balanceo","other":"{n} celdas en balanceo"},"bal.none":"sin balanceo activo","bal.unknown":"Balanceo desconocido (sensor desactivado)","bal.unknown_tip":"En byd_hvs, el sensor «Tower 1 Balancing Status» está desactivado por defecto – actívelo en Dispositivos y servicios","leg.normal":"normal","leg.lower":"≥ {mv} mV por debajo","leg.median":"— Mediana {v} V","age.none":"Actualizado –","age.s":"Actualizado hace {n} s","age.min":"Actualizado hace {n} min","age.replay":"Reproducción {t}","guide.warn":"{v} V límite de aviso","guide.brake":"{v} V inicio del freno de carga","scale.title":"Escala de las barras de celdas","scale.btn":"⇕ Escala: {label}","scale.auto":"Auto","scale.day":"Día","scale.day_range":"Día {lo}–{hi} V","scale.custom":"Manual","scale.lo":"Límite inferior de la escala","scale.hi":"Límite superior de la escala","scale.hint_auto":"Desde justo debajo de la celda más baja hasta justo encima de la más alta: muestra las diferencias más pequeñas, pero salta con los valores.","scale.hint_day":"Fija en la celda más baja y la más alta del día reproducido – durante la reproducción no salta nada.","scale.hint_day_wait":"Se aplica en cuanto se reproduce un día arriba; hasta entonces, como Auto.","scale.hint_fixed":"Fija: muestra dónde se encuentra la batería en términos absolutos. Las diferencias inferiores a unos 10 mV solo se aprecian entonces por los colores.","poll.btn":"⏱ Consulta","poll.btn_cur":"⏱ Consulta cada {s} s","poll.label":"Consultar la batería cada","poll.min_tip":"La integración BYD permite como mínimo {min} s","poll.busy":"cambiando …","poll.cur":"actualmente cada {s} s","poll.hint":"Más corto = más preciso, pero más carga para el controlador de la batería. Si funciona a la vez un logger, con intervalos cortos se interfieren más; por debajo de {min} s no es posible. Los ajustes de byd_hvs no se modifican.","dlg.prev":"módulo anterior","dlg.next":"módulo siguiente","dlg.close":"Cerrar","dlg.cells":"Celdas","dlg.hist24":"Historial 24 h","dlg.hist_day":"Historial {day}","dlg.last24":"Últimas 24 h","dlg.pick_time":"Elegir momento","dlg.now_btn":"Ahora","dlg.grid":"Resumen de celdas","dlg.grid_hint":"tocar = resaltar en el historial","dlg.temps":"Temperaturas","dlg.live":"ahora","dlg.at":"A las {time}","dlg.at_soc":"A las {time} · SOC {soc} %","dlg.no_cells":"No hay datos de celdas para este módulo – el sensor {id} no proporciona nada en este momento.","dlg.median":"Mediana {v} V","dlg.median_tower":"Mediana de la torre {v} V","dlg.sel_hint":"Toque una celda para ver detalles","dlg.sel_ext":" · 24 h: mín. {min} V ({tmin}), máx. {max} V ({tmax})","dlg.sensors":{"one":"{n} sensor","other":"{n} sensores"},"dk.avg":"Ø tensión","dk.vs_all":"vs. mediana global","dk.vs_tower":"vs. mediana de la torre","dk.delta":"Δ en el módulo","dk.bal":"Balanceo","dk.bal_n":{"one":"{n} celda","other":"{n} celdas"},"dk.bal_none":"ninguno","dk.mod_v":"Tensión del módulo","dk.soc":"SOC (BMS)","dk.soc_tip":"del BMS ({src}) – BYD no proporciona SOC por módulo","dk.soc_est":"SOC estimado","dk.mg":"Equilibrado 30 d (exp.)","dk.mg_sub":"7 d {v7} · 90 d {v90}","dcell.tip":"{name}: {v} V · {dev} mV respecto a la mediana","hist.loading":"Cargando historial …","hist.err":"Historial no disponible","hist.empty":"Aún no hay historial guardado – HA recopila los valores en cada consulta.","line.watch":"observada","line.weakest":"más débil","line.selected":"seleccionada","leg.all":"todas las celdas","leg.med":"Mediana","leg.med_tower":"Mediana de la torre","leg.since":"desde las {time}","rp.play":"Reproducir un día","rp.pause":"Pausa","rp.prev":"Día anterior","rp.next":"Día siguiente","rp.live":"En directo","rp.slider":"Momento del día","rp.hint":"Elija un día y reprodúzcalo – las celdas, los indicadores y la vista detallada muestran entonces el momento elegido.","rp.today":"Hoy","rp.yesterday":"Ayer","rp.today_tip":"hoy hasta ahora","rp.chip_tip":"Dispersión hasta {sp} mV · celda más baja {lo} V","rp.cal":"Calendario: todos los días del archivo","rp.loading":"cargando {day} …","rp.no_data":"No hay valores de celdas para {day}.","rp.err_load":"No se pudo cargar el día","cal.prev":"Mes anterior","cal.next":"Mes siguiente","cal.tip":"Dispersión hasta {sp} mV · celda más baja {lo} V · estado de carga {a}–{b} %","cal.ok":"Dispersión < 200 mV","cal.ha":"solo historial de HA","mm.title":"Mín./máx. por celda","mm.off":"Apagado","mm.today":"Hoy","mm.24h":"24 h","mm.reset":"Desde el reinicio","mm.reset_btn":"Reiniciar ahora","mm.hint":"Rojo hasta el valor mínimo, amarillo hasta el valor actual, verde hasta el valor máximo del periodo.","mm.lo":"Mínimo","mm.cur":"ahora","mm.hi":"Máximo","mm.p_today":"Mín./máx. desde medianoche","mm.p_24h":"Mín./máx. de las últimas 24 h","mm.p_reset":"Mín./máx. desde {when}","mm.p_replay":"Mín./máx. del día reproducido","mm.loading":"Cargando mín./máx.…","cell.mm":" · mínimo {lo} V · máximo {hi} V","bms.btn":"Registro BMS","bms.title":"Registro de eventos del BMS","bms.loading":"cargando …","bms.missing":"Todavía no hay lista de eventos ({url}). Se crea en cuanto la integración complementaria haya leído el registro BMS por primera vez.","bms.count":"{n} eventos · estado {t}","bms.cal_last":"Última calibración fina del SOC: {t} ({soc}) · {n} en 30 días","bms.fault_last":"Último fallo: {t}","bms.no_fault":"Ningún fallo en el registro","bms.clock_ahead":"El reloj de la batería adelanta {d}","bms.clock_behind":"El reloj de la batería atrasa {d}","bms.run":"Última lectura: {t}","bms.f.all":"Todos","bms.f.cal":"Calibración","bms.f.chg":"Carga/descarga","bms.f.bal":"Equilibrado","bms.f.err":"Fallos","bms.f.sys":"Sistema","bms.p.7":"7 días","bms.p.30":"30 días","bms.p.90":"90 días","bms.p.all":"Todo","bms.p_note":"Antes de los últimos {d} días la lista solo contiene calibraciones finas, fallos, encendidos/apagados y firmware.","bms.more":"Mostrar {n} más","bms.none":"No hay eventos en esta selección.","bms.raw":"Datos en bruto","bms.offset":"hora corregida en {d} (reloj de la batería)","bms.note":"Horas en hora local. Las entradas de los últimos días están corregidas según el desfase del reloj de la batería; las más antiguas están en la hora de la batería. Toque una entrada para ver los datos en bruto. Calibración fina: el estado de carga no salta. «mostrado» es el estado de carga del BMS (número entero), «objetivo» el valor según la tensión de las celdas. Después, el BMS ajusta la indicación paso a paso. El «resto» al final de una calibración quedó pendiente.","bms.soc":"SOC {v} %","bms.soc_cal":"mostrado {a} % · objetivo {b} %","bms.soc_cal_rest":"mostrado {a} % · objetivo {b} % (resto)","bms.soc_jump":"SOC {a} → {b} %","bms.clock_set":"reloj ajustado a {t}","bms.warn":"Aviso {n}: {w}","bms.fault":"Palabra de fallo {v}","bms.nr_u":"celda más alta n.º {a} · más baja n.º {b}","bms.nr_t":"sensor más caliente n.º {a} · más frío n.º {b}","bms.nr_mod":"{n} (módulo {m})","poll.off":"Apagado","poll.cur_off":"apagado – se aplica el intervalo de byd_hvs","poll.no_logger":"El intervalo de consulta lo ajusta la integración complementaria «BYD HVS/HVM Logger». Sin ella se aplica el intervalo de las opciones de byd_hvs.","poll.open_opts":"Abrir opciones de byd_hvs","info.btn":"Info batería","info.title":"Info batería","info.total":"Total","info.bms":"BMS {t}","info.serial":"Número de serie","info.type":"Tipo","info.type_val":"{type} · {t} × {m} módulos · {kwh} kWh","info.soc":"SOC","info.soh":"SOH","info.u_int":"Tensión (interna)","info.u_link":"Tensión (enlace)","info.current":"Corriente","info.power":"Potencia de carga/descarga","info.uminmax":"Umín / Umáx","info.uavdiff":"Umed / Udif","info.temps":"Tmín / Tmáx","info.t_bat":"Temperatura batería","info.charged":"total cargado","info.discharged":"total descargado","info.eta":"Rendimiento","info.src_since":"ajustes de energía, desde {d}","info.src_energy":"ajustes de energía","info.bmu_charged":"total cargado (BMU)","info.bmu_discharged":"total descargado (BMU)","info.bmu_eta":"Rendimiento (BMU)","info.bal":"Celdas en equilibrado","info.fw":"Firmware BMU / BMS","info.pt":"Tabla de parámetros (PT)","info.state":"Estado","info.inverter":"Inversor","info.modules":"Módulos","info.mod":"Módulo","info.col_u":"U","info.col_minmax":"Umín / Umáx (V)","info.col_avdiff":"Umed / Udif","info.col_t":"T","info.col_bal":"Equil.","info.col_soc":"SOC","info.copy":"Copiar como texto","info.copied":"copiado ✓","info.soc_tip":"El SOC por módulo es solo una estimación – en reposo y por debajo del 10 % o por encima del 95 %; en medio la tensión LFP es demasiado plana.","info.no_logger":"No se encuentra la integración complementaria «BYD HVS/HVM Logger»: sin ella no hay botón Registro BMS ni historial. Instálala y añádela en Ajustes → Dispositivos y servicios. Si no aparece allí, reinicia Home Assistant una vez.","info.no_logger_link":"Guía","info.no_bal":"El sensor {id} falta o está desactivado (desactivado por defecto en byd_hvs). Sin él la tarjeta no muestra qué celdas se están equilibrando. Actívalo entre las entidades de byd_hvs, uno por torre.","bms.read_off":"Lectura desactivada (integración complementaria)","bms.next":"Próxima lectura {t} (cada {h} h)","bms.reading":"Lectura en curso desde las {t}","bms.next_soon":"en breve","bms.read_recent":"iniciada hace {m} min – por debajo de 2 h no suele haber nada nuevo","bms.read_now":"Leer ahora","bms.read_started":"Lectura iniciada – las nuevas entradas aparecen en unos minutos.","bms.read_failed":"Lectura no posible","rpg.power":"Potencia (− = carga)","rpg.tip":"Toca o arrastra para elegir la hora","rpg.aria":"Gráfico diario de potencia, estado de carga y balanceo","info.retro":"Añadir un módulo …","rf.title":"Añadir o sustituir un módulo","rf.rule":"BYD: añadir un módulo nuevo solo cuando la batería esté entre el 25 y el 35 %. Todos los módulos de una torre deben diferir como máximo un 5 %; los módulos nuevos llegan con un 30 % aprox. Si no, puede haber pérdida temporal de capacidad y saltos del SOC. Vale también al sustituir un módulo.","rf.src":"Fuente: BYD Battery-Box Premium HVS/HVM Service Guideline V1.5, apartados 2.7 y 3.2.","rf.tower":"Torre","rf.target":"SOC objetivo","rf.target_hint":"Valor de la tabla de tu manual BYD (tensión del módulo nuevo → SOC); si no, 30 %. Ventana: objetivo ± 5 %.","rf.meas":"Módulo nuevo, medido (opcional)","rf.meas_hint":"Tensión del módulo nuevo medida con multímetro – solo para comparar","rf.ready":"Listo para montar – {tower} está al {soc} % (ventana {lo}–{hi} %)","rf.down":"Aún no listo: {tower} está al {soc} % – descargar al {ziel} %{kwh}","rf.up":"Aún no listo: {tower} está al {soc} % – cargar al {ziel} %{kwh}","rf.kwh":" (≈ {kwh} kWh)","rf.nosoc":"SOC no legible","rf.c_soc":"SOC {tower}","rf.c_soc_val":"{soc} % · objetivo {ziel} % ({lo}–{hi} %)","rf.c_state":"Estado","rf.st_rest":"en reposo – tensiones comparables","rf.st_short":"en reposo desde hace poco – tensiones comparables tras 10 min","rf.st_flow":"{pw} – tensiones comparables solo tras 10 min en reposo","rf.unknown":"desconocido","rf.c_full":"Última carga completa","rf.full_now":"llena ahora mismo","rf.full_today":"hoy, {time}","rf.full_ago":{"one":"hace {n} día ({date})","other":"hace {n} días ({date})"},"rf.full_none":"no en los últimos {n} días","rf.full_tip":"Cargar antes una vez al 100 %: así el SOC del BMS es más exacto.","rf.c_mods":"Módulos entre sí","rf.c_mods_val":"{lo}–{hi} V por celda (diferencia {d} mV)","rf.new_row":"nuevo (medido)","rf.col_u":"Tensión","rf.col_avg":"Ø por celda","rf.col_d":"vs Ø torre","rf.meas_warn":"La tensión medida difiere claramente de los módulos existentes: revisar la medición y el SOC.","rf.meas_note":"Las tensiones son solo una comprobación: entre el 10 y el 95 % la tensión en reposo de las LFP es muy plana y los multímetros suelen tener una tolerancia del 0,5 % o más. Lo decisivo es el SOC. Las tensiones solo son comparables en reposo.","rf.steps_h":"Cómo hacerlo","rf.s1":"Unos días antes, cargar una vez al 100 %.","rf.s2":"Llevar al objetivo: con «Llevar al objetivo y mantener» (Fronius GEN24), con el control de batería («Descargar» o «Cargar de la red» con SOC objetivo) o esperar a que el consumo de la casa vacíe la batería.","rf.s3":"Cuando aquí ponga «Listo para montar»: montaje según el manual BYD, mejor por el instalador. Después ajustar el número de módulos en BYD Be Connect (según BYD tras cada cambio del número de módulos).","rf.s4":"Después comprobar en esta tarjeta si las celdas del módulo nuevo encajan con las demás y cargar la batería una vez al 100 %. La evolución se ve en «Historial e informe».","rf.ready_out":"Dentro de la ventana objetivo ({lo}–{hi} %), pero fuera de 25–35 %: BYD indica 25–35 %. Montar así solo si tu manual BYD da este valor. ({tower}: {soc} %)","rf.ctl_h":"Llevar al objetivo y mantener (Fronius GEN24)","rf.ctl_info_down":"El consumo de la casa descarga la batería hasta el {ziel} % (≈ {kwh} kWh – unas horas según el consumo); después la reserva de emergencia la mantiene ahí. La carga (FV y red) queda bloqueada hasta la hora elegida.","rf.ctl_info_up":"Carga de la red hasta el {ziel} % (≈ {kwh} kWh, potencia del control de batería); después la reserva de emergencia mantiene el nivel y la carga queda bloqueada hasta la hora elegida.","rf.ctl_info_ok":"Mantiene la batería al {ziel} %: reserva de emergencia hacia abajo, bloqueo de carga hacia arriba – hasta la hora elegida.","rf.ctl_until":"Mantener hasta","rf.ctl_start":"Iniciar …","rf.ctl_confirm":"¿Iniciar carga y mantenimiento con bloqueo de carga – objetivo {ziel} %, hasta {until}? El bloqueo de carga es un ajuste Modbus: si Home Assistant falla, la carga sigue bloqueada. En un apagón el inversor solo libera la descarga. Aún no probado en una instalación real: haz antes la prueba de la guía.","rf.ctl_until_bad":"«Mantener hasta» debe estar al menos 5 minutos en el futuro.","rf.ctl_yes":"Sí, iniciar","rf.ctl_no":"Cancelar","rf.ctl_busy_btn":"Iniciando …","rf.ctl_run":"En marcha – objetivo {ziel} %, mantiene hasta {until}.","rf.ctl_ph_charge":"Cargando de la red hasta el {ziel} %; después se bloqueará la carga.","rf.ctl_ph_block":"✓ Carga bloqueada (FV y red); hacia abajo mantiene la reserva de emergencia.","rf.ctl_ph_leak":"Atención: la batería carga pese al bloqueo; al parecer el bloqueo no funciona en este inversor.","rf.ctl_ph_wait":"Aplicando el bloqueo de carga …","rf.ctl_stop":"Terminar","rf.ctl_busy":"Carga y mantenimiento ya está en marcha sin bloqueo de carga (hasta {until}); termínalo primero en el control de batería.","rf.ctl_stale":"El bloqueo de carga de la última ejecución sigue activo; la automatización «bloqueo de carga» lo quitará enseguida.","rf.ctl_admin":"Solo los administradores pueden iniciar y terminar.","rf.ctl_multi":"El control usa el SOC de toda la batería, no solo de la torre elegida.","rf.ctl_err":"No iniciado: {e}","rf.ctl_not_set":"El objetivo, «mantener hasta» o el bloqueo de carga no llegaron a Home Assistant.","rf.ctl_ph_stuck":"El bloqueo de carga no actúa desde hace 3 minutos: ¿está configurada y activa la automatización «bloqueo de carga» (fronius_akku_ladesperre)? Mientras tanto la FV puede cargar la batería.","info.hist":"Historial e informe …","hist.title":"Historial e informe","hist.intro":"Distancia de cada módulo a la mediana de su torre en el SOC más bajo de cada día: ahí se ven los módulos y celdas débiles. Un módulo nuevo o sustituido debería igualarse a los demás tras el montaje.","hist.kind_min":"celda más baja","hist.kind_avg":"Ø módulo","hist.days":{"one":"{n} día","other":"{n} días"},"hist.all":"todo","hist.no_logger":"El historial necesita el archivo diario (integración complementaria «BYD HVS/HVM Logger» 0.4.0 o posterior – o archiv/akku_archiv.py).","hist.no_data":"Aún no hay valores por módulo en el archivo. Se crean a partir de la próxima noche (script de archivo desde la versión 1.1.0); los días anteriores se calculan poco a poco.","hist.no_range":"No hay valores en este periodo.","hist.y_min":"celda más baja del módulo frente a la mediana de la torre (mV)","hist.y_avg":"media de las celdas del módulo frente a la mediana de la torre (mV)","hist.tip":"{date}: {name} {v} mV (SOC {soc} %)","hist.count":{"one":"{n} día","other":"{n} días"},"hist.first":"inicio","hist.last":"último","hist.change":"cambio","hist.rep_h":"Informe de estado","hist.rep_text":"Para el instalador o BYD: valores actuales, módulos, historial por módulo, celdas más débiles, equilibrado, capacidad, tendencia de la celda más débil y registro del BMS en un solo archivo. Ábrelo en el navegador e imprímelo como PDF.","hist.rep_dl":"Descargar informe (HTML)","rep.title":"Informe de estado de la batería","rep.created":"Creado el {t}","rep.now":"Valores actuales","rep.hist":"Módulos en el SOC más bajo del día","rep.hist_min":"Celda más baja por módulo frente a la mediana de la torre (mV)","rep.hist_avg":"Media de las celdas del módulo frente a la mediana de la torre (mV)","rep.table":"Valores de los últimos {n} días: celda más baja por módulo frente a la mediana (mV)","rep.day":"Día","rep.soc":"SOC","rep.trend_val":"El {da}: {a} mV, el {db}: {b} mV.","rep.bms":"Registro de eventos BMS","rep.errors":"Errores (últimos {n} días)","rep.no_errors":"ninguno","rep.footer":"Creado con HA BYD HVS/HVM Logger (tarjeta de celdas {v}). Valores del BMS a través de la integración byd_hvs; valores por módulo en el momento del SOC más bajo del día (archivo diario).","rep.xh_hint":"Consejo: pasa el ratón sobre un gráfico (en el móvil, tócalo o desliza el dedo por encima): un recuadro muestra todos los valores de ese día. Los términos subrayados con puntos y los números de sus filas y columnas se explican igual.","rx.type":"Tipo de batería según el BMS, torres × módulos por torre y la capacidad nominal resultante (valor nominal del tipo × número de módulos).","rx.soc":"Estado de carga (SOC) según el BMS.","rx.soh":"Estado de salud (SOH) según el BMS: parte estimada de la capacidad nominal que aún se puede usar.","rx.uminmax":"Tensión de celda más baja y más alta; debajo, de qué celda se trata (p. ej. M2.7 = módulo 2, celda 7).","rx.uavdiff":"Media de todas las tensiones de celda / diferencia entre la celda más alta y la más baja.","rx.temps":"Temperatura más baja y más alta que mide el BMS en los módulos.","rx.e_in":"Energía que entró en la batería según el contador de batería de los ajustes de energía de Home Assistant, desde el mes indicado.","rx.e_out":"Energía que salió de la batería según el contador de batería de los ajustes de energía de Home Assistant, desde el mes indicado.","rx.e_eta":"Descargado dividido entre cargado, con los mismos contadores.","rx.bmu_in":"Energía que entró en la batería según el contador del BMU durante toda la vida de la batería. Mide de menos con poca carga.","rx.bmu_out":"Energía que salió de la batería según el contador del BMU durante toda la vida de la batería. Mide de menos con poca carga.","rx.bmu_eta":"Descargado dividido entre cargado según los contadores del BMU, que miden de menos con poca carga.","rx.bal":"Celdas que el BMS está equilibrando ahora: descarga a través de resistencias las celdas que están más altas que el resto, para que todas estén al mismo nivel.","rx.fw":"BMU: control de toda la batería. BMS: control de cada torre.","rx.col_u":"Tensión del módulo: suma de sus tensiones de celda.","rx.col_minmax":"Tensión de celda más baja y más alta del módulo.","rx.col_avdiff":"Media de las tensiones de celda del módulo / diferencia entre la celda más alta y la más baja.","rx.col_t":"De la temperatura más baja a la más alta del módulo.","rx.h_day":"Todos los valores de la fila son del momento con el estado de carga más bajo de ese día.","rx.h_soc":"Estado de carga más bajo del día.","rx.h_mod":"Módulo {m}: celda más baja del módulo frente a la mediana de todas las celdas de la torre, en mV. Amarillo desde {w} mV por debajo, rojo desde {a} mV.","rx.h_lo":"Celda más baja {v} mV por debajo de la mediana de la torre, en el estado de carga más bajo del día ({soc}).","rx.h_hi":"Celda más baja {v} mV por encima de la mediana de la torre, en el estado de carga más bajo del día ({soc}).","rx.h_eq":"Celda más baja justo en la mediana de la torre, en el estado de carga más bajo del día ({soc}).","rx.h_ok":"Sin anomalías: amarillo solo desde {w} mV por debajo de la mediana.","rx.c_cell":"Celda (p. ej. M2.7 = módulo 2, celda 7), primero las más débiles.","rx.c_first":"Mediana al inicio del periodo (número de días en el encabezado): distancia de la celda a la mediana de la torre.","rx.c_last":"Mediana al final del periodo (número de días en el encabezado): distancia de la celda a la mediana de la torre.","rx.c_change":"Último valor menos inicio. Amarillo desde una bajada de 20 mV, rojo desde 50 mV: la celda se queda atrás respecto a la torre.","rx.b_avg":"Cuántos minutos al día se equilibró de media cada celda del módulo, en todos los días del periodo.","rx.b_days":"Parte de los días en que el BMS equilibró algo en este módulo.","rx.b_cells":"En los días con equilibrado: cuántas celdas del módulo participaron de media.","rx.k_date":"Día en que terminó la medición.","rx.k_dir":"Cargada de vacía a llena o extraída de llena a vacía.","rx.k_kwh":"Energía medida entre vacía y llena; la energía en dirección contraria ya está descontada.","rx.k_pct":"Energía medida dividida entre la capacidad nominal.","rx.k_h":"Cuánto duró la medición de vacía a llena o de llena a vacía.","rx.k_soc":"Estado de carga según el BMS cuando se detectó vacía o llena. Si está lejos del 1 % o del 100 %, la indicación era errónea.","rx.k_other":"Energía en dirección contraria durante la medición: ya descontada en los kWh.","rx.cap_min":"Para cada módulo, la celda más baja menos la mediana de todas las celdas de la torre. La mediana es el valor central: una sola celda débil apenas la mueve.","rx.cap_avg":"Media de todas las celdas del módulo menos la mediana de la torre. Si todo un módulo está más bajo, se ve aquí; una sola celda débil más bien en «{k}».","rx.cap_bal":"Equilibrado: el BMS descarga a través de resistencias las celdas que están más altas que el resto, para que todas estén al mismo nivel.","rx.cap_cap":"Vacía: la celda más baja llega a ≈ 2,85 V, el BMS pone el 1 %. Llena: la celda más alta llega a ≈ 3,65 V, el BMS pone el 100 %.","rx.cap_jump":"Cuántos puntos porcentuales desplaza el BMS su estado de carga cuando detecta vacía (rojo) o llena (verde), p. ej. de 13 a 1 %. Cuanto mayor, más errónea era antes la indicación.","rx.trend":"Mínimo diario de la celda más débil frente a la mediana, de las estadísticas a largo plazo de Home Assistant. Discontinuas: umbral de aviso (amarillo) y umbral de alarma (rojo).","rep.tip_warn":"Amarillo: {v} mV o más por debajo de la mediana de la torre (umbral de aviso)","rep.tip_bad":"Rojo: {v} mV o más por debajo de la mediana de la torre (umbral de alarma)","hist.v_mod":"Módulos","hist.v_bal":"Equilibrado","hist.v_cap":"Capacidad","hist.bal_intro":"Al equilibrar, el BMS descarga celdas individuales a través de resistencias para que todas estén al mismo nivel – son las celdas que están más altas que el resto. Para cada módulo se muestra cuántos minutos al día se equilibraron sus celdas de media (media móvil de 7 días). Un módulo que apenas se equilibra mientras los demás se equilibran mucho está más bajo que el resto.","hist.cap_intro":"Se mide la energía que realmente entró en la batería o salió de ella entre vacía y llena. Vacía: la celda más baja llega a ≈ 2,85 V – el BMS pone el estado de carga en 1 %. Llena: la celda más alta llega a ≈ 3,65 V – el BMS lo pone en 100 %. Así, la celda más baja y la más alta deciden lo que es utilizable. Para comparar: la capacidad nominal y, a trazos, la energía que salió al descargar por cada 100 % de la indicación SOC (entre 30 y 95 %) – si la indicación es correcta, está cerca de la capacidad utilizable. Si el BMS se equivoca, su estado de carga salta en los extremos (gráfico inferior).","hist.mk_fw":"FW","hist.mk_fw_l":"actualización de firmware","hist.mk_sn":"SN","hist.mk_sn_l":"número de serie cambiado (¿módulo sustituido?)","hist.mk_err":"!","hist.mk_err_l":"fallo según el BMS","hist.mk_fail":"fallida","hist.mk_own":"marrón: marca propia","hist.mk_ends_u":"trazos abajo: vacía según el BMS","hist.mk_ends_o":"trazos arriba: llena según el BMS","hist.mk_u":"vacía según el BMS ({a} → {b} %)","hist.mk_o":"llena según el BMS ({a} → {b} %)","hist.bal_y":"Equilibrado por celda (minutos al día, media móvil de 7 días)","hist.bal_tip":"{date}: {name} {v} min por celda (ese día {d} min)","hist.bal_avg":"Ø minutos por celda y día","hist.bal_days":"Días con equilibrado","hist.bal_cells":"Celdas equilibradas (Ø)","hist.bal_low":"El módulo {m} se equilibra mucho menos que los demás – sus celdas están más bajas que las de los otros módulos.","hist.ix_none":"Aún no hay valores – el script del archivo diario a partir de la versión 1.2.0 los calcula para todos los días (hasta 25 s por ejecución).","hist.cap_l":"cargada vacía → llena","hist.cap_v":"extraída llena → vacía","hist.cap_scale":"por 100 % de indicación SOC (descarga 30–95 %)","hist.cap_scale_tip":"{date}: {v} kWh por 100 % de la indicación SOC (descarga entre 30 y 95 %, media de 30 días)","hist.cap_tip":"{date}: {dir} {v} kWh ({p} % de la capacidad nominal)","hist.cap_nom":"capacidad nominal {v} kWh","hist.cap_last":"Última vez {dir}: {v} kWh el {date} – {p} % de la capacidad nominal ({n} kWh).","hist.cap_scale_last":"Al descargar entre 30 y 95 %, salieron últimamente ≈ {v} kWh por 100 % de la indicación SOC.","hist.cap_thru":"Extraído en el periodo: {v} kWh ≈ {c} ciclos completos.","hist.cap_src_wr":"Energía de los contadores de batería del inversor ({n} de {m} días) – según el BMS sería un {p} % menos.","hist.cap_src_bms":"Energía según el BMS (byd_hvs). Con poca carga, el BMS puede medir una corriente demasiado baja (medido en una HVS 12,8) – los contadores de batería del inversor son más precisos (integración complementaria 0.5.0 o posterior).","hist.cap_none":"Aún no hay medición en el periodo: hace falta que la batería esté una vez vacía (celda mínima ≤ 2,865 V por debajo del 30 % o SOC ≤ 2 % – ahí el BMS pone 1 %) y después llena (celda máxima ≥ 3,64 V o SOC ≥ 99,5 %) – o al revés – con días de archivo completos entre medias y casi nada de energía en la dirección contraria.","hist.cap_how":"Cómo surge una medición: descargar la batería por completo una vez – mejor con una corriente pequeña y constante (≈ 0,2 C{kw}) hasta que el BMS salte al 1 % – y después cargarla hasta llena sin interrupción, o al revés. Si el inversor se detiene antes en su estado de carga mínimo o en la reserva de emergencia, no hay punto «vacía» – si se bajan para ello, conviene restablecerlos después.","hist.cap_y":"Energía entre vacía y llena (kWh)","hist.jump_y":"Salto del estado de carga en los extremos según el BMS (puntos porcentuales)","hist.jump_u":"abajo (vacía)","hist.jump_o":"arriba (llena)","hist.jump_tip":"{date}: {kind} {a} → {b} % ({v} puntos)","hist.jump_last":"Última vez vacía el {date}: el BMS aún mostraba {a} % y lo puso en {b} % ({v} puntos; Ø de los cinco últimos {m}).","hist.jump_none":"No hay saltos ni calibraciones finas – vienen del registro del BMS (parte bmslog del paquete o integración complementaria desde 0.3.0).","hist.col_date":"Fecha","hist.col_dir":"Medición","hist.col_pct":"de la nominal","hist.col_h":"Duración","hist.col_soc":"SOC según el BMS","hist.col_other":"Dirección contraria (kWh)","rep.bal":"Equilibrado – últimos 365 días","rep.cap":"Capacidad","rep.marks":"Marcas","hist.cap_soh":"Estado de salud según el BMS (SoH): {v} % – serían ≈ {k} kWh.","hist.v_cell":"Celdas","hist.cell_intro":"Distancia de cada celda del módulo elegido a la mediana de su torre en el estado de carga más bajo del día. Por defecto solo los días en que el estado de carga bajó hasta el 10 % – solo esos son comparables, porque cuanto más bajo el estado de carga, mayores las distancias. En color las cuatro celdas más débiles; la tabla compara la mediana de los primeros y de los últimos 7 días.","hist.cell_y":"Celda frente a la mediana de la torre en el estado de carga más bajo (mV)","hist.cell_cmp":"días hasta el 10 %","hist.cell_all":"todos los días","hist.cell_rest":"otras celdas","hist.cell_tip":"{date}: {name} {v} mV (estado de carga {soc} %)","hist.cell_first":"inicio (mediana 7 días)","hist.cell_last":"último (mediana 7 días)","hist.cell_none_cmp":"En el periodo no hay días en que el estado de carga bajara hasta el 10 % – se muestran todos los días.","hist.col_cell":"Celda","hist.cd_none":"Aún no hay valores por celda – el script del archivo diario a partir de la versión 1.3.0 los calcula para todos los días (hasta 25 s por ejecución).","rep.cells":"Celdas más débiles – {name} (días con estado de carga hasta el 10 %)","hist.zn_tip":{"one":"recarga forzada desde la red","other":"{n} recargas forzadas desde la red"},"hist.zn_leg":{"one":"punto rojo: {n} recarga forzada en el periodo (el inversor recarga desde la red por debajo de su reserva; de valores horarios)","other":"puntos rojos: {n} recargas forzadas en el periodo (el inversor recarga desde la red por debajo de su reserva; de valores horarios)"},"rpg.forced":"recarga forzada","rpg.forced_tip":"recarga hasta la reserva {a}–{b} · ~{wh} Wh","bms.v.list":"Lista","bms.v.months":"Meses","bms.m.months":{"one":"{n} mes","other":"{n} meses"},"bms.m.month":"Mes","bms.m.cal":"Calibración fina","bms.m.rough":"Calibración aproximada","bms.m.ju":"Salto abajo (número · media puntos)","bms.m.jo":"Salto arriba (número · media puntos)","bms.m.bal":"Equilibrado media min por celda y día","bms.m.err":"Fallos","bms.m.fw":"Firmware (días)","bms.m.on":"Encendidos","bms.m.none":"Todavía no hay eventos en el registro BMS.","bms.m.note":"Por mes de todo el registro BMS: calibraciones finas, saltos del estado de carga en los extremos, fallos, actualizaciones de firmware y encendidos. El equilibrado viene del archivo diario (media de todos los módulos), porque el registro BMS solo da eventos de equilibrado de los últimos {d} días.","pop.bilanz":"Balance","pop.bilanz_t":"Balance de la batería","pop.steuerung":"Control","pop.steuerung_t":"Control de batería","card.name":"Celdas de batería (BYD HVS/HVM)","card.desc":"Todas las celdas de una batería BYD (1–3 torres) por módulo, con desviación, equilibrado e historial de 24 h","tw.link":"Enlace {v} V","tw.link_tip":"Tensión en el enlace (salida de la torre hacia el inversor)","tw.cut":"desconectada","tw.cut_tip":"El enlace de esta torre casi no tiene tensión y otra torre sí: la torre está desconectada del bus (p. ej. llena o una celda demasiado alta) y ahora no carga ni descarga.","rpg.tsoc":"Torre {t}","ed.title":"Título","ed.title_h":"vacío = tipo y tamaño de la batería","ed.watch":"Celdas observadas","ed.watch_h":"número = celda de la torre 1, si no M1.15, T2.M1.15 o T2.47","ed.trend":"Tendencia de la celda más débil","ed.entity":"Sensor","ed.days":"Días","ed.warn_mv":"Amarillo desde (bajo la mediana)","ed.alarm_mv":"Rojo desde (bajo la mediana)","ed.scale":"Escala","ed.minmax":"Mín/máx por celda","ed.balancing_style":"Mostrar balanceo como","ed.start_h":"Escala, mín/máx y balanceo son valores iniciales – cambiables por dispositivo abajo en la tarjeta","ed.soc_estimate":"Estimar SOC del módulo","ed.balance_gain":"Equilibrado por módulo (experimental)","ed.balance_gain_h":"Solo con el sensor «Balancing caught up» de la integración complementaria 1.2.0 o posterior – viene desactivado y hay que activarlo en HA.","ed.replay":"Barra de reproducción","ed.info":"Info de la batería","ed.more":"Más ajustes","ed.language":"Idioma","ed.lang_auto":"como Home Assistant","ed.totals":"Contadores para «entra / sale»","ed.totals_h":"Ajustes de energía: toda la estadística a largo plazo; BMU: contadores de la batería","ed.tot_energy":"Ajustes de energía","ed.tot_bmu":"BMU de la batería","ed.power_positive":"Potencia positiva al","ed.pw_discharge":"descargar (como byd_hvs)","ed.pw_charge":"cargar","ed.history_days":"Días en el historial de HA","ed.history_h":"cuánto guarda el recorder (10 por defecto)","ed.prefix":"Inicio de los ID de entidad","ed.prefix_h":"por defecto byd","ed.yaml":"«{key}» solo se puede ajustar en el editor de código","hist.fine_leg":"calibración fina (mostrado − objetivo)","hist.fine_tip":"{date}: calibración fina – mostrado {a} %, objetivo {b} % ({v} puntos)","hist.fine_rest":"el ajuste terminó en {a} % (objetivo {b} %)","hist.fine_low":"en 24 h vacía de todos modos: {a} → {b} %","hist.fine_last":"Última calibración fina el {date}: mostrado {a} % · objetivo {b} % ({v} puntos; Ø de las cinco últimas {m}).","hist.fine_note":"Calibración fina: con corriente baja el BMS vuelve a estimar el estado de carga (objetivo) y acerca la indicación poco a poco. Más significa, como en «abajo»: mostraba más de lo que había. Una pista, no una medición de la capacidad: el objetivo no siempre acierta; a veces en un día llega igualmente «vacía».","hist.jump_y2":"Salto en los extremos y desviación en la calibración fina según el BMS (puntos porcentuales)","kpi.eta_bad_sub":"revisar estadísticas","kpi.eta_young_sub":"aún pocos datos","kpi.eta_bad_tip":"Más salida que entrada: {o} kWh descargados pero solo {c} kWh cargados (desde {d}) – la batería no puede entregar tanto, aunque estuviera llena al principio. Normalmente falta una parte de las estadísticas a largo plazo o se cambió un contador. Revisar en Configuración → Herramientas → Estadísticas (versiones anteriores: Herramientas para desarrolladores → Estadísticas).","kpi.eta_young_tip":"{o} kWh descargados y {c} kWh cargados (desde {d}): la batería estaba cargada al empezar las estadísticas. El rendimiento solo es significativo tras más cargas.","kpi.tot_meter":"Lectura de los sensores: {c} / {o} kWh, {eta} %","kpi.eta_months":"Meses en los que salió más de lo que entró – más de lo que puede dar una batería llena: {list}.","kpi.eta_months_ok":"Ahí las estadísticas a largo plazo no son correctas, por eso el rendimiento es incierto – sin estos meses, aprox. {eta}. Revisar en Configuración → Herramientas → Estadísticas (versiones anteriores: Herramientas para desarrolladores → Estadísticas).","ver.pkg":"Paquete {v}","ver.stale":"Está instalado el paquete {neu}, pero este navegador aún ejecuta {alt} desde su caché. La nueva versión ya se ha descargado: recarga la página. Si «Info batería» sigue mostrando {alt}: Ctrl+F5 (Mac: Cmd+Mayús+R, Safari: Option+Cmd+R); si no, vacía la caché del navegador; en la app companion «Reset frontend cache».","bms.p.14":"14 días","hist.cell_first_n":"inicio (mediana {d})","hist.cell_last_n":"último (mediana {d})","hist.cell_first_none":"inicio","hist.cell_short":"Solo hay {n} días en el periodo – por eso la tabla compara el inicio y el final (mediana: {d}).","hist.cell_one":"Solo hay un día en el periodo – todavía no hay nada que comparar.","ml.lbl":"Retraso","ml.even":"a la par","ml.learn":"aprende {n}/{min}","ml.wait":"esperando","ml.old":"demasiado antiguo","ml.unk":"desconocido","ml.tip":"Experimental – sensor «Module lag» de la integración complementaria.","ml.tip_val":"Retraso respecto a la mediana de los módulos de su torre: {v} (≈ {p} % de la capacidad de la celda, margen ±{sp} Ah; + = menos cargado, − = más).","ml.tip_meas":"Medido el {d} al cargar, en el escalón de unos 3,34 V ({a} A), con la tensión de celda corregida por corriente × resistencia aprendida por celda.","ml.tip_calc":"Última medición el {d} ({mw}); desde entonces calculado con los minutos de equilibrado, por eso el margen crece cada día.","ml.tip_learn":"Aún aprende la resistencia por celda a partir de saltos de corriente: {n} de {min}. Después mide en la próxima carga que pase por un 60 % aprox. con {a} A como máximo.","ml.tip_wait":"Resistencia por celda aprendida ({n} saltos). Espera una carga que pase por un 60 % aprox. con {a} A como máximo.","ml.tip_old":"La última medición ({d}) tiene más de 6 semanas: sin valor hasta la próxima medición en una carga que pase por un 60 % aprox. con {a} A como máximo.","ml.tip_unk":"Tras un hueco de más de 2 horas en los datos, el estado es desconocido hasta la próxima medición.","ml.why_strom":"La última carga por el escalón superó {a} A: ahí la medición no está comprobada.","ml.why_zellen":"En la última carga demasiado pocas celdas cruzaron el escalón limpiamente.","ml.none":"pendiente","ml.run":"calculando …","ml.err":"error","ml.nodata":"sin datos","ml.tip_first":"Aún no hay ninguna pasada: la primera empieza unos 3 minutos después de activar el sensor o de reiniciar Home Assistant y lee hasta 10 días del registrador.","ml.tip_run":"Calculando ahora. La primera pasada lee hasta 10 días del registrador y puede tardar unos minutos.","ml.tip_err":"La última pasada ({d}) ha fallado: {f}. Nuevo intento dentro de una hora; más detalles en el registro de Home Assistant.","ml.tip_nomod":"En el registrador no hay sensores de módulo de byd_hvs (sensor.byd_tower_…_module_…): ¿desactivados o excluidos del registrador? Última pasada: {d}.","ml.tip_nocell":"Torre {t} omitida: al menos un módulo no tuvo valores de celdas en el registrador en la última hora. Nuevo intento dentro de una hora (última pasada: {d}).","ml.tip_none":"Última pasada {d}: aún no hay resultado para este módulo. Próxima pasada dentro de una hora.","dk.ml":"Retraso (exp.)","dk.ml_meas":"medido {d}","dk.ml_calc":"calculado desde {d}","ed.module_lag":"Retraso por módulo (experimental)","ed.module_lag_h":"Solo con el sensor «Module lag» de la integración complementaria 1.3.0 o posterior: viene desactivado y solo empieza a aprender tras activarlo (cada hora, desde el registrador).","pk.btn":"Paquete","pk.title":"Paquete","pk.tip":"Todas las tarjetas e integraciones del paquete con su versión – para buscar fallos","pk.dot":"Algo no cuadra – detalles en la ventana","pk.wait_all":"Comprobando …","pk.wait":"comprobando …","pk.sum_ok":"Todo en orden: ninguna tarjeta antigua ni cargada dos veces, integraciones configuradas.","pk.sum_warn":{"one":"1 punto no cuadra – detalles abajo en naranja.","other":"{n} puntos no cuadran – detalles abajo en naranja."},"pk.sec_cards":"Tarjetas","pk.sec_ints":"Integraciones","pk.sec_env":"Entorno","pk.h_card":"Tarjeta · contenido","pk.h_browser":"Navegador","pk.h_server":"Servidor","pk.h_status":"Estado","pk.h_int":"Integración · contenido","pk.h_ver":"Versión","pk.need_self":"esta tarjeta","pk.need_btn":"botón «{b}»","pk.need_req":"necesaria","pk.need_log":"para registro BMS e historial","pk.v_unk":"desconocida","pk.st_ok":"actual","pk.st_old":"antigua – recarga la página","pk.st_diff":"distinta del servidor – recarga la página","pk.st_off":"no incluida","pk.st_miss":"falta – el botón la necesita","pk.st_dup":"cargada varias veces ({v}), se ejecuta la primera – revisa los recursos: añade el paquete solo una vez","pk.st_unk":"activa, no indica versión (antes del paquete 1.55.0)","pk.st_run":"activa","pk.bp_na":"solo se puede comprobar con el control de batería","pk.bp_admin":"solo se puede comprobar como administrador","pk.bp_err":"lista no disponible","pk.bp_none":"ninguno en Home Assistant","pk.bp_ok":"{n} en Home Assistant, todos actuales","pk.bp_old":"{n} en Home Assistant, {o} antiguos – control de batería: «Actualizar blueprints»","pk.ist_ok":"configurada","pk.ist_none":"no instalada","pk.ist_nosetup":"instalada, no configurada","pk.ist_noent":"cargada, pero sin entidades","pk.ist_upd":"{v} disponible","pk.i_byd":"proporciona los datos de las celdas","pk.i_log":"registro BMS, archivo diario, intervalo de consulta","pk.i_fbm":"2.0: registro BMS, archivo diario y control","pk.e_ha":"Home Assistant","pk.e_view":"Vista","pk.e_load":"Tarjetas cargadas mediante","pk.e_loader":"archivo de carga ({p})","pk.e_both":{"one":"archivo de carga ({p}) y 1 recurso suelto","other":"archivo de carga ({p}) y {n} recursos sueltos"},"pk.e_single":{"one":"1 recurso suelto ({p})","other":"{n} recursos sueltos ({p})"},"pk.e_bat":"Batería","pk.e_admin":"administrador","pk.e_user":"no administrador","pk.e_app":"app Companion","pk.copy":"Copiar para buscar fallos","pk.copied":"Copiado ✓","pk.copy_fail":"No se puede copiar","pk.reload":"Recargar página","pk.copy_note":"Sin número de serie, direcciones, nombres ni ID de entidades – se puede publicar así en un foro.","pk.n.akku-zellen":"Celdas de batería","pk.n.akku-steuerung":"Control de batería","pk.n.akku-bilanz":"Balance de la batería","pk.n.pv-auswertung-neo":"Análisis FV Neo","pk.n.pv-statistik":"Estadísticas FV","pk.n.mppt-heatmap":"Mapa de calor MPPT","pk.n.sonnen-vorschau":"Previsión solar","pk.n.reiter":"Pestañas","pk.n.byd-akku-dashboard":"Panel «Batería BYD»","pk.n.daten-import":"Importación de datos","pk.n.blueprints":"Blueprints","pk.d.akku-zellen":"Celdas por módulo, desviación, equilibrado, historial e informe","pk.d.akku-steuerung":"Automático, cargar de la red, descargar, funciones y configuración","pk.d.akku-bilanz":"Lo que aporta la batería (€), su historia, encaja con la instalación","pk.d.pv-auswertung-neo":"Nuevo aspecto: flujo de energía, días, meses, batería y pestañas","pk.d.pv-statistik":"Producción, consumo y ahorro: día, mes, año","pk.d.mppt-heatmap":"Rendimiento horario por string","pk.d.sonnen-vorschau":"Rendimiento solar de los próximos días, mejor momento para los aparatos","pk.d.reiter":"Varias tarjetas con pestañas para cambiar","pk.d.byd-akku-dashboard":"Batería, análisis FV y control en una sola vista","pk.d.daten-import":"Importar datos antiguos de BYD-Logger y Solar.web","pk.d.blueprints":"Plantillas para las automatizaciones del control de batería","ed.paket":"Botón «Paquete»"},
  "pt":{"title":"Células da bateria","title.towers":{"one":"{n} torre","other":"{n} torres"},"no_data":"sem dados","tower":"Torre {t}","src.battery":"bateria","soc.val":"SOC {soc} %","msg.no_cells":"Sem dados das células – a integração byd_hvs está configurada com «Agregar módulos» (aggregate_modules)?","msg.expected":" São esperados sensores como {id}.","msg.silent":"Sem dados das células: os sensores da byd_hvs existem, mas de momento não fornecem nada. A bateria está acessível? Após reiniciar o Home Assistant demora alguns minutos.","msg.no_byd":"Sem dados das células: a integração byd_hvs não está configurada. Instale-a e adicione-a em Definições → Dispositivos e serviços.","msg.no_modules":"Sem dados das células: a byd_hvs está configurada, mas sensores como {id} faltam ou estão desativados. Ative «Agregar módulos» (aggregate_modules) nas opções da byd_hvs.","msg.open_byd":"Abrir byd_hvs","msg.error":"Erro ao criar o cartão.","kpi.soc":"SOC","kpi.power":"Potência","kpi.voltage":"Tensão","kpi.spread":"Δ células","kpi.min":"célula mínima","kpi.max":"célula máxima","kpi.temp":"Temperatura","kpi.soh":"Saúde (SoH)","kpi.energy":"entra / sai (kWh)","kpi.eta":"Rendimento","kpi.since":"desde {d}","kpi.tot_src":"Contadores da bateria das definições de energia desde {d}","kpi.tot_bmu":"BMU da bateria: {c} / {o} kWh, {eta} % – mede de menos com carga baixa","kpi.total":"total","kpi.day_today":"hoje","kpi.day_yesterday":"ontem","kpi.day_tip":"Em cima: entra / sai em {day} (estatísticas do Home Assistant). Em baixo: total.","kpi.tot_bmu_life":"Total: contadores do BMU durante toda a vida da bateria – medem de menos com pouca carga.","kpi.tot_bmu_only":"Contadores da BMU ao longo de toda a vida da bateria – não é um valor diário. O painel de Energia mostra os valores diários assim que a bateria estiver adicionada nas definições de energia.","pw.idle":"em repouso","pw.charge":"carrega {p}","pw.discharge":"descarrega {p}","watch.label":"Observadas:","watch.cell":"Célula {name}","trend.title_short":"Tendência da célula mais fraca (mínimo diário)","trend.collecting":"A recolher a partir de hoje – daqui a alguns dias aparece aqui a evolução.","trend.title":"Tendência da célula mais fraca (mínimo diário, mV em relação à mediana)","trend.now":"agora {v} mV","trend.point":"{date}: {v} mV – toque para reproduzir o dia","mod.name":"Módulo {m}","mod.name_tower":"Torre {t} · Módulo {m}","mod.tip":"Toque para ver detalhes: {name}","mi.sum":{"one":"Tensão do módulo = soma de {n} célula.","other":"Tensão do módulo = soma das {n} células."},"mi.soc_src":" SOC {soc} do BMS ({src}) – a BYD não fornece SOC por módulo.","mi.est":" Estimado ≈ {v} %: {why}.","mi.est_none":" Estimativa: {why}.","mg.lbl":"Equilíbrio","mg.per":"30 d","mg.exp":"exp.","mg.tip":"Experimental – sensor «Balancing caught up» da integração complementar. Em 30 dias este módulo recuperou {v30} em relação à mediana da sua torre graças ao equilíbrio (7 dias: {v7}, 90 dias: {v90}; contados: {d} dias, à data de {bis}). Calculado a partir dos minutos de equilíbrio no arquivo diário × {ma} mA, não é uma medição – não diz onde o módulo está. + = recuperado, − = mais equilibrado do que a mediana.","est.rest_only":"só em repouso (pelo menos 10 min sem carga/descarga)","est.rest_unknown":"repouso não detetável","est.flat":"entre 10 e 95 % a tensão em repouso das células LFP é demasiado plana","est.calc":"{soc} % do BMS {sign} {d} mV ÷ {k} mV/% (tensão em repouso, só significativa nos extremos)","cell.tip":"{name} (célula {n}): {v} V · {dev} mV em relação à mediana","cell.tip_tower":"{name} (torre {t}, célula {n}): {v} V · {dev} mV em relação à mediana","cell.bal":" · em balanceamento","tw.bal":"{n} em balanceamento","tw.no_bal":"sem balanceamento","bal.show_as":"Mostrar balanceamento como","bal.dots":"Pontos","bal.bars":"Barras","bal.count":{"one":"{n} célula em balanceamento","other":"{n} células em balanceamento"},"bal.none":"nenhum balanceamento ativo","bal.unknown":"Balanceamento desconhecido (sensor desligado)","bal.unknown_tip":"Na byd_hvs, o sensor «Tower 1 Balancing Status» está desativado por predefinição – ative-o em Dispositivos e serviços","leg.normal":"normal","leg.lower":"≥ {mv} mV abaixo","leg.median":"— Mediana {v} V","age.none":"Atualizado –","age.s":"Atualizado há {n} s","age.min":"Atualizado há {n} min","age.replay":"Reprodução {t}","guide.warn":"{v} V limite de aviso","guide.brake":"{v} V início do travão de carga","scale.title":"Escala das barras das células","scale.btn":"⇕ Escala: {label}","scale.auto":"Auto","scale.day":"Dia","scale.day_range":"Dia {lo}–{hi} V","scale.custom":"Manual","scale.lo":"Limite inferior da escala","scale.hi":"Limite superior da escala","scale.hint_auto":"Desde pouco abaixo da célula mais baixa até pouco acima da mais alta: mostra as diferenças mais pequenas, mas salta com os valores.","scale.hint_day":"Fixa na célula mais baixa e na mais alta do dia reproduzido – durante a reprodução nada salta.","scale.hint_day_wait":"Aplica-se assim que um dia for reproduzido acima; até lá, como Auto.","scale.hint_fixed":"Fixa: mostra onde a bateria se encontra em termos absolutos. Diferenças abaixo de cerca de 10 mV passam então a ver-se apenas pelas cores.","poll.btn":"⏱ Consulta","poll.btn_cur":"⏱ Consulta a cada {s} s","poll.label":"Consultar a bateria a cada","poll.min_tip":"A integração BYD permite no mínimo {min} s","poll.busy":"a alterar …","poll.cur":"atualmente a cada {s} s","poll.hint":"Mais curto = mais preciso, mas mais carga no controlador da bateria. Se correr um logger em paralelo, com intervalos curtos interferem mais; abaixo de {min} s não é possível. As definições do byd_hvs ficam inalteradas.","dlg.prev":"módulo anterior","dlg.next":"módulo seguinte","dlg.close":"Fechar","dlg.cells":"Células","dlg.hist24":"Histórico 24 h","dlg.hist_day":"Histórico {day}","dlg.last24":"Últimas 24 h","dlg.pick_time":"Escolher momento","dlg.now_btn":"Agora","dlg.grid":"Visão geral das células","dlg.grid_hint":"tocar = realçar no histórico","dlg.temps":"Temperaturas","dlg.live":"agora","dlg.at":"Às {time}","dlg.at_soc":"Às {time} · SOC {soc} %","dlg.no_cells":"Sem dados das células para este módulo – o sensor {id} não está a fornecer nada neste momento.","dlg.median":"Mediana {v} V","dlg.median_tower":"Mediana da torre {v} V","dlg.sel_hint":"Toque numa célula para ver detalhes","dlg.sel_ext":" · 24 h: mín. {min} V ({tmin}), máx. {max} V ({tmax})","dlg.sensors":{"one":"{n} sensor","other":"{n} sensores"},"dk.avg":"Ø tensão","dk.vs_all":"vs. mediana global","dk.vs_tower":"vs. mediana da torre","dk.delta":"Δ no módulo","dk.bal":"Balanceamento","dk.bal_n":{"one":"{n} célula","other":"{n} células"},"dk.bal_none":"nenhum","dk.mod_v":"Tensão do módulo","dk.soc":"SOC (BMS)","dk.soc_tip":"do BMS ({src}) – a BYD não fornece SOC por módulo","dk.soc_est":"SOC estimado","dk.mg":"Equilíbrio 30 d (exp.)","dk.mg_sub":"7 d {v7} · 90 d {v90}","dcell.tip":"{name}: {v} V · {dev} mV em relação à mediana","hist.loading":"A carregar histórico …","hist.err":"Histórico indisponível","hist.empty":"Ainda não há histórico guardado – o HA recolhe os valores em cada consulta.","line.watch":"observada","line.weakest":"mais fraca","line.selected":"selecionada","leg.all":"todas as células","leg.med":"Mediana","leg.med_tower":"Mediana da torre","leg.since":"desde as {time}","rp.play":"Reproduzir um dia","rp.pause":"Pausa","rp.prev":"Dia anterior","rp.next":"Dia seguinte","rp.live":"Em direto","rp.slider":"Momento do dia","rp.hint":"Escolha um dia e reproduza-o – as células, os indicadores e a vista detalhada mostram então o momento escolhido.","rp.today":"Hoje","rp.yesterday":"Ontem","rp.today_tip":"hoje até agora","rp.chip_tip":"Dispersão até {sp} mV · célula mais baixa {lo} V","rp.cal":"Calendário: todos os dias do arquivo","rp.loading":"a carregar {day} …","rp.no_data":"Não há valores das células para {day}.","rp.err_load":"Não foi possível carregar o dia","cal.prev":"Mês anterior","cal.next":"Mês seguinte","cal.tip":"Dispersão até {sp} mV · célula mais baixa {lo} V · estado de carga {a}–{b} %","cal.ok":"Dispersão < 200 mV","cal.ha":"só histórico do HA","mm.title":"Mín./máx. por célula","mm.off":"Desligado","mm.today":"Hoje","mm.24h":"24 h","mm.reset":"Desde a reposição","mm.reset_btn":"Repor agora","mm.hint":"Vermelho até ao valor mínimo, amarelo até ao valor atual, verde até ao valor máximo no período.","mm.lo":"Mínimo","mm.cur":"agora","mm.hi":"Máximo","mm.p_today":"Mín./máx. desde a meia-noite","mm.p_24h":"Mín./máx. das últimas 24 h","mm.p_reset":"Mín./máx. desde {when}","mm.p_replay":"Mín./máx. do dia reproduzido","mm.loading":"A carregar mín./máx.…","cell.mm":" · mínimo {lo} V · máximo {hi} V","bms.btn":"Registo BMS","bms.title":"Registo de eventos do BMS","bms.loading":"a carregar …","bms.missing":"Ainda não há lista de eventos ({url}). É criada assim que a integração complementar tiver lido o registo BMS pela primeira vez.","bms.count":"{n} eventos · estado {t}","bms.cal_last":"Última calibração fina do SOC: {t} ({soc}) · {n} em 30 dias","bms.fault_last":"Última falha: {t}","bms.no_fault":"Nenhuma falha no registo","bms.clock_ahead":"O relógio da bateria está {d} adiantado","bms.clock_behind":"O relógio da bateria está {d} atrasado","bms.run":"Última leitura: {t}","bms.f.all":"Todos","bms.f.cal":"Calibração","bms.f.chg":"Carga/descarga","bms.f.bal":"Equilíbrio","bms.f.err":"Falhas","bms.f.sys":"Sistema","bms.p.7":"7 dias","bms.p.30":"30 dias","bms.p.90":"90 dias","bms.p.all":"Tudo","bms.p_note":"Antes dos últimos {d} dias a lista só contém calibrações finas, falhas, ligar/desligar e firmware.","bms.more":"Mostrar mais {n}","bms.none":"Nenhum evento nesta seleção.","bms.raw":"Dados brutos","bms.offset":"hora corrigida em {d} (relógio da bateria)","bms.note":"Horas em hora local. As entradas dos últimos dias estão corrigidas pelo desvio do relógio da bateria; as mais antigas estão na hora da bateria. Toque numa entrada para ver os dados brutos. Calibração fina: o estado de carga não salta. «mostrado» é o estado de carga do BMS (número inteiro), «alvo» o valor segundo a tensão das células. Depois, o BMS ajusta a indicação passo a passo. O «resto» no fim de uma calibração ficou por corrigir.","bms.soc":"SOC {v} %","bms.soc_cal":"mostrado {a} % · alvo {b} %","bms.soc_cal_rest":"mostrado {a} % · alvo {b} % (resto)","bms.soc_jump":"SOC {a} → {b} %","bms.clock_set":"relógio acertado para {t}","bms.warn":"Aviso {n}: {w}","bms.fault":"Palavra de falha {v}","bms.nr_u":"célula mais alta n.º {a} · mais baixa n.º {b}","bms.nr_t":"sensor mais quente n.º {a} · mais frio n.º {b}","bms.nr_mod":"{n} (módulo {m})","poll.off":"Desligado","poll.cur_off":"desligado – aplica-se o intervalo do byd_hvs","poll.no_logger":"O intervalo de consulta é definido pela integração complementar «BYD HVS/HVM Logger». Sem ela aplica-se o intervalo das opções do byd_hvs.","poll.open_opts":"Abrir opções do byd_hvs","info.btn":"Info bateria","info.title":"Info bateria","info.total":"Total","info.bms":"BMS {t}","info.serial":"Número de série","info.type":"Tipo","info.type_val":"{type} · {t} × {m} módulos · {kwh} kWh","info.soc":"SOC","info.soh":"SOH","info.u_int":"Tensão (interna)","info.u_link":"Tensão (ligação)","info.current":"Corrente","info.power":"Potência de carga/descarga","info.uminmax":"Umín / Umáx","info.uavdiff":"Uméd / Udif","info.temps":"Tmín / Tmáx","info.t_bat":"Temperatura da bateria","info.charged":"total carregado","info.discharged":"total descarregado","info.eta":"Rendimento","info.src_since":"definições de energia, desde {d}","info.src_energy":"definições de energia","info.bmu_charged":"total carregado (BMU)","info.bmu_discharged":"total descarregado (BMU)","info.bmu_eta":"Rendimento (BMU)","info.bal":"Células em equilíbrio","info.fw":"Firmware BMU / BMS","info.pt":"Tabela de parâmetros (PT)","info.state":"Estado","info.inverter":"Inversor","info.modules":"Módulos","info.mod":"Módulo","info.col_u":"U","info.col_minmax":"Umín / Umáx (V)","info.col_avdiff":"Uméd / Udif","info.col_t":"T","info.col_bal":"Equil.","info.col_soc":"SOC","info.copy":"Copiar como texto","info.copied":"copiado ✓","info.soc_tip":"O SOC por módulo é apenas uma estimativa – em repouso e abaixo de 10 % ou acima de 95 %; no meio a tensão LFP é demasiado plana.","info.no_logger":"Integração complementar «BYD HVS/HVM Logger» não encontrada: sem ela não há botão Registo BMS nem histórico. Instale-a e adicione-a em Definições → Dispositivos e serviços. Se não aparecer aí, reinicie o Home Assistant uma vez.","info.no_logger_link":"Guia","info.no_bal":"O sensor {id} falta ou está desativado (desativado por predefinição na byd_hvs). Sem ele o cartão não mostra que células estão a ser equilibradas. Ative-o nas entidades da byd_hvs, um por torre.","bms.read_off":"Leitura desligada (integração complementar)","bms.next":"Próxima leitura {t} (a cada {h} h)","bms.reading":"Leitura em curso desde as {t}","bms.next_soon":"em breve","bms.read_recent":"iniciada há {m} min – abaixo de 2 h normalmente não há nada novo","bms.read_now":"Ler agora","bms.read_started":"Leitura iniciada – as novas entradas aparecem dentro de alguns minutos.","bms.read_failed":"Leitura não possível","rpg.power":"Potência (− = carga)","rpg.tip":"Toque ou arraste para escolher a hora","rpg.aria":"Gráfico diário de potência, estado de carga e balanceamento","info.retro":"Adicionar um módulo …","rf.title":"Adicionar ou substituir um módulo","rf.rule":"BYD: só adicionar um módulo novo quando a bateria estiver entre 25 e 35 %. Todos os módulos de uma torre devem diferir no máximo 5 %; os módulos novos chegam com cerca de 30 %. Caso contrário, pode haver perda temporária de capacidade e saltos de SOC. Vale também para a substituição de um módulo.","rf.src":"Fonte: BYD Battery-Box Premium HVS/HVM Service Guideline V1.5, secções 2.7 e 3.2.","rf.tower":"Torre","rf.target":"SOC alvo","rf.target_hint":"Valor da tabela do teu manual BYD (tensão do módulo novo → SOC), caso contrário 30 %. Janela: alvo ± 5 %.","rf.meas":"Módulo novo, medido (opcional)","rf.meas_hint":"Tensão do módulo novo medida com multímetro – apenas para comparação","rf.ready":"Pronto para montar – {tower} está em {soc} % (janela {lo}–{hi} %)","rf.down":"Ainda não pronto: {tower} está em {soc} % – descarregar até {ziel} %{kwh}","rf.up":"Ainda não pronto: {tower} está em {soc} % – carregar até {ziel} %{kwh}","rf.kwh":" (≈ {kwh} kWh)","rf.nosoc":"SOC não legível","rf.c_soc":"SOC {tower}","rf.c_soc_val":"{soc} % · alvo {ziel} % ({lo}–{hi} %)","rf.c_state":"Estado","rf.st_rest":"em repouso – tensões comparáveis","rf.st_short":"em repouso há pouco – tensões comparáveis após 10 min","rf.st_flow":"{pw} – tensões comparáveis só após 10 min em repouso","rf.unknown":"desconhecido","rf.c_full":"Última carga completa","rf.full_now":"cheia agora","rf.full_today":"hoje, {time}","rf.full_ago":{"one":"há {n} dia ({date})","other":"há {n} dias ({date})"},"rf.full_none":"não nos últimos {n} dias","rf.full_tip":"Carregar antes uma vez a 100 % – é aí que o SOC do BMS fica mais exato.","rf.c_mods":"Módulos entre si","rf.c_mods_val":"{lo}–{hi} V por célula (diferença {d} mV)","rf.new_row":"novo (medido)","rf.col_u":"Tensão","rf.col_avg":"Ø por célula","rf.col_d":"vs Ø torre","rf.meas_warn":"A tensão medida difere claramente dos módulos existentes – verificar a medição e o SOC.","rf.meas_note":"As tensões servem só de verificação: entre 10 e 95 % a tensão em repouso das LFP é muito plana e os multímetros têm muitas vezes uma tolerância de 0,5 % ou mais. O que conta é o SOC. As tensões só são comparáveis em repouso.","rf.steps_h":"Como fazer","rf.s1":"Alguns dias antes, carregar uma vez a 100 %.","rf.s2":"Levar ao alvo: com «Levar ao alvo e manter» (Fronius GEN24), com a gestão da bateria («Descarregar» ou «Carregar da rede» com SOC alvo) – ou esperar até o consumo da casa esvaziar a bateria.","rf.s3":"Quando aqui aparecer «Pronto para montar»: montagem segundo o manual BYD, de preferência pelo instalador. Depois ajustar o número de módulos no BYD Be Connect (segundo a BYD após cada alteração do número de módulos).","rf.s4":"Depois verificar neste cartão se as células do módulo novo condizem com as outras e carregar a bateria uma vez a 100 %. A evolução vê-se em «Histórico e relatório».","rf.ready_out":"Dentro da janela alvo ({lo}–{hi} %), mas fora de 25–35 % – a BYD indica 25–35 %. Só montar assim se o teu manual BYD indicar este valor. ({tower}: {soc} %)","rf.ctl_h":"Levar ao alvo e manter (Fronius GEN24)","rf.ctl_info_down":"O consumo da casa descarrega a bateria até {ziel} % (≈ {kwh} kWh – algumas horas conforme o consumo); depois a reserva de emergência mantém-na aí. A carga (FV e rede) fica bloqueada até à hora escolhida.","rf.ctl_info_up":"Carrega da rede até {ziel} % (≈ {kwh} kWh, potência da gestão da bateria); depois a reserva de emergência mantém o nível e a carga fica bloqueada até à hora escolhida.","rf.ctl_info_ok":"Mantém a bateria em {ziel} %: reserva de emergência para baixo, bloqueio de carga para cima – até à hora escolhida.","rf.ctl_until":"Manter até","rf.ctl_start":"Iniciar …","rf.ctl_confirm":"Iniciar carga e manutenção com bloqueio de carga – alvo {ziel} %, até {until}? O bloqueio de carga é uma definição Modbus: se o Home Assistant falhar, a carga continua bloqueada. Num corte de energia o inversor só liberta a descarga. Ainda não testado numa instalação real – faz antes o teste do guia.","rf.ctl_until_bad":"«Manter até» tem de estar pelo menos 5 minutos no futuro.","rf.ctl_yes":"Sim, iniciar","rf.ctl_no":"Cancelar","rf.ctl_busy_btn":"A iniciar …","rf.ctl_run":"Em curso – alvo {ziel} %, mantém até {until}.","rf.ctl_ph_charge":"A carregar da rede até {ziel} % – depois a carga será bloqueada.","rf.ctl_ph_block":"✓ Carga bloqueada (FV e rede); para baixo mantém a reserva de emergência.","rf.ctl_ph_leak":"Atenção: a bateria carrega apesar do bloqueio – pelos vistos o bloqueio não funciona neste inversor.","rf.ctl_ph_wait":"A aplicar o bloqueio de carga …","rf.ctl_stop":"Terminar","rf.ctl_busy":"Carga e manutenção já está a correr sem bloqueio de carga (até {until}) – termina-o primeiro na gestão da bateria.","rf.ctl_stale":"O bloqueio de carga da última execução ainda está ativo – a automação «bloqueio de carga» vai libertá-lo em breve.","rf.ctl_admin":"Só administradores podem iniciar e terminar.","rf.ctl_multi":"O controlo usa o SOC de toda a bateria, não só da torre escolhida.","rf.ctl_err":"Não iniciado: {e}","rf.ctl_not_set":"O alvo, «manter até» ou o bloqueio de carga não chegaram ao Home Assistant.","rf.ctl_ph_stuck":"O bloqueio de carga não atua há 3 minutos – a automação «bloqueio de carga» (fronius_akku_ladesperre) está configurada e ativa? Até lá a FV pode carregar a bateria.","info.hist":"Histórico e relatório …","hist.title":"Histórico e relatório","hist.intro":"Distância de cada módulo à mediana da sua torre no SOC mais baixo de cada dia – é aí que se veem módulos e células fracos. Um módulo novo ou substituído deve alinhar-se com os outros após a montagem.","hist.kind_min":"célula mais baixa","hist.kind_avg":"Ø módulo","hist.days":{"one":"{n} dia","other":"{n} dias"},"hist.all":"tudo","hist.no_logger":"O histórico precisa do arquivo diário (integração complementar «BYD HVS/HVM Logger» 0.4.0 ou superior – ou archiv/akku_archiv.py).","hist.no_data":"Ainda não há valores por módulo no arquivo. Surgem a partir da próxima noite (script de arquivo a partir da versão 1.1.0); os dias mais antigos são calculados aos poucos.","hist.no_range":"Sem valores neste período.","hist.y_min":"célula mais baixa do módulo face à mediana da torre (mV)","hist.y_avg":"média das células do módulo face à mediana da torre (mV)","hist.tip":"{date}: {name} {v} mV (SOC {soc} %)","hist.count":{"one":"{n} dia","other":"{n} dias"},"hist.first":"início","hist.last":"último","hist.change":"variação","hist.rep_h":"Relatório de estado","hist.rep_text":"Para o instalador ou a BYD: valores atuais, módulos, histórico por módulo, células mais fracas, equilíbrio, capacidade, tendência da célula mais fraca e registo do BMS num só ficheiro. Abra-o no navegador e imprima-o como PDF.","hist.rep_dl":"Descarregar relatório (HTML)","rep.title":"Relatório de estado da bateria","rep.created":"Criado em {t}","rep.now":"Valores atuais","rep.hist":"Módulos no SOC mais baixo do dia","rep.hist_min":"Célula mais baixa por módulo face à mediana da torre (mV)","rep.hist_avg":"Média das células do módulo face à mediana da torre (mV)","rep.table":"Valores dos últimos {n} dias – célula mais baixa por módulo face à mediana (mV)","rep.day":"Dia","rep.soc":"SOC","rep.trend_val":"Em {da}: {a} mV, em {db}: {b} mV.","rep.bms":"Registo de eventos BMS","rep.errors":"Erros (últimos {n} dias)","rep.no_errors":"nenhum","rep.footer":"Criado com HA BYD HVS/HVM Logger (cartão de células {v}). Valores do BMS através da integração byd_hvs; valores por módulo no momento do SOC mais baixo do dia (arquivo diário).","rep.xh_hint":"Dica: passe o rato sobre um gráfico (no telemóvel, toque ou deslize o dedo por cima) – uma caixa mostra todos os valores desse dia. Os termos sublinhados a ponteado e os números das suas linhas e colunas explicam-se da mesma forma.","rx.type":"Tipo de bateria segundo o BMS, torres × módulos por torre e a capacidade nominal daí resultante (valor nominal do tipo × número de módulos).","rx.soc":"Estado de carga (SOC) segundo o BMS.","rx.soh":"Estado de saúde (SOH) segundo o BMS: parte estimada da capacidade nominal ainda utilizável.","rx.uminmax":"Tensão de célula mais baixa e mais alta; por baixo, de que célula se trata (p. ex. M2.7 = módulo 2, célula 7).","rx.uavdiff":"Média de todas as tensões de célula / diferença entre a célula mais alta e a mais baixa.","rx.temps":"Temperatura mais baixa e mais alta que o BMS mede nos módulos.","rx.e_in":"Energia que entrou na bateria segundo o contador da bateria nas definições de energia do Home Assistant, desde o mês indicado.","rx.e_out":"Energia que saiu da bateria segundo o contador da bateria nas definições de energia do Home Assistant, desde o mês indicado.","rx.e_eta":"Descarregado a dividir por carregado, dos mesmos contadores.","rx.bmu_in":"Energia que entrou na bateria segundo o contador do BMU durante toda a vida da bateria. Mede de menos com pouca carga.","rx.bmu_out":"Energia que saiu da bateria segundo o contador do BMU durante toda a vida da bateria. Mede de menos com pouca carga.","rx.bmu_eta":"Descarregado a dividir por carregado segundo os contadores do BMU, que medem de menos com pouca carga.","rx.bal":"Células que o BMS está a equilibrar agora: descarrega através de resistências as células que estão mais altas que as restantes, para que todas fiquem ao mesmo nível.","rx.fw":"BMU: controlo de toda a bateria. BMS: controlo de cada torre.","rx.col_u":"Tensão do módulo: soma das suas tensões de célula.","rx.col_minmax":"Tensão de célula mais baixa e mais alta do módulo.","rx.col_avdiff":"Média das tensões de célula do módulo / diferença entre a célula mais alta e a mais baixa.","rx.col_t":"Da temperatura mais baixa à mais alta do módulo.","rx.h_day":"Todos os valores da linha são do momento com o estado de carga mais baixo desse dia.","rx.h_soc":"Estado de carga mais baixo do dia.","rx.h_mod":"Módulo {m}: célula mais baixa do módulo face à mediana de todas as células da torre, em mV. Amarelo a partir de {w} mV abaixo, vermelho a partir de {a} mV.","rx.h_lo":"Célula mais baixa {v} mV abaixo da mediana da torre, no estado de carga mais baixo do dia ({soc}).","rx.h_hi":"Célula mais baixa {v} mV acima da mediana da torre, no estado de carga mais baixo do dia ({soc}).","rx.h_eq":"Célula mais baixa exatamente na mediana da torre, no estado de carga mais baixo do dia ({soc}).","rx.h_ok":"Sem anomalias: amarelo só a partir de {w} mV abaixo da mediana.","rx.c_cell":"Célula (p. ex. M2.7 = módulo 2, célula 7), as mais fracas primeiro.","rx.c_first":"Mediana no início do período (número de dias no cabeçalho): distância da célula à mediana da torre.","rx.c_last":"Mediana no fim do período (número de dias no cabeçalho): distância da célula à mediana da torre.","rx.c_change":"Último valor menos início. Amarelo a partir de uma descida de 20 mV, vermelho a partir de 50 mV: a célula fica para trás em relação à torre.","rx.b_avg":"Quantos minutos por dia cada célula do módulo foi equilibrada em média, em todos os dias do período.","rx.b_days":"Parte dos dias em que o BMS equilibrou alguma coisa neste módulo.","rx.b_cells":"Nos dias com equilíbrio: quantas células do módulo participaram em média.","rx.k_date":"Dia em que a medição terminou.","rx.k_dir":"Carregada de vazia a cheia ou retirada de cheia a vazia.","rx.k_kwh":"Energia medida entre vazia e cheia; a energia no sentido oposto já está descontada.","rx.k_pct":"Energia medida a dividir pela capacidade nominal.","rx.k_h":"Quanto tempo durou a medição de vazia a cheia ou de cheia a vazia.","rx.k_soc":"Estado de carga segundo o BMS quando foi detetada vazia ou cheia. Se estiver longe de 1 % ou de 100 %, a indicação estava errada.","rx.k_other":"Energia no sentido oposto durante a medição – já descontada nos kWh.","rx.cap_min":"Para cada módulo, a célula mais baixa menos a mediana de todas as células da torre. A mediana é o valor do meio – uma única célula fraca quase não a desloca.","rx.cap_avg":"Média de todas as células do módulo menos a mediana da torre. Se um módulo inteiro estiver mais baixo, vê-se aqui; uma única célula fraca antes em «{k}».","rx.cap_bal":"Equilíbrio: o BMS descarrega através de resistências as células que estão mais altas que as restantes, para que todas fiquem ao mesmo nível.","rx.cap_cap":"Vazia: a célula mais baixa atinge ≈ 2,85 V, o BMS põe 1 %. Cheia: a célula mais alta atinge ≈ 3,65 V, o BMS põe 100 %.","rx.cap_jump":"Quantos pontos percentuais o BMS desloca o seu estado de carga quando deteta vazia (vermelho) ou cheia (verde) – p. ex. de 13 para 1 %. Quanto maior, mais errada estava a indicação antes.","rx.trend":"Mínimo diário da célula mais fraca face à mediana, das estatísticas de longo prazo do Home Assistant. Tracejado: limite de aviso (amarelo) e limite de alarme (vermelho).","rep.tip_warn":"Amarelo: {v} mV ou mais abaixo da mediana da torre (limite de aviso)","rep.tip_bad":"Vermelho: {v} mV ou mais abaixo da mediana da torre (limite de alarme)","hist.v_mod":"Módulos","hist.v_bal":"Equilíbrio","hist.v_cap":"Capacidade","hist.bal_intro":"No equilíbrio, o BMS descarrega células individuais através de resistências para que todas fiquem ao mesmo nível – são as células que estão mais altas que as restantes. Para cada módulo mostra-se quantos minutos por dia as suas células foram equilibradas em média (média móvel de 7 dias). Um módulo quase não equilibrado enquanto os outros são muito equilibrados está mais baixo que os restantes.","hist.cap_intro":"Mede-se a energia que realmente entrou na bateria ou saiu dela entre vazia e cheia. Vazia: a célula mais baixa atinge ≈ 2,85 V – o BMS põe o estado de carga em 1 %. Cheia: a célula mais alta atinge ≈ 3,65 V – o BMS põe-no em 100 %. São, portanto, a célula mais baixa e a mais alta que decidem o que é utilizável. Para comparação: a capacidade nominal e, a tracejado, a energia que saiu na descarga por cada 100 % da indicação SOC (entre 30 e 95 %) – se a indicação estiver certa, fica perto da capacidade utilizável. Se o BMS se engana, o seu estado de carga salta nos extremos (gráfico inferior).","hist.mk_fw":"FW","hist.mk_fw_l":"atualização de firmware","hist.mk_sn":"SN","hist.mk_sn_l":"número de série alterado (módulo substituído?)","hist.mk_err":"!","hist.mk_err_l":"falha segundo o BMS","hist.mk_fail":"falhou","hist.mk_own":"castanho: marca própria","hist.mk_ends_u":"traços em baixo: vazia segundo o BMS","hist.mk_ends_o":"traços em cima: cheia segundo o BMS","hist.mk_u":"vazia segundo o BMS ({a} → {b} %)","hist.mk_o":"cheia segundo o BMS ({a} → {b} %)","hist.bal_y":"Equilíbrio por célula (minutos por dia, média móvel de 7 dias)","hist.bal_tip":"{date}: {name} {v} min por célula (nesse dia {d} min)","hist.bal_avg":"Ø minutos por célula e dia","hist.bal_days":"Dias com equilíbrio","hist.bal_cells":"Células equilibradas (Ø)","hist.bal_low":"O módulo {m} é equilibrado muito menos vezes que os outros – as suas células estão mais baixas que as dos outros módulos.","hist.ix_none":"Ainda sem valores – o script do arquivo diário a partir da versão 1.2.0 calcula-os para todos os dias (até 25 s por execução).","hist.cap_l":"carregada vazia → cheia","hist.cap_v":"retirada cheia → vazia","hist.cap_scale":"por 100 % da indicação SOC (descarga 30–95 %)","hist.cap_scale_tip":"{date}: {v} kWh por 100 % da indicação SOC (descarga entre 30 e 95 %, média de 30 dias)","hist.cap_tip":"{date}: {dir} {v} kWh ({p} % da capacidade nominal)","hist.cap_nom":"capacidade nominal {v} kWh","hist.cap_last":"Última vez {dir}: {v} kWh em {date} – {p} % da capacidade nominal ({n} kWh).","hist.cap_scale_last":"Na descarga entre 30 e 95 %, saíram recentemente ≈ {v} kWh por 100 % da indicação SOC.","hist.cap_thru":"Retirado no período: {v} kWh ≈ {c} ciclos completos.","hist.cap_src_wr":"Energia dos contadores da bateria do inversor ({n} de {m} dias) – segundo o BMS seria {p} % menos.","hist.cap_src_bms":"Energia segundo o BMS (byd_hvs). Com carga baixa, o BMS pode medir corrente a menos (medido numa HVS 12,8) – os contadores da bateria do inversor são mais precisos (integração complementar 0.5.0 ou superior).","hist.cap_none":"Ainda sem medição no período: é preciso que a bateria fique uma vez vazia (célula mínima ≤ 2,865 V abaixo de 30 % ou SOC ≤ 2 % – aí o BMS põe 1 %) e depois cheia (célula máxima ≥ 3,64 V ou SOC ≥ 99,5 %) – ou o contrário – com dias de arquivo completos pelo meio e quase nenhuma energia no sentido oposto.","hist.cap_how":"Como surge uma medição: descarregar a bateria por completo uma vez – de preferência com uma corrente pequena e constante (≈ 0,2 C{kw}) até o BMS saltar para 1 % – e depois carregá-la até cheia sem interrupção, ou o contrário. Se o inversor parar antes no seu estado de carga mínimo ou na reserva de emergência, não há ponto «vazia» – se forem baixados para isso, convém repô-los depois.","hist.cap_y":"Energia entre vazia e cheia (kWh)","hist.jump_y":"Salto do estado de carga nos extremos segundo o BMS (pontos percentuais)","hist.jump_u":"em baixo (vazia)","hist.jump_o":"em cima (cheia)","hist.jump_tip":"{date}: {kind} {a} → {b} % ({v} pontos)","hist.jump_last":"Última vez vazia em {date}: o BMS ainda mostrava {a} % e pôs {b} % ({v} pontos; Ø dos últimos cinco {m}).","hist.jump_none":"Sem saltos nem calibrações finas – vêm do registo do BMS (parte bmslog do pacote ou integração complementar a partir da 0.3.0).","hist.col_date":"Data","hist.col_dir":"Medição","hist.col_pct":"da nominal","hist.col_h":"Duração","hist.col_soc":"SOC segundo o BMS","hist.col_other":"Sentido oposto (kWh)","rep.bal":"Equilíbrio – últimos 365 dias","rep.cap":"Capacidade","rep.marks":"Marcas","hist.cap_soh":"Estado de saúde segundo o BMS (SoH): {v} % – seriam ≈ {k} kWh.","hist.v_cell":"Células","hist.cell_intro":"Distância de cada célula do módulo escolhido à mediana da sua torre no estado de carga mais baixo do dia. Por defeito só os dias em que o estado de carga desceu até 10 % – só esses são comparáveis, porque quanto mais baixo o estado de carga, maiores as distâncias. A cores as quatro células mais fracas; a tabela compara a mediana dos primeiros e dos últimos 7 dias.","hist.cell_y":"Célula face à mediana da torre no estado de carga mais baixo (mV)","hist.cell_cmp":"dias até 10 %","hist.cell_all":"todos os dias","hist.cell_rest":"outras células","hist.cell_tip":"{date}: {name} {v} mV (estado de carga {soc} %)","hist.cell_first":"início (mediana 7 dias)","hist.cell_last":"último (mediana 7 dias)","hist.cell_none_cmp":"No período não há dias em que o estado de carga tenha descido até 10 % – são mostrados todos os dias.","hist.col_cell":"Célula","hist.cd_none":"Ainda sem valores por célula – o script do arquivo diário a partir da versão 1.3.0 calcula-os para todos os dias (até 25 s por execução).","rep.cells":"Células mais fracas – {name} (dias com estado de carga até 10 %)","hist.zn_tip":{"one":"recarga forçada da rede","other":"{n} recargas forçadas da rede"},"hist.zn_leg":{"one":"ponto vermelho: {n} recarga forçada no período (o inversor recarrega da rede abaixo da reserva; de valores horários)","other":"pontos vermelhos: {n} recargas forçadas no período (o inversor recarrega da rede abaixo da reserva; de valores horários)"},"rpg.forced":"recarga forçada","rpg.forced_tip":"recarga até à reserva {a}–{b} · ~{wh} Wh","bms.v.list":"Lista","bms.v.months":"Meses","bms.m.months":{"one":"{n} mês","other":"{n} meses"},"bms.m.month":"Mês","bms.m.cal":"Calibração fina","bms.m.rough":"Calibração grosseira","bms.m.ju":"Salto em baixo (número · média pontos)","bms.m.jo":"Salto em cima (número · média pontos)","bms.m.bal":"Balanceamento média min por célula e dia","bms.m.err":"Falhas","bms.m.fw":"Firmware (dias)","bms.m.on":"Ligações","bms.m.none":"Ainda não há eventos no registo BMS.","bms.m.note":"Por mês de todo o registo BMS: calibrações finas, saltos do estado de carga nos extremos, falhas, atualizações de firmware e ligações. O balanceamento vem do arquivo diário (média de todos os módulos), porque o registo BMS só tem eventos de balanceamento dos últimos {d} dias.","pop.bilanz":"Balanço","pop.bilanz_t":"Balanço da bateria","pop.steuerung":"Gestão","pop.steuerung_t":"Gestão da bateria","card.name":"Células da bateria (BYD HVS/HVM)","card.desc":"Todas as células de uma bateria BYD (1–3 torres) por módulo, com desvio, equilíbrio e histórico de 24 h","tw.link":"Ligação {v} V","tw.link_tip":"Tensão na ligação (saída da torre para o inversor)","tw.cut":"desligada","tw.cut_tip":"A ligação desta torre quase não tem tensão, outra torre tem: a torre está desligada do barramento (p. ex. cheia ou uma célula demasiado alta) e de momento não carrega nem descarrega.","rpg.tsoc":"Torre {t}","ed.title":"Título","ed.title_h":"vazio = tipo e tamanho da bateria","ed.watch":"Células observadas","ed.watch_h":"número = célula da torre 1, senão M1.15, T2.M1.15 ou T2.47","ed.trend":"Tendência da célula mais fraca","ed.entity":"Sensor","ed.days":"Dias","ed.warn_mv":"Amarelo a partir de (abaixo da mediana)","ed.alarm_mv":"Vermelho a partir de (abaixo da mediana)","ed.scale":"Escala","ed.minmax":"Mín/máx por célula","ed.balancing_style":"Mostrar balanceamento como","ed.start_h":"Escala, mín/máx e balanceamento são valores iniciais – alteráveis por dispositivo no fundo do cartão","ed.soc_estimate":"Estimar SOC do módulo","ed.balance_gain":"Equilíbrio por módulo (experimental)","ed.balance_gain_h":"Só com o sensor «Balancing caught up» da integração complementar 1.2.0 ou posterior – vem desativado e tem de ser ativado no HA.","ed.replay":"Barra de reprodução","ed.info":"Info da bateria","ed.more":"Mais definições","ed.language":"Idioma","ed.lang_auto":"como o Home Assistant","ed.totals":"Contadores para «entra / sai»","ed.totals_h":"Definições de energia: toda a estatística de longo prazo; BMU: contadores da bateria","ed.tot_energy":"Definições de energia","ed.tot_bmu":"BMU da bateria","ed.power_positive":"Potência positiva ao","ed.pw_discharge":"descarregar (como byd_hvs)","ed.pw_charge":"carregar","ed.history_days":"Dias no histórico do HA","ed.history_h":"quanto tempo o recorder guarda (predefinição 10)","ed.prefix":"Início dos IDs de entidade","ed.prefix_h":"predefinição byd","ed.yaml":"«{key}» só se define no editor de código","hist.fine_leg":"calibração fina (mostrado − alvo)","hist.fine_tip":"{date}: calibração fina – mostrado {a} %, alvo {b} % ({v} pontos)","hist.fine_rest":"o ajuste terminou em {a} % (alvo {b} %)","hist.fine_low":"em 24 h vazia afinal: {a} → {b} %","hist.fine_last":"Última calibração fina em {date}: mostrado {a} % · alvo {b} % ({v} pontos; Ø das últimas cinco {m}).","hist.fine_note":"Calibração fina: com corrente baixa o BMS volta a estimar o estado de carga (alvo) e aproxima a indicação devagar. Mais significa, como em «em baixo»: mostrava mais do que havia. Uma indicação, não uma medição da capacidade – o alvo nem sempre está certo; por vezes, num dia, chega mesmo assim a «vazia».","hist.jump_y2":"Salto nos extremos e desvio na calibração fina segundo o BMS (pontos percentuais)","kpi.eta_bad_sub":"verificar estatísticas","kpi.eta_young_sub":"ainda poucos dados","kpi.eta_bad_tip":"Mais saída do que entrada: {o} kWh descarregados mas apenas {c} kWh carregados (desde {d}) – a bateria não consegue fornecer tanto, mesmo que estivesse cheia no início. Normalmente falta uma parte das estatísticas de longo prazo ou um contador foi trocado. Verificar em Configuração → Ferramentas → Estatísticas (versões anteriores: Ferramentas de programação → Estatísticas).","kpi.eta_young_tip":"{o} kWh descarregados e {c} kWh carregados (desde {d}): a bateria estava carregada no início das estatísticas. O rendimento só é significativo após mais cargas.","kpi.tot_meter":"Leitura dos sensores: {c} / {o} kWh, {eta} %","kpi.eta_months":"Meses em que saiu mais do que entrou – mais do que uma bateria cheia consegue dar: {list}.","kpi.eta_months_ok":"Aí as estatísticas de longo prazo não estão certas, por isso o rendimento é incerto – sem estes meses, cerca de {eta}. Verificar em Configuração → Ferramentas → Estatísticas (versões anteriores: Ferramentas de programação → Estatísticas).","ver.pkg":"Pacote {v}","ver.stale":"O pacote {neu} está instalado, mas este navegador ainda executa {alt} a partir da cache. A nova versão já foi obtida: recarregue a página. Se «Info bateria» ainda mostrar {alt}: Ctrl+F5 (Mac: Cmd+Shift+R, Safari: Option+Cmd+R); caso contrário, limpe a cache do navegador; na app companion «Reset frontend cache».","bms.p.14":"14 dias","hist.cell_first_n":"início (mediana {d})","hist.cell_last_n":"último (mediana {d})","hist.cell_first_none":"início","hist.cell_short":"Só há {n} dias no período – por isso a tabela compara o início e o fim (mediana: {d}).","hist.cell_one":"Só há um dia no período – ainda não há nada para comparar.","ml.lbl":"Atraso","ml.even":"a par","ml.learn":"aprende {n}/{min}","ml.wait":"à espera","ml.old":"demasiado antigo","ml.unk":"desconhecido","ml.tip":"Experimental – sensor «Module lag» da integração complementar.","ml.tip_val":"Atraso em relação à mediana dos módulos da sua torre: {v} (≈ {p} % da capacidade da célula, margem ±{sp} Ah; + = menos carregado, − = mais).","ml.tip_meas":"Medido a {d} durante a carga, no degrau de cerca de 3,34 V ({a} A), com a tensão da célula corrigida por corrente × resistência aprendida por célula.","ml.tip_calc":"Última medição a {d} ({mw}); desde então calculado com os minutos de equilíbrio – por isso a margem cresce todos os dias.","ml.tip_learn":"Ainda a aprender a resistência por célula a partir de saltos de corrente: {n} de {min}. Depois mede na próxima carga que passe por cerca de 60 % com no máximo {a} A.","ml.tip_wait":"Resistência por célula aprendida ({n} saltos). À espera de uma carga que passe por cerca de 60 % com no máximo {a} A.","ml.tip_old":"A última medição ({d}) tem mais de 6 semanas – sem valor até à próxima medição numa carga que passe por cerca de 60 % com no máximo {a} A.","ml.tip_unk":"Depois de uma falha de mais de 2 horas nos dados, o estado é desconhecido – até à próxima medição.","ml.why_strom":"A última carga pelo degrau teve mais de {a} A – aí a medição não está verificada.","ml.why_zellen":"Na última carga, poucas células atravessaram o degrau de forma limpa.","ml.none":"pendente","ml.run":"a calcular …","ml.err":"erro","ml.nodata":"sem dados","ml.tip_first":"Ainda não houve nenhuma execução: a primeira começa cerca de 3 minutos depois de ativar o sensor ou reiniciar o Home Assistant e lê até 10 dias do gravador.","ml.tip_run":"A calcular neste momento. A primeira execução lê até 10 dias do gravador e pode demorar alguns minutos.","ml.tip_err":"A última execução ({d}) falhou: {f}. Nova tentativa dentro de uma hora; mais detalhes no registo do Home Assistant.","ml.tip_nomod":"O gravador não tem sensores de módulo do byd_hvs (sensor.byd_tower_…_module_…) – desativados ou excluídos do gravador? Última execução: {d}.","ml.tip_nocell":"Torre {t} ignorada: pelo menos um módulo não teve valores de células no gravador na última hora. Nova tentativa dentro de uma hora (última execução: {d}).","ml.tip_none":"Última execução {d}: ainda sem resultado para este módulo. Próxima execução dentro de uma hora.","dk.ml":"Atraso (exp.)","dk.ml_meas":"medido {d}","dk.ml_calc":"calculado desde {d}","ed.module_lag":"Atraso por módulo (experimental)","ed.module_lag_h":"Só com o sensor «Module lag» da integração complementar 1.3.0 ou posterior – vem desativado; só começa a aprender depois de ativado (de hora a hora, a partir do recorder).","pk.btn":"Pacote","pk.title":"Pacote","pk.tip":"Todos os cartões e integrações do pacote com a versão – para diagnóstico","pk.dot":"Algo não está bem – detalhes na janela","pk.wait_all":"A verificar …","pk.wait":"a verificar …","pk.sum_ok":"Tudo certo: nenhum cartão antigo ou carregado duas vezes, integrações configuradas.","pk.sum_warn":{"one":"1 ponto não está bem – detalhes abaixo a laranja.","other":"{n} pontos não estão bem – detalhes abaixo a laranja."},"pk.sec_cards":"Cartões","pk.sec_ints":"Integrações","pk.sec_env":"Ambiente","pk.h_card":"Cartão · conteúdo","pk.h_browser":"Navegador","pk.h_server":"Servidor","pk.h_status":"Estado","pk.h_int":"Integração · conteúdo","pk.h_ver":"Versão","pk.need_self":"este cartão","pk.need_btn":"botão «{b}»","pk.need_req":"necessária","pk.need_log":"para registo BMS e histórico","pk.v_unk":"desconhecida","pk.st_ok":"atual","pk.st_old":"antiga – recarregue a página","pk.st_diff":"diferente do servidor – recarregue a página","pk.st_off":"não incluído","pk.st_miss":"em falta – o botão precisa dele","pk.st_dup":"carregado várias vezes ({v}), corre o primeiro – verifique os recursos: adicione o pacote só uma vez","pk.st_unk":"ativo, não indica versão (antes do pacote 1.55.0)","pk.st_run":"ativo","pk.bp_na":"só verificável com a gestão da bateria","pk.bp_admin":"só verificável como administrador","pk.bp_err":"lista indisponível","pk.bp_none":"nenhum no Home Assistant","pk.bp_ok":"{n} no Home Assistant, todos atuais","pk.bp_old":"{n} no Home Assistant, {o} antigos – gestão da bateria: «Atualizar blueprints»","pk.ist_ok":"configurada","pk.ist_none":"não instalada","pk.ist_nosetup":"instalada, não configurada","pk.ist_noent":"carregada, mas sem entidades","pk.ist_upd":"{v} disponível","pk.i_byd":"fornece os dados das células","pk.i_log":"registo BMS, arquivo diário, intervalo de leitura","pk.i_fbm":"2.0: registo BMS, arquivo diário e gestão","pk.e_ha":"Home Assistant","pk.e_view":"Vista","pk.e_load":"Cartões carregados via","pk.e_loader":"ficheiro de carregamento ({p})","pk.e_both":{"one":"ficheiro de carregamento ({p}) e 1 recurso separado","other":"ficheiro de carregamento ({p}) e {n} recursos separados"},"pk.e_single":{"one":"1 recurso separado ({p})","other":"{n} recursos separados ({p})"},"pk.e_bat":"Bateria","pk.e_admin":"administrador","pk.e_user":"não administrador","pk.e_app":"app Companion","pk.copy":"Copiar para diagnóstico","pk.copied":"Copiado ✓","pk.copy_fail":"Não é possível copiar","pk.reload":"Recarregar página","pk.copy_note":"Sem número de série, endereços, nomes nem IDs de entidades – pode ir assim para um fórum.","pk.n.akku-zellen":"Células da bateria","pk.n.akku-steuerung":"Gestão da bateria","pk.n.akku-bilanz":"Balanço da bateria","pk.n.pv-auswertung-neo":"Análise FV Neo","pk.n.pv-statistik":"Estatísticas FV","pk.n.mppt-heatmap":"Mapa de calor MPPT","pk.n.sonnen-vorschau":"Previsão solar","pk.n.reiter":"Separadores","pk.n.byd-akku-dashboard":"Painel «Bateria BYD»","pk.n.daten-import":"Importação de dados","pk.n.blueprints":"Blueprints","pk.d.akku-zellen":"Células por módulo, desvio, equilíbrio, histórico e relatório","pk.d.akku-steuerung":"Automático, carregar da rede, descarregar, funções e configuração","pk.d.akku-bilanz":"O que a bateria rende (€), histórico, adequa-se à instalação","pk.d.pv-auswertung-neo":"Novo aspeto: fluxo de energia, dias, meses, bateria e separadores","pk.d.pv-statistik":"Produção, consumo e poupança: dia, mês, ano","pk.d.mppt-heatmap":"Rendimento horário por string","pk.d.sonnen-vorschau":"Rendimento solar dos próximos dias, melhor hora para os aparelhos","pk.d.reiter":"Vários cartões com separadores para alternar","pk.d.byd-akku-dashboard":"Bateria, análise FV e gestão numa só vista","pk.d.daten-import":"Importar dados antigos do BYD-Logger e do Solar.web","pk.d.blueprints":"Modelos para as automações da gestão da bateria","ed.paket":"Botão «Pacote»"},
  "cs":{"title":"Články baterie","title.towers":{"one":"{n} věž","few":"{n} věže","many":"{n} věže","other":"{n} věží"},"no_data":"žádná data","tower":"Věž {t}","src.battery":"baterie","soc.val":"SOC {soc} %","msg.no_cells":"Žádná data článků – je integrace byd_hvs nastavena s volbou „Sloučit moduly“ (aggregate_modules)?","msg.expected":" Očekávají se senzory jako {id}.","msg.silent":"Žádná data článků: senzory byd_hvs existují, ale právě nic nedodávají. Je baterie dostupná? Po restartu Home Assistantu to trvá několik minut.","msg.no_byd":"Žádná data článků: integrace byd_hvs není nastavena. Nainstalujte ji a přidejte ji v Nastavení → Zařízení a služby.","msg.no_modules":"Žádná data článků: byd_hvs je nastavena, ale senzory jako {id} chybí nebo jsou zakázány. V možnostech byd_hvs zapněte „Sloučit moduly“ (aggregate_modules).","msg.open_byd":"Otevřít byd_hvs","msg.error":"Chyba při sestavování karty.","kpi.soc":"SOC","kpi.power":"Výkon","kpi.voltage":"Napětí","kpi.spread":"Δ článků","kpi.min":"nejnižší článek","kpi.max":"nejvyšší článek","kpi.temp":"Teplota","kpi.soh":"Zdraví (SoH)","kpi.energy":"dovnitř / ven (kWh)","kpi.eta":"Účinnost","kpi.since":"od {d}","kpi.tot_src":"Měřiče baterie v nastavení energie od {d}","kpi.tot_bmu":"BMU baterie: {c} / {o} kWh, {eta} % – při malé zátěži měří příliš málo","kpi.total":"celkem","kpi.day_today":"dnes","kpi.day_yesterday":"včera","kpi.day_tip":"Nahoře: dovnitř / ven dne {day} (statistika Home Assistantu). Pod tím: celkem.","kpi.tot_bmu_life":"Celkem: počítadla BMU za celou dobu života baterie – při malé zátěži měří málo.","kpi.tot_bmu_only":"Čítače BMU za celou dobu provozu baterie – nejde o denní hodnotu. Denní hodnoty ukazuje panel Energie, jakmile je baterie přidána v nastavení energie.","pw.idle":"v klidu","pw.charge":"nabíjí {p}","pw.discharge":"vybíjí {p}","watch.label":"Sledované:","watch.cell":"Článek {name}","trend.title_short":"Trend nejslabšího článku (denní minimum)","trend.collecting":"Sbírá data od dneška – za několik dní se zde zobrazí průběh.","trend.title":"Trend nejslabšího článku (denní minimum, mV od mediánu)","trend.now":"nyní {v} mV","trend.point":"{date}: {v} mV – klepnutím přehrajete den","mod.name":"Modul {m}","mod.name_tower":"Věž {t} · Modul {m}","mod.tip":"Klepnutím zobrazíte detail: {name}","mi.sum":{"one":"Napětí modulu = součet {n} článku.","few":"Napětí modulu = součet {n} článků.","many":"Napětí modulu = součet {n} článku.","other":"Napětí modulu = součet {n} článků."},"mi.soc_src":" SOC {soc} z BMS ({src}) – BYD neposkytuje SOC pro jednotlivé moduly.","mi.est":" Odhadem ≈ {v} %: {why}.","mi.est_none":" Odhad: {why}.","mg.lbl":"Vyrovnávání","mg.per":"30 d","mg.exp":"exp.","mg.tip":"Experimentální – senzor „Balancing caught up“ doprovodné integrace. Za 30 dní tento modul díky vyrovnávání dohnal {v30} oproti mediánu své věže (7 dní: {v7}, 90 dní: {v90}; započteno dní: {d}, stav k {bis}). Vypočteno z minut vyrovnávání v denním archivu × {ma} mA, nejde o měření – neříká, kde modul stojí. + = dohnáno, − = vyrovnáván víc než medián.","est.rest_only":"jen v klidu (min. 10 min bez nabíjení/vybíjení)","est.rest_unknown":"klid nelze rozpoznat","est.flat":"mezi 10 a 95 % je klidové napětí LFP příliš ploché","est.calc":"{soc} % z BMS {sign} {d} mV ÷ {k} mV/% (klidové napětí, vypovídá jen na okrajích)","cell.tip":"{name} (článek {n}): {v} V · {dev} mV od mediánu","cell.tip_tower":"{name} (věž {t}, článek {n}): {v} V · {dev} mV od mediánu","cell.bal":" · vyrovnává se","tw.bal":"{n} ve vyrovnávání","tw.no_bal":"bez vyrovnávání","bal.show_as":"Zobrazit vyrovnávání jako","bal.dots":"Tečky","bal.bars":"Pruhy","bal.count":{"one":"{n} článek se vyrovnává","few":"{n} články se vyrovnávají","many":"{n} článku se vyrovnává","other":"{n} článků se vyrovnává"},"bal.none":"žádné vyrovnávání neprobíhá","bal.unknown":"Vyrovnávání neznámé (senzor vypnutý)","bal.unknown_tip":"V byd_hvs je senzor „Tower 1 Balancing Status“ ve výchozím stavu zakázán – povolte jej v Zařízení a služby","leg.normal":"v normě","leg.lower":"≥ {mv} mV níže","leg.median":"— Medián {v} V","age.none":"Aktualizováno –","age.s":"Aktualizováno před {n} s","age.min":"Aktualizováno před {n} min","age.replay":"Přehrávání {t}","guide.warn":"{v} V mez varování","guide.brake":"{v} V start brzdy nabíjení","scale.title":"Měřítko sloupců článků","scale.btn":"⇕ Měřítko: {label}","scale.auto":"Auto","scale.day":"Den","scale.day_range":"Den {lo}–{hi} V","scale.custom":"Vlastní","scale.lo":"Dolní mez měřítka","scale.hi":"Horní mez měřítka","scale.hint_auto":"Od těsně pod nejnižším po těsně nad nejvyšší článek: ukazuje i nejmenší rozdíly, ale skáče s hodnotami.","scale.hint_day":"Pevně na nejnižší a nejvyšší článek přehrávaného dne – při přehrávání nic neskáče.","scale.hint_day_wait":"Platí, jakmile se nahoře přehrává den; do té doby jako Auto.","scale.hint_fixed":"Pevné: ukazuje, kde baterie absolutně stojí. Rozdíly pod asi 10 mV pak poznáte už jen podle barev.","poll.btn":"⏱ Dotazování","poll.btn_cur":"⏱ Dotazování každých {s} s","poll.label":"Dotazovat baterii každých","poll.min_tip":"Integrace BYD povoluje minimálně {min} s","poll.busy":"mění se …","poll.cur":"aktuálně každých {s} s","poll.hint":"Kratší = přesnější, ale větší zátěž řídicí jednotky baterie. Běží-li vedle ještě logger, při krátkých intervalech se ruší častěji; pod {min} s to nejde. Nastavení byd_hvs zůstává beze změny.","dlg.prev":"předchozí modul","dlg.next":"další modul","dlg.close":"Zavřít","dlg.cells":"Články","dlg.hist24":"Historie 24 h","dlg.hist_day":"Historie {day}","dlg.last24":"Posledních 24 h","dlg.pick_time":"Vybrat okamžik","dlg.now_btn":"Nyní","dlg.grid":"Přehled článků","dlg.grid_hint":"klepnutí = zvýraznit v historii","dlg.temps":"Teploty","dlg.live":"nyní","dlg.at":"Stav v {time}","dlg.at_soc":"Stav v {time} · SOC {soc} %","dlg.no_cells":"Žádná data článků pro tento modul – senzor {id} právě nic nedodává.","dlg.median":"Medián {v} V","dlg.median_tower":"Medián věže {v} V","dlg.sel_hint":"Klepnutím na článek zobrazíte podrobnosti","dlg.sel_ext":" · 24 h: min {min} V ({tmin}), max {max} V ({tmax})","dlg.sensors":{"one":"{n} čidlo","few":"{n} čidla","many":"{n} čidla","other":"{n} čidel"},"dk.avg":"Ø napětí","dk.vs_all":"od mediánu všech článků","dk.vs_tower":"od mediánu věže","dk.delta":"Δ v modulu","dk.bal":"Vyrovnávání","dk.bal_n":{"one":"{n} článek","few":"{n} články","many":"{n} článku","other":"{n} článků"},"dk.bal_none":"žádné","dk.mod_v":"Napětí modulu","dk.soc":"SOC (BMS)","dk.soc_tip":"z BMS ({src}) – BYD neposkytuje SOC pro jednotlivé moduly","dk.soc_est":"Odhad SOC","dk.mg":"Vyrovnávání 30 d (exp.)","dk.mg_sub":"7 d {v7} · 90 d {v90}","dcell.tip":"{name}: {v} V · {dev} mV od mediánu","hist.loading":"Načítání historie …","hist.err":"Historie není k dispozici","hist.empty":"Zatím není uložena žádná historie – HA sbírá hodnoty při každém dotazu.","line.watch":"sledovaný","line.weakest":"nejslabší","line.selected":"vybraný","leg.all":"všechny články","leg.med":"Medián","leg.med_tower":"Medián věže","leg.since":"od {time}","rp.play":"Přehrát den","rp.pause":"Pozastavit","rp.prev":"Předchozí den","rp.next":"Následující den","rp.live":"Živě","rp.slider":"Okamžik dne","rp.hint":"Vyberte den a přehrajte jej – články, ukazatele a detailní zobrazení pak ukazují zvolený okamžik.","rp.today":"Dnes","rp.yesterday":"Včera","rp.today_tip":"dnes až dosud","rp.chip_tip":"Rozpětí až {sp} mV · nejnižší článek {lo} V","rp.cal":"Kalendář: všechny dny v archivu","rp.loading":"načítám {day} …","rp.no_data":"Pro {day} nejsou k dispozici žádné hodnoty článků.","rp.err_load":"Den nelze načíst","cal.prev":"Předchozí měsíc","cal.next":"Následující měsíc","cal.tip":"Rozpětí až {sp} mV · nejnižší článek {lo} V · stav nabití {a}–{b} %","cal.ok":"Rozpětí < 200 mV","cal.ha":"jen historie HA","mm.title":"Min./max. pro článek","mm.off":"Vypnuto","mm.today":"Dnes","mm.24h":"24 h","mm.reset":"Od vynulování","mm.reset_btn":"Vynulovat teď","mm.hint":"Červeně do nejnižší hodnoty, žlutě do aktuální hodnoty, zeleně do nejvyšší hodnoty v období.","mm.lo":"Minimum","mm.cur":"teď","mm.hi":"Maximum","mm.p_today":"Min./max. od půlnoci","mm.p_24h":"Min./max. za posledních 24 h","mm.p_reset":"Min./max. od {when}","mm.p_replay":"Min./max. přehrávaného dne","mm.loading":"Načítá se min./max.…","cell.mm":" · minimum {lo} V · maximum {hi} V","bms.btn":"Log BMS","bms.title":"Deník událostí BMS","bms.loading":"načítá se …","bms.missing":"Seznam událostí zatím není ({url}). Vznikne, jakmile doplňková integrace poprvé přečte BMS log.","bms.count":"{n} událostí · stav {t}","bms.cal_last":"Poslední jemná kalibrace SOC: {t} ({soc}) · {n} za 30 dní","bms.fault_last":"Poslední chyba: {t}","bms.no_fault":"V deníku není žádná chyba","bms.clock_ahead":"Hodiny baterie jdou o {d} napřed","bms.clock_behind":"Hodiny baterie jdou o {d} pozadu","bms.run":"Poslední čtení: {t}","bms.f.all":"Vše","bms.f.cal":"Kalibrace","bms.f.chg":"Nabíjení/vybíjení","bms.f.bal":"Vyrovnávání","bms.f.err":"Chyby","bms.f.sys":"Systém","bms.p.7":"7 dní","bms.p.30":"30 dní","bms.p.90":"90 dní","bms.p.all":"Vše","bms.p_note":"Před posledními {d} dny obsahuje seznam jen jemné kalibrace, chyby, zapnutí/vypnutí a firmware.","bms.more":"Zobrazit dalších {n}","bms.none":"V tomto výběru nejsou žádné události.","bms.raw":"Surová data","bms.offset":"čas opraven o {d} (hodiny baterie)","bms.note":"Časy v místním čase. Záznamy posledních dnů jsou opraveny o odchylku hodin baterie, starší jsou v čase hodin baterie. Klepnutím na záznam zobrazíte surová data. Jemná kalibrace: stav nabití neskáče. „zobrazeno“ je stav nabití podle BMS (celé číslo), „cíl“ hodnota podle napětí článků. BMS pak zobrazení postupně dorovná. „zbytek“ na konci kalibrace zůstal otevřený.","bms.soc":"SOC {v} %","bms.soc_cal":"zobrazeno {a} % · cíl {b} %","bms.soc_cal_rest":"zobrazeno {a} % · cíl {b} % (zbytek)","bms.soc_jump":"SOC {a} → {b} %","bms.clock_set":"hodiny nastaveny na {t}","bms.warn":"Varování {n}: {w}","bms.fault":"Chybové slovo {v}","bms.nr_u":"nejvyšší článek č. {a} · nejnižší č. {b}","bms.nr_t":"nejteplejší čidlo č. {a} · nejchladnější č. {b}","bms.nr_mod":"{n} (modul {m})","poll.off":"Vypnuto","poll.cur_off":"vypnuto – platí interval byd_hvs","poll.no_logger":"Interval dotazování nastavuje doplňková integrace „BYD HVS/HVM Logger“. Bez ní platí interval z možností byd_hvs.","poll.open_opts":"Otevřít možnosti byd_hvs","info.btn":"Info baterie","info.title":"Info baterie","info.total":"Celkem","info.bms":"BMS {t}","info.serial":"Sériové číslo","info.type":"Typ","info.type_val":"{type} · {t} × {m} modulů · {kwh} kWh","info.soc":"SOC","info.soh":"SOH","info.u_int":"Napětí (vnitřní)","info.u_link":"Napětí (link)","info.current":"Proud","info.power":"Nabíjecí/vybíjecí výkon","info.uminmax":"Umin / Umax","info.uavdiff":"Uprům / Urozdíl","info.temps":"Tmin / Tmax","info.t_bat":"Teplota baterie","info.charged":"celkem nabito","info.discharged":"celkem vybito","info.eta":"Účinnost","info.src_since":"nastavení energie, od {d}","info.src_energy":"nastavení energie","info.bmu_charged":"celkem nabito (BMU)","info.bmu_discharged":"celkem vybito (BMU)","info.bmu_eta":"Účinnost (BMU)","info.bal":"Články ve vyrovnávání","info.fw":"Firmware BMU / BMS","info.pt":"Tabulka parametrů (PT)","info.state":"Stav","info.inverter":"Střídač","info.modules":"Moduly","info.mod":"Modul","info.col_u":"U","info.col_minmax":"Umin / Umax (V)","info.col_avdiff":"Uprům / Urozdíl","info.col_t":"T","info.col_bal":"Vyr.","info.col_soc":"SOC","info.copy":"Kopírovat jako text","info.copied":"zkopírováno ✓","info.soc_tip":"SOC modulu je jen odhad – v klidu a pod 10 % nebo nad 95 %; mezi tím je napětí LFP příliš ploché.","info.no_logger":"Doprovodná integrace „BYD HVS/HVM Logger“ nenalezena: bez ní chybí tlačítko Log BMS a průběh. Nainstalujte ji a přidejte ji v Nastavení → Zařízení a služby. Pokud se tam nenabízí, restartujte jednou Home Assistant.","info.no_logger_link":"Návod","info.no_bal":"Senzor {id} chybí nebo je zakázán (v byd_hvs je ve výchozím stavu zakázán). Bez něj karta neukáže, které články se právě vyrovnávají. Povolte jej mezi entitami byd_hvs, jeden na věž.","bms.read_off":"Čtení vypnuto (doplňková integrace)","bms.next":"Další čtení {t} (každé {h} h)","bms.reading":"Čtení probíhá od {t}","bms.next_soon":"brzy","bms.read_recent":"spuštěno před {m} min – pod 2 h obvykle nic nového nepřibude","bms.read_now":"Číst nyní","bms.read_started":"Čtení spuštěno – nové záznamy se objeví za pár minut.","bms.read_failed":"Čtení není možné","rpg.power":"Výkon (− = nabíjení)","rpg.tip":"Klepnutím nebo tažením zvolte čas","rpg.aria":"Denní průběh výkonu, stavu nabití a vyrovnávání","info.retro":"Přidat modul …","rf.title":"Přidání nebo výměna modulu","rf.rule":"BYD: nový modul vkládejte jen tehdy, když je baterie mezi 25 a 35 %. Všechny moduly jedné věže se smí lišit nejvýše o 5 %; nové moduly přicházejí s asi 30 %. Jinak hrozí dočasná ztráta kapacity a skoky SOC. Platí i při výměně modulu.","rf.src":"Zdroj: BYD Battery-Box Premium HVS/HVM Service Guideline V1.5, oddíly 2.7 a 3.2.","rf.tower":"Věž","rf.target":"Cílový SOC","rf.target_hint":"Hodnota z tabulky ve vašem návodu BYD (napětí nového modulu → SOC), jinak 30 %. Okno: cíl ± 5 %.","rf.meas":"Nový modul, změřeno (volitelné)","rf.meas_hint":"Napětí nového modulu z multimetru – jen pro srovnání","rf.ready":"Připraveno k montáži – {tower} je na {soc} % (okno {lo}–{hi} %)","rf.down":"Ještě nepřipraveno: {tower} je na {soc} % – vybít na {ziel} %{kwh}","rf.up":"Ještě nepřipraveno: {tower} je na {soc} % – nabít na {ziel} %{kwh}","rf.kwh":" (≈ {kwh} kWh)","rf.nosoc":"SOC nelze přečíst","rf.c_soc":"SOC {tower}","rf.c_soc_val":"{soc} % · cíl {ziel} % ({lo}–{hi} %)","rf.c_state":"Stav","rf.st_rest":"v klidu – napětí lze porovnat","rf.st_short":"v klidu teprve krátce – napětí lze porovnat po 10 min","rf.st_flow":"{pw} – napětí lze porovnat až po 10 min klidu","rf.unknown":"neznámé","rf.c_full":"Naposledy plně nabito","rf.full_now":"právě plná","rf.full_today":"dnes, {time}","rf.full_ago":{"one":"před {n} dnem ({date})","few":"před {n} dny ({date})","many":"před {n} dny ({date})","other":"před {n} dny ({date})"},"rf.full_none":"ne v posledních {n} dnech","rf.full_tip":"Předtím jednou nabít na 100 % – pak je SOC z BMS nejpřesnější.","rf.c_mods":"Moduly mezi sebou","rf.c_mods_val":"{lo}–{hi} V na článek (rozptyl {d} mV)","rf.new_row":"nový (změřeno)","rf.col_u":"Napětí","rf.col_avg":"Ø na článek","rf.col_d":"vůči Ø věže","rf.meas_warn":"Změřené napětí se výrazně liší od stávajících modulů – zkontrolujte měření a SOC.","rf.meas_note":"Napětí slouží jen jako kontrola: mezi 10 a 95 % je klidové napětí LFP velmi ploché a multimetry mívají toleranci 0,5 % i více. Rozhoduje SOC. Napětí lze porovnávat jen v klidu.","rf.steps_h":"Postup","rf.s1":"Pár dní předem jednou nabít na 100 %.","rf.s2":"Dostat na cíl: pomocí „Dostat na cíl a držet“ (Fronius GEN24), řízením baterie („Vybíjet“ nebo „Nabíjet ze sítě“ s cílovým SOC) – nebo počkat, až spotřeba domu baterii vybije.","rf.s3":"Když je zde „Připraveno k montáži“: montáž podle návodu BYD, nejlépe instalatérem. Potom upravit počet modulů v BYD Be Connect (podle BYD po každé změně počtu modulů).","rf.s4":"Potom v této kartě zkontrolovat, zda články nového modulu odpovídají ostatním, a baterii jednou plně nabít. Průběh ukazuje „Průběh a zpráva“.","rf.ready_out":"V cílovém okně ({lo}–{hi} %), ale mimo 25–35 % – BYD uvádí 25–35 %. Montujte tak jen, pokud tuto hodnotu uvádí váš návod BYD. ({tower}: {soc} %)","rf.ctl_h":"Dostat na cíl a držet (Fronius GEN24)","rf.ctl_info_down":"Spotřeba domu vybije baterii na {ziel} % (≈ {kwh} kWh – podle spotřeby několik hodin), pak ji tam drží záložní rezerva. Nabíjení (FV i síť) zůstane zablokované do zvoleného času.","rf.ctl_info_up":"Nabije ze sítě na {ziel} % (≈ {kwh} kWh, výkon z řízení baterie), pak záložní rezerva drží stav a nabíjení zůstane zablokované do zvoleného času.","rf.ctl_info_ok":"Drží baterii na {ziel} %: dolů záložní rezerva, nahoru blokace nabíjení – do zvoleného času.","rf.ctl_until":"Držet do","rf.ctl_start":"Spustit …","rf.ctl_confirm":"Spustit nabití a držení s blokací nabíjení – cíl {ziel} %, do {until}? Blokace nabíjení je nastavení přes Modbus: když Home Assistant vypadne, nabíjení zůstane zablokované. Při výpadku proudu střídač uvolní jen vybíjení. Na skutečné instalaci zatím nevyzkoušeno – nejdřív proveďte test z návodu.","rf.ctl_until_bad":"„Držet do“ musí být alespoň 5 minut v budoucnosti.","rf.ctl_yes":"Ano, spustit","rf.ctl_no":"Zrušit","rf.ctl_busy_btn":"Spouští se …","rf.ctl_run":"Běží – cíl {ziel} %, drží do {until}.","rf.ctl_ph_charge":"Právě nabíjí ze sítě na {ziel} % – pak se nabíjení zablokuje.","rf.ctl_ph_block":"✓ Nabíjení zablokováno (FV i síť), dolů drží záložní rezerva.","rf.ctl_ph_leak":"Pozor: baterie se nabíjí i přes blokaci – blokace na tomto střídači zřejmě nefunguje.","rf.ctl_ph_wait":"Nastavuje se blokace nabíjení …","rf.ctl_stop":"Ukončit","rf.ctl_busy":"Nabití a držení už běží bez blokace nabíjení (do {until}) – nejdřív ho ukončete v řízení baterie.","rf.ctl_stale":"Blokace nabíjení z posledního běhu je stále aktivní – automatizace „blokace nabíjení“ ji hned uvolní.","rf.ctl_admin":"Spustit a ukončit mohou jen administrátoři.","rf.ctl_multi":"Řídí se podle SOC celé baterie, ne jen zvolené věže.","rf.ctl_err":"Nespuštěno: {e}","rf.ctl_not_set":"Cíl, „držet do“ nebo blokace nabíjení se do Home Assistant nedostaly.","rf.ctl_ph_stuck":"Blokace nabíjení nezabírá už 3 minuty – je automatizace „blokace nabíjení“ (fronius_akku_ladesperre) nastavená a zapnutá? Do té doby může FV baterii nabíjet.","info.hist":"Průběh a zpráva …","hist.title":"Průběh a zpráva","hist.intro":"Odchylka každého modulu od mediánu jeho věže při nejnižším SOC každého dne – tam se ukazují slabé moduly a články. Nový nebo vyměněný modul by se měl po montáži srovnat s ostatními.","hist.kind_min":"nejnižší článek","hist.kind_avg":"Ø modulu","hist.days":{"one":"{n} den","few":"{n} dny","many":"{n} dne","other":"{n} dní"},"hist.all":"vše","hist.no_logger":"Průběh potřebuje denní archiv (doprovodná integrace „BYD HVS/HVM Logger“ od 0.4.0 – nebo archiv/akku_archiv.py).","hist.no_data":"V archivu zatím nejsou hodnoty modulů. Vznikají od příští noci (archivní skript od verze 1.1.0); starší dny skript postupně dopočítá.","hist.no_range":"V tomto období nejsou žádné hodnoty.","hist.y_min":"nejnižší článek modulu vůči mediánu věže (mV)","hist.y_avg":"průměr článků modulu vůči mediánu věže (mV)","hist.tip":"{date}: {name} {v} mV (SOC {soc} %)","hist.count":{"one":"{n} den","few":"{n} dny","many":"{n} dne","other":"{n} dní"},"hist.first":"začátek","hist.last":"naposledy","hist.change":"změna","hist.rep_h":"Zpráva o stavu","hist.rep_text":"Pro instalačního technika nebo BYD: aktuální hodnoty, moduly, průběh po modulech, nejslabší články, vyrovnávání, kapacita, trend nejslabšího článku a log BMS v jednom souboru. Otevřete v prohlížeči a vytiskněte jako PDF.","hist.rep_dl":"Stáhnout zprávu (HTML)","rep.title":"Zpráva o stavu baterie","rep.created":"Vytvořeno {t}","rep.now":"Aktuální hodnoty","rep.hist":"Moduly při nejnižším SOC dne","rep.hist_min":"Nejnižší článek modulu vůči mediánu věže (mV)","rep.hist_avg":"Průměr článků modulu vůči mediánu věže (mV)","rep.table":"Hodnoty posledních {n} dní – nejnižší článek modulu vůči mediánu (mV)","rep.day":"Den","rep.soc":"SOC","rep.trend_val":"Dne {da}: {a} mV, dne {db}: {b} mV.","rep.bms":"Log událostí BMS","rep.errors":"Chyby (posledních {n} dní)","rep.no_errors":"žádné","rep.footer":"Vytvořeno pomocí HA BYD HVS/HVM Logger (karta článků {v}). Hodnoty z BMS přes integraci byd_hvs; hodnoty modulů v okamžiku nejnižšího SOC dne (denní archiv).","rep.xh_hint":"Tip: najeďte myší na graf (na telefonu klepněte nebo přejeďte prstem) – okénko ukáže všechny hodnoty toho dne. Pojmy podtržené tečkami a čísla v jejich řádcích a sloupcích se vysvětlí stejně.","rx.type":"Typ baterie podle BMS, věže × moduly na věž a z toho jmenovitá kapacita (jmenovitá hodnota typu × počet modulů).","rx.soc":"Stav nabití (SOC) podle BMS.","rx.soh":"Stav zdraví (SOH) podle BMS: odhadovaný podíl jmenovité kapacity, který je ještě využitelný.","rx.uminmax":"Nejnižší a nejvyšší napětí článku; pod tím, o který článek jde (např. M2.7 = modul 2, článek 7).","rx.uavdiff":"Průměr všech napětí článků / rozdíl mezi nejvyšším a nejnižším článkem.","rx.temps":"Nejnižší a nejvyšší teplota, kterou BMS měří v modulech.","rx.e_in":"Energie do baterie podle počítadla baterie v nastavení energie Home Assistantu, od uvedeného měsíce.","rx.e_out":"Energie z baterie podle počítadla baterie v nastavení energie Home Assistantu, od uvedeného měsíce.","rx.e_eta":"Vybito děleno nabito, ze stejných počítadel.","rx.bmu_in":"Energie do baterie podle počítadla BMU za celou dobu života baterie. Při malé zátěži měří málo.","rx.bmu_out":"Energie z baterie podle počítadla BMU za celou dobu života baterie. Při malé zátěži měří málo.","rx.bmu_eta":"Vybito děleno nabito podle počítadel BMU, která při malé zátěži měří málo.","rx.bal":"Články, které BMS právě vyrovnává: vybíjí přes odpory články, které jsou výš než ostatní, aby byly všechny na stejné úrovni.","rx.fw":"BMU: řízení celé baterie. BMS: řízení každé věže.","rx.col_u":"Napětí modulu: součet napětí jeho článků.","rx.col_minmax":"Nejnižší a nejvyšší napětí článku v modulu.","rx.col_avdiff":"Průměr napětí článků modulu / rozdíl mezi nejvyšším a nejnižším článkem.","rx.col_t":"Nejnižší až nejvyšší teplota v modulu.","rx.h_day":"Všechny hodnoty v řádku jsou z okamžiku s nejnižším stavem nabití toho dne.","rx.h_soc":"Nejnižší stav nabití dne.","rx.h_mod":"Modul {m}: nejnižší článek modulu vůči mediánu všech článků věže, v mV. Žlutá od {w} mV pod mediánem, červená od {a} mV.","rx.h_lo":"Nejnižší článek {v} mV pod mediánem věže, při nejnižším stavu nabití dne ({soc}).","rx.h_hi":"Nejnižší článek {v} mV nad mediánem věže, při nejnižším stavu nabití dne ({soc}).","rx.h_eq":"Nejnižší článek přesně na mediánu věže, při nejnižším stavu nabití dne ({soc}).","rx.h_ok":"Bez nálezu: žlutá až od {w} mV pod mediánem.","rx.c_cell":"Článek (např. M2.7 = modul 2, článek 7), nejslabší první.","rx.c_first":"Medián na začátku období (počet dní v záhlaví sloupce): odchylka článku od mediánu věže.","rx.c_last":"Medián na konci období (počet dní v záhlaví sloupce): odchylka článku od mediánu věže.","rx.c_change":"Poslední hodnota minus začátek. Žlutá od poklesu o 20 mV, červená od 50 mV: článek zaostává za věží.","rx.b_avg":"Kolik minut denně byl každý článek modulu v průměru vyrovnáván, za všechny dny období.","rx.b_days":"Podíl dní, kdy BMS v tomto modulu vůbec vyrovnával.","rx.b_cells":"Ve dnech s vyrovnáváním: kolik článků modulu se ho v průměru účastnilo.","rx.k_date":"Den, kdy měření skončilo.","rx.k_dir":"Nabito z prázdné na plnou nebo odebráno z plné na prázdnou.","rx.k_kwh":"Naměřená energie mezi prázdnou a plnou; energie v opačném směru je už odečtena.","rx.k_pct":"Naměřená energie dělená jmenovitou kapacitou.","rx.k_h":"Jak dlouho měření z prázdné na plnou nebo z plné na prázdnou trvalo.","rx.k_soc":"Stav nabití podle BMS ve chvíli, kdy byla rozpoznána prázdná nebo plná. Je-li daleko od 1 % nebo 100 %, ukazatel byl mimo.","rx.k_other":"Energie v opačném směru během měření – v kWh už odečtena.","rx.cap_min":"Pro každý modul nejnižší článek minus medián všech článků věže. Medián je prostřední hodnota – jediný slabý článek ho téměř nepohne.","rx.cap_avg":"Průměr všech článků modulu minus medián věže. Je-li níž celý modul, ukáže se to zde; jediný slabý článek spíš u „{k}“.","rx.cap_bal":"Vyrovnávání: BMS vybíjí přes odpory články, které jsou výš než ostatní, aby byly všechny na stejné úrovni.","rx.cap_cap":"Prázdná: nejnižší článek dosáhne ≈ 2,85 V, BMS nastaví 1 %. Plná: nejvyšší článek dosáhne ≈ 3,65 V, BMS nastaví 100 %.","rx.cap_jump":"O kolik procentních bodů BMS posune svůj stav nabití, když rozpozná prázdnou (červeně) nebo plnou (zeleně) – např. z 13 na 1 %. Čím větší, tím víc byl ukazatel předtím mimo.","rx.trend":"Denní minimum nejslabšího článku vůči mediánu, z dlouhodobých statistik Home Assistantu. Čárkovaně: práh varování (žlutě) a práh alarmu (červeně).","rep.tip_warn":"Žlutá: {v} mV nebo více pod mediánem věže (práh varování)","rep.tip_bad":"Červená: {v} mV nebo více pod mediánem věže (práh alarmu)","hist.v_mod":"Moduly","hist.v_bal":"Vyrovnávání","hist.v_cap":"Kapacita","hist.bal_intro":"Při vyrovnávání BMS vybíjí jednotlivé články přes odpory, aby byly všechny na stejné úrovni – jde o články, které jsou výš než ostatní. U každého modulu je vidět, kolik minut denně byly jeho články v průměru vyrovnávány (klouzavý průměr za 7 dní). Modul, který se téměř nevyrovnává, zatímco ostatní hodně, je níž než ostatní.","hist.cap_intro":"Měří se energie, která mezi prázdnou a plnou baterií skutečně vešla do baterie nebo z ní vyšla. Prázdná: nejnižší článek dosáhne ≈ 2,85 V – BMS nastaví stav nabití na 1 %. Plná: nejvyšší článek dosáhne ≈ 3,65 V – BMS jej nastaví na 100 %. O využitelné kapacitě tedy rozhoduje nejnižší a nejvyšší článek. Pro srovnání jmenovitá kapacita a čárkovaně energie, která při vybíjení vyšla na 100 % ukazatele SOC (mezi 30 a 95 %) – pokud ukazatel sedí, je blízko využitelné kapacity. Pokud se BMS mýlí, jeho stav nabití na koncích skočí (spodní graf).","hist.mk_fw":"FW","hist.mk_fw_l":"aktualizace firmwaru","hist.mk_sn":"SN","hist.mk_sn_l":"změna sériového čísla (vyměněný modul?)","hist.mk_err":"!","hist.mk_err_l":"porucha podle BMS","hist.mk_fail":"neúspěšná","hist.mk_own":"hnědá: vlastní značka","hist.mk_ends_u":"čárky dole: prázdná podle BMS","hist.mk_ends_o":"čárky nahoře: plná podle BMS","hist.mk_u":"prázdná podle BMS ({a} → {b} %)","hist.mk_o":"plná podle BMS ({a} → {b} %)","hist.bal_y":"Vyrovnávání na článek (minuty denně, klouzavý průměr za 7 dní)","hist.bal_tip":"{date}: {name} {v} min na článek (ten den {d} min)","hist.bal_avg":"Ø minut na článek a den","hist.bal_days":"Dny s vyrovnáváním","hist.bal_cells":"Vyrovnávané články (Ø)","hist.bal_low":"Modul {m} se vyrovnává mnohem méně často než ostatní – jeho články jsou níž než články ostatních modulů.","hist.ix_none":"Zatím žádné hodnoty – skript denního archivu od verze 1.2.0 je dopočítá pro všechny dny (až 25 s na běh).","hist.cap_l":"nabito prázdná → plná","hist.cap_v":"odebráno plná → prázdná","hist.cap_scale":"na 100 % ukazatele SOC (vybíjení 30–95 %)","hist.cap_scale_tip":"{date}: {v} kWh na 100 % ukazatele SOC (vybíjení mezi 30 a 95 %, průměr za 30 dní)","hist.cap_tip":"{date}: {dir} {v} kWh ({p} % jmenovité kapacity)","hist.cap_nom":"jmenovitá kapacita {v} kWh","hist.cap_last":"Naposledy {dir}: {v} kWh dne {date} – {p} % jmenovité kapacity ({n} kWh).","hist.cap_scale_last":"Při vybíjení mezi 30 a 95 % vyšlo naposledy ≈ {v} kWh na 100 % ukazatele SOC.","hist.cap_thru":"Odebráno v období: {v} kWh ≈ {c} plných cyklů.","hist.cap_src_wr":"Energie z čítačů baterie ve střídači ({n} z {m} dnů) – podle BMS by to bylo o {p} % méně.","hist.cap_src_bms":"Energie podle BMS (byd_hvs). Při malé zátěži může BMS měřit příliš malý proud (změřeno na HVS 12,8) – přesnější jsou čítače baterie ve střídači (doprovodná integrace od 0.5.0).","hist.cap_none":"V období zatím žádné měření: baterie musí být jednou prázdná (nejnižší článek ≤ 2,865 V pod 30 % nebo SOC ≤ 2 % – tam BMS nastaví 1 %) a potom plná (nejvyšší článek ≥ 3,64 V nebo SOC ≥ 99,5 %) – nebo obráceně – s úplnými dny archivu mezi tím a téměř žádnou energií v opačném směru.","hist.cap_how":"Jak vznikne měření: baterii jednou úplně vybít – nejlépe malým, rovnoměrným proudem (≈ 0,2 C{kw}), dokud BMS neskočí na 1 % – a potom ji bez přerušení nabít do plna, nebo obráceně. Zastaví-li se střídač dřív na svém minimálním stavu nabití nebo na nouzové rezervě, prázdný bod nevznikne – kdo je kvůli tomu sníží, ať je potom vrátí zpět.","hist.cap_y":"Energie mezi prázdnou a plnou (kWh)","hist.jump_y":"Skok stavu nabití na koncích podle BMS (procentní body)","hist.jump_u":"dole (prázdná)","hist.jump_o":"nahoře (plná)","hist.jump_tip":"{date}: {kind} {a} → {b} % ({v} bodů)","hist.jump_last":"Naposledy prázdná {date}: BMS ještě ukazoval {a} % a nastavil {b} % ({v} bodů; Ø posledních pěti {m}).","hist.jump_none":"Žádné skoky ani jemné kalibrace – pocházejí z logu BMS (část balíčku bmslog nebo doprovodná integrace od 0.3.0).","hist.col_date":"Datum","hist.col_dir":"Měření","hist.col_pct":"jmenovité","hist.col_h":"Doba","hist.col_soc":"SOC podle BMS","hist.col_other":"Opačný směr (kWh)","rep.bal":"Vyrovnávání – posledních 365 dní","rep.cap":"Kapacita","rep.marks":"Značky","hist.cap_soh":"Zdraví podle BMS (SoH): {v} % – to by bylo ≈ {k} kWh.","hist.v_cell":"Články","hist.cell_intro":"Odchylka každého článku vybraného modulu od mediánu jeho věže při nejnižším stavu nabití dne. Standardně jen dny, kdy stav nabití klesl až na 10 % – jen ty jsou srovnatelné, protože čím nižší stav nabití, tím větší odchylky. Barevně čtyři nejslabší články; tabulka porovnává medián prvních a posledních 7 dní.","hist.cell_y":"Článek vůči mediánu věže při nejnižším stavu nabití (mV)","hist.cell_cmp":"dny do 10 %","hist.cell_all":"všechny dny","hist.cell_rest":"ostatní články","hist.cell_tip":"{date}: {name} {v} mV (stav nabití {soc} %)","hist.cell_first":"začátek (medián 7 dní)","hist.cell_last":"naposledy (medián 7 dní)","hist.cell_none_cmp":"V období nejsou dny, kdy stav nabití klesl až na 10 % – zobrazeny jsou všechny dny.","hist.col_cell":"Článek","hist.cd_none":"Zatím žádné hodnoty po článcích – skript denního archivu od verze 1.3.0 je dopočítá pro všechny dny (až 25 s na běh).","rep.cells":"Nejslabší články – {name} (dny se stavem nabití do 10 %)","hist.zn_tip":{"one":"nucené dobití ze sítě","few":"{n} nucená dobití ze sítě","many":"{n} nuceného dobití ze sítě","other":"{n} nucená dobití ze sítě"},"hist.zn_leg":{"one":"červená tečka: {n} nucené dobití v období (střídač dobíjí ze sítě pod rezervou; z hodinových hodnot)","few":"červené tečky: {n} nucená dobití v období (střídač dobíjí ze sítě pod rezervou; z hodinových hodnot)","many":"červené tečky: {n} nuceného dobití v období (střídač dobíjí ze sítě pod rezervou; z hodinových hodnot)","other":"červené tečky: {n} nucených dobití v období (střídač dobíjí ze sítě pod rezervou; z hodinových hodnot)"},"rpg.forced":"nucené dobití","rpg.forced_tip":"dobití na rezervu {a}–{b} · ~{wh} Wh","bms.v.list":"Seznam","bms.v.months":"Měsíce","bms.m.months":{"one":"{n} měsíc","few":"{n} měsíce","many":"{n} měsíce","other":"{n} měsíců"},"bms.m.month":"Měsíc","bms.m.cal":"Jemná kalibrace","bms.m.rough":"Hrubá kalibrace","bms.m.ju":"Skok dole (počet · prům. body)","bms.m.jo":"Skok nahoře (počet · prům. body)","bms.m.bal":"Vyrovnávání prům. min na článek a den","bms.m.err":"Chyby","bms.m.fw":"Firmware (dny)","bms.m.on":"Zapnutí","bms.m.none":"V protokolu BMS zatím nejsou události.","bms.m.note":"Po měsících z celého protokolu BMS: jemné kalibrace, skoky stavu nabití na koncích, chyby, aktualizace firmwaru a zapnutí. Vyrovnávání pochází z denního archivu (průměr všech modulů), protože protokol BMS poskytuje události vyrovnávání jen za posledních {d} dnů.","pop.bilanz":"Bilance","pop.bilanz_t":"Bilance baterie","pop.steuerung":"Řízení","pop.steuerung_t":"Řízení baterie","card.name":"Články baterie (BYD HVS/HVM)","card.desc":"Všechny články baterie BYD (1–3 věže) po modulech s odchylkou, vyrovnáváním a průběhem za 24 h","tw.link":"Link {v} V","tw.link_tip":"Napětí na linku (výstup věže do střídače)","tw.cut":"odpojena","tw.cut_tip":"Link této věže nemá téměř žádné napětí, jiná věž ano: věž je odpojena od sběrnice (např. plná nebo článek příliš vysoko) a právě nenabíjí ani nevybíjí.","rpg.tsoc":"Věž {t}","ed.title":"Nadpis","ed.title_h":"prázdné = typ a velikost baterie","ed.watch":"Sledované články","ed.watch_h":"číslo = článek ve věži 1, jinak M1.15, T2.M1.15 nebo T2.47","ed.trend":"Trend nejslabšího článku","ed.entity":"Senzor","ed.days":"Dny","ed.warn_mv":"Žlutá od (pod mediánem)","ed.alarm_mv":"Červená od (pod mediánem)","ed.scale":"Stupnice","ed.minmax":"Min/max na článek","ed.balancing_style":"Vyrovnávání zobrazit jako","ed.start_h":"Stupnice, min/max a vyrovnávání jsou výchozí hodnoty – dole na kartě přepínatelné pro každé zařízení","ed.soc_estimate":"Odhadovat SOC modulu","ed.balance_gain":"Vyrovnávání podle modulu (experimentální)","ed.balance_gain_h":"Jen se senzorem „Balancing caught up“ doprovodné integrace od 1.2.0 – ve výchozím stavu je vypnutý a je nutné ho v HA zapnout.","ed.replay":"Lišta přehrávání","ed.info":"Info o baterii","ed.more":"Další nastavení","ed.language":"Jazyk","ed.lang_auto":"jako Home Assistant","ed.totals":"Počítadla pro „dovnitř / ven“","ed.totals_h":"Nastavení energie: celá dlouhodobá statistika; BMU: počítadla baterie","ed.tot_energy":"Nastavení energie","ed.tot_bmu":"BMU baterie","ed.power_positive":"Výkon kladný při","ed.pw_discharge":"vybíjení (jako byd_hvs)","ed.pw_charge":"nabíjení","ed.history_days":"Dny v historii HA","ed.history_h":"jak dlouho recorder uchovává data (výchozí 10)","ed.prefix":"Začátek ID entit","ed.prefix_h":"výchozí byd","ed.yaml":"„{key}“ lze nastavit jen v editoru kódu","hist.fine_leg":"jemná kalibrace (zobrazeno − cíl)","hist.fine_tip":"{date}: jemná kalibrace – zobrazeno {a} %, cíl {b} % ({v} bodů)","hist.fine_rest":"dorovnání skončilo na {a} % (cíl {b} %)","hist.fine_low":"do 24 h přesto prázdná: {a} → {b} %","hist.fine_last":"Naposledy jemná kalibrace {date}: zobrazeno {a} % · cíl {b} % ({v} bodů; Ø posledních pěti {m}).","hist.fine_note":"Jemná kalibrace: při malém proudu BMS znovu odhadne stav nabití (cíl) a pomalu k němu posouvá zobrazení. Plus znamená jako u „dole“: ukazoval víc, než v baterii bylo. Jen vodítko, ne měření kapacity – cíl nesedí vždy; někdy do jednoho dne přesto přijde „prázdná“.","hist.jump_y2":"Skok na koncích a odchylka při jemné kalibraci podle BMS (procentní body)","kpi.eta_bad_sub":"zkontrolovat statistiky","kpi.eta_young_sub":"zatím málo dat","kpi.eta_bad_tip":"Víc ven než dovnitř: vybito {o} kWh, ale nabito jen {c} kWh (od {d}) – tolik baterie dodat nemůže, ani kdyby byla na začátku plná. Obvykle chybí část dlouhodobých statistik nebo byl vyměněn měřič. Zkontrolujte v Nastavení → Nástroje → Statistiky (starší verze: Nástroje pro vývojáře → Statistiky).","kpi.eta_young_tip":"Vybito {o} kWh a nabito {c} kWh (od {d}): baterie byla na začátku statistik nabitá. Účinnost bude vypovídající až po dalších nabíjeních.","kpi.tot_meter":"Stav měřičů senzorů: {c} / {o} kWh, {eta} %","kpi.eta_months":"Měsíce, kdy víc vyšlo než vešlo – víc, než může dát plná baterie: {list}.","kpi.eta_months_ok":"Dlouhodobé statistiky tam nesedí, účinnost je proto nejistá – bez těchto měsíců odhadem {eta}. Zkontrolujte v Nastavení → Nástroje → Statistiky (starší verze: Nástroje pro vývojáře → Statistiky).","ver.pkg":"Balíček {v}","ver.stale":"Je nainstalován balíček {neu}, ale tento prohlížeč stále spouští {alt} z mezipaměti. Nová verze je teď stažená: načtěte stránku znovu. Ukazuje-li „Info baterie“ potom stále {alt}: Ctrl+F5 (Mac: Cmd+Shift+R, Safari: Option+Cmd+R), jinak vymažte mezipaměť prohlížeče; v aplikaci Companion „Reset frontend cache“.","bms.p.14":"14 dní","hist.cell_first_n":"začátek (medián: {d})","hist.cell_last_n":"naposledy (medián: {d})","hist.cell_first_none":"začátek","hist.cell_short":"Počet dní v období: {n} – tabulka proto porovnává začátek a konec (medián: {d}).","hist.cell_one":"V období je jen jeden den – zatím není co porovnávat.","ml.lbl":"Zaostávání","ml.even":"vyrovnaný","ml.learn":"učí se {n}/{min}","ml.wait":"čeká","ml.old":"příliš staré","ml.unk":"neznámé","ml.tip":"Experimentální – senzor „Module lag“ doprovodné integrace.","ml.tip_val":"Zaostávání za mediánem modulů své věže: {v} (≈ {p} % kapacity článku, rozpětí ±{sp} Ah; + = méně nabitý, − = více).","ml.tip_meas":"Změřeno {d} při nabíjení na schodu kolem 3,34 V ({a} A), napětí článku opravené o proud × naučený odpor článku.","ml.tip_calc":"Naposledy změřeno {d} ({mw}), od té doby dopočítáno z minut vyrovnávání – proto rozpětí každým dnem roste.","ml.tip_learn":"Ještě se učí odpor jednotlivých článků ze skoků proudu: {n} z {min}. Potom měří při příštím nabíjení přes asi 60 % s nejvýše {a} A.","ml.tip_wait":"Odpor článků naučen ({n} skoků). Čeká na nabíjení přes asi 60 % s nejvýše {a} A.","ml.tip_old":"Poslední měření ({d}) je starší než 6 týdnů – žádná hodnota až do dalšího měření při nabíjení přes asi 60 % s nejvýše {a} A.","ml.tip_unk":"Po výpadku dat delším než 2 hodiny je stav neznámý – až do dalšího měření.","ml.why_strom":"Poslední nabíjení přes schod mělo víc než {a} A – tam měření není ověřené.","ml.why_zellen":"Při posledním nabíjení přešlo schod čistě příliš málo článků.","ml.none":"čeká se","ml.run":"počítá …","ml.err":"chyba","ml.nodata":"žádná data","ml.tip_first":"Zatím žádný běh: první začne asi 3 minuty po zapnutí senzoru nebo po restartu Home Assistantu a načte až 10 dní ze zapisovače.","ml.tip_run":"Právě počítá. První běh načítá až 10 dní ze zapisovače a může trvat několik minut.","ml.tip_err":"Poslední běh ({d}) selhal: {f}. Další pokus za hodinu, podrobnosti v protokolu Home Assistantu.","ml.tip_nomod":"Zapisovač neobsahuje žádné senzory modulů byd_hvs (sensor.byd_tower_…_module_…) – vypnuté nebo vyloučené ze zapisovače? Poslední běh: {d}.","ml.tip_nocell":"Věž {t} vynechána: alespoň jeden modul neměl za poslední hodinu v zapisovači žádné hodnoty článků. Další pokus za hodinu (poslední běh: {d}).","ml.tip_none":"Poslední běh {d}: pro tento modul zatím žádný výsledek. Další běh za hodinu.","dk.ml":"Zaostávání (exp.)","dk.ml_meas":"změřeno {d}","dk.ml_calc":"počítáno od {d}","ed.module_lag":"Zaostávání podle modulu (experimentální)","ed.module_lag_h":"Jen se senzorem „Module lag“ doprovodné integrace od 1.3.0 – ve výchozím stavu je vypnutý; učit se začne až po zapnutí (každou hodinu, z recorderu).","pk.btn":"Balíček","pk.title":"Balíček","pk.tip":"Všechny karty a integrace balíčku s verzí – pro hledání chyb","pk.dot":"Něco nesedí – podrobnosti v okně","pk.wait_all":"Probíhá kontrola …","pk.wait":"kontroluje se …","pk.sum_ok":"Vše v pořádku: žádná stará ani dvakrát načtená karta, integrace nastavené.","pk.sum_warn":{"one":"1 bod nesedí – podrobnosti níže oranžově.","few":"{n} body nesedí – podrobnosti níže oranžově.","other":"{n} bodů nesedí – podrobnosti níže oranžově."},"pk.sec_cards":"Karty","pk.sec_ints":"Integrace","pk.sec_env":"Prostředí","pk.h_card":"Karta · obsah","pk.h_browser":"Prohlížeč","pk.h_server":"Server","pk.h_status":"Stav","pk.h_int":"Integrace · obsah","pk.h_ver":"Verze","pk.need_self":"tato karta","pk.need_btn":"tlačítko „{b}“","pk.need_req":"nutná","pk.need_log":"pro BMS log a historii","pk.v_unk":"neznámá","pk.st_ok":"aktuální","pk.st_old":"stará – načtěte stránku znovu","pk.st_diff":"jiná než na serveru – načtěte stránku znovu","pk.st_off":"není zahrnutá","pk.st_miss":"chybí – tlačítko ji potřebuje","pk.st_dup":"načtená vícekrát ({v}), běží první – zkontrolujte zdroje: balíček zadat jen jednou","pk.st_unk":"běží, nehlásí verzi (před balíčkem 1.55.0)","pk.st_run":"běží","pk.bp_na":"lze ověřit jen s řízením baterie","pk.bp_admin":"lze ověřit jen jako správce","pk.bp_err":"seznam nedostupný","pk.bp_none":"žádné v Home Assistant","pk.bp_ok":"{n} v Home Assistant, všechny aktuální","pk.bp_old":"{n} v Home Assistant, {o} starší – řízení baterie: „Aktualizovat blueprinty“","pk.ist_ok":"nastavená","pk.ist_none":"není nainstalovaná","pk.ist_nosetup":"nainstalovaná, nenastavená","pk.ist_noent":"načtená, ale bez entit","pk.ist_upd":"{v} k dispozici","pk.i_byd":"dodává data článků","pk.i_log":"BMS log, denní archiv, interval dotazování","pk.i_fbm":"2.0: BMS log, denní archiv a řízení","pk.e_ha":"Home Assistant","pk.e_view":"Zobrazení","pk.e_load":"Karty načteny přes","pk.e_loader":"zaváděcí soubor ({p})","pk.e_both":{"one":"zaváděcí soubor ({p}) a 1 samostatný zdroj","few":"zaváděcí soubor ({p}) a {n} samostatné zdroje","other":"zaváděcí soubor ({p}) a {n} samostatných zdrojů"},"pk.e_single":{"one":"1 samostatný zdroj ({p})","few":"{n} samostatné zdroje ({p})","other":"{n} samostatných zdrojů ({p})"},"pk.e_bat":"Baterie","pk.e_admin":"správce","pk.e_user":"není správce","pk.e_app":"aplikace Companion","pk.copy":"Kopírovat pro hledání chyb","pk.copied":"Zkopírováno ✓","pk.copy_fail":"Kopírování není možné","pk.reload":"Načíst stránku znovu","pk.copy_note":"Bez sériového čísla, adres, jmen a ID entit – lze takto vložit do fóra.","pk.n.akku-zellen":"Články baterie","pk.n.akku-steuerung":"Řízení baterie","pk.n.akku-bilanz":"Bilance baterie","pk.n.pv-auswertung-neo":"Vyhodnocení FV Neo","pk.n.pv-statistik":"Statistika FV","pk.n.mppt-heatmap":"Teplotní mapa MPPT","pk.n.sonnen-vorschau":"Solární výhled","pk.n.reiter":"Záložky","pk.n.byd-akku-dashboard":"Řídicí panel „Baterie BYD“","pk.n.daten-import":"Import dat","pk.n.blueprints":"Blueprints","pk.d.akku-zellen":"Články po modulech, odchylka, vyrovnávání, historie a zpráva","pk.d.akku-steuerung":"Automatika, nabíjení ze sítě, vybíjení, funkce a nastavení","pk.d.akku-bilanz":"Co baterie přináší (€), historie, hodí se k systému","pk.d.pv-auswertung-neo":"Nový vzhled: tok energie, dny, měsíce, baterie a záložky","pk.d.pv-statistik":"Výroba, spotřeba a úspora: den, měsíc, rok","pk.d.mppt-heatmap":"Hodinový výnos po stringu","pk.d.sonnen-vorschau":"Solární výnos na další dny, nejlepší čas pro spotřebiče","pk.d.reiter":"Více karet se záložkami k přepínání","pk.d.byd-akku-dashboard":"Baterie, vyhodnocení FV a řízení v jednom zobrazení","pk.d.daten-import":"Převzít stará data z BYD-Loggeru a Solar.web","pk.d.blueprints":"Šablony pro automatizace řízení baterie","ed.paket":"Tlačítko „Balíček“"},
  "pl":{"title":"Ogniwa baterii","title.towers":{"one":"{n} wieża","few":"{n} wieże","many":"{n} wież","other":"{n} wieży"},"no_data":"brak danych","tower":"Wieża {t}","src.battery":"bateria","soc.val":"SOC {soc} %","msg.no_cells":"Brak danych ogniw – czy integracja byd_hvs jest skonfigurowana z opcją „Łącz moduły” (aggregate_modules)?","msg.expected":" Oczekiwane są czujniki takie jak {id}.","msg.silent":"Brak danych ogniw: czujniki byd_hvs istnieją, ale teraz nic nie dostarczają. Czy bateria jest osiągalna? Po ponownym uruchomieniu Home Assistant trwa to kilka minut.","msg.no_byd":"Brak danych ogniw: integracja byd_hvs nie jest skonfigurowana. Zainstaluj ją i dodaj w Ustawienia → Urządzenia oraz usługi.","msg.no_modules":"Brak danych ogniw: byd_hvs jest skonfigurowana, ale czujników takich jak {id} brakuje lub są wyłączone. Włącz „Łącz moduły” (aggregate_modules) w opcjach byd_hvs.","msg.open_byd":"Otwórz byd_hvs","msg.error":"Błąd podczas budowania karty.","kpi.soc":"SOC","kpi.power":"Moc","kpi.voltage":"Napięcie","kpi.spread":"Δ ogniw","kpi.min":"najniższe ogniwo","kpi.max":"najwyższe ogniwo","kpi.temp":"Temperatura","kpi.soh":"Zdrowie (SoH)","kpi.energy":"we / wy (kWh)","kpi.eta":"Sprawność","kpi.since":"od {d}","kpi.tot_src":"Liczniki baterii z ustawień energii od {d}","kpi.tot_bmu":"BMU baterii: {c} / {o} kWh, {eta} % – przy małym obciążeniu mierzy za mało","kpi.total":"łącznie","kpi.day_today":"dziś","kpi.day_yesterday":"wczoraj","kpi.day_tip":"U góry: we / wy w dniu {day} (statystyki Home Assistant). Poniżej: łącznie.","kpi.tot_bmu_life":"Łącznie: liczniki BMU przez cały okres pracy baterii – przy małym obciążeniu mierzą za mało.","kpi.tot_bmu_only":"Liczniki BMU z całego okresu pracy baterii – to nie jest wartość dzienna. Wartości dzienne pokazuje panel Energia, gdy bateria zostanie dodana w ustawieniach energii.","pw.idle":"w spoczynku","pw.charge":"ładuje {p}","pw.discharge":"rozładowuje {p}","watch.label":"Obserwowane:","watch.cell":"Ogniwo {name}","trend.title_short":"Trend najsłabszego ogniwa (minimum dobowe)","trend.collecting":"Zbieranie danych od dziś – po kilku dniach pojawi się tu przebieg.","trend.title":"Trend najsłabszego ogniwa (minimum dobowe, mV względem mediany)","trend.now":"teraz {v} mV","trend.point":"{date}: {v} mV – dotknij, aby odtworzyć dzień","mod.name":"Moduł {m}","mod.name_tower":"Wieża {t} · Moduł {m}","mod.tip":"Dotknij, aby zobaczyć szczegóły: {name}","mi.sum":{"one":"Napięcie modułu = suma {n} ogniwa.","few":"Napięcie modułu = suma {n} ogniw.","many":"Napięcie modułu = suma {n} ogniw.","other":"Napięcie modułu = suma {n} ogniwa."},"mi.soc_src":" SOC {soc} z BMS ({src}) – BYD nie podaje SOC dla poszczególnych modułów.","mi.est":" Szacunkowo ≈ {v} %: {why}.","mi.est_none":" Szacunek: {why}.","mg.lbl":"Wyrównywanie","mg.per":"30 d","mg.exp":"eksp.","mg.tip":"Eksperymentalne – czujnik „Balancing caught up” integracji towarzyszącej. W ciągu 30 dni ten moduł dzięki wyrównywaniu nadrobił {v30} względem mediany swojej wieży (7 dni: {v7}, 90 dni: {v90}; liczba dni: {d}, stan na {bis}). Obliczone z minut wyrównywania w archiwum dziennym × {ma} mA, to nie jest pomiar – nie mówi, gdzie moduł się znajduje. + = nadrobione, − = wyrównywany bardziej niż mediana.","est.rest_only":"tylko w spoczynku (min. 10 min bez ładowania/rozładowania)","est.rest_unknown":"nie można rozpoznać spoczynku","est.flat":"między 10 a 95 % napięcie spoczynkowe LFP jest zbyt płaskie","est.calc":"{soc} % z BMS {sign} {d} mV ÷ {k} mV/% (napięcie spoczynkowe, miarodajne tylko na krańcach)","cell.tip":"{name} (ogniwo {n}): {v} V · {dev} mV względem mediany","cell.tip_tower":"{name} (wieża {t}, ogniwo {n}): {v} V · {dev} mV względem mediany","cell.bal":" · balansowane","tw.bal":"balansowanie: {n}","tw.no_bal":"brak balansowania","bal.show_as":"Pokaż balansowanie jako","bal.dots":"Kropki","bal.bars":"Paski","bal.count":{"one":"{n} ogniwo jest balansowane","few":"{n} ogniwa są balansowane","many":"{n} ogniw jest balansowanych","other":"{n} ogniwa jest balansowane"},"bal.none":"brak aktywnego balansowania","bal.unknown":"Balansowanie nieznane (czujnik wyłączony)","bal.unknown_tip":"W byd_hvs czujnik „Tower 1 Balancing Status” jest domyślnie wyłączony – włącz go w Urządzenia oraz usługi","leg.normal":"w normie","leg.lower":"≥ {mv} mV niżej","leg.median":"— Mediana {v} V","age.none":"Aktualizacja –","age.s":"Aktualizacja {n} s temu","age.min":"Aktualizacja {n} min temu","age.replay":"Odtwarzanie {t}","guide.warn":"{v} V próg ostrzegawczy","guide.brake":"{v} V start hamulca ładowania","scale.title":"Skala słupków ogniw","scale.btn":"⇕ Skala: {label}","scale.auto":"Auto","scale.day":"Dzień","scale.day_range":"Dzień {lo}–{hi} V","scale.custom":"Własna","scale.lo":"Dolna granica skali","scale.hi":"Górna granica skali","scale.hint_auto":"Od tuż poniżej najniższego do tuż powyżej najwyższego ogniwa: pokazuje najmniejsze różnice, ale skacze wraz z wartościami.","scale.hint_day":"Stała: od najniższego do najwyższego ogniwa odtwarzanego dnia – podczas odtwarzania nic nie skacze.","scale.hint_day_wait":"Obowiązuje, gdy tylko u góry zostanie odtworzony dzień; do tego czasu jak Auto.","scale.hint_fixed":"Stała: pokazuje, gdzie bateria znajduje się w wartościach bezwzględnych. Różnice poniżej ok. 10 mV widać wtedy już tylko po kolorach.","poll.btn":"⏱ Odpytywanie","poll.btn_cur":"⏱ Odpytywanie co {s} s","poll.label":"Odpytuj baterię co","poll.min_tip":"Integracja BYD pozwala na minimum {min} s","poll.busy":"trwa zmiana …","poll.cur":"obecnie co {s} s","poll.hint":"Krócej = dokładniej, ale większe obciążenie sterownika baterii. Jeśli równolegle działa logger, przy krótkich odstępach częściej sobie przeszkadzają; poniżej {min} s nie jest możliwe. Ustawienia byd_hvs pozostają bez zmian.","dlg.prev":"poprzedni moduł","dlg.next":"następny moduł","dlg.close":"Zamknij","dlg.cells":"Ogniwa","dlg.hist24":"Historia 24 h","dlg.hist_day":"Historia {day}","dlg.last24":"Ostatnie 24 h","dlg.pick_time":"Wybierz moment","dlg.now_btn":"Teraz","dlg.grid":"Przegląd ogniw","dlg.grid_hint":"dotknięcie = wyróżnienie w historii","dlg.temps":"Temperatury","dlg.live":"teraz","dlg.at":"Stan o {time}","dlg.at_soc":"Stan o {time} · SOC {soc} %","dlg.no_cells":"Brak danych ogniw dla tego modułu – czujnik {id} obecnie nic nie dostarcza.","dlg.median":"Mediana {v} V","dlg.median_tower":"Mediana wieży {v} V","dlg.sel_hint":"Dotknij ogniwa, aby zobaczyć szczegóły","dlg.sel_ext":" · 24 h: min. {min} V ({tmin}), maks. {max} V ({tmax})","dlg.sensors":{"one":"{n} czujnik","few":"{n} czujniki","many":"{n} czujników","other":"{n} czujnika"},"dk.avg":"Ø napięcie","dk.vs_all":"względem mediany ogólnej","dk.vs_tower":"względem mediany wieży","dk.delta":"Δ w module","dk.bal":"Balansowanie","dk.bal_n":{"one":"{n} ogniwo","few":"{n} ogniwa","many":"{n} ogniw","other":"{n} ogniwa"},"dk.bal_none":"brak","dk.mod_v":"Napięcie modułu","dk.soc":"SOC (BMS)","dk.soc_tip":"z BMS ({src}) – BYD nie podaje SOC dla poszczególnych modułów","dk.soc_est":"SOC szacowany","dk.mg":"Wyrównywanie 30 d (eksp.)","dk.mg_sub":"7 d {v7} · 90 d {v90}","dcell.tip":"{name}: {v} V · {dev} mV względem mediany","hist.loading":"Ładowanie historii …","hist.err":"Historia niedostępna","hist.empty":"Brak zapisanej historii – HA zbiera wartości przy każdym odpytaniu.","line.watch":"obserwowane","line.weakest":"najsłabsze","line.selected":"wybrane","leg.all":"wszystkie ogniwa","leg.med":"Mediana","leg.med_tower":"Mediana wieży","leg.since":"od {time}","rp.play":"Odtwórz dzień","rp.pause":"Pauza","rp.prev":"Poprzedni dzień","rp.next":"Następny dzień","rp.live":"Na żywo","rp.slider":"Moment dnia","rp.hint":"Wybierz dzień i odtwórz go – ogniwa, wskaźniki i widok szczegółowy pokażą wtedy wybrany moment.","rp.today":"Dziś","rp.yesterday":"Wczoraj","rp.today_tip":"dziś do teraz","rp.chip_tip":"Rozrzut do {sp} mV · najniższe ogniwo {lo} V","rp.cal":"Kalendarz: wszystkie dni w archiwum","rp.loading":"ładowanie {day} …","rp.no_data":"Brak wartości ogniw dla {day}.","rp.err_load":"Nie można wczytać dnia","cal.prev":"Poprzedni miesiąc","cal.next":"Następny miesiąc","cal.tip":"Rozrzut do {sp} mV · najniższe ogniwo {lo} V · stan naładowania {a}–{b} %","cal.ok":"Rozrzut < 200 mV","cal.ha":"tylko historia HA","mm.title":"Min./maks. na ogniwo","mm.off":"Wył.","mm.today":"Dziś","mm.24h":"24 h","mm.reset":"Od resetu","mm.reset_btn":"Resetuj teraz","mm.hint":"Czerwony do wartości minimalnej, żółty do bieżącej, zielony do maksymalnej w okresie.","mm.lo":"Minimum","mm.cur":"teraz","mm.hi":"Maksimum","mm.p_today":"Min./maks. od północy","mm.p_24h":"Min./maks. z ostatnich 24 h","mm.p_reset":"Min./maks. od {when}","mm.p_replay":"Min./maks. odtwarzanego dnia","mm.loading":"Wczytywanie min./maks.…","cell.mm":" · minimum {lo} V · maksimum {hi} V","bms.btn":"Log BMS","bms.title":"Dziennik zdarzeń BMS","bms.loading":"ładowanie …","bms.missing":"Nie ma jeszcze listy zdarzeń ({url}). Powstanie, gdy integracja towarzysząca po raz pierwszy odczyta dziennik BMS.","bms.count":"{n} zdarzeń · stan {t}","bms.cal_last":"Ostatnia dokładna kalibracja SOC: {t} ({soc}) · {n} w 30 dni","bms.fault_last":"Ostatni błąd: {t}","bms.no_fault":"Brak błędów w dzienniku","bms.clock_ahead":"Zegar baterii spieszy się o {d}","bms.clock_behind":"Zegar baterii spóźnia się o {d}","bms.run":"Ostatni odczyt: {t}","bms.f.all":"Wszystkie","bms.f.cal":"Kalibracja","bms.f.chg":"Ładowanie/rozładowanie","bms.f.bal":"Wyrównywanie","bms.f.err":"Błędy","bms.f.sys":"System","bms.p.7":"7 dni","bms.p.30":"30 dni","bms.p.90":"90 dni","bms.p.all":"Wszystko","bms.p_note":"Sprzed ostatnich {d} dni lista zawiera tylko dokładne kalibracje, błędy, włączenia/wyłączenia i firmware.","bms.more":"Pokaż {n} więcej","bms.none":"Brak zdarzeń w tym wyborze.","bms.raw":"Dane surowe","bms.offset":"czas poprawiony o {d} (zegar baterii)","bms.note":"Czasy lokalne. Wpisy z ostatnich dni są poprawione o odchyłkę zegara baterii, starsze są w czasie zegara baterii. Dotknij wpisu, aby zobaczyć dane surowe. Kalibracja dokładna: stan naładowania nie skacze. „wyświetlane” to stan naładowania według BMS (liczba całkowita), „cel” to wartość według napięcia ogniw. Potem BMS stopniowo dociąga wskazanie. „reszta” na końcu kalibracji pozostała otwarta.","bms.soc":"SOC {v} %","bms.soc_cal":"wyświetlane {a} % · cel {b} %","bms.soc_cal_rest":"wyświetlane {a} % · cel {b} % (reszta)","bms.soc_jump":"SOC {a} → {b} %","bms.clock_set":"zegar ustawiony na {t}","bms.warn":"Ostrzeżenie {n}: {w}","bms.fault":"Słowo błędu {v}","bms.nr_u":"najwyższe ogniwo nr {a} · najniższe nr {b}","bms.nr_t":"najcieplejszy czujnik nr {a} · najzimniejszy nr {b}","bms.nr_mod":"{n} (moduł {m})","poll.off":"Wył.","poll.cur_off":"wył. – obowiązuje interwał byd_hvs","poll.no_logger":"Interwał odpytywania ustawia integracja towarzysząca „BYD HVS/HVM Logger”. Bez niej obowiązuje interwał z opcji byd_hvs.","poll.open_opts":"Otwórz opcje byd_hvs","info.btn":"Info bateria","info.title":"Info bateria","info.total":"Razem","info.bms":"BMS {t}","info.serial":"Numer seryjny","info.type":"Typ","info.type_val":"{type} · {t} × {m} modułów · {kwh} kWh","info.soc":"SOC","info.soh":"SOH","info.u_int":"Napięcie (wewn.)","info.u_link":"Napięcie (link)","info.current":"Prąd","info.power":"Moc ładowania/rozładowania","info.uminmax":"Umin / Umax","info.uavdiff":"Uśr / Uróżn","info.temps":"Tmin / Tmax","info.t_bat":"Temperatura baterii","info.charged":"łącznie naładowano","info.discharged":"łącznie rozładowano","info.eta":"Sprawność","info.src_since":"ustawienia energii, od {d}","info.src_energy":"ustawienia energii","info.bmu_charged":"łącznie naładowano (BMU)","info.bmu_discharged":"łącznie rozładowano (BMU)","info.bmu_eta":"Sprawność (BMU)","info.bal":"Ogniwa w wyrównywaniu","info.fw":"Firmware BMU / BMS","info.pt":"Tabela parametrów (PT)","info.state":"Stan","info.inverter":"Falownik","info.modules":"Moduły","info.mod":"Moduł","info.col_u":"U","info.col_minmax":"Umin / Umax (V)","info.col_avdiff":"Uśr / Uróżn","info.col_t":"T","info.col_bal":"Wyr.","info.col_soc":"SOC","info.copy":"Kopiuj jako tekst","info.copied":"skopiowano ✓","info.soc_tip":"SOC modułu to tylko szacunek – w spoczynku i poniżej 10 % lub powyżej 95 %; pomiędzy napięcie LFP jest zbyt płaskie.","info.no_logger":"Nie znaleziono integracji towarzyszącej „BYD HVS/HVM Logger”: bez niej brak przycisku Log BMS i przebiegu. Zainstaluj ją i dodaj w Ustawienia → Urządzenia oraz usługi. Jeśli jej tam nie ma, uruchom raz ponownie Home Assistant.","info.no_logger_link":"Instrukcja","info.no_bal":"Czujnika {id} brakuje lub jest wyłączony (w byd_hvs domyślnie wyłączony). Bez niego karta nie pokaże, które ogniwa są właśnie balansowane. Włącz go wśród encji byd_hvs, po jednym na wieżę.","bms.read_off":"Odczyt wyłączony (integracja towarzysząca)","bms.next":"Następny odczyt {t} (co {h} h)","bms.reading":"Odczyt trwa od {t}","bms.next_soon":"wkrótce","bms.read_recent":"uruchomiono {m} min temu – poniżej 2 h zwykle nie ma nic nowego","bms.read_now":"Odczytaj teraz","bms.read_started":"Odczyt uruchomiony – nowe wpisy pojawią się za kilka minut.","bms.read_failed":"Odczyt niemożliwy","rpg.power":"Moc (− = ładowanie)","rpg.tip":"Dotknij lub przeciągnij, aby wybrać czas","rpg.aria":"Przebieg dzienny mocy, stanu naładowania i balansowania","info.retro":"Dodaj moduł …","rf.title":"Dodanie lub wymiana modułu","rf.rule":"BYD: nowy moduł dodawać tylko wtedy, gdy bateria jest między 25 a 35 %. Wszystkie moduły wieży mogą się różnić najwyżej o 5 %; nowe moduły przychodzą z ok. 30 %. W przeciwnym razie możliwa jest przejściowa utrata pojemności i skoki SOC. Dotyczy także wymiany modułu.","rf.src":"Źródło: BYD Battery-Box Premium HVS/HVM Service Guideline V1.5, rozdziały 2.7 i 3.2.","rf.tower":"Wieża","rf.target":"Docelowy SOC","rf.target_hint":"Wartość z tabeli w instrukcji BYD (napięcie nowego modułu → SOC), w przeciwnym razie 30 %. Okno: cel ± 5 %.","rf.meas":"Nowy moduł, zmierzony (opcjonalnie)","rf.meas_hint":"Napięcie nowego modułu z multimetru – tylko do porównania","rf.ready":"Gotowe do montażu – {tower} ma {soc} % (okno {lo}–{hi} %)","rf.down":"Jeszcze nie gotowe: {tower} ma {soc} % – rozładować do {ziel} %{kwh}","rf.up":"Jeszcze nie gotowe: {tower} ma {soc} % – naładować do {ziel} %{kwh}","rf.kwh":" (≈ {kwh} kWh)","rf.nosoc":"Nie można odczytać SOC","rf.c_soc":"SOC {tower}","rf.c_soc_val":"{soc} % · cel {ziel} % ({lo}–{hi} %)","rf.c_state":"Stan","rf.st_rest":"w spoczynku – napięcia porównywalne","rf.st_short":"w spoczynku od niedawna – napięcia porównywalne po 10 min","rf.st_flow":"{pw} – napięcia porównywalne dopiero po 10 min spoczynku","rf.unknown":"nieznany","rf.c_full":"Ostatnie pełne naładowanie","rf.full_now":"właśnie pełna","rf.full_today":"dziś, {time}","rf.full_ago":{"one":"{n} dzień temu ({date})","few":"{n} dni temu ({date})","many":"{n} dni temu ({date})","other":"{n} dnia temu ({date})"},"rf.full_none":"nie w ostatnich {n} dniach","rf.full_tip":"Wcześniej raz naładować do 100 % – wtedy SOC z BMS jest najdokładniejszy.","rf.c_mods":"Moduły między sobą","rf.c_mods_val":"{lo}–{hi} V na ogniwo (rozrzut {d} mV)","rf.new_row":"nowy (zmierzony)","rf.col_u":"Napięcie","rf.col_avg":"Ø na ogniwo","rf.col_d":"wzgl. Ø wieży","rf.meas_warn":"Zmierzone napięcie wyraźnie różni się od istniejących modułów – sprawdź pomiar i SOC.","rf.meas_note":"Napięcia służą tylko do kontroli: między 10 a 95 % napięcie spoczynkowe LFP jest bardzo płaskie, a multimetry mają często tolerancję 0,5 % lub więcej. Decyduje SOC. Napięcia są porównywalne tylko w spoczynku.","rf.steps_h":"Jak to zrobić","rf.s1":"Kilka dni wcześniej raz naładować do 100 %.","rf.s2":"Doprowadzić do celu: przez „Doprowadź do celu i utrzymaj” (Fronius GEN24), sterowaniem baterią („Rozładuj” lub „Ładuj z sieci” z docelowym SOC) – albo poczekać, aż zużycie domu rozładuje baterię.","rf.s3":"Gdy pojawi się „Gotowe do montażu”: montaż według instrukcji BYD, najlepiej przez instalatora. Następnie dostosować liczbę modułów w BYD Be Connect (wg BYD po każdej zmianie liczby modułów).","rf.s4":"Potem sprawdzić w tej karcie, czy ogniwa nowego modułu pasują do pozostałych, i raz w pełni naładować baterię. Przebieg pokazuje „Przebieg i raport”.","rf.ready_out":"W oknie docelowym ({lo}–{hi} %), ale poza 25–35 % – BYD podaje 25–35 %. Montować tak tylko, jeśli instrukcja BYD podaje tę wartość. ({tower}: {soc} %)","rf.ctl_h":"Doprowadź do celu i utrzymaj (Fronius GEN24)","rf.ctl_info_down":"Zużycie domu rozładuje baterię do {ziel} % (≈ {kwh} kWh – zależnie od zużycia kilka godzin), potem rezerwa awaryjna utrzyma ją na tym poziomie. Ładowanie (PV i sieć) pozostaje zablokowane do wybranej godziny.","rf.ctl_info_up":"Ładuje z sieci do {ziel} % (≈ {kwh} kWh, moc ze sterowania baterią), potem rezerwa awaryjna utrzymuje poziom, a ładowanie pozostaje zablokowane do wybranej godziny.","rf.ctl_info_ok":"Utrzymuje baterię na {ziel} %: w dół rezerwa awaryjna, w górę blokada ładowania – do wybranej godziny.","rf.ctl_until":"Utrzymuj do","rf.ctl_start":"Uruchom …","rf.ctl_confirm":"Uruchomić ładowanie i utrzymanie z blokadą ładowania – cel {ziel} %, do {until}? Blokada ładowania to ustawienie Modbus: gdy Home Assistant przestanie działać, ładowanie zostaje zablokowane. Przy awarii sieci falownik zwalnia tylko rozładowanie. Jeszcze nie testowane na prawdziwej instalacji – najpierw wykonaj test z instrukcji.","rf.ctl_until_bad":"„Utrzymuj do” musi być co najmniej 5 minut w przyszłości.","rf.ctl_yes":"Tak, uruchom","rf.ctl_no":"Anuluj","rf.ctl_busy_btn":"Uruchamianie …","rf.ctl_run":"Trwa – cel {ziel} %, utrzymuje do {until}.","rf.ctl_ph_charge":"Ładuje teraz z sieci do {ziel} % – potem ładowanie zostanie zablokowane.","rf.ctl_ph_block":"✓ Ładowanie zablokowane (PV i sieć), w dół utrzymuje rezerwa awaryjna.","rf.ctl_ph_leak":"Uwaga: bateria ładuje się mimo blokady – blokada najwyraźniej nie działa w tym falowniku.","rf.ctl_ph_wait":"Ustawianie blokady ładowania …","rf.ctl_stop":"Zakończ","rf.ctl_busy":"Ładowanie i utrzymanie już działa bez blokady ładowania (do {until}) – najpierw zakończ je w sterowaniu baterią.","rf.ctl_stale":"Blokada ładowania z ostatniego przebiegu jest nadal aktywna – automatyzacja „blokada ładowania” zaraz ją zwolni.","rf.ctl_admin":"Uruchamiać i kończyć mogą tylko administratorzy.","rf.ctl_multi":"Sterowanie korzysta z SOC całej baterii, nie tylko wybranej wieży.","rf.ctl_err":"Nie uruchomiono: {e}","rf.ctl_not_set":"Cel, „utrzymuj do” lub blokada ładowania nie dotarły do Home Assistant.","rf.ctl_ph_stuck":"Blokada ładowania nie działa od 3 minut – czy automatyzacja „blokada ładowania” (fronius_akku_ladesperre) jest skonfigurowana i włączona? Do tego czasu PV może ładować baterię.","info.hist":"Przebieg i raport …","hist.title":"Przebieg i raport","hist.intro":"Odchylenie każdego modułu od mediany jego wieży przy najniższym SOC każdego dnia – tam widać słabe moduły i ogniwa. Nowy lub wymieniony moduł powinien po montażu zrównać się z pozostałymi.","hist.kind_min":"najniższe ogniwo","hist.kind_avg":"Ø modułu","hist.days":{"one":"{n} dzień","few":"{n} dni","many":"{n} dni","other":"{n} dnia"},"hist.all":"wszystko","hist.no_logger":"Przebieg wymaga archiwum dziennego (integracja towarzysząca „BYD HVS/HVM Logger” od 0.4.0 – lub archiv/akku_archiv.py).","hist.no_data":"W archiwum nie ma jeszcze wartości modułów. Powstają od następnej nocy (skrypt archiwum od wersji 1.1.0); starsze dni skrypt dolicza stopniowo.","hist.no_range":"Brak wartości w tym okresie.","hist.y_min":"najniższe ogniwo modułu względem mediany wieży (mV)","hist.y_avg":"średnia ogniw modułu względem mediany wieży (mV)","hist.tip":"{date}: {name} {v} mV (SOC {soc} %)","hist.count":{"one":"{n} dzień","few":"{n} dni","many":"{n} dni","other":"{n} dnia"},"hist.first":"początek","hist.last":"ostatnio","hist.change":"zmiana","hist.rep_h":"Raport stanu","hist.rep_text":"Dla instalatora lub BYD: aktualne wartości, moduły, przebieg dla każdego modułu, najsłabsze ogniwa, wyrównywanie, pojemność, trend najsłabszego ogniwa i log BMS w jednym pliku. Otwórz w przeglądarce i wydrukuj jako PDF.","hist.rep_dl":"Pobierz raport (HTML)","rep.title":"Raport stanu baterii","rep.created":"Utworzono {t}","rep.now":"Bieżące wartości","rep.hist":"Moduły przy najniższym SOC dnia","rep.hist_min":"Najniższe ogniwo modułu względem mediany wieży (mV)","rep.hist_avg":"Średnia ogniw modułu względem mediany wieży (mV)","rep.table":"Wartości z ostatnich {n} dni – najniższe ogniwo modułu względem mediany (mV)","rep.day":"Dzień","rep.soc":"SOC","rep.trend_val":"{da}: {a} mV, {db}: {b} mV.","rep.bms":"Log zdarzeń BMS","rep.errors":"Błędy (ostatnie {n} dni)","rep.no_errors":"brak","rep.footer":"Utworzono za pomocą HA BYD HVS/HVM Logger (karta ogniw {v}). Wartości z BMS przez integrację byd_hvs; wartości modułów w chwili najniższego SOC dnia (archiwum dzienne).","rep.xh_hint":"Wskazówka: najedź myszą na wykres (na telefonie dotknij lub przesuń palcem) – okienko pokaże wszystkie wartości z tego dnia. Pojęcia podkreślone kropkami i liczby w ich wierszach i kolumnach wyjaśniają się tak samo.","rx.type":"Typ baterii według BMS, wieże × moduły na wieżę i wynikająca z tego pojemność znamionowa (wartość znamionowa typu × liczba modułów).","rx.soc":"Stan naładowania (SOC) według BMS.","rx.soh":"Stan zdrowia (SOH) według BMS: szacowana część pojemności znamionowej, która jest jeszcze użyteczna.","rx.uminmax":"Najniższe i najwyższe napięcie ogniwa; poniżej, o które ogniwo chodzi (np. M2.7 = moduł 2, ogniwo 7).","rx.uavdiff":"Średnia wszystkich napięć ogniw / różnica między najwyższym a najniższym ogniwem.","rx.temps":"Najniższa i najwyższa temperatura, jaką BMS mierzy w modułach.","rx.e_in":"Energia do baterii według licznika baterii w ustawieniach energii Home Assistanta, od podanego miesiąca.","rx.e_out":"Energia z baterii według licznika baterii w ustawieniach energii Home Assistanta, od podanego miesiąca.","rx.e_eta":"Rozładowano podzielone przez naładowano, z tych samych liczników.","rx.bmu_in":"Energia do baterii według licznika BMU przez cały okres pracy baterii. Przy małym obciążeniu mierzy za mało.","rx.bmu_out":"Energia z baterii według licznika BMU przez cały okres pracy baterii. Przy małym obciążeniu mierzy za mało.","rx.bmu_eta":"Rozładowano podzielone przez naładowano według liczników BMU, które przy małym obciążeniu mierzą za mało.","rx.bal":"Ogniwa, które BMS właśnie wyrównuje: rozładowuje przez rezystory ogniwa stojące wyżej niż pozostałe, aby wszystkie były na tym samym poziomie.","rx.fw":"BMU: sterowanie całą baterią. BMS: sterowanie każdą wieżą.","rx.col_u":"Napięcie modułu: suma napięć jego ogniw.","rx.col_minmax":"Najniższe i najwyższe napięcie ogniwa w module.","rx.col_avdiff":"Średnia napięć ogniw modułu / różnica między najwyższym a najniższym ogniwem.","rx.col_t":"Od najniższej do najwyższej temperatury w module.","rx.h_day":"Wszystkie wartości w wierszu pochodzą z chwili najniższego stanu naładowania tego dnia.","rx.h_soc":"Najniższy stan naładowania dnia.","rx.h_mod":"Moduł {m}: najniższe ogniwo modułu względem mediany wszystkich ogniw wieży, w mV. Żółty od {w} mV poniżej, czerwony od {a} mV.","rx.h_lo":"Najniższe ogniwo {v} mV poniżej mediany wieży, przy najniższym stanie naładowania dnia ({soc}).","rx.h_hi":"Najniższe ogniwo {v} mV powyżej mediany wieży, przy najniższym stanie naładowania dnia ({soc}).","rx.h_eq":"Najniższe ogniwo dokładnie na medianie wieży, przy najniższym stanie naładowania dnia ({soc}).","rx.h_ok":"Bez zastrzeżeń: żółty dopiero od {w} mV poniżej mediany.","rx.c_cell":"Ogniwo (np. M2.7 = moduł 2, ogniwo 7), najsłabsze najpierw.","rx.c_first":"Mediana na początku okresu (liczba dni w nagłówku kolumny): odchylenie ogniwa od mediany wieży.","rx.c_last":"Mediana na końcu okresu (liczba dni w nagłówku kolumny): odchylenie ogniwa od mediany wieży.","rx.c_change":"Ostatnia wartość minus początek. Żółty od spadku o 20 mV, czerwony od 50 mV: ogniwo zostaje w tyle za wieżą.","rx.b_avg":"Ile minut dziennie każde ogniwo modułu było średnio wyrównywane, we wszystkich dniach okresu.","rx.b_days":"Odsetek dni, w których BMS w ogóle wyrównywał coś w tym module.","rx.b_cells":"W dni z wyrównywaniem: ile ogniw modułu średnio w nim uczestniczyło.","rx.k_date":"Dzień, w którym pomiar się zakończył.","rx.k_dir":"Naładowano od pustego do pełnego lub pobrano od pełnego do pustego.","rx.k_kwh":"Zmierzona energia między pustym a pełnym; energia w przeciwnym kierunku jest już odjęta.","rx.k_pct":"Zmierzona energia podzielona przez pojemność znamionową.","rx.k_h":"Jak długo trwał pomiar od pustego do pełnego lub od pełnego do pustego.","rx.k_soc":"Stan naładowania według BMS w chwili rozpoznania pustego lub pełnego. Daleko od 1 % lub 100 % oznacza, że wskazanie było błędne.","rx.k_other":"Energia w przeciwnym kierunku podczas pomiaru – w kWh już odjęta.","rx.cap_min":"Dla każdego modułu najniższe ogniwo minus mediana wszystkich ogniw wieży. Mediana to wartość środkowa – pojedyncze słabe ogniwo prawie jej nie przesuwa.","rx.cap_avg":"Średnia wszystkich ogniw modułu minus mediana wieży. Jeśli cały moduł stoi niżej, widać to tutaj; pojedyncze słabe ogniwo raczej przy „{k}”.","rx.cap_bal":"Wyrównywanie: BMS rozładowuje przez rezystory ogniwa stojące wyżej niż pozostałe, aby wszystkie były na tym samym poziomie.","rx.cap_cap":"Pusty: najniższe ogniwo osiąga ≈ 2,85 V, BMS ustawia 1 %. Pełny: najwyższe ogniwo osiąga ≈ 3,65 V, BMS ustawia 100 %.","rx.cap_jump":"O ile punktów procentowych BMS przesuwa swój stan naładowania, gdy rozpozna pusty (czerwony) lub pełny (zielony) – np. z 13 na 1 %. Im większy, tym bardziej wskazanie wcześniej odbiegało.","rx.trend":"Dobowe minimum najsłabszego ogniwa względem mediany, ze statystyk długoterminowych Home Assistanta. Przerywane: próg ostrzeżenia (żółty) i próg alarmu (czerwony).","rep.tip_warn":"Żółty: {v} mV lub więcej poniżej mediany wieży (próg ostrzeżenia)","rep.tip_bad":"Czerwony: {v} mV lub więcej poniżej mediany wieży (próg alarmu)","hist.v_mod":"Moduły","hist.v_bal":"Wyrównywanie","hist.v_cap":"Pojemność","hist.bal_intro":"Podczas wyrównywania BMS rozładowuje pojedyncze ogniwa przez rezystory, aby wszystkie były na tym samym poziomie – to ogniwa, które stoją wyżej niż pozostałe. Dla każdego modułu widać, ile minut dziennie jego ogniwa były średnio wyrównywane (średnia krocząca z 7 dni). Moduł, który prawie nie jest wyrównywany, gdy pozostałe są wyrównywane dużo, stoi niżej niż pozostałe.","hist.cap_intro":"Mierzona jest energia, która między pustym a pełnym akumulatorem rzeczywiście do niego weszła lub z niego wyszła. Pusty: najniższe ogniwo osiąga ≈ 2,85 V – BMS ustawia stan naładowania na 1 %. Pełny: najwyższe ogniwo osiąga ≈ 3,65 V – BMS ustawia go na 100 %. O tym, co jest użyteczne, decyduje więc najniższe i najwyższe ogniwo. Dla porównania pojemność znamionowa i, linią przerywaną, energia oddana przy rozładowaniu na 100 % wskazania SOC (między 30 a 95 %) – jeśli wskazanie jest dobre, jest bliska pojemności użytecznej. Jeśli BMS się myli, jego stan naładowania skacze na końcach (dolny wykres).","hist.mk_fw":"FW","hist.mk_fw_l":"aktualizacja oprogramowania","hist.mk_sn":"SN","hist.mk_sn_l":"zmiana numeru seryjnego (wymieniony moduł?)","hist.mk_err":"!","hist.mk_err_l":"błąd według BMS","hist.mk_fail":"nieudana","hist.mk_own":"brązowy: własne oznaczenie","hist.mk_ends_u":"kreski na dole: pusty według BMS","hist.mk_ends_o":"kreski na górze: pełny według BMS","hist.mk_u":"pusty według BMS ({a} → {b} %)","hist.mk_o":"pełny według BMS ({a} → {b} %)","hist.bal_y":"Wyrównywanie na ogniwo (minuty dziennie, średnia krocząca z 7 dni)","hist.bal_tip":"{date}: {name} {v} min na ogniwo (tego dnia {d} min)","hist.bal_avg":"Ø minut na ogniwo i dzień","hist.bal_days":"Dni z wyrównywaniem","hist.bal_cells":"Wyrównywane ogniwa (Ø)","hist.bal_low":"Moduł {m} jest wyrównywany znacznie rzadziej niż pozostałe – jego ogniwa stoją niżej niż ogniwa innych modułów.","hist.ix_none":"Brak wartości – skrypt archiwum dziennego od wersji 1.2.0 oblicza je dla wszystkich dni (do 25 s na przebieg).","hist.cap_l":"naładowano pusty → pełny","hist.cap_v":"pobrano pełny → pusty","hist.cap_scale":"na 100 % wskazania SOC (rozładowanie 30–95 %)","hist.cap_scale_tip":"{date}: {v} kWh na 100 % wskazania SOC (rozładowanie między 30 a 95 %, średnia z 30 dni)","hist.cap_tip":"{date}: {dir} {v} kWh ({p} % pojemności znamionowej)","hist.cap_nom":"pojemność znamionowa {v} kWh","hist.cap_last":"Ostatnio {dir}: {v} kWh dnia {date} – {p} % pojemności znamionowej ({n} kWh).","hist.cap_scale_last":"Przy rozładowaniu między 30 a 95 % oddano ostatnio ≈ {v} kWh na 100 % wskazania SOC.","hist.cap_thru":"Pobrano w okresie: {v} kWh ≈ {c} pełnych cykli.","hist.cap_src_wr":"Energia z liczników baterii falownika ({n} z {m} dni) – według BMS byłoby o {p} % mniej.","hist.cap_src_bms":"Energia według BMS (byd_hvs). Przy małym obciążeniu BMS może mierzyć za mały prąd (zmierzone na HVS 12,8) – dokładniejsze są liczniki baterii falownika (integracja towarzysząca od 0.5.0).","hist.cap_none":"Brak pomiaru w okresie: akumulator musi być raz pusty (najniższe ogniwo ≤ 2,865 V poniżej 30 % lub SOC ≤ 2 % – wtedy BMS ustawia 1 %), a potem pełny (najwyższe ogniwo ≥ 3,64 V lub SOC ≥ 99,5 %) – lub odwrotnie – z pełnymi dniami archiwum pomiędzy i prawie bez energii w przeciwnym kierunku.","hist.cap_how":"Jak powstaje pomiar: raz całkowicie rozładować akumulator – najlepiej małym, równomiernym prądem (≈ 0,2 C{kw}), aż BMS przeskoczy na 1 % – a potem bez przerwy naładować do pełna, lub odwrotnie. Jeśli falownik zatrzyma się wcześniej na swoim minimalnym stanie naładowania lub na rezerwie awaryjnej, punkt „pusty” nie powstanie – jeśli się je w tym celu obniży, należy je potem przywrócić.","hist.cap_y":"Energia między pustym a pełnym (kWh)","hist.jump_y":"Skok stanu naładowania na końcach według BMS (punkty procentowe)","hist.jump_u":"na dole (pusty)","hist.jump_o":"na górze (pełny)","hist.jump_tip":"{date}: {kind} {a} → {b} % ({v} pkt)","hist.jump_last":"Ostatnio pusty {date}: BMS pokazywał jeszcze {a} % i ustawił {b} % ({v} pkt; Ø ostatnich pięciu {m}).","hist.jump_none":"Brak skoków i kalibracji dokładnych – pochodzą z logu BMS (część pakietu bmslog lub integracja towarzysząca od 0.3.0).","hist.col_date":"Data","hist.col_dir":"Pomiar","hist.col_pct":"znamionowej","hist.col_h":"Czas","hist.col_soc":"SOC według BMS","hist.col_other":"Przeciwny kierunek (kWh)","rep.bal":"Wyrównywanie – ostatnie 365 dni","rep.cap":"Pojemność","rep.marks":"Oznaczenia","hist.cap_soh":"Stan zdrowia według BMS (SoH): {v} % – to byłoby ≈ {k} kWh.","hist.v_cell":"Ogniwa","hist.cell_intro":"Odchylka każdego ogniwa wybranego modułu od mediany jego wieży przy najniższym stanie naładowania dnia. Domyślnie tylko dni, w których stan naładowania spadł do 10 % – tylko one są porównywalne, bo im niższy stan naładowania, tym większe odchylki. Kolorem cztery najsłabsze ogniwa; tabela porównuje medianę pierwszych i ostatnich 7 dni.","hist.cell_y":"Ogniwo względem mediany wieży przy najniższym stanie naładowania (mV)","hist.cell_cmp":"dni do 10 %","hist.cell_all":"wszystkie dni","hist.cell_rest":"pozostałe ogniwa","hist.cell_tip":"{date}: {name} {v} mV (stan naładowania {soc} %)","hist.cell_first":"początek (mediana 7 dni)","hist.cell_last":"ostatnio (mediana 7 dni)","hist.cell_none_cmp":"W okresie nie ma dni, w których stan naładowania spadł do 10 % – pokazane są wszystkie dni.","hist.col_cell":"Ogniwo","hist.cd_none":"Brak wartości dla ogniw – skrypt archiwum dziennego od wersji 1.3.0 oblicza je dla wszystkich dni (do 25 s na przebieg).","rep.cells":"Najsłabsze ogniwa – {name} (dni ze stanem naładowania do 10 %)","hist.zn_tip":{"one":"wymuszone doładowanie z sieci","few":"{n} wymuszone doładowania z sieci","many":"{n} wymuszonych doładowań z sieci","other":"{n} wymuszonego doładowania z sieci"},"hist.zn_leg":{"one":"czerwona kropka: {n} wymuszone doładowanie w okresie (falownik doładowuje z sieci poniżej rezerwy; z wartości godzinowych)","few":"czerwone kropki: {n} wymuszone doładowania w okresie (falownik doładowuje z sieci poniżej rezerwy; z wartości godzinowych)","many":"czerwone kropki: {n} wymuszonych doładowań w okresie (falownik doładowuje z sieci poniżej rezerwy; z wartości godzinowych)","other":"czerwone kropki: {n} wymuszonego doładowania w okresie (falownik doładowuje z sieci poniżej rezerwy; z wartości godzinowych)"},"rpg.forced":"wymuszone doładowanie","rpg.forced_tip":"doładowanie do rezerwy {a}–{b} · ~{wh} Wh","bms.v.list":"Lista","bms.v.months":"Miesiące","bms.m.months":{"one":"{n} miesiąc","few":"{n} miesiące","many":"{n} miesięcy","other":"{n} miesiąca"},"bms.m.month":"Miesiąc","bms.m.cal":"Kalibracja dokładna","bms.m.rough":"Kalibracja zgrubna","bms.m.ju":"Skok na dole (liczba · śr. punkty)","bms.m.jo":"Skok na górze (liczba · śr. punkty)","bms.m.bal":"Wyrównywanie śr. min na ogniwo i dzień","bms.m.err":"Błędy","bms.m.fw":"Firmware (dni)","bms.m.on":"Włączenia","bms.m.none":"W dzienniku BMS nie ma jeszcze zdarzeń.","bms.m.note":"Na miesiąc z całego dziennika BMS: kalibracje dokładne, skoki stanu naładowania na końcach, błędy, aktualizacje firmware i włączenia. Wyrównywanie pochodzi z archiwum dziennego (średnia wszystkich modułów), bo dziennik BMS podaje zdarzenia wyrównywania tylko z ostatnich {d} dni.","pop.bilanz":"Bilans","pop.bilanz_t":"Bilans baterii","pop.steuerung":"Sterowanie","pop.steuerung_t":"Sterowanie baterią","card.name":"Ogniwa baterii (BYD HVS/HVM)","card.desc":"Wszystkie ogniwa baterii BYD (1–3 wieże) według modułów, z odchyleniem, wyrównywaniem i przebiegiem 24 h","tw.link":"Link {v} V","tw.link_tip":"Napięcie na linku (wyjście wieży do falownika)","tw.cut":"odłączona","tw.cut_tip":"Link tej wieży nie ma prawie żadnego napięcia, a inna wieża ma: wieża jest odłączona od magistrali (np. pełna lub ogniwo za wysoko) i teraz nie ładuje ani nie rozładowuje.","rpg.tsoc":"Wieża {t}","ed.title":"Tytuł","ed.title_h":"puste = typ i rozmiar baterii","ed.watch":"Obserwowane ogniwa","ed.watch_h":"liczba = ogniwo w wieży 1, w innym razie M1.15, T2.M1.15 lub T2.47","ed.trend":"Trend najsłabszego ogniwa","ed.entity":"Czujnik","ed.days":"Dni","ed.warn_mv":"Żółty od (poniżej mediany)","ed.alarm_mv":"Czerwony od (poniżej mediany)","ed.scale":"Skala","ed.minmax":"Min/maks na ogniwo","ed.balancing_style":"Pokaż balansowanie jako","ed.start_h":"Skala, min/maks i balansowanie to wartości startowe – przełączane na każdym urządzeniu na dole karty","ed.soc_estimate":"Szacuj SOC modułu","ed.balance_gain":"Wyrównywanie na moduł (eksperymentalne)","ed.balance_gain_h":"Tylko z czujnikiem „Balancing caught up” integracji towarzyszącej od 1.2.0 – domyślnie jest wyłączony i trzeba go włączyć w HA.","ed.replay":"Pasek odtwarzania","ed.info":"Info o baterii","ed.more":"Więcej ustawień","ed.language":"Język","ed.lang_auto":"jak Home Assistant","ed.totals":"Liczniki dla „do / z”","ed.totals_h":"Ustawienia energii: cała statystyka długoterminowa; BMU: liczniki baterii","ed.tot_energy":"Ustawienia energii","ed.tot_bmu":"BMU baterii","ed.power_positive":"Moc dodatnia przy","ed.pw_discharge":"rozładowaniu (jak byd_hvs)","ed.pw_charge":"ładowaniu","ed.history_days":"Dni w historii HA","ed.history_h":"jak długo recorder przechowuje dane (domyślnie 10)","ed.prefix":"Początek ID encji","ed.prefix_h":"domyślnie byd","ed.yaml":"„{key}” można ustawić tylko w edytorze kodu","hist.fine_leg":"kalibracja dokładna (pokazane − cel)","hist.fine_tip":"{date}: kalibracja dokładna – pokazane {a} %, cel {b} % ({v} pkt)","hist.fine_rest":"dociąganie zakończone przy {a} % (cel {b} %)","hist.fine_low":"w ciągu 24 h jednak pusty: {a} → {b} %","hist.fine_last":"Ostatnia kalibracja dokładna {date}: pokazane {a} % · cel {b} % ({v} pkt; Ø ostatnich pięciu {m}).","hist.fine_note":"Kalibracja dokładna: przy małym prądzie BMS na nowo szacuje stan naładowania (cel) i powoli zbliża do niego wskazanie. Plus oznacza, jak przy „na dole”: pokazywał więcej, niż było. Wskazówka, nie pomiar pojemności – cel nie zawsze jest trafny; czasem w ciągu dnia i tak przychodzi „pusty”.","hist.jump_y2":"Skok na końcach i odchylenie przy kalibracji dokładnej według BMS (punkty procentowe)","kpi.eta_bad_sub":"sprawdź statystyki","kpi.eta_young_sub":"jeszcze za mało danych","kpi.eta_bad_tip":"Więcej wyszło niż weszło: rozładowano {o} kWh, a naładowano tylko {c} kWh (od {d}) – bateria nie może oddać tyle, nawet jeśli na początku była pełna. Zwykle brakuje części statystyk długoterminowych albo wymieniono licznik. Sprawdź w Ustawienia → Narzędzia → Statystyki (starsze wersje: Narzędzia deweloperskie → Statystyki).","kpi.eta_young_tip":"Rozładowano {o} kWh i naładowano {c} kWh (od {d}): na początku statystyk bateria była naładowana. Sprawność nabierze znaczenia dopiero po kolejnych ładowaniach.","kpi.tot_meter":"Stan liczników czujników: {c} / {o} kWh, {eta} %","kpi.eta_months":"Miesiące, w których więcej wyszło niż weszło – więcej, niż może oddać pełna bateria: {list}.","kpi.eta_months_ok":"Statystyki długoterminowe są tam błędne, dlatego sprawność jest niepewna – bez tych miesięcy szacunkowo {eta}. Sprawdź w Ustawienia → Narzędzia → Statystyki (starsze wersje: Narzędzia deweloperskie → Statystyki).","ver.pkg":"Pakiet {v}","ver.stale":"Zainstalowano pakiet {neu}, ale ta przeglądarka nadal uruchamia {alt} z pamięci podręcznej. Nowa wersja została już pobrana: przeładuj stronę. Jeśli „Info bateria” nadal pokazuje {alt}: Ctrl+F5 (Mac: Cmd+Shift+R, Safari: Option+Cmd+R), w przeciwnym razie wyczyść pamięć podręczną przeglądarki; w aplikacji Companion „Reset frontend cache”.","bms.p.14":"14 dni","hist.cell_first_n":"początek (mediana: {d})","hist.cell_last_n":"ostatnio (mediana: {d})","hist.cell_first_none":"początek","hist.cell_short":"Liczba dni w okresie: {n} – tabela porównuje więc początek i koniec (mediana: {d}).","hist.cell_one":"W okresie jest tylko jeden dzień – na razie nie ma czego porównać.","ml.lbl":"Zaległość","ml.even":"równo","ml.learn":"uczy się {n}/{min}","ml.wait":"czeka","ml.old":"za stare","ml.unk":"nieznane","ml.tip":"Eksperymentalne – czujnik „Module lag” integracji towarzyszącej.","ml.tip_val":"Zaległość względem mediany modułów jego wieży: {v} (≈ {p} % pojemności ogniwa, zakres ±{sp} Ah; + = mniej naładowany, − = bardziej).","ml.tip_meas":"Zmierzono {d} podczas ładowania na stopniu około 3,34 V ({a} A), napięcie ogniwa skorygowane o prąd × wyuczoną rezystancję ogniwa.","ml.tip_calc":"Ostatni pomiar {d} ({mw}), od tego czasu doliczane z minut wyrównywania – dlatego zakres rośnie z każdym dniem.","ml.tip_learn":"Jeszcze uczy się rezystancji ogniw ze skoków prądu: {n} z {min}. Potem mierzy przy następnym ładowaniu przez około 60 % prądem najwyżej {a} A.","ml.tip_wait":"Rezystancja ogniw wyuczona ({n} skoków). Czeka na ładowanie przez około 60 % prądem najwyżej {a} A.","ml.tip_old":"Ostatni pomiar ({d}) ma ponad 6 tygodni – brak wartości do następnego pomiaru przy ładowaniu przez około 60 % prądem najwyżej {a} A.","ml.tip_unk":"Po przerwie w danych dłuższej niż 2 godziny stan jest nieznany – do następnego pomiaru.","ml.why_strom":"Ostatnie ładowanie przez stopień miało ponad {a} A – tam pomiar nie jest sprawdzony.","ml.why_zellen":"Przy ostatnim ładowaniu za mało ogniw czysto przekroczyło stopień.","ml.none":"oczekuje","ml.run":"liczy …","ml.err":"błąd","ml.nodata":"brak danych","ml.tip_first":"Jeszcze bez przebiegu: pierwszy rusza ok. 3 minuty po włączeniu czujnika lub ponownym uruchomieniu Home Assistanta i czyta do 10 dni z rejestratora.","ml.tip_run":"Właśnie liczy. Pierwszy przebieg czyta do 10 dni z rejestratora i może potrwać kilka minut.","ml.tip_err":"Ostatni przebieg ({d}) się nie udał: {f}. Kolejna próba za godzinę, szczegóły w dzienniku Home Assistanta.","ml.tip_nomod":"W rejestratorze nie ma czujników modułów byd_hvs (sensor.byd_tower_…_module_…) – wyłączone lub wykluczone z rejestratora? Ostatni przebieg: {d}.","ml.tip_nocell":"Wieża {t} pominięta: co najmniej jeden moduł nie miał w ostatniej godzinie wartości ogniw w rejestratorze. Kolejna próba za godzinę (ostatni przebieg: {d}).","ml.tip_none":"Ostatni przebieg {d}: dla tego modułu jeszcze brak wyniku. Następny przebieg za godzinę.","dk.ml":"Zaległość (eksp.)","dk.ml_meas":"zmierzono {d}","dk.ml_calc":"liczone od {d}","ed.module_lag":"Zaległość na moduł (eksperymentalne)","ed.module_lag_h":"Tylko z czujnikiem „Module lag” integracji towarzyszącej od 1.3.0 – domyślnie wyłączony; uczy się dopiero po włączeniu (co godzinę, z recordera).","pk.btn":"Pakiet","pk.title":"Pakiet","pk.tip":"Wszystkie karty i integracje pakietu z wersją – do szukania błędów","pk.dot":"Coś się nie zgadza – szczegóły w oknie","pk.wait_all":"Sprawdzanie …","pk.wait":"sprawdzanie …","pk.sum_ok":"Wszystko w porządku: żadnej starej ani podwójnie załadowanej karty, integracje skonfigurowane.","pk.sum_warn":{"one":"1 punkt się nie zgadza – szczegóły poniżej na pomarańczowo.","few":"{n} punkty się nie zgadzają – szczegóły poniżej na pomarańczowo.","other":"{n} punktów się nie zgadza – szczegóły poniżej na pomarańczowo."},"pk.sec_cards":"Karty","pk.sec_ints":"Integracje","pk.sec_env":"Środowisko","pk.h_card":"Karta · zawartość","pk.h_browser":"Przeglądarka","pk.h_server":"Serwer","pk.h_status":"Stan","pk.h_int":"Integracja · zawartość","pk.h_ver":"Wersja","pk.need_self":"ta karta","pk.need_btn":"przycisk „{b}”","pk.need_req":"wymagana","pk.need_log":"do logu BMS i historii","pk.v_unk":"nieznana","pk.st_ok":"aktualna","pk.st_old":"stara – przeładuj stronę","pk.st_diff":"inna niż na serwerze – przeładuj stronę","pk.st_off":"nie dodana","pk.st_miss":"brak – przycisk jej potrzebuje","pk.st_dup":"załadowana wielokrotnie ({v}), działa pierwsza – sprawdź zasoby: dodaj pakiet tylko raz","pk.st_unk":"działa, nie podaje wersji (przed pakietem 1.55.0)","pk.st_run":"działa","pk.bp_na":"do sprawdzenia tylko ze sterowaniem baterią","pk.bp_admin":"do sprawdzenia tylko jako administrator","pk.bp_err":"lista niedostępna","pk.bp_none":"brak w Home Assistant","pk.bp_ok":"{n} w Home Assistant, wszystkie aktualne","pk.bp_old":"{n} w Home Assistant, {o} starsze – sterowanie baterią: „Aktualizuj blueprinty”","pk.ist_ok":"skonfigurowana","pk.ist_none":"nie zainstalowana","pk.ist_nosetup":"zainstalowana, nieskonfigurowana","pk.ist_noent":"załadowana, ale bez encji","pk.ist_upd":"dostępna {v}","pk.i_byd":"dostarcza dane ogniw","pk.i_log":"log BMS, archiwum dzienne, interwał odpytywania","pk.i_fbm":"2.0: log BMS, archiwum dzienne i sterowanie","pk.e_ha":"Home Assistant","pk.e_view":"Widok","pk.e_load":"Karty ładowane przez","pk.e_loader":"plik ładujący ({p})","pk.e_both":{"one":"plik ładujący ({p}) i 1 osobny zasób","few":"plik ładujący ({p}) i {n} osobne zasoby","other":"plik ładujący ({p}) i {n} osobnych zasobów"},"pk.e_single":{"one":"1 osobny zasób ({p})","few":"{n} osobne zasoby ({p})","other":"{n} osobnych zasobów ({p})"},"pk.e_bat":"Bateria","pk.e_admin":"administrator","pk.e_user":"nie administrator","pk.e_app":"aplikacja Companion","pk.copy":"Kopiuj do szukania błędów","pk.copied":"Skopiowano ✓","pk.copy_fail":"Kopiowanie niemożliwe","pk.reload":"Przeładuj stronę","pk.copy_note":"Bez numeru seryjnego, adresów, nazw i ID encji – można tak wkleić na forum.","pk.n.akku-zellen":"Ogniwa baterii","pk.n.akku-steuerung":"Sterowanie baterią","pk.n.akku-bilanz":"Bilans baterii","pk.n.pv-auswertung-neo":"Analiza PV Neo","pk.n.pv-statistik":"Statystyka PV","pk.n.mppt-heatmap":"Mapa ciepła MPPT","pk.n.sonnen-vorschau":"Prognoza słoneczna","pk.n.reiter":"Zakładki","pk.n.byd-akku-dashboard":"Pulpit „Bateria BYD”","pk.n.daten-import":"Import danych","pk.n.blueprints":"Blueprints","pk.d.akku-zellen":"Ogniwa wg modułów, odchylenie, wyrównywanie, historia i raport","pk.d.akku-steuerung":"Automatyka, ładowanie z sieci, rozładowanie, funkcje i konfiguracja","pk.d.akku-bilanz":"Co daje bateria (€), historia, czy pasuje do instalacji","pk.d.pv-auswertung-neo":"Nowy wygląd: przepływ energii, dni, miesiące, bateria i zakładki","pk.d.pv-statistik":"Produkcja, zużycie i oszczędności: dzień, miesiąc, rok","pk.d.mppt-heatmap":"Godzinowy uzysk na string","pk.d.sonnen-vorschau":"Uzysk słoneczny na najbliższe dni, najlepszy czas dla urządzeń","pk.d.reiter":"Kilka kart z zakładkami do przełączania","pk.d.byd-akku-dashboard":"Bateria, analiza PV i sterowanie w jednym widoku","pk.d.daten-import":"Przejęcie starych danych z BYD-Loggera i Solar.web","pk.d.blueprints":"Szablony automatyzacji sterowania baterią","ed.paket":"Przycisk „Pakiet”"},
  "sl":{"title":"Celice baterije","title.towers":{"one":"{n} stolp","two":"{n} stolpa","few":"{n} stolpi","other":"{n} stolpov"},"no_data":"ni podatkov","tower":"Stolp {t}","src.battery":"baterija","soc.val":"SOC {soc} %","msg.no_cells":"Ni podatkov o celicah – ali je integracija byd_hvs nastavljena z možnostjo „Združi module“ (aggregate_modules)?","msg.expected":" Pričakovani so senzorji, kot je {id}.","msg.silent":"Ni podatkov o celicah: senzorji byd_hvs obstajajo, a trenutno ne dajejo ničesar. Je baterija dosegljiva? Po ponovnem zagonu Home Assistanta traja nekaj minut.","msg.no_byd":"Ni podatkov o celicah: integracija byd_hvs ni nastavljena. Namestite jo in jo dodajte v Nastavitve → Naprave in storitve.","msg.no_modules":"Ni podatkov o celicah: byd_hvs je nastavljena, vendar senzorji, kot je {id}, manjkajo ali so onemogočeni. V možnostih byd_hvs vklopite „Združi module“ (aggregate_modules).","msg.open_byd":"Odpri byd_hvs","msg.error":"Napaka pri gradnji kartice.","kpi.soc":"SOC","kpi.power":"Moč","kpi.voltage":"Napetost","kpi.spread":"Δ celic","kpi.min":"najnižja celica","kpi.max":"najvišja celica","kpi.temp":"Temperatura","kpi.soh":"Zdravje (SoH)","kpi.energy":"noter / ven (kWh)","kpi.eta":"Izkoristek","kpi.since":"od {d}","kpi.tot_src":"Števci baterije v nastavitvah energije od {d}","kpi.tot_bmu":"BMU baterije: {c} / {o} kWh, {eta} % – pri majhni obremenitvi meri premalo","kpi.total":"skupaj","kpi.day_today":"danes","kpi.day_yesterday":"včeraj","kpi.day_tip":"Zgoraj: noter / ven dne {day} (statistika Home Assistanta). Spodaj: skupaj.","kpi.tot_bmu_life":"Skupaj: števci BMU v celotni življenjski dobi baterije – pri majhni obremenitvi merijo premalo.","kpi.tot_bmu_only":"Števci BMU za celotno življenjsko dobo baterije – to ni dnevna vrednost. Dnevne vrednosti prikaže nadzorna plošča Energija, ko je baterija dodana v nastavitvah energije.","pw.idle":"miruje","pw.charge":"polni {p}","pw.discharge":"prazni {p}","watch.label":"Opazovane:","watch.cell":"Celica {name}","trend.title_short":"Trend najšibkejše celice (dnevni minimum)","trend.collecting":"Zbira podatke od danes – čez nekaj dni se bo tu prikazal potek.","trend.title":"Trend najšibkejše celice (dnevni minimum, mV glede na mediano)","trend.now":"zdaj {v} mV","trend.point":"{date}: {v} mV – tapnite za predvajanje dneva","mod.name":"Modul {m}","mod.name_tower":"Stolp {t} · Modul {m}","mod.tip":"Tapnite za podrobnosti: {name}","mi.sum":{"one":"Napetost modula = vsota {n} celice.","two":"Napetost modula = vsota {n} celic.","few":"Napetost modula = vsota {n} celic.","other":"Napetost modula = vsota {n} celic."},"mi.soc_src":" SOC {soc} iz BMS ({src}) – BYD ne posreduje SOC za posamezne module.","mi.est":" Ocena ≈ {v} %: {why}.","mi.est_none":" Ocena: {why}.","mg.lbl":"Izravnava","mg.per":"30 d","mg.exp":"eksp.","mg.tip":"Eksperimentalno – senzor „Balancing caught up“ spremljevalne integracije. V 30 dneh je ta modul z izravnavo nadoknadil {v30} glede na mediano svojega stolpa (7 dni: {v7}, 90 dni: {v90}; šteto dni: {d}, stanje {bis}). Izračunano iz minut izravnave v dnevnem arhivu × {ma} mA, ni meritev – ne pove, kje je modul. + = nadoknadeno, − = izravnan bolj kot mediana.","est.rest_only":"samo v mirovanju (vsaj 10 min brez polnjenja/praznjenja)","est.rest_unknown":"mirovanja ni mogoče prepoznati","est.flat":"med 10 in 95 % je napetost LFP v mirovanju preveč ploska","est.calc":"{soc} % iz BMS {sign} {d} mV ÷ {k} mV/% (napetost v mirovanju, smiselna le na obeh koncih)","cell.tip":"{name} (celica {n}): {v} V · {dev} mV glede na mediano","cell.tip_tower":"{name} (stolp {t}, celica {n}): {v} V · {dev} mV glede na mediano","cell.bal":" · uravnotežuje se","tw.bal":"uravnoteženje: {n}","tw.no_bal":"brez uravnoteženja","bal.show_as":"Prikaži uravnoteženje kot","bal.dots":"Pike","bal.bars":"Stolpci","bal.count":{"one":"{n} celica se uravnotežuje","two":"{n} celici se uravnotežujeta","few":"{n} celice se uravnotežujejo","other":"{n} celic se uravnotežuje"},"bal.none":"uravnoteženje ni aktivno","bal.unknown":"Uravnoteženje neznano (senzor izklopljen)","bal.unknown_tip":"V byd_hvs je senzor „Tower 1 Balancing Status“ privzeto onemogočen – omogočite ga v Naprave in storitve","leg.normal":"normalno","leg.lower":"≥ {mv} mV nižje","leg.median":"— Mediana {v} V","age.none":"Posodobljeno –","age.s":"Posodobljeno pred {n} s","age.min":"Posodobljeno pred {n} min","age.replay":"Predvajanje {t}","guide.warn":"{v} V meja opozorila","guide.brake":"{v} V začetek zavore polnjenja","scale.title":"Merilo stolpcev celic","scale.btn":"⇕ Merilo: {label}","scale.auto":"Auto","scale.day":"Dan","scale.day_range":"Dan {lo}–{hi} V","scale.custom":"Lastno","scale.lo":"Spodnja meja merila","scale.hi":"Zgornja meja merila","scale.hint_auto":"Od tik pod najnižjo do tik nad najvišjo celico: pokaže najmanjše razlike, a skače z vrednostmi.","scale.hint_day":"Fiksno na najnižjo in najvišjo celico predvajanega dneva – med predvajanjem nič ne skače.","scale.hint_day_wait":"Velja, ko se zgoraj predvaja dan; do takrat kot Auto.","scale.hint_fixed":"Fiksno: pokaže, kje je baterija v absolutnem smislu. Razlike pod približno 10 mV se takrat vidijo le še po barvah.","poll.btn":"⏱ Poizvedovanje","poll.btn_cur":"⏱ Poizvedovanje vsakih {s} s","poll.label":"Poizvedba baterije vsakih","poll.min_tip":"Integracija BYD dovoli najmanj {min} s","poll.busy":"spreminjanje …","poll.cur":"trenutno vsakih {s} s","poll.hint":"Krajše = natančneje, a bolj obremeni krmilnik baterije. Če vzporedno teče še logger, se pri kratkih intervalih pogosteje motita; pod {min} s ni mogoče. Nastavitve byd_hvs ostanejo nespremenjene.","dlg.prev":"prejšnji modul","dlg.next":"naslednji modul","dlg.close":"Zapri","dlg.cells":"Celice","dlg.hist24":"Zgodovina 24 h","dlg.hist_day":"Zgodovina {day}","dlg.last24":"Zadnjih 24 h","dlg.pick_time":"Izberi trenutek","dlg.now_btn":"Zdaj","dlg.grid":"Pregled celic","dlg.grid_hint":"dotik = poudarek v zgodovini","dlg.temps":"Temperature","dlg.live":"zdaj","dlg.at":"Stanje ob {time}","dlg.at_soc":"Stanje ob {time} · SOC {soc} %","dlg.no_cells":"Ni podatkov o celicah za ta modul – senzor {id} trenutno ne posreduje ničesar.","dlg.median":"Mediana {v} V","dlg.median_tower":"Mediana stolpa {v} V","dlg.sel_hint":"Tapnite celico za podrobnosti","dlg.sel_ext":" · 24 h: min. {min} V ({tmin}), maks. {max} V ({tmax})","dlg.sensors":{"one":"{n} tipalo","two":"{n} tipali","few":"{n} tipala","other":"{n} tipal"},"dk.avg":"Ø napetost","dk.vs_all":"glede na mediano vseh celic","dk.vs_tower":"glede na mediano stolpa","dk.delta":"Δ v modulu","dk.bal":"Uravnoteženje","dk.bal_n":{"one":"{n} celica","two":"{n} celici","few":"{n} celice","other":"{n} celic"},"dk.bal_none":"brez","dk.mod_v":"Napetost modula","dk.soc":"SOC (BMS)","dk.soc_tip":"iz BMS ({src}) – BYD ne posreduje SOC za posamezne module","dk.soc_est":"Ocenjeni SOC","dk.mg":"Izravnava 30 d (eksp.)","dk.mg_sub":"7 d {v7} · 90 d {v90}","dcell.tip":"{name}: {v} V · {dev} mV glede na mediano","hist.loading":"Nalaganje zgodovine …","hist.err":"Zgodovina ni na voljo","hist.empty":"Zgodovina še ni shranjena – HA zbira vrednosti ob vsaki poizvedbi.","line.watch":"opazovana","line.weakest":"najšibkejša","line.selected":"izbrana","leg.all":"vse celice","leg.med":"Mediana","leg.med_tower":"Mediana stolpa","leg.since":"od {time}","rp.play":"Predvajaj dan","rp.pause":"Premor","rp.prev":"Prejšnji dan","rp.next":"Naslednji dan","rp.live":"V živo","rp.slider":"Trenutek v dnevu","rp.hint":"Izberite dan in ga predvajajte – celice, kazalniki in podroben pogled nato prikažejo izbrani trenutek.","rp.today":"Danes","rp.yesterday":"Včeraj","rp.today_tip":"danes do zdaj","rp.chip_tip":"Razpon do {sp} mV · najnižja celica {lo} V","rp.cal":"Koledar: vsi dnevi v arhivu","rp.loading":"nalaganje {day} …","rp.no_data":"Za {day} ni vrednosti celic.","rp.err_load":"Dneva ni mogoče naložiti","cal.prev":"Prejšnji mesec","cal.next":"Naslednji mesec","cal.tip":"Razpon do {sp} mV · najnižja celica {lo} V · stanje napolnjenosti {a}–{b} %","cal.ok":"Razpon < 200 mV","cal.ha":"samo zgodovina HA","mm.title":"Min./maks. na celico","mm.off":"Izklop","mm.today":"Danes","mm.24h":"24 h","mm.reset":"Od ponastavitve","mm.reset_btn":"Ponastavi zdaj","mm.hint":"Rdeče do najnižje vrednosti, rumeno do trenutne vrednosti, zeleno do najvišje vrednosti v obdobju.","mm.lo":"Najnižja","mm.cur":"zdaj","mm.hi":"Najvišja","mm.p_today":"Min./maks. od polnoči","mm.p_24h":"Min./maks. zadnjih 24 h","mm.p_reset":"Min./maks. od {when}","mm.p_replay":"Min./maks. predvajanega dne","mm.loading":"Nalaganje min./maks.…","cell.mm":" · najnižja {lo} V · najvišja {hi} V","bms.btn":"Dnevnik BMS","bms.title":"Dnevnik dogodkov BMS","bms.loading":"nalaganje …","bms.missing":"Seznama dogodkov še ni ({url}). Nastane, ko spremljevalna integracija prvič prebere dnevnik BMS.","bms.count":"{n} dogodkov · stanje {t}","bms.cal_last":"Zadnja fina kalibracija SOC: {t} ({soc}) · {n} v 30 dneh","bms.fault_last":"Zadnja napaka: {t}","bms.no_fault":"V dnevniku ni napak","bms.clock_ahead":"Ura baterije prehiteva za {d}","bms.clock_behind":"Ura baterije zaostaja za {d}","bms.run":"Zadnje branje: {t}","bms.f.all":"Vse","bms.f.cal":"Kalibracija","bms.f.chg":"Polnjenje/praznjenje","bms.f.bal":"Izravnava","bms.f.err":"Napake","bms.f.sys":"Sistem","bms.p.7":"7 dni","bms.p.30":"30 dni","bms.p.90":"90 dni","bms.p.all":"Vse","bms.p_note":"Pred zadnjimi {d} dnevi seznam vsebuje le fine kalibracije, napake, vklope/izklope in vdelano programsko opremo.","bms.more":"Prikaži še {n}","bms.none":"V tem izboru ni dogodkov.","bms.raw":"Surovi podatki","bms.offset":"čas popravljen za {d} (ura baterije)","bms.note":"Časi so v krajevnem času. Vnosi zadnjih dni so popravljeni za odstopanje ure baterije, starejši so v času ure baterije. Tapnite vnos za surove podatke. Fina kalibracija: stanje napolnjenosti ne skoči. „prikazano“ je stanje napolnjenosti po BMS (celo število), „cilj“ vrednost po napetosti celic. BMS nato prikaz postopoma prilagodi. „ostanek“ ob koncu kalibracije je ostal odprt.","bms.soc":"SOC {v} %","bms.soc_cal":"prikazano {a} % · cilj {b} %","bms.soc_cal_rest":"prikazano {a} % · cilj {b} % (ostanek)","bms.soc_jump":"SOC {a} → {b} %","bms.clock_set":"ura nastavljena na {t}","bms.warn":"Opozorilo {n}: {w}","bms.fault":"Beseda napake {v}","bms.nr_u":"najvišja celica št. {a} · najnižja št. {b}","bms.nr_t":"najtoplejše tipalo št. {a} · najhladnejše št. {b}","bms.nr_mod":"{n} (modul {m})","poll.off":"Izklop","poll.cur_off":"izklopljeno – velja interval byd_hvs","poll.no_logger":"Interval poizvedovanja nastavi spremljevalna integracija „BYD HVS/HVM Logger“. Brez nje velja interval iz možnosti byd_hvs.","poll.open_opts":"Odpri možnosti byd_hvs","info.btn":"Info baterija","info.title":"Info baterija","info.total":"Skupaj","info.bms":"BMS {t}","info.serial":"Serijska številka","info.type":"Tip","info.type_val":"{type} · {t} × {m} modulov · {kwh} kWh","info.soc":"SOC","info.soh":"SOH","info.u_int":"Napetost (notranja)","info.u_link":"Napetost (link)","info.current":"Tok","info.power":"Moč polnjenja/praznjenja","info.uminmax":"Umin / Umax","info.uavdiff":"Upovp / Urazl","info.temps":"Tmin / Tmax","info.t_bat":"Temperatura baterije","info.charged":"skupaj napolnjeno","info.discharged":"skupaj izpraznjeno","info.eta":"Izkoristek","info.src_since":"nastavitve energije, od {d}","info.src_energy":"nastavitve energije","info.bmu_charged":"skupaj napolnjeno (BMU)","info.bmu_discharged":"skupaj izpraznjeno (BMU)","info.bmu_eta":"Izkoristek (BMU)","info.bal":"Celice v izravnavi","info.fw":"Firmware BMU / BMS","info.pt":"Tabela parametrov (PT)","info.state":"Stanje","info.inverter":"Razsmernik","info.modules":"Moduli","info.mod":"Modul","info.col_u":"U","info.col_minmax":"Umin / Umax (V)","info.col_avdiff":"Upovp / Urazl","info.col_t":"T","info.col_bal":"Izr.","info.col_soc":"SOC","info.copy":"Kopiraj kot besedilo","info.copied":"kopirano ✓","info.soc_tip":"SOC modula je le ocena – v mirovanju ter pod 10 % ali nad 95 %; vmes je napetost LFP preveč ploska.","info.no_logger":"Spremljevalne integracije „BYD HVS/HVM Logger“ ni mogoče najti: brez nje ni gumba Dnevnik BMS in poteka. Namestite jo in jo dodajte v Nastavitve → Naprave in storitve. Če je tam ni, enkrat znova zaženite Home Assistant.","info.no_logger_link":"Navodila","info.no_bal":"Senzor {id} manjka ali je onemogočen (v byd_hvs privzeto onemogočen). Brez njega kartica ne pokaže, katere celice se trenutno izravnavajo. Omogočite ga med entitetami byd_hvs, enega na stolp.","bms.read_off":"Branje izklopljeno (spremljevalna integracija)","bms.next":"Naslednje branje {t} (vsakih {h} h)","bms.reading":"Branje poteka od {t}","bms.next_soon":"kmalu","bms.read_recent":"sproženo pred {m} min – pod 2 h običajno ni nič novega","bms.read_now":"Preberi zdaj","bms.read_started":"Branje sproženo – novi vnosi se pojavijo čez nekaj minut.","bms.read_failed":"Branje ni mogoče","rpg.power":"Moč (− = polnjenje)","rpg.tip":"Tapnite ali povlecite za izbiro časa","rpg.aria":"Dnevni potek moči, stanja napolnjenosti in uravnoteženja","info.retro":"Dodaj modul …","rf.title":"Dodajanje ali zamenjava modula","rf.rule":"BYD: nov modul vstavite le, ko je baterija med 25 in 35 %. Vsi moduli stolpa se smejo razlikovati največ za 5 %; novi moduli pridejo s približno 30 %. Sicer lahko pride do začasne izgube zmogljivosti in skokov SOC. Velja tudi pri zamenjavi modula.","rf.src":"Vir: BYD Battery-Box Premium HVS/HVM Service Guideline V1.5, poglavji 2.7 in 3.2.","rf.tower":"Stolp","rf.target":"Ciljni SOC","rf.target_hint":"Vrednost iz tabele v vaših navodilih BYD (napetost novega modula → SOC), sicer 30 %. Okno: cilj ± 5 %.","rf.meas":"Nov modul, izmerjeno (neobvezno)","rf.meas_hint":"Napetost novega modula z multimetrom – samo za primerjavo","rf.ready":"Pripravljeno za vgradnjo – {tower} je na {soc} % (okno {lo}–{hi} %)","rf.down":"Še ni pripravljeno: {tower} je na {soc} % – izprazniti na {ziel} %{kwh}","rf.up":"Še ni pripravljeno: {tower} je na {soc} % – napolniti na {ziel} %{kwh}","rf.kwh":" (≈ {kwh} kWh)","rf.nosoc":"SOC ni berljiv","rf.c_soc":"SOC {tower}","rf.c_soc_val":"{soc} % · cilj {ziel} % ({lo}–{hi} %)","rf.c_state":"Stanje","rf.st_rest":"v mirovanju – napetosti primerljive","rf.st_short":"v mirovanju šele kratko – napetosti primerljive po 10 min","rf.st_flow":"{pw} – napetosti primerljive šele po 10 min mirovanja","rf.unknown":"neznano","rf.c_full":"Nazadnje polno napolnjeno","rf.full_now":"prav zdaj polna","rf.full_today":"danes, {time}","rf.full_ago":{"one":"pred {n} dnem ({date})","two":"pred {n} dnevoma ({date})","few":"pred {n} dnevi ({date})","other":"pred {n} dnevi ({date})"},"rf.full_none":"ne v zadnjih {n} dneh","rf.full_tip":"Prej enkrat napolniti na 100 % – takrat je SOC iz BMS najbolj točen.","rf.c_mods":"Moduli med seboj","rf.c_mods_val":"{lo}–{hi} V na celico (razpon {d} mV)","rf.new_row":"nov (izmerjeno)","rf.col_u":"Napetost","rf.col_avg":"Ø na celico","rf.col_d":"glede na Ø stolpa","rf.meas_warn":"Izmerjena napetost se izrazito razlikuje od obstoječih modulov – preverite meritev in SOC.","rf.meas_note":"Napetosti so le kontrola: med 10 in 95 % je napetost mirovanja LFP zelo ploska, multimetri pa imajo pogosto toleranco 0,5 % ali več. Odloča SOC. Napetosti so primerljive le v mirovanju.","rf.steps_h":"Postopek","rf.s1":"Nekaj dni prej enkrat napolniti na 100 %.","rf.s2":"Pripeljati na cilj: z „Pripelji na cilj in drži“ (Fronius GEN24), z upravljanjem baterije („Prazni“ ali „Polni iz omrežja“ s ciljnim SOC) – ali počakati, da poraba hiše izprazni baterijo.","rf.s3":"Ko piše „Pripravljeno za vgradnjo“: vgradnja po navodilih BYD, najbolje s strani inštalaterja. Nato prilagoditi število modulov v BYD Be Connect (po BYD po vsaki spremembi števila modulov).","rf.s4":"Nato v tej kartici preveriti, ali se celice novega modula ujemajo z ostalimi, in baterijo enkrat polno napolniti. Potek pokaže „Potek in poročilo“.","rf.ready_out":"V ciljnem oknu ({lo}–{hi} %), a zunaj 25–35 % – BYD navaja 25–35 %. Tako vgradite le, če to vrednost navajajo vaša navodila BYD. ({tower}: {soc} %)","rf.ctl_h":"Pripelji na cilj in drži (Fronius GEN24)","rf.ctl_info_down":"Poraba hiše izprazni baterijo na {ziel} % (≈ {kwh} kWh – odvisno od porabe nekaj ur), nato jo tam drži rezerva za izpad. Polnjenje (FE in omrežje) ostane zaklenjeno do izbranega časa.","rf.ctl_info_up":"Napolni iz omrežja na {ziel} % (≈ {kwh} kWh, moč iz upravljanja baterije), nato rezerva za izpad drži stanje, polnjenje pa ostane zaklenjeno do izbranega časa.","rf.ctl_info_ok":"Drži baterijo na {ziel} %: navzdol rezerva za izpad, navzgor zapora polnjenja – do izbranega časa.","rf.ctl_until":"Drži do","rf.ctl_start":"Zaženi …","rf.ctl_confirm":"Zaženem polnjenje in držanje z zaporo polnjenja – cilj {ziel} %, do {until}? Zapora polnjenja je nastavitev prek Modbusa: če Home Assistant odpove, polnjenje ostane zaklenjeno. Ob izpadu elektrike razsmernik sprosti le praznjenje. Na pravi napravi še ni preizkušeno – najprej opravite test iz navodil.","rf.ctl_until_bad":"„Drži do“ mora biti vsaj 5 minut v prihodnosti.","rf.ctl_yes":"Da, zaženi","rf.ctl_no":"Prekliči","rf.ctl_busy_btn":"Zaganjanje …","rf.ctl_run":"Teče – cilj {ziel} %, drži do {until}.","rf.ctl_ph_charge":"Pravkar polni iz omrežja na {ziel} % – nato se polnjenje zaklene.","rf.ctl_ph_block":"✓ Polnjenje zaklenjeno (FE in omrežje), navzdol drži rezerva za izpad.","rf.ctl_ph_leak":"Pozor: baterija se polni kljub zapori – zapora pri tem razsmerniku očitno ne deluje.","rf.ctl_ph_wait":"Nastavljanje zapore polnjenja …","rf.ctl_stop":"Končaj","rf.ctl_busy":"Polnjenje in držanje že teče brez zapore polnjenja (do {until}) – najprej ga končajte v upravljanju baterije.","rf.ctl_stale":"Zapora polnjenja iz zadnjega teka je še aktivna – avtomatizacija „zapora polnjenja“ jo bo kmalu sprostila.","rf.ctl_admin":"Zagnati in končati lahko le skrbniki.","rf.ctl_multi":"Krmili se po SOC celotne baterije, ne le izbranega stolpa.","rf.ctl_err":"Ni zagnano: {e}","rf.ctl_not_set":"Cilj, „drži do“ ali zapora polnjenja niso prispeli v Home Assistant.","rf.ctl_ph_stuck":"Zapora polnjenja že 3 minute ne deluje – ali je avtomatizacija „zapora polnjenja“ (fronius_akku_ladesperre) nastavljena in vklopljena? Do takrat lahko FE polni baterijo.","info.hist":"Potek in poročilo …","hist.title":"Potek in poročilo","hist.intro":"Odmik vsakega modula od mediane njegovega stolpa pri najnižjem SOC vsakega dne – tam se pokažejo šibki moduli in celice. Nov ali zamenjan modul naj bi se po vgradnji izenačil z ostalimi.","hist.kind_min":"najnižja celica","hist.kind_avg":"Ø modula","hist.days":{"one":"{n} dan","two":"{n} dneva","few":"{n} dnevi","other":"{n} dni"},"hist.all":"vse","hist.no_logger":"Potek potrebuje dnevni arhiv (spremljevalna integracija „BYD HVS/HVM Logger“ od 0.4.0 – ali archiv/akku_archiv.py).","hist.no_data":"V arhivu še ni vrednosti modulov. Nastanejo od naslednje noči (arhivski skript od različice 1.1.0); starejše dni skript postopoma dopolni.","hist.no_range":"V tem obdobju ni vrednosti.","hist.y_min":"najnižja celica modula glede na mediano stolpa (mV)","hist.y_avg":"povprečje celic modula glede na mediano stolpa (mV)","hist.tip":"{date}: {name} {v} mV (SOC {soc} %)","hist.count":{"one":"{n} dan","two":"{n} dneva","few":"{n} dnevi","other":"{n} dni"},"hist.first":"začetek","hist.last":"nazadnje","hist.change":"sprememba","hist.rep_h":"Poročilo o stanju","hist.rep_text":"Za inštalaterja ali BYD: trenutne vrednosti, moduli, potek po modulih, najšibkejše celice, izravnava, zmogljivost, trend najšibkejše celice in dnevnik BMS v eni datoteki. Odprite v brskalniku in natisnite kot PDF.","hist.rep_dl":"Prenesi poročilo (HTML)","rep.title":"Poročilo o stanju baterije","rep.created":"Ustvarjeno {t}","rep.now":"Trenutne vrednosti","rep.hist":"Moduli pri najnižjem SOC dneva","rep.hist_min":"Najnižja celica modula glede na mediano stolpa (mV)","rep.hist_avg":"Povprečje celic modula glede na mediano stolpa (mV)","rep.table":"Vrednosti zadnjih {n} dni – najnižja celica modula glede na mediano (mV)","rep.day":"Dan","rep.soc":"SOC","rep.trend_val":"{da}: {a} mV, {db}: {b} mV.","rep.bms":"Dnevnik dogodkov BMS","rep.errors":"Napake (zadnjih {n} dni)","rep.no_errors":"nobene","rep.footer":"Ustvarjeno s HA BYD HVS/HVM Logger (kartica celic {v}). Vrednosti iz BMS prek integracije byd_hvs; vrednosti modulov ob najnižjem SOC dneva (dnevni arhiv).","rep.xh_hint":"Namig: z miško se pomaknite čez graf (na telefonu tapnite ali podrsajte s prstom) – okence pokaže vse vrednosti tistega dne. Pojmi, podčrtani s pikicami, in številke v njihovih vrsticah in stolpcih se razložijo enako.","rx.type":"Tip baterije po BMS, stolpi × moduli na stolp in iz tega nazivna kapaciteta (nazivna vrednost tipa × število modulov).","rx.soc":"Stanje napolnjenosti (SOC) po BMS.","rx.soh":"Stanje zdravja (SOH) po BMS: ocenjeni delež nazivne kapacitete, ki je še uporaben.","rx.uminmax":"Najnižja in najvišja napetost celice; pod tem, za katero celico gre (npr. M2.7 = modul 2, celica 7).","rx.uavdiff":"Povprečje vseh napetosti celic / razlika med najvišjo in najnižjo celico.","rx.temps":"Najnižja in najvišja temperatura, ki jo BMS meri v modulih.","rx.e_in":"Energija v baterijo po števcu baterije v nastavitvah energije Home Assistanta, od navedenega meseca.","rx.e_out":"Energija iz baterije po števcu baterije v nastavitvah energije Home Assistanta, od navedenega meseca.","rx.e_eta":"Izpraznjeno deljeno z napolnjenim, iz istih števcev.","rx.bmu_in":"Energija v baterijo po števcu BMU v celotni življenjski dobi baterije. Pri majhni obremenitvi meri premalo.","rx.bmu_out":"Energija iz baterije po števcu BMU v celotni življenjski dobi baterije. Pri majhni obremenitvi meri premalo.","rx.bmu_eta":"Izpraznjeno deljeno z napolnjenim po števcih BMU, ki pri majhni obremenitvi merijo premalo.","rx.bal":"Celice, ki jih BMS trenutno izravnava: prek uporov prazni celice, ki so višje od ostalih, da so vse na enaki ravni.","rx.fw":"BMU: krmiljenje celotne baterije. BMS: krmiljenje vsakega stolpa.","rx.col_u":"Napetost modula: vsota napetosti njegovih celic.","rx.col_minmax":"Najnižja in najvišja napetost celice v modulu.","rx.col_avdiff":"Povprečje napetosti celic modula / razlika med najvišjo in najnižjo celico.","rx.col_t":"Od najnižje do najvišje temperature v modulu.","rx.h_day":"Vse vrednosti v vrstici so iz trenutka z najnižjim stanjem napolnjenosti tistega dne.","rx.h_soc":"Najnižje stanje napolnjenosti dneva.","rx.h_mod":"Modul {m}: najnižja celica modula glede na mediano vseh celic stolpa, v mV. Rumeno od {w} mV pod njo, rdeče od {a} mV.","rx.h_lo":"Najnižja celica {v} mV pod mediano stolpa, pri najnižjem stanju napolnjenosti dneva ({soc}).","rx.h_hi":"Najnižja celica {v} mV nad mediano stolpa, pri najnižjem stanju napolnjenosti dneva ({soc}).","rx.h_eq":"Najnižja celica točno na mediani stolpa, pri najnižjem stanju napolnjenosti dneva ({soc}).","rx.h_ok":"Brez posebnosti: rumeno šele od {w} mV pod mediano.","rx.c_cell":"Celica (npr. M2.7 = modul 2, celica 7), najšibkejše najprej.","rx.c_first":"Mediana na začetku obdobja (število dni v glavi stolpca): odmik celice od mediane stolpa.","rx.c_last":"Mediana na koncu obdobja (število dni v glavi stolpca): odmik celice od mediane stolpa.","rx.c_change":"Zadnja vrednost minus začetek. Rumeno od padca za 20 mV, rdeče od 50 mV: celica zaostaja za stolpom.","rx.b_avg":"Koliko minut na dan je bila vsaka celica modula v povprečju izravnavana, v vseh dneh obdobja.","rx.b_days":"Delež dni, ko je BMS v tem modulu sploh izravnaval.","rx.b_cells":"V dneh z izravnavo: koliko celic modula je v povprečju sodelovalo.","rx.k_date":"Dan, ko se je meritev končala.","rx.k_dir":"Napolnjeno od prazne do polne ali odvzeto od polne do prazne.","rx.k_kwh":"Izmerjena energija med prazno in polno; energija v nasprotni smeri je že odšteta.","rx.k_pct":"Izmerjena energija deljena z nazivno kapaciteto.","rx.k_h":"Kako dolgo je trajala meritev od prazne do polne ali od polne do prazne.","rx.k_soc":"Stanje napolnjenosti po BMS, ko je bila zaznana prazna ali polna. Če je daleč od 1 % ali 100 %, je bil prikaz napačen.","rx.k_other":"Energija v nasprotni smeri med meritvijo – v kWh že odšteta.","rx.cap_min":"Za vsak modul najnižja celica minus mediana vseh celic stolpa. Mediana je srednja vrednost – ena sama šibka celica jo komaj premakne.","rx.cap_avg":"Povprečje vseh celic modula minus mediana stolpa. Če je nižje cel modul, se to pokaže tukaj; ena sama šibka celica prej pri »{k}«.","rx.cap_bal":"Izravnava: BMS prek uporov prazni celice, ki so višje od ostalih, da so vse na enaki ravni.","rx.cap_cap":"Prazna: najnižja celica doseže ≈ 2,85 V, BMS nastavi 1 %. Polna: najvišja celica doseže ≈ 3,65 V, BMS nastavi 100 %.","rx.cap_jump":"Za koliko odstotnih točk BMS premakne svoje stanje napolnjenosti, ko zazna prazno (rdeče) ali polno (zeleno) – npr. s 13 na 1 %. Večji kot je, bolj je bil prikaz prej napačen.","rx.trend":"Dnevni minimum najšibkejše celice glede na mediano, iz dolgoročne statistike Home Assistanta. Črtkano: prag opozorila (rumeno) in prag alarma (rdeče).","rep.tip_warn":"Rumeno: {v} mV ali več pod mediano stolpa (prag opozorila)","rep.tip_bad":"Rdeče: {v} mV ali več pod mediano stolpa (prag alarma)","hist.v_mod":"Moduli","hist.v_bal":"Izravnava","hist.v_cap":"Zmogljivost","hist.bal_intro":"Pri izravnavi BMS prazni posamezne celice prek uporov, da so vse na enaki ravni – to so celice, ki so višje od ostalih. Za vsak modul je prikazano, koliko minut na dan so bile njegove celice v povprečju izravnavane (drseče povprečje 7 dni). Modul, ki se skoraj ne izravnava, medtem ko se drugi veliko, je nižje od ostalih.","hist.cap_intro":"Meri se energija, ki je med prazno in polno baterijo res šla v baterijo ali iz nje. Prazna: najnižja celica doseže ≈ 2,85 V – BMS nastavi stanje napolnjenosti na 1 %. Polna: najvišja celica doseže ≈ 3,65 V – BMS ga nastavi na 100 %. Kaj je uporabno, torej odločata najnižja in najvišja celica. Za primerjavo nazivna zmogljivost in črtkano energija, ki je pri praznjenju prišla ven na 100 % prikaza SOC (med 30 in 95 %) – če je prikaz pravilen, je blizu uporabne zmogljivosti. Če se BMS moti, njegovo stanje napolnjenosti na koncih skoči (spodnji graf).","hist.mk_fw":"FW","hist.mk_fw_l":"posodobitev vdelane programske opreme","hist.mk_sn":"SN","hist.mk_sn_l":"spremenjena serijska številka (zamenjan modul?)","hist.mk_err":"!","hist.mk_err_l":"napaka po BMS","hist.mk_fail":"neuspešna","hist.mk_own":"rjava: lastna oznaka","hist.mk_ends_u":"črtice spodaj: prazna po BMS","hist.mk_ends_o":"črtice zgoraj: polna po BMS","hist.mk_u":"prazna po BMS ({a} → {b} %)","hist.mk_o":"polna po BMS ({a} → {b} %)","hist.bal_y":"Izravnava na celico (minute na dan, drseče povprečje 7 dni)","hist.bal_tip":"{date}: {name} {v} min na celico (tisti dan {d} min)","hist.bal_avg":"Ø minut na celico in dan","hist.bal_days":"Dnevi z izravnavo","hist.bal_cells":"Izravnavane celice (Ø)","hist.bal_low":"Modul {m} se izravnava veliko redkeje kot ostali – njegove celice so nižje od celic drugih modulov.","hist.ix_none":"Še ni vrednosti – skript dnevnega arhiva od različice 1.2.0 jih izračuna za vse dni (do 25 s na zagon).","hist.cap_l":"napolnjeno prazna → polna","hist.cap_v":"odvzeto polna → prazna","hist.cap_scale":"na 100 % prikaza SOC (praznjenje 30–95 %)","hist.cap_scale_tip":"{date}: {v} kWh na 100 % prikaza SOC (praznjenje med 30 in 95 %, povprečje 30 dni)","hist.cap_tip":"{date}: {dir} {v} kWh ({p} % nazivne zmogljivosti)","hist.cap_nom":"nazivna zmogljivost {v} kWh","hist.cap_last":"Nazadnje {dir}: {v} kWh dne {date} – {p} % nazivne zmogljivosti ({n} kWh).","hist.cap_scale_last":"Pri praznjenju med 30 in 95 % je nazadnje prišlo ven ≈ {v} kWh na 100 % prikaza SOC.","hist.cap_thru":"Odvzeto v obdobju: {v} kWh ≈ {c} polnih ciklov.","hist.cap_src_wr":"Energija iz števcev baterije v razsmerniku ({n} od {m} dni) – po BMS bi bilo {p} % manj.","hist.cap_src_bms":"Energija po BMS (byd_hvs). Pri majhni obremenitvi lahko BMS izmeri premajhen tok (izmerjeno na HVS 12,8) – natančnejši so števci baterije v razsmerniku (spremljevalna integracija od 0.5.0).","hist.cap_none":"V obdobju še ni meritve: baterija mora biti enkrat prazna (najnižja celica ≤ 2,865 V pod 30 % ali SOC ≤ 2 % – tam BMS nastavi 1 %) in nato polna (najvišja celica ≥ 3,64 V ali SOC ≥ 99,5 %) – ali obratno – z vmes popolnimi dnevi arhiva in skoraj brez energije v nasprotni smeri.","hist.cap_how":"Kako nastane meritev: baterijo enkrat popolnoma izprazniti – najbolje z majhnim, enakomernim tokom (≈ 0,2 C{kw}), dokler BMS ne skoči na 1 % – in jo nato brez prekinitve napolniti do polnega, ali obratno. Če se razsmernik ustavi prej pri svojem najnižjem stanju napolnjenosti ali pri rezervi za izpad, prazne točke ni – kdor ju za to zniža, naj ju potem povrne.","hist.cap_y":"Energija med prazno in polno (kWh)","hist.jump_y":"Skok stanja napolnjenosti na koncih po BMS (odstotne točke)","hist.jump_u":"spodaj (prazna)","hist.jump_o":"zgoraj (polna)","hist.jump_tip":"{date}: {kind} {a} → {b} % ({v} točk)","hist.jump_last":"Nazadnje prazna {date}: BMS je še kazal {a} % in nastavil {b} % ({v} točk; Ø zadnjih petih {m}).","hist.jump_none":"Ni skokov in ni finih kalibracij – prihajajo iz dnevnika BMS (del paketa bmslog ali spremljevalna integracija od 0.3.0).","hist.col_date":"Datum","hist.col_dir":"Meritev","hist.col_pct":"nazivne","hist.col_h":"Trajanje","hist.col_soc":"SOC po BMS","hist.col_other":"Nasprotna smer (kWh)","rep.bal":"Izravnava – zadnjih 365 dni","rep.cap":"Zmogljivost","rep.marks":"Oznake","hist.cap_soh":"Zdravje po BMS (SoH): {v} % – to bi bilo ≈ {k} kWh.","hist.v_cell":"Celice","hist.cell_intro":"Odmik vsake celice izbranega modula od mediane njenega stolpa pri najnižjem stanju napolnjenosti dneva. Privzeto samo dnevi, ko je stanje napolnjenosti padlo do 10 % – le ti so primerljivi, saj so odmiki tem večji, čim nižje je stanje napolnjenosti. Barvno štiri najšibkejše celice; tabela primerja mediano prvih in zadnjih 7 dni.","hist.cell_y":"Celica glede na mediano stolpa pri najnižjem stanju napolnjenosti (mV)","hist.cell_cmp":"dnevi do 10 %","hist.cell_all":"vsi dnevi","hist.cell_rest":"ostale celice","hist.cell_tip":"{date}: {name} {v} mV (stanje napolnjenosti {soc} %)","hist.cell_first":"začetek (mediana 7 dni)","hist.cell_last":"nazadnje (mediana 7 dni)","hist.cell_none_cmp":"V obdobju ni dni, ko bi stanje napolnjenosti padlo do 10 % – prikazani so vsi dnevi.","hist.col_cell":"Celica","hist.cd_none":"Še ni vrednosti po celicah – skript dnevnega arhiva od različice 1.3.0 jih izračuna za vse dni (do 25 s na zagon).","rep.cells":"Najšibkejše celice – {name} (dnevi s stanjem napolnjenosti do 10 %)","hist.zn_tip":{"one":"prisilno dopolnjevanje iz omrežja","two":"{n} prisilni dopolnjevanji iz omrežja","few":"{n} prisilna dopolnjevanja iz omrežja","other":"{n} prisilnih dopolnjevanj iz omrežja"},"hist.zn_leg":{"one":"rdeča pika: {n} prisilno dopolnjevanje v obdobju (razsmernik dopolnjuje iz omrežja pod rezervo; iz urnih vrednosti)","two":"rdeče pike: {n} prisilni dopolnjevanji v obdobju (razsmernik dopolnjuje iz omrežja pod rezervo; iz urnih vrednosti)","few":"rdeče pike: {n} prisilna dopolnjevanja v obdobju (razsmernik dopolnjuje iz omrežja pod rezervo; iz urnih vrednosti)","other":"rdeče pike: {n} prisilnih dopolnjevanj v obdobju (razsmernik dopolnjuje iz omrežja pod rezervo; iz urnih vrednosti)"},"rpg.forced":"prisilno dopolnjevanje","rpg.forced_tip":"dopolnjevanje do rezerve {a}–{b} · ~{wh} Wh","bms.v.list":"Seznam","bms.v.months":"Meseci","bms.m.months":{"one":"{n} mesec","two":"{n} meseca","few":"{n} meseci","other":"{n} mesecev"},"bms.m.month":"Mesec","bms.m.cal":"Fina kalibracija","bms.m.rough":"Groba kalibracija","bms.m.ju":"Skok spodaj (število · povpr. točke)","bms.m.jo":"Skok zgoraj (število · povpr. točke)","bms.m.bal":"Izravnavanje povpr. min na celico in dan","bms.m.err":"Napake","bms.m.fw":"Vdelana programska oprema (dnevi)","bms.m.on":"Vklopi","bms.m.none":"V dnevniku BMS še ni dogodkov.","bms.m.note":"Po mesecih iz celotnega dnevnika BMS: fine kalibracije, skoki stanja napolnjenosti na koncih, napake, posodobitve vdelane programske opreme in vklopi. Izravnavanje je iz dnevnega arhiva (povprečje vseh modulov), ker dnevnik BMS daje dogodke izravnavanja le za zadnjih {d} dni.","pop.bilanz":"Bilanca","pop.bilanz_t":"Bilanca baterije","pop.steuerung":"Upravljanje","pop.steuerung_t":"Upravljanje baterije","card.name":"Celice baterije (BYD HVS/HVM)","card.desc":"Vse celice baterije BYD (1–3 stolpi) po modulih z odstopanjem, uravnoteženjem in potekom 24 ur","tw.link":"Link {v} V","tw.link_tip":"Napetost na linku (izhod stolpa do razsmernika)","tw.cut":"odklopljen","tw.cut_tip":"Link tega stolpa skoraj nima napetosti, drug stolp pa jo ima: stolp je odklopljen od vodila (npr. poln ali celica previsoka) in trenutno ne polni in ne prazni.","rpg.tsoc":"Stolp {t}","ed.title":"Naslov","ed.title_h":"prazno = vrsta in velikost baterije","ed.watch":"Opazovane celice","ed.watch_h":"število = celica v stolpu 1, sicer M1.15, T2.M1.15 ali T2.47","ed.trend":"Trend najšibkejše celice","ed.entity":"Senzor","ed.days":"Dnevi","ed.warn_mv":"Rumeno od (pod mediano)","ed.alarm_mv":"Rdeče od (pod mediano)","ed.scale":"Lestvica","ed.minmax":"Min/maks na celico","ed.balancing_style":"Uravnavanje prikaži kot","ed.start_h":"Lestvica, min/maks in uravnavanje so začetne vrednosti – spodaj na kartici preklopljive za vsako napravo","ed.soc_estimate":"Oceni SOC modula","ed.balance_gain":"Izravnava po modulih (eksperimentalno)","ed.balance_gain_h":"Samo s senzorjem „Balancing caught up“ spremljevalne integracije od 1.2.0 – privzeto je onemogočen in ga je treba v HA omogočiti.","ed.replay":"Vrstica predvajanja","ed.info":"Podatki o bateriji","ed.more":"Več nastavitev","ed.language":"Jezik","ed.lang_auto":"kot Home Assistant","ed.totals":"Števci za »noter / ven«","ed.totals_h":"Nastavitve energije: vsa dolgoročna statistika; BMU: števci baterije","ed.tot_energy":"Nastavitve energije","ed.tot_bmu":"BMU baterije","ed.power_positive":"Moč pozitivna pri","ed.pw_discharge":"praznjenju (kot byd_hvs)","ed.pw_charge":"polnjenju","ed.history_days":"Dnevi v zgodovini HA","ed.history_h":"kako dolgo recorder hrani podatke (privzeto 10)","ed.prefix":"Začetek ID-jev entitet","ed.prefix_h":"privzeto byd","ed.yaml":"»{key}« je mogoče nastaviti le v urejevalniku kode","hist.fine_leg":"fina kalibracija (prikazano − cilj)","hist.fine_tip":"{date}: fina kalibracija – prikazano {a} %, cilj {b} % ({v} točk)","hist.fine_rest":"prilagajanje se je končalo pri {a} % (cilj {b} %)","hist.fine_low":"v 24 h vseeno prazna: {a} → {b} %","hist.fine_last":"Nazadnje fina kalibracija {date}: prikazano {a} % · cilj {b} % ({v} točk; Ø zadnjih petih {m}).","hist.fine_note":"Fina kalibracija: pri majhnem toku BMS na novo oceni stanje napolnjenosti (cilj) in prikaz počasi približuje. Plus pomeni kot pri »spodaj«: kazal je več, kot je bilo v bateriji. Namig, ne meritev zmogljivosti – cilj ni vedno pravi; včasih v enem dnevu vseeno pride »prazna«.","hist.jump_y2":"Skok na koncih in odstopanje pri fini kalibraciji po BMS (odstotne točke)","kpi.eta_bad_sub":"preverite statistiko","kpi.eta_young_sub":"še premalo podatkov","kpi.eta_bad_tip":"Več ven kot noter: izpraznjeno {o} kWh, napolnjeno pa le {c} kWh (od {d}) – toliko baterija ne more oddati, tudi če je bila na začetku polna. Običajno manjka del dolgoročne statistike ali pa je bil zamenjan števec. Preverite v Nastavitve → Orodja → Statistics (starejše različice: Orodja za razvijalce → Statistika).","kpi.eta_young_tip":"Izpraznjeno {o} kWh in napolnjeno {c} kWh (od {d}): baterija je bila ob začetku statistike napolnjena. Izkoristek postane povedan šele po nadaljnjih polnjenjih.","kpi.tot_meter":"Stanje števcev senzorjev: {c} / {o} kWh, {eta} %","kpi.eta_months":"Meseci, ko je več šlo ven kot noter – več, kot lahko da polna baterija: {list}.","kpi.eta_months_ok":"Tam dolgoročna statistika ni pravilna, zato je izkoristek negotov – brez teh mesecev ocenjeno {eta}. Preverite v Nastavitve → Orodja → Statistics (starejše različice: Orodja za razvijalce → Statistika).","ver.pkg":"Paket {v}","ver.stale":"Nameščen je paket {neu}, ta brskalnik pa še izvaja {alt} iz predpomnilnika. Nova različica je zdaj prenesena: znova naložite stran. Če »Info baterija« nato še kaže {alt}: Ctrl+F5 (Mac: Cmd+Shift+R, Safari: Option+Cmd+R), sicer izpraznite predpomnilnik brskalnika; v aplikaciji Companion »Reset frontend cache«.","bms.p.14":"14 dni","hist.cell_first_n":"začetek (mediana: {d})","hist.cell_last_n":"nazadnje (mediana: {d})","hist.cell_first_none":"začetek","hist.cell_short":"Število dni v obdobju: {n} – tabela zato primerja začetek in konec (mediana: {d}).","hist.cell_one":"V obdobju je le en dan – zaenkrat ni česa primerjati.","ml.lbl":"Zaostanek","ml.even":"izenačen","ml.learn":"se uči {n}/{min}","ml.wait":"čaka","ml.old":"prestaro","ml.unk":"neznano","ml.tip":"Eksperimentalno – senzor „Module lag“ spremljevalne integracije.","ml.tip_val":"Zaostanek za mediano modulov svojega stolpa: {v} (≈ {p} % kapacitete celice, razpon ±{sp} Ah; + = manj napolnjen, − = bolj).","ml.tip_meas":"Izmerjeno {d} med polnjenjem na stopnici pri približno 3,34 V ({a} A), napetost celice popravljena za tok × naučeno upornost celice.","ml.tip_calc":"Nazadnje izmerjeno {d} ({mw}), od takrat izračunano iz minut izravnave – zato razpon vsak dan raste.","ml.tip_learn":"Še se uči upornosti posameznih celic iz skokov toka: {n} od {min}. Nato meri ob naslednjem polnjenju čez približno 60 % z največ {a} A.","ml.tip_wait":"Upornost celic naučena ({n} skokov). Čaka na polnjenje čez približno 60 % z največ {a} A.","ml.tip_old":"Zadnja meritev ({d}) je starejša od 6 tednov – brez vrednosti do naslednje meritve ob polnjenju čez približno 60 % z največ {a} A.","ml.tip_unk":"Po vrzeli v podatkih, daljši od 2 ur, je stanje neznano – do naslednje meritve.","ml.why_strom":"Zadnje polnjenje čez stopnico je imelo več kot {a} A – tam meritev ni preverjena.","ml.why_zellen":"Pri zadnjem polnjenju je stopnico čisto prečkalo premalo celic.","ml.none":"v teku","ml.run":"računa …","ml.err":"napaka","ml.nodata":"ni podatkov","ml.tip_first":"Še brez zagona: prvi se začne približno 3 minute po vklopu senzorja ali ponovnem zagonu Home Assistanta in prebere do 10 dni iz snemalnika.","ml.tip_run":"Prav zdaj računa. Prvi zagon prebere do 10 dni iz snemalnika in lahko traja nekaj minut.","ml.tip_err":"Zadnji zagon ({d}) ni uspel: {f}. Naslednji poskus čez eno uro, podrobnosti v dnevniku Home Assistanta.","ml.tip_nomod":"V snemalniku ni senzorjev modulov byd_hvs (sensor.byd_tower_…_module_…) – izklopljeni ali izključeni iz snemalnika? Zadnji zagon: {d}.","ml.tip_nocell":"Stolp {t} izpuščen: vsaj en modul v zadnji uri ni imel vrednosti celic v snemalniku. Naslednji poskus čez eno uro (zadnji zagon: {d}).","ml.tip_none":"Zadnji zagon {d}: za ta modul še ni rezultata. Naslednji zagon čez eno uro.","dk.ml":"Zaostanek (eksp.)","dk.ml_meas":"izmerjeno {d}","dk.ml_calc":"izračunano od {d}","ed.module_lag":"Zaostanek po modulih (eksperimentalno)","ed.module_lag_h":"Samo s senzorjem „Module lag“ spremljevalne integracije od 1.3.0 – privzeto je onemogočen; uči se šele, ko ga omogočite (vsako uro, iz zapisovalnika).","pk.btn":"Paket","pk.title":"Paket","pk.tip":"Vse kartice in integracije paketa z različico – za iskanje napak","pk.dot":"Nekaj se ne ujema – podrobnosti v oknu","pk.wait_all":"Preverjanje …","pk.wait":"preverjanje …","pk.sum_ok":"Vse je v redu: nobena kartica ni stara ali naložena dvakrat, integracije so nastavljene.","pk.sum_warn":{"one":"{n} točka se ne ujema – podrobnosti spodaj v oranžni.","two":"{n} točki se ne ujemata – podrobnosti spodaj v oranžni.","few":"{n} točke se ne ujemajo – podrobnosti spodaj v oranžni.","other":"{n} točk se ne ujema – podrobnosti spodaj v oranžni."},"pk.sec_cards":"Kartice","pk.sec_ints":"Integracije","pk.sec_env":"Okolje","pk.h_card":"Kartica · vsebina","pk.h_browser":"Brskalnik","pk.h_server":"Strežnik","pk.h_status":"Stanje","pk.h_int":"Integracija · vsebina","pk.h_ver":"Različica","pk.need_self":"ta kartica","pk.need_btn":"gumb »{b}«","pk.need_req":"potrebna","pk.need_log":"za dnevnik BMS in zgodovino","pk.v_unk":"neznana","pk.st_ok":"posodobljena","pk.st_old":"stara – znova naložite stran","pk.st_diff":"drugačna kot na strežniku – znova naložite stran","pk.st_off":"ni vključena","pk.st_miss":"manjka – gumb jo potrebuje","pk.st_dup":"naložena večkrat ({v}), teče prva – preverite vire: paket vnesite samo enkrat","pk.st_unk":"teče, ne sporoča različice (pred paketom 1.55.0)","pk.st_run":"teče","pk.bp_na":"preverljivo samo z upravljanjem baterije","pk.bp_admin":"preverljivo samo kot skrbnik","pk.bp_err":"seznam ni na voljo","pk.bp_none":"nobenega v Home Assistant","pk.bp_ok":"{n} v Home Assistant, vsi posodobljeni","pk.bp_old":"{n} v Home Assistant, {o} starejših – upravljanje baterije: »Posodobi blueprinte«","pk.ist_ok":"nastavljena","pk.ist_none":"ni nameščena","pk.ist_nosetup":"nameščena, ni nastavljena","pk.ist_noent":"naložena, a brez entitet","pk.ist_upd":"na voljo {v}","pk.i_byd":"daje podatke celic","pk.i_log":"dnevnik BMS, dnevni arhiv, interval branja","pk.i_fbm":"2.0: dnevnik BMS, dnevni arhiv in upravljanje","pk.e_ha":"Home Assistant","pk.e_view":"Prikaz","pk.e_load":"Kartice naložene prek","pk.e_loader":"datoteka za nalaganje ({p})","pk.e_both":{"one":"datoteka za nalaganje ({p}) in {n} posamezen vir","two":"datoteka za nalaganje ({p}) in {n} posamezna vira","few":"datoteka za nalaganje ({p}) in {n} posamezni viri","other":"datoteka za nalaganje ({p}) in {n} posameznih virov"},"pk.e_single":{"one":"{n} posamezen vir ({p})","two":"{n} posamezna vira ({p})","few":"{n} posamezni viri ({p})","other":"{n} posameznih virov ({p})"},"pk.e_bat":"Baterija","pk.e_admin":"skrbnik","pk.e_user":"ni skrbnik","pk.e_app":"aplikacija Companion","pk.copy":"Kopiraj za iskanje napak","pk.copied":"Kopirano ✓","pk.copy_fail":"Kopiranje ni mogoče","pk.reload":"Znova naloži stran","pk.copy_note":"Brez serijske številke, naslovov, imen in ID-jev entitet – lahko gre tako na forum.","pk.n.akku-zellen":"Celice baterije","pk.n.akku-steuerung":"Upravljanje baterije","pk.n.akku-bilanz":"Bilanca baterije","pk.n.pv-auswertung-neo":"Analiza FV Neo","pk.n.pv-statistik":"Statistika FV","pk.n.mppt-heatmap":"Toplotni zemljevid MPPT","pk.n.sonnen-vorschau":"Sončna napoved","pk.n.reiter":"Zavihki","pk.n.byd-akku-dashboard":"Nadzorna plošča »Baterija BYD«","pk.n.daten-import":"Uvoz podatkov","pk.n.blueprints":"Blueprints","pk.d.akku-zellen":"Celice po modulih, odstopanje, izravnava, zgodovina in poročilo","pk.d.akku-steuerung":"Samodejno, polnjenje iz omrežja, praznjenje, funkcije in nastavitev","pk.d.akku-bilanz":"Kaj prinese baterija (€), zgodovina, ali ustreza sistemu","pk.d.pv-auswertung-neo":"Nov videz: tok energije, dnevi, meseci, baterija in zavihki","pk.d.pv-statistik":"Proizvodnja, poraba in prihranek: dan, mesec, leto","pk.d.mppt-heatmap":"Urni donos po nizu","pk.d.sonnen-vorschau":"Sončni donos naslednjih dni, najboljši čas za naprave","pk.d.reiter":"Več kartic z zavihki za preklop","pk.d.byd-akku-dashboard":"Baterija, analiza FV in upravljanje v enem pogledu","pk.d.daten-import":"Prevzem starih podatkov iz BYD-Loggerja in Solar.web","pk.d.blueprints":"Predloge za avtomatizacije upravljanja baterije","ed.paket":"Gumb »Paket«"},
  "hr":{"title":"Ćelije baterije","title.towers":{"one":"{n} toranj","few":"{n} tornja","other":"{n} tornjeva"},"no_data":"nema podataka","tower":"Toranj {t}","src.battery":"baterija","soc.val":"SOC {soc} %","msg.no_cells":"Nema podataka o ćelijama – je li integracija byd_hvs postavljena s opcijom „Objedini module” (aggregate_modules)?","msg.expected":" Očekuju se senzori poput {id}.","msg.silent":"Nema podataka o ćelijama: senzori byd_hvs postoje, ali trenutačno ništa ne daju. Je li baterija dostupna? Nakon ponovnog pokretanja Home Assistanta traje nekoliko minuta.","msg.no_byd":"Nema podataka o ćelijama: integracija byd_hvs nije postavljena. Instalirajte je i dodajte je u Postavke → Uređaji i usluge.","msg.no_modules":"Nema podataka o ćelijama: byd_hvs je postavljena, ali senzori poput {id} nedostaju ili su onemogućeni. U opcijama byd_hvs uključite „Objedini module” (aggregate_modules).","msg.open_byd":"Otvori byd_hvs","msg.error":"Pogreška pri izradi kartice.","kpi.soc":"SOC","kpi.power":"Snaga","kpi.voltage":"Napon","kpi.spread":"Δ ćelija","kpi.min":"najniža ćelija","kpi.max":"najviša ćelija","kpi.temp":"Temperatura","kpi.soh":"Zdravlje (SoH)","kpi.energy":"unutra / van (kWh)","kpi.eta":"Učinkovitost","kpi.since":"od {d}","kpi.tot_src":"Brojila baterije u postavkama energije od {d}","kpi.tot_bmu":"BMU baterije: {c} / {o} kWh, {eta} % – pri malom opterećenju mjeri premalo","kpi.total":"ukupno","kpi.day_today":"danas","kpi.day_yesterday":"jučer","kpi.day_tip":"Gore: unutra / van dana {day} (statistika Home Assistanta). Ispod: ukupno.","kpi.tot_bmu_life":"Ukupno: brojila BMU-a kroz cijeli vijek baterije – pri malom opterećenju mjere premalo.","kpi.tot_bmu_only":"Brojila BMU-a za cijeli vijek baterije – nije dnevna vrijednost. Dnevne vrijednosti prikazuje nadzorna ploča Energija čim se baterija doda u postavkama energije.","pw.idle":"miruje","pw.charge":"puni {p}","pw.discharge":"prazni {p}","watch.label":"Praćene:","watch.cell":"Ćelija {name}","trend.title_short":"Trend najslabije ćelije (dnevni minimum)","trend.collecting":"Prikuplja podatke od danas – za nekoliko dana ovdje će se pojaviti tijek.","trend.title":"Trend najslabije ćelije (dnevni minimum, mV u odnosu na medijan)","trend.now":"sada {v} mV","trend.point":"{date}: {v} mV – dodirnite za reprodukciju dana","mod.name":"Modul {m}","mod.name_tower":"Toranj {t} · Modul {m}","mod.tip":"Dodirnite za detalje: {name}","mi.sum":{"one":"Napon modula = zbroj {n} ćelije.","few":"Napon modula = zbroj {n} ćelije.","other":"Napon modula = zbroj {n} ćelija."},"mi.soc_src":" SOC {soc} iz BMS-a ({src}) – BYD ne daje SOC za pojedine module.","mi.est":" Procjena ≈ {v} %: {why}.","mi.est_none":" Procjena: {why}.","mg.lbl":"Uravnoteženje","mg.per":"30 d","mg.exp":"eksp.","mg.tip":"Eksperimentalno – senzor „Balancing caught up” prateće integracije. U 30 dana ovaj je modul uravnoteženjem nadoknadio {v30} u odnosu na medijan svog tornja (7 dana: {v7}, 90 dana: {v90}; broj dana: {d}, stanje {bis}). Izračunato iz minuta uravnoteženja u dnevnoj arhivi × {ma} mA, nije mjerenje – ne govori gdje je modul. + = nadoknađeno, − = uravnotežen više od medijana.","est.rest_only":"samo u mirovanju (najmanje 10 min bez punjenja/pražnjenja)","est.rest_unknown":"mirovanje nije prepoznatljivo","est.flat":"između 10 i 95 % napon mirovanja LFP-a je previše ravan","est.calc":"{soc} % iz BMS-a {sign} {d} mV ÷ {k} mV/% (napon mirovanja, mjerodavan samo na krajevima)","cell.tip":"{name} (ćelija {n}): {v} V · {dev} mV u odnosu na medijan","cell.tip_tower":"{name} (toranj {t}, ćelija {n}): {v} V · {dev} mV u odnosu na medijan","cell.bal":" · balansira se","tw.bal":"balansiranje: {n}","tw.no_bal":"bez balansiranja","bal.show_as":"Prikaži balansiranje kao","bal.dots":"Točke","bal.bars":"Stupci","bal.count":{"one":"{n} ćelija se balansira","few":"{n} ćelije se balansiraju","other":"{n} ćelija se balansira"},"bal.none":"nema aktivnog balansiranja","bal.unknown":"Balansiranje nepoznato (senzor isključen)","bal.unknown_tip":"U byd_hvs je senzor „Tower 1 Balancing Status” prema zadanim postavkama onemogućen – omogućite ga pod Uređaji i usluge","leg.normal":"normalno","leg.lower":"≥ {mv} mV niže","leg.median":"— Medijan {v} V","age.none":"Ažurirano –","age.s":"Ažurirano prije {n} s","age.min":"Ažurirano prije {n} min","age.replay":"Reprodukcija {t}","guide.warn":"{v} V granica upozorenja","guide.brake":"{v} V početak kočnice punjenja","scale.title":"Skala stupaca ćelija","scale.btn":"⇕ Skala: {label}","scale.auto":"Auto","scale.day":"Dan","scale.day_range":"Dan {lo}–{hi} V","scale.custom":"Vlastita","scale.lo":"Donja granica skale","scale.hi":"Gornja granica skale","scale.hint_auto":"Od malo ispod najniže do malo iznad najviše ćelije: prikazuje i najmanje razlike, ali skače s vrijednostima.","scale.hint_day":"Fiksno na najnižu i najvišu ćeliju reproduciranog dana – tijekom reprodukcije ništa ne skače.","scale.hint_day_wait":"Vrijedi čim se gore reproducira dan; do tada kao Auto.","scale.hint_fixed":"Fiksno: prikazuje gdje je baterija u apsolutnom smislu. Razlike ispod otprilike 10 mV tada se vide samo po bojama.","poll.btn":"⏱ Očitavanje","poll.btn_cur":"⏱ Očitavanje svakih {s} s","poll.label":"Očitavanje baterije svakih","poll.min_tip":"Integracija BYD dopušta najmanje {min} s","poll.busy":"mijenja se …","poll.cur":"trenutačno svakih {s} s","poll.hint":"Kraće = preciznije, ali veće opterećenje upravljača baterije. Ako paralelno radi i logger, kod kratkih intervala češće se ometaju; ispod {min} s nije moguće. Postavke byd_hvs ostaju nepromijenjene.","dlg.prev":"prethodni modul","dlg.next":"sljedeći modul","dlg.close":"Zatvori","dlg.cells":"Ćelije","dlg.hist24":"Povijest 24 h","dlg.hist_day":"Povijest {day}","dlg.last24":"Zadnja 24 h","dlg.pick_time":"Odaberi trenutak","dlg.now_btn":"Sada","dlg.grid":"Pregled ćelija","dlg.grid_hint":"dodir = isticanje u povijesti","dlg.temps":"Temperature","dlg.live":"sada","dlg.at":"Stanje u {time}","dlg.at_soc":"Stanje u {time} · SOC {soc} %","dlg.no_cells":"Nema podataka o ćelijama za ovaj modul – senzor {id} trenutačno ništa ne isporučuje.","dlg.median":"Medijan {v} V","dlg.median_tower":"Medijan tornja {v} V","dlg.sel_hint":"Dodirnite ćeliju za detalje","dlg.sel_ext":" · 24 h: min. {min} V ({tmin}), maks. {max} V ({tmax})","dlg.sensors":{"one":"{n} senzor","few":"{n} senzora","other":"{n} senzora"},"dk.avg":"Ø napon","dk.vs_all":"prema medijanu svih ćelija","dk.vs_tower":"prema medijanu tornja","dk.delta":"Δ u modulu","dk.bal":"Balansiranje","dk.bal_n":{"one":"{n} ćelija","few":"{n} ćelije","other":"{n} ćelija"},"dk.bal_none":"nema","dk.mod_v":"Napon modula","dk.soc":"SOC (BMS)","dk.soc_tip":"iz BMS-a ({src}) – BYD ne daje SOC za pojedine module","dk.soc_est":"Procijenjeni SOC","dk.mg":"Uravnoteženje 30 d (eksp.)","dk.mg_sub":"7 d {v7} · 90 d {v90}","dcell.tip":"{name}: {v} V · {dev} mV u odnosu na medijan","hist.loading":"Učitavanje povijesti …","hist.err":"Povijest nije dostupna","hist.empty":"Još nema spremljene povijesti – HA prikuplja vrijednosti pri svakom očitavanju.","line.watch":"praćena","line.weakest":"najslabija","line.selected":"odabrana","leg.all":"sve ćelije","leg.med":"Medijan","leg.med_tower":"Medijan tornja","leg.since":"od {time}","rp.play":"Reproduciraj dan","rp.pause":"Pauza","rp.prev":"Prethodni dan","rp.next":"Sljedeći dan","rp.live":"Uživo","rp.slider":"Trenutak u danu","rp.hint":"Odaberite dan i reproducirajte ga – ćelije, pokazatelji i detaljni prikaz tada prikazuju odabrani trenutak.","rp.today":"Danas","rp.yesterday":"Jučer","rp.today_tip":"danas do sada","rp.chip_tip":"Raspon do {sp} mV · najniža ćelija {lo} V","rp.cal":"Kalendar: svi dani u arhivi","rp.loading":"učitavanje {day} …","rp.no_data":"Za {day} nema vrijednosti ćelija.","rp.err_load":"Dan se ne može učitati","cal.prev":"Prethodni mjesec","cal.next":"Sljedeći mjesec","cal.tip":"Raspon do {sp} mV · najniža ćelija {lo} V · stanje napunjenosti {a}–{b} %","cal.ok":"Raspon < 200 mV","cal.ha":"samo povijest HA","mm.title":"Min./maks. po ćeliji","mm.off":"Isklj.","mm.today":"Danas","mm.24h":"24 h","mm.reset":"Od poništavanja","mm.reset_btn":"Poništi sada","mm.hint":"Crveno do najniže vrijednosti, žuto do trenutne vrijednosti, zeleno do najviše vrijednosti u razdoblju.","mm.lo":"Najniža","mm.cur":"sada","mm.hi":"Najviša","mm.p_today":"Min./maks. od ponoći","mm.p_24h":"Min./maks. zadnjih 24 h","mm.p_reset":"Min./maks. od {when}","mm.p_replay":"Min./maks. reproduciranog dana","mm.loading":"Učitavanje min./maks.…","cell.mm":" · najniža {lo} V · najviša {hi} V","bms.btn":"BMS zapis","bms.title":"Zapis događaja BMS-a","bms.loading":"učitavanje …","bms.missing":"Popisa događaja još nema ({url}). Nastaje čim prateća integracija prvi put pročita BMS zapisnik.","bms.count":"{n} događaja · stanje {t}","bms.cal_last":"Zadnja fina kalibracija SOC-a: {t} ({soc}) · {n} u 30 dana","bms.fault_last":"Zadnja greška: {t}","bms.no_fault":"Nema grešaka u zapisu","bms.clock_ahead":"Sat baterije žuri {d}","bms.clock_behind":"Sat baterije kasni {d}","bms.run":"Zadnje čitanje: {t}","bms.f.all":"Sve","bms.f.cal":"Kalibracija","bms.f.chg":"Punjenje/pražnjenje","bms.f.bal":"Uravnoteženje","bms.f.err":"Greške","bms.f.sys":"Sustav","bms.p.7":"7 dana","bms.p.30":"30 dana","bms.p.90":"90 dana","bms.p.all":"Sve","bms.p_note":"Prije zadnjih {d} dana popis sadrži samo fine kalibracije, greške, uključivanja/isključivanja i firmware.","bms.more":"Prikaži još {n}","bms.none":"Nema događaja u ovom odabiru.","bms.raw":"Sirovi podaci","bms.offset":"vrijeme ispravljeno za {d} (sat baterije)","bms.note":"Vremena su u lokalnom vremenu. Unosi zadnjih dana ispravljeni su za odstupanje sata baterije, stariji su u vremenu sata baterije. Dodirnite unos za sirove podatke. Fina kalibracija: stanje napunjenosti ne skače. „prikazano” je stanje napunjenosti prema BMS-u (cijeli broj), „cilj” vrijednost prema naponu ćelija. BMS zatim prikaz postupno prilagođava. „ostatak” na kraju kalibracije ostao je otvoren.","bms.soc":"SOC {v} %","bms.soc_cal":"prikazano {a} % · cilj {b} %","bms.soc_cal_rest":"prikazano {a} % · cilj {b} % (ostatak)","bms.soc_jump":"SOC {a} → {b} %","bms.clock_set":"sat postavljen na {t}","bms.warn":"Upozorenje {n}: {w}","bms.fault":"Riječ greške {v}","bms.nr_u":"najviša ćelija br. {a} · najniža br. {b}","bms.nr_t":"najtopliji osjetnik br. {a} · najhladniji br. {b}","bms.nr_mod":"{n} (modul {m})","poll.off":"Isklj.","poll.cur_off":"isključeno – vrijedi interval byd_hvs","poll.no_logger":"Interval upita postavlja prateća integracija „BYD HVS/HVM Logger”. Bez nje vrijedi interval iz opcija byd_hvs.","poll.open_opts":"Otvori opcije byd_hvs","info.btn":"Info baterija","info.title":"Info baterija","info.total":"Ukupno","info.bms":"BMS {t}","info.serial":"Serijski broj","info.type":"Tip","info.type_val":"{type} · {t} × {m} modula · {kwh} kWh","info.soc":"SOC","info.soh":"SOH","info.u_int":"Napon (unutarnji)","info.u_link":"Napon (link)","info.current":"Struja","info.power":"Snaga punjenja/pražnjenja","info.uminmax":"Umin / Umax","info.uavdiff":"Uprosj / Urazl","info.temps":"Tmin / Tmax","info.t_bat":"Temperatura baterije","info.charged":"ukupno napunjeno","info.discharged":"ukupno ispražnjeno","info.eta":"Učinkovitost","info.src_since":"postavke energije, od {d}","info.src_energy":"postavke energije","info.bmu_charged":"ukupno napunjeno (BMU)","info.bmu_discharged":"ukupno ispražnjeno (BMU)","info.bmu_eta":"Učinkovitost (BMU)","info.bal":"Ćelije u uravnoteženju","info.fw":"Firmware BMU / BMS","info.pt":"Tablica parametara (PT)","info.state":"Stanje","info.inverter":"Izmjenjivač","info.modules":"Moduli","info.mod":"Modul","info.col_u":"U","info.col_minmax":"Umin / Umax (V)","info.col_avdiff":"Uprosj / Urazl","info.col_t":"T","info.col_bal":"Urav.","info.col_soc":"SOC","info.copy":"Kopiraj kao tekst","info.copied":"kopirano ✓","info.soc_tip":"SOC modula samo je procjena – u mirovanju i ispod 10 % ili iznad 95 %; između je napon LFP-a previše ravan.","info.no_logger":"Prateća integracija „BYD HVS/HVM Logger” nije pronađena: bez nje nema gumba BMS zapis ni tijeka. Instalirajte je i dodajte je u Postavke → Uređaji i usluge. Ako je ondje nema, jednom ponovno pokrenite Home Assistant.","info.no_logger_link":"Upute","info.no_bal":"Senzor {id} nedostaje ili je onemogućen (u byd_hvs prema zadanim postavkama onemogućen). Bez njega kartica ne pokazuje koje se ćelije trenutačno balansiraju. Omogućite ga među entitetima byd_hvs, jedan po tornju.","bms.read_off":"Čitanje isključeno (prateća integracija)","bms.next":"Sljedeće čitanje {t} (svakih {h} h)","bms.reading":"Čitanje traje od {t}","bms.next_soon":"uskoro","bms.read_recent":"pokrenuto prije {m} min – ispod 2 h obično nema ništa novo","bms.read_now":"Pročitaj sada","bms.read_started":"Čitanje pokrenuto – novi unosi pojavit će se za nekoliko minuta.","bms.read_failed":"Čitanje nije moguće","rpg.power":"Snaga (− = punjenje)","rpg.tip":"Dodirnite ili povucite za odabir vremena","rpg.aria":"Dnevni tijek snage, stanja napunjenosti i balansiranja","info.retro":"Dodaj modul …","rf.title":"Dodavanje ili zamjena modula","rf.rule":"BYD: novi modul ugradite samo kad je baterija između 25 i 35 %. Svi moduli jednog tornja smiju se razlikovati najviše 5 %; novi moduli dolaze s oko 30 %. Inače prijeti privremeni gubitak kapaciteta i skokovi SOC-a. Vrijedi i pri zamjeni modula.","rf.src":"Izvor: BYD Battery-Box Premium HVS/HVM Service Guideline V1.5, odjeljci 2.7 i 3.2.","rf.tower":"Toranj","rf.target":"Ciljni SOC","rf.target_hint":"Vrijednost iz tablice u vašim BYD uputama (napon novog modula → SOC), inače 30 %. Prozor: cilj ± 5 %.","rf.meas":"Novi modul, izmjereno (neobavezno)","rf.meas_hint":"Napon novog modula multimetrom – samo za usporedbu","rf.ready":"Spremno za ugradnju – {tower} je na {soc} % (prozor {lo}–{hi} %)","rf.down":"Još nije spremno: {tower} je na {soc} % – isprazniti na {ziel} %{kwh}","rf.up":"Još nije spremno: {tower} je na {soc} % – napuniti na {ziel} %{kwh}","rf.kwh":" (≈ {kwh} kWh)","rf.nosoc":"SOC nije čitljiv","rf.c_soc":"SOC {tower}","rf.c_soc_val":"{soc} % · cilj {ziel} % ({lo}–{hi} %)","rf.c_state":"Stanje","rf.st_rest":"u mirovanju – naponi usporedivi","rf.st_short":"tek kratko u mirovanju – naponi usporedivi nakon 10 min","rf.st_flow":"{pw} – naponi usporedivi tek nakon 10 min mirovanja","rf.unknown":"nepoznato","rf.c_full":"Zadnje puno punjenje","rf.full_now":"upravo puna","rf.full_today":"danas, {time}","rf.full_ago":{"one":"prije {n} dan ({date})","few":"prije {n} dana ({date})","other":"prije {n} dana ({date})"},"rf.full_none":"ne u zadnjih {n} dana","rf.full_tip":"Prije jednom napuniti na 100 % – tada je SOC iz BMS-a najtočniji.","rf.c_mods":"Moduli međusobno","rf.c_mods_val":"{lo}–{hi} V po ćeliji (raspon {d} mV)","rf.new_row":"novi (izmjereno)","rf.col_u":"Napon","rf.col_avg":"Ø po ćeliji","rf.col_d":"prema Ø tornja","rf.meas_warn":"Izmjereni napon jasno odstupa od postojećih modula – provjerite mjerenje i SOC.","rf.meas_note":"Naponi su samo provjera: između 10 i 95 % napon mirovanja LFP-a vrlo je ravan, a multimetri često imaju toleranciju od 0,5 % ili više. Odlučuje SOC. Naponi su usporedivi samo u mirovanju.","rf.steps_h":"Postupak","rf.s1":"Nekoliko dana prije jednom napuniti na 100 %.","rf.s2":"Dovesti na cilj: s „Dovedi na cilj i drži” (Fronius GEN24), upravljanjem baterijom („Prazni” ili „Puni iz mreže” s ciljnim SOC-om) – ili pričekati da potrošnja kuće isprazni bateriju.","rf.s3":"Kad ovdje piše „Spremno za ugradnju”: ugradnja prema BYD uputama, najbolje od strane instalatera. Zatim prilagoditi broj modula u BYD Be Connect (prema BYD-u nakon svake promjene broja modula).","rf.s4":"Zatim u ovoj kartici provjeriti odgovaraju li ćelije novog modula ostalima te bateriju jednom potpuno napuniti. Tijek prikazuje „Tijek i izvješće”.","rf.ready_out":"U ciljnom prozoru ({lo}–{hi} %), ali izvan 25–35 % – BYD navodi 25–35 %. Ugradite ovako samo ako tu vrijednost navode vaše BYD upute. ({tower}: {soc} %)","rf.ctl_h":"Dovedi na cilj i drži (Fronius GEN24)","rf.ctl_info_down":"Potrošnja kuće prazni bateriju do {ziel} % (≈ {kwh} kWh – ovisno o potrošnji nekoliko sati), zatim je ondje drži rezerva za nestanak struje. Punjenje (FN i mreža) ostaje blokirano do odabranog vremena.","rf.ctl_info_up":"Puni iz mreže do {ziel} % (≈ {kwh} kWh, snaga iz upravljanja baterijom), zatim rezerva drži razinu, a punjenje ostaje blokirano do odabranog vremena.","rf.ctl_info_ok":"Drži bateriju na {ziel} %: prema dolje rezerva, prema gore blokada punjenja – do odabranog vremena.","rf.ctl_until":"Drži do","rf.ctl_start":"Pokreni …","rf.ctl_confirm":"Pokrenuti punjenje i držanje s blokadom punjenja – cilj {ziel} %, do {until}? Blokada punjenja je Modbus postavka: ako Home Assistant zakaže, punjenje ostaje blokirano. Pri nestanku struje izmjenjivač oslobađa samo pražnjenje. Još nije ispitano na stvarnom sustavu – najprije napravite test iz uputa.","rf.ctl_until_bad":"„Drži do” mora biti najmanje 5 minuta u budućnosti.","rf.ctl_yes":"Da, pokreni","rf.ctl_no":"Odustani","rf.ctl_busy_btn":"Pokreće se …","rf.ctl_run":"Radi – cilj {ziel} %, drži do {until}.","rf.ctl_ph_charge":"Upravo puni iz mreže do {ziel} % – zatim se punjenje blokira.","rf.ctl_ph_block":"✓ Punjenje blokirano (FN i mreža), prema dolje drži rezerva.","rf.ctl_ph_leak":"Pozor: baterija se puni unatoč blokadi – blokada na ovom izmjenjivaču očito ne radi.","rf.ctl_ph_wait":"Postavljanje blokade punjenja …","rf.ctl_stop":"Završi","rf.ctl_busy":"Punjenje i držanje već radi bez blokade punjenja (do {until}) – najprije ga završite u upravljanju baterijom.","rf.ctl_stale":"Blokada punjenja iz zadnjeg pokretanja još je aktivna – automatizacija „blokada punjenja” uskoro će je otpustiti.","rf.ctl_admin":"Pokrenuti i završiti mogu samo administratori.","rf.ctl_multi":"Upravlja se prema SOC-u cijele baterije, ne samo odabranog tornja.","rf.ctl_err":"Nije pokrenuto: {e}","rf.ctl_not_set":"Cilj, „drži do” ili blokada punjenja nisu stigli u Home Assistant.","rf.ctl_ph_stuck":"Blokada punjenja ne djeluje već 3 minute – je li automatizacija „blokada punjenja” (fronius_akku_ladesperre) postavljena i uključena? Do tada FN može puniti bateriju.","info.hist":"Tijek i izvješće …","hist.title":"Tijek i izvješće","hist.intro":"Odstupanje svakog modula od medijana njegova tornja pri najnižem SOC-u svakog dana – tu se pokazuju slabi moduli i ćelije. Novi ili zamijenjeni modul trebao bi se nakon ugradnje izjednačiti s ostalima.","hist.kind_min":"najniža ćelija","hist.kind_avg":"Ø modula","hist.days":{"one":"{n} dan","few":"{n} dana","other":"{n} dana"},"hist.all":"sve","hist.no_logger":"Tijek treba dnevni arhiv (prateća integracija „BYD HVS/HVM Logger” od 0.4.0 – ili archiv/akku_archiv.py).","hist.no_data":"U arhivu još nema vrijednosti modula. Nastaju od sljedeće noći (arhivska skripta od verzije 1.1.0); starije dane skripta postupno nadopunjuje.","hist.no_range":"Nema vrijednosti u ovom razdoblju.","hist.y_min":"najniža ćelija modula prema medijanu tornja (mV)","hist.y_avg":"prosjek ćelija modula prema medijanu tornja (mV)","hist.tip":"{date}: {name} {v} mV (SOC {soc} %)","hist.count":{"one":"{n} dan","few":"{n} dana","other":"{n} dana"},"hist.first":"početak","hist.last":"zadnje","hist.change":"promjena","hist.rep_h":"Izvješće o stanju","hist.rep_text":"Za instalatera ili BYD: trenutne vrijednosti, moduli, tijek po modulima, najslabije ćelije, uravnoteženje, kapacitet, trend najslabije ćelije i zapisnik BMS-a u jednoj datoteci. Otvorite u pregledniku i ispišite kao PDF.","hist.rep_dl":"Preuzmi izvješće (HTML)","rep.title":"Izvješće o stanju baterije","rep.created":"Izrađeno {t}","rep.now":"Trenutne vrijednosti","rep.hist":"Moduli pri najnižem SOC-u dana","rep.hist_min":"Najniža ćelija modula prema medijanu tornja (mV)","rep.hist_avg":"Prosjek ćelija modula prema medijanu tornja (mV)","rep.table":"Vrijednosti zadnjih {n} dana – najniža ćelija modula prema medijanu (mV)","rep.day":"Dan","rep.soc":"SOC","rep.trend_val":"{da}: {a} mV, {db}: {b} mV.","rep.bms":"BMS dnevnik događaja","rep.errors":"Pogreške (zadnjih {n} dana)","rep.no_errors":"nema","rep.footer":"Izrađeno s HA BYD HVS/HVM Logger (kartica ćelija {v}). Vrijednosti iz BMS-a putem integracije byd_hvs; vrijednosti modula u trenutku najnižeg SOC-a dana (dnevni arhiv).","rep.xh_hint":"Savjet: prijeđite mišem preko grafikona (na mobitelu dodirnite ili prijeđite prstom) – okvir prikazuje sve vrijednosti tog dana. Pojmovi podcrtani točkicama i brojevi u njihovim recima i stupcima objašnjavaju se na isti način.","rx.type":"Tip baterije prema BMS-u, tornjevi × moduli po tornju i iz toga nazivni kapacitet (nazivna vrijednost tipa × broj modula).","rx.soc":"Stanje napunjenosti (SOC) prema BMS-u.","rx.soh":"Stanje zdravlja (SOH) prema BMS-u: procijenjeni udio nazivnog kapaciteta koji je još upotrebljiv.","rx.uminmax":"Najniži i najviši napon ćelije; ispod toga, o kojoj je ćeliji riječ (npr. M2.7 = modul 2, ćelija 7).","rx.uavdiff":"Prosjek svih napona ćelija / razlika između najviše i najniže ćelije.","rx.temps":"Najniža i najviša temperatura koju BMS mjeri u modulima.","rx.e_in":"Energija u bateriju prema brojilu baterije u postavkama energije Home Assistanta, od navedenog mjeseca.","rx.e_out":"Energija iz baterije prema brojilu baterije u postavkama energije Home Assistanta, od navedenog mjeseca.","rx.e_eta":"Ispražnjeno podijeljeno s napunjenim, iz istih brojila.","rx.bmu_in":"Energija u bateriju prema brojilu BMU-a kroz cijeli vijek baterije. Pri malom opterećenju mjeri premalo.","rx.bmu_out":"Energija iz baterije prema brojilu BMU-a kroz cijeli vijek baterije. Pri malom opterećenju mjeri premalo.","rx.bmu_eta":"Ispražnjeno podijeljeno s napunjenim prema brojilima BMU-a, koja pri malom opterećenju mjere premalo.","rx.bal":"Ćelije koje BMS upravo uravnotežuje: preko otpornika prazni ćelije koje stoje više od ostalih, kako bi sve bile na istoj razini.","rx.fw":"BMU: upravljanje cijelom baterijom. BMS: upravljanje svakim tornjem.","rx.col_u":"Napon modula: zbroj napona njegovih ćelija.","rx.col_minmax":"Najniži i najviši napon ćelije u modulu.","rx.col_avdiff":"Prosjek napona ćelija modula / razlika između najviše i najniže ćelije.","rx.col_t":"Od najniže do najviše temperature u modulu.","rx.h_day":"Sve vrijednosti u retku potječu iz trenutka s najnižim stanjem napunjenosti tog dana.","rx.h_soc":"Najniže stanje napunjenosti dana.","rx.h_mod":"Modul {m}: najniža ćelija modula prema medijanu svih ćelija tornja, u mV. Žuto od {w} mV ispod, crveno od {a} mV.","rx.h_lo":"Najniža ćelija {v} mV ispod medijana tornja, pri najnižem stanju napunjenosti dana ({soc}).","rx.h_hi":"Najniža ćelija {v} mV iznad medijana tornja, pri najnižem stanju napunjenosti dana ({soc}).","rx.h_eq":"Najniža ćelija točno na medijanu tornja, pri najnižem stanju napunjenosti dana ({soc}).","rx.h_ok":"Bez odstupanja: žuto tek od {w} mV ispod medijana.","rx.c_cell":"Ćelija (npr. M2.7 = modul 2, ćelija 7), najslabije prve.","rx.c_first":"Medijan na početku razdoblja (broj dana u zaglavlju stupca): odstupanje ćelije od medijana tornja.","rx.c_last":"Medijan na kraju razdoblja (broj dana u zaglavlju stupca): odstupanje ćelije od medijana tornja.","rx.c_change":"Zadnja vrijednost minus početak. Žuto od pada od 20 mV, crveno od 50 mV: ćelija zaostaje za tornjem.","rx.b_avg":"Koliko je minuta dnevno svaka ćelija modula u prosjeku uravnotežavana, kroz sve dane razdoblja.","rx.b_days":"Udio dana u kojima je BMS u ovom modulu uopće uravnotežavao.","rx.b_cells":"U danima s uravnoteženjem: koliko je ćelija modula u prosjeku sudjelovalo.","rx.k_date":"Dan kada je mjerenje završilo.","rx.k_dir":"Napunjeno od prazne do pune ili uzeto od pune do prazne.","rx.k_kwh":"Izmjerena energija između prazne i pune; energija u suprotnom smjeru već je oduzeta.","rx.k_pct":"Izmjerena energija podijeljena s nazivnim kapacitetom.","rx.k_h":"Koliko je trajalo mjerenje od prazne do pune ili od pune do prazne.","rx.k_soc":"Stanje napunjenosti prema BMS-u kad je prepoznata prazna ili puna. Ako je daleko od 1 % ili 100 %, prikaz je bio pogrešan.","rx.k_other":"Energija u suprotnom smjeru tijekom mjerenja – u kWh već oduzeta.","rx.cap_min":"Za svaki modul najniža ćelija minus medijan svih ćelija tornja. Medijan je srednja vrijednost – jedna slaba ćelija jedva ga pomiče.","rx.cap_avg":"Prosjek svih ćelija modula minus medijan tornja. Ako je cijeli modul niže, vidi se ovdje; jedna slaba ćelija prije kod „{k}”.","rx.cap_bal":"Uravnoteženje: BMS preko otpornika prazni ćelije koje stoje više od ostalih, kako bi sve bile na istoj razini.","rx.cap_cap":"Prazna: najniža ćelija dosegne ≈ 2,85 V, BMS postavlja 1 %. Puna: najviša ćelija dosegne ≈ 3,65 V, BMS postavlja 100 %.","rx.cap_jump":"Za koliko postotnih bodova BMS pomakne svoje stanje napunjenosti kad prepozna praznu (crveno) ili punu (zeleno) – npr. s 13 na 1 %. Što je veći, to je prikaz prije više odstupao.","rx.trend":"Dnevni minimum najslabije ćelije prema medijanu, iz dugoročne statistike Home Assistanta. Isprekidano: prag upozorenja (žuto) i prag alarma (crveno).","rep.tip_warn":"Žuto: {v} mV ili više ispod medijana tornja (prag upozorenja)","rep.tip_bad":"Crveno: {v} mV ili više ispod medijana tornja (prag alarma)","hist.v_mod":"Moduli","hist.v_bal":"Uravnoteženje","hist.v_cap":"Kapacitet","hist.bal_intro":"Pri uravnoteženju BMS prazni pojedine ćelije preko otpornika kako bi sve bile na istoj razini – to su ćelije koje stoje više od ostalih. Za svaki modul prikazano je koliko su minuta dnevno njegove ćelije u prosjeku uravnotežavane (pomični prosjek 7 dana). Modul koji se gotovo ne uravnotežuje dok se ostali puno uravnotežuju stoji niže od ostalih.","hist.cap_intro":"Mjeri se energija koja je između prazne i pune baterije stvarno ušla u bateriju ili izašla iz nje. Prazna: najniža ćelija dosegne ≈ 2,85 V – BMS postavlja stanje napunjenosti na 1 %. Puna: najviša ćelija dosegne ≈ 3,65 V – BMS ga postavlja na 100 %. Što je iskoristivo, dakle odlučuju najniža i najviša ćelija. Za usporedbu nazivni kapacitet i, isprekidano, energija koja je pri pražnjenju izašla po 100 % prikaza SOC (između 30 i 95 %) – ako je prikaz točan, blizu je iskoristivog kapaciteta. Ako BMS griješi, njegovo stanje napunjenosti na krajevima skoči (donji grafikon).","hist.mk_fw":"FW","hist.mk_fw_l":"ažuriranje firmvera","hist.mk_sn":"SN","hist.mk_sn_l":"promijenjen serijski broj (zamijenjen modul?)","hist.mk_err":"!","hist.mk_err_l":"greška prema BMS-u","hist.mk_fail":"neuspjelo","hist.mk_own":"smeđa: vlastita oznaka","hist.mk_ends_u":"crtice dolje: prazna prema BMS-u","hist.mk_ends_o":"crtice gore: puna prema BMS-u","hist.mk_u":"prazna prema BMS-u ({a} → {b} %)","hist.mk_o":"puna prema BMS-u ({a} → {b} %)","hist.bal_y":"Uravnoteženje po ćeliji (minute dnevno, pomični prosjek 7 dana)","hist.bal_tip":"{date}: {name} {v} min po ćeliji (taj dan {d} min)","hist.bal_avg":"Ø minuta po ćeliji i danu","hist.bal_days":"Dani s uravnoteženjem","hist.bal_cells":"Uravnotežene ćelije (Ø)","hist.bal_low":"Modul {m} uravnotežuje se puno rjeđe od ostalih – njegove ćelije stoje niže od ćelija drugih modula.","hist.ix_none":"Još nema vrijednosti – skripta dnevnog arhiva od verzije 1.2.0 izračunava ih za sve dane (do 25 s po pokretanju).","hist.cap_l":"napunjeno prazna → puna","hist.cap_v":"uzeto puna → prazna","hist.cap_scale":"po 100 % prikaza SOC (pražnjenje 30–95 %)","hist.cap_scale_tip":"{date}: {v} kWh po 100 % prikaza SOC (pražnjenje između 30 i 95 %, prosjek 30 dana)","hist.cap_tip":"{date}: {dir} {v} kWh ({p} % nazivnog kapaciteta)","hist.cap_nom":"nazivni kapacitet {v} kWh","hist.cap_last":"Zadnji put {dir}: {v} kWh dana {date} – {p} % nazivnog kapaciteta ({n} kWh).","hist.cap_scale_last":"Pri pražnjenju između 30 i 95 % zadnje je izašlo ≈ {v} kWh po 100 % prikaza SOC.","hist.cap_thru":"Uzeto u razdoblju: {v} kWh ≈ {c} punih ciklusa.","hist.cap_src_wr":"Energija iz brojila baterije u izmjenjivaču ({n} od {m} dana) – prema BMS-u bilo bi {p} % manje.","hist.cap_src_bms":"Energija prema BMS-u (byd_hvs). Pri malom opterećenju BMS može mjeriti premalu struju (izmjereno na HVS 12,8) – točnija su brojila baterije u izmjenjivaču (prateća integracija od 0.5.0).","hist.cap_none":"Još nema mjerenja u razdoblju: baterija mora jednom biti prazna (najniža ćelija ≤ 2,865 V ispod 30 % ili SOC ≤ 2 % – tada BMS postavlja 1 %) i zatim puna (najviša ćelija ≥ 3,64 V ili SOC ≥ 99,5 %) – ili obrnuto – s potpunim danima arhiva između i gotovo bez energije u suprotnom smjeru.","hist.cap_how":"Kako nastaje mjerenje: bateriju jednom potpuno isprazniti – najbolje malom, ravnomjernom strujom (≈ 0,2 C{kw}) dok BMS ne skoči na 1 % – i zatim je bez prekida napuniti do kraja, ili obrnuto. Ako se izmjenjivač zaustavi ranije na svom minimalnom stanju napunjenosti ili na rezervi za nuždu, prazne točke nema – tko ih za to snizi, neka ih poslije vrati.","hist.cap_y":"Energija između prazne i pune (kWh)","hist.jump_y":"Skok stanja napunjenosti na krajevima prema BMS-u (postotni bodovi)","hist.jump_u":"dolje (prazna)","hist.jump_o":"gore (puna)","hist.jump_tip":"{date}: {kind} {a} → {b} % ({v} bodova)","hist.jump_last":"Zadnji put prazna {date}: BMS je još pokazivao {a} % i postavio {b} % ({v} bodova; Ø zadnjih pet {m}).","hist.jump_none":"Nema skokova ni finih kalibracija – dolaze iz zapisnika BMS-a (dio paketa bmslog ili prateća integracija od 0.3.0).","hist.col_date":"Datum","hist.col_dir":"Mjerenje","hist.col_pct":"nazivnog","hist.col_h":"Trajanje","hist.col_soc":"SOC prema BMS-u","hist.col_other":"Suprotni smjer (kWh)","rep.bal":"Uravnoteženje – zadnjih 365 dana","rep.cap":"Kapacitet","rep.marks":"Oznake","hist.cap_soh":"Zdravlje prema BMS-u (SoH): {v} % – to bi bilo ≈ {k} kWh.","hist.v_cell":"Ćelije","hist.cell_intro":"Odstupanje svake ćelije odabranog modula od medijana njezina tornja pri najnižem stanju napunjenosti dana. Zadano samo dani kada je stanje napunjenosti palo do 10 % – samo su oni usporedivi, jer što je stanje napunjenosti niže, to su odstupanja veća. U boji četiri najslabije ćelije; tablica uspoređuje medijan prvih i zadnjih 7 dana.","hist.cell_y":"Ćelija u odnosu na medijan tornja pri najnižem stanju napunjenosti (mV)","hist.cell_cmp":"dani do 10 %","hist.cell_all":"svi dani","hist.cell_rest":"ostale ćelije","hist.cell_tip":"{date}: {name} {v} mV (stanje napunjenosti {soc} %)","hist.cell_first":"početak (medijan 7 dana)","hist.cell_last":"zadnje (medijan 7 dana)","hist.cell_none_cmp":"U razdoblju nema dana kada je stanje napunjenosti palo do 10 % – prikazani su svi dani.","hist.col_cell":"Ćelija","hist.cd_none":"Još nema vrijednosti po ćelijama – skripta dnevnog arhiva od verzije 1.3.0 izračunava ih za sve dane (do 25 s po pokretanju).","rep.cells":"Najslabije ćelije – {name} (dani sa stanjem napunjenosti do 10 %)","hist.zn_tip":{"one":"prisilno dopunjavanje iz mreže","few":"{n} prisilna dopunjavanja iz mreže","other":"{n} prisilnih dopunjavanja iz mreže"},"hist.zn_leg":{"one":"crvena točka: {n} prisilno dopunjavanje u razdoblju (izmjenjivač dopunjava iz mreže ispod rezerve; iz satnih vrijednosti)","few":"crvene točke: {n} prisilna dopunjavanja u razdoblju (izmjenjivač dopunjava iz mreže ispod rezerve; iz satnih vrijednosti)","other":"crvene točke: {n} prisilnih dopunjavanja u razdoblju (izmjenjivač dopunjava iz mreže ispod rezerve; iz satnih vrijednosti)"},"rpg.forced":"prisilno dopunjavanje","rpg.forced_tip":"dopunjavanje do rezerve {a}–{b} · ~{wh} Wh","bms.v.list":"Popis","bms.v.months":"Mjeseci","bms.m.months":{"one":"{n} mjesec","few":"{n} mjeseca","other":"{n} mjeseci"},"bms.m.month":"Mjesec","bms.m.cal":"Fina kalibracija","bms.m.rough":"Gruba kalibracija","bms.m.ju":"Skok dolje (broj · prosj. bodovi)","bms.m.jo":"Skok gore (broj · prosj. bodovi)","bms.m.bal":"Uravnoteženje prosj. min po ćeliji i danu","bms.m.err":"Greške","bms.m.fw":"Firmver (dani)","bms.m.on":"Uključivanja","bms.m.none":"U zapisniku BMS-a još nema događaja.","bms.m.note":"Po mjesecima iz cijelog zapisnika BMS-a: fine kalibracije, skokovi stanja napunjenosti na krajevima, greške, ažuriranja firmvera i uključivanja. Uravnoteženje dolazi iz dnevne arhive (prosjek svih modula), jer zapisnik BMS-a daje događaje uravnoteženja samo za zadnjih {d} dana.","pop.bilanz":"Bilanca","pop.bilanz_t":"Bilanca baterije","pop.steuerung":"Upravljanje","pop.steuerung_t":"Upravljanje baterijom","card.name":"Ćelije baterije (BYD HVS/HVM)","card.desc":"Sve ćelije BYD baterije (1–3 tornja) po modulima, s odstupanjem, balansiranjem i tijekom 24 h","tw.link":"Link {v} V","tw.link_tip":"Napon na linku (izlaz tornja prema izmjenjivaču)","tw.cut":"odspojen","tw.cut_tip":"Link ovog tornja gotovo nema napona, a drugi toranj ima: toranj je odspojen od sabirnice (npr. pun ili ćelija previsoko) i trenutačno se ne puni ni ne prazni.","rpg.tsoc":"Toranj {t}","ed.title":"Naslov","ed.title_h":"prazno = vrsta i veličina baterije","ed.watch":"Praćene ćelije","ed.watch_h":"broj = ćelija u tornju 1, inače M1.15, T2.M1.15 ili T2.47","ed.trend":"Trend najslabije ćelije","ed.entity":"Senzor","ed.days":"Dani","ed.warn_mv":"Žuto od (ispod medijana)","ed.alarm_mv":"Crveno od (ispod medijana)","ed.scale":"Skala","ed.minmax":"Min/maks po ćeliji","ed.balancing_style":"Balansiranje prikaži kao","ed.start_h":"Skala, min/maks i balansiranje su početne vrijednosti – dolje na kartici promjenjive za svaki uređaj","ed.soc_estimate":"Procijeni SOC modula","ed.balance_gain":"Uravnoteženje po modulu (eksperimentalno)","ed.balance_gain_h":"Samo uz senzor „Balancing caught up” prateće integracije od 1.2.0 – zadano je onemogućen i treba ga omogućiti u HA.","ed.replay":"Traka reprodukcije","ed.info":"Podaci o bateriji","ed.more":"Više postavki","ed.language":"Jezik","ed.lang_auto":"kao Home Assistant","ed.totals":"Brojila za „unutra / van”","ed.totals_h":"Postavke energije: cijela dugoročna statistika; BMU: brojila baterije","ed.tot_energy":"Postavke energije","ed.tot_bmu":"BMU baterije","ed.power_positive":"Snaga pozitivna pri","ed.pw_discharge":"pražnjenju (kao byd_hvs)","ed.pw_charge":"punjenju","ed.history_days":"Dani u povijesti HA","ed.history_h":"koliko dugo recorder čuva podatke (zadano 10)","ed.prefix":"Početak ID-ova entiteta","ed.prefix_h":"zadano byd","ed.yaml":"„{key}” se može postaviti samo u uređivaču koda","hist.fine_leg":"fina kalibracija (prikazano − cilj)","hist.fine_tip":"{date}: fina kalibracija – prikazano {a} %, cilj {b} % ({v} bodova)","hist.fine_rest":"usklađivanje je završilo na {a} % (cilj {b} %)","hist.fine_low":"u 24 h ipak prazna: {a} → {b} %","hist.fine_last":"Zadnja fina kalibracija {date}: prikazano {a} % · cilj {b} % ({v} bodova; Ø zadnjih pet {m}).","hist.fine_note":"Fina kalibracija: pri maloj struji BMS ponovno procjenjuje stanje napunjenosti (cilj) i polako mu približava prikaz. Plus znači kao kod „dolje”: pokazivao je više nego što je bilo. Naznaka, ne mjerenje kapaciteta – cilj nije uvijek točan; ponekad unutar jednog dana ipak dođe „prazna”.","hist.jump_y2":"Skok na krajevima i odstupanje pri finoj kalibraciji prema BMS-u (postotni bodovi)","kpi.eta_bad_sub":"provjerite statistiku","kpi.eta_young_sub":"još premalo podataka","kpi.eta_bad_tip":"Više van nego unutra: ispražnjeno {o} kWh, a napunjeno samo {c} kWh (od {d}) – toliko baterija ne može predati, čak ni ako je na početku bila puna. Obično nedostaje dio dugoročne statistike ili je zamijenjeno brojilo. Provjerite u Postavke → Alati → Statistics (starije verzije: Razvojni alati → Statistika).","kpi.eta_young_tip":"Ispražnjeno {o} kWh i napunjeno {c} kWh (od {d}): baterija je na početku statistike bila napunjena. Učinkovitost postaje smislena tek nakon daljnjih punjenja.","kpi.tot_meter":"Stanje brojila senzora: {c} / {o} kWh, {eta} %","kpi.eta_months":"Mjeseci u kojima je više izašlo nego ušlo – više nego što puna baterija može dati: {list}.","kpi.eta_months_ok":"Ondje dugoročna statistika nije točna, pa je učinkovitost nesigurna – bez tih mjeseci procjena {eta}. Provjerite u Postavke → Alati → Statistics (starije verzije: Razvojni alati → Statistika).","ver.pkg":"Paket {v}","ver.stale":"Instaliran je paket {neu}, ali ovaj preglednik još izvodi {alt} iz predmemorije. Nova verzija je sada preuzeta: ponovno učitajte stranicu. Ako „Info baterija” i dalje pokazuje {alt}: Ctrl+F5 (Mac: Cmd+Shift+R, Safari: Option+Cmd+R), inače očistite predmemoriju preglednika; u aplikaciji Companion „Reset frontend cache”.","bms.p.14":"14 dana","hist.cell_first_n":"početak (medijan: {d})","hist.cell_last_n":"zadnje (medijan: {d})","hist.cell_first_none":"početak","hist.cell_short":"Broj dana u razdoblju: {n} – tablica zato uspoređuje početak i kraj (medijan: {d}).","hist.cell_one":"U razdoblju je samo jedan dan – još nema što usporediti.","ml.lbl":"Zaostatak","ml.even":"izjednačen","ml.learn":"uči {n}/{min}","ml.wait":"čeka","ml.old":"prestaro","ml.unk":"nepoznato","ml.tip":"Eksperimentalno – senzor „Module lag” prateće integracije.","ml.tip_val":"Zaostatak za medijanom modula svog tornja: {v} (≈ {p} % kapaciteta ćelije, raspon ±{sp} Ah; + = manje napunjen, − = više).","ml.tip_meas":"Izmjereno {d} pri punjenju na stepenici oko 3,34 V ({a} A), napon ćelije ispravljen za struju × naučeni otpor ćelije.","ml.tip_calc":"Zadnje mjerenje {d} ({mw}), od tada preračunato iz minuta uravnoteženja – zato raspon raste svakim danom.","ml.tip_learn":"Još uči otpor pojedinih ćelija iz skokova struje: {n} od {min}. Zatim mjeri pri sljedećem punjenju kroz oko 60 % s najviše {a} A.","ml.tip_wait":"Otpor ćelija naučen ({n} skokova). Čeka punjenje kroz oko 60 % s najviše {a} A.","ml.tip_old":"Zadnje mjerenje ({d}) starije je od 6 tjedana – nema vrijednosti do sljedećeg mjerenja pri punjenju kroz oko 60 % s najviše {a} A.","ml.tip_unk":"Nakon prekida u podacima duljeg od 2 sata stanje je nepoznato – do sljedećeg mjerenja.","ml.why_strom":"Zadnje punjenje kroz stepenicu imalo je više od {a} A – tamo mjerenje nije provjereno.","ml.why_zellen":"Pri zadnjem punjenju premalo je ćelija čisto prešlo stepenicu.","ml.none":"na čekanju","ml.run":"računa …","ml.err":"greška","ml.nodata":"nema podataka","ml.tip_first":"Još nema pokretanja: prvo počinje oko 3 minute nakon uključivanja senzora ili ponovnog pokretanja Home Assistanta i čita do 10 dana iz snimača.","ml.tip_run":"Upravo računa. Prvo pokretanje čita do 10 dana iz snimača i može potrajati nekoliko minuta.","ml.tip_err":"Posljednje pokretanje ({d}) nije uspjelo: {f}. Sljedeći pokušaj za sat vremena, pojedinosti u zapisniku Home Assistanta.","ml.tip_nomod":"U snimaču nema senzora modula byd_hvs (sensor.byd_tower_…_module_…) – isključeni ili izuzeti iz snimača? Posljednje pokretanje: {d}.","ml.tip_nocell":"Toranj {t} preskočen: barem jedan modul u posljednjem satu nije imao vrijednosti ćelija u snimaču. Sljedeći pokušaj za sat vremena (posljednje pokretanje: {d}).","ml.tip_none":"Posljednje pokretanje {d}: za ovaj modul još nema rezultata. Sljedeće pokretanje za sat vremena.","dk.ml":"Zaostatak (eksp.)","dk.ml_meas":"izmjereno {d}","dk.ml_calc":"preračunato od {d}","ed.module_lag":"Zaostatak po modulu (eksperimentalno)","ed.module_lag_h":"Samo uz senzor „Module lag” prateće integracije od 1.3.0 – zadano je onemogućen; uči tek nakon omogućavanja (svaki sat, iz recordera).","pk.btn":"Paket","pk.title":"Paket","pk.tip":"Sve kartice i integracije paketa s verzijom – za traženje grešaka","pk.dot":"Nešto ne odgovara – pojedinosti u prozoru","pk.wait_all":"Provjera …","pk.wait":"provjera …","pk.sum_ok":"Sve je u redu: nijedna kartica nije stara ni učitana dvaput, integracije su postavljene.","pk.sum_warn":{"one":"{n} stavka ne odgovara – pojedinosti dolje narančasto.","few":"{n} stavke ne odgovaraju – pojedinosti dolje narančasto.","other":"{n} stavki ne odgovara – pojedinosti dolje narančasto."},"pk.sec_cards":"Kartice","pk.sec_ints":"Integracije","pk.sec_env":"Okruženje","pk.h_card":"Kartica · sadržaj","pk.h_browser":"Preglednik","pk.h_server":"Poslužitelj","pk.h_status":"Stanje","pk.h_int":"Integracija · sadržaj","pk.h_ver":"Verzija","pk.need_self":"ova kartica","pk.need_btn":"gumb „{b}“","pk.need_req":"potrebna","pk.need_log":"za BMS zapisnik i povijest","pk.v_unk":"nepoznata","pk.st_ok":"ažurna","pk.st_old":"stara – ponovno učitajte stranicu","pk.st_diff":"drukčija nego na poslužitelju – ponovno učitajte stranicu","pk.st_off":"nije uključena","pk.st_miss":"nedostaje – gumb je treba","pk.st_dup":"učitana više puta ({v}), radi prva – provjerite resurse: paket unesite samo jednom","pk.st_unk":"radi, ne javlja verziju (prije paketa 1.55.0)","pk.st_run":"radi","pk.bp_na":"provjerljivo samo s upravljanjem baterijom","pk.bp_admin":"provjerljivo samo kao administrator","pk.bp_err":"popis nije dostupan","pk.bp_none":"nijedan u Home Assistantu","pk.bp_ok":"{n} u Home Assistantu, svi ažurni","pk.bp_old":"{n} u Home Assistantu, {o} starijih – upravljanje baterijom: „Ažuriraj blueprinte“","pk.ist_ok":"postavljena","pk.ist_none":"nije instalirana","pk.ist_nosetup":"instalirana, nije postavljena","pk.ist_noent":"učitana, ali bez entiteta","pk.ist_upd":"dostupna {v}","pk.i_byd":"daje podatke ćelija","pk.i_log":"BMS zapisnik, dnevna arhiva, interval očitavanja","pk.i_fbm":"2.0: BMS zapisnik, dnevna arhiva i upravljanje","pk.e_ha":"Home Assistant","pk.e_view":"Prikaz","pk.e_load":"Kartice učitane preko","pk.e_loader":"datoteka za učitavanje ({p})","pk.e_both":{"one":"datoteka za učitavanje ({p}) i {n} zaseban resurs","few":"datoteka za učitavanje ({p}) i {n} zasebna resursa","other":"datoteka za učitavanje ({p}) i {n} zasebnih resursa"},"pk.e_single":{"one":"{n} zaseban resurs ({p})","few":"{n} zasebna resursa ({p})","other":"{n} zasebnih resursa ({p})"},"pk.e_bat":"Baterija","pk.e_admin":"administrator","pk.e_user":"nije administrator","pk.e_app":"aplikacija Companion","pk.copy":"Kopiraj za traženje grešaka","pk.copied":"Kopirano ✓","pk.copy_fail":"Kopiranje nije moguće","pk.reload":"Ponovno učitaj stranicu","pk.copy_note":"Bez serijskog broja, adresa, imena i ID-ova entiteta – može ovako na forum.","pk.n.akku-zellen":"Ćelije baterije","pk.n.akku-steuerung":"Upravljanje baterijom","pk.n.akku-bilanz":"Bilanca baterije","pk.n.pv-auswertung-neo":"Analiza FN Neo","pk.n.pv-statistik":"Statistika FN","pk.n.mppt-heatmap":"Toplinska karta MPPT","pk.n.sonnen-vorschau":"Sunčana prognoza","pk.n.reiter":"Jezičci","pk.n.byd-akku-dashboard":"Nadzorna ploča „Baterija BYD“","pk.n.daten-import":"Uvoz podataka","pk.n.blueprints":"Blueprints","pk.d.akku-zellen":"Ćelije po modulima, odstupanje, izjednačavanje, povijest i izvješće","pk.d.akku-steuerung":"Automatika, punjenje iz mreže, pražnjenje, funkcije i postavljanje","pk.d.akku-bilanz":"Što baterija donosi (€), povijest, odgovara li sustavu","pk.d.pv-auswertung-neo":"Novi izgled: tok energije, dani, mjeseci, baterija i jezičci","pk.d.pv-statistik":"Proizvodnja, potrošnja i ušteda: dan, mjesec, godina","pk.d.mppt-heatmap":"Satni prinos po stringu","pk.d.sonnen-vorschau":"Sunčani prinos sljedećih dana, najbolje vrijeme za uređaje","pk.d.reiter":"Više kartica s jezičcima za prebacivanje","pk.d.byd-akku-dashboard":"Baterija, analiza FN i upravljanje u jednom prikazu","pk.d.daten-import":"Preuzimanje starih podataka iz BYD-Loggera i Solar.weba","pk.d.blueprints":"Predlošci za automatizacije upravljanja baterijom","ed.paket":"Gumb „Paket“"},
  "sk":{"title":"Články batérie","title.towers":{"one":"{n} veža","few":"{n} veže","many":"{n} veže","other":"{n} veží"},"no_data":"žiadne údaje","tower":"Veža {t}","src.battery":"batéria","soc.val":"SOC {soc} %","msg.no_cells":"Žiadne údaje článkov – je integrácia byd_hvs nastavená s voľbou „Zlúčiť moduly“ (aggregate_modules)?","msg.expected":" Očakávajú sa senzory ako {id}.","msg.silent":"Žiadne údaje článkov: senzory byd_hvs existujú, ale práve nič nedodávajú. Je batéria dostupná? Po reštarte Home Assistanta to trvá niekoľko minút.","msg.no_byd":"Žiadne údaje článkov: integrácia byd_hvs nie je nastavená. Nainštalujte ju a pridajte ju v Nastavenia → Zariadenia a služby.","msg.no_modules":"Žiadne údaje článkov: byd_hvs je nastavená, ale senzory ako {id} chýbajú alebo sú zakázané. V možnostiach byd_hvs zapnite „Zlúčiť moduly“ (aggregate_modules).","msg.open_byd":"Otvoriť byd_hvs","msg.error":"Chyba pri zostavovaní karty.","kpi.soc":"SOC","kpi.power":"Výkon","kpi.voltage":"Napätie","kpi.spread":"Δ článkov","kpi.min":"najnižší článok","kpi.max":"najvyšší článok","kpi.temp":"Teplota","kpi.soh":"Zdravie (SoH)","kpi.energy":"dnu / von (kWh)","kpi.eta":"Účinnosť","kpi.since":"od {d}","kpi.tot_src":"Merače batérie v nastaveniach energie od {d}","kpi.tot_bmu":"BMU batérie: {c} / {o} kWh, {eta} % – pri malej záťaži meria príliš málo","kpi.total":"celkom","kpi.day_today":"dnes","kpi.day_yesterday":"včera","kpi.day_tip":"Hore: dnu / von dňa {day} (štatistika Home Assistantu). Pod tým: celkom.","kpi.tot_bmu_life":"Celkom: počítadlá BMU za celú dobu životnosti batérie – pri malej záťaži merajú málo.","kpi.tot_bmu_only":"Počítadlá BMU za celú dobu prevádzky batérie – nejde o dennú hodnotu. Denné hodnoty zobrazuje panel Energia, hneď ako je batéria pridaná v nastaveniach energie.","pw.idle":"v pokoji","pw.charge":"nabíja {p}","pw.discharge":"vybíja {p}","watch.label":"Sledované:","watch.cell":"Článok {name}","trend.title_short":"Trend najslabšieho článku (denné minimum)","trend.collecting":"Zbiera údaje od dnešného dňa – o niekoľko dní sa tu zobrazí priebeh.","trend.title":"Trend najslabšieho článku (denné minimum, mV od mediánu)","trend.now":"teraz {v} mV","trend.point":"{date}: {v} mV – ťuknutím prehráte deň","mod.name":"Modul {m}","mod.name_tower":"Veža {t} · Modul {m}","mod.tip":"Ťuknutím zobrazíte detail: {name}","mi.sum":{"one":"Napätie modulu = súčet {n} článku.","few":"Napätie modulu = súčet {n} článkov.","many":"Napätie modulu = súčet {n} článku.","other":"Napätie modulu = súčet {n} článkov."},"mi.soc_src":" SOC {soc} z BMS ({src}) – BYD neposkytuje SOC pre jednotlivé moduly.","mi.est":" Odhadom ≈ {v} %: {why}.","mi.est_none":" Odhad: {why}.","mg.lbl":"Vyrovnávanie","mg.per":"30 d","mg.exp":"exp.","mg.tip":"Experimentálne – senzor „Balancing caught up“ sprievodnej integrácie. Za 30 dní tento modul vďaka vyrovnávaniu dobehol {v30} oproti mediánu svojej veže (7 dní: {v7}, 90 dní: {v90}; započítané dni: {d}, stav k {bis}). Vypočítané z minút vyrovnávania v dennom archíve × {ma} mA, nejde o meranie – nehovorí, kde modul stojí. + = dobehnuté, − = vyrovnávaný viac ako medián.","est.rest_only":"len v pokoji (min. 10 min bez nabíjania/vybíjania)","est.rest_unknown":"pokoj nie je rozpoznateľný","est.flat":"medzi 10 a 95 % je pokojové napätie LFP príliš ploché","est.calc":"{soc} % z BMS {sign} {d} mV ÷ {k} mV/% (pokojové napätie, vypovedá len na okrajoch)","cell.tip":"{name} (článok {n}): {v} V · {dev} mV od mediánu","cell.tip_tower":"{name} (veža {t}, článok {n}): {v} V · {dev} mV od mediánu","cell.bal":" · vyrovnáva sa","tw.bal":"{n} vo vyrovnávaní","tw.no_bal":"bez vyrovnávania","bal.show_as":"Zobraziť vyrovnávanie ako","bal.dots":"Bodky","bal.bars":"Pruhy","bal.count":{"one":"{n} článok sa vyrovnáva","few":"{n} články sa vyrovnávajú","many":"{n} článku sa vyrovnáva","other":"{n} článkov sa vyrovnáva"},"bal.none":"žiadne vyrovnávanie neprebieha","bal.unknown":"Vyrovnávanie neznáme (senzor vypnutý)","bal.unknown_tip":"V byd_hvs je senzor „Tower 1 Balancing Status“ predvolene zakázaný – povoľte ho v Zariadenia a služby","leg.normal":"v norme","leg.lower":"≥ {mv} mV nižšie","leg.median":"— Medián {v} V","age.none":"Aktualizované –","age.s":"Aktualizované pred {n} s","age.min":"Aktualizované pred {n} min","age.replay":"Prehrávanie {t}","guide.warn":"{v} V hranica varovania","guide.brake":"{v} V štart brzdy nabíjania","scale.title":"Mierka stĺpcov článkov","scale.btn":"⇕ Mierka: {label}","scale.auto":"Auto","scale.day":"Deň","scale.day_range":"Deň {lo}–{hi} V","scale.custom":"Vlastná","scale.lo":"Dolná hranica mierky","scale.hi":"Horná hranica mierky","scale.hint_auto":"Od tesne pod najnižším po tesne nad najvyšší článok: ukazuje aj najmenšie rozdiely, ale skáče s hodnotami.","scale.hint_day":"Pevne na najnižší a najvyšší článok prehrávaného dňa – pri prehrávaní nič neskáče.","scale.hint_day_wait":"Platí, hneď ako sa hore prehráva deň; dovtedy ako Auto.","scale.hint_fixed":"Pevná: ukazuje, kde batéria absolútne stojí. Rozdiely pod asi 10 mV potom spoznáte už len podľa farieb.","poll.btn":"⏱ Dopytovanie","poll.btn_cur":"⏱ Dopytovanie každých {s} s","poll.label":"Dopytovať batériu každých","poll.min_tip":"Integrácia BYD povoľuje minimálne {min} s","poll.busy":"mení sa …","poll.cur":"aktuálne každých {s} s","poll.hint":"Kratšie = presnejšie, ale väčšia záťaž riadiacej jednotky batérie. Ak paralelne beží logger, pri krátkych intervaloch sa rušia častejšie; pod {min} s to nejde. Nastavenia byd_hvs zostávajú nezmenené.","dlg.prev":"predchádzajúci modul","dlg.next":"ďalší modul","dlg.close":"Zavrieť","dlg.cells":"Články","dlg.hist24":"História 24 h","dlg.hist_day":"História {day}","dlg.last24":"Posledných 24 h","dlg.pick_time":"Vybrať okamih","dlg.now_btn":"Teraz","dlg.grid":"Prehľad článkov","dlg.grid_hint":"ťuknutie = zvýrazniť v histórii","dlg.temps":"Teploty","dlg.live":"teraz","dlg.at":"Stav o {time}","dlg.at_soc":"Stav o {time} · SOC {soc} %","dlg.no_cells":"Žiadne údaje článkov pre tento modul – senzor {id} práve nič nedodáva.","dlg.median":"Medián {v} V","dlg.median_tower":"Medián veže {v} V","dlg.sel_hint":"Ťuknutím na článok zobrazíte podrobnosti","dlg.sel_ext":" · 24 h: min {min} V ({tmin}), max {max} V ({tmax})","dlg.sensors":{"one":"{n} snímač","few":"{n} snímače","many":"{n} snímača","other":"{n} snímačov"},"dk.avg":"Ø napätie","dk.vs_all":"od mediánu všetkých článkov","dk.vs_tower":"od mediánu veže","dk.delta":"Δ v module","dk.bal":"Vyrovnávanie","dk.bal_n":{"one":"{n} článok","few":"{n} články","many":"{n} článku","other":"{n} článkov"},"dk.bal_none":"žiadne","dk.mod_v":"Napätie modulu","dk.soc":"SOC (BMS)","dk.soc_tip":"z BMS ({src}) – BYD neposkytuje SOC pre jednotlivé moduly","dk.soc_est":"Odhad SOC","dk.mg":"Vyrovnávanie 30 d (exp.)","dk.mg_sub":"7 d {v7} · 90 d {v90}","dcell.tip":"{name}: {v} V · {dev} mV od mediánu","hist.loading":"Načítava sa história …","hist.err":"História nie je k dispozícii","hist.empty":"Zatiaľ nie je uložená žiadna história – HA zbiera hodnoty pri každom dopyte.","line.watch":"sledovaný","line.weakest":"najslabší","line.selected":"vybraný","leg.all":"všetky články","leg.med":"Medián","leg.med_tower":"Medián veže","leg.since":"od {time}","rp.play":"Prehrať deň","rp.pause":"Pozastaviť","rp.prev":"Predchádzajúci deň","rp.next":"Nasledujúci deň","rp.live":"Naživo","rp.slider":"Okamih dňa","rp.hint":"Vyberte deň a prehrajte ho – články, ukazovatele a detailné zobrazenie potom ukazujú zvolený okamih.","rp.today":"Dnes","rp.yesterday":"Včera","rp.today_tip":"dnes doteraz","rp.chip_tip":"Rozpätie do {sp} mV · najnižší článok {lo} V","rp.cal":"Kalendár: všetky dni v archíve","rp.loading":"načítavam {day} …","rp.no_data":"Pre {day} nie sú k dispozícii žiadne hodnoty článkov.","rp.err_load":"Deň sa nedá načítať","cal.prev":"Predchádzajúci mesiac","cal.next":"Nasledujúci mesiac","cal.tip":"Rozpätie do {sp} mV · najnižší článok {lo} V · stav nabitia {a}–{b} %","cal.ok":"Rozpätie < 200 mV","cal.ha":"len história HA","mm.title":"Min./max. na článok","mm.off":"Vypnuté","mm.today":"Dnes","mm.24h":"24 h","mm.reset":"Od vynulovania","mm.reset_btn":"Vynulovať teraz","mm.hint":"Červenou po najnižšiu hodnotu, žltou po aktuálnu hodnotu, zelenou po najvyššiu hodnotu v období.","mm.lo":"Minimum","mm.cur":"teraz","mm.hi":"Maximum","mm.p_today":"Min./max. od polnoci","mm.p_24h":"Min./max. za posledných 24 h","mm.p_reset":"Min./max. od {when}","mm.p_replay":"Min./max. prehrávaného dňa","mm.loading":"Načítava sa min./max.…","cell.mm":" · minimum {lo} V · maximum {hi} V","bms.btn":"Log BMS","bms.title":"Denník udalostí BMS","bms.loading":"načítava sa …","bms.missing":"Zoznam udalostí zatiaľ nie je ({url}). Vznikne, keď doplnková integrácia prvýkrát prečíta BMS log.","bms.count":"{n} udalostí · stav {t}","bms.cal_last":"Posledná jemná kalibrácia SOC: {t} ({soc}) · {n} za 30 dní","bms.fault_last":"Posledná chyba: {t}","bms.no_fault":"V denníku nie je žiadna chyba","bms.clock_ahead":"Hodiny batérie idú o {d} dopredu","bms.clock_behind":"Hodiny batérie meškajú o {d}","bms.run":"Posledné čítanie: {t}","bms.f.all":"Všetko","bms.f.cal":"Kalibrácia","bms.f.chg":"Nabíjanie/vybíjanie","bms.f.bal":"Vyrovnávanie","bms.f.err":"Chyby","bms.f.sys":"Systém","bms.p.7":"7 dní","bms.p.30":"30 dní","bms.p.90":"90 dní","bms.p.all":"Všetko","bms.p_note":"Pred poslednými {d} dňami obsahuje zoznam len jemné kalibrácie, chyby, zapnutia/vypnutia a firmvér.","bms.more":"Zobraziť ďalších {n}","bms.none":"V tomto výbere nie sú žiadne udalosti.","bms.raw":"Surové dáta","bms.offset":"čas opravený o {d} (hodiny batérie)","bms.note":"Časy v miestnom čase. Záznamy posledných dní sú opravené o odchýlku hodín batérie, staršie sú v čase hodín batérie. Ťuknutím na záznam zobrazíte surové dáta. Jemná kalibrácia: stav nabitia neskáče. „zobrazené“ je stav nabitia podľa BMS (celé číslo), „cieľ“ hodnota podľa napätia článkov. BMS potom zobrazenie postupne dorovná. „zvyšok“ na konci kalibrácie zostal otvorený.","bms.soc":"SOC {v} %","bms.soc_cal":"zobrazené {a} % · cieľ {b} %","bms.soc_cal_rest":"zobrazené {a} % · cieľ {b} % (zvyšok)","bms.soc_jump":"SOC {a} → {b} %","bms.clock_set":"hodiny nastavené na {t}","bms.warn":"Varovanie {n}: {w}","bms.fault":"Chybové slovo {v}","bms.nr_u":"najvyšší článok č. {a} · najnižší č. {b}","bms.nr_t":"najteplejší snímač č. {a} · najchladnejší č. {b}","bms.nr_mod":"{n} (modul {m})","poll.off":"Vyp.","poll.cur_off":"vypnuté – platí interval byd_hvs","poll.no_logger":"Interval dopytovania nastavuje doplnková integrácia „BYD HVS/HVM Logger“. Bez nej platí interval z možností byd_hvs.","poll.open_opts":"Otvoriť možnosti byd_hvs","info.btn":"Info batéria","info.title":"Info batéria","info.total":"Spolu","info.bms":"BMS {t}","info.serial":"Sériové číslo","info.type":"Typ","info.type_val":"{type} · {t} × {m} modulov · {kwh} kWh","info.soc":"SOC","info.soh":"SOH","info.u_int":"Napätie (vnútorné)","info.u_link":"Napätie (link)","info.current":"Prúd","info.power":"Nabíjací/vybíjací výkon","info.uminmax":"Umin / Umax","info.uavdiff":"Upriem / Urozdiel","info.temps":"Tmin / Tmax","info.t_bat":"Teplota batérie","info.charged":"spolu nabité","info.discharged":"spolu vybité","info.eta":"Účinnosť","info.src_since":"nastavenia energie, od {d}","info.src_energy":"nastavenia energie","info.bmu_charged":"spolu nabité (BMU)","info.bmu_discharged":"spolu vybité (BMU)","info.bmu_eta":"Účinnosť (BMU)","info.bal":"Články vo vyrovnávaní","info.fw":"Firmvér BMU / BMS","info.pt":"Tabuľka parametrov (PT)","info.state":"Stav","info.inverter":"Menič","info.modules":"Moduly","info.mod":"Modul","info.col_u":"U","info.col_minmax":"Umin / Umax (V)","info.col_avdiff":"Upriem / Urozdiel","info.col_t":"T","info.col_bal":"Vyr.","info.col_soc":"SOC","info.copy":"Kopírovať ako text","info.copied":"skopírované ✓","info.soc_tip":"SOC modulu je len odhad – v pokoji a pod 10 % alebo nad 95 %; medzi tým je napätie LFP príliš ploché.","info.no_logger":"Sprievodná integrácia „BYD HVS/HVM Logger“ sa nenašla: bez nej chýba tlačidlo Log BMS a priebeh. Nainštalujte ju a pridajte ju v Nastavenia → Zariadenia a služby. Ak sa tam neponúka, reštartujte raz Home Assistant.","info.no_logger_link":"Návod","info.no_bal":"Senzor {id} chýba alebo je zakázaný (v byd_hvs predvolene zakázaný). Bez neho karta neukáže, ktoré články sa práve vyrovnávajú. Povoľte ho medzi entitami byd_hvs, jeden na vežu.","bms.read_off":"Čítanie vypnuté (doplnková integrácia)","bms.next":"Ďalšie čítanie {t} (každé {h} h)","bms.reading":"Čítanie prebieha od {t}","bms.next_soon":"čoskoro","bms.read_recent":"spustené pred {m} min – pod 2 h zvyčajne nič nové nepribudne","bms.read_now":"Čítať teraz","bms.read_started":"Čítanie spustené – nové záznamy sa objavia o pár minút.","bms.read_failed":"Čítanie nie je možné","rpg.power":"Výkon (− = nabíjanie)","rpg.tip":"Ťuknutím alebo potiahnutím zvoľte čas","rpg.aria":"Denný priebeh výkonu, stavu nabitia a vyrovnávania","info.retro":"Pridať modul …","rf.title":"Pridanie alebo výmena modulu","rf.rule":"BYD: nový modul vkladajte len vtedy, keď je batéria medzi 25 a 35 %. Všetky moduly jednej veže sa smú líšiť najviac o 5 %; nové moduly prichádzajú s asi 30 %. Inak hrozí dočasná strata kapacity a skoky SOC. Platí aj pri výmene modulu.","rf.src":"Zdroj: BYD Battery-Box Premium HVS/HVM Service Guideline V1.5, oddiely 2.7 a 3.2.","rf.tower":"Veža","rf.target":"Cieľový SOC","rf.target_hint":"Hodnota z tabuľky vo vašom návode BYD (napätie nového modulu → SOC), inak 30 %. Okno: cieľ ± 5 %.","rf.meas":"Nový modul, namerané (voliteľné)","rf.meas_hint":"Napätie nového modulu z multimetra – len na porovnanie","rf.ready":"Pripravené na montáž – {tower} je na {soc} % (okno {lo}–{hi} %)","rf.down":"Ešte nepripravené: {tower} je na {soc} % – vybiť na {ziel} %{kwh}","rf.up":"Ešte nepripravené: {tower} je na {soc} % – nabiť na {ziel} %{kwh}","rf.kwh":" (≈ {kwh} kWh)","rf.nosoc":"SOC sa nedá prečítať","rf.c_soc":"SOC {tower}","rf.c_soc_val":"{soc} % · cieľ {ziel} % ({lo}–{hi} %)","rf.c_state":"Stav","rf.st_rest":"v pokoji – napätia porovnateľné","rf.st_short":"v pokoji len krátko – napätia porovnateľné po 10 min","rf.st_flow":"{pw} – napätia porovnateľné až po 10 min pokoja","rf.unknown":"neznáme","rf.c_full":"Naposledy plne nabité","rf.full_now":"práve plná","rf.full_today":"dnes, {time}","rf.full_ago":{"one":"pred {n} dňom ({date})","few":"pred {n} dňami ({date})","many":"pred {n} dňami ({date})","other":"pred {n} dňami ({date})"},"rf.full_none":"nie v posledných {n} dňoch","rf.full_tip":"Predtým raz nabiť na 100 % – vtedy je SOC z BMS najpresnejší.","rf.c_mods":"Moduly medzi sebou","rf.c_mods_val":"{lo}–{hi} V na článok (rozptyl {d} mV)","rf.new_row":"nový (namerané)","rf.col_u":"Napätie","rf.col_avg":"Ø na článok","rf.col_d":"voči Ø veže","rf.meas_warn":"Namerané napätie sa výrazne líši od existujúcich modulov – skontrolujte meranie a SOC.","rf.meas_note":"Napätia slúžia len ako kontrola: medzi 10 a 95 % je pokojové napätie LFP veľmi ploché a multimetre mávajú toleranciu 0,5 % aj viac. Rozhoduje SOC. Napätia sú porovnateľné len v pokoji.","rf.steps_h":"Postup","rf.s1":"Pár dní vopred raz nabiť na 100 %.","rf.s2":"Dostať na cieľ: pomocou „Dostať na cieľ a držať“ (Fronius GEN24), riadením batérie („Vybíjať“ alebo „Nabíjať zo siete“ s cieľovým SOC) – alebo počkať, kým spotreba domu batériu vybije.","rf.s3":"Keď je tu „Pripravené na montáž“: montáž podľa návodu BYD, najlepšie inštalatérom. Potom upraviť počet modulov v BYD Be Connect (podľa BYD po každej zmene počtu modulov).","rf.s4":"Potom v tejto karte skontrolovať, či články nového modulu zodpovedajú ostatným, a batériu raz plne nabiť. Priebeh ukazuje „Priebeh a správa“.","rf.ready_out":"V cieľovom okne ({lo}–{hi} %), ale mimo 25–35 % – BYD uvádza 25–35 %. Montujte tak len, ak túto hodnotu uvádza váš návod BYD. ({tower}: {soc} %)","rf.ctl_h":"Dostať na cieľ a držať (Fronius GEN24)","rf.ctl_info_down":"Spotreba domu vybije batériu na {ziel} % (≈ {kwh} kWh – podľa spotreby niekoľko hodín), potom ju tam drží záložná rezerva. Nabíjanie (FV aj sieť) zostane zablokované do zvoleného času.","rf.ctl_info_up":"Nabije zo siete na {ziel} % (≈ {kwh} kWh, výkon z riadenia batérie), potom záložná rezerva drží stav a nabíjanie zostane zablokované do zvoleného času.","rf.ctl_info_ok":"Drží batériu na {ziel} %: nadol záložná rezerva, nahor blokovanie nabíjania – do zvoleného času.","rf.ctl_until":"Držať do","rf.ctl_start":"Spustiť …","rf.ctl_confirm":"Spustiť nabitie a držanie s blokovaním nabíjania – cieľ {ziel} %, do {until}? Blokovanie nabíjania je nastavenie cez Modbus: ak Home Assistant vypadne, nabíjanie zostane zablokované. Pri výpadku prúdu striedač uvoľní len vybíjanie. Na skutočnej inštalácii zatiaľ nevyskúšané – najprv urobte test z návodu.","rf.ctl_until_bad":"„Držať do“ musí byť aspoň 5 minút v budúcnosti.","rf.ctl_yes":"Áno, spustiť","rf.ctl_no":"Zrušiť","rf.ctl_busy_btn":"Spúšťa sa …","rf.ctl_run":"Beží – cieľ {ziel} %, drží do {until}.","rf.ctl_ph_charge":"Práve nabíja zo siete na {ziel} % – potom sa nabíjanie zablokuje.","rf.ctl_ph_block":"✓ Nabíjanie zablokované (FV aj sieť), nadol drží záložná rezerva.","rf.ctl_ph_leak":"Pozor: batéria sa nabíja napriek blokovaniu – blokovanie na tomto striedači zrejme nefunguje.","rf.ctl_ph_wait":"Nastavuje sa blokovanie nabíjania …","rf.ctl_stop":"Ukončiť","rf.ctl_busy":"Nabitie a držanie už beží bez blokovania nabíjania (do {until}) – najprv ho ukončite v riadení batérie.","rf.ctl_stale":"Blokovanie nabíjania z posledného behu je stále aktívne – automatizácia „blokovanie nabíjania“ ho hneď uvoľní.","rf.ctl_admin":"Spustiť a ukončiť môžu len administrátori.","rf.ctl_multi":"Riadi sa podľa SOC celej batérie, nie len zvolenej veže.","rf.ctl_err":"Nespustené: {e}","rf.ctl_not_set":"Cieľ, „držať do“ alebo blokovanie nabíjania sa do Home Assistant nedostali.","rf.ctl_ph_stuck":"Blokovanie nabíjania nezaberá už 3 minúty – je automatizácia „blokovanie nabíjania“ (fronius_akku_ladesperre) nastavená a zapnutá? Dovtedy môže FV batériu nabíjať.","info.hist":"Priebeh a správa …","hist.title":"Priebeh a správa","hist.intro":"Odchýlka každého modulu od mediánu jeho veže pri najnižšom SOC každého dňa – tam sa ukazujú slabé moduly a články. Nový alebo vymenený modul by sa mal po montáži vyrovnať ostatným.","hist.kind_min":"najnižší článok","hist.kind_avg":"Ø modulu","hist.days":{"one":"{n} deň","few":"{n} dni","many":"{n} dňa","other":"{n} dní"},"hist.all":"všetko","hist.no_logger":"Priebeh potrebuje denný archív (sprievodná integrácia „BYD HVS/HVM Logger“ od 0.4.0 – alebo archiv/akku_archiv.py).","hist.no_data":"V archíve zatiaľ nie sú hodnoty modulov. Vznikajú od nasledujúcej noci (archivačný skript od verzie 1.1.0); staršie dni skript postupne dopočíta.","hist.no_range":"V tomto období nie sú žiadne hodnoty.","hist.y_min":"najnižší článok modulu voči mediánu veže (mV)","hist.y_avg":"priemer článkov modulu voči mediánu veže (mV)","hist.tip":"{date}: {name} {v} mV (SOC {soc} %)","hist.count":{"one":"{n} deň","few":"{n} dni","many":"{n} dňa","other":"{n} dní"},"hist.first":"začiatok","hist.last":"naposledy","hist.change":"zmena","hist.rep_h":"Správa o stave","hist.rep_text":"Pre inštalatéra alebo BYD: aktuálne hodnoty, moduly, priebeh po moduloch, najslabšie články, vyrovnávanie, kapacita, trend najslabšieho článku a log BMS v jednom súbore. Otvorte v prehliadači a vytlačte ako PDF.","hist.rep_dl":"Stiahnuť správu (HTML)","rep.title":"Správa o stave batérie","rep.created":"Vytvorené {t}","rep.now":"Aktuálne hodnoty","rep.hist":"Moduly pri najnižšom SOC dňa","rep.hist_min":"Najnižší článok modulu voči mediánu veže (mV)","rep.hist_avg":"Priemer článkov modulu voči mediánu veže (mV)","rep.table":"Hodnoty posledných {n} dní – najnižší článok modulu voči mediánu (mV)","rep.day":"Deň","rep.soc":"SOC","rep.trend_val":"Dňa {da}: {a} mV, dňa {db}: {b} mV.","rep.bms":"Log udalostí BMS","rep.errors":"Chyby (posledných {n} dní)","rep.no_errors":"žiadne","rep.footer":"Vytvorené pomocou HA BYD HVS/HVM Logger (karta článkov {v}). Hodnoty z BMS cez integráciu byd_hvs; hodnoty modulov v okamihu najnižšieho SOC dňa (denný archív).","rep.xh_hint":"Tip: prejdite myšou nad graf (na telefóne ťuknite alebo prejdite prstom) – okienko ukáže všetky hodnoty toho dňa. Pojmy podčiarknuté bodkami a čísla v ich riadkoch a stĺpcoch sa vysvetlia rovnako.","rx.type":"Typ batérie podľa BMS, veže × moduly na vežu a z toho menovitá kapacita (menovitá hodnota typu × počet modulov).","rx.soc":"Stav nabitia (SOC) podľa BMS.","rx.soh":"Stav zdravia (SOH) podľa BMS: odhadovaný podiel menovitej kapacity, ktorý je ešte využiteľný.","rx.uminmax":"Najnižšie a najvyššie napätie článku; pod tým, o ktorý článok ide (napr. M2.7 = modul 2, článok 7).","rx.uavdiff":"Priemer všetkých napätí článkov / rozdiel medzi najvyšším a najnižším článkom.","rx.temps":"Najnižšia a najvyššia teplota, ktorú BMS meria v moduloch.","rx.e_in":"Energia do batérie podľa počítadla batérie v nastaveniach energie Home Assistanta, od uvedeného mesiaca.","rx.e_out":"Energia z batérie podľa počítadla batérie v nastaveniach energie Home Assistanta, od uvedeného mesiaca.","rx.e_eta":"Vybité delené nabitým, z tých istých počítadiel.","rx.bmu_in":"Energia do batérie podľa počítadla BMU za celú dobu životnosti batérie. Pri malej záťaži meria málo.","rx.bmu_out":"Energia z batérie podľa počítadla BMU za celú dobu životnosti batérie. Pri malej záťaži meria málo.","rx.bmu_eta":"Vybité delené nabitým podľa počítadiel BMU, ktoré pri malej záťaži merajú málo.","rx.bal":"Články, ktoré BMS práve vyrovnáva: cez odpory vybíja články, ktoré sú vyššie ako ostatné, aby boli všetky na rovnakej úrovni.","rx.fw":"BMU: riadenie celej batérie. BMS: riadenie každej veže.","rx.col_u":"Napätie modulu: súčet napätí jeho článkov.","rx.col_minmax":"Najnižšie a najvyššie napätie článku v module.","rx.col_avdiff":"Priemer napätí článkov modulu / rozdiel medzi najvyšším a najnižším článkom.","rx.col_t":"Od najnižšej po najvyššiu teplotu v module.","rx.h_day":"Všetky hodnoty v riadku sú z okamihu s najnižším stavom nabitia toho dňa.","rx.h_soc":"Najnižší stav nabitia dňa.","rx.h_mod":"Modul {m}: najnižší článok modulu voči mediánu všetkých článkov veže, v mV. Žltá od {w} mV pod mediánom, červená od {a} mV.","rx.h_lo":"Najnižší článok {v} mV pod mediánom veže, pri najnižšom stave nabitia dňa ({soc}).","rx.h_hi":"Najnižší článok {v} mV nad mediánom veže, pri najnižšom stave nabitia dňa ({soc}).","rx.h_eq":"Najnižší článok presne na mediáne veže, pri najnižšom stave nabitia dňa ({soc}).","rx.h_ok":"Bez nálezu: žltá až od {w} mV pod mediánom.","rx.c_cell":"Článok (napr. M2.7 = modul 2, článok 7), najslabšie najprv.","rx.c_first":"Medián na začiatku obdobia (počet dní v hlavičke stĺpca): odchýlka článku od mediánu veže.","rx.c_last":"Medián na konci obdobia (počet dní v hlavičke stĺpca): odchýlka článku od mediánu veže.","rx.c_change":"Posledná hodnota mínus začiatok. Žltá od poklesu o 20 mV, červená od 50 mV: článok zaostáva za vežou.","rx.b_avg":"Koľko minút denne bol každý článok modulu v priemere vyrovnávaný, za všetky dni obdobia.","rx.b_days":"Podiel dní, keď BMS v tomto module vôbec vyrovnával.","rx.b_cells":"V dňoch s vyrovnávaním: koľko článkov modulu sa ho v priemere zúčastnilo.","rx.k_date":"Deň, keď meranie skončilo.","rx.k_dir":"Nabité z prázdnej na plnú alebo odobraté z plnej na prázdnu.","rx.k_kwh":"Nameraná energia medzi prázdnou a plnou; energia v opačnom smere je už odpočítaná.","rx.k_pct":"Nameraná energia delená menovitou kapacitou.","rx.k_h":"Ako dlho trvalo meranie z prázdnej na plnú alebo z plnej na prázdnu.","rx.k_soc":"Stav nabitia podľa BMS v okamihu, keď bola rozpoznaná prázdna alebo plná. Ak je ďaleko od 1 % alebo 100 %, ukazovateľ bol mimo.","rx.k_other":"Energia v opačnom smere počas merania – v kWh už odpočítaná.","rx.cap_min":"Pre každý modul najnižší článok mínus medián všetkých článkov veže. Medián je stredná hodnota – jediný slabý článok ho takmer nepohne.","rx.cap_avg":"Priemer všetkých článkov modulu mínus medián veže. Ak je nižšie celý modul, ukáže sa to tu; jediný slabý článok skôr pri „{k}“.","rx.cap_bal":"Vyrovnávanie: BMS cez odpory vybíja články, ktoré sú vyššie ako ostatné, aby boli všetky na rovnakej úrovni.","rx.cap_cap":"Prázdna: najnižší článok dosiahne ≈ 2,85 V, BMS nastaví 1 %. Plná: najvyšší článok dosiahne ≈ 3,65 V, BMS nastaví 100 %.","rx.cap_jump":"O koľko percentuálnych bodov BMS posunie svoj stav nabitia, keď rozpozná prázdnu (červená) alebo plnú (zelená) – napr. z 13 na 1 %. Čím väčší, tým viac bol ukazovateľ predtým mimo.","rx.trend":"Denné minimum najslabšieho článku voči mediánu, z dlhodobých štatistík Home Assistanta. Prerušovane: prah varovania (žltá) a prah alarmu (červená).","rep.tip_warn":"Žltá: {v} mV alebo viac pod mediánom veže (prah varovania)","rep.tip_bad":"Červená: {v} mV alebo viac pod mediánom veže (prah alarmu)","hist.v_mod":"Moduly","hist.v_bal":"Vyrovnávanie","hist.v_cap":"Kapacita","hist.bal_intro":"Pri vyrovnávaní BMS vybíja jednotlivé články cez odpory, aby boli všetky na rovnakej úrovni – sú to články, ktoré sú vyššie ako ostatné. Pri každom module je vidieť, koľko minút denne boli jeho články v priemere vyrovnávané (kĺzavý priemer za 7 dní). Modul, ktorý sa takmer nevyrovnáva, zatiaľ čo ostatné veľa, je nižšie ako ostatné.","hist.cap_intro":"Meria sa energia, ktorá medzi prázdnou a plnou batériou skutočne vošla do batérie alebo z nej vyšla. Prázdna: najnižší článok dosiahne ≈ 2,85 V – BMS nastaví stav nabitia na 1 %. Plná: najvyšší článok dosiahne ≈ 3,65 V – BMS ho nastaví na 100 %. O využiteľnej kapacite teda rozhoduje najnižší a najvyšší článok. Na porovnanie menovitá kapacita a prerušovane energia, ktorá pri vybíjaní vyšla na 100 % ukazovateľa SOC (medzi 30 a 95 %) – ak ukazovateľ sedí, je blízko využiteľnej kapacity. Ak sa BMS mýli, jeho stav nabitia na koncoch skočí (spodný graf).","hist.mk_fw":"FW","hist.mk_fw_l":"aktualizácia firmvéru","hist.mk_sn":"SN","hist.mk_sn_l":"zmena sériového čísla (vymenený modul?)","hist.mk_err":"!","hist.mk_err_l":"porucha podľa BMS","hist.mk_fail":"neúspešná","hist.mk_own":"hnedá: vlastná značka","hist.mk_ends_u":"čiarky dole: prázdna podľa BMS","hist.mk_ends_o":"čiarky hore: plná podľa BMS","hist.mk_u":"prázdna podľa BMS ({a} → {b} %)","hist.mk_o":"plná podľa BMS ({a} → {b} %)","hist.bal_y":"Vyrovnávanie na článok (minúty denne, kĺzavý priemer za 7 dní)","hist.bal_tip":"{date}: {name} {v} min na článok (v ten deň {d} min)","hist.bal_avg":"Ø minút na článok a deň","hist.bal_days":"Dni s vyrovnávaním","hist.bal_cells":"Vyrovnávané články (Ø)","hist.bal_low":"Modul {m} sa vyrovnáva oveľa menej často ako ostatné – jeho články sú nižšie ako články ostatných modulov.","hist.ix_none":"Zatiaľ žiadne hodnoty – skript denného archívu od verzie 1.2.0 ich dopočíta pre všetky dni (až 25 s na beh).","hist.cap_l":"nabité prázdna → plná","hist.cap_v":"odobraté plná → prázdna","hist.cap_scale":"na 100 % ukazovateľa SOC (vybíjanie 30–95 %)","hist.cap_scale_tip":"{date}: {v} kWh na 100 % ukazovateľa SOC (vybíjanie medzi 30 a 95 %, priemer za 30 dní)","hist.cap_tip":"{date}: {dir} {v} kWh ({p} % menovitej kapacity)","hist.cap_nom":"menovitá kapacita {v} kWh","hist.cap_last":"Naposledy {dir}: {v} kWh dňa {date} – {p} % menovitej kapacity ({n} kWh).","hist.cap_scale_last":"Pri vybíjaní medzi 30 a 95 % vyšlo naposledy ≈ {v} kWh na 100 % ukazovateľa SOC.","hist.cap_thru":"Odobraté v období: {v} kWh ≈ {c} plných cyklov.","hist.cap_src_wr":"Energia z počítadiel batérie v meniči ({n} z {m} dní) – podľa BMS by to bolo o {p} % menej.","hist.cap_src_bms":"Energia podľa BMS (byd_hvs). Pri malom zaťažení môže BMS merať príliš malý prúd (namerané na HVS 12,8) – presnejšie sú počítadlá batérie v meniči (sprievodná integrácia od 0.5.0).","hist.cap_none":"V období zatiaľ žiadne meranie: batéria musí byť raz prázdna (najnižší článok ≤ 2,865 V pod 30 % alebo SOC ≤ 2 % – tam BMS nastaví 1 %) a potom plná (najvyšší článok ≥ 3,64 V alebo SOC ≥ 99,5 %) – alebo naopak – s úplnými dňami archívu medzi tým a takmer žiadnou energiou v opačnom smere.","hist.cap_how":"Ako vznikne meranie: batériu raz úplne vybiť – najlepšie malým, rovnomerným prúdom (≈ 0,2 C{kw}), kým BMS neskočí na 1 % – a potom ju bez prerušenia nabiť do plna, alebo naopak. Ak sa menič zastaví skôr na svojom minimálnom stave nabitia alebo na núdzovej rezerve, prázdny bod nevznikne – kto ich na to zníži, nech ich potom vráti späť.","hist.cap_y":"Energia medzi prázdnou a plnou (kWh)","hist.jump_y":"Skok stavu nabitia na koncoch podľa BMS (percentuálne body)","hist.jump_u":"dole (prázdna)","hist.jump_o":"hore (plná)","hist.jump_tip":"{date}: {kind} {a} → {b} % ({v} bodov)","hist.jump_last":"Naposledy prázdna {date}: BMS ešte ukazoval {a} % a nastavil {b} % ({v} bodov; Ø posledných piatich {m}).","hist.jump_none":"Žiadne skoky ani jemné kalibrácie – pochádzajú z logu BMS (časť balíka bmslog alebo sprievodná integrácia od 0.3.0).","hist.col_date":"Dátum","hist.col_dir":"Meranie","hist.col_pct":"menovitej","hist.col_h":"Trvanie","hist.col_soc":"SOC podľa BMS","hist.col_other":"Opačný smer (kWh)","rep.bal":"Vyrovnávanie – posledných 365 dní","rep.cap":"Kapacita","rep.marks":"Značky","hist.cap_soh":"Zdravie podľa BMS (SoH): {v} % – to by bolo ≈ {k} kWh.","hist.v_cell":"Články","hist.cell_intro":"Odchýlka každého článku vybraného modulu od mediánu jeho veže pri najnižšom stave nabitia dňa. Štandardne len dni, keď stav nabitia klesol až na 10 % – len tie sú porovnateľné, pretože čím nižší stav nabitia, tým väčšie odchýlky. Farebne štyri najslabšie články; tabuľka porovnáva medián prvých a posledných 7 dní.","hist.cell_y":"Článok voči mediánu veže pri najnižšom stave nabitia (mV)","hist.cell_cmp":"dni do 10 %","hist.cell_all":"všetky dni","hist.cell_rest":"ostatné články","hist.cell_tip":"{date}: {name} {v} mV (stav nabitia {soc} %)","hist.cell_first":"začiatok (medián 7 dní)","hist.cell_last":"naposledy (medián 7 dní)","hist.cell_none_cmp":"V období nie sú dni, keď stav nabitia klesol až na 10 % – zobrazené sú všetky dni.","hist.col_cell":"Článok","hist.cd_none":"Zatiaľ žiadne hodnoty po článkoch – skript denného archívu od verzie 1.3.0 ich dopočíta pre všetky dni (až 25 s na beh).","rep.cells":"Najslabšie články – {name} (dni so stavom nabitia do 10 %)","hist.zn_tip":{"one":"nútené dobitie zo siete","few":"{n} nútené dobitia zo siete","many":"{n} núteného dobitia zo siete","other":"{n} nútených dobití zo siete"},"hist.zn_leg":{"one":"červená bodka: {n} nútené dobitie v období (menič dobíja zo siete pod rezervou; z hodinových hodnôt)","few":"červené bodky: {n} nútené dobitia v období (menič dobíja zo siete pod rezervou; z hodinových hodnôt)","many":"červené bodky: {n} núteného dobitia v období (menič dobíja zo siete pod rezervou; z hodinových hodnôt)","other":"červené bodky: {n} nútených dobití v období (menič dobíja zo siete pod rezervou; z hodinových hodnôt)"},"rpg.forced":"nútené dobitie","rpg.forced_tip":"dobitie na rezervu {a}–{b} · ~{wh} Wh","bms.v.list":"Zoznam","bms.v.months":"Mesiace","bms.m.months":{"one":"{n} mesiac","few":"{n} mesiace","many":"{n} mesiaca","other":"{n} mesiacov"},"bms.m.month":"Mesiac","bms.m.cal":"Jemná kalibrácia","bms.m.rough":"Hrubá kalibrácia","bms.m.ju":"Skok dole (počet · priem. body)","bms.m.jo":"Skok hore (počet · priem. body)","bms.m.bal":"Vyrovnávanie priem. min na článok a deň","bms.m.err":"Chyby","bms.m.fw":"Firmvér (dni)","bms.m.on":"Zapnutia","bms.m.none":"V protokole BMS zatiaľ nie sú udalosti.","bms.m.note":"Po mesiacoch z celého protokolu BMS: jemné kalibrácie, skoky stavu nabitia na koncoch, chyby, aktualizácie firmvéru a zapnutia. Vyrovnávanie pochádza z denného archívu (priemer všetkých modulov), lebo protokol BMS poskytuje udalosti vyrovnávania len za posledných {d} dní.","pop.bilanz":"Bilancia","pop.bilanz_t":"Bilancia batérie","pop.steuerung":"Riadenie","pop.steuerung_t":"Riadenie batérie","card.name":"Články batérie (BYD HVS/HVM)","card.desc":"Všetky články batérie BYD (1–3 veže) po moduloch s odchýlkou, vyrovnávaním a priebehom za 24 h","tw.link":"Link {v} V","tw.link_tip":"Napätie na linku (výstup veže do meniča)","tw.cut":"odpojená","tw.cut_tip":"Link tejto veže nemá takmer žiadne napätie, iná veža áno: veža je odpojená od zbernice (napr. plná alebo článok príliš vysoko) a práve nenabíja ani nevybíja.","rpg.tsoc":"Veža {t}","ed.title":"Nadpis","ed.title_h":"prázdne = typ a veľkosť batérie","ed.watch":"Sledované články","ed.watch_h":"číslo = článok vo veži 1, inak M1.15, T2.M1.15 alebo T2.47","ed.trend":"Trend najslabšieho článku","ed.entity":"Senzor","ed.days":"Dni","ed.warn_mv":"Žltá od (pod mediánom)","ed.alarm_mv":"Červená od (pod mediánom)","ed.scale":"Stupnica","ed.minmax":"Min/max na článok","ed.balancing_style":"Vyrovnávanie zobraziť ako","ed.start_h":"Stupnica, min/max a vyrovnávanie sú východiskové hodnoty – dole na karte prepínateľné pre každé zariadenie","ed.soc_estimate":"Odhadovať SOC modulu","ed.balance_gain":"Vyrovnávanie podľa modulu (experimentálne)","ed.balance_gain_h":"Len so senzorom „Balancing caught up“ sprievodnej integrácie od 1.2.0 – predvolene je vypnutý a treba ho v HA zapnúť.","ed.replay":"Lišta prehrávania","ed.info":"Info o batérii","ed.more":"Ďalšie nastavenia","ed.language":"Jazyk","ed.lang_auto":"ako Home Assistant","ed.totals":"Počítadlá pre „dnu / von“","ed.totals_h":"Nastavenia energie: celá dlhodobá štatistika; BMU: počítadlá batérie","ed.tot_energy":"Nastavenia energie","ed.tot_bmu":"BMU batérie","ed.power_positive":"Výkon kladný pri","ed.pw_discharge":"vybíjaní (ako byd_hvs)","ed.pw_charge":"nabíjaní","ed.history_days":"Dni v histórii HA","ed.history_h":"ako dlho recorder uchováva údaje (predvolene 10)","ed.prefix":"Začiatok ID entít","ed.prefix_h":"predvolene byd","ed.yaml":"„{key}“ sa dá nastaviť len v editore kódu","hist.fine_leg":"jemná kalibrácia (zobrazené − cieľ)","hist.fine_tip":"{date}: jemná kalibrácia – zobrazené {a} %, cieľ {b} % ({v} bodov)","hist.fine_rest":"dorovnanie skončilo na {a} % (cieľ {b} %)","hist.fine_low":"do 24 h predsa prázdna: {a} → {b} %","hist.fine_last":"Naposledy jemná kalibrácia {date}: zobrazené {a} % · cieľ {b} % ({v} bodov; Ø posledných piatich {m}).","hist.fine_note":"Jemná kalibrácia: pri malom prúde BMS znova odhadne stav nabitia (cieľ) a pomaly k nemu posúva zobrazenie. Plus znamená ako pri „dole“: ukazoval viac, než bolo v batérii. Len vodidlo, nie meranie kapacity – cieľ nie vždy sedí; niekedy do jedného dňa predsa príde „prázdna“.","hist.jump_y2":"Skok na koncoch a odchýlka pri jemnej kalibrácii podľa BMS (percentuálne body)","kpi.eta_bad_sub":"skontrolovať štatistiky","kpi.eta_young_sub":"zatiaľ málo údajov","kpi.eta_bad_tip":"Viac von ako dnu: vybité {o} kWh, ale nabité len {c} kWh (od {d}) – toľko batéria dodať nemôže, ani keby bola na začiatku plná. Zvyčajne chýba časť dlhodobých štatistík alebo bol vymenený merač. Skontrolujte v Nastavenia → Nástroje → Štatistiky (staršie verzie: Vývojárske nástroje → Štatistiky).","kpi.eta_young_tip":"Vybité {o} kWh a nabité {c} kWh (od {d}): batéria bola na začiatku štatistík nabitá. Účinnosť bude vypovedať až po ďalších nabíjaniach.","kpi.tot_meter":"Stav meračov senzorov: {c} / {o} kWh, {eta} %","kpi.eta_months":"Mesiace, keď viac vyšlo ako vošlo – viac, než môže dať plná batéria: {list}.","kpi.eta_months_ok":"Dlhodobé štatistiky tam nesedia, účinnosť je preto neistá – bez týchto mesiacov odhadom {eta}. Skontrolujte v Nastavenia → Nástroje → Štatistiky (staršie verzie: Vývojárske nástroje → Štatistiky).","ver.pkg":"Balík {v}","ver.stale":"Je nainštalovaný balík {neu}, ale tento prehliadač stále spúšťa {alt} z vyrovnávacej pamäte. Nová verzia je teraz stiahnutá: načítajte stránku znova. Ak „Info batéria“ potom stále ukazuje {alt}: Ctrl+F5 (Mac: Cmd+Shift+R, Safari: Option+Cmd+R), inak vymažte vyrovnávaciu pamäť prehliadača; v aplikácii Companion „Reset frontend cache“.","bms.p.14":"14 dní","hist.cell_first_n":"začiatok (medián: {d})","hist.cell_last_n":"naposledy (medián: {d})","hist.cell_first_none":"začiatok","hist.cell_short":"Počet dní v období: {n} – tabuľka preto porovnáva začiatok a koniec (medián: {d}).","hist.cell_one":"V období je len jeden deň – zatiaľ nie je čo porovnávať.","ml.lbl":"Zaostávanie","ml.even":"vyrovnaný","ml.learn":"učí sa {n}/{min}","ml.wait":"čaká","ml.old":"príliš staré","ml.unk":"neznáme","ml.tip":"Experimentálne – senzor „Module lag“ sprievodnej integrácie.","ml.tip_val":"Zaostávanie za mediánom modulov svojej veže: {v} (≈ {p} % kapacity článku, rozpätie ±{sp} Ah; + = menej nabitý, − = viac).","ml.tip_meas":"Namerané {d} pri nabíjaní na schode okolo 3,34 V ({a} A), napätie článku opravené o prúd × naučený odpor článku.","ml.tip_calc":"Naposledy namerané {d} ({mw}), odvtedy dopočítané z minút vyrovnávania – preto rozpätie každým dňom rastie.","ml.tip_learn":"Ešte sa učí odpor jednotlivých článkov zo skokov prúdu: {n} z {min}. Potom meria pri ďalšom nabíjaní cez asi 60 % s najviac {a} A.","ml.tip_wait":"Odpor článkov naučený ({n} skokov). Čaká na nabíjanie cez asi 60 % s najviac {a} A.","ml.tip_old":"Posledné meranie ({d}) je staršie ako 6 týždňov – žiadna hodnota až do ďalšieho merania pri nabíjaní cez asi 60 % s najviac {a} A.","ml.tip_unk":"Po výpadku dát dlhšom ako 2 hodiny je stav neznámy – až do ďalšieho merania.","ml.why_strom":"Posledné nabíjanie cez schod malo viac ako {a} A – tam meranie nie je overené.","ml.why_zellen":"Pri poslednom nabíjaní prešlo schod čisto príliš málo článkov.","ml.none":"čaká sa","ml.run":"počíta …","ml.err":"chyba","ml.nodata":"žiadne dáta","ml.tip_first":"Zatiaľ žiadny beh: prvý sa spustí asi 3 minúty po zapnutí senzora alebo reštarte Home Assistantu a načíta až 10 dní zo zapisovača.","ml.tip_run":"Práve počíta. Prvý beh načíta až 10 dní zo zapisovača a môže trvať niekoľko minút.","ml.tip_err":"Posledný beh ({d}) zlyhal: {f}. Ďalší pokus o hodinu, podrobnosti v protokole Home Assistantu.","ml.tip_nomod":"Zapisovač neobsahuje žiadne senzory modulov byd_hvs (sensor.byd_tower_…_module_…) – vypnuté alebo vylúčené zo zapisovača? Posledný beh: {d}.","ml.tip_nocell":"Veža {t} vynechaná: aspoň jeden modul nemal za poslednú hodinu v zapisovači žiadne hodnoty článkov. Ďalší pokus o hodinu (posledný beh: {d}).","ml.tip_none":"Posledný beh {d}: pre tento modul zatiaľ žiadny výsledok. Ďalší beh o hodinu.","dk.ml":"Zaostávanie (exp.)","dk.ml_meas":"namerané {d}","dk.ml_calc":"počítané od {d}","ed.module_lag":"Zaostávanie podľa modulu (experimentálne)","ed.module_lag_h":"Len so senzorom „Module lag“ sprievodnej integrácie od 1.3.0 – predvolene je vypnutý; učiť sa začne až po zapnutí (každú hodinu, z recordera).","pk.btn":"Balík","pk.title":"Balík","pk.tip":"Všetky karty a integrácie balíka s verziou – na hľadanie chýb","pk.dot":"Niečo nesedí – podrobnosti v okne","pk.wait_all":"Prebieha kontrola …","pk.wait":"kontroluje sa …","pk.sum_ok":"Všetko v poriadku: žiadna stará ani dvakrát načítaná karta, integrácie nastavené.","pk.sum_warn":{"one":"1 bod nesedí – podrobnosti nižšie oranžovou.","few":"{n} body nesedia – podrobnosti nižšie oranžovou.","other":"{n} bodov nesedí – podrobnosti nižšie oranžovou."},"pk.sec_cards":"Karty","pk.sec_ints":"Integrácie","pk.sec_env":"Prostredie","pk.h_card":"Karta · obsah","pk.h_browser":"Prehliadač","pk.h_server":"Server","pk.h_status":"Stav","pk.h_int":"Integrácia · obsah","pk.h_ver":"Verzia","pk.need_self":"táto karta","pk.need_btn":"tlačidlo „{b}“","pk.need_req":"potrebná","pk.need_log":"pre BMS log a históriu","pk.v_unk":"neznáma","pk.st_ok":"aktuálna","pk.st_old":"stará – načítajte stránku znova","pk.st_diff":"iná ako na serveri – načítajte stránku znova","pk.st_off":"nie je zahrnutá","pk.st_miss":"chýba – tlačidlo ju potrebuje","pk.st_dup":"načítaná viackrát ({v}), beží prvá – skontrolujte zdroje: balík zadajte len raz","pk.st_unk":"beží, nehlási verziu (pred balíkom 1.55.0)","pk.st_run":"beží","pk.bp_na":"dá sa overiť len s riadením batérie","pk.bp_admin":"dá sa overiť len ako správca","pk.bp_err":"zoznam nedostupný","pk.bp_none":"žiadne v Home Assistant","pk.bp_ok":"{n} v Home Assistant, všetky aktuálne","pk.bp_old":"{n} v Home Assistant, {o} staršie – riadenie batérie: „Aktualizovať blueprinty“","pk.ist_ok":"nastavená","pk.ist_none":"nie je nainštalovaná","pk.ist_nosetup":"nainštalovaná, nenastavená","pk.ist_noent":"načítaná, ale bez entít","pk.ist_upd":"{v} k dispozícii","pk.i_byd":"dodáva údaje článkov","pk.i_log":"BMS log, denný archív, interval dopytovania","pk.i_fbm":"2.0: BMS log, denný archív a riadenie","pk.e_ha":"Home Assistant","pk.e_view":"Zobrazenie","pk.e_load":"Karty načítané cez","pk.e_loader":"zavádzací súbor ({p})","pk.e_both":{"one":"zavádzací súbor ({p}) a 1 samostatný zdroj","few":"zavádzací súbor ({p}) a {n} samostatné zdroje","other":"zavádzací súbor ({p}) a {n} samostatných zdrojov"},"pk.e_single":{"one":"1 samostatný zdroj ({p})","few":"{n} samostatné zdroje ({p})","other":"{n} samostatných zdrojov ({p})"},"pk.e_bat":"Batéria","pk.e_admin":"správca","pk.e_user":"nie je správca","pk.e_app":"aplikácia Companion","pk.copy":"Kopírovať na hľadanie chýb","pk.copied":"Skopírované ✓","pk.copy_fail":"Kopírovanie nie je možné","pk.reload":"Načítať stránku znova","pk.copy_note":"Bez sériového čísla, adries, mien a ID entít – dá sa takto vložiť do fóra.","pk.n.akku-zellen":"Články batérie","pk.n.akku-steuerung":"Riadenie batérie","pk.n.akku-bilanz":"Bilancia batérie","pk.n.pv-auswertung-neo":"Vyhodnotenie FV Neo","pk.n.pv-statistik":"Štatistika FV","pk.n.mppt-heatmap":"Teplotná mapa MPPT","pk.n.sonnen-vorschau":"Solárny výhľad","pk.n.reiter":"Záložky","pk.n.byd-akku-dashboard":"Dashboard „Batéria BYD“","pk.n.daten-import":"Import údajov","pk.n.blueprints":"Blueprints","pk.d.akku-zellen":"Články po moduloch, odchýlka, vyrovnávanie, história a správa","pk.d.akku-steuerung":"Automatika, nabíjanie zo siete, vybíjanie, funkcie a nastavenie","pk.d.akku-bilanz":"Čo batéria prináša (€), história, hodí sa k systému","pk.d.pv-auswertung-neo":"Nový vzhľad: tok energie, dni, mesiace, batéria a záložky","pk.d.pv-statistik":"Výroba, spotreba a úspora: deň, mesiac, rok","pk.d.mppt-heatmap":"Hodinový výnos po stringu","pk.d.sonnen-vorschau":"Solárny výnos na ďalšie dni, najlepší čas pre spotrebiče","pk.d.reiter":"Viac kariet so záložkami na prepínanie","pk.d.byd-akku-dashboard":"Batéria, vyhodnotenie FV a riadenie v jednom zobrazení","pk.d.daten-import":"Prevzatie starých údajov z BYD-Loggera a Solar.web","pk.d.blueprints":"Šablóny pre automatizácie riadenia batérie","ed.paket":"Tlačidlo „Balík“"},
  "nl":{"title":"Batterijcellen","title.towers":{"one":"{n} toren","other":"{n} torens"},"no_data":"geen gegevens","tower":"Toren {t}","src.battery":"batterij","soc.val":"SOC {soc} %","msg.no_cells":"Geen celgegevens – is de integratie byd_hvs ingesteld met “Modules samenvoegen” (aggregate_modules)?","msg.expected":" Verwacht worden sensoren zoals {id}.","msg.silent":"Geen celgegevens: de sensoren van byd_hvs bestaan, maar leveren nu niets. Is de batterij bereikbaar? Na een herstart van Home Assistant duurt het een paar minuten.","msg.no_byd":"Geen celgegevens: de integratie byd_hvs is niet ingesteld. Installeer haar en voeg haar toe onder Instellingen → Apparaten en diensten.","msg.no_modules":"Geen celgegevens: byd_hvs is ingesteld, maar sensoren zoals {id} ontbreken of zijn uitgeschakeld. Schakel “Modules samenvoegen” (aggregate_modules) in bij de opties van byd_hvs.","msg.open_byd":"byd_hvs openen","msg.error":"Fout bij het opbouwen van de kaart.","kpi.soc":"SOC","kpi.power":"Vermogen","kpi.voltage":"Spanning","kpi.spread":"Δ cellen","kpi.min":"laagste cel","kpi.max":"hoogste cel","kpi.temp":"Temperatuur","kpi.soh":"Gezondheid","kpi.energy":"in / uit (kWh)","kpi.eta":"Rendement","kpi.since":"sinds {d}","kpi.tot_src":"Batterijmeters van de energie-instellingen sinds {d}","kpi.tot_bmu":"BMU van de batterij: {c} / {o} kWh, {eta} % – meet bij lage belasting te weinig","kpi.total":"totaal","kpi.day_today":"vandaag","kpi.day_yesterday":"gisteren","kpi.day_tip":"Boven: in / uit op {day} (statistieken van Home Assistant). Eronder: totaal.","kpi.tot_bmu_life":"Totaal: tellers van de BMU over de hele levensduur van de batterij – meten bij lage belasting te weinig.","kpi.tot_bmu_only":"BMU-tellers over de hele levensduur van de batterij – geen dagwaarde. Het Energie-dashboard toont dagwaarden zodra de batterij in de energie-instellingen is toegevoegd.","pw.idle":"in rust","pw.charge":"laadt {p}","pw.discharge":"ontlaadt {p}","watch.label":"Gevolgd:","watch.cell":"Cel {name}","trend.title_short":"Trend zwakste cel (dagminimum)","trend.collecting":"Verzamelt vanaf vandaag – na een paar dagen verschijnt hier het verloop.","trend.title":"Trend zwakste cel (dagminimum, mV t.o.v. mediaan)","trend.now":"nu {v} mV","trend.point":"{date}: {v} mV – tik om de dag af te spelen","mod.name":"Module {m}","mod.name_tower":"Toren {t} · Module {m}","mod.tip":"Tik voor details: {name}","mi.sum":{"one":"Modulespanning = som van {n} cel.","other":"Modulespanning = som van de {n} cellen."},"mi.soc_src":" SOC {soc} van het BMS ({src}) – BYD levert geen SOC per module.","mi.est":" Geschat ≈ {v} %: {why}.","mi.est_none":" Schatting: {why}.","mg.lbl":"Balanceren","mg.per":"30 d","mg.exp":"exp.","mg.tip":"Experimenteel – sensor “Balancing caught up” van de begeleidende integratie. In 30 dagen heeft deze module door balanceren {v30} ingehaald ten opzichte van de mediaan van zijn toren (7 dagen: {v7}, 90 dagen: {v90}; geteld: {d} dagen, stand {bis}). Berekend uit de balanceerminuten in het dagarchief × {ma} mA, geen meting – het zegt niet waar de module staat. + = ingehaald, − = meer gebalanceerd dan de mediaan.","est.rest_only":"alleen in rust (min. 10 min zonder laden/ontladen)","est.rest_unknown":"rust niet herkenbaar","est.flat":"tussen 10 en 95 % is de rustspanning van LFP te vlak","est.calc":"{soc} % van het BMS {sign} {d} mV ÷ {k} mV/% (rustspanning, alleen aan de uiteinden zinvol)","cell.tip":"{name} (cel {n}): {v} V · {dev} mV t.o.v. mediaan","cell.tip_tower":"{name} (toren {t}, cel {n}): {v} V · {dev} mV t.o.v. mediaan","cell.bal":" · wordt gebalanceerd","tw.bal":"{n} aan het balanceren","tw.no_bal":"geen balancering","bal.show_as":"Balancering tonen als","bal.dots":"Punten","bal.bars":"Balken","bal.count":{"one":"{n} cel wordt gebalanceerd","other":"{n} cellen worden gebalanceerd"},"bal.none":"geen balancering actief","bal.unknown":"Balancering onbekend (sensor uit)","bal.unknown_tip":"In byd_hvs is de sensor “Tower 1 Balancing Status” standaard uitgeschakeld – schakel hem in onder Apparaten en diensten","leg.normal":"normaal","leg.lower":"≥ {mv} mV lager","leg.median":"— Mediaan {v} V","age.none":"Bijgewerkt –","age.s":"Bijgewerkt {n} s geleden","age.min":"Bijgewerkt {n} min geleden","age.replay":"Weergave {t}","guide.warn":"{v} V waarschuwingsgrens","guide.brake":"{v} V start laadrem","scale.title":"Schaal van de celbalken","scale.btn":"⇕ Schaal: {label}","scale.auto":"Auto","scale.day":"Dag","scale.day_range":"Dag {lo}–{hi} V","scale.custom":"Eigen","scale.lo":"Schaal onderkant","scale.hi":"Schaal bovenkant","scale.hint_auto":"Van net onder de laagste tot net boven de hoogste cel: toont de kleinste verschillen, maar springt mee met de waarden.","scale.hint_day":"Vast op de laagste en hoogste cel van de afgespeelde dag – tijdens het afspelen springt er niets.","scale.hint_day_wait":"Geldt zodra er bovenaan een dag wordt afgespeeld; tot dan zoals Auto.","scale.hint_fixed":"Vast: toont waar de batterij absoluut staat. Verschillen onder ongeveer 10 mV zijn dan alleen nog aan de kleuren te zien.","poll.btn":"⏱ Uitlezen","poll.btn_cur":"⏱ Uitlezen elke {s} s","poll.label":"Batterij uitlezen elke","poll.min_tip":"De BYD-integratie staat minimaal {min} s toe","poll.busy":"wordt gewijzigd …","poll.cur":"momenteel elke {s} s","poll.hint":"Korter = nauwkeuriger, maar meer belasting voor de batterijcontroller. Draait er ook een logger, dan zitten ze elkaar bij korte intervallen vaker in de weg; onder {min} s kan niet. De instellingen van byd_hvs blijven ongewijzigd.","dlg.prev":"vorige module","dlg.next":"volgende module","dlg.close":"Sluiten","dlg.cells":"Cellen","dlg.hist24":"Geschiedenis 24 h","dlg.hist_day":"Geschiedenis {day}","dlg.last24":"Laatste 24 u","dlg.pick_time":"Tijdstip kiezen","dlg.now_btn":"Nu","dlg.grid":"Celoverzicht","dlg.grid_hint":"tikken = markeren in geschiedenis","dlg.temps":"Temperaturen","dlg.live":"nu","dlg.at":"Stand {time}","dlg.at_soc":"Stand {time} · SOC {soc} %","dlg.no_cells":"Geen celgegevens voor deze module – de sensor {id} levert momenteel niets.","dlg.median":"Mediaan {v} V","dlg.median_tower":"Mediaan toren {v} V","dlg.sel_hint":"Tik op een cel voor details","dlg.sel_ext":" · 24 h: min {min} V ({tmin}), max {max} V ({tmax})","dlg.sensors":{"one":"{n} sensor","other":"{n} sensoren"},"dk.avg":"Ø spanning","dk.vs_all":"t.o.v. mediaan alle cellen","dk.vs_tower":"t.o.v. mediaan toren","dk.delta":"Δ in module","dk.bal":"Balancering","dk.bal_n":{"one":"{n} cel","other":"{n} cellen"},"dk.bal_none":"geen","dk.mod_v":"Modulespanning","dk.soc":"SOC (BMS)","dk.soc_tip":"van het BMS ({src}) – BYD levert geen SOC per module","dk.soc_est":"SOC geschat","dk.mg":"Balanceren 30 d (exp.)","dk.mg_sub":"7 d {v7} · 90 d {v90}","dcell.tip":"{name}: {v} V · {dev} mV t.o.v. mediaan","hist.loading":"Geschiedenis wordt geladen …","hist.err":"Geschiedenis niet beschikbaar","hist.empty":"Nog geen geschiedenis opgeslagen – HA verzamelt de waarden bij elke uitlezing.","line.watch":"gevolgd","line.weakest":"zwakste","line.selected":"geselecteerd","leg.all":"alle cellen","leg.med":"Mediaan","leg.med_tower":"Mediaan toren","leg.since":"sinds {time}","rp.play":"Dag afspelen","rp.pause":"Pauzeren","rp.prev":"Vorige dag","rp.next":"Volgende dag","rp.live":"Live","rp.slider":"Tijdstip op de dag","rp.hint":"Kies een dag en speel hem af – cellen, kerncijfers en detailweergave tonen dan het gekozen tijdstip.","rp.today":"Vandaag","rp.yesterday":"Gisteren","rp.today_tip":"vandaag tot nu","rp.chip_tip":"Spreiding tot {sp} mV · laagste cel {lo} V","rp.cal":"Kalender: alle dagen in het archief","rp.loading":"{day} laden …","rp.no_data":"Voor {day} zijn er geen celwaarden.","rp.err_load":"Dag niet te laden","cal.prev":"Vorige maand","cal.next":"Volgende maand","cal.tip":"Spreiding tot {sp} mV · laagste cel {lo} V · laadtoestand {a}–{b} %","cal.ok":"Spreiding < 200 mV","cal.ha":"alleen HA-geschiedenis","mm.title":"Min/max per cel","mm.off":"Uit","mm.today":"Vandaag","mm.24h":"24 u","mm.reset":"Sinds reset","mm.reset_btn":"Nu resetten","mm.hint":"Rood tot de laagste waarde, geel tot de huidige waarde, groen tot de hoogste waarde in de periode.","mm.lo":"Laagste","mm.cur":"nu","mm.hi":"Hoogste","mm.p_today":"Min/max sinds middernacht","mm.p_24h":"Min/max van de laatste 24 u","mm.p_reset":"Min/max sinds {when}","mm.p_replay":"Min/max van de afgespeelde dag","mm.loading":"Min/max wordt geladen…","cell.mm":" · laagste {lo} V · hoogste {hi} V","bms.btn":"BMS-log","bms.title":"BMS-gebeurtenislog","bms.loading":"laden …","bms.missing":"Nog geen gebeurtenislijst ({url}). Die ontstaat zodra de begeleidende integratie het BMS-logboek voor het eerst heeft gelezen.","bms.count":"{n} gebeurtenissen · stand {t}","bms.cal_last":"Laatste fijne SOC-kalibratie: {t} ({soc}) · {n} in 30 dagen","bms.fault_last":"Laatste fout: {t}","bms.no_fault":"Geen fout in de log","bms.clock_ahead":"Batterijklok loopt {d} voor","bms.clock_behind":"Batterijklok loopt {d} achter","bms.run":"Laatst gelezen: {t}","bms.f.all":"Alle","bms.f.cal":"Kalibratie","bms.f.chg":"Laden/ontladen","bms.f.bal":"Balanceren","bms.f.err":"Fouten","bms.f.sys":"Systeem","bms.p.7":"7 dagen","bms.p.30":"30 dagen","bms.p.90":"90 dagen","bms.p.all":"Alles","bms.p_note":"Van vóór de laatste {d} dagen bevat de lijst alleen fijne kalibraties, fouten, aan/uit en firmware.","bms.more":"{n} meer tonen","bms.none":"Geen gebeurtenissen in deze selectie.","bms.raw":"Ruwe data","bms.offset":"tijd gecorrigeerd met {d} (batterijklok)","bms.note":"Tijden in lokale tijd. Regels van de laatste dagen zijn gecorrigeerd voor de afwijking van de batterijklok, oudere staan in batterijkloktijd. Tik op een regel voor de ruwe data. Fijne kalibratie: de laadtoestand springt niet. “getoond” is de laadtoestand volgens het BMS (heel getal), “doel” de waarde volgens de celspanning. Daarna trekt het BMS de weergave stap voor stap bij. De “rest” aan het einde van een kalibratie bleef open.","bms.soc":"SOC {v} %","bms.soc_cal":"getoond {a} % · doel {b} %","bms.soc_cal_rest":"getoond {a} % · doel {b} % (rest)","bms.soc_jump":"SOC {a} → {b} %","bms.clock_set":"klok gezet op {t}","bms.warn":"Waarschuwing {n}: {w}","bms.fault":"Foutwoord {v}","bms.nr_u":"hoogste cel nr. {a} · laagste nr. {b}","bms.nr_t":"warmste sensor nr. {a} · koudste nr. {b}","bms.nr_mod":"{n} (module {m})","poll.off":"Uit","poll.cur_off":"uit – het interval van byd_hvs geldt","poll.no_logger":"Het pollinginterval wordt ingesteld door de begeleidende integratie “BYD HVS/HVM Logger”. Zonder die integratie geldt het interval uit de opties van byd_hvs.","poll.open_opts":"Opties van byd_hvs openen","info.btn":"Batterij-info","info.title":"Batterij-info","info.total":"Totaal","info.bms":"BMS {t}","info.serial":"Serienummer","info.type":"Type","info.type_val":"{type} · {t} × {m} modules · {kwh} kWh","info.soc":"SOC","info.soh":"SOH","info.u_int":"Spanning (intern)","info.u_link":"Spanning (link)","info.current":"Stroom","info.power":"Laad-/ontlaadvermogen","info.uminmax":"Umin / Umax","info.uavdiff":"Ugem / Uverschil","info.temps":"Tmin / Tmax","info.t_bat":"Batterijtemperatuur","info.charged":"totaal geladen","info.discharged":"totaal ontladen","info.eta":"Rendement","info.src_since":"energie-instellingen, sinds {d}","info.src_energy":"energie-instellingen","info.bmu_charged":"totaal geladen (BMU)","info.bmu_discharged":"totaal ontladen (BMU)","info.bmu_eta":"Rendement (BMU)","info.bal":"Cellen in balancering","info.fw":"Firmware BMU / BMS","info.pt":"Parametertabel (PT)","info.state":"Status","info.inverter":"Omvormer","info.modules":"Modules","info.mod":"Module","info.col_u":"U","info.col_minmax":"Umin / Umax (V)","info.col_avdiff":"Ugem / Uverschil","info.col_t":"T","info.col_bal":"Bal.","info.col_soc":"SOC","info.copy":"Kopiëren als tekst","info.copied":"gekopieerd ✓","info.soc_tip":"SOC per module is alleen een schatting – in rust en onder 10 % of boven 95 %; daartussen is de LFP-spanning te vlak.","info.no_logger":"Begeleidende integratie „BYD HVS/HVM Logger” niet gevonden: zonder haar geen knop BMS-log en geen verloop. Installeer haar en voeg haar toe onder Instellingen → Apparaten en diensten. Verschijnt ze daar niet, herstart Home Assistant dan één keer.","info.no_logger_link":"Handleiding","info.no_bal":"De sensor {id} ontbreekt of is uitgeschakeld (standaard uit in byd_hvs). Zonder deze sensor toont de kaart niet welke cellen worden gebalanceerd. Schakel hem in bij de entiteiten van byd_hvs, één per toren.","bms.read_off":"Lezen uit (begeleidende integratie)","bms.next":"Volgende keer lezen {t} (elke {h} u)","bms.reading":"Bezig met lezen sinds {t}","bms.next_soon":"zo meteen","bms.read_recent":"{m} min geleden gestart – onder 2 u is er meestal niets nieuws","bms.read_now":"Nu lezen","bms.read_started":"Lezen gestart – nieuwe regels verschijnen over een paar minuten.","bms.read_failed":"Lezen niet mogelijk","rpg.power":"Vermogen (− = laden)","rpg.tip":"Tik of sleep om een tijdstip te kiezen","rpg.aria":"Dagverloop van vermogen, laadtoestand en balancering","info.retro":"Module bijplaatsen …","rf.title":"Module bijplaatsen of vervangen","rf.rule":"BYD: plaats een nieuwe module alleen bij als de batterij tussen 25 en 35 % staat. Alle modules van een toren mogen hooguit 5 % verschillen; nieuwe modules worden met ongeveer 30 % geleverd. Anders kunnen tijdelijk capaciteitsverlies en SOC-sprongen optreden. Geldt ook bij het vervangen van een module.","rf.src":"Bron: BYD Battery-Box Premium HVS/HVM Service Guideline V1.5, paragrafen 2.7 en 3.2.","rf.tower":"Toren","rf.target":"Doel-SOC","rf.target_hint":"Waarde uit de tabel in je BYD-handleiding (spanning van de nieuwe module → SOC), anders 30 %. Venster: doel ± 5 %.","rf.meas":"Nieuwe module, gemeten (optioneel)","rf.meas_hint":"Spanning van de nieuwe module met een multimeter – alleen ter vergelijking","rf.ready":"Klaar voor inbouw – {tower} staat op {soc} % (venster {lo}–{hi} %)","rf.down":"Nog niet klaar: {tower} staat op {soc} % – ontladen tot {ziel} %{kwh}","rf.up":"Nog niet klaar: {tower} staat op {soc} % – laden tot {ziel} %{kwh}","rf.kwh":" (≈ {kwh} kWh)","rf.nosoc":"SOC niet leesbaar","rf.c_soc":"SOC {tower}","rf.c_soc_val":"{soc} % · doel {ziel} % ({lo}–{hi} %)","rf.c_state":"Toestand","rf.st_rest":"in rust – spanningen vergelijkbaar","rf.st_short":"pas kort in rust – spanningen vergelijkbaar na 10 min","rf.st_flow":"{pw} – spanningen pas vergelijkbaar na 10 min rust","rf.unknown":"onbekend","rf.c_full":"Laatst volledig geladen","rf.full_now":"nu vol","rf.full_today":"vandaag, {time}","rf.full_ago":{"one":"{n} dag geleden ({date})","other":"{n} dagen geleden ({date})"},"rf.full_none":"niet in de laatste {n} dagen","rf.full_tip":"Vooraf één keer tot 100 % laden – dan klopt de SOC van het BMS het best.","rf.c_mods":"Modules onderling","rf.c_mods_val":"{lo}–{hi} V per cel (spreiding {d} mV)","rf.new_row":"nieuw (gemeten)","rf.col_u":"Spanning","rf.col_avg":"Ø per cel","rf.col_d":"t.o.v. Ø toren","rf.meas_warn":"De gemeten spanning wijkt duidelijk af van de bestaande modules – controleer de meting en de SOC.","rf.meas_note":"Spanningen zijn alleen een controle: tussen 10 en 95 % is de rustspanning van LFP heel vlak en multimeters hebben vaak 0,5 % tolerantie of meer. De SOC is beslissend. Spanningen zijn alleen in rust vergelijkbaar.","rf.steps_h":"Zo gaat het","rf.s1":"Een paar dagen vooraf één keer tot 100 % laden.","rf.s2":"Naar het doel brengen: met „Naar het doel brengen en vasthouden” (Fronius GEN24), met de batterijbesturing („Ontladen” of „Laden uit net” met doel-SOC) – of wachten tot het huisverbruik de batterij leegt.","rf.s3":"Staat hier „Klaar voor inbouw”: inbouw volgens de BYD-handleiding, liefst door de installateur. Daarna het aantal modules in BYD Be Connect aanpassen (volgens BYD na elke wijziging van het aantal modules).","rf.s4":"Daarna in deze kaart controleren of de cellen van de nieuwe module bij de andere passen, en de batterij één keer volledig laden. Het verloop staat in „Verloop & rapport”.","rf.ready_out":"Binnen het doelvenster ({lo}–{hi} %), maar buiten 25–35 % – BYD noemt 25–35 %. Alleen zo inbouwen als je BYD-handleiding deze waarde geeft. ({tower}: {soc} %)","rf.ctl_h":"Naar het doel brengen en vasthouden (Fronius GEN24)","rf.ctl_info_down":"Het huisverbruik ontlaadt de batterij tot {ziel} % (≈ {kwh} kWh – afhankelijk van het verbruik enkele uren), daarna houdt de noodstroomreserve hem daar. Laden (PV en net) blijft geblokkeerd tot het gekozen tijdstip.","rf.ctl_info_up":"Laadt uit het net tot {ziel} % (≈ {kwh} kWh, vermogen van de batterijbesturing), daarna houdt de noodstroomreserve het niveau vast en blijft laden geblokkeerd tot het gekozen tijdstip.","rf.ctl_info_ok":"Houdt de batterij op {ziel} %: noodstroomreserve naar beneden, laadblokkade naar boven – tot het gekozen tijdstip.","rf.ctl_until":"Vasthouden tot","rf.ctl_start":"Starten …","rf.ctl_confirm":"Laden & vasthouden met laadblokkade starten – doel {ziel} %, tot {until}? De laadblokkade is een Modbus-instelling: valt Home Assistant uit, dan blijft laden geblokkeerd. Bij een stroomstoring geeft de omvormer alleen het ontladen vrij. Nog niet op een echte installatie getest – doe eerst de test uit de handleiding.","rf.ctl_until_bad":"„Vasthouden tot” moet minstens 5 minuten in de toekomst liggen.","rf.ctl_yes":"Ja, starten","rf.ctl_no":"Annuleren","rf.ctl_busy_btn":"Wordt gestart …","rf.ctl_run":"Loopt – doel {ziel} %, vasthouden tot {until}.","rf.ctl_ph_charge":"Laadt nu uit het net tot {ziel} % – daarna wordt laden geblokkeerd.","rf.ctl_ph_block":"✓ Laden geblokkeerd (PV en net), naar beneden houdt de noodstroomreserve.","rf.ctl_ph_leak":"Let op: de batterij laadt ondanks de laadblokkade – de blokkade werkt blijkbaar niet bij deze omvormer.","rf.ctl_ph_wait":"Laadblokkade wordt ingesteld …","rf.ctl_stop":"Stoppen","rf.ctl_busy":"Laden & vasthouden loopt al zonder laadblokkade (tot {until}) – stop het eerst in de batterijbesturing.","rf.ctl_stale":"De laadblokkade van de vorige keer is nog actief – de automatisering „laadblokkade” heft hem zo op.","rf.ctl_admin":"Alleen beheerders kunnen starten en stoppen.","rf.ctl_multi":"Gestuurd wordt op de SOC van de hele batterij, niet alleen van de gekozen toren.","rf.ctl_err":"Niet gestart: {e}","rf.ctl_not_set":"Doel, „vasthouden tot” of laadblokkade zijn niet in Home Assistant aangekomen.","rf.ctl_ph_stuck":"De laadblokkade werkt al 3 minuten niet – is de automatisering „laadblokkade” (fronius_akku_ladesperre) ingesteld en ingeschakeld? Tot dan kan PV de batterij laden.","info.hist":"Verloop & rapport …","hist.title":"Verloop & rapport","hist.intro":"Afwijking van elke module van de mediaan van zijn toren bij de laagste SOC van elke dag – daar tonen zich zwakke modules en cellen. Een nieuwe of vervangen module zou zich na de inbouw aan de andere moeten aanpassen.","hist.kind_min":"laagste cel","hist.kind_avg":"Ø module","hist.days":{"one":"{n} dag","other":"{n} dagen"},"hist.all":"alles","hist.no_logger":"Het verloop heeft het dagarchief nodig (begeleidende integratie „BYD HVS/HVM Logger” vanaf 0.4.0 – of archiv/akku_archiv.py).","hist.no_data":"Nog geen modulewaarden in het archief. Ze ontstaan vanaf de volgende nacht (archiefscript vanaf versie 1.1.0); oudere dagen rekent het script geleidelijk na.","hist.no_range":"Geen waarden in deze periode.","hist.y_min":"laagste cel van de module t.o.v. torenmediaan (mV)","hist.y_avg":"gemiddelde van de modulecellen t.o.v. torenmediaan (mV)","hist.tip":"{date}: {name} {v} mV (SOC {soc} %)","hist.count":{"one":"{n} dag","other":"{n} dagen"},"hist.first":"begin","hist.last":"laatst","hist.change":"verandering","hist.rep_h":"Toestandsrapport","hist.rep_text":"Voor de installateur of BYD: actuele waarden, modules, verloop per module, zwakste cellen, balanceren, capaciteit, trend van de zwakste cel en BMS-log in één bestand. Open het in de browser en druk het af als PDF.","hist.rep_dl":"Rapport downloaden (HTML)","rep.title":"Toestandsrapport batterij","rep.created":"Gemaakt op {t}","rep.now":"Actuele waarden","rep.hist":"Modules bij de laagste SOC van de dag","rep.hist_min":"Laagste cel per module t.o.v. torenmediaan (mV)","rep.hist_avg":"Gemiddelde van de modulecellen t.o.v. torenmediaan (mV)","rep.table":"Waarden van de laatste {n} dagen – laagste cel per module t.o.v. mediaan (mV)","rep.day":"Dag","rep.soc":"SOC","rep.trend_val":"Op {da}: {a} mV, op {db}: {b} mV.","rep.bms":"BMS-gebeurtenissenlog","rep.errors":"Fouten (laatste {n} dagen)","rep.no_errors":"geen","rep.footer":"Gemaakt met HA BYD HVS/HVM Logger (battery-cellenkaart {v}). Waarden van het BMS via de integratie byd_hvs; modulewaarden op het moment van de laagste SOC van de dag (dagarchief).","rep.xh_hint":"Tip: beweeg de muis over een grafiek (op een telefoon: tik of schuif met je vinger eroverheen) – een vakje toont alle waarden van die dag. Begrippen met een stippellijn eronder en de getallen in hun rijen en kolommen leggen zich op dezelfde manier uit.","rx.type":"Batterijtype volgens het BMS, torens × modules per toren en de nominale capaciteit daaruit (nominale waarde van het type × aantal modules).","rx.soc":"Laadtoestand (SOC) volgens het BMS.","rx.soh":"Gezondheid (SOH) volgens het BMS: geschat deel van de nominale capaciteit dat nog bruikbaar is.","rx.uminmax":"Laagste en hoogste celspanning; daaronder welke cel het is (bijv. M2.7 = module 2, cel 7).","rx.uavdiff":"Gemiddelde van alle celspanningen / verschil tussen de hoogste en de laagste cel.","rx.temps":"Laagste en hoogste temperatuur die het BMS in de modules meet.","rx.e_in":"Energie de batterij in volgens de batterijmeter in de energie-instellingen van Home Assistant, sinds de genoemde maand.","rx.e_out":"Energie de batterij uit volgens de batterijmeter in de energie-instellingen van Home Assistant, sinds de genoemde maand.","rx.e_eta":"Ontladen gedeeld door geladen, uit dezelfde meters.","rx.bmu_in":"Energie de batterij in volgens de teller van de BMU over de hele levensduur van de batterij. Meet bij lage belasting te weinig.","rx.bmu_out":"Energie de batterij uit volgens de teller van de BMU over de hele levensduur van de batterij. Meet bij lage belasting te weinig.","rx.bmu_eta":"Ontladen gedeeld door geladen volgens de tellers van de BMU, die bij lage belasting te weinig meten.","rx.bal":"Cellen die het BMS nu balanceert: het ontlaadt cellen die hoger staan dan de rest via weerstanden, zodat alle cellen even hoog staan.","rx.fw":"BMU: besturing van de hele batterij. BMS: besturing per toren.","rx.col_u":"Modulespanning: som van de celspanningen.","rx.col_minmax":"Laagste en hoogste celspanning in de module.","rx.col_avdiff":"Gemiddelde van de celspanningen van de module / verschil tussen de hoogste en de laagste cel.","rx.col_t":"Laagste tot hoogste temperatuur in de module.","rx.h_day":"Alle waarden in de rij komen van het moment met de laagste laadtoestand van die dag.","rx.h_soc":"Laagste laadtoestand van de dag.","rx.h_mod":"Module {m}: laagste cel van de module t.o.v. de mediaan van alle cellen van de toren, in mV. Geel vanaf {w} mV eronder, rood vanaf {a} mV.","rx.h_lo":"Laagste cel {v} mV onder de torenmediaan, bij de laagste laadtoestand van de dag ({soc}).","rx.h_hi":"Laagste cel {v} mV boven de torenmediaan, bij de laagste laadtoestand van de dag ({soc}).","rx.h_eq":"Laagste cel precies op de torenmediaan, bij de laagste laadtoestand van de dag ({soc}).","rx.h_ok":"Niets bijzonders: geel pas vanaf {w} mV onder de mediaan.","rx.c_cell":"Cel (bijv. M2.7 = module 2, cel 7), de zwakste eerst.","rx.c_first":"Mediaan aan het begin van de periode (aantal dagen in de kolomkop): afstand van de cel tot de torenmediaan.","rx.c_last":"Mediaan aan het eind van de periode (aantal dagen in de kolomkop): afstand van de cel tot de torenmediaan.","rx.c_change":"Laatste waarde min begin. Geel vanaf een daling van 20 mV, rood vanaf 50 mV: de cel raakt achter op de toren.","rx.b_avg":"Hoeveel minuten per dag elke cel van de module gemiddeld gebalanceerd werd, over alle dagen van de periode.","rx.b_days":"Aandeel van de dagen waarop het BMS in deze module überhaupt balanceerde.","rx.b_cells":"Op dagen met balanceren: hoeveel cellen van de module gemiddeld meededen.","rx.k_date":"Dag waarop de meting eindigde.","rx.k_dir":"Geladen van leeg tot vol of onttrokken van vol tot leeg.","rx.k_kwh":"Gemeten energie tussen leeg en vol; energie in de tegenrichting is al afgetrokken.","rx.k_pct":"Gemeten energie gedeeld door de nominale capaciteit.","rx.k_h":"Hoe lang de meting van leeg tot vol of van vol tot leeg duurde.","rx.k_soc":"Laadtoestand volgens het BMS toen leeg of vol werd herkend. Ligt die ver van 1 % of 100 %, dan zat de weergave ernaast.","rx.k_other":"Energie in de tegenrichting tijdens de meting – in kWh al afgetrokken.","rx.cap_min":"Per module de laagste cel min de mediaan van alle cellen van de toren. De mediaan is de middelste waarde – één zwakke cel trekt hem nauwelijks mee.","rx.cap_avg":"Gemiddelde van alle cellen van de module min de torenmediaan. Staat een hele module lager, dan zie je het hier; één zwakke cel eerder bij ‘{k}’.","rx.cap_bal":"Balanceren: het BMS ontlaadt cellen die hoger staan dan de rest via weerstanden, zodat alle cellen even hoog staan.","rx.cap_cap":"Leeg: de laagste cel bereikt ≈ 2,85 V, het BMS zet 1 %. Vol: de hoogste cel bereikt ≈ 3,65 V, het BMS zet 100 %.","rx.cap_jump":"Met hoeveel procentpunten het BMS zijn laadtoestand verzet wanneer het leeg (rood) of vol (groen) herkent – bijv. van 13 naar 1 %. Hoe groter, hoe verder de weergave er eerder naast zat.","rx.trend":"Dagminimum van de zwakste cel t.o.v. de mediaan, uit de langetermijnstatistiek van Home Assistant. Gestreept: waarschuwingsdrempel (geel) en alarmdrempel (rood).","rep.tip_warn":"Geel: {v} mV of meer onder de torenmediaan (waarschuwingsdrempel)","rep.tip_bad":"Rood: {v} mV of meer onder de torenmediaan (alarmdrempel)","hist.v_mod":"Modules","hist.v_bal":"Balanceren","hist.v_cap":"Capaciteit","hist.bal_intro":"Bij het balanceren ontlaadt het BMS afzonderlijke cellen via weerstanden, zodat alle cellen even hoog staan – het zijn de cellen die hoger staan dan de rest. Per module staat hoeveel minuten per dag de cellen gemiddeld gebalanceerd werden (voortschrijdend over 7 dagen). Een module die nauwelijks gebalanceerd wordt terwijl de andere veel gebalanceerd worden, staat lager dan de rest.","hist.cap_intro":"Gemeten wordt de energie die tussen leeg en vol echt in de accu ging of eruit kwam. Leeg: de laagste cel bereikt ≈ 2,85 V – het BMS zet de laadtoestand op 1 %. Vol: de hoogste cel bereikt ≈ 3,65 V – het BMS zet hem op 100 %. De laagste en de hoogste cel bepalen dus wat bruikbaar is. Ter vergelijking: de nominale capaciteit en, gestippeld, de energie die bij het ontladen per 100 % van de SOC-weergave vrijkwam (tussen 30 en 95 %) – klopt de weergave, dan ligt die dicht bij de bruikbare capaciteit. Zit het BMS ernaast, dan springt zijn laadtoestand aan de uiteinden (onderste grafiek).","hist.mk_fw":"FW","hist.mk_fw_l":"firmware-update","hist.mk_sn":"SN","hist.mk_sn_l":"serienummer gewijzigd (module vervangen?)","hist.mk_err":"!","hist.mk_err_l":"storing volgens het BMS","hist.mk_fail":"mislukt","hist.mk_own":"bruin: eigen markering","hist.mk_ends_u":"streepjes onder: leeg volgens het BMS","hist.mk_ends_o":"streepjes boven: vol volgens het BMS","hist.mk_u":"leeg volgens het BMS ({a} → {b} %)","hist.mk_o":"vol volgens het BMS ({a} → {b} %)","hist.bal_y":"Balanceren per cel (minuten per dag, voortschrijdend over 7 dagen)","hist.bal_tip":"{date}: {name} {v} min per cel (die dag {d} min)","hist.bal_avg":"Ø minuten per cel en dag","hist.bal_days":"Dagen met balanceren","hist.bal_cells":"Gebalanceerde cellen (Ø)","hist.bal_low":"Module {m} wordt veel minder vaak gebalanceerd dan de andere – zijn cellen staan lager dan die van de andere modules.","hist.ix_none":"Nog geen waarden – het script van het dagarchief vanaf versie 1.2.0 berekent ze voor alle dagen (tot 25 s per run).","hist.cap_l":"geladen leeg → vol","hist.cap_v":"onttrokken vol → leeg","hist.cap_scale":"per 100 % SOC-weergave (ontladen 30–95 %)","hist.cap_scale_tip":"{date}: {v} kWh per 100 % van de SOC-weergave (ontladen tussen 30 en 95 %, gemiddelde over 30 dagen)","hist.cap_tip":"{date}: {dir} {v} kWh ({p} % van de nominale capaciteit)","hist.cap_nom":"nominale capaciteit {v} kWh","hist.cap_last":"Laatst {dir}: {v} kWh op {date} – {p} % van de nominale capaciteit ({n} kWh).","hist.cap_scale_last":"Bij ontladen tussen 30 en 95 % kwam onlangs ≈ {v} kWh per 100 % van de SOC-weergave vrij.","hist.cap_thru":"Onttrokken in deze periode: {v} kWh ≈ {c} volledige cycli.","hist.cap_src_wr":"Energie uit de batterijtellers van de omvormer ({n} van {m} dagen) – volgens het BMS zou het {p} % minder zijn.","hist.cap_src_bms":"Energie volgens het BMS (byd_hvs). Bij lage belasting kan het BMS te weinig stroom meten (gemeten aan een HVS 12,8) – de batterijtellers van de omvormer zijn nauwkeuriger (begeleidende integratie vanaf 0.5.0).","hist.cap_none":"Nog geen meting in deze periode: daarvoor moet de accu één keer leeg zijn (laagste cel ≤ 2,865 V onder 30 % of SOC ≤ 2 % – daar zet het BMS 1 %) en daarna vol (hoogste cel ≥ 3,64 V of SOC ≥ 99,5 %) – of omgekeerd – met volledige archiefdagen ertussen en nauwelijks energie in de tegenrichting.","hist.cap_how":"Zo ontstaat een meting: de accu één keer helemaal leeg laten lopen – liefst met een kleine, gelijkmatige stroom (≈ 0,2 C{kw}) tot het BMS naar 1 % springt – en daarna zonder onderbreking vol laden, of omgekeerd. Stopt de omvormer eerder bij zijn minimale laadtoestand of bij de noodstroomreserve, dan ontstaat er geen leeg-punt – wie die daarvoor verlaagt, zet ze daarna terug.","hist.cap_y":"Energie tussen leeg en vol (kWh)","hist.jump_y":"Sprong van de laadtoestand aan de uiteinden volgens het BMS (procentpunten)","hist.jump_u":"onder (leeg)","hist.jump_o":"boven (vol)","hist.jump_tip":"{date}: {kind} {a} → {b} % ({v} punten)","hist.jump_last":"Laatst leeg op {date}: het BMS toonde nog {a} % en zette hem op {b} % ({v} punten; Ø van de laatste vijf {m}).","hist.jump_none":"Geen sprongen en geen fijne kalibraties – ze komen uit het BMS-log (pakketdeel bmslog of begeleidende integratie vanaf 0.3.0).","hist.col_date":"Datum","hist.col_dir":"Meting","hist.col_pct":"van nominaal","hist.col_h":"Duur","hist.col_soc":"SOC volgens BMS","hist.col_other":"Tegenrichting (kWh)","rep.bal":"Balanceren – laatste 365 dagen","rep.cap":"Capaciteit","rep.marks":"Markeringen","hist.cap_soh":"Gezondheid volgens het BMS (SoH): {v} % – dat zou ≈ {k} kWh zijn.","hist.v_cell":"Cellen","hist.cell_intro":"Afstand van elke cel van de gekozen module tot de mediaan van haar toren bij de laagste laadtoestand van de dag. Standaard alleen dagen waarop de laadtoestand tot 10 % daalde – alleen die zijn vergelijkbaar, want hoe lager de laadtoestand, hoe groter de afstanden. In kleur de vier zwakste cellen; de tabel vergelijkt de mediaan van de eerste en de laatste 7 dagen.","hist.cell_y":"Cel ten opzichte van de torenmediaan bij de laagste laadtoestand (mV)","hist.cell_cmp":"dagen tot 10 %","hist.cell_all":"alle dagen","hist.cell_rest":"overige cellen","hist.cell_tip":"{date}: {name} {v} mV (laadtoestand {soc} %)","hist.cell_first":"begin (mediaan 7 dagen)","hist.cell_last":"laatst (mediaan 7 dagen)","hist.cell_none_cmp":"In deze periode zijn er geen dagen waarop de laadtoestand tot 10 % daalde – alle dagen worden getoond.","hist.col_cell":"Cel","hist.cd_none":"Nog geen waarden per cel – het script van het dagarchief vanaf versie 1.3.0 berekent ze voor alle dagen (tot 25 s per run).","rep.cells":"Zwakste cellen – {name} (dagen met laadtoestand tot 10 %)","hist.zn_tip":{"one":"gedwongen bijlading uit het net","other":"{n} gedwongen bijladingen uit het net"},"hist.zn_leg":{"one":"rode stip: {n} gedwongen bijlading in deze periode (de omvormer laadt onder zijn reserve uit het net bij; uit uurwaarden)","other":"rode stippen: {n} gedwongen bijladingen in deze periode (de omvormer laadt onder zijn reserve uit het net bij; uit uurwaarden)"},"rpg.forced":"gedwongen bijlading","rpg.forced_tip":"bijladen tot de reserve {a}–{b} · ~{wh} Wh","bms.v.list":"Lijst","bms.v.months":"Maanden","bms.m.months":{"one":"{n} maand","other":"{n} maanden"},"bms.m.month":"Maand","bms.m.cal":"Fijnkalibratie","bms.m.rough":"Grove kalibratie","bms.m.ju":"Sprong onder (aantal · gem. punten)","bms.m.jo":"Sprong boven (aantal · gem. punten)","bms.m.bal":"Balanceren gem. min per cel en dag","bms.m.err":"Fouten","bms.m.fw":"Firmware (dagen)","bms.m.on":"Inschakelingen","bms.m.none":"Nog geen gebeurtenissen in het BMS-logboek.","bms.m.note":"Per maand uit het hele BMS-logboek: fijnkalibraties, sprongen van de laadtoestand aan de uiteinden, fouten, firmware-updates en inschakelingen. Balanceren komt uit het dagarchief (gemiddelde van alle modules), omdat het BMS-logboek balanceergebeurtenissen alleen voor de laatste {d} dagen levert.","pop.bilanz":"Balans","pop.bilanz_t":"Batterijbalans","pop.steuerung":"Besturing","pop.steuerung_t":"Batterijbesturing","card.name":"Batterijcellen (BYD HVS/HVM)","card.desc":"Alle cellen van een BYD-batterij (1–3 torens) per module, met afwijking, balancering en verloop over 24 uur","tw.link":"Link {v} V","tw.link_tip":"Spanning op de link (uitgang van de toren naar de omvormer)","tw.cut":"losgekoppeld","tw.cut_tip":"De link van deze toren heeft bijna geen spanning, een andere toren wel: de toren is losgekoppeld van de bus (bijv. vol of een cel te hoog) en laadt of ontlaadt nu niet.","rpg.tsoc":"Toren {t}","ed.title":"Titel","ed.title_h":"leeg = type en grootte van de batterij","ed.watch":"Gevolgde cellen","ed.watch_h":"getal = cel in toren 1, anders M1.15, T2.M1.15 of T2.47","ed.trend":"Trend van de zwakste cel","ed.entity":"Sensor","ed.days":"Dagen","ed.warn_mv":"Geel vanaf (onder de mediaan)","ed.alarm_mv":"Rood vanaf (onder de mediaan)","ed.scale":"Schaal","ed.minmax":"Min/max per cel","ed.balancing_style":"Balanceren tonen als","ed.start_h":"Schaal, min/max en balanceren zijn startwaarden – onderaan de kaart per apparaat om te schakelen","ed.soc_estimate":"Module-SOC schatten","ed.balance_gain":"Balanceren per module (experimenteel)","ed.balance_gain_h":"Alleen met de sensor “Balancing caught up” van de begeleidende integratie 1.2.0 of later – standaard uitgeschakeld, moet in HA worden ingeschakeld.","ed.replay":"Afspeelbalk","ed.info":"Batterij-info","ed.more":"Meer instellingen","ed.language":"Taal","ed.lang_auto":"zoals Home Assistant","ed.totals":"Tellers voor „in / uit”","ed.totals_h":"Energie-instellingen: hele langetermijnstatistiek; BMU: tellers van de batterij","ed.tot_energy":"Energie-instellingen","ed.tot_bmu":"BMU van de batterij","ed.power_positive":"Vermogen positief bij","ed.pw_discharge":"ontladen (zoals byd_hvs)","ed.pw_charge":"laden","ed.history_days":"Dagen in HA-geschiedenis","ed.history_h":"hoe lang de recorder bewaart (standaard 10)","ed.prefix":"Begin van de entiteit-ID's","ed.prefix_h":"standaard byd","ed.yaml":"„{key}” kan alleen in de code-editor worden ingesteld","hist.fine_leg":"fijne kalibratie (getoond − doel)","hist.fine_tip":"{date}: fijne kalibratie – getoond {a} %, doel {b} % ({v} punten)","hist.fine_rest":"bijsturen eindigde bij {a} % (doel {b} %)","hist.fine_low":"binnen 24 h toch leeg: {a} → {b} %","hist.fine_last":"Laatste fijne kalibratie op {date}: getoond {a} % · doel {b} % ({v} punten; Ø van de laatste vijf {m}).","hist.fine_note":"Fijne kalibratie: bij kleine stroom schat het BMS de laadtoestand opnieuw (doel) en brengt de weergave er langzaam naartoe. Plus betekent, zoals bij „onder”: het toonde meer dan er in zat. Een aanwijzing, geen meting van de capaciteit – het doel klopt niet altijd; soms volgt binnen een dag toch nog „leeg”.","hist.jump_y2":"Sprong aan de uiteinden en afwijking bij fijne kalibratie volgens het BMS (procentpunten)","kpi.eta_bad_sub":"statistieken controleren","kpi.eta_young_sub":"nog te weinig gegevens","kpi.eta_bad_tip":"Meer eruit dan erin: {o} kWh ontladen maar slechts {c} kWh geladen (sinds {d}) – zoveel kan de batterij niet leveren, ook niet als hij aan het begin vol was. Meestal ontbreekt een stuk van de langetermijnstatistieken of is een meter vervangen. Controleer onder Instellingen → Hulpmiddelen → Statistieken (oudere versies: Ontwikkelhulpmiddelen → Statistieken).","kpi.eta_young_tip":"{o} kWh ontladen en {c} kWh geladen (sinds {d}): de batterij was geladen toen de statistieken begonnen. Het rendement zegt pas iets na meer laadbeurten.","kpi.tot_meter":"Meterstand van de sensoren: {c} / {o} kWh, {eta} %","kpi.eta_months":"Maanden waarin er meer uit kwam dan erin ging – meer dan een volle batterij kan leveren: {list}.","kpi.eta_months_ok":"Daar kloppen de langetermijnstatistieken niet, dus het rendement is onzeker – zonder deze maanden naar schatting {eta}. Controleer onder Instellingen → Hulpmiddelen → Statistieken (oudere versies: Ontwikkelhulpmiddelen → Statistieken).","ver.pkg":"Pakket {v}","ver.stale":"Pakket {neu} is geïnstalleerd, maar deze browser voert nog {alt} uit zijn cache uit. De nieuwe versie is nu opgehaald: laad de pagina opnieuw. Toont „Batterij-info” daarna nog {alt}: Ctrl+F5 (Mac: Cmd+Shift+R, Safari: Option+Cmd+R), anders de browsercache wissen; in de companion-app „Reset frontend cache”.","bms.p.14":"14 dagen","hist.cell_first_n":"begin (mediaan {d})","hist.cell_last_n":"laatst (mediaan {d})","hist.cell_first_none":"begin","hist.cell_short":"Slechts {n} dagen in deze periode – de tabel vergelijkt daarom begin en einde (mediaan: {d}).","hist.cell_one":"Slechts één dag in deze periode – er valt nog niets te vergelijken.","ml.lbl":"Achterstand","ml.even":"gelijk","ml.learn":"leert {n}/{min}","ml.wait":"wacht","ml.old":"te oud","ml.unk":"onbekend","ml.tip":"Experimenteel – sensor “Module lag” van de begeleidende integratie.","ml.tip_val":"Achterstand op de mediaan van de modules in zijn toren: {v} (≈ {p} % van de celcapaciteit, marge ±{sp} Ah; + = minder geladen, − = meer).","ml.tip_meas":"Gemeten op {d} tijdens het laden bij de trede rond 3,34 V ({a} A), de celspanning gecorrigeerd voor stroom × geleerde weerstand per cel.","ml.tip_calc":"Laatst gemeten op {d} ({mw}), sindsdien doorgerekend met de balanceerminuten – daarom groeit de marge elke dag.","ml.tip_learn":"Leert nog de weerstand per cel uit stroomsprongen: {n} van {min}. Daarna meet het bij de volgende lading door ongeveer 60 % met hoogstens {a} A.","ml.tip_wait":"Weerstand per cel geleerd ({n} sprongen). Wacht op een lading door ongeveer 60 % met hoogstens {a} A.","ml.tip_old":"De laatste meting ({d}) is ouder dan 6 weken – geen waarde tot de volgende meting bij een lading door ongeveer 60 % met hoogstens {a} A.","ml.tip_unk":"Na een gat van meer dan 2 uur in de gegevens is de stand onbekend – tot de volgende meting.","ml.why_strom":"De laatste lading door de trede was meer dan {a} A – daar is de meting niet getest.","ml.why_zellen":"Bij de laatste lading kruisten te weinig cellen de trede netjes.","ml.none":"open","ml.run":"rekent …","ml.err":"fout","ml.nodata":"geen gegevens","ml.tip_first":"Nog geen run: de eerste start ongeveer 3 minuten na het inschakelen van de sensor of een herstart van Home Assistant en leest tot 10 dagen uit de recorder.","ml.tip_run":"Rekent nu. De eerste run leest tot 10 dagen uit de recorder en kan een paar minuten duren.","ml.tip_err":"De laatste run ({d}) is mislukt: {f}. Volgende poging over een uur, meer in het logboek van Home Assistant.","ml.tip_nomod":"De recorder bevat geen modulesensoren van byd_hvs (sensor.byd_tower_…_module_…) – uitgeschakeld of uitgesloten van de recorder? Laatste run: {d}.","ml.tip_nocell":"Toren {t} overgeslagen: minstens één module had het afgelopen uur geen celwaarden in de recorder. Volgende poging over een uur (laatste run: {d}).","ml.tip_none":"Laatste run {d}: nog geen resultaat voor deze module. Volgende run over een uur.","dk.ml":"Achterstand (exp.)","dk.ml_meas":"gemeten {d}","dk.ml_calc":"berekend sinds {d}","ed.module_lag":"Achterstand per module (experimenteel)","ed.module_lag_h":"Alleen met de sensor “Module lag (experimental)” van de begeleidende integratie 1.3.0 of later – standaard uitgeschakeld; leert pas na inschakelen (elk uur, uit de recorder).","pk.btn":"Pakket","pk.title":"Pakket","pk.tip":"Alle kaarten en integraties van het pakket met versie – voor foutzoeken","pk.dot":"Er klopt iets niet – details in het venster","pk.wait_all":"Bezig met controleren …","pk.wait":"wordt gecontroleerd …","pk.sum_ok":"Alles in orde: geen oude of dubbel geladen kaart, integraties ingesteld.","pk.sum_warn":{"one":"1 punt klopt niet – details hieronder in oranje.","other":"{n} punten kloppen niet – details hieronder in oranje."},"pk.sec_cards":"Kaarten","pk.sec_ints":"Integraties","pk.sec_env":"Omgeving","pk.h_card":"Kaart · inhoud","pk.h_browser":"Browser","pk.h_server":"Server","pk.h_status":"Status","pk.h_int":"Integratie · inhoud","pk.h_ver":"Versie","pk.need_self":"deze kaart","pk.need_btn":"knop ‘{b}’","pk.need_req":"nodig","pk.need_log":"voor BMS-log en geschiedenis","pk.v_unk":"onbekend","pk.st_ok":"actueel","pk.st_old":"verouderd – laad de pagina opnieuw","pk.st_diff":"anders dan op de server – laad de pagina opnieuw","pk.st_off":"niet toegevoegd","pk.st_miss":"ontbreekt – de knop heeft hem nodig","pk.st_dup":"meerdere keren geladen ({v}), de eerste draait – controleer de resources: voeg het pakket maar één keer toe","pk.st_unk":"actief, meldt geen versie (vóór pakket 1.55.0)","pk.st_run":"actief","pk.bp_na":"alleen te controleren met de batterijbesturing","pk.bp_admin":"alleen als beheerder te controleren","pk.bp_err":"lijst niet beschikbaar","pk.bp_none":"geen in Home Assistant","pk.bp_ok":"{n} in Home Assistant, alle actueel","pk.bp_old":"{n} in Home Assistant, {o} verouderd – batterijbesturing: ‘Blueprints bijwerken’","pk.ist_ok":"ingesteld","pk.ist_none":"niet geïnstalleerd","pk.ist_nosetup":"geïnstalleerd, niet ingesteld","pk.ist_noent":"geladen, maar zonder entiteiten","pk.ist_upd":"{v} beschikbaar","pk.i_byd":"levert de celgegevens","pk.i_log":"BMS-log, dagarchief, pollinginterval","pk.i_fbm":"2.0: BMS-log, dagarchief en besturing","pk.e_ha":"Home Assistant","pk.e_view":"Weergave","pk.e_load":"Kaarten geladen via","pk.e_loader":"laadbestand ({p})","pk.e_both":{"one":"laadbestand ({p}) en 1 losse resource","other":"laadbestand ({p}) en {n} losse resources"},"pk.e_single":{"one":"1 losse resource ({p})","other":"{n} losse resources ({p})"},"pk.e_bat":"Batterij","pk.e_admin":"beheerder","pk.e_user":"geen beheerder","pk.e_app":"Companion-app","pk.copy":"Kopiëren voor foutzoeken","pk.copied":"Gekopieerd ✓","pk.copy_fail":"Kopiëren niet mogelijk","pk.reload":"Pagina opnieuw laden","pk.copy_note":"Zonder serienummer, adressen, namen en entiteit-ID's – kan zo op een forum.","pk.n.akku-zellen":"Batterijcellen","pk.n.akku-steuerung":"Batterijbesturing","pk.n.akku-bilanz":"Batterijbalans","pk.n.pv-auswertung-neo":"PV-analyse Neo","pk.n.pv-statistik":"PV-statistiek","pk.n.mppt-heatmap":"MPPT-heatmap","pk.n.sonnen-vorschau":"Zonneverwachting","pk.n.reiter":"Tabbladen","pk.n.byd-akku-dashboard":"Dashboard ‘BYD-batterij’","pk.n.daten-import":"Gegevensimport","pk.n.blueprints":"Blueprints","pk.d.akku-zellen":"Cellen per module, afwijking, balanceren, geschiedenis en rapport","pk.d.akku-steuerung":"Automatisch, laden van het net, ontladen, functies en instellen","pk.d.akku-bilanz":"Wat de batterij oplevert (€), geschiedenis, past hij bij de installatie","pk.d.pv-auswertung-neo":"Nieuw uiterlijk: energiestroom, dagen, maanden, batterij en tabbladen","pk.d.pv-statistik":"Productie, verbruik en besparing: dag, maand, jaar","pk.d.mppt-heatmap":"Opbrengst per uur per string","pk.d.sonnen-vorschau":"Zonne-opbrengst van de komende dagen, beste tijd voor apparaten","pk.d.reiter":"Meerdere kaarten met tabbladen om te wisselen","pk.d.byd-akku-dashboard":"Batterij, PV-analyse en besturing in één weergave","pk.d.daten-import":"Oude gegevens uit BYD-Logger en Solar.web overnemen","pk.d.blueprints":"Sjablonen voor de automatiseringen van de batterijbesturing","ed.paket":"Knop ‘Pakket’"}
};
// I18N-END
// Sprache: Konfiguration `language` (auto = HA), sonst hass.locale.language; Grundsprache; unbekannt → de; qps = Prüfsprache
function azLang(config, hass) {
  const want = String((config && config.language && config.language !== "auto" ? config.language
    : hass && ((hass.locale && hass.locale.language) || hass.language)) || "de").toLowerCase();
  const base = want.split(/[-_]/)[0];
  return base === "qps" ? "qps" : AZ_I18N[base] ? base : "de";
}
// (0.33.0) Sprache ohne hass (Kartenauswahl, Formular im Karten-Editor): die in HA gespeicherte, sonst die des Browsers;
// unbekannt → en. Wirft nie.
function azPickLang() {
  try {
    let l = ""; try { l = JSON.parse(localStorage.getItem("selectedLanguage") || '""') || ""; } catch (e) { l = ""; }
    l = String(l || (typeof navigator !== "undefined" && navigator.language) || "en").toLowerCase().split(/[-_]/)[0];
    return AZ_I18N[l] ? l : "en";
  } catch (e) { return "en"; }
}
function azT(lang, key, vars) {
  let v = (AZ_I18N[lang] && AZ_I18N[lang][key]) ?? AZ_I18N.de[key];
  if (v == null) return key;
  if (typeof v === "object") {               // Mehrzahl: { one, few, many, other } nach Intl.PluralRules
    let cat = "other";
    try { cat = new Intl.PluralRules(lang === "qps" ? "de" : lang).select(Number(vars && vars.n)); } catch (e) { /* egal */ }
    v = v[cat] ?? v.other;
  }
  const s = String(v).replace(/\{(\w+)\}/g, (m, k) => (vars && vars[k] != null ? vars[k] : m));
  return lang === "qps" ? `⟦${s}⟧` : s;
}

const azEsc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
// B-100 (0.42.0): Erklärung im Zustandsbericht – Text (Zeilen mit \n getrennt) und fette Kopfzeile als Attribute; das Skript
// im Bericht (AZ_XH_JS) zeigt sie im Kästchen. Ohne Text kein Attribut.
const azRx = (txt, head) => (txt ? ` data-tip="${azEsc(txt)}"${head ? ` data-th="${azEsc(head)}"` : ""}` : "");
// B-099: Werte-Kästchen im Zustandsbericht (eigenständiges Skript in der HTML-Datei). Maus: folgt dem Zeiger, Handy: Tippen.
// Inhalt nur über textContent – eigene Markierungen sind Text des Nutzers. Der Tipp oben erscheint erst mit dem Skript; die
// <title> in den Diagrammen (Ersatz ohne Skript) entfernt es, sonst kämen sie doppelt zum Kästchen.
// B-106 (0.41.1): Handy auch mit dem Finger seitlich wischen – Zeiger-Ereignisse statt Maus-Ereignissen (touch-action: pan-y
// am Diagramm, senkrecht scrollt die Seite weiter und blendet aus). Mit dem Finger steht das Kästchen über dem Finger statt
// darunter und bleibt nach dem Loslassen stehen; Tippen daneben blendet es aus.
// B-100 (0.42.0): Begriffe (gepunktet unterstrichen) und Tabellenzahlen tragen data-tip/data-th – Maus: beim Überfahren, Handy:
// Antippen (Klick je Element, sonst feuert Safari keinen Klick auf th/td), nochmal tippen oder daneben blendet aus. Kein
// pointerdown-Zeigen wie am Diagramm – sonst blitzte das Kästchen bei jedem Scrollen auf, das auf einer Tabelle beginnt.
const AZ_XH_JS = `(function(){var B=document.createElement("div");B.className="xhb";document.body.appendChild(B);var cur=null,tp="",tip=null;
var H=document.querySelector(".xht");if(H)H.hidden=false;var T=document.querySelectorAll("svg[data-xh] title");for(var q=0;q<T.length;q++)T[q].parentNode.removeChild(T[q]);
function el(t,c,x){var e=document.createElement(t);if(c)e.className=c;if(x!=null)e.textContent=x;return e}
function vp(){var v=window.visualViewport;return v?{x:v.pageLeft,y:v.pageTop,w:v.width}:{x:window.scrollX,y:window.scrollY,w:document.documentElement.clientWidth}}
function hide(){B.style.display="none";if(cur){var l=cur.querySelector(".xhl");if(l)l.style.display="none"}cur=null;tip=null}
function show(svg,ev){var D=svg.__xh||(svg.__xh=JSON.parse(svg.getAttribute("data-xh"))),m=svg.getScreenCTM();if(!m||!D.d.length)return;
var p=svg.createSVGPoint();p.x=ev.clientX;p.y=ev.clientY;p=p.matrixTransform(m.inverse());var r=null,bd=1e9;
for(var i=0;i<D.d.length;i++){var d=Math.abs(D.d[i][0]-p.x);if(d<bd){bd=d;r=D.d[i]}}
if(cur&&cur!==svg)hide();tip=null;cur=svg;var l=svg.querySelector(".xhl");
if(!l){l=document.createElementNS("http://www.w3.org/2000/svg","line");l.setAttribute("class","xhl");l.setAttribute("y1",D.t);l.setAttribute("y2",D.b);svg.appendChild(l)}
l.setAttribute("x1",r[0]);l.setAttribute("x2",r[0]);l.style.display="";
B.textContent="";B.appendChild(el("b",null,r[1]));
for(var k=0;k<r[2].length;k++){if(r[2][k]==null)continue;var w=el("div","r "+(r[3][k]||""));var c=el("i");c.style.background=D.c[k];w.appendChild(c);
if(D.l[k])w.appendChild(el("span",null,D.l[k]));w.appendChild(el("span",null,r[2][k]));B.appendChild(w)}
for(var j=0;j<r[4].length;j++)B.appendChild(el("div","mk",r[4][j]));
B.style.display="block";var V=vp(),x=ev.pageX+14,y=ev.pageY+14,W=V.x+V.w,w=B.offsetWidth;
if(tp&&tp!=="mouse"){x=Math.max(V.x+4,Math.min(ev.pageX-w/2,W-w-4));y=ev.pageY-B.offsetHeight-32;if(y<V.y+4)y=ev.pageY+32}
else if(x+w>W-4)x=Math.max(V.x+4,ev.pageX-w-14);B.style.left=x+"px";B.style.top=y+"px"}
var S=document.querySelectorAll("svg[data-xh]");for(var i=0;i<S.length;i++)(function(s){
s.addEventListener("pointermove",function(e){tp=e.pointerType;show(s,e)});
s.addEventListener("pointerdown",function(e){tp=e.pointerType;if(tp!=="mouse")show(s,e)});
s.addEventListener("pointerleave",function(e){if(e.pointerType==="mouse")hide()});s.addEventListener("pointercancel",hide);
s.addEventListener("click",function(e){e.stopPropagation();show(s,e)})})(S[i]);
function tshow(t){hide();tip=t;var h=t.getAttribute("data-th"),P=t.getAttribute("data-tip").split("\\n");B.textContent="";if(h)B.appendChild(el("b",null,h));
for(var k=0;k<P.length;k++)B.appendChild(el("div","tx",P[k]));B.style.left="0px";B.style.display="block";
var V=vp(),r=t.getBoundingClientRect(),L=r.left+window.scrollX,T=r.top+window.scrollY,w=B.offsetWidth,bh=B.offsetHeight;
var x=Math.max(V.x+4,Math.min(L,V.x+V.w-w-4)),y=T+r.height+6;if(tp&&tp!=="mouse"){y=T-bh-8;if(y<V.y+4)y=T+r.height+8}
B.style.left=x+"px";B.style.top=y+"px"}
var Q=document.querySelectorAll("[data-tip]");for(var n=0;n<Q.length;n++)(function(t){
t.addEventListener("pointerenter",function(e){if(e.pointerType==="mouse"){tp="mouse";tshow(t)}});
t.addEventListener("pointerleave",function(e){if(e.pointerType==="mouse"&&tip===t)hide()});
t.addEventListener("pointerdown",function(e){tp=e.pointerType});
t.addEventListener("click",function(e){e.stopPropagation();if(tip===t&&tp!=="mouse")hide();else tshow(t)})})(Q[n]);
document.addEventListener("click",hide);window.addEventListener("scroll",function(){if((cur||tip)&&!matchMedia("(hover:hover)").matches)hide()},{passive:true})})();`;
// Fenster: Am Ende (contain in .dbody) und wenn es nichts zu scrollen gibt, darf die Seite dahinter nicht mitscrollen
function azDialog() {
  const d = document.createElement("dialog");
  d.addEventListener("wheel", (ev) => {
    if (ev.ctrlKey || Math.abs(ev.deltaX) > Math.abs(ev.deltaY)) return; // Zoomen, seitlich scrollen
    for (const e of ev.composedPath()) {
      if (e === d) break;
      if (e.nodeType === 1 && e.scrollHeight > e.clientHeight + 1 && /auto|scroll/.test(getComputedStyle(e).overflowY)) return;
    }
    ev.preventDefault();
  }, { passive: false });
  return d;
}
function azMorph(from, to) {
  for (const a of [...from.attributes]) if (!to.hasAttribute(a.name)) from.removeAttribute(a.name);
  for (const a of [...to.attributes]) if (from.getAttribute(a.name) !== a.value) from.setAttribute(a.name, a.value);
  if (from.nodeName === "HA-ICON") return;
  const fc = [...from.childNodes], tc = [...to.childNodes];
  for (let i = 0; i < tc.length; i++) {
    const f = fc[i], t = tc[i];
    if (!f) { from.appendChild(document.importNode(t, true)); continue; }
    if (f.nodeType !== t.nodeType || f.nodeName !== t.nodeName) { from.replaceChild(document.importNode(t, true), f); continue; }
    if (f.nodeType !== 1) { if (f.nodeValue !== t.nodeValue) f.nodeValue = t.nodeValue; continue; }
    azMorph(f, t);
  }
  for (let i = fc.length - 1; i >= tc.length; i--) from.removeChild(fc[i]);
}
/* Erklärungen antippen (ab 0.30.0, P7): Was sonst nur beim Überfahren mit der Maus erscheint (title), zeigt ein Tippen als
 * kleine Blase. Nur an Stellen ohne eigene Aktion (Kacheln, Hinweise). Die Blase liegt im Top-Layer (popover), damit kein
 * umgebender Container sie abschneidet; im Fenster (dialog) hängt sie im Fenster. Zu beim nächsten Tippen, Scrollen, nach 8 s. */
const AZ_TIP_SEL = ".k[title], .lg[title]"; // Skala-Beschriftung liegt im Modul (Tippen öffnet das Modul-Fenster)
let azTipCur = null;
function azTipHide() {
  const c = azTipCur; if (!c) return; azTipCur = null; clearTimeout(c.t);
  document.removeEventListener("click", c.weg, true); window.removeEventListener("scroll", c.weg2, true); window.removeEventListener("resize", c.weg2);
  try { if (c.b.matches(":popover-open")) c.b.hidePopover(); } catch (e) { /* ohne popover */ }
  c.b.remove();
}
function azTip(el) {
  const zu = azTipCur && azTipCur.el === el; azTipHide(); if (zu) return;
  const txt = el.getAttribute("title"); if (!txt) return;
  const host = el.closest("dialog") || el.getRootNode(), b = document.createElement("div");
  b.className = "aztip"; b.setAttribute("role", "tooltip"); b.textContent = txt;
  if (typeof b.showPopover === "function") b.setAttribute("popover", "manual");
  // sichtbarer Ausschnitt (visualViewport): am Handy kann die Seite breiter sein als der Bildschirm
  const vv = window.visualViewport, W = vv ? vv.width : window.innerWidth, X0 = vv ? vv.offsetLeft : 0, Y0 = vv ? vv.offsetTop : 0;
  b.style.maxWidth = `${Math.round(Math.min(320, W - 24))}px`;
  host.appendChild(b); try { if (b.showPopover) b.showPopover(); } catch (e) { /* dann fest positioniert ohne Top-Layer */ }
  const r = el.getBoundingClientRect(), w = b.offsetWidth, h = b.offsetHeight;
  let y = r.top - h - 8; if (y < Y0 + 8) y = r.bottom + 8;
  b.style.left = `${Math.round(Math.max(X0 + 8, Math.min(r.left + r.width / 2 - w / 2, X0 + W - w - 8)))}px`; b.style.top = `${Math.round(y)}px`;
  const c = { el, b, weg: (ev) => { if (!ev.composedPath().includes(el)) azTipHide(); }, weg2: () => azTipHide() };
  c.t = setTimeout(azTipHide, 8000); azTipCur = c;
  setTimeout(() => { if (azTipCur !== c) return; document.addEventListener("click", c.weg, true); window.addEventListener("scroll", c.weg2, { capture: true, passive: true }); window.addEventListener("resize", c.weg2); }, 0);
}
const AZ_TIP_CSS = `
.aztip { position: fixed; inset: auto; margin: 0; z-index: 9; box-sizing: border-box; width: max-content; max-width: 320px; padding: 8px 11px; border: 0; border-radius: 10px; background: var(--primary-text-color, #212121); color: var(--card-background-color, #fff); font-family: inherit; font-size: 13px; font-weight: 400; line-height: 1.35; text-align: left; white-space: pre-line; overflow-wrap: anywhere; box-shadow: 0 4px 14px rgba(0,0,0,.3); overflow: visible; }
@media (hover: none) { .k[title] > .kl::after, .lg[title]::after { content: " ⓘ"; opacity: .6; } }
.k[title], .lg[title] { cursor: help; }
`;
// Ausgleich: Hex-String der byd_hvs-Bibliothek (bytes.hex() in Leitungsreihenfolge) = 16-Bit-Worte, höchstes Byte zuerst.
// Wort w sind die Hexziffern 4w…4w+3 als Zahl; Bit b (niedrigstes zuerst) = Zelle 16·w + b + 1 – Zelle 1 steht im Text
// also rechts im ersten Wort. (Bis 0.26.0 las die Karte „links = Zelle 1“: je 16 Zellen gespiegelt.)
function azBalSet(hex) {
  const s = new Set();
  if (!hex || !/^[0-9a-f]+$/i.test(hex)) return s;
  for (let w = 0; w * 4 < hex.length; w++) {
    const v = parseInt(hex.slice(w * 4, w * 4 + 4).padEnd(4, "0"), 16);
    for (let b = 0; b < 16; b++) if (v & (1 << b)) s.add(w * 16 + b + 1);
  }
  return s;
}
// Tage im Tagesarchiv, die aus Logger-Dateien importiert sind (index.json: src ohne „ha“), haben den Ausgleich in der
// alten Schreibweise (Zeichen 0 = Zellen 1–4, höchstes Bit = niedrigste Zelle). Umrechnen: je 16 Bit die Reihenfolge umdrehen.
function azBalFlip(hex) {
  if (!hex || !/^[0-9a-f]+$/i.test(hex)) return hex || "";
  let out = "";
  for (let w = 0; w * 4 < hex.length; w++) {
    const v = parseInt(hex.slice(w * 4, w * 4 + 4).padEnd(4, "0"), 16);
    let r = 0;
    for (let b = 0; b < 16; b++) if (v & (1 << b)) r |= 1 << (15 - b);
    out += r.toString(16).padStart(4, "0");
  }
  return out;
}
// B-089 (0.36.0): Paket-Version. Die Lade-Datei des Pakets meldet sich in globalThis.HA_BYD_LOGGER (Version + eigene Adresse);
// fehlt sie (Karten einzeln eingebunden), gibt es weder Paket-Version noch Prüfung. Sonst wird die Lade-Datei einmal je Seite
// am Zwischenspeicher vorbei nachgeladen (cache: "reload" – das legt die neue Fassung zugleich in den Zwischenspeicher, so
// dass ein normales Neuladen genügt): Steht dort eine neuere Paket-Version, läuft in diesem Browser noch eine alte Fassung.
const azVerCmp = (a, b) => { const x = String(a).split(".").map(Number), y = String(b).split(".").map(Number); for (let i = 0; i < 3; i++) { const d = (x[i] || 0) - (y[i] || 0); if (d) return d; } return 0; };
const azPkg = () => { const L = globalThis.HA_BYD_LOGGER; return L && typeof L.paket === "string" && /^[0-9.]+$/.test(L.paket) ? L : null; };
let azStaleP = null, azLoaderTxt = ""; // azLoaderTxt: Text der Lade-Datei vom Server (B-110 liest daraus die ?v= der Karten)
function azStaleCheck() {
  const L = azPkg();
  if (!L || typeof L.url !== "string") return null;
  if (!azStaleP) {
    azStaleP = fetch(L.url, { cache: "reload" }).then((r) => (r.ok ? r.text() : "")).then((t) => {
      azLoaderTxt = t || "";
      const m = /HA_BYD_LOGGER\s*=\s*\{\s*paket:\s*"([0-9.]+)"/.exec(t);
      return m && azVerCmp(m[1], L.paket) > 0 ? { have: L.paket, server: m[1] } : null;
    }).catch(() => null);
  }
  return azStaleP;
}
const azMedian = (a) => { const s = [...a].sort((x, y) => x - y), n = s.length; return n ? (n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2) : null; };
// Tiefst-/Höchstwert je Zelle sammeln (Min/Max-Anzeige)
const azMmAcc = (map, id, cv) => { if (!Array.isArray(cv)) return; const e = map[id] || (map[id] = { lo: [], hi: [] }); cv.forEach((v, k) => { if (!(v > 1000)) return; if (!(e.lo[k] <= v)) e.lo[k] = v; if (!(e.hi[k] >= v)) e.hi[k] = v; }); };

class AkkuZellenCard extends HTMLElement {
  // Kartenauswahl: Gibt es den Kennzahl-Sensor „schwächste Zelle“ (Anleitung Schritt 5), kommt der Trend gleich mit
  static getStubConfig(hass) {
    const id = "sensor.akku_schwachste_zelle_abweichung";
    return hass && hass.states && hass.states[id] ? { trend: { entity: id, days: 90 } } : {};
  }
  // (0.33.0) Formular im Karten-Editor von HA (getConfigForm, ab HA 2024.11): die häufigen Einstellungen. Was nicht im
  // Formular steht (modules, towers, entities, bilanz, steuerung, …), bleibt beim Speichern unverändert erhalten. Werte, die
  // das Formular nicht zeigen kann (z. B. scale als Liste), schalten den Editor auf YAML um (assertConfig wirft).
  static getConfigForm() {
    const l = azPickLang(), T = (k) => azT(l, "ed." + k);
    const sel = (o) => ({ select: { mode: "dropdown", options: o.map(([value, k]) => ({ value, label: azT(l, k) })) } });
    const num = (min, max, step, unit) => ({ number: { min, max, step, mode: "box", ...(unit ? { unit_of_measurement: unit } : {}) } });
    const LANG = { de: "Deutsch", en: "English", it: "Italiano", fr: "Français", es: "Español", pt: "Português", cs: "Čeština", pl: "Polski",
      sl: "Slovenščina", hr: "Hrvatski", sk: "Slovenčina", nl: "Nederlands" };
    const OPT = { scale: ["auto", "day"], minmax: ["off", "today", "24h"], balancing_style: ["dots", "bars"], totals: ["energy", "bmu"],
      power_positive: ["discharge", "charge"], language: ["auto", ...Object.keys(LANG)] };
    const HELP = { title: "title_h", watch: "watch_h", balancing_style: "start_h", history_days: "history_h", prefix: "prefix_h", totals: "totals_h", balance_gain: "balance_gain_h", module_lag: "module_lag_h" };
    return {
      schema: [
        { name: "title", selector: { text: {} } },
        { name: "watch", selector: { text: { multiple: true } } },
        { name: "trend", type: "expandable", title: T("trend"), schema: [
          { name: "entity", selector: { entity: { domain: "sensor" } } },
          { name: "days", default: 90, selector: num(7, 3650, 1) },
        ] },
        { name: "", type: "grid", schema: [
          { name: "warn_mv", default: 60, selector: num(5, 1000, 5, "mV") },
          { name: "alarm_mv", default: 120, selector: num(5, 1000, 5, "mV") },
        ] },
        { name: "scale", selector: sel([["auto", "scale.auto"], ["day", "scale.day"]]) },
        { name: "minmax", selector: sel([["off", "mm.off"], ["today", "mm.today"], ["24h", "mm.24h"]]) },
        { name: "balancing_style", selector: sel([["dots", "bal.dots"], ["bars", "bal.bars"]]) },
        { name: "soc_estimate", default: true, selector: { boolean: {} } },
        { name: "balance_gain", default: true, selector: { boolean: {} } },
        { name: "module_lag", default: true, selector: { boolean: {} } },
        { name: "replay", default: true, selector: { boolean: {} } },
        { name: "info", default: true, selector: { boolean: {} } },
        { name: "paket", default: true, selector: { boolean: {} } },
        { name: "", type: "expandable", title: T("more"), schema: [
          { name: "language", selector: { select: { mode: "dropdown", options: [{ value: "auto", label: T("lang_auto") }, ...Object.entries(LANG).map(([value, label]) => ({ value, label }))] } } },
          { name: "totals", selector: sel([["energy", "ed.tot_energy"], ["bmu", "ed.tot_bmu"]]) },
          { name: "power_positive", selector: sel([["discharge", "ed.pw_discharge"], ["charge", "ed.pw_charge"]]) },
          { name: "history_days", default: 10, selector: num(1, 365, 1) },
          { name: "prefix", selector: { text: {} } },
        ] },
      ],
      computeLabel: (x) => (x.name ? T(x.name) : undefined),
      computeHelper: (x) => (HELP[x.name] ? T(HELP[x.name]) : undefined),
      assertConfig: (c) => {
        const bad = (k) => { throw new Error(azT(l, "ed.yaml", { key: k })); };
        for (const k of ["title", "prefix"]) if (c[k] != null && typeof c[k] !== "string") bad(k);
        if (c.watch != null && !(Array.isArray(c.watch) && c.watch.every((w) => typeof w === "string" || typeof w === "number"))) bad("watch");
        if (c.trend != null && !(typeof c.trend === "object" && !Array.isArray(c.trend))) bad("trend");
        for (const k of ["warn_mv", "alarm_mv", "history_days"]) if (c[k] != null && typeof c[k] !== "number") bad(k);
        for (const k of ["soc_estimate", "replay", "info", "paket", "balance_gain", "module_lag"]) if (c[k] != null && typeof c[k] !== "boolean") bad(k);
        for (const [k, o] of Object.entries(OPT)) if (c[k] != null && !o.includes(c[k])) bad(k);
      },
    };
  }
  constructor() { super(); this.attachShadow({ mode: "open" }); this._sig = ""; }
  setConfig(c) {
    c = c || {};
    if (c.modules != null && !Array.isArray(c.modules)) throw new Error("modules: Liste der Modul-Sensoren angeben (oder weglassen = automatisch)");
    if (c.towers != null && !Array.isArray(c.towers)) throw new Error("towers: Liste von { modules: […], balancing: … } angeben (oder weglassen = automatisch)");
    const p = String(c.prefix || "byd").replace(/^sensor\./, "");
    const def = { soc: "state_of_charge", soh: "state_of_health", power: "power", voltage: "battery_voltage", temp_min: "min_temperature",
      temp_max: "max_temperature", charge_total: "charge_total", discharge_total: "discharge_total", eta: "eta", error: "error_string",
      min_cell_no: "tower_1_voltage_min_cell_no", max_cell_no: "tower_1_voltage_max_cell_no" };
    const ent = {};
    for (const [k, v] of Object.entries(def)) ent[k] = `sensor.${p}_${v}`;
    this._config = { warn_mv: 60, alarm_mv: 120, watch: [], ...c, prefix: p, entities: { ...ent, ...(c.entities || {}) } };
    if (this._hass) this._lng = azLang(this._config, this._hass);
    this._totAt = 0; // Akku-Zähler mit der neuen Konfiguration neu laden
    this._sig = ""; this._draw();
  }
  set hass(h) {
    const first = !this._hass;
    this._hass = h;
    // Sprache erst mit hass bekannt: beim ersten Mal und bei Wechsel sofort neu zeichnen (vor hass gebaut = Deutsch)
    const lng = azLang(this._config, h), relang = lng !== this._lng;
    if (relang) { this._lng = lng; this._sig = ""; }
    this._loadTrend();
    this._loadTot();
    this._mmEnsure();
    if (this._dlg && this._dlg.open) this._detailHass();
    for (const k in this._pops || {}) { const P = this._pops[k]; if (P.d.open) P.el.hass = h; }
    // offene Fenster nur bei geänderten Werten neu zeichnen (sonst ruckelt der Mauszeiger, Auswahl/Scroll bleiben)
    if (this._idlg && this._idlg.open) { clearTimeout(this._iT); this._iT = setTimeout(() => { const g = JSON.stringify(this._infoData()); if (g !== this._iSig) this._renderInfo(); }, 800); }
    if (this._rdlg && this._rdlg.open) { clearTimeout(this._rT); this._rT = setTimeout(() => { if (JSON.stringify(this._retroData()) !== this._rSig) this._renderRetro(); }, 800); }
    if (this._bdlg && this._bdlg.open) {
      const lk = this._s(this._lgEnt("letzte_kalibrierung")), g = ["bmslog_intervall", "bmslog_naechster", "bmslog_zuletzt"].map((k) => { const x = this._s(this._lgEnt(k)); return x ? x.state : ""; }).join("|") + `|${!!(lk && lk.attributes && lk.attributes.liest_gerade)}`;
      if (g !== this._bSig) { this._bSig = g; clearTimeout(this._bT); this._bT = setTimeout(() => this._bmsRender(), 800); }
    }
    const now = Date.now();
    if (!first && !relang && this._drawAt && now - this._drawAt < 1500) { clearTimeout(this._pend); this._pend = setTimeout(() => this._draw(), 1500 - (now - this._drawAt)); return; }
    this._draw();
  }
  _t(key, vars) { return azT(this._lng || "de", key, vars); }
  // für innerHTML und Attribute: Text maskiert (Platzhalter roh übergeben)
  _e(key, vars) { return azEsc(this._t(key, vars)); }
  getCardSize() { return 12; }

  // Trend: Tagesminimum aus der Langzeitstatistik (stündlich neu laden)
  _loadTrend() {
    const tr = this._config.trend, h = this._hass;
    if (!tr || !tr.entity || !h || !h.callWS || this._trLoading) return;
    if (this._trAt && Date.now() - this._trAt < 3600e3) return;
    this._trLoading = true;
    const days = Number(tr.days) || 90, start = new Date(Date.now() - days * 86400e3);
    start.setHours(0, 0, 0, 0);
    h.callWS({ type: "recorder/statistics_during_period", start_time: start.toISOString(), period: "day", statistic_ids: [tr.entity], types: ["min"] })
      .then((r) => { this._tr = ((r && r[tr.entity]) || []).map((x) => ({ t: typeof x.start === "number" ? x.start : Date.parse(x.start), v: x.min })).filter((x) => x.v != null); })
      .catch((e) => { console.warn("[akku-zellen-card] Trend", e); this._tr = this._tr || []; })
      .finally(() => { this._trLoading = false; this._trAt = Date.now(); this._sig = ""; this._draw(); });
  }

  // Lebensdauer-Energie aus der Langzeitstatistik der Akku-Zähler (Energie-Einstellungen oder battery: { charge, discharge }),
  // stündlich neu. this._tot: undefined = lädt noch, null = keine Zähler (dann BMU), sonst { c, d, from } (kWh, Monatsbeginn)
  _loadTot() {
    const h = this._hass;
    if (this._config.totals === "bmu" || !h || !h.callWS || this._totBusy) return;
    if (this._totAt && Date.now() - this._totAt < 3600e3) return;
    this._totBusy = true;
    (async () => {
      const b = this._config.battery || {}, cin = b.charge ? [b.charge] : [], cout = b.discharge ? [b.discharge] : [];
      if (!cin.length || !cout.length) {
        const prefs = await h.callWS({ type: "energy/get_prefs" });
        for (const s of (prefs && prefs.energy_sources) || []) if (s.type === "battery") {
          if (!b.charge && s.stat_energy_to) cin.push(s.stat_energy_to);
          if (!b.discharge && s.stat_energy_from) cout.push(s.stat_energy_from);
        }
      }
      if (!cin.length || !cout.length) return null;
      const r = await h.callWS({ type: "recorder/statistics_during_period", start_time: "2015-01-01T00:00:00Z", period: "month",
        statistic_ids: [...new Set([...cin, ...cout])], types: ["change"], units: { energy: "kWh" } });
      const t = { c: 0, d: 0, from: null, ids: { cin, cout }, mon: new Map() }; // ids: auch für den Tageswert (B-034)
      for (const [k, list] of [["c", cin], ["d", cout]]) for (const id of list) for (const x of (r && r[id]) || []) {
        const v = Math.max(0, x.change || 0), s = typeof x.start === "number" ? x.start : Date.parse(x.start);
        t[k] += v;
        if (v > 0 && isFinite(s)) t.from = t.from == null ? s : Math.min(t.from, s);
        // je Monat (B-092): rein/raus für die Prüfung „mehr raus, als ein voller Akku hergibt“
        if (isFinite(s)) { const m = t.mon.get(s) || { s, c: 0, d: 0 }; m[k] += v; t.mon.set(s, m); }
      }
      return t.c > 0 && t.d > 0 ? t : null;
    })().then((t) => { this._tot = t; })
      .catch((e) => { console.warn("[akku-zellen-card] Akku-Zähler", e); if (this._tot === undefined) this._tot = null; })
      .finally(() => { this._totBusy = false; this._totAt = Date.now(); this._sig = ""; this._draw(); if (this._idlg && this._idlg.open) this._renderInfo(); });
  }
  // Was „rein / raus“ und „Wirkungsgrad“ zeigen: { c, d, eta, from, src: "energy" | "bmu" } oder { wait: true }, solange die
  // Akku-Zähler laden (ohne callWS oder mit totals: bmu sofort die BMU)
  _totals() {
    if (this._config.totals !== "bmu" && this._hass && this._hass.callWS) {
      if (this._tot === undefined) return { wait: true, src: "energy" };
      // over (B-090, 0.35.0): mehr raus als rein – dann kein Wirkungsgrad über 100 %, sondern „–“ und ein Hinweis.
      // "young": ein zu Beginn voller Akku erklärt das Mehr (raus − 97 % von rein ≤ Nennkapazität: mindestens 3 % Verlust),
      // gibt sich mit weiteren Ladungen. "bad": sonst – das kann nicht stimmen; meist fehlt ein Stück der Statistik oder ein
      // Zähler wurde gewechselt (meter: Zählerstand der Sensoren, wenn er brauchbar ist). Auch eine lange Statistik mit nur
      // wenig mehr raus als rein ist "bad" (bei 5000 kWh rein fehlen dann über 150 kWh Verlust).
      // months (B-092, 0.36.0): Monate, in denen mehr herauskam als hinein – um mehr als einen vollen Akku. Das geht in keinem
      // Monat (mehr als den Inhalt zu Monatsbeginn kann er nicht abgeben), auch wenn die Summe stimmig aussieht. Dann bleibt
      // der Wert stehen (gelb) und der Hinweis nennt die Monate; etaX = Wirkungsgrad ohne diese Monate (Schätzung).
      if (this._tot) {
        const T = this._tot, cap = this._nomKwh() || 30;
        const months = [...((T.mon && T.mon.values()) || [])].filter((m) => m.d - m.c > cap).sort((a, b) => a.s - b.s);
        let over = T.d <= T.c ? null : T.d - 0.97 * T.c > cap ? "bad" : "young";
        if (over === "young" && months.length) over = "bad";
        const xc = T.c - months.reduce((a, m) => a + m.c, 0), xd = T.d - months.reduce((a, m) => a + m.d, 0);
        return { c: T.c, d: T.d, eta: (100 * T.d) / T.c, from: T.from, src: "energy", over, months,
          etaX: months.length && xc > 0 && xd > 0 ? (100 * xd) / xc : null, meter: over === "bad" ? this._meter() : null };
      }
    }
    return { c: this._v("charge_total"), d: this._v("discharge_total"), eta: this._v("eta"), src: "bmu" };
  }
  // Zählerstand der Akku-Zähler (B-090): je ein Sensor für rein und raus, beide Lebensdauer-Zähler (total_increasing) in
  // Wh/kWh/MWh, plausibel (raus ≤ rein) und mindestens so groß wie die Summe der Statistik (sonst zählt er kürzer, etwa ein
  // Tageszähler) – sonst null.
  _meter() {
    const ids = this._tot && this._tot.ids, st = this._hass && this._hass.states;
    if (!ids || !st || ids.cin.length !== 1 || ids.cout.length !== 1) return null;
    const kwh = (id) => { const s = st[id], a = (s && s.attributes) || {}, v = s ? Number(s.state) : NaN, f = { Wh: 0.001, kWh: 1, MWh: 1000 }[a.unit_of_measurement];
      return a.state_class === "total_increasing" && f && isFinite(v) && v > 0 ? v * f : null; };
    const c = kwh(ids.cin[0]), d = kwh(ids.cout[0]);
    return c != null && d != null && d <= c && c >= this._tot.c ? { c, d, eta: (100 * d) / c } : null;
  }
  // Erklärung zu „mehr raus als rein“ (B-090) für Kachel-Tooltip und Info-Fenster (dort auch am Handy lesbar): Liste von Sätzen
  // full: alle Monate nennen (Akku-Info), sonst höchstens 6 (Tooltip der Kachel)
  _overTxt(TT, full = false) {
    const M = (TT && TT.months) || [];
    if (!TT || (!TT.over && !M.length)) return [];
    const a = { d: this._monY(TT.from), c: this._n(TT.c), o: this._n(TT.d) };
    if (TT.over === "young") return [this._t("kpi.eta_young_tip", a)];
    const lab = M.map((m) => this._monY(m.s)), list = full || lab.length <= 6 ? lab.join(", ") : `${lab.slice(0, 6).join(", ")} … (+${lab.length - 6})`;
    const mon = M.length ? [this._t("kpi.eta_months", { list })] : [];
    if (!TT.over) return [...mon, this._t("kpi.eta_months_ok", { eta: TT.etaX != null ? `${this._n(TT.etaX, 1)} %` : "–" })];
    return [this._t("kpi.eta_bad_tip", a), ...mon, ...(TT.meter ? [this._t("kpi.tot_meter", { c: this._n(TT.meter.c), o: this._n(TT.meter.d), eta: this._n(TT.meter.eta, 1) })] : [])];
  }
  // Tageswert für „rein / raus“ (B-034, 0.29.0): wie viel an einem Tag in den Akku ging und heraus kam – aus der Statistik
  // derselben Zähler wie die Summe (Energie-Einstellungen oder battery:, sonst die Zähler der BMU, wenn Home Assistant zu
  // ihnen Statistik führt). Heute: 5-Minuten-Werte ab Mitternacht, alle 5 min neu; ältere Tage: Stundenwerte, bleiben im
  // Speicher. Gibt es keine Statistik, bleibt die Kachel wie bisher (nur die Summe).
  _dayIds() {
    const c = this._config, e = c.entities;
    if (c.totals !== "bmu" && this._hass && this._hass.callWS) {
      if (this._tot === undefined) return null; // Akku-Zähler laden noch
      if (this._tot && this._tot.ids) return this._tot.ids;
    }
    return { cin: [e.charge_total], cout: [e.discharge_total] };
  }
  _loadDay(key) {
    const h = this._hass, ids = this._dayIds();
    if (!h || !h.callWS || !ids || !key) return;
    const sig = JSON.stringify(ids);
    if (this._daySig !== sig) { this._daySig = sig; this._days = new Map(); }
    const have = this._days.get(key);
    // ein Tag, der beim Laden schon vorbei war, gilt für immer; „heute“ 5 min (auch nach Mitternacht neu laden)
    if ((have && (have.full || Date.now() - have.at < 300e3)) || (this._dayBusy && this._dayBusy.has(key))) return;
    (this._dayBusy = this._dayBusy || new Set()).add(key);
    const a = new Date(key + "T00:00:00"), z = new Date(a), full = key < azDay(Date.now());
    z.setDate(z.getDate() + 1);
    h.callWS({ type: "recorder/statistics_during_period", start_time: a.toISOString(), ...(full ? { end_time: z.toISOString() } : {}),
      period: full ? "hour" : "5minute", statistic_ids: [...new Set([...ids.cin, ...ids.cout])], types: ["change"], units: { energy: "kWh" } })
      .then((r) => {
        // nur Zeilen mit „change“ zählen (Zähler ohne Summen-Statistik, z. B. state_class measurement, liefern keinen)
        let any = false; const t = { c: 0, d: 0 };
        for (const [k, list] of [["c", ids.cin], ["d", ids.cout]]) for (const id of list) for (const x of (r && r[id]) || []) if (typeof x.change === "number") { any = true; t[k] += Math.max(0, x.change); }
        return any ? t : null;
      }, (err) => { console.warn("[akku-zellen-card] Tageswert", err); return null; })
      .then((v) => { if (this._daySig === sig) this._days.set(key, { v, full, at: Date.now() }); })
      .finally(() => { this._dayBusy.delete(key); this._sig = ""; this._draw(); });
  }
  // Tag der Kachel: in der Wiedergabe der gewählte Tag, sonst heute; mit Beschriftung („heute“, „gestern“, „Sa 5.“)
  _dayShown() {
    const key = this._rp ? this._rp.day : azDay(Date.now());
    this._loadDay(key);
    const e = this._days && this._days.get(key);
    if (!e || !e.v) return null;
    const d = new Date(key + "T12:00:00"), y = new Date(); y.setDate(y.getDate() - 1);
    const lab = key === azDay(Date.now()) ? this._e("kpi.day_today") : key === azDay(y) ? this._e("kpi.day_yesterday")
      : this._deNames() ? `${AZ_WD[d.getDay()]} ${d.getDate()}.` : azEsc(this._dfmt(d.getTime(), { weekday: "short", day: "numeric" }));
    return { c: e.v.c, d: e.v.d, lab, long: this._rpLabel(d.getTime(), true) };
  }
  // Monat und Jahr kurz für „seit …“ – wie in der Akku-Bilanz („Nov 22“, Deutsch mit „Jän“)
  _monY(ts) {
    const d = new Date(ts);
    return this._deNames() ? `${AZ_MON[d.getMonth()].slice(0, 3)} ${String(d.getFullYear()).slice(2)}` : this._dfmt(ts, { month: "short", year: "2-digit" });
  }
  _trendHtml(D) {
    const tr = this._config.trend;
    if (!tr || !tr.entity) return "";
    const s = this._s(tr.entity), now = s && isFinite(parseFloat(s.state)) ? parseFloat(s.state) : null;
    const pts = (this._tr || []).slice();
    const today = new Date(); today.setHours(0, 0, 0, 0);
    if (now != null) { const last = pts[pts.length - 1]; if (!last || last.t < today.getTime()) pts.push({ t: today.getTime(), v: now }); else last.v = Math.min(last.v, now); }
    // in echter Pixelbreite zeichnen (kein Verzerren von Text und Punkten)
    const c = this._config, W = Math.max(260, Math.round((this.clientWidth || 640) - 56)), H = 70, padL = 34, padR = 6;
    if (pts.length < 2) return `<div class="tr"><div class="trh"><span>${this._e("trend.title_short")}</span><span>${now != null ? `${this._n(now)} mV` : ""}</span></div><div class="msg small">${this._e("trend.collecting")}</div></div>`;
    const vs = pts.map((p) => p.v), lo = Math.min(...vs, -c.alarm_mv) - 10, hi = Math.max(0, ...vs) + 5;
    const t0 = pts[0].t, t1 = pts[pts.length - 1].t;
    const X = (t) => padL + ((t - t0) / Math.max(1, t1 - t0)) * (W - padL - padR), Y = (v) => 4 + ((hi - v) / (hi - lo)) * (H - 8);
    const line = pts.map((p, i) => `${i ? "L" : "M"}${X(p.t).toFixed(1)},${Y(p.v).toFixed(1)}`).join("");
    const g = (v, cls) => `<line x1="${padL}" x2="${W - padR}" y1="${Y(v).toFixed(1)}" y2="${Y(v).toFixed(1)}" class="${cls}"/><text x="${padL - 4}" y="${(Y(v) + 3).toFixed(1)}" text-anchor="end">${v}</text>`;
    const fmt = (t) => new Date(t).toLocaleDateString(this._lang(), { day: "2-digit", month: "2-digit" });
    return `<div class="tr"><div class="trh"><span>${this._e("trend.title")}</span><span>${now != null ? this._e("trend.now", { v: this._n(now) }) : ""}</span></div>
      <svg viewBox="0 0 ${W} ${H + 12}" class="trs" style="height:${H + 12}px">
        ${g(0, "g0")}${g(-c.warn_mv, "gw")}${g(-c.alarm_mv, "ga")}
        <path d="${line}" class="tl"/>
        ${this._rp ? (() => { const d0 = new Date(this._rp.day + "T00:00:00").getTime(); return d0 >= t0 - 86400e3 && d0 <= t1 + 86400e3 ? `<line x1="${X(d0).toFixed(1)}" x2="${X(d0).toFixed(1)}" y1="2" y2="${H - 2}" class="rpm"/>` : ""; })() : ""}
        ${pts.map((p) => `<circle data-day="${azDay(p.t)}" cx="${X(p.t).toFixed(1)}" cy="${Y(p.v).toFixed(1)}" r="${this._rp && azDay(p.t) === this._rp.day ? 4 : 2.6}" class="${p.v <= -c.alarm_mv ? "pa" : p.v <= -c.warn_mv ? "pw" : "po"}"><title>${this._e("trend.point", { date: fmt(p.t), v: this._n(p.v) })}</title></circle>`).join("")}
        <text x="${padL}" y="${H + 10}" class="tx">${fmt(t0)}</text><text x="${W - padR}" y="${H + 10}" text-anchor="end" class="tx">${fmt(t1)}</text>
      </svg></div>`;
  }
  getGridOptions() { return { columns: "full", rows: "auto" }; }

  _lang() { return (this._hass && ((this._hass.locale && this._hass.locale.language) || this._hass.language)) || "de"; }
  _s(id) { return id && this._hass ? this._hass.states[id] : undefined; }
  _v(key) {
    const R = this._rpSample();
    if (R && key in AZ_RP_KEYS) { const v = R[AZ_RP_KEYS[key]]; return v == null || !isFinite(v) ? null : v; }
    const s = this._s(this._config.entities[key]); const v = s && !["unknown", "unavailable", ""].includes(s.state) ? parseFloat(s.state) : NaN; return isFinite(v) ? v : null;
  }
  _t2(key) { const s = this._s(this._config.entities[key]); return s && !["unknown", "unavailable"].includes(s.state) ? s.state : null; }
  _n(v, d = 0) { return v == null ? "–" : Number(v).toLocaleString(this._lang(), { minimumFractionDigits: d, maximumFractionDigits: d }).replace("-", "−"); }
  _balStyle() {
    if (this._bs) return this._bs;
    let v = null;
    try { v = localStorage.getItem("akku-zellen-card:bal"); } catch (e) { /* privat */ }
    return (this._bs = v === "bars" || v === "dots" ? v : this._config.balancing_style === "bars" ? "bars" : "dots");
  }
  _setBalStyle(v) {
    this._bs = v;
    try { localStorage.setItem("akku-zellen-card:bal", v); } catch (e) { /* egal */ }
    this._sig = ""; this._draw();
  }
  /* ---------- Skala der Zellbalken: Auto, Tag, feste Bereiche, Eigene (je Gerät gemerkt) ---------- */
  _scaleSel() {
    if (this._sc) return this._sc;
    let v = null;
    try { v = JSON.parse(localStorage.getItem("akku-zellen-card:scale") || "null"); } catch (e) { /* privat */ }
    if (!v || !["auto", "day", "work", "full", "custom"].includes(v.m)) {
      const c = this._config.scale;
      v = Array.isArray(c) && c.length === 2 && isFinite(c[0]) && isFinite(c[1]) ? { m: "custom", lo: Math.round(c[0] * 1000), hi: Math.round(c[1] * 1000) }
        : { m: c === "day" ? "day" : "auto" };
    }
    return (this._sc = v);
  }
  _setScale(o) {
    this._sc = { ...this._scaleSel(), ...o };
    try { localStorage.setItem("akku-zellen-card:scale", JSON.stringify(this._sc)); } catch (e) { /* egal */ }
    this._sig = ""; this._draw();
    if (this._dlg && this._dlg.open) this._renderDetail(true);
  }
  /* ---------- Min/Max je Zelle (wie BYD-Logger: rot bis Tiefstwert, gelb bis jetzt, grün bis Höchstwert) ---------- */
  _mmSel() {
    if (this._mms) return this._mms;
    let v = null;
    try { v = JSON.parse(localStorage.getItem("akku-zellen-card:mm") || "null"); } catch (e) { /* privat */ }
    if (!v || !["off", "today", "24h", "reset"].includes(v.m)) v = { m: ["today", "24h"].includes(this._config.minmax) ? this._config.minmax : "off" };
    return (this._mms = v);
  }
  _setMm(o) {
    this._mms = { ...this._mmSel(), ...o };
    if (this._mms.m === "reset" && !this._mms.from) this._mms.from = Date.now();
    try { localStorage.setItem("akku-zellen-card:mm", JSON.stringify(this._mms)); } catch (e) { /* egal */ }
    this._mmD = null; this._sig = ""; this._draw(); this._mmEnsure();
  }
  // Beginn des Zeitraums (ms) – höchstens so weit zurück, wie der HA-Verlauf reicht
  _mmFrom() {
    const s = this._mmSel(), hd = (Number(this._config.history_days) || 10) * 86400e3;
    if (s.m === "today") { const d = new Date(); d.setHours(0, 0, 0, 0); return d.getTime(); }
    if (s.m === "24h") return Date.now() - 24 * 3600e3;
    if (s.m === "reset") return Math.max(s.from || Date.now(), Date.now() - hd);
    return null;
  }
  // Tiefst-/Höchstwerte je Modul-ID { id: { lo: [], hi: [] } }: live aus dem HA-Verlauf plus laufende Werte, beim Abspielen aus dem ganzen Tag
  _mmMap(D, RP) {
    if (this._mmSel().m === "off") return null;
    if (RP && this._rp) {
      const r = this._rp;
      if (!r._mm) { r._mm = {}; for (const x of r.samples) for (const id in x.cv || {}) azMmAcc(r._mm, id, x.cv[id]); }
      return r._mm;
    }
    const d = this._mmD;
    if (!d) return null;
    for (const m of D.mods) if (m.ok) azMmAcc(d.map, m.id, m.cv);
    return d.map;
  }
  async _mmEnsure() {
    const s = this._mmSel(), h = this._hass;
    if (s.m === "off" || this._rp || !h || !h.callWS || this._mmLoading) return;
    const from = this._mmFrom(), key = s.m === "24h" ? "24h" : `${s.m}:${from}`, d = this._mmD;
    if (d && d.key === key && (s.m !== "24h" || Date.now() - d.at < 600e3)) return;
    this._mmLoading = true;
    try {
      const ids = this._layout().mods.map((x) => x.id).filter((id) => h.states && h.states[id]);
      const r = await h.callWS({ type: "history/history_during_period", start_time: new Date(from).toISOString(), end_time: new Date().toISOString(),
        entity_ids: ids, minimal_response: false, no_attributes: false, significant_changes_only: false }) || {};
      const map = {};
      for (const id of ids) for (const x of r[id] || []) { const a = x.a || {}; if (Array.isArray(a.cell_voltages)) azMmAcc(map, id, a.cell_voltages.map(Number)); }
      this._mmD = { key, at: Date.now(), map };
    } catch (e) { console.warn("[akku-zellen-card] Min/Max", e); this._mmD = { key, at: Date.now(), map: {} }; }
    finally { this._mmLoading = false; this._sig = ""; this._draw(); if (this._dlg && this._dlg.open && !this._rp) this._renderDetail(false); }
  }
  _mmLabel(RP) {
    const s = this._mmSel();
    if (RP) return this._t("mm.p_replay");
    if (!this._mmD || this._mmLoading) return this._t("mm.loading");
    if (s.m === "today") return this._t("mm.p_today");
    if (s.m === "24h") return this._t("mm.p_24h");
    const f = this._mmFrom();
    return this._t("mm.p_reset", { when: `${new Date(f).toLocaleDateString(this._lang(), { day: "2-digit", month: "2-digit" })} ${new Date(f).toLocaleTimeString(this._lang(), { hour: "2-digit", minute: "2-digit" })}` });
  }
  // fester Bereich [lo, hi] in mV oder null (= Auto)
  _scaleRange() {
    const s = this._scaleSel(), cl = (v) => Math.max(AZ_SC_MIN, Math.min(AZ_SC_MAX, Math.round(v / 10) * 10));
    if (AZ_SCALES[s.m]) return AZ_SCALES[s.m];
    if (s.m === "custom") { const lo = cl(s.lo != null ? s.lo : 3000); let hi = cl(s.hi != null ? s.hi : 3500); if (hi - lo < 50) hi = Math.min(AZ_SC_MAX, lo + 50); return [Math.min(lo, hi - 50), hi]; }
    if (s.m === "day") return this._dayRange();
    return null;
  }
  // Tag: tiefste/höchste Zelle des abgespielten Tages (ohne Wiedergabe wie Auto)
  _dayRange() {
    const r = this._rp;
    if (!r || !r.samples || !r.samples.length) return null;
    if (r._rng !== undefined) return r._rng;
    let a = Infinity, b = -Infinity;
    for (const x of r.samples) for (const k in x.cv || {}) for (const v of x.cv[k] || []) if (v > 1000) { if (v < a) a = v; if (v > b) b = v; }
    return (r._rng = isFinite(a) ? [Math.floor((a - 20) / 10) * 10, Math.ceil((b + 20) / 10) * 10] : null);
  }
  // Hilfslinien (mV) für feste Skalen
  _guides() {
    const g = this._config.guides;
    if (g === false) return [];
    const out = (Array.isArray(g) ? g : [2.8]).filter((v) => isFinite(v)).map((v) => ({ v: Math.round(v * 1000), cls: v < 3 ? "gw" : "go", t: `${this._n(v, 2)} V` }));
    if (!Array.isArray(g)) {
      const b = this._s("input_number.akku_bremse_start"), v = b ? parseFloat(b.state) : NaN;
      if (isFinite(v)) out.push({ v: Math.round(v * 1000), cls: "go", t: this._t("guide.brake", { v: this._n(v, 3) }) });
      if (out[0]) out[0].t = this._t("guide.warn", { v: this._n(out[0].v / 1000, 2) });
    }
    return out;
  }
  _scaleLabel() {
    const s = this._scaleSel(), R = this._scaleRange(), V = (mv) => this._n(mv / 1000, 2);
    if (s.m === "auto") return this._t("scale.auto");
    if (s.m === "day") return R ? this._t("scale.day_range", { lo: V(R[0]), hi: V(R[1]) }) : this._t("scale.day");
    return `${V(R[0])}–${V(R[1])} V`;
  }
  _scaleHtml() {
    return `<button class="pollb scb${this._scOpen ? " on" : ""}" data-scale-open aria-expanded="${!!this._scOpen}" title="${this._e("scale.title")}">${this._e("scale.btn", { label: this._scaleLabel() })}</button>`;
  }
  _scalePanelHtml() {
    if (!this._scOpen) return "";
    const s = this._scaleSel(), R = this._scaleRange(), V = (mv) => this._n(mv / 1000, 2);
    const chip = (m, l) => `<button data-scale="${m}" aria-pressed="${s.m === m}">${l}</button>`;
    const hint = this._e(s.m === "auto" ? "scale.hint_auto" : s.m === "day" ? (R ? "scale.hint_day" : "scale.hint_day_wait") : "scale.hint_fixed");
    const lo = s.m === "custom" && R ? R[0] : 3000, hi = s.m === "custom" && R ? R[1] : 3500;
    const dual = s.m === "custom" ? `<span class="scd"><input type="range" class="scr" data-sc="lo" min="${AZ_SC_MIN}" max="${AZ_SC_MAX}" step="10" value="${lo}" aria-label="${this._e("scale.lo")}">
        <input type="range" class="scr" data-sc="hi" min="${AZ_SC_MIN}" max="${AZ_SC_MAX}" step="10" value="${hi}" aria-label="${this._e("scale.hi")}"></span>
        <span class="pm">${V(lo)} – ${V(hi)} V</span>` : "";
    const fx = (m) => `${V(AZ_SCALES[m][0])}–${V(AZ_SCALES[m][1])} V`; // Zahlen in der Zahlensprache von HA
    const ms = this._mmSel(), mc = (m, l) => `<button data-mm="${m}" aria-pressed="${ms.m === m}">${l}</button>`;
    return `<div class="pollp scp"><span class="pl">${this._e("scale.title")}</span>
      <span class="seg">${chip("auto", this._e("scale.auto"))}${chip("day", this._e("scale.day"))}${chip("work", fx("work"))}${chip("full", fx("full"))}${chip("custom", this._e("scale.custom"))}</span>
      ${dual}<span class="ph">${hint}</span>
      <span class="pl">${this._e("mm.title")}</span>
      <span class="seg">${mc("off", this._e("mm.off"))}${mc("today", this._e("mm.today"))}${mc("24h", this._e("mm.24h"))}${mc("reset", this._e("mm.reset"))}</span>
      ${ms.m === "reset" ? `<button class="mmr" data-mm-reset>${this._e("mm.reset_btn")}</button>` : ""}<span class="ph">${this._e("mm.hint")}</span></div>`;
  }
  /* ---------- Modul-SOC: BMS-Wert und Schätzung aus der Ruhespannung ---------- */
  // BMS-SOC eines Turms: live sensor.<prefix>_tower_<t>_soc_diagnosis (sonst Gesamt-SOC); in der Wiedergabe der Wert des
  // Turms, wenn der Tag ihn hat (ab 0.31.0 aus dem HA-Verlauf, R.ts), sonst der Gesamt-SOC
  _towerSoc(t, R) {
    if (R) { const v = R.ts && R.ts[t]; return v != null && isFinite(v) ? Number(v) : R.soc != null && isFinite(R.soc) ? Number(R.soc) : null; }
    const s = this._s(`sensor.${this._config.prefix || "byd"}_tower_${t}_soc_diagnosis`), v = s ? parseFloat(s.state) : NaN;
    return isFinite(v) ? v : this._v("soc");
  }
  // B-064 (0.31.0): Linkspannung eines Turms in V (sensor.<prefix>_tower_<t>_output_voltage; Wiedergabe: R.ul), sonst null
  _towerLink(t, R) {
    if (R) { const v = R.ul && R.ul[t]; return v != null && isFinite(v) ? Number(v) : null; }
    const s = this._s(`sensor.${this._config.prefix || "byd"}_tower_${t}_output_voltage`), v = s ? parseFloat(s.state) : NaN;
    return isFinite(v) ? v : null;
  }
  // getrennt: Link fast ohne Spannung, während ein anderer Turm Spannung am Link hat. Bei einem Turm (oder alle ohne
  // Spannung) nie – dort steht der Link auch in Ruhe bei leerem Akku auf 0 V.
  _towerCut(t, R, towers) {
    const u = this._towerLink(t, R);
    if (u == null || u >= AZ_LINK_MIN || towers.length < 2) return false;
    return towers.some((x) => x.t !== t && (this._towerLink(x.t, R) || 0) >= AZ_LINK_MIN);
  }
  // Ruhe = seit mindestens 10 min |Leistung| < 60 W. true/false, null = nicht erkennbar
  _rest(R) {
    if (R) {
      const S = (this._rp && this._rp.samples) || [];
      let first = null;
      for (let i = S.length - 1; i >= 0; i--) {
        const x = S[i];
        if (x.t > R.t) continue;
        if (x.t < R.t - 600e3) break;
        if (x.p == null || !isFinite(x.p) || Math.abs(x.p) >= 60) return false;
        first = x.t;
      }
      return first != null && first <= R.t - 480e3 ? true : null;
    }
    const s = this._s(this._config.entities.power), p = s ? parseFloat(s.state) : NaN;
    if (!isFinite(p)) return null;
    return Math.abs(p) < 60 && Date.now() - Date.parse(s.last_changed) >= 600e3;
  }
  // B-095 (ab 0.38.0, experimentell): Sensor „Ausgleich aufgeholt“ der Begleit-Integration (ab 1.2.0, standardmäßig
  // deaktiviert): je Modul, wie viel der Ausgleich es gegenüber dem Median seines Turms verschoben hat (Ah, 7/30/90 Tage).
  // null, wenn ausgeblendet (balance_gain: false), der Sensor fehlt bzw. deaktiviert ist oder es für Turm t / Modul m
  // keinen Wert gibt – dann bleibt der Modulkasten wie bisher.
  _bgain(t, m) {
    if (this._config.balance_gain === false) return null;
    const s = this._s(this._lgEnt("ausgleich_aufgeholt")), A = s && s.attributes;
    if (!A || s.state === "unavailable" || s.state === "unknown") return null;
    const g = (n) => { const r = A[`module_ah_${n}`], v = Array.isArray(r) && Array.isArray(r[t - 1]) ? r[t - 1][m - 1] : null; return typeof v === "number" && isFinite(v) ? v : null; };
    const v30 = g(30);
    if (v30 == null) return null;
    const d = A.tage_30, d30 = Array.isArray(d) && typeof d[t - 1] === "number" ? d[t - 1] : null;
    return { v7: g(7), v30, v90: g(90), d30, bis: typeof A.bis === "string" ? A.bis : null, ma: typeof A.strom_ma === "number" ? A.strom_ma : 66 };
  }
  // ±0 unter 0,05 Ah, sonst mit Vorzeichen und einer Stelle (+ = aufgeholt)
  _bgainVal(v) { return Math.abs(v) < 0.05 ? "±0 Ah" : `${v > 0 ? "+" : ""}${this._n(v, 1)} Ah`; }
  _bgainTip(g) {
    const bis = g.bis && /^\d{4}-\d\d-\d\d$/.test(g.bis) ? new Date(`${g.bis}T12:00:00`).toLocaleDateString(this._lang(), { day: "2-digit", month: "2-digit" }) : "–";
    return this._t("mg.tip", { v30: this._bgainVal(g.v30), v7: g.v7 != null ? this._bgainVal(g.v7) : "–", v90: g.v90 != null ? this._bgainVal(g.v90) : "–",
      d: g.d30 != null ? g.d30 : "–", ma: this._n(g.ma), bis });
  }
  // B-096 (ab 0.39.0, experimentell): Sensor „Rückstand je Modul“ der Begleit-Integration (ab 1.3.0, ab Werk deaktiviert):
  // je Modul der Rückstand gegen den Median der Module des Turms (Ah, + = weniger geladen), Spanne und Status (lernt,
  // wartet, gemessen, gerechnet, zu_alt, unbekannt). null, wenn ausgeblendet (module_lag: false), der Sensor fehlt bzw.
  // deaktiviert ist. Ab 0.39.1 (B-097): Ist der Sensor aktiv, aber ohne Ergebnis für Turm t / Modul m (erster Lauf steht
  // aus, rechnet gerade, Fehler, Turm übersprungen), kommt st "kein" mit Grund – vorher stand dann gar nichts da. Die
  // Listen der Attribute folgen ab Integration 1.3.1 der Liste `tuerme` (fehlt einem Turm das Ergebnis, rutschen die
  // übrigen nach vorn); ohne sie wie bisher Turm t an Stelle t − 1.
  _mlag(t, m) {
    if (this._config.module_lag === false) return null;
    const s = this._s(this._lgEnt("modul_rueckstand")), A = s && s.attributes;
    if (!A || s.state === "unavailable") return null;
    const i = Array.isArray(A.tuerme) ? A.tuerme.indexOf(t) : t - 1;
    const at = (k) => { const r = A[k], row = Array.isArray(r) && i >= 0 ? r[i] : null; return Array.isArray(row) ? row[m - 1] : undefined; };
    const tw = (k) => (Array.isArray(A[k]) && i >= 0 ? A[k][i] : undefined);
    const st = at("status");
    if (typeof st !== "string") return this._mlagNone(A, t);
    const num = (v) => (typeof v === "number" && isFinite(v) ? v : null);
    const gem = at("gemessen_am"), lm = tw("letzte_messung");
    return { st, ah: num(at("rueckstand_ah")), sp: num(at("spanne_ah")), mw: num(at("messwert_ah")),
      gem: typeof gem === "string" && isFinite(Date.parse(gem)) ? Date.parse(gem) : null, ahz: num(tw("ah_zelle")),
      n: num(tw("widerstand_spruenge")), nmin: num(A.widerstand_min) || 100, grund: tw("grund") || null,
      amax: num(A.strom_max_a) || 6, strom: lm && typeof lm === "object" ? num(lm.strom_a) : null };
  }
  // B-097: kein Ergebnis – warum (Reihenfolge: was gerade gilt zuerst)
  _mlagNone(A, t) {
    const ll = typeof A.letzter_lauf === "string" && isFinite(Date.parse(A.letzter_lauf)) ? Date.parse(A.letzter_lauf) : null;
    const ohne = A.ohne_ergebnis && typeof A.ohne_ergebnis === "object" ? A.ohne_ergebnis[String(t)] : null;
    const why = A.rechnet === true ? "run" : typeof A.fehler === "string" && A.fehler ? "err" : ll == null ? "first"
      : A.hinweis === "keine_module" ? "nomod" : ohne === "keine_zellen" ? "nocell" : "none";
    return { st: "kein", why, ll, f: why === "err" ? A.fehler : null, t };
  }
  _mlagDay(ms) { return ms == null ? "–" : new Date(ms).toLocaleDateString(this._lang(), { day: "2-digit", month: "2-digit" }); }
  _mlagNum(x) { return x.ah != null && (x.st === "gemessen" || x.st === "gerechnet"); }
  // Wert im Kasten: „1,0 Ah“ (± klein dahinter), innerhalb der Spanne „gleichauf“, sonst der Status kurz
  _mlagVal(x) {
    if (this._mlagNum(x)) {
      if (x.sp != null && Math.abs(x.ah) <= x.sp) return this._e("ml.even");
      return `${this._n(x.ah, 1)} Ah${x.sp != null ? ` <small class="mgp">±${this._n(x.sp, 1)}</small>` : ""}`;
    }
    if (x.st === "kein") return `<small class="mgp">${this._e({ run: "ml.run", err: "ml.err", nomod: "ml.nodata", nocell: "ml.nodata" }[x.why] || "ml.none")}</small>`;
    if (x.st === "lernt") return `<small class="mgp">${this._e("ml.learn", { n: x.n != null ? Math.min(x.n, x.nmin) : 0, min: x.nmin })}</small>`;
    return `<small class="mgp">${this._e({ wartet: "ml.wait", zu_alt: "ml.old", unbekannt: "ml.unk" }[x.st] || "ml.unk")}</small>`;
  }
  _mlagTip(x) {
    let t = this._t("ml.tip") + " ";
    if (x.st === "kein") {
      const d = x.ll == null ? "–" : new Date(x.ll).toLocaleString(this._lang(), { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
      return t + this._t(`ml.tip_${x.why}`, { d, f: x.f || "–", t: x.t });
    }
    const a = this._n(x.amax), d = this._mlagDay(x.gem);
    if (this._mlagNum(x)) {
      const p = x.ahz ? Math.round(Math.abs(x.ah) / x.ahz * 100) : null;
      t += this._t("ml.tip_val", { v: `${this._n(x.ah, 2)} Ah`, p: p != null ? p : "–", sp: x.sp != null ? this._n(x.sp, 1) : "–" }) + " ";
      t += x.st === "gemessen" ? this._t("ml.tip_meas", { d, a: x.strom != null ? this._n(x.strom, 1) : "–" })
        : this._t("ml.tip_calc", { d, mw: x.mw != null ? `${this._n(x.mw, 2)} Ah` : "–" });
      return t;
    }
    if (x.st === "lernt") t += this._t("ml.tip_learn", { n: x.n != null ? Math.min(x.n, x.nmin) : 0, min: x.nmin, a });
    else if (x.st === "wartet") t += this._t("ml.tip_wait", { n: x.n != null ? x.n : "–", a });
    else if (x.st === "zu_alt") t += this._t("ml.tip_old", { d, a });
    else t += this._t("ml.tip_unk");
    if ((x.st === "wartet" || x.st === "zu_alt") && (x.grund === "strom" || x.grund === "zellen")) t += " " + this._t(`ml.why_${x.grund}`, { a });
    return t;
  }
  // Schätzung: BMS-SOC + (Modul-Ø − Median) ÷ Steigung der Ruhekennlinie; nur in Ruhe und an den Enden
  _socEst(soc, mavg, med, rest) {
    if (this._config.soc_estimate === false) return { v: null, why: "" };
    if (soc == null || !isFinite(mavg) || !isFinite(med)) return { v: null, why: this._t("no_data") };
    if (rest === false) return { v: null, why: this._t("est.rest_only") };
    if (rest == null) return { v: null, why: this._t("est.rest_unknown") };
    const k = AZ_SOC_SLOPE(soc);
    if (!k) return { v: null, why: this._t("est.flat") };
    const d = mavg - med, v = Math.max(0, Math.min(100, soc + d / k));
    return { v, why: this._t("est.calc", { soc: this._n(soc), sign: d >= 0 ? "+" : "−", d: this._n(Math.abs(d)), k }) };
  }
  /* ---------- Abfrageintervall: über die Begleit-Integration byd_hvs_logger (ändert nichts an byd_hvs) ---------- */
  _isAdmin() { return !!(this._hass && this._hass.user && this._hass.user.is_admin); }
  // Begleit-Integration geladen?
  _hasLogger() { return !!this._lgDom(); }
  // Domain der geladenen Begleit-Integration (byd_hvs_logger, in 2.0 fronius_battery_manager) oder null
  _lgDom() { return azLgDom(this._hass); }
  // Hinweis für Admins im Fenster „Akku-Info“, wenn die Begleit-Integration nicht geladen ist (nicht installiert, kein Neustart
  // oder nicht unter Geräte & Dienste hinzugefügt) – sonst sucht man BMS-Log, Verlauf und ältere Tage vergeblich
  _noLoggerHtml() {
    if (this._hasLogger() || !this._isAdmin() || !(this._hass && this._hass.config && Array.isArray(this._hass.config.components))) return "";
    return `<p class="inolog">${this._e("info.no_logger")} ${this._guideLink("3-karten-installieren", "3-install-the-cards")}</p>`;
  }
  // Link auf einen Abschnitt der Anleitung (deutsch) bzw. des Guide (alle anderen Sprachen)
  _guideLink(de, en) {
    const url = `https://github.com/jdeixi/ha-byd-hvs-hvm-logger/blob/main/docs/${this._lng === "de" ? `anleitung.md#${de}` : `guide.md#${en}`}`;
    return `<a href="${url}" target="_blank" rel="noopener">${this._e("info.no_logger_link")}</a>`;
  }
  // Link in Home Assistant auf die Seite von byd_hvs (Optionen, Entitäten) – derselbe Weg wie die My-Links: /_my_redirect/<Ziel>
  _bydLink() { return this._isAdmin() ? `<a href="/_my_redirect/integration?domain=byd_hvs">${this._e("msg.open_byd")}</a> · ` : ""; }
  // Keine Zelldaten: sagen, was fehlt (ab 0.26.0), statt nur zu fragen. Nur bei der automatischen Suche – mit eigenen
  // modules/towers bleibt der allgemeine Text. Eine Anweisung gibt es nur, wenn die Sensoren wirklich fehlen; sind sie da und
  // liefern nichts (Start von HA, Akku nicht erreichbar), steht das da.
  _noCellsHtml() {
    const c = this._config, p = c.prefix || "byd", S = (this._hass && this._hass.states) || {}, id = `sensor.${p}_tower_1_module_1`;
    if (c.modules || c.towers) return this._e("msg.no_cells");
    if (Object.keys(S).some((k) => k.startsWith(`sensor.${p}_tower_`) && /_module_\d+$/.test(k))) return this._e("msg.silent");
    const comps = this._hass && this._hass.config && Array.isArray(this._hass.config.components) ? this._hass.config.components : null;
    if (!comps) return this._e("msg.no_cells") + this._e("msg.expected", { id });
    const guide = this._guideLink("2-integration-byd_hvs-einrichten", "2-set-up-the-byd_hvs-integration");
    if (!comps.includes("byd_hvs")) return `${this._e("msg.no_byd")} ${guide}`;
    return `${this._e("msg.no_modules", { id })} ${this._bydLink()}${guide}`;
  }
  // Hinweis für Admins im Fenster „Akku-Info“: Der Sensor „Balancing Status“ fehlt (bei byd_hvs ab Werk deaktiviert). Ist er da
  // und liefert gerade nichts, kommt kein Hinweis.
  _noBalHtml() {
    if (!this._isAdmin()) return "";
    const D = this._data(), S = (this._hass && this._hass.states) || {};
    if (!D.all.length) return "";
    const miss = D.towers.map((t) => t.balancing).filter((id) => id && !S[id]);
    if (!miss.length) return "";
    return `<p class="inolog">${this._e("info.no_bal", { id: miss[0] })} ${this._bydLink()}${this._guideLink("2-integration-byd_hvs-einrichten", "2-set-up-the-byd_hvs-integration")}</p>`;
  }
  // weitere Hinweise im Fenster „Akku-Info“ (die neue Ansicht ergänzt hier die Akku-Steuerung)
  _moreHintsHtml() { return ""; }
  // Entität der Begleit-Integration über ihren Übersetzungsschlüssel (Entitäten-Registry des Frontends)
  _lgEnt(key) {
    const h = this._hass, d = this._lgDom() || AZ_LOGGER, E = h && h.entities ? Object.values(h.entities).find((e) => e.platform === d && e.translation_key === key) : null;
    return E ? E.entity_id : null;
  }
  // ihre Zahl-Entität „Abfrageintervall“ (sonst über den Namen)
  _pollEnt() {
    const h = this._hass;
    if (!h) return null;
    return this._lgEnt("abfrageintervall")
      || Object.keys(h.states || {}).find((id) => /^number\.(byd_hvs_hvm_logger|fronius_battery_manager)_(abfrageintervall|polling_interval)$/.test(id)) || null;
  }
  _pollCur() { const id = this._pollEnt(), st = id && this._s(id), v = st ? Math.round(parseFloat(st.state)) : NaN; return isFinite(v) ? v : null; }
  _pollHtml() {
    if (!this._isAdmin()) return "";
    const cur = this._pollCur();
    return `<button class="pollb${this._pollOpen ? " on" : ""}" data-poll-open aria-expanded="${!!this._pollOpen}">${cur ? this._e("poll.btn_cur", { s: cur }) : this._e("poll.btn")}</button>`;
  }
  _pollPanelHtml() {
    if (!this._pollOpen || !this._isAdmin()) return "";
    const ent = this._pollEnt();
    // ohne Begleit-Integration: nur der Weg zu den Optionen von byd_hvs (die Karte ändert keine fremden Einstellungen)
    if (!ent) return `<div class="pollp"><span class="pl">${this._e("poll.label")}</span><span class="pm">${this._e("poll.no_logger")}</span>
      <button class="pollb" data-poll-opts>${this._e("poll.open_opts")}</button></div>`;
    const c = this._config, min = Math.max(10, Number(c.poll_min) || 10), cur = this._pollCur();
    const opts = Array.isArray(c.poll_options) && c.poll_options.length ? c.poll_options : [10, 15, 20, 30, 45, 60];
    const btns = [`<button data-poll="0" aria-pressed="${cur === 0}">${this._e("poll.off")}</button>`]
      .concat(opts.map((v) => `<button data-poll="${v}" ${v < min ? `disabled title="${this._e("poll.min_tip", { min })}"` : ""} aria-pressed="${cur === v}">${v} s</button>`)).join("");
    const msg = this._pollBusy ? this._e("poll.busy") : cur ? this._e("poll.cur", { s: cur }) : this._e("poll.cur_off");
    return `<div class="pollp"><span class="pl">${this._e("poll.label")}</span><span class="seg">${btns}</span>
      <span class="pm">${msg}</span>
      <span class="ph">${this._e("poll.hint", { min })}</span></div>`;
  }
  _togglePoll() { this._pollOpen = !this._pollOpen; this._sig = ""; this._draw(); }
  async _setPoll(v) {
    const ent = this._pollEnt();
    if (!ent || this._pollBusy || !this._isAdmin()) return;
    this._pollBusy = true; this._sig = ""; this._draw();
    try { await this._hass.callService("number", "set_value", { entity_id: ent, value: v }); }
    catch (e) { console.warn("[akku-zellen-card] Abfrage", e); }
    finally { this._pollBusy = false; this._sig = ""; this._draw(); }
  }
  // Seite der Integration byd_hvs öffnen (dort lässt sich ihr eigenes Intervall einstellen)
  _pollOpenOpts() {
    history.pushState(null, "", "/config/integrations/integration/byd_hvs");
    window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
  }
  // Zellname aus Turm t und Zellnummer n im Turm: „M1.15“, bei mehreren Türmen „T2.M1.15“
  _cellName(t, n) {
    const per = this._per || 1, m = Math.floor((n - 1) / per) + 1, p = ((n - 1) % per) + 1;
    return `${this._multi ? `T${t}.` : ""}M${m}.${p}`;
  }
  _modName(x) { return this._multi ? this._t("mod.name_tower", { t: x.t, m: x.m }) : this._t("mod.name", { m: x.m }); }

  // Aufbau: Türme mit ihren Modul-Sensoren – aus towers, aus modules (= 1 Turm) oder automatisch aus den Zuständen
  _layout() {
    const c = this._config, S = (this._hass && this._hass.states) || {}, p = c.prefix || "byd";
    let towers;
    if (Array.isArray(c.towers) && c.towers.length) {
      towers = c.towers.map((x, i) => ({ t: i + 1, modules: (x && Array.isArray(x.modules) ? x.modules : []).filter(Boolean), balancing: (x && x.balancing) || null }));
    } else if (Array.isArray(c.modules) && c.modules.length) {
      towers = [{ t: 1, modules: c.modules.filter(Boolean), balancing: c.balancing || null }];
    } else {
      // automatisch: sensor.<p>_tower_<t>_module_<m>; byd_towers / byd_modules (Module je Turm) nur als Hinweis
      const num = (id) => { const s = S[id], v = s ? parseInt(s.state, 10) : NaN; return isFinite(v) && v > 0 ? v : 0; };
      const hintT = num(`sensor.${p}_towers`), hintM = num(`sensor.${p}_modules`);
      const mid = (t, m) => `sensor.${p}_tower_${t}_module_${m}`;
      towers = [];
      for (let t = 1; t <= 8; t++) {
        let found = 0;
        for (let m = 1; m <= 16; m++) if (S[mid(t, m)]) found = m;
        if (!found && t > hintT) continue;
        const n = Math.max(found, hintM);
        if (!n) continue;
        towers.push({ t, modules: Array.from({ length: n }, (_, k) => mid(t, k + 1)), balancing: `sensor.${p}_tower_${t}_balancing_status` });
      }
    }
    towers = towers.filter((x) => x.modules.length);
    const mods = [];
    for (const x of towers) x.modules.forEach((id, k) => mods.push({ id, t: x.t, m: k + 1, gi: mods.length + 1 }));
    return { towers, mods };
  }
  _autoTitle(L) {
    const p = this._config.prefix || "byd", s = this._s(`sensor.${p}_battery_type`);
    const typ = s && /^[A-Z]{3}$/.test(s.state) ? s.state : null;
    if (!typ) return this._t("title");
    const kwh = AZ_KWH[typ] ? AZ_KWH[typ] * L.mods.length : null;
    return `BYD ${typ}${kwh ? ` ${this._n(kwh, 1)} kWh` : ""}${L.towers.length > 1 ? ` · ${this._t("title.towers", { n: L.towers.length })}` : ""}`;
  }
  // beobachtete Zellen → [{t, n, key}]
  _watchList() {
    const per = this._per || 1, out = [];
    for (const w of this._config.watch || []) {
      let t = 1, n = null;
      if (typeof w === "number") n = w;
      else {
        const r = /^\s*(?:T(\d+)\.)?(?:M(\d+)\.)?(\d+)\s*$/i.exec(String(w));
        if (r) { t = r[1] ? Number(r[1]) : 1; n = r[2] ? (Number(r[2]) - 1) * per + Number(r[3]) : Number(r[3]); }
      }
      if (n >= 1) out.push({ t, n, key: azK(t, n) });
    }
    return out;
  }

  // Daten aus den Modul-Sensoren
  _data() {
    const L = this._layout();
    this._multi = L.towers.length > 1;
    const R = this._rpSample(); // Wiedergabe: Werte des gewählten Zeitpunkts statt der aktuellen Zustände
    const mods = L.mods.map((x) => {
      if (R) {
        const cv = ((R.cv && R.cv[x.id]) || []).slice(), ct = ((R.ct && R.ct[x.id]) || []).slice();
        return { ...x, i: x.gi, cv, ct, upd: R.t, ok: cv.length > 0 };
      }
      const s = this._s(x.id), a = (s && s.attributes) || {};
      const cv = Array.isArray(a.cell_voltages) ? a.cell_voltages.map(Number) : [];
      const ct = Array.isArray(a.cell_temperatures) ? a.cell_temperatures.map(Number) : [];
      return { ...x, i: x.gi, cv, ct, upd: s ? Date.parse(s.last_updated) : NaN, ok: cv.length > 0 };
    });
    const cnt = this._s(`sensor.${this._config.prefix || "byd"}_modulecellcount`);
    this._per = Math.max(1, ...mods.map((m) => m.cv.length)) || 1;
    this._perT = Math.max(0, ...mods.map((m) => m.ct.length)) || 0; // Temperaturfühler je Modul (für die Nummern im BMS-Log)
    if (this._per === 1 && cnt && parseInt(cnt.state, 10) > 1) this._per = parseInt(cnt.state, 10);
    const all = mods.flatMap((m) => m.cv.filter((v) => isFinite(v) && v > 1000));
    // Ausgleich je Turm (Zuordnung siehe azBalSet), Schlüssel azK(Turm, Zelle)
    const bal = new Set();
    let balKnown = false;
    const balT = new Set(); // Türme, deren Balancing-Sensor einen Wert liefert (sonst „–“ statt 0 in der Akku-Info)
    for (const x of L.towers) {
      const bs = R ? { state: R.bal && R.bal[x.t] != null ? R.bal[x.t] : "unknown" } : this._s(x.balancing), maxN = x.modules.length * this._per;
      if (bs && !["unknown", "unavailable"].includes(bs.state)) { balKnown = true; balT.add(x.t); }
      // byd_hvs liefert je Turm mindestens 128 Bit – Bits über der Zellzahl des Turms nicht mitzählen
      for (const n of azBalSet(bs && bs.state)) if (n <= maxN) bal.add(azK(x.t, n));
    }
    return { L, mods, towers: L.towers, all, med: azMedian(all), min: all.length ? Math.min(...all) : null, max: all.length ? Math.max(...all) : null, bal, balKnown, balT,
      upd: Math.max(...mods.map((m) => m.upd).filter(isFinite), 0) };
  }

  // B-089: Hinweis, wenn auf dem Server schon eine neuere Paket-Version liegt als die, die dieser Browser ausführt
  _staleHtml() {
    const x = this._staleInfo;
    return x ? `<div class="stalebar">${this._e("ver.stale", { neu: x.server, alt: x.have })}</div>` : "";
  }
  // „Akku-Zellen 0.36.0 · Paket 1.49.0“ – Paket nur, wenn die Lade-Datei sie meldet
  _verLine() {
    const L = azPkg();
    return `${this._t("title")} ${AZ_VERSION}${L ? ` · ${this._t("ver.pkg", { v: L.paket })}` : ""}`;
  }

  _html() {
    const c = this._config, D = this._data(), lang = this._lang();
    const title = c.title || this._autoTitle(D.L);
    if (!D.all.length) {
      return `<div class="hd">${azEsc(title)}</div>${this._staleHtml()}<div class="msg">${this._noCellsHtml()}</div>`;
    }
    const RP = this._rpSample();
    const age = RP ? null : D.upd ? Math.round((Date.now() - D.upd) / 1000) : null;
    const stale = age != null && age > 600;
    const per = this._per, multi = this._multi;
    // tiefste/höchste Zelle: bei einem Turm wie die Integration (min/max_cell_no), sonst aus den Zellwerten
    const cells = D.mods.flatMap((m) => m.cv.map((v, k) => [v, m.t, (m.m - 1) * per + k + 1]));
    const lowC = cells.slice().sort((a, b) => a[0] - b[0])[0], highC = cells.slice().sort((a, b) => b[0] - a[0])[0];
    const minNo = multi || RP ? null : this._v("min_cell_no"), maxNo = multi || RP ? null : this._v("max_cell_no");
    const minName = minNo ? this._cellName(1, minNo) : lowC ? this._cellName(lowC[1], lowC[2]) : "";
    const maxName = maxNo ? this._cellName(1, maxNo) : highC ? this._cellName(highC[1], highC[2]) : "";
    const err = this._t2("error");
    const soc = this._v("soc"), p = this._v("power"), diff = D.max - D.min;
    const kpi = (label, val, cls = "", tip = "", sub = "") => `<div class="k ${cls}"${tip ? ` title="${tip}"` : ""}><div class="kl">${label}</div><div class="kv">${val}</div>${sub ? `<div class="ks">${sub}</div>` : ""}</div>`;
    // rein / raus und Wirkungsgrad: Akku-Zähler der Energie-Einstellungen (Standard) oder BMU
    // totB: ohne Akku-Zähler stehen die Zähler der BMU da – mit „gesamt“ dahinter, sonst liest man die Summe als Tageswert
    const TT = this._totals(), totE = TT.src === "energy" && !TT.wait, totB = TT.src === "bmu" && TT.c != null && TT.d != null;
    const bmuC = this._v("charge_total"), bmuD = this._v("discharge_total"), bmuEta = this._v("eta");
    const overTxt = this._overTxt(TT);
    const totTip = totE ? [...overTxt, this._t("kpi.tot_src", { d: this._monY(TT.from) }),
      ...(bmuC != null && bmuD != null ? [this._t("kpi.tot_bmu", { c: this._n(bmuC), o: this._n(bmuD), eta: bmuEta != null ? this._n(bmuEta, 1) : "–" })] : [])].map((x) => azEsc(x)).join("&#10;") : totB ? azEsc(this._t("kpi.tot_bmu_only")) : "";
    // geschützte Leerzeichen: die zwei Zahlen bleiben in einer Zeile, „seit …“ / „gesamt“ rutscht bei Bedarf darunter
    let totTxt = TT.wait ? "…" : `${this._n(TT.c)}\u00a0/\u00a0${this._n(TT.d)}${totE ? ` <small>${this._e("kpi.since", { d: this._monY(TT.from) })}</small>` : totB ? ` <small>${this._e("kpi.total")}</small>` : ""}`;
    // B-034: der Tag groß (heute oder der Tag aus der Tag-Leiste), die Summe klein darunter
    const DY = TT.wait || !(totE || totB) ? null : this._dayShown();
    let totSub = "", dayTip = totTip;
    if (DY) {
      totTxt = `${this._n(DY.c, 1)}\u00a0/\u00a0${this._n(DY.d, 1)} <small>${DY.lab}</small>`;
      totSub = `${this._e("kpi.total")} ${this._n(TT.c)}\u00a0/\u00a0${this._n(TT.d)}`;
      dayTip = [azEsc(this._t("kpi.day_tip", { day: DY.long })), totB ? azEsc(this._t("kpi.tot_bmu_life")) : totTip].join("&#10;");
    }
    const W = (w) => (w == null ? "–" : Math.abs(w) < 1000 ? `${this._n(w)} W` : `${this._n(w / 1000, 2)} kW`);
    // Vorzeichen der Leistung: byd_hvs/BMU liefern + = Entladen, − = Laden (Standard power_positive "discharge");
    // für andere Quellen power_positive: charge
    const chg = p != null && (c.power_positive === "charge" ? p > 0 : p < 0);
    const pTxt = p == null ? "–" : Math.abs(p) < 5 ? this._e("pw.idle") : this._e(chg ? "pw.charge" : "pw.discharge", { p: W(Math.abs(p)) });
    const dCls = diff >= c.alarm_mv * 1.5 ? "bad" : diff >= c.alarm_mv ? "warn" : "";
    const kpis = [
      kpi(this._e("kpi.soc"), `${this._n(soc)} %`),
      kpi(this._e("kpi.power"), pTxt),
      kpi(this._e("kpi.voltage"), `${this._n(this._v("voltage"), 1)} V`),
      kpi(this._e("kpi.spread"), `${this._n(diff)} mV`, dCls),
      kpi(this._e("kpi.min"), `${this._n(D.min / 1000, 3)} V <small>${minName}</small>`, D.min < 2900 ? "bad" : ""),
      kpi(this._e("kpi.max"), `${this._n(D.max / 1000, 3)} V <small>${maxName}</small>`),
      kpi(this._e("kpi.temp"), `${this._n(this._v("temp_min"))}–${this._n(this._v("temp_max"))} °C`),
      kpi(this._e("kpi.soh"), `${this._n(this._v("soh"))} %`),
      kpi(this._e("kpi.energy"), totTxt, "", dayTip, totSub),
      kpi(this._e("kpi.eta"), TT.wait ? "…" : TT.over ? "–" : `${this._n(TT.eta, 1)} %`, TT.over === "bad" || (TT.months && TT.months.length) ? "warn" : "", totTip,
        TT.over ? this._e(`kpi.eta_${TT.over}_sub`) : TT.months && TT.months.length ? this._e("kpi.eta_bad_sub") : ""),
    ].join("");
    // beobachtete Zellen
    const WL = this._watchList();
    const modOf = (t, n) => D.mods.find((m) => m.t === t && m.m === Math.floor((n - 1) / per) + 1);
    const watch = WL.map((w) => {
      const md = modOf(w.t, w.n), v = md && md.cv[(w.n - 1) % per];
      if (!isFinite(v)) return "";
      const dev = v - D.med, cls = dev <= -c.alarm_mv ? "bad" : dev <= -c.warn_mv ? "warn" : "";
      return `<span class="w ${cls}"><b>${this._e("watch.cell", { name: this._cellName(w.t, w.n) })}</b> ${this._n(v / 1000, 3)} V · ${dev >= 0 ? "+" : ""}${this._n(dev)} mV</span>`;
    }).join("");
    // Skala: Auto = knapp unter tiefster bis knapp über höchster Zelle (mind. 60 mV Spanne), sonst fest (Skala-Wahl)
    const SR = this._scaleRange();
    const MM = this._mmMap(D, RP);
    let mmLo = Infinity, mmHi = -Infinity;
    if (MM && !SR) for (const m of D.mods) { const e = MM[m.id]; if (e) for (let k = 0; k < m.cv.length; k++) { if (e.lo[k] < mmLo) mmLo = e.lo[k]; if (e.hi[k] > mmHi) mmHi = e.hi[k]; } }
    const lo = SR ? SR[0] : Math.min(D.min, D.med - 30, mmLo) - 15, hi = SR ? SR[1] : Math.max(D.max, D.med + 30, mmHi) + 10, span = hi - lo;
    // feste Skala: Ober- und Untergrenze der Balken in Volt (mit Einheit, damit man sie nicht für Zellwerte hält)
    const scl = SR ? `<span class="sct" title="${this._e("scale.hi")}">${this._n(hi / 1000, 2)} V</span><span class="scb" title="${this._e("scale.lo")}">${this._n(lo / 1000, 2)} V</span>`
      + this._guides().filter((g) => g.v > lo && g.v < hi).map((g) => `<div class="gl ${g.cls}" style="bottom:${(((g.v - lo) / span) * 100).toFixed(1)}%" title="${azEsc(g.t)}"></div>`).join("") : "";
    const y = (v) => Math.max(2, Math.min(100, ((v - lo) / span) * 100));
    const medY = y(D.med);
    const watchSet = new Set(WL.map((w) => w.key));
    // Modul-Infos: Spannung, BMS-SOC, geschätzter SOC
    const REST = this._rest(RP);
    const twMed = {};
    for (const tw of D.towers) twMed[tw.t] = multi ? azMedian(D.mods.filter((x) => x.t === tw.t).flatMap((x) => x.cv.filter((v) => v > 1000))) : D.med;
    const miHtml = (m, mavg) => {
      const soc = this._towerSoc(m.t, RP), e = this._socEst(soc, mavg, twMed[m.t], REST), sum = m.cv.reduce((a, b) => a + b, 0);
      const tip = this._t("mi.sum", { n: m.cv.length })
        + this._t("mi.soc_src", { soc: soc != null ? this._n(soc) + " %" : "–", src: multi ? this._t("tower", { t: m.t }) : this._t("src.battery") })
        + (this._config.soc_estimate === false ? "" : e.v != null ? this._t("mi.est", { v: this._n(e.v), why: e.why }) : this._t("mi.est_none", { why: e.why }));
      const g = RP ? null : this._bgain(m.t, m.m), lg = RP ? null : this._mlag(m.t, m.m);
      return `<div class="mi" title="${azEsc(tip)}"><span>${this._n(sum / 1000, 2)} V</span><span>${this._e("soc.val", { soc: soc != null ? this._n(soc) : "–" })}${e.v != null ? ` · ≈ ${this._n(e.v)} %` : ""}</span></div>`
        + (g ? `<div class="mi mg" title="${azEsc(this._bgainTip(g))}"><span><span class="mgt">${this._e("mg.lbl")}</span><small class="exp">${this._e("mg.exp")}</small></span><span><small class="mgp">${this._e("mg.per")}</small> ${this._bgainVal(g.v30)}</span></div>` : "")
        + (lg ? `<div class="mi mg ml${lg.st === "gerechnet" ? " calc" : ""}" title="${azEsc(this._mlagTip(lg))}"><span><span class="mgt">${this._e("ml.lbl")}</span><small class="exp">${this._e("mg.exp")}</small></span><span>${this._mlagVal(lg)}</span></div>` : "");
    };
    const modHtml = (m) => {
      if (!m.ok) return `<div class="mod"><div class="mh">${this._e("mod.name", { m: m.m })}</div><div class="msg">${this._e("no_data")}</div></div>`;
      const mmin = Math.min(...m.cv), mmax = Math.max(...m.cv), mavg = m.cv.reduce((a, b) => a + b, 0) / m.cv.length;
      const tmin = m.ct.length ? Math.min(...m.ct) : null, tmax = m.ct.length ? Math.max(...m.ct) : null;
      const bars = m.cv.map((v, k) => {
        const n = (m.m - 1) * per + k + 1, key = azK(m.t, n), dev = v - D.med, isBal = D.bal.has(key);
        const cls = dev <= -c.alarm_mv ? "bad" : dev <= -c.warn_mv ? "warn" : dev >= c.warn_mv ? "hi" : "";
        const tip = this._t(multi ? "cell.tip_tower" : "cell.tip", { name: this._cellName(m.t, n), t: m.t, n, v: this._n(v / 1000, 3), dev: `${dev >= 0 ? "+" : ""}${this._n(dev)}` })
          + (isBal ? this._t("cell.bal") : "");
        const e = MM && MM[m.id], clo = e && e.lo[k], chi = e && e.hi[k];
        if (clo > 1000 && chi > 1000) {
          // Min/Max: Balken bis zum Höchstwert, rot bis Tiefstwert, gelb bis jetzt, grün bis Höchstwert
          const top = Math.max(chi, v), yt = y(top), a = (y(Math.min(clo, v)) / yt) * 100, b = (y(v) / yt) * 100;
          const mt = this._t("cell.mm", { lo: this._n(Math.min(clo, v) / 1000, 3), hi: this._n(top / 1000, 3) });
          return `<i class="b mm${watchSet.has(key) ? " watch" : ""}${isBal ? " bal" : ""}" style="height:${yt.toFixed(1)}%;--a:${a.toFixed(1)}%;--b:${b.toFixed(1)}%" title="${azEsc(tip + mt)}"></i>`;
        }
        return `<i class="b ${cls}${watchSet.has(key) ? " watch" : ""}${isBal ? " bal" : ""}" style="height:${y(v).toFixed(1)}%" title="${azEsc(tip)}"></i>`;
      }).join("");
      const mdev = mavg - D.med;
      return `<div class="mod" data-mod="${m.gi}" role="button" tabindex="0" title="${this._e("mod.tip", { name: this._modName(m) })}">
        <div class="mh"><b>${this._e("mod.name", { m: m.m })}</b><span>Ø ${this._n(mavg / 1000, 3)} V <em class="${mdev <= -c.warn_mv / 2 ? "warn" : ""}">(${mdev >= 0 ? "+" : ""}${this._n(mdev)} mV)</em></span></div>
        ${miHtml(m, mavg)}
        <div class="plot"><div class="med" style="bottom:${medY.toFixed(1)}%"></div>${scl}<div class="bars">${bars}</div></div>
        <div class="ax">${m.cv.map((_, k) => `<span>${(k + 1) % 8 === 0 || k === 0 ? k + 1 : ""}</span>`).join("")}</div>
        <div class="mf"><span>Δ ${this._n(mmax - mmin)} mV</span><span>${this._n(mmin / 1000, 3)}–${this._n(mmax / 1000, 3)} V</span><span>${tmin != null ? `${this._n(tmin)}–${this._n(tmax)} °C` : ""}</span></div>
      </div>`;
    };
    const bst = this._balStyle();
    // Spalten: 5 Module à 32 Zellen (HVS 12,8) wie bisher über CSS; sonst aus der Kartenbreite so viele Spalten,
    // dass jedes Modul genug Platz hat und die Reihen gleich voll sind (6 Module → 3+3 statt 4+2)
    const modsDiv = (list) => {
      const n = list.length;
      let st = "";
      if (!(n === 5 && per >= 32)) {
        const avail = Math.max(260, (this.clientWidth || 640) - 34), minW = per <= 16 ? 150 : 200;
        const fit = Math.max(1, Math.floor((avail + 10) / (minW + 10))), rows = Math.ceil(n / Math.min(fit, n));
        st = ` style="grid-template-columns:repeat(${Math.ceil(n / rows)},minmax(0,1fr))"`;
      }
      return `<div class="mods bal-${bst}${st ? " cq" : ""}"${st}>${list.map(modHtml).join("")}</div>`;
    };
    let body;
    if (!multi) body = modsDiv(D.mods);
    else body = D.towers.map((tw) => {
      const list = D.mods.filter((m) => m.t === tw.t), tv = list.flatMap((m) => m.cv.filter((v) => v > 1000));
      const nb = [...D.bal].filter((k) => Math.floor(k / 1000) === tw.t).length;
      const tmin = tv.length ? Math.min(...tv) : null, tmax = tv.length ? Math.max(...tv) : null, tavg = tv.length ? tv.reduce((a, b) => a + b, 0) / tv.length : null;
      const tsoc = this._towerSoc(tw.t, RP), tl = this._towerLink(tw.t, RP), cut = this._towerCut(tw.t, RP, D.towers);
      const link = tl == null ? "" : `<span class="lk${cut ? " cut" : ""}" title="${this._e(cut ? "tw.cut_tip" : "tw.link_tip")}">${this._e("tw.link", { v: this._n(tl, tl < 100 ? 1 : 0) })}${cut ? ` · ${this._e("tw.cut")}` : ""}</span> · `;
      const info = tv.length ? `${tsoc != null ? `${this._e("soc.val", { soc: this._n(tsoc) })} · ` : ""}${link}Ø ${this._n(tavg / 1000, 3)} V · Δ ${this._n(tmax - tmin)} mV · ${nb ? this._e("tw.bal", { n: nb }) : this._e("tw.no_bal")}` : this._e("no_data");
      return `<div class="tw"><div class="twh"><b>${this._e("tower", { t: tw.t })}</b><span>${info}</span></div>${modsDiv(list)}</div>`;
    }).join("");
    const seg = `<span class="seg" role="group" aria-label="${this._e("bal.show_as")}"><button data-bal="dots" aria-pressed="${bst === "dots"}"><i class="sd"></i>${this._e("bal.dots")}</button><button data-bal="bars" aria-pressed="${bst === "bars"}"><i class="sb"></i>${this._e("bal.bars")}</button></span>`;
    const balTxt = D.bal.size ? `<span class="lg"><i class="b bal"></i>${this._e("bal.count", { n: D.bal.size })}</span>`
      : D.balKnown ? `<span class="lg">${this._e("bal.none")}</span>`
      : `<span class="lg" title="${this._e("bal.unknown_tip")}">${this._e("bal.unknown")}</span>`;
    const foot = `${balTxt}${seg}${this._scaleHtml()}
      ${MM ? `<span class="lg"><i class="b mlo"></i>${this._e("mm.lo")}</span><span class="lg"><i class="b mcur"></i>${this._e("mm.cur")}</span><span class="lg"><i class="b mhi"></i>${this._e("mm.hi")}</span><span class="lg">${azEsc(this._mmLabel(RP))}</span>`
        : `<span class="lg"><i class="b"></i>${this._e("leg.normal")}</span><span class="lg"><i class="b warn"></i>${this._e("leg.lower", { mv: c.warn_mv })}</span><span class="lg"><i class="b bad"></i>${this._e("leg.lower", { mv: c.alarm_mv })}</span>`}
      <span class="lg">${this._e("leg.median", { v: this._n(D.med / 1000, 3) })}</span>
      ${this._pollHtml()}
      <span class="age${stale ? " bad" : ""}">${RP ? this._e("age.replay", { t: this._rpLabel(RP.t) }) : `${err && err !== "No Error" ? `⚠ ${azEsc(err)} · ` : ""}${age == null ? this._e("age.none") : age < 90 ? this._e("age.s", { n: age }) : this._e("age.min", { n: Math.round(age / 60) })}`}</span>`;
    return `<div class="hd">${this._pkBtnHtml()}${this._bmsBtnHtml()}${this._infoBtnHtml()}${this._popBtnHtml()}<span>${azEsc(title)}</span>${RP ? `<span class="rpbadge">▶ ${azEsc(this._rpLabel(RP.t))}</span>` : ""}</div>
      ${this._staleHtml()}${this._rpBarHtml()}
      <div class="kpis${multi ? " long" : ""}${RP ? " rp" : ""}">${kpis}</div>
      ${watch ? `<div class="watch-row"><span class="wl">${this._e("watch.label")}</span>${watch}</div>` : ""}
      ${this._trendHtml(D)}
      ${body}
      <div class="ft bal-${bst}">${foot}</div>
      ${this._scalePanelHtml()}
      ${this._pollPanelHtml()}`;
  }

  _draw() {
    if (!this._config || !this.shadowRoot) return;
    this._drawAt = Date.now();
    if (!this._staleAsked) {
      this._staleAsked = true;
      const p = azStaleCheck();
      if (p) p.then((x) => { if (x) this._staleInfo = x; this._pkNAt = 0; this._draw(); }); // auch ohne Hinweis: Punkt am Knopf „Paket“ (B-110)
    }
    let html;
    try { html = this._html(); } catch (e) { console.warn("[akku-zellen-card]", e); html = `<div class="msg">${this._e("msg.error")}</div>`; }
    if (html === this._sig) return;
    this._sig = html;
    if (!this._card) {
      this.shadowRoot.innerHTML = `<style>${AZ_CSS}${AZ_DLG_CSS}${AZ_BMS_CSS}${AZ_INFO_CSS}${AZ_RF_CSS}${AZ_HIST_CSS}${AZ_TIP_CSS}${AZ_PK_CSS}</style><ha-card></ha-card>`;
      this._card = this.shadowRoot.querySelector("ha-card");
      this._card.addEventListener("click", (ev) => {
        if (this._rpClick(ev)) return;
        const tip = ev.target.closest(AZ_TIP_SEL);
        if (tip && !ev.target.closest("button,a,input,[data-eid],[data-mod]")) { azTip(tip); return; }
        const sb = ev.target.closest("[data-bal]");
        if (sb) { this._setBalStyle(sb.dataset.bal); return; }
        const md = ev.target.closest("[data-mod]");
        if (md) { this._openDetail(Number(md.dataset.mod)); return; }
        if (ev.target.closest("[data-poll-open]")) { this._togglePoll(); return; }
        if (ev.target.closest("[data-bms-open]")) { this._openBms(); return; }
        if (ev.target.closest("[data-info-open]")) { this._openInfo(); return; }
        if (ev.target.closest("[data-pk-open]")) { this._openPk(); return; }
        const pp = ev.target.closest("[data-pop]");
        if (pp) { this._openPop(pp.dataset.pop); return; }
        if (ev.target.closest("[data-scale-open]")) { this._scOpen = !this._scOpen; this._sig = ""; this._draw(); return; }
        const sc = ev.target.closest("[data-scale]");
        if (sc) { this._setScale({ m: sc.dataset.scale }); return; }
        const mm = ev.target.closest("[data-mm]");
        if (mm) { this._setMm({ m: mm.dataset.mm }); return; }
        if (ev.target.closest("[data-mm-reset]")) { this._setMm({ m: "reset", from: Date.now() }); return; }
        if (ev.target.closest("[data-poll-opts]")) { this._pollOpenOpts(); return; }
        const pv = ev.target.closest("[data-poll]");
        if (pv && !pv.disabled) { this._setPoll(Number(pv.dataset.poll)); return; }
        const t = ev.target.closest("[data-eid]");
        if (t && t.dataset.eid) this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId: t.dataset.eid }, bubbles: true, composed: true }));
      });
      this._card.addEventListener("input", (ev) => {
        if (ev.target && ev.target.classList && ev.target.classList.contains("rps") && this._rp) { this._rpPause(); this._rpSet(Number(ev.target.value)); }
        if (ev.target && ev.target.classList && ev.target.classList.contains("scr")) {
          // Doppelschieber „Eigene“: Griffe dürfen sich nicht überholen (mind. 50 mV Abstand)
          const v = Number(ev.target.value), cur = this._scaleRange() || [3000, 3500];
          if (ev.target.dataset.sc === "lo") this._setScale({ m: "custom", lo: Math.min(v, cur[1] - 50), hi: cur[1] });
          else this._setScale({ m: "custom", lo: cur[0], hi: Math.max(v, cur[0] + 50) });
        }
      });
      // Tagesgrafik: Ziehen mit gedrückter Maus bzw. waagrecht mit dem Finger (senkrecht scrollt die Seite)
      this._card.addEventListener("pointerdown", (ev) => {
        const gr = ev.target.closest && ev.target.closest("[data-rpg]");
        if (!gr || !this._rp) return;
        const mouse = ev.pointerType === "mouse";
        this._rpDrag = { id: ev.pointerId, x0: ev.clientX, y0: ev.clientY, on: mouse };
        if (mouse) { try { gr.setPointerCapture(ev.pointerId); } catch (e) { /* egal */ } this._rpPick(gr, ev.clientX); }
      });
      this._card.addEventListener("pointermove", (ev) => {
        const dr = this._rpDrag;
        if (!dr || dr.id !== ev.pointerId || !this._rp) return;
        if (ev.pointerType === "mouse" && !(ev.buttons & 1)) { this._rpDrag = null; return; }
        if (!dr.on) { // Finger: erst ab deutlich waagrechter Bewegung ziehen, senkrecht = Seite scrollen
          const dx = Math.abs(ev.clientX - dr.x0), dy = Math.abs(ev.clientY - dr.y0);
          if (dx >= 8 && dx > dy) dr.on = true;
          else { if (dy >= 8) this._rpDrag = null; return; }
        }
        const gr = this._card.querySelector("[data-rpg]");
        if (gr) this._rpPick(gr, ev.clientX);
      });
      for (const n of ["pointerup", "pointercancel"]) this._card.addEventListener(n, (ev) => { if (this._rpDrag && this._rpDrag.id === ev.pointerId) this._rpDrag = null; });
      this._card.addEventListener("keydown", (ev) => {
        const md = ev.target.closest && ev.target.closest("[data-mod]");
        if (md && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); this._openDetail(Number(md.dataset.mod)); }
      });
      this._tick = setInterval(() => { this._sig = ""; this._draw(); }, 30000); // „Stand vor …“
    }
    const tpl = document.createElement("template");
    tpl.innerHTML = `<ha-card>${html}</ha-card>`;
    azMorph(this._card, tpl.content.firstElementChild);
    // Schieber (Skala, Wiedergabe): nach Benutzung folgt der Griff nicht mehr dem value-Attribut → Wert direkt setzen
    for (const el of this._card.querySelectorAll("input.scr, input.rps")) { const v = el.getAttribute("value"); if (v != null && el.value !== v) el.value = v; }
  }
  connectedCallback() {
    this._onResize = () => { clearTimeout(this._rz); this._rz = setTimeout(() => { this._sig = ""; this._draw(); if (this._dlg && this._dlg.open) this._renderDetail(true); }, 200); };
    window.addEventListener("resize", this._onResize);
  }
  disconnectedCallback() { clearInterval(this._tick); this._rpPause(); this._card = null; window.removeEventListener("resize", this._onResize); if (azTipCur && azTipCur.el.getRootNode() === this.shadowRoot) azTipHide(); }
}

/* ======================= Detailansicht eines Moduls ======================= */
// Gerüst des Detailfensters; T = Übersetzung (maskiert). Wird bei Sprachwechsel beim nächsten Öffnen neu gebaut.
const azDlgHtml = (T) => `<div class="dh">
  <button class="dn" data-nav="-1" aria-label="${T("dlg.prev")}">‹</button><div class="dtl"></div><button class="dn" data-nav="1" aria-label="${T("dlg.next")}">›</button>
  <span class="dst"></span><button class="dx" aria-label="${T("dlg.close")}">✕</button></div>
<div class="dbody dkeep"><div class="din">
  <div class="dk"></div>
  <div class="dsec"><div class="dsh"><span>${T("dlg.cells")}</span><span class="dsel"></span></div><div class="dbars"></div><div class="dmml"></div></div>
  <div class="dsec"><div class="dsh"><span>${T("dlg.hist24")}</span><span class="dleg"></span></div><div class="ddays" hidden></div><div class="dtime"></div>
    <div class="dslider"><input type="range" min="0" max="0" value="0" step="1" aria-label="${T("dlg.pick_time")}"><button class="dlive">${T("dlg.now_btn")}</button></div></div>
  <div class="dsec"><div class="dsh"><span>${T("dlg.grid")}</span><span class="dhint">${T("dlg.grid_hint")}</span></div><div class="dgrid"></div></div>
  <div class="dsec"><div class="dsh"><span>${T("dlg.temps")}</span><span class="dtsum"></span></div><div class="dtemp"></div></div>
</div></div>`;
const AZ_LINE_COLORS = ["#e53935", "#fb8c00", "#8e24aa", "#00897b"];
const azHHMM = (t) => { const d = new Date(t); return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`; };

Object.assign(AkkuZellenCard.prototype, {
  _openDetail(i) {
    // Sprache seit dem Aufbau gewechselt: Gerüst neu bauen
    if (this._dlg && this._dlg.isConnected && this._dlgLng !== (this._lng || "de")) { this._dlg.remove(); this._dlg = null; }
    if (!this._dlg || !this._dlg.isConnected) {
      const d = azDialog();
      d.className = "azd";
      d.innerHTML = azDlgHtml((k) => this._e(k));
      this._dlgLng = this._lng || "de";
      this.shadowRoot.appendChild(d);
      d.querySelector(".dx").addEventListener("click", () => d.close());
      // was zuletzt berührt wurde, bleibt beim Neuzeichnen an seiner Stelle (_dKeep)
      const anc = (ev) => { const t = ev.target && ev.target.closest && ev.target.closest(".ddays, .dtime, .dslider, .dgrid"); this._dAnc = !t ? null : t.matches(".ddays") ? ".ddays" : t.matches(".dgrid") ? ".dgrid" : ".dslider"; };
      d.addEventListener("pointerdown", anc, true); d.addEventListener("keydown", anc, true);
      d.addEventListener("click", (ev) => {
        if (ev.target === d) { d.close(); return; } // Klick auf den Hintergrund
        const tip = ev.target.closest(AZ_TIP_SEL);
        if (tip && !ev.target.closest("button,a,input,[data-cell],[data-nav]")) { azTip(tip); return; }
        if (this._dDaysClick(ev)) return;
        const nv = ev.target.closest("[data-nav]");
        if (nv) { this._navModule(Number(nv.dataset.nav)); return; }
        const cl = ev.target.closest("[data-cell]");
        if (cl) { const k = Number(cl.dataset.cell); this._dc = this._dc === k ? null : k; this._renderDetail(true); return; }
        if (ev.target.closest(".dlive")) { if (this._rp) { this._rpExit(); return; } this._dt = null; this._renderDetail(false); return; }
        const tm = ev.target.closest(".dtime svg");
        const TSx = this._twSeries(this._dmod().t);
        if (tm && TSx.length) {
          const r = tm.getBoundingClientRect(), x = ev.clientX - r.left, L = this._tl;
          if (L) {
            const t = L.t0 + ((x - L.padL) / (L.W - L.padL - L.padR)) * (L.t1 - L.t0), i = this._nearest(t, TSx);
            if (this._rp) { this._rpPause(); this._rpSet(i); } else { this._dt = i; this._dtT = TSx[i] ? TSx[i].t : null; this._renderDetail(false); }
          }
        }
      });
      d.addEventListener("keydown", (ev) => {
        if (ev.target && ev.target.tagName === "INPUT") return;
        if (ev.key === "ArrowLeft") { ev.preventDefault(); this._navModule(-1); }
        if (ev.key === "ArrowRight") { ev.preventDefault(); this._navModule(1); }
      });
      const sl = d.querySelector('input[type="range"]');
      sl.addEventListener("input", () => {
        const v = Number(sl.value), TS = this._twSeries(this._dmod().t);
        if (this._rp) { this._rpPause(); this._rpSet(Math.min(v, TS.length - 1)); return; }
        this._dt = v < TS.length ? v : null; this._dtT = this._dt != null ? TS[this._dt].t : null; this._renderDetail(false);
      });
      this._dlg = d;
    }
    this._dm = i; this._dc = null;
    this._dt = this._rp ? this._rp.idx : null;
    if (!this._dlg.open) { this._dAnc = null; this._dlg.showModal(); }
    this._renderDetail(true);
    if (!this._rp) this._loadHist(false);
  },
  _navModule(step) {
    const L = this._layout(), n = L.mods.length;
    if (!n) return;
    const before = (L.mods.find((x) => x.gi === this._dm) || {}).t;
    this._dm = ((this._dm - 1 + step + n) % n) + 1; this._dc = null;
    const after = (L.mods.find((x) => x.gi === this._dm) || {}).t;
    if (after !== before && !this._rp) { this._dt = null; this._renderDetail(true); this._loadHist(true); return; }
    this._renderDetail(true);
  },
  _nearest(t, S) {
    S = S || this._series || []; let lo = 0, hi = S.length - 1;
    while (lo < hi) { const m = (lo + hi) >> 1; if (S[m].t < t) lo = m + 1; else hi = m; }
    return lo > 0 && Math.abs(S[lo - 1].t - t) < Math.abs(S[lo].t - t) ? lo - 1 : lo;
  },
  _detailHass() {
    // live: Balken/Zahlen mitführen, Verlauf alle 5 min neu laden. Neu gezeichnet wird nur, wenn sich am geöffneten
    // Modul etwas geändert hat – HA meldet Änderungen aller Entitäten; jedes Neuzeichnen würde Mauszeiger-Hinweise und
    // Auswahl kurz verwerfen (Ruckeln beim Überfahren).
    if (this._rp) return; // Wiedergabe: nichts Live nachführen
    if (this._dt == null) {
      const sig = this._detailSig();
      if (sig !== this._dSig) { this._dSig = sig; clearTimeout(this._dhT); this._dhT = setTimeout(() => this._renderDetail(false), 400); }
    }
    this._loadHist(false);
  },
  // Stand des geöffneten Moduls: Modul-Sensor, Ausgleich und Ladestand (Zeit der letzten Änderung)
  _detailSig() {
    const cur = this._dmod(), tw = this._layout().towers.find((x) => x.t === cur.t) || {};
    const st = (id) => { const x = this._s(id); return x ? `${x.last_updated}` : ""; };
    return [cur.gi, st(cur.id), st(tw.balancing), st(this._config.entities.soc)].join("|");
  },
  // geöffnetes Modul (gi = laufende Nummer über alle Türme)
  _dmod() { const L = this._layout(); return L.mods.find((x) => x.gi === this._dm) || L.mods[0] || { gi: 1, t: 1, m: 1, id: null }; },

  // 24-h-Verlauf nur für den Turm des geöffneten Moduls (Module + Ladestand + Ausgleich)
  async _loadHist(force) {
    const h = this._hass, c = this._config;
    if (!h || !h.callWS || this._hLoading) return;
    const cur = this._dmod(), tw = this._layout().towers.find((x) => x.t === cur.t) || { t: cur.t, modules: [], balancing: null };
    if (!force && this._hist && this._hist.t === tw.t && Date.now() - this._hist.at < 300e3) return;
    this._hLoading = true; this._hErr = null;
    const ids = [...tw.modules, c.entities.soc, tw.balancing].filter((id) => id && h.states && h.states[id]);
    const meta = { t: tw.t, mods: tw.modules, bal: tw.balancing };
    try {
      const r = await h.callWS({ type: "history/history_during_period", start_time: new Date(Date.now() - 24 * 3600e3).toISOString(),
        entity_ids: ids, minimal_response: false, no_attributes: false, significant_changes_only: false });
      this._hist = { at: Date.now(), raw: r || {}, ...meta };
      this._buildSeries();
    } catch (e) {
      console.warn("[akku-zellen-card] Verlauf", e); this._hErr = this._t("hist.err"); this._hist = { at: Date.now(), raw: {}, ...meta };
      if (this._seriesT !== tw.t) { this._series = []; this._seriesT = tw.t; }
    }
    finally {
      this._hLoading = false;
      if (this._dlg && this._dlg.open) {
        if (this._dmod().t !== tw.t) this._loadHist(true); // inzwischen zu anderem Turm gewechselt
        this._renderDetail(true);
      }
    }
  },
  _buildSeries() {
    const c = this._config, H = this._hist, r = H.raw;
    const ser = (id) => (r[id] || []).map((x) => ({ t: (x.lu || x.lc || 0) * 1000, a: x.a || {}, s: x.s }));
    const mods = H.mods.map((id) => ser(id).filter((x) => Array.isArray(x.a.cell_voltages))
      .map((x) => ({ t: x.t, cv: x.a.cell_voltages.map(Number), ct: (x.a.cell_temperatures || []).map(Number) })));
    const soc = ser(c.entities.soc).map((x) => ({ t: x.t, v: parseFloat(x.s) })).filter((x) => isFinite(x.v));
    const bal = H.bal ? ser(H.bal).map((x) => ({ t: x.t, v: x.s })) : [];
    // gemeinsame Zeitachse: alle Abfragezeitpunkte (auf 20 s gerundet)
    const ts = [...new Set(mods.flatMap((m) => m.map((x) => Math.round(x.t / 20000) * 20000)))].sort((a, b) => a - b);
    const ptr = mods.map(() => 0); let ps = 0, pb = 0;
    const out = [];
    for (const t of ts) {
      const cv = [], ct = [];
      let any = false;
      // ein Modul ohne Wert (z. B. ausgefallen) blendet nur dieses Modul aus, nicht den Zeitpunkt
      mods.forEach((m, i) => {
        while (ptr[i] + 1 < m.length && m[ptr[i] + 1].t <= t + 10000) ptr[i]++;
        const x = m[ptr[i]];
        if (!x || x.t > t + 10000) { cv.push(null); ct.push(null); } else { cv.push(x.cv); ct.push(x.ct); any = true; }
      });
      if (!any) continue;
      while (ps + 1 < soc.length && soc[ps + 1].t <= t + 10000) ps++;
      while (pb + 1 < bal.length && bal[pb + 1].t <= t + 10000) pb++;
      const all = cv.flat().filter((v) => v > 1000);
      out.push({ t, cv, ct, med: azMedian(all), soc: soc.length && soc[ps].t <= t + 10000 ? soc[ps].v : null, bal: bal.length && bal[pb].t <= t + 10000 ? bal[pb].v : null });
    }
    this._series = out; this._seriesT = H.t;
    // gewählter Zeitpunkt: Das 24-h-Fenster verschiebt sich beim Nachladen – über die Uhrzeit wieder zuordnen, nicht
    // über die Stelle in der Reihe (sonst springt Zeiger und Anzeige um die neu dazugekommenen Werte)
    if (!this._rp && this._dt != null && this._dtT) this._dt = out.length ? this._nearest(this._dtT, out) : null;
  },
  _balSet(hex) { return azBalSet(hex); },
  // Zustand zum gewählten Zeitpunkt (oder jetzt); bal = Zellnummern im Turm
  _snapshot() {
    const cur = this._dmod(), mi = cur.m - 1, S = this._rp ? this._rpSeriesFor(cur.t) : this._seriesT === cur.t ? this._series : null;
    if (this._rp && S && S.length) this._dt = Math.min(this._rp.idx, S.length - 1);
    if (this._dt != null && S && S[this._dt]) {
      // Zeitpunkt ohne Werte dieses Moduls (Modul aus, Lücke im Verlauf): den nächsten Zeitpunkt mit Werten zeigen –
      // sonst wäre das Fenster beim Ziehen kurz leer und niedriger, und alles darunter (auch der Zeitschieber) spränge
      let x = S[this._dt];
      const has = (y) => y && y.cv[mi] && y.cv[mi].length;
      for (let k = 1; !has(x) && k < S.length; k++) {
        if (has(S[this._dt - k])) x = S[this._dt - k]; else if (has(S[this._dt + k])) x = S[this._dt + k];
        else if (this._dt - k < 0 && this._dt + k >= S.length) break;
      }
      return { t: x.t, live: false, cv: x.cv[mi] || [], ct: x.ct[mi] || [], med: x.med, bal: this._balSet(x.bal), soc: x.soc, tw: cur.t, m: cur.m };
    }
    const D = this._data(), m = D.mods.find((x) => x.gi === cur.gi) || { cv: [], ct: [] };
    const tw = D.towers.find((x) => x.t === cur.t), bs = this._s(tw && tw.balancing);
    // Bezug: bei einem Turm der Median aller Zellen, bei mehreren der Median des Turms (wie im Verlauf)
    const med = this._multi ? azMedian(D.mods.filter((x) => x.t === cur.t).flatMap((x) => x.cv.filter((v) => isFinite(v) && v > 1000))) : D.med;
    return { t: D.upd || Date.now(), live: true, cv: m.cv, ct: m.ct, med, bal: this._balSet(bs && bs.state), soc: this._v("soc"), tw: cur.t, m: cur.m };
  },
  _twSeries(t) { if (this._rp) return this._rpSeriesFor(t); return this._seriesT === t ? this._series || [] : []; },

  // Fenster neu zeichnen, ohne dass es springt: Safari und die HA-App gleichen Höhenänderungen über dem sichtbaren
  // Bereich nicht aus (keine Scroll-Verankerung) – der Zeitschieber rutschte weg, am unteren Ende sprang die Ansicht
  // nach oben. Darum Höhe bis nach dem Zeichnen festhalten und das zuletzt berührte Teil (Tag-Leiste, Zeitschieber/
  // Verlauf, Zellraster) an seiner Stelle auf dem Bildschirm halten, wenn es zu sehen ist – sonst wie die Verankerung
  // von Chrome das oberste sichtbare Teil.
  _dKeep(fn) {
    const d = this._dlg, b = d && d.querySelector(".dbody"), din = d && d.querySelector(".din");
    if (this._dKeepOn || !d || !d.open || !b || !din) return fn();
    this._dKeepOn = true;
    const br = b.getBoundingClientRect(), vis = (e) => { const t = e && e.getBoundingClientRect().top; return e && t >= br.top && t < br.bottom; };
    let a = this._dAnc && d.querySelector(this._dAnc);
    if (!vis(a)) a = [...d.querySelectorAll(".dk, .dbars, .ddays, .dtime, .dslider, .dgrid, .dtemp")].find(vis) || null;
    const y0 = a && b.scrollTop > 0 ? a.getBoundingClientRect().top : null;
    // Tag-Leiste berührt: ein sichtbarer Zeitschieber soll sichtbar bleiben, auch wenn darüber etwas dazukommt (‹ ▶ ›)
    const sl = this._dAnc === ".ddays" ? d.querySelector(".dslider") : null, s0 = sl && sl.getBoundingClientRect();
    // 2 px Spiel: nach dem ersten Mitrücken steht er oft Bruchteile eines Pixels unter dem Rand (scrollTop in halben px)
    const sVis = !!(s0 && s0.height && s0.top >= br.top - 2 && s0.bottom <= br.bottom + 2);
    din.style.minHeight = `${din.offsetHeight}px`;
    try { return fn(); } finally {
      this._dKeepOn = false;
      if (y0 != null && a.isConnected) { const dy = a.getBoundingClientRect().top - y0; if (Math.abs(dy) >= 1) b.scrollTop += dy; }
      // … höchstens so weit, dass die Tag-Leiste oben im Bild bleibt; nicht beim offenen Kalender (der darf ihn verdecken)
      if (sVis && !this._dCal && sl.isConnected) {
        const over = sl.getBoundingClientRect().bottom - br.bottom, dd = d.querySelector(".ddays");
        const k = over > 0.5 && dd ? Math.min(Math.ceil(over), Math.floor(dd.getBoundingClientRect().top - br.top)) : 0;
        if (k >= 1) b.scrollTop += k;
      }
      const tok = (this._dKeepTok = (this._dKeepTok || 0) + 1);
      requestAnimationFrame(() => requestAnimationFrame(() => { if (this._dKeepTok === tok) din.style.minHeight = ""; }));
    }
  },
  _renderDetail(full) { this._dKeep(() => this._renderDetail0(full)); },
  _renderDetail0(full) {
    const d = this._dlg;
    if (!d || !d.open) return;
    if (!this._rp) this._dSig = this._detailSig(); // Stand merken: gleiche Werte → beim nächsten hass-Update nicht neu zeichnen
    this._renderDDays();
    const c = this._config, X = this._snapshot(), per = this._per || 1, tw = X.tw, mi = X.m - 1;
    const cls = (dev) => (dev <= -c.alarm_mv ? "bad" : dev <= -c.warn_mv ? "warn" : dev >= c.warn_mv ? "hi" : "ok");
    const cellNo = (k) => mi * per + k; // k = 1..Zellen je Modul, Ergebnis = Zelle im Turm
    d.querySelector(".dtl").textContent = this._modName({ t: tw, m: X.m });
    d.querySelector(".dst").textContent = X.live ? this._t("dlg.live") : X.soc != null ? this._t("dlg.at_soc", { time: azHHMM(X.t), soc: this._n(X.soc) }) : this._t("dlg.at", { time: azHHMM(X.t) });
    const cv = X.cv.filter((v) => isFinite(v));
    if (!cv.length) {
      // nichts vom vorher gezeigten Modul stehen lassen; Zeitschieber und Verlauf bleiben bedienbar
      d.querySelector(".dk").innerHTML = `<div class="msg">${this._e("dlg.no_cells", { id: this._dmod().id || "" })}</div>`;
      for (const s of [".dbars", ".dmml", ".dgrid", ".dtemp"]) d.querySelector(s).innerHTML = "";
      d.querySelector(".dsel").textContent = ""; d.querySelector(".dtsum").textContent = "";
      this._dTail(full);
      return;
    }
    const mn = Math.min(...cv), mx = Math.max(...cv), avg = cv.reduce((a, b) => a + b, 0) / cv.length;
    const kMin = X.cv.indexOf(mn) + 1, kMax = X.cv.indexOf(mx) + 1;
    const tmin = X.ct.length ? Math.min(...X.ct) : null, tmax = X.ct.length ? Math.max(...X.ct) : null;
    const balHere = [...X.bal].filter((n) => n > mi * per && n <= (mi + 1) * per).length;
    const k = (l, v, cl = "") => `<div class="k ${cl}"><div class="kl">${l}</div><div class="kv">${v}</div></div>`;
    d.querySelector(".dk").innerHTML = [
      k(this._e("dk.avg"), `${this._n(avg / 1000, 3)} V`),
      k(this._e(this._multi ? "dk.vs_tower" : "dk.vs_all"), `${avg - X.med >= 0 ? "+" : ""}${this._n(avg - X.med)} mV`, avg - X.med <= -c.warn_mv / 2 ? "warn" : ""),
      k(this._e("dk.delta"), `${this._n(mx - mn)} mV`, mx - mn >= c.alarm_mv ? "warn" : ""),
      k(this._e("kpi.min"), `${this._n(mn / 1000, 3)} V <small>${this._cellName(tw, cellNo(kMin))}</small>`, mn - X.med <= -c.alarm_mv ? "bad" : ""),
      k(this._e("kpi.max"), `${this._n(mx / 1000, 3)} V <small>${this._cellName(tw, cellNo(kMax))}</small>`),
      k(this._e("kpi.temp"), tmin != null ? `${this._n(tmin)}–${this._n(tmax)} °C` : "–"),
      k(this._e("dk.bal"), balHere ? this._e("dk.bal_n", { n: balHere }) : this._e("dk.bal_none")),
      k(this._e("dk.mod_v"), `${this._n(cv.reduce((a, b) => a + b, 0) / 1000, 2)} V`),
      (() => { const R = this._rpSample(), soc = X.live || R ? this._towerSoc(tw, R) : X.soc;
        return `<div class="k" title="${this._e("dk.soc_tip", { src: this._multi ? this._t("tower", { t: tw }) : this._t("src.battery") })}"><div class="kl">${this._e("dk.soc")}</div><div class="kv">${soc != null ? `${this._n(soc, soc % 1 ? 1 : 0)} %` : "–"}</div></div>`; })(),
      (() => { if (this._config.soc_estimate === false) return "";
        const R = this._rpSample(), soc = X.live || R ? this._towerSoc(tw, R) : X.soc;
        const e = this._socEst(soc, avg, X.med, X.live ? this._rest(null) : R ? this._rest(R) : null);
        return `<div class="k" title="${azEsc(e.why)}"><div class="kl">${this._e("dk.soc_est")}</div><div class="kv">${e.v != null ? `≈ ${this._n(e.v)} %` : `– <small class="why">${azEsc(e.why)}</small>`}</div></div>`; })(),
      (() => { const g = this._rpSample() ? null : this._bgain(tw, X.m);
        return g ? `<div class="k" title="${azEsc(this._bgainTip(g))}"><div class="kl">${this._e("dk.mg")}</div><div class="kv">${this._bgainVal(g.v30)}<br><small>${this._e("dk.mg_sub", { v7: g.v7 != null ? this._bgainVal(g.v7) : "–", v90: g.v90 != null ? this._bgainVal(g.v90) : "–" })}</small></div></div>` : ""; })(),
      (() => { const x = this._rpSample() ? null : this._mlag(tw, X.m);
        if (!x) return "";
        const sub = this._mlagNum(x) ? this._e(x.st === "gemessen" ? "dk.ml_meas" : "dk.ml_calc", { d: this._mlagDay(x.gem) }) : "";
        return `<div class="k" title="${azEsc(this._mlagTip(x))}"><div class="kl">${this._e("dk.ml")}</div><div class="kv">${this._mlagVal(x)}${sub ? `<br><small>${sub}</small>` : ""}</div></div>`; })(),
    ].join("");

    // --- große Zellbalken mit Spannungsachse ---
    const wrap = d.querySelector(".dbars"), W = Math.max(300, wrap.clientWidth || 700), H = 230, padL = 44, padR = 8, padT = 18, padB = 22;
    const SR = this._scaleRange(); // feste Skala aus der Skala-Wahl, sonst Auto
    // Min/Max je Zelle (wie in der Karte): Zeitraum aus der Skala-Wahl, beim Abspielen der ganze Tag
    // beim Abspielen gleich hier rechnen: bisher erst beim nächsten Zeichnen der Karte – die Min/Max-Zeile kam dann beim
    // ersten Ziehen dazu und schob den Zeitschieber nach unten
    const mmOn = this._mmSel().m !== "off", MMd = !mmOn ? null : this._rp ? this._mmMap(null, true) : this._mmD && this._mmD.map, ME = MMd && MMd[this._dmod().id];
    const mmV = (A) => (A || []).filter((v) => v > 1000), mmL = ME && mmV(ME.lo).length ? Math.min(...mmV(ME.lo)) : Infinity, mmH = ME && mmV(ME.hi).length ? Math.max(...mmV(ME.hi)) : -Infinity;
    const lo0 = SR ? SR[0] : Math.min(mn, X.med, mmL) - 15, hi0 = SR ? SR[1] : Math.max(mx, X.med, mmH) + 10;
    const stepT = (hi0 - lo0) > 300 ? 100 : (hi0 - lo0) > 120 ? 50 : (hi0 - lo0) > 50 ? 20 : 10;
    const lo = SR ? SR[0] : Math.floor(lo0 / stepT) * stepT, hi = SR ? SR[1] : Math.ceil(hi0 / stepT) * stepT;
    const Y = (v) => padT + ((hi - Math.max(lo, Math.min(hi, v))) / (hi - lo)) * (H - padT - padB);
    const bw = (W - padL - padR) / per, gap = Math.max(1, Math.min(3, bw * 0.18));
    let g = "";
    for (let v = Math.ceil(lo / stepT) * stepT; v <= hi; v += stepT) g += `<line x1="${padL}" x2="${W - padR}" y1="${Y(v).toFixed(1)}" y2="${Y(v).toFixed(1)}" class="grid"/><text x="${padL - 5}" y="${(Y(v) + 3.5).toFixed(1)}" text-anchor="end">${this._n(v / 1000, stepT >= 100 ? 1 : 2)}</text>`;
    if (SR) for (const gd of this._guides()) if (gd.v > lo && gd.v < hi) g += `<line x1="${padL}" x2="${W - padR}" y1="${Y(gd.v).toFixed(1)}" y2="${Y(gd.v).toFixed(1)}" class="gline ${gd.cls}"><title>${azEsc(gd.t)}</title></line>`;
    const bst = this._balStyle(), watch = new Set(this._watchList().map((w) => w.key));
    const showVal = bw >= 24;
    const bars = X.cv.map((v, j) => {
      const kk = j + 1, n = cellNo(kk), dev = v - X.med, x = padL + j * bw + gap / 2, w = bw - gap, y = Y(v), b = Y(lo);
      const sel = this._dc === kk, isBal = X.bal.has(n);
      const clo = ME && ME.lo[j], chi = ME && ME.hi[j], mm = clo > 1000 && chi > 1000 && isFinite(v);
      const mmT = mm ? this._e("cell.mm", { lo: this._n(Math.min(clo, v) / 1000, 3), hi: this._n(Math.max(chi, v) / 1000, 3) }) : "";
      let s = `<g data-cell="${kk}" class="cb ${mm ? "mm" : cls(dev)}${sel ? " sel" : ""}${watch.has(azK(tw, n)) ? " watch" : ""}"><title>${this._e("dcell.tip", { name: this._cellName(tw, n), v: this._n(v / 1000, 3), dev: `${dev >= 0 ? "+" : ""}${this._n(dev)}` })}${isBal ? this._e("cell.bal") : ""}${mmT}</title>`;
      const yt = mm ? Y(Math.max(chi, v)) : y; // Oberkante: beim Min/Max der Höchstwert
      if (mm) {
        // rot bis zum Tiefstwert, gelb bis zum gezeigten Wert, grün bis zum Höchstwert; Umriss für Auswahl/Beobachtung zuletzt
        const ya = Y(Math.min(clo, v)), R = (c2, y1, y2) => (y2 - y1 > 0.05 ? `<rect class="${c2}" x="${x.toFixed(1)}" y="${y1.toFixed(1)}" width="${w.toFixed(1)}" height="${(y2 - y1).toFixed(1)}"/>` : "");
        s += R("mlo", ya, b) + R("mcur", y, ya) + R("mhi", yt, y) + `<rect class="mmf" x="${x.toFixed(1)}" y="${yt.toFixed(1)}" width="${w.toFixed(1)}" height="${Math.max(1, b - yt).toFixed(1)}" rx="2"/>`;
      } else s += `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${w.toFixed(1)}" height="${Math.max(1, b - y).toFixed(1)}" rx="2"/>`;
      if (isBal) s += bst === "bars"
        ? `<rect class="balb" x="${(x + w * 0.3).toFixed(1)}" y="${(yt + (b - yt) * 0.12).toFixed(1)}" width="${(w * 0.4).toFixed(1)}" height="${((b - yt) * 0.88).toFixed(1)}" rx="1"/>`
        : `<circle class="bald" cx="${(x + w / 2).toFixed(1)}" cy="${(yt - 6).toFixed(1)}" r="2.6"/>`;
      if (showVal || sel) s += `<text class="val" x="${(x + w / 2).toFixed(1)}" y="${(yt - (isBal && bst === "dots" ? 11 : 4)).toFixed(1)}" text-anchor="middle">${Math.round(v)}</text>`;
      s += `<text class="cn" x="${(x + w / 2).toFixed(1)}" y="${H - 6}" text-anchor="middle">${bw >= 14 || kk % 4 === 0 || kk === 1 ? kk : ""}</text></g>`;
      return s;
    }).join("");
    const medL = `<line x1="${padL}" x2="${W - padR}" y1="${Y(X.med).toFixed(1)}" y2="${Y(X.med).toFixed(1)}" class="medl"/><text x="${W - padR}" y="${(Y(X.med) - 4).toFixed(1)}" text-anchor="end" class="ml">${this._e(this._multi ? "dlg.median_tower" : "dlg.median", { v: this._n(X.med / 1000, 3) })}</text>`;
    const avgL = `<line x1="${padL}" x2="${W - padR}" y1="${Y(avg).toFixed(1)}" y2="${Y(avg).toFixed(1)}" class="avgl"/>`;
    wrap.innerHTML = `<svg viewBox="0 0 ${W} ${H}" style="height:${H}px">${g}${avgL}${medL}${bars}</svg>`;
    // solange Min/Max noch lädt: Zeile unsichtbar, aber mit Platz – sonst rückt beim Eintreffen alles darunter nach unten
    const mml = d.querySelector(".dmml");
    mml.style.visibility = ME ? "" : "hidden";
    mml.innerHTML = ME || mmOn ? `<span class="lg"><i class="b mlo"></i>${this._e("mm.lo")}</span><span class="lg"><i class="b mcur"></i><span class="mmx"><span${X.live ? "" : " hidden"}>${this._e("mm.cur")}</span><span${X.live ? " hidden" : ""}>${azEsc(azHHMM(X.t))}</span></span></span><span class="lg"><i class="b mhi"></i>${this._e("mm.hi")}</span><span class="lg">${azEsc(this._mmLabel(this._rp ? true : null))}</span>` : "";

    // Auswahl-Info
    const selEl = d.querySelector(".dsel"), TS = this._twSeries(tw);
    if (this._dc) {
      const kk = this._dc, n = cellNo(kk), v = X.cv[kk - 1];
      let ext = "";
      if (TS.length) {
        let a = Infinity, at = 0, b = -Infinity, bt = 0;
        for (const x of TS) { const vv = x.cv[mi] && x.cv[mi][kk - 1]; if (!isFinite(vv)) continue; if (vv < a) { a = vv; at = x.t; } if (vv > b) { b = vv; bt = x.t; } }
        if (isFinite(a)) ext = this._t("dlg.sel_ext", { min: this._n(a / 1000, 3), tmin: azHHMM(at), max: this._n(b / 1000, 3), tmax: azHHMM(bt) });
      }
      const clo = ME && ME.lo[kk - 1], chi = ME && ME.hi[kk - 1];
      const mmx = clo > 1000 && chi > 1000 ? this._t("cell.mm", { lo: this._n(Math.min(clo, v) / 1000, 3), hi: this._n(Math.max(chi, v) / 1000, 3) }) : "";
      selEl.textContent = `${this._cellName(tw, n)}: ${this._n(v / 1000, 3)} V (${v - X.med >= 0 ? "+" : ""}${this._n(v - X.med)} mV)${mmx || ext}`;
    } else selEl.textContent = this._t("dlg.sel_hint");
    selEl.classList.toggle("val", !!this._dc);

    // --- Zellraster ---
    d.querySelector(".dgrid").innerHTML = X.cv.map((v, j) => {
      const kk = j + 1, n = cellNo(kk), dev = v - X.med;
      return `<button data-cell="${kk}" class="gc ${cls(dev)}${this._dc === kk ? " sel" : ""}${X.bal.has(n) ? " bal" : ""}${watch.has(azK(tw, n)) ? " watch" : ""}">
        <span class="gn">${kk}</span><span class="gv">${this._n(v / 1000, 3)}</span><span class="gd">${dev >= 0 ? "+" : ""}${this._n(dev)}</span></button>`;
    }).join("");

    // --- Temperaturen ---
    const tcol = (t) => (t >= 40 ? "bad" : t >= 32 ? "warn" : t < 10 ? "cold" : "ok");
    d.querySelector(".dtemp").innerHTML = X.ct.map((t, j) => `<span class="tc ${tcol(t)}"><small>T${j + 1}</small>${this._n(t)} °C</span>`).join("");
    d.querySelector(".dtsum").textContent = X.ct.length ? this._t("dlg.sensors", { n: X.ct.length }) : "";

    this._dTail(full);
  },
  // Zeitschieber, Knopf „Jetzt“/„Live“, Überschrift und Verlauf (auch, wenn das Modul gerade keine Zellwerte hat)
  _dTail(full) {
    const d = this._dlg, TS = this._twSeries(this._dmod().t), sl = d.querySelector('input[type="range"]');
    sl.max = String(TS.length);
    sl.value = String(this._dt == null ? TS.length : this._dt);
    sl.disabled = TS.length < 2;
    d.querySelector(".dlive").hidden = this._dt == null && !this._rp;
    d.querySelector(".dlive").textContent = this._t(this._rp ? "rp.live" : "dlg.now_btn");
    const vh = d.querySelectorAll(".dsec .dsh > span:first-child")[1];
    if (vh) vh.textContent = this._rp ? this._t("dlg.hist_day", { day: this._rpLabel(new Date(this._rp.day + "T12:00:00").getTime(), true) }) : this._t("dlg.hist24");
    if (full) this._renderTime();
    else this._moveCursor();
  },

  // 24-h-Verlauf: Band (min–max aller Zellen des Moduls), Linien der auffälligen Zellen, Ladestand als Fläche
  _renderTime() {
    const d = this._dlg, cur = this._snapshot(), per = this._per || 1, tw = cur.tw, mi = cur.m - 1;
    const box = d.querySelector(".dtime"), leg = d.querySelector(".dleg");
    const S = this._twSeries(tw).filter((x) => x.cv[mi] && x.cv[mi].length);
    this._tlS = this._twSeries(tw); // für den Zeiger (Index bezieht sich auf die ungefilterte Reihe)
    if (!S.length) {
      box.innerHTML = `<div class="msg small">${this._hLoading || this._seriesT !== tw ? this._e("hist.loading") : azEsc(this._hErr || this._t("hist.empty"))}</div>`;
      leg.textContent = ""; this._tl = null; return;
    }
    const W = Math.max(300, box.clientWidth || 700), H = 210, padL = 44, padR = 34, padT = 10, padB = 22;
    const t1 = S[S.length - 1].t;
    const T0 = S[0].t;
    let lo = Infinity, hi = -Infinity;
    for (const x of S) for (const v of x.cv[mi]) { if (v < lo) lo = v; if (v > hi) hi = v; }
    lo = Math.floor((lo - 10) / 10) * 10; hi = Math.ceil((hi + 10) / 10) * 10;
    const SRt = this._scaleRange();
    if (SRt) { lo = SRt[0]; hi = SRt[1]; }
    const Xp = (t) => padL + ((t - T0) / Math.max(60000, t1 - T0)) * (W - padL - padR);
    const Yp = (v) => padT + ((hi - Math.max(lo, Math.min(hi, v))) / (hi - lo)) * (H - padT - padB);
    const Ys = (s) => padT + ((100 - s) / 100) * (H - padT - padB);
    // auf Pixel verdichten
    const step = Math.max(1, Math.floor(S.length / (W - padL - padR)));
    const P = S.filter((_, j) => j % step === 0 || j === S.length - 1);
    // Linien: gewählte Zelle, beobachtete Zellen dieses Moduls, aktuell schwächste Zelle
    const weakest = cur.cv.length ? cur.cv.indexOf(Math.min(...cur.cv)) + 1 : null;
    const lines = [];
    // feste Farben: beobachtete/schwächste rot–orange–lila, gewählte Zelle blau
    let ci = 0;
    const add = (kk, why, color) => { if (kk && !lines.find((l) => l.kk === kk) && lines.length < 4) lines.push({ kk, why, color: color || AZ_LINE_COLORS[ci++] }); };
    for (const w of this._watchList()) if (w.t === tw && w.n > mi * per && w.n <= (mi + 1) * per) add(w.n - mi * per, this._t("line.watch"));
    add(weakest, this._t("line.weakest"));
    if (this._dc) { const f = lines.find((l) => l.kk === this._dc); if (f) f.why += `, ${this._t("line.selected")}`; else add(this._dc, this._t("line.selected"), "#1e88e5"); }
    // Band
    const up = P.map((x) => `${Xp(x.t).toFixed(1)},${Yp(Math.max(...x.cv[mi])).toFixed(1)}`);
    const dn = P.map((x) => `${Xp(x.t).toFixed(1)},${Yp(Math.min(...x.cv[mi])).toFixed(1)}`).reverse();
    const band = `<polygon points="${up.concat(dn).join(" ")}" class="band"/>`;
    const avgP = P.map((x, j) => `${j ? "L" : "M"}${Xp(x.t).toFixed(1)},${Yp(x.cv[mi].reduce((a, b) => a + b, 0) / x.cv[mi].length).toFixed(1)}`).join("");
    const medP = P.map((x, j) => `${j ? "L" : "M"}${Xp(x.t).toFixed(1)},${Yp(x.med).toFixed(1)}`).join("");
    const socPts = P.filter((x) => x.soc != null);
    const soc = socPts.length > 1 ? `<path class="soc" d="M${Xp(socPts[0].t).toFixed(1)},${Ys(0).toFixed(1)} ${socPts.map((x) => `L${Xp(x.t).toFixed(1)},${Ys(x.soc).toFixed(1)}`).join(" ")} L${Xp(socPts[socPts.length - 1].t).toFixed(1)},${Ys(0).toFixed(1)}Z"/>` : "";
    const ln = lines.map((l) => `<path class="cl${l.kk === this._dc ? " sel" : ""}" style="stroke:${l.color}" d="${P.map((x, q) => `${q ? "L" : "M"}${Xp(x.t).toFixed(1)},${Yp(x.cv[mi][l.kk - 1]).toFixed(1)}`).join("")}"/>`).join("");
    // Achsen
    const stepV = (hi - lo) > 300 ? 100 : (hi - lo) > 120 ? 50 : 20;
    let ax = "";
    for (let v = Math.ceil(lo / stepV) * stepV; v <= hi; v += stepV) ax += `<line x1="${padL}" x2="${W - padR}" y1="${Yp(v).toFixed(1)}" y2="${Yp(v).toFixed(1)}" class="grid"/><text x="${padL - 5}" y="${(Yp(v) + 3.5).toFixed(1)}" text-anchor="end">${this._n(v / 1000, 2)}</text>`;
    for (const s of [0, 50, 100]) ax += `<text x="${W - padR + 4}" y="${(Ys(s) + 3.5).toFixed(1)}" class="socax">${s} %</text>`;
    const hrs = Math.max(1, (t1 - T0) / 3600e3), every = hrs > 12 ? 3 : hrs > 4 ? 1 : 0.5;
    const first = Math.ceil(T0 / (every * 3600e3)) * every * 3600e3;
    for (let t = first; t <= t1; t += every * 3600e3) ax += `<line x1="${Xp(t).toFixed(1)}" x2="${Xp(t).toFixed(1)}" y1="${padT}" y2="${H - padB}" class="gridv"/><text x="${Xp(t).toFixed(1)}" y="${H - 6}" text-anchor="middle">${azHHMM(t)}</text>`;
    box.innerHTML = `<svg viewBox="0 0 ${W} ${H}" style="height:${H}px">${soc}${ax}${band}<path class="medp" d="${medP}"/><path class="avgp" d="${avgP}"/>${ln}<line class="cur" x1="0" x2="0" y1="${padT}" y2="${H - padB}"/></svg>`;
    this._tl = { W, padL, padR, t0: T0, t1, Xp };
    leg.innerHTML = lines.map((l) => `<span class="lgi"><i style="background:${l.color}"></i>${this._cellName(tw, mi * per + l.kk)} (${azEsc(l.why)})</span>`).join("")
      + `<span class="lgi"><i class="lb"></i>${this._e("leg.all")}</span><span class="lgi"><i class="lm"></i>${this._e(this._multi ? "leg.med_tower" : "leg.med")}</span><span class="lgi"><i class="ls"></i>${this._e("kpi.soc")}</span>`
      + (S.length ? `<span class="lgi">${this._e("leg.since", { time: azHHMM(S[0].t) })}</span>` : "");
    this._moveCursor();
  },
  _moveCursor() {
    const d = this._dlg, L = this._tl, cur = d && d.querySelector(".dtime .cur");
    if (!cur || !L) return;
    const S = this._tlS || this._series || [];
    const t = this._dt != null && S[this._dt] ? S[this._dt].t : L.t1;
    const x = L.Xp(t).toFixed(1);
    cur.setAttribute("x1", x); cur.setAttribute("x2", x);
    cur.classList.toggle("live", this._dt == null);
  },
});

/* ======================= Wiedergabe „Tag abspielen“ ======================= */
const AZ_B64 = (() => { const a = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_", m = {}; for (let i = 0; i < 64; i++) m[a[i]] = i; return m; })();
const AZ_RP_KEYS = { soc: "soc", power: "p", voltage: "u", temp_min: "tmin", temp_max: "tmax" };
const AZ_LINK_MIN = 50; // V: darunter gilt ein Turm als vom Link getrennt (siehe _towerCut)
const AZ_RP_SPEEDS = [[30, "30 s"], [60, "1 min"], [180, "3 min"]];
const azDay = (t) => { const d = new Date(t); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
const AZ_WD = ["So", "Mo", "Di", "Mi", "Do", "Fr", "Sa"];
const AZ_MON = ["Jänner", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"];

Object.assign(AkkuZellenCard.prototype, {
  _rpOn() { return this._config.replay !== false; },
  // Tagesarchiv nur über die Begleit-Integration (mit Anmeldung); archive: false = ohne Archiv
  _rpBase() { const a = this._config.archive; return a === false || a === "false" || !this._hasLogger() ? null : `${this._lgDom()}/archiv`; },
  async _apiGet(path) { return this._hass.callApi("GET", path); }, // wirft bei 404 – Aufrufer fangen ab
  _rpSample() { const r = this._rp; return r && r.samples && r.samples.length ? r.samples[Math.max(0, Math.min(r.idx, r.samples.length - 1))] : null; },
  // Datumsnamen: Deutsch wie bisher (AZ_WD/AZ_MON, „Jänner“), andere Sprachen über Intl in der Kartensprache
  // (mit der Region von HA, wenn die Grundsprache gleich ist, z. B. en-GB)
  _deNames() { const l = this._lng || "de"; return l === "de" || l === "qps"; },
  _dfmt(t, o) {
    const ha = String(this._lang()), loc = ha.toLowerCase().split(/[-_]/)[0] === this._lng ? ha : this._lng;
    try { return new Intl.DateTimeFormat(loc, o).format(new Date(t)); } catch (e) { return new Date(t).toLocaleDateString(); }
  },
  _rpLabel(t, dayOnly) {
    const d = new Date(t), dd = this._deNames() ? `${AZ_WD[d.getDay()]} ${d.getDate()}.${d.getMonth() + 1}.` : this._dfmt(t, { weekday: "short", day: "numeric", month: "numeric" });
    return dayOnly ? dd : `${dd} ${azHHMM(t)}`;
  },
  async _rpIndex() {
    const base = this._rpBase();
    if (!base) return (this._rpIdx = new Map());
    if (this._rpIdx && Date.now() - this._rpIdxAt < 600e3) return this._rpIdx;
    try {
      let list = [];
      try { list = await this._apiGet(`${base}/index.json`); } catch (e) { list = []; } // noch kein Archiv
      this._rpIdx = new Map((Array.isArray(list) ? list : []).map((e) => [e.day, e]));
    } catch (e) { this._rpIdx = this._rpIdx || new Map(); }
    this._rpIdxAt = Date.now();
    return this._rpIdx;
  },
  // Tag laden: Archiv (Logger/HA-Nacht) und – innerhalb der HA-Verlaufsdauer – HA-Verlauf; HA gewinnt ab seinem ersten Wert
  async _rpOpenDay(day, atEnd) {
    if (!day || this._rpLoading) return;
    this._rpPause();
    this._rpLoading = day; this._rpErr = null; this._sig = ""; this._draw(); this._renderDDays();
    try {
      const idx = await this._rpIndex();
      const today = azDay(Date.now()), hd = Number(this._config.history_days) || 10;
      const ageDays = Math.round((new Date(today + "T12:00:00") - new Date(day + "T12:00:00")) / 86400e3);
      let arch = [], ha = [];
      if (idx.has(day)) arch = await this._rpLoadArchive(day);
      if (ageDays <= hd - 1) ha = await this._rpLoadHA(day);
      let samples = arch;
      if (ha.length) { const f = ha[0].t; samples = arch.filter((x) => x.t < f - 60e3).concat(ha); }
      if (!samples.length) throw new Error(this._t("rp.no_data", { day: this._rpLabel(new Date(day + "T12:00:00").getTime(), true) }));
      this._rp = { day, samples, idx: atEnd ? samples.length - 1 : 0, speed: (this._rp && this._rp.speed) || 60, series: {} };
      if (this._dlg && this._dlg.open) { this._dt = this._rp.idx; this._renderDetail(true); }
    } catch (e) { this._rpErr = e && e.message ? e.message : this._t("rp.err_load"); }
    finally { this._rpLoading = null; this._sig = ""; this._draw(); this._renderDDays(); }
  },
  async _rpLoadArchive(day) {
    const base = this._rpBase(), L = this._layout(), tw = L.towers[0];
    if (!base || !tw) return [];
    let o;
    try { o = await this._apiGet(`${base}/${day.replace(/-/g, "")}.json`); } catch (e) { return []; }
    // Aus Logger-Dateien importierte Tage (src ohne „ha“) haben den Ausgleich in der alten Schreibweise → umrechnen
    const ie = (await this._rpIndex()).get(day), flip = !!ie && !/ha/.test(String(ie.src || ""));
    const out = [];
    // v1: ein Turm; v2: towers = [{t, modules, per}], Zellen Turm für Turm hintereinander, Ausgleich je Turm mit „|“ getrennt
    const meta = Array.isArray(o.towers) && o.towers.length ? o.towers : [{ t: tw.t, modules: tw.modules.length, per: o.per || 32 }];
    for (let i = 0; i < (o.dt || []).length; i++) {
      const s = o.cv[i] || "", cells = [];
      for (let k = 0; k + 1 < s.length; k += 2) cells.push(2000 + (AZ_B64[s[k]] << 6 | AZ_B64[s[k + 1]]));
      const cv = {}, bal = {}, bl = String(o.bal[i] || "").split("|");
      let off = 0;
      meta.forEach((m, j) => {
        const T = L.towers.find((x) => x.t === m.t), per = m.per || o.per || 32;
        if (T) T.modules.forEach((id, k) => { if (k < m.modules) cv[id] = cells.slice(off + k * per, off + (k + 1) * per); });
        bal[m.t] = flip ? azBalFlip(bl[j] || "") : bl[j] || "";
        off += m.modules * per;
      });
      const smp = { t: (o.t0 + o.dt[i]) * 1000, cv, ct: {}, bal, soc: o.soc[i], p: o.p[i], u: o.u[i] != null ? o.u[i] / 10 : null, tmin: o.tmin[i], tmax: o.tmax[i] };
      // ab Archiv 1.8.0 / Integration 1.1.0, nur bei mehreren Türmen: Ladestand (ts) und Link-Spannung (ul ×10) je Turm
      if (meta.length > 1) for (const [k, f] of [["ts", 1], ["ul", 10]]) {
        const r = Array.isArray(o[k]) && o[k][i];
        if (!Array.isArray(r)) continue;
        const v = {};
        meta.forEach((m, j) => { if (r[j] != null && isFinite(r[j])) v[m.t] = r[j] / f; });
        if (Object.keys(v).length) smp[k] = v;
      }
      out.push(smp);
    }
    return out;
  },
  async _rpLoadHA(day) {
    const h = this._hass, c = this._config, L = this._layout();
    if (!h || !h.callWS) return [];
    const a = new Date(day + "T00:00:00"), b = new Date(a.getTime() + 26 * 3600e3); b.setHours(0, 0, 0, 0);
    const end = Math.min(b.getTime(), Date.now());
    const pre = c.prefix || "byd", TW = L.towers.length > 1 ? L.towers.map((x) => ({ t: x.t, soc: `sensor.${pre}_tower_${x.t}_soc_diagnosis`, ul: `sensor.${pre}_tower_${x.t}_output_voltage` })) : [];
    const E = c.entities, ids = [...L.mods.map((x) => x.id), ...L.towers.map((x) => x.balancing), E.soc, E.power, E.voltage, E.temp_min, E.temp_max, ...TW.flatMap((x) => [x.soc, x.ul])]
      .filter((id) => id && h.states && h.states[id]);
    const r = await h.callWS({ type: "history/history_during_period", start_time: a.toISOString(), end_time: new Date(end).toISOString(),
      entity_ids: ids, minimal_response: false, no_attributes: false, significant_changes_only: false }) || {};
    const ser = (id) => (r[id] || []).map((x) => ({ t: (x.lu || x.lc || 0) * 1000, a: x.a || {}, s: x.s }));
    const M = L.mods.map((x) => ({ id: x.id, rows: ser(x.id).filter((y) => Array.isArray(y.a.cell_voltages)).map((y) => ({ t: y.t, cv: y.a.cell_voltages.map(Number), ct: (y.a.cell_temperatures || []).map(Number) })) }));
    const num = (id) => ser(id).map((x) => ({ t: x.t, v: parseFloat(x.s) })).filter((x) => isFinite(x.v));
    const O = { soc: num(E.soc), p: num(E.power), u: num(E.voltage), tmin: num(E.temp_min), tmax: num(E.temp_max) };
    const B = L.towers.map((x) => ({ t: x.t, rows: x.balancing ? ser(x.balancing).map((y) => ({ t: y.t, v: y.s })) : [] }));
    const TR = TW.map((x) => ({ t: x.t, soc: num(x.soc), ul: num(x.ul), ps: { i: 0 }, pu: { i: 0 } }));
    const ts = [...new Set(M.flatMap((m) => m.rows.map((x) => Math.round(x.t / 20000) * 20000)))].filter((t) => t >= a.getTime()).sort((x, y) => x - y);
    const at = (rows, t, ptr) => { while (ptr.i + 1 < rows.length && rows[ptr.i + 1].t <= t + 10000) ptr.i++; const x = rows[ptr.i]; return x && x.t <= t + 10000 ? x : null; };
    const pm = M.map(() => ({ i: 0 })), po = Object.fromEntries(Object.keys(O).map((k) => [k, { i: 0 }])), pb = B.map(() => ({ i: 0 }));
    const out = [];
    for (const t of ts) {
      const cv = {}, ct = {}; let any = false;
      M.forEach((m, i) => { const x = at(m.rows, t, pm[i]); if (x) { cv[m.id] = x.cv; ct[m.id] = x.ct; any = true; } });
      if (!any) continue;
      const smp = { t, cv, ct, bal: {} };
      for (const k of Object.keys(O)) { const x = at(O[k], t, po[k]); smp[k] = x ? x.v : null; }
      B.forEach((x, i) => { const y = at(x.rows, t, pb[i]); smp.bal[x.t] = y ? y.v : null; });
      if (TR.length) {
        smp.ts = {}; smp.ul = {};
        for (const x of TR) { const a1 = at(x.soc, t, x.ps), a2 = at(x.ul, t, x.pu); smp.ts[x.t] = a1 ? a1.v : null; smp.ul[x.t] = a2 ? a2.v : null; }
      }
      out.push(smp);
    }
    return out;
  },
  // Reihe für das Detailfenster (je Turm: cv/ct je Modul, Median des Turms bzw. aller Zellen)
  _rpSeriesFor(t) {
    const r = this._rp;
    if (!r) return [];
    if (r.series[t]) return r.series[t];
    const L = this._layout(), tw = L.towers.find((x) => x.t === t);
    if (!tw) return (r.series[t] = []);
    const multi = L.towers.length > 1;
    r.series[t] = r.samples.map((x) => {
      const cv = tw.modules.map((id) => x.cv[id] || null), ct = tw.modules.map((id) => (x.ct && x.ct[id]) || []);
      const pool = multi ? cv.flat() : Object.values(x.cv).flat();
      return { t: x.t, cv, ct, med: azMedian(pool.filter((v) => v > 1000)), soc: x.soc, bal: x.bal ? x.bal[t] : null };
    });
    return r.series[t];
  },
  _rpSet(i) {
    const r = this._rp;
    if (!r) return;
    r.idx = Math.max(0, Math.min(r.samples.length - 1, Math.round(i)));
    this._sig = ""; this._draw();
    if (this._dlg && this._dlg.open) { this._dt = r.idx; this._renderDetail(false); }
  },
  _rpPlay() {
    const r = this._rp;
    if (!r || this._rpTimer) return;
    if (r.idx >= r.samples.length - 1) r.idx = 0;
    let acc = r.idx;
    const per = () => r.samples.length / ((r.speed || 60) * 10); // Schritte je 100 ms
    this._rpTimer = setInterval(() => {
      if (!this._rp || this._rp !== r) return this._rpPause();
      acc += per();
      if (acc >= r.samples.length - 1) { this._rpSet(r.samples.length - 1); return this._rpPause(); }
      this._rpSet(acc);
    }, 100);
    this._sig = ""; this._draw();
  },
  _rpPause() { if (this._rpTimer) { clearInterval(this._rpTimer); this._rpTimer = null; this._sig = ""; if (this._card) this._draw(); this._renderDDays(); } },
  _rpExit() {
    this._rpPause(); this._rp = null; this._rpErr = null; this._rpCal = false; this._dt = null;
    this._sig = ""; this._draw();
    if (this._dlg && this._dlg.open) { this._renderDetail(true); this._loadHist(false); }
  },
  _rpClick(ev) {
    const gr = ev.target.closest("[data-rpg]");
    if (gr) { this._rpPick(gr, ev.clientX); return true; }
    const el = ev.target.closest("[data-rp],[data-rpday],[data-rpspeed],[data-rpcalnav],[data-day]");
    if (!el) return false;
    if (el.dataset.day && !el.dataset.rpday) { this._rpOpenDay(el.dataset.day); return true; }
    if (el.dataset.rpday) { if (!el.disabled) this._rpOpenDay(el.dataset.rpday, el.dataset.rpday === azDay(Date.now())); this._rpCal = false; return true; }
    if (el.dataset.rpspeed) { if (this._rp) { this._rp.speed = Number(el.dataset.rpspeed); if (this._rpTimer) { this._rpPause(); this._rpPlay(); } } this._sig = ""; this._draw(); return true; }
    if (el.dataset.rpcalnav) { this._rpCalM = (this._rpCalM || 0) + Number(el.dataset.rpcalnav); this._sig = ""; this._draw(); return true; }
    const a = el.dataset.rp;
    if (a === "play") { if (!this._rp) this._rpOpenDay(azDay(Date.now())).then(() => this._rpPlay()); else if (this._rpTimer) this._rpPause(); else this._rpPlay(); }
    else if (a === "live") this._rpExit();
    else if (a === "cal") { this._rpCal = !this._rpCal; this._rpCalM = 0; if (this._rpCal) this._rpIndex().then(() => { this._sig = ""; this._draw(); }); this._sig = ""; this._draw(); }
    else if (a === "prev" || a === "next") { const d = new Date((this._rp ? this._rp.day : azDay(Date.now())) + "T12:00:00"); d.setDate(d.getDate() + (a === "prev" ? -1 : 1)); if (azDay(d) <= azDay(Date.now())) this._rpOpenDay(azDay(d), azDay(d) === azDay(Date.now())); }
    return true;
  },
  _rpAvail(day) {
    const today = azDay(Date.now()), hd = Number(this._config.history_days) || 10;
    const age = Math.round((new Date(today + "T12:00:00") - new Date(day + "T12:00:00")) / 86400e3);
    return (this._rpIdx && this._rpIdx.has(day)) || (age >= 0 && age <= hd - 1);
  },
  _rpBarHtml() {
    if (!this._rpOn()) return "";
    if (!this._rpIdx && !this._rpIdxLoading) { this._rpIdxLoading = true; this._rpIndex().finally(() => { this._rpIdxLoading = false; this._sig = ""; this._draw(); }); }
    const r = this._rp, R = this._rpSample(), today = azDay(Date.now());
    const chips = this._rpChips();
    const playing = !!this._rpTimer, n = r ? r.samples.length : 0;
    const slider = r ? `<input class="rps" type="range" min="0" max="${Math.max(0, n - 1)}" step="1" value="${r.idx}" aria-label="${this._e("rp.slider")}">` : `<span class="rph">${this._e("rp.hint")}</span>`;
    const speed = r ? `<span class="seg rpsp">${AZ_RP_SPEEDS.map(([v, l]) => `<button data-rpspeed="${v}" aria-pressed="${(r.speed || 60) === v}">${l}</button>`).join("")}</span>` : "";
    const status = this._rpStatus();
    return `<div class="rpb${r ? " act" : ""}">
      <div class="rpr">
        <button class="rpbtn" data-rp="play" aria-label="${this._e(playing ? "rp.pause" : "rp.play")}">${playing ? "❚❚" : "▶"}${r ? "" : ` ${this._e("rp.play")}`}</button>
        ${r ? `<button class="rpn" data-rp="prev" aria-label="${this._e("rp.prev")}">‹</button>` : ""}
        ${slider}
        ${r ? `<button class="rpn" data-rp="next" aria-label="${this._e("rp.next")}" ${r.day >= today ? "disabled" : ""}>›</button><span class="rpt">${azEsc(R ? this._rpLabel(R.t) : "")}</span>` : ""}
        ${r ? `<button class="rplive" data-rp="live">${this._e("rp.live")}</button>` : ""}
      </div>
      ${r ? this._rpChartHtml() : ""}<div class="rpr2"><span class="rpdays">${chips.join("")}<button class="rpc cal${this._rpCal ? " on" : ""}" data-rp="cal" title="${this._e("rp.cal")}">📅</button></span>${speed}${status}</div>
      ${this._rpCal ? this._rpCalHtml() : ""}
    </div>`;
  },
  // die letzten 7 Tage als Knöpfe (Punkt = Spreizung laut Tagesarchiv) – in der Leiste der Karte und im Modul-Fenster
  _rpChips() {
    const r = this._rp, today = azDay(Date.now()), chips = [];
    for (let i = 0; i < 7; i++) {
      const d = new Date(); d.setDate(d.getDate() - i);
      const key = azDay(d), lab = i === 0 ? this._e("rp.today") : i === 1 ? this._e("rp.yesterday")
        : this._deNames() ? `${AZ_WD[d.getDay()]} ${d.getDate()}.` : azEsc(this._dfmt(d.getTime(), { weekday: "short", day: "numeric" }));
      const e = this._rpIdx && this._rpIdx.get(key), cls = e ? (e.spMax >= 350 ? "bad" : e.spMax >= 200 ? "warn" : "ok") : "";
      chips.push(`<button data-rpday="${key}" class="rpc ${cls}${r && r.day === key ? " on" : ""}" ${this._rpAvail(key) ? "" : "disabled"} title="${e ? this._e("rp.chip_tip", { sp: e.spMax, lo: this._n(e.lo / 1000, 3) }) : key === today ? this._e("rp.today_tip") : ""}">${lab}</button>`);
    }
    return chips;
  },
  _rpStatus() {
    return this._rpLoading ? `<span class="rpst">${this._e("rp.loading", { day: this._rpLabel(new Date(this._rpLoading + "T12:00:00").getTime(), true) })}</span>` : this._rpErr ? `<span class="rpst bad">${azEsc(this._rpErr)}</span>` : "";
  },
  // Tag-Leiste im Modul-Fenster: „Letzte 24 h“ (live), die letzten 7 Tage, Kalender; bei einem gewählten Tag ‹ ▶ ›.
  // Dieselbe Wiedergabe wie die Leiste der Karte (this._rp) – nach dem Schließen zeigt die Karte den Tag weiter.
  _dDaysHtml() {
    if (!this._rpOn()) return "";
    if (!this._rpIdx && !this._rpIdxLoading) { this._rpIdxLoading = true; this._rpIndex().finally(() => { this._rpIdxLoading = false; this._sig = ""; this._draw(); this._renderDDays(); }); }
    const r = this._rp, today = azDay(Date.now()), playing = !!this._rpTimer;
    const nav = r ? `<span class="ddnav"><button class="rpn" data-dd="prev" aria-label="${this._e("rp.prev")}">‹</button><button class="rpn" data-dd="play" aria-label="${this._e(playing ? "rp.pause" : "rp.play")}">${playing ? "❚❚" : "▶"}</button><button class="rpn" data-dd="next" aria-label="${this._e("rp.next")}" ${r.day >= today ? "disabled" : ""}>›</button></span>` : "";
    return `<div class="ddr"><span class="rpdays"><button class="rpc${r ? "" : " on"}" data-dd="live">${this._e("dlg.last24")}</button>${this._rpChips().join("")}<button class="rpc cal${this._dCal ? " on" : ""}" data-dd="cal" title="${this._e("rp.cal")}">📅</button></span>${nav}${this._rpStatus()}</div>${this._dCal ? this._rpCalHtml() : ""}`;
  },
  _renderDDays() {
    const d = this._dlg, box = d && d.open && d.querySelector(".ddays");
    if (!box) return;
    // mit dem zuletzt gesetzten Text vergleichen: innerHTML kommt vom Browser anders geschrieben zurück, die Leiste
    // wurde sonst bei jedem Schritt am Zeitschieber neu gebaut
    const html = this._dDaysHtml();
    if (box._h !== html) this._dKeep(() => { box._h = html; box.innerHTML = html; box.hidden = !html; });
  },
  _dDaysClick(ev) {
    const el = ev.target.closest(".ddays [data-dd], .ddays [data-rpday], .ddays [data-rpcalnav]");
    if (!el || el.disabled) return !!el;
    if (el.dataset.rpday) { this._dCal = false; this._rpOpenDay(el.dataset.rpday, el.dataset.rpday === azDay(Date.now())); return true; }
    if (el.dataset.rpcalnav) { this._rpCalM = (this._rpCalM || 0) + Number(el.dataset.rpcalnav); this._renderDDays(); return true; }
    const a = el.dataset.dd;
    if (a === "live") { this._dCal = false; if (this._rp) this._rpExit(); else this._renderDDays(); }
    else if (a === "cal") { this._dCal = !this._dCal; if (this._dCal) { this._rpCalM = 0; this._rpIndex().then(() => this._renderDDays()); } this._renderDDays(); }
    else if (a === "play") { if (this._rpTimer) this._rpPause(); else this._rpPlay(); this._renderDDays(); }
    else if ((a === "prev" || a === "next") && this._rp) {
      const x = new Date(this._rp.day + "T12:00:00"); x.setDate(x.getDate() + (a === "prev" ? -1 : 1));
      if (azDay(x) <= azDay(Date.now())) this._rpOpenDay(azDay(x), azDay(x) === azDay(Date.now()));
    }
    return true;
  },
  _rpCalHtml() {
    const now = new Date(), m0 = new Date(now.getFullYear(), now.getMonth() + (this._rpCalM || 0), 1);
    const first = (m0.getDay() + 6) % 7, days = new Date(m0.getFullYear(), m0.getMonth() + 1, 0).getDate();
    const cells = [];
    for (let i = 0; i < first; i++) cells.push(`<span></span>`);
    for (let d = 1; d <= days; d++) {
      const key = azDay(new Date(m0.getFullYear(), m0.getMonth(), d)), e = this._rpIdx && this._rpIdx.get(key), av = this._rpAvail(key);
      const cls = e ? (e.spMax >= 350 ? "bad" : e.spMax >= 200 ? "warn" : "ok") : av ? "ha" : "";
      cells.push(`<button data-rpday="${key}" class="cd ${cls}${this._rp && this._rp.day === key ? " on" : ""}" ${av ? "" : "disabled"} title="${e ? this._e("cal.tip", { sp: e.spMax, lo: this._n(e.lo / 1000, 3), a: this._n(e.socMin), b: this._n(e.socMax) }) : ""}">${d}</button>`);
    }
    const canNext = (this._rpCalM || 0) < 0;
    const de = this._deNames(), mon = de ? `${AZ_MON[m0.getMonth()]} ${m0.getFullYear()}` : azEsc(this._dfmt(m0.getTime(), { month: "long", year: "numeric" }));
    // Wochentage ab Montag (1. 1. 2024 war ein Montag)
    const wds = de ? ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"] : [1, 2, 3, 4, 5, 6, 7].map((k) => azEsc(this._dfmt(new Date(2024, 0, k).getTime(), { weekday: "short" })));
    return `<div class="rpcal"><div class="rpch"><button class="rpn" data-rpcalnav="-1" aria-label="${this._e("cal.prev")}">‹</button><b>${mon}</b><button class="rpn" data-rpcalnav="1" aria-label="${this._e("cal.next")}" ${canNext ? "" : "disabled"}>›</button></div>
      <div class="rpcg">${wds.map((x) => `<span class="cw">${x}</span>`).join("")}${cells.join("")}</div>
      <div class="rpcl"><span><i class="ok"></i>${this._e("cal.ok")}</span><span><i class="warn"></i>200–350 mV</span><span><i class="bad"></i>≥ 350 mV</span><span><i class="ha"></i>${this._e("cal.ha")}</span></div></div>`;
  },
  // Tagesgrafik wie im BYD-Logger: Leistung als rote Balken (linke Achse, − = Laden), SOC als grüne Linie
  // (rechte Achse 0–100 %), Ausgleich als türkise Balken am unteren Rand, senkrechte Linie = Wiedergabe-Zeitpunkt.
  // Der feste Teil wird einmal je Tag/Breite/Sprache gebaut (r._g) – beim Abspielen ändert sich nur der Zeitpunkt.
  _rpChartHtml() {
    const r = this._rp;
    if (!r || !r.samples || !r.samples.length) return "";
    const W = Math.max(260, Math.round((this.clientWidth || 640) - 54)), key = `${W}|${this._lng}|${this._config.power_positive}`;
    if (!r._g || r._g.key !== key) r._g = this._rpChartBuild(W, key);
    const g = r._g, R = this._rpSample();
    let cur = "";
    if (R && R.t >= g.d0 && R.t <= g.d1) {
      const x = g.X(R.t).toFixed(1);
      cur = `<line x1="${x}" x2="${x}" y1="${g.top - 3}" y2="${g.yB + g.BH}" class="cur"/>${R.soc != null && isFinite(R.soc) ? `<circle cx="${x}" cy="${g.Ys(Math.max(0, Math.min(100, R.soc))).toFixed(1)}" r="3.2" class="cd"/>` : ""}`;
    }
    return `<div class="rpg"><svg data-rpg="1" viewBox="0 0 ${W} ${g.H}" style="height:${g.H}px" role="img" aria-label="${this._e("rpg.aria")}"><title>${this._e("rpg.tip")}</title>${g.svg}${cur}</svg>
      <div class="rpgl"><span><i class="p"></i>${this._e("rpg.power")}</span><span><i class="s"></i>${this._e("kpi.soc")}</span>${g.tws.map((t, k) => `<span><i class="ts t${k % 3}"></i>${this._e("rpg.tsoc", { t })}</span>`).join("")}<span><i class="b"></i>${this._e("dk.bal")}</span>${g.zn ? `<span><i class="z"></i>${this._e("rpg.forced")}</span>` : ""}</div></div>`;
  },
  _rpChartBuild(W, key) {
    const r = this._rp, c = this._config, L = this._layout();
    const d0 = new Date(r.day + "T00:00:00").getTime(), e = new Date(d0 + 26 * 3600e3); e.setHours(0, 0, 0, 0);
    const d1 = e.getTime(); // 23/24/25 h (Sommerzeit)
    const narrow = W < 420, padL = narrow ? 38 : 44, padR = narrow ? 28 : 32, top = 14, PH = narrow ? 100 : 120, BH = 7;
    const pw = W - padL - padR, yB = top + PH + 4;
    const nb = Math.max(48, Math.min(288, Math.round(pw / 2.5))), bd = (d1 - d0) / nb, bw = pw / nb;
    const sg = c.power_positive === "charge" ? -1 : 1; // gezeichnet: + = Entladen, − = Laden (wie im BYD-Logger)
    const per = this._per || 32, maxN = {};
    for (const tw of L.towers) maxN[tw.t] = tw.modules.length * per;
    // Stichproben in Spalten zusammenfassen: Leistung und SOC gemittelt, Ausgleich = irgendeine Zelle im Ausgleich
    const B = Array.from({ length: nb }, () => ({ p: 0, pn: 0, s: 0, sn: 0, b: 0, ts: {} }));
    const TWS = L.towers.length > 1 && r.samples.some((x) => x.ts && Object.values(x.ts).some((v) => v != null && isFinite(v))) ? L.towers.map((x) => x.t) : [];
    for (const x of r.samples) {
      if (!(x.t >= d0 && x.t < d1)) continue;
      const b = B[Math.min(nb - 1, Math.floor((x.t - d0) / bd))];
      if (x.p != null && isFinite(x.p)) { b.p += sg * x.p; b.pn++; }
      if (x.soc != null && isFinite(x.soc)) { b.s += x.soc; b.sn++; }
      for (const t of TWS) { const v = x.ts && x.ts[t]; if (v != null && isFinite(v)) { const a = b.ts[t] || (b.ts[t] = [0, 0]); a[0] += v; a[1]++; } }
      let n = 0;
      for (const t in x.bal || {}) for (const k of azBalSet(x.bal[t])) if (k <= (maxN[t] || 0)) n++;
      if (n > b.b) b.b = n;
    }
    const pv = B.filter((b) => b.pn).map((b) => b.p / b.pn);
    let lo = Math.min(0, ...pv), hi = Math.max(0, ...pv);
    const raw = Math.max(hi - lo, 400) / 4, mag = 10 ** Math.floor(Math.log10(raw));
    const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw);
    lo = Math.floor(lo / step) * step; hi = Math.ceil(hi / step) * step;
    if (hi <= lo) hi = lo + step;
    const X = (t) => padL + ((t - d0) / (d1 - d0)) * pw, Yp = (v) => top + ((hi - v) / (hi - lo)) * PH, Ys = (s) => top + ((100 - s) / 100) * PH;
    const kw = Math.max(-lo, hi) >= 10000, f1 = (v) => (Math.abs(v) < 1e-6 ? 0 : v);
    const pLab = (v) => (kw ? this._n(f1(v / 1000), step % 1000 ? 1 : 0) : this._n(f1(v)));
    let s = "";
    // Raster: Leistung links (Nulllinie kräftiger), Stunden senkrecht
    for (let v = lo; v <= hi + step / 2; v += step) {
      const y = Yp(v).toFixed(1);
      s += `<line x1="${padL}" x2="${W - padR}" y1="${y}" y2="${y}" class="${Math.abs(v) < step / 2 ? "g0" : "grid"}"/><text x="${padL - 5}" y="${(Yp(v) + 3.3).toFixed(1)}" text-anchor="end">${pLab(v)}</text>`;
    }
    const hs = narrow ? 6 : 3;
    for (let h = 0; h <= 24; h += hs) {
      const t = h === 24 ? d1 : new Date(new Date(d0).setHours(h, 0, 0, 0)).getTime(), x = X(t).toFixed(1);
      s += `<line x1="${x}" x2="${x}" y1="${top}" y2="${top + PH}" class="grid"/><text x="${x}" y="${yB + BH + 11}" text-anchor="middle">${h}:00</text>`;
    }
    for (const v of [0, 50, 100]) s += `<text x="${W - padR + 5}" y="${(Ys(v) + 3.3).toFixed(1)}" class="sa">${v}</text>`;
    s += `<text x="${padL - 5}" y="${top - 5}" text-anchor="end" class="up">${kw ? "kW" : "W"}</text><text x="${W - padR + 5}" y="${top - 5}" class="us">%</text>`;
    // Leistung: Balken ab der Nulllinie
    const gap = bw > 3 ? 0.7 : bw > 2 ? 0.4 : 0, y0 = Yp(0);
    let pb = "";
    B.forEach((b, i) => {
      if (!b.pn) return;
      const y = Yp(b.p / b.pn), hgt = Math.abs(y - y0);
      if (hgt >= 0.3) pb += `M${(padL + i * bw + gap / 2).toFixed(1)},${Math.min(y, y0).toFixed(1)}h${(bw - gap).toFixed(2)}v${hgt.toFixed(1)}h${(gap - bw).toFixed(2)}z`;
    });
    // SOC: Linie durch die Spaltenmitten, Lücken über 15 min unterbrechen
    let sl = "", last = -99;
    const gapBins = Math.max(1, Math.round(900e3 / bd));
    B.forEach((b, i) => {
      if (!b.sn) return;
      sl += `${i - last > gapBins ? "M" : "L"}${(padL + (i + 0.5) * bw).toFixed(1)},${Ys(Math.max(0, Math.min(100, b.s / b.sn))).toFixed(1)}`;
      last = i;
    });
    // B-064: SOC je Turm als dünne Linien (nur bei mehreren Türmen und wenn der Tag die Werte hat)
    const tl = TWS.map((t, k) => {
      let d = "", l = -99;
      B.forEach((b, i) => { const a = b.ts[t]; if (!a || !a[1]) return; d += `${i - l > gapBins ? "M" : "L"}${(padL + (i + 0.5) * bw).toFixed(1)},${Ys(Math.max(0, Math.min(100, a[0] / a[1]))).toFixed(1)}`; l = i; });
      return d ? `<path d="${d}" class="tsl t${k % 3}"/>` : "";
    }).join("");
    // Ausgleich: zusammenhängende Spalten zu einem Balken
    let bb = "";
    for (let i = 0; i < nb; i++) {
      if (!B[i].b) continue;
      let j = i;
      while (j + 1 < nb && B[j + 1].b) j++;
      bb += `M${(padL + i * bw).toFixed(1)},${yB}h${Math.max(1, (j - i + 1) * bw).toFixed(1)}v${BH}h${(-Math.max(1, (j - i + 1) * bw)).toFixed(1)}z`;
      i = j;
    }
    // Nachladungen bis zur Reserve (Zwangsnachladung): rote Bänder hinter den Balken
    const zn = this._rpForced(r.samples.filter((x) => x.t >= d0 && x.t < d1), sg);
    for (const z of zn) {
      const x1 = X(z.a), x2 = Math.max(x1 + 2, X(z.b));
      s += `<rect x="${x1.toFixed(1)}" y="${top}" width="${(x2 - x1).toFixed(1)}" height="${PH}" class="zn"><title>${azEsc(this._t("rpg.forced_tip", { a: azHHMM(z.a), b: azHHMM(z.b), wh: this._n(z.wh) }))}</title></rect>`;
    }
    s += `<path d="${pb}" class="pb"/>${tl}<path d="${sl}" class="sl"/><rect x="${padL}" y="${yB}" width="${pw}" height="${BH}" rx="1.5" class="bt"/><path d="${bb}" class="bb"/>`;
    return { key, svg: s, W, H: yB + BH + 15, top, yB, BH, padL, pw, d0, d1, X, Ys, zn: zn.length, tws: TWS };
  },
  // Klick/Ziehen in der Tagesgrafik: nächstgelegene Stichprobe zur Zeit unter dem Zeiger
  _rpPick(el, clientX) {
    const r = this._rp, g = r && r._g;
    if (!g || !el || !r.samples.length) return;
    const rc = el.getBoundingClientRect();
    if (!rc.width) return;
    const x = ((clientX - rc.left) * g.W) / rc.width, t = g.d0 + Math.max(0, Math.min(1, (x - g.padL) / g.pw)) * (g.d1 - g.d0);
    const S = r.samples;
    let a = 0, b = S.length - 1;
    while (b - a > 1) { const m = (a + b) >> 1; if (S[m].t <= t) a = m; else b = m; }
    const i = Math.abs(S[a].t - t) <= Math.abs(S[b].t - t) ? a : b;
    this._rpPause();
    if (i !== r.idx) this._rpSet(i);
  },
});

const AZ_DLG_CSS = `
dialog.azd { border: 0; padding: 0; border-radius: 16px; width: min(1100px, 96vw); max-height: 92vh; overflow: hidden; background: var(--card-background-color, #fff); color: var(--primary-text-color); box-shadow: 0 12px 48px rgba(0,0,0,.45); }
dialog.azd::backdrop { background: rgba(0,0,0,.5); }
.dh { display: flex; align-items: center; gap: 8px; padding: 10px 12px; border-bottom: 1px solid var(--divider-color, rgba(127,127,127,.25)); }
.dtl { font-size: 19px; font-weight: 500; min-width: 84px; text-align: center; }
.dn, .dx { font: inherit; font-size: 20px; line-height: 1; width: 40px; height: 40px; border-radius: 10px; border: 1px solid var(--divider-color, rgba(127,127,127,.3)); background: none; color: var(--primary-text-color); cursor: pointer; }
.dn:hover, .dx:hover { background: rgba(127,127,127,.1); }
.dst { margin-left: auto; font-size: 13px; color: var(--secondary-text-color); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.dbody { box-sizing: border-box; padding: 12px 14px 16px; overflow: auto; overscroll-behavior: contain; max-height: calc(92vh - 62px); }
/* Modul-Fenster hält den Zeitschieber selbst an seiner Stelle (_dKeep) – die Verankerung von Chrome/Firefox würde doppelt ausgleichen */
.dbody.dkeep { overflow-anchor: none; }
.dk { display: grid; grid-template-columns: repeat(auto-fill, minmax(130px, 1fr)); gap: 6px; }
.dk .msg { grid-column: 1 / -1; }
.dsec { margin-top: 14px; }
.dsh { display: flex; justify-content: space-between; align-items: baseline; gap: 10px; flex-wrap: wrap; font-size: 14px; font-weight: 500; margin-bottom: 4px; }
.dsh > span:last-child { font-size: 12.5px; font-weight: 400; color: var(--secondary-text-color); }
.dsel { color: var(--primary-text-color) !important; font-variant-numeric: tabular-nums; }
.dbars svg, .dtime svg { display: block; width: 100%; overflow: visible; }
.dbars text, .dtime text { font-size: 10.5px; fill: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
.dbars .grid, .dtime .grid { stroke: var(--divider-color, rgba(127,127,127,.25)); stroke-width: 1; }
.dtime .gridv { stroke: var(--divider-color, rgba(127,127,127,.18)); stroke-width: 1; }
.cb { cursor: pointer; }
.cb rect { fill: color-mix(in srgb, var(--az-ok) 75%, transparent); }
.cb.hi rect { fill: color-mix(in srgb, var(--az-hi) 75%, transparent); }
.cb.warn rect { fill: var(--az-warn); } .cb.bad rect { fill: var(--az-bad); }
.cb.watch > rect:first-of-type { stroke: var(--primary-text-color); stroke-width: 1.2; }
.cb.sel > rect:first-of-type { stroke: var(--primary-color, #03a9f4); stroke-width: 2.5; }
.cb:hover > rect:first-of-type { filter: brightness(1.15); }
.cb.mm rect.mlo { fill: var(--az-mm-lo); } .cb.mm rect.mcur { fill: var(--az-mm-cur); } .cb.mm rect.mhi { fill: var(--az-mm-hi); }
.cb.mm rect.mmf { fill: none; } .cb.mm.watch > rect:first-of-type, .cb.mm.sel > rect:first-of-type { stroke: none; }
.cb.mm.watch rect.mmf { stroke: var(--primary-text-color); stroke-width: 1.2; } .cb.mm.sel rect.mmf { stroke: var(--primary-color, #03a9f4); stroke-width: 2.5; }
.dmml { display: flex; flex-wrap: wrap; gap: 4px 12px; margin-top: 4px; font-size: 12px; color: var(--secondary-text-color); }
.dmml:empty { display: none; }
/* „jetzt“ und Uhrzeit belegen denselben Platz: Die Zeile bricht beim Ziehen am Zeitschieber nicht mal so, mal so um */
.mmx { display: inline-grid; font-variant-numeric: tabular-nums; } .mmx > span { grid-area: 1 / 1; } .mmx > [hidden] { display: block; visibility: hidden; }
.cb rect.balb { fill: var(--az-bal); } .cb circle.bald { fill: var(--az-bal); }
.cb text.val { fill: var(--primary-text-color); font-size: 9.5px; }
.cb text.cn { font-size: 10px; }
.medl { stroke: var(--secondary-text-color); stroke-dasharray: 4 3; stroke-width: 1; }
.avgl { stroke: var(--primary-color, #03a9f4); stroke-dasharray: 1 3; stroke-width: 1.5; opacity: .8; }
.dbars text.ml { fill: var(--secondary-text-color); font-size: 10px; }
.dtime .band { fill: rgba(127,127,127,.22); stroke: none; }
.dtime .soc { fill: color-mix(in srgb, var(--az-bal) 12%, transparent); stroke: none; }
.dtime .socax { font-size: 10px; }
.dtime .medp { fill: none; stroke: var(--secondary-text-color); stroke-dasharray: 4 3; stroke-width: 1; }
.dtime .avgp { fill: none; stroke: var(--primary-color, #03a9f4); stroke-dasharray: 1 3; stroke-width: 1.5; opacity: .8; }
.dtime .cl { fill: none; stroke-width: 1.8; stroke-linejoin: round; }
.dtime .cl.sel { stroke-width: 2.6; }
.dtime .cur { stroke: var(--primary-text-color); stroke-width: 1.5; opacity: .75; }
.dtime .cur.live { opacity: 0; }
.dtime svg { cursor: crosshair; }
.dleg { display: flex; flex-wrap: wrap; gap: 4px 12px; }
.lgi { display: inline-flex; align-items: center; gap: 5px; }
.lgi i { width: 14px; height: 3px; border-radius: 2px; display: inline-block; }
.lgi i.lb { height: 8px; background: rgba(127,127,127,.3); } .lgi i.lm { border-top: 1px dashed var(--secondary-text-color); height: 0; }
.lgi i.ls { height: 8px; background: color-mix(in srgb, var(--az-bal) 25%, transparent); }
.dslider { display: flex; align-items: center; gap: 10px; margin-top: 4px; }
.ddays { margin: 0 0 8px; }
.ddr { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 10px; }
.ddnav { display: inline-flex; gap: 4px; }
.dslider input { flex: 1; accent-color: var(--primary-color, #03a9f4); }
.dlive { font: inherit; font-size: 13px; padding: 5px 12px; border-radius: 8px; border: 1px solid var(--primary-color, #03a9f4); background: color-mix(in srgb, var(--primary-color, #03a9f4) 10%, transparent); color: var(--primary-color, #03a9f4); cursor: pointer; }
/* „Jetzt“ behält seinen Platz, wenn er nicht gebraucht wird: sonst ändert sich die Schieberbreite am rechten Ende
   und der Griff springt unter dem Finger hin und her */
.dlive[hidden] { display: inline-block; visibility: hidden; }
.dhint { font-size: 12px !important; }
.dgrid { display: grid; grid-template-columns: repeat(auto-fill, minmax(70px, 1fr)); gap: 5px; }
.gc { font: inherit; display: flex; flex-direction: column; align-items: flex-start; gap: 0; padding: 5px 7px; border-radius: 9px; border: 1px solid var(--divider-color, rgba(127,127,127,.25)); background: rgba(127,127,127,.04); color: var(--primary-text-color); cursor: pointer; text-align: left; position: relative; }
.gc .gn { font-size: 10.5px; color: var(--secondary-text-color); }
.gc .gv { font-size: 13.5px; font-weight: 500; font-variant-numeric: tabular-nums; }
.gc .gd { font-size: 11px; color: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
.gc.warn { background: color-mix(in srgb, var(--az-warn) 16%, transparent); border-color: color-mix(in srgb, var(--az-warn) 55%, transparent); }
.gc.bad { background: color-mix(in srgb, var(--az-bad) 16%, transparent); border-color: color-mix(in srgb, var(--az-bad) 55%, transparent); }
.gc.hi { background: color-mix(in srgb, var(--az-hi) 12%, transparent); }
.gc.bal::after { content: ""; position: absolute; top: 6px; right: 6px; width: 6px; height: 6px; border-radius: 50%; background: var(--az-bal); }
.gc.watch { box-shadow: inset 0 0 0 1px var(--primary-text-color); }
.gc.sel { outline: 2.5px solid var(--primary-color, #03a9f4); outline-offset: 0; }
.dtemp { display: flex; flex-wrap: wrap; gap: 5px; }
.tc { display: inline-flex; flex-direction: column; align-items: center; min-width: 52px; padding: 4px 6px; border-radius: 8px; font-size: 13px; font-weight: 500; font-variant-numeric: tabular-nums; background: rgba(127,127,127,.08); }
.tc small { font-size: 10px; font-weight: 400; color: var(--secondary-text-color); }
.tc.ok { background: color-mix(in srgb, var(--az-ok) 12%, transparent); } .tc.warn { background: color-mix(in srgb, var(--az-warn) 18%, transparent); }
.tc.bad { background: color-mix(in srgb, var(--az-bad) 18%, transparent); } .tc.cold { background: color-mix(in srgb, var(--az-hi) 15%, transparent); }
@media (max-width: 700px) {
  /* Vollbild am Handy: HA nutzt viewport-fit=cover – Kopfzeile (✕) nicht unter Statusleiste/Dynamic Island legen */
  dialog.azd { width: 100vw; max-width: 100vw; height: 100dvh; max-height: 100dvh; border-radius: 0; margin: 0; }
  dialog.azd[open] { display: flex; flex-direction: column; }
  .dh { flex: none; padding: calc(10px + env(safe-area-inset-top, 0px)) calc(12px + env(safe-area-inset-right, 0px)) 10px calc(12px + env(safe-area-inset-left, 0px)); }
  .dbody { flex: 1 1 auto; min-height: 0; max-height: none; padding: 10px calc(10px + env(safe-area-inset-right, 0px)) calc(24px + env(safe-area-inset-bottom, 0px)) calc(10px + env(safe-area-inset-left, 0px)); }
  .dk { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .dgrid { grid-template-columns: repeat(4, minmax(0, 1fr)); }
  /* Werte der angetippten Zelle: eigene Zeile mit fester Höhe – sonst wechselt sie beim Ziehen zwischen 1 und 2 Zeilen
     und alles darunter (auch der Zeitschieber) springt */
  .dsh .dsel.val { flex: 1 0 100%; min-height: 2.6em; line-height: 1.3; }
}
`;

const AZ_CSS = `
:host { display: block; --az-ok: #43a047; --az-warn: #f2a900; --az-bad: #e53935; --az-hi: #1e88e5; --az-bal: #00bcd4; --az-rp-p: #e53935; --az-rp-s: #43a047; --az-tw0: #8e24aa; --az-tw1: #fb8c00; --az-tw2: #1e88e5; --az-mm-lo: #e53935; --az-mm-cur: #f2c200; --az-mm-hi: #43a047; }
ha-card { display: block; padding: 14px 16px 12px; container-type: inline-size; }
.hd { font-size: 16px; font-weight: 500; color: var(--primary-text-color); margin-bottom: 10px; }
.msg { color: var(--secondary-text-color); padding: 8px 0; line-height: 1.45; } .msg a { color: var(--primary-color, #03a9f4); white-space: nowrap; }
.stalebar { font-size: 12.5px; line-height: 1.4; margin: 2px 0 8px; padding: 6px 9px; border-radius: 6px; border-left: 3px solid var(--az-warn, #db8b00); background: color-mix(in srgb, var(--az-warn, #db8b00) 10%, transparent); }
.kpis { display: grid; grid-template-columns: repeat(auto-fill, minmax(118px, 1fr)); gap: 6px; }
.k { padding: 6px 9px; border-radius: 10px; border: 1px solid var(--divider-color, rgba(127,127,127,.25)); background: rgba(127,127,127,.04); min-width: 0; }
.kl { font-size: 11.5px; color: var(--secondary-text-color); overflow-wrap: break-word; text-wrap: balance; }
/* zu lange Werte (z. B. „discharging 2.50 kW“) in zwei Zeilen statt abgeschnitten */
.kv { font-size: 15px; font-weight: 500; color: var(--primary-text-color); overflow-wrap: break-word; text-wrap: balance; font-variant-numeric: tabular-nums; }
.kv small { font-size: 11.5px; font-weight: 400; color: var(--secondary-text-color); }
/* zweite Zeile einer Kachel (B-034: „gesamt …“ unter dem Tageswert) */
.ks { font-size: 11.5px; color: var(--secondary-text-color); font-variant-numeric: tabular-nums; overflow-wrap: break-word; margin-top: 1px; }
/* Begründung beim geschätzten SOC: eine Zeile, ganzer Text im Hinweis – sonst wird die Kachel dreizeilig und das Raster springt */
.kv small.why { display: inline-block; max-width: calc(100% - 1.4em); vertical-align: bottom; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.k.warn { border-color: color-mix(in srgb, var(--az-warn) 60%, transparent); background: color-mix(in srgb, var(--az-warn) 10%, transparent); }
.k.bad { border-color: color-mix(in srgb, var(--az-bad) 60%, transparent); background: color-mix(in srgb, var(--az-bad) 10%, transparent); }
.watch-row { display: flex; flex-wrap: wrap; gap: 6px 10px; align-items: center; margin-top: 10px; font-size: 13px; color: var(--primary-text-color); }
.wl { color: var(--secondary-text-color); }
.w { padding: 3px 10px; border-radius: 999px; background: rgba(127,127,127,.1); font-variant-numeric: tabular-nums; }
.w b { font-weight: 500; }
.w.warn { background: color-mix(in srgb, var(--az-warn) 18%, transparent); }
.w.bad { background: color-mix(in srgb, var(--az-bad) 18%, transparent); }
.mods { display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 10px; margin-top: 12px; }
@container (min-width: 900px) { .mods { grid-template-columns: repeat(5, minmax(0, 1fr)); } .kpis { grid-template-columns: repeat(5, minmax(0, 1fr)); } }
/* Kennzahlen: 2 Reihen à 5 Kacheln, alle 10 in einer Reihe erst ab 1400 px (schmaler wären die Werte zu eng) */
@container (min-width: 1400px) { .kpis { grid-template-columns: repeat(10, minmax(0, 1fr)); } }
/* mehrere Türme: längere Zellnamen (T2.M1.15) → eine Reihe erst ab 1600 px */
@container (min-width: 1400px) and (max-width: 1599px) { .kpis.long { grid-template-columns: repeat(5, minmax(0, 1fr)); } }
/* nur bei berechneten Spalten (nicht 5 × 32 Zellen): sehr schmale Module ohne Abweichung und Spannweite */
.mods.cq .mod { container-type: inline-size; }
@container (max-width: 150px) { .mods.cq .mh em, .mods.cq .mf span:nth-child(2) { display: none; } }
/* mehrere Türme: je Turm eine Gruppe mit Kopfzeile */
.tw { margin-top: 12px; }
.tw .mods { margin-top: 6px; }
.twh { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline; gap: 2px 10px; font-size: 13px; color: var(--secondary-text-color); padding: 0 2px; border-bottom: 1px solid var(--divider-color, rgba(127,127,127,.25)); padding-bottom: 3px; font-variant-numeric: tabular-nums; }
.twh b { color: var(--primary-text-color); font-weight: 500; font-size: 14px; }
.twh .lk.cut { color: var(--az-warn); font-weight: 500; }
.mod { border: 1px solid var(--divider-color, rgba(127,127,127,.25)); border-radius: 12px; padding: 8px 10px 6px; min-width: 0; cursor: pointer; }
.mod:hover { border-color: var(--secondary-text-color); }
.mh { display: flex; justify-content: space-between; gap: 8px; font-size: 13px; color: var(--secondary-text-color); white-space: nowrap; }
.mh b { color: var(--primary-text-color); font-weight: 500; }
.mi { display: flex; justify-content: space-between; gap: 8px; font-size: 11.5px; color: var(--secondary-text-color); white-space: nowrap; margin-top: 1px; font-variant-numeric: tabular-nums; }
.mi span:last-child { overflow: hidden; text-overflow: ellipsis; }
.mi.mg { gap: 5px; }
.mi.mg > span:first-child { display: flex; align-items: baseline; gap: 1px; min-width: 0; overflow: hidden; }
.mi.mg .mgt { overflow: hidden; text-overflow: ellipsis; min-width: 0; }
.mi.mg .exp { flex: none; align-self: flex-start; margin-top: 1px; font-size: 8.5px; line-height: 1; opacity: 0.8; }
.mi.mg > span:last-child { flex: none; overflow: visible; }
.mi.mg .mgp { font-size: 9.5px; opacity: 0.8; }
.mi.ml.calc > span:last-child { opacity: 0.75; }
.mh em { font-style: normal; } .mh em.warn { color: var(--az-warn); font-weight: 500; }
.plot { position: relative; height: 120px; margin-top: 6px; border-bottom: 1px solid var(--divider-color, rgba(127,127,127,.3)); }
.bars { position: absolute; inset: 0; display: flex; align-items: flex-end; gap: 1px; }
.b { display: block; flex: 1 1 0; min-width: 1px; border-radius: 2px 2px 0 0; background: color-mix(in srgb, var(--az-ok) 75%, transparent); position: relative; transition: height .6s; }
.b.hi { background: color-mix(in srgb, var(--az-hi) 75%, transparent); }
.b.warn { background: var(--az-warn); }
.b.bad { background: var(--az-bad); }
.b.mm { background: linear-gradient(to top, var(--az-mm-lo) 0 var(--a), var(--az-mm-cur) var(--a) var(--b), var(--az-mm-hi) var(--b) 100%); }
.lg .b.mlo { background: var(--az-mm-lo); } .lg .b.mcur { background: var(--az-mm-cur); } .lg .b.mhi { background: var(--az-mm-hi); }
.scp .mmr { font: inherit; font-size: 11.5px; padding: 3px 9px; border-radius: 8px; border: 1px solid var(--divider-color, rgba(127,127,127,.3)); background: none; color: var(--primary-text-color); cursor: pointer; }
.b.watch { outline: 1.5px solid var(--primary-text-color); outline-offset: 0; }
/* Ausgleich: Punkt über der Zelle … */
.bal-dots .b.bal::after { content: ""; position: absolute; top: -6px; left: 50%; width: 4px; height: 4px; margin-left: -2px; border-radius: 50%; background: var(--az-bal); }
/* … oder türkiser Streifen im Balken (wie im BYD-Logger), 12 % kürzer als die Zelle, damit deren Wert oben sichtbar bleibt */
.bal-bars .b.bal::after { content: ""; position: absolute; top: 12%; bottom: 0; left: 50%; width: max(2px, 40%); transform: translateX(-50%); border-radius: 1px; background: var(--az-bal); }
.med { position: absolute; left: 0; right: 0; border-top: 1px dashed var(--secondary-text-color); opacity: .6; z-index: 1; pointer-events: none; }
.ax { display: flex; gap: 1px; font-size: 9.5px; color: var(--secondary-text-color); margin-top: 2px; }
.ax span { flex: 1 1 0; min-width: 1px; text-align: center; overflow: visible; white-space: nowrap; }
.mf { display: flex; justify-content: space-between; gap: 6px; font-size: 11.5px; color: var(--secondary-text-color); margin-top: 4px; font-variant-numeric: tabular-nums; white-space: nowrap; }
.ft { display: flex; flex-wrap: wrap; gap: 4px 14px; align-items: center; margin-top: 10px; font-size: 11.5px; color: var(--secondary-text-color); }
.lg { display: inline-flex; align-items: center; gap: 5px; }
.lg .b { width: 8px; height: 10px; flex: none; }
.bal-dots .lg .b.bal { background: none; } .bal-dots .lg .b.bal::after { top: 3px; }
.bal-bars .lg .b.bal { background: color-mix(in srgb, var(--az-ok) 75%, transparent); }
.seg { display: inline-flex; border: 1px solid var(--divider-color, rgba(127,127,127,.3)); border-radius: 8px; overflow: hidden; }
.seg button { font: inherit; font-size: 11.5px; display: inline-flex; align-items: center; gap: 5px; padding: 3px 9px; border: 0; background: none; color: var(--secondary-text-color); cursor: pointer; }
.seg button + button { border-left: 1px solid var(--divider-color, rgba(127,127,127,.3)); }
.seg button[aria-pressed="true"] { background: color-mix(in srgb, var(--az-bal) 18%, transparent); color: var(--primary-text-color); }
.seg .sd { width: 5px; height: 5px; border-radius: 50%; background: var(--az-bal); }
.seg .sb { width: 3px; height: 10px; border-radius: 1px; background: var(--az-bal); }
/* feste Breite: sonst bricht „Stand vor 10 s“ an manchen Breiten um und die Seite springt */
.age { margin-left: auto; min-width: 13em; text-align: right; font-variant-numeric: tabular-nums; } .age.bad { color: var(--az-bad); }
.hd .rpbadge { margin-left: 10px; font-size: 12.5px; font-weight: 500; padding: 2px 10px; border-radius: 999px; background: color-mix(in srgb, var(--primary-color, #03a9f4) 16%, transparent); color: var(--primary-color, #03a9f4); }
.rpb { margin: 0 0 10px; padding: 8px 10px; border-radius: 12px; border: 1px solid var(--divider-color, rgba(127,127,127,.25)); }
.rpb.act { border-color: color-mix(in srgb, var(--primary-color, #03a9f4) 45%, transparent); background: color-mix(in srgb, var(--primary-color, #03a9f4) 5%, transparent); }
.rpr { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 8px; min-height: 36px; }
/* Handy: Knopf nie schmaler als sein Text, Erklärtext darf unter den Knopf rutschen */
.rpbtn, .rpn, .rplive { flex: none; }
.rph { flex: 1 1 190px; min-width: 0; }
.rpr2 { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 12px; margin-top: 6px; }
.rpbtn { font: inherit; font-size: 14px; font-weight: 500; min-width: 40px; height: 36px; padding: 0 12px; border-radius: 10px; border: 1px solid var(--primary-color, #03a9f4); background: color-mix(in srgb, var(--primary-color, #03a9f4) 12%, transparent); color: var(--primary-color, #03a9f4); cursor: pointer; white-space: nowrap; }
.rpn { font: inherit; font-size: 18px; width: 32px; height: 32px; border-radius: 8px; border: 1px solid var(--divider-color, rgba(127,127,127,.3)); background: none; color: var(--primary-text-color); cursor: pointer; flex: none; }
.rpn:disabled { opacity: .35; cursor: default; }
.rps { flex: 1; min-width: 80px; accent-color: var(--primary-color, #03a9f4); }
.rph { font-size: 12.5px; color: var(--secondary-text-color); }
.rpt { font-size: 15px; font-weight: 500; font-variant-numeric: tabular-nums; color: var(--primary-text-color); white-space: nowrap; min-width: 108px; text-align: right; }
.rplive { font: inherit; font-size: 12.5px; padding: 5px 12px; border-radius: 8px; border: 1px solid var(--divider-color, rgba(127,127,127,.3)); background: none; color: var(--primary-text-color); cursor: pointer; }
.rpdays { display: flex; flex-wrap: wrap; gap: 4px; }
.rpc { font: inherit; font-size: 12px; padding: 4px 9px; border-radius: 8px; border: 1px solid var(--divider-color, rgba(127,127,127,.3)); background: none; color: var(--primary-text-color); cursor: pointer; position: relative; }
.rpc:disabled { opacity: .35; cursor: default; }
.rpc.on { background: color-mix(in srgb, var(--primary-color, #03a9f4) 20%, transparent); border-color: var(--primary-color, #03a9f4); font-weight: 500; }
.rpc.ok::after, .rpc.warn::after, .rpc.bad::after { content: ""; position: absolute; top: 3px; right: 3px; width: 5px; height: 5px; border-radius: 50%; }
.rpc.ok::after { background: var(--az-ok); } .rpc.warn::after { background: var(--az-warn); } .rpc.bad::after { background: var(--az-bad); }
.rpsp button { font-size: 11.5px; }
.rpst { font-size: 12px; color: var(--secondary-text-color); } .rpst.bad { color: var(--az-bad); }
.rpg { margin-top: 8px; }
.rpg svg { display: block; width: 100%; overflow: visible; cursor: crosshair; touch-action: pan-y; user-select: none; -webkit-user-select: none; -webkit-tap-highlight-color: transparent; }
.rpg text { font-size: 9.5px; fill: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
.rpg .grid { stroke: var(--divider-color, rgba(127,127,127,.25)); stroke-width: 1; }
.rpg .g0 { stroke: var(--secondary-text-color); stroke-width: 1; opacity: .6; }
.rpg .pb { fill: var(--az-rp-p); opacity: .85; }
.rpg .sl { fill: none; stroke: var(--az-rp-s); stroke-width: 2; stroke-linejoin: round; stroke-linecap: round; }
.rpg .bt { fill: rgba(127,127,127,.14); }
.rpg .bb { fill: var(--az-bal); }
.rpg .cur { stroke: var(--primary-text-color); stroke-width: 1.5; opacity: .85; }
.rpg .cd { fill: var(--az-rp-s); stroke: var(--card-background-color, #fff); stroke-width: 1.5; }
.rpg .up { fill: var(--az-rp-p); font-weight: 500; } .rpg .us, .rpg .sa { fill: var(--az-rp-s); } .rpg .us { font-weight: 500; }
.rpgl { display: flex; flex-wrap: wrap; gap: 2px 14px; margin-top: 3px; font-size: 12px; color: var(--secondary-text-color); }
.rpgl i { display: inline-block; width: 10px; height: 10px; margin-right: 5px; border-radius: 2px; vertical-align: -1px; }
.rpgl i.p { background: var(--az-rp-p); opacity: .85; } .rpgl i.b { background: var(--az-bal); }
.rpgl i.z { background: rgba(229,57,53,.4); } .rpg .zn { fill: #e53935; opacity: .16; }
.rpgl i.s { width: 14px; height: 3px; vertical-align: 3px; background: var(--az-rp-s); }
.rpg .tsl { fill: none; stroke-width: 1.4; stroke-linejoin: round; stroke-dasharray: 4 2.5; }
.rpg .tsl.t0 { stroke: var(--az-tw0); } .rpg .tsl.t1 { stroke: var(--az-tw1); } .rpg .tsl.t2 { stroke: var(--az-tw2); }
.rpgl i.ts { width: 14px; height: 0; border-top: 2px dashed; border-radius: 0; vertical-align: 3px; }
.rpgl i.ts.t0 { border-color: var(--az-tw0); } .rpgl i.ts.t1 { border-color: var(--az-tw1); } .rpgl i.ts.t2 { border-color: var(--az-tw2); }
.rpcal { margin-top: 8px; max-width: 340px; }
.rpch { display: flex; align-items: center; justify-content: space-between; margin-bottom: 4px; font-size: 13.5px; }
.rpcg { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 3px; }
.rpcg .cw { font-size: 10.5px; color: var(--secondary-text-color); text-align: center; }
.rpcg .cd { font: inherit; font-size: 12px; height: 30px; border-radius: 7px; border: 1px solid transparent; background: rgba(127,127,127,.06); color: var(--primary-text-color); cursor: pointer; font-variant-numeric: tabular-nums; }
.rpcg .cd:disabled { opacity: .25; cursor: default; }
.rpcg .cd.ok { background: color-mix(in srgb, var(--az-ok) 22%, transparent); } .rpcg .cd.warn { background: color-mix(in srgb, var(--az-warn) 30%, transparent); }
.rpcg .cd.bad { background: color-mix(in srgb, var(--az-bad) 28%, transparent); } .rpcg .cd.ha { background: color-mix(in srgb, var(--primary-color, #03a9f4) 14%, transparent); }
.rpcg .cd.on { border-color: var(--primary-color, #03a9f4); font-weight: 600; }
.rpcl { display: flex; flex-wrap: wrap; gap: 4px 10px; margin-top: 6px; font-size: 11px; color: var(--secondary-text-color); }
.rpcl i { display: inline-block; width: 9px; height: 9px; border-radius: 3px; margin-right: 4px; vertical-align: -1px; }
.rpcl i.ok { background: color-mix(in srgb, var(--az-ok) 45%, transparent); } .rpcl i.warn { background: color-mix(in srgb, var(--az-warn) 55%, transparent); }
.rpcl i.bad { background: color-mix(in srgb, var(--az-bad) 50%, transparent); } .rpcl i.ha { background: color-mix(in srgb, var(--primary-color, #03a9f4) 30%, transparent); }
.kpis.rp .k { border-style: dashed; }
.trs .rpm { stroke: var(--primary-color, #03a9f4); stroke-width: 2; opacity: .5; vector-effect: non-scaling-stroke; }
.trs circle { cursor: pointer; }
@media (max-width: 480px) { .rpt { min-width: 0; font-size: 13px; } .rpbtn { padding: 0 10px; } }
.pollb { font: inherit; font-size: 11.5px; padding: 3px 9px; border-radius: 8px; border: 1px solid var(--divider-color, rgba(127,127,127,.3)); background: none; color: var(--secondary-text-color); cursor: pointer; }
.pollb.on, .pollb:hover { color: var(--primary-text-color); border-color: var(--secondary-text-color); }
.plot .sct, .plot .scb { position: absolute; right: 1px; font-size: 9px; line-height: 1; color: var(--secondary-text-color); background: color-mix(in srgb, var(--card-background-color, #fff) 75%, transparent); padding: 1px 2px; border-radius: 3px; z-index: 2; pointer-events: none; font-variant-numeric: tabular-nums; }
.plot .sct { top: 0; } .plot .scb { bottom: 1px; }
.plot .gl { position: absolute; left: 0; right: 0; border-top: 1px dashed; z-index: 1; pointer-events: none; opacity: .8; }
.plot .gl.gw { border-color: var(--az-bad); } .plot .gl.go { border-color: var(--az-warn); }
.dbars .gline { stroke-width: 1.2; stroke-dasharray: 5 3; } .dbars .gline.gw { stroke: var(--az-bad); } .dbars .gline.go { stroke: var(--az-warn); }
.scp .seg button[aria-pressed="true"] { background: color-mix(in srgb, var(--primary-color, #03a9f4) 20%, transparent); color: var(--primary-text-color); font-weight: 500; }
/* Doppelschieber: zwei übereinanderliegende Schieber, nur die Griffe sind greifbar */
.scd { position: relative; display: inline-block; flex: 1 1 220px; min-width: 180px; height: 26px; }
.scd input { position: absolute; left: 0; top: 0; width: 100%; height: 26px; margin: 0; background: none; pointer-events: none; -webkit-appearance: none; appearance: none; accent-color: var(--primary-color, #03a9f4); }
.scd input::-webkit-slider-runnable-track { height: 4px; border-radius: 2px; background: rgba(127,127,127,.25); }
.scd input + input::-webkit-slider-runnable-track { background: none; }
.scd input::-webkit-slider-thumb { -webkit-appearance: none; pointer-events: auto; width: 18px; height: 18px; margin-top: -7px; border-radius: 50%; background: var(--primary-color, #03a9f4); border: 2px solid var(--card-background-color, #fff); cursor: pointer; }
.scd input::-moz-range-track { height: 4px; border-radius: 2px; background: rgba(127,127,127,.25); }
.scd input + input::-moz-range-track { background: none; }
.scd input::-moz-range-thumb { pointer-events: auto; width: 16px; height: 16px; border-radius: 50%; background: var(--primary-color, #03a9f4); border: 2px solid var(--card-background-color, #fff); cursor: pointer; }
.pollp { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 10px; margin-top: 8px; padding: 8px 10px; border-radius: 10px; background: rgba(127,127,127,.07); font-size: 12.5px; }
.pollp .pl { color: var(--primary-text-color); font-weight: 500; }
.pollp .seg button[aria-pressed="true"] { background: color-mix(in srgb, var(--primary-color, #03a9f4) 20%, transparent); color: var(--primary-text-color); font-weight: 500; }
.pollp .seg button:disabled { opacity: .4; cursor: not-allowed; text-decoration: line-through; }
.pollp .pm { color: var(--primary-text-color); }
.pollp .ph { flex-basis: 100%; font-size: 11.5px; color: var(--secondary-text-color); }
.tr { margin-top: 10px; border: 1px solid var(--divider-color, rgba(127,127,127,.25)); border-radius: 12px; padding: 8px 10px 4px; }
.trh { display: flex; justify-content: space-between; gap: 8px; font-size: 12.5px; color: var(--secondary-text-color); }
.trh span:last-child { color: var(--primary-text-color); font-weight: 500; font-variant-numeric: tabular-nums; }
.msg.small { font-size: 12.5px; padding: 6px 0 4px; }
.trs { display: block; width: 100%; overflow: visible; }
.trs text { font-size: 9.5px; fill: var(--secondary-text-color); }
.trs line { stroke-width: 1; vector-effect: non-scaling-stroke; }
.trs .g0 { stroke: var(--divider-color, rgba(127,127,127,.3)); }
.trs .gw { stroke: var(--az-warn); stroke-dasharray: 3 3; opacity: .7; }
.trs .ga { stroke: var(--az-bad); stroke-dasharray: 3 3; opacity: .7; }
.trs .tl { fill: none; stroke: var(--primary-text-color); stroke-width: 1.5; vector-effect: non-scaling-stroke; opacity: .8; }
.trs circle.po { fill: var(--az-ok); } .trs circle.pw { fill: var(--az-warn); } .trs circle.pa { fill: var(--az-bad); }
`;

/* ======================= BMS-Ereignislog (Paketteil bmslog) ======================= */
// Kategorie eines Ereignisses nach seinem Namen (BMS- und BMU-Codes überschneiden sich, die Namen nicht)
const azBmsCat = (ev) => {
  const e = String(ev || "");
  if (/soc/i.test(e) && /calib|calbr/i.test(e)) return "cal";
  if (/^(start|stop) (dis)?charging$/i.test(e)) return "chg";
  if (/balanc/i.test(e)) return "bal";
  if (/fault|fail|error|alarm|protect|disconnect|watchdog|reset/i.test(e)) return "err";
  return "sys";
};
const AZ_BMS_CATS = ["all", "cal", "chg", "bal", "err", "sys"];
const AZ_BMS_DAYS = ["7", "14", "30", "90", "all"]; // 14 ab 0.37.0 (B-094)

Object.assign(AkkuZellenCard.prototype, {
  _bmsCfg() { const b = this._config.bmslog; return b === false || !this._hasLogger() ? null : { ...AZ_BMS, ...(b && typeof b === "object" ? b : {}), path: `${this._lgDom()}/bmslog` }; },
  _bmsBtnHtml() {
    const b = this._bmsCfg();
    // Sensor des Paketteils bmslog oder – ab Begleit-Integration 0.2.0, die selbst liest – ihr Sensor „letzte Kalibrierung“
    return b && (this._s(b.sensor) || this._s(this._lgEnt("letzte_kalibrierung"))) ? `<button class="pollb bmsb" data-bms-open title="${this._e("bms.title")}">${this._e("bms.btn")}</button>` : "";
  },
  _openBms() {
    const b = this._bmsCfg();
    if (!b) return;
    if (this._bdlg && this._bdlg.isConnected && this._bdlgLng !== (this._lng || "de")) { this._bdlg.remove(); this._bdlg = null; }
    if (!this._bdlg || !this._bdlg.isConnected) {
      const d = azDialog();
      d.className = "azd bmsd";
      d.innerHTML = `<div class="dh"><div class="dtl">${this._e("bms.title")}</div><span class="dst"></span><button class="dx" aria-label="${this._e("dlg.close")}">✕</button></div><div class="dbody"></div>`;
      this._bdlgLng = this._lng || "de";
      this.shadowRoot.appendChild(d);
      d.querySelector(".dx").addEventListener("click", () => d.close());
      d.addEventListener("click", (ev) => {
        if (ev.target === d) { d.close(); return; }
        const v = ev.target.closest("[data-bv]"); if (v) { this._bms.view = v.dataset.bv; this._bmsRender(); if (v.dataset.bv === "months") this._bmsMonthsIdx(); return; }
        const mr = ev.target.closest("[data-bmr]"); if (mr) { this._bms.mr = Number(mr.dataset.bmr); this._bmsRender(); return; }
        const f = ev.target.closest("[data-bf]"); if (f) { this._bms.cat = f.dataset.bf; this._bms.show = 300; this._bmsRender(); return; }
        const p = ev.target.closest("[data-bp]"); if (p) { this._bms.days = p.dataset.bp; this._bms.show = 300; this._bmsRender(); return; }
        if (ev.target.closest("[data-bmore]")) { this._bms.show += 300; this._bmsRender(); return; }
        if (ev.target.closest("[data-bread]")) { this._bmsReadNow(); return; }
        const r = ev.target.closest("[data-bi]"); if (r) { const i = Number(r.dataset.bi); this._bms.open = this._bms.open === i ? null : i; this._bmsRender(); }
      });
      this._bdlg = d;
    }
    this._bms = this._bms || { cat: "all", days: "30", show: 300, open: null };
    if (!this._bdlg.open) this._bdlg.showModal();
    this._bmsRender();
    this._bmsLoad();
  },
  // Liste laden: höchstens alle 5 min neu (die Datei ändert sich stündlich bzw. nach dem täglichen Lesen)
  async _bmsLoad() {
    const b = this._bmsCfg();
    if (!b || this._bmsBusy || (this._bmsD && Date.now() - this._bmsAt < 300e3)) return;
    this._bmsBusy = true;
    try {
      const j = await this._apiGet(b.path), F = j.felder || [];
      const ix = Object.fromEntries(F.map((k, i) => [k, i]));
      j.rows = (j.ereignisse || []).map((a) => { const o = {}; for (const k of F) o[k] = a[ix[k]]; o.ms = Date.parse(String(o.t).replace(" ", "T")); o.cat = azBmsCat(o.event); return o; });
      j.multi = new Set(j.rows.map((o) => o.unit).filter((u) => u > 0)).size > 1; // mehrere Türme: Turm dazuschreiben
      this._bmsD = j; this._bmsErr = null;
    } catch (e) { this._bmsErr = String(e && e.message || e); }
    this._bmsAt = Date.now(); this._bmsBusy = false;
    this._bmsRender();
  },
  async _bmsReadNow() {
    const btn = this._lgEnt("bmslog_lesen");
    if (!btn || this._bmsBusy2 || !this._isAdmin()) return;
    this._bmsBusy2 = true; this._bmsMsg = ""; this._bmsRender();
    try { await this._hass.callService("button", "press", { entity_id: btn }); this._bmsMsg = this._t("bms.read_started"); }
    catch (e) { this._bmsMsg = (e && e.message) || this._t("bms.read_failed"); }
    this._bmsBusy2 = false; this._bmsRender();
    // die Liste entsteht am Ende des Lesens – nach ein paar Minuten neu laden
    clearTimeout(this._bmsRT); clearTimeout(this._bmsRT2);
    this._bmsRT = setTimeout(() => { this._bmsAt = 0; this._bmsLoad(); }, 120e3);
    this._bmsRT2 = setTimeout(() => { this._bmsAt = 0; this._bmsMsg = ""; this._bmsLoad(); }, 360e3);
  },
  // Kalibrierung im BMS-Log (ab 0.29.1): Bei Code 8/9 springt der Ladestand nicht – Byte 9 ist der angezeigte Ladestand
  // (ganze Zahl), Byte 10 das Ziel laut Zellspannung; das BMS führt die Anzeige danach nach. Code 10 („stop“) nennt, was
  // offen blieb. Code 16 setzt an den Enden wirklich auf 1 bzw. 100 % – dort bleibt der Pfeil.
  _bmsCalTxt(code, soc, ziel) { return this._t(Number(code) === 16 ? "bms.soc_jump" : Number(code) === 10 ? "bms.soc_cal_rest" : "bms.soc_cal", { a: soc, b: ziel }); },
  // letzte Feinkalibrierung aus den Zahlen der Zusammenfassung (übersetzt); ohne Liste der fertige Text des Skripts
  _bmsCalLast(Z) { const k = (Z.kalibrierungen || [])[0]; return k && k.soc != null && k.ziel != null ? this._bmsCalTxt(9, k.soc, k.ziel) : Z.letzte_kalibrierung_soc || "–"; },
  _bmsDur(s) { s = Math.abs(Math.round(s)); return s < 90 ? `${s} s` : s < 5400 ? `${Math.round(s / 60)} min` : `${this._n(s / 3600, 1)} h`; },
  // „Uhr gestellt auf …“: Skript und Integration schreiben die rohe Akku-Uhr (UTC) – in Ortszeit wie die Liste (B-052, ab 0.29.2)
  _bmsUtcLocal(s) {
    const ms = Date.parse(String(s).replace(" ", "T") + "Z"), tz = this._hass && this._hass.config && this._hass.config.time_zone;
    if (!isFinite(ms)) return s;
    try { return new Date(ms).toLocaleString("sv-SE", { timeZone: tz || undefined, hour12: false }); } catch (e) { return s; }
  },
  _bmsDetail(o) {
    const n = this._n.bind(this), parts = [];
    if (o.soc != null) parts.push(o.ziel != null && o.cat === "cal" ? this._bmsCalTxt(o.code, o.soc, o.ziel) : this._t("bms.soc", { v: o.soc }));
    if (o.u_bat != null) parts.push(`${n(o.u_bat, 1)} V`);
    if (o.i_a != null && Math.abs(o.i_a) >= 0.05) parts.push(`${n(o.i_a, 1)} A`);
    if (o.u_min_mv != null && o.u_max_mv != null && o.u_min_mv > 1000) parts.push(`${n(o.u_min_mv / 1000, 3)}–${n(o.u_max_mv / 1000, 3)} V`);
    if (o.t_min != null && o.t_max != null && o.t_max > -40 && o.t_max < 90) parts.push(o.t_min === o.t_max ? `${o.t_max} °C` : `${o.t_min}–${o.t_max} °C`);
    // Zusatztext des Skripts: Kalibrierung steht schon oben (übersetzt), „Uhr gestellt auf …“ übersetzen
    const clk = /(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\s*$/.exec(o.info || "");
    // Code 21 (Skript ab Paket 1.31.0): „W1 Cells OverVoltage · Fault 0x0004 · Umax #40 · Umin #11 · Tmax #1 · Tmin #37“.
    // Die Namen der Warnungen bleiben wie bei Be Connect (wie die Ereignisnamen); Nummern bekommen das Modul dazu.
    const nr = /(?:^| · )Umax #(\d+) · Umin #(\d+) · Tmax #(\d+) · Tmin #(\d+)$/.exec(o.info || "");
    if (o.info && (nr || /^(W[123] |Fault 0x)/.test(o.info))) {
      const head = [];
      for (const s of (nr ? o.info.slice(0, nr.index) : o.info).split(" · ").filter(Boolean)) {
        const w = /^W([123]) (.+)$/.exec(s), f = /^Fault (0x[0-9A-Fa-f]+)$/.exec(s);
        head.push(w ? this._t("bms.warn", { n: w[1], w: w[2] }) : f ? this._t("bms.fault", { v: f[1] }) : s);
      }
      parts.unshift(...head); // Warnungen zuerst: sie sind der Anlass des Eintrags
      if (nr) {
        const tw = o.unit > 0 ? o.unit : 1;
        parts.push(this._t("bms.nr_u", { a: this._bmsNr(nr[1], this._per, tw), b: this._bmsNr(nr[2], this._per, tw) }),
          this._t("bms.nr_t", { a: this._bmsNr(nr[3], this._perT, tw), b: this._bmsNr(nr[4], this._perT, tw) }));
      }
    } else if (o.info && !(o.cat === "cal" && o.ziel != null)) parts.push(o.code === 111 && clk ? this._t("bms.clock_set", { t: this._bmsUtcLocal(clk[1]) }) : o.info);
    return parts.join(" · ");
  },
  // Nummer einer Zelle bzw. eines Fühlers aus dem BMS-Log (zählt im Turm durch) – mit Modul, wenn die Karte die Aufteilung kennt
  _bmsNr(n, per, tower) {
    n = Number(n);
    const L = this._bmsLay || (this._bmsLay = this._layout()), cnt = L.mods.filter((x) => x.t === tower).length;
    return per > 1 && cnt && n >= 1 && n <= per * cnt ? this._t("bms.nr_mod", { n, m: Math.ceil(n / per) }) : String(n);
  },
  _bmsRender() {
    const d = this._bdlg, S = this._bms;
    if (!d || !d.open) return;
    this._bmsLay = null; // Aufteilung in Module je Durchgang einmal bestimmen (_bmsNr)
    const body = d.querySelector(".dbody"), J = this._bmsD, st = d.querySelector(".dst");
    if (!J) {
      st.textContent = "";
      // (0.30.0) noch keine Liste: Admins bekommen gleich „Jetzt lesen“ (Knopf der Begleit-Integration), statt eines Verweises auf das Skript
      const rb = this._bmsErr && this._lgEnt("bmslog_lesen") && this._isAdmin()
        ? `<p><button class="pollb" data-bread ${this._bmsBusy2 ? "disabled" : ""}>${this._e("bms.read_now")}</button>${this._bmsMsg ? ` <span class="bnote">${azEsc(this._bmsMsg)}</span>` : ""}</p>` : "";
      body.innerHTML = `<div class="bmsg">${this._bmsErr ? this._e("bms.missing", { url: "/config/byd_hvs_logger/bmslog/ereignisse.json" }) : this._e("bms.loading")}${rb}</div>`;
      return;
    }
    const day = (ms) => this._dfmt(ms, { weekday: "short", day: "2-digit", month: "2-digit", year: "numeric" });
    const hm = (ms) => this._dfmt(ms, { hour: "2-digit", minute: "2-digit" });
    const when = (t) => { const ms = Date.parse(String(t).replace(" ", "T")); return isFinite(ms) ? `${this._dfmt(ms, { day: "2-digit", month: "2-digit", year: "numeric" })} ${hm(ms)}` : String(t || "–"); };
    const Z = J.zusammenfassung || {};
    const gen = Date.parse(J.erzeugt);
    st.textContent = this._t("bms.count", { n: this._n(J.rows.length), t: isFinite(gen) ? `${this._dfmt(gen, { day: "2-digit", month: "2-digit" })} ${hm(gen)}` : "–" });
    // Überblick
    const sum = [];
    if (Z.letzte_kalibrierung) sum.push(this._e("bms.cal_last", { t: when(Z.letzte_kalibrierung), soc: this._bmsCalLast(Z), n: Z.kalibrierungen_30_tage != null ? Z.kalibrierungen_30_tage : "–" }));
    sum.push(Z.letzter_fehler ? this._e("bms.fault_last", { t: Z.letzter_fehler }) : this._e("bms.no_fault"));
    if (Z.akku_uhr_versatz_s != null && Math.abs(Z.akku_uhr_versatz_s) >= 30) sum.push(this._e(Z.akku_uhr_versatz_s > 0 ? "bms.clock_ahead" : "bms.clock_behind", { d: this._bmsDur(Z.akku_uhr_versatz_s) }));
    if (Z.letzter_lauf) sum.push(this._e("bms.run", { t: Z.letzter_lauf }));
    // Zeitplan der Begleit-Integration: nächster Lesevorgang, „Jetzt lesen“ (Admins)
    const sel = this._s(this._lgEnt("bmslog_intervall")), nx = this._s(this._lgEnt("bmslog_naechster")), zl = this._s(this._lgEnt("bmslog_zuletzt"));
    const btn = this._lgEnt("bmslog_lesen"), nxt = nx ? Date.parse(nx.state) : NaN, last = zl ? Date.parse(zl.state) : NaN;
    // Lesevorgang der Begleit-Integration läuft gerade (Attribut liest_gerade, B-051): seit wann – „zuletzt“ ist sein Beginn
    const lk = this._s(this._lgEnt("letzte_kalibrierung")), running = !!(lk && lk.attributes && lk.attributes.liest_gerade);
    let plan = "";
    if (running) plan = this._e("bms.reading", { t: isFinite(last) ? hm(last) : "–" });
    else if (sel && sel.state === "0") plan = this._e("bms.read_off");
    else if (isFinite(nxt)) plan = this._e("bms.next", { t: nxt <= Date.now() ? this._t("bms.next_soon") : `${this._dfmt(nxt, { weekday: "short" })} ${hm(nxt)}`, h: sel ? sel.state : "?" });
    const recent = !running && isFinite(last) && Date.now() - last < 2 * 3600e3 ? this._e("bms.read_recent", { m: Math.max(1, Math.round((Date.now() - last) / 60e3)) }) : "";
    const act = btn && this._isAdmin() ? `<button class="pollb" data-bread ${this._bmsBusy2 || running ? "disabled" : ""}>${this._e("bms.read_now")}</button>${this._bmsMsg ? ` <span class="bnote">${azEsc(this._bmsMsg)}</span>` : recent ? ` <span class="bnote">${recent}</span>` : ""}` : "";
    if (plan || act) sum.push(`<span class="bplan">${plan}${plan && act ? " · " : ""}${act}</span>`);
    // Auswahl
    const lim = S.days === "all" ? -Infinity : Date.now() - Number(S.days) * 86400e3;
    const inDays = J.rows.filter((o) => !(o.ms < lim));
    const cnt = { all: inDays.length }; for (const o of inDays) cnt[o.cat] = (cnt[o.cat] || 0) + 1;
    const rows = S.cat === "all" ? inDays : inDays.filter((o) => o.cat === S.cat);
    const chips = AZ_BMS_CATS.map((k) => `<button data-bf="${k}" aria-pressed="${S.cat === k}" class="bc-${k}">${this._e("bms.f." + k)} <small>${cnt[k] || 0}</small></button>`).join("");
    const per = AZ_BMS_DAYS.map((k) => `<button data-bp="${k}" aria-pressed="${S.days === k}">${this._e("bms.p." + k)}</button>`).join("");
    // Liste, nach Tagen gruppiert
    let html = "", lastDay = "";
    rows.slice(0, S.show).forEach((o, i) => {
      const dd = isFinite(o.ms) ? day(o.ms) : "–";
      if (dd !== lastDay) { html += `<div class="bday">${azEsc(dd)}</div>`; lastDay = dd; }
      const unit = o.unit === 0 ? "BMU" : o.unit > 0 && J.multi ? this._t("tower", { t: o.unit }) : "";
      const det = this._bmsDetail(o), open = S.open === i;
      html += `<div class="brow c-${o.cat}${open ? " open" : ""}" data-bi="${i}"><span class="bt">${isFinite(o.ms) ? hm(o.ms) : ""}</span><span class="be"><i></i>${azEsc(o.code === 21 && o.event === "Events record" ? "Events additional info" : o.event)}${unit ? ` <small>${azEsc(unit)}</small>` : ""}</span><span class="bd">${azEsc(det)}</span>`
        + (open ? `<span class="braw">${this._e("bms.raw")}: ${azEsc(String(o.raw || "").replace(/(..)(?=.)/g, "$1 "))} · Code ${o.code}${o.versatz_s ? ` · ${this._e("bms.offset", { d: this._bmsDur(o.versatz_s) })}` : ""}</span>` : "") + `</div>`;
    });
    if (!rows.length) html = `<div class="bmsg">${this._e("bms.none")}</div>`;
    const more = rows.length > S.show ? `<button class="bmore" data-bmore>${this._e("bms.more", { n: this._n(Math.min(300, rows.length - S.show)) })}</button>` : "";
    const views = `<span class="bseg">${["list", "months"].map((k) => `<button data-bv="${k}" aria-pressed="${(S.view || "list") === k}">${this._e("bms.v." + k)}</button>`).join("")}</span>`;
    if (S.view === "months") {
      body.innerHTML = `<div class="bsum">${sum.map((x) => `<div>${x}</div>`).join("")}</div><div class="bfil">${views}</div>${this._bmsMonthsHtml(J)}`;
      return;
    }
    body.innerHTML = `<div class="bsum">${sum.map((x) => `<div>${x}</div>`).join("")}</div>
      <div class="bfil">${views}<span class="bseg">${chips}</span><span class="bseg">${per}</span></div>
      ${S.days === "all" ? `<div class="bnote">${this._e("bms.p_note", { d: J.tage || 90 })}</div>` : ""}
      <div class="blist">${html}</div>${more}
      <div class="bnote">${this._e("bms.note")}</div>`;
  },
});

/* ======================= Akku-Info (wie die BMS-Tabelle des BYD-Loggers, für 1–3 Türme mit bis zu 8 Modulen) ======================= */
Object.assign(AkkuZellenCard.prototype, {
  _infoBtnHtml() {
    if (this._config.info === false || !this._layout().mods.length) return "";
    return `<button class="pollb bmsb" data-info-open title="${this._e("info.title")}">${this._e("info.btn")}</button>`;
  },
  _openInfo() {
    if (this._idlg && this._idlg.isConnected && this._idlgLng !== (this._lng || "de")) { this._idlg.remove(); this._idlg = null; }
    if (!this._idlg || !this._idlg.isConnected) {
      const d = azDialog();
      d.className = "azd bmsd infod";
      d.innerHTML = `<div class="dh"><div class="dtl">${this._e("info.title")}</div><span class="dst"></span><button class="dx" aria-label="${this._e("dlg.close")}">✕</button></div><div class="dbody"></div>`;
      this._idlgLng = this._lng || "de";
      this.shadowRoot.appendChild(d);
      d.querySelector(".dx").addEventListener("click", () => d.close());
      d.addEventListener("click", (ev) => {
        if (ev.target === d) { d.close(); return; }
        const tb = ev.target.closest("[data-it]"); if (tb) { this._infoT = Number(tb.dataset.it); this._renderInfo(); return; }
        if (ev.target.closest("[data-icopy]")) this._infoCopy();
        if (ev.target.closest("[data-retro]")) { d.close(); this._openRetro(); }
        if (ev.target.closest("[data-hist]")) { d.close(); this._openHist(); }
      });
      this._idlg = d;
    }
    if (!this._idlg.open) this._idlg.showModal();
    this._renderInfo();
  },
  // Werte zusammenstellen: Spalten = Gesamt (bei mehreren Türmen) + je Turm; Module je Turm
  _infoData() {
    const p = this._config.prefix || "byd", D = this._data(), L = D.L, T = L.towers, multi = T.length > 1;
    const S = (k) => this._s(`sensor.${p}_${k}`), V = (k) => { const x = S(k), v = x ? parseFloat(x.state) : NaN; return isFinite(v) ? v : null; };
    const txt = (k) => { const x = S(k); return x && !["unknown", "unavailable", ""].includes(x.state) ? x.state : null; };
    const n = (v, d = 0, u = "") => (v == null ? "–" : `${this._n(v, d)}${u ? ` ${u}` : ""}`);
    const cellStats = (mods) => {
      const all = mods.flatMap((m) => m.cv.map((v, k) => ({ v, m, k })).filter((x) => isFinite(x.v) && x.v > 1000));
      if (!all.length) return null;
      let lo = all[0], hi = all[0];
      for (const x of all) { if (x.v < lo.v) lo = x; if (x.v > hi.v) hi = x; }
      const avg = all.reduce((a, b) => a + b.v, 0) / all.length;
      const name = (x) => this._cellName(x.m.t, (x.m.m - 1) * (this._per || 1) + x.k + 1);
      return { lo: lo.v, hi: hi.v, loN: name(lo), hiN: name(hi), avg, diff: hi.v - lo.v };
    };
    const tempStats = (mods) => { const t = mods.flatMap((m) => m.ct.filter((v) => isFinite(v))); return t.length ? [Math.min(...t), Math.max(...t)] : null; };
    const typ = txt("battery_type"), kwh = AZ_KWH[typ] ? AZ_KWH[typ] * L.mods.length : null;
    const perT = Math.max(...T.map((t) => t.modules.length), 0);
    const cols = [];
    if (multi) cols.push({ key: "all", head: this._t("info.total"), mods: D.mods });
    for (const t of T) cols.push({ key: t.t, t: t.t, head: this._t("info.bms", { t: t.t }), mods: D.mods.filter((m) => m.t === t.t) });
    const pw = V("power"), pwSign = this._config.power_positive === "charge" ? 1 : -1; // + = Laden
    const powTxt = (w) => (w == null ? "–" : Math.abs(w) < 5 ? this._t("pw.idle") : this._t(w * pwSign > 0 ? "pw.charge" : "pw.discharge", { p: `${this._n(Math.abs(w))} W` }));
    const row = (label, fAll, fT, x) => ({ label, x, vals: cols.map((c) => (c.key === "all" || !multi ? fAll(c) : fT ? fT(c.t, c) : "")) }); // x: Erklärung im Bericht (B-100)
    const tw = (t, k) => `tower_${t}_${k}`;
    const cs = (c) => cellStats(c.mods), ts = (c) => tempStats(c.mods);
    const TT = this._totals(), since = TT.src === "energy" && !TT.wait ? this._t("info.src_since", { d: this._monY(TT.from) }) : "";
    const rows = [
      row(this._t("info.serial"), () => txt("serial_number") || "–", () => ""),
      row(this._t("info.type"), () => (typ ? this._t("info.type_val", { type: typ, t: T.length, m: perT, kwh: kwh ? this._n(kwh, 1) : "–" }) : "–"), () => "", "rx.type"),
      row(this._t("info.soc"), () => n(V("state_of_charge"), 1, "%"), (t) => n(V(tw(t, "soc_diagnosis")), 1, "%"), "rx.soc"),
      row(this._t("info.soh"), () => n(V("state_of_health"), 0, "%"), (t) => n(V(tw(t, "state_of_health")), 0, "%"), "rx.soh"),
      row(this._t("info.u_int"), () => n(V("battery_voltage"), 1, "V"), (t) => n(V(tw(t, "battery_voltage")), 1, "V")),
      row(this._t("info.u_link"), () => n(V("output_voltage"), 1, "V"), (t) => n(V(tw(t, "output_voltage")), 1, "V")),
      row(this._t("info.current"), () => n(V("current"), 1, "A"), (t) => n(V(tw(t, "current")), 1, "A")),
      row(this._t("info.power"), () => powTxt(pw), () => ""),
      row(this._t("info.uminmax"), (c) => { const x = cs(c); return x ? { main: `${this._n(x.lo / 1000, 3)} / ${this._n(x.hi / 1000, 3)} V`, sub: `${x.loN} / ${x.hiN}` } : "–"; },
        (t, c) => { const x = cs(c); return x ? { main: `${this._n(x.lo / 1000, 3)} / ${this._n(x.hi / 1000, 3)} V`, sub: `${x.loN} / ${x.hiN}` } : "–"; }, "rx.uminmax"),
      row(this._t("info.uavdiff"), (c) => { const x = cs(c); return x ? `${this._n(x.avg / 1000, 3)} V / ${this._n(x.diff)} mV` : "–"; },
        (t, c) => { const x = cs(c); return x ? `${this._n(x.avg / 1000, 3)} V / ${this._n(x.diff)} mV` : "–"; }, "rx.uavdiff"),
      row(this._t("info.temps"), (c) => { const x = ts(c); return x ? `${this._n(x[0])} / ${this._n(x[1])} °C` : n(V("min_temperature")) + " / " + n(V("max_temperature"), 0, "°C"); },
        (t, c) => { const x = ts(c); return x ? `${this._n(x[0])} / ${this._n(x[1])} °C` : "–"; }, "rx.temps"),
      row(this._t("info.t_bat"), () => n(V("battery_temperature"), 0, "°C"), () => ""),
      // Energie: Akku-Zähler der Energie-Einstellungen (Standard, siehe totals) und darunter die Zähler der BMU (je Turm)
      ...(TT.src === "energy" ? [
        row(this._t("info.charged"), () => (TT.wait ? "…" : { main: n(TT.c, 1, "kWh"), sub: since }), () => "", "rx.e_in"),
        row(this._t("info.discharged"), () => (TT.wait ? "…" : { main: n(TT.d, 1, "kWh"), sub: since }), () => "", "rx.e_out"),
        row(this._t("info.eta"), () => (TT.wait ? "…" : TT.over ? { main: "–", sub: this._t(`kpi.eta_${TT.over}_sub`) } : { main: n(TT.eta, 1, "%"), sub: this._t(TT.months && TT.months.length ? "kpi.eta_bad_sub" : "info.src_energy") }), () => "", "rx.e_eta"),
      ] : []),
      row(this._t(TT.src === "energy" ? "info.bmu_charged" : "info.charged"), () => n(V("charge_total"), 1, "kWh"), (t) => n(V(tw(t, "charge_total")), 1, "kWh"), "rx.bmu_in"),
      row(this._t(TT.src === "energy" ? "info.bmu_discharged" : "info.discharged"), () => n(V("discharge_total"), 1, "kWh"), (t) => n(V(tw(t, "discharge_total")), 1, "kWh"), "rx.bmu_out"),
      row(this._t(TT.src === "energy" ? "info.bmu_eta" : "info.eta"), () => n(V("eta"), 1, "%"), (t) => n(V(tw(t, "eta")), 1, "%"), "rx.bmu_eta"),
      row(this._t("info.bal"), (c) => (D.balKnown ? String([...D.bal].filter((k) => c.key === "all" || Math.floor(k / 1000) === c.t).length) : "–"),
        (t) => (D.balT.has(t) ? String([...D.bal].filter((k) => Math.floor(k / 1000) === t).length) : "–"), "rx.bal"),
      row(this._t("info.fw"), () => `${txt("bmu_firmware") || "–"} / ${txt("bms_firmware") || "–"}`, () => "", "rx.fw"),
      row(this._t("info.pt"), () => txt("param_t") || "–", () => ""), // Parameter-Tabelle des BMS (byd_hvs „Param T“)
      row(this._t("info.state"), () => txt("error_string") || "–", (t) => txt(tw(t, "state_string")) || "–"),
      row(this._t("info.inverter"), () => [txt("inverter_type"), txt("grid_type")].filter(Boolean).join(" · ") || "–", () => ""),
    ];
    // Module je Turm
    const REST = this._rest(null);
    const towers = T.map((t) => {
      const mods = D.mods.filter((m) => m.t === t.t), soc = this._towerSoc(t.t, null);
      const tmed = multi ? azMedian(mods.flatMap((m) => m.cv.filter((v) => v > 1000))) : D.med;
      return { t: t.t, mods: mods.map((m) => {
        const cv = m.cv.filter((v) => isFinite(v) && v > 1000);
        if (!cv.length) return { m: m.m, ok: false };
        const lo = Math.min(...cv), hi = Math.max(...cv), avg = cv.reduce((a, b) => a + b, 0) / cv.length, sum = cv.reduce((a, b) => a + b, 0);
        const tt = m.ct.filter((v) => isFinite(v)), nb = [...D.bal].filter((k) => Math.floor(k / 1000) === t.t && k % 1000 > (m.m - 1) * this._per && k % 1000 <= m.m * this._per).length;
        const e = this._config.soc_estimate === false ? { v: null, why: "" } : this._socEst(soc, avg, tmed, REST);
        const dev = lo - tmed, cls = dev <= -this._config.alarm_mv ? "bad" : dev <= -this._config.warn_mv ? "warn" : "";
        return { m: m.m, ok: true, u: sum / 1000, lo, hi, avg, diff: hi - lo, t: tt.length ? [Math.min(...tt), Math.max(...tt)] : null, nb, soc: e, cls };
      }) };
    });
    // over (B-090): die Erklärung zu „mehr raus als rein“ als Absatz unter der Tabelle – bricht am Handy um
    const note = TT.wait ? "" : this._overTxt(TT, true).join(" ");
    return { cols, rows, towers, multi, upd: D.upd, note, noteWarn: !!note && TT.over !== "young" };
  },
  _renderInfo() {
    const d = this._idlg;
    if (!d || !d.open) return;
    const I = this._infoData(), age = I.upd ? Math.round((Date.now() - I.upd) / 1000) : null;
    this._iSig = JSON.stringify(I);
    d.querySelector(".dst").textContent = age == null ? "" : age < 90 ? this._t("age.s", { n: age }) : this._t("age.min", { n: Math.round(age / 60) });
    const head = `<tr><th></th>${I.cols.map((c) => `<th>${azEsc(c.head)}</th>`).join("")}</tr>`;
    const cell = (v) => (v && typeof v === "object" ? `${azEsc(v.main)}<br><small>${azEsc(v.sub)}</small>` : azEsc(v));
    const body = I.rows.map((r) => `<tr><th>${azEsc(r.label)}</th>${r.vals.map((v) => `<td>${cell(v)}</td>`).join("")}</tr>`).join("");
    if (this._infoT == null || !I.towers.some((t) => t.t === this._infoT)) this._infoT = I.towers.length ? I.towers[0].t : 1;
    const tabs = I.multi ? `<div class="itabs bseg">${I.towers.map((t) => `<button data-it="${t.t}" aria-pressed="${this._infoT === t.t}">${this._e("info.bms", { t: t.t })}</button>`).join("")}</div>` : "";
    const V3 = (v) => this._n(v / 1000, 3);
    const modTab = (tw) => `<div class="imod${tw.t === this._infoT ? "" : " off"}"><div class="ih">${this._e("info.modules")}${I.multi ? ` · ${this._e("info.bms", { t: tw.t })}` : ""}</div>
      <table class="itab"><tr><th>${this._e("info.mod")}</th><th>${this._e("info.col_u")}</th><th>${this._e("info.col_minmax")}</th><th>${this._e("info.col_avdiff")}</th><th>${this._e("info.col_t")}</th><th>${this._e("info.col_bal")}</th><th>${this._e("info.col_soc")}</th></tr>
      ${tw.mods.map((m) => m.ok ? `<tr class="${m.cls}"><th>${m.m}</th><td>${this._n(m.u, 2)} V</td><td>${V3(m.lo)} / ${V3(m.hi)}</td><td>${V3(m.avg)} / ${this._n(m.diff)} mV</td><td>${m.t ? `${this._n(m.t[0])}–${this._n(m.t[1])} °C` : "–"}</td><td>${m.nb || "–"}</td><td title="${azEsc(m.soc.why || "")}">${m.soc.v != null ? `≈ ${this._n(m.soc.v)} %` : "–"}</td></tr>`
        : `<tr><th>${m.m}</th><td colspan="6">${this._e("no_data")}</td></tr>`).join("")}</table></div>`;
    d.querySelector(".dbody").innerHTML = `<table class="itab isum">${head}${body}</table>${I.note ? `<p class="inote${I.noteWarn ? " warn" : ""}">${azEsc(I.note)}</p>` : ""}
      ${tabs}<div class="imods">${I.towers.map(modTab).join("")}</div>
      <div class="ifoot"><button class="bmore" data-icopy>${this._e(this._icopied ? "info.copied" : "info.copy")}</button>${this._config.retrofit === false ? "" : `<button class="bmore" data-retro>${this._e("info.retro")}</button>`}${this._config.history === false ? "" : `<button class="bmore" data-hist>${this._e("info.hist")}</button>`}<span class="bnote">${this._e("info.soc_tip")}</span></div><div class="iver">${azEsc(this._verLine())}</div>${this._noLoggerHtml()}${this._noBalHtml()}${this._moreHintsHtml()}`;
  },
  // Tabelle als Text (Spalten mit Leerzeichen ausgerichtet) – zum Einfügen in Foren
  _infoText() {
    const I = this._infoData(), lines = [];
    const tbl = (rows) => {
      const w = rows[0].map((_, i) => Math.max(...rows.map((r) => String(r[i] ?? "").length)));
      return rows.map((r) => r.map((c, i) => String(c ?? "").padEnd(w[i])).join("  ").trimEnd()).join("\n");
    };
    lines.push(`${this._t("info.title")} – ${this._autoTitle(this._layout())} – ${new Date().toLocaleString(this._lang())}`, "");
    const flat = (v) => (v && typeof v === "object" ? `${v.main} (${v.sub})` : v);
    lines.push(tbl([["", ...I.cols.map((c) => c.head)], ...I.rows.map((r) => [r.label, ...r.vals.map(flat)])]));
    if (I.note) lines.push("", I.note);
    const V3 = (v) => this._n(v / 1000, 3);
    for (const tw of I.towers) {
      lines.push("", `${this._t("info.modules")}${I.multi ? ` · ${this._t("info.bms", { t: tw.t })}` : ""}`);
      lines.push(tbl([[this._t("info.mod"), this._t("info.col_u"), this._t("info.col_minmax"), this._t("info.col_avdiff"), this._t("info.col_t"), this._t("info.col_bal"), this._t("info.col_soc")],
        ...tw.mods.map((m) => (m.ok ? [m.m, `${this._n(m.u, 2)} V`, `${V3(m.lo)} / ${V3(m.hi)}`, `${V3(m.avg)} / ${this._n(m.diff)} mV`, m.t ? `${this._n(m.t[0])}–${this._n(m.t[1])} °C` : "–", m.nb || "–", m.soc.v != null ? `≈ ${this._n(m.soc.v)} %` : "–"]
          : [m.m, this._t("no_data"), "", "", "", "", ""]))]));
    }
    lines.push("", this._verLine());
    return lines.join("\n");
  },
  async _infoCopy() {
    const t = this._infoText();
    let ok = false;
    try { if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(t); ok = true; } } catch (e) { ok = false; }
    if (!ok) { // ohne HTTPS gibt es navigator.clipboard nicht – altes Verfahren über ein Textfeld
      const ta = document.createElement("textarea"); ta.value = t; ta.style.cssText = "position:fixed;opacity:0";
      this._idlg.appendChild(ta); ta.select();
      try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
      ta.remove();
    }
    this._icopied = ok; if (!ok) console.warn("[akku-zellen-card] Kopieren nicht möglich");
    this._renderInfo(); clearTimeout(this._icT); this._icT = setTimeout(() => { this._icopied = false; this._renderInfo(); }, 2000);
  },
});

/* ---------- Modul nachrüsten oder tauschen: zeigt, ob der Akku im BYD-Fenster steht (nur Anzeige, steuert nichts) ----------
   BYD Battery-Box Premium HVS/HVM Service Guideline V1.5, Abschnitte 2.7 und 3.2: neues Modul nur bei 25–35 % einsetzen,
   alle Module eines Turms ±5 %, neue Module kommen mit etwa 30 %. Regelgröße ist der Ladestand des BMS; die Ruhespannung
   ist nur Gegenprobe (zwischen 10 und 95 % ist sie bei LFP zu flach). */
const AZ_RF_FULL = 99;      // „voll geladen“ ab diesem Ladestand (stündliches Maximum der Langzeitstatistik)
const AZ_RF_DAYS = 60;      // so weit zurück wird nach dem letzten Vollladen gesucht
const AZ_RF_FRESH = 7;      // so viele Tage gilt ein Vollladen als „kürzlich“
const AZ_RF_MEAS_MV = 50;
const AZ_RF_BYD = [25, 35];
const AZ_RF_LASTFULL = "input_datetime.akku_zuletzt_voll"; // Vollladen-Wächter (fronius_akku_vollladen), falls vorhanden
// Steuerteil: Helfer der Fronius-Akku-Steuerung (fronius-gen24/akku_steuerung_helfer.yaml); in der Karte mit retrofit: { … } änderbar
const AZ_RF_CTL = { hold: "input_boolean.akku_laden_halten", flag: "input_boolean.akku_halten_ladesperre", marker: "input_boolean.akku_ladesperre_eingriff",
  until: "input_datetime.akku_halten_bis", target: "input_number.akku_ziel_ladestand", before: "input_number.akku_halten_ziel_vorher", mode: "input_select.akku_modus" };  // BYD: neues Modul nur in diesem Ladestand-Bereich einsetzen   // gemessene Spannung je Zelle weicht mehr ab → Hinweis „Messung und Ladestand prüfen“
Object.assign(AkkuZellenCard.prototype, {
  _rfSel() {
    if (this._rf) return this._rf;
    let v = null;
    try { v = JSON.parse(localStorage.getItem("akku-zellen-card:retro") || "null"); } catch (e) { /* privat */ }
    v = v && typeof v === "object" ? v : {};
    return (this._rf = { t: Number(v.t) || 1, ziel: Number.isFinite(Number(v.ziel)) ? Math.max(10, Math.min(90, Math.round(Number(v.ziel)))) : 30, u: typeof v.u === "string" ? v.u : "" });
  },
  _rfSave() { try { localStorage.setItem("akku-zellen-card:retro", JSON.stringify(this._rf)); } catch (e) { /* egal */ } },
  _openRetro() {
    if (this._rdlg && this._rdlg.isConnected && this._rdlgLng !== (this._lng || "de")) { this._rdlg.remove(); this._rdlg = null; }
    if (!this._rdlg || !this._rdlg.isConnected) {
      const d = azDialog();
      d.className = "azd bmsd rfd";
      d.innerHTML = `<div class="dh"><div class="dtl">${this._e("rf.title")}</div><span class="dst"></span><button class="dx" aria-label="${this._e("dlg.close")}">✕</button></div>
        <div class="dbody"><div class="rrule">${this._e("rf.rule")}<small>${this._e("rf.src")}</small></div><div class="rin"></div><div class="rstat"></div><div class="rctlw"></div><div class="rmods"></div>
        <div class="rsteps"><div class="ih">${this._e("rf.steps_h")}</div><ol><li>${this._e("rf.s1")}</li><li>${this._e("rf.s2")}</li><li>${this._e("rf.s3")}</li><li>${this._e("rf.s4")}</li></ol></div></div>`;
      this._rdlgLng = this._lng || "de";
      this.shadowRoot.appendChild(d);
      d.querySelector(".dx").addEventListener("click", () => d.close());
      d.addEventListener("click", (ev) => {
        if (ev.target === d) { d.close(); return; }
        const tb = ev.target.closest("[data-rt]");
        if (tb) { this._rfSel().t = Number(tb.dataset.rt); this._rfSave(); this._rfInputs(); this._renderRetro(); return; }
        if (ev.target.closest("[data-rfgo]")) { this._rfPending = true; this._rfErr = ""; this._renderRetro(true); return; }
        if (ev.target.closest("[data-rfno]")) { this._rfPending = false; this._renderRetro(true); return; }
        if (ev.target.closest("[data-rfyes]")) { this._rfStart(); return; }
        if (ev.target.closest("[data-rfstop]")) { this._rfStop(); return; }
      });
      d.addEventListener("input", (ev) => {
        const f = ev.target.dataset && ev.target.dataset.rf, R = this._rfSel();
        if (f === "ziel") { const v = parseFloat(String(ev.target.value).replace(",", ".")); if (!isFinite(v)) return; R.ziel = Math.max(10, Math.min(90, Math.round(v))); }
        else if (f === "u") R.u = String(ev.target.value).trim();
        else if (f === "until") { this._rfUntil = ev.target.value; this._renderRetro(true); return; }
        else return;
        this._rfSave(); this._renderRetro();
      });
      d.addEventListener("change", (ev) => { if (ev.target.dataset && ev.target.dataset.rf === "ziel") ev.target.value = this._rfSel().ziel; });
      this._rdlg = d;
    }
    if (!this._rdlg.open) this._rdlg.showModal();
    this._rfInputs();
    this._renderRetro();
    this._rfFullLoad();
  },
  // Eingaben nur beim Öffnen und beim Turmwechsel neu bauen – sonst verlöre das Eingabefeld beim Tippen den Fokus
  _rfInputs() {
    const d = this._rdlg; if (!d) return;
    const R = this._rfSel(), T = this._layout().towers;
    if (!T.some((t) => t.t === R.t)) R.t = T.length ? T[0].t : 1;
    const tabs = T.length > 1 ? `<label>${this._e("rf.tower")}<span class="bseg">${T.map((t) => `<button data-rt="${t.t}" aria-pressed="${R.t === t.t}">${this._e("tower", { t: t.t })}</button>`).join("")}</span></label>` : "";
    d.querySelector(".rin").innerHTML = `${tabs}
      <label>${this._e("rf.target")}<span class="rnum"><input data-rf="ziel" type="number" inputmode="numeric" min="10" max="90" step="1" value="${R.ziel}"> %</span><small>${this._e("rf.target_hint")}</small></label>
      <label>${this._e("rf.meas")}<span class="rnum"><input data-rf="u" type="text" inputmode="decimal" placeholder="–" value="${azEsc(R.u)}"> V</span><small>${this._e("rf.meas_hint")}</small></label>`;
  },
  // Letztes Vollladen: stündliches Maximum des Ladestands aus der Langzeitstatistik, sonst Tagesarchiv der Begleit-Integration
  async _rfFullLoad() {
    if (this._rfFullAt && Date.now() - this._rfFullAt < 1800e3) return;
    this._rfFullAt = Date.now();
    const h = this._hass, id = this._config.entities.soc, day = 86400e3;
    let ts = null, src = null, days = 0;
    // Langzeitstatistik reicht oft nicht so weit zurück (z. B. Sensor neu angelegt) – abgedeckte Tage mitzählen
    try {
      const start = new Date(Date.now() - AZ_RF_DAYS * day).toISOString();
      const r = await h.callWS({ type: "recorder/statistics_during_period", start_time: start, period: "hour", statistic_ids: [id], types: ["max"] });
      const rows = (r && r[id]) || [], at = (x) => (typeof x.start === "number" ? x.start : Date.parse(x.start));
      if (rows.length) {
        src = "stat"; days = (Date.now() - at(rows[0])) / day;
        for (const x of rows) if (x.max != null && x.max >= AZ_RF_FULL) { const t = at(x); if (!(ts >= t)) ts = t; }
      }
    } catch (e) { /* keine Statistik */ }
    // nichts gefunden: Tagesarchiv der Begleit-Integration (reicht meist weiter zurück)
    if (ts == null && this._rpBase && this._rpBase()) {
      try {
        const idx = await this._rpIndex();
        let n = 0, t0 = null;
        for (const [d, e] of idx) {
          const t = Date.parse(`${d}T12:00:00`);
          if (!isFinite(t) || Date.now() - t > AZ_RF_DAYS * day) continue;
          n++; if (t0 == null || t < t0) t0 = t;
          if (e && e.socMax >= AZ_RF_FULL && !(ts >= t)) ts = t;
        }
        if (n) { if (ts != null) src = "arch"; else if (t0 != null) days = Math.max(days, (Date.now() - t0) / day); if (!src) src = "arch"; }
      } catch (e) { /* kein Archiv */ }
    }
    this._rfFull = { ts, src, days: Math.round(days) };
    this._renderRetro();
  },
  /* ---------- Steuerteil (nur Fronius GEN24): Laden & Halten auf das Ziel + Ladesperre (Automation fronius_akku_ladesperre) ---------- */
  _rfE() {
    const c = this._config.retrofit;
    return { ...AZ_RF_CTL, ...(c && typeof c === "object" ? c : {}) };
  },
  _rfCtl() {
    const c = this._config.retrofit, E = this._rfE();
    if ((c && typeof c === "object" && c.control === false) || !this._s(E.hold) || !this._s(E.flag)) return null;
    const st = (id) => (this._s(id) || {}).state, num = (id) => { const v = parseFloat(st(id)); return isFinite(v) ? v : null; };
    const u = this._s(E.until), uts = u && u.attributes ? Number(u.attributes.timestamp) : NaN;
    const ps = this._s(this._config.entities.power), p = ps ? parseFloat(ps.state) : NaN, sign = this._config.power_positive === "charge" ? 1 : -1;
    const on = st(E.hold) === "on", flag = st(E.flag) === "on", marker = st(E.marker) === "on", mode = st(E.mode);
    // Sperre greift nach 3 min nicht (Automation „Ladesperre“ fehlt oder ist aus?)
    const lc = (id) => { const x = this._s(id), t = x && Date.parse(x.last_changed); return isFinite(t) ? t : 0; };
    const stuck = on && flag && !marker && mode === "Automatik" && Date.now() - Math.max(lc(E.hold), lc(E.flag), lc(E.mode)) > 180e3;
    return { E, on, flag, marker, mode, target: num(E.target), stuck,
      until: isFinite(uts) && uts > 86400 ? uts * 1000 : null, charging: isFinite(p) && p * sign > 150 };
  },
  _rfUntilDefault() {
    const d = new Date(Date.now() + 24 * 3600e3); d.setMinutes(0, 0, 0);
    const p = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
  },
  _rfCtlHtml(X) {
    const C = this._rfCtl();
    if (!C) return "";
    const admin = this._isAdmin(), dt = (ms) => new Date(ms).toLocaleString(this._lang(), { weekday: "short", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
    const uTxt = C.until ? dt(C.until) : "–", head = `<div class="ih">${this._e("rf.ctl_h")}</div>`;
    const multi = X.multi ? `<div class="bnote">${this._e("rf.ctl_multi")}</div>` : "";
    const err = this._rfErr ? `<div class="rwarn">${this._e("rf.ctl_err", { e: this._rfErr })}</div>` : "";
    if (C.on && C.flag) {
      const ph = C.mode === "Laden aus Netz" ? ["", this._t("rf.ctl_ph_charge", { ziel: this._n(C.target) })]
        : C.marker && C.charging ? ["warn", this._t("rf.ctl_ph_leak")] : C.marker ? ["ok", this._t("rf.ctl_ph_block")]
        : C.stuck ? ["warn", this._t("rf.ctl_ph_stuck")] : ["", this._t("rf.ctl_ph_wait")];
      return `<div class="rctl on">${head}<div class="rcs">${this._e("rf.ctl_run", { ziel: this._n(C.target), until: uTxt })}</div>
        <div class="rcp ${ph[0]}">${azEsc(ph[1])}</div>${err}${admin ? `<div class="rcb"><button class="bmore" data-rfstop>${this._e("rf.ctl_stop")}</button></div>` : ""}${multi}</div>`;
    }
    if (C.on) return `<div class="rctl">${head}<div class="rcs">${this._e("rf.ctl_busy", { until: uTxt })}</div></div>`;
    const stale = C.flag || C.marker ? `<div class="rcp">${this._e("rf.ctl_stale")}</div>` : "";
    const kwh = X.move != null && X.move >= 0.05 ? this._n(X.move, 1) : "0";
    const info = this._t(X.dir === "down" ? "rf.ctl_info_down" : X.dir === "up" ? "rf.ctl_info_up" : "rf.ctl_info_ok", { ziel: X.ziel, kwh });
    if (!admin) return `<div class="rctl">${head}<div class="rcs">${azEsc(info)}</div>${stale}<div class="bnote">${this._e("rf.ctl_admin")}</div>${multi}</div>`;
    const uv = this._rfUntil || this._rfUntilDefault(), uMs = Date.parse(uv);
    const bad = !(isFinite(uMs) && uMs > Date.now() + 300e3);
    const conf = this._rfPending ? `<div class="rconf"><p>${this._e("rf.ctl_confirm", { ziel: X.ziel, until: isFinite(uMs) ? dt(uMs) : "–" })}</p>
        ${bad ? `<div class="rwarn">${this._e("rf.ctl_until_bad")}</div>` : ""}
        <div class="rcb"><button class="bmore rgo" data-rfyes ${bad || this._rfBusy ? "disabled" : ""}>${this._e(this._rfBusy ? "rf.ctl_busy_btn" : "rf.ctl_yes")}</button><button class="bmore" data-rfno>${this._e("rf.ctl_no")}</button></div></div>` : "";
    return `<div class="rctl">${head}<div class="rcs">${azEsc(info)}</div>${stale}
      <div class="rin rin2"><label>${this._e("rf.ctl_until")}<span class="rnum"><input data-rf="until" type="datetime-local" value="${azEsc(uv)}"></span></label>
      ${this._rfPending ? "" : `<button class="bmore" data-rfgo>${this._e("rf.ctl_start")}</button>`}</div>${conf}${err}${multi}</div>`;
  },
  // Ziel, Ende und Ladesperre setzen, abwarten bis HA sie zeigt – erst dann Laden & Halten einschalten
  async _rfStart() {
    const C = this._rfCtl(), R = this._rfSel(), h = this._hass;
    if (!C || !h || C.on || !this._isAdmin()) return;
    const uMs = Date.parse(this._rfUntil || this._rfUntilDefault());
    if (!(uMs > Date.now() + 300e3)) return;
    const E = C.E, call = (d, s, data) => h.callService(d, s, data), p = (n) => String(n).padStart(2, "0"), d = new Date(uMs);
    const st = (id) => (this._s(id) || {}).state, num = (id) => parseFloat(st(id));
    this._rfBusy = true; this._rfErr = ""; this._renderRetro(true);
    try {
      if (!(num(E.before) >= 10) && isFinite(num(E.target))) await call("input_number", "set_value", { entity_id: E.before, value: Math.round(num(E.target)) });
      await call("input_number", "set_value", { entity_id: E.target, value: R.ziel });
      await call("input_datetime", "set_datetime", { entity_id: E.until, datetime: `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:00` });
      await call("input_boolean", "turn_on", { entity_id: E.flag });
      let ok = false;
      for (let i = 0; i < 25 && !ok; i++) {
        const u = this._s(E.until), ts = u && u.attributes ? Number(u.attributes.timestamp) * 1000 : NaN;
        ok = num(E.target) === R.ziel && st(E.flag) === "on" && Math.abs(ts - uMs) < 61e3;
        if (!ok) await new Promise((r) => setTimeout(r, 200));
      }
      if (!ok) throw new Error(this._t("rf.ctl_not_set"));
      await call("input_boolean", "turn_on", { entity_id: E.hold });
      this._rfPending = false;
    } catch (e) { this._rfErr = String((e && e.message) || e); }
    this._rfBusy = false; this._renderRetro(true);
  },
  _rfStop() {
    const C = this._rfCtl();
    if (C && C.on && this._isAdmin()) this._hass.callService("input_boolean", "turn_off", { entity_id: C.E.hold });
  },
  _retroData() {
    const R = this._rfSel(), D = this._data(), T = D.towers, per = this._per || 1;
    const tw = T.find((t) => t.t === R.t) || T[0];
    const t = tw ? tw.t : 1, soc = this._towerSoc(t, null), lo = R.ziel - 5, hi = R.ziel + 5;
    const typS = this._s(`sensor.${this._config.prefix || "byd"}_battery_type`), typ = typS ? typS.state : null;
    const kwh = AZ_KWH[typ] ? AZ_KWH[typ] * D.mods.length : null;
    const dir = soc == null ? "?" : soc > hi ? "down" : soc < lo ? "up" : "ok";
    const byd = soc != null && soc >= AZ_RF_BYD[0] && soc <= AZ_RF_BYD[1]; // Regel der Service Guideline, unabhängig vom eingestellten Ziel
    const move = soc != null && kwh ? (Math.abs(soc - R.ziel) / 100) * kwh : null;
    // Zustand: Ruhe (|P| < 60 W seit ≥ 10 min), kurz in Ruhe, lädt/entlädt
    const ps = this._s(this._config.entities.power), p = ps ? parseFloat(ps.state) : NaN;
    const state = !isFinite(p) ? "?" : Math.abs(p) >= 60 ? "flow" : Date.now() - Date.parse(ps.last_changed) >= 600e3 ? "rest" : "short";
    const mods = D.mods.filter((m) => m.t === t).map((m) => {
      const cv = m.cv.filter((v) => isFinite(v) && v > 1000);
      return cv.length ? { m: m.m, ok: true, u: cv.reduce((a, b) => a + b, 0) / 1000, avg: cv.reduce((a, b) => a + b, 0) / cv.length } : { m: m.m, ok: false };
    });
    const okm = mods.filter((m) => m.ok), tavg = okm.length ? okm.reduce((a, b) => a + b.avg, 0) / okm.length : null;
    const tu = okm.length ? okm.reduce((a, b) => a + b.u, 0) / okm.length : null;
    for (const m of okm) m.d = m.avg - tavg;
    const uIn = parseFloat(String(R.u || "").replace(",", ".")), meas = isFinite(uIn) && uIn > 0 && tavg != null
      ? { u: uIn, avg: (uIn * 1000) / per, d: (uIn * 1000) / per - tavg, du: uIn - tu } : null;
    if (meas) meas.warn = Math.abs(meas.d) > AZ_RF_MEAS_MV;
    // „zuletzt voll“: Helfer des Vollladen-Wächters (Fronius-Teil), sonst Langzeitstatistik bzw. Tagesarchiv
    const hz = this._s(AZ_RF_LASTFULL), hts = hz && hz.attributes && !/00:00:00$/.test(String(hz.state)) ? Number(hz.attributes.timestamp) * 1000 : 0;
    let F = this._rfFull;
    if (hts > 86400e3 && !(F && F.ts >= hts)) F = { ts: hts, src: "stat", days: Math.max((F && F.days) || 0, 2) };
    const full = soc != null && soc >= AZ_RF_FULL ? { now: true } : F ? { ts: F.ts, src: F.src, days: F.days } : null;
    const ctl = this._rfCtl();
    return { ctl: ctl ? [ctl.on, ctl.flag, ctl.marker, ctl.mode, ctl.target, ctl.until, ctl.charging, ctl.stuck] : null, t, multi: T.length > 1, soc, ziel: R.ziel, lo, hi, dir, byd, move, state, p, mods, tavg, meas, full, per, upd: D.upd };
  },
  _renderRetro(ctlOnly) {
    const d = this._rdlg;
    if (!d || !d.open) return;
    const X = this._retroData(), age = X.upd ? Math.round((Date.now() - X.upd) / 1000) : null;
    const cw = d.querySelector(".rctlw"), act = this.shadowRoot.activeElement;
    if (cw && !(act && act.dataset && act.dataset.rf === "until" && cw.contains(act))) cw.innerHTML = this._rfCtlHtml(X);
    if (ctlOnly) return;
    this._rSig = JSON.stringify(X);
    d.querySelector(".dst").textContent = age == null ? "" : age < 90 ? this._t("age.s", { n: age }) : this._t("age.min", { n: Math.round(age / 60) });
    const twn = this._t("tower", { t: X.t }), socTxt = X.soc == null ? "–" : this._n(X.soc, 1);
    const kwh = X.move != null && X.move >= 0.05 ? this._t("rf.kwh", { kwh: this._n(X.move, 1) }) : "";
    const big = X.dir === "ok" && X.byd ? `<div class="rbig ok">✓ ${this._e("rf.ready", { tower: twn, soc: socTxt, lo: X.lo, hi: X.hi })}</div>`
      : X.dir === "ok" ? `<div class="rbig no">${this._e("rf.ready_out", { tower: twn, soc: socTxt, lo: X.lo, hi: X.hi })}</div>`
      : X.dir === "?" ? `<div class="rbig no">${this._e("rf.nosoc")}</div>`
      : `<div class="rbig no">${this._e(X.dir === "down" ? "rf.down" : "rf.up", { tower: twn, soc: socTxt, ziel: X.ziel, kwh })}</div>`;
    const sign = this._config.power_positive === "charge" ? 1 : -1;
    const pw = isFinite(X.p) ? this._t(X.p * sign > 0 ? "pw.charge" : "pw.discharge", { p: `${this._n(Math.abs(X.p))} W` }) : "";
    const st = X.state === "rest" ? ["ok", this._t("rf.st_rest")] : X.state === "short" ? ["warn", this._t("rf.st_short")]
      : X.state === "flow" ? ["warn", this._t("rf.st_flow", { pw })] : ["", this._t("rf.unknown")];
    let full = ["", this._t("rf.unknown"), true];
    if (X.full && X.full.now) full = ["ok", this._t("rf.full_now"), false];
    else if (X.full && X.full.ts != null) {
      const d0 = new Date(); d0.setHours(0, 0, 0, 0);
      const f0 = new Date(X.full.ts); f0.setHours(0, 0, 0, 0);
      const n = Math.round((d0 - f0) / 86400e3), dt = new Date(X.full.ts);
      const txt = n <= 0 && X.full.src === "stat" ? this._t("rf.full_today", { time: dt.toLocaleTimeString(this._lang(), { hour: "2-digit", minute: "2-digit" }) })
        : this._t("rf.full_ago", { n: Math.max(0, n), date: dt.toLocaleDateString(this._lang(), { day: "2-digit", month: "2-digit" }) });
      full = [n <= AZ_RF_FRESH ? "ok" : "warn", txt, n > AZ_RF_FRESH];
    } else if (X.full && X.full.src && X.full.days >= 2) full = ["warn", this._t("rf.full_none", { n: X.full.days }), true];
    const okm = X.mods.filter((m) => m.ok), V3 = (v) => this._n(v / 1000, 3);
    const spread = okm.length > 1 ? [Math.min(...okm.map((m) => m.avg)), Math.max(...okm.map((m) => m.avg))] : null;
    const ic = (c) => `<span class="ri ${c}">${c === "ok" ? "✓" : c === "warn" ? "!" : "–"}</span>`;
    const chk = (c, label, val, tip) => `${ic(c)}<span class="rl">${azEsc(label)}</span><span class="rv">${azEsc(val)}${tip ? `<small>${azEsc(tip)}</small>` : ""}</span>`;
    const sd = (v) => { const r = Math.round(v); return r === 0 ? "0" : `${r > 0 ? "+" : "−"}${this._n(Math.abs(r))}`; };
    const rows = X.mods.map((m) => (m.ok ? `<tr><th>${m.m}</th><td>${this._n(m.u, 2)} V</td><td>${V3(m.avg)} V</td><td>${sd(m.d)} mV</td></tr>` : `<tr><th>${m.m}</th><td colspan="3">${this._e("no_data")}</td></tr>`)).join("");
    const mrow = X.meas ? `<tr class="rnew${X.meas.warn ? " warn" : ""}"><th>${this._e("rf.new_row")}</th><td>${this._n(X.meas.u, 2)} V</td><td>${V3(X.meas.avg)} V</td><td>${sd(X.meas.d)} mV</td></tr>` : "";
    d.querySelector(".rstat").innerHTML = `${big}<div class="rchk">
        ${chk(X.dir === "ok" && X.byd ? "ok" : X.dir === "?" ? "" : "warn", this._t("rf.c_soc", { tower: twn }), X.soc == null ? "–" : this._t("rf.c_soc_val", { soc: socTxt, ziel: X.ziel, lo: X.lo, hi: X.hi }))}
        ${chk(st[0], this._t("rf.c_state"), st[1])}
        ${chk(full[0], this._t("rf.c_full"), full[1], full[2] ? this._t("rf.full_tip") : "")}
        ${spread ? chk("", this._t("rf.c_mods"), this._t("rf.c_mods_val", { lo: V3(spread[0]), hi: V3(spread[1]), d: this._n(spread[1] - spread[0]) })) : ""}
      </div>`;
    d.querySelector(".rmods").innerHTML = `<div class="ih">${this._e("info.modules")}${X.multi ? ` · ${azEsc(twn)}` : ""}</div>
      <table class="itab rtab"><tr><th>${this._e("info.mod")}</th><th>${this._e("rf.col_u")}</th><th>${this._e("rf.col_avg")}</th><th>${this._e("rf.col_d")}</th></tr>${rows}${mrow}</table>
      ${X.meas && X.meas.warn ? `<div class="rwarn">${this._e("rf.meas_warn")}</div>` : ""}
      <div class="bnote rnote">${this._e("rf.meas_note")}</div>`;
  },
});

/* ---------- Verlauf & Bericht: Module beim tiefsten Ladestand des Tages (Tagesarchiv, index.json md/ml) und Zustandsbericht ---------- */
const AZ_HIST_COLORS = ["#1e88e5", "#fb8c00", "#43a047", "#8e24aa", "#00897b", "#6d4c41", "#d81b60", "#7cb342"];
const AZ_HIST_RANGES = [7, 14, 30, 90, 365, 0]; // 0 = alle; 7 und 14 ab 0.37.0 (B-094)
const AZ_HIST_VIEWS = ["mod", "cell", "bal", "cap"]; // Module, Zellen, Ausgleich, Kapazität
const AZ_CMP_SOC = 10; // vergleichbare Tage: tiefster Ladestand höchstens so viel (%), wie im Sensor „Schwächstes Modul“
// Teilung der Achse: höchstens ~6 Linien
const azNiceStep = (r) => [0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000].find((s) => r / s <= 6) || 5000;
Object.assign(AkkuZellenCard.prototype, {
  _openHist() {
    if (this._hdlg && this._hdlg.isConnected && this._hdlgLng !== (this._lng || "de")) { this._hdlg.remove(); this._hdlg = null; }
    if (!this._hdlg || !this._hdlg.isConnected) {
      const d = azDialog();
      d.className = "azd bmsd histd";
      d.innerHTML = `<div class="dh"><div class="dtl">${this._e("hist.title")}</div><span class="dst"></span><button class="dx" aria-label="${this._e("dlg.close")}">✕</button></div><div class="dbody"></div>`;
      this._hdlgLng = this._lng || "de";
      this.shadowRoot.appendChild(d);
      this._xhInit(d);
      d.querySelector(".dx").addEventListener("click", () => d.close());
      d.addEventListener("click", (ev) => {
        if (ev.target === d) { d.close(); return; }
        const b = ev.target.closest("[data-hr],[data-hk],[data-ht],[data-hv],[data-hm],[data-hc]");
        if (b) {
          const H = this._histSel();
          if (b.dataset.hr != null) H.r = Number(b.dataset.hr);
          if (b.dataset.hk) H.k = b.dataset.hk;
          if (b.dataset.ht) { H.t = Number(b.dataset.ht); H.m = null; }
          if (b.dataset.hv) H.v = b.dataset.hv;
          if (b.dataset.hm) H.m = Number(b.dataset.hm);
          if (b.dataset.hc) H.c = b.dataset.hc === "1";
          this._renderHist(); return;
        }
        if (ev.target.closest("[data-hdl]")) { this._reportDownload(); return; }
        if (ev.target.closest("[data-hcopy]")) this._reportCopy();
      });
      this._hdlg = d;
    }
    if (!this._hdlg.open) this._hdlg.showModal();
    this._hIdx = null; this._renderHist();
    this._histLoad();
  },
  _histSel() { return (this._hsel = this._hsel || { r: 90, k: "min", t: 0, v: "mod", m: null, c: true }); },
  async _histLoad() {
    if (!this._rpBase || !this._rpBase()) { this._hIdx = { none: true }; this._renderHist(); return; }
    this._rpIdxAt = 0; // frisch laden: die Kennzahlen können seit dem letzten Laden nachgerechnet worden sein
    const idx = await this._rpIndex();
    const all = [...idx.values()].filter((e) => e && e.day).sort((a, b) => (a.day < b.day ? -1 : 1));
    this._hIdx = { all, days: all.filter((e) => Array.isArray(e.md)) };
    this._renderHist();
    // BMS-Log für Markierungen (Firmware, Modultausch, Fehler) und die Sprünge an den Enden – es geht auch ohne
    if (this._bmsCfg && this._bmsCfg()) { try { await this._bmsLoad(); } catch (e) { /* ohne BMS-Log */ } this._renderHist(); }
    // Zwangsnachladungen aus der Langzeitstatistik (Markierung in den Diagrammen) – im Hintergrund
    this._znLoad();
  },
  _histFrom(range) { return range ? new Date(Date.now() - range * 86400e3).toISOString().slice(0, 10) : ""; },
  // Tage im gewählten Zeitraum; Werte je Modul eines Turms (Index im Archiv = Reihenfolge der Türme)
  _histSeries(ti, kind, range) {
    const H = this._hIdx, all = (H && H.days) || [], key = kind === "avg" ? "md" : "ml";
    const from = this._histFrom(range);
    const days = all.filter((e) => e.day >= from && Array.isArray(e[key]) && Array.isArray(e[key][ti]));
    const nm = Math.max(0, ...days.map((e) => e[key][ti].length));
    return { days, nm, val: (e, m) => { const v = e[key][ti][m]; return Number.isFinite(v) ? v : null; } };
  },
  // Markierungen: Firmware-Update, Seriennummer geändert (Modul getauscht), Fehler – aus dem BMS-Log, je Art und Tag
  // eine – und eigene aus der Konfiguration (history_marks: [{date, text}])
  _histMarks() {
    const out = [], seen = {}, B = this._bmsD;
    for (const o of (B && B.rows) || []) {
      const k = o.code >= 101 && o.code <= 103 ? "fw" : o.code === 106 ? "sn" : o.code === 20 ? "err" : null, day = String(o.t || "").slice(0, 10);
      if (!k || !/^\d{4}-\d{2}-\d{2}$/.test(day)) continue;
      const m = seen[k + day];
      if (m) { m.fail = m.fail || o.code === 103; continue; }
      out.push((seen[k + day] = { day, k, fail: o.code === 103, text: o.event || "" }));
    }
    for (const m of Array.isArray(this._config.history_marks) ? this._config.history_marks : []) {
      const day = String((m && (m.date || m.day)) || "").slice(0, 10);
      if (/^\d{4}-\d{2}-\d{2}$/.test(day)) out.push({ day, k: "own", text: String(m.text || m.label || "") });
    }
    return out.sort((a, b) => (a.day < b.day ? -1 : 1));
  },
  // Sprünge des Ladestands an den Enden (BMS-Log „enden“): kind u = leer (BMS setzt auf 1 %), o = voll (100 %)
  _histEnds() {
    const B = this._bmsD;
    return ((B && B.enden) || []).map((x) => ({ t: x[0], day: String(x[0]).slice(0, 10), kind: x[1], a: x[2], b: x[3], pts: x[1] === "u" ? x[2] - x[3] : x[3] - x[2], mv: x[4] }))
      .filter((x) => /^\d{4}-\d{2}-\d{2}$/.test(x.day) && Number.isFinite(x.pts));
  },
  // SOC-Feinkalibrierungen (Code 9, ganzes Log) aus der BMS-Liste (B-086): angezeigt a, Ziel b, d = a − b (wie „Sprung unten“:
  // positiv = das BMS zeigte mehr, als drin war); rest = folgendes „calibration stop“ (Code 10, nur die letzten 90 Tage) desselben
  // Turms vor der nächsten Kalibrierung; low = binnen 24 h doch noch „leer“ (Code 16 unten) – dann stimmte das Ziel nicht
  _histFine() {
    const B = this._bmsD;
    if (B && this._hfB === B) return this._hf;
    const asc = ((B && B.rows) || []).filter((o) => Number.isFinite(o.ms)).sort((x, y) => x.ms - y.ms), out = [];
    const num = (v) => v != null && v !== "" && Number.isFinite(Number(v));
    for (let i = 0; i < asc.length; i++) {
      const o = asc[i];
      if (Number(o.code) !== 9 || !num(o.soc) || !num(o.ziel)) continue;
      let rest = null;
      for (let j = i + 1; j < asc.length && asc[j].ms - o.ms <= 86400e3; j++) {
        const p = asc[j], c = Number(p.code);
        if (p.unit !== o.unit) continue;
        if (c === 8 || c === 9 || c === 16) break;
        if (c === 10 && num(p.soc) && num(p.ziel)) { rest = { a: Number(p.soc), b: Number(p.ziel) }; break; }
      }
      out.push({ t: o.t, ms: o.ms, day: String(o.t).slice(0, 10), unit: o.unit, a: Number(o.soc), b: Number(o.ziel), d: Number(o.soc) - Number(o.ziel), rest, low: null });
    }
    const E = this._histEnds().filter((x) => x.kind === "u").map((x) => ({ ...x, ms: Date.parse(String(x.t).replace(" ", "T")) }));
    for (const f of out) f.low = E.find((x) => x.ms > f.ms && x.ms - f.ms <= 86400e3) || null;
    this._hfB = B; this._hf = out;
    return out;
  },
  _sgn(v) { return v > 0 ? "+" + this._n(v) : v < 0 ? "−" + this._n(-v) : this._n(0); },
  _fineTip(f) {
    const more = [f.rest && this._t("hist.fine_rest", { a: f.rest.a, b: f.rest.b }), f.low && this._t("hist.fine_low", { a: f.low.a, b: f.low.b })].filter(Boolean);
    const tw = this._bmsD && this._bmsD.multi && f.unit ? ` · ${this._t("tower", { t: f.unit })}` : "";
    return this._t("hist.fine_tip", { date: this._histDay(f.day, true), a: f.a, b: f.b, v: this._sgn(f.d) }) + tw + (more.length ? " · " + more.join(" · ") : "");
  },
  _histDay(day, year) { return new Date(day + "T12:00:00").toLocaleDateString(this._lang(), year ? { day: "2-digit", month: "2-digit", year: "2-digit" } : { day: "2-digit", month: "2-digit" }); },
  // Liniendiagramm als SVG-Text (Fenster und Bericht). S: {days: [{day}], nm, val(e, m), col(m), tip(e, m, v), line(m), dot(m)}
  // opts: fg/grid (Farben), zero (Nulllinie), lo/hi (Achse mindestens), padLo/padHi, hiMin, step(r), dec (Nachkommastellen),
  // hl: [{v, col, label}] waagrechte Linien, marks: _histMarks(), ends: [{day, kind, a, b}] als Striche unten (u) bzw. oben (o)
  _hChart(S, W, Hh, opts = {}) {
    if (!S.days.length || !S.nm) return "";
    const marks = opts.marks || [], padL = 42, padR = 8, padT = marks.length ? 16 : 8, padB = 22, w = W - padL - padR, h = Hh - padT - padB;
    let lo = Infinity, hi = -Infinity;
    for (const e of S.days) for (let m = 0; m < S.nm; m++) { const v = S.val(e, m); if (v != null) { lo = Math.min(lo, v); hi = Math.max(hi, v); } }
    for (const l of opts.hl || []) { lo = Math.min(lo, l.v); hi = Math.max(hi, l.v); }
    if (!isFinite(lo)) return "";
    if (opts.lo != null) lo = Math.min(lo, opts.lo);
    if (opts.hi != null) hi = Math.max(hi, opts.hi);
    lo -= opts.padLo || 0; hi += opts.padHi || 0;
    const step = (opts.step || azNiceStep)(hi - lo);
    lo = Math.floor(lo / step) * step; hi = Math.ceil(hi / step) * step;
    if (opts.hiMin != null) hi = Math.max(hi, opts.hiMin);
    if (hi <= lo) hi = lo + step;
    const t0 = Date.parse(S.days[0].day), t1 = Date.parse(S.days[S.days.length - 1].day), span = Math.max(86400e3, t1 - t0);
    const X = (day) => padL + ((Date.parse(day) - t0) / span) * w, Y = (v) => padT + ((hi - v) / (hi - lo)) * h;
    const fc = opts.fg || "currentColor", grid = opts.grid || "rgba(127,127,127,.25)", dec = opts.dec != null ? opts.dec : step < 1 ? 1 : 0;
    let g = "";
    for (let v = lo; v <= hi + step / 2; v += step) {
      const z = opts.zero && Math.abs(v) < step / 2, y = Y(v).toFixed(1);
      g += `<line x1="${padL}" x2="${W - padR}" y1="${y}" y2="${y}" stroke="${z ? fc : grid}" stroke-width="${z ? 1 : 0.6}" ${z ? 'stroke-dasharray="4 3" opacity=".6"' : ""}/><text x="${padL - 5}" y="${(Y(v) + 3.5).toFixed(1)}" text-anchor="end" font-size="10" fill="${fc}" opacity=".7">${this._n(v, dec)}</text>`;
    }
    g += `<text x="${padL}" y="${Hh - 6}" font-size="10" fill="${fc}" opacity=".7">${this._histDay(S.days[0].day)}</text><text x="${W - padR}" y="${Hh - 6}" text-anchor="end" font-size="10" fill="${fc}" opacity=".7">${this._histDay(S.days[S.days.length - 1].day)}</text>`;
    for (const l of opts.hl || []) {
      const y = Y(l.v).toFixed(1);
      g += `<line x1="${padL}" x2="${W - padR}" y1="${y}" y2="${y}" stroke="${l.col}" stroke-width="1.2" stroke-dasharray="6 4"/>${l.label ? `<text x="${W - padR - 2}" y="${(Y(l.v) - 4).toFixed(1)}" text-anchor="end" font-size="10" fill="${l.col}">${azEsc(l.label)}</text>` : ""}`;
    }
    // Striche für leer/voll laut BMS und Markierungen (Firmware, Modultausch, Fehler, eigene)
    let mk = "", lastX = -99;
    for (const x of opts.ends || []) {
      const ms = Date.parse(x.day);
      if (ms < t0 - 43200e3 || ms > t1 + 43200e3) continue;
      const xx = X(x.day).toFixed(1), y0 = x.kind === "u" ? padT + h : padT, y1 = x.kind === "u" ? y0 - 6 : y0 + 6;
      mk += `<line x1="${xx}" x2="${xx}" y1="${y0}" y2="${y1}" stroke="${fc}" stroke-width="1.3" opacity=".55"><title>${azEsc(`${this._histDay(x.day, true)}: ${this._t(x.kind === "u" ? "hist.mk_u" : "hist.mk_o", { a: x.a, b: x.b })}`)}</title></line>`;
    }
    const mcol = { fw: "#8e24aa", sn: "#00897b", err: "#e53935", own: "#6d4c41" };
    for (const m of marks) {
      const ms = Date.parse(m.day);
      if (ms < t0 - 43200e3 || ms > t1 + 43200e3) continue;
      const x = X(m.day), c = mcol[m.k] || fc, lab = m.k === "own" ? (m.text.length > 14 ? m.text.slice(0, 13) + "…" : m.text) : this._t("hist.mk_" + m.k);
      const tip = `${this._histDay(m.day, true)}: ${m.k === "own" ? m.text : this._t("hist.mk_" + m.k + "_l")}${m.fail ? ` (${this._t("hist.mk_fail")})` : ""}`;
      const show = x - lastX > 26;
      if (show) lastX = x;
      mk += `<g><title>${azEsc(tip)}</title><line x1="${x.toFixed(1)}" x2="${x.toFixed(1)}" y1="${padT}" y2="${padT + h}" stroke="${c}" stroke-width="1.1" stroke-dasharray="3 2" opacity=".85"/>${show ? `<text x="${Math.max(padL + 8, Math.min(W - padR - 8, x)).toFixed(1)}" y="${padT - 4}" text-anchor="middle" font-size="9" fill="${c}">${azEsc(lab)}</text>` : ""}</g>`;
    }
    // Zwangsnachladungen (aus Stundenwerten der Langzeitstatistik): rote Punkte am unteren Rand
    for (const z of opts.forced || []) {
      const ms = Date.parse(z.day);
      if (ms < t0 - 43200e3 || ms > t1 + 43200e3) continue;
      mk += `<g><title>${azEsc(`${this._histDay(z.day, true)}: ${this._t("hist.zn_tip", { n: z.n })}`)}</title><circle cx="${X(z.day).toFixed(1)}" cy="${(padT + h - 11).toFixed(1)}" r="${z.n > 1 ? 3.6 : 2.8}" fill="#e53935" fill-opacity=".85"/></g>`;
    }
    let lines = "";
    for (let m = 0; m < S.nm; m++) {
      const col = S.col(m), line = S.line ? S.line(m) : true, dot = S.dot ? S.dot(m) : "auto";
      let d = "", pts = "", prev = null;
      for (const e of S.days) {
        const v = S.val(e, m);
        if (v == null) { d += " "; continue; }
        if (S.gapDays && prev && Date.parse(e.day) - Date.parse(prev) > S.gapDays * 86400e3) d += " "; // lange Lücke: Linie absetzen
        prev = e.day;
        const x = X(e.day).toFixed(1), y = Y(v).toFixed(1);
        d += `${d && !d.endsWith(" ") ? "L" : "M"}${x},${y}`;
        if (dot === "none") continue;
        const vis = dot === "always" || S.days.length <= 45;
        if (!vis && opts.print) continue; // im Bericht keine unsichtbaren Punkte zum Überfahren
        // im Bericht entfernt das Skript des Werte-Kästchens (B-099) diese Titel, im Fenster der Karte _xhPrep (B-103);
        // ohne Skript (Mail-Vorschau) bleiben sie
        pts += `<circle cx="${x}" cy="${y}" r="${dot === "always" ? 3.4 : vis ? 2.2 : 4}" fill="${col}" fill-opacity="${vis ? 1 : 0}"><title>${azEsc(S.tip(e, m, v))}</title></circle>`;
      }
      if (line && line !== "none") lines += `<path d="${d.trim()}" fill="none" stroke="${col}" stroke-width="${S.width ? S.width(m) : 1.8}"${S.alpha ? ` stroke-opacity="${S.alpha(m)}"` : ""} stroke-linejoin="round"${line === "dash" ? ' stroke-dasharray="6 4"' : ""}/>`;
      lines += pts;
    }
    const xh = this._xhAttr(S, X, padT, padT + h, opts); // Bericht (B-099) und Fenster der Karte (B-103)
    return `<svg viewBox="0 0 ${W} ${Hh}" width="100%" style="max-width:${W}px;display:block" xmlns="http://www.w3.org/2000/svg"${xh}>${g}${mk}${lines}</svg>`;
  },
  /* B-099: Daten für das Werte-Kästchen im Zustandsbericht – je Tag x, Kopf (Datum, Ladestand), Werte je Reihe mit Farbe
     und Klasse (warn/bad, min = schwächster), Markierungen des Tages. Das Skript im Bericht (AZ_XH_JS) zeigt sie an.
     S.xl(m) Name der Reihe, S.xv(v, m, e) Wert als Text (null = nicht zeigen), S.xc(v, m) Klasse, S.xmin schwächsten
     hervorheben, S.xs Ladestand in den Kopf, S.xo Reihenfolge der Reihen im Kästchen (Standard 0 … nm−1). Ohne S.xl: Text
     aus S.tip ohne das Datum vorne. opts: marks, ends, forced wie in _hChart – die Striche/Punkte des Tages als Zeilen. */
  _xhAttr(S, X, top, bottom, opts = {}) {
    const D = { t: +top.toFixed(1), b: +bottom.toFixed(1), l: [], c: [], d: [] }, ord = S.xo || Array.from({ length: S.nm }, (_, m) => m);
    for (const m of ord) { D.l.push(S.xl ? S.xl(m) : ""); D.c.push(S.col(m)); }
    const mk = new Map(), add = (day, t) => mk.set(day, [...(mk.get(day) || []), t]);
    for (const x of opts.marks || []) add(x.day, (x.k === "own" ? x.text : this._t("hist.mk_" + x.k + "_l")) + (x.fail ? ` (${this._t("hist.mk_fail")})` : ""));
    for (const x of opts.ends || []) add(x.day, this._t(x.kind === "u" ? "hist.mk_u" : "hist.mk_o", { a: x.a, b: x.b }));
    for (const z of opts.forced || []) add(z.day, this._t("hist.zn_tip", { n: z.n }));
    for (const e of S.days) {
      const vals = [], cls = [], d1 = this._histDay(e.day, true), d0 = this._histDay(e.day);
      let lo = null, lv = Infinity;
      for (let k = 0; k < ord.length; k++) {
        const m = ord[k], v = S.val(e, m);
        let t = v == null ? null : S.xl ? (S.xv ? S.xv(v, m, e) : this._n(v)) : S.tip(e, m, v);
        if (t != null && !S.xl) for (const d of [d1, d0]) if (t.startsWith(d + ": ")) { t = t.slice(d.length + 2); break; }
        vals.push(t); cls.push(t != null && S.xc ? S.xc(v, m) : "");
        if (t != null && S.xmin && v < lv) { lv = v; lo = k; }
      }
      if (!vals.some((t) => t != null)) continue;
      if (lo != null) cls[lo] = (cls[lo] ? cls[lo] + " " : "") + "min";
      const head = d1 + (S.xs && e.msoc != null ? ` · ${this._t("rep.soc")} ${this._n(e.msoc)} %` : "");
      D.d.push([+X(e.day).toFixed(1), head, vals, cls, mk.get(e.day) || []]);
    }
    return D.d.length ? ` data-xh="${azEsc(JSON.stringify(D))}"` : "";
  },
  // Schwelle als Klasse: tiefste Zelle zum Median (mV) – gelb ab warn_mv, rot ab alarm_mv darunter
  _xhCls(v) { return v <= -this._config.alarm_mv ? "bad" : v <= -this._config.warn_mv ? "warn" : ""; },
  _xhMv(v) { return `${v > 0 ? "+" : v < 0 ? "−" : ""}${this._n(Math.abs(v))} mV`; },
  /* B-103: Werte-Kästchen auch in den Diagrammen des Fensters „Verlauf & Bericht“ – dieselben Daten (data-xh) wie im
     Bericht. Maus: folgt dem Zeiger; Handy: Tippen zeigt es, Tippen daneben oder Scrollen blendet es aus. Das Kästchen liegt
     im Fenster (oberste Ebene des <dialog>, sonst läge es dahinter), position: fixed am Zeiger. Inhalt nur über
     textContent – eigene Markierungen sind Text des Nutzers.
     B-106 (0.41.1): am Handy auch mit dem Finger seitlich wischen (wie im Bericht, Zeiger-Ereignisse; touch-action: pan-y,
     senkrecht scrollt das Fenster weiter). Mit dem Finger steht das Kästchen über dem Finger und bleibt nach dem Loslassen. */
  _xhInit(d) {
    const box = document.createElement("div"), st = { box, cur: null, tp: "" };
    box.className = "xhb";
    d.appendChild(box);
    d._xh = st;
    const svgOf = (ev) => (ev.target && ev.target.closest ? ev.target.closest("svg[data-xh]") : null);
    d.addEventListener("pointermove", (ev) => { st.tp = ev.pointerType; const s = svgOf(ev); if (s) this._xhShow(d, s, ev); else if (st.cur) this._xhHide(d); });
    d.addEventListener("pointerdown", (ev) => { st.tp = ev.pointerType; const s = ev.pointerType !== "mouse" && svgOf(ev); if (s) this._xhShow(d, s, ev); });
    d.addEventListener("pointercancel", () => this._xhHide(d));
    d.addEventListener("mouseleave", () => this._xhHide(d));
    d.addEventListener("click", (ev) => { const s = svgOf(ev); if (s) this._xhShow(d, s, ev); else this._xhHide(d); });
    d.addEventListener("scroll", () => this._xhHide(d), { capture: true, passive: true });
    d.addEventListener("close", () => this._xhHide(d));
  },
  _xhShow(d, svg, ev) {
    const st = d._xh;
    if (!st) return;
    let D = svg.__xh;
    if (!D) { try { D = svg.__xh = JSON.parse(svg.getAttribute("data-xh")); } catch (e) { return; } }
    const m = svg.getScreenCTM();
    if (!m || !D.d.length) return;
    const p = new DOMPoint(ev.clientX, ev.clientY).matrixTransform(m.inverse());
    let r = D.d[0], bd = Infinity;
    for (const x of D.d) { const dd = Math.abs(x[0] - p.x); if (dd < bd) { bd = dd; r = x; } }
    if (st.cur && st.cur !== svg) this._xhHide(d);
    st.cur = svg;
    let l = svg.querySelector(".xhl");
    if (!l) {
      l = document.createElementNS("http://www.w3.org/2000/svg", "line");
      l.setAttribute("class", "xhl"); l.setAttribute("y1", D.t); l.setAttribute("y2", D.b);
      svg.appendChild(l);
    }
    l.setAttribute("x1", r[0]); l.setAttribute("x2", r[0]); l.style.display = "";
    const B = st.box, el = (tag, c, x) => { const e = document.createElement(tag); if (c) e.className = c; if (x != null) e.textContent = x; return e; };
    B.textContent = "";
    B.appendChild(el("b", null, r[1]));
    for (let k = 0; k < r[2].length; k++) {
      if (r[2][k] == null) continue;
      const w = el("div", "r " + (r[3][k] || "")), c = el("i");
      c.style.background = D.c[k];
      w.appendChild(c);
      if (D.l[k]) w.appendChild(el("span", null, D.l[k]));
      w.appendChild(el("span", null, r[2][k]));
      B.appendChild(w);
    }
    for (const x of r[4]) B.appendChild(el("div", "mk", x));
    B.style.display = "block";
    const vw = document.documentElement.clientWidth, vh = document.documentElement.clientHeight, w = B.offsetWidth, h = B.offsetHeight;
    let x = ev.clientX + 14, y = ev.clientY + 14;
    if (st.tp && st.tp !== "mouse") { // Finger: darüber, sonst darunter – nie unter dem Finger
      x = Math.max(4, Math.min(ev.clientX - w / 2, vw - w - 4));
      y = ev.clientY - h - 32;
      if (y < 4) y = Math.min(ev.clientY + 32, Math.max(4, vh - h - 4));
    } else {
      if (x + w > vw - 4) x = Math.max(4, ev.clientX - w - 14);
      if (y + h > vh - 4) y = Math.max(4, ev.clientY - h - 14);
    }
    B.style.left = x + "px"; B.style.top = y + "px";
  },
  _xhHide(d) {
    const st = d && d._xh;
    if (!st) return;
    st.box.style.display = "none";
    if (st.cur) { const l = st.cur.querySelector(".xhl"); if (l) l.style.display = "none"; }
    st.cur = null;
  },
  // nach jedem Zeichnen: die <title> der Diagramme mit Kästchen entfernen (sonst kämen sie doppelt), altes Kästchen weg
  _xhPrep(d, body) {
    for (const x of body.querySelectorAll("svg[data-xh] title")) x.remove();
    this._xhHide(d);
  },
  // Module beim tiefsten Ladestand (für das Fenster und den Bericht)
  _histSvg(ti, kind, range, W, Hh, opts = {}) {
    const S = this._histSeries(ti, kind, range);
    return this._hChart({ ...S, col: (m) => AZ_HIST_COLORS[m % AZ_HIST_COLORS.length],
      tip: (e, m, v) => this._t("hist.tip", { date: this._histDay(e.day), name: this._t("mod.name", { m: m + 1 }), v: v > 0 ? "+" + v : v, soc: e.msoc != null ? this._n(e.msoc) : "–" }),
      xl: (m) => this._t("mod.name", { m: m + 1 }), xv: (v) => this._xhMv(v), xc: kind === "min" ? (v) => this._xhCls(v) : null, xmin: true, xs: true },
      W, Hh, { ...opts, zero: true, padLo: 10, padHi: 5, hiMin: 10, step: (r) => (r > 400 ? 100 : 50) });
  },
  _histLegend(nm) {
    return `<div class="hleg">${Array.from({ length: nm }, (_, m) => `<span><i style="background:${AZ_HIST_COLORS[m % AZ_HIST_COLORS.length]}"></i>${this._e("mod.name", { m: m + 1 })}</span>`).join("")}</div>`;
  },
  _histMarkLeg(ends, days) {
    const a = days && days.length ? days[0].day : "", b = days && days.length ? days[days.length - 1].day : "9999";
    const M = this._histMarks().filter((m) => m.day >= a && m.day <= b), has = (k) => M.some((m) => m.k === k), parts = [];
    for (const k of ["fw", "sn", "err"]) if (has(k)) parts.push(`<b>${this._e("hist.mk_" + k)}</b> ${this._e("hist.mk_" + k + "_l")}`);
    if (has("own")) parts.push(this._e("hist.mk_own"));
    if (ends) parts.push(this._e(ends === "u" ? "hist.mk_ends_u" : "hist.mk_ends_o"));
    const zn = this._znDays().filter((z) => z.day >= a && z.day <= b).reduce((s, z) => s + z.n, 0);
    if (zn) parts.push(`<i class="hzn"></i>${this._e("hist.zn_leg", { n: zn })}`);
    return parts.length ? `<div class="hmk">${parts.join(" · ")}</div>` : "";
  },
  // je Modul: erster und letzter Wert im Zeitraum, Änderung
  _histTable(ti, kind, range) {
    const S = this._histSeries(ti, kind, range);
    if (!S.days.length) return "";
    const first = (m) => { for (const e of S.days) { const v = S.val(e, m); if (v != null) return { v, d: e.day }; } return null; };
    const last = (m) => { for (let i = S.days.length - 1; i >= 0; i--) { const v = S.val(S.days[i], m); if (v != null) return { v, d: S.days[i].day }; } return null; };
    const sg = (v) => (v > 0 ? "+" : v < 0 ? "−" : "") + this._n(Math.abs(v));
    const rows = Array.from({ length: S.nm }, (_, m) => {
      const a = first(m), b = last(m);
      if (!a || !b) return "";
      const ch = b.v - a.v, cls = ch <= -50 ? "bad" : ch <= -20 ? "warn" : "";
      return `<tr class="${cls}"><th><i class="hdot" style="background:${AZ_HIST_COLORS[m % AZ_HIST_COLORS.length]}"></i>${m + 1}</th><td>${sg(a.v)} mV <small>${this._histDay(a.d, true)}</small></td><td>${sg(b.v)} mV <small>${this._histDay(b.d, true)}</small></td><td>${sg(ch)} mV</td></tr>`;
    }).join("");
    return `<div class="hx"><table class="itab htab"><tr><th>${this._e("info.mod")}</th><th>${this._e("hist.first")}</th><th>${this._e("hist.last")}</th><th>${this._e("hist.change")}</th></tr>${rows}</table></div>`;
  },
  /* Zellen: Abstand jeder Zelle eines Moduls zum Turm-Median beim tiefsten Ladestand (index.json cd, Archiv-Skript ab 1.3.0) */
  _cdVals(e, ti) {
    const k = "_cd" + ti;
    if (e[k] === undefined) {
      const s = Array.isArray(e.cd) && typeof e.cd[ti] === "string" ? e.cd[ti] : "", v = [];
      for (let i = 0; i + 1 < s.length; i += 2) v.push(AZ_B64[s[i]] * 64 + AZ_B64[s[i + 1]] - 2048);
      Object.defineProperty(e, k, { value: v.length ? v : null, enumerable: false });
    }
    return e[k];
  },
  // schwächstes Modul eines Turms (tiefste Zelle zum Median, Median der letzten vergleichbaren Tage)
  _cellAutoMod(ti) {
    const all = ((this._hIdx && this._hIdx.all) || []).filter((e) => Array.isArray(e.ml) && Array.isArray(e.ml[ti]));
    const cmp = all.filter((e) => e.msoc != null && e.msoc <= AZ_CMP_SOC), rows = (cmp.length ? cmp : all).slice(-7);
    if (!rows.length) return 0;
    let best = 0, bv = Infinity;
    for (let m = 0; m < rows[rows.length - 1].ml[ti].length; m++) {
      const v = azMedian(rows.map((e) => e.ml[ti][m]).filter(Number.isFinite));
      if (v != null && v < bv) { bv = v; best = m; }
    }
    return best;
  },
  _cellSeries(ti, mi, range, cmpOnly) {
    const all = (this._hIdx && this._hIdx.all) || [], from = this._histFrom(range), per = this._per || 1;
    const days = all.filter((e) => e.day >= from && this._cdVals(e, ti) && this._cdVals(e, ti).length >= (mi + 1) * per);
    const cmp = days.filter((e) => e.msoc != null && e.msoc <= AZ_CMP_SOC);
    const used = cmpOnly && cmp.length >= 2 ? cmp : days, fallback = cmpOnly && cmp.length < 2 && days.length > 0;
    const val = (e, c) => { const v = this._cdVals(e, ti)[mi * per + c]; return Number.isFinite(v) ? v : null; };
    // je Zelle Median der ersten und der letzten 7 Tage – danach die schwächsten zuerst. Weniger als 14 Tage (kurzer
    // Zeitraum, B-094): beide Enden gleich lang und ohne Überschneidung (sonst zeigte jede Zelle „Änderung 0“); ein Tag:
    // nur „zuletzt“
    const win = Math.min(7, Math.floor(used.length / 2)), winB = Math.max(1, win);
    const stat = Array.from({ length: per }, (_, c) => {
      const a = win ? azMedian(used.slice(0, win).map((e) => val(e, c)).filter((v) => v != null)) : null;
      const b = azMedian(used.slice(-winB).map((e) => val(e, c)).filter((v) => v != null));
      return { c, a, b };
    });
    const order = [...stat].filter((x) => x.b != null).sort((x, y) => x.b - y.b).map((x) => x.c);
    const weak = order.slice(0, 4), rest = Array.from({ length: per }, (_, c) => c).filter((c) => !weak.includes(c));
    const seq = [...rest, ...weak.slice().reverse()]; // schwächste zuletzt zeichnen (oben)
    const name = (c) => this._cellName(ti + 1, mi * per + c + 1);
    return { days: used, nm: per, fallback, stat, order, weak, name, mi, ti, gapDays: 21, win, winB,
      val: (e, m) => val(e, seq[m]), col: (m) => { const w = weak.indexOf(seq[m]); return w >= 0 ? AZ_HIST_COLORS[w] : "#9e9e9e"; },
      width: (m) => (weak.includes(seq[m]) ? 1.8 : 0.8), alpha: (m) => (weak.includes(seq[m]) ? 1 : 0.45),
      tip: (e, m, v) => this._t("hist.cell_tip", { date: this._histDay(e.day), name: name(seq[m]), v: v > 0 ? "+" + v : v, soc: e.msoc != null ? this._n(e.msoc) : "–" }),
      xl: (m) => name(seq[m]), xv: (v) => this._xhMv(v), xc: (v) => this._xhCls(v), xmin: true, xs: true,
      xo: weak.map((c) => seq.indexOf(c)) };
  },
  _cellLegend(S) {
    return `<div class="hleg">${S.weak.map((c, i) => `<span><i style="background:${AZ_HIST_COLORS[i]}"></i>${azEsc(S.name(c))}</span>`).join("")}<span><i style="background:#9e9e9e"></i>${this._e("hist.cell_rest")}</span></div>`;
  },
  // Spaltenköpfe „Beginn / zuletzt (Median … Tage)“ – mit der Zahl der Tage, die wirklich drin sind (B-094)
  _cellHeads(S) {
    if (S.win === 7 || S.win == null) return [this._t("hist.cell_first"), this._t("hist.cell_last")];
    const d = (n) => this._t("hist.days", { n });
    return [S.win ? this._t("hist.cell_first_n", { d: d(S.win) }) : this._t("hist.cell_first_none"), this._t("hist.cell_last_n", { d: d(S.winB) })];
  },
  _cellTable(S, n = 8, rep = false) {
    const sg = (v) => (v == null ? "–" : (v > 0 ? "+" : v < 0 ? "−" : "") + this._n(Math.abs(v)));
    const hd = this._cellHeads(S), H = [this._t("hist.col_cell"), hd[0], hd[1], this._t("hist.change")];
    const X = rep ? ["rx.c_cell", "rx.c_first", "rx.c_last", "rx.c_change"].map((k) => this._t(k)) : null, ta = (i, head) => (X ? azRx(X[i], head) : "");
    const rows = S.order.slice(0, n).map((c) => {
      const x = S.stat[c], ch = x.a != null && x.b != null ? x.b - x.a : null, w = S.weak.indexOf(c), nm = S.name(c);
      const cls = ch != null && ch <= -50 ? "bad" : ch != null && ch <= -20 ? "warn" : "";
      return `<tr class="${cls}"><th>${w >= 0 ? `<i class="hdot" style="background:${AZ_HIST_COLORS[w]}"></i>` : ""}${azEsc(nm)}</th><td${ta(1, `${nm} · ${H[1]}`)}>${x.a == null ? "–" : sg(x.a) + " mV"}</td><td${ta(2, `${nm} · ${H[2]}`)}>${x.b == null ? "–" : sg(x.b) + " mV"}</td><td${ta(3, `${nm} · ${H[3]}`)}>${ch == null ? "–" : sg(ch) + " mV"}</td></tr>`;
    }).join("");
    return `<div class="hx"><table class="itab htab"><tr>${H.map((h, i) => `<th${ta(i)}>${azEsc(h)}</th>`).join("")}</tr>${rows}</table></div>`;
  },
  _cellChart(S, W, Hh, opts = {}) {
    return this._hChart(S, W, Hh, { ...opts, zero: true, padLo: 10, padHi: 5, hiMin: 10, step: (r) => (r > 400 ? 100 : 50) });
  },
  /* Ausgleich (Balancing): Minuten je Zelle und Tag je Modul (index.json bm/bn, Archiv-Skript ab 1.2.0) */
  _balSeries(ti, range) {
    const all = (this._hIdx && this._hIdx.all) || [], from = this._histFrom(range);
    const full = all.filter((e) => Array.isArray(e.bm) && Array.isArray(e.bm[ti])), i0 = full.findIndex((e) => e.day >= from);
    const days = i0 < 0 ? [] : full.slice(i0);
    const nm = Math.max(0, ...days.map((e) => e.bm[ti].length)), pos = new Map(days.map((e, i) => [e.day, i]));
    // gleitendes Mittel über 7 Kalendertage – die Tageswerte springen stark (Ausgleich vor allem beim Vollladen). Ab 0.37.0
    // (B-094) zählen dabei auch die Tage vor dem Zeitraum mit: sonst begann jede Kurve mit dem Wert eines einzelnen Tages
    const avg = days.map((e, k) => {
      const i = i0 + k, t = Date.parse(e.day), out = [];
      for (let m = 0; m < nm; m++) {
        let s = 0, n = 0;
        for (let j = i; j >= 0 && t - Date.parse(full[j].day) < 7 * 86400e3; j--) { const v = full[j].bm[ti][m]; if (Number.isFinite(v)) { s += v; n++; } }
        out.push(n ? s / n : null);
      }
      return out;
    });
    return { days, nm, raw: (e, m) => { const v = e.bm[ti][m]; return Number.isFinite(v) ? v : null; },
      val: (e, m) => { const v = avg[pos.get(e.day)][m]; return v == null ? null : Math.round(v * 10) / 10; },
      col: (m) => AZ_HIST_COLORS[m % AZ_HIST_COLORS.length],
      tip: (e, m, v) => this._t("hist.bal_tip", { date: this._histDay(e.day), name: this._t("mod.name", { m: m + 1 }), v: this._n(v), d: this._n(e.bm[ti][m]) }),
      xl: (m) => this._t("mod.name", { m: m + 1 }), xv: (v) => `${this._n(v, 1)} min` };
  },
  _balStats(S, ti) {
    return Array.from({ length: S.nm }, (_, m) => {
      let s = 0, n = 0, on = 0, cs = 0, cn = 0;
      for (const e of S.days) {
        const v = S.raw(e, m);
        if (v == null) continue;
        s += v; n++;
        if (v > 0) { on++; const c = e.bn && e.bn[ti] ? e.bn[ti][m] : null; if (Number.isFinite(c)) { cs += c; cn++; } }
      }
      return { m, avg: n ? s / n : null, share: n ? (100 * on) / n : null, cells: cn ? cs / cn : null };
    });
  },
  _balTable(S, ti, rep = false) {
    const st = this._balStats(S, ti), per = this._per || null;
    const H = [this._t("info.mod"), this._t("hist.bal_avg"), this._t("hist.bal_days"), this._t("hist.bal_cells")];
    const X = rep ? ["", this._t("rx.b_avg"), this._t("rx.b_days"), this._t("rx.b_cells")] : null, ta = (i, head) => (X ? azRx(X[i], head) : "");
    const others = (m) => { const v = st.filter((x) => x.m !== m && x.avg != null).map((x) => x.avg).sort((a, b) => a - b); return v.length ? v[Math.floor(v.length / 2)] : null; };
    let hint = "";
    const rows = st.map((x) => {
      const o = others(x.m), low = x.avg != null && o != null && o >= 5 && x.avg < 0.15 * o;
      if (low && !hint) hint = this._t("hist.bal_low", { m: x.m + 1 });
      const mn = this._t("mod.name", { m: x.m + 1 });
      return `<tr class="${low ? "warn" : ""}"><th><i class="hdot" style="background:${AZ_HIST_COLORS[x.m % AZ_HIST_COLORS.length]}"></i>${x.m + 1}</th><td${ta(1, `${mn} · ${H[1]}`)}>${this._n(x.avg, 1)} min</td><td${ta(2, `${mn} · ${H[2]}`)}>${this._n(x.share)} %</td><td${ta(3, `${mn} · ${H[3]}`)}>${x.cells == null ? "–" : this._n(x.cells, 1)}${per ? ` <small>/ ${per}</small>` : ""}</td></tr>`;
    }).join("");
    return `<div class="hx"><table class="itab htab"><tr>${H.map((h, i) => `<th${ta(i)}>${azEsc(h)}</th>`).join("")}</tr>${rows}</table></div>${hint ? `<div class="bnote hnote">${azEsc(hint)}</div>` : ""}`;
  },
  /* Kapazität: Energie zwischen leer und voll (index.json km), kWh je 100 % laut BMS (kd/ks), Nennkapazität */
  _nomKwh() {
    const s = this._s(`sensor.${this._config.prefix || "byd"}_battery_type`), typ = s && /^[A-Z]{3}$/.test(s.state) ? s.state : null;
    return AZ_KWH[typ] ? AZ_KWH[typ] * this._layout().mods.length : null;
  },
  _capData(range) {
    const all = (this._hIdx && this._hIdx.all) || [], from = this._histFrom(range);
    const scale = new Map();
    for (let i = 0; i < all.length; i++) {  // gleitend über 30 Tage, erst ab 40 SOC-Punkten Entladung
      const t = Date.parse(all[i].day);
      let d = 0, s = 0;
      for (let j = i; j >= 0 && t - Date.parse(all[j].day) < 30 * 86400e3; j--) { d += all[j].kd || 0; s += all[j].ks || 0; }
      if (s >= 40) scale.set(all[i].day, d / s / 10); // Wh je SOC-Punkt × 100 / 1000
    }
    const days = all.filter((e) => e.day >= from && (scale.has(e.day) || (e.km && e.km.length)));
    const meas = [];
    for (const e of all) if (e.day >= from) for (const k of e.km || []) meas.push({ ...k, day: e.day, kwh: k.e / 1000 });
    let out = 0;
    for (const e of all) if (e.day >= from && Number.isFinite(e.eout)) out += e.eout / 1000;
    // Quelle der Energie (Archiv ab 1.5.0): es = "wr" → Akku-Zähler des Wechselrichters, eout_b = Wert laut BMS
    const src = { n: 0, wr: 0, e: 0, b: 0 };
    for (const e of all) {
      if (e.day < from || !Number.isFinite(e.eout)) continue;
      src.n++;
      if (e.es === "wr" && Number.isFinite(e.eout_b)) { src.wr++; src.e += e.eout; src.b += e.eout_b; }
    }
    return { days, meas, scale, nom: this._nomKwh(), out, src, has: all.some((e) => e.ix >= 3) };
  },
  _capChart(C, W, Hh, opts = {}) {
    const pick = (e, k) => { let v = null; for (const x of e.km || []) if (x.k === k) v = x.e / 1000; return v; };
    const col = ["#9e9e9e", "#1e88e5", "#fb8c00"];
    const S = { days: C.days, nm: 3, col: (m) => col[m], line: (m) => (m === 0 ? "dash" : "none"), dot: (m) => (m === 0 ? "none" : "always"),
      val: (e, m) => (m === 0 ? (C.scale.has(e.day) ? Math.round(C.scale.get(e.day) * 100) / 100 : null) : pick(e, m === 1 ? "l" : "v")),
      tip: (e, m, v) => m === 0 ? this._t("hist.cap_scale_tip", { date: this._histDay(e.day), v: this._n(v, 1) })
        : this._t("hist.cap_tip", { date: this._histDay(e.day), dir: this._t(m === 1 ? "hist.cap_l" : "hist.cap_v"), v: this._n(v, 2), p: C.nom ? this._n((100 * v) / C.nom) : "–" }),
      xl: (m) => this._t(["hist.cap_scale", "hist.cap_l", "hist.cap_v"][m]),
      xv: (v, m) => (m === 0 ? `${this._n(v, 1)} kWh` : `${this._n(v, 2)} kWh${C.nom ? ` · ${this._n((100 * v) / C.nom)} %` : ""}`) };
    return this._hChart(S, W, Hh, { ...opts, padLo: 0.5, padHi: 0.5, dec: 0, step: (r) => (r > 12 ? 2 : 1), hl: C.nom ? [{ v: C.nom, col: opts.fg || "currentColor", label: this._t("hist.cap_nom", { v: this._n(C.nom, 1) }) }] : [] });
  },
  _jumpChart(range, W, Hh, opts = {}) {
    const from = this._histFrom(range), by = new Map(), get = (day) => by.get(day) || { day, u: null, o: null, ua: null, oa: null, f: null, fa: null };
    for (const x of this._histEnds()) {
      if (x.day < from) continue;
      const e = get(x.day);
      if (x.kind === "u" && (e.u == null || x.pts > e.u)) { e.u = x.pts; e.ua = x; }
      if (x.kind === "o" && (e.o == null || x.pts > e.o)) { e.o = x.pts; e.oa = x; }
      by.set(x.day, e);
    }
    // Feinkalibrierung (B-086): je Tag die größte Abweichung
    for (const x of this._histFine()) {
      if (x.day < from) continue;
      const e = get(x.day);
      if (e.f == null || Math.abs(x.d) > Math.abs(e.f)) { e.f = x.d; e.fa = x; }
      by.set(x.day, e);
    }
    const days = [...by.values()].sort((a, b) => (a.day < b.day ? -1 : 1)), col = ["#e53935", "#43a047", AZ_FINE_COL];
    const S = { days, nm: 3, col: (m) => col[m], line: () => "none", dot: () => "always", val: (e, m) => (m === 0 ? e.u : m === 1 ? e.o : e.f),
      tip: (e, m, v) => { if (m === 2) return this._fineTip(e.fa); const x = m === 0 ? e.ua : e.oa; return this._t("hist.jump_tip", { date: this._histDay(e.day, true), kind: this._t(m === 0 ? "hist.jump_u" : "hist.jump_o"), a: x.a, b: x.b, v }); },
      xl: (m) => this._t(["hist.jump_u", "hist.jump_o", "hist.fine_leg"][m]),
      xv: (v, m, e) => { if (m === 2) return `${this._sgn(e.f)} %`; const x = m === 0 ? e.ua : e.oa; return `${x.a} → ${x.b} %`; } };
    const nf = days.filter((e) => e.f != null).length;
    return { svg: this._hChart(S, W, Hh, { ...opts, lo: 0, dec: 0, zero: days.some((e) => e.f != null && e.f < 0) }), n: days.length, nf };
  },
  // Zusammenfassung der Kapazität (Fenster, Bericht, Text)
  _capSum(C) {
    const last = (k) => { for (let i = C.meas.length - 1; i >= 0; i--) if (C.meas[i].k === k) return C.meas[i]; return null; };
    const sum = [];
    for (const k of ["l", "v"]) {
      const m = last(k);
      if (m) sum.push(this._t("hist.cap_last", { dir: this._t(k === "l" ? "hist.cap_l" : "hist.cap_v"), v: this._n(m.kwh, 1), date: this._histDay(m.day, true), p: C.nom ? this._n((100 * m.kwh) / C.nom) : "–", n: C.nom ? this._n(C.nom, 1) : "–" }));
    }
    const sk = [...C.scale.keys()].pop();
    if (sk) sum.push(this._t("hist.cap_scale_last", { v: this._n(C.scale.get(sk), 1) }));
    const soh = Number(this._v("soh"));
    if (Number.isFinite(soh) && soh > 0 && C.nom) sum.push(this._t("hist.cap_soh", { v: this._n(soh), k: this._n((C.nom * soh) / 100, 1) }));
    const ref = (last("v") || last("l") || {}).kwh || C.nom;
    // unter 10 Zyklen mit einer Kommastelle (B-094: bei 7 oder 14 Tagen sonst oft „≈ 0“ oder „≈ 1 volle Zyklen“)
    if (C.out > 0 && ref) { const cy = C.out / ref; sum.push(this._t("hist.cap_thru", { v: this._n(C.out), c: this._n(cy, cy < 9.95 ? 1 : 0) })); }
    if (C.src && C.src.wr) sum.push(this._t("hist.cap_src_wr", { n: C.src.wr, m: C.src.n, p: C.src.e > 0 ? this._n(Math.max(0, 100 * (1 - C.src.b / C.src.e))) : "–" }));
    else if (C.out > 0) sum.push(this._t("hist.cap_src_bms"));
    const E = this._histEnds().filter((x) => x.kind === "u"), lu = E[E.length - 1];
    if (lu) { const l5 = E.slice(-5); sum.push(this._t("hist.jump_last", { a: lu.a, b: lu.b, v: lu.pts, date: this._histDay(lu.day, true), m: this._n(l5.reduce((s, x) => s + x.pts, 0) / l5.length, 1) })); }
    const Fi = this._histFine(), lf = Fi[Fi.length - 1];
    if (lf) { const f5 = Fi.slice(-5), m = Math.round((10 * f5.reduce((s, x) => s + x.d, 0)) / f5.length) / 10; sum.push(this._t("hist.fine_last", { a: lf.a, b: lf.b, v: this._sgn(lf.d), date: this._histDay(lf.day, true), m: m > 0 ? "+" + this._n(m, 1) : m < 0 ? "−" + this._n(-m, 1) : this._n(0, 1) })); }
    return sum;
  },
  _capHtml(range, opts = {}) {
    const C = this._capData(range), esc = azEsc, sum = this._capSum(C);
    const W = opts.report ? 760 : 900, svg = C.days.length ? this._capChart(C, W, opts.report ? 220 : 240, { fg: opts.fg, grid: opts.grid, print: opts.print, marks: this._histMarks(), forced: opts.report ? [] : this._znDays() }) : "";
    const leg = `<div class="hleg${opts.report ? " leg" : ""}"><span><i style="background:#1e88e5;height:8px;width:8px;border-radius:50%"></i>${this._e("hist.cap_l")}</span><span><i style="background:#fb8c00;height:8px;width:8px;border-radius:50%"></i>${this._e("hist.cap_v")}</span><span><i style="background:#9e9e9e"></i>${this._e("hist.cap_scale")}</span></div>`;
    // B-100: im Bericht erklären sich Spaltenköpfe und Werte
    const KH = [this._t("hist.col_date"), this._t("hist.col_dir"), "kWh", this._t("hist.col_pct"), this._t("hist.col_h"), this._t("hist.col_soc"), this._t("hist.col_other")];
    const KX = opts.report ? ["rx.k_date", "rx.k_dir", "rx.k_kwh", "rx.k_pct", "rx.k_h", "rx.k_soc", "rx.k_other"].map((k) => this._t(k)) : null;
    const ka = (i, head) => (KX ? azRx(KX[i], head) : ""), kd = (m, i, v) => `<td${ka(i, `${this._histDay(m.day, true)} · ${KH[i]}`)}>${v}</td>`;
    const rows = C.meas.slice(-12).reverse().map((m) => `<tr><th>${this._histDay(m.day, true)}</th>${kd(m, 1, this._e(m.k === "l" ? "hist.cap_l" : "hist.cap_v"))}${kd(m, 2, this._n(m.kwh, 2))}${kd(m, 3, C.nom ? this._n((100 * m.kwh) / C.nom) + " %" : "–")}${kd(m, 4, `${this._n((m.b - m.a) / 3600)} h`)}${kd(m, 5, `${m.sa == null ? "–" : this._n(m.sa)} → ${m.sb == null ? "–" : this._n(m.sb)} %`)}${kd(m, 6, this._n(m.x / 1000, 2))}</tr>`).join("");
    const tab = rows ? `<div class="hx"><table class="itab htab"><tr>${KH.map((h, i) => `<th${ka(i)}>${azEsc(h)}</th>`).join("")}</tr>${rows}</table></div>` : "";
    const J = this._jumpChart(range, W, opts.report ? 180 : 200, { fg: opts.fg, grid: opts.grid, print: opts.print });
    const jleg = `<div class="hleg${opts.report ? " leg" : ""}"><span><i style="background:#e53935;height:8px;width:8px;border-radius:50%"></i>${this._e("hist.jump_u")}</span><span><i style="background:#43a047;height:8px;width:8px;border-radius:50%"></i>${this._e("hist.jump_o")}</span>${J.nf ? `<span><i style="background:${AZ_FINE_COL};height:8px;width:8px;border-radius:50%"></i>${this._e("hist.fine_leg")}</span>` : ""}</div>`;
    const P = opts.report ? (t) => `<p>${esc(t)}</p>` : (t) => `<div class="bnote hnote">${esc(t)}</div>`;
    // B-108: zu „noch keine Messung“ auch der Weg dorthin (ganz leer mit ≈ 0,2 C, dann voll)
    const none = () => P(this._t("hist.cap_none")) + P(this._t("hist.cap_how", { kw: C.nom ? ` = ${this._n(0.2 * C.nom, 1)} kW` : "" }));
    return `${sum.length ? `<ul class="hsum">${sum.map((t) => `<li>${esc(t)}</li>`).join("")}</ul>` : ""}
      ${svg ? `<div class="hy${opts.report ? " cap" : ""}"${opts.report ? azRx(this._t("rx.cap_cap")) : ""}>${this._e("hist.cap_y")}</div>${svg}${leg}${opts.report ? "" : this._histMarkLeg(null, C.days)}` : C.has ? none() : P(this._t("hist.ix_none"))}
      ${C.meas.length ? tab : svg ? none() : ""}
      <div class="hy${opts.report ? " cap" : ""}"${opts.report ? azRx(this._t("rx.cap_jump")) : ""}>${this._e(J.nf ? "hist.jump_y2" : "hist.jump_y")}</div>${J.n ? J.svg + jleg + (J.nf ? P(this._t("hist.fine_note")) : "") : P(this._t("hist.jump_none"))}`;
  },
  _histCtl(H, T, kinds) {
    const tabs = T.length > 1 ? `<span class="bseg">${T.map((t, i) => `<button data-ht="${i}" aria-pressed="${H.t === i}">${this._e("tower", { t: t.t })}</button>`).join("")}</span>` : "";
    const ks = kinds ? `<span class="bseg">${["min", "avg"].map((k) => `<button data-hk="${k}" aria-pressed="${H.k === k}">${this._e(k === "min" ? "hist.kind_min" : "hist.kind_avg")}</button>`).join("")}</span>` : "";
    const ranges = `<span class="bseg">${AZ_HIST_RANGES.map((r) => `<button data-hr="${r}" aria-pressed="${H.r === r}">${r ? this._e("hist.days", { n: r }) : this._e("hist.all")}</button>`).join("")}</span>`;
    return `<div class="hctl">${tabs}${ks}${ranges}</div>`;
  },
  _renderHist() {
    const d = this._hdlg;
    if (!d || !d.open) return;
    const H = this._histSel(), T = this._layout().towers, I = this._hIdx;
    if (H.t >= T.length) H.t = 0;
    if (!AZ_HIST_VIEWS.includes(H.v)) H.v = "mod";
    const st = d.querySelector(".dst"), body = d.querySelector(".dbody");
    const views = `<div class="hctl hviews"><span class="bseg">${AZ_HIST_VIEWS.map((v) => `<button data-hv="${v}" aria-pressed="${H.v === v}">${this._e("hist.v_" + v)}</button>`).join("")}</span></div>`;
    let chart;
    st.textContent = "";
    if (!I) chart = `<div class="bmsg">${this._e("bms.loading")}</div>`;
    else if (I.none) chart = `<div class="bmsg">${this._e("hist.no_logger")}</div>`;
    else if (!(I.all || []).length) chart = `<div class="bmsg">${this._e("hist.no_data")}</div>`;
    else if (H.v === "cell") {
      const nm = Math.max(0, ...I.all.filter((e) => Array.isArray(e.ml) && Array.isArray(e.ml[H.t])).map((e) => e.ml[H.t].length));
      const cmpOn = H.c !== false, mi = H.m != null && H.m < nm ? H.m : this._cellAutoMod(H.t), S = this._cellSeries(H.t, mi, H.r, cmpOn);
      st.textContent = this._t("hist.count", { n: S.days.length });
      const mods = nm > 1 ? `<span class="bseg">${Array.from({ length: nm }, (_, m) => `<button data-hm="${m}" aria-pressed="${mi === m}">${this._e("info.mod")} ${m + 1}</button>`).join("")}</span>` : "";
      const cmp = `<span class="bseg"><button data-hc="1" aria-pressed="${cmpOn}">${this._e("hist.cell_cmp")}</button><button data-hc="0" aria-pressed="${!cmpOn}">${this._e("hist.cell_all")}</button></span>`;
      const svg = S.days.length ? this._cellChart(S, 900, 260, { marks: this._histMarks(), ends: this._histEnds().filter((x) => x.kind === "u"), forced: this._znDays() }) : "";
      // B-094: weniger als 14 Tage – die Einleitung nennt 7 Tage, verglichen wird aber kürzer (oder gar nicht)
      const short = S.days.length && S.win < 7 ? `<div class="bnote hnote">${S.win ? this._e("hist.cell_short", { n: S.days.length, d: this._t("hist.days", { n: S.win }) }) : this._e("hist.cell_one")}</div>` : "";
      chart = `${this._histCtl(H, T, false)}<div class="hctl">${mods}${cmp}</div>${S.fallback ? `<div class="bnote hnote">${this._e("hist.cell_none_cmp")}</div>` : ""}${short}
        ${svg ? `<div class="hy">${this._e("hist.cell_y")}</div>${svg}${this._cellLegend(S)}${this._histMarkLeg("u", S.days)}${this._cellTable(S)}` : `<div class="bmsg">${this._e(I.all.some((e) => Array.isArray(e.cd)) ? "hist.no_range" : "hist.cd_none")}</div>`}`;
    } else if (H.v === "bal") {
      const S = this._balSeries(H.t, H.r);
      st.textContent = this._t("hist.count", { n: S.days.length });
      const svg = S.days.length ? this._hChart(S, 900, 240, { lo: 0, marks: this._histMarks(), ends: this._histEnds().filter((x) => x.kind === "o"), forced: this._znDays() }) : "";
      chart = `${this._histCtl(H, T, false)}${svg ? `<div class="hy">${this._e("hist.bal_y")}</div>${svg}${this._histLegend(S.nm)}${this._histMarkLeg("o", S.days)}${this._balTable(S, H.t)}` : `<div class="bmsg">${this._e(I.all.some((e) => e.ix >= 3) ? "hist.no_range" : "hist.ix_none")}</div>`}`;
    } else if (H.v === "cap") {
      chart = `${this._histCtl({ ...H, t: -1 }, [], false)}${this._capHtml(H.r)}`;
    } else if (!I.days.length) chart = `<div class="bmsg">${this._e("hist.no_data")}</div>`;
    else {
      const S = this._histSeries(H.t, H.k, H.r);
      st.textContent = this._t("hist.count", { n: S.days.length });
      const svg = this._histSvg(H.t, H.k, H.r, 900, 260, { marks: this._histMarks(), ends: this._histEnds().filter((x) => x.kind === "u"), forced: this._znDays() });
      chart = `${this._histCtl(H, T, true)}
        <div class="hy">${this._e(H.k === "min" ? "hist.y_min" : "hist.y_avg")}</div>
        ${svg || `<div class="bmsg">${this._e("hist.no_range")}</div>`}${svg ? this._histLegend(S.nm) + this._histMarkLeg("u", S.days) : ""}
        ${svg ? this._histTable(H.t, H.k, H.r) : ""}`;
    }
    const intro = this._e(H.v === "mod" ? "hist.intro" : `hist.${H.v}_intro`);
    body.innerHTML = `${views}<div class="bnote hintro">${intro}</div>${chart}
      <div class="hrep"><div class="ih">${this._e("hist.rep_h")}</div><div class="bnote">${this._e("hist.rep_text")}</div>
      <div class="ifoot"><button class="bmore" data-hdl ${this._repBusy ? "disabled" : ""}>${this._e(this._repBusy ? "bms.loading" : "hist.rep_dl")}</button><button class="bmore" data-hcopy>${this._e(this._rcopied ? "info.copied" : "info.copy")}</button>${this._repErr ? `<span class="rwarn">${azEsc(this._repErr)}</span>` : ""}</div></div>`;
    this._xhPrep(d, body);
  },
  /* ---------- Zustandsbericht ---------- */
  async _reportData() {
    if (!this._hIdx || this._hIdx.none === undefined && !this._hIdx.days) await this._histLoad();
    if (this._bmsCfg && this._bmsCfg()) { try { this._bmsAt = 0; await this._bmsLoad(); } catch (e) { /* ohne BMS-Log */ } }
    try { this._rfFullAt = 0; await this._rfFullLoad(); } catch (e) { /* „zuletzt voll“ unbekannt */ }
    return { I: this._infoData(), X: this._retroData(), B: this._bmsD || null };
  },
  async _reportHtml() {
    const { I, X, B } = await this._reportData(), T = this._layout().towers, L = this._lang();
    const esc = azEsc, now = new Date();
    const cell = (v) => (v && typeof v === "object" ? `${esc(v.main)}<br><small>${esc(v.sub)}</small>` : esc(v));
    // B-100: Begriffe (Zeilen- und Spaltenköpfe, Bildunterschriften) und Zahlen erklären sich (data-tip, Skript AZ_XH_JS)
    const tx = (k) => this._t(k), rx = azRx;
    const head = `<tr><th></th>${I.cols.map((c) => `<th>${esc(c.head)}</th>`).join("")}</tr>`;
    const now1 = `<table>${head}${I.rows.map((r) => { const x = r.x ? tx(r.x) : ""; return `<tr><th${rx(x)}>${esc(r.label)}</th>${r.vals.map((v, i) => `<td${v === "" || v === "–" ? "" : rx(x, I.cols.length > 1 ? `${r.label} · ${I.cols[i].head}` : r.label)}>${cell(v)}</td>`).join("")}</tr>`; }).join("")}</table>`;
    const V3 = (v) => this._n(v / 1000, 3);
    const MH = ["info.col_u", "info.col_minmax", "info.col_avdiff", "info.col_t"].map(tx), MX = ["rx.col_u", "rx.col_minmax", "rx.col_avdiff", "rx.col_t"].map(tx);
    const md = (m, i, v) => `<td${rx(MX[i], `${this._t("mod.name", { m: m.m })} · ${MH[i]}`)}>${v}</td>`;
    const mods = I.towers.map((tw) => `<h3>${esc(this._t("info.modules"))}${I.multi ? ` · ${esc(this._t("info.bms", { t: tw.t }))}` : ""}</h3><table><tr><th>${esc(this._t("info.mod"))}</th>${MH.map((h, i) => `<th${rx(MX[i])}>${esc(h)}</th>`).join("")}</tr>${tw.mods.map((m) => m.ok ? `<tr><th>${m.m}</th>${md(m, 0, `${this._n(m.u, 2)} V`)}${md(m, 1, `${V3(m.lo)} / ${V3(m.hi)}`)}${md(m, 2, `${V3(m.avg)} / ${this._n(m.diff)} mV`)}${md(m, 3, m.t ? `${this._n(m.t[0])}–${this._n(m.t[1])} °C` : "–")}</tr>` : `<tr><th>${m.m}</th><td colspan="4">${esc(this._t("no_data"))}</td></tr>`).join("")}</table>`).join("");
    let hist = "";
    if (this._hIdx && this._hIdx.days && this._hIdx.days.length) {
      hist = T.map((t, ti) => {
        const S = this._histSeries(ti, "min", 0);
        if (!S.days.length) return "";
        const leg = `<p class="leg">${Array.from({ length: S.nm }, (_, m) => `<span><i style="background:${AZ_HIST_COLORS[m % AZ_HIST_COLORS.length]}"></i>${esc(this._t("mod.name", { m: m + 1 }))}</span>`).join("")}</p>`;
        const last = S.days.slice(-21);
        const fmt = (day) => new Date(day + "T12:00:00").toLocaleDateString(L, { day: "2-digit", month: "2-digit", year: "2-digit" });
        const w = this._config.warn_mv, a = this._config.alarm_mv;
        const hd = (e, m, v) => {
          const soc = e.msoc != null ? `${this._n(e.msoc)} %` : "–", c = this._xhCls(v);
          const l1 = v < 0 ? this._t("rx.h_lo", { v: this._n(-v), soc }) : v > 0 ? this._t("rx.h_hi", { v: this._n(v), soc }) : this._t("rx.h_eq", { soc });
          return `${l1}\n${c ? this._t(c === "bad" ? "rep.tip_bad" : "rep.tip_warn", { v: c === "bad" ? a : w }) : this._t("rx.h_ok", { w })}`;
        };
        const tab = `<table><tr><th${rx(tx("rx.h_day"))}>${esc(this._t("rep.day"))}</th><th${rx(tx("rx.h_soc"))}>${esc(this._t("rep.soc"))}</th>${Array.from({ length: S.nm }, (_, m) => `<th${rx(this._t("rx.h_mod", { m: m + 1, w, a }))}>${m + 1}</th>`).join("")}</tr>${last.map((e) => `<tr><th>${fmt(e.day)}</th><td${e.msoc != null ? rx(tx("rx.h_soc"), `${fmt(e.day)} · ${this._t("rep.soc")}`) : ""}>${e.msoc != null ? this._n(e.msoc) + " %" : "–"}</td>${Array.from({ length: S.nm }, (_, m) => { const v = S.val(e, m); const c = v == null ? "" : this._xhCls(v); return `<td${c ? ` class="${c}"` : ""}${v == null ? "" : rx(hd(e, m, v), `${this._t("mod.name", { m: m + 1 })} · ${fmt(e.day)}`)}>${v == null ? "–" : v}</td>`; }).join("")}</tr>`).join("")}</table>`;
        return `${T.length > 1 ? `<h3>${esc(this._t("tower", { t: t.t }))}</h3>` : ""}<p class="cap"${rx(tx("rx.cap_min"))}>${esc(this._t("rep.hist_min"))}</p>${this._histSvg(ti, "min", 0, 760, 240, { fg: "#333", grid: "#ddd", print: true, marks: this._histMarks() })}${leg}
          <p class="cap"${rx(this._t("rx.cap_avg", { k: this._t("hist.kind_min") }))}>${esc(this._t("rep.hist_avg"))}</p>${this._histSvg(ti, "avg", 0, 760, 200, { fg: "#333", grid: "#ddd", print: true })}${leg}
          <p class="cap"${rx(tx("rx.cap_min"))}>${esc(this._t("rep.table", { n: last.length }))}</p>${tab}`;
      }).join("");
    } else hist = `<p>${esc(this._t(this._hIdx && this._hIdx.none ? "hist.no_logger" : "hist.no_data"))}</p>`;
    // Schwächste Zellen (Archiv-Skript ab 1.3.0) – nur vergleichbare Tage, alle Zeit
    let cells = "";
    if (this._hIdx && this._hIdx.all && this._hIdx.all.some((e) => Array.isArray(e.cd))) {
      cells = T.map((t, ti) => {
        const S = this._cellSeries(ti, this._cellAutoMod(ti), 0, true);
        if (!S.days.length) return "";
        const mname = this._t(T.length > 1 ? "mod.name_tower" : "mod.name", { t: t.t, m: S.mi + 1 });
        const leg = `<p class="leg">${S.weak.map((c, i) => `<span><i style="background:${AZ_HIST_COLORS[i]}"></i>${esc(S.name(c))}</span>`).join("")}</p>`;
        return `<h2>${esc(this._t("rep.cells", { name: mname }))}</h2><p>${esc(this._t("hist.cell_intro"))}</p>${S.fallback ? `<p>${esc(this._t("hist.cell_none_cmp"))}</p>` : ""}${this._cellChart(S, 760, 240, { fg: "#333", grid: "#ddd", print: true, marks: this._histMarks() })}${leg}${this._cellTable(S, 10, true)}`;
      }).join("");
    }
    // Ausgleich und Kapazität (Archiv-Skript ab 1.2.0)
    let bal = "", cap = "";
    const RO = { fg: "#333", grid: "#ddd", print: true };
    if (this._hIdx && this._hIdx.all && this._hIdx.all.some((e) => Array.isArray(e.bm))) {
      bal = `<h2>${esc(this._t("rep.bal"))}</h2><p>${esc(this._t("hist.bal_intro"))}</p>` + T.map((t, ti) => {
        const S = this._balSeries(ti, 365);
        if (!S.days.length) return "";
        const leg = `<p class="leg">${Array.from({ length: S.nm }, (_, m) => `<span><i style="background:${AZ_HIST_COLORS[m % AZ_HIST_COLORS.length]}"></i>${esc(this._t("mod.name", { m: m + 1 }))}</span>`).join("")}</p>`;
        return `${T.length > 1 ? `<h3>${esc(this._t("tower", { t: t.t }))}</h3>` : ""}<p class="cap"${rx(tx("rx.cap_bal"))}>${esc(this._t("hist.bal_y"))}</p>${this._hChart(S, 760, 220, { ...RO, lo: 0, marks: this._histMarks() })}${leg}${this._balTable(S, ti, true)}`;
      }).join("");
    }
    if (this._hIdx && this._hIdx.all && (this._hIdx.all.some((e) => e.ix >= 3) || this._histEnds().length)) {
      cap = `<h2>${esc(this._t("rep.cap"))}</h2><p>${esc(this._t("hist.cap_intro"))}</p>${this._capHtml(0, { ...RO, report: true })}`;
    }
    const mk = this._histMarks();
    const marks = mk.length ? `<h2>${esc(this._t("rep.marks"))}</h2><table>${mk.slice(-30).reverse().map((m) => `<tr><th>${esc(this._histDay(m.day, true))}</th><td>${esc(m.k === "own" ? m.text : this._t("hist.mk_" + m.k + "_l") + (m.fail ? ` (${this._t("hist.mk_fail")})` : ""))}</td></tr>`).join("")}</table>` : "";
    // Trend schwächste Zelle (Tagesminimum aus der Langzeitstatistik), falls eingerichtet
    let trend = "";
    const tr = (this._tr || []).filter((x) => Number.isFinite(x.v));
    if (tr.length > 1) {
      const W = 760, Hh = 160, lo = Math.min(-130, ...tr.map((x) => x.v)) - 10, hi = 10, x0 = tr[0].t, x1 = tr[tr.length - 1].t;
      const X = (t) => 40 + ((t - x0) / Math.max(1, x1 - x0)) * (W - 48), Y = (v) => 8 + ((hi - v) / (hi - lo)) * (Hh - 30);
      const d = tr.map((x, i) => `${i ? "L" : "M"}${X(x.t).toFixed(1)},${Y(x.v).toFixed(1)}`).join("");
      const gl = [0, -this._config.warn_mv, -this._config.alarm_mv].map((v) => `<line x1="40" x2="${W - 8}" y1="${Y(v).toFixed(1)}" y2="${Y(v).toFixed(1)}" stroke="${v === 0 ? "#999" : v === -this._config.warn_mv ? "#f2a900" : "#e53935"}" stroke-dasharray="4 3"/><text x="35" y="${(Y(v) + 3.5).toFixed(1)}" text-anchor="end" font-size="10" fill="#555">${v}</text>`).join("");
      const df = (t) => new Date(t).toLocaleDateString(L, { day: "2-digit", month: "2-digit", year: "2-digit" });
      const TD = { t: 8, b: Hh - 22, l: [this._t("kpi.min")], c: ["#1e88e5"], d: tr.map((x) => [+X(x.t).toFixed(1), df(x.t), [this._xhMv(x.v)], [this._xhCls(x.v)], []]) };
      trend = `<h2${rx(tx("rx.trend"))}>${esc(this._t("trend.title"))}</h2><svg viewBox="0 0 ${W} ${Hh}" width="100%" style="max-width:${W}px" xmlns="http://www.w3.org/2000/svg" data-xh="${esc(JSON.stringify(TD))}">${gl}<path d="${d}" fill="none" stroke="#1e88e5" stroke-width="1.8"/><text x="40" y="${Hh - 6}" font-size="10" fill="#555">${df(x0)}</text><text x="${W - 8}" y="${Hh - 6}" text-anchor="end" font-size="10" fill="#555">${df(x1)}</text></svg>
        <p>${esc(this._t("rep.trend_val", { a: tr[0].v, da: df(x0), b: tr[tr.length - 1].v, db: df(x1) }))}</p>`;
    }
    // BMS-Ereignislog: Zusammenfassung und Fehler
    let bms = "";
    if (B) {
      const Z = B.zusammenfassung || {}, errs = (B.rows || []).filter((o) => o.cat === "err").slice(0, 30);
      const when = (t) => { const ms = Date.parse(String(t).replace(" ", "T")); return isFinite(ms) ? new Date(ms).toLocaleString(L, { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" }) : String(t || "–"); };
      bms = `<h2>${esc(this._t("rep.bms"))}</h2><ul>${Z.letzte_kalibrierung ? `<li>${esc(this._t("bms.cal_last", { t: when(Z.letzte_kalibrierung), soc: this._bmsCalLast(Z), n: Z.kalibrierungen_30_tage != null ? Z.kalibrierungen_30_tage : "–" }))}</li>` : ""}
        <li>${esc(Z.letzter_fehler ? this._t("bms.fault_last", { t: Z.letzter_fehler }) : this._t("bms.no_fault"))}</li></ul>
        <h3>${esc(this._t("rep.errors", { n: B.tage || 90 }))}</h3>${errs.length ? `<table>${errs.map((o) => `<tr><th>${esc(when(o.t))}</th><td>${esc(o.event || "")}</td><td>${o.unit ? esc(this._t("tower", { t: o.unit })) : ""}</td></tr>`).join("")}</table>` : `<p>${esc(this._t("rep.no_errors"))}</p>`}`;
    }
    const full = X.full && X.full.ts ? new Date(X.full.ts).toLocaleDateString(L, { day: "2-digit", month: "2-digit", year: "numeric" }) : X.full && X.full.now ? this._t("rf.full_now") : this._t("rf.unknown");
    const title = `${this._t("rep.title")} – ${this._autoTitle(this._layout())}`;
    return `<!doctype html><html lang="${esc(this._lng || "de")}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${esc(title)}</title>
<style>body{font:14px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;color:#222;background:#fff;max-width:900px;margin:24px auto;padding:0 16px}h1{font-size:22px;margin:0 0 4px}h2{font-size:17px;margin:26px 0 8px;border-bottom:1px solid #ddd;padding-bottom:4px}h3{font-size:14px;margin:16px 0 6px}
table{border-collapse:collapse;font-variant-numeric:tabular-nums;margin:6px 0;font-size:12.5px}th,td{border-bottom:1px solid #e5e5e5;padding:3px 8px;text-align:left;white-space:nowrap}th{font-weight:500;color:#555}td.warn{background:#fff3cd}td.bad{background:#fde2e1}small{color:#777}
.meta{color:#555}.cap{margin:14px 0 4px;color:#555}.leg span{display:inline-flex;align-items:center;gap:4px;margin-right:12px;font-size:12px}.leg i{width:12px;height:3px;display:inline-block}footer{margin-top:30px;color:#777;font-size:12px;border-top:1px solid #ddd;padding-top:8px}
svg[data-xh]{cursor:crosshair;touch-action:pan-y;-webkit-user-select:none;user-select:none;-webkit-touch-callout:none}.xhl{stroke:#777;stroke-width:1;stroke-dasharray:3 2;pointer-events:none}[data-tip]{cursor:help}th[data-tip],h2[data-tip],.cap[data-tip]{text-decoration:underline dotted #999;text-underline-offset:3px}
.xhb{position:absolute;display:none;z-index:9;pointer-events:none;background:#fff;border:1px solid #bbb;border-radius:6px;box-shadow:0 2px 10px rgba(0,0,0,.18);padding:6px 8px;font-size:12px;line-height:1.35;max-width:300px}
.xhb b{display:block;margin-bottom:3px}.xhb .r{display:flex;gap:6px;align-items:baseline;padding:0 3px;border-radius:3px}.xhb .r i{align-self:center}.xhb .r i{width:8px;height:8px;border-radius:50%;flex:none}
.xhb .r span:last-child{margin-left:auto;padding-left:10px;white-space:nowrap;font-variant-numeric:tabular-nums}.xhb .warn{background:#fff3cd}.xhb .bad{background:#fde2e1}.xhb .min{font-weight:600}.xhb .mk{color:#6d4c41;margin-top:3px;white-space:normal}.xhb .tx{white-space:normal}.xhb .tx+.tx{margin-top:3px}
@media print{body{margin:0}h2{break-after:avoid}table,svg{break-inside:avoid}.np,.xhb,.xhl{display:none!important}[data-tip]{text-decoration:none!important}}</style></head><body>
<h1>${esc(title)}</h1><p class="meta">${esc(this._t("rep.created", { t: now.toLocaleString(L, { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" }) }))} · ${esc(this._t("rf.c_full"))}: ${esc(full)}</p><p class="meta np xht" hidden>${esc(this._t("rep.xh_hint"))}</p>
<h2>${esc(this._t("rep.now"))}</h2>${now1}${mods}
<h2>${esc(this._t("rep.hist"))}</h2><p>${esc(this._t("hist.intro"))}</p>${hist}
${cells}${bal}${cap}${marks}${trend}${bms}
<footer>${esc(this._t("rep.footer", { v: AZ_VERSION }))}</footer><script>${AZ_XH_JS}</script></body></html>`;
  },
  async _reportDownload() {
    if (this._repBusy) return;
    this._repBusy = true; this._repErr = ""; this._renderHist();
    try {
      const html = await this._reportHtml();
      const url = URL.createObjectURL(new Blob([html], { type: "text/html;charset=utf-8" }));
      const a = document.createElement("a");
      a.href = url; a.download = `akku-bericht-${new Date().toISOString().slice(0, 10)}.html`;
      this._hdlg.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 60e3);
    } catch (e) { this._repErr = String((e && e.message) || e); }
    this._repBusy = false; this._renderHist();
  },
  async _reportText() {
    await this._reportData();
    const lines = [this._infoText(), ""], T = this._layout().towers;
    if (this._hIdx && this._hIdx.days && this._hIdx.days.length) {
      lines.push(this._t("rep.hist"), this._t("rep.hist_min"));
      T.forEach((t, ti) => {
        const S = this._histSeries(ti, "min", 0), last = S.days.slice(-14);
        if (!last.length) return;
        if (T.length > 1) lines.push(this._t("tower", { t: t.t }));
        lines.push([this._t("rep.day").padEnd(10), this._t("rep.soc").padEnd(6), ...Array.from({ length: S.nm }, (_, m) => String(m + 1).padStart(6))].join(" "));
        for (const e of last) lines.push([e.day.padEnd(10), (e.msoc != null ? `${this._n(e.msoc)} %` : "–").padEnd(6), ...Array.from({ length: S.nm }, (_, m) => { const v = S.val(e, m); return String(v == null ? "–" : v).padStart(6); })].join(" "));
      });
    }
    const all = this._hIdx && this._hIdx.all;
    if (all && all.some((e) => Array.isArray(e.cd))) {
      T.forEach((t, ti) => {
        const S = this._cellSeries(ti, this._cellAutoMod(ti), 0, true);
        if (!S.days.length) return;
        lines.push("", this._t("rep.cells", { name: this._t(T.length > 1 ? "mod.name_tower" : "mod.name", { t: t.t, m: S.mi + 1 }) }));
        lines.push([this._t("hist.col_cell"), ...this._cellHeads(S), this._t("hist.change")].join(" | "));
        for (const c of S.order.slice(0, 10)) { const x = S.stat[c]; lines.push([S.name(c), x.a == null ? "–" : `${x.a} mV`, x.b == null ? "–" : `${x.b} mV`, x.a != null && x.b != null ? `${x.b - x.a} mV` : "–"].join(" | ")); }
      });
    }
    if (all && all.some((e) => Array.isArray(e.bm))) {
      lines.push("", this._t("rep.bal"));
      T.forEach((t, ti) => {
        const S = this._balSeries(ti, 365);
        if (!S.days.length) return;
        if (T.length > 1) lines.push(this._t("tower", { t: t.t }));
        lines.push([this._t("info.mod"), this._t("hist.bal_avg"), this._t("hist.bal_days"), this._t("hist.bal_cells")].join(" | "));
        for (const x of this._balStats(S, ti)) lines.push([x.m + 1, `${this._n(x.avg, 1)} min`, `${this._n(x.share)} %`, x.cells == null ? "–" : this._n(x.cells, 1)].join(" | "));
      });
    }
    if (all && (all.some((e) => e.ix >= 3) || this._histEnds().length)) {
      const C = this._capData(0);
      lines.push("", this._t("rep.cap"), ...this._capSum(C).map((x) => "- " + x));
      for (const m of C.meas.slice(-12).reverse()) lines.push(`${m.day}  ${this._t(m.k === "l" ? "hist.cap_l" : "hist.cap_v")}: ${this._n(m.kwh, 2)} kWh${C.nom ? ` (${this._n((100 * m.kwh) / C.nom)} %)` : ""}, ${this._n((m.b - m.a) / 3600)} h`);
    }
    const B = this._bmsD;
    if (B) {
      const Z = B.zusammenfassung || {};
      lines.push("", this._t("rep.bms"));
      if (Z.letzte_kalibrierung) lines.push(this._t("bms.cal_last", { t: Z.letzte_kalibrierung, soc: this._bmsCalLast(Z), n: Z.kalibrierungen_30_tage != null ? Z.kalibrierungen_30_tage : "–" }));
      lines.push(Z.letzter_fehler ? this._t("bms.fault_last", { t: Z.letzter_fehler }) : this._t("bms.no_fault"));
    }
    lines.push("", this._t("rep.footer", { v: AZ_VERSION }));
    return lines.join("\n");
  },
  async _reportCopy() {
    const t = await this._reportText();
    let ok = false;
    try { if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(t); ok = true; } } catch (e) { ok = false; }
    if (!ok) {
      const ta = document.createElement("textarea"); ta.value = t; ta.style.cssText = "position:fixed;opacity:0";
      this._hdlg.appendChild(ta); ta.select();
      try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
      ta.remove();
    }
    this._rcopied = ok; this._renderHist(); clearTimeout(this._rcT); this._rcT = setTimeout(() => { this._rcopied = false; this._renderHist(); }, 2000);
  },
});

/* ======================= Andere Karten des Pakets im Fenster (Bilanz, Steuerung) ======================= */
const AZ_POPS = { bilanz: { tag: "akku-bilanz-card", btn: "pop.bilanz", title: "pop.bilanz_t", w: "min(1000px, 96vw)" },
  steuerung: { tag: "akku-steuerung-card", btn: "pop.steuerung", title: "pop.steuerung_t", w: "min(620px, 96vw)" } };
Object.assign(AkkuZellenCard.prototype, {
  // Optionen der Karte im Fenster, null = kein Knopf
  _popCfg(kind) {
    const v = this._config[kind], P = AZ_POPS[kind];
    if (!P || !window.customElements) return null;
    if (!customElements.get(P.tag)) {
      // Karte (noch) nicht geladen – lädt sie später (Reihenfolge der Ressourcen), den Knopf dann nachzeichnen
      if (customElements.whenDefined && !(this._popWait || (this._popWait = {}))[kind]) {
        this._popWait[kind] = true;
        customElements.whenDefined(P.tag).then(() => { this._sig = ""; if (this._card || this._hass) this._draw(); });
      }
      return null;
    }
    if (kind === "bilanz") {
      if (v === false) return null;
      const c = this._config; // gleiche Akku-Zähler wie die Kacheln, wenn die Bilanz-Optionen nichts anderes sagen
      return { ...(c.totals ? { totals: c.totals } : {}), ...(c.battery ? { battery: c.battery } : {}), ...(v && typeof v === "object" ? v : {}) };
    }
    return v && typeof v === "object" ? { ...v } : null;
  },
  _popBtnHtml() {
    return Object.keys(AZ_POPS).filter((k) => this._popCfg(k)).map((k) => `<button class="pollb bmsb" data-pop="${k}" title="${this._e(AZ_POPS[k].title)}">${this._e(AZ_POPS[k].btn)}</button>`).join("");
  },
  _openPop(kind) {
    const P = AZ_POPS[kind], cfg = this._popCfg(kind);
    if (!P || !cfg) return;
    this._pops = this._pops || {};
    let X = this._pops[kind];
    if (X && (!X.d.isConnected || X.lng !== (this._lng || "de"))) { X.d.remove(); X = null; }
    if (!X) {
      const d = azDialog();
      d.className = "azd popd";
      d.style.width = P.w;
      d.innerHTML = `<div class="dh"><div class="dtl">${this._e(P.title)}</div><span class="dst"></span><button class="dx" aria-label="${this._e("dlg.close")}">✕</button></div><div class="dbody"></div>`;
      this.shadowRoot.appendChild(d);
      d.querySelector(".dx").addEventListener("click", () => d.close());
      d.addEventListener("click", (ev) => { if (ev.target === d) d.close(); });
      // die Karte selbst: ohne eigenen Titel und Rahmen (der steht im Fenster)
      const el = document.createElement(P.tag);
      el.setConfig({ ...(this._config.language && !cfg.language ? { language: this._config.language } : {}), ...cfg, type: `custom:${P.tag}`, title: cfg.title || false, ...(P.tag === "akku-steuerung-card" ? { paket: false } : {}) }); // Knopf „Paket“ hat die Karte selbst
      el.style.setProperty("--ha-card-box-shadow", "none"); el.style.setProperty("--ha-card-border-width", "0");
      d.querySelector(".dbody").appendChild(el);
      X = this._pops[kind] = { d, el, lng: this._lng || "de" };
    }
    X.el.hass = this._hass;
    if (!X.d.open) X.d.showModal();
  },
});

/* ======================= Paket: Karten, Integrationen, Umgebung (B-110) ======================= */
// Karten des Pakets in der Reihenfolge des Fensters. k = Dateiname ohne „-card.js“ (so bindet die Lade-Datei sie ein),
// tag = Element, an dem man sieht, dass die Karte läuft; ab = erste Fassung, die sich in globalThis.HA_BYD_KARTEN meldet
// (eine ältere läuft „ohne Versionsangabe“); need = wofür Akku-Zellen sie braucht.
const AZ_PK_CARDS = [
  { k: "akku-zellen", tag: "akku-zellen-card", ab: "0.43.0", need: "self" },
  { k: "akku-steuerung", tag: "akku-steuerung-card", ab: "0.42.0", need: "steuerung" },
  { k: "akku-bilanz", tag: "akku-bilanz-card", ab: "0.5.1", need: "bilanz" },
  { k: "pv-auswertung-neo", tag: "reiter-neo-card-editor", ab: "0.11.1" },
  { k: "pv-statistik", tag: "pv-statistik-card", ab: "0.7.3" },
  { k: "mppt-heatmap", tag: "mppt-heatmap-card", ab: "0.8.4" },
  { k: "sonnen-vorschau", tag: "sonnen-vorschau-card", ab: "0.4.2" },
  { k: "reiter", tag: "reiter-card", ab: "0.3.1" },
  { k: "byd-akku-dashboard", tag: "ll-strategy-dashboard-byd-akku", ab: "0.4.1" },
  { k: "daten-import", tag: "daten-import-card", ab: "0.3.4" },
];
const AZ_PK_INTS = [{ d: "byd_hvs", need: "pk.need_req", inh: "pk.i_byd", req: true }, { d: AZ_LOGGER, need: "pk.need_log", inh: "pk.i_log" },
  { d: "fronius_battery_manager", need: "pk.need_log", inh: "pk.i_fbm", opt: true }];
// Ergebnisse für alle Karten der Seite gemeinsam; geholt erst beim Öffnen des Fensters (jedes Öffnen prüft neu)
const AZ_PK = { heads: null, ints: null, bp: null, busy: null, at: 0 };
const azPkReg = () => { try { return globalThis.HA_BYD_KARTEN || {}; } catch (e) { return {}; } };
const AZ_PK_VER = /\b[A-Z_]+_VERSION = "([0-9.]+)"/; // dieselbe Zeile, aus der tools/paket_bauen.py die Version liest
// Versionen aus der Lade-Datei (import "./akku-zellen-card.js?v=0.43.0"), die azStaleCheck ohnehin ungecacht holt
const azPkLoaderVers = () => {
  const o = {};
  if (azLoaderTxt) for (const m of azLoaderTxt.matchAll(/import\s+"\.\/([a-z-]+)-card\.js\?v=([0-9.]+)"/g)) o[m[1]] = m[2];
  return o;
};
// Nur der Ort einer Adresse, nie Rechner oder IP: /hacsfiles (Marketplace), /local (von Hand) oder „…“
const azPkDir = (p) => (/^\/hacsfiles\//.test(p) ? "/hacsfiles" : /^\/local\//.test(p) ? "/local" : "…");
// Karten-Dateien, die Home Assistant als eigene Ressource lädt (<script src> im Kopf der Seite)
const azPkScripts = () => {
  const out = [];
  try {
    for (const s of document.querySelectorAll("script[src]")) {
      const u = new URL(s.src, location.href), m = /\/([a-z-]+)-card\.js$/.exec(u.pathname);
      if (m && AZ_PK_CARDS.some((c) => c.k === m[1])) out.push({ k: m[1], url: u.href, dir: azPkDir(u.pathname) });
    }
  } catch (e) { /* ohne document */ }
  return out;
};
// Version einer Karten-Datei auf dem Server: nur so weit lesen, bis die Zeile „…_VERSION = "x.y.z"“ da ist (erste ~20 KB)
async function azPkHead(url) {
  const r = await fetch(url, { cache: "no-store" });
  if (!r.ok) return null;
  if (!r.body || !r.body.getReader) { const m = AZ_PK_VER.exec(await r.text()); return m ? m[1] : null; }
  const rd = r.body.getReader(), dec = new TextDecoder();
  let t = "";
  try {
    while (t.length < 300000) {
      const { done, value } = await rd.read();
      if (done) break;
      t += dec.decode(value, { stream: true });
      const m = AZ_PK_VER.exec(t);
      if (m) return m[1];
    }
  } finally { try { rd.cancel(); } catch (e) { /* schon zu Ende */ } }
  return null;
}
const azPkRepo = (u) => { const m = /github\.com\/([^/\s]+\/[^/#?\s]+)/i.exec(String(u || "")); return m ? m[1].replace(/\.git$/i, "").toLowerCase() : null; };
// Browser bzw. App, ohne Versionsnummern
const azPkBrowser = (app) => {
  const u = (typeof navigator !== "undefined" && navigator.userAgent) || "";
  const os = /iPhone|iPad|iPod/.test(u) ? "iOS" : /Android/.test(u) ? "Android" : /Mac OS X|Macintosh/.test(u) ? "macOS" : /Windows/.test(u) ? "Windows" : /CrOS/.test(u) ? "ChromeOS" : /Linux/.test(u) ? "Linux" : "";
  const b = /Home ?Assistant\//i.test(u) ? app : /Edg\//.test(u) ? "Edge" : /OPR\//.test(u) ? "Opera" : /Firefox\/|FxiOS\//.test(u) ? "Firefox" : /Chrome\/|CriOS\//.test(u) ? "Chrome" : /Safari\//.test(u) ? "Safari" : "Browser";
  return os ? `${b} (${os})` : b;
};
// Blueprints des Pakets in HA zählen (wie die Akku-Steuerung: Dateiname aus ihrer Liste UND author-Zeile des Pakets)
const azPkBpCount = (list, m) => {
  let n = 0, old = 0;
  for (const [path, x] of Object.entries(list || {})) {
    const base = path.replace(/^.*\//, "").replace(/\.yaml$/, ""), md = x && x.metadata;
    if (!md || !Object.prototype.hasOwnProperty.call(m, base)) continue;
    const a = String(md.author == null ? "" : md.author).trim(), v = /^ha-byd-hvs-hvm-logger (\d+\.\d+\.\d+)$/.exec(a);
    if (!v && a !== "akku-zellen-card") continue; // bis Paket 1.31.1 stand dort „akku-zellen-card“
    n++;
    if (!v || azVerCmp(v[1], m[base]) < 0) old++;
  }
  return { n, old };
};
Object.assign(AkkuZellenCard.prototype, {
  // Knopf „Paket“ ganz rechts; oranger Punkt nur, wenn etwas nicht passt (nicht zusätzlich zum gelben Hinweis „alte Fassung“)
  _pkBtnHtml() {
    if (this._config.paket === false) return "";
    const n = this._staleInfo ? 0 : this._pkIssues();
    return `<button class="pollb bmsb pkb" data-pk-open title="${this._e(n ? "pk.dot" : "pk.tip")}">${this._e("pk.btn")}${n ? `<i class="pkdot"></i>` : ""}</button>`;
  },
  // Zahl der Punkte, die nicht passen – höchstens alle 5 s neu gerechnet (läuft bei jedem Zeichnen)
  _pkIssues() {
    if (this._pkN != null && Date.now() - this._pkNAt < 5000) return this._pkN;
    let n = 0;
    try {
      const late = typeof performance === "undefined" || performance.now() > 20000; // Karten laden nacheinander: „fehlt“ erst nach 20 s
      n = this._pkCards().filter((r) => r.st === "warn" && (late || r.t !== "pk.st_miss")).length;
      if (AZ_PK.bp && this._pkBp().st === "warn") n++;
      if (AZ_PK.ints) n += this._pkInts().filter((r) => r.st === "warn").length;
    } catch (e) { n = 0; }
    this._pkN = n; this._pkNAt = Date.now();
    return n;
  },
  // Zeilen der Karten-Tabelle: bv = Version im Browser ("?" = läuft, meldet keine), sv = auf dem Server, st = ok | warn | off | info
  _pkCards() {
    const K = azPkReg(), LV = azPkLoaderVers(), H = AZ_PK.heads || {}, ce = typeof customElements !== "undefined" ? customElements : null, S = azPkScripts();
    return AZ_PK_CARDS.map((c) => {
      const e = K[c.k], def = !!(ce && ce.get(c.tag)), alle = (e && Array.isArray(e.alle) && e.alle) || [];
      const bv = e && e.v ? e.v : def ? "?" : null, sv = LV[c.k] || H[c.k] || null;
      const quellen = (LV[c.k] ? 1 : 0) + S.filter((x) => x.k === c.k).length; // Lade-Datei + eigene Ressourcen dieser Karte
      const r = { k: c.k, need: c.need, bv, sv, st: "ok", t: "pk.st_ok", x: {} };
      if (!def) Object.assign(r, c.need === "steuerung" && this._config.steuerung ? { st: "warn", t: "pk.st_miss" } : { st: "off", t: "pk.st_off" });
      else if (alle.length > 1 || (bv === "?" && alle.length) || quellen > 1) {
        // zweimal eingebunden (zweite Ressource, alte Datei): die zuerst geladene Fassung läuft, jede weitere bleibt unbenutzt –
        // eine Fassung von vor 1.55.0 meldet sich nicht, dann zählen die Quellen (Lade-Datei + <script>)
        const vs = [bv === "?" ? this._t("pk.v_unk") : bv, ...(e && e.v ? alle.slice(1) : alle)];
        while (vs.length < quellen) vs.push(this._t("pk.v_unk"));
        Object.assign(r, { st: "warn", t: "pk.st_dup", x: { v: vs.join(", ") } });
      } else if (bv === "?") Object.assign(r, sv && azVerCmp(sv, c.ab) >= 0 ? { st: "warn", t: "pk.st_old" } : { st: "info", t: "pk.st_unk" });
      else if (!sv) Object.assign(r, { st: "info", t: AZ_PK.busy ? "pk.wait" : "pk.st_run" });
      else if (azVerCmp(bv, sv) < 0) Object.assign(r, { st: "warn", t: "pk.st_old" });
      else if (azVerCmp(bv, sv) > 0) Object.assign(r, { st: "warn", t: "pk.st_diff" });
      return r;
    });
  },
  // Blueprints: welche zum Paket gehören und welcher Stand neu ist, weiß nur die laufende Akku-Steuerung (meldet sie mit)
  _pkBp() {
    const m = (azPkReg()["akku-steuerung"] || {}).bp, B = AZ_PK.bp, h = this._hass;
    const neu = m ? Object.values(m).reduce((a, v) => (!a || azVerCmp(v, a) > 0 ? v : a), null) : null;
    const r = { k: "blueprints", bv: null, sv: neu, st: "info", t: "pk.bp_na", x: {} };
    if (!m) return r;
    if (!h || !h.user || !h.user.is_admin) return { ...r, t: "pk.bp_admin" };
    if (!B) return { ...r, t: "pk.wait" };
    if (B.err) return { ...r, t: "pk.bp_err" };
    if (!B.n) return { ...r, st: "off", t: "pk.bp_none" };
    return B.old ? { ...r, st: "warn", t: "pk.bp_old", x: { n: B.n, o: B.old } } : { ...r, st: "ok", t: "pk.bp_ok", x: { n: B.n } };
  },
  // Integrationen: Version aus dem Manifest (geht auch ohne Admin), eingerichtet = geladen und mit Entitäten
  _pkInts() {
    const h = this._hass, I = AZ_PK.ints, comp = (h && h.config && Array.isArray(h.config.components) && h.config.components) || [];
    let E = null;
    return AZ_PK_INTS.map((x) => {
      const mf = I ? I[x.d] : undefined, on = comp.includes(x.d); // mf: undefined = wird geprüft, null = nicht installiert
      if (x.opt && !on && !mf) return null;
      const r = { d: x.d, name: (mf && mf.name) || x.d, need: x.need, inh: x.inh, v: (mf && mf.version) || null, st: "ok", t: "pk.ist_ok", x: {} };
      const miss = x.req ? "warn" : "off";
      if (!on) return mf === undefined ? { ...r, st: "info", t: "pk.wait" } : { ...r, st: miss, t: mf ? "pk.ist_nosetup" : "pk.ist_none" };
      if (E == null) E = h && h.entities ? Object.values(h.entities) : [];
      if (h && h.entities && !E.some((e) => e && e.platform === x.d)) return { ...r, st: miss, t: "pk.ist_noent" };
      const up = mf ? this._pkUpdate(x.d, mf) : null;
      return up ? { ...r, st: "warn", t: "pk.ist_upd", x: { v: up } } : r;
    }).filter(Boolean);
  },
  // „neuere Version verfügbar“ nur über eine Update-Entität (Marketplace): am Bild der Marke (Domain) oder am Repository
  _pkUpdate(d, mf) {
    const S = (this._hass && this._hass.states) || {}, rp = azPkRepo(mf.documentation) || azPkRepo(mf.issue_tracker);
    for (const id in S) {
      if (!id.startsWith("update.")) continue;
      const s = S[id], a = (s && s.attributes) || {}, pic = /brands\.home-assistant\.io\/(?:_\/)?([a-z0-9_]+)\//.exec(String(a.entity_picture || ""));
      if (!((pic && pic[1] === d) || (rp && azPkRepo(a.release_url) === rp))) continue;
      return s.state === "on" && a.latest_version && String(a.latest_version) !== String(mf.version || "") ? String(a.latest_version) : null;
    }
    return null;
  },
  // Umgebung als [Beschriftung, Wert] – ohne Adressen, Namen, Seriennummern, Entitäts-IDs
  _pkEnv() {
    const h = this._hass || {}, lng = this._lng || "de", L = azPkg(), S = azPkScripts();
    let ln = lng;
    try { ln = new Intl.DisplayNames([lng], { type: "language" }).of(lng) || lng; ln = ln.charAt(0).toUpperCase() + ln.slice(1); } catch (e) { /* Kürzel */ }
    let lt;
    if (L) {
      let dir = "…";
      try { dir = azPkDir(new URL(L.url, location.href).pathname); } catch (e) { /* bleibt … */ }
      lt = S.length ? this._t("pk.e_both", { p: dir, n: S.length }) : this._t("pk.e_loader", { p: dir });
    } else lt = S.length ? this._t("pk.e_single", { p: [...new Set(S.map((s) => s.dir))].join(", "), n: S.length }) : "–";
    const p = this._config.prefix || "byd", ty = this._s(`sensor.${p}_battery_type`), typ = ty && !["unknown", "unavailable", ""].includes(ty.state) ? ty.state : null;
    const LY = this._layout(), T = LY.towers || [], perT = Math.max(0, ...T.map((t) => t.modules.length)), kwh = AZ_KWH[typ] ? AZ_KWH[typ] * LY.mods.length : null;
    const bat = typ ? this._t("info.type_val", { type: typ, t: T.length, m: perT, kwh: kwh ? this._n(kwh, 1) : "–" }) : `${T.length} × ${perT} ${this._t("info.modules")}`; // ohne Typ-Sensor nur Türme × Module
    return [
      [this._t("pk.e_ha"), (h.config && h.config.version) || "–"],
      [this._t("pk.e_view"), `${ln} · ${azPkBrowser(this._t("pk.e_app"))} · ${this._t(h.user && h.user.is_admin ? "pk.e_admin" : "pk.e_user")}`],
      [this._t("pk.e_load"), lt],
      [this._t("pk.e_bat"), bat],
    ];
  },
  // holt, was nur übers Netz geht: Datei-Köpfe der einzeln eingebundenen Karten, Manifeste, Blueprint-Liste (Admins)
  _pkLoad() {
    if (AZ_PK.busy) return AZ_PK.busy;
    const h = this._hass;
    if (!h || !h.callWS) return Promise.resolve();
    const m = (azPkReg()["akku-steuerung"] || {}).bp, st = azStaleCheck();
    const heads = (async () => {
      if (st) await st; // Lade-Datei zuerst: deren ?v= gilt für ihre Karten
      const LV = azPkLoaderVers(), o = {};
      await Promise.all(azPkScripts().filter((s) => !LV[s.k]).map(async (s) => { try { const v = await azPkHead(s.url); if (v && !o[s.k]) o[s.k] = v; } catch (e) { /* bleibt offen */ } }));
      return o;
    })();
    const ints = Promise.all(AZ_PK_INTS.map(async (x) => { try { return [x.d, (await h.callWS({ type: "manifest/get", integration: x.d })) || null]; } catch (e) { return [x.d, null]; } }))
      .then((a) => Object.fromEntries(a));
    const bp = m && h.user && h.user.is_admin ? h.callWS({ type: "blueprint/list", domain: "automation" }).then((l) => azPkBpCount(l, m)).catch(() => ({ err: true })) : Promise.resolve(null);
    AZ_PK.busy = Promise.all([heads, ints, bp]).then(([a, b, c]) => { AZ_PK.heads = a; AZ_PK.ints = b; AZ_PK.bp = c; AZ_PK.at = Date.now(); })
      .catch(() => { AZ_PK.at = Date.now(); }).finally(() => { AZ_PK.busy = null; });
    return AZ_PK.busy;
  },
  _openPk() {
    if (this._pdlg && this._pdlg.isConnected && this._pdlgLng !== (this._lng || "de")) { this._pdlg.remove(); this._pdlg = null; }
    if (!this._pdlg || !this._pdlg.isConnected) {
      const d = azDialog();
      d.className = "azd bmsd pkd";
      d.innerHTML = `<div class="dh"><div class="dtl"></div><span class="dst"></span><button class="dx" aria-label="${this._e("dlg.close")}">✕</button></div><div class="dbody"></div>`;
      this._pdlgLng = this._lng || "de";
      this.shadowRoot.appendChild(d);
      d.querySelector(".dx").addEventListener("click", () => d.close());
      d.addEventListener("click", (ev) => {
        if (ev.target === d) { d.close(); return; }
        if (ev.target.closest("[data-pkcopy]")) this._pkCopy();
        else if (ev.target.closest("[data-pkreload]")) location.reload();
      });
      this._pdlg = d;
    }
    if (!this._pdlg.open) this._pdlg.showModal();
    const p = this._pkLoad();
    this._renderPk();
    p.then(() => { this._pkNAt = 0; this._renderPk(); this._draw(); });
  },
  _renderPk() {
    const d = this._pdlg;
    if (!d || !d.open) return;
    const L = azPkg(), C = this._pkCards(), B = this._pkBp(), I = this._pkInts(), wait = !!AZ_PK.busy || !AZ_PK.at;
    const n = [...C, B, ...I].filter((r) => r.st === "warn").length;
    d.querySelector(".dtl").innerHTML = `${this._e("pk.title")}${L ? `<span class="pkv">${this._e("ver.pkg", { v: L.paket })}</span>` : ""}`;
    const st = (r) => `<span class="pks ${r.st}">${r.st === "ok" ? "✓ " : r.st === "warn" ? "⚠ " : ""}${this._e(r.t, r.x)}</span>`;
    // „diese Karte“ = die Karte, in der das Fenster offen ist (Akku-Zellen oder Akku-Steuerung); Akku-Zellen trägt das Fenster
    const self = this._pkSelf || "akku-zellen";
    const need = (r) => (r.k === self ? this._t("pk.need_self") : r.need === "self" ? this._t("pk.need_btn", { b: this._t("pk.btn") })
      : r.need ? this._t("pk.need_btn", { b: this._t(`pop.${r.need}`) }) : "");
    const v = (x) => azEsc(x == null ? "–" : x === "?" ? this._t("pk.v_unk") : x);
    const crow = (r) => `<tr class="${r.st}"><td><b>${this._e(`pk.n.${r.k}`)}</b>${need(r) ? `<span class="pkneed">${azEsc(need(r))}</span>` : ""}<small>${this._e(`pk.d.${r.k}`)}</small></td>`
      + `<td class="pkvv">${v(r.bv)}</td><td class="pkvv">${v(r.sv)}</td><td>${st(r)}</td></tr>`;
    const irow = (r) => `<tr class="${r.st}"><td><b>${azEsc(r.name)}</b>${r.name !== r.d ? ` <span class="pkdom">${azEsc(r.d)}</span>` : ""}<span class="pkneed">${this._e(r.need)}</span><small>${this._e(r.inh)}</small></td>`
      + `<td class="pkvv">${v(r.v)}</td><td>${st(r)}</td></tr>`;
    const sum = wait ? `<div class="pksum"><span>${this._e("pk.wait_all")}</span></div>`
      : n ? `<div class="pksum warn"><span class="ic">⚠</span><span>${this._e("pk.sum_warn", { n })}</span></div>`
      : `<div class="pksum ok"><span class="ic">✓</span><span>${this._e("pk.sum_ok")}</span></div>`;
    const env = this._pkEnv().map(([a, b]) => `<span>${azEsc(a)}</span><span>${azEsc(b)}</span>`).join("");
    d.querySelector(".dbody").innerHTML = `${sum}
      <div class="pksec">${this._e("pk.sec_cards")}</div>
      <table class="itab pkt"><tr><th>${this._e("pk.h_card")}</th><th>${this._e("pk.h_browser")}</th><th>${this._e("pk.h_server")}</th><th>${this._e("pk.h_status")}</th></tr>${[...C, B].map(crow).join("")}</table>
      <div class="pksec">${this._e("pk.sec_ints")}</div>
      <table class="itab pkt"><tr><th>${this._e("pk.h_int")}</th><th>${this._e("pk.h_ver")}</th><th>${this._e("pk.h_status")}</th></tr>${I.map(irow).join("")}</table>
      <div class="pksec">${this._e("pk.sec_env")}</div><div class="pkenv">${env}</div>
      <div class="ifoot"><button class="bmore" data-pkcopy>${this._e(this._pkCopied === false ? "pk.copy_fail" : this._pkCopied ? "pk.copied" : "pk.copy")}</button><button class="bmore" data-pkreload>${this._e("pk.reload")}</button><span class="pknote">${this._e("pk.copy_note")}</span></div>`;
  },
  // Text für Forum, PN oder GitHub: technische Namen der Karten und Integrationen, keine Adressen, Namen, Seriennummern, Entitäts-IDs
  _pkText() {
    const L = azPkg(), rows = [...this._pkCards(), this._pkBp()], I = this._pkInts();
    const tbl = (R) => { const w = R[0].map((_, i) => Math.max(...R.map((r) => String(r[i] ?? "").length))); return R.map((r) => r.map((c, i) => String(c ?? "").padEnd(w[i])).join("  ").trimEnd()).join("\n"); };
    const v = (x) => (x == null ? "–" : x === "?" ? this._t("pk.v_unk") : x);
    return [`BYD HVS/HVM Logger – ${this._t("pk.title")} – ${new Date().toLocaleString(this._lang())}`,
      L ? this._t("ver.pkg", { v: L.paket }) : null,
      ...this._pkEnv().map(([a, b]) => `${a}: ${b}`), "",
      tbl([[this._t("pk.h_card"), this._t("pk.h_browser"), this._t("pk.h_server"), this._t("pk.h_status")], ...rows.map((r) => [r.k, v(r.bv), v(r.sv), this._t(r.t, r.x)])]), "",
      tbl([[this._t("pk.h_int"), this._t("pk.h_ver"), this._t("pk.h_status")], ...I.map((r) => [r.d, v(r.v), this._t(r.t, r.x)])]), "",
      this._verLine()].filter((x) => x != null).join("\n");
  },
  async _pkCopy() {
    const t = this._pkText();
    let ok = false;
    try { if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(t); ok = true; } } catch (e) { ok = false; }
    if (!ok) { // ohne https (http://homeassistant.local:8123) gibt es navigator.clipboard nicht
      const ta = document.createElement("textarea"); ta.value = t; ta.style.cssText = "position:fixed;opacity:0";
      this._pdlg.appendChild(ta); ta.select();
      try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
      ta.remove();
    }
    this._pkCopied = ok; this._renderPk(); clearTimeout(this._pkCT); this._pkCT = setTimeout(() => { this._pkCopied = null; this._renderPk(); }, 2000);
  },
});
const AZ_PK_CSS = `
.hd .pkb, .ntop .pkb { position: relative; }
.pkb .pkdot { position: absolute; top: -3px; right: -3px; width: 8px; height: 8px; border-radius: 50%; background: var(--az-warn); box-shadow: 0 0 0 2px var(--ha-card-background, var(--card-background-color, #fff)); }
dialog.pkd { width: min(840px, 96vw); }
.pkd .dtl { min-width: 0; text-align: left; padding-left: 4px; }
.pkv { margin-left: 10px; font-size: 12px; font-weight: 400; color: var(--secondary-text-color); }
.pksum { display: flex; gap: 8px; align-items: flex-start; padding: 8px 10px; border-radius: 8px; font-size: 13px; line-height: 1.4; background: color-mix(in srgb, var(--secondary-text-color) 8%, transparent); }
.pksum.ok { background: color-mix(in srgb, var(--az-ok) 13%, transparent); }
.pksum.warn { background: color-mix(in srgb, var(--az-warn) 15%, transparent); }
.pksum .ic { font-weight: 600; }
.pksec { font-size: 14px; font-weight: 500; margin: 16px 0 4px; }
.pkt td { white-space: normal; vertical-align: top; }
.pkt td b { font-weight: 500; }
.pkt td small { display: block; color: var(--secondary-text-color); font-size: 11.5px; line-height: 1.35; margin-top: 1px; }
.pkt .pkvv { white-space: nowrap; }
.pkt tr.warn td { background: color-mix(in srgb, var(--az-warn) 10%, transparent); }
.pkneed { display: inline-block; margin-left: 6px; font-size: 10.5px; line-height: 1.5; padding: 0 6px; border-radius: 999px; border: 1px solid var(--divider-color, rgba(127,127,127,.35)); color: var(--secondary-text-color); white-space: nowrap; }
.pkdom { font-size: 11px; color: var(--secondary-text-color); font-family: ui-monospace, monospace; }
.pks.ok { color: var(--az-ok); white-space: nowrap; }
.pks.warn { color: color-mix(in srgb, var(--az-warn) 70%, var(--primary-text-color)); font-weight: 500; }
.pks.off, .pks.info { color: var(--secondary-text-color); }
.pkenv { display: grid; grid-template-columns: max-content 1fr; gap: 3px 14px; font-size: 13px; }
.pkenv span:nth-child(odd) { color: var(--secondary-text-color); }
.pknote { font-size: 11.5px; color: var(--secondary-text-color); }
@media (max-width: 600px) { .pkt th, .pkt td { padding: 4px 5px; } .pkenv { grid-template-columns: 1fr; gap: 0; } .pkenv span:nth-child(even) { margin-bottom: 5px; } }
`;

/* ======================= BMS-Log: Monatsübersicht ======================= */
// Codes, die der Export über das ganze Log liefert (alles andere nur die letzten Tage, siehe byd_bmslog.py EXPORT_ALWAYS)
const AZ_BMS_ALWAYS = new Set([0, 1, 8, 9, 20, 101, 102, 103, 105, 106, 112, 113, 114, 115, 116, 117]);
Object.assign(AkkuZellenCard.prototype, {
  // Ausgleich je Monat kommt aus dem Tagesarchiv (index.json bm) – einmal laden, dann neu zeichnen
  async _bmsMonthsIdx() {
    if (this._bmsIdxBusy || !this._rpBase || !this._rpBase()) return;
    this._bmsIdxBusy = true;
    try { await this._rpIndex(); } catch (e) { /* ohne Archiv */ }
    this._bmsIdxBusy = false;
    this._bmsRender();
  },
  _bmsMonths(J) {
    const M = new Map(), get = (k) => { let m = M.get(k); if (!m) M.set(k, (m = { k, cal: 0, rough: 0, u: [], o: [], err: 0, fw: new Set(), on: new Set(), bal: [] })); return m; };
    const ok = (mk) => /^\d{4}-\d{2}$/.test(mk) && mk >= "2001"; // Jahr 2000 = Akku-Uhr nach dem Einschalten nicht gestellt
    for (const o of J.rows) {
      const t = String(o.t || ""), mk = t.slice(0, 7), ev = String(o.event || "");
      if (!ok(mk)) continue;
      if (o.code === 9 && o.unit > 0) get(mk).cal++;
      if (o.code === 8 && o.unit > 0) get(mk).rough++; // SOC calibration rough – selten, eigene Spalte nur wenn vorhanden
      // Fehler nur aus Codes bzw. Wörtern, die der Export über das ganze Log liefert – sonst wären die letzten 90 Tage überzählt
      if (o.cat === "err" && (AZ_BMS_ALWAYS.has(o.code) || /fault|error|alarm|protect/i.test(ev))) get(mk).err++;
      if (o.code >= 101 && o.code <= 103) get(mk).fw.add(t.slice(0, 10));
      if (o.code === 0 && /power on/i.test(ev)) get(mk).on.add(t.slice(0, 16));
    }
    for (const x of J.enden || []) { const mk = String(x[0]).slice(0, 7); if (ok(mk) && Number.isFinite(x[2]) && Number.isFinite(x[3])) get(mk)[x[1] === "u" ? "u" : "o"].push(x[1] === "u" ? x[2] - x[3] : x[3] - x[2]); }
    for (const e of (this._rpIdx && this._rpIdx.values()) || []) {
      if (!e || !e.day || !Array.isArray(e.bm)) continue;
      const v = e.bm.flat().filter((x) => Number.isFinite(x));
      if (v.length) get(e.day.slice(0, 7)).bal.push(v.reduce((s, x) => s + x, 0) / v.length);
    }
    return [...M.values()].sort((a, b) => (a.k < b.k ? 1 : -1));
  },
  _bmsMonthsHtml(J) {
    const S = this._bms, mr = S.mr != null ? S.mr : 12, all = this._bmsMonths(J), rows = mr ? all.slice(0, mr) : all;
    const seg = `<span class="bseg">${[12, 24, 0].map((n) => `<button data-bmr="${n}" aria-pressed="${mr === n}">${n ? this._e("bms.m.months", { n }) : this._e("hist.all")}</button>`).join("")}</span>`;
    if (!rows.length) return `<div class="bfil">${seg}</div><div class="bmsg">${this._e("bms.m.none")}</div>`;
    const jump = (a) => (a.length ? `${a.length} · Ø ${this._n(a.reduce((s, x) => s + x, 0) / a.length)}` : "–");
    const lab = (mk) => this._dfmt(new Date(mk + "-15T12:00:00").getTime(), { month: "short", year: "numeric" });
    const hasR = all.some((m) => m.rough);
    const tr = rows.map((m) => `<tr><th>${azEsc(lab(m.k))}</th><td>${m.cal || "–"}</td>${hasR ? `<td>${m.rough || "–"}</td>` : ""}<td>${jump(m.u)}</td><td>${jump(m.o)}</td><td>${m.bal.length ? this._n(m.bal.reduce((s, x) => s + x, 0) / m.bal.length, 1) : "–"}</td><td${m.err ? ' class="bad"' : ""}>${m.err || "–"}</td><td>${m.fw.size || "–"}</td><td>${m.on.size || "–"}</td></tr>`).join("");
    const head = ["bms.m.month", "bms.m.cal", ...(hasR ? ["bms.m.rough"] : []), "bms.m.ju", "bms.m.jo", "bms.m.bal", "bms.m.err", "bms.m.fw", "bms.m.on"].map((k) => `<th>${this._e(k)}</th>`).join("");
    return `<div class="bfil">${seg}</div><div class="hx"><table class="itab htab bmt"><tr>${head}</tr>${tr}</table></div><div class="bnote">${this._e("bms.m.note", { d: J.tage || 90 })}</div>`;
  },
});

/* ======================= Zwangsnachladungen (Wechselrichter lädt unter der Reserve aus dem Netz nach) ======================= */
// Aus Stundenwerten: Ladestand mehr als 1,2 Punkte unter der Reserve, Laden aus dem Netz, danach steht er an der Reserve.
// Gleiche Regel wie in der Akku-Bilanz-Karte. hours: Map t → {c, i, pv}, soc: Map t → {mn, mx}
function azForced(hours, soc, res, kwh100) {
  const out = [];
  for (const [t, x] of hours) {
    const r = soc.get(t), nx = soc.get(t + 3600e3);
    if (!r || !nx || x.c < 0.08 || r.mn > res - 1.2 || nx.mx > res + 0.8 || Math.max(r.mx, nx.mx) < res - 0.4) continue;
    if (!(x.c > x.pv + 0.02 || x.i >= 0.8 * x.c)) continue;
    const one = Math.max(0.5, res - r.mn) * kwh100 / 100, n = Math.max(1, Math.round(x.c / one)), p = out[out.length - 1];
    if (p && t - p.t === 3600e3 && p.n === 1 && n === 1 && p.kwh + x.c < 1.4 * one) { p.kwh += x.c; p.t = t; continue; }
    out.push({ t, n, kwh: x.c });
  }
  return out;
}
Object.assign(AkkuZellenCard.prototype, {
  // forced: false schaltet es aus; forced: { reserve: 5 } = Mindest-Ladestand des Wechselrichters (%)
  _znRes() { const f = this._config.forced; if (f === false) return null; const r = f && typeof f === "object" ? Number(f.reserve) : NaN; return Number.isFinite(r) ? r : 5; },
  _znDays() { return (this._zn && this._zn.days) || []; },
  async _znLoad() {
    const res = this._znRes();
    if (res == null || this._znBusy || (this._zn && Date.now() - this._zn.at < 3600e3) || !this._hass || !this._hass.callWS) return;
    this._znBusy = true;
    try {
      const prefs = await this._hass.callWS({ type: "energy/get_prefs" });
      const ids = { c: [], i: [], pv: [] };
      for (const s of prefs.energy_sources || []) {
        if (s.type === "battery" && s.stat_energy_to) ids.c.push(s.stat_energy_to);
        if (s.type === "solar" && s.stat_energy_from) ids.pv.push(s.stat_energy_from);
        if (s.type === "grid") { if (s.stat_energy_from) ids.i.push(s.stat_energy_from); (s.flow_from || []).forEach((f) => ids.i.push(f.stat_energy_from)); }
      }
      if (!ids.c.length || !ids.i.length) { this._zn = { days: [], at: Date.now() }; return; }
      // so weit wie das Tagesarchiv reicht, höchstens 400 Tage – in Abschnitten von 3 Monaten
      const all = (this._hIdx && this._hIdx.all) || [], first = all.length ? Date.parse(all[0].day + "T00:00:00") : NaN;
      const now = Date.now(), from = Math.max(now - 400 * 86400e3, isFinite(first) ? first - 86400e3 : now - 400 * 86400e3);
      const E = [...ids.c, ...ids.i, ...ids.pv], socId = this._config.entities.soc, sum = new Map(), soc = new Map();
      for (let a = from; a < now; ) {
        const d = new Date(a), z = Math.min(now + 3600e3, new Date(d.getFullYear(), d.getMonth() + 3, 1).getTime());
        const q = (statistic_ids, types, units) => this._hass.callWS({ type: "recorder/statistics_during_period", start_time: new Date(a).toISOString(), end_time: new Date(z).toISOString(), period: "hour", statistic_ids, types, ...(units ? { units } : {}) });
        const [re, rs] = await Promise.all([q(E, ["change"], { energy: "kWh" }), q([socId], ["min", "max"])]);
        for (const [k, list] of [["c", ids.c], ["i", ids.i], ["pv", ids.pv]]) for (const id of list) for (const r of re[id] || []) {
          const x = sum.get(r.start) || { c: 0, i: 0, pv: 0 }; x[k] += Math.max(0, r.change || 0); sum.set(r.start, x);
        }
        for (const r of rs[socId] || []) if (r.min != null && r.max != null) soc.set(r.start, { mn: r.min, mx: r.max });
        a = z;
      }
      const nu = this._s(this._lgEnt("nutzbare_kapazitaet")), soh = Number(this._v("soh")), nom = this._nomKwh();
      const k100 = (nu && Number(nu.attributes.kwh_je_100_soc)) || (nom ? (nom * (soh > 0 ? soh : 100)) / 100 : 10);
      const by = new Map();
      for (const z of azForced(new Map([...sum].sort((p, q) => p[0] - q[0])), soc, res, k100)) { const k = azDay(z.t); by.set(k, (by.get(k) || 0) + z.n); }
      this._zn = { days: [...by].map(([day, n]) => ({ day, n })), at: Date.now() };
    } catch (e) { this._zn = { days: [], at: Date.now() }; }
    finally { this._znBusy = false; }
    if (this._hdlg && this._hdlg.open && this._zn.days.length) this._renderHist();
  },
  // Tagesgrafik: Nachladungen bis zur Reserve aus den 2-min-Werten (Laden mit kleiner Leistung, Start unter der Reserve,
  // Ende an der Reserve). Liefert [{a, b, wh}]
  _rpForced(samples, sg) {
    const res = this._znRes(), out = [];
    if (res == null) return out;
    for (let i = 0; i < samples.length; i++) {
      const x = samples[i];
      if (!(x.p != null && sg * x.p < -100 && x.soc != null && x.soc <= res - 1.2)) continue;
      let j = i, wh = 0;
      const ps = [];
      while (j < samples.length && samples[j].p != null && sg * samples[j].p < -50 && (j === i || samples[j].t - samples[j - 1].t <= 600e3)) {
        ps.push(-sg * samples[j].p); if (j > i) wh += (-sg * samples[j].p * (samples[j].t - samples[j - 1].t)) / 3600e3; j++;
      }
      const end = samples[j - 1], top = Math.max(...samples.slice(i, j + 1).map((s) => (s.soc != null ? s.soc : -1)));
      const med = ps.sort((p, q) => p - q)[ps.length >> 1];
      if (Math.abs(top - res) <= 0.4 && end.t - x.t <= 90 * 60e3 && med >= 200 && med <= 800) out.push({ a: x.t, b: end.t, wh: Math.round(wh) });
      i = j - 1;
    }
    return out;
  },
});

const AZ_INFO_CSS = `
dialog.infod { width: min(980px, 96vw); }
.itab { border-collapse: collapse; width: 100%; font-size: 13px; font-variant-numeric: tabular-nums; }
.itab th, .itab td { text-align: left; padding: 4px 8px; border-bottom: 1px solid var(--divider-color, rgba(127,127,127,.15)); white-space: nowrap; }
.itab th { font-weight: 400; color: var(--secondary-text-color); }
.itab tr:first-child th { font-weight: 500; color: var(--primary-text-color); }
.isum td { color: var(--primary-text-color); }
.isum td small { color: var(--secondary-text-color); font-size: 11px; }
.inote { font-size: 12.5px; line-height: 1.4; margin: 8px 0 2px; padding: 6px 9px; border-radius: 6px; border-left: 3px solid var(--divider-color, rgba(127,127,127,.3)); }
.inote.warn { border-left-color: var(--az-warn); background: color-mix(in srgb, var(--az-warn) 10%, transparent); }
.iver { font-size: 11.5px; color: var(--secondary-text-color); margin-top: 8px; text-align: right; }
.itab tr.warn td { background: color-mix(in srgb, var(--az-warn) 14%, transparent); }
.itab tr.bad td { background: color-mix(in srgb, var(--az-bad) 16%, transparent); }
.imods { margin-top: 10px; }
.imod.off { display: none; }
.ih { font-size: 14px; font-weight: 500; margin-bottom: 4px; }
.itabs { display: inline-flex; margin-top: 14px; }
.ifoot { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin-top: 12px; }
.ifoot .bmore { margin: 0; }
.inolog { margin-top: 12px; padding: 8px 10px; border-radius: 8px; font-size: 12.5px; line-height: 1.4; background: color-mix(in srgb, var(--warning-color, #d68b00) 14%, transparent); border: 1px solid color-mix(in srgb, var(--warning-color, #d68b00) 45%, transparent); }
.inolog a { color: var(--primary-color, #03a9f4); white-space: nowrap; }
@media (max-width: 700px) {
  .itab th, .itab td { padding: 4px 5px; font-size: 12px; }
  .isum, .imod { display: block; overflow-x: auto; }
}
`;

const AZ_HIST_CSS = `
dialog.histd { width: min(980px, 96vw); }
dialog.azd svg[data-xh] { cursor: crosshair; touch-action: pan-y; -webkit-user-select: none; user-select: none; -webkit-touch-callout: none; } /* B-106: Halten am Handy markiert sonst die Achsenbeschriftung */
dialog.azd .xhl { stroke: var(--secondary-text-color, #777); stroke-width: 1; stroke-dasharray: 3 2; pointer-events: none; }
dialog.azd .xhb { position: fixed; display: none; z-index: 9; pointer-events: none; box-sizing: border-box; max-width: min(300px, calc(100vw - 8px)); padding: 6px 8px; font-size: 12px; line-height: 1.35; background: var(--card-background-color, #fff); color: var(--primary-text-color); border: 1px solid var(--divider-color, #bbb); border-radius: 6px; box-shadow: 0 2px 10px rgba(0,0,0,.3); }
.xhb b { display: block; margin-bottom: 3px; }
.xhb .r { display: flex; gap: 6px; align-items: baseline; padding: 0 3px; border-radius: 3px; }
.xhb .r i { align-self: center; width: 8px; height: 8px; border-radius: 50%; flex: none; }
.xhb .r span:last-child { margin-left: auto; padding-left: 10px; white-space: nowrap; font-variant-numeric: tabular-nums; }
.xhb .warn { background: rgba(242,169,0,.22); } .xhb .bad { background: rgba(229,57,53,.22); } .xhb .min { font-weight: 600; }
.xhb .mk { color: var(--secondary-text-color); margin-top: 3px; white-space: normal; }
.hintro { display: block; margin-bottom: 10px; line-height: 1.45; }
.hctl { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 8px; }
.hy { font-size: 12px; color: var(--secondary-text-color); margin: 4px 0 2px; }
.hleg { display: flex; flex-wrap: wrap; gap: 4px 14px; font-size: 12px; color: var(--secondary-text-color); margin: 4px 0 10px; }
.hleg span { display: inline-flex; align-items: center; gap: 5px; } .hleg i { width: 14px; height: 3px; border-radius: 2px; display: inline-block; }
.htab { width: auto; } .htab small { color: var(--secondary-text-color); font-size: 11px; }
.hdot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 6px; }
.hrep { margin-top: 18px; padding-top: 12px; border-top: 1px solid var(--divider-color, rgba(127,127,127,.25)); }
.hrep .bnote { display: block; }
.hviews { margin-bottom: 10px; }
.hmk { font-size: 11.5px; color: var(--secondary-text-color); margin: -4px 0 10px; line-height: 1.5; }
.hmk b { font-weight: 600; }
.hzn { display: inline-block; width: 8px; height: 8px; border-radius: 50%; background: #e53935; margin-right: 5px; vertical-align: 0; }
.bmt td { text-align: right; } .bmt td.bad { color: var(--az-bad); font-weight: 600; } .bmt tr:first-child th { white-space: normal; vertical-align: bottom; }
.hnote { display: block; margin: 6px 0 10px; }
.hsum { margin: 4px 0 12px; padding-left: 18px; font-size: 13px; line-height: 1.5; }
.hx { max-width: 100%; overflow-x: auto; }
`;
const AZ_RF_CSS = `
dialog.rfd { width: min(760px, 96vw); }
.rrule { font-size: 13px; line-height: 1.45; padding: 8px 11px; border-radius: 10px; background: color-mix(in srgb, var(--primary-color, #03a9f4) 10%, transparent); }
.rrule small { display: block; margin-top: 4px; font-size: 11px; color: var(--secondary-text-color); }
.rin { display: flex; flex-wrap: wrap; gap: 10px 22px; align-items: flex-start; margin: 14px 0 12px; }
.rin label { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: var(--secondary-text-color); }
.rin label > small { font-size: 11px; max-width: 24em; line-height: 1.35; }
.rnum { display: inline-flex; align-items: center; gap: 6px; font-size: 14px; color: var(--primary-text-color); }
.rnum input { width: 5.5em; box-sizing: border-box; font: inherit; font-size: 15px; padding: 5px 8px; border-radius: 8px; border: 1px solid var(--divider-color, rgba(127,127,127,.45)); background: var(--card-background-color, #fff); color: var(--primary-text-color); font-variant-numeric: tabular-nums; }
.rbig { font-size: 15px; font-weight: 500; padding: 10px 12px; border-radius: 10px; margin-bottom: 10px; }
.rbig.ok { background: color-mix(in srgb, var(--az-ok) 18%, transparent); }
.rbig.no { background: color-mix(in srgb, var(--az-warn) 20%, transparent); }
.rchk { display: grid; grid-template-columns: 1.3em minmax(8em, max-content) 1fr; gap: 6px 10px; font-size: 13px; align-items: baseline; margin-bottom: 14px; }
.ri { font-weight: 700; text-align: center; color: var(--secondary-text-color); }
.ri.ok { color: var(--az-ok); } .ri.warn { color: var(--az-warn); }
.rl { color: var(--secondary-text-color); }
.rv small { display: block; font-size: 11px; color: var(--secondary-text-color); margin-top: 2px; }
.rtab { width: auto; min-width: min(100%, 26em); }
.rtab tr.rnew th, .rtab tr.rnew td { font-weight: 500; border-top: 2px solid var(--divider-color, rgba(127,127,127,.3)); }
.rtab tr.rnew.warn td { background: color-mix(in srgb, var(--az-warn) 16%, transparent); }
.rwarn { margin-top: 6px; font-size: 12.5px; color: var(--az-warn); }
.rnote { display: block; margin-top: 6px; }
.rctl { margin: 0 0 16px; padding: 10px 12px; border-radius: 10px; border: 1px solid var(--divider-color, rgba(127,127,127,.3)); }
.rctl.on { border-color: color-mix(in srgb, var(--az-hi) 60%, transparent); background: color-mix(in srgb, var(--az-hi) 8%, transparent); }
.rctl .ih { margin-bottom: 6px; }
.rcs { font-size: 13px; line-height: 1.45; }
.rcp { font-size: 13px; margin-top: 6px; color: var(--secondary-text-color); }
.rcp.ok { color: var(--az-ok); } .rcp.warn { color: var(--az-warn); font-weight: 500; }
.rin2 { margin: 10px 0 0; align-items: flex-end; }
.rin2 input[type=datetime-local] { width: auto; }
.rcb { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 10px; }
.rcb .bmore, .rin2 .bmore { margin: 0; }
.rconf { margin-top: 10px; padding: 8px 10px; border-radius: 8px; background: color-mix(in srgb, var(--az-warn) 12%, transparent); font-size: 13px; line-height: 1.45; }
.rconf p { margin: 0; }
.rgo { font-weight: 500; }
.rsteps { margin-top: 16px; }
.rsteps ol { margin: 4px 0 0; padding-left: 1.3em; font-size: 13px; line-height: 1.5; }
.rsteps li + li { margin-top: 3px; }
.rfd .dtl { flex: 0 1 auto; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.rfd .dst { flex: 0 0 auto; }
@media (max-width: 700px) { .rchk { grid-template-columns: 1.3em 1fr; } .rchk .rv { grid-column: 2; margin-bottom: 4px; } .rfd .dst { display: none; } .rfd .dx { margin-left: auto; } }
`;
const AZ_BMS_CSS = `
.hd .bmsb { float: right; margin-left: 6px; }
.bplan { display: inline-flex; align-items: center; flex-wrap: wrap; gap: 6px; }
dialog.bmsd { width: min(860px, 96vw); }
.bmsd .dtl { min-width: 0; text-align: left; padding-left: 4px; }
.bmsg { padding: 24px 6px; color: var(--secondary-text-color); font-size: 14px; }
.bsum { display: flex; flex-direction: column; gap: 3px; font-size: 13px; color: var(--primary-text-color); padding: 2px 2px 10px; border-bottom: 1px solid var(--divider-color, rgba(127,127,127,.2)); }
.bfil { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 8px; margin: 10px 0 6px; }
.bseg { display: inline-flex; flex-wrap: wrap; gap: 2px; padding: 2px; border-radius: 10px; background: rgba(127,127,127,.1); }
.bseg button { font: inherit; font-size: 12.5px; padding: 5px 9px; border: 0; border-radius: 8px; background: none; color: var(--secondary-text-color); cursor: pointer; }
.bseg button small { font-size: 10.5px; opacity: .75; }
.bseg button[aria-pressed=true] { background: var(--card-background-color); color: var(--primary-text-color); box-shadow: 0 1px 2px rgba(0,0,0,.15); font-weight: 500; }
.bday { position: sticky; top: -12px; z-index: 1; background: var(--card-background-color); font-size: 12px; font-weight: 500; color: var(--secondary-text-color); padding: 8px 2px 3px; border-bottom: 1px solid var(--divider-color, rgba(127,127,127,.2)); }
.brow { display: grid; grid-template-columns: 5.4em minmax(150px, 230px) 1fr; gap: 2px 10px; align-items: baseline; padding: 5px 2px; font-size: 13px; border-bottom: 1px solid var(--divider-color, rgba(127,127,127,.1)); cursor: pointer; }
.brow:hover { background: rgba(127,127,127,.06); }
.brow .bt { color: var(--secondary-text-color); font-variant-numeric: tabular-nums; white-space: nowrap; }
.brow .be { color: var(--primary-text-color); }
.brow .be i { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 6px; background: var(--secondary-text-color); vertical-align: 1px; }
.brow .be small { color: var(--secondary-text-color); font-size: 11px; }
.brow .bd { color: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
.brow .braw { grid-column: 2 / -1; font: 11.5px ui-monospace, SFMono-Regular, Menlo, monospace; color: var(--secondary-text-color); word-break: break-all; }
.c-cal .be i { background: #8e24aa; } .c-chg .be i { background: var(--az-ok, #43a047); } .c-bal .be i { background: #1e88e5; }
.c-err .be i { background: var(--az-bad, #e53935); } .c-err .be { color: var(--az-bad, #e53935); font-weight: 500; }
.c-cal .be { font-weight: 500; }
.bmore { display: block; margin: 10px auto 0; font: inherit; font-size: 13px; padding: 7px 14px; border-radius: 8px; border: 1px solid var(--divider-color, rgba(127,127,127,.3)); background: none; color: var(--primary-text-color); cursor: pointer; }
.bnote { margin-top: 10px; font-size: 12px; color: var(--secondary-text-color); }
@media (max-width: 700px) {
  .bmsd .dtl { font-size: 17px; white-space: nowrap; }
  .brow { grid-template-columns: 5.4em 1fr; }
  .brow .bd { grid-column: 2; }
  .bfil { flex-direction: column; }
}
/* B-094: sechs Zeiträume (7 … 365 Tage, alle) passen auf dem Handy in eine Zeile */
@media (max-width: 440px) { .bseg button { padding: 5px 6.5px; } }
`;

// B-110: Fenster „Paket“ auch für die Akku-Steuerung – dieselbe Logik und dieselben Texte wie hier. Das Element zeichnet keine
// Karte (keine Abfragen, kein Takt), es hält nur das Fenster. Die Akku-Steuerung legt es unsichtbar neben ihre Karte:
//   el.setConfig({ prefix, language }); el.hass = hass; el.punkte() → Zahl für den orangen Punkt; el.oeffnen();
//   Ereignis "pk-punkt", sobald neue Daten da sind (Punkt neu zeichnen)
class AzPaketFenster extends AkkuZellenCard {
  setConfig(c) { const { self, ...r } = c || {}; this._pkSelf = self || "akku-steuerung"; super.setConfig({ ...r, type: "custom:akku-zellen-card" }); }
  set hass(h) {
    const neu = !this._hass;
    this._hass = h; this._lng = azLang(this._config, h);
    if (neu) this._draw();
    if (this._pdlg && this._pdlg.open) { clearTimeout(this._pT); this._pT = setTimeout(() => this._renderPk(), 800); }
  }
  get hass() { return this._hass; }
  _draw() {
    if (!this.shadowRoot) return;
    if (!this._pkCss) { this._pkCss = true; this.shadowRoot.innerHTML = `<style>${AZ_CSS}${AZ_DLG_CSS}${AZ_BMS_CSS}${AZ_INFO_CSS}${AZ_PK_CSS}</style>`; }
    if (!this._staleAsked && this._hass) { this._staleAsked = true; const p = azStaleCheck(); if (p) p.then(() => { this._pkNAt = 0; this._draw(); }); }
    this.dispatchEvent(new Event("pk-punkt"));
  }
  connectedCallback() { /* kein Takt, kein resize */ }
  disconnectedCallback() { /* nichts zu beenden */ }
  punkte() { try { return this._config && this._hass ? this._pkIssues() : 0; } catch (e) { return 0; } }
  text(k, v) { return this._t(k, v); }
  oeffnen() { this._draw(); this._openPk(); }
}
if (!customElements.get("byd-paket-fenster")) customElements.define("byd-paket-fenster", AzPaketFenster);

// B-110: laufende Fassung melden (Fenster „Paket“). Die zuerst geladene Fassung definiert die Karte und trägt sich als v ein;
// jede weitere Kopie (zweite Ressource, alte Datei) kommt nur in die Liste alle.
try { const K = (globalThis.HA_BYD_KARTEN = globalThis.HA_BYD_KARTEN || {}), e = (K["akku-zellen"] = K["akku-zellen"] || { alle: [] }); e.alle.push(AZ_VERSION); if (!customElements.get("akku-zellen-card")) e.v = AZ_VERSION; } catch (e) { /* ohne globalThis */ }
if (!customElements.get("akku-zellen-card")) {
  customElements.define("akku-zellen-card", AkkuZellenCard);
  window.customCards = window.customCards || [];
  const pl = azPickLang(); // Kartenauswahl in der Sprache von HA (gespeichert, sonst Browser) – hass gibt es hier noch nicht
  window.customCards.push({ type: "akku-zellen-card", name: azT(pl, "card.name"), description: azT(pl, "card.desc"), preview: false });
}
console.info(`%c AKKU-ZELLEN-CARD %c ${AZ_VERSION} `, "background:#00897b;color:#fff;font-weight:600", "background:#333;color:#fff");
