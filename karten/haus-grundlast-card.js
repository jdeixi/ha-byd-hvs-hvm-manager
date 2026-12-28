/*
 * Grundlast – was das Haus nachts braucht, wenn eigentlich nichts läuft.
 * type: custom:haus-grundlast-card   (ohne weitere Angaben: Die Karte sucht ihre Daten selbst)
 *
 * Zeigt den Verbrauch je Nacht (Ø der Stunden von from_hour bis to_hour) über 30 oder 90 Nächte, aufgeteilt in „aus dem Akku“
 * und „aus dem Netz“, dazu Ø, Trend, kWh pro Tag und Jahr (mit Preis), die gemessenen Geräte und den nicht gemessenen Rest.
 * Nächte mit einer Sonderlast (eine Stunde deutlich über dem Median, z. B. Auto laden) zählen nicht zum Ø und zum Trend.
 *
 * Woher die Daten kommen – was im YAML oder im Formular steht, hat immer Vorrang:
 *   Hausverbrauch   `load`, sonst der Sensor, den die Karte „PV-Energiefluss“ gefunden hat (globalThis.FBM_FINDEN), sonst
 *                   der Hauszähler im Energie-Dashboard (ab HA 2026.12), sonst gerechnet aus den anderen Zählern dort:
 *                   Bezug − Einspeisung + Akku entladen − Akku geladen + Sonne.
 *   Netz, Akku, Preis und einzelne Geräte kommen aus den Energie-Einstellungen (energy/get_prefs), die Werte aus der
 *   Langzeitstatistik (recorder/statistics_during_period, Stundenwerte). Die Karte liest nur, sie schaltet und speichert nichts.
 *
 * Einstellungen (alle freiwillig):
 *   load: sensor.x           Leistung des Hausverbrauchs in W oder kW, mit Langzeitstatistik (auch mit Minus gemeldet)
 *   from_hour, to_hour: 1, 5 Stunden der Nacht, Ortszeit des Hauses (auch über Mitternacht, z. B. 23 und 4)
 *   days: 30 | 90            Zeitraum beim Öffnen (Vorgabe 30)
 *   spike_w: 300             Sonderlast: höchste Stunde so viele Watt über dem Median der Nacht
 *   split: true | false      in Akku und Netz aufteilen (Vorgabe true, wenn ein Akku im Energie-Dashboard steht)
 *   price: 0.25 | sensor.x   Preis je kWh als Zahl oder Entität (…/kWh, ct/kWh, Rp./kWh, …/MWh); sonst aus den Energie-Einstellungen
 *   consumers: [ … ]         Geräte: "sensor.x", "sensor.licht_*" oder { entity, name, part_of }; `entity` (auch `entities`)
 *                            darf eine Liste sein, * steht für beliebige Zeichen. part_of (Name oder Entität) macht daraus eine
 *                            „davon“-Zeile unter einem anderen Gerät, das den Verbrauch schon mitmisst: Es zählt dann nicht doppelt.
 *   auto_consumers: true     dazu die einzelnen Geräte aus dem Energie-Dashboard
 *   show_consumers: true     Geräte anzeigen
 *   consumer_days: 14        Geräte: Ø über so viele Nächte (1–60)
 *   max_rows: 8, min_w: 0.5  so viele Geräte höchstens, und erst ab so viel Watt
 *   title, language: auto | de | en | it | fr | es | pt | cs | pl | sl | hr | sk | nl
 * Keine Abhängigkeiten, keine Zugriffe nach außen.
 */
const HGL_VERSION = "0.1.1";

/* ---------- Texte ---------- Deutsch und Englisch stehen hier, die übrigen Sprachen im Block darunter (aus der JSON-Datei
   daneben). Eine Sprache, die es nicht gibt, bekommt Englisch. */
