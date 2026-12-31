# Änderungen

## 2.0.0b28 (Vorabversion, nicht an einer Anlage getestet)

Nach dem Update: Home Assistant neu starten und die Seite im Browser neu laden.

Geändert:

- **Akku nicht erreichbar:** Helfen Netzwerkkabel, Be Connect und Adresse nicht, nennen der Hinweis unter „Reparaturen“ und die Anleitung
  jetzt auch den Neustart des Akkus. Wie das geht, steht in der Anleitung des Akkus.

Behoben:

- **Fenster „Paket“, Zeile „Blueprints“:** Dort stand immer „nicht gebraucht“, auch wenn noch Automationen aus 1.x steuern. Jetzt steht dort,
  wie viele davon noch an sind.

## 2.0.0b27 (Vorabversion, nicht an einer Anlage getestet)

Nach dem Update: Home Assistant neu starten und die Seite im Browser neu laden.

Diese Fassung enthält auch alles aus dem Kartenpaket 1.80.0 und 1.80.1.

Neu:

- **Einspeisepreis, der sich ändert (z. B. Börsenpreis):** Statistik, Heatmap und Akku-Bilanz rechnen jede Stunde mit ihrem Preis. Bisher
  galt der Preis von jetzt für alle Tage. Mit fester Vergütung ändert sich nichts.
- **Kapazität, auch wenn der Akku nur fast leer wird:** Beendet zum Beispiel die Entlade-Bremse das Entladen, gab es nie eine neue Zeile.
  Jetzt zählt das als ungefähre Messung, mit „≈“ und hohlem Punkt. Fehlt lange eine genaue Messung, sagt die Karte, woran es liegt. Der
  Sensor „Nutzbare Kapazität“ und die Frühwarnung bleiben, wie sie sind.

Geändert:

- **Reihenfolge der Preise, bitte beachten:** Überall gilt jetzt zuerst der Festpreis der Karte, dann der Sensor der Karte, dann die
  Energie-Einstellungen. Hast du in der Statistik einen Festpreis und auch einen Preis-Sensor, stehen dort nach dem Update andere Euro-Werte.
- **Alles zurücksetzen:** Was du währenddessen wieder einschaltest oder neu startest, bleibt an und wird am Ende genannt. Bisher konnte es
  nach 5 Minuten beendet werden. Die Karte zeigt das Ergebnis 30 Minuten lang, auch nach dem Neuladen der Seite.
- **Vollladen, wenn 2.0 nur erinnern kann:** Die Karten sagen jetzt „erinnert nur“ und wann die Meldung kommt. Das gilt auch, wenn die
  Stufe noch auf „Aus“ steht. Neo 3 hat dafür eine eigene Gruppe „Erinnert nur“.
- **Kalibrierhilfe mit HVM:** „Durchgang fertig unter“ 3,14 V passt für HVS und HVM. Die Anleitung nannte für die HVM bisher 3,17 V.

Behoben:

- **Laden & Halten ohne Netzladen:** Stand der Akku beim Start fast genau auf der Reserve, hob 2.0 die Reserve später einmal bis zum
  Ladestand an. Jetzt bleibt sie auf dem Stand vom Beginn. Der Helfer „Reserve vorher“ steht dann zum Beispiel auf 50,4 statt 50.
- **Laden & Halten, gescheiterter Start:** Ließ sich danach auch die Reserve nicht zurückstellen, ersetzte eine zweite Warnung die erste, und
  der eigentliche Grund war weg. Außerdem endete ein inzwischen selbst gestartetes „Laden aus Netz“. Beides passiert nicht mehr.
- **Akku-Steuerung, gleich nach „Entladen“:** Begrenzte in den Sekunden danach eine andere Funktion über den Steuermodus, etwa die Lade-Bremse,
  hob die Akku-Steuerung das einmal wieder auf. Jetzt bleibt die Begrenzung stehen.
- **Akku-Bilanz mit mehreren Akkus:** Sie teilte die Energie aller Akkus durch die Größe des BYD und zeigte zu viele Vollzyklen. Jetzt nimmt sie
  die Zahl aus dem BYD selbst, sonst steht dort „–“. Sind mehrere Akkus zusammengezählt, steht es dabei.
- **Tagesarchiv nach dem Ausbau eines Moduls:** Ab dem zweiten Tag fehlten alle Tage. Jetzt zählt für jeden Tag, welche Module es da gab.
- **„Rückstand je Modul“ nach dem Ausbau eines Moduls:** Der Sensor lieferte rund zehn Tage lang nichts. Jetzt lernt er etwa einen Tag später
  von selbst neu. Fällt nur ein Sensor aus, bleibt das Gelernte.
- **BMS-Log, Uhr des Akkus gestellt:** Einträge von davor, die erst danach gelesen wurden, bekamen eine falsche Zeit. Jetzt stimmt sie. Schon
  gespeicherte Einträge ändern sich nicht.
- **Temperaturen in °F oder K:** Tagesarchiv und Tageslogs speicherten sie, als wären es °C. Jetzt rechnet 2.0 sie um.
- **Statistik, Sicherheit:** Eigene Namen der Prognosen kamen ungeprüft in die Seite. Stand dort HTML, konnte es fremden Code ausführen. Jetzt
  sind sie nur noch Text.
- **Vollladen mit Sungrow:** 2.0 meldete der Karte „geht mit diesem Wechselrichter nicht“, obwohl die Erinnerung funktioniert.
- **Zell- und Frühwarnung nach „Beobachten“:** Hatte 2.0 beim Beobachten schon etwas bemerkt, blieb die erste Warnung nach dem Umschalten
  auf „Aktiv“ aus, bei der Zellwarnung bis zu 6 Stunden, bei der Frühwarnung bis zu 7 Tage. Jetzt zählt nur, was wirklich verschickt wurde.
- **Ende des Netzladens bei voller Zelle:** Begrenzte die Lade-Bremse im selben Moment, schrieb die Akku-Steuerung nach 20 Sekunden noch
  einmal „auto“ und hob die Begrenzung auf, bis die Bremse sie beim nächsten Takt wieder setzte. Aufgefallen ist das in einer Probe. Ein
  echter Fronius braucht für jeden Befehl etwas Zeit, dort kam es wohl nicht vor.

## 2.0.0b26 (Vorabversion, nicht an einer Anlage getestet)

Nach dem Update: Home Assistant neu starten und die Seite im Browser neu laden.

Neu:

- **Meldungen, eigenes Ziel je Funktion:** Im neuen Menü „Meldungen“ schickst du zum Beispiel den Wochenbericht nur nach Home Assistant
  und das Vollladen aufs Handy. Ohne eigene Wahl bleibt es beim Ziel der Akku-Steuerung.
- **Spitzen kappen ohne Web-Zugang (experimentell):** Hält einen Rest im Akku für Verbrauchsspitzen zurück, nur über Modbus und ohne das
  Kunden-Passwort des Wechselrichters. Bisher gab es das nur in 1.x. Ab Werk ist es aus, und es ist noch an keinem Wechselrichter
  getestet. Die Karte „Akku-Steuerung“ zeigt es unter „Lastspitzen“ und legt den nötigen Helfer an. Die Stufe dort gilt auch dafür.
- **Hinweis „Vollladen: niemand lädt aus dem Netz“:** Steht das Vollladen auf „Aktiv“, die Akku-Steuerung aber nicht, meldete es bisher
  „lädt“, ohne dass etwas geschah. Jetzt steht das unter Reparaturen.
- **Hinweis „Helfer fehlen“:** Braucht eine eingeschaltete Funktion einen Helfer, den es nicht gibt, nennt 2.0 ihn unter Reparaturen.
- **Hinweis „Akku nicht erreichbar“:** Kommen 30 Minuten lang keine Werte vom Akku, steht das unter Reparaturen. Ist die Zellwarnung auf
  „Aktiv“, kommt dazu einmal eine Meldung. Beides braucht byd_hvs ab 0.9.0.
- **Dashboard „BYD Akku“, Reiter übernehmen:** Hast du schon eine eigene Seite mit einer Reiter-Karte, zeigt das Dashboard auf Wunsch
  genau deren Reiter mit allen Einstellungen. Das Feld „Reiter übernehmen von“ steht im Formular der Karte.
- **Akku-Karte mit mehreren Akkus:** Stehen in den Energie-Einstellungen mehrere, zählen „rein / raus“, „Wirkungsgrad“ und „Zyklen“ alle
  zusammen. Das sagt die Karte jetzt dazu. Unter „Weitere Einstellungen“ wählst du die Energiezähler dieses Akkus, dann gilt es nur für ihn.

Geändert:

- **Energiefluss, „autark“:** Rechnet jetzt wie die PV-Auswertung. Strom, der aus dem Netz in den Akku ging, zählt nicht mehr als
  eigener Strom.
- **Kostal und SMA:** Vor den Häkchen fürs Steuern bittet der Dialog dich, dich vorher im Photovoltaikforum oder auf GitHub zu melden.
- **Zurücksetzen mit mehreren Wechselrichtern:** Die Karte nimmt den Speicher-Steuermodus aus dem Dialog „Akku-Steuerung“. Bisher
  musstest du ihn bei zwei Wechselrichtern von Hand umstellen.
- **„Aktivität“ statt „Logbuch“:** Texte, Karten und Anleitungen nennen die Seite so, wie sie im neuen Home Assistant heißt.
- **Kroatisch:** Für „Ausgleich“ steht jetzt überall dasselbe Wort (uravnoteženje).
- **Anleitung:** Dort steht jetzt, wo du den Balancing-Sensor von byd_hvs findest, wenn er in der Liste fehlt.

Behoben:

- **Entlade-Bremse, Reserve umgestellt:** Hat jemand die Notstromreserve geändert, während die Bremse hielt, bremste sie bis zum nächsten
  Laden nicht mehr, auch wenn die schwache Zelle wieder zu tief sank. Jetzt gilt der neue Wert als Ausgangswert, und bei tiefer Zelle greift
  sie nach 1 bis 11 Minuten neu ein. Willst du trotzdem weiter entladen, stelle die Stufe auf „Aus“ oder „Nur beobachten“.
- **Lastspitzen, Absturz von Home Assistant:** Eine neue Monatsspitze konnte dabei verloren gehen. Jetzt wird jede sofort gesichert.
- **Sanftes Netzladen, Wechselrichter kurz weg:** War er während der Ladung kurz nicht erreichbar oder startete Home Assistant neu, vergaß
  2.0 die erreichte Stufe, und „Aus“ gab die Leistung nicht mehr zurück. Jetzt gilt die Stufe weiter bis zum Ende der Ladung.
- **Kein falscher Alarm bei mehreren Akkus:** Die Akku-Karte konnte „Statistik prüfen“ melden, obwohl alles stimmte.
- **Reiter-Karte, Sicherheit:** Das Symbol eines Reiters kam ungeprüft aus der Konfiguration in die Seite. Stand dort HTML, etwa aus einem
  fremden Dashboard, führte der Browser enthaltenen Code aus. Jetzt gilt der Wert nur noch als Symbolname.
- **Fehlermeldungen bei Kostal und SMA:** Sie nannten „fronius_modbus“, obwohl 2.0 dort selbst schreibt.
- **Zellwarnung und Frühwarnung:** Zahlen in den Meldungen haben jetzt ein Komma statt eines Punkts, außer auf Englisch.

## 2.0.0b25 (Vorabversion, nicht an einer Anlage getestet)

Nach dem Update: Home Assistant neu starten.

Neu, für Kostal und SMA:

- **Vollladen:** Von Hand endet das Laden aus dem Netz weiter bei 95 % (Kostal) bzw. 90 % (SMA). Mit einem eigenen Häkchen darf 2.0 den
  Akku alle paar Wochen nachts bis 100 % laden. Den ersten Lauf startest du mit dem Knopf „Vollladen jetzt starten (dabeibleiben)“ und
  bleibst dabei. Erst danach lädt 2.0 von selbst. Ohne das Häkchen ändert sich nichts: Das Vollladen erinnert dich nur. An einem echten
  Kostal oder SMA ist es noch nicht ausprobiert.
- **Erinnerung ans Vollladen:** Sie sagt jetzt, warum 2.0 nicht selbst lädt.

Neu, für alle:

- **Vergessene Entladesperre:** Steht der Akku-Modus auf „Automatik“ und ist das Entladen seit 6 Stunden gesperrt, ohne dass Laden &
  Halten dahintersteht, kommt einmal eine Meldung. Gelöst wird die Sperre nicht, sie kann gewollt sein, etwa während das Auto lädt. Im
  Handbetrieb kommt nichts.
- **Kalibrierhilfe, Leistung nicht angenommen:** Nahm der Wechselrichter die Entladeleistung nicht an, entlud der Akku ohne diese Grenze,
  und das stand nur im Protokoll. Jetzt kommt nach gut 10 Minuten einmal eine Meldung.
- **Spitzen kappen und Einspeisen, fremder Zielwert:** Steht im Eigenverbrauch schon ein eigener Zielwert, tun beide nichts. Das zeigte
  nur die Karte. Jetzt kommt nach 10 Minuten einmal eine Meldung.
- **Neuere Firmware von BYD (Akku-Info):** Ist in byd_hvs die Firmware-Prüfung eingeschaltet und bietet BYD eine neuere an, steht das
  jetzt in der Zeile „Firmware BMU / BMS“. Ab Werk ist die Prüfung aus, dann bleibt alles wie bisher. Einschalten: siehe Anleitung,
  „Neuere Firmware von BYD anzeigen“.

Neu, nur für Kostal:

- **Wann wieder auf „Intern“:** Nach jedem Test, der etwas geschrieben hat, steht im Logbuch, ab wieviel Uhr du den Kostal wieder auf
  „Intern“ stellen darfst. Zu früh umgestellt, blieben an einem Kostal vermutlich beide Grenzen (1038, 1040) für „Extern“ auf 0 stehen.
- **Grenzen nach dem Test prüfen:** Ist die Wartezeit vorbei, liest 2.0 die beiden Grenzen und sagt im Logbuch, ob sie wieder offen
  sind.
- **Knopf „Kostal-Grenzen zurückstellen“:** Er schreibt einmal Sollwert 0 und die Grenzen von vor dem letzten Test. An einem echten
  Kostal ist er noch nicht ausprobiert.
- **Dasselbe nach dem Steuern von Hand:** Endet ein Befehl, sieht 2.0 nach der Wartezeit still nach, ob beide Grenzen wieder offen
  sind, und schreibt nur etwas ins Logbuch, wenn nicht. Nach „Kostal-Steuerung sofort beenden“ steht dort auch, ab wieviel Uhr du den
  Kostal wieder auf „Intern“ stellen darfst.

Behoben:

- **Kostal-Gerätetest, Teil 1:** Kamen nur Sperren und Grenzen dran, etwa ohne das Häkchen fürs Netzladen, blieben am Ende die 500 W aus
  dem Test als letzter Befehl stehen. Jetzt schreibt 2.0 am Schluss einmal die Grenzen von vorher.
- **Einspeisen, Pause „von Hand“:** Hast du den Zielwert selbst geändert, ruht das Einspeisen bis zum Ende des Zeitfensters. Fiel die
  Vorhersage dabei kurz aus oder sank sie unter die Grenze, vergaß es die Pause und speiste gleich wieder ein. Jetzt bleibt sie.
- **Ladesperre, Neustart kurz nach dem Ende:** Hast du Laden & Halten innerhalb von 15 Sekunden nach dem Ende neu gestartet, erbte der
  neue Lauf die Ladesperre, und der Akku lud nicht. Bei „Modul nachrüsten“ konnten Ziel und Ladesperre verloren gehen. Jetzt gilt nur
  noch, was du für den neuen Lauf wählst.
- **Ladesperre bleibt nicht mehr hängen:** Kam der Befehl zum Sperren verspätet am Wechselrichter an und startete Home Assistant gleich
  nach dem Ende neu, blieb das Laden ohne Meldung gesperrt. Jetzt löst 2.0 es danach von selbst.
- **Stufen und Werte überstehen einen Absturz (Karte):** Home Assistant merkt sich Helfer nur alle 15 Minuten. Stürzte es kurz nach einer
  Änderung in der Karte ab, war die eben gewählte Stufe wieder die alte. Jetzt sichert die Karte kurz nach der letzten Änderung.
- **Lade-Grenze:** Ist das Entladen gesperrt, nannte die Statuszeile immer „Laden & Halten“ als Grund. Jetzt nur noch, wenn es stimmt.
- **Dauerverlust, klarerer Text (Rückstand je Modul):** Statt „lernt, Tag 6/21“ steht dort „lernt, Messungen über 6 von 21 Tagen“.
  Gezählt werden die Tage zwischen den Messungen, nicht die Kalendertage. Gerechnet wird wie bisher.
- **PV-Karten ohne Energie-Dashboard:** Ist in Home Assistant noch keines eingerichtet, sagen die Karten das jetzt und zeigen, wo es geht.
- **Anleitung:** Dort steht jetzt, welche Befehle beim Steuern von Hand an echten Geräten schon gewirkt haben.

## 2.0.0b24 (Vorabversion, nicht an einer Anlage getestet)

Nach dem Update: Home Assistant neu starten. Am besten nicht, während das Vollladen oder die Entlade-Bremse gerade eingreift.

Behoben:

- **Vollladen, Start klappt nicht:** Nahm ein Helfer seinen Wert nicht an, meldete das Vollladen „nicht gestartet“, ließ aber das Ziel
  auf 100 % und die eigene Leistung und Höchstdauer stehen. Der nächste Versuch hielt diese Werte dann für deine. Jetzt stellt es alles
  zurück, bevor es das meldet. Sind die drei Werte gerade nicht lesbar oder fehlt der Helfer „Akku Vollladen Merker“, startet es gar
  nicht erst und sagt es dir.
- **Vollladen, Zurückstellen am Ende klappt nicht:** War ein Helfer in diesem Moment nicht lesbar, blieb zum Beispiel das Ziel auf
  100 %, und die Meldung sagte trotzdem „wieder wie vorher“. Jetzt nennt sie, was noch fehlt, und das Vollladen versucht es alle 10
  Minuten wieder, höchstens 12 Stunden lang. Was du inzwischen selbst verstellt hast, bleibt. Dasselbe gilt, wenn Home Assistant
  mittendrin neu startet.
- **Vollladen, Zelle schon vorher zu hoch:** Lag die höchste Zelle schon beim Start über der Bremsspannung (Vorgabe 3,45 V), senkte das
  Vollladen die Leistung nicht, und über der Abbruchspannung (Vorgabe 3,70 V) brach es nicht ab. Das BMS schützt die Zellen in jedem Fall
  selbst. Jetzt greift beides nach etwa zwei Minuten.
- **Entlade-Bremse ohne Merker:** Fehlte der Helfer „Akku Entlade-Bremse Merker“ oder war er zu kurz, hob sie die Notstromreserve an und
  stellte sie nie zurück. Jetzt greift sie dann nicht ein und schreibt den Grund ins Logbuch. Geht der Merker erst während eines
  Eingriffs verloren, gibt sie trotzdem frei, kennt den alten Wert aber nicht: Dann steht im Logbuch, dass du die Reserve von Hand
  einstellen musst.
- **Zeitplan, Winter-Schonung und Ausgleichs-Halten:** War der Text im Helfer „Akku Vollladen Merker“ beschädigt, liefen die
  drei nicht mehr, bis das Vollladen ihn wieder schrieb. Jetzt zählt er dann als leer.
- **Nur beobachten:** Fehlte so ein Merker-Helfer oder war er zu kurz, tat 2.0 so, als wäre der Wert gespeichert, und schrieb Eingriffe
  auf, die es mit „Aktiv“ nicht gäbe. Jetzt steht auch beim Beobachten der Grund da.

## 2.0.0b23 (Vorabversion, nicht an einer Anlage getestet)

Nach dem Update: Home Assistant neu starten und die Seite einmal ganz neu laden (Strg+F5, Mac: Cmd+Shift+R; in der App
Frontend-Cache zurücksetzen).

Behoben:

- **Strompreis-Sensoren in ct/kWh oder EUR/MWh** (Akku-Bilanz 0.6.6, PV-Statistik 0.8.4, MPPT-Heatmap 0.8.8, auch in der PV-Auswertung):
  - **Einspeisung:** Die Karten nahmen den Preis eines Sensors als Betrag je kWh, egal in welcher Einheit. Aus 8 ct/kWh wurden 8 €.
    Erlös und Ersparnis waren dadurch viel zu hoch.
  - **Bezug:** Home Assistant liest ct/kWh als €/kWh und führt die Kosten 100-mal zu hoch. Die Karten haben das übernommen. Jetzt
    stellen sie es richtig, auch für frühere Tage. Das Energie-Dashboard von Home Assistant zeigt weiter den falschen Betrag, am
    besten ist darum ein Sensor in €/kWh.
  - Sensoren in €/kWh und feste Preise ergeben dasselbe wie bisher.
- **Kostal und SMA steuern:** Konnte der Gerätetest das Netzladen nicht zeigen, weil der Akku vorher schon ähnlich stark lud, nannte der
  Hinweis ein Häkchen, das längst gesetzt war. Jetzt sagt er, wann du den Test noch einmal starten sollst.
- **Alte Karten kamen den neuen zuvor:** Sind die Karten von 1.x noch einzeln eingetragen, lief bei langsamem Netz manchmal die alte
  statt der neuen. Der Browser merkt sich die Karten von 2.0 jetzt bis zum nächsten Update, damit sind sie rechtzeitig da. Nur beim
  ersten Aufruf nach einem Update kann es noch vorkommen. Lade die Seite dann ganz neu.
- **Nur beobachten:** Weicht 2.0 einmal von der alten Automation ab, rechnete es manchmal bis zum nächsten Neustart mit seinem eigenen
  gedachten Merker weiter. Jetzt gilt wieder der echte, sobald ihn die alte Automation ändert.

