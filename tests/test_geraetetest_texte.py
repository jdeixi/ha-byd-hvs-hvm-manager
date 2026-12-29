"""Gerätetest von Kostal und SMA: Zu allem, was Kerne und Ablauf nennen können, gibt es einen deutschen und einen englischen
Text, auf dem Weg, den Knopf, Sensor und Logbuch gehen. Sonst sähe der Nutzer nur den Code.

    python3 -m unittest discover -s tests -p "test_geraetetest_texte.py" -v
"""

from __future__ import annotations

import ast
import json
import re
import types
import unittest

from ablauf_teil2 import GK, GS, K2, KG, NACHGESEHEN, S2, SG, TE, _ORDNER, nur_neu
from ablauf_teil2 import G2

URTEILE = {"FOLGT", "FOLGT_NICHT", "NICHT_PRUEFBAR", "UEBERSPRUNGEN", "GEMESSEN"}
FELDER = {"grund", "code", "vermerk", "rueckfall"}
CODE = re.compile(r"[a-z][a-z0-9_]+\Z")


def _strings(k: ast.AST | None, modul: types.ModuleType) -> set[str]:
    """Alle festen Texte, die dieser Ausdruck annehmen kann; Namen wie ``K2.FREMD`` aufgelöst."""
    if isinstance(k, ast.Constant):
        return {k.value} if isinstance(k.value, str) else set()
    if isinstance(k, ast.IfExp):
        return _strings(k.body, modul) | _strings(k.orelse, modul)
    if isinstance(k, ast.BoolOp):
        return set().union(*(_strings(w, modul) for w in k.values))
    if isinstance(k, (ast.List, ast.Tuple)):
        return set().union(*(_strings(w, modul) for w in k.elts))
    if isinstance(k, ast.Starred):
        return _strings(k.value, modul)
    try:
        w = eval(compile(ast.Expression(k), "", "eval"), vars(modul)) if isinstance(k, (ast.Name, ast.Attribute)) else None
    except (NameError, AttributeError):
        return set()  # eine Variable im Ablauf
    return {w} if isinstance(w, str) else set()


def _name(k: ast.AST) -> str:
    return k.attr if isinstance(k, ast.Attribute) else k.id if isinstance(k, ast.Name) else ""


def _genannt(modul: types.ModuleType, funktionen: str = "") -> tuple[set[str], set[str]]:
    """→ (Gründe für „nicht gestartet“ und „abgebrochen“, alle übrigen Codes: Urteil, Grund, Befund, Rückfall, Vermerk)."""
    baum = ast.parse((_ORDNER / f"{modul.__name__.rpartition('.')[2]}.py").read_text(encoding="utf-8"))
    ende: set[str] = set()
    sonst: set[str] = set()
    for f in ast.walk(baum):
        if not isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) or not re.search(funktionen, f.name):
            continue
        prueft = f.name in ("vorbedingungen", "async_starten", "_starten", "_besetzt", "grenzen_vorbedingungen",
                            "async_grenzen_zurueck", "_grenzen_zurueck")
        for k in ast.walk(f):
            if isinstance(k, ast.Call) and _name(k.func) in ("Abbruch", "_Abbruch", "_aufhoeren", "async_abbrechen"):
                ende |= _strings(k.args[0], modul) if k.args else set()
            elif prueft and isinstance(k, ast.Call) and _name(k.func) == "append":
                ende |= _strings(k.args[0], modul)
            elif prueft and isinstance(k, (ast.Assign, ast.Return)) and isinstance(k.value, ast.List):
                ende |= _strings(k.value, modul)
            elif isinstance(k, ast.Call) and _name(k.func) == "_eintrag":
                sonst |= set().union(*(_strings(a, modul) for a in k.args[1:]))
            elif isinstance(k, ast.Tuple) and {_name(e) for e in k.elts} & URTEILE:
                sonst |= _strings(k, modul)
            elif isinstance(k, ast.Return) and k.value is not None:
                sonst |= _strings(k.value, modul)
            elif isinstance(k, ast.Dict):
                for s, w in zip(k.keys, k.values):
                    if isinstance(s, ast.Constant) and s.value in FELDER:
                        sonst |= _strings(w, modul)
            elif isinstance(k, ast.Assign):
                z = k.targets[0]
                if _name(z) in FELDER or (isinstance(z, ast.Subscript) and _strings(z.slice, modul) & FELDER):
                    sonst |= _strings(k.value, modul)
    return {c for c in ende if CODE.match(c)}, {c for c in sonst if CODE.match(c)}


