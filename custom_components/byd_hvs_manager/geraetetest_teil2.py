"""Teil 2 der Gerätetests von Kostal und SMA in Home Assistant, ab dem Ende des Vorlaufs.

Was ein Schritt schreibt, ob er überhaupt läuft und wie er zu beurteilen ist, sagen ``kostal_teil2`` und ``sma_teil2`` (ohne
HA). Geschrieben und gemessen wird mit den Hilfen des laufenden Gerätetests ``gt`` (``geraetetest``, ``geraetetest_sma``);
von dort kommen auch Start, Abbruch, Rückweg, Logbuch und Speicher. Verbindungen öffnet dieses Modul selbst keine.

**Höchste Ladeleistung:** Jede Verbindung bekommt nur so viel erlaubt, wie ihr Schritt braucht (500, 1500 oder 3000 W).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.util import dt as dt_util

from . import kostal_geraetetest as KG
from . import kostal_teil2 as K2
from . import sma_geraetetest as SG
from . import sma_teil2 as S2
from . import sprachen
from .sma_befehle import LADEN, LADEN_MIN


def gemessen_text(e: dict[str, Any], text: Callable[[str, str], str], sp: str) -> str:
    """Fürs Logbuch, was nur Einträge von Teil 2 haben: Befund, Rückfall, Sekunden, Vermerk."""
    was = [text(e["code"], sp)] if e.get("code") else []
    if e.get("rueckfall"):
        was.append(text(e["rueckfall"], sp))
    if e.get("zeit_s") is not None:
        was.append(sprachen.satz(("nach {dauer_s} s", "after {dauer_s} s"), __name__, sp).format(dauer_s=e["zeit_s"]))
    if e.get("vermerk"):
        was.append(text(e["vermerk"], sp))
    return f" – {', '.join(was)}" if was else ""


def _eintragen(gt: Any, e: dict[str, Any], **mehr: Any) -> None:
    """``e`` selbst kommt ins Protokoll, keine Kopie: ``Ablauf.nachtrag`` ändert es später noch."""
    e["zeit"] = dt_util.now().isoformat(timespec="seconds")
    for k, v in mehr.items():
        e.setdefault(k, v)
    gt._eintragen(e)


def _last_pruefen(gt: Any, genug: Callable[[float | None], bool]) -> float:
    """Akku-Leistung im Vorlauf; reicht sie nicht, endet der Lauf hier, und es wurde nichts geschrieben."""
    w = gt.vorher["akku_w_vorlauf"]
    if not genug(w):
        raise gt.Abbruch("last_klein", None if w is None else f"{w:.0f} W")
    return w


def verlauf(messungen: list[tuple[float, float | None]]) -> list[int | None]:
    return [None if w is None else round(w) for _t, w in messungen]


# ---- Kostal ----------------------------------------------------------------------------------------------------------


async def kostal(gt: Any) -> None:
    ablauf = K2.Ablauf(gt.vorher, _last_pruefen(gt, K2.last_reicht), schritt_s=gt.schritt_s,
                       wartezeit_s=gt.wartezeit_s, hoch=gt.hoch)
    for nr, name in enumerate(K2.SCHRITTE, 1):
        s = ablauf.schritt(name)
        if s.ergebnis is not None:
            gt.schritt, gt.schritt_nr = name, nr
            _eintragen(gt, ablauf.ohne(s))
        else:
            await _kostal_schritt(gt, ablauf, s, nr)
    for name in ablauf.nachtrag():
        gt._nachgeprueft(ablauf.eintraege[name])
    if "geschrieben" in ablauf.eintraege[K2.FREIGEBEN]:
        warten_s = ablauf.warten_am_ende_s()
    else:
        await _kostal_zurueck(gt)
        warten_s = gt.wartezeit_s + KG.NACHLAUF_S
    if warten_s:
        await _kostal_nachsehen(gt, ablauf.eintraege[K2.FREIGEBEN], warten_s)


async def _kostal_zurueck(gt: Any) -> None:
    """Der Akku regelte nach „entladen“ nicht wieder selbst, und kein Schritt danach schrieb noch etwas: Dessen Sollwert
    bliebe nach dem Lauf stehen. Darum einmal dasselbe wie nach einem Abbruch; kommt danach noch einer, schreibt er nichts
    mehr (``rueckweg_da``)."""
    satz, gt.rueckweg_ab = KG.rueckweg(gt.vorher), gt._saetze
    gt._log(sprachen.satz(("kein Rückfall gemessen: einmal 1034 = 0, 1038/1040 wie vorher",
                           "no fallback measured: 1034 = 0 and 1038/1040 as before once"), __name__, gt._sprache()))
    await gt._takt(lambda: gt._runde(satz, laden_max_w=KG.LEISTUNG_W), KG.NACHLAUF_S, gt.schritt, [],
                   genug=lambda: gt.rueckweg_da)
    if not gt.rueckweg_da:
        raise gt.Abbruch("lesefehler")


async def _kostal_nachsehen(gt: Any, e: dict[str, Any], dauer_s: float) -> None:
    """Nichts mehr schreiben, bis der letzte Befehl abgelaufen sein muss, und nachsehen, ob der Akku wieder selbst regelt.
    Auch wenn er es gleich tut, wartet der Lauf die ganze Zeit: Der Befehl könnte noch gelten und nur gerade passen. ``e`` =
    der letzte Eintrag, dort steht das Ergebnis dabei."""
    sp = gt._sprache()
    gt._schritt_beginn(gt.schritt_nr, gt.schritt, dauer_s)
    gt._log(sprachen.satz(
        ("nichts mehr schreiben, {dauer_s:.0f} s warten, dann nachsehen, ob der Akku wieder selbst regelt",
         "stop writing, wait {dauer_s:.0f} s, then check whether the battery regulates itself again"),
        __name__, sp).format(dauer_s=dauer_s))
    messungen: list[tuple[float, float | None]] = []
    await gt._takt(gt._messen, dauer_s, gt.schritt, messungen, soc_grenzen=K2.soc_grenzen(gt.vorher.get("min_soc")))
    regelt, w = K2.regelt_am_ende(messungen), KG._mitte([w for _t, w in messungen if w is not None][-3:])
    e.update(danach_w=w, regelt_danach=regelt)
    gt._melden()
    if regelt:
        gt._log(sprachen.satz(("der Akku regelt wieder selbst ({akku_w:.0f} W): nichts zu tun",
                               "the battery regulates itself again ({akku_w:.0f} W): nothing to do"),
                              __name__, sp).format(akku_w=w))
        return
    t = sprachen.satz(("der Akku regelt noch nicht wieder selbst ({akku_w:.0f} W)",
                       "the battery does not regulate itself yet ({akku_w:.0f} W)"), __name__, sp).format(akku_w=w)
    if gt._faellt_zurueck() is False:
        gt._log(f"{t}. {gt._bleibt_text(False)}")
    else:  # vielleicht fehlt nur die Last
        gt._log(t + sprachen.satz(
            (": mindestens 1 kW Verbrauch einschalten; entlädt der Akku auch dann nicht, die Batteriesteuerung am "
             "Wechselrichter von Hand zurückstellen",
             ": switch on at least 1 kW of consumption; if the battery still does not discharge, reset battery control on "
             "the inverter by hand"), __name__, sp))


async def _kostal_schritt(gt: Any, ablauf: K2.Ablauf, s: K2.Schritt, nr: int) -> None:
    sp, uhr = gt._sprache(), gt.hass.loop.time
    gt._schritt_beginn(nr, s.name, s.dauer_s)
    if s.schreiben:
        gt._ankuendigen(s.name, s.schreiben, sprachen.satz((", einmal", ", once"), __name__, sp) if s.einmal else "")
    else:
        gt._ankuendigen(s.name, {}, sprachen.satz(("nichts schreiben, höchstens {dauer_s:.0f} s warten",
                                                   "write nothing, wait at most {dauer_s:.0f} s"),
                                                  __name__, sp).format(dauer_s=s.dauer_s))
    gt._abweichend, gt._gelesen = {}, {}
    beginn, vorher = uhr(), gt._saetze
    laden_max_w = max(KG.LEISTUNG_W, -s.schreiben.get(KG.SOLLWERT, 0.0))
    messungen: list[tuple[float, float | None]] = []
    sollwerte: list[tuple[float, float | None]] = []

    async def runde() -> dict[str, Any]:
        t = uhr() - beginn
        if s.schreiben and not (s.einmal and gt._saetze > vorher):  # „einmal“: kam es nicht ganz an, noch einmal
            w = await gt._runde(s.schreiben, laden_max_w=laden_max_w, mit_sollwert=True)
        else:
            w = await gt._messen(mit_sollwert=True)
        sollwerte.append((t, w.get("sollwert_w")))
        if (fremd := ablauf.fremder_sollwert(s.name, sollwerte)) is not None:
            raise gt.Abbruch(K2.FREMD, f"{KG.SOLLWERT} = {fremd:.0f} W")
        return w

    spaeter: list[tuple[float, float | None]] = []

    def regelt() -> bool:
        return K2.regelt_seit([*messungen, *spaeter]) is not None

    async def messen(dauer_s: float, ziel: list[tuple[float, float | None]]) -> None:
        await gt._takt(runde, dauer_s, s.name, ziel, soc_grenzen=K2.soc_grenzen(gt.vorher.get("min_soc")),
                       zu_hoch=lambda w: K2.zu_hoch(s.name, w, ablauf.vorlauf_w), genug=regelt if s.bis_regelt else None)

    seit_s = 0.0 if s.schreiben else beginn - gt._satz_zeit
    await messen(s.dauer_s, messungen)
    if laenger_s := ablauf.laenger(s, messungen):
        gt._log(sprachen.satz(
            ("der letzte Befehl gilt offenbar nicht mehr, aber der Akku entlädt noch nicht lange genug von selbst: "
             "höchstens {dauer_s:.0f} s länger warten",
             "the last command is apparently no longer in effect, but the battery has not been discharging on its own for "
             "long enough yet: wait at most {dauer_s:.0f} s longer"), __name__, sp).format(dauer_s=laenger_s))
        gt._schritt_beginn(nr, s.name, laenger_s)
        versatz = uhr() - beginn
        await messen(laenger_s, spaeter)
        messungen += [(t + versatz, w) for t, w in spaeter]
    _eintragen(gt, ablauf.auswerten(s.name, messungen, seit_s=seit_s, sollwerte=sollwerte),
               verlauf_w=verlauf(messungen), **gt._zurueckgelesen())


# ---- SMA -------------------------------------------------------------------------------------------------------------


def _ohne_befehl(_w: float | None) -> bool:
    """``zu_hoch``, solange nichts erzwungen wird: Dann entlädt der Akku so viel, wie das Haus braucht."""
    return False


async def sma(gt: Any) -> None:
    ablauf = S2.Ablauf(_last_pruefen(gt, S2.last_reicht), schritt_s=gt.schritt_s, rueckfall_s=gt.rueckfall_s,
                       hoch=gt.hoch, entladen=gt.entladen)
    for nr, name in enumerate(S2.SCHRITTE, 1):
        s = ablauf.schritt(name)
        if s.ergebnis is not None:
            gt.schritt, gt.schritt_nr = name, nr
            _eintragen(gt, ablauf.ohne(s))
            continue
        gt._schritt_beginn(nr, name, s.dauer_s + s.still_s)
        gt._ankuendigen(s)
        e = await (_sma_automatik if s.fein_s else _sma_schritt)(gt, ablauf, s)
        for frueher in ablauf.nachtrag():
            gt._nachgeprueft(ablauf.eintraege[frueher])
        if e["grund"] in ("offen_null", "offen_klein"):  # „offen“ wirkt nicht: der Rückweg schriebe genau diesen Wert
            gt._schreibsperre = True
            raise gt.Abbruch(e["grund"])
        if e["grund"] == "haelt_noch":
            gt._haelt_noch()


async def _sma_schritt(gt: Any, ablauf: S2.Ablauf, s: S2.Schritt) -> dict[str, Any]:
    """``s.dauer_s`` lang schreiben und messen, danach (Schritte 3 und 4) nichts schreiben und auf den Rückfall warten."""
    laden_max_w = max(SG.LEISTUNG_W, s.satz[LADEN_MIN])
    messungen, roh = await gt._takt(lambda: gt._runde(s.satz, laden_max_w=laden_max_w), s.dauer_s, s.name,
                                    zu_hoch=lambda w: S2.zu_hoch(s.name, w, ablauf.vorlauf_w))
    mehr: dict[str, Any] = {}
    phasen: dict[str, Any] = {}
    if s.still_s:
        phasen = await _sma_still(gt, ablauf, s)
        mehr = {f"verlauf_{k}_w": verlauf(phasen[k]) for k in ("still", "danach") if phasen[k] is not None}
    e = ablauf.auswerten(s.name, messungen, ac_w=roh["ac_w"], **phasen)
    _eintragen(gt, e, **mehr, **gt._messwerte(messungen, roh, s.dauer_s / 2))
    return e


async def _sma_still(gt: Any, ablauf: S2.Ablauf, s: S2.Schritt) -> dict[str, Any]:
    """Nur messen, bis der Wechselrichter von selbst aufhört. Tut er es nicht, bliebe der Befehl stehen: einmal „Automatik
    offen“, und messen, ob der Akku dann wieder entlädt."""
    sp = gt._sprache()
    gt._log(sprachen.satz(("nichts mehr schreiben, höchstens {dauer_s:.0f} s warten",
                           "stop writing, wait at most {dauer_s:.0f} s"), __name__, sp).format(dauer_s=s.still_s))
    seit_s = gt.hass.loop.time() - gt._satz_zeit
    # Bis zum Rückfall gilt der Befehl noch. Beim Entladen zählt das nicht: Danach entlädt der Akku, was das Haus braucht.
    laden = s.name == S2.RUECKFALL_LADEN
    still, _ = await gt._takt(lambda: gt._runde(None), s.still_s, s.name,
                              genug=lambda m: (ablauf.zurueckgefallen(s.name, m) is not None
                                               or ablauf.regelte_sofort(s.name, m)),
                              zu_hoch=(lambda w: S2.zu_hoch(s.name, w, ablauf.vorlauf_w)) if laden else _ohne_befehl)
    danach = None
    if ablauf.zurueckgefallen(s.name, still) is None:
        gt._log(sprachen.satz(("kein Rückfall gemessen: einmal „Automatik mit offenen Grenzen“",
                               "no fallback measured: “Automatic with open limits” once"), __name__, sp))
        offen = SG.Schritt(SG.ZURUECK, dict(SG.AUTOMATIK_OFFEN), einmal=True)
        danach, _ = await gt._takt(gt._einmal(offen), S2.DANACH_S, s.name, zu_hoch=_ohne_befehl)
    return {"still": still, "seit_s": seit_s, "danach": danach}


async def _sma_automatik(gt: Any, ablauf: S2.Ablauf, s: S2.Schritt) -> dict[str, Any]:
    """Einmal „Automatik offen“, gleich danach fein messen (Leistungsspitze), dann im normalen Takt weiter. Alle Zeiten ab
    dem Ende des Schreibens."""
    uhr = gt.hass.loop.time
    beginn = uhr()
    erste, _ = await gt._takt(gt._einmal(s), s.dauer_s, s.name, zu_hoch=_ohne_befehl,
                              genug=lambda _m: gt._satz_ganz)
    t0 = gt._satz_zeit
    # die Verbindung, die den Satz schrieb, maß gleich danach schon einmal
    fein = [(beginn + t - t0, w) for t, w in erste[-1:]] + await gt._fein(t0, s.fein_s, S2.FEIN_TAKT_S)
    versatz = uhr() - t0
    rest, roh = await gt._takt(lambda: gt._runde(None), s.dauer_s - versatz, s.name, zu_hoch=_ohne_befehl)
    messungen = [(t + versatz, w) for t, w in rest]
    e = ablauf.auswerten(s.name, messungen, fein=fein)
    if e["grund"] == "haelt_noch":
        gt._hielt_merken(LADEN, e["mittel_w"], messungen, t0)
    _eintragen(gt, e, verlauf_fein_w=verlauf(fein), **gt._messwerte(rest, roh, 0.0))
    return e
