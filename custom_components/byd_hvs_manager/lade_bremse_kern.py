"""Lade-Bremse (Zellschutz) ohne Home Assistant – Baustein 2 (Z-033 im Backlog 2.0).

Übertragen aus dem Blueprint ``fronius_akku_lade_bremse(.yaml/_en.yaml)`` des Karten-Pakets 1.x, Stand ``a2f6ff9``
(Paket 1.79.0). Ziel ist dasselbe Verhalten, nicht ein besseres. Der Prüfstand ``dev/s1/`` fährt Blueprint und Ablauf
durch dieselben Szenarien und vergleicht alles, was geschrieben und gemeldet wird (S-1).

Steigt die höchste Zelle beim Laden über den Startwert, begrenzt die Bremse die PV-Ladeleistung (Steuermodus
„PV-Ladebegrenzung“) auf 80 % der Ladeleistung, nie unter die Mindestleistung, und senkt alle 30 s weiter. Unter dem
Freigabewert, nach 10 min ohne Ladung, in einem anderen Akku-Modus oder wenn die Stufe auf „Aus“ geht, löst sie
(Freigabeleistung, dann „auto“, dann die Aktionen nach dem Lösen – in 2.0 ein Skript).

**Nicht zu früh lösen** (B-190, ab 1.74.0): Eine Wolke oder ein voller Akku allein löst nicht mehr; eine laufende Bremse
senkt auch über 99,5 % weiter. „Lädt nicht“ gilt erst nach 10 min: vom Auslöser „ruhe“ (auch wenn die Leistung um 0 W
schwankt) oder weil sich die Leistung so lange nicht geändert hat (etwa nach einem Neustart). Eine höchste Zelle
außerhalb von 2,5 bis 4,0 V oder ohne Wert zählt nicht als niedrig: Die Bremse wartet ab und löst nach 15 min ohne Wert (B-238:
Eine einzelne gescheiterte Abfrage dauert bei byd_hvs ab Werk etwas über 10 min).

**Die gemerkte Grenze** zählt auf „Aktiv“ nur, solange die Bremse eingreift. Sonst ist sie ein Rest (aus „Nur beobachten“
oder von einem gescheiterten Befehl): Die Bremse fängt bei der jetzigen Ladeleistung an oder setzt sie auf 0 – die
Lade-Grenze liest „Aktiv und Grenze über 0“ als Eingriff und wartet. Zeigt der Wechselrichter im Eingriff über 200 W mehr
als gewollt, schreibt die Bremse noch einmal, auch bei der Mindestleistung. Zeigt er weniger, geht sie von dort weiter: Nach einem
Absturz ist oft nur die erste, höhere Stufe gemerkt (B-251). Beginn und Ende sichert sie gleich. Zwischen zwei Schritten liegen mindestens 25 s.

**Mit der Lade-Grenze** (ab 1.53.0): Begrenzt die Lade-Grenze gerade (ihr Merker „an“, ihre Stufe „Aktiv“), gibt die
Bremse beim Lösen an sie zurück – nur die PV-Ladebegrenzung auf deren Grenze (höchstens das Maximum der Zahl), der
Steuermodus bleibt, kein Skript. Steht der Steuermodus beim Bremsen schon auf „PV-Ladebegrenzung“, setzt sie ihren
Merker trotzdem (sonst gäbe sie beim Lösen nicht frei, und die Lade-Grenze sähe keinen Eingriff).

**Am Ende von „Laden aus Netz“ oder „Entladen“ (1.x B-269, B-273):** Der Wechsel auf „Automatik“ löst die Lade-Bremse aus, bevor
„auto“ der Akku-Steuerung beim Wechselrichter ist. Schriebe sie gleich, höbe „auto“ ihre Begrenzung bis zum nächsten Takt wieder auf. Darum
wartet sie, bis der Steuermodus den beendeten Modus verlassen hat (``umgestellt``), höchstens ``UMSTELLEN_S`` nach dem Wechsel. Das
Blueprint wartet nur am Wechsel selbst und nur auf „Aktiv“; hier wartet auch ein Takt, der zugleich fällt, und auch beim Beobachten.

**Zwei Stufen:** Die Stufe der Lade-Bremse ist (wie in 1.x) ein Helfer, den die Karte umschaltet (``Aus``, ``Nur
beobachten``, ``Aktiv``; auch im englischen Blueprint diese Werte). Die Stufe der Integration sagt nur, wer ausführt
(Blueprint oder 2.0) und ob 2.0 schreibt.

**Wie Home Assistant (mode: queued, max: 3):** Läuft ein Lauf, warten bis zu zwei weitere – „ruhe“ kommt nur einmal und
ginge sonst verloren. Die Bedingung (Takt nur, wenn die Zelle hoch ist oder die Bremse greift; „ruhe“ nur, wenn sie greift)
gilt beim Auslösen; alle Werte liest der Lauf.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any

from .ablauf import (
    KURZ_S,
    SICHERN,
    AufStart,
    AufTakt,
    Aufruf,
    Ausloeser,
    AufVorlage,
    AufZustand,
    Lauf,
    Logbuch,
    Pause,
    Warte,
    Welt,
    ganz,
    ist_zahl,
    runden,
    watt,
    zahl,
)
from .lastspitzen_kern import _nativ
from .sprachen import komma, logsprache, texte

AUTOMATIK = "Automatik"
NICHT_DA = ("unavailable", "unknown", "none", "")
AUS, BEOBACHTEN, AKTIV = "Aus", "Nur beobachten", "Aktiv"  # Werte des Helfers „Stufe der Lade-Bremse“ (auch englisch)
UMSTELLEN_S = 10  # so lange nach dem Wechsel auf „Automatik“ hat „auto“ der Akku-Steuerung Vorrang
RUHE_S = 600  # so lange nicht geladen: lösen (1.x B-190); ohne gültige Zellspannung erst nach KURZ_S (B-238)

TEXTE = {
    "de": {
        "log": "Akku Lade-Bremse",
        "g_aus": "Bremse ausgeschaltet",
        "g_beobachten": "auf Beobachten umgestellt",
        "g_modus": "anderer Akku-Modus gewählt",
        "g_zelle": "höchste Zelle unter {v} V",
        "g_ruht": "lädt seit 10 Minuten nicht",
        "g_zelle_weg": "höchste Zellspannung fehlt seit 15 Minuten",
        "geloest": "gelöst ({grund}) · höchste Zelle {zelle} {umax} V · Ladestand {soc} %",
        "geloest_ohne": "gelöst ({grund}) · Ladestand {soc} %",
        "bremst": "bremst",
        "wuerde": "würde bremsen (nur beobachtet)",
        "bremse": "{was} auf {kw} kW · Zelle {zelle} bei {umax} V · Ladeleistung {laden} kW · Ladestand {soc} %",
        "aussen": "Wechselrichter wurde anderweitig umgestellt ({wr}) – Bremse zurückgesetzt",
        "zurueck": " · zurück an die Lade-Grenze ({kw} kW)",
    },
    "en": {
        "log": "Battery charge brake",
        "g_aus": "brake switched off",
        "g_beobachten": "changed to observing",
        "g_modus": "other battery mode selected",
        "g_zelle": "highest cell below {v} V",
        "g_ruht": "not charging for 10 minutes",
        "g_zelle_weg": "highest cell voltage missing for 15 minutes",
        "geloest": "released ({grund}) · highest cell {zelle} {umax} V · state of charge {soc} %",
        "geloest_ohne": "released ({grund}) · state of charge {soc} %",
        "bremst": "brakes",
        "wuerde": "would brake (observed only)",
        "bremse": "{was} to {kw} kW · cell {zelle} at {umax} V · charging power {laden} kW · state of charge {soc} %",
        "aussen": "Inverter was changed by something else ({wr}) – brake reset",
        "zurueck": " · back to the charge limit ({kw} kW)",
    },
}


def hoechstens_max(w: Welt, entity: str | None, wert: Any) -> Any:
    """1.x B-151 (Paket 1.68.0): höchstens der Höchstwert der Zahl, aber nur, wenn der über 0 liegt – bei kleineren
    Akkus liegt er unter 12800 W, und Home Assistant lehnte den Wert sonst ab (die Begrenzung blieb dann stehen).
    Wie die Vorlage ``{% set m = state_attr(e, 'max') | float(0) %}{{ [wert | float(12800), m] | min if m > 0 else
    wert }}``."""
    m = zahl(w.attribut(entity, "max"), 0.0) if entity else 0.0
    if m is not None and m > 0:
        return _nativ(min(zahl(wert, 12800.0), m))
    return wert


@dataclass(frozen=True)
class LadeBremseRollen:
    """Entitäten (im Übergang die Helfer von 1.x)."""

    zelle_max: str  # höchste Zellspannung (V)
    leistung: str  # Akku-Leistung (W, kW oder MW, + = Entladen)
    soc: str  # Ladestand (%)
    stufe: str  # Helfer „Stufe der Lade-Bremse“ (Aus / Nur beobachten / Aktiv)
    start: str  # Startwert (V)
    frei: str  # Freigabewert (V)
    mindest: str  # Mindestleistung (W)
    grenze: str  # aktuelle Grenze (W, 0 = keine)
    eingriff: str  # Merker „Bremse greift ein“
    modus: str  # Akku-Modus der Steuerung
    steuermodus: str  # select „Speicher-Steuermodus“
    pv_grenze: str  # number „PV-Ladebegrenzung“
    zelle_nr: str | None = None  # Nummer der höchsten Zelle
    zellen_je_modul: str | None = None  # Zellen je Modul
    lg_stufe: str | None = None  # Helfer „Stufe der Lade-Grenze“ (ab 1.53.0)
    lg_merker: str | None = None  # Text-Helfer „Merker der Lade-Grenze“ (ab 1.53.0)


@dataclass(frozen=True)
class LadeBremseEinstellungen:
    freigabe: float = 12800  # Freigabeleistung beim Lösen (W)
    opt_auto: str = "auto"
    opt_pv_grenze: str = "pv_charge_limit"
    skript: str | None = None  # Dienst nach dem Lösen (in 1.x „Zusätzliche Aktionen nach dem Lösen“)
    sprache: str = "de"
    umgestellt: tuple[str, ...] = ()  # Optionen für „Laden“ und „Entladen“: davon stellt die Akku-Steuerung auf „auto“ zurück


def _runden1(x: float) -> float:
    """``| round(1)`` (forgiving_round mit Stelle 1)."""
    return round(float(x), 1)


def _seit(w: Welt, entity: str) -> float | None:
    """``(now() - states[e].last_changed).total_seconds()``; None, wenn es die Entität nicht gibt."""
    t = w.geaendert(entity)
    return None if t is None else (w.jetzt() - t).total_seconds()


class LadeBremse:
    """Auslöser und ein Ablauf je Auslöser. Kein eigener Zustand."""

    MODUS, MAX = "queued", 3

    def __init__(self, rollen: LadeBremseRollen, einstellungen: LadeBremseEinstellungen | None = None) -> None:
        self.r = rollen
        self.e = einstellungen or LadeBremseEinstellungen()
        self.t = texte(TEXTE, __name__, self.e.sprache)
        self.tl = texte(TEXTE, __name__, logsprache(self.e.sprache))  # fürs Logbuch

    def ausloeser(self) -> list:
        r = self.r
        return [
            AufTakt("takt", 0, sekunden=30),
            AufVorlage("ruhe", self._ruhe, RUHE_S),  # 10 min nicht geladen, auch wenn die Leistung um 0 W schwankt (B-190)
            AufZustand("einstellung", (r.stufe, r.modus)),
            AufStart("start"),
        ]

    def beobachtet(self) -> list[str]:
        r = self.r
        ids = [r.zelle_max, r.leistung, r.soc, r.stufe, r.start, r.frei, r.mindest, r.grenze, r.eingriff, r.modus,
               r.steuermodus, r.pv_grenze, r.zelle_nr, r.zellen_je_modul, r.lg_stufe, r.lg_merker]
        return [e for e in ids if e]

    def _ruhe(self, w: Welt) -> bool:
        return ist_zahl(w.zustand(self.r.leistung)) and watt(w, self.r.leistung) > -50

    def _stellt_um(self, w: Welt) -> bool:
        """„Automatik“, aber der Wechselrichter lädt oder entlädt noch: „auto“ der Akku-Steuerung ist unterwegs."""
        return w.zustand(self.r.modus) == AUTOMATIK and w.zustand(self.r.steuermodus) in self.e.umgestellt

    def schnappschuss(self, w: Welt, a: Ausloeser) -> Ausloeser | None:
        """Bedingung des Blueprints: der Takt nur, wenn die Zelle hoch ist oder die Bremse schon greift; „ruhe“ nur, wenn sie
        greift."""
        r = self.r
        if (a.id not in ("takt", "ruhe") or zahl(w.zustand(r.grenze), 0) > 0 or w.zustand(r.eingriff) == "on"
                or (a.id == "takt" and zahl(w.zustand(r.zelle_max), 0) >= zahl(w.zustand(r.start), 3.45))):
            return a
        return None

    def lauf(self, w: Welt, a: Ausloeser) -> Lauf:
        seit = _seit(w, self.r.modus)
        if self._stellt_um(w) and seit is not None and seit < UMSTELLEN_S:
            yield Warte(lambda: not self._stellt_um(w), max(UMSTELLEN_S - seit, 1))
        eingriff = w.zustand(self.r.eingriff) == "on"
        yield from self._lauf(w, a)
        # auch das Ende gleich sichern, sonst gälte der Eingriff nach einem Absturz als noch offen (B-251)
        if eingriff and w.zustand(self.r.eingriff) != "on":
            yield SICHERN

    def _lauf(self, w: Welt, a: Ausloeser) -> Lauf:  # noqa: C901 – folgt dem Blueprint
        r, e, t = self.r, self.e, self.tl
        stufe = w.zustand(r.stufe)
        umax = zahl(w.zustand(r.zelle_max), 0)
        # kein oder ein unmöglicher Wert ist kein niedriger: weder lösen noch bremsen, erst nach 15 min lösen (B-190, B-238)
        zelle_ok = ist_zahl(w.zustand(r.zelle_max)) and 2.5 < umax < 4.0
        zelle_s = _seit(w, r.zelle_max)
        zelle_weg = not zelle_ok and (zelle_s is None or zelle_s >= KURZ_S)
        start_v = zahl(w.zustand(r.start), 3.45)
        frei_v = zahl(w.zustand(r.frei), 3.37)
        minp = zahl(w.zustand(r.mindest), 1800)
        laden = max([0, 0 - watt(w, r.leistung)])  # in W, auch wenn der Sensor kW liefert (B-196)
        # seit 10 min nicht geladen: vom Auslöser „ruhe“ oder weil die Leistung so lange unverändert ist (B-190)
        leistung_s = _seit(w, r.leistung)
        ruht = (leistung_s is not None and ist_zahl(w.zustand(r.leistung)) and laden < 50
                and (a.id == "ruhe" or leistung_s >= RUHE_S))
        soc = zahl(w.zustand(r.soc), 0)
        grenze = zahl(w.zustand(r.grenze), 0)
        eingriff = w.zustand(r.eingriff) == "on"
        # Sekunden seit dem letzten Schritt: wartende Takte sollen nicht direkt hintereinander senken
        schritt_s = min([s for s in (_seit(w, r.grenze), _seit(w, r.eingriff)) if s is not None], default=999)
        wr = w.zustand(r.steuermodus)
        # auf „Aktiv“ zählt die gemerkte Grenze nur im Eingriff, sonst ist sie ein Rest (B-190); steht der Wechselrichter schon
        # niedriger, zählt das (B-251)
        echt = zahl(w.zustand(r.pv_grenze), 0) if wr == e.opt_pv_grenze else 0
        grenze_an = (min([grenze, echt]) if echt > 0 else grenze) if eingriff else grenze if stufe != AKTIV else 0
        # der Wechselrichter zeigt eine höhere Begrenzung als gewollt (der Befehl kam nicht an): noch einmal schreiben
        offen = (eingriff and wr == e.opt_pv_grenze and ist_zahl(w.zustand(r.pv_grenze))
                 and zahl(w.zustand(r.pv_grenze), 0) > grenze + 200)
        automatik = w.zustand(r.modus) == AUTOMATIK
        nr = ganz(w.zustand(r.zelle_nr) if r.zelle_nr else "unknown", 0)
        zellen = ganz(w.zustand(r.zellen_je_modul) if r.zellen_je_modul else "unknown", 0)
        c = zellen if zellen > 0 else 32
        zelle = f"M{(nr - 1) // c + 1}.{(nr - 1) % c + 1}" if nr > 0 else "?"
        neu = max([minp, runden(((grenze_an if grenze_an > 0 else laden) * 0.8) / 100) * 100])
        wr_da = wr not in NICHT_DA
        # Lade-Grenze (ab 1.53.0): begrenzt sie gerade, ihre Grenze in W, sonst 0
        lg_text = w.zustand(r.lg_merker) if r.lg_merker else "unknown"
        lg = json.loads(lg_text) if lg_text.startswith("{") else {}
        lg_stufe = w.zustand(r.lg_stufe) if r.lg_stufe else "unknown"
        grenze_lg = _nativ(ganz(lg.get("w", 0), 0) if lg.get("s", "") == "an" and lg_stufe == AKTIV else 0)

        # ---------- lösen ----------
        if grenze > 0 and wr_da and (stufe == AUS or (stufe == BEOBACHTEN and eingriff) or not automatik
                                     or (zelle_ok and umax < frei_v) or ruht or zelle_weg):
            if stufe == AUS:
                grund = t["g_aus"]
            elif stufe == BEOBACHTEN and eingriff:
                grund = t["g_beobachten"]
            elif not automatik:
                grund = t["g_modus"]
            elif zelle_ok and umax < frei_v:
                grund = t["g_zelle"].format(v=frei_v)
            elif ruht:
                grund = t["g_ruht"]
            else:
                grund = t["g_zelle_weg"]
            zurueck = grenze_lg > 0 and eingriff and automatik and wr == e.opt_pv_grenze
            if eingriff and automatik and wr == e.opt_pv_grenze:
                if grenze_lg > 0:
                    # an die Lade-Grenze zurückgeben: Steuermodus bleibt, Begrenzung auf ihre Grenze
                    wert = _nativ(min([grenze_lg, zahl(w.attribut(r.pv_grenze, "max"), grenze_lg)]))
                    yield Aufruf("number.set_value", r.pv_grenze, {"value": wert}, weiter=True)
                else:
                    yield Aufruf("number.set_value", r.pv_grenze, {"value": hoechstens_max(w, r.pv_grenze, e.freigabe)},
                                 weiter=True)
                    yield Pause(3)
                    yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_auto})
                    yield Pause(3)
                    if e.skript:
                        yield Aufruf(e.skript)
            yield Aufruf("input_boolean.turn_off", r.eingriff)
            yield Aufruf("input_number.set_value", r.grenze, {"value": 0})
            text = (t["geloest"].format(grund=grund, zelle=zelle, umax=f"{umax:.3f}", soc=runden(soc)) if zelle_ok
                    else t["geloest_ohne"].format(grund=grund, soc=runden(soc)))
            if zurueck:
                kw = str(_runden1(grenze_lg / 1000))
                text += t["zurueck"].format(kw=kw.replace(".", ",").replace(",0", "") if komma(logsprache(self.e.sprache))
                                            else kw.replace(".0", ""))
            yield Logbuch(t["log"], text, r.stufe)
            return

        # ---------- bremsen (oder weiter bremsen – dann auch über 99,5 %, denn ein voller Akku löst nicht mehr) ----------
        if (stufe != AUS and automatik and zelle_ok and umax >= start_v and laden > minp and (soc < 99.5 or grenze_an > 0)
                and (neu < (grenze_an if grenze_an > 0 else 99999) - 50 or offen) and (grenze_an == 0 or schritt_s >= 25)):
            yield Aufruf("input_number.set_value", r.grenze, {"value": neu})
            if stufe == AKTIV:
                if wr != e.opt_pv_grenze:
                    yield Aufruf("select.select_option", r.steuermodus, {"option": e.opt_pv_grenze})
                    yield Aufruf("input_boolean.turn_on", r.eingriff)
                # steht der Steuermodus schon auf PV-Ladebegrenzung (z. B. von der Lade-Grenze): Merker trotzdem setzen
                # (ab 1.53.0)
                if wr == e.opt_pv_grenze and not eingriff:
                    yield Aufruf("input_boolean.turn_on", r.eingriff)
                # gleich sichern (B-251): Nach einem Absturz wüsste die Bremse sonst nichts mehr von ihrem Eingriff
                if not eingriff:
                    yield SICHERN
                if wr != e.opt_pv_grenze:
                    yield Pause(2)
                yield Aufruf("number.set_value", r.pv_grenze, {"value": neu})
            was = t["bremst"] if stufe == AKTIV else t["wuerde"]
            yield Logbuch(t["log"], t["bremse"].format(was=was, kw=_runden1(neu / 1000), zelle=zelle, umax=f"{umax:.3f}",
                                                       laden=_runden1(laden / 1000), soc=runden(soc)), r.stufe)
            return

        # ---------- Wechselrichter wurde von außen umgestellt ----------
        if eingriff and wr_da and (wr != e.opt_pv_grenze or not automatik):
            yield Aufruf("input_boolean.turn_off", r.eingriff)
            yield Aufruf("input_number.set_value", r.grenze, {"value": 0})
            yield Logbuch(t["log"], t["aussen"].format(wr=wr), r.stufe)
            return

        # ---------- Rest aus „Nur beobachten“ oder von einem gescheiterten Befehl ----------
        # Die Lade-Grenze hielte ihn für einen Eingriff und wartete (ab 1.74.0)
        if stufe == AKTIV and not eingriff and grenze > 0:
            yield Aufruf("input_number.set_value", r.grenze, {"value": 0})
