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

- Home Assistant 2024.11 oder neuer.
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
   bleiben: Geladen wird die Fassung aus 2.0.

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
| Bremsen | „Lade-Bremse“, „Entlade-Bremse“ |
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

## 7. Zurück zu 1.x

**Eine Funktion:** Stufe auf „Aus“, die alte Automation wieder an.

**Ganz zurück:**
1. Fronius Battery Manager **löschen** (Geräte & Dienste → ⋮ → Löschen).
2. BYD HVS/HVM Logger wieder **aktivieren**. Er hat danach alle alten Entitäten wieder. Der Verlauf bleibt.
3. „Akku – BMS-Log lesen“ und die alten Automationen wieder einschalten.
4. Wenn du willst: den Ordner `custom_components/fronius_battery_manager` löschen und neu starten.

## 8. Nach jedem Update

1. Home Assistant **neu starten**. Integration und Karten kommen erst mit dem Neustart.
2. Die Seite im Browser neu laden.
3. Prüfen:
   - **Version von 2.0:** Geräte & Dienste → Fronius Battery Manager → Gerät, Zeile „Version …“.
   - **Version der Karten:** Akku-Zellen → „Akku-Info“, z. B. „Akku-Zellen 0.37.0“.

Zeigt „Akku-Info“ noch die alte Version: Strg+F5 (Mac: Cmd+Shift+R). In der Companion-App: „Frontend-Cache
zurücksetzen“ in den Einstellungen der App.

## 9. Wenn etwas nicht klappt

- **Einstellungen → Reparaturen:** 2.0 meldet dort, was fehlt (byd_hvs, Modul-Sensoren, Balancing, Adresse, Ziel für
  Meldungen) und welche alte Automation noch doppelt läuft. Die Hinweise verschwinden von selbst, wenn es passt.
- **Logbuch:** Was die Steuerung getan hat, oder bei „Nur beobachten“ getan hätte.
- **Diagnose:** Geräte & Dienste → Fronius Battery Manager → ⋮ → **Diagnose herunterladen**. Die Adresse des Akkus
  und das Ziel der Meldungen sind darin geschwärzt.

Fehler und Fragen: [Issues](https://github.com/jdeixi/ha-fronius-battery-manager/issues).
