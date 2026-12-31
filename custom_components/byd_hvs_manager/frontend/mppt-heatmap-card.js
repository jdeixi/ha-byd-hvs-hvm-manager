/*
 * MPPT-Heatmap-Karte für Home Assistant
 * Eine Zeile pro Uhrzeit, eine Spalte pro Tag, Farbe = erzeugte Energie je Stunde und String.
 * Ansichten: Jahr, Monat, Woche (Woche mit Zahlen in den Feldern).
 * Zeigt Ausrichtung, Verschattung, Schnee und Ausfälle auf einen Blick. Wahlweise absolut (kWh)
 * oder je kWp, damit Strings unterschiedlicher Größe vergleichbar sind.
 * Daten: stündliche Langzeitstatistik der String-Energiezähler. Keine Abhängigkeiten, eine Datei.
 * Ab 0.3.0 umschaltbar: Produktion (je String) | Ersparnis | Kosten (ganzes Haus, € je Stunde mit dem Tarif
 * des jeweiligen Tages aus den Preis-Sensoren der Energie-Einstellungen, Attribut „tarife“). Ab 0.8.0 bei mehreren
 * Netz-Zählern oder einem Preis-Sensor ohne „tarife“ mit dem Bezugspreis je Stunde (Kosten ÷ kWh aus der Kosten-Statistik
 * je Zähler, wie die Akku-Bilanz; gemeinsamer Baustein cards/stundenpreis).
 * Ab 0.8.1 ziehen Summe im Zeitraum und Tagessumme der Ersparnis das Laden des Akkus aus dem Netz ab (zum Preis seiner
 * Stunde, ein Tag nie unter 0, wie die PV-Statistik); die Felder bleiben je Stunde ≥ 0 (Farbskala).
 * Ab 0.8.2 zählt am Tag der Zeitumstellung im Herbst die doppelte Stunde 02–03 Uhr ganz mit (Feld = beide Stunden).
 *
 * Strings (bis 10 und mehr, mehrere Wechselrichter):
 *   strings: auto            # Standard: alle Solarquellen aus dem Energie-Dashboard, in dieser Reihenfolge
 *                            # (Name „MPPT n“ durchgezählt über alle Wechselrichter, sonst Name des Sensors)
 *   string_names: [...]      # Namen in derselben Reihenfolge (nur auto)
 *   kwp: [8.61, 3.6]         # kWp je String in derselben Reihenfolge (oder { "MPPT 1": 8.61 }) – für „je kWp“
 *   strings: [{ name, statistic, kwp, group, note, planned }, ...]   # von Hand wie bisher; group = Wechselrichter
 * Wurde ein String erweitert, rechnet „je kWp“ mit der Größe des jeweiligen Tages (ab 0.7.0):
 *   strings: [{ ..., kwp: 8.61, kwp_until: { "2025-05-26": 7.2 } }]   # 7,2 kWp bis einschließlich 26.05.2025
 *   kwp_until: [{ "2025-05-26": 7.2 }, null]   # bei strings: auto in derselben Reihenfolge (oder { "MPPT 1": { … } })
 *   group: auto              # Gruppen je Wechselrichter (aus dem Gerät des Sensors); none = ohne Gruppen
 *   inverter_names: ["WR 1", "WR 2"]   # Namen der Gruppen in Reihenfolge
 * Einzelne Strings lassen sich oben per Chip aus- und einblenden (je Gerät gemerkt).
 *   language: auto           # Sprache der Karte: auto (= HA) oder de, en, it, fr, es, pt, cs, pl, sl, hr, sk, nl
 *                            # (Zahlen und Datum im Format von HA; Monats-/Wochentagsnamen in der Kartensprache)
 */
