/*
 * Wohin geht der Strom? – Rangliste der einzeln gemessenen Geräte je Monat oder Jahr: Verbrauch, Kosten, Anteil am
 * Hausverbrauch und Durchschnittsleistung. Zeile antippen: Monatsbalken der letzten zwölf Monate, Vergleich mit dem Vormonat.
 * type: custom:haus-verbraucher-card   (ohne weitere Angaben: Geräte, Zähler und Preis kommen aus dem Energie-Dashboard)
 *
 * Einstellungen (alle freiwillig, auch im Formular):
 *   title: "…"               Überschrift
 *   price: 0.25 | sensor.…   Strompreis je kWh, Zahl oder Entität (…/kWh, ct/kWh, …/MWh). Ohne Angabe gilt der Preis aus den
 *                            Energie-Einstellungen (Netzbezug); ohne Preis zeigt die Karte keine Kosten
 *   price_entity: sensor.…   dasselbe, nur Entität; `price` geht vor
 *   extra: [ … ]             weitere Energiezähler oder Angaben zu vorhandenen Geräten, je Eintrag "sensor.…" oder
 *     - stat: sensor.…       Zähler (auch `entity:`)
 *       name: Boiler         Name in der Liste
 *       group: Küche         Geräte mit gleicher Gruppe werden zu einer Zeile
 *       part_of: Boiler      steckt in diesem Gerät (Name oder Zähler) und zählt nicht extra; "" löst eine Zuordnung aus
 *                            den Energie-Einstellungen
 *   hide: [ … ]              ausblenden (Name oder Zähler)
 *   max_day_kwh: 150         höchster glaubhafter Tageswert je Gerät
 *   language: auto | de | en | it | fr | es | pt | cs | pl | sl | hr | sk | nl
 *   debug_now: "…"           nur zum Prüfen: feste Zeit statt der aktuellen
 *
 * Daten: nur lesend. energy/get_prefs und die Langzeitstatistik (recorder/statistics_during_period, Tageswerte in kWh).
 * Tage mit negativer Änderung (Zählerrücksprung) oder mit mehr als max_day_kwh zählen nicht mit, das Gerät trägt dann den
 * Hinweis „Statistik fehlerhaft“. Deshalb kommen auch die Monatsbalken aus den Tageswerten: Die Monatswerte der Statistik
 * enthalten solche Tage. Der Monatsabruf zeigt nur, ab welchem Monat es Daten gibt und ob ein Gerät überhaupt welche hat.
 * Keine Abhängigkeiten, keine Zugriffe nach außen.
 */
const VB_VERSION = "0.1.2";

/* ---------- Texte ---------- Deutsch und Englisch stehen hier, die übrigen Sprachen im Block darunter (aus der JSON-Datei
   daneben). Eine Sprache, die es nicht gibt, bekommt Englisch. */
