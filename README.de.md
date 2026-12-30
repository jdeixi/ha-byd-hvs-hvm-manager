# BYD HVS/HVM Manager – Akku- und Wechselrichter-Steuerung

<!-- ha-marketplace:exclude-start -->
[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5)](docs/anleitung.md#installieren-und-einrichten)
[![Code-Tests](https://img.shields.io/github/actions/workflow/status/jdeixi/ha-byd-hvs-hvm-manager/pruefung.yml?branch=main&label=Code-Tests&logo=github)](https://github.com/jdeixi/ha-byd-hvs-hvm-manager/actions/workflows/pruefung.yml)
[![Vorabversion](https://img.shields.io/github/v/release/jdeixi/ha-byd-hvs-hvm-manager?include_prereleases&label=Vorabversion&color=orange)](https://github.com/jdeixi/ha-byd-hvs-hvm-manager/releases)
[![Home Assistant](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fjdeixi%2Fha-byd-hvs-hvm-manager%2Fmain%2Fhacs.json&query=%24.homeassistant&prefix=%E2%89%A5%20&label=Home%20Assistant&logo=homeassistant&logoColor=white&color=18BCF2)](hacs.json)
[![Lizenz](https://img.shields.io/github/license/jdeixi/ha-byd-hvs-hvm-manager?label=Lizenz)](LICENSE)
[![Sprachen: 12](https://img.shields.io/badge/Sprachen-12-blue)](docs/anleitung.md#sprachen)
[![Spenden: PayPal](https://img.shields.io/badge/Spenden-PayPal-00457C?logo=paypal&logoColor=white)](https://paypal.me/jdeixi)
<!-- ha-marketplace:exclude-end -->

> [!WARNING]
> **In Entwicklung und nicht getestet.** Die Akku-Steuerung hat bisher an keiner echten Anlage gesteuert, nur in
> Test-Installationen mit nachgebauten Geräten. Sie schreibt in deinen Wechselrichter, Fehler sind möglich. Du nutzt
> sie auf eigene Verantwortung.
>
> Für den Alltag nimm bitte 1.x: [Karten](https://github.com/jdeixi/ha-byd-hvs-hvm-logger) und
> [Begleit-Integration](https://github.com/jdeixi/ha-byd-hvs-hvm-logger-integration).

English: [README.md](README.md)

**Früher „Fronius Battery Manager“** (bis 2.0.0b10). Schon im Einsatz? Der
[Umstieg](docs/anleitung.md#umstieg-vom-alten-namen) behält Einstellungen, Verlauf und Entitäten.

Eine Integration für Home Assistant: **BYD-Akku (HVS/HVM) am Fronius GEN24** ansehen, überwachen und steuern. Karten,
Warnungen, Archiv und Steuerung in einem. Ohne YAML, ohne Blueprints, ohne eigene Ressourcen.

**Anderer Wechselrichter?** Den GEN24 Plus braucht nur die Steuerung. Zellen ansehen, Warnungen und Archiv lesen den Akku
direkt. Ohne Fronius läuft 2.0 schon an zwei echten Anlagen, mit Kostal und mit SMA. Warnungen und Archiv sind dort noch
nicht eigens geprüft. Ausnahme in der Steuerung: „Reserve nachführen“ nimmt jede Zahl in %, ungetestet und nicht bei
Sungrow, SMA und GoodWe ([mehr](docs/steuerung.md#reserve-nachführen)).

**SMA, Kostal Plenticore oder Sungrow SH-RT (Test):** 2.0 kann sie lesen. SMA und Kostal kann es auf deinen Befehl
auch steuern: aus dem Netz laden, entladen, Laden oder Entladen sperren. Ab Werk ist das aus. Es geht erst nach einem
Gerätetest, der kurz etwas schreibt, und nur mit deinen Häkchen. Der Gerätetest lief schon an je einem echten Kostal
und SMA. Von Hand gesteuert wurden bisher nur zwei echte SMA: An einem lief kurz das Netzladen, am anderen rund 20
Minuten lang Laden aus dem Netz, Entladen und „Entladen sperren“. Alles hat gewirkt. Alles andere, auch das Steuern
des Kostal, lief nur an nachgebauten Geräten ([mehr](docs/anleitung.md#andere-wechselrichter-test)).

![Energiefluss: die ganze Anlage in einem Bild](docs/bilder/de/56-energiefluss.png)

[Die Karten in Bildern](#die-karten-in-bildern) · [Was du brauchst](#was-du-brauchst) · [Schnellstart](#schnellstart) ·
[Anleitung](#anleitung) · [Hinweise](#hinweise)

## Was es kann

- **Karten:** Energiefluss der ganzen Anlage, jede Zelle des Akkus, ein ganzer Tag zum Abspielen, Verlauf & Bericht,
  Akku-Bilanz, PV-Statistik, Heatmap, Sonnen-Vorschau, Stromverbrauch je Gerät, Grundlast und PV-Ertrag gegen
  Einstrahlung. Ein fertiges Dashboard ist dabei.
- **Zwölf Sprachen:** Deutsch, Englisch und [zehn weitere](docs/anleitung.md#sprachen), diese maschinell übersetzt.
- **Drei Ansichten:** Neu, Neo 3 und Klassisch. Neo 3 zeigt bei Akku, Steuerung und Einstrahlung zuerst das Ergebnis.
- **Warnungen aufs Handy:** Zelle zu tief, Spreizung zu groß, BMS-Fehler, ein Modul wird schwächer.
- **Archiv:** jeder Tag des Akkus bleibt gespeichert, dazu das Ereignislog des BMS.
- **Akku-Steuerung:** Laden aus dem Netz, Laden & Halten vor einem Stromausfall, Zeitplan, Zellschutz, Netzladen nach
  Strompreis. Jede Funktion lässt sich erst beobachten und dann einschalten.

## Die Karten in Bildern

Antippen vergrößert ein Bild. Mehr zu jeder Karte steht unter [Karten](docs/karten.md).

### Energiefluss

Die ganze Anlage in einem Bild: Sonne je String, Haus, Netz, Akku und Geräte. Über den Himmel wischen spult den Tag
zurück, ▶ spielt ihn ab. Zwei [Ansichten](docs/karten.md#ansicht-neo2-oder-neo3) zur Wahl: Neo2 und Neo3.

| Nachts aus dem Akku | Helles Design |
|---|---|
| ![Energiefluss in der Nacht](docs/bilder/de/59-energiefluss-nacht.png) | ![Energiefluss im hellen Design](docs/bilder/de/60-energiefluss-hell.png) |

**Neo3** zeigt zusätzlich, ob der Akkustrom von der Sonne oder aus dem Netz kam, spult 24 Stunden zurück und hat nachts
einen Himmel mit der echten Mondphase.

| Neo3 am Tag | Neo3 in der Nacht |
|---|---|
| ![Energiefluss Neo3 am Tag](docs/bilder/de/63-energiefluss-neo3.png) | ![Energiefluss Neo3 in der Nacht](docs/bilder/de/64-energiefluss-neo3-nacht.png) |

### Akku: jede Zelle

Ein Balken je Zelle, Gelb und Rot zeigen schwache Zellen. Jeder gespeicherte Tag lässt sich abspielen.

| Übersicht | Tag abspielen |
|---|---|
| ![Jede Zelle des Akkus](docs/bilder/de/01-uebersicht.png) | ![Tag abspielen](docs/bilder/de/03-tag-abspielen.png) |

| Ein Modul im Detail | Verlauf & Bericht | Ereignislog des BMS |
|---|---|---|
| ![Detailansicht eines Moduls](docs/bilder/de/02-detailansicht.png) | ![Verlauf & Bericht](docs/bilder/de/13-verlauf-bericht.png) | ![BMS-Log](docs/bilder/de/06-bms-log.png) |

| Akku-Info | Drei Türme (HVM) |
|---|---|
| ![Akku-Info](docs/bilder/de/11-akku-info.png) | ![Akku mit drei Türmen](docs/bilder/de/09-hvm-3-tuerme.png) |

### Akku-Bilanz

Was der Akku in Euro bringt, dazu die Reiter „Lebenslauf“ und „Passt der Akku?“.

<img src="docs/bilder/de/17-akku-bilanz.png" width="640" alt="Akku-Bilanz">

### Statistik

Erzeugung, Verbrauch und Geld, je Tag, Monat, Jahr oder gesamt.

| Tag | Jahr |
|---|---|
| ![Statistik eines Tages](docs/bilder/de/23-neue-ansicht-statistik.png) | ![Statistik eines Jahres](docs/bilder/de/61-statistik-jahr.png) |

### Heatmap und Sonnen-Vorschau

| Heatmap: Schatten und Ausfälle auf einen Blick | Sonnen-Vorschau: wann Waschen am besten passt |
|---|---|
| ![Heatmap](docs/bilder/de/26-neue-ansicht-heatmap.png) | ![Sonnen-Vorschau](docs/bilder/de/25-neue-ansicht-vorschau.png) |

### Verbraucher, Grundlast und Einstrahlung

Wohin der Strom geht, was das Haus nachts braucht und ob eine Dachfläche nachlässt. Die drei Reiter kommen von selbst,
sobald Home Assistant [Daten dafür](docs/karten.md#verbraucher-grundlast-und-einstrahlung) hat.

| Wohin geht der Strom? | Grundlast | PV-Ertrag gegen Einstrahlung |
|---|---|---|
| ![Wohin geht der Strom?](docs/bilder/de/67-verbraucher.png) | ![Grundlast](docs/bilder/de/68-grundlast.png) | ![PV-Ertrag gegen Einstrahlung](docs/bilder/de/69-einstrahlung.png) |

### Akku-Steuerung

Fahrplan, Laden aus dem Netz, Laden & Halten und der Schutz der Zellen auf einer Seite. Mehr dazu unter
[Akku-Steuerung](docs/steuerung.md).

![Seite Steuerung](docs/bilder/de/62-steuerung-oben.png)

| Laden & Halten planen | Was die Funktionen getan haben | Monatsspitze klein halten |
|---|---|---|
| ![Fahrplan](docs/bilder/de/34-fahrplan.png) | ![Prüfstand](docs/bilder/de/22-pruefstand.png) | ![Lastspitzen](docs/bilder/de/31-lastspitzen.png) |

### Neo 3

Eine dritte Ansicht für Akku, Steuerung und Einstrahlung: oben das Ergebnis, einen Tipp tiefer alle Werte. Du wählst sie
[rechts oben im Dashboard](docs/karten.md#neo-3-neu-und-klassisch), Vorgabe bleibt „Neu“. Geprüft ist Neo 3
bisher in Chrome am Computer, eine frühere Fassung lief auf einem iPad. Auf echten Handys und in den Apps noch nicht. Neo3
beim Energiefluss ist etwas anderes.

| Akku: wie es ihm geht und woher sein Strom kommt | Einstrahlung: ein Urteil je Dachfläche |
|---|---|
| ![Akku in Neo 3](docs/bilder/de/71-neo3-akku.png) | ![Einstrahlung in Neo 3](docs/bilder/de/73-neo3-einstrahlung.png) |

### Daten-Import und Modul nachrüsten

Alte Daten aus Solar.web und vom BYD-Logger übernehmen. Und Schritt für Schritt ein Modul nachrüsten oder tauschen.

| Daten-Import | Modul nachrüsten |
|---|---|
| ![Daten-Import](docs/bilder/de/28-daten-import.png) | ![Modul nachrüsten](docs/bilder/de/12-modul-nachruesten.png) |

### Am Handy und klassisch

Alle Karten passen sich dem Handy an. Wer es nüchterner mag, schaltet auf die klassische Ansicht um.

| Am Handy | Klassische Ansicht |
|---|---|
| <img src="docs/bilder/de/57-energiefluss-handy.png" width="230" alt="Energiefluss am Handy"> | <img src="docs/bilder/de/27-ansicht-klassisch.png" width="530" alt="Klassische Ansicht"> |

<sub>Alle Bilder kommen aus der Simulation, nicht von einer echten Anlage.</sub>

## Was du brauchst

- Home Assistant 2024.11 oder neuer
- BYD Battery-Box Premium HVS oder HVM, im Heimnetz erreichbar
- die Integration [byd_hvs](https://github.com/bbr111/byd_hvs)
- nur für die Steuerung: Fronius GEN24 Plus und die Integration
  [fronius_modbus](https://github.com/callifo/fronius_modbus). Als Test, von Hand und zum Vollladen: Kostal Plenticore plus (G1) oder
  SMA Sunny Tripower Smart Energy ([mehr](docs/anleitung.md#kostal-oder-sma-steuern-von-hand-test))

## Schnellstart

1. [byd_hvs einrichten](docs/anleitung.md#byd_hvs-einrichten) und dort „Zelldaten pro Modul aggregieren“ einschalten.
2. [BYD HVS/HVM Manager installieren](docs/anleitung.md#installieren-und-einrichten): im Marketplace zuerst ⋮ →
   „Vorabversionen einschließen“, dann installieren. Home Assistant neu starten, Integration hinzufügen.
3. [Dashboard „BYD Akku“ anlegen](docs/anleitung.md#dashboard-anlegen).

Warnungen und Steuerung kommen danach, wenn du willst. Von selbst schaltet die Integration nichts.

## Anleitung

| Seite | Worum es geht |
|---|---|
| [Anleitung](docs/anleitung.md) | einrichten, Warnungen, Archiv, Updates, Fehlersuche |
| [Karten](docs/karten.md) | die Karten lesen und bedienen |
| [Akku-Steuerung](docs/steuerung.md) | den Wechselrichter steuern |
| [Umzug von 1.x](docs/anleitung.md#umzug-von-1x) | Einstellungen, Verlauf und Entitäten behalten |
| [Umstieg vom alten Namen](docs/anleitung.md#umstieg-vom-alten-namen) | von „Fronius Battery Manager“ (bis 2.0.0b10) |
| [Änderungen](CHANGELOG.md) | was in welcher Version neu ist |

## Hinweise

- **Steuerung auf eigene Verantwortung:** Sie schreibt in deinen Wechselrichter. Lies vorher
  [Sicherheit](docs/steuerung.md#sicherheit).
- **Datenschutz:** Die Integration spricht nur mit deinem Akku und deinem Home Assistant. Sie schickt nichts ins Netz.
- **KI-Hinweis:** Code und Anleitung wurden mit Claude (KI von Anthropic) geschrieben. Ich entscheide, was gebaut wird.
- Kein Produkt von BYD, Fronius, Kostal, SMA oder Sungrow und nicht mit ihnen verbunden.

Lizenz: MIT, siehe [LICENSE](LICENSE). Ohne Gewähr.