const HGL_T = {
  de: {
    "card.name": "Grundlast", "card.desc": "Was das Haus nachts braucht, wenn eigentlich nichts läuft: je Nacht aus Akku und Netz, mit Trend, Kosten im Jahr und Geräten. Findet die Daten selbst.",
    "title": "Grundlast", "nights": "{n} Nächte", "win": "{a}–{b} Uhr", "load": "Lade die Nächte …",
    "last": "letzte Nacht", "last_old": "zuletzt", "spike": "Sonderlast", "back": "zurück", "now": "jetzt",
    "avg_n": "Ø {n} Nächte", "avg_1": "Ø 1 Nacht", "trend": "Trend", "flat": "gleichbleibend", "trend_v": "{v} W je Monat", "trend_ab": "ab {n} Nächten",
    "day": "am Tag (× 24 h)", "year": "im Jahr", "tip_split": "Akku {a}, Netz {g}",
    "leg.batt": "aus dem Akku", "leg.grid": "aus dem Netz", "leg.per": "je Nacht (Ø)", "leg.avg": "Ø", "leg.spike": "Sonderlast (nicht im Ø)",
    "dev.title": "Was läuft nachts?", "dev.sub": "davon {n}", "dev.more": "{n} weitere", "dev.rest": "nicht gemessen", "dev.n": "{n} N.",
    "dev.sum": "gemessen {a} von {b}", "dev.small": "{n} weitere unter {w}", "dev.old": "Verbraucher nur für die letzten {n} Nächte – hier der Ø.",
    "dev.none": "Hier steht, was nachts läuft, sobald du deine Geräte einträgst: Einstellungen → Dashboards → Energie → ⋮ → Bearbeiten → Einzelne Geräte (in neueren Fassungen „Einzelne elektrische Geräte“).",
    "ft": "Grundlast = Ø Hausverbrauch {w}, Quelle {n}", "ft_z": "Grundlast = Ø Hausverbrauch {w}, aus den Zählern im Energie-Dashboard", "ft_i": "Grundlast = Ø Hausverbrauch {w}, aus den Zählern im Energie-Dashboard, ohne Netzzähler", "ft_err": "Aktualisieren fehlgeschlagen",
    "akku.weg": "Der Akku-Zähler {n} hat seit mehr als zwei Tagen keine Werte. Die Nächte seither sind vielleicht zu niedrig.", "akku.neu": "Der Akku-Zähler {n} hat erst seit {d} Werte. War der Akku schon vorher da, sind die Nächte davor zu niedrig.",
    "no.src": "Der Hausverbrauch ist noch nicht bekannt.", "no.src_h": "Trage unter Einstellungen → Dashboards → Energie → ⋮ → Bearbeiten deine Zähler für Netz, Solar und Akku ein, oder wähle in den Einstellungen der Karte einen Sensor für den Hausverbrauch.",
    "no.batt": "Im Energie-Dashboard fehlt der Akku.", "no.batt_h": "Ohne ihn lässt sich der Verbrauch in der Nacht nicht rechnen. Trage ihn unter Einstellungen → Dashboards → Energie → ⋮ → Bearbeiten ein, oder wähle in den Einstellungen der Karte einen Sensor für den Hausverbrauch.",
    "no.prefs": "Die Energie-Einstellungen sind gerade nicht abrufbar.", "no.prefs_h": "In zwei Minuten kommt der nächste Versuch.",
    "no.stat": "Für {n} gibt es keine Statistik.", "no.stat_h": "Nimm einen Sensor in W oder kW mit Langzeitstatistik, oder lass das Feld leer: Dann sucht die Karte selbst.",
    "no.night": "Keine vollständige Nacht in der Statistik von {n}.", "no.night_z": "Noch keine vollständige Nacht in den Zählern des Energie-Dashboards.", "no.night_h": "Die Anzeige beginnt nach der ersten ganzen Nacht ({w}), der Trend ab {n} Nächten.",
    "err.stat": "Statistik nicht abrufbar: {e}", "err.draw": "Fehler beim Aufbau der Karte.",
    "err.obj": "Hier gehören Einstellungen hin, z. B. type: custom:haus-grundlast-card", "err.list": "{k}: hier gehört eine Liste hin", "err.load": "load: hier gehört ein Sensor hin, z. B. sensor.hausverbrauch",
    "aria.range": "Zeitraum", "aria.chart": "Hausverbrauch je Nacht in Watt, die Pfeiltasten wechseln die Nacht",
    "ed.found": "Gefunden: {x}", "ed.meters": "Zähler im Energie-Dashboard", "ed.none": "Nichts gefunden, bitte auswählen",
    "ed.load": "Hausverbrauch (Leistung)", "ed.load_h": "Nur nötig, wenn nichts gefunden wurde oder etwas nicht stimmt",
    "ed.sec_night": "Nacht", "ed.from_hour": "Nacht von", "ed.to_hour": "Nacht bis", "ed.hour": "Uhr", "ed.std": "Ohne Angabe: {x}", "ed.days": "Zeitraum beim Öffnen",
    "ed.spike_w": "Sonderlast ab", "ed.spike_w_h": "Liegt eine Stunde so weit über den anderen, zählt die Nacht nicht zum Ø", "ed.split": "Akku und Netz getrennt zeigen",
    "ed.sec_dev": "Geräte", "ed.show_consumers": "Geräte anzeigen", "ed.auto_consumers": "Geräte aus dem Energie-Dashboard", "ed.devices": "Weitere Geräte", "ed.devices_h": "Leistung oder Energie",
    "ed.name": "Name", "ed.part_of": "Steckt schon in", "ed.part_of_h": "Wenn ein anderes Gerät diesen Verbrauch mitmisst. Es zählt dann nicht doppelt",
    "ed.consumer_days": "Ø über die letzten", "ed.max_rows": "Höchstens so viele Geräte", "ed.min_w": "Geräte ab", "ed.nights_u": "Nächte",
    "ed.sec_more": "Preis und Aussehen", "ed.price_entity": "Strompreis: Sensor", "ed.price_num": "Strompreis: fester Wert", "ed.price_h": "Für die Kosten im Jahr", "ed.price_u": "Einheit zum Beispiel {c}/kWh oder ct/kWh", "ed.title": "Titel", "ed.language": "Sprache", "ed.lang_auto": "wie Home Assistant",
  },
  en: {
    "card.name": "Base load", "card.desc": "What your home uses at night when almost nothing is running: each night from battery and grid, with trend, cost per year and devices. Finds its data by itself.",
    "title": "Base load", "nights": "{n} nights", "win": "{a}–{b}", "load": "Loading the nights …",
    "last": "last night", "last_old": "latest night", "spike": "unusual load", "back": "back", "now": "now",
    "avg_n": "Average, {n} nights", "avg_1": "Average, 1 night", "trend": "Trend", "flat": "steady", "trend_v": "{v} W per month", "trend_ab": "after {n} nights",
    "day": "per day (× 24 h)", "year": "per year", "tip_split": "battery {a}, grid {g}",
    "leg.batt": "from the battery", "leg.grid": "from the grid", "leg.per": "per night (average)", "leg.avg": "average", "leg.spike": "unusual load (not in the average)",
    "dev.title": "What runs at night?", "dev.sub": "of which {n}", "dev.more": "{n} more", "dev.rest": "not measured", "dev.n": "{n} nights",
    "dev.sum": "measured {a} of {b}", "dev.small": "{n} more below {w}", "dev.old": "Devices only cover the last {n} nights – this is their average.",
    "dev.none": "What runs at night appears here once you add your devices: Settings → Dashboards → Energy → ⋮ → Edit → Individual devices (“Individual electrical devices” in newer versions).",
    "ft": "Base load = average home consumption {w}, source: {n}", "ft_z": "Base load = average home consumption {w}, from the meters in the energy dashboard", "ft_i": "Base load = average home consumption {w}, from the meters in the energy dashboard, without a grid meter", "ft_err": "update failed",
    "akku.weg": "The battery meter {n} has had no values for more than two days. The nights since then may be too low.", "akku.neu": "The battery meter {n} only has values since {d}. If the battery was there before, the earlier nights are too low.",
    "no.src": "The home consumption is not known yet.", "no.src_h": "Add your meters for grid, solar and battery under Settings → Dashboards → Energy → ⋮ → Edit, or choose a sensor for the home consumption in the settings of this card.",
    "no.batt": "The battery is missing in the energy dashboard.", "no.batt_h": "Without it, the consumption at night cannot be calculated. Add it under Settings → Dashboards → Energy → ⋮ → Edit, or choose a sensor for the home consumption in the settings of this card.",
    "no.prefs": "The energy settings are not available right now.", "no.prefs_h": "The card tries again in two minutes.",
    "no.stat": "There are no statistics for {n}.", "no.stat_h": "Use a sensor in W or kW with long-term statistics, or leave the field empty and the card finds the data by itself.",
    "no.night": "No complete night in the statistics of {n}.", "no.night_z": "No complete night in the meters of the energy dashboard yet.", "no.night_h": "The card starts after the first full night ({w}), the trend after {n} nights.",
    "err.stat": "Statistics not available: {e}", "err.draw": "The card could not be drawn.",
    "err.obj": "Expected settings here, for example type: custom:haus-grundlast-card", "err.list": "{k}: expected a list", "err.load": "load: expected a sensor, for example sensor.home_power",
    "aria.range": "Period", "aria.chart": "Home consumption per night in watts, the arrow keys move between nights",
    "ed.found": "Found: {x}", "ed.meters": "meters in the energy dashboard", "ed.none": "Nothing found, please choose",
    "ed.load": "Home consumption (power)", "ed.load_h": "Only needed if nothing was found or something is wrong",
    "ed.sec_night": "Night", "ed.from_hour": "Night from (hour)", "ed.to_hour": "Night until (hour)", "ed.hour": "", "ed.std": "If empty: {x}", "ed.days": "Period when opened",
    "ed.spike_w": "Unusual load from", "ed.spike_w_h": "If one hour is this far above the others, the night does not count for the average", "ed.split": "Show battery and grid separately",
    "ed.sec_dev": "Devices", "ed.show_consumers": "Show devices", "ed.auto_consumers": "Devices from the energy dashboard", "ed.devices": "More devices", "ed.devices_h": "Power or energy",
    "ed.name": "Name", "ed.part_of": "Already part of", "ed.part_of_h": "If another device already measures this one. It is then not counted twice",
    "ed.consumer_days": "Average over the last", "ed.max_rows": "Show at most this many devices", "ed.min_w": "Devices from", "ed.nights_u": "nights",
    "ed.sec_more": "Price and look", "ed.price_entity": "Electricity price: sensor", "ed.price_num": "Electricity price: fixed value", "ed.price_h": "For the cost per year", "ed.price_u": "Unit for example {c}/kWh or ct/kWh", "ed.title": "Title", "ed.language": "Language", "ed.lang_auto": "same as Home Assistant",
  },
};
// I18N-START (von werkzeuge/karten_sprachen.mjs erzeugt – Texte nur in haus-grundlast-card.i18n.json ändern)
const HGL_I18N = {
  it: {"card.name":"Carico base","card.desc":"Quanto consuma la casa di notte, quando in realtà non è in funzione nulla: per ogni notte da batteria e rete, con tendenza, costi annui e dispositivi. Trova i dati da sola.","title":"Carico base","nights":{"one":"{n} notte","other":"{n} notti"},"win":"{a}–{b}","load":"Caricamento delle notti …","last":"ultima notte","last_old":"notte più recente","spike":"carico insolito","back":"indietro","now":"ora","avg_n":{"one":"Media su {n} notte","other":"Media su {n} notti"},"avg_1":"Media su 1 notte","trend":"Tendenza","flat":"stabile","trend_v":"{v} W al mese","trend_ab":{"one":"dopo {n} notte","other":"dopo {n} notti"},"day":"al giorno (× 24 h)","year":"all’anno","tip_split":"batteria {a}, rete {g}","leg.batt":"dalla batteria","leg.grid":"dalla rete","leg.per":"per notte (media)","leg.avg":"media","leg.spike":"carico insolito (escluso dalla media)","dev.title":"Cosa è in funzione di notte?","dev.sub":"di cui {n}","dev.more":{"one":"{n} altro","other":"altri {n}"},"dev.rest":"non misurato","dev.n":{"one":"{n} notte","other":"{n} notti"},"dev.sum":"misurati {a} su {b}","dev.small":{"one":"{n} altro sotto {w}","other":"altri {n} sotto {w}"},"dev.old":{"one":"Dispositivi solo per l’ultima notte – qui la media.","other":"Dispositivi solo per le ultime {n} notti – qui la media."},"dev.none":"Qui appare cosa è in funzione di notte, appena inserisci i tuoi dispositivi: Impostazioni → Plance → Energia → ⋮ → Modifica → Dispositivi individuali (nelle versioni più recenti «Singoli dispositivi elettrici»).","ft":"Carico base = consumo medio della casa {w}, fonte {n}","ft_z":"Carico base = consumo medio della casa {w}, dai contatori della dashboard Energia","ft_i":"Carico base = consumo medio della casa {w}, dai contatori della dashboard Energia, senza contatore di rete","ft_err":"aggiornamento non riuscito","akku.weg":"Il contatore della batteria {n} non ha valori da più di due giorni. Da allora i valori delle notti potrebbero essere troppo bassi.","akku.neu":"Il contatore della batteria {n} ha valori solo dal {d}. Se la batteria c’era già prima, i valori delle notti precedenti sono troppo bassi.","no.src":"Il consumo della casa non è ancora noto.","no.src_h":"Inserisci in Impostazioni → Plance → Energia → ⋮ → Modifica i tuoi contatori per rete, solare e batteria, oppure scegli nelle impostazioni della scheda un sensore per il consumo della casa.","no.batt":"Nella dashboard Energia manca la batteria.","no.batt_h":"Senza la batteria non si può calcolare il consumo notturno. Inseriscila in Impostazioni → Plance → Energia → ⋮ → Modifica, oppure scegli nelle impostazioni della scheda un sensore per il consumo della casa.","no.prefs":"Al momento le impostazioni energia non sono disponibili.","no.prefs_h":"Il prossimo tentativo è tra due minuti.","no.stat":"Per {n} non c’è una statistica.","no.stat_h":"Usa un sensore in W o kW con statistica a lungo termine, oppure lascia vuoto il campo: in questo caso la scheda cerca da sola.","no.night":"Nessuna notte completa nella statistica di {n}.","no.night_z":"Ancora nessuna notte completa nei contatori della dashboard Energia.","no.night_h":{"one":"I valori appaiono dopo la prima notte intera ({w}), la tendenza dopo {n} notte.","other":"I valori appaiono dopo la prima notte intera ({w}), la tendenza dopo {n} notti."},"err.stat":"Statistica non disponibile: {e}","err.draw":"Errore durante la creazione della scheda.","err.obj":"Qui servono delle impostazioni, ad esempio type: custom:haus-grundlast-card","err.list":"{k}: qui serve un elenco","err.load":"load: qui serve un sensore, ad esempio sensor.consumo_casa","aria.range":"Periodo","aria.chart":"Consumo della casa per notte in watt, con i tasti freccia si passa da una notte all’altra","ed.found":"Trovato: {x}","ed.meters":"contatori della dashboard Energia","ed.none":"Nessun risultato, scegli tu","ed.load":"Consumo della casa (potenza)","ed.load_h":"Serve solo se non è stato trovato nulla o se qualcosa non torna","ed.sec_night":"Notte","ed.from_hour":"Notte dalle ore","ed.to_hour":"Notte fino alle ore","ed.hour":"","ed.std":"Se vuoto: {x}","ed.days":"Periodo all’apertura","ed.spike_w":"Carico insolito da","ed.spike_w_h":"Se un’ora supera le altre di così tanto, la notte non conta per la media","ed.split":"Mostra batteria e rete separatamente","ed.sec_dev":"Dispositivi","ed.show_consumers":"Mostra dispositivi","ed.auto_consumers":"Dispositivi dalla dashboard Energia","ed.devices":"Altri dispositivi","ed.devices_h":"Potenza o energia","ed.name":"Nome","ed.part_of":"Già incluso in","ed.part_of_h":"Se un altro dispositivo misura già anche questo consumo. Così non viene contato due volte","ed.consumer_days":"Media delle ultime","ed.max_rows":"Numero massimo di dispositivi","ed.min_w":"Dispositivi a partire da","ed.nights_u":"notti","ed.sec_more":"Prezzo e aspetto","ed.price_entity":"Prezzo dell’energia: sensore","ed.price_num":"Prezzo dell’energia: valore fisso","ed.price_h":"Per i costi annui","ed.price_u":"Unità, ad esempio {c}/kWh o ct/kWh","ed.title":"Titolo","ed.language":"Lingua","ed.lang_auto":"come Home Assistant"},
  fr: {"card.name":"Talon de consommation","card.desc":"Ce que la maison consomme la nuit quand presque rien ne fonctionne : pour chaque nuit, la part de la batterie et celle du réseau, avec la tendance, le coût annuel et les appareils. Trouve ses données automatiquement.","title":"Talon de consommation","nights":{"one":"{n} nuit","other":"{n} nuits"},"win":"{a}–{b}","load":"Chargement des nuits…","last":"la nuit dernière","last_old":"dernière nuit connue","spike":"consommation inhabituelle","back":"retour","now":"maintenant","avg_n":{"one":"Moyenne sur {n} nuit","other":"Moyenne sur {n} nuits"},"avg_1":"Moyenne sur 1 nuit","trend":"Tendance","flat":"stable","trend_v":"{v} W par mois","trend_ab":{"one":"à partir de {n} nuit","other":"à partir de {n} nuits"},"day":"par jour (× 24 h)","year":"par an","tip_split":"batterie {a}, réseau {g}","leg.batt":"depuis la batterie","leg.grid":"depuis le réseau","leg.per":"par nuit (moyenne)","leg.avg":"moyenne","leg.spike":"consommation inhabituelle (hors moyenne)","dev.title":"Qu’est-ce qui fonctionne la nuit ?","dev.sub":"dont {n}","dev.more":{"one":"{n} autre","other":"{n} autres"},"dev.rest":"non mesuré","dev.n":{"one":"{n} nuit","other":"{n} nuits"},"dev.sum":"{a} mesurés sur {b}","dev.small":{"one":"{n} autre sous {w}","other":"{n} autres sous {w}"},"dev.old":{"one":"Valeurs des appareils sur {n} nuit seulement – voici leur moyenne.","other":"Valeurs des appareils sur les {n} dernières nuits seulement – voici leur moyenne."},"dev.none":"Vous verrez ici ce qui fonctionne la nuit dès que vous aurez ajouté vos appareils : Paramètres → Tableaux de bord → Énergie → ⋮ → Modifier → Appareils individuels (« Appareils électriques individuels » dans les versions plus récentes).","ft":"Talon de consommation = consommation moyenne de la maison ({w}), source : {n}","ft_z":"Talon de consommation = consommation moyenne de la maison ({w}), d’après les compteurs du tableau de bord Énergie","ft_i":"Talon de consommation = consommation moyenne de la maison ({w}), d’après les compteurs du tableau de bord Énergie, sans compteur réseau","ft_err":"échec de la mise à jour","akku.weg":"Le compteur de batterie {n} n’a pas de valeurs depuis plus de deux jours. Depuis, les valeurs des nuits sont peut-être trop basses.","akku.neu":"Le compteur de batterie {n} n’a de valeurs que depuis le {d} ; si la batterie était déjà là avant, les valeurs des nuits précédentes sont trop basses.","no.src":"La consommation de la maison n’est pas encore connue.","no.src_h":"Ajoutez vos compteurs pour le réseau, le solaire et la batterie sous Paramètres → Tableaux de bord → Énergie → ⋮ → Modifier, ou choisissez un capteur pour la consommation de la maison dans les réglages de la carte.","no.batt":"La batterie manque dans le tableau de bord Énergie.","no.batt_h":"Sans elle, la consommation de la nuit ne peut pas être calculée. Ajoutez-la sous Paramètres → Tableaux de bord → Énergie → ⋮ → Modifier, ou choisissez un capteur pour la consommation de la maison dans les réglages de la carte.","no.prefs":"Les réglages énergie ne sont pas accessibles pour le moment.","no.prefs_h":"Prochain essai dans deux minutes.","no.stat":"Il n’y a pas de statistiques pour {n}.","no.stat_h":"Prenez un capteur en W ou kW avec des statistiques à long terme, ou laissez le champ vide : la carte cherche alors elle-même.","no.night":"Aucune nuit complète dans les statistiques pour {n}.","no.night_z":"Pas encore de nuit complète dans les compteurs du tableau de bord Énergie.","no.night_h":{"one":"L’affichage commence après la première nuit complète ({w}), la tendance à partir de {n} nuit.","other":"L’affichage commence après la première nuit complète ({w}), la tendance à partir de {n} nuits."},"err.stat":"Statistiques indisponibles : {e}","err.draw":"Erreur lors de la construction de la carte.","err.obj":"Des réglages sont attendus ici, p. ex. type: custom:haus-grundlast-card","err.list":"{k}: une liste est attendue ici","err.load":"load: un capteur est attendu ici, p. ex. sensor.home_power","aria.range":"Période","aria.chart":"Consommation de la maison par nuit en watts, les flèches du clavier changent de nuit","ed.found":"Trouvé : {x}","ed.meters":"compteurs du tableau de bord Énergie","ed.none":"Rien trouvé, veuillez choisir","ed.load":"Consommation de la maison (puissance)","ed.load_h":"Nécessaire seulement si rien n’a été trouvé ou si quelque chose n’est pas correct","ed.sec_night":"Nuit","ed.from_hour":"Nuit de","ed.to_hour":"Nuit jusqu’à","ed.hour":"h","ed.std":"Si vide : {x}","ed.days":"Période à l’ouverture","ed.spike_w":"Consommation inhabituelle à partir de","ed.spike_w_h":"Si une heure dépasse les autres d’autant, la nuit ne compte pas dans la moyenne","ed.split":"Afficher batterie et réseau séparément","ed.sec_dev":"Appareils","ed.show_consumers":"Afficher les appareils","ed.auto_consumers":"Appareils du tableau de bord Énergie","ed.devices":"Autres appareils","ed.devices_h":"Puissance ou énergie","ed.name":"Nom","ed.part_of":"Déjà compris dans","ed.part_of_h":"Si un autre appareil mesure aussi cette consommation. Elle n’est alors pas comptée deux fois","ed.consumer_days":"Moyenne sur les dernières","ed.max_rows":"Nombre maximal d’appareils","ed.min_w":"Appareils à partir de","ed.nights_u":"nuits","ed.sec_more":"Prix et apparence","ed.price_entity":"Prix de l’électricité : capteur","ed.price_num":"Prix de l’électricité : valeur fixe","ed.price_h":"Pour le coût annuel","ed.price_u":"Unité, par exemple {c}/kWh ou ct/kWh","ed.title":"Titre","ed.language":"Langue","ed.lang_auto":"comme Home Assistant"},
  es: {"card.name":"Consumo base","card.desc":"Lo que la casa consume de noche, cuando en realidad no hay nada en marcha: cada noche desglosada en batería y red, con tendencia, costes al año y aparatos. Encuentra los datos por sí misma.","title":"Consumo base","nights":{"one":"{n} noche","other":"{n} noches"},"win":"{a}–{b}","load":"Cargando las noches…","last":"última noche","last_old":"más reciente","spike":"consumo inusual","back":"volver","now":"ahora","avg_n":{"one":"Media de {n} noche","other":"Media de {n} noches"},"avg_1":"Media de 1 noche","trend":"Tendencia","flat":"estable","trend_v":"{v} W al mes","trend_ab":{"one":"a partir de {n} noche","other":"a partir de {n} noches"},"day":"al día (× 24 h)","year":"al año","tip_split":"batería {a}, red {g}","leg.batt":"de la batería","leg.grid":"de la red","leg.per":"por noche (media)","leg.avg":"media","leg.spike":"consumo inusual (no incluido en la media)","dev.title":"¿Qué consume de noche?","dev.sub":"incluido: {n}","dev.more":{"one":"{n} más","other":"{n} más"},"dev.rest":"no medido","dev.n":{"one":"{n} noche","other":"{n} noches"},"dev.sum":"medidos {a} de {b}","dev.small":{"one":"{n} más por debajo de {w}","other":"{n} más por debajo de {w}"},"dev.old":{"one":"Los aparatos solo cubren la última noche: aquí se ve su media.","other":"Los aparatos solo cubren las últimas {n} noches: aquí se ve su media."},"dev.none":"Aquí verás qué consume de noche en cuanto añadas tus aparatos: Configuración → Paneles de control → Energía → ⋮ → Editar → Dispositivos individuales (en versiones más recientes, «Dispositivos eléctricos individuales»).","ft":"Consumo base = consumo medio de la casa {w}; fuente: {n}","ft_z":"Consumo base = consumo medio de la casa {w}, según los contadores del panel de energía","ft_i":"Consumo base = consumo medio de la casa {w}, según los contadores del panel de energía, sin contador de red","ft_err":"error al actualizar","akku.weg":"El contador de la batería {n} no tiene valores desde hace más de dos días. Es posible que, desde entonces, los valores de las noches sean demasiado bajos.","akku.neu":"El contador de la batería {n} solo tiene valores desde el {d}; si la batería ya estaba antes, los valores de las noches anteriores son demasiado bajos.","no.src":"Aún no se conoce el consumo de la casa.","no.src_h":"Añade tus contadores de red, solar y batería en Configuración → Paneles de control → Energía → ⋮ → Editar, o elige en los ajustes de la tarjeta un sensor del consumo de la casa.","no.batt":"Falta la batería en el panel de energía.","no.batt_h":"Sin ella no se puede calcular el consumo de la noche. Añádela en Configuración → Paneles de control → Energía → ⋮ → Editar, o elige en los ajustes de la tarjeta un sensor del consumo de la casa.","no.prefs":"Ahora mismo no se pueden consultar los ajustes de energía.","no.prefs_h":"La tarjeta lo volverá a intentar en dos minutos.","no.stat":"No hay estadísticas de {n}.","no.stat_h":"Usa un sensor en W o kW con estadísticas a largo plazo, o deja el campo vacío: entonces la tarjeta busca por sí misma.","no.night":"No hay ninguna noche completa en las estadísticas de {n}.","no.night_z":"Aún no hay ninguna noche completa en los contadores del panel de energía.","no.night_h":{"one":"La tarjeta empieza a mostrar valores después de la primera noche completa ({w}); la tendencia, a partir de {n} noche.","other":"La tarjeta empieza a mostrar valores después de la primera noche completa ({w}); la tendencia, a partir de {n} noches."},"err.stat":"Estadísticas no disponibles: {e}","err.draw":"Error al crear la tarjeta.","err.obj":"Aquí deben ir ajustes, por ejemplo type: custom:haus-grundlast-card","err.list":"{k}: aquí debe ir una lista","err.load":"load: aquí debe ir un sensor, por ejemplo sensor.consumo_casa","aria.range":"Periodo","aria.chart":"Consumo de la casa por noche en vatios; las teclas de flecha cambian de noche","ed.found":"Encontrado: {x}","ed.meters":"contadores del panel de energía","ed.none":"No se ha encontrado nada, selecciónalo a mano","ed.load":"Consumo de la casa (potencia)","ed.load_h":"Solo es necesario si no se ha encontrado nada o algo no es correcto","ed.sec_night":"Noche","ed.from_hour":"Noche desde (hora)","ed.to_hour":"Noche hasta (hora)","ed.hour":"","ed.std":"Si se deja vacío: {x}","ed.days":"Periodo al abrir","ed.spike_w":"Consumo inusual a partir de","ed.spike_w_h":"Si una hora supera a las demás en esta cantidad, la noche no cuenta para la media","ed.split":"Mostrar batería y red por separado","ed.sec_dev":"Aparatos","ed.show_consumers":"Mostrar aparatos","ed.auto_consumers":"Aparatos del panel de energía","ed.devices":"Más aparatos","ed.devices_h":"Potencia o energía","ed.name":"Nombre","ed.part_of":"Ya incluido en","ed.part_of_h":"Si otro aparato ya incluye este consumo en su medición. Así no se cuenta dos veces","ed.consumer_days":"Media de las últimas","ed.max_rows":"Número máximo de aparatos","ed.min_w":"Aparatos a partir de","ed.nights_u":"noches","ed.sec_more":"Precio y aspecto","ed.price_entity":"Precio de la electricidad: sensor","ed.price_num":"Precio de la electricidad: valor fijo","ed.price_h":"Para los costes al año","ed.price_u":"Unidad, por ejemplo {c}/kWh o ct/kWh","ed.title":"Título","ed.language":"Idioma","ed.lang_auto":"igual que Home Assistant"},
  pt: {"card.name":"Consumo base","card.desc":"O que a casa consome à noite, quando quase nada está ligado: por noite, da bateria e da rede, com tendência, custo por ano e aparelhos. Encontra os dados sozinho.","title":"Consumo base","nights":{"one":"{n} noite","other":"{n} noites"},"win":"{a}–{b}","load":"A carregar as noites…","last":"última noite","last_old":"mais recente","spike":"consumo invulgar","back":"voltar","now":"agora","avg_n":{"one":"Média de {n} noite","other":"Média de {n} noites"},"avg_1":"Média de 1 noite","trend":"Tendência","flat":"estável","trend_v":"{v} W por mês","trend_ab":{"one":"a partir de {n} noite","other":"a partir de {n} noites"},"day":"por dia (× 24 h)","year":"por ano","tip_split":"bateria {a}, rede {g}","leg.batt":"da bateria","leg.grid":"da rede","leg.per":"por noite (média)","leg.avg":"média","leg.spike":"consumo invulgar (fora da média)","dev.title":"O que está ligado à noite?","dev.sub":"dos quais {n}","dev.more":{"one":"{n} outro","other":"{n} outros"},"dev.rest":"não medido","dev.n":{"one":"{n} noite","other":"{n} noites"},"dev.sum":"medidos {a} de {b}","dev.small":{"one":"{n} outro abaixo de {w}","other":"{n} outros abaixo de {w}"},"dev.old":{"one":"Aparelhos: só há valores de {n} noite – aqui está a média.","other":"Aparelhos: só há valores das últimas {n} noites – aqui está a média."},"dev.none":"Aqui aparece o que está ligado à noite, assim que adicionar os seus aparelhos: Configuração → Painéis → Energia → ⋮ → Editar → Dispositivos Individuais (em versões mais recentes, «Aparelhos elétricos individuais»).","ft":"Consumo base = média do consumo da casa {w}, fonte: {n}","ft_z":"Consumo base = média do consumo da casa {w}, a partir dos contadores do painel Energia","ft_i":"Consumo base = média do consumo da casa {w}, a partir dos contadores do painel Energia, sem contador da rede","ft_err":"falha na atualização","akku.weg":"O contador da bateria {n} não tem valores há mais de dois dias. Os valores das noites desde então podem ser demasiado baixos.","akku.neu":"O contador da bateria {n} só tem valores desde {d}: se a bateria já existia antes, os valores das noites anteriores são demasiado baixos.","no.src":"O consumo da casa ainda não é conhecido.","no.src_h":"Adicione os seus contadores da rede, da energia solar e da bateria em Configuração → Painéis → Energia → ⋮ → Editar, ou selecione nas definições do cartão um sensor para o consumo da casa.","no.batt":"Falta a bateria no painel Energia.","no.batt_h":"Sem ela não é possível calcular o consumo durante a noite. Adicione-a em Configuração → Painéis → Energia → ⋮ → Editar, ou selecione nas definições do cartão um sensor para o consumo da casa.","no.prefs":"De momento, as definições de energia não estão disponíveis.","no.prefs_h":"O cartão tenta novamente dentro de dois minutos.","no.stat":"Não há estatísticas para {n}.","no.stat_h":"Use um sensor em W ou kW com estatísticas de longo prazo ou deixe o campo vazio: nesse caso, o cartão procura sozinho.","no.night":"Nenhuma noite completa nas estatísticas de {n}.","no.night_z":"Ainda nenhuma noite completa nos contadores do painel Energia.","no.night_h":{"one":"Os valores aparecem depois da primeira noite completa ({w}), a tendência a partir de {n} noite.","other":"Os valores aparecem depois da primeira noite completa ({w}), a tendência a partir de {n} noites."},"err.stat":"Estatísticas indisponíveis: {e}","err.draw":"Erro ao criar o cartão.","err.obj":"Aqui devem estar definições, por exemplo type: custom:haus-grundlast-card","err.list":"{k}: aqui deve estar uma lista","err.load":"load: aqui deve estar um sensor, por exemplo sensor.consumo_casa","aria.range":"Período","aria.chart":"Consumo da casa por noite em watts; as teclas de seta mudam de noite","ed.found":"Encontrado: {x}","ed.meters":"contadores do painel Energia","ed.none":"Nada encontrado, por favor selecione","ed.load":"Consumo da casa (potência)","ed.load_h":"Só é necessário se nada foi encontrado ou se algo não está certo","ed.sec_night":"Noite","ed.from_hour":"Início da noite","ed.to_hour":"Fim da noite","ed.hour":"h","ed.std":"Se vazio: {x}","ed.days":"Período ao abrir","ed.spike_w":"Consumo invulgar a partir de","ed.spike_w_h":"Se uma hora ultrapassar as outras em pelo menos este valor, a noite não conta para a média","ed.split":"Mostrar bateria e rede em separado","ed.sec_dev":"Aparelhos","ed.show_consumers":"Mostrar aparelhos","ed.auto_consumers":"Aparelhos do painel Energia","ed.devices":"Outros aparelhos","ed.devices_h":"Potência ou energia","ed.name":"Nome","ed.part_of":"Já incluído em","ed.part_of_h":"Se outro aparelho também medir este consumo. Assim, não conta duas vezes","ed.consumer_days":"Média das últimas","ed.max_rows":"Número máximo de aparelhos","ed.min_w":"Aparelhos a partir de","ed.nights_u":"noites","ed.sec_more":"Preço e aspeto","ed.price_entity":"Preço da eletricidade: sensor","ed.price_num":"Preço da eletricidade: valor fixo","ed.price_h":"Para o custo anual","ed.price_u":"Unidade, por exemplo {c}/kWh ou ct/kWh","ed.title":"Título","ed.language":"Idioma","ed.lang_auto":"como o Home Assistant"},
  cs: {"card.name":"Stálý odběr","card.desc":"Co dům spotřebuje v noci, když vlastně nic neběží: pro každou noc z baterie a ze sítě, s trendem, náklady za rok a spotřebiči. Data si najde sama.","title":"Stálý odběr","nights":{"one":"{n} noc","few":"{n} noci","many":"{n} noci","other":"{n} nocí"},"win":"{a}–{b}","load":"Načítání nocí …","last":"minulá noc","last_old":"naposledy","spike":"mimořádný odběr","back":"zpět","now":"teď","avg_n":{"one":"Ø {n} noc","few":"Ø {n} noci","many":"Ø {n} noci","other":"Ø {n} nocí"},"avg_1":"Ø 1 noc","trend":"Trend","flat":"beze změny","trend_v":"{v} W za měsíc","trend_ab":{"one":"po {n} noci","few":"po {n} nocích","many":"po {n} noci","other":"po {n} nocích"},"day":"za den (× 24 h)","year":"za rok","tip_split":"baterie {a}, síť {g}","leg.batt":"z baterie","leg.grid":"ze sítě","leg.per":"za noc (Ø)","leg.avg":"průměr","leg.spike":"mimořádný odběr (není v průměru)","dev.title":"Co běží v noci?","dev.sub":"z toho {n}","dev.more":{"one":"{n} další","few":"{n} další","many":"{n} dalšího","other":"{n} dalších"},"dev.rest":"neměřeno","dev.n":{"one":"{n} noc","few":"{n} noci","many":"{n} noci","other":"{n} nocí"},"dev.sum":"naměřeno {a} z {b}","dev.small":{"one":"{n} další pod {w}","few":"{n} další pod {w}","many":"{n} dalšího pod {w}","other":"{n} dalších pod {w}"},"dev.old":{"one":"Hodnoty spotřebičů jsou jen za poslední noc – zde je jejich průměr.","few":"Hodnoty spotřebičů jsou jen za poslední {n} noci – zde je jejich průměr.","many":"Hodnoty spotřebičů jsou jen za posledních {n} noci – zde je jejich průměr.","other":"Hodnoty spotřebičů jsou jen za posledních {n} nocí – zde je jejich průměr."},"dev.none":"Jakmile zadáte své spotřebiče, uvidíte zde, co běží v noci: Nastavení → Ovládací panely → Energie → ⋮ → Upravit → Jednotlivá zařízení (v novějších verzích „Jednotlivá elektrická zařízení“).","ft":"Stálý odběr = Ø spotřeba domu {w}, zdroj: {n}","ft_z":"Stálý odběr = Ø spotřeba domu {w}, z měřičů v ovládacím panelu Energie","ft_i":"Stálý odběr = Ø spotřeba domu {w}, z měřičů v ovládacím panelu Energie, bez měřiče sítě","ft_err":"aktualizace se nezdařila","akku.weg":"Měřič baterie {n} nemá už více než dva dny žádné hodnoty. Hodnoty nocí od té doby jsou možná příliš nízké.","akku.neu":"Měřič baterie {n} má hodnoty teprve od {d}; pokud tu baterie byla už předtím, jsou hodnoty dřívějších nocí příliš nízké.","no.src":"Spotřeba domu zatím není známa.","no.src_h":"V Nastavení → Ovládací panely → Energie → ⋮ → Upravit zadejte měřiče sítě, FV a baterie, nebo v nastavení karty vyberte senzor spotřeby domu.","no.batt":"V ovládacím panelu Energie chybí baterie.","no.batt_h":"Bez ní nelze vypočítat noční spotřebu. Zadejte ji v Nastavení → Ovládací panely → Energie → ⋮ → Upravit, nebo v nastavení karty vyberte senzor spotřeby domu.","no.prefs":"Nastavení energie teď není dostupné.","no.prefs_h":"Další pokus proběhne za dvě minuty.","no.stat":"Pro {n} neexistuje žádná statistika.","no.stat_h":"Použijte senzor ve W nebo kW s dlouhodobou statistikou, nebo nechte pole prázdné: karta pak hledá sama.","no.night":"Statistika neobsahuje žádnou úplnou noc ({n}).","no.night_z":"V měřičích ovládacího panelu Energie zatím není žádná úplná noc.","no.night_h":{"one":"Zobrazení začne po první celé noci ({w}), trend po {n} noci.","few":"Zobrazení začne po první celé noci ({w}), trend po {n} nocích.","many":"Zobrazení začne po první celé noci ({w}), trend po {n} noci.","other":"Zobrazení začne po první celé noci ({w}), trend po {n} nocích."},"err.stat":"Statistika není dostupná: {e}","err.draw":"Chyba při sestavování karty.","err.obj":"Sem patří nastavení, např. type: custom:haus-grundlast-card","err.list":"{k}: sem patří seznam","err.load":"load: sem patří senzor, např. sensor.spotreba_domu","aria.range":"Období","aria.chart":"Spotřeba domu za jednotlivé noci ve wattech, šipkami přejdete na jinou noc","ed.found":"Nalezeno: {x}","ed.meters":"měřiče v ovládacím panelu Energie","ed.none":"Nic nenalezeno, vyberte prosím","ed.load":"Spotřeba domu (výkon)","ed.load_h":"Nutné jen tehdy, když se nic nenašlo nebo něco nesouhlasí","ed.sec_night":"Noc","ed.from_hour":"Noc od","ed.to_hour":"Noc do","ed.hour":"","ed.std":"Není-li vyplněno: {x}","ed.days":"Období při otevření","ed.spike_w":"Mimořádný odběr od","ed.spike_w_h":"Je-li odběr v jedné hodině o tolik vyšší než v ostatních, noc se do průměru (Ø) nepočítá","ed.split":"Zobrazit baterii a síť zvlášť","ed.sec_dev":"Spotřebiče","ed.show_consumers":"Zobrazit spotřebiče","ed.auto_consumers":"Spotřebiče z ovládacího panelu Energie","ed.devices":"Další spotřebiče","ed.devices_h":"Výkon nebo energie","ed.name":"Název","ed.part_of":"Už započteno v","ed.part_of_h":"Pokud tuto spotřebu měří zároveň jiný spotřebič. Nezapočítá se pak dvakrát","ed.consumer_days":"Průměr za posledních","ed.max_rows":"Nejvýše tolik spotřebičů","ed.min_w":"Spotřebiče od","ed.nights_u":"nocí","ed.sec_more":"Cena a vzhled","ed.price_entity":"Cena elektřiny: senzor","ed.price_num":"Cena elektřiny: pevná hodnota","ed.price_h":"Pro náklady za rok","ed.price_u":"Jednotka například {c}/kWh nebo ct/kWh","ed.title":"Název","ed.language":"Jazyk","ed.lang_auto":"podle Home Assistantu"},
  pl: {"card.name":"Stały pobór","card.desc":"Ile prądu dom zużywa nocą, gdy właściwie nic nie działa: każda noc z podziałem na baterię i sieć, z trendem, kosztami na rok i urządzeniami. Karta sama znajduje dane.","title":"Stały pobór","nights":{"one":"{n} noc","few":"{n} noce","many":"{n} nocy","other":"{n} nocy"},"win":"{a}–{b}","load":"Wczytywanie nocy …","last":"ostatnia noc","last_old":"ostatnio","spike":"nietypowe zużycie","back":"wstecz","now":"teraz","avg_n":{"one":"Średnia z {n} nocy","few":"Średnia z {n} nocy","many":"Średnia z {n} nocy","other":"Średnia z {n} nocy"},"avg_1":"Średnia z 1 nocy","trend":"Trend","flat":"bez zmian","trend_v":"{v} W na miesiąc","trend_ab":{"one":"po {n} nocy","few":"po {n} nocach","many":"po {n} nocach","other":"po {n} nocy"},"day":"dziennie (× 24 h)","year":"rocznie","tip_split":"bateria {a}, sieć {g}","leg.batt":"z baterii","leg.grid":"z sieci","leg.per":"na noc (średnio)","leg.avg":"średnia","leg.spike":"nietypowe zużycie (nie w średniej)","dev.title":"Co działa nocą?","dev.sub":"w tym: {n}","dev.more":{"one":"jeszcze {n} urządzenie","few":"jeszcze {n} urządzenia","many":"jeszcze {n} urządzeń","other":"jeszcze {n} urządzenia"},"dev.rest":"bez pomiaru","dev.n":{"one":"{n} noc","few":"{n} noce","many":"{n} nocy","other":"{n} nocy"},"dev.sum":"zmierzono {a} z {b}","dev.small":{"one":"jeszcze {n} urządzenie poniżej {w}","few":"jeszcze {n} urządzenia poniżej {w}","many":"jeszcze {n} urządzeń poniżej {w}","other":"jeszcze {n} urządzenia poniżej {w}"},"dev.old":{"one":"Odbiorniki tylko z ostatniej nocy – tu pokazano średnią.","few":"Odbiorniki tylko z ostatnich {n} nocy – tu pokazano średnią.","many":"Odbiorniki tylko z ostatnich {n} nocy – tu pokazano średnią.","other":"Odbiorniki tylko z ostatnich {n} nocy – tu pokazano średnią."},"dev.none":"Gdy wpiszesz swoje urządzenia, zobaczysz tu, co działa nocą: Ustawienia → Panele → Energia → ⋮ → Edytuj → Poszczególne urządzenia (w nowszych wersjach „Poszczególne urządzenia elektryczne”).","ft":"Stały pobór = średnie zużycie domu w godz. {w}, źródło: {n}","ft_z":"Stały pobór = średnie zużycie domu w godz. {w}, z liczników w panelu Energia","ft_i":"Stały pobór = średnie zużycie domu w godz. {w}, z liczników w panelu Energia, bez licznika sieci","ft_err":"aktualizacja nie powiodła się","akku.weg":"Licznik baterii {n} nie ma wartości od ponad dwóch dni. Wartości z nocy od tego czasu mogą być za niskie.","akku.neu":"Licznik baterii {n} ma wartości dopiero od {d}. Jeśli bateria była już wcześniej, wartości z wcześniejszych nocy są za niskie.","no.src":"Zużycie domu nie jest jeszcze znane.","no.src_h":"Wpisz swoje liczniki sieci, PV i baterii w Ustawienia → Panele → Energia → ⋮ → Edytuj albo wybierz czujnik zużycia domu w ustawieniach karty.","no.batt":"W panelu Energia brakuje baterii.","no.batt_h":"Bez niej nie można obliczyć zużycia w nocy. Wpisz ją w Ustawienia → Panele → Energia → ⋮ → Edytuj albo wybierz czujnik zużycia domu w ustawieniach karty.","no.prefs":"Ustawienia energii są teraz niedostępne.","no.prefs_h":"Następna próba za dwie minuty.","no.stat":"Nie ma statystyki dla czujnika {n}.","no.stat_h":"Użyj czujnika w W lub kW ze statystyką długoterminową albo zostaw pole puste, wtedy karta sama poszuka danych.","no.night":"Brak pełnej nocy w statystyce czujnika {n}.","no.night_z":"W licznikach panelu Energia nie ma jeszcze pełnej nocy.","no.night_h":{"one":"Karta pokaże wartości po pierwszej pełnej nocy ({w}), a trend po {n} nocy.","few":"Karta pokaże wartości po pierwszej pełnej nocy ({w}), a trend po {n} nocach.","many":"Karta pokaże wartości po pierwszej pełnej nocy ({w}), a trend po {n} nocach.","other":"Karta pokaże wartości po pierwszej pełnej nocy ({w}), a trend po {n} nocy."},"err.stat":"Statystyka niedostępna: {e}","err.draw":"Błąd podczas budowania karty.","err.obj":"Tu należy podać ustawienia, np. type: custom:haus-grundlast-card","err.list":"{k}: tu należy podać listę","err.load":"load: tu należy podać czujnik, np. sensor.home_power","aria.range":"Okres","aria.chart":"Zużycie domu na noc w watach, klawisze strzałek zmieniają noc","ed.found":"Znaleziono: {x}","ed.meters":"liczniki w panelu Energia","ed.none":"Nic nie znaleziono, wybierz","ed.load":"Zużycie domu (moc)","ed.load_h":"Potrzebne tylko wtedy, gdy nic nie znaleziono lub coś się nie zgadza","ed.sec_night":"Noc","ed.from_hour":"Noc od (godzina)","ed.to_hour":"Noc do (godzina)","ed.hour":"","ed.std":"Jeśli puste: {x}","ed.days":"Okres przy otwarciu","ed.spike_w":"Nietypowe zużycie od","ed.spike_w_h":"Jeśli jedna godzina jest o tyle wyższa od pozostałych, noc nie liczy się do średniej","ed.split":"Pokaż baterię i sieć osobno","ed.sec_dev":"Urządzenia","ed.show_consumers":"Pokaż urządzenia","ed.auto_consumers":"Urządzenia z panelu Energia","ed.devices":"Dodatkowe urządzenia","ed.devices_h":"Moc lub energia","ed.name":"Nazwa","ed.part_of":"Już wliczone w","ed.part_of_h":"Gdy inne urządzenie mierzy już także to zużycie. Nie liczy się ono wtedy podwójnie","ed.consumer_days":"Średnia z ostatnich","ed.max_rows":"Najwyżej tyle urządzeń","ed.min_w":"Urządzenia od","ed.nights_u":"nocy","ed.sec_more":"Cena i wygląd","ed.price_entity":"Cena prądu: czujnik","ed.price_num":"Cena prądu: stała wartość","ed.price_h":"Do kosztów rocznych","ed.price_u":"Jednostka, na przykład {c}/kWh lub ct/kWh","ed.title":"Tytuł","ed.language":"Język","ed.lang_auto":"jak w Home Assistant"},
  sl: {"card.name":"Osnovna poraba","card.desc":"Koliko hiša porabi ponoči, ko pravzaprav nič ne deluje: za vsako noč iz baterije in omrežja, s trendom, letnimi stroški in napravami. Podatke najde sama.","title":"Osnovna poraba","nights":{"one":"{n} noč","two":"{n} noči","few":"{n} noči","other":"{n} noči"},"win":"{a}–{b}","load":"Nalaganje noči …","last":"zadnja noč","last_old":"nazadnje","spike":"neobičajna poraba","back":"nazaj","now":"zdaj","avg_n":{"one":"Povprečje, {n} noč","two":"Povprečje, {n} noči","few":"Povprečje, {n} noči","other":"Povprečje, {n} noči"},"avg_1":"Povprečje, 1 noč","trend":"Trend","flat":"brez sprememb","trend_v":"{v} W na mesec","trend_ab":{"one":"po {n} noči","two":"po {n} nočeh","few":"po {n} nočeh","other":"po {n} nočeh"},"day":"na dan (× 24 h)","year":"na leto","tip_split":"baterija {a}, omrežje {g}","leg.batt":"iz baterije","leg.grid":"iz omrežja","leg.per":"na noč (Ø)","leg.avg":"povprečje","leg.spike":"neobičajna poraba (ni v povprečju)","dev.title":"Kaj deluje ponoči?","dev.sub":"od tega {n}","dev.more":{"one":"še {n} naprava","two":"še {n} napravi","few":"še {n} naprave","other":"še {n} naprav"},"dev.rest":"ni izmerjeno","dev.n":{"one":"{n} noč","two":"{n} noči","few":"{n} noči","other":"{n} noči"},"dev.sum":"izmerjeno {a} od {b}","dev.small":{"one":"še {n} naprava pod {w}","two":"še {n} napravi pod {w}","few":"še {n} naprave pod {w}","other":"še {n} naprav pod {w}"},"dev.old":{"one":"Porabniki so znani samo za zadnjo {n} noč – tukaj je njihovo povprečje.","two":"Porabniki so znani samo za zadnji {n} noči – tukaj je njihovo povprečje.","few":"Porabniki so znani samo za zadnje {n} noči – tukaj je njihovo povprečje.","other":"Porabniki so znani samo za zadnjih {n} noči – tukaj je njihovo povprečje."},"dev.none":"Tukaj bo prikazano, kaj deluje ponoči, ko boste vpisali svoje naprave: Nastavitve → Nadzorne plošče → Energija → ⋮ → Uredi → Posamezne naprave (v novejših različicah „Individual electrical devices“).","ft":"Osnovna poraba = Ø poraba hiše {w}, vir: {n}","ft_z":"Osnovna poraba = Ø poraba hiše {w}, iz števcev na nadzorni plošči Energija","ft_i":"Osnovna poraba = Ø poraba hiše {w}, iz števcev na nadzorni plošči Energija, brez števca omrežja","ft_err":"posodobitev ni uspela","akku.weg":"Števec baterije {n} že več kot dva dni nima vrednosti. Vrednosti za noči od takrat naprej so morda prenizke.","akku.neu":"Števec baterije {n} nima starejših vrednosti (prvi dan: {d}). Če ste baterijo imeli že prej, so vrednosti za noči pred tem dnem prenizke.","no.src":"Poraba hiše še ni znana.","no.src_h":"Pod Nastavitve → Nadzorne plošče → Energija → ⋮ → Uredi vpišite števce za omrežje, sonce in baterijo ali v nastavitvah kartice izberite senzor za porabo hiše.","no.batt":"Na nadzorni plošči Energija manjka baterija.","no.batt_h":"Brez nje nočne porabe ni mogoče izračunati. Vpišite jo pod Nastavitve → Nadzorne plošče → Energija → ⋮ → Uredi ali v nastavitvah kartice izberite senzor za porabo hiše.","no.prefs":"Nastavitve energije trenutno niso na voljo.","no.prefs_h":"Naslednji poskus bo čez dve minuti.","no.stat":"Senzor {n} nima statistike.","no.stat_h":"Uporabite senzor v W ali kW z dolgoročno statistiko ali pustite polje prazno: potem kartica podatke poišče sama.","no.night":"V statistiki senzorja {n} ni nobene popolne noči.","no.night_z":"V števcih na nadzorni plošči Energija še ni nobene popolne noči.","no.night_h":{"one":"Prikaz se začne po prvi celi noči ({w}), trend po {n} noči.","two":"Prikaz se začne po prvi celi noči ({w}), trend po {n} nočeh.","few":"Prikaz se začne po prvi celi noči ({w}), trend po {n} nočeh.","other":"Prikaz se začne po prvi celi noči ({w}), trend po {n} nočeh."},"err.stat":"Statistika ni na voljo: {e}","err.draw":"Napaka pri izrisu kartice.","err.obj":"Sem spadajo nastavitve, npr. type: custom:haus-grundlast-card","err.list":"{k}: sem spada seznam","err.load":"load: sem spada senzor, npr. sensor.home_power","aria.range":"Obdobje","aria.chart":"Poraba hiše po nočeh v vatih, s puščičnimi tipkami zamenjate noč","ed.found":"Najdeno: {x}","ed.meters":"števci na nadzorni plošči Energija","ed.none":"Nič ni najdeno, izberite","ed.load":"Poraba hiše (moč)","ed.load_h":"Potrebno samo, če ni bilo nič najdeno ali če kaj ni prav","ed.sec_night":"Noč","ed.from_hour":"Noč od (ura)","ed.to_hour":"Noč do (ura)","ed.hour":"","ed.std":"Brez vnosa: {x}","ed.days":"Obdobje ob odprtju","ed.spike_w":"Neobičajna poraba od","ed.spike_w_h":"Če je ena ura za toliko nad drugimi, se noč ne šteje v povprečje","ed.split":"Prikaži baterijo in omrežje ločeno","ed.sec_dev":"Naprave","ed.show_consumers":"Prikaži naprave","ed.auto_consumers":"Naprave z nadzorne plošče Energija","ed.devices":"Dodatne naprave","ed.devices_h":"Moč ali energija","ed.name":"Ime","ed.part_of":"Že zajeto v","ed.part_of_h":"Če to porabo že meri druga naprava. Potem se ne šteje dvojno","ed.consumer_days":"Povprečje zadnjih","ed.max_rows":"Največ toliko naprav","ed.min_w":"Naprave od","ed.nights_u":"noči","ed.sec_more":"Cena in videz","ed.price_entity":"Cena elektrike: senzor","ed.price_num":"Cena elektrike: stalna vrednost","ed.price_h":"Za letne stroške","ed.price_u":"Enota, na primer {c}/kWh ali ct/kWh","ed.title":"Naslov","ed.language":"Jezik","ed.lang_auto":"kot Home Assistant"},
  hr: {"card.name":"Bazna potrošnja","card.desc":"Koliko kuća troši noću kad zapravo ništa ne radi: za svaku noć iz baterije i mreže, s trendom, godišnjim troškom i uređajima. Podatke pronalazi sama.","title":"Bazna potrošnja","nights":{"one":"{n} noć","few":"{n} noći","other":"{n} noći"},"win":"{a}–{b}","load":"Učitavanje noći …","last":"prošla noć","last_old":"zadnji put","spike":"neobična potrošnja","back":"natrag","now":"sada","avg_n":{"one":"Prosjek, {n} noć","few":"Prosjek, {n} noći","other":"Prosjek, {n} noći"},"avg_1":"Prosjek, 1 noć","trend":"Trend","flat":"stabilno","trend_v":"{v} W mjesečno","trend_ab":{"one":"nakon {n} noći","few":"nakon {n} noći","other":"nakon {n} noći"},"day":"dnevno (× 24 h)","year":"godišnje","tip_split":"baterija {a}, mreža {g}","leg.batt":"iz baterije","leg.grid":"iz mreže","leg.per":"po noći (prosjek)","leg.avg":"prosjek","leg.spike":"neobična potrošnja (nije u prosjeku)","dev.title":"Koji uređaji rade noću?","dev.sub":"od toga {n}","dev.more":{"one":"još {n} uređaj","few":"još {n} uređaja","other":"još {n} uređaja"},"dev.rest":"nije izmjereno","dev.n":{"one":"{n} noć","few":"{n} noći","other":"{n} noći"},"dev.sum":"izmjereno {a} od {b}","dev.small":{"one":"još {n} uređaj ispod {w}","few":"još {n} uređaja ispod {w}","other":"još {n} uređaja ispod {w}"},"dev.old":{"one":"Podaci o potrošačima postoje samo za zadnju {n} noć – ovdje je njihov prosjek.","few":"Podaci o potrošačima postoje samo za zadnje {n} noći – ovdje je njihov prosjek.","other":"Podaci o potrošačima postoje samo za zadnjih {n} noći – ovdje je njihov prosjek."},"dev.none":"Ovdje će pisati koji uređaji rade noću čim ih unesete: Postavke → Nadzorne ploče → Energija → ⋮ → Edit → Pojedinačni uređaji (u novijim verzijama „Individual electrical devices”).","ft":"Bazna potrošnja = prosječna potrošnja kuće {w}, izvor: {n}","ft_z":"Bazna potrošnja = prosječna potrošnja kuće {w}, iz brojila na nadzornoj ploči Energija","ft_i":"Bazna potrošnja = prosječna potrošnja kuće {w}, iz brojila na nadzornoj ploči Energija, bez mrežnog brojila","ft_err":"ažuriranje nije uspjelo","akku.weg":"Brojilo baterije {n} već više od dva dana nema vrijednosti. Vrijednosti za noći otad možda su preniske.","akku.neu":"Brojilo baterije {n} tek od {d} ima vrijednosti. Ako je baterija postojala i prije, vrijednosti za ranije noći su preniske.","no.src":"Potrošnja kuće još nije poznata.","no.src_h":"Unesite svoja brojila za mrežu, FN i bateriju pod Postavke → Nadzorne ploče → Energija → ⋮ → Edit ili u postavkama kartice odaberite senzor potrošnje kuće.","no.batt":"Na nadzornoj ploči Energija nedostaje baterija.","no.batt_h":"Bez nje se noćna potrošnja ne može izračunati. Unesite je pod Postavke → Nadzorne ploče → Energija → ⋮ → Edit ili u postavkama kartice odaberite senzor potrošnje kuće.","no.prefs":"Postavke energije trenutačno nisu dostupne.","no.prefs_h":"Sljedeći pokušaj je za dvije minute.","no.stat":"Za {n} nema statistike.","no.stat_h":"Upotrijebite senzor u W ili kW s dugoročnom statistikom ili ostavite polje prazno: tada kartica sama traži podatke.","no.night":"U statistici za {n} nema nijedne potpune noći.","no.night_z":"Na brojilima s nadzorne ploče Energija još nema nijedne potpune noći.","no.night_h":{"one":"Prikaz počinje nakon prve cijele noći ({w}), a trend nakon {n} noći.","few":"Prikaz počinje nakon prve cijele noći ({w}), a trend nakon {n} noći.","other":"Prikaz počinje nakon prve cijele noći ({w}), a trend nakon {n} noći."},"err.stat":"Statistika nije dostupna: {e}","err.draw":"Greška pri prikazu kartice.","err.obj":"Ovdje trebaju biti postavke, npr. type: custom:haus-grundlast-card","err.list":"{k}: ovdje treba biti popis","err.load":"load: ovdje treba biti senzor, npr. sensor.home_power","aria.range":"Razdoblje","aria.chart":"Potrošnja kuće po noćima u vatima, noć mijenjate tipkama sa strelicama","ed.found":"Pronađeno: {x}","ed.meters":"brojila na nadzornoj ploči Energija","ed.none":"Ništa nije pronađeno, odaberite","ed.load":"Potrošnja kuće (snaga)","ed.load_h":"Potrebno samo ako ništa nije pronađeno ili nešto nije točno","ed.sec_night":"Noć","ed.from_hour":"Noć od","ed.to_hour":"Noć do","ed.hour":"h","ed.std":"Ako je prazno: {x}","ed.days":"Razdoblje pri otvaranju","ed.spike_w":"Neobična potrošnja od","ed.spike_w_h":"Ako je jedan sat toliko iznad ostalih, ta se noć ne računa u prosjek","ed.split":"Prikaži bateriju i mrežu odvojeno","ed.sec_dev":"Uređaji","ed.show_consumers":"Prikaži uređaje","ed.auto_consumers":"Uređaji s nadzorne ploče Energija","ed.devices":"Dodatni uređaji","ed.devices_h":"Snaga ili energija","ed.name":"Naziv","ed.part_of":"Već sadržano u","ed.part_of_h":"Ako drugi uređaj već mjeri i ovu potrošnju. Tada se ne računa dvaput","ed.consumer_days":"Prosjek zadnjih","ed.max_rows":"Najviše ovoliko uređaja","ed.min_w":"Uređaji od","ed.nights_u":"noći","ed.sec_more":"Cijena i izgled","ed.price_entity":"Cijena struje: senzor","ed.price_num":"Cijena struje: fiksna vrijednost","ed.price_h":"Za godišnji trošak","ed.price_u":"Jedinica, na primjer {c}/kWh ili ct/kWh","ed.title":"Naslov","ed.language":"Jezik","ed.lang_auto":"kao Home Assistant"},
  sk: {"card.name":"Stály odber","card.desc":"Koľko dom spotrebuje v noci, keď v podstate nič nebeží: za každú noc z batérie a zo siete, s trendom, ročnými nákladmi a spotrebičmi. Údaje si nájde sama.","title":"Stály odber","nights":{"one":"{n} noc","few":"{n} noci","many":"{n} noci","other":"{n} nocí"},"win":"{a}–{b}","load":"Načítavajú sa noci …","last":"minulá noc","last_old":"naposledy","spike":"mimoriadny odber","back":"späť","now":"teraz","avg_n":{"one":"Priemer za {n} noc","few":"Priemer za {n} noci","many":"Priemer za {n} noci","other":"Priemer za {n} nocí"},"avg_1":"Priemer za 1 noc","trend":"Trend","flat":"bez zmeny","trend_v":"{v} W za mesiac","trend_ab":{"one":"od {n} noci","few":"od {n} nocí","many":"od {n} noci","other":"od {n} nocí"},"day":"za deň (× 24 h)","year":"za rok","tip_split":"batéria {a}, sieť {g}","leg.batt":"z batérie","leg.grid":"zo siete","leg.per":"za noc (Ø)","leg.avg":"priemer","leg.spike":"mimoriadny odber (nie je v priemere)","dev.title":"Čo beží v noci?","dev.sub":"z toho {n}","dev.more":{"one":"{n} ďalší","few":"{n} ďalšie","many":"{n} ďalšieho","other":"{n} ďalších"},"dev.rest":"nemerané","dev.n":{"one":"{n} noc","few":"{n} noci","many":"{n} noci","other":"{n} nocí"},"dev.sum":"namerané {a} z {b}","dev.small":{"one":"{n} ďalší pod {w}","few":"{n} ďalšie pod {w}","many":"{n} ďalšieho pod {w}","other":"{n} ďalších pod {w}"},"dev.old":{"one":"Spotrebiče len za poslednú {n} noc – tu je priemer.","few":"Spotrebiče len za posledné {n} noci – tu je priemer.","many":"Spotrebiče len za posledných {n} noci – tu je priemer.","other":"Spotrebiče len za posledných {n} nocí – tu je priemer."},"dev.none":"Čo beží v noci, uvidíte tu, keď pridáte svoje zariadenia: Nastavenia → Panely → Energie → ⋮ → Upraviť → Jednotlivé zariadenia (v novších verziách „Jednotlivé elektrické zariadenia“).","ft":"Stály odber = Ø spotreba domu {w}, zdroj {n}","ft_z":"Stály odber = Ø spotreba domu {w}, z meračov v energetickom paneli","ft_i":"Stály odber = Ø spotreba domu {w}, z meračov v energetickom paneli, bez sieťového merača","ft_err":"aktualizácia zlyhala","akku.weg":"Merač batérie {n} nemá už viac ako dva dni žiadne hodnoty. Údaje za noci odvtedy sú možno príliš nízke.","akku.neu":"Merač batérie {n} má hodnoty až od {d}; ak tu batéria bola už predtým, údaje za skoršie noci sú príliš nízke.","no.src":"Spotreba domu zatiaľ nie je známa.","no.src_h":"V časti Nastavenia → Panely → Energie → ⋮ → Upraviť zadajte svoje merače pre sieť, solárnu elektráreň a batériu alebo v nastaveniach karty vyberte senzor spotreby domu.","no.batt":"V energetickom paneli chýba batéria.","no.batt_h":"Bez nej sa nočná spotreba nedá vypočítať. Pridajte ju v časti Nastavenia → Panely → Energie → ⋮ → Upraviť alebo v nastaveniach karty vyberte senzor spotreby domu.","no.prefs":"Nastavenia energie sú momentálne nedostupné.","no.prefs_h":"Ďalší pokus bude o dve minúty.","no.stat":"Pre {n} neexistuje štatistika.","no.stat_h":"Použite senzor vo W alebo kW s dlhodobou štatistikou alebo nechajte pole prázdne: karta potom údaje vyhľadá sama.","no.night":"V štatistike entity {n} nie je žiadna úplná noc.","no.night_z":"V meračoch energetického panela zatiaľ nie je žiadna úplná noc.","no.night_h":{"one":"Zobrazenie sa začne po prvej celej noci ({w}), trend od {n} noci.","few":"Zobrazenie sa začne po prvej celej noci ({w}), trend od {n} nocí.","many":"Zobrazenie sa začne po prvej celej noci ({w}), trend od {n} noci.","other":"Zobrazenie sa začne po prvej celej noci ({w}), trend od {n} nocí."},"err.stat":"Štatistika nie je dostupná: {e}","err.draw":"Chyba pri zobrazení karty.","err.obj":"Sem patria nastavenia, napr. type: custom:haus-grundlast-card","err.list":"{k}: sem patrí zoznam","err.load":"load: sem patrí senzor, napr. sensor.home_power","aria.range":"Obdobie","aria.chart":"Spotreba domu za noc vo wattoch, šípkami prepínate noci","ed.found":"Nájdené: {x}","ed.meters":"merače v energetickom paneli","ed.none":"Nič sa nenašlo, vyberte, prosím","ed.load":"Spotreba domu (výkon)","ed.load_h":"Potrebné len vtedy, keď sa nič nenašlo alebo niečo nesedí","ed.sec_night":"Noc","ed.from_hour":"Noc od","ed.to_hour":"Noc do","ed.hour":"","ed.std":"Ak nič nezadáte: {x}","ed.days":"Obdobie pri otvorení","ed.spike_w":"Mimoriadny odber od","ed.spike_w_h":"Ak je niektorá hodina o toľko nad ostatnými, noc sa nepočíta do priemeru","ed.split":"Zobraziť batériu a sieť zvlášť","ed.sec_dev":"Spotrebiče","ed.show_consumers":"Zobraziť spotrebiče","ed.auto_consumers":"Spotrebiče z energetického panela","ed.devices":"Ďalšie spotrebiče","ed.devices_h":"Výkon alebo energia","ed.name":"Názov","ed.part_of":"Už je zahrnutý v","ed.part_of_h":"Ak túto spotrebu už zahŕňa meranie iného spotrebiča. Potom sa nezapočíta dvakrát","ed.consumer_days":"Priemer za posledných","ed.max_rows":"Najviac toľko spotrebičov","ed.min_w":"Spotrebiče od","ed.nights_u":"nocí","ed.sec_more":"Cena a vzhľad","ed.price_entity":"Cena elektriny: senzor","ed.price_num":"Cena elektriny: pevná hodnota","ed.price_h":"Na výpočet nákladov za rok","ed.price_u":"Jednotka, napríklad {c}/kWh alebo ct/kWh","ed.title":"Názov","ed.language":"Jazyk","ed.lang_auto":"ako Home Assistant"},
  nl: {"card.name":"Basislast","card.desc":"Wat je huis ’s nachts verbruikt als er eigenlijk niets aanstaat: per nacht uit batterij en net, met trend, kosten per jaar en apparaten. Vindt de gegevens zelf.","title":"Basislast","nights":{"one":"{n} nacht","other":"{n} nachten"},"win":"{a}–{b}","load":"Nachten worden geladen …","last":"afgelopen nacht","last_old":"laatst bekende nacht","spike":"ongewoon verbruik","back":"terug","now":"nu","avg_n":{"one":"Gemiddelde van {n} nacht","other":"Gemiddelde van {n} nachten"},"avg_1":"Gemiddelde van 1 nacht","trend":"Trend","flat":"stabiel","trend_v":"{v} W per maand","trend_ab":{"one":"vanaf {n} nacht","other":"vanaf {n} nachten"},"day":"per dag (× 24 uur)","year":"per jaar","tip_split":"batterij {a}, net {g}","leg.batt":"uit de batterij","leg.grid":"uit het net","leg.per":"per nacht (gemiddeld)","leg.avg":"gemiddelde","leg.spike":"ongewoon verbruik (niet in het gemiddelde)","dev.title":"Wat staat er ’s nachts aan?","dev.sub":"waarvan {n}","dev.more":{"one":"{n} ander","other":"{n} andere"},"dev.rest":"niet gemeten","dev.n":{"one":"{n} nacht","other":"{n} nachten"},"dev.sum":"{a} van {b} gemeten","dev.small":{"one":"{n} ander onder {w}","other":"{n} andere onder {w}"},"dev.old":{"one":"Van de verbruikers zijn er alleen waarden van de laatste nacht – hier staat het gemiddelde.","other":"Van de verbruikers zijn er alleen waarden van de laatste {n} nachten – hier staat het gemiddelde."},"dev.none":"Hier staat wat er ’s nachts aanstaat, zodra je je apparaten toevoegt: Instellingen → Dashboards → Energie → ⋮ → Wijzig → Individuele apparaten (in nieuwere versies “Individuele elektrische apparaten”).","ft":"Basislast = gemiddeld huisverbruik {w}, bron: {n}","ft_z":"Basislast = gemiddeld huisverbruik {w}, uit de meters in het energiedashboard","ft_i":"Basislast = gemiddeld huisverbruik {w}, uit de meters in het energiedashboard, zonder netmeter","ft_err":"bijwerken mislukt","akku.weg":"De batterijmeter {n} heeft al meer dan twee dagen geen waarden. De nachten sindsdien zijn misschien te laag.","akku.neu":"De batterijmeter {n} heeft pas sinds {d} waarden. Was de batterij er al eerder, dan zijn de nachten daarvoor te laag.","no.src":"Het huisverbruik is nog niet bekend.","no.src_h":"Voeg onder Instellingen → Dashboards → Energie → ⋮ → Wijzig je meters voor net, zonne-energie en batterij toe, of kies in de instellingen van de kaart een sensor voor het huisverbruik.","no.batt":"In het energiedashboard ontbreekt de batterij.","no.batt_h":"Zonder de batterij is het verbruik ’s nachts niet te berekenen. Voeg hem toe onder Instellingen → Dashboards → Energie → ⋮ → Wijzig, of kies in de instellingen van de kaart een sensor voor het huisverbruik.","no.prefs":"De energie-instellingen zijn op dit moment niet beschikbaar.","no.prefs_h":"Over twee minuten volgt een nieuwe poging.","no.stat":"Voor {n} zijn er geen statistieken.","no.stat_h":"Gebruik een sensor in W of kW met langetermijnstatistieken, of laat het veld leeg: dan zoekt de kaart zelf.","no.night":"Geen volledige nacht in de statistieken van {n}.","no.night_z":"Nog geen volledige nacht in de meters van het energiedashboard.","no.night_h":{"one":"De weergave begint na de eerste volledige nacht ({w}), de trend vanaf {n} nacht.","other":"De weergave begint na de eerste volledige nacht ({w}), de trend vanaf {n} nachten."},"err.stat":"Statistieken niet beschikbaar: {e}","err.draw":"Fout bij het opbouwen van de kaart.","err.obj":"Hier horen instellingen te staan, bijv. type: custom:haus-grundlast-card","err.list":"{k}: hier hoort een lijst te staan","err.load":"load: hier hoort een sensor te staan, bijv. sensor.home_power","aria.range":"Periode","aria.chart":"Huisverbruik per nacht in watt, met de pijltoetsen wissel je van nacht","ed.found":"Gevonden: {x}","ed.meters":"meters in het energiedashboard","ed.none":"Niets gevonden, maak een keuze","ed.load":"Huisverbruik (vermogen)","ed.load_h":"Alleen nodig als er niets is gevonden of iets niet klopt","ed.sec_night":"Nacht","ed.from_hour":"Nacht van","ed.to_hour":"Nacht tot","ed.hour":"uur","ed.std":"Indien leeg: {x}","ed.days":"Periode bij het openen","ed.spike_w":"Ongewoon verbruik vanaf","ed.spike_w_h":"Ligt één uur zo ver boven de andere, dan telt de nacht niet mee voor het gemiddelde","ed.split":"Batterij en net apart tonen","ed.sec_dev":"Apparaten","ed.show_consumers":"Apparaten tonen","ed.auto_consumers":"Apparaten uit het energiedashboard","ed.devices":"Meer apparaten","ed.devices_h":"Vermogen of energie","ed.name":"Naam","ed.part_of":"Zit al in","ed.part_of_h":"Als een ander apparaat dit verbruik al meemeet. Het telt dan niet dubbel","ed.consumer_days":"Gemiddelde over de laatste","ed.max_rows":"Hoogstens zoveel apparaten","ed.min_w":"Apparaten vanaf","ed.nights_u":"nachten","ed.sec_more":"Prijs en uiterlijk","ed.price_entity":"Stroomprijs: sensor","ed.price_num":"Stroomprijs: vaste waarde","ed.price_h":"Voor de kosten per jaar","ed.price_u":"Eenheid, bijvoorbeeld {c}/kWh of ct/kWh","ed.title":"Titel","ed.language":"Taal","ed.lang_auto":"zoals Home Assistant"},
};
// I18N-END
Object.assign(HGL_T, HGL_I18N);
const hglSprache = (hass, cfg) => {
  let l = (cfg && cfg.language && cfg.language !== "auto" && cfg.language) || (hass && ((hass.locale && hass.locale.language) || hass.language));
  if (!l) { try { l = JSON.parse(localStorage.getItem("selectedLanguage") || "null"); } catch (e) { l = null; } l = l || (typeof navigator !== "undefined" && navigator.language) || "en"; }
  const g = String(l).toLowerCase().split(/\W/)[0]; // „pt-BR“ → pt
  return /^qps/.test(l) ? "qps" : Object.prototype.hasOwnProperty.call(HGL_T, g) ? g : "en";
};
// Fehlt ein Text in einer Sprache, steht er auf Englisch da.
// "qps" (nur Prüfung): jeder übersetzte Text steht in ⟦…⟧ – was ohne Klammern erscheint, ist nicht übersetzt
const hglText = (l, k, v) => {
  const D = HGL_T[l] || HGL_T.en, eigen = D[k] != null;
  let t = eigen ? D[k] : HGL_T.en[k] != null ? HGL_T.en[k] : k;
  if (typeof t === "object") { // Mehrzahl { one, few, many, other }: die Form zu {n} in der Sprache, aus der der Text kommt
    const s = eigen && l !== "qps" ? l : "en"; let f = "other";
    try { f = new Intl.PluralRules(s).select(Number((v || {}).n)); } catch (e) { /* alter Browser */ }
    t = t[f] != null ? t[f] : t.other;
  }
  const x = t.replace(/\{(\w+)\}/g, (m, n) => (v && v[n] != null ? v[n] : m));
  return l === "qps" ? `⟦${x}⟧` : x;
};