const VB_T = {
  de: {
    "card.name": "Wohin geht der Strom?", "card.desc": "Rangliste der einzeln gemessenen Geräte je Monat oder Jahr: Verbrauch, Kosten und Anteil am Hausverbrauch. Findet die Geräte selbst.",
    "title": "Wohin geht der Strom?", "pct": "{n}\u00a0%", "ct": "{n}\u00a0ct", "clock": "{t}\u00a0Uhr",
    "big.house.month.run": "Im {m} bisher {k} Verbrauch", "big.house.month.end": "Im {m} waren es {k} Verbrauch", "big.house.year.run": "Im Jahr {y} bisher {k} Verbrauch", "big.house.year.end": "Im Jahr {y} waren es {k} Verbrauch",
    "big.sum.month.run": "Im {m} bisher {k} einzeln gemessen", "big.sum.month.end": "Im {m} {k} einzeln gemessen", "big.sum.year.run": "Im Jahr {y} bisher {k} einzeln gemessen", "big.sum.year.end": "Im Jahr {y} {k} einzeln gemessen",
    "sub.top": "Größter Verbraucher: {n} mit {k}.", "sub.top_cost": "Größter Verbraucher: {n} mit {k} ({c}).", "sub.nohouse": "Der Hausverbrauch ist nicht bekannt.", "sub.since": "Der Hausverbrauch ist erst seit {d} gemessen.",
    "sub.over": "Die einzeln gemessenen Geräte kommen zusammen auf {k}, die Messungen überschneiden sich.", "sub.none": "Davon ist nichts einzeln gemessen.", "sub.part": "Davon {p} einzeln gemessen.",
    "month": "Monat", "year": "Jahr", "year_from": "{y} ab {m}", "prev.month": "Monat zurück", "prev.year": "Jahr zurück", "next.month": "Monat vor", "next.year": "Jahr vor",
    "h.device": "Gerät", "h.use": "Verbrauch", "h.cost": "Kosten", "h.share": "Anteil", "h.power": "Ø Leistung", "rest": "Nicht einzeln gemessen",
    "house.zero": "Der Hausverbrauch ist nicht bekannt: Die Zähler für Netz und PV haben in diesem Zeitraum keine Werte. Deshalb gibt es keinen Anteil und keinen Rest.",
    "house.miss": "Der Hausverbrauch ist nicht bekannt: In den Energie-Einstellungen fehlen die Zähler für Netz und PV. Deshalb gibt es keinen Anteil und keinen Rest.",
    "house.none": "Der Hausverbrauch ist nicht bekannt: Von {n} gibt es in diesem Zeitraum keine Werte. Deshalb gibt es keinen Anteil und keinen Rest.",
    "house.since": "Der Hausverbrauch ist erst seit {d} gemessen ({k}), die Geräte schon länger. Deshalb gibt es hier keinen Anteil und keinen Rest.",
    "over": "Die einzeln gemessenen Geräte kommen zusammen auf {a}, das Haus hat aber nur {b} verbraucht. Die Messungen überschneiden sich: Ein Gerät steckt in einem anderen. Im Formular dieser Karte lässt es sich bei „Steckt in“ dort unterordnen.",
    "dev1": "1 Gerät", "devn": "{n} Geräte", "novalues": "keine Werte", "since": "seit {d}", "bad": "Statistik fehlerhaft",
    "bad.1": "Statistik fehlerhaft: {l} zählt nicht mit.", "bad.n": "Statistik fehlerhaft: {l} zählen nicht mit.", "bad.more1": "{l} und 1 weiterer Tag", "bad.more": "{l} und {n} weitere Tage",
    "d.year": "Monate {y}", "d.last": "Letzte 12 Monate", "d.unit": "kWh je Monat", "d.max": "kWh je Monat, am meisten im {m} ({k})", "d.aria": "Verbrauch je Monat", "d.bad": "Monat mit fehlerhaften Tagen, die nicht mitzählen",
    "d.since": "Gemessen seit dem {d} Die Durchschnittsleistung zählt ab dem ersten ganzen Tag.", "d.open": "Zähler in Home Assistant öffnen",
    "cmp.none": "Im {m} noch nicht gemessen.", "cmp.zero": "Im {m} kein Verbrauch.", "cmp.same": "Je Tag gleich viel wie im {m} ({a}\u00a0kWh).", "cmp.diff": "Je Tag {p} gegenüber {m} ({a} statt {b}\u00a0kWh).",
    "foot.price": "Kosten zum heutigen Preis ({p} je kWh).", "foot.noprice": "Ohne Strompreis keine Kosten: {e} liefert keinen Wert.", "foot.share": "Anteil = Anteil am Hausverbrauch, Ø Leistung = kWh ÷ Stunden.", "foot.power": "Ø Leistung = kWh ÷ Stunden.",
    "foot.at": "Stand {t}", "foot.stale": "Aktualisieren hat nicht geklappt, Stand {t}.",
    "wait": "Lade Statistik …", "fail.prefs": "Die Energie-Einstellungen konnten nicht geladen werden.", "fail.stat": "Die Statistik konnte nicht geladen werden.", "retry": "Erneut versuchen", "err.draw": "Fehler beim Aufbau der Karte.",
    "empty": "In den Energie-Einstellungen stehen noch keine einzelnen Geräte.", "empty.how": "Trage sie unter „Einstellungen → Dashboards → Energie → ⋮ → Bearbeiten“ bei „Einzelne Geräte“ ein (in neueren Fassungen „Einzelne elektrische Geräte“), oder wähle Energiezähler im Formular dieser Karte. Dann steht hier, welches Gerät wie viel braucht.",
    "hidden": "Alle Geräte sind in dieser Karte ausgeblendet.", "hidden.how": "Im Formular der Karte lassen sie sich wieder einblenden.",
    "nostat": "Für deine Geräte gibt es noch keine Statistik.", "nostat.how": "Home Assistant legt sie von selbst an: Die ersten Werte stehen hier nach ein bis zwei Stunden, ganze Tage ab morgen, der Vergleich mit dem Vormonat ab dem zweiten Monat.",
    "noclass": "Für {l} legt Home Assistant keine Statistik an: Es fehlt die passende state_class (total oder total_increasing).",
    "fresh.month": "Der Monat hat gerade begonnen.", "fresh.year": "Das Jahr hat gerade begonnen.", "fresh.how": "Die ersten Werte kommen in etwa einer Stunde.",
    "err.extra": "extra muss eine Liste sein", "err.hide": "hide muss eine Liste sein",
    "ed.found": "Gefunden: {x}", "ed.sec_price": "Strompreis", "ed.sec_dev": "Geräte", "ed.sec_more": "Aussehen und Grenzen",
    "ed.price_entity": "Strompreis aus einer Entität", "ed.price_none": "In den Energie-Einstellungen steht kein Preis. Ohne Preis zeigt die Karte keine Kosten", "ed.price_number": "Fester Strompreis", "ed.price_number_h": "Je kWh, zum Beispiel {x}. Gilt statt der Entität",
    "ed.extra": "Weitere Energiezähler", "ed.extra_h": "Zusätzlich zu den einzelnen Geräten aus dem Energie-Dashboard", "ed.extra_none": "Im Energie-Dashboard stehen keine einzelnen Geräte",
    "ed.name": "Name", "ed.group": "Gruppe", "ed.group_h": "Geräte mit gleicher Gruppe werden zu einer Zeile", "ed.part_of": "Steckt in", "ed.part_of_h": "Der Zähler dieses Geräts misst es schon mit. Es steht dann darunter und zählt nicht doppelt", "ed.part_none": "keinem anderen Gerät", "ed.hidden": "Ausblenden",
    "ed.title": "Titel", "ed.title_h": "Ohne Angabe: {x}", "ed.max_day_kwh": "Höchster Tageswert je Gerät", "ed.max_day_kwh_h": "Tage darüber gelten als Fehler in der Statistik und zählen nicht mit. Ohne Angabe: 150 kWh",
    "ed.language": "Sprache", "ed.lang_auto": "wie Home Assistant",
  },
  en: {
    "card.name": "Where does the power go?", "card.desc": "Ranking of the individually measured devices per month or year: usage, cost and share of the home consumption. Finds the devices by itself.",
    "title": "Where does the power go?", "pct": "{n}%", "ct": "{n}\u00a0ct", "clock": "{t}",
    "big.house.month.run": "{m} so far: {k} used", "big.house.month.end": "{m}: {k} used", "big.house.year.run": "{y} so far: {k} used", "big.house.year.end": "{y}: {k} used",
    "big.sum.month.run": "{m} so far: {k} measured individually", "big.sum.month.end": "{m}: {k} measured individually", "big.sum.year.run": "{y} so far: {k} measured individually", "big.sum.year.end": "{y}: {k} measured individually",
    "sub.top": "Biggest consumer: {n} with {k}.", "sub.top_cost": "Biggest consumer: {n} with {k} ({c}).", "sub.nohouse": "The home consumption is not known.", "sub.since": "The home consumption has only been measured since {d}.",
    "sub.over": "The individually measured devices add up to {k}, the measurements overlap.", "sub.none": "None of it is measured individually.", "sub.part": "{p} of it is measured individually.",
    "month": "Month", "year": "Year", "year_from": "{y} from {m}", "prev.month": "Previous month", "prev.year": "Previous year", "next.month": "Next month", "next.year": "Next year",
    "h.device": "Device", "h.use": "Usage", "h.cost": "Cost", "h.share": "Share", "h.power": "Avg. power", "rest": "Not measured individually",
    "house.zero": "The home consumption is not known: the meters for grid and solar have no data in this period. So there is no share and no remainder.",
    "house.miss": "The home consumption is not known: the meters for grid and solar are missing in the energy settings. So there is no share and no remainder.",
    "house.none": "The home consumption is not known: there is no data from {n} in this period. So there is no share and no remainder.",
    "house.since": "The home consumption has only been measured since {d} ({k}), the devices for longer. So there is no share and no remainder here.",
    "over": "The individually measured devices add up to {a}, but the home used only {b}. The measurements overlap: one device is part of another. In the form of this card, “Part of” puts it below that device.",
    "dev1": "1 device", "devn": "{n} devices", "novalues": "no data", "since": "since {d}", "bad": "faulty statistics",
    "bad.1": "Faulty statistics: {l} is not counted.", "bad.n": "Faulty statistics: {l} are not counted.", "bad.more1": "{l} and 1 more day", "bad.more": "{l} and {n} more days",
    "d.year": "Months of {y}", "d.last": "Last 12 months", "d.unit": "kWh per month", "d.max": "kWh per month, highest in {m} ({k})", "d.aria": "Usage per month", "d.bad": "Month with faulty days, which are not counted",
    "d.since": "Measured since {d}. The average power counts from the first full day.", "d.open": "Open the meter in Home Assistant",
    "cmp.none": "Not measured yet in {m}.", "cmp.zero": "No usage in {m}.", "cmp.same": "Per day the same as in {m} ({a}\u00a0kWh).", "cmp.diff": "Per day {p} compared with {m} ({a} instead of {b}\u00a0kWh).",
    "foot.price": "Cost at today’s price ({p} per kWh).", "foot.noprice": "No cost without a price: {e} has no value.", "foot.share": "Share = share of the home consumption, avg. power = kWh ÷ hours.", "foot.power": "Avg. power = kWh ÷ hours.",
    "foot.at": "As of {t}", "foot.stale": "The update failed, data as of {t}.",
    "wait": "Loading statistics …", "fail.prefs": "The energy settings could not be loaded.", "fail.stat": "The statistics could not be loaded.", "retry": "Try again", "err.draw": "The card could not be drawn.",
    "empty": "There are no individual devices in the energy settings yet.", "empty.how": "Add them under “Settings → Dashboards → Energy → ⋮ → Edit” in “Individual devices” (“Individual electrical devices” in newer versions), or choose energy meters in the form of this card. Then you see here which device uses how much.",
    "hidden": "All devices are hidden in this card.", "hidden.how": "You can show them again in the form of the card.",
    "nostat": "There are no statistics for your devices yet.", "nostat.how": "Home Assistant creates them by itself: the first values appear here after one to two hours, full days from tomorrow, the comparison with the previous month from the second month.",
    "noclass": "Home Assistant creates no statistics for {l}: the right state_class is missing (total or total_increasing).",
    "fresh.month": "The month has just begun.", "fresh.year": "The year has just begun.", "fresh.how": "The first values arrive in about an hour.",
    "err.extra": "extra must be a list", "err.hide": "hide must be a list",
    "ed.found": "Found: {x}", "ed.sec_price": "Electricity price", "ed.sec_dev": "Devices", "ed.sec_more": "Look and limits",
    "ed.price_entity": "Electricity price from an entity", "ed.price_none": "There is no price in the energy settings. Without a price the card shows no cost", "ed.price_number": "Fixed electricity price", "ed.price_number_h": "Per kWh, for example {x}. Used instead of the entity",
    "ed.extra": "More energy meters", "ed.extra_h": "In addition to the individual devices from the energy dashboard", "ed.extra_none": "There are no individual devices in the energy dashboard",
    "ed.name": "Name", "ed.group": "Group", "ed.group_h": "Devices with the same group become one row", "ed.part_of": "Part of", "ed.part_of_h": "The meter of that device already includes this one. It is then listed below it and not counted twice", "ed.part_none": "no other device", "ed.hidden": "Hide",
    "ed.title": "Title", "ed.title_h": "If empty: {x}", "ed.max_day_kwh": "Highest daily value per device", "ed.max_day_kwh_h": "Days above it count as errors in the statistics and are left out. If empty: 150 kWh",
    "ed.language": "Language", "ed.lang_auto": "same as Home Assistant",
  },
};
// I18N-START (von werkzeuge/karten_sprachen.mjs erzeugt – Texte nur in haus-verbraucher-card.i18n.json ändern)
const VB_I18N = {
  it: {"card.name":"Dove va l’energia?","card.desc":"Classifica dei dispositivi misurati singolarmente, per mese o anno: consumo, costi e quota del consumo della casa. Trova i dispositivi da sola.","title":"Dove va l’energia?","pct":"{n} %","ct":"{n} ct","clock":"{t}","big.house.month.run":"{m}: finora {k} di consumo","big.house.month.end":"{m}: {k} di consumo","big.house.year.run":"{y}: finora {k} di consumo","big.house.year.end":"{y}: {k} di consumo","big.sum.month.run":"{m}: finora {k} misurati singolarmente","big.sum.month.end":"{m}: {k} misurati singolarmente","big.sum.year.run":"{y}: finora {k} misurati singolarmente","big.sum.year.end":"{y}: {k} misurati singolarmente","sub.top":"Consumo maggiore: {n} con {k}.","sub.top_cost":"Consumo maggiore: {n} con {k} ({c}).","sub.nohouse":"Il consumo della casa non è noto.","sub.since":"Il consumo della casa è misurato solo dal {d}.","sub.over":"I dispositivi misurati singolarmente arrivano in totale a {k}, le misurazioni si sovrappongono.","sub.none":"Di questo consumo non è misurato nulla singolarmente.","sub.part":"Quota misurata singolarmente: {p}.","month":"Mese","year":"Anno","year_from":"{y} da {m}","prev.month":"Mese precedente","prev.year":"Anno precedente","next.month":"Mese successivo","next.year":"Anno successivo","h.device":"Dispositivo","h.use":"Consumo","h.cost":"Costi","h.share":"Quota","h.power":"Potenza media","rest":"Non misurato singolarmente","house.zero":"Il consumo della casa non è noto: i contatori di rete e FV non hanno valori in questo periodo. Perciò non ci sono né quota né resto.","house.miss":"Il consumo della casa non è noto: nelle impostazioni energia mancano i contatori di rete e FV. Perciò non ci sono né quota né resto.","house.none":"Il consumo della casa non è noto: in questo periodo non ci sono valori di {n}. Perciò non ci sono né quota né resto.","house.since":"Il consumo della casa è misurato solo dal {d} ({k}), i dispositivi già da più tempo. Perciò qui non ci sono né quota né resto.","over":"I dispositivi misurati singolarmente arrivano in totale a {a}, ma la casa ha consumato solo {b}. Le misurazioni si sovrappongono: un dispositivo è incluso in un altro. Nelle impostazioni di questa scheda, alla voce «Incluso in», puoi metterlo sotto l’altro.","dev1":"1 dispositivo","devn":{"one":"{n} dispositivo","other":"{n} dispositivi"},"novalues":"nessun valore","since":"dal {d}","bad":"statistica con errori","bad.1":"Statistica con errori: {l} non viene conteggiato.","bad.n":"Statistica con errori: {l} non vengono conteggiati.","bad.more1":"{l} e 1 altro giorno","bad.more":{"one":"{l} e {n} altro giorno","other":"{l} e altri {n} giorni"},"d.year":"Mesi del {y}","d.last":"Ultimi 12 mesi","d.unit":"kWh al mese","d.max":"kWh al mese, massimo in {m} ({k})","d.aria":"Consumo per mese","d.bad":"Mese con giorni errati, che non vengono conteggiati","d.since":"Misurato dal {d}. La potenza media conta dal primo giorno intero.","d.open":"Apri il contatore in Home Assistant","cmp.none":"In {m} non ancora misurato.","cmp.zero":"In {m} nessun consumo.","cmp.same":"Al giorno come in {m} ({a} kWh).","cmp.diff":"Al giorno {p} rispetto al mese di {m} ({a} invece di {b} kWh).","foot.price":"Costi al prezzo di oggi ({p} per kWh).","foot.noprice":"Senza prezzo dell’energia nessun costo: {e} non fornisce alcun valore.","foot.share":"Quota = quota del consumo della casa, potenza media = kWh ÷ ore.","foot.power":"Potenza media = kWh ÷ ore.","foot.at":"Aggiornato alle {t}","foot.stale":"Aggiornamento non riuscito, dati delle {t}.","wait":"Caricamento della statistica …","fail.prefs":"Non è stato possibile caricare le impostazioni energia.","fail.stat":"Non è stato possibile caricare la statistica.","retry":"Riprova","err.draw":"Errore durante la creazione della scheda.","empty":"Nelle impostazioni energia non ci sono ancora singoli dispositivi.","empty.how":"Inseriscili in «Impostazioni → Plance → Energia → ⋮ → Modifica» alla voce «Dispositivi individuali» (nelle versioni più recenti «Singoli dispositivi elettrici»), oppure scegli dei contatori di energia nelle impostazioni di questa scheda. Poi qui vedi quanto consuma ogni dispositivo.","hidden":"In questa scheda tutti i dispositivi sono nascosti.","hidden.how":"Puoi mostrarli di nuovo nelle impostazioni della scheda.","nostat":"Per i tuoi dispositivi non c’è ancora una statistica.","nostat.how":"Home Assistant la crea da solo: i primi valori appaiono qui dopo una o due ore, i giorni interi da domani, il confronto con il mese precedente dal secondo mese.","noclass":"Per {l} Home Assistant non crea una statistica: manca la state_class adatta (total o total_increasing).","fresh.month":"Il mese è appena iniziato.","fresh.year":"L’anno è appena iniziato.","fresh.how":"I primi valori arrivano tra circa un’ora.","err.extra":"extra deve essere un elenco","err.hide":"hide deve essere un elenco","ed.found":"Trovato: {x}","ed.sec_price":"Prezzo dell’energia","ed.sec_dev":"Dispositivi","ed.sec_more":"Aspetto e limiti","ed.price_entity":"Prezzo dell’energia da un’entità","ed.price_none":"Nelle impostazioni energia non c’è un prezzo. Senza prezzo la scheda non mostra costi","ed.price_number":"Prezzo fisso dell’energia","ed.price_number_h":"Per kWh, ad esempio {x}. Vale al posto dell’entità","ed.extra":"Altri contatori di energia","ed.extra_h":"In aggiunta ai singoli dispositivi della dashboard Energia","ed.extra_none":"Nella dashboard Energia non ci sono singoli dispositivi","ed.name":"Nome","ed.group":"Gruppo","ed.group_h":"I dispositivi con lo stesso gruppo diventano una sola riga","ed.part_of":"Incluso in","ed.part_of_h":"Il contatore di quel dispositivo include già questo, che appare allora sotto di esso e non viene contato due volte","ed.part_none":"nessun altro dispositivo","ed.hidden":"Nascondi","ed.title":"Titolo","ed.title_h":"Se vuoto: {x}","ed.max_day_kwh":"Valore giornaliero massimo per dispositivo","ed.max_day_kwh_h":"I giorni oltre questo valore sono considerati errori della statistica e non vengono conteggiati. Se vuoto: 150 kWh","ed.language":"Lingua","ed.lang_auto":"come Home Assistant"},
  fr: {"card.name":"Où va l’électricité ?","card.desc":"Classement des appareils mesurés individuellement, par mois ou par année : consommation, coûts et part dans la consommation de la maison. Trouve les appareils automatiquement.","title":"Où va l’électricité ?","pct":"{n} %","ct":"{n} ct","clock":"{t}","big.house.month.run":"En {m}, {k} de consommation jusqu’ici","big.house.month.end":"En {m}, {k} de consommation","big.house.year.run":"En {y}, {k} de consommation jusqu’ici","big.house.year.end":"En {y}, {k} de consommation","big.sum.month.run":"En {m}, {k} mesurés individuellement jusqu’ici","big.sum.month.end":"En {m}, {k} mesurés individuellement","big.sum.year.run":"En {y}, {k} mesurés individuellement jusqu’ici","big.sum.year.end":"En {y}, {k} mesurés individuellement","sub.top":"Le plus gourmand : {n} avec {k}.","sub.top_cost":"Le plus gourmand : {n} avec {k} ({c}).","sub.nohouse":"La consommation de la maison n’est pas connue.","sub.since":"Ce n’est que depuis le {d} que la consommation de la maison est mesurée.","sub.over":"Les appareils mesurés individuellement totalisent {k}, les mesures se chevauchent.","sub.none":"Rien n’est mesuré individuellement.","sub.part":"Dont {p} mesurés individuellement.","month":"Mois","year":"Année","year_from":"{y} dès {m}","prev.month":"Mois précédent","prev.year":"Année précédente","next.month":"Mois suivant","next.year":"Année suivante","h.device":"Appareil","h.use":"Consommation","h.cost":"Coûts","h.share":"Part","h.power":"Ø puissance","rest":"Non mesuré individuellement","house.zero":"La consommation de la maison n’est pas connue : les compteurs du réseau et du PV n’ont aucune valeur sur cette période. Il n’y a donc ni part ni reste.","house.miss":"La consommation de la maison n’est pas connue : les compteurs du réseau et du PV manquent dans les réglages énergie. Il n’y a donc ni part ni reste.","house.none":"La consommation de la maison n’est pas connue : il n’y a aucune valeur pour {n} sur cette période. Il n’y a donc ni part ni reste.","house.since":"La consommation de la maison n’est mesurée que depuis le {d} ({k}), les appareils depuis plus longtemps. Il n’y a donc ici ni part ni reste.","over":"Les appareils mesurés individuellement totalisent {a}, mais la maison n’a consommé que {b}. Les mesures se chevauchent : un appareil est compris dans un autre. Dans le formulaire de cette carte, vous pouvez le placer sous cet autre appareil avec « Compris dans ».","dev1":"1 appareil","devn":{"one":"{n} appareil","other":"{n} appareils"},"novalues":"aucune valeur","since":"depuis le {d}","bad":"statistiques erronées","bad.1":"Statistiques erronées, jour non compté : {l}.","bad.n":"Statistiques erronées, jours non comptés : {l}.","bad.more1":"{l} et 1 autre jour","bad.more":{"one":"{l} et {n} autre jour","other":"{l} et {n} autres jours"},"d.year":"Mois de {y}","d.last":"12 derniers mois","d.unit":"kWh par mois","d.max":"kWh par mois, le plus en {m} ({k})","d.aria":"Consommation par mois","d.bad":"Mois avec des jours erronés, qui ne sont pas comptés","d.since":"Mesuré depuis le {d} ; la puissance moyenne compte à partir du premier jour complet.","d.open":"Ouvrir le compteur dans Home Assistant","cmp.none":"Pas encore mesuré en {m}.","cmp.zero":"Aucune consommation en {m}.","cmp.same":"Par jour, autant qu’en {m} ({a} kWh).","cmp.diff":"Par jour, {p} par rapport à {m} ({a} au lieu de {b} kWh).","foot.price":"Coûts au prix d’aujourd’hui ({p} par kWh).","foot.noprice":"Pas de coûts sans prix de l’électricité : {e} ne fournit aucune valeur.","foot.share":"Part = part de la consommation de la maison, Ø puissance = kWh ÷ heures.","foot.power":"Ø puissance = kWh ÷ heures.","foot.at":"État à {t}","foot.stale":"Échec de la mise à jour, état à {t}.","wait":"Chargement des statistiques…","fail.prefs":"Impossible de charger les réglages énergie.","fail.stat":"Impossible de charger les statistiques.","retry":"Réessayer","err.draw":"Erreur lors de la construction de la carte.","empty":"Les réglages énergie ne contiennent pas encore d’appareils individuels.","empty.how":"Ajoutez-les sous « Paramètres → Tableaux de bord → Énergie → ⋮ → Modifier », dans « Appareils individuels » (« Appareils électriques individuels » dans les versions plus récentes), ou choisissez des compteurs d’énergie dans le formulaire de cette carte. Vous verrez alors ici combien consomme chaque appareil.","hidden":"Tous les appareils sont masqués dans cette carte.","hidden.how":"Vous pouvez les réafficher dans le formulaire de la carte.","nostat":"Il n’y a pas encore de statistiques pour vos appareils.","nostat.how":"Home Assistant les crée automatiquement : les premières valeurs apparaissent ici au bout d’une à deux heures, les jours complets à partir de demain, la comparaison avec le mois précédent à partir du deuxième mois.","noclass":"Home Assistant ne crée pas de statistiques pour {l} : il manque la bonne state_class (total ou total_increasing).","fresh.month":"Le mois vient de commencer.","fresh.year":"L’année vient de commencer.","fresh.how":"Les premières valeurs arrivent dans une heure environ.","err.extra":"extra doit être une liste","err.hide":"hide doit être une liste","ed.found":"Trouvé : {x}","ed.sec_price":"Prix de l’électricité","ed.sec_dev":"Appareils","ed.sec_more":"Apparence et limites","ed.price_entity":"Prix de l’électricité depuis une entité","ed.price_none":"Il n’y a pas de prix dans les réglages énergie. Sans prix, la carte n’affiche pas de coûts","ed.price_number":"Prix fixe de l’électricité","ed.price_number_h":"Par kWh, par exemple {x}. Remplace l’entité","ed.extra":"Autres compteurs d’énergie","ed.extra_h":"En plus des appareils individuels du tableau de bord Énergie","ed.extra_none":"Il n’y a pas d’appareils individuels dans le tableau de bord Énergie","ed.name":"Nom","ed.group":"Groupe","ed.group_h":"Les appareils d’un même groupe sont réunis sur une ligne","ed.part_of":"Compris dans","ed.part_of_h":"Le compteur de l’appareil choisi mesure déjà celui-ci. Il apparaît alors en dessous et n’est pas compté deux fois","ed.part_none":"aucun autre appareil","ed.hidden":"Masquer","ed.title":"Titre","ed.title_h":"Si vide : {x}","ed.max_day_kwh":"Valeur journalière maximale par appareil","ed.max_day_kwh_h":"Les jours au-dessus sont considérés comme des erreurs dans les statistiques et ne comptent pas. Si vide : 150 kWh","ed.language":"Langue","ed.lang_auto":"comme Home Assistant"},
  es: {"card.name":"¿Adónde va la electricidad?","card.desc":"Clasificación de los aparatos medidos individualmente por mes o año: consumo, costes y parte del consumo de la casa. Encuentra los aparatos por sí misma.","title":"¿Adónde va la electricidad?","pct":"{n} %","ct":"{n} ct","clock":"{t}","big.house.month.run":"En {m}, {k} de consumo hasta ahora","big.house.month.end":"En {m}, {k} de consumo","big.house.year.run":"En {y}, {k} de consumo hasta ahora","big.house.year.end":"En {y}, {k} de consumo","big.sum.month.run":"En {m}, {k} medidos individualmente hasta ahora","big.sum.month.end":"En {m}, {k} medidos individualmente","big.sum.year.run":"En {y}, {k} medidos individualmente hasta ahora","big.sum.year.end":"En {y}, {k} medidos individualmente","sub.top":"El que más consume: {n}, con {k}.","sub.top_cost":"El que más consume: {n}, con {k} ({c}).","sub.nohouse":"No se conoce el consumo de la casa.","sub.since":"El consumo de la casa solo se mide desde el {d}.","sub.over":"Los aparatos medidos individualmente suman {k}; las mediciones se solapan.","sub.none":"Nada de este consumo se mide individualmente.","sub.part":"De este consumo, el {p} se mide individualmente.","month":"Mes","year":"Año","year_from":"{y} desde {m}","prev.month":"Mes anterior","prev.year":"Año anterior","next.month":"Mes siguiente","next.year":"Año siguiente","h.device":"Aparato","h.use":"Consumo","h.cost":"Costes","h.share":"Parte","h.power":"Pot. media","rest":"No medido individualmente","house.zero":"No se conoce el consumo de la casa: los contadores de red y FV no tienen valores en este periodo. Por eso no se muestra ni la parte ni el resto.","house.miss":"No se conoce el consumo de la casa: en los ajustes de energía faltan los contadores de red y FV. Por eso no se muestra ni la parte ni el resto.","house.none":"No se conoce el consumo de la casa: no hay valores de {n} en este periodo. Por eso no se muestra ni la parte ni el resto.","house.since":"El consumo de la casa solo se mide desde el {d} ({k}); los aparatos, desde hace más tiempo. Por eso aquí no se muestra ni la parte ni el resto.","over":"Los aparatos medidos individualmente suman {a}, pero la casa solo ha consumido {b}. Las mediciones se solapan: un aparato está incluido en otro. En el formulario de esta tarjeta puedes indicarlo en «Incluido en»; entonces aparece debajo de ese otro aparato.","dev1":"1 aparato","devn":{"one":"{n} aparato","other":"{n} aparatos"},"novalues":"sin valores","since":"desde {d}","bad":"estadística errónea","bad.1":"Estadística errónea: {l} no cuenta.","bad.n":"Estadística errónea: {l} no cuentan.","bad.more1":"{l} y 1 día más","bad.more":{"one":"{l} y {n} día más","other":"{l} y {n} días más"},"d.year":"Meses de {y}","d.last":"Últimos 12 meses","d.unit":"kWh por mes","d.max":"kWh por mes, el máximo en {m} ({k})","d.aria":"Consumo por mes","d.bad":"Mes con días erróneos, que no cuentan","d.since":"Medido desde el {d}; la potencia media cuenta a partir del primer día completo.","d.open":"Abrir el contador en Home Assistant","cmp.none":"En {m} aún no se medía.","cmp.zero":"Sin consumo en {m}.","cmp.same":"Por día, lo mismo que en {m} ({a} kWh).","cmp.diff":"Por día, {p} frente a {m} ({a} en lugar de {b} kWh).","foot.price":"Costes al precio de hoy ({p} por kWh).","foot.noprice":"Sin precio de la electricidad no hay costes: {e} no da ningún valor.","foot.share":"Parte = parte del consumo de la casa, pot. media = kWh ÷ horas.","foot.power":"Pot. media = kWh ÷ horas.","foot.at":"Actualizado: {t}","foot.stale":"Actualizado: {t}; el último intento de actualizar ha fallado.","wait":"Cargando estadísticas…","fail.prefs":"No se han podido cargar los ajustes de energía.","fail.stat":"No se han podido cargar las estadísticas.","retry":"Reintentar","err.draw":"Error al crear la tarjeta.","empty":"En los ajustes de energía aún no hay aparatos individuales.","empty.how":"Añádelos en «Configuración → Paneles de control → Energía → ⋮ → Editar», en «Dispositivos individuales» (en versiones más recientes, «Dispositivos eléctricos individuales»), o elige contadores de energía en el formulario de esta tarjeta. Entonces verás aquí cuánto consume cada aparato.","hidden":"Todos los aparatos están ocultos en esta tarjeta.","hidden.how":"Puedes volver a mostrarlos en el formulario de la tarjeta.","nostat":"Aún no hay estadísticas de tus aparatos.","nostat.how":"Home Assistant las crea por sí mismo: los primeros valores aparecen aquí al cabo de una o dos horas; los días completos, a partir de mañana, y la comparación con el mes anterior, a partir del segundo mes.","noclass":"Home Assistant no crea estadísticas para {l}: falta la state_class adecuada (total o total_increasing).","fresh.month":"El mes acaba de empezar.","fresh.year":"El año acaba de empezar.","fresh.how":"Los primeros valores llegan aproximadamente en una hora.","err.extra":"extra debe ser una lista","err.hide":"hide debe ser una lista","ed.found":"Encontrado: {x}","ed.sec_price":"Precio de la electricidad","ed.sec_dev":"Aparatos","ed.sec_more":"Aspecto y límites","ed.price_entity":"Precio de la electricidad desde una entidad","ed.price_none":"En los ajustes de energía no hay ningún precio. Sin precio, la tarjeta no muestra costes","ed.price_number":"Precio fijo de la electricidad","ed.price_number_h":"Por kWh, por ejemplo {x}. Se usa en lugar de la entidad","ed.extra":"Más contadores de energía","ed.extra_h":"Además de los aparatos individuales del panel de energía","ed.extra_none":"En el panel de energía no hay aparatos individuales","ed.name":"Nombre","ed.group":"Grupo","ed.group_h":"Los aparatos del mismo grupo se muestran en una sola fila","ed.part_of":"Incluido en","ed.part_of_h":"El contador de ese aparato ya incluye este. Entonces aparece debajo de él y no se cuenta dos veces","ed.part_none":"ningún otro aparato","ed.hidden":"Ocultar","ed.title":"Título","ed.title_h":"Si se deja vacío: {x}","ed.max_day_kwh":"Valor diario máximo por aparato","ed.max_day_kwh_h":"Los días que superan este valor se consideran errores de las estadísticas y no cuentan. Si se deja vacío: 150 kWh","ed.language":"Idioma","ed.lang_auto":"igual que Home Assistant"},
  pt: {"card.name":"Para onde vai a eletricidade?","card.desc":"Classificação dos aparelhos medidos individualmente, por mês ou ano: consumo, custos e parte do consumo da casa. Encontra os aparelhos sozinho.","title":"Para onde vai a eletricidade?","pct":"{n} %","ct":"{n} ct","clock":"{t}","big.house.month.run":"Em {m}, {k} de consumo até agora","big.house.month.end":"Em {m}, {k} de consumo","big.house.year.run":"Em {y}, {k} de consumo até agora","big.house.year.end":"Em {y}, {k} de consumo","big.sum.month.run":"Em {m}, {k} medidos individualmente até agora","big.sum.month.end":"Em {m}, {k} medidos individualmente","big.sum.year.run":"Em {y}, {k} medidos individualmente até agora","big.sum.year.end":"Em {y}, {k} medidos individualmente","sub.top":"Maior consumidor: {n} com {k}.","sub.top_cost":"Maior consumidor: {n} com {k} ({c}).","sub.nohouse":"O consumo da casa não é conhecido.","sub.since":"Só desde {d} é que o consumo da casa é medido.","sub.over":"Os aparelhos medidos individualmente somam {k}; as medições sobrepõem-se.","sub.none":"Nada disto é medido individualmente.","sub.part":"Destes, {p} são medidos individualmente.","month":"Mês","year":"Ano","year_from":"{y} desde {m}","prev.month":"Mês anterior","prev.year":"Ano anterior","next.month":"Mês seguinte","next.year":"Ano seguinte","h.device":"Aparelho","h.use":"Consumo","h.cost":"Custos","h.share":"Parte","h.power":"Ø potência","rest":"Não medido individualmente","house.zero":"O consumo da casa não é conhecido: os contadores da rede e do FV não têm valores neste período. Por isso, não é possível indicar a parte nem o resto.","house.miss":"O consumo da casa não é conhecido: faltam os contadores da rede e do FV nas definições de energia. Por isso, não é possível indicar a parte nem o resto.","house.none":"O consumo da casa não é conhecido: não há valores de {n} neste período. Por isso, não é possível indicar a parte nem o resto.","house.since":"Só desde {d} é que o consumo da casa é medido ({k}); os aparelhos já são medidos há mais tempo. Por isso, aqui não é possível indicar a parte nem o resto.","over":"Os aparelhos medidos individualmente somam {a}, mas a casa só consumiu {b}. As medições sobrepõem-se: um aparelho está incluído noutro. No formulário deste cartão, pode colocá-lo abaixo desse outro em «Incluído em».","dev1":"1 aparelho","devn":{"one":"{n} aparelho","other":"{n} aparelhos"},"novalues":"sem valores","since":"desde {d}","bad":"estatística com erros","bad.1":"Estatística com erros: {l} não conta.","bad.n":"Estatística com erros: {l} não contam.","bad.more1":"{l} e mais 1 dia","bad.more":{"one":"{l} e mais {n} dia","other":"{l} e mais {n} dias"},"d.year":"Meses de {y}","d.last":"Últimos 12 meses","d.unit":"kWh por mês","d.max":"kWh por mês, o máximo em {m} ({k})","d.aria":"Consumo por mês","d.bad":"Mês com dias com erros, que não contam","d.since":"Medido desde {d}; a potência média conta a partir do primeiro dia completo.","d.open":"Abrir o contador no Home Assistant","cmp.none":"Em {m} ainda não era medido.","cmp.zero":"Em {m} não houve consumo.","cmp.same":"Por dia, o mesmo que em {m} ({a} kWh).","cmp.diff":"Por dia, {p} face a {m} ({a} em vez de {b} kWh).","foot.price":"Custos ao preço de hoje ({p} por kWh).","foot.noprice":"Sem preço da eletricidade não há custos: {e} não fornece nenhum valor.","foot.share":"Parte = parte do consumo da casa, Ø potência = kWh ÷ horas.","foot.power":"Ø potência = kWh ÷ horas.","foot.at":"Atualizado às {t}","foot.stale":"A atualização falhou; dados das {t}.","wait":"A carregar as estatísticas…","fail.prefs":"Não foi possível carregar as definições de energia.","fail.stat":"Não foi possível carregar as estatísticas.","retry":"Tentar novamente","err.draw":"Erro ao criar o cartão.","empty":"Ainda não há dispositivos individuais nas definições de energia.","empty.how":"Adicione-os em «Configuração → Painéis → Energia → ⋮ → Editar», na secção «Dispositivos Individuais» (em versões mais recentes, «Aparelhos elétricos individuais»), ou selecione contadores de energia no formulário deste cartão. Depois, aqui aparece quanto consome cada aparelho.","hidden":"Todos os aparelhos estão ocultos neste cartão.","hidden.how":"No formulário do cartão pode voltar a mostrá-los.","nostat":"Ainda não há estatísticas dos seus aparelhos.","nostat.how":"O Home Assistant cria-as sozinho: os primeiros valores aparecem aqui dentro de uma a duas horas, os dias completos a partir de amanhã e a comparação com o mês anterior a partir do segundo mês.","noclass":"O Home Assistant não cria estatísticas para {l}: falta a state_class adequada (total ou total_increasing).","fresh.month":"O mês acabou de começar.","fresh.year":"O ano acabou de começar.","fresh.how":"Os primeiros valores chegam dentro de cerca de uma hora.","err.extra":"extra tem de ser uma lista","err.hide":"hide tem de ser uma lista","ed.found":"Encontrado: {x}","ed.sec_price":"Preço da eletricidade","ed.sec_dev":"Aparelhos","ed.sec_more":"Aspeto e limites","ed.price_entity":"Preço da eletricidade a partir de uma entidade","ed.price_none":"Não há nenhum preço nas definições de energia. Sem preço, o cartão não mostra custos","ed.price_number":"Preço fixo da eletricidade","ed.price_number_h":"Por kWh, por exemplo {x}. Usado em vez da entidade","ed.extra":"Outros contadores de energia","ed.extra_h":"Além dos dispositivos individuais do painel Energia","ed.extra_none":"Não há dispositivos individuais no painel Energia","ed.name":"Nome","ed.group":"Grupo","ed.group_h":"Os aparelhos com o mesmo grupo ficam numa só linha","ed.part_of":"Incluído em","ed.part_of_h":"O contador desse aparelho já inclui este. Este aparece então por baixo e não conta duas vezes","ed.part_none":"nenhum outro aparelho","ed.hidden":"Ocultar","ed.title":"Título","ed.title_h":"Se vazio: {x}","ed.max_day_kwh":"Valor diário máximo por aparelho","ed.max_day_kwh_h":"Os dias acima deste valor são considerados erros na estatística e não contam. Se vazio: 150 kWh","ed.language":"Idioma","ed.lang_auto":"como o Home Assistant"},
  cs: {"card.name":"Kam putuje elektřina?","card.desc":"Žebříček jednotlivě měřených spotřebičů za měsíc nebo rok: spotřeba, náklady a podíl na spotřebě domu. Spotřebiče si najde sama.","title":"Kam putuje elektřina?","pct":"{n} %","ct":"{n} ct","clock":"{t}","big.house.month.run":"{m}: zatím spotřeba {k}","big.house.month.end":"{m}: spotřeba {k}","big.house.year.run":"Rok {y}: zatím spotřeba {k}","big.house.year.end":"Rok {y}: spotřeba {k}","big.sum.month.run":"{m}: zatím jednotlivě naměřeno {k}","big.sum.month.end":"{m}: jednotlivě naměřeno {k}","big.sum.year.run":"Rok {y}: zatím jednotlivě naměřeno {k}","big.sum.year.end":"Rok {y}: jednotlivě naměřeno {k}","sub.top":"Nejvyšší spotřeba: {n}, {k}.","sub.top_cost":"Nejvyšší spotřeba: {n}, {k} ({c}).","sub.nohouse":"Spotřeba domu není známa.","sub.since":"Teprve od {d} se měří spotřeba domu.","sub.over":"Jednotlivě měřené spotřebiče dávají dohromady {k}, měření se překrývají.","sub.none":"Nic z toho není měřeno jednotlivě.","sub.part":"Z toho {p} je měřeno jednotlivě.","month":"Měsíc","year":"Rok","year_from":"{y}, začátek: {m}","prev.month":"Předchozí měsíc","prev.year":"Předchozí rok","next.month":"Další měsíc","next.year":"Další rok","h.device":"Spotřebič","h.use":"Spotřeba","h.cost":"Náklady","h.share":"Podíl","h.power":"Ø výkon","rest":"Neměřeno jednotlivě","house.zero":"Spotřeba domu není známa: měřiče sítě a FV nemají v tomto období žádné hodnoty. Proto zde není podíl ani zbytek.","house.miss":"Spotřeba domu není známa: v nastavení energie chybí měřiče sítě a FV. Proto zde není podíl ani zbytek.","house.none":"Spotřeba domu není známa: v tomto období chybí hodnoty měřičů ({n}). Proto zde není podíl ani zbytek.","house.since":"Spotřeba domu se měří teprve od {d} ({k}), spotřebiče už déle. Proto zde není podíl ani zbytek.","over":"Jednotlivě měřené spotřebiče dávají dohromady {a}, dům ale spotřeboval jen {b}. Měření se překrývají: jeden spotřebič je obsažen v jiném. Ve formuláři této karty ho pod něj zařadíte v poli „Započteno v“.","dev1":"1 spotřebič","devn":{"one":"{n} spotřebič","few":"{n} spotřebiče","many":"{n} spotřebiče","other":"{n} spotřebičů"},"novalues":"žádné hodnoty","since":"od {d}","bad":"chybná statistika","bad.1":"Chybná statistika: {l} se nepočítá.","bad.n":"Chybná statistika: {l} se nepočítají.","bad.more1":"{l} a 1 další den","bad.more":{"one":"{l} a {n} další den","few":"{l} a {n} další dny","many":"{l} a {n} dalšího dne","other":"{l} a {n} dalších dní"},"d.year":"Měsíce roku {y}","d.last":"Posledních 12 měsíců","d.unit":"kWh za měsíc","d.max":"kWh za měsíc, nejvíc za {m} ({k})","d.aria":"Spotřeba po měsících","d.bad":"Měsíc s chybnými dny, které se nepočítají","d.since":"Měřeno od {d}; průměrný výkon se počítá od prvního celého dne.","d.open":"Otevřít měřič v Home Assistantu","cmp.none":"V předchozím měsíci ({m}) se ještě neměřilo.","cmp.zero":"Za {m} žádná spotřeba.","cmp.same":"Denně stejně jako za {m} ({a} kWh).","cmp.diff":"Denně {p} ve srovnání s hodnotou za {m} ({a} místo {b} kWh).","foot.price":"Náklady podle dnešní ceny ({p} za kWh).","foot.noprice":"Bez ceny elektřiny nelze zobrazit náklady: {e} nemá žádnou hodnotu.","foot.share":"Podíl = podíl na spotřebě domu, Ø výkon = kWh ÷ hodiny.","foot.power":"Ø výkon = kWh ÷ hodiny.","foot.at":"Stav k {t}","foot.stale":"Aktualizace se nezdařila, stav k {t}.","wait":"Načítání statistiky …","fail.prefs":"Nastavení energie se nepodařilo načíst.","fail.stat":"Statistiku se nepodařilo načíst.","retry":"Zkusit znovu","err.draw":"Chyba při sestavování karty.","empty":"V nastavení energie zatím nejsou žádné jednotlivé spotřebiče.","empty.how":"Zadejte je v „Nastavení → Ovládací panely → Energie → ⋮ → Upravit“ v části „Jednotlivá zařízení“ (v novějších verzích „Jednotlivá elektrická zařízení“), nebo vyberte měřiče energie ve formuláři této karty. Pak zde uvidíte, který spotřebič kolik spotřebuje.","hidden":"Všechny spotřebiče jsou v této kartě skryté.","hidden.how":"Ve formuláři karty je můžete znovu zobrazit.","nostat":"Pro vaše spotřebiče zatím neexistuje žádná statistika.","nostat.how":"Home Assistant ji vytvoří sám: první hodnoty se zde objeví za jednu až dvě hodiny, celé dny od zítřka, srovnání s předchozím měsícem od druhého měsíce.","noclass":"Home Assistant nevytváří statistiku ({l}): chybí správná hodnota state_class (total nebo total_increasing).","fresh.month":"Měsíc právě začal.","fresh.year":"Rok právě začal.","fresh.how":"První hodnoty přijdou asi za hodinu.","err.extra":"extra musí být seznam","err.hide":"hide musí být seznam","ed.found":"Nalezeno: {x}","ed.sec_price":"Cena elektřiny","ed.sec_dev":"Spotřebiče","ed.sec_more":"Vzhled a limity","ed.price_entity":"Cena elektřiny z entity","ed.price_none":"V nastavení energie není žádná cena. Bez ceny karta nezobrazuje náklady","ed.price_number":"Pevná cena elektřiny","ed.price_number_h":"Za kWh, například {x}. Platí místo entity","ed.extra":"Další měřiče energie","ed.extra_h":"Navíc k jednotlivým spotřebičům z ovládacího panelu Energie","ed.extra_none":"V ovládacím panelu Energie nejsou žádné jednotlivé spotřebiče","ed.name":"Název","ed.group":"Skupina","ed.group_h":"Spotřebiče se stejnou skupinou se spojí do jednoho řádku","ed.part_of":"Započteno v","ed.part_of_h":"Měřič vybraného spotřebiče už tento spotřebič zahrnuje. Zobrazí se pak pod ním a nezapočítá se dvakrát","ed.part_none":"žádném jiném spotřebiči","ed.hidden":"Skrýt","ed.title":"Název","ed.title_h":"Není-li vyplněno: {x}","ed.max_day_kwh":"Nejvyšší denní hodnota na spotřebič","ed.max_day_kwh_h":"Dny s vyšší hodnotou se berou jako chyba ve statistice a nepočítají se. Není-li vyplněno: 150 kWh","ed.language":"Jazyk","ed.lang_auto":"podle Home Assistantu"},
  pl: {"card.name":"Na co idzie prąd?","card.desc":"Ranking osobno mierzonych urządzeń za miesiąc lub rok: zużycie, koszty i udział w zużyciu domu. Karta sama znajduje urządzenia.","title":"Na co idzie prąd?","pct":"{n} %","ct":"{n} ct","clock":"{t}","big.house.month.run":"{m}: dotąd zużyto {k}","big.house.month.end":"{m}: zużyto {k}","big.house.year.run":"Rok {y}: dotąd zużyto {k}","big.house.year.end":"Rok {y}: zużyto {k}","big.sum.month.run":"{m}: dotąd zmierzono osobno {k}","big.sum.month.end":"{m}: zmierzono osobno {k}","big.sum.year.run":"Rok {y}: dotąd zmierzono osobno {k}","big.sum.year.end":"Rok {y}: zmierzono osobno {k}","sub.top":"Największy odbiornik: {n}, {k}.","sub.top_cost":"Największy odbiornik: {n}, {k} ({c}).","sub.nohouse":"Zużycie domu nie jest znane.","sub.since":"Zużycie domu jest mierzone dopiero od {d}.","sub.over":"Urządzenia mierzone osobno dają razem {k}, pomiary się nakładają.","sub.none":"Nic z tego nie jest mierzone osobno.","sub.part":"Z tego {p} zmierzono osobno.","month":"Miesiąc","year":"Rok","year_from":"{y}, początek: {m}","prev.month":"Poprzedni miesiąc","prev.year":"Poprzedni rok","next.month":"Następny miesiąc","next.year":"Następny rok","h.device":"Urządzenie","h.use":"Zużycie","h.cost":"Koszty","h.share":"Udział","h.power":"Średnia moc","rest":"Bez osobnego pomiaru","house.zero":"Zużycie domu nie jest znane: liczniki sieci i PV nie mają wartości w tym okresie. Dlatego nie ma udziału ani reszty.","house.miss":"Zużycie domu nie jest znane: w ustawieniach energii brakuje liczników sieci i PV. Dlatego nie ma udziału ani reszty.","house.none":"Zużycie domu nie jest znane: w tym okresie nie ma wartości z: {n}. Dlatego nie ma udziału ani reszty.","house.since":"Zużycie domu jest mierzone dopiero od {d} ({k}), a urządzenia już dłużej. Dlatego nie ma tu udziału ani reszty.","over":"Urządzenia mierzone osobno dają razem {a}, a dom zużył tylko {b}. Pomiary się nakładają: jedno urządzenie jest wliczone w inne. W formularzu tej karty możesz je przypisać do tego drugiego w polu „Wliczone w”.","dev1":"1 urządzenie","devn":{"one":"{n} urządzenie","few":"{n} urządzenia","many":"{n} urządzeń","other":"{n} urządzenia"},"novalues":"brak wartości","since":"od {d}","bad":"błędna statystyka","bad.1":"Błędna statystyka, nie wliczono: {l}.","bad.n":"Błędna statystyka, nie wliczono: {l}.","bad.more1":"{l} i jeszcze 1 dzień","bad.more":{"one":"{l} i jeszcze {n} dzień","few":"{l} i jeszcze {n} dni","many":"{l} i jeszcze {n} dni","other":"{l} i jeszcze {n} dnia"},"d.year":"Miesiące roku {y}","d.last":"Ostatnie 12 miesięcy","d.unit":"kWh na miesiąc","d.max":"kWh na miesiąc, najwięcej: {m} ({k})","d.aria":"Zużycie na miesiąc","d.bad":"Miesiąc z błędnymi dniami, które nie są wliczane","d.since":"Mierzone od {d}. Średnia moc jest liczona od pierwszego pełnego dnia.","d.open":"Otwórz licznik w Home Assistant","cmp.none":"Poprzedni miesiąc ({m}): jeszcze bez pomiaru.","cmp.zero":"Poprzedni miesiąc ({m}): brak zużycia.","cmp.same":"Na dzień tyle samo co w poprzednim miesiącu ({m}, {a} kWh).","cmp.diff":"Na dzień {p} względem poprzedniego miesiąca ({m}): {a} zamiast {b} kWh.","foot.price":"Koszty według dzisiejszej ceny ({p} za kWh).","foot.noprice":"Bez ceny prądu nie ma kosztów: {e} nie podaje wartości.","foot.share":"Udział = udział w zużyciu domu, średnia moc = kWh ÷ godziny.","foot.power":"Średnia moc = kWh ÷ godziny.","foot.at":"Stan na {t}","foot.stale":"Aktualizacja nie powiodła się, stan na {t}.","wait":"Wczytywanie statystyki …","fail.prefs":"Nie udało się wczytać ustawień energii.","fail.stat":"Nie udało się wczytać statystyki.","retry":"Spróbuj ponownie","err.draw":"Błąd podczas budowania karty.","empty":"W ustawieniach energii nie wpisano jeszcze poszczególnych urządzeń.","empty.how":"Wpisz je w „Ustawienia → Panele → Energia → ⋮ → Edytuj” w części „Poszczególne urządzenia” (w nowszych wersjach „Poszczególne urządzenia elektryczne”) albo wybierz liczniki energii w formularzu tej karty. Wtedy zobaczysz tu, ile zużywa każde urządzenie.","hidden":"Wszystkie urządzenia są w tej karcie ukryte.","hidden.how":"W formularzu karty możesz je znowu pokazać.","nostat":"Nie ma jeszcze statystyki dla twoich urządzeń.","nostat.how":"Home Assistant tworzy ją sam: pierwsze wartości pojawią się tu po godzinie lub dwóch, pełne dni od jutra, a porównanie z poprzednim miesiącem od drugiego miesiąca.","noclass":"Home Assistant nie tworzy statystyki dla: {l}. Brakuje odpowiedniego state_class (total lub total_increasing).","fresh.month":"Miesiąc dopiero się zaczął.","fresh.year":"Rok dopiero się zaczął.","fresh.how":"Pierwsze wartości pojawią się za około godzinę.","err.extra":"extra musi być listą","err.hide":"hide musi być listą","ed.found":"Znaleziono: {x}","ed.sec_price":"Cena prądu","ed.sec_dev":"Urządzenia","ed.sec_more":"Wygląd i limity","ed.price_entity":"Cena prądu z encji","ed.price_none":"W ustawieniach energii nie ma ceny. Bez ceny karta nie pokazuje kosztów","ed.price_number":"Stała cena prądu","ed.price_number_h":"Za kWh, na przykład {x}. Obowiązuje zamiast encji","ed.extra":"Dodatkowe liczniki energii","ed.extra_h":"Oprócz poszczególnych urządzeń z panelu Energia","ed.extra_none":"W panelu Energia nie wpisano poszczególnych urządzeń","ed.name":"Nazwa","ed.group":"Grupa","ed.group_h":"Urządzenia z tą samą grupą tworzą jeden wiersz","ed.part_of":"Wliczone w","ed.part_of_h":"Licznik wybranego urządzenia mierzy już także to urządzenie. Jest ono wtedy pokazane pod nim i nie liczy się podwójnie","ed.part_none":"żadne inne urządzenie","ed.hidden":"Ukryj","ed.title":"Tytuł","ed.title_h":"Jeśli puste: {x}","ed.max_day_kwh":"Najwyższa wartość dzienna na urządzenie","ed.max_day_kwh_h":"Dni powyżej tej wartości są uznawane za błąd statystyki i nie są wliczane. Jeśli puste: 150 kWh","ed.language":"Język","ed.lang_auto":"jak w Home Assistant"},
  sl: {"card.name":"Kam gre elektrika?","card.desc":"Lestvica posamično izmerjenih naprav za mesec ali leto: poraba, stroški in delež v porabi hiše. Naprave najde sama.","title":"Kam gre elektrika?","pct":"{n} %","ct":"{n} ct","clock":"{t}","big.house.month.run":"{m}: doslej {k} porabe","big.house.month.end":"{m}: {k} porabe","big.house.year.run":"Leto {y}: doslej {k} porabe","big.house.year.end":"Leto {y}: {k} porabe","big.sum.month.run":"{m}: doslej posamično izmerjeno {k}","big.sum.month.end":"{m}: posamično izmerjeno {k}","big.sum.year.run":"Leto {y}: doslej posamično izmerjeno {k}","big.sum.year.end":"Leto {y}: posamično izmerjeno {k}","sub.top":"Največji porabnik: {n}, {k}.","sub.top_cost":"Največji porabnik: {n}, {k} ({c}).","sub.nohouse":"Poraba hiše ni znana.","sub.since":"Poraba hiše ni izmerjena za celotno obdobje (prvi dan: {d}).","sub.over":"Posamično izmerjene naprave skupaj dosežejo {k}, meritve se prekrivajo.","sub.none":"Nič od tega ni posamično izmerjeno.","sub.part":"Od tega je posamično izmerjeno {p}.","month":"Mesec","year":"Leto","year_from":"{y}, začetek: {m}","prev.month":"Prejšnji mesec","prev.year":"Prejšnje leto","next.month":"Naslednji mesec","next.year":"Naslednje leto","h.device":"Naprava","h.use":"Poraba","h.cost":"Stroški","h.share":"Delež","h.power":"Ø moč","rest":"Ni posamično izmerjeno","house.zero":"Poraba hiše ni znana: števci za omrežje in FE v tem obdobju nimajo vrednosti. Zato ni ne deleža ne ostanka.","house.miss":"Poraba hiše ni znana: v nastavitvah energije manjkajo števci za omrežje in FE. Zato ni ne deleža ne ostanka.","house.none":"Poraba hiše ni znana, v tem obdobju manjkajo vrednosti: {n}. Zato ni ne deleža ne ostanka.","house.since":"Poraba hiše ni izmerjena za celotno obdobje (prvi dan: {d}, skupaj {k}), naprave pa se merijo že dlje. Zato tukaj ni ne deleža ne ostanka.","over":"Posamično izmerjene naprave skupaj dosežejo {a}, hiša pa je porabila samo {b}. Meritve se prekrivajo: ena naprava je zajeta v drugi. V obrazcu te kartice jo lahko v polju „Zajeto v“ uvrstite pod drugo napravo.","dev1":"1 naprava","devn":{"one":"{n} naprava","two":"{n} napravi","few":"{n} naprave","other":"{n} naprav"},"novalues":"ni vrednosti","since":"od {d}","bad":"napačna statistika","bad.1":"Napačna statistika, ni upoštevano: {l}.","bad.n":"Napačna statistika, ni upoštevano: {l}.","bad.more1":"{l} in še 1 dan","bad.more":{"one":"{l} in še {n} dan","two":"{l} in še {n} dneva","few":"{l} in še {n} dnevi","other":"{l} in še {n} dni"},"d.year":"Meseci leta {y}","d.last":"Zadnjih 12 mesecev","d.unit":"kWh na mesec","d.max":"kWh na mesec, največ: {m} ({k})","d.aria":"Poraba po mesecih","d.bad":"Mesec z napačnimi vrednostmi, ti dnevi niso upoštevani","d.since":"Prvi dan meritev: {d} (povprečna moč se računa od prvega celega dne).","d.open":"Odpri števec v Home Assistantu","cmp.none":"Mesec prej ({m}) še ni bilo meritev.","cmp.zero":"Mesec prej ({m}) ni bilo porabe.","cmp.same":"Na dan enako kot mesec prej ({m}): {a} kWh.","cmp.diff":"Na dan {p} glede na mesec prej ({m}): {a} namesto {b} kWh.","foot.price":"Stroški po današnji ceni ({p} na kWh).","foot.noprice":"Brez cene elektrike ni stroškov: {e} nima vrednosti.","foot.share":"Delež = delež v porabi hiše, Ø moč = kWh ÷ ure.","foot.power":"Ø moč = kWh ÷ ure.","foot.at":"Stanje ob {t}","foot.stale":"Posodobitev ni uspela, stanje ob {t}.","wait":"Nalaganje statistike …","fail.prefs":"Nastavitev energije ni bilo mogoče naložiti.","fail.stat":"Statistike ni bilo mogoče naložiti.","retry":"Poskusi znova","err.draw":"Napaka pri izrisu kartice.","empty":"V nastavitvah energije še ni posameznih naprav.","empty.how":"Vpišite jih pod „Nastavitve → Nadzorne plošče → Energija → ⋮ → Uredi“ v razdelek „Posamezne naprave“ (v novejših različicah „Individual electrical devices“) ali v obrazcu te kartice izberite števce energije. Potem bo tukaj prikazano, koliko porabi katera naprava.","hidden":"Vse naprave so v tej kartici skrite.","hidden.how":"V obrazcu kartice jih lahko znova prikažete.","nostat":"Za vaše naprave še ni statistike.","nostat.how":"Home Assistant jo ustvari sam: prve vrednosti bodo tukaj po eni do dveh urah, celi dnevi od jutri naprej, primerjava s prejšnjim mesecem pa od drugega meseca naprej.","noclass":"Home Assistant ne ustvari statistike za: {l}. Manjka ustrezen state_class (total ali total_increasing).","fresh.month":"Mesec se je pravkar začel.","fresh.year":"Leto se je pravkar začelo.","fresh.how":"Prve vrednosti pridejo čez približno eno uro.","err.extra":"extra mora biti seznam","err.hide":"hide mora biti seznam","ed.found":"Najdeno: {x}","ed.sec_price":"Cena elektrike","ed.sec_dev":"Naprave","ed.sec_more":"Videz in meje","ed.price_entity":"Cena elektrike iz entitete","ed.price_none":"V nastavitvah energije ni cene. Brez cene kartica ne prikaže stroškov","ed.price_number":"Stalna cena elektrike","ed.price_number_h":"Na kWh, na primer {x}. Velja namesto entitete","ed.extra":"Dodatni števci energije","ed.extra_h":"Poleg posameznih naprav z nadzorne plošče Energija","ed.extra_none":"Na nadzorni plošči Energija ni posameznih naprav","ed.name":"Ime","ed.group":"Skupina","ed.group_h":"Naprave z isto skupino se združijo v eno vrstico","ed.part_of":"Zajeto v","ed.part_of_h":"Števec izbrane naprave že meri tudi to napravo. Potem je navedena pod njo in se ne šteje dvojno","ed.part_none":"nobeni drugi napravi","ed.hidden":"Skrij","ed.title":"Naslov","ed.title_h":"Brez vnosa: {x}","ed.max_day_kwh":"Najvišja dnevna vrednost na napravo","ed.max_day_kwh_h":"Dnevi nad to vrednostjo veljajo za napako v statistiki in niso upoštevani. Brez vnosa: 150 kWh","ed.language":"Jezik","ed.lang_auto":"kot Home Assistant"},
  hr: {"card.name":"Kamo odlazi struja?","card.desc":"Poredak pojedinačno izmjerenih uređaja po mjesecu ili godini: potrošnja, troškovi i udio u potrošnji kuće. Uređaje pronalazi sama.","title":"Kamo odlazi struja?","pct":"{n} %","ct":"{n} ct","clock":"{t}","big.house.month.run":"{m}: dosad {k} potrošnje","big.house.month.end":"{m}: {k} potrošnje","big.house.year.run":"U {y}. godini dosad {k} potrošnje","big.house.year.end":"U {y}. godini {k} potrošnje","big.sum.month.run":"{m}: dosad pojedinačno izmjereno {k}","big.sum.month.end":"{m}: pojedinačno izmjereno {k}","big.sum.year.run":"U {y}. godini dosad pojedinačno izmjereno {k}","big.sum.year.end":"U {y}. godini pojedinačno izmjereno {k}","sub.top":"Najveći potrošač: {n} ({k}).","sub.top_cost":"Najveći potrošač: {n} ({k}, {c}).","sub.nohouse":"Potrošnja kuće nije poznata.","sub.since":"Tek od {d} mjeri se potrošnja kuće.","sub.over":"Pojedinačno izmjereni uređaji zajedno daju {k}, mjerenja se preklapaju.","sub.none":"Od toga ništa nije pojedinačno izmjereno.","sub.part":"Od toga je {p} pojedinačno izmjereno.","month":"Mjesec","year":"Godina","year_from":"{y}, početak: {m}","prev.month":"Prethodni mjesec","prev.year":"Prethodna godina","next.month":"Sljedeći mjesec","next.year":"Sljedeća godina","h.device":"Uređaj","h.use":"Potrošnja","h.cost":"Troškovi","h.share":"Udio","h.power":"Ø snaga","rest":"Nije pojedinačno izmjereno","house.zero":"Potrošnja kuće nije poznata: brojila za mrežu i FN u ovom razdoblju nemaju vrijednosti. Zato nema ni udjela ni ostatka.","house.miss":"Potrošnja kuće nije poznata: u postavkama energije nedostaju brojila za mrežu i FN. Zato nema ni udjela ni ostatka.","house.none":"Potrošnja kuće nije poznata: u ovom razdoblju nedostaju vrijednosti ({n}). Zato nema ni udjela ni ostatka.","house.since":"Potrošnja kuće mjeri se tek od {d} ({k}), a uređaji već dulje. Zato ovdje nema ni udjela ni ostatka.","over":"Pojedinačno izmjereni uređaji zajedno daju {a}, a kuća je potrošila samo {b}. Mjerenja se preklapaju: jedan je uređaj sadržan u drugom. U obrascu ove kartice možete ga s pomoću polja „Sadržano u” smjestiti ispod tog uređaja.","dev1":"1 uređaj","devn":{"one":"{n} uređaj","few":"{n} uređaja","other":"{n} uređaja"},"novalues":"nema vrijednosti","since":"od {d}","bad":"neispravna statistika","bad.1":"Neispravna statistika: {l} – ne računa se.","bad.n":"Neispravna statistika: {l} – ne računaju se.","bad.more1":"{l} i još 1 dan","bad.more":{"one":"{l} i još {n} dan","few":"{l} i još {n} dana","other":"{l} i još {n} dana"},"d.year":"Mjeseci u {y}. godini","d.last":"Zadnjih 12 mjeseci","d.unit":"kWh mjesečno","d.max":"kWh mjesečno, najviše: {m} ({k})","d.aria":"Potrošnja po mjesecima","d.bad":"Mjesec s neispravnim danima, koji se ne računaju","d.since":"Mjeri se od {d}; prosječna snaga računa se od prvog cijelog dana.","d.open":"Otvori brojilo u Home Assistantu","cmp.none":"U prethodnom mjesecu ({m}) još nije mjereno.","cmp.zero":"U prethodnom mjesecu ({m}) nije bilo potrošnje.","cmp.same":"Po danu jednako kao prethodni mjesec ({m}): {a} kWh.","cmp.diff":"Po danu {p} u odnosu na prethodni mjesec ({m}): {a} umjesto {b} kWh.","foot.price":"Troškovi po današnjoj cijeni ({p} po kWh).","foot.noprice":"Bez cijene struje nema troškova: {e} ne daje vrijednost.","foot.share":"Udio = udio u potrošnji kuće, Ø snaga = kWh ÷ sati.","foot.power":"Ø snaga = kWh ÷ sati.","foot.at":"Stanje u {t}","foot.stale":"Ažuriranje nije uspjelo, stanje u {t}.","wait":"Učitavanje statistike …","fail.prefs":"Postavke energije nije bilo moguće učitati.","fail.stat":"Statistiku nije bilo moguće učitati.","retry":"Pokušaj ponovno","err.draw":"Greška pri prikazu kartice.","empty":"U postavkama energije još nema pojedinačnih uređaja.","empty.how":"Unesite ih pod „Postavke → Nadzorne ploče → Energija → ⋮ → Edit” u odjeljku „Pojedinačni uređaji” (u novijim verzijama „Individual electrical devices”) ili odaberite brojila energije u obrascu ove kartice. Tada će ovdje pisati koliko koji uređaj troši.","hidden":"Svi su uređaji u ovoj kartici sakriveni.","hidden.how":"U obrascu kartice možete ih ponovno prikazati.","nostat":"Za vaše uređaje još nema statistike.","nostat.how":"Home Assistant izrađuje je sam: prve vrijednosti ovdje se pojavljuju nakon jednog do dva sata, cijeli dani od sutra, a usporedba s prethodnim mjesecom od drugog mjeseca.","noclass":"Za {l} Home Assistant ne izrađuje statistiku: nedostaje odgovarajući state_class (total ili total_increasing).","fresh.month":"Mjesec je tek počeo.","fresh.year":"Godina je tek počela.","fresh.how":"Prve vrijednosti stižu za otprilike jedan sat.","err.extra":"extra mora biti popis","err.hide":"hide mora biti popis","ed.found":"Pronađeno: {x}","ed.sec_price":"Cijena struje","ed.sec_dev":"Uređaji","ed.sec_more":"Izgled i granice","ed.price_entity":"Cijena struje iz entiteta","ed.price_none":"U postavkama energije nema cijene. Bez cijene kartica ne prikazuje troškove","ed.price_number":"Fiksna cijena struje","ed.price_number_h":"Po kWh, na primjer {x}. Vrijedi umjesto entiteta","ed.extra":"Dodatna brojila energije","ed.extra_h":"Uz pojedinačne uređaje s nadzorne ploče Energija","ed.extra_none":"Na nadzornoj ploči Energija nema pojedinačnih uređaja","ed.name":"Naziv","ed.group":"Grupa","ed.group_h":"Uređaji s istom grupom spajaju se u jedan redak","ed.part_of":"Sadržano u","ed.part_of_h":"Brojilo tog uređaja već mjeri i ovaj uređaj. Tada je naveden ispod njega i ne računa se dvaput","ed.part_none":"ni u jednom drugom uređaju","ed.hidden":"Sakrij","ed.title":"Naslov","ed.title_h":"Ako je prazno: {x}","ed.max_day_kwh":"Najviša dnevna vrijednost po uređaju","ed.max_day_kwh_h":"Dani iznad toga smatraju se greškom u statistici i ne računaju se. Ako je prazno: 150 kWh","ed.language":"Jezik","ed.lang_auto":"kao Home Assistant"},
  sk: {"card.name":"Kam ide elektrina?","card.desc":"Rebríček samostatne meraných spotrebičov za mesiac alebo rok: spotreba, náklady a podiel na spotrebe domu. Spotrebiče si nájde sama.","title":"Kam ide elektrina?","pct":"{n} %","ct":"{n} ct","clock":"{t}","big.house.month.run":"{m}: zatiaľ spotreba {k}","big.house.month.end":"{m}: spotreba {k}","big.house.year.run":"Rok {y}: zatiaľ spotreba {k}","big.house.year.end":"Rok {y}: spotreba {k}","big.sum.month.run":"{m}: zatiaľ samostatne namerané {k}","big.sum.month.end":"{m}: samostatne namerané {k}","big.sum.year.run":"Rok {y}: zatiaľ samostatne namerané {k}","big.sum.year.end":"Rok {y}: samostatne namerané {k}","sub.top":"Najväčšia spotreba: {n} ({k}).","sub.top_cost":"Najväčšia spotreba: {n} ({k}, {c}).","sub.nohouse":"Spotreba domu nie je známa.","sub.since":"Až od {d} sa meria spotreba domu.","sub.over":"Samostatne merané spotrebiče majú spolu {k}, merania sa prekrývajú.","sub.none":"Nič z toho nie je merané samostatne.","sub.part":"Z toho samostatne merané: {p}.","month":"Mesiac","year":"Rok","year_from":"{y} od mesiaca {m}","prev.month":"Predchádzajúci mesiac","prev.year":"Predchádzajúci rok","next.month":"Nasledujúci mesiac","next.year":"Nasledujúci rok","h.device":"Spotrebič","h.use":"Spotreba","h.cost":"Náklady","h.share":"Podiel","h.power":"Ø výkon","rest":"Nemerané samostatne","house.zero":"Spotreba domu nie je známa: merače pre sieť a FV nemajú v tomto období žiadne hodnoty. Preto tu nie je podiel ani zvyšok.","house.miss":"Spotreba domu nie je známa: v nastaveniach energie chýbajú merače pre sieť a FV. Preto tu nie je podiel ani zvyšok.","house.none":"Spotreba domu nie je známa: v tomto období chýbajú hodnoty ({n}). Preto tu nie je podiel ani zvyšok.","house.since":"Spotreba domu sa meria až od {d} ({k}), spotrebiče už dlhšie. Preto tu nie je podiel ani zvyšok.","over":"Samostatne merané spotrebiče majú spolu {a}, dom však spotreboval len {b}. Merania sa prekrývajú: jeden spotrebič je zahrnutý v inom. Vo formulári tejto karty ho v poli „Zahrnutý v“ môžete zaradiť pod spotrebič, ktorý ho zahŕňa.","dev1":"1 spotrebič","devn":{"one":"{n} spotrebič","few":"{n} spotrebiče","many":"{n} spotrebiča","other":"{n} spotrebičov"},"novalues":"žiadne hodnoty","since":"od {d}","bad":"chybná štatistika","bad.1":"Chybná štatistika: {l} sa nezapočítava.","bad.n":"Chybná štatistika: {l} sa nezapočítavajú.","bad.more1":"{l} a ešte 1 deň","bad.more":{"one":"{l} a ešte {n} deň","few":"{l} a ešte {n} dni","many":"{l} a ešte {n} dňa","other":"{l} a ešte {n} dní"},"d.year":"Mesiace roku {y}","d.last":"Posledných 12 mesiacov","d.unit":"kWh za mesiac","d.max":"kWh za mesiac, najviac: {m} ({k})","d.aria":"Spotreba po mesiacoch","d.bad":"Mesiac s chybnými dňami, ktoré sa nezapočítavajú","d.since":"Merané od {d}; priemerný výkon sa počíta od prvého celého dňa.","d.open":"Otvoriť merač v Home Assistante","cmp.none":"V mesiaci {m} sa ešte nemeralo.","cmp.zero":"V mesiaci {m} žiadna spotreba.","cmp.same":"Za deň rovnako veľa ako v mesiaci {m} ({a} kWh).","cmp.diff":"Za deň {p} oproti mesiacu {m} ({a} namiesto {b} kWh).","foot.price":"Náklady pri dnešnej cene ({p} za kWh).","foot.noprice":"Bez ceny elektriny sa náklady nedajú vypočítať: {e} neposkytuje žiadnu hodnotu.","foot.share":"Podiel = podiel na spotrebe domu, Ø výkon = kWh ÷ hodiny.","foot.power":"Ø výkon = kWh ÷ hodiny.","foot.at":"Stav o {t}","foot.stale":"Aktualizácia zlyhala, stav o {t}.","wait":"Načítava sa štatistika …","fail.prefs":"Nastavenia energie sa nepodarilo načítať.","fail.stat":"Štatistiku sa nepodarilo načítať.","retry":"Skúsiť znova","err.draw":"Chyba pri zobrazení karty.","empty":"V nastaveniach energie zatiaľ nie sú žiadne jednotlivé zariadenia.","empty.how":"Pridajte ich v časti „Nastavenia → Panely → Energie → ⋮ → Upraviť“ do sekcie „Jednotlivé zariadenia“ (v novších verziách „Jednotlivé elektrické zariadenia“) alebo vyberte merače energie vo formulári tejto karty. Potom tu uvidíte, koľko ktorý spotrebič spotrebuje.","hidden":"Všetky spotrebiče sú na tejto karte skryté.","hidden.how":"Vo formulári karty ich môžete znova zobraziť.","nostat":"Pre vaše spotrebiče zatiaľ neexistuje štatistika.","nostat.how":"Home Assistant ju vytvorí sám: prvé hodnoty tu budú po jednej až dvoch hodinách, celé dni od zajtra, porovnanie s predchádzajúcim mesiacom od druhého mesiaca.","noclass":"Home Assistant nevytvára štatistiku pre: {l}. Chýba vhodná state_class (total alebo total_increasing).","fresh.month":"Mesiac sa práve začal.","fresh.year":"Rok sa práve začal.","fresh.how":"Prvé hodnoty prídu asi o hodinu.","err.extra":"extra musí byť zoznam","err.hide":"hide musí byť zoznam","ed.found":"Nájdené: {x}","ed.sec_price":"Cena elektriny","ed.sec_dev":"Spotrebiče","ed.sec_more":"Vzhľad a hranice","ed.price_entity":"Cena elektriny z entity","ed.price_none":"V nastaveniach energie nie je zadaná cena. Bez ceny karta nezobrazuje náklady","ed.price_number":"Pevná cena elektriny","ed.price_number_h":"Za kWh, napríklad {x}. Platí namiesto entity","ed.extra":"Ďalšie merače energie","ed.extra_h":"Navyše k jednotlivým zariadeniam z energetického panela","ed.extra_none":"V energetickom paneli nie sú žiadne jednotlivé zariadenia","ed.name":"Názov","ed.group":"Skupina","ed.group_h":"Spotrebiče s rovnakou skupinou sa zlúčia do jedného riadka","ed.part_of":"Zahrnutý v","ed.part_of_h":"Merač vybraného spotrebiča už meria aj tento. Tento sa potom zobrazí pod ním a nezapočíta sa dvakrát","ed.part_none":"žiadny iný spotrebič","ed.hidden":"Skryť","ed.title":"Názov","ed.title_h":"Ak nič nezadáte: {x}","ed.max_day_kwh":"Najvyššia denná hodnota na spotrebič","ed.max_day_kwh_h":"Dni s vyššou hodnotou sa považujú za chybu v štatistike a nezapočítavajú sa. Ak nič nezadáte: 150 kWh","ed.language":"Jazyk","ed.lang_auto":"ako Home Assistant"},
  nl: {"card.name":"Waar gaat de stroom heen?","card.desc":"Ranglijst van de afzonderlijk gemeten apparaten per maand of jaar: verbruik, kosten en aandeel in het huisverbruik. Vindt de apparaten zelf.","title":"Waar gaat de stroom heen?","pct":"{n} %","ct":"{n} ct","clock":"{t}","big.house.month.run":"In {m} tot nu toe {k} verbruik","big.house.month.end":"In {m} was het verbruik {k}","big.house.year.run":"In {y} tot nu toe {k} verbruik","big.house.year.end":"In {y} was het verbruik {k}","big.sum.month.run":"In {m} tot nu toe {k} afzonderlijk gemeten","big.sum.month.end":"In {m} {k} afzonderlijk gemeten","big.sum.year.run":"In {y} tot nu toe {k} afzonderlijk gemeten","big.sum.year.end":"In {y} {k} afzonderlijk gemeten","sub.top":"Grootste verbruiker: {n} met {k}.","sub.top_cost":"Grootste verbruiker: {n} met {k} ({c}).","sub.nohouse":"Het huisverbruik is niet bekend.","sub.since":"Het huisverbruik wordt pas sinds {d} gemeten.","sub.over":"De afzonderlijk gemeten apparaten komen samen uit op {k}, de metingen overlappen elkaar.","sub.none":"Daarvan is niets afzonderlijk gemeten.","sub.part":"Daarvan is {p} afzonderlijk gemeten.","month":"Maand","year":"Jaar","year_from":"{y} vanaf {m}","prev.month":"Vorige maand","prev.year":"Vorig jaar","next.month":"Volgende maand","next.year":"Volgend jaar","h.device":"Apparaat","h.use":"Verbruik","h.cost":"Kosten","h.share":"Aandeel","h.power":"Gem. vermogen","rest":"Niet afzonderlijk gemeten","house.zero":"Het huisverbruik is niet bekend: de meters voor net en PV hebben in deze periode geen waarden. Daarom is er geen aandeel en geen rest.","house.miss":"Het huisverbruik is niet bekend: in de energie-instellingen ontbreken de meters voor net en PV. Daarom is er geen aandeel en geen rest.","house.none":"Het huisverbruik is niet bekend: van {n} zijn er in deze periode geen waarden. Daarom is er geen aandeel en geen rest.","house.since":"Het huisverbruik wordt pas sinds {d} gemeten ({k}), de apparaten al langer. Daarom is er hier geen aandeel en geen rest.","over":"De afzonderlijk gemeten apparaten komen samen uit op {a}, maar het huis heeft slechts {b} verbruikt. De metingen overlappen elkaar: één apparaat zit in een ander. In het formulier van deze kaart kun je het bij “Zit in” onder dat andere apparaat plaatsen.","dev1":"1 apparaat","devn":{"one":"{n} apparaat","other":"{n} apparaten"},"novalues":"geen waarden","since":"sinds {d}","bad":"foutieve statistiek","bad.1":"Foutieve statistiek: {l} telt niet mee.","bad.n":"Foutieve statistiek: {l} tellen niet mee.","bad.more1":"{l} en nog 1 dag","bad.more":{"one":"{l} en nog {n} dag","other":"{l} en nog {n} dagen"},"d.year":"Maanden van {y}","d.last":"Laatste 12 maanden","d.unit":"kWh per maand","d.max":"kWh per maand, het meest in {m} ({k})","d.aria":"Verbruik per maand","d.bad":"Maand met foutieve dagen, die niet meetellen","d.since":"Gemeten sinds {d}; het gemiddelde vermogen telt vanaf de eerste volledige dag.","d.open":"Meter openen in Home Assistant","cmp.none":"In {m} nog niet gemeten.","cmp.zero":"In {m} geen verbruik.","cmp.same":"Per dag evenveel als in {m} ({a} kWh).","cmp.diff":"Per dag {p} vergeleken met {m} ({a} in plaats van {b} kWh).","foot.price":"Kosten tegen de prijs van vandaag ({p} per kWh).","foot.noprice":"Zonder stroomprijs geen kosten: {e} levert geen waarde.","foot.share":"Aandeel = aandeel in het huisverbruik, gem. vermogen = kWh ÷ uren.","foot.power":"Gem. vermogen = kWh ÷ uren.","foot.at":"Stand van {t}","foot.stale":"Bijwerken is niet gelukt, stand van {t}.","wait":"Statistieken worden geladen …","fail.prefs":"De energie-instellingen konden niet worden geladen.","fail.stat":"De statistieken konden niet worden geladen.","retry":"Opnieuw proberen","err.draw":"Fout bij het opbouwen van de kaart.","empty":"In de energie-instellingen staan nog geen individuele apparaten.","empty.how":"Voeg ze toe onder “Instellingen → Dashboards → Energie → ⋮ → Wijzig” bij “Individuele apparaten” (in nieuwere versies “Individuele elektrische apparaten”), of kies energiemeters in het formulier van deze kaart. Dan staat hier welk apparaat hoeveel verbruikt.","hidden":"Alle apparaten zijn in deze kaart verborgen.","hidden.how":"In het formulier van de kaart kun je ze weer tonen.","nostat":"Voor je apparaten zijn er nog geen statistieken.","nostat.how":"Home Assistant maakt ze vanzelf aan: de eerste waarden staan hier na één tot twee uur, volledige dagen vanaf morgen, de vergelijking met de vorige maand vanaf de tweede maand.","noclass":"Voor {l} maakt Home Assistant geen statistieken aan: de juiste state_class ontbreekt (total of total_increasing).","fresh.month":"De maand is net begonnen.","fresh.year":"Het jaar is net begonnen.","fresh.how":"De eerste waarden komen over ongeveer een uur.","err.extra":"extra moet een lijst zijn","err.hide":"hide moet een lijst zijn","ed.found":"Gevonden: {x}","ed.sec_price":"Stroomprijs","ed.sec_dev":"Apparaten","ed.sec_more":"Uiterlijk en grenzen","ed.price_entity":"Stroomprijs uit een entiteit","ed.price_none":"In de energie-instellingen staat geen prijs. Zonder prijs toont de kaart geen kosten","ed.price_number":"Vaste stroomprijs","ed.price_number_h":"Per kWh, bijvoorbeeld {x}. Geldt in plaats van de entiteit","ed.extra":"Meer energiemeters","ed.extra_h":"Aanvullend op de individuele apparaten uit het energiedashboard","ed.extra_none":"In het energiedashboard staan geen individuele apparaten","ed.name":"Naam","ed.group":"Groep","ed.group_h":"Apparaten met dezelfde groep worden één rij","ed.part_of":"Zit in","ed.part_of_h":"De meter van dat apparaat meet dit apparaat al mee. Het staat er dan onder en telt niet dubbel","ed.part_none":"geen ander apparaat","ed.hidden":"Verbergen","ed.title":"Titel","ed.title_h":"Indien leeg: {x}","ed.max_day_kwh":"Hoogste dagwaarde per apparaat","ed.max_day_kwh_h":"Dagen erboven gelden als fout in de statistieken en tellen niet mee. Indien leeg: 150 kWh","ed.language":"Taal","ed.lang_auto":"zoals Home Assistant"},
};
// I18N-END
Object.assign(VB_T, VB_I18N);
const vbSprache = (hass, cfg) => {
  let l = (cfg && cfg.language && cfg.language !== "auto" && cfg.language) || (hass && ((hass.locale && hass.locale.language) || hass.language));
  if (!l) { try { l = JSON.parse(localStorage.getItem("selectedLanguage") || "null"); } catch (e) { l = null; } l = l || (typeof navigator !== "undefined" && navigator.language) || "en"; }
  const g = String(l).toLowerCase().split(/\W/)[0]; // „pt-BR“ → pt
  return /^qps/.test(l) ? "qps" : Object.prototype.hasOwnProperty.call(VB_T, g) ? g : "en";
};
// Fehlt ein Text in einer Sprache, steht er auf Englisch da.
// "qps" (nur Prüfung): jeder übersetzte Text steht in ⟦…⟧ – was ohne Klammern erscheint, ist nicht übersetzt
const vbText = (l, k, v) => {
  const D = VB_T[l] || VB_T.en, eigen = D[k] != null;
  let t = eigen ? D[k] : VB_T.en[k] != null ? VB_T.en[k] : k;
  if (typeof t === "object") { // Mehrzahl { one, few, many, other }: die Form zu {n} in der Sprache, aus der der Text kommt
    const s = eigen && l !== "qps" ? l : "en"; let f = "other";
    try { f = new Intl.PluralRules(s).select(Number((v || {}).n)); } catch (e) { /* alter Browser */ }
    t = t[f] != null ? t[f] : t.other;
  }
  const x = t.replace(/\{(\w+)\}/g, (m, n) => (v && v[n] != null ? v[n] : m));
  return l === "qps" ? `⟦${x}⟧` : x;
};

