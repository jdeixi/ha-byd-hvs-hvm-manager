# Fronius Battery Manager – Guide

> **In development.** There are only pre-releases (2.0.0bN). None of them has run on a real system yet.
> If you use 1.x, stay on 1.x until 2.0.0.

Deutsch: [anleitung.md](anleitung.md)

**Contents**
1. [What 2.0 is](#1-what-20-is)
2. [Requirements](#2-requirements)
3. [Install](#3-install)
4. [Move from 1.x](#4-move-from-1x)
5. [Switch functions on](#5-switch-functions-on)
6. [Clean up](#6-clean-up)
7. [Back to 1.x](#7-back-to-1x)
8. [After every update](#8-after-every-update)
9. [Troubleshooting](#9-troubleshooting)
10. [Remove everything](#10-remove-everything)

## 1. What 2.0 is

One integration instead of many parts. It replaces the 1.x companion integration, the card package and the blueprints:

- **Battery data:** polling of byd_hvs, BMS log, daily archive, daily logs, key figures.
- **Cards:** come with the integration. You do not add a resource.
- **Warnings:** cell and early warning without a blueprint.
- **Control:** all functions of the 1.x control blueprints, in Python. Writing goes through fronius_modbus.

Every function has a **level**:
- **Off:** does nothing.
- **Observe only:** writes nothing and sends nothing. The logbook shows what 2.0 would have done.
- **Active:** switches the inverter.

**During the transition** the control still works on the 1.x helpers (battery mode, target state of charge,
switches …). The battery control card reads them too. So for now 2.0 needs the 1.x helper package.

## 2. Requirements

- Home Assistant 2024.11 or newer: HA OS, Container or Core ([what differs with Container and Core](#ha-container-or-core)).
- The **byd_hvs** integration, with the module sensors ("Aggregate modules") and the balancing sensor.
- For the control: the **fronius_modbus** integration and the 1.x helper package.
- For the daily archive: the HA recorder (SQLite, MariaDB or PostgreSQL). It is normally running already.

During setup the dialog checks this and shows ✓ (found), ✗ (missing) or – (cannot be checked yet). You can set it up
with ✗ as well. The integration then reminds you under **Settings → Repairs**.

## 3. Install

The repository is not public yet. Once it is:

1. **Marketplace** → ⋮ → **Custom repositories** → address of this repository, type **Integration**.
2. Download "Fronius Battery Manager".
3. Restart Home Assistant.

Without the Marketplace: copy the folder `custom_components/fronius_battery_manager` to `/config/custom_components/` and
restart.

**Do you have 1.x?** Then continue with [Move from 1.x](#4-move-from-1x). Otherwise:

4. **Settings → Devices & services → Add integration** → "Fronius Battery Manager".
5. Enter the polling interval, the BMS log interval and, if you like, the battery address → **Submit**.

### HA Container or Core

2.0 also runs with Home Assistant **Container** (Docker) and **Core**. Only this differs:

- **Copying without the Marketplace:** with Container, `/config` is the folder on the host that `docker-compose.yml`
  mounts under `volumes` (e.g. `./config:/config`); with Core it is the Home Assistant configuration folder. Copy into
  `custom_components/` there, e.g. with a file manager or `scp`.
- **Daily logs on a NAS:** without add-ons there is no **Network storage** menu. Mount the share on the host and pass
  it to the container as a volume (e.g. `/mnt/nas/akkulogs:/media/akkulogs`). Under **General → Daily logs – folder**
  enter a subfolder as the container sees it (e.g. `/media/akkulogs/byd`). 2.0 does not create this folder itself, so
  a share that is not connected gets noticed. With Core: a folder on the machine that Home Assistant may write to.
- **Network:** 2.0 reads the BMS log directly from the battery. The container must reach the battery on the network,
  just like byd_hvs. With `network_mode: host`, as in the Home Assistant installation guide, that works.
- **Everything else** (move, functions, cards, warnings) works as with HA OS.

## 4. Move from 1.x

The move takes over settings, state and entities of the 1.x companion integration. The entities keep their IDs.
History, statistics, dashboards and your automations keep working.

1. Switch off the automation **"Akku – BMS-Log lesen"** if you have it (1.x package part bmslog). Otherwise two places
   read the BMS log.
2. **Settings → Devices & services → BYD HVS/HVM Logger** → ⋮ → **Disable**. Do not delete it: 2.0 can only take over
   from a disabled 1.x.
3. **Add integration** → "Fronius Battery Manager". **"Take over from 1.x"** appears. Leave the box ticked →
   **Submit**.
4. Reload the page in the browser. The cards now come from the integration. The 1.x card package may stay for now:
   the version from 2.0 is the one that loads. When it can go: see [Clean up](#6-clean-up).

Afterwards:
- The warnings take over thresholds, target and link from your blueprint automations "Cell warning"/"Early warning" if
  there is exactly one of each. Their level stays **"Observe (send nothing)"**.
- All control functions are set to **"Off"**. Their dialogs offer the values of your old automations as defaults.
- The daily archive and the BMS log files stay where they are.
- Do not switch 1.x on again. If you do, 2.0 stops, so that the battery is never polled twice.

## 5. Switch functions on

**Settings → Devices & services → Fronius Battery Manager → Configure.** The menu has one entry per function. For
each function:

1. Level **"Observe only"**. For a few days, compare in the logbook what 2.0 would have done with what the old
   automation did.
2. Switch the old automation off (**Settings → Automations & scenes**). Do not delete it yet.
3. Level **"Active"**.

While the old automation is still on, 2.0 keeps observing. **Repairs** then names it. So two places never switch the
inverter.

**The level in the battery control card still counts.** During the transition 2.0 reads the 1.x helpers, including the
level you set in the card (e.g. the level of Full charge). It works as in 1.x: if it is off, 2.0 does nothing either.
The level in the menu says whether 2.0 runs the function.

**What the card shows:** the battery control card (from 0.39.0, 0.46.0 in this version) asks 2.0 whether it runs a
function. The function's line then says, for example, "Off in 2.0 – switches nothing", "2.0 set to observe – does not
switch" or "2.0 only observes – old automation on". The hint below it shows the way to the menu. If the level in the
card is "Off", it shows none of this. The logbook shows what 2.0 did. Its setup (creating automations from the 1.x
blueprints) is off under 2.0, from package 1.53.1 / battery control 0.41.1. If you still see the line "Setup: the
automation is missing for …", an older card is loaded: do not follow the window.

**Helpers with another name:** if you entered a helper with its own name in a 2.0 dialog (e.g. your charge power
instead of `input_number.akku_ladeleistung`), 2.0 tells the card. From battery control 0.46.0 (package 1.58.0) the card then reads
and sets exactly that helper, and "Create helpers" no longer offers the replaced one. This applies to admins; for others the card is view-only anyway (unless
`admin_only: false`). If two dialogs enter different helpers for the same default, the card stays with the default and
shows a hint.

**Exception warnings:** their middle level is called "Observe (send nothing)". With "Active" they send even while the
old warning automations are still on. Then every message arrives twice, and **Repairs** names the old ones. So switch
the old ones off first.

Start with **Battery control**. It switches the inverter according to the battery mode. Other functions, e.g. Charge &
hold, only set the battery mode.

| Menu | replaces the 1.x automation |
|---|---|
| Cell and early warning | "BYD battery – cell warning", "BYD battery – early warning" |
| Battery control | "Battery control" |
| Charge & hold | "Charge & hold", "Charge block while holding" |
| Brakes | "Charge brake", "Discharge brake", "Charge limit" (from 1.x 1.53.0) |
| Full charge | "Full charge" |
| Gentle grid charging | "Gentle grid charging" |
| Schedule | "Schedule" |
| Grid target | "Peak shaving and feed-in" |
| Peak loads | "Peak loads" |
| Follow-down reserve | "Follow-down reserve" |
| Winter care | "Winter care" |
| Calibration aid | "Calibration aid" |
| Balancing hold | "Balancing hold" |
| Buttons in notifications | "Battery – buttons in notifications" |
| Weekly report | "Battery – weekly report" |
| Grid charging by price | – (new in 2.0) |

**Charge limit:** It needs the three helpers from the 1.x helper file from 1.53.0 on (level, values and memo of the
charge limit). 2.0 does not create helpers. Set the PV charge limit and the battery power in the same dialog, in the
charge brake section, even if the charge brake stays off. Set the level and the values (power, from state of charge,
always) in the battery control card.

**Manual mode (from 1.x 1.56.0):** For trying things by hand, e.g. directly in fronius_modbus. While the helper "Battery
manual mode until" lies in the future, battery control does not reset the control mode or the grid charge/discharge
power. The logbook says at most every 30 minutes what it would have corrected. Battery mode, target and maximum
duration still apply, the other functions keep running. When the time is up, the next check corrects again. The helper
comes from the 1.x helper file from 1.56.0 on; in the dialog "Battery control" it is under "Helpers". Under 2.0 the card
shows the "Manual mode" box on the "Control" page from 0.45.0 on: "1 h", "4 h" and "End" set exactly the helper 2.0
reads. The box appears only for admins and only while battery control in 2.0 is not set to "Off". Without the card, set
the helper under **Settings → Devices & services → Helpers**.

### Grid charging by price (new, not yet tried)

New in 2.0, with no counterpart in 1.x and **not yet run on any system**. Off by default. For dynamic electricity
tariffs: if the PV forecast is weak, the battery charges from the grid at night in the cheapest block.

You need:

- an **electricity price sensor with a price list** as an attribute. Recognised: Nord Pool (from the Marketplace),
  EPEX Spot (also for aWATTar, smartENERGY, Tibber), ENTSO-e, Energi Data Service, Frank Energie and Amber. Nord Pool
  and Tibber built into Home Assistant have no list.
- a **PV forecast in kWh** for today and/or tomorrow.
- **Charge & hold** and **battery control** must run (in 2.0 or as the old automations). This function only sets the
  target, "hold until" and the switch "charge & hold", never the inverter.

How it works: at the start of the window (default 22:00–06:00) it works out the plan once: the cheapest block (default 3
h in one go). It only charges if the forecast is below the limit (default 10 kWh) and the block is at least 20 % cheaper
than the average of the prices after it. At the start of the block it starts charge & hold with the target (default 80
%) until the end of the block. Afterwards the target is back as before, once the battery mode is "Automatik". It skips
when charge & hold is already running, the battery mode is not "Automatik", a power outage is detected, the calibration
aid intervenes, the full charge is due, the schedule uses the hours or the state of charge already has the target. Every
decision is in the logbook under "Grid charging by price".

Interplay: winter care, the schedule and balancing hold also start charge & hold. If it is already running, the other
one skips – never two at once. The charge limit only acts when charging from PV in mode "Automatik"; it writes nothing
during grid charging. If the control mode falls back, battery control reports it as usual.

After the hold, each of these functions sets the old target again, and so does "Add a module" in the card. This waits
as long as the battery charges from the grid or you have selected "Entladen" (discharge):

- If the full charge begins exactly at the end of the hold, it charges the battery fully first.
- If you select "Entladen" right afterwards, the battery discharges down to the target of the hold.
- Only then is the old target back, and for balancing hold also the stage "Nur beobachten" (observe only).
- If you change the target yourself in the meantime, yours stays. Only after "Add a module" does the old one come back.

Set the stage in the menu or in the select "Grid charging by price" on the device. The battery control card does not
know the function yet. First a few nights **"Observe only"**: the logbook shows the plan, "would start" and "ended".
With "Active" the hidden entity "Grid charging by price memo" also shows the status (start, end, target, price,
reason).

### Experimental sensors

They are disabled by default. To try one: **Settings → Devices & services → Fronius Battery Manager → Entities** →
click the sensor → ⚙ → **Enable**. After about 30 seconds the Akku-Zellen card shows a line with the mark "exp." in the
module box. To turn it off again: ⚙ there → switch off "Enabled" → Update.

- **Balancing caught up (experimental):** how much a module caught up through balancing in 30 days, e.g.
  "30 d +1.8 Ah". Calculated from the balancing minutes in the daily archive, not a measurement.
- **Module lag (experimental):** how much less charge a module holds than the median of the modules in its tower,
  e.g. "1.0 Ah ±0.5" or "on par". Only once it is enabled does 2.0 learn the resistance of every cell from current
  steps (hourly, from the recorder) and measure on the next charge through about 60 % at no more than 6 A. Until
  then it shows "learning 47/100" or "waiting". Right after enabling it shows "pending" for about 3 minutes and
  "computing …" during a run; the tooltip explains "error" or "no data". Tested on one HVS only.
  The more often the battery is polled, the faster it learns: best set "⏱ Polling" at the bottom of the card to 20 s
  (admins only); at 60 s it takes about twice as long. If values arrive less often than every 80 s, it does not learn.
  It then says "polled too rarely" or, if 20 s is already set, "reading too slow".
  Over time 2.0 also learns whether a module loses a little more charge every day than the others (**steady loss**)
  and includes that between two measurements. This takes at least 5 measurements over 21 days and a clear result;
  until then the module window shows "steady loss: learning, day 6/21" (after 21 days "learning, 3/5 measurements" or
  "still unclear") and the calculation is unchanged. After that it
  shows, for example, "steady loss 35 mAh/day" or "no steady loss". If the battery balances the same amount every day,
  it stays at "still unclear".

More in the [1.x README](https://github.com/jdeixi/ha-byd-hvs-hvm-logger#readme) (Akku-Zellen card).

## 6. Clean up

The menu has **"Clean-up after the move from 1.x (overview only)"**. For each function it shows your old automations
with a verdict:

- **can be deleted:** nothing gets lost.
- **first save the dialog … once:** its values are shown in the dialog but not saved yet.
- **compare yourself** or **check yourself:** the list cannot tell for sure. The reason is given.
- **turn off / still needed:** it is still running.
- **not from a 1.x blueprint – check yourself:** your own automation, which the list cannot judge.

It also lists the 1.x blueprint files and how many automations still use them. The list changes and deletes nothing.
You delete yourself. The **1.x helpers** stay: 2.0 reads them.

**1.x card package:** if a browser has loaded it in addition since the last start of HA, it is in the list, with
version and time. It can go then (Marketplace → card package → ⋮ → Remove). You need it again to go back to 1.x. The
card package is recognised from 1.x v1.49.0 on, not older ones and not cards added one by one. So if nothing is listed,
that does not prove none is loaded.

## 7. Back to 1.x

**One function:** set the level to "Off", switch the old automation on again.

**All the way back:**
1. **Delete** Fronius Battery Manager (Devices & services → ⋮ → Delete).
2. **Enable** BYD HVS/HVM Logger again. It then has all its old entities back. The history stays. Entities you had
   disabled or enabled yourself (e.g. an experimental sensor) are back to their defaults.
3. Switch "Akku – BMS-Log lesen" and the old automations on again.
4. If you removed the 1.x card package: download it again in the Marketplace (by hand: add the resource again).
   Without 2.0 the cards only come from there.
5. If you like: delete the folder `custom_components/fronius_battery_manager` and restart.

## 8. After every update

1. **Restart** Home Assistant. The integration and the cards only arrive with the restart.
2. Reload the page in the browser.
3. Check:
   - **Version of 2.0:** Devices & services → Fronius Battery Manager → device, line "Version …".
   - **Version of the cards:** Battery cells → "Battery info", e.g. "Battery cells 0.51.1". The "Package" button (battery
     cells and battery control) shows the version of each card in the browser. Under 2.0 the column "Server" and "Cards
     loaded via" stay empty there – 2.0 loads the cards itself. Under 2.0 the "Blueprints" row is grey ("not needed",
     from battery cells 0.45.0).

If "Battery info" still shows the old version: Ctrl+F5 (Mac: Cmd+Shift+R). In the companion app: "Reset frontend
cache" in the app settings.

## 9. Troubleshooting

- **Settings → Repairs:** 2.0 reports there what is missing (byd_hvs, module sensors, balancing, address, target for
  notifications) and which old automation is still running twice. The notices disappear by themselves once it fits.
- **Logbook:** what the control did, or with "Observe only" would have done.
- **The timeline shows "No forecast: the battery discharges, but …":** battery values are missing in Home Assistant.
  Settings → Dashboards → Energy, section "Home battery storage": one meter each for discharging and charging, not
  swapped, not the same one twice. With new meters it takes a good week until the forecast is back.
- **Diagnostics:** Devices & services → Fronius Battery Manager → ⋮ → **Download diagnostics**. The battery address and
  the notification target are redacted.

Bugs and questions: [Issues](https://github.com/jdeixi/ha-fronius-battery-manager/issues).

## 10. Remove everything

Best in this order.

1. **Stop the control:** in the battery control card set the mode to **"Automatik"** and switch Charge & hold off.
   Wait until the inverter's storage control mode is `auto` and the backup reserve has its usual value. Then set every
   function in the menu to **"Off"**. Deleting alone resets nothing: the inverter stays as 2.0 last set it.
2. **Cards:** remove them from your dashboards and delete a "BYD Akku" dashboard (Settings → Dashboards). The cards
   come with the integration. Without it the dashboard shows an error in their place.
3. **Delete the integration:** Settings → Devices & services → Fronius Battery Manager → ⋮ → **Delete**. Its entities,
   the device and its notes under Repairs go with it.
4. **Files:** in the Marketplace "Fronius Battery Manager" → ⋮ → **Remove**. Without the Marketplace delete the folder
   `custom_components/fronius_battery_manager`. Then restart.
5. **What stays:**
   - `/config/byd_hvs_logger/` with the daily archive and the BMS log. **1.x uses the same folder.** Delete it only if
     you no longer use 1.x either and no longer need the data. Daily logs in a folder of their own stay there.
   - up to four small files `fronius_battery_manager.…` in `/config/.storage/` (state of BMS log, daily archive,
     warnings and "Module lag"; only those you used exist). They do no harm. If you set 2.0 up again, it carries on
     from there.
   - long-term statistics and the logbook. **Developer tools → Statistics** offers to delete the statistics once the
     sensors are gone.
   - the 1.x helpers, byd_hvs and fronius_modbus. They are not part of 2.0. Removing 1.x:
     [1.x guide](https://github.com/jdeixi/ha-byd-hvs-hvm-logger/blob/main/docs/guide.md#remove-everything).
