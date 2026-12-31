# BYD HVS/HVM Manager – Anleitung

> [!WARNING]
> **In Entwicklung und nicht getestet.** Es gibt nur Vorabversionen (2.0.0bN). Die Akku-Steuerung hat bisher an
> keiner echten Anlage gesteuert. Wer 1.x nutzt, bleibt bis 2.0.0 bei 1.x.

English: [guide.md](guide.md)

Die Anleitung hat drei Seiten:

| Seite | Worum es geht |
|---|---|
| **Diese Seite** | einrichten, Warnungen, Archiv, Umzug von 1.x und vom alten Namen, Updates, Fehlersuche |
| [Karten](karten.md) | die Karten lesen und bedienen |
| [Akku-Steuerung](steuerung.md) | den Wechselrichter steuern: Laden aus dem Netz, Laden & Halten, Bremsen und mehr |

**Inhalt**

- [Was es kann](#was-es-kann)
- [Voraussetzungen](#voraussetzungen)
- [1. byd_hvs einrichten](#byd_hvs-einrichten)
- [2. Installieren und einrichten](#installieren-und-einrichten)
- [3. Dashboard anlegen](#dashboard-anlegen)
- [4. Warnungen aufs Handy](#warnungen-aufs-handy)
- [5. Archiv, BMS-Log und Zähler](#archiv-bms-log-und-zähler)
- [6. Akku-Steuerung](#akku-steuerung)
- [Alte Daten übernehmen](#alte-daten-übernehmen)
- [Experimentelle Sensoren](#experimentelle-sensoren)
- [Umzug von 1.x](#umzug-von-1x)
- [Umstieg vom alten Namen](#umstieg-vom-alten-namen)
- [Nach jedem Update](#nach-jedem-update)
- [Sprachen](#sprachen)
- [HA Container oder Core](#ha-container-oder-core)
- [Wenn etwas nicht klappt](#wenn-etwas-nicht-klappt)
- [Alles entfernen](#alles-entfernen)

## Was es kann

Eine Integration für den BYD-Akku (HVS/HVM) am Fronius GEN24. Sie bringt alles mit:

- **Karten:** die ganze Anlage in einem Bild, jede Zelle des Akkus, ein ganzer Tag zum Abspielen, Verlauf & Bericht,
  Akku-Bilanz, PV-Statistik, Stromverbrauch je Gerät.
- **Warnungen** aufs Handy: Zelle zu tief, Spreizung zu groß, BMS-Fehler, Modul wird schwächer.
- **Archiv:** jeder Tag des Akkus bleibt gespeichert, dazu das Ereignislog des BMS.
- **Akku-Steuerung:** Laden aus dem Netz, Laden & Halten, Zeitplan, Zellschutz. Sie schreibt über fronius_modbus.

![Übersicht](bilder/de/01-uebersicht.png)

Du kannst nach jeder Stufe aufhören. Alles bis dahin läuft für sich:

| Stufe | Schritte |
|---|---|
| **Anzeigen:** Karten, Archiv, BMS-Log | 1 bis 3 |
| **Warnen:** Meldungen aufs Handy | 4 und 5 |
| **Steuern:** nur mit Fronius GEN24 Plus | 6 |

Anzeigen und Warnen lesen nur den Akku, der Wechselrichter ist dafür egal. Ohne Fronius läuft 2.0 schon an zwei echten
Anlagen, mit Kostal und mit SMA. Warnungen und Archiv sind dort noch nicht eigens geprüft.

## Voraussetzungen

- Home Assistant **2024.11 oder neuer**: HA OS, Container oder Core
  ([was bei Container und Core anders ist](#ha-container-oder-core)).
- BYD Battery-Box Premium **HVS oder HVM**. Der Akku (BMU) ist im Heimnetz erreichbar, unter derselben Adresse wie für
  BYD Be Connect.
- Die Integration **byd_hvs** (Schritt 1).
- Für die Steuerung: ein Fronius **GEN24 Plus** und die Integration **fronius_modbus**
  ([Einzelheiten](steuerung.md#voraussetzungen)).
- Für Statistik, Bilanz und Fahrplan: das **Energie-Dashboard** von Home Assistant mit Solar, Netz und Akku. Eintragen:
  **Einstellungen → Dashboards**, Zeile „Energie“ → **⋮ → Bearbeiten** (in älteren Fassungen auf die Zeile tippen).

Geprüft ist die Anzeige an einer HVS mit einem Turm. An einer HVM mit zwei Türmen läuft sie bei einem Nutzer. Ob dort
alle Werte stimmen, hat noch niemand verglichen. Andere Größen sind mit nachgebauten Daten getestet.

> **Marketplace oder HACS?** Seit Home Assistant 2026.11 ist HACS eingebaut und heißt **Marketplace**. Diese Anleitung
> nimmt den neuen Namen. In älteren Versionen öffnest du HACS und startest Home Assistant nach dem Installieren einer
> Integration neu.

## byd_hvs einrichten

**Schritt 1.** Alle Akku-Daten kommen über die Integration **byd_hvs** („BYD HVS/HVM/LVS Battery“).

1. **Einstellungen → Marketplace** → nach „BYD“ suchen → den Eintrag von **bbr111** öffnen → **Installieren**.
2. **Einstellungen → Geräte & Dienste → Integration hinzufügen** → „BYD“. Die Adresse des Akkus eintragen.
   ([↗ Einrichtung starten](https://my.home-assistant.io/redirect/config_flow_start/?domain=byd_hvs))
3. Bei byd_hvs auf **Konfigurieren** (Zahnrad):
   - **Zelldaten pro Modul aggregieren** einschalten. Ohne das gibt es keine Zelldaten, und die Karten bleiben leer.
   - Das **Abfrageintervall** von byd_hvs ab Werk lassen (600 s). Wie oft die Werte kommen, stellst du in 2.0 ein
     (Vorgabe 30 s). Hast du es früher auf 30 bis 60 s gestellt: zurück auf 600 s, sonst wird der Akku doppelt gefragt.
4. **Balancing-Sensor einschalten:** bei byd_hvs auf **Entitäten** → „Tower 1 Balancing Status“ → ⚙ → **Aktiviert**.
   Bei mehreren Türmen je Turm einer. Ohne ihn zeigen die Karten nicht, welche Zellen gerade ausgeglichen werden.
   **Er fehlt in der Liste?** Unter **Einstellungen → Entitäten** blendet Home Assistant deaktivierte Sensoren aus. Dort
   im Filter unter **Status** (in älteren Versionen **Zustand**) den Haken bei „Aktiviert“ wegnehmen.

> **Nur eine Verbindung:** Der Akku nimmt meist nur eine Verbindung an. Läuft BYD Be Connect oder ein Logger am PC,
> fehlen zeitweise Werte. Be Connect nach dem Benutzen schließen.

## Installieren und einrichten

**Schritt 2.**

1. **Einstellungen → Marketplace → Über Link hinzufügen** →
   `https://github.com/jdeixi/ha-byd-hvs-hvm-manager` → **Hinzufügen**. Ist noch kein GitHub-Konto verbunden, fragt der
   Marketplace jetzt danach. In HACS: ⋮ → **Benutzerdefinierte Repositories**, Typ **Integration**.
2. „BYD HVS/HVM Manager“ öffnen → ⋮ → **Vorabversionen einschließen** → bestätigen.
3. **Installieren**. Danach Home Assistant **neu starten**.

> **Warum Punkt 2?** Von 2.0 gibt es bisher nur Vorabversionen. Ohne diesen Punkt installiert der Marketplace den
> neuesten Zwischenstand und bietet jeden weiteren als Update an. Du erkennst es daran, dass statt „v2.0.0b…“ eine
> Kennung wie „9cd1f77“ dasteht. Schon so installiert? Den Punkt nachträglich einschalten und das angebotene Update auf
> die Vorabversion installieren.
>
> **In HACS** (Home Assistant vor 2026.11): im Fenster zum Herunterladen „Need a different version?“ aufklappen und die
> neueste Version wählen. Danach bei den Entitäten von „BYD HVS/HVM Manager“ in HACS den Schalter „Pre-release“
> aktivieren und einschalten, damit auch Updates von dort kommen.

Ohne Marketplace: die neueste Vorabversion von der
[Release-Seite](https://github.com/jdeixi/ha-byd-hvs-hvm-manager/releases) laden, den Ordner
`custom_components/byd_hvs_manager` nach `/config/custom_components/` kopieren und neu starten.

**Hast du 1.x?** Dann lies zuerst [Umzug von 1.x](#umzug-von-1x). Sonst:

4. **Einstellungen → Geräte & Dienste → Integration hinzufügen** → „BYD HVS/HVM Manager“.
   ([↗ Einrichtung starten](https://my.home-assistant.io/redirect/config_flow_start/?domain=byd_hvs_manager))
5. Der Dialog prüft zuerst, was da ist: ✓ gefunden, ✗ fehlt, – noch nicht prüfbar. Einrichten geht auch mit ✗.
   [Was tun bei ✗?](#wenn-etwas-nicht-klappt)
6. Ausfüllen und **OK**:

| Feld | Empfehlung |
|---|---|
| Abfrageintervall (s) | 30 (Vorgabe). Mit 0 gilt nur das Intervall von byd_hvs. |
| BMS-Log lesen alle (h) | alle 3 h |
| Adresse des Akkus | der Vorschlag. Es ist die Adresse aus byd_hvs. |
| Port des Akkus | 8080 |

![Integration hinzufügen](bilder/de/50-einrichten.png)

Fertig eingerichtet sind jetzt auch die Karten, das Archiv und vier Kennzahlen: Zellen-Spreizung, Abweichung der
schwächsten Zelle, tiefste und höchste Zellspannung. Eine Ressource trägst du nicht ein.

**Alles Weitere** steht unter **Einstellungen → Geräte & Dienste → BYD HVS/HVM Manager → Konfigurieren**:

![Menü Konfigurieren](bilder/de/51-menue.png)

## Dashboard anlegen

**Schritt 3.** Lade zuerst die Seite im Browser neu. Dann:

1. **Einstellungen → Dashboards → Dashboard hinzufügen**.
2. Unter „Community-Dashboards“ **BYD Akku** wählen und einen Namen vergeben.

![Dashboard hinzufügen](bilder/de/35-dashboard-auswahl.png)

Das Dashboard richtet sich bei jedem Öffnen selbst ein. Es zeigt Energiefluss, Statistik, Heatmap, Sonnen-Vorschau und
Akku. Mit Fronius Modbus kommt der Reiter „Steuerung“ dazu, mit Kostal oder SMA (Test) auch. Gibt es Daten dafür, folgen
[Verbraucher, Grundlast und Einstrahlung](karten.md#verbraucher-grundlast-und-einstrahlung).

![Dashboard BYD Akku](bilder/de/24-neue-ansicht-akku.png)

Rechts oben wählst du zwischen drei Ansichten: [Neo 3, Neu und Klassisch](karten.md#neo-3-neu-und-klassisch). Vorgabe ist
„Neu“, wie auf dem Bild.

**Gibt es „Community-Dashboards“ bei dir nicht** (ältere Versionen von Home Assistant)? Dann ein leeres Dashboard
anlegen, ✏ → ⋮ → **Raw-Konfigurationseditor**, und nur das eintragen:

```yaml
strategy:
  type: custom:byd-akku
```

**Lieber einzelne Karten?** Auf jedem Dashboard: ✏ → **Karte hinzufügen** → z. B. „Akku-Zellen“. Welche es gibt und wie
du sie einstellst, steht unter [Karten](karten.md#welche-karten-es-gibt).

## Warnungen aufs Handy

**Schritt 4.** Menü **Zell- und Frühwarnung**. Beide stehen ab Werk auf **„Beobachten (nichts senden)“**. Sie rechnen
mit, schicken aber nichts.

1. **Meldung an:** dein Handy mit der Home-Assistant-App (`notify.mobile_app_…`) oder „Meldung in Home Assistant“.
2. Zellwarnung und Frühwarnung auf **Aktiv** stellen → **OK**.
3. Am Gerät „BYD HVS/HVM Manager“ auf **Test-Push** drücken. Die Meldung muss ankommen.

Eine echte Warnung steht zusätzlich als Meldung in Home Assistant (Glocke), falls das Handy gerade nicht erreichbar ist.

| Zellwarnung meldet | Vorgabe |
|---|---|
| eine Zelle ist zu tief | unter 2,80 V, 1 Minute lang |
| die Spreizung ist zu groß | über 350 mV, 10 Minuten lang |
| das BMS meldet einen Fehler | nach 2 Minuten |
| vom Akku kommen gar keine Werte | nach 30 Minuten, fest |

| Frühwarnung prüft einmal am Tag (09:00) | Vorgabe |
|---|---|
| das schwächste Modul liegt tief | unter −150 mV (gesund: −5 bis −20 mV) |
| es wird schlechter | um mehr als 40 mV in 30 Tagen |
| der Ladestand springt, wenn der Akku leer wird | ab 10 Prozentpunkten |
| die nutzbare Kapazität ist klein | unter 70 % der Nennkapazität |

Jede Schwelle lässt sich im selben Dialog ändern. Bei der Frühwarnung schaltet 0 eine Prüfung ab. Sie braucht das
Archiv, also ein paar Tage Geduld.

Damit nicht dieselbe Meldung ständig kommt, schweigt die Zellwarnung danach 6 Stunden und die Frühwarnung 7 Tage. Nur ein
Fehler des BMS kommt trotzdem. Was 2.0 nur beobachtet hat, zählt dafür nicht: Stellst du auf **Aktiv**, kommt die nächste
Warnung auf jeden Fall, auch wenn die Ursache schon vorher da war.

## Archiv, BMS-Log und Zähler

**Schritt 5.** Archiv und BMS-Log laufen schon. Unter **Konfigurieren → Allgemein** lohnt sich ein Blick auf diese
Felder:

**Tagesarchiv.** Home Assistant merkt sich Einzelwerte meist nur 10 Tage. Das Archiv sichert jede Nacht den Vortag nach
`/config/byd_hvs_logger/archiv/`. So kannst du auch alte Tage abspielen, und „Verlauf & Bericht“ bekommt seine Werte. Ob
es läuft, zeigt der Sensor **Tagesarchiv**: Dort steht der neueste Tag, also gestern. Der Knopf **Tagesarchiv jetzt
schreiben** holt fehlende Tage der letzten 9 Tage nach. Steht der Leistungssensor des Akkus in Home Assistant auf kW oder
MW, rechnet 2.0 das um, ebenso Temperaturen in °F oder K. Nach dem Ausbau oder Einbau eines Moduls zählt für jeden Tag, welche
Module es da gab.

**BMS-Log.** Der Akku führt ein eigenes Ereignislog: Laden, Ausgleich, Kalibrierung, Fehler. Die Integration liest es
alle 3 Stunden. Dafür braucht sie die **Adresse des Akkus**. Ansehen: Knopf „BMS-Log“ in der Akku-Karte. Geht die Uhr des
Akkus falsch, rechnet 2.0 das heraus, auch wenn sie jemand stellt. Schon gespeicherte Einträge ändern sich nicht.

**Energiezähler des Wechselrichters (empfohlen).** Das BMS misst bei kleiner Last zu wenig Strom. Genauer rechnet das
Archiv mit den Zählern des Wechselrichters. Bei Fronius kommen beide von fronius_modbus:

| Feld | Sensor |
|---|---|
| Akku geladen – Energiezähler | **Speicher-Ladeenergie gesamt** |
| Akku entladen – Energiezähler | **Speicher-Entladeenergie gesamt** |

Andere Zähler gehen auch, wenn sie in Wh, kWh oder MWh zählen und eine Langzeitstatistik haben. Das Archiv rechnet
danach alle Tage einmal neu.

**Tageslogs (optional, nur HVS).** Wer jede einzelne Abfrage aufheben will, trägt unter **Tageslogs – Ordner** einen
Ordner ein, den es schon gibt, am besten auf einem NAS. Dort entstehen jede Nacht Dateien im Format des BYD-Loggers,
rund 6 MB je Tag. Bei HA OS bindest du die Freigabe unter **Einstellungen → System → Speicher → Netzwerkspeicher
hinzufügen** ein (Verwendung „Freigabe“) und trägst `/share/<Name>` ein.

**Modul getauscht am (nur nach einem Umbau).** Wurde ein Modul gegen ein gleiches getauscht, trag den Tag ein. Die
Integration merkt das nicht selbst. „Schwächstes Modul“, „Ausgleich aufgeholt“ und „Rückstand je Modul“ zählen dann nur,
was nach diesem Tag kam. Bis genug Daten da sind, haben sie keinen Wert. Das Archiv selbst bleibt vollständig. Wieder
löschen kannst du das Datum mit dem Haken darunter. Es gilt für alle Türme. Ist ein Modul dazugekommen oder weggefallen,
trag den Tag auch ein: „Ausgleich aufgeholt“ und „Rückstand je Modul“ merken das meist an der Zahl der Module,
„Schwächstes Modul“ nicht.

## Akku-Steuerung

**Schritt 6, nur mit Fronius GEN24 Plus.** Kostal und SMA kann 2.0 testweise [von Hand
steuern](#kostal-oder-sma-steuern-von-hand-test). Ab Werk ist alles aus, und nichts schreibt in den Wechselrichter.
Der Weg in Kurzform:

1. fronius_modbus einrichten.
2. Im Dashboard auf dem Reiter „Steuerung“ die Helfer anlegen: **Ansehen → Anlegen**.
3. Im Menü die Funktion öffnen, ihre Felder auswählen, Stufe wählen.
4. Testen.

Schritt für Schritt: **[Akku-Steuerung einrichten](steuerung.md#einrichten)**.

## Alte Daten übernehmen

Die Karte **Daten-Import** holt Werte aus der Zeit vor Home Assistant: Tageslogs des „BYD-Logger mit
Ladeleistungsbegrenzung“ und Excel-Exporte aus Fronius Solar.web Premium. Nötig sind ein Administrator-Konto, ein
Browser am PC und Home Assistant 2026.11 oder neuer.

![Daten-Import](bilder/de/28-daten-import.png)

1. Auf einem Dashboard **Karte hinzufügen → Manuell** → `type: custom:daten-import-card`.
2. Oben „BYD-Logger“ oder „Solar.web“ antippen und den Ordner bzw. die Dateien wählen. Solar.web: einen Bericht mit
   allen Kanälen und 5-Minuten-Werten exportieren, je Jahr eine Datei. Hast du beides, nimm zuerst den BYD-Logger.
3. **Vorschau prüfen.** „Gegenprobe passt“ heißt: Wo es in der Datei und in Home Assistant Werte gibt, stimmen sie
   überein.
4. **Übernehmen.** Der Browser lädt zuerst eine Sicherung herunter. Werte, die Home Assistant selbst aufgezeichnet hat,
   bleiben unverändert.
5. Zurück geht es auf derselben Karte unter „Frühere Importe“ mit **Rückgängig machen**.

## Experimentelle Sensoren

Zwei Sensoren sind ab Werk deaktiviert. Zum Ausprobieren: **Geräte & Dienste → BYD HVS/HVM Manager → Entitäten** →
Sensor anklicken → ⚙ → **Aktiviert**. Fehlen sie in der Liste, im Filter unter **Status** (in älteren Versionen
**Zustand**) den Haken bei „Aktiviert“ wegnehmen. Nach etwa 30 Sekunden zeigt die Karte Akku-Zellen im Modulkasten eine
Zeile mit der Marke „exp.“.

**Ausgleich aufgeholt:** wie viel Ladung ein Modul in 30 Tagen durch das Ausgleichen aufgeholt hat, z. B. „30 T
+1,8 Ah“. Das ist aus den Ausgleichsminuten gerechnet, nicht gemessen.

**Rückstand je Modul:** wie viel Ladung ein Modul weniger hat als die anderen in seinem Turm, z. B. „1,0 Ah ±0,5“ oder
„gleichauf“. Nur an einer HVS geprüft.

- Der Sensor lernt zuerst den Widerstand jeder Zelle. Das dauert Tage. So lange steht dort „lernt 47/100“.
- Dann misst er beim nächsten Laden durch etwa 60 % mit höchstens 6 A. Bis dahin steht dort „wartet“. Die Ladung muss
  dafür deutlich tiefer beginnen und deutlich darüber hinausgehen, sonst zählt sie nicht.
- Er lernt am schnellsten, wenn in der Karte unten **⏱ Abfrage** auf 20 s steht. Mit 60 s dauert es etwa doppelt so
  lange. Kommen die Werte seltener als alle 80 s, lernt er nicht. Dann steht dort „Abfrage zu selten“ oder „Auslesen zu
  lang“.
- Nach mindestens 5 Messungen über 21 Tage weiß er auch, ob ein Modul jeden Tag mehr Ladung verliert als die anderen
  („Dauerverlust 35 mAh/Tag“). Vorher steht dort „lernt, Messungen über 6 von 21 Tagen“. Gezählt werden die Tage zwischen
  der ersten und der letzten Messung, nicht die Kalendertage: Ohne neue Messung bleibt die Zahl stehen.
- Nach einem Tausch gegen ein gleiches Modul den Tag unter **Modul getauscht am** eintragen
  ([Archiv, BMS-Log und Zähler](#archiv-bms-log-und-zähler)). Dann lernt er einmal neu.

## Andere Wechselrichter (Test)

Für Fronius gibt es hier nichts zu tun. Einen **SMA**-, **Kostal-Plenticore**- oder **Sungrow**-Wechselrichter kann
2.0 testweise **lesen**: Ladestand und Leistungen. Von sich aus schreibt es nichts an den Wechselrichter. Mit SMA und Kostal
geht mehr, Schritt für Schritt:

1. **Nur beobachten** ([SMA](#sma), [Kostal](#akku-steuerung-nur-beobachten-test)): Die Akku-Steuerung läuft mit und
   schreibt nichts.
2. **Gerätetest** ([SMA](#sma-gerätetest-stufe-4-test), [Kostal](#kostal-gerätetest-stufe-4-test)): 2.0 schreibt kurz,
   nur auf Knopfdruck.
3. **[Von Hand steuern](#kostal-oder-sma-steuern-von-hand-test)**: erst nach dem Gerätetest und nur mit deinen Häkchen.

Die Automatiken steuern weiter nur Fronius, mit einer Ausnahme: das [Vollladen](#vollladen-mit-kostal-oder-sma-test). Einen
Sungrow kann 2.0 nur lesen.

**Zähler in kWh liefert 2.0 für diese Wechselrichter nicht,** nur Ladestand und Leistungen. Statistik, Heatmap, Bilanz
und Sonnen-Vorschau brauchen aber Zähler im Energie-Dashboard: Sonne, Netz und Akku. Die müssen aus einer anderen
Integration kommen, zum Beispiel der für deinen Wechselrichter oder deinen Stromzähler.

**Ans Vollladen erinnern** kann 2.0 mit Kostal, SMA und Sungrow schon: Im Reiter **Steuerung** die Helfer anlegen, unter
**Konfigurieren → Vollladen** die Stufe **Aktiv** wählen, dann in der Karte bei „Vollladen“ **Erinnern** und die Zahl der
Tage einstellen. War der Akku so lange nicht voll, kommt zur Prüfzeit eine Meldung. Selbst laden darf das Vollladen nur
mit Kostal oder SMA, und erst mit einem eigenen Häkchen und nach einem ersten Lauf, bei dem du dabei bist:
[Vollladen mit Kostal oder SMA](#vollladen-mit-kostal-oder-sma-test).

**Stand der Tests:** Lesen, „Nur beobachten“ und beide Teile des Gerätetests liefen schon an einem echten Kostal
Plenticore und einem echten SMA Sunny Tripower Smart Energy. An beiden haben im Gerätetest alle vier Befehle gewirkt:
Laden, Entladen, „Laden sperren“ und „Entladen sperren“. „Laden sperren“ lässt sich nur prüfen, während der Akku mit
Sonne lädt. „Entladen“ beim SMA geht dann auch, oder wenn das Haus weniger als 200 W braucht. Von Hand gesteuert
wurden bisher nur zwei echte SMA: An einem lief kurz das Netzladen, am anderen rund 20 Minuten lang Laden aus dem
Netz, Entladen und „Entladen sperren“. Alles hat gewirkt. Alles andere, auch das Steuern des Kostal, das Vollladen über
Kostal oder SMA und das Lesen eines Sungrow, lief nur an nachgebauten Geräten.

### SMA

1. Am Wechselrichter Modbus TCP einschalten (meist mit dem Installateur-Zugang). Port meist 502, Gerätenummer meist 3.
2. **Geräte & Dienste → BYD HVS/HVM Manager → Konfigurieren → Wechselrichter** → „SMA (Test)“, Adresse eintragen,
   speichern.
3. 2.0 lädt neu und macht eine Lese-Probe. Das Ergebnis steht im Sensor **SMA-Lese-Probe**: „Bestanden“, „Nicht
   bestanden“ oder „Keine Verbindung“, Einzelheiten in den Attributen. Wiederholen: Knopf **SMA-Lese-Probe starten**.
4. Danach liest 2.0 alle 30 Sekunden **SMA Ladestand**, **SMA Ladeleistung**, **SMA Entladeleistung** und **SMA
   AC-Leistung**.

Gut zu wissen:

- 2.0 öffnet je Abfrage eine Verbindung und schließt sie gleich wieder. Liest daneben noch etwas anderes per Modbus,
  sollte das gehen. Der SMA nimmt aber nur wenige Verbindungen zugleich an: Achte beim Testen darauf, ob deine anderen
  Modbus-Werte Lücken bekommen.
- Hinweise in der Probe (Attribut `hinweise`): `steuerung_nicht_verfuegbar` = der Wechselrichter nimmt keine
  Akku-Vorgaben von außen an. `rueckfall_bleibt` = eingestellt ist, dass er nach einer Vorgabe von außen den letzten
  Wert behält. Die Entladesperre aus dem Gerätetest fiel an einem echten Gerät mit dieser Einstellung trotzdem nach gut
  5 Minuten weg. `rueckfall_unbekannt` = ließ sich nicht lesen. `soc_weicht_ab` = Ladestand von SMA und byd_hvs liegen
  mehr als 10 Punkte auseinander. `geraetetyp_unbekannt` = kein Sunny Tripower Smart Energy aus der Liste.

**Teststufe 3 – nur beobachten:** 2.0 legt dazu **SMA Speicher-Steuermodus**, **SMA Netz-Ladeleistung** und **SMA
Netz-Entladeleistung** an. Sie schreiben nichts, solange 2.0 den SMA nicht [steuern
darf](#kostal-oder-sma-steuern-von-hand-test). Unter **Konfigurieren → Akku-Steuerung** eintragen (der Dialog schlägt
sie vor), Stufe „Nur beobachten“. Dann im Dashboard „BYD Akku“ → Reiter **Steuerung** die Helfer anlegen ([Helfer
anlegen](steuerung.md#1-helfer-anlegen)). Die Seite „Aktivität“ zeigt dann, was 2.0 schreiben würde, z. B. beim Laden
aus dem Netz „SMA: würde 41259 = 2289, 40793 = 500 W, 40795 = 500 W, … schreiben, alle 60 s neu“. So oft schreibt 2.0
auch, wenn es wirklich steuert. Den Sollwert (40151/40149) nutzt 2.0 nie. Die Karte zeigt dabei „Würde aus dem Netz auf
… laden“. Zum Schluss **Jetzt beenden** drücken, von selbst endet der Modus beim Beobachten nicht.

#### SMA-Gerätetest (Stufe 4, Test)

Hier schreibt 2.0 zum ersten Mal an den SMA, **nur auf Knopfdruck und nur, wenn du dabei bist**. Der Test prüft, ob der
Wechselrichter den Befehlen folgt, die „Nur beobachten“ bisher nur auf die Seite „Aktivität“ schreibt. Die
Akku-Steuerung bleibt dabei auf „Nur beobachten“. Der Test hat zwei Teile mit je einem Knopf. Hier steht Teil 1, danach
kommt [Teil 2](#sma-gerätetest-teil-2).

An einem echten Sunny Tripower Smart Energy 5.0 lief Teil 1 am 22.12.2026 ganz durch. Der Wechselrichter folgte in
sieben von acht Schritten; „Laden sperren“ war abends ohne Sonne nicht prüfbar. Der Akku lag dabei etwa 60 W neben dem
Befehl: 440 W bei „entladen 500 W“, 560 W bei „laden 500 W“. Der Rückfall kam nach gut 5 Minuten. „Entladen“ zählt
trotzdem noch nicht als gezeigt: Das Haus brauchte rund 2 kW, der Akku entlud also schon vorher, und eine bloße Grenze
von 500 W sähe genauso aus.

2.0 schreibt die Betriebsart (41259) und die Lade- und Entladegrenzen (40793–40801). Teil 1 erzwingt höchstens 500 W. Den
Sollwert (40149/40151), die Reserve und andere Einstellungen schreibt 2.0 nie. Die Schritte von Teil 1, je 2 Minuten:

| Schritt | 2.0 schreibt | folgt, wenn |
|---|---|---|
| Automatik mit offenen Grenzen | Automatik, Grenzen offen | der Akku mit mehr als 650 W lädt oder entlädt |
| Entladen sperren | Entladegrenze 0 W | der Akku nicht mehr entlädt |
| Laden sperren | Ladegrenze 0 W | der Akku nicht mehr lädt |
| Grenzen 500 W | beide Grenzen 500 W | der Akku höchstens mit rund 500 W lädt oder entlädt (350–650 W) |
| Netzladen 500 W | Betriebsart „laden“, 500 W | der Akku mit 250–800 W lädt |
| Entladen 500 W | Betriebsart „entladen“, 500 W | der Akku mit 250–800 W entlädt |
| Zurück auf Automatik | einmal Automatik, Grenzen offen | der Wechselrichter wieder selbst regelt |
| Rückfall ohne Schreiben | einmal Entladegrenze 0 W, dann nichts | der Akku von selbst wieder entlädt |

Der letzte Schritt zeigt, was bei einem Ausfall von Home Assistant passiert: Der Wechselrichter soll nach einigen Minuten
wieder selbst regeln. Das Protokoll nennt die gemessene Zeit. Bleibt die Sperre stehen, hebt 2.0 sie am Ende selbst auf.

Das Ergebnis „nicht prüfbar“ heißt: Der Akku hätte sich ohne Befehl genauso verhalten. „Entladen sperren“ zum Beispiel,
wenn er vorher gar nicht entlud. Am klarsten wird das Ergebnis bei einer gleichmäßigen Last um 1 kW, z. B. abends mit
einem Heizlüfter. „Netzladen“ und „Entladen“ laufen nur mit dem jeweiligen Häkchen. Beim Entladen geht ins Netz, was das
Haus nicht braucht. Für „Entladen“ ist wenig Verbrauch besser: Es zählt aus Teil 1 nur, wenn der Akku ohne Befehl lädt
oder mit höchstens 200 W entlädt, am besten tagsüber bei Sonne.

Vor dem Test:

1. Alles ausschalten, was selbst an den Wechselrichter schreibt: eigene Automationen, ein anderes Modbus-Programm und das
   prognosebasierte Laden im Sunny Home Manager. Sonst überschreiben sich beide.
2. **Konfigurieren → SMA-Gerätetest:** „Gerätetest erlauben“ und „Ich bin beim Test dabei …“ anhaken, bei Bedarf Netzladen
   und Entladen erlauben, speichern. 2.0 legt dann drei Knöpfe und den Sensor **SMA-Gerätetest** an.

Der Test:

1. Knopf **SMA-Lese-Probe starten**, warten bis „bestanden“.
2. Innerhalb von 10 Minuten Knopf **SMA-Gerätetest starten** (nur Admins). Er startet nur bei 30–80 % Ladestand und wenn der
   Wechselrichter Vorgaben von außen annimmt (31061). Sonst sagt eine Meldung, was fehlt.
3. Mit der Vorgabe dauert der Test höchstens rund 22 Minuten. Der Sensor zeigt den Schritt, die Attribute das Protokoll
   mit den gemessenen Leistungen, die Seite „Aktivität“ jeden Schritt.
4. **SMA-Gerätetest abbrechen** hört sofort auf. Danach schreibt 2.0 höchstens einmal „Automatik mit offenen Grenzen“
   und dann nichts mehr. Genauso, wenn der Ladestand unter 25 % oder über 85 % geht, der Wechselrichter einen Befehl
   ablehnt, zweimal hintereinander Akku-Leistung oder Ladestand fehlt, der Akku mit mehr als dem Doppelten des Befehls
   lädt oder entlädt oder HA neu lädt. Wirken schon die offenen Grenzen im ersten Schritt nicht, schreibt 2.0 gar nichts
   mehr. Der Wechselrichter sollte dann nach seiner Rückfallzeit wieder selbst regeln. Was danach gilt und wann du neu
   starten kannst, steht unter [Wenn ein Gerätetest abbricht](#wenn-ein-gerätetest-abbricht).
5. Nach dem Test zuerst [das Protokoll sichern](#ergebnisse-der-gerätetests). Dann das Häkchen „Gerätetest erlauben“ wieder
   herausnehmen und die eigenen Automationen einschalten. Machst du gleich mit Teil 2 weiter, dann erst nach diesem.

Bitte das Protokoll (Attribut `protokoll` des Sensors) melden. Eine Seriennummer liest 2.0 nicht.

#### SMA-Gerätetest Teil 2

Teil 2 prüft, ob der Wechselrichter auch mitten im Netzladen und Entladen von selbst wieder regelt, wenn 2.0 nichts mehr
schreibt, etwa weil Home Assistant ausfällt. Teil 1 zeigt das nur für „Entladen sperren“. Auf Wunsch lädt Teil 2 auch kurz
mit 1500 und 3000 W. Mach zuerst Teil 1, und bleib auch hier dabei.

Vorher unter **Konfigurieren → SMA-Gerätetest** einstellen, zusätzlich zu den beiden Häkchen von Teil 1:

| Feld | Für Teil 2 |
|---|---|
| **Netzladen ist bei mir erlaubt** | nötig, sonst startet Teil 2 nicht |
| **Netzladen mit 1500 und 3000 W ist bei mir erlaubt (nur Teil 2)** | freiwillig, sonst fallen diese zwei Schritte weg |
| **Entladen mit 500 W ist bei mir erlaubt, auch ins Netz** | freiwillig, sonst fällt der Schritt „Entladen“ weg |
| **Rückfallzeit des Wechselrichters** | Vorgabe 300 s. In zwei Schritten wartet 2.0 höchstens so lange plus 2 Minuten |
| **Dauer je Schritt** | mindestens 60 s, sonst startet Teil 2 nicht. Vorgabe 120 s, dafür gelten die Zeiten unten |

Der Test:

1. Abends ohne Sonne starten, bei 30–80 % Ladestand. Schalte einen gleichmäßigen Verbraucher mit mindestens 1 kW ein, z. B.
   einen Heizlüfter, und lass ihn bis zum Schluss an.
2. Knopf **SMA-Lese-Probe starten**, warten bis „bestanden“. Auch gleich nach Teil 1: Die Probe gilt nur 10 Minuten.
3. Knopf **SMA-Gerätetest Teil 2 starten** (nur Admins). Es gelten dieselben Bedingungen wie für Teil 1. 2.0 misst
   zuerst 30 Sekunden. Entlädt der Akku dabei mit weniger als 800 W, endet Teil 2, ohne etwas zu schreiben. Den Grund
   nennt die Seite „Aktivität“. Stand der Akku in Teil 1 schon mit offenen Grenzen still, oder lief er dabei höchstens
   mit 500 W, startet Teil 2 nicht: Er ließe den Akku am Ende so zurück.
4. Danach auch dieses Protokoll sichern und melden, das Häkchen herausnehmen und die eigenen Automationen einschalten.

Die Schritte, mit den Vorgaben zusammen höchstens rund 27 Minuten:

| Schritt | 2.0 schreibt | Dauer | zeigt |
|---|---|---|---|
| Netzladen 500 W | Betriebsart „laden“, 500 W | 1 Minute | ob der Akku lädt |
| Entladen sperren direkt nach dem Laden | Automatik, Entladegrenze 0 W | 2 Minuten | ob der Akku dann stillsteht |
| Netzladen 500 W, dann nicht mehr schreiben | Betriebsart „laden“, 500 W, dann nichts | 1 Minute, dann höchstens 7 | ob und wann das Laden von selbst endet |
| Entladen 500 W, dann nicht mehr schreiben | Betriebsart „entladen“, 500 W, dann nichts | 1 Minute, dann höchstens 7 | ob und wann das Entladen mit 500 W von selbst endet |
| Netzladen 1500 W | Betriebsart „laden“, 1500 W | 1½ Minuten | ob der Akku mit so viel lädt |
| Netzladen 3000 W | Betriebsart „laden“, 3000 W | 1½ Minuten | ob der Akku mit so viel lädt |
| Automatik mit offenen Grenzen | einmal Automatik, Grenzen offen | 2 Minuten | ob der Wechselrichter wieder selbst regelt, und ob die Leistung dabei kurz hochschnellt |

- Regelt der Wechselrichter ohne Schreiben nicht erkennbar wieder selbst, schreibt 2.0 nach höchstens 7 Minuten einmal
  „Automatik mit offenen Grenzen“ und misst noch 1 Minute. Lud der Akku bis dahin weiter, fallen 1500 und 3000 W weg.
- „Entladen 500 W“ steht hier im Protokoll als „nicht prüfbar“, auch wenn alles klappt: Der Akku entlud ja schon vorher, und
  eine bloße Grenze von 500 W sähe genauso aus. Wichtig ist bei diesem Schritt, wann der Akku wieder frei entlädt.
- 1500 W kommen nur dran, wenn der Akku mit 500 W geladen hat, 3000 W nur, wenn er auch mit 1500 W geladen hat.
- „Netzladen“ zählt nur, wenn der Wechselrichter dabei mindestens die halbe Leistung aus dem Netz holt. Sonst war es wohl
  die Sonne, und im Protokoll steht „nicht prüfbar“. Folgt er 1500 W nicht, gelten auch die 500 W davor nachträglich als
  „nicht prüfbar“.
- 2.0 schreibt dieselben Register wie in Teil 1. Mehr als 500 W erzwingt es nur beim Laden und nur in den zwei Schritten mit
  1500 und 3000 W. Dieser Strom kommt aus dem Netz, dazu der Verbrauch im Haus.

**SMA-Gerätetest abbrechen** hört auch bei Teil 2 sofort auf. Danach schreibt 2.0 höchstens einmal „Automatik mit
offenen Grenzen“ und dann nichts mehr. Von selbst bricht Teil 2 aus denselben Gründen ab wie Teil 1. Nur die Grenze für
die Leistung ist anders: Hier darf der Akku nicht zweimal hintereinander über 500 W mehr laden oder entladen, als zu
erwarten ist. Was danach gilt, steht unter [Wenn ein Gerätetest abbricht](#wenn-ein-gerätetest-abbricht).

### Kostal Plenticore

1. Im Web-Portal des Wechselrichters „Modbus / SunSpec (TCP)“ einschalten. Port 1502, Gerätenummer (Unit-ID) meist 71.
2. **Geräte & Dienste → BYD HVS/HVM Manager → Konfigurieren → Wechselrichter** → „Kostal Plenticore (Test)“,
   Adresse eintragen, speichern. Steht bei Port noch 502 oder bei der Gerätenummer noch 3, nimmt 2.0 selbst 1502 bzw. 71.
3. 2.0 lädt neu und macht eine Lese-Probe. Sie dauert rund 20 Sekunden, weil 2.0 zwischen zwei Abfragen 1 Sekunde
   wartet (so empfiehlt es Kostal). Das Ergebnis steht im Sensor **Kostal-Lese-Probe**. Wiederholen: Knopf
   **Kostal-Lese-Probe starten**.
4. Danach liest 2.0 alle 30 Sekunden **Kostal Ladestand**, **Kostal Akkuleistung** (minus = laden, plus = entladen),
   **Kostal Leistung am Zähler** (das Vorzeichen hängt davon ab, wo der Zähler sitzt) und **Kostal AC-Leistung**.

Gut zu wissen:

- Fragt schon ein anderes Programm den Kostal per Modbus ab (z. B. evcc), kann sich das stören. Achte beim Testen
  darauf, ob dort Werte fehlen. 2.0 öffnet je Abfrage eine Verbindung und schließt sie gleich wieder.
- „Bestanden“ hängt nur an Ladestand und Akkuleistung. Die übrigen Werte stehen zusätzlich in den Attributen, dazu
  Modell, Firmware und die Byte-Reihenfolge (`CDAB` ab Werk oder `ABCD`). Eine Seriennummer liest 2.0 nicht.
- **Kostal Leistung am Zähler** und **Kostal AC-Leistung** zeigt 2.0 erst, wenn die Probe die Byte-Reihenfolge bestätigt
  hat (der Ladestand mit Kommastelle passt zum ganzen). Sonst bleiben sie leer, statt falsche Zahlen zu zeigen.
- Hinweise in der Probe (Attribut `hinweise`): `steuerung_nicht_modbus` = die externe Batteriesteuerung steht nicht auf
  „Modbus“. Zum Steuern braucht es diese Einstellung, meist mit dem Installateur-Zugang. `steuerung_unbekannt`
  = ließ sich nicht lesen (ältere Firmware; ein Plenticore der ersten Generation mit UI 01.30.12092 liest es).
  `byte_reihenfolge` = der Ladestand mit Kommastelle passt nicht zum ganzen Ladestand, die Byte-Reihenfolge stimmt
  vermutlich nicht. Zähler- und AC-Leistung bleiben dann leer. Bitte melden.
  `soc_weicht_ab` = Ladestand von Kostal und byd_hvs liegen mehr als 10 Punkte auseinander.

#### Akku-Steuerung nur beobachten (Test)

Mit Kostal kann die [Akku-Steuerung](steuerung.md) schon mitlaufen, **ohne etwas zu schreiben**. Auf der Seite
„Aktivität“ siehst du, was 2.0 an den Wechselrichter schicken würde.

1. 2.0 legt dafür drei Entitäten an, die nichts schreiben: **Kostal Speicher-Steuermodus**, **Kostal
   Netz-Ladeleistung** und **Kostal Netz-Entladeleistung** (im Namen steht „Test, schreibt nichts“).
2. **Konfigurieren → Akku-Steuerung:** Die drei Felder sind damit schon ausgefüllt. Stufe **Nur beobachten**,
   speichern. „Aktiv“ nimmt der Dialog erst an, wenn 2.0 den Kostal
   [steuern darf](#kostal-oder-sma-steuern-von-hand-test). Dann schreiben die drei Entitäten auch. Der Zusatz im Namen
   fällt schon weg, sobald du dort die Häkchen setzt.
3. Dashboard „BYD Akku“ → Reiter **Steuerung** → die Helfer anlegen, wie unter
   [Helfer anlegen](steuerung.md#1-helfer-anlegen).
4. Startest du z. B. **Laden aus Netz**, steht auf der Seite „Aktivität“ etwa „Kostal: würde 1034 = −500 W, 1038 = 5200
   W, 1040 = 5200 W schreiben, alle 15 s neu“. 1034 ist der Befehl. 1038 und 1040 sind die Lade- und Entladegrenze, hier
   ganz offen: Beim Steuern schreibt 2.0 sie immer mit. Am Wechselrichter ändert sich beim Beobachten nichts. Die Zeile
   hängt am Helfer **Akku Modus**, nicht am Gerät „BYD HVS/HVM Manager“: in der Aktivität ohne Filter oder beim Helfer
   nachsehen. Die Karte zeigt „Würde aus dem Netz auf … laden“.
5. Zum Schluss **Jetzt beenden** drücken. Von selbst endet der Modus beim Beobachten nicht.

Lass die anderen Funktionen der Steuerung auf „Nur beobachten“. Einzige Ausnahme ist das Vollladen: Es darf
[dich erinnern](#andere-wechselrichter-test). Steht die externe Batteriesteuerung am Kostal nicht auf
„Modbus“, sagt die Seite „Aktivität“ dazu, dass der Wechselrichter den Befehl ignorieren würde.

#### Kostal-Gerätetest (Stufe 4, Test)

Hier schreibt 2.0 zum ersten Mal an den Kostal, **nur auf Knopfdruck und nur, wenn du dabei bist**. Der Test prüft,
ob der Kostal den Befehlen folgt. Die Akku-Steuerung bleibt dabei auf „Nur beobachten“. Der Test hat zwei Teile mit je
einem Knopf. Hier steht Teil 1, danach kommt [Teil 2](#kostal-gerätetest-teil-2).

Was 2.0 schreibt: nur die Register 1034 (Sollwert Akku-Leistung, in Teil 1 höchstens 500 W), 1038 und 1040 (Lade- und
Entladegrenze). Nie den Mindest-Ladestand (1042), nie Einstellungen. Die Schritte von Teil 1, je 2 Minuten:

| Schritt | 2.0 schreibt | folgt, wenn |
|---|---|---|
| Laden sperren | Ladegrenze 0 W | der Akku nicht mehr lädt |
| Entladen sperren | Entladegrenze 0 W | der Akku nicht mehr entlädt |
| Grenzen 500 W | beide Grenzen 500 W | der Akku mit rund 500 W lädt oder entlädt (475–650 W) |
| Netzladen 500 W | Sollwert −500 W | der Akku mit 250–800 W lädt |
| Entladen 500 W | Sollwert +500 W | der Akku mit 250–800 W entlädt |
| Zurück auf automatisch | nichts mehr. Kamen davor nur Sperren und Grenzen dran, einmal die Grenzen von vorher | der Kostal nach seiner Wartezeit wieder selbst regelt |

Lädt der Akku vor „Laden sperren“ gar nicht, heißt das Ergebnis „nicht prüfbar“ (beim Entladen genauso). Lag die
Akkuleistung vor dem Test schon nahe an 500 W (200–800 W laden bzw. entladen), sind „Netzladen“ bzw. „Entladen“ nicht
prüfbar: Befolgen sähe dann aus wie Nichtstun. Nachts entlädt der Akku mit der Hauslast. Am klarsten wird das Ergebnis
bei einer gleichmäßigen Last um 1 kW, z. B. einem Heizlüfter. Ziehen während des Tests Wolken durch, wird ein Schritt
ebenfalls „nicht prüfbar“: „Laden sperren“ zum Beispiel, wenn der Akku nach dem Freigeben auch nicht lädt.

Ohne das Häkchen „Netzladen ist bei mir erlaubt“ lässt 2.0 den Schritt „Netzladen“ aus. Abends zählt dann auch „Entladen“
aus Teil 1 nicht: Der Akku entlud schon im Schritt davor („Grenzen“) mit 500 W.

Vor dem Test:

1. Am Kostal die Batteriesteuerung auf **„Extern über Protokoll (Modbus TCP)“** stellen. Das geht meist nur mit dem
   Installateur-Zugang im Web-Portal. Dort steht auch die **Wartezeit** (Timeout) der externen Steuerung: So lange nach
   dem letzten Befehl regelt der Kostal wieder selbst. Sie steht in den Batterie-Einstellungen direkt unter
   „Batteriesteuerung“ und heißt **„Timeout ext. Batteriesteuerung [s]“**. Das Feld erscheint erst, wenn „Extern über
   Protokoll (Modbus TCP)“ gewählt ist (so am Plenticore G1 mit Oberfläche 01.30, dort z. B. 180 s). In der englischen
   Oberfläche heißt es etwa „Timeout of ext. battery control“. **Nicht** die Wartezeit unter „Netz- und Anlagenschutz →
   Anfahrbedingungen“ nehmen: Die gilt nach einem Netzfehler. 2.0 braucht mindestens 30 Sekunden, weil es alle 10
   Sekunden neu schreibt, für Teil 2 und zum [Steuern](#kostal-oder-sma-steuern-von-hand-test) mindestens 60. **Wieder
   auf „Intern“ stellen:** erst, wenn nach dem Ende des Tests (auch nach einem Abbruch) oder des Steuerns die Wartezeit
   und eine Minute dazu vorbei sind. Nach dem Gerätetest nennt die Seite „Aktivität“ die Uhrzeit. Sonst bleiben
   vielleicht beide Grenzen (1038, 1040) für „Extern“ auf 0 stehen, und der Akku lädt und entlädt dort nicht mehr. Das
   kam einmal vor, die Ursache ist noch nicht sicher. Was dann hilft, steht unter [Grenzen nach dem
   Kostal-Gerätetest](#grenzen-nach-dem-kostal-gerätetest).
2. Nichts anderes darf gleichzeitig den Akku steuern (evcc, ein anderes Modbus-Programm, Änderungen über die
   Kostal-Integration).
3. **Konfigurieren → Kostal-Gerätetest:** „Gerätetest erlauben“ und „Ich bin beim Test dabei …“ anhaken, die Version der
   Oberfläche (UI, z. B. 01.30.12092) und die Wartezeit aus dem Web-Portal eintragen, speichern. 2.0 legt dann vier Knöpfe
   und den Sensor **Kostal-Gerätetest** an.

Der Test:

1. Knopf **Kostal-Lese-Probe starten**, warten bis „bestanden“.
2. Innerhalb von 10 Minuten Knopf **Kostal-Gerätetest starten** (nur Admins). Er startet nur bei 30–80 % Ladestand und
   mindestens 5 Punkte über dem Mindest-Ladestand (1042), mit bestätigter Byte-Reihenfolge und wenn die
   Batteriesteuerung auf Modbus steht. Lade- und Entladegrenze (1038, 1040) müssen über 500 W liegen: Steht dort
   weniger, begrenzt sie vielleicht gerade ein anderes Programm. Wenn nicht, hilft der Knopf
   [Kostal-Grenzen zurückstellen](#grenzen-nach-dem-kostal-gerätetest). Sonst sagt eine Meldung, was fehlt. Liegt der
   Mindest-Ladestand über 75 %, startet der Test nie. Stell ihn dann im Web-Portal für den Test tiefer und danach wieder
   zurück, am besten deutlich unter 70 %: Sonst bleibt für den Schritt „Entladen“ und für Teil 2 kein Platz.
3. Der Test dauert mit der Vorgabe rund 12 Minuten plus die Wartezeit (mit 180 s etwa 15 Minuten). Der Sensor zeigt den
   Schritt, die Attribute das Protokoll mit den gemessenen Leistungen, die Seite „Aktivität“ jeden Schritt.
4. **Kostal-Gerätetest abbrechen** hört sofort auf zu schreiben. Danach schreibt 2.0 genau einmal 1034 = 0 und die
   Grenzen von vorher und dann nichts mehr. Genauso, wenn der Ladestand unter 25 % oder über 85 % geht, der Kostal
   einen Befehl ablehnt, zweimal hintereinander keine Messwerte kommen, beim Zurücklesen des Sollwerts (1034) etwas
   anderes steht oder HA neu lädt. Zeigen 1038/1040 beim Zurücklesen etwas anderes, steht das im Protokoll
   (`zurueck_abweichend`), und der Test läuft weiter. Was nach einem Abbruch gilt und wann du neu starten kannst, steht
   unter [Wenn ein Gerätetest abbricht](#wenn-ein-gerätetest-abbricht).
5. Nach dem Test zuerst [das Protokoll sichern](#ergebnisse-der-gerätetests) und warten, bis auf der Seite „Aktivität“
   steht, ob die [Grenzen wieder offen sind](#grenzen-nach-dem-kostal-gerätetest). Dann das Häkchen „Gerätetest
   erlauben“ wieder herausnehmen, damit verschwinden Knöpfe und Sensor. Machst du gleich mit Teil 2 weiter, dann erst
   nach diesem.

Bitte das Protokoll (Attribut `protokoll` des Sensors) melden. Eine Seriennummer liest 2.0 auch hier nicht.

#### Kostal-Gerätetest Teil 2

Teil 2 prüft, was beim Wechsel von einem Befehl zum nächsten geschieht: Gilt der alte Sollwert weiter, wenn gleich nach dem
Netzladen eine Entladesperre kommt? Steht der Akku bei Sollwert 0 still? Wann regelt der Kostal danach wieder selbst? Auf
Wunsch lädt Teil 2 auch kurz mit 1500 und 3000 W. Mach zuerst Teil 1, und bleib auch hier dabei.

Vorher unter **Konfigurieren → Kostal-Gerätetest** einstellen, zusätzlich zu den beiden Häkchen und der Wartezeit von Teil 1:

| Feld | Für Teil 2 |
|---|---|
| **Version der Oberfläche (UI) aus dem Web-Portal** | nötig, sonst startet Teil 2 nicht |
| **Netzladen ist bei mir erlaubt** | nötig, sonst startet Teil 2 nicht |
| **Netzladen mit 1500 und 3000 W ist bei mir erlaubt (nur Teil 2)** | freiwillig, sonst fallen diese zwei Schritte weg |
| **Wartezeit der externen Steuerung** | mindestens 60 s, sonst startet Teil 2 nicht. Im Web-Portal und im Dialog muss derselbe Wert stehen |
| **Dauer je Schritt** | mindestens 60 s, sonst startet Teil 2 nicht. Vorgabe 120 s, dafür gelten die Zeiten unten |

Der Test:

1. Abends ohne Sonne starten, bei 30–80 % Ladestand und mindestens 10 Punkte über dem Mindest-Ladestand (1042). Wie viel
   Prozent das bei dir sind, steht nach der Lese-Probe im Dialog. Schalte einen gleichmäßigen Verbraucher mit mindestens
   1 kW ein, z. B. einen Heizlüfter, und lass ihn bis zum Schluss an. Liegt der Mindest-Ladestand bei 70 % oder darüber, bleibt
   dafür kein Platz: Stell ihn im Web-Portal für den Test tiefer und danach wieder zurück.
2. Knopf **Kostal-Lese-Probe starten**, warten bis „bestanden“. Auch gleich nach Teil 1: Die Probe gilt nur 10 Minuten.
3. Knopf **Kostal-Gerätetest Teil 2 starten** (nur Admins). Sonst gelten dieselben Bedingungen wie für Teil 1. 2.0 misst
   zuerst 30 Sekunden. Entlädt der Akku dabei mit weniger als 800 W, endet Teil 2, ohne etwas zu schreiben. Den Grund
   nennt die Seite „Aktivität“.
4. Danach auch dieses Protokoll sichern und melden, warten, bis auf der Seite „Aktivität“ steht, ob die
   [Grenzen wieder offen sind](#grenzen-nach-dem-kostal-gerätetest), dann das Häkchen herausnehmen.

Die Schritte, mit den Vorgaben und 180 s Wartezeit zusammen höchstens rund 40 Minuten, das Warten am Schluss mitgezählt:

| Schritt | 2.0 schreibt | Dauer | zeigt |
|---|---|---|---|
| Netzladen 500 W | Sollwert −500 W | 2 Minuten | ob der Akku lädt |
| Entladen sperren direkt nach dem Laden | Entladegrenze 0 W, keinen Sollwert mehr | Wartezeit + 1 Minute | ob der alte Sollwert weiter gilt |
| Halten mit Sollwert 0 W | Sollwert 0 W | 2 Minuten | ob der Akku stillsteht |
| Nach dem Halten loslassen | nichts | höchstens Wartezeit + 1 Minute, manchmal bis zu 2 Minuten länger | wann der Kostal wieder selbst regelt |
| Entladegrenze 500 W nach dem Halten | Entladegrenze 500 W | 2 Minuten | ob die Grenze wirkt oder der alte Sollwert zurückkommt |
| Netzladen 1500 W | Sollwert −1500 W | 2 Minuten | ob der Akku mit so viel lädt |
| Netzladen 3000 W | Sollwert −3000 W | 2 Minuten | ob der Akku mit so viel lädt |
| Entladen 500 W | Sollwert +500 W | 2 Minuten | ob der Akku mit rund 500 W entlädt |
| Rückgabe nach dem Entladen | nichts | höchstens Wartezeit + 1 Minute, manchmal bis zu 2 Minuten länger | wann der Kostal wieder selbst regelt |
| Entladen sperren | Entladegrenze 0 W | 2 Minuten | ob die Sperre wirkt |
| Grenzen wieder öffnen | einmal die Grenzen von vorher | höchstens Wartezeit + 1 Minute | ob der Akku dann wieder entlädt (Gegenprobe zur Sperre) |

- Manche Schritte bauen auf einem früheren auf. Hat der nicht geklappt, schreibt 2.0 dort nichts, und im Protokoll steht
  „übersprungen“ oder „nicht prüfbar“.
- 1500 W kommen nur dran, wenn der Akku mit 500 W geladen hat, 3000 W nur, wenn er auch mit 1500 W geladen hat. Die höchste
  Ladeleistung des Kostal (1038) muss dafür reichen. Beide fallen auch weg, wenn der Akku nach dem Loslassen die ganze Zeit
  stillstand: Risse dann die Verbindung ab, lüde er vielleicht ohne Ende weiter.
- „Entladen 500 W“ steht nur bei 450–550 W als „folgt“ im Protokoll. Etwas daneben kann es auch der Verbrauch im Haus gewesen
  sein, dann heißt es „nicht prüfbar“.
- 2.0 schreibt dieselben Register wie in Teil 1. Mehr als 500 W verlangt es nur beim Laden und nur in den zwei Schritten mit
  1500 und 3000 W. Dieser Strom kommt aus dem Netz, dazu der Verbrauch im Haus.
- **Etwas länger warten:** Gilt der letzte Befehl nach dem Loslassen oder nach der Rückgabe schon nicht mehr, regelt der Akku
  aber noch nicht wieder selbst, wartet 2.0 dort bis zu 2 Minuten länger.
- Regelt der Kostal nach „Entladen 500 W“ nicht erkennbar wieder selbst, schreibt 2.0 am Schluss einmal 1034 = 0 und die
  Grenzen von vorher.
- **Warten am Schluss:** Hat 2.0 so zurückgestellt, oder kam in den letzten beiden Schritten ein alter Sollwert zurück,
  schreibt 2.0 nichts mehr, wartet die Wartezeit plus 1 Minute und sieht nach, ob der Akku wieder selbst regelt. Erst
  dann ist der Test fertig. Regelt er nicht, sagt die Seite „Aktivität“, was zu tun ist: mindestens 1 kW Verbrauch
  einschalten. Entlädt der Akku auch dann nicht, stell die Batteriesteuerung am Wechselrichter von Hand zurück.

**Kostal-Gerätetest abbrechen** hört auch bei Teil 2 sofort auf zu schreiben. Danach schreibt 2.0 höchstens einmal
1034 = 0 und die Grenzen von vorher und dann nichts mehr. Von selbst bricht Teil 2 aus denselben Gründen ab wie Teil 1. Dazu
kommen drei:

- Der Ladestand liegt weniger als 5 Punkte über dem Mindest-Ladestand.
- Der Akku lädt oder entlädt zweimal hintereinander mit über 500 W mehr, als zu erwarten ist.
- Im Sollwert (1034) steht zweimal hintereinander ein Wert, der nicht von 2.0 ist. Dann steuert ein anderes Programm mit,
  z. B. evcc: Schalte es für den Test aus.

#### Grenzen nach dem Kostal-Gerätetest

Der Kostal hat zwei Grenzen: 1038 fürs Laden und 1040 fürs Entladen. Stehen sie auf „Extern über Protokoll (Modbus TCP)“ bei 0,
lädt und entlädt der Akku dort nicht. Auf „Intern“ sieht dabei alles normal aus. Darum kümmert sich 2.0 nach jedem Test, der
etwas geschrieben hat, auch nach einem Abbruch:

1. **Uhrzeit auf der Seite „Aktivität“:** Dort steht „Stell den Kostal erst ab … Uhr wieder auf intern“. Das ist die
   Wartezeit plus 1 Minute. Fehlt der Satz, ist diese Zeit schon vorbei.
2. **Nachsehen:** Danach liest 2.0 die beiden Grenzen einmal und schreibt das Ergebnis auf die Seite „Aktivität“ und in
   den Sensor (Attribut `grenzen`). Antwortet der Kostal nicht, versucht es das bis zu dreimal. Geschrieben wird dabei
   nichts.

| Auf der Seite „Aktivität“ steht | Zu tun |
|---|---|
| „beide sind wieder offen“ | nichts. Du darfst den Kostal wieder auf „Intern“ stellen |
| „Das ist zu wenig“ | den Kostal auf „Extern“ lassen und den Knopf **Kostal-Grenzen zurückstellen** drücken |
| „Grenzen nicht geprüft“ | der Grund steht dabei, meist steht der Kostal schon auf „Intern“. Lädt oder entlädt der Akku später auf „Extern“ nicht, den Knopf drücken |

**Knopf „Kostal-Grenzen zurückstellen“** (nur Admins, nur mit dem Häkchen „Gerätetest erlauben“): Er schreibt genau einmal
1034 = 0 und in beide Grenzen die Werte, die vor dem letzten Test dort standen. Der Akku steht dann still, bis die Wartezeit um
ist. Danach sieht 2.0 wieder nach. An einem echten Kostal (Plenticore plus, G1) wurde der Knopf bisher
einmal gedrückt und hat gewirkt.

Der Knopf schreibt nichts und nennt den Grund, wenn

- gerade ein Test läuft, 2.0 den Kostal steuert oder der letzte Befehl noch gilt,
- der Kostal nicht antwortet oder nicht auf „Extern über Protokoll (Modbus TCP)“ steht,
- beide Grenzen schon offen sind,
- 2.0 die Werte von vorher nicht kennt, weil hier noch kein Test zu Ende lief.

Startet Home Assistant während der Wartezeit neu, fällt das Nachsehen aus. Den Knopf kannst du trotzdem drücken. Hilft er nicht,
stell den Kostal auf „Intern“ und melde es bitte.

### Wenn ein Gerätetest abbricht

Das gilt für SMA und Kostal und für beide Teile.

- **Abbrechen wirkt sofort**, auch wenn 2.0 gleich nach dem Knopfdruck erst liest. Dann startet der Test gar nicht.
- **Kam das Zurückstellen an**, steht auf der Seite „Aktivität“, was 2.0 zuletzt geschrieben hat. Beim Kostal gilt dann
  Sollwert 0: Der Akku kann stillstehen, bis die Wartezeit um ist. Danach sollte der Kostal wieder selbst regeln. Tut er
  das nicht, stell die Batteriesteuerung am Wechselrichter von Hand zurück. Der Hinweis dazu fehlt auf der Seite
  „Aktivität“ nur, wenn gemessen ist, dass dein Kostal auch bei Sollwert 0 selbst regelt. Beim SMA steht einer der
  Hinweise aus der Tabelle auch hier, wenn der Akku in Teil 1 schon nach „Zurück auf Automatik“ beim letzten Befehl
  blieb.
- **Kam es nicht an**, zum Beispiel weil die Verbindung weg war, gilt am Wechselrichter vielleicht noch der letzte
  Befehl. Beim SMA schreibt 2.0 mit Absicht nichts mehr, wenn die offenen Grenzen wie eine Sperre wirken. Dann sagt die
  Seite „Aktivität“ am Ende der Zeile, was zu tun ist:

| Auf der Seite „Aktivität“ steht | Zu tun |
|---|---|
| „fällt … von selbst zurück, das ist gemessen“ | nur abwarten |
| „sollte … von selbst zurückfallen, gemessen ist das nicht“ | nach der genannten Zeit nachsehen, ob der Akku wieder selbst regelt. Sonst am Wechselrichter von Hand zurückstellen |
| „fällt nicht von selbst zurück“ | gleich am Wechselrichter von Hand zurückstellen: beim Kostal die Batteriesteuerung, beim SMA die Betriebsart des Akkus |

Das Wort „gemessen“ steht dort nur, wenn der Gerätetest es gezeigt hat: beim Kostal für Laden und Entladen gemeinsam,
denn beide nutzen dasselbe Register. Beim SMA zählt es einzeln für Laden, für Entladen und für die Sperren und Grenzen.

Dort steht auch dann „fällt nicht von selbst zurück“, wenn der Akku nach dem letzten Schreiben länger beim Befehl blieb,
als der Gerätetest je gemessen hat und als im Dialog steht. Beim Kostal gilt das auch, wenn das Zurückstellen ankam.

- **Endet ein Test ohne Abbruch**, und der Akku läuft trotzdem noch wie im letzten Schritt, steht derselbe Hinweis auf
  der Seite „Aktivität“. Beim Kostal steht dort auch, wenn sich am Ende nicht prüfen ließ, ob er wieder selbst regelt.

**Neu starten:** Solange noch ein alter Befehl gelten könnte, würde ein neuer Test nur den messen. Darum nimmt 2.0 den Start
erst nach einer Wartezeit an. Drückst du früher, nennt die Meldung die Uhrzeit.

- **Wie lange:** beim Kostal die Wartezeit aus dem Dialog, beim SMA die Rückfallzeit, jeweils plus 1 Minute. Hat der
  Gerätetest an deinem Gerät eine längere Zeit gemessen, zählt die.
- **Kostal:** nach jedem Abbruch, bei dem der Test schon etwas geschrieben hatte. Auch wenn das Zurückstellen ankam, denn so
  lange kann der Akku stillstehen. Gleich geht es, wenn gemessen ist, dass dein Kostal auch bei Sollwert 0 selbst regelt.
- **SMA:** wenn das Zurückstellen nicht ankam oder der Akku in Teil 1 schon nach „Zurück auf Automatik“ beim letzten Befehl
  blieb. Nach einem Abbruch im ersten Schritt auch dann, wenn noch nie gemessen wurde, dass der Akku bei „Automatik offen“
  frei lädt oder entlädt.
- **Beide:** auch wenn der Akku am Ende des Tests noch so lief wie im letzten Schritt.
- **Nicht warten** musst du, wenn der Wechselrichter jeden Wert abgelehnt hat. Dann gilt auch keiner.
- **Fällt er nicht von selbst zurück**, hilft Warten allein nicht: Stell ihn zuerst von Hand zurück. Starten kannst du dann
  ab der Uhrzeit aus der Meldung.
- **Home Assistant mitten im Gerätetest neu gestartet?** Dann weiß 2.0 nichts mehr von dem alten Befehl. Warte selbst
  mindestens fünf Minuten, bevor du wieder startest. Ist die Zeit aus dem Dialog plus 1 Minute länger, dann so lange.

### Ergebnisse der Gerätetests

Das gilt für SMA und Kostal und für beide Teile.

- **Das bleibt:** 2.0 merkt sich, welchen Befehlen dein Wechselrichter folgt, wann er danach wieder selbst regelt und was
  beim Wechsel zwischen zwei Befehlen geschah. Das übersteht einen Neustart. Auch nach einem Abbruch bleibt, was bis dahin
  gemessen ist. Es steht im Attribut `ergebnisse` des Sensors und in der Diagnose.
- **Allein schaltet es nichts frei:** Steuern darf 2.0 erst, wenn du es
  [mit den Häkchen erlaubst](#kostal-oder-sma-steuern-von-hand-test).
- **Strenger als das Protokoll:** Gespeichert wird „folgt“ nur, wenn Sonne oder Verbrauch das Ergebnis nicht genauso
  erklären. Lief der Akku zum Beispiel schon vor dem Befehl so, oder änderte er sich erst lange danach, zählt es nicht.
  Darum kann im Protokoll von Teil 1 „folgt“ stehen und in `ergebnisse` „nicht prüfbar“. Den Grund nennt dort `grund`.
- **Grund `anderer_befehl`:** Zeigt Teil 1 bei einem Befehl „folgt nicht“, zählt aus demselben Lauf kein „folgt“ bei
  „Netzladen“ und „Entladen“. Vielleicht lag nur der Verbrauch oder die Sonne gerade bei 500 W. Mach dann Teil 2, er misst
  genauer. Nur „Entladen“ beim SMA zeigt Teil 2 nie: Wiederhole dafür Teil 1 bei gleichmäßiger Sonne. Folgt der SMA nur dem
  Netzladen nicht, nimm vorher das Häkchen „Netzladen ist bei mir erlaubt“ heraus.
- **Nimm 120 s je Schritt:** Bei 30 s bleiben „Grenzen 500 W“, „Netzladen 500 W“ und „Entladen 500 W“ aus Teil 1 in
  `ergebnisse` immer „nicht prüfbar“. Nur „Netzladen“ beim SMA geht auch dann. Unter 60 s zählt ein „folgt nicht“ bei diesen
  drei Schritten und bei den beiden Sperren nicht.
- **Noch einmal testen:** Ein neues Ergebnis ersetzt das alte, mit drei Ausnahmen:
  - Die Ergebnisse „nicht prüfbar“ und „übersprungen“ löschen kein früheres „folgt“ oder „folgt nicht“.
  - Ein „folgt“ oder „fällt zurück“ aus Teil 1 löscht kein „folgt nicht“ und kein „fällt nicht zurück“ aus Teil 2, denn
    Teil 2 misst genauer. Wiederhole dafür Teil 2. Das bleibt so, auch wenn Teil 1 dazwischen dasselbe gemessen hat. Nur
    beim „Entladen“ des SMA zählt ein neues „folgt“ aus Teil 1 trotzdem: Teil 2 kann es dort nie bestätigen.
  - Eine gemessene Rückfallzeit bleibt, wenn ein späterer Lauf nur sieht, dass der Wechselrichter zurückfällt, aber nicht,
    wann.
- **So verfällt es:** nicht mit der Zeit. Haben sich Modell, Firmware, Adresse, Port oder Gerätenummer geändert, löscht 2.0
  die Ergebnisse bei der nächsten bestandenen Lese-Probe. Beim Kostal gilt das auch für die UI-Version im Dialog. Dann ist
  der Test noch einmal nötig. Darf 2.0 steuern, merkt es
  [eine neue Firmware von selbst](#kostal-oder-sma-steuern-von-hand-test). Löschst du die Integration, sind die Ergebnisse
  auch weg.
- **Nicht gespeichert:** Fehlt Modell, Firmware oder beim Kostal die UI-Version, sagt die Seite „Aktivität“ „Ergebnis
  nicht gespeichert“ und was fehlt.
- **Das Protokoll bleibt nicht:** Es ist weg, sobald du einen neuen Test startest, 2.0 neu lädt oder du „Gerätetest
  erlauben“ herausnimmst. Kopiere vorher das Attribut `protokoll`, oder lade die Diagnose herunter (**Geräte & Dienste →
  BYD HVS/HVM Manager → ⋮ → Diagnosedaten herunterladen**). Auf der Seite „Aktivität“ steht der Ablauf weiter.

### Kostal oder SMA steuern (von Hand, Test)

Hat der Gerätetest gezeigt, dass dein Wechselrichter folgt, darf 2.0 ihn **auf deinen Befehl** steuern: aus dem Netz
laden, ins Netz entladen, Entladen sperren, Laden sperren. Ohne die Häkchen unten ändert sich nichts.

**Bisher ist das fast nur an nachgebauten Geräten ausprobiert.** An zwei echten SMA hat es gewirkt: An einem lief kurz
das Netzladen, am anderen rund 20 Minuten lang Laden aus dem Netz, Entladen und „Entladen sperren“. An einem echten
Kostal lief noch nichts. Bleib beim ersten Mal dabei.

**Melde dich bitte vorher im Photovoltaikforum oder auf GitHub,** bevor du die ersten beiden Häkchen setzt.

**Voraussetzungen:**

- **Der richtige Wechselrichter:** ein Kostal Plenticore plus der ersten Generation (G1) oder ein SMA Sunny Tripower
  Smart Energy (STP5.0 bis STP10.0-3SE-40).
- **Teil 1 und Teil 2 des Gerätetests** haben an genau diesem Gerät gezeigt, dass er folgt und danach wieder selbst
  regelt (SMA: [Teil 1](#sma-gerätetest-stufe-4-test), [Teil 2](#sma-gerätetest-teil-2); Kostal:
  [Teil 1](#kostal-gerätetest-stufe-4-test), [Teil 2](#kostal-gerätetest-teil-2)). Beim SMA darf das höchstens
  7 Minuten dauern. 2.0 prüft das für jeden Befehl einzeln.
- **Kostal:** Die Batteriesteuerung steht auf „Extern über Protokoll (Modbus TCP)“. Im Dialog „Kostal-Gerätetest“ stehen
  die UI-Version und dieselbe Wartezeit wie im Web-Portal, 60 bis 900 Sekunden. Beides bleibt gespeichert, auch wenn du
  „Gerätetest erlauben“ wieder herausnimmst.
- **Nichts anderes steuert den Akku:** evcc, eigene Automationen, andere Modbus-Programme und das prognosebasierte Laden
  im Sunny Home Manager sind aus.

**Einschalten:**

1. **Konfigurieren → „Kostal steuern (neu – nur nach dem Gerätetest)“**, beim SMA „SMA steuern …“. Oben steht, was 2.0
   dürfte, wie hoch, und unter „Das fehlt noch“, was fehlt.
2. Die Häkchen **„2.0 darf diesen Akku steuern“** und **„Nichts anderes steuert den Akku“** setzen. Beim Kostal gibt es
   ein drittes: **„Netzladen und Entladen ins Netz sind bei mir erlaubt“**. Ohne das gehen nur die beiden Sperren.
   Speichern.
3. 2.0 lädt neu und macht eine Lese-Probe. Danach steht der Sensor **Kostal-Steuerung** bzw. **SMA-Steuerung** auf
   „Bereit“. Steht er auf „Aus“, sagt das Attribut „Was zum Steuern fehlt“, warum. Klappt die Lese-Probe nicht, versucht
   2.0 es von selbst alle paar Minuten wieder.

**Das geht:**

| Befehl | höchstens | endet beim Kostal | endet beim SMA |
|---|---|---|---|
| Laden aus Netz | so viel, wie der Gerätetest gezeigt hat: 500, 1500 oder 3000 W | ab 95 % Ladestand | ab 90 % Ladestand |
| Entladen ins Netz | 500 W, zuerst fürs Haus | 5 Punkte über dem Mindest-Ladestand (beginnt erst ab 10 Punkten) | unter 20 % (beginnt erst ab 25 %) |
| Entladen sperren | – | – | – |
| Laden sperren | – | unter 5 Punkten über dem Mindest-Ladestand | unter 10 % |

Über 95 bzw. 90 % lädt nur das [Vollladen](#vollladen-mit-kostal-oder-sma-test), und nur, wenn du es erlaubst.

Kein Befehl läuft länger als 12 Stunden. 1500 und 3000 W gibt es nur, wenn du sie in Teil 2 mitgetestet hast. Fehlt
„Laden sperren“ oder beim SMA „Entladen ins Netz“, wiederhole Teil 1, während der Akku mit Sonne lädt: Dann lässt es sich
prüfen. Hat der Gerätetest zuletzt gezeigt, dass der Wechselrichter nach einem Befehl nicht von selbst zurückfällt, nimmt
2.0 diesen Befehl nicht an. Beim Kostal gilt das dann für alle Befehle, auch für die beiden Sperren.

**Bedienen im Reiter „Steuerung“**, mit Ziel und Höchstdauer:

1. Dashboard „BYD Akku“ → Reiter **Steuerung** → die Helfer anlegen ([Helfer anlegen](steuerung.md#1-helfer-anlegen)).
2. **Konfigurieren → Akku-Steuerung:** Stufe **Aktiv**. Das geht erst, wenn 2.0 steuern darf, und nur, wenn alle drei
   Felder die Entitäten von 2.0 zeigen. Die alte Automation der Akku-Steuerung aus 1.x muss aus sein.
3. **Leistung**, **Ziel-Ladestand** und **Höchstens** einstellen, dann **Laden aus Netz** → **Starten** oder
   **Entladen**. „Jetzt beenden“ bricht ab. Mehr Leistung als erlaubt senkt 2.0 auf das Erlaubte, z. B. 2000 auf 1500 W.
4. Stellst du die Stufe von „Aktiv“ weg, endet ein Laden oder Entladen aus dem Reiter kurz danach. Genauso, wenn du die
   alte Automation wieder einschaltest.

Stell das Ziel beim Laden unter 95 % (Kostal) oder 90 % (SMA). Beim Entladen muss es über der Grenze aus der Tabelle
liegen. Sonst endet der Befehl an der Grenze, und 2.0 sperrt sich (siehe unten).

**Bedienen direkt am Gerät** „BYD HVS/HVM Manager“. Nur hier gibt es die beiden Sperren:

- Den Befehl in der Auswahl **Kostal Speicher-Steuermodus** bzw. **SMA Speicher-Steuermodus** wählen. „Automatik“
  beendet ihn.
- Beim Laden und Entladen danach **innerhalb von 1 Minute** die Leistung einstellen: **Netz-Ladeleistung** oder
  **Netz-Entladeleistung**, mindestens 100 W. Was vorher dort stand, zählt nicht.
- Ein Ziel gibt es hier nicht. Der Befehl läuft, bis du ihn beendest, höchstens bis zu den Grenzen aus der Tabelle oder
  12 Stunden.
- Stell die Akku-Steuerung dafür auf „Nur beobachten“. Auf „Aktiv“ beendet sie so ein Laden oder Entladen nach höchstens
  rund 5 Minuten, weil der Akku-Modus auf „Automatik“ steht. Die Sperren lässt sie laufen.
- Stellst du selbst den Akku-Modus im Reiter von etwas anderem auf „Automatik“, endet jeder Befehl, auch einer direkt am
  Gerät und auch auf „Nur beobachten“. Steht er schon auf „Automatik“, ändert ein Tippen darauf nichts: Wähle dann
  „Automatik“ im **Kostal Speicher-Steuermodus** bzw. **SMA Speicher-Steuermodus**.
- Eine Sperre gleich nach dem Laden, dem Entladen oder einem Neustart kann warten, der Sensor zeigt dann „Wartet“: beim
  Kostal bis zur Wartezeit plus 1 Minute, beim SMA rund 1 Minute.

**Wenn ein Befehl endet:** Am Ziel, nach der Höchstdauer im Reiter, mit „Automatik“ oder weil die Akku-Steuerung nicht
mehr auf „Aktiv“ steht, ist nichts zu tun. Endet er aus einem anderen Grund, sperrt sich 2.0 und schickt eine Meldung
dorthin, wo auch die Akku-Steuerung meldet. Der Sensor zeigt „Gesperrt“, sein Attribut „Grund“ sagt, was los ist:

| Sperre | wann | was tun |
|---|---|---|
| Bis „Automatik“ gewählt ist | Grenze aus der Tabelle oben, 12 Stunden um, keine Leistung eingestellt, über 15 Minuten keine Verbindung, der Wechselrichter nimmt keine Befehle mehr an, Home Assistant stand eine Zeit lang still, oder 2.0 darf ihn nicht mehr steuern (z. B. nach einem Firmware-Update) | Grund beheben. Dann Akku-Modus und Speicher-Steuermodus auf „Automatik“ stellen. Stehen beide schon dort, löst sich die Sperre nach einigen Minuten von selbst. |
| Bis ein Administrator wieder freigibt | Der Wechselrichter lehnt den Befehl ab, im Kostal steht etwas anderes als geschrieben, der Akku folgt nicht oder läuft mit viel mehr Leistung, jemand drückte „Kostal-Steuerung sofort beenden“ bzw. „SMA-Steuerung sofort beenden“, oder in 2.0 passierte ein Fehler | Oft steuert ein anderes Programm mit: ausschalten. Dann Knopf **Kostal-Steuerung wieder freigeben** bzw. **SMA-Steuerung wieder freigeben** (nur Admins). Ein Neustart löst diese Sperre nicht. |

- **Sofort aufhören:** Knopf **Kostal-Steuerung sofort beenden** bzw. **SMA-Steuerung sofort beenden**. Den darf jeder
  drücken. Danach muss ein Administrator wieder freigeben. „Alles zurücksetzen“ (nur Admins) beendet
  den Befehl auch, schaltet aber dazu die anderen Funktionen aus.
- **Der Knopf schreibt nicht immer:** Einen Befehl, den 2.0 gegeben hat, beendet er in jedem Fall. Weiß 2.0 von keinem, z. B.
  nach einem Neustart, schreibt der Knopf nichts, wenn dafür Ergebnisse des Gerätetests fehlen oder dagegen sprechen oder
  wenn nach dem Gerätetest kein Befehl frei ist. Dann sperrt er nur, und die Meldung sagt, warum und was du tun kannst. Fehlt
  nach dem Neustart nur noch die Lese-Probe, wartet er auf sie.
- **Kostal:** Nach dem Laden oder Entladen kann der Akku stillstehen, bis die Wartezeit um ist. Stell ihn erst danach
  wieder auf „Intern“. Nach dem Knopf „sofort beenden“ steht die Uhrzeit auf der Seite „Aktivität“. Danach sieht 2.0 von
  selbst nach, ob seine Grenzen wieder offen sind, und schreibt es auf die Seite „Aktivität“, wenn nicht.
- **Nimmt 2.0 einen Start aus dem Reiter nicht an**, meldet es „Befehl nicht angenommen“ und den Grund. Der Akku-Modus
  geht auf „Automatik“ zurück.
- **Meldung „2.0 steuert den Kostal nicht mehr“** (oder SMA): Sie kommt einmal, wenn 2.0 nicht mehr steuern darf, während
  nichts läuft und die Akku-Steuerung auf „Aktiv“ steht. Der Grund steht dabei.
- **Knopf „Kostal-Lese-Probe starten“ bzw. „SMA-Lese-Probe starten“:** Er geht nicht, solange ein Befehl oder ein
  Gerätetest läuft. Warte das Ende ab.

**Neue Firmware:** 2.0 prüft Modell und Firmware vor jedem neuen Befehl und wenn die Verbindung weg war. Hat sich etwas
geändert, beendet es den laufenden Befehl und macht von selbst eine neue Lese-Probe. Die alten Ergebnisse des Gerätetests
gelten dann nicht mehr: Mach beide Teile noch einmal. Beim Kostal trägst du nach einem Update auch die neue UI-Version im
Dialog „Kostal-Gerätetest“ ein, denn die kann 2.0 nicht lesen.

**Neustart und keine Verbindung:**

- **Neustart oder Neuladen:** 2.0 beendet den Befehl vorher am Wechselrichter. Kam er aus dem Reiter, beginnt er nach
  einigen Minuten wieder, solange der Akku-Modus noch auf Laden oder Entladen steht. Direkt am Gerät gewählte Befehle
  beginnen nicht wieder.
- **Absturz oder Stromausfall bei Home Assistant:** 2.0 kann nichts mehr beenden. Der Wechselrichter sollte dann wieder
  selbst regeln, so wie es der Gerätetest gemessen hat: der Kostal nach der Wartezeit, der SMA nach höchstens 7 Minuten.
  Läuft Home Assistant wieder, gilt dasselbe wie nach einem Neustart.
- **Home Assistant steht eine Zeit lang still**, ohne neu zu starten, z. B. weil die virtuelle Maschine angehalten war:
  Sobald es weiterläuft, beendet 2.0 den Befehl und sperrt sich, bis „Automatik“ gewählt ist.
- **Keine Verbindung zum Wechselrichter:** Der Sensor zeigt „Gestört“, 2.0 versucht es weiter. Der Wechselrichter sollte
  auch hier nach dieser Zeit selbst regeln. Kommt die Verbindung innerhalb von 15 Minuten wieder, läuft der Befehl
  weiter. Sonst endet er mit einer Sperre, und nichts beginnt von selbst.
- **Notstrom:** Was bei einem Stromausfall im Haus geschieht, während 2.0 steuert, ist nicht geprüft.

**Ganz abschalten:** im Dialog „Kostal steuern“ bzw. „SMA steuern“ die Häkchen herausnehmen, speichern. 2.0 beendet, was
gerade läuft, und lädt neu. Der Sensor und die zwei Knöpfe verschwinden, und die Steuer-Entitäten schreiben wieder
nichts. Die Ergebnisse des Gerätetests bleiben. Setzt du die ersten beiden Häkchen oder nimmst du sie heraus, geht die
Akku-Steuerung von „Aktiv“ auf „Nur beobachten“ zurück.

**Noch ein Gerätetest?** Er startet nicht, solange 2.0 steuert oder eine Funktion auf „Aktiv“ steht. Stell sie vorher
auf „Nur beobachten“. Nur das Vollladen, das [dich erinnert](#andere-wechselrichter-test) und nicht selbst laden darf, darf
aktiv bleiben.

**Das geht noch nicht:** Laden & Halten, Zeitplan, Netzladen nach Strompreis, Sanftes Netzladen, die Bremsen und die anderen
Automatiken schreiben nichts an Kostal und SMA. Lass sie dort auf „Nur beobachten“. Einzige Ausnahme ist das
[Vollladen](#vollladen-mit-kostal-oder-sma-test). „PV-Ladegrenze“, „Entladegrenze“ und „Lade- und Entladegrenze“ stehen in
der Auswahl, werden aber abgelehnt.

### Vollladen mit Kostal oder SMA (Test)

Von Hand endet das Laden aus dem Netz bei 95 % (Kostal) bzw. 90 % (SMA). Alle paar Wochen sollte der Akku aber ganz voll
werden, damit das BMS seinen Ladestand genau halten kann ([Vollladen](steuerung.md#vollladen)). Das darf 2.0 nur mit einem
eigenen Häkchen, von selbst nur nachts und erst, wenn du einmal dabei warst.

**Das ist noch an keinem echten Wechselrichter ausprobiert,** nur an nachgebauten Geräten.

**Voraussetzungen:**

- **Laden aus Netz** geht bei dir schon [von Hand](#kostal-oder-sma-steuern-von-hand-test). Probier das zuerst.
- Unter **Konfigurieren** stehen „Akku-Steuerung“ und „Vollladen“ auf **Aktiv**. Alte Automationen dafür sind aus.
- Die höchste Zellspannung kommt mindestens alle 2 Minuten. Wie oft byd_hvs den Akku abfragt, stellst du dort ein.
- **Bremst eine eigene Automation das Laden,** etwa ab 90 %, muss sie dabei ruhen: Gib ihr die Bedingung, dass der Helfer
  **Akku Vollladen Eingriff** aus ist. Sonst hört das Vollladen vorher auf.

**Einschalten:**

1. **Konfigurieren → „Kostal steuern …“** bzw. **„SMA steuern …“**: das letzte Häkchen **„2.0 darf den Akku von selbst voll
   laden“** setzen. Es geht nur zusammen mit allen anderen. Steht das Vollladen in der Karte auf „Aktiv“, stellt 2.0 es dabei
   auf „Erinnern“ zurück.
2. Am Gerät „BYD HVS/HVM Manager“ den Knopf **Vollladen jetzt starten (dabeibleiben)** drücken (nur Admins). Das geht auch am
   Tag und nur unter 95 % (Kostal) bzw. 90 % (SMA). Das Laden dauert je nach Ladestand einige Stunden. Bleib dabei, bis der
   Akku voll ist. „Jetzt beenden“ in der Karte hört sofort auf.
3. Am Ende sagt die Meldung „Der erste Lauf ist gespeichert“. Endete er vorher, steht der Grund dabei, und du startest ihn
   noch einmal.
4. Die Prüfzeit auf eine Uhrzeit von 22 bis 4 Uhr stellen und in der Karte beim Vollladen **Aktiv** wählen. Ab jetzt lädt 2.0
   von selbst, wenn es fällig ist.

Fehlt etwas davon, lädt 2.0 nicht. Du bekommst dann zur Prüfzeit nur die Erinnerung, und der Grund steht dabei.

**So läuft es:**

- **Leistung:** höchstens so viel, wie der Gerätetest gezeigt hat. Der Zellschutz ist derselbe wie beim
  [Vollladen mit Fronius](steuerung.md#vollladen).
- **Nur nachts:** Von selbst beginnt es nur, wenn die Zeit bis Sonnenaufgang reicht, und hört auf, wenn die Sonne aufgeht. Im
  Sommer wird der Akku meist von der Sonne voll. Für den Knopf gilt das nicht, denn da bist du dabei.
- **Der Akku nimmt nichts mehr auf:** Manchmal bleibt das BMS bei 98 oder 99 % stehen. Nimmt der Akku ab 97 % 10 Minuten lang
  nichts mehr auf, hört 2.0 auf und meldet „Beendet ohne 100 %“. Als erster Lauf zählt das, als „zuletzt voll“ nicht: Der
  nächste Versuch kommt nach 3 Tagen.
- **Zellwerte fehlen,** oder jemand verstellt dabei Ziel, Modus oder Eingriff: Dann gelten wieder 95 bzw. 90 %. Ist der Akku
  schon darüber, hört das Laden auf, und 2.0 sperrt sich, bis „Automatik“ gewählt ist.
- **Neustart von Home Assistant:** Danach geht das Vollladen nicht weiter. Der nächste Versuch kommt nach 3 Tagen.
- **BMS-Log:** Steht es nach Plan an, während 2.0 so lädt, liest es das Log erst danach. Lies es auch von Hand nicht in dieser
  Zeit, denn dabei kommen einige Minuten lang keine Zellwerte.
- **Neue Firmware oder anderes Gerät:** Dann fehlt auch der erste Lauf wieder.

**Wieder abschalten:** das Häkchen herausnehmen. Läuft gerade ein Vollladen, endet es. Danach erinnert 2.0 nur noch.

### Sungrow SH-RT und SH-RS

1. Am besten den LAN-Anschluss des Wechselrichters nehmen, nicht den WLAN-Stick (WiNet-S). Am Stick ist Modbus TCP ab
   Werk aus, und nach einem Firmware-Update blieb dort bei Nutzern der Ladestand hängen. Port 502, Gerätenummer meist 1.
2. **Geräte & Dienste → BYD HVS/HVM Manager → Konfigurieren → Wechselrichter** → „Sungrow SH-RT/SH-RS – nur lesen
   (Test)“, Adresse eintragen, speichern. Steht bei der Gerätenummer noch 3 oder 71, nimmt 2.0 selbst 1.
3. 2.0 lädt neu und macht eine Lese-Probe. Sie dauert rund 20 Sekunden, weil 2.0 zwischen zwei Abfragen 1 Sekunde
   wartet. Das Ergebnis steht im Sensor **Sungrow-Lese-Probe**, mit Modell (z. B. SH10RT-V112) und Firmware.
   Wiederholen: Knopf **Sungrow-Lese-Probe starten**.
4. Danach liest 2.0 alle 30 Sekunden **Sungrow Ladestand**, **Sungrow Akkuleistung** (minus = laden, plus =
   entladen), **Sungrow Leistung am Zähler** (plus = Bezug, minus = Einspeisung) und **Sungrow AC-Leistung**.

Gut zu wissen:

- Der Sungrow nimmt nur wenige Modbus-Verbindungen zugleich an. Läuft schon eine Sungrow-Integration oder evcc, kann es
  eng werden. Achte beim Testen darauf, ob dort Werte fehlen. Bleibt eine Antwort aus, fragt 2.0 erst nach 2 Minuten
  wieder, weil der Sungrow nach Überlast eine Pause braucht.
- „Bestanden“ hängt an Gerätekennung und Ladestand. Eine Seriennummer liest 2.0 nicht. Leistungen über 100 kW zeigt 2.0
  nicht an, die Sensoren bleiben dann leer.
- Hinweise in der Probe (Attribut `hinweise`): `akku_w_alte_firmware` = die Firmware kennt das Register für die
  Akkuleistung noch nicht, „Sungrow Akkuleistung“ bleibt leer. `byte_reihenfolge` = die Leistungen ergeben keinen
  Sinn. Bitte melden. `leistung_unplausibel` = eine einzelne Leistung liegt über 100 kW, ihr Sensor bleibt leer.
  `ems_nicht_eigenverbrauch` = der Wechselrichter steht nicht auf Eigenverbrauch, vielleicht steuert ihn schon ein
  anderes Programm. `min_soc_ueber_ladestand` = der Mindest-Ladestand im Wechselrichter liegt über dem Ladestand, dann
  lädt der Sungrow mit voller Leistung aus dem Netz nach. `geraetetyp_unbekannt` = kein SH-RT/SH-RS aus der Liste.
  `soc_weicht_ab` = Ladestand von Sungrow und byd_hvs liegen mehr als 10 Punkte auseinander. So fiel bei Nutzern der
  hängende Ladestand über den WLAN-Stick auf.
- Akku: Sungrows eigene Kompatibilitätsliste (Version 4.3 vom 01.06.2026) nennt für alle SH-RT-Versionen (auch V112 und
  -20) BYD HVS 5.1–12.8 und HVM 11.0–22.1. HVM 8.3 steht dort nicht. BYDs eigene Liste nennt nur „SH…RT“ ohne V112.

### Fehlersuche

Die Diagnose herunterladen. Die Adresse des Wechselrichters steht dort nicht drin. Kam bei der Probe keine Verbindung
zustande, wiederholt 2.0 sie alle 30 Sekunden von selbst. Wechselst du im Dialog die Art, entfernt 2.0 die
Lese-Sensoren der anderen Art.

## Umzug von 1.x

Der Umzug übernimmt Einstellungen, Zustand und Entitäten der Begleit-Integration. Die Entitäten behalten ihre IDs.
Verlauf, Statistik, Dashboards und deine Automationen laufen weiter.

1. Hast du die Automation **„Akku – BMS-Log lesen“**? Dann ausschalten. Sonst lesen zwei Stellen das Log.
2. **Einstellungen → Geräte & Dienste → BYD HVS/HVM Logger** → ⋮ → **Deaktivieren**. **Nicht löschen:** Nur aus einer
   deaktivierten 1.x kann 2.0 übernehmen.
3. **Integration hinzufügen** → „BYD HVS/HVM Manager“. Es erscheint **„Von 1.x übernehmen“**. Den Haken lassen →
   **OK**. Im letzten Fenster **keinen Raum wählen** und den Gerätenamen lassen. Sonst gibt Home Assistant den Sensoren
   neue Namen ([was dann?](#home-assistant-hat-die-sensoren-umbenannt)). Den Raum wählst du danach auf der Geräteseite.
4. Das **Karten-Paket** von 1.x („HA BYD HVS/HVM Logger – Karten“) im Marketplace **deinstallieren**. 2.0 bringt alle
   Karten selbst mit. Mehr unter [Aufräumen](#aufräumen).
5. Die Seite im Browser **ganz neu laden**: Strg+F5 (Mac: Cmd+Shift+R), in der App **Einstellungen → Companion App →
   Fehlerbehebung → Frontend-Cache zurücksetzen**.

![Von 1.x übernehmen](bilder/de/52-umzug.png)

Danach gilt:

- **Warnungen:** Schwellen und Ziel kommen aus deinen alten Automationen, wenn es je genau eine gibt. Die Stufe steht
  auf „Beobachten (nichts senden)“.
- **Steuerung:** Alle Funktionen stehen auf „Aus“. Ihre Dialoge bieten die Werte deiner alten Automationen an.
- **Helfer** von 1.x bleiben. 2.0 arbeitet mit ihnen weiter.
- **Archiv und BMS-Log** bleiben, wo sie sind.
- 1.x nicht wieder einschalten. Sonst hält 2.0 an, damit nie beide den Akku abfragen.
- **Abfrage:** 2.0 übernimmt das Intervall aus 1.x. Steht es auf 0, hol die Werte am besten in 2.0 alle 30 s
  (**Konfigurieren → Allgemein** oder in der Karte „⏱ Abfrage“) und stell das Intervall bei byd_hvs zurück auf 600 s.
  Steht es schon auf einer Zahl und byd_hvs auf 30 bis 60 s: byd_hvs zurück auf 600 s.

### Home Assistant hat die Sensoren umbenannt

Das passiert, wenn du im letzten Fenster beim Hinzufügen einen Raum wählst. Oder wenn du den Gerätenamen änderst, auch
später auf der Geräteseite. (Einen Raum darfst du dort wählen, dabei bleiben die Namen.) Aus
`sensor.byd_hvs_hvm_logger_…` wird dann `sensor.wohnzimmer_byd_hvs_hvm_manager_…`. Verlauf und Statistik bleiben, und die
Karten finden die Sensoren weiter. Eigene Automationen, Vorlagen und Dashboards mit den alten Namen finden sie nicht
mehr. Dasselbe gilt für die Automationen aus 1.x, die sie als Vorgabe haben: Entlade-Bremse, Ausgleichs-Halten,
Wochenbericht und Frühwarnung. Die Einstellungen von 2.0 selbst folgen neuen Namen seiner Sensoren von allein.

2.0 merkt sich die Namen beim Umzug. Heißen mindestens drei Sensoren anders, kommt ein Hinweis unter **Einstellungen →
Reparaturen**. Dort wählst du **Alte Namen zurückholen** oder **Neue Namen behalten**. Hat inzwischen etwas anderes einen
der alten Namen, steht er im Ergebnis. Bist du mit 2.0.0b21 oder älter umgezogen, kennt 2.0 die alten Namen nicht. Dann
benennst du die Sensoren selbst zurück (Sensor öffnen → Zahnrad → Entitäts-ID).

### Funktionen umstellen

Für jede Funktion einzeln, am besten zuerst die Akku-Steuerung:

1. Im Menü die Stufe **Nur beobachten** wählen. Ein paar Tage auf der Seite „Aktivität“ vergleichen, was 2.0 getan hätte
   und was die alte Automation getan hat. Zeilen von 2.0 tragen den Zusatz „(nur beobachtet)“ oder „(2.0 beobachtet)“,
   wenn sie es nicht schon selbst sagen. Kleine Unterschiede sind normal: Eine Zeile von 2.0 kann auch eine Minute vor
   der Zeile der alten Automation stehen. Die Dialoge **Laden & Halten** und **Bremsen** haben mehrere Funktionen, jede
   mit eigener Stufe: Stell auch die Ladesperre, die Entlade-Bremse und die Lade-Grenze um. Bei Funktionen, die in der
   Karte auf „Aktiv“ stehen, steht dort beim Öffnen grau „Alte Automation steuert, 2.0 beobachtet“. So soll es sein.
   Akku-Steuerung und Laden & Halten haben diesen Hinweis nicht.
2. Die alte Automation ausschalten (**Einstellungen → Automationen & Szenen**). Noch nicht löschen. Nur, wenn der
   Akku-Modus auf „Automatik“ steht und gerade nichts lädt, hält oder bremst. Sonst beendet es niemand. Beim Netzladen
   warnt die Karte dann, und **Zurücksetzen** beendet es. Mit mehreren Wechselrichtern mit Akku muss dafür der
   Speicher-Steuermodus im Dialog „Akku-Steuerung“ stehen ([Steuerung](steuerung.md)).
   Bei **„Spitzen kappen ohne Web-Zugang“** vorher in der Karte die Stufe von „Lastspitzen“ auf **Aus** stellen und
   **vier Minuten warten**. Sonst kann der Wechselrichter auf „Entladen sperren“ stehen bleiben.
3. Stufe **Aktiv**.

**Einmal vor dem ersten „Aktiv“:** Speichere die Akku-Steuerung, öffne dann das Menü **Meldungen** und speichere auch
dieses. In 1.x hat jede Automation ihr eigenes Ziel, und 2.0 schlägt es dort vor. Ohne das Speichern melden alle dorthin,
wohin die Akku-Steuerung meldet, zum Beispiel aufs Handy statt nur in Home Assistant.

Ist die alte Automation noch an, bleibt 2.0 beim Beobachten. So schalten nie zwei Stellen den Wechselrichter. Welche
noch an ist, steht unter **Reparaturen**. Nur die Warnungen senden trotzdem: Ist die alte noch an, kommt jede Meldung
doppelt.

| Menü | ersetzt die Automation aus 1.x |
|---|---|
| Zell- und Frühwarnung | „BYD-Akku – Zellwarnung“, „BYD-Akku – Frühwarnung“ |
| Laden & Halten | „Laden & Halten“, „Ladesperre beim Halten“ |
| Bremsen | „Lade-Bremse“, „Entlade-Bremse“, „Lade-Grenze“ |
| Netzziel | „Spitzen kappen und Einspeisen“ |
| Netzladen nach Strompreis | – (neu in 2.0) |
| alle anderen | die Automation mit demselben Namen |

### Aufräumen

Das Menü **Aufräumen nach dem Umzug von 1.x** zeigt je Funktion deine alten Automationen und was du mit ihnen tun
kannst. Es ändert und löscht nichts.

| Urteil | heißt |
|---|---|
| kann gelöscht werden | Es geht nichts verloren. |
| erst den Dialog … einmal speichern | Die Werte stehen im Dialog, sind aber noch nicht gespeichert. |
| selbst vergleichen / selbst prüfen | Die Liste kann es nicht sicher sagen. Der Grund steht dabei. |
| ausschalten / noch nötig | Sie läuft noch. |

Die **Helfer** nicht löschen: 2.0 liest sie. Das **Karten-Paket** von 1.x („HA BYD HVS/HVM Logger – Karten“) dagegen
**deinstallieren**: 2.0 bringt alle Karten selbst mit. Bleibt es installiert, lädt der Browser jede Karte zweimal, und bei
langsamem Netz läuft manchmal die alte statt der neuen, vor allem beim ersten Aufruf nach einem Update. Das Fenster „Paket“
zeigt dann einen grauen Hinweis mit dem Weg zum Entfernen; ältere Karten melden stattdessen jede Karte orange als „mehrfach
geladen“.

- Im Marketplace das Karten-Paket öffnen → **Deinstallieren**. Die Ressource nimmt der Marketplace dabei selbst heraus.
- Hattest du die Karten von Hand eingetragen (etwa `/local/…`): unter **Einstellungen → Dashboards → ⋮ → Ressourcen**
  die Zeile mit `ha-byd-hvs-hvm-logger.js` löschen. Hast du die Karten einzeln eingetragen, nennt das Fenster „Paket“ oben
  in einem grauen Hinweis die Dateien, deren Zeilen du dort löschst, etwa `akku-zellen-card.js`. Bis dahin ist das harmlos:
  Es läuft immer nur eine der beiden Karten. Steht eine Zeile orange auf „mehrfach geladen“, läuft gerade die ältere, oder
  die Karte ist öfter als zweimal eingetragen: Dann solltest du aufräumen. Auf dem Rückweg zu 1.x brauchst du die Zeilen wieder.
- Danach die Seite ganz neu laden (siehe oben).

Hat ein Browser das Paket geladen, nennt es die Liste mit Fassung und Uhrzeit (gemerkt bis zum nächsten Neustart von
Home Assistant). Steht dort nichts, ist nicht sicher, dass keins geladen wird: Erkannt wird es erst ab 1.x v1.49.0.

### Zurück zu 1.x

**Eine Funktion:** zuerst die alte Automation wieder einschalten. 2.0 tritt dann von selbst zurück, auch mitten im Laden oder
Bremsen, und die alte Automation bringt es zu Ende. Danach die Stufe auf „Aus“ oder „Nur beobachten“. Nur die Warnungen treten
nicht von selbst zurück: Bis du ihre Stufe änderst, kommt jede Meldung doppelt.

**Ganz zurück:**

1. Zuerst die [Steuerung stilllegen](#alles-entfernen) (dort Schritt 1).
2. BYD HVS/HVM Manager **löschen** (Geräte & Dienste → ⋮ → Löschen).
3. BYD HVS/HVM Logger wieder **aktivieren**. Er hat danach alle alten Entitäten wieder, der Verlauf bleibt. Was du
   selbst ein- oder ausgeschaltet hattest, z. B. einen experimentellen Sensor, steht wieder wie ab Werk.
4. Die alten Automationen wieder einschalten, auch „Akku – BMS-Log lesen“.
5. Hast du das Karten-Paket von 1.x entfernt: im Marketplace wieder installieren.

## Umstieg vom alten Namen

Bis 2.0.0b10 hieß die Integration **„Fronius Battery Manager“**. Der Marketplace lässt den neuen Namen nicht als Update
durch. Er meldet, die Domain habe sich geändert, und verlangt Deinstallieren. **Nicht deinstallieren** und den alten
Eintrag unter „Geräte & Dienste“ **nicht löschen**: Dann wären Einstellungen, Gerät und die meisten Entitäts-IDs weg. Das
Update bis zum Umstieg mit **„Überspringen“** wegdrücken. Die alte Fassung läuft unverändert weiter.

So geht der Umstieg ohne Verlust. Du brauchst einmal Zugriff auf den Ordner `/config`, z. B. über Samba share oder
Studio Code Server.

1. Ein Backup machen.
2. Die neueste Vorabversion von der [Release-Seite](https://github.com/jdeixi/ha-byd-hvs-hvm-manager/releases) laden
   (**Source code (zip)**). Daraus nur den Ordner `custom_components/byd_hvs_manager` nach
   `/config/custom_components/` kopieren, neben den alten Ordner `fronius_battery_manager`. Den alten nicht anfassen.
3. Home Assistant **neu starten**.
4. **Einstellungen → Geräte & Dienste → Integration hinzufügen** → „BYD HVS/HVM Manager“. Es erscheint
   **„Umstieg von „Fronius Battery Manager““**. Bestätigen. Kommt stattdessen der normale Einrichtungs-Dialog:
   abbrechen.
5. **Einstellungen → Reparaturen** → „Alte Fassung „Fronius Battery Manager“ entfernen“ → bestätigen. Das löscht den
   alten, ausgeschalteten Eintrag und den alten Ordner.
6. Home Assistant **neu starten**. Der Marketplace führt 2.0 jetzt als „nicht installiert“.
7. **Einstellungen → Marketplace** → „BYD HVS/HVM Manager“ öffnen → ⋮ → **Vorabversionen einschließen** (falls dort
   nicht schon „Vorabversionen ausschließen“ steht) → **Installieren** → Home Assistant **neu starten**.
   Ab jetzt kommen Updates wieder über den Marketplace. Ohne verbundenes GitHub-Konto sucht er aber nicht von selbst
   danach: Dann zeigt er ein neues Update erst, wenn du die Seite von „BYD HVS/HVM Manager“ im Marketplace öffnest
   (einmal je Neustart von Home Assistant).
8. Die Seite im Browser **ganz neu laden**: Strg+F5 (Mac: Cmd+Shift+R), in der App **Einstellungen → Companion App →
   Fehlerbehebung → Frontend-Cache zurücksetzen**. Bis dahin laufen im Browser noch die alten Karten: Sie zeigen dann im
   Fenster „Paket“ keine Zeile von 2.0 und kennen die Steuerung von 2.0 nicht.

Danach gilt:

- **Einstellungen und Stufen** sind wie vorher. Was auf „Aktiv“ stand, bleibt aktiv.
- **Entitäten** behalten ihre IDs (`…fronius_battery_manager_…`). Verlauf, Statistik, Dashboards und Automationen
  laufen weiter. Der angezeigte Name beginnt jetzt mit „BYD HVS/HVM Manager“, außer du hast selbst einen vergeben.
- **Das Gerät** bleibt dasselbe, mit Raum und Namen.
- **Archiv, BMS-Log und Tageslogs** bleiben, wo sie sind.
- Die alte Fassung nicht wieder einschalten. Sonst hält die neue an, damit nie beide den Akku steuern.

## Nach jedem Update

1. Home Assistant **neu starten**. Integration und Karten kommen erst mit dem Neustart.
2. Die Seite im Browser neu laden.
3. Nachsehen, ob die neue Fassung läuft:
   - **Integration:** Geräte & Dienste → BYD HVS/HVM Manager → Gerät, Zeile „Version …“.
   - **Karten:** Knopf **Paket** in der Akku-Karte. Dort steht die Version jeder Karte im Browser.
   - Endet die Version der Integration auf **„.dev0“**, hast du einen Zwischenstand statt der Vorabversion. Abhilfe:
     [Installieren, Punkt 2](#installieren-und-einrichten).

Zeigt der Browser noch die alte Fassung: Strg+F5 (Mac: Cmd+Shift+R). In der App: **Einstellungen → Companion App →
Fehlerbehebung → Frontend-Cache zurücksetzen**.

Kommt mit einem Update ein neuer Helfer dazu, sagt es die Akku-Steuerung selbst: „Helfer des Pakets fehlen“ →
**Ansehen → Anlegen**.

## Sprachen

2.0 spricht Deutsch, Englisch, Italienisch, Französisch, Spanisch, Portugiesisch, Tschechisch, Polnisch, Slowenisch,
Kroatisch, Slowakisch und Niederländisch. Es nimmt die Sprache von Home Assistant, bei jeder anderen Englisch.

- **Maschinell übersetzt** ist alles außer Deutsch und Englisch. Muttersprachler haben es nicht geprüft. Klingt etwas
  falsch, [melde es](#hilfe-holen).
- **Nach dem Umstellen** der Sprache Home Assistant neu starten. Meldungen und die Namen der Entitäten nehmen die Sprache
  des Systems, Karten und Dialoge die aus deinem Benutzerprofil.
- **Nur Deutsch und Englisch** gibt es die Anleitungen. Auch die Zeilen der Automatiken auf der Seite „Aktivität“ und
  das Protokoll des Gerätetests kommen in den anderen zehn Sprachen auf Englisch.
- **Entitäts-IDs:** Neue Entitäten bekommen auf einem deutschen System deutsche IDs, auf jedem anderen englische.
  Vorhandene behalten ihre. Überall gleich sind die IDs der vier Kennzahlen zu den Zellen (z. B.
  `sensor.akku_zellen_spreizung`) und bei Kostal und SMA die von Speicher-Steuermodus, Netz-Ladeleistung und
  Netz-Entladeleistung.
- **Helfer** bekommen ihren Namen beim Anlegen in der Sprache der Karte. Schon angelegte behalten ihren. Ihre IDs sind
  überall gleich, z. B. `input_select.akku_modus`.

## HA Container oder Core

Alles geht wie bei HA OS. Anders ist nur:

- **Ohne Marketplace kopieren:** `/config` ist bei Container der Ordner am Rechner, den `docker-compose.yml` unter
  `volumes` einbindet (z. B. `./config:/config`). Bei Core ist es der Konfigurationsordner von Home Assistant.
- **Tageslogs auf einem NAS:** Den Menüpunkt **Netzwerkspeicher** gibt es nicht. Die Freigabe am Rechner einhängen und
  dem Container als Volume geben, z. B. `/mnt/nas/akkulogs:/media/akkulogs`. Als Ordner einen Unterordner eintragen, wie
  ihn der Container sieht, z. B. `/media/akkulogs/byd`. Die Integration legt ihn nicht selbst an. So fällt eine nicht
  verbundene Freigabe auf.
- **Netz:** Der Container muss den Akku erreichen. Mit `network_mode: host` passt das.

## Wenn etwas nicht klappt

Schau zuerst unter **Einstellungen → Reparaturen**. Dort steht, was fehlt und wie du es behebst. Die Hinweise
verschwinden von selbst, wenn es passt.

### ✗ in der Prüfung

| Zeile | Was tun |
|---|---|
| ✗ byd_hvs ist eingerichtet | byd_hvs installieren und hinzufügen: [Schritt 1](#byd_hvs-einrichten). |
| ✗ byd_hvs liefert Werte | Ist der Akku im Netz erreichbar? Be Connect und Logger am PC schließen. Nach einem Neustart ein paar Minuten warten. Antwortet der Akku im Netz, und im Protokoll steht trotzdem dauernd „Timeout polling BYD HVS“ (beim Einrichten „Timeout connecting to the BYD battery“): den Akku neu starten, wie es in seiner Anleitung steht. In einem gemeldeten Fall half erst das. Solange er aus ist, gibt es keinen Notstrom. |
| ✗ Modul-Sensoren | byd_hvs → **Konfigurieren** → **Zelldaten pro Modul aggregieren** einschalten. |
| ✗ Balancing-Sensor | byd_hvs → **Entitäten** → „Tower 1 Balancing Status“ → ⚙ → **Aktiviert**, je Turm einer. Fehlt er in der Liste: im Filter unter **Status** (früher **Zustand**) den Haken bei „Aktiviert“ wegnehmen. |
| ✗ Recorder | In `configuration.yaml` ist der Recorder abgeschaltet, oder er startet nicht: Einstellungen → System → Protokolle. |
| – | Noch nicht prüfbar. Das klärt sich, sobald die Zeile darüber passt. |

### Karten und Daten

| Problem | Lösung |
|---|---|
| „Custom element doesn't exist“ | Seite neu laden (Strg+F5), in der App den Frontend-Cache zurücksetzen. Hilft das nicht: Läuft BYD HVS/HVM Manager unter Geräte & Dienste? |
| Karte zeigt „Keine Zelldaten“ | Die Karte nennt den Grund. Meist fehlt „Zelldaten pro Modul aggregieren“ in byd_hvs. |
| Kacheln oben bleiben leer, die Zellen sind da | Die Karte sagt Admins, welcher Sensor fehlt. Ist er ausgeschaltet, schalte ihn bei byd_hvs unter Entitäten ein. Heißt er ganz anders, in der Karte angeben: `entities: { soc: sensor.… }`. |
| „Ausgleich unbekannt“ | Balancing-Sensor einschalten, siehe oben. |
| Werte kommen selten | In der Karte unten **⏱ Abfrage** auf 30 s stellen. |
| byd_hvs ist zeitweise „nicht verfügbar“ | Be Connect oder einen Logger am PC schließen. |
| Reparaturen: „Akku nicht erreichbar“ | Seit 30 Minuten kommt kein Wert. Netzwerkkabel, Strom und Adresse des Akkus prüfen, Be Connect schließen. Hilft das nicht, den Akku neu starten, wie es in seiner Anleitung steht (solange er aus ist, gibt es keinen Notstrom). 2.0 merkt den Ausfall erst mit byd_hvs ab 0.9.0. |
| Kennzahl-Sensoren liefern nichts mehr | Alte Einträge aus 1.x blockieren den Namen. Reparaturen nennt sie: Sensor öffnen → ⚙ → **Löschen**. Die Integration legt ihn neu an, der Verlauf läuft weiter. |
| Trend ist leer | Er füllt sich ab dem Einrichten, ein Punkt je Tag. |
| „Tag abspielen“ geht nur 10 Tage zurück | Ältere Tage kommen aus dem Archiv. Zeigt der Sensor „Tagesarchiv“ gestern? |
| Meldung „Akku-Tagesarchiv fehlgeschlagen“ | Den Grund nennt die Meldung. Danach **Tagesarchiv jetzt schreiben** drücken. |
| Knopf „BMS-Log“ zeigt alte Einträge | Ist unter **Allgemein** die Adresse des Akkus eingetragen? |
| „Rückstand“ bleibt bei „lernt 0/100“ | Kommen die Werte oft genug? Gelernt wird nur bei Stromsprüngen zwischen 30 und 90 % Ladestand. Das dauert Tage. |
| Warnung kam nicht aufs Handy | **Test-Push** drücken. Fehlt der Dienst, steht es unter Reparaturen. |

### Bilanz, Statistik und Fahrplan

| Problem | Lösung |
|---|---|
| „Kein Akku in den Energie-Einstellungen“ | Einstellungen → Dashboards, Zeile „Energie“ → ⋮ → Bearbeiten, Abschnitt „Heimspeicher“: je ein Zähler für Laden und Entladen. |
| „Keine Strompreise“ | Im selben Dialog beim Netz die Preise für Bezug und Einspeisung eintragen. |
| Das Energie-Dashboard zeigt 100-mal höhere Kosten als die Karten | Der Sensor für den Bezugspreis steht in ct/kWh, Home Assistant liest das als €/kWh. Nimm einen Sensor in €/kWh. Nach dem Wechsel bleiben die Tage davor zu hoch, auch in den Karten. |
| Fahrplan: „Keine Prognose: Der Akku entlädt sich, aber …“ | Beim Heimspeicher fehlen Werte. Zähler nicht vertauschen und nicht zweimal denselben nehmen. Nach neuen Zählern dauert es gut eine Woche. |

Fragen zur Steuerung: [Wenn die Steuerung nicht tut, was sie
soll](steuerung.md#wenn-die-steuerung-nicht-tut-was-sie-soll).

### Hilfe holen

- **Knopf „Paket“** in der Akku-Karte → **Für Fehlersuche kopieren**. Der Text enthält keine Seriennummer, Adressen oder
  Namen.
- **Diagnose:** Geräte & Dienste → BYD HVS/HVM Manager → ⋮ → **Diagnosedaten herunterladen**. Die Adresse des Akkus und
  das Ziel der Meldungen sind darin geschwärzt, Seriennummern und die meisten langen Kennungen anderer Geräte ersetzt. Eigene
  Ordner und der Name eines Datenbank-Rechners stehen nicht drin. Kurze Kennungen und solche mit wenigen Ziffern können in
  Entitäts-IDs stehen bleiben: Sieh die Datei kurz durch, bevor du sie in ein Forum stellst.
- Fehler und Fragen: [Issues auf GitHub](https://github.com/jdeixi/ha-byd-hvs-hvm-manager/issues).

## Alles entfernen

Am besten in dieser Reihenfolge:

1. **Steuerung stilllegen.** Knopf **Alles zurücksetzen** am Gerät oder in der Karte „Akku-Steuerung“ drücken (oder von
   Hand: Modus auf **Automatik**, Laden & Halten beenden, alle Stufen auf „Aus“). Warten, bis der Speicher-Steuermodus
   des Wechselrichters auf `auto` steht und die Notstromreserve ihren gewohnten Wert hat. Dann im Menü jede Funktion auf
   **Aus**. Löschen allein stellt nichts zurück: Der Wechselrichter bleibt, wie er zuletzt gestellt wurde.
2. **Karten** von den Dashboards nehmen, das Dashboard „BYD Akku“ löschen (Einstellungen → Dashboards).
3. **Integration löschen:** Geräte & Dienste → BYD HVS/HVM Manager → ⋮ → **Löschen**. Entitäten, Gerät und Hinweise
   verschwinden damit.
4. **Dateien:** im Marketplace „BYD HVS/HVM Manager“ → ⋮ → **Entfernen**, ohne Marketplace den Ordner
   `custom_components/byd_hvs_manager` löschen. Dann neu starten.
5. **Helfer:** Einstellungen → Geräte & Dienste → **Helfer**, Kategorie „BYD Akku“. Nur löschen, wenn du auch 1.x nicht
   mehr nutzt.

**Was bleibt:**

- `/config/byd_hvs_logger/` mit Tagesarchiv und BMS-Log. **1.x nutzt denselben Ordner.** Nur löschen, wenn du die Daten
  nicht mehr brauchst. Tageslogs in einem eigenen Ordner bleiben dort.
- einige kleine Dateien `byd_hvs_manager…` in `/config/.storage/`. Sie stören nicht. Richtest du die
  Integration neu ein, macht sie dort weiter.
- die Langzeitstatistik. **Entwicklerwerkzeuge → Statistik** bietet sie zum Löschen an, sobald es die Sensoren nicht
  mehr gibt.
- byd_hvs und fronius_modbus. Das sind eigene Integrationen.
