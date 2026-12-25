"""Akku-Steuerung (Modus, Leistung, Ziel, Ende) ohne Home Assistant – Baustein 1 (Z-032 im Backlog 2.0).

Übertragen aus dem Blueprint ``fronius_akku_steuerung(.yaml/_en.yaml)`` des Karten-Pakets 1.x, Stand v1.73.2 (zuletzt
geändert: am Ende erst der Wechselrichter, dann die Meldung, B-175, und Bedingung vor dem Einreihen, B-176; davor
``ef3ce93``: Handbetrieb, B-118; ``b85b385``: Hinweis, wenn der Steuermodus gleich nach einer Korrektur
zurückfällt, B-073; ``4f8ae10``: Netz-Lade-/Entladeleistung mit Kontrolle, B-083). Ziel ist dasselbe Verhalten, nicht ein besseres. Der Prüfstand ``dev/s1/``
fährt den Blueprint und diesen Ablauf durch dieselben Szenarien und vergleicht alles, was geschrieben und gemeldet
wird, sekundengenau (S-1).

**Helfer statt eigener Entitäten (Übergang):** Den Akku-Modus und die anderen Helfer lesen und schreiben 15 weitere
Blueprints von 1.x (Vollladen, Zeitplan, Netzziel … starten das Laden über „Laden aus Netz“). Solange die nicht in 2.0
sind, arbeitet dieser Ablauf auf denselben Helfern wie die alte Automation – welche, steht in ``SteuerRollen``.

**Auslöser wie im Blueprint:** Zustand von Modus, Leistung, Ziel/Höchstdauer und den drei Wechselrichter-Entitäten
(jede Änderung, auch nur von Attributen), zwei Vorlagen (Ziel beim Laden/Entladen, nur beim Wechsel von falsch auf
wahr), die Uhrzeit des Endes, der Start und alle 5 Minuten. Läufe nacheinander („queued“, höchstens 10 in der Schlange).

**Bewusste Abweichungen:**
- Ein Aufruf ohne ``continue_on_error``, der scheitert, beendet den ganzen Lauf (wie Home Assistant). Der alte Prüfstand
  beendete nur den inneren Block – in keinem Szenario sichtbar.
- Die Vorlagen-Auslöser übernehmen beim Start ihren Wert, ohne auszulösen (wie Home Assistant). Der alte Prüfstand
  begann mit „falsch“.
- Was mit Meldungen passiert, die nicht ankommen, entscheidet der Treiber (siehe steuerung.py), nicht dieser Ablauf.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
import numbers

from .ablauf import FEHLT, Aufruf, Ausloeser, Logbuch, Lauf, Meldung, Pause, Warte, Welt, runden, zahl, zeit_text
from .sprachen import IM_CODE, logsprache, sprache, texte

AUTOMATIK, LADEN, ENTLADEN = "Automatik", "Laden aus Netz", "Entladen"
LAUF_IDS_SPERRE = ("modus", "leistung", "einstellung", "direkt")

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
        "art_laden": "Netz-Ladeleistung",
        "art_entladen": "Netz-Entladeleistung",
        "l_korrektur": "Die {art} stand auf {ist} W, eingestellt sind {soll} W – neu geschrieben.",
        "l_fehler": "Achtung: Die {art} ließ sich nicht auf {soll} W stellen (steht auf {jetzt} W, Akku-Modus „{modus}“). "
                    "Die Automation versucht es alle 5 Minuten wieder.",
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
        "art_laden": "grid charge power",
        "art_entladen": "grid discharge power",
        "l_korrektur": "The {art} was {ist} W, the setting is {soll} W – written again.",
        "l_fehler": "Warning: the {art} could not be set to {soll} W (it is {jetzt} W, battery mode “{modus}”). The "
                    "automation retries every 5 minutes.",
        "rueckfall": "Warning: right after the correction the storage control mode was back at “{vorher}” (it had been "
                     "set to “{soll}”, battery mode “{modus}”). Usually a second program is then writing to the inverter "
                     "via Modbus – another Modbus tool, a second integration or an automation. Only one of them may "
                     "control the storage. The fronius_modbus log gives hints (Settings → System → Logs). The automation "
                     "sets it right again at every check (every 5 minutes).",
    },
}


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


def _passt(g: float | None, soll: int) -> bool:
    """``g is number and ((g - soll) | abs <= 20 or [soll, 100] | min <= g <= [soll, 100] | max)`` (B-083)."""
    return g is not None and (abs(g - soll) <= 20 or min(soll, 100) <= g <= max(soll, 100))


def erlaubte(text: str | None) -> tuple[str, ...]:
    """Wie ``(allowed_users or '').split(',') | map('trim') | reject('eq', '')``."""
    return tuple(t.strip() for t in str(text or "").split(",") if t.strip())


class Grundsteuerung:
    """Ein Ablauf je Auslöser, dazu die Auslöser selbst. Kein Zustand außer den Vorlagen-Auslösern."""

    def __init__(self, rollen: SteuerRollen, optionen: SteuerOptionen | None = None,
                 einstellungen: SteuerEinstellungen | None = None) -> None:
        self.r = rollen
        self.o = optionen or SteuerOptionen()
        self.e = einstellungen or SteuerEinstellungen()
        self.t = texte(TEXTE, __name__, self.e.sprache)
        self.tl = texte(TEXTE, __name__, logsprache(self.e.sprache))  # fürs Logbuch
        # Der Helfer kennt den Modus nur auf Deutsch. Deutsch und Englisch nennen ihn wie 1.x, die übrigen Sprachen übersetzt.
        self.modi = {} if sprache(self.e.sprache) in IM_CODE else self.t["modi"]
        self._vorlagen = [False, False]

    def _modus(self, x: dict, modus: str | None) -> str | None:
        """So heißt der Akku-Modus im Text ``x`` (die Logbuch-Zeile nennt den Wert des Helfers)."""
        return self.modi.get(modus, modus) if x is self.t else modus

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

    def _ziel_erreicht(self, w: Welt) -> bool:
        return any(self._vorlagen_werte(w))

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

    def lauf(self, w: Welt, a: Ausloeser) -> Lauf:  # noqa: C901 – folgt dem Blueprint Schritt für Schritt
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
                yield Aufruf("input_select.select_option", eid, {"option": AUTOMATIK})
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
        elif (a.id in ("ziel", "ende", "start", "pruefung") and modus != AUTOMATIK and modus not in FEHLT
              and (a.id not in ("start", "pruefung") or w.jetzt().timestamp() >= zahl(w.attribut(r.ende, "timestamp"), 0)
                   or self._ziel_erreicht(w))):
            # Ziel erreicht, Höchstdauer abgelaufen oder (Neustart, Prüfung) inzwischen abgelaufen → Automatik
            ziel_erreicht = self._ziel_erreicht(w)
            grund = "grund_ziel" if a.id == "ziel" or (a.id != "ende" and ziel_erreicht) else "grund_dauer"
            war = w.zustand(r.modus)
            # ab 1.38.0 (B-038): Hält „Laden & Halten“ über die Entladesperre, gleich auf „Entladen sperren“
            sperre_direkt = (war == LADEN and self._an(w, r.halten) and self._an(w, r.merker) and not self._an(w, r.bremse)
                             and w.zustand(r.steuermodus) not in FEHLT
                             and o.sperren in (w.attribut(r.steuermodus, "options") or []))
            if sperre_direkt:
                yield from self._sperre_setzen(w)
                if w.zustand(r.steuermodus) == o.sperren:
                    yield self._log(tl["direkt_ok"].format(opt=o.sperren))
                else:
                    yield self._log(tl["direkt_nein"].format(opt=o.sperren, ist=w.zustand(r.steuermodus)))
            yield Aufruf("input_select.select_option", r.modus, {"option": AUTOMATIK})
            # ab 1.73.2 (B-175): den Steuermodus gleich hier auf „auto“, vor der Meldung. Der Abgleich nach dem Wechsel auf
            # „Automatik“ ist ein eigener Lauf und wartet, bis dieser fertig ist – so lange lüde oder entlüde der Akku weiter.
            # Nur, solange noch der beendete Modus eingestellt ist. Kontrolle, Wiederholung und Skript macht der Abgleich.
            # Oder die eigene Entladesperre, wenn „Laden & Halten“ endete, während der Wechselrichter sie gerade annahm.
            haelt = lambda: self._an(w, r.halten) and self._an(w, r.merker)  # noqa: E731
            if w.zustand(r.modus) == AUTOMATIK and (
                    w.zustand(r.steuermodus) == (o.laden if war == LADEN else o.entladen)
                    or (sperre_direkt and w.zustand(r.steuermodus) == o.sperren and not haelt())):
                yield Aufruf("select.select_option", r.steuermodus, {"option": o.auto}, weiter=True)
            direkt_gesperrt = sperre_direkt and w.zustand(r.steuermodus) == o.sperren and haelt()
            yield self._melde("ende", "ende_titel", *(
                x["ende"].format(war=self._modus(x, war), grund=x[grund], soc=runden(w.zustand(r.soc), "?"),
                                 rest=x["ende_gesperrt"] if direkt_gesperrt else x["ende_auto"]) for x in (t, tl)))

        # ---- ab 1.47.0 (B-073): Stand vor dem Abgleich, für den Rückfall-Hinweis am Ende ----
        # rf_korrektur ist dieselbe Bedingung wie „korrektur“ im Abgleich (dort zusätzlich „ist“ verfügbar – das folgt hier
        # aus den Werten auto/charge/discharge)
        rf_modus = w.zustand(r.modus)
        rf_vorher = w.zustand(r.steuermodus)
        rf_soll = {AUTOMATIK: o.auto, LADEN: o.laden, ENTLADEN: o.entladen}.get(rf_modus, "")
        rf_start = w.jetzt().timestamp()
        rf_melden = a.id != "pruefung" or w.jetzt().minute % 30 < 5
        rf_seit = w.geaendert(r.modus)
        rf_korrektur = (a.id in ("pruefung", "start") and not gesperrt and not hand and rf_soll != "" and w.gibt_es(r.modus)
                        and rf_seit is not None and (w.jetzt() - rf_seit).total_seconds() > 120
                        and ((rf_modus == AUTOMATIK and rf_vorher in (o.laden, o.entladen))
                             or (rf_modus in (LADEN, ENTLADEN) and rf_vorher == o.auto)))

        # ---- Abgleich: Steuermodus passend zum Akku-Modus setzen, mit Kontrolle und Wiederholung ----
        if a.id in ("modus", "pruefung", "start") and not gesperrt:
            modus = w.zustand(r.modus)
            soll = {AUTOMATIK: o.auto, LADEN: o.laden, ENTLADEN: o.entladen}.get(modus, "")
            ist = w.zustand(r.steuermodus)
            seit = w.geaendert(r.modus)
            ruhig = w.gibt_es(r.modus) and seit is not None and (w.jetzt() - seit).total_seconds() > 120
            abweichung = (a.id in ("pruefung", "start") and ruhig and ist not in ("unavailable", "unknown", "")
                          and ((modus == AUTOMATIK and ist in (o.laden, o.entladen)) or (modus in (LADEN, ENTLADEN) and ist == o.auto)))
            korrektur = abweichung and not hand
            # ab 1.38.0: Steht nach dem Ende von „Laden aus Netz“ schon „Entladen sperren“ für Laden & Halten, nicht
            # mit „auto“ überschreiben. ab 1.73.2 auch nicht, wenn schon „auto“ steht: Dann wurde Laden & Halten gleich wieder
            # eingeschaltet und setzt die Sperre selbst – ein zweites „auto“ käme danach an und höbe sie auf.
            sperre_bleibt = (a.id == "modus" and modus == AUTOMATIK and self._an(w, r.halten) and self._an(w, r.merker)
                             and (ist == o.sperren
                                  or (ist == o.auto and a.alt == LADEN and not self._an(w, r.bremse)
                                      and o.sperren in (w.attribut(r.steuermodus, "options") or []))))
            # ab 1.73.2 (B-175): Musste dieser Lauf auf eine langsame Meldung warten, steht der Steuermodus schon auf „auto“, und
            # eine andere Funktion (Ladesperre, Lade-Grenze, Bremse) kann ihn seither gestellt haben. Dann nicht überschreiben –
            # außer ein Mensch hat „Automatik“ selbst gewählt. Nur nach „Laden aus Netz“: Ein Wechselrichter, der „Entladen“
            # nicht annimmt und von selbst auf einen anderen Modus fiel, bliebe sonst dort hängen.
            gestellt = w.geaendert(r.steuermodus)
            seither_gestellt = (a.id == "modus" and modus == AUTOMATIK and a.neu is not None and a.user_id is None and a.alt == LADEN
                                and ist not in (o.auto, o.laden, o.entladen, o.sperren, "unavailable", "unknown", "")
                                and seit is not None and gestellt is not None and gestellt > seit)
            # Handbetrieb: nicht zurückstellen, nur ins Logbuch (bei der Prüfung höchstens alle 30 Minuten)
            if hand and abweichung and soll != "" and (a.id != "pruefung" or w.jetzt().minute % 30 < 5):
                yield self._log(tl["hand"].format(bis=zeit_text(w, hb_ts, tl["hand_zeit"]), ist=ist, modus=modus))
            if soll != "" and (a.id == "modus" or korrektur) and not sperre_bleibt and not seither_gestellt:
                # bis zu 5 Versuche: setzen, bis 10 s auf den neuen Zustand warten, sonst 10/20/30/40 s Pause
                i = 0
                while True:
                    i += 1
                    yield Aufruf("select.select_option", r.steuermodus, {"option": soll}, weiter=True)
                    yield Warte(lambda: w.zustand(r.steuermodus) == soll, 10)
                    if w.zustand(r.steuermodus) != soll and i < 5:
                        yield Pause(i * 10)
                    if w.zustand(r.steuermodus) == soll or i >= 5:
                        break
                if w.zustand(r.steuermodus) == soll:
                    # die Leistung schreibt ab 1.44.6 der Block „Leistung“ unten (mit Kontrolle und Wiederholung)
                    if korrektur:
                        text, log_text = (x["korrektur"].format(ist=ist, modus=self._modus(x, modus), soll=soll) for x in (t, tl))
                        yield self._log(log_text)
                        yield self._melde("korrektur", "korrektur_titel", text, log_text)
                    if modus == AUTOMATIK:
                        yield Pause(3)
                        if self.e.skript:
                            yield Aufruf(self.e.skript)
                else:
                    text, log_text = (x["fehler"].format(soll=soll, ist=w.zustand(r.steuermodus), modus=self._modus(x, modus))
                                      for x in (t, tl))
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
            text, log_text = (x["l_fehler"].format(art=x[art], soll=l_soll, jetzt=w.zustand(l_ent),
                                                   modus=self._modus(x, l_modus))
                              for x in (t, tl))
            yield self._log(log_text)
            # sofort; bei der Prüfung alle 5 min nur zur vollen und halben Stunde (ins Logbuch jedes Mal)
            if a.id != "pruefung" or w.jetzt().minute % 30 < 5:
                yield self._melde("fehler", "fehler_titel", text, log_text)

    def _sperre_setzen(self, w: Welt) -> Lauf:
        """Bis zu 3 Versuche „Entladen sperren“; Schluss, sobald Laden & Halten endet."""
        r, o = self.r, self.o
        halten = lambda: self._an(w, r.halten) and self._an(w, r.merker)  # noqa: E731
        i = 0
        while True:
            i += 1
            yield Aufruf("select.select_option", r.steuermodus, {"option": o.sperren}, weiter=True)
            yield Warte(lambda: w.zustand(r.steuermodus) == o.sperren or not w.zustand(r.halten) == "on"
                        or not w.zustand(r.merker) == "on", 10)
            if w.zustand(r.steuermodus) != o.sperren and i < 3 and halten():
                yield Pause(i * 10)
            if w.zustand(r.steuermodus) == o.sperren or i >= 3 or not halten():
                break
