# Karten

Teil der [Anleitung](anleitung.md) · English: [cards.md](cards.md)

Alle Karten kommen mit der Integration. Sie sprechen [zwölf Sprachen](anleitung.md#sprachen) und nehmen die von Home
Assistant.

**Inhalt**

- [Energiefluss](#energiefluss)
- [Die Akku-Karte lesen](#die-akku-karte-lesen)
- [Ein Modul genauer ansehen](#ein-modul-genauer-ansehen)
- [Tag abspielen](#tag-abspielen)
- [Skala und Min/Max je Zelle](#skala-und-minmax-je-zelle)
- [Akku-Info](#akku-info)
- [Verlauf & Bericht](#verlauf--bericht)
- [Kapazität messen](#kapazität-messen)
- [BMS-Log](#bms-log)
- [Akku-Bilanz](#akku-bilanz)
- [PV-Karten](#pv-karten)
- [Verbraucher, Grundlast und Einstrahlung](#verbraucher-grundlast-und-einstrahlung)
- [Neo 3, Neu und Klassisch](#neo-3-neu-und-klassisch)
- [Am Handy](#am-handy)
- [Modul nachrüsten oder tauschen](#modul-nachrüsten-oder-tauschen)
- [Knopf „Paket“](#knopf-paket)
- [Welche Karten es gibt](#welche-karten-es-gibt)
- [Karten einstellen](#karten-einstellen)
- [Energiefluss einstellen](#energiefluss-einstellen)
- [Verbraucher, Grundlast und Einstrahlung einstellen](#verbraucher-grundlast-und-einstrahlung-einstellen)
- [Neo 3 einstellen](#neo-3-einstellen)

## Energiefluss

Der erste Reiter im Dashboard: die ganze Anlage in einem Bild. Er zeigt Sonne, Haus, Netz, Akku und deine Geräte.

![Energiefluss](bilder/de/56-energiefluss.png)

- **Sonne:** der Ring hat einen Abschnitt je String. Rechts steht jeder String einzeln.
- **Haus:** die Farben im Ring zeigen, woher der Strom kommt: gelb Sonne, grün Akku, violett Netz.
- **Akku:** gefüllt bis zum Ladestand. Der gestrichelte Strich ist die Notstromreserve.
- **Heute:** wohin der Sonnenstrom ging und woher der Hausstrom kam. „Autark“ rechnet wie die PV-Auswertung: Strom, der
  aus dem Netz in den Akku ging, zählt nicht als eigener Strom.

**Antippen und wischen**

- **Über den Himmel wischen** spult den heutigen Tag zurück. ▶ spielt ihn ab, „Jetzt“ bringt dich zurück.
  Mit [Neo3](#ansicht-neo2-oder-neo3) geht es 24 Stunden zurück.
- **Akku antippen** öffnet die [Akku-Steuerung](steuerung.md), wenn sie eingerichtet ist. Sonst kommt der Verlauf des
  Ladestands.
- **Gerät in der Leiste antippen** heftet es unter das Haus. Lange drücken zeigt seinen Verlauf.

<img src="bilder/de/57-energiefluss-handy.png" width="300" alt="Energiefluss am Handy">

**Woher die Sensoren kommen:** Die Karte sucht sie selbst, zuerst im Energie-Dashboard, dann in der Fronius-Integration
von Home Assistant. Fehlt etwas, steht es unter dem Bild. Dann wählst du den Sensor im
[Formular](#energiefluss-einstellen).

Im Energie-Dashboard lohnt sich:

- **Leistungen** eintragen (Sonne, Netz, Akku und Geräte; neuere Versionen von Home Assistant). Mehrere Strings siehst
  du nur einzeln, wenn dein Wechselrichter sie einzeln meldet.
- **Geräte** eintragen. Sie hängen unter dem Haus, sobald sie laufen.

**Nachts** zeigt das Haus, wie viel aus dem Akku kommt, und beim Akku steht, wie lange er noch reicht.

![Energiefluss in der Nacht](bilder/de/59-energiefluss-nacht.png)

Die Karte schaltet nichts von selbst.

### Ansicht Neo2 oder Neo3

Du hast die Wahl, im [Formular](#energiefluss-einstellen) ganz oben. **Neo2** ist die Vorgabe und sieht aus wie auf den
Bildern oben. **Neo3** zeigt zusätzlich:

![Energiefluss Neo3 am Tag](bilder/de/63-energiefluss-neo3.png)

- **Herkunft des Akkustroms:** Violett im Akku ist Strom, der aus dem Netz kam, Grün kam von der Sonne. Beim Haus steht
  dann „% Sonnenstrom“ statt „% eigener Strom“, und Netzstrom aus dem Akku zählt nicht mehr mit.
- **24 Stunden zurück:** Wischen spult auch durch die Nacht bis gestern. Mit Nachthimmel ziehen Tag und Nacht dabei als
  zwei Bilder vorbei.
- **Nachthimmel:** Der Mond wandert mit seiner echten Phase über den Bogen. Darunter siehst du den Ladestand seit
  Sonnenuntergang und gestrichelt, wie lange der Akku noch reicht. Violette Punkte heißen: Ab hier kommt der Strom aus
  dem Netz.
- **Geräte an den Verbrauchsspitzen:** kleine Symbole zeigen, wer eine Spitze gemacht hat.
- **Ruhigere Beschriftung:** Schrift mit Hintergrund und ganze Gerätenamen.

![Energiefluss Neo3 in der Nacht](bilder/de/64-energiefluss-neo3-nacht.png)

Zurückgespult auf gestern Abend:

![Energiefluss Neo3 zurückgespult](bilder/de/66-energiefluss-neo3-zurueck.png)

<img src="bilder/de/65-energiefluss-neo3-handy.png" width="300" alt="Energiefluss Neo3 am Handy">

Herkunft, Nachthimmel, Geräte und Beschriftung lassen sich einzeln ausschalten.

**Was Neo3 braucht:** die Zähler von Sonne, Netz und Akku im Energie-Dashboard und für die Herkunft einige Tage Verlauf.
Nur dann rechnet die Karte sie aus, aus der Statistik von Home Assistant. Fehlt etwas, bleibt dieser Teil weg. Die
Herkunft und die Uhrzeit beim Akku sind gerechnet und nicht gemessen.

**Nicht verwechseln:** Im Dashboard gibt es rechts oben auch die Ansicht [Neo 3](#neo-3-neu-und-klassisch). Das ist etwas
anderes: Sie ändert Akku, Steuerung und Einstrahlung, nicht den Energiefluss.

## Die Akku-Karte lesen

![Übersicht](bilder/de/01-uebersicht.png)

- **Balken** = Spannung einer Zelle. Die gestrichelte Linie ist der Median, also die mittlere Zelle.
- **Farbe** = Abstand zum Median: grün normal, gelb ab 60 mV tiefer, rot ab 120 mV tiefer, blau ab 60 mV höher.
- **Zellnamen:** `M1.15` ist Modul 1, Zelle 15. Bei mehreren Türmen `T2.M1.15`.
- **Ausgleich:** Zellen, die das BMS gerade ausgleicht, haben einen türkisen Punkt. Unten in der Karte, neben der Skala,
  kannst du auf **Balken** umstellen. Dann haben diese Zellen statt des Punkts einen türkisen Streifen.
- **Ladestand:** mit einer Kommastelle, wenn es Zehntel gibt. Bei einem Turm liefert der Akku sie mit. Bei mehreren
  Türmen steht der Gesamtwert in ganzen Prozent. Die Akku-Steuerung zeigt dieselbe Zahl. Der
  Energiefluss nimmt den Wert aus den Energie-Einstellungen, sonst den vom Fronius-Wechselrichter, sonst den vom Akku. Er
  kann um ein Zehntel abweichen.
- **Modulkopf:** Durchschnitt, Abstand zum Median, Modulspannung und der Ladestand laut BMS. Ein „≈ %“ dahinter ist eine
  Schätzung für dieses Modul. Die geht nur in Ruhe und nur unter 10 % oder über 95 %.
- **Uhrzeiten** stehen mit 12 oder 24 Stunden da, wie in deinem Profil unter „Uhrzeitformat“ eingestellt. Eingetippt wird
  immer mit 24 Stunden. Das gilt auch für die Akku-Steuerung.
- **Trend:** die schwächste Zelle je Tag. Gelbe und rote Punkte sind Tage über den Warnschwellen. Ein Tipp auf einen
  Punkt öffnet diesen Tag.

**Tipp:** Schwache Zellen zeigen sich bei **leerem Akku**, unter etwa 10 %. Bei vollem Akku sehen alle fast gleich aus.

**Mehrere Türme:** Der Turm-Kopf zeigt Ladestand, Spannung am Link, Durchschnitt und Spreizung. Steht dort gelb
„getrennt“, hat sich der Turm vom Wechselrichter abgekoppelt, etwa weil er voll ist.

![HVM mit drei Türmen](bilder/de/09-hvm-3-tuerme.png)

## Ein Modul genauer ansehen

Ein Modul antippen öffnet die Detailansicht:

![Detailansicht](bilder/de/02-detailansicht.png)

- Große Zellbalken mit Spannungsachse, darunter der **Verlauf**: grau das Band aller Zellen, rot die schwächste Zelle.
- **Tag-Leiste:** „Letzte 24 h“, Heute, Gestern, die Tage davor, 📅 für ältere.
- **Schieber** oder ein Tipp in den Verlauf wählt den Zeitpunkt. „Jetzt“ springt zurück.
- Eine **Zelle antippen** hebt sie hervor und zeigt Tiefst- und Höchstwert.
- ‹ › oder die Pfeiltasten wechseln das Modul.

## Tag abspielen

![Tag abspielen](bilder/de/03-tag-abspielen.png)

1. Oben einen Tag wählen oder **▶ Tag abspielen** antippen.
2. ▶ spielt den Tag ab, ‹ › gehen in Schritten, der Schieber springt.
3. Die Grafik darunter zeigt den ganzen Tag: **Leistung** rot (− = Laden), **Ladestand** grün, **Ausgleich** türkis. Rot
   hinterlegt ist eine **Zwangsnachladung**: Der Wechselrichter hat den fast leeren Akku aus dem Netz nachgeladen.
4. **Live** beendet die Wiedergabe.

Die letzten Tage kommen aus dem Verlauf von Home Assistant, ältere aus dem Archiv. Im Kalender sind Tage mit Daten
farbig, nach der größten Spreizung des Tages.

## Skala und Min/Max je Zelle

Der Knopf **⇕ Skala** unten stellt die Balken ein:

![Skala und Min/Max](bilder/de/04-min-max-skala.png)

- **Skala:** „Auto“ zeigt kleinste Unterschiede. Die festen Bereiche zeigen, wo der Akku absolut steht.
- **Min/Max je Zelle** (Heute, 24 h, Seit Zurücksetzen): Der Balken ist rot bis zum Tiefstwert, gelb bis zum jetzigen
  Wert, grün bis zum Höchstwert.
- **Tiefstwert / jetzt / Höchstwert** unten sind Knöpfe. Ein Tipp blendet den Wert aus. Mit nur einem Wert werden auch
  wenige mV Unterschied sichtbar.

Jedes Gerät merkt sich seine Einstellung selbst.

## Akku-Info

Knopf **Akku-Info** oben rechts: alle Werte des BMS in einer Tabelle, bei mehreren Türmen je Turm eine Spalte. Darunter
die Module. **Als Text kopieren** ist praktisch fürs Forum, enthält aber die Seriennummer. Also vorher ansehen.

![Akku-Info](bilder/de/11-akku-info.png)

Von hier geht es auch zu **Verlauf & Bericht** und **Modul nachrüsten**.

### Neuere Firmware von BYD anzeigen

In der Zeile „Firmware BMU / BMS“ kann auch stehen, ob BYD eine neuere anbietet, z. B. „neuer bei BYD: BMU 3.27“. Die
Auskunft kommt aus byd_hvs (ab 0.5.0) und ist dort ab Werk **aus**. So schaltest du sie ein:

1. **Einstellungen → Geräte & Dienste → BYD HVS Battery** öffnen und das Gerät wählen.
2. Bei den Entitäten auch die deaktivierten anzeigen. „BMU Firmware“ und „BMS Firmware“ gibt es zweimal: Gemeint sind
   die zwei, deren Entitäts-ID mit `update.` beginnt. Beide **aktivieren**.

Danach fragt byd_hvs einmal am Tag bei BYD im Internet nach. 2.0 selbst fragt nichts ab und schaltet das nie von sich aus
ein. Hast du eine Fassung in Home Assistant übersprungen, steht sie auch hier nicht.

**Einspielen** lässt sich die Firmware nur mit der BYD-App „Be Connect“, nicht aus Home Assistant. Neuer heißt nicht immer
besser: BYD veröffentlicht nicht, was sich ändert. Frag vorher am besten deinen Installateur oder im Forum nach.

## Verlauf & Bericht

In der Akku-Info unten. Bis auf „Zyklen“ kommt alles aus dem Archiv und füllt sich ab der ersten Nacht.

![Verlauf & Bericht](bilder/de/13-verlauf-bericht.png)

| Ansicht | zeigt |
|---|---|
| **Module** | wie weit jedes Modul beim tiefsten Ladestand des Tages unter den anderen liegt. Ein gesundes Modul liegt nahe 0. |
| **Zellen** | dasselbe für jede Zelle eines Moduls. So siehst du, welche Zelle nachlässt und seit wann. |
| **Ausgleich** | wie viele Minuten am Tag die Zellen ausgeglichen werden. Das BMS entlädt die höheren Zellen. Ein Modul, das kaum ausgeglichen wird, steht also tiefer als die anderen. |
| **Kapazität** | wie viel Energie wirklich zwischen leer und voll liegt. Blau = geladen, orange = entnommen. |
| **Zyklen** | jeder Zyklus von Tiefpunkt zu Tiefpunkt, mit rein, raus und Wirkungsgrad. |

**Mehrere Akkus in den Energie-Einstellungen?** Dann zählen „rein / raus“, „Wirkungsgrad“ und „Zyklen“ alle zusammen, und
die Karte schreibt „2 Akkus zusammen“ dazu. Sollen sie nur für den BYD gelten: **Bearbeiten → Weitere Einstellungen →
Energiezähler dieses Akkus** und seine zwei Zähler wählen, geladen und entladen. Im Dashboard „BYD Akku“ geht das nur im
Code-Editor, unter `akku:` mit `battery: { charge: sensor.…, discharge: sensor.… }`.

![Kapazität](bilder/de/15-verlauf-kapazitaet.png)

**Markierungen** in den Diagrammen: **FW** = neue Firmware, **SN** = andere Seriennummer, **!** = Fehler laut BMS, rote
Punkte unten = Zwangsnachladung. Über ein Diagramm fahren oder am Handy wischen zeigt alle Werte eines Tages.

**Zustandsbericht:** **Bericht herunterladen** erzeugt eine Datei mit allen Werten, Diagrammen und der Rangliste der
schwächsten Zellen. Im Browser öffnen und als PDF drucken, z. B. für den Installateur oder eine Reklamation. Der Bericht
enthält die Seriennummer.

**„fast leer“ und „≈“ bei der Kapazität:** Beendet zum Beispiel die Entlade-Bremse das Entladen, wird der Akku nur fast leer.
Kam die tiefste Zelle bei unter 30 % auf höchstens 3,05 V, zählt das als ungefähre Messung, im Diagramm mit hohlem Punkt. Der Wert
ist meist etwas zu klein. Der Sensor „Nutzbare Kapazität“ und die Frühwarnung rechnen weiter nur mit genauen Messungen.

**Keine neue Zeile?** Liegt die letzte genaue Messung mehr als 7 Tage zurück, steht unter der Tabelle, wann der Akku zuletzt
ganz leer und zuletzt voll war und woran es liegt.

## Kapazität messen

Für eine Messung muss der Akku einmal von voll bis leer und wieder voll. Im Alltag passiert das selten. So geht es
gezielt. Jede Richtung dauert etwa 5 Stunden.

**Vorher bedenken**

- Die schwächste Zelle geht dabei bis etwa 2,85 V. **Nicht bei einem Akku mit auffälligem Modul** oder offener
  Reklamation. Dann erst mit dem Installateur reden.
- Am Ende ist der Akku leer, für Notstrom bleibt nichts.
- Was das Haus beim Entladen nicht braucht, geht ins Netz.
- Erprobt ist das einmal, an einer Fronius-Anlage mit zwei HVS-Türmen.

**Schritte** (Fronius GEN24)

1. **Voll laden**, bis das BMS 100 % zeigt.
2. **Automatiken pausieren.** Aufschreiben, was auf „Aktiv“ steht, und auf „Beobachten“ stellen: Entlade-Bremse,
   Kalibrierhilfe, Reserve nachführen, Winter-Schonung, Zeitplan, Vollladen, Ausgleichs-Halten, Lastspitzen, Einspeisen.
   „Netzladen nach Strompreis“ stellst du im Menü der Integration. Laden & Halten darf nicht laufen.
3. **Im Wechselrichter** unter Energiemanagement → Batteriemanagement eine Regel **„Min. Entladeleistung“** anlegen, ab
   jetzt für etwa 6 Stunden. Leistung: Nennkapazität × 0,2, also bei 12,8 kWh etwa 2,6 kW.
4. **Leer abwarten.** Leer heißt: Das BMS springt auf 1 %. Stoppt der Wechselrichter vorher an seiner Notstromreserve,
   zählt die Messung nicht. Dann die Reserve für den Test senken.
5. **Die Regel sofort löschen.** Sie läuft ohne Home Assistant und entlädt sonst jeden Tag wieder.
6. **Gleich wieder voll laden:** „Laden aus Netz“ mit derselben Leistung, Ziel 100 %, Höchstdauer 8 Stunden.
7. **Zurückstellen:** die Stufen aus Schritt 2 und die Notstromreserve.
8. Am nächsten Tag steht das Ergebnis unter **Verlauf & Bericht → Kapazität**.

## BMS-Log

Knopf **BMS-Log** oben rechts: das Ereignislog des Akkus. Oben stehen die letzte Kalibrierung, der letzte Fehler und der
nächste Lesevorgang. Darunter die Ereignisse nach Tagen, mit Filter. **Monate** zeigt dasselbe als Tabelle je Monat.

![BMS-Log](bilder/de/06-bms-log.png)

Die **Feinkalibrierung** („angezeigt 6 % · Ziel 9 %“) heißt: Das BMS hat gemerkt, dass sein Ladestand nicht stimmt, und
führt ihn langsam nach. In Home Assistant sieht man das sonst nirgends.

## Akku-Bilanz

Knopf **Bilanz** oben rechts. Sie rechnet mit dem Energie-Dashboard und hat drei Reiter:

![Akku-Bilanz](bilder/de/17-akku-bilanz.png)

- **Bilanz:** was der Akku in Euro bringt. Grün ist gesparter Netzbezug, orange die entgangene Einspeisung, rot die
  Ladung aus dem Netz. Der Punkt ist das Ergebnis. Stundenpreise und mehrere Netz-Zähler rechnet sie je Stunde, auch
  einen [Einspeisepreis, der sich ändert](#welcher-strompreis-gilt).
  **Preis-Sensoren** nimm am besten in €/kWh. ct/kWh und EUR/MWh rechnen die Karten um. Home Assistant selbst liest ct/kWh als
  €/kWh und zeigt die Bezugskosten im Energie-Dashboard 100-mal zu hoch.
- **Lebenslauf:** Zyklen, Wirkungsgrad, Kapazität und Zwangsnachladungen je Monat. Stehen mehrere Akkus in den
  Energie-Einstellungen, zählt die Karte sie zusammen und sagt das dazu. Die Vollzyklen kommen dann aus dem BYD selbst, je
  Monat steht „–“. Für den BYD allein trägst du seine zwei Zähler unter `battery` ein, für alle zusammen ihre Größe unter
  `capacity_kwh` ([Einstellungen](#karten-einstellen)).
- **Passt der Akku?** Wie oft er leer und voll war, und was ein größerer oder kleinerer Akku gebracht hätte. Das ist
  vereinfacht gerechnet. Die Unterschiede sagen mehr als die Zahlen selbst.

## PV-Karten

Sie brauchen nur das Energie-Dashboard mit deinen Zählern.

**Statistik:** Produktion, Eigenverbrauch, Einspeisung, Netzbezug und Akku, je Tag, Monat, Jahr oder gesamt, in kWh oder
Geld.

![Statistik](bilder/de/23-neue-ansicht-statistik.png)

**Heatmap:** eine Zeile je Uhrzeit, eine Spalte je Tag, für jeden String. Schatten, Schnee und Ausfälle siehst du auf
einen Blick.

![Heatmap](bilder/de/26-neue-ansicht-heatmap.png)

**Sonnen-Vorschau:** der Ertrag der nächsten Tage und die beste Zeit für Waschmaschine und Trockner. Sie braucht eine
Solarprognose im Energie-Dashboard, z. B. von Forecast.Solar. So trägst du sie ein:

1. **Einstellungen → Dashboards** öffnen, in der Zeile „Energie“ auf **⋮ → Bearbeiten**. In älteren Fassungen von Home
   Assistant tippst du auf die Zeile selbst. Bist du schon im Energie-Dashboard: oben rechts der Stift, am Handy
   **⋮ → Dashboard bearbeiten**.
2. Unter **PV-Module** deine PV-Erzeugung antippen. Steht dort noch keine, zuerst **PV-Erzeugung hinzufügen** und den
   Zähler deiner PV-Anlage in kWh wählen. Ohne Zähler geht es nicht.
3. Unter **Prognose der PV-Erzeugung** auf **Prognose hinzufügen**. Das richtet Forecast.Solar ein: Standort, Neigung,
   Ausrichtung und Leistung der Module eintragen. Forecast.Solar ist ein Dienst im Internet und bekommt diese Angaben.
4. Das Häkchen bei der Prognose muss gesetzt sein. **Speichern**.

Hast du mehrere PV-Zähler mit eigener Prognose, hak bei jedem seine an. Ältere Fassungen von Home Assistant nennen die
PV-Erzeugung „Solarproduktion“.

![Sonnen-Vorschau](bilder/de/25-neue-ansicht-vorschau.png)

### Welcher Strompreis gilt?

Für Bezug und Einspeisung gilt überall dieselbe Reihenfolge: zuerst der Festpreis der Karte, dann der Preis-Sensor der Karte,
dann die Energie-Einstellungen. In der Statistik ging bis 2.0.0b26 ein Preis-Sensor dem Festpreis der Karte vor. Hast du
beides eingetragen, stehen dort jetzt andere Euro-Werte.

**Ein Einspeisepreis, der sich ändert** (z. B. Börsenpreis), gilt je Stunde, in Statistik, Heatmap und Akku-Bilanz. Bis 2.0.0b26
galt der Preis von jetzt für alle Tage. Er kommt aus der Vergütung, die Home Assistant je Einspeise-Zähler aufzeichnet. Fehlt
sie, gilt der Stundenmittelwert des Preis-Sensors, sonst der Preis von heute. Mit fester Vergütung ändert sich nichts.

## Verbraucher, Grundlast und Einstrahlung

Drei weitere Reiter hinter „Akku“. Jeder erscheint erst, wenn Home Assistant Daten dafür hat, und lässt sich
[ausschalten](#verbraucher-grundlast-und-einstrahlung-einstellen). Die Karten lesen nur und schalten nichts.

### Verbraucher

![Wohin geht der Strom?](bilder/de/67-verbraucher.png)

Die Rangliste deiner einzeln gemessenen Geräte, je Monat oder Jahr: Verbrauch, Kosten, Anteil am Haus und mittlere
Leistung. Darunter steht, wie viel kein Gerät erklärt. Ein Gerät antippen zeigt seine letzten zwölf Monate.

**Braucht:** Geräte unter **Einstellungen → Dashboards**, Zeile „Energie“ → **⋮ → Bearbeiten**, Abschnitt „Einzelne
elektrische Geräte“ (in älteren Fassungen auf die Zeile tippen, dort „Einzelne Geräte“). Kosten stehen da, wenn dort
auch ein Strompreis eingetragen ist.

### Grundlast

![Grundlast](bilder/de/68-grundlast.png)

Was das Haus braucht, wenn eigentlich nichts läuft: der Durchschnitt von 1 bis 5 Uhr, ein Balken je Nacht, über 30 oder
90 Nächte. Dazu der Trend, der Verbrauch aufs Jahr gerechnet und welche Geräte es sind. Nächte mit einer großen Last, zum
Beispiel wenn das Auto lädt, zählen nicht mit.

**Braucht:** den Netzzähler im Energie-Dashboard, mit Sonne und Akku auch deren Zähler. Hat dein Wechselrichter einen
Sensor für den Hausverbrauch, nimmt die Karte diesen.

### Einstrahlung

![PV-Ertrag gegen Einstrahlung](bilder/de/69-einstrahlung.png)

Bringt eine Dachfläche bei gleicher Sonne weniger als vor einem Jahr? Die Karte teilt den Ertrag durch die gemessene
Einstrahlung. So fallen Schmutz, Schatten oder ein Ausfall auf, auch wenn das Wetter anders war.

**Braucht:** einen Sensor der Einstrahlung in W/m², zum Beispiel von einer Wetterstation, und die Solarzähler im
Energie-Dashboard. Der Vergleich kommt, sobald die Statistik ein Jahr zurückreicht.

<img src="bilder/de/70-hauskarten-handy.png" width="720" alt="Verbraucher, Grundlast und Einstrahlung am Handy">

<a id="neu-und-klassisch"></a>

## Neo 3, Neu und Klassisch

Das Dashboard „BYD Akku“ hat drei Ansichten. Alle zeigen dieselben Daten:

| Ansicht | was du siehst |
|---|---|
| **Neu** | die Vorgabe, so wie auf den meisten Bildern hier |
| **Neo 3** | Akku, Steuerung und Einstrahlung neu aufgebaut: oben das Ergebnis, einen Tipp tiefer alle Werte |
| **Klassisch** | die nüchternen Karten, Bild unten |

**Umschalten**

- **Am Computer:** rechts oben auf **Neo 3**, **Neu** oder **Klassisch**.
- **Am Handy** und in schmalen Fenstern: ⇆ neben den Reitern, dann eine der drei Ansichten antippen.

Jedes Gerät merkt sich seine Wahl. Wählst du nichts, bleibt es bei „Neu“.

<img src="bilder/de/75-neo3-auswahl.png" width="300" alt="Auswahl der Ansicht am Handy">

Neo 3 ändert nur die drei Reiter **Akku**, **Steuerung** und **Einstrahlung**. Alle anderen sehen aus wie in „Neu“. Die
Karte „Reiter Neo“ in einem eigenen Dashboard hat die Auswahl auch, wenn einer dieser drei Reiter darin steckt.

**Nicht verwechseln:** Der Energiefluss hat eine eigene Ansicht, die [Neo3](#ansicht-neo2-oder-neo3) heißt. Sie ändert nur
das Bild des Energieflusses und hat mit dieser Auswahl nichts zu tun.

Die klassische Ansicht:

![Klassische Ansicht](bilder/de/27-ansicht-klassisch.png)

### Neo 3: Akku

![Akku in Neo 3](bilder/de/71-neo3-akku.png)

- **Turmbild:** dein Akku mit seiner echten Zahl an Modulen, gefüllt bis zum Ladestand. Modul 1 ist oben. Mit
  eingerichteter Steuerung zeigt eine gestrichelte Linie die Reserve.
- **Lämpchen am Kopf:** grün beim Laden, blau beim Entladen, rot bei einer Störung, sonst grau.
- **Woher der Strom kommt:** Gelb kam von der Sonne, Violett aus dem Netz. Der obere Streifen gilt für den Strom, der jetzt
  im Akku ist, der untere für alles, was in 14 Tagen geladen wurde.
- **Rechts**, am Handy darunter, steht das Ergebnis: Geht es dem Akku gut, und fällt ein Modul auf? Mit eingerichteter
  Steuerung kommt **Reicht** dazu: ob er lädt, das Haus versorgt, ruht oder an der Reserve steht. Ein Tipp darauf führt
  zur Steuerung.
- **Zellen heute:** unter den Balken stehen je Modul der Zustand, der Unterschied zwischen höchster und tiefster Zelle (Δ)
  und die Spannung des Moduls, also die Summe seiner Zellen. Gleicht das BMS gerade Zellen aus, siehst du das als Punkt
  oder als Balken, je nachdem, was du unter **Alle Werte** gewählt hast.
- **Modul antippen**, im Turmbild oder unten bei den Zellen: öffnet die [Detailansicht](#ein-modul-genauer-ansehen).
- **Kopf mit dem BMS antippen:** öffnet den [BMS-Log](#bms-log), wenn es ihn bei dir gibt.
- **Alle Werte** öffnet die gewohnte Akku-Karte, mit deinem Akku-Bild daneben. Spielst du einen Tag ab oder fährst du über
  den Verlauf, füllt und leert es sich mit. Bei früheren Werten zeigt es nur den Ladestand, ohne Herkunft und Reserve.

![Alle Werte mit Akku-Bild](bilder/de/78-neo3-alle-werte.png)

Die Herkunft ist gerechnet und nicht gemessen. Sie braucht die Zähler von Netz und Akku im Energie-Dashboard und ein paar
Tage, an denen geladen wurde. Im Energiefluss ist Sonnenstrom im Akku grün, hier ist er gelb.

**Knopf „Ansicht“:** Hier stellst du das Bild um. Es gilt nur auf diesem Gerät. „Zurück zum Standard“ nimmt alles zurück.

| Punkt | Auswahl (Vorgabe zuerst) |
|---|---|
| Bild vom Akku | Echtes Bild, Zeichnung, Symbol, Kein Bild |
| Farbe der Füllung | Herkunft, Einfarbig |
| Füllstand | Ganzer Turm, Je Modul |
| Modulnummern im Bild | Aus (nur bei einem auffälligen Modul), Ein |
| Zellen | Abstand zur Mitte, Wie bisher, Grau, Ausblenden |

Füllstand und Modulnummern gibt es nur mit „Echtes Bild“ und „Zeichnung“. Im Bild antippen kannst du Module und Kopf auch
nur dort. Bei „Je Modul“ fehlt die Linie der Reserve, bei „Kein Bild“ auch die Farbe der Füllung. Für LVS gibt es kein echtes
Bild, dort steht immer die Zeichnung.

| Helles Design | Drei Türme (HVM) |
|---|---|
| ![Akku in Neo 3, helles Design](bilder/de/76-neo3-akku-hell.png) | ![Drei Türme in Neo 3](bilder/de/77-neo3-hvm-3-tuerme.png) |

### Neo 3: Steuerung

![Steuerung in Neo 3](bilder/de/72-neo3-steuerung.png)

- **Jetzt:** was der Akku tut und wer ihn steuert.
- **Eingreifen:** „Aus dem Netz laden“ und „Laden & Halten“. Beenden musst du mit einem zweiten Tipp bestätigen.
- **Als Nächstes:** der Ladestand bisher und die Prognose für 24 Stunden. **Demnächst** sagt, was wann ansteht.
- **Automatiken:** sortiert nach Wirkung (greift ein, erinnert nur, beobachtet nur, aus) oder nach Thema. Es zählt, was wirklich
  geschieht: Steht eine Funktion in der Karte auf „Aktiv“, in 2.0 aber auf „Nur beobachten“, steht sie unter „Beobachtet
  nur“. Darunter steht der Grund. Antippen öffnet eine Funktion, dort kannst du sie ansehen und umstellen.
- **Erinnert nur** (ab 2.0.0b27): Dort steht das Vollladen mit der Stufe „Erinnern“, wenn es in 2.0 auf „Aktiv“ steht. Es
  schickt eine Meldung und lädt nicht. Ist es fällig, steht die Uhrzeit der Erinnerung dabei. Beobachtet 2.0 nur, kommt keine
  Meldung. Dann steht es unter „Beobachtet nur“.
- **Werkzeuge:** Prüfstand, Handbetrieb, Kapazität messen und mehr. **Alles auf einer Seite** zeigt die gewohnte Steuerung.

Es sind dieselben Funktionen und Fenster wie in „Neu“, nur anders angeordnet. Auch die Rückfragen sind dieselben, dazu kommt
der zweite Tipp beim Beenden. Bedienen können sie nur Admins. Ohne Adminrechte zeigt Neo 3 nur die eingestellte Stufe, nicht,
ob sie wirkt.
Was jede Funktion tut, steht unter [Akku-Steuerung](steuerung.md). Die Bilder dort zeigen „Neu“.

### Neo 3: Einstrahlung

![Einstrahlung in Neo 3](bilder/de/73-neo3-einstrahlung.png)

Im Beispiel bringt das Westdach seit August nur gut die Hälfte.

- **Oben ein Satz:** ob alle Dachflächen liefern wie erwartet.
- **Letzte zwei Wochen:** Ein voller Kreis ist ein heller Tag, ein gestrichelter war zu dunkel für ein Urteil. Antippen
  zeigt den Tag.
- **Je Fläche ein Urteil:** „wie erwartet“, „zu wenig“ oder „kein Urteil“. Darunter jeder Monat im Vergleich zum Vorjahr.
- **Alle Zahlen** öffnet die Tabellen der gewohnten Karte.

**So entsteht das Urteil:** Das Soll ist, was die Fläche vor einem Jahr bei gleicher Sonne brachte. Gab es in den letzten
zwei Wochen mindestens drei helle Tage, heißt „zu wenig“:

- An mindestens einem davon lag die Fläche unter 60 % vom Soll.
- Oder sie lag im Schnitt unter 90 %, und der letzte ganze oder der laufende Monat brachte über 10 % weniger als im Vorjahr.

Waren es weniger helle Tage, zählt nur der letzte ganze Monat. Das Urteil „zu wenig“ heißt dann: über 10 % weniger als
im Vorjahr.

Hell ist ein Tag ab 1 kWh/m² Einstrahlung. Diese Grenze und die 60 % kannst du
[ändern](#verbraucher-grundlast-und-einstrahlung-einstellen). Im ersten Jahr fehlt der Vergleich mit dem Vorjahr, dann steht
dort „kein Urteil“.

**Schatten-Zeitraum:** Liegt eine Fläche jeden Winter im Schatten, [trag den Zeitraum ein](#neo-3-einstellen). Schwache
Monate darin sind dann schraffiert statt orange und lösen keine Warnung aus. Ein heller Tag unter 60 % vom Soll zählt
trotzdem.

**Geplante Flächen:** Module, die erst kommen, kannst du schon eintragen. Sie stehen als „geplant“ dabei und zählen nirgends
mit. „Ausblenden“ nimmt sie auf diesem Gerät weg. „Neu“ und „Klassisch“ zeigen sie nicht.

### Neo 3: Am Handy und Grenzen

<img src="bilder/de/74-neo3-handy.png" width="720" alt="Akku, Steuerung und Einstrahlung in Neo 3 am Handy">

- **Sprachen:** dieselben [zwölf](anleitung.md#sprachen) wie die anderen Karten.
- **Geräte:** Geprüft ist Neo 3 in Chrome am Computer, auch in Handybreite. Eine frühere Fassung lief auf einem iPad. Auf echten Handys,
  in den Apps und auf Wanddisplays ist es noch nicht gezielt geprüft. Passt dort etwas nicht, schalte auf „Neu“ zurück.
- **„Neo 3 passt nicht zu der Kartenfassung …“:** Unter diesem Hinweis steht die gewohnte Karte. Lade die Seite einmal ganz
  neu (Strg+F5, Mac: Cmd+Shift+R). Bleibt der Hinweis, nimm „Neu“.

## Am Handy

<img src="bilder/de/10-handy.png" width="300" alt="Karte am Handy">

- **Erklärungen:** Kacheln mit einem **ⓘ** erklären sich beim Antippen.
- **⏱ Abfrage** (unten, nur Admins) stellt, wie oft der Akku abgefragt wird.
- Passen nicht alle Reiter auf den Bildschirm: wischen.

## Modul nachrüsten oder tauschen

In der Akku-Info unten: **Modul nachrüsten …** zeigt, ob der Akku auf dem richtigen Stand für ein neues Modul ist. BYD
verlangt **25 bis 35 %** und höchstens 5 % Abstand zwischen den Modulen eines Turms. Das gilt auch beim Tausch.

![Modul nachrüsten](bilder/de/12-modul-nachruesten.png)

1. Den Akku vorher einmal voll laden. Danach stimmt sein Ladestand am besten.
2. Das **Ziel** steht auf 30 %. Hast du die Tabelle von BYD für das neue Modul, nimm den Wert von dort.
3. **Anfahren und halten** (nur mit Fronius, nur Admins): „Halten bis“ wählen → **Starten**. Der Akku fährt aufs Ziel
   und bleibt dort, auch wenn die Sonne scheint. Dafür müssen Laden & Halten und die Ladesperre eingerichtet sein: [so
   geht es](steuerung.md#ladesperre-modul-nachrüsten).
4. Den Einbau macht der Installateur (Fachbetrieb), denn an den Modulen liegt lebensgefährliche Spannung an. Danach zeigt
   die Karte das neue Modul von selbst. Den Akku einmal voll laden.

### Nach dem Einbau

Passt das neue Modul zu den alten? Das siehst du, wenn der Akku nach dem ersten Vollladen das nächste Mal fast leer ist,
unter etwa 10 %. Sieh in die Modulkästen und unter [Verlauf & Bericht](#verlauf--bericht). Hatte es beim Einbau weniger
Ladung als die anderen, sieht das so aus:

- Fast leer stehen seine Zellen **deutlich tiefer** als die der alten Module, liegen untereinander aber eng beisammen. In
  der Mitte sieht man davon wenig.
- Der Ladestand **springt**: beim Laden oben auf 100 %, beim Entladen nach unten.
- Es kommt **weniger Energie** heraus. Leer ist der Akku, sobald das Modul mit der wenigsten Ladung leer ist.

**Was hilft:** Das BMS gleicht die Module von selbst an, aber mit wenig Strom. Ein großer Unterschied braucht **Wochen**.
Den Akku normal benutzen und regelmäßig voll laden. Steht er meist fast leer, gleicht das BMS kaum aus. Es geht voran,
wenn der Abstand bei fast leerem Akku über die Wochen kleiner wird.

**Messen:** Zwei [experimentelle Sensoren](anleitung.md#experimentelle-sensoren) helfen dabei. Nach einem
**zusätzlichen** Modul fängt „Rückstand je Modul“ neu an zu lernen, und „Ausgleich aufgeholt“ zählt nur Tage mit der
neuen Modulzahl. Trag den Tag trotzdem unter **Modul getauscht am** [ein](anleitung.md#archiv-bms-log-und-zähler), denn
„Schwächstes Modul“ merkt es nicht. Nach einem **Ausbau** lernt „Rückstand je Modul“ etwa einen Tag später von selbst neu.
Dafür braucht es `sensor.byd_modules` von byd_hvs im Recorder, das ist die Vorgabe. Einen **Tausch** bei gleicher Zahl merkt keiner der drei von selbst: Trag den Tag
auch dann ein.

**Wird es nach einigen Wochen nicht besser** oder meldet der Akku Fehler: den Installateur oder BYD fragen. Module wieder
ausbauen und einzeln angleichen ist Arbeit für den Fachbetrieb.

Wie schnell das BMS ausgleicht, ist nur an einer einzigen HVS beobachtet und keine Angabe von BYD.

## Knopf „Paket“

Knopf **Paket** ganz rechts, für die Fehlersuche:

![Fenster Paket](bilder/de/53-paket.png)

- **Karten:** welche Version der Browser gerade ausführt. Die Spalte „Server“ und „Karten geladen über“ bleiben leer:
  Die Integration lädt die Karten selbst.
- **Sensoren von byd_hvs:** ob alle gefunden sind.
- **Blueprints:** ob noch Automationen aus den Blueprints von 1.x an sind. „noch gebraucht“: Mindestens eine ist an, also die Blueprints
  behalten. „nicht in Gebrauch“: Keine ist mehr an. Ohne 1.x steht dort „keine in Home Assistant“. Was 2.0 schon selbst
  steuert, zeigt die Akku-Steuerung.
- **Für Fehlersuche kopieren:** alles als Text, ohne Seriennummer, Adressen und Namen.

Ein oranger Punkt am Knopf heißt: Etwas passt nicht.

## Welche Karten es gibt

Das Dashboard „BYD Akku“ zeigt alle wichtigen Karten. Einzeln bekommst du sie mit ✏ → **Karte hinzufügen**.

| Name in der Auswahl | `type` | zeigt |
|---|---|---|
| PV-Energiefluss | `custom:pv-energiefluss-card` | Sonne, Haus, Netz, Akku und Geräte in einem Bild |
| Akku-Zellen | `custom:akku-zellen-card` | alle Zellen, Akku-Info, Verlauf & Bericht, BMS-Log |
| Akku-Bilanz | `custom:akku-bilanz-card` | was der Akku bringt und wie er altert |
| Akku-Steuerung | `custom:akku-steuerung-card` | [Steuerung](steuerung.md) des Wechselrichters |
| PV-Statistik | `custom:pv-statistik-card` | Produktion, Verbrauch, Netz, Akku |
| MPPT-Heatmap | `custom:mppt-heatmap-card` | Ertrag je Stunde und String |
| Sonnen-Vorschau | `custom:sonnen-vorschau-card` | Ertrag der nächsten Tage |
| Verbraucher | `custom:haus-verbraucher-card` | wohin der Strom geht, je Gerät |
| Grundlast | `custom:haus-grundlast-card` | was das Haus nachts braucht |
| PV-Ertrag gegen Einstrahlung | `custom:pv-ertrag-card` | ob eine Dachfläche nachlässt |
| Reiter | `custom:reiter-card` | mehrere beliebige Karten mit Reitern |
| Daten-Import | `custom:daten-import-card` | [alte Daten übernehmen](anleitung.md#alte-daten-übernehmen) |

Die Karten mit **Neo** im Namen sind die neue Oberfläche. **Reiter Neo** (`custom:reiter-neo-card`) ist dieselbe Ansicht
wie das Dashboard „BYD Akku“, als Karte für ein eigenes Dashboard. [Neo 3](#neo-3-neu-und-klassisch) ist keine eigene Karte
in dieser Liste. Du wählst es rechts oben im Dashboard oder in „Reiter Neo“.

Die Karten brauchen Platz. In einer Ansicht vom Typ „Abschnitte“ die volle Breite wählen.

## Karten einstellen

Meist musst du nichts einstellen: Türme, Module und Zellen erkennen die Karten selbst.

**Mit Formular:** Karte → **Bearbeiten**. Dort stehen die gängigen Einstellungen. Für alles andere auf **Code-Editor
anzeigen** umschalten.

![Formular](bilder/de/40-kartenformular.png)

**Dashboard „BYD Akku“:** ✏ → Dashboard bearbeiten. Das Formular zeigt Titel, Start-Reiter, Steuerung an/aus, die
Nachkommastellen des Ladestands und die Reiter „Energiefluss“, „Verbraucher“, „Grundlast“ und „Einstrahlung“.
Bei **Beim Öffnen** wählst du den Start-Reiter, auch den „Energiefluss“. Danach merkt sich jedes Gerät den Reiter, den du
dort zuletzt angetippt hast. Steht hinter der Adresse ein `#…`, gilt dieser Reiter. Öffne das Dashboard dann neu über die
Seitenleiste.
Die Nachkommastellen dort gelten für Akku-Karte und Akku-Steuerung. Einstellungen der Akku-Karte kommen im Code-Editor
unter `akku:`, die der Steuerung darin unter `control:`, die des Energieflusses unter `energiefluss_karte:`:

```yaml
type: custom:byd-akku
akku:
  soc_decimals: 0
  watch: [15]
energiefluss_karte:
  battery:
    soc_decimals: 0
```

**Reiter von einer anderen Seite übernehmen:** Hast du schon eine eigene Seite mit einer Reiter-Karte, wählst du sie im
Formular bei **Reiter übernehmen von**. Das Dashboard zeigt dann genau diese Reiter mit allen Einstellungen. Änderst du
dort etwas, gilt es hier beim nächsten Öffnen auch. „Energiefluss“, „Verbraucher“, „Grundlast“ und „Einstrahlung“ kommen
dann nicht von selbst dazu, die trägst du auf deiner Seite ein. Das Feld erscheint nur, wenn es so eine Seite gibt. Im
Code-Editor:

```yaml
type: custom:byd-akku
same_as: /lovelace/solar
```

Die wichtigsten Schlüssel der Akku-Karte:

| Schlüssel | Vorgabe | Bedeutung |
|---|---|---|
| `title` | aus Typ und Modulzahl | Überschrift |
| `soc_decimals` | von selbst | Nachkommastellen beim Ladestand: `0`, `1` oder `2`. Ohne Angabe eine, wenn es Zehntel gibt, sonst ganze Prozent |
| `watch` | – | Zellen im Auge behalten: `15` (Turm 1), `"M1.15"` oder `"T2.M3.7"` |
| `warn_mv` / `alarm_mv` | 60 / 120 | ab so viel mV unter dem Median gelb / rot |
| `trend` | – | `{ entity: sensor.akku_schwachste_zelle_abweichung, days: 90 }` |
| `minmax` | `off` | Min/Max beim Öffnen: `today` oder `24h` |
| `balancing_style` | `dots` | Ausgleich als Punkt (`dots`) oder Balken (`bars`), bis du es unten in der Karte umstellst. Das merkt sich jedes Gerät |
| `forced` | `{ reserve: 5 }` | Mindest-Ladestand des Wechselrichters in %, für die Zwangsnachladungen |
| `history_marks` | – | eigene Markierung: `[{ date: 2026-12-05, text: Modul 1 getauscht }]` |
| `entities` | – | Sensoren mit anderem Namen: `{ soc: sensor.…, power: sensor.… }` |
| `bilanz`, `history`, `retrofit`, `paket`, `replay` | `true` | mit `false` den Knopf oder Teil ausblenden |

Bei der **Akku-Bilanz**:

| Schlüssel | Vorgabe | Bedeutung |
|---|---|---|
| `reserve` | 5 | Mindest-Ladestand des Wechselrichters in % |
| `discharge_factor` | 1 | `0.95`, wenn der Akku-Zähler auf der Gleichstromseite misst, z. B. Fronius über SunSpec |
| `price_import`, `price_export` | Energie-Dashboard | feste Preise je kWh, gelten vor jedem Preis-Sensor |
| `capacity_kwh` | aus dem Akkutyp | Nennkapazität; bei mehreren Akkus in den Energie-Einstellungen die Größe aller zusammen |
| `battery` | Energie-Einstellungen | nur diesen Akku zählen: `{ charge: sensor.…, discharge: sensor.… }` mit seinen zwei Energiezählern |

Bei den **PV-Karten**:

| Karte | Schlüssel | Bedeutung |
|---|---|---|
| Statistik | `default_view` | `tag`, `monat`, `jahr` oder `gesamt` |
| Statistik | `soc_entity` | Ladestand als Linie in der Tagesansicht |
| Heatmap | `kwp: [8.6, 3.6]` | Größe je String, in der Reihenfolge des Energie-Dashboards |
| Heatmap | `string_names: [Süd, West]` | eigene Namen |
| Sonnen-Vorschau | `appliances` | eigene Geräte: `[{ name: Waschmaschine, power_w: 750, duration_h: 1 }]` |

In jeder Karte legt `language: de` die [Sprache](anleitung.md#sprachen) fest.

## Energiefluss einstellen

Im Dashboard „BYD Akku“: ✏ → Dashboard bearbeiten → ganz unten **Einstellungen der Karte „Energiefluss“**. Bei der
einzelnen Karte: **Bearbeiten**. Unter jedem Feld steht, was die Karte gefunden hat. Leer lassen heißt: den gefundenen
Sensor nehmen.

![Formular Energiefluss](bilder/de/58-energiefluss-formular.png)

- **Ansicht:** [Neo2 oder Neo3](#ansicht-neo2-oder-neo3). Bei Neo3 stehen darunter vier Neuerungen zum Ausschalten.
- **Modulleistung:** die kWp je String. Dann zeigt die Karte auch Prozent.
- **Netz und Akku:** ein Sensor mit Vorzeichen oder zwei getrennte. Läuft etwas verkehrt herum: **Vorzeichen umdrehen**.
- **Dauerläufer:** Kühlschrank oder Router bleiben dann unten in der Leiste.
- **Reiter „Energiefluss“:** anzeigen, anzeigen und damit öffnen, oder nicht anzeigen. Damit öffnen geht auch ganz oben
  bei **Beim Öffnen**.

Im Code-Editor des Dashboards sieht das so aus:

```yaml
type: custom:byd-akku
energiefluss: start   # true (Vorgabe), start oder false
energiefluss_karte:
  kwp: [6, 4]
  grid:
    entity: sensor.mein_netz
    invert: true
```

Weitere Schlüssel der Karte (einzeln direkt in der Karte, im Dashboard unter `energiefluss_karte:`):

| Schlüssel | Vorgabe | Bedeutung |
|---|---|---|
| `design` | `neo2` | `neo2` oder `neo3` |
| `battery_origin`, `night_sky`, `peak_icons`, `clear_labels` | wie `design` | vier Neuerungen von Neo3 einzeln, `true` oder `false` |
| `strings` | gefunden | eigene Strings: `[{ name: Süd, entity: sensor.…, kwp: 6 }]` |
| `consumers` | `[auto]` | Geräte: `[auto, { entity: sensor.…, name: Pumpe, icon: mdi:pump }]`. Ohne `auto` nur deine eigenen, `false` keine |
| `battery: false` | – | ohne Akku |
| `battery: { soc_decimals: 0 }` | von selbst | Nachkommastellen beim Ladestand: `0`, `1` oder `2` |
| `home` | gefunden oder gerechnet | `{ entity: sensor.… }` für einen eigenen Hauszähler |
| `weather`, `co2` | gefunden | Entität oder `false` |
| `layout` | nach Breite | `wide` (quer) oder `compact` (hoch) |
| `fill` | `false` | Bildschirmhöhe füllen, für Wanddisplays |
| `colors` | – | `{ pv: "#E8A21A", battery: "#14A38B", grid: "#5B5FD6" }` |

## Verbraucher, Grundlast und Einstrahlung einstellen

Im Dashboard „BYD Akku“: ✏ → Dashboard bearbeiten. Unten steht für jeden Reiter eine Auswahl: **anzeigen, wenn es Daten
dafür gibt** (Vorgabe), **immer anzeigen** oder **nicht anzeigen**. Darunter öffnest du die Einstellungen der Karten. Bei
der einzelnen Karte: **Bearbeiten**.

Im Code-Editor des Dashboards sieht das so aus:

```yaml
type: custom:byd-akku
einstrahlung: false   # ohne Angabe: nur mit Daten, true: immer, false: nie
grundlast_karte:
  from_hour: 2
verbraucher_karte:
  extra:
    - stat: sensor.router_energie
      name: Router
      part_of: Netzwerkschrank
```

Weitere Schlüssel (einzeln direkt in der Karte, im Dashboard unter `verbraucher_karte:`, `grundlast_karte:` oder
`einstrahlung_karte:`). `title` und `language` gibt es bei allen drei.

**Verbraucher:**

| Schlüssel | Vorgabe | Bedeutung |
|---|---|---|
| `price` | Energie-Dashboard | Strompreis je kWh, Zahl oder Sensor |
| `extra` | – | weitere Energiezähler oder Angaben zu Geräten: `[{ stat: sensor.…, name: Pumpe, group: Pool }]` |
| `extra`: `group` | – | Geräte derselben Gruppe stehen in einer Zeile |
| `extra`: `part_of` | Energie-Dashboard | steckt schon in diesem Gerät und zählt nicht doppelt |
| `hide` | – | Geräte ausblenden, Name oder Zähler: `[Router]` |
| `max_day_kwh` | 150 | Tage mit mehr kWh je Gerät gelten als Fehler in der Statistik |

**Grundlast:**

| Schlüssel | Vorgabe | Bedeutung |
|---|---|---|
| `load` | gefunden oder gerechnet | Sensor für die Leistung des Hauses |
| `from_hour`, `to_hour` | 1, 5 | die Stunden der Nacht, auch über Mitternacht |
| `days` | 30 | Zeitraum beim Öffnen, 30 oder 90 Nächte |
| `spike_w` | 300 | so viele Watt über dem Median der Nacht: Die Nacht zählt nicht mit |
| `price` | Energie-Dashboard | Strompreis je kWh, Zahl oder Sensor |
| `consumers` | – | weitere Geräte: `[{ entity: sensor.…, name: Pumpe, part_of: Technik }]`, auch mit `*` als Platzhalter |
| `auto_consumers` | `true` | Geräte aus dem Energie-Dashboard zeigen |
| `show_consumers` | `true` | „Was läuft nachts?“ zeigen |

**Einstrahlung:**

| Schlüssel | Vorgabe | Bedeutung |
|---|---|---|
| `radiation` | gefunden | Sensor der Einstrahlung in W/m² |
| `radiation_alt` | – | zweiter Sensor zum Umschalten: `{ entity: sensor.…, name: Wetterdienst }` |
| `planes` | Solarzähler im Energie-Dashboard | Dachflächen: `[{ stat: sensor.…, name: Süd, kwp: 6, since: "2025-04-01" }]` |
| `bright_kwh` | 1 | ab so viel kWh/m² zählt ein Tag für den Vergleich |
| `warn_percent` | 60 | helle Tage unter so viel Prozent vom Soll fallen auf |

Mit `kwp` lassen sich die Flächen auch untereinander vergleichen. Erträge vor `since` zählen nicht, zum Beispiel weil dort
noch andere Module lagen.

## Neo 3 einstellen

Du musst nichts einstellen. Was der Knopf „Ansicht“ ändert, gilt nur auf einem Gerät. Willst du es für alle Geräte vorgeben
oder Schatten und geplante Flächen eintragen, geht das im Code-Editor des Dashboards. Im Formular gibt es diese Einstellungen
nicht:

```yaml
type: custom:byd-akku
akku:
  picture: drawing
einstrahlung_karte:
  shade:
    Westdach: { from: "11-01", to: "01-31" }  # Monat-Tag
  planes:
    - name: Garage
      kwp: 3
      dir: O
      tilt: 15
      planned: true
```

**Akku**, unter `akku:`

| Schlüssel | Vorgabe | Bedeutung |
|---|---|---|
| `picture` | `photo` | Bild vom Akku: `photo`, `drawing`, `symbol` oder `none` |
| `fill` | `origin` | Farbe der Füllung: `origin` (Herkunft) oder `plain` (einfarbig) |
| `level` | `tower` | Füllstand: `tower` (ganzer Turm) oder `module` (je Modul) |
| `numbers` | `off` | Modulnummern im Bild: `off` (nur bei einem auffälligen Modul) oder `on` |
| `cell_colors` | `deviation` | Zellen: `deviation` (Abstand zur Mitte), `range` (wie bisher), `gray` oder `off` |

**Steuerung**, unter `akku:` → `control:`

| Schlüssel | Vorgabe | Bedeutung |
|---|---|---|
| `group_by` | `stage` | Automatiken nach Wirkung (`stage`) oder nach Thema (`topic`) |

Trag `control:` nur ein, wenn du den Reiter „Steuerung“ schon hast. Sonst erscheint ein Reiter, der fehlende Helfer meldet, auch
in „Neu“.

**Einstrahlung**, unter `einstrahlung_karte:`

| Schlüssel | Vorgabe | Bedeutung |
|---|---|---|
| `shade` | – | Schatten-Zeitraum je Fläche, mit dem Namen, den die Karte zeigt. Angebrochene Monate zählen ganz |
| `min_bright_days` | 3 | ab so vielen hellen Tagen in zwei Wochen zählt das Urteil nach Tagen |
| `show_planned` | `true` | geplante Flächen zeigen |
| `planes`: `planned` | `false` | die Fläche ist erst geplant |
| `planes`: `tilt` | – | Neigung in Grad, für das Dachbild. Sie steht auch unter dem Namen |
| `planes`: `dir` | – | Richtung (`S`, `SO`, `WSW`). Sie steht unter dem Namen |
| `planes`: `shade` | – | Schatten-Zeitraum direkt bei der Fläche: `{ from: "11-01", to: "01-31" }` |

- Stehen unter `planes` nur geplante Flächen, findet die Karte die übrigen weiter selbst. Trägst du dort eine Fläche mit
  Zähler (`stat`) ein, zeigt sie nur noch, was in der Liste steht.
- Ohne `tilt` ist eine Fläche im Dachbild ein einfaches Rechteck.
- Eine geplante Fläche ohne Zähler nimmt das Formular des Dashboards nicht an. Bleib dafür im Code-Editor.
- Was du auf einem Gerät selbst gewählt hast, geht dort vor.
- Hat deine Karte „Reiter Neo“ eigene `tabs:`, stehen dieselben Schlüssel dort bei der Karte des Reiters.
- „Neu“ und „Klassisch“ beachten diese Schlüssel nicht.
