"""Laden & Halten ohne Home Assistant – Baustein 1 (Z-032 im Backlog 2.0).

Übertragen aus dem Blueprint ``fronius_akku_laden_halten(.yaml/_en.yaml)`` des Karten-Pakets 1.x, Stand v1.73.2. Ziel
ist dasselbe Verhalten, nicht ein besseres. Der Prüfstand ``dev/s1/`` fährt Blueprint und Ablauf durch dieselben
Szenarien (die des 1.x-Tests ``test_laden_halten.py``) und vergleicht alles, was geschrieben und gemeldet wird (S-1).

Zwei Wege zu halten, wie im Blueprint:
- **Notstromreserve** (Vorgabe): Beim Start die bisherige Reserve merken, ggf. erst aus dem Netz laden (über den
  Akku-Modus der Akku-Steuerung), dann die Reserve auf den erreichten Stand setzen; am Ende zurückschreiben.
- **Entladesperre** (Einstellung ``sperre``): Steuermodus „Entladen sperren“ über Modbus, alle 5 Minuten geprüft, am
  Ende mit Kontrolle gelöst. Welcher Weg gilt, sagt der Merker (geht beim Start an).

**Wie Home Assistant (mode: queued):** Die obersten Variablen und die Bedingung werden beim Auslösen gerechnet
(``schnappschuss``), nicht erst, wenn der Lauf an die Reihe kommt. Alles in den Zweigen liest den Zustand dann neu.
Ab 1.45.1 (B-085) liest der Start Schalter und „vorher“ frisch, und ein Ende nach „aus“ hört auf, wenn Laden & Halten
während seines Wartens wieder eingeschaltet wurde – sonst schaltete es den neuen Start am Schluss wieder aus, und die
Reserve blieb oben. Ab 1.47.1 (B-088) setzt der Auslöser „bremse_frei“ die Entladesperre 10 s nach dem Lösen der
Lade-Bremse wieder (wie der Abgleich, aber ohne Meldung, wenn es gelingt). Ab 1.73.2 (B-175) schaltet sich Laden & Halten
erst aus und meldet dann.

**Bewusste Abweichungen:**
- Knöpfe und Link in der Meldung (``knoepfe``, ``url``, ab Baustein 5) gehen mit der Meldung an den Treiber; er hängt
  sie an, wenn die Meldung an die Companion-App geht. „Jetzt beenden“ führt der Ablauf „Knöpfe in Meldungen“ aus.
- „Von einer Automation geschaltet“ (``parent_id``): Der Treiber gibt jedem eigenen Schreiben eine ``parent_id``. In HA
  fehlt sie bei Läufen aus Zeit-Auslösern; bis v1.44.5 löste deshalb das eigene Ausschalten des Blueprints nach
  misslungenem Zurückschreiben einen zweiten Ende-Lauf aus (doppelte Fehlermeldung). Seit v1.44.6 (B-079) zählt „aus“
  in 1.x nur, wenn eine Person ausschaltet oder es vor „Halten bis“ geschieht – das gilt hier genauso, beide melden
  jetzt einmal (dev/test_halten_ha.mjs Fall 6e und 9).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
import json
import re
from typing import Any

from .ablauf import (
    FEHLT,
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
        "s_frei": "Beendet ({grund}).{geloest} Akku {soc} %.",
        "s_geloest": " Entladesperre gelöst.",
        "s_nicht_frei": "Beendet ({grund}), aber der Speicher-Steuermodus steht noch auf „{ist}“ – das Entladen ist weiter "
                        "gesperrt. Wechselrichter bzw. fronius_modbus prüfen; neuer Versuch alle 5 Minuten.",
        "h_zukunft": "„Halten bis“ ({bis}) liegt nicht in der Zukunft.",
        "h_wr": "Für „Halten über Entladesperre“ ist die Entität „Speicher-Steuermodus“ nicht eingetragen.",
        "h_lesbar": "Der Speicher-Steuermodus ist nicht lesbar ({ist}). Läuft fronius_modbus?",
        "h_option": "Der Speicher-Steuermodus kennt die Option „{opt}“ nicht.",
        "h_merker": "Der Helfer für den Merker „hält über Entladesperre“ fehlt ({merker}) – in der Karte unter „Helfer anlegen“.",
        "s_start": "Lädt aus dem Netz bis {ziel} % und sperrt dann das Entladen bis {bis} (Speicher-Steuermodus „{opt}“).{begrenzt} {warn}",
        "begrenzt": " („Halten bis“ auf {tage} Tage begrenzt.)",
        "s_bremse": "wartet mit der Entladesperre: Die Lade-Bremse greift ein (Steuermodus „{ist}“)",
        "s_log_entlaedt": "Akku entlädt trotz Entladesperre ({p} W) – Sperre neu geschrieben",
        "s_log_ok": "Entladesperre neu gesetzt (Steuermodus stand auf „{ist}“)",
        "s_log_frei": "Lade-Bremse gelöst – Entladesperre wieder gesetzt (Steuermodus stand auf „{ist}“)",
        "s_log_nein": "Entladesperre nicht gesetzt (Steuermodus „{ist}“)",
        "s_entlaedt": "Achtung: Der Steuermodus steht auf „{opt}“, aber der Akku entlädt seit 5 Minuten ({p} W). Die Sperre "
                      "wurde neu geschrieben. Bleibt es dabei, wirkt sie an diesem Wechselrichter nicht – Laden & Halten "
                      "beenden oder den Wechselrichter prüfen.",
        "vor_ziel": "Laden vor dem Ziel beendet – ",
        "s_haelt": "{vor}Hält {stand} % bis {bis} (Entladen gesperrt). Der Akku entlädt sich bis dahin nicht, das Haus nimmt "
                   "den Strom aus dem Netz; Sonne darf weiter laden. {warn}",
        "s_wieder": "Die Entladesperre war nicht mehr gesetzt (Steuermodus „{ist}“) und wurde neu gesetzt. Hält weiter bis {bis}.",
        "s_nicht": "Achtung: Der Speicher-Steuermodus ließ sich nicht auf „{opt}“ stellen (steht auf „{ist}“). Der Akku wird "
                   "gerade NICHT gehalten. Wechselrichter bzw. fronius_modbus prüfen; neuer Versuch alle 5 Minuten.",
        "r_grund": {"aus": "ausgeschaltet", "zeit": "Zeit abgelaufen",
                    "ausfall": "Stromausfall erkannt – der Wechselrichter gibt den Akku im Notstrom frei",
                    "geladen": "„Entladen“ gewählt", "start": "Zeit während eines Neustarts abgelaufen", "sonst": "nachgeholt"},
        "r_nachgeholt": "Notstromreserve nachträglich wieder auf {v} % gestellt.",
        "r_ok": "Beendet ({grund}). Notstromreserve wieder {v} %, Akku {soc} %.",
        "r_ok_ohne": "Beendet ({grund}).",
        "r_nein": "Beendet ({grund}), aber die Notstromreserve steht noch auf {res} % statt {v} % – der Akku wird weiter "
                  "gehalten. Neuer Versuch alle 15 Minuten.",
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
        "r_nicht": "Achtung: Die Notstromreserve wurde nicht auf {h} % gesetzt (steht auf {res} %). Der Akku wird gerade "
                   "NICHT gehalten{hoch} Wechselrichter bzw. Web-Zugang von fronius_modbus prüfen.",
        "r_hoch": ". Möglicherweise nimmt der Wechselrichter {h} % nicht an – dann die „Höchste Notstromreserve“ wieder auf "
                  "95 % stellen (Feineinstellungen von Laden & Halten). Sonst",
        "r_nicht_hoch": " –",
        "r_15": " Neuer Versuch alle 15 Minuten.",
    },
    "en": {
        "datum": "%d %b %H:%M",
        "titel": "Battery – charge & hold",
        "titel_ende": "Battery – charge & hold ended",
        "titel_nicht": "Battery – charge & hold not started",
        "log": "Battery charge & hold",
        "warn_ja": "In a power outage the automation releases the block; whether the inverter also releases the battery in "
                   "backup operation without Home Assistant has not been tested.",
        "warn_nein": "WARNING: no sensors for a power outage are entered – in a power outage the discharge block stays. "
                     "Whether the inverter releases the battery in backup operation anyway has not been tested.",
        "s_grund": {"aus": "switched off", "ausfall": "power outage detected", "entladen": "“Entladen” selected",
                    "start": "time ran out during a restart", "zeit": "time is up"},
        "s_nachgeholt": "Discharge block released afterwards – the battery may discharge again.",
        "s_frei": "Ended ({grund}).{geloest} Battery {soc} %.",
        "s_geloest": " Discharge block released.",
        "s_nicht_frei": "Ended ({grund}), but the storage control mode is still on “{ist}” – discharging is still blocked. "
                        "Check the inverter or fronius_modbus; retrying every 5 minutes.",
        "h_zukunft": "“Hold until” ({bis}) is not in the future.",
        "h_wr": "For “Hold via discharge block” the entity “Storage control mode” is not set.",
        "h_lesbar": "The storage control mode cannot be read ({ist}). Is fronius_modbus running?",
        "h_option": "The storage control mode does not know the option “{opt}”.",
        "h_merker": "The helper for the flag “holding via discharge block” is missing ({merker}) – see “Create helpers” in the card.",
        "s_start": "Charging from the grid to {ziel} %, then blocks discharging until {bis} (storage control mode “{opt}”).{begrenzt} {warn}",
        "begrenzt": " (“Hold until” limited to {tage} days.)",
        "s_bremse": "waiting with the discharge block: the charge brake is intervening (control mode “{ist}”)",
        "s_log_entlaedt": "battery discharges despite the discharge block ({p} W) – block written again",
        "s_log_ok": "discharge block set again (control mode was “{ist}”)",
        "s_log_frei": "charge brake released – discharge block set again (control mode was “{ist}”)",
        "s_log_nein": "discharge block not set (control mode “{ist}”)",
        "s_entlaedt": "Warning: the control mode is “{opt}”, but the battery has been discharging for 5 minutes ({p} W). The "
                      "block was written again. If it stays that way, it has no effect on this inverter – end charge & hold "
                      "or check the inverter.",
        "vor_ziel": "Charging ended before the target – ",
        "s_haelt": "{vor}Holding {stand} % until {bis} (discharging blocked). The battery does not discharge until then, the "
                   "house takes its power from the grid; the sun may still charge. {warn}",
        "s_wieder": "The discharge block was no longer set (control mode “{ist}”) and was set again. Still holding until {bis}.",
        "s_nicht": "Warning: the storage control mode could not be set to “{opt}” (it is “{ist}”). The battery is NOT being "
                   "held right now. Check the inverter or fronius_modbus; retrying every 5 minutes.",
        "r_grund": {"aus": "switched off", "zeit": "time is up",
                    "ausfall": "power outage detected – the inverter releases the battery in backup operation",
                    "geladen": "“Entladen” selected", "start": "time ran out during a restart", "sonst": "caught up"},
        "r_nachgeholt": "Backup reserve set back to {v} % afterwards.",
        "r_ok": "Ended ({grund}). Backup reserve back to {v} %, battery {soc} %.",
        "r_ok_ohne": "Ended ({grund}).",
        "r_nein": "Ended ({grund}), but the backup reserve is still {res} % instead of {v} % – the battery is still being "
                  "held. Retrying every 15 minutes.",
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
        "r_nicht": "Warning: the backup reserve was not set to {h} % (it is {res} %). The battery is NOT being held right "
                   "now{hoch} check the inverter or the web access of fronius_modbus.",
        "r_hoch": ". The inverter may not accept {h} % – in that case set the “Highest backup reserve” back to 95 % (fine "
                  "settings of Charge & hold). Otherwise",
        "r_nicht_hoch": " –",
        "r_15": " Retrying every 15 minutes.",
    },
}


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
    leistung: str | None = None  # Akku-Leistung (W)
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
    sperre: bool
    ausfall_sensoren: int
    merker_an: bool
    ladesperre_an: bool
    knopf_ts: int = 0  # Zeit des Auslösens: „Jetzt beenden“ gilt 12 h ab da (``now().timestamp() | int`` im Blueprint)
    ausgeloest_ts: float = 0.0  # Zeit des Auslösens = ``trigger.to_state.last_changed`` beim Zustands-Auslöser (B-079)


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
            AufZustand("bis", (r.bis,)),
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
        p = zahl(w.zustand(r.leistung), 0) if r.leistung not in ("", None) else 0
        return (self._an(w, r.merker) and r.steuermodus not in ("", None) and w.zustand(r.steuermodus) == e.opt_sperren
                and (p if e.vorzeichen == "discharge" else 0 - p) > 150)

    # ---- Schnappschuss beim Auslösen (oberste Variablen und Bedingung) ----------------------------------------------

    def _werte(self, w: Welt) -> dict:
        t = w.zustand(self.r.werte) if self.r.werte else "unknown"
        if not WERTE_MUSTER.match(t):
            return {}
        v = json.loads(t)
        return v if isinstance(v, dict) else {}

    def schnappschuss(self, w: Welt, a: Ausloeser) -> Ausloeser | None:
        """Der Auslöser mit den Variablen von jetzt – oder None, wenn die Bedingung des Blueprints nicht passt."""
        r, e = self.r, self.e
        werte = self._werte(w)
        netzladen = _schalter(werte.get("n"), e.netzladen)
        v = werte.get("t")
        max_tage = min(max(float(v), 1), 14) if _zahlwert(v) else e.max_tage
        v = werte.get("o")
        x = v if _zahlwert(v) else e.reserve_max
        reserve_max = min(max(ganz(zahl(x, 95)), 50), 100)
        vorher = zahl(w.zustand(r.vorher), 0)
        bis_ts = zahl(w.attribut(r.bis, "timestamp"), 0)
        grenze_ts = w.jetzt().timestamp() + zahl(max_tage, 3) * 86400
        soc = zahl(w.zustand(r.soc), -1)
        ziel = zahl(w.zustand(r.ziel), 0)
        s = Schnappschuss(
            netzladen=netzladen, max_tage=max_tage, reserve_max=reserve_max, an=w.zustand(r.halten) == "on", vorher=vorher,
            bis_ts=bis_ts, grenze_ts=grenze_ts, soc=soc, ziel=ziel,
            halten_soll=max(5, min(ganz(ziel), ganz(soc if soc >= 0 else ziel), reserve_max)),
            sperre=_schalter(werte.get("s"), e.sperre), ausfall_sensoren=len(r.backup) + len(r.netzstatus),
            merker_an=self._an(w, r.merker), ladesperre_an=self._an(w, r.ladesperre), knopf_ts=int(w.jetzt().timestamp()),
            ausgeloest_ts=w.jetzt().timestamp())
        if a.id in ("abgleich", "entlaedt", "ausfall_sofort", "entladen", "bremse_frei") and not s.merker_an:
            return None
        return replace(a, daten=s)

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

    def _reserve_gleich(self, w: Welt, wert: Any) -> bool:
        return ganz(zahl(w.zustand(self.r.reserve), -1), -1) == ganz(wert)

    def _skript(self) -> Lauf:
        if self.e.skript:
            yield Aufruf(self.e.skript)

    # ---- Ablauf -----------------------------------------------------------------------------------------------------

    def lauf(self, w: Welt, a: Ausloeser) -> Lauf:
        s: Schnappschuss = a.daten
        r = self.r
        # choose: der erste passende Zweig
        if (self._an(w, r.merker)) or (a.id == "an" and s.sperre and s.vorher < 5 and not s.ladesperre_an):
            yield from self._ueber_sperre(w, a, s)
            return
        jetzt = w.jetzt().timestamp()
        # „aus“ zählt nur, wenn eine Person ausschaltet oder jemand vor „Halten bis“ (ab 1.44.6, B-079)
        if ((a.id == "aus" and s.vorher >= 5 and a.eltern is None
             and (a.user_id is not None or s.ausgeloest_ts < s.bis_ts))
                or (a.id == "ende" and s.an)
                or (a.id == "bis" and s.an and s.bis_ts <= jetzt + 60)
                or (a.id == "ausfall" and s.an)
                or (a.id == "geladen" and s.an and a.neu == ENTLADEN)
                or (a.id == "start" and ((s.an and jetzt >= s.bis_ts) or (not s.an and s.vorher >= 5)))
                or (a.id == "nachholen" and not s.an and s.vorher >= 5)):
            yield from self._beenden(w, a, s)
            return
        if a.id == "an":
            yield from self._start(w, a, s)
            return
        modus = w.zustand(r.modus)
        if (s.an and s.vorher >= 5 and jetzt < s.bis_ts - 60 and (
                (a.id == "geladen" and a.neu == AUTOMATIK)
                or (a.id == "ziel" and modus == AUTOMATIK)
                or (a.id == "bis" and modus == AUTOMATIK and s.bis_ts > s.grenze_ts)
                or (a.id in ("nachholen", "start") and modus == AUTOMATIK and ist_zahl(w.zustand(r.reserve))
                    and zahl(w.zustand(r.reserve), 0) <= s.vorher and s.halten_soll > ganz(s.vorher)))):
            yield from self._halten(w, a, s)
            return
        if a.id == "bis" and s.an and s.bis_ts > s.grenze_ts:
            yield self._bis_setzen(s.grenze_ts)

    # ---------- Halten über die Entladesperre (Modbus) ----------

    def _ueber_sperre(self, w: Welt, a: Ausloeser, s: Schnappschuss) -> Lauf:  # noqa: C901 – folgt dem Blueprint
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
            nachgeholt = not m_an and a.id != "aus"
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
            umgestellt = (m_an or a.id == "aus") and m_modus == LADEN
            if umgestellt:
                yield self._modus(w, AUTOMATIK)
            if m_wr_da and not m_ausfall and (umgestellt or a.id in ("geladen", "entladen")):
                yield Warte(lambda: w.zustand(r.steuermodus) != e.opt_sperren, 60)
            sperre_steht = m_wr_da and w.zustand(r.steuermodus) == e.opt_sperren
            if sperre_steht:
                i = 0
                while True:
                    i += 1
                    yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_auto}, weiter=True)
                    yield Warte(lambda: w.zustand(r.steuermodus) != e.opt_sperren, 10)
                    if w.zustand(r.steuermodus) == e.opt_sperren and i < 5:
                        yield Pause(i * 10)
                    if w.zustand(r.steuermodus) != e.opt_sperren or i >= 5:
                        break
                if w.zustand(r.steuermodus) == e.opt_auto:
                    yield Pause(3)
                    yield from self._skript()
            if (m_merker and m_wr_da and not sperre_steht and w.zustand(r.steuermodus) == e.opt_auto
                    and w.zustand(r.modus) == AUTOMATIK):
                yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_auto}, weiter=True)
                yield Pause(3)
                yield from self._skript()
            frei = not m_wr_da or w.zustand(r.steuermodus) not in (e.opt_sperren, *FEHLT)
            if m_merker and frei:
                yield Aufruf("input_boolean.turn_off", r.merker)
            if m_an and w.zustand(r.halten) == "on":  # vor der Meldung (ab 1.73.2, B-175)
                yield Aufruf("input_boolean.turn_off", r.halten)
            if frei or a.id not in ("abgleich", "bremse_frei") or w.jetzt().minute % 30 < 5:
                def ende(t: Any) -> str:
                    if frei and nachgeholt:
                        return t["s_nachgeholt"]
                    if frei:
                        return t["s_frei"].format(grund=t["s_grund"][grund], geloest=t["s_geloest"] if m_merker else "",
                                                  soc=runden(zahl(w.zustand(r.soc), 0)))
                    return t["s_nicht_frei"].format(grund=t["s_grund"][grund], ist=w.zustand(r.steuermodus))

                yield self._melde("ende" if frei else "fehler", "titel_ende", ende)
            return

        # ---- Start ----
        if fall == "start":
            ist = w.zustand(r.steuermodus)
            if m_bis <= w.jetzt().timestamp() + 300:
                hindernis = "h_zukunft"
            elif not m_wr_da:
                hindernis = "h_wr"
            elif ist in FEHLT:
                hindernis = "h_lesbar"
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
        gewechselt = fall == "halten" or (fall == "start" and m_modus == ENTLADEN)
        frisch = fall in ("start", "halten")
        if gewechselt:
            yield Warte(lambda: (w.zustand(r.halten) != "on" or self._ausfall(w)
                                 or w.zustand(r.steuermodus) not in ("charge_from_grid", "discharge_to_grid", *FEHLT)), 180)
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
            yield Warte(lambda: w.zustand(r.steuermodus) == e.opt_sperren, 10)
            if w.zustand(r.steuermodus) != e.opt_sperren and i < 5 and w.zustand(r.halten) == "on":
                yield Pause(i * 10)
            if w.zustand(r.steuermodus) == e.opt_sperren or i >= 5 or w.zustand(r.halten) != "on":
                break
        ok = w.zustand(r.steuermodus) == e.opt_sperren
        stand = runden(zahl(w.zustand(r.soc), 0))
        if not frisch:
            if fall == "entlaedt":
                text = tl["s_log_entlaedt"].format(p=w.zustand(r.leistung) if r.leistung else "unknown")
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
                    return t["s_entlaedt"].format(opt=e.opt_sperren, p=w.zustand(r.leistung) if r.leistung else "unknown")
                if ok and frisch:
                    vor = t["vor_ziel"] if a.id == "geladen" and m_soc >= 0 and stand < m_ziel - 0.5 else ""
                    return t["s_haelt"].format(vor=vor, stand=ganz(stand), bis=bis, warn=t[warnsatz])
                if ok:
                    return t["s_wieder"].format(ist=ist, bis=bis)
                return t["s_nicht"].format(opt=e.opt_sperren, ist=w.zustand(r.steuermodus))

            yield self._melde(anlass, "titel", haelt, s)

    # ---------- Beenden über die Notstromreserve; Zurückschreiben nachholen ----------

    def _beenden(self, w: Welt, a: Ausloeser, s: Schnappschuss) -> Lauf:
        r = self.r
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
            grund = "sonst"
        stop_charge = a.id in ("aus", "ende", "bis", "ausfall") or (a.id == "start" and s.an)
        umgestellt = stop_charge and w.zustand(r.modus) == LADEN
        if umgestellt:
            yield self._modus(w, AUTOMATIK)
        if s.vorher >= 5 and ((umgestellt and a.id != "ausfall") or a.id == "geladen"):
            yield Warte(lambda: (r.steuermodus in ("", None)
                                 or (w.zustand(r.modus) == AUTOMATIK
                                     and w.zustand(r.steuermodus) not in ("charge_from_grid", "discharge_to_grid", *FEHLT))
                                 or (w.zustand(r.modus) == ENTLADEN and w.zustand(r.steuermodus) == "discharge_to_grid")
                                 or (w.zustand(r.modus) == LADEN and w.zustand(r.steuermodus) == "charge_from_grid")), 180)
            yield Pause(20)
        # Während des Wartens wieder eingeschaltet → der neue Start übernimmt, „vorher“ bleibt gemerkt (ab 1.45.1, B-085)
        if a.id == "aus" and w.zustand(r.halten) == "on":
            return
        if s.vorher >= 5:
            yield Aufruf("number.set_value", r.reserve, {"value": ganz(s.vorher)}, weiter=True)
            yield Warte(lambda: self._reserve_gleich(w, s.vorher), 120)
        ok = s.vorher < 5 or self._reserve_gleich(w, s.vorher)
        if ok and s.vorher >= 5:
            yield Aufruf("input_number.set_value", r.vorher, {"value": 0})
        if a.id != "aus" and w.zustand(r.halten) == "on":  # vor der Meldung (ab 1.73.2, B-175)
            yield Aufruf("input_boolean.turn_off", r.halten)
        if a.id != "nachholen" or ok:
            if a.id == "nachholen" or (a.id == "start" and not s.an):
                text = "r_nachgeholt"
            else:
                text = "r_nein" if not ok else "r_ok" if s.vorher >= 5 else "r_ok_ohne"
            yield self._melde("ende" if ok else "fehler", "titel_ende", lambda t: t[text].format(
                grund=t["r_grund"][grund], v=ganz(s.vorher), soc=runden(s.soc), res=w.zustand(r.reserve)))

    # ---------- Start über die Notstromreserve ----------

    def _start(self, w: Welt, a: Ausloeser, s: Schnappschuss) -> Lauf:
        r = self.r
        # Lief vorher ein anderer Lauf (Warteschlange), stammt der Schnappschuss vom Auslösen – Schalter und „vorher“
        # frisch lesen (ab 1.45.1, B-085)
        if w.zustand(r.halten) != "on":
            return
        s = replace(s, vorher=zahl(w.zustand(r.vorher), 0))
        if s.bis_ts <= w.jetzt().timestamp() + 300:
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
        if w.zustand(r.modus) == ENTLADEN:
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

        yield self._melde("halten" if ok else "fehler", "titel", text, s)

    # ---------- Laden beendet (Ziel, Höchstdauer, von Hand) → halten; Ziel geändert; nachholen ----------

    def _halten(self, w: Welt, a: Ausloeser, s: Schnappschuss) -> Lauf:
        r = self.r
        if a.id == "bis":
            yield self._bis_setzen(s.grenze_ts)
            return
        if a.id == "ziel" and s.netzladen and s.soc >= 0 and s.soc < s.ziel - 0.5:
            yield self._modus(w, LADEN)
            return
        halten = max(5, min(ganz(s.ziel), ganz(s.soc if s.soc >= 0 else s.ziel), s.reserve_max))
        if a.id == "geladen":
            yield Warte(lambda: self._steuermodus_fertig(w), 180)
            yield Pause(20)
            if (w.zustand(r.halten) != "on" or w.zustand(r.modus) != AUTOMATIK
                    or w.jetzt().timestamp() >= zahl(w.attribut(r.bis, "timestamp"), 0) - 60):
                return
        yield Aufruf("number.set_value", r.reserve, {"value": halten}, weiter=True)
        yield Warte(lambda: self._reserve_gleich(w, halten), 120)
        ok = self._reserve_gleich(w, halten)
        hoch = not ok and halten > 95 and ist_zahl(w.zustand(r.reserve))
        gekappt = halten < min(ganz(s.ziel), ganz(s.soc if s.soc >= 0 else s.ziel))

        def text(t: Any) -> str:
            if not ok:
                return t["r_nicht"].format(h=halten, res=w.zustand(r.reserve),
                                           hoch=t["r_hoch"].format(h=halten) if hoch else t["r_nicht_hoch"]) + t["r_15"]
            vor = t["vor_ziel"] if a.id == "geladen" and s.soc < s.ziel - 0.5 else ""
            nach = t["nachgeholt"] if a.id in ("nachholen", "start") else ""
            gek = " " + t["r_gekappt"].format(soc=runden(s.soc), h=halten) if gekappt else ""
            return t["r_haelt"].format(vor=vor, nach=nach, h=halten, bis=self._bis_txt(w, s, t), gekappt=gek)

        if ok or a.id not in ("nachholen", "start"):
            yield self._melde("halten" if ok else "fehler", "titel", text, s)