Anleitungen:

- Stand der Proben beim Steuern von Kostal und SMA: Das Netzladen lief einmal kurz an einem echten SMA, alles andere nur an
  nachgebauten Geräten.

## 2.0.0b22 (Vorabversion, nicht an einer Anlage getestet)

Nach dem Update: Home Assistant neu starten und die Seite einmal ganz neu laden (Strg+F5, Mac: Cmd+Shift+R; in der App
Frontend-Cache zurücksetzen).

Neu:

- **Laden & Halten: einmal bei 100 % halten.** Die Notstromreserve eines GEN24 geht nur bis 95 %, bei Ziel 100 % hielt der Akku darum
  bei 95 %. Liegt das Ziel darüber, fragt die Karte jetzt beim Start: „Entladen sperren, 100 % halten“ gilt nur für diesen einen
  Lauf, „Mit Reserve starten“ hält wie bisher. Ob der Wechselrichter den Akku bei Stromausfall trotz Sperre freigibt, ist nicht
  getestet. Gefragt wird, wenn 2.0 selbst steuert (Laden & Halten auf „Aktiv“) oder noch eine alte Automation ab Paket 1.78.0. An
  einer echten Anlage ist das in 2.0 noch nicht gelaufen.
- **Neo 3 (0.5.8), „Zellen heute“:** Der Ausgleich zeigt sich dort jetzt so, wie du es unter **Alle Werte** eingestellt hast, als
  Punkt über der Zelle oder als Balken darin.
- **Vollladen: Feld „Ladestand des BMS (%)“ im Dialog,** unter „Helfer und Sensoren“ (aufklappen). Steht in deiner Akku-Steuerung
  der Ladestand des Wechselrichters, trag hier den von byd_hvs ein. Ob der Akku ganz voll ist, weiß nur das BMS; bisher konnte
  „Der Akku ist voll“ dann etwas zu früh kommen. Bleibt das Feld leer, gilt wie bisher der aus der Akku-Steuerung. Richtest du
  „Vollladen“ nach dem Umzug von 1.x zum ersten Mal ein, steht dort schon der Ladestand deiner alten Automation. Bist du mit einer
  früheren Vorabversion umgezogen und hast sie schon gelöscht, sieh nach, ob dort der von byd_hvs steht.
- **Hinweis bei zwei verschiedenen Ladestand-Sensoren:** Liest das Ausgleichs-Halten einen anderen Ladestand als die Akku-Steuerung,
  steht das unter **Einstellungen → Reparaturen**, wenn auch Laden & Halten in 2.0 an und die alte Automation dafür aus ist. Steht das
  Ausgleichs-Halten in der Karte auf „Aus“, kommt er nicht. Schon 1 Punkt Unterschied kann genügen, und der Durchgang kommt nicht ins
  Fenster oder bricht ab. Mit „Ziel selbst suchen“ kann der Akku dadurch auch kurz aus dem Netz laden.
- **„Modul getauscht am“** unter **Konfigurieren → Allgemein**: Wurde ein Modul gegen ein gleiches getauscht, trag den Tag ein.
  „Schwächstes Modul“, „Ausgleich aufgeholt“ und „Rückstand je Modul“ zählen dann nur, was danach kam. Von selbst kann 2.0 so
  einen Tausch nicht erkennen. Hast du den Tag schon in 1.x eingetragen, kommt er beim Umzug mit.
- **Umzug, Namen der Sensoren:** Wählst du im letzten Fenster einen Raum, benennt Home Assistant die Sensoren ohne Hinweis um, und
  Karten und Automationen finden sie nicht mehr. Beide Dialoge warnen jetzt davor. Ist es doch passiert, kommt unter **Einstellungen →
  Reparaturen** ein Hinweis: Dort holst du die alten Namen zurück oder behältst die neuen. Das geht nur, wenn du mit dieser Fassung
  oder einer neueren umziehst. Für früher Umgezogene steht der Weg von Hand in der [Anleitung](docs/anleitung.md).
- **Sensor von 2.0 umbenannt:** Die Einstellungen von 2.0 folgen dem neuen Namen, und laufende Funktionen lesen ihn gleich weiter.
  Bisher blieb der alte Name stehen, und die Funktion fand ihren Sensor nicht mehr.
- **Umzug, Ladesperre:** Läuft die alte Automation für die Ladesperre noch, ist ihr Abschnitt im Dialog „Laden & Halten“ jetzt
  aufgeklappt. Bisher übersah man ihn leicht.
- **„Helfer anlegen“ in allen zwölf Sprachen:** Neue Helfer bekommen ihren Namen in der Sprache der Karte, bisher waren sie außer
  auf Deutsch immer englisch. Schon angelegte behalten ihren Namen, die Entitäts-IDs sind überall gleich.
- **Karten Akku-Steuerung 0.63.1 und Akku-Zellen 0.55.1** aus 1.x 1.79.1: Fehlt der Helfer für die Ladeleistung, steht „–“ statt
  „0 W (0,00 C)“. Die Statuszeile des Ausgleichs-Haltens nennt die Suche auch nach dem ersten Durchgang. Führt 2.0 eine Funktion
  aus, zeigen die Feineinstellungen nicht mehr die Werte der ausgeschalteten Automation von 1.x, sondern sagen, wo sie jetzt stehen.
- **Logbuch-Zeilen mit Kennung:** Zu jeder Zeile der Automatiken merkt sich 2.0, ob es ein Eingriff, ein „hätte“, eine Warnung oder nur
  eine Auskunft war. Prüfstand und Rückblick der Karte „Akku-Steuerung“ richten sich danach und nicht mehr nach dem Wortlaut. Zeilen
  von vor dem Update zählt sie wie bisher. Beobachtet 2.0 das Vollladen nur, zählt jetzt auch dessen Start als „hätte“.
- **Vollladen, Vorankündigung:** Sie kommt jetzt auch, wenn gerade Laden & Halten oder „Laden aus Netz“ läuft, mit dem Zusatz, dass es
  bis dahin beendet sein muss. Bisher fiel sie dann ohne Hinweis aus. Lädt der Akku gerade auf 100 %, kommt keine.

Behoben:

- **Kurze Ausfälle der BYD-Sensoren:** Ab byd_hvs 0.9.0 sind nach jeder fehlgeschlagenen Abfrage alle BYD-Sensoren bis zur nächsten
  „nicht verfügbar“: bei 30 Sekunden Abstand rund 20 bis 40 Sekunden, bei der Vorgabe von byd_hvs gut 10 Minuten. Einige Funktionen
  werteten das als leeren Akku oder als erledigt. Jetzt gilt bis zu 15 Minuten lang: Was läuft, läuft weiter, und nichts Neues
  beginnt. Danach endet es geordnet. Schaltest du selbst aus, gilt das sofort.
  - Lade-Grenze: Sie löste sich und begann gleich wieder.
  - Spitzen kappen und Einspeisen: Beides endete mitten in der Spitze oder im Zeitfenster.
  - Sanftes Netzladen mit „Leistung je Turm“: Bei mehreren Türmen fiel die Leistung auf die für einen Turm.
  - Ausgleichs-Halten: Fiel die Prüfung des Fensters in einen Ausfall, galt es als verfehlt.
  - Lade-Bremse und Kalibrierhilfe: Sie warteten nur 10 Minuten. Bei der Vorgabe von byd_hvs reichte das nicht ganz.
- **Absturz von Home Assistant:** Home Assistant merkt sich Helfer nur alle 15 Minuten und beim normalen Beenden. Stürzte es kurz nach
  einem Eingriff ab, wusste 2.0 danach nichts mehr davon: Die angehobene Notstromreserve, die Ladegrenze oder die Sperre blieb
  stehen, oder etwas schon Beendetes begann wieder. Jetzt sichert 2.0 den Stand zu Beginn und, wo nötig, am Ende eines Eingriffs gleich.
  Beim Beobachten sichert es nichts. Fällt genau in dieser Sekunde der Strom aus, kann der Stand trotzdem fehlen.
- **Laden & Halten, Ladestand beim Start oder am Ladeende nicht lesbar:** Es setzte dann das Ziel als Notstromreserve, auch wenn der
  Akku tiefer stand, und der Wechselrichter lud aus dem Netz nach. Jetzt wartet es bis zu 3 Minuten. Bleibt der Ladestand weg, startet
  es nicht und meldet das. Endet gerade das Laden oder hebst du das Ziel an, bleibt die Reserve, wie sie ist. Startet Home Assistant
  neu, während der Start wartet, meldet es „Der Start wurde unterbrochen“ und schaltet sich aus.
- **Laden & Halten, alte Reserve nach einem gescheiterten Start:** Schaltest du es beim Nachladen aus und gleich wieder ein und der
  neue Start klappt nicht (Ladestand nicht lesbar oder „Halten bis“ nicht in der Zukunft), blieb die Notstromreserve in seltenen
  Fällen bis zu 15 Minuten oben, und der Akku entlud sich nicht. Jetzt steht sie gleich wieder auf dem alten Wert. Es kommt eine
  Meldung statt zwei.
- **Entlade-Bremse, angehobene Notstromreserve blieb stehen:** Manchmal vergaß die Bremse den Wert von vorher zu früh, etwa wenn du
  Laden & Halten währenddessen aus- oder kurz einschaltest oder die Reserve erst nach mehr als einer Minute am Wechselrichter ankam.
  Jetzt merkt sie ihn sich, bis die Reserve 5 Minuten lang richtig steht. So lange, meist 5 bis 15 Minuten nach dem Lösen, macht auch
  „Reserve nachführen“ noch Pause.
- **Lade-Bremse nach „Laden aus Netz“:** Endete das Laden, während die Zellspannung schon hoch war und die PV weiterlud, konnte „auto“
  ihre Begrenzung gleich wieder aufheben, bis sie nach etwa einer halben Minute noch einmal eingriff. Jetzt kommt „auto“ zuerst.
- **Kalibrierhilfe:** Scheiterte beim Beginn das Schreiben der Entladeleistung, blieb die Begrenzung am Wechselrichter stehen, und
  niemand löste sie. Jetzt schreibt sie die Leistung in den nächsten 10 Minuten noch einmal und löst am Ende in jedem Fall.
- **Lastspitzen, Netzladen begrenzen:** War der Steuermodus beim Laden kurz nicht lesbar, etwa nach einem Neustart, vergaß 2.0, dass es
  die Ladeleistung gesenkt hatte. Der Akku lud dann bis zum Ende so langsam weiter. Jetzt hebt es sie wieder an.
- **„Alles zurücksetzen“:** War der Steuermodus gerade nicht lesbar oder reagierte der Wechselrichter nicht, vergaß 2.0 trotzdem, dass
  Laden & Halten oder die Kalibrierhilfe gesperrt hatte. Die Sperre blieb, und nichts löste sie mehr. Jetzt bleibt das gemerkt, bis sie weg
  ist. Lässt sich eine Stufe nicht ausschalten, versucht es 2.0 noch einmal und nennt sie sonst unter „nicht alles“.
- **„Rückstand je Modul“** maß manchmal fast 0 Ah, obwohl ein Modul zurücklag. Das passierte, wenn eine Ladung erst bei rund 60 %
  begann. Solche Ladungen zählen nicht mehr, auch dann nicht, wenn der Ladestrom später noch einmal kurz einbricht. Ein so entstandener
  Wert von früher bleibt gespeichert, die nächsten Messungen gleichen ihn aus.
- **Karte „Akku-Steuerung“:** Der Prüfstand sagte „kein Eingriff nötig“, auch wenn die Funktion beim Beobachten eingegriffen hätte. Jetzt
  steht dort „schaltet nicht“ oder an wie vielen Tagen sie eingegriffen hätte. Änderst du bei Lastspitzen, Einspeisen oder Lade-Grenze zwei
  Werte schnell nacheinander, bleiben jetzt beide. Mit `hold: false` und eingeblendetem Zeitplan stürzt sie nicht mehr ab.
- **Neo 3, Fenster „Paket“ in der Steuerung:** Es ließ sich weder scrollen noch mit ✕ schließen, nur mit Esc. Jetzt geht
  beides.
- **Fenster „Paket“ nach dem Umzug:** Standen Karten von 1.x noch einzeln unter Ressourcen, meldete es jede orange als „mehrfach
  geladen“. 2.0 bringt sie selbst mit, es läuft immer nur eine. Jetzt ist das ein grauer Hinweis, der die Einträge nennt, die weg können.
- **Weg zu den Energie-Einstellungen:** Vier Karten (Grundlast, Verbraucher, Einstrahlung und Neo 3) nannten den Weg, den es in neuen
  Fassungen von Home Assistant so nicht mehr gibt. Jetzt steht dort „Einstellungen → Dashboards → Energie → ⋮ → Bearbeiten“.
- **SMA steuern, „Entladen“ gesperrt:** Lief der Schritt im Gerätetest schon, konnte aber nichts zeigen, nannte der Hinweis trotzdem das
  Häkchen, das längst gesetzt war. Jetzt sagt er, was fehlt: Teil 1 noch einmal, wenn der Akku mit Sonne lädt oder das Haus weniger
  als 200 W braucht.
- **Leistungssensor in kW oder MW:** Hast du ihn in Home Assistant umgestellt, nahmen Tagesarchiv und Tageslogs die Zahl trotzdem als
  Watt. Jetzt rechnen sie um. Schon geschriebene Tage ändern sich nicht.
- **„Rückstand je Modul“** blieb leer, wenn nach einem Umbau Module mit einer anderen Zahl an Zellen im Turm steckten.
- **Karten in anderen Sprachen:** Steht Home Assistant auf einer Sprache, die es hier nicht gibt, etwa Schwedisch, waren sieben Karten
  deutsch. Jetzt sind alle englisch. Willst du weiter Deutsch, trag in der Karte `language: de` ein.
- **Karten, „Zurück“ im Browser:** Ein offenes Fenster, etwa „Paket“ oder die Einzelheiten eines Moduls, blieb unsichtbar offen,
  wenn man mit „Zurück“ den Reiter wechselte. Danach reagierte die Seite auf keinen Klick mehr. Jetzt schließt es sich.
- **Laden & Halten nach einer hängenden Entladesperre:** Ließ sie sich am Ende eines Laufs nicht lösen, hielt der nächste ebenfalls über
  die Sperre, auch wenn er über die Notstromreserve halten sollte, etwa im Zeitplan. Jetzt löst der Start sie zuerst. Geht das
  nicht, startet er nicht und sagt, warum. Das Netzladen nach Strompreis wartet, bis sie gelöst ist.
- **Laden & Halten, Reserve nachholen:** Kam eine Änderung des Ziels nicht am Wechselrichter an, weil der Web-Zugang gerade weg war,
  blieb die Notstromreserve bis zum Ende auf dem alten Wert. Jetzt versucht es 2.0 alle 15 Minuten noch einmal. Weiter angehoben wird
  nur mit Netzladen und nur, wenn der Akku höchstens 5 Punkte unter dem Ziel oder mindestens 10 über der Reserve steht. Sonst sagt
  die Meldung, dass du das Ziel noch einmal ändern musst. Zwei Folgen: Stellst du die Reserve im Halten selbst über das Ziel, geht
  sie nach höchstens 15 Minuten zurück. Und lädt die Sonne nach einem vorzeitig beendeten Netzladen weiter, zieht das Halten bis zum
  Ziel mit.
- **Laden & Halten, Ladestand nicht lesbar:** Ging das erste Anheben verloren und war der Ladestand beim nächsten Versuch gerade nicht
  lesbar, wurde das Ziel selbst als Reserve gesetzt, und der Akku lud aus dem Netz, auch ohne Netzladen. Jetzt wartet 2.0.
- **Laden & Halten, Ende:** Verpasst 2.0 die Endzeit doch einmal, beendet die nächste Prüfung das Halten nach höchstens 16 Minuten
  („Zeit abgelaufen, nachgeholt“). Und kommt der Befehl zum Sperren des Entladens erst wenige Sekunden nach dem Ende an, wird die
  Sperre wieder gelöst.
- **Ladesperre beim Halten:** Startete Home Assistant genau beim Sperren neu oder kam der Befehl erst nach dem Ende an, konnte die
  Sperre stehen bleiben, und der Akku lud nicht mehr. Jetzt löst sie sich auch dann. Startest du gleich nach dem Ende neu, bleiben dein
  neues Ziel und die Ladesperre stehen, auch wenn der Wechselrichter langsam antwortet. Eine Sperre, die schon vorher von Hand gewählt
  war, wird mit übernommen und am Ende gelöst. Ist der Steuermodus am Ende nicht lesbar, gilt sie nicht mehr als gelöst, sondern es
  geht weiter, sobald er wieder da ist.
- **Zeitplan und Winter-Schonung** warten mit dem Start, solange Laden & Halten eine Entladesperre noch nicht lösen konnte. Bisher lehnte
  Laden & Halten den Start ab, und das Zeitfenster fiel aus.
- **Akku-Leistung bei anderen Namen von byd_hvs.** Heißt der Sensor nicht `sensor.byd_power`, etwa mit der Seriennummer im Namen,
  fand ihn bisher nur das Ausgleichs-Halten. Lade-Bremse, Lade-Grenze, Entlade-Bremse, Laden & Halten, Ladesperre und
  Kalibrierhilfe rechneten ohne ihn, die Kalibrierhilfe auch ohne die Akku-Spannung. Jetzt finden ihn alle, und die Dialoge
  zeigen ihn an. **Steht bei dir eine davon auf „Aktiv“ und fehlte ihr der Sensor, greift sie ab jetzt ein, wo sie vorher
  nichts tat.** Einen selbst eingetragenen Sensor lässt 2.0, wie er ist. Hast du zwei Akkus in byd_hvs, gilt der, dessen Zellen 2.0
  zeigt.
- **Logbuch beim Beobachten:** Manche Zeilen lasen sich wie ein Eingriff („bremst: Notstromreserve 5 → 12 %“), obwohl 2.0 nur
  beobachtet. Jetzt steht „(nur beobachtet)“ oder „(2.0 beobachtet)“ dahinter. Auch der alte Wochenbericht von 1.x zählt sie nicht
  mehr als Eingriff.
- **Beobachten neben der alten Automation:** War sie noch an, kam sie 2.0 oft einen Augenblick zuvor. Im Logbuch fehlten dann
  Zeilen von 2.0, und einzelne waren falsch: Das sanfte Netzladen schrieb „Netz-Ladeleistung wieder …“ statt „senkt …“, Vollladen
  „heute nicht gestartet“, während die alte Automation gerade lud, Reserve nachführen „senkt“, obwohl die Entlade-Bremse die
  Reserve hielt, und der Wochenbericht zählte „Laden aus Netz“ zu selten. Jetzt schreibt 2.0 auf, was es selbst getan hätte. Kleine
  Unterschiede bleiben möglich: 2.0 rechnet dafür bis zu eine halbe Sekunde früher und wartet beim Beobachten nicht auf den
  Wechselrichter. Deshalb kann eine Zeile auch einmal eine Minute vor der alten stehen. An „Aktiv“ ändert sich nichts.
- **Diagnosedaten:** Heißen die Sensoren von byd_hvs mit der Seriennummer des Akkus, stand die Nummer als Teil ihrer IDs in der
  Datei. Jetzt steht dort „`<Kennung>`“, ebenso bei den meisten IDs anderer Geräte mit einer MAC-Adresse oder einer anderen
  langen Kennung im Namen, auch in Fehlertexten. Kurze Kennungen und solche mit wenigen Ziffern können stehen bleiben: Sieh die
  Datei kurz durch, bevor du sie weitergibst. Auch der Ordner der Tageslogs fehlt jetzt in jeder Meldung ganz, selbst wenn das Feld
  inzwischen leer oder geändert ist, ebenso andere Ordner in Fehlertexten und, bei einer Datenbank auf einem anderen Rechner,
  dessen Name und der Benutzer. Zahlen mit vielen Nachkommastellen und die Versionen bleiben lesbar.
- **Nach einem Gerätetest** (Kostal, SMA) standen in den Diagnosedaten noch die alten Gründe, warum 2.0 nicht steuern darf, solange
  „2.0 darf diesen Akku steuern“ aus ist. Jetzt stimmen sie gleich nach dem Test. Gesteuert wird ohne das Häkchen weiterhin nichts.
- **Vollladen** konnte „Beendet ohne 100 %“ melden, obwohl der Akku voll war, etwa wenn die Akku-Steuerung noch als alte
  Automation lief und den Ladestand des Wechselrichters las: Der zeigt die 100 % oft einige Sekunden vor dem BMS. Fehlen dem BMS
  am Ende höchstens 5 %, wartet die Meldung jetzt bis zu 3 Minuten darauf, außer du hast selbst beendet. Das hilft dir auch, wenn
  du das neue Feld oben ausfüllst. Liest alles denselben Sensor, ändert sich fast nichts. Startet Home Assistant in diesen
  3 Minuten neu, kommt die Meldung danach. Weiß 2.0 dann nicht, ob das BMS noch 100 % gemeldet hat, steht das darin. Ist der
  Ladestand am Ende gar nicht lesbar, wartet die Meldung ebenfalls. Kommt er nicht wieder, sagt sie nach etwa einer halben Stunde,
  dass nicht bekannt ist, ob der Akku voll wurde. „Alles zurücksetzen“ wartet nicht auf sie.
- **Ausgleichs-Halten, „Ziel selbst suchen“:** War 2.0 zwischendurch eine Weile aus, konnte das Ziel über dem echten
  Ladestand liegen, und ein einzelner falscher Messwert, etwa 0 %, konnte das Ziel verstellen oder den Durchgang beenden.
  Die Anleitung sagt jetzt auch, wie viel tiefer die Suche bei einem langen Abfrageintervall anhält.
