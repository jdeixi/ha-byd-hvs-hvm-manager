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
- [Languages](#languages)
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

Showing and warning only read the battery, the inverter does not matter for that. Without Fronius, 2.0 already runs on two
real systems, with Kostal and with SMA. Warnings and archive have not been checked separately there yet.

## Requirements

- Home Assistant **2024.11 or newer**: HA OS, Container or Core
  ([what differs with Container and Core](#ha-container-or-core)).
- BYD Battery-Box Premium **HVS or HVM**. The battery (BMU) must be reachable in your home network, at the same address
  you use for BYD Be Connect.
- The **byd_hvs** integration (step 1).
- For the control part: a Fronius **GEN24 Plus** and the **fronius_modbus** integration
  ([details](control.md#requirements)).
- For statistics, balance and timeline: the **energy dashboard** of Home Assistant with solar, grid and battery. To set it
  up: **Settings → Dashboards**, "Energy" row → **⋮ → Edit** (in older versions tap the row).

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
   - Switch on **Aggregate cell data per module**. Without it there is no cell data and the cards stay empty.
   - Leave the **Scan Interval** of byd_hvs at its default (600 s). How often the values come is set in 2.0
     (default 30 s). If you set it to 30 to 60 s earlier: back to 600 s, otherwise the battery is polled twice.
4. **Enable the balancing sensor:** in byd_hvs open **Entities** → "Tower 1 Balancing Status" → ⚙ → **Enabled**. With
   several towers, one per tower. Without it the cards cannot show which cells are being balanced.
   **Not in the list?** Under **Settings → Entities**, Home Assistant hides disabled sensors. Untick "Enabled" there in
   the filter under **Status**.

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
| no values at all arrive from the battery | after 30 minutes, fixed |

| The early warning checks once a day (09:00) | Default |
|---|---|
| the weakest module is low | below −150 mV (healthy: −5 to −20 mV) |
| it is getting worse | by more than 40 mV within 30 days |
| the state of charge jumps when the battery runs empty | from 10 percentage points |
| the usable capacity is small | below 70 % of the nominal capacity |

You can change every threshold in the same dialog. For the early warning, 0 switches a check off. It needs the archive,
so give it a few days.

To avoid the same message over and over, the cell warning then stays silent for 6 hours and the early warning for 7 days.
Only a BMS error still comes through. What 2.0 merely observed does not count: once you switch to **Active**, the next
warning is sent in any case, even if the cause was already there before.

## Archive, BMS log and meters

**Step 5.** The archive and the BMS log are already running. Under **Configure → General** these fields are worth a
look:

**Daily archive.** Home Assistant usually keeps individual values for only 10 days. The archive saves the previous day
every night to `/config/byd_hvs_logger/archiv/`. That lets you play back old days, and it feeds "History & report". To
see whether it works, look at the sensor **Daily archive**: it shows the newest day, i.e. yesterday. The button **Write
daily archive now** fills in missing days of the last 9 days. If the power sensor of the battery is set to kW or MW in Home
Assistant, 2.0 converts it, and temperatures in °F or K too. After a module was removed or added, each day counts the modules that
were there on that day.

**BMS log.** The battery keeps its own event log: charging, balancing, calibration, errors. The integration reads it
every 3 hours. It needs the **Battery address** for that. To view it: button "BMS log" in the battery card. If the clock of
the battery is wrong, 2.0 corrects for it, even if someone sets it. Entries already stored do not change.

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

**Module replaced on (only after a change of modules).** If a module was replaced by an identical one, enter the day. The
integration does not notice this by itself. "Weakest module", "Balancing caught up" and "Module lag" then only count what
came after that day. Until there is enough data, they have no value. The archive itself stays complete. To clear the date
again, tick the box below it. It applies to all towers. If a module was added or removed, enter the day as well:
"Balancing caught up" and "Module lag" usually notice that from the number of modules, "Weakest module" does not.

## Battery control

**Step 6, only with a Fronius GEN24 Plus.** As a test, 2.0 can
[control Kostal and SMA by hand](#control-kostal-or-sma-by-hand-test). Everything is off by default and nothing writes to
the inverter. In short:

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
sensor → ⚙ → **Enabled**. If they are not in the list, untick "Enabled" in the filter under **Status**. After about 30
seconds the Battery cells card shows a line marked "exp." in the module box.

**Balancing caught up:** how much charge a module has caught up through balancing in 30 days, e.g. "30 d +1.8 Ah". This
is calculated from the balancing minutes, not measured.

**Module lag:** how much less charge a module holds than the others in its tower, e.g. "1.0 Ah ±0.5" or "on par".
Checked on an HVS only.

- The sensor first learns the resistance of every cell. That takes days. Until then it shows "learning 47/100".
- Then it measures on the next charge through about 60 % at no more than 6 A. Until then it shows "waiting". The charge has
  to begin well below that and go well above it, otherwise it does not count.
- It learns fastest when **⏱ Polling** at the bottom of the card is set to 20 s. With 60 s it takes about twice as long.
  If the values arrive less often than every 80 s, it does not learn. It then shows "polled too rarely" or "reading too
  slow".
- After at least 5 measurements over 21 days it also knows whether a module loses more charge every day than the others
  ("steady loss 35 mAh/day"). Before that it says "learning, measurements span 6 of 21 days". What counts is the days
  between the first and the last measurement, not calendar days: without a new measurement the number stays the same.
- After a replacement with an identical module, enter the day under **Module replaced on**
  ([Archive, BMS log and meters](#archive-bms-log-and-meters)). It then starts learning again once.

## Other inverters (test)

For Fronius there is nothing to do here. 2.0 can **read** an **SMA**, **Kostal Plenticore** or **Sungrow** inverter as
a test: state of charge and power. On its own it writes nothing to the inverter. With SMA and Kostal you can go further,
step by step:

1. **Observe only** ([SMA](#sma), [Kostal](#battery-control-observe-only-test)): battery control runs along and writes
   nothing.
2. **Device test** ([SMA](#sma-device-test-stage-4-test), [Kostal](#kostal-device-test-stage-4-test)): 2.0 writes briefly,
   only at the push of a button.
3. **[Control by hand](#control-kostal-or-sma-by-hand-test)**: only after the device test and only with your ticks.

The automatic functions still only control a Fronius, with one exception: the
[full charge](#full-charge-with-kostal-or-sma-test). 2.0 can only read a Sungrow.

**2.0 does not provide meters in kWh for these inverters,** only state of charge and power. But statistics, heatmap,
balance and solar forecast need meters in the energy dashboard: solar, grid and battery. They have to come from another
integration, for example the one for your inverter or your electricity meter.

**A reminder to charge fully** already works with Kostal, SMA and Sungrow: create the helpers on the **Control** tab, choose
the stage **Active** under **Configure → Full charge**, then set "Full charge" in the card to **Remind** and enter the number
of days. If the battery has not been full for that long, a message arrives at the check time. The full charge may only charge
the battery itself with a Kostal or SMA, and only with a tick of its own and after a first run with you present:
[Full charge with Kostal or SMA](#full-charge-with-kostal-or-sma-test).

**Test status:** Reading, "Observe only" and both parts of the device test have run on a real Kostal Plenticore and a
real SMA Sunny Tripower Smart Energy. On both, all four commands worked in the device test: charging, discharging,
"Block charging" and "Block discharging". "Block charging" can only be checked while the battery is charging from the
sun. "Discharging" on the SMA can be checked then too, or while the house uses less than 200 W. So far only two real
SMA inverters have been controlled by hand: on one, charging from the grid ran briefly, on the other, charging from
the grid, discharging and "Block discharging" ran for about 20 minutes. All of it worked. Everything else, including
controlling the Kostal, the full charge through a Kostal or SMA and reading a Sungrow, has only run on simulated devices.

### SMA

1. Turn on Modbus TCP at the inverter (usually needs installer access). Port usually 502, device number usually 3.
2. **Devices & services → BYD HVS/HVM Manager → Configure → Inverter** → “SMA (test)”, enter the address, save.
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
discharge power**. They write nothing as long as 2.0 [may not control](#control-kostal-or-sma-by-hand-test) the SMA.
Enter them under **Configure → Battery control** (the dialog suggests them), stage “Observe only”. Then create the
helpers on the **Control** tab of the "BYD battery" dashboard ([Create the helpers](control.md#1-create-the-helpers)).
The "Activity" page then shows what 2.0 would write, e.g. for charging from the grid “SMA: would write 41259 = 2289,
40793 = 500 W, 40795 = 500 W, …, every 60 s”. That is also how often 2.0 writes when it really controls. 2.0 never uses
the setpoint (40151/40149). The card then says "Would charge from the grid to …". Finally press **Stop now**: while only
observing, the mode does not end by itself.

#### SMA device test (stage 4, test)

Here 2.0 writes to the SMA for the first time, **only at the push of a button and only while you are there**. The test
checks whether the inverter follows the commands that "Observe only" so far just writes to the "Activity" page. Battery
control stays on "Observe only". The test has two parts with one button each. This is part 1, followed by [part
2](#sma-device-test-part-2).

On a real Sunny Tripower Smart Energy 5.0 part 1 ran to the end on 22 December 2026. The inverter followed in seven of
eight steps; "Block charging" could not be checked, because there was no sun in the evening. The battery was about 60 W
off the command: 440 W at "discharge 500 W", 560 W at "charge 500 W". The fallback came after a good 5 minutes.
"Discharging" still does not count as shown: the house was using about 2 kW, so the battery was already discharging
before, and a mere limit of 500 W would look the same.

2.0 writes the operating mode (41259) and the charge and discharge limits (40793–40801). Part 1 forces at most 500 W. 2.0
never writes the setpoint (40149/40151), the reserve or other settings. The steps of part 1, 2 minutes each:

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

The result "cannot be checked" means: without a command the battery would have done the same. "Block discharging" for
example if it was not discharging before. The result is clearest with a steady load of about 1 kW, e.g. in the evening
with a fan heater. "Grid charging" and "Discharging" only run with their tick. When discharging, whatever the house does
not need goes into the grid. For "Discharging", low consumption is better: it only counts from part 1 if the battery
charges without a command or discharges with 200 W at most, ideally during the day with sun.

Before the test:

1. Switch off everything that writes to the inverter itself: your own automations, another Modbus program and
   forecast-based charging in the Sunny Home Manager. Otherwise the two overwrite each other.
2. **Configure → SMA device test:** tick "Allow the device test" and "I am there during the test …", allow grid charging
   and discharging if you want, save. 2.0 then creates three buttons and the sensor **SMA device test**.

The test:

1. Button **Start SMA read probe**, wait for "passed".
2. Within 10 minutes, button **Start SMA device test** (admins only). It only starts with 30–80 % state of charge and if the
   inverter accepts commands from outside (31061). Otherwise a message says what is missing.
3. With the defaults the test takes at most about 22 minutes. The sensor shows the step, its attributes the log with the
   measured power, the "Activity" page every step.
4. **Abort SMA device test** stops at once. After that 2.0 writes "Automatic with open limits" at most once, then
   nothing. The same happens if the state of charge goes below 25 % or above 85 %, the inverter refuses a command,
   battery power or state of charge is missing twice in a row, the battery charges or discharges at more than twice the
   command, or HA reloads. If the open limits in the first step already do not work, 2.0 writes nothing more at all. The
   inverter should then regulate by itself again after its fallback time. What applies after that and when you can start
   again is explained under [If a device test aborts](#if-a-device-test-aborts).
5. After the test, first [save the log](#device-test-results). Then untick "Allow the device test" again and switch your own
   automations back on. If you go straight on to part 2, do that after part 2.

Please report the log (attribute `protokoll` of the sensor). 2.0 does not read a serial number.

#### SMA device test part 2

Part 2 checks whether the inverter also regulates by itself again in the middle of grid charging and discharging once 2.0
stops writing, for example because Home Assistant fails. Part 1 shows this only for "Block discharging". If you want, part 2
also charges briefly at 1500 and 3000 W. Do part 1 first, and stay there during part 2 as well.

Set this first under **Configure → SMA device test**, in addition to the two ticks from part 1:

| Field | For part 2 |
|---|---|
| **Grid charging is allowed for me** | required, otherwise part 2 does not start |
| **Grid charging at 1500 and 3000 W is allowed for me (part 2 only)** | optional, otherwise these two steps are left out |
| **Discharging at 500 W is allowed for me, also into the grid** | optional, otherwise the step "Discharging" is left out |
| **Fallback time of the inverter** | default 300 s. In two steps 2.0 waits at most this long plus 2 minutes |
| **Duration per step** | at least 60 s, otherwise part 2 does not start. Default 120 s, the times below apply to it |

The test:

1. Start in the evening without sun, at a state of charge of 30–80 %. Switch on a steady appliance of at least 1 kW, e.g. a
   fan heater, and leave it on until the end.
2. Button **Start SMA read probe**, wait for "passed". Do this right after part 1 as well: the probe only counts for 10
   minutes.
3. Button **Start SMA device test part 2** (admins only). The same conditions apply as for part 1. 2.0 first measures
   for 30 seconds. If the battery discharges with less than 800 W during that time, part 2 ends without writing
   anything. The "Activity" page gives the reason. If the battery already stood still with open limits in part 1, or ran
   at 500 W at most, part 2 does not start: it would leave the battery like that at the end.
4. After that, save and report this log too, untick "Allow the device test" and switch your own automations back on.

The steps, together at most about 27 minutes with the defaults:

| Step | 2.0 writes | Duration | shows |
|---|---|---|---|
| Grid charging 500 W | mode "charge", 500 W | 1 minute | whether the battery charges |
| Block discharging right after charging | automatic, discharge limit 0 W | 2 minutes | whether the battery then stands still |
| Grid charging 500 W, then no more writing | mode "charge", 500 W, then nothing | 1 minute, then at most 7 | whether and when charging ends by itself |
| Discharging 500 W, then no more writing | mode "discharge", 500 W, then nothing | 1 minute, then at most 7 | whether and when discharging at 500 W ends by itself |
| Grid charging 1500 W | mode "charge", 1500 W | 1½ minutes | whether the battery charges at that power |
| Grid charging 3000 W | mode "charge", 3000 W | 1½ minutes | whether the battery charges at that power |
| Automatic with open limits | automatic with open limits, once | 2 minutes | whether the inverter regulates by itself again, and whether the power jumps up briefly |

- If the inverter does not clearly regulate by itself again without any writing, 2.0 writes "Automatic with open limits" once
  after at most 7 minutes and measures for 1 more minute. If the battery kept charging until then, 1500 and 3000 W are left
  out.
- Here the log shows "cannot be checked" for "Discharging 500 W" even if everything works: the battery was already
  discharging before, and a mere limit of 500 W would look the same. What matters in this step is when the battery discharges
  freely again.
- 1500 W only runs if the battery charged at 500 W before, 3000 W only if it also charged at 1500 W.
- "Grid charging" only counts if the inverter takes at least half of that power from the grid. Otherwise it was probably the
  sun, and the log says "cannot be checked". If it does not follow 1500 W, the 500 W before also become "cannot be checked"
  afterwards.
- 2.0 writes the same registers as in part 1. It forces more than 500 W only when charging and only in the two steps with
  1500 and 3000 W. This power comes from the grid, on top of what the house uses.

**Abort SMA device test** stops part 2 at once too. After that 2.0 writes "Automatic with open limits" at most once, then
nothing. Part 2 aborts by itself for the same reasons as part 1. Only the power limit is different: here the battery must not
charge or discharge with over 500 W more than expected twice in a row. What applies after that is explained under
[If a device test aborts](#if-a-device-test-aborts).

### Kostal Plenticore

1. Turn on “Modbus / SunSpec (TCP)” in the inverter's web portal. Port 1502, device number (unit ID) usually 71.
2. **Devices & services → BYD HVS/HVM Manager → Configure → Inverter** → “Kostal Plenticore (test)”, enter the
   address, save. If the port still says 502 or the device number still says 3, 2.0 takes 1502 or 71 by itself.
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
  “Modbus”. Controlling it needs this setting, usually with installer access. `steuerung_unbekannt` = could
  not be read (older firmware; a first-generation Plenticore with UI 01.30.12092 does read it). `byte_reihenfolge` =
  the state of charge with decimals does not match the whole-number one, so the byte order is probably wrong. Meter
  and AC power then stay empty. Please report it. `soc_weicht_ab` = state of charge from Kostal and byd_hvs
  differ by more than 10 points.

#### Battery control: observe only (test)

With Kostal the [battery control](control.md) can already run along **without writing anything**. The "Activity" page
shows what 2.0 would send to the inverter.

1. For this 2.0 creates three entities that write nothing: **Kostal storage control mode**, **Kostal grid charge
   power** and **Kostal grid discharge power** (the name says "test, writes nothing").
2. **Configure → Battery control:** the three fields are already filled in. Stage **Observe only**, save. The dialog only
   accepts "Active" once 2.0 [may control](#control-kostal-or-sma-by-hand-test) the Kostal. Then the three entities write
   too. The addition to their names is gone as soon as you set the ticks there.
3. "BYD battery" dashboard → **Control** tab → create the helpers, as in
   [Create the helpers](control.md#1-create-the-helpers).
4. If you start e.g. **Charge from grid**, the "Activity" page says something like "Kostal: would write 1034 = −500 W,
   1038 = 5200 W, 1040 = 5200 W, every 15 s". 1034 is the command. 1038 and 1040 are the charge and discharge limit,
   fully open here: when controlling, 2.0 always writes them too. While observing, nothing changes on the inverter. The
   line belongs to the helper **Battery mode**, not to the device "BYD HVS/HVM Manager": look in the activity without a
   filter or at the helper. The card says "Would charge from the grid to …".
5. Finally press **Stop now**. While only observing, the mode does not end by itself.

Leave the other control functions on "Observe only". The only exception is the full charge: it may
[remind you](#other-inverters-test). If external battery control on the Kostal is not set to "Modbus", the
"Activity" page adds that the inverter would ignore the command.

#### Kostal device test (stage 4, test)

Here 2.0 writes to the Kostal for the first time, **only at the push of a button and only while you are there**. The
test checks whether the Kostal follows the commands. Battery control stays on "Observe only". The test has two parts with
one button each. This is part 1, followed by [part 2](#kostal-device-test-part-2).

What 2.0 writes: only registers 1034 (battery power setpoint, at most 500 W in part 1), 1038 and 1040 (charge and discharge
limit). Never the minimum state of charge (1042), never settings. The steps of part 1, 2 minutes each:

| Step | 2.0 writes | follows if |
|---|---|---|
| Block charging | charge limit 0 W | the battery stops charging |
| Block discharging | discharge limit 0 W | the battery stops discharging |
| Limits 500 W | both limits 500 W | the battery charges or discharges with about 500 W (475–650 W) |
| Grid charging 500 W | setpoint −500 W | the battery charges with 250–800 W |
| Discharging 500 W | setpoint +500 W | the battery discharges with 250–800 W |
| Back to automatic | nothing any more. If only blocks and limits ran before, the limits from before once | the Kostal regulates by itself again after its timeout |

If the battery does not charge at all before "Block charging", the result is "cannot be checked" (the same for
discharging). If battery power before the test was already close to 500 W (charging or discharging with 200–800 W),
"Grid charging" or "Discharging" cannot be checked: following the command would look like doing nothing. At night the
battery discharges with the house load. The result is clearest with a steady load of about 1 kW, e.g. a fan heater.
If clouds pass during the test, a step also becomes "cannot be checked": "Block charging" for example if the battery does
not charge after the release either.

Without the tick "Grid charging is allowed for me" 2.0 skips the step "Grid charging". In the evening, "Discharging" from
part 1 does not count then either: the battery already discharged with 500 W in the step before ("Limits").

Before the test:

1. On the Kostal, set battery control to **"External via protocol (Modbus TCP)"**. This usually needs the installer
   access in the web portal. The **timeout** of the external control is there too: that long after the last command, the
   Kostal regulates by itself again. It is in the battery settings right below "Battery control", named roughly
   **"Timeout of ext. battery control [s]"** (German portal: „Timeout ext. Batteriesteuerung [s]“). The field only
   appears once external control via protocol (Modbus TCP) is selected (seen on a Plenticore G1 with UI 01.30, set to
   180 s there). Do **not** use the waiting time under grid and system protection → start-up conditions: that one
   applies after a grid fault. 2.0 needs at least 30 seconds, because it writes again every 10 seconds, and at least 60
   for part 2 and for [control](#control-kostal-or-sma-by-hand-test). **Switching back to internal control:** only once
   the timeout plus one minute has passed after the end of the test (also after an abort) or of controlling. After the
   device test, the "Activity" page gives the time. Otherwise both limits (1038, 1040) may stay at 0 for external
   control, and the battery neither charges nor discharges there any more. This happened once, the cause is not certain
   yet. What helps then is explained under [Limits after the Kostal device test](#limits-after-the-kostal-device-test).
2. Nothing else may control the battery at the same time (evcc, another Modbus program, changes via the Kostal
   integration).
3. **Configure → Kostal device test:** tick "Allow the device test" and "I am there during the test …", enter the version of
   the user interface (UI, e.g. 01.30.12092) and the timeout from the web portal, save. 2.0 then creates four buttons and
   the sensor **Kostal device test**.

The test:

1. Button **Start Kostal read probe**, wait for "passed".
2. Within 10 minutes, button **Start Kostal device test** (admins only). It only starts with 30–80 % state of charge, at
   least 5 points above the minimum state of charge (1042), a confirmed byte order and battery control set to Modbus.
   The charge and discharge limits (1038, 1040) must be above 500 W: if they are lower, another program may be limiting
   them right now. If not, the button [Reset Kostal limits](#limits-after-the-kostal-device-test) helps. Otherwise a message
   says what is missing. If the minimum state of charge is above 75 %, the test
   never starts. Then lower it in the web portal for the test and set it back afterwards, preferably to well below 70 %:
   otherwise there is no room for the step "Discharging" and for part 2.
3. With the defaults the test takes about 12 minutes plus the timeout (about 15 minutes with 180 s). The sensor shows
   the step, its attributes the log with the measured power, the "Activity" page every step.
4. **Abort Kostal device test** stops writing at once. After that 2.0 writes 1034 = 0 and the limits from before exactly
   once, then nothing. The same happens if the state of charge goes below 25 % or above 85 %, the Kostal refuses a
   command, measurements are missing twice in a row, reading back the setpoint (1034) shows something else, or HA reloads.
   If 1038/1040 read back something else, the log notes it (`zurueck_abweichend`) and the test goes on. What applies after
   an abort and when you can start again is explained under [If a device test aborts](#if-a-device-test-aborts).
5. After the test, first [save the log](#device-test-results) and wait until the "Activity" page says whether the
   [limits are open again](#limits-after-the-kostal-device-test). Then untick "Allow the device test" again, which
   removes the buttons and the sensor. If you go straight on to part 2, untick it after part 2.

Please report the log (attribute `protokoll` of the sensor). 2.0 does not read a serial number here either.

#### Kostal device test part 2

Part 2 checks what happens when one command follows another: Does the old setpoint stay in effect if a discharge block comes
right after grid charging? Does the battery stand still with a setpoint of 0? When does the Kostal regulate by itself again
after that? If you want, part 2 also charges briefly at 1500 and 3000 W. Do part 1 first, and stay there during part 2 as
well.

Set this first under **Configure → Kostal device test**, in addition to the two ticks and the timeout from part 1:

| Field | For part 2 |
|---|---|
| **Version of the user interface (UI) from the web portal** | required, otherwise part 2 does not start |
| **Grid charging is allowed for me** | required, otherwise part 2 does not start |
| **Grid charging at 1500 and 3000 W is allowed for me (part 2 only)** | optional, otherwise these two steps are left out |
| **Timeout of the external control** | at least 60 s, otherwise part 2 does not start. The web portal and the dialog must have the same value |
| **Duration per step** | at least 60 s, otherwise part 2 does not start. Default 120 s, the times below apply to it |

The test:

1. Start in the evening without sun, at a state of charge of 30–80 % and at least 10 points above the minimum state of charge
   (1042). After the read probe, the dialog shows how many percent that is for you. Switch on a steady appliance of at least
   1 kW, e.g. a fan heater, and leave it on until the end. If the minimum state of charge is 70 % or higher, there is no room
   for this: lower it in the web portal for the test and set it back afterwards.
2. Button **Start Kostal read probe**, wait for "passed". Do this right after part 1 as well: the probe only counts for 10
   minutes.
3. Button **Start Kostal device test part 2** (admins only). Otherwise the same conditions apply as for part 1. 2.0
   first measures for 30 seconds. If the battery discharges with less than 800 W during that time, part 2 ends without
   writing anything. The "Activity" page gives the reason.
4. After that, save and report this log too, wait until the "Activity" page says whether the
   [limits are open again](#limits-after-the-kostal-device-test), then untick "Allow the device test".

The steps, together at most about 40 minutes with the defaults and a timeout of 180 s, including the wait at the end:

| Step | 2.0 writes | Duration | shows |
|---|---|---|---|
| Grid charging 500 W | setpoint −500 W | 2 minutes | whether the battery charges |
| Block discharging right after charging | discharge limit 0 W, no setpoint any more | timeout + 1 minute | whether the old setpoint stays in effect |
| Hold with a setpoint of 0 W | setpoint 0 W | 2 minutes | whether the battery stands still |
| Let go after holding | nothing | at most timeout + 1 minute, sometimes up to 2 minutes longer | when the Kostal regulates by itself again |
| Discharge limit 500 W after holding | discharge limit 500 W | 2 minutes | whether the limit works or the old setpoint comes back |
| Grid charging 1500 W | setpoint −1500 W | 2 minutes | whether the battery charges at that power |
| Grid charging 3000 W | setpoint −3000 W | 2 minutes | whether the battery charges at that power |
| Discharging 500 W | setpoint +500 W | 2 minutes | whether the battery discharges at about 500 W |
| Handing back after discharging | nothing | at most timeout + 1 minute, sometimes up to 2 minutes longer | when the Kostal regulates by itself again |
| Block discharging | discharge limit 0 W | 2 minutes | whether the block works |
| Open the limits again | the limits from before, once | at most timeout + 1 minute | whether the battery then discharges again (cross-check for the block) |

- Some steps build on an earlier one. If that one did not work, 2.0 writes nothing there, and the log says "skipped" or
  "cannot be checked".
- 1500 W only runs if the battery charged at 500 W before, 3000 W only if it also charged at 1500 W. The Kostal's maximum
  charging power (1038) must be high enough. Both are also left out if the battery stood still the whole time after letting
  go: if the connection broke then, it might keep charging without end.
- "Discharging 500 W" only shows "follows" in the log at 450–550 W. A little off, it may also have been the consumption
  in the house, and the log says "cannot be checked".
- 2.0 writes the same registers as in part 1. It asks for more than 500 W only when charging and only in the two steps with
  1500 and 3000 W. This power comes from the grid, on top of what the house uses.
- **Waiting a little longer:** if the last command is no longer in effect after letting go or after handing back, but
  the battery does not regulate by itself again yet, 2.0 waits up to 2 minutes longer there.
- If the Kostal does not clearly regulate by itself again after "Discharging 500 W", 2.0 writes 1034 = 0 and the limits from
  before once at the end.
- **Waiting at the end:** if 2.0 had to do that, or if an old setpoint came back in the last two steps, 2.0 writes
  nothing more, waits for the timeout plus 1 minute and checks whether the battery regulates by itself again. Only then
  is the test finished. If it does not, the "Activity" page says what to do: switch on at least 1 kW of consumption. If
  the battery still does not discharge, reset battery control on the inverter by hand.

**Abort Kostal device test** stops writing at once in part 2 too. After that 2.0 writes 1034 = 0 and the limits from before
at most once, then nothing. Part 2 aborts by itself for the same reasons as part 1. There are three more:

- The state of charge is less than 5 points above the minimum state of charge.
- The battery charges or discharges with over 500 W more than expected twice in a row.
- The setpoint (1034) shows a value that is not from 2.0 twice in a row. Then another program controls the battery too, e.g.
  evcc: switch it off for the test.

#### Limits after the Kostal device test

The Kostal has two limits: 1038 for charging and 1040 for discharging. If they are at 0 with "External via protocol (Modbus
TCP)", the battery neither charges nor discharges there. With internal control everything looks normal meanwhile. So after every
test that wrote something, also after an abort, 2.0 takes care of it:

1. **Time on the "Activity" page:** it says "Do not switch the Kostal back to internal control before …". That is the
   timeout plus 1 minute. If the sentence is missing, that time has already passed.
2. **Checking:** after that, 2.0 reads both limits once and puts the result on the "Activity" page and into the
   sensor (attribute `grenzen`). If the Kostal does not answer, it tries up to three times. It writes nothing while doing so.

| The "Activity" page says | What to do |
|---|---|
| "both are open again" | nothing. You may switch the Kostal back to internal control |
| "That is too low" | leave the Kostal on external control and press the button **Reset Kostal limits** |
| "Limits not checked" | the reason is given, usually the Kostal is already on internal control. If the battery later does not charge or discharge with external control, press the button |

**Button "Reset Kostal limits"** (admins only, only with the tick "Allow the device test"): it writes 1034 = 0 exactly once and
sets both limits to the values they had before the last test. The battery then stands still until the timeout ends. After that 2.0
checks again. So far the button has been pressed once on a real Kostal (Plenticore plus, G1), and it worked.

The button writes nothing and gives the reason if

- a test is running, 2.0 is controlling the Kostal or the last command is still in effect,
- the Kostal does not answer or is not set to "External via protocol (Modbus TCP)",
- both limits are already open,
- 2.0 does not know the earlier values because no test has finished here yet.

If Home Assistant restarts during the waiting time, the check does not take place. You can still press the button. If it does not
help, switch the Kostal to internal control and please report it.

### If a device test aborts

This applies to SMA and Kostal and to both parts.

- **Aborting works at once**, even while 2.0 is still reading right after you press start. Then the test does not start
  at all.
- **If resetting got through**, the "Activity" page says what 2.0 wrote last. On a Kostal, a setpoint of 0 then applies:
  the battery may stand still until the timeout ends. After that the Kostal should regulate by itself again. If it does
  not, reset battery control on the inverter by hand. The "Activity" page says so unless it has been measured that your
  Kostal regulates by itself even at a setpoint of 0. With an SMA, one of the hints from the table appears here too if
  the battery already stayed with the last command after "Back to automatic" in part 1.
- **If it did not get through**, the last command may still be in effect on the inverter, for example because the
  connection was gone. With an SMA, 2.0 deliberately writes nothing more if the open limits act as a lock. The
  "Activity" page then says at the end of the line what to do:

| The "Activity" page says | What to do |
|---|---|
| "falls back on its own …, this has been measured" | just wait |
| "should fall back on its own …, but this has not been measured" | after the time given, check whether the battery regulates by itself again. If not, reset it on the inverter by hand |
| "does not fall back on its own" | reset it on the inverter by hand right away: battery control on a Kostal, the operating mode of the battery on an SMA |

The word "measured" only appears there if the device test has shown it: with a Kostal for charging and discharging
together, because both use the same register. With an SMA it counts separately for charging, for discharging and for the
blocks and limits.

It also says "does not fall back on its own" there if the battery stayed with the command after the last write for longer
than the device test has ever measured and longer than the time in the dialog. With a Kostal this also applies if resetting
got through.

- **If a test ends without aborting** but the battery still runs as in the last step, the "Activity" page gives the same
  hint. With a Kostal it also says so if the end could not show whether it regulates by itself again.

**Starting again:** as long as an old command could still be in effect, a new test would only measure that. So 2.0 only
accepts the start after a waiting time. If you press the button earlier, the message gives the time.

- **How long:** with a Kostal the timeout from the dialog, with an SMA the fallback time, plus 1 minute each. If the device
  test has measured a longer time on your device, that one counts.
- **Kostal:** after every abort in which the test had already written something. Even if resetting got through, because the
  battery may stand still for that long. You can start at once if it has been measured that your Kostal regulates by itself
  even at a setpoint of 0.
- **SMA:** if resetting did not get through, or if the battery already stayed with the last command after "Back to automatic"
  in part 1. After an abort in the first step also if it has never been measured that the battery charges or discharges
  freely with "automatic, open".
- **Both:** also if the battery still ran as in the last step when the test ended.
- **No waiting** if the inverter refused every value. Then none of them applies.
- **If it does not fall back on its own**, waiting alone does not help: reset it by hand first. You can then start from the
  time in the message.
- **Home Assistant restarted in the middle of a device test?** Then 2.0 knows nothing about the old command any more. Wait
  at least five minutes yourself before you start again. If the time from the dialog plus 1 minute is longer, wait that
  long.

### Device test results

This applies to SMA and Kostal and to both parts.

- **What stays:** 2.0 remembers which commands your inverter follows, when it regulates by itself again afterwards and what
  happened when one command followed another. This survives a restart. After an abort, whatever was measured until then stays
  as well. It is in the attribute `ergebnisse` of the sensor and in the diagnostics.
- **On its own it unlocks nothing:** 2.0 may only control once you
  [allow it with the ticks](#control-kostal-or-sma-by-hand-test).
- **Stricter than the log:** "follows" is only saved if sun or consumption cannot explain the result just as well. If the
  battery already ran like that before the command, for example, or only changed long after it, it does not count. So the log
  of part 1 may say "follows" while `ergebnisse` says "cannot be checked". `grund` gives the reason there.
- **Reason `anderer_befehl`** (another command): if part 1 shows "does not follow" for one command, no "follows" for "Grid
  charging" and "Discharging" counts from the same run. Maybe consumption or the sun just happened to be at 500 W. Then do
  part 2, it measures more precisely. Only "Discharging" with an SMA is never shown by part 2: repeat part 1 for it in steady
  sun. If grid charging is the only command the SMA does not follow, first untick "Grid charging is allowed for me".
- **Use 120 s per step:** at 30 s, "Limits 500 W", "Grid charging 500 W" and "Discharging 500 W" from part 1 always stay
  "cannot be checked" in `ergebnisse`. Only "Grid charging" with an SMA works even then. Below 60 s, "does not follow" does
  not count for these three steps and for the two blocks.
- **Testing again:** a new result replaces the old one, with three exceptions:
  - The results "cannot be checked" and "skipped" never delete an earlier "follows" or "does not follow".
  - A "follows" or "falls back" from part 1 does not delete "does not follow" or "does not fall back" from part 2, because
    part 2 measures more precisely. Repeat part 2 for that. It stays that way even if part 1 has measured the same in
    between. Only for "Discharging" with an SMA does a new "follows" from part 1 count anyway: part 2 can never confirm
    it there.
  - A measured fallback time stays if a later run only sees that the inverter falls back, but not when.
- **When it expires:** not with time. If the model, firmware, address, port or device number has changed, 2.0 deletes the
  results at the next passed read probe. With a Kostal, the same goes for the UI version in the dialog. The test is then
  needed again. If 2.0 may control, it notices
  [new firmware by itself](#control-kostal-or-sma-by-hand-test). If you delete the integration, the results are gone too.
- **Not saved:** if the model, the firmware or, with a Kostal, the UI version is missing, the "Activity" page says
  "Result not saved" and what is missing.
- **The log does not stay:** it is gone as soon as you start a new test, 2.0 reloads or you untick "Allow the device
  test". Copy the attribute `protokoll` first, or download the diagnostics (**Devices & services → BYD HVS/HVM Manager →
  ⋮ → Download diagnostics**). The "Activity" page still shows what happened.

### Control Kostal or SMA (by hand, test)

Once the device test has shown that your inverter follows, 2.0 may control it **at your command**: charge from the grid,
discharge to the grid, block discharging, block charging. Without the ticks below nothing changes.

**So far this has almost only been tried with simulated devices.** It worked on two real SMA inverters: on one,
charging from the grid ran briefly, on the other, charging from the grid, discharging and "Block discharging" ran for
about 20 minutes. On a real Kostal nothing has run yet. Be there yourself the first time.

**Please get in touch in the Photovoltaikforum (in German) or on GitHub** before you set the first two ticks.

**What you need:**

- **The right inverter:** a first-generation Kostal Plenticore plus (G1) or an SMA Sunny Tripower Smart Energy (STP5.0
  to STP10.0-3SE-40).
- **Part 1 and part 2 of the device test** have shown on exactly this device that it follows and regulates by itself
  again afterwards (SMA: [part 1](#sma-device-test-stage-4-test), [part 2](#sma-device-test-part-2); Kostal:
  [part 1](#kostal-device-test-stage-4-test), [part 2](#kostal-device-test-part-2)). With an SMA this may take 7 minutes
  at most. 2.0 checks this for every command separately.
- **Kostal:** battery control is set to "External via protocol (Modbus TCP)". The "Kostal device test" dialog holds the
  UI version and the same timeout as the web portal, 60 to 900 seconds. Both stay saved, even if you untick "Allow the
  device test" again.
- **Nothing else controls the battery:** evcc, your own automations, other Modbus programs and forecast-based charging
  in the Sunny Home Manager are off.

**Switch it on:**

1. **Configure → "Control Kostal (new – only after the device test)"**, with an SMA "Control SMA …". At the top it says
   what 2.0 would be allowed to do and at what power, and under "Still missing" what is missing.
2. Set the ticks **"2.0 may control this battery"** and **"Nothing else controls the battery"**. With a Kostal there is
   a third one: **"Grid charging and discharging to the grid are allowed for me"**. Without it only the two blocks work.
   Save.
3. 2.0 reloads and runs a read probe. After that the sensor **Kostal control** or **SMA control** says "Ready". If it
   says "Off", the attribute "Missing for control" tells you why. If the read probe does not pass, 2.0 repeats it by itself
   every few minutes.

**What works:**

| Command | at most | ends with a Kostal | ends with an SMA |
|---|---|---|---|
| Charge from grid | as much as the device test has shown: 500, 1500 or 3000 W | from 95 % state of charge | from 90 % state of charge |
| Discharge to grid | 500 W, for the house first | 5 points above the minimum state of charge (only starts from 10 points) | below 20 % (only starts from 25 %) |
| Block discharging | – | – | – |
| Block charging | – | less than 5 points above the minimum state of charge | below 10 % |

Above 95 or 90 % only the [full charge](#full-charge-with-kostal-or-sma-test) charges, and only if you allow it.

No command runs for more than 12 hours. 1500 and 3000 W only work if you included them in part 2. If "Block charging" or,
with an SMA, "Discharge to grid" is missing, repeat part 1 while the battery is charging from the sun: it can be checked
then. If the last device test has shown that the inverter does not fall back on its own after a command, 2.0 does not accept
that command. With a Kostal this then applies to all commands, including the two blocks.

**On the "Control" tab**, with a target and a maximum duration:

1. "BYD battery" dashboard → **Control** tab → create the helpers, as in
   [Create the helpers](control.md#1-create-the-helpers).
2. **Configure → Battery control:** stage **Active**. This only works once 2.0 may control the inverter, and only if all
   three fields show the entities of 2.0. The old battery control automation from 1.x must be off.
3. Set **Power**, **Target SOC** and **Max. duration**, then **Charge from grid** → **Start** or **Discharge**. "Stop
   now" cancels. If the power is higher than allowed, 2.0 lowers it to what is allowed, e.g. from 2000 to 1500 W.
4. If you change the stage from "Active" to something else, charging or discharging started from the tab ends shortly
   afterwards. The same happens if you switch the old automation back on.

When charging, set the target below 95 % (Kostal) or 90 % (SMA). When discharging, it must be above the limit in the
table. Otherwise the command ends at the limit and 2.0 locks itself (see below).

**Directly on the device** "BYD HVS/HVM Manager". The two blocks only exist here:

- Choose the command in the selection **Kostal storage control mode** or **SMA storage control mode**. "Automatic" ends
  it.
- For charging and discharging, set the power **within 1 minute** after that: **grid charge power** or **grid discharge
  power**, at least 100 W. Whatever was set before does not count.
- There is no target here. The command runs until you end it, at most up to the limits in the table or for 12 hours.
- Set battery control to "Observe only" for this. On "Active" it ends such charging or discharging after about 5 minutes
  at most, because the battery mode is "Automatic". It leaves the blocks alone.
- If you change the battery mode on the tab from something else to "Automatic" yourself, every command ends, even one chosen
  directly on the device and even on "Observe only". If it is already on "Automatic", tapping it again changes nothing: then
  choose "Automatic" in **Kostal storage control mode** or **SMA storage control mode**.
- A block right after charging, discharging or a restart may have to wait; the sensor then says "Waiting": with a Kostal
  up to the timeout plus 1 minute, with an SMA about 1 minute.

**When a command ends:** at the target, after the maximum duration on the tab, with "Automatic" or because battery
control is no longer on "Active", there is nothing to do. If it ends for any other reason, 2.0 locks itself and sends a
message to wherever battery control sends its own. The sensor says "Locked", and its attribute "Reason" explains why:

| Lock | when | what to do |
|---|---|---|
| Until "Automatic" is selected | a limit from the table above, 12 hours are over, no power was set, no connection for more than 15 minutes, the inverter no longer accepts commands, Home Assistant stood still for a while, or 2.0 may no longer control it (e.g. after a firmware update) | Fix the cause. Then set battery mode and storage control mode to "Automatic". If both are already there, the lock releases by itself after a few minutes. |
| Until an administrator re-enables it | the inverter refuses the command, the Kostal holds something other than what was written, the battery does not follow or runs at much more power, someone pressed "Stop Kostal control now" or "Stop SMA control now", or an error occurred in 2.0 | Often another program is controlling too: switch it off. Then press **Re-enable Kostal control** or **Re-enable SMA control** (admins only). A restart does not release this lock. |

- **Stop at once:** button **Stop Kostal control now** or **Stop SMA control now**. Anyone may press it. After that an
  administrator has to re-enable the control. "Reset everything" (admins only) ends the command
  too, but also switches the other functions off.
- **The button does not always write:** it always ends a command that 2.0 has given. If 2.0 knows of none, e.g. after a
  restart, the button writes nothing if device test results needed for it are missing or speak against it, or if no
  command is available after the device test. It then only locks, and the message says why and what you can do. If only
  the read probe is still missing after the restart, the button waits for it.
- **Kostal:** after charging or discharging, the battery may stand still until the timeout is over. Do not switch it
  back to "Internal" before that. After the button "Stop … now" the "Activity" page gives the time. 2.0 then checks by
  itself whether the limits are open again, and writes to the "Activity" page if they are not.
- **If 2.0 does not accept a start from the tab**, it reports "command not accepted" and the reason. The battery mode
  goes back to "Automatic".
- **Message "2.0 no longer controls the Kostal"** (or SMA): it comes once if 2.0 may no longer control while nothing is
  running and battery control is on "Active". The reason is included.
- **Button "Start Kostal read probe" or "Start SMA read probe":** it does not work while a command or a device test is
  running. Wait until that ends.

**New firmware:** 2.0 checks model and firmware before every new command and after the connection was lost. If something has
changed, it ends the running command and runs a new read probe by itself. The old device test results no longer count then:
do both parts again. With a Kostal, also enter the new UI version in the "Kostal device test" dialog after an update, because
2.0 cannot read that one.

**Restart and no connection:**

- **Restart or reload:** 2.0 ends the command at the inverter first. If it came from the tab, it starts again after a
  few minutes, as long as the battery mode is still set to charge or discharge. Commands chosen directly on the device
  do not start again.
- **Home Assistant crashes or loses power:** 2.0 can no longer end anything. The inverter should then regulate by itself
  again, as measured in the device test: the Kostal after its timeout, the SMA after 7 minutes at most. Once Home
  Assistant runs again, the same applies as after a restart.
- **Home Assistant stands still for a while** without restarting, e.g. because the virtual machine was paused: as soon as it
  continues, 2.0 ends the command and locks itself until "Automatic" is selected.
- **No connection to the inverter:** the sensor says "Fault" and 2.0 keeps trying. Here too the inverter should regulate
  by itself after that time. If the connection is back within 15 minutes, the command carries on. Otherwise it ends with
  a lock, and nothing starts by itself.
- **Backup power:** what happens during a power cut in the house while 2.0 is controlling has not been checked.

**Switch it off completely:** remove the ticks in the dialog "Control Kostal" or "Control SMA" and save. 2.0 ends
whatever is running and reloads. The sensor and the two buttons disappear, and the control entities write nothing again.
The device test results stay. Whenever you set or remove the first two ticks, battery control goes back from "Active" to
"Observe only".

**Another device test?** It does not start while 2.0 is controlling or a function is set to "Active". Set it to "Observe
only" first. Only a full charge that [reminds you](#other-inverters-test) and may not charge by itself may stay active.

**What does not work yet:** charge & hold, the schedule, grid charging by price, gentle grid charging, the brakes and the other
automatic functions write nothing to Kostal and SMA. Leave them on "Observe only" there. The only exception is the
[full charge](#full-charge-with-kostal-or-sma-test). "PV charge limit", "Discharge limit" and "Charge and discharge limit" are
in the selection but get refused.

### Full charge with Kostal or SMA (test)

By hand, charging from the grid ends at 95 % (Kostal) or 90 % (SMA). But every few weeks the battery should get completely full
so that the BMS can keep its state of charge accurate ([Full charge](control.md#full-charge)). 2.0 may do this only with a tick
of its own, by itself only at night, and only after you have been present once.

**This has not been tried on any real inverter yet,** only on simulated devices.

**Requirements:**

- **Charge from grid** already works for you [by hand](#control-kostal-or-sma-by-hand-test). Try that first.
- Under **Configure**, "Battery control" and "Full charge" are set to **Active**. Old automations for them are off.
- The highest cell voltage arrives at least every 2 minutes. You set in byd_hvs how often it polls the battery.
- **If an automation of your own limits charging,** for example from 90 %, it has to rest during this: give it the condition
  that the helper **Battery full charge active** is off. Otherwise the full charge stops early.

**Switch it on:**

1. **Configure → "Control Kostal …"** or **"Control SMA …"**: set the last tick **"2.0 may charge the battery fully by
   itself"**. It only works together with all the others. If full charge is set to "Active" in the card, 2.0 puts it back to
   "Remind".
2. On the device "BYD HVS/HVM Manager" press the button **Start full charge now (stay with it)** (admins only). This also works
   during the day, and only below 95 % (Kostal) or 90 % (SMA). Charging takes a few hours, depending on the state of charge.
   Stay with it until the battery is full. "Stop now" in the card stops it at once.
3. At the end the message says "The first run is saved". If it ended before that, the message gives the reason, and you start
   it again.
4. Set the check time to between 10 pm and 4 am and choose **Active** for full charge in the card. From now on 2.0 charges by
   itself when it is due.

If any of this is missing, 2.0 does not charge. You then only get the reminder at the check time, and it gives the reason.

**How it runs:**

- **Power:** at most what the device test has shown. The cell protection is the same as for the
  [full charge with a Fronius](control.md#full-charge).
- **Only at night:** by itself it only starts if there is enough time until sunrise, and it stops when the sun rises. In summer
  the sun usually fills the battery. This does not apply to the button, because you are present then.
- **The battery takes in nothing more:** sometimes the BMS stays at 98 or 99 %. If the battery takes in nothing for 10 minutes
  from 97 %, 2.0 stops and reports "Ended without reaching 100 %". This counts as the first run but not as "last full": the
  next attempt comes after 3 days.
- **Cell values are missing,** or someone changes the target, the mode or the intervention during the charge: then 95 or 90 %
  apply again. If the battery is already above that, charging stops, and 2.0 locks itself until "Automatic" is chosen.
- **Restart of Home Assistant:** the full charge does not continue afterwards. The next attempt comes after 3 days.
- **BMS log:** if it is due on schedule while 2.0 charges like this, it is only read afterwards. Do not read it by hand during
  this time either, because no cell values arrive for a few minutes then.
- **New firmware or another device:** then the first run is missing again, too.

**Switch it off again:** remove the tick. If a full charge is running, it ends. After that 2.0 only reminds you.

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
   In the last window **do not choose an area** and leave the device name as it is. Otherwise Home Assistant gives the
   sensors new names ([what then?](#home-assistant-has-renamed-the-sensors)). Choose the area afterwards on the device
   page.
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

### Home Assistant has renamed the sensors

This happens if you choose an area in the last window while adding the integration. Or if you change the device name, even
later on the device page. (You may choose an area there; the names stay.) `sensor.byd_hvs_hvm_logger_…` then becomes
`sensor.living_room_byd_hvs_hvm_manager_…`. History and statistics stay, and the cards still find the sensors. Your own
automations, templates and dashboards with the old names no longer do. The same goes for the 1.x automations that have
them as a default: discharge brake, balancing hold, weekly report and early warning. The settings of 2.0 itself follow new
names of its sensors on their own.

2.0 remembers the names at the move. If at least three sensors have a different name, a notice appears under **Settings →
Repairs**. There you choose **Bring back the old names** or **Keep the new names**. If something else has one of the old
names by now, the result lists it. If you moved with 2.0.0b21 or older, 2.0 does not know the old names. Then rename the
sensors back yourself (open the sensor → cogwheel → entity ID).

### Switch functions over

One function at a time, preferably battery control first:

1. Choose the stage **Observe only** in the menu. For a few days compare on the "Activity" page what 2.0 would have done
   with what the old automation did. Lines from 2.0 end with "(observed only)" or "(2.0 is observing)" unless they
   already say so. Small differences are normal: a line from 2.0 can also appear one minute before the line of the old
   automation. The dialogs **Charge & hold** and **Brakes** contain several functions, each with its own stage: set the
   charge block, the discharge brake and the charge limit as well. Functions set to "Active" in the card then say in
   grey "Old automation in control, 2.0 observes" when you open them. That is how it should be. Battery control and
   charge & hold do not have this note.
2. Switch the old automation off (**Settings → Automations & scenes**). Do not delete it yet. Only do this while the
   battery mode is "Automatic" and nothing is charging, holding or braking. Otherwise nobody ends it. For charging from
   the grid the card then shows a warning, and **Reset** ends it. With several inverters with a battery, the storage
   control mode must be entered in the dialog "Battery control" for this ([Control](control.md)).
   For **"Cap peaks without web access"** first set the stage of "Peak loads" in the card to **Off** and **wait four
   minutes**. Otherwise the inverter can stay on "block discharging".
3. Stage **Active**.

**Once before the first "Active":** Save the battery control, then open the **Notifications** menu and save that as well. In
1.x every automation has its own target, and 2.0 suggests it there. Without saving, all of them report to wherever the
battery control reports, for example to your phone instead of only in Home Assistant.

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
on a slow network the old one sometimes runs instead of the new one, mostly the first time you open the page after an update.
The "Package" window then shows a grey hint with the way to remove it; older cards report every card in orange as "loaded more
than once" instead.

- In the Marketplace open the card package → **Uninstall**. The Marketplace removes the resource itself.
- If you added the cards by hand (e.g. `/local/…`): under **Settings → Dashboards → ⋮ → Resources** delete the line with
  `ha-byd-hvs-hvm-logger.js`. If you added the cards one by one, the "Package" window names the files at the top in a grey
  hint; delete their lines there, for example `akku-zellen-card.js`. Until then this is harmless: only one of the two cards
  ever runs. If a line is orange and says "loaded more than once", the older card is running or the card is listed more than
  twice: then you should clean up. If you go back to 1.x, you need the lines again.
- Then fully reload the page (see above).

If a browser has loaded the package, the list names it with version and time (kept until the next Home Assistant
restart). If nothing is listed, it is not certain that none is loaded: it is only detected from 1.x v1.49.0 on.

### Back to 1.x

**One function:** switch the old automation on again first. 2.0 then steps back by itself, even in the middle of charging or
throttling, and the old automation finishes the job. After that, set the stage to "Off" or "Observe only". Only the warnings do
not step back by themselves: until you change their stage, every message arrives twice.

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

## Languages

2.0 speaks German, English, Italian, French, Spanish, Portuguese, Czech, Polish, Slovenian, Croatian, Slovak and Dutch.
It uses the language of Home Assistant, and English for any other.

- **Translated by machine:** everything except German and English. No native speaker has checked it. If something sounds
  wrong, [report it](#get-help).
- **After changing the language,** restart Home Assistant. Messages and the names of the entities use the language of
  the system, cards and dialogs the one in your user profile.
- **Only in German and English:** the guides. The lines of the automatic functions on the "Activity" page and the log of
  the device test also come in English in the other ten languages.
- **Entity IDs:** new entities get German IDs on a German system and English ones on any other. Existing entities keep
  theirs. The same everywhere: the IDs of the four key figures of the cells (e.g. `sensor.akku_zellen_spreizung`) and,
  with Kostal and SMA, those of the storage control mode, grid charge power and grid discharge power.
- **Helpers** get their name in the language of the card when they are created. Existing ones keep theirs. Their IDs are
  the same everywhere, e.g. `input_select.akku_modus`.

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
| ✗ byd_hvs delivers values | Is the battery reachable in the network? Close Be Connect and loggers on the PC. After a restart wait a few minutes. The battery answers in the network, but the log keeps showing "Timeout polling BYD HVS" (during setup "Timeout connecting to the BYD battery")? Restart the battery as described in its manual. In one reported case only that helped. While it is off there is no backup power. |
| ✗ Module sensors | byd_hvs → **Configure** → switch on **Aggregate cell data per module**. |
| ✗ Balancing sensor | byd_hvs → **Entities** → "Tower 1 Balancing Status" → ⚙ → **Enabled**, one per tower. Not in the list: untick "Enabled" in the filter under **Status**. |
| ✗ Recorder | The recorder is switched off in `configuration.yaml`, or it does not start: Settings → System → Logs. |
| – | Cannot be checked yet. It clears up once the line above is right. |

### Cards and data

| Problem | Solution |
|---|---|
| "Custom element doesn't exist" | Reload the page (Ctrl+F5), in the app reset the frontend cache. Still there? Is BYD HVS/HVM Manager running under Devices & services? |
| The card says "No cell data" | The card gives the reason. Usually "Aggregate cell data per module" is off in byd_hvs. |
| Tiles at the top stay empty, the cells are there | The card tells admins which sensor is missing. If it is disabled, enable it in byd_hvs under Entities. If it has a different name, enter it in the card: `entities: { soc: sensor.… }`. |
| "Balancing unknown" | Enable the balancing sensor, see above. |
| Values arrive rarely | Set **⏱ Polling** at the bottom of the card to 30 s. |
| byd_hvs is "unavailable" at times | Close Be Connect or a logger on the PC. |
| Repairs: "Battery not reachable" | No value has arrived for 30 minutes. Check the network cable, power and address of the battery, and close Be Connect. If that does not help, restart the battery as described in its manual (while it is off there is no backup power). 2.0 only notices the outage with byd_hvs 0.9.0 or later. |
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
| "No battery in the energy settings" | Settings → Dashboards, "Energy" row → ⋮ → Edit, section "Home battery storage": one counter each for charging and discharging. |
| "No electricity prices" | In the same dialog enter the prices for import and export at the grid. |
| The energy dashboard shows costs 100 times higher than the cards | The sensor for the import price is in ct/kWh, Home Assistant reads that as €/kWh. Use a sensor in €/kWh. After the change the days before stay too high, in the cards as well. |
| Timeline: "No forecast: the battery discharges, but …" | Values are missing for the home battery storage. Do not swap the counters and do not use the same one twice. After new counters it takes a good week. |

Questions about the control part: [If the control does not do what it
should](control.md#if-the-control-does-not-do-what-it-should).

### Get help

- **"Package" button** in the battery card → **Copy for troubleshooting**. The text contains no serial number, addresses
  or names.
- **Diagnostics:** Devices & services → BYD HVS/HVM Manager → ⋮ → **Download diagnostics**. The battery address and
  the recipient of the messages are redacted in it, serial numbers and most long identifiers of other devices are replaced.
  Your own folders and the name of a database server are left out.
  Short identifiers and those with few digits may remain in entity IDs: have a quick look at the file before you post it in a
  forum.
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
- a few small files `byd_hvs_manager…` in `/config/.storage/`. They do no harm. If you set the integration
  up again, it carries on from there.
- the long-term statistics. **Developer tools → Statistics** offers to delete them once the sensors are gone.
- byd_hvs and fronius_modbus. They are integrations of their own.