/* ---------- Hilfen ---------- */
const HGL_NA = ["unavailable", "unknown"], HGL_STD = { from_hour: 1, to_hour: 5, spike_w: 300, consumer_days: 14, max_rows: 8, min_w: 0.5 }, HGL_TREND = 10, HGL_H = 36e5, HGL_TAG = 864e5;
const hglEsc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const hglObj = (x) => !!x && typeof x === "object" && !Array.isArray(x);
const hglLeer = (x) => x === undefined || x === null || x === "";
const hglZahl = (x) => (hglLeer(x) || typeof x === "boolean" || !isFinite(Number(x)) ? null : Number(x));
const hglLang = (h) => (h && ((h.locale && h.locale.language) || h.language)) || "en";
const hglFmt = (h, v, d = 0) => (v == null || !isFinite(v) ? "–" : v.toLocaleString(hglLang(h), { minimumFractionDigits: d, maximumFractionDigits: d }));
const hglW = (h, v) => (v == null ? "–" : `${hglFmt(h, v, Math.abs(v) < 10 ? 1 : 0)} W`);
const hglKwh = (h, v) => (v == null ? "–" : `${hglFmt(h, v, Math.abs(v) < 10 ? 1 : 0)} kWh`);
const hglNum = (s) => { const v = s && !HGL_NA.includes(String(s.state)) ? parseFloat(s.state) : NaN; return isFinite(v) ? v : null; };
const hglEinheit = (s) => String(((s && s.attributes) || {}).unit_of_measurement || "");
const hglFaktor = (s) => ({ W: 1, kW: 1000 })[hglEinheit(s)] || 0; // Leistung → W; 0 = keine Leistung
const hglAvg = (a) => (a.length ? a.reduce((x, y) => x + y, 0) / a.length : null);
const hglMed = (a) => { if (!a.length) return null; const s = [...a].sort((x, y) => x - y), m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };
const hglName = (h, id) => { const s = h.states[id]; return (s && s.attributes && s.attributes.friendly_name) || id; };
// kWh in einer Stunde: Ein Zähler, der zurückspringt oder neu anfängt, liefert Mengen, die es in einer Stunde nicht gibt
const hglEcht = (kwh) => kwh != null && kwh > -0.01 && kwh < 100;
const hglKlein = (s) => String(s == null ? "" : s).trim().toLowerCase();