- **Kostal-Gerätetest Teil 2, „Rückgabe nach dem Entladen“:** Lief der Akku am Ende der Zeit gerade erst wieder an, stand im
  Protokoll „kein klarer Schluss“, und „Entladen sperren“ fiel weg, mit dem falschen Rat, mehr Verbrauch einzuschalten. Jetzt misst
  2.0 dort bis zu 2 Minuten länger, ebenso nach dem Loslassen. Bleibt es trotzdem unklar, nennt es den Schritt, an dem es liegt,
  und was dann hilft. Geschrieben und geurteilt wird wie bisher, darum gelten gespeicherte Ergebnisse weiter. Der Test dauert
  höchstens rund 40 statt 35 Minuten.
- **Kostal-Gerätetest bei hohem Mindest-Ladestand:** Im Dialog steht jetzt, wie 2.0 auf den nötigen Ladestand kommt, z. B. „50 %
  (Mindest-Ladestand 40 % + 10)“. Liegt der Mindest-Ladestand so hoch, dass der Test nie starten kann, riet 2.0 trotzdem zum
  Weiterladen. Jetzt sagt es, was hilft: ihn für den Test im Web-Portal tiefer stellen und danach wieder zurück.

## 2.0.0b21 (Vorabversion, nicht an einer Anlage getestet)

Nach dem Update: Home Assistant neu starten und die Seite einmal ganz neu laden (Strg+F5, Mac: Cmd+Shift+R; in der
App Frontend-Cache zurücksetzen). Meldet die Akku-Steuerung dann „Helfer des Pakets fehlen“, wähle als Admin **Ansehen →
Anlegen**: Zwei neue Helfer gehören zum Ausgleichs-Halten, ohne sie läuft alles weiter wie bisher. Hast du in 2.0 eine Funktion
auf „Aktiv“, lies unten, wo sich die Steuerung anders verhält.

Neu:

- **Neo 3, Akku** (Karte 0.5.4): „Zellen heute“ zeigt je Modul auch die aktuelle Spannung, rechts neben „unauffällig“. Sie
  ist die Summe der Zellen mit zwei Kommastellen, wie im Fenster des Moduls. Spielst du einen Tag ab, gilt sie für den gezeigten Zeitpunkt.
- **Neo 3 am schmalen Handy:** Unter der Tageskurve des Akkus stießen Uhrzeit, Höchstwert und „Jetzt“ zusammen, je nach Breite
  in bis zu zwölf Sprachen. Der Höchstwert steht dort jetzt in einer eigenen Zeile.
- **Neo 3, Steuerung:** Am Tablet und am PC blieb unter „Automatiken“ viel Platz leer, vor allem „nach Thema“. Die Gruppen verteilen
  sich jetzt so auf die Spalten, dass die Liste deutlich kürzer wird. Am Handy bleibt alles, wie es war.
- **Ausgleichs-Halten und Winter-Schonung in ganzen Prozent.** Bisher rundeten beide auf 5 %. Das Fenster des
  Ausgleichs-Haltens liegt weiter mindestens 5 % unter dem oberen Ziel, die Vorgabe bleibt 70 %. Hast du einen krummen Wert
  eingetragen, z. B. 72 %, gilt er jetzt genau so. Ist schon gesenkt, gilt eine Änderung erst beim nächsten Durchgang. Auch
  der Regler „Ziel-Ladestand“ in der Karte geht in ganzen Prozent.
- **Ausgleichs-Halten: „Ziel selbst suchen“, experimentell und ab Werk aus.** Statt auf ein festes Ziel zu senken, vergleicht 2.0
  beim Entladen jede Minute die Module und hält dort an, wo eines deutlich unter den anderen liegt. Findet es bis 65 %
  nichts, endet der Durchgang. Lädt der Akku zwischendurch, wartet die Suche, bis er wieder so tief ist wie davor. Bleibt die
  Anzeige des Ladestands stehen, hält sie nicht an, sonst könnte der Wechselrichter aus dem Netz laden. Wie viel mehr das
  bringt, ist nur gerechnet, und an einer echten Anlage lief es noch nicht. Stell die Karte darum zuerst auf „Beobachten“:
  Entlädt der Akku von selbst vom oberen Ziel (Vorgabe 80 %) bis 65 %, steht im Logbuch, wo 2.0 angehalten hätte.
- **Karten auf dem Stand des 1.x-Pakets 1.77.0:**
  - Die Karte „Akku-Steuerung“ und der Reiter „Steuerung“ von Neo 3 zeigen hinter den Lade- und Entladeleistungen des Akkus
    die C-Rate, z. B. „2,5 kW (0,20 C)“. Ausblenden mit `c_rate: false` in der Karte „Akku-Steuerung“.
  - Kostal und SMA: Nimmt 2.0 „Laden aus Netz“ oder „Entladen“ gerade nicht an, sagt die Karte „Akku-Steuerung“ das schon vor
    dem Start und nennt den Grund. Geprüft nur mit einem nachgebauten SMA.
  - In den Karten „Akku-Zellen“ und „Akku-Steuerung“ stehen Uhrzeiten mit 12 oder 24 Stunden da, wie in deinem Profil
    eingestellt.
  - Leistungssensoren in kW oder MW zeigen die Karten richtig an. Bisher stand dort „Ruhe“, obwohl der Akku lud.
  - Den Daten-Import gibt es jetzt in allen zwölf Sprachen. Am Handy ragt die Spaltenauswahl nicht mehr aus der Karte.
  - Die Menüs heißen in allen Sprachen wie in Home Assistant 2026.12, und je Sache gibt es nur noch ein Wort.
  - „Modul nachrüsten“ sagt, woran du nach dem Einbau erkennst, ob das neue Modul zu den alten passt (Anleitung: „Nach dem
    Einbau“).

Die Steuerung verhält sich in ein paar Fällen anders (gleich wie das 1.x-Paket ab 1.74.0). Das gilt für alle, die eine
dieser Funktionen in 2.0 auf „Aktiv“ haben:

- **Lade-Bremse löst nicht mehr zu früh.** Bisher genügte eine Wolke oder ein Ladestand von 99,5 %. Jetzt löst sie erst
  unter dem Freigabewert oder wenn der Akku 10 Minuten nicht geladen hat. Bei vollem Akku senkt sie weiter, wenn die Zelle
  steigt. Sie bleibt dadurch länger im Eingriff, und so lange warten Lade-Grenze, Kalibrierhilfe und das Halten über
  Entladesperre. Fällt die höchste Zellspannung kurz aus, wartet sie ab, statt zu lösen.
- **Akku-Steuerung:** Am Ende eines Modus stellt ein Lauf den Wechselrichter einmal um, statt nach der Meldung noch einmal zu
  schreiben. Ein gerade gewählter neuer Modus wird nicht mehr vom alten Ende beendet. Läuft „Laden aus Netz“ oder
  „Entladen“, stellt die 5-Minuten-Prüfung auch den entgegengesetzten Modus und eine liegen gebliebene Entladesperre
  richtig. Lässt sich der Wechselrichter nicht stellen, sagt die Meldung ehrlich, ob es von selbst weitergeht. Zusätzliche
  Aktionen nach einer Korrektur laufen auch, wenn der Meldedienst hängt.
- **Laden & Halten:** Kommt die Entladesperre erst nach dem Ende am Wechselrichter an, wird sie trotzdem gelöst. Ist er kurz
  nicht erreichbar, kommt nicht mehr gleich eine Warnung, und bei einem Fehler höchstens eine je halbe Stunde. „Jetzt
  beenden“ am Handy und jede andere Automation, die den Schalter ausschaltet, beenden auch ein laufendes Netzladen sofort.
  Bisher lud der Akku dann bis zum Ziel weiter.
- **Vollladen** wartet bis zu 5 Minuten, wenn Laden & Halten genau zur Prüfzeit endet. Bisher fiel es für diesen Tag aus.
- **Kalibrierhilfe:** Unmögliche Zellspannungen und eine kurz fehlende Akku-Leistung zählen nicht mehr als fertiger
  Durchgang.
- **Leistungssensor in kW:** Hast du beim Akku-Sensor (bei „Lastspitzen“: Netz-Sensor) die Einheit auf kW umgestellt, griffen
  die Bremsen, die Lade-Grenze, die Kalibrierhilfe und „Lastspitzen“ nie ein, und die Warnungen trotz Sperre blieben aus. Mit
  einem PV-Sensor in kW zählte der Wochenbericht Laden mit Sonne als Netzladen. Jetzt rechnen sie um. byd_hvs liefert
  Watt, da ändert sich nichts.
- **Wochenbericht:** Das Ende einer Begrenzung durch „Lastspitzen“ zählt nicht mehr als Eingriff.
- **Wochenbericht um 09:00:** Er fällt nicht mehr aus, wenn Home Assistant genau in dieser Sekunde beschäftigt ist.
- **„Neuer Versuch“ des Vollladens:** Eine Änderung im Dialog gilt jetzt sofort auch für Ausgleichs-Halten, Winter-Schonung,
  Zeitplan und Netzladen nach Strompreis. Bisher erst nach dem nächsten Neustart.
- **Meldungen in allen Sprachen** nennen Modus und Stufe wie die Karte, z. B. auf Englisch “Charge from grid” statt “Laden aus
  Netz”. Nach „Alles zurücksetzen“ steht „zusätzlich gestellt“ statt „nachgeholfen“.

## 2.0.0b20 (Vorabversion, nicht an einer Anlage getestet)

Nach dem Update: Home Assistant neu starten und die Seite einmal ganz neu laden (Strg+F5, Mac: Cmd+Shift+R; in der
App Frontend-Cache zurücksetzen). Hast du den Kostal-Gerätetest schon erlaubt, trag im Dialog die UI-Version nach (siehe
unten). Sonst ist nichts zu tun. Fronius steuert 2.0 wie bisher.

Neu:

- **Kostal und SMA von Hand steuern** (Test): Hat der Gerätetest gezeigt, dass dein Wechselrichter folgt, kannst du mit 2.0
  aus dem Netz laden, mit höchstens 500 W entladen und das Laden oder Entladen sperren. Laden geht mit so viel, wie der
  Gerätetest gezeigt hat (500, 1500 oder 3000 W). Du erlaubst es mit Häkchen im neuen Dialog „Kostal steuern“ bzw. „SMA
  steuern“, ohne sie ändert sich nichts. Dort steht auch, was noch fehlt. Bisher ist das nur an nachgebauten Geräten
  ausprobiert. (Anleitung: „Kostal oder SMA steuern“)
  - Bedienen kannst du es im Reiter „Steuerung“ (Akku-Steuerung auf „Aktiv“) oder direkt am Gerät mit „Kostal
    Speicher-Steuermodus“ bzw. „SMA Speicher-Steuermodus“.
  - Neu sind der Sensor „Kostal-Steuerung“ bzw. „SMA-Steuerung“ und zwei Knöpfe: „… sofort beenden“ und „… wieder
    freigeben“.
  - 2.0 hört von selbst auf, zum Beispiel bei fast vollem oder fast leerem Akku, nach 12 Stunden, nach 15 Minuten ohne
    Verbindung oder wenn der Akku nicht folgt. Dann meldet es sich und sagt, was zu tun ist.
  - Stellst du die Akku-Steuerung von „Aktiv“ weg, endet ein Laden oder Entladen aus dem Reiter. Stellst du den Akku-Modus
    selbst von etwas anderem auf „Automatik“, endet jeder Befehl. Steht er schon dort, wähle „Automatik“ im
    „Speicher-Steuermodus“ am Gerät. Ein Befehl endet auch, wenn Home Assistant eine Zeit lang stillstand.
  - Neue Firmware am Wechselrichter merkt 2.0 im Betrieb selbst. Es beendet den Befehl und macht eine neue Lese-Probe. Die
    alten Ergebnisse gelten dann nicht mehr, der Gerätetest ist noch einmal nötig.
  - „… sofort beenden“ beendet immer, was 2.0 selbst befohlen hat. Weiß es nach einem Neustart von keinem Befehl, schreibt der
    Knopf nichts, wenn der Gerätetest das Beenden nicht belegt oder kein Befehl frei ist. Er sperrt dann nur, und die Meldung
    sagt, warum.
  - Darf 2.0 nicht mehr steuern, während die Akku-Steuerung auf „Aktiv“ steht, meldet es das einmal mit dem Grund.
  - „Kostal-Lese-Probe starten“ bzw. „SMA-Lese-Probe starten“ geht nicht, solange ein Befehl oder ein Gerätetest läuft.
  - Der Sensor „Kostal-Steuerung“ bzw. „SMA-Steuerung“ nennt neben jedem Grund auch einen kurzen Code (`grund_code`,
    `gruende_codes`, `gesperrt_codes`), zum Beispiel für eigene Automationen.
  - Laden & Halten, Zeitplan, Vollladen und die anderen Automatiken schreiben weiter nichts an Kostal und SMA.
- **Zwölf Sprachen:** Neben Deutsch und Englisch gibt es 2.0 jetzt auf Italienisch, Französisch, Spanisch, Portugiesisch,
  Tschechisch, Polnisch, Slowenisch, Kroatisch, Slowakisch und Niederländisch, mit Dialogen, Meldungen und Karten samt
  Neo 3. Es nimmt die Sprache von Home Assistant. Die zehn neuen sind maschinell übersetzt und nicht von Muttersprachlern
  geprüft. Die Logbuch-Zeilen der Automatiken und das Protokoll des Gerätetests kommen dort auf Englisch. Neue Entitäten
  bekommen auf jedem nicht deutschen System meist englische IDs, vorhandene behalten ihre. (Anleitung: „Sprachen“)
- **Kostal und SMA: Gerätetest Teil 2** (Test), mit eigenem Knopf und nur, wenn du dabei bist. Beim Kostal prüft er, was beim
  Wechsel von einem Befehl zum nächsten geschieht. Beim SMA prüft er, ob der Wechselrichter auch mitten im Netzladen und
  Entladen von selbst wieder regelt, wenn 2.0 nichts mehr schreibt. Mit einem eigenen Häkchen lädt Teil 2 auch kurz mit 1500
  und 3000 W. Starte ihn abends ohne Sonne und mit mindestens 1 kW Verbrauch. Er braucht mindestens 60 s je Schritt und beim
  Kostal mindestens 60 s Wartezeit. Mit den Vorgaben dauert er höchstens rund 35 Minuten (Kostal mit 180 s Wartezeit, das
  Warten am Schluss mitgezählt) oder 27 Minuten (SMA). Bisher ist er nur an nachgebauten Geräten ausprobiert.
  (Anleitung: „Kostal-Gerätetest Teil 2“ und „SMA-Gerätetest Teil 2“)
- **Ergebnisse bleiben gespeichert:** 2.0 merkt sich jetzt, welchen Befehlen dein Wechselrichter folgt, aus beiden Teilen und
  auch nach einem Neustart. Ändern sich Modell, Firmware oder Adresse, löscht es sie wieder. Frühere Läufe zählen nicht mit.
  Allein schaltet das nichts frei: Steuern darf 2.0 erst mit deinen Häkchen.
  - Gespeichert wird strenger, als das Protokoll urteilt: Erklären Sonne oder Verbrauch ein Ergebnis genauso gut, gilt es als
    „nicht prüfbar“. Folgt der Wechselrichter in Teil 1 einem Befehl nicht, zählen auch „Netzladen“ und „Entladen“ aus diesem
    Lauf nicht als „folgt“.
  - Nimm 120 s je Schritt. Bei 30 s bleiben die Schritte mit 500 W aus Teil 1 „nicht prüfbar“ (beim SMA geht „Netzladen“).
  - „Entladen“ zeigt Teil 1 beim Kostal abends nur mit dem Häkchen „Netzladen ist bei mir erlaubt“, beim SMA nur bei Sonne
    oder wenig Verbrauch.
  - Ein „folgt“ aus Teil 1 hebt kein „folgt nicht“ aus Teil 2 auf, denn Teil 2 misst genauer. Einzige Ausnahme ist das
    „Entladen“ beim SMA: Das kann Teil 2 nie bestätigen.
- **Dialog „Kostal-Gerätetest“** fragt nach der Version der Oberfläche (UI) aus dem Web-Portal. Zum Speichern des
  Dialogs ist sie Pflicht. Wer den Test schon in b19 erlaubt hat und sie noch nicht eingetragen hat, kann Teil 1 weiter
  starten, sein Ergebnis wird aber nicht gespeichert, und Teil 2 startet nicht.
- **SMA-Lese-Probe:** Sie liest drei Werte mehr, nur zur Ansicht: die untere Entladegrenze (40073), die Notstromreserve
  (40723) und 30217 (vermutlich das Netzrelais). Ob die Probe besteht, hängt nicht davon ab.

Geändert:

- **Dialog „Akku-Steuerung“:** Geht „Aktiv“ mit Kostal oder SMA noch nicht, sagt er jetzt, was fehlt.
- **Dialog „Wechselrichter“:** Die Auswahl heißt jetzt „Kostal Plenticore (Test)“ und „SMA (Test)“, ohne „nur lesen“. Deine
  Einstellung bleibt. Einen Sungrow kann 2.0 weiter nur lesen.
- **Kostal und SMA, „Nur beobachten“** (Teststufe 3): Das Logbuch nennt jetzt den Takt, in dem 2.0 beim Steuern wirklich
  schreibt: alle 15 s beim Kostal, alle 60 s beim SMA. Beim Kostal stehen auch die Lade- und die Entladegrenze (1038, 1040)
  dabei, die 2.0 offen mitschreibt.
- Dialoge, Energiefluss und Anleitung nennen Beschriftungen jetzt genau so, wie sie auf dem Schirm stehen, zum Beispiel
  „Zelldaten pro Modul aggregieren“ in byd_hvs statt „Module zusammenfassen“.
- Einige Hinweise in den Dialogen sind genauer: ganze Menüpfade, wer die Leistung senkt, ab wann etwas zählt. Passen die
  Zähler nicht zum BMS, steht jetzt dabei, was die Zahlen bedeuten.
- Englische Texte im Protokoll des Gerätetests stehen jetzt in englischen Anführungszeichen (“…” statt „…“).
- Das Protokoll des Gerätetests (Attribut `protokoll`) steht nicht mehr im Verlauf von Home Assistant, für Teil 2 wäre es
  dort zu lang. Kopiere es, bevor du „Gerätetest erlauben“ herausnimmst, oder lade die Diagnose herunter.
- **Gerätetest abgebrochen, und das Zurückstellen kam nicht an:** Bisher stand im Logbuch, der Kostal übernehme nach seiner
  Wartezeit. Das war nicht gemessen. Jetzt steht dort „fällt von selbst zurück“ nur, wenn es bei dir gemessen ist, sonst
  „sollte“. Fällt der Wechselrichter nicht von selbst zurück oder blieb der Akku schon länger beim Befehl als je gemessen,
  sagt das Logbuch, was du von Hand zurückstellen musst. Das gilt für Kostal und SMA. (Anleitung: „Wenn ein Gerätetest
  abbricht“)
- Nach so einem Abbruch startet ein neuer Gerätetest erst, wenn die Wartezeit oder Rückfallzeit plus 1 Minute vorbei ist. Hat
  der Gerätetest eine längere Zeit gemessen, zählt die. Die Meldung nennt die Uhrzeit. Hat der Wechselrichter jeden Wert
  abgelehnt, musst du nicht warten.
- **Kostal, das Zurückstellen kam an:** Das Logbuch sagt jetzt dazu, dass der Akku bis zum Ende der Wartezeit stillsteht und
  was zu tun ist, wenn der Kostal danach nicht wieder selbst regelt. Ein neuer Gerätetest wartet auch hier so lange, plus
  1 Minute, sonst würde er nur den stehenden Akku messen.
- Läuft der Akku am Ende eines Gerätetests noch wie im letzten Schritt, sagt das Logbuch, was zu tun ist. Ein neuer
  Gerätetest startet dann auch erst nach dieser Zeit. Beim Kostal gilt das auch, wenn sich am Ende nicht prüfen ließ, ob er
  wieder selbst regelt, beim SMA auch, wenn du im letzten Schritt von Teil 1 abbrichst.
- „Gerätetest abbrechen“ wirkt auch schon, während 2.0 gleich nach dem Knopfdruck erst liest. Beendest du Home Assistant in
  diesem Moment, startet der Test auch nicht mehr.
- Kostal-Gerätetest: Er startet auch dann nicht, wenn Lade- oder Entladegrenze genau bei 500 W stehen. So einen Wert lässt
  vielleicht ein abgebrochener Lauf zurück.
- Kostal-Gerätetest: Antwortet der Kostal beim Lesen einmal mit einem Fehler, läuft der Test weiter. Erst beim zweiten Mal
  hintereinander bricht er ab.
- SMA-Gerätetest: Fehlt der Ladestand zweimal hintereinander, bricht er ab.
- Lehnt der Wechselrichter einen Befehl ab, steht im Protokoll jetzt zum Beispiel „Modbus 2“ statt „Ausnahme 2“.
- Startet ein Gerätetest nicht oder bricht er ab, sagt der Grund jetzt auch bei Teil 1 dazu, was du tun kannst.
- SMA, „Nur beobachten“ (Teststufe 3): Bei „Laden aus Netz“ und „Entladen ins Netz“ zeigt das Logbuch jetzt andere Register,
  nämlich immer die Betriebsart und die Lade- und Entladegrenzen (41259, 40793–40801). Den Sollwert (40151/40149) nutzt 2.0
  nicht mehr, auch nicht, wenn die Lese-Probe 41193 = 2507 meldet. Ohne die Häkchen in „SMA steuern“ schreibt 2.0 dabei
  weiterhin nichts.

Anleitung:

- Neuer Abschnitt „Umstieg von redpomodoro“ bei der Steuerung: So wechselst du von der alten Integration „Fronius Modbus“ auf
  die von callifo und behältst fast alle Entitäten und ihren Verlauf.