/* ---------- Hilfen ---------- */
// Satzanfang groß: In vielen Sprachen beginnt ein Monat klein („juin“), ein Satz mit ihm nicht
const vbGross = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const vbEsc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const vbClamp = (v, a, b) => Math.max(a, Math.min(b, v));
const vbObj = (x) => !!x && typeof x === "object" && !Array.isArray(x);
const vbKlein = (s) => String(s == null ? "" : s).trim().toLowerCase();
// Zahl aus Zahl oder Text („0,25“ und „0.25“), sonst null
const vbZahl = (x) => { if (typeof x === "number") return isFinite(x) ? x : null; const s = typeof x === "string" ? x.trim().replace(",", ".") : ""; return s && isFinite(+s) ? +s : null; };

/* ---------- Anzeige von Zahlen, Geld und Datum ----------
 * o = { l: Sprache der Texte, lang: Sprache der Zahlen (hass.locale), dat: Sprache der Monatsnamen, cur: Währung }. Monate und
 * Tage stehen immer in der Sprache der Texte; in Österreich heißt der erste Monat Jänner. */
function vbAnzeige(hass, cfg) {
  const l = vbSprache(hass, cfg), t = l === "qps" ? "en" : l, C = (hass && hass.config) || {};
  const lang = (hass && ((hass.locale && hass.locale.language) || hass.language)) || t;
  const gleich = String(lang).toLowerCase().split(/\W/)[0] === t;
  return { l, lang, dat: l === "de" ? (C.country === "AT" ? "de-AT" : "de") : gleich ? lang : t, cur: C.currency || "EUR" };
}
const vbN = (v, d, o) => (v == null || !isFinite(v) ? "–" : (Math.abs(v) < 0.5 / 10 ** d ? 0 : v).toLocaleString(o.lang, { minimumFractionDigits: d, maximumFractionDigits: d }).replace("-", "−"));
const vbKwh = (v, o) => (v == null ? "–" : `${vbN(v, Math.abs(v) < 0.05 || Math.abs(v) >= 99.95 ? 0 : 1, o)}\u00a0kWh`);
const vbWatt = (v, o) => (v == null ? "–" : `${vbN(v, v < 0.05 || v >= 9.95 ? 0 : 1, o)}\u00a0W`);
const vbPct = (f, o) => (f == null ? "–" : vbText(o.l, "pct", { n: vbN(f * 100, f * 100 < 0.05 || f * 100 >= 9.95 ? 0 : 1, o) }));
const VB_NF = new Map();
function vbGeld(v, o, stellen) {
  if (v == null || !isFinite(v)) return "–";
  const k = `${o.lang}|${o.cur}|${stellen || ""}`;
  if (!VB_NF.has(k)) { let f = null; try { f = new Intl.NumberFormat(o.lang, { style: "currency", currency: o.cur, ...(stellen ? { maximumFractionDigits: stellen } : {}) }); } catch (e) { /* unbekannte Währung */ } VB_NF.set(k, f); }
  const f = VB_NF.get(k); return f ? f.format(v).replace("-", "−") : `${vbN(v, stellen || 2, o)}\u00a0${o.cur}`;
}
// Preis je kWh: bei Euro in Cent, sonst in der Währung mit bis zu vier Stellen
const vbJeKwh = (p, o) => (o.cur === "EUR" ? vbText(o.l, "ct", { n: vbN(p * 100, 2, o) }) : vbGeld(p, o, 4));
const VB_MF = new Map();
function vbMonat(m, o, kurz) {
  const k = `${o.dat}|${!!kurz}`;
  // kurz mit Tag formatiert: „März“ und „Juni“ statt „Mär“ und „Jun“; der Punkt der Abkürzung fällt weg. In anderen Sprachen
  // ohne Tag: Neben einem Tag steht der Monat dort im Genitiv („czerwca“) oder als Zahl
  const art = kurz ? { month: "short", ...(/^(de|en)\b/i.test(o.dat) ? { day: "numeric" } : {}) } : { month: "long" };
  if (!VB_MF.has(k)) {
    const f = new Intl.DateTimeFormat(o.dat, { ...art, timeZone: "UTC" });
    const m = (i) => f.formatToParts(new Date(Date.UTC(2026, i, 15)));
    VB_MF.set(k, [...Array(12).keys()].map((i) => m(i).find((p) => p.type === "month").value.replace(/\.$/, "")));
  }
  return VB_MF.get(k)[((m % 12) + 12) % 12];
}
const vbTag = (ms, tz, o) => { const p = vbParts(ms, tz); return o.l === "de" ? `${p.d}.${p.m + 1}.` : new Date(Date.UTC(p.y, p.m, p.d)).toLocaleDateString(o.dat, { month: "short", day: "numeric", timeZone: "UTC" }); };