/* Vorrat für alle Karten dieser Datei: Home Assistant baut die Vorschau im Formular bei jedem Tastendruck neu auf. Ohne ihn
 * fragte jede neue Karte alles noch einmal ab und zeigte so lange „Lade …“. Eine Antwort gilt fünf Minuten, Fehler nie.
 * → { t, da, v, p, neu }: v steht da, sobald da; sonst p. Ist sie älter als `frisch`, wird nebenbei neu gefragt (neu). */
const HGL_VORRAT = new WeakMap(), HGL_MERK = 5 * 60e3;
function hglFrage(h, key, hol, frisch = Infinity) {
  const wer = h.connection || h.callWS, now = Date.now(); let M = HGL_VORRAT.get(wer); if (!M) HGL_VORRAT.set(wer, (M = new Map()));
  for (const [k, x] of M) if (Math.abs(now - x.t) > (x.da ? HGL_MERK : 30e3)) M.delete(k);
  const frag = () => { const y = { t: now, da: false }; y.p = (async () => hol())().then((v) => { y.da = true; y.v = v; M.set(key, y); return v; }); return y; };
  let x = M.get(key);
  if (!x) { x = frag(); M.set(key, x); const y = x; y.p.catch(() => { if (M.get(key) === y) M.delete(key); }); }
  else if (x.da && now - x.t > frisch && !x.neu) { x.neu = frag().p; x.neu.catch(() => { x.neu = null; }); }
  return x;
}

