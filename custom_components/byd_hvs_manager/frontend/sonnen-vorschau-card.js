/*
 * Sonnen-Vorschau für Home Assistant – Solarertrag der nächsten Tage und die beste Zeit für Waschmaschine & Co.
 * Prognosen: die Solarprognosen aus den Energie-Einstellungen (z. B. Forecast.Solar) und optional Sensoren mit
 * Attribut "watts" (z. B. Open-Meteo Solar Forecast, ein Sensor je Tag). Beide werden mit den eigenen Messwerten
 * der letzten Tage korrigiert. Der Grundverbrauch je Stunde kommt aus der Energie-Statistik (Median).
 * Keine Abhängigkeiten, eine Datei.
 *
 *   appliances:              # Geräte; ohne Angabe: Waschmaschine (750 W, 1 h), danach Trockner (350 W, 2,25 h)
 *     - name: Waschmaschine  # eigener Name (bleibt wie angegeben); ohne name zeigt id: washer / dryer den Namen in der Kartensprache
 *       icon: mdi:washing-machine
 *       power_w: 750
 *       duration_h: 1
 *     - name: Trockner
 *       after: Waschmaschine # läuft direkt im Anschluss an das Gerät mit diesem Namen oder dieser id
 *   language: auto           # Sprache der Karte: auto (= HA) oder de, en, it, fr, es, pt, cs, pl, sl, hr, sk, nl
 *                            # (Zahlen und Uhrzeiten bleiben im Format von HA)
 */
const SV_VERSION = "0.4.5";

