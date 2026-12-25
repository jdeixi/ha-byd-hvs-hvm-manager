"""Aufräum-Liste (Z-038): Urteil Zelle für Zelle und der Text – ohne Home Assistant.

  python3 dev/test_aufraeumen_tabelle.py
"""
import importlib
from pathlib import Path
import sys
import types

P = Path(__file__).resolve().parents[1] / "custom_components" / "byd_hvs_manager" / "aufraeumen.py"
sys.modules["fbm"] = types.ModuleType("fbm")  # die Integration ohne ihr __init__ (das Home Assistant braucht)
sys.modules["fbm"].__path__ = [str(P.parent)]
A = importlib.import_module("fbm.aufraeumen")

ok = fehler = 0


def check(name, cond, info=""):
    global ok, fehler
    ok, fehler = (ok + 1, fehler) if cond else (ok, fehler + 1)
    print(f"{'✓' if cond else '✗'} {name}" + (f"  ({info})" if info != "" else ""))


# ---- Urteil: jede Zelle ----
erwartet = {
    # (blueprint, zustand, stufe, eingaben): urteil
}
for stufe in ("aus", "beobachten", "aktiv"):
    for eing in A.EINGABEN:
        erwartet[(True, "on", stufe, eing)] = A.AUSSCHALTEN if stufe == "aktiv" else A.NOETIG
        for zustand in ("off", "unavailable", "unknown"):
            erwartet[(True, zustand, stufe, eing)] = eing
        for zustand in ("on", "off", "unavailable"):
            erwartet[(False, zustand, stufe, eing)] = A.HAND
for (bp, zustand, stufe, eing), soll in erwartet.items():
    ist = A.urteil(stufe, A.Alte("automation.x", "X", zustand, bp, eing))
    check(f"Urteil Blueprint={bp} {zustand} Stufe {stufe} Eingaben={eing} → {soll}", ist == soll, ist)
check("„kann weg“ nie ohne Blueprint", all(s != A.WEG for (bp, *_), s in erwartet.items() if not bp))
check("„kann weg“ nie, wenn an", all(s != A.WEG for (bp, z, *_), s in erwartet.items() if z == "on"))
check("„kann weg“ nur, wenn nichts verloren geht", all(e == A.WEG for (*_, e), s in erwartet.items() if s == A.WEG))
check("unbekannte Angabe → „nicht lesbar“, nie „kann weg“", A.urteil("aus", A.Alte("automation.x", "X", "off", True, "?")) == A.UNLESBAR)
check("ohne Angabe → „nicht lesbar“", A.urteil("aus", A.Alte("automation.x", "X", "off", True)) == A.UNLESBAR)

# ---- Text ----
F = [
    A.Funktion("steuerung", "aktiv", (A.Alte("automation.akku_steuerung", "Akku-Steuerung", "on", True),)),
    A.Funktion("vollladen", "aus", (A.Alte("automation.voll", "Voll `x` *fett*\n[a](b)", "off", True, A.SPEICHERN),)),
    A.Funktion("lade_bremse", "beobachten", None),
    A.Funktion("zeitplan", "aus", ()),
    A.Funktion("netzziel", "aus", (A.Alte("automation.n1", "N1", "off", True, A.MEHRERE), A.Alte("automation.n2", "N2", "off", True, A.MEHRERE))),
    A.Funktion("sanft", "aus", (A.Alte("automation.s", "S", "unavailable", True, A.UNLESBAR),)),
    A.Funktion("winter", "aus", (A.Alte("automation.w", "W", "off", True, A.ANDERS),)),
    A.Funktion("reserve", "aus", (A.Alte("automation.r", "R", "off", True, A.WEG),)),
    A.Funktion("zeitplan", "aus", (A.Alte("automation.z1", "Z1", "off", True, A.FREMD, ("number.x",)),)),
    A.Funktion("knoepfe", "aus", (A.Alte("automation.k", "K", "off", True, A.FREMD, ("a.a", "b.b", "c.c", "d.d")),)),
]
D = [A.Datei("x/fronius_akku_steuerung.yaml", 1), A.Datei("x/fronius_akku_zeitplan.yaml", 0)]
de = A.text(F, D, "de")
print(de)
check("Text: nichts wird geändert", de.startswith("Nur eine Übersicht – hier wird nichts geändert."))
check("Text: Steuerung ausschalten", "- Akku-Steuerung (`automation.akku_steuerung`) – an – ausschalten: solange sie an ist" in de)
check("Text: Vollladen erst speichern, mit Dialogname", "– aus – erst den Dialog „Vollladen“ einmal speichern" in de)
check("Text: Name als Klartext, Markdown entwertet, eine Zeile", "- Voll \\`x\\` \\*fett\\* \\[a\\](b) (`automation.voll`)" in de, de.split("\n")[5] if len(de.split("\n")) > 5 else de)
check("Text: nicht prüfbar", "**Lade-Bremse** (2.0: Nur beobachten)\n- nicht prüfbar – lieber nichts löschen" in de)
check("Text: Funktion ohne alte Automationen fehlt", "zeitplan" not in de.lower().split("blueprint-dateien")[0])
check("Text: mehrere", "- N1 (`automation.n1`) – aus – mehrere alte Automationen – der Dialog „Netzziel“ übernimmt keine" in de)
check("Text: nicht lesbar", "- S (`automation.s`) – nicht verfügbar – ihre Eingaben sind nicht lesbar – selbst mit dem Dialog „Sanftes Netzladen“" in de)
check("Text: anders", "- W (`automation.w`) – aus – im Dialog „Winter-Schonung“ stehen andere Werte als in ihr – selbst vergleichen" in de)
check("Text: kann weg", "- R (`automation.r`) – aus – kann gelöscht werden" in de)
check("Text: fremde Entität genannt", "- Z1 (`automation.z1`) – aus – sie nennt Entitäten, die in 2.0 nirgends eingetragen sind (`number.x`) – selbst prüfen, dann löschen" in de)
check("Text: höchstens drei, dann …", "(`a.a`, `b.b`, `c.c`, …)" in de and "d.d" not in de)
check("Text: Dateien", "- `x/fronius_akku_steuerung.yaml` – noch von 1 Automation(en) benutzt" in de
      and "- `x/fronius_akku_zeitplan.yaml` – kann gelöscht werden" in de)
