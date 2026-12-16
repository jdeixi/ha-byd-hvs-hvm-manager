# Fronius Battery Manager – Anleitung

> **In Entwicklung.** Es gibt nur Vorabversionen (2.0.0bN). Keine davon ist bisher an einer echten Anlage gelaufen.
> Wer 1.x nutzt, bleibt bis 2.0.0 bei 1.x.

English: [guide.md](guide.md)

**Inhalt**
1. [Was 2.0 ist](#1-was-20-ist)
2. [Voraussetzungen](#2-voraussetzungen)
3. [Installieren](#3-installieren)
4. [Umzug von 1.x](#4-umzug-von-1x)
5. [Funktionen einschalten](#5-funktionen-einschalten)
6. [Aufräumen](#6-aufräumen)
7. [Zurück zu 1.x](#7-zurück-zu-1x)
8. [Nach jedem Update](#8-nach-jedem-update)
9. [Wenn etwas nicht klappt](#9-wenn-etwas-nicht-klappt)
10. [Alles entfernen](#10-alles-entfernen)

## 1. Was 2.0 ist

Eine Integration statt vieler Teile. Sie ersetzt aus 1.x die Begleit-Integration, das Karten-Paket und die
Blueprints:

- **Akku-Daten:** Abfrage von byd_hvs, BMS-Log, Tagesarchiv, Tageslogs, Kennzahlen.
- **Karten:** kommen mit der Integration. Du trägst keine Ressource ein.
- **Warnungen:** Zell- und Frühwarnung ohne Blueprint.
- **Steuerung:** alle Funktionen der Steuer-Blueprints von 1.x, in Python. Geschrieben wird über fronius_modbus.

Jede Funktion hat eine **Stufe**:
- **Aus:** tut nichts.
- **Nur beobachten:** schreibt nichts und schickt nichts. Ins Logbuch kommt, was 2.0 getan hätte.
- **Aktiv:** schaltet den Wechselrichter.

**Im Übergang** arbeitet die Steuerung noch auf den Helfern von 1.x (Akku-Modus, Ziel-Ladestand, Schalter …). Die
Akku-Steuerungs-Karte liest sie auch. Darum braucht 2.0 im Moment das Helfer-Paket von 1.x.

## 2. Voraussetzungen

- Home Assistant 2024.11 oder neuer: HA OS, Container oder Core ([was bei Container und Core anders ist](#ha-container-oder-core)).
- Die Integration **byd_hvs**, mit den Modul-Sensoren („Module zusammenfassen“) und dem Balancing-Sensor.
- Für die Steuerung: die Integration **fronius_modbus** und das Helfer-Paket von 1.x.
- Für das Tagesarchiv: der Recorder von HA (SQLite, MariaDB oder PostgreSQL). Er läuft normalerweise schon.

Beim Einrichten prüft der Dialog das und zeigt ✓ (gefunden), ✗ (fehlt) oder – (noch nicht prüfbar). Einrichten geht
auch mit ✗. Die Integration erinnert dich dann unter **Einstellungen → Reparaturen** daran.

## 3. Installieren

Das Repository ist noch nicht öffentlich. Sobald es das ist:

1. **Marketplace** → ⋮ → **Benutzerdefinierte Repositories** → Adresse dieses Repositorys, Typ **Integration**.
2. „Fronius Battery Manager“ herunterladen.
3. Home Assistant neu starten.

Ohne Marketplace: den Ordner `custom_components/fronius_battery_manager` nach `/config/custom_components/` kopieren und
neu starten.

**Hast du 1.x?** Dann weiter bei [Umzug von 1.x](#4-umzug-von-1x). Sonst:

4. **Einstellungen → Geräte & Dienste → Integration hinzufügen** → „Fronius Battery Manager“.
5. Abfrageintervall, BMS-Log und, wenn du willst, die Adresse des Akkus eintragen → **Absenden**.

### HA Container oder Core

2.0 läuft auch mit Home Assistant **Container** (Docker) und **Core**. Anders ist nur:

- **Ohne Marketplace kopieren:** `/config` ist bei Container der Ordner am Rechner, den `docker-compose.yml` unter
  `volumes` einbindet (z. B. `./config:/config`), bei Core der Konfigurationsordner von Home Assistant. Dort nach
  `custom_components/` kopieren, z. B. mit dem Datei-Explorer oder `scp`.
- **Tageslogs auf einem NAS:** Den Menüpunkt **Netzwerkspeicher** gibt es ohne Add-ons nicht. Die Freigabe am Rechner
  einhängen und dem Container als Volume geben (z. B. `/mnt/nas/akkulogs:/media/akkulogs`). Unter **Allgemein →
  Tageslogs – Ordner** einen Unterordner eintragen, wie ihn der Container sieht (z. B. `/media/akkulogs/byd`). 2.0
  legt diesen Ordner nicht selbst an. So fällt eine nicht verbundene Freigabe auf. Bei Core: ein Ordner am Rechner, in
  den Home Assistant schreiben darf.
- **Netz:** Das BMS-Log liest 2.0 direkt vom Akku. Der Container muss den Akku im Netz erreichen, wie byd_hvs auch.
  Mit `network_mode: host` wie in der Installationsanleitung von Home Assistant passt das.
- **Alles andere** (Umzug, Funktionen, Karten, Warnungen) geht wie bei HA OS.

## 4. Umzug von 1.x

Der Umzug übernimmt Einstellungen, Zustand und Entitäten der Begleit-Integration von 1.x. Die Entitäten behalten ihre
IDs. Verlauf, Statistik, Dashboards und deine Automationen laufen weiter.

1. Automation **„Akku – BMS-Log lesen“** ausschalten, falls du sie hast (Paketteil bmslog von 1.x). Sonst lesen zwei
   Stellen das BMS-Log.
2. **Einstellungen → Geräte & Dienste → BYD HVS/HVM Logger** → ⋮ → **Deaktivieren**. Nicht löschen: Nur aus einer
   deaktivierten 1.x kann 2.0 übernehmen.
3. **Integration hinzufügen** → „Fronius Battery Manager“. Es erscheint **„Von 1.x übernehmen“**. Den Haken lassen →
   **Absenden**.
4. Die Seite im Browser neu laden. Die Karten kommen jetzt aus der Integration. Das Karten-Paket von 1.x darf vorerst
   bleiben: Geladen wird die Fassung aus 2.0. Wann es weg kann, steht unter [Aufräumen](#6-aufräumen).

Danach gilt:
- Die Warnungen übernehmen Schwellen, Ziel und Link aus deinen Blueprint-Automationen „Zellwarnung“/„Frühwarnung“,
  wenn es je genau eine gibt. Ihre Stufe bleibt **„Beobachten (nichts senden)“**.
- Alle Funktionen der Steuerung stehen auf **„Aus“**. Ihre Dialoge bieten die Werte deiner alten Automationen als
  Vorgabe an.
- Tagesarchiv und BMS-Log-Dateien bleiben, wo sie sind.
- 1.x nicht wieder einschalten. Tust du es doch, hält 2.0 an, damit nie beide den Akku abfragen.

## 5. Funktionen einschalten

**Einstellungen → Geräte & Dienste → Fronius Battery Manager → Konfigurieren.** Das Menü hat einen Eintrag je
Funktion. Für jede Funktion:

1. Stufe **„Nur beobachten“**. Ein paar Tage lang im Logbuch vergleichen, was 2.0 getan hätte und was die alte
   Automation getan hat.
2. Die alte Automation ausschalten (**Einstellungen → Automationen & Szenen**). Noch nicht löschen.
3. Stufe **„Aktiv“**.

Ist die alte Automation noch an, bleibt 2.0 beim Beobachten. Unter **Reparaturen** steht dann, welche es ist. So
schalten nie zwei Stellen den Wechselrichter.

**Die Stufe in der Akku-Steuerungs-Karte gilt weiter.** Im Übergang liest 2.0 die Helfer von 1.x, auch die Stufe, die
du in der Karte stellst (z. B. Vollladen „Aus / Nur erinnern / Aktiv“). Sie wirkt wie bei 1.x: Steht sie auf „Aus“, tut
auch 2.0 nichts. Die Stufe im Menü sagt, ob 2.0 die Funktion ausführt.

**Was die Karte zeigt:** Die Akku-Steuerungs-Karte (ab 0.39.0, in dieser Fassung 0.46.0) fragt 2.0, ob es eine
Funktion ausführt. Die Zeile der Funktion sagt dann zum Beispiel „In 2.0 aus – schaltet nichts“, „2.0 auf Beobachten –
schaltet nicht“ oder „2.0 beobachtet nur – alte Automation an“. Der Hinweis darunter nennt den Weg ins Menü. Steht die
Stufe in der Karte auf „Aus“, zeigt sie nichts davon. Was 2.0 getan hat, steht im Logbuch. Ihre Einrichtung
(Automationen aus den Blueprints von 1.x anlegen) ist unter 2.0 aus, ab Paket 1.53.1 / Akku-Steuerung 0.41.1. Siehst du
trotzdem die Zeile „Einrichtung: Die Automation fehlt für …“, ist eine ältere Karte geladen: dem Fenster nicht folgen.

**Helfer mit anderem Namen:** Hast du in einem Dialog von 2.0 einen Helfer mit eigenem Namen eingetragen (z. B. deine
Ladeleistung statt `input_number.akku_ladeleistung`), meldet 2.0 das der Karte. Ab Akku-Steuerung 0.46.0 (Paket 1.58.0)
liest und stellt sie dann genau diesen Helfer, und „Helfer anlegen“ bietet den ersetzten nicht mehr an. Das gilt für Admins; für andere ist die Karte ohnehin nur zum Ansehen
(außer mit `admin_only: false`). Tragen zwei Dialoge für dieselbe Vorgabe verschiedene Helfer ein, bleibt die Karte bei
der Vorgabe und zeigt einen Hinweis.

**Ausnahme Warnungen:** Ihre mittlere Stufe heißt „Beobachten (nichts senden)“. Bei „Aktiv“ senden sie, auch wenn die
alten Warn-Automationen noch an sind. Dann kommt jede Meldung doppelt, und **Reparaturen** nennt die alten. Darum
erst die alten ausschalten.

Fang mit der **Akku-Steuerung** an. Sie schaltet den Wechselrichter nach dem Akku-Modus. Andere Funktionen, z. B.
Laden & Halten, setzen nur den Akku-Modus.

| Menü | ersetzt die Automation aus 1.x |
|---|---|
| Zell- und Frühwarnung | „BYD-Akku – Zellwarnung“, „BYD-Akku – Frühwarnung“ |
| Akku-Steuerung | „Akku-Steuerung“ |
| Laden & Halten | „Laden & Halten“, „Ladesperre beim Halten“ |
| Bremsen | „Lade-Bremse“, „Entlade-Bremse“, „Lade-Grenze“ (ab 1.x 1.53.0) |
| Vollladen | „Vollladen“ |
| Sanftes Netzladen | „Sanftes Netzladen“ |
| Zeitplan | „Zeitplan“ |
| Netzziel | „Spitzen kappen und Einspeisen“ |
| Lastspitzen | „Lastspitzen“ |
| Reserve nachführen | „Reserve nachführen“ |
| Winter-Schonung | „Winter-Schonung“ |
| Kalibrierhilfe | „Kalibrierhilfe“ |
| Ausgleichs-Halten | „Ausgleichs-Halten“ |
| Knöpfe in Meldungen | „Akku – Knöpfe in Meldungen“ |
| Wochenbericht | „Akku – Wochenbericht“ |
| Netzladen nach Strompreis | – (neu in 2.0) |

**Lade-Grenze:** Sie braucht die drei Helfer aus der Helfer-Datei von 1.x ab 1.53.0 (Stufe, Werte, Merker der
Lade-Grenze). 2.0 legt keine Helfer an. PV-Ladebegrenzung und Akku-Leistung stellst du im selben Dialog im Abschnitt
Lade-Bremse ein, auch wenn die Lade-Bremse aus bleibt. Stufe und Werte (Leistung, ab Ladestand, immer) stellst du in
der Akku-Steuerungs-Karte.

**Handbetrieb (ab 1.x 1.56.0):** Zum Probieren von Hand, z. B. direkt in fronius_modbus. Solange der Helfer „Akku
Handbetrieb bis“ in der Zukunft liegt, stellt die Akku-Steuerung den Steuermodus und die Netz-Lade-/Entladeleistung
nicht zurück. Im Logbuch steht höchstens alle 30 Minuten, was sie sonst korrigiert hätte. Akku-Modus, Ziel und
Höchstdauer gelten weiter, die anderen Funktionen laufen weiter. Ist die Zeit um, korrigiert die nächste Prüfung wieder.
Der Helfer kommt aus der Helfer-Datei von 1.x ab 1.56.0, im Dialog „Akku-Steuerung“ steht er unter „Helfer“. Die Karte
zeigt ab 0.45.0 auf der Seite „Steuerung“ den Kasten „Handbetrieb“ auch unter 2.0: „1 h“, „4 h“ und „Beenden“ setzen
genau den Helfer, den 2.0 liest. Der Kasten erscheint nur für Admins und nur, solange die Akku-Steuerung in 2.0 nicht
auf „Aus“ steht. Ohne Karte stellst du den Helfer unter **Einstellungen → Geräte & Dienste → Helfer**.

### Netzladen nach Strompreis (neu, nicht erprobt)

Neu in 2.0, ohne Vorbild in 1.x und **noch an keiner Anlage gelaufen**. Ab Werk „Aus“. Für dynamische Stromtarife: Ist
die PV-Prognose schwach, lädt der Akku in der Nacht im billigsten Block aus dem Netz.

Du brauchst:

- einen **Strompreis-Sensor mit Preisliste** als Attribut. Erkannt werden Nord Pool (aus dem Marketplace), EPEX Spot
  (auch für aWATTar, smartENERGY, Tibber), ENTSO-e, Energi Data Service, Frank Energie und Amber. Nord Pool und Tibber
  aus Home Assistant selbst haben keine Liste.
- eine **PV-Prognose in kWh** für heute und/oder morgen.
- **Laden & Halten** und die **Akku-Steuerung** müssen laufen (in 2.0 oder als alte Automationen). Diese Funktion setzt
  nur Ziel, „Halten bis“ und den Schalter „Laden & Halten“, nie den Wechselrichter.

So arbeitet sie: Zu Beginn des Fensters (Vorgabe 22:00–06:00) rechnet sie einmal den Plan, den billigsten Block (Vorgabe
3 h am Stück). Geladen wird nur, wenn die Prognose unter der Grenze liegt (Vorgabe 10 kWh) und der Block mindestens 20 %
billiger ist als das Mittel der Preise danach. Am Blockbeginn startet sie Laden & Halten mit dem Ziel (Vorgabe 80 %) bis
zum Blockende. Danach steht das Ziel wieder wie vorher, sobald der Akku-Modus „Automatik“ ist. Sie setzt aus, wenn Laden
& Halten schon läuft, der Akku-Modus nicht „Automatik“ ist, Notstrom erkannt ist, die Kalibrierhilfe eingreift, das
Vollladen fällig ist, der Zeitplan die Stunden belegt oder der Ladestand das Ziel schon hat. Jede Entscheidung steht im
Logbuch unter „Netzladen nach Strompreis“.

Zusammenspiel: Winter-Schonung, Zeitplan und Ausgleichs-Halten starten ebenfalls Laden & Halten. Läuft es schon, setzt
die jeweils andere aus – nie zwei auf einmal. Die Lade-Grenze wirkt nur beim Laden aus PV im Modus „Automatik“, beim
Netzladen schreibt sie nichts. Fällt der Steuermodus zurück, meldet das die Akku-Steuerung wie sonst auch.

Nach dem Halten stellt jede dieser Funktionen das alte Ziel zurück, ebenso „Modul nachrüsten“ in der Karte. Das wartet,
solange der Akku aus dem Netz lädt oder du „Entladen“ gewählt hast:

- Beginnt das Vollladen genau am Ende des Haltens, lädt es den Akku zuerst voll.
- Wählst du gleich danach „Entladen“, entlädt der Akku bis zum Ziel des Haltens.
- Erst dann steht das alte Ziel wieder da, beim Ausgleichs-Halten auch die Stufe „Nur beobachten“.
- Änderst du das Ziel dabei selbst, bleibt deines. Nur nach „Modul nachrüsten“ kommt am Ende das alte zurück.

Die Stufe stellst du im Menü oder in der Auswahl „Netzladen nach Strompreis“ am Gerät. Die Akku-Steuerungs-Karte kennt
die Funktion noch nicht. Erst ein paar Nächte **„Nur beobachten“**: Das Logbuch zeigt den Plan, „würde starten“ und
„beendet“. Bei „Aktiv“ zeigt dazu die versteckte Entität „Netzladen nach Strompreis Merker“ den Stand (Beginn, Ende,
Ziel, Preis, Grund).

### Experimentelle Sensoren

Sie sind ab Werk deaktiviert. Zum Ausprobieren: **Einstellungen → Geräte & Dienste → Fronius Battery Manager →
Entitäten** → Sensor anklicken → ⚙ → **Aktivieren**. Nach etwa 30 Sekunden zeigt die Karte Akku-Zellen im Modulkasten
eine Zeile mit der Marke „exp.“. Wieder aus: dort ⚙ → „Aktiviert“ aus → Aktualisieren.

- **Ausgleich aufgeholt (experimentell):** wie viel ein Modul in 30 Tagen durch das Ausgleichen aufgeholt hat, z. B.
  „30 T +1,8 Ah“. Gerechnet aus den Ausgleichsminuten im Tagesarchiv, keine Messung.
- **Rückstand je Modul (experimentell):** wie viel Ladung ein Modul weniger hat als der Median der Module seines
  Turms, z. B. „1,0 Ah ±0,5“ oder „gleichauf“. Erst nach dem Aktivieren lernt 2.0 den Widerstand jeder Zelle aus
  Stromsprüngen (stündlich, aus dem Recorder) und misst beim nächsten Laden durch etwa 60 % mit höchstens 6 A. Bis
  dahin steht dort „lernt 47/100“ oder „wartet“. Direkt nach dem Aktivieren steht etwa 3 Minuten „noch offen“,
  während eines Laufs „rechnet …“; „Fehler“ oder „keine Daten“ erklärt der Tooltip. Nur an einer HVS geprüft.
  Je öfter abgefragt wird, desto schneller lernt er: am besten „⏱ Abfrage“ unten in der Karte auf 20 s stellen (nur
  Admins), mit 60 s dauert es etwa doppelt so lange. Kommen die Werte seltener als alle 80 s, lernt er nicht. Dann steht
  dort „Abfrage zu selten“ oder, wenn schon 20 s eingestellt sind, „Auslesen zu lang“.
  Mit der Zeit lernt 2.0 auch, ob ein Modul jeden Tag etwas mehr Ladung verliert als die anderen (**Dauerverlust**), und
  rechnet das zwischen zwei Messungen mit ein. Das braucht mindestens 5 Messungen über 21 Tage und ein klares Ergebnis;
  bis dahin steht im Modul-Fenster „Dauerverlust: lernt, Tag 6/21“ (nach 21 Tagen „lernt, 3/5 Messungen“ oder „noch
  unklar“) und an der Rechnung ändert sich nichts. Danach steht dort zum
  Beispiel „Dauerverlust 35 mAh/Tag“ oder „kein Dauerverlust“. Gleicht der Akku jeden Tag gleich viel aus, bleibt es
  bei „noch unklar“.

Mehr dazu im [README von 1.x](https://github.com/jdeixi/ha-byd-hvs-hvm-logger/blob/main/README.de.md) (Karte
Akku-Zellen).

## 6. Aufräumen

Im Menü steht **„Aufräumen nach dem Umzug von 1.x (nur Übersicht)“**. Es zeigt je Funktion deine alten Automationen
mit einem Urteil:

- **kann gelöscht werden:** Es geht nichts verloren.
- **erst den Dialog … einmal speichern:** Ihre Werte stehen schon im Dialog, sind aber noch nicht gespeichert.
- **selbst vergleichen** oder **selbst prüfen:** Die Liste kann es nicht sicher sagen. Der Grund steht dabei.
- **ausschalten / noch nötig:** Sie läuft noch.
- **ohne Blueprint von 1.x – selbst prüfen:** eine eigene Automation, die die Liste nicht beurteilen kann.

Dazu kommen die Blueprint-Dateien von 1.x und wie viele Automationen sie noch benutzen. Die Liste ändert und löscht
nichts. Löschen tust du selbst. Die **Helfer von 1.x** bleiben: 2.0 liest sie.

**Karten-Paket von 1.x:** Hat ein Browser es seit dem letzten Start von HA zusätzlich geladen, steht es in der Liste,
mit Fassung und Uhrzeit. Es kann dann weg (Marketplace → Karten-Paket → ⋮ → Entfernen). Für den Weg zurück zu 1.x
brauchst du es wieder. Erkannt wird das Karten-Paket ab 1.x v1.49.0, nicht ältere und nicht einzeln eingetragene
Karten. Steht dort nichts, ist also nicht sicher, dass keins geladen wird.

## 7. Zurück zu 1.x

**Eine Funktion:** Stufe auf „Aus“, die alte Automation wieder an.

**Ganz zurück:**
1. Fronius Battery Manager **löschen** (Geräte & Dienste → ⋮ → Löschen).
2. BYD HVS/HVM Logger wieder **aktivieren**. Er hat danach alle alten Entitäten wieder. Der Verlauf bleibt. Was du
   selbst aus- oder eingeschaltet hattest (z. B. einen experimentellen Sensor), steht danach wieder wie ab Werk.
3. „Akku – BMS-Log lesen“ und die alten Automationen wieder einschalten.
4. Hast du das Karten-Paket von 1.x entfernt: im Marketplace wieder herunterladen (von Hand: wieder als Ressource
   eintragen). Ohne 2.0 kommen die Karten nur von dort.
5. Wenn du willst: den Ordner `custom_components/fronius_battery_manager` löschen und neu starten.

## 8. Nach jedem Update

1. Home Assistant **neu starten**. Integration und Karten kommen erst mit dem Neustart.
2. Die Seite im Browser neu laden.
3. Prüfen:
   - **Version von 2.0:** Geräte & Dienste → Fronius Battery Manager → Gerät, Zeile „Version …“.
   - **Version der Karten:** Akku-Zellen → „Akku-Info“, z. B. „Akku-Zellen 0.51.1“. Der Knopf „Paket“ (Akku-Zellen und
     Akku-Steuerung) zeigt die Fassung jeder Karte im Browser. Unter 2.0 bleiben dort die Spalte „Server“ und „Karten
     geladen über“ leer – 2.0 lädt die Karten selbst. Die Zeile „Blueprints“ steht unter 2.0 grau da („nicht gebraucht“,
     ab Akku-Zellen 0.45.0).

Zeigt „Akku-Info“ noch die alte Version: Strg+F5 (Mac: Cmd+Shift+R). In der Companion-App: „Frontend-Cache
zurücksetzen“ in den Einstellungen der App.

## 9. Wenn etwas nicht klappt

- **Einstellungen → Reparaturen:** 2.0 meldet dort, was fehlt (byd_hvs, Modul-Sensoren, Balancing, Adresse, Ziel für
  Meldungen) und welche alte Automation noch doppelt läuft. Die Hinweise verschwinden von selbst, wenn es passt.
- **Logbuch:** Was die Steuerung getan hat, oder bei „Nur beobachten“ getan hätte.
- **Fahrplan zeigt „Keine Prognose: Der Akku entlädt sich, aber …“:** In Home Assistant fehlen dem Akku Werte.
  Einstellungen → Dashboards → Energie, Abschnitt „Heimspeicher“: je ein Zähler für Entladen und Laden, nicht
  vertauscht, nicht zweimal derselbe. Nach neuen Zählern dauert es gut eine Woche, bis die Prognose wiederkommt.
- **Diagnose:** Geräte & Dienste → Fronius Battery Manager → ⋮ → **Diagnose herunterladen**. Die Adresse des Akkus
  und das Ziel der Meldungen sind darin geschwärzt.

Fehler und Fragen: [Issues](https://github.com/jdeixi/ha-fronius-battery-manager/issues).

## 10. Alles entfernen

Am besten in dieser Reihenfolge.

1. **Steuerung stilllegen:** In der Akku-Steuerungs-Karte den Modus auf **„Automatik“**, Laden & Halten aus. Warten,
   bis der Speicher-Steuermodus des Wechselrichters auf `auto` steht und die Notstromreserve ihren gewohnten Wert hat.
   Dann im Menü jede Funktion auf **„Aus“**. Löschen allein stellt nichts zurück: Der Wechselrichter bleibt, wie ihn
   2.0 zuletzt gestellt hat.
2. **Karten:** von den Dashboards nehmen, ein Dashboard „BYD Akku“ löschen (Einstellungen → Dashboards). Die Karten
   kommen mit der Integration. Ohne sie zeigt das Dashboard an ihrer Stelle einen Fehler.
3. **Integration löschen:** Einstellungen → Geräte & Dienste → Fronius Battery Manager → ⋮ → **Löschen**. Ihre
   Entitäten, das Gerät und ihre Hinweise unter Reparaturen verschwinden damit.
4. **Dateien:** im Marketplace „Fronius Battery Manager“ → ⋮ → **Entfernen**. Ohne Marketplace den Ordner
   `custom_components/fronius_battery_manager` löschen. Dann neu starten.
5. **Was bleibt:**
   - `/config/byd_hvs_logger/` mit Tagesarchiv und BMS-Log. **1.x nutzt denselben Ordner.** Nur löschen, wenn du
     auch 1.x nicht mehr nutzt und die Daten nicht mehr brauchst. Tageslogs in einem eigenen Ordner bleiben dort.
   - in `/config/.storage/` bis zu vier kleine Dateien `fronius_battery_manager.…` (Stand von BMS-Log, Tagesarchiv,
     Warnungen und „Rückstand je Modul“; es gibt nur die, die du benutzt hast). Sie stören nicht. Richtest du 2.0 neu
     ein, macht es dort weiter.
   - Langzeitstatistik und Logbuch. Die Statistik bietet **Entwicklerwerkzeuge → Statistik** zum Löschen an, sobald
     es die Sensoren nicht mehr gibt.
   - die Helfer von 1.x, byd_hvs und fronius_modbus. Sie gehören nicht zu 2.0. 1.x entfernen:
     [Anleitung von 1.x](https://github.com/jdeixi/ha-byd-hvs-hvm-logger/blob/main/docs/anleitung.md#alles-wieder-entfernen).