const HGL_DF = new Map();
const hglDF = (l, o) => { const k = l + JSON.stringify(o); if (!HGL_DF.has(k)) HGL_DF.set(k, new Intl.DateTimeFormat(l, o)); return HGL_DF.get(k); };
// Ortszeit des Hauses: Zeitstempel → { day: "JJJJ-MM-TT", hour }; gemerkt, weil dieselben Stunden bei jedem Zeichnen vorkommen
const HGL_ZEIT = {};
function hglOrtszeit(tz) {
  if (!HGL_ZEIT[tz]) {
    const o = { year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", hourCycle: "h23" }, M = new Map();
    let f; try { f = new Intl.DateTimeFormat("en-CA", { timeZone: tz, ...o }); } catch (e) { f = new Intl.DateTimeFormat("en-CA", o); }
    HGL_ZEIT[tz] = (ms) => {
      let r = M.get(ms); if (r) return r;
      const p = {}; for (const x of f.formatToParts(new Date(ms))) p[x.type] = x.value;
      r = { day: `${p.year}-${p.month}-${p.day}`, hour: Number(p.hour) % 24 };
      if (M.size > 2e4) M.clear();
      M.set(ms, r); return r;
    };
  }
  return HGL_ZEIT[tz];
}
const hglZone = (h) => (h && h.config && h.config.time_zone) || Intl.DateTimeFormat().resolvedOptions().timeZone;
const hglTagMs = (day) => Date.UTC(+day.slice(0, 4), +day.slice(5, 7) - 1, +day.slice(8, 10));
const hglTagVon = (ms) => new Date(ms).toISOString().slice(0, 10);
const hglMorgen = (day) => hglTagVon(hglTagMs(day) + HGL_TAG);
// „Mo 1.12.“ auf Deutsch, sonst in der Reihenfolge der Sprache („Tue, Dec 1“)
function hglDatum(h, day, wt = true) {
  const l = hglLang(h), d = new Date(hglTagMs(day));
  if (!/^de\b/i.test(l)) return hglDF(l, { ...(wt ? { weekday: "short" } : {}), day: "numeric", month: "short", timeZone: "UTC" }).format(d);
  const n = h.config && h.config.country === "AT" ? "de-AT" : l;
  return `${wt ? hglDF(n, { weekday: "short", timeZone: "UTC" }).format(d).replace(/\.$/, "") + " " : ""}${d.getUTCDate()}.${d.getUTCMonth() + 1}.`;
}
// „01–05 Uhr“, auf Englisch nach dem Zeitformat im Profil: „1 AM–5 AM“ oder „01:00–05:00“
function hglFenster(h, l, from, to) {
  const hh = (x) => String(x).padStart(2, "0");
  if (l === "de") return hglText(l, "win", { a: hh(from), b: hh(to) });
  const lang = hglLang(h), f = h && h.locale && h.locale.time_format;
  const zwoelf = f === "12" || (f !== "24" && (f === "system" ? new Date(2023, 0, 1, 22).toLocaleTimeString().includes("10") : /^h1/.test(hglDF(lang, { hour: "numeric" }).resolvedOptions().hourCycle)));
  const u = (x) => (zwoelf ? hglDF(lang, { hour: "numeric", hourCycle: "h12", timeZone: "UTC" }).format(new Date(Date.UTC(2023, 0, 1, x))) : `${hh(x)}:00`);
  return hglText(l, "win", { a: u(from), b: u(to) });
}
const hglNice = (v) => { if (!(v > 0)) return 100; const p = Math.pow(10, Math.floor(Math.log10(v))), n = v / p; return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10) * p; };

/* DOM nur dort ändern, wo sich etwas geändert hat (kein Neuaufbau: Safari/iPad springt sonst beim Scrollen) */
function hglMorph(from, to) {
  for (const a of [...from.attributes]) if (!to.hasAttribute(a.name)) from.removeAttribute(a.name);
  for (const a of [...to.attributes]) if (from.getAttribute(a.name) !== a.value) from.setAttribute(a.name, a.value);
  const fc = [...from.childNodes], tc = [...to.childNodes];
  for (let i = 0; i < tc.length; i++) {
    const f = fc[i], t = tc[i];
    if (!f) { from.appendChild(document.importNode(t, true)); continue; }
    if (f.nodeType !== t.nodeType || f.nodeName !== t.nodeName) { from.replaceChild(document.importNode(t, true), f); continue; }
    if (f.nodeType !== 1) { if (f.nodeValue !== t.nodeValue) f.nodeValue = t.nodeValue; continue; }
    hglMorph(f, t);
  }
  for (let i = fc.length - 1; i >= tc.length; i--) from.removeChild(fc[i]);
}

// Falsch geformte Angaben gleich nennen (HA zeigt die Meldung statt der Karte, im Formular den Code-Editor)
function hglPruefen(c, l) {
  const fehler = (k, v) => { throw new Error(hglText(l, k, v)); };
  if (!hglObj(c)) fehler("err.obj");
  if (!hglLeer(c.load) && typeof c.load !== "string") fehler("err.load");
  if (c.consumers && !Array.isArray(c.consumers)) fehler("err.list", { k: "consumers" });
}

// Energie-Einstellungen: Netz (Bezug/Einspeisung), Akku (Entladen/Laden), Sonne, Hauszähler, Preis, einzelne Geräte;
// alte und neue Form. Den Akku zählt HA ab 2026.12 gesamt oder je Richtung (ins Haus, ins Netz, aus der Sonne, aus dem Netz).
function hglPrefs(p) {
  const r = { netz: false, gridIn: [], gridOut: [], battOut: [], battIn: [], pv: [], home: null, devices: [], price: null, priceNum: null };
  const netz = (f) => {
    if (f.stat_energy_from) r.gridIn.push(f.stat_energy_from);
    if (!r.price && f.entity_energy_price) r.price = f.entity_energy_price;
    if (r.priceNum == null && f.number_energy_price != null) r.priceNum = f.number_energy_price;
  };
  for (const s of (p && p.energy_sources) || []) {
    if (!s) continue;
    if (s.type === "grid") {
      r.netz = true;
      if (Array.isArray(s.flow_from)) { s.flow_from.forEach(netz); for (const f of s.flow_to || []) if (f.stat_energy_to) r.gridOut.push(f.stat_energy_to); }
      else { netz(s); if (s.stat_energy_to) r.gridOut.push(s.stat_energy_to); }
    } else if (s.type === "battery") {
      r.battOut.push(...[s.stat_energy_from, s.stat_energy_to_home, s.stat_energy_to_grid].filter(Boolean));
      r.battIn.push(...[s.stat_energy_to, s.stat_energy_from_grid, s.stat_energy_from_solar].filter(Boolean));
    } else if (s.type === "solar" && s.stat_energy_from) r.pv.push(s.stat_energy_from);
    else if (s.type === "home" && s.stat_energy_to) r.home = { id: s.stat_energy_to, name: s.name || null };
  }
  for (const d of (p && p.device_consumption) || []) if (d && d.stat_consumption) r.devices.push({ id: d.stat_consumption, name: d.name, in: d.included_in_stat || null });
  return r;
}

/* Woher der Hausverbrauch kommt: `load`, sonst der Sensor, den die Karte „PV-Energiefluss“ findet, sonst die Zähler.
 * → { id, eigen, haus, zaehler, fehlt }: `haus` = notfalls der Hauszähler, `zaehler` = notfalls aus den Zählern rechnen,
 *   `fehlt` = warum es gar nicht geht */
function hglQuelle(hass, cfg, roh, P) {
  const load = String((cfg && cfg.load) || "").trim();
  if (load) return { id: load, eigen: true, haus: null, zaehler: false, fehlt: null };
  let F = null;
  try { F = typeof globalThis.FBM_FINDEN === "function" ? globalThis.FBM_FINDEN(hass, roh) : null; } catch (e) { F = null; }
  const x = F && F.home && F.home.entity, id = typeof x === "string" && hglFaktor(((hass && hass.states) || {})[x]) ? x : null;
  // Es gibt einen Akku, aber nicht im Energie-Dashboard: Aus Netz und Sonne allein käme nachts fast nichts heraus
  const ohneAkku = !!(F && F.battery) && !P.battOut.length && !P.battIn.length, haus = P.home ? P.home.id : null;
  const zaehler = (P.gridIn.length > 0 && !ohneAkku) || (hglInsel(P) && !(F && F.grid)); // es gibt ein Netz, nur nicht im Energie-Dashboard
  return { id, eigen: false, haus, zaehler, fehlt: id || haus || zaehler ? null : P.gridIn.length ? "batt" : "src" };
}
// Haus ohne Netzanschluss: Akku und Sonne reichen zum Rechnen. Ein Netz ohne Zähler für den Bezug reicht nicht.
const hglInsel = (P) => !P.netz && P.battOut.length > 0 && P.pv.length > 0;

/* Hausverbrauch je Stunde aus den Zählern (kWh je Stunde → W, nie unter 0), in der Form der Statistik: [{ start, mean }].
 * Eine Stunde ohne Wert am Netzbezug (ohne Netzanschluss: am Akku) zählt nicht. Andere Zähler dürfen schweigen: Nachts
 * schalten sich viele Wechselrichter ab, dann floss dort nichts. Bringt der Akku (oder der Netzbezug) nach einer Lücke aber
 * eine Menge nach, weiß man nicht, in welcher Stunde sie floss, und die ganze Lücke zählt nicht. Ein Akku, der gerade erst
 * verstummt ist, kann das noch tun. */
function hglHausStunden(m, P) {
  const W = new Map(), takt = new Set(), weg = new Set();
  for (const id of hglInsel(P) ? P.battOut : P.gridIn) for (const r of m[id] || []) if (r.change != null) takt.add(r.start);
  const bis = [...takt].reduce((a, b) => Math.max(a, b), -Infinity), luecke = (a, b) => { for (let t = a + HGL_H; t <= b; t += HGL_H) weg.add(t); };
  const dazu = (ids, sign, quelle, akku) => {
    for (const id of ids) {
      let vor = null;
      for (const r of m[id] || []) {
        if (r.change == null) continue;
        if (!hglEcht(r.change)) weg.add(r.start);
        else {
          if (quelle && vor != null && r.start - vor > HGL_H && r.change > 0.05) luecke(vor, r.start);
          W.set(r.start, (W.get(r.start) || 0) + sign * r.change);
        }
        vor = r.start;
      }
      if (akku && vor != null && bis - vor < 48 * HGL_H) luecke(vor, bis);
    }
  };
  dazu(P.gridIn, 1, true); dazu(P.gridOut, -1); dazu(P.battOut, 1, true, true); dazu(P.battIn, -1); dazu(P.pv, 1);
  return [...takt].filter((t) => !weg.has(t)).sort((a, b) => a - b).map((t) => ({ start: t, mean: Math.max(0, W.get(t)) * 1000 }));
}

