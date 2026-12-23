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

Anzeigen und Warnen lesen nur den Akku. Im Programm spricht nichts gegen einen anderen Wechselrichter, ausprobiert hat es
noch niemand.

## Voraussetzungen

- Home Assistant **2024.11 oder neuer**: HA OS, Container oder Core
  ([was bei Container und Core anders ist](#ha-container-oder-core)).
- BYD Battery-Box Premium **HVS oder HVM**. Der Akku (BMU) ist im Heimnetz erreichbar, unter derselben Adresse wie für
  BYD Be Connect.
- Die Integration **byd_hvs** (Schritt 1).
- Für die Steuerung: ein Fronius **GEN24 Plus** und die Integration **fronius_modbus**
  ([Einzelheiten](steuerung.md#voraussetzungen)).
- Für Statistik, Bilanz und Fahrplan: das **Energie-Dashboard** von Home Assistant mit Solar, Netz und Akku.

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
   - **Module zusammenfassen** einschalten. Ohne das gibt es keine Zelldaten, und die Karten bleiben leer.
   - Das **Abfrageintervall** von byd_hvs ab Werk lassen (600 s). Wie oft die Werte kommen, stellst du in 2.0 ein
     (Vorgabe 30 s). Hast du es früher auf 30 bis 60 s gestellt: zurück auf 600 s, sonst wird der Akku doppelt gefragt.
4. **Balancing-Sensor einschalten:** bei byd_hvs auf **Entitäten** → „Tower 1 Balancing Status“ → ⚙ → **Aktiviert**.
   Bei mehreren Türmen je Turm einer. Ohne ihn zeigen die Karten nicht, welche Zellen gerade ausgeglichen werden.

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

| Frühwarnung prüft einmal am Tag (09:00) | Vorgabe |
|---|---|
| das schwächste Modul liegt tief | unter −150 mV (gesund: −5 bis −20 mV) |
| es wird schlechter | um mehr als 40 mV in 30 Tagen |
| der Ladestand springt, wenn der Akku leer wird | ab 10 Prozentpunkten |
| die nutzbare Kapazität ist klein | unter 70 % der Nennkapazität |

Jede Schwelle lässt sich im selben Dialog ändern. Bei der Frühwarnung schaltet 0 eine Prüfung ab. Sie braucht das
Archiv, also ein paar Tage Geduld.

## Archiv, BMS-Log und Zähler

**Schritt 5.** Archiv und BMS-Log laufen schon. Unter **Konfigurieren → Allgemein** lohnt sich ein Blick auf diese
Felder:

**Tagesarchiv.** Home Assistant merkt sich Einzelwerte meist nur 10 Tage. Das Archiv sichert jede Nacht den Vortag nach
`/config/byd_hvs_logger/archiv/`. So kannst du auch alte Tage abspielen, und „Verlauf & Bericht“ bekommt seine Werte. Ob
es läuft, zeigt der Sensor **Tagesarchiv**: Dort steht der neueste Tag, also gestern. Der Knopf **Tagesarchiv jetzt
schreiben** holt fehlende Tage der letzten 9 Tage nach.

**BMS-Log.** Der Akku führt ein eigenes Ereignislog: Laden, Ausgleich, Kalibrierung, Fehler. Die Integration liest es
alle 3 Stunden. Dafür braucht sie die **Adresse des Akkus**. Ansehen: Knopf „BMS-Log“ in der Akku-Karte.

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

## Akku-Steuerung

**Schritt 6, nur mit Fronius GEN24 Plus.** Ab Werk ist alles aus, und nichts schreibt in den Wechselrichter. Der Weg in
Kurzform:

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
Sensor anklicken → ⚙ → **Aktiviert**. Nach etwa 30 Sekunden zeigt die Karte Akku-Zellen im Modulkasten eine Zeile mit
der Marke „exp.“.

**Ausgleich aufgeholt:** wie viel Ladung ein Modul in 30 Tagen durch das Ausgleichen aufgeholt hat, z. B. „30 T
+1,8 Ah“. Das ist aus den Ausgleichsminuten gerechnet, nicht gemessen.

**Rückstand je Modul:** wie viel Ladung ein Modul weniger hat als die anderen in seinem Turm, z. B. „1,0 Ah ±0,5“ oder
„gleichauf“. Nur an einer HVS geprüft.

- Der Sensor lernt zuerst den Widerstand jeder Zelle. Das dauert Tage. So lange steht dort „lernt 47/100“.
- Dann misst er beim nächsten Laden durch etwa 60 % mit höchstens 6 A. Bis dahin steht dort „wartet“.
- Er lernt am schnellsten, wenn in der Karte unten **⏱ Abfrage** auf 20 s steht. Mit 60 s dauert es etwa doppelt so
  lange. Kommen die Werte seltener als alle 80 s, lernt er nicht. Dann steht dort „Abfrage zu selten“ oder „Auslesen zu
  lang“.
- Nach mindestens 5 Messungen über 21 Tage weiß er auch, ob ein Modul jeden Tag mehr Ladung verliert als die anderen
  („Dauerverlust 35 mAh/Tag“).

## Andere Wechselrichter (Test)

Für Fronius gibt es hier nichts zu tun. Einen **SMA**-, **Kostal-Plenticore**- oder **Sungrow**-Wechselrichter kann
2.0 testweise **nur lesen**: Ladestand und Leistungen. Es schreibt nichts an den Wechselrichter (einzige Ausnahme: der
Gerätetest für [SMA](#sma-gerätetest-stufe-4-test) und [Kostal](#kostal-gerätetest-stufe-4-test), nur auf Knopfdruck).
Steuern kann 2.0 nur Fronius. Mit Kostal oder SMA kann die Akku-Steuerung testweise **nur beobachten** (siehe
[SMA](#sma) und [Kostal](#akku-steuerung-nur-beobachten-test)). Ob und wie 2.0 einen SMA, Kostal oder Sungrow wirklich
steuert, ist noch offen.

**Ans Vollladen erinnern** kann 2.0 mit Kostal und SMA schon: Im Reiter **Steuerung** die Helfer anlegen, unter
**Konfigurieren → Vollladen** die Stufe **Aktiv** wählen, dann in der Karte bei „Vollladen“ **Erinnern** und die Zahl der
Tage einstellen. War der Akku so lange nicht voll, kommt zur Prüfzeit eine Meldung. Laden kann 2.0 ihn dort nicht.

**Stand der Tests:** Lesen, „Nur beobachten“ und der Gerätetest liefen schon an einem echten Kostal Plenticore und einem
echten SMA Sunny Tripower Smart Energy. Das Lesen eines Sungrow ist bisher nur an einem nachgebauten Gerät ausprobiert.

### SMA

1. Am Wechselrichter Modbus TCP einschalten (meist mit dem Installateur-Zugang). Port meist 502, Gerätenummer meist 3.
2. **Geräte & Dienste → BYD HVS/HVM Manager → Konfigurieren → Wechselrichter** → „SMA – nur lesen (Test)“, Adresse
   eintragen, speichern.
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
Netz-Entladeleistung** an. Sie schreiben nichts. Unter **Konfigurieren → Akku-Steuerung** eintragen (der Dialog schlägt
sie vor), Stufe „Nur beobachten“. Dann im Dashboard „BYD Akku“ → Reiter **Steuerung** die Helfer anlegen ([Helfer
anlegen](steuerung.md#1-helfer-anlegen)). Das Logbuch zeigt dann, was 2.0 schreiben würde, z. B. beim Laden aus dem
Netz „SMA: würde 41259 = 2289, 40793 = 500 W, 40795 = 500 W, … schreiben, alle 30 s neu“. Den Sollwert (40151/40149)
nimmt 2.0 nur bei 41193 = 2507 (Rückfallwert). Die Karte zeigt dabei „Würde aus dem Netz auf … laden“. Zum Schluss
**Jetzt beenden** drücken, von selbst endet der Modus beim Beobachten nicht.

#### SMA-Gerätetest (Stufe 4, Test)

Hier schreibt 2.0 zum ersten Mal an den SMA, **nur auf Knopfdruck und nur, wenn du dabei bist**. Der Test prüft, ob der
Wechselrichter den Befehlen folgt, die „Nur beobachten“ bisher nur ins Logbuch schreibt. Die Akku-Steuerung bleibt dabei
auf „Nur beobachten“.

An einem echten Sunny Tripower Smart Energy 5.0 lief der Test am 22.12.2026 ganz durch. Der Wechselrichter folgte in
sieben von acht Schritten; „Laden sperren“ war abends ohne Sonne nicht prüfbar. Der Akku lag dabei etwa 60 W neben dem
Befehl: 440 W bei „entladen 500 W“, 560 W bei „laden 500 W“. Der Rückfall kam nach gut 5 Minuten. Ob er mehr entlädt,
als das Haus braucht, zeigte dieser Lauf nicht: Das Haus brauchte rund 2 kW.

2.0 schreibt die Betriebsart (41259) und die Lade- und Entladegrenzen (40793–40801). Es erzwingt höchstens 500 W. Den
Sollwert (40149/40151), die Reserve und andere Einstellungen schreibt es nie. Die Schritte, je 2 Minuten:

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

„Nicht prüfbar“ heißt: Der Akku hätte sich ohne Befehl genauso verhalten. „Entladen sperren“ zum Beispiel, wenn er vorher
gar nicht entlud. Am klarsten wird das Ergebnis bei einer gleichmäßigen Last um 1 kW, z. B. abends mit einem Heizlüfter.
„Netzladen“ und „Entladen“ laufen nur mit dem jeweiligen Häkchen. Beim Entladen geht ins Netz, was das Haus nicht braucht.

Vor dem Test:

1. Alles ausschalten, was selbst an den Wechselrichter schreibt: eigene Automationen, ein anderes Modbus-Programm und das
   prognosebasierte Laden im Sunny Home Manager. Sonst überschreiben sich beide.
2. **Konfigurieren → SMA-Gerätetest:** „Gerätetest erlauben“ und „Ich bin beim Test dabei …“ anhaken, bei Bedarf Netzladen
   und Entladen erlauben, speichern. 2.0 legt dann zwei Knöpfe und den Sensor **SMA-Gerätetest** an.

Der Test:

1. Knopf **SMA-Lese-Probe starten**, warten bis „bestanden“.
2. Innerhalb von 10 Minuten Knopf **SMA-Gerätetest starten** (nur Admins). Er startet nur bei 30–80 % Ladestand und wenn der
   Wechselrichter Vorgaben von außen annimmt (31061). Sonst sagt eine Meldung, was fehlt.
3. Mit der Vorgabe dauert der Test höchstens rund 22 Minuten. Der Sensor zeigt den Schritt, die Attribute das Protokoll mit den
   gemessenen Leistungen, das Logbuch jeden Schritt.
4. **SMA-Gerätetest abbrechen** hört sofort auf. Danach schreibt 2.0 höchstens einmal „Automatik, Grenzen offen“ und dann
   nichts mehr. Genauso, wenn der Ladestand unter 25 % oder über 85 % geht, der Wechselrichter einen Befehl ablehnt,
   zweimal hintereinander kein Messwert kommt, der Akku mit mehr als dem Doppelten des Befehls lädt oder entlädt oder HA
   neu lädt. Wirken schon die offenen Grenzen im ersten Schritt nicht, schreibt 2.0 gar nichts mehr; der Wechselrichter
   regelt dann nach seiner Rückfallzeit wieder selbst.
5. Nach dem Test das Häkchen „Gerätetest erlauben“ wieder herausnehmen und die eigenen Automationen einschalten.

Bitte das Protokoll (Attribut `protokoll` des Sensors) melden. Eine Seriennummer liest 2.0 nicht.

### Kostal Plenticore

1. Im Web-Portal des Wechselrichters „Modbus / SunSpec (TCP)“ einschalten. Port 1502, Gerätenummer (Unit-ID) meist 71.
2. **Geräte & Dienste → BYD HVS/HVM Manager → Konfigurieren → Wechselrichter** → „Kostal Plenticore – nur lesen
   (Test)“, Adresse eintragen, speichern. Steht bei Port noch 502 oder bei der Gerätenummer noch 3, nimmt 2.0 selbst
   1502 bzw. 71.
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
  „Modbus“. Zum Steuern bräuchte es später diese Einstellung, meist mit dem Installateur-Zugang. `steuerung_unbekannt`
  = ließ sich nicht lesen (ältere Firmware; ein Plenticore der ersten Generation mit UI 01.30.12092 liest es).
  `byte_reihenfolge` = der Ladestand mit Kommastelle passt nicht zum ganzen Ladestand, die Byte-Reihenfolge stimmt
  vermutlich nicht. Zähler- und AC-Leistung bleiben dann leer. Bitte melden.
  `soc_weicht_ab` = Ladestand von Kostal und byd_hvs liegen mehr als 10 Punkte auseinander.

#### Akku-Steuerung nur beobachten (Test)

Mit Kostal kann die [Akku-Steuerung](steuerung.md) schon mitlaufen, **ohne etwas zu schreiben**. Im Logbuch siehst du,
was 2.0 an den Wechselrichter schicken würde.

1. 2.0 legt dafür drei Entitäten an, die nichts schreiben: **Kostal Speicher-Steuermodus**, **Kostal
   Netz-Ladeleistung** und **Kostal Netz-Entladeleistung** (im Namen steht „Test, schreibt nichts“).
2. **Konfigurieren → Akku-Steuerung:** Die drei Felder sind damit schon ausgefüllt. Stufe **Nur beobachten**,
   speichern. „Aktiv“ nimmt der Dialog mit Kostal nicht an.
3. Dashboard „BYD Akku“ → Reiter **Steuerung** → die Helfer anlegen, wie unter
   [Helfer anlegen](steuerung.md#1-helfer-anlegen).
4. Startest du z. B. **Laden aus Netz**, steht im Logbuch etwa „Kostal: würde 1034 = −500 W schreiben, alle 10 s neu“.
   Am Wechselrichter ändert sich nichts. Die Zeile hängt am Helfer **Akku Modus**, nicht am Gerät „BYD HVS/HVM
   Manager“: in der Aktivität ohne Filter oder beim Helfer nachsehen. Die Karte zeigt „Würde aus dem Netz auf … laden“.
5. Zum Schluss **Jetzt beenden** drücken. Von selbst endet der Modus beim Beobachten nicht.

Lass die anderen Funktionen der Steuerung auf „Nur beobachten“. Einzige Ausnahme ist das Vollladen: Es darf
[dich erinnern](#andere-wechselrichter-test). Steht die externe Batteriesteuerung am Kostal nicht auf
„Modbus“, sagt das Logbuch dazu, dass der Wechselrichter den Befehl ignorieren würde.

#### Kostal-Gerätetest (Stufe 4, Test)

Hier schreibt 2.0 zum ersten Mal an den Kostal, **nur auf Knopfdruck und nur, wenn du dabei bist**. Der Test prüft,
ob der Kostal den Befehlen folgt. Die Akku-Steuerung bleibt dabei auf „Nur beobachten“.

Was 2.0 schreibt: nur die Register 1034 (Sollwert Akku-Leistung, höchstens 500 W), 1038 und 1040 (Lade- und
Entladegrenze). Nie den Mindest-Ladestand (1042), nie Einstellungen. Die Schritte, je 2 Minuten:

| Schritt | 2.0 schreibt | folgt, wenn |
|---|---|---|
| Laden sperren | Ladegrenze 0 W | der Akku nicht mehr lädt |
| Entladen sperren | Entladegrenze 0 W | der Akku nicht mehr entlädt |
| Grenzen 500 W | beide Grenzen 500 W | der Akku mit rund 500 W lädt oder entlädt (475–650 W) |
| Netzladen 500 W | Sollwert −500 W | der Akku mit 250–800 W lädt |
| Entladen 500 W | Sollwert +500 W | der Akku mit 250–800 W entlädt |
| Zurück auf automatisch | nichts mehr | der Kostal nach seiner Wartezeit wieder selbst regelt |

Lädt der Akku vor „Laden sperren“ gar nicht, heißt das Ergebnis „nicht prüfbar“ (beim Entladen genauso). Lag die
Akkuleistung vor dem Test schon nahe an 500 W (200–800 W laden bzw. entladen), sind „Netzladen“ bzw. „Entladen“ nicht
prüfbar: Befolgen sähe dann aus wie Nichtstun. Nachts entlädt der Akku mit der Hauslast. Am klarsten wird das Ergebnis
bei einer gleichmäßigen Last um 1 kW, z. B. einem Heizlüfter. Ziehen während des Tests Wolken durch, wird ein Schritt
ebenfalls „nicht prüfbar“: „Laden sperren“ zum Beispiel, wenn der Akku nach dem Freigeben auch nicht lädt. Ohne das Häkchen „Netzladen ist bei mir erlaubt“ lässt
2.0 den Schritt „Netzladen“ aus.

Vor dem Test:

1. Am Kostal die Batteriesteuerung auf **„Extern über Protokoll (Modbus TCP)“** stellen. Das geht meist nur mit dem
   Installateur-Zugang im Web-Portal. Dort steht auch die **Wartezeit** (Timeout) der externen Steuerung: So lange nach
   dem letzten Befehl regelt der Kostal wieder selbst. Sie steht in den Batterie-Einstellungen direkt unter
   „Batteriesteuerung“ und heißt **„Timeout ext. Batteriesteuerung [s]“**. Das Feld erscheint erst, wenn „Extern über
   Protokoll (Modbus TCP)“ gewählt ist (so am Plenticore G1 mit Oberfläche 01.30, dort z. B. 180 s). In der englischen
   Oberfläche heißt es etwa „Timeout of ext. battery control“. **Nicht** die Wartezeit unter „Netz- und Anlagenschutz →
   Anfahrbedingungen“ nehmen: Die gilt nach einem Netzfehler. 2.0 braucht mindestens 30 Sekunden, weil es alle
   10 Sekunden neu schreibt.
2. Nichts anderes darf gleichzeitig den Akku steuern (evcc, ein anderes Modbus-Programm, Änderungen über die
   Kostal-Integration).
3. **Konfigurieren → Kostal-Gerätetest:** „Gerätetest erlauben“ und „Ich bin beim Test dabei …“ anhaken, die Wartezeit
   aus dem Web-Portal eintragen, speichern. 2.0 legt dann zwei Knöpfe und den Sensor **Kostal-Gerätetest** an.

Der Test:

1. Knopf **Kostal-Lese-Probe starten**, warten bis „bestanden“.
2. Innerhalb von 10 Minuten Knopf **Kostal-Gerätetest starten** (nur Admins). Er startet nur bei 30–80 % Ladestand und mindestens
   5 Punkte über dem Mindest-Ladestand (1042), mit bestätigter Byte-Reihenfolge und wenn die Batteriesteuerung auf Modbus steht. Sonst sagt eine Meldung, was fehlt.
3. Der Test dauert mit der Vorgabe rund 12 Minuten plus die Wartezeit (mit 180 s etwa 15 Minuten). Der Sensor zeigt den Schritt, die Attribute das
   Protokoll mit den gemessenen Leistungen, das Logbuch jeden Schritt.
4. **Kostal-Gerätetest abbrechen** hört sofort auf zu schreiben. Danach schreibt 2.0 genau einmal 1034 = 0 und die
   Grenzen von vorher und dann nichts mehr. Genauso, wenn der Ladestand unter 25 % oder über 85 % geht, der Kostal
   einen Befehl ablehnt, zweimal hintereinander keine Antwort kommt, beim Zurücklesen des Sollwerts (1034) etwas
   anderes steht oder HA neu lädt. Zeigen 1038/1040 beim Zurücklesen etwas anderes, steht das im Protokoll
   (`zurueck_abweichend`), und der Test läuft weiter.
5. Nach dem Test das Häkchen „Gerätetest erlauben“ wieder herausnehmen. Dann verschwinden Knöpfe und Sensor.

Bitte das Protokoll (Attribut `protokoll` des Sensors) melden. Eine Seriennummer liest 2.0 auch hier nicht.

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
   **OK**.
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

### Funktionen umstellen

Für jede Funktion einzeln, am besten zuerst die Akku-Steuerung:

1. Im Menü die Stufe **Nur beobachten** wählen. Ein paar Tage im Logbuch vergleichen, was 2.0 getan hätte und was die
   alte Automation getan hat. Bei Funktionen, die in der Karte auf „Aktiv“ stehen, steht dort beim Öffnen grau „Alte
   Automation steuert, 2.0 beobachtet“. So soll es sein. Akku-Steuerung und Laden & Halten haben diesen Hinweis nicht.
2. Die alte Automation ausschalten (**Einstellungen → Automationen & Szenen**). Noch nicht löschen. Nur, wenn der
   Akku-Modus auf „Automatik“ steht und gerade nichts lädt, hält oder bremst. Sonst beendet es niemand. Beim Netzladen
   warnt die Karte dann, und **Zurücksetzen** beendet es. Mit mehreren Wechselrichtern mit Akku braucht die Warnung die
   Register-Sensoren ([Steuerung](steuerung.md)).
3. Stufe **Aktiv**.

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
langsamem Netz läuft manchmal die alte statt der neuen. Das Fenster „Paket“ zeigt dann einen grauen Hinweis mit dem Weg zum
Entfernen; ältere Karten melden stattdessen jede Karte orange als „mehrfach geladen“.

- Im Marketplace das Karten-Paket öffnen → **Deinstallieren**. Die Ressource nimmt der Marketplace dabei selbst heraus.
- Hattest du die Karten von Hand eingetragen (etwa `/local/…`): unter **Einstellungen → Dashboards → ⋮ → Ressourcen**
  die Zeile mit `ha-byd-hvs-hvm-logger.js` löschen.
- Danach die Seite ganz neu laden (siehe oben).

Hat ein Browser das Paket geladen, nennt es die Liste mit Fassung und Uhrzeit (gemerkt bis zum nächsten Neustart von
Home Assistant). Steht dort nichts, ist nicht sicher, dass keins geladen wird: Erkannt wird es erst ab 1.x v1.49.0.

### Zurück zu 1.x

**Eine Funktion:** Stufe auf „Aus“, die alte Automation wieder an.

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
| ✗ byd_hvs liefert Werte | Ist der Akku im Netz erreichbar? Be Connect und Logger am PC schließen. Nach einem Neustart ein paar Minuten warten. |
| ✗ Modul-Sensoren | byd_hvs → **Konfigurieren** → **Module zusammenfassen** einschalten. |
| ✗ Balancing-Sensor | byd_hvs → **Entitäten** → „Tower 1 Balancing Status“ → ⚙ → **Aktiviert**, je Turm einer. |
| ✗ Recorder | In `configuration.yaml` ist der Recorder abgeschaltet, oder er startet nicht: Einstellungen → System → Protokolle. |
| – | Noch nicht prüfbar. Das klärt sich, sobald die Zeile darüber passt. |

### Karten und Daten

| Problem | Lösung |
|---|---|
| „Custom element doesn't exist“ | Seite neu laden (Strg+F5), in der App den Frontend-Cache zurücksetzen. Hilft das nicht: Läuft BYD HVS/HVM Manager unter Geräte & Dienste? |
| Karte zeigt „Keine Zelldaten“ | Die Karte nennt den Grund. Meist fehlt „Module zusammenfassen“ in byd_hvs. |
| Kacheln oben bleiben leer, die Zellen sind da | Die Karte sagt Admins, welcher Sensor fehlt. „Ausgeschaltet“: bei byd_hvs unter Entitäten einschalten. Heißt er ganz anders, in der Karte angeben: `entities: { soc: sensor.… }`. |
| „Ausgleich unbekannt“ | Balancing-Sensor einschalten, siehe oben. |
| Werte kommen selten | In der Karte unten **⏱ Abfrage** auf 30 s stellen. |
| byd_hvs ist zeitweise „nicht verfügbar“ | Be Connect oder einen Logger am PC schließen. |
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
| „Kein Akku in den Energie-Einstellungen“ | Einstellungen → Dashboards → Energie, Abschnitt „Heimspeicher“: je ein Zähler für Laden und Entladen. |
| „Keine Strompreise“ | Im selben Dialog beim Netz die Preise für Bezug und Einspeisung eintragen. |
| Fahrplan: „Keine Prognose: Der Akku entlädt sich, aber …“ | Beim Heimspeicher fehlen Werte. Zähler nicht vertauschen und nicht zweimal denselben nehmen. Nach neuen Zählern dauert es gut eine Woche. |

Fragen zur Steuerung: [Wenn die Steuerung nicht tut, was sie
soll](steuerung.md#wenn-die-steuerung-nicht-tut-was-sie-soll).

### Hilfe holen

- **Knopf „Paket“** in der Akku-Karte → **Für Fehlersuche kopieren**. Der Text enthält keine Seriennummer, Adressen oder
  Namen.
- **Diagnose:** Geräte & Dienste → BYD HVS/HVM Manager → ⋮ → **Diagnose herunterladen**. Die Adresse des Akkus und
  das Ziel der Meldungen sind darin geschwärzt.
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
- bis zu vier kleine Dateien `byd_hvs_manager.…` in `/config/.storage/`. Sie stören nicht. Richtest du die
  Integration neu ein, macht sie dort weiter.
- die Langzeitstatistik. **Entwicklerwerkzeuge → Statistik** bietet sie zum Löschen an, sobald es die Sensoren nicht
  mehr gibt.
- byd_hvs und fronius_modbus. Das sind eigene Integrationen.