/* ---------- Rechnen: ohne DOM, geprüft von tests/haus_verbraucher_test.mjs ---------- */
const VB_NOISE = 0.01; // kWh: kleinere negative Tageswerte sind Rundung des Zählers, kein Rücksprung
const VB_H = 36e5;

/* Ortszeit des Hauses: Zeitstempel → Kalenderangaben in der Zeitzone tz (leer = Zeitzone des Geräts) */
const VB_TZF = {};
function vbParts(ms, tz) {
  const k = tz || "";
  if (!VB_TZF[k]) {
    const o = { year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23" };
    try { VB_TZF[k] = new Intl.DateTimeFormat("en-CA", tz ? { ...o, timeZone: tz } : o); } catch (e) { VB_TZF[k] = new Intl.DateTimeFormat("en-CA", o); }
  }
  const p = {}; for (const x of VB_TZF[k].formatToParts(new Date(ms))) p[x.type] = +x.value;
  return { y: p.year, m: p.month - 1, d: p.day, h: p.hour % 24, mi: p.minute, s: p.second };
}
/* Monate laufen als eine Zahl durch: Jahr × 12 + Monat (0–11) */
const vbKey = (ms, tz) => { const p = vbParts(ms, tz); return p.y * 12 + p.m; };
/* Mitternacht am Monatsersten in Ortszeit, als Zeitstempel. Die Statistik zählt ihre Tage und Monate in dieser Zeitzone. */
const VB_MS = new Map();
function vbMonthStart(k, tz) {
  const key = `${tz || ""}|${k}`; let t = VB_MS.get(key);
  if (t == null) {
    const want = Date.UTC(Math.floor(k / 12), k % 12, 1); t = want;
    for (let i = 0; i < 4; i++) { const p = vbParts(t, tz), d = want - Date.UTC(p.y, p.m, p.d, p.h, p.mi, p.s); if (!d) break; t += d; }
    VB_MS.set(key, t);
  }
  return t;
}
/* Zeitraum: der Monat k oder sein Kalenderjahr (dann frühestens ab dem Monat first). upto = so weit reicht die Statistik:
   im laufenden Zeitraum bis zur letzten vollen Stunde. hours = Stunden von from bis upto (echte Stunden, auch bei Zeitumstellung). */
function vbPeriod(k, mode, tz, now, first) {
  const yr = mode === "year", y = Math.floor(k / 12), a = yr ? Math.max(y * 12, first == null ? 0 : first) : k, z = yr ? y * 12 + 12 : k + 1;
  const from = vbMonthStart(a, tz), to = vbMonthStart(z, tz), running = now < to, upto = running ? Math.max(from, Math.floor(now / VB_H) * VB_H) : to;
  return { mode: yr ? "year" : "month", k, y, a, z, tz, from, to, running, upto, hours: (upto - from) / VB_H };
}

/* Zähler des Hauses aus den Energie-Einstellungen: Netz in alter und neuer Schreibweise, Akku in Summe oder (ab HA 2026.12) je Richtung.
   Die Richtungen sind vom Akku aus benannt: „from_grid“ und „from_solar“ laden ihn. home = Zähler für das ganze Haus; er zählt nur,
   wenn Netz und PV fehlen, sonst gilt die Rechnung wie im Energie-Dashboard. */
const vbQuellen = (prefs) => ((prefs && Array.isArray(prefs.energy_sources) && prefs.energy_sources) || []).filter(vbObj);
function vbSources(prefs) {
  const s = { pv: [], imp: [], exp: [], dis: [], chg: [], home: [] }, add = (l, id) => { if (id && !l.includes(id)) l.push(id); };
  for (const e of vbQuellen(prefs)) {
    if (e.type === "grid") { add(s.imp, e.stat_energy_from); add(s.exp, e.stat_energy_to); for (const f of e.flow_from || []) add(s.imp, f.stat_energy_from); for (const f of e.flow_to || []) add(s.exp, f.stat_energy_to); }
    else if (e.type === "solar") add(s.pv, e.stat_energy_from);
    else if (e.type === "battery") { for (const k of ["from", "to_home", "to_grid"]) add(s.dis, e[`stat_energy_${k}`]); for (const k of ["to", "from_grid", "from_solar"]) add(s.chg, e[`stat_energy_${k}`]); }
    else if (e.type === "home") add(s.home, e.stat_energy_to);
  }
  if (s.imp.length || s.pv.length) s.home = [];
  s.ids = [...new Set([...s.pv, ...s.imp, ...s.exp, ...s.dis, ...s.chg, ...s.home])];
  return s;
}
/* Woher der Strompreis kommt: eigene Angabe, sonst der erste Preis beim Netzbezug. { wert } oder { entity }, null = kein Preis */
function vbPreisQuelle(cfg, prefs) {
  const c = cfg || {};
  for (const x of [c.price, c.price_entity]) { const n = vbZahl(x); if (n != null) return { wert: n, eigen: true }; if (typeof x === "string" && x.trim()) return { entity: x.trim(), eigen: true }; }
  for (const e of vbQuellen(prefs)) if (e.type === "grid") for (const f of [e, ...(e.flow_from || [])]) {
    if (f.entity_energy_price) return { entity: f.entity_energy_price };
    const n = vbZahl(f.number_energy_price); if (n != null) return { wert: n };
  }
  return null;
}
/* Zustand einer Preis-Entität → Währung je kWh. Beachtet Cent (und Pence, Öre, …) sowie Wh und MWh in der Einheit */
function vbPreisWert(s) {
  const v = s && !["unavailable", "unknown", ""].includes(String(s.state)) ? parseFloat(s.state) : NaN; if (!isFinite(v)) return null;
  const [w, e = ""] = String((s.attributes && s.attributes.unit_of_measurement) || "").trim().split(/\s*(?:\/|\bper\b|\bpro\b|\bje\b)\s*/i);
  return v * (/^MWh/i.test(e) ? 1e-3 : /^Wh/i.test(e) ? 1e3 : 1) * (/^(€|eur|euro)?\s*(ct|cts|c|¢|cents?|p|pence|øre|öre|ore|rp|rappen|gr)\.?$/i.test(w) ? 0.01 : 1);
}

/* Geräte wie eingetragen: Energie-Einstellungen, ergänzt und überschrieben durch `extra`, noch mit den ausgeblendeten */
function vbRoh(prefs, cfg, nameOf) {
  const by = new Map(), c = cfg || {}, D = prefs && Array.isArray(prefs.device_consumption) ? prefs.device_consumption : [];
  for (const d of D) if (d && d.stat_consumption && !by.has(d.stat_consumption)) by.set(d.stat_consumption, { id: d.stat_consumption, name: d.name || "", of: d.included_in_stat || "", group: "", energie: true });
  for (const x of Array.isArray(c.extra) ? c.extra : []) {
    const e = typeof x === "string" ? { stat: x } : x || {}, id = e.stat || e.entity; if (!id) continue;
    const o = by.get(id) || { id, name: "", of: "", group: "" };
    if (e.name) o.name = String(e.name);
    if (e.part_of != null) o.of = String(e.part_of).trim();
    if (e.group != null) o.group = String(e.group).trim();
    by.set(id, o);
  }
  return [...by.values()].map((o) => ({ ...o, name: o.name || (nameOf && nameOf(o.id)) || o.id }));
}
const vbFind = (l, ref) => (ref ? l.find((o) => o.id === ref || vbKlein(o.name) === vbKlein(ref)) : undefined);
const vbHide = (cfg) => new Set((cfg && Array.isArray(cfg.hide) ? cfg.hide : []).map(vbKlein));
/* Geräteliste ohne `hide`. nameOf(id) liefert den Namen aus HA. parent = Elterngerät (included_in_stat oder part_of; Name oder
   Zähler, immer das oberste), group = Gruppe (nur ohne Elterngerät) */
function vbDevices(prefs, cfg, nameOf) {
  const hide = vbHide(cfg), l = vbRoh(prefs, cfg, nameOf).filter((o) => !hide.has(vbKlein(o.id)) && !hide.has(vbKlein(o.name)));
  // oberstes Elterngerät; ein Kreis (A in B, B in A) ergibt keines
  const top = (o) => { const seen = new Set([o]); let p = vbFind(l, o.of); while (p && !seen.has(p)) { seen.add(p); const q = vbFind(l, p.of); if (!q) return p; p = q; } return null; };
  return l.map((o) => { const p = top(o); return { id: o.id, name: o.name, parent: p ? p.id : null, group: p ? "" : o.group }; });
}

/* alle Zähler, deren Statistik die Karte braucht */
const vbIds = (devices, src) => [...new Set([...devices.map((d) => d.id), ...src.ids])];

/* Tageswerte bereinigen: negative Tage und Tage über maxDay zählen als 0 und werden gemerkt (maxDay 0 = keine Obergrenze). Zeilen ohne
   Änderung (null) sind keine Werte: So antwortet HA bei Sensoren, für die es keine Summe führt. */
const vbWert = (r) => !!r && r.change != null;
function vbClean(rows, maxDay) {
  const out = { rows: [], bad: [] }, max = maxDay > 0 ? maxDay : Infinity;
  for (const r of rows || []) {
    if (!vbWert(r)) continue;
    const t = +new Date(r.start), c = Number(r.change); let v = isFinite(c) ? c : 0;
    if (!isFinite(t)) continue;
    if (v < -VB_NOISE || v > max) { out.bad.push({ t, v }); v = 0; } else if (v < 0) v = 0;
    out.rows.push([t, v]);
  }
  out.rows.sort((a, b) => a[0] - b[0]);
  return out;
}
/* neu geladene Tageszeilen des Fensters [a, z) in den Bestand einsetzen; alte Zeilen des Fensters fallen weg */
function vbMerge(raw, S, ids, a, z) {
  for (const id of ids) {
    const m = new Map();
    for (const r of raw[id] || []) if (r.start < a || r.start >= z) m.set(r.start, r);
    for (const r of (S && S[id]) || []) { const t = +new Date(r.start); if (isFinite(t)) m.set(t, { start: t, change: r.change }); }
    raw[id] = [...m.values()].sort((x, y) => x.start - y.start);
  }
  return raw;
}
/* ältester Monat mit Daten aus dem Monatsabruf, höchstens back Monate zurück. kData = ab diesem Monat kann es Tageswerte geben */
function vbOldest(M, ids, tz, kNow, back = 24) {
  let t = Infinity;
  for (const id of ids) { const r = (M && M[id]) || []; if (r.length) t = Math.min(t, +new Date(r[0].start)); }
  const cap = kNow - back, k = isFinite(t) ? vbKey(t + 12 * VB_H, tz) : kNow, kMin = vbClamp(k, cap, kNow);
  return { kMin, kData: k <= cap ? cap - 11 : kMin };
}

/* Summe eines oder mehrerer Zähler im Zeitraum P. n = Tage mit Werten, bad = ausgelassene Tage.
   watt = Durchschnittsleistung = kWh ÷ Stunden. Beginnt die Statistik eines Zählers erst im Zeitraum (since), ist sein erster Tag
   angebrochen: Die Leistung zählt dann ab dem zweiten Tag mit Werten, vorher gibt es keine. */
function vbEntry(ids, C, P) {
  const e = { kwh: 0, watt: null, n: 0, since: null, bad: [] };
  for (const id of ids) {
    const c = C[id]; if (!c) continue;
    let kwh = 0, n = 0, first = null, v1 = 0, next = null;
    for (const [t, v] of c.rows) { if (t < P.from) continue; if (t >= P.to) break; if (first == null) { first = t; v1 = v; } else if (next == null) next = t; kwh += v; n++; }
    for (const b of c.bad) if (b.t >= P.from && b.t < P.to) e.bad.push({ id, t: b.t, v: b.v });
    if (!n) continue;
    const late = first - P.from > 20 * VB_H, h = late ? (next == null ? 0 : (P.upto - next) / VB_H) : (P.upto - P.from) / VB_H;
    e.kwh += kwh; e.n += n;
    if (h >= 1) e.watt = (e.watt || 0) + ((late ? kwh - v1 : kwh) / h) * 1000;
    if (late && ids.length === 1) e.since = first;
  }
  return e;
}
/* Hausverbrauch = PV + Netzbezug + Akku entladen − Einspeisung − Akku geladen, nie kleiner als 0; ohne Netz und PV der Zähler für das
   ganze Haus. Ohne Werte vom Netzbezug (ohne Netz: von der PV) ist er nicht bekannt: kwh = null. Beginnt dieser Zähler erst im
   Zeitraum, zählt alles ab diesem Tag (since). */
function vbHouse(src, C, P) {
  const haupt = src.imp.length ? src.imp : src.pv.length ? src.pv : src.home, erst = Math.min(...haupt.map((id) => (C[id] && C[id].rows.length ? C[id].rows[0][0] : Infinity)));
  const since = erst - P.from > 20 * VB_H && erst < P.to ? erst : null, Q = since ? { ...P, from: since } : P, known = vbEntry(haupt, C, Q).n > 0;
  const [pv, imp, exp, dis, chg, home] = [src.pv, src.imp, src.exp, src.dis, src.chg, src.home].map((ids) => vbEntry(ids, C, Q).kwh);
  return { pv, imp, exp, dis, chg, known, since, kwh: known ? Math.max(0, src.home.length ? home : pv + imp + dis - exp - chg) : null };
}
/* Rangliste eines Zeitraums, absteigend nach kWh. house = Hausverbrauch in kWh oder null, price = Preis je kWh oder null.
   Kinder (parent) stehen unter ihrem Elterngerät und zählen nicht zur Summe. Hat das Elterngerät im Zeitraum keine Werte, stehen sie für sich.
   rest = nicht einzeln gemessen (nie negativ); over > 0: die Geräte kommen zusammen auf mehr als den Hausverbrauch.
   since = erst ab diesem Tag ist der Hausverbrauch gemessen. Haben die Geräte vorher schon gezählt, gibt es keinen Anteil, keinen Rest
   und keine Überschneidung (house = null). Bis 2 % davor fallen nicht auf, zum Beispiel ein Tag im ganzen Jahr. */
function vbRank(devices, C, P, house, price, lang, since = null) {
  const E = new Map(devices.map((d) => [d.id, vbEntry([d.id], C, P)])), desc = (a, b) => b.kwh - a.kwh || a.name.localeCompare(b.name, lang);
  const tops = [], kids = new Map(), groups = new Map(), rows = [];
  for (const d of devices) { const p = d.parent && E.get(d.parent); if (p && p.n > 0) kids.set(d.parent, [...(kids.get(d.parent) || []), d]); else tops.push(d); }
  const vor = since == null ? 0 : tops.reduce((a, d) => a + vbEntry([d.id], C, { ...P, to: since }).kwh, 0);
  const known = house != null && vor <= 0.02 * tops.reduce((a, d) => a + E.get(d.id).kwh, 0), cost = (k) => (price != null && isFinite(price) ? k * price : null), share = (k) => (known && house > 0 ? k / house : null);
  const item = (d) => { const x = E.get(d.id); return { key: `d:${d.id}`, id: d.id, name: d.name, kwh: x.kwh, cost: cost(x.kwh), share: share(x.kwh), watt: x.watt, since: x.since, bad: x.bad, n: x.n, zero: x.kwh < 0.05, kids: [] }; };
  for (const d of tops) {
    const it = item(d); it.kids = (kids.get(d.id) || []).map((c) => ({ ...item(c), kid: true })).sort(desc);
    if (d.group && !d.parent) groups.set(d.group, [...(groups.get(d.group) || []), it]); else rows.push(it);
  }
  for (const [g, m] of groups) {
    const kwh = m.reduce((a, x) => a + x.kwh, 0), w = m.filter((x) => x.watt != null);
    rows.push({ key: `g:${g}`, group: true, name: g, ids: m.map((x) => x.id), kwh, cost: cost(kwh), share: share(kwh), watt: w.length ? w.reduce((a, x) => a + x.watt, 0) : null, since: null, bad: m.flatMap((x) => x.bad), n: m.reduce((a, x) => a + x.n, 0), zero: kwh < 0.05, members: m.sort(desc), kids: [] });
  }
  rows.sort(desc);
  const sum = rows.reduce((a, r) => a + r.kwh, 0), mit = sum - vor, over = known && mit > house + 0.05 ? mit - house : 0, rest = known ? Math.max(0, house - mit) : null;
  const h = since == null ? P.hours : (P.upto - since) / VB_H; // am ersten, angebrochenen Tag noch keine Leistung, wie bei den Geräten
  return { rows, sum, cost: cost(sum), house: known ? house : null, since, over, max: rows.length ? rows[0].kwh : 0, top: rows.length && !rows[0].zero ? rows[0] : null,
    measured: known && house > 0 ? Math.min(1, mit / house) : null,
    rest: rest == null || over ? null : { kwh: rest, cost: cost(rest), share: share(rest), watt: h > (since == null ? 0 : 24) ? (rest / h) * 1000 : null } };
}
/* bereinigte Monatswerte der Monate k0…k1 für einen oder mehrere Zähler */
function vbSeries(ids, C, k0, k1, tz, now) {
  const out = [];
  for (let k = k0; k <= k1; k++) { const P = vbPeriod(k, "month", tz, now), e = vbEntry(ids, C, P); out.push({ k, kwh: e.kwh, n: e.n, bad: e.bad.length > 0, future: P.from > now }); }
  return out;
}
/* Vergleich mit dem Vormonat, je Tag gerechnet: Monate sind verschieden lang, und der laufende ist noch nicht fertig */
function vbCompare(cur, prev) {
  if (!cur || !cur.n) return null;
  if (!prev || !prev.n) return { none: true };
  if (cur.watt == null || prev.watt == null) return null;
  const a = cur.watt * 0.024, b = prev.watt * 0.024; // kWh je Tag
  if (b < 0.005) return a < 0.005 ? null : { zero: true, a, b };
  return { pct: (a / b - 1) * 100, a, b };
}
function vbCompareText(x, m, o) {
  if (!x) return "";
  if (x.none || x.zero) return vbText(o.l, x.none ? "cmp.none" : "cmp.zero", { m });
  const d = (v) => vbN(v, v < 9.95 ? 2 : 1, o);
  if (Math.abs(x.pct) < 0.5) return vbText(o.l, "cmp.same", { m, a: d(x.a) });
  return vbText(o.l, "cmp.diff", { m, a: d(x.a), b: d(x.b), p: vbText(o.l, "pct", { n: `${x.pct > 0 ? "+" : "−"}${vbN(Math.abs(x.pct), 0, o)}` }) });
}
/* Der Satz, der das Ergebnis sagt: big = große Zeile, sub = Erklärung darunter */
function vbSentence(R, P, o) {
  const T = (k, v) => vbText(o.l, k, v), t = R.top, nur = R.house == null;
  const big = vbGross(T(`big.${nur ? "sum" : "house"}.${P.mode}.${P.running ? "run" : "end"}`, { m: vbMonat(P.k, o), y: P.y, k: vbKwh(nur ? R.sum : R.house, o) }));
  const top = t ? ` ${T(t.cost != null ? "sub.top_cost" : "sub.top", { n: t.name, k: vbKwh(t.kwh, o), c: vbGeld(t.cost, o) })}` : "";
  // Steht der erste Monat im Jahr schon oben („2026 ab August“), braucht es den Satz nicht; ab Jänner steht dort nur das Jahr
  const oben = P.mode === "year" && P.a % 12 > 0 && R.since && vbKey(R.since, P.tz) === P.a;
  const seit = R.since && (nur || !oben) ? T("sub.since", { d: vbTag(R.since, P.tz, o) }) : "", s = seit && ` ${seit}`;
  if (nur) return { big, sub: (seit || T("sub.nohouse")) + top };
  if (R.over) return { big, sub: T("sub.over", { k: vbKwh(R.sum, o) }) + top + s };
  if (!(R.sum >= 0.05) || R.measured == null) return { big, sub: T("sub.none") + s };
  return { big, sub: T("sub.part", { p: vbPct(R.measured, o) }) + top + s };
}
function vbPruefen(c, l) {
  for (const k of ["extra", "hide"]) if (c[k] != null && !Array.isArray(c[k])) throw new Error(vbText(l, `err.${k}`));
}

/* DOM nur dort ändern, wo sich etwas geändert hat (kein Neuaufbau: Safari, iPad und die Mac-App springen sonst beim Scrollen) */
function vbMorph(from, to) {
  for (const a of [...from.attributes]) if (!to.hasAttribute(a.name)) from.removeAttribute(a.name);
  for (const a of [...to.attributes]) if (from.getAttribute(a.name) !== a.value) from.setAttribute(a.name, a.value);
  const fc = [...from.childNodes], tc = [...to.childNodes];
  for (let i = 0; i < tc.length; i++) {
    const f = fc[i], t = tc[i];
    if (!f) { from.appendChild(document.importNode(t, true)); continue; }
    if (f.nodeType !== t.nodeType || f.nodeName !== t.nodeName || (f.nodeType === 1 && f.getAttribute("data-key") !== t.getAttribute("data-key"))) { from.replaceChild(document.importNode(t, true), f); continue; }
    if (f.nodeType !== 1) { if (f.nodeValue !== t.nodeValue) f.nodeValue = t.nodeValue; continue; }
    vbMorph(f, t);
  }
  for (let i = fc.length - 1; i >= tc.length; i--) from.removeChild(fc[i]);
}

/* ---------- Karte ---------- */
const VB_CV = `<svg class="cv" viewBox="0 0 20 20" aria-hidden="true"><path d="M5 8l5 5l5 -5"/></svg>`;
const VB_FRISCH = 15 * 60e3; // so lange gelten geladene Daten
const VB_KURZ = 60e3; // ohne Geräte und bei übernommenen Daten früher wieder nachsehen: vielleicht trägt jemand gerade Geräte ein
/* Zuletzt geladene Daten je Verbindung. Im Karteneditor baut Home Assistant die Vorschau bei jedem Tastendruck neu auf: Die neue Karte
   übernimmt sie und muss nichts laden. */
const VB_BESTAND = new WeakMap();
const vbVerbindung = (h) => h.connection || h.callWS;

class HausVerbraucherCard extends HTMLElement {
  // Kartenauswahl: nichts eintragen – die Karte findet die Geräte selbst
  static getStubConfig() { return {}; }
  static async getConfigElement() {
    if (!customElements.get("ha-form")) await Promise.race([customElements.whenDefined("ha-form"), new Promise((r, f) => setTimeout(() => f(new Error("ha-form")), 10000))]);
    return document.createElement("haus-verbraucher-card-editor");
  }
  /* Kann die Karte etwas zeigen? prefs = Ergebnis von energy/get_prefs oder null. Lädt nichts und wirft nie. */
  static async hatDaten(hass, prefs, config) {
    try { return vbDevices(prefs, config, (id) => vbName(hass, id)).length > 0; } catch (e) { return false; }
  }
  getCardSize() { return 12; }
  getGridOptions() { return { columns: "full", min_columns: 6, rows: "auto" }; }

  constructor() { super(); this.attachShadow({ mode: "open" }); this._sel = null; this._sig = ""; this._w = 0; }
  setConfig(c) {
    const x = c || {};
    vbPruefen(x, vbSprache(this._hass, x));
    this._config = { ...x, max_day_kwh: +x.max_day_kwh > 0 ? +x.max_day_kwh : 150 };
    // Name, Gruppe, „Steckt in“, Ausblenden und Grenze wirken auf die geladenen Daten. Geladen wird nur, wenn ein neuer Zähler dazukommt
    if (this._D) this._ableiten();
    const dk = JSON.stringify((x.extra || []).map(vbStat));
    if (dk !== this._dk) { this._dk = dk; this._err = null; this._failAt = 0; }
    this._M = null; this._sig = ""; this._tick(); this._draw();
  }
  set hass(h) {
    this._hass = h; this._tick();
    const now = Date.now();
    if (this._t && now - this._t < 1000) { clearTimeout(this._late); this._late = setTimeout(() => this._draw(), 1000 - (now - this._t)); return; }
    this._draw();
  }
  get hass() { return this._hass; }
  connectedCallback() {
    this._w = Math.round(this.getBoundingClientRect().width) || this._w;
    clearInterval(this._iv); this._iv = setInterval(() => { this._tick(); this._draw(); }, 60e3);
    if (this._card) this._hold();
    this._tick(); this._draw(); // seit dem Entfernen können Breite und Zeit andere sein
  }
  disconnectedCallback() { if (this._hro) this._hro.disconnect(); this._held = null; clearInterval(this._iv); clearTimeout(this._late); }

  _now() { return this._config && this._config.debug_now ? new Date(this._config.debug_now) : new Date(); }
  _tz() { const h = this._hass; return (h && h.config && h.config.time_zone) || ""; }
  _o() { return vbAnzeige(this._hass, this._config); }
  /* Uhrzeit wie im HA-Profil eingestellt: „language“ (auch ohne Angabe) nach der Sprache, „system“ nach dem Gerät, „12“, „24“; Zeitzone des Geräts oder des Servers */
  _clock(ms, o) {
    const L = (this._hass && this._hass.locale) || {}, f = L.time_format, u = f === "system" ? (new Date(2023, 0, 1, 22).toLocaleTimeString().includes("10") ? "12" : "24") : f;
    const zeit = (z) => { const O = { minute: "2-digit", ...(u === "12" || u === "24" ? { hourCycle: u === "12" ? "h12" : "h23" } : {}), ...(z ? { timeZone: z } : {}) }, h12 = new Intl.DateTimeFormat(o.lang, { hour: "numeric", ...O }).resolvedOptions().hour12; return new Date(ms).toLocaleTimeString(o.lang, { hour: h12 ? "numeric" : "2-digit", ...O }); };
    let t; try { t = zeit(L.time_zone === "server" && this._tz()); } catch (e) { t = zeit(); } // Zeitzone, die der Browser nicht kennt
    return /[a-z]/i.test(t) ? t : vbText(o.l, "clock", { t });
  }
  /* Ansicht: gewählter Monat (ohne Auswahl der laufende) zwischen dem ältesten Monat mit Daten und heute */
  _view(kMin = this._D ? this._D.kMin : null) {
    const tz = this._tz(), now = this._now().getTime(), kNow = vbKey(now, tz), lo = kMin == null ? kNow : Math.min(kMin, kNow);
    return { tz, now, kNow, kMin: lo, mode: this._mode === "year" ? "year" : "month", k: vbClamp(this._k == null ? kNow : this._k, lo, kNow) };
  }
  /* erster Monat, dessen Tageswerte die Ansicht braucht: zwölf Monate für die Monatsbalken, im Jahr ab Januar */
  _kNeed(v, kData) { return v.mode === "year" ? Math.max(Math.floor(v.k / 12) * 12, v.kMin) : Math.max(v.k - 11, kData == null ? v.k - 11 : kData); }

  /* ---------- Laden: beim Aufbau, für neue Zähler, beim Zurückblättern über den Bestand hinaus und sonst höchstens alle 15 Minuten ---------- */
  _alt(D) { return Date.now() - D.at > (D.leer || D.geerbt ? VB_KURZ : VB_FRISCH); }
  _tick() {
    const h = this._hass; if (!h || !h.callWS || !this._config || this._busy) return;
    if (this._failAt && Date.now() - this._failAt < 60e3) return; // nach einem Fehler eine Minute Pause
    if (!this._D) this._erben();
    const D = this._D; if (!D) return void this._load();
    const v = this._view();
    if (D.fehlt || this._alt(D) || v.kNow !== D.kNow || (!D.leer && this._kNeed(v, D.kData) < D.kFrom)) this._load();
  }
  /* Daten einer anderen Karte dieser Art übernehmen. Was älter als eine Minute ist, frischt _tick im Hintergrund auf. */
  _erben() {
    const B = VB_BESTAND.get(vbVerbindung(this._hass)), tz = this._tz();
    if (B && B.tz === tz && B.kNow === vbKey(this._now().getTime(), tz) && Date.now() - B.at < VB_FRISCH) { this._D = { ...B, raw: { ...B.raw }, geerbt: true }; this._ableiten(); }
  }
  /* Wer das Energie-Dashboard noch nie eingerichtet hat, bekommt von HA einen Fehler statt leerer Einstellungen: kein Fehler für die Karte */
  async _prefs() {
    try { return await this._hass.callWS({ type: "energy/get_prefs" }); } catch (e) { if (e && ["not_found", "unknown_command"].includes(e.code)) return null; throw e; }
  }
  _geraete(prefs) { return vbDevices(prefs, this._config, (id) => vbName(this._hass, id)); }
  /* _D = geladene Daten (prefs, ids, raw = Tageswerte ab kFrom, M = Monate, kNow, at) und was _ableiten daraus macht */
  async _load() {
    const h = this._hass, t0 = Date.now(), old = this._D;
    let step = "prefs"; this._busy = true;
    try {
      const tz = this._tz(), now = this._now().getTime(), kNow = vbKey(now, tz), fresh = !old || old.fehlt || this._alt(old) || old.kNow !== kNow;
      const prefs = fresh ? await this._prefs() : old.prefs, devices = this._geraete(prefs), soll = vbIds(devices, vbSources(prefs));
      const N = { prefs, ids: [], raw: {}, M: {}, tz, kNow, kFrom: kNow, at: t0 };
      if (devices.length) {
        step = "stat";
        // Fehlt ein Zähler im Bestand, wird alles neu geladen; die bisherige Anzeige bleibt so lange stehen
        const D = old && soll.every((id) => old.ids.includes(id)) ? old : null, ids = D ? D.ids : soll, end = vbMonthStart(kNow + 1, tz);
        const ask = (a, z, period) => h.callWS({ type: "recorder/statistics_during_period", start_time: new Date(a).toISOString(), end_time: new Date(z).toISOString(), period, statistic_ids: ids, types: ["change"], units: { energy: "kWh" } });
        const M = D && D.kNow === kNow ? D.M : (await ask(vbMonthStart(kNow - 24, tz), end, "month")) || {}, { kMin, kData } = vbOldest(M, soll, tz, kNow);
        const need = this._kNeed(this._view(kMin), kData), raw = D ? D.raw : {}, wins = [];
        let kFrom = D ? D.kFrom : Math.max(Math.min(kData, need), need - 2); // zwei Monate Vorrat: Zurückblättern lädt nur jedes dritte Mal nach
        if (!D) wins.push([kFrom, null]);
        else {
          if (need < D.kFrom) { kFrom = Math.max(Math.min(kData, need), need - 2); wins.push([kFrom, D.kFrom]); }
          if (fresh) { wins.push([kNow - 1, null]); kFrom = Math.min(kFrom, kNow - 1); } // die letzten zwei Monate auffrischen
        }
        for (const [a, z] of wins) { const A = vbMonthStart(a, tz), Z = z == null ? end : vbMonthStart(z, tz); vbMerge(raw, await ask(A, Z, "day"), ids, A, Z); }
        Object.assign(N, { ids, raw, M, kFrom, at: fresh || !D ? t0 : D.at });
        VB_BESTAND.set(vbVerbindung(h), N);
      }
      this._D = { ...N }; this._ableiten();
      this._err = null; this._stale = false; this._failAt = 0;
    } catch (e) {
      console.warn(`[haus-verbraucher] ${step === "prefs" ? "energy/get_prefs" : "statistics_during_period"}`, e);
      this._failAt = Date.now();
      this._errMsg = String((e && (e.message || e.code)) || e || "");
      if (this._D && this._D.ids.length) this._stale = true; else this._err = { step, msg: this._errMsg };
    } finally {
      this._busy = false; this._M = null; this._draw();
      this._tick(); // Konfiguration oder Zeitraum haben sich inzwischen geändert
    }
  }
  /* Geräteliste, Zähler des Hauses und bereinigte Tage aus den geladenen Daten und der Konfiguration von jetzt; ohne Abruf.
     fehlt = es kam ein Zähler dazu, der noch nicht geladen ist; nie = Geräte, für die es gar keine Statistik gibt */
  _ableiten() {
    const D = this._D, alle = this._geraete(D.prefs), src = vbSources(D.prefs), da = new Set(D.ids), soll = vbIds(alle, src), devices = alle.filter((d) => da.has(d.id)), dev = new Set(devices.map((d) => d.id)), C = {};
    for (const id of soll) if (da.has(id)) C[id] = vbClean(D.raw[id], dev.has(id) ? this._config.max_day_kwh : 0);
    const nie = new Set(devices.filter((d) => !C[d.id].rows.length && !(D.M[d.id] || []).some(vbWert)).map((d) => d.id));
    Object.assign(D, vbOldest(D.M, soll, D.tz, D.kNow), { devices, src, C, nie, leer: !alle.length, fehlt: alle.length > 0 && soll.some((id) => !da.has(id)), versteckt: !alle.length && vbRoh(D.prefs, this._config).length > 0, v: (this._v = (this._v || 0) + 1) });
  }
  _model(v) {
    const D = this._D, q = vbPreisQuelle(this._config, D.prefs), price = !q ? null : q.entity ? vbPreisWert(this._hass.states[q.entity]) : q.wert;
    const P = vbPeriod(v.k, v.mode, v.tz, v.now, v.kMin), key = [D.v, v.k, v.mode, P.upto, price, q && q.entity].join("|");
    if (this._M && this._M.key === key) return this._M;
    const H = vbHouse(D.src, D.C, P);
    return (this._M = { key, s: v, P, H, price, q, R: vbRank(D.devices, D.C, P, H.kwh, price, this._o().dat, H.since) });
  }

  /* ---------- Zeichnen ---------- */
  _draw() {
    if (!this._config || !this._hass || !this.shadowRoot) return;
    this._t = Date.now();
    this.toggleAttribute("dark", !!(this._hass.themes && this._hass.themes.darkMode));
    let html; // schmal (w1): Zeilen mit zwei Ebenen
    try { html = `<div class="neo w${(this._w || 1200) >= 640 ? 2 : 1}">${this._html()}</div>`; } catch (e) { console.warn(`[${this.localName}]`, e); html = `<div class="neo"><div class="msg">${vbText(this._o().l, "err.draw")}</div></div>`; }
    if (html === this._sig) return;
    this._sig = html;
    if (!this._card) {
      this.shadowRoot.innerHTML = `<style>${VB_CSS}</style><ha-card></ha-card>`;
      this._card = this.shadowRoot.querySelector("ha-card");
      this._card.addEventListener("click", (ev) => this._click(ev));
    }
    const tpl = document.createElement("template");
    tpl.innerHTML = `<ha-card>${html}</ha-card>`;
    // Beim Auf- und Zuklappen und bei neuer Reihenfolge rücken die Zeilen: Der Fokus der Tastatur bleibt bei derselben Zeile
    const S = this.shadowRoot, sel = S.activeElement && S.activeElement.dataset.sel;
    vbMorph(this._card, tpl.content.firstElementChild);
    if (sel != null) { const n = S.querySelector(`[data-sel="${CSS.escape(sel)}"]`); if (n && n !== S.activeElement) n.focus({ preventScroll: true }); }
    this._hold();
  }
  /* Breite merken und Höhe festhalten: Safari und die Home-Assistant-App rechnen beim Auffrischen kurz ohne die neuen Inhalte, die Seite würde sonst nach oben springen */
  _hold() {
    if (this._held === this._card) return; this._held = this._card;
    this._hro = this._hro || new ResizeObserver(([e]) => {
      const b = e.borderBoxSize && e.borderBoxSize[0], h = b ? b.blockSize : e.target.offsetHeight, w = Math.round(b ? b.inlineSize : e.target.offsetWidth);
      if (!w) return; // Ansicht gerade ausgeblendet
      // schmäler und niedriger nur, weil die Bildlaufleiste gekommen ist: Höhe behalten, sonst verschwindet sie wieder und alles beginnt von vorn
      if (!(w < this._w && this._w - w <= 20 && h < this._mh && this._noBar(this._mh - h))) { this._mh = h; this.style.minHeight = `${h}px`; }
      if (w !== this._w) { this._w = w; requestAnimationFrame(() => this._draw()); }
    });
    this._hro.disconnect(); this._hro.observe(this._card);
  }
  /* verschwindet die Bildlaufleiste, wenn die Karte um d niedriger wird? */
  _noBar(d) { const s = this._scroller(), e = s === window ? document.scrollingElement : s; return !e || e.scrollHeight - d <= e.clientHeight; }
  _scroller() {
    let n = this;
    while (n) { if (n instanceof Element && n.scrollHeight > n.clientHeight + 1 && /auto|scroll/.test(getComputedStyle(n).overflowY) && n !== document.body && n !== document.documentElement) return n; n = n.assignedSlot || n.parentNode || n.host; }
    return window;
  }

  _html() {
    const D = this._D, v = this._view(), o = this._o(), T = (k, x) => vbText(o.l, k, x), wait = `<div class="msg">${T("wait")}</div>`;
    const fail = (step, msg) => `<div class="msg" role="alert"><p>${T(`fail.${step}`)}</p>${msg ? `<small>${vbEsc(msg)}</small>` : ""}<p><button class="bt" data-act="reload">${T("retry")}</button></p></div>`;
    const satz = (a, b) => `<div class="msg"><p><b>${a}</b></p><p>${b}</p></div>`, hint = (k, how = T(`${k}.how`)) => `<header class="head">${this._titel(o)}</header>${satz(T(k), how)}`;
    if (!D || (!D.leer && !D.devices.length)) return this._top(v, o) + (this._err ? fail(this._err.step, this._err.msg) : wait);
    if (D.leer) return hint(D.versteckt ? "hidden" : "empty");
    if (D.nie.size === D.devices.length) { const n = this._ohneKlasse(D.devices), k = this._klasse(n, o); return hint("nostat", n.length === D.devices.length ? k : `${T("nostat.how")}${k && ` ${k}`}`); }
    const M = this._model(v);
    // Die Tage des gewählten Zeitraums sind noch nicht (ganz) geladen: keine halbe Summe als Ergebnis zeigen
    if (M.P.a < D.kFrom) return this._top(v, o, M.P) + (this._stale ? fail("stat", this._errMsg) : wait);
    if (M.P.running && v.now - M.P.from < 2 * VB_H && M.R.house == null && M.R.rows.every((r) => !r.n)) return this._top(v, o, M.P) + satz(T(`fresh.${M.P.mode}`), T("fresh.how"));
    return this._top(v, o, M.P, vbSentence(M.R, M.P, o)) + this._list(M, o) + this._foot(M, o);
  }
  /* Geräte, deren Sensor keine passende state_class hat: Für sie legt Home Assistant nie eine Statistik an */
  _ohneKlasse(l) { return l.filter((d) => { const s = this._hass.states[d.id]; return s && !/^total/.test((s.attributes && s.attributes.state_class) || ""); }); }
  _klasse(l, o) { return l.length ? vbText(o.l, "noclass", { l: l.slice(0, 5).map((d) => vbEsc(d.name)).join(", ") + (l.length > 5 ? ", …" : "") }) : ""; }
  _titel(o) { const t = this._config.title; return `<div class="cap">${t != null ? vbEsc(t) : vbText(o.l, "title")}</div>`; }
  /* Kopf: Titel, der Satz zum Ergebnis, rechts Monatswähler und Umschalter Monat | Jahr. Ohne P (noch keine Daten) ruhen die Pfeile. */
  _top(v, o, P, say) {
    const T = (k, x) => vbText(o.l, k, x), yr = v.mode === "year", y = Math.floor(v.k / 12);
    const lo = yr ? (y - 1) * 12 + 11 >= v.kMin : v.k > v.kMin, hi = yr ? (y + 1) * 12 <= v.kNow : v.k < v.kNow;
    const lab = yr ? (P && P.a > y * 12 ? T("year_from", { y, m: vbMonat(P.a, o) }) : y) : `${vbMonat(v.k, o)} ${y}`;
    const ar = (d, ok, l) => `<button class="nb" data-act="nav|${d}" aria-label="${T(`${l}.${v.mode}`)}"${P && ok ? "" : " disabled"}><svg viewBox="0 0 20 20" aria-hidden="true"><path d="${d < 0 ? "M12 4l-6 6l6 6" : "M8 4l6 6l-6 6"}"/></svg></button>`;
    const seg = ["month", "year"].map((k) => `<button class="${v.mode === k ? "on" : ""}" data-act="mode|${k}" aria-pressed="${v.mode === k}">${T(k)}</button>`).join("");
    return `<header class="head"><div>${this._titel(o)}${say ? `<div class="big">${vbEsc(say.big)}</div><div class="sub">${vbEsc(say.sub)}</div>` : ""}</div><div class="nav"><div class="pk">${ar(-1, lo, "prev")}<b class="mo">${lab}</b>${ar(1, hi, "next")}</div><div class="seg">${seg}</div></div></header>`;
  }
  /* Die drei kleinen Werte einer Zeile; ohne Preis fällt die Spalte Kosten ganz weg */
  _werte(r, M, o) { return [...(M.price == null ? [] : [vbGeld(r.cost, o)]), vbPct(r.share, o), vbWatt(r.watt, o)]; }
  _list(M, o) {
    const R = M.R, T = (k, x) => vbText(o.l, k, x), max = R.max > 0 ? R.max : 1, preis = M.price != null;
    let h = `<div class="hd" aria-hidden="true"><span>${T("h.device")}</span><span></span><span>${T("h.use")}</span>${preis ? `<span>${T("h.cost")}</span>` : ""}<span>${T("h.share")}</span><span>${T("h.power")}</span><span></span></div>`;
    for (const r of R.rows) h += this._row(r, max, M, o);
    if (R.house == null) h += `<p class="nt">${this._ohneHaus(M, o)}</p>`;
    else if (R.over) h += `<p class="nt wa">${T("over", { a: vbKwh(R.sum, o), b: vbKwh(R.house, o) })}</p>`;
    else { const x = R.rest, pc = vbClamp((x.kwh / max) * 100, 0, 100); h += `<div class="rw rest" data-key="rest"><span class="nm"><b>${T("rest")}</b></span><span class="br${x.kwh > max ? " ov" : ""}"><i style="width:${pc.toFixed(1)}%"></i></span><span class="v k">${vbKwh(x.kwh, o)}</span><span class="vs">${this._werte(x, M, o).map((s) => `<span class="v">${s}</span>`).join("")}</span><i></i></div>`; }
    // Spalten so breit wie der längste Wert: Währungen und Zahlen sind je nach Land verschieden lang
    const alle = [...R.rows, ...R.rows.flatMap((r) => r.kids), ...(R.rest ? [R.rest] : [])], ch = (f) => `${Math.max(...alle.map((r) => f(r).length)) + 1}ch`;
    return `<section class="li${preis ? "" : " np"}" style="--ck:${ch((r) => vbKwh(r.kwh, o))}${preis ? `;--cc:${ch((r) => vbGeld(r.cost, o))}` : ""}">${h}</section>`;
  }
  /* Warum es keinen Hausverbrauch gibt */
  _ohneHaus(M, o) {
    const q = this._D.src, T = (k, x) => vbText(o.l, k, x), H = M.H;
    if (H.since) return T("house.since", { d: vbTag(H.since, M.s.tz, o), k: vbKwh(H.kwh, o) });
    const weg = q.home.length ? q.home : q.imp.length && vbEntry(q.pv, this._D.C, M.P).n ? q.imp : null; // die PV hat Werte, das Netz nicht
    return weg ? T("house.none", { n: weg.map((id) => vbEsc(vbName(this._hass, id) || id)).join(", ") }) : T(q.imp.length + q.pv.length ? "house.zero" : "house.miss");
  }
  _hints(r, tz, o) {
    const h = [], T = (k, x) => vbText(o.l, k, x);
    if (r.group) h.push(r.members.length === 1 ? T("dev1") : T("devn", { n: r.members.length }));
    if (!r.n) h.push(T("novalues")); else if (r.since) h.push(T("since", { d: vbTag(r.since, tz, o) }));
    if (r.bad.length) h.push(`<span class="wa">${T("bad")}</span>`);
    return h.join(" · ");
  }
  _row(r, max, M, o, cls = "") {
    const on = this._sel === r.key, hint = this._hints(r, M.s.tz, o), pc = vbClamp((r.kwh / max) * 100, 0, 100);
    return `<button class="rw${cls}${r.zero ? " zero" : ""}${on ? " sel" : ""}" data-key="${vbEsc(r.key)}" data-sel="${vbEsc(r.key)}" aria-expanded="${on}"><span class="nm"><b title="${vbEsc(r.name)}">${vbEsc(r.name)}</b>${hint ? `<small>${hint}</small>` : ""}</span><span class="br"><i style="width:${pc.toFixed(1)}%"></i></span><span class="v k">${vbKwh(r.kwh, o)}</span><span class="vs">${this._werte(r, M, o).map((s) => `<span class="v">${s}</span>`).join("")}</span>${VB_CV}</button>${on ? this._detail(r, M, o) : ""}${r.kids.map((k) => this._row(k, max, M, o, " kid")).join("")}`;
  }
  _badTxt(bad, tz, o) {
    if (!bad.length) return "";
    const T = (k, x) => vbText(o.l, k, x), n = bad.length - 4, l = bad.slice(0, 4).map((b) => `${vbTag(b.t, tz, o)} (${vbN(b.v, 1, o)}\u00a0kWh)`).join(", ");
    return T(bad.length === 1 ? "bad.1" : "bad.n", { l: n > 0 ? T(n === 1 ? "bad.more1" : "bad.more", { l, n }) : l });
  }
  /* Einzelheiten: Monatsbalken (im Jahr Januar bis Dezember, sonst die letzten zwölf Monate), Vergleich, Hinweise, Mitglieder */
  _detail(r, M, o) {
    const D = this._D, v = M.s, P = M.P, T = (k, x) => vbText(o.l, k, x), yr = P.mode === "year", ids = r.group ? r.ids : [r.id];
    const k0 = yr ? P.y * 12 : v.k - 11, k1 = yr ? P.y * 12 + 11 : v.k, S = vbSeries(ids, D.C, k0, k1, v.tz, v.now), mx = Math.max(0.001, ...S.map((x) => x.kwh)), hi = S.reduce((a, x) => (x.kwh > a.kwh ? x : a), S[0]);
    for (const x of S) x.wait = x.k < D.kFrom && x.k >= D.kData; // noch nicht geladen
    const bars = S.map((x, i) => { const h = x.wait ? 0 : x.kwh >= 0.005 ? Math.max(1, (x.kwh / mx) * 44) : x.bad ? 2 : 0; return `<rect class="${!yr && x.k === v.k ? "on" : ""}${x.bad ? " bd" : ""}" x="${i * 10 + 1.5}" y="${(46 - h).toFixed(1)}" width="7" height="${h.toFixed(1)}"><title>${vbMonat(x.k, o)} ${Math.floor(x.k / 12)}: ${vbKwh(x.kwh, o)}</title></rect>`; }).join("");
    const vals = S.map((x) => `<span>${x.future ? "" : x.wait ? "…" : !x.n ? "–" : vbN(x.kwh, x.kwh < 0.05 || x.kwh >= 9.95 ? 0 : 1, o)}</span>`).join(""), labs = S.map((x) => `<span class="${!yr && x.k === v.k ? "on" : ""}">${vbMonat(x.k, o, true)}</span>`).join("");
    const lies = S.filter((x) => !x.future && !x.wait).map((x) => `${vbMonat(x.k, o)} ${x.n ? vbKwh(x.kwh, o) : T("novalues")}`).join(", "); // für Screenreader: Die Zahlen am Balken sind dort nicht zu hören
    let h = `<div class="dh"><b>${yr ? T("d.year", { y: P.y }) : T("d.last")}</b><small>${hi.kwh >= 0.05 ? T("d.max", { m: vbMonat(hi.k, o), k: vbKwh(hi.kwh, o) }) : T("d.unit")}</small></div><div class="mc" style="--n:${S.length}"><div class="mv" aria-hidden="true">${vals}</div><svg class="mb" viewBox="0 0 ${S.length * 10} 46" preserveAspectRatio="none" role="img" aria-label="${T("d.aria")}: ${lies}">${bars}</svg><div class="ml" aria-hidden="true">${labs}</div></div>`;
    if (S.some((x) => x.bad)) h += `<p class="mu"><i class="lb"></i>${T("d.bad")}</p>`;
    if (!yr && v.k - 1 >= D.kFrom) { const t = vbCompareText(vbCompare(vbEntry(ids, D.C, P), vbEntry(ids, D.C, vbPeriod(v.k - 1, "month", v.tz, v.now))), vbMonat(v.k - 1, o), o); if (t) h += `<p>${t}</p>`; }
    if (r.since) h += `<p class="mu">${T("d.since", { d: vbTag(r.since, v.tz, o) })}</p>`;
    if (!r.group && D.nie.has(r.id)) { const k = this._klasse(this._ohneKlasse([r]), o); if (k) h += `<p>${k}</p>`; }
    if (!r.group && r.bad.length) h += `<p class="wa">${this._badTxt(r.bad, v.tz, o)}</p>`;
    const mem = (m, cls) => { const b = this._badTxt(m.bad, v.tz, o), s = !m.n ? T("novalues") : m.since ? T("since", { d: vbTag(m.since, v.tz, o) }) : ""; return `<div class="mr${cls}${m.zero ? " zero" : ""}"><span><b>${vbEsc(m.name)}</b>${s ? `<small>${s}</small>` : ""}${b ? `<small class="wa">${b}</small>` : ""}</span><span class="v k">${vbKwh(m.kwh, o)}</span><small>${this._werte(m, M, o).join(" · ")}</small></div>`; };
    if (r.group) h += `<div class="ms">${r.members.map((m) => mem(m, "") + m.kids.map((c) => mem(c, " kid")).join("")).join("")}</div>`;
    else if (this._hass.states[r.id]) h += `<button class="lk" data-eid="${vbEsc(r.id)}">${T("d.open")}</button>`;
    return `<div class="dt" data-key="dt">${h}</div>`;
  }
  _foot(M, o) {
    const T = (k, x) => vbText(o.l, k, x), t = this._clock(this._D.at, o);
    const a = M.price != null ? `${T("foot.price", { p: vbJeKwh(M.price, o) })} ` : M.q ? `<span class="wa">${T("foot.noprice", { e: vbEsc(M.q.entity) })}</span> ` : "";
    return `<footer class="ft"><span>${a}${T(M.R.house != null ? "foot.share" : "foot.power")}</span>${this._stale ? `<span class="wa">${T("foot.stale", { t })}</span>` : `<span>${T("foot.at", { t })}</span>`}</footer>`;
  }

  /* ---------- Bedienung ---------- */
  _click(ev) {
    const t = ev.target.closest("[data-act], [data-sel], [data-eid]");
    if (!t || t.disabled) return;
    if (t.dataset.act) { const [a, x] = t.dataset.act.split("|"); return a === "nav" ? this._nav(+x) : a === "mode" ? this._modus(x) : this._reload(); }
    if (t.dataset.eid) return void this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId: t.dataset.eid }, bubbles: true, composed: true }));
    this._pick(t.dataset.sel, t);
  }
  _pick(key, t) {
    const y = t.getBoundingClientRect().top;
    this._sel = key !== this._sel ? key : null; this._draw();
    // Aufgeklappte Einzelheiten verschieben den Inhalt: das Angetippte bleibt an seinem Platz
    const n = this.shadowRoot.querySelector(`[data-sel="${CSS.escape(key)}"]`), dy = n ? n.getBoundingClientRect().top - y : 0;
    if (Math.abs(dy) > 1) this._scroller().scrollBy(0, dy);
  }
  _nav(d) {
    const v = this._view(), yr = v.mode === "year"; let k = v.k + d * (yr ? 12 : 1);
    if (yr) { const y = Math.floor(k / 12) * 12; if (y + 11 < v.kMin || y > v.kNow) return; k = vbClamp(k, v.kMin, v.kNow); } else if (k < v.kMin || k > v.kNow) return;
    this._k = k === v.kNow ? null : k; this._M = null; this._tick(); this._draw();
  }
  _modus(m) { this._mode = m; this._M = null; this._tick(); this._draw(); }
  _reload() { this._failAt = 0; this._err = null; this._stale = false; this._tick(); this._draw(); }
}
/* Name aus HA ohne das angehängte „Energie“, leer ohne Entität */
function vbName(hass, id) { const s = hass && hass.states && hass.states[id], n = s && s.attributes && s.attributes.friendly_name; return n ? String(n).replace(/\s+(Energie|Energy|Energy Total)$/i, "") : ""; }