## 2.0.0b19 (Vorabversion, nicht an einer Anlage getestet)

Nach dem Update: Home Assistant neu starten und die Seite einmal ganz neu laden (Strg+F5, Mac: Cmd+Shift+R; in der
App Frontend-Cache zurücksetzen). Sonst ist nichts zu tun. Bis auf die neue Auswahl rechts oben sieht alles aus wie
vorher, bis du Neo 3 wählst.

Neu:

- **Neo 3**, eine dritte Ansicht neben „Neu“ und „Klassisch“, für die Reiter Akku, Steuerung und Einstrahlung. Du wählst sie
  rechts oben im Dashboard. Am Handy öffnet ⇆ jetzt eine Auswahl, statt gleich umzuschalten. Jedes Gerät merkt sich seine
  Wahl, Vorgabe bleibt „Neu“. Die Karte „Reiter Neo“ hat die Auswahl auch, wenn einer der drei Reiter darin steckt.
- Akku: ein Bild deines Turms, gefüllt bis zum Ladestand, und woher der Strom darin kommt, Sonne oder Netz. Ein Tipp auf ein
  Modul öffnet dessen Detailansicht, einer auf den Kopf mit dem BMS den BMS-Log, wenn es ihn bei dir gibt. Mit dem Knopf
  „Ansicht“ stellst du das Bild um. Es steht auch in „Alle Werte“ und füllt und leert sich beim „Tag abspielen“ mit.
- Steuerung: was gerade läuft, was als Nächstes kommt, und welche Automatik wirklich eingreift, nur beobachtet oder nichts
  tut. Es sind dieselben Funktionen und Rückfragen wie in „Neu“. Nur beim Beenden fragt Neo 3 noch einmal nach.
- Einstrahlung: ein Urteil je Dachfläche. Dafür braucht es Werte vom Vorjahr, im ersten Jahr steht dort „kein Urteil“. Neu
  sind ein Schatten-Zeitraum und geplante Flächen, beides trägst du im Code-Editor ein (docs/karten.md, „Neo 3
  einstellen“).
- Neo 3 gibt es auf Deutsch und Englisch. Geprüft ist es in Chrome am Computer, auch in Handybreite. Eine frühere
  Fassung lief auf einem iPad. Auf echten Handys, in den Apps und auf Wanddisplays ist es noch nicht gezielt geprüft.
- Neo 3 hat nichts mit der Ansicht „Neo3“ des Energieflusses zu tun. Die bleibt, wie sie ist.

Anleitung:

- Umstieg von 1.x: Bleibt das alte Karten-Paket installiert, läuft bei langsamem Netz manchmal eine alte Karte statt der
  neuen. Darum das Karten-Paket nach dem Umstieg deinstallieren.

## 2.0.0b18 (Vorabversion, nicht an einer Anlage getestet)

Nach dem Update: Home Assistant neu starten und die Seite einmal ganz neu laden (Strg+F5, Mac: Cmd+Shift+R; in der
App Frontend-Cache zurücksetzen). Sonst ist nichts zu tun.

Neu:

- Der Ladestand steht jetzt mit einer Kommastelle, zum Beispiel 63,4 %: in der Akku-Karte, in der Akku-Steuerung und im
  Energiefluss. Die Zehntel gibt es bei einem Turm und bei Sensoren des Wechselrichters. Bei mehreren Türmen steht der
  Gesamtwert in Akku-Karte und Akku-Steuerung in ganzen Prozent, 100 % immer ohne Komma. Im Modul-Fenster der
  Akku-Karte wechselt „SOC (BMS)“ nicht mehr zwischen „63,4 %“ und „64 %“: Dort steht jetzt „64,0 %“.
- Wer lieber ganze Prozent mag, stellt im Dashboard „Nachkommastellen des Ladestands“ auf 0. Das gilt für Akku-Karte und
  Akku-Steuerung. Für den Energiefluss steht es im Code-Editor: `energiefluss_karte: { battery: { soc_decimals: 0 } }`.
- Akku-Karte und Akku-Steuerung nehmen den Wert vom Akku. Der Energiefluss nimmt den aus deinen Energie-Einstellungen, sonst
  den vom Fronius-Wechselrichter, sonst den vom Akku. Die Zahlen können um ein Zehntel auseinanderliegen.
- Akku-Steuerung: Beobachtet sie in 2.0 nur oder ist sie aus, sagt die Karte jetzt „Würde aus dem Netz auf 90 % laden“.
  Bisher stand dort „Der Akku lädt aus dem Netz“, obwohl der Wechselrichter keinen Befehl bekam. Auch die Kacheln und die
  Rückfrage vor dem Start sagen es, und der Fahrplan rechnet ohne dieses Laden. Könnte noch eine alte oder eigene
  Automation den Akku-Modus umsetzen, bleibt die Anzeige wie bisher.
- Neue Warnung „Der Wechselrichter lädt weiter aus dem Netz“: Sie kommt, wenn du die alte Automation mitten im Laden
  ausschaltest und 2.0 nur beobachtet. Dann beendet das Laden niemand. „Zurücksetzen“ in der Karte beendet es. Beide Anzeigen
  gibt es genauso beim Entladen. Mit mehreren Wechselrichtern mit Akku kommt die Warnung nur, wenn die Register-Sensoren in
  der Karte eingetragen sind (docs/steuerung.md).
- „Laden & Halten“ und der Zeitplan halten erst nach dem Laden. Lädt niemand, zeichnet der Fahrplan den Akku deshalb weiter
  fallend. Beim Zeitplan steht dort „Zeitplan bis … (lädt derzeit nicht)“. Steht der Akku-Modus dabei von Hand oder durch ein
  Vollladen auf „Laden aus Netz“ oder „Entladen“, setzt der Zeitplan aus, bis du ihn zurückstellst.
- Lädt der Wechselrichter weiter, ohne dass ihn jemand steuert, steigt die Kurve im Fahrplan bis 100 % (wenn die Karte die
  Akkugröße kennt).
- Ist ein Vollladen fällig, aber niemand würde laden, steht dort „Vollladen fällig (lädt derzeit nicht)“ statt einer Uhrzeit.
- Die Karte zeigt die Prüfzeit des Vollladens, die im Dialog **Vollladen** steht. Bisher zeigte sie 01:00, solange die Zeit
  nicht in der Karte eingestellt war. Ein Tipp auf „Nachts“ oder „Tagsüber“ ändert nichts mehr, wenn das schon gilt. Beim
  Zurückwechseln gilt wieder die Zeit aus dem Dialog.
- Die neuen Anzeigen in diesen sechs Punkten sehen nur Administratoren. Für alle anderen bleibt die Anzeige wie bisher.
- Zeitplan: Setzt er das nächste Zeitfenster voraussichtlich aus, steht das jetzt auch in seiner Statuszeile, etwa „setzt morgen
  um 02:00 voraussichtlich aus: Vollladen ist fällig“. Bisher stand dort „startet morgen um 02:00“. Ohne Solarprognose nennt
  „Demnächst“ jetzt auch Gründe dafür, soweit die Karte sie ohne Prognose kennt.
- „Zurücksetzen“ in der Karte geht auch ohne das Skript `script.reset_charging`: Gibt es genau einen Speicher-Steuermodus,
  stellt die Karte ihn auf „auto“. Bei mehreren rät sie nicht: Mit eingetragenen Register-Sensoren bittet sie dich, ihn am
  richtigen Wechselrichter von Hand umzustellen. Ohne diese Sensoren merkt sie nicht, dass noch einer lädt.
- „Alles zurücksetzen“ sagt bei mehreren Wechselrichtern nicht mehr „der Wechselrichter steht schon auf Automatik“, wenn die
  Karte es nicht wissen kann. Dasselbe gilt, wenn gerade eine Bremse oder die Kalibrierhilfe eingreift.
- Dashboard „BYD Akku“: Im Formular steht „Energiefluss“ jetzt auch ganz oben bei „Beim Öffnen“ zur Wahl. Außerdem zählt der
  gewählte Start-Reiter nun auf jedem Gerät. Bisher tat er das nicht mehr, sobald dort einmal ein Reiter angetippt war.
  Danach merkt sich jedes Gerät wieder den zuletzt angetippten Reiter, bei mehreren Dashboards für jedes einzeln. Hast du
  schon einen Start-Reiter gewählt, öffnet das Dashboard nach dem Update einmal damit. Steht hinter der Adresse ein #…, gilt
  dieser Reiter: Öffne das Dashboard dann neu über die Seitenleiste. Mit eigenen Reitern (`card.tabs`) bleibt es wie bisher.
- Wann die Steuerung lädt, hält oder entlädt, ist gleich geblieben. Einige Fehler im Ablauf sind behoben, siehe unten.

Anleitung:

- Vor dem Installieren im Marketplace ⋮ → „Vorabversionen einschließen“ wählen. Das fehlte in der Anleitung. Ohne diesen
  Punkt bekommst du Zwischenstände statt der Vorabversionen: Im Marketplace steht dann eine Kennung wie „9cd1f77“, im
  Fenster „Paket“ endet die Version meist auf „.dev0“. Den Punkt kannst du jederzeit nachträglich einschalten.
- Der SMA-Gerätetest lief zum ersten Mal an einem echten SMA, einem Sunny Tripower Smart Energy 5.0. Der Wechselrichter
  folgte in jedem Schritt, der sich abends ohne Sonne prüfen ließ. An der Akku-Steuerung ändert das nichts: Mit SMA kann 2.0
  weiter nur beobachten.

Behoben:

- **Akku-Steuerung:** War die Höchstdauer um und nahm der Wechselrichter „Automatik“ nicht sofort an, konnten zwei Läufe
  nebeneinander schreiben. Hast du in den nächsten 2 Minuten neu gestartet, stellte der alte Lauf den Wechselrichter
  noch einmal auf Automatik. Das Laden begann dann erst einige Minuten später. Jetzt läuft in jeder Funktion immer nur ein
  Lauf nach dem anderen, und eine Änderung im Dialog hält ihn sofort an.
- **Ziel erreicht oder Höchstdauer um:** Zuerst kam die Meldung aufs Handy, dann stellte 2.0 den Wechselrichter auf Automatik.
  War das Handy nicht erreichbar, lud oder entlud der Akku so lange weiter, bei der Home-Assistant-App rund 10 Sekunden, bei
  anderen Diensten manchmal ohne Ende. Jetzt kommt zuerst der Wechselrichter, dann die Meldung. „Laden & Halten“ schaltet
  sich genauso zuerst aus.
- **Meldungen:** Antwortet der Dienst nicht, wartet die Steuerung höchstens 15 Sekunden (Zell- und Frühwarnung 60 Sekunden),
  dann steht die Meldung in Home Assistant. Ist der Dienst nur langsam, kommt sie doppelt. Die Home-Assistant-App meldet es
  nicht, wenn sie nichts zustellen konnte. Das steht dann nur im Protokoll. Solange ein Dienst hängt, stehen weitere Meldungen nur in Home Assistant.
- **Zell- und Frühwarnung** stehen darum jetzt immer auch als Meldung in Home Assistant. Bisher ging eine Warnung verloren, wenn
  zum Beispiel gerade das Internet weg war.
- Antwortete der Wechselrichter auf einen Befehl gar nicht, wartete die Steuerung ohne Ende. Jetzt bricht sie
  den Befehl nach 45 Sekunden ab und versucht es wieder. Lässt sich der Akku-Modus fünfmal nicht umstellen, meldet sie sich
  nach gut 6 Minuten. Auf dein eigenes Skript nach „Automatik“ oder nach dem Lösen einer Bremse wartet 2.0 höchstens 60
  Sekunden, das Skript läuft weiter.
- Hast du einen Dialog gespeichert oder den Eintrag neu geladen, während die Akku-Steuerung gerade umstellte, kam der neue
  Akku-Modus erst nach 2 bis 7 Minuten beim Wechselrichter an, manchmal gar nicht. Eine höhere Leistung ging verloren. Jetzt
  macht sie gleich weiter.
- Hast du eine Einstellung genau in dem Moment gespeichert, in dem Home Assistant den Eintrag neu lud, konnte die Funktion
  danach doppelt laufen und der Wechselrichter jeden Befehl zweimal bekommen. Das kam wohl nur sehr selten vor.
- Wartete die 5-Minuten-Prüfung schon, konnte sie ein eben gestartetes Laden oder Entladen gleich wieder beenden („Höchstdauer
  abgelaufen“).
- Brach die Verbindung zum Wechselrichter mehrmals kurz ab, während die Akku-Steuerung auf ihn wartete, konnte ein neuer
  Akku-Modus verloren gehen. Jetzt bleibt er erhalten.
- Kostal und SMA, Teststufe 3: „Alles zurücksetzen“ endete mit „nicht alles zurückgesetzt: Wechselrichter“, wenn du den
  Test-Steuermodus vorher von Hand umgestellt hattest. Er schreibt nichts und zählt jetzt nicht mehr mit.
- Kostal und SMA, Teststufe 3: Stand das Vollladen auf „Aktiv“, meldete 2.0 „Lädt jetzt aus dem Netz auf 100 %“, obwohl der
  Wechselrichter keinen Befehl bekam. Der Akku-Modus blieb danach auf „Laden aus Netz“ stehen. Jetzt erinnert 2.0 dich nur
  daran, dass der Akku wieder einmal voll werden soll (Anleitung: „Andere Wechselrichter“). Den Gerätetest sperrt diese
  Erinnerung nicht.
- Hast du das Skript nach „Automatik“ angehalten, während 2.0 darauf wartete, blieb ein schon gewählter neuer Akku-Modus bis
  zu 5 Minuten liegen. Jetzt kommt er gleich dran.

Geändert:

- **Wochenbericht:** Der Akku meldet den letzten Schritt eines Netzladens oft erst Sekunden nach dessen Ende. Nachts zählte der
  Bericht ihn als „Wechselrichter hat aus dem Netz nachgeladen“, am Tag gar nicht. Jetzt zählt er bis 2 Minuten danach zum
  Netzladen. Die laufende Woche wird nicht nachträglich berichtigt.
- PV-Auswertung, Tagesansicht: Der selbst gedeckte Anteil (Autarkie) rechnet jetzt wie Monat, Jahr und PV-Statistik:
  (Verbrauch − Netzbezug) ÷ Verbrauch. Strom, der aus dem Netz in den Akku ging, zählt nicht mehr als eigener Strom. An
  Tagen mit Netzladen ist die Zahl darum kleiner, an anderen ändert sie sich meist um höchstens 2 Prozentpunkte. Ein Hinweis
  unter dem Tag nennt die Menge, auch in der PV-Statistik. Der Energiefluss rechnet noch anders und kann an solchen Tagen
  mehr zeigen.
- PV-Auswertung, Akku: Die 24-Stunden-Kurve kommt auch, wenn der Ladestand-Sensor anders heißt als üblich.
- Liegen die Vorlagen (Blueprints) von 1.x noch in Home Assistant, kann die Karte „Blueprints älter als das Paket“ melden.
  Wichtig ist das nur, wenn du sie noch benutzt: Läuft bei dir noch der Wochenbericht, die Akku-Steuerung oder „Laden &
  Halten“ aus 1.x, drücke in der Akku-Steuerung „Blueprints aktualisieren“, sonst laufen sie wie bisher. Benutzt du keine
  mehr, blende den Hinweis aus.
- Karte „PV-Energiefluss“ 0.3.1: Kennt dein Akku nur ganze Prozent, steht dort „63 %“ statt „63,0 %“. Beim Zurückspulen
  stehen Zehntel nur, wenn der Sensor selbst sie liefert.
- Karten „PV-Energiefluss“ und „Wohin geht der Strom?“ (0.1.1): Ein winziger Rundungsrest unter null stand als „−-0,0“
  oder „−0“ da. Das ist behoben.

## 2.0.0b17 (Vorabversion, nicht an einer Anlage getestet)

Nach dem Update: Home Assistant neu starten und die Seite einmal ganz neu laden (Strg+F5, Mac: Cmd+Shift+R; in der
App Frontend-Cache zurücksetzen), damit die Karte „PV-Energiefluss“ 0.3.0 und die drei neuen Karten kommen. Im Dashboard
„BYD Akku“ können danach drei neue Reiter stehen (siehe „Neu“). Sonst ist nichts zu tun.

Neu:

- Drei neue Karten, im Dashboard „BYD Akku“ als Reiter hinter „Akku“. Sie lesen nur, schalten nichts und sprechen Deutsch
  und Englisch.
  - **Verbraucher** („Wohin geht der Strom?“): Rangliste der einzeln gemessenen Geräte, je Monat oder Jahr, mit Kosten,
    Anteil am Haus und dem Rest, den kein Gerät erklärt.
  - **Grundlast**: was das Haus nachts braucht, mit Trend, Verbrauch aufs Jahr gerechnet und den Geräten dahinter.
  - **Einstrahlung** („PV-Ertrag gegen Einstrahlung“): ob eine Dachfläche bei gleicher Sonne weniger bringt als vor einem
    Jahr. Braucht einen Sensor in W/m², zum Beispiel von einer Wetterstation.
- Ein neuer Reiter erscheint nur, wenn Home Assistant Daten dafür hat. Im Formular des Dashboards lässt er sich immer
  anzeigen oder ausschalten.
- Karte „PV-Energiefluss“ 0.3.0, nur Ansicht Neo3: Wischen über den Himmel spult jetzt 24 Stunden zurück, auch durch die
  Nacht bis gestern. Mit Nachthimmel ziehen Tag und Nacht dabei als zwei Bilder vorbei. Los geht es immer bei der
  gezeigten Zeit.
- Neo3: Der Mond zeigt nachts seine echte Phase, daneben steht zum Beispiel „zunehmend 69 %“.
- Neo2 bleibt die Vorgabe und spult wie bisher den heutigen Tag.

Behoben (Karte „PV-Energiefluss“, wo nichts anderes steht in beiden Ansichten):

- Im dunklen Design blieben Leuchten, Wolken, Sterne und Schnee in den Farben für das helle Design, bis man das Design
  einmal umschaltete.
- Gleich nach Sonnenuntergang sprang die Karte bis zu zwei Minuten lang wieder auf Tag (Himmel, Sonnenbogen, bei Neo3
  der Nachthimmel). Sie merkt sich jetzt die echten Zeiten des Tages.
- Fand die Karte während des Zurückspulens einen Sensor neu, blieb das Bild leer, bis das Zurückspulen vorbei war.
- Beim Zurückspulen waren lange Zeilen am Rand abgeschnitten: am Handy bei der Sonne, auf Englisch auch bei Netz und Akku.
- Sensoren, die es erst seit heute gibt, zeigten beim Zurückspulen ihren ersten Wert auch für die Zeit davor. Jetzt steht
  dort „–“.
- Mit der Tastatur: Nach Enter auf dem Himmel ging die Leiste auf, der Regler nahm aber keine Pfeiltasten an. Esc bringt
  jetzt wieder zum Himmel zurück.
- Uhrzeiten folgen jetzt dem Zeitformat aus deinem Home-Assistant-Profil (12 oder 24 Stunden). Bisher galt immer das der
  Sprache.
- Auf Englisch ragte „lasts until tomorrow ~01:23 AM“ am Handy über den rechten Rand. Reicht der Akku bis übermorgen,
  stand trotzdem „morgen“; jetzt steht dort der Wochentag.
- Mit „Bewegung reduzieren“ am Gerät blieben die Wolken nach einem Wetterwechsel zu blass oder zu kräftig.
- Neo3: Steht das Handy auf einer anderen Zeitzone als die Anlage, fehlten je nach Zone Mond und Tageskurve.
- Mehrere Akkus im Energie-Dashboard: Herkunft des Akkustroms und Ladestand in der Nacht (Neo3) fehlten. Jetzt zählt der
  Mittelwert der Ladestände.
- Im Formular ging beim Tippen von „0,8“ kWp die 0 verloren, im Feld blieb „,8“ stehen.

## 2.0.0b16 (Vorabversion, nicht an einer Anlage getestet)

Nach dem Update: Home Assistant neu starten und die Seite einmal ganz neu laden (Strg+F5, Mac: Cmd+Shift+R; in der
App Frontend-Cache zurücksetzen), damit die Karten „Akku-Steuerung“ 0.55.4 und „PV-Energiefluss“ 0.2.0 kommen. Sonst
ist nichts zu tun.

Neu:

- Karte „PV-Energiefluss“ 0.2.0: Du hast die Wahl zwischen zwei Ansichten, im Formular ganz oben. Neo2 ist die bisherige
  und bleibt die Vorgabe. Neo3 zeigt zusätzlich, ob der Akkustrom von der Sonne oder aus dem Netz kam, nachts den
  Ladestand bis zum Sonnenaufgang und die Geräte an den Verbrauchsspitzen. Jede Neuerung lässt sich einzeln ausschalten.
  Neo3 braucht die Zähler von Sonne, Netz und Akku im Energie-Dashboard; fehlt etwas, bleibt dieser Teil weg.
  Für Screenreader sind Sonne, Haus, Netz und Akku jetzt in beiden Ansichten einzeln mit ihren Werten erreichbar.
- **SMA-Gerätetest** (Stufe 4 des Tests mit SMA): Auf Knopfdruck und nur mit zwei Häkchen im Dialog schreibt 2.0 kurz an
  den SMA und misst, ob er den Befehlen folgt: Entladen und Laden sperren, Grenzen 500 W, Netzladen, Entladen, Rückfall.
  Es erzwingt höchstens 500 W und schreibt nur die Betriebsart (41259) und die Lade- und Entladegrenzen (40793–40801).
  Bisher nur am nachgebauten Gerät ausprobiert. Mehr in der Anleitung unter „SMA-Gerätetest“.

Behoben:

- Umzug von 1.x (Akku-Steuerung 0.55.4 aus 1.x v1.71.4): Solange 2.0 nur beobachtet und die alte Automation noch an ist,
  schrieb die Karte „2.0 auf Beobachten – schaltet nicht“, obwohl die alte Automation weiter schaltete. Jetzt steht dort
  grau „Alte Automation steuert, 2.0 beobachtet“, wenn du die Funktion öffnest. Der Fahrplan zeigt fälliges Vollladen
  und den Zeitplan auch in dieser Zeit. Nach einem Fehlversuch zählen dabei die Tage der alten Automation, nicht „Neuer
  Versuch“ aus dem Dialog von 2.0. Zwei alte Automationen derselben Funktion meldet die Karte jetzt auch in dieser Zeit.
- Lastspitzen: Fehlt nur das „Netzziel“, nennt die Karte jetzt „Spitzen kappen“ statt „Einspeisen“.
- Kostal-Gerätetest (Test): Schloss der Wechselrichter die Verbindung mitten in einer Antwort, brach der Test sofort mit
  „unerwarteter Fehler“ ab. Jetzt darf eine Messung ausfallen, erst die zweite hintereinander beendet den Test. Reißt die
  Verbindung beim Zurückstellen ab, steht das jetzt im Protokoll. Bisher fehlte der Eintrag. Geschrieben wird danach wie
  bisher nichts mehr, der Kostal übernimmt nach seiner Wartezeit.

## 2.0.0b15 (Vorabversion, nicht an einer Anlage getestet)

Nach dem Update: Home Assistant neu starten und die Seite einmal ganz neu laden (Strg+F5, Mac: Cmd+Shift+R; in der
App Frontend-Cache zurücksetzen), damit die Karten „Akku-Steuerung“ 0.55.3 und „Akku-Zellen“ 0.53.1 kommen. Hast du
mehrere Türme und „je Turm“ eingeschaltet, prüf danach die Leistung in der Karte (siehe „Anzahl Türme“).

Behoben:

- Nach einem Fehlversuch beim Vollladen: Wird der Akku dabei nicht voll, lädt der Wächter erst nach „Neuer Versuch“
  wieder (Standard 3 Tage). Zeitplan, Winter-Schonung, Ausgleichs-Halten und Netzladen nach Strompreis wussten das
  nicht. Sie hielten das Vollladen weiter für fällig und setzten in den Nächten dazwischen umsonst aus. Jetzt rechnen sie
  die Sperre zur Prüfzeit mit, wie der Wächter (aus 1.x 1.71.1). Die Tage kommen aus den Feineinstellungen der Karte,
  sonst aus dem Dialog des Vollladens. Die Karte „Akku-Steuerung“ rechnet die Sperre im Fahrplan genauso mit,
  mit denselben Tagen (für Administratoren; sonst ohne Feinwert mit 3 Tagen).
- Anzahl Türme: Lade-Grenze und Sanftes Netzladen („je Turm“), Kalibrierhilfe und das BMS-Log finden den Sensor
  „Towers“ von byd_hvs jetzt wie die Karten, auch wenn seine ID die Seriennummer enthält. Bisher galt dann still ein
  Turm, bis der Sensor im Dialog stand. Wer mehrere Türme hat und „je Turm“ eingeschaltet hat, bekommt dadurch die
  Leistung mal der Anzahl Türme, wie in der Karte angezeigt. Ein im Dialog eingetragener Sensor geht weiter vor.
- Kostal-Gerätetest (Test): „Netzladen“ und „Entladen“ heißen jetzt „nicht prüfbar“, wenn der Akku vor dem Test schon
  mit 200–800 W lud bzw. entlud, nachts etwa mit der Hauslast. Bisher konnte dann „folgt“ herauskommen, obwohl der
  Kostal nichts tat. Anleitung und Dialog nennen jetzt das Feld der Wartezeit: „Timeout ext. Batteriesteuerung [s]“
  direkt unter „Batteriesteuerung“. Die Anleitung warnt vor der Wartezeit unter „Anfahrbedingungen“ (die gilt nach
  einem Netzfehler). Das Protokoll zeigt je Schritt, welche Werte 1034, 1038 und 1040 beim Zurücklesen hatten, nicht nur
  die abweichenden. Ziehen während des Tests Wolken durch, meldet er nicht mehr fälschlich „folgt“: „Grenzen“ zählt nur,
  wenn der Akku wirklich an der Grenze steht. Eine Sperre zählt nur, wenn der Akku nach dem Freigeben wieder lädt bzw.
  entlädt. Sonst heißt es „nicht prüfbar“.

Geändert:

- Karten laden schneller: 2.0 legt beim Start im eigenen Ordner gepackte Kopien der Karten an (`.js.gz`). Der Browser
  holt so etwa 1 MB statt 3,4 MB, die Karten selbst bleiben gleich. Passt eine gepackte Kopie nicht mehr zu ihrer Karte,
  etwa nach einem Update, löscht 2.0 sie beim nächsten Start und packt neu. Ist der Ordner schreibgeschützt, geht alles
  ungepackt raus wie bisher.
- Karten aus 1.x v1.71.3: Akku-Steuerung 0.55.3 (Sperre „Neuer Versuch“ im Fahrplan, „Halten bis“ als Zahlenfelder) und
  Akku-Zellen 0.53.1 („bis“ als Zahlenfelder). Die Datumsauswahl des Browsers konnte die Home-Assistant-App am Mac zum
  Absturz bringen. Das Werkzeug zum Holen der Karten weist jetzt auch Datumsfelder des Browsers ab, nicht nur
  Uhrzeitfelder.
- Für die Karte „Akku-Steuerung“: 2.0 meldet ihr jetzt auch den Wert „Neuer Versuch“ aus dem Dialog des Vollladens.
  Die Karte rechnet damit, wenn in den Feineinstellungen nichts steht (bisher immer 3 Tage).
- Feineinstellungen in der Karte: Statt „Keine Automation aus dem Blueprint gefunden“ steht dort unter 2.0 jetzt, wo du die
  Werte einstellst (Konfigurieren). Stehen aus 1.x noch Werte im Helfer, nennt die Karte Helfer und Werte, denn sie gehen
  in 2.0 vor. Die Anleitung sagt das jetzt auch.
- SMA „Nur beobachten“ (Test): 2.0 rechnet jetzt mit der Betriebsart (41259) und den Lade- und Entladegrenzen
  (40793–40801), so wie ein Tester seinen Sunny Tripower Smart Energy steuert. Das Logbuch zeigt z. B. beim Laden aus
  dem Netz „SMA: würde 41259 = 2289, 40793 = 500 W, 40795 = 500 W, … schreiben, alle 30 s neu“. Den Sollwert
  (40151/40149) nimmt 2.0 nur, wenn die Lese-Probe 41193 = 2507 (Rückfallwert) meldet. Die Lese-Probe zeigt die
  SMA-Firmware jetzt lesbar (z. B. 4.08.39.R). 2.0 schreibt weiter nichts an den Wechselrichter. Nur an nachgebauten
  Geräten getestet.

Bekannt:

- Beim Umzug von 1.x: Solange 2.0 nur beobachtet und die alte Automation noch an ist, schreibt die Karte „2.0 auf
  Beobachten – schaltet nicht“. Das meint nur 2.0, die alte Automation schaltet weiter. Der Fahrplan zeigt fälliges
  Vollladen und den Zeitplan in dieser Zeit nicht an.

## 2.0.0b14 (Vorabversion, nicht an einer Anlage getestet)

Nach dem Update: Home Assistant neu starten und die Seite einmal ganz neu laden (Strg+F5, Mac: Cmd+Shift+R; in der
App Frontend-Cache zurücksetzen), damit die Karte „Akku-Steuerung“ 0.55.0 kommt. Sonst ist nichts zu tun.

Neu:

- Kostal Plenticore und SMA: Akku-Steuerung „Nur beobachten“ (Test). Mit Kostal oder SMA legt 2.0 drei
  Steuer-Entitäten an, die nichts schreiben: **Speicher-Steuermodus**, **Netz-Ladeleistung** und
  **Netz-Entladeleistung**, jeweils mit dem Namen des Herstellers davor (z. B. „SMA Speicher-Steuermodus“). Der Dialog
  „Akku-Steuerung“ trägt sie vor und lässt nur „Nur beobachten“ zu. Das Logbuch zeigt, welche Register 2.0 schreiben
  würde, etwa „Kostal: würde 1034 = −500 W schreiben, alle 10 s neu“ oder „SMA: würde 40151 = 802, 40149 = −500 W
  schreiben, alle 30 s neu“. Laden und Entladen aus dem Netz gehen bei SMA nur, wenn die Lese-Probe 41193 = 2507
  (Rückfallwert) meldet; sonst nennt das Logbuch den Grund. 2.0 schreibt weiter nichts an den Wechselrichter. Nur an
  nachgebauten Geräten getestet.
- Karte „Akku-Steuerung“ 0.51.0 (aus 1.x 1.67.0): **Alles zurücksetzen** geht auch unter 2.0. Die Karte zeigt vorher,
  was beendet und zurückgestellt wird, startet dann den Ablauf von 2.0 (nur Admins) und zeigt, wie weit er ist. Den
  Rest macht 2.0 selbst, auch wenn die Seite zu ist.
- Stand der Funktionen für die Karte „Akku-Steuerung“: neuer Grund **„wechselrichter“**. Mit SMA oder Kostal steht eine
  Funktion auf „wirksam: aus“, wenn ihr eine Entität fehlt, die nur ein Fronius liefert (etwa die Notstromreserve für
  Laden & Halten). Steht eine Funktion mit den Steuer-Entitäten, die nichts schreiben, auf „Aktiv“, nennt der Stand
  diesen Grund statt „alte Automation“. Mit Sungrow (nur lesen) kann keine Funktion den Akku steuern. Oben steht
  zusätzlich, welcher Wechselrichter eingestellt ist. Die Karte „Akku-Steuerung“ 0.53.0 zeigt das an, etwa „Mit SMA
  nicht möglich – schaltet nichts“ oder „Mit SMA nur beobachten – schaltet nicht“, und sperrt dann Laden & Halten.
- Vollladen (aus 1.x 1.70.0–1.70.2, Karte „Akku-Steuerung“ 0.54.2): Neben „Nachts / Tagsüber“ steht die Uhrzeit in
  zwei Zahlenfeldern (Stunde : Minute), dort geht jede Uhrzeit. Gespeichert wird beim Verlassen der Felder oder mit
  Enter, wie bisher in den Feineinstellungen (Feld `u`). Ein Uhrzeitfeld des Browsers hätte die Home-Assistant-App am
  Mac abstürzen lassen, darum kein solches Feld. „Spätestens alle … Tage“ geht ab 1 Tag.
  Unter 7 Tagen steht ein Hinweis, weil der Akku dann im Winter oft aus dem Netz voll lädt. Steht der Helfer „Akku
  Vollladen alle“ noch auf 7 bis 60, bietet die Karte Admins **„Ab 1 Tag erlauben“** an. Das senkt nur die Untergrenze
  dieses Helfers. Bei Helfern aus YAML steht ein Hinweis, wo `min: 1` hingehört. 2.0 selbst legt den Helfer nicht an.
- Karte „Akku-Steuerung“ 0.55.0 (aus 1.x 1.71.0): Auch die übrigen Uhrzeiten sind jetzt zwei Zahlenfelder (Stunde :
  Minute) statt des Uhrzeitfelds des Browsers, das die Home-Assistant-App am Mac abstürzen lassen kann: Beginn und Ende
  beim Bearbeiten des Zeitplans, das Zeitfenster bei „Einspeisen“ und die Uhrzeiten in den Feineinstellungen. Am Handy
  kommt die Zifferntastatur. „Halten bis“ und das Ende in den Akku-Zellen (Datum und Uhrzeit) sind noch Felder des
  Browsers; ob sie am Mac ebenso abstürzen, ist nicht geprüft.
- Kostal Plenticore: **Kostal-Gerätetest** (Stufe 4, Test). Hier schreibt 2.0 zum ersten Mal an einen Kostal, nur auf
  Knopfdruck und nur nach zwei Häkchen im neuen Dialog „Kostal-Gerätetest“. Geschrieben werden nur 1034 (Sollwert, höchstens
  500 W), 1038 und 1040 (Lade- und Entladegrenze), nie der Mindest-Ladestand. Sechs Schritte zu je 2 Minuten: Laden
  sperren, Entladen sperren, Grenzen 500 W, Netzladen 500 W, Entladen 500 W, zurück auf automatisch. 2.0 misst dabei die
  Akkuleistung und schreibt ein Protokoll. Der Knopf „Kostal-Gerätetest abbrechen“ hört sofort auf zu schreiben; danach
  stellt 2.0 einmal 1034 = 0 und die Grenzen von vorher ein. Die Akku-Steuerung schreibt weiter nichts. Nur an einem
  nachgebauten Kostal getestet.

Behoben:

- Vollladen (aus 1.x 1.70.0): Hat der Wächter selbst voll geladen, zählen die Tage jetzt ab dem Start dieser Ladung,
  mit 30 min Spielraum. Bisher zählten sie ab dem Ende, und die nächste Ladung kam meist einen Tag später als
  eingestellt (bei 7 Tagen am 8. Tag). Ist der Akku durch PV voll geworden, zählt wie bisher dieser Zeitpunkt. Die
  Sperre „Neuer Versuch nach … Tagen“ gilt nur noch, wenn der Akku beim letzten Versuch nicht voll wurde. Meldungen und
  Logbuch sagen „seit 1 Tag“, „jeden Tag“ und „in 1 Tag“.
- Zeitplan, Winter-Schonung, Ausgleichs-Halten (aus 1.x 1.70.1) und Netzladen nach Strompreis: Sie setzen aus, wenn
  das Vollladen in ihrer Zeit fällig ist. Das rechnen sie jetzt genauso wie der Wächter, ab dem Start seiner letzten
  Ladung. Sonst hätte z. B. der Zeitplan bei „alle 1 Tag“ Laden & Halten gestartet, und der Wächter wäre in dieser
  Nacht nicht gestartet.
- Kleinere Akkus (aus 1.x 1.68.0): Beim Lösen setzen Lade-Bremse und Kalibrierhilfe die PV-Ladebegrenzung bzw. die
  Entladebegrenzung auf die Freigabe (Vorgabe 12800 W). Die Zahlen von fronius_modbus lassen aber höchstens die
  Bezugsleistung des Akkus zu. Bei kleineren Akkus lehnte Home Assistant den Wert ab, und die Zahl blieb auf dem
  gebremsten Wert stehen. Jetzt schreibt 2.0 höchstens den Höchstwert der Zahl, ebenso das Sanfte Netzladen, wenn es die
  Netz-Ladeleistung zurückstellt. Die Karte „Akku-Steuerung“ 0.52.0 rechnet die Raten mit dem Höchstwert der Zahlen in kW
  um statt immer mit 12,8 kW; `max_power_w: 12800` in der Kartenkonfiguration gilt wie ohne Zeile.
- Akku-Steuerung ohne angelegte Helfer: Die Prüfung alle 5 Minuten meldete „Akku-Steuerung beendet: unknown beendet:
  Höchstdauer abgelaufen“ und wollte den fehlenden Modus-Helfer auf Automatik stellen. Ohne Modus-Helfer läuft jetzt
  nichts an, was enden könnte. Gefunden an einem nachgebauten SMA.

Geändert:

- Der Menüpunkt „Wechselrichter“ heißt jetzt „Wechselrichter (Fronius; andere Hersteller nur lesen – Test)“. Vorher
  nannte er nur SMA, obwohl es auch Kostal und Sungrow gibt.

## 2.0.0b13 (Vorabversion, nicht an einer Anlage getestet)

Nach dem Update: Home Assistant neu starten. Hast du bei byd_hvs das Abfrageintervall auf 30 bis 60 s gestellt und 2.0
fragt ebenfalls ab (Dialog „Allgemein“, Abfrage nicht 0), stell byd_hvs zurück auf 600 s. Sonst ist nichts zu tun.

Neu:

- Kostal Plenticore nur lesen (Test): Im Dialog „Wechselrichter“ gibt es „Kostal Plenticore – nur lesen (Test)“. Mit
  Adresse liest 2.0 über Modbus TCP (Port 1502, Gerät 71) Ladestand und Leistungen und macht eine Lese-Probe (Sensor
  „Kostal-Lese-Probe“, Knopf zum Wiederholen). Die Probe meldet auch, ob die externe Batteriesteuerung über Modbus
  eingestellt ist. 2.0 schreibt nichts an den Wechselrichter. Nur an einem nachgebauten Gerät getestet. Z-071.
- Sungrow SH-RT/SH-RS nur lesen (Test): Im Dialog „Wechselrichter“ gibt es „Sungrow SH-RT/SH-RS – nur lesen (Test)“
  (Port 502, Gerät 1, am besten über den LAN-Anschluss). Die Lese-Probe nennt das Modell (z. B. SH10RT-V112) und
  meldet unter anderem, wenn der Mindest-Ladestand im Wechselrichter über dem Ladestand liegt. 2.0 schreibt nichts an
  den Wechselrichter. Nur an einem nachgebauten Gerät getestet. Z-072.
- „Alles zurücksetzen“ als Knopf am Gerät (nur Admins): beendet, was läuft, stellt jede Stufe „Aktiv“ auf „Aus“ (auch
  Netzladen nach Strompreis), beendet Laden & Halten, Modus „Automatik“, Eigenverbrauch zurück auf Automatik.
  Lade-Bremse, Lade-Grenze und Entlade-Bremse bleiben. Wie der Knopf der Karte von 1.x, aber in Home Assistant: Er
  wartet, bis jede Funktion aufgeräumt hat (bis 5 min), hilft einmal nach und schreibt das Ergebnis ins Logbuch. In den
  Wechselrichter schreibt er nur über Funktionen auf „Aktiv“. Während Notstrom gesperrt. Für Karten gibt es den Befehl
  `byd_hvs_manager/zuruecksetzen`. Z-046.

Geändert:

- Doku Akku-Steuerung: Notstrom ist nötig, damit der Wechselrichter die Notstromreserve hält – jetzt an einer Anlage
  gesehen (ohne Notstrom entlud der Akku darunter, mit PV Point hielt er sie die ganze Nacht). Vorher „vermutlich“. Z-068.
- SMA nur lesen: Wechselst du im Dialog „Wechselrichter“ die Art (etwa zurück auf Fronius), entfernt 2.0 die
  Lese-Sensoren und den Knopf der anderen Art, statt sie als „nicht verfügbar“ stehen zu lassen. Steht bei Port oder
  Gerätenummer der Wert des anderen Herstellers, nimmt 2.0 beim Speichern den passenden (SMA 502/3, Kostal 1502/71).
- SMA nur lesen: Kam bei der Lese-Probe keine Verbindung zustande (etwa beim Start von Home Assistant), wiederholt 2.0
  sie alle 30 Sekunden von selbst, statt nur die Werte zu lesen. Vorher half nur der Knopf.
- „BMS-Log lesen alle (h)“ im Dialog ist jetzt eine Auswahl mit Texten („aus“, „alle 3 h“ …). Vorher erschien „aus“
  (0) als leeres Feld. Gespeichert wird wie bisher die Zahl. Z-060.
- Abfrageintervall: Nur noch 2.0 stellt ein, wie oft die Werte des Akkus kommen. Vorgabe bei neuer Einrichtung: 30 s.
  byd_hvs selbst bleibt ab Werk (600 s); die Anleitung sagt nicht mehr, es dort auf 30 bis 60 s zu stellen. Wer das
  getan hat und 2.0 ebenfalls abfragen lässt, stellt byd_hvs zurück auf 600 s, sonst wird der Akku doppelt gefragt.
  Bestehende Einstellungen ändern sich nicht. Z-060.
- Karten aus 1.x v1.64.0 (Akku-Steuerung 0.50.0): Im Prüfstand lässt sich eine erledigte Warnung je Automatik
  **quittieren**. Sie wird grau und zählt nicht mehr fürs Urteil; eine neue Warnung ist wieder rot. Gemerkt wird das in
  Home Assistant bei deinem Benutzer, 2.0 selbst speichert dafür nichts. Z-073.
- Karten aus 1.x v1.65.0 (Akku-Zellen 0.52.0): Ist das Karten-Paket von 1.x unter 2.0 noch installiert, zeigt das
  Fenster „Paket“ einen grauen Hinweis mit dem Weg zum Entfernen statt jeder Karte orange „mehrfach geladen“. Die
  Anleitung rät beim Umzug jetzt, das Karten-Paket von 1.x zu deinstallieren. Z-074.
- Karten aus 1.x v1.66.0 (Akku-Zellen 0.53.0, Akku-Bilanz 0.6.2, Akku-Steuerung 0.50.1, Dashboard 0.4.2): Unter 2.0
  führen die Links der Karten in diese Anleitung statt in die von 1.x. Im Fenster „Paket“ steht die alte
  Begleit-Integration (byd_hvs_logger) als „von 2.0 ersetzt – deaktiviert lassen, nicht löschen“. Z-075.

Behoben:

- Der Dialog „Akku-Steuerung“ ließ sich in der Oberfläche nicht speichern („Entity  is neither a valid entity ID …“),
  wenn kein Skript eingetragen war. Gefunden beim Kostal-Test.
- Entlade-Bremse im Probelauf („Nur beobachten“): Sie schrieb ins Logbuch „Achtung: Der Akku entlädt trotz angehobener
  Notstromreserve“, obwohl sie die Reserve im Probelauf gar nicht anhebt. Diese Zeile kommt jetzt nur bei „Aktiv“.
  Z-060.

## 2.0.0b12 (Vorabversion, nicht an einer Anlage getestet)

Nach dem Update: Home Assistant neu starten. Sonst ist nichts zu tun. „Leistung je Turm“ und „Grenze je Turm“ sind aus,
bis du sie in der Karte (sanftes Netzladen auch im Dialog) einschaltest.

