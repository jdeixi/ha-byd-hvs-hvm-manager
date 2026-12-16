# Fronius Battery Manager

> [!WARNING]
> **In Entwicklung und nicht getestet.** Bisher ist keine Version an einer echten Anlage gelaufen, nur in
> Test-Installationen mit nachgebauten Geräten. Die Akku-Steuerung schreibt in deinen Wechselrichter, Fehler sind
> möglich. Du nutzt sie auf eigene Verantwortung.
>
> Für den Alltag nimm bitte 1.x: [Karten](https://github.com/jdeixi/ha-byd-hvs-hvm-logger) und
> [Begleit-Integration](https://github.com/jdeixi/ha-byd-hvs-hvm-logger-integration).

English: [README.md](README.md)

Eine Integration für Home Assistant: **BYD-Akku (HVS/HVM) am Fronius GEN24** ansehen, überwachen und steuern. Karten,
Warnungen, Archiv und Steuerung in einem. Ohne YAML, ohne Blueprints, ohne eigene Ressourcen.

![Jede Zelle des Akkus](docs/bilder/de/01-uebersicht.png)

## Was es kann

- **Karten:** Energiefluss der ganzen Anlage, jede Zelle des Akkus, ein ganzer Tag zum Abspielen, Verlauf & Bericht,
  Akku-Bilanz, PV-Statistik, Heatmap, Sonnen-Vorschau. Ein fertiges Dashboard ist dabei.
- **Warnungen aufs Handy:** Zelle zu tief, Spreizung zu groß, BMS-Fehler, ein Modul wird schwächer.
- **Archiv:** jeder Tag des Akkus bleibt gespeichert, dazu das Ereignislog des BMS.
- **Akku-Steuerung:** Laden aus dem Netz, Laden & Halten vor einem Stromausfall, Zeitplan, Zellschutz, Netzladen nach
  Strompreis. Jede Funktion lässt sich erst beobachten und dann einschalten.

| Dashboard | Steuerung |
|---|---|
| ![Dashboard BYD Akku](docs/bilder/de/24-neue-ansicht-akku.png) | ![Seite Steuerung](docs/bilder/de/33-steuerung-seite.png) |

<sub>Bilder aus der Simulation (keine echte Anlage), Home Assistant im dunklen Design.</sub>

## Was du brauchst

- Home Assistant 2024.11 oder neuer
- BYD Battery-Box Premium HVS oder HVM, im Heimnetz erreichbar
- die Integration [byd_hvs](https://github.com/bbr111/byd_hvs)
- nur für die Steuerung: Fronius GEN24 Plus und die Integration
  [fronius_modbus](https://github.com/callifo/fronius_modbus)

## Schnellstart

1. [byd_hvs einrichten](docs/anleitung.md#byd_hvs-einrichten) und dort „Module zusammenfassen“ einschalten.
2. [Fronius Battery Manager installieren](docs/anleitung.md#installieren-und-einrichten), Home Assistant neu starten,
   Integration hinzufügen.
3. [Dashboard „BYD Akku“ anlegen](docs/anleitung.md#dashboard-anlegen).

Warnungen und Steuerung kommen danach, wenn du willst. Von selbst schaltet die Integration nichts.

## Anleitung

| Seite | Worum es geht |
|---|---|
| [Anleitung](docs/anleitung.md) | einrichten, Warnungen, Archiv, Updates, Fehlersuche |
| [Karten](docs/karten.md) | die Karten lesen und bedienen |
| [Akku-Steuerung](docs/steuerung.md) | den Wechselrichter steuern |
| [Umzug von 1.x](docs/anleitung.md#umzug-von-1x) | Einstellungen, Verlauf und Entitäten behalten |
| [Änderungen](CHANGELOG.md) | was in welcher Version neu ist |

## Hinweise

- **Steuerung auf eigene Verantwortung:** Sie schreibt in deinen Wechselrichter. Lies vorher
  [Sicherheit](docs/steuerung.md#sicherheit).
- **Datenschutz:** Die Integration spricht nur mit deinem Akku und deinem Home Assistant. Sie schickt nichts ins Netz.
- **KI-Hinweis:** Code und Anleitung wurden mit Claude (KI von Anthropic) geschrieben. Ich entscheide, was gebaut wird.
- Kein Produkt von Fronius oder BYD und nicht mit ihnen verbunden.

Lizenz: MIT, siehe [LICENSE](LICENSE). Ohne Gewähr.