const VB_CSS = `
:host { display: block; --fg: var(--primary-text-color, #191919); --mu: var(--secondary-text-color, #666); --pri: var(--primary-color, #03a9f4);
  --dv: var(--divider-color, rgba(127,127,127,.25)); --ln: 1px solid var(--dv); --btn: color-mix(in srgb, var(--fg) 4%, transparent); --btn2: color-mix(in srgb, var(--fg) 8%, transparent); --wl: color-mix(in srgb, var(--fg) 30%, transparent);
  --amb: #E8A21A; --str: #5B5FD6; --cwa: #8a5a00; }
:host([dark]) { --str: #8b8ef2; --cwa: #f2b33d; }
ha-card { display: block; overflow: hidden; color: var(--fg); }
.neo, .neo * { box-sizing: border-box; } .neo { font-size: 14px; line-height: 1.4; font-variant-numeric: tabular-nums; }
.neo button { font: inherit; color: inherit; background: none; border: 0; padding: 0; margin: 0; text-align: inherit; -webkit-tap-highlight-color: transparent; }
.neo button:not(:disabled) { cursor: pointer; } .neo button:focus-visible { outline: 2px solid var(--pri); outline-offset: 2px; } .neo button.rw:focus-visible { outline-offset: -2px; }
.neo small { font-size: 13px; color: var(--mu); } .neo p { margin: 0; } .neo p, .cap, .big, .sub, .ft, .msg { overflow-wrap: anywhere; } .neo .mu { color: var(--mu); } .neo .wa { color: var(--cwa); }
.head { display: grid; gap: 16px 32px; padding: 20px 24px; border-bottom: var(--ln); grid-template-columns: minmax(0, 1fr) auto; align-items: end; }
.cap { color: var(--mu); } .big { font-size: 34px; font-weight: 600; line-height: 1.08; letter-spacing: -.025em; margin: 2px 0 6px -2px; text-wrap: balance; } .sub { font-size: 15px; color: var(--mu); max-width: 70ch; }
.nav { display: grid; gap: 8px; justify-items: end; } .pk { display: flex; align-items: center; border: var(--ln); border-radius: 11px; background: var(--btn); }
.neo .nb { width: 40px; height: 40px; display: grid; place-content: center; border-radius: 10px; } .neo .nb:not(:disabled):hover { background: var(--btn2); } .nb:disabled { opacity: .3; }
.nb svg, .cv { width: 18px; height: 18px; flex: none; } .nb path, .cv path { fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }
.mo { min-width: 148px; padding: 0 4px; text-align: center; font-weight: 600; white-space: nowrap; }
.seg { display: flex; gap: 6px; } .neo .seg button { flex: 1 1 auto; min-width: 84px; min-height: 40px; padding: 0 12px; text-align: center; border: var(--ln); border-radius: 11px; background: var(--btn); } .neo .seg .on { background: color-mix(in srgb, var(--pri) 18%, transparent); border-color: var(--pri); font-weight: 600; }
.neo .bt { min-height: 40px; padding: 0 14px; border: var(--ln); border-radius: 11px; background: var(--btn); } .neo .bt:hover { background: var(--btn2); }
.li { padding-bottom: 4px; --cols: minmax(120px, 1.15fr) minmax(48px, 2fr) max(88px, var(--ck)) max(80px, var(--cc)) 60px 76px 18px; } .li.np { --cols: minmax(120px, 1.15fr) minmax(48px, 2fr) max(88px, var(--ck)) 60px 76px 18px; }
.hd, .neo .rw { display: grid; grid-template-columns: var(--cols); gap: 0 14px; align-items: center; width: 100%; padding: 0 24px; }
.hd { padding-top: 12px; padding-bottom: 8px; color: var(--mu); } .hd span { font-size: 13px; } .hd span:nth-child(n+3) { text-align: right; }
.neo .rw { min-height: 48px; padding-top: 7px; padding-bottom: 7px; border-top: var(--ln); }
@media (hover: hover) { .neo button.rw:hover { background: var(--btn); } } .neo .rw.sel { background: color-mix(in srgb, var(--pri) 9%, transparent); }
.nm { display: grid; min-width: 0; line-height: 1.3; } .nm b { font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.br { display: block; height: 8px; border-radius: 4px; background: color-mix(in srgb, var(--fg) 7%, transparent); overflow: hidden; min-width: 0; } .br i { display: block; height: 100%; min-width: 3px; border-radius: 4px; background: var(--str); }
.vs { display: contents; } .v { text-align: right; white-space: nowrap; } .v.k { font-weight: 600; }
.cv { color: var(--mu); transition: transform .2s; } .sel > .cv { transform: rotate(180deg); }
.zero:not(.sel) :is(.nm b, .v) { color: var(--mu); } .zero .br { opacity: .6; } .zero .nm b, .zero .v.k { font-weight: 400; } .zero .br i { min-width: 0; }
.neo .rw.kid { border-top: 0; min-height: 38px; padding-top: 2px; padding-bottom: 6px; } .kid .nm { position: relative; padding-left: 22px; } .kid .nm::before { content: ""; position: absolute; left: 6px; top: 2px; width: 9px; height: 9px; border: solid var(--wl); border-width: 0 0 1.5px 1.5px; border-radius: 0 0 0 4px; }
.kid .nm b, .kid .v.k, .rest .nm b { font-weight: 400; } .rest .nm b { white-space: normal; } .kid .br i { opacity: .5; }
.rest .br i { background: color-mix(in srgb, var(--fg) 32%, transparent); } .rest .br.ov i { border-radius: 4px 0 0 4px; -webkit-mask-image: linear-gradient(90deg, #000 78%, transparent); mask-image: linear-gradient(90deg, #000 78%, transparent); }
.neo .nt { padding: 12px 24px; border-top: var(--ln); color: var(--mu); } .neo .nt.wa { color: var(--cwa); }
.dt { display: grid; gap: 10px; padding: 14px 24px 18px; border-top: var(--ln); background: color-mix(in srgb, var(--pri) 4%, transparent); min-width: 0; }
.dh { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline; gap: 2px 12px; max-width: 760px; } .dh b { font-weight: 600; }
.mc { display: grid; gap: 3px; max-width: 760px; min-width: 0; } .mb { display: block; width: 100%; height: 76px; border-bottom: var(--ln); } .mb rect { fill: color-mix(in srgb, var(--str) 42%, transparent); } .mb rect.on { fill: var(--str); } .mb rect.bd { fill: color-mix(in srgb, var(--amb) 75%, transparent); }
.mv, .ml { display: grid; grid-template-columns: repeat(var(--n), minmax(0, 1fr)); text-align: center; font-size: 12px; color: var(--mu); white-space: nowrap; } .ml .on { color: var(--fg); font-weight: 600; }
.lb { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 7px; background: color-mix(in srgb, var(--amb) 75%, transparent); }
.ms { display: grid; max-width: 760px; } .mr { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 0 12px; padding: 7px 0; } .mr + .mr { border-top: var(--ln); } .mr > span:first-child { display: grid; min-width: 0; } .mr b { font-weight: 600; overflow-wrap: anywhere; } .mr > small { grid-column: 1 / -1; }
.mr.kid { border-top: 0; padding: 0 0 7px 22px; } .mr.kid b, .mr.kid .v.k { font-weight: 400; }
.neo .lk { justify-self: start; min-height: 32px; color: var(--mu); text-decoration: underline; text-underline-offset: 3px; }
.ft { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 2px 16px; padding: 12px 24px 16px; border-top: var(--ln); font-size: 13px; color: var(--mu); } .ft span { min-width: 0; }
.msg { padding: 32px; text-align: center; color: var(--mu); } .msg p { margin: 0 auto 6px; max-width: 60ch; text-wrap: pretty; } .msg p b { color: var(--fg); font-weight: 600; } .msg .bt { margin-top: 10px; }
.w1 .head { padding: 16px; grid-template-columns: minmax(0, 1fr); } .w1 .big { font-size: 26px; } .w1 .nav { justify-items: stretch; } .w1 .pk { justify-content: space-between; } .w1 .mo { min-width: 0; }
.w1 .hd { display: none; } .neo.w1 .rw { grid-template-columns: minmax(0, 1fr) auto 18px; grid-template-areas: "nm k cv" "br br br" "vs vs vs"; gap: 5px 10px; padding: 10px 16px; }
.w1 .nm { grid-area: nm; } .w1 .nm b { white-space: normal; overflow-wrap: anywhere; } .w1 .br { grid-area: br; } .w1 .rw > .v.k { grid-area: k; } .w1 .rw > .cv, .w1 .rw > i { grid-area: cv; }
.w1 .vs { grid-area: vs; display: flex; flex-wrap: wrap; gap: 0 14px; font-size: 13px; color: var(--mu); } .neo.w1 .rw.kid { padding: 4px 16px 8px; }
.w1 :is(.dt, .nt, .ft) { padding-left: 16px; padding-right: 16px; } .w1 .mv { display: none; } .w1 .ml { font-size: 11px; } .w1 .msg { padding: 24px 16px; }
@media (prefers-reduced-motion: reduce) { .neo * { animation: none !important; transition: none !important; } }
`;

