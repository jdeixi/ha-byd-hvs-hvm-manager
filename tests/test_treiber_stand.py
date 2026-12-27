"""Treiber der Abläufe: Jede Option, die der Kern bekommt, steht auch in ``_stand()``, und eine feste Uhrzeit geht nicht
verloren, wenn Home Assistant sie zu spät aufruft. Ohne Home Assistant, ohne pytest.

``apply()`` hängt einen Treiber nur neu ein, wenn sich ``_stand()`` ändert. Fehlt dort eine Option, rechnet er nach dem
Speichern des Dialogs mit dem alten Wert weiter, bis die Integration neu lädt (so bei „Neuer Versuch“ des Vollladens).

    python3 -m unittest discover -s tests -p "test_treiber_stand.py" -v
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import logging
from pathlib import Path
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_sprache_treiber as TT  # noqa: E402 – lädt die Treiber mit nachgestelltem Home Assistant

_P = TT._PAKET  # noqa: SLF001
C, AT, A = (sys.modules[f"{_P}.{n}"] for n in ("const", "ausloeser_treiber", "ablauf"))
STUFEN = {v: "beobachten" for k, v in vars(C).items() if k.startswith("CONF_") and "STUFE" in k}
# Was in einem Feld stehen kann: Entität, Zahl, Uhrzeit, Haken, Liste, Vorzeichen
WERTE = ("sensor.anders", 7, "02:20:00", True, ["sensor.anders"], "charge")


class Optionen(dict):
    """Ausgefüllte Dialoge: Felder ohne Vorgabe tragen eine Entität. Merkt sich, was gelesen wurde."""

    def __init__(self, *a):
        super().__init__(*a)
        self.gelesen: set[str] = set()

    def get(self, k, vorgabe=None):
        self.gelesen.add(k)
        if k in self:
            return self[k]
        return "sensor.x" if vorgabe is None else vorgabe


class StandTest(unittest.TestCase):
    def setUp(self):
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)
        register = types.SimpleNamespace(entities={}, async_get_entity_id=lambda *_: "text.x", async_get=lambda *_: None)
        for name, modul in list(sys.modules.items()):
            if name.startswith(f"{_P}.") and hasattr(modul, "er"):
                p = mock.patch.object(modul.er, "async_get", lambda _h: register, create=True)
                p.start()
                self.addCleanup(p.stop)

    def _bauen(self, modul: str, werte: dict):
        """(Rollen und Einstellungen des Kerns, _stand(), gelesene Optionen); ohne Kern steht vorn None."""
        o = Optionen({**STUFEN, C.CONF_PL_PREIS_MAX: "", **werte})
        t = TT._treiber(modul, "de")  # noqa: SLF001
        del t.wirksam
        t.hass.states.async_all = lambda *_: []
        t.entry = types.SimpleNamespace(options=o, runtime_data=None, entry_id="x", data={})
        gebaut = t._bauen()  # noqa: SLF001
        kern = {k: v for k, v in vars(t.kern).items() if k in ("r", "e")} if gebaut else None
        return repr(kern), t._stand(), set(o.gelesen)  # noqa: SLF001

    def test_jede_option_des_kerns(self):
        geprueft = 0
        for modul in TT.MODULE:
            kern, stand, gelesen = self._bauen(modul, {})
            self.assertNotEqual(kern, "None", modul)
            for opt in sorted(gelesen):
                for wert in WERTE:
                    try:
                        kern2, stand2, _ = self._bauen(modul, {opt: wert})
                    except (AttributeError, TypeError, ValueError):  # so ein Wert passt nicht in dieses Feld
                        continue
                    if kern2 == kern:
                        continue
                    geprueft += 1
                    with self.subTest(modul=modul, option=opt, wert=wert):
                        self.assertNotEqual(stand2, stand, "ändert den Kern, steht aber nicht in _stand()")
        self.assertGreater(geprueft, 500)  # der Vergleich greift wirklich

    def test_neuer_versuch(self):
        for modul in ("ausgleich", "zeitplan", "winter_schonung", "preisladen", "vollladen"):
            with self.subTest(modul):
                a, b = (self._bauen(modul, {"vl_neuer_versuch": n}) for n in (3, 10))
                self.assertNotEqual(a[0], b[0])
                self.assertNotEqual(a[1], b[1])


    def test_netzladen_nach_strompreis_kennt_die_entladesperre(self):
        """Ohne eigenen Eintrag gilt die Vorgabe der Akku-Steuerung – sonst wartete es nie auf eine hängende Sperre (Z-150)."""
        PL = TT.MODULE["preisladen"]
        # Pflicht ohne Vorgabe (die Notstromreserve) trägt jeder selbst ein
        pflicht = {o: "sensor.x" for o in C.PREISLADEN_PFLICHT_GEMEINSAM if not PL.vorgabe_gemeinsam(o)}
        pflicht |= {"pl_preis": "sensor.preis", "pl_prognose_heute": "sensor.prognose"}
        for werte, sperre in (({}, "input_boolean.akku_halten_sperre_eingriff"), ({"st_merker": ""}, "input_boolean.akku_halten_sperre_eingriff"),
                              ({"st_merker": "input_boolean.eigener"}, "input_boolean.eigener")):
            with self.subTest(werte):
                self.assertEqual(PL.preis_rollen({**pflicht, **werte}, "text.merker").sperre, sperre)

    def test_zeitplan_und_winter_kennen_die_entladesperre(self):
        """Ebenso Zeitplan und Winter-Schonung: Ohne eigenen Eintrag gilt die Vorgabe der Akku-Steuerung (1.x 1.79.0, B-236)."""
        vorgabe = "input_boolean.akku_halten_sperre_eingriff"
        for modul, rollen in (("zeitplan", "zeitplan_rollen"), ("winter_schonung", "winter_rollen")):
            for werte, sperre in (({}, vorgabe), ({"st_merker": ""}, vorgabe), ({"st_merker": "input_boolean.eigener"}, "input_boolean.eigener")):
                with self.subTest(modul=modul, werte=werte):
                    r = getattr(TT.MODULE[modul], rollen)({"lh_reserve": "number.reserve", **werte})
                    self.assertEqual(r.sperre, sperre)

    def test_zeitplan_und_winter_beobachten_jede_rolle(self):
        """Was der Kern liest, meldet der Verbund an: Neben der alten Automation zählt sonst nicht der zuletzt gemeldete Stand."""
        for modul, rollen, kern in (("zeitplan", "zeitplan_rollen", lambda m, r: m.ZP.Zeitplan(r)),
                                    ("winter_schonung", "winter_rollen", lambda m, r: m.WS.WinterSchonung(r))):
            with self.subTest(modul):
                m = TT.MODULE[modul]
                r = getattr(m, rollen)({"lh_reserve": "number.reserve", "lh_backup": ["binary_sensor.notstrom"],
                                        "lh_netzstatus": ["sensor.netzstatus"]})
                ids = {e for v in vars(r).values() for e in (v if isinstance(v, tuple) else (v,)) if e}
                self.assertIn(r.sperre, ids)
                self.assertEqual(set(kern(m, r).beobachtet()), ids)


class TageszeitTest(unittest.TestCase):
    """HA ruft eine feste Uhrzeit 0,05 bis 0,5 s danach auf, und später, wenn es gerade beschäftigt war."""

    def _treiber(self, *specs):
        self.angemeldet: list[tuple] = []
        p = mock.patch.object(AT.AusloeserTreiber, "_zeitgeber",
                              lambda _t, ziel, **w: self.angemeldet.append((ziel, w)))
        p.start()
        self.addCleanup(p.stop)
        t = object.__new__(AT.AusloeserTreiber)
        t.hass, t.specs, t._ab = None, specs, []  # noqa: SLF001
        for feld in ("_scharf", "_zuletzt", "_dauer_ab", "_uhr", "_uhr_ab", "_takt_zuletzt", "_zustand_ab"):
            setattr(t, feld, {})
        self.gefeuert: list[str] = []
        t.feuern = lambda a: self.gefeuert.append(a.id)
        t._einhaengen()  # noqa: SLF001
        return t

    def _rufen(self, wann: datetime, spaet: float):
        for ziel, w in self.angemeldet:
            if "hour" not in w or (w["hour"], w["minute"], w["second"]) == (wann.hour, wann.minute, wann.second):
                ziel(wann + timedelta(seconds=spaet))

    def test_kommt_zu_spaet(self):
        for zeit in ("09:00:00", "17:00:30", "23:59:59"):
            for spaet in (0.05, 0.4, 0.99, 1.2, 45, 300):
                with self.subTest(zeit=zeit, spaet=spaet):
                    self._treiber(A.AufTageszeit("bericht", zeit))
                    h, m, s = (int(x) for x in zeit.split(":"))
                    for tag in (20, 21):
                        self._rufen(datetime(2026, 12, tag, h, m, s, tzinfo=timezone.utc), spaet)
                    self.assertEqual(self.gefeuert, ["bericht", "bericht"])

    def test_mit_dem_takt(self):
        """Startzeit auf der vollen Minute: erst der Start, dann der Takt, jeder einmal, egal wer zuerst gerufen wird."""
        for umgekehrt in (False, True):
            for spaet in (0.1, 1.2, 45):
                with self.subTest(umgekehrt=umgekehrt, spaet=spaet):
                    self._treiber(A.AufTageszeit("start", "17:00:00"), A.AufTakt("takt", 1))
                    if umgekehrt:
                        self.angemeldet.reverse()
                    for minute in (0, 1):
                        self._rufen(datetime(2026, 12, 20, 17, minute, 0, tzinfo=timezone.utc), spaet)
                    self.assertEqual(self.gefeuert, ["start", "takt", "takt"])


if __name__ == "__main__":
    unittest.main()
