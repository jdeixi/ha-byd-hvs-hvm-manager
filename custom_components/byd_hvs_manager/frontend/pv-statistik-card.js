/*
 * PV-Statistik-Karte für Home Assistant – Tag, Monat, Jahr, Gesamt (ähnlich den Hersteller-Portalen).
 * Liest die Energie-Einstellungen von HA (Solar, Netz, Akku) und die Langzeitstatistik.
 * Für Tage, bevor es die Solar-Zähler gab, kann ein Ersatzzähler (fallback_production, z. B. Wechselrichter-AC-Energie) einspringen.
 * Währung aus den HA-Einstellungen; Monatsnamen „Jänner/Jän“ nur bei Land Österreich (AT), sonst „Januar/Jan“.
 * Geld je Tag mit dem Tarif dieses Tages (Preis-Sensor mit Attribut „tarife“ oder Festpreis). Ab 0.7.0 bei mehreren
 * Netz-Zählern (Hoch-/Niedertarif, EDF Tempo …) oder einem Preis-Sensor ohne „tarife“ mit dem Bezugspreis je Stunde
 * (Kosten ÷ kWh aus der Kosten-Statistik je Zähler, wie die Akku-Bilanz; gemeinsamer Baustein cards/stundenpreis).
 * Ab 0.7.1 zählt dabei Netzladen des Akkus mit dem Preis seiner Stunde (vorher mit dem Preis der Eigenverbrauchs-Stunden),
 * und die laufende Stunde der Neo-Tagesansicht nimmt den Preis der Zähler, die gerade zählen (vorher den des letzten Zählers).
 * Autarkie = (Verbrauch − Netzbezug) ÷ Verbrauch, nie unter 0. Ab 0.8.0 steht am Tag dabei, wie viel Netzstrom in den Akku ging.
 * Keine Abhängigkeiten, eine Datei.
 *
 *   language: auto           # Sprache der Karte: auto (= HA) oder de, en, it, fr, es, pt, cs, pl, sl, hr, sk, nl
 *                            # (Monatsnamen anderer Sprachen über Intl; Zahlen und Datum weiter in der Sprache von HA)
 */
const PVS_VERSION = "0.8.7";

