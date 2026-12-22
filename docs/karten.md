# Karten

Teil der [Anleitung](anleitung.md) · English: [cards.md](cards.md)

Alle Karten kommen mit der Integration. Sie sprechen zwölf Sprachen und nehmen die von Home Assistant. Nur Deutsch und
Englisch können der [Energiefluss](#energiefluss) und die Karten [Verbraucher, Grundlast und
Einstrahlung](#verbraucher-grundlast-und-einstrahlung).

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
- [Neu und Klassisch](#neu-und-klassisch)
- [Am Handy](#am-handy)
- [Modul nachrüsten oder tauschen](#modul-nachrüsten-oder-tauschen)
- [Knopf „Paket“](#knopf-paket)
- [Welche Karten es gibt](#welche-karten-es-gibt)
- [Karten einstellen](#karten-einstellen)
- [Energiefluss einstellen](#energiefluss-einstellen)
- [Verbraucher, Grundlast und Einstrahlung einstellen](#verbraucher-grundlast-und-einstrahlung-einstellen)

## Energiefluss

Der erste Reiter im Dashboard: die ganze Anlage in einem Bild. Er zeigt Sonne, Haus, Netz, Akku und deine Geräte.

![Energiefluss](bilder/de/56-energiefluss.png)

- **Sonne:** der Ring hat einen Abschnitt je String. Rechts steht jeder String einzeln.
- **Haus:** die Farben im Ring zeigen, woher der Strom kommt: gelb Sonne, grün Akku, violett Netz.
- **Akku:** gefüllt bis zum Ladestand. Der gestrichelte Strich ist die Notstromreserve.
- **Heute:** wohin der Sonnenstrom ging und woher der Hausstrom kam.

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

Die Karte schaltet nichts von selbst und spricht Deutsch und Englisch.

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

## Die Akku-Karte lesen

![Übersicht](bilder/de/01-uebersicht.png)

- **Balken** = Spannung einer Zelle. Die gestrichelte Linie ist der Median, also die mittlere Zelle.
- **Farbe** = Abstand zum Median: grün normal, gelb ab 60 mV tiefer, rot ab 120 mV tiefer, blau ab 60 mV höher.
- **Zellnamen:** `M1.15` ist Modul 1, Zelle 15. Bei mehreren Türmen `T2.M1.15`.
- **Ausgleich:** Zellen, die das BMS gerade ausgleicht, haben einen türkisen Punkt.
- **Ladestand:** mit einer Kommastelle, wenn es Zehntel gibt. Bei einem Turm liefert der Akku sie mit. Bei mehreren
  Türmen steht der Gesamtwert in ganzen Prozent. Die Akku-Steuerung zeigt dieselbe Zahl. Der
  Energiefluss nimmt den Wert aus den Energie-Einstellungen, sonst den vom Fronius-Wechselrichter, sonst den vom Akku. Er
  kann um ein Zehntel abweichen.
- **Modulkopf:** Durchschnitt, Abstand zum Median, Modulspannung und der Ladestand laut BMS. Ein „≈ %“ dahinter ist eine
  Schätzung für dieses Modul. Die geht nur in Ruhe und nur unter 10 % oder über 95 %.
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

![Kapazität](bilder/de/15-verlauf-kapazitaet.png)

**Markierungen** in den Diagrammen: **FW** = neue Firmware, **SN** = andere Seriennummer, **!** = Fehler laut BMS, rote
Punkte unten = Zwangsnachladung. Über ein Diagramm fahren oder am Handy wischen zeigt alle Werte eines Tages.

**Zustandsbericht:** **Bericht herunterladen** erzeugt eine Datei mit allen Werten, Diagrammen und der Rangliste der
schwächsten Zellen. Im Browser öffnen und als PDF drucken, z. B. für den Installateur oder eine Reklamation. Der Bericht
enthält die Seriennummer.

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
  Ladung aus dem Netz. Der Punkt ist das Ergebnis. Stundenpreise und mehrere Netz-Zähler rechnet sie je Stunde.
- **Lebenslauf:** Zyklen, Wirkungsgrad, Kapazität und Zwangsnachladungen je Monat.
- **Passt der Akku?** Wie oft er leer und voll war, und was ein größerer oder kleinerer Akku gebracht hätte. Das ist
  vereinfacht gerechnet. Die Unterschiede sagen mehr als die Zahlen selbst.

## PV-Karten

Sie brauchen nur das Energie-Dashboard.

**Statistik:** Produktion, Eigenverbrauch, Einspeisung, Netzbezug und Akku, je Tag, Monat, Jahr oder gesamt, in kWh oder
Geld.

![Statistik](bilder/de/23-neue-ansicht-statistik.png)

**Heatmap:** eine Zeile je Uhrzeit, eine Spalte je Tag, für jeden String. Schatten, Schnee und Ausfälle siehst du auf
einen Blick.

![Heatmap](bilder/de/26-neue-ansicht-heatmap.png)

**Sonnen-Vorschau:** der Ertrag der nächsten Tage und die beste Zeit für Waschmaschine und Trockner. Sie braucht eine
Solarprognose im Energie-Dashboard, z. B. Forecast.Solar.

![Sonnen-Vorschau](bilder/de/25-neue-ansicht-vorschau.png)

## Verbraucher, Grundlast und Einstrahlung

Drei weitere Reiter hinter „Akku“. Jeder erscheint erst, wenn Home Assistant Daten dafür hat, und lässt sich
[ausschalten](#verbraucher-grundlast-und-einstrahlung-einstellen). Die Karten lesen nur und schalten nichts.

### Verbraucher

![Wohin geht der Strom?](bilder/de/67-verbraucher.png)

Die Rangliste deiner einzeln gemessenen Geräte, je Monat oder Jahr: Verbrauch, Kosten, Anteil am Haus und mittlere
Leistung. Darunter steht, wie viel kein Gerät erklärt. Ein Gerät antippen zeigt seine letzten zwölf Monate.

**Braucht:** Geräte unter **Einstellungen → Dashboards → Energie → Einzelne Geräte** (in neueren Fassungen „Einzelne
elektrische Geräte“). Kosten stehen da, wenn dort auch ein Strompreis eingetragen ist.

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

## Neu und Klassisch

Im Dashboard „BYD Akku“ schaltest du rechts oben zwischen **Neu** und **Klassisch** um, am Handy mit ⇆. Beide zeigen
dieselben Daten. Jedes Gerät merkt sich seine Wahl.

![Klassische Ansicht](bilder/de/27-ansicht-klassisch.png)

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
4. Den Einbau macht der Installateur. Danach zeigt die Karte das neue Modul von selbst. Den Akku einmal voll laden.

## Knopf „Paket“

Knopf **Paket** ganz rechts, für die Fehlersuche:

![Fenster Paket](bilder/de/53-paket.png)

- **Karten:** welche Version der Browser gerade ausführt. Die Spalte „Server“ und „Karten geladen über“ bleiben leer:
  Die Integration lädt die Karten selbst.
- **Sensoren von byd_hvs:** ob alle gefunden sind.
- **Blueprints:** „nicht gebraucht“. Die Integration steuert selbst.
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
wie das Dashboard „BYD Akku“, als Karte für ein eigenes Dashboard.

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

Die wichtigsten Schlüssel der Akku-Karte:

| Schlüssel | Vorgabe | Bedeutung |
|---|---|---|
| `title` | aus Typ und Modulzahl | Überschrift |
| `soc_decimals` | von selbst | Nachkommastellen beim Ladestand: `0`, `1` oder `2`. Ohne Angabe eine, wenn es Zehntel gibt, sonst ganze Prozent |
| `watch` | – | Zellen im Auge behalten: `15` (Turm 1), `"M1.15"` oder `"T2.M3.7"` |
| `warn_mv` / `alarm_mv` | 60 / 120 | ab so viel mV unter dem Median gelb / rot |
| `trend` | – | `{ entity: sensor.akku_schwachste_zelle_abweichung, days: 90 }` |
| `minmax` | `off` | Min/Max beim Öffnen: `today` oder `24h` |
| `forced` | `{ reserve: 5 }` | Mindest-Ladestand des Wechselrichters in %, für die Zwangsnachladungen |
| `history_marks` | – | eigene Markierung: `[{ date: 2026-12-05, text: Modul 1 getauscht }]` |
| `entities` | – | Sensoren mit anderem Namen: `{ soc: sensor.…, power: sensor.… }` |
| `bilanz`, `history`, `retrofit`, `paket`, `replay` | `true` | mit `false` den Knopf oder Teil ausblenden |

Bei der **Akku-Bilanz**:

| Schlüssel | Vorgabe | Bedeutung |
|---|---|---|
| `reserve` | 5 | Mindest-Ladestand des Wechselrichters in % |
| `discharge_factor` | 1 | `0.95`, wenn der Akku-Zähler auf der Gleichstromseite misst, z. B. Fronius über SunSpec |
| `price_import`, `price_export` | Energie-Dashboard | feste Preise je kWh |
| `capacity_kwh` | aus dem Akkutyp | Nennkapazität |

Bei den **PV-Karten**:

| Karte | Schlüssel | Bedeutung |
|---|---|---|
| Statistik | `default_view` | `tag`, `monat`, `jahr` oder `gesamt` |
| Statistik | `soc_entity` | Ladestand als Linie in der Tagesansicht |
| Heatmap | `kwp: [8.6, 3.6]` | Größe je String, in der Reihenfolge des Energie-Dashboards |
| Heatmap | `string_names: [Süd, West]` | eigene Namen |
| Sonnen-Vorschau | `appliances` | eigene Geräte: `[{ name: Waschmaschine, power_w: 750, duration_h: 1 }]` |

In jeder Karte legt `language: de` die Sprache fest. Die Übersetzungen außer Deutsch und Englisch sind maschinell
erstellt. Der Daten-Import spricht nur Deutsch und Englisch.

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