const MHC_VERSION = "0.8.10";
// kWp-Verlauf eines Strings: kwp_until { "JJJJ-MM-TT": kWp } = frühere Größe bis einschließlich diesem Tag
function mhcKwpHist(u) {
  if (!u || typeof u !== "object" || Array.isArray(u)) return null;
  const l = Object.entries(u).filter(([d, v]) => /^\d{4}-\d{2}-\d{2}$/.test(d) && Number(v) > 0).map(([d, v]) => [d, Number(v)]).sort((a, b) => (a[0] < b[0] ? -1 : 1));
  return l.length ? l : null;
}
function mhcKwpAt(s, k) {
  if (s._ku) for (const [d, v] of s._ku) if (k <= d) return v;
  return s.kwp;
}
// Deutsche Monats-/Wochentagsnamen (Österreich: Jänner/Jän); andere Sprachen über Intl.DateTimeFormat (_names)
const MHC_MONS_DE = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"];
const MHC_WD = ["So", "Mo", "Di", "Mi", "Do", "Fr", "Sa"];
const MHC_MON_DE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"];
// I18N-START (von tools/i18n_merge.py erzeugt – Texte nur in mppt-heatmap.i18n.json ändern)
const MHC_I18N = {
  "de":{"view.year":"Jahr","view.month":"Monat","view.week":"Woche","nav.prev":"Zurück","nav.next":"Weiter","scale.per_kwp":"je kWp","metric.prod":"Produktion","metric.save":"Ersparnis","metric.cost":"Kosten","readout.hint":"Antippen oder darüberfahren zeigt Tag, Uhrzeit und Ertrag.","readout.prod":"{name} · {date} · {from}–{to} Uhr: {value} · Tag {day} kWh","readout.bad":"Fehlwert in der Statistik","readout.money":"{date} · {from}–{to} Uhr: {value} · Tag {day}","readout.save":"{eur} gespart ({kwh} eigener Strom à {price})","readout.save_exp":"{eur} gespart ({kwh} eigener Strom à {price} + {kwh_exp} eingespeist à {price_exp})","readout.cost":"{eur} ({kwh} Netzbezug à {price})","readout.day_net":"{eur} (Netzladung −{ded})","no_data":"keine Daten","msg.loading":"Heatmap wird geladen …","msg.load_failed":"Daten konnten nicht geladen werden.","msg.no_solar":"Keine Solarquellen im Energie-Dashboard gefunden – strings: von Hand angeben.","msg.no_strings":"Keine Strings.","msg.no_prefs":"Das Energie-Dashboard von Home Assistant ist noch leer. Diese Karte liest daraus, was die PV-Anlage erzeugt.","msg.open_energy":"Energie-Einstellungen öffnen","err.strings":"strings: auto oder eine Liste mit mindestens einem String angeben","week.label":"KW {w} · {range}","week.range":"{d1}.–{d2}. {mon2}. {y}","week.range_2m":"{d1}. {mon1}.–{d2}. {mon2}. {y}","month.label":"{mon} {y}","axis.hour":"{h}:00","axis.day":"{wd} {d}.","grp.inverter":"WR {n}","grp.none":"ohne Zuordnung","grp.count":{"one":"{n} String","other":"{n} Strings"},"chip.show":"antippen: einblenden","chip.hide":"antippen: ausblenden","planned.none":"noch keine Daten","meta.peak":"stärkste Stunde {from}–{to} Uhr","meta.bad":"{n} Fehlwerte","scale.per_hour":"{v} {unit} je Stunde","scale.bad":"Fehlwert","cmp.title":"Ertrag je kWp im Zeitraum","money.save_title":"Ersparnis · ganzes Haus","money.cost_title":"Kosten Netzbezug · ganzes Haus","money.meta_save":"{eur} im Zeitraum · meiste Ersparnis {from}–{to} Uhr","money.meta_cost":"{eur} im Zeitraum · teuerste Stunde {from}–{to} Uhr","money.note_save":"Ersparnis je Stunde = selbst genutzter Strom (auch aus dem Akku) × Bezugspreis + Einspeisung × Einspeisetarif, jeweils mit dem Tarif dieses Tages.","money.note_cost":"Kosten je Stunde = Netzbezug × Bezugspreis dieses Tages (ohne Grundgebühr).","money.note_save_hourly":"Ersparnis je Stunde = selbst genutzter Strom (auch aus dem Akku) × Bezugspreis dieser Stunde + Einspeisung × Einspeisetarif dieses Tages.","money.note_save_hours":"Ersparnis je Stunde = selbst genutzter Strom (auch aus dem Akku) × Bezugspreis + Einspeisung × Einspeisepreis, jeweils mit dem Preis dieser Stunde.","money.note_cost_hourly":"Kosten je Stunde = Netzbezug × Bezugspreis dieser Stunde (ohne Grundgebühr).","money.note_src_cost":"Bezugspreis je Stunde aus den Kosten, die Home Assistant je Netz-Zähler aufzeichnet: Kosten ÷ kWh, also der damals gültige Preis.","money.note_src_mean":"Wo Kosten fehlen, gilt der Stundenmittelwert des Preis-Sensors.","money.note_src_now":"Wo Kosten fehlen, gilt der Preis, der heute beim jeweiligen Netz-Zähler eingetragen ist.","money.note_src_exp":"Einspeisepreis je Stunde aus der Vergütung, die Home Assistant aufzeichnet: Vergütung ÷ kWh, also der damals gültige Preis. Wo sie fehlt, gilt der Stundenmittelwert des Preis-Sensors, sonst der Preis von heute.","money.note_net":"Summe im Zeitraum und Tag: abzüglich der Netzladung des Akkus (zum Preis ihrer Stunde), wie in der Statistik; ein Tag zählt nie unter 0. Die Felder zeigen jede Stunde für sich.","card.name":"MPPT-Heatmap","card.desc":"Stündlicher Ertrag je String als Heatmap"},
  "en":{"view.year":"Year","view.month":"Month","view.week":"Week","nav.prev":"Previous","nav.next":"Next","scale.per_kwp":"per kWp","metric.prod":"Production","metric.save":"Savings","metric.cost":"Cost","readout.hint":"Tap or hover to see the day, time and yield.","readout.prod":"{name} · {date} · {from}:00–{to}:00: {value} · day total {day} kWh","readout.bad":"invalid value in the statistics","readout.money":"{date} · {from}:00–{to}:00: {value} · day total {day}","readout.save":"{eur} saved ({kwh} self-consumed at {price})","readout.save_exp":"{eur} saved ({kwh} self-consumed at {price} + {kwh_exp} exported at {price_exp})","readout.cost":"{eur} ({kwh} grid import at {price})","readout.day_net":"{eur} (grid charging −{ded})","no_data":"no data","msg.loading":"Loading heatmap…","msg.load_failed":"Data could not be loaded.","msg.no_solar":"No solar sources found in the Energy dashboard – set strings: manually.","msg.no_strings":"No strings.","msg.no_prefs":"The Energy dashboard of Home Assistant is still empty. This card reads from it what the PV system produces.","msg.open_energy":"Open energy settings","err.strings":"strings: specify auto or a list with at least one string","week.label":"Week {w} · {range}","week.range":"{mon2} {d1}–{d2}, {y}","week.range_2m":"{mon1} {d1} – {mon2} {d2}, {y}","month.label":"{mon} {y}","axis.hour":"{h}:00","axis.day":"{wd} {d}","grp.inverter":"Inverter {n}","grp.none":"Unassigned","grp.count":{"one":"{n} string","other":"{n} strings"},"chip.show":"tap: show","chip.hide":"tap: hide","planned.none":"no data yet","meta.peak":"peak hour {from}:00–{to}:00","meta.bad":{"one":"{n} invalid value","other":"{n} invalid values"},"scale.per_hour":"{v} {unit} per hour","scale.bad":"invalid value","cmp.title":"Yield per kWp in this period","money.save_title":"Savings · whole house","money.cost_title":"Grid import cost · whole house","money.meta_save":"{eur} in this period · biggest savings {from}:00–{to}:00","money.meta_cost":"{eur} in this period · most expensive hour {from}:00–{to}:00","money.note_save":"Savings per hour = self-consumed power (including from the battery) × import price + export × feed-in tariff, each at that day's tariff.","money.note_cost":"Cost per hour = grid import × that day's import price (excluding standing charges).","money.note_save_hourly":"Savings per hour = self-consumed power (including from the battery) × import price of that hour + export × that day's feed-in tariff.","money.note_save_hours":"Savings per hour = self-consumed power (including from the battery) × import price + export × feed-in price, each at that hour's price.","money.note_cost_hourly":"Cost per hour = grid import × import price of that hour (excluding standing charges).","money.note_src_cost":"Import price of each hour from the costs Home Assistant records for each grid meter: cost ÷ kWh, i.e. the price valid at that time.","money.note_src_mean":"Where costs are missing, the hourly mean of the price sensor is used.","money.note_src_now":"Where costs are missing, the price currently set for that grid meter is used.","money.note_src_exp":"Feed-in price of each hour from the compensation Home Assistant records: compensation ÷ kWh, i.e. the price valid at that time. Where it is missing, the hourly mean of the price sensor is used, otherwise today's price.","money.note_net":"Period total and day: minus battery grid charging (at the price of its hour), as in the statistics; a day never counts below 0. The cells show each hour on its own.","card.name":"MPPT heatmap","card.desc":"Hourly yield per string as a heatmap"},
  "it":{"view.year":"Anno","view.month":"Mese","view.week":"Settimana","nav.prev":"Precedente","nav.next":"Successivo","scale.per_kwp":"per kWp","metric.prod":"Produzione","metric.save":"Risparmio","metric.cost":"Costi","readout.hint":"Tocca o passa il mouse sopra per vedere giorno, ora e resa.","readout.prod":"{name} · {date} · {from}:00–{to}:00: {value} · totale giorno {day} kWh","readout.bad":"valore errato nelle statistiche","readout.money":"{date} · {from}:00–{to}:00: {value} · totale giorno {day}","readout.save":"{eur} risparmiati ({kwh} autoconsumati a {price})","readout.save_exp":"{eur} risparmiati ({kwh} autoconsumati a {price} + {kwh_exp} immessi in rete a {price_exp})","readout.cost":"{eur} ({kwh} prelevati dalla rete a {price})","readout.day_net":"{eur} (carica da rete −{ded})","no_data":"nessun dato","msg.loading":"Caricamento heatmap…","msg.load_failed":"Impossibile caricare i dati.","msg.no_solar":"Nessuna fonte solare trovata nella dashboard Energia – indica strings: manualmente.","msg.no_strings":"Nessuna stringa.","msg.no_prefs":"La dashboard Energia di Home Assistant è ancora vuota. Questa scheda ne ricava la produzione dell'impianto fotovoltaico.","msg.open_energy":"Apri le impostazioni energia","err.strings":"strings: indica auto o un elenco con almeno una stringa","week.label":"Sett. {w} · {range}","week.range":"{d1}–{d2} {mon2} {y}","week.range_2m":"{d1} {mon1} – {d2} {mon2} {y}","month.label":"{mon} {y}","axis.hour":"{h}:00","axis.day":"{wd} {d}","grp.inverter":"Inverter {n}","grp.none":"Senza assegnazione","grp.count":{"one":"{n} stringa","other":"{n} stringhe"},"chip.show":"tocca: mostra","chip.hide":"tocca: nascondi","planned.none":"ancora nessun dato","meta.peak":"ora più produttiva {from}:00–{to}:00","meta.bad":{"one":"{n} valore errato","other":"{n} valori errati"},"scale.per_hour":"{v} {unit} all'ora","scale.bad":"valore errato","cmp.title":"Resa per kWp nel periodo","money.save_title":"Risparmio · tutta la casa","money.cost_title":"Costo prelievo dalla rete · tutta la casa","money.meta_save":"{eur} nel periodo · risparmio maggiore {from}:00–{to}:00","money.meta_cost":"{eur} nel periodo · ora più cara {from}:00–{to}:00","money.note_save":"Risparmio orario = energia autoconsumata (anche dalla batteria) × prezzo di acquisto + immissione in rete × tariffa di immissione, sempre con la tariffa di quel giorno.","money.note_cost":"Costo orario = prelievo dalla rete × prezzo di acquisto di quel giorno (senza quota fissa).","money.note_save_hourly":"Risparmio orario = energia autoconsumata (anche dalla batteria) × prezzo di acquisto di quell'ora + immissione in rete × tariffa di immissione di quel giorno.","money.note_save_hours":"Risparmio orario = energia autoconsumata (anche dalla batteria) × prezzo di acquisto + immissione in rete × prezzo di immissione, sempre con il prezzo di quell'ora.","money.note_cost_hourly":"Costo orario = prelievo dalla rete × prezzo di acquisto di quell'ora (senza quota fissa).","money.note_src_cost":"Prezzo di prelievo di ogni ora dai costi che Home Assistant registra per ogni contatore di rete: costo ÷ kWh, cioè il prezzo valido allora.","money.note_src_mean":"Dove mancano i costi, vale la media oraria del sensore di prezzo.","money.note_src_now":"Dove mancano i costi, vale il prezzo impostato oggi per quel contatore di rete.","money.note_src_exp":"Prezzo di immissione di ogni ora dal compenso che Home Assistant registra: compenso ÷ kWh, cioè il prezzo valido allora. Dove manca, vale la media oraria del sensore di prezzo, altrimenti il prezzo di oggi.","money.note_net":"Totale del periodo e del giorno: meno la carica della batteria da rete (al prezzo della sua ora), come nella statistica; un giorno non conta mai sotto 0. Le celle mostrano ogni ora per sé.","card.name":"Mappa di calore MPPT","card.desc":"Resa oraria per stringa come mappa di calore"},
  "fr":{"view.year":"Année","view.month":"Mois","view.week":"Semaine","nav.prev":"Précédent","nav.next":"Suivant","scale.per_kwp":"par kWp","metric.prod":"Production","metric.save":"Économies","metric.cost":"Coûts","readout.hint":"Touchez ou survolez pour afficher le jour, l'heure et la production.","readout.prod":"{name} · {date} · {from}:00–{to}:00 : {value} · total du jour {day} kWh","readout.bad":"valeur erronée dans les statistiques","readout.money":"{date} · {from}:00–{to}:00 : {value} · total du jour {day}","readout.save":"{eur} économisés ({kwh} autoconsommés à {price})","readout.save_exp":"{eur} économisés ({kwh} autoconsommés à {price} + {kwh_exp} injectés à {price_exp})","readout.cost":"{eur} ({kwh} soutirés du réseau à {price})","readout.day_net":"{eur} (charge réseau −{ded})","no_data":"aucune donnée","msg.loading":"Chargement de la carte de chaleur…","msg.load_failed":"Impossible de charger les données.","msg.no_solar":"Aucune source solaire trouvée dans le tableau de bord Énergie – indiquez strings: manuellement.","msg.no_strings":"Aucun string.","msg.no_prefs":"Le tableau de bord Énergie de Home Assistant est encore vide. Cette carte y lit la production de l'installation photovoltaïque.","msg.open_energy":"Ouvrir les réglages énergie","err.strings":"strings: indiquez auto ou une liste d'au moins un string","week.label":"Sem. {w} · {range}","week.range":"{d1}–{d2} {mon2} {y}","week.range_2m":"{d1} {mon1} – {d2} {mon2} {y}","month.label":"{mon} {y}","axis.hour":"{h}:00","axis.day":"{wd} {d}","grp.inverter":"Onduleur {n}","grp.none":"Non attribué","grp.count":{"one":"{n} string","other":"{n} strings"},"chip.show":"touchez : afficher","chip.hide":"touchez : masquer","planned.none":"pas encore de données","meta.peak":"heure la plus productive {from}:00–{to}:00","meta.bad":{"one":"{n} valeur erronée","other":"{n} valeurs erronées"},"scale.per_hour":"{v} {unit} par heure","scale.bad":"valeur erronée","cmp.title":"Production par kWp sur la période","money.save_title":"Économies · toute la maison","money.cost_title":"Coût du soutirage réseau · toute la maison","money.meta_save":"{eur} sur la période · plus forte économie {from}:00–{to}:00","money.meta_cost":"{eur} sur la période · heure la plus chère {from}:00–{to}:00","money.note_save":"Économie par heure = électricité autoconsommée (y compris depuis la batterie) × prix d'achat + injection × tarif de rachat, chaque fois au tarif du jour concerné.","money.note_cost":"Coût par heure = soutirage réseau × prix d'achat du jour concerné (hors abonnement).","money.note_save_hourly":"Économie par heure = électricité autoconsommée (y compris depuis la batterie) × prix d'achat de cette heure + injection × tarif de rachat du jour concerné.","money.note_save_hours":"Économie par heure = électricité autoconsommée (y compris depuis la batterie) × prix d'achat + injection × prix d'injection, chaque fois au prix de l'heure concernée.","money.note_cost_hourly":"Coût par heure = soutirage réseau × prix d'achat de cette heure (hors abonnement).","money.note_src_cost":"Prix de soutirage de chaque heure d'après les coûts que Home Assistant enregistre pour chaque compteur réseau : coût ÷ kWh, donc le prix en vigueur à ce moment-là.","money.note_src_mean":"Là où les coûts manquent, la moyenne horaire du capteur de prix est utilisée.","money.note_src_now":"Là où les coûts manquent, le prix actuellement saisi pour ce compteur réseau est utilisé.","money.note_src_exp":"Prix d'injection de chaque heure d'après la compensation enregistrée par Home Assistant : compensation ÷ kWh, donc le prix valable à ce moment-là. Là où elle manque, la moyenne horaire du capteur de prix est utilisée, sinon le prix d'aujourd'hui.","money.note_net":"Total de la période et du jour : moins la charge de la batterie depuis le réseau (au prix de son heure), comme dans la statistique ; un jour ne compte jamais sous 0. Les cases montrent chaque heure séparément.","card.name":"Carte de chaleur MPPT","card.desc":"Rendement horaire par chaîne sous forme de carte de chaleur"},
  "es":{"view.year":"Año","view.month":"Mes","view.week":"Semana","nav.prev":"Anterior","nav.next":"Siguiente","scale.per_kwp":"por kWp","metric.prod":"Producción","metric.save":"Ahorro","metric.cost":"Costes","readout.hint":"Toca o pasa el ratón por encima para ver el día, la hora y la producción.","readout.prod":"{name} · {date} · {from}:00–{to}:00: {value} · total del día {day} kWh","readout.bad":"valor erróneo en las estadísticas","readout.money":"{date} · {from}:00–{to}:00: {value} · total del día {day}","readout.save":"{eur} ahorrados ({kwh} autoconsumidos a {price})","readout.save_exp":"{eur} ahorrados ({kwh} autoconsumidos a {price} + {kwh_exp} vertidos a la red a {price_exp})","readout.cost":"{eur} ({kwh} consumidos de la red a {price})","readout.day_net":"{eur} (carga desde red −{ded})","no_data":"sin datos","msg.loading":"Cargando mapa de calor…","msg.load_failed":"No se han podido cargar los datos.","msg.no_solar":"No se han encontrado fuentes solares en el panel de Energía – indica strings: manualmente.","msg.no_strings":"No hay strings.","msg.no_prefs":"El panel de Energía de Home Assistant todavía está vacío. Esta tarjeta lee de él lo que produce la instalación fotovoltaica.","msg.open_energy":"Abrir los ajustes de energía","err.strings":"strings: indica auto o una lista con al menos un string","week.label":"Sem. {w} · {range}","week.range":"{d1}–{d2} {mon2} {y}","week.range_2m":"{d1} {mon1} – {d2} {mon2} {y}","month.label":"{mon} de {y}","axis.hour":"{h}:00","axis.day":"{wd} {d}","grp.inverter":"Inversor {n}","grp.none":"Sin asignar","grp.count":{"one":"{n} string","other":"{n} strings"},"chip.show":"toca: mostrar","chip.hide":"toca: ocultar","planned.none":"aún no hay datos","meta.peak":"hora más productiva {from}:00–{to}:00","meta.bad":{"one":"{n} valor erróneo","other":"{n} valores erróneos"},"scale.per_hour":"{v} {unit} por hora","scale.bad":"valor erróneo","cmp.title":"Producción por kWp en el periodo","money.save_title":"Ahorro · toda la casa","money.cost_title":"Coste del consumo de red · toda la casa","money.meta_save":"{eur} en el periodo · mayor ahorro {from}:00–{to}:00","money.meta_cost":"{eur} en el periodo · hora más cara {from}:00–{to}:00","money.note_save":"Ahorro por hora = electricidad autoconsumida (también de la batería) × precio de compra + vertido a la red × tarifa de compensación, siempre con la tarifa de ese día.","money.note_cost":"Coste por hora = consumo de red × precio de compra de ese día (sin término fijo).","money.note_save_hourly":"Ahorro por hora = electricidad autoconsumida (también de la batería) × precio de compra de esa hora + vertido a la red × tarifa de compensación de ese día.","money.note_save_hours":"Ahorro por hora = electricidad autoconsumida (también de la batería) × precio de compra + vertido a la red × precio de vertido, siempre con el precio de esa hora.","money.note_cost_hourly":"Coste por hora = consumo de red × precio de compra de esa hora (sin término fijo).","money.note_src_cost":"Precio de consumo de cada hora a partir de los costes que Home Assistant registra para cada contador de red: coste ÷ kWh, es decir, el precio vigente entonces.","money.note_src_mean":"Donde faltan costes, se usa la media horaria del sensor de precio.","money.note_src_now":"Donde faltan costes, se usa el precio configurado hoy para ese contador de red.","money.note_src_exp":"Precio de vertido de cada hora a partir de la compensación que registra Home Assistant: compensación ÷ kWh, es decir, el precio vigente en ese momento. Donde falta, se usa la media horaria del sensor de precio; si no, el precio de hoy.","money.note_net":"Total del periodo y del día: menos la carga de la batería desde la red (al precio de su hora), como en la estadística; un día nunca cuenta por debajo de 0. Las celdas muestran cada hora por separado.","card.name":"Mapa de calor MPPT","card.desc":"Rendimiento por hora de cada string como mapa de calor"},
  "pt":{"view.year":"Ano","view.month":"Mês","view.week":"Semana","nav.prev":"Anterior","nav.next":"Seguinte","scale.per_kwp":"por kWp","metric.prod":"Produção","metric.save":"Poupança","metric.cost":"Custos","readout.hint":"Toque ou passe o rato por cima para ver o dia, a hora e a produção.","readout.prod":"{name} · {date} · {from}:00–{to}:00: {value} · total do dia {day} kWh","readout.bad":"valor inválido nas estatísticas","readout.money":"{date} · {from}:00–{to}:00: {value} · total do dia {day}","readout.save":"{eur} poupados ({kwh} autoconsumidos a {price})","readout.save_exp":"{eur} poupados ({kwh} autoconsumidos a {price} + {kwh_exp} injetados na rede a {price_exp})","readout.cost":"{eur} ({kwh} consumidos da rede a {price})","readout.day_net":"{eur} (carga da rede −{ded})","no_data":"sem dados","msg.loading":"A carregar o mapa de calor…","msg.load_failed":"Não foi possível carregar os dados.","msg.no_solar":"Nenhuma fonte solar encontrada no painel Energia – indique strings: manualmente.","msg.no_strings":"Sem strings.","msg.no_prefs":"O painel Energia do Home Assistant ainda está vazio. Este cartão lê dele a produção da instalação fotovoltaica.","msg.open_energy":"Abrir as definições de energia","err.strings":"strings: indique auto ou uma lista com pelo menos uma string","week.label":"Sem. {w} · {range}","week.range":"{d1}–{d2} {mon2} {y}","week.range_2m":"{d1} {mon1} – {d2} {mon2} {y}","month.label":"{mon} de {y}","axis.hour":"{h}:00","axis.day":"{wd} {d}","grp.inverter":"Inversor {n}","grp.none":"Sem atribuição","grp.count":{"one":"{n} string","other":"{n} strings"},"chip.show":"toque: mostrar","chip.hide":"toque: ocultar","planned.none":"ainda sem dados","meta.peak":"hora mais produtiva {from}:00–{to}:00","meta.bad":{"one":"{n} valor inválido","other":"{n} valores inválidos"},"scale.per_hour":"{v} {unit} por hora","scale.bad":"valor inválido","cmp.title":"Produção por kWp no período","money.save_title":"Poupança · casa inteira","money.cost_title":"Custo do consumo da rede · casa inteira","money.meta_save":"{eur} no período · maior poupança {from}:00–{to}:00","money.meta_cost":"{eur} no período · hora mais cara {from}:00–{to}:00","money.note_save":"Poupança por hora = eletricidade autoconsumida (também da bateria) × preço de compra + injeção na rede × tarifa de injeção, sempre com a tarifa desse dia.","money.note_cost":"Custo por hora = consumo da rede × preço de compra desse dia (sem termo fixo).","money.note_save_hourly":"Poupança por hora = eletricidade autoconsumida (também da bateria) × preço de compra dessa hora + injeção na rede × tarifa de injeção desse dia.","money.note_save_hours":"Poupança por hora = eletricidade autoconsumida (também da bateria) × preço de compra + injeção na rede × preço de injeção, sempre com o preço dessa hora.","money.note_cost_hourly":"Custo por hora = consumo da rede × preço de compra dessa hora (sem termo fixo).","money.note_src_cost":"Preço de consumo de cada hora a partir dos custos que o Home Assistant regista para cada contador de rede: custo ÷ kWh, ou seja, o preço em vigor na altura.","money.note_src_mean":"Onde faltam custos, usa-se a média horária do sensor de preço.","money.note_src_now":"Onde faltam custos, usa-se o preço definido hoje para esse contador de rede.","money.note_src_exp":"Preço de injeção de cada hora a partir da compensação que o Home Assistant regista: compensação ÷ kWh, ou seja, o preço válido nessa altura. Onde falta, usa-se a média horária do sensor de preço; caso contrário, o preço de hoje.","money.note_net":"Total do período e do dia: menos a carga da bateria a partir da rede (ao preço da sua hora), como na estatística; um dia nunca conta abaixo de 0. As células mostram cada hora por si.","card.name":"Mapa de calor MPPT","card.desc":"Rendimento horário por string como mapa de calor"},
  "cs":{"view.year":"Rok","view.month":"Měsíc","view.week":"Týden","nav.prev":"Předchozí","nav.next":"Další","scale.per_kwp":"na kWp","metric.prod":"Výroba","metric.save":"Úspora","metric.cost":"Náklady","readout.hint":"Klepnutím nebo najetím myší zobrazíte den, čas a výnos.","readout.prod":"{name} · {date} · {from}:00–{to}:00: {value} · den celkem {day} kWh","readout.bad":"chybná hodnota ve statistice","readout.money":"{date} · {from}:00–{to}:00: {value} · den celkem {day}","readout.save":"ušetřeno {eur} (vlastní spotřeba {kwh} za {price})","readout.save_exp":"ušetřeno {eur} (vlastní spotřeba {kwh} za {price} + dodávka do sítě {kwh_exp} za {price_exp})","readout.cost":"{eur} (odběr ze sítě {kwh} za {price})","readout.day_net":"{eur} (nabíjení ze sítě −{ded})","no_data":"žádná data","msg.loading":"Načítání heatmapy…","msg.load_failed":"Data se nepodařilo načíst.","msg.no_solar":"V energetickém panelu nebyly nalezeny žádné solární zdroje – zadejte strings: ručně.","msg.no_strings":"Žádné stringy.","msg.no_prefs":"Energetický panel Home Assistantu je zatím prázdný. Tato karta z něj čte výrobu fotovoltaiky.","msg.open_energy":"Otevřít nastavení energie","err.strings":"strings: zadejte auto nebo seznam s alespoň jedním stringem","week.label":"{w}. týden · {range}","week.range":"{d1}.–{d2}. {mon2} {y}","week.range_2m":"{d1}. {mon1} – {d2}. {mon2} {y}","month.label":"{mon} {y}","axis.hour":"{h}:00","axis.day":"{wd} {d}.","grp.inverter":"Střídač {n}","grp.none":"Bez přiřazení","grp.count":{"one":"{n} string","few":"{n} stringy","many":"{n} stringu","other":"{n} stringů"},"chip.show":"klepněte: zobrazit","chip.hide":"klepněte: skrýt","planned.none":"zatím žádná data","meta.peak":"nejsilnější hodina {from}:00–{to}:00","meta.bad":{"one":"{n} chybná hodnota","few":"{n} chybné hodnoty","many":"{n} chybné hodnoty","other":"{n} chybných hodnot"},"scale.per_hour":"{v} {unit} za hodinu","scale.bad":"chybná hodnota","cmp.title":"Výnos na kWp za období","money.save_title":"Úspora · celý dům","money.cost_title":"Náklady na odběr ze sítě · celý dům","money.meta_save":"{eur} za období · největší úspora {from}:00–{to}:00","money.meta_cost":"{eur} za období · nejdražší hodina {from}:00–{to}:00","money.note_save":"Úspora za hodinu = vlastní spotřeba elektřiny (i z baterie) × nákupní cena + dodávka do sítě × výkupní cena, vždy s tarifem daného dne.","money.note_cost":"Náklady za hodinu = odběr ze sítě × nákupní cena daného dne (bez stálé platby).","money.note_save_hourly":"Úspora za hodinu = vlastní spotřeba elektřiny (i z baterie) × nákupní cena dané hodiny + dodávka do sítě × výkupní cena daného dne.","money.note_save_hours":"Úspora za hodinu = vlastní spotřeba elektřiny (i z baterie) × nákupní cena + dodávka do sítě × výkupní cena, vždy s cenou dané hodiny.","money.note_cost_hourly":"Náklady za hodinu = odběr ze sítě × nákupní cena dané hodiny (bez stálé platby).","money.note_src_cost":"Cena odběru v každé hodině z nákladů, které Home Assistant zaznamenává pro každý síťový měřič: náklady ÷ kWh, tedy tehdy platná cena.","money.note_src_mean":"Kde náklady chybí, platí hodinový průměr cenového senzoru.","money.note_src_now":"Kde náklady chybí, platí cena, která je dnes zadaná u daného síťového měřiče.","money.note_src_exp":"Výkupní cena v každé hodině z odměny, kterou Home Assistant zaznamenává: odměna ÷ kWh, tedy cena platná v té době. Kde chybí, platí hodinový průměr cenového senzoru, jinak dnešní cena.","money.note_net":"Součet za období a den: minus nabíjení baterie ze sítě (za cenu dané hodiny), jako ve statistice; den se nikdy nepočítá pod 0. Políčka ukazují každou hodinu zvlášť.","card.name":"Teplotní mapa MPPT","card.desc":"Hodinový výnos každého stringu jako teplotní mapa"},
  "pl":{"view.year":"Rok","view.month":"Miesiąc","view.week":"Tydzień","nav.prev":"Poprzedni","nav.next":"Następny","scale.per_kwp":"na kWp","metric.prod":"Produkcja","metric.save":"Oszczędność","metric.cost":"Koszty","readout.hint":"Dotknij lub najedź kursorem, aby zobaczyć dzień, godzinę i uzysk.","readout.prod":"{name} · {date} · {from}:00–{to}:00: {value} · cały dzień {day} kWh","readout.bad":"błędna wartość w statystykach","readout.money":"{date} · {from}:00–{to}:00: {value} · cały dzień {day}","readout.save":"zaoszczędzono {eur} (autokonsumpcja {kwh} po {price})","readout.save_exp":"zaoszczędzono {eur} (autokonsumpcja {kwh} po {price} + oddanie do sieci {kwh_exp} po {price_exp})","readout.cost":"{eur} (pobór z sieci {kwh} po {price})","readout.day_net":"{eur} (ładowanie z sieci −{ded})","no_data":"brak danych","msg.loading":"Ładowanie mapy cieplnej…","msg.load_failed":"Nie udało się wczytać danych.","msg.no_solar":"Nie znaleziono źródeł solarnych w panelu Energia – podaj strings: ręcznie.","msg.no_strings":"Brak stringów.","msg.no_prefs":"Panel Energia w Home Assistant jest jeszcze pusty. Ta karta odczytuje z niego produkcję instalacji fotowoltaicznej.","msg.open_energy":"Otwórz ustawienia energii","err.strings":"strings: podaj auto lub listę z co najmniej jednym stringiem","week.label":"Tydz. {w} · {range}","week.range":"{d1}–{d2} {mon2} {y}","week.range_2m":"{d1} {mon1} – {d2} {mon2} {y}","month.label":"{mon} {y}","axis.hour":"{h}:00","axis.day":"{wd} {d}","grp.inverter":"Falownik {n}","grp.none":"Bez przypisania","grp.count":{"one":"{n} string","few":"{n} stringi","many":"{n} stringów","other":"{n} stringu"},"chip.show":"dotknij: pokaż","chip.hide":"dotknij: ukryj","planned.none":"jeszcze brak danych","meta.peak":"najmocniejsza godzina {from}:00–{to}:00","meta.bad":{"one":"{n} błędna wartość","few":"{n} błędne wartości","many":"{n} błędnych wartości","other":"{n} błędnej wartości"},"scale.per_hour":"{v} {unit} na godzinę","scale.bad":"błędna wartość","cmp.title":"Uzysk na kWp w okresie","money.save_title":"Oszczędność · cały dom","money.cost_title":"Koszt poboru z sieci · cały dom","money.meta_save":"{eur} w okresie · największa oszczędność {from}:00–{to}:00","money.meta_cost":"{eur} w okresie · najdroższa godzina {from}:00–{to}:00","money.note_save":"Oszczędność na godzinę = energia zużyta na własne potrzeby (także z baterii) × cena zakupu + oddanie do sieci × stawka za oddaną energię, zawsze według taryfy z danego dnia.","money.note_cost":"Koszt na godzinę = pobór z sieci × cena zakupu z danego dnia (bez opłat stałych).","money.note_save_hourly":"Oszczędność na godzinę = energia zużyta na własne potrzeby (także z baterii) × cena zakupu w danej godzinie + oddanie do sieci × stawka za oddaną energię z danego dnia.","money.note_save_hours":"Oszczędność na godzinę = energia zużyta na własne potrzeby (także z baterii) × cena zakupu + oddanie do sieci × cena za oddaną energię, zawsze według ceny z danej godziny.","money.note_cost_hourly":"Koszt na godzinę = pobór z sieci × cena zakupu w danej godzinie (bez opłat stałych).","money.note_src_cost":"Cena poboru w każdej godzinie z kosztów, które Home Assistant zapisuje dla każdego licznika sieci: koszt ÷ kWh, czyli cena obowiązująca wtedy.","money.note_src_mean":"Gdzie brakuje kosztów, obowiązuje średnia godzinowa czujnika ceny.","money.note_src_now":"Gdzie brakuje kosztów, obowiązuje cena wpisana dziś dla danego licznika sieci.","money.note_src_exp":"Cena za oddaną energię w każdej godzinie z wynagrodzenia zapisywanego przez Home Assistant: wynagrodzenie ÷ kWh, czyli cena obowiązująca w tamtym czasie. Gdzie go brakuje, obowiązuje średnia godzinowa czujnika ceny, a w przeciwnym razie cena dzisiejsza.","money.note_net":"Suma okresu i dnia: minus ładowanie baterii z sieci (po cenie danej godziny), jak w statystyce; dzień nigdy nie liczy się poniżej 0. Pola pokazują każdą godzinę osobno.","card.name":"Mapa ciepła MPPT","card.desc":"Godzinowy uzysk każdego stringu jako mapa ciepła"},
  "sl":{"view.year":"Leto","view.month":"Mesec","view.week":"Teden","nav.prev":"Prejšnji","nav.next":"Naslednji","scale.per_kwp":"na kWp","metric.prod":"Proizvodnja","metric.save":"Prihranek","metric.cost":"Stroški","readout.hint":"Tapnite ali pokažite z miško za prikaz dneva, ure in donosa.","readout.prod":"{name} · {date} · {from}:00–{to}:00: {value} · dan skupaj {day} kWh","readout.bad":"napačna vrednost v statistiki","readout.money":"{date} · {from}:00–{to}:00: {value} · dan skupaj {day}","readout.save":"prihranjeno {eur} (lastna poraba {kwh} po {price})","readout.save_exp":"prihranjeno {eur} (lastna poraba {kwh} po {price} + oddaja v omrežje {kwh_exp} po {price_exp})","readout.cost":"{eur} (odjem iz omrežja {kwh} po {price})","readout.day_net":"{eur} (polnjenje iz omrežja −{ded})","no_data":"ni podatkov","msg.loading":"Nalaganje toplotnega zemljevida…","msg.load_failed":"Podatkov ni bilo mogoče naložiti.","msg.no_solar":"Na nadzorni plošči Energija ni sončnih virov – navedite strings: ročno.","msg.no_strings":"Ni nizov.","msg.no_prefs":"Nadzorna plošča Energija v Home Assistantu je še prazna. Ta kartica iz nje bere proizvodnjo sončne elektrarne.","msg.open_energy":"Odpri nastavitve energije","err.strings":"strings: navedite auto ali seznam z vsaj enim nizom","week.label":"{w}. teden · {range}","week.range":"{d1}.–{d2}. {mon2} {y}","week.range_2m":"{d1}. {mon1} – {d2}. {mon2} {y}","month.label":"{mon} {y}","axis.hour":"{h}:00","axis.day":"{wd} {d}.","grp.inverter":"Razsmernik {n}","grp.none":"Brez dodelitve","grp.count":{"one":"{n} niz","two":"{n} niza","few":"{n} nizi","other":"{n} nizov"},"chip.show":"tapnite: prikaži","chip.hide":"tapnite: skrij","planned.none":"še ni podatkov","meta.peak":"najmočnejša ura {from}:00–{to}:00","meta.bad":{"one":"{n} napačna vrednost","two":"{n} napačni vrednosti","few":"{n} napačne vrednosti","other":"{n} napačnih vrednosti"},"scale.per_hour":"{v} {unit} na uro","scale.bad":"napačna vrednost","cmp.title":"Donos na kWp v obdobju","money.save_title":"Prihranek · vsa hiša","money.cost_title":"Stroški odjema iz omrežja · vsa hiša","money.meta_save":"{eur} v obdobju · največji prihranek {from}:00–{to}:00","money.meta_cost":"{eur} v obdobju · najdražja ura {from}:00–{to}:00","money.note_save":"Prihranek na uro = lastna poraba elektrike (tudi iz baterije) × nakupna cena + oddaja v omrežje × odkupna cena, vedno po tarifi tistega dne.","money.note_cost":"Stroški na uro = odjem iz omrežja × nakupna cena tistega dne (brez fiksnega dela).","money.note_save_hourly":"Prihranek na uro = lastna poraba elektrike (tudi iz baterije) × nakupna cena tiste ure + oddaja v omrežje × odkupna cena tistega dne.","money.note_save_hours":"Prihranek na uro = lastna poraba elektrike (tudi iz baterije) × nakupna cena + oddaja v omrežje × odkupna cena, vedno po ceni tiste ure.","money.note_cost_hourly":"Stroški na uro = odjem iz omrežja × nakupna cena tiste ure (brez fiksnega dela).","money.note_src_cost":"Cena odjema v vsaki uri iz stroškov, ki jih Home Assistant beleži za vsak omrežni števec: stroški ÷ kWh, torej takrat veljavna cena.","money.note_src_mean":"Kjer stroški manjkajo, velja urno povprečje senzorja cene.","money.note_src_now":"Kjer stroški manjkajo, velja cena, ki je danes vpisana pri tem omrežnem števcu.","money.note_src_exp":"Odkupna cena v vsaki uri iz nadomestila, ki ga beleži Home Assistant: nadomestilo ÷ kWh, torej cena, ki je veljala takrat. Kjer manjka, velja urno povprečje senzorja cene, sicer današnja cena.","money.note_net":"Vsota obdobja in dneva: brez polnjenja baterije iz omrežja (po ceni njegove ure), kot v statistiki; dan se nikoli ne šteje pod 0. Polja kažejo vsako uro posebej.","card.name":"Toplotni zemljevid MPPT","card.desc":"Urni izkoristek posameznega niza kot toplotni zemljevid"},
  "hr":{"view.year":"Godina","view.month":"Mjesec","view.week":"Tjedan","nav.prev":"Prethodno","nav.next":"Sljedeće","scale.per_kwp":"po kWp","metric.prod":"Proizvodnja","metric.save":"Ušteda","metric.cost":"Troškovi","readout.hint":"Dodirnite ili prijeđite mišem za prikaz dana, vremena i prinosa.","readout.prod":"{name} · {date} · {from}:00–{to}:00: {value} · dan ukupno {day} kWh","readout.bad":"neispravna vrijednost u statistici","readout.money":"{date} · {from}:00–{to}:00: {value} · dan ukupno {day}","readout.save":"ušteđeno {eur} (vlastita potrošnja {kwh} po {price})","readout.save_exp":"ušteđeno {eur} (vlastita potrošnja {kwh} po {price} + predaja u mrežu {kwh_exp} po {price_exp})","readout.cost":"{eur} (preuzimanje iz mreže {kwh} po {price})","readout.day_net":"{eur} (punjenje iz mreže −{ded})","no_data":"nema podataka","msg.loading":"Učitavanje toplinske karte…","msg.load_failed":"Podatke nije bilo moguće učitati.","msg.no_solar":"Na nadzornoj ploči Energija nisu pronađeni solarni izvori – navedite strings: ručno.","msg.no_strings":"Nema stringova.","msg.no_prefs":"Nadzorna ploča Energija u Home Assistantu još je prazna. Ova kartica iz nje čita proizvodnju fotonaponske elektrane.","msg.open_energy":"Otvori postavke energije","err.strings":"strings: navedite auto ili popis s barem jednim stringom","week.label":"{w}. tjedan · {range}","week.range":"{d1}.–{d2}. {mon2} {y}.","week.range_2m":"{d1}. {mon1} – {d2}. {mon2} {y}.","month.label":"{mon} {y}.","axis.hour":"{h}:00","axis.day":"{wd} {d}.","grp.inverter":"Izmjenjivač {n}","grp.none":"Bez dodjele","grp.count":{"one":"{n} string","few":"{n} stringa","other":"{n} stringova"},"chip.show":"dodirnite: prikaži","chip.hide":"dodirnite: sakrij","planned.none":"još nema podataka","meta.peak":"najjači sat {from}:00–{to}:00","meta.bad":{"one":"{n} neispravna vrijednost","few":"{n} neispravne vrijednosti","other":"{n} neispravnih vrijednosti"},"scale.per_hour":"{v} {unit} po satu","scale.bad":"neispravna vrijednost","cmp.title":"Prinos po kWp u razdoblju","money.save_title":"Ušteda · cijela kuća","money.cost_title":"Troškovi preuzimanja iz mreže · cijela kuća","money.meta_save":"{eur} u razdoblju · najveća ušteda {from}:00–{to}:00","money.meta_cost":"{eur} u razdoblju · najskuplji sat {from}:00–{to}:00","money.note_save":"Ušteda po satu = vlastita potrošnja struje (i iz baterije) × nabavna cijena + predaja u mrežu × otkupna cijena, uvijek po tarifi tog dana.","money.note_cost":"Troškovi po satu = preuzimanje iz mreže × nabavna cijena tog dana (bez fiksne naknade).","money.note_save_hourly":"Ušteda po satu = vlastita potrošnja struje (i iz baterije) × nabavna cijena tog sata + predaja u mrežu × otkupna cijena tog dana.","money.note_save_hours":"Ušteda po satu = vlastita potrošnja struje (i iz baterije) × nabavna cijena + predaja u mrežu × otkupna cijena, uvijek po cijeni tog sata.","money.note_cost_hourly":"Troškovi po satu = preuzimanje iz mreže × nabavna cijena tog sata (bez fiksne naknade).","money.note_src_cost":"Cijena preuzimanja u svakom satu iz troškova koje Home Assistant bilježi za svako mrežno brojilo: trošak ÷ kWh, dakle tada važeća cijena.","money.note_src_mean":"Gdje troškovi nedostaju, vrijedi satni prosjek senzora cijene.","money.note_src_now":"Gdje troškovi nedostaju, vrijedi cijena koja je danas upisana za to mrežno brojilo.","money.note_src_exp":"Otkupna cijena u svakom satu iz naknade koju bilježi Home Assistant: naknada ÷ kWh, dakle cijena koja je tada vrijedila. Gdje nedostaje, vrijedi satni prosjek senzora cijene, inače današnja cijena.","money.note_net":"Zbroj razdoblja i dana: umanjen za punjenje baterije iz mreže (po cijeni njegova sata), kao u statistici; dan se nikad ne računa ispod 0. Polja prikazuju svaki sat zasebno.","card.name":"Toplinska karta MPPT","card.desc":"Satni prinos po stringu kao toplinska karta"},
  "sk":{"view.year":"Rok","view.month":"Mesiac","view.week":"Týždeň","nav.prev":"Predchádzajúci","nav.next":"Ďalší","scale.per_kwp":"na kWp","metric.prod":"Výroba","metric.save":"Úspora","metric.cost":"Náklady","readout.hint":"Ťuknutím alebo prejdením myšou zobrazíte deň, čas a výnos.","readout.prod":"{name} · {date} · {from}:00–{to}:00: {value} · deň spolu {day} kWh","readout.bad":"chybná hodnota v štatistike","readout.money":"{date} · {from}:00–{to}:00: {value} · deň spolu {day}","readout.save":"ušetrené {eur} (vlastná spotreba {kwh} za {price})","readout.save_exp":"ušetrené {eur} (vlastná spotreba {kwh} za {price} + dodávka do siete {kwh_exp} za {price_exp})","readout.cost":"{eur} (odber zo siete {kwh} za {price})","readout.day_net":"{eur} (nabíjanie zo siete −{ded})","no_data":"žiadne údaje","msg.loading":"Načítava sa heatmapa…","msg.load_failed":"Údaje sa nepodarilo načítať.","msg.no_solar":"V energetickom paneli sa nenašli žiadne solárne zdroje – zadajte strings: ručne.","msg.no_strings":"Žiadne stringy.","msg.no_prefs":"Energetický panel Home Assistanta je zatiaľ prázdny. Táto karta z neho číta výrobu fotovoltiky.","msg.open_energy":"Otvoriť nastavenia energie","err.strings":"strings: zadajte auto alebo zoznam s aspoň jedným stringom","week.label":"{w}. týždeň · {range}","week.range":"{d1}.–{d2}. {mon2} {y}","week.range_2m":"{d1}. {mon1} – {d2}. {mon2} {y}","month.label":"{mon} {y}","axis.hour":"{h}:00","axis.day":"{wd} {d}.","grp.inverter":"Menič {n}","grp.none":"Bez priradenia","grp.count":{"one":"{n} string","few":"{n} stringy","many":"{n} stringu","other":"{n} stringov"},"chip.show":"ťuknite: zobraziť","chip.hide":"ťuknite: skryť","planned.none":"zatiaľ žiadne údaje","meta.peak":"najsilnejšia hodina {from}:00–{to}:00","meta.bad":{"one":"{n} chybná hodnota","few":"{n} chybné hodnoty","many":"{n} chybnej hodnoty","other":"{n} chybných hodnôt"},"scale.per_hour":"{v} {unit} za hodinu","scale.bad":"chybná hodnota","cmp.title":"Výnos na kWp za obdobie","money.save_title":"Úspora · celý dom","money.cost_title":"Náklady na odber zo siete · celý dom","money.meta_save":"{eur} za obdobie · najväčšia úspora {from}:00–{to}:00","money.meta_cost":"{eur} za obdobie · najdrahšia hodina {from}:00–{to}:00","money.note_save":"Úspora za hodinu = vlastná spotreba elektriny (aj z batérie) × nákupná cena + dodávka do siete × výkupná cena, vždy s tarifou daného dňa.","money.note_cost":"Náklady za hodinu = odber zo siete × nákupná cena daného dňa (bez paušálneho poplatku).","money.note_save_hourly":"Úspora za hodinu = vlastná spotreba elektriny (aj z batérie) × nákupná cena danej hodiny + dodávka do siete × výkupná cena daného dňa.","money.note_save_hours":"Úspora za hodinu = vlastná spotreba elektriny (aj z batérie) × nákupná cena + dodávka do siete × výkupná cena, vždy s cenou danej hodiny.","money.note_cost_hourly":"Náklady za hodinu = odber zo siete × nákupná cena danej hodiny (bez paušálneho poplatku).","money.note_src_cost":"Cena odberu v každej hodine z nákladov, ktoré Home Assistant zaznamenáva pre každý sieťový merač: náklady ÷ kWh, teda vtedy platná cena.","money.note_src_mean":"Kde náklady chýbajú, platí hodinový priemer cenového senzora.","money.note_src_now":"Kde náklady chýbajú, platí cena, ktorá je dnes zadaná pri danom sieťovom merači.","money.note_src_exp":"Výkupná cena v každej hodine z odmeny, ktorú Home Assistant zaznamenáva: odmena ÷ kWh, teda cena platná v tom čase. Kde chýba, platí hodinový priemer cenového senzora, inak dnešná cena.","money.note_net":"Súčet za obdobie a deň: mínus nabíjanie batérie zo siete (za cenu danej hodiny), ako v štatistike; deň sa nikdy nepočíta pod 0. Políčka ukazujú každú hodinu zvlášť.","card.name":"Teplotná mapa MPPT","card.desc":"Hodinový výnos každého stringu ako teplotná mapa"},
  "nl":{"view.year":"Jaar","view.month":"Maand","view.week":"Week","nav.prev":"Vorige","nav.next":"Volgende","scale.per_kwp":"per kWp","metric.prod":"Productie","metric.save":"Besparing","metric.cost":"Kosten","readout.hint":"Tik of beweeg de muis erover om dag, tijd en opbrengst te zien.","readout.prod":"{name} · {date} · {from}:00–{to}:00: {value} · dagtotaal {day} kWh","readout.bad":"foutieve waarde in de statistiek","readout.money":"{date} · {from}:00–{to}:00: {value} · dagtotaal {day}","readout.save":"{eur} bespaard ({kwh} eigen verbruik tegen {price})","readout.save_exp":"{eur} bespaard ({kwh} eigen verbruik tegen {price} + {kwh_exp} teruggeleverd tegen {price_exp})","readout.cost":"{eur} ({kwh} netafname tegen {price})","readout.day_net":"{eur} (laden uit net −{ded})","no_data":"geen gegevens","msg.loading":"Heatmap wordt geladen…","msg.load_failed":"Gegevens konden niet worden geladen.","msg.no_solar":"Geen zonnebronnen gevonden in het energiedashboard – geef strings: handmatig op.","msg.no_strings":"Geen strings.","msg.no_prefs":"Het energiedashboard van Home Assistant is nog leeg. Deze kaart leest daaruit wat de zonnepanelen opwekken.","msg.open_energy":"Energie-instellingen openen","err.strings":"strings: geef auto op of een lijst met minstens één string","week.label":"Week {w} · {range}","week.range":"{d1}–{d2} {mon2} {y}","week.range_2m":"{d1} {mon1} – {d2} {mon2} {y}","month.label":"{mon} {y}","axis.hour":"{h}:00","axis.day":"{wd} {d}","grp.inverter":"Omvormer {n}","grp.none":"Niet toegewezen","grp.count":{"one":"{n} string","other":"{n} strings"},"chip.show":"tik: tonen","chip.hide":"tik: verbergen","planned.none":"nog geen gegevens","meta.peak":"sterkste uur {from}:00–{to}:00","meta.bad":{"one":"{n} foutieve waarde","other":"{n} foutieve waarden"},"scale.per_hour":"{v} {unit} per uur","scale.bad":"foutieve waarde","cmp.title":"Opbrengst per kWp in de periode","money.save_title":"Besparing · hele huis","money.cost_title":"Kosten netafname · hele huis","money.meta_save":"{eur} in de periode · grootste besparing {from}:00–{to}:00","money.meta_cost":"{eur} in de periode · duurste uur {from}:00–{to}:00","money.note_save":"Besparing per uur = zelf verbruikte stroom (ook uit de batterij) × afnameprijs + teruglevering × terugleververgoeding, telkens met het tarief van die dag.","money.note_cost":"Kosten per uur = netafname × afnameprijs van die dag (zonder vaste kosten).","money.note_save_hourly":"Besparing per uur = zelf verbruikte stroom (ook uit de batterij) × afnameprijs van dat uur + teruglevering × terugleververgoeding van die dag.","money.note_save_hours":"Besparing per uur = zelf verbruikte stroom (ook uit de batterij) × afnameprijs + teruglevering × terugleverprijs, telkens met de prijs van dat uur.","money.note_cost_hourly":"Kosten per uur = netafname × afnameprijs van dat uur (zonder vaste kosten).","money.note_src_cost":"Afnameprijs van elk uur uit de kosten die Home Assistant per netmeter vastlegt: kosten ÷ kWh, dus de prijs die toen gold.","money.note_src_mean":"Waar kosten ontbreken, geldt het uurgemiddelde van de prijssensor.","money.note_src_now":"Waar kosten ontbreken, geldt de prijs die vandaag bij die netmeter is ingevuld.","money.note_src_exp":"Terugleverprijs van elk uur uit de vergoeding die Home Assistant bijhoudt: vergoeding ÷ kWh, dus de prijs die toen gold. Waar die ontbreekt, geldt het uurgemiddelde van de prijssensor, anders de prijs van vandaag.","money.note_net":"Totaal van de periode en de dag: min het laden van de batterij uit het net (tegen de prijs van dat uur), zoals in de statistiek; een dag telt nooit onder 0. De vakjes tonen elk uur apart.","card.name":"MPPT-heatmap","card.desc":"Opbrengst per uur per string als heatmap"}
};
// I18N-END
// Sprache: Konfiguration `language` (auto = HA), sonst hass.locale.language; Grundsprache; unbekannt → en (B-202, vorher de); qps = Prüfsprache
function mhcLang(config, hass) {
  const want = String((config && config.language && config.language !== "auto" ? config.language
    : hass && ((hass.locale && hass.locale.language) || hass.language)) || "de").toLowerCase();
  const base = want.split(/[-_]/)[0];
  return base === "qps" ? "qps" : MHC_I18N[base] ? base : "en";
}
function mhcT(lang, key, vars) {
  let v = (MHC_I18N[lang] && MHC_I18N[lang][key]) ?? MHC_I18N.de[key];
  if (v == null) return key;
  if (typeof v === "object") {               // Mehrzahl: { one, few, many, other } nach Intl.PluralRules
    let cat = "other";
    try { cat = new Intl.PluralRules(lang === "qps" ? "de" : lang).select(Number(vars && vars.n)); } catch (e) { /* egal */ }
    v = v[cat] ?? v.other;
  }
  const s = String(v).replace(/\{(\w+)\}/g, (m, k) => (vars && vars[k] != null ? vars[k] : m));
  return lang === "qps" ? `⟦${s}⟧` : s;
}

