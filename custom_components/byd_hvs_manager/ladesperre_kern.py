"""Ladesperre beim Halten ohne Home Assistant – Baustein 2 (Z-033 im Backlog 2.0).

Übertragen aus dem Blueprint ``fronius_akku_ladesperre(.yaml/_en.yaml)`` des Karten-Pakets 1.x, Stand ``2e3c031``
(Paket 1.79.5). Ziel ist dasselbe Verhalten, nicht ein besseres. Der Prüfstand ``dev/s1/`` fährt Blueprint und Ablauf
durch dieselben Szenarien und vergleicht alles, was geschrieben und gemeldet wird (S-1).

Ergänzt Laden & Halten: Solange es läuft und der Schalter „Ladesperre“ an ist, steht der Speicher-Steuermodus auf
„Laden sperren“ (block_charging). Endet Laden & Halten, wird die Sperre gelöst, der Schalter aus- und der Ziel-Ladestand
zurückgestellt. Wird dann gerade aus dem Netz geladen (etwa vom Vollladen) oder von Hand entladen, löst sie die Sperre
trotzdem sofort, das alte Ziel kommt aber erst danach zurück. Hält Laden & Halten über die Entladesperre, sperrt die
Ladesperre nicht (der Steuermodus kann nicht beides).

**Ab 1.79.0 (B-215): keine Sperre ohne Merker.** Der Merker geht an, bevor gesperrt wird, und bei Misserfolg wieder aus: Bricht der
Lauf dazwischen ab, räumt der Takt auf. Steht die Sperre schon ohne Merker da (der Befehl kam verspätet an, oder sie war von
Hand gewählt), wird er nachgesetzt. Am Ende kommen Schalter und Ziel zuerst, dann wird gewartet und gelöst: Startet jemand
Laden & Halten in der Zwischenzeit neu, gehören sie schon dem neuen Lauf. Ein nicht lesbarer Steuermodus gilt nicht als gelöst.
Kommt ein hängender Befehl genau am Ende doch noch an (``nachzuegler``), wird auch diese Sperre gelöst. Fehlt der Helfer für den Merker,
wird nicht gesperrt, sondern gemeldet. Beginn und Ende werden gleich gesichert (B-251): Home Assistant merkt sich Helfer sonst nur alle
15 Minuten, und nach einem Absturz bliebe „Laden sperren“ stehen.

**Ab 1.79.5 (B-244, B-245, B-286): Schalter und Ziel gehen gleich beim Ende zurück,** nicht erst nach den 15 s. Sonst erbte sie ein
neues Halten, das in dieser Zeit beginnt. Der Merker geht vorher an und bleibt bis zum Lösen, das wie bisher nach 15 s kommt: Startet
Home Assistant dazwischen neu, weiß der Takt, dass es unsere Sperre ist. Hat in den 15 s schon wieder jemand Ladesperre oder „Ziel
vorher“ gesetzt (``neu``), gehören die Werte dem neuen Lauf. Einen Nachzügler erkennt jetzt auch der 5-Minuten-Takt.

**Wie Home Assistant (mode: queued, max 10):** Der Blueprint hat keine Bedingung und keine obersten Variablen, die vom
Zustand abhängen – alles wird im Lauf gelesen (nach der Pause von 15 s bei „halten“, „sperre“, „modus“).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

from .ablauf import (
    FEHLT,
    SICHERN,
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
        "ende_gleich": "Laden & Halten ist beendet, die Ladesperre ist gelöst. Der Ziel-Ladestand steht gleich wieder auf {v} %.",
        "ende_laden": "lädt der Akku aus dem Netz",
        "ende_entladen": "entlädt der Akku",
        "ziel_wieder": "Ziel-Ladestand wieder {v} %",
        "nachgeholt": "Ziel-Ladestand wieder {v} % (Laden & Halten war schon beendet)",
        "ende_nicht": "Laden & Halten ist beendet, aber der Steuermodus steht noch auf „{ist}“ – der Akku lädt NICHT. "
                      "Wechselrichter bzw. fronius_modbus prüfen; neuer Versuch alle 5 Minuten.",
        "ende_unklar": "Laden & Halten ist beendet, aber der Steuermodus steht noch auf „{ist}“ – das Laden ist vielleicht noch "
                       "gesperrt. Wechselrichter bzw. fronius_modbus prüfen; neuer Versuch alle 5 Minuten.",
        "sperre_ok": "Laden gesperrt (PV und Netz), solange Laden & Halten läuft – Ziel {ziel} %. Nach unten hält die "
                     "Notstromreserve; bei Stromausfall gibt der Wechselrichter das Entladen frei, die Ladesperre löst "
                     "aber nur Home Assistant.",
        "sperre_nicht": "Achtung: Der Steuermodus ließ sich nicht auf „{opt}“ stellen (steht auf „{ist}“). Der Akku kann "
                        "weiter laden. Neuer Versuch alle 5 Minuten.",
        "sperre_unklar": "Der Wechselrichter ist gerade nicht lesbar. Das Laden wird gesperrt, sobald er wieder da ist.",
        "helfer_fehlt": "Das Laden wird nicht gesperrt: Der Helfer „{merker}“ fehlt. Ohne ihn ließe sich die Sperre am Ende nicht "
                        "sicher lösen. In der Akku-Steuerung „Helfer anlegen“ wählen, danach Laden & Halten neu starten.",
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
        "ende_gleich": "Charge & hold has ended, the charge block is lifted. The target state of charge is about to go back to "
                       "{v} %.",
        "ende_laden": "charging from the grid",
        "ende_entladen": "discharging",
        "ziel_wieder": "target state of charge back to {v} %",
        "nachgeholt": "target state of charge back to {v} % (charge & hold had already ended)",
        "ende_nicht": "Charge & hold has ended, but the control mode is still “{ist}” – the battery is NOT charging. Check "
                      "the inverter or fronius_modbus; retrying every 5 minutes.",
        "ende_unklar": "Charge & hold has ended, but the control mode is still “{ist}” – charging may still be blocked. Check "
                       "the inverter or fronius_modbus; retrying every 5 minutes.",
        "sperre_ok": "Charging blocked (PV and grid) while charge & hold is running – target {ziel} %. Downwards the "
                     "backup reserve holds; in a power outage the inverter releases the discharging, but only Home "
                     "Assistant releases the charge block.",
        "sperre_nicht": "Warning: the control mode could not be set to “{opt}” (it is “{ist}”). The battery can still "
                        "charge. Retrying every 5 minutes.",
        "sperre_unklar": "The inverter cannot be read right now. Charging will be blocked as soon as it is back.",
        "helfer_fehlt": "Charging is not being blocked: the helper “{merker}” is missing. Without it the block could not be lifted "
                        "reliably at the end. Choose “Create helpers” in the battery control, then restart Charge & hold.",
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

    def schnappschuss(self, w: Welt, a: Ausloeser) -> Ausloeser | None:
        """Keine Bedingung; bei „halten“ merken, seit wann der neue Zustand steht (``trigger.to_state.last_changed``)."""
        return replace(a, daten=w.geaendert(self.r.halten)) if a.id == "halten" and a.neu is not None else a

    # ---- Ablauf -----------------------------------------------------------------------------------------------------

    def _melde(self, anlass: str, titel: str, text: Callable[[Any], str]) -> Meldung:
        """Meldung in der ganzen Sprache, dazu dasselbe fürs Logbuch. ``titel``: Schlüssel, ``text``: baut ihn aus der
        Tabelle."""
        return Meldung(anlass, self.t[titel], text(self.t), log=(self.tl[titel], text(self.tl)))

    def _ruhig(self, w: Welt) -> bool:
        """Seit 1 min keine Änderung an Laden & Halten, Ladesperre und „Ziel vorher“ (expand: nur vorhandene)."""
        lc = [x for x in (w.geaendert(e) for e in (self.r.halten, self.r.sperre, self.r.ziel_vorher) if e) if x is not None]
        return len(lc) > 0 and (w.jetzt() - max(lc)).total_seconds() > 60

    def _frei(self, w: Welt) -> bool:
        """Der Steuermodus steht lesbar auf etwas anderem als „Laden sperren“ (nicht lesbar heißt nicht gelöst)"""
        return w.zustand(self.r.steuermodus) not in (self.e.opt_sperren, *NICHT_DA)

    def _haelt(self, w: Welt) -> bool:
        """Laden & Halten hält über die Entladesperre (eigener Merker): Dann gehört ihm der Steuermodus."""
        return self.r.halten_merker not in ("", None) and w.zustand(self.r.halten_merker) == "on"

    def _seither(self, w: Welt, a: Ausloeser) -> bool:
        """„Ziel vorher“ ist erst nach diesem Wechsel von „Laden & Halten“ gesetzt worden."""
        seit = w.geaendert(self.r.ziel_vorher)
        return seit is not None and a.daten is not None and seit > a.daten

    def _zuletzt(self, w: Welt) -> bool:
        """Der Schalter „Ladesperre“ wurde nicht vor „Laden & Halten“ geschaltet."""
        halten, sperre = w.geaendert(self.r.halten), w.geaendert(self.r.sperre)
        return sperre is not None and (halten is None or sperre >= halten)

    def lauf(self, w: Welt, a: Ausloeser) -> Lauf:  # noqa: C901, PLR0912 – folgt dem Blueprint
        r, e, tl = self.r, self.e, self.tl
        # ---------- Laden & Halten ist eben zu Ende: Schalter und Ziel gleich zurück, der Merker geht vorher an ----------
        zu_ende = a.id == "halten" and a.alt == "on" and w.zustand(r.halten) == "off"
        sperre_alt = zu_ende and w.zustand(r.sperre) == "on"
        gesperrt_vorher = not zu_ende or w.zustand(r.merker) == "on"
        ziel_alt = zahl(w.zustand(r.ziel_vorher), 0) if zu_ende and w.zustand(r.modus) not in (LADEN, ENTLADEN) else 0
        if sperre_alt:
            if w.zustand(r.merker) == "off":
                yield Aufruf("input_boolean.turn_on", r.merker)
            yield Aufruf("input_boolean.turn_off", r.sperre)
        if ziel_alt >= 10:
            yield Aufruf("input_number.set_value", r.ziel, {"value": min([100, ziel_alt])}, weiter=True)
            yield Aufruf("input_number.set_value", r.ziel_vorher, {"value": 0})
            if not sperre_alt and not gesperrt_vorher:  # ohne Sperre kommt am Ende keine Meldung
                yield Logbuch(tl["log"], tl["ziel_wieder"].format(v=ganz(ziel_alt)), r.sperre)
        if a.id in ("halten", "sperre", "modus"):
            yield Pause(15)
        an = w.zustand(r.halten) == "on"
        sperre = w.zustand(r.sperre) == "on"
        automatik = w.zustand(r.modus) == AUTOMATIK
        wr = w.zustand(r.steuermodus)
        wr_da = wr not in NICHT_DA
        vorher = zahl(w.zustand(r.ziel_vorher), 0)
        ruhig = self._ruhig(w)
        # In den 15 s nach dem Ende hat schon wieder jemand Ladesperre oder „Ziel vorher“ gesetzt: Da beginnt ein neuer Lauf, und die Werte
        # gehören ihm. Kommt er doch nicht zustande, räumt der 5-Minuten-Takt auf.
        neu = a.id == "halten" and a.neu is not None and (sperre or (vorher >= 10 and self._seither(w, a)))
        # Schalter noch an, obwohl Laden & Halten längst aus ist, Merker aus, und es ist gesperrt: Alle Versuche waren gescheitert, und der
        # hängende Befehl kam doch noch an. Das ist unsere Sperre
        nachzuegler = not an and sperre and ruhig and wr == e.opt_sperren and w.zustand(r.merker) != "on"
        # „sperre_alt“ mit gesperrt: Der Merker fehlt (Helfer gelöscht), gelöst wird trotzdem
        eingriff = w.zustand(r.merker) == "on" or nachzuegler or (sperre_alt and wr == e.opt_sperren)
        entladesperre = self._haelt(w)
        # Ohne Merker (Helfer gelöscht oder umbenannt) wüsste niemand, dass gesperrt ist: dann nicht sperren, sondern melden
        merker_da = w.zustand(r.merker) in ("on", "off")
        soll = an and sperre and automatik and not entladesperre and merker_da
        # Solange aus dem Netz geladen (Vollladen: 100 %) oder entladen wird, gehört das Ziel diesem Modus: das alte bleibt
        # gemerkt und kommt 15 s nach dem Moduswechsel oder im 5-Minuten-Takt (1.61.4, 1.61.5). Sonst hörte das Laden beim
        # alten Ziel auf, und „Entladen“ endete sofort, wenn der Ladestand nicht darüber liegt.
        belegt = w.zustand(r.modus) in (LADEN, ENTLADEN)
        ziel = zahl(w.zustand(r.ziel), 0)

        # ---------- Laden & Halten ist aus (gleich warum): Schalter aus, Ziel zurück (nicht, solange belegt), Sperre lösen ----------
        aufraeumen = sperre or eingriff or ziel_alt >= 10 or (vorher >= 10 and not belegt)
        if not an and aufraeumen and ((a.id == "halten" and not neu) or ruhig):
            if nachzuegler:
                yield Aufruf("input_boolean.turn_on", r.merker)
            # Schalter und Ziel zuerst, ohne zu warten: Startet jemand Laden & Halten in der Zwischenzeit neu, gehören sie schon
            # dem neuen Lauf
            if sperre:
                yield Aufruf("input_boolean.turn_off", r.sperre)
            zurueck = vorher >= 10 and w.zustand(r.modus) not in (LADEN, ENTLADEN)
            if zurueck:
                yield Aufruf("input_number.set_value", r.ziel, {"value": min([100, vorher])}, weiter=True)
                yield Aufruf("input_number.set_value", r.ziel_vorher, {"value": 0})
                if not sperre and not eingriff:  # nachgeholt: Sperre und Schalter sind schon lange aus
                    yield Logbuch(tl["log"], tl["nachgeholt"].format(v=ganz(vorher)), r.sperre)
            # Nicht lesbar: kurz abwarten; bleibt es dabei, bleibt der Merker an, und der 5-Minuten-Takt löst
            if eingriff and not wr_da:
                yield Warte(lambda: w.zustand(r.steuermodus) not in NICHT_DA, 60)
            if eingriff and w.zustand(r.steuermodus) == e.opt_sperren:
                yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_auto}, weiter=True)
                yield Warte(lambda: self._frei(w), 60)
            elif (sperre or eingriff) and w.zustand(r.steuermodus) == e.opt_auto and w.zustand(r.modus) == AUTOMATIK and not self._haelt(w):
                # „auto“, obwohl gesperrt werden sollte: Hängt der Befehl zum Sperren noch, folgt ihm so einer, der wieder löst
                yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_auto}, weiter=True)
            geloest = not eingriff or self._frei(w)
            if eingriff and geloest:
                yield Aufruf("input_boolean.turn_off", r.merker)
            if sperre or zurueck or ziel_alt >= 10 or (eingriff and geloest):  # auch das Ende sichern, sonst sperrte es nach einem Absturz wieder
                yield SICHERN
            # melden nur, wenn wirklich gesperrt war: beim Ende einmal, misslungenes Lösen beim ersten Mal. Läuft Laden & Halten
            # schon wieder, meldet der neue Lauf. ``gesperrt_vorher``: der Merker stand schon vor dem Ende
            war_gesperrt = gesperrt_vorher or wr == e.opt_sperren
            if eingriff and war_gesperrt and (geloest or a.id in ("halten", "start")) and w.zustand(r.halten) != "on":
                # das gleich beim Ende zurückgestellte Ziel nur nennen, wenn seither niemand ein anderes gewählt hat
                zurueck = zurueck or ziel_alt >= 10
                vorher = max([vorher, ziel_alt if zahl(w.zustand(r.ziel), 0) == min([100, ziel_alt]) else 0])

                def ende(t: Any) -> str:
                    if geloest and vorher >= 10 and not zurueck:
                        if w.zustand(r.modus) not in (LADEN, ENTLADEN):
                            return t["ende_gleich"].format(v=ganz(vorher))
                        was = t["ende_entladen"] if w.zustand(r.modus) == ENTLADEN else t["ende_laden"]
                        return t["ende_spaeter"].format(was=was, v=ganz(vorher))
                    if geloest:
                        return t["ende_ok"] + (t["ende_ziel"].format(v=ganz(vorher)) if vorher >= 10 else "")
                    ist = w.zustand(r.steuermodus)
                    return t["ende_nicht" if ist == e.opt_sperren else "ende_unklar"].format(ist=ist)

                yield self._melde("ende" if geloest else "fehler", "titel_ende", ende)
            return

        # ---------- sperren (bzw. nach einer Umstellung erneut sperren); eine Sperre ohne Merker bekommt nur den Merker ----------
        if soll and wr_da and (wr != e.opt_sperren or not eingriff):
            if not eingriff:  # vor dem Sperren: Bricht der Lauf danach ab, räumt der Takt auf
                yield Aufruf("input_boolean.turn_on", r.merker)
                # Im Takt erst sichern, wenn es gesperrt ist: Nimmt der Wechselrichter die Sperre nicht an, wäre es sonst alle 5 Minuten
                if a.id != "takt":
                    yield SICHERN
            if wr != e.opt_sperren:
                yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_sperren}, weiter=True)
                yield Warte(lambda: w.zustand(r.steuermodus) == e.opt_sperren, 60)
            ok = w.zustand(r.steuermodus) == e.opt_sperren
            if a.id == "takt" and not eingriff and (ok or w.zustand(r.steuermodus) in NICHT_DA):
                yield SICHERN
            # Merker wieder aus, damit es gemeldet wird, wenn es später klappt. Kommt der Befehl doch noch an, setzt ihn der Auslöser
            # „wr“ nach. Ist der Steuermodus nicht lesbar, bleibt er an
            if not ok and not eingriff and w.zustand(r.steuermodus) not in NICHT_DA:
                yield Aufruf("input_boolean.turn_off", r.merker)
            if ok and eingriff:
                yield Logbuch(tl["log"], tl["erneut"].format(wr=wr), r.sperre)
            if (ok and not eingriff) or (not ok and a.id != "takt"):
                def gesperrt(t: Any) -> str:
                    if ok:
                        return t["sperre_ok"].format(ziel=ganz(ziel))
                    ist = w.zustand(r.steuermodus)
                    return t["sperre_unklar"] if ist in NICHT_DA else t["sperre_nicht"].format(opt=e.opt_sperren, ist=ist)

                yield self._melde("sperre" if ok else "fehler", "titel", gesperrt)
            return

        # ---------- Merker fehlt: nicht sperren, einmal melden (die Karte schaltet erst die Ladesperre und Sekunden später Laden & Halten ein) ----------
        if an and sperre and automatik and not entladesperre and not merker_da and (
                a.id in ("halten", "start") or (a.id == "sperre" and self._zuletzt(w))):
            yield self._melde("fehler", "titel", lambda t: t["helfer_fehlt"].format(merker=r.merker))
            return

        # ---------- Schalter im Halten aus, bevor die Sperre angekommen ist: „auto“ hinterherschicken (siehe oben) ----------
        # Nicht, wenn Laden & Halten schon wieder hält und selbst über die Entladesperre: „auto“ höbe sie auf
        if an and not sperre and not eingriff and not entladesperre and a.id == "sperre" and automatik and wr == e.opt_auto:
            yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_auto}, weiter=True)
            return

        # ---------- Sperre nicht mehr gewollt (Schalter aus oder anderer Akku-Modus), Halten läuft weiter ----------
        if an and eingriff and not soll and wr_da:
            if wr == e.opt_sperren:
                yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_auto}, weiter=True)
                yield Warte(lambda: self._frei(w), 60)
            if self._frei(w):
                yield Aufruf("input_boolean.turn_off", r.merker)
                yield SICHERN
                grund = tl["grund_aus"] if not sperre else tl["grund_modus"].format(modus=helferwert(w.zustand(r.modus), e.sprache))
                yield Logbuch(tl["log"], tl["geloest"].format(grund=grund), r.sperre)
            return

        # ---------- lädt trotz Sperre ----------
        if a.id == "laedt":
            p: Any = w.zustand(r.leistung) if r.leistung else "unknown"
            einheit = w.attribut(r.leistung, "unit_of_measurement") or "W"  # der Text nennt den Wert, wie der Sensor ihn zeigt
            yield self._melde("laedt", "titel_laedt", lambda t: t["laedt"].format(opt=e.opt_sperren, p=p, einheit=einheit))
