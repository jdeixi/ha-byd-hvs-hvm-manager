# Fronius Battery Manager

> [!WARNING]
> **In development and not tested.** No version has run on a real system so far, only in test installations with
> simulated devices. The battery control writes to your inverter, and errors are possible. Use it at your own risk.
>
> For everyday use, please take 1.x: [cards](https://github.com/jdeixi/ha-byd-hvs-hvm-logger) and
> [companion integration](https://github.com/jdeixi/ha-byd-hvs-hvm-logger-integration).

Deutsch: [README.de.md](README.de.md)

An integration for Home Assistant: view, monitor and control a **BYD battery (HVS/HVM) on a Fronius GEN24**. Cards,
warnings, archive and control in one. No YAML, no blueprints, no resources to add.

![Every cell of the battery](docs/bilder/en/01-overview.png)

## What it does

- **Cards:** energy flow of the whole system, every cell of the battery, a whole day to play back, history & report,
  battery balance sheet, PV statistics, heatmap, solar preview. A ready-made dashboard is included.
- **Warnings to your phone:** cell too low, spread too large, BMS error, a module getting weaker.
- **Archive:** every day of the battery is kept, plus the event log of the BMS.
- **Battery control:** charging from the grid, charge & hold before a power cut, schedule, cell protection, grid
  charging by electricity price. You can observe each function first and switch it on later.

| Dashboard | Control |
|---|---|
| ![BYD battery dashboard](docs/bilder/en/24-new-view-battery.png) | ![Control page](docs/bilder/en/33-control-page.png) |

<sub>Pictures from the simulation (no real system), Home Assistant in dark mode.</sub>

## What you need

- Home Assistant 2024.11 or newer
- BYD Battery-Box Premium HVS or HVM, reachable in your home network
- the integration [byd_hvs](https://github.com/bbr111/byd_hvs)
- for the control only: Fronius GEN24 Plus and the integration
  [fronius_modbus](https://github.com/callifo/fronius_modbus)

## Quick start

1. [Set up byd_hvs](docs/guide.md#set-up-byd_hvs) and switch on "Aggregate modules" there.
2. [Install Fronius Battery Manager](docs/guide.md#install-and-set-up), restart Home Assistant, add the integration.
3. [Create the "BYD battery" dashboard](docs/guide.md#create-the-dashboard).

Warnings and control come afterwards, if you want them. The integration switches nothing on its own.

## Guide

| Page | What it covers |
|---|---|
| [Guide](docs/guide.md) | setup, warnings, archive, updates, troubleshooting |
| [Cards](docs/cards.md) | read and use the cards |
| [Battery control](docs/control.md) | control the inverter |
| [Moving from 1.x](docs/guide.md#moving-from-1x) | keep settings, history and entities |
| [Changelog](CHANGELOG.md) | what is new in which version (German) |

## Notes

- **Control at your own risk:** it writes to your inverter. Read [Safety](docs/control.md#safety) first.
- **Privacy:** the integration only talks to your battery and your Home Assistant. It sends nothing to the internet.
- **AI disclosure:** code and guide were written with Claude (Anthropic's AI). I decide what gets built.
- Not a product of Fronius or BYD and not affiliated with them.

License: MIT, see [LICENSE](LICENSE). No warranty.