const PVS_DEFAULT_COLORS = { pv: "#E8A21A", battery: "#14A38B", grid: "#5B5FD6", compare: "#7D8BA6" };
// Ansichten: Wert (Konfiguration default_view, data-v – nicht übersetzen) und Schlüssel der Beschriftung
const PVS_VIEWS = [["tag", "view.day"], ["monat", "view.month"], ["jahr", "view.year"], ["gesamt", "view.total"]];
const PVS_MON_DE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"];
const PVS_MONS_DE = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"];
// Selbst vergebene Namen (forecast_name, forecast_compare.name) und die Währung sind Text, nie HTML (ab 0.8.7)
const pvsEsc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
// I18N-START (von tools/i18n_merge.py erzeugt – Texte nur in pv-statistik.i18n.json ändern)
const PVS_I18N = {
  "de":{"view.day":"Tag","view.month":"Monat","view.year":"Jahr","view.total":"Gesamt","aria.unit":"Einheit","aria.prev":"Zurück","aria.next":"Weiter","nav.current":"Zum aktuellen Zeitraum","msg.loading":"Statistik wird geladen …","msg.load_failed":"Statistik konnte nicht geladen werden.","msg.no_prefs":"Das Energie-Dashboard von Home Assistant ist noch leer. Diese Karte liest daraus, was die PV-Anlage erzeugt.","msg.open_energy":"Energie-Einstellungen öffnen","msg.day_loading":"Tagesverlauf wird geladen …","msg.day_failed":"Tagesverlauf nicht verfügbar.","day.today":"Heute, {date}","day.tomorrow":"Morgen, {date}","label.month":"{month} {year}","label.since":"seit {date}","fc.main":"Prognose","fc.compare":"Vergleich","e.production":"Produktion","e.production_prev":"Produktion Vorjahr","e.self_used":"selbst genutzt","e.exported":"eingespeist","e.consumption":"Verbrauch","e.import":"Netzbezug","e.savings":"Ersparnis","e.savings_prev":"Ersparnis Vorjahr","e.feed_revenue":"Einspeiseerlös","e.from_battery":"aus Akku","e.from_grid":"aus Netz","e.soc":"Akku-Ladestand","e.forecast":"Prognose {name}","kpi.revenue":"Erlös {v}","kpi.cost":"Kosten {v}","kpi.savings_sub":"eigener Strom + Einspeisung","kpi.self_consumption":"Eigenverbrauch","kpi.autarky":"Autarkie","kpi.peak":"Spitze","kpi.peak_at":"{p} kW um {time}","kpi.yield_time":"Ertragszeit","legend.cons_sun":"Verbrauch aus Sonne","legend.own_saved":"eigener Strom (gespart)","legend.import_paid":"Netzbezug (bezahlt)","legend.hint":"Balken antippen: genauer ansehen","tip.own_power":"eigener Strom","tip.without_pv":"ohne PV hätte gekostet","tip.saved":"gespart","tip.paid":"bezahlt (Netzbezug)","tip.from_own":"aus eigenem Strom","tip.from_sun":"aus Sonne","tip.autarky":"Autarkie {n} %","tip.soc":"Akku-Ladestand {n} %","tip.forecast_title":"{time} · Prognose","note.fc_partial":"{name} rechnet für diesen Tag nicht alle Dachflächen – daher ohne Wert.","note.fc_partial_main":"Die Hauptprognose rechnet für diesen Tag nicht alle Dachflächen – daher ohne Wert.","note.fc_range":"{name} reicht nicht so weit in die Zukunft.","note.fc_range_main":"Die Hauptprognose reicht nicht so weit in die Zukunft.","note.fc_two":"Zwei Prognosen zum Vergleich: {fs} und {om} weichen oft deutlich voneinander ab.","note.fc_today":"Prognose heute: {list}.","note.fc_part":"{name} {kwh}","note.fc_part_rest":"{name} {kwh}, noch {rest}","note.fallback_day":"Vor dem Start der Solar-Zähler: Produktion aus dem Ersatzzähler, ohne Akku-Aufteilung (ein Wechselrichter-AC-Zähler enthält auch die Akku-Entladung).","note.res_5min":"5-Minuten-Werte","note.res_hour":"Stundenwerte (5-Minuten-Werte gibt es nur für die letzten Tage)","note.grid_bat":"{v} gingen aus dem Netz in den Akku. Sie zählen als Netzbezug, nicht als eigener Strom.","note.meter_total":"Zählerstand der Solar-Zähler insgesamt: {v}.","note.fallback_until":"Bis {date} Produktion aus dem Ersatzzähler (ein Wechselrichter-AC-Zähler enthält auch die Akku-Entladung und ist dann etwas zu hoch).","note.partial_year":"* Jahr nicht vollständig erfasst.","note.price_cost":"Bezugspreis je Stunde aus den Kosten, die Home Assistant je Netz-Zähler aufzeichnet: Kosten ÷ kWh, also der damals gültige Preis.","note.price_mean":"Wo Kosten fehlen, gilt der Stundenmittelwert des Preis-Sensors.","note.price_now":"Wo Kosten fehlen, gilt der Preis, der heute beim jeweiligen Netz-Zähler eingetragen ist.","note.price_exp":"Einspeisepreis je Stunde aus der Vergütung, die Home Assistant aufzeichnet: Vergütung ÷ kWh, also der damals gültige Preis. Wo sie fehlt, gilt der Stundenmittelwert des Preis-Sensors, sonst der Preis von heute.","note.price_loading":"Strompreise je Stunde werden geladen …","card.name":"PV-Statistik","card.desc":"PV-Produktion, Verbrauch und Ersparnis: Tag, Monat, Jahr, Gesamt aus dem Energie-Dashboard"},
  "en":{"view.day":"Day","view.month":"Month","view.year":"Year","view.total":"Total","aria.unit":"Unit","aria.prev":"Previous","aria.next":"Next","nav.current":"Go to current period","msg.loading":"Loading statistics…","msg.load_failed":"Statistics could not be loaded.","msg.no_prefs":"The Energy dashboard of Home Assistant is still empty. This card reads from it what the PV system produces.","msg.open_energy":"Open energy settings","msg.day_loading":"Loading daily profile…","msg.day_failed":"Daily profile not available.","day.today":"Today, {date}","day.tomorrow":"Tomorrow, {date}","label.month":"{month} {year}","label.since":"since {date}","fc.main":"Forecast","fc.compare":"Comparison","e.production":"Production","e.production_prev":"Previous year's production","e.self_used":"self-used","e.exported":"exported","e.consumption":"Consumption","e.import":"Grid import","e.savings":"Savings","e.savings_prev":"Previous year's savings","e.feed_revenue":"Feed-in revenue","e.from_battery":"from battery","e.from_grid":"from grid","e.soc":"Battery SOC","e.forecast":"Forecast {name}","kpi.revenue":"Revenue {v}","kpi.cost":"Cost {v}","kpi.savings_sub":"own power + feed-in","kpi.self_consumption":"Self-consumption","kpi.autarky":"Self-sufficiency","kpi.peak":"Peak","kpi.peak_at":"{p} kW at {time}","kpi.yield_time":"Yield hours","legend.cons_sun":"Consumption from solar","legend.own_saved":"own power (saved)","legend.import_paid":"Grid import (paid)","legend.hint":"Tap a bar for details","tip.own_power":"own power","tip.without_pv":"would have cost without PV","tip.saved":"saved","tip.paid":"paid (grid import)","tip.from_own":"from own power","tip.from_sun":"from solar","tip.autarky":"Self-sufficiency {n} %","tip.soc":"Battery SOC {n} %","tip.forecast_title":"{time} · Forecast","note.fc_partial":"{name} does not cover all roof surfaces for this day – hence no value.","note.fc_partial_main":"The main forecast does not cover all roof surfaces for this day – hence no value.","note.fc_range":"{name} does not reach that far into the future.","note.fc_range_main":"The main forecast does not reach that far into the future.","note.fc_two":"Two forecasts for comparison: {fs} and {om} often differ considerably.","note.fc_today":"Forecast today: {list}.","note.fc_part":"{name} {kwh}","note.fc_part_rest":"{name} {kwh}, {rest} remaining","note.fallback_day":"Before the solar meters started: production from the fallback meter, without battery split (an inverter AC meter also includes battery discharge).","note.res_5min":"5-minute values","note.res_hour":"Hourly values (5-minute values are only available for the last few days)","note.grid_bat":"{v} went from the grid into the battery. They count as grid import, not as your own power.","note.meter_total":"Total reading of the solar meters: {v}.","note.fallback_until":"Until {date}, production from the fallback meter (an inverter AC meter also includes battery discharge and is therefore slightly too high).","note.partial_year":"* Year not fully recorded.","note.price_cost":"Import price of each hour from the costs Home Assistant records for each grid meter: cost ÷ kWh, i.e. the price valid at that time.","note.price_mean":"Where costs are missing, the hourly mean of the price sensor is used.","note.price_now":"Where costs are missing, the price currently set for that grid meter is used.","note.price_exp":"Feed-in price of each hour from the compensation Home Assistant records: compensation ÷ kWh, i.e. the price valid at that time. Where it is missing, the hourly mean of the price sensor is used, otherwise today's price.","note.price_loading":"Loading hourly electricity prices…","card.name":"PV statistics","card.desc":"PV production, consumption and savings: day, month, year, total from the energy dashboard"},
  "it":{"view.day":"Giorno","view.month":"Mese","view.year":"Anno","view.total":"Totale","aria.unit":"Unità","aria.prev":"Indietro","aria.next":"Avanti","nav.current":"Vai al periodo attuale","msg.loading":"Caricamento statistiche…","msg.load_failed":"Impossibile caricare le statistiche.","msg.no_prefs":"La dashboard Energia di Home Assistant è ancora vuota. Questa scheda ne ricava la produzione dell'impianto fotovoltaico.","msg.open_energy":"Apri le impostazioni energia","msg.day_loading":"Caricamento andamento giornaliero…","msg.day_failed":"Andamento giornaliero non disponibile.","day.today":"Oggi, {date}","day.tomorrow":"Domani, {date}","label.month":"{month} {year}","label.since":"da {date}","fc.main":"Previsione","fc.compare":"Confronto","e.production":"Produzione","e.production_prev":"Produzione anno precedente","e.self_used":"autoconsumata","e.exported":"immessa in rete","e.consumption":"Consumo","e.import":"Prelievo rete","e.savings":"Risparmio","e.savings_prev":"Risparmio anno precedente","e.feed_revenue":"Ricavo da immissione","e.from_battery":"dalla batteria","e.from_grid":"dalla rete","e.soc":"SOC batteria","e.forecast":"Previsione {name}","kpi.revenue":"Ricavo {v}","kpi.cost":"Costo {v}","kpi.savings_sub":"energia propria + immissione","kpi.self_consumption":"Autoconsumo","kpi.autarky":"Autosufficienza","kpi.peak":"Picco","kpi.peak_at":"{p} kW alle {time}","kpi.yield_time":"Ore produttive","legend.cons_sun":"Consumo dal sole","legend.own_saved":"energia propria (risparmiata)","legend.import_paid":"Prelievo rete (pagato)","legend.hint":"Tocca una barra per i dettagli","tip.own_power":"energia propria","tip.without_pv":"senza FV sarebbe costato","tip.saved":"risparmiato","tip.paid":"pagato (prelievo rete)","tip.from_own":"da energia propria","tip.from_sun":"dal sole","tip.autarky":"Autosufficienza {n} %","tip.soc":"SOC batteria {n} %","tip.forecast_title":"{time} · Previsione","note.fc_partial":"{name} non calcola tutte le falde del tetto per questo giorno – quindi nessun valore.","note.fc_partial_main":"La previsione principale non calcola tutte le falde del tetto per questo giorno – quindi nessun valore.","note.fc_range":"{name} non arriva così lontano nel futuro.","note.fc_range_main":"La previsione principale non arriva così lontano nel futuro.","note.fc_two":"Due previsioni a confronto: {fs} e {om} spesso differiscono notevolmente.","note.fc_today":"Previsione di oggi: {list}.","note.fc_part":"{name} {kwh}","note.fc_part_rest":"{name} {kwh}, restano {rest}","note.fallback_day":"Prima dell'avvio dei contatori solari: produzione dal contatore di riserva, senza ripartizione della batteria (un contatore AC dell'inverter include anche la scarica della batteria).","note.res_5min":"Valori a 5 minuti","note.res_hour":"Valori orari (i valori a 5 minuti sono disponibili solo per gli ultimi giorni)","note.grid_bat":"{v} sono passati dalla rete alla batteria. Contano come prelievo dalla rete, non come energia propria.","note.meter_total":"Lettura complessiva dei contatori solari: {v}.","note.fallback_until":"Fino al {date} produzione dal contatore di riserva (un contatore AC dell'inverter include anche la scarica della batteria ed è quindi leggermente troppo alto).","note.partial_year":"* Anno non rilevato per intero.","note.price_cost":"Prezzo di prelievo di ogni ora dai costi che Home Assistant registra per ogni contatore di rete: costo ÷ kWh, cioè il prezzo valido allora.","note.price_mean":"Dove mancano i costi, vale la media oraria del sensore di prezzo.","note.price_now":"Dove mancano i costi, vale il prezzo impostato oggi per quel contatore di rete.","note.price_exp":"Prezzo di immissione di ogni ora dal compenso che Home Assistant registra: compenso ÷ kWh, cioè il prezzo valido allora. Dove manca, vale la media oraria del sensore di prezzo, altrimenti il prezzo di oggi.","note.price_loading":"Caricamento dei prezzi orari dell'energia…","card.name":"Statistiche FV","card.desc":"Produzione FV, consumi e risparmio: giorno, mese, anno, totale dalla dashboard energia"},
  "fr":{"view.day":"Jour","view.month":"Mois","view.year":"Année","view.total":"Total","aria.unit":"Unité","aria.prev":"Précédent","aria.next":"Suivant","nav.current":"Aller à la période actuelle","msg.loading":"Chargement des statistiques…","msg.load_failed":"Impossible de charger les statistiques.","msg.no_prefs":"Le tableau de bord Énergie de Home Assistant est encore vide. Cette carte y lit la production de l'installation photovoltaïque.","msg.open_energy":"Ouvrir les réglages énergie","msg.day_loading":"Chargement de la courbe du jour…","msg.day_failed":"Courbe du jour indisponible.","day.today":"Aujourd'hui, {date}","day.tomorrow":"Demain, {date}","label.month":"{month} {year}","label.since":"depuis {date}","fc.main":"Prévision","fc.compare":"Comparaison","e.production":"Production","e.production_prev":"Production année précédente","e.self_used":"autoconsommée","e.exported":"injectée","e.consumption":"Consommation","e.import":"Soutirage réseau","e.savings":"Économies","e.savings_prev":"Économies année précédente","e.feed_revenue":"Revenu d'injection","e.from_battery":"de la batterie","e.from_grid":"du réseau","e.soc":"SOC batterie","e.forecast":"Prévision {name}","kpi.revenue":"Revenu {v}","kpi.cost":"Coût {v}","kpi.savings_sub":"autoconsommation + injection","kpi.self_consumption":"Autoconsommation","kpi.autarky":"Autonomie","kpi.peak":"Pic","kpi.peak_at":"{p} kW à {time}","kpi.yield_time":"Plage de production","legend.cons_sun":"Consommation solaire","legend.own_saved":"autoconsommation (économisée)","legend.import_paid":"Soutirage réseau (payé)","legend.hint":"Touchez une barre pour voir le détail","tip.own_power":"autoconsommation","tip.without_pv":"aurait coûté sans PV","tip.saved":"économisé","tip.paid":"payé (soutirage réseau)","tip.from_own":"de l'autoproduction","tip.from_sun":"du soleil","tip.autarky":"Autonomie {n} %","tip.soc":"SOC batterie {n} %","tip.forecast_title":"{time} · Prévision","note.fc_partial":"{name} ne calcule pas tous les pans de toit pour ce jour – donc pas de valeur.","note.fc_partial_main":"La prévision principale ne calcule pas tous les pans de toit pour ce jour – donc pas de valeur.","note.fc_range":"{name} ne porte pas aussi loin dans le futur.","note.fc_range_main":"La prévision principale ne porte pas aussi loin dans le futur.","note.fc_two":"Deux prévisions à comparer : {fs} et {om} divergent souvent nettement.","note.fc_today":"Prévision du jour : {list}.","note.fc_part":"{name} {kwh}","note.fc_part_rest":"{name} {kwh}, encore {rest} à venir","note.fallback_day":"Avant la mise en service des compteurs solaires : production issue du compteur de secours, sans répartition batterie (un compteur AC d'onduleur inclut aussi la décharge de la batterie).","note.res_5min":"Valeurs toutes les 5 minutes","note.res_hour":"Valeurs horaires (les valeurs toutes les 5 minutes ne sont disponibles que pour les derniers jours)","note.grid_bat":"{v} sont allés du réseau vers la batterie. Ils comptent comme achat au réseau, pas comme votre production.","note.meter_total":"Index total des compteurs solaires : {v}.","note.fallback_until":"Jusqu'au {date}, production issue du compteur de secours (un compteur AC d'onduleur inclut aussi la décharge de la batterie et est donc légèrement trop élevé).","note.partial_year":"* Année pas entièrement enregistrée.","note.price_cost":"Prix de soutirage de chaque heure d'après les coûts que Home Assistant enregistre pour chaque compteur réseau : coût ÷ kWh, donc le prix en vigueur à ce moment-là.","note.price_mean":"Là où les coûts manquent, la moyenne horaire du capteur de prix est utilisée.","note.price_now":"Là où les coûts manquent, le prix actuellement saisi pour ce compteur réseau est utilisé.","note.price_exp":"Prix d'injection de chaque heure d'après la compensation enregistrée par Home Assistant : compensation ÷ kWh, donc le prix valable à ce moment-là. Là où elle manque, la moyenne horaire du capteur de prix est utilisée, sinon le prix d'aujourd'hui.","note.price_loading":"Chargement des prix horaires de l'électricité…","card.name":"Statistiques PV","card.desc":"Production PV, consommation et économies : jour, mois, année, total depuis le tableau de bord énergie"},
  "es":{"view.day":"Día","view.month":"Mes","view.year":"Año","view.total":"Total","aria.unit":"Unidad","aria.prev":"Anterior","aria.next":"Siguiente","nav.current":"Ir al periodo actual","msg.loading":"Cargando estadísticas…","msg.load_failed":"No se pudieron cargar las estadísticas.","msg.no_prefs":"El panel de Energía de Home Assistant todavía está vacío. Esta tarjeta lee de él lo que produce la instalación fotovoltaica.","msg.open_energy":"Abrir los ajustes de energía","msg.day_loading":"Cargando curva del día…","msg.day_failed":"Curva del día no disponible.","day.today":"Hoy, {date}","day.tomorrow":"Mañana, {date}","label.month":"{month} de {year}","label.since":"desde {date}","fc.main":"Previsión","fc.compare":"Comparación","e.production":"Producción","e.production_prev":"Producción del año anterior","e.self_used":"autoconsumida","e.exported":"inyectada","e.consumption":"Consumo","e.import":"Importación de red","e.savings":"Ahorro","e.savings_prev":"Ahorro del año anterior","e.feed_revenue":"Ingreso por inyección","e.from_battery":"de la batería","e.from_grid":"de la red","e.soc":"SOC batería","e.forecast":"Previsión {name}","kpi.revenue":"Ingreso {v}","kpi.cost":"Coste {v}","kpi.savings_sub":"energía propia + inyección","kpi.self_consumption":"Autoconsumo","kpi.autarky":"Autosuficiencia","kpi.peak":"Pico","kpi.peak_at":"{p} kW a las {time}","kpi.yield_time":"Horas de producción","legend.cons_sun":"Consumo solar","legend.own_saved":"energía propia (ahorrada)","legend.import_paid":"Importación de red (pagada)","legend.hint":"Toca una barra para ver detalles","tip.own_power":"energía propia","tip.without_pv":"sin FV habría costado","tip.saved":"ahorrado","tip.paid":"pagado (importación de red)","tip.from_own":"de energía propia","tip.from_sun":"del sol","tip.autarky":"Autosuficiencia {n} %","tip.soc":"SOC batería {n} %","tip.forecast_title":"{time} · Previsión","note.fc_partial":"{name} no calcula todas las superficies del tejado para este día – por eso no hay valor.","note.fc_partial_main":"La previsión principal no calcula todas las superficies del tejado para este día – por eso no hay valor.","note.fc_range":"{name} no llega tan lejos en el futuro.","note.fc_range_main":"La previsión principal no llega tan lejos en el futuro.","note.fc_two":"Dos previsiones para comparar: {fs} y {om} suelen diferir bastante.","note.fc_today":"Previsión de hoy: {list}.","note.fc_part":"{name} {kwh}","note.fc_part_rest":"{name} {kwh}, quedan {rest}","note.fallback_day":"Antes del inicio de los contadores solares: producción del contador de respaldo, sin desglose de batería (un contador AC del inversor incluye también la descarga de la batería).","note.res_5min":"Valores cada 5 minutos","note.res_hour":"Valores horarios (los valores cada 5 minutos solo están disponibles para los últimos días)","note.grid_bat":"{v} pasaron de la red a la batería. Cuentan como consumo de red, no como energía propia.","note.meter_total":"Lectura total de los contadores solares: {v}.","note.fallback_until":"Hasta el {date}, producción del contador de respaldo (un contador AC del inversor incluye también la descarga de la batería y por eso marca algo de más).","note.partial_year":"* Año no registrado por completo.","note.price_cost":"Precio de consumo de cada hora a partir de los costes que Home Assistant registra para cada contador de red: coste ÷ kWh, es decir, el precio vigente entonces.","note.price_mean":"Donde faltan costes, se usa la media horaria del sensor de precio.","note.price_now":"Donde faltan costes, se usa el precio configurado hoy para ese contador de red.","note.price_exp":"Precio de vertido de cada hora a partir de la compensación que registra Home Assistant: compensación ÷ kWh, es decir, el precio vigente en ese momento. Donde falta, se usa la media horaria del sensor de precio; si no, el precio de hoy.","note.price_loading":"Cargando los precios de la electricidad por hora…","card.name":"Estadísticas FV","card.desc":"Producción FV, consumo y ahorro: día, mes, año, total desde el panel de energía"},
  "pt":{"view.day":"Dia","view.month":"Mês","view.year":"Ano","view.total":"Total","aria.unit":"Unidade","aria.prev":"Anterior","aria.next":"Seguinte","nav.current":"Ir para o período atual","msg.loading":"A carregar estatísticas…","msg.load_failed":"Não foi possível carregar as estatísticas.","msg.no_prefs":"O painel Energia do Home Assistant ainda está vazio. Este cartão lê dele a produção da instalação fotovoltaica.","msg.open_energy":"Abrir as definições de energia","msg.day_loading":"A carregar a curva do dia…","msg.day_failed":"Curva do dia indisponível.","day.today":"Hoje, {date}","day.tomorrow":"Amanhã, {date}","label.month":"{month} de {year}","label.since":"desde {date}","fc.main":"Previsão","fc.compare":"Comparação","e.production":"Produção","e.production_prev":"Produção do ano anterior","e.self_used":"autoconsumida","e.exported":"injetada","e.consumption":"Consumo","e.import":"Importação da rede","e.savings":"Poupança","e.savings_prev":"Poupança do ano anterior","e.feed_revenue":"Receita de injeção","e.from_battery":"da bateria","e.from_grid":"da rede","e.soc":"SOC da bateria","e.forecast":"Previsão {name}","kpi.revenue":"Receita {v}","kpi.cost":"Custo {v}","kpi.savings_sub":"energia própria + injeção","kpi.self_consumption":"Autoconsumo","kpi.autarky":"Autossuficiência","kpi.peak":"Pico","kpi.peak_at":"{p} kW às {time}","kpi.yield_time":"Horas de produção","legend.cons_sun":"Consumo solar","legend.own_saved":"energia própria (poupada)","legend.import_paid":"Importação da rede (paga)","legend.hint":"Toque numa barra para ver detalhes","tip.own_power":"energia própria","tip.without_pv":"sem FV teria custado","tip.saved":"poupado","tip.paid":"pago (importação da rede)","tip.from_own":"de energia própria","tip.from_sun":"do sol","tip.autarky":"Autossuficiência {n} %","tip.soc":"SOC da bateria {n} %","tip.forecast_title":"{time} · Previsão","note.fc_partial":"{name} não calcula todas as superfícies do telhado para este dia – por isso sem valor.","note.fc_partial_main":"A previsão principal não calcula todas as superfícies do telhado para este dia – por isso sem valor.","note.fc_range":"{name} não chega tão longe no futuro.","note.fc_range_main":"A previsão principal não chega tão longe no futuro.","note.fc_two":"Duas previsões para comparação: {fs} e {om} divergem muitas vezes de forma significativa.","note.fc_today":"Previsão de hoje: {list}.","note.fc_part":"{name} {kwh}","note.fc_part_rest":"{name} {kwh}, faltam {rest}","note.fallback_day":"Antes do início dos contadores solares: produção do contador de reserva, sem repartição da bateria (um contador AC do inversor inclui também a descarga da bateria).","note.res_5min":"Valores de 5 em 5 minutos","note.res_hour":"Valores horários (os valores de 5 em 5 minutos só existem para os últimos dias)","note.grid_bat":"{v} foram da rede para a bateria. Contam como consumo da rede, não como energia própria.","note.meter_total":"Leitura total dos contadores solares: {v}.","note.fallback_until":"Até {date}, produção do contador de reserva (um contador AC do inversor inclui também a descarga da bateria e fica, por isso, um pouco alto demais).","note.partial_year":"* Ano não registado na totalidade.","note.price_cost":"Preço de consumo de cada hora a partir dos custos que o Home Assistant regista para cada contador de rede: custo ÷ kWh, ou seja, o preço em vigor na altura.","note.price_mean":"Onde faltam custos, usa-se a média horária do sensor de preço.","note.price_now":"Onde faltam custos, usa-se o preço definido hoje para esse contador de rede.","note.price_exp":"Preço de injeção de cada hora a partir da compensação que o Home Assistant regista: compensação ÷ kWh, ou seja, o preço válido nessa altura. Onde falta, usa-se a média horária do sensor de preço; caso contrário, o preço de hoje.","note.price_loading":"A carregar os preços da eletricidade por hora…","card.name":"Estatísticas FV","card.desc":"Produção FV, consumo e poupança: dia, mês, ano, total a partir do painel de energia"},
  "cs":{"view.day":"Den","view.month":"Měsíc","view.year":"Rok","view.total":"Celkem","aria.unit":"Jednotka","aria.prev":"Předchozí","aria.next":"Další","nav.current":"Přejít na aktuální období","msg.loading":"Načítání statistik…","msg.load_failed":"Statistiky se nepodařilo načíst.","msg.no_prefs":"Energetický panel Home Assistantu je zatím prázdný. Tato karta z něj čte výrobu fotovoltaiky.","msg.open_energy":"Otevřít nastavení energie","msg.day_loading":"Načítání denního průběhu…","msg.day_failed":"Denní průběh není k dispozici.","day.today":"Dnes, {date}","day.tomorrow":"Zítra, {date}","label.month":"{month} {year}","label.since":"{date} – dosud","fc.main":"Předpověď","fc.compare":"Srovnání","e.production":"Výroba","e.production_prev":"Výroba za předchozí rok","e.self_used":"využito doma","e.exported":"dodáno do sítě","e.consumption":"Spotřeba","e.import":"Odběr ze sítě","e.savings":"Úspora","e.savings_prev":"Úspora za předchozí rok","e.feed_revenue":"Příjem z dodávky do sítě","e.from_battery":"z baterie","e.from_grid":"ze sítě","e.soc":"SOC baterie","e.forecast":"Předpověď {name}","kpi.revenue":"Příjem {v}","kpi.cost":"Náklady {v}","kpi.savings_sub":"vlastní elektřina + dodávka","kpi.self_consumption":"Vlastní spotřeba","kpi.autarky":"Soběstačnost","kpi.peak":"Špička","kpi.peak_at":"{p} kW ({time})","kpi.yield_time":"Doba výroby","legend.cons_sun":"Spotřeba ze slunce","legend.own_saved":"vlastní elektřina (ušetřená)","legend.import_paid":"Odběr ze sítě (zaplacený)","legend.hint":"Klepnutím na sloupec zobrazíte podrobnosti","tip.own_power":"vlastní elektřina","tip.without_pv":"bez FV by to stálo","tip.saved":"ušetřeno","tip.paid":"zaplaceno (odběr ze sítě)","tip.from_own":"z vlastní elektřiny","tip.from_sun":"ze slunce","tip.autarky":"Soběstačnost {n} %","tip.soc":"SOC baterie {n} %","tip.forecast_title":"{time} · Předpověď","note.fc_partial":"{name} pro tento den nepočítá všechny střešní plochy – proto bez hodnoty.","note.fc_partial_main":"Hlavní předpověď pro tento den nepočítá všechny střešní plochy – proto bez hodnoty.","note.fc_range":"{name} nesahá tak daleko do budoucnosti.","note.fc_range_main":"Hlavní předpověď nesahá tak daleko do budoucnosti.","note.fc_two":"Dvě předpovědi pro srovnání: {fs} a {om} se často výrazně liší.","note.fc_today":"Předpověď na dnešek: {list}.","note.fc_part":"{name} {kwh}","note.fc_part_rest":"{name} {kwh}, zbývá {rest}","note.fallback_day":"Před spuštěním solárních elektroměrů: výroba z náhradního elektroměru, bez rozdělení podle baterie (AC elektroměr střídače zahrnuje i vybíjení baterie).","note.res_5min":"5minutové hodnoty","note.res_hour":"Hodinové hodnoty (5minutové hodnoty jsou k dispozici jen za posledních několik dní)","note.grid_bat":"{v} šlo ze sítě do baterie. Počítá se jako odběr ze sítě, ne jako vlastní elektřina.","note.meter_total":"Celkový stav solárních elektroměrů: {v}.","note.fallback_until":"Do {date} výroba z náhradního elektroměru (AC elektroměr střídače zahrnuje i vybíjení baterie, a proto ukazuje o něco více).","note.partial_year":"* Rok není zaznamenán celý.","note.price_cost":"Cena odběru v každé hodině z nákladů, které Home Assistant zaznamenává pro každý síťový měřič: náklady ÷ kWh, tedy tehdy platná cena.","note.price_mean":"Kde náklady chybí, platí hodinový průměr cenového senzoru.","note.price_now":"Kde náklady chybí, platí cena, která je dnes zadaná u daného síťového měřiče.","note.price_exp":"Výkupní cena v každé hodině z odměny, kterou Home Assistant zaznamenává: odměna ÷ kWh, tedy cena platná v té době. Kde chybí, platí hodinový průměr cenového senzoru, jinak dnešní cena.","note.price_loading":"Načítání hodinových cen elektřiny…","card.name":"Statistika FV","card.desc":"Výroba FV, spotřeba a úspora: den, měsíc, rok, celkem z energetického panelu"},
  "pl":{"view.day":"Dzień","view.month":"Miesiąc","view.year":"Rok","view.total":"Łącznie","aria.unit":"Jednostka","aria.prev":"Poprzedni","aria.next":"Następny","nav.current":"Przejdź do bieżącego okresu","msg.loading":"Wczytywanie statystyk…","msg.load_failed":"Nie udało się wczytać statystyk.","msg.no_prefs":"Panel Energia w Home Assistant jest jeszcze pusty. Ta karta odczytuje z niego produkcję instalacji fotowoltaicznej.","msg.open_energy":"Otwórz ustawienia energii","msg.day_loading":"Wczytywanie przebiegu dnia…","msg.day_failed":"Przebieg dnia niedostępny.","day.today":"Dziś, {date}","day.tomorrow":"Jutro, {date}","label.month":"{month} {year}","label.since":"od {date}","fc.main":"Prognoza","fc.compare":"Porównanie","e.production":"Produkcja","e.production_prev":"Produkcja w poprzednim roku","e.self_used":"zużyte w domu","e.exported":"oddane do sieci","e.consumption":"Zużycie","e.import":"Pobór z sieci","e.savings":"Oszczędność","e.savings_prev":"Oszczędność w poprzednim roku","e.feed_revenue":"Przychód z oddanej energii","e.from_battery":"z baterii","e.from_grid":"z sieci","e.soc":"SOC baterii","e.forecast":"Prognoza {name}","kpi.revenue":"Przychód {v}","kpi.cost":"Koszt {v}","kpi.savings_sub":"własna + oddana energia","kpi.self_consumption":"Autokonsumpcja","kpi.autarky":"Autarkia","kpi.peak":"Szczyt","kpi.peak_at":"{p} kW o {time}","kpi.yield_time":"Czas produkcji","legend.cons_sun":"Zużycie ze słońca","legend.own_saved":"własna energia (zaoszczędzona)","legend.import_paid":"Pobór z sieci (opłacony)","legend.hint":"Dotknij słupka, aby zobaczyć szczegóły","tip.own_power":"własna energia","tip.without_pv":"bez PV kosztowałoby","tip.saved":"zaoszczędzone","tip.paid":"zapłacone (pobór z sieci)","tip.from_own":"z własnej energii","tip.from_sun":"ze słońca","tip.autarky":"Autarkia {n} %","tip.soc":"SOC baterii {n} %","tip.forecast_title":"{time} · Prognoza","note.fc_partial":"{name} nie oblicza dla tego dnia wszystkich połaci dachu – dlatego brak wartości.","note.fc_partial_main":"Główna prognoza nie oblicza dla tego dnia wszystkich połaci dachu – dlatego brak wartości.","note.fc_range":"{name} nie sięga tak daleko w przyszłość.","note.fc_range_main":"Główna prognoza nie sięga tak daleko w przyszłość.","note.fc_two":"Dwie prognozy do porównania: {fs} i {om} często wyraźnie się różnią.","note.fc_today":"Prognoza na dziś: {list}.","note.fc_part":"{name} {kwh}","note.fc_part_rest":"{name} {kwh}, pozostało {rest}","note.fallback_day":"Przed uruchomieniem liczników PV: produkcja z licznika zastępczego, bez podziału na baterię (licznik AC falownika obejmuje też rozładowanie baterii).","note.res_5min":"Wartości 5-minutowe","note.res_hour":"Wartości godzinowe (wartości 5-minutowe są dostępne tylko dla ostatnich dni)","note.grid_bat":"{v} trafiło z sieci do baterii. Liczy się to jako pobór z sieci, a nie jako własna energia.","note.meter_total":"Łączny stan liczników PV: {v}.","note.fallback_until":"Do {date} produkcja z licznika zastępczego (licznik AC falownika obejmuje też rozładowanie baterii i dlatego wskazuje nieco za dużo).","note.partial_year":"* Rok nie został zarejestrowany w całości.","note.price_cost":"Cena poboru w każdej godzinie z kosztów, które Home Assistant zapisuje dla każdego licznika sieci: koszt ÷ kWh, czyli cena obowiązująca wtedy.","note.price_mean":"Gdzie brakuje kosztów, obowiązuje średnia godzinowa czujnika ceny.","note.price_now":"Gdzie brakuje kosztów, obowiązuje cena wpisana dziś dla danego licznika sieci.","note.price_exp":"Cena za oddaną energię w każdej godzinie z wynagrodzenia zapisywanego przez Home Assistant: wynagrodzenie ÷ kWh, czyli cena obowiązująca w tamtym czasie. Gdzie go brakuje, obowiązuje średnia godzinowa czujnika ceny, a w przeciwnym razie cena dzisiejsza.","note.price_loading":"Ładowanie godzinowych cen energii…","card.name":"Statystyka PV","card.desc":"Produkcja PV, zużycie i oszczędność: dzień, miesiąc, rok, łącznie z panelu energii"},
  "sl":{"view.day":"Dan","view.month":"Mesec","view.year":"Leto","view.total":"Skupaj","aria.unit":"Enota","aria.prev":"Prejšnje","aria.next":"Naslednje","nav.current":"Na trenutno obdobje","msg.loading":"Nalaganje statistike…","msg.load_failed":"Statistike ni bilo mogoče naložiti.","msg.no_prefs":"Nadzorna plošča Energija v Home Assistantu je še prazna. Ta kartica iz nje bere proizvodnjo sončne elektrarne.","msg.open_energy":"Odpri nastavitve energije","msg.day_loading":"Nalaganje dnevnega poteka…","msg.day_failed":"Dnevni potek ni na voljo.","day.today":"Danes, {date}","day.tomorrow":"Jutri, {date}","label.month":"{month} {year}","label.since":"od {date}","fc.main":"Napoved","fc.compare":"Primerjava","e.production":"Proizvodnja","e.production_prev":"Proizvodnja v prejšnjem letu","e.self_used":"porabljeno doma","e.exported":"oddano v omrežje","e.consumption":"Poraba","e.import":"Odjem iz omrežja","e.savings":"Prihranek","e.savings_prev":"Prihranek v prejšnjem letu","e.feed_revenue":"Prihodek od oddane energije","e.from_battery":"iz baterije","e.from_grid":"iz omrežja","e.soc":"SOC baterije","e.forecast":"Napoved {name}","kpi.revenue":"Prihodek {v}","kpi.cost":"Stroški {v}","kpi.savings_sub":"lastna elektrika + oddaja","kpi.self_consumption":"Lastna poraba","kpi.autarky":"Samooskrbnost","kpi.peak":"Konica","kpi.peak_at":"{p} kW ob {time}","kpi.yield_time":"Čas proizvodnje","legend.cons_sun":"Poraba iz sončne elektrarne","legend.own_saved":"lastna elektrika (prihranjena)","legend.import_paid":"Odjem iz omrežja (plačan)","legend.hint":"Za podrobnosti tapnite stolpec","tip.own_power":"lastna elektrika","tip.without_pv":"brez sončne elektrarne bi stalo","tip.saved":"prihranjeno","tip.paid":"plačano (odjem iz omrežja)","tip.from_own":"iz lastne elektrike","tip.from_sun":"iz sončne elektrarne","tip.autarky":"Samooskrbnost {n} %","tip.soc":"SOC baterije {n} %","tip.forecast_title":"{time} · Napoved","note.fc_partial":"{name} za ta dan ne izračuna vseh strešnih ploskev – zato brez vrednosti.","note.fc_partial_main":"Glavna napoved za ta dan ne izračuna vseh strešnih ploskev – zato brez vrednosti.","note.fc_range":"{name} ne seže tako daleč v prihodnost.","note.fc_range_main":"Glavna napoved ne seže tako daleč v prihodnost.","note.fc_two":"Dve napovedi za primerjavo: {fs} in {om} se pogosto precej razlikujeta.","note.fc_today":"Napoved za danes: {list}.","note.fc_part":"{name} {kwh}","note.fc_part_rest":"{name} {kwh}, še {rest}","note.fallback_day":"Pred zagonom števcev sončne elektrarne: proizvodnja iz nadomestnega števca, brez delitve na baterijo (števec AC razsmernika vključuje tudi praznjenje baterije).","note.res_5min":"5-minutne vrednosti","note.res_hour":"Urne vrednosti (5-minutne vrednosti so na voljo le za zadnje dni)","note.grid_bat":"{v} je šlo iz omrežja v baterijo. To šteje kot odjem iz omrežja, ne kot lastna elektrika.","note.meter_total":"Skupno stanje števcev sončne elektrarne: {v}.","note.fallback_until":"Do {date} proizvodnja iz nadomestnega števca (števec AC razsmernika vključuje tudi praznjenje baterije in je zato nekoliko previsok).","note.partial_year":"* Leto ni v celoti zajeto.","note.price_cost":"Cena odjema v vsaki uri iz stroškov, ki jih Home Assistant beleži za vsak omrežni števec: stroški ÷ kWh, torej takrat veljavna cena.","note.price_mean":"Kjer stroški manjkajo, velja urno povprečje senzorja cene.","note.price_now":"Kjer stroški manjkajo, velja cena, ki je danes vpisana pri tem omrežnem števcu.","note.price_exp":"Odkupna cena v vsaki uri iz nadomestila, ki ga beleži Home Assistant: nadomestilo ÷ kWh, torej cena, ki je veljala takrat. Kjer manjka, velja urno povprečje senzorja cene, sicer današnja cena.","note.price_loading":"Nalaganje urnih cen elektrike…","card.name":"Statistika FV","card.desc":"Proizvodnja FV, poraba in prihranek: dan, mesec, leto, skupaj iz energijske nadzorne plošče"},
  "hr":{"view.day":"Dan","view.month":"Mjesec","view.year":"Godina","view.total":"Ukupno","aria.unit":"Jedinica","aria.prev":"Prethodno","aria.next":"Sljedeće","nav.current":"Na trenutačno razdoblje","msg.loading":"Učitavanje statistike…","msg.load_failed":"Statistiku nije moguće učitati.","msg.no_prefs":"Nadzorna ploča Energija u Home Assistantu još je prazna. Ova kartica iz nje čita proizvodnju fotonaponske elektrane.","msg.open_energy":"Otvori postavke energije","msg.day_loading":"Učitavanje dnevnog tijeka…","msg.day_failed":"Dnevni tijek nije dostupan.","day.today":"Danas, {date}","day.tomorrow":"Sutra, {date}","label.month":"{month} {year}.","label.since":"od {date}","fc.main":"Prognoza","fc.compare":"Usporedba","e.production":"Proizvodnja","e.production_prev":"Proizvodnja prethodne godine","e.self_used":"iskorišteno u kući","e.exported":"predano u mrežu","e.consumption":"Potrošnja","e.import":"Preuzeto iz mreže","e.savings":"Ušteda","e.savings_prev":"Ušteda prethodne godine","e.feed_revenue":"Prihod od predane energije","e.from_battery":"iz baterije","e.from_grid":"iz mreže","e.soc":"SOC baterije","e.forecast":"Prognoza {name}","kpi.revenue":"Prihod {v}","kpi.cost":"Trošak {v}","kpi.savings_sub":"vlastita + predana energija","kpi.self_consumption":"Vlastita potrošnja","kpi.autarky":"Samodostatnost","kpi.peak":"Vršna snaga","kpi.peak_at":"{p} kW u {time}","kpi.yield_time":"Sati proizvodnje","legend.cons_sun":"Potrošnja iz sunčane elektrane","legend.own_saved":"vlastita energija (ušteđena)","legend.import_paid":"Preuzeto iz mreže (plaćeno)","legend.hint":"Dodirnite stupac za pojedinosti","tip.own_power":"vlastita energija","tip.without_pv":"bez sunčane elektrane koštalo bi","tip.saved":"ušteđeno","tip.paid":"plaćeno (preuzeto iz mreže)","tip.from_own":"iz vlastite energije","tip.from_sun":"iz sunčane elektrane","tip.autarky":"Samodostatnost {n} %","tip.soc":"SOC baterije {n} %","tip.forecast_title":"{time} · Prognoza","note.fc_partial":"{name} za ovaj dan ne izračunava sve krovne plohe – stoga bez vrijednosti.","note.fc_partial_main":"Glavna prognoza za ovaj dan ne izračunava sve krovne plohe – stoga bez vrijednosti.","note.fc_range":"{name} ne seže tako daleko u budućnost.","note.fc_range_main":"Glavna prognoza ne seže tako daleko u budućnost.","note.fc_two":"Dvije prognoze za usporedbu: {fs} i {om} često se znatno razlikuju.","note.fc_today":"Prognoza za danas: {list}.","note.fc_part":"{name} {kwh}","note.fc_part_rest":"{name} {kwh}, još {rest}","note.fallback_day":"Prije pokretanja brojila sunčane elektrane: proizvodnja iz zamjenskog brojila, bez raspodjele na bateriju (AC brojilo izmjenjivača uključuje i pražnjenje baterije).","note.res_5min":"5-minutne vrijednosti","note.res_hour":"Satne vrijednosti (5-minutne vrijednosti dostupne su samo za posljednjih nekoliko dana)","note.grid_bat":"{v} je otišlo iz mreže u bateriju. To se računa kao preuzimanje iz mreže, a ne kao vlastita energija.","note.meter_total":"Ukupno stanje brojila sunčane elektrane: {v}.","note.fallback_until":"Do {date} proizvodnja iz zamjenskog brojila (AC brojilo izmjenjivača uključuje i pražnjenje baterije pa je tada nešto previsoko).","note.partial_year":"* Godina nije u potpunosti zabilježena.","note.price_cost":"Cijena preuzimanja u svakom satu iz troškova koje Home Assistant bilježi za svako mrežno brojilo: trošak ÷ kWh, dakle tada važeća cijena.","note.price_mean":"Gdje troškovi nedostaju, vrijedi satni prosjek senzora cijene.","note.price_now":"Gdje troškovi nedostaju, vrijedi cijena koja je danas upisana za to mrežno brojilo.","note.price_exp":"Otkupna cijena u svakom satu iz naknade koju bilježi Home Assistant: naknada ÷ kWh, dakle cijena koja je tada vrijedila. Gdje nedostaje, vrijedi satni prosjek senzora cijene, inače današnja cijena.","note.price_loading":"Učitavanje satnih cijena struje…","card.name":"Statistika FN","card.desc":"Proizvodnja FN, potrošnja i ušteda: dan, mjesec, godina, ukupno iz nadzorne ploče energije"},
  "sk":{"view.day":"Deň","view.month":"Mesiac","view.year":"Rok","view.total":"Celkom","aria.unit":"Jednotka","aria.prev":"Predchádzajúce","aria.next":"Ďalšie","nav.current":"Prejsť na aktuálne obdobie","msg.loading":"Načítavajú sa štatistiky…","msg.load_failed":"Štatistiky sa nepodarilo načítať.","msg.no_prefs":"Energetický panel Home Assistanta je zatiaľ prázdny. Táto karta z neho číta výrobu fotovoltiky.","msg.open_energy":"Otvoriť nastavenia energie","msg.day_loading":"Načítava sa denný priebeh…","msg.day_failed":"Denný priebeh nie je k dispozícii.","day.today":"Dnes, {date}","day.tomorrow":"Zajtra, {date}","label.month":"{month} {year}","label.since":"od {date}","fc.main":"Predpoveď","fc.compare":"Porovnanie","e.production":"Výroba","e.production_prev":"Výroba za predchádzajúci rok","e.self_used":"využité doma","e.exported":"dodané do siete","e.consumption":"Spotreba","e.import":"Odber zo siete","e.savings":"Úspora","e.savings_prev":"Úspora za predchádzajúci rok","e.feed_revenue":"Príjem z dodávky do siete","e.from_battery":"z batérie","e.from_grid":"zo siete","e.soc":"SOC batérie","e.forecast":"Predpoveď {name}","kpi.revenue":"Príjem {v}","kpi.cost":"Náklady {v}","kpi.savings_sub":"vlastná elektrina + dodávka","kpi.self_consumption":"Vlastná spotreba","kpi.autarky":"Sebestačnosť","kpi.peak":"Špička","kpi.peak_at":"{p} kW o {time}","kpi.yield_time":"Čas výroby","legend.cons_sun":"Spotreba zo slnka","legend.own_saved":"vlastná elektrina (ušetrená)","legend.import_paid":"Odber zo siete (zaplatený)","legend.hint":"Ťuknutím na stĺpec zobrazíte podrobnosti","tip.own_power":"vlastná elektrina","tip.without_pv":"bez FV by to stálo","tip.saved":"ušetrené","tip.paid":"zaplatené (odber zo siete)","tip.from_own":"z vlastnej elektriny","tip.from_sun":"zo slnka","tip.autarky":"Sebestačnosť {n} %","tip.soc":"SOC batérie {n} %","tip.forecast_title":"{time} · Predpoveď","note.fc_partial":"{name} pre tento deň nepočíta všetky strešné plochy – preto bez hodnoty.","note.fc_partial_main":"Hlavná predpoveď pre tento deň nepočíta všetky strešné plochy – preto bez hodnoty.","note.fc_range":"{name} nesiaha tak ďaleko do budúcnosti.","note.fc_range_main":"Hlavná predpoveď nesiaha tak ďaleko do budúcnosti.","note.fc_two":"Dve predpovede na porovnanie: {fs} a {om} sa často výrazne líšia.","note.fc_today":"Predpoveď na dnes: {list}.","note.fc_part":"{name} {kwh}","note.fc_part_rest":"{name} {kwh}, zostáva {rest}","note.fallback_day":"Pred spustením solárnych elektromerov: výroba z náhradného elektromera, bez rozdelenia podľa batérie (AC elektromer meniča zahŕňa aj vybíjanie batérie).","note.res_5min":"5-minútové hodnoty","note.res_hour":"Hodinové hodnoty (5-minútové hodnoty sú k dispozícii len za posledné dni)","note.grid_bat":"{v} išlo zo siete do batérie. Počíta sa to ako odber zo siete, nie ako vlastná elektrina.","note.meter_total":"Celkový stav solárnych elektromerov: {v}.","note.fallback_until":"Do {date} výroba z náhradného elektromera (AC elektromer meniča zahŕňa aj vybíjanie batérie, a preto ukazuje o niečo viac).","note.partial_year":"* Rok nie je zaznamenaný celý.","note.price_cost":"Cena odberu v každej hodine z nákladov, ktoré Home Assistant zaznamenáva pre každý sieťový merač: náklady ÷ kWh, teda vtedy platná cena.","note.price_mean":"Kde náklady chýbajú, platí hodinový priemer cenového senzora.","note.price_now":"Kde náklady chýbajú, platí cena, ktorá je dnes zadaná pri danom sieťovom merači.","note.price_exp":"Výkupná cena v každej hodine z odmeny, ktorú Home Assistant zaznamenáva: odmena ÷ kWh, teda cena platná v tom čase. Kde chýba, platí hodinový priemer cenového senzora, inak dnešná cena.","note.price_loading":"Načítavajú sa hodinové ceny elektriny…","card.name":"Štatistika FV","card.desc":"Výroba FV, spotreba a úspora: deň, mesiac, rok, spolu z energetického panela"},
  "nl":{"view.day":"Dag","view.month":"Maand","view.year":"Jaar","view.total":"Totaal","aria.unit":"Eenheid","aria.prev":"Vorige","aria.next":"Volgende","nav.current":"Naar huidige periode","msg.loading":"Statistieken laden…","msg.load_failed":"Statistieken konden niet worden geladen.","msg.no_prefs":"Het energiedashboard van Home Assistant is nog leeg. Deze kaart leest daaruit wat de zonnepanelen opwekken.","msg.open_energy":"Energie-instellingen openen","msg.day_loading":"Dagverloop laden…","msg.day_failed":"Dagverloop niet beschikbaar.","day.today":"Vandaag, {date}","day.tomorrow":"Morgen, {date}","label.month":"{month} {year}","label.since":"sinds {date}","fc.main":"Prognose","fc.compare":"Vergelijking","e.production":"Productie","e.production_prev":"Productie voorgaand jaar","e.self_used":"zelf gebruikt","e.exported":"teruggeleverd","e.consumption":"Verbruik","e.import":"Netafname","e.savings":"Besparing","e.savings_prev":"Besparing voorgaand jaar","e.feed_revenue":"Terugleveropbrengst","e.from_battery":"uit batterij","e.from_grid":"uit net","e.soc":"Batterij-SOC","e.forecast":"Prognose {name}","kpi.revenue":"Opbrengst {v}","kpi.cost":"Kosten {v}","kpi.savings_sub":"eigen stroom + teruglevering","kpi.self_consumption":"Eigen verbruik","kpi.autarky":"Zelfvoorziening","kpi.peak":"Piek","kpi.peak_at":"{p} kW om {time}","kpi.yield_time":"Productietijd","legend.cons_sun":"Verbruik uit zon","legend.own_saved":"eigen stroom (bespaard)","legend.import_paid":"Netafname (betaald)","legend.hint":"Tik op een staaf voor details","tip.own_power":"eigen stroom","tip.without_pv":"had zonder PV gekost","tip.saved":"bespaard","tip.paid":"betaald (netafname)","tip.from_own":"uit eigen stroom","tip.from_sun":"uit zon","tip.autarky":"Zelfvoorziening {n} %","tip.soc":"Batterij-SOC {n} %","tip.forecast_title":"{time} · Prognose","note.fc_partial":"{name} berekent voor deze dag niet alle dakvlakken – daarom geen waarde.","note.fc_partial_main":"De hoofdprognose berekent voor deze dag niet alle dakvlakken – daarom geen waarde.","note.fc_range":"{name} reikt niet zo ver in de toekomst.","note.fc_range_main":"De hoofdprognose reikt niet zo ver in de toekomst.","note.fc_two":"Twee prognoses ter vergelijking: {fs} en {om} wijken vaak duidelijk van elkaar af.","note.fc_today":"Prognose voor vandaag: {list}.","note.fc_part":"{name} {kwh}","note.fc_part_rest":"{name} {kwh}, nog {rest}","note.fallback_day":"Vóór de start van de zonnemeters: productie uit de reservemeter, zonder batterijverdeling (een AC-meter van de omvormer bevat ook de batterijontlading).","note.res_5min":"5-minutenwaarden","note.res_hour":"Uurwaarden (5-minutenwaarden zijn er alleen voor de laatste dagen)","note.grid_bat":"{v} ging van het net naar de batterij. Dat telt als afname van het net, niet als eigen stroom.","note.meter_total":"Totale meterstand van de zonnemeters: {v}.","note.fallback_until":"Tot {date} productie uit de reservemeter (een AC-meter van de omvormer bevat ook de batterijontlading en is dan iets te hoog).","note.partial_year":"* Jaar niet volledig geregistreerd.","note.price_cost":"Afnameprijs van elk uur uit de kosten die Home Assistant per netmeter vastlegt: kosten ÷ kWh, dus de prijs die toen gold.","note.price_mean":"Waar kosten ontbreken, geldt het uurgemiddelde van de prijssensor.","note.price_now":"Waar kosten ontbreken, geldt de prijs die vandaag bij die netmeter is ingevuld.","note.price_exp":"Terugleverprijs van elk uur uit de vergoeding die Home Assistant bijhoudt: vergoeding ÷ kWh, dus de prijs die toen gold. Waar die ontbreekt, geldt het uurgemiddelde van de prijssensor, anders de prijs van vandaag.","note.price_loading":"Stroomprijzen per uur worden geladen…","card.name":"PV-statistiek","card.desc":"PV-opbrengst, verbruik en besparing: dag, maand, jaar, totaal uit het energiedashboard"}
};
// I18N-END
// Sprache: Konfiguration `language` (auto = HA), sonst hass.locale.language; Grundsprache; unbekannt → en (B-202, vorher de); qps = Prüfsprache
function pvsLang(config, hass) {
  const want = String((config && config.language && config.language !== "auto" ? config.language
    : hass && ((hass.locale && hass.locale.language) || hass.language)) || "de").toLowerCase();
  const base = want.split(/[-_]/)[0];
  return base === "qps" ? "qps" : PVS_I18N[base] ? base : "en";
}
function pvsT(lang, key, vars) {
  let v = (PVS_I18N[lang] && PVS_I18N[lang][key]) ?? PVS_I18N.de[key];
  if (v == null) return key;
  if (typeof v === "object") {
    let cat = "other";
    try { cat = new Intl.PluralRules(lang === "qps" ? "de" : lang).select(Number(vars && vars.n)); } catch (e) { /* egal */ }
    v = v[cat] ?? v.other;
  }
  const s = String(v).replace(/\{(\w+)\}/g, (m, k) => (vars && vars[k] != null ? vars[k] : m));
  return lang === "qps" ? `⟦${s}⟧` : s;
}
// Monatsnamen [lang, kurz]: Deutsch wie bisher (Österreich: Jänner/Jän), andere Sprachen über Intl
function pvsMonths(lang, at) {
  if (lang !== "de" && lang !== "qps") {
    try {
      const f = (month) => { const x = new Intl.DateTimeFormat(lang, { month, timeZone: "UTC" }); return Array.from({ length: 12 }, (_, i) => x.format(new Date(Date.UTC(2024, i, 1)))); };
      return [f("long"), f("short")];
    } catch (e) { /* unbekannt → Deutsch */ }
  }
  return at ? [["Jänner", ...PVS_MON_DE.slice(1)], ["Jän", ...PVS_MONS_DE.slice(1)]] : [PVS_MON_DE, PVS_MONS_DE];
}