/* ---------- Formular ----------
 * Zeigt, was die Karte selbst gefunden hat; geschrieben wird nur, was man ändert. Alles andere aus dem YAML bleibt unberührt:
 * unbekannte Schlüssel, Zähler ohne Entität (z. B. importierte Statistik) und eigene Angaben in den Einträgen von `extra`. */
// Auswahl im Formular: jede Sprache mit ihrem eigenen Namen, aber nur, was die Karte auch kann
const VB_ED_SPR = Object.fromEntries(Object.entries({
  de: "Deutsch", en: "English", it: "Italiano", fr: "Français", es: "Español", pt: "Português", cs: "Čeština", pl: "Polski",
  sl: "Slovenščina", hr: "Hrvatski", sk: "Slovenčina", nl: "Nederlands",
}).filter(([l]) => VB_T[l]));
const VB_KEIN = "-"; // Auswahl „steckt in keinem anderen Gerät“ (ein leerer Wert gilt in ha-form als nicht gewählt)
const vbEntitaet = (id) => /^[a-z0-9_]+\.[a-z0-9_]+$/.test(id);
const vbStat = (x) => (typeof x === "string" ? x : vbObj(x) ? x.stat || x.entity : undefined);
class HausVerbraucherEditor extends HTMLElement {
  setConfig(c) { const l = vbSprache(this._h, c); vbPruefen(c, l); this._c = c; this._l = l; this._draw(); }
  set hass(h) { this._h = h; if (this._c) this._l = vbSprache(h, this._c); if (!this._prefs && !this._ruft) this._holen(); this._draw(); }
  async _holen() {
    this._ruft = true;
    try { this._prefs = (await this._h.callWS({ type: "energy/get_prefs" })) || {}; } catch (e) { this._prefs = {}; }
    this._ruft = false; this._draw();
  }
  _t(k, v) { return vbText(this._l, k, v); }
  _name(id) { return vbName(this._h, id) || id; }
  /* Alle Geräte, auch ausgeblendete, in fester Reihenfolge: erst Energie-Einstellungen, dann `extra` */
  _geraete(c = this._c) { return vbRoh(this._prefs, c, (id) => vbName(this._h, id)); }
  _form() {
    const c = this._c, G = this._geraete(), hide = vbHide(c), n = vbZahl(c.price), d = {};
    d.price_number = n == null ? undefined : n;
    d.price_entity = n != null ? undefined : (typeof c.price === "string" && c.price.trim()) || c.price_entity || undefined;
    d.extra = G.filter((g) => !g.energie && vbEntitaet(g.id)).map((g) => g.id);
    G.forEach((g, i) => {
      const p = vbFind(G, g.of);
      d[`d${i}_name`] = this._eigen(c, g.id).name; d[`d${i}_group`] = this._eigen(c, g.id).group;
      d[`d${i}_part_of`] = p && p !== g ? p.id : VB_KEIN; d[`d${i}_hidden`] = hide.has(vbKlein(g.id)) || hide.has(vbKlein(g.name));
    });
    d.title = c.title; d.max_day_kwh = c.max_day_kwh; d.language = VB_ED_SPR[c.language] ? c.language : "auto";
    return d;
  }
  /* Angaben zu einem Zähler aus `extra` (mehrere Einträge zum selben Zähler gelten nacheinander) */
  _eigen(c, id) { return Object.assign({}, ...(c.extra || []).filter((x) => vbObj(x) && vbStat(x) === id)); }
  _schema() {
    const T = (k, v) => this._t(k, v), G = this._geraete(), text = (name) => ({ name, selector: { text: {} } }), teil = (title, schema) => ({ name: "", type: "expandable", title, schema });
    const cur = (this._h.config && this._h.config.currency) || "EUR";
    return [
      teil(T("ed.sec_price"), [{ name: "price_entity", selector: { entity: { filter: [{ domain: "sensor" }, { domain: "input_number" }, { domain: "number" }] } } },
        { name: "price_number", selector: { number: { min: 0, max: 100000, step: 0.0001, mode: "box", unit_of_measurement: `${cur}/kWh` } } }]),
      teil(T("ed.sec_dev"), [{ name: "extra", selector: { entity: { multiple: true, filter: { domain: "sensor", device_class: "energy" } } } },
        ...G.map((g, i) => teil(g.name, [text(`d${i}_name`), text(`d${i}_group`),
          { name: `d${i}_part_of`, selector: { select: { mode: "dropdown", options: [{ value: VB_KEIN, label: T("ed.part_none") }, ...G.filter((x) => x !== g).map((x) => ({ value: x.id, label: x.name }))] } } },
          { name: `d${i}_hidden`, selector: { boolean: {} } }]))]),
      teil(T("ed.sec_more"), [text("title"), { name: "max_day_kwh", selector: { number: { min: 1, max: 10000, step: 1, mode: "box", unit_of_measurement: "kWh" } } },
        { name: "language", selector: { select: { mode: "dropdown", options: [{ value: "auto", label: T("ed.lang_auto") }, ...Object.entries(VB_ED_SPR).map(([value, label]) => ({ value, label }))] } } }]),
    ];
  }
  _label(x) { if (!x.name) return undefined; const g = /^d\d+_(\w+)$/.exec(x.name); return this._t(`ed.${g ? g[1] : x.name}`); }
  /* Hilfe unter dem Feld: die feste Erklärung und was die Karte selbst gefunden hat */
  _hilfe(x) {
    const o = vbAnzeige(this._h, this._c), f = (v) => this._t("ed.found", { x: v }), g = /^d(\d+)_(\w+)$/.exec(x.name || "");
    if (g) return g[2] === "group" || g[2] === "part_of" ? this._t(`ed.${g[2]}_h`) : undefined;
    if (x.name === "price_entity") {
      const q = vbPreisQuelle(null, this._prefs); if (!q) return this._t("ed.price_none");
      const w = q.entity ? vbPreisWert(this._h.states[q.entity]) : q.wert, z = w == null ? "" : `${vbJeKwh(w, o)}/kWh`;
      return f(q.entity ? `${this._name(q.entity)}${z ? ` (${z})` : ""}` : z);
    }
    if (x.name === "price_number") return this._t("ed.price_number_h", { x: vbN(0.25, 2, o) });
    if (x.name === "extra") { const l = this._geraete({}).map((d) => d.name); return `${this._t("ed.extra_h")} · ${l.length ? f(l.join(", ")) : this._t("ed.extra_none")}`; }
    if (x.name === "title") return this._t("ed.title_h", { x: this._t("title") });
    return x.name === "max_day_kwh" ? this._t("ed.max_day_kwh_h") : undefined;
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
    const c = this._c, o = this._form(), G = this._geraete(), n = { ...c }, leer = (x) => x === undefined || x === null || x === "";
    const ch = (k) => JSON.stringify(v[k]) !== JSON.stringify(o[k]) && !(leer(v[k]) && leer(o[k])), setz = (k, x) => { if (leer(x)) delete n[k]; else n[k] = x; };
    // Preis: Zahl oder Entität, das zuletzt Eingetragene gilt
    if (ch("price_number")) { setz("price", v.price_number); if (!leer(v.price_number)) delete n.price_entity; }
    else if (ch("price_entity")) { if (leer(v.price_entity)) { delete n.price; delete n.price_entity; } else if (c.price_entity && leer(c.price)) n.price_entity = v.price_entity; else { n.price = v.price_entity; delete n.price_entity; } }
    for (const k of ["title", "max_day_kwh"]) if (ch(k)) setz(k, v[k]);
    if (ch("language")) setz("language", v.language === "auto" ? undefined : v.language);
    // Weitere Zähler: entfernte Einträge fallen weg, neue kommen dazu, alle anderen bleiben, wie sie sind
    let E = [...(c.extra || [])], H = [...(c.hide || [])];
    if (ch("extra")) {
      const soll = new Set(v.extra || []), war = new Set(o.extra);
      E = E.filter((x) => !war.has(vbStat(x)) || soll.has(vbStat(x)));
      for (const id of soll) if (!G.some((g) => g.id === id)) E.push({ stat: id });
    }
    G.forEach((g, i) => {
      const f = (k) => `d${i}_${k}`, neu = {};
      for (const k of ["name", "group"]) if (ch(f(k))) neu[k] = leer(v[f(k)]) ? undefined : v[f(k)];
      if (ch(f("part_of"))) {
        const d = ((this._prefs && this._prefs.device_consumption) || []).find((x) => x && x.stat_consumption === g.id), von = (d && d.included_in_stat) || VB_KEIN, x = leer(v[f("part_of")]) ? VB_KEIN : v[f("part_of")];
        neu.part_of = x === von ? undefined : x === VB_KEIN ? "" : x; // so steht es schon in den Energie-Einstellungen
      }
      if (Object.keys(neu).length) {
        let j = E.map(vbStat).lastIndexOf(g.id);
        if (j < 0) { E.push({ stat: g.id }); j = E.length - 1; }
        for (const k of Object.keys(neu)) if (neu[k] === undefined) E = E.map((x) => { if (!vbObj(x) || vbStat(x) !== g.id || !(k in x)) return x; const { [k]: _, ...r } = x; return r; });
        const y = { ...(vbObj(E[j]) ? E[j] : { stat: g.id }) }; for (const [k, x] of Object.entries(neu)) if (x !== undefined) y[k] = x;
        E[j] = y;
        if (g.energie) E = E.filter((x) => !(vbObj(x) && vbStat(x) === g.id && Object.keys(x).length === 1)); // nur noch der Zähler: steht schon in den Energie-Einstellungen
      }
      if (ch(f("hidden"))) { // steht der Name in `hide`, bleiben andere Geräte mit diesem Namen ausgeblendet
        H = H.flatMap((x) => (vbKlein(x) === vbKlein(g.id) ? [] : vbKlein(x) === vbKlein(g.name) ? G.filter((y) => y !== g && vbKlein(y.name) === vbKlein(x)).map((y) => y.id) : [x]));
        if (v[f("hidden")]) H.push(g.id);
      }
    });
    [E, H] = this._verweise(G, this._geraete({ ...n, extra: E }), E, H);
    for (const [k, l] of [["extra", E], ["hide", H]]) if (JSON.stringify(l) !== JSON.stringify(c[k] || [])) { if (l.length) n[k] = l; else delete n[k]; }
    this._c = n; this._l = vbSprache(this._h, n); this._draw();
    this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: n }, bubbles: true, composed: true }));
  }
  /* Verweise über den Namen (part_of, hide) meinen nach einer Änderung dieselben Geräte wie vorher. Beim Tippen heißen zwei Geräte leicht
     kurz gleich: Dann, und wenn der Name verschwindet, tritt der Zähler an seine Stelle. Ein Verweis, der vorher kein Gerät traf, bleibt
     stehen, auch wenn beim Tippen eines kurz so heißt (_tot). alt, neu = Geräte vor und nach der Änderung */
  _verweise(alt, neu, E, H) {
    const tot = (this._tot = this._tot || new Set()), da = new Set(neu.map((g) => g.id)), ids = (l, r) => l.filter((g) => vbKlein(g.id) === vbKlein(r) || vbKlein(g.name) === vbKlein(r)).map((g) => g.id);
    const um = (r, a, b) => { // [r] = bleibt, sonst die Zähler
      if (String(a) === String(b)) return [r];
      if (!a.length) tot.add(vbKlein(r));
      const l = tot.has(vbKlein(r)) ? [] : a.filter((id) => da.has(id)); return l.length ? l : [r];
    };
    const eins = (l, r) => { const g = vbFind(l, r); return g ? [g.id] : []; };
    const h = H.flatMap((r) => um(r, ids(alt, r), ids(neu, r)));
    return [E.map((x) => { if (!vbObj(x) || !x.part_of) return x; const [r] = um(x.part_of, eins(alt, x.part_of), eins(neu, x.part_of)); return r === x.part_of ? x : { ...x, part_of: r }; }), String(h) === String(H) ? H : [...new Set(h)]];
  }
}

