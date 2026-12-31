# Battery control

Part of the [guide](guide.md) · Deutsch: [steuerung.md](steuerung.md)

> **Not yet run on any system.** The routines come from 1.x and have been compared with it. In 2.0 they have only run in
> test installations with a simulated inverter. Test every function before you rely on it. The control writes to your
> inverter. You use it at your own risk.

**Contents**

- [Overview](#overview)
- [Requirements](#requirements)
- [Setup](#setup)
- [The "Control" page](#the-control-page)
- Charging: [from the grid](#charging-from-the-grid) · [Charge & hold](#charge--hold) · [Schedule](#schedule) ·
  [Full charge](#full-charge) · [Gentle grid charging](#gentle-grid-charging) ·
  [Grid charging by price](#grid-charging-by-price)
- Cell protection: [Charge brake](#charge-brake) · [Charge limit](#charge-limit) · [Discharge brake](#discharge-brake) ·
  [Calibration aid](#calibration-aid) · [Winter care](#winter-care) · [Balancing hold](#balancing-hold)
- Reserve and grid: [Follow-down reserve](#follow-down-reserve) · [Peak loads](#peak-loads) · [Feed-in](#feed-in) ·
  [Self-consumption](#self-consumption)
- Extras: [Charge block](#charge-block-add-a-module) · [Manual mode](#manual-mode) ·
  [Notifications: where to?](#notifications-where-to) · [Buttons in notifications](#buttons-in-notifications) ·
  [Weekly report](#weekly-report)
- [If Home Assistant fails](#if-home-assistant-fails)
- [If the BYD sensors fail briefly](#if-the-byd-sensors-fail-briefly)
- [Safety](#safety)
- [Testing](#testing)
- [If the control does not do what it should](#if-the-control-does-not-do-what-it-should)

## Overview

| Function | what for |
|---|---|
| **Battery control** | the basis: automatic, charge from grid, discharge – with target and maximum duration |
| **Charge & hold** | charge and hold until a certain time, e.g. before an announced power cut |
| **Schedule** | charge & hold every night at the same time |
| **Full charge** | full once every 14 days so that the state of charge stays accurate |
| **Gentle grid charging** | slow down at the end when charging from the grid |
| **Grid charging by price** | charge in the cheapest hours when PV is weak (new) |
| **Charge brake** | lower the PV charging power when a cell rises too high |
| **Charge limit** | highest charging power from PV |
| **Discharge brake** | protects a weak cell when the battery is nearly empty |
| **Calibration aid** | helps the BMS to correct its state of charge |
| **Winter care** | do not leave a weak cell almost empty for long in winter |
| **Balancing hold** | give the BMS time to balance the cells |
| **Follow-down reserve** | keep a reserve in winter without the inverter recharging |
| **Peak loads** | show the highest quarter-hour of the month and keep it small |
| **Feed-in** | from the battery to the grid in the evening |

To start with you only need **Battery control** and **Charge & hold**. The rest is optional.

### Two stages

Most functions have two switches:

| Where | Stages | Meaning |
|---|---|---|
| **Menu** of the integration | Off / Observe only / Active | May the integration run this function at all? You set this once. |
| **Card** | Off / Observe / Active | the everyday switch |

It only switches when **both** are on "Active". On "Observe" the "Activity" page shows what the function would have
done. If full charge or the discharge brake lacks the helper in which it stores the old values, it shows the reason
instead.

How to start: **"Active" in the menu**, **"Observe" in the card**. Look at the "Activity" page after a few days. If it
looks right, set the card to "Active".

Battery control, charge & hold, charge block, grid charging by price, buttons in notifications and weekly report have
their stage only in the menu.

## Requirements

- A Fronius **GEN24 Plus** with BYD HVS or HVM.
- **On the inverter** (Fronius web interface, Communication → Modbus): **Modbus TCP** on and control via Modbus allowed.
  For "Charge from grid", charging the battery from the grid must be allowed as well.
- The **Fronius Modbus** integration by callifo ([`fronius_modbus`](https://github.com/callifo/fronius_modbus)):
  **Marketplace** → "Fronius Modbus" → **Install**, then add it under Devices & services. Tested with 1.4.2. The
  built-in "Fronius" integration is not enough: it has no backup reserve, for example.
  Still have the one by redpomodoro? Don't delete it, see [Switching](#switching-from-redpomodoro).
- **With web access:** enter user and password of the Fronius web interface in fronius_modbus. Only then is there a
  **backup reserve**. Charge & hold needs it, and many other functions with it.
- **Inverter firmware:** preferably 1.40.7-1 or newer. Fronius Modbus is only tested on recent firmware and warns about
  older versions, because GEN24 inverters failed with them while the Solar API was on. Below 1.38.6-1 the login for web
  access probably fails too, even with the right password. **1.42.9-1:** on some GEN24 inverters Modbus no longer accepted
  connections with it, on others it runs without problems ([reports](https://github.com/callifo/fronius_modbus/issues/147)).
  With 1.43.7-1 it works again for one user there (as of December 2026).
- **Backup power** (PV Point or Full Backup) if the battery is to supply the house during a power cut. The inverter
  also needs it to **hold the backup reserve**: on one system without backup power set up, the battery discharged below
  it. With PV Point it held the reserve all night. Seen on one system; the SoC mode was changed at the same time.

**Kostal or SMA (test):** instead of fronius_modbus the control uses three entities of 2.0. By default they write nothing,
and only "Observe only" works. Setup: guide → [SMA](guide.md#sma) or [Kostal](guide.md#battery-control-observe-only-test).
After the device test you can allow 2.0 with ticks to really write. Then **Charge from grid** and **Discharge** work by hand,
so far almost only tried with simulated devices: on two real SMA inverters only briefly, on a real Kostal not yet
([Control Kostal or SMA](guide.md#control-kostal-or-sma-by-hand-test)). The other functions on this page still write nothing
there.

> **Only one controller.** No second program may control the storage via Modbus, e.g. evcc or the charging power limit
> of the BYD-Logger. No schedule in the inverter either. Otherwise they overwrite each other.

### Switching from redpomodoro

Do you still have the old "Fronius Modbus" integration by **redpomodoro**? Then switch to the one by callifo instead of
starting over. This way you keep almost all entities and their history:

1. Do **not** delete the integration under Devices & services, even if it no longer loads or a message asks you to.
2. Turn off automations that control the battery. If the old integration still runs, set "Storage control mode" to "Auto".
   Otherwise charging or a block keeps running during the switch.
3. Take a backup and update Home Assistant to 2026.9 or newer. The old integration no longer loads after that; this is
   normal. Do **not** install a 0.3.x version in between: most of the old entities would be lost for good.
4. Swap the integration:
   - **In the Marketplace** (Home Assistant 2026.11 or newer): a repair message asks you to uninstall the old one. Do not do
     that, follow [callifo's guide](https://github.com/callifo/fronius_modbus/wiki/Migration#switch-to-this-repository) instead.
   - **In HACS** (2026.9 and 2026.10): first remove the old repository, then download "Fronius Modbus" by callifo, then
     restart Home Assistant. The other way round, HACS deletes the new files. If HACS wants you to delete the configuration
     first, choose "Ignore".

   If Home Assistant reports "Integration fronius_modbus not found" along the way, do **not** choose "Remove previous
   configurations". That deletes the old entry. Do not add "Fronius Modbus" again at the end either, the old entry carries
   on.
5. If Home Assistant then asks you to log in, choose the role and enter the password of the Fronius web interface.
   Otherwise the backup reserve is missing.
6. Select sensors with a new entity ID again. These are the ones of the PV strings: MPPT1 becomes "MPPT module 0", MPPT2
   becomes "MPPT module 1". If Home Assistant runs in German, or you renamed the inverter device or these
   entities, the power sensors and energy counters for charging and discharging the battery change too. Check here:
   - **Settings → Dashboards**, "Energy" row → **⋮ → Edit**. The cards use these settings as well.
   - In 2.0 under **Configure → General**, if [energy counters](guide.md#archive-bms-log-and-meters) are already entered
     there.
   - In your automations and dashboards. All options and states have new names too, for example `charge_from_grid` instead
     of "Charge from Grid" for the control mode. "Storage power" is gone; there are separate sensors for charging and
     discharging power. Only then turn the automations on again.

**Already deleted?** Read [this section](https://github.com/callifo/fronius_modbus/wiki/Migration#if-you-already-deleted-019)
before you set it up again. The old entities only come back at the first setup, and only within 30 days of deleting.
**Already went through 0.3.x?** Then the history can still be
[copied to the new entities](https://github.com/callifo/fronius_modbus/wiki/Migration#if-you-already-went-through-03x).

As of December 2026, according to callifo's description and the source code. We have not tried the switch ourselves.

## Setup

### 1. Create the helpers

The control keeps everything in helpers: mode, target, power, stages. The card creates them.

1. "BYD battery" dashboard → **Control** tab. It appears as soon as fronius_modbus is set up, in the test also
   with Kostal or SMA.
2. At the top it says **"Helpers of the package missing"** with the number → **Show** → **Create**.

![Create helpers](bilder/en/54-helpers.png)

This takes a few seconds, without a restart. It does not switch anything on: all stages are "Off", the mode is
"Automatic". You find the helpers under Devices & services → Helpers in the category "BYD battery".

### 2. Switch battery control on

**Devices & services → BYD HVS/HVM Manager → Configure → Battery control.** Three fields are empty. Choose the
entities of fronius_modbus there:

| Field | Entity |
|---|---|
| Storage control mode | the select with `auto`, `charge_from_grid` … |
| Grid charge power | the number in watts |
| Grid discharge power | the number in watts |

![Battery control dialog](bilder/en/55-control-dialog.png)

The helpers are already filled in. **Notify:** your phone. Set it to **Active** → **Submit**. The last paragraph in the
dialog only applies when moving from 1.x.

### 3. Try it

1. In the card first set **power, target and maximum duration**. Fresh helpers only have 500 W and half an hour.
2. **Charge from grid** → read the text → **Start**.
3. Check: the inverter charges with the power you set.
4. **Stop now.** The storage control mode is back to `auto`.

### 4. More functions

One after the other: open it in the menu, choose the empty fields, "Active" in the menu, "Observe" in the card. These
fields are empty at the start:

| Menu | Field to choose |
|---|---|
| Charge & hold | **Backup reserve**. Not "Modbus storage reserve" and not "SoC Minimum (Web API)". |
| Brakes | **PV charge limit** (charge brake and charge limit) |
| Calibration aid | **Discharge limit** |
| Grid target | **Self-consumption optimisation** and **Target feed-in** |
| Peak loads | **Grid import meter** and **Grid power now** |
| Cap peaks without web access | **Grid power now** and **Discharge limit** |
| Grid charging by price | **Electricity price sensor** and **PV forecast** |

Follow-down reserve, winter care, balancing hold and the discharge brake take the backup reserve from "Charge & hold".
If something is still missing, the dialog says so when you save.

**Order:** full charge, schedule, winter care and balancing hold need battery control and charge & hold. So set up these
two first and test them.

**Detecting a power cut** (charge & hold): enter the sensors there that report backup power, e.g. the grid status of
fronius_modbus. Not the grid connection: it also says "disconnected" at night when the grid is there.

## The "Control" page

![Control page](bilder/en/33-control-page.png)

- **At the top** you see what the battery is doing and which function controls it.
- **On the left** all functions with state and switch. Tap the name to open the settings.
- **What is set on the inverter:** control mode, backup reserve, grid charging power and target at the meter, and who
  holds them right now. Yellow means: changed from outside.
- **Fine settings** (admins only): in 2.0 you set more values per function, e.g. voltages and times, in the menu. The card
  only shows the way there. If values from 1.x are still in the helper of the function, they take precedence. The card then
  names the helper and the values. Delete them in the helper if the menu should apply.
- **C-rate:** it follows every charging and discharging power of the battery in brackets, e.g. "2.5 kW (0.20 C)". If a
  power applies per tower, it is for one tower. Hide it with `c_rate: false`.
- **Check-up:** what each function did in the last few days. Green = stepped in, orange = would have stepped in, red =
  warning. "decide" means: observed long enough, now choose "Active" or "Off".

![Check-up](bilder/en/22-check-up.png)

**Timeline:** the state of charge of the last 12 hours and the forecast for the next 24, with schedule and full charge.
Below it says what comes next. You can drag the dot to plan charge & hold: higher means charge more, further right means
hold longer. The forecast needs a solar forecast in the energy dashboard.

![Timeline](bilder/en/34-timeline.png)

**"Off in 2.0 – switches nothing"** next to a function means: the stage in the menu is "Off". "2.0 set to observe – does
not switch" means: the menu is set to "Observe only" and no old automation is on either. If the old one is still on after
the move from 1.x, you see "Old automation in control, 2.0 observes" in grey when you open the function. This is not an
error: your old automation keeps switching ([change over](guide.md#switch-functions-over)). You only see the two notes about
observing on functions set to "Active" in the card.

**"Would charge from the grid to 90 %"** at the top means: the battery mode is "Charge from grid", but the battery control
is only observing in the menu, is off or is not ready. The line below gives the reason. The inverter gets no command, and a
mode started by hand does not end by itself: "Stop now" resets it. A full charge that is due also sets the battery mode to
"Charge from grid" and reports that it is charging. If nothing charges then, the mode stays until the battery is full or you
press "Stop now". If an old automation or one of your own might still act on the battery mode, the card shows it as usual.

**"The inverter keeps charging from the grid"** is a warning: the old automation was switched off in the middle of charging,
and 2.0 is only observing. Then nothing ends the charging, not even at the target. **Reset** sets the battery mode and the
inverter to automatic. Both also exist for discharging: "Would discharge to 20 %" and "The inverter keeps discharging the
battery".

**Several inverters with a battery?** The card uses the storage control mode entered in the dialog "Battery control". If a
script is entered there too, **Reset** first sets `auto` and starts the script 3 seconds later. If the control mode entered
there is missing in Home Assistant, the card does not switch any other one and asks you to do it by hand.

If none is entered in the dialog yet, the card only notices that charging goes on with the three register sensors. Without
them it says "Would charge …" although an inverter is still charging, and "Stop now" only changes the battery mode.

The sensors belong to the battery device in fronius_modbus, on the inverter that 2.0 controls. In the "BYD battery" dashboard
you enter them in the code editor. Take the two powers in percent, not "Storage charging power" and "Storage discharging
power" in watts:

```yaml
akku:
  control:
    storctl_entity: sensor.…_core_storage_control_mode
    outwrte_entity: sensor.…_discharging_power  # in %
    inwrte_entity: sensor.…_charging_power      # in %
```

**"Schedule until … (does not charge at the moment)"** in the timeline means: the schedule would charge, but the battery
control is only observing or is off. Holding only starts after charging, so the curve keeps falling. If you or a full charge
set the battery mode to "Charge from grid" or "Discharge" meanwhile, the schedule skips its slots until you set it back to
"Automatic". Charge & hold resets it by itself at the end. If the schedule is expected to skip the next slot, its status line
gives the reason.

Only administrators see these three. Other users still read "The battery is charging from the grid" and, in the timeline,
"Schedule charges to …", even if nothing charges.

## Charging from the grid

![Battery control](bilder/en/07-battery-control.png)

1. Set **Power**, **Target SOC** and **Max. duration**.
2. **Charge from grid** → **Start**.
3. At the target or after the maximum duration it returns to **Automatic** by itself. "Stop now" cancels.

Every 5 minutes the control checks whether the inverter really does what it should. If it is stuck, the control corrects
it and tells you. If the inverter cannot be set, the message says whether the control tries again or whether you have to
change it yourself.

**Discharge** feeds from the battery to the grid until the target is reached. Set the target below the state of charge
first. Some inverters do not accept this. Then hide the button with `modes: [Automatik, Laden aus Netz]`.

**Only certain people:** in the dialog under "Advanced" you can enter **Allowed user IDs**. The control reverts changes
made by anyone else. Everybody may choose "Automatic". The block does not apply to charge & hold and the other
functions. In the card only admins can operate those anyway.

## Charge & hold

Charges up to the target and holds the battery there until a certain time.

![Start charge & hold](bilder/en/08-start-charge-hold.png)

1. Set the target, pick **Hold until** → **Start**.
2. If the battery is below the target, it first charges from the grid.
3. Then the integration raises the **backup reserve** of the inverter. It does not discharge below the reserve.
4. At the end the old reserve is back. The battery starts discharging again after a few minutes.

**During a power cut** the inverter releases the battery by itself, even if Home Assistant is not running. That is what
the reserve is for. The Fronius manual does not say this about the reserve in so many words. So **test it before you
need it** ([how to](#testing)).

Good to know:

- **Target above 95 %:** it charges to the target and holds at 95 %. A GEN24 did not accept more as a reserve. The limit
  is in the menu "Charge & hold" under "Advanced". When you start it in the card, you can [hold at 100 %
  anyway](#hold-at-100--once).
- **3 days at most.** You can change this in the dialog.
- **Full charge at the end:** if the full charge starts right then, it finishes first. Only then is the old target back.
- **Manual "Discharge"** afterwards discharges down to the target of the hold. Only then does the old target return.
- **Every 15 minutes 2.0 checks** whether the reserve is right and catches up on a change that got lost. If you set the
  reserve above the target yourself while holding, it therefore goes back. 2.0 can only raise the reserve further if
  "Charge from the grid up to the target first" is on in the dialog. The battery must also be at most 5 points below the
  target or at least 10 above the reserve. If grid charging ends early and the sun then charges on, the hold follows up
  to the target this way. If raising the reserve fails and 2.0 does not catch up on it, the warning says that you have
  to change the target once more.
- **Without grid charging the reserve stays where it was at the start,** even if the sun charges afterwards. If the battery
  was exactly at the reserve, the helper for the previous reserve shows 50.4 instead of 50, for example. That is intended.
- **If the start fails** and the reserve cannot be put back either, 2.0 tries once more and later every 15 minutes. There is
  only the one warning with the reason. "Charge from grid" that you have picked yourself meanwhile keeps running.
- **"Stop now" on the phone** and an automation of your own that turns the switch off also end grid charging that is still
  running. If you then pick "Charge from grid" again, that charge keeps running.

### Hold at 100 % once

If the target is above the highest backup reserve (95 % by default), the card asks when you start:

<img src="bilder/en/79-hold-at-100.png" width="420" alt="Question when starting with a target of 100 %: block discharging or start with the reserve">

- **Block discharging, hold 100 %:** the inverter blocks discharging instead of raising the reserve. This applies to this one
  run only. The battery is not topped up from the grid meanwhile; without sun the state of charge drops slowly.
- **Start with the reserve:** holds at 95 % at most, as usual.

**Caution:** it has not been tested whether the inverter releases the battery during a power cut in spite of the block.
In the worst case the battery is full and the house is dark. In the menu "Charge & hold" under "Detect a power outage",
enter a sensor; then 2.0 releases the block during a power cut as long as Home Assistant is running. For announced power
cuts, use the reserve. In 2.0, holding at 100 % has not yet run on a real system.

Only admins are asked, and only if charge & hold is set to "Active" in 2.0. If the old automation from 1.x still does the
work, the card also asks with package 1.78.0 or newer. The automation then releases the block, so the sensor for the power
cut has to be entered there. Schedule and winter care still hold via the reserve.

### Hold via discharge block

The same for every run, off by default. Instead of raising the reserve, charge & hold always blocks discharging via Modbus.
The card then no longer asks. Switch it on in the menu "Charge & hold" under "Advanced".

**Caution:** it has not been tested whether the inverter releases the battery during a power cut in spite of the block.
In the worst case the battery is full and the house is dark. So use the backup reserve for announced power cuts.

The charge block and balancing hold do not work together with it.

## Schedule

Starts charge & hold at fixed times, e.g. for cheap night electricity.

<img src="bilder/en/29-schedule.png" width="420" alt="Schedule">

1. **Add time** → start, end, weekdays, plus "Charge and hold" with a target or "Hold only".
2. Stage **Observe**, later **Active**.

Power and maximum duration come from battery control. Up to 8 times, at least 30 minutes each. The schedule skips when
the battery mode is not "Automatic", charge & hold is already running or the full charge is due. The card gives the
reason. If a discharge block from the last charge & hold could not be released yet, it starts as soon as that has worked.

It only pays off if the electricity is at least about 15 % cheaper while charging. That is what charging and discharging
lose.

## Full charge

The BMS calculates its state of charge. It is most accurate after a full charge. In summer the sun takes care of that,
in winter often not for weeks.

With a Kostal or SMA more is needed first: [Full charge with Kostal or SMA](guide.md#full-charge-with-kostal-or-sma-test).

- If the battery has not been full for more than **14 days**, it is due. The check is at 01:00 at night. You set the
  time and the days in the card, the days from 1. If the guard itself charged the battery full, the days count from the
  start of that charge. With "every 1 day" it therefore charges every night. Schedule, winter care, balancing hold and
  grid charging by price count the same way and pause that night.
- **New attempt:** if the battery does not get full while charging, it tries again after 3 days at the earliest.
  Schedule, winter care, balancing hold and grid charging by price take this into account and do not pause until then.
- **Remind:** only a message. **Active:** charges from the grid to 100 %, at 1.5 kW.
- An announcement comes 3 hours before. If charge & hold or "Charge from grid" is still running then, it adds that this
  has to end before the full charge. If the battery is charging from the grid to 100 % right then, there is no
  announcement. **Skip next charge** postpones the full charge by one day.
- **At night / During the day:** "During the day" charges only after the calibration aid, from 10:30. This has not been
  tested on any system yet. Be there the first time.
- If charge & hold is still running at the check time, for example a time slot of the schedule, it waits up to 5 minutes
  for it to end.
- **At the end** a message says whether the battery got full. Only the BMS knows that. If battery control uses the state of
  charge of the inverter, enter the one from byd_hvs in the "Full charge" dialog under **Helpers and sensors** (unfold it) at
  **State of charge of the BMS (%)**: the inverter often shows 100 % a few seconds earlier. If the BMS is still at most 5 %
  short at the end, the message waits up to 3 minutes for it. If you end the charge yourself, it comes at once. The cell
  voltage in it is the one at the end of charging. If Home Assistant restarts during this time, the message comes afterwards.
  If the state of charge cannot be read at all, it waits for about half an hour and then says that it is not known
  whether the battery got full.
- **Your values come back:** at the end the full charge sets target, power and maximum duration of the battery control back to
  what they were, also if the start fails. If a value cannot be restored right then, the message names it, and the full charge
  tries again every 10 minutes, for up to 12 hours. What you have changed yourself in the meantime stays. The values are stored
  in the helper "Battery full charge memory" (at least 100 characters). If it is missing or the values cannot be read, the full
  charge does not start and tells you. If the text in it is damaged, it counts as empty.
- **Cell protection:** from 3.45 V at the highest cell the power goes down, above 3.70 V it stops. If the cell was already
  above that before charging, both act after about two minutes.

## Gentle grid charging

The charge brake does not act when charging from the grid. That is what this function is for: when the highest cell
rises at the end, it lowers the power. From 3.40 V to 1,200 W, from 3.41 V to 600 W.

With several towers you can switch on **Power per tower** (dialog or card). Then the powers apply per tower, times the
number of towers. At the end of charging one tower often switches off before the other; the other one then gets the
whole power alone. 2.0 reads the number of towers from the “Towers” sensor of byd_hvs, also when its ID contains the
serial number. If 2.0 does not find it, enter it in the dialog.

If the inverter cannot be reached for a moment while charging, or Home Assistant restarts, the step reached stays in force
until the charge is over.

Charging takes a little longer. Whether it really helps the cells has not been proven.

## Grid charging by price

**New in 2.0, with no counterpart in 1.x.** For dynamic electricity tariffs: if the PV forecast is weak, the battery
charges at night in the cheapest block.

You need:

- an **electricity price sensor with a price list**. Recognised: Nord Pool (from the Marketplace), EPEX Spot (also for
  aWATTar, smartENERGY, Tibber), ENTSO-e, Energi Data Service, Frank Energie and Amber. Nord Pool and Tibber built into
  Home Assistant have no list.
- a **PV forecast in kWh** for tomorrow. If your window starts after midnight, for today.
- battery control and charge & hold on "Active".

This is how it works:

1. At the start of the window (22:00 to 06:00) it looks for the cheapest block of 3 hours.
2. It only charges if the forecast is below 10 kWh **and** the block is at least 20 % cheaper than the hours after it.
3. Then it starts charge & hold with a target of 80 % until the end of the block. Afterwards the old target is back.

All values are in the dialog. It skips when charge & hold is already running, the battery mode is not "Automatic", a
power cut is detected, the calibration aid is active, the full charge is due, the schedule uses the hours or the battery
is already full enough. If a discharge block from the last charge & hold is not released yet, it waits for that. Every
decision is on the "Activity" page under "Grid charging by price".

The card does not know this function yet. Set the stage in the menu or on the "BYD HVS/HVM Manager" device. First a
few nights on **Observe only**.

## Charge brake

Cell protection when charging from PV. When the highest cell reaches **3.45 V**, it lowers the PV charging power in
steps, never below 1.8 kW. Below 3.37 V it releases again, otherwise only after the battery has not charged for 10
minutes. A cloud or a full battery alone does not release it: if the cell keeps rising at a full battery, it keeps
lowering.

It only works in the battery mode "Automatic". While it is active, charge limit, calibration aid and holding via the
discharge block wait. With a full battery and sunshine this can take hours. If the highest cell voltage is briefly missing,
it waits and only releases after 15 minutes without a value.

## Charge limit

The battery charges from PV with at most **5 kW**, from a state of charge of **80 %** or always. What it does not take
goes to the grid. You set the values in the card. With **Limit per tower** the limit applies per tower, times the
number of towers (number of towers as for gentle grid charging, changeable in the menu "Brakes").

It only steps in when the battery charges close to the limit. The charge brake has priority. Set the **PV charge limit**
in the menu "Brakes" in the charge brake section, even if the charge brake stays off.

## Discharge brake

For a battery with a weak cell. If it falls below **3.00 V** while discharging and the state of charge is below 25 %,
the brake raises the backup reserve to the state of charge. The battery stops discharging, and the house takes the rest
from the grid.

- It releases as soon as the state of charge is 3 points higher, and during a power cut.
- After that it puts the earlier reserve back and checks for a while that it is right. During this time, usually 5 to 15
  minutes, "Follow-down reserve" pauses.
- If you change the reserve while it holds, your value becomes the new starting point. If the cell is still too low, it
  acts again after 1 to 11 minutes and puts your value back at the end. If you want to keep discharging anyway, set the
  stage to "Off" or "Observe only".
- It stores the earlier reserve in the helper "Battery discharge brake memory" (at least 60 characters). If the helper
  is missing or too short, the brake does not act and writes the reason to the "Activity" page. If the stored value is
  lost while the brake is acting, it still releases, but does not know the old value: the "Activity" page then says that
  you have to set the reserve by hand.
- Every 14 days the battery may run completely empty once. Otherwise the state of charge of the BMS is no longer right
  at the bottom.
- It works with the backup reserve. Without backup power set up, the inverter does not hold it (seen on
  one system, [Requirements](#requirements)).

## Calibration aid

The BMS corrects its state of charge when the lowest cell passes slowly through a voltage range at low current. At night
the house usually draws too much. So between 02:00 and 10:00 and below 30 % state of charge the calibration aid limits
the discharging power to a few hundred watts. The house takes the rest from the grid.

After a complete pass it pauses for 3 days. It **only helps**; the calibration cannot be forced. Cell voltages outside
2.5 to 4.0 V do not count. The BMS log shows whether it worked. The default of 3.14 V for "Run complete below" fits
HVS and HVM. If you entered 3.17 V for the HVM earlier, set it back to 3.14 V.

If the inverter does not accept the discharging power for 10 minutes, it sends one message. The battery then discharges
without this limit, and the pass does not count.

Do you have a cell that already drops below 2.9 V? Then leave it off.

## Winter care

For winters with little PV and a weak module. If the battery is almost empty (up to 5 %) and the lowest cell has been
below 3.00 V for 6 hours, it charges to 10 % via charge & hold and holds that for 24 hours. If a discharge block from
the last charge & hold is not released yet, it waits for that.

**Not yet run on any system.** Only the manufacturer can say whether lying almost empty for long harms the cell and
whether 10 % helps. If a warranty claim is open, ask there first.

## Balancing hold

For a tower in which one module lags behind the others. The BMS balances best when the battery rests in a certain range.

1. At 17:00, only below 45 % state of charge: charge to **80 %**.
2. The house discharges it to **70 %**. There it holds until 12:00 the next day.
3. Then the stage is back to "Observe". Every pass needs a new "Active".

You set both values in the dialog in whole percent. The **window** (target for holding) is at least 5 % below the top
target. If in doubt, choose a little higher: if it is too low, the BMS stops balancing altogether. Once the target has
been lowered, a change takes effect from the next pass.

It stops if a cell gets too high or too low, and ends early when everything is balanced. It only checks whether a module
lags after 20 minutes in the window. So even with a healthy battery it first charges to 80 % from the grid. How much it
changes the lag has not been measured.

### Find the target by itself (experimental)

Off by default, not yet run on any system. You switch it on in the "Balancing hold" dialog. Instead of lowering to a fixed
target, 2.0 compares the modules every minute while discharging. If one lies at least 15 mV below the others of its tower
for 3 minutes, the battery holds there, but at least 5 % below the top target, so at 75 % at most. If it finds nothing down
to 65 %, the pass ends.

**How to test it:** switch the search on, choose "Active" in the menu and "Observe" in the card. If the old automation
is still running, switch it off first, otherwise the line on the "Activity" page may be missing. Wait until the battery
discharges through 80 to 65 % by itself. The "Activity" page then shows one of these lines:

| Line | Meaning |
| --- | --- |
| "would stop here …: target 72 %" | The search finds a window on your battery. |
| "would have found no window down to 65 %" | No module lagged clearly enough, as far as the cell values could be read. |
| "would not have been able to search" | Down at 65 % the cell values of the modules could not be read. |

If the battery came from 100 %, a real pass may turn out differently.

- **Not proven:** how much more this yields than a fixed target is only calculated. 15 mV and 3 minutes come from the
  recordings of a single system. If only one cell lags instead of a whole module, the search finds nothing.
- **Requirement:** at least two modules per tower and the cell voltages from byd_hvs. The balancing hold must use the same
  state of charge sensor as battery control. It does if the field "State of charge (%)" in the dialog is empty or shows the
  same sensor. If they differ, 2.0 says so under **Settings → Repairs** once Charge & hold is also on in 2.0 and its old
  automation from 1.x is off. With the balancing hold set to "Off" in the card, the notice does not appear. If an old
  automation still runs for one of the two functions, check there yourself: it must use the same sensor, too. This also
  applies without "Find the target by itself": a difference of just 1 point can be enough for the run not to reach the
  window or to abort.
- **If the battery charges in between** (sun), the gap does not count. After that, 2.0 only searches on once the state of
  charge is as low as before. It sees the charging from the battery power in the "Charge & hold" dialog.
- **It only stops when the displayed state of charge has just dropped.** If the display stands still, the search does not
  stop: a target above the real state could charge the battery from the grid. If the state of charge comes in whole percent
  only, it therefore stops up to 1 % lower in the model.
- **Keep the polling interval in 2.0 at 30 s.** If the values come only every 10 minutes, the more the house uses, the
  lower the search stops: in the model (12.8 kWh) by 1 to 2 % at 400 W, 1 to 3 % at 1 kW, 2 to 4 % at 2 kW, 3 to 7 % at
  3 kW. Above that it often stops only at the lower limit (65 %), from about 4 kW always. With a smaller battery this
  happens at a lower consumption already.
- **If the display lags behind the battery,** the search cannot tell. If the value of the BMS itself lags, the inverter
  usually works with it too and does not recharge. If it lags only in Home Assistant, for example a smoothed sensor, the
  target is above the real state, and the inverter may recharge from the grid. So do not use a smoothed sensor here.
- **Cell values unreadable for 15 minutes:** then a fixed target applies, the middle one of the last three found values,
  otherwise the "window", but never more than the state of charge shown. They also count as unreadable if they do not change
  in a tower for 30 minutes. If you switch the search off during a pass, the "window" always applies.
- **The fixed target, too, only comes** once the displayed state of charge drops about 0.5 % lower than before in this pass.
  If the sun has charged in between, the battery may therefore hold lower than the "window".
- **Single wrong values:** if the state of charge is suddenly more than 3 % below the target while lowering, for example at
  0 %, this only counts once the value has not changed for 15 minutes. If the BMS really does correct its state of
  charge down by that much, the inverter may recharge from the grid until it has reached the reserve again.
- **Gaps:** if 2.0 was off for a while or the state of charge drops by more than 4 % at once, the search only stops once it
  drops again after that. Only at the lower limit does it decide in the very next minute. If Home Assistant itself was
  off and the sensor then still shows an old value, the target can be too high. The inverter may then briefly recharge
  from the grid.

## Follow-down reserve

For winter: the battery is to keep a reserve, e.g. 40 %, without the inverter recharging it from the grid. It does that
as soon as the state of charge falls below the reserve. And that falls by itself: with the HVS by around 3 points per day
(measured on one system), with the HVM probably by less. So from 40 to 5 % takes around twelve days with the HVS.

- Down to the **start value** the battery discharges normally.
- Below that the function lowers the reserve point by point along with it, down to the **lower limit**.
- After switching on, or when you set the start value higher, it takes 10 to 15 minutes until the reserve rises. Until
  then the battery still discharges. If it is already below the start value by then, it is held at the current state of
  charge.
- When the sun charges above the start value again, the reserve returns there.
- **If the battery keeps discharging anyway**, you get a notification, and the card shows "reserve did not hold" for
  24 hours (only on "Active"). For that the state of charge has to fall below the reserve much faster than the battery's
  own consumption explains. The reserve still goes down with it. What to check is
  [below](#if-the-control-does-not-do-what-it-should).

**Test first** which setting triggers the recharging on your system ([Testing](#testing)). Use the state of charge of
the inverter, not that of byd_hvs. As long as the reserve holds, the battery never runs empty, and the BMS does not
calibrate at the bottom.

**Backup power set up?** The function works with the backup reserve. Without backup power set up, the inverter does not
hold it (seen on one system, [Requirements](#requirements)).

**Other inverters:** Any number in % works as the backup reserve, not only the one of fronius_modbus. The function was
developed and observed only on a Fronius GEN24, never tested on other inverters.

- **Sungrow, SMA and GoodWe:** no "Active", only "Observe only". A Sungrow recharges from the grid as soon as the state of
  charge is below the reserve, according to one user report at full power. But this function deliberately keeps the
  reserve just above the state of charge. SMA and GoodWe store the reserve permanently in the device and do not intend it
  for continuous writing. If 2.0 recognises one of these makers (by the number's name, the integration or the device), the
  dialog does not allow "Active". If 2.0 does not recognise it, the warning still applies.
- **Others:** "Active" only after the tick "Other inverter: warning read". On an HVS the function writes about 3 times a
  day. If the inverter does not accept the value, it retries every 5 minutes for 30 minutes, then once an hour.
- "Observe only" writes nothing to the inverter. The "Activity" page shows what the function would have done.

## Peak loads

<img src="bilder/en/31-peak-loads.png" width="420" alt="Peak loads">

Some grid operators charge for the highest quarter-hour of the month. Three parts, two menus:

- **Monthly peak** (menu Peak loads): shows the highest quarter-hour of the last twelve months. It also counts while the
  card is on "Off". Every new peak is saved right away, so it also survives a crash of Home Assistant.
- **Limit grid charging** (menu Peak loads): when charging from the grid, house and battery together stay below the
  limit.
- **Cap peaks** (menu Grid target): when the battery runs low, it steadily takes some power from the grid in advance. So
  there is a reserve left for large consumers.

Capping costs a little more electricity. It only pays off if your grid operator charges for the peak.

### Cap peaks without web access

> **Experimental and not yet tested on any inverter.** Even with a demand charge it saves little: by calculation, nothing
> to a few euros a year.

"Cap peaks" in the menu Grid target needs the customer password of the inverter. This function has its own menu and does
without it, via Modbus only:

- **State of charge below the level kept for peaks** (default 20 %): it blocks discharging. The house runs from the grid
  and what is left in the battery is kept for peaks.
- **Peak:** if the house needs more than your limit for longer than about 40 seconds, it releases as much as is above it,
  in steps of 500 W. Then it blocks again.
- **State of charge 3 points above that level:** it lifts the block.

**Setting it up:**

1. Set up **Battery control** and **Peak loads**.
2. Create the text helper the function needs: in the "Battery control" card, under **Peak loads**, press **Create
   helpers** (admins only). You can also do it by hand: **Settings → Devices & services → Helpers → Create helper → Text**,
   name "Akku Spitzen Modbus Merker". If it is missing, the dialog says so.
3. Menu **Cap peaks without web access**: tick **Switched on** and choose the stage "Observe only" first.
4. In the card, switch on the stage of **Peak loads**. It applies to both functions at once: if it is on "Active" and the
   menu is too, the function intervenes.

All other functions have priority. It does not work while "Cap peaks" via web access is on. Below the level kept for
peaks the calibration aid does not start, so the BMS corrects its state of charge less often.

> **Caution:** the inverter keeps the block even if Home Assistant fails. In winter the battery may then supply nothing for
> days. If you have backup power, do not set the function to "Active": it is not known whether the battery supplies power
> in an outage despite the block.
>
> **To switch it off,** first untick the box, wait four minutes, then set the stage to "Off". If you switched the stage off
> first, a notice under **Repairs** tells you how to lift the block.

## Feed-in

<img src="bilder/en/32-feed-in.png" width="420" alt="Feed-in">

Feeds into the grid at a fixed time with a fixed power until the battery has the state of charge you set. Meant for
summer evenings with high prices. With a fixed feed-in tariff it earns nothing. In the menu **Grid target** you can
enter a PV forecast. Then it only feeds in if there will be enough sun tomorrow.

> **Cap peaks and feed-in:** the inverter keeps the value you set, even if Home Assistant fails or you switch the stage
> off in the menu. So to finish, set both stages to "Off" **in the card first** and wait a minute. In an emergency:
> card → Self-consumption → **Automatic**.

If **Self-consumption** already has a target of its own that 2.0 did not set, both wait. After 10 minutes 2.0 sends one
message about it. If they should work, set it to **Automatic** there.

## Self-consumption

Normally the inverter regulates to 0 W at the meter. If you have a **second battery** that does the same, the two
sometimes work against each other. Then a target of your own helps, e.g. 20 W feed-in. Without a second battery you do
not need this.

This part is only in the card and has no menu entry. Do not change it while charging from the grid.

## Charge block (add a module)

Keeps the battery at about 30 % for the installation of a module, even when the sun shines. Setup: menu **Charge &
hold** → section **Charge block while holding** → **Active**. You start it in the battery card under [Add a
module](cards.md#add-or-replace-a-module).

At the end 2.0 releases the block, even one that you had already chosen by hand before. If the inverter cannot be read at
that moment, 2.0 does it as soon as it is back and retries every 5 minutes. Switch and target go back at once. So you
can start again right away: only what you choose for the new run counts.

**If Home Assistant fails, charging stays blocked** until someone sets the control mode back to `auto`. So only use it
for the days until the installation.

## Manual mode

For trying things by hand, e.g. directly in fronius_modbus. At the bottom of the "Control" page: **1 h** or **4 h**.
During that time battery control does not reset control mode and power. The other functions keep running. Afterwards the
normal check applies again. The box appears only for admins and only if battery control is not "Off" in the menu.

## Notifications: where to?

All functions report to the place you chose in the **Battery control** menu under **Notify**. If a function
should report elsewhere, use the **Notifications** menu: for each function your phone, only Home Assistant or "Same as the
battery control". This applies to charge & hold, charge block, full charge, follow-down reserve, calibration aid, charge
limit, grid target, cap peaks without web access and weekly report. The other functions send no notifications.

If you come from 1.x and an automation there reports elsewhere, the dialog already shows it. It only applies once you save.

## Buttons in notifications

For the Home Assistant app: the announcement of the full charge gets **Not tonight**, the messages of charge & hold get
**Stop now**.

1. In the menu **Battery control** choose your phone under "Notify".
2. Menu **Buttons in notifications**: enter **who** may use the buttons. Without an entry they work for nobody. Set it
   to "Active".

From the lock screen you can only stop or skip, never start anything. With a **link in the message** (e.g.
`/byd-akku/0`) a tap on the message opens your page directly.

## Weekly report

Once a week (Monday 09:00) a message: which function stepped in, how often the BMS calibrated and how much was charged
from the grid. With an electricity price sensor also roughly what it cost. If nothing happened, nothing is sent.

## If Home Assistant fails

| What is running | Result |
|---|---|
| Charge & hold (via reserve), discharge brake, follow-down reserve | The reserve stays. The battery just does not discharge further. |
| Charge from grid | The inverter keeps charging, in the worst case to 100 %. |
| Charge block, discharge block, charge brake, charge limit, calibration aid, cap peaks without web access | The block or limit stays. |
| Cap peaks, feed-in | The value stays. The battery keeps charging or discharging. |

Once Home Assistant is running again, the integration cleans up, even after a crash: it saves every intervention at once.
Only if the power fails in exactly that second can it be forgotten. Then check whether the storage control mode is `auto`
and the backup reserve is back at its old value.

**Recommended: switch on the fallback of the inverter.** The built-in **Fronius** integration (not fronius_modbus) can
do this from Home Assistant 2026.11: Devices & services → Fronius → ⋮ → **Reconfigure** → the option that resets the
power and battery limits if Home Assistant stops. The inverter then drops limits one hour after the failure.

- This has been measured on a GEN24 10.0 while charging from the grid: it ended after about 60 minutes. It has not been
  measured for the blocks and brakes.
- It does not affect the backup reserve and the feed-in value.
- **Do not disable** the Fronius integration afterwards. Otherwise the control mode jumps to `auto` after 60 minutes,
  even in the middle of charging.

## If the BYD sensors fail briefly

From byd_hvs 0.9.0 on, all BYD sensors are "unavailable" after every failed query until the next one. 2.0 bridges this for
up to **15 minutes**: what is running keeps running, and nothing new starts. After that it ends in an orderly way. If you
switch something off yourself, that takes effect at once. This mainly affects systems whose state of charge comes from the
BYD sensor and not from the inverter.

Charge & hold needs the state of charge when it starts. If it is missing, it waits for up to 3 minutes, then does not
start and tells you so. If a higher backup reserve was still set from holding before, it puts that back at once.

## Safety

- **Observe first, then activate.** Leave every function on "Observe" for a few days and read the "Activity" page.
- **Check after the first real intervention:** is the storage control mode back to `auto` and the backup reserve at its
  old value?
- **Stop everything:** button **Reset everything** on the device "BYD HVS/HVM Manager" (Settings → Devices & services,
  admins only) or **Reset everything …** in the "Battery control" card. The card first shows what will be stopped and
  reset, then how far it has got. Both stop what is running, set every stage "Active" to "Off" (price-based grid
  charging too), end charge & hold and set the mode to **Automatic**. Charge brake, charge limit and discharge brake
  stay as they are; so does "Observe only". Every function cleans up by itself, which takes up to 5 minutes. Only then
  does the "Activity" page say "Reset done". It keeps running in Home Assistant, even without an open page. Whatever you
  switch on again or start anew meanwhile stays on, and "Activity" names it at the end. "Charge from grid" and charge & hold
  count as started anew if they were off for at least 10 seconds before. The card shows the result for 30 minutes, even
  after reloading the page. The button
  puts the inverter back only through functions set to "Active"; otherwise the "Activity" page says "Not everything
  reset: Inverter". It does not work during backup power. By hand: mode to **Automatic**, **end** charge & hold, set the
  stages in the card to "Off".
- What can run side by side? The functions sort that out themselves: charge & hold never starts twice, the charge brake
  has priority, and in the battery modes "Charge from grid" and "Discharge" the others stay quiet.
- **Hardly or never run on a real system in 1.x either:** winter care, balancing hold, charge limit, cap peaks (with and
  without web access), feed-in, full charge during the day and the discharge block during a power cut.

### Reset the rates

After manual control the charge and discharge rates of the GEN24 sometimes stay below 100 %. The battery then does not
charge or discharge properly although the control mode is `auto`. A script of your own helps. It needs the built-in
**Modbus** integration with a hub for the inverter:

```yaml
script:
  akku_raten_zuruecksetzen:
    alias: Battery – reset rates
    sequence:
      - action: modbus.write_register   # no override
        data: { hub: <HUB>, slave: <ID>, address: 40348, value: 0 }
      - action: modbus.write_register   # discharge rate 100 %
        data: { hub: <HUB>, slave: <ID>, address: 40355, value: 10000 }
      - action: modbus.write_register   # charge rate 100 %
        data: { hub: <HUB>, slave: <ID>, address: 40356, value: 10000 }
```

The addresses apply to the register format "int + SF". Compare them with the Modbus documentation of Fronius first.
Enter the script in the dialog **Battery control → Advanced → Script after "Automatic"**, for the brakes and the
calibration aid in the field for the script after releasing.

## Testing

Best in daylight and with an eye on the card.

**Battery control:** while on "Automatic", set the storage control mode to `charge_from_grid` by hand. After 5 minutes
at the latest it must be back to `auto`, with a message.

**Charge & hold – before you need it:**

1. Hold without charging: target = current state of charge, "Hold until" in one hour. The battery stops discharging, the
   house takes its power from the grid. Stop: the old reserve is back.
2. Charge and hold: target 5 to 10 % higher, short holding time.
3. **Power cut:** disconnect the grid during the hold. The battery must supply the house. Only if you know how to
   disconnect your house safely, otherwise with your installer.

With the discharge block do the same test again, including point 3: once with and once without Home Assistant running.

| Function | Test |
|---|---|
| **Schedule** | Create a time that starts shortly, lasts 30 minutes and is 5 % above the state of charge. It must start and end by itself. |
| **Full charge** | Set the helper "Battery last full" back by 15 days (time not 00:00) and the check time to 5 minutes from now. "Charge from grid" must start with target 100 %. Cancel with "Automatic": target, power and duration as before. |
| **Charge limit** | Sunny morning: the battery charges with no more than the limit. In the evening the control mode is back to `auto`. |
| **Discharge brake** | In the menu "Brakes", set the threshold "Brake below" just above the lowest cell while the battery discharges below 25 %. The reserve must rise and the battery stop. With "Off" the old reserve returns. |
| **Gentle grid charging** | Watch a grid charge from about 75 %. At 3.40 V the power must drop to 1,200 W. |
| **Follow-down reserve** | At night with the battery idle, set the backup reserve 3 points above the state of charge by hand. If the inverter recharges within 15 minutes, the function fits. Set it back right away. If it does not recharge, the function does not fit your system. Not on Sungrow, SMA or GoodWe. |
| **Feed-in** | Create a window that starts shortly, with low power. The feed-in must show at the meter, and "Automatic" at the end. |
| **Charge block** | Day with PV surplus: start "Add a module" with target = current state of charge. The battery must not charge any more. Stop: everything as before. |
| **Buttons** | Start charge & hold, tap "Stop now" in the message. It must end. |

Set the changed values back after every test.

## If the control does not do what it should

First look under **Settings → Repairs** and on the **Activity** page (**Logbook** in older versions of Home Assistant).

| Problem | Solution |
|---|---|
| The "Control" tab is missing | Set up fronius_modbus (in the test also Kostal or SMA) and reload the page. |
| "Helpers of the package missing", or "Helpers are missing" under Repairs | As an admin **Show → Create**. |
| The dialog cannot be saved | A field is empty. The message says which one. |
| Buttons in the card change nothing on the inverter | Menu → Battery control: is it "Active"? |
| Repairs: "Full charge: nobody charges from the grid" | The full charge is on "Active", the battery control is not. It has to be on "Active" too, otherwise nobody switches the inverter. |
| "2.0 only observes – old automation on" | Switch off the old automation from 1.x. |
| "Charge from grid" ends at once | The target is below the state of charge, or the maximum duration is too short. |
| Message: the storage control mode was back right after the correction | A second program writes via Modbus. Switch one of them off. |
| "Discharging has been blocked for 6 hours" | Something outside 2.0 set the block, or it was left over after a crash. Not intended: tap **Reset** in the card or set the storage control mode to `auto` in fronius_modbus. Intended, e.g. while the car is charging: do nothing. In manual mode there is no such message. |
| "… is waiting: self-consumption is set to an own target" | Feed-in and cap peaks only work while self-consumption is set to "Automatic". See [Feed-in](#feed-in). |
| "Backup reserve not found" | fronius_modbus needs web access. |
| fronius_modbus: the login fails although the password is right | Check the inverter firmware, see [Requirements](#requirements). After an update, set the password of the chosen role again in the Fronius web interface, restart the inverter and Home Assistant, then log in again. The update alone was not enough for everyone. |
| Message: the discharge block of the last run is not released yet | The inverter did not accept "auto". 2.0 tries again every 5 minutes. Is fronius_modbus reachable? Then start charge & hold again. |
| Message: the backup reserve was not set | Above 95 % the inverter may not accept the value: set the highest backup reserve to 95 %. Otherwise check user and password in fronius_modbus. The message says whether the battery is not being held right now or, after the target was lowered, held too high. 2.0 retries every 15 minutes. If it says "Then change the target once more", it does not: change the target once more yourself. |
| "Reserve did not hold", or the reserve goes down every 15 minutes | In the history, compare the state of charge of the inverter with the "Backup reserve". **State of charge below the reserve:** the inverter does not hold it. First: is backup power (PV Point or Full Backup) set up on the inverter? Without it, one inverter did not hold it; with PV Point it did. Is the storage control mode on `auto`? Does an automation change the reserve? **State of charge at or above the reserve:** menu → Follow-down reserve: "State of charge (%)" holds a sensor that reads lower. Enter the one of the inverter. Until this is settled: stage "Off". |
| Charge brake or charge limit does not act | Only in the battery mode "Automatic", only when charging from PV, only with both stages on "Active". |
| Peak loads: no bars | Menu → Peak loads must be on. The first value comes after a full quarter-hour. |
| The "Self-consumption" part is missing | fronius_modbus needs web access. |
| "2.0 reads several helpers here" | Two dialogs have a different helper for the same task. Enter the same one everywhere. |