@nur_neu
class JederCodeHatEinenText(unittest.TestCase):
    """Neue Gründe aus den Kernen kommen auch in Knopf, Sensor und Logbuch an."""

    def pruefen(self, klasse, teil: int, codes: set[str], satz: bool = False) -> None:
        gt = object.__new__(klasse)  # nur ``text``; der Rest bräuchte Home Assistant
        gt.teil = 3 - teil  # der Knopf nennt den Teil, der zuletzt lief, kann ein anderer sein
        for code in sorted(codes - set(gt.WARTEN)):  # nur mit Uhrzeit: test_geraetetest_rueckweg
            de, en = gt.text(code, True, teil), gt.text(code, False, teil)
            with self.subTest(code, teil=teil, hersteller=klasse.__name__):
                self.assertNotEqual(de, en)  # ohne Text käme zweimal der Code
                if satz:
                    self.assertRegex(de, r": \S+ .*\w")
                    self.assertRegex(en, r": \S+ .*\w")

    def test_kostal(self):
        kern1, urteile1 = _genannt(KG)
        urteile1 -= set(GK.Geraetetest.NACHGESEHEN)  # ganze Sätze im Ablauf: ``test_nachgesehen``
        kern2, urteile2 = _genannt(K2)
        ablauf, _ = _genannt(GK)
        teil2, _ = _genannt(G2, "(?i)^(_?kostal|_last)")
        self.assertLessEqual({"grenzen_klein", "unter_minimum", "offen_unbekannt", "grenzen_stehen"}, kern1)
        self.assertLessEqual({"wartezeit_zu_kurz", "schritt_zu_kurz"}, kern2)
        self.assertLessEqual({"schreiben_abgelehnt", "zurueckgelesen", "neuladen"}, ablauf)
        self.assertLessEqual({"last_klein", "fremder_sollwert"}, teil2)
        self.assertLessEqual({"fremder_sollwert", "sollwert_wacht_auf", "haelt_noch"}, urteile2)
        for teil in (1, 2):
            von_beiden = kern1 | (ablauf - {"leistung_zu_hoch"} if teil == 1 else ablauf) | {"knopf", "zuruecksetzen"}
            self.pruefen(GK.Geraetetest, teil, von_beiden, satz=True)
        self.pruefen(GK.Geraetetest, 1, urteile1)
        self.pruefen(GK.Geraetetest, 2, urteile2)
        self.pruefen(GK.Geraetetest, 2, kern2 | teil2, satz=True)

    def test_sma(self):
        kern1, urteile1 = _genannt(SG)
        kern2, urteile2 = _genannt(S2)
        ablauf, _ = _genannt(GS)
        teil2, _ = _genannt(G2, "(?i)^(_?sma|_last)")
        gemeinsam = _genannt(GK, "^(async_(starten|stop)|_besetzt)$")[0]  # ``MitSpeicher``
        self.assertLessEqual({"schritt_zu_kurz", "offen_sperrt"}, kern2)
        self.assertLessEqual({"offen_null", "offen_klein"}, urteile1)
        self.assertLessEqual({"mehr_folgte_nicht", "kein_bezug", "ohne_ac", "zu_wenig_messungen"}, urteile2)
        self.assertEqual(gemeinsam, {"laeuft_schon", "neuladen", "wird_gesteuert"})
        for teil in (1, 2):
            self.pruefen(GS.GeraetetestSma, teil, kern1 | ablauf | gemeinsam | {"knopf", "zuruecksetzen"}, satz=True)
        self.pruefen(GS.GeraetetestSma, 1, urteile1)
        self.pruefen(GS.GeraetetestSma, 2, urteile2)
        self.pruefen(GS.GeraetetestSma, 2, kern2 | teil2 | {"offen_null", "offen_klein"}, satz=True)

    def test_nachgesehen(self):
        self.assertEqual(set(GK.Geraetetest.NACHGESEHEN), {KG.STEHEN, KG.KLEIN, KG.NICHT_EXTERN, KG.NICHT_LESBAR})
        for code, (de, en) in GK.Geraetetest.NACHGESEHEN.items():
            with self.subTest(code):
                self.assertRegex(de, NACHGESEHEN)
                self.assertRegex(en, NACHGESEHEN)
                self.assertEqual("{laden_w}" in de, "{laden_w}" in en)

    def test_kein_text_im_kern_den_niemand_zeigt(self):
        """Die Gründe aus ``WARTEN`` nennen die Uhrzeit, das kann nur der Ablauf. Ein zweiter Text im Kern liefe davon weg.
        Und was Teil 2 wortgleich sagt wie Teil 1, steht nur dort."""
        for kern in (KG, K2, SG, S2):
            self.assertEqual(set(GK.MitSpeicher.WARTEN) & set(kern.TEXTE), set(), kern.__name__)
        for teil1, teil2 in ((KG, K2), (SG, S2)):
            self.assertEqual([c for c in teil2.TEXTE if teil2.TEXTE[c] == teil1.TEXTE.get(c)], [], teil2.__name__)

    def test_jede_luecke_im_rahmen_hat_einen_namen(self):
        self.assertEqual(set(GK.MitSpeicher.FEHLT), set(TE.Rahmen("kostal", None, None, None).fehlt()))


