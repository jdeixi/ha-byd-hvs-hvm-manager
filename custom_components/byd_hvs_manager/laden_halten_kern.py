"""Laden & Halten ohne Home Assistant – Baustein 1 (Z-032 im Backlog 2.0).

Übertragen aus dem Blueprint ``fronius_akku_laden_halten(.yaml/_en.yaml)`` des Karten-Pakets 1.x, Stand fef5116 (Paket
1.80.0). Ziel ist dasselbe Verhalten, nicht ein besseres. Der Prüfstand ``dev/s1/`` fährt Blueprint und Ablauf durch dieselben
Szenarien (die des 1.x-Tests ``test_laden_halten.py``) und vergleicht alles, was geschrieben und gemeldet wird (S-1).

Zwei Wege zu halten, wie im Blueprint:
- **Notstromreserve** (Vorgabe): Beim Start die bisherige Reserve merken, ggf. erst aus dem Netz laden (über den
  Akku-Modus der Akku-Steuerung), dann die Reserve auf den erreichten Stand setzen; am Ende zurückschreiben.
- **Entladesperre** (Einstellung ``sperre`` oder nur für diesen Lauf, s. u.): Steuermodus „Entladen sperren“ über Modbus, alle
  5 Minuten geprüft, am Ende mit Kontrolle gelöst. Welcher Weg gilt, sagt der Merker (geht beim Start an).

**Wie Home Assistant (mode: queued):** Die obersten Variablen und die Bedingung werden beim Auslösen gerechnet
(``schnappschuss``), nicht erst, wenn der Lauf an die Reihe kommt. Alles in den Zweigen liest den Zustand dann neu.
Ab 1.45.1 (B-085) liest der Start Schalter und „vorher“ frisch, und ein Ende nach „aus“ hört auf, wenn Laden & Halten
während seines Wartens wieder eingeschaltet wurde – sonst schaltete es den neuen Start am Schluss wieder aus, und die
Reserve blieb oben. Ab 1.47.1 (B-088) setzt der Auslöser „bremse_frei“ die Entladesperre 10 s nach dem Lösen der
Lade-Bremse wieder (wie der Abgleich, aber ohne Meldung, wenn es gelingt). Ab 1.73.2 (B-175) schaltet sich Laden & Halten
erst aus und meldet dann.

**Ab 1.74.0:** Ein Lauf, der gewartet hat, hebt die Reserve nicht mehr an, wenn das Halten inzwischen beendet ist, und ein
Nachholen schaltet einen neuen Start nicht aus (B-179). Zeigt der Wechselrichter bei „Automatik“ noch „Laden aus Netz“, wartet das Ende
auf die Akku-Steuerung, und der Merker bleibt bis zu 15 Minuten an: Ihre direkte Sperre kann noch kommen (B-183). Wählt jemand einen
anderen Akku-Modus oder schaltet aus, während die Sperre noch versucht wird, hört das auf (B-184). „aus“ durch eine andere
Automation, etwa den Knopf „Jetzt beenden“, beendet auch das Halten über die Notstromreserve (B-187). Akku-Leistung auch in kW (B-196).

**Ab 1.78.0 (B-206): Entladesperre nur für einen Lauf.** Liegt das Ziel über der höchsten Notstromreserve, fragt die Karte beim Start. Sie
schreibt dann den Schlüssel „e“ in die Feineinstellungen, sein Wert ist der Zustand von „Halten bis“. Jeder Start nimmt „e“ gleich heraus,
auch wenn es nicht passt: Sonst träfe es einen späteren Lauf mit demselben Ende. Danach zählt nur noch der Merker. Ist der Merker beim Start
noch an, dieser Lauf soll aber über die Notstromreserve halten, löst der Start zuerst die alte Sperre. Geht das nicht, startet er nicht.

**Ab 1.79.0:** Der 15-Minuten-Takt zieht die Notstromreserve im Halten nach, wenn sie nicht zum Ziel passt (B-214, ``_nachzuholen``), und
beendet, wenn die Uhrzeit „Halten bis“ verpasst wurde (B-216). Hängt „Entladen sperren“ der Akku-Steuerung beim Ende, wartet Laden & Halten
10 s darauf und löst die Sperre dann (B-217). Der Start liest „vorher“ und die Ladesperre erst, wenn er drankommt: „Nur für diesen Lauf
sperren“ gilt so auch gleich nach einem Ende über die Notstromreserve (B-237).

- **Ladestand gerade nicht lesbar (B-238):** Der Start, das Ladeende und ein höheres Ziel warten bis zu 3 Minuten auf ihn
  (``_auf_ladestand``) und nehmen danach die Werte von jetzt. Sonst stünde das Ziel als Notstromreserve da, und der Wechselrichter lüde aus
  dem Netz. Kommt er nicht wieder, findet der Start nicht statt.
- **Start verloren:** Wird Home Assistant oder die Automation neu geladen, während der Start noch wartet, schaltet der nächste Takt den
  Schalter aus und meldet es. Er stünde sonst auf „an“, ohne dass etwas hält.
- **Gleich sichern (B-251):** Beginn und Ende des Haltens, aber keine halben Stände („Halten an, Laden noch nicht gewählt“).

**Ab 1.80.0:**
- **Beginn auf der Höhe der Reserve (B-243):** Ohne Netzladen kann das Halten genau auf dem Wert von „vorher“ beginnen. Lädt dann die Sonne,
  hielt der Takt das für ein verlorenes Anheben und zog die Reserve nach. Der Helfer „Reserve vorher“ merkt es sich mit einer
  Nachkommastelle (50,4 statt 50, ``_vorher_merken``) – dieselbe Marke wie in 1.x, so verstehen sich beide. Sonst zählt nur die ganze Zahl.
- **Gescheiterter Start (B-277):** Er schaltet selbst aus. Misslang dabei das Zurückstellen, versucht es der Lauf „aus“ dahinter noch
  einmal, warnt aber nicht noch einmal; gelingt es, meldet er „nachträglich“. „Laden aus Netz“, das seither jemand gewählt hat, bleibt.

**Bewusste Abweichungen:**
- Knöpfe und Link in der Meldung (``knoepfe``, ``url``, ab Baustein 5) gehen mit der Meldung an den Treiber; er hängt
  sie an, wenn die Meldung an die Companion-App geht. „Jetzt beenden“ führt der Ablauf „Knöpfe in Meldungen“ aus.
- **Eigenes Ausschalten** (zählt nicht als „aus“, B-079 und B-187): Der Blueprint vergleicht den Kontext des Ausschaltens mit dem der
  Automation. Der gehört aber dem zuletzt ausgelösten Lauf und gilt nur 5 s. Hier kennt der Treiber die Kontexte seiner Läufe
  (``HaltenWelt``): Eigen ist, was ein Lauf dieses Ablaufs geschaltet hat, sonst nichts. Die ``parent_id`` hilft nicht, alle Abläufe von
  2.0 haben dieselbe. Es fällt nur auf, wenn hinter dem Lauf schon einer wartet: Der Blueprint hält dann manchmal das eigene Ausschalten
  für ein fremdes (doppelte Meldung) oder das der Automation, die gerade das Ziel geändert hat, für das eigene.
- **Zweiter Versuch nach einem gescheiterten Start** (B-277): Hier folgt er immer. Der Blueprint macht ihn nur, wenn die Automation seither
  einen anderen Lauf begonnen hat; sonst kommt die Reserve dort erst mit dem nächsten Takt zurück.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
import json
import re
from typing import Any, Protocol

from .ablauf import (
    FEHLT,
    SICHERN,
    AufStart,
    AufTakt,
    AufUhrzeit,
    Aufruf,
    Ausloeser,
    AufVorlage,
    AufZustand,
    Lauf,
    Logbuch,
    Meldung,
    Pause,
    Warte,
    Welt,
    ganz,
    ist_zahl,
    runden,
    watt,
    zahl,
    zeit_text,
)
from .knoepfe_kern import adresse, knopf_halten, knopf_link
from .sprachen import logsprache, texte

AUTOMATIK, LADEN, ENTLADEN = "Automatik", "Laden aus Netz", "Entladen"
NETZ_AUS = ("off_grid", "off_grid_operating")
WERTE_MUSTER = re.compile(r'^ *[{] *("[A-Za-z0-9_]+" *: *(-?(0|[1-9][0-9]{0,15})([.][0-9]+)?([eE][-+]?[0-9]{1,2})?|"[A-Za-z0-9 _.:+-]*"'
                          r'|true|false|null) *(,(?= *")|(?=[}])) *)*[}] *$')

TEXTE = {
    "de": {
        "datum": "%d.%m. %H:%M",
        "modi": {AUTOMATIK: "Automatik", LADEN: "Laden aus Netz", ENTLADEN: "Entladen"},
        "titel": "Akku – Laden & Halten",
        "titel_ende": "Akku – Laden & Halten beendet",
        "titel_nicht": "Akku – Laden & Halten nicht gestartet",
        "log": "Akku Laden & Halten",
        "warn_ja": "Bei Stromausfall löst die Automation die Sperre; ob der Wechselrichter den Akku im Notstrom auch ohne Home "
                   "Assistant freigibt, ist nicht getestet.",
        "warn_nein": "ACHTUNG: Es sind keine Sensoren für den Stromausfall eingetragen – bei Stromausfall bleibt die "
                     "Entladesperre stehen. Ob der Wechselrichter den Akku im Notstrom trotzdem freigibt, ist nicht getestet.",
        "s_grund": {"aus": "ausgeschaltet", "ausfall": "Stromausfall erkannt", "entladen": "„Entladen“ gewählt",
                    "start": "Zeit während eines Neustarts abgelaufen", "zeit": "Zeit abgelaufen"},
        "s_nachgeholt": "Entladesperre nachträglich gelöst – der Akku darf wieder entladen.",
        "s_auto": "Der Speicher-Steuermodus steht wieder auf „{opt}“ – der Akku darf wieder entladen.",
        "s_weg": "Die Entladesperre ist nicht mehr gesetzt (Speicher-Steuermodus „{ist}“, Akku-Modus „{modus}“).",
        "s_frei": "Beendet ({grund}).{geloest}{akku}",
        "s_akku": " Akku {soc} %.",
        "s_geloest": " Entladesperre gelöst.",
        "s_laedt": "Beendet ({grund}), aber der Speicher-Steuermodus steht noch auf „charge_from_grid“ – der Akku lädt vielleicht "
                   "weiter. Wechselrichter bzw. fronius_modbus prüfen. Die Akku-Steuerung versucht es weiter, im Handbetrieb aber erst "
                   "danach.",
        "s_nicht_frei": "Beendet ({grund}), aber der Speicher-Steuermodus steht noch auf „{ist}“ – das Entladen ist weiter "
                        "gesperrt. Wechselrichter bzw. fronius_modbus prüfen; neuer Versuch alle 5 Minuten.",
        "s_vielleicht": "Beendet ({grund}), aber der Speicher-Steuermodus steht noch auf „{ist}“ – das Entladen ist vielleicht noch "
                        "gesperrt. Wechselrichter bzw. fronius_modbus prüfen; neuer Versuch alle 5 Minuten.",
        "h_zukunft": "„Halten bis“ ({bis}) liegt nicht in der Zukunft.",
        "h_wr": "Für „Halten über Entladesperre“ ist die Entität „Speicher-Steuermodus“ nicht eingetragen.",
        "h_lesbar": "Der Speicher-Steuermodus ist nicht lesbar ({ist}). Läuft fronius_modbus?",
        "h_alt": "Die Entladesperre vom letzten Lauf ist noch nicht gelöst (Speicher-Steuermodus „{ist}“). Neuer Versuch alle 5 Minuten; "
                 "Laden & Halten danach noch einmal starten.",
        "h_option": "Der Speicher-Steuermodus kennt die Option „{opt}“ nicht.",
        "h_merker": "Der Helfer für den Merker „hält über Entladesperre“ fehlt ({merker}) – in der Karte unter „Helfer anlegen“.",
        "s_start": "Lädt aus dem Netz bis {ziel} % und sperrt dann das Entladen bis {bis} (Speicher-Steuermodus „{opt}“).{begrenzt} {warn}",
        "begrenzt": " („Halten bis“ auf {tage} Tage begrenzt.)",
        "s_bremse": "wartet mit der Entladesperre: Die Lade-Bremse greift ein (Steuermodus „{ist}“)",
        "s_log_entlaedt": "Akku entlädt trotz Entladesperre ({p} {einheit}) – Sperre neu geschrieben",
        "s_log_ok": "Entladesperre neu gesetzt (Steuermodus stand auf „{ist}“)",
        "s_log_frei": "Lade-Bremse gelöst – Entladesperre wieder gesetzt (Steuermodus stand auf „{ist}“)",
        "s_log_nein": "Entladesperre nicht gesetzt (Steuermodus „{ist}“)",
        "s_entlaedt": "Achtung: Der Steuermodus steht auf „{opt}“, aber der Akku entlädt seit 5 Minuten ({p} {einheit}). "
                      "Die Sperre wurde neu geschrieben. Bleibt es dabei, wirkt sie an diesem Wechselrichter nicht – Laden & Halten "
                      "beenden oder den Wechselrichter prüfen.",
        "vor_ziel": "Laden vor dem Ziel beendet – ",
        "s_stand": "{stand} %",
        "s_stand_ohne": "den Ladestand",
        "s_haelt": "{vor}Hält {stand} bis {bis} (Entladen gesperrt). Der Akku entlädt sich bis dahin nicht, das Haus nimmt "
                   "den Strom aus dem Netz; Sonne darf weiter laden. {warn}",
        "s_wieder": "Die Entladesperre war nicht mehr gesetzt (Steuermodus „{ist}“) und wurde neu gesetzt. Hält weiter bis {bis}.",
        "s_nicht": "Achtung: Der Speicher-Steuermodus ließ sich nicht auf „{opt}“ stellen (steht auf „{ist}“). Der Akku wird "
                   "gerade NICHT gehalten. Wechselrichter bzw. fronius_modbus prüfen; neuer Versuch alle 5 Minuten.",
        "r_grund": {"aus": "ausgeschaltet", "zeit": "Zeit abgelaufen",
                    "ausfall": "Stromausfall erkannt – der Wechselrichter gibt den Akku im Notstrom frei",
                    "geladen": "„Entladen“ gewählt", "start": "Zeit während eines Neustarts abgelaufen",
                    "verpasst": "Zeit abgelaufen, nachgeholt", "sonst": "nachgeholt"},
        "r_nachgeholt": "Notstromreserve nachträglich wieder auf {v} % gestellt.",
        "r_ok": "Beendet ({grund}). Notstromreserve wieder {v} %{akku}.",
        "r_akku": ", Akku {soc} %",
        "r_ok_ohne": "Beendet ({grund}).",
        "r_nein": "Beendet ({grund}), aber die Notstromreserve steht noch auf {res} % statt {v} % – der Akku wird weiter "
                  "gehalten. Neuer Versuch alle 15 Minuten.",
        "r_rest_ok": "{warum} Notstromreserve wieder {v} %.",
        "r_rest_nein": "{warum} Die Notstromreserve steht noch auf {res} % statt {v} % – der Akku wird weiter gehalten. Neuer "
                       "Versuch alle 15 Minuten.",
        "r_nicht_lesbar": "Die Notstromreserve ist nicht lesbar ({res}). Ist fronius_modbus mit Web-Zugang eingerichtet?",
        "r_start": "Lädt aus dem Netz bis {ziel} % und hält den Akku dann bis {bis}{bei}.{begrenzt} Bei Stromausfall gibt der "
                   "Wechselrichter den Akku selbst frei.",
        "r_bei": " bei {max} % (höchste Notstromreserve)",
        "r_haelt_start": "Hält {h} % bis {bis} (Notstromreserve). {rest} Bei Stromausfall gibt der Wechselrichter den Akku selbst frei.",
        "r_gekappt": "Der Akku hat {soc} % und entlädt sich noch bis {h} %: Mehr schreibt die Automation nicht als "
                     "Notstromreserve (Einstellung „Höchste Notstromreserve“).",
        "r_weiter": "Der Akku entlädt sich bis dahin nicht weiter, das Haus nimmt den Strom aus dem Netz.",
        "r_haelt": "{vor}{nach}Hält {h} % bis {bis} (Notstromreserve).{gekappt} Bei Stromausfall gibt der Wechselrichter den "
                   "Akku selbst frei.",
        "nachgeholt": "Nachgeholt: ",
        "nachgezogen": "Nachgezogen: ",
        "r_nicht": "Achtung: Die Notstromreserve wurde nicht auf {h} % gesetzt (steht auf {res} %). Der Akku wird gerade "
                   "NICHT gehalten{hoch} Wechselrichter bzw. Web-Zugang von fronius_modbus prüfen.",
        "r_zu_hoch": "Achtung: Die Notstromreserve wurde nicht auf {h} % gesetzt (steht auf {res} %). Der Akku wird so lange zu "
                     "hoch gehalten{hoch} Wechselrichter bzw. Web-Zugang von fronius_modbus prüfen.",
        "r_hoch": ". Möglicherweise nimmt der Wechselrichter {h} % nicht an – dann die „Höchste Notstromreserve“ wieder auf "
                  "95 % stellen (Feineinstellungen von Laden & Halten). Sonst",
        "r_nicht_hoch": " –",
        "r_15": " Neuer Versuch alle 15 Minuten.",
        "r_ziel": " Danach das Ziel noch einmal ändern.",
        "w_entladen": "Inzwischen wurde „Entladen“ gewählt. Laden & Halten danach noch einmal starten.",
        "w_start": "Der Ladestand ist nicht lesbar ({ist}). Laden & Halten noch einmal starten, sobald er wieder da ist.{sperre}",
        "w_sperre": " Dabei die Entladesperre noch einmal wählen.",
        "w_bleibt": "Der Ladestand ist nicht lesbar ({ist}). Es bleibt bei {res} % Notstromreserve. Das Ziel noch einmal ändern, sobald er "
                    "wieder da ist.",
        "w_nicht": "Achtung: Der Ladestand ist nicht lesbar ({ist}). Der Akku wird gerade NICHT gehalten. Neuer Versuch alle 15 Minuten.",
        "w_ziel_sperre": "Der Ladestand ist nicht lesbar ({ist}). Soll der Akku bis zum neuen Ziel laden, es noch einmal ändern, sobald er "
                         "wieder da ist.",
        "w_ziel": "Der Ladestand ist nicht lesbar ({ist}). Das neue Ziel wirkt noch nicht; es noch einmal ändern, sobald er wieder da ist.",
        "w_unterbrochen": "Der Start wurde unterbrochen: Home Assistant oder die Automationen wurden dabei neu geladen. Der Akku wird nicht "
                          "gehalten. Laden & Halten noch einmal starten.",
    },
    "en": {
        "datum": "%d %b %H:%M",
        "modi": {AUTOMATIK: "Automatic", LADEN: "Charge from grid", ENTLADEN: "Discharge"},
        "titel": "Battery – charge & hold",
        "titel_ende": "Battery – charge & hold ended",
        "titel_nicht": "Battery – charge & hold not started",
        "log": "Battery charge & hold",
        "warn_ja": "In a power outage the automation releases the block; whether the inverter also releases the battery in "
                   "backup operation without Home Assistant has not been tested.",
        "warn_nein": "WARNING: no sensors for a power outage are entered – in a power outage the discharge block stays. "
                     "Whether the inverter releases the battery in backup operation anyway has not been tested.",
        "s_grund": {"aus": "switched off", "ausfall": "power outage detected", "entladen": "“Discharge” selected",
                    "start": "time ran out during a restart", "zeit": "time is up"},
        "s_nachgeholt": "Discharge block released afterwards – the battery may discharge again.",
        "s_auto": "The storage control mode is back on “{opt}” – the battery may discharge again.",
        "s_weg": "The discharge block is no longer set (storage control mode “{ist}”, battery mode “{modus}”).",
        "s_frei": "Ended ({grund}).{geloest}{akku}",
        "s_akku": " Battery {soc} %.",
        "s_geloest": " Discharge block released.",
        "s_laedt": "Ended ({grund}), but the storage control mode is still on “charge_from_grid” – the battery may keep charging. "
                   "Check the inverter or fronius_modbus. Battery control keeps trying, but in manual mode only after it ends.",
        "s_nicht_frei": "Ended ({grund}), but the storage control mode is still on “{ist}” – discharging is still blocked. "
                        "Check the inverter or fronius_modbus; retrying every 5 minutes.",
        "s_vielleicht": "Ended ({grund}), but the storage control mode is still on “{ist}” – discharging is possibly still blocked. "
                        "Check the inverter or fronius_modbus; retrying every 5 minutes.",
        "h_zukunft": "“Hold until” ({bis}) is not in the future.",
        "h_wr": "For “Hold via discharge block” the entity “Storage control mode” is not set.",
        "h_lesbar": "The storage control mode cannot be read ({ist}). Is fronius_modbus running?",
        "h_alt": "The discharge block of the last run is not released yet (storage control mode “{ist}”). Next attempt every 5 minutes; "
                 "then start Charge & hold again.",
        "h_option": "The storage control mode does not know the option “{opt}”.",
        "h_merker": "The helper for the flag “holding via discharge block” is missing ({merker}) – see “Create helpers” in the card.",
        "s_start": "Charging from the grid to {ziel} %, then blocks discharging until {bis} (storage control mode “{opt}”).{begrenzt} {warn}",
        "begrenzt": " (“Hold until” limited to {tage} days.)",
        "s_bremse": "waiting with the discharge block: the charge brake is intervening (control mode “{ist}”)",
        "s_log_entlaedt": "battery discharges despite the discharge block ({p} {einheit}) – block written again",
        "s_log_ok": "discharge block set again (control mode was “{ist}”)",
        "s_log_frei": "charge brake released – discharge block set again (control mode was “{ist}”)",
        "s_log_nein": "discharge block not set (control mode “{ist}”)",
        "s_entlaedt": "Warning: the control mode is “{opt}”, but the battery has been discharging for 5 minutes ({p} {einheit}). "
                      "The block was written again. If it stays that way, it has no effect on this inverter – end charge & hold "
                      "or check the inverter.",
        "vor_ziel": "Charging ended before the target – ",
        "s_stand": "{stand} %",
        "s_stand_ohne": "the state of charge",
        "s_haelt": "{vor}Holding {stand} until {bis} (discharging blocked). The battery does not discharge until then, the "
                   "house takes its power from the grid; the sun may still charge. {warn}",
        "s_wieder": "The discharge block was no longer set (control mode “{ist}”) and was set again. Still holding until {bis}.",
        "s_nicht": "Warning: the storage control mode could not be set to “{opt}” (it is “{ist}”). The battery is NOT being "
                   "held right now. Check the inverter or fronius_modbus; retrying every 5 minutes.",
        "r_grund": {"aus": "switched off", "zeit": "time is up",
                    "ausfall": "power outage detected – the inverter releases the battery in backup operation",
                    "geladen": "“Discharge” selected", "start": "time ran out during a restart",
                    "verpasst": "time is up – missed, caught up", "sonst": "caught up"},
        "r_nachgeholt": "Backup reserve set back to {v} % afterwards.",
        "r_ok": "Ended ({grund}). Backup reserve back to {v} %{akku}.",
        "r_akku": ", battery {soc} %",
        "r_ok_ohne": "Ended ({grund}).",
        "r_nein": "Ended ({grund}), but the backup reserve is still {res} % instead of {v} % – the battery is still being "
                  "held. Retrying every 15 minutes.",
        "r_rest_ok": "{warum} Backup reserve back to {v} %.",
        "r_rest_nein": "{warum} The backup reserve is still {res} % instead of {v} % – the battery is still being held. Retrying "
                       "every 15 minutes.",
        "r_nicht_lesbar": "The backup reserve cannot be read ({res}). Is fronius_modbus set up with web access?",
        "r_start": "Charging from the grid to {ziel} %, then holding the battery until {bis}{bei}.{begrenzt} In a power outage "
                   "the inverter releases the battery by itself.",
        "r_bei": " at {max} % (highest backup reserve)",
        "r_haelt_start": "Holding {h} % until {bis} (backup reserve). {rest} In a power outage the inverter releases the "
                         "battery by itself.",
        "r_gekappt": "The battery is at {soc} % and will still discharge to {h} %: the automation does not write more than "
                     "that as backup reserve (setting “Highest backup reserve”).",
        "r_weiter": "The battery is not discharged any further until then, the house takes its power from the grid.",
        "r_haelt": "{vor}{nach}Holding {h} % until {bis} (backup reserve).{gekappt} In a power outage the inverter releases "
                   "the battery by itself.",
        "nachgeholt": "Caught up: ",
        "nachgezogen": "Raised: ",
        "r_nicht": "Warning: the backup reserve was not set to {h} % (it is {res} %). The battery is NOT being held right "
                   "now{hoch} check the inverter or the web access of fronius_modbus.",
        "r_zu_hoch": "Warning: the backup reserve was not set to {h} % (it is {res} %). The battery is held too high until "
                     "then{hoch} check the inverter or the web access of fronius_modbus.",
        "r_hoch": ". The inverter may not accept {h} % – in that case set the “Highest backup reserve” back to 95 % (fine "
                  "settings of Charge & hold). Otherwise",
        "r_nicht_hoch": " –",
        "r_15": " Retrying every 15 minutes.",
        "r_ziel": " Then change the target once more.",
        "w_entladen": "“Discharge” was selected in the meantime. Start Charge & hold again afterwards.",
        "w_start": "The state of charge cannot be read ({ist}). Start Charge & hold again as soon as it is back.{sperre}",
        "w_sperre": " Select the discharge block again when you do.",
        "w_bleibt": "The state of charge cannot be read ({ist}). The backup reserve stays at {res} %. Change the target once more as soon as "
                    "it is back.",
        "w_nicht": "Warning: The state of charge cannot be read ({ist}). The battery is NOT being held right now. Retrying every 15 minutes.",
        "w_ziel_sperre": "The state of charge cannot be read ({ist}). If the battery should charge to the new target, change it once more as "
                         "soon as it is back.",
        "w_ziel": "The state of charge cannot be read ({ist}). The new target has no effect yet; change it once more as soon as it is back.",
        "w_unterbrochen": "The start was interrupted: Home Assistant or the automations were reloaded while it was running. The battery is "
                          "not being held. Start Charge & hold again.",
    },
}


def _json(d: dict) -> str:
    """``to_json`` (orjson: ohne Leerzeichen)."""
    return json.dumps(d, ensure_ascii=False, separators=(",", ":"))


def reserve_grenze(wert: Any) -> int:
    """„Höchste Notstromreserve“ in ganzen Prozent, 50 bis 100 (``[[v | float(95) | int, 50] | max, 100] | min``)."""
    return min(max(ganz(zahl(wert, 95)), 50), 100)


class HaltenWelt(Welt, Protocol):
    """Dazu für Laden & Halten: wer geschaltet hat (B-187)."""

    def kontext(self, entity_id: str | None) -> Any:
        """Herkunft der letzten Änderung (``context.id``): gleich, wenn derselbe Lauf oder dasselbe Skript geschaltet hat."""
        ...

    def eigen(self, kontext: Any) -> bool:
        """Stammt eine Änderung mit dieser Herkunft aus einem Lauf dieses Ablaufs?"""
        ...

    def laeuft(self) -> bool:
        """Läuft oder wartet gerade ein Lauf? (``this.attributes.current > 0``)"""
        ...

    def einschalten(self) -> Any:
        """Herkunft des letzten Einschaltens (beim Auslösen „aus“: ``trigger.from_state.context.id``), None = nicht bekannt."""
        ...

    def folge(self, entity_id: str | None, einschalten: Any) -> bool:
        """Hat ein Lauf die Entität zuletzt geändert, den dieses Einschalten ausgelöst hat (B-277)? (``context.parent_id ==`` Herkunft des
        Einschaltens) – ein Start dieses Ablaufs oder eine andere Automation."""
        ...


@dataclass(frozen=True)
class HaltenRollen:
    """Entitäten (im Übergang die Helfer von 1.x)."""

    halten: str  # Schalter „Laden & Halten“
    bis: str  # Datum und Uhrzeit „Halten bis“
    vorher: str  # Zahl: gemerkte Notstromreserve (0 = nichts zurückzustellen)
    modus: str  # Akku-Modus der Akku-Steuerung
    ziel: str  # Ziel-Ladestand
    soc: str  # Ladestand
    reserve: str  # number „Notstromreserve“ von fronius_modbus (Web-Zugang)
    steuermodus: str | None = None  # select „Speicher-Steuermodus“ von fronius_modbus (empfohlen)
    merker: str | None = None  # Merker „hält über Entladesperre“
    ladesperre: str | None = None  # Schalter „Ladesperre beim Halten“
    bremse: str | None = None  # Merker „Lade-Bremse greift ein“
    werte: str | None = None  # Text: Feineinstellungen der Karte (JSON)
    leistung: str | None = None  # Akku-Leistung (W oder kW)
    backup: tuple[str, ...] = ()  # Binärsensoren „an“ im Notstrom
    netzstatus: tuple[str, ...] = ()  # Sensoren „off_grid“ / „off_grid_operating“ im Notstrom


@dataclass(frozen=True)
class HaltenEinstellungen:
    netzladen: bool = True  # vorher aus dem Netz bis zum Ziel laden
    sperre: bool = False  # Halten über Entladesperre statt Notstromreserve
    max_tage: float = 3
    reserve_max: int = 95
    vorzeichen: str = "discharge"  # + = Entladen (byd_hvs) oder "charge"
    opt_sperren: str = "block_discharging"
    opt_auto: str = "auto"
    skript: str | None = None  # Dienst 3 s nach dem Lösen der Sperre (GEN24: Raten zurücksetzen)
    sprache: str = "de"
    link: str = ""  # Seite mit der Akku-Steuerungs-Karte für die Meldung (z. B. /lovelace/steuerung), leer = ohne


@dataclass(frozen=True)
class Schnappschuss:
    """Die obersten Variablen des Blueprints, gerechnet beim Auslösen."""

    netzladen: bool
    max_tage: float
    reserve_max: int
    an: bool
    vorher: float
    bis_ts: float
    grenze_ts: float
    soc: float
    ziel: float
    halten_soll: int
    nachzuholen: bool  # im Halten: Die Notstromreserve passt nicht zum Ziel (B-214)
    sperre: bool
    ausfall_sensoren: int
    merker_an: bool
    knopf_ts: int = 0  # Zeit des Auslösens: „Jetzt beenden“ gilt 12 h ab da (``now().timestamp() | int`` im Blueprint)
    ausgeloest_ts: float = 0.0  # Zeit des Auslösens; bei „an“, „aus“ und „ziel“ ``trigger.to_state.last_changed`` (B-079, B-238)
    minute: int = 0  # Minute des Auslösens (``trigger.now`` beim Takt)
    kontext: Any = None  # nur „aus“: Herkunft des Ausschaltens …
    eigen: bool = False  # … und ob sie ein Lauf dieses Ablaufs ist (B-187)
    laeuft: bool = False  # beim Auslösen lief oder wartete schon ein Lauf
    einschalten: Any = None  # nur „an“ und „aus“: Herkunft des (letzten) Einschaltens
    vom_start: bool = False  # nur „aus“: Ausgeschaltet hat ein Lauf, den genau dieses Einschalten ausgelöst hat, und er läuft noch (B-277)
    # Erst im Lauf gesetzt (``_auf_ladestand``)
    gewartet: bool = False  # Der Ladestand war nicht lesbar: soc, ziel, bis_ts und grenze_ts sind die von danach
    modus_start: str = ""  # Akku-Modus vor dem Warten
    laden_vorbei: bool = False  # „Laden aus Netz“ lief beim Einschalten und endete beim Warten
    schon_dabei: bool = False  # neues Ziel, während der Start noch wartete
    fehlstart: str = ""  # Der Start scheitert („soc“ oder „bis“), und die Reserve vom Halten davor steht noch (B-271)
    fehlwert: str = ""  # Ladestand in diesem Augenblick, für die Meldung


def _schalter(v: Any, sonst: bool) -> bool:
    """``(v in [1, '1', 'true', 'on']) if v is not none and v in [0, 1, '0', '1', 'true', 'false', 'on', 'off'] else sonst``"""
    if v is not None and v in [0, 1, "0", "1", "true", "false", "on", "off"]:
        return v in [1, "1", "true", "on"]
    return sonst


def _zahlwert(v: Any) -> bool:
    """``(v is number and v is not boolean) or (v is string and v | is_number)``"""
    return (isinstance(v, (int, float)) and not isinstance(v, bool)) or (isinstance(v, str) and ist_zahl(v))


class LadenHalten:
    """Auslöser, Schnappschuss und ein Ablauf je Auslöser. Kein eigener Zustand außer dem der Auslöser im Treiber."""

    def __init__(self, rollen: HaltenRollen, einstellungen: HaltenEinstellungen | None = None) -> None:
        self.r = rollen
        self.e = einstellungen or HaltenEinstellungen()
        self.t = texte(TEXTE, __name__, self.e.sprache)
        self.tl = texte(TEXTE, __name__, logsprache(self.e.sprache))  # fürs Logbuch
        self.url = adresse(self.e.link, "hold")  # öffnet die Seite mit Laden & Halten aufgeklappt

    # ---- Auslöser (Reihenfolge wie im Blueprint) --------------------------------------------------------------------

    def ausloeser(self) -> list:
        r = self.r
        return [
            AufZustand("an", (r.halten,), von="off", nach="on"),
            AufZustand("aus", (r.halten,), von="on", nach="off"),
            AufUhrzeit("ende", r.bis),
            AufZustand("bis", (r.bis,), nicht_nach=FEHLT),
            AufZustand("geladen", (r.modus,), von=LADEN, nicht_nach=FEHLT),
            AufZustand("ziel", (r.ziel,), nicht_nach=FEHLT),
            AufVorlage("ausfall", lambda w: w.zustand(r.halten) == "on" and self._ausfall(w), 30),
            AufStart("start"),
            AufTakt("nachholen", 15),
            AufVorlage("ausfall_sofort", lambda w: (w.zustand(r.halten) == "on" and self._an(w, r.merker)
                                                    and self._ausfall(w))),
            AufVorlage("entlaedt", self._entlaedt, 300),
            # Lade-Bremse gelöst (ab 1.47.1, B-088): 10 s Abstand, denn ihre release_actions können ohne Warten laufen
            AufVorlage("bremse_frei", lambda w: r.bremse not in ("", None) and w.zustand(r.bremse) == "off", 10),
            AufZustand("entladen", (r.modus,), nach=ENTLADEN),
            AufTakt("abgleich", 5),
        ]

    def beobachtet(self) -> list[str]:
        """Entitäten, deren Änderung Auslöser, Vorlagen oder Wartende betrifft."""
        r = self.r
        ids = [r.halten, r.bis, r.vorher, r.modus, r.ziel, r.soc, r.reserve, r.steuermodus, r.merker, r.ladesperre,
               r.bremse, r.werte, r.leistung, *r.backup, *r.netzstatus]
        return [e for e in ids if e]

    def _an(self, w: Welt, entity_id: str | None) -> bool:
        return entity_id not in ("", None) and w.zustand(entity_id) == "on"

    def _ausfall(self, w: Welt) -> bool:
        return (any(w.zustand(e) == "on" for e in self.r.backup)
                or any(w.zustand(e) in NETZ_AUS for e in self.r.netzstatus))

    def _entlaedt(self, w: Welt) -> bool:
        r, e = self.r, self.e
        p = watt(w, r.leistung, 0) if r.leistung not in ("", None) else 0
        return (self._an(w, r.merker) and r.steuermodus not in ("", None) and w.zustand(r.steuermodus) == e.opt_sperren
                and (p if e.vorzeichen == "discharge" else 0 - p) > 150)

    # ---- Schnappschuss beim Auslösen (oberste Variablen und Bedingung) ----------------------------------------------

    def _werte(self, w: Welt) -> dict:
        t = w.zustand(self.r.werte) if self.r.werte else "unknown"
        if not WERTE_MUSTER.match(t):
            return {}
        v = json.loads(t)
        return v if isinstance(v, dict) else {}

    def schnappschuss(self, w: HaltenWelt, a: Ausloeser) -> Ausloeser | None:
        """Der Auslöser mit den Variablen von jetzt – oder None, wenn die Bedingung des Blueprints nicht passt."""
        r, e = self.r, self.e
        werte = self._werte(w)
        netzladen = _schalter(werte.get("n"), e.netzladen)
        v = werte.get("t")
        max_tage = min(max(float(v), 1), 14) if _zahlwert(v) else e.max_tage
        v = werte.get("o")
        x = v if _zahlwert(v) else e.reserve_max
        reserve_max = reserve_grenze(x)
        vorher = zahl(w.zustand(r.vorher), 0)
        bis_ts = zahl(w.attribut(r.bis, "timestamp"), 0)
        grenze_ts = w.jetzt().timestamp() + zahl(max_tage, 3) * 86400
        soc = zahl(w.zustand(r.soc), -1)
        ziel = zahl(w.zustand(r.ziel), 0)
        halten_soll = max(5, min(ganz(ziel), ganz(soc if soc >= 0 else ziel), reserve_max))
        jetzt = w.jetzt()
        ausgeloest, kontext, einschalten = jetzt, None, w.einschalten() if a.id in ("an", "aus") else None
        if a.id in ("an", "aus", "ziel"):
            ausgeloest = w.geaendert(r.ziel if a.id == "ziel" else r.halten) or jetzt
        if a.id == "aus":
            kontext = w.kontext(r.halten)
        s = Schnappschuss(
            netzladen=netzladen, max_tage=max_tage, reserve_max=reserve_max, an=w.zustand(r.halten) == "on", vorher=vorher,
            bis_ts=bis_ts, grenze_ts=grenze_ts, soc=soc, ziel=ziel,
            halten_soll=halten_soll,
            nachzuholen=self._nachzuholen(zahl(w.zustand(r.reserve), -1), vorher, soc, ziel, halten_soll, reserve_max, netzladen),
            sperre=_schalter(werte.get("s"), e.sperre), ausfall_sensoren=len(r.backup) + len(r.netzstatus),
            merker_an=self._an(w, r.merker), knopf_ts=int(w.jetzt().timestamp()),
            ausgeloest_ts=ausgeloest.timestamp(), minute=jetzt.minute, kontext=kontext,
            eigen=kontext is not None and w.eigen(kontext), laeuft=w.laeuft(), einschalten=einschalten,
            vom_start=a.id == "aus" and w.laeuft() and w.folge(r.halten, einschalten))
        if a.id in ("abgleich", "entlaedt", "ausfall_sofort", "entladen", "bremse_frei") and not s.merker_an:
            return None
        return replace(a, daten=s)

    @staticmethod
    def _nachzuholen(reserve: float, vorher: float, soc: float, ziel: float, soll: int, reserve_max: int, netzladen: bool) -> bool:
        """Zieht der Takt (oder ein Neustart) die Notstromreserve im Halten nach (B-214)? Drei Fälle:
        1. Sie steht noch auf dem Wert von vorher: Das erste Anheben kam nicht an. Ausnahme (B-243): Ohne Netzladen begann das Halten genau
           auf dieser Höhe, „vorher“ trägt dann eine Nachkommastelle (``_vorher_merken``).
        2. Sie steht mehr als 1 Punkt über dem Ziel: Das Senken kam nicht an. Verglichen mit dem Ziel, nicht mit dem Ladestand, sonst ginge
           sie mit dem Eigenverbrauch nach unten.
        3. Sie steht zu tief, der Akku hat mehr – nur mit Netzladen, sonst bleibt es beim Stand vom Beginn. Und nur nahe am Ziel oder ab
           10 Punkten: Zeigt der Sensor mehr als der Wechselrichter, lädt der nach jedem Anheben nach, und das schaukelte sich hoch.
        Nie angehoben wird, solange der Ladestand nicht lesbar ist: Sonst stünde das Ziel als Reserve da, und er lüde aus dem Netz."""
        oben = min(ganz(ziel), reserve_max)
        if reserve < 0 or ziel < 5:
            return False
        if reserve > oben + 1:
            return True
        if reserve <= vorher:
            return soc >= 0 and soll > ganz(vorher) and (netzladen or vorher == ganz(vorher))
        return netzladen and soc >= 0 and reserve + 1 < soll and (soll >= oben - 5 or soll - reserve >= 10)

    # ---- Hilfen -----------------------------------------------------------------------------------------------------

    def _melde(self, anlass: str, titel: str, text: Callable[[Any], str], s: Schnappschuss | None = None) -> Meldung:
        """Mit ``s``: Knöpfe „Jetzt beenden“ und Seite; ohne (Meldungen zum Ende und „nicht gestartet“): keine Knöpfe.
        ``titel``: Schlüssel, ``text``: baut ihn aus einer Tabelle – einmal in der ganzen Sprache, einmal fürs Logbuch."""
        sp = self.e.sprache
        knoepfe = (knopf_halten(s.knopf_ts, sp), *knopf_link(self.url, sp)) if s is not None else ()
        return Meldung(anlass, self.t[titel], text(self.t), knoepfe, self.url, (self.tl[titel], text(self.tl)))

    def _log(self, text: str) -> Logbuch:
        return Logbuch(self.tl["log"], text, self.r.halten)

    @staticmethod
    def _bis_txt(w: Welt, s: Schnappschuss, t: Any) -> str:
        """„Halten bis“ von jetzt, höchstens die längste erlaubte Zeit."""
        return zeit_text(w, min(s.bis_ts, s.grenze_ts), t["datum"])

    def _modus(self, w: Welt, option: str) -> Aufruf:
        return Aufruf("input_select.select_option", self.r.modus, {"option": option})

    def _bis_setzen(self, ts: float) -> Aufruf:
        return Aufruf("input_datetime.set_datetime", self.r.bis, {"timestamp": ganz(ts)})

    def _steuermodus_fertig(self, w: Welt) -> bool:
        """``storage_mode_entity in ['', none] or states(storage_mode_entity) not in [...]``"""
        r = self.r
        return r.steuermodus in ("", None) or w.zustand(r.steuermodus) not in ("charge_from_grid", "discharge_to_grid", *FEHLT)

    def _seit_modus(self, w: Welt) -> float:
        """Sekunden seit dem letzten Wechsel des Akku-Modus."""
        seit = w.geaendert(self.r.modus)
        return (w.jetzt() - seit).total_seconds() if seit is not None else float("inf")

    @staticmethod
    def _von_anderen(a: Ausloeser, s: Schnappschuss, bis_ts: float) -> bool:
        """„aus“ zählt, wenn eine Person ausschaltet oder jemand anderes vor „Halten bis“ (B-079) – auch eine andere Automation, etwa der
        Knopf „Jetzt beenden“ (B-187). Das eigene Ausschalten zählt nicht: Misslang das Zurückschreiben, stünde sonst gleich ein zweites
        Ende mit zweiter Meldung an."""
        return a.user_id is not None or (s.ausgeloest_ts < bis_ts and not s.eigen)

    def _lief_schon(self, w: HaltenWelt, s: Schnappschuss) -> bool:
        """„Laden aus Netz“ lief beim Ausschalten schon – sonst hat es seither jemand gewählt, und es bleibt. 5 s Spielraum: Der eigene
        Start setzt es vielleicht gerade noch. Keiner bei gleicher Herkunft: Dieselbe Automation hat ausgeschaltet und danach das Laden
        gewählt, dann will sie laden (B-187). Hat ein gescheiterter Start ausgeschaltet, endet nur das Laden, das zu ihm gehört (B-277)."""
        seit = w.geaendert(self.r.modus)
        spielraum = 0 if w.kontext(self.r.modus) == s.kontext else 5
        return (seit is not None and seit.timestamp() - s.ausgeloest_ts < spielraum
                and (not s.vom_start or w.folge(self.r.modus, s.einschalten)))

    def _reserve_gleich(self, w: Welt, wert: Any) -> bool:
        return ganz(zahl(w.zustand(self.r.reserve), -1), -1) == ganz(wert)

    def _vorher_merken(self, w: Welt, s: Schnappschuss, ok: bool, halten: int) -> Lauf:
        """Ohne Netzladen auf der Höhe von „vorher“ begonnen und angekommen: mit „,4“ merken, damit der Takt das nicht für ein verlorenes
        Anheben hält (B-243). Sonst die ganze Zahl, auch wenn ein späteres Anheben nicht ankam."""
        jetzt = zahl(w.zustand(self.r.vorher), 0)
        v = ganz(jetzt)
        neu = v + (0.4 if ok and not s.netzladen and halten <= v < min(ganz(s.ziel), s.reserve_max) else 0)
        if jetzt >= 5 and jetzt != neu:
            yield Aufruf("input_number.set_value", self.r.vorher, {"value": neu}, weiter=True)

    def _skript(self) -> Lauf:
        if self.e.skript:
            yield Aufruf(self.e.skript)

    def _auf_auto(self, w: Welt) -> Lauf:
        """Entladesperre lösen: „auto“ schreiben, bis der Wechselrichter sie nicht mehr zeigt (höchstens 5-mal), dann das Skript."""
        r, e = self.r, self.e
        i = 0
        while True:
            i += 1
            yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_auto}, weiter=True)
            yield Warte(lambda: w.zustand(r.steuermodus) not in (e.opt_sperren, *FEHLT), 10)
            if w.zustand(r.steuermodus) == e.opt_sperren and i < 5:
                yield Pause(i * 10)
            if w.zustand(r.steuermodus) != e.opt_sperren or i >= 5:
                break
        if w.zustand(r.steuermodus) == e.opt_auto:
            yield Pause(3)
            yield from self._skript()

    def _geloest(self, w: Welt) -> bool:
        """Keine Entladesperre mehr, und es kann auch keine mehr nachkommen (B-183)."""
        r = self.r
        return (w.zustand(r.steuermodus) not in (self.e.opt_sperren, *FEHLT)
                and not (w.zustand(r.steuermodus) == "charge_from_grid" and w.zustand(r.modus) == AUTOMATIK and self._seit_modus(w) < 900))

    # ---- Ablauf -----------------------------------------------------------------------------------------------------

    def lauf(self, w: HaltenWelt, a: Ausloeser) -> Lauf:
        s: Schnappschuss = a.daten
        r = self.r
        sperre, nur_lauf = s.sperre, False
        if a.id == "an":
            # Neu gelesen, nicht aus dem Schnappschuss: Hat der Start gewartet, ginge sonst eine inzwischen geänderte Feineinstellung verloren
            werte = self._werte(w)
            nur_lauf = werte.get("e") == w.zustand(r.bis) and zahl(w.zustand(r.ziel), 0) > s.reserve_max
            sperre = sperre or nur_lauf
            if "e" in werte:
                yield Aufruf("input_text.set_value", r.werte, {"value": _json({k: v for k, v in werte.items() if k != "e"})}, weiter=True)
            if not sperre:
                yield from self._alte_sperre(w)
        s = yield from self._auf_ladestand(w, a, s, sperre, nur_lauf)
        if s is None:
            return
        # choose: der erste passende Zweig
        if self._an(w, r.merker) or (a.id == "an" and sperre and zahl(w.zustand(r.vorher), 0) < 5 and not self._an(w, r.ladesperre)):
            yield from self._ueber_sperre(w, a, s, sperre)
            return
        jetzt = w.jetzt().timestamp()
        modus = w.zustand(r.modus)
        # Es lief gerade ein Ende vor der Zeit (Stromausfall, „Entladen“)? Dann ist das Ausschalten schon erledigt. Es hat „Laden aus Netz“
        # immer schon beendet: Lädt der Akku noch, hat jemand anderes ausgeschaltet.
        erledigt = s.laeuft and (modus == ENTLADEN or (self._ausfall(w) and modus != LADEN))
        if ((a.id == "aus" and s.vorher >= 5 and (a.user_id is not None or not erledigt)
             and (self._von_anderen(a, s, s.bis_ts) or (s.vom_start and s.ausgeloest_ts < s.bis_ts)))
                or (a.id == "ende" and s.an)
                or (a.id == "bis" and s.an and s.bis_ts <= jetzt + 60)
                or (a.id == "ausfall" and s.an)
                or (a.id == "geladen" and s.an and a.neu == ENTLADEN)
                or (a.id == "start" and ((s.an and jetzt >= s.bis_ts) or (not s.an and s.vorher >= 5)))
                or (a.id == "nachholen" and ((s.an and s.bis_ts > 0 and jetzt >= s.bis_ts + 60) or (not s.an and s.vorher >= 5)))
                or s.fehlstart):
            yield from self._beenden(w, a, s, nur_lauf)
            return
        if a.id == "an":
            yield from self._start(w, a, s)
            return
        # Start verloren: neu geladen, während er noch wartete – der Schalter ist an, aber nichts ist gemerkt und nichts wird gehalten. Ein
        # Start, der noch in der Schlange steht, ist jünger als der Takt.
        seit = w.geaendert(r.halten)
        if (a.id in ("start", "nachholen") and s.an and w.zustand(r.halten) == "on" and ist_zahl(w.zustand(r.vorher))
                and zahl(w.zustand(r.vorher), 0) < 5 and not self._an(w, r.merker)
                and (a.id == "start" or (seit is not None and seit.timestamp() < s.ausgeloest_ts))):
            yield Aufruf("input_boolean.turn_off", r.halten)
            yield self._melde("fehler", "titel_nicht", lambda t: t["w_unterbrochen"])
            return
        if (s.an and s.vorher >= 5 and jetzt < s.bis_ts - 60 and (
                (a.id == "geladen" and a.neu == AUTOMATIK)
                or (a.id == "ziel" and modus == AUTOMATIK)
                or (a.id == "bis" and modus == AUTOMATIK and s.bis_ts > s.grenze_ts)
                or (a.id in ("nachholen", "start") and modus == AUTOMATIK and s.nachzuholen))):
            yield from self._halten(w, a, s)
            return
        if a.id == "bis" and s.an and s.bis_ts > s.grenze_ts:
            yield self._bis_setzen(s.grenze_ts)

    # ---------- Ladestand gerade nicht lesbar (B-238) ----------

    def _neues_ziel(self, w: Welt, a: Ausloeser, s: Schnappschuss) -> bool:
        """Wurde das Ziel seit dem Auslösen noch einmal geändert? Dann kommt dafür ein eigener Lauf."""
        seit = w.geaendert(self.r.ziel)
        return a.id == "ziel" and seit is not None and seit.timestamp() > s.ausgeloest_ts

    def _soc_noetig(self, w: Welt, a: Ausloeser, s: Schnappschuss, sperre: bool) -> bool:
        """Fehlt der Ladestand gerade da, wo er gebraucht wird? Nicht beim Sperren ohne Netzladen und nicht, wenn das neue Ziel höchstens so
        hoch ist wie die Reserve jetzt (dann sinkt sie nur)."""
        r = self.r
        vorher, bis = zahl(w.zustand(r.vorher), 0), zahl(w.attribut(r.bis, "timestamp"), 0)
        sperrt = self._an(w, r.merker) or (a.id == "an" and sperre and vorher < 5 and not self._an(w, r.ladesperre))
        da = ist_zahl(w.zustand(r.soc)) if sperrt else s.soc >= 0
        if da or w.zustand(r.halten) != "on" or w.jetzt().timestamp() >= bis - 60:
            return False
        ziel, reserve = ganz(zahl(w.zustand(r.ziel), 0)), zahl(w.zustand(r.reserve), -1)
        if a.id == "an":
            return (s.netzladen or not sperrt) and bis > w.jetzt().timestamp() + 300
        if a.id == "geladen":
            return not sperrt and w.zustand(r.modus) == AUTOMATIK and vorher >= 5 and min(ziel, s.reserve_max) > reserve
        if a.id == "ziel" and w.zustand(r.modus) == AUTOMATIK:
            return s.netzladen if sperrt else vorher >= 5 and (ziel if s.netzladen else min(ziel, s.reserve_max)) > reserve
        return False

    def _auf_ladestand(self, w: Welt, a: Ausloeser, s: Schnappschuss, sperre: bool, nur_lauf: bool) -> Lauf:
        """Fällt der Ladestand kurz aus (byd_hvs ab 0.9.0: 20–40 s bei jeder gescheiterten Abfrage, nach einem Neustart bis rund 2,5 min), bis
        zu 3 min warten. Schalter, Stromausfall, „Halten bis“ und ein neueres Ziel beenden das Warten, ein anderer Akku-Modus auch – beim
        Start nur „Entladen“. Gibt den Schnappschuss für den Rest des Laufs zurück (nach dem Warten mit den Werten von jetzt) oder None,
        wenn der Lauf hier endet."""
        r = self.r
        bis = lambda: zahl(w.attribut(r.bis, "timestamp"), 0)  # noqa: E731
        noetig = self._soc_noetig(w, a, s, sperre)
        modus_start = w.zustand(r.modus)
        if noetig:
            yield Warte(lambda: (ist_zahl(w.zustand(r.soc)) or w.zustand(r.halten) != "on"
                                 or (w.zustand(r.modus) != modus_start and (a.id != "an" or w.zustand(r.modus) == ENTLADEN))
                                 or w.jetzt().timestamp() >= bis() - 60 or self._neues_ziel(w, a, s) or self._ausfall(w)), 180)
            s = replace(s, gewartet=True, modus_start=modus_start, soc=zahl(w.zustand(r.soc), -1), ziel=zahl(w.zustand(r.ziel), 0),
                        bis_ts=bis(), grenze_ts=w.jetzt().timestamp() + zahl(s.max_tage, 3) * 86400)
        zu_ende = noetig and w.jetzt().timestamp() >= bis() - 60
        an, modus, vorher = w.zustand(r.halten) == "on", w.zustand(r.modus), zahl(w.zustand(r.vorher), 0)
        seit_modus = w.geaendert(r.modus)
        # Wurde ausgelöst, während der Start noch wartete, war „vorher“ da noch leer – jetzt ist es gemerkt
        s = replace(s, schon_dabei=a.id == "ziel" and s.vorher < 5 and vorher >= 5,
                    vorher=vorher if s.vorher < 5 and a.id in ("ziel", "bis", "geladen", "ende", "ausfall") else s.vorher,
                    laden_vorbei=(noetig and a.id == "an" and modus_start != ENTLADEN and modus == AUTOMATIK
                                  and seit_modus is not None and seit_modus.timestamp() > s.ausgeloest_ts))
        # „Halten bis“ ist beim Warten auf jetzt gestellt worden (so brechen auch Zeitplan, Winter-Schonung und Ausgleichs-Halten ab): Der
        # Lauf dazu wartet schon und beendet
        if zu_ende and a.id == "an" and an:
            return None
        if noetig and a.id == "an" and modus_start != ENTLADEN and modus == ENTLADEN and an:  # gilt, der Start findet nicht statt
            yield Aufruf("input_boolean.turn_off", r.halten)
            yield self._melde("ende", "titel_nicht", lambda t: t["w_entladen"])
            return None
        # B-271: Der Start scheitert, und es steht noch die Reserve vom Halten davor: Es wurde aus- und gleich wieder eingeschaltet, und der
        # Lauf „aus“ hat an diesen Start übergeben. Dann stellt dieser Lauf sie selbst zurück (``_beenden``), mit einer Meldung. Hält oder
        # räumt die Entladesperre auf (Merker an), kümmert sich ``_ueber_sperre``.
        if a.id == "an" and an and vorher >= 5 and not self._an(w, r.merker):
            fehlstart = ("soc" if noetig and s.soc < 0
                         else "bis" if s.bis_ts <= w.jetzt().timestamp() + (60 if noetig else 300) else "")
            if fehlstart:
                s = replace(s, fehlstart=fehlstart, fehlwert=w.zustand(r.soc), vorher=vorher)
                yield Aufruf("input_boolean.turn_off", r.halten)
                return s
        if not (noetig and s.soc < 0):
            return s
        # Inzwischen ausgeschaltet, abgelaufen, Akku-Modus oder Ziel noch einmal geändert oder Stromausfall: Darum kümmert sich der nächste Lauf
        melden = an and (a.id == "an" or (modus == modus_start and not zu_ende and not self._neues_ziel(w, a, s) and not self._ausfall(w)))
        if a.id == "an" and an:  # ein „Laden aus Netz“, das schon lief, bleibt
            yield Aufruf("input_boolean.turn_off", r.halten)
        if melden:
            res = zahl(w.zustand(r.reserve), -1)
            if a.id == "an":
                text = "w_start"
            elif a.id == "geladen":
                text = "w_bleibt" if res > s.vorher else "w_nicht"
            else:
                text = "w_ziel_sperre" if self._an(w, r.merker) else "w_ziel"
            yield self._melde("fehler", "titel_nicht" if a.id == "an" else "titel", lambda t: t[text].format(
                ist=w.zustand(r.soc), res=ganz(zahl(w.zustand(r.reserve), 0)), sperre=t["w_sperre"] if nur_lauf else ""))
        return None

    # ---------- Start über die Notstromreserve, aber die Sperre vom letzten Lauf steht noch (B-206) ----------

    def _alte_sperre(self, w: Welt) -> Lauf:
        """Am Ende des letzten Laufs ließ sich die Entladesperre nicht lösen (Merker noch an). Zuerst lösen, sonst ginge sie auf diesen Lauf
        über, den vielleicht der Zeitplan gestartet hat. Gelingt es nicht, bleibt der Merker an: ``_ueber_sperre`` meldet es."""
        r, e = self.r, self.e
        if not (w.zustand(r.halten) == "on" and r.steuermodus not in ("", None) and self._an(w, r.merker)):
            return
        # lesbar, und die Akku-Steuerung schreibt gerade nichts (wie beim Ende)
        yield Warte(lambda: (w.zustand(r.steuermodus) not in FEHLT
                             and (w.zustand(r.steuermodus) != e.opt_sperren or w.zustand(r.modus) == AUTOMATIK)
                             and not (w.zustand(r.steuermodus) == "charge_from_grid" and w.zustand(r.modus) == AUTOMATIK)), 60)
        # „auto“ auch dann einmal schreiben, wenn es schon dasteht: Die Entlade-Rate kann noch auf 0 % stehen
        if w.zustand(r.steuermodus) == e.opt_sperren or (w.zustand(r.steuermodus) == e.opt_auto and w.zustand(r.modus) == AUTOMATIK):
            yield from self._auf_auto(w)
        if self._geloest(w):
            yield Aufruf("input_boolean.turn_off", r.merker)

    # ---------- Halten über die Entladesperre (Modbus) ----------

    def _ueber_sperre(self, w: HaltenWelt, a: Ausloeser, s: Schnappschuss, sperre: bool) -> Lauf:  # noqa: C901 – folgt dem Blueprint
        r, e, tl = self.r, self.e, self.tl
        m_an = w.zustand(r.halten) == "on"
        m_merker = self._an(w, r.merker)
        m_bis = zahl(w.attribut(r.bis, "timestamp"), 0)
        m_grenze = w.jetzt().timestamp() + zahl(s.max_tage, 3) * 86400
        m_modus = w.zustand(r.modus)
        m_soc = zahl(w.zustand(r.soc), -1)
        m_ziel = zahl(w.zustand(r.ziel), 0)
        m_wr_da = r.steuermodus not in ("", None)
        m_ausfall = self._ausfall(w)
        m_bis_ts = min(m_bis, m_grenze)
        warnsatz = "warn_ja" if s.ausfall_sensoren > 0 else "warn_nein"
        jetzt = w.jetzt().timestamp()
        if not m_an:
            fall = "ende" if m_merker else "nichts"
        elif m_ausfall:
            fall = "ende"
        elif a.id == "an":
            fall = "start"
        elif not m_merker:
            fall = "nichts"
        elif m_modus == ENTLADEN or jetzt >= m_bis or (a.id == "bis" and m_bis <= jetzt + 60):
            fall = "ende"
        elif a.id == "bis" and m_bis > m_grenze:
            fall = "begrenzen"
        elif m_modus != AUTOMATIK:
            fall = "nichts"
        elif a.id == "ziel" and s.netzladen and m_soc >= 0 and m_soc < m_ziel - 0.5:
            fall = "laden"
        elif a.id == "geladen":
            fall = "halten"
        elif a.id == "entlaedt":
            fall = "entlaedt"
        else:
            fall = "abgleich"
        if fall == "nichts":
            return
        if fall == "begrenzen":
            yield self._bis_setzen(m_grenze)
            return
        if fall == "laden":
            yield self._modus(w, LADEN)
            return

        # ---- Ende (Uhrzeit, Schalter aus, Stromausfall, „Entladen“ gewählt) bzw. Aufräumen ----
        if fall == "ende":
            nachgeholt = not m_an and (a.id != "aus" or s.vom_start)
            # Das Ende selbst: der erste Lauf (Schalter noch an), Ausschalten durch andere oder ein Neustart. Bleibt der Merker an,
            # kommen die wartenden Läufe gleich noch einmal hier vorbei: Die warten und warnen dann nicht noch einmal.
            erstes = m_an or a.id == "start" or (a.id == "aus" and not s.vom_start and self._von_anderen(a, s, m_bis))
            if not m_an:
                grund = "aus"
            elif m_ausfall:
                grund = "ausfall"
            elif m_modus == ENTLADEN:
                grund = "entladen"
            elif a.id == "start":
                grund = "start"
            else:
                grund = "zeit"
            umgestellt = m_modus == LADEN and (m_an or (a.id == "aus" and self._lief_schon(w, s)))
            if umgestellt:
                yield self._modus(w, AUTOMATIK)
            # Ausgeschaltet: gleich sichern, nicht erst nach dem Lösen – sonst liefe das Halten nach einem Absturz dazwischen wieder an. Der
            # Merker steht noch, der Lauf „start“ löst damit. Erst nach dem Umstellen: „Halten aus, Modus noch Laden aus Netz“ wäre ein halber
            # Stand (B-251)
            if not m_an and erstes and a.id == "aus":
                yield SICHERN
            if m_wr_da and not m_ausfall and (umgestellt or a.id in ("geladen", "entladen")):
                yield Warte(lambda: w.zustand(r.steuermodus) != e.opt_sperren, 60)
            # „Automatik“, aber der Wechselrichter zeigt noch „Laden aus Netz“: Die Akku-Steuerung stellt ihn gerade um, vielleicht auf die
            # Sperre, die sie am Ziel direkt setzt (B-183). Abwarten, was kommt; der Schalter geht vorher aus, dann löst sie ihre Sperre
            # selbst wieder. Nur 15 Minuten nach dem Moduswechsel, danach kommt keine Sperre mehr. Beim Schreiben kurz nicht verfügbar
            # heißt „noch nicht fertig“, nicht „gesperrt“.
            if m_wr_da and (erstes or a.id == "abgleich") and w.zustand(r.steuermodus) in FEHLT:
                yield Warte(lambda: w.zustand(r.steuermodus) not in FEHLT, 15)
            laedt_noch = (m_wr_da and w.zustand(r.modus) == AUTOMATIK and w.zustand(r.steuermodus) == "charge_from_grid"
                          and self._seit_modus(w) < 900)
            if laedt_noch and erstes:
                if m_an and w.zustand(r.halten) == "on":
                    yield Aufruf("input_boolean.turn_off", r.halten)
                yield Warte(lambda: (w.zustand(r.steuermodus) not in ("charge_from_grid", *FEHLT)
                                     or w.zustand(r.modus) != AUTOMATIK), 60)
                # Hing ihre Sperre, kommt sie vielleicht erst nach ihrem „auto“ an: bis zu 10 s darauf warten (B-217)
                yield Warte(lambda: w.zustand(r.steuermodus) == e.opt_sperren or w.zustand(r.modus) != AUTOMATIK, 10)
                yield Warte(lambda: w.zustand(r.steuermodus) != e.opt_sperren, 15)
            sperre_steht = m_wr_da and w.zustand(r.steuermodus) == e.opt_sperren
            if sperre_steht:
                yield from self._auf_auto(w)
            if (m_merker and m_wr_da and not sperre_steht and w.zustand(r.steuermodus) == e.opt_auto
                    and w.zustand(r.modus) == AUTOMATIK):
                yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_auto}, weiter=True)
                yield Pause(3)
                yield from self._skript()
            if m_wr_da and w.zustand(r.steuermodus) in FEHLT:
                yield Warte(lambda: w.zustand(r.steuermodus) not in FEHLT, 15)
            frei = not m_wr_da or self._geloest(w)
            if m_merker and frei:
                yield Aufruf("input_boolean.turn_off", r.merker)
            if m_an and not laedt_noch and w.zustand(r.halten) == "on":  # vor der Meldung (ab 1.73.2, B-175)
                yield Aufruf("input_boolean.turn_off", r.halten)
            if erstes or (m_merker and frei):  # auch das Ende gleich sichern
                yield SICHERN
            # Melden: das Ende einmal; misslungenes Lösen sofort, danach im Takt nur zur vollen und halben Stunde
            seit = w.geaendert(r.halten)
            if (frei or erstes or (a.id in ("abgleich", "bremse_frei") and (s.minute if a.id == "abgleich" else w.jetzt().minute) % 30 < 5
                                   and seit is not None and (w.jetzt() - seit).total_seconds() > 600)):
                ist = w.zustand(r.steuermodus)
                if not frei:
                    text = "s_laedt" if ist == "charge_from_grid" else "s_nicht_frei" if ist == e.opt_sperren else "s_vielleicht"
                elif not nachgeholt:
                    text = "s_frei"
                else:
                    text = "s_nachgeholt" if sperre_steht else "s_auto" if ist == e.opt_auto else "s_weg"
                yield self._melde("ende" if frei else "fehler", "titel_ende", lambda t: t[text].format(
                    grund=t["s_grund"][grund], geloest=t["s_geloest"] if m_merker else "",
                    akku=t["s_akku"].format(soc=runden(zahl(w.zustand(r.soc), 0))) if ist_zahl(w.zustand(r.soc)) else "",
                    ist=ist, opt=e.opt_auto, modus=t["modi"].get(w.zustand(r.modus), w.zustand(r.modus))))
            return

        # ---- Start ----
        if fall == "start":
            ist = w.zustand(r.steuermodus)
            if m_bis <= w.jetzt().timestamp() + (60 if s.gewartet else 300):
                hindernis = "h_zukunft"
            elif not m_wr_da:
                hindernis = "h_wr"
            elif ist in FEHLT:
                hindernis = "h_lesbar"
            elif not sperre:
                hindernis = "h_alt"
            elif e.opt_sperren not in (w.attribut(r.steuermodus, "options") or []):
                hindernis = "h_option"
            elif r.merker in ("", None) or w.zustand(r.merker) in FEHLT:
                hindernis = "h_merker"
            else:
                hindernis = ""
            if hindernis != "":
                yield Aufruf("input_boolean.turn_off", r.halten)
                yield self._melde("fehler", "titel_nicht", lambda t: t[hindernis].format(
                    bis=zeit_text(w, m_bis, t["datum"]), ist=ist, opt=e.opt_sperren, merker=r.merker))
                return
            if m_bis > m_grenze:
                yield self._bis_setzen(m_grenze)
            yield Aufruf("input_boolean.turn_on", r.merker)
            # Gleich sichern (B-251), aber nicht, wenn erst geladen wird: Das wäre ein halber Stand (Halten an, Laden noch nicht gewählt). Dann
            # sichert die Akku-Steuerung alles zusammen, bevor sie den Wechselrichter umstellt
            if s.laden_vorbei or m_modus == LADEN or not (s.netzladen and m_soc >= 0 and m_soc < m_ziel - 0.5):
                yield SICHERN
            if s.laden_vorbei:  # nicht noch einmal laden, der Auslöser „geladen“ hält gleich danach
                return
            if s.netzladen and m_soc >= 0 and m_soc < m_ziel - 0.5:
                if m_modus != LADEN:
                    yield self._modus(w, LADEN)
                yield self._melde("start", "titel", lambda t: t["s_start"].format(
                    ziel=ganz(m_ziel), bis=zeit_text(w, m_bis_ts, t["datum"]), opt=e.opt_sperren, warn=t[warnsatz],
                    begrenzt=t["begrenzt"].format(tage=ganz(s.max_tage)) if m_bis > m_grenze else ""), s)
                return
            if m_modus == LADEN:
                yield self._modus(w, AUTOMATIK)
                return
            if m_modus == ENTLADEN:
                yield self._modus(w, AUTOMATIK)

        # ---- Sperren (Start, nach dem Laden) bzw. Abgleich alle 5 Minuten ----
        if not m_wr_da:
            return
        gewechselt = fall == "halten" or (fall == "start" and ENTLADEN in (m_modus, s.modus_start))
        frisch = fall in ("start", "halten")
        if gewechselt:
            yield Warte(lambda: (w.zustand(r.halten) != "on" or self._ausfall(w)
                                 or w.zustand(r.steuermodus) not in ("charge_from_grid", "discharge_to_grid", *FEHLT)), 180)
        # Beim Auslösen war noch eine Reserve gemerkt: Der Lauf davor hat sie gerade erst über den Web-Zugang zurückgestellt (B-237)
        if gewechselt or (fall == "start" and s.vorher >= 5):
            yield Warte(lambda: w.zustand(r.halten) != "on" or self._ausfall(w), 20)
        ist = w.zustand(r.steuermodus)
        bremse = self._an(w, r.bremse)
        seit = w.geaendert(r.modus)
        ruhig = w.gibt_es(r.modus) and seit is not None and (w.jetzt() - seit).total_seconds() > 120
        weiter = (w.zustand(r.halten) == "on" and w.zustand(r.modus) == AUTOMATIK
                  and w.jetzt().timestamp() < zahl(w.attribut(r.bis, "timestamp"), 0) - 60 and not self._ausfall(w))
        if not weiter:
            return
        if bremse:
            if ist != e.opt_sperren:
                yield self._log(tl["s_bremse"].format(ist=ist))
            return
        if (not frisch and fall != "entlaedt"
                and (ist == e.opt_sperren or not ruhig or ist in ("charge_from_grid", "discharge_to_grid", *FEHLT))):
            return
        i = 0
        while True:
            i += 1
            yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_sperren}, weiter=True)
            yield Warte(lambda: w.zustand(r.steuermodus) == e.opt_sperren or w.zustand(r.modus) != AUTOMATIK, 10)
            if w.zustand(r.steuermodus) != e.opt_sperren and i < 5 and w.zustand(r.halten) == "on" and w.zustand(r.modus) == AUTOMATIK:
                yield Warte(lambda: w.zustand(r.halten) != "on" or w.zustand(r.modus) != AUTOMATIK, i * 10)
            if (w.zustand(r.steuermodus) == e.opt_sperren or i >= 5 or w.zustand(r.halten) != "on"
                    or w.zustand(r.modus) != AUTOMATIK):
                break
        # Akku-Modus gewechselt oder ausgeschaltet: Der nächste Lauf übernimmt, keine Meldung, dass es hält (B-184)
        if w.zustand(r.modus) != AUTOMATIK or w.zustand(r.halten) != "on":
            return
        ok = w.zustand(r.steuermodus) == e.opt_sperren
        stand = runden(zahl(w.zustand(r.soc), 0))
        leistung = {"p": w.zustand(r.leistung) if r.leistung else "unknown",
                    "einheit": w.attribut(r.leistung, "unit_of_measurement") or "W"}
        if not frisch:
            if fall == "entlaedt":
                text = tl["s_log_entlaedt"].format(**leistung)
            elif ok and a.id == "bremse_frei":
                text = tl["s_log_frei"].format(ist=ist)
            elif ok:
                text = tl["s_log_ok"].format(ist=ist)
            else:
                text = tl["s_log_nein"].format(ist=w.zustand(r.steuermodus))
            yield self._log(text)
        if (frisch or fall == "entlaedt" or a.id not in ("abgleich", "bremse_frei")
                or (w.jetzt().minute % 30 < 5 and not (ok and a.id == "bremse_frei"))):
            anlass = "halten" if ok and fall != "entlaedt" else "fehler"

            def haelt(t: Any) -> str:
                bis = zeit_text(w, m_bis_ts, t["datum"])
                if fall == "entlaedt":
                    return t["s_entlaedt"].format(opt=e.opt_sperren, **leistung)
                if ok and frisch:
                    vor = t["vor_ziel"] if a.id == "geladen" and m_soc >= 0 and stand < m_ziel - 0.5 else ""
                    hat = t["s_stand"].format(stand=ganz(stand)) if ist_zahl(w.zustand(r.soc)) else t["s_stand_ohne"]
                    return t["s_haelt"].format(vor=vor, stand=hat, bis=bis, warn=t[warnsatz])
                if ok:
                    return t["s_wieder"].format(ist=ist, bis=bis)
                return t["s_nicht"].format(opt=e.opt_sperren, ist=w.zustand(r.steuermodus))

            yield self._melde(anlass, "titel", haelt, s)

    # ---------- Beenden über die Notstromreserve; Zurückschreiben nachholen ----------

    def _beenden(self, w: HaltenWelt, a: Ausloeser, s: Schnappschuss, nur_lauf: bool = False) -> Lauf:
        r, rest = self.r, s.fehlstart != ""  # rest: gescheiterter Start räumt auf (B-271)
        # Der Takt beendet, wenn die Uhrzeit verpasst wurde (Automation gerade aus oder neu geladen), frühestens 1 Minute danach (B-216)
        verpasst = a.id == "nachholen" and s.an and w.zustand(r.halten) == "on"
        # Hat dieser Lauf gewartet: inzwischen schon alles beendet und zurückgestellt (auch von einem gescheiterten Start, B-271), oder
        # „Halten bis“ verlängert?
        if (((s.an or (a.id in ("aus", "nachholen", "start") and s.vorher >= 5)) and w.zustand(r.halten) != "on" and zahl(w.zustand(r.vorher), 0) < 5)
                or (verpasst and w.jetzt().timestamp() < zahl(w.attribut(r.bis, "timestamp"), 0))):
            return
        if a.id == "aus":
            grund = "aus"
        elif a.id in ("ende", "bis"):
            grund = "zeit"
        elif a.id == "ausfall":
            grund = "ausfall"
        elif a.id == "geladen":
            grund = "geladen"
        elif a.id == "start" and s.an:
            grund = "start"
        else:
            grund = "verpasst" if verpasst else "sonst"
        stop_charge = a.id in ("aus", "ende", "bis", "ausfall") or (a.id == "start" and s.an) or verpasst
        umgestellt = stop_charge and w.zustand(r.modus) == LADEN and (a.id != "aus" or self._lief_schon(w, s))
        if umgestellt:
            yield self._modus(w, AUTOMATIK)
        if a.id == "aus":  # wie bei der Entladesperre; „vorher“ steht noch, der Lauf „start“ stellt damit zurück (B-251)
            yield SICHERN
        if s.vorher >= 5 and ((umgestellt and a.id != "ausfall") or a.id == "geladen" or (rest and self._seit_modus(w) < 20)):
            yield Warte(lambda: (r.steuermodus in ("", None)
                                 or (w.zustand(r.modus) == AUTOMATIK
                                     and w.zustand(r.steuermodus) not in ("charge_from_grid", "discharge_to_grid", *FEHLT))
                                 or (w.zustand(r.modus) == ENTLADEN and w.zustand(r.steuermodus) == "discharge_to_grid")
                                 or (w.zustand(r.modus) == LADEN and w.zustand(r.steuermodus) == "charge_from_grid")), 180)
            yield Pause(20)
        # Während des Wartens wieder eingeschaltet → der neue Start übernimmt, „vorher“ bleibt gemerkt (ab 1.45.1, B-085; ab 1.74.0 auch
        # beim Nachholen, B-179). Steht die Reserve schon auf „vorher“ (beim Laden wird sie noch nicht angehoben), ist nichts zurückzustellen:
        # „vorher“ auf 0, damit der neue Start seinen Weg frei wählt (B-237)
        if (a.id == "aus" or rest or not s.an or (a.id == "nachholen" and not verpasst)) and w.zustand(r.halten) == "on":
            vorher = zahl(w.zustand(r.vorher), 0)
            if vorher >= 5 and self._reserve_gleich(w, vorher):
                yield Aufruf("input_number.set_value", r.vorher, {"value": 0})
            return
        if s.vorher >= 5:
            # Nach einem Neustart ist fronius_modbus vielleicht noch nicht da: Home Assistant verwirft den Befehl dann ohne Fehler
            yield Warte(lambda: ist_zahl(w.zustand(r.reserve)), 60)
            yield Aufruf("number.set_value", r.reserve, {"value": ganz(s.vorher)}, weiter=True)
            yield Warte(lambda: self._reserve_gleich(w, s.vorher), 120)
        ok = s.vorher < 5 or self._reserve_gleich(w, s.vorher)
        if ok and s.vorher >= 5:
            yield Aufruf("input_number.set_value", r.vorher, {"value": 0})
        # vor der Meldung (ab 1.73.2, B-175); nur, wenn er beim Auslösen an war – sonst wartet schon ein neuer Start (B-179), ebenso, wenn
        # der Takt nur noch die Reserve nachholt
        if a.id != "aus" and not rest and s.an and (a.id != "nachholen" or verpasst) and w.zustand(r.halten) == "on":
            yield Aufruf("input_boolean.turn_off", r.halten)
        if (a.id != "nachholen" and not s.vom_start) or ok or verpasst:
            yield SICHERN
            if rest:
                def warum(t: Any) -> str:
                    if s.fehlstart == "soc":
                        return t["w_start"].format(ist=s.fehlwert, sperre=t["w_sperre"] if nur_lauf else "")
                    return t["h_zukunft"].format(bis=zeit_text(w, s.bis_ts, t["datum"]))
                yield self._melde("fehler", "titel_nicht", lambda t: t["r_rest_ok" if ok else "r_rest_nein"].format(
                    warum=warum(t), v=ganz(s.vorher), res=w.zustand(r.reserve)))
                return
            if not ok:
                text = "r_nein"
            elif (a.id == "nachholen" and not verpasst) or (a.id == "start" and not s.an) or s.vom_start:
                text = "r_nachgeholt"
            else:
                text = "r_ok" if s.vorher >= 5 else "r_ok_ohne"
            yield self._melde("ende" if ok else "fehler", "titel_ende", lambda t: t[text].format(
                grund=t["r_grund"][grund], v=ganz(s.vorher), res=w.zustand(r.reserve),
                akku=t["r_akku"].format(soc=runden(s.soc)) if s.soc >= 0 else ""))

    # ---------- Start über die Notstromreserve ----------

    def _start(self, w: Welt, a: Ausloeser, s: Schnappschuss) -> Lauf:
        r = self.r
        # Lief vorher ein anderer Lauf (Warteschlange), stammt der Schnappschuss vom Auslösen – Schalter und „vorher“
        # frisch lesen (ab 1.45.1, B-085)
        if w.zustand(r.halten) != "on":
            return
        s = replace(s, vorher=zahl(w.zustand(r.vorher), 0))
        if s.bis_ts <= w.jetzt().timestamp() + (60 if s.gewartet else 300):
            yield Aufruf("input_boolean.turn_off", r.halten)
            yield self._melde("fehler", "titel_nicht",
                              lambda t: t["h_zukunft"].format(bis=zeit_text(w, s.bis_ts, t["datum"])))
            return
        if s.vorher < 5 and not ist_zahl(w.zustand(r.reserve)):
            yield Aufruf("input_boolean.turn_off", r.halten)
            yield self._melde("fehler", "titel_nicht", lambda t: t["r_nicht_lesbar"].format(res=w.zustand(r.reserve)))
            return
        if s.bis_ts > s.grenze_ts:
            yield self._bis_setzen(s.grenze_ts)
        if s.vorher < 5:
            yield Aufruf("input_number.set_value", r.vorher, {"value": max(5, ganz(zahl(w.zustand(r.reserve), 5), 5))})
        # wie bei der Entladesperre: gleich sichern, aber keinen halben Stand (B-251)
        if s.laden_vorbei or w.zustand(r.modus) == LADEN or not (s.netzladen and s.soc >= 0 and s.soc < s.ziel - 0.5):
            yield SICHERN
        if s.laden_vorbei:
            return
        if s.netzladen and s.soc >= 0 and s.soc < s.ziel - 0.5:
            if w.zustand(r.modus) != LADEN:
                yield self._modus(w, LADEN)
            yield self._melde("start", "titel", lambda t: t["r_start"].format(
                ziel=ganz(s.ziel), bis=self._bis_txt(w, s, t),
                bei=t["r_bei"].format(max=s.reserve_max) if ganz(s.ziel) > s.reserve_max else "",
                begrenzt=t["begrenzt"].format(tage=ganz(s.max_tage)) if s.bis_ts > s.grenze_ts else ""), s)
            return
        if w.zustand(r.modus) == LADEN:
            yield self._modus(w, AUTOMATIK)
            return
        # sofort halten
        if ENTLADEN in (w.zustand(r.modus), s.modus_start):
            yield self._modus(w, AUTOMATIK)
            yield Warte(lambda: self._steuermodus_fertig(w), 180)
            yield Pause(20)
            if w.zustand(r.halten) != "on":
                return
        halten = max(5, min(ganz(s.ziel), ganz(s.soc if s.soc >= 0 else s.ziel), s.reserve_max))
        yield Aufruf("number.set_value", r.reserve, {"value": halten}, weiter=True)
        yield Warte(lambda: self._reserve_gleich(w, halten), 120)
        ok = self._reserve_gleich(w, halten)
        hoch = not ok and halten > 95 and ist_zahl(w.zustand(r.reserve))
        gekappt = halten < min(ganz(s.ziel), ganz(s.soc if s.soc >= 0 else s.ziel))

        def text(t: Any) -> str:
            if not ok:
                return t["r_nicht"].format(h=halten, res=w.zustand(r.reserve),
                                           hoch=t["r_hoch"].format(h=halten) if hoch else t["r_nicht_hoch"])
            rest = t["r_gekappt"].format(soc=runden(s.soc), h=halten) if gekappt else t["r_weiter"]
            return t["r_haelt_start"].format(h=halten, bis=self._bis_txt(w, s, t), rest=rest)

        yield from self._vorher_merken(w, s, ok, halten)
        yield self._melde("halten" if ok else "fehler", "titel", text, s)

    # ---------- Laden beendet (Ziel, Höchstdauer, von Hand) → halten; Ziel geändert; nachholen ----------

    def _vorbei(self, w: Welt) -> bool:
        """Inzwischen ausgeschaltet, beendet, abgelaufen oder ein anderer Akku-Modus?"""
        r = self.r
        return (w.zustand(r.halten) != "on" or zahl(w.zustand(r.vorher), 0) < 5 or w.zustand(r.modus) != AUTOMATIK
                or w.jetzt().timestamp() >= zahl(w.attribut(r.bis, "timestamp"), 0) - 60)

    def _halten(self, w: Welt, a: Ausloeser, s: Schnappschuss) -> Lauf:
        r = self.r
        if a.id == "bis":
            yield self._bis_setzen(s.grenze_ts)
            return
        # Hat dieser Lauf gewartet, kann das Halten inzwischen beendet sein (z. B. Stromausfall): nicht wieder anheben, „vorher“ steht auf 0,
        # und niemand stellte die Reserve zurück (B-179)
        if self._vorbei(w):
            return
        halten = max(5, min(ganz(s.ziel), ganz(s.soc if s.soc >= 0 else s.ziel), s.reserve_max))
        if s.schon_dabei and self._reserve_gleich(w, halten):  # Der Start hat das neue Ziel beim Warten schon übernommen
            return
        nachholen = a.id in ("nachholen", "start")
        # Der Takt kann mitten in das Schreiben eines anderen Laufs gefallen sein: mit der Reserve von jetzt noch einmal prüfen, sonst käme zu
        # „Hält …“ gleich noch „Nachgeholt: Hält …“ (B-214)
        if nachholen:
            res, oben = zahl(w.zustand(r.reserve), -1), min(ganz(s.ziel), s.reserve_max)
            if res < 0 or (s.vorher < res <= oben + 1 and res + 1 >= s.halten_soll) or (s.soc < 0 and res <= oben + 1):
                return
        if a.id == "ziel" and s.netzladen and s.soc >= 0 and s.soc < s.ziel - 0.5:
            yield self._modus(w, LADEN)
            return
        if a.id == "geladen":
            yield Warte(lambda: self._steuermodus_fertig(w), 180)
            yield Pause(20)
            if self._vorbei(w):
                return
        # Der Takt hebt auch an, wenn das Laden vor dem Ziel endete und seither die Sonne geladen hat
        davor = zahl(w.zustand(r.reserve), -1)
        zieht_nach = nachholen and ganz(s.vorher) < ganz(zahl(w.zustand(r.reserve), 0)) < halten
        yield Aufruf("number.set_value", r.reserve, {"value": halten}, weiter=True)
        yield Warte(lambda: self._reserve_gleich(w, halten), 120)
        ok = self._reserve_gleich(w, halten)
        steht = zahl(w.zustand(r.reserve), 0)
        hoch = not ok and halten > 95 and ist_zahl(w.zustand(r.reserve))
        gekappt = halten < min(ganz(s.ziel), ganz(s.soc if s.soc >= 0 else s.ziel))
        # Was der Takt nicht nachholt (siehe ``_nachzuholen``): Anheben ohne Netzladen oder bei kleinem Abstand weit unter dem Ziel, und
        # Senken, wenn die Reserve höchstens 1 Punkt über dem Ziel steht. Dann hilft nur, das Ziel noch einmal zu ändern
        res, oben = ganz(zahl(w.zustand(r.reserve), davor), -1), min(ganz(s.ziel), s.reserve_max)
        nur_ziel = ((ganz(s.vorher) < res < halten and (not s.netzladen or (halten < oben - 5 and halten - res < 10)))
                    or halten < res <= oben + 1)

        def text(t: Any) -> str:
            if not ok:
                satz = t["r_zu_hoch"] if steht > halten else t["r_nicht"]
                return (satz.format(h=halten, res=w.zustand(r.reserve), hoch=t["r_hoch"].format(h=halten) if hoch else t["r_nicht_hoch"])
                        + (t["r_ziel"] if nur_ziel else t["r_15"]))
            vor = t["vor_ziel"] if a.id == "geladen" and 0 <= s.soc < s.ziel - 0.5 else ""
            nach = t["nachgezogen"] if zieht_nach else t["nachgeholt"] if nachholen else ""
            gek = " " + t["r_gekappt"].format(soc=runden(s.soc), h=halten) if gekappt else ""
            return t["r_haelt"].format(vor=vor, nach=nach, h=halten, bis=self._bis_txt(w, s, t), gekappt=gek)

        yield from self._vorher_merken(w, s, ok, halten)
        if ok or a.id not in ("nachholen", "start"):
            yield self._melde("halten" if ok else "fehler", "titel", text, s)