// Der Hauszähler misst schon alles: kWh je Stunde → W. Was er nach einer Lücke nachholt, gehört zu mehreren Stunden und zählt nicht.
function hglHauszaehler(rows) {
  const out = []; let vor = null;
  for (const r of rows || []) {
    if (r.change == null) continue;
    if (hglEcht(r.change) && !(vor != null && r.start - vor > HGL_H && r.change > 0.05)) out.push({ start: r.start, mean: Math.max(0, r.change) * 1000 });
    vor = r.start;
  }
  return out;
}
/* Akku-Zähler, denen für die Rechnung Werte fehlen: seit mehr als 48 Stunden still (`ab` = null) oder erst später dazugekommen
 * (`ab` = erste Stunde). Für hglHausStunden floss dort nichts, die Nächte sind dann vielleicht zu niedrig. */
function hglAkkuLuecken(m, P) {
  const zeiten = (id) => (m[id] || []).filter((r) => r.change != null).map((r) => r.start), T = (hglInsel(P) ? P.battOut : P.gridIn).flatMap(zeiten);
  if (!T.length) return [];
  const von = T.reduce((a, b) => Math.min(a, b)), bis = T.reduce((a, b) => Math.max(a, b)), out = [];
  for (const id of P.battOut) {
    const L = zeiten(id);
    if (!L.length || bis - L[L.length - 1] >= 48 * HGL_H) out.push({ id, ab: null });
    else if (L[0] - von >= 48 * HGL_H) out.push({ id, ab: L[0] });
  }
  return out;
}

/* Geräte: `consumers`, dann die einzelnen Geräte des Energie-Dashboards (haus = Hausverbrauch selbst, zählt nicht als Gerät) */
function hglGeraete(h, c, P, haus) {
  const out = [], seenId = new Set(), seenDev = new Set(), istHaus = (id) => id === haus || !!(P.home && P.home.id === id);
  const dev = (id) => (h.entities && h.entities[id] && h.entities[id].device_id) || null;
  const expand = (x) => {
    x = String(x || "").trim(); if (!x) return [];
    if (!x.includes("*")) return [x];
    const re = new RegExp("^" + x.split("*").map((s) => s.replace(/[.+?^${}()|[\]\\]/g, "\\$&")).join(".*") + "$");
    return Object.keys(h.states).filter((id) => re.test(id) && hglFaktor(h.states[id])).sort();
  };
  for (const it of c.consumers || []) {
    const o = typeof it === "string" ? { entity: it } : it || {};
    const ids = [].concat(o.entity || o.entities || []).flatMap(expand).filter((id) => !istHaus(id) && !seenId.has(id));
    if (!ids.length) continue;
    for (const id of ids) { seenId.add(id); const d = dev(id); if (d) seenDev.add(d); }
    out.push({ key: ids.join(","), ids, name: o.name || hglName(h, ids[0]), eid: ids.length === 1 ? ids[0] : "", n: ids.length,
      partOf: o.part_of != null && String(o.part_of).trim() ? String(o.part_of).trim() : null });
  }
  // Im Energie-Dashboard kann ein Gerät in einem anderen stecken, auch über mehrere Stufen: vom nächsten bis zum obersten
  const kette = (d) => { const L = []; for (let p = d.in; p && p !== d.id && L.length < 9;) { const q = P.devices.find((x) => x.id === p); if (!q) break; L.push(q.id); p = q.in; } return L; };
  if (c.auto_consumers !== false) for (const d of P.devices) {
    if (seenId.has(d.id) || istHaus(d.id)) continue;
    const dv = dev(d.id); if (dv && seenDev.has(dv)) continue; // dasselbe Gerät steht schon in consumers
    seenId.add(d.id);
    out.push({ key: d.id, ids: [d.id], name: d.name || hglName(h, d.id), eid: h.states[d.id] ? d.id : "", n: 1, auto: true, partOf: null, kette: kette(d) });
  }
  // „davon“: part_of nennt das Elterngerät per Name, Entität oder einer Entität desselben HA-Geräts (unter `consumers` eine Ebene)
  const hoch = new Map(), finde = (cn, was, geht) => {
    const wd = dev(was), da = out.filter((x) => x !== cn && geht(x));
    return da.find((x) => hglKlein(x.name) === hglKlein(was) || x.ids.includes(was)) || (wd && da.find((x) => x.ids.some((id) => dev(id) === wd))) || null;
  };
  for (const cn of out) hoch.set(cn, cn.auto ? cn.kette.reduce((p, id) => p || finde(cn, id, () => true), null) : cn.partOf ? finde(cn, cn.partOf, (x) => x.auto || !x.partOf) : null);
  // eltern: vom nächsten bis zum obersten Gerät; stecken zwei ineinander, steht jedes für sich
  for (const cn of out) { const L = []; let p = hoch.get(cn); for (; p && p !== cn && !L.includes(p.key); p = hoch.get(p)) L.push(p.key); cn.eltern = p === cn ? [] : L; }
  return out;
}

// Einheit des Preises → Faktor auf ganze Währungseinheiten je kWh (ct/kWh → 0,01; …/MWh → 0,001); null = kein Strompreis
const HGL_CENT = /^((€|eur|euro|us)?-?(ct|cts|cents?|¢)(€|eur)?|c|c€|€c|p|pence|penny|rp|rappen|centimes?|c[eé]ntimos?|øre|öre|ore|gr|grosz[ey]?|hal|hal[eé][rř][uů]?|snt|fill[eé]r|bani?|st|stotinki|sen|kuruş|krş|kop|коп)$/;
const HGL_GANZ = /^((us|au?|ca?|nz|hk|nt|s|r)?\$|[€£¥₺₴₽₹₩₪฿₫₱]|euros?|dollars?|pounds?|franken|francs?|s?fr|kr|krone[nr]?|kronor|zł|zl|kč|kc|ft|forint|lei|leu|лв|r|rm|(?!kwh|mwh)[a-z]{3})$/;
function hglPreisFaktor(einheit) {
  const [geld, je = ""] = hglKlein(einheit).replace(/[\s.]/g, "").replace(/(pro|per|je)(?=[km]?wh$)/, "/").split("/");
  const f = { "": 1, kwh: 1, mwh: 0.001, wh: 1000 }[je];
  return f == null ? null : HGL_CENT.test(geld) ? 0.01 * f : !geld || HGL_GANZ.test(geld) ? f : null;
}
// Preis je kWh: eigene Zahl oder Entität, sonst Energie-Einstellungen; null = kein Preis (auch bei einer Einheit, die keiner ist)
function hglPreis(h, c, P) {
  const fest = hglZahl(c.price); if (fest != null) return fest;
  const s = h.states[c.price || P.price], v = hglNum(s), f = hglPreisFaktor(hglEinheit(s));
  return v == null || f == null ? hglZahl(P.priceNum) : v * f;
}
function hglGeld(h, v) {
  const cur = (h.config && h.config.currency) || "EUR";
  try { return v.toLocaleString(hglLang(h), { style: "currency", currency: cur, minimumFractionDigits: 0, maximumFractionDigits: 0 }); } catch (e) { return `${hglFmt(h, v)} ${cur}`; }
}

const HGL_CSS = `
:host { display: block; }
ha-card { display: block; padding: 12px 14px; container-type: inline-size;
  --hgl-batt: var(--energy-battery-out-color, #4db6ac); --hgl-grid: var(--energy-grid-consumption-color, #488fc2);
  --hgl-bar: var(--primary-color, #03a9f4); --hgl-line: var(--divider-color, rgba(127,127,127,.25));
  --hgl-up: color-mix(in srgb, var(--warning-color, #E8A21A) 50%, var(--primary-text-color)); --hgl-down: color-mix(in srgb, var(--success-color, #14A38B) 60%, var(--primary-text-color)); }
.msg { padding: 24px 0; text-align: center; color: var(--secondary-text-color); }
.msg small { display: block; max-width: 520px; margin: 6px auto 0; font-size: 12.5px; line-height: 1.45; }
.hd { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 8px; }
.tt { font-size: 16px; font-weight: 500; color: var(--primary-text-color); flex: 1 1 80px; min-width: 0; overflow-wrap: anywhere; }
.seg { display: inline-flex; border: 1px solid var(--hgl-line); border-radius: 999px; overflow: hidden; flex: none; }
.seg button { font: inherit; font-size: 12px; padding: 3px 10px; border: 0; background: none; color: var(--secondary-text-color); cursor: pointer; }
.seg button.on { background: color-mix(in srgb, var(--hgl-bar) 18%, transparent); color: var(--primary-text-color); font-weight: 500; }
.top { display: flex; justify-content: space-between; align-items: flex-end; gap: 10px; margin-bottom: 10px; }
.big { min-width: 0; }
.big b { display: block; font-size: 30px; line-height: 1.1; font-weight: 400; color: var(--primary-text-color); font-variant-numeric: tabular-nums; }
.big span { font-size: 12.5px; color: var(--secondary-text-color); }
.big span.sp { color: var(--hgl-up); }
.big button { font: inherit; font-size: 12px; margin-left: 6px; padding: 0 8px; border-radius: 999px; border: 1px solid var(--hgl-line); background: none; color: var(--secondary-text-color); cursor: pointer; }
.now { font-size: 12.5px; color: var(--secondary-text-color); text-align: right; white-space: nowrap; cursor: pointer; }
.now b { font-weight: 500; color: var(--primary-text-color); font-variant-numeric: tabular-nums; }
.kvs { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 1px; background: var(--hgl-line); border: 1px solid var(--hgl-line); border-radius: 10px; overflow: hidden; margin-bottom: 12px; }
.kv { background: var(--card-background-color); padding: 6px 10px; min-width: 0; }
.kv span { display: block; font-size: 11.5px; color: var(--secondary-text-color); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.kv b { font-size: 14px; font-weight: 500; color: var(--primary-text-color); white-space: nowrap; font-variant-numeric: tabular-nums; }
.kv b.up { color: var(--hgl-up); } .kv b.down { color: var(--hgl-down); }
.kv small { display: block; font-size: 11.5px; color: var(--secondary-text-color); white-space: nowrap; }
.ch { position: relative; height: 120px; margin: 0 0 2px 34px; }
.ch svg { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; }
.ch .yl { position: absolute; left: -34px; width: 30px; text-align: right; font-size: 10.5px; color: var(--secondary-text-color); transform: translateY(-50%); font-variant-numeric: tabular-nums; }
.ch .gl { stroke: var(--hgl-line); stroke-width: 1; }
.ch .avg { stroke: var(--primary-text-color); stroke-width: 1; stroke-dasharray: 4 3; opacity: .55; }
.ch .b { fill: var(--hgl-batt); } .ch .g { fill: var(--hgl-grid); } .ch .o { fill: var(--hgl-bar); }
.ch g.sp rect.b, .ch g.sp rect.g, .ch g.sp rect.o { opacity: .35; }
.ch g.dim rect.b, .ch g.dim rect.g, .ch g.dim rect.o { opacity: .45; }
.ch g.dim.sp rect.b, .ch g.dim.sp rect.g, .ch g.dim.sp rect.o { opacity: .2; }
.ch g.sel rect.hit { fill: var(--primary-text-color); opacity: .08; }
.ch rect.hit { fill: transparent; cursor: pointer; }
.ch g:focus { outline: none; } .ch g:focus-visible rect.hit { fill: var(--primary-text-color); opacity: .2; }
.seg button:focus-visible { outline: 2px solid var(--hgl-bar); outline-offset: -2px; border-radius: 999px; }
.now:focus-visible, .row .n:focus-visible { outline: 2px solid var(--hgl-bar); outline-offset: 2px; border-radius: 4px; }
.xl { display: flex; justify-content: space-between; margin: 0 0 6px 34px; font-size: 10.5px; color: var(--secondary-text-color); }
.leg { display: flex; flex-wrap: wrap; gap: 4px 12px; font-size: 12px; color: var(--secondary-text-color); margin-bottom: 12px; }
.leg i { display: inline-block; width: 9px; height: 9px; border-radius: 2px; margin-right: 4px; vertical-align: -1px; }
.leg i.b { background: var(--hgl-batt); } .leg i.g { background: var(--hgl-grid); } .leg i.s { background: var(--hgl-bar); opacity: .35; }
.leg i.a { width: 12px; height: 0; border-top: 1px dashed var(--primary-text-color); opacity: .6; border-radius: 0; vertical-align: 3px; }
.leg b { font-weight: 500; color: var(--primary-text-color); }
.sec { font-size: 13px; font-weight: 500; color: var(--primary-text-color); margin: 0 0 6px; display: flex; justify-content: space-between; gap: 8px; }
.sec small { font-weight: 400; color: var(--secondary-text-color); font-size: 12px; }
.rows { display: grid; gap: 4px; }
.row { display: grid; grid-template-columns: minmax(0, 1.25fr) minmax(40px, 1fr) 58px 36px; align-items: center; gap: 8px; font-size: 12.5px; }
.row .n { color: var(--primary-text-color); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.row .n small { color: var(--secondary-text-color); }
.row .bar { height: 8px; border-radius: 4px; background: color-mix(in srgb, var(--hgl-line) 60%, transparent); overflow: hidden; }
.row .bar i { display: block; height: 100%; border-radius: 4px; background: var(--hgl-bar); }
.row b { font-weight: 500; text-align: right; font-variant-numeric: tabular-nums; color: var(--primary-text-color); white-space: nowrap; }
.row em { font-style: normal; text-align: right; color: var(--secondary-text-color); font-variant-numeric: tabular-nums; white-space: nowrap; }
.row.rest .bar i { background: repeating-linear-gradient(135deg, var(--secondary-text-color) 0 3px, transparent 3px 6px); opacity: .55; }
.row.rest .n { font-weight: 500; }
.row.sub .n { padding-left: 14px; color: var(--secondary-text-color); }
.row.sub .bar i { opacity: .5; }
.row.sub b { font-weight: 400; color: var(--secondary-text-color); }
.row[data-eid]:not([data-eid=""]) .n { cursor: pointer; }
.sum { font-size: 12px; color: var(--secondary-text-color); margin-top: 6px; }
.ft { font-size: 11.5px; color: var(--secondary-text-color); margin-top: 10px; overflow-wrap: anywhere; }
@container (max-width: 520px) {
  .kvs { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@container (max-width: 440px) {
  .row { grid-template-columns: minmax(0, 1.4fr) minmax(30px, .8fr) 54px 32px; gap: 6px; }
}
@container (max-width: 240px) {
  .kvs { grid-template-columns: minmax(0, 1fr); }
  .top { flex-wrap: wrap; }
  .row { grid-template-columns: minmax(0, 1fr) auto 32px; } .row .bar { display: none; }
}
`;

class HausGrundlastCard extends HTMLElement {
  // Kartenauswahl: nichts eintragen – die Karte sucht ihre Daten selbst
  static getStubConfig() { return {}; }
  static async getConfigElement() {
    if (!customElements.get("ha-form")) await Promise.race([customElements.whenDefined("ha-form"), new Promise((r, f) => setTimeout(() => f(new Error("ha-form")), 10000))]);
    return document.createElement("haus-grundlast-card-editor");
  }
  // Kann der Reiter im Dashboard etwas zeigen? prefs = Ergebnis von energy/get_prefs oder null
  static async hatDaten(hass, prefs, config) {
    try { return !hglQuelle(hass, config, prefs, hglPrefs(prefs)).fehlt; } catch (e) { return false; }
  }
  constructor() { super(); this.attachShadow({ mode: "open" }); this._sig = ""; this._range = 30; this._sel = null; this._tab = null; this._data = null; }
  getCardSize() { return 8; }
  getGridOptions() { return { columns: 12, min_columns: 6, rows: "auto" }; }
  setConfig(config) {
    const c = config || {}, vor = this._config;
    hglPruefen(c, hglSprache(this._hass, c));
    this._config = { ...c };
    if (!vor || vor.days !== c.days) this._range = [30, 90].includes(Number(c.days)) ? Number(c.days) : 30;
    if (!this._data) this._err = null;
    this._retry = 0; this._sig = "";
    if (this._hass) this._load(); // was der Vorrat schon hat, steht sofort da; sonst bleiben die alten Werte, bis die neuen da sind
    this._draw();
  }
  set hass(h) {
    this._hass = h;
    const now = Date.now(), D = this._data, ruhe = (t) => !t || now - t > 120e3; // nach einem Fehlschlag zwei Minuten warten
    // Die Karte „PV-Energiefluss“ kann erst nach dieser geladen sein: Dann noch einmal nach dem Hausverbrauch fragen
    const finder = this._ohneFinder && typeof globalThis.FBM_FINDEN === "function";
    const due = finder || (this._weg && ruhe(this._weg)) || (!D ? ruhe(this._retry) : now - D.t > 30 * 60e3 || (D.days < this._range && ruhe(this._retry)));
    if (!this._busy && this._config && due) this._load();
    if (this._t && now - this._t < 1500) { clearTimeout(this._pend); this._pend = setTimeout(() => this._draw(), 1500 - (now - this._t)); return; }
    this._draw();
  }
  connectedCallback() { this._draw(); } // beim Umhängen ging sonst die anstehende Anzeige verloren
  disconnectedCallback() { clearTimeout(this._pend); }
  _T(k, v) { return hglText(this._l || "en", k, v); }

