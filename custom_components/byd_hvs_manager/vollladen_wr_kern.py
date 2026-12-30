"""Vollladen über einen Kostal oder SMA (Z-218): wie weit und wie lange, ohne Home Assistant.

Von Hand endet das Laden aus dem Netz bei 95 % (Kostal) bzw. 90 % (SMA). Nur solange das Vollladen selbst lädt, darf der
Schreib-Takt (``steuern_kern``) darüber hinaus. ``runde`` sagt ihm in jeder Runde, ob das gerade gilt, und ob jetzt Schluss
ist:

- **voll genug:** ab 97 % nimmt der Akku 10 Minuten lang nichts mehr auf. Das BMS bleibt manchmal bei 98 oder 99 % stehen.
- **steht:** dasselbe zwischen 95/90 und 97 %. Dann bremst wohl etwas anderes.
- **Sonnenaufgang:** Von selbst lädt 2.0 nur nachts. Wer selbst startet und dabeibleibt, darf es auch am Tag.
- **Zellwerte fehlen**, oder jemand verstellt Ziel oder Eingriff: Dann gelten wieder 95 bzw. 90 %, und der Takt beendet darüber von
  selbst.

Ein ``Lauf`` beginnt, wenn das Vollladen seinen Eingriff einschaltet. Er übersteht das Neuladen der Integration, aber keinen
Neustart von Home Assistant: Danach ist nicht mehr bekannt, bis wann er laufen dürfte, und er endet.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from . import sprachen

VOLL_GENUG_SOC = 97.0  # %, ab hier heißt Stillstand: voll genug
STILL_S = 600.0  # so lange nimmt der Akku nichts mehr auf …
STILL_W = 100.0  # … also weniger als das
LUECKE_S = 120.0  # so lange ohne Runde (Verbindung weg): Der Stillstand zählt von vorn
ZELLE_WEG_S = 120.0  # so lange darf die höchste Zelle nicht lesbar sein
ZELLE_ALT_S = 180.0  # so alt darf ein lesbarer Wert höchstens sein; beim Start höchstens ``ZELLE_WEG_S``
NACHLAUF_S = 60.0  # Akku-Modus steht schon auf „Automatik“, der Befehl läuft noch: so lange kein Ende bei 95/90 %
NACHTS = (22, 4)  # Prüfzeit von … bis … Uhr
END_SOC = 95.0  # ab hier lädt der Akku oft nur noch mit der Endleistung
SPIELRAUM_H = 0.5  # so viel früher als bei Sonnenaufgang soll er fertig sein

# Womit ein Lauf endete, wenn nicht mit 100 % oder von Hand
VOLL_GENUG, STEHT, SONNE, ZELLEN, ZELLE, VERSTELLT, NEUSTART, HAEKCHEN = (
    "voll_genug", "steht", "sonne", "zellen", "zelle", "verstellt", "neustart", "haekchen")
_VORERST = (None, ZELLEN, VERSTELLT)  # sagt nur, warum gerade nicht über 95/90 % geladen wird; alles andere beendet den Lauf

# „hindernis_…“: warum das Vollladen gerade nicht selbst lädt (Erinnerung, Knopf). „ende_…“: angehängt an die Meldung am Ende.
TEXTE: dict[str, tuple[str, str]] = {
    "hindernis_haekchen": (
        "Das Häkchen „2.0 darf den Akku von selbst voll laden“ fehlt (Konfigurieren, Dialog zum Steuern des Wechselrichters).",
        "The tick “2.0 may charge the battery fully by itself” is missing (Configure, dialog for controlling the inverter)."),
    "hindernis_nicht_frei": (
        "2.0 darf den Akku gerade nicht aus dem Netz laden. Was fehlt, steht im Dialog zum Steuern des Wechselrichters.",
        "2.0 may not charge the battery from the grid right now. The dialog for controlling the inverter shows what is missing."),
    "hindernis_gesperrt": ("Die Steuerung des Wechselrichters ist gerade gesperrt. Ihr Sensor zeigt, warum.",
                           "Control of the inverter is locked right now. Its sensor shows why."),
    "hindernis_test": ("Der Gerätetest läuft gerade.", "The device test is running right now."),
    "hindernis_steuerung": ("Die Akku-Steuerung von 2.0 steht nicht auf „Aktiv“, oder eine alte Automation dafür ist noch an.",
                            "Battery control of 2.0 is not set to “Active”, or an old automation for it is still on."),
    "hindernis_zelle": (
        "Die höchste Zellspannung ist nicht lesbar oder kommt seltener als alle 2 Minuten. Ohne sie lädt 2.0 nicht bis 100 %.",
        "The highest cell voltage cannot be read or comes less often than every 2 minutes. Without it 2.0 does not charge to 100 %."),
    "hindernis_soc": ("Der Ladestand ist gerade nicht lesbar.", "The state of charge cannot be read right now."),
    "hindernis_erster_lauf": (
        "Der erste Lauf fehlt noch: Drücke den Knopf „Vollladen jetzt starten (dabeibleiben)“ und bleib dabei, bis der Akku voll "
        "ist. Erst danach lädt 2.0 von selbst.",
        "The first run is still missing: press the button “Start full charge now (stay with it)” and stay with it until the "
        "battery is full. Only then does 2.0 charge by itself."),
    "hindernis_pruefzeit": ("Von selbst lädt 2.0 nur nachts. Stell die Prüfzeit auf eine Uhrzeit von 22 bis 4 Uhr.",
                            "2.0 only charges by itself at night. Set the check time to between 10 pm and 4 am."),
    "hindernis_sonne": ("Bis Sonnenaufgang reicht die Zeit nicht für 100 %. Im Sommer schafft das meist die Sonne.",
                        "There is not enough time until sunrise to reach 100 %. In summer the sun usually manages that."),
    # nur der Knopf
    "hindernis_stufe": ("Das Vollladen steht in 2.0 nicht auf „Aktiv“ (Konfigurieren, Vollladen), oder eine alte Automation dafür "
                        "ist noch an.",
                        "Full charge is not set to “Active” in 2.0 (Configure, Full charge), or an old automation for it is still "
                        "on."),
    "hindernis_laeuft": ("Das Vollladen läuft schon oder räumt noch auf.", "Full charge is already running or still finishing."),
    "hindernis_modus": ("Der Akku-Modus steht nicht auf „Automatik“.", "The battery mode is not set to “Automatic”."),
    "hindernis_halten": ("Laden & Halten läuft oder räumt noch auf.", "Charge & hold is running or still finishing."),
    "hindernis_soc_hoch": (
        "Der Akku ist schon fast voll. Der erste Lauf soll zeigen, wie das Ende verläuft: Starte ihn mit weniger Ladestand.",
        "The battery is almost full already. The first run should show how the end goes: start it with a lower state of charge."),
    "ende_voll_genug": (
        "Der Akku nahm 10 Minuten lang nichts mehr auf, darum war Schluss. So voll wird er gerade.",
        "The battery took in nothing for 10 minutes, so charging stopped. This is as full as it gets right now."),
    "ende_steht": (
        "Der Akku nahm schon unter 97 % 10 Minuten lang nichts mehr auf. Sieh nach, ob ein anderes Programm oder eine eigene Automation "
        "das Laden bremst.",
        "The battery took in nothing for 10 minutes although it was below 97 %. Check whether another program or an automation of "
        "your own limits charging."),
    "ende_sonne": ("Die Sonne ging auf, darum war Schluss.", "The sun rose, so charging stopped."),
    "ende_zellen": ("Die höchste Zellspannung war über 2 Minuten nicht lesbar. Ohne sie lädt 2.0 nicht bis 100 %.",
                    "The highest cell voltage could not be read for more than 2 minutes. Without it 2.0 does not charge to 100 %."),
    "ende_zelle": ("Eine Zelle wurde zu hoch, darum war Schluss.", "One cell got too high, so charging stopped."),
    "ende_verstellt": ("Jemand hat das Ziel oder den Eingriff des Vollladens verstellt. Dann lädt 2.0 nicht bis 100 %.",
                       "Someone changed the target or the intervention of the full charge. 2.0 does not charge to 100 % then."),
    "ende_neustart": ("Home Assistant wurde dabei neu gestartet, darum war Schluss.",
                      "Home Assistant was restarted during the charge, so it stopped."),
    "ende_haekchen": ("Das Häkchen „2.0 darf den Akku von selbst voll laden“ ist weg, darum war Schluss.",
                      "The tick “2.0 may charge the battery fully by itself” is gone, so charging stopped."),
    "gespeichert": ("Der erste Lauf ist gespeichert. Wählst du in der Karte beim Vollladen „Aktiv“, lädt 2.0 ab jetzt von selbst.",
                    "The first run is saved. If you choose “Active” for full charge in the card, 2.0 charges by itself from now on."),
    "zaehlt_nicht": ("Als erster Lauf zählt das noch nicht. Starte ihn bitte noch einmal.",
                     "This does not count as the first run yet. Please start it again."),
}


def text(code: str, sprache: str | bool | None) -> str:
    return sprachen.satz(TEXTE[code], __name__, sprache)


@dataclass
class Lauf:
    """Ein Vollladen, das 2.0 selbst begann. Zeiten ``…_t``: gleichmäßige Uhr."""

    begonnen_t: float
    hand: bool = False  # mit dem Knopf gestartet, jemand ist dabei
    sonne: datetime | None = None  # bis dahin höchstens; None = keine Grenze (``hand``)
    grund: str | None = None  # siehe oben
    takt_code: str | None = None  # Der Schreib-Takt hat den Befehl selbst beendet: sein Endcode
    bis_voll: bool = False  # galt zuletzt
    hoch_soc: float | None = None
    hoch_zelle_v: float | None = None
    vorbei: bool = False  # Der Wächter hat aufgeräumt, es fehlt nur noch seine Meldung
    ende_t: float | None = None  # Akku-Modus steht seither auf „Automatik“
    zelle_t: float = field(default=0.0)  # zuletzt lesbar
    still_t: float | None = None  # nimmt seither nichts auf
    runde_t: float | None = None

    def __post_init__(self) -> None:
        self.zelle_t = self.zelle_t or self.begonnen_t

    def als_dict(self) -> dict[str, Any]:
        """Für die Diagnose."""
        return {"hand": self.hand, "bis": self.sonne.isoformat(timespec="minutes") if self.sonne else None, "grund": self.grund,
                "takt_code": self.takt_code, "bis_voll": self.bis_voll, "hoch_soc": self.hoch_soc, "hoch_zelle_v": self.hoch_zelle_v}


@dataclass(frozen=True)
class Stand:
    """Was in dieser Runde gilt."""

    unser: bool  # Der Befehl kommt von der Akku-Steuerung, Eingriff ist an, Ziel steht auf 100, das Vollladen gilt noch
    automatik: bool  # Akku-Modus steht schon auf „Automatik“
    soc: float | None  # der größere Ladestand von Wechselrichter und BMS
    akku_w: float | None  # minus = laden
    zelle_v: float | None  # höchste Zelle; None = nicht lesbar
    zelle_alter_s: float  # so lange her
    oben_ab: float  # hier endet das Laden sonst
    zeit: datetime


def runde(lauf: Lauf, s: Stand, jetzt: float) -> tuple[bool, str | None]:
    """→ (darf der Takt über 95/90 % laden?, warum jetzt Schluss sein muss)"""
    if s.automatik:  # das Beenden ist schon unterwegs: Bei 100 % soll nicht noch eine Sperre dazukommen
        lauf.ende_t = jetzt if lauf.ende_t is None else lauf.ende_t
        lauf.bis_voll = lauf.bis_voll and jetzt - lauf.ende_t <= NACHLAUF_S
        return lauf.bis_voll, None
    if lauf.vorbei:  # inzwischen lädt jemand anderes
        lauf.bis_voll = False
        return False, None
    if lauf.grund not in _VORERST:
        return lauf.bis_voll, lauf.grund if s.unser else None
    lauf.ende_t = None
    if s.soc is not None:
        lauf.hoch_soc = max(s.soc, lauf.hoch_soc if lauf.hoch_soc is not None else s.soc)
    if s.zelle_v is not None:
        lauf.zelle_t = jetzt
        lauf.hoch_zelle_v = max(s.zelle_v, lauf.hoch_zelle_v if lauf.hoch_zelle_v is not None else s.zelle_v)
    zelle_da = s.zelle_alter_s <= ZELLE_ALT_S if s.zelle_v is not None else jetzt - lauf.zelle_t <= ZELLE_WEG_S
    steht = _steht(lauf, s, jetzt)
    if not s.unser or not zelle_da:
        lauf.bis_voll = False
        lauf.grund = ZELLEN if s.unser else VERSTELLT
        return False, None
    lauf.bis_voll = True
    lauf.grund = (SONNE if lauf.sonne is not None and s.zeit >= lauf.sonne
                  else (VOLL_GENUG if s.soc >= VOLL_GENUG_SOC else STEHT) if steht else None)
    return True, lauf.grund


def _steht(lauf: Lauf, s: Stand, jetzt: float) -> bool:
    """Nimmt der fast volle Akku seit ``STILL_S`` nichts mehr auf? Entlädt er, urteilt der Takt („folgt nicht“)."""
    still = (s.soc is not None and s.soc >= s.oben_ab and s.akku_w is not None and -s.akku_w < STILL_W)
    if not still or (lauf.runde_t is not None and jetzt - lauf.runde_t > LUECKE_S):
        lauf.still_t = None
    lauf.runde_t = jetzt
    if not still:
        return False
    lauf.still_t = jetzt if lauf.still_t is None else lauf.still_t
    return jetzt - lauf.still_t >= STILL_S


def gelungen(lauf: Lauf, soc: float | None) -> bool:
    """Ging der Lauf bis zum Ende? ``soc``: der größte Ladestand, der danach noch dasteht."""
    voll = max((x for x in (lauf.hoch_soc, soc) if x is not None), default=0.0) > 99.5
    return lauf.takt_code is None and (lauf.grund == VOLL_GENUG or (lauf.grund is None and voll))


def nachts(uhr: str) -> bool:
    """Liegt die Prüfzeit „HH:MM“ in der Nacht? (4:00 noch, 4:01 nicht mehr)"""
    stunde, minute = int(uhr[:2]), int(uhr[3:5])
    return stunde >= NACHTS[0] or stunde < NACHTS[1] or (stunde, minute) == (NACHTS[1], 0)


def stunden(soc: float, kapazitaet_kwh: float, leistung_w: float, endleistung_w: float) -> float:
    """So lange braucht das Laden etwa: bis 95 % mit voller Leistung, danach mit der Endleistung, dazu ein Spielraum."""
    wh = max(0.0, 100.0 - soc) / 100 * kapazitaet_kwh * 1000
    oben = min(wh, (100.0 - END_SOC) / 100 * kapazitaet_kwh * 1000)
    return (wh - oben) / leistung_w + oben / min(leistung_w, endleistung_w) + SPIELRAUM_H


def darf_ueber(gelesen: Mapping[str, Any]) -> bool:
    """Für die ``Regeln`` der Hersteller: Lädt gerade das Vollladen selbst, endet das Laden nicht bei 95/90 %."""
    return gelesen.get("bis_voll") is True