Neu:

- SMA-Wechselrichter nur lesen (Test): neuer Dialog „Wechselrichter“. Mit SMA und Adresse liest 2.0 über Modbus TCP
  Ladestand und Leistungen (alle 30 s) und macht eine Lese-Probe (Sensor „SMA-Lese-Probe“, Knopf zum Wiederholen).
  2.0 schreibt nichts an den Wechselrichter. Nur an einem nachgebauten Gerät getestet. Für Fronius ändert sich nichts.
  Z-069.
- Lade-Grenze und sanftes Netzladen **je Turm** (wie 1.x 1.63.0): Die Grenze bzw. die Leistungen der Stufen gelten je
  Turm, mal der Anzahl Türme (Sensor „Towers“ von byd_hvs, im Dialog änderbar). Den Schalter gibt es in der Karte, beim
  sanften Netzladen auch im Dialog. Der Umzug übernimmt beides aus der alten Automation. Z-070.
- Karten aus 1.x v1.63.0 (Akku-Steuerung 0.49.0): Schalter „je Turm“, Fahrplan schätzt fehlende Akku-Zähler aus dem
  Ladestand. „Kapazität messen“ aus 1.63.0 gibt es in 2.0 noch nicht. Z-070.

Geändert:

- „Reserve nachführen“: Nimmt der Wechselrichter den Wert nicht an, versucht 2.0 es 30 Minuten lang alle 5 Minuten,
  danach einmal je Stunde (wie 1.x 1.62.6). Eine geänderte Einstellung oder ein Neustart versucht es sofort. Die Meldung
  „Reserve hat nicht gehalten“ fragt bei Fronius auch nach eingerichtetem Notstrom. Z-070.
- Anleitung: Notstrom (PV Point oder Full Backup) wird vermutlich auch gebraucht, damit der Wechselrichter die
  Notstromreserve hält. An einer Anlage ohne eingerichteten Notstrom entlud der Akku darunter, belegt ist das nicht.
  Hinweis bei Voraussetzungen, „Reserve nachführen“ und Entlade-Bremse. Bei „Reserve hat nicht gehalten“ ist das die
  erste Prüfung. Z-068.

## 2.0.0b11 (Vorabversion, nicht an einer Anlage getestet)