@nur_neu
class Grenzen(unittest.TestCase):
    def test_grenzen_klein_sagt_ab_wann(self):
        for kern in (KG, K2):
            self.assertIn("bei 500 W oder darunter", kern.text("grenzen_klein"))
            self.assertIn("at or below 500 W", kern.text("grenzen_klein", False))

    def test_offen_widerspricht_dem_logbuch_nicht(self):
        """Ob Abwarten genügt oder nur Zurückstellen von Hand hilft, hängt daran, was gemessen ist: Das sagt der Satz am Ende
        des Logbucheintrags (``MitSpeicher.BLEIBT``), nicht der Grund."""
        for code in ("offen_null", "offen_klein"):
            self.assertNotIn("Rückfallzeit", S2.text(code))
            self.assertNotIn("fallback time", S2.text(code, False))


@nur_neu
class Dialog(unittest.TestCase):
    """Die Hilfe im Dialog nennt, was die Knöpfe verlangen."""

    def texte(self, datei: str) -> dict:
        return json.loads((_ORDNER / datei).read_text(encoding="utf-8"))["options"]["step"]

    def test_mindestzeiten(self):
        for datei, teil2 in (("strings.json", "part 2"), ("translations/en.json", "part 2"),
                             ("translations/de.json", "Teil 2")):
            for schritt, feld, kleinste in (("kostal_geraetetest", "kt_wartezeit", K2.WARTEZEIT_MIN_S),
                                            ("kostal_geraetetest", "kt_schritt", K2.SCHRITT_MIN_S),
                                            ("sma_geraetetest", "smt_schritt", S2.SCHRITT_MIN_S)):
                with self.subTest(datei, feld=feld):
                    hilfe = self.texte(datei)[schritt]["data_description"][feld]
                    self.assertRegex(hilfe, rf"(?i){teil2}[^.]*(mindestens|at least) {kleinste}\b")

    def test_kurze_schritte(self):
        """Unter ``WIDERLEGT_S`` je Schritt gilt aus Teil 1 vieles als nicht prüfbar: Das steht beim Feld."""
        for datei, satz in (("strings.json", "Below {} s"), ("translations/en.json", "Below {} s"),
                            ("translations/de.json", "Unter {} s")):
            for schritt, feld in (("kostal_geraetetest", "kt_schritt"), ("sma_geraetetest", "smt_schritt")):
                with self.subTest(datei, feld=feld):
                    self.assertIn(satz.format(KG.WIDERLEGT_S), self.texte(datei)[schritt]["data_description"][feld])

    def test_hoechstdauer(self):
        """Mit den Vorgaben, alle Schritte bis zum Schluss: beim Kostal samt dem Warten nach dem letzten Schritt und dem
        längeren Warten nach dem Loslassen und der Rückgabe, beim SMA samt „Automatik offen“ nach jedem Schritt, in dem er nicht von selbst zurückfiel."""
        k = K2.Ablauf({"lade_max_w": 5000.0, "entlade_max_w": 5000.0, "min_soc": 10.0}, 1500.0,
                      schritt_s=KG.SCHRITT_S, wartezeit_s=180, hoch=True)
        s = S2.Ablauf(1500.0, schritt_s=SG.SCHRITT_S, rueckfall_s=SG.RUECKFALL_S, hoch=True, entladen=True)
        kostal_s = KG.VORLAUF_S + sum(k._plan(n).dauer_s for n in K2.SCHRITTE) + 180 + KG.NACHLAUF_S
        kostal_s += 2 * K2.LAENGER_S
        sma_s = SG.VORLAUF_S + sum(x.dauer_s + x.still_s + (S2.DANACH_S if x.still_s else 0)
                                   for x in map(s._plan, S2.SCHRITTE))
        for datei, vorlage in (("strings.json", r"Part 2.*at most about (\d+) minutes"),
                               ("translations/en.json", r"Part 2.*at most about (\d+) minutes"),
                               ("translations/de.json", r"Teil 2.*höchstens rund (\d+) Minuten")):
            for schritt, dauer_s in (("kostal_geraetetest", kostal_s), ("sma_geraetetest", sma_s)):
                with self.subTest(datei, schritt=schritt):
                    kopf = "**Teil 2**" if "de" in datei else "**Part 2**"
                    absatz = kopf + self.texte(datei)[schritt]["description"].rpartition(kopf)[2]
                    minuten = int(re.search(vorlage, absatz).group(1))
                    self.assertTrue(dauer_s <= 60 * minuten <= dauer_s + 90, (minuten, dauer_s / 60))

    def test_beide_sprachen_haben_dieselben_felder(self):
        de, en = self.texte("translations/de.json"), self.texte("translations/en.json")
        for schritt in ("kostal_geraetetest", "sma_geraetetest"):
            self.assertEqual(self.texte("strings.json")[schritt], en[schritt])
            for teil in ("data", "data_description"):
                self.assertEqual(set(de[schritt][teil]), set(en[schritt][teil]))


if __name__ == "__main__":
    unittest.main()
