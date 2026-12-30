"""Andere Wechselrichter steuern: die gemeinsame Zustandsmaschine ``Takt`` – ohne Home Assistant (die Unit-Tests prüfen es
ohne HA).

``Takt`` kennt keinen Hersteller und keine Registernummer. Was gelesen, geprüft und geschrieben wird, fragt er die
``Regeln`` des Herstellers (``kostal_steuern``, ``sma_steuern``); lesen und schreiben macht ``wr_steuern``. Er hält die
eine Frage im Blick, von der abhängt, ob ein Akku am Netz hängen bleibt: Was von uns könnte am Wechselrichter noch stehen,
und wer beendet es?

**Eine Runde** (Aufrufer): lesen → ``runde(gelesen, jetzt)`` → unmittelbar vor dem Schreiben ``auftrag.nummer`` mit
``nummer`` vergleichen und einen veralteten Auftrag verwerfen → schreiben → ``geschrieben`` oder ``fehlgeschlagen``.
Ist auch nur ein Register geschrieben oder versucht, muss eine der beiden Meldungen kommen, auch bei veralteter Nummer.
Die nächste Runde beginnt nach ``naechste_s``.

**Jede Regel an einer Stelle:**

- ``_enden`` ist der einzige Weg, auf dem ein Befehl aufhört: Auswahl „auto“, Leistung 0, Sperre, neue Nummer, Beenden
  verlangt.
- ``runde`` ist die einzige Stelle, die Aufträge ausgibt, und die einzige, die auf die Uhr reagiert.
- ``_hindernis`` sagt, was vor dem ersten Schreiben eines Befehls noch fehlt (Leistung, Vorab-Beenden, Pause).
- Ob beendet werden muss, folgt aus ``_steht``: dem Modus, der von uns am Gerät stehen könnte. Er gilt ab dem Ausgeben des
  Auftrags, nicht erst ab der Bestätigung, und erst ein gelungenes Beenden löscht ihn.
- Was von einem früheren Befehl steht, läuft nie weiter: Kann der neue noch nicht geschrieben werden, schreibt
  ``_runde_befehl`` das Beenden, auch ohne Messwerte.
- Ein verlangtes Beenden (``_runde_beenden``) hört erst auf, wenn es gelingt oder der Wechselrichter ``verloren_s`` nach dem
  letzten Befehl von selbst übernommen hat. Ausnahmen: Er lehnt ab (ein Versuch) oder hört nicht mehr auf uns.
- **Zwei Zeiten nach einer Lücke:** Ab ``neu_ab_s`` nach dem letzten Schreiben ist der Befehl vielleicht schon weg: Er
  beginnt von vorn, sonst urteilte ``_urteil`` über einen Akku, den der Wechselrichter längst selbst regelt. Bis
  ``verloren_s`` gilt er vielleicht noch: So lange wird beendet, und so lange zählt der vorige Satz (``_vorher``).

Zeiten (``jetzt``) sind Sekunden einer gleichmäßigen Uhr und kommen immer von außen. Leistungen sind Beträge in W.
``runde``, ``geschrieben``, ``fehlgeschlagen`` und ``beenden`` werfen nie: Ein unerwarteter Fehler in den ``Regeln``
beendet den Befehl und sperrt bis zur Freigabe.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import logging
import math
from typing import Any

from . import sprachen
from .wr_befehle import MODI

_LOGGER = logging.getLogger(__name__)

AUTO = "auto"
LADEN, ENTLADEN = "charge_from_grid", "discharge_to_grid"
ENTLADEN_SPERREN, LADEN_SPERREN = "block_discharging", "block_charging"
MIT_LEISTUNG = (LADEN, ENTLADEN)  # beginnen erst mit einer Leistung; am Gerät steht dann ein Sollwert
ALLE_BEFEHLE = frozenset((*MIT_LEISTUNG, ENTLADEN_SPERREN, LADEN_SPERREN))

# Optionen des Eintrags (Dialog)
OPT_ERLAUBT = "wr_steuern_erlaubt"  # „2.0 darf diesen Akku steuern“
OPT_ALLEIN = "wr_steuern_allein"  # „Nichts anderes steuert den Akku“
OPT_NETZ = "wr_steuern_netz"  # nur Kostal: „Netzladen und Entladen ins Netz sind bei mir erlaubt“
OPT_VOLL = "wr_steuern_voll"  # „2.0 darf den Akku von selbst voll laden“ (Z-218)

# Zustände (Sensor)
AUS, BEREIT, STEUERT, WARTET, GESTOERT, GESPERRT = "aus", "bereit", "steuert", "wartet", "gestoert", "gesperrt"
ZUSTAENDE = (AUS, BEREIT, STEUERT, WARTET, GESTOERT, GESPERRT)

BIS_AUTOMATIK, BIS_FREIGABE = "bis_automatik", "bis_freigabe"
_RANG = {None: 0, BIS_AUTOMATIK: 1, BIS_FREIGABE: 2}

# Endcode → Sperr-Art danach (None = frei). Ein Code, der hier fehlt, sperrt bis zur Freigabe.
ENDEN: dict[str, str | None] = {
    "automatik": None,
    "hoechstdauer": BIS_AUTOMATIK,
    "soc_unten": BIS_AUTOMATIK,
    "soc_unten_sperre": BIS_AUTOMATIK,
    "soc_oben": BIS_AUTOMATIK,
    "steuerung_weg": BIS_AUTOMATIK,
    "verbindung": BIS_AUTOMATIK,
    "abgelehnt": BIS_FREIGABE,
    "zurueckgelesen": BIS_FREIGABE,
    "folgt_nicht": BIS_FREIGABE,
    "leistung_zu_hoch": BIS_FREIGABE,
    "freigabe_weg": BIS_AUTOMATIK,
    "knopf": BIS_FREIGABE,
    "knopf_nichts_geschrieben": BIS_FREIGABE,
    "keine_leistung": BIS_AUTOMATIK,
    "stillstand": BIS_AUTOMATIK,
    "neu_laden": None,
    "herunterfahren": None,
    "zuruecksetzen": BIS_AUTOMATIK,
}
STILLSTAND = "stillstand"  # die Uhrzeit sprang weit vor: Home Assistant stand still, der Wechselrichter nicht
MISSLUNGEN = "beenden_misslungen"  # nur ``grund``: Das Beenden scheiterte mehrmals und wird weiter versucht
AUFGEGEBEN = "beenden_aufgegeben"  # nur ``grund``: Es gelang nie, der Wechselrichter übernimmt nach ``verloren_s`` selbst
BEENDEN_WEG = "beenden_steuerung_weg"  # nur ``grund``: Er hörte beim Beenden nicht mehr auf uns
FEHLER = "fehler"  # unerwarteter Fehler in den Regeln

# Der Knopf „sofort beenden“, wenn 2.0 von keinem eigenen Befehl weiß (Home Assistant blieb vielleicht hart stehen).
KNOPF_NICHTS = "knopf_nichts_geschrieben"
# Bei diesen Gründen ist nicht belegt, dass der Wechselrichter danach wieder selbst regelt, oder ein anderer steuert ihn.
# Und ist kein Befehl frei, steht dort auch keiner von 2.0: Fällt der Wechselrichter nie von selbst zurück, hielte das
# Beenden den Akku für immer bei 0 W.
KNOPF_NIE = frozenset(("modell", "test_fehlt", "beenden_widerlegt", "beenden_unbelegt", "sperre_unbelegt",
                       "sperre_widerlegt", "offen_fehlt", "offen_ausserhalb", "kein_befehl",
                       "allein_fehlt", "haekchen_fehlt"))
# Hier fehlt nur eine Lese-Probe; mit ihr entscheidet es sich:
PROBE_FEHLT = frozenset(("probe_fehlt", "byte_reihenfolge", "modell_fehlt", "firmware_fehlt"))

LEISTUNG_MIN_W = 100  # darunter wird eine Leistung abgelehnt (0 heißt aufhören)
OHNE_LADEN_MAX_W = 500  # Obergrenze für den Schreiber bei allem, was nicht lädt
BEENDEN_VERSUCHE = 3  # so viele Versuche zu beenden im Abstand von …
BEENDEN_ABSTAND_S = 10
BEENDEN_DANACH_S = 60  # … und danach im Abstand von, bis es gelingt oder ``verloren_s`` um ist
WEG_HOECHSTENS = 2  # so oft hintereinander „Steuerung weg“ gelesen, dann wird auch das Beenden aufgegeben
RUNDE_SPIEL_S = 0.5  # so viel zu früh darf eine Runde kommen, ohne dass das Schreiben eine ganze Runde später dran ist
_BESCHAEFTIGT = (5, 6)  # Modbus-Ausnahmen „noch nicht fertig“, „beschäftigt“: nächste Runde noch einmal
_BESCHAEFTIGT_HOECHSTENS = 3  # so oft in Folge, dann endet der Befehl (beendet wird trotzdem wie sonst)

UNBEKANNT = "unbekannt"  # statt eines Modus: Von uns könnte etwas stehen, aber niemand weiß, was

# Hindernisse vor dem ersten Schreiben eines Befehls
_LEISTUNG, _BEENDEN, _PAUSE = "leistung", "beenden", "pause"


@dataclass(frozen=True)
class Werte:
    """Zeiten und Grenzen eines Herstellers. Die vorbelegten Ladestände sind die vorsichtigeren der beiden Hersteller."""

    lesen_s: float  # so oft eine Runde
    schreiben_s: float  # so oft neu schreiben; höchstens ``lesen_s`` = in jeder Runde
    verloren_s: float  # so lange nach dem letzten Befehl könnte er am Wechselrichter noch gelten (zum Beenden)
    pause_s: float  # vor einer Sperre: so lange könnte ein alter Sollwert noch gelten
    neu_ab_s: float  # so lange nach dem letzten Schreiben beginnt ein Befehl von vorn; höchstens ``verloren_s``
    hoechstdauer_s: float = 43200
    leistung_warten_s: float = 60
    einschwingen_s: float = 60
    verbindung_ende_s: float = 900
    laden_ende_soc: float = 90  # %
    entladen_start_soc: float = 25  # Kostal: Punkte über dem Mindest-Ladestand, SMA: % (ebenso die zwei folgenden)
    entladen_ende_soc: float = 20
    sperre_ende_soc: float = 10
    start_beenden: bool = False  # nach dem Start vor dem ersten Befehl einmal beenden, damit der vorige Satz bekannt ist
    folge_anzahl: int = 3  # „folgt nicht“ so oft in Folge …
    fenster_anzahl: int = 0  # … oder so oft innerhalb von ``fenster_s`` (0 = kein Fenster)
    fenster_s: float = 1200
    folgt_ab_w: float = 200  # Laden/Entladen darunter wird nicht bewertet
    zu_hoch_w: float = 500  # so viel mehr als befohlen …
    zu_hoch_anzahl: int = 2  # … so oft in Folge


# Startwerte. ``verloren_s`` hängt am Gerät und an seinem Gerätetest, beim Kostal auch ``pause_s`` und ``neu_ab_s``:
# ``kostal_steuern.werte`` und ``sma_steuern.werte`` setzen sie. Hier stehen beim Kostal 180 s Wartezeit, beim SMA der
# längste Rückfall, mit dem 2.0 ihn noch steuert. Zu lange zu versuchen schadet nicht, zu früh aufzugeben schon. Bei
# ``neu_ab_s`` ist es umgekehrt: Zu früh neu zu beginnen schadet kaum, zu spät sperrte zu Unrecht (der SMA regelt nach
# 309 s selbst).
WERTE_KOSTAL = Werte(lesen_s=15, schreiben_s=15, verloren_s=180, pause_s=240, neu_ab_s=180, laden_ende_soc=95,
                     entladen_start_soc=10, entladen_ende_soc=5, sperre_ende_soc=5)
WERTE_SMA = Werte(lesen_s=30, schreiben_s=60, verloren_s=420, pause_s=60, laden_ende_soc=90, entladen_start_soc=25,
                  entladen_ende_soc=20, sperre_ende_soc=10, neu_ab_s=300, start_beenden=True, fenster_anzahl=4)


class Abgelehnt(Exception):
    """Ein Befehl oder eine Leistung wird nicht angenommen; es ändert sich nichts. ``angaben`` je Code: nicht_frei
    ``gruende``, modus_gesperrt ``modus`` und ``grund``, gesperrt ``sperre`` und ``grund``, leistung_klein ``mindestens``,
    leistung_gross ``hoechstens``, unbekannter_modus ``modus``. ``geraetetest_laeuft`` wirft der Aufrufer selbst."""

    def __init__(self, code: str, **angaben: Any) -> None:
        super().__init__(code)
        self.code = code
        self.angaben: dict[str, Any] = angaben


@dataclass(frozen=True)
class Freigabe:
    """Was der Takt darf. Fehlt ein Modus in ``befehle``, ist er gesperrt."""

    frei: bool
    gruende: tuple[str, ...] = ()
    befehle: dict[str, int] = field(default_factory=dict)  # freigegebener Modus → höchste Leistung in W (Sperren: 0)
    gesperrt: dict[str, str] = field(default_factory=dict)  # gesperrter Modus → Grund
    sperre_direkt: bool = False  # vom Sollwert auf eine Sperre ohne Pause
    offen: tuple[float, float] | None = None  # offene Grenzen (laden_w, entladen_w); solange unbekannt, geht kein Beenden


NICHTS, BEFEHL, BEENDEN = "nichts", "befehl", "beenden"


@dataclass(frozen=True)
class Auftrag:
    """Was in dieser Runde zu schreiben ist."""

    art: str  # NICHTS (nur lesen) | BEFEHL | BEENDEN
    satz: dict[int, float] | None  # Register → Wert; die Reihenfolge macht der Schreiber
    nummer: int  # Laufnummer; veraltet → verwerfen
    laden_max_w: int  # Obergrenze für den Schreiber
    vorher: dict[int, float] | None  # der zuletzt ganz geschriebene Satz; None = unbekannt
    modus: str | None = None  # wofür der Satz ist; beim Beenden der Modus davor (None = unbekannt, Sollwert möglich)


class Takt:
    """Die Zustandsmaschine eines Wechselrichters. ``sperre``: (Art, Code) aus dem Speicher."""

    def __init__(self, regeln: Any, freigabe: Freigabe, *, jetzt: float, sperre: tuple[str, str] | None = None) -> None:
        self.regeln = regeln
        self.werte: Werte = regeln.werte
        self.freigabe = freigabe
        self._zuletzt_frei = freigabe  # damit wird beendet: Eine neue ohne Freigabe kennt die offenen Grenzen nicht mehr

        self.modus = AUTO
        self.leistung_w = 0.0
        self.nummer = 0
        self.sperre: str | None = None
        self.grund: str | None = None  # letzter Endgrund, bis zum nächsten Befehl; bleibt auch, wenn die Sperre sich löst
        self._sperr_code: str | None = None  # warum gesperrt ist
        if sperre is not None:
            self.sperre = sperre[0] if sperre[0] in (BIS_AUTOMATIK, BIS_FREIGABE) else BIS_FREIGABE
            self.grund = self._sperr_code = sperre[1]

        # der laufende Befehl
        self._seit = jetzt  # angenommen
        self._erste = 0  # seine erste Laufnummer; eine neue Leistung zählt nur weiter
        self._ausnahmen = 0  # so oft hintereinander „beschäftigt“
        self._nach_luecke = False  # er lief schon und begann von vorn: Was am Gerät noch steht, ist von ihm
        self._von_vorn()

        # was am Gerät steht
        self._steht: str | None = None  # Modus, der von uns noch stehen könnte (oder UNBEKANNT)
        self._vermutet = False  # nur der Knopf nimmt an, dass etwas steht, und die Lese-Probe fehlt noch
        self._satz: dict[int, float] | None = None  # zuletzt ganz geschrieben; None nach einem Fehler mittendrin
        self._schrieb = jetzt  # letztes gelungenes Schreiben …
        self._schrieb_runde = jetzt  # … und Beginn seiner Runde
        self._befehl_t = jetzt  # letzter Befehl am Gerät, auch ein gescheiterter: Er kam vielleicht an
        self._beenden_t = jetzt  # letzter Versuch zu beenden; er verlängert nur, wie lange eine Sperre bleibt
        self._start_offen = True  # seit dem Start gelang noch kein Satz: Was vorher galt, ist nicht bekannt
        self._sperre_ab = jetzt + self.werte.pause_s  # vorher könnte ein Sollwert noch gelten, auch einer vor dem Start

        # verlangtes Beenden
        self._verlangt = False  # steht noch aus
        self._einmal = False  # nach einer Ablehnung: nur ein Versuch je Verlangen
        self._versuche = 0  # seit dem letzten Verlangen
        self._weg = 0  # so oft hintereinander „Steuerung weg“ gelesen
        self._endgrund = self.grund  # was wieder dort steht, sobald es gelingt
        self._ende = jetzt  # letztes Ende eines Befehls (oder der Start: Wann davor Schluss war, ist nicht bekannt)

        # Runden und Verbindung
        self._jetzt = self._runde = self._faellig = jetzt
        self._gut = jetzt  # letzte gelungene Runde
        self._gestoert = False

    # ---- Anzeige -----------------------------------------------------------------------------------------------------

    @property
    def sperr_code(self) -> str | None:
        """Warum gesperrt ist; None = nicht gesperrt. Dieser Code ist zu speichern und dem nächsten ``Takt`` mitzugeben,
        nicht ``grund``: Dort steht zwischendurch, dass das Beenden nicht ankommt."""
        return self._sperr_code

    @property
    def beschaeftigt(self) -> bool:
        """Es läuft ein Befehl oder ein Beenden steht noch aus: So lange darf niemand sonst an den Wechselrichter."""
        return self.modus != AUTO or self._verlangt

    @property
    def zustand(self) -> str:
        if self.modus != AUTO:
            if self._gestoert:
                return GESTOERT
            return WARTET if self._hindernis(self._jetzt) else STEUERT
        if not self.freigabe.frei:
            return AUS
        if self.sperre is not None:
            return GESPERRT
        # Auch wenn er antwortet, das Beenden aber mehrmals ablehnte: Am Gerät läuft noch, was niemand mehr will
        return GESTOERT if self._verlangt and (self._gestoert or self.grund == MISSLUNGEN) else BEREIT

    def beginnt(self, jetzt: float) -> bool:
        """Könnte eine Runde jetzt den ersten Satz dieses Befehls schreiben, auch nach einer Lücke? Vorher ist zu prüfen, ob
        es noch dasselbe Gerät ist."""
        if self.modus == AUTO:
            return False
        if self._begonnen:
            return jetzt - self._schrieb > self.werte.neu_ab_s
        hindernis = self._hindernis(jetzt)
        return hindernis is None or (hindernis == _BEENDEN and self._steht is None)

    def naechste_s(self, jetzt: float) -> float:
        """So lange bis zur nächsten Runde; 0 = sofort, unendlich = keine."""
        return max(0.0, self._faellig - jetzt) if self.beschaeftigt else math.inf

    # ---- von außen ---------------------------------------------------------------------------------------------------

    def freigabe_neu(self, freigabe: Freigabe, jetzt: float) -> None:
        """Neu gerechnete Freigabe. Deckt sie den laufenden Befehl samt Leistung nicht mehr, endet er."""
        self._jetzt = jetzt
        self.freigabe = freigabe
        if self._vermutet:
            self._knopf_entscheiden(jetzt)
        if self._zuletzt_frei.offen is None:  # jetzt erst bekannt: Ein Beenden, das darauf wartet, kommt sofort dran
            self._zuletzt_frei = freigabe
            if self._verlangt:
                self._faellig = jetzt
        elif freigabe.frei:
            self._zuletzt_frei = freigabe
        if self.modus == AUTO:
            return
        hoechstens = freigabe.befehle.get(self.modus) if freigabe.frei else None
        if hoechstens is None or self.leistung_w > hoechstens:
            self._enden("freigabe_weg", jetzt)

    def modus_waehlen(self, modus: str, jetzt: float) -> None:
        """Neuer Befehl oder „auto“. Löst keine Sperre. Abgelehnt → alles bleibt, wie es war."""
        self._jetzt = jetzt
        if modus not in MODI:
            raise Abgelehnt("unbekannter_modus", modus=modus)
        if modus == self.modus:
            if modus == AUTO:  # noch einmal „auto“: Was noch stehen könnte, wird sofort beendet
                self._beenden_verlangen(jetzt)
            return
        if modus == AUTO:
            self._enden("automatik", jetzt)
            return
        f = self.freigabe
        if not f.frei:
            raise Abgelehnt("nicht_frei", gruende=tuple(f.gruende))
        if modus not in f.befehle:
            raise Abgelehnt("modus_gesperrt", modus=modus, grund=f.gesperrt.get(modus, "nicht_belegt"))
        if self.sperre is not None:
            raise Abgelehnt("gesperrt", sperre=self.sperre, grund=self._sperr_code)
        if not self.beschaeftigt:
            self._gestoert = False
        self.modus = modus
        self.leistung_w = 0.0
        self.grund = None
        self._nach_luecke = False
        self._seit = self._gut = jetzt
        self._ausnahmen = 0
        self._von_vorn()
        self._neu(jetzt)
        self._erste = self.nummer

    def leistung_setzen(self, modus: str, w: float, jetzt: float) -> None:
        """Leistung der Zahl-Entität, die zu ``modus`` gehört. Wirkt nur, solange dieser Modus gewählt ist; eine Leistung von
        davor startet nie etwas. 0 W beendet.

        Jede neue Leistung schwingt neu ein. Wer sie öfter als etwa alle 80 s ändert, dessen Befehl beurteilt darum niemand
        („folgt nicht“, „zu hoch“)."""
        self._jetzt = jetzt
        if w != 0:
            hoechstens = self.freigabe.befehle.get(modus)
            if not w >= LEISTUNG_MIN_W:  # auch keine Zahl oder negativ
                raise Abgelehnt("leistung_klein", mindestens=LEISTUNG_MIN_W)
            if hoechstens is not None and w > hoechstens:
                raise Abgelehnt("leistung_gross", hoechstens=hoechstens)
        if modus != self.modus or modus not in MIT_LEISTUNG:
            return
        if w == 0:
            self._enden("automatik", jetzt)
        elif w != self.leistung_w:
            self.leistung_w = float(w)
            self._ab = None  # schwingt neu ein; was schon gezählt ist, bleibt: Sonst hülfe Umstellen gegen jedes Urteil
            self._neu(jetzt)

    def beenden(self, code: str, jetzt: float) -> None:
        """Ende von außen: knopf, neu_laden, herunterfahren, zuruecksetzen, stillstand. Sperrt auch, wenn gerade nichts
        läuft. Der Knopf beendet auch, was vor dem Start noch von uns lief (Home Assistant blieb ohne Beenden stehen) – das
        aber nur, wenn belegt ist, dass der Wechselrichter danach selbst regelt. Was von diesem Takt steht, beendet er
        immer."""
        self._jetzt = jetzt
        nichts_eigenes = self._steht is None
        if code == "knopf" and self._start_offen and jetzt < self._beenden_bis():
            self._steht = UNBEKANNT
        self._enden(code, jetzt)
        if code == "knopf" and nichts_eigenes:
            self._vermutet = True
            self._knopf_entscheiden(jetzt)

    def _knopf_entscheiden(self, jetzt: float) -> None:
        """Der Knopf, ohne dass 2.0 von einem eigenen Befehl weiß: schreiben, noch warten oder nur sperren?"""
        gruende = set(self.freigabe.gruende)
        # „kein_befehl“ steht nur da, wenn sonst nichts fehlt. Ist jeder Befehl gesperrt, gilt dasselbe neben anderen Gründen
        alles_zu = ALLE_BEFEHLE <= self.freigabe.gesperrt.keys() and not gruende & PROBE_FEHLT
        if gruende & KNOPF_NIE or alles_zu:
            self._steht, self._verlangt = None, False
            if self._sperr_code == "knopf":
                self._sperr_code = KNOPF_NICHTS
            self.grund = self._endgrund = KNOPF_NICHTS
        elif gruende & PROBE_FEHLT and self._verlangt:
            return
        elif self._verlangt:
            self._faellig = jetzt
        self._vermutet = False

    def automatik(self, jetzt: float) -> None:
        """Jemand stellte den Akku-Modus auf „Automatik“ oder die Auswahl auf „auto“."""
        self._loesen(jetzt, BIS_AUTOMATIK)

    def steht_auf_automatik(self, jetzt: float) -> None:
        """Der Akku-Modus steht auf „Automatik“, ohne dass ihn jemand dorthin stellte (er stand schon dort, oder 2.0 tat es).
        Regelmäßig zu rufen, solange das so ist: Steht auch die Auswahl auf „auto“, löst sich „bis Automatik“ von selbst,
        aber erst ``pause_s`` nach dem Ende und nie, solange das Beenden noch aussteht oder am Wechselrichter noch ein
        Befehl gelten könnte, den niemand mehr beendet (er hörte nicht mehr auf uns). Kam ein Beenden nur halb an, gilt
        der Rest so lange, als wäre der Befehl eben erst geschrieben."""
        if self._steht is not None and jetzt < max(self._befehl_t, self._beenden_t) + self.werte.verloren_s:
            return
        if not self.beschaeftigt and jetzt - self._ende >= self.werte.pause_s:
            self._loesen(jetzt, BIS_AUTOMATIK)

    def freigeben(self, jetzt: float) -> None:
        """Knopf „wieder freigeben“: löst jede Sperre."""
        self._loesen(jetzt, BIS_AUTOMATIK, BIS_FREIGABE)

    # ---- eine Runde --------------------------------------------------------------------------------------------------

    def runde(self, gelesen: dict[str, Any] | None, jetzt: float) -> Auftrag:
        """Nach dem Lesen (None = Verbindung weg), vor dem Schreiben."""
        self._jetzt = self._runde = jetzt
        self._faellig = jetzt + self.werte.lesen_s
        try:
            auftrag = self._runde_befehl(gelesen, jetzt) if self.modus != AUTO else None
            return auftrag or self._runde_beenden(gelesen, jetzt)
        except Exception:  # noqa: BLE001 – ein Fehler darf die Runden nie anhalten
            self._unerwartet(jetzt)
            return self._nichts()

    def geschrieben(self, auftrag: Auftrag, zurueck: dict[int, float | None], jetzt: float) -> None:
        """Der ganze Satz ist geschrieben. Was am Gerät steht, gilt auch bei veralteter Nummer, das Urteil nicht."""
        self._jetzt = jetzt
        if auftrag.art == NICHTS:
            return
        self._satz = dict(auftrag.satz or {})
        self._schrieb, self._schrieb_runde = jetzt, self._runde
        self._start_offen = False
        self._ausnahmen = 0
        self._vermutet = False
        if auftrag.art == BEENDEN or auftrag.nummer == self.nummer:
            self._verlangt = False  # beendet oder durch den neuen Befehl ersetzt
        self._gelungen(jetzt)
        self._pause_neu(auftrag, jetzt)
        if auftrag.art == BEENDEN:
            self._steht = None
            if self.modus == AUTO:
                self.grund = self._endgrund
            elif self._hindernis(jetzt) is None:
                self._faellig = jetzt
            return
        self._steht, self._befehl_t = auftrag.modus, jetzt
        if self.modus == AUTO:  # zu spät: Der Befehl ist schon zu Ende
            self._beenden_verlangen(jetzt)
            return
        if auftrag.nummer >= self._erste:  # auch wenn inzwischen nur die Leistung neu ist: Dieser Befehl läuft
            self._begonnen = True
        if auftrag.nummer == self.nummer:
            if self._ab is None:
                self._ab = jetzt
            self._zurueck = dict(zurueck or {})
            try:
                richtig = self.regeln.zurueck_ok(auftrag.satz, self._zurueck)
            except Exception:  # noqa: BLE001
                self._unerwartet(jetzt)
                return
            self._falsch = 0 if richtig else self._falsch + 1
            if self._falsch >= 2:
                self._enden("zurueckgelesen", jetzt)

    def fehlgeschlagen(self, auftrag: Auftrag, ausnahme: int | None, jetzt: float, veraltet: bool = False) -> None:
        """Schreiben misslungen, vielleicht mittendrin. ``ausnahme``: Modbus-Ausnahme, None = Verbindung. ``veraltet``: Es
        dauerte zu lange, der Rest ging darum nicht mehr hinaus."""
        self._jetzt = jetzt
        if ausnahme is None:
            self._gestoert = True
        if auftrag.art == NICHTS:
            return
        self._vermutet = False
        self._satz = None
        self._pause_neu(auftrag, jetzt)
        self._koennte_stehen(auftrag, jetzt)
        if auftrag.art == BEENDEN:
            self._beenden_t = jetzt
        if auftrag.art == BEENDEN and self._steht is None:  # das vor dem ersten Befehl: Es kam vielleicht zur Hälfte an
            self._steht, self._befehl_t = UNBEKANNT, jetzt
            if self.modus == AUTO:
                self._beenden_verlangen(jetzt)
                self._versuche = 1
        if veraltet and self._einmal:  # der Wechselrichter lehnte nichts ab: Der eine Versuch bleibt übrig
            self._versuche = 0
        if self.modus == AUTO:
            if auftrag.art == BEFEHL:
                self._beenden_verlangen(jetzt)
            else:
                self._fehlversuch(jetzt)
        elif auftrag.nummer == self.nummer:
            if ausnahme is not None:
                self._ausnahmen += 1
                abgelehnt = ausnahme not in _BESCHAEFTIGT
                if abgelehnt or self._ausnahmen >= _BESCHAEFTIGT_HOECHSTENS:
                    self._enden("abgelehnt", jetzt, einmal=abgelehnt)
                    return
            if auftrag.art == BEENDEN:  # der alte Befehl läuft noch: nicht bis zur nächsten vollen Runde warten
                self._faellig = min(self._faellig, jetzt + BEENDEN_ABSTAND_S)

    # ---- der laufende Befehl -----------------------------------------------------------------------------------------

    def _runde_befehl(self, gelesen: dict[str, Any] | None, jetzt: float) -> Auftrag | None:
        """Auftrag des laufenden Befehls; None = er ist in dieser Runde zu Ende gegangen."""
        lesbar = gelesen is not None and bool(self.regeln.lesbar(gelesen))
        if lesbar and self._begonnen and jetzt - self._schrieb > self.werte.neu_ab_s:
            self._von_vorn()  # der Wechselrichter hat inzwischen vielleicht selbst übernommen
            self._nach_luecke = True
        code = self._frist(jetzt)
        if code is None and lesbar:
            code = self._urteil(gelesen, jetzt)
        elif code is None and gelesen is not None and self._steuerung_weg(gelesen):
            code = "steuerung_weg"
        if code:
            self._enden(code, jetzt)
            return None
        hindernis = self._hindernis(jetzt)
        # Was von vorher steht, läuft nie weiter: Kann der neue Befehl jetzt nicht hinaus, wird es beendet. (Nur eine neue
        # Leistung ist kein neuer Befehl.)
        altes_beenden = self._steht is not None and (hindernis is not None or not (lesbar or self._begonnen))
        if not lesbar:
            self._gestoert = True
            # Den alten Befehl beenden geht auch ohne Messwerte, solange die Verbindung steht. Der eigene läuft weiter
            altes_beenden = altes_beenden and not self._nach_luecke
            return self._auftrag_beenden(jetzt) if altes_beenden and gelesen is not None else self._nichts()
        if altes_beenden or hindernis == _BEENDEN:
            return self._auftrag_beenden(jetzt)
        if hindernis is None:
            satz = self.regeln.satz(self.modus, self.leistung_w, self.freigabe)
            if self._schreiben_faellig(satz, jetzt):
                hoechstens = int(self.freigabe.befehle[LADEN]) if self.modus == LADEN else OHNE_LADEN_MAX_W
                auftrag = Auftrag(BEFEHL, dict(satz), self.nummer, hoechstens, self._vorher(jetzt), self.modus)
                self._pause_neu(auftrag, jetzt)
                self._koennte_stehen(auftrag, jetzt)
                return auftrag
        self._gelungen(jetzt)
        return self._nichts()

    def _frist(self, jetzt: float) -> str | None:
        """Endgründe, die nur an der Uhr hängen."""
        w = self.werte
        if jetzt - self._seit >= w.hoechstdauer_s:
            return "hoechstdauer"
        if self._hindernis(jetzt) == _LEISTUNG and jetzt - self._seit >= w.leistung_warten_s:
            return "keine_leistung"
        if jetzt - self._gut >= w.verbindung_ende_s:
            return "verbindung"
        return None

    def _urteil(self, gelesen: dict[str, Any], jetzt: float) -> str | None:
        """Endgründe aus den Messwerten: Steuerung, Ladestand, Startregeln, „folgt nicht“, „zu hoch“."""
        code = self.regeln.ende(self.modus, gelesen)
        if code is None and not self._begonnen:
            code = self.regeln.start(self.modus, gelesen)
        if code is not None or self._ab is None or jetzt - self._ab < self.werte.einschwingen_s:
            return code
        w = self.werte
        if self.modus in MIT_LEISTUNG:
            akku = self.regeln.akku_w(gelesen)
            if akku is not None:
                mehr = (-akku if self.modus == LADEN else akku) - self.leistung_w
                self._zu_hoch = self._zu_hoch + 1 if mehr > w.zu_hoch_w else 0
                if self._zu_hoch >= w.zu_hoch_anzahl:
                    return "leistung_zu_hoch"
            if self.leistung_w < w.folgt_ab_w:
                return None
        folgt = self.regeln.folgt(self.modus, self.leistung_w, gelesen, self._zurueck)
        if folgt is None:
            return None
        if folgt:
            self._folge = 0
            return None
        self._folge += 1
        self._fenster = [t for t in self._fenster if jetzt - t <= w.fenster_s] + [jetzt]
        if self._folge >= w.folge_anzahl or (w.fenster_anzahl and len(self._fenster) >= w.fenster_anzahl):
            return "folgt_nicht"
        return None

    def _hindernis(self, jetzt: float) -> str | None:
        """Was fehlt dem gewählten Befehl noch bis zum ersten Schreiben?"""
        erst_beenden = self.werte.start_beenden and self._start_offen
        if self.modus in MIT_LEISTUNG:
            if self.leistung_w <= 0:
                return _LEISTUNG
            return _BEENDEN if erst_beenden else None  # sonst ersetzt der neue Sollwert, was noch steht
        if self._begonnen:
            return None
        if self._verlangt:  # ein verlangtes Beenden geht jeder Sperre vor, auch ohne Pause
            return _BEENDEN
        if self.freigabe.sperre_direkt:
            return None
        if erst_beenden or self._steht in (*MIT_LEISTUNG, UNBEKANNT):
            return _BEENDEN
        return _PAUSE if jetzt < self._sperre_ab else None

    def _schreiben_faellig(self, satz: dict[int, float], jetzt: float) -> bool:
        w = self.werte
        return (self._ab is None or satz != self._satz or w.schreiben_s <= w.lesen_s
                or jetzt - self._schrieb_runde >= w.schreiben_s - RUNDE_SPIEL_S)

    def _neu(self, jetzt: float) -> None:
        """Neuer Befehl, neue Leistung oder Ende: Was unterwegs ist, ist veraltet, die nächste Runde kommt sofort."""
        self.nummer += 1
        self._faellig = jetzt

    def _von_vorn(self) -> None:
        self._begonnen = False  # schon einmal ganz geschrieben (danach keine Startregeln und kein Hindernis mehr)
        self._falsch = 0  # so oft hintereinander falsch zurückgelesen
        self._ab: float | None = None  # erstes gelungenes Schreiben mit diesem Befehl und dieser Leistung
        self._zurueck: dict[int, float | None] = {}
        self._folge = 0
        self._fenster: list[float] = []
        self._zu_hoch = 0

    # ---- Enden und Beenden -------------------------------------------------------------------------------------------

    def _enden(self, code: str, jetzt: float, einmal: bool = False) -> None:
        """Der einzige Weg, auf dem ein Befehl aufhört. ``einmal``: Der Wechselrichter lehnt ab, darum danach höchstens ein
        Versuch zu beenden. Beendet wird immer, auch bei „Steuerung weg“: Einmal kann ein Lesefehler sein
        (``_weg_gelesen``)."""
        art = ENDEN.get(code, BIS_FREIGABE)
        strenger = _RANG[art] > _RANG[self.sperre]  # nie von „bis Freigabe“ zurück auf „bis Automatik“
        if strenger:
            self.sperre, self._sperr_code = art, code
        if strenger or self.modus != AUTO:
            self.grund = self._endgrund = code
        self.modus = AUTO
        self.leistung_w = 0.0
        self._von_vorn()
        self._neu(jetzt)
        self._einmal = einmal
        self._ende = jetzt
        self._beenden_verlangen(jetzt)

    def _beenden_verlangen(self, jetzt: float) -> None:
        """Beenden, was von uns noch stehen könnte: sofort, und scheitert es, immer wieder (``_naechster_versuch``)."""
        self._verlangt = self._steht is not None
        self._versuche = self._weg = 0
        self._faellig = jetzt

    def _beenden_bis(self) -> float:
        """Ab dann hat der Wechselrichter von selbst übernommen."""
        return self._befehl_t + self.werte.verloren_s

    def _runde_beenden(self, gelesen: dict[str, Any] | None, jetzt: float) -> Auftrag:
        """Es läuft kein Befehl: beenden, falls das noch aussteht. Messwerte braucht es dafür nicht, nur die Verbindung."""
        if not self._verlangt:
            return self._nichts()
        if self._versuche >= (1 if self._einmal else BEENDEN_VERSUCHE):  # der letzte Versuch blieb ohne Rückmeldung
            self._fehlversuch(jetzt)
        if jetzt >= self._beenden_bis() - RUNDE_SPIEL_S:
            self._verlangt = False
            if self.grund == MISSLUNGEN:
                self.grund = self._sperr_code or AUFGEGEBEN
        if not self._verlangt:
            self._vermutet = False
            return self._nichts()
        if self._vermutet:  # geschrieben wird erst mit der Lese-Probe; dauert es, soll es jemand erfahren
            self._faellig = min(self._faellig, self._beenden_bis())
            if jetzt - self._ende >= BEENDEN_DANACH_S:
                self.grund = MISSLUNGEN
            return self._nichts()
        if gelesen is not None and self._steuerung_weg(gelesen):
            self._weg_gelesen(jetzt)
            return self._nichts()
        if gelesen is not None:
            self._weg = 0
        self._versuche += 1
        self._naechster_versuch(jetzt)
        if gelesen is None or self._zuletzt_frei.offen is None:  # keine Verbindung, oder die Grenzen sind noch unbekannt
            self._gestoert = True
            if self._einmal:  # geschrieben wurde nichts: Der eine Versuch bleibt übrig
                self._versuche = 0
            self._fehlversuch(jetzt)
            return self._nichts()
        return self._auftrag_beenden(jetzt)

    def _weg_gelesen(self, jetzt: float) -> None:
        """Einmal kann ein Lesefehler sein: Es wird nichts geschrieben, der Versuch bleibt übrig."""
        self._weg += 1
        self._faellig = min(jetzt + BEENDEN_ABSTAND_S, self._beenden_bis())
        if self._weg >= WEG_HOECHSTENS:
            self._verlangt = False
            self.grund = self._endgrund if self._endgrund == "steuerung_weg" else BEENDEN_WEG

    def _steuerung_weg(self, gelesen: dict[str, Any]) -> bool:
        """Der Wechselrichter hört nicht mehr auf uns: Dann wird nichts mehr geschrieben, auch kein Beenden, und auch dann
        nicht, wenn andere Werte fehlen. Im Zweifel nein: lieber beenden."""
        try:
            return self.regeln.ende(self._steht or self.modus, gelesen) == "steuerung_weg"
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Steuern: unerwarteter Fehler")
            return False

    def _auftrag_beenden(self, jetzt: float) -> Auftrag:
        modus = self._steht
        if modus == UNBEKANNT or (modus not in MIT_LEISTUNG and jetzt < self._sperre_ab):
            modus = None  # die Sperre kam ohne Pause: Der Sollwert davor könnte mit offenen Grenzen weiterlaufen
        satz = self.regeln.beenden(modus, self._zuletzt_frei)
        self._beenden_t = jetzt
        return Auftrag(BEENDEN, dict(satz), self.nummer, OHNE_LADEN_MAX_W, self._vorher(jetzt), modus)

    def _fehlversuch(self, jetzt: float) -> None:
        """Gescheitert. ``_steht`` bleibt auch nach dem Aufgeben: Vor einer Sperre wird erst beendet."""
        if not self._verlangt or not self._versuche:  # Rückmeldung von vor einem neuen Verlangen
            return
        if self._einmal:
            self._verlangt = False
            self.grund = AUFGEGEBEN
            return
        if self._versuche >= BEENDEN_VERSUCHE:
            self.grund = MISSLUNGEN
        self._naechster_versuch(jetzt)

    def _naechster_versuch(self, jetzt: float) -> None:
        abstand = BEENDEN_ABSTAND_S if self._versuche < BEENDEN_VERSUCHE else BEENDEN_DANACH_S
        self._faellig = min(jetzt + abstand, self._beenden_bis())

    def _unerwartet(self, jetzt: float) -> None:
        _LOGGER.exception("Steuern: unerwarteter Fehler")
        if self.modus != AUTO:
            self._enden(FEHLER, jetzt)
        else:
            self._fehlversuch(jetzt)

    # ---- Kleines -----------------------------------------------------------------------------------------------------

    def _nichts(self) -> Auftrag:
        return Auftrag(NICHTS, None, self.nummer, OHNE_LADEN_MAX_W, None)

    def _vorher(self, jetzt: float) -> dict[int, float] | None:
        """Der vorige Satz, solange er noch gelten könnte (nicht ``neu_ab_s``): Beim Senken stünde sonst kurz kleinste über
        größte Leistung. Gilt er schon nicht mehr, schadet diese Reihenfolge nicht."""
        if self._satz is None or jetzt - self._schrieb > self.werte.verloren_s:
            return None
        return dict(self._satz)

    def _koennte_stehen(self, auftrag: Auftrag, jetzt: float) -> None:
        """Ausgegeben oder misslungen: vielleicht steht er schon. Ein Sollwert gilt weiter, bis ihn etwas sicher ersetzt."""
        if auftrag.art != BEFEHL:
            return
        self._befehl_t = jetzt
        if self._steht not in (*MIT_LEISTUNG, UNBEKANNT):
            self._steht = auftrag.modus

    def _pause_neu(self, auftrag: Auftrag, jetzt: float) -> None:
        """Der Auftrag schreibt oder beendet einen Sollwert, vielleicht kam er auch nur zum Teil an: Die Pause vor einer
        Sperre zählt ab hier."""
        if auftrag.modus is None or auftrag.modus in MIT_LEISTUNG:
            self._sperre_ab = jetzt + self.werte.pause_s

    def _gelungen(self, jetzt: float) -> None:
        self._gut = jetzt
        self._gestoert = False

    def _loesen(self, jetzt: float, *arten: str) -> None:
        self._jetzt = jetzt
        if self.sperre in arten:
            self.sperre = self._sperr_code = None


# ---- Texte (Endgründe, Ablehnungen, Freigabe) --------------------------------------------------------------------------
# Was nur einen Hersteller betrifft, steht in dessen Modul.

TEXTE: dict[str, tuple[str, str]] = {
    # ``{wr}`` ist der Name des Herstellers, ``text`` setzt ihn ein. Gründe sind ganze Sätze: was los ist, dann was zu tun
    # ist. Zustände und Sperr-Arten beginnen als Satzteile.
    # Zustände
    AUS: ("aus", "off"),
    BEREIT: ("bereit", "ready"),
    STEUERT: ("steuert", "controlling"),
    WARTET: ("wartet", "waiting"),
    GESTOERT: ("gestört", "fault"),
    GESPERRT: ("gesperrt", "locked"),  # als Ablehnung zusammen mit Sperr-Art und Grund zeigen
    # Sperr-Arten
    BIS_AUTOMATIK: ("gesperrt, bis „Akku-Modus“ und „{wr} Speicher-Steuermodus“ auf „Automatik“ stehen oder ein "
                    "Administrator „{wr}-Steuerung wieder freigeben“ drückt. Stehen beide schon dort, löst sich die Sperre "
                    "nach einigen Minuten von selbst.",
                    "locked until “Battery mode” and “{wr} storage control mode” are set to “Automatic” or an administrator "
                    "presses “Re-enable {wr} control”. If both are already set to it, the lock releases by itself after a "
                    "few minutes."),
    BIS_FREIGABE: ("gesperrt, bis ein Administrator „{wr}-Steuerung wieder freigeben“ drückt",
                   "locked until an administrator presses “Re-enable {wr} control”"),
    # Endgründe
    "automatik": ("Der Modus wurde auf „Automatik“ gestellt. Es ist nichts zu tun.",
                  "The mode was set to “Automatic”. There is nothing to do."),
    "hoechstdauer": ("Ein Befehl darf höchstens 12 Stunden laufen. Stelle „Akku-Modus“ und „{wr} Speicher-Steuermodus“ auf "
                     "„Automatik“. Danach kannst du den Befehl wieder wählen.",
                     "A command may run for 12 hours at most. Set “Battery mode” and “{wr} storage control mode” to "
                     "“Automatic”. After that you can select the command again."),
    "soc_unten": ("Der Akku ist zu leer zum Entladen. Stelle „Akku-Modus“ und „{wr} Speicher-Steuermodus“ auf „Automatik“ "
                  "und warte, bis der Akku voller ist.",
                  "The battery is too empty to discharge. Set “Battery mode” and “{wr} storage control mode” to "
                  "“Automatic” and wait until the battery is fuller."),
    "soc_unten_sperre": ("Der Akku ist fast leer und muss laden dürfen. Stelle „Akku-Modus“ und „{wr} "
                         "Speicher-Steuermodus“ auf „Automatik“ und warte, bis der Akku voller ist.",
                         "The battery is almost empty and must be allowed to charge. Set “Battery mode” and “{wr} storage "
                         "control mode” to “Automatic” and wait until the battery is fuller."),
    "soc_oben": ("Der Akku ist voll genug, das Laden aus dem Netz endet hier. Stelle „Akku-Modus“ und „{wr} "
                 "Speicher-Steuermodus“ auf „Automatik“, bevor du wieder aus dem Netz lädst.",
                 "The battery is full enough, charging from the grid ends here. Set “Battery mode” and “{wr} storage "
                 "control mode” to “Automatic” before you charge from the grid again."),
    "verbindung": ("Der {wr} hat zu lange nicht geantwortet. Prüfe das Netzwerk und stelle dann „Akku-Modus“ und „{wr} "
                   "Speicher-Steuermodus“ auf „Automatik“.",
                   "The {wr} has not answered for too long. Check the network, then set “Battery mode” and “{wr} storage "
                   "control mode” to “Automatic”."),
    "abgelehnt": ("Der {wr} hat den Befehl abgelehnt. Drücke „{wr}-Lese-Probe starten“ und, wenn sie bestanden ist, "
                  "„{wr}-Steuerung wieder freigeben“.",
                  "The {wr} refused the command. Press “Start {wr} read probe” and, once it has passed, “Re-enable {wr} "
                  "control”."),
    "zurueckgelesen": ("Im {wr} steht etwas anderes, als 2.0 geschrieben hat. Schalte andere Programme aus, die den Akku "
                       "steuern, und drücke dann „{wr}-Steuerung wieder freigeben“.",
                       "The {wr} holds something other than what 2.0 wrote. Switch off other programs that control the "
                       "battery, then press “Re-enable {wr} control”."),
    "folgt_nicht": ("Der Akku tut nicht, was 2.0 verlangt. Schalte andere Programme aus, die den Akku steuern, und drücke "
                    "dann „{wr}-Steuerung wieder freigeben“.",
                    "The battery does not do what 2.0 asks for. Switch off other programs that control the battery, then "
                    "press “Re-enable {wr} control”."),
    "leistung_zu_hoch": ("Der Akku lief mit viel mehr Leistung, als 2.0 verlangt hat. Schalte andere Programme aus, die "
                         "den Akku steuern, und drücke dann „{wr}-Steuerung wieder freigeben“.",
                         "The battery ran at much more power than 2.0 asked for. Switch off other programs that control "
                         "the battery, then press “Re-enable {wr} control”."),
    "freigabe_weg": ("2.0 darf diesen Akku nicht mehr steuern. Sieh im Dialog „{wr} steuern“ nach, was fehlt. Stelle danach "
                     "„Akku-Modus“ und „{wr} Speicher-Steuermodus“ auf „Automatik“.",
                     "2.0 may no longer control this battery. Check in the dialog “Control {wr}” what is missing. Then set "
                     "“Battery mode” and “{wr} storage control mode” to “Automatic”."),
    "knopf": ("Jemand hat „{wr}-Steuerung sofort beenden“ gedrückt. Soll 2.0 wieder steuern, drückt ein Administrator "
              "„{wr}-Steuerung wieder freigeben“.",
              "Someone pressed “Stop {wr} control now”. If 2.0 should control again, an administrator presses “Re-enable "
              "{wr} control”."),
    KNOPF_NICHTS: ("2.0 hat nichts an den {wr} geschrieben, weil es diesen Akku nicht steuern darf. Sieh nach, ob der Akku "
                   "normal lädt und entlädt. Soll 2.0 steuern, behebe den Grund und drücke „{wr}-Steuerung wieder "
                   "freigeben“.",
                   "2.0 wrote nothing to the {wr} because it may not control this battery. Check that the battery charges "
                   "and discharges normally. If 2.0 should control, fix the reason and press “Re-enable {wr} control”."),
    "keine_leistung": ("Es war keine Leistung eingestellt. Stelle „{wr} Speicher-Steuermodus“ erst auf „Automatik“ und dann "
                       "wieder auf den Befehl. Stelle gleich danach „{wr} Netz-Ladeleistung“ oder „{wr} "
                       "Netz-Entladeleistung“ ein.",
                       "No power was set. First set “{wr} storage control mode” to “Automatic” and then back to the "
                       "command. Right after that, set “{wr} grid charge power” or “{wr} grid discharge power”."),
    STILLSTAND: ("Home Assistant stand eine Zeit lang still, etwa weil die virtuelle Maschine angehalten war. Stelle "
                 "„Akku-Modus“ und „{wr} Speicher-Steuermodus“ auf „Automatik“. Danach kannst du den Befehl wieder wählen.",
                 "Home Assistant stood still for a while, for example because the virtual machine was paused. Set “Battery "
                 "mode” and “{wr} storage control mode” to “Automatic”. After that you can select the command again."),
    "neu_laden": ("2.0 wurde neu geladen. Es ist nichts zu tun.", "2.0 was reloaded. There is nothing to do."),
    "herunterfahren": ("Home Assistant wurde beendet. Es ist nichts zu tun.",
                       "Home Assistant was shut down. There is nothing to do."),
    "zuruecksetzen": ("Jemand hat „Alles zurücksetzen“ gedrückt. Die Funktionen wie Zeitplan oder Vollladen sind jetzt aus. "
                      "Schalte die wieder ein, die du brauchst.",
                      "Someone pressed “Reset everything”. Functions such as the schedule or full charging are now off. "
                      "Switch the ones you need back on."),
    MISSLUNGEN: ("Das Beenden kam beim {wr} noch nicht an, 2.0 versucht es weiter. Prüfe die Verbindung zum {wr}.",
                 "Stopping has not reached the {wr} yet, 2.0 keeps trying. Check the connection to the {wr}."),
    AUFGEGEBEN: ("Das Beenden kam beim {wr} nicht an. Nach einigen Minuten regelt er den Akku von selbst wieder. Sieh nach, "
                 "ob der Akku normal lädt und entlädt.",
                 "Stopping did not reach the {wr}. After a few minutes it controls the battery by itself again. Check that "
                 "the battery charges and discharges normally."),
    BEENDEN_WEG: ("Der {wr} nimmt keine Befehle mehr an, auch das Beenden nicht. Drücke „{wr}-Lese-Probe starten“ und sieh "
                  "nach, ob der Akku normal lädt und entlädt.",
                  "The {wr} no longer accepts commands, not even stopping. Press “Start {wr} read probe” and check that the "
                  "battery charges and discharges normally."),
    FEHLER: ("In 2.0 ist ein unerwarteter Fehler passiert. Bitte melde ihn mit der Datei aus „Diagnosedaten "
             "herunterladen“ und drücke dann „{wr}-Steuerung wieder freigeben“.",
             "An unexpected error occurred in 2.0. Please report it with the file from “Download diagnostics”, then press "
             "“Re-enable {wr} control”."),
    # Warum der letzte Befehl endete, wenn nichts mehr gesperrt ist (``nur_grund``): was war, und nichts mehr zu tun. Es
    # steht bis zum nächsten Befehl da, muss also auch viel später noch stimmen. ``MISSLUNGEN`` hat hier keinen Text: Der
    # Grund verschwindet von selbst, und bis dahin ist noch etwas zu tun.
    "automatik_nur_grund": ("Der Modus wurde auf „Automatik“ gestellt.", "The mode was set to “Automatic”."),
    "hoechstdauer_nur_grund": ("Der Befehl lief 12 Stunden, länger darf keiner laufen.",
                               "The command ran for 12 hours, which is the maximum."),
    "soc_unten_nur_grund": ("Der Akku war zu leer zum Entladen.", "The battery was too empty to discharge."),
    "soc_unten_sperre_nur_grund": ("Der Akku war fast leer und musste laden dürfen.",
                                   "The battery was almost empty and had to be allowed to charge."),
    "soc_oben_nur_grund": ("Der Akku war voll genug, darum endete das Laden aus dem Netz.",
                           "The battery was full enough, so charging from the grid ended."),
    "verbindung_nur_grund": ("Der {wr} hat zu lange nicht geantwortet.", "The {wr} did not answer for too long."),
    "abgelehnt_nur_grund": ("Der {wr} hat den Befehl abgelehnt.", "The {wr} refused the command."),
    "zurueckgelesen_nur_grund": ("Im {wr} stand etwas anderes, als 2.0 geschrieben hatte.",
                                 "The {wr} held something other than what 2.0 had written."),
    "folgt_nicht_nur_grund": ("Der Akku tat nicht, was 2.0 verlangt hat.",
                              "The battery did not do what 2.0 asked for."),
    "leistung_zu_hoch_nur_grund": ("Der Akku lief mit viel mehr Leistung, als 2.0 verlangt hat.",
                                   "The battery ran at much more power than 2.0 asked for."),
    "freigabe_weg_nur_grund": ("2.0 durfte diesen Akku nicht mehr steuern.",
                               "2.0 was no longer allowed to control this battery."),
    "knopf_nur_grund": ("Jemand hat „{wr}-Steuerung sofort beenden“ gedrückt.", "Someone pressed “Stop {wr} control now”."),
    f"{KNOPF_NICHTS}_nur_grund": ("Jemand hat „{wr}-Steuerung sofort beenden“ gedrückt, 2.0 hat dabei nichts geschrieben.",
                                  "Someone pressed “Stop {wr} control now”, 2.0 wrote nothing."),
    "keine_leistung_nur_grund": ("Es war keine Leistung eingestellt.", "No power was set."),
    f"{STILLSTAND}_nur_grund": ("Home Assistant wurde eine Zeit lang angehalten.", "Home Assistant was paused for a while."),
    "neu_laden_nur_grund": ("2.0 wurde neu geladen.", "2.0 was reloaded."),
    "herunterfahren_nur_grund": ("Home Assistant wurde beendet.", "Home Assistant was shut down."),
    "zuruecksetzen_nur_grund": ("Jemand hat „Alles zurücksetzen“ gedrückt.", "Someone pressed “Reset everything”."),
    f"{AUFGEGEBEN}_nur_grund": ("Das Beenden kam beim {wr} nicht an. Spätestens einige Minuten danach regelt er den Akku "
                                "wieder selbst.",
                                "Stopping did not reach the {wr}. At most a few minutes later, it controls the battery by "
                                "itself again."),
    f"{BEENDEN_WEG}_nur_grund": ("Der {wr} nahm das Beenden nicht mehr an. Spätestens einige Minuten danach regelt er den "
                                 "Akku wieder selbst.",
                                 "The {wr} no longer accepted stopping. At most a few minutes later, it controls the "
                                 "battery by itself again."),
    f"{FEHLER}_nur_grund": ("In 2.0 ist ein unerwarteter Fehler passiert.", "An unexpected error occurred in 2.0."),
    # Ablehnungen
    "nicht_frei": ("2.0 darf diesen Akku noch nicht steuern. Sieh im Dialog „{wr} steuern“ nach, was fehlt.",
                   "2.0 may not control this battery yet. Check in the dialog “Control {wr}” what is missing."),
    "modus_gesperrt": ("Diesen Befehl darf 2.0 hier nicht geben. Sieh im Dialog „{wr} steuern“ nach, was dafür fehlt.",
                       "2.0 may not give this command here. Check in the dialog “Control {wr}” what is missing for it."),
    "geraetetest_laeuft": ("Der Gerätetest läuft gerade. Warte, bis er fertig ist, oder drücke „{wr}-Gerätetest "
                           "abbrechen“.",
                           "The device test is running. Wait until it is finished, or press “Abort {wr} device test”."),
    "befehl_laeuft": ("2.0 steuert den {wr} gerade oder beendet noch einen Befehl. Stelle „{wr} Speicher-Steuermodus“ auf "
                      "„Automatik“, warte kurz und versuche es dann wieder.",
                      "2.0 is controlling the {wr} right now or is still stopping a command. Set “{wr} storage control "
                      "mode” to “Automatic”, wait a moment and then try again."),
    "leistung_klein": ("Die Leistung ist zu klein. Stelle „{wr} Netz-Ladeleistung“ oder „{wr} Netz-Entladeleistung“ auf "
                       "mindestens 100 W.",
                       "The power is too low. Set “{wr} grid charge power” or “{wr} grid discharge power” to at least 100 "
                       "W."),
    "leistung_gross": ("Die Leistung ist höher, als 2.0 hier darf. Stelle weniger ein. Wie viel geht, steht im Dialog "
                       "„{wr} steuern“.",
                       "The power is higher than 2.0 may use here. Set less. The dialog “Control {wr}” shows how much is "
                       "possible."),
    "unbekannter_modus": ("Diesen Modus gibt es nicht. Wähle einen aus der Liste „{wr} Speicher-Steuermodus“.",
                          "This mode does not exist. Select one from the list “{wr} storage control mode”."),
    # Freigabe
    "haekchen_fehlt": ("Das Häkchen „2.0 darf diesen Akku steuern“ fehlt. Setze es im Dialog „{wr} steuern“.",
                       "The tick “2.0 may control this battery” is missing. Set it in the dialog “Control {wr}”."),
    "allein_fehlt": ("Das Häkchen „Nichts anderes steuert den Akku“ fehlt. Setze es im Dialog „{wr} steuern“, wenn es "
                     "stimmt.",
                     "The tick “Nothing else controls the battery” is missing. Set it in the dialog “Control {wr}” if it "
                     "is true."),
    "probe_fehlt": ("Seit dem letzten Start der Integration ist die Lese-Probe noch nicht bestanden. Drücke „{wr}-Lese-Probe starten“.",
                    "The read probe has not passed since the integration last started. Press “Start {wr} read probe”."),
    "modell_fehlt": ("Das Modell des {wr} ließ sich nicht lesen. Drücke „{wr}-Lese-Probe starten“.",
                     "The model of the {wr} could not be read. Press “Start {wr} read probe”."),
    "firmware_fehlt": ("Die Firmware-Version des {wr} ließ sich nicht lesen. Drücke „{wr}-Lese-Probe starten“.",
                       "The firmware version of the {wr} could not be read. Press “Start {wr} read probe”."),
    "test_fehlt": ("Für diesen {wr} mit dieser Firmware gibt es noch keinen Gerätetest. Erlaube ihn im Dialog "
                   "„{wr}-Gerätetest“ und drücke „{wr}-Gerätetest starten“.",
                   "There is no device test yet for this {wr} with this firmware. Allow it in the dialog “{wr} device "
                   "test” and press “Start {wr} device test”."),
    "kein_befehl": ("Gerade ist kein Befehl erlaubt. Im Dialog „{wr} steuern“ steht bei jedem Befehl, was fehlt.",
                    "No command is allowed right now. The dialog “Control {wr}” shows for each command what is missing."),
    # Gründe je Modus
    "nicht_in_dieser_fassung": ("Diesen Modus gibt es in dieser Fassung noch nicht. Wähle einen anderen aus der Liste "
                                "„{wr} Speicher-Steuermodus“.",
                                "This mode is not available in this version yet. Select another one from the list “{wr} "
                                "storage control mode”."),
    # (noch) nie gemessen: Das kann an dem liegen, was der Schritt im Gerätetest braucht
    "nicht_belegt": ("Der Gerätetest hat noch nicht gezeigt, dass dieser Befehl wirkt. Er prüft ihn nur, wenn der Akku "
                     "gerade entlädt, etwa am Abend. Drücke dann „{wr}-Gerätetest starten“.",
                     "The device test has not shown yet that this command works. It only checks it while the battery is "
                     "discharging, for example in the evening. Then press “Start {wr} device test”."),
    "nicht_belegt_laden_sperren": ("Der Gerätetest hat noch nicht gezeigt, dass dieser Befehl wirkt. Er prüft ihn nur, wenn "
                                   "der Akku gerade mit Sonne lädt. Drücke dann „{wr}-Gerätetest starten“.",
                                   "The device test has not shown yet that this command works. It only checks it while the "
                                   "sun is charging the battery. Then press “Start {wr} device test”."),
    "nicht_belegt_laden": ("Der Gerätetest hat noch nicht gezeigt, dass dieser Befehl wirkt. Er prüft ihn nur mit dem "
                           "Häkchen „Netzladen ist bei mir erlaubt“ im Dialog „{wr}-Gerätetest“. Drücke dann "
                           "„{wr}-Gerätetest starten“.",
                           "The device test has not shown yet that this command works. It only checks it with the tick "
                           "“Grid charging is allowed for me” in the dialog “{wr} device test”. Then press “Start {wr} "
                           "device test”."),
    # Der Schritt lief, das Häkchen ist also gesetzt
    "laden_unklar": ("Der Gerätetest konnte das noch nicht zeigen, meist weil der Akku vorher schon ähnlich stark lud. Drücke "
                     "„{wr}-Gerätetest starten“ noch einmal, am besten am Abend.",
                     "The device test could not show this yet, usually because the battery was already charging at a similar "
                     "power. Press “Start {wr} device test” again, preferably in the evening."),
    "test_widerlegt": ("Im Gerätetest hat der {wr} das nicht getan. Willst du es noch einmal prüfen, drücke "
                       "„{wr}-Gerätetest Teil 2 starten“.",
                       "In the device test the {wr} did not do this. If you want to check it again, press “Start {wr} "
                       "device test part 2”."),
    "test_widerlegt_teil_1": ("Im Gerätetest hat der {wr} das nicht getan. Willst du es noch einmal prüfen, drücke "
                              "„{wr}-Gerätetest starten“.",
                              "In the device test the {wr} did not do this. If you want to check it again, press “Start "
                              "{wr} device test”."),
    "rueckfall_unbelegt": ("Der Gerätetest hat nicht gezeigt, dass der {wr} den Akku danach von selbst wieder regelt. "
                           "Drücke „{wr}-Gerätetest Teil 2 starten“.",
                           "The device test has not shown that the {wr} controls the battery by itself again afterwards. "
                           "Press “Start {wr} device test part 2”."),
}


def text(code: str, sprache: str | bool | None, wr: str) -> str:
    """Text eines Codes mit dem Namen des Herstellers; gerufen von ``kostal_steuern.text`` und ``sma_steuern.text``. Passt in
    einer Übersetzung ein Platzhalter nicht, kommt der englische Satz, auch der mit dem Namen."""
    return sprachen.satz(TEXTE[code], __name__, sprache).format(wr=wr) if code in TEXTE else code