const SV_COLORS = { pv: "#E8A21A", base: "#5B5FD6", surplus: "#14A38B", compare: "#7D8BA6" };
// Vorgaben mit fester id (after verweist auf die id); der Anzeigename kommt aus _t("app.<id>")
const SV_DEFAULT_APPLIANCES = [
  { id: "washer", icon: "mdi:washing-machine", power_w: 750, duration_h: 1 },
  { id: "dryer", icon: "mdi:tumble-dryer", power_w: 350, duration_h: 2.25, after: "washer" },
];
// I18N-START (von tools/i18n_merge.py erzeugt – Texte nur in sonnen-vorschau.i18n.json ändern)
const SV_I18N = {
  "de":{"title":"Sonnen-Vorschau","msg.loading":"Prognose wird geladen …","msg.error":"Daten konnten nicht geladen werden.","msg.no_prefs":"Das Energie-Dashboard von Home Assistant ist noch leer. Diese Karte liest daraus, was die PV-Anlage erzeugt.","msg.open_energy":"Energie-Einstellungen öffnen","msg.none":"Keine Prognose verfügbar.","day.today":"Heute","day.tomorrow":"Morgen","day.today_in":"heute","day.tomorrow_in":"morgen","bar.today":"Heute","bar.tomorrow":"Morgen","detail.rel":"{day}, {date}","app.washer":"Waschmaschine","app.dryer":"Trockner","app.default":"Gerät","src.forecast":"Prognose","src.compare":"Vergleich","src.string":"String {n}","src.plane":"Fläche {n}","sub.corrected":"nach eigenen Messwerten korrigiert","tip.none":"in den nächsten {n} Tagen kaum Sonnenüberschuss","tip.after":"danach {from}–{to}","tip.good":"{day} {from}–{to}","tip.likely":"am ehesten {day} {from}–{to}","tip.likely_unsure":"am ehesten {day} {from}–{to} (unsicher)","tip.badge":"≈ {p} % Sonne","tip.title":"{name}: ca. {kw} kW für {h} h","bar.aria":"{day}: etwa {kwh}","bar.aria_na":"{day}: etwa keine Angabe","lg.pv":"erwartete Sonnenleistung","lg.base":"Grundverbrauch (typisch)","lg.surplus":"Überschuss","lg.actual":"heute gemessen","lg.mark":"{forecast} (Balken: {compare})","tt.pv":"erwartete Sonne","tt.base":"Grundverbrauch","tt.surplus":"Überschuss","tt.actual":"gemessen","note.cal":"Korrektur aus den letzten {n} Tagen: {list}{skipped}.","note.cal_skipped":{"one":" ({n} Tag mit Schnee oder Ausfall nicht gezählt)","other":" ({n} Tage mit Schnee oder Ausfall nicht gezählt)"},"note.few_days":"Noch zu wenig Messtage für eine Korrektur – Werte sind die rohen Prognosen.","note.raw":"Rohe Prognosen ohne Korrektur (für eine Korrektur forecast_today_entities oder compare.today_entity angeben).","note.y_bad":"Gestern nur {act} statt erwartet {exp}.","note.today_weak":"Heute bisher {act} statt erwartet {exp}.","note.snow_today":{"one":"{names} liefert heute kaum ({share} statt üblich {usual} der Produktion) – vermutlich Schnee. Solange er liegt, fehlt etwa dieser Anteil, und alle Tipps sind unsicher.","other":"{names} liefern heute kaum ({share} statt üblich {usual} der Produktion) – vermutlich Schnee. Solange er liegt, fehlt etwa dieser Anteil, und alle Tipps sind unsicher."},"note.snow_yesterday":{"one":"{names} liefert gestern kaum ({share} statt üblich {usual} der Produktion) – vermutlich Schnee. Solange er liegt, fehlt etwa dieser Anteil, und alle Tipps sind unsicher.","other":"{names} liefern gestern kaum ({share} statt üblich {usual} der Produktion) – vermutlich Schnee. Solange er liegt, fehlt etwa dieser Anteil, und alle Tipps sind unsicher."},"note.unsure":"Schnee, Reif oder Nebel auf den Modulen? Solange die Anlage so weit unter der Erwartung liegt, sind alle Tipps unsicher.","note.sun":"„Sonne“: so viel vom Strombedarf des Geräts deckt der erwartete Überschuss.","list.and":"{a} und {b}","card.name":"Sonnen-Vorschau","card.desc":"Solarertrag der nächsten Tage und die beste Zeit für Waschmaschine & Co."},
  "en":{"title":"Solar outlook","msg.loading":"Loading forecast…","msg.error":"Data could not be loaded.","msg.no_prefs":"The Energy dashboard of Home Assistant is still empty. This card reads from it what the PV system produces.","msg.open_energy":"Open energy settings","msg.none":"No forecast available.","day.today":"Today","day.tomorrow":"Tomorrow","day.today_in":"today","day.tomorrow_in":"tomorrow","bar.today":"Today","bar.tomorrow":"","detail.rel":"{day}, {date}","app.washer":"Washer","app.dryer":"Dryer","app.default":"Appliance","src.forecast":"Forecast","src.compare":"Comparison","src.string":"String {n}","src.plane":"Array {n}","sub.corrected":"corrected using your own measurements","tip.none":{"one":"hardly any solar surplus in the next {n} day","other":"hardly any solar surplus in the next {n} days"},"tip.after":"then {from}–{to}","tip.good":"{day} {from}–{to}","tip.likely":"best bet {day} {from}–{to}","tip.likely_unsure":"best bet {day} {from}–{to} (uncertain)","tip.badge":"≈ {p} % sun","tip.title":"{name}: approx. {kw} kW for {h} h","bar.aria":"{day}: about {kwh}","bar.aria_na":"{day}: no data","lg.pv":"expected solar power","lg.base":"base load (typical)","lg.surplus":"surplus","lg.actual":"measured today","lg.mark":"{forecast} (bars: {compare})","tt.pv":"expected solar","tt.base":"base load","tt.surplus":"surplus","tt.actual":"measured","note.cal":"Correction based on the last {n} days: {list}{skipped}.","note.cal_skipped":{"one":" ({n} day with snow or outage not counted)","other":" ({n} days with snow or outage not counted)"},"note.few_days":"Not enough measured days for a correction yet – values are the raw forecasts.","note.raw":"Raw forecasts without correction (for a correction, set forecast_today_entities or compare.today_entity).","note.y_bad":"Yesterday only {act} instead of the expected {exp}.","note.today_weak":"So far today {act} instead of the expected {exp}.","note.snow_today":{"one":"{names} is delivering hardly anything today ({share} instead of the usual {usual} of production) – probably snow. As long as it stays, roughly this share is missing and all tips are uncertain.","other":"{names} are delivering hardly anything today ({share} instead of the usual {usual} of production) – probably snow. As long as it stays, roughly this share is missing and all tips are uncertain."},"note.snow_yesterday":{"one":"{names} delivered hardly anything yesterday ({share} instead of the usual {usual} of production) – probably snow. As long as it stays, roughly this share is missing and all tips are uncertain.","other":"{names} delivered hardly anything yesterday ({share} instead of the usual {usual} of production) – probably snow. As long as it stays, roughly this share is missing and all tips are uncertain."},"note.unsure":"Snow, frost or fog on the panels? As long as the system stays this far below expectations, all tips are uncertain.","note.sun":"“Sun”: how much of the appliance's energy demand the expected surplus covers.","list.and":"{a} and {b}","card.name":"Solar outlook","card.desc":"Solar yield for the next days and the best time for the washing machine & co."},
  "it":{"title":"Previsioni solari","msg.loading":"Caricamento previsioni…","msg.error":"Impossibile caricare i dati.","msg.no_prefs":"La dashboard Energia di Home Assistant è ancora vuota. Questa scheda ne ricava la produzione dell'impianto fotovoltaico.","msg.open_energy":"Apri le impostazioni energia","msg.none":"Nessuna previsione disponibile.","day.today":"Oggi","day.tomorrow":"Domani","day.today_in":"oggi","day.tomorrow_in":"domani","bar.today":"Oggi","bar.tomorrow":"Domani","detail.rel":"{day}, {date}","app.washer":"Lavatrice","app.dryer":"Asciugatrice","app.default":"Apparecchio","src.forecast":"Previsione","src.compare":"Confronto","src.string":"Stringa {n}","src.plane":"Falda {n}","sub.corrected":"con correzione in base alle tue misurazioni","tip.none":{"one":"quasi nessun surplus solare nel prossimo {n} giorno","other":"quasi nessun surplus solare nei prossimi {n} giorni"},"tip.after":"poi {from}–{to}","tip.good":"{day} {from}–{to}","tip.likely":"semmai {day} {from}–{to}","tip.likely_unsure":"semmai {day} {from}–{to} (incerto)","tip.badge":"≈ {p} % sole","tip.title":"{name}: circa {kw} kW per {h} h","bar.aria":"{day}: circa {kwh}","bar.aria_na":"{day}: nessun dato","lg.pv":"potenza solare prevista","lg.base":"consumo di base (tipico)","lg.surplus":"surplus","lg.actual":"misurato oggi","lg.mark":"{forecast} (barre: {compare})","tt.pv":"sole previsto","tt.base":"consumo di base","tt.surplus":"surplus","tt.actual":"misurato","note.cal":"Correzione in base agli ultimi {n} giorni: {list}{skipped}.","note.cal_skipped":{"one":" ({n} giorno con neve o guasto escluso)","other":" ({n} giorni con neve o guasti esclusi)"},"note.few_days":"Ancora troppo pochi giorni di misura per una correzione – i valori sono le previsioni grezze.","note.raw":"Previsioni grezze senza correzione (per una correzione indica forecast_today_entities o compare.today_entity).","note.y_bad":"Ieri solo {act} invece dei {exp} previsti.","note.today_weak":"Oggi finora {act} invece dei {exp} previsti.","note.snow_today":{"one":"{names} oggi non produce quasi nulla ({share} invece del solito {usual} della produzione) – probabilmente neve. Finché resta, manca all'incirca questa quota e tutti i suggerimenti sono incerti.","other":"{names} oggi non producono quasi nulla ({share} invece del solito {usual} della produzione) – probabilmente neve. Finché resta, manca all'incirca questa quota e tutti i suggerimenti sono incerti."},"note.snow_yesterday":{"one":"{names} ieri non ha prodotto quasi nulla ({share} invece del solito {usual} della produzione) – probabilmente neve. Finché resta, manca all'incirca questa quota e tutti i suggerimenti sono incerti.","other":"{names} ieri non hanno prodotto quasi nulla ({share} invece del solito {usual} della produzione) – probabilmente neve. Finché resta, manca all'incirca questa quota e tutti i suggerimenti sono incerti."},"note.unsure":"Neve, brina o nebbia sui pannelli? Finché l'impianto resta così al di sotto delle attese, tutti i suggerimenti sono incerti.","note.sun":"«Sole»: quanta parte del fabbisogno energetico dell'apparecchio copre il surplus previsto.","list.and":"{a} e {b}","card.name":"Previsioni solari","card.desc":"Resa solare dei prossimi giorni e il momento migliore per lavatrice & co."},
  "fr":{"title":"Prévisions solaires","msg.loading":"Chargement des prévisions…","msg.error":"Impossible de charger les données.","msg.no_prefs":"Le tableau de bord Énergie de Home Assistant est encore vide. Cette carte y lit la production de l'installation photovoltaïque.","msg.open_energy":"Ouvrir les réglages énergie","msg.none":"Aucune prévision disponible.","day.today":"Aujourd'hui","day.tomorrow":"Demain","day.today_in":"aujourd'hui","day.tomorrow_in":"demain","bar.today":"Auj.","bar.tomorrow":"Demain","detail.rel":"{day}, {date}","app.washer":"Lave-linge","app.dryer":"Sèche-linge","app.default":"Appareil","src.forecast":"Prévision","src.compare":"Comparaison","src.string":"String {n}","src.plane":"Pan {n}","sub.corrected":"avec correction d'après vos propres mesures","tip.none":{"one":"presque pas de surplus solaire sur {n} jour de prévision","other":"presque pas de surplus solaire dans les {n} prochains jours"},"tip.after":"ensuite {from}–{to}","tip.good":"{day} {from}–{to}","tip.likely":"au mieux {day} {from}–{to}","tip.likely_unsure":"au mieux {day} {from}–{to} (incertain)","tip.badge":"≈ {p} % soleil","tip.title":"{name} : env. {kw} kW pendant {h} h","bar.aria":"{day} : environ {kwh}","bar.aria_na":"{day} : aucune donnée","lg.pv":"puissance solaire attendue","lg.base":"consommation de base (typique)","lg.surplus":"surplus","lg.actual":"mesuré aujourd'hui","lg.mark":"{forecast} (barres : {compare})","tt.pv":"solaire attendu","tt.base":"consommation de base","tt.surplus":"surplus","tt.actual":"mesuré","note.cal":"Correction d'après les {n} derniers jours : {list}{skipped}.","note.cal_skipped":{"one":" ({n} jour avec neige ou panne non compté)","other":" ({n} jours avec neige ou panne non comptés)"},"note.few_days":"Pas encore assez de jours de mesure pour une correction – les valeurs sont les prévisions brutes.","note.raw":"Prévisions brutes sans correction (pour une correction, indiquez forecast_today_entities ou compare.today_entity).","note.y_bad":"Hier seulement {act} au lieu des {exp} attendus.","note.today_weak":"Aujourd'hui jusqu'ici {act} au lieu des {exp} attendus.","note.snow_today":{"one":"{names} ne produit presque rien aujourd'hui ({share} au lieu des {usual} habituels de la production) – probablement de la neige. Tant qu'elle reste, il manque à peu près cette part et tous les conseils sont incertains.","other":"{names} ne produisent presque rien aujourd'hui ({share} au lieu des {usual} habituels de la production) – probablement de la neige. Tant qu'elle reste, il manque à peu près cette part et tous les conseils sont incertains."},"note.snow_yesterday":{"one":"{names} n'a presque rien produit hier ({share} au lieu des {usual} habituels de la production) – probablement de la neige. Tant qu'elle reste, il manque à peu près cette part et tous les conseils sont incertains.","other":"{names} n'ont presque rien produit hier ({share} au lieu des {usual} habituels de la production) – probablement de la neige. Tant qu'elle reste, il manque à peu près cette part et tous les conseils sont incertains."},"note.unsure":"Neige, givre ou brouillard sur les panneaux ? Tant que l'installation reste aussi loin des attentes, tous les conseils sont incertains.","note.sun":"« Soleil » : part des besoins en énergie de l'appareil couverte par le surplus attendu.","list.and":"{a} et {b}","card.name":"Prévisions solaires","card.desc":"Production solaire des prochains jours et le meilleur moment pour le lave-linge & co."},
  "es":{"title":"Previsión solar","msg.loading":"Cargando previsión…","msg.error":"No se han podido cargar los datos.","msg.no_prefs":"El panel de Energía de Home Assistant todavía está vacío. Esta tarjeta lee de él lo que produce la instalación fotovoltaica.","msg.open_energy":"Abrir los ajustes de energía","msg.none":"No hay previsión disponible.","day.today":"Hoy","day.tomorrow":"Mañana","day.today_in":"hoy","day.tomorrow_in":"mañana","bar.today":"Hoy","bar.tomorrow":"Mañana","detail.rel":"{day}, {date}","app.washer":"Lavadora","app.dryer":"Secadora","app.default":"Aparato","src.forecast":"Previsión","src.compare":"Comparación","src.string":"String {n}","src.plane":"Superficie {n}","sub.corrected":"con corrección según tus propias mediciones","tip.none":{"one":"apenas excedente solar en el próximo {n} día","other":"apenas excedente solar en los próximos {n} días"},"tip.after":"después {from}–{to}","tip.good":"{day} {from}–{to}","tip.likely":"si acaso {day} {from}–{to}","tip.likely_unsure":"si acaso {day} {from}–{to} (incierto)","tip.badge":"≈ {p} % sol","tip.title":"{name}: aprox. {kw} kW durante {h} h","bar.aria":"{day}: unos {kwh}","bar.aria_na":"{day}: sin datos","lg.pv":"potencia solar prevista","lg.base":"consumo base (típico)","lg.surplus":"excedente","lg.actual":"medido hoy","lg.mark":"{forecast} (barras: {compare})","tt.pv":"solar previsto","tt.base":"consumo base","tt.surplus":"excedente","tt.actual":"medido","note.cal":"Corrección según los últimos {n} días: {list}{skipped}.","note.cal_skipped":{"one":" (sin contar {n} día con nieve o fallo)","other":" (sin contar {n} días con nieve o fallos)"},"note.few_days":"Aún hay pocos días medidos para una corrección – los valores son las previsiones sin corregir.","note.raw":"Previsiones sin corregir (para una corrección, indica forecast_today_entities o compare.today_entity).","note.y_bad":"Ayer solo {act} en lugar de los {exp} previstos.","note.today_weak":"Hoy, hasta ahora, {act} en lugar de los {exp} previstos.","note.snow_today":{"one":"{names} apenas produce hoy ({share} en lugar del {usual} habitual de la producción) – probablemente nieve. Mientras siga ahí, falta aproximadamente esa parte y todos los consejos son inciertos.","other":"{names} apenas producen hoy ({share} en lugar del {usual} habitual de la producción) – probablemente nieve. Mientras siga ahí, falta aproximadamente esa parte y todos los consejos son inciertos."},"note.snow_yesterday":{"one":"{names} apenas produjo ayer ({share} en lugar del {usual} habitual de la producción) – probablemente nieve. Mientras siga ahí, falta aproximadamente esa parte y todos los consejos son inciertos.","other":"{names} apenas produjeron ayer ({share} en lugar del {usual} habitual de la producción) – probablemente nieve. Mientras siga ahí, falta aproximadamente esa parte y todos los consejos son inciertos."},"note.unsure":"¿Nieve, escarcha o niebla en los paneles? Mientras la instalación siga tan por debajo de lo esperado, todos los consejos son inciertos.","note.sun":"«Sol»: cuánto de la demanda de energía del aparato cubre el excedente previsto.","list.and":"{a} y {b}","card.name":"Previsión solar","card.desc":"Rendimiento solar de los próximos días y el mejor momento para la lavadora y compañía"},
  "pt":{"title":"Previsão solar","msg.loading":"A carregar a previsão…","msg.error":"Não foi possível carregar os dados.","msg.no_prefs":"O painel Energia do Home Assistant ainda está vazio. Este cartão lê dele a produção da instalação fotovoltaica.","msg.open_energy":"Abrir as definições de energia","msg.none":"Nenhuma previsão disponível.","day.today":"Hoje","day.tomorrow":"Amanhã","day.today_in":"hoje","day.tomorrow_in":"amanhã","bar.today":"Hoje","bar.tomorrow":"Amanhã","detail.rel":"{day}, {date}","app.washer":"Lava-roupa","app.dryer":"Seca-roupa","app.default":"Aparelho","src.forecast":"Previsão","src.compare":"Comparação","src.string":"String {n}","src.plane":"Superfície {n}","sub.corrected":"com correção segundo as suas medições","tip.none":{"one":"quase nenhum excedente solar no próximo {n} dia","other":"quase nenhum excedente solar nos próximos {n} dias"},"tip.after":"depois {from}–{to}","tip.good":"{day} {from}–{to}","tip.likely":"quando muito {day} {from}–{to}","tip.likely_unsure":"quando muito {day} {from}–{to} (incerto)","tip.badge":"≈ {p} % sol","tip.title":"{name}: aprox. {kw} kW durante {h} h","bar.aria":"{day}: cerca de {kwh}","bar.aria_na":"{day}: sem dados","lg.pv":"potência solar prevista","lg.base":"consumo de base (típico)","lg.surplus":"excedente","lg.actual":"medido hoje","lg.mark":"{forecast} (barras: {compare})","tt.pv":"solar previsto","tt.base":"consumo de base","tt.surplus":"excedente","tt.actual":"medido","note.cal":"Correção com base nos últimos {n} dias: {list}{skipped}.","note.cal_skipped":{"one":" (sem contar {n} dia com neve ou falha)","other":" (sem contar {n} dias com neve ou falhas)"},"note.few_days":"Ainda há poucos dias medidos para uma correção – os valores são as previsões em bruto.","note.raw":"Previsões em bruto sem correção (para uma correção, indique forecast_today_entities ou compare.today_entity).","note.y_bad":"Ontem apenas {act} em vez dos {exp} previstos.","note.today_weak":"Hoje, até agora, {act} em vez dos {exp} previstos.","note.snow_today":{"one":"{names} quase não produz hoje ({share} em vez dos habituais {usual} da produção) – provavelmente neve. Enquanto se mantiver, falta aproximadamente esta parte e todas as sugestões são incertas.","other":"{names} quase não produzem hoje ({share} em vez dos habituais {usual} da produção) – provavelmente neve. Enquanto se mantiver, falta aproximadamente esta parte e todas as sugestões são incertas."},"note.snow_yesterday":{"one":"{names} quase não produziu ontem ({share} em vez dos habituais {usual} da produção) – provavelmente neve. Enquanto se mantiver, falta aproximadamente esta parte e todas as sugestões são incertas.","other":"{names} quase não produziram ontem ({share} em vez dos habituais {usual} da produção) – provavelmente neve. Enquanto se mantiver, falta aproximadamente esta parte e todas as sugestões são incertas."},"note.unsure":"Neve, geada ou nevoeiro nos painéis? Enquanto a instalação ficar tão abaixo do esperado, todas as sugestões são incertas.","note.sun":"«Sol»: quanto das necessidades de energia do aparelho o excedente previsto cobre.","list.and":"{a} e {b}","card.name":"Previsão solar","card.desc":"Produção solar dos próximos dias e a melhor hora para a máquina de lavar & cia."},
  "cs":{"title":"Solární výhled","msg.loading":"Načítání předpovědi…","msg.error":"Data se nepodařilo načíst.","msg.no_prefs":"Energetický panel Home Assistantu je zatím prázdný. Tato karta z něj čte výrobu fotovoltaiky.","msg.open_energy":"Otevřít nastavení energie","msg.none":"Předpověď není k dispozici.","day.today":"Dnes","day.tomorrow":"Zítra","day.today_in":"dnes","day.tomorrow_in":"zítra","bar.today":"Dnes","bar.tomorrow":"Zítra","detail.rel":"{day}, {date}","app.washer":"Pračka","app.dryer":"Sušička","app.default":"Spotřebič","src.forecast":"Předpověď","src.compare":"Srovnání","src.string":"String {n}","src.plane":"Plocha {n}","sub.corrected":"korigováno podle vlastních měření","tip.none":{"one":"v příštím {n} dni téměř žádný solární přebytek","few":"v příštích {n} dnech téměř žádný solární přebytek","many":"v příštích {n} dnech téměř žádný solární přebytek","other":"v příštích {n} dnech téměř žádný solární přebytek"},"tip.after":"poté {from}–{to}","tip.good":"{day} {from}–{to}","tip.likely":"případně {day} {from}–{to}","tip.likely_unsure":"případně {day} {from}–{to} (nejisté)","tip.badge":"≈ {p} % slunce","tip.title":"{name}: cca {kw} kW po dobu {h} h","bar.aria":"{day}: přibližně {kwh}","bar.aria_na":"{day}: bez údajů","lg.pv":"očekávaný solární výkon","lg.base":"základní spotřeba (typická)","lg.surplus":"přebytek","lg.actual":"dnes naměřeno","lg.mark":"{forecast} (sloupce: {compare})","tt.pv":"očekávané slunce","tt.base":"základní spotřeba","tt.surplus":"přebytek","tt.actual":"naměřeno","note.cal":"Korekce z posledních {n} dnů: {list}{skipped}.","note.cal_skipped":{"one":" ({n} den se sněhem nebo výpadkem nebyl započítán)","few":" ({n} dny se sněhem nebo výpadkem nebyly započítány)","many":" ({n} dne se sněhem nebo výpadkem nebylo započítáno)","other":" ({n} dní se sněhem nebo výpadkem nebylo započítáno)"},"note.few_days":"Zatím příliš málo dní měření pro korekci – hodnoty jsou surové předpovědi.","note.raw":"Surové předpovědi bez korekce (pro korekci zadejte forecast_today_entities nebo compare.today_entity).","note.y_bad":"Včera jen {act} místo očekávaných {exp}.","note.today_weak":"Dnes zatím {act} místo očekávaných {exp}.","note.snow_today":{"one":"{names} dnes téměř nic nedodává ({share} místo obvyklých {usual} výroby) – nejspíš sníh. Dokud leží, chybí přibližně tento podíl a všechny tipy jsou nejisté.","few":"{names} dnes téměř nic nedodávají ({share} místo obvyklých {usual} výroby) – nejspíš sníh. Dokud leží, chybí přibližně tento podíl a všechny tipy jsou nejisté.","many":"{names} dnes téměř nic nedodávají ({share} místo obvyklých {usual} výroby) – nejspíš sníh. Dokud leží, chybí přibližně tento podíl a všechny tipy jsou nejisté.","other":"{names} dnes téměř nic nedodávají ({share} místo obvyklých {usual} výroby) – nejspíš sníh. Dokud leží, chybí přibližně tento podíl a všechny tipy jsou nejisté."},"note.snow_yesterday":{"one":"{names}: včera téměř bez výkonu ({share} místo obvyklých {usual} výroby) – nejspíš sníh. Dokud leží, chybí přibližně tento podíl a všechny tipy jsou nejisté.","few":"{names}: včera téměř bez výkonu ({share} místo obvyklých {usual} výroby) – nejspíš sníh. Dokud leží, chybí přibližně tento podíl a všechny tipy jsou nejisté.","many":"{names}: včera téměř bez výkonu ({share} místo obvyklých {usual} výroby) – nejspíš sníh. Dokud leží, chybí přibližně tento podíl a všechny tipy jsou nejisté.","other":"{names}: včera téměř bez výkonu ({share} místo obvyklých {usual} výroby) – nejspíš sníh. Dokud leží, chybí přibližně tento podíl a všechny tipy jsou nejisté."},"note.unsure":"Sníh, jinovatka nebo mlha na panelech? Dokud je elektrárna tolik pod očekáváním, jsou všechny tipy nejisté.","note.sun":"„Slunce“: kolik z potřeby energie spotřebiče pokryje očekávaný přebytek.","list.and":"{a} a {b}","card.name":"Solární výhled","card.desc":"Solární výnos na další dny a nejlepší čas pro pračku a spol."},
  "pl":{"title":"Prognoza słoneczna","msg.loading":"Ładowanie prognozy…","msg.error":"Nie udało się wczytać danych.","msg.no_prefs":"Panel Energia w Home Assistant jest jeszcze pusty. Ta karta odczytuje z niego produkcję instalacji fotowoltaicznej.","msg.open_energy":"Otwórz ustawienia energii","msg.none":"Brak dostępnej prognozy.","day.today":"Dziś","day.tomorrow":"Jutro","day.today_in":"dziś","day.tomorrow_in":"jutro","bar.today":"Dziś","bar.tomorrow":"Jutro","detail.rel":"{day}, {date}","app.washer":"Pralka","app.dryer":"Suszarka","app.default":"Urządzenie","src.forecast":"Prognoza","src.compare":"Porównanie","src.string":"String {n}","src.plane":"Połać {n}","sub.corrected":"skorygowano według własnych pomiarów","tip.none":{"one":"w ciągu najbliższego {n} dnia prawie brak nadwyżki słonecznej","few":"w ciągu najbliższych {n} dni prawie brak nadwyżki słonecznej","many":"w ciągu najbliższych {n} dni prawie brak nadwyżki słonecznej","other":"w ciągu najbliższych {n} dnia prawie brak nadwyżki słonecznej"},"tip.after":"potem {from}–{to}","tip.good":"{day} {from}–{to}","tip.likely":"ewentualnie {day} {from}–{to}","tip.likely_unsure":"ewentualnie {day} {from}–{to} (niepewne)","tip.badge":"≈ {p} % słońca","tip.title":"{name}: ok. {kw} kW przez {h} h","bar.aria":"{day}: około {kwh}","bar.aria_na":"{day}: brak danych","lg.pv":"oczekiwana moc słoneczna","lg.base":"zużycie podstawowe (typowe)","lg.surplus":"nadwyżka","lg.actual":"zmierzone dziś","lg.mark":"{forecast} (słupki: {compare})","tt.pv":"oczekiwane słońce","tt.base":"zużycie podstawowe","tt.surplus":"nadwyżka","tt.actual":"zmierzone","note.cal":"Korekta z ostatnich {n} dni: {list}{skipped}.","note.cal_skipped":{"one":" ({n} dzień ze śniegiem lub awarią nie został uwzględniony)","few":" ({n} dni ze śniegiem lub awarią nie zostały uwzględnione)","many":" ({n} dni ze śniegiem lub awarią nie zostało uwzględnionych)","other":" ({n} dnia ze śniegiem lub awarią nie uwzględniono)"},"note.few_days":"Jeszcze za mało dni pomiarowych do korekty – wartości to surowe prognozy.","note.raw":"Surowe prognozy bez korekty (aby włączyć korektę, podaj forecast_today_entities lub compare.today_entity).","note.y_bad":"Wczoraj tylko {act} zamiast oczekiwanych {exp}.","note.today_weak":"Dziś jak dotąd {act} zamiast oczekiwanych {exp}.","note.snow_today":{"one":"{names} dziś prawie nic nie dostarcza ({share} zamiast zwykłych {usual} produkcji) – prawdopodobnie śnieg. Dopóki leży, brakuje mniej więcej tego udziału, a wszystkie wskazówki są niepewne.","few":"{names} dziś prawie nic nie dostarczają ({share} zamiast zwykłych {usual} produkcji) – prawdopodobnie śnieg. Dopóki leży, brakuje mniej więcej tego udziału, a wszystkie wskazówki są niepewne.","many":"{names} dziś prawie nic nie dostarczają ({share} zamiast zwykłych {usual} produkcji) – prawdopodobnie śnieg. Dopóki leży, brakuje mniej więcej tego udziału, a wszystkie wskazówki są niepewne.","other":"{names} dziś prawie nic nie dostarczają ({share} zamiast zwykłych {usual} produkcji) – prawdopodobnie śnieg. Dopóki leży, brakuje mniej więcej tego udziału, a wszystkie wskazówki są niepewne."},"note.snow_yesterday":{"one":"{names}: wczoraj prawie bez uzysku ({share} zamiast zwykłych {usual} produkcji) – prawdopodobnie śnieg. Dopóki leży, brakuje mniej więcej tego udziału, a wszystkie wskazówki są niepewne.","few":"{names}: wczoraj prawie bez uzysku ({share} zamiast zwykłych {usual} produkcji) – prawdopodobnie śnieg. Dopóki leży, brakuje mniej więcej tego udziału, a wszystkie wskazówki są niepewne.","many":"{names}: wczoraj prawie bez uzysku ({share} zamiast zwykłych {usual} produkcji) – prawdopodobnie śnieg. Dopóki leży, brakuje mniej więcej tego udziału, a wszystkie wskazówki są niepewne.","other":"{names}: wczoraj prawie bez uzysku ({share} zamiast zwykłych {usual} produkcji) – prawdopodobnie śnieg. Dopóki leży, brakuje mniej więcej tego udziału, a wszystkie wskazówki są niepewne."},"note.unsure":"Śnieg, szron lub mgła na panelach? Dopóki instalacja pozostaje tak daleko poniżej oczekiwań, wszystkie wskazówki są niepewne.","note.sun":"„% słońca”: tyle zapotrzebowania urządzenia na energię pokrywa oczekiwana nadwyżka.","list.and":"{a} i {b}","card.name":"Prognoza słoneczna","card.desc":"Uzysk słoneczny na najbliższe dni i najlepsza pora na pralkę i spółkę"},
  "sl":{"title":"Sončna napoved","msg.loading":"Nalaganje napovedi…","msg.error":"Podatkov ni bilo mogoče naložiti.","msg.no_prefs":"Nadzorna plošča Energija v Home Assistantu je še prazna. Ta kartica iz nje bere proizvodnjo sončne elektrarne.","msg.open_energy":"Odpri nastavitve energije","msg.none":"Napoved ni na voljo.","day.today":"Danes","day.tomorrow":"Jutri","day.today_in":"danes","day.tomorrow_in":"jutri","bar.today":"Danes","bar.tomorrow":"Jutri","detail.rel":"{day}, {date}","app.washer":"Pralni stroj","app.dryer":"Sušilni stroj","app.default":"Naprava","src.forecast":"Napoved","src.compare":"Primerjava","src.string":"Niz {n}","src.plane":"Ploskev {n}","sub.corrected":"popravljeno po lastnih meritvah","tip.none":{"one":"v naslednjem {n} dnevu skoraj ni sončnega presežka","two":"v naslednjih {n} dneh skoraj ni sončnega presežka","few":"v naslednjih {n} dneh skoraj ni sončnega presežka","other":"v naslednjih {n} dneh skoraj ni sončnega presežka"},"tip.after":"nato {from}–{to}","tip.good":"{day} {from}–{to}","tip.likely":"še najbolje {day} {from}–{to}","tip.likely_unsure":"še najbolje {day} {from}–{to} (negotovo)","tip.badge":"≈ {p} % sonca","tip.title":"{name}: pribl. {kw} kW za {h} h","bar.aria":"{day}: približno {kwh}","bar.aria_na":"{day}: ni podatkov","lg.pv":"pričakovana sončna moč","lg.base":"osnovna poraba (tipična)","lg.surplus":"presežek","lg.actual":"danes izmerjeno","lg.mark":"{forecast} (stolpci: {compare})","tt.pv":"pričakovano sonce","tt.base":"osnovna poraba","tt.surplus":"presežek","tt.actual":"izmerjeno","note.cal":"Popravek iz zadnjih {n} dni: {list}{skipped}.","note.cal_skipped":{"one":" ({n} dan s snegom ali izpadom ni upoštevan)","two":" ({n} dneva s snegom ali izpadom nista upoštevana)","few":" ({n} dnevi s snegom ali izpadom niso upoštevani)","other":" ({n} dni s snegom ali izpadom ni upoštevanih)"},"note.few_days":"Še premalo merilnih dni za popravek – vrednosti so neobdelane napovedi.","note.raw":"Neobdelane napovedi brez popravka (za popravek navedite forecast_today_entities ali compare.today_entity).","note.y_bad":"Včeraj le {act} namesto pričakovanih {exp}.","note.today_weak":"Danes doslej {act} namesto pričakovanih {exp}.","note.snow_today":{"one":"{names} danes skoraj nič ne proizvaja ({share} namesto običajnih {usual} proizvodnje) – verjetno sneg. Dokler leži, manjka približno ta delež in vsi nasveti so negotovi.","two":"{names} danes skoraj nič ne proizvajata ({share} namesto običajnih {usual} proizvodnje) – verjetno sneg. Dokler leži, manjka približno ta delež in vsi nasveti so negotovi.","few":"{names} danes skoraj nič ne proizvajajo ({share} namesto običajnih {usual} proizvodnje) – verjetno sneg. Dokler leži, manjka približno ta delež in vsi nasveti so negotovi.","other":"{names} danes skoraj nič ne proizvajajo ({share} namesto običajnih {usual} proizvodnje) – verjetno sneg. Dokler leži, manjka približno ta delež in vsi nasveti so negotovi."},"note.snow_yesterday":{"one":"{names}: včeraj skoraj brez donosa ({share} namesto običajnih {usual} proizvodnje) – verjetno sneg. Dokler leži, manjka približno ta delež in vsi nasveti so negotovi.","two":"{names}: včeraj skoraj brez donosa ({share} namesto običajnih {usual} proizvodnje) – verjetno sneg. Dokler leži, manjka približno ta delež in vsi nasveti so negotovi.","few":"{names}: včeraj skoraj brez donosa ({share} namesto običajnih {usual} proizvodnje) – verjetno sneg. Dokler leži, manjka približno ta delež in vsi nasveti so negotovi.","other":"{names}: včeraj skoraj brez donosa ({share} namesto običajnih {usual} proizvodnje) – verjetno sneg. Dokler leži, manjka približno ta delež in vsi nasveti so negotovi."},"note.unsure":"Sneg, slana ali megla na modulih? Dokler je elektrarna tako daleč pod pričakovanji, so vsi nasveti negotovi.","note.sun":"„% sonca“: toliko porabe energije naprave pokrije pričakovani presežek.","list.and":"{a} in {b}","card.name":"Sončna napoved","card.desc":"Sončni izkoristek za naslednje dni in najboljši čas za pralni stroj in podobno"},
  "hr":{"title":"Sunčana prognoza","msg.loading":"Učitavanje prognoze…","msg.error":"Podatke nije bilo moguće učitati.","msg.no_prefs":"Nadzorna ploča Energija u Home Assistantu još je prazna. Ova kartica iz nje čita proizvodnju fotonaponske elektrane.","msg.open_energy":"Otvori postavke energije","msg.none":"Prognoza nije dostupna.","day.today":"Danas","day.tomorrow":"Sutra","day.today_in":"danas","day.tomorrow_in":"sutra","bar.today":"Danas","bar.tomorrow":"Sutra","detail.rel":"{day}, {date}","app.washer":"Perilica","app.dryer":"Sušilica","app.default":"Uređaj","src.forecast":"Prognoza","src.compare":"Usporedba","src.string":"String {n}","src.plane":"Ploha {n}","sub.corrected":"korigirano prema vlastitim mjerenjima","tip.none":{"one":"gotovo nema sunčanog viška za sljedeći {n} dan","few":"gotovo nema sunčanog viška za sljedeća {n} dana","other":"gotovo nema sunčanog viška za sljedećih {n} dana"},"tip.after":"zatim {from}–{to}","tip.good":"{day} {from}–{to}","tip.likely":"eventualno {day} {from}–{to}","tip.likely_unsure":"eventualno {day} {from}–{to} (nesigurno)","tip.badge":"≈ {p} % sunca","tip.title":"{name}: oko {kw} kW tijekom {h} h","bar.aria":"{day}: oko {kwh}","bar.aria_na":"{day}: nema podataka","lg.pv":"očekivana sunčana snaga","lg.base":"osnovna potrošnja (tipična)","lg.surplus":"višak","lg.actual":"danas izmjereno","lg.mark":"{forecast} (stupci: {compare})","tt.pv":"očekivano sunce","tt.base":"osnovna potrošnja","tt.surplus":"višak","tt.actual":"izmjereno","note.cal":"Korekcija iz posljednjih {n} dana: {list}{skipped}.","note.cal_skipped":{"one":" ({n} dan sa snijegom ili ispadom nije uračunat)","few":" ({n} dana sa snijegom ili ispadom nisu uračunata)","other":" ({n} dana sa snijegom ili ispadom nije uračunato)"},"note.few_days":"Još premalo dana mjerenja za korekciju – vrijednosti su sirove prognoze.","note.raw":"Sirove prognoze bez korekcije (za korekciju navedite forecast_today_entities ili compare.today_entity).","note.y_bad":"Jučer samo {act} umjesto očekivanih {exp}.","note.today_weak":"Danas zasad {act} umjesto očekivanih {exp}.","note.snow_today":{"one":"{names} danas gotovo ništa ne proizvodi ({share} umjesto uobičajenih {usual} proizvodnje) – vjerojatno snijeg. Dok leži, nedostaje otprilike taj udio i svi su savjeti nesigurni.","few":"{names} danas gotovo ništa ne proizvode ({share} umjesto uobičajenih {usual} proizvodnje) – vjerojatno snijeg. Dok leži, nedostaje otprilike taj udio i svi su savjeti nesigurni.","other":"{names} danas gotovo ništa ne proizvode ({share} umjesto uobičajenih {usual} proizvodnje) – vjerojatno snijeg. Dok leži, nedostaje otprilike taj udio i svi su savjeti nesigurni."},"note.snow_yesterday":{"one":"{names}: jučer gotovo bez prinosa ({share} umjesto uobičajenih {usual} proizvodnje) – vjerojatno snijeg. Dok leži, nedostaje otprilike taj udio i svi su savjeti nesigurni.","few":"{names}: jučer gotovo bez prinosa ({share} umjesto uobičajenih {usual} proizvodnje) – vjerojatno snijeg. Dok leži, nedostaje otprilike taj udio i svi su savjeti nesigurni.","other":"{names}: jučer gotovo bez prinosa ({share} umjesto uobičajenih {usual} proizvodnje) – vjerojatno snijeg. Dok leži, nedostaje otprilike taj udio i svi su savjeti nesigurni."},"note.unsure":"Snijeg, inje ili magla na panelima? Dok je elektrana toliko ispod očekivanja, svi su savjeti nesigurni.","note.sun":"„% sunca”: toliko potrebe uređaja za energijom pokriva očekivani višak.","list.and":"{a} i {b}","card.name":"Sunčana prognoza","card.desc":"Solarni prinos sljedećih dana i najbolje vrijeme za perilicu i slično"},
  "sk":{"title":"Solárny výhľad","msg.loading":"Načítava sa predpoveď…","msg.error":"Údaje sa nepodarilo načítať.","msg.no_prefs":"Energetický panel Home Assistanta je zatiaľ prázdny. Táto karta z neho číta výrobu fotovoltiky.","msg.open_energy":"Otvoriť nastavenia energie","msg.none":"Predpoveď nie je k dispozícii.","day.today":"Dnes","day.tomorrow":"Zajtra","day.today_in":"dnes","day.tomorrow_in":"zajtra","bar.today":"Dnes","bar.tomorrow":"Zajtra","detail.rel":"{day}, {date}","app.washer":"Práčka","app.dryer":"Sušička","app.default":"Spotrebič","src.forecast":"Predpoveď","src.compare":"Porovnanie","src.string":"String {n}","src.plane":"Plocha {n}","sub.corrected":"korigované podľa vlastných meraní","tip.none":{"one":"v nasledujúcom {n} dni takmer žiadny solárny prebytok","few":"v nasledujúcich {n} dňoch takmer žiadny solárny prebytok","many":"v nasledujúcich {n} dňoch takmer žiadny solárny prebytok","other":"v nasledujúcich {n} dňoch takmer žiadny solárny prebytok"},"tip.after":"potom {from}–{to}","tip.good":"{day} {from}–{to}","tip.likely":"prípadne {day} {from}–{to}","tip.likely_unsure":"prípadne {day} {from}–{to} (neisté)","tip.badge":"≈ {p} % slnka","tip.title":"{name}: cca {kw} kW počas {h} h","bar.aria":"{day}: približne {kwh}","bar.aria_na":"{day}: bez údajov","lg.pv":"očakávaný solárny výkon","lg.base":"základná spotreba (typická)","lg.surplus":"prebytok","lg.actual":"dnes namerané","lg.mark":"{forecast} (stĺpce: {compare})","tt.pv":"očakávané slnko","tt.base":"základná spotreba","tt.surplus":"prebytok","tt.actual":"namerané","note.cal":"Korekcia z posledných {n} dní: {list}{skipped}.","note.cal_skipped":{"one":" ({n} deň so snehom alebo výpadkom sa nezapočítal)","few":" ({n} dni so snehom alebo výpadkom sa nezapočítali)","many":" ({n} dňa so snehom alebo výpadkom sa nezapočítalo)","other":" ({n} dní so snehom alebo výpadkom sa nezapočítalo)"},"note.few_days":"Zatiaľ príliš málo dní merania na korekciu – hodnoty sú surové predpovede.","note.raw":"Surové predpovede bez korekcie (na korekciu zadajte forecast_today_entities alebo compare.today_entity).","note.y_bad":"Včera len {act} namiesto očakávaných {exp}.","note.today_weak":"Dnes zatiaľ {act} namiesto očakávaných {exp}.","note.snow_today":{"one":"{names} dnes takmer nič nedodáva ({share} namiesto obvyklých {usual} výroby) – pravdepodobne sneh. Kým leží, chýba približne tento podiel a všetky tipy sú neisté.","few":"{names} dnes takmer nič nedodávajú ({share} namiesto obvyklých {usual} výroby) – pravdepodobne sneh. Kým leží, chýba približne tento podiel a všetky tipy sú neisté.","many":"{names} dnes takmer nič nedodávajú ({share} namiesto obvyklých {usual} výroby) – pravdepodobne sneh. Kým leží, chýba približne tento podiel a všetky tipy sú neisté.","other":"{names} dnes takmer nič nedodávajú ({share} namiesto obvyklých {usual} výroby) – pravdepodobne sneh. Kým leží, chýba približne tento podiel a všetky tipy sú neisté."},"note.snow_yesterday":{"one":"{names}: včera takmer bez výkonu ({share} namiesto obvyklých {usual} výroby) – pravdepodobne sneh. Kým leží, chýba približne tento podiel a všetky tipy sú neisté.","few":"{names}: včera takmer bez výkonu ({share} namiesto obvyklých {usual} výroby) – pravdepodobne sneh. Kým leží, chýba približne tento podiel a všetky tipy sú neisté.","many":"{names}: včera takmer bez výkonu ({share} namiesto obvyklých {usual} výroby) – pravdepodobne sneh. Kým leží, chýba približne tento podiel a všetky tipy sú neisté.","other":"{names}: včera takmer bez výkonu ({share} namiesto obvyklých {usual} výroby) – pravdepodobne sneh. Kým leží, chýba približne tento podiel a všetky tipy sú neisté."},"note.unsure":"Sneh, inovať alebo hmla na paneloch? Kým je elektráreň tak hlboko pod očakávaním, všetky tipy sú neisté.","note.sun":"„% slnka“: toľko z potreby energie spotrebiča pokryje očakávaný prebytok.","list.and":"{a} a {b}","card.name":"Solárny výhľad","card.desc":"Solárny výnos na ďalšie dni a najlepší čas pre práčku a spol."},
  "nl":{"title":"Zonneverwachting","msg.loading":"Voorspelling wordt geladen…","msg.error":"Gegevens konden niet worden geladen.","msg.no_prefs":"Het energiedashboard van Home Assistant is nog leeg. Deze kaart leest daaruit wat de zonnepanelen opwekken.","msg.open_energy":"Energie-instellingen openen","msg.none":"Geen voorspelling beschikbaar.","day.today":"Vandaag","day.tomorrow":"Morgen","day.today_in":"vandaag","day.tomorrow_in":"morgen","bar.today":"Vandaag","bar.tomorrow":"Morgen","detail.rel":"{day}, {date}","app.washer":"Wasmachine","app.dryer":"Droger","app.default":"Apparaat","src.forecast":"Voorspelling","src.compare":"Vergelijking","src.string":"String {n}","src.plane":"Dakvlak {n}","sub.corrected":"gecorrigeerd met eigen metingen","tip.none":{"one":"de komende {n} dag nauwelijks zonne-overschot","other":"de komende {n} dagen nauwelijks zonne-overschot"},"tip.after":"daarna {from}–{to}","tip.good":"{day} {from}–{to}","tip.likely":"nog het best {day} {from}–{to}","tip.likely_unsure":"nog het best {day} {from}–{to} (onzeker)","tip.badge":"≈ {p} % zon","tip.title":"{name}: ca. {kw} kW gedurende {h} h","bar.aria":"{day}: ongeveer {kwh}","bar.aria_na":"{day}: geen gegevens","lg.pv":"verwacht zonnevermogen","lg.base":"basisverbruik (typisch)","lg.surplus":"overschot","lg.actual":"vandaag gemeten","lg.mark":"{forecast} (balken: {compare})","tt.pv":"verwachte zon","tt.base":"basisverbruik","tt.surplus":"overschot","tt.actual":"gemeten","note.cal":"Correctie op basis van de laatste {n} dagen: {list}{skipped}.","note.cal_skipped":{"one":" ({n} dag met sneeuw of storing niet meegeteld)","other":" ({n} dagen met sneeuw of storing niet meegeteld)"},"note.few_days":"Nog te weinig meetdagen voor een correctie – de waarden zijn de ruwe voorspellingen.","note.raw":"Ruwe voorspellingen zonder correctie (geef voor een correctie forecast_today_entities of compare.today_entity op).","note.y_bad":"Gisteren slechts {act} in plaats van de verwachte {exp}.","note.today_weak":"Vandaag tot nu toe {act} in plaats van de verwachte {exp}.","note.snow_today":{"one":"{names} levert vandaag bijna niets ({share} in plaats van de gebruikelijke {usual} van de productie) – waarschijnlijk sneeuw. Zolang die blijft liggen, ontbreekt ongeveer dit aandeel en zijn alle tips onzeker.","other":"{names} leveren vandaag bijna niets ({share} in plaats van de gebruikelijke {usual} van de productie) – waarschijnlijk sneeuw. Zolang die blijft liggen, ontbreekt ongeveer dit aandeel en zijn alle tips onzeker."},"note.snow_yesterday":{"one":"{names} leverde gisteren bijna niets ({share} in plaats van de gebruikelijke {usual} van de productie) – waarschijnlijk sneeuw. Zolang die blijft liggen, ontbreekt ongeveer dit aandeel en zijn alle tips onzeker.","other":"{names} leverden gisteren bijna niets ({share} in plaats van de gebruikelijke {usual} van de productie) – waarschijnlijk sneeuw. Zolang die blijft liggen, ontbreekt ongeveer dit aandeel en zijn alle tips onzeker."},"note.unsure":"Sneeuw, rijp of mist op de panelen? Zolang de installatie zo ver onder de verwachting blijft, zijn alle tips onzeker.","note.sun":"“Zon”: zoveel van de energiebehoefte van het apparaat dekt het verwachte overschot.","list.and":"{a} en {b}","card.name":"Zonneverwachting","card.desc":"Zonne-opbrengst voor de komende dagen en het beste moment voor wasmachine & co."}
};
// I18N-END
// Sprache: Konfiguration `language` (auto = HA), sonst hass.locale.language; Grundsprache; unbekannt → en (B-202, vorher de); qps = Prüfsprache
function svLang(config, hass) {
  const want = String((config && config.language && config.language !== "auto" ? config.language
    : hass && ((hass.locale && hass.locale.language) || hass.language)) || "de").toLowerCase();
  const base = want.split(/[-_]/)[0];
  return base === "qps" ? "qps" : SV_I18N[base] ? base : "en";
}
function svT(lang, key, vars) {
  let v = (SV_I18N[lang] && SV_I18N[lang][key]) ?? SV_I18N.de[key];
  if (v == null) return key;
  if (typeof v === "object") {
    let cat = "other";
    try { cat = new Intl.PluralRules(lang === "qps" ? "de" : lang).select(Number(vars && vars.n)); } catch (e) { /* egal */ }
    v = v[cat] ?? v.other;
  }
  const s = String(v).replace(/\{(\w+)\}/g, (m, k) => (vars && vars[k] != null ? vars[k] : m));
  return lang === "qps" ? `⟦${s}⟧` : s;
}
// Anzeigename eines Geräts: eigener Name aus der Konfiguration, sonst der Name der Vorgabe (id) bzw. „Gerät“
function svAppName(lang, a) {
  return a.name || svT(lang, a.id && SV_I18N.de["app." + a.id] != null ? "app." + a.id : "app.default");
}

