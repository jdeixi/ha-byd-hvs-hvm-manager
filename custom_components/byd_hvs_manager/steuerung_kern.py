"""Akku-Steuerung (Modus, Leistung, Ziel, Ende) ohne Home Assistant – Baustein 1 (Z-032 im Backlog 2.0).

Übertragen aus dem Blueprint ``fronius_akku_steuerung(.yaml/_en.yaml)`` des Karten-Pakets 1.x, Stand ``fef5116``
(Paket 1.80.0). Zuletzt geändert mit 1.80.0: Begrenzt gleich nach „Entladen“ jemand anderes den Akku, bleibt das stehen, wenn sich
nachweisen lässt, wer es war (B-276, ``SteuerWelt.gestellt``). Mit 1.79.5: Eine Entladesperre, die niemand mehr kennt, wird nach gut 6 Stunden einmal gemeldet
(B-261). Mit 1.79.0: Jeder Wechsel des Akku-Modus wird gleich gesichert (B-251), und mit 1.79.1: Am Ende
kommt „auto“ davor, sonst ist die Lade-Bremse schneller (B-269). Mit 1.74.0: Der Lauf, der einen Modus beendet, stellt den Steuermodus einmal um und führt die
Zusatz-Aktionen gleich aus (B-178), Zusatz-Aktionen und Meldung laufen nebeneinander (B-180), Ziel und Ende werden erst im Lauf
gelesen (B-182), bei laufendem Modus gilt auch die Entladesperre als liegen geblieben (B-183), vor jedem Versuch wird noch einmal
gelesen (B-184); mit 1.75.0 der Akku-Modus im englischen Text auf Englisch (B-208). Ziel ist dasselbe Verhalten, nicht ein
besseres. Der Prüfstand ``dev/s1/`` fährt den Blueprint und diesen Ablauf durch dieselben Szenarien und vergleicht alles, was
geschrieben und gemeldet wird, sekundengenau (S-1).

**Helfer statt eigener Entitäten (Übergang):** Den Akku-Modus und die anderen Helfer lesen und schreiben 15 weitere
Blueprints von 1.x (Vollladen, Zeitplan, Netzziel … starten das Laden über „Laden aus Netz“). Solange die nicht in 2.0
sind, arbeitet dieser Ablauf auf denselben Helfern wie die alte Automation – welche, steht in ``SteuerRollen``.

**Auslöser wie im Blueprint:** Zustand von Modus, Leistung, Ziel/Höchstdauer und den drei Wechselrichter-Entitäten
(jede Änderung, auch nur von Attributen), zwei Vorlagen (Ziel beim Laden/Entladen, nur beim Wechsel von falsch auf
wahr), die Uhrzeit des Endes, der Start und alle 5 Minuten. Läufe nacheinander („queued“, höchstens 10 in der Schlange).

**Nebeneinander (``parallel:``):** ``Zugleich`` – der Treiber treibt alle Zweige zugleich, weiter geht es, wenn alle fertig sind.

**Bewusste Abweichungen:**
- Ob der eigene Lauf den Modus beendet hat (``ende_fertig``, B-178), merkt sich der Ablauf selbst (``_beendet``). Der Blueprint
  schließt es aus den Kontexten; kam seit dem Beginn des Endes noch ein Auslöser dazu oder dauerte es über 5 s, weiß er es nicht
  mehr und schreibt „auto“ samt Zusatz-Aktionen sicherheitshalber ein zweites Mal. Hier entfällt das zweite Mal auch dann.
- Wird der Dialog gespeichert oder der Eintrag neu geladen, bringt der Treiber einen offenen Moduswechsel gleich noch einmal
  (``NACHHOLEN``, Z-126), und der gleicht immer ganz ab. Eine Automation holt nach dem Neuladen nichts nach, erst
  ihre Prüfung alle 5 Minuten gleicht wieder ab.
- Was mit Meldungen passiert, die nicht ankommen, entscheidet der Treiber (siehe steuerung.py), nicht dieser Ablauf.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
import numbers
import re
from typing import Any, Protocol

from .ablauf import FEHLT, SICHERN, Aufruf, Ausloeser, Logbuch, Lauf, Meldung, Pause, Warte, Welt, runden, zahl, zeit_text
from .sprachen import IM_CODE, helferwert, logsprache, sprache, texte

AUTOMATIK, LADEN, ENTLADEN = "Automatik", "Laden aus Netz", "Entladen"
LAUF_IDS_SPERRE = ("modus", "leistung", "einstellung", "direkt")
# ``Ausloeser.daten`` eines Moduswechsels, den der Treiber nach dem Neuladen noch einmal bringt: Der Lauf davor kam nicht zu Ende
NACHHOLEN = "nachholen"


class SteuerWelt(Welt, Protocol):
    """Dazu für die Akku-Steuerung: ob jemand den Steuermodus gestellt hat (B-276)."""

    def gestellt(self, entity_id: str | None, modus: str) -> bool:
        """Hat nachweislich jemand anderes die Entität zuletzt gestellt: ein Mensch, eine Automation, eine andere Funktion von 2.0? Der
        Nachweis ist die Herkunft (Kontext): Wer auf den letzten Wechsel des Akku-Modus (``modus``) reagiert, verweist auf ihn; sonst
        trägt die Automation selbst denselben Kontext, solange sie läuft. Springt der Wechselrichter von selbst um, gibt es keinen."""
        ...


TEXTE = {
    "de": {
        "name": "Akku-Steuerung",
        "modi": {AUTOMATIK: "Automatik", LADEN: "Laden aus Netz", ENTLADEN: "Entladen"},
        "wer": "Ein nicht freigegebener Benutzer",
        "gesperrt_titel": "Akku-Steuerung gesperrt",
        "gesperrt": "{wer} wollte {name} auf „{neu}“ stellen. Nur freigegebene Benutzer dürfen den Akku steuern – zurückgesetzt.",
        "grund_ziel": "Ziel-Ladestand erreicht",
        "grund_dauer": "Höchstdauer abgelaufen",
        "direkt_ok": "Laden aus Netz beendet – Laden & Halten hält über die Entladesperre: Steuermodus direkt auf „{opt}“ "
                     "gestellt (ohne Umweg über „auto“)",
        "direkt_nein": "Laden aus Netz beendet – der Steuermodus ließ sich nicht direkt auf „{opt}“ stellen (steht auf "
                       "„{ist}“), weiter wie bisher über „auto“",
        "ende_titel": "Akku-Steuerung beendet",
        "ende": "{war} beendet: {grund}. Akku {soc} %, {rest}",
        "ende_gesperrt": "Akku-Modus zurück auf Automatik, das Entladen bleibt für Laden & Halten gesperrt.",
        "ende_auto": "zurück auf Automatik.",
        "korrektur_titel": "Akku-Steuerung korrigiert",
        "korrektur": "Der Speicher-Steuermodus stand auf „{ist}“, obwohl der Akku-Modus „{modus}“ ist – auf „{soll}“ gestellt.",
        "hand": "Handbetrieb bis {bis}: Der Speicher-Steuermodus steht auf „{ist}“, der Akku-Modus ist „{modus}“ – nicht "
                "zurückgestellt.",
        "hand_zeit": "%d.%m. %H:%M",
        "fehler_titel": "Akku-Steuerung – Achtung",
        "fehler": "Achtung: Der Speicher-Steuermodus ließ sich nicht auf „{soll}“ stellen (steht auf „{ist}“, Akku-Modus "
                  "„{modus}“). Die Automation versucht es alle 5 Minuten wieder.",
        "fehler_hand": "Achtung: Der Speicher-Steuermodus ließ sich nicht auf „{soll}“ stellen (steht auf „{ist}“, Akku-Modus "
                       "„{modus}“). Der Handbetrieb läuft noch: Erst danach versucht es die Automation wieder. Bitte den "
                       "Steuermodus in fronius_modbus selbst auf „{soll}“ stellen.",
        "fehler_weg": "Achtung: Der Speicher-Steuermodus ließ sich nicht auf „{soll}“ stellen (steht auf „{ist}“, Akku-Modus "
                      "„{modus}“). Der Wechselrichter ist gerade nicht erreichbar. Bitte danach nachsehen, ob er auf „{soll}“ "
                      "steht.",
        "fehler_sonst": "Achtung: Der Speicher-Steuermodus ließ sich nicht auf „{soll}“ stellen (steht auf „{ist}“, Akku-Modus "
                        "„{modus}“). Das kann auch eine Sperre oder Begrenzung sein, darum ändert die Prüfung es nicht. Bitte "
                        "den Steuermodus in fronius_modbus selbst auf „{soll}“ stellen.",
        "art_laden": "Netz-Ladeleistung",
        "art_entladen": "Netz-Entladeleistung",
        "l_korrektur": "Die {art} stand auf {ist} W, eingestellt sind {soll} W – neu geschrieben.",
        "l_fehler": "Achtung: Die {art} ließ sich nicht auf {soll} W stellen (steht auf {jetzt} W, Akku-Modus „{modus}“). "
                    "Die Automation versucht es alle 5 Minuten wieder.",
        "l_fehler_hand": "Achtung: Die {art} ließ sich nicht auf {soll} W stellen (steht auf {jetzt} W, Akku-Modus „{modus}“). "
                         "Der Handbetrieb läuft noch: Erst danach versucht es die Automation wieder.",
        "vergessen": "Achtung: Das Entladen ist seit 6 Stunden gesperrt (Speicher-Steuermodus „{sperren}“), und die Sperre kommt weder von "
                     "Laden & Halten noch vom Spitzenkappen. So lange versorgt der Akku das Haus nicht. Ist das nicht gewollt, in der "
                     "Karte auf „Zurücksetzen“ tippen oder den Steuermodus in fronius_modbus auf „{auto}“ stellen. Ist es gewollt, ist "
                     "nichts zu tun.",
        "rueckfall": "Achtung: Der Speicher-Steuermodus stand gleich nach der Korrektur wieder auf „{vorher}“ (gesetzt war "
                     "„{soll}“, Akku-Modus „{modus}“). Meist schreibt dann ein zweites Programm über Modbus in den "
                     "Wechselrichter – ein anderes Modbus-Tool, eine zweite Integration oder eine Automation. Den Speicher "
                     "darf nur eines steuern. Hinweise gibt das Protokoll von fronius_modbus (Einstellungen → System → "
                     "Protokolle). Die Automation stellt ihn bei jeder Prüfung (alle 5 Minuten) wieder richtig.",
    },
    "en": {
        "name": "Battery control",
        "modi": {AUTOMATIK: "Automatic", LADEN: "Charge from grid", ENTLADEN: "Discharge"},
        "wer": "A user without permission",
        "gesperrt_titel": "Battery control locked",
        "gesperrt": "{wer} tried to set {name} to “{neu}”. Only approved users may control the battery – reset.",
        "grund_ziel": "Target state of charge reached",
        "grund_dauer": "Maximum duration over",
        "direkt_ok": "Charge from grid ended – charge & hold is holding via the discharge block: control mode set directly to "
                     "“{opt}” (without the detour via “auto”)",
        "direkt_nein": "Charge from grid ended – the control mode could not be set directly to “{opt}” (it is “{ist}”), "
                       "continuing via “auto” as before",
        "ende_titel": "Battery control ended",
        "ende": "“{war}” ended: {grund}. Battery {soc} %, {rest}",
        "ende_gesperrt": "battery mode back to automatic, discharging stays blocked for charge & hold.",
        "ende_auto": "back to automatic.",
        "korrektur_titel": "Battery control corrected",
        "korrektur": "The storage control mode was “{ist}” although the battery mode is “{modus}” – set to “{soll}”.",
        "hand": "Manual mode until {bis}: The storage control mode is “{ist}”, the battery mode is “{modus}” – not reset.",
        "hand_zeit": "%d %b %H:%M",
        "fehler_titel": "Battery control – warning",
        "fehler": "Warning: the storage control mode could not be set to “{soll}” (it is “{ist}”, battery mode “{modus}”). "
                  "The automation retries every 5 minutes.",
        "fehler_hand": "Warning: the storage control mode could not be set to “{soll}” (it is “{ist}”, battery mode “{modus}”). "
                       "Manual mode is still on: the automation retries only after that. Please set the control mode in "
                       "fronius_modbus to “{soll}” yourself.",
        "fehler_weg": "Warning: the storage control mode could not be set to “{soll}” (it is “{ist}”, battery mode “{modus}”). "
                      "The inverter cannot be reached right now. Please check afterwards whether it is on “{soll}”.",
        "fehler_sonst": "Warning: the storage control mode could not be set to “{soll}” (it is “{ist}”, battery mode "
                        "“{modus}”). This can also be a block or a limit, so the check does not change it. Please set the "
                        "control mode in fronius_modbus to “{soll}” yourself.",
        "art_laden": "grid charge power",
        "art_entladen": "grid discharge power",
        "l_korrektur": "The {art} was {ist} W, the setting is {soll} W – written again.",
        "l_fehler": "Warning: the {art} could not be set to {soll} W (it is {jetzt} W, battery mode “{modus}”). The "
                    "automation retries every 5 minutes.",
        "l_fehler_hand": "Warning: the {art} could not be set to {soll} W (it is {jetzt} W, battery mode “{modus}”). Manual "
                         "mode is still on: the automation retries only after that.",
        "vergessen": "Warning: discharging has been blocked for 6 hours (storage control mode “{sperren}”), and the block comes neither "
                     "from charge & hold nor from capping peaks. Meanwhile the battery does not supply the house. If this is not "
                     "intended, tap “Reset” in the card or set the control mode to “{auto}” in fronius_modbus. If it is intended, there "
                     "is nothing to do.",
        "rueckfall": "Warning: right after the correction the storage control mode was back at “{vorher}” (it had been "
                     "set to “{soll}”, battery mode “{modus}”). Usually a second program is then writing to the inverter "
                     "via Modbus – another Modbus tool, a second integration or an automation. Only one of them may "
                     "control the storage. The fronius_modbus log gives hints (Settings → System → Logs). The automation "
                     "sets it right again at every check (every 5 minutes).",
    },
}


@dataclass(frozen=True)
class Zugleich(Aufruf):
    """``parallel:`` – mehrere Abläufe nebeneinander (B-178, B-180): Hängt oder scheitert einer, läuft der andere doch. Weiter
    geht es, wenn alle fertig sind; ist einer gescheitert, endet dann der Lauf. Ein ``Aufruf`` nur, damit ihn der gemeinsame
    Treiber an ``Steuerung._aufruf`` weitergibt."""

    dienst: str = "parallel"
    zweige: tuple[Lauf, ...] = ()


@dataclass(frozen=True)
class SteuerRollen:
    """Entitäten, mit denen der Ablauf arbeitet (im Übergang die Helfer von 1.x)."""

    modus: str  # Auswahl „Automatik“ / „Laden aus Netz“ / „Entladen“
    leistung: str  # Zahl (W)
    ziel: str  # Zahl (%)
    dauer: str  # Zahl (h)
    ende: str  # Datum und Uhrzeit, setzt dieser Ablauf
    soc: str  # Ladestand (%)
    steuermodus: str  # select von fronius_modbus
    netz_laden: str  # number von fronius_modbus
    netz_entladen: str  # number von fronius_modbus
    halten: str | None = None  # Schalter „Laden & Halten“
    merker: str | None = None  # Merker „hält über Entladesperre“
    bremse: str | None = None  # Merker „Lade-Bremse greift ein“
    handbetrieb: str | None = None  # Datum und Uhrzeit „Handbetrieb bis“ (ab 1.56.0, B-118)
    spitzen: str | None = None  # Text-Helfer der Automation „Spitzen kappen ohne Web-Zugang“ von 1.x (ab 1.79.5, B-261)


@dataclass(frozen=True)
class SteuerOptionen:
    """Optionen des Steuermodus von fronius_modbus."""

    auto: str = "auto"
    laden: str = "charge_from_grid"
    entladen: str = "discharge_to_grid"
    sperren: str = "block_discharging"


@dataclass(frozen=True)
class SteuerEinstellungen:
    erlaubt: tuple[str, ...] = ()  # Benutzer-IDs; leer = keine Sperre
    skript: str | None = None  # Dienst (z. B. "script.raten_zuruecksetzen"), 3 s nach „auto“
    sprache: str = "de"


def _nur(schritt: Any) -> Lauf:
    """Ein einzelner Schritt als Zweig von ``Zugleich``."""
    yield schritt


def _passt(g: float | None, soll: int) -> bool:
    """``g is number and ((g - soll) | abs <= 20 or [soll, 100] | min <= g <= [soll, 100] | max)`` (B-083)."""
    return g is not None and (abs(g - soll) <= 20 or min(soll, 100) <= g <= max(soll, 100))


def erlaubte(text: str | None) -> tuple[str, ...]:
    """Wie ``(allowed_users or '').split(',') | map('trim') | reject('eq', '')``."""
    return tuple(t.strip() for t in str(text or "").split(",") if t.strip())


class Grundsteuerung:
    """Ein Ablauf je Auslöser, dazu die Auslöser selbst. Zustand: die Vorlagen-Auslöser und wann der eigene Lauf zuletzt einen
    Modus beendet hat."""

    def __init__(self, rollen: SteuerRollen, optionen: SteuerOptionen | None = None,
                 einstellungen: SteuerEinstellungen | None = None) -> None:
        self.r = rollen
        self.o = optionen or SteuerOptionen()
        self.e = einstellungen or SteuerEinstellungen()
        self.t = texte(TEXTE, __name__, self.e.sprache)
        self.tl = texte(TEXTE, __name__, logsprache(self.e.sprache))  # fürs Logbuch
        # Der Helfer kennt den Modus nur auf Deutsch. Deutsch und Englisch nennen ihn wie 1.x (``helferwert``, B-208), die übrigen
        # Sprachen übersetzt; ihre Logbuch-Zeile ist englisch.
        self.modi = {} if sprache(self.e.sprache) in IM_CODE else self.t["modi"]
        self._vorlagen = [False, False]
        self._beendet: datetime | None = None  # seither steht der Akku-Modus durch den eigenen Lauf auf „Automatik“ (B-178)

    def _modus(self, x: dict, modus: str | None) -> str | None:
        """So heißt der Akku-Modus im Text ``x`` (Meldung oder Logbuch)."""
        return self.modi.get(modus, modus) if x is self.t and self.modi else helferwert(modus, self.e.sprache)

    # ---- Auslöser ---------------------------------------------------------------------------------------------------

    def beobachtet(self) -> list[str]:
        """Entitäten, deren Zustand Läufe auslöst oder die Vorlagen-Auslöser ändert."""
        r = self.r
        return [r.modus, r.leistung, r.ziel, r.dauer, r.steuermodus, r.netz_laden, r.netz_entladen, r.soc, r.ende]

    def ausloeser_zustand(self, entity_id: str, alt: str | None, neu: str | None, name: str | None,
                          user_id: str | None) -> list[Ausloeser]:
        """Zustands-Auslöser: jede Änderung (auch nur Attribute) der Entitäten im Blueprint."""
        r = self.r
        gruppen = (("modus", (r.modus,)), ("leistung", (r.leistung,)), ("einstellung", (r.ziel, r.dauer)),
                   ("direkt", (r.steuermodus, r.netz_laden, r.netz_entladen)))
        return [Ausloeser(lid, entity_id, alt, neu, name, user_id) for lid, ids in gruppen if entity_id in ids]

    def wirkt(self, a: Ausloeser) -> bool:
        """Bedingung des Blueprints ab 1.73.2 (B-176), geprüft vor dem Einreihen: „einstellung“ und „direkt“ braucht nur die Sperre
        für Benutzer. Bricht die Verbindung zum Wechselrichter öfter ab, während ein Lauf wartet, füllten sie sonst die 10
        Plätze, und ein neuer Akku-Modus ginge verloren."""
        return a.id not in ("einstellung", "direkt") or (len(self.e.erlaubt) > 0 and a.neu is not None and a.user_id is not None
                                                         and a.user_id not in self.e.erlaubt)

    def _vorlagen_werte(self, w: Welt) -> list[bool]:
        m, soc, ziel = w.zustand(self.r.modus), w.zustand(self.r.soc), w.zustand(self.r.ziel)
        return [m == LADEN and zahl(soc, 0) >= zahl(ziel, 100),
                m == ENTLADEN and zahl(soc, 100) <= zahl(ziel, 0)]

    def vorlagen_start(self, w: Welt) -> None:
        """Beim Einhängen: Wert übernehmen, nicht auslösen (Vorlagen-Auslöser in Home Assistant)."""
        self._vorlagen = self._vorlagen_werte(w)

    def ausloeser_vorlagen(self, w: Welt) -> list[Ausloeser]:
        """Nach jeder Zustandsänderung: Vorlagen neu rechnen, beim Wechsel von falsch auf wahr auslösen."""
        neu = self._vorlagen_werte(w)
        aus = [Ausloeser("ziel") for alt, jetzt in zip(self._vorlagen, neu) if jetzt and not alt]
        self._vorlagen = neu
        return aus

    def ende_zeitpunkt(self, w: Welt) -> float | None:
        """Zeit-Auslöser „ende“: Zeitstempel des Helfers (Sekunden), sonst None."""
        return zahl(w.attribut(self.r.ende, "timestamp"))

    # ---- Hilfen -----------------------------------------------------------------------------------------------------

    def _an(self, w: Welt, entity_id: str | None) -> bool:
        return entity_id not in ("", None) and w.zustand(entity_id) == "on"

    def _haelt(self, w: Welt) -> bool:
        """„Laden & Halten“ hält gerade über die Entladesperre (Schalter und Merker an)."""
        return self._an(w, self.r.halten) and self._an(w, self.r.merker)

    def _ziel_erreicht(self, w: Welt) -> bool:
        return any(self._vorlagen_werte(w))

    def _altes_ende(self, w: Welt, a: Ausloeser) -> bool:
        """B-182: Hat dieser Lauf gewartet und inzwischen jemand einen anderen Modus gestartet, steht in „Ende“ noch das alte Ende
        (das neue setzt erst der Lauf nach dem Moduswechsel). Höchstens 10 Minuten, falls es sich gar nicht setzen lässt; nach
        einem Neustart sind beide gleich alt."""
        m, e = w.geaendert(self.r.modus), w.geaendert(self.r.ende)
        return (a.id != "start" and w.gibt_es(self.r.modus) and w.gibt_es(self.r.ende) and m is not None and e is not None
                and (m - e).total_seconds() > 5 and (w.jetzt() - m).total_seconds() < 600)

    def _umgestellt_nach(self, w: Welt) -> float | None:
        """So viele Sekunden nach dem Akku-Modus wechselte der Steuermodus zuletzt (negativ: davor)."""
        m, s = w.geaendert(self.r.modus), w.geaendert(self.r.steuermodus)
        return None if m is None or s is None else (s - m).total_seconds()

    def passt(self, w: Welt) -> bool:
        """Steht der Steuermodus so, wie es der Akku-Modus verlangt?"""
        o = self.o
        return w.zustand(self.r.steuermodus) == {AUTOMATIK: o.auto, LADEN: o.laden, ENTLADEN: o.entladen}.get(w.zustand(self.r.modus))

    def _melde(self, anlass: str, titel: str, text: str, log_text: str) -> Meldung:
        """Meldung in der ganzen Sprache, dazu dasselbe fürs Logbuch. ``titel``: Schlüssel in ``TEXTE``."""
        return Meldung(anlass, self.t[titel], text, log=(self.tl[titel], log_text))

    def _log(self, text: str) -> Logbuch:
        return Logbuch(self.tl["name"], text, self.r.modus)

    # ---- Ablauf -----------------------------------------------------------------------------------------------------

    def lauf(self, w: SteuerWelt, a: Ausloeser) -> Lauf:  # noqa: C901 – folgt dem Blueprint Schritt für Schritt
        r, o, t, tl = self.r, self.o, self.t, self.tl
        erlaubt = self.e.erlaubt
        # Handbetrieb (ab 1.56.0, B-118): bis „Handbetrieb bis“ keine Korrektur durch Prüfung und Neustart
        hb_ts = w.attribut(r.handbetrieb, "timestamp") if r.handbetrieb else None
        hand = isinstance(hb_ts, numbers.Number) and hb_ts > w.jetzt().timestamp()
        gesperrt = (a.id in LAUF_IDS_SPERRE and len(erlaubt) > 0 and a.neu is not None and a.user_id is not None
                    and a.user_id not in erlaubt and not (a.id == "modus" and a.neu == AUTOMATIK))

        # ---- choose (der erste passende Zweig) ----
        modus = w.zustand(r.modus)
        if gesperrt:
            # Sperre: Änderung eines nicht erlaubten Benutzers zurücknehmen
            person = w.person(a.user_id)
            eid = a.entity_id or ""
            alt_ok = a.alt is not None and a.alt not in FEHLT
            if eid.startswith("input_select."):
                yield from self._automatik(w, eid)
            elif eid.startswith("input_number.") and alt_ok:
                yield Aufruf("input_number.set_value", eid, {"value": float(a.alt)})
            elif eid.startswith("select.") and alt_ok:
                yield Aufruf("select.select_option", eid, {"option": a.alt})
            elif eid.startswith("number.") and alt_ok:
                yield Aufruf("number.set_value", eid, {"value": float(a.alt)})
            yield self._melde("sperre", "gesperrt_titel", *(
                x["gesperrt"].format(wer=person or x["wer"], name=a.name, neu=self._modus(x, a.neu)) for x in (t, tl)))
        elif a.id == "modus" and modus in (LADEN, ENTLADEN):
            # Laden aus Netz / Entladen starten: Ende = jetzt + Höchstdauer
            ende = w.jetzt() + timedelta(hours=zahl(w.zustand(r.dauer), 3))
            yield Aufruf("input_datetime.set_datetime", r.ende, {"timestamp": int(ende.timestamp())})
        # 2.0 (Fund am Nachbau 19.12.): ohne Modus-Helfer (noch nicht angelegt → „unknown“) läuft nichts, das enden
        # könnte – sonst meldete die Prüfung „unknown beendet: Höchstdauer abgelaufen“. Im Blueprint ab 1.73.0 (B-154) ebenso.
        # ab 1.74.0 (B-182) gilt „Ziel oder Höchstdauer“ für jeden dieser Auslöser und wird hier frisch gelesen: Der Lauf kann
        # gewartet haben, und inzwischen hat jemand einen anderen Modus gestartet.
        elif (a.id in ("ziel", "ende", "start", "pruefung") and modus != AUTOMATIK and modus not in FEHLT
              and ((w.jetzt().timestamp() >= zahl(w.attribut(r.ende, "timestamp"), 0) - 2 and not self._altes_ende(w, a))
                   or self._ziel_erreicht(w))):
            # Ziel erreicht, Höchstdauer abgelaufen oder (Neustart, Prüfung) inzwischen abgelaufen → Automatik
            grund = "grund_ziel" if a.id != "ende" and self._ziel_erreicht(w) else "grund_dauer"
            war = w.zustand(r.modus)
            beendet = o.laden if war == LADEN else o.entladen
            # ab 1.38.0 (B-038): Hält „Laden & Halten“ über die Entladesperre, gleich auf „Entladen sperren“
            sperre_direkt = (war == LADEN and self._haelt(w) and not self._an(w, r.bremse) and w.zustand(r.steuermodus) not in FEHLT
                             and o.sperren in (w.attribut(r.steuermodus, "options") or []))
            if sperre_direkt:
                yield from self._sperre_setzen(w)
                if w.zustand(r.steuermodus) == o.sperren:
                    yield self._log(tl["direkt_ok"].format(opt=o.sperren))
                else:
                    yield self._log(tl["direkt_nein"].format(opt=o.sperren, ist=w.zustand(r.steuermodus)))
            yield from self._automatik(w, r.modus)
            # Bis „auto“ geschrieben ist, kommt hier nichts, was dauert (1.x B-269): Der Wechsel auf „Automatik“ weckt auch Lade-Bremse
            # und Lade-Grenze. Sind sie schneller, hebt „auto“ ihre Begrenzung bis zu ihrem nächsten Takt wieder auf.
            wr_weg = w.zustand(r.steuermodus) in FEHLT
            # ab 1.74.0 (B-178): Ist der Wechselrichter gerade nicht erreichbar, sichern und bis 15 s warten – ein Befehl jetzt ginge
            # verloren
            if wr_weg:
                yield SICHERN
                yield Warte(lambda: w.zustand(r.steuermodus) not in FEHLT or w.zustand(r.modus) != AUTOMATIK, 15)
            # ab 1.73.2 (B-175): den Steuermodus gleich hier auf „auto“, vor der Meldung. Der Abgleich nach dem Wechsel auf
            # „Automatik“ ist ein eigener Lauf und wartet, bis dieser fertig ist – so lange lüde oder entlüde der Akku weiter.
            # Nur, solange noch der beendete Modus eingestellt ist. Kontrolle und Wiederholung macht weiter der Abgleich.
            # Oder die eigene Entladesperre, wenn „Laden & Halten“ endete, während der Wechselrichter sie gerade annahm.
            # Steht er schon auf „auto“ (von selbst zurückgefallen), einmal nachschreiben: Das richtet auch die Raten (ab 1.74.0).
            if w.zustand(r.modus) == AUTOMATIK and (
                    w.zustand(r.steuermodus) == beendet
                    or (w.zustand(r.steuermodus) == o.auto and not self._haelt(w))
                    or (sperre_direkt and w.zustand(r.steuermodus) == o.sperren and not self._haelt(w))):
                yield Aufruf("select.select_option", r.steuermodus, {"option": o.auto}, weiter=True)
            # Gleich sichern (1.x B-251): Der Lauf für den Moduswechsel wartet, bis dieser hier samt Meldung fertig ist. Nach einem
            # Absturz dazwischen lüde der Akku sonst noch einmal.
            if not wr_weg:
                yield SICHERN
            # bis 16 s nach dem Wechsel auf „Automatik“ warten, ob „auto“ ankommt
            if w.zustand(r.modus) == AUTOMATIK and w.zustand(r.steuermodus) in (beendet, *FEHLT):
                rest = 16 - (w.jetzt() - (w.geaendert(r.modus) or w.jetzt())).total_seconds()
                yield Warte(lambda: w.zustand(r.steuermodus) == o.auto or w.zustand(r.modus) != AUTOMATIK, int(round(max(rest, 1))))
            # B-178: Steht „auto“ dann (spätestens 15 s nach dem Wechsel), laufen auch die Zusatz-Aktionen hier, und der Abgleich
            # danach schreibt nichts mehr („ende_fertig“, dieselbe Bedingung). Sonst käme sein Schreiben nach einer langsamen
            # Meldung mit der Notstromreserve von Laden & Halten zusammen – beides zugleich stört den Wechselrichter.
            nach = self._umgestellt_nach(w)
            ende_auto = (w.zustand(r.modus) == AUTOMATIK and w.zustand(r.steuermodus) == o.auto and nach is not None and nach <= 15
                         and not self._haelt(w))
            direkt_gesperrt = sperre_direkt and w.zustand(r.steuermodus) == o.sperren and self._haelt(w)
            meldung = self._melde("ende", "ende_titel", *(
                x["ende"].format(war=self._modus(x, war), grund=x[grund], soc=runden(w.zustand(r.soc), "?"),
                                 rest=x["ende_gesperrt"] if direkt_gesperrt else x["ende_auto"]) for x in (t, tl)))
            yield Zugleich(zweige=((self._skript(w, sperre_gilt=True),) if ende_auto else ()) + (self._nur(meldung),))

        # Jeden Wechsel des Akku-Modus gleich sichern, sobald „Ende“ steht und bevor der Wechselrichter umgestellt wird (1.x B-251):
        # Nach einem Absturz wäre das Laden aus dem Netz sonst vergessen – oder es begänne von selbst neu, obwohl es schon beendet war.
        # Bei „Automatik“ kommt „auto“ zuerst (1.x B-269), dann sichert der Abgleich.
        sichern = (a.id == "modus" and not gesperrt and a.alt is not None and a.neu is not None and a.alt != a.neu
                   and a.neu not in ("unavailable", "unknown"))
        if sichern and a.neu != AUTOMATIK:
            yield SICHERN

        # ---- ab 1.47.0 (B-073): Stand vor dem Abgleich, für den Rückfall-Hinweis am Ende ----
        # rf_korrektur ist dieselbe Bedingung wie „korrektur“ im Abgleich (dort zusätzlich „ist“ verfügbar – das folgt hier
        # aus den Werten in rf_abw)
        rf_modus = w.zustand(r.modus)
        rf_vorher = w.zustand(r.steuermodus)
        rf_soll = {AUTOMATIK: o.auto, LADEN: o.laden, ENTLADEN: o.entladen}.get(rf_modus, "")
        rf_start = w.jetzt().timestamp()
        # Was Prüfung und Neustart richtigstellen. Bei „Automatik“ nur „Laden“ und „Entladen“ – alles andere kann von einer anderen
        # Funktion oder von Hand sein. Läuft ein Modus, ab 1.74.0 auch der entgegengesetzte (B-182) und die Entladesperre (B-183):
        # Beide heißen, dass der Befehl nach dem Moduswechsel nicht ankam. Danach richtet sich auch die Warnung unten.
        rf_abw = {AUTOMATIK: (o.laden, o.entladen), LADEN: (o.auto, o.entladen, o.sperren),
                  ENTLADEN: (o.auto, o.laden, o.sperren)}.get(rf_modus, ())
        rf_melden = a.id != "pruefung" or w.jetzt().minute % 30 < 5
        rf_seit = w.geaendert(r.modus)
        rf_korrektur = (a.id in ("pruefung", "start") and not gesperrt and not hand and rf_soll != "" and w.gibt_es(r.modus)
                        and rf_seit is not None and (w.jetzt() - rf_seit).total_seconds() > 120 and rf_vorher in rf_abw)

        # ---- Abgleich: Steuermodus passend zum Akku-Modus setzen, mit Kontrolle und Wiederholung ----
        if a.id in ("modus", "pruefung", "start") and not gesperrt:
            modus = w.zustand(r.modus)
            soll = {AUTOMATIK: o.auto, LADEN: o.laden, ENTLADEN: o.entladen}.get(modus, "")
            ist = w.zustand(r.steuermodus)
            seit = w.geaendert(r.modus)
            ruhig = w.gibt_es(r.modus) and seit is not None and (w.jetzt() - seit).total_seconds() > 120
            abweichung = (a.id in ("pruefung", "start") and ruhig and ist not in ("unavailable", "unknown", "")
                          and modus == rf_modus and ist in rf_abw)
            korrektur = abweichung and not hand
            # ab 1.38.0: Steht nach dem Ende von „Laden aus Netz“ schon „Entladen sperren“ für Laden & Halten, nicht
            # mit „auto“ überschreiben. ab 1.73.2 auch nicht, wenn schon „auto“ steht: Dann wurde Laden & Halten gleich wieder
            # eingeschaltet und setzt die Sperre selbst – ein zweites „auto“ käme danach an und höbe sie auf.
            sperre_bleibt = (a.id == "modus" and modus == AUTOMATIK and self._haelt(w)
                             and (ist == o.sperren
                                  or (ist == o.auto and a.alt == LADEN and not self._an(w, r.bremse)
                                      and o.sperren in (w.attribut(r.steuermodus, "options") or []))))
            # ab 1.73.2 (B-175): Musste dieser Lauf auf eine langsame Meldung warten, steht der Steuermodus schon auf „auto“, und
            # eine andere Funktion (Ladesperre, Lade-Grenze, Bremse) kann ihn seither gestellt haben. Dann nicht überschreiben –
            # außer ein Mensch hat „Automatik“ selbst gewählt. Nach „Entladen“ (ab 1.80.0, B-276) nur, wenn ihn nachweislich jemand
            # gestellt hat: Ein Wechselrichter, der „Entladen“ nicht annimmt und von selbst auf einen anderen Modus fiel, bliebe
            # sonst dort hängen. Ohne Nachweis gilt „auto“, und die Begrenzung kommt mit ihrer nächsten Prüfung wieder.
            # Verglichen wird mit dem Akku-Modus von jetzt, im Blueprint mit dem des Auslösers: Wechselt er in der Wartezeit noch einmal, schreibt
            # das Blueprint einmal öfter „auto“.
            gestellt = w.geaendert(r.steuermodus)
            seither_gestellt = (a.id == "modus" and modus == AUTOMATIK and a.neu is not None and a.user_id is None and a.alt in (LADEN, ENTLADEN)
                                and ist not in (o.auto, o.laden, o.entladen, o.sperren, "unavailable", "unknown", "")
                                and seit is not None and gestellt is not None and gestellt > seit
                                and (a.alt == LADEN or w.gestellt(r.steuermodus, r.modus)))
            # ab 1.74.0 (B-178): Der Lauf, der den Modus beendet hat, hat „auto“ gestellt und die Zusatz-Aktionen ausgeführt
            # („ende_auto“ oben) – nicht noch einmal schreiben. Wählt jemand „Automatik“ selbst, gilt das nicht: Noch einmal „auto“
            # richtet auch die Raten. Stand „auto“ schon vor dem Wechsel, gilt es nur, wenn wirklich der eigene Lauf beendet hat und
            # nicht eine andere Funktion. Nach dem Neuladen (NACHHOLEN) nie: Der Lauf davor kam nicht zu Ende.
            nach = self._umgestellt_nach(w)
            ende_fertig = (a.id == "modus" and a.daten != NACHHOLEN and modus == AUTOMATIK and ist == o.auto and a.neu is not None
                           and a.user_id is None and a.alt in (LADEN, ENTLADEN) and nach is not None
                           and (nach >= 0 or self._beendet == seit) and nach <= 15 and not self._haelt(w))
            schreiben = soll != "" and (a.id == "modus" or korrektur) and not sperre_bleibt and not seither_gestellt and not ende_fertig
            # Wechsel auf „Automatik“: gleich nach dem ersten Schreiben von „auto“ sichern (1.x B-269). Ist nichts zu schreiben oder der
            # Wechselrichter nicht erreichbar, gleich hier
            sichern_danach = sichern and a.neu == AUTOMATIK and schreiben and ist not in ("unavailable", "unknown")
            if sichern and a.neu == AUTOMATIK and not sichern_danach:
                yield SICHERN
            # Handbetrieb: nicht zurückstellen, nur ins Logbuch (bei der Prüfung höchstens alle 30 Minuten)
            if hand and abweichung and soll != "" and (a.id != "pruefung" or w.jetzt().minute % 30 < 5):
                yield self._log(tl["hand"].format(bis=zeit_text(w, hb_ts, tl["hand_zeit"]), ist=ist, modus=self._modus(tl, modus)))
            if schreiben:
                # bis zu 5 Versuche: setzen, bis 10 s auf den neuen Zustand warten, sonst 10/20/30/40 s Pause
                # ab 1.74.0 (B-184): vor jedem Versuch noch einmal lesen. War der Wechselrichter gerade nicht verfügbar, stand die
                # Entladesperre von Laden & Halten vielleicht schon – dann nicht mit „auto“ aufheben.
                sperre_da = lambda: soll == o.auto and w.zustand(r.steuermodus) == o.sperren and self._haelt(w)  # noqa: E731
                # ab 1.79.1 (B-274): Festhalten, ob der Modus angekommen ist. Das Sichern dauert, und bis es fertig ist, kann die Lade-Bremse
                # schon begrenzen – noch einmal „auto“ höbe ihre Begrenzung auf. Das Blueprint sieht vor dem Sichern nach und danach wieder;
                # hier geht beides zugleich, so zählt auch ein „auto“, das der Wechselrichter erst währenddessen meldet.
                gesetzt = False

                def da() -> bool:
                    nonlocal gesetzt
                    gesetzt = gesetzt or w.zustand(r.steuermodus) == soll
                    return gesetzt

                stellen = Aufruf("select.select_option", r.steuermodus, {"option": soll}, weiter=True)
                if not sperre_da():
                    yield stellen
                    da()  # gleich nachsehen wie das Blueprint: Bis das Warten beginnt, kann die Bremse schon umgestellt haben (Z-237)
                warten = Warte(lambda: da() or sperre_da(), 10)
                yield Zugleich(zweige=(_nur(SICHERN), _nur(warten))) if sichern_danach else warten
                i = 0
                while not da() and not sperre_da() and i < 4:
                    i += 1
                    yield Warte(da, i * 10)  # die Pause endet, sobald der Modus doch noch ankommt
                    if not da() and not sperre_da():
                        yield stellen
                        yield Warte(da, 10)
                # Hier festhalten, ob es geklappt hat: Stellt eine andere Funktion den Steuermodus um, während unten die
                # Zusatz-Aktionen oder die Meldung laufen, ist das kein Fehler dieses Laufs.
                if da():
                    # die Leistung schreibt ab 1.44.6 der Block „Leistung“ unten (mit Kontrolle und Wiederholung)
                    yield Zugleich(zweige=((self._skript(w),) if modus == AUTOMATIK else ())
                                   + ((self._korrigiert(ist, modus, soll),) if korrektur else ()))
                elif not sperre_da():
                    # B-183: „versucht es wieder“ nur, wenn die Prüfung diesen Steuermodus auch richtigstellt (rf_abw)
                    jetzt_auf = w.zustand(r.steuermodus)
                    art = (("fehler_hand" if hand else "fehler") if jetzt_auf in rf_abw
                           else "fehler_weg" if jetzt_auf in FEHLT else "fehler_sonst")
                    text, log_text = (x[art].format(soll=soll, ist=jetzt_auf, modus=self._modus(x, modus)) for x in (t, tl))
                    yield self._log(log_text)
                    # sofort; bei der Prüfung alle 5 min nur zur vollen und halben Stunde (ins Logbuch jedes Mal)
                    if a.id != "pruefung" or w.jetzt().minute % 30 < 5:
                        yield self._melde("fehler", "fehler_titel", text, log_text)

        # B-073: Hat die Korrektur gegriffen? Nur dann gilt ein Wechsel zurück auf den alten Wert unten als Rückfall – sonst
        # (alle Versuche gescheitert) bleibt es bei der Warnung „ließ sich nicht stellen“
        rf_gesetzt = rf_korrektur and w.zustand(r.steuermodus) == rf_soll

        # ---- Leistung (ab 1.44.6, B-083): Netz-Lade-/Entladeleistung schreiben, mit Kontrolle und bis zu 3 Versuchen ----
        yield from self._leistung(w, a, gesperrt, hand)

        # ---- ab 1.47.0 (B-073): Rückfall gleich nach der Korrektur – bis 60 s nach Beginn beobachten ----
        if rf_gesetzt and w.zustand(r.modus) == rf_modus:
            rest = 60 - (w.jetzt().timestamp() - rf_start)
            yield Warte(lambda: w.zustand(r.steuermodus) != rf_soll or w.zustand(r.modus) != rf_modus, int(round(max(rest, 1))))
            if w.zustand(r.modus) == rf_modus and w.zustand(r.steuermodus) == rf_vorher:
                text, log_text = (x["rueckfall"].format(vorher=rf_vorher, soll=rf_soll, modus=self._modus(x, rf_modus))
                                  for x in (t, tl))
                yield self._log(log_text)
                # sofort; bei der Prüfung alle 5 min nur zur vollen und halben Stunde (ins Logbuch jedes Mal)
                if rf_melden:
                    yield self._melde("fehler", "fehler_titel", text, log_text)

        # ---- ab 1.79.5 (B-261): eine Entladesperre, die niemand mehr kennt ----
        if a.id == "pruefung" and not hand and w.zustand(r.modus) == AUTOMATIK and self._vergessen(w):
            text, log_text = (x["vergessen"].format(sperren=o.sperren, auto=o.auto) for x in (t, tl))
            yield self._log(log_text)
            yield self._melde("fehler", "fehler_titel", text, log_text)

    def _vergessen(self, w: Welt) -> bool:
        """Ist das Entladen seit gut 6 Stunden gesperrt, und weder Laden & Halten noch das Spitzenkappen stehen dahinter? Nur melden,
        nicht lösen: Die Sperre kann gewollt sein, etwa während das Auto lädt. Genau eine Prüfung liegt im 73. Abschnitt von 5 Minuten
        nach dem Beginn, darum kommt die Meldung ohne eigenen Merker nur einmal. Ist der Wechselrichter zwischendurch weg oder startet
        Home Assistant neu, zählt die Zeit neu. Ein nicht lesbarer Merker gilt als „sperrt noch“."""
        r = self.r
        seit = w.geaendert(r.steuermodus)
        if w.zustand(r.steuermodus) != self.o.sperren or seit is None:
            return False
        spitzen = str(w.zustand(r.spitzen)) if r.spitzen else ""
        return (w.jetzt().timestamp() // 300 - seit.timestamp() // 300 == 73 and not self._an(w, r.halten)
                and not (r.merker and w.zustand(r.merker) in ("on", "unavailable"))
                and spitzen != "unavailable" and re.search(r'"s" *: *"an"', spitzen) is None)

    def _leistung(self, w: Welt, a: Ausloeser, gesperrt: bool, hand: bool = False) -> Lauf:
        """Nach Moduswechsel und geänderter Leistung immer; bei Prüfung und Start nur, wenn sie sichtbar nicht passt (0 W
        oder mehr als eingestellt). Weniger bleibt (Sanftes Netzladen, Lastspitzen). Nur wenn der Steuermodus passt."""
        r, o, t, tl = self.r, self.o, self.t, self.tl
        l_modus = w.zustand(r.modus)
        l_ent = r.netz_laden if l_modus == LADEN else r.netz_entladen if l_modus == ENTLADEN else ""
        l_steuer = o.laden if l_modus == LADEN else o.entladen if l_modus == ENTLADEN else ""
        # eingestellte Leistung, höchstens so viel, wie die Zahl der Integration annimmt (Attribut „max“)
        p = runden(zahl(w.zustand(r.leistung), 2000))
        m = w.attribut(l_ent, "max") if l_ent else None
        l_soll = int(min([p, zahl(m, p)]) if isinstance(m, numbers.Number) else p)
        l_ist = zahl(w.zustand(l_ent)) if l_ent else None
        jetzt = w.jetzt()

        def seit(e: str) -> float | None:
            g = w.geaendert(e) if w.gibt_es(e) else None
            return None if g is None else (jetzt - g).total_seconds()

        s_modus, s_leistung, s_steuer = seit(r.modus), seit(r.leistung), seit(r.steuermodus)
        l_ruhig = s_modus is not None and s_modus > 120 and s_leistung is not None and s_leistung > 60
        # nicht passend heißt auch: noch nicht verfügbar (gleich nach einem oben korrigierten Steuermodus)
        l_korrektur = a.id in ("pruefung", "start") and l_ruhig and not _passt(l_ist, l_soll) and not hand
        # Steuermodus gerade erst (oben) korrigiert: dessen Meldung genügt
        l_frisch = s_steuer is not None and s_steuer < 90
        if gesperrt or l_ent == "" or w.zustand(r.steuermodus) != l_steuer or not (a.id in ("modus", "leistung") or l_korrektur):
            return
        yield Warte(lambda: w.zustand(l_ent) not in FEHLT, 30)
        # bis zu 3 Versuche: schreiben, bis 10 s warten, bis sie passt, sonst 10/20 s Pause
        ok = lambda: _passt(zahl(w.zustand(l_ent)), l_soll)  # noqa: E731
        i = 0
        while True:
            i += 1
            yield Aufruf("number.set_value", l_ent, {"value": l_soll}, weiter=True)
            yield Warte(ok, 10)
            if not ok() and i < 3:
                yield Pause(i * 10)
            if ok() or i >= 3:
                break
        l_ok = ok()
        art = "art_laden" if l_modus == LADEN else "art_entladen"
        if l_ok and l_korrektur and not l_frisch and l_ist is not None:
            text, log_text = (x["l_korrektur"].format(art=x[art], ist=runden(l_ist), soll=l_soll) for x in (t, tl))
            yield self._log(log_text)
            yield self._melde("korrektur", "korrektur_titel", text, log_text)
        if not l_ok:
            text, log_text = (x["l_fehler_hand" if hand else "l_fehler"].format(art=x[art], soll=l_soll, jetzt=w.zustand(l_ent),
                                                                                modus=self._modus(x, l_modus))
                              for x in (t, tl))
            yield self._log(log_text)
            # sofort; bei der Prüfung alle 5 min nur zur vollen und halben Stunde (ins Logbuch jedes Mal)
            if a.id != "pruefung" or w.jetzt().minute % 30 < 5:
                yield self._melde("fehler", "fehler_titel", text, log_text)

    def _automatik(self, w: Welt, eid: str) -> Lauf:
        """Den Akku-Modus selbst auf „Automatik“ stellen und merken, seit wann das gilt (B-178)."""
        lief = w.zustand(self.r.modus) != AUTOMATIK
        yield Aufruf("input_select.select_option", eid, {"option": AUTOMATIK})
        if lief and w.zustand(self.r.modus) == AUTOMATIK:
            self._beendet = w.geaendert(self.r.modus)

    # ---- Zweige für ``Zugleich`` ----

    def _skript(self, w: Welt, sperre_gilt: bool = False) -> Lauf:
        """Zusatz-Aktionen 3 s nach „auto“ – nur, wenn es dann noch gilt: Hat in den 3 s jemand gesperrt oder begrenzt, höben sie
        das wieder auf. ``sperre_gilt``: auch nicht, wenn „Laden & Halten“ inzwischen hält (am Ende eines Modus, B-178)."""
        yield Pause(3)
        if w.zustand(self.r.steuermodus) in (self.o.auto, *FEHLT) and not (sperre_gilt and self._haelt(w)) and self.e.skript:
            yield Aufruf(self.e.skript)

    def _korrigiert(self, ist: str, modus: str, soll: str) -> Lauf:
        text, log_text = (x["korrektur"].format(ist=ist, modus=self._modus(x, modus), soll=soll) for x in (self.t, self.tl))
        yield self._log(log_text)
        yield self._melde("korrektur", "korrektur_titel", text, log_text)

    @staticmethod
    def _nur(schritt: Any) -> Lauf:
        yield schritt

    def _sperre_setzen(self, w: Welt) -> Lauf:
        """Bis zu 3 Versuche „Entladen sperren“; Schluss, sobald Laden & Halten endet."""
        r, o = self.r, self.o
        i = 0
        while True:
            i += 1
            yield Aufruf("select.select_option", r.steuermodus, {"option": o.sperren}, weiter=True)
            yield Warte(lambda: w.zustand(r.steuermodus) == o.sperren or not w.zustand(r.halten) == "on"
                        or not w.zustand(r.merker) == "on", 10)
            if w.zustand(r.steuermodus) != o.sperren and i < 3 and self._haelt(w):
                yield Pause(i * 10)
            if w.zustand(r.steuermodus) == o.sperren or i >= 3 or not self._haelt(w):
                break
