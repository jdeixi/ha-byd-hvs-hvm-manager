# Cards

Part of the [guide](guide.md) · Deutsch: [karten.md](karten.md)

All cards come with the integration. They speak twelve languages and use the one set in Home Assistant.
Only the [energy flow](#energy-flow) and the cards [consumers, base load and
irradiance](#consumers-base-load-and-irradiance) are limited to German and English.

**Contents**

- [Energy flow](#energy-flow)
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
- [Consumers, base load and irradiance](#consumers-base-load-and-irradiance)
- [New and Classic](#new-and-classic)
- [On the phone](#on-the-phone)
- [Add or replace a module](#add-or-replace-a-module)
- ["Package" button](#package-button)
- [Which cards there are](#which-cards-there-are)
- [Configure the cards](#configure-the-cards)
- [Configure the energy flow](#configure-the-energy-flow)
- [Configure consumers, base load and irradiance](#configure-consumers-base-load-and-irradiance)

## Energy flow

The first tab of the dashboard: the whole system in one picture. It shows sun, home, grid, battery and your devices.

![Energy flow](bilder/en/56-energy-flow.png)

- **Sun:** the ring has one section per string. Each string is listed on the right.
- **Home:** the colours of the ring show where the power comes from: yellow sun, green battery, purple grid.
- **Battery:** filled up to the state of charge. The dashed line is the backup reserve.
- **Today:** where the solar power went and where the power for your home came from.

**Tap and swipe**

- **Swipe across the sky** to rewind today. ▶ plays it, "Now" takes you back.
  With [Neo3](#neo2-or-neo3) you can go back 24 hours.
- **Tap the battery** to open the [battery control](control.md) if it is set up. Otherwise you get the history of the
  state of charge.
- **Tap a device in the row** to pin it below the home. A long press shows its history.

<img src="bilder/en/57-energy-flow-phone.png" width="300" alt="Energy flow on the phone">

**Where the sensors come from:** the card looks for them itself, first in the energy dashboard, then in the Fronius
integration of Home Assistant. If something is missing, it says so below the picture. Then you choose the sensor in the
[form](#configure-the-energy-flow).

In the energy dashboard it pays to:

- add **power sensors** (sun, grid, battery and devices; newer versions of Home Assistant). You only see several strings
  one by one if your inverter reports them one by one.
- add **devices**. They hang below the home as soon as they run.

**At night** the house shows how much comes from the battery, and next to the battery you see how long it will last.

![Energy flow at night](bilder/en/59-energy-flow-night.png)

The card switches nothing on its own and speaks German and English.

### Neo2 or Neo3

You choose, at the very top of the [form](#configure-the-energy-flow). **Neo2** is the default and looks like the
pictures above. **Neo3** also shows:

![Energy flow Neo3 by day](bilder/en/63-energy-flow-neo3.png)

- **Origin of the battery power:** purple in the battery is power that came from the grid, green came from the sun. The
  home then says "% solar power" instead of "% own power", and grid power out of the battery no longer counts.
- **24 hours back:** swiping also rewinds through the night to yesterday. With the night sky on, day and night pass by
  as two pictures.
- **Night sky:** the moon moves along the arc in its real phase. Below it you see the state of charge since sunset and,
  dashed, how long the battery will last. Purple dots mean: from here on the power comes from the grid.
- **Devices at the consumption peaks:** small icons show who caused a peak.
- **Calmer labels:** text with a background and full device names.

![Energy flow Neo3 at night](bilder/en/64-energy-flow-neo3-night.png)

Rewound to yesterday evening:

![Energy flow Neo3 rewound](bilder/en/66-energy-flow-neo3-rewind.png)

<img src="bilder/en/65-energy-flow-neo3-phone.png" width="300" alt="Energy flow Neo3 on the phone">

You can switch off origin, night sky, devices and labels one by one.

**What Neo3 needs:** the meters of sun, grid and battery in the energy dashboard, and a few days of history for the
origin. Only then does the card calculate them, from the statistics of Home Assistant. If something is missing, that part
is left out. The origin and the time next to the battery are calculated, not measured.

## Reading the battery card

![Overview](bilder/en/01-overview.png)

- **Bar** = voltage of one cell. The dashed line is the median, i.e. the middle cell.
- **Colour** = distance to the median: green normal, yellow from 60 mV below, red from 120 mV below, blue from 60 mV
  above.
- **Cell names:** `M1.15` is module 1, cell 15. With several towers `T2.M1.15`.
- **Balancing:** cells that the BMS is balancing right now have a turquoise dot.
- **State of charge:** with one decimal if tenths are available. With one tower the battery provides them. With
  several towers the total is shown in whole percent. The battery control shows the same number. The
  energy flow uses the value from the energy settings, otherwise the one from the Fronius inverter, otherwise the one from
  the battery. It can differ by a tenth.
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

## Consumers, base load and irradiance

Three more tabs after "Battery". Each one appears only once Home Assistant has data for it, and you can
[switch it off](#configure-consumers-base-load-and-irradiance). The cards only read and switch nothing.

### Consumers

![Where does the power go?](bilder/en/67-consumers.png)

The ranking of your individually measured devices, per month or year: consumption, cost, share of the home and average
power. Below it you see how much no device explains. Tap a device for its last twelve months.

**Needs:** devices under **Settings → Dashboards → Energy → Individual devices** ("Individual electrical devices" in newer
versions). Costs appear if a price for power is entered there too.

### Base load

![Base load](bilder/en/68-base-load.png)

What the home needs when nothing is really running: the average from 1 to 5 am, one bar per night, over 30 or 90 nights.
Plus the trend, the consumption projected to a year and which devices it is. Nights with a big load, for example when the
car charges, do not count.

**Needs:** the grid meter in the energy dashboard, with solar and battery also their meters. If your inverter has a sensor
for the home consumption, the card uses that one.

### Irradiance

![PV yield vs. irradiance](bilder/en/69-irradiance.png)

Does a roof area bring less than a year ago with the same sun? The card divides the yield by the measured irradiance. So
dirt, shade or a failure stand out, even if the weather was different.

**Needs:** an irradiance sensor in W/m², for example from a weather station, and the solar meters in the energy dashboard.
The comparison comes once the statistics go back a year.

<img src="bilder/en/70-home-cards-phone.png" width="720" alt="Consumers, base load and irradiance on the phone">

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
| PV energy flow | `custom:pv-energiefluss-card` | sun, home, grid, battery and devices in one picture |
| Battery cells | `custom:akku-zellen-card` | all cells, battery info, history & report, BMS log |
| Battery balance | `custom:akku-bilanz-card` | what the battery earns and how it ages |
| Battery control | `custom:akku-steuerung-card` | [control](control.md) of the inverter |
| PV statistics | `custom:pv-statistik-card` | production, consumption, grid, battery |
| MPPT heatmap | `custom:mppt-heatmap-card` | yield per hour and string |
| Solar outlook | `custom:sonnen-vorschau-card` | yield of the next days |
| Consumers | `custom:haus-verbraucher-card` | where the power goes, per device |
| Base load | `custom:haus-grundlast-card` | what the home needs at night |
| PV yield vs. irradiance | `custom:pv-ertrag-card` | whether a roof area gets weaker |
| Tabs | `custom:reiter-card` | several cards of any kind with tabs |
| Data import | `custom:daten-import-card` | [bring in old data](guide.md#bring-in-old-data) |

The cards with **Neo** in their name are the new look. **Tabs Neo** (`custom:reiter-neo-card`) is the same view as the
"BYD battery" dashboard, as a card for a dashboard of your own.

The cards need space. In a view of the type "Sections" choose the full width.

## Configure the cards

Usually there is nothing to configure: the cards detect towers, modules and cells themselves.

**With a form:** card → **Edit**. It has the common settings. For everything else switch to **Show code editor**.

![Form](bilder/en/40-card-form.png)

**"BYD battery" dashboard:** ✏ → edit dashboard. The form has title, start tab, control on/off, the decimals of the
state of charge and the tabs "Energy flow", "Consumers", "Base load" and "Irradiance". Under **On opening** you pick
the start tab, "Energy flow" too. After that, each device remembers the tab last tapped there. If the address ends in
`#…`, that tab counts. Then open the dashboard again from the sidebar. The decimals apply to
the battery card and the battery control. In the code editor, settings of the battery card go under `akku:`, those of
the control under `control:` inside it, those of the energy flow under `energiefluss_karte:`:

```yaml
type: custom:byd-akku
akku:
  soc_decimals: 0
  watch: [15]
energiefluss_karte:
  battery:
    soc_decimals: 0
```

The most important keys of the battery card:

| Key | Default | Meaning |
|---|---|---|
| `title` | from type and number of modules | heading |
| `soc_decimals` | automatic | decimals of the state of charge: `0`, `1` or `2`. If not set: one if tenths are available, otherwise whole percent |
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

## Configure the energy flow

In the "BYD battery" dashboard: ✏ → edit dashboard → at the very bottom **Settings of the "Energy flow" card**. For the
single card: **Edit**. Below each field you see what the card has found. Leaving a field empty means: use the sensor
that was found.

![Energy flow form](bilder/en/58-energy-flow-form.png)

- **Look:** [Neo2 or Neo3](#neo2-or-neo3). With Neo3 there are four new parts below it that you can switch off.
- **Panel power:** the kWp of each string. The card then shows percentages too.
- **Grid and battery:** one sensor with a sign or two separate ones. If something runs the wrong way: **flip the sign**.
- **Always on:** fridge or router then stay in the row at the bottom.
- **"Energy flow" tab:** show, show and open with it, or do not show. Opening with it can also be chosen at the very top
  under **On opening**.

In the code editor of the dashboard it looks like this:

```yaml
type: custom:byd-akku
energiefluss: start   # true (default), start or false
energiefluss_karte:
  kwp: [6, 4]
  grid:
    entity: sensor.my_grid
    invert: true
```

More keys of the card (directly in a single card, in the dashboard below `energiefluss_karte:`):

| Key | Default | Meaning |
|---|---|---|
| `design` | `neo2` | `neo2` or `neo3` |
| `battery_origin`, `night_sky`, `peak_icons`, `clear_labels` | like `design` | four new parts of Neo3 one by one, `true` or `false` |
| `strings` | found | your own strings: `[{ name: South, entity: sensor.…, kwp: 6 }]` |
| `consumers` | `[auto]` | devices: `[auto, { entity: sensor.…, name: Pump, icon: mdi:pump }]`. Without `auto` only your own, `false` none |
| `battery: false` | – | without a battery |
| `battery: { soc_decimals: 0 }` | automatic | decimals of the state of charge: `0`, `1` or `2` |
| `home` | found or calculated | `{ entity: sensor.… }` for your own home meter |
| `weather`, `co2` | found | entity or `false` |
| `layout` | by width | `wide` (landscape) or `compact` (portrait) |
| `fill` | `false` | fill the screen height, for wall displays |
| `colors` | – | `{ pv: "#E8A21A", battery: "#14A38B", grid: "#5B5FD6" }` |

## Configure consumers, base load and irradiance

In the "BYD Akku" dashboard: ✏ → Edit dashboard. At the bottom there is a choice for each tab: **show if there is data for
it** (default), **always show** or **do not show**. Below that you open the settings of the cards. For a single card:
**Edit**.

In the code editor of the dashboard it looks like this:

```yaml
type: custom:byd-akku
einstrahlung: false   # not set: only with data, true: always, false: never
grundlast_karte:
  from_hour: 2
verbraucher_karte:
  extra:
    - stat: sensor.router_energy
      name: Router
      part_of: Network cabinet
```

`verbraucher` is the "Consumers" tab, `grundlast` "Base load" and `einstrahlung` "Irradiance". More keys (directly in the
single card, in the dashboard under `verbraucher_karte:`, `grundlast_karte:` or `einstrahlung_karte:`). All three have
`title` and `language`.

**Consumers:**

| Key | Default | Meaning |
|---|---|---|
| `price` | energy dashboard | price per kWh, number or sensor |
| `extra` | – | more energy meters or details for devices: `[{ stat: sensor.…, name: Pump, group: Pool }]` |
| `extra`: `group` | – | devices of the same group share one row |
| `extra`: `part_of` | energy dashboard | is already part of this device and does not count twice |
| `hide` | – | hide devices, name or meter: `[Router]` |
| `max_day_kwh` | 150 | days with more kWh per device count as an error in the statistics |

**Base load:**

| Key | Default | Meaning |
|---|---|---|
| `load` | found or calculated | sensor for the power of the home |
| `from_hour`, `to_hour` | 1, 5 | the hours of the night, also across midnight |
| `days` | 30 | period when opened, 30 or 90 nights |
| `spike_w` | 300 | this many watts above the median of the night: the night does not count |
| `price` | energy dashboard | price per kWh, number or sensor |
| `consumers` | – | more devices: `[{ entity: sensor.…, name: Pump, part_of: Utility room }]`, also with `*` as a wildcard |
| `auto_consumers` | `true` | show devices from the energy dashboard |
| `show_consumers` | `true` | show "What runs at night?" |

**Irradiance:**

| Key | Default | Meaning |
|---|---|---|
| `radiation` | found | irradiance sensor in W/m² |
| `radiation_alt` | – | second sensor to switch to: `{ entity: sensor.…, name: Weather service }` |
| `planes` | solar meters in the energy dashboard | roof areas: `[{ stat: sensor.…, name: South, kwp: 6, since: "2025-04-01" }]` |
| `bright_kwh` | 1 | from this many kWh/m² a day counts for the comparison |
| `warn_percent` | 60 | bright days below this percentage of the target stand out |

With `kwp` you can also compare the areas with each other. Yields before `since` do not count, for example because other
modules were there.
