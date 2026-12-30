# BYD HVS/HVM Manager – Battery & Inverter Control

<!-- ha-marketplace:exclude-start -->
[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5)](docs/guide.md#install-and-set-up)
[![code tests](https://img.shields.io/github/actions/workflow/status/jdeixi/ha-byd-hvs-hvm-manager/pruefung.yml?branch=main&label=code%20tests&logo=github)](https://github.com/jdeixi/ha-byd-hvs-hvm-manager/actions/workflows/pruefung.yml)
[![pre-release](https://img.shields.io/github/v/release/jdeixi/ha-byd-hvs-hvm-manager?include_prereleases&label=pre-release&color=orange)](https://github.com/jdeixi/ha-byd-hvs-hvm-manager/releases)
[![Home Assistant](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fjdeixi%2Fha-byd-hvs-hvm-manager%2Fmain%2Fhacs.json&query=%24.homeassistant&prefix=%E2%89%A5%20&label=Home%20Assistant&logo=homeassistant&logoColor=white&color=18BCF2)](hacs.json)
[![License](https://img.shields.io/github/license/jdeixi/ha-byd-hvs-hvm-manager)](LICENSE)
[![languages: 12](https://img.shields.io/badge/languages-12-blue)](docs/guide.md#languages)
[![donate: PayPal](https://img.shields.io/badge/donate-PayPal-00457C?logo=paypal&logoColor=white)](https://paypal.me/jdeixi)
<!-- ha-marketplace:exclude-end -->

> [!WARNING]
> **In development and not tested.** So far the battery control has not controlled a real system, only test
> installations with simulated devices. It writes to your inverter, and errors are possible. Use it at your own risk.
>
> For everyday use, please take 1.x: [cards](https://github.com/jdeixi/ha-byd-hvs-hvm-logger) and
> [companion integration](https://github.com/jdeixi/ha-byd-hvs-hvm-logger-integration).

Deutsch: [README.de.md](README.de.md)

**Formerly “Fronius Battery Manager”** (up to 2.0.0b10). Already using it?
[Switching over](docs/guide.md#switching-from-the-old-name) keeps settings, history and entities.

An integration for Home Assistant: view, monitor and control a **BYD battery (HVS/HVM) on a Fronius GEN24**. Cards,
warnings, archive and control in one. No YAML, no blueprints, no resources to add.

**A different inverter?** Only the control needs the GEN24 Plus. Viewing the cells, warnings and archive read the battery
directly. Without Fronius, 2.0 already runs on two real systems, with Kostal and with SMA. Warnings and archive have not
been checked separately there yet. One exception in the control: "Follow-down reserve" takes any number in %, untested
and not on Sungrow, SMA or GoodWe ([more](docs/control.md#follow-down-reserve)).

**SMA, Kostal Plenticore or Sungrow SH-RT (test):** 2.0 can read them. At your command it can also control SMA and
Kostal: charge from the grid, discharge, block charging or discharging. This is off by default. It only works after a
device test, which briefly writes something, and only with your ticks. The device test has already run on one real
Kostal and one real SMA. So far only two real SMA inverters have been controlled by hand: on one, charging from the
grid ran briefly, on the other, charging from the grid, discharging and "Block discharging" ran for about 20 minutes.
All of it worked. Everything else, including controlling the Kostal, has only run on simulated devices
([more](docs/guide.md#other-inverters-test)).

![Energy flow: the whole system in one picture](docs/bilder/en/56-energy-flow.png)

[The cards in pictures](#the-cards-in-pictures) · [What you need](#what-you-need) · [Quick start](#quick-start) ·
[Guide](#guide) · [Notes](#notes)

## What it does

- **Cards:** energy flow of the whole system, every cell of the battery, a whole day to play back, history & report,
  battery balance sheet, PV statistics, heatmap, solar forecast, power per device, base load and PV yield vs.
  irradiance. A ready-made dashboard is included.
- **Twelve languages:** English, German and [ten more](docs/guide.md#languages), those translated by machine.
- **Three views:** New, Neo 3 and Classic. For battery, control and irradiance, Neo 3 shows the result first.
- **Warnings to your phone:** cell too low, spread too large, BMS error, a module getting weaker.
- **Archive:** every day of the battery is kept, plus the event log of the BMS.
- **Battery control:** charging from the grid, charge & hold before a power cut, schedule, cell protection, grid
  charging by electricity price. You can observe each function first and switch it on later.

## The cards in pictures

Tap a picture to enlarge it. More about each card under [Cards](docs/cards.md).

### Energy flow

The whole system in one picture: sun per string, house, grid, battery and devices. Swipe across the sky to rewind the
day, ▶ plays it back. Two [looks](docs/cards.md#neo2-or-neo3) to choose from:
Neo2 and Neo3.

| At night from the battery | Light mode |
|---|---|
| ![Energy flow at night](docs/bilder/en/59-energy-flow-night.png) | ![Energy flow in light mode](docs/bilder/en/60-energy-flow-light.png) |

**Neo3** also shows whether the battery power came from the sun or from the grid, rewinds 24 hours and has a night sky
with the real phase of the moon.

| Neo3 by day | Neo3 at night |
|---|---|
| ![Energy flow Neo3 by day](docs/bilder/en/63-energy-flow-neo3.png) | ![Energy flow Neo3 at night](docs/bilder/en/64-energy-flow-neo3-night.png) |

### Battery: every cell

One bar per cell, yellow and red mark weak cells. Every stored day can be played back.

| Overview | Play back a day |
|---|---|
| ![Every cell of the battery](docs/bilder/en/01-overview.png) | ![Play back a day](docs/bilder/en/03-play-back-day.png) |

| One module in detail | History & report | Event log of the BMS |
|---|---|---|
| ![Detail view of a module](docs/bilder/en/02-detail-view.png) | ![History & report](docs/bilder/en/13-history-report.png) | ![BMS log](docs/bilder/en/06-bms-log.png) |

| Battery info | Three towers (HVM) |
|---|---|
| ![Battery info](docs/bilder/en/11-battery-info.png) | ![Battery with three towers](docs/bilder/en/09-hvm-3-towers.png) |

### Battery balance sheet

What the battery earns in euros, plus the tabs "Lifetime" and "Right size?".

<img src="docs/bilder/en/17-battery-balance.png" width="640" alt="Battery balance sheet">

### Statistics

Production, consumption and money, per day, month, year or in total.

| Day | Year |
|---|---|
| ![Statistics of a day](docs/bilder/en/23-new-view-statistics.png) | ![Statistics of a year](docs/bilder/en/61-statistics-year.png) |

### Heatmap and solar forecast

| Heatmap: shade and outages at a glance | Solar forecast: the best time for the laundry |
|---|---|
| ![Heatmap](docs/bilder/en/26-new-view-heatmap.png) | ![Solar forecast](docs/bilder/en/25-new-view-forecast.png) |

### Consumers, base load and irradiance

Where the power goes, what the home needs at night and whether a roof area gets weaker. The three tabs appear by
themselves once Home Assistant has [data for them](docs/cards.md#consumers-base-load-and-irradiance).

| Where does the power go? | Base load | PV yield vs. irradiance |
|---|---|---|
| ![Where does the power go?](docs/bilder/en/67-consumers.png) | ![Base load](docs/bilder/en/68-base-load.png) | ![PV yield vs. irradiance](docs/bilder/en/69-irradiance.png) |

### Battery control

Timeline, charging from the grid, charge & hold and cell protection on one page. More under
[Battery control](docs/control.md).

![Control page](docs/bilder/en/62-control-top.png)

| Plan charge & hold | What the functions have done | Keep the monthly peak low |
|---|---|---|
| ![Timeline](docs/bilder/en/34-timeline.png) | ![Check-up](docs/bilder/en/22-check-up.png) | ![Peak loads](docs/bilder/en/31-peak-loads.png) |

### Neo 3

A third view for battery, control and irradiance: the result on top, all values one tap deeper. You choose it
[at the top right of the dashboard](docs/cards.md#neo-3-new-and-classic), the default is still "New". So far
Neo 3 has been checked in Chrome on the computer, an earlier version ran on an iPad. Not yet on real phones and in the apps.
Neo3 in the energy flow is something else.

| Battery: how it is doing and where its energy comes from | Irradiance: a verdict for each roof area |
|---|---|
| ![Battery in Neo 3](docs/bilder/en/71-neo3-battery.png) | ![Irradiance in Neo 3](docs/bilder/en/73-neo3-irradiance.png) |

### Data import and adding a module

Bring in old data from Solar.web and the BYD Logger. And add or replace a module step by step.

| Data import | Add a module |
|---|---|
| ![Data import](docs/bilder/en/28-data-import.png) | ![Add a module](docs/bilder/en/12-add-module.png) |

### On the phone and classic

All cards adapt to the phone. If you prefer it plainer, switch to the classic view.

| On the phone | Classic view |
|---|---|
| <img src="docs/bilder/en/57-energy-flow-phone.png" width="230" alt="Energy flow on the phone"> | <img src="docs/bilder/en/27-classic-view.png" width="530" alt="Classic view"> |

<sub>All pictures come from the simulation, not from a real system.</sub>

## What you need

- Home Assistant 2024.11 or newer
- BYD Battery-Box Premium HVS or HVM, reachable in your home network
- the integration [byd_hvs](https://github.com/bbr111/byd_hvs)
- for the control only: Fronius GEN24 Plus and the integration
  [fronius_modbus](https://github.com/callifo/fronius_modbus). As a test, by hand and for the full charge: Kostal Plenticore plus (G1) or
  SMA Sunny Tripower Smart Energy ([more](docs/guide.md#control-kostal-or-sma-by-hand-test))

## Quick start

1. [Set up byd_hvs](docs/guide.md#set-up-byd_hvs) and switch on "Aggregate cell data per module" there.
2. [Install BYD HVS/HVM Manager](docs/guide.md#install-and-set-up): in the Marketplace first ⋮ → "Include
   pre-releases", then install. Restart Home Assistant, add the integration.
3. [Create the "BYD battery" dashboard](docs/guide.md#create-the-dashboard).

Warnings and control come afterwards, if you want them. The integration switches nothing on its own.

## Guide

| Page | What it covers |
|---|---|
| [Guide](docs/guide.md) | setup, warnings, archive, updates, troubleshooting |
| [Cards](docs/cards.md) | read and use the cards |
| [Battery control](docs/control.md) | control the inverter |
| [Moving from 1.x](docs/guide.md#moving-from-1x) | keep settings, history and entities |
| [Switching from the old name](docs/guide.md#switching-from-the-old-name) | from “Fronius Battery Manager” (up to 2.0.0b10) |
| [Changelog](CHANGELOG.md) | what is new in which version (German) |

## Notes

- **Control at your own risk:** it writes to your inverter. Read [Safety](docs/control.md#safety) first.
- **Privacy:** the integration only talks to your battery and your Home Assistant. It sends nothing to the internet.
- **AI disclosure:** code and guide were written with Claude (Anthropic's AI). I decide what gets built.
- Not a product of BYD, Fronius, Kostal, SMA or Sungrow and not affiliated with them.

License: MIT, see [LICENSE](LICENSE). No warranty.