if (!customElements.get("haus-verbraucher-card")) {
  customElements.define("haus-verbraucher-card", HausVerbraucherCard);
  if (!customElements.get("haus-verbraucher-card-editor")) customElements.define("haus-verbraucher-card-editor", HausVerbraucherEditor);
  window.customCards = window.customCards || [];
  const l = vbSprache(null, null);
  window.customCards.push({ type: "haus-verbraucher-card", name: vbText(l, "card.name"), description: vbText(l, "card.desc"), preview: false, documentationURL: "https://github.com/jdeixi/ha-byd-hvs-hvm-manager#readme" });
  console.info(`%c HAUS-VERBRAUCHER %c ${VB_VERSION} `, "background:#5B5FD6;color:#fff;font-weight:600", "background:#333;color:#fff");
}
// Für die Prüfung ohne Browser (tests/haus_verbraucher_test.mjs)
if (typeof globalThis !== "undefined" && globalThis.__KARTEN_TEST) Object.assign(globalThis.__KARTEN_TEST, { VB_T, vbSprache, vbText, vbAnzeige, vbN, vbKwh, vbWatt, vbPct, vbGeld, vbJeKwh, vbMonat, vbTag, vbKey, vbMonthStart, vbPeriod, vbSources, vbPreisQuelle, vbPreisWert, vbRoh, vbDevices, vbClean, vbMerge, vbOldest, vbEntry, vbHouse, vbRank, vbSeries, vbCompare, vbCompareText, vbSentence, HausVerbraucherCard, HausVerbraucherEditor });
