"""Ladesperre beim Halten ohne Home Assistant – Baustein 2 (Z-033 im Backlog 2.0).

Übertragen aus dem Blueprint ``fronius_akku_ladesperre(.yaml/_en.yaml)`` des Karten-Pakets 1.x, Stand ``0633b8d``
(Paket 1.75.1). Ziel ist dasselbe Verhalten, nicht ein besseres. Der Prüfstand ``dev/s1/`` fährt Blueprint und Ablauf
durch dieselben Szenarien und vergleicht alles, was geschrieben und gemeldet wird (S-1).

Ergänzt Laden & Halten: Solange es läuft und der Schalter „Ladesperre“ an ist, steht der Speicher-Steuermodus auf
„Laden sperren“ (block_charging). Endet Laden & Halten, wird die Sperre gelöst, der Schalter aus- und der Ziel-Ladestand
zurückgestellt. Wird dann gerade aus dem Netz geladen (etwa vom Vollladen) oder von Hand entladen, löst sie die Sperre
trotzdem sofort, das alte Ziel kommt aber erst danach zurück. Hält Laden & Halten über die Entladesperre, sperrt die
Ladesperre nicht (der Steuermodus kann nicht beides).

**Wie Home Assistant (mode: queued, max 10):** Der Blueprint hat keine Bedingung und keine obersten Variablen, die vom
Zustand abhängen – alles wird im Lauf gelesen (nach der Pause von 15 s bei „halten“, „sperre“, „modus“).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .ablauf import (
    FEHLT,
    AufStart,
    AufTakt,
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
    watt,
    zahl,
)
from .sprachen import helferwert, logsprache, texte

AUTOMATIK, LADEN, ENTLADEN = "Automatik", "Laden aus Netz", "Entladen"  # Optionen des Akku-Modus (auch englisch)
NICHT_DA = ("unavailable", "unknown", "none", "")

TEXTE = {
    "de": {
        "log": "Akku Ladesperre",
        "titel": "Akku – Ladesperre",
        "titel_ende": "Akku – Ladesperre beendet",
        "titel_laedt": "Akku – Ladesperre wirkt nicht",
        "ende_ok": "Laden & Halten ist beendet – der Akku darf wieder laden (Steuermodus auto).",
        "ende_ziel": " Ziel-Ladestand wieder {v} %.",
        "ende_spaeter": "Laden & Halten ist beendet, die Ladesperre ist gelöst. Gerade {was} – der Ziel-Ladestand steht danach "
                        "wieder auf {v} %.",
        "ende_laden": "lädt der Akku aus dem Netz",
        "ende_entladen": "entlädt der Akku",
        "nachgeholt": "Ziel-Ladestand wieder {v} % (Laden & Halten war schon beendet)",
        "ende_nicht": "Laden & Halten ist beendet, aber der Steuermodus steht noch auf „{ist}“ – der Akku lädt NICHT. "
                      "Wechselrichter bzw. fronius_modbus prüfen; neuer Versuch alle 5 Minuten.",
        "sperre_ok": "Laden gesperrt (PV und Netz), solange Laden & Halten läuft – Ziel {ziel} %. Nach unten hält die "
                     "Notstromreserve; bei Stromausfall gibt der Wechselrichter das Entladen frei, die Ladesperre löst "
                     "aber nur Home Assistant.",
        "sperre_nicht": "Achtung: Der Steuermodus ließ sich nicht auf „{opt}“ stellen (steht auf „{ist}“). Der Akku kann "
                        "weiter laden. Neuer Versuch alle 5 Minuten.",
        "erneut": "erneut gesperrt (Steuermodus stand auf „{wr}“)",
        "geloest": "gelöst ({grund}), Laden & Halten läuft weiter",
        "grund_aus": "Ladesperre ausgeschaltet",
        "grund_modus": "Akku-Modus „{modus}“",
        "laedt": "Der Steuermodus steht auf „{opt}“, aber der Akku lädt seit 5 Minuten ({p} {einheit}). Die Sperre wirkt an "
                 "diesem Wechselrichter offenbar nicht – der Ladestand kann über das Ziel steigen. Laden & Halten beenden oder "
                 "den Wechselrichter prüfen.",
    },
    "en": {
        "log": "Battery charge block",
        "titel": "Battery – charge block",
        "titel_ende": "Battery – charge block ended",
        "titel_laedt": "Battery – charge block has no effect",
        "ende_ok": "Charge & hold has ended – the battery may charge again (control mode auto).",
        "ende_ziel": " Target state of charge back to {v} %.",
        "ende_spaeter": "Charge & hold has ended, the charge block is lifted. The battery is {was} right now – the target "
                        "state of charge will be back at {v} % afterwards.",
        "ende_laden": "charging from the grid",
        "ende_entladen": "discharging",
        "nachgeholt": "target state of charge back to {v} % (charge & hold had already ended)",
        "ende_nicht": "Charge & hold has ended, but the control mode is still “{ist}” – the battery is NOT charging. Check "
                      "the inverter or fronius_modbus; retrying every 5 minutes.",
        "sperre_ok": "Charging blocked (PV and grid) while charge & hold is running – target {ziel} %. Downwards the "
                     "backup reserve holds; in a power outage the inverter releases the discharging, but only Home "
                     "Assistant releases the charge block.",
        "sperre_nicht": "Warning: the control mode could not be set to “{opt}” (it is “{ist}”). The battery can still "
                        "charge. Retrying every 5 minutes.",
        "erneut": "blocked again (control mode was “{wr}”)",
        "geloest": "released ({grund}), charge & hold keeps running",
        "grund_aus": "charge block switched off",
        "grund_modus": "battery mode “{modus}”",
        "laedt": "The control mode is “{opt}”, but the battery has been charging for 5 minutes ({p} {einheit}). The block "
                 "apparently has no effect on this inverter – the state of charge can rise above the target. End charge "
                 "& hold or check the inverter.",
    },
}


@dataclass(frozen=True)
class LadesperreRollen:
    """Entitäten (im Übergang die Helfer von 1.x)."""

    halten: str  # Schalter „Laden & Halten“
    sperre: str  # Schalter „Ladesperre“ (setzt die Karte „Modul nachrüsten“)
    merker: str  # Merker „Ladesperre Eingriff“ (an, solange gesperrt)
    modus: str  # Akku-Modus der Akku-Steuerung
    ziel: str  # Ziel-Ladestand
    ziel_vorher: str  # Ziel-Ladestand vor dem Start (0 = nichts zurückzustellen)
    steuermodus: str  # select „Speicher-Steuermodus“ von fronius_modbus
    halten_merker: str | None = None  # Merker „Laden & Halten hält über Entladesperre“
    leistung: str | None = None  # Akku-Leistung (W oder kW)


@dataclass(frozen=True)
class LadesperreEinstellungen:
    vorzeichen: str = "discharge"  # + = Entladen (byd_hvs) oder "charge"
    opt_sperren: str = "block_charging"
    opt_auto: str = "auto"
    sprache: str = "de"


class Ladesperre:
    """Auslöser und ein Ablauf je Auslöser. Kein eigener Zustand."""

    MODUS, MAX = "queued", 10

    def __init__(self, rollen: LadesperreRollen, einstellungen: LadesperreEinstellungen | None = None) -> None:
        self.r = rollen
        self.e = einstellungen or LadesperreEinstellungen()
        self.t = texte(TEXTE, __name__, self.e.sprache)
        self.tl = texte(TEXTE, __name__, logsprache(self.e.sprache))  # fürs Logbuch

    # ---- Auslöser (Reihenfolge wie im Blueprint) --------------------------------------------------------------------

    def ausloeser(self) -> list:
        r = self.r
        return [
            AufZustand("halten", (r.halten,)),
            AufZustand("sperre", (r.sperre,)),
            AufZustand("modus", (r.modus,), nicht_nach=FEHLT),
            AufZustand("wr", (r.steuermodus,)),
            AufStart("start"),
            AufTakt("takt", 5),
            AufVorlage("laedt", self._laedt, 300),
        ]

    def beobachtet(self) -> list[str]:
        """Entitäten, deren Änderung Auslöser, Vorlagen oder Wartende betrifft."""
        r = self.r
        ids = [r.halten, r.sperre, r.merker, r.modus, r.ziel, r.ziel_vorher, r.steuermodus, r.halten_merker, r.leistung]
        return [e for e in ids if e]

    def _laedt(self, w: Welt) -> bool:
        """lädt trotz Sperre (> 150 W, auch wenn der Sensor kW liefert – 1.x B-196)"""
        r, e = self.r, self.e
        p = watt(w, r.leistung, 0) if r.leistung not in ("", None) else 0
        return (w.zustand(r.merker) == "on" and w.zustand(r.steuermodus) == e.opt_sperren
                and (0 - p if e.vorzeichen == "discharge" else p) > 150)

    def schnappschuss(self, w: Welt, a: Ausloeser) -> Ausloeser | None:  # noqa: ARG002 – keine Bedingung
        return a

    # ---- Ablauf -----------------------------------------------------------------------------------------------------

    def _melde(self, anlass: str, titel: str, text: Callable[[Any], str]) -> Meldung:
        """Meldung in der ganzen Sprache, dazu dasselbe fürs Logbuch. ``titel``: Schlüssel, ``text``: baut ihn aus der
        Tabelle."""
        return Meldung(anlass, self.t[titel], text(self.t), log=(self.tl[titel], text(self.tl)))

    def _ruhig(self, w: Welt) -> bool:
        """Seit 1 min keine Änderung an Laden & Halten, Ladesperre und „Ziel vorher“ (expand: nur vorhandene)."""
        lc = [x for x in (w.geaendert(e) for e in (self.r.halten, self.r.sperre, self.r.ziel_vorher) if e) if x is not None]
        return len(lc) > 0 and (w.jetzt() - max(lc)).total_seconds() > 60

    def lauf(self, w: Welt, a: Ausloeser) -> Lauf:  # noqa: C901 – folgt dem Blueprint
        r, e, tl = self.r, self.e, self.tl
        if a.id in ("halten", "sperre", "modus"):
            yield Pause(15)
        an = w.zustand(r.halten) == "on"
        sperre = w.zustand(r.sperre) == "on"
        eingriff = w.zustand(r.merker) == "on"
        automatik = w.zustand(r.modus) == AUTOMATIK
        wr = w.zustand(r.steuermodus)
        wr_da = wr not in NICHT_DA
        entladesperre = r.halten_merker not in ("", None) and w.zustand(r.halten_merker) == "on"
        soll = an and sperre and automatik and not entladesperre
        vorher = zahl(w.zustand(r.ziel_vorher), 0)
        # Solange aus dem Netz geladen (Vollladen: 100 %) oder entladen wird, gehört das Ziel diesem Modus: das alte bleibt
        # gemerkt und kommt 15 s nach dem Moduswechsel oder im 5-Minuten-Takt (1.61.4, 1.61.5). Sonst hörte das Laden beim
        # alten Ziel auf, und „Entladen“ endete sofort, wenn der Ladestand nicht darüber liegt.
        belegt = w.zustand(r.modus) in (LADEN, ENTLADEN)
        ziel = zahl(w.zustand(r.ziel), 0)
        ruhig = self._ruhig(w)

        # ---------- Laden & Halten ist aus (gleich warum): Sperre lösen, Schalter aus, Ziel zurück (nicht, solange belegt) ----------
        if not an and (sperre or eingriff or (vorher >= 10 and not belegt)) and (a.id == "halten" or ruhig):
            if eingriff and wr == e.opt_sperren:
                yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_auto}, weiter=True)
                yield Warte(lambda: w.zustand(r.steuermodus) != e.opt_sperren, 60)
            geloest = not eingriff or w.zustand(r.steuermodus) != e.opt_sperren
            if eingriff and geloest:
                yield Aufruf("input_boolean.turn_off", r.merker)
            if sperre:
                yield Aufruf("input_boolean.turn_off", r.sperre)
            zurueck = vorher >= 10 and w.zustand(r.modus) not in (LADEN, ENTLADEN)  # neu lesen: das Lösen kann dauern
            if zurueck:
                yield Aufruf("input_number.set_value", r.ziel, {"value": min([100, vorher])}, weiter=True)
                yield Aufruf("input_number.set_value", r.ziel_vorher, {"value": 0})
                if not sperre and not eingriff:  # nachgeholt: Sperre und Schalter sind schon lange aus
                    yield Logbuch(tl["log"], tl["nachgeholt"].format(v=ganz(vorher)), r.sperre)
            # melden nur, wenn wirklich gesperrt war: beim Ende einmal, misslungenes Lösen beim ersten Mal
            if eingriff and (geloest or a.id != "takt"):
                def ende(t: Any) -> str:
                    if geloest and vorher >= 10 and not zurueck:
                        was = t["ende_entladen"] if w.zustand(r.modus) == ENTLADEN else t["ende_laden"]
                        return t["ende_spaeter"].format(was=was, v=ganz(vorher))
                    if geloest:
                        return t["ende_ok"] + (t["ende_ziel"].format(v=ganz(vorher)) if vorher >= 10 else "")
                    return t["ende_nicht"].format(ist=w.zustand(r.steuermodus))

                yield self._melde("ende" if geloest else "fehler", "titel_ende", ende)
            return

        # ---------- sperren (bzw. nach einer Umstellung erneut sperren) ----------
        if soll and wr_da and wr != e.opt_sperren:
            yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_sperren}, weiter=True)
            yield Warte(lambda: w.zustand(r.steuermodus) == e.opt_sperren, 60)
            ok = w.zustand(r.steuermodus) == e.opt_sperren
            if ok and not eingriff:
                yield Aufruf("input_boolean.turn_on", r.merker)
            if ok and eingriff:
                yield Logbuch(tl["log"], tl["erneut"].format(wr=wr), r.sperre)
            if (ok and not eingriff) or (not ok and a.id != "takt"):
                yield self._melde("sperre" if ok else "fehler", "titel",
                                  lambda t: t["sperre_ok"].format(ziel=ganz(ziel)) if ok
                                  else t["sperre_nicht"].format(opt=e.opt_sperren, ist=w.zustand(r.steuermodus)))
            return

        # ---------- Sperre nicht mehr gewollt (Schalter aus oder anderer Akku-Modus), Halten läuft weiter ----------
        if an and eingriff and not soll and wr_da:
            if wr == e.opt_sperren:
                yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_auto}, weiter=True)
                yield Warte(lambda: w.zustand(r.steuermodus) != e.opt_sperren, 60)
            if w.zustand(r.steuermodus) != e.opt_sperren:
                yield Aufruf("input_boolean.turn_off", r.merker)
                grund = tl["grund_aus"] if not sperre else tl["grund_modus"].format(modus=helferwert(w.zustand(r.modus), e.sprache))
                yield Logbuch(tl["log"], tl["geloest"].format(grund=grund), r.sperre)
            return

        # ---------- lädt trotz Sperre ----------
        if a.id == "laedt":
            p: Any = w.zustand(r.leistung) if r.leistung else "unknown"
            einheit = w.attribut(r.leistung, "unit_of_measurement") or "W"  # der Text nennt den Wert, wie der Sensor ihn zeigt
            yield self._melde("laedt", "titel_laedt", lambda t: t["laedt"].format(opt=e.opt_sperren, p=p, einheit=einheit))
