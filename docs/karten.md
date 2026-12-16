# Karten

Teil der [Anleitung](anleitung.md) · English: [cards.md](cards.md)

Alle Karten kommen mit der Integration. Sie sprechen zwölf Sprachen und nehmen die von Home Assistant.

**Inhalt**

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
- [Neu und Klassisch](#neu-und-klassisch)
- [Am Handy](#am-handy)
- [Modul nachrüsten oder tauschen](#modul-nachrüsten-oder-tauschen)
- [Knopf „Paket“](#knopf-paket)
- [Welche Karten es gibt](#welche-karten-es-gibt)
- [Karten einstellen](#karten-einstellen)

## Die Akku-Karte lesen

![Übersicht](bilder/de/01-uebersicht.png)

- **Balken** = Spannung einer Zelle. Die gestrichelte Linie ist der Median, also die mittlere Zelle.
- **Farbe** = Abstand zum Median: grün normal, gelb ab 60 mV tiefer, rot ab 120 mV tiefer, blau ab 60 mV höher.
- **Zellnamen:** `M1.15` ist Modul 1, Zelle 15. Bei mehreren Türmen `T2.M1.15`.
- **Ausgleich:** Zellen, die das BMS gerade ausgleicht, haben einen türkisen Punkt.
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
| Akku-Zellen | `custom:akku-zellen-card` | alle Zellen, Akku-Info, Verlauf & Bericht, BMS-Log |
| Akku-Bilanz | `custom:akku-bilanz-card` | was der Akku bringt und wie er altert |
| Akku-Steuerung | `custom:akku-steuerung-card` | [Steuerung](steuerung.md) des Wechselrichters |
| PV-Statistik | `custom:pv-statistik-card` | Produktion, Verbrauch, Netz, Akku |
| MPPT-Heatmap | `custom:mppt-heatmap-card` | Ertrag je Stunde und String |
| Sonnen-Vorschau | `custom:sonnen-vorschau-card` | Ertrag der nächsten Tage |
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

**Dashboard „BYD Akku“:** ✏ → Dashboard bearbeiten. Das Formular zeigt Titel, Start-Reiter, Steuerung an/aus und die
Nachkommastellen des Ladestands. Einstellungen der Akku-Karte kommen im Code-Editor unter `akku:`, die der Steuerung
darin unter `control:`:

```yaml
type: custom:byd-akku
akku:
  soc_decimals: 1
  watch: [15]
```

Die wichtigsten Schlüssel der Akku-Karte:

| Schlüssel | Vorgabe | Bedeutung |
|---|---|---|
| `title` | aus Typ und Modulzahl | Überschrift |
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