Nach dem Update: Home Assistant neu starten, dann **Integration hinzufügen → „BYD HVS/HVM Manager“** und den Umstieg
bestätigen. Danach unter **Reparaturen** die alte Fassung entfernen ([Anleitung](docs/anleitung.md#umstieg-vom-alten-namen)).
Meldet der Marketplace „No manifest.json file found“: Home Assistant neu starten und das Update noch einmal installieren.

Neu:

- Neuer Name: **BYD HVS/HVM Manager – Akku- und Wechselrichter-Steuerung** (Domain `byd_hvs_manager`). Bis b10 hieß 2.0
  „Fronius Battery Manager“ (`fronius_battery_manager`). Z-067.
- Umstieg vom alten Namen: Der Dialog erkennt die alte Fassung, schaltet sie nach Bestätigung aus und übernimmt alles.
  Einstellungen und Stufen, Zustand (BMS-Log, Tagesarchiv, Rückstand je Modul, Warnungen), alle Entitäten mit denselben
  IDs und das Gerät mit Raum und Namen. Danach entfernt ein Hinweis unter „Reparaturen“ den alten Eintrag und den alten
  Ordner. Läuft die alte Fassung wieder, hält die neue an.
- Karten: erkennen 2.0 unter dem neuen Namen und weiter die alten Entitäts-IDs.
- „Reserve nachführen“ mit anderen Wechselrichtern (Z-064): Als Notstromreserve geht jede Zahl in % (wie in 1.x).
  Ungetestet an anderen Wechselrichtern. Bei Sungrow, SMA und GoodWe (erkannt an Name, Integration oder Gerät) gibt es
  kein „Aktiv“, nur „Nur beobachten“ – auch nicht, wenn die Einstellung aus einem Umzug kommt. Bei anderen „Aktiv“ nur mit
  dem Häkchen „Anderer Wechselrichter: Warnung gelesen“.

Geändert:

- Karten aus 1.x v1.62.3 (Tag, `d90f4ee`): erkennen 2.0 unter beiden Namen und beide ID-Präfixe, Texte mit dem neuen
  Namen; sonst wie in b10.
- Anleitung, „Reserve nachführen“: Bei der HVM sinkt der Ladestand von selbst „vermutlich um weniger“ als bei der HVS. Die
  Angabe „etwa die Hälfte“ aus b10 stützte sich auf eine einzige Anlage. Bild der Akku-Steuerung neu.
- README und Anleitung sagen deutlicher: Nur die Steuerung braucht den Fronius GEN24 Plus. Zellen, Warnungen und Archiv
  lesen den Akku direkt. Am Code geprüft, mit einem anderen Wechselrichter nie ausprobiert.

Behoben (nur Texte):

- Dialog „Allgemein“ und Anleitung nannten für die Energiezähler des Akkus Sensoren, die es mit fronius_modbus nicht gibt
  (`…mppt_module_2/3_lifetime_energy`, sie stammen von einer anderen Integration). Richtig sind „Speicher-Ladeenergie
  gesamt“ und „Speicher-Entladeenergie gesamt“ von fronius_modbus (am Code von 1.4.2 geprüft). Wer schon passende Zähler
  eingetragen hat, muss nichts ändern.
- Anleitung zur Steuerung: Die eingebaute Integration „Fronius“ kann mehr als messen. Sie reicht trotzdem nicht, ihr fehlt
  zum Beispiel die Notstromreserve.

## 2.0.0b10 (Vorabversion, nicht an einer Anlage getestet)

Neu:

- Reserve nachführen: Warnung, wenn der Akku trotz Reserve weiter entlädt (wie 1.x B-136, Paket 1.62.0; Z-061). Bisher
  sank die Reserve still bis zur Untergrenze mit, und die Karte zeigte „hält bei …“. Jetzt kommen eine Meldung und ein
  Eintrag im Logbuch, und die Karte zeigt 24 Stunden lang „Reserve hat nicht gehalten“.
  Regel: nur auf „Aktiv“ und nur unter der Reserve; mindestens 2 Punkte in höchstens 2 Stunden, danach mindestens einer in
  höchstens einer Stunde. Beim selben Halten höchstens alle 24 Stunden. Nur eine Warnung, die Reserve folgt weiter. Laut 1.x
  an den Aufzeichnungen einer HVS (zehn Monate) nachgerechnet ohne Fehlalarm; an einer Anlage noch nicht vorgekommen.
- Nur in 2.0: Beobachtet die Integration nur, ruht diese Prüfung. Dann hält niemand den Akku, er entlädt ganz normal.
- Karten aus 1.x 1.62.1 (`0462ecc`): Akku-Steuerung 0.48.1 mit dieser Anzeige, übrige Karten unverändert.

Behoben:

- Reserve nachführen hob die Reserve nie an, wenn der Akku nach dem Einschalten unter den Startwert fiel, bevor die
  Bestätigungszeit (10 bis 15 Minuten) um war. Er entlud dann bis zur alten Reserve. Dasselbe geschah, wenn man den
  Startwert im Betrieb über den Ladestand stellte. Jetzt hält er beim Ladestand, den er nach der Bestätigung hat (wie 1.x
  B-139; Z-062). Nimmt der Wechselrichter den Wert nicht an, versucht es 2.0 alle 5 Minuten weiter. An keiner Anlage geprüft.
- Anleitung, „Reserve nachführen“: Der Ladestand sinkt bei der HVS von selbst um rund 3 Punkte am Tag, nicht um „0,6 bis 3“.

## 2.0.0b9 (Vorabversion, nicht an einer Anlage getestet)

Geändert:

- Dialoge und Hinweise sind für neue Nutzer geschrieben (Z-058), Deutsch und Englisch. Jeder Dialog sagt jetzt in
  derselben Reihenfolge: was die Funktion tut, was vorher eingerichtet sein muss, was die beiden Schalter bedeuten.
  Angaben zu 1.x sind mit „Nur beim Umzug von 1.x“ markiert, meist im letzten Absatz.
- Das Menü unter „Konfigurieren“ sagt, womit man anfängt.
- Leere Felder: „der Helfer, den die Karte anlegt“ statt „Vorgabe aus der Helfer-Datei von 1.x“. Felder, die man nie von
  Hand ändert, tragen „(intern)“.
- Hinweise unter „Reparaturen“ nennen den Weg zur Lösung Schritt für Schritt. Der Hinweis zu ausgeschalteten Sensoren von
  byd_hvs (Türme, Module, Zellen) sagt, was ohne sie wirklich fehlt.
- Englisch: überall „Stage“ statt gemischt „Level“ und „Stage“, „Cap peaks“ wie in der Karte.
- Nur Texte; Verhalten, Vorgaben und Einstellungen sind unverändert.
- README: jede Karte mit eigenem Bild, der Energiefluss ganz vorne (Z-059). Bilder der Dialoge neu aufgenommen.

## 2.0.0b8 (Vorabversion, nicht an einer Anlage getestet)

Neu:

- Karte „PV-Energiefluss“ (`custom:pv-energiefluss-card`, Z-057): die ganze Anlage in einem Bild – Sonne je String,
  Haus, Netz, Akku und Geräte, mit Himmel, Tageskurve, „Heute“ und Rückblick. Im Dashboard „BYD Akku“ ist sie der erste
  Reiter; geöffnet wird weiter mit „Akku“. Abschalten oder damit öffnen: `energiefluss: false` bzw. `start`, auch im
  Formular „Dashboard bearbeiten“. Wer seine Reiter selbst festgelegt hat (`card.tabs`), bekommt nichts dazu.
- Die Karte sucht ihre Sensoren selbst: Leistungen, Ladestand, Kapazität und Geräte aus dem Energie-Dashboard, sonst die
  ab Werk eingeschalteten Sensoren der Fronius-Integration von Home Assistant (Netz und Akku dort als je zwei Sensoren).
  Ist etwas nicht eindeutig, rät sie nicht, sondern nennt es unter dem Bild. Alles lässt sich im Formular überschreiben.
  Deutsch und Englisch; andere Sprachen sehen Englisch.
- Herkunft: Karte „Energiefluss Neo“ 0.6.2 desselben Autors. Sie schaltet nichts selbst; ein Tipp auf den Akku öffnet
  die Akku-Steuerung. Geprüft mit nachgestellten Anlagen (`tests/energiefluss_test.mjs`) und im Wegwerf-HA in 2026.12.0
  und 2024.11.3 (`dev/test_energiefluss_ha.mjs`); **an keiner echten fremden Anlage gelaufen**.
- `karten/`: eigene Karten von 2.0. `werkzeuge/karten_holen.py` kopiert sie nach `frontend/` und trägt sie in den Lader
  ein; die Karten aus 1.x bleiben unverändert.

## 2.0.0b7 (Vorabversion, nicht an einer Anlage getestet)

Neu:

- Netzladen nach Strompreis (Z-047, neu in 2.0, ohne Vorbild in 1.x; **an keiner Anlage gelaufen**, Vorgabe „Aus“):
  Ist die PV-Prognose für den Tag nach dem Fenster schwach, startet es im billigsten zusammenhängenden Block des
  Fensters (Vorgabe 22:00–06:00, 3 h, Ziel 80 %) Laden & Halten – über Ziel, „Halten bis“ und den Schalter, nie den
  Wechselrichter. Einmal je Fenster entscheiden; laden nur, wenn die Prognose unter der Grenze liegt (Vorgabe 10 kWh)
  und der Block mindestens um den Abstand (Vorgabe 20 %) billiger ist als das Mittel der bekannten Preise danach,
  optional unter einem höchsten Preis. Aussetzen bei laufendem Laden & Halten, Modus ≠ Automatik, Notstrom,
  Kalibrierhilfe, fälligem Vollladen, Zeitplan-Fenster im Block, weniger als 15 Minuten, Ladestand am Ziel. Danach das
  Ziel wie vorher (wenn es niemand geändert hat); im Probelauf „beendet“ 30 s nach dem Blockende, ohne „Achtung“-Zeile,
  und der Schalter im Schatten wieder aus (sonst setzte die nächste beobachtete Nacht mit „Laden & Halten läuft schon“ aus).
  Preisliste als Attribut des Preis-Sensors, Formate am Quelltext geprüft: Nord Pool (Marketplace), EPEX Spot, ENTSO-e,
  Energi Data Service, Frank Energie, Amber; Tibber-Preise (Marketplace, Diagramm-Entität) nur laut Doku; Attribut einstellbar (auch
  `rates` wie bei Octopus, dessen Tagespreise aber auf zwei Ereignis-Entitäten liegen); Abschnitte 15 min bis 1 h und
  verschieden lang (ein langer Abschnitt zählt ab jetzt bzw. bis zum Blockende), Zeitumstellung beachtet. Nord Pool und Tibber aus HA selbst liefern keine Liste. Eigener Dialog,
  Stufen-Auswahl am Gerät (lässt sich ohne Preis-Sensor und Prognose nicht einschalten) und die erste eigene
  Merker-Entität von 2.0 (`text`, versteckt, Diagnose, mit Plan in den Attributen). Kein Helfer, keine Karte, nichts im
  Umzug oder in der Aufräum-Liste. Geprüft: Unit-Tests (Formate je mit Blocksuche, Blockwahl, Abläufe), Wegwerf-HA in
  2026.12.0 und 2024.11.3 je 30/30 (`dev/test_preisladen_ha.mjs`).
- Umzug von 1.x: Die Eingaben der alten Steuer-Automationen (alle 17 Steuer-Blueprints mit der Lade-Grenze, z. B. ein eigener Helfer für die
  Ladeleistung) werden beim Umzug gemerkt. Die Dialoge der Funktionen bieten sie weiter als Vorgabe an, auch wenn die
  alten Automationen danach gelöscht sind (vorher nur, solange es sie gab). Übernommen wird dabei nichts: Jede Funktion
  bleibt „Aus“, bis sie im Dialog eingeschaltet wird. Die Helfer von 1.x bleiben der Speicher von 2.0 (live gelesen).
- Aufräum-Liste: Im Menü der Optionen steht „Aufräumen nach dem Umzug von 1.x“. Es zeigt je Funktion die alten
  Automationen von 1.x mit einem Urteil und die Blueprint-Dateien von 1.x mit der Zahl der Automationen, die sie noch
  benutzen. Verglichen wird Wert für Wert mit dem, was der Dialog der Funktion nach dem Löschen zeigen würde:
  „kann gelöscht werden“ nur, wenn dabei nichts verloren geht; „erst den Dialog … einmal speichern“ nur, wenn der Dialog
  ihre Werte zeigt und Speichern sie übernimmt; sonst „selbst vergleichen“ (mehrere alte Automationen einer Funktion –
  dann liest der Dialog keine –, im Dialog stehen andere Werte, ihre Eingaben sind nicht lesbar, oder sie nennt eine
  Entität, die in 2.0 nirgends eingetragen ist, z. B. eine eigene Notstromreserve im Zeitplan). Laufende alte
  Automationen: „ausschalten“ (2.0 steht auf „Aktiv“ und beobachtet nur, solange sie läuft; bei den Warnungen käme jede
  doppelt) oder „noch nötig“. Ohne Blueprint: „selbst prüfen“. Nur eine Übersicht: Es ändert und löscht nichts.
- Aufräum-Liste: Lädt ein Browser zusätzlich das Karten-Paket von 1.x (ab v1.49.0), meldet der Lader von 2.0 dessen
  Fassung an die Integration (WebSocket `fronius_battery_manager/karten_1x`, nur die Versionsnummer, keine Adresse).
  Die Liste nennt es dann mit Fassung und Uhrzeit: Es kann weg, außer für den Weg zurück zu 1.x. Ist es neuer als die
  Karten in 2.0, steht das dabei (angezeigt wird trotzdem die Fassung aus 2.0). Gemerkt wird nur bis zum nächsten
  Neustart, keine Datei. Nicht erkannt: Karten-Pakete vor v1.49.0 und einzeln eingetragene Karten. `stand.json` der
  Karten nennt jetzt die Fassung von 1.x, aus der sie stammen.
- Für die Akku-Steuerungs-Karte: WebSocket-Abo `fronius_battery_manager/funktionen` (nur Admins), Format 1
  `{"v": 1, "geladen": …, "funktionen": {…}}`. Je Funktion (Schlüssel = Basisname des 1.x-Blueprints) sagt es, ob sie
  im Menü an ist, welche Stufe wirklich gilt und warum nicht (alte Automation an, nicht prüfbar, nicht bereit), welche
  alten Automationen an sind und welche Stufen-Helfer 2.0 liest. Der Stand kommt sofort und dann bei jeder Änderung
  (Optionen, Eintrag geladen/entladen, eine Automation an/aus). Die Karte nutzt es ab Akku-Steuerung 0.39.0
  (1.x B-101 Teil 2). Beide Befehle sind jetzt in
  `async_setup` angemeldet, also auch, wenn der Eintrag beim Einrichten scheitert – nicht aber, wenn er schon beim
  Start von HA deaktiviert war.
- Die Version von 2.0 steht jetzt am Gerät „Fronius Battery Manager“ (Einstellungen → Geräte & Dienste → Fronius
  Battery Manager → Gerät, Zeile „Version …“). Vorher zeigte HA sie nirgends.
- Diagnose: Ziele von Meldungen (`notify.…`, meist mit dem Namen des Handys) und Links werden in der ganzen Datei
  ersetzt, auch in Fehlertexten der Funktionen. Vorher konnte der Dienst einer fehlgeschlagenen Meldung darin stehen.
- Vollständige Anleitung, Deutsch und Englisch, mit Bildern. Drei Seiten: Anleitung (`docs/anleitung.md`,
  `docs/guide.md`: von byd_hvs über Dashboard und Warnungen bis Umzug von 1.x, Updates, HA Container oder Core,
  Fehlersuche und „Alles entfernen“), Karten (`docs/karten.md`, `docs/cards.md`) und Akku-Steuerung
  (`docs/steuerung.md`, `docs/control.md`). Sie kommt ohne die Anleitung von 1.x aus. Dazu eine neue README. Die Links
  in Dialogen und Reparatur-Hinweisen zeigen jetzt auf diese Anleitung.

Nachgezogen aus 1.x v1.47.0 bis v1.61.6 (Integration 1.5.0):

- Lade-Grenze (neu in 1.x v1.53.0, B-102; Blueprint aus fa55ba9, im Tag gleich): dritter Abschnitt im Dialog „Bremsen“ mit
  eigener Stufe (Vorgabe Aus). Begrenzt im Akku-Modus „Automatik“ die Ladeleistung aus PV über die PV-Ladebegrenzung
  des Wechselrichters (Standard 5 kW ab 80 % Ladestand, oder immer), sobald der Akku mit mindestens 80 % der Grenze
  lädt; löst 3 Punkte unter dem Startwert, nach 2 Minuten ohne Laden, bei Notstrom oder wenn die Stufe nicht mehr
  „Aktiv“ ist. Die Lade-Bremse hat Vorrang und gibt beim Lösen an die
  Lade-Grenze zurück (statt auf das Maximum). Prüft zur Sekunde 15 und 45 (nie zugleich mit der Lade-Bremse), dazu
  10 Sekunden nach einer Änderung des Steuermodus oder nach dem Lösen der Lade-Bremse. PV-Ladebegrenzung, Akku-Leistung
  und Lade-Bremse kommen aus dem Abschnitt Lade-Bremse, Notstrom-Sensoren leer = die von „Laden & Halten“. Braucht die
  drei Helfer aus der Helfer-Datei von 1.x 1.53.0 (2.0 legt keine an). Wie der Blueprint aus fa55ba9 (75 Abläufe ×
  Deutsch und Englisch, darunter Prüffall g15 aus 1.x, dazu 84 Fehlerproben; im Wegwerf-HA gleiche Schreibvorgänge
  und gleiches Logbuch wie der Blueprint); die Lade-Bremse mit Rückgabe wie ihr Blueprint aus fa55ba9 (41 Abläufe,
  davon 10 neu), der Wochenbericht nennt die Lade-Grenze in der Stufenliste (12 statt 11). Hinweise, wenn noch eine
  alte Lade-Grenze läuft oder die Begrenzung stehen bleibt, weil niemand sie löst. Umzug und Aufräum-Liste kennen sie;
  im Abo `funktionen` unter `fronius_akku_lade_grenze`. Die Karte (Akku-Steuerung 0.41.1, in dieser Fassung) zeigt sie
  mit Stufe, Werten und dem Stand aus 2.0.

- Akku-Steuerung: Steht der Speicher-Steuermodus gleich nach einer Korrektur (bis 1 Minute) wieder auf dem alten Wert,
  kommt ein Hinweis (wie 1.x B-073): Meist schreibt dann ein zweites Programm über Modbus in den Wechselrichter. Ins
  Logbuch jedes Mal, als Meldung bei der Prüfung alle 5 Minuten nur zur vollen und halben Stunde, nach einem Neustart
  sofort. Ging die Korrektur gar nicht durch, bleibt es bei „ließ sich nicht stellen“. Mit dem Blueprint aus v1.47.0
  verglichen (71 Abläufe × Deutsch und Englisch, davon 16 neu).
- Akku-Steuerung: Handbetrieb (wie 1.x B-118, Blueprint aus v1.56.0). Liegt der Helfer „Akku Handbetrieb bis“ in der
  Zukunft, stellt die Prüfung alle 5 Minuten und nach einem Neustart den Steuermodus und die
  Netz-Lade-/Entladeleistung nicht zurück; ins Logbuch höchstens alle 30 Minuten, was sie sonst korrigiert hätte.
  Akku-Modus, Ziel und Höchstdauer gelten weiter, die anderen Funktionen laufen weiter. Neue optionale Rolle
  „Handbetrieb bis“ im Dialog (Abschnitt Helfer, Vorgabe `input_datetime.akku_handbetrieb_bis`); der Umzug übernimmt
  sie aus der alten Automation. Fehlt der Helfer, ändert sich nichts. Mit dem Blueprint aus v1.56.0 verglichen (79
  Abläufe × Deutsch und Englisch, davon 8 neu; die 71 alten Spuren auch mit dem neuen Blueprint unverändert; 79
  Fehlerproben); im Wegwerf-HA 59/59 in 2026.12.0 und 2024.11.3. Für die Karte meldet das Abo
  `fronius_battery_manager/funktionen` beim Eintrag `fronius_akku_steuerung` den Helfer im neuen Feld `handbetrieb`
  (nur solange die Steuerung läuft; Format 1 bleibt, abgestimmt mit 1.x). Ab Akku-Steuerung 0.45.0 (v1.57.0) zeigt die
  Seite „Steuerung“ damit den Kasten „Handbetrieb“ auch unter 2.0.
- Abo `fronius_battery_manager/funktionen`: neues Feld `ids` (Z-049, für 1.x B-072 Teil 2, abgestimmt mit 1.x). Steht
  eine Rolle mit fester Vorgabe in 2.0 auf einer anderen Entität (z. B. `input_number.charging_power` statt
  `input_number.akku_ladeleistung`), meldet 2.0 der Akku-Steuerungs-Karte „Vorgabe → Entität“. So liest und stellt die
  Karte den Helfer, den 2.0 liest, statt der festen ID von 1.x. Nur Abweichungen, unabhängig von der Stufe; eine leere
  Rolle ist die Vorgabe. Zeigen Rollen mit derselben Vorgabe auf verschiedene Ziele, fehlt der Schlüssel und die
  Vorgabe steht in `ids_konflikt`. Format 1 bleibt, ältere Karten übergehen das Feld; die Kartenseite ist Akku-Steuerung
  0.46.0 (v1.58.0, siehe unten). Unit-Tests 119/119 in 2026.12.0 und 2024.11.3; im Wegwerf-HA Abo-Test 24/24 in beiden Fassungen.
- Laden & Halten: Hält es über die Entladesperre und löst sich die Lade-Bremse, setzt es die Sperre 10 Sekunden nach
  ihrem Merker wieder (wie 1.x B-088), nicht erst bei der nächsten Prüfung alle 5 Minuten. Gelingt es, steht es nur im
  Logbuch; scheitert es, kommt eine Meldung wie bei der Prüfung (nur zur vollen und halben Stunde). Mit dem Blueprint aus
  v1.47.1 verglichen (133 Abläufe × Deutsch und Englisch, davon 14 neu).
- Sensor „Ausgleich aufgeholt (experimentell)“ wie in der Begleit-Integration 1.2.0 (B-095): je Modul, wie viel der
  Ausgleich es gegenüber dem Median seines Turms verschoben hat (Ausgleichsminuten im Tagesarchiv × 66 mA, 7/30/90
  Tage; gerechnet, nicht gemessen). Ab Werk deaktiviert, ohne Langzeitstatistik. Gleicher Schlüssel wie in 1.x: Der
  Umzug nimmt einen vorhandenen Sensor mit (bleibt aus oder an, wie er war). `health.py` ist wieder byte-gleich mit 1.x.
- Sensor „Rückstand je Modul (experimentell)“ wie in der Begleit-Integration 1.3.1 (B-096, B-097): je Modul, wie viel
  Ladung es weniger hat als der Median seines Turms (Ah, mit Spanne). Gemessen beim Laden an der Stufe um 3,34 V, die
  Zellspannung um Strom × Widerstand berichtigt; den Widerstand je Zelle lernt 2.0 selbst aus Stromsprüngen im
  Recorder; dazwischen mit den Ausgleichsminuten weitergerechnet. Rechnet stündlich, aber nur, solange der Sensor
  aktiviert ist (ab Werk aus, ohne Langzeitstatistik). Stand in `.storage/fronius_battery_manager.modul_soc`; der
  Umzug nimmt den Stand von 1.x mit (bei Rückweg und zweitem Umzug gilt der jüngere letzte Lauf), ein fremder oder
  kaputter Stand wird verworfen. Diagnose nur mit Status und Zählern. `modul_soc.py` ist byte-gleich mit 1.x; neu dazu
  `tests/test_modul_soc.py` mit erfundenen Recorder-Daten (`dev/modul_soc_stand.py`). Der Sensor nennt auch die
  Turmnummer je Listenplatz, ob gerade gerechnet wird und warum ein Turm kein Ergebnis hat (B-097).
- Dauerverlust je Modul (aus der Begleit-Integration 1.4.0, Tag d3146c7): Verliert ein Modul jeden Tag etwas mehr als
  die übrigen, lernt „Rückstand je Modul“ das aus den Messungen und rechnet es zwischen zwei Messungen mit ein. Gilt
  erst ab 5 Messungen über 21 Tage und nur, wenn der Verlust mindestens dreimal so groß ist wie seine Unsicherheit und
  der mitgeschätzte Ausgleichsstrom plausibel bleibt (Faktor 0,5–1,5); bis dahin „lernt“. Dazu zählt der Ausgleich mit,
  der zwischen der Messung und dem Ende derselben Ladung lief, und der Stand bleibt auf den Median der Module bezogen.
  `modul_soc.py` ist wieder byte-gleich mit 1.x; neue Attribute `verlust_…` und `ausgleich_ma`, Diagnose nur Status und
  Zähler. Ein Stand aus 1.3.x bleibt gültig: Der erste Lauf holt die Messungen der letzten Tage aus dem Recorder nach,
  der Rückstand selbst ändert sich dadurch nicht. Unit-Tests 132/132 in beiden Fassungen (13 neu, erfundene Verläufe);
  Umzug im Wegwerf-HA, je Fassung: von 1.3.2 mit eingeschaltetem Sensor 85/85, ausgeschaltet 82/82, von 1.4.0 85/85. Das
  Nachholen prüfen nur die Unit-Tests (der Recorder des Wegwerf-HA hat einen anderen Turm). An keiner Anlage mit 2.0.
- „Rückstand je Modul“ lernt auch bei 30 bis 60 Sekunden Abfrage und sagt, wenn er nicht lernen kann (wie 1.x B-134 und
  B-135, Begleit-Integration 1.5.0, Tag 3a7a24d). Bisher zählten nur Abfragen im Abstand von höchstens 25 Sekunden, sonst
  blieb er ohne Grund bei „lernt 0/100“. Jetzt lernt er bis zu einem üblichen Abstand von 80 Sekunden; dass die
  Zellspannung nach einem Stromsprung noch nachgibt, wird herausgerechnet. Bis 25 Sekunden rechnet er wie bisher. Wer
  wegen des Abstands nichts lernen konnte, fängt einmal neu an und holt bis zu 10 Tage aus dem Recorder nach, alle anderen
  behalten das Gelernte. Neue Attribute `abfrage_abstand_s` (je Turm, auch in der Diagnose) und `abfrage_abstand_max_s`;
  die Karte zeigt damit „Abfrage zu selten“ oder „Auslesen zu lang“. Nach einer Änderung des Abfrageintervalls gilt der alte
  Abstand nicht mehr, auch bei ausgeschaltetem Sensor; den Zeitpunkt nimmt der Umzug aus 1.x mit. `modul_soc.py` ist
  byte-gleich mit 1.x. Unit-Tests 143/143 (10 neu, erfundene Verläufe). Im Wegwerf-HA in
  2026.12.0 und 2024.11.3: Sensor 11/11 (`dev/test_modul_soc_takt_ha.mjs`, neu), Umzug von 1.5.0 mit eingeschaltetem Sensor
  90/90, ausgeschaltet 87/87, von 1.4.1 90/90. An HVM und an Anlagen mit mehreren Türmen
  nicht geprüft, auch in 1.x nicht.
- Zeitplan: nimmt dem Vollladen das Ziel nicht mehr weg (wie 1.x B-130, Blueprint aus v1.61.2). Endete ein Zeitfenster
  genau zur Prüfzeit des Vollladens und lud vorher nicht mehr, stellte der Zeitplan eine Minute später das alte Ziel zurück:
  Das Vollladen endete z. B. schon bei 80 %, oder das Ziel blieb danach auf dem Wert des Zeitfensters. Jetzt räumt er erst
  auf, wenn der Akku-Modus seit 30 Sekunden wieder „Automatik“ ist; ein Zeitfenster, das in dieser Zeit beginnt, setzt
  aus. Wählst du gleich nach einem Zeitfenster von Hand „Laden aus Netz“ oder „Entladen“, kommt das alte Ziel erst danach
  zurück. Mit dem Blueprint verglichen (76 Abläufe × Deutsch und Englisch, davon 11 neu; die 65 alten Spuren auch mit dem
  neuen Blueprint unverändert; 96 Fehlerproben). Im Wegwerf-HA laufen Steuerung, Laden & Halten, Zeitplan und Vollladen
  zusammen (`dev/test_zeitplan_vollladen_ha.mjs`, acht Fälle mit Neustart beim Vollladen): 48/48 in 2026.12.0 und
  2024.11.3, mit dem alten Stand fallen in vier Fällen 9 von 27 Prüfungen durch. `dev/test_zeitplan_ha.mjs` 35/35 in
  beiden. An keiner Anlage geprüft.
- Netzladen nach Strompreis: dieselbe Regel beim Zurückstellen des Ziels (nur 2.0, ohne Vorbild in 1.x), mit Unit-Test;
  `dev/test_preisladen_ha.mjs` danach wieder 30/30 in 2026.12.0 und 2024.11.3.
- Winter-Schonung, Ausgleichs-Halten und Ladesperre („Modul nachrüsten“): Das alte Ziel kommt erst zurück, wenn der Akku
  nicht mehr aus dem Netz lädt oder von Hand entlädt (wie 1.x B-131, B-132, B-133, Blueprints aus v1.61.5). Das behebt drei
  Fehler: Endete das Halten genau zur Prüfzeit des Vollladens, blieb nach Winter-Schonung und Ausgleichs-Halten deren Ziel
  stehen (z. B. 10 oder 70 % statt 80 %), nach der Ladesperre hörte das Vollladen schon beim alten Ziel auf. Und wähltest du
  nach dem Halten „Entladen“, kam kurz darauf das alte Ziel zurück; lag der Ladestand darunter, endete das Entladen sofort.
  - Ladesperre: Die Sperre am Wechselrichter löst weiter sofort. Nur das Ziel wartet; die Meldung am Ende sagt es, das
    Nachholen steht im Logbuch.
  - Winter-Schonung und Ausgleichs-Halten warten auch, bis sich der Akku-Modus seit 30 Sekunden nicht geändert hat. Das
    Ausgleichs-Halten stellt seine Stufe erst dann auf „Nur beobachten“. Hast du das Ziel beim Entladen selbst geändert,
    räumen beide gleich auf und dein Ziel bleibt.
  - Wählst du gleich nach dem Ende von Hand „Laden aus Netz“, lädt der Akku bis zum Ziel des Haltens.

  Mit den Blueprints verglichen, je Deutsch und Englisch: Ladesperre 51 Abläufe (18 neu, 1 geändert), Winter-Schonung 100
  (4 neu, 2 geändert), Ausgleichs-Halten 147 (6 neu, 3 geändert) – alle gleich; 68, 144 und 157 Fehlerproben, jede erkannt
  oder nachweislich ohne Wirkung. Im Wegwerf-HA laufen Steuerung, Laden & Halten, Ladesperre, Winter-Schonung, Ausgleichs-Halten und Vollladen
  zusammen (`dev/test_halten_vollladen_ha.mjs`, 13 Fälle, zwei davon mit Neustart): in 2026.12.0 und
  2024.11.3 je 79 von 80 Prüfungen grün; rot war nur „Neustart beim Entladen“, weil der Test zu kurz wartete. Dieser Fall
  ist mit längerer Wartezeit allein wiederholt, grün. Gegen
  die echten Blueprints aus v1.61.5, je in beiden Fassungen: Ladesperre 53/53 (in 2024.11.3 ebenfalls in der Wiederholung
  mit längerer Wartezeit), Ausgleichs-Halten 52/52, Winter-Schonung 46/46. Den laufenden Durchgang von
  Winter-Schonung und Ausgleichs-Halten stellt der Test her, er wartet keine Stunden. An keiner Anlage geprüft.
- Karten aus 1.x v1.61.6 (Tag, 2dcbe66): Akku-Zellen 0.51.2 mit diesem Hinweis, übrige Karten unverändert. Im Wegwerf-HA in beiden
  Fassungen: `dev/test_karten.mjs` je 42/42 (2 neu), Probe im Browser ohne Befund.
- Karten aus 1.x v1.61.5 (Tag, fecbf5c): Akku-Steuerung 0.47.5, geändert sind nur die Stände der Blueprints.
  Geprüft im Wegwerf-HA in 2026.12.0 und 2024.11.3: `dev/test_karten.mjs` je 40/40, Probe im Browser ohne Befund.
- Karten aus 1.x v1.61.3 (Tag, f48f22c): Akku-Steuerung 0.47.3, geändert sind nur die Stände der Blueprints.
  Geprüft im Wegwerf-HA in 2026.12.0 und 2024.11.3: `dev/test_karten.mjs` je 40/40, Probe im Browser ohne Befund.
- Karten aus 1.x v1.61.2 (Tag, 84f08ff): Akku-Steuerung 0.47.2 zeigt ein Zeitfenster auch dann als
  „setzt aus“, wenn das alte Ziel noch nicht zurückgestellt ist.
  Geprüft im Wegwerf-HA in 2026.12.0 und 2024.11.3: `dev/test_karten.mjs` je 40/40, Probe im Browser ohne Befund.
- Karten aus 1.x v1.61.1 (Tag, f9a7773): Akku-Steuerung 0.47.1 (B-129). Fehlt in den Energie-Einstellungen die Entladung des
  Akkus, zeigt der Fahrplan statt einer zu flachen Kurve den Hinweis „Keine Prognose …“. 2.0 rechnet selbst kein
  Verbrauchsprofil, hier ändert sich nur die Karte; Anleitung Kapitel 9 ergänzt. Geprüft im Wegwerf-HA
  mit echtem 2.0, je Fassung: Einrichten 17/17, Karten-Test 40/40, 15/15, `ids` 20/20, Fenster „Paket“ ohne neue Warnung.
  Der neue Hinweis selbst ist unter 2.0 nicht eigens geprüft (nur in den Tests von 1.x).
- Karten aus 1.x v1.61.0 (Tag, b545411): Akku-Steuerung 0.47.0, Akku-Zellen 0.51.1, übrige Karten unverändert. Der
  Fahrplan rechnet die Zeitfenster des Zeitplans und ein fälliges Vollladen der nächsten 24 Stunden mit (B-127), „Demnächst“
  nennt Ziel, Ende und den Grund, wenn der Zeitplan voraussichtlich aussetzt. Steht die Funktion in 2.0 nicht auf „Aktiv“, fehlt
  sie in der Kurve. Beim Dauerverlust steht nach 21 Tagen „lernt, 3/5 Messungen“ oder „noch unklar“. In 2.0 selbst ist dafür
  nichts geändert. Geprüft gegen die Kerne von 2.0 (Zeitplan und Vollladen zusammen, 20.000 Zufallspläne, 24 h im
  Minutentakt): 19.990 in jeder Entscheidung gleich, Ladestand höchstens 2,6 Punkte daneben. Im Wegwerf-HA mit echtem
  2.0, je Fassung: Vorschau gegen echten Zeitplan und echtes Vollladen 8/8 und 11/11 (auch mit eigenen Helfern aus dem
  Dialog), Einrichten 17/17, Karten-Test 40/40, Lade-Grenze und Einrichtung 15/15, Helfer aus `ids` 20/20, Handbetrieb
  13/13, Fenster „Paket“ ohne neue Warnung.
- Karten aus 1.x v1.60.0 (Tag, 904bf61): Akku-Zellen 0.51.0, übrige Karten unverändert. Das Modul-Fenster zeigt den
  Dauerverlust („Dauerverlust 50 mAh/Tag“, „kein Dauerverlust“, „Dauerverlust: lernt, Tag 6/21“); Tiefstwert, jetzt und
  Höchstwert unter den Zellbalken sind einzeln schaltbar (0.50.0). Geprüft im Wegwerf-HA mit echtem 2.0, je Fassung:
  Einrichten 17/17, Karten-Test 40/40 (neu: Dauerverlust vom Speicher bis zur Anzeige), Lade-Grenze und Einrichtung
  15/15, Fenster „Paket“ ohne neue Warnung.
- Karten aus 1.x v1.58.0 (Tag, 9d8fabb): Akku-Steuerung 0.46.0, Akku-Bilanz 0.6.0, Akku-Zellen 0.49.0. Die
  Akku-Steuerung nimmt unter 2.0 die Helfer aus dem Feld `ids` (B-072 Teil 2): Weicht eine Rolle von der Vorgabe ab,
  zeigt und stellt sie genau diesen Helfer, auch gegen die eigene Kartenkonfiguration (nur `false` = aus bleibt), und
  „Helfer anlegen“ bietet den ersetzten nicht an. Das gilt für Helfer und tiefste/höchste Zellspannung; andere eigene
  Sensor-Angaben bleiben. Bei `ids_konflikt` bleibt sie bei der Vorgabe und zeigt „2.0 liest hier mehrere Helfer“.
  Akku-Zellen (B-123–B-125): Kapazität auch brutto, SOC-Anzeige vor und nach der Korrektur; ohne Akku in den
  Energie-Einstellungen nimmt die Kachel „rein / raus“ die Akku-Zähler aus dem Tagesarchiv – unter 2.0 die aus den
  Optionen („Akku geladen/entladen – Energiezähler“), die das Archiv von 2.0 genauso schreibt (unter 2.0 nicht eigens
  geprüft). Geprüft im Wegwerf-HA mit echtem 2.0, je Fassung (2026.12.0, 2024.11.3): Einrichten 17/17, Karten-Test
  38/38, Lade-Grenze und Einrichtung 15/15, Kasten „Handbetrieb“ 13/13, Fenster „Paket“ ohne neue Warnung, Helfer
  aus `ids` 20/20 (Regler „Leistung“ stellt `input_number.charging_power`, „Helfer anlegen“ ohne
  `input_number.akku_ladeleistung` – auch wenn die Karte die Rolle nicht einträgt –, eigene Sensor-Angaben bleiben,
  kein Neuaufbau bei gleichen `ids`, Rückfall ohne Abweichung, eigene `power_entity` verliert, `false` bleibt aus,
  Konflikt beim sanften Netzladen mit Hinweis).
- Karten aus 1.x v1.57.0 (Tag, d775dfa): Akku-Steuerung 0.45.0, Akku-Bilanz 0.6.0, Akku-Zellen 0.48.0. Akku-Bilanz und
  Akku-Steuerung finden die Sensoren von byd_hvs auch unter anderen IDs, mit Hinweis für Admins, wenn der Ladestand
  fehlt (B-119); Akku-Zellen sucht mit demselben Baustein. Unter 2.0 zeigt die Seite „Steuerung“ den Kasten
  „Handbetrieb“ (B-121): Er setzt den Helfer, den 2.0 im Abo meldet; `manual_entity: false` blendet ihn aus. Geprüft
  im Wegwerf-HA mit echtem 2.0, je Fassung (2026.12.0, 2024.11.3): Einrichten 17/17, Karten-Test 38/38, Lade-Grenze
  und Einrichtung 15/15, Fenster „Paket“ ohne neue Warnung. Kasten „Handbetrieb“ (1 h setzt den Helfer, 2.0 stellt
  nicht zurück, „Beenden“ → nächste Prüfung korrigiert, `manual_entity: false` → Kasten weg, Stufe „Aus“ → Kasten
  weg): 13/13.
- Karten aus 1.x v1.56.0 (Tag, ef3ce93): Akku-Zellen 0.47.0 und Akku-Steuerung 0.44.0. Sensorsuche, wenn byd_hvs
  andere Entitäts-IDs hat (B-111, Issue #3), Zell-Rangliste im Zustandsbericht (B-113), Ansicht „Zyklen“ in „Verlauf &
  Bericht“ (B-115), Akkugröße ohne Sensor „Type“ (B-116), Kopf-Text (B-117), Handbetrieb in der Karte (B-118, unter 2.0
  ausgeblendet). Das Fenster „Paket“ zeigt unter 2.0 die Zeile „Blueprints“ grau als „nicht gebraucht“ (B-114) – der
  orange Punkt aus v1.55.1 ist weg. Geprüft im Wegwerf-HA mit echtem 2.0, je Fassung (2026.12.0, 2024.11.3):
  Einrichten 17/17, Karten-Test 38/38, Lade-Grenze und Einrichtung 15/15, Fenster „Paket“ mit Blueprint-Zeile grau.
- Karten aus 1.x v1.55.1 (Tag, 7be9a60; davor v1.55.0): Knopf „Paket“ in Akku-Zellen 0.43.1 und Akku-Steuerung 0.42.0
  (B-110) – ein Fenster mit der Fassung jeder Karte, den Integrationen und Blueprints, zum Kopieren für die Fehlersuche;
  die anderen Karten melden ihm ihre Fassung. Akku-Zellen 0.43.1 erklärt, wie eine Kapazitätsmessung zustande kommt
  (B-108). Unter 2.0 bekannt: Sind Blueprints von 1.x übrig, warnt das Fenster „… älter – Akku-Steuerung: Blueprints
  aktualisieren“ (oranger Punkt) – unter 2.0 werden sie nicht gebraucht (behoben mit v1.56.0); die Spalte „Server“ und
  „Karten geladen über“ bleiben leer, weil 2.0 die Karten selbst lädt. Geprüft im Wegwerf-HA mit echtem 2.0, je Fassung: Karten-Test 38/38,
  Lade-Grenze und Einrichtung wie bei v1.54.0 (15/15); das Fenster „Paket“ in 2026.12.0.
- Karten aus 1.x v1.54.0 (Tag, d9a8878; davor v1.53.2, v1.53.1, v1.53.0): Akku-Zellen 0.42.0 (B-099, B-100, B-103,
  B-106) – im Zustandsbericht (HTML) und im Fenster „Verlauf & Bericht“ zeigt ein Kästchen beim Überfahren eines
  Diagramms alle Werte des Tages; am Handy folgt es dem Finger beim seitlichen Wischen, halten markiert keinen Text.
  Gelbe und rote Tabellenfelder nennen ihre Schwelle. Im Zustandsbericht erklären sich dazu Begriffe (gepunktet
  unterstrichen) und die Zahlen ihrer Zeilen und Spalten in 1–2 Sätzen, beim Drucken unsichtbar. Akku-Steuerung 0.41.1 – fragt 2.0 je Funktion, ob es sie ausführt (Abo
  `funktionen`, B-101), und zeigt z. B. „In 2.0 aus – schaltet nichts“ oder „2.0 auf Beobachten – schaltet nicht“;
  Feld für die Lade-Grenze (B-102). Ihre „Einrichtung“ ist unter 2.0 aus (B-105, ab
  Paket 1.53.1 / Akku-Steuerung 0.41.1): keine Zeile „Einrichtung: Die Automation fehlt für …“, kein Fenster, keine
  Automation von 1.x – die ließe 2.0 aufs Beobachten zurückfallen. Geprüft im Wegwerf-HA mit echtem 2.0, je Fassung:
  Karten-Test 38/38, Lade-Grenze in der Karte (aktiv, beobachten, aus), keine Einrichtungs-Zeile und kein Fenster
  (mit allen Helfern, ohne Automation von 1.x, Stufe „Aktiv“ und „Nur beobachten“, auch nach dem Neuladen).
- Karten aus 1.x v1.52.1: Akku-Zellen 0.39.1 zeigt im Modulkasten und im Modul-Fenster, was der Ausgleich aufgeholt
  hat (Option `balance_gain`) und den Rückstand je Modul (Option `module_lag`) – jeweils nur, wenn der Sensor
  aktiviert ist; ohne Ergebnis „noch offen“, „rechnet …“, „Fehler“ oder „keine Daten“ mit Grund im Tooltip, bei
  mehreren Türmen richtig zugeordnet.
- Karten aus 1.x v1.50.0 (Akku-Zellen 0.37.0, Akku-Bilanz 0.5.0, Akku-Steuerung 0.38.5):
  - Wirkungsgrad „–“ statt eines Werts über 100 %, wenn die Akku-Zähler der Energie-Einstellungen mehr raus als rein
    zeigen, mit „Statistik prüfen“ oder „noch zu wenig Daten“ (wie 1.x B-090); dazu eine Prüfung je Monat: Ein Monat
    mit mehr als einem vollen Akku raus als rein macht die Kachel gelb und wird genannt (B-092).
  - „Noch keine Messung“ nennt die Grenzen für leer und voll (B-091; in 2.0 dieselben wie im Tagesarchiv).
  - Kachel „Steuermodus“: Die Entladesperre von Laden & Halten zeigt sie auch ohne die Register-Sensoren, mit derselben
    Entscheidung wie Kopf und Statuszeile (B-093).
  - Zeitraum 7 und 14 Tage in „Verlauf & Bericht“ und im BMS-Log (B-094).
  - Nicht übernommen: die Paketversion von 1.x in „Akku-Info“ (B-089). Sonst stünde dort „Paket 1.50.0“, auch wenn
    das Karten-Paket von 1.x zusätzlich geladen ist (so bei allen 1.x-Nutzern). Der Lader von 2.0 fängt diese Meldung
    ab, ohne Fehler. „Akku-Info“ zeigt in 2.0 nur die Kartenversion; die Version von 2.0 steht auf der Seite der
    Integration.

## 2.0.0b6 (Vorabversion, nicht an einer Anlage getestet)

Nachgezogen aus 1.x v1.45.1 bis v1.46.1:

- Laden & Halten: Aus und gleich wieder Ein lässt die Notstromreserve nicht mehr oben (wie 1.x B-085). Wurde Laden &
  Halten ausgeschaltet und wieder eingeschaltet, während das Ende noch aufräumte, schaltete das Ende den neuen Start am
  Schluss wieder aus. Der Start lief trotzdem weiter, hob die Reserve an und merkte sich keinen Wert von vorher. Danach
  war Laden & Halten aus, die Reserve oben, und auch das Nachholen alle 15 Minuten konnte nichts zurückstellen. Jetzt
  hört das Ende auf, sobald Laden & Halten wieder an ist; der neue Start liest Schalter und Wert von vorher frisch und
  beginnt nicht, wenn Laden & Halten schon wieder aus ist. Wie der Blueprint aus v1.45.1 (119 Abläufe × DE/EN
  verglichen, davon 4 neu).
- Karten aus dem Karten-Paket v1.46.1: Akku-Zellen 0.34.0 zeigt die SOC-Feinkalibrierung unter „Verlauf & Bericht“
  (1.x B-086). Akku-Steuerung 0.38.2 hat den Knopf „Alles zurücksetzen“ aus 1.x, blendet ihn mit 2.0 aber aus (1.x
  B-087): Er kennt nur die Automationen von 1.x. Für 2.0 soll das Zurücksetzen später die Integration übernehmen.

## 2.0.0b5 (Vorabversion, nicht an einer Anlage getestet)

Nachgezogen aus 1.x v1.44.7:

- Spitzen kappen und Einspeisen (Netzziel): Ein Zielwert, den der Wechselrichter nicht angenommen hat, gilt nicht mehr
  als gesetzt (wie 1.x B-082). Gesetzt ist er nur, wenn der Wert passt oder sich beim Schreiben bewegt hat und kein
  harmloser Wert von 0 bis 200 W ist. Sonst versucht Netzziel es beim nächsten freien Takt noch einmal. Vorher konnte
  ein verlorener Schreibbefehl drei Minuten später als „von Hand geändert“ gelten und Netzziel anhalten. Wie der
  Blueprint aus v1.44.7 (105 Abläufe × DE/EN verglichen, davon 12 neu).
- Karten aus dem Karten-Paket v1.44.7 (Akku-Steuerung 0.37.5).

## 2.0.0b4 (Vorabversion, nicht an einer Anlage getestet)

Baustein 5: Damit laufen alle Automatiken von 1.x in der Integration.

- Kalibrierhilfe in der Integration (ersetzt den Blueprint „Kalibrierhilfe“): neuer Dialog „Kalibrierhilfe“ mit eigener
  Stufe (Vorgabe Aus). Wie der Blueprint aus v1.44.5 (105 Abläufe × DE/EN verglichen). Hinweise, wenn noch eine alte
  Kalibrierhilfe läuft oder das Entladen begrenzt bleibt, weil niemand es löst.
- Ausgleichs-Halten in der Integration (ersetzt den Blueprint „Ausgleichs-Halten“): neuer Dialog mit eigener Stufe
  (Vorgabe Aus). Wie der Blueprint aus v1.44.5 (129 Abläufe × DE/EN verglichen). Hinweise wie bei der Kalibrierhilfe.
- Knöpfe in der Push-Nachricht (ersetzt den Blueprint „Knöpfe in Meldungen“): neuer Dialog „Knöpfe in Meldungen“ mit
  eigener Stufe (Vorgabe Aus), Personen, die drücken dürfen, und Link zur Seite der Akku-Steuerung. „Heute nicht“ setzt
  das Vollladen aus, „Jetzt beenden“ beendet Laden & Halten – wie der Blueprint aus v1.44.5 (42 Abläufe × DE/EN
  verglichen). Vollladen und Laden & Halten schicken die Knöpfe wieder mit (nur an die Companion-App) und öffnen beim
  Tippen die Seite. Anders als in 1.x: Steht „Knöpfe in Meldungen“ auf „Aus“ und läuft keine alte Automation dafür,
  fehlen „Heute nicht“ und „Jetzt beenden“ in der Meldung (sie täten nichts); der Knopf zur Seite bleibt.
- Wochenbericht in der Integration (ersetzt den Blueprint „Akku – Wochenbericht“): neuer Dialog „Wochenbericht“ mit
  eigener Stufe (Vorgabe Aus), Merker, Sensoren, Stufen der Automatiken, Wochentag und Uhrzeit. Zählt Eingriffe,
  Kalibrierungen, Laden aus dem Netz und Kosten wie der Blueprint aus v1.44.5 (98 Abläufe × DE/EN verglichen) und meldet
  einmal pro Woche, mit Knopf „Prüfstand öffnen“. Anders als in 1.x: Ein Eintrag einer Automatik von 2.0, die nur
  beobachtet, zählt als „hätte eingegriffen“ – nicht als Eingriff.

Dazu nachgezogen aus 1.x v1.44.6:

- Akku-Steuerung prüft die Netz-Ladeleistung (wie 1.x B-083): Nach dem Schreiben schaut sie nach, ob die Netz-Lade-
  bzw. -Entladeleistung am Wechselrichter ankommt (bis zu 3 Versuche). Klappt es nicht, kommt „Akku-Steuerung –
  Achtung“. Die Prüfung alle 5 Minuten schreibt eine falsche Leistung nach und meldet „korrigiert“. Wie der Blueprint
  aus v1.44.6 (55 Abläufe × DE/EN verglichen, davon 18 neu).
- Laden & Halten meldet am Ende nur einmal (wie 1.x B-079): Schaltet nach „Halten bis“ eine Automation aus (keine
  Person), zählt das nicht als Ausschalten. Wie der Blueprint aus v1.44.6 (115 Abläufe × DE/EN verglichen). Damit ist
  die frühere Abweichung „eine Fehlermeldung statt zwei“ weg – 1.x meldet jetzt auch nur einmal.
- Karten aus dem Karten-Paket v1.44.6 (Akku-Steuerung 0.37.4).

## 2.0.0b3 (Vorabversion, nicht an einer Anlage getestet)

Kalibrierhilfe, Ausgleichs-Halten, Knöpfe in der Push-Nachricht und Wochenbericht sind noch nicht dabei (Baustein 5);
sie laufen weiter über die Blueprints von 1.x.

- Ladesperre beim Halten in der Integration (Baustein 2, ersetzt den Blueprint „Ladesperre“): eigener Abschnitt im
  Dialog „Laden & Halten“ mit eigener Stufe (Vorgabe Aus). Wie der Blueprint aus 1.x v1.44.5 (33 Abläufe × DE/EN
  verglichen). Läuft die alte Automation noch, bleibt sie beim Beobachten, und „Reparaturen“ zeigt einen Hinweis.
- Lade-Bremse in der Integration (ersetzt den Blueprint „Lade-Bremse“): neuer Dialog „Bremsen“ mit eigener Stufe
  (Vorgabe Aus). Die Karte schaltet die Bremse weiter mit dem Stufen-Helfer von 1.x; die Stufe der Integration sagt nur,
  wer ausführt. Wie der Blueprint aus v1.44.5 (31 Abläufe × DE/EN verglichen). Erkennt auch eine handgeschriebene alte
  Lade-Bremse. Neuer Hinweis, wenn die Bremse den Wechselrichter begrenzt, aber niemand sie löst.
- Entlade-Bremse in der Integration (ersetzt den Blueprint „Entlade-Bremse“): zweiter Abschnitt im Dialog „Bremsen“ mit
  eigener Stufe (Vorgabe Aus). Notstromreserve und Notstrom-Sensoren leer = die von „Laden & Halten“; die letzte
  Leer-Kalibrierung liefert der eigene Sensor „SOC-Sprung unten“. Wie der Blueprint aus v1.44.5 (40 Abläufe × DE/EN
  verglichen). Hinweise, wenn noch eine alte Entlade-Bremse läuft oder die Reserve oben bleibt, weil niemand sie löst.
- Vollladen-Wächter in der Integration (ersetzt den Blueprint „Vollladen“): neuer Dialog „Vollladen“ mit eigener Stufe
  (Vorgabe Aus), Prüfzeit, Leistung, Höchstdauer, Endleistung, Abbruchspannung, Vorankündigung. Die Karte schaltet ihn
  weiter mit dem Stufen-Helfer von 1.x (Aus / Nur erinnern / Aktiv). Wie der Blueprint aus v1.44.5 (44 Abläufe × DE/EN
  verglichen). Meldungen haben noch keine Knöpfe und keinen Link („Heute nicht“ fehlt) – das kommt mit den Knöpfen in
  der Push-Nachricht. Hinweise, wenn noch ein alter Wächter läuft oder niemand das Vollladen beendet.
- Sanftes Netzladen in der Integration (Baustein 3, ersetzt den Blueprint „Sanftes Netzladen“): neuer Dialog „Sanftes
  Netzladen“ mit eigener Stufe (Vorgabe Aus), zwei Stufen aus Spannung und Leistung, Hinweis vor der Höchstdauer. Die
  Karte schaltet es weiter mit dem Stufen-Helfer von 1.x (Aus / Nur beobachten / Aktiv). Wie der Blueprint aus v1.44.5
  (60 Abläufe × DE/EN verglichen). Läuft die alte Automation noch, bleibt 2.0 beim Beobachten, und „Reparaturen“ zeigt
  einen Hinweis.
- Zeitplan in der Integration (ersetzt den Blueprint „Zeitplan“): neuer Dialog „Zeitplan“ mit eigener Stufe (Vorgabe
  Aus); Akku-Modus, Ziel, „Halten bis“, Notstromreserve und Vollladen kommen aus den anderen Dialogen. Die Karte schaltet
  ihn weiter mit dem Stufen-Helfer von 1.x und schreibt die Zeiten. Wie der Blueprint aus v1.44.5 (65 Abläufe × DE/EN
  verglichen). Läuft die alte Automation noch, bleibt 2.0 beim Beobachten, und „Reparaturen“ zeigt einen Hinweis.
- Netzziel in der Integration (ersetzt den Blueprint „Spitzen kappen und Einspeisen“): neuer Dialog „Netzziel“ mit
  eigener Stufe (Vorgabe Aus), Eigenverbrauchs-Optimierung, Ziel-Einspeisung und optionaler Sonnen-Vorhersage. Die Karte
  schaltet es weiter mit den Stufen-Helfern „Lastspitzen“ und „Einspeisen“ von 1.x. Wie der Blueprint aus v1.44.5
  (93 Abläufe × DE/EN verglichen). Wie in 1.x behält der Wechselrichter einen gesetzten Wert, wenn die Stufe auf „Aus“
  oder „Nur beobachten“ geht – vorher beide Stufen-Helfer auf „Aus“ stellen und eine Minute warten (steht im Dialog).
  Der Probelauf nimmt an, dass der Wechselrichter nach „manual“ 20 W zeigt.
  Neuer Hinweis, wenn der Wechselrichter auf einem gesetzten Wert bleibt, weil weder 2.0 („Aktiv“) noch eine alte
  Automation ihn zurückstellt.
- Lastspitzen in der Integration (Baustein 4, ersetzt den Blueprint „Lastspitzen“): neuer Dialog „Lastspitzen“ mit
  eigener Stufe (Vorgabe Aus). Merkt sich die höchste Viertelstunde des Monats und begrenzt das Laden aus dem Netz,
  damit keine neue Spitze entsteht. Die Karte schaltet es weiter mit dem Stufen-Helfer von 1.x. Wie der Blueprint aus
  v1.44.5 (56 Abläufe × DE/EN verglichen). Hinweise, wenn die alte Automation noch läuft, die Netz-Ladeleistung
  begrenzt bleibt oder niemand mehr zählt.
- Reserve nachführen in der Integration (ersetzt den Blueprint „Reserve nachführen“): neuer Dialog mit eigener Stufe
  (Vorgabe Aus). Notstromreserve leer = die von „Laden & Halten“, Ladestand leer = der aus der Akku-Steuerung. Wie der
  Blueprint aus v1.44.5 (78 Abläufe × DE/EN verglichen). Hinweise, wenn die alte Automation noch läuft oder die Reserve
  verstellt bleibt, weil niemand nachführt.
- Winter-Schonung in der Integration (ersetzt den Blueprint „Winter-Schonung“): neuer Dialog mit eigener Stufe (Vorgabe
  Aus). Liegt der Akku fast leer und die tiefste Zelle lange tief, startet sie Laden & Halten und stellt danach das Ziel
  zurück; sie schreibt nie selbst in den Wechselrichter. Tiefste Zelle leer = die der Entlade-Bremse. Wie der Blueprint
  aus v1.44.5 (85 Abläufe × DE/EN verglichen). Hinweise, wenn die alte Automation noch läuft oder das Ziel erhöht bleibt,
  weil niemand zurückstellt.

## 2.0.0b2 (nicht einzeln veröffentlicht, kommt mit 2.0.0b3)

- Akku-Steuerung in der Integration (Baustein 1, ersetzt den Blueprint „Akku-Steuerung“): Einstellungen →
  „Akku-Steuerung“ mit Stufe Aus / Nur beobachten / Aktiv (Vorgabe Aus: tut nichts), den Entitäten von fronius_modbus
  (Pflicht), den Helfern von 1.x als Vorgabe, Ziel der Meldung, Sperre für Benutzer und Skript nach „Automatik“.
  Verhält sich wie der Blueprint aus 1.x v1.44.2 (37 Abläufe × DE/EN Sekunde für Sekunde verglichen).
- Laden & Halten in der Integration (ersetzt den Blueprint „Laden & Halten“): eigene Stufe (Vorgabe Aus), Halten über
  die Notstromreserve oder die Entladesperre, Stromausfall-Sensoren, Feinwerte. Wie der Blueprint aus v1.44.2
  (110 Abläufe × DE/EN verglichen). Einzige Abweichung: Scheitert am Ende über die Uhrzeit das Zurückschreiben, kommt
  eine Fehlermeldung statt zwei.
- „Nur beobachten“ schreibt nichts. Im Logbuch steht, was 2.0 getan hätte („Nur beobachten – würde …“).
- Schutz vor doppelter Steuerung: Läuft die alte Automation derselben Art noch (oder lässt sich das nicht prüfen),
  bleibt „Aktiv“ beim Beobachten. „Reparaturen“ zeigt dann einen Hinweis, ebenso wenn Laden & Halten aktiv ist, aber
  niemand das „Laden aus Netz“ ausführt.
- Im Übergang arbeitet 2.0 auf den Helfern von 1.x (Akku-Modus, Ladeleistung, Ziel-Ladestand …), weil die anderen
  Blueprints von 1.x darüber laden lassen.
- Karten aus dem Karten-Paket v1.44.5 (Akku-Zellen 0.33.4: Modul-Fenster springt nicht mehr). Die Blueprints
  „Akku-Steuerung“ und „Laden & Halten“ sind bis v1.44.5 unverändert.

## 2.0.0b1 (Vorabversion, nicht an einer Anlage getestet)

- Neues Repository, Domain `fronius_battery_manager`.
- Übernommen aus der Begleit-Integration `byd_hvs_logger` 1.1.0 (Commit c160d72): Abfrage, Tagesarchiv, BMS-Log,
  Tageslogs, Kennzahlen, Reparatur-Hinweise, Diagnose. Datenordner bleibt `/config/byd_hvs_logger/`.
- Startet nicht, solange die Begleit-Integration aus 1.x eingerichtet ist (Einrichten bricht ab, Eintrag zeigt einen
  Fehler).
- Bringt die Karten mit (Nr. 14): `frontend/` mit den Karten aus dem Karten-Paket v1.44.2 (`werkzeuge/karten_holen.py`; ab v1.44.1 erkennen sie 2.0),
  geladen über einen statischen Pfad und `add_extra_js_url`, ohne Dashboard-Ressource. Sind dieselben Karten zusätzlich
  als Ressource eingetragen, gilt die Fassung aus der Integration (geprüft auf HA 2026.12.0).
- Zellwarnung und Frühwarnung in der Integration (Baustein 0, ersetzt die beiden Blueprints): Einstellungen →
  „Zell- und Frühwarnung“ mit Stufen Aus / Beobachten / Aktiv (Vorgabe Beobachten: sendet nichts), Ziel (Handy über
  notify.mobile_app_… oder Meldung in HA), Link und allen Schwellen der Blueprints. Neu: Sensoren „Zellwarnung zuletzt“ und
  „Frühwarnung zuletzt“, Knopf „Test-Push“. Fehlt das Handy, kommt die Meldung in HA und ein Hinweis unter „Reparaturen“.
- Behoben (nur 2.0): „BMS-Log jetzt lesen“ und „Tagesarchiv jetzt schreiben“ brachen beim Drücken ab (DOMAIN fehlte).
- Umzug von 1.x (Z-005): Ist die Begleit-Integration aus 1.x deaktiviert (nicht gelöscht), fragt das Hinzufügen
  „Von 1.x übernehmen“. Übernommen werden die Einstellungen, der Zustand (wann das BMS-Log zuletzt gelesen wurde) und
  alle Entitäten mit denselben IDs, also mit Verlauf, Statistik, Dashboards und Automationen. Wird 1.x wieder
  eingeschaltet, hält 2.0 an, damit nie beide den Akku abfragen.
- Alte Warn-Automationen (Z-038): Beim Umzug werden Schwellen, Ziel und Link aus den Blueprint-Automationen
  „Zellwarnung“/„Frühwarnung“ von 1.x übernommen (nur wenn es je genau eine gibt; die Stufe bleibt „Beobachten“).
  Steht eine Warnung auf „Aktiv“ und läuft noch eine alte derselben Art, zeigt „Reparaturen“ die Liste (sonst kommt jede
  Meldung doppelt). Geändert oder gelöscht wird nichts.