/* ---------- Datum in der HA-Zeitzone ---------- */
const pvsKey = (ms, tz) => new Intl.DateTimeFormat("en-CA", { timeZone: tz, year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date(ms));
function pvsOffsetMin(ms, tz) {
  const p = {};
  for (const x of new Intl.DateTimeFormat("en-US", { timeZone: tz, hourCycle: "h23", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit" }).formatToParts(new Date(ms))) p[x.type] = x.value;
  return (Date.UTC(+p.year, +p.month - 1, +p.day, +p.hour, +p.minute, +p.second) - ms) / 60000;
}
function pvsMidnight(key, tz) {
  const [y, m, d] = key.split("-").map(Number);
  const guess = Date.UTC(y, m - 1, d);
  let ms = guess - pvsOffsetMin(guess, tz) * 60000;
  ms = guess - pvsOffsetMin(ms, tz) * 60000; // Sommerzeit-Wechsel sauber treffen
  return ms;
}
function pvsAddDays(key, n) {
  const [y, m, d] = key.split("-").map(Number);
  const t = new Date(Date.UTC(y, m - 1, d + n));
  return t.toISOString().slice(0, 10);
}
const pvsDaysInMonth = (y, m) => new Date(Date.UTC(y, m, 0)).getUTCDate(); // m: 1..12
/* Wert einer Prognose-Kurve zum Zeitpunkt ms (Punkte [ms, W], linear dazwischen, außerhalb 0) */
function pvsAt(pts, ms) {
  if (!pts || !pts.length || ms <= pts[0][0] || ms >= pts[pts.length - 1][0]) return 0;
  let lo = 0, hi = pts.length - 1;
  while (hi - lo > 1) { const m = (lo + hi) >> 1; if (pts[m][0] <= ms) lo = m; else hi = m; }
  const [t0, v0] = pts[lo], [t1, v1] = pts[hi];
  return t1 === t0 ? v0 : v0 + ((v1 - v0) * (ms - t0)) / (t1 - t0);
}

// >>> stundenpreis (Bezugspreis je Stunde, Quelle cards/stundenpreis/stundenpreis.js, eingesetzt von tools/stundenpreis_sync.py – nicht hier ändern)
const PVS_HP = (() => {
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

class PvStatistikCard extends HTMLElement {
  static getStubConfig() { return { fallback_production: "", soc_entity: "" }; }

  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._view = "tag";
    this._daily = null;      // Map Tag -> {pv, imp, exp, bin, bout, fb}
    this._dayCache = new Map();
    this._loadedAt = 0;
    this._busy = false;
    this._err = null;
  }

  setConfig(config) {
    const c = JSON.parse(JSON.stringify(config || {}));
    c.colors = { ...PVS_DEFAULT_COLORS, ...(c.colors || {}) };
    if (c.default_view && PVS_VIEWS.some(([v]) => v === c.default_view)) this._view = c.default_view;
    this._unit = c.default_unit === "eur" ? "eur" : "kwh";
    this._config = c;
    this._daily = null;
    this._dayCache.clear();
    this._idsCache = null;
    this._hm = null; this._hp = null; this._hmInfo = null; // Bezugspreis je Stunde (nur bei mehreren Netz-Zählern usw.)
    this._he = null; // Einspeisepreis je Tag, nach kWh der Stunden gewichtet (nur wenn er sich ändert)
    this._fc = null; this._fcAt = 0; this._omCache = null;
    this._loadedAt = 0;
    this._build();
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    this._tz = (hass.config && hass.config.time_zone) || Intl.DateTimeFormat().resolvedOptions().timeZone;
    this._lang = (hass.locale && hass.locale.language) || hass.language || "de"; // Zahlen und Datum
    const lng = pvsLang(this._config, hass);                                     // Texte der Karte
    // Österreich: Jänner/Jän (nur Deutsch); Währung aus den HA-Einstellungen
    const at = hass.config && hass.config.country === "AT";
    const monKey = `${lng}|${at}`;
    if (monKey !== this._monKey) { this._monKey = monKey; [this._mon, this._mons] = pvsMonths(lng, at); }
    this._cur = (hass.config && hass.config.currency) || "EUR";
    try { this._curSym = new Intl.NumberFormat(this._lang, { style: "currency", currency: this._cur }).formatToParts(0).find((x) => x.type === "currency").value; }
    catch (e) { this._curSym = this._cur; }
    // Sprache erst mit hass bekannt: bei Wechsel (auch beim ersten Mal) neu beschriften
    if (lng !== this._lng) { this._lng = lng; if (this._config) this._build(); }
    if (first) { this._anchor = pvsKey(Date.now(), this._tz); this._load(); }
    else if (Date.now() - this._loadedAt > 10 * 60 * 1000) this._load(true);
  }

  _t(key, vars) { return pvsT(this._lng || "de", key, vars); }

  getCardSize() { return 7; }
  getGridOptions() { return { columns: 12, min_columns: 6, rows: "auto" }; }

  connectedCallback() {
    // nur bei Wechsel schmal/breit neu zeichnen – Höhenänderungen dürfen keine Schleife auslösen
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
  _kwh(v) { const a = Math.abs(v || 0); return a >= 1000 ? `${this._n(v / 1000, 2)} MWh` : `${this._n(v, a >= 100 ? 0 : 1)} kWh`; }

  /* ---------- Daten ---------- */
  async _ids() {
    if (this._idsCache && !this._idsCache.none) return this._idsCache; // noch leer: beim nächsten Laden wieder fragen
    // Wer das Energie-Dashboard nie eingerichtet hat, bekommt von Home Assistant einen Fehler statt einer leeren Liste (B-258)
    const prefs = await this._hass.callWS({ type: "energy/get_prefs" }).catch((e) => { if (e && e.code === "not_found") return {}; throw e; });
    const ids = { pv: [], imp: [], exp: [], bin: [], bout: [], fc: [], priceImp: null, priceExp: null, priceImpEntity: null, priceExpEntity: null };
    for (const s of prefs.energy_sources || []) {
      if (s.type === "solar") { ids.pv.push(s.stat_energy_from); (s.config_entry_solar_forecast || []).forEach((f) => { if (!ids.fc.includes(f)) ids.fc.push(f); }); }
      if (s.type === "battery") { ids.bout.push(s.stat_energy_from); ids.bin.push(s.stat_energy_to); }
      if (s.type === "grid") {
        if (s.stat_energy_from) ids.imp.push(s.stat_energy_from);
        if (s.stat_energy_to) ids.exp.push(s.stat_energy_to);
        (s.flow_from || []).forEach((f) => { ids.imp.push(f.stat_energy_from); if (ids.priceImp == null && f.number_energy_price != null) ids.priceImp = f.number_energy_price; });
        (s.flow_to || []).forEach((f) => { ids.exp.push(f.stat_energy_to); if (ids.priceExp == null && f.number_energy_price != null) ids.priceExp = f.number_energy_price; });
        if (s.number_energy_price != null) ids.priceImp = s.number_energy_price;
        if (s.number_energy_price_export != null) ids.priceExp = s.number_energy_price_export;
        if (s.entity_energy_price) ids.priceImpEntity = s.entity_energy_price;
        if (s.entity_energy_price_export) ids.priceExpEntity = s.entity_energy_price_export;
        (s.flow_from || []).forEach((f) => { if (!ids.priceImpEntity && f.entity_energy_price) ids.priceImpEntity = f.entity_energy_price; });
        (s.flow_to || []).forEach((f) => { if (!ids.priceExpEntity && f.entity_energy_price) ids.priceExpEntity = f.entity_energy_price; });
      }
    }
    const c = this._config;
    for (const k of ["pv", "imp", "exp", "bin", "bout"]) if (Array.isArray(c[k])) ids[k] = c[k];
    // Reihenfolge wie in der Akku-Bilanz: Festpreis der Karte, dann ihr Preis-Sensor, dann die Energie-Einstellungen. Bis 0.8.5
    // ging ein Preis-Sensor (auch der aus den Energie-Einstellungen) dem Festpreis der Karte vor
    const fix = (v) => v != null && Number.isFinite(Number(v)), fI = fix(c.price_import), fE = fix(c.price_export);
    if (fI) { ids.priceImp = Number(c.price_import); ids.priceImpEntity = null; } else if (c.price_import_entity) ids.priceImpEntity = c.price_import_entity;
    if (fE) { ids.priceExp = Number(c.price_export); ids.priceExpEntity = null; } else if (c.price_export_entity) ids.priceExpEntity = c.price_export_entity;
    ids.fb = c.fallback_production || null;
    // Bezugspreis je Stunde (gemeinsamer Baustein PVS_HP): nur wenn ein Preis je Tag nicht reicht – mehrere Netz-Zähler
    // oder ein Preis-Sensor ohne Tariftabelle. Mit price_import (Festpreis der Karte) bleibt es beim Preis je Tag.
    ids.plan = PVS_HP.plan(PVS_HP.grids(prefs), { fixed: fI, entity: c.price_import_entity || null, tarife: (e) => this._tarife(e) });
    if (ids.plan) ids.prep = await PVS_HP.prepare((cmd) => this._hass.callWS(cmd), ids.plan, (e) => this._tarife(e));
    // Einspeisepreis genauso (B-279): sonst gälte der Preis von jetzt für alle Tage
    ids.planE = PVS_HP.plan(PVS_HP.grids(prefs, true), { fixed: fE, entity: c.price_export_entity || null, tarife: (e) => this._tarife(e) });
    if (ids.planE) ids.prepE = await PVS_HP.prepare((cmd) => this._hass.callWS(cmd), ids.planE, (e) => this._tarife(e));
    ids.none = !(prefs.energy_sources || []).length;
    this._idsCache = ids;
    return ids;
  }
  // Energie-Dashboard noch leer: sagen, was fehlt, und Administratoren hinführen. /config/energy gibt es in jeder Fassung,
  // der Menüweg dorthin hat sich geändert (B-258)
  _noPrefs() {
    const u = this._hass && this._hass.user;
    return `<div class="msg">${this._t("msg.no_prefs")}${!u || u.is_admin ? `<br><a class="elink" href="/config/energy">${this._t("msg.open_energy")}</a>` : ""}</div>`;
  }
  _tarife(ent) { const st = ent && this._hass && this._hass.states[ent]; return st && st.attributes && Array.isArray(st.attributes.tarife) ? st.attributes.tarife : null; }

  /* ---------- Bezugspreis je Stunde ---------- */
  // Mehrere Netz-Zähler (Hoch-/Niedertarif, EDF Tempo …) oder Preis-Sensor ohne Tariftabelle: Stundenwerte laden (in
  // Abschnitten von 3 Monaten), Preis je Stunde rechnen (PVS_HP: Kosten ÷ kWh je Zähler …) und daraus je Tag den Preis des
  // selbst genutzten Stroms und des Netzbezugs, jeweils nach kWh der Stunden gewichtet. Die kWh bleiben die Tageswerte.
  // Ändert sich der Einspeisepreis (ids.planE), genauso dessen Tagespreis (_he, ihn nimmt _price("exp", Tag)).
  // Danach alle 10 Minuten nur die letzten 35 Tage neu; die Tage bis vorgestern bleiben, wie sie sind.
  async _hourMoney(ids) {
    if (this._hmBusy || !this._daily || !this._daily.size) return;
    this._hmBusy = true;
    try {
      const tz = this._tz, H = 3600e3, now = Date.now(), again = !!(this._hm || this._he), leer = { costIds: [], meanIds: [], meanUnit: {} }, P = ids.prep || leer, PE = ids.prepE || leer;
      const srcs = [...(ids.plan ? ids.plan.srcs : []), ...(ids.planE ? ids.planE.srcs : [])], mIds = [...new Set([...P.meanIds, ...PE.meanIds])];
      const from = again ? Math.floor((now - 35 * 864e5) / H) * H : pvsMidnight([...this._daily.keys()][0], tz);
      const eIds = [...new Set([...ids.pv, ...ids.imp, ...ids.exp, ...ids.bin, ...ids.bout, ids.fb, ...srcs.map((g) => g.stat), ...P.costIds, ...PE.costIds].filter(Boolean))];
      const rows = {}, mrows = {};
      for (let a = from; a < now; ) {
        const d = new Date(a), z = Math.min(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 3, 1), now + H);
        const q = (list, types, units) => this._hass.callWS({ type: "recorder/statistics_during_period", start_time: new Date(a).toISOString(), end_time: new Date(z).toISOString(), period: "hour", statistic_ids: list, types, ...(units ? { units } : {}) });
        const r = await q(eIds, ["change"], { energy: "kWh" });
        for (const id of eIds) (rows[id] = rows[id] || []).push(...(r[id] || []));
        if (mIds.length) { const m = await q(mIds, ["mean"]); for (const id of mIds) (mrows[id] = mrows[id] || []).push(...(m[id] || [])); }
        a = z;
      }
      const val = (id) => { const m = new Map(); for (const r of rows[id] || []) m.set(r.start, Math.max(0, r.change || 0)); return m; };
      const sum = (list) => { const out = new Map(); for (const id of list) for (const [t, v] of val(id)) out.set(t, (out.get(t) || 0) + v); return out; };
      const PV = sum(ids.pv), FB = ids.fb ? val(ids.fb) : new Map(), I = sum(ids.imp), E = sum(ids.exp), BI = sum(ids.bin), BO = sum(ids.bout);
      const T = [...new Set([...I.keys(), ...PV.keys(), ...FB.keys(), ...(ids.planE ? E.keys() : []), ...srcs.flatMap((g) => (rows[g.stat] || []).map((r) => r.start))])].sort((x, y) => x - y);
      const preise = (plan, meanUnit) => PVS_HP.prices({ plan, hours: T, kwh: val, cost: (id) => rows[id], mean: (id) => mrows[id], meanUnit, tz, tarife: (e) => this._tarife(e), state: (e) => this._hass.states[e] });
      const R = ids.plan ? preise(ids.plan, P.meanUnit) : null, RE = ids.planE ? preise(ids.planE, PE.meanUnit) : null;
      // je Tag: selbst genutzter Strom und Netzbezug mit ihrem Wert (wie _bucket, aber je Stunde)
      const days = new Map(), dE = new Map(), fp = this._firstPvKey;
      for (const t of T) {
        const k = PVS_HP.key(t, tz), useFb = ids.fb && (!fp || k <= fp);
        const pv = (useFb ? FB : PV).get(t) || 0, imp = I.get(t) || 0, exp = E.get(t) || 0, bin = useFb ? 0 : BI.get(t) || 0, bout = useFb ? 0 : BO.get(t) || 0;
        const cons = Math.max(0, pv + imp + bout - exp - bin), self = Math.max(0, cons - imp), gc = Math.max(0, imp - cons); // gc: Netzbezug in den Akku
        const pe = RE && exp > 0 ? (RE.map.has(t) ? RE.map.get(t) : this._price("exp", k, true)) : null;
        if (pe != null) { const y = dE.get(k) || { k: 0, v: 0 }; y.k += exp; y.v += exp * pe; dE.set(k, y); }
        const p = !R ? null : R.map.has(t) ? R.map.get(t) : this._price("imp", k);
        if (p == null) continue;
        const x = days.get(k) || { s: 0, vs: 0, i: 0, vi: 0, c: 0, vc: 0 };
        x.s += self; x.vs += self * p; x.i += imp; x.vi += imp * p; x.c += gc; x.vc += gc * p; days.set(k, x);
      }
      const keep = again ? pvsMidnight(PVS_HP.key(now - 2 * 864e5, tz), tz) : -Infinity, keepK = PVS_HP.key(keep === -Infinity ? 0 : keep, tz);
      if (RE) { const he = new Map(this._he || []); for (const [k, y] of dE) if ((!again || k >= keepK) && y.k > 0.001) he.set(k, y.v / y.k); this._he = he; }
      if (!R) return;
      const hm = new Map(this._hm || []), hp = new Map(this._hp || []);
      for (const [k, x] of days) if (!again || k >= keepK) hm.set(k, { pS: x.s > 0.001 ? x.vs / x.s : null, pI: x.i > 0.001 ? x.vi / x.i : null, gc: x.c > 0.001 ? x.c : 0, pC: x.c > 0.001 ? x.vc / x.c : null });
      for (const [t, p] of R.map) if (t >= keep) hp.set(t, p);
      const o = this._hmInfo || {};
      this._hmInfo = { cost: !!o.cost || R.costFrom != null, mean: !!o.mean || R.mean, now: !!o.now || R.now > 0 };
      this._hm = hm; this._hp = hp;
    } catch (e) {
      console.warn("[pv-statistik-card] Stundenpreise", e);
      if (ids.plan && !this._hm) this._hm = new Map(); // Preis je Tag wie bisher, nicht endlos „lädt“
      if (ids.planE && !this._he) this._he = new Map();
    } finally {
      this._hmBusy = false;
      if (!this._busy) this._render();
    }
  }
  // Bezugspreis der Stunde, in der t liegt (Tagesansicht der Neo-Karte); ohne Stundenpreise der Preis des Tages;
  // null, solange die Stundenpreise noch laden. D = Tagesverlauf (_loadDay), für Stunden ohne Stundenpreis
  _pImpAt(t, key, D) {
    const ids = this._idsCache, P = ids && ids.plan;
    if (P && !this._hm) return null;
    const h = Math.floor(t / 3600e3) * 3600e3, p = this._hp && this._hp.get(h);
    if (p != null) return p;
    const q = P && !P.manual && P.srcs.length > 1 ? this._openPrice(h, key, D) : null;
    return q != null ? q : this._price("imp", key);
  }
  // Mehrere Netz-Zähler, Stunde ohne Stundenpreis (die laufende und die eben fertige, bis zum nächsten Laden): heutiger Preis
  // der Zähler, die in dieser Stunde gezählt haben (5-min-Werte je Zähler, nach kWh gewichtet); hat keiner gezählt, der
  // Zähler, der zuletzt gezählt hat; ohne Tagesverlauf der Preis der letzten bekannten Stunde (bis zwei Tage zurück)
  _openPrice(h, key, D) {
    const H = 3600e3, now = (g) => {
      const tab = g.ent ? this._tarife(g.ent) : null;
      if (tab) { const r = tab.find((x) => x.von <= key && key <= x.bis); return r ? Number(r.preis) : null; }
      const st = g.ent && this._hass && this._hass.states[g.ent];
      return PVS_HP.jetzt(st) ?? g.num;
    };
    if (D && D.impBy) {
      let w = 0, s = 0, last = -Infinity, lastP = null;
      for (const g of this._idsCache.plan.srcs) {
        const a = D.impBy[g.stat], pr = a ? now(g) : null;
        if (pr == null) continue;
        for (let i = 0; i < D.n; i++) {
          const t0 = D.start + i * D.slotMs;
          if (t0 >= h + H) break;
          if (!(a[i] > 0)) continue;
          if (t0 >= h) { w += a[i]; s += a[i] * pr; }
          if (t0 > last) { last = t0; lastP = pr; }
        }
      }
      if (w > 0) return s / w;
      if (lastP != null) return lastP;
    }
    for (let x = h - H; x >= h - 48 * H; x -= H) { const q = this._hp && this._hp.get(x); if (q != null) return q; }
    return null;
  }
  _hourly() { return !!(this._idsCache && this._idsCache.plan && this._hp && this._hp.size); }
  _priceNote() {
    const ids = this._idsCache;
    if (!ids || !(ids.plan || ids.planE)) return "";
    if ((ids.plan && !this._hm) || (ids.planE && !this._he)) return this._t("note.price_loading");
    const i = this._hmInfo || {};
    return [i.cost ? this._t("note.price_cost") : "", i.mean ? this._t("note.price_mean") : "", i.now ? this._t("note.price_now") : "", this._he && this._he.size ? this._t("note.price_exp") : ""].filter(Boolean).join(" ");
  }

  async _load(quiet) {
    if (this._busy || !this._hass) return;
    this._busy = true;
    if (!quiet) { this._err = null; this._render(); }
    try {
      const ids = await this._ids();
      const all = [...new Set([...ids.pv, ...ids.imp, ...ids.exp, ...ids.bin, ...ids.bout, ids.fb].filter(Boolean))];
      if (!all.length) { this._err = "msg.no_prefs"; return; } // ohne Zähler lehnt Home Assistant die Abfrage ab
      const res = await this._hass.callWS({
        type: "recorder/statistics_during_period", start_time: this._config.start || "2015-01-01T00:00:00Z",
        period: "day", statistic_ids: all, types: ["change"], units: { energy: "kWh" },
      });
      const tz = this._tz;
      const byDay = (id) => { const m = new Map(); for (const r of res[id] || []) m.set(pvsKey(r.start, tz), Math.max(0, r.change || 0)); return m; };
      const S = {}; for (const id of all) S[id] = byDay(id);
      // erster Tag mit String-/Solar-Zählern: davor (und an diesem Teil-Tag) springt der Ersatzzähler ein
      let firstPv = null;
      for (const id of ids.pv) for (const r of (res[id] || []).slice(0, 1)) firstPv = firstPv == null ? r.start : Math.min(firstPv, r.start);
      const firstPvKey = firstPv != null ? pvsKey(firstPv, tz) : null;
      const sum = (list, k) => list.reduce((a, id) => a + ((S[id] && S[id].get(k)) || 0), 0);
      const days = new Map();
      const gridKeys = new Set(); ids.imp.forEach((id) => S[id] && S[id].forEach((_, k) => gridKeys.add(k)));
      // ohne Netzbezug im Energie-Dashboard: Tage aus den Solar- (und Ersatz-)Zählern, damit die Karte nicht leer bleibt
      if (!gridKeys.size) [...ids.pv, ...(ids.fb ? [ids.fb] : []), ...ids.exp].forEach((id) => S[id] && S[id].forEach((_, k) => gridKeys.add(k)));
      for (const k of [...gridKeys].sort()) {
        const useFb = ids.fb && (!firstPvKey || k <= firstPvKey);
        days.set(k, {
          pv: useFb ? (S[ids.fb].get(k) || 0) : sum(ids.pv, k),
          imp: sum(ids.imp, k), exp: sum(ids.exp, k),
          bin: useFb ? 0 : sum(ids.bin, k), bout: useFb ? 0 : sum(ids.bout, k),
          fb: !!useFb,
        });
      }
      this._err = null;
      this._daily = days;
      this._firstPvKey = firstPvKey;
      await this._loadForecast(ids);
      this._dayCache.delete(pvsKey(Date.now(), tz)); // heute neu laden
      if (ids.plan || ids.planE) this._hourMoney(ids); // läuft im Hintergrund, zeichnet danach neu
    } catch (e) {
      console.warn("[pv-statistik-card]", e);
      this._err = "msg.load_failed"; // Schlüssel, Text erst beim Zeichnen (Sprache)
    } finally {
      this._loadedAt = Date.now(); // auch nach einem Fehler erst in 10 Minuten wieder versuchen
      this._busy = false;
      this._render();
    }
  }

  /* ---------- Prognose ---------- */
  // Hauptprognose: die Prognosen aus den Energie-Einstellungen (energy/solar_forecast), alle 15 Minuten neu
  async _loadForecast(ids) {
    if (this._config.forecast === false || !ids.fc || !ids.fc.length) { this._fc = null; return; }
    if (this._fc && Date.now() - this._fcAt < 15 * 60000) return;
    try {
      const res = await this._hass.callWS({ type: "energy/solar_forecast" });
      this._fc = this._fcBuild(res || {}, ids.fc);
    } catch (e) { console.warn("[pv-statistik-card] Prognose", e); }
    this._fcAt = Date.now();
  }
  // wh_hours: Schlüssel = Beginn des Abschnitts, Wert = Wh im Abschnitt (bis zum nächsten Schlüssel)
  _fcBuild(res, want) {
    const tz = this._tz, GAP = 3 * 3600e3;
    const lists = want.filter((id) => res[id] && res[id].wh_hours)
      .map((id) => Object.entries(res[id].wh_hours).map(([k, v]) => [Date.parse(k), +v || 0]).filter(([t]) => isFinite(t)).sort((a, b) => a[0] - b[0]))
      .filter((l) => l.length);
    const days = new Map(); // Tag -> {wh, cover:Set(Fläche), rise, down}
    const series = lists.map((list, idx) => {
      const pts = [];
      for (let i = 0; i < list.length; i++) {
        const [t, wh] = list[i];
        const k = pvsKey(t, tz);
        const d = days.get(k) || { wh: 0, cover: new Set(), rise: t, down: t };
        d.wh += wh; d.cover.add(idx); d.rise = Math.min(d.rise, t); d.down = Math.max(d.down, t);
        days.set(k, d);
        const prev = i ? list[i - 1][0] : -Infinity, next = i + 1 < list.length ? list[i + 1][0] : Infinity;
        if (t - prev > GAP) pts.push([t, 0]);                                   // Sonnenaufgang
        if (next - t <= GAP) pts.push([t + (next - t) / 2, wh / ((next - t) / 3.6e6)]); // mittlere Leistung in der Mitte des Abschnitts
        else if (wh > 0) { pts.push([t + 45e4, wh / 0.25]); pts.push([t + 9e5, 0]); }
        else pts.push([t, 0]);                                                  // Sonnenuntergang
      }
      return pts;
    });
    return { series, days, n: lists.length };
  }
  // Vergleichsprognose aus Sensoren mit Attribut "watts" (z. B. Open-Meteo Solar Forecast, ein Sensor je Tag)
  _om() {
    const cmp = this._config.forecast_compare;
    if (this._config.forecast === false || !cmp || !Array.isArray(cmp.entities) || !this._hass) return null;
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
      if (first != null && isFinite(kwh)) days.set(pvsKey(first, this._tz), kwh * (u === "wh" ? 0.001 : u === "mwh" ? 1000 : 1));
    }
    this._omCache = { sig, pts: [...map.entries()].sort((a, b) => a[0] - b[0]), days, name: cmp.name || "" }; // ohne Namen: _t("fc.compare") beim Anzeigen
    return this._omCache;
  }
  // Prognose für einen Tag: {start, end, fs, om, fsPartial}; fs/om = {name, kwh, at(ms) -> kW}
  _fcDay(key) {
    const tz = this._tz, start = pvsMidnight(key, tz), end = pvsMidnight(pvsAddDays(key, 1), tz);
    const out = { start, end, fs: null, om: null, fsPartial: false };
    const F = this._fc;
    if (F && F.n) {
      const d = F.days.get(key);
      if (d && d.wh > 0 && d.cover.size === F.n) out.fs = { name: this._config.forecast_name || this._t("fc.main"), kwh: d.wh / 1000, at: (ms) => F.series.reduce((a, p) => a + pvsAt(p, ms), 0) / 1000 };
      else if (d && d.wh > 0) out.fsPartial = true;
    }
    const O = this._om();
    if (O && O.days.has(key)) out.om = { name: O.name || this._t("fc.compare"), kwh: O.days.get(key), at: (ms) => pvsAt(O.pts, ms) / 1000 };
    return out.fs || out.om || out.fsPartial ? out : null;
  }
  _fcLastKey() {
    let last = null;
    const F = this._fc;
    if (F) for (const [k, d] of F.days) if (d.wh > 0 && d.cover.size === F.n && (!last || k > last)) last = k;
    const O = this._om();
    if (O) for (const k of O.days.keys()) if (!last || k > last) last = k;
    return last;
  }
  // noch zu erwartende Energie heute (kWh), Kurvenform auf die Tagessumme der Prognose skaliert
  _fcRest(f, start, end) {
    const now = Date.now();
    if (now >= end) return 0;
    let all = 0, rest = 0;
    for (let t = start + 15e4; t < end; t += 3e5) { const v = f.at(t); all += v; if (t >= now) rest += v; }
    return all > 0 ? (f.kwh * rest) / all : 0;
  }
  _emptyDay(key) {
    const tz = this._tz, start = pvsMidnight(key, tz), end = pvsMidnight(pvsAddDays(key, 1), tz), slotMs = 9e5;
    const n = Math.round((end - start) / slotMs), z = () => new Array(n).fill(0);
    return { pv: z(), imp: z(), exp: z(), bin: z(), bout: z(), soc: new Array(n).fill(null), has: new Array(n).fill(false), slotMs, start, n, fb: false };
  }

  async _loadDay(key) {
    if (this._dayCache.has(key)) return this._dayCache.get(key);
    const ids = await this._ids();
    const tz = this._tz;
    const start = pvsMidnight(key, tz), end = pvsMidnight(pvsAddDays(key, 1), tz);
    const recent = Date.now() - start < 9 * 864e5;
    const useFb = ids.fb && (!this._firstPvKey || key <= this._firstPvKey);
    const pvIds = useFb ? [ids.fb] : ids.pv;
    const eIds = [...new Set([...pvIds, ...ids.imp, ...ids.exp, ...(useFb ? [] : [...ids.bin, ...ids.bout])])];
    const soc = this._config.soc_entity;
    const q = (period, list, types) => this._hass.callWS({ type: "recorder/statistics_during_period", start_time: new Date(start).toISOString(), end_time: new Date(end).toISOString(), period, statistic_ids: list, types, units: { energy: "kWh" } });
    let period = recent ? "5minute" : "hour";
    let res = await q(period, eIds, ["change"]);
    if (period === "5minute" && !eIds.some((id) => (res[id] || []).length)) { period = "hour"; res = await q(period, eIds, ["change"]); }
    const socRes = soc ? await q(period, [soc], ["mean"]) : {};
    const slotMs = period === "5minute" ? 300000 : 3600000;
    const n = Math.round((end - start) / slotMs);
    const arr = () => new Array(n).fill(0);
    const D = { pv: arr(), imp: arr(), exp: arr(), bin: arr(), bout: arr(), soc: new Array(n).fill(null), has: new Array(n).fill(false), slotMs, start, n, fb: !!useFb };
    const add = (list, key2) => { for (const id of list) for (const r of res[id] || []) { const i = Math.round((r.start - start) / slotMs); if (i >= 0 && i < n) { D[key2][i] += Math.max(0, r.change || 0); D.has[i] = true; } } };
    add(pvIds, "pv"); add(ids.imp, "imp"); add(ids.exp, "exp");
    if (!useFb) { add(ids.bin, "bin"); add(ids.bout, "bout"); }
    const P = ids.plan;
    if (P && !P.manual && P.srcs.length > 1) { // Bezug je Zähler: Preis der Stunden ohne Stundenpreis (_openPrice)
      D.impBy = {};
      for (const g of P.srcs) { const a = arr(); for (const r of res[g.stat] || []) { const i = Math.round((r.start - start) / slotMs); if (i >= 0 && i < n) a[i] += Math.max(0, r.change || 0); } D.impBy[g.stat] = a; }
    }
    for (const r of (socRes && socRes[soc]) || []) { const i = Math.round((r.start - start) / slotMs); if (i >= 0 && i < n && r.mean != null) D.soc[i] = r.mean; }
    if (key !== pvsKey(Date.now(), tz)) this._dayCache.set(key, D);
    return D;
  }

  /* Preis an einem Tag (JJJJ-MM-TT): aus der Tariftabelle des Preis-Sensors (Attribut „tarife“), sonst Festpreis. Ändert sich
     der Einspeisepreis (_he): der dieses Tages, nach kWh der Stunden gewichtet; jetzt = true: trotzdem der von jetzt */
  _price(kind, key, jetztNur) {
    const ids = this._idsCache || {};
    if (kind === "exp" && !jetztNur && this._he && this._he.has(key)) return this._he.get(key);
    const ent = kind === "imp" ? ids.priceImpEntity : ids.priceExpEntity;
    const st = ent && this._hass && this._hass.states[ent];
    const tab = st && st.attributes && Array.isArray(st.attributes.tarife) ? st.attributes.tarife : null;
    if (tab) { const r = tab.find((x) => x.von <= key && key <= x.bis); return r ? Number(r.preis) : null; }
    const jetzt = PVS_HP.jetzt(st); // Preis-Sensor ohne Tabelle: aktueller Preis, je kWh
    if (jetzt != null) return jetzt;
    const fix = kind === "imp" ? ids.priceImp : ids.priceExp;
    return fix != null ? Number(fix) : null;
  }

  /* Werte eines Zeitraums aus Tagessummen; Geld je Tag mit dem Tarif dieses Tages (bzw. dem Bezugspreis je Stunde) */
  _bucket(keys) {
    const t = { pv: 0, imp: 0, exp: 0, bin: 0, bout: 0, days: 0, fb: false, save: 0, cost: 0, rev: 0, selfVal: 0, money: false };
    for (const k of keys) {
      const d = this._daily.get(k); if (!d) continue;
      t.pv += d.pv; t.imp += d.imp; t.exp += d.exp; t.bin += d.bin; t.bout += d.bout; t.days++; t.fb = t.fb || d.fb;
      // Bezugspreis je Stunde (falls nötig): Preis des selbst genutzten Stroms und des Netzbezugs an diesem Tag
      const h = this._hm && this._hm.get(k), P = this._idsCache && this._idsCache.plan, wait = (!this._hm && P) || (!this._he && this._idsCache && this._idsCache.planE);
      let p0 = this._price("imp", k);
      // mehrere Zähler, Tag noch ohne Stundenpreis (heute in der ersten Stunde): Preis der letzten bekannten Stunde statt
      // des Preis-Sensors des letzten Zählers
      if (!h && this._hp && this._hp.size && P && !P.manual && P.srcs.length > 1) { const q = this._openPrice(Math.floor(Math.min(Date.now(), pvsMidnight(pvsAddDays(k, 1), this._tz) - 1) / 3600e3) * 3600e3, k, null); if (q != null) p0 = q; }
      const pE = this._price("exp", k) || 0, pS = h ? h.pS ?? h.pI ?? p0 : p0, pI = h ? h.pI ?? h.pS ?? p0 : p0;
      if (pS != null && pI != null && !wait) {
        const selfC = Math.max(0, Math.max(0, d.pv + d.imp + d.bout - d.exp - d.bin) - d.imp);
        // Netzladen des Akkus (Stundenpreis): selfC ist schon um die Netzladung gekürzt, abgezogen zum Preis ihrer Stunden
        // statt zum Preis der Eigenverbrauchs-Stunden (EDF Tempo: nachts billig laden, tagsüber teuer entladen)
        const sv = h && h.gc > 0 && h.pC != null ? Math.max(0, (Math.max(0, d.pv + d.imp + d.bout - d.exp - d.bin) - d.imp + h.gc) * pS - h.gc * h.pC) : selfC * pS;
        t.save += sv + d.exp * pE; t.cost += d.imp * pI; t.rev += d.exp * pE; t.selfVal += sv; t.money = true;
      }
    }
    return this._derive(t);
  }
  _derive(t) {
    t.cons = Math.max(0, t.pv + t.imp + t.bout - t.exp - t.bin);
    t.selfP = Math.max(0, t.pv - t.exp);      // selbst genutzt (inkl. Akku)
    t.selfC = Math.max(0, t.cons - t.imp);    // Verbrauch aus eigenem Strom (Netzladen des Akkus zählt als Netzbezug, B-163)
    return t;
  }
  // Netzstrom in den Akku an einem Tag (kWh, aus den Abschnitten von _loadDay): Netzbezug über dem Verbrauch, wie beim Geld
  // (_hourMoney). Unter 0,2 kWh = 0: So viel kommt auch durch das Nachregeln des Wechselrichters zusammen
  _gridBat(D) {
    let g = 0;
    for (let i = 0; i < D.n; i++) g += Math.max(0, D.imp[i] - Math.max(0, D.pv[i] + D.imp[i] + D.bout[i] - D.exp[i] - D.bin[i]));
    return g >= 0.2 ? g : 0;
  }

  /* ---------- Aufbau ---------- */
  _build() {
    const root = this.shadowRoot;
    root.innerHTML = `<style>${PVS_CSS}</style><ha-card>
      <div class="top">
        <div class="tabs" role="tablist"></div>
        <div class="tabs unit" role="group" aria-label="${this._t("aria.unit")}"><button data-u="kwh">kWh</button><button data-u="eur">€</button></div>
        <div class="nav"><button class="prev" aria-label="${this._t("aria.prev")}">‹</button><button class="label" title="${this._t("nav.current")}"></button><button class="next" aria-label="${this._t("aria.next")}">›</button></div>
      </div>
      <div class="kpis"></div>
      <div class="chart"></div>
      <div class="legend"></div>
      <div class="note"></div>
      <div class="tip" hidden></div>
    </ha-card>`;
    const c = this._config;
    const card = root.querySelector("ha-card");
    card.style.setProperty("--pvs-pv", c.colors.pv);
    card.style.setProperty("--pvs-battery", c.colors.battery);
    card.style.setProperty("--pvs-grid", c.colors.grid);
    card.style.setProperty("--pvs-compare", c.colors.compare);
    if (c.title) { const h = document.createElement("div"); h.className = "title"; h.textContent = c.title; card.prepend(h); }
    const tabs = root.querySelector(".tabs");
    for (const [v, l] of PVS_VIEWS) {
      const b = document.createElement("button");
      b.textContent = this._t(l); b.dataset.v = v; b.setAttribute("role", "tab");
      b.addEventListener("click", () => {
        this._view = v;
        const today = pvsKey(Date.now(), this._tz);
        if (v !== "tag" && this._anchor > today) this._anchor = today; // Prognose-Tage gibt es nur in der Tagesansicht
        this._render();
      });
      tabs.appendChild(b);
    }
    root.querySelectorAll(".unit button").forEach((b) => b.addEventListener("click", () => { this._unit = b.dataset.u; this._render(); }));
    root.querySelector(".prev").addEventListener("click", () => this._shift(-1));
    root.querySelector(".next").addEventListener("click", () => this._shift(1));
    root.querySelector(".label").addEventListener("click", () => { this._anchor = pvsKey(Date.now(), this._tz); this._render(); });
    this._render();
  }

  _range() {
    const keys = this._daily ? [...this._daily.keys()] : [];
    let last = pvsKey(Date.now(), this._tz);
    if (this._view === "tag") { const f = this._fcLastKey(); if (f && f > last) last = f; } // in die Prognose blättern
    return { first: keys[0] || this._anchor, last };
  }

  _shift(dir) {
    const [y, m] = this._anchor.split("-").map(Number);
    let k = this._anchor;
    if (this._view === "tag") k = pvsAddDays(k, dir);
    else if (this._view === "monat") { const t = new Date(Date.UTC(y, m - 1 + dir, 1)); k = t.toISOString().slice(0, 10); }
    else if (this._view === "jahr") k = `${y + dir}-01-01`;
    const { first, last } = this._range();
    const lo = this._view === "tag" ? first : this._view === "monat" ? first.slice(0, 7) + "-01" : first.slice(0, 4) + "-01-01";
    if (k < lo || k > last) return;
    this._anchor = k;
    this._render();
  }

  _canShift(dir) {
    if (this._view === "gesamt" || !this._daily) return false;
    const save = this._anchor; let ok = false;
    const prev = this._render; this._render = () => { ok = true; };
    this._shift(dir);
    this._render = prev; this._anchor = save;
    return ok;
  }

  // Karte schrumpft beim Umschalten nicht (sonst springt die Seite, wenn man weiter unten ist)
  _holdHeight() {
    const card = this.shadowRoot && this.shadowRoot.querySelector("ha-card");
    if (!card) return;
    const h = card.offsetHeight;
    if (h > (this._lockH || 0)) this._lockH = h;
    card.style.boxSizing = "border-box"; // min-height inkl. Innenabstand, sonst wächst die Karte bei jedem Klick
    if (this._lockH) card.style.minHeight = this._lockH + "px";
  }

  async _render() {
    const root = this.shadowRoot;
    if (!root || !root.querySelector(".chart")) return;
    this._tipHide(); this._armed = null;
    const c = this._config;
    root.querySelectorAll(".tabs:not(.unit) button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.v === this._view)));
    root.querySelectorAll(".unit button").forEach((b) => { b.setAttribute("aria-selected", String(b.dataset.u === this._unit)); if (b.dataset.u === "eur") b.textContent = this._curSym || "€"; });
    // € gibt es nur für Monat/Jahr/Gesamt und nur, wenn Preise bekannt sind
    root.querySelector(".unit").style.display = this._view !== "tag" && this._idsCache && (this._idsCache.priceImpEntity || this._idsCache.priceImp != null) ? "" : "none";
    const chart = root.querySelector(".chart");
    if (this._err === "msg.no_prefs") { chart.innerHTML = this._noPrefs(); return; }
    if (this._err) { chart.innerHTML = `<div class="msg">${this._t(this._err)}</div>`; return; }
    if (!this._daily) { chart.innerHTML = `<div class="msg">${this._t("msg.loading")}</div>`; return; }
    root.querySelector(".prev").disabled = !this._canShift(-1);
    root.querySelector(".next").disabled = !this._canShift(1);
    const [y, m] = this._anchor.split("-").map(Number);
    const label = root.querySelector(".label");
    const ids = this._idsCache || {};
    let total, note = "";
    const token = (this._renderToken = (this._renderToken || 0) + 1);

    if (this._view === "tag") {
      const d = new Date(Date.UTC(y, m - 1, +this._anchor.slice(8, 10)));
      const today = pvsKey(Date.now(), this._tz);
      const rel = this._anchor === today ? "day.today" : this._anchor === pvsAddDays(today, 1) ? "day.tomorrow" : "";
      const ds = d.toLocaleDateString(this._lang, rel ? { day: "numeric", month: "short", timeZone: "UTC" } : { weekday: "short", day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
      label.textContent = rel ? this._t(rel, { date: ds }) : ds;
      const fc = this._anchor >= today ? this._fcDay(this._anchor) : null;
      if (this._anchor > today) {
        // Zukunft: nur Prognose
        this._fcKpis(fc);
        this._dayChart(chart, this._emptyDay(this._anchor), fc);
        this._legend(true, false, false, fc, true);
        // ohne forecast_name eigene Sätze („Die Hauptprognose …“), damit kein Satzteil eingesetzt wird; Leerzeichen zwischen den Sätzen wie bisher
        const fsName = c.forecast_name, nk = (k) => (fsName ? this._t(k, { name: fsName }) : this._t(k + "_main"));
        note = fc && fc.fsPartial && !fc.fs ? nk("note.fc_partial") + " " : this._fc && fc && !fc.fs ? nk("note.fc_range") + " " : "";
        if (fc && fc.fs && fc.om) note += this._t("note.fc_two", { fs: fc.fs.name, om: fc.om.name });
      } else {
        total = this._bucket([this._anchor]);
        this._kpis(total, ids);
        if (!this._dayCache.has(this._anchor)) {
          // Platz halten, damit die Seite beim Nachladen nicht springt (Safari gleicht das nicht aus)
          if (chart.offsetHeight) chart.style.minHeight = chart.offsetHeight + "px";
          chart.innerHTML = `<div class="msg">${this._t("msg.day_loading")}</div>`;
        }
        let D;
        try { D = await this._loadDay(this._anchor); } catch (e) { chart.innerHTML = `<div class="msg">${this._t("msg.day_failed")}</div>`; return; }
        if (token !== this._renderToken) return;
        this._dayChart(chart, D, fc);
        this._legend(true, !!c.soc_entity, false, fc);
        if (fc && (fc.fs || fc.om)) {
          const part = (f) => (Date.now() < fc.end
            ? this._t("note.fc_part_rest", { name: f.name, kwh: this._kwh(f.kwh), rest: this._kwh(this._fcRest(f, fc.start, fc.end)) })
            : this._t("note.fc_part", { name: f.name, kwh: this._kwh(f.kwh) }));
          note = this._t("note.fc_today", { list: [fc.fs, fc.om].filter(Boolean).map(part).join(" · ") }) + " ";
        }
        const gb = this._gridBat(D);
        if (gb) note += this._t("note.grid_bat", { v: this._kwh(gb) }) + " ";
        note += this._t(D.fb ? "note.fallback_day" : D.slotMs === 300000 ? "note.res_5min" : "note.res_hour");
        if (this._priceNote()) note += " " + this._priceNote();
      }
    } else {
      let buckets = [];
      if (this._view === "monat") {
        label.textContent = this._t("label.month", { month: this._mon[m - 1], year: y });
        const n = pvsDaysInMonth(y, m);
        for (let i = 1; i <= n; i++) { const k = `${y}-${String(m).padStart(2, "0")}-${String(i).padStart(2, "0")}`; buckets.push({ lab: String(i), full: new Date(Date.UTC(y, m - 1, i)).toLocaleDateString(this._lang, { weekday: "short", day: "numeric", month: "long", timeZone: "UTC" }), go: ["tag", k], ...this._bucket([k]) }); }
      } else if (this._view === "jahr") {
        label.textContent = String(y);
        for (let mi = 1; mi <= 12; mi++) {
          const pre = `${y}-${String(mi).padStart(2, "0")}`, preV = `${y - 1}-${String(mi).padStart(2, "0")}`;
          const keys = [...this._daily.keys()].filter((k) => k.startsWith(pre));
          const prevKeys = [...this._daily.keys()].filter((k) => k.startsWith(preV));
          buckets.push({ lab: this._mons[mi - 1], full: this._t("label.month", { month: this._mon[mi - 1], year: y }), go: ["monat", `${pre}-01`], ...(() => { const pb = prevKeys.length ? this._bucket(prevKeys) : null; return { prevP: pb ? pb.pv : null, prevSave: pb && pb.money ? pb.save : null }; })(), ...this._bucket(keys) });
        }
      } else {
        const years = [...new Set([...this._daily.keys()].map((k) => k.slice(0, 4)))];
        const { first } = this._range();
        label.textContent = this._t("label.since", { date: new Date(first + "T00:00:00Z").toLocaleDateString(this._lang, { month: "short", year: "numeric", timeZone: "UTC" }) });
        for (const yy of years) {
          const keys = [...this._daily.keys()].filter((k) => k.startsWith(yy));
          const partial = keys[0] > `${yy}-01-01` || keys[keys.length - 1] < `${yy}-12-31`;
          buckets.push({ lab: partial ? `${yy}*` : yy, full: partial ? `${yy} (${keys[0].slice(8, 10)}.${keys[0].slice(5, 7)}.–${keys[keys.length - 1].slice(8, 10)}.${keys[keys.length - 1].slice(5, 7)}.)` : yy, go: ["jahr", `${yy}-01-01`], ...this._bucket(keys) });
        }
        // Zählerstand der Wechselrichter (Gesamt über die ganze Lebensdauer)
        let life = 0, ok = false;
        for (const id of ids.pv || []) { const s = this._hass.states[id]; if (s && isFinite(+s.state)) { const u = (s.attributes.unit_of_measurement || "").toLowerCase(); life += +s.state * (u === "wh" ? 0.001 : u === "mwh" ? 1000 : 1); ok = true; } }
        if (ok) note = this._t("note.meter_total", { v: this._kwh(life) }) + " ";
      }
      total = this._derive(buckets.reduce((a, b) => ({ pv: a.pv + b.pv, imp: a.imp + b.imp, exp: a.exp + b.exp, bin: a.bin + b.bin, bout: a.bout + b.bout, fb: a.fb || b.fb,
        save: a.save + (b.save || 0), cost: a.cost + (b.cost || 0), rev: a.rev + (b.rev || 0), money: a.money || !!b.money }), { pv: 0, imp: 0, exp: 0, bin: 0, bout: 0, fb: false, save: 0, cost: 0, rev: 0, money: false }));
      this._kpis(total, ids);
      this._barChart(chart, buckets);
      const eur = this._unit === "eur" && buckets.some((b) => b.money);
      this._legend(false, false, this._view === "jahr" && buckets.some((b) => (eur ? b.prevSave : b.prevP)), null, false, eur);
      if (total.fb && this._firstPvKey) note += this._t("note.fallback_until", { date: `${this._firstPvKey.slice(8, 10)}.${this._firstPvKey.slice(5, 7)}.${this._firstPvKey.slice(0, 4)}` });
      if (this._view === "gesamt" && buckets.some((b) => b.lab.endsWith("*"))) note += " " + this._t("note.partial_year");
      if (this._priceNote()) note += " " + this._priceNote();
    }
    root.querySelector(".note").textContent = note.trim();
    root.querySelector(".chart").style.minHeight = "";
    this._holdHeight();
  }

  _eur(v) { return `${this._n(v, Math.abs(v) >= 100 ? 0 : 2)} ${this._curSym || "€"}`; }
  _kpis(t, ids) {
    // Geld mit dem Tarif des jeweiligen Tages (Preis-Sensoren mit Tariftabelle bzw. Festpreis)
    const m = !!t.money;
    const items = [
      [this._t("e.production"), this._kwh(t.pv)],
      [this._t("e.self_used"), this._kwh(t.selfP)],
      [this._t("e.exported"), this._kwh(t.exp), m ? this._t("kpi.revenue", { v: this._eur(t.rev) }) : ""],
      [this._t("e.savings"), m ? this._eur(t.save) : "–", m ? this._t("kpi.savings_sub") : ""],
      [this._t("e.consumption"), this._kwh(t.cons)],
      [this._t("e.import"), this._kwh(t.imp), m ? this._t("kpi.cost", { v: this._eur(t.cost) }) : ""],
      [this._t("kpi.self_consumption"), t.pv >= 0.05 ? `${Math.round((100 * t.selfP) / t.pv)} %` : "–"],
      [this._t("kpi.autarky"), t.cons > 0 ? `${Math.round((100 * t.selfC) / t.cons)} %` : "–"],
    ];
    this.shadowRoot.querySelector(".kpis").innerHTML = items.map(([a, b, sub]) => `<div class="kpi"><span>${pvsEsc(a)}</span><b>${pvsEsc(b)}</b>${sub ? `<small>${pvsEsc(sub)}</small>` : ""}</div>`).join("");
  }

  _legend(day, soc, prev, fc, onlyFc, eur) {
    let it = day
      ? [["var(--pvs-pv)", "legend.cons_sun"], ["var(--pvs-battery)", "e.from_battery"], ["var(--pvs-grid)", "e.from_grid"], ["line", "e.production"]].concat(soc ? [["soc", "e.soc"]] : [])
      : eur
        ? [["var(--pvs-pv)", "legend.own_saved"], ["soft", "e.feed_revenue"], ["var(--pvs-grid)", "legend.import_paid"]].concat(prev ? [["prev", "e.savings_prev"]] : [])
        : [["var(--pvs-pv)", "e.self_used"], ["soft", "e.exported"], ["var(--pvs-grid)", "e.import"]].concat(prev ? [["prev", "e.production_prev"]] : []);
    it = it.map(([c, k]) => [c, this._t(k)]);
    if (onlyFc) it = [];
    if (fc && fc.fs) it.push(["fc", this._t("e.forecast", { name: fc.fs.name })]);
    if (fc && fc.om) it.push(["om", this._t("e.forecast", { name: fc.om.name })]);
    this.shadowRoot.querySelector(".legend").innerHTML = it.map(([c, l]) => `<span>${this._swatch(c)}${pvsEsc(l)}</span>`).join("") + (day ? "" : `<span class="hint">${this._t("legend.hint")}</span>`);
  }

  // Farbmarke wie in der Legende (auch im Tooltip): Fläche, Linie oder leerer Platzhalter
  _swatch(k) {
    const ln = { line: "ln", soc: "ln soc", prev: "ln prev", fc: "ln fc", om: "ln om", soft: "sw soft" }[k];
    if (ln) return `<i class="${ln}"></i>`;
    const col = { pv: "var(--pvs-pv)", bat: "var(--pvs-battery)", grid: "var(--pvs-grid)" }[k] || (k && k.startsWith("var(") ? k : null);
    return col ? `<i class="sw" style="background:${col}"></i>` : `<i class="sw none"></i>`;
  }

  // Kennzahlen für einen Tag in der Zukunft
  _fcKpis(fc) {
    const main = fc && (fc.fs || fc.om);
    let peak = 0, peakT = null, rise = null, down = null;
    if (main) for (let t = fc.start + 15e4; t < fc.end; t += 3e5) { const v = main.at(t); if (v > peak) { peak = v; peakT = t; } }
    if (main) for (let t = fc.start + 15e4; t < fc.end; t += 3e5) if (main.at(t) > Math.max(0.05, peak * 0.1)) { if (rise == null) rise = t - 15e4; down = t + 15e4; }
    const fmt = (t) => new Date(t).toLocaleTimeString(this._lang, { hour: "2-digit", minute: "2-digit", timeZone: this._tz });
    const items = [
      [this._t("e.forecast", { name: fc && fc.fs ? fc.fs.name : this._config.forecast_name || "" }).trim(), fc && fc.fs ? this._kwh(fc.fs.kwh) : "–"],
      [this._t("e.forecast", { name: fc && fc.om ? fc.om.name : (this._config.forecast_compare || {}).name || "" }).trim(), fc && fc.om ? this._kwh(fc.om.kwh) : "–"],
      [this._t("kpi.peak"), peakT ? this._t("kpi.peak_at", { p: this._n(peak, 1), time: fmt(peakT) }) : "–"],
      [this._t("kpi.yield_time"), rise != null ? `${fmt(rise)}–${fmt(down)}` : "–"],
    ];
    this.shadowRoot.querySelector(".kpis").innerHTML = items.map(([a, b]) => `<div class="kpi"><span>${pvsEsc(a)}</span><b>${pvsEsc(b)}</b></div>`).join("");
  }

  /* ---------- Diagramme ---------- */
  _svg(W, H) {
    const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    s.setAttribute("viewBox", `0 0 ${W} ${H}`);
    s.setAttribute("role", "img");
    return s;
  }
  _el(tag, attrs, parent) {
    const e = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }
  _nice(v) {
    if (v <= 0) return 1;
    const e = Math.pow(10, Math.floor(Math.log10(v))), f = v / e;
    return ([1, 2, 2.5, 3, 4, 5, 10].find((s) => f <= s) || 10) * e;
  }

  _axes(s, W, H, pl, pr, pt, pb, yMax, step, unit, fmt) {
    const y = (v) => pt + (H - pt - pb) * (1 - v / yMax);
    for (let v = 0; v <= yMax + 1e-9; v += step) {
      this._el("line", { x1: pl, x2: W - pr, y1: y(v), y2: y(v), class: "grid" }, s);
      this._el("text", { x: pl - 6, y: y(v) + 4, "text-anchor": "end", class: "ax" }, s).textContent = fmt(v);
    }
    this._el("text", { x: pl - 6, y: 11, "text-anchor": "end", class: "ax" }, s).textContent = unit;
    return y;
  }

  _barChart(box, B) {
    const narrow = !!this._narrow;
    const W = narrow ? 420 : 720, H = narrow ? 240 : 250, pl = 44, pr = 8, pt = 22, pb = 24;
    const s = this._svg(W, H);
    // € statt kWh: linker Balken = Ersparnis (eigener Strom × Bezugspreis + Einspeiseerlös),
    // rechter Balken = was der Verbrauch ohne PV gekostet hätte (gespart + tatsächlich bezahlt)
    const E = this._unit === "eur" && B.some((b) => b.money);
    const L1 = (b) => (E ? b.selfVal || 0 : b.selfP), L2 = (b) => (E ? b.rev || 0 : b.exp);
    const R1 = (b) => (E ? b.selfVal || 0 : b.selfC), R2 = (b) => (E ? b.cost || 0 : b.imp);
    const PV = (b) => (E ? b.prevSave : b.prevP);
    const maxV = Math.max(0.1, ...B.map((b) => Math.max(L1(b) + L2(b), R1(b) + R2(b), PV(b) || 0)));
    const step = this._nice((maxV * 1.04) / 4), yMax = step * 4;
    const fmt = (v) => this._n(v, Number.isInteger(step) ? 0 : 1);
    const y = this._axes(s, W, H, pl, pr, pt, pb, yMax, step, E ? (this._curSym || "€") : "kWh", fmt);
    const n = B.length, gw = (W - pl - pr) / n, bw = Math.min(26, gw * 0.36), gap = Math.min(2, gw * 0.04);
    const every = n > 20 ? (narrow ? 5 : 3) : 1;
    const rect = (x, v0, v1, cls) => { if (v1 - v0 <= 0) return; this._el("rect", { x, y: y(v1), width: bw, height: Math.max(0.6, y(v0) - y(v1)), rx: Math.min(2.5, bw / 4), class: cls }, s); };
    const CS = this._curSym || "€";
    B.forEach((b, i) => {
      const cx = pl + gw * i + gw / 2, x1 = cx - bw - gap / 2, x2 = cx + gap / 2;
      rect(x1, 0, L1(b), "pv"); rect(x1, L1(b), L1(b) + L2(b), "pvsoft");
      rect(x2, 0, R1(b), "pv"); rect(x2, R1(b), R1(b) + R2(b), "gridc");
      if (PV(b)) this._el("line", { x1: x1 - 2, x2: x1 + bw + 2, y1: y(PV(b)), y2: y(PV(b)), class: "prev" }, s);
      if (i % every === 0) this._el("text", { x: cx, y: H - 8, "text-anchor": "middle", class: "ax" }, s).textContent = b.lab;
      const hit = this._el("rect", { x: pl + gw * i, y: pt, width: gw, height: H - pt - pb, fill: "transparent", class: "hit" }, s);
      const T = (k) => this._t(k);
      hit.addEventListener("pointermove", (e) => this._tip(e, b.full, E ? [
        [T("e.savings"), b.save || 0, CS, ""], [T("tip.own_power"), b.selfVal || 0, CS, "pv"], [T("e.feed_revenue"), b.rev || 0, CS, "soft"],
        [T("tip.without_pv"), (b.selfVal || 0) + (b.cost || 0), CS, ""], [T("tip.saved"), b.selfVal || 0, CS, "pv"], [T("tip.paid"), b.cost || 0, CS, "grid"],
      ].concat(b.prevSave != null ? [[T("e.savings_prev"), b.prevSave, CS, "prev"]] : []) : [
        [T("e.production"), b.pv, "", ""], [T("e.self_used"), b.selfP, "", "pv"], [T("e.exported"), b.exp, "", "soft"],
        [T("e.consumption"), b.cons, "", ""], [T("tip.from_own"), b.selfC, "", "pv"], [T("e.import"), b.imp, "", "grid"],
      ].concat(b.prevP != null ? [[T("e.production_prev"), b.prevP, "", "prev"]] : []), b.cons > 0 ? this._t("tip.autarky", { n: Math.round((100 * b.selfC) / b.cons) }) : ""));
      hit.addEventListener("pointerleave", (e) => { if (e.pointerType === "mouse") this._tipHide(); });
      hit.addEventListener("pointerup", (e) => {
        if (e.pointerType !== "mouse" && this._armed !== i) {
          // Handy/Wanddisplay: erstes Antippen zeigt die Werte, zweites öffnet den Zeitraum
          this._armed = i;
          hit.dispatchEvent(new PointerEvent("pointermove", { clientX: e.clientX, clientY: e.clientY, pointerType: e.pointerType }));
          return;
        }
        this._armed = null;
        if (b.days === 0 && this._view !== "gesamt") return;
        this._tipHide(); this._view = b.go[0]; this._anchor = b.go[1]; this._render();
      });
    });
    box.innerHTML = ""; box.appendChild(s);
  }

  _dayChart(box, D, fc) {
    const narrow = !!this._narrow;
    const W = narrow ? 420 : 720, H = narrow ? 240 : 250, pl = 44, pr = D.soc.some((v) => v != null) ? 34 : 16, pt = 22, pb = 24;
    const s = this._svg(W, H);
    const hrs = D.slotMs / 3600000;
    // je Zeitabschnitt: Verbrauch nach Herkunft (kW)
    const P = [], C = [], A = [], G = [], S = [];
    let maxV = 0.5;
    for (let i = 0; i < D.n; i++) {
      const pv = D.pv[i], imp = D.imp[i], exp = D.exp[i], bin = D.bin[i], bout = D.bout[i];
      const cons = Math.max(0, pv + imp + bout - exp - bin);
      const pvHome = Math.min(pv, cons), batHome = Math.min(bout, cons - pvHome), gridHome = Math.max(0, cons - pvHome - batHome);
      P.push(pv / hrs); C.push(pvHome / hrs); A.push(batHome / hrs); G.push(gridHome / hrs); S.push(D.soc[i]);
      maxV = Math.max(maxV, pv / hrs, cons / hrs);
    }
    // Prognose-Kurven (alle 10 Minuten abgetastet, Nacht weggelassen)
    const span = D.n * D.slotMs, fcl = [];
    if (fc) for (const [k, cls] of [["om", "l-om"], ["fs", "l-fc"]]) {
      if (!fc[k]) continue;
      const pts = [];
      for (let t = D.start; t <= D.start + span; t += 6e5) pts.push([t, fc[k].at(t)]);
      const a = pts.findIndex((p) => p[1] > 0.005), b = pts.length - 1 - [...pts].reverse().findIndex((p) => p[1] > 0.005);
      if (a < 0) continue;
      const cut = pts.slice(Math.max(0, a - 1), Math.min(pts.length, b + 2));
      fcl.push({ cls, pts: cut });
      for (const p of cut) maxV = Math.max(maxV, p[1]);
    }
    const step = this._nice((maxV * 1.05) / 4), yMax = step * 4;
    const y = this._axes(s, W, H, pl, pr, pt, pb, yMax, step, "kW", (v) => this._n(v, Number.isInteger(step) ? 0 : 1));
    const x = (i) => pl + ((i + 0.5) / D.n) * (W - pl - pr);
    for (let h = 0; h <= 24; h += narrow ? 6 : 3) {
      const xx = pl + (h / 24) * (W - pl - pr);
      this._el("text", { x: xx, y: H - 8, "text-anchor": "middle", class: "ax" }, s).textContent = `${String(h).padStart(2, "0")}:00`;
    }
    const last = D.has.lastIndexOf(true);
    const upto = last >= 0 ? last + 1 : 0;
    const area = (lo, hi, cls) => {
      if (!upto) return;
      let d = `M${x(0)},${y(lo[0])}`;
      for (let i = 0; i < upto; i++) d += ` L${x(i)},${y(hi[i])}`;
      for (let i = upto - 1; i >= 0; i--) d += ` L${x(i)},${y(lo[i])}`;
      this._el("path", { d: d + " Z", class: cls }, s);
    };
    const z = new Array(D.n).fill(0);
    const c1 = C, c2 = C.map((v, i) => v + A[i]), c3 = c2.map((v, i) => v + G[i]);
    area(z, c1, "a-pv"); area(c1, c2, "a-bat"); area(c2, c3, "a-grid");
    const xt = (ms) => pl + ((ms - D.start) / span) * (W - pl - pr);
    for (const L of fcl) {
      const d = L.pts.map((p, i) => `${i ? "L" : "M"}${xt(p[0]).toFixed(1)},${y(p[1]).toFixed(1)}`).join(" ");
      if (!upto && L.cls === "l-fc") this._el("path", { d: `${d} L${xt(L.pts[L.pts.length - 1][0]).toFixed(1)},${y(0)} L${xt(L.pts[0][0]).toFixed(1)},${y(0)} Z`, class: "a-fc" }, s);
      this._el("path", { d, class: L.cls }, s);
    }
    if (upto) {
      let d = ""; for (let i = 0; i < upto; i++) d += `${i ? " L" : "M"}${x(i)},${y(P[i])}`;
      this._el("path", { d, class: "l-pv" }, s);
    }
    if (pr > 8 && upto) {
      const ys = (v) => pt + (H - pt - pb) * (1 - v / 100);
      for (const v of [0, 50, 100]) this._el("text", { x: W - pr + 4, y: ys(v) + 4, class: "ax soc-ax" }, s).textContent = `${v} %`;
      let d = "", on = false;
      for (let i = 0; i < upto; i++) { if (S[i] == null) { on = false; continue; } d += `${on ? " L" : " M"}${x(i)},${ys(S[i])}`; on = true; }
      if (d) this._el("path", { d, class: "l-soc" }, s);
    }
    // Jetzt-Markierung
    if (Date.now() > D.start && Date.now() < D.start + D.n * D.slotMs) {
      const xi = pl + ((Date.now() - D.start) / (D.n * D.slotMs)) * (W - pl - pr);
      this._el("line", { x1: xi, x2: xi, y1: pt, y2: H - pb, class: "now" }, s);
    }
    const hit = this._el("rect", { x: pl, y: pt, width: W - pl - pr, height: H - pt - pb, fill: "transparent", class: "hit" }, s);
    const show = (e) => {
      const r = s.getBoundingClientRect();
      const fx = ((e.clientX - r.left) / r.width) * W;
      const i = Math.max(0, Math.min(D.n - 1, Math.floor(((fx - pl) / (W - pl - pr)) * D.n)));
      const t0 = new Date(D.start + i * D.slotMs);
      const fmtT = (t) => t.toLocaleTimeString(this._lang, { hour: "2-digit", minute: "2-digit", timeZone: this._tz });
      const title = `${fmtT(t0)}–${fmtT(new Date(t0.getTime() + D.slotMs))}`;
      const mid = t0.getTime() + D.slotMs / 2;
      const fr = fc ? [[fc.fs, "fc"], [fc.om, "om"]].filter(([f]) => f).map(([f, k]) => [f.name, f.at(mid), "kW", k]) : [];
      if (i >= upto) {
        if (!fr.some((r) => r[1] > 0.005)) return this._tipHide();
        return this._tip(e, this._t("tip.forecast_title", { time: title }), fr, "");
      }
      this._tip(e, title, [
        [this._t("e.production"), P[i], "kW", "line"], [this._t("e.consumption"), c3[i], "kW", ""], [this._t("tip.from_sun"), C[i], "kW", "pv"], [this._t("e.from_battery"), A[i], "kW", "bat"], [this._t("e.from_grid"), G[i], "kW", "grid"],
      ].concat(fr.map((r) => [this._t("e.forecast", { name: r[0] }), r[1], "kW", r[3]])), S[i] != null ? [this._t("tip.soc", { n: Math.round(S[i]) }), "soc"] : "");
    };
    hit.addEventListener("pointermove", show);
    hit.addEventListener("pointerdown", show); // Antippen am Handy
    hit.addEventListener("pointerleave", (e) => { if (e.pointerType === "mouse") this._tipHide(); });
    box.innerHTML = ""; box.appendChild(s);
  }

  _tip(e, title, rows, extra) {
    const tip = this.shadowRoot.querySelector(".tip");
    const sw = rows.some((r) => r[3]) || Array.isArray(extra); // Farbmarken nur, wenn es welche gibt
    const lab = (txt, k) => `<span class="k">${sw ? this._swatch(k) : ""}${pvsEsc(txt)}</span>`;
    const [exT, exK] = Array.isArray(extra) ? extra : [extra, ""];
    tip.innerHTML = `<b></b>${rows.map(([a, v, u, k]) => `<div class="row${k ? "" : " sum"}">${lab(a, k)}<span>${u === "kW" ? this._n(v, 2) + " kW" : u === (this._curSym || "€") ? pvsEsc(this._eur(v)) : this._kwh(v)}</span></div>`).join("")}${exT ? `<div class="row ex">${lab(exT, exK)}</div>` : ""}`;
    tip.querySelector("b").textContent = title;
    tip.hidden = false;
    const card = this.shadowRoot.querySelector("ha-card").getBoundingClientRect();
    const tw = tip.offsetWidth, th = tip.offsetHeight;
    let L = e.clientX - card.left + 12, T = e.clientY - card.top + 12;
    if (L + tw > card.width - 4) L = e.clientX - card.left - tw - 12;
    if (T + th > card.height - 4) T = e.clientY - card.top - th - 12;
    tip.style.left = Math.max(4, L) + "px"; tip.style.top = Math.max(4, T) + "px";
  }
  _tipHide() { const t = this.shadowRoot.querySelector(".tip"); if (t) t.hidden = true; }
}

const PVS_CSS = `
:host { display: block; }
ha-card { display: block; position: relative; padding: 12px 14px 10px; overflow: hidden; container-type: inline-size; }
.title { font-size: 16px; font-weight: 500; color: var(--primary-text-color); margin: 0 2px 8px; }
.top { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 10px; }
.tabs { display: inline-flex; padding: 2px; border-radius: 10px; background: rgba(127,127,127,.1); }
.tabs button, .nav button { font: inherit; color: var(--secondary-text-color); background: none; border: 0; cursor: pointer; }
.tabs button { padding: 5px 11px; border-radius: 8px; font-size: 13px; }
.tabs button[aria-selected=true] { background: var(--card-background-color); color: var(--primary-text-color); box-shadow: 0 1px 2px rgba(0,0,0,.15); }
.nav { display: inline-flex; align-items: center; gap: 2px; }
.nav .prev, .nav .next { width: 32px; height: 32px; border-radius: 8px; font-size: 20px; line-height: 1; }
.nav .prev:hover, .nav .next:hover { background: rgba(127,127,127,.12); }
.nav button:disabled { opacity: .3; cursor: default; background: none; }
.nav .label { font-size: 14px; font-weight: 500; color: var(--primary-text-color); min-width: 9ch; padding: 4px 6px; border-radius: 8px; }
.nav .label:hover { background: rgba(127,127,127,.12); }
button:focus-visible { outline: 2px solid var(--primary-color, #03a9f4); outline-offset: 1px; }
.kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 1px; background: var(--divider-color, rgba(127,127,127,.2)); border: 1px solid var(--divider-color, rgba(127,127,127,.2)); border-radius: 10px; overflow: hidden; margin-bottom: 10px; }
.kpi { background: var(--card-background-color); padding: 7px 10px; display: flex; flex-direction: column; gap: 1px; min-width: 0; }
.kpi span { font-size: 11.5px; color: var(--secondary-text-color); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.kpi small { font-size: 11px; color: var(--secondary-text-color); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.kpi b { font-size: 15px; font-weight: 500; color: var(--primary-text-color); font-variant-numeric: tabular-nums; white-space: nowrap; }
.chart svg { display: block; width: 100%; height: auto; touch-action: pan-y; }
.msg { padding: 60px 0; text-align: center; color: var(--secondary-text-color); font-size: 14px; }
.msg a.elink { display: inline-block; margin-top: 4px; padding: 12px; color: var(--primary-color); font-weight: 500; text-decoration: none; }
.msg a.elink:hover, .msg a.elink:focus-visible { text-decoration: underline; }
text.ax { font-size: 10.5px; fill: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
line.grid { stroke: var(--divider-color, rgba(127,127,127,.2)); stroke-width: 1; }
rect.pv, path.a-pv { fill: var(--pvs-pv); }
rect.pvsoft { fill: var(--pvs-pv); opacity: .38; }
rect.gridc, path.a-grid { fill: var(--pvs-grid); }
path.a-bat { fill: var(--pvs-battery); }
path.a-pv, path.a-bat, path.a-grid { opacity: .82; }
path.l-pv { fill: none; stroke: var(--pvs-pv); stroke-width: 2; stroke-linejoin: round; filter: brightness(.85); }
path.l-soc { fill: none; stroke: var(--pvs-battery); stroke-width: 1.5; stroke-dasharray: 4 3; }
path.l-fc { fill: none; stroke: var(--pvs-pv); stroke-width: 1.8; stroke-dasharray: 7 4; stroke-linejoin: round; }
path.a-fc { fill: var(--pvs-pv); opacity: .14; }
path.l-om { fill: none; stroke: var(--pvs-compare); stroke-width: 2; stroke-dasharray: 0.1 4; stroke-linecap: round; }
line.prev { stroke: var(--primary-text-color); stroke-width: 2.5; stroke-linecap: round; }
line.now { stroke: var(--secondary-text-color); stroke-width: 1; stroke-dasharray: 2 3; }
rect.hit { cursor: pointer; }
.legend { display: flex; flex-wrap: wrap; gap: 4px 14px; font-size: 12px; color: var(--secondary-text-color); margin-top: 6px; }
.legend span { display: inline-flex; align-items: center; gap: 6px; }
.legend .hint { margin-left: auto; opacity: .8; }
.legend i.sw, .tip i.sw { width: 11px; height: 11px; border-radius: 3px; display: inline-block; flex: none; }
.legend i.sw.soft, .tip i.sw.soft { background: var(--pvs-pv); opacity: .38; }
.tip i.sw.none { visibility: hidden; }
.legend i.ln, .tip i.ln { width: 16px; height: 0; border-top: 2px solid var(--pvs-pv); display: inline-block; flex: none; }
.legend i.ln.soc, .tip i.ln.soc { border-top: 2px dashed var(--pvs-battery); }
.legend i.ln.prev, .tip i.ln.prev { border-top: 3px solid var(--primary-text-color); width: 12px; }
.legend i.ln.fc, .tip i.ln.fc { border-top: 2px dashed var(--pvs-pv); }
.legend i.ln.om, .tip i.ln.om { border-top: 2px dotted var(--pvs-compare); }
.tip i.ln { width: 11px; }
.tip .k { display: inline-flex; align-items: center; gap: 6px; }
.tip .row.sum { font-weight: 500; }
.note { font-size: 11.5px; color: var(--secondary-text-color); margin-top: 6px; min-height: 1em; }
.tip { position: absolute; z-index: 3; pointer-events: none; min-width: 170px; padding: 8px 10px; border-radius: 8px; background: var(--card-background-color); border: 1px solid var(--divider-color, rgba(127,127,127,.3)); box-shadow: 0 6px 18px rgba(0,0,0,.18); font-size: 12px; color: var(--primary-text-color); }
.tip b { display: block; margin-bottom: 4px; font-weight: 500; }
.tip .row { display: flex; justify-content: space-between; gap: 14px; font-variant-numeric: tabular-nums; }
.tip .row.ex { color: var(--secondary-text-color); margin-top: 3px; }
@media (max-width: 520px) { .kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); } .legend .hint { display: none; } }
@container (max-width: 520px) { .kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); } .legend .hint { display: none; } }
`;

// B-110: laufende Fassung melden (Fenster „Paket“ in Akku-Zellen). Die zuerst geladene Fassung definiert die Karte und
// trägt sich als v ein; jede weitere Kopie (zweite Ressource, alte Datei) kommt nur in die Liste alle.
try { const K = (globalThis.HA_BYD_KARTEN = globalThis.HA_BYD_KARTEN || {}), e = (K["pv-statistik"] = K["pv-statistik"] || { alle: [] }); e.alle.push(PVS_VERSION); if (!customElements.get("pv-statistik-card")) { e.v = PVS_VERSION; } } catch (e) { /* ohne globalThis/customElements */ }
if (!customElements.get("pv-statistik-card")) {
  customElements.define("pv-statistik-card", PvStatistikCard);
  window.customCards = window.customCards || [];
  const pl = ((I) => { try { let l = ""; try { l = JSON.parse(localStorage.getItem("selectedLanguage") || '""') || ""; } catch (e) { l = ""; } l = String(l || navigator.language || "en").toLowerCase().split(/[-_]/)[0]; return I[l] ? l : "en"; } catch (e) { return "en"; } })(PVS_I18N); // Kartenauswahl in der Sprache von HA (gespeichert, sonst Browser) – hass gibt es hier noch nicht
  window.customCards.push({ type: "pv-statistik-card", name: pvsT(pl, "card.name"), description: pvsT(pl, "card.desc"), preview: false });
  console.info(`%c PV-STATISTIK-CARD %c ${PVS_VERSION} `, "background:#E8A21A;color:#1a1a1a;font-weight:600", "background:#333;color:#fff");
}
