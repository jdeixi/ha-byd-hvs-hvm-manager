# Cards

Part of the [guide](guide.md) · Deutsch: [karten.md](karten.md)

All cards come with the integration. They speak twelve languages and use the one set in Home Assistant.

**Contents**

- [Reading the battery card](#reading-the-battery-card)
- [A closer look at a module](#a-closer-look-at-a-module)
- [Play back a day](#play-back-a-day)
- [Scale and min/max per cell](#scale-and-minmax-per-cell)
- [Battery info](#battery-info)
- [History & report](#history--report)
- [Measure the capacity](#measure-the-capacity)
- [BMS log](#bms-log)
- [Battery balance](#battery-balance)
- [PV cards](#pv-cards)
- [New and Classic](#new-and-classic)
- [On the phone](#on-the-phone)
- [Add or replace a module](#add-or-replace-a-module)
- ["Package" button](#package-button)
- [Which cards there are](#which-cards-there-are)
- [Configure the cards](#configure-the-cards)

## Reading the battery card

![Overview](bilder/en/01-overview.png)

- **Bar** = voltage of one cell. The dashed line is the median, i.e. the middle cell.
- **Colour** = distance to the median: green normal, yellow from 60 mV below, red from 120 mV below, blue from 60 mV
  above.
- **Cell names:** `M1.15` is module 1, cell 15. With several towers `T2.M1.15`.
- **Balancing:** cells that the BMS is balancing right now have a turquoise dot.
- **Module header:** average, distance to the median, module voltage and the state of charge according to the BMS. A "≈
  %" behind it is an estimate for this module. It only works at rest and only below 10 % or above 95 %.
- **Trend:** the weakest cell per day. Yellow and red dots are days beyond the warning thresholds. Tap a dot to open
  that day.

**Tip:** Weak cells show up when the battery is **nearly empty**, below about 10 %. When it is full they all look almost
the same.

**Several towers:** The tower header shows state of charge, voltage at the link, average and spread. A yellow
"disconnected" means the tower has separated from the inverter, for example because it is full.

![HVM with three towers](bilder/en/09-hvm-3-towers.png)

## A closer look at a module

Tap a module to open the detail view:

![Detail view](bilder/en/02-detail-view.png)

- Large cell bars with a voltage axis, below them the **history**: grey is the band of all cells, red the weakest cell.
- **Day bar:** "Last 24 h", today, yesterday, the days before, 📅 for older ones.
- The **slider** or a tap on the history picks a point in time. "Now" jumps back.
- **Tap a cell** to highlight it and see its lowest and highest value.
- ‹ › or the arrow keys switch between modules.

## Play back a day

![Play back a day](bilder/en/03-play-back-day.png)

1. Pick a day at the top or tap **▶ Play back a day**.
2. ▶ plays the day, ‹ › move in steps, the slider jumps.
3. The chart below shows the whole day: **power** in red (− = charging), **state of charge** in green, **balancing** in
   turquoise. A red background is a **forced recharge**: the inverter recharged the nearly empty battery from the grid.
4. **Live** ends the playback.

The last days come from the history of Home Assistant, older ones from the archive. In the calendar, days with data are
coloured by the largest spread of the day.

## Scale and min/max per cell

The **⇕ Scale** button at the bottom sets up the bars:

![Scale and min/max](bilder/en/04-min-max-scale.png)

- **Scale:** "Auto" shows the smallest differences. The fixed ranges show where the battery stands in absolute terms.
- **Min/max per cell** (Today, 24 h, Since reset): the bar is red up to the lowest value, yellow up to the current
  value, green up to the highest value.
- **Lowest / now / Highest** at the bottom are buttons. A tap hides the value. With only one value, differences of a few
  mV become visible too.

Each device remembers its own setting.

## Battery info

**Battery info** button at the top right: all values of the BMS in one table, with several towers one column per tower.
The modules are below. **Copy as text** is handy for forums but contains the serial number. So look at it first.

![Battery info](bilder/en/11-battery-info.png)

From here you also get to **History & report** and **Add a module**.

## History & report

At the bottom of the battery info. Except for "Cycles", everything comes from the archive and fills up from the first
night.

![History & report](bilder/en/13-history-report.png)

| View | shows |
|---|---|
| **Modules** | how far each module is below the others at the lowest state of charge of the day. A healthy module is close to 0. |
| **Cells** | the same for each cell of a module. So you see which cell is fading and since when. |
| **Balancing** | how many minutes per day the cells are balanced. The BMS discharges the higher cells. So a module that is hardly balanced is lower than the others. |
| **Capacity** | how much energy there really is between empty and full. Blue = charged, orange = discharged. |
| **Cycles** | each cycle from low point to low point, with in, out and efficiency. |

![Capacity](bilder/en/15-history-capacity.png)

**Marks** in the charts: **FW** = new firmware, **SN** = different serial number, **!** = fault reported by the BMS, red
dots at the bottom = forced recharge. Move over a chart, or swipe on the phone, to see all values of a day.

**Condition report:** **Download report** creates a file with all values, charts and the ranking of the weakest cells.
Open it in a browser and print it as a PDF, e.g. for your installer or a warranty claim. The report contains the serial
number.

## Measure the capacity

For a measurement the battery has to go once from full to empty and back to full. That rarely happens in everyday use.
This is how to do it on purpose. Each direction takes about 5 hours.

**Think about this first**

- The weakest cell goes down to about 2.85 V. **Not with a battery that has a suspicious module** or an open warranty
  claim. Talk to your installer first.
- At the end the battery is empty and nothing is left for backup power.
- Whatever the house does not need while discharging goes to the grid.
- This has been done once, on a Fronius system with two HVS towers.

**Steps** (Fronius GEN24)

1. **Charge fully**, until the BMS shows 100 %.
2. **Pause the automatic functions.** Write down what is on "Active" and set it to "Observe": discharge brake,
   calibration aid, follow-down reserve, winter care, schedule, full charge, balancing hold, peak loads, feed-in. "Grid
   charging by price" is set in the menu of the integration. Charge & hold must not be running.
3. **In the inverter**, under Energy Management → Battery Management, create a rule **"Min. discharging power"**, from
   now for about 6 hours. Power: nominal capacity × 0.2, so about 2.6 kW for 12.8 kWh.
4. **Wait until it is empty.** Empty means: the BMS jumps to 1 %. If the inverter stops earlier at its backup reserve,
   the measurement does not count. Lower the reserve for the test.
5. **Delete the rule right away.** It runs without Home Assistant and would discharge again every day.
6. **Charge fully again at once:** "Charge from grid" with the same power, target 100 %, maximum duration 8 hours.
7. **Set everything back:** the stages from step 2 and the backup reserve.
8. The next day the result is under **History & report → Capacity**.

## BMS log

**BMS log** button at the top right: the event log of the battery. At the top you find the last calibration, the last
error and the next read. Below are the events by day, with a filter. **Months** shows the same as a table per month.

![BMS log](bilder/en/06-bms-log.png)

The **fine calibration** ("shown 6 % · target 9 %") means: the BMS has noticed that its state of charge is off and
adjusts it slowly. You do not see this anywhere else in Home Assistant.

## Battery balance

**Balance** button at the top right. It uses the energy dashboard and has three tabs:

![Battery balance](bilder/en/17-battery-balance.png)

- **Balance:** what the battery earns in money. Green is saved grid import, orange the feed-in you missed, red the
  charging from the grid. The dot is the result. Hourly prices and several grid meters are calculated hour by hour.
- **Lifetime:** cycles, efficiency, capacity and forced recharges per month.
- **Right size?** How often it was empty and full, and what a larger or smaller battery would have brought. This is a
  simplified calculation. The differences say more than the figures themselves.

## PV cards

They only need the energy dashboard.

**Statistics:** production, self-consumption, feed-in, grid import and battery, by day, month, year or in total, in kWh
or money.

![Statistics](bilder/en/23-new-view-statistics.png)

**Heatmap:** one row per time of day, one column per day, for each string. Shade, snow and failures are visible at a
glance.

![Heatmap](bilder/en/26-new-view-heatmap.png)

**Solar forecast:** the yield of the next days and the best time for washing machine and dryer. It needs a solar
forecast in the energy dashboard, e.g. Forecast.Solar.

![Solar forecast](bilder/en/25-new-view-forecast.png)

## New and Classic

In the "BYD battery" dashboard you switch between **New** and **Classic** at the top right, on the phone with ⇆. Both
show the same data. Each device remembers its choice.

![Classic view](bilder/en/27-classic-view.png)

## On the phone

<img src="bilder/en/10-phone.png" width="300" alt="Card on the phone">

- **Explanations:** tiles with an **ⓘ** explain themselves when tapped.
- **⏱ Polling** (at the bottom, admins only) sets how often the battery is polled.
- If not all tabs fit on the screen: swipe.

## Add or replace a module

At the bottom of the battery info: **Add a module …** shows whether the battery is at the right level for a new module.
BYD requires **25 to 35 %** and at most 5 % difference between the modules of a tower. The same applies when replacing
one.

![Add a module](bilder/en/12-add-module.png)

1. Charge the battery fully once beforehand. After that its state of charge is most accurate.
2. The **target** is 30 %. If you have BYD's table for the new module, use the value from there.
3. **Bring to target and hold** (only with Fronius, admins only): pick "Hold until" → **Start**. The battery goes to the
   target and stays there, even when the sun shines. Charge & hold and the charge block must be set up for this:
   [how to](control.md#charge-block-add-a-module).
4. Your installer does the installation. Afterwards the card shows the new module by itself. Charge the battery fully
   once.

## "Package" button

**Package** button on the far right, for troubleshooting:

![Package window](bilder/en/53-package.png)

- **Cards:** which version the browser is running. The "Server" column and "Cards loaded via" stay empty: the
  integration loads the cards itself.
- **Sensors from byd_hvs:** whether all of them were found.
- **Blueprints:** "not needed". The integration controls the battery itself.
- **Copy for troubleshooting:** everything as text, without serial number, addresses and names.

An orange dot on the button means: something is not right.

## Which cards there are

The "BYD battery" dashboard shows all important cards. You get them one by one with ✏ → **Add card**.

| Name in the picker | `type` | shows |
|---|---|---|
| Battery cells | `custom:akku-zellen-card` | all cells, battery info, history & report, BMS log |
| Battery balance | `custom:akku-bilanz-card` | what the battery earns and how it ages |
| Battery control | `custom:akku-steuerung-card` | [control](control.md) of the inverter |
| PV statistics | `custom:pv-statistik-card` | production, consumption, grid, battery |
| MPPT heatmap | `custom:mppt-heatmap-card` | yield per hour and string |
| Solar outlook | `custom:sonnen-vorschau-card` | yield of the next days |
| Tabs | `custom:reiter-card` | several cards of any kind with tabs |
| Data import | `custom:daten-import-card` | [bring in old data](guide.md#bring-in-old-data) |

The cards with **Neo** in their name are the new look. **Tabs Neo** (`custom:reiter-neo-card`) is the same view as the
"BYD battery" dashboard, as a card for a dashboard of your own.

The cards need space. In a view of the type "Sections" choose the full width.

## Configure the cards

Usually there is nothing to configure: the cards detect towers, modules and cells themselves.

**With a form:** card → **Edit**. It has the common settings. For everything else switch to **Show code editor**.

![Form](bilder/en/40-card-form.png)

**"BYD battery" dashboard:** ✏ → edit dashboard. The form has title, start tab, control on/off and the decimals of the
state of charge. In the code editor, settings of the battery card go under `akku:`, those of the control under
`control:` inside it:

```yaml
type: custom:byd-akku
akku:
  soc_decimals: 1
  watch: [15]
```

The most important keys of the battery card:

| Key | Default | Meaning |
|---|---|---|
| `title` | from type and number of modules | heading |
| `watch` | – | keep an eye on cells: `15` (tower 1), `"M1.15"` or `"T2.M3.7"` |
| `warn_mv` / `alarm_mv` | 60 / 120 | yellow / red from this many mV below the median |
| `trend` | – | `{ entity: sensor.akku_schwachste_zelle_abweichung, days: 90 }` |
| `minmax` | `off` | min/max on opening: `today` or `24h` |
| `forced` | `{ reserve: 5 }` | minimum state of charge of the inverter in %, for the forced recharges |
| `history_marks` | – | a mark of your own: `[{ date: 2026-12-05, text: Module 1 replaced }]` |
| `entities` | – | sensors with a different name: `{ soc: sensor.…, power: sensor.… }` |
| `bilanz`, `history`, `retrofit`, `paket`, `replay` | `true` | `false` hides the button or part |

For the **battery balance**:

| Key | Default | Meaning |
|---|---|---|
| `reserve` | 5 | minimum state of charge of the inverter in % |
| `discharge_factor` | 1 | `0.95` if the battery counter measures on the DC side, e.g. Fronius via SunSpec |
| `price_import`, `price_export` | energy dashboard | fixed prices per kWh |
| `capacity_kwh` | from the battery type | nominal capacity |

For the **PV cards**:

| Card | Key | Meaning |
|---|---|---|
| Statistics | `default_view` | `tag` (day), `monat` (month), `jahr` (year) or `gesamt` (total) |
| Statistics | `soc_entity` | state of charge as a line in the day view |
| Heatmap | `kwp: [8.6, 3.6]` | size per string, in the order of the energy dashboard |
| Heatmap | `string_names: [South, West]` | names of your own |
| Solar outlook | `appliances` | appliances of your own: `[{ name: Washing machine, power_w: 750, duration_h: 1 }]` |

In every card `language: en` fixes the language. Translations other than German and English are machine-made. The data
import only speaks German and English.