/* ---------- Datum in der HA-Zeitzone ---------- */
const svKey = (ms, tz) => new Intl.DateTimeFormat("en-CA", { timeZone: tz, year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date(ms));
function svOffsetMin(ms, tz) {
  const p = {};
  for (const x of new Intl.DateTimeFormat("en-US", { timeZone: tz, hourCycle: "h23", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit" }).formatToParts(new Date(ms))) p[x.type] = x.value;
  return (Date.UTC(+p.year, +p.month - 1, +p.day, +p.hour, +p.minute, +p.second) - ms) / 60000;
}
function svMidnight(key, tz) {
  const [y, m, d] = key.split("-").map(Number);
  const guess = Date.UTC(y, m - 1, d);
  let ms = guess - svOffsetMin(guess, tz) * 60000;
  ms = guess - svOffsetMin(ms, tz) * 60000;
  return ms;
}
function svAddDays(key, n) {
  const [y, m, d] = key.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d + n)).toISOString().slice(0, 10);
}
/* Wert einer Kurve [ms, W] zum Zeitpunkt ms, linear dazwischen, außerhalb 0 */
function svAt(pts, ms) {
  if (!pts || !pts.length || ms <= pts[0][0] || ms >= pts[pts.length - 1][0]) return 0;
  let lo = 0, hi = pts.length - 1;
  while (hi - lo > 1) { const m = (lo + hi) >> 1; if (pts[m][0] <= ms) lo = m; else hi = m; }
  const [t0, v0] = pts[lo], [t1, v1] = pts[hi];
  return t1 === t0 ? v0 : v0 + ((v1 - v0) * (ms - t0)) / (t1 - t0);
}
const svMedian = (a) => { if (!a.length) return null; const s = [...a].sort((x, y) => x - y), m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };

class SonnenVorschauCard extends HTMLElement {
  static getStubConfig() { return { appliances: SV_DEFAULT_APPLIANCES }; }

  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._data = null;
    this._loadedAt = 0;
    this._busy = false;
    this._sel = null;
  }

  setConfig(config) {
    const c = JSON.parse(JSON.stringify(config || {}));
    c.colors = { ...SV_COLORS, ...(c.colors || {}) };
    c.days = Math.max(2, Math.min(8, Number(c.days) || 8));
    c.calibration_days = Math.max(3, Math.min(30, Number(c.calibration_days) || 14));
    c.good_share = Number(c.good_share) || 0.8;
    c.appliances = (Array.isArray(c.appliances) && c.appliances.length ? c.appliances : SV_DEFAULT_APPLIANCES)
      .map((a) => ({ id: a.id || null, name: a.name || null, icon: a.icon || "", power_w: Math.max(50, Number(a.power_w) || 500), duration_h: Math.max(0.25, Number(a.duration_h) || 1), after: a.after || null }));
    this._config = c;
    this._data = null; this._idsCache = null; this._loadedAt = 0; this._sel = null;
    if (this._hass) this._lng = svLang(c, this._hass);
    this._build();
    if (this._hass) this._load();
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    this._tz = (hass.config && hass.config.time_zone) || Intl.DateTimeFormat().resolvedOptions().timeZone;
    this._lang = (hass.locale && hass.locale.language) || hass.language || "de"; // Zahlen/Uhrzeit im Format von HA
    // Sprache der Texte erst mit hass bekannt: bei Wechsel (auch beim ersten Mal) neu aufbauen
    const lng = svLang(this._config, hass);
    if (lng !== this._lng) { this._lng = lng; if (this._config) { this._lockH = 0; this._build(); } }
    if (first) this._load();
    else if (Date.now() - this._loadedAt > 15 * 60000) this._load(true);
  }
  _t(key, vars) { return svT(this._lng || "de", key, vars); }
  _aName(a) { return svAppName(this._lng || "de", a); }
  // Name eines Strings: aus string_names, sonst „String 1“ …
  _strName(i) {
    const N = this._data && this._data.names;
    return N && i < N.length ? N[i] || this._t("src.string", { n: i + 1 }) : this._t("src.plane", { n: i + 1 });
  }

  getCardSize() { return 6; }
  getGridOptions() { return { columns: 12, min_columns: 6, rows: "auto" }; }

  connectedCallback() {
    if (!this._ro) {
      this._ro = new ResizeObserver(() => {
        const w = this.clientWidth;
        if (!w) return;
        const narrow = w < 520;
        if (narrow !== this._narrow) { this._narrow = narrow; this._lockH = 0; this._render(); }
      });
      this._ro.observe(this);
    }
  }
  disconnectedCallback() { if (this._ro) { this._ro.disconnect(); this._ro = null; } }

  /* ---------- Formatierung ---------- */
  _n(v, d = 1) { return (v || 0).toLocaleString(this._lang, { minimumFractionDigits: d, maximumFractionDigits: d }); }
  _kwh(v) { return `${this._n(v, v >= 10 ? 0 : 1)} kWh`; }
  _time(ms) { return new Date(ms).toLocaleTimeString(this._lang, { hour: "2-digit", minute: "2-digit", timeZone: this._tz }); }
  // Wochentags-/Monatsnamen in der Sprache der Karte: Deutsch wie bisher über das Format von HA (z. B. de-AT „Jän.“),
  // andere Sprachen über Intl; passt die Kartensprache nicht zu HA, dann die Kartensprache selbst
  _dloc() {
    const l = this._lng === "qps" || !this._lng ? "de" : this._lng, h = String(this._lang || "de");
    return h.toLowerCase().split(/[-_]/)[0] === l ? h : l;
  }
  // long: true = im Satz („heute“), "bar" = kurze Beschriftung unter den Balken (leer = Wochentag)
  _dayName(key, long) {
    const today = svKey(Date.now(), this._tz);
    const d = new Date(key + "T12:00:00Z");
    if (long === "bar") {
      const k = key === today ? "bar.today" : key === svAddDays(today, 1) ? "bar.tomorrow" : null;
      const s = k ? this._t(k) : "";
      if (s) return s;
      long = false;
      if (k) return d.toLocaleDateString(this._dloc(), { weekday: "short", timeZone: "UTC" });
    }
    if (key === today) return this._t(long ? "day.today_in" : "day.today");
    if (key === svAddDays(today, 1)) return this._t(long ? "day.tomorrow_in" : "day.tomorrow");
    return d.toLocaleDateString(this._dloc(), long ? { weekday: "long", day: "numeric", month: "numeric", timeZone: "UTC" } : { weekday: "short", timeZone: "UTC" });
  }
  _esc(s) { return String(s).replace(/[&<>"]/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[ch]); }

  /* ---------- Daten ---------- */
  async _ids() {
    if (this._idsCache && !this._idsCache.none) return this._idsCache; // noch leer: beim nächsten Laden wieder fragen
    // Wer das Energie-Dashboard nie eingerichtet hat, bekommt von Home Assistant einen Fehler statt einer leeren Liste (B-258)
    const prefs = await this._hass.callWS({ type: "energy/get_prefs" }).catch((e) => { if (e && e.code === "not_found") return {}; throw e; });
    const ids = { pv: [], imp: [], exp: [], bin: [], bout: [], fc: [] };
    for (const s of prefs.energy_sources || []) {
      if (s.type === "solar") { ids.pv.push(s.stat_energy_from); (s.config_entry_solar_forecast || []).forEach((f) => { if (!ids.fc.includes(f)) ids.fc.push(f); }); }
      if (s.type === "battery") { ids.bout.push(s.stat_energy_from); ids.bin.push(s.stat_energy_to); }
      if (s.type === "grid") {
        if (s.stat_energy_from) ids.imp.push(s.stat_energy_from);
        if (s.stat_energy_to) ids.exp.push(s.stat_energy_to);
        (s.flow_from || []).forEach((f) => ids.imp.push(f.stat_energy_from));
        (s.flow_to || []).forEach((f) => ids.exp.push(f.stat_energy_to));
      }
    }
    ids.none = !(prefs.energy_sources || []).length;
    this._idsCache = ids;
    return ids;
  }
  // Energie-Dashboard noch leer: sagen, was fehlt, und Administratoren hinführen. /config/energy gibt es in jeder Fassung,
  // der Menüweg dorthin hat sich geändert (B-258)
  _noPrefs() {
    const u = this._hass && this._hass.user;
    return `<div class="msg">${this._esc(this._t("msg.no_prefs"))}${!u || u.is_admin ? `<br><a class="elink" href="/config/energy">${this._esc(this._t("msg.open_energy"))}</a>` : ""}</div>`;
  }

  async _load(quiet) {
    if (this._busy || !this._hass) return;
    this._busy = true;
    if (!quiet && !this._data) this._render();
    const c = this._config, tz = this._tz, ws = (cmd) => this._hass.callWS(cmd);
    const iso = (ms) => new Date(ms).toISOString();
    try {
      const ids = await this._ids();
      const now = Date.now(), today = svKey(now, tz), todayStart = svMidnight(today, tz);
      const calStart = svMidnight(svAddDays(today, -c.calibration_days), tz);
      const stat = (list, period, start, end) => list.length ? ws({ type: "recorder/statistics_during_period", start_time: iso(start), ...(end ? { end_time: iso(end) } : {}), period, statistic_ids: list, types: ["change"], units: { energy: "kWh" } }) : Promise.resolve({});

      // 1) Prognose aus den Energie-Einstellungen
      let fs = null;
      if (ids.fc.length && c.forecast !== false) {
        try { fs = this._fsBuild(await ws({ type: "energy/solar_forecast" }), ids.fc); } catch (e) { console.warn("[sonnen-vorschau-card] Prognose", e); }
      }
      // 2) gemessene Produktion je Tag (zum Korrigieren) und heute bisher (5-Minuten-Werte)
      const actual = new Map();
      const dres = await stat(ids.pv, "day", calStart, todayStart);
      for (const id of ids.pv) for (const r of dres[id] || []) { const k = svKey(r.start, tz); actual.set(k, (actual.get(k) || 0) + Math.max(0, r.change || 0)); }
      const tres = await stat(ids.pv, "5minute", todayStart);
      const todayPts = new Map();
      for (const id of ids.pv) for (const r of tres[id] || []) todayPts.set(r.start, (todayPts.get(r.start) || 0) + Math.max(0, r.change || 0));
      const todayActual = [...todayPts.entries()].sort((a, b) => a[0] - b[0]); // [start, kWh je 5 min]
      // Schnee je String: Ein String liefert kaum, obwohl die anderen produzieren (sein Anteil < 25 % des üblichen)
      const perId = new Map(); // Tag -> [kWh je String]
      ids.pv.forEach((id, i) => { for (const r of dres[id] || []) { const k = svKey(r.start, tz); const a = perId.get(k) || new Array(ids.pv.length).fill(0); a[i] += Math.max(0, r.change || 0); perId.set(k, a); } });
      const todayPerId = ids.pv.map((id) => (tres[id] || []).reduce((x, r) => x + Math.max(0, r.change || 0), 0));
      let shares = null;
      if (ids.pv.length >= 2) {
        const lists = ids.pv.map(() => []);
        for (const a of perId.values()) { const tot = a.reduce((x, y) => x + y, 0); if (tot >= 1) a.forEach((v, i) => lists[i].push(v / tot)); }
        if (lists[0].length >= 3) shares = lists.map(svMedian);
      }
      const snowOn = (a) => {
        if (!shares || !a) return [];
        const tot = a.reduce((x, y) => x + y, 0);
        if (tot < 0.3) return [];                                  // zu wenig Ertrag, um es zu beurteilen
        return a.map((v, i) => (shares[i] >= 0.05 && v / tot < 0.25 * shares[i] ? i : -1)).filter((i) => i >= 0);
      };
      const snowDays = new Set([...perId].filter(([, a]) => snowOn(a).length).map(([k]) => k));
      // eigene Namen aus string_names; ohne Namen (null) erst beim Anzeigen „String 1“ … in der Kartensprache
      const names = ids.pv.map((id, i) => (Array.isArray(c.string_names) && c.string_names[i]) || null);
      const snowInfo = (a, idx) => idx.length ? { idx, share: idx.reduce((x, i) => x + a[i], 0) / a.reduce((x, y) => x + y, 0), usual: idx.reduce((x, i) => x + shares[i], 0) } : null;
      const snow = { today: snowInfo(todayPerId, snowOn(todayPerId)), yesterday: snowInfo(perId.get(svAddDays(today, -1)), snowOn(perId.get(svAddDays(today, -1)))), days: snowDays.size };
      // 3) Grundverbrauch je Stunde: Median der letzten 14 Tage (Verbrauch = PV + Bezug + Akku raus − Einspeisung − Akku rein)
      const hres = await stat([...new Set([...ids.pv, ...ids.imp, ...ids.exp, ...ids.bin, ...ids.bout])], "hour", svMidnight(svAddDays(today, -14), tz), todayStart);
      const hourly = new Map();
      const addH = (list, sign) => { for (const id of list) for (const r of hres[id] || []) hourly.set(r.start, (hourly.get(r.start) || 0) + sign * Math.max(0, r.change || 0)); };
      addH(ids.pv, 1); addH(ids.imp, 1); addH(ids.bout, 1); addH(ids.exp, -1); addH(ids.bin, -1);
      const perHour = Array.from({ length: 24 }, () => []);
      for (const [t, v] of hourly) { const h = Math.floor((((t + svOffsetMin(t, tz) * 60000) / 3600000) % 24 + 24) % 24); perHour[h].push(Math.max(0, v)); }
      let base = perHour.map((a) => svMedian(a));
      const fallbackBase = svMedian(base.filter((v) => v != null)) ?? 0.5;
      base = base.map((v) => (v == null ? fallbackBase : v));
      if (Array.isArray(c.base_load_kw) && c.base_load_kw.length === 24) base = c.base_load_kw.map(Number);
      else if (c.base_load_kw != null && isFinite(+c.base_load_kw)) base = base.map(() => +c.base_load_kw);
      // 4) Prognosen von damals (Wert um 6 Uhr früh) für die Korrektur
      const histIds = [...(c.forecast_today_entities || []), ...(c.compare && c.compare.today_entity ? [c.compare.today_entity] : [])];
      let hist = {};
      if (histIds.length && c.calibrate !== false) {
        try { hist = await ws({ type: "history/history_during_period", start_time: iso(calStart), end_time: iso(now), entity_ids: histIds, minimal_response: true, no_attributes: true }); } catch (e) { console.warn("[sonnen-vorschau-card] Verlauf", e); }
      }
      const morning = (id) => {
        const m = new Map(), rows = hist[id] || [];
        for (const r of rows) {
          const t = 1000 * Number(r.lu ?? r.lc ?? (r.last_updated ? Date.parse(r.last_updated) / 1000 : NaN));
          const v = parseFloat(r.s ?? r.state);
          if (!isFinite(t) || !isFinite(v)) continue;
          const k = svKey(t, tz), mid = svMidnight(k, tz);
          if (t < mid + 5 * 60000) continue;                     // kurz nach Mitternacht kann noch der Vortag drinstehen
          const six = mid + 6 * 3600000, cur = m.get(k);
          if (!cur || (t <= six && (cur.t > six || t > cur.t))) m.set(k, { t, v });
        }
        return new Map([...m].map(([k, x]) => [k, x.v]));
      };
      const calib = (byDay, getAct = (k) => actual.get(k)) => {
        let a = 0, f = 0, n = 0, skipped = 0;
        for (const [k, fv] of byDay) {
          const av = getAct(k);
          if (k >= today || av == null || !(fv > 0.3)) continue;
          if (av < 0.05 * fv || snowDays.has(k)) { skipped++; continue; } // Schnee, Ausfall: nicht zählen
          a += av; f += fv; n++;
        }
        return n >= 3 ? { k: Math.max(0.15, Math.min(2, a / f)), n, skipped } : { k: 1, n, skipped, none: true };
      };
      let calFs = { k: 1, n: 0, none: true }, calOm = { k: 1, n: 0, none: true }, calPlanes = null;
      if (c.calibrate !== false) {
        const fsIds = c.forecast_today_entities || [];
        if (fsIds.length) {
          const maps = fsIds.map(morning), sum = new Map();
          for (const k of maps[0].keys()) if (maps.every((mm) => mm.has(k))) sum.set(k, maps.reduce((s, mm) => s + mm.get(k), 0));
          calFs = calib(sum);
        }
        // je Dachfläche eigener Faktor (z. B. eine Mauer, die im Winter nur eine Fläche verschattet).
        // Reihenfolge von forecast_today_entities = Reihenfolge der Solarquellen in den Energie-Einstellungen.
        if (fsIds.length > 1 && fs && fs.n === fsIds.length && ids.pv.length === fsIds.length) {
          const per = fsIds.map(morning).map((mm, i) => calib(mm, (k) => (perId.get(k) || [])[i]));
          if (per.every((x) => !x.none)) calPlanes = per;
        }
        if (c.compare && c.compare.today_entity) calOm = calib(morning(c.compare.today_entity));
      }
      // gestern fast nichts erzeugt, obwohl Sonne erwartet war (Schnee, Ausfall)? Dann sind alle Tipps unsicher.
      let yBad = null;
      const yKey = svAddDays(today, -1), yAct = actual.get(yKey);
      if (yAct != null && c.calibrate !== false) {
        const fsIds = c.forecast_today_entities || [];
        const fsMaps = fsIds.map(morning);
        const fsY = fsMaps.length && fsMaps.every((mm) => mm.has(yKey)) ? fsMaps.reduce((x, mm, i) => x + mm.get(yKey) * (calPlanes ? calPlanes[i].k : calFs.k), 0) : null;
        const omY = c.compare && c.compare.today_entity ? morning(c.compare.today_entity).get(yKey) : null;
        const exp = fsY != null ? fsY : omY != null ? omY * calOm.k : null;
        if (exp != null && exp > 0.5 && yAct < 0.05 * exp) yBad = { act: yAct, exp };
      }
      this._data = { fs, actual, todayActual, base, calFs, calOm, calPlanes, names, yBad, snow, at: now };
      this._err = null;
    } catch (e) {
      console.warn("[sonnen-vorschau-card]", e);
      if (!this._data) this._err = "msg.error"; // Schlüssel, Text erst beim Anzeigen
    } finally {
      this._loadedAt = Date.now();
      this._busy = false;
      this._render();
    }
  }

  // energy/solar_forecast: wh_hours, Schlüssel = Beginn des Abschnitts, Wert = Wh bis zum nächsten Schlüssel
  _fsBuild(res, want) {
    const tz = this._tz, GAP = 3 * 3600e3;
    const lists = want.filter((id) => res[id] && res[id].wh_hours)
      .map((id) => Object.entries(res[id].wh_hours).map(([k, v]) => [Date.parse(k), +v || 0]).filter(([t]) => isFinite(t)).sort((a, b) => a[0] - b[0]))
      .filter((l) => l.length);
    const days = new Map();
    const series = lists.map((list, idx) => {
      const pts = [];
      for (let i = 0; i < list.length; i++) {
        const [t, wh] = list[i];
        const k = svKey(t, tz);
        const d = days.get(k) || { wh: 0, whBy: new Array(lists.length).fill(0), cover: new Set() };
        d.wh += wh; d.whBy[idx] += wh; d.cover.add(idx); days.set(k, d);
        const prev = i ? list[i - 1][0] : -Infinity, next = i + 1 < list.length ? list[i + 1][0] : Infinity;
        if (t - prev > GAP) pts.push([t, 0]);
        if (next - t <= GAP) pts.push([t + (next - t) / 2, wh / ((next - t) / 3.6e6)]);
        else if (wh > 0) { pts.push([t + 45e4, wh / 0.25]); pts.push([t + 9e5, 0]); }
        else pts.push([t, 0]);
      }
      return pts;
    });
    return { series, days, n: lists.length };
  }
  // Vergleichsprognose aus den Sensoren mit Attribut "watts"
  _om() {
    const cmp = this._config.compare;
    if (!cmp || !Array.isArray(cmp.entities) || !this._hass) return null;
    const sts = cmp.entities.map((id) => this._hass.states[id]).filter(Boolean);
    const sig = sts.map((s) => s.entity_id + s.last_updated).join("|");
    if (this._omCache && this._omCache.sig === sig) return this._omCache;
    const map = new Map(), days = new Map();
    for (const s of sts) {
      const w = s.attributes && s.attributes.watts;
      if (!w || typeof w !== "object") continue;
      let first = null;
      for (const [k, v] of Object.entries(w)) { const t = Date.parse(k); if (!isFinite(t)) continue; map.set(t, +v || 0); if (first == null || t < first) first = t; }
      const kwh = parseFloat(s.state), u = (s.attributes.unit_of_measurement || "kWh").toLowerCase();
      if (first != null && isFinite(kwh)) days.set(svKey(first, this._tz), kwh * (u === "wh" ? 0.001 : 1));
    }
    this._omCache = { sig, pts: [...map.entries()].sort((a, b) => a[0] - b[0]), days };
    return this._omCache;
  }

  /* ---------- Rechnen ---------- */
  // Tage mit Prognosen, je Tag: roh/korrigiert, vorsichtige Kurve (kW) = die niedrigere der beiden korrigierten Prognosen
  _model() {
    const D = this._data, c = this._config, tz = this._tz;
    const today = svKey(Date.now(), tz), om = this._om(), fs = D.fs;
    const kFs = D.calFs.k, kOm = D.calOm.k;
    const days = [];
    for (let i = 0; i < c.days; i++) {
      const key = svAddDays(today, i), start = svMidnight(key, tz), end = svMidnight(svAddDays(key, 1), tz);
      const fd = fs && fs.days.get(key);
      const fsOk = !!(fd && fd.wh > 0 && fd.cover.size === fs.n);
      const omOk = !!(om && om.days.has(key));
      if (!fsOk && !omOk) continue;
      const kP = D.calPlanes ? D.calPlanes.map((x) => x.k) : fs ? fs.series.map(() => kFs) : [];
      const fsAt = (ms) => (fsOk ? fs.series.reduce((a, p, i) => a + kP[i] * svAt(p, ms), 0) / 1000 : null);
      const omAt = (ms) => (omOk ? (kOm * svAt(om.pts, ms)) / 1000 : null);
      const curve = (ms) => { const a = fsAt(ms), b = omAt(ms); return a != null && b != null ? Math.min(a, b) : a ?? b ?? 0; };
      // Tagessumme der vorsichtigen Kurve (5-Minuten-Schritte)
      let cons = 0;
      for (let t = start + 15e4; t < end; t += 3e5) cons += curve(t) / 12;
      days.push({ key, start, end, off: svOffsetMin(start + 12 * 3600e3, tz), fsRaw: fsOk ? fd.wh / 1000 : null, omRaw: omOk ? om.days.get(key) : null,
        fsCal: fsOk ? fd.whBy.reduce((a, w, i) => a + kP[i] * w, 0) / 1000 : null, omCal: omOk ? om.days.get(key) * kOm : null, curve, cons });
    }
    return days;
  }
  _base(day, ms) { const h = Math.floor((((ms + day.off * 60000) / 3600000) % 24 + 24) % 24); return this._data.base[h]; }
  // bestes Zeitfenster an einem Tag für eine Folge von Geräten (z. B. Waschmaschine, danach Trockner):
  // höchster Anteil Sonnenstrom am gesamten Bedarf, davon das früheste Fenster, das höchstens 5 Prozentpunkte darunter liegt
  _window(day, steps, from) {
    const step = 15 * 60000, total = steps.reduce((x, st) => x + st.dur, 0), need = steps.reduce((x, st) => x + st.P * st.dur, 0);
    const all = [];
    for (let t = Math.max(day.start, Math.ceil(from / step) * step); t + total <= day.end; t += step) {
      if (day.curve(t) <= 0 && day.curve(t + total / 2) <= 0 && day.curve(t + total) <= 0) continue;
      let u0 = t, got = 0;
      const segs = [];
      for (const st of steps) {
        let e = 0, m = 0;
        for (let u = u0 + 15e4; u < u0 + st.dur; u += 3e5) { e += Math.min(Math.max(day.curve(u) - this._base(day, u), 0), st.P); m++; }
        const cov = m ? e / (m * st.P) : 0;
        segs.push({ t: u0, end: u0 + st.dur, cov });
        got += cov * st.P * st.dur; u0 += st.dur;
      }
      all.push({ day, t, segs, cov: got / need });
    }
    const top = all.reduce((m, w) => Math.max(m, w.cov), 0);
    const best = all.find((w) => w.cov >= top - 0.05);
    return best && best.cov >= 0.05 ? best : null;
  }
  // je Gerät eine Zeile; Geräte mit "after" laufen direkt im Anschluss an das genannte Gerät
  _tips(days, unsure) {
    const now = Date.now(), c = this._config, groups = [];
    for (const a of c.appliances) {
      // after: id (Vorgaben) oder Name; ohne eigenen Namen zählt der deutsche Name der Vorgabe bzw. „Gerät“ (wie bisher)
      const g = a.after && groups.find((gr) => gr.items.some((x) => x.id === a.after || svAppName("de", x) === a.after));
      if (g) g.items.push(a); else groups.push({ items: [a] });
    }
    const rows = [];
    for (const g of groups) {
      const steps = g.items.map((a) => ({ P: a.power_w / 1000, dur: a.duration_h * 3600e3 }));
      const wins = days.map((d) => this._window(d, steps, Math.max(d.start, now + 10 * 60000))).filter(Boolean);
      const good = unsure ? null : wins.find((w) => w.cov >= c.good_share);
      const best = good || wins.reduce((b, w) => (!b || w.cov > b.cov + 0.05 ? w : b), null);
      g.items.forEach((a, i) => rows.push({ a, follow: i > 0, good: !!good, unsure: !!unsure, total: best ? best.cov : 0,
        win: best ? { day: best.day, t: best.segs[i].t, end: best.segs[i].end, cov: best.segs[i].cov } : null }));
    }
    return rows;
  }

  /* ---------- Aufbau ---------- */
  _build() {
    const c = this._config, root = this.shadowRoot;
    root.innerHTML = `<style>${SV_CSS}</style><ha-card>
      <div class="head"><div class="title"></div><div class="sub"></div></div>
      <div class="tips"></div>
      <div class="bars" role="list"></div>
      <div class="detail"><div class="dhead"></div><div class="chart"></div></div>
      <div class="legend"></div>
      <div class="note"></div>
      <div class="tip" hidden></div>
    </ha-card>`;
    const card = root.querySelector("ha-card");
    for (const [k, v] of Object.entries(c.colors)) card.style.setProperty(`--sv-${k}`, v);
    root.querySelector(".title").textContent = c.title || this._t("title");
    this._render();
  }

  _render() {
    const root = this.shadowRoot;
    if (!root || !root.querySelector(".bars")) return;
    this._tipHide();
    const bars = root.querySelector(".bars"), tips = root.querySelector(".tips");
    bars.style.height = "";
    if (this._err || !this._data) {
      tips.innerHTML = ""; root.querySelector(".chart").innerHTML = ""; root.querySelector(".dhead").textContent = ""; root.querySelector(".legend").innerHTML = ""; root.querySelector(".note").textContent = "";
      bars.innerHTML = `<div class="msg">${this._esc(this._t(this._err || "msg.loading"))}</div>`;
      return;
    }
    const c = this._config, D = this._data, now = Date.now();
    const days = this._model();
    if (!days.length) {
      const leer = this._idsCache && this._idsCache.none;
      if (leer) bars.style.height = "auto"; // der Hinweis mit Verweis ist höher als die Balken
      bars.innerHTML = leer ? this._noPrefs() : `<div class="msg">${this._esc(this._t("msg.none"))}</div>`; tips.innerHTML = ""; return;
    }
    const today = days[0].key === svKey(now, this._tz) ? days[0] : null;

    // heute: bisher erzeugt vs. bisher erwartet
    let soFar = 0, expSoFar = 0;
    for (const [, v] of D.todayActual) soFar += v;
    if (today) for (let t = today.start + 15e4; t < now; t += 3e5) expSoFar += today.curve(t) / 12;
    const todayWeak = !!today && expSoFar >= 0.4 && soFar < 0.4 * expSoFar;

    // unsicher: heute deutlich unter der Erwartung oder Schnee auf einem String; der Befund von gestern gilt,
    // bis heute genug Ertrag da ist, der normal aussieht
    const sn = D.snow || {};
    const todayOk = soFar >= 0.3 && !todayWeak && !sn.today;
    const yIssue = (!!D.yBad || !!sn.yesterday) && !todayOk;
    const unsureAll = todayWeak || !!sn.today || yIssue;
    const tipList = this._tips(today && unsureAll ? days.slice(1) : days, unsureAll);
    if (!this._sel || !days.some((d) => d.key === this._sel)) {
      const first = tipList.find((t) => t.win);
      this._sel = first ? first.win.day.key : days[Math.min(1, days.length - 1)].key;
    }

    // Untertitel
    const corr = [];
    const fcName = c.forecast_name || this._t("src.forecast"), cmpName = (c.compare && c.compare.name) || this._t("src.compare");
    if (!D.calOm.none && c.compare) corr.push(`${cmpName} ×${this._n(D.calOm.k, 2)}`);
    if (D.calPlanes && D.fs) corr.push(`${fcName} ${D.calPlanes.map((x, i) => `${this._strName(i)} ×${this._n(x.k, 2)}`).join(", ")}`);
    else if (!D.calFs.none && D.fs) corr.push(`${fcName} ×${this._n(D.calFs.k, 2)}`);
    root.querySelector(".sub").textContent = corr.length ? this._t("sub.corrected") : "";

    // Tipps
    tips.innerHTML = "";
    for (const t of tipList) {
      const row = document.createElement("button");
      const weak = !t.win || t.total < 0.3;
      row.className = "trow" + (weak ? " none" : t.good ? " good" : " ok") + (t.follow ? " follow" : "");
      const ic = t.a.icon ? `<ha-icon icon="${this._esc(t.a.icon)}"></ha-icon>` : "";
      let txt, badge = "";
      if (weak) {
        txt = t.follow ? "–" : this._t("tip.none", { n: days.length });
      } else {
        // gut / am ehesten / am ehesten (unsicher) – „gut“ gibt es nur, wenn nicht unsicher
        const tv = { day: this._dayName(t.win.day.key, true), from: this._time(t.win.t), to: this._time(t.win.end) };
        txt = t.follow ? this._t("tip.after", tv) : this._t(t.good ? "tip.good" : t.unsure ? "tip.likely_unsure" : "tip.likely", tv);
        badge = `<span class="badge">${this._esc(this._t("tip.badge", { p: Math.round(Math.min(1, t.win.cov) * 20) * 5 }))}</span>`;
      }
      const aName = this._aName(t.a);
      row.innerHTML = `<span class="ic">${ic}</span><span class="nm"></span><span class="tx"></span>${badge}`;
      row.querySelector(".nm").textContent = aName;
      row.querySelector(".tx").textContent = txt;
      row.title = this._t("tip.title", { name: aName, kw: this._n(t.a.power_w / 1000, 2), h: this._n(t.a.duration_h, t.a.duration_h % 1 ? 2 : 0) });
      if (t.win) row.addEventListener("click", () => { this._sel = t.win.day.key; this._render(); });
      else row.disabled = true;
      tips.appendChild(row);
    }

    // Tagesbalken: eine Quelle (die Vergleichsprognose, falls vorhanden, sie reicht weiter), Hauptprognose als Marke
    const useOm = days.some((d) => d.omCal != null);
    const barVal = (d) => (useOm ? d.omCal : d.fsCal);
    const markVal = (d) => (useOm ? d.fsCal : null);
    const maxV = Math.max(1, ...days.map((d) => Math.max(barVal(d) || 0, markVal(d) || 0, d === today ? soFar : 0)));
    bars.innerHTML = "";
    for (const d of days) {
      const v = barVal(d), mk = markVal(d);
      const b = document.createElement("button");
      b.className = "bar" + (d.key === this._sel ? " sel" : "");
      b.setAttribute("role", "listitem");
      const pct = (x) => `${Math.max(0, Math.min(100, (100 * x) / maxV))}%`;
      b.innerHTML = `<span class="val">${v != null ? this._n(v, v >= 10 ? 0 : 1) : "–"}</span>
        <span class="col">${v != null ? `<i class="fill" style="height:${pct(v)}"></i>` : ""}${d === today && soFar > 0 ? `<i class="done" style="height:${pct(soFar)}"></i>` : ""}${mk != null ? `<i class="mark" style="bottom:${pct(mk)}"></i>` : ""}</span>
        <span class="day${this._dayName(d.key, "bar").length > 6 ? " long" : ""}">${this._esc(this._dayName(d.key, "bar"))}</span>`;
      b.setAttribute("aria-label", v != null ? this._t("bar.aria", { day: this._dayName(d.key, true), kwh: this._kwh(v) }) : this._t("bar.aria_na", { day: this._dayName(d.key, true) }));
      b.addEventListener("click", () => { this._sel = d.key; this._render(); });
      bars.appendChild(b);
    }

    // Detail des gewählten Tages
    const sd = days.find((d) => d.key === this._sel) || days[0];
    const parts = [];
    if (sd.omRaw != null && c.compare) parts.push(`${cmpName} ${this._kwh(sd.omRaw)}${D.calOm.none ? "" : ` → ${this._kwh(sd.omCal)}`}`);
    if (sd.fsRaw != null) parts.push(`${fcName} ${this._kwh(sd.fsRaw)}${D.calFs.none ? "" : ` → ${this._kwh(sd.fsCal)}`}`);
    const dh = root.querySelector(".dhead");
    dh.innerHTML = `<b></b><span></span>`;
    // heute/morgen: „Heute, 28. Nov.“; sonst „Montag, 30. Nov.“ (über den Tag, nicht über den Text verglichen)
    const tk = svKey(now, this._tz), sdDate = new Date(sd.key + "T12:00:00Z");
    dh.querySelector("b").textContent = sd.key === tk || sd.key === svAddDays(tk, 1)
      ? this._t("detail.rel", { day: this._dayName(sd.key), date: sdDate.toLocaleDateString(this._dloc(), { day: "numeric", month: "short", timeZone: "UTC" }) })
      : sdDate.toLocaleDateString(this._dloc(), { weekday: "long", day: "numeric", month: "short", timeZone: "UTC" });
    dh.querySelector("span").textContent = parts.join(" · ");
    this._dayChart(root.querySelector(".chart"), sd, sd === today ? D.todayActual : null, tipList.filter((t) => t.win && t.win.day === sd && t.total >= 0.3));

    // Legende
    const lg = [[`sw pv`, this._t("lg.pv")], ["ln base", this._t("lg.base")], ["sw sur", this._t("lg.surplus")]];
    if (sd === today && D.todayActual.length) lg.push(["ln act", this._t("lg.actual")]);
    if (useOm && days.some((d) => d.fsCal != null)) lg.push(["mk", this._t("lg.mark", { forecast: fcName, compare: cmpName })]);
    root.querySelector(".legend").innerHTML = lg.map(([cl, l]) => `<span><i class="${cl}"></i>${this._esc(l)}</span>`).join("");

    // Hinweise
    const notes = [];
    if (corr.length) {
      const n = Math.max(D.calOm.n || 0, D.calFs.n || 0, ...(D.calPlanes || []).map((x) => x.n)), sk = Math.max(D.calOm.skipped || 0, D.calFs.skipped || 0, ...(D.calPlanes || []).map((x) => x.skipped || 0));
      notes.push(this._t("note.cal", { n, list: corr.join(" · "), skipped: sk ? this._t("note.cal_skipped", { n: sk }) : "" }));
    } else if (c.calibrate !== false) {
      // ohne Morgen-Prognose (forecast_today_entities / compare.today_entity) gibt es nichts zu kalibrieren
      const canCal = (Array.isArray(c.forecast_today_entities) && c.forecast_today_entities.length) || (c.compare && c.compare.today_entity);
      notes.push(this._t(canCal ? "note.few_days" : "note.raw"));
    }
    const pc = (v) => `${Math.round(100 * v)} %`;
    // „MPPT 1 und MPPT 2“: paarweise über list.and verbunden (Deutsch wie bisher: A und B und C)
    const who = (x) => x.idx.map((i) => this._strName(i)).reduce((acc, nm) => this._t("list.and", { a: acc, b: nm }));
    if (yIssue && D.yBad) notes.push(this._t("note.y_bad", { act: this._kwh(D.yBad.act), exp: this._kwh(D.yBad.exp) }));
    if (todayWeak) notes.push(this._t("note.today_weak", { act: this._kwh(soFar), exp: this._kwh(expSoFar) }));
    const snowNow = sn.today || (yIssue && sn.yesterday);
    if (snowNow) {
      const x = sn.today || sn.yesterday;
      // Mehrzahl nach Anzahl der Strings (liefert/liefern)
      notes.push(this._t(sn.today ? "note.snow_today" : "note.snow_yesterday", { n: x.idx.length, names: who(x), share: pc(x.share), usual: pc(x.usual) }));
    } else if (unsureAll) notes.push(this._t("note.unsure"));
    notes.push(this._t("note.sun"));
    root.querySelector(".note").textContent = notes.join(" ");
    // Karte schrumpft beim Wechsel des Tages nicht (sonst springt die Seite, wenn man weiter unten ist)
    const card = root.querySelector("ha-card"), h = card.offsetHeight;
    if (h > (this._lockH || 0)) this._lockH = h;
    card.style.boxSizing = "border-box"; // min-height inkl. Innenabstand, sonst wächst die Karte bei jedem Klick
    if (this._lockH) card.style.minHeight = this._lockH + "px";
  }

  /* ---------- Tagesdiagramm ---------- */
  _el(tag, attrs, parent) {
    const e = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }
  _nice(v) {
    if (v <= 0) return 0.5;
    const p = Math.pow(10, Math.floor(Math.log10(v))), f = v / p;
    for (const s of [1, 2, 2.5, 5, 10]) if (f <= s) return s * p;
    return 10 * p;
  }
  _dayChart(box, day, actual, wins) {
    const narrow = !!this._narrow;
    const W = narrow ? 420 : 720, H = narrow ? 198 : 188, pl = 40, pr = 12, pt = 24, pb = 22; // pt: Platz für die Einheit über der obersten Zahl
    // sichtbarer Bereich: um die Sonnenstunden, ganze Stunden
    let a = null, b = null;
    for (let t = day.start; t <= day.end; t += 6e5) if (day.curve(t) > 0.01) { if (a == null) a = t; b = t; }
    const hour = 3600e3;
    let x0 = a == null ? day.start + 6 * hour : a - hour, x1 = b == null ? day.start + 18 * hour : b + hour;
    const off = day.off * 60000;
    x0 = Math.floor((x0 + off) / hour) * hour - off; x1 = Math.ceil((x1 + off) / hour) * hour - off;
    if (x1 - x0 < 8 * hour) { const m = (x0 + x1) / 2; x0 = Math.floor((m - 4 * hour + off) / hour) * hour - off; x1 = x0 + 8 * hour; }
    const pts = [];
    for (let t = x0; t <= x1; t += 3e5) pts.push([t, day.curve(t), this._base(day, t)]);
    const act = [];
    if (actual) for (const [t, kwh] of actual) if (t >= x0 && t < x1) act.push([t + 15e4, kwh * 12]);
    let maxV = 0.5;
    for (const p of pts) maxV = Math.max(maxV, p[1], p[2]);
    for (const p of act) maxV = Math.max(maxV, p[1]);
    const step = this._nice((maxV * 1.08) / 4), yMax = step * 4;
    const s = this._el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img" });
    const X = (t) => pl + ((t - x0) / (x1 - x0)) * (W - pl - pr);
    const Y = (v) => pt + (H - pt - pb) * (1 - Math.min(v, yMax) / yMax);
    for (let i = 0; i <= 4; i++) {
      const v = step * i, yy = Y(v);
      this._el("line", { x1: pl, x2: W - pr, y1: yy, y2: yy, class: "grid" }, s);
      this._el("text", { x: pl - 6, y: yy + 3.5, "text-anchor": "end", class: "ax" }, s).textContent = this._n(v, Number.isInteger(step) ? 0 : 1);
    }
    this._el("text", { x: pl - 6, y: pt - 13, "text-anchor": "end", class: "ax" }, s).textContent = "kW"; // Leistung; Energie (kWh) = Fläche, steht in der Kopfzeile
    const hrs = (x1 - x0) / hour, every = hrs > 12 ? 3 : 2;
    for (let t = x0; t <= x1 + 1; t += hour) {
      const h = Math.round((((t + off) / hour) % 24 + 24) % 24);
      if (h % every) continue;
      this._el("text", { x: X(t), y: H - 6, "text-anchor": "middle", class: "ax" }, s).textContent = `${String(h).padStart(2, "0")}:00`;
    }
    // erwartete Sonne (Fläche), Überschuss (Fläche zwischen Grundverbrauch und Sonne), Grundverbrauch (Linie)
    const path = (arr, f) => arr.map((p, i) => `${i ? "L" : "M"}${X(p[0]).toFixed(1)},${Y(f(p)).toFixed(1)}`).join(" ");
    this._el("path", { d: `${path(pts, (p) => p[1])} L${X(x1).toFixed(1)},${Y(0)} L${X(x0).toFixed(1)},${Y(0)} Z`, class: "a-pv" }, s);
    let sur = "";
    for (let i = 0; i < pts.length; i++) {
      if (pts[i][1] <= pts[i][2]) continue;
      let j = i; while (j + 1 < pts.length && pts[j + 1][1] > pts[j + 1][2]) j++;
      const seg = pts.slice(i, j + 1);
      sur += `${path(seg, (p) => p[1])} ${seg.slice().reverse().map((p) => `L${X(p[0]).toFixed(1)},${Y(p[2]).toFixed(1)}`).join(" ")} Z `;
      i = j;
    }
    if (sur) this._el("path", { d: sur, class: "a-sur" }, s);
    this._el("path", { d: path(pts, (p) => p[2]), class: "l-base" }, s);
    if (act.length) this._el("path", { d: path(act, (p) => p[1]), class: "l-act" }, s);
    // Zeitfenster der Geräte – nach den Flächen, damit sie obenauf liegen
    wins.forEach(({ a: ap, win: w }, i) => {
      const yy = pt + 2 + i * 15;
      this._el("rect", { x: X(w.t), y: yy, width: Math.max(2, X(w.end) - X(w.t)), height: 13, rx: 3, class: "win" }, s);
      this._el("line", { x1: X(w.t), x2: X(w.t), y1: yy, y2: H - pb, class: "winl" }, s);
      const nm = this._aName(ap), rw = X(w.end) - X(w.t), tw = nm.length * 5.9 + 8, inside = rw >= tw;
      const right = X(w.end) + tw + 4 <= W - pr; // passt der Name rechts daneben, sonst links davor
      this._el("text", { x: inside ? X(w.t) + 4 : right ? X(w.end) + 4 : X(w.t) - 4, y: yy + 10, "text-anchor": inside || right ? "start" : "end", class: inside ? "wl in" : "wl" }, s).textContent = nm;
    });
    const now = Date.now();
    if (now > x0 && now < x1) this._el("line", { x1: X(now), x2: X(now), y1: pt, y2: H - pb, class: "now" }, s);
    // Antippen / Darüberfahren
    const hit = this._el("rect", { x: pl, y: pt, width: W - pl - pr, height: H - pt - pb, fill: "transparent", class: "hit" }, s);
    const show = (e) => {
      const r = s.getBoundingClientRect();
      const fx = ((e.clientX - r.left) / r.width) * W;
      const t = x0 + ((fx - pl) / (W - pl - pr)) * (x1 - x0);
      const ts = Math.round(t / 3e5) * 3e5, pv = day.curve(ts), bs = this._base(day, ts);
      const rows = [[this._t("tt.pv"), pv, "sw pv"], [this._t("tt.base"), bs, "ln base"], [this._t("tt.surplus"), Math.max(0, pv - bs), "sw sur"]];
      const ap = act.find((p) => Math.abs(p[0] - ts) <= 15e4);
      if (ap) rows.push([this._t("tt.actual"), ap[1], "ln act"]);
      this._tip(e, this._time(ts), rows);
    };
    hit.addEventListener("pointermove", show);
    hit.addEventListener("pointerdown", show);
    hit.addEventListener("pointerleave", (e) => { if (e.pointerType === "mouse") this._tipHide(); });
    box.innerHTML = ""; box.appendChild(s);
  }

  _tip(e, title, rows) {
    const tip = this.shadowRoot.querySelector(".tip");
    tip.innerHTML = `<b></b>${rows.map(([a, v, k]) => `<div class="row"><span class="k"><i class="${k || "sw none"}"></i>${this._esc(a)}</span><span>${this._n(v, 2)} kW</span></div>`).join("")}`;
    tip.querySelector("b").textContent = title;
    tip.hidden = false;
    const card = this.shadowRoot.querySelector("ha-card").getBoundingClientRect();
    const tw = tip.offsetWidth, th = tip.offsetHeight;
    let L = e.clientX - card.left + 12, T = e.clientY - card.top + 12;
    if (L + tw > card.width - 4) L = e.clientX - card.left - tw - 12;
    if (T + th > card.height - 4) T = e.clientY - card.top - th - 12;
    tip.style.left = Math.max(4, L) + "px"; tip.style.top = Math.max(4, T) + "px";
  }
  _tipHide() { const t = this.shadowRoot && this.shadowRoot.querySelector(".tip"); if (t) t.hidden = true; }
}

const SV_CSS = `
:host { display: block; }
ha-card { display: block; position: relative; padding: 12px 14px 10px; overflow: hidden; container-type: inline-size; }
.head { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; margin: 0 2px 8px; }
.title { font-size: 16px; font-weight: 500; color: var(--primary-text-color); }
.sub { font-size: 12px; color: var(--secondary-text-color); }
.msg { padding: 40px 0; text-align: center; color: var(--secondary-text-color); font-size: 14px; width: 100%; }
.msg a.elink { display: inline-block; margin-top: 4px; padding: 12px; color: var(--primary-color); font-weight: 500; text-decoration: none; }
.msg a.elink:hover, .msg a.elink:focus-visible { text-decoration: underline; }
button { font: inherit; color: inherit; background: none; border: 0; padding: 0; cursor: pointer; text-align: left; }
button:focus-visible { outline: 2px solid var(--primary-color, #03a9f4); outline-offset: 1px; }
.tips { display: grid; gap: 6px; margin-bottom: 12px; }
.trow { display: grid; grid-template-columns: 28px 8.2em minmax(0, 1fr) auto; align-items: center; gap: 8px; padding: 8px 10px; border-radius: 10px; background: rgba(127,127,127,.08); border-left: 3px solid transparent; }
.trow.good { border-left-color: var(--sv-surplus); background: color-mix(in srgb, var(--sv-surplus) 10%, transparent); }
.trow.ok { border-left-color: var(--sv-pv); }
.trow.none { color: var(--secondary-text-color); cursor: default; }
.trow:not(:disabled):hover { background: rgba(127,127,127,.14); }
.trow .ic { display: inline-flex; color: var(--secondary-text-color); --mdc-icon-size: 22px; }
.trow.good .ic { color: var(--sv-surplus); }
.trow .nm { font-weight: 500; font-size: 14px; color: var(--primary-text-color); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.trow .tx { font-size: 14px; color: var(--primary-text-color); }
.trow.none .nm, .trow.none .tx { color: var(--secondary-text-color); }
.trow .badge { font-size: 12px; padding: 2px 8px; border-radius: 999px; background: rgba(127,127,127,.14); color: var(--primary-text-color); white-space: nowrap; font-variant-numeric: tabular-nums; }
.trow.good .badge { background: var(--sv-surplus); color: #fff; }
.bars { display: grid; grid-auto-flow: column; grid-auto-columns: minmax(0, 1fr); gap: 6px; align-items: end; height: 118px; margin-bottom: 10px; }
.bar { display: flex; flex-direction: column; align-items: center; gap: 3px; height: 100%; padding: 4px 0 3px; border-radius: 8px; }
.bar:hover { background: rgba(127,127,127,.08); }
.bar.sel { background: rgba(127,127,127,.12); }
.bar .val { font-size: 12px; color: var(--primary-text-color); font-variant-numeric: tabular-nums; }
.bar .col { position: relative; flex: 1; width: 62%; max-width: 34px; }
.bar .fill { position: absolute; left: 0; right: 0; bottom: 0; border-radius: 4px 4px 2px 2px; background: var(--sv-pv); opacity: .55; }
.bar.sel .fill { opacity: .9; }
.bar .done { position: absolute; left: 0; right: 0; bottom: 0; border-radius: 2px; background: var(--sv-pv); filter: brightness(.75); }
.bar .mark { position: absolute; left: -4px; right: -4px; height: 0; border-top: 2px solid var(--primary-text-color); opacity: .7; }
.bar .day { font-size: 12px; color: var(--secondary-text-color); }
.bar.sel .day { color: var(--primary-text-color); font-weight: 500; }
.bar .day.long { font-size: 10.5px; } /* lange Wörter in anderen Sprachen (z. B. „Vandaag“) */
.detail { border-top: 1px solid var(--divider-color, rgba(127,127,127,.2)); padding-top: 8px; }
.dhead { display: flex; flex-wrap: wrap; gap: 2px 10px; align-items: baseline; font-size: 13px; margin: 0 2px 4px; }
.dhead b { font-weight: 500; color: var(--primary-text-color); }
.dhead span { color: var(--secondary-text-color); font-size: 12px; }
.chart svg { display: block; width: 100%; height: auto; touch-action: pan-y; }
text.ax { font-size: 10.5px; fill: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
text.wl { font-size: 10.5px; fill: var(--primary-text-color); }
line.grid { stroke: var(--divider-color, rgba(127,127,127,.2)); stroke-width: 1; }
rect.win { fill: var(--sv-surplus); opacity: .9; }
line.winl { stroke: var(--sv-surplus); stroke-width: 1; stroke-dasharray: 2 2; }
text.wl { font-weight: 500; }
text.wl.in { fill: #fff; }
text.wl:not(.in) { paint-order: stroke; stroke: var(--card-background-color, #fff); stroke-width: 3px; stroke-linejoin: round; }
path.a-pv { fill: var(--sv-pv); opacity: .35; }
path.a-sur { fill: var(--sv-surplus); opacity: .55; }
path.l-base { fill: none; stroke: var(--sv-base); stroke-width: 1.8; stroke-dasharray: 5 3; }
path.l-act { fill: none; stroke: var(--sv-pv); stroke-width: 2; filter: brightness(.8); }
line.now { stroke: var(--secondary-text-color); stroke-width: 1; stroke-dasharray: 2 3; }
rect.hit { cursor: crosshair; }
.legend { display: flex; flex-wrap: wrap; gap: 4px 14px; font-size: 12px; color: var(--secondary-text-color); margin-top: 6px; }
.legend span { display: inline-flex; align-items: center; gap: 6px; }
.legend i { display: inline-block; }
.legend i.sw, .tip i.sw { width: 11px; height: 11px; border-radius: 3px; display: inline-block; flex: none; }
.legend i.sw.pv, .tip i.sw.pv { background: var(--sv-pv); opacity: .5; }
.legend i.sw.sur, .tip i.sw.sur { background: var(--sv-surplus); opacity: .7; }
.legend i.ln, .tip i.ln { width: 16px; height: 0; border-top: 2px solid var(--sv-pv); display: inline-block; flex: none; }
.legend i.ln.base, .tip i.ln.base { border-top: 2px dashed var(--sv-base); }
.legend i.ln.act, .tip i.ln.act { border-top-color: var(--sv-pv); filter: brightness(.8); }
.tip i.ln { width: 11px; }
.tip i.sw.none { visibility: hidden; }
.tip .k { display: inline-flex; align-items: center; gap: 6px; }
.legend i.mk { width: 14px; height: 0; border-top: 2px solid var(--primary-text-color); opacity: .7; }
.note { font-size: 11.5px; color: var(--secondary-text-color); margin-top: 6px; line-height: 1.4; }
.tip { position: absolute; z-index: 3; pointer-events: none; min-width: 160px; padding: 8px 10px; border-radius: 8px; background: var(--card-background-color); border: 1px solid var(--divider-color, rgba(127,127,127,.3)); box-shadow: 0 6px 18px rgba(0,0,0,.18); font-size: 12px; color: var(--primary-text-color); }
.tip b { display: block; margin-bottom: 4px; font-weight: 500; }
.tip .row { display: flex; justify-content: space-between; gap: 14px; font-variant-numeric: tabular-nums; }
@container (max-width: 520px) {
  .trow { grid-template-columns: 26px 1fr auto; }
  .trow .tx { grid-column: 2 / 4; grid-row: 2; font-size: 13px; }
  .bars { gap: 3px; height: 108px; }
}
`;

// B-110: laufende Fassung melden (Fenster „Paket“ in Akku-Zellen). Die zuerst geladene Fassung definiert die Karte und
// trägt sich als v ein; jede weitere Kopie (zweite Ressource, alte Datei) kommt nur in die Liste alle.
try { const K = (globalThis.HA_BYD_KARTEN = globalThis.HA_BYD_KARTEN || {}), e = (K["sonnen-vorschau"] = K["sonnen-vorschau"] || { alle: [] }); e.alle.push(SV_VERSION); if (!customElements.get("sonnen-vorschau-card")) { e.v = SV_VERSION; } } catch (e) { /* ohne globalThis/customElements */ }
if (!customElements.get("sonnen-vorschau-card")) {
  customElements.define("sonnen-vorschau-card", SonnenVorschauCard);
  window.customCards = window.customCards || [];
  const pl = ((I) => { try { let l = ""; try { l = JSON.parse(localStorage.getItem("selectedLanguage") || '""') || ""; } catch (e) { l = ""; } l = String(l || navigator.language || "en").toLowerCase().split(/[-_]/)[0]; return I[l] ? l : "en"; } catch (e) { return "en"; } })(SV_I18N); // Kartenauswahl in der Sprache von HA (gespeichert, sonst Browser) – hass gibt es hier noch nicht
  window.customCards.push({ type: "sonnen-vorschau-card", name: svT(pl, "card.name"), description: svT(pl, "card.desc"), preview: false });
  console.info(`%c SONNEN-VORSCHAU-CARD %c ${SV_VERSION} `, "background:#E8A21A;color:#1a1a1a;font-weight:600", "background:#333;color:#fff");
}