check("Text: Helfer bleiben", de.rstrip().endswith("2.0 liest sie."))
en = A.text(F, D, "en")
check("Text EN", "turn off: while it is on, 2.0 only observes" in en and "(2.0: Observe only)" in en
      and "several old automations" in en and "cannot be read" in en and "holds other values" in en
      and "not set anywhere in 2.0 (`number.x`)" in en)
leer = A.text([A.Funktion("steuerung", "aus", ())], [], "de")
check("Text: keine alten Automationen", "Keine alten Automationen von 1.x gefunden." in leer)
check("gleiche Schlüssel DE/EN", set(A.TEXTE["de"]) == set(A.TEXTE["en"]) and set(A.TITEL["de"]) == set(A.TITEL["en"])
      and set(A.DIALOG["de"]) == set(A.DIALOG["en"]))
w = A.text([A.Funktion("zell", "aktiv", (A.Alte("automation.z", "Z", "on", True), A.Alte("automation.h", "H", "off", True, A.WEG)), doppelt=True),
            A.Funktion("ladesperre", "aus", (A.Alte("automation.l", "L", "off", True, A.SPEICHERN),))], [], "de")
check("Warnung an + 2.0 aktiv: „kommt jede Warnung doppelt“", "– an – ausschalten: solange sie an ist, kommt jede Warnung doppelt" in w, w)
check("ohne „doppelt“: „beobachtet 2.0 nur“", "beobachtet 2.0 nur" in A.text(F, D, "de"))
check("Ladesperre: Dialog „Laden & Halten“", "erst den Dialog „Laden & Halten“ einmal speichern" in w and "**Ladesperre** (2.0: Aus)" in w, w)

# ---- Karten-Paket von 1.x im Browser gesehen (Z-007) ----
ohne = A.text(F, D, "de")
check("Karten: ohne Meldung kein Abschnitt (nur positiv)", "Karten-Paket" not in ohne)
k = A.text(F, D, "de", ("1.50.0", "12.12.2026 08:30"), "1.53.0")
check("Karten: Abschnitt mit Fassung, Zeit, Stand der Kopie, Weg zurück",
      "**Karten-Paket von 1.x**\n- Ein Browser hat es zuletzt am 12.12.2026 08:30 zusätzlich geladen (Fassung 1.50.0). "
      "Angezeigt werden die Karten aus 2.0 (Stand 1.53.0). Es kann weg" in k and "zurück zu 1.x brauchst du es wieder" in k, k)
check("Karten: älteres Paket → kein „neuer“", "neuer als die Karten in 2.0" not in k)
check("Karten: vor den Helfern", k.index("Karten-Paket") < k.index("Die Helfer von 1.x"))
n = A.text(F, D, "de", ("1.54.0", "12.12.2026 08:30"), "1.53.0")
check("Karten: neueres Paket → Hinweis", "- Es ist neuer als die Karten in 2.0." in n, n)
check("Karten: 1.53.10 > 1.53.9 (Zahlen, nicht Text)", "neuer als" in A.text([], [], "de", ("1.53.10", "x"), "1.53.9"))
check("Karten: gleiche Fassung → kein „neuer“", "neuer als" not in A.text([], [], "de", ("1.53.0", "x"), "1.53.0"))
u = A.text([], [], "de", ("1.54.0", "x"), None)
check("Karten: Stand der Kopie unbekannt → ohne Klammer, kein „neuer“", "Karten aus 2.0. Es kann weg" in u and "neuer als" not in u, u)
e = A.text([], [], "en", ("1.50.0", "2026-12-12 08:30"), "1.53.0")
check("Karten EN", "**Card package from 1.x**\n- A browser last loaded it in addition on 2026-12-12 08:30 (version 1.50.0). "
      "The cards from 2.0 (as of 1.53.0) are shown." in e, e)
check("Karten: Version mit Backtick entwertet", "`" not in A.text([], [], "de", ("1`2", "x"), None).split("Karten-Paket")[1].split("Helfer")[0])

print(f"\n{ok} bestanden, {fehler} fehlgeschlagen")
sys.exit(1 if fehler else 0)
