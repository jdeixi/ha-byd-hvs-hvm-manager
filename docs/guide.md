# BYD HVS/HVM Manager – Guide

> [!WARNING]
> **In development and not tested.** There are only pre-releases (2.0.0bN). So far the battery control has not
> controlled a real system. If you use 1.x, stay on 1.x until 2.0.0.

Deutsch: [anleitung.md](anleitung.md)

The guide has three pages:

| Page | What it covers |
|---|---|
| **This page** | setup, warnings, archive, moving from 1.x and from the old name, updates, troubleshooting |
| [Cards](cards.md) | reading and using the cards |
| [Battery control](control.md) | controlling the inverter: charging from the grid, charge & hold, brakes and more |

**Contents**

- [What it does](#what-it-does)
- [Requirements](#requirements)
- [1. Set up byd_hvs](#set-up-byd_hvs)
- [2. Install and set up](#install-and-set-up)
- [3. Create the dashboard](#create-the-dashboard)
- [4. Warnings on your phone](#warnings-on-your-phone)
- [5. Archive, BMS log and meters](#archive-bms-log-and-meters)
- [6. Battery control](#battery-control)
- [Bring in old data](#bring-in-old-data)
- [Experimental sensors](#experimental-sensors)
- [Moving from 1.x](#moving-from-1x)
- [Switching from the old name](#switching-from-the-old-name)
- [After every update](#after-every-update)
- [HA Container or Core](#ha-container-or-core)
- [If something does not work](#if-something-does-not-work)
- [Remove everything](#remove-everything)

## What it does

One integration for the BYD battery (HVS/HVM) on a Fronius GEN24. It brings everything along:

- **Cards:** the whole system in one picture, every cell of the battery, a whole day to play back, history & report,
  battery balance, PV statistics, power per device.
- **Warnings** on your phone: cell too low, spread too large, BMS error, a module getting weaker.
- **Archive:** every day of the battery is kept, plus the event log of the BMS.
- **Battery control:** charging from the grid, charge & hold, schedule, cell protection. It writes through
  fronius_modbus.

![Overview](bilder/en/01-overview.png)

You can stop after any stage. Everything up to there works on its own:

| Stage | Steps |
|---|---|
| **Show:** cards, archive, BMS log | 1 to 3 |
| **Warn:** messages on your phone | 4 and 5 |
| **Control:** only with a Fronius GEN24 Plus | 6 |

Showing and warning only read the battery. Nothing in the program rules out another inverter, but nobody has tried it
yet.

## Requirements

- Home Assistant **2024.11 or newer**: HA OS, Container or Core
  ([what differs with Container and Core](#ha-container-or-core)).
- BYD Battery-Box Premium **HVS or HVM**. The battery (BMU) must be reachable in your home network, at the same address
  you use for BYD Be Connect.
- The **byd_hvs** integration (step 1).
- For the control part: a Fronius **GEN24 Plus** and the **fronius_modbus** integration
  ([details](control.md#requirements)).
- For statistics, balance and timeline: the **energy dashboard** of Home Assistant with solar, grid and battery.

The display has been checked on an HVS with one tower. It also runs on one user's HVM with two towers. Nobody has
compared all values there yet. Other sizes have been tested with simulated data.

> **Marketplace or HACS?** Since Home Assistant 2026.11, HACS is built in and called **Marketplace**. This guide uses
> the new name. In older versions, open HACS instead and restart Home Assistant after installing an integration.

## Set up byd_hvs

**Step 1.** All battery data comes through the **byd_hvs** integration ("BYD HVS/HVM/LVS Battery").

1. **Settings → Marketplace** → search for "BYD" → open the entry by **bbr111** → **Install**.
2. **Settings → Devices & services → Add integration** → "BYD". Enter the address of the battery.
   ([↗ Start setup](https://my.home-assistant.io/redirect/config_flow_start/?domain=byd_hvs))
3. In byd_hvs, open **Configure** (cogwheel):
   - Switch on **Aggregate modules**. Without it there is no cell data and the cards stay empty.
   - Leave the **polling interval** of byd_hvs at its default (600 s). How often the values come is set in 2.0
     (default 30 s). If you set it to 30 to 60 s earlier: back to 600 s, otherwise the battery is polled twice.
4. **Enable the balancing sensor:** in byd_hvs open **Entities** → "Tower 1 Balancing Status" → ⚙ → **Enabled**. With
   several towers, one per tower. Without it the cards cannot show which cells are being balanced.

> **Only one connection:** The battery usually accepts only one connection. While BYD Be Connect or a logger on a PC is
> running, values are missing from time to time. Close Be Connect after use.

## Install and set up

**Step 2.**

1. **Settings → Marketplace → Add via link** → `https://github.com/jdeixi/ha-byd-hvs-hvm-manager` → **Add**. If
   no GitHub account is connected yet, the Marketplace asks for it now. In HACS: ⋮ → **Custom repositories**, type
   **Integration**.
2. Open "BYD HVS/HVM Manager" → ⋮ → **Include pre-releases** → confirm.
3. **Install**. Then **restart** Home Assistant.

> **Why step 2?** So far, 2.0 only has pre-releases. Without this step the Marketplace installs the latest interim state
> and offers every further one as an update. You can tell because it shows an ID like "9cd1f77" instead of "v2.0.0b…".
> Already installed that way? Switch it on afterwards and install the offered update to the pre-release.
>
> **In HACS** (Home Assistant before 2026.11): in the download window expand "Need a different version?" and pick the
> newest version. Then, among the entities of "BYD HVS/HVM Manager" in HACS, enable the switch "Pre-release" and turn it
> on, so that updates come from there too.

Without the Marketplace: download the newest pre-release from the
[release page](https://github.com/jdeixi/ha-byd-hvs-hvm-manager/releases), copy the folder
`custom_components/byd_hvs_manager` to `/config/custom_components/` and restart.

**Do you have 1.x?** Then read [Moving from 1.x](#moving-from-1x) first. Otherwise:

4. **Settings → Devices & services → Add integration** → "BYD HVS/HVM Manager".
   ([↗ Start setup](https://my.home-assistant.io/redirect/config_flow_start/?domain=byd_hvs_manager))
5. The dialog first checks what is there: ✓ found, ✗ missing, – cannot be checked yet. You can continue even with ✗.
   [What to do about ✗?](#if-something-does-not-work)
6. Fill in and **Submit**:

| Field | Recommendation |
|---|---|
| Polling interval (s) | 30 (default). With 0 only the interval of byd_hvs applies. |
| Read BMS log every (h) | every 3 h |
| Battery address | the suggestion. It is the address from byd_hvs. |
| Battery port | 8080 |

![Add integration](bilder/en/50-setup.png)

The cards, the archive and four key figures are now set up as well: cell spread, deviation of the weakest cell, lowest
and highest cell voltage. You do not need to add a resource.

**Everything else** is under **Settings → Devices & services → BYD HVS/HVM Manager → Configure**:

![Configure menu](bilder/en/51-menu.png)

## Create the dashboard

**Step 3.** Reload the page in your browser first. Then:

1. **Settings → Dashboards → Add dashboard**.
2. Under "Community dashboards" choose **BYD battery** and give it a name.

![Add dashboard](bilder/en/35-dashboard-picker.png)

The dashboard arranges itself every time you open it. It shows energy flow, statistics, heatmap, solar forecast and
battery. With Fronius Modbus, the "Control" tab is added, with Kostal or SMA (test) too. If there is data for them,
[consumers, base load and irradiance](cards.md#consumers-base-load-and-irradiance) follow.

![BYD battery dashboard](bilder/en/24-new-view-battery.png)

At the top right you choose between three views: [Neo 3, New and Classic](cards.md#neo-3-new-and-classic). The default is
"New", as in the picture.

**No "Community dashboards" on your system** (older versions of Home Assistant)? Then create an empty dashboard, ✏ → ⋮ →
**Raw configuration editor**, and enter only this:

```yaml
strategy:
  type: custom:byd-akku
```

**Prefer single cards?** On any dashboard: ✏ → **Add card** → e.g. "Battery cells". Which cards there are and how to
configure them is described under [Cards](cards.md#which-cards-there-are).

## Warnings on your phone

**Step 4.** Menu **Cell and early warning**. Both are set to **"Observe (send nothing)"** by default. They calculate but
do not send anything.

1. **Send to:** your phone with the Home Assistant app (`notify.mobile_app_…`) or "Notification in Home Assistant".
2. Set cell warning and early warning to **Active** → **Submit**.
3. On the "BYD HVS/HVM Manager" device press **Test push**. The message must arrive.

A real warning also appears as a notification in Home Assistant (bell), in case the phone cannot be reached.

| The cell warning reports | Default |
|---|---|
| a cell is too low | below 2.80 V for 1 minute |
| the spread is too large | above 350 mV for 10 minutes |
| the BMS reports an error | after 2 minutes |

| The early warning checks once a day (09:00) | Default |
|---|---|
| the weakest module is low | below −150 mV (healthy: −5 to −20 mV) |
| it is getting worse | by more than 40 mV within 30 days |
| the state of charge jumps when the battery runs empty | from 10 percentage points |
| the usable capacity is small | below 70 % of the nominal capacity |

You can change every threshold in the same dialog. For the early warning, 0 switches a check off. It needs the archive,
so give it a few days.

## Archive, BMS log and meters

**Step 5.** The archive and the BMS log are already running. Under **Configure → General** these fields are worth a
look:

**Daily archive.** Home Assistant usually keeps individual values for only 10 days. The archive saves the previous day
every night to `/config/byd_hvs_logger/archiv/`. That lets you play back old days, and it feeds "History & report". To
see whether it works, look at the sensor **Daily archive**: it shows the newest day, i.e. yesterday. The button **Write
daily archive now** fills in missing days of the last 9 days.

**BMS log.** The battery keeps its own event log: charging, balancing, calibration, errors. The integration reads it
every 3 hours. It needs the **Battery address** for that. To view it: button "BMS log" in the battery card.

**Energy counters of the inverter (recommended).** At low load the BMS measures too little current. The archive is more
accurate with the counters of the inverter. On Fronius, both come from fronius_modbus:

| Field | Sensor |
|---|---|
| Battery charged – energy counter | **Storage charging lifetime energy** |
| Battery discharged – energy counter | **Storage discharging lifetime energy** |

Other counters work too if they count in Wh, kWh or MWh and have long-term statistics. The archive then recalculates all
days once.

**Daily logs (optional, HVS only).** If you want to keep every single reading, enter an existing folder under **Daily
logs – folder**, preferably on a NAS. Files in the format of the BYD-Logger are written there every night, about 6 MB
per day. On HA OS, add the share under **Settings → System → Storage → Add network storage** (usage "Share") and enter
`/share/<name>`.

## Battery control

**Step 6, only with a Fronius GEN24 Plus.** Everything is off by default and nothing writes to the inverter. In short:

1. Set up fronius_modbus.
2. On the "Control" tab of the dashboard create the helpers: **Show → Create**.
3. Open the function in the menu, choose its fields, set the stage.
4. Test.

Step by step: **[Set up battery control](control.md#setup)**.

## Bring in old data

The **Data import** card fetches values from the time before Home Assistant: daily logs of the "BYD-Logger mit
Ladeleistungsbegrenzung" and Excel exports from Fronius Solar.web Premium. You need an administrator account, a browser
on a PC and Home Assistant 2026.11 or newer.

![Data import](bilder/en/28-data-import.png)

1. On a dashboard: **Add card → Manual** → `type: custom:daten-import-card`.
2. Tap "BYD-Logger" or "Solar.web" at the top and choose the folder or the files. Solar.web: export a report with all
   channels and 5-minute values, one file per year. If you have both, start with the BYD-Logger.
3. **Check the preview.** "Matches Home Assistant" means: where both the file and Home Assistant have values, they
   agree.
4. **Import.** The browser downloads a backup first. Values recorded by Home Assistant itself stay unchanged.
5. To go back, use **Undo** under "Earlier imports" on the same card.

## Experimental sensors

Two sensors are disabled by default. To try one: **Devices & services → BYD HVS/HVM Manager → Entities** → click the
sensor → ⚙ → **Enabled**. After about 30 seconds the Battery cells card shows a line marked "exp." in the module box.

**Balancing caught up:** how much charge a module has caught up through balancing in 30 days, e.g. "30 d +1.8 Ah". This
is calculated from the balancing minutes, not measured.

**Module lag:** how much less charge a module holds than the others in its tower, e.g. "1.0 Ah ±0.5" or "on par".
Checked on an HVS only.

- The sensor first learns the resistance of every cell. That takes days. Until then it shows "learning 47/100".
- Then it measures on the next charge through about 60 % at no more than 6 A. Until then it shows "waiting".
- It learns fastest when **⏱ Polling** at the bottom of the card is set to 20 s. With 60 s it takes about twice as long.
  If the values arrive less often than every 80 s, it does not learn. It then shows "polled too rarely" or "reading too
  slow".
- After at least 5 measurements over 21 days it also knows whether a module loses more charge every day than the others
  ("steady loss 35 mAh/day").

## Other inverters (test)

For Fronius there is nothing to do here. 2.0 can **read** an **SMA**, **Kostal Plenticore** or **Sungrow** inverter as
a test: state of charge and power. It writes nothing to the inverter (only exception: the device test for
[SMA](#sma-device-test-stage-4-test) and [Kostal](#kostal-device-test-stage-4-test), only at the push of a button).
2.0 can only control a Fronius. With Kostal or SMA the battery control can **observe only**, as a test (see
[SMA](#sma) and [Kostal](#battery-control-observe-only-test)). Whether and how 2.0 will really control an SMA, Kostal
or Sungrow is still open.

**A reminder to charge fully** already works with Kostal and SMA: create the helpers on the **Control** tab, choose the stage
**Active** under **Configure → Full charge**, then set "Full charge" in the card to **Remind** and enter the number of days.
If the battery has not been full for that long, a message arrives at the check time. 2.0 cannot charge it there.

**Test status:** Reading, "Observe only" and the device test have run on a real Kostal Plenticore and a real SMA Sunny
Tripower Smart Energy. Reading a Sungrow has so far only been tried with a simulated device.

### SMA

1. Turn on Modbus TCP at the inverter (usually needs installer access). Port usually 502, device number usually 3.
2. **Devices & services → BYD HVS/HVM Manager → Configure → Inverter** → “SMA – read-only (test)”, enter the address,
   save.
3. 2.0 reloads and runs a read probe. The result is in the sensor **SMA read probe**: “Passed”, “Not passed” or “No
   connection”, details in the attributes. To repeat it: button **Start SMA read probe**.
4. After that 2.0 reads **SMA state of charge**, **SMA charge power**, **SMA discharge power** and **SMA AC power**
   every 30 seconds.

Good to know:

- 2.0 opens one connection per read and closes it right away. Something else reading over Modbus at the same time should
  work. But the SMA only accepts a few connections at once: while testing, watch whether your other Modbus values get
  gaps.
- Hints in the probe (attribute `hinweise`): `steuerung_nicht_verfuegbar` = the inverter does not accept battery
  commands from outside. `rueckfall_bleibt` = it is set to keep the last value after a command from outside. The
  discharge block from the device test still ended after a good 5 minutes on a real device with this setting.
  `rueckfall_unbekannt` = could not be read. `soc_weicht_ab` = state of charge from SMA and byd_hvs differ by more than
  10 points. `geraetetyp_unbekannt` = not a Sunny Tripower Smart Energy from the list.

**Test stage 3 – observe only:** 2.0 also creates **SMA storage control mode**, **SMA grid charge power** and **SMA grid
discharge power**. They write nothing. Enter them under **Configure → Battery control** (the dialog suggests them),
stage “Observe only”. Then create the helpers on the **Control** tab of the "BYD battery" dashboard ([Create the
helpers](control.md#1-create-the-helpers)). The logbook then shows what 2.0 would write, e.g. for charging from the
grid “SMA: would write 41259 = 2289, 40793 = 500 W, 40795 = 500 W, …, every 30 s”. 2.0 only uses the setpoint
(40151/40149) with 41193 = 2507 (fallback value). The card then says "Would charge from the grid to …". Finally press
**Stop now**: while only observing, the mode does not end by itself.

#### SMA device test (stage 4, test)

Here 2.0 writes to the SMA for the first time, **only at the push of a button and only while you are there**. The test
checks whether the inverter follows the commands that "Observe only" so far just writes to the logbook. Battery control
stays on "Observe only".

On a real Sunny Tripower Smart Energy 5.0 the test ran to the end on 22 December 2026. The inverter followed in seven of
eight steps; "Block charging" could not be checked, because there was no sun in the evening. The battery was about 60 W
off the command: 440 W at "discharge 500 W", 560 W at "charge 500 W". The fallback came after a good 5 minutes. This run
did not show whether it discharges more than the house needs: the house was using about 2 kW.

2.0 writes the operating mode (41259) and the charge and discharge limits (40793–40801). It forces at most 500 W. It never
writes the setpoint (40149/40151), the reserve or other settings. The steps, 2 minutes each:

| Step | 2.0 writes | follows if |
|---|---|---|
| Automatic with open limits | automatic, limits open | the battery charges or discharges with more than 650 W |
| Block discharging | discharge limit 0 W | the battery stops discharging |
| Block charging | charge limit 0 W | the battery stops charging |
| Limits 500 W | both limits 500 W | the battery charges or discharges with at most about 500 W (350–650 W) |
| Grid charging 500 W | mode "charge", 500 W | the battery charges with 250–800 W |
| Discharging 500 W | mode "discharge", 500 W | the battery discharges with 250–800 W |
| Back to automatic | automatic with open limits, once | the inverter regulates by itself again |
| Fallback without writing | discharge limit 0 W once, then nothing | the battery discharges again by itself |

The last step shows what happens if Home Assistant fails: after a few minutes the inverter should regulate by itself again.
The log gives the measured time. If the lock stays, 2.0 lifts it itself at the end.

"Cannot be checked" means: without a command the battery would have done the same. "Block discharging" for example if it was
not discharging before. The result is clearest with a steady load of about 1 kW, e.g. in the evening with a fan heater.
"Grid charging" and "Discharging" only run with their tick. When discharging, whatever the house does not need goes into
the grid.

Before the test:

1. Switch off everything that writes to the inverter itself: your own automations, another Modbus program and
   forecast-based charging in the Sunny Home Manager. Otherwise the two overwrite each other.
2. **Configure → SMA device test:** tick "Allow the device test" and "I am there during the test …", allow grid charging
   and discharging if you want, save. 2.0 then creates two buttons and the sensor **SMA device test**.

The test:

1. Button **Start SMA read probe**, wait for "passed".
2. Within 10 minutes, button **Start SMA device test** (admins only). It only starts with 30–80 % state of charge and if the
   inverter accepts commands from outside (31061). Otherwise a message says what is missing.
3. With the defaults the test takes at most about 22 minutes. The sensor shows the step, its attributes the log with the measured
   power, the logbook every step.
4. **Abort SMA device test** stops at once. After that 2.0 writes "automatic, limits open" at most once, then nothing. The
   same happens if the state of charge goes below 25 % or above 85 %, the inverter refuses a command, there is no reading
   twice in a row, the battery charges or discharges at more than twice the command, or HA reloads. If the open limits in
   the first step already do not work, 2.0 writes nothing more at all; the inverter then regulates by itself again after
   its fallback time.
5. After the test, untick "Allow the device test" again and switch your own automations back on.

Please report the log (attribute `protokoll` of the sensor). 2.0 does not read a serial number.

### Kostal Plenticore

1. Turn on “Modbus / SunSpec (TCP)” in the inverter's web portal. Port 1502, device number (unit ID) usually 71.
2. **Devices & services → BYD HVS/HVM Manager → Configure → Inverter** → “Kostal Plenticore – read-only (test)”, enter
   the address, save. If the port still says 502 or the device number still says 3, 2.0 takes 1502 or 71 by itself.
3. 2.0 reloads and runs a read probe. It takes about 20 seconds, because 2.0 waits 1 second between two reads (as Kostal
   recommends). The result is in the sensor **Kostal read probe**. To repeat it: button **Start Kostal read probe**.
4. After that 2.0 reads **Kostal state of charge**, **Kostal battery power** (minus = charging, plus = discharging),
   **Kostal meter power** (the sign depends on where the meter sits) and **Kostal AC power** every 30 seconds.

Good to know:

- If another program already reads the Kostal over Modbus (e.g. evcc), the two may get in each other's way. While
  testing, watch whether values go missing there. 2.0 opens one connection per read and closes it right away.
- “Passed” depends only on state of charge and battery power. The other values are in the attributes as well, together
  with model, firmware and the byte order (`CDAB` from the factory, or `ABCD`). 2.0 does not read a serial number.
- 2.0 only shows **Kostal meter power** and **Kostal AC power** once the probe has confirmed the byte order (the state of
  charge with decimals matches the whole-number one). Until then they stay empty instead of showing wrong numbers.
- Hints in the probe (attribute `hinweise`): `steuerung_nicht_modbus` = external battery control is not set to
  “Modbus”. Controlling it later would need this setting, usually with installer access. `steuerung_unbekannt` = could
  not be read (older firmware; a first-generation Plenticore with UI 01.30.12092 does read it). `byte_reihenfolge` =
  the state of charge with decimals does not match the whole-number one, so the byte order is probably wrong. Meter
  and AC power then stay empty. Please report it. `soc_weicht_ab` = state of charge from Kostal and byd_hvs
  differ by more than 10 points.

#### Battery control: observe only (test)

With Kostal the [battery control](control.md) can already run along **without writing anything**. The logbook shows
what 2.0 would send to the inverter.

1. For this 2.0 creates three entities that write nothing: **Kostal storage control mode**, **Kostal grid charge
   power** and **Kostal grid discharge power** (the name says "test, writes nothing").
2. **Configure → Battery control:** the three fields are already filled in. Stage **Observe only**, save. With Kostal
   the dialog does not accept "Active".
3. "BYD battery" dashboard → **Control** tab → create the helpers, as in
   [Create the helpers](control.md#1-create-the-helpers).
4. If you start e.g. **Charge from grid**, the logbook says something like "Kostal: would write 1034 = −500 W, every
   10 s". Nothing changes on the inverter. The line belongs to the helper **Akku Modus**, not to the device "BYD
   HVS/HVM Manager": look in the activity without a filter or at the helper. The card says "Would charge from the grid
   to …".
5. Finally press **Stop now**. While only observing, the mode does not end by itself.

Leave the other control functions on "Observe only". The only exception is the full charge: it may
[remind you](#other-inverters-test). If external battery control on the Kostal is not set to "Modbus", the
logbook adds that the inverter would ignore the command.

#### Kostal device test (stage 4, test)

Here 2.0 writes to the Kostal for the first time, **only at the push of a button and only while you are there**. The
test checks whether the Kostal follows the commands. Battery control stays on "Observe only".

What 2.0 writes: only registers 1034 (battery power setpoint, at most 500 W), 1038 and 1040 (charge and discharge
limit). Never the minimum state of charge (1042), never settings. The steps, 2 minutes each:

| Step | 2.0 writes | follows if |
|---|---|---|
| Block charging | charge limit 0 W | the battery stops charging |
| Block discharging | discharge limit 0 W | the battery stops discharging |
| Limits 500 W | both limits 500 W | the battery charges or discharges with about 500 W (475–650 W) |
| Grid charging 500 W | setpoint −500 W | the battery charges with 250–800 W |
| Discharging 500 W | setpoint +500 W | the battery discharges with 250–800 W |
| Back to automatic | nothing any more | the Kostal regulates by itself again after its timeout |

If the battery does not charge at all before "Block charging", the result is "not testable" (the same for
discharging). If battery power before the test was already close to 500 W (charging or discharging with 200–800 W),
"Grid charging" or "Discharging" is not testable: following the command would look like doing nothing. At night the
battery discharges with the house load. The result is clearest with a steady load of about 1 kW, e.g. a fan heater.
If clouds pass during the test, a step also becomes "not testable": "Block charging" for example if the battery does
not charge after the release either.
Without the tick "Grid charging is allowed for me" 2.0 skips the step "Grid charging".

Before the test:

1. On the Kostal, set battery control to **"external via protocol (Modbus TCP)"**. This usually needs the installer
   access in the web portal. The **timeout** of the external control is there too: that long after the last command,
   the Kostal regulates by itself again. It is in the battery settings right below "Battery control", named roughly
   **"Timeout of ext. battery control [s]"** (German portal: „Timeout ext. Batteriesteuerung [s]“). The field only
   appears once external control via protocol (Modbus TCP) is selected (seen on a Plenticore G1 with UI 01.30, set to
   180 s there). Do **not** use the waiting time under grid and system protection → start-up conditions: that one
   applies after a grid fault. 2.0 needs at least 30 seconds, because it writes again every 10 seconds.
2. Nothing else may control the battery at the same time (evcc, another Modbus program, changes via the Kostal
   integration).
3. **Configure → Kostal device test:** tick "Allow the device test" and "I am there during the test …", enter the
   timeout from the web portal, save. 2.0 then creates two buttons and the sensor **Kostal device test**.

The test:

1. Button **Start Kostal read probe**, wait for "passed".
2. Within 10 minutes, button **Start Kostal device test** (admins only). It only starts with 30–80 % state of charge, at least
   5 points above the minimum state of charge (1042), a confirmed byte order and battery control set to Modbus. Otherwise a message says what is missing.
3. With the defaults the test takes about 12 minutes plus the timeout (about 15 minutes with 180 s). The sensor shows the step, its attributes the
   log with the measured power, the logbook every step.
4. **Abort Kostal device test** stops writing at once. After that 2.0 writes 1034 = 0 and the limits from before exactly
   once, then nothing. The same happens if the state of charge goes below 25 % or above 85 %, the Kostal refuses a
   command, there is no answer twice in a row, reading back the setpoint (1034) shows something else, or HA reloads.
   If 1038/1040 read back something else, the log notes it (`zurueck_abweichend`) and the test goes on.
5. After the test, untick "Allow the device test" again. The buttons and the sensor then disappear.

Please report the log (attribute `protokoll` of the sensor). 2.0 does not read a serial number here either.

### Sungrow SH-RT and SH-RS

1. Best use the inverter's LAN port, not the Wi-Fi stick (WiNet-S). On the stick Modbus TCP is off from the factory,
   and after a firmware update some users saw the state of charge get stuck there. Port 502, device number usually 1.
2. **Devices & services → BYD HVS/HVM Manager → Configure → Inverter** → “Sungrow SH-RT/SH-RS – read-only (test)”,
   enter the address, save. If the device number still says 3 or 71, 2.0 takes 1 by itself.
3. 2.0 reloads and runs a read probe. It takes about 20 seconds, because 2.0 waits 1 second between two reads. The
   result is in the sensor **Sungrow read probe**, with model (e.g. SH10RT-V112) and firmware. To repeat it: button
   **Start Sungrow read probe**.
4. After that 2.0 reads **Sungrow state of charge**, **Sungrow battery power** (minus = charging, plus = discharging),
   **Sungrow meter power** (plus = import, minus = export) and **Sungrow AC power** every 30 seconds.

Good to know:

- The Sungrow only accepts a few Modbus connections at once. If a Sungrow integration or evcc is already running, it may
  get tight. While testing, watch whether values go missing there. If an answer does not come, 2.0 only asks again
  after 2 minutes, because the Sungrow needs a pause after overload.
- “Passed” depends on device code and state of charge. 2.0 does not read a serial number. Power above 100 kW is not
  shown; the sensors then stay empty.
- Hints in the probe (attribute `hinweise`): `akku_w_alte_firmware` = the firmware does not know the battery power
  register yet, “Sungrow battery power” stays empty. `byte_reihenfolge` = the power values make no sense. Please
  report it. `leistung_unplausibel` = a single power value is above 100 kW, its sensor stays empty.
  `ems_nicht_eigenverbrauch` = the inverter is not in self-consumption mode, maybe another program already controls
  it. `min_soc_ueber_ladestand` = the minimum state of charge in the inverter is above the state of charge; then the
  Sungrow charges from the grid at full power. `geraetetyp_unbekannt` = not an SH-RT/SH-RS from the list.
  `soc_weicht_ab` = state of charge from Sungrow and byd_hvs differ by more than 10 points. That is how users noticed
  the stuck state of charge over the Wi-Fi stick.
- Battery: Sungrow's own compatibility list (version 4.3 of 01.06.2026) names BYD HVS 5.1–12.8 and HVM 11.0–22.1 for
  all SH-RT versions (V112 and -20 included). HVM 8.3 is not there. BYD's own list only names “SH…RT” without V112.

### Troubleshooting

Download the diagnostics. The inverter's address is not in there. If the probe got no connection, 2.0 repeats it every
30 seconds by itself. If you switch the type in the dialog, 2.0 removes the read sensors of the other type.

## Moving from 1.x

The move takes over the settings, the state and the entities of the companion integration. The entities keep their IDs.
History, statistics, dashboards and your automations carry on.

1. Do you have the automation **"Akku – BMS-Log lesen"** (read BMS log)? Switch it off. Otherwise two places read the
   log.
2. **Settings → Devices & services → BYD HVS/HVM Logger** → ⋮ → **Disable**. **Do not delete it:** 2.0 can only take
   over from a disabled 1.x.
3. **Add integration** → "BYD HVS/HVM Manager". **"Take over from 1.x"** appears. Leave the box ticked → **Submit**.
4. **Uninstall** the 1.x **card package** ("HA BYD HVS/HVM Logger – Karten") in the Marketplace. 2.0 brings all cards
   itself. More under [Clean up](#clean-up).
5. **Fully reload** the page in the browser: Ctrl+F5 (Mac: Cmd+Shift+R), in the app **Settings → Companion app →
   Troubleshooting → Reset frontend cache**.

![Take over from 1.x](bilder/en/52-move.png)

After that:

- **Warnings:** thresholds and recipient come from your old automations if there is exactly one of each. The stage is
  "Observe (send nothing)".
- **Control:** all functions are "Off". Their dialogs suggest the values of your old automations.
- The 1.x **helpers** stay. 2.0 keeps working with them.
- **Archive and BMS log** stay where they are.
- Do not switch 1.x on again. If you do, 2.0 stops, so that the two never poll the battery at the same time.
- **Polling:** 2.0 takes over the interval from 1.x. If it is 0, best let 2.0 fetch the values every 30 s
  (**Configure → General** or “⏱ Polling” in the card) and set the interval in byd_hvs back to 600 s. If it already
  has a number and byd_hvs is at 30 to 60 s: set byd_hvs back to 600 s.

### Switch functions over

One function at a time, preferably battery control first:

1. Choose the stage **Observe only** in the menu. For a few days compare in the logbook what 2.0 would have done with
   what the old automation did. Functions set to "Active" in the card then say in grey "Old automation in control, 2.0
   observes" when you open them. That is how it should be. Battery control and charge & hold do not have this note.
2. Switch the old automation off (**Settings → Automations & scenes**). Do not delete it yet. Only do this while the
   battery mode is "Automatic" and nothing is charging, holding or braking. Otherwise nobody ends it. For charging from
   the grid the card then shows a warning, and **Reset** ends it. With several inverters with a battery the warning needs
   the register sensors ([Control](control.md)).
3. Stage **Active**.

While the old automation is still on, 2.0 keeps observing. So two places never switch the inverter. **Repairs** names
the one that is still on. Only the warnings send anyway: if the old one is still on, every message arrives twice.

| Menu | replaces the 1.x automation |
|---|---|
| Cell and early warning | "BYD battery – cell warning", "BYD battery – early warning" |
| Charge & hold | "Charge & hold", "Charge block while holding" |
| Brakes | "Charge brake", "Discharge brake", "Charge limit" |
| Grid target | "Cap peaks and feed in" |
| Grid charging by price | – (new in 2.0) |
| all others | the automation with the same name |

### Clean up

The menu **Clean-up after the move from 1.x** shows your old automations for each function and what you can do with
them. It changes and deletes nothing.

| Verdict | means |
|---|---|
| can be deleted | Nothing is lost. |
| save the dialog … once first | The values are in the dialog but not saved yet. |
| compare yourself / check yourself | The list cannot tell for sure. It gives the reason. |
| switch off / still needed | It is still running. |

Do not delete the **helpers**: 2.0 reads them. The 1.x **card package** ("HA BYD HVS/HVM Logger – Karten"), however,
should be **uninstalled**: 2.0 brings all cards itself. If it stays installed, the browser loads every card twice, and
on a slow network the old one sometimes runs instead of the new one. The "Package" window then shows a grey hint with the way
to remove it; older cards report every card in orange as "loaded more than once" instead.

- In the Marketplace open the card package → **Uninstall**. The Marketplace removes the resource itself.
- If you added the cards by hand (e.g. `/local/…`): under **Settings → Dashboards → ⋮ → Resources** delete the line with
  `ha-byd-hvs-hvm-logger.js`.
- Then fully reload the page (see above).

If a browser has loaded the package, the list names it with version and time (kept until the next Home Assistant
restart). If nothing is listed, it is not certain that none is loaded: it is only detected from 1.x v1.49.0 on.

### Back to 1.x

**One function:** set the stage to "Off" and switch the old automation on again.

**All the way back:**

1. First [shut the control down](#remove-everything) (step 1 there).
2. **Delete** BYD HVS/HVM Manager (Devices & services → ⋮ → Delete).
3. **Enable** BYD HVS/HVM Logger again. It then has all its old entities, and the history stays. What you enabled or
   disabled yourself, e.g. an experimental sensor, is back at its default.
4. Switch the old automations on again, including "Akku – BMS-Log lesen".
5. If you removed the 1.x card package: install it again in the Marketplace.

## Switching from the old name

Up to 2.0.0b10 the integration was called **“Fronius Battery Manager”**. The Marketplace does not let the new name
through as an update. It reports that the domain has changed and asks you to uninstall. **Do not uninstall** and **do
not delete** the old entry under “Devices & services”: settings, device and most entity IDs would be lost. Until you
switch over, dismiss the update with **“Skip”**. The old version keeps running unchanged.

This is how to switch over without losing anything. You need access to the `/config` folder once, e.g. via Samba share
or Studio Code Server.

1. Make a backup.
2. Download the newest pre-release from the [release page](https://github.com/jdeixi/ha-byd-hvs-hvm-manager/releases)
   (**Source code (zip)**). From it, copy only the folder `custom_components/byd_hvs_manager` to
   `/config/custom_components/`, next to the old folder `fronius_battery_manager`. Leave the old one alone.
3. **Restart** Home Assistant.
4. **Settings → Devices & services → Add integration** → “BYD HVS/HVM Manager”. **“Switch over from “Fronius Battery
   Manager””** appears. Confirm. If the normal setup dialog appears instead: cancel.
5. **Settings → Repairs** → “Remove the old version “Fronius Battery Manager”” → confirm. This deletes the old,
   switched-off entry and the old folder.
6. **Restart** Home Assistant. The Marketplace now lists 2.0 as “not installed”.
7. **Settings → Marketplace** → open “BYD HVS/HVM Manager” → ⋮ → **Include pre-releases** (unless it already says
   “Exclude pre-releases”) → **Install** → **restart** Home Assistant. From now on,
   updates come through the Marketplace again. Without a connected GitHub account it does not look for them by
   itself, though: it only shows a new update once you open the “BYD HVS/HVM Manager” page in the Marketplace (once
   per Home Assistant restart).
8. **Fully reload** the page in the browser: Ctrl+F5 (Mac: Cmd+Shift+R), in the app **Settings → Companion app →
   Troubleshooting → Reset frontend cache**. Until then the browser still runs the old cards: their “Package” window
   shows no 2.0 line and they do not know the 2.0 control.

Afterwards:

- **Settings and stages** are as before. What was “Active” stays active.
- **Entities** keep their IDs (`…fronius_battery_manager_…`). History, statistics, dashboards and automations keep
  working. The shown name now starts with “BYD HVS/HVM Manager”, unless you gave it one yourself.
- **The device** stays the same, with its area and name.
- **Archive, BMS log and daily logs** stay where they are.
- Do not switch the old version on again. Otherwise the new one stops, so that never both control the battery.

## After every update

1. **Restart** Home Assistant. Integration and cards only change with the restart.
2. Reload the page in your browser.
3. Check that the new version is running:
   - **Integration:** Devices & services → BYD HVS/HVM Manager → device, line "Version …".
   - **Cards:** button **Package** in the battery card. It shows the version of each card in your browser.
   - If the version of the integration ends in **".dev0"**, you have an interim state instead of the pre-release. To fix
     it: [Install, step 2](#install-and-set-up).

If the browser still shows the old version: Ctrl+F5 (Mac: Cmd+Shift+R). In the app: **Settings → Companion app →
Troubleshooting → Reset frontend cache**.

If an update brings a new helper, battery control tells you: "Helpers of the package missing" → **Show → Create**.

## HA Container or Core

Everything works as on HA OS. Only this differs:

- **Copying without the Marketplace:** with Container, `/config` is the folder on the host that `docker-compose.yml`
  mounts under `volumes` (e.g. `./config:/config`). With Core it is the configuration folder of Home Assistant.
- **Daily logs on a NAS:** there is no **network storage** menu. Mount the share on the host and pass it to the
  container as a volume, e.g. `/mnt/nas/akkulogs:/media/akkulogs`. As the folder enter a subfolder as the container sees
  it, e.g. `/media/akkulogs/byd`. The integration does not create it. That way a share that is not connected gets
  noticed.
- **Network:** the container must reach the battery. `network_mode: host` does the job.

## If something does not work

First look under **Settings → Repairs**. It says what is missing and how to fix it. The hints disappear by themselves
once it is right.

### ✗ in the check

| Line | What to do |
|---|---|
| ✗ byd_hvs is set up | Install and add byd_hvs: [step 1](#set-up-byd_hvs). |
| ✗ byd_hvs delivers values | Is the battery reachable in the network? Close Be Connect and loggers on the PC. After a restart wait a few minutes. |
| ✗ Module sensors | byd_hvs → **Configure** → switch on **Aggregate modules**. |
| ✗ Balancing sensor | byd_hvs → **Entities** → "Tower 1 Balancing Status" → ⚙ → **Enabled**, one per tower. |
| ✗ Recorder | The recorder is switched off in `configuration.yaml`, or it does not start: Settings → System → Logs. |
| – | Cannot be checked yet. It clears up once the line above is right. |

### Cards and data

| Problem | Solution |
|---|---|
| "Custom element doesn't exist" | Reload the page (Ctrl+F5), in the app reset the frontend cache. Still there? Is BYD HVS/HVM Manager running under Devices & services? |
| The card says "No cell data" | The card gives the reason. Usually "Aggregate modules" is off in byd_hvs. |
| Tiles at the top stay empty, the cells are there | The card tells admins which sensor is missing. "Switched off": enable it in byd_hvs under Entities. If it has a different name, enter it in the card: `entities: { soc: sensor.… }`. |
| "Balancing unknown" | Enable the balancing sensor, see above. |
| Values arrive rarely | Set **⏱ Polling** at the bottom of the card to 30 s. |
| byd_hvs is "unavailable" at times | Close Be Connect or a logger on the PC. |
| Key figure sensors no longer deliver anything | Old entries from 1.x block the name. Repairs lists them: open the sensor → ⚙ → **Delete**. The integration creates it again, and the history carries on. |
| The trend is empty | It fills up from the day of setup, one point per day. |
| "Play back a day" only goes back 10 days | Older days come from the archive. Does the sensor "Daily archive" show yesterday? |
| Message "Battery daily archive failed" | The message gives the reason. Then press **Write daily archive now**. |
| The "BMS log" button shows old entries | Is the battery address set under **General**? |
| "Module lag" stays at "learning 0/100" | Do the values arrive often enough? It only learns from current steps between 30 and 90 % state of charge. That takes days. |
| A warning did not reach the phone | Press **Test push**. If the service is missing, Repairs says so. |

### Balance, statistics and timeline

| Problem | Solution |
|---|---|
| "No battery in the energy settings" | Settings → Dashboards → Energy, section "Home battery storage": one counter each for charging and discharging. |
| "No electricity prices" | In the same dialog enter the prices for import and export at the grid. |
| Timeline: "No forecast: the battery discharges, but …" | Values are missing for the home battery storage. Do not swap the counters and do not use the same one twice. After new counters it takes a good week. |

Questions about the control part: [If the control does not do what it
should](control.md#if-the-control-does-not-do-what-it-should).

### Get help

- **"Package" button** in the battery card → **Copy for troubleshooting**. The text contains no serial number, addresses
  or names.
- **Diagnostics:** Devices & services → BYD HVS/HVM Manager → ⋮ → **Download diagnostics**. The battery address and
  the recipient of the messages are redacted in it.
- Bugs and questions: [issues on GitHub](https://github.com/jdeixi/ha-byd-hvs-hvm-manager/issues).

## Remove everything

Best in this order:

1. **Shut the control down.** Press **Reset everything** on the device or in the "Battery control" card (or by hand:
   mode to **Automatic**, end charge & hold, all stages to "Off"). Wait until the storage control mode of the inverter
   is `auto` and the backup reserve has its usual value. Then set every function in the menu to **Off**. Deleting alone
   resets nothing: the inverter stays as it was last set.
2. Remove the **cards** from your dashboards and delete the "BYD battery" dashboard (Settings → Dashboards).
3. **Delete the integration:** Devices & services → BYD HVS/HVM Manager → ⋮ → **Delete**. Entities, device and hints
   disappear with it.
4. **Files:** in the Marketplace "BYD HVS/HVM Manager" → ⋮ → **Remove**; without the Marketplace delete the folder
   `custom_components/byd_hvs_manager`. Then restart.
5. **Helpers:** Settings → Devices & services → **Helpers**, category "BYD battery". Only delete them if you no longer
   use 1.x either.

**What stays:**

- `/config/byd_hvs_logger/` with the daily archive and the BMS log. **1.x uses the same folder.** Only delete it if you
  no longer need the data. Daily logs in a folder of their own stay there.
- up to four small files `byd_hvs_manager.…` in `/config/.storage/`. They do no harm. If you set the integration
  up again, it carries on from there.
- the long-term statistics. **Developer tools → Statistics** offers to delete them once the sensors are gone.
- byd_hvs and fronius_modbus. They are integrations of their own.