// >>> stundenpreis (Bezugspreis je Stunde, Quelle cards/stundenpreis/stundenpreis.js, eingesetzt von tools/stundenpreis_sync.py – nicht hier ändern)
const MHC_HP = (() => {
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

class MpptHeatmapCard extends HTMLElement {
  static getStubConfig() { return { strings: "auto" }; }

  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._years = new Map(); // Jahr -> {loadedAt, data: {statId: Map("YYYY-MM-DD" -> Float32Array(24)), "@dbl": doppelte Stunde}}
    this._scale = "kwh";
    this._metric = "prod"; // prod | save | cost
    this._view = null;
    this._armed = null;
  }

  setConfig(config) {
    const c = JSON.parse(JSON.stringify(config || {}));
    const auto = c.strings == null || c.strings === "auto";
    if (!auto && (!Array.isArray(c.strings) || !c.strings.length)) throw new Error(mhcT(mhcLang(c, this._hass), "err.strings"));
    c.strings = auto ? "auto" : c.strings;
    this._auto = null; this._prefs = null;
    try { this._off = new Set(JSON.parse(localStorage.getItem("mppt-heatmap-card:aus") || "[]")); } catch (e) { this._off = new Set(); }
    c.color = c.color || "#E8A21A";
    this._config = c;
    this._years.clear();
    if (c.scale === "kwp") this._scale = "kwp";
    if (["prod", "save", "cost"].includes(c.default_metric)) this._metric = c.default_metric;
    this._hid = null;
    // hass schon da (z. B. language geändert): Sprache gleich übernehmen, sonst erst in set hass
    if (this._hass) { this._lng = mhcLang(c, this._hass); this._names(this._lng, !!(this._hass.config && this._hass.config.country === "AT")); }
    this._build();
    this._ensure();
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    this._tz = (hass.config && hass.config.time_zone) || Intl.DateTimeFormat().resolvedOptions().timeZone;
    this._lang = (hass.locale && hass.locale.language) || hass.language || "de"; // Zahlen/Datum im Format von HA
    // Kartensprache erst mit hass bekannt: bei Wechsel (auch beim ersten Mal) neu beschriften
    const lng = mhcLang(this._config, hass), relabel = lng !== this._lng;
    this._lng = lng;
    // Monats-/Wochentagsnamen (Deutsch: Österreich Jänner/Jän); Währung aus den HA-Einstellungen
    this._names(lng, !!(hass.config && hass.config.country === "AT"));
    if (relabel && this._config) this._build();
    try { this._curSym = new Intl.NumberFormat(this._lang, { style: "currency", currency: (hass.config && hass.config.currency) || "EUR" }).formatToParts(0).find((x) => x.type === "currency").value; }
    catch (e) { this._curSym = "€"; }
    if (first) {
      const now = this._partsOf(Date.now());
      this._year = now.y; this._month = now.m;
    }
    this._ensure(!first && !relabel); // nach neuem Aufbau ist .maps leer → zeichnen
  }
  _t(key, vars) { return mhcT(this._lng || "de", key, vars); }
  // Monatsnamen (_mon lang, _mons kurz) und Wochentage (_wd, 0 = So) zur Kartensprache; zwischengespeichert
  _names(lng, at) {
    const key = `${lng}|${at ? "AT" : ""}`;
    if (this._namesKey === key) return;
    this._namesKey = key;
    let mon = null, mons = null, wd = null;
    if (lng !== "de" && lng !== "qps") {
      try {
        const f = (o) => new Intl.DateTimeFormat(lng, { ...o, timeZone: "UTC" });
        const ml = f({ month: "long" }), ms = f({ month: "short" }), ws = f({ weekday: "short" });
        mon = Array.from({ length: 12 }, (_, i) => ml.format(Date.UTC(2023, i, 15)));
        mons = Array.from({ length: 12 }, (_, i) => ms.format(Date.UTC(2023, i, 15)));
        wd = Array.from({ length: 7 }, (_, i) => ws.format(Date.UTC(2023, 0, 1 + i))); // 1. 1. 2023 = Sonntag
      } catch (e) { mon = mons = wd = null; }
    }
    this._mon = mon || (at ? ["Jänner", ...MHC_MON_DE.slice(1)] : MHC_MON_DE);
    this._mons = mons || (at ? ["Jän", ...MHC_MONS_DE.slice(1)] : MHC_MONS_DE);
    this._wd = wd || MHC_WD;
  }

  /* Jahre, die der gewählte Zeitraum braucht (eine Woche kann über den Jahreswechsel gehen) */
  _neededYears() {
    if (this._view !== "woche" || !this._week) return [this._year];
    const a = +this._week.slice(0, 4), b = +this._addDays(this._week, 6).slice(0, 4);
    const nowY = this._partsOf(Date.now()).y;
    return [...new Set([a, b])].filter((y) => y <= nowY);
  }

  /* fehlende Jahre laden; laufendes Jahr alle 30 Minuten erneuern */
  _ensure(quiet) {
    if (!this._hass || this._year == null) return;
    const nowY = this._partsOf(Date.now()).y;
    const need = this._neededYears();
    const money = this._metric !== "prod";
    const missing = need.find((y) => !this._years.has(y) || (money && !this._years.get(y).house));
    if (missing != null) return this._load(false, missing);
    const cur = this._years.get(nowY);
    if (need.includes(nowY) && cur && Date.now() - cur.loadedAt > 30 * 60 * 1000) return this._load(true, nowY);
    if (!quiet) this._draw();
  }

  _addDays(key, n) {
    const [y, m, d] = key.split("-").map(Number);
    return new Date(Date.UTC(y, m - 1, d + n)).toISOString().slice(0, 10);
  }
  _monday(key) {
    const [y, m, d] = key.split("-").map(Number);
    const wd = new Date(Date.UTC(y, m - 1, d)).getUTCDay(); // 0 = So
    return this._addDays(key, -((wd + 6) % 7));
  }
  _isoWeek(key) {
    const [y, m, d] = key.split("-").map(Number);
    const t = new Date(Date.UTC(y, m - 1, d));
    t.setUTCDate(t.getUTCDate() + 3 - ((t.getUTCDay() + 6) % 7));
    const w1 = new Date(Date.UTC(t.getUTCFullYear(), 0, 4));
    return 1 + Math.round(((t - w1) / 864e5 - 3 + ((w1.getUTCDay() + 6) % 7)) / 7);
  }
  _get(statId, key) {
    const yd = this._years.get(+key.slice(0, 4));
    return yd && yd.data[statId] ? yd.data[statId].get(key) : undefined;
  }

  getCardSize() { return 8; }
  getGridOptions() { return { columns: 12, min_columns: 6, rows: "auto" }; }

  connectedCallback() {
    if (!this._ro) {
      this._ro = new ResizeObserver(() => {
        const w = Math.round(this.clientWidth);
        if (!w || w === this._w) return;
        this._w = w;
        if (this._view == null) this._view = w < 520 ? "monat" : "jahr";
        this._draw();
      });
      this._ro.observe(this);
    }
  }
  disconnectedCallback() { if (this._ro) { this._ro.disconnect(); this._ro = null; } }

  /* ---------- Zeit in der HA-Zeitzone ---------- */
  _partsOf(ms) {
    if (!this._fmt) this._fmt = new Intl.DateTimeFormat("en-US", { timeZone: this._tz, hourCycle: "h23", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit" });
    const p = {};
    for (const x of this._fmt.formatToParts(new Date(ms))) p[x.type] = x.value;
    return { y: +p.year, m: +p.month, d: +p.day, h: +p.hour, key: `${p.year}-${p.month}-${p.day}` };
  }
  _n(v, d) { return (v || 0).toLocaleString(this._lang, { minimumFractionDigits: d, maximumFractionDigits: d }); }

  /* ---------- Daten ---------- */
  async _load(quiet, yearArg) {
    if (!this._hass) return;
    if (this._busy) { this._again = true; return; } // nach dem laufenden Laden erneut prüfen
    const year = yearArg != null ? yearArg : this._year;
    this._busy = true;
    if (!quiet) { this._msg(this._t("msg.loading")); }
    try {
      if (this._config.strings === "auto" && (!this._auto || this._noSrc())) await this._resolveAuto();
      const ids = this._strings().map((s) => s.statistic).filter(Boolean);
      // Ersparnis/Kosten: Stundenwerte des ganzen Hauses aus den Energie-Einstellungen dazuladen
      const money = this._metric !== "prod";
      const H = money ? await this._houseIds() : null;
      const kinds = H ? ["pv", "imp", "exp", "bin", "bout"] : [];
      for (const k of kinds) for (const id of H[k]) if (!ids.includes(id)) ids.push(id);
      // Bezugspreis je Stunde (mehrere Netz-Zähler, Preis-Sensor ohne Tariftabelle): Kosten-Statistik je Zähler mitladen
      const HPp = H && H.plan ? H.prep : null, HPe = H && H.planE ? H.prepE : null, mIds = [...new Set([...(HPp ? HPp.meanIds : []), ...(HPe ? HPe.meanIds : [])])];
      for (const q of [HPp, HPe]) if (q) for (const id of q.costIds) if (!ids.includes(id)) ids.push(id);
      const start = new Date(Date.UTC(year, 0, 1) - 14 * 3600e3).toISOString(); // etwas früher, Zeitzone deckt der Schlüssel ab
      const end = new Date(Date.UTC(year + 1, 0, 1) + 14 * 3600e3).toISOString();
      // ohne Zähler lehnt Home Assistant die Abfrage ab
      const res = !ids.length ? {} : await this._hass.callWS({ type: "recorder/statistics_during_period", start_time: start, end_time: end, period: "hour", statistic_ids: ids, types: ["change"], units: { energy: "kWh" } });
      const resM = mIds.length ? await this._hass.callWS({ type: "recorder/statistics_during_period", start_time: start, end_time: end, period: "hour", statistic_ids: mIds, types: ["mean"] }) : {};
      // Zeitumstellung im Herbst: Die Stunde 02–03 Uhr gibt es zweimal. Beide zählen in dasselbe Feld (bis 0.8.1 überschrieb
      // die zweite die erste). Für € bleiben beide echten Stunden einzeln erhalten, jede hat ihren eigenen Preis:
      // dbl: Tag → { h: Feld, t: [Beginn 1, Beginn 2], v: { Zähler: [kWh 1, kWh 2] }, k: je Art, p: Bezugspreis, pe: Einspeisepreis }
      const data = {}, dbl = new Map();
      for (const id of ids) {
        const m = new Map();
        let lk = "", lh = -1, ls = NaN, lv = NaN; // zuletzt geschriebenes Feld: Tag, Stunde, Beginn, Wert
        for (const r of res[id] || []) {
          const p = this._partsOf(r.start);
          if (p.y !== year) continue;
          let arr = m.get(p.key);
          if (!arr) { arr = new Float32Array(24).fill(NaN); m.set(p.key, arr); }
          const v = r.change == null ? NaN : (r.change < 0 && r.change > -0.001 ? 0 : r.change);
          if (p.key === lk && p.h === lh && r.start !== ls) {
            let d = dbl.get(p.key);
            if (!d) dbl.set(p.key, (d = { h: p.h, t: [Math.min(ls, r.start), Math.max(ls, r.start)], v: {} }));
            d.v[id] = ls < r.start ? [lv, v] : [v, lv];
            arr[p.h] = isFinite(lv) ? (isFinite(v) ? lv + v : lv) : v;
          } else arr[p.h] = v;
          lk = p.key; lh = p.h; ls = r.start; lv = v;
        }
        data[id] = m;
      }
      // je Art (Produktion, Bezug, …) zu einer Stundenreihe zusammenfassen
      for (const k of kinds) {
        const sum = new Map();
        for (const id of H[k]) for (const [key, arr] of data[id] || new Map()) {
          let t = sum.get(key);
          if (!t) { t = new Float32Array(24); sum.set(key, t); }
          for (let h = 0; h < 24; h++) t[h] = isFinite(t[h]) && isFinite(arr[h]) ? t[h] + Math.max(0, arr[h]) : NaN;
        }
        data["@" + k] = sum;
      }
      for (const [key, d] of dbl) {
        d.k = [0, 1].map((i) => Object.fromEntries(kinds.map((k) => [k, H[k].reduce((a, id) => a + (d.v[id] ? Math.max(0, d.v[id][i]) : data[id] && data[id].has(key) ? NaN : 0), 0)])));
      }
      data["@dbl"] = dbl;
      let hp = null;
      const kwh = (id) => { const m = new Map(); for (const r of res[id] || []) m.set(r.start, Math.max(0, r.change || 0)); return m; };
      const preise = (plan, list, meanUnit) => { // Preis je Stunde: {R, pm: Tag → 24 Felder}
        const T = [...new Set(list.flatMap((id) => (res[id] || []).map((r) => r.start)))].sort((a, b) => a - b);
        const R = MHC_HP.prices({ plan, hours: T, kwh, cost: (id) => res[id], mean: (id) => resM[id], meanUnit, tz: this._tz, tarife: (e) => this._tarife(e), state: (e) => this._hass.states[e] });
        const pm = new Map();
        for (const [t, p] of R.map) {
          const q = this._partsOf(t);
          if (q.y !== year) continue;
          let a = pm.get(q.key);
          if (!a) { a = new Float64Array(24).fill(NaN); pm.set(q.key, a); }
          a[q.h] = p;
        }
        return { R, pm };
      };
      if (HPp) {
        const { R, pm } = preise(H.plan, H.imp, HPp.meanUnit);
        data["@price"] = pm;
        for (const d of dbl.values()) d.p = d.t.map((t) => (R.map.has(t) ? R.map.get(t) : NaN));
        hp = { cost: R.costFrom != null, mean: R.mean, now: R.now > 0, imp: true };
      }
      if (HPe) {
        const { R, pm } = preise(H.planE, [...H.imp, ...H.exp], HPe.meanUnit);
        data["@priceE"] = pm;
        for (const d of dbl.values()) d.pe = d.t.map((t) => (R.map.has(t) ? R.map.get(t) : NaN));
        hp = { ...hp, exp: pm.size > 0 };
      }
      this._years.set(year, { loadedAt: Date.now(), data, err: null, house: !!H, hp });
    } catch (e) {
      console.warn("[mppt-heatmap-card]", e);
      // Fehler gilt nur für dieses Jahr; erst in 30 Minuten (laufendes Jahr) bzw. nach Neuladen erneut versuchen
      this._years.set(year, { loadedAt: Date.now(), data: {}, err: true }); // Text erst beim Zeichnen (Sprache)
    } finally {
      this._busy = false;
      this._again = false;
      // fehlt noch ein Jahr für den aktuellen Zeitraum (z. B. inzwischen weitergeblättert)? Dann nachladen.
      const missing = this._neededYears().find((y) => !this._years.has(y));
      if (missing != null) { this._load(false, missing); return; }
      this._draw();
    }
  }

  /* ---------- Strings: von Hand oder automatisch aus dem Energie-Dashboard, mit Gruppe je Wechselrichter ---------- */
  _strings() {
    const c = this._config;
    if (c.strings !== "auto") return c.strings.map((s, i) => ({ ...s, key: `${s.statistic || ""}#${i}`, group: s.group || s.inverter || null, _ku: s.kwp ? mhcKwpHist(s.kwp_until) : null }));
    return this._auto || [];
  }
  async _prefsGet() {
    if (this._prefs && !this._noSrc()) return this._prefs; // noch leer: beim nächsten Laden wieder fragen
    // Wer das Energie-Dashboard nie eingerichtet hat, bekommt von Home Assistant einen Fehler statt einer leeren Liste (B-258)
    this._prefs = await this._hass.callWS({ type: "energy/get_prefs" }).catch((e) => { if (e && e.code === "not_found") return {}; throw e; });
    return this._prefs;
  }
  _noSrc() { return !!this._prefs && !(this._prefs.energy_sources || []).length; }
  // Energie-Dashboard noch leer: sagen, was fehlt, und Administratoren hinführen. /config/energy gibt es in jeder Fassung,
  // der Menüweg dorthin hat sich geändert (B-258)
  _noPrefs() {
    const u = this._hass && this._hass.user;
    return `<div class="msg">${this._t("msg.no_prefs")}${!u || u.is_admin ? `<br><a class="elink" href="/config/energy">${this._t("msg.open_energy")}</a>` : ""}</div>`;
  }
  async _resolveAuto() {
    const c = this._config, h = this._hass, prefs = await this._prefsGet();
    const ids = (prefs.energy_sources || []).filter((s) => s.type === "solar" && s.stat_energy_from).map((s) => s.stat_energy_from);
    const ent = (id) => (h.entities && h.entities[id]) || null, dev = (id) => (h.devices && id && h.devices[id]) || null;
    const gkeys = [], glab = {};
    const kwpOf = (i, name) => (Array.isArray(c.kwp) ? Number(c.kwp[i]) || null : c.kwp && typeof c.kwp === "object" ? Number(c.kwp[name]) || null : null);
    this._auto = ids.map((id, i) => {
      // Wechselrichter = oberstes Gerät des Sensors (über via_device), Name: eigener Name > Modell > Gerätename
      let d = dev((ent(id) || {}).device_id);
      for (let k = 0; d && d.via_device_id && k < 3; k++) d = dev(d.via_device_id) || d;
      const gk = d ? d.id : "?";
      if (!gkeys.includes(gk)) { gkeys.push(gk); glab[gk] = d ? (d.name_by_user || d.model || d.name || "") : ""; }
      const st = h.states[id], fn = st && st.attributes && st.attributes.friendly_name;
      const name = (Array.isArray(c.string_names) && c.string_names[i]) || (/mppt/i.test(id) ? `MPPT ${i + 1}` : fn || id);
      const kwp = kwpOf(i, name), ku = c.kwp_until;
      const _ku = kwp ? mhcKwpHist(Array.isArray(ku) ? ku[i] : ku && typeof ku === "object" ? ku[name] : null) : null;
      return { name, statistic: id, kwp, _ku, key: id, group: gk, _glab: glab[gk] };
    });
    // Gruppen-Namen: inverter_names in Reihenfolge, sonst „WR n · Modell“ (Text erst in _groupName, wegen der Sprache)
    this._gnames = {};
    gkeys.forEach((gk, gi) => { this._gnames[gk] = { name: (Array.isArray(c.inverter_names) && c.inverter_names[gi]) || null, n: gi + 1, lab: glab[gk] }; });
  }
  _groupName(g) {
    const x = this._gnames && this._gnames[g];
    if (!x) return g;
    return x.name || this._t("grp.inverter", { n: x.n }) + (x.lab ? " · " + x.lab : "");
  }
  _toggleString(key) {
    if (this._off.has(key)) this._off.delete(key); else this._off.add(key);
    try { localStorage.setItem("mppt-heatmap-card:aus", JSON.stringify([...this._off])); } catch (e) { /* egal */ }
    this._draw();
  }

  /* Zähler des ganzen Hauses und Preis-Sensoren aus den Energie-Einstellungen */
  async _houseIds() {
    if (this._hid && !this._noSrc()) return this._hid;
    const prefs = await this._prefsGet();
    const H = { pv: [], imp: [], exp: [], bin: [], bout: [], pI: null, pE: null, fI: null, fE: null };
    for (const s of prefs.energy_sources || []) {
      if (s.type === "solar") H.pv.push(s.stat_energy_from);
      if (s.type === "battery") { H.bout.push(s.stat_energy_from); H.bin.push(s.stat_energy_to); }
      if (s.type === "grid") {
        if (s.stat_energy_from) H.imp.push(s.stat_energy_from);
        if (s.stat_energy_to) H.exp.push(s.stat_energy_to);
        (s.flow_from || []).forEach((f) => { H.imp.push(f.stat_energy_from); H.pI = H.pI || f.entity_energy_price || null; if (H.fI == null) H.fI = f.number_energy_price ?? null; });
        (s.flow_to || []).forEach((f) => { H.exp.push(f.stat_energy_to); H.pE = H.pE || f.entity_energy_price || null; if (H.fE == null) H.fE = f.number_energy_price ?? null; });
        H.pI = s.entity_energy_price || H.pI; H.pE = s.entity_energy_price_export || H.pE;
        if (s.number_energy_price != null) H.fI = s.number_energy_price;
        if (s.number_energy_price_export != null) H.fE = s.number_energy_price_export;
      }
    }
    const c = this._config;
    if (c.price_import_entity) H.pI = c.price_import_entity;
    if (c.price_export_entity) H.pE = c.price_export_entity;
    // Bezugspreis je Stunde: nur wenn ein Preis je Tag nicht reicht (mehrere Netz-Zähler, Preis-Sensor ohne Tariftabelle)
    H.plan = MHC_HP.plan(MHC_HP.grids(prefs), { fixed: false, entity: c.price_import_entity || null, tarife: (e) => this._tarife(e) });
    if (H.plan) H.prep = await MHC_HP.prepare((cmd) => this._hass.callWS(cmd), H.plan, (e) => this._tarife(e));
    // Einspeisepreis genauso (B-279): sonst gälte der Preis von jetzt für das ganze Jahr
    H.planE = MHC_HP.plan(MHC_HP.grids(prefs, true), { fixed: false, entity: c.price_export_entity || null, tarife: (e) => this._tarife(e) });
    if (H.planE) H.prepE = await MHC_HP.prepare((cmd) => this._hass.callWS(cmd), H.planE, (e) => this._tarife(e));
    this._hid = H;
    return H;
  }
  _tarife(ent) { const st = ent && this._hass && this._hass.states[ent]; return st && st.attributes && Array.isArray(st.attributes.tarife) ? st.attributes.tarife : null; }
  // Preis eines Tages (JJJJ-MM-TT) aus der Tariftabelle des Preis-Sensors, sonst Festpreis
  _price(kind, key) {
    const H = this._hid || {}, ent = kind === "imp" ? H.pI : H.pE;
    const st = ent && this._hass && this._hass.states[ent];
    const tab = st && st.attributes && Array.isArray(st.attributes.tarife) ? st.attributes.tarife : null;
    if (tab) { const r = tab.find((x) => x.von <= key && key <= x.bis); return r ? Number(r.preis) : null; }
    const jetzt = MHC_HP.jetzt(st); // je kWh, auch bei ct/kWh oder EUR/MWh
    if (jetzt != null) return jetzt;
    const fix = kind === "imp" ? H.fI : H.fE;
    return fix != null ? Number(fix) : null;
  }
  // € einer Stunde: Ersparnis = eigener Strom × Bezugspreis + Einspeisung × Einspeisetarif; Kosten = Bezug × Bezugspreis
  // (Preis dieser Stunde, wenn die Karte ihn je Stunde rechnet, sonst der Preis des Tages)
  _money(key, h) {
    const g = (k) => { const a = this._get("@" + k, key); return a ? a[h] : NaN; };
    const pv = g("pv"), imp = g("imp"), exp = g("exp"), bin = g("bin"), bout = g("bout");
    if (![pv, imp, exp, bin, bout].every(isFinite)) return null;
    const hp = this._get("@price", key), pI = hp && isFinite(hp[h]) ? hp[h] : this._price("imp", key);
    const he = this._get("@priceE", key), pE0 = this._price("exp", key) || 0, pE = he && isFinite(he[h]) ? he[h] : pE0;
    if (pI == null) return null;
    const one = (pv, imp, exp, bin, bout, pI, pE) => {
      const cons = Math.max(0, pv + imp + bout - exp - bin), self = Math.max(0, cons - imp), gc = Math.max(0, imp - cons); // gc: Netzbezug in den Akku
      return { self, imp, exp, gc, pI, pE, save: self * pI + exp * pE, cost: imp * pI };
    };
    // Zeitumstellung im Herbst: In diesem Feld stecken zwei echte Stunden. Jede für sich rechnen (eigener Preis, eigene
    // Netzladung), dann zusammenzählen – wie die PV-Statistik. sv/gv = € des eigenen Stroms / der Netzladung (für _daySave);
    // pI ist hier nur der Preis für die Anzeige (Kosten ÷ Bezug bzw. Ersparnis ÷ eigener Strom).
    const d = this._get("@dbl", key), K = ["pv", "imp", "exp", "bin", "bout"];
    if (d && d.h === h && d.k && d.k.every((x) => K.every((k) => isFinite(x[k])))) {
      const [a, b] = d.k.map((x, i) => one(x.pv, x.imp, x.exp, x.bin, x.bout, d.p && isFinite(d.p[i]) ? d.p[i] : this._price("imp", key), d.pe && isFinite(d.pe[i]) ? d.pe[i] : pE0));
      if (a.pI == null || b.pI == null) return one(pv, imp, exp, bin, bout, pI, pE);
      const s = a.self + b.self, im = a.imp + b.imp, sv = a.self * a.pI + b.self * b.pI, cost = a.cost + b.cost;
      const show = this._metric === "cost" ? (im > 0 ? cost / im : b.pI) : s > 0 ? sv / s : b.pI;
      const e = a.exp + b.exp, rev = a.exp * a.pE + b.exp * b.pE;
      return { self: s, imp: im, exp: e, gc: a.gc + b.gc, pI: show, pE: e > 0 ? rev / e : b.pE, save: a.save + b.save, cost, sv, gv: a.gc * a.pI + b.gc * b.pI };
    }
    return one(pv, imp, exp, bin, bout, pI, pE);
  }
  // Ersparnis eines Tages wie in der PV-Statistik: eigener Strom − Laden des Akkus aus dem Netz (beides zum Preis seiner
  // Stunde), nie unter 0, + Einspeisung. Die Felder bleiben je Stunde ≥ 0 (Farbskala), deshalb gilt das nur für Summe und
  // Tagessumme. Stunden mit Fehlwert (über 50 € je Stunde) zählen nicht mit, Stunden mit negativem Preis schon (wie in der
  // PV-Statistik). gross = Summe der Felder, ded = davon abgezogen.
  _daySave(key, h0 = 0, h1 = 24) {
    let sv = 0, gc = 0, ex = 0, n = 0;
    for (let h = h0; h < h1; h++) {
      const m = this._money(key, h);
      if (!m || !(Math.abs(m.save) <= 50)) continue;
      sv += m.sv != null ? m.sv : m.self * m.pI; gc += m.gv != null ? m.gv : m.gc * m.pI; ex += m.exp * m.pE; n++;
    }
    if (!n) return null;
    const save = Math.max(0, sv - gc) + ex, gross = sv + ex;
    return { save, gross, ded: gross - save };
  }

  /* ---------- Aufbau ---------- */
  _build() {
    this.shadowRoot.innerHTML = `<style>${MHC_CSS}</style><ha-card>
      ${this._config.title ? `<div class="title"></div>` : ""}
      <div class="top">
        <div class="seg view"><button data-v="jahr">${this._t("view.year")}</button><button data-v="monat">${this._t("view.month")}</button><button data-v="woche">${this._t("view.week")}</button></div>
        <div class="nav"><button class="prev" aria-label="${this._t("nav.prev")}">‹</button><span class="label"></span><button class="next" aria-label="${this._t("nav.next")}">›</button></div>
        <div class="seg scale"><button data-s="kwh">kWh</button><button data-s="kwp">${this._t("scale.per_kwp")}</button></div>
      </div>
      <div class="seg metric"><button data-m="prod">${this._t("metric.prod")}</button><button data-m="save">${this._t("metric.save")}</button><button data-m="cost">${this._t("metric.cost")}</button></div>
      <div class="chips" hidden></div>
      <div class="maps"></div>
      <div class="readout">${this._t("readout.hint")}</div>
      <div class="compare"></div>
    </ha-card>`;
    const r = this.shadowRoot;
    r.querySelector("ha-card").style.setProperty("--mhc-color", this._config.color);
    if (this._config.title) r.querySelector(".title").textContent = this._config.title;
    r.querySelectorAll(".view button").forEach((b) => b.addEventListener("click", () => this._setView(b.dataset.v)));
    r.querySelectorAll(".scale button").forEach((b) => b.addEventListener("click", () => { this._scale = b.dataset.s; this._draw(); }));
    r.querySelectorAll(".metric button").forEach((b) => b.addEventListener("click", () => { this._metric = b.dataset.m; this._ensure(); }));
    r.querySelector(".prev").addEventListener("click", () => this._shift(-1));
    r.querySelector(".next").addEventListener("click", () => this._shift(1));
  }

  /* Ansicht wechseln und den passenden Zeitraum mitnehmen */
  _setView(v, dayKey) {
    const now = this._partsOf(Date.now());
    if (v === "woche") {
      let k = dayKey;
      if (!k) {
        const curMonth = this._year === now.y && this._month === now.m;
        k = this._view === "woche" && this._week ? this._week : curMonth ? now.key : `${this._year}-${String(this._month).padStart(2, "0")}-01`;
      }
      this._week = this._monday(k);
      const thu = this._addDays(this._week, 3); // Woche gehört zum Monat ihres Donnerstags
      this._year = +thu.slice(0, 4); this._month = +thu.slice(5, 7);
    } else if (this._view === "woche" && this._week) {
      const thu = this._addDays(this._week, 3);
      this._year = +thu.slice(0, 4); this._month = +thu.slice(5, 7);
    }
    this._view = v;
    this._ensure();
  }

  _shift(dir) {
    const now = this._partsOf(Date.now());
    if (this._view === "woche") {
      const k = this._addDays(this._week, 7 * dir);
      if (k > now.key || +k.slice(0, 4) < (this._config.first_year || 2020) - (k.slice(5, 7) === "12" ? 1 : 0)) return;
      this._week = k;
      const thu = this._addDays(k, 3);
      this._year = +thu.slice(0, 4); this._month = +thu.slice(5, 7);
      return this._ensure();
    }
    if (this._view === "jahr") {
      const y = this._year + dir;
      if (y > now.y || y < (this._config.first_year || 2020)) return;
      this._year = y;
    } else {
      let m = this._month + dir, y = this._year;
      if (m < 1) { m = 12; y--; } if (m > 12) { m = 1; y++; }
      if (y > now.y || (y === now.y && m > now.m) || y < (this._config.first_year || 2020)) return;
      this._year = y; this._month = m;
    }
    this._ensure();
  }

  _msg(t) { const m = this.shadowRoot.querySelector(".maps"); if (m) m.innerHTML = `<div class="msg">${t}</div>`; }
  // Chips: Strings ein-/ausblenden (ab 2 Strings), gruppiert nach Wechselrichter
  _drawChips(all) {
    const box = this.shadowRoot.querySelector(".chips");
    if (!box) return;
    if (all.length < 2 || this._metric !== "prod") { box.innerHTML = ""; box.hidden = true; return; }
    box.hidden = false;
    const sig = all.map((s) => s.key + (this._off.has(s.key) ? "0" : "1")).join("|");
    if (box.dataset.sig === sig) return;
    box.dataset.sig = sig;
    box.innerHTML = "";
    for (const s of all) {
      const b = document.createElement("button");
      b.textContent = s.name;
      b.setAttribute("aria-pressed", String(!this._off.has(s.key)));
      b.title = (s.group ? this._groupName(s.group) + " · " : "") + this._t(this._off.has(s.key) ? "chip.show" : "chip.hide");
      b.addEventListener("click", () => this._toggleString(s.key));
      box.appendChild(b);
    }
  }

  _colors() {
    const cs = getComputedStyle(this);
    const rgb = (v, fb) => {
      const d = document.createElement("span"); d.style.color = v || fb; this.shadowRoot.appendChild(d);
      const c = getComputedStyle(d).color; d.remove();
      const m = c.match(/[\d.]+/g) || [0, 0, 0]; return m.slice(0, 3).map(Number);
    };
    const bg = rgb(cs.getPropertyValue("--card-background-color").trim() || cs.getPropertyValue("--ha-card-background").trim(), "#fff");
    const fg = rgb(cs.getPropertyValue("--primary-text-color").trim(), "#222");
    const pv = rgb(this._config.color, "#E8A21A");
    const dark = 0.2126 * bg[0] + 0.7152 * bg[1] + 0.0722 * bg[2] < 128;
    const mix = (a, b, t) => a.map((v, i) => Math.round(v + (b[i] - v) * t));
    return {
      lo: mix(bg, fg, dark ? 0.08 : 0.06), mid: pv,
      hi: dark ? mix(pv, [255, 244, 214], 0.65) : mix(pv, [70, 35, 0], 0.55),
      bad: mix(bg, fg, 0.25), text: `rgb(${mix(bg, fg, 0.6).join(",")})`, mix,
    };
  }

  _days() {
    // Tage des gewählten Zeitraums als Schlüssel
    const out = [];
    const now = this._partsOf(Date.now());
    if (this._view === "woche") {
      for (let i = 0; i < 7; i++) out.push(this._addDays(this._week, i));
    } else if (this._view === "jahr") {
      for (let t = Date.UTC(this._year, 0, 1); new Date(t).getUTCFullYear() === this._year; t += 864e5) out.push(new Date(t).toISOString().slice(0, 10));
    } else {
      const n = new Date(Date.UTC(this._year, this._month, 0)).getUTCDate();
      for (let d = 1; d <= n; d++) out.push(`${this._year}-${String(this._month).padStart(2, "0")}-${String(d).padStart(2, "0")}`);
    }
    return out.filter((k) => k <= now.key);
  }

  _draw() {
    const r = this.shadowRoot;
    if (!r || !r.querySelector(".maps") || !this._hass || this._view == null) return;
    r.querySelectorAll(".view button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.v === this._view)));
    r.querySelectorAll(".scale button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.s === this._scale)));
    r.querySelectorAll(".metric button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.m === this._metric)));
    r.querySelector(".scale").style.visibility = this._metric === "prod" ? "" : "hidden";
    if (this._metric !== "prod") { const cb = r.querySelector(".chips"); if (cb) cb.hidden = true; }
    const now = this._partsOf(Date.now());
    let label;
    if (this._view === "woche") {
      const a = this._week, b = this._addDays(a, 6);
      const fa = new Date(a + "T12:00:00Z"), fb = new Date(b + "T12:00:00Z");
      const sameM = a.slice(0, 7) === b.slice(0, 7);
      const range = this._t(sameM ? "week.range" : "week.range_2m", { d1: fa.getUTCDate(), mon1: this._mons[fa.getUTCMonth()], d2: fb.getUTCDate(), mon2: this._mons[fb.getUTCMonth()], y: fb.getUTCFullYear() });
      label = this._t("week.label", { w: this._isoWeek(a), range });
    } else label = this._view === "jahr" ? String(this._year) : this._t("month.label", { mon: this._mon[this._month - 1], y: this._year });
    r.querySelector(".label").textContent = label;
    r.querySelector(".next").disabled = this._view === "woche" ? this._addDays(this._week, 7) > now.key
      : this._view === "jahr" ? this._year >= now.y : (this._year > now.y || (this._year === now.y && this._month >= now.m));
    const need = this._neededYears().map((y) => this._years.get(y));
    if (need.some((x) => !x)) { this._msg(this._t("msg.loading")); return; }
    const errY = need.find((x) => x.err);
    if (errY) { this._msg(this._t("msg.load_failed")); return; }
    if (this._noSrc() && (this._config.strings === "auto" || this._metric !== "prod")) { const m = r.querySelector(".maps"); this._drawChips([]); if (m) m.innerHTML = this._noPrefs(); return; }
    if (this._metric !== "prod") {
      if (need.some((x) => !x.house)) { this._msg(this._t("msg.loading")); return; }
      return this._drawMoney();
    }

    const days = this._days();
    const all = this._strings();
    this._drawChips(all);
    const strings = all.filter((s) => !this._off.has(s.key));
    const active = strings.filter((s) => s.statistic);
    if (!all.length) { this._msg(this._t(this._config.strings === "auto" ? "msg.no_solar" : "msg.no_strings")); return; }
    const [h0, h1] = this._config.hours || [4, 21];
    const H = h1 - h0;
    // kWp des jeweiligen Tages (kwp_until), sonst die feste Größe
    const kwp = (s, k) => (this._scale === "kwp" && s.kwp ? mhcKwpAt(s, k) : 1);
    const limit = (s, k) => (s.kwp ? mhcKwpAt(s, k) * 1.25 : 50); // mehr als 125 % der Modulleistung je Stunde = Fehlwert
    // gemeinsame Skala (99,5-Perzentil, damit einzelne Spitzen nicht alles blass machen)
    const vals = [];
    const stats = new Map();
    for (const s of active) {
      let tot = 0, bad = 0, spec = 0; const prof = new Float64Array(24);
      for (const k of days) {
        const a = this._get(s.statistic, k); if (!a) continue;
        for (let h = 0; h < 24; h++) {
          const v = a[h];
          if (!isFinite(v)) continue;
          if (v < 0 || v > limit(s, k)) { bad++; continue; }
          tot += v; prof[h] += v;
          if (s._ku) spec += v / mhcKwpAt(s, k);
          if (h >= h0 && h < h1 && v > 0.01) vals.push(v / kwp(s, k));
        }
      }
      let peak = 0; for (let h = 1; h < 24; h++) if (prof[h] > prof[peak]) peak = h;
      stats.set(s, { tot, bad, peak, spec: s._ku ? spec : s.kwp ? tot / s.kwp : 0 });
    }
    // kWp in der Kopfzeile: bei kwp_until die Größe im gezeigten Zeitraum („7,2 → 8,61“, wenn sie sich darin ändert)
    const kwpLabel = (s) => {
      if (!s._ku || !days.length) return this._n(s.kwp, 2);
      const a = mhcKwpAt(s, days[0]), b = mhcKwpAt(s, days[days.length - 1]);
      return a === b ? this._n(b, 2) : `${this._n(a, 2)} → ${this._n(b, 2)}`;
    };
    vals.sort((a, b) => a - b);
    const vmax = vals.length ? vals[Math.min(vals.length - 1, Math.floor(vals.length * 0.995))] : 1;
    const C = this._colors();
    const rgbOf = (v) => {
      const t = Math.max(0, Math.min(1, v / vmax));
      return t < 0.5 ? C.mix(C.lo, C.mid, t * 2) : C.mix(C.mid, C.hi, (t - 0.5) * 2);
    };

    const maps = r.querySelector(".maps");
    maps.innerHTML = "";
    const W = Math.max(280, Math.round(this.clientWidth || 600) - 28);
    const ML = 38, MB = 16;
    const week = this._view === "woche";
    const cellH = this._view === "jahr" ? 9 : week ? 19 : 12;
    const cw = (W - ML) / Math.max(1, days.length);
    const dpr = window.devicePixelRatio || 1;
    const unit = this._scale === "kwp" ? "kWh/kWp" : "kWh";

    // Gruppen je Wechselrichter: Kopfzeile vor dem ersten String der Gruppe (nur wenn es mehrere gibt)
    const groups = [...new Set(all.map((s) => s.group || ""))];
    const showGroups = this._config.group !== "none" && groups.length > 1;
    let lastG = null;
    for (const s of strings) {
      if (showGroups && (s.group || "") !== lastG) {
        lastG = s.group || "";
        const mem = strings.filter((x) => (x.group || "") === lastG), tot = mem.reduce((a, x) => a + ((stats.get(x) || {}).tot || 0), 0);
        const gh = document.createElement("div");
        gh.className = "grp";
        gh.innerHTML = `<b></b><span></span>`;
        gh.querySelector("b").textContent = lastG ? this._groupName(lastG) : this._t("grp.none");
        gh.querySelector("span").textContent = this._t("grp.count", { n: mem.length }) + (tot ? ` · ${this._n(tot, tot >= 100 ? 0 : 1)} kWh` : "");
        maps.appendChild(gh);
      }
      const block = document.createElement("div");
      block.className = "block";
      const head = document.createElement("div");
      head.className = "head";
      const st = stats.get(s);
      head.innerHTML = `<span class="name"></span><span class="meta"></span>`;
      head.querySelector(".name").textContent = s.name + (s.note ? ` · ${s.note}` : "") + (s.kwp ? ` · ${kwpLabel(s)} kWp` : "");
      if (!s.statistic) {
        head.querySelector(".meta").textContent = "";
        block.appendChild(head);
        const ph = document.createElement("div");
        ph.className = "planned";
        ph.textContent = s.planned || this._t("planned.none");
        block.appendChild(ph);
        maps.appendChild(block);
        continue;
      }
      head.querySelector(".meta").textContent = `${this._n(st.tot, st.tot >= 100 ? 0 : 1)} kWh` + (s.kwp ? ` · ${this._n(st.spec, 0)} kWh/kWp` : "")
        + " · " + this._t("meta.peak", { from: st.peak, to: st.peak + 1 }) + (st.bad ? " · " + this._t("meta.bad", { n: st.bad }) : "");
      block.appendChild(head);
      const cv = document.createElement("canvas");
      const cssH = H * cellH + MB;
      cv.width = Math.round(W * dpr); cv.height = Math.round(cssH * dpr);
      cv.style.width = W + "px"; cv.style.height = cssH + "px";
      const ctx = cv.getContext("2d");
      ctx.scale(dpr, dpr);
      const m = { get: (k) => this._get(s.statistic, k) };
      const showNums = week && cw >= 34;
      days.forEach((k, di) => {
        const a = m.get(k);
        for (let h = h0; h < h1; h++) {
          const v = a ? a[h] : NaN;
          let c;
          if (!isFinite(v)) c = C.lo;
          else if (v < 0 || v > limit(s, k)) c = C.bad;
          else c = rgbOf(v / kwp(s, k));
          ctx.fillStyle = `rgb(${c[0]},${c[1]},${c[2]})`;
          const x = ML + di * cw, y = (h - h0) * cellH;
          ctx.fillRect(x, y, week ? cw - 2 : Math.ceil(cw + 0.4), cellH - (this._view === "jahr" ? 1 : week ? 2 : 1.5));
          // Woche: Zahl ins Feld, Schriftfarbe nach Helligkeit des Feldes
          if (showNums && isFinite(v) && v >= 0.05 && v <= limit(s, k)) {
            const lum = 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
            ctx.fillStyle = lum > 140 ? "rgba(0,0,0,.72)" : "rgba(255,255,255,.9)";
            ctx.font = "10.5px system-ui, -apple-system, Roboto, sans-serif";
            ctx.textAlign = "center"; ctx.textBaseline = "middle";
            ctx.fillText(this._n(v / kwp(s, k), this._scale === "kwp" ? 2 : 1), x + (cw - 2) / 2, y + (cellH - 2) / 2 + 0.5);
          }
        }
      });
      ctx.fillStyle = C.text;
      ctx.font = "10px system-ui, -apple-system, Roboto, sans-serif";
      ctx.textAlign = "right"; ctx.textBaseline = "middle";
      ctx.font = "10px system-ui, -apple-system, Roboto, sans-serif";
      for (let h = h0; h < h1; h += this._view === "jahr" ? 4 : week ? 1 : 2) ctx.fillText(this._t("axis.hour", { h: String(h).padStart(2, "0") }), ML - 5, (h - h0) * cellH + cellH / 2);
      ctx.textAlign = "left"; ctx.textBaseline = "alphabetic";
      if (week) {
        ctx.textAlign = "center";
        days.forEach((k, di) => { const t = new Date(k + "T12:00:00Z"); ctx.fillText(this._t("axis.day", { wd: this._wd[t.getUTCDay()], d: t.getUTCDate() }), ML + di * cw + (cw - 2) / 2, cssH - 3); });
      } else if (this._view === "jahr") {
        for (let mi = 0; mi < 12; mi++) { const di = days.indexOf(`${this._year}-${String(mi + 1).padStart(2, "0")}-01`); if (di >= 0) ctx.fillText(this._mons[mi], ML + di * cw + 2, cssH - 3); }
      } else {
        ctx.textAlign = "center";
        days.forEach((k, di) => { const d = +k.slice(8, 10); if (d === 1 || d % 5 === 0) ctx.fillText(String(d), ML + (di + 0.5) * cw, cssH - 3); });
      }
      const pick = (e) => {
        const b = cv.getBoundingClientRect();
        const x = e.clientX - b.left, y = e.clientY - b.top;
        const di = Math.floor((x - ML) / cw), h = Math.floor(y / cellH) + h0;
        if (di < 0 || di >= days.length || h < h0 || h >= h1) return null;
        return { di, h };
      };
      const show = (e) => {
        const p = pick(e); if (!p) return;
        const k = days[p.di], a = m.get(k), v = a ? a[p.h] : NaN;
        let day = 0; if (a) for (let h = 0; h < 24; h++) if (isFinite(a[h]) && a[h] >= 0 && a[h] <= limit(s, k)) day += a[h];
        const dt = new Date(k + "T12:00:00Z").toLocaleDateString(this._lang, { weekday: "short", day: "2-digit", month: "2-digit", year: "numeric", timeZone: "UTC" });
        const val = !isFinite(v) ? this._t("no_data") : v < 0 || v > limit(s, k) ? this._t("readout.bad") : `${this._n(v, 2)} kWh` + (s.kwp ? ` (${this._n(v / mhcKwpAt(s, k), 2)} kWh/kWp)` : "");
        r.querySelector(".readout").textContent = this._t("readout.prod", { name: String(s.name), date: dt, from: String(p.h).padStart(2, "0"), to: String(p.h + 1).padStart(2, "0"), value: val, day: this._n(day, 1) });
        return p;
      };
      cv.addEventListener("pointermove", show);
      cv.addEventListener("pointerup", (e) => {
        const p = show(e); if (!p || this._view === "woche") return;
        // Antippen (Handy: zweimal) öffnet den Zeitraum darunter: Jahr → Monat → Woche
        const key = `${s.statistic}|${p.di}`;
        if (e.pointerType !== "mouse" && this._armed !== key) { this._armed = key; return; }
        this._armed = null;
        if (this._view === "jahr") { this._month = +days[p.di].slice(5, 7); this._view = "monat"; this._draw(); }
        else this._setView("woche", days[p.di]);
      });
      block.appendChild(cv);
      maps.appendChild(block);
    }
    // Skala
    const sc = document.createElement("div");
    sc.className = "scalebar";
    const g = `linear-gradient(90deg, rgb(${C.lo.join(",")}), rgb(${C.mid.join(",")}), rgb(${C.hi.join(",")}))`;
    sc.innerHTML = `<span>0</span><i style="background:${g}"></i><span>${this._t("scale.per_hour", { v: this._n(vmax, this._scale === "kwp" ? 2 : 1), unit })}</span><i class="badsw" style="background:rgb(${C.bad.join(",")})"></i><span>${this._t("scale.bad")}</span>`;
    maps.appendChild(sc);
    // Vergleich je kWp
    const cmp = r.querySelector(".compare");
    const withKwp = active.filter((s) => s.kwp);
    if (withKwp.length > 1) {
      const spec = withKwp.map((s) => ({ s, v: stats.get(s).spec }));
      const mx = Math.max(...spec.map((x) => x.v), 0.001);
      cmp.innerHTML = `<div class="ctitle">${this._t("cmp.title")}</div>` + spec.map(({ s, v }) => `<div class="crow"><span class="cn"></span><span class="cb"><i style="width:${(100 * v) / mx}%"></i></span><span class="cv">${this._n(v, 0)} kWh/kWp</span></div>`).join("");
      cmp.querySelectorAll(".cn").forEach((el, i) => { el.textContent = spec[i].s.name; });
    } else cmp.innerHTML = "";
  }
}


/* € je Stunde für das ganze Haus (Ersparnis bzw. Kosten) */
MpptHeatmapCard.prototype._drawMoney = function () {
  const r = this.shadowRoot, c = this._config, save = this._metric === "save";
  const days = this._days();
  const [h0, h1] = c.hours_money || [0, 24];
  const H = h1 - h0;
  const V = (k, h) => { const m = this._money(k, h); return m ? (save ? m.save : m.cost) : null; };
  const vals = [], prof = new Float64Array(24);
  let tot = 0, cnt = 0;
  for (const k of days) for (let h = 0; h < 24; h++) {
    const v = V(k, h); if (v == null || v < 0 || v > 50) continue;
    tot += v; prof[h] += v; cnt++;
    if (h >= h0 && h < h1 && v > 0.001) vals.push(v);
  }
  // Ersparnis: Summe ohne das Laden des Akkus aus dem Netz (wie die PV-Statistik), die Felder bleiben je Stunde
  if (save) tot = days.reduce((a, k) => { const d = this._daySave(k); return a + (d ? d.save : 0); }, 0);
  vals.sort((a, b) => a - b);
  const vmax = vals.length ? vals[Math.min(vals.length - 1, Math.floor(vals.length * 0.995))] : 1;
  const C = this._colors();
  const base = this._colorRgb(save ? c.save_color || "#14A38B" : c.cost_color || "#5B5FD6");
  const dark = 0.2126 * C.lo[0] + 0.7152 * C.lo[1] + 0.0722 * C.lo[2] < 128;
  const hi = dark ? C.mix(base, [235, 255, 245], 0.55) : C.mix(base, [0, 30, 40], 0.5);
  const rgbOf = (v) => { const t = Math.max(0, Math.min(1, v / vmax)); return t < 0.5 ? C.mix(C.lo, base, t * 2) : C.mix(base, hi, (t - 0.5) * 2); };
  let peak = 0; for (let h = 1; h < 24; h++) if (prof[h] > prof[peak]) peak = h;
  const eur = (v) => `${this._n(v, Math.abs(v) >= 100 ? 0 : 2)} ${this._curSym || "€"}`;

  const maps = r.querySelector(".maps");
  maps.innerHTML = "";
  const block = document.createElement("div");
  block.className = "block";
  block.innerHTML = `<div class="head"><span class="name"></span><span class="meta"></span></div>`;
  block.querySelector(".name").textContent = this._t(save ? "money.save_title" : "money.cost_title");
  block.querySelector(".meta").textContent = cnt ? this._t(save ? "money.meta_save" : "money.meta_cost", { eur: eur(tot), from: peak, to: peak + 1 }) : this._t("no_data");
  const W = Math.max(280, Math.round(this.clientWidth || 600) - 28);
  const ML = 38, MB = 16;
  const week = this._view === "woche";
  const cellH = this._view === "jahr" ? 7 : week ? 19 : 10;
  const cw = (W - ML) / Math.max(1, days.length);
  const dpr = window.devicePixelRatio || 1;
  const cv = document.createElement("canvas");
  const cssH = H * cellH + MB;
  cv.width = Math.round(W * dpr); cv.height = Math.round(cssH * dpr);
  cv.style.width = W + "px"; cv.style.height = cssH + "px";
  const ctx = cv.getContext("2d");
  ctx.scale(dpr, dpr);
  const showNums = week && cw >= 34;
  days.forEach((k, di) => {
    for (let h = h0; h < h1; h++) {
      const v = V(k, h);
      const col = v == null ? C.lo : v < 0 || v > 50 ? C.bad : rgbOf(v);
      ctx.fillStyle = `rgb(${col[0]},${col[1]},${col[2]})`;
      const x = ML + di * cw, y = (h - h0) * cellH;
      ctx.fillRect(x, y, week ? cw - 2 : Math.ceil(cw + 0.4), cellH - (this._view === "jahr" ? 1 : week ? 2 : 1.5));
      if (showNums && v != null && v >= 0.005) {
        const lum = 0.2126 * col[0] + 0.7152 * col[1] + 0.0722 * col[2];
        ctx.fillStyle = lum > 140 ? "rgba(0,0,0,.72)" : "rgba(255,255,255,.9)";
        ctx.font = "10.5px system-ui, -apple-system, Roboto, sans-serif";
        ctx.textAlign = "center"; ctx.textBaseline = "middle";
        ctx.fillText(this._n(v, 2), x + (cw - 2) / 2, y + (cellH - 2) / 2 + 0.5);
      }
    }
  });
  ctx.fillStyle = C.text;
  ctx.font = "10px system-ui, -apple-system, Roboto, sans-serif";
  ctx.textAlign = "right"; ctx.textBaseline = "middle";
  for (let h = h0; h < h1; h += this._view === "jahr" ? 6 : week ? 2 : 3) ctx.fillText(this._t("axis.hour", { h: String(h).padStart(2, "0") }), ML - 5, (h - h0) * cellH + cellH / 2);
  ctx.textBaseline = "alphabetic";
  if (week) { ctx.textAlign = "center"; days.forEach((k, di) => { const t = new Date(k + "T12:00:00Z"); ctx.fillText(this._t("axis.day", { wd: this._wd[t.getUTCDay()], d: t.getUTCDate() }), ML + di * cw + (cw - 2) / 2, cssH - 3); }); }
  else if (this._view === "jahr") { ctx.textAlign = "left"; for (let mi = 0; mi < 12; mi++) { const di = days.indexOf(`${this._year}-${String(mi + 1).padStart(2, "0")}-01`); if (di >= 0) ctx.fillText(this._mons[mi], ML + di * cw + 2, cssH - 3); } }
  else { ctx.textAlign = "center"; days.forEach((k, di) => { const d = +k.slice(8, 10); if (d === 1 || d % 5 === 0) ctx.fillText(String(d), ML + (di + 0.5) * cw, cssH - 3); }); }
  const pick = (e) => {
    const b = cv.getBoundingClientRect(), x = e.clientX - b.left, y = e.clientY - b.top;
    const di = Math.floor((x - ML) / cw), h = Math.floor(y / cellH) + h0;
    return di < 0 || di >= days.length || h < h0 || h >= h1 ? null : { di, h };
  };
  const kwh = (v) => `${this._n(v, 2)} kWh`, pr = (v) => `${this._n(v, v < 0.1 ? 4 : 4).replace(/0+$/, "").replace(/,$/, ",0")} ${this._curSym || "€"}`;
  const show = (e) => {
    const p = pick(e); if (!p) return null;
    const k = days[p.di], m = this._money(k, p.h);
    let day = 0; for (let h = 0; h < 24; h++) { const v = V(k, h); if (v != null && v >= 0 && v <= 50) day += v; }
    const ds = save ? this._daySave(k) : null;
    if (ds) day = ds.save;
    const dt = new Date(k + "T12:00:00Z").toLocaleDateString(this._lang, { weekday: "short", day: "2-digit", month: "2-digit", year: "numeric", timeZone: "UTC" });
    const from = String(p.h).padStart(2, "0"), to = String(p.h + 1).padStart(2, "0");
    const txt = !m ? this._t("no_data") : save
      ? (m.exp > 0.005
        ? this._t("readout.save_exp", { eur: eur(m.save), kwh: kwh(m.self), price: pr(m.pI), kwh_exp: kwh(m.exp), price_exp: pr(m.pE) })
        : this._t("readout.save", { eur: eur(m.save), kwh: kwh(m.self), price: pr(m.pI) }))
      : this._t("readout.cost", { eur: eur(m.cost), kwh: kwh(m.imp), price: pr(m.pI) });
    r.querySelector(".readout").textContent = this._t("readout.money", { date: dt, from, to, value: txt, day: ds && ds.ded >= 0.005 ? this._t("readout.day_net", { eur: eur(day), ded: eur(ds.ded) }) : eur(day) });
    return p;
  };
  cv.addEventListener("pointermove", show);
  cv.addEventListener("pointerup", (e) => {
    const p = show(e); if (!p || this._view === "woche") return;
    const key = `money|${p.di}`;
    if (e.pointerType !== "mouse" && this._armed !== key) { this._armed = key; return; }
    this._armed = null;
    if (this._view === "jahr") { this._month = +days[p.di].slice(5, 7); this._view = "monat"; this._draw(); }
    else this._setView("woche", days[p.di]);
  });
  block.appendChild(cv);
  maps.appendChild(block);
  const sc = document.createElement("div");
  sc.className = "scalebar";
  sc.innerHTML = `<span>0</span><i style="background:linear-gradient(90deg, rgb(${C.lo.join(",")}), rgb(${base.join(",")}), rgb(${hi.join(",")}))"></i><span>${this._t("scale.per_hour", { v: this._n(vmax, 2), unit: this._curSym || "€" })}</span>`;
  maps.appendChild(sc);
  const note = document.createElement("div");
  note.className = "mnote";
  const hp = this._neededYears().map((y) => (this._years.get(y) || {}).hp).filter(Boolean);
  const hIm = hp.some((x) => x.imp), hx = save && hp.some((x) => x.exp);
  note.textContent = [!hIm && !hx ? this._t(save ? "money.note_save" : "money.note_cost")
    : [this._t(hx ? "money.note_save_hours" : save ? "money.note_save_hourly" : "money.note_cost_hourly"), ...(hp.some((x) => x.cost) ? [this._t("money.note_src_cost")] : []),
      ...(hp.some((x) => x.mean) ? [this._t("money.note_src_mean")] : []), ...(hp.some((x) => x.now) ? [this._t("money.note_src_now")] : []),
      ...(hx ? [this._t("money.note_src_exp")] : [])].join(" "),
    ...(save ? [this._t("money.note_net")] : [])].join(" ");
  maps.appendChild(note);
  r.querySelector(".compare").innerHTML = "";
};
MpptHeatmapCard.prototype._colorRgb = function (v) {
  const d = document.createElement("span"); d.style.color = v; this.shadowRoot.appendChild(d);
  const c = getComputedStyle(d).color; d.remove();
  return (c.match(/[\d.]+/g) || [0, 0, 0]).slice(0, 3).map(Number);
};

const MHC_CSS = `
:host { display: block; }
ha-card { display: block; padding: 12px 14px 12px; overflow: hidden; }
.title { font-size: 16px; font-weight: 500; color: var(--primary-text-color); margin: 0 2px 8px; }
.top { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 8px; }
.seg { display: inline-flex; padding: 2px; border-radius: 10px; background: rgba(127,127,127,.1); }
.seg button, .nav button { font: inherit; border: 0; background: none; cursor: pointer; color: var(--secondary-text-color); }
.seg button { padding: 5px 11px; border-radius: 8px; font-size: 13px; }
.seg button[aria-pressed=true] { background: var(--card-background-color); color: var(--primary-text-color); box-shadow: 0 1px 2px rgba(0,0,0,.15); }
.nav { display: inline-flex; align-items: center; gap: 2px; }
.nav button { width: 32px; height: 32px; border-radius: 8px; font-size: 20px; line-height: 1; }
.nav button:hover { background: rgba(127,127,127,.12); }
.nav button:disabled { opacity: .3; cursor: default; background: none; }
.nav .label { font-size: 14px; font-weight: 500; color: var(--primary-text-color); min-width: 10ch; text-align: center; }
button:focus-visible { outline: 2px solid var(--primary-color, #03a9f4); outline-offset: 1px; }
.block { margin-top: 8px; }
.head { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 2px 12px; align-items: baseline; margin-bottom: 4px; }
.name { font-size: 13.5px; font-weight: 500; color: var(--primary-text-color); }
.meta { font-size: 12px; color: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
canvas { display: block; cursor: crosshair; touch-action: pan-y; }
.planned { border: 1.5px dashed var(--divider-color, rgba(127,127,127,.35)); border-radius: 10px; padding: 12px; color: var(--secondary-text-color); font-size: 13px; }
.msg { padding: 50px 0; text-align: center; color: var(--secondary-text-color); font-size: 14px; }
.msg a.elink { display: inline-block; margin-top: 4px; padding: 12px; color: var(--primary-color); font-weight: 500; text-decoration: none; }
.msg a.elink:hover, .msg a.elink:focus-visible { text-decoration: underline; }
.scalebar { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; font-size: 11.5px; color: var(--secondary-text-color); margin-top: 10px; }
.scalebar i { display: inline-block; width: 120px; height: 9px; border-radius: 3px; }
.scalebar i.badsw { width: 11px; margin-left: 10px; }
.metric { margin-bottom: 4px; }
.mnote { font-size: 11.5px; color: var(--secondary-text-color); margin-top: 6px; }
.chips { display: flex; flex-wrap: wrap; gap: 4px; margin: 8px 0 2px; }
.chips button { font: inherit; font-size: 12px; padding: 3px 10px; border-radius: 999px; border: 1px solid var(--divider-color, rgba(127,127,127,.3)); background: none; color: var(--secondary-text-color); cursor: pointer; }
.chips button[aria-pressed="true"] { background: color-mix(in srgb, var(--mhc-color) 18%, transparent); border-color: color-mix(in srgb, var(--mhc-color) 55%, transparent); color: var(--primary-text-color); }
.grp { display: flex; justify-content: space-between; gap: 8px; align-items: baseline; margin: 12px 0 2px; padding-bottom: 3px; border-bottom: 1px solid var(--divider-color, rgba(127,127,127,.25)); font-size: 13px; color: var(--secondary-text-color); }
.grp b { color: var(--primary-text-color); font-weight: 500; font-size: 14px; }
.readout { font-size: 12.5px; color: var(--secondary-text-color); margin-top: 6px; min-height: 1.4em; font-variant-numeric: tabular-nums; }
.compare { margin-top: 10px; display: flex; flex-direction: column; gap: 5px; }
.ctitle { font-size: 12px; color: var(--secondary-text-color); }
.crow { display: grid; grid-template-columns: 70px 1fr auto; gap: 10px; align-items: center; font-size: 12.5px; color: var(--primary-text-color); }
.cb { height: 8px; border-radius: 4px; background: rgba(127,127,127,.12); overflow: hidden; }
.cb i { display: block; height: 100%; background: var(--mhc-color, #E8A21A); border-radius: 4px; }
.cv { font-variant-numeric: tabular-nums; color: var(--secondary-text-color); }
`;

// B-110: laufende Fassung melden (Fenster „Paket“ in Akku-Zellen). Die zuerst geladene Fassung definiert die Karte und
// trägt sich als v ein; jede weitere Kopie (zweite Ressource, alte Datei) kommt nur in die Liste alle.
try { const K = (globalThis.HA_BYD_KARTEN = globalThis.HA_BYD_KARTEN || {}), e = (K["mppt-heatmap"] = K["mppt-heatmap"] || { alle: [] }); e.alle.push(MHC_VERSION); if (!customElements.get("mppt-heatmap-card")) { e.v = MHC_VERSION; } } catch (e) { /* ohne globalThis/customElements */ }
if (!customElements.get("mppt-heatmap-card")) {
  customElements.define("mppt-heatmap-card", MpptHeatmapCard);
  window.customCards = window.customCards || [];
  const pl = ((I) => { try { let l = ""; try { l = JSON.parse(localStorage.getItem("selectedLanguage") || '""') || ""; } catch (e) { l = ""; } l = String(l || navigator.language || "en").toLowerCase().split(/[-_]/)[0]; return I[l] ? l : "en"; } catch (e) { return "en"; } })(MHC_I18N); // Kartenauswahl in der Sprache von HA (gespeichert, sonst Browser) – hass gibt es hier noch nicht
  window.customCards.push({ type: "mppt-heatmap-card", name: mhcT(pl, "card.name"), description: mhcT(pl, "card.desc"), preview: false });
  console.info(`%c MPPT-HEATMAP-CARD %c ${MHC_VERSION} `, "background:#E8A21A;color:#1a1a1a;font-weight:600", "background:#333;color:#fff");
}