  /* ---------- Daten laden ---------- */
  async _load() {
    const h = this._hass, c = this._config; if (!h || !h.callWS || this._busy) return;
    this._busy = true;
    let quelle = "", neu = null;
    try {
      // null = im Energie-Dashboard ist nichts eingerichtet (oder es fehlt ganz, wenn HA fertig gestartet ist); jeder andere
      // Fehler geht vorbei (_weg = seit wann)
      const nichts = (e) => !!e && (e.code === "not_found" || (e.code === "unknown_command" && (h.config || {}).state === "RUNNING"));
      const E = hglFrage(h, "prefs", async () => { try { return await h.callWS({ type: "energy/get_prefs" }); } catch (e) { if (nichts(e)) return null; throw e; } }, 3e3);
      neu = E.neu;
      try { this._roh = E.da ? E.v : await E.p; this._prefs = hglPrefs(this._roh); this._weg = 0; } catch (e) { this._weg = Date.now(); if (!this._prefs) this._prefs = hglPrefs(null); }
      const P = this._prefs, q = hglQuelle(h, c, this._roh, P);
      this._ohneFinder = !q.eigen && typeof globalThis.FBM_FINDEN !== "function";
      this._fehlt = q.fehlt && this._weg ? "prefs" : q.fehlt; quelle = JSON.stringify(q);
      if (q.fehlt) { this._data = null; this._err = null; this._retry = Date.now(); return; }
      const split = c.split !== false && P.battOut.length > 0; // ohne Akku kommt nachts alles aus dem Netz
      const cons = c.show_consumers === false ? [] : hglGeraete(h, c, P, q.id);
      const cDays = Math.max(1, Math.min(60, Number(c.consumer_days) || HGL_STD.consumer_days));
      const days = Math.max(this._range, (this._data && this._data.days) || 0);
      const now = Date.now();
      const main = [...new Set([q.id, q.haus, ...(split || q.zaehler ? [...P.gridIn, ...P.gridOut, ...P.battOut, ...P.battIn] : []), ...(q.zaehler ? P.pv : [])].filter(Boolean))];
      const cIds = [...new Set(cons.flatMap((x) => x.ids))];
      const req = (ids, d) => (!ids.length ? { t: now, da: true, v: {} } : hglFrage(h, [d, ...ids].join(), () => h.callWS({ type: "recorder/statistics_during_period", start_time: new Date(now - (d + 1) * HGL_TAG).toISOString(), end_time: new Date(now).toISOString(), period: "hour", statistic_ids: ids, types: ["mean", "change"], units: { power: "W", energy: "kWh" } })));
      const A = [req(main, days), req(cIds, cDays)], [m, cs] = (A.every((x) => x.da) ? A.map((x) => x.v) : await Promise.all(A.map((x) => x.p))).map((x) => x || {});
      if (c === this._config) {
        // Manche Sensoren melden den Verbrauch mit Minus: Sind die meisten Stunden negativ, dreht sich das Vorzeichen (vz)
        const rows = m[q.id] || [], vz = rows.filter((r) => r.mean < 0).length > rows.filter((r) => r.mean > 0).length ? -1 : 1;
        // woraus die Nächte entstehen; das Erste mit einer ganzen Nacht gilt
        const reihen = [q.id && { art: "sensor", rows: vz < 0 ? rows.map((r) => ({ ...r, mean: r.mean == null ? null : 0 - r.mean })) : rows }, q.haus && { art: "haus", rows: hglHauszaehler(m[q.haus]) }, q.zaehler && { art: "zaehler", rows: hglHausStunden(m, P) }].filter(Boolean);
        this._data = { t: Math.min(...A.map((x) => x.t)), days, m, cs, cons, cDays, split, q, quelle, vz, reihen, luecken: q.zaehler ? hglAkkuLuecken(m, P) : [] };
      }
      this._err = null; this._retry = 0;
    } catch (e) {
      this._err = (e && (e.message || e.code)) || String(e);
      if (this._data && this._data.quelle === quelle) this._data.t = Date.now() - 25 * 60e3; else this._data = null; // in 5 min neu versuchen
      this._retry = Date.now();
    } finally {
      this._busy = false; this._sig = "";
      if (c !== this._config) { this._retry = 0; this._err = null; this._load(); } // Einstellungen beim Laden geändert
      else {
        this._draw();
        if (neu) neu.then((v) => { if (JSON.stringify(v) !== JSON.stringify(this._roh)) this._load(); }, () => {}); // Energie-Dashboard inzwischen geändert
      }
    }
  }

  /* ---------- Rechnen ---------- */
  _fenster() {
    const c = this._config, st = (k) => { const v = hglZahl(c[k]); return v == null ? HGL_STD[k] : ((Math.round(v) % 24) + 24) % 24; }, from = st("from_hour"), to = st("to_hour");
    return { from, to, hrs: (to - from + 24) % 24 || 24 };
  }
  _model() {
    const h = this._hass, c = this._config, D = this._data; if (!D) return null;
    const P = this._prefs, parts = hglOrtszeit(hglZone(h)), { from, to, hrs } = this._fenster();
    const spikeW = Number(c.spike_w) > 0 ? Number(c.spike_w) : HGL_STD.spike_w;
    // Stunde → Nacht (Datum des Morgens) oder null
    const nightOf = (ms) => {
      const p = parts(ms);
      if (from < to) return p.hour >= from && p.hour < to ? p.day : null;
      if (p.hour >= from) return hglMorgen(p.day);
      return p.hour < to ? p.day : null;
    };
    const today = parts(Date.now()).day;
    // kWh je Nacht an Netz und Akku
    const E = new Map();
    if (D.split) {
      const addE = (ids, f) => { for (const id of ids) for (const r of D.m[id] || []) { const k = nightOf(r.start); if (!k || !hglEcht(r.change)) continue; let n = E.get(k); if (!n) E.set(k, (n = { gi: 0, go: 0, bo: 0, bi: 0 })); n[f] += r.change; } };
      addE(P.gridIn, "gi"); addE(P.gridOut, "go"); addE(P.battOut, "bo"); addE(P.battIn, "bi");
    }
    // Zeitraum: die letzten `range` Nächte bis heute
    const first = hglTagVon(hglTagMs(today) - (this._range - 1) * HGL_TAG);
    const naechte = (rows) => {
      const N = new Map(), nights = [];
      for (const r of rows) { const k = nightOf(r.start); if (!k || r.mean == null || k < first || k > today) continue; let n = N.get(k); if (!n) N.set(k, (n = { day: k, vals: [] })); n.vals.push(r.mean); }
      for (const n of [...N.values()].sort((a, b) => (a.day < b.day ? -1 : 1))) {
        if (n.vals.length < hrs) continue; // laufende Nacht oder Lücke
        n.w = hglAvg(n.vals); n.med = hglMed(n.vals); n.max = Math.max(...n.vals);
        n.spike = n.max - n.med > spikeW;
        n.kwh = (n.w * hrs) / 1000;
        const e = E.get(n.day);
        if (e) {
          const fb = Math.max(0, e.bo - e.bi), fg = Math.max(0, e.gi - e.go - Math.max(0, e.bi - e.bo));
          n.share = fb + fg > 0 ? fb / (fb + fg) : null;
        } else n.share = null;
        n.battKwh = n.share == null ? null : n.kwh * n.share;
        n.gridKwh = n.share == null ? null : n.kwh - n.battKwh;
        nights.push(n);
      }
      return nights;
    };
    let nights = [], art = "";
    for (const x of D.reihen) { nights = naechte(x.rows); art = x.art; if (nights.length) break; }
    const valid = nights.filter((n) => !n.spike);
    const avg = hglAvg(valid.map((n) => n.w));
    const last = nights[nights.length - 1] || null;
    // Trend: lineare Regression über die gültigen Nächte, in W je 30 Tage
    let trend = null;
    if (valid.length >= HGL_TREND) {
      const x0 = hglTagMs(valid[0].day), xs = valid.map((n) => (hglTagMs(n.day) - x0) / HGL_TAG), ys = valid.map((n) => n.w);
      const mx = hglAvg(xs), my = hglAvg(ys); let sxy = 0, sxx = 0;
      xs.forEach((x, i) => { sxy += (x - mx) * (ys[i] - my); sxx += (x - mx) * (x - mx); });
      trend = sxx > 0 ? (sxy / sxx) * 30 : null;
    }
    const withSplit = valid.filter((n) => n.share != null);
    const battKwh = withSplit.length ? hglAvg(withSplit.map((n) => n.battKwh)) : null;
    const gridKwh = withSplit.length ? hglAvg(withSplit.map((n) => n.gridKwh)) : null;
    // Geräte je Nacht (nur die letzten consumer_days Nächte)
    const cFirst = hglTagVon(hglTagMs(today) - (D.cDays - 1) * HGL_TAG);
    const cNights = nights.filter((n) => n.day >= cFirst);
    const cValid = cNights.filter((n) => !n.spike);
    const perId = {}; // id → Map(day → [W …])
    for (const [id, rows] of Object.entries(D.cs || {})) {
      const mm = new Map();
      for (const r of rows || []) {
        const k = nightOf(r.start); if (!k || k < cFirst) continue;
        const v = r.mean != null ? r.mean : hglEcht(r.change) ? r.change * 1000 : null; // kWh je Stunde → W
        if (v == null) continue;
        let a = mm.get(k); if (!a) mm.set(k, (a = [])); a.push(v);
      }
      perId[id] = mm;
    }
    const consVal = (cn, day) => { // W in dieser Nacht (Summe der Entitäten), null ohne Daten
      let s = 0, any = false;
      for (const id of cn.ids) { const a = perId[id] && perId[id].get(day); if (a && a.length >= hrs / 2) { s += hglAvg(a); any = true; } }
      return any ? s : null;
    };
    const cons = (D.cons || []).map((cn) => {
      const vals = cValid.map((n) => consVal(cn, n.day)).filter((v) => v != null);
      return { ...cn, avg: hglAvg(vals), nights: vals.length, byDay: (day) => consVal(cn, day) };
    });
    return { from, to, hrs, today, nights, valid, avg, last, trend, battKwh, gridKwh, price: hglPreis(h, c, P), cons, cNights, cValid, cDays: D.cDays, split: D.split, art, zaehler: art !== "sensor" };
  }

  /* ---------- Darstellung ---------- */
  _html() {
    const h = this._hass, c = this._config, l = (this._l = hglSprache(h, c)), T = (k, v) => hglText(l, k, v);
    const pz = l === "en" || l === "qps" ? "%" : " %";
    const mittel = (n) => (n === 1 ? T("avg_1") : T("avg_n", { n })), dt = (day, wt) => hglDatum(h, day, wt);
    const title = c.title != null ? c.title : T("title");
    const seg = `<div class="seg" role="group" aria-label="${hglEsc(T("aria.range"))}">${[30, 90].map((d) => `<button data-range="${d}" class="${this._range === d ? "on" : ""}" aria-pressed="${this._range === d}">${T("nights", { n: d })}</button>`).join("")}</div>`;
    const head = `<div class="hd"><div class="tt">${hglEsc(title)}</div>${seg}</div>`;
    const msg = (a, b) => `${head}<div class="msg">${hglEsc(a)}${b ? `<small>${hglEsc(b)}</small>` : ""}</div>`;
    if (this._fehlt) return msg(T(`no.${this._fehlt}`), T(`no.${this._fehlt}_h`));
    if (!this._data) return msg(this._err ? T("err.stat", { e: this._err }) : T("load"));
    const M = this._model(), D = this._data, F = this._fenster(), win = hglFenster(h, l, F.from, F.to), haus = D.q.id;
    if (!M.nights.length) {
      // ohne state_class legt Home Assistant nie eine Statistik an
      if (haus && !M.zaehler && !(D.m[haus] || []).some((r) => r.mean != null) && (D.q.eigen || !((h.states[haus] || {}).attributes || {}).state_class)) return msg(T("no.stat", { n: hglName(h, haus) }), T(D.q.eigen ? "no.stat_h" : "no.src_h"));
      return msg(M.zaehler ? T("no.night_z") : T("no.night", { n: hglName(h, haus) }), T("no.night_h", { w: win, n: HGL_TREND }));
    }
    const sel = (this._sel && M.nights.find((n) => n.day === this._sel)) || null;
    const N = sel || M.last;

    // Kopf: ausgewählte oder letzte Nacht, jetzt (nur mit Sensor)
    const alt = hglTagMs(M.today) - hglTagMs(N.day) > HGL_TAG;
    const label = sel ? `${dt(N.day)} · ${win}` : `${T(alt ? "last_old" : "last")} · ${dt(N.day)} · ${win}`;
    const nowW = M.zaehler ? null : hglNum(h.states[haus]), taste = `role="button" tabindex="0"`;
    const top = `<div class="top"><div class="big"><b>${hglW(h, N.w)}</b><span>${label}</span>${N.spike ? ` <span class="sp">· ${T("spike")}</span>` : ""}${sel ? `<button data-sel="">${T("back")}</button>` : ""}</div>`
      + (M.zaehler ? "" : `<div class="now" ${taste} data-eid="${hglEsc(haus)}">${T("now")} <b>${hglW(h, nowW == null ? null : 0 + D.vz * nowW * (hglFaktor(h.states[haus]) || 1))}</b></div>`) + `</div>`;

    // Kennzahlen
    let tr = "–", trc = "";
    if (M.trend != null) {
      const t = Math.round(M.trend);
      if (Math.abs(t) < 10) tr = T("flat");
      else { tr = T("trend_v", { v: `${t > 0 ? "+" : "−"}${hglFmt(h, Math.abs(t))}` }); trc = t > 0 ? "up" : "down"; }
    }
    const day = M.avg == null ? null : (M.avg * 24) / 1000, year = M.avg == null ? null : M.avg * 8.76;
    const money = M.price != null && year != null ? `≈ ${hglGeld(h, year * M.price)}` : "";
    const kvs = `<div class="kvs">`
      + `<div class="kv"><span>${mittel(M.valid.length)}</span><b>${hglW(h, M.avg)}</b></div>`
      + `<div class="kv"><span>${T("trend")}</span><b class="${trc}">${tr}</b>${M.valid.length < HGL_TREND ? `<small>${T("trend_ab", { n: HGL_TREND })}</small>` : ""}</div>`
      + `<div class="kv"><span>${T("day")}</span><b>${hglKwh(h, day)}</b></div>`
      + `<div class="kv"><span>${T("year")}</span><b>${hglKwh(h, year)}</b>${money ? `<small>${hglEsc(money)}</small>` : ""}</div></div>`;

    // Verlauf: Maßstab nach den normalen Nächten; Sonderlast-Balken werden oben abgeschnitten
    const vmax = Math.max(...(M.valid.length ? M.valid : M.nights).map((n) => n.w), M.avg || 0) * 1.05;
    const step = hglNice(vmax / 3), ymax = Math.max(step, Math.ceil(vmax / step) * step);
    const ticks = []; for (let v = step; v <= ymax + 1e-9; v += step) ticks.push(v);
    const firstMs = hglTagMs(M.nights[0].day), lastMs = hglTagMs(M.nights[M.nights.length - 1].day);
    const span = Math.max(this._range, Math.round((lastMs - firstMs) / HGL_TAG) + 1);
    const x0 = lastMs - (span - 1) * HGL_TAG;
    const Y = (v) => 100 - (v / ymax) * 100, hoehe = (v) => Math.max(0, Math.min(100, (v / ymax) * 100)); // auch eine Nacht unter 0 gibt einen gültigen Balken
    let bars = ""; const halt = M.nights.some((n) => n.day === this._tab) ? this._tab : N.day;
    for (const n of M.nights) {
      const i = Math.round((hglTagMs(n.day) - x0) / HGL_TAG), x = i + 0.12, w = 0.76;
      const tip = `${dt(n.day)}: ${hglW(h, n.w)} · ${hglKwh(h, n.kwh)}${n.share != null ? ` (${T("tip_split", { a: hglKwh(h, n.battKwh), g: hglKwh(h, n.gridKwh) })})` : ""}${n.spike ? ` · ${T("spike")}` : ""}`;
      const cls = [n.spike ? "sp" : "", sel && sel.day !== n.day ? "dim" : "", sel && sel.day === n.day ? "sel" : ""].filter(Boolean).join(" ");
      let r = `<rect class="hit" x="${i}" y="0" width="1" height="100"></rect>`;
      if (n.share != null && !n.spike) {
        const hb = hoehe(n.w * n.share), hg = hoehe(n.w * (1 - n.share));
        r += `<rect class="b" x="${x.toFixed(2)}" y="${(100 - hb).toFixed(2)}" width="${w}" height="${hb.toFixed(2)}"></rect>`;
        r += `<rect class="g" x="${x.toFixed(2)}" y="${(100 - hb - hg).toFixed(2)}" width="${w}" height="${hg.toFixed(2)}"></rect>`;
      } else {
        const yv = 100 - hoehe(n.w);
        r += `<rect class="o" x="${x.toFixed(2)}" y="${yv.toFixed(2)}" width="${w}" height="${(100 - yv).toFixed(2)}"></rect>`;
      }
      // mit der Tab-Taste nur eine Nacht (_tab: zuletzt mit Pfeil oder Klick erreicht, sonst die letzte), weiter mit den Pfeiltasten
      bars += `<g data-night="${n.day}" class="${cls}" role="button" tabindex="${n.day === halt ? 0 : -1}" aria-pressed="${!!sel && sel.day === n.day}"><title>${hglEsc(tip)}</title>${r}</g>`;
    }
    const grid = [0, ...ticks].map((v) => `<line class="gl" x1="0" x2="${span}" y1="${Y(v).toFixed(2)}" y2="${Y(v).toFixed(2)}" vector-effect="non-scaling-stroke"></line>`).join("");
    const avgLine = M.avg == null ? "" : `<line class="avg" x1="0" x2="${span}" y1="${(100 - hoehe(M.avg)).toFixed(2)}" y2="${(100 - hoehe(M.avg)).toFixed(2)}" vector-effect="non-scaling-stroke"></line>`;
    const yl = [0, ...ticks].map((v) => `<div class="yl" style="top:${Y(v).toFixed(1)}%">${hglFmt(h, v)}</div>`).join("");
    const chart = `<div class="ch">${yl}<svg viewBox="0 0 ${span} 100" preserveAspectRatio="none" role="group" aria-label="${hglEsc(T("aria.chart"))}">${grid}${bars}${avgLine}</svg></div>`;
    const xd = (ms) => dt(hglTagVon(ms), false);
    const xl = `<div class="xl"><span>${xd(x0)}</span><span>${xd(x0 + Math.floor(span / 2) * HGL_TAG)}</span><span>${xd(lastMs)}</span></div>`;
    const leg = `<div class="leg">`
      + (M.split && M.battKwh != null ? `<span><i class="b"></i>${T("leg.batt")} <b>${hglKwh(h, M.battKwh)}</b></span><span><i class="g"></i>${T("leg.grid")} <b>${hglKwh(h, M.gridKwh)}</b> <small>${T("leg.per")}</small></span>` : "")
      + `<span><i class="a"></i>${T("leg.avg")}</span>`
      + (M.nights.some((n) => n.spike) ? `<span><i class="s"></i>${T("leg.spike")}</span>` : "")
      + `</div>`;

    // Geräte
    let consHtml = "";
    if (M.cons.length) {
      const inWin = sel && M.cNights.some((n) => n.day === sel.day);
      const base = inWin ? sel.w : hglAvg(M.cValid.map((n) => n.w));
      const all = M.cons.map((cn) => ({ ...cn, v: inWin ? cn.byDay(sel.day) : cn.avg })).filter((cn) => cn.v != null);
      // „davon“-Zeilen: unter dem obersten Gerät, das hier einen Wert hat; hat keines einen, zählen sie als eigenes Gerät
      const hasVal = new Set(all.map((cn) => cn.key));
      for (const cn of all) cn.parent = cn.eltern.filter((k) => hasVal.has(k)).pop() || null;
      const isKid = (cn) => !!cn.parent;
      const kids = all.filter(isKid).sort((a, b) => b.v - a.v);
      const list = all.filter((cn) => !isKid(cn));
      list.sort((a, b) => b.v - a.v);
      const mw = hglZahl(c.min_w), minW = mw != null && mw >= 0 ? mw : HGL_STD.min_w;
      const show = list.filter((cn) => cn.v >= minW).slice(0, Number(c.max_rows) > 0 ? Number(c.max_rows) : HGL_STD.max_rows);
      const small = list.length - show.length, smallSum = list.filter((cn) => !show.includes(cn)).reduce((s, cn) => s + cn.v, 0);
      const measured = list.reduce((s, cn) => s + cn.v, 0);
      const rest = base == null ? null : Math.max(0, base - measured);
      const pct = (v) => (base > 0 ? `${hglFmt(h, Math.min(100, (v / base) * 100))}${pz}` : "");
      const bw = (v) => (base > 0 ? Math.max(0, Math.min(100, (v / base) * 100)).toFixed(1) : 0);
      const row = (cls, name, v, eid, sub) => `<div class="row ${cls}" data-eid="${hglEsc(eid || "")}"><span class="n"${eid ? ` ${taste}` : ""}>${hglEsc(name)}${sub ? ` <small>${hglEsc(sub)}</small>` : ""}</span><span class="bar"><i style="width:${bw(v)}%"></i></span><b>${hglW(h, v)}</b><em>${pct(v)}</em></div>`;
      const sub = (cn) => [cn.n > 1 ? `${cn.n}×` : "", !inWin && cn.nights < M.cValid.length ? T("dev.n", { n: cn.nights }) : ""].filter(Boolean).join(" · ");
      const rows = show.map((cn) => row("", cn.name, cn.v, cn.eid, sub(cn))
        + kids.filter((k) => k.parent === cn.key).map((k) => row("sub", T("dev.sub", { n: k.name }), k.v, k.eid, sub(k))).join("")).join("")
        + (small > 0 && smallSum >= 0.05 ? row("", T("dev.more", { n: small }), smallSum, "", "") : "")
        + (rest != null ? row("rest", T("dev.rest"), rest, "", "") : "");
      const what = inWin ? dt(sel.day) : mittel(M.cValid.length);
      const note = sel && !inWin ? `<div class="sum">${T("dev.old", { n: M.cDays })}</div>` : "";
      consHtml = `<div class="sec">${T("dev.title")} <small>${what}</small></div><div class="rows">${rows}</div>`
        + `<div class="sum">${T("dev.sum", { a: hglW(h, measured), b: hglW(h, base) })}${base > 0 ? ` (${hglFmt(h, (measured / base) * 100)}${pz})` : ""}${small > 0 && smallSum < 0.05 ? ` · ${T("dev.small", { n: small, w: `${hglFmt(h, minW, 1)} W` })}` : ""}</div>${note}`;
    } else if (c.show_consumers !== false && c.auto_consumers !== false) consHtml = `<div class="sec">${T("dev.title")}</div><div class="sum">${T(this._weg && !this._roh ? "no.prefs" : "dev.none")}</div>`;
    const err = this._err ? ` · ${T("ft_err")}` : "";
    const zeit = hglOrtszeit(hglZone(h)), luecken = M.art === "zaehler" ? D.luecken.map((x) => `<div class="ft">${hglEsc(T(x.ab ? "akku.neu" : "akku.weg", { n: hglName(h, x.id), d: x.ab && dt(zeit(x.ab).day, false) }))}</div>`).join("") : "";
    const ft = `<div class="ft">${M.art === "zaehler" ? T(hglInsel(this._prefs) ? "ft_i" : "ft_z", { w: win }) : T("ft", { w: win, n: hglEsc(M.art === "haus" ? this._prefs.home.name || hglName(h, D.q.haus) : hglName(h, haus)) })}${err}</div>`;
    return head + top + kvs + chart + xl + leg + consHtml + luecken + ft;
  }

