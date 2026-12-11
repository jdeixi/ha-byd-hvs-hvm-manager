"""Aufräum-Liste (Z-038): Urteil Zelle für Zelle und der Text – ohne Home Assistant.

  python3 dev/test_aufraeumen_tabelle.py
"""
import importlib.util
from pathlib import Path
import sys

P = Path(__file__).resolve().parents[1] / "custom_components" / "fronius_battery_manager" / "aufraeumen.py"
spec = importlib.util.spec_from_file_location("aufraeumen", P)
A = importlib.util.module_from_spec(spec)
sys.modules["aufraeumen"] = A  # dataclasses sucht das Modul dort
spec.loader.exec_module(A)

ok = fehler = 0


def check(name, cond, info=""):
    global ok, fehler
    ok, fehler = (ok + 1, fehler) if cond else (ok, fehler + 1)
    print(f"{'✓' if cond else '✗'} {name}" + (f"  ({info})" if info != "" else ""))


# ---- Urteil: jede Zelle ----
erwartet = {
    # (blueprint, zustand, stufe, sicher): urteil
}
for stufe in ("aus", "beobachten", "aktiv"):
    for sicher in (True, False):
        erwartet[(True, "on", stufe, sicher)] = A.AUSSCHALTEN if stufe == "aktiv" else A.NOETIG
        for zustand in ("off", "unavailable", "unknown"):
            erwartet[(True, zustand, stufe, sicher)] = A.WEG if sicher else A.SPEICHERN
        for zustand in ("on", "off", "unavailable"):
            erwartet[(False, zustand, stufe, sicher)] = A.HAND
for (bp, zustand, stufe, sicher), soll in erwartet.items():
    ist = A.urteil(stufe, A.Alte("automation.x", "X", zustand, bp), sicher)
    check(f"Urteil Blueprint={bp} {zustand} Stufe {stufe} sicher={sicher} → {soll}", ist == soll, ist)
check("„kann weg“ nie ohne Blueprint", all(s != A.WEG for (bp, *_), s in erwartet.items() if not bp))
check("„kann weg“ nie, wenn an", all(s != A.WEG for (bp, z, *_), s in erwartet.items() if z == "on"))
check("„kann weg“ nie, wenn nicht gesichert", all(s != A.WEG for (*_, si), s in erwartet.items() if not si))

# ---- Text ----
F = [
    A.Funktion("steuerung", "aktiv", True, (A.Alte("automation.akku_steuerung", "Akku-Steuerung", "on", True),)),
    A.Funktion("vollladen", "aus", False, (A.Alte("automation.voll", "Voll `x` *fett*\n[a](b)", "off", True),)),
    A.Funktion("lade_bremse", "beobachten", True, None),
    A.Funktion("zeitplan", "aus", True, ()),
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
check("Text: Dateien", "- `x/fronius_akku_steuerung.yaml` – noch von 1 Automation(en) benutzt" in de
      and "- `x/fronius_akku_zeitplan.yaml` – kann gelöscht werden" in de)
check("Text: Helfer bleiben", de.rstrip().endswith("2.0 liest sie."))
en = A.text(F, D, "en")
check("Text EN", "turn off: while it is on, 2.0 only observes" in en and "(2.0: Observe only)" in en)
leer = A.text([A.Funktion("steuerung", "aus", True, ())], [], "de")
check("Text: keine alten Automationen", "Keine alten Automationen von 1.x gefunden." in leer)
check("gleiche Schlüssel DE/EN", set(A.TEXTE["de"]) == set(A.TEXTE["en"]) and set(A.TITEL["de"]) == set(A.TITEL["en"])
      and set(A.DIALOG["de"]) == set(A.DIALOG["en"]))
w = A.text([A.Funktion("zell", "aktiv", True, (A.Alte("automation.z", "Z", "on", True), A.Alte("automation.h", "H", "off", True)), doppelt=True),
            A.Funktion("ladesperre", "aus", False, (A.Alte("automation.l", "L", "off", True),))], [], "de")
check("Warnung an + 2.0 aktiv: „kommt jede Warnung doppelt“", "– an – ausschalten: solange sie an ist, kommt jede Warnung doppelt" in w, w)
check("ohne „doppelt“: „beobachtet 2.0 nur“", "beobachtet 2.0 nur" in A.text(F, D, "de"))
check("Ladesperre: Dialog „Laden & Halten“", "erst den Dialog „Laden & Halten“ einmal speichern" in w and "**Ladesperre** (2.0: Aus)" in w, w)

print(f"\n{ok} bestanden, {fehler} fehlgeschlagen")
sys.exit(1 if fehler else 0)