  _draw() {
    if (!this._config || !this.shadowRoot || !this._hass) return;
    this._t = Date.now();
    let html;
    try { html = this._html(); } catch (e) { console.warn("[haus-grundlast-card]", e); html = `<div class="msg">${this._T("err.draw")}</div>`; }
    if (html === this._sig) return;
    this._sig = html;
    if (!this._card) {
      this.shadowRoot.innerHTML = `<style>${HGL_CSS}</style><ha-card></ha-card>`;
      this._card = this.shadowRoot.querySelector("ha-card");
      this._card.addEventListener("click", (ev) => this._click(ev));
      this._card.addEventListener("keydown", (ev) => this._taste(ev));
    }
    const tpl = document.createElement("template");
    tpl.innerHTML = `<ha-card>${html}</ha-card>`;
    hglMorph(this._card, tpl.content.firstElementChild);
  }

  _click(ev) {
    const t = ev.target;
    const r = t.closest("[data-range]");
    if (r) { const d = Number(r.dataset.range); if (d !== this._range) { this._range = d; this._sel = this._tab = null; this._sig = ""; if (this._data && this._data.days < d) this._load(); this._draw(); } return; }
    const s = t.closest("[data-sel]");
    if (s) {
      const g = !ev.detail && this._card.querySelector(`[data-night="${this._sel}"]`); // mit der Tastatur: zurück auf den Balken
      this._sel = s.dataset.sel || null; this._sig = ""; this._draw(); if (g) g.focus(); return;
    }
    const n = t.closest("[data-night]");
    if (n) { const d = n.getAttribute("data-night"); this._sel = this._sel === d ? null : d; this._tab = d; this._sig = ""; this._draw(); return; }
    const e = t.closest("[data-eid]");
    if (e && e.dataset.eid) this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId: e.dataset.eid }, bubbles: true, composed: true }));
  }
  // Tastatur: Pfeile wechseln die Nacht, Enter und Leertaste wirken wie ein Klick (echte Knöpfe können das selbst)
  _taste(ev) {
    const t = ev.target, g = t.closest("[data-night]"), weiter = { ArrowLeft: "previousElementSibling", ArrowRight: "nextElementSibling" }[ev.key];
    if (g && weiter) { const n = g[weiter]; ev.preventDefault(); ev.stopPropagation(); if (n && n.hasAttribute("data-night")) { this._tab = n.getAttribute("data-night"); this._draw(); n.focus(); } }
    else if ((ev.key === "Enter" || ev.key === " ") && !ev.repeat && t.closest("[tabindex]")) { ev.preventDefault(); this._click(ev); }
  }
}

/* ---------- Formular ----------
 * Zeigt unter den Feldern, was die Karte selbst gefunden hat oder ohne Angabe annimmt; geschrieben wird nur, was man ändert.
 * Geräte-Einträge, die das Formular nicht zeigen kann (Listen, *), und unbekannte Schlüssel bleiben unverändert. */
const HGL_ED_AN = ["split", "show_consumers", "auto_consumers"]; // Schalter, die ohne Angabe an sind
const HGL_ED_ZAHL = ["from_hour", "to_hour", "spike_w", "consumer_days", "max_rows", "min_w"];
// Auswahl im Formular: jede Sprache mit ihrem eigenen Namen, aber nur, was die Karte auch kann
const HGL_ED_SPR = Object.fromEntries(Object.entries({
  de: "Deutsch", en: "English", it: "Italiano", fr: "Français", es: "Español", pt: "Português", cs: "Čeština", pl: "Polski",
  sl: "Slovenščina", hr: "Hrvatski", sk: "Slovenčina", nl: "Nederlands",
}).filter(([l]) => HGL_T[l]));
// ein Eintrag von `consumers` mit genau einem Sensor → Entität, sonst null
const hglEiner = (x) => { const e = typeof x === "string" ? x : hglObj(x) ? x.entity : null; return typeof e === "string" && e.trim() && !e.includes("*") ? e.trim() : null; };
class HausGrundlastEditor extends HTMLElement {
  setConfig(c) { const l = hglSprache(this._h, c); hglPruefen(c, l); this._c = c; this._l = l; this._draw(); }
  set hass(h) { this._h = h; if (this._c) this._l = hglSprache(h, this._c); if (!this._P && !this._ruft) this._holen(); this._draw(); }
  async _holen() {
    this._ruft = true;
    let roh = null; try { roh = await this._h.callWS({ type: "energy/get_prefs" }); } catch (e) { roh = null; }
    this._roh = roh; this._P = hglPrefs(roh); this._Q = null; this._ruft = false; this._draw();
  }
  _t(k, v) { return hglText(this._l, k, v); }
  _alle(P = this._P) { return hglGeraete(this._h, this._c, P, this._quelle().id); }
  // Geräte, die einzeln eingestellt werden können: Stelle in `consumers`, Entität, Angaben
  _geraete() { const da = new Set(); return (Array.isArray(this._c.consumers) ? this._c.consumers : []).map((x, i) => ({ i, id: hglEiner(x), d: hglObj(x) ? x : {} })).filter((g) => g.id && !da.has(g.id) && da.add(g.id)); }
  _form() {
    const c = this._c, d = { load: c.load, title: c.title, days: String([30, 90].includes(Number(c.days)) ? Number(c.days) : 30), language: HGL_ED_SPR[c.language] ? c.language : "auto" };
    for (const k of HGL_ED_AN) d[k] = c[k] !== false;
    for (const k of HGL_ED_ZAHL) { const v = hglZahl(c[k]); d[k] = v == null ? undefined : v; }
    const p = hglZahl(c.price); d.price_num = p == null ? undefined : p; d.price_entity = p == null && !hglLeer(c.price) ? c.price : undefined;
    const G = this._geraete(), alle = this._alle(); d.devices = G.map((g) => g.id);
    // „Steckt schon in“: Im YAML darf der Name stehen, gewählt und geschrieben wird die Entität – die ändert sich beim Umbenennen nicht
    const eltern = (id) => { const x = alle.find((y) => y.ids.includes(id)), p = x && alle.find((y) => y.key === x.eltern[0]); return p && p.ids[0]; };
    G.forEach(({ id, d: g }, i) => { d[`d${i}_name`] = g.name; d[`d${i}_part_of`] = hglLeer(g.part_of) ? undefined : eltern(id) || g.part_of; });
    return d;
  }
  _schema(d) {
    const T = (k, v) => this._t(k, v), an = (name) => ({ name, selector: { boolean: {} } }), teil = (title, schema) => ({ name: "", type: "expandable", title, schema });
    const zahl = (name, unit, o) => ({ name, selector: { number: { min: 0, mode: "box", ...(unit ? { unit_of_measurement: unit } : {}), ...o } } }), wahl = (name, options, o) => ({ name, ...o, selector: { select: { mode: "dropdown", options } } });
    const G = this._geraete(), alle = this._alle(), cur = (this._h.config && this._h.config.currency) || "EUR";
    // die anderen Geräte; was im YAML steht und zu keinem passt, bleibt wählbar
    const eltern = (id, war) => {
      const ich = (alle.find((x) => x.ids.includes(id)) || {}).key, L = alle.filter((x) => !x.partOf && x.key !== ich && !x.eltern.includes(ich)).map((x) => ({ value: x.ids[0], label: x.name }));
      return hglLeer(war) || L.some((x) => x.value === war) ? L : [...L, { value: String(war), label: String(war) }];
    };
    return [
      { name: "load", selector: { entity: { filter: { domain: "sensor", device_class: "power" } } } },
      teil(T("ed.sec_night"), [zahl("from_hour", T("ed.hour"), { max: 23, step: 1 }), zahl("to_hour", T("ed.hour"), { max: 23, step: 1 }),
        wahl("days", [30, 90].map((n) => ({ value: String(n), label: T("nights", { n }) })), { required: true }), zahl("spike_w", "W", { max: 100000, step: 10 }), an("split")]),
      teil(T("ed.sec_dev"), [an("show_consumers"), ...(d.show_consumers ? [an("auto_consumers"),
        { name: "devices", selector: { entity: { multiple: true, filter: [{ domain: "sensor", device_class: "power" }, { domain: "sensor", device_class: "energy" }] } } },
        ...G.map(({ id, d: g }, i) => teil(g.name || hglName(this._h, id), [{ name: `d${i}_name`, selector: { text: {} } }, { name: `d${i}_part_of`, selector: { select: { mode: "dropdown", options: eltern(id, d[`d${i}_part_of`]) } } }])),
        zahl("consumer_days", T("ed.nights_u"), { min: 1, max: 60, step: 1 }), zahl("max_rows", "", { min: 1, max: 100, step: 1 }), zahl("min_w", "W", { max: 10000, step: 0.1 })] : [])]),
      teil(T("ed.sec_more"), [{ name: "price_entity", selector: { entity: { filter: [{ domain: "sensor" }, { domain: "input_number" }, { domain: "number" }] } } }, zahl("price_num", `${cur}/kWh`, { max: 100000, step: 0.0001 }),
        { name: "title", selector: { text: {} } }, wahl("language", [{ value: "auto", label: T("ed.lang_auto") }, ...Object.entries(HGL_ED_SPR).map(([value, label]) => ({ value, label }))])]),
    ];
  }
  // was die Karte ohne `load` nähme; nur neu suchen, wenn Home Assistant neue Entitäten hat
  _quelle() { if (!this._Q || this._Qe !== this._h.entities) { this._Q = hglQuelle(this._h, {}, this._roh, this._P); this._Qe = this._h.entities; } return this._Q; }
  _label(x) { const g = /^d\d+_(\w+)$/.exec(x.name); return x.name ? this._t(`ed.${g ? g[1] : x.name}`) : undefined; }
  // Hilfe unter dem Feld: feste Erklärung, dann was gefunden wurde oder ohne Angabe gilt
  _hilfe(x) {
    const n = x.name, T = (k, v) => this._t(k, v), h = this._h, P = this._P, std = HGL_STD[n];
    if (n === "load") { const q = this._quelle(); return `${T("ed.load_h")} · ${q.fehlt ? T("ed.none") : T("ed.found", { x: q.id || q.haus ? hglName(h, q.id || q.haus) : T("ed.meters") })}`; }
    if (n === "auto_consumers") { const l = hglGeraete(h, { auto_consumers: true }, P).map((g) => g.name); return l.length ? T("ed.found", { x: l.join(", ") }) : T("dev.none"); }
    if (n === "price_entity") { const f = hglZahl(P.priceNum), g = P.price ? hglName(h, P.price) : f != null ? `${hglFmt(h, f, 2)} ${(h.config && h.config.currency) || "EUR"}/kWh` : null; return [T("ed.price_h"), T("ed.price_u", { c: (h.config && h.config.currency) || "EUR" }), g && T("ed.found", { x: g })].filter(Boolean).join(" · "); }
    if (n === "devices") return T("ed.devices_h");
    if (/^d\d+_part_of$/.test(n)) return T("ed.part_of_h");
    const e = { from_hour: T("ed.hour"), to_hour: T("ed.hour"), spike_w: "W", min_w: "W", consumer_days: T("ed.nights_u") }[n];
    return std == null ? undefined : [n === "spike_w" && T("ed.spike_w_h"), T("ed.std", { x: `${hglFmt(h, std, std % 1 ? 1 : 0)}${e ? ` ${e}` : ""}` })].filter(Boolean).join(" · ");
  }
  _draw() {
    if (!this._c || !this._h || !this._P || !customElements.get("ha-form")) return;
    if (!this._f) {
      this._f = document.createElement("ha-form");
      this._f.computeLabel = (x) => this._label(x); this._f.computeHelper = (x) => this._hilfe(x);
      this._f.addEventListener("value-changed", (ev) => { ev.stopPropagation(); this._changed(ev.detail.value); });
      this.append(this._f);
    }
    const d = this._form(), schema = this._schema(d), sig = JSON.stringify([this._l, schema]);
    this._f.hass = this._h;
    if (sig !== this._sig) { this._sig = sig; this._f.schema = schema; } // sonst klappten die Abschnitte bei jeder Änderung neu auf
    this._f.data = d;
  }
  _changed(v) {
    const o = this._form(), n = { ...this._c }, ch = (k) => JSON.stringify(v[k]) !== JSON.stringify(o[k]) && !(v[k] === "" && o[k] === undefined);
    const setz = (k, x) => { if (hglLeer(x)) delete n[k]; else n[k] = x; };
    for (const k of ["load", "title", ...HGL_ED_ZAHL]) if (ch(k)) setz(k, v[k]);
    for (const k of HGL_ED_AN) if (ch(k)) { if (v[k]) delete n[k]; else n[k] = false; }
    if (ch("days")) { if (Number(v.days) === 90) n.days = 90; else delete n.days; }
    if (ch("language")) setz("language", v.language === "auto" ? null : v.language);
    if (ch("price_num")) setz("price", v.price_num); else if (ch("price_entity")) setz("price", v.price_entity);
    const G = this._geraete(), felder = ["name", "part_of"];
    if (ch("devices") || G.some((g, i) => felder.some((k) => ch(`d${i}_${k}`)))) {
      const soll = Array.isArray(v.devices) ? v.devices : [], war = new Set(o.devices);
      let L = Array.isArray(n.consumers) ? [...n.consumers] : [];
      const alle = this._alle();
      G.forEach(({ i, id }, j) => {
        const neu = felder.filter((k) => ch(`d${j}_${k}`)); if (!neu.length) return;
        const e = hglObj(L[i]) ? { ...L[i] } : { entity: id };
        for (const k of neu) { const x = v[`d${j}_${k}`]; if (hglLeer(x)) delete e[k]; else e[k] = x; }
        L[i] = Object.keys(e).length === 1 ? id : e;
        // Umbenannt: Wer dieses Gerät mit seinem Namen als „Steckt schon in“ nennt, bekommt die Entität, sonst zählte es doppelt
        const alt = neu.includes("name") && hglKlein(G[j].d.name || hglName(this._h, id)), wer = alt && alle.find((x) => !x.partOf && hglKlein(x.name) === alt);
        if (wer && wer.ids.includes(id)) L = L.map((y) => (hglObj(y) && hglKlein(y.part_of) === alt ? { ...y, part_of: id } : y));
      });
      L = L.filter((x) => { const id = hglEiner(x); return !(id && war.has(id) && !soll.includes(id)); });
      for (const id of soll) if (!war.has(id)) L.push(id);
      if (L.length) n.consumers = L; else delete n.consumers;
    }
    this._c = n; this._draw();
    this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: n }, bubbles: true, composed: true }));
  }
}

if (!customElements.get("haus-grundlast-card")) {
  customElements.define("haus-grundlast-card", HausGrundlastCard);
  if (!customElements.get("haus-grundlast-card-editor")) customElements.define("haus-grundlast-card-editor", HausGrundlastEditor);
  window.customCards = window.customCards || [];
  const l = hglSprache(null, null);
  window.customCards.push({ type: "haus-grundlast-card", name: hglText(l, "card.name"), description: hglText(l, "card.desc"), preview: true, documentationURL: "https://github.com/jdeixi/ha-byd-hvs-hvm-manager#readme" });
  console.info(`%c HAUS-GRUNDLAST %c ${HGL_VERSION} `, "background:#5B5FD6;color:#fff;font-weight:600", "background:#333;color:#fff");
}
// Für die Prüfung ohne Browser (tests/haus_grundlast_test.mjs)
if (typeof globalThis !== "undefined" && globalThis.__KARTEN_TEST) Object.assign(globalThis.__KARTEN_TEST, { HGL_T, hglSprache, hglText, hglPruefen, hglPrefs, hglQuelle, hglHausStunden, hglGeraete, hglPreis, hglPreisFaktor, hglGeld, hglHauszaehler, hglAkkuLuecken, hglDatum, hglFenster, HausGrundlastCard, HausGrundlastEditor });
