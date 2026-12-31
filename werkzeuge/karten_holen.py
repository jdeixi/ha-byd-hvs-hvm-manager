#!/usr/bin/env python3
"""Karten in die Integration holen (Z-006): python3 werkzeuge/karten_holen.py [<commit>] [--pruefen]

Quelle ist das Karten-Paket aus 1.x („eine Quelle“, Entscheidung E2), und zwar ein fester Commit, nie der Arbeitsbaum
(dort kann Unfertiges liegen). Geholt wird der fertige Inhalt von ``dist/`` – den baut 1.x aus ``cards/``.

Schreibt nach ``custom_components/byd_hvs_manager/frontend/``:
- alle ``*.js`` aus ``dist/`` des Commits, unverändert – bis auf eine Zeile im Lader: ``globalThis.HA_BYD_LOGGER = { paket:
  "1.x", … }`` (ab 1.x v1.49.0, B-089). Sonst stünde in „Akku-Info“ die Paketversion von 1.x, und die Prüfung „alte
  Fassung im Browser“ verglich Nummern von 1.x. An ihrer Stelle fängt der Lader von 2.0 die Meldung ab: Lädt der Browser
  den Lader von 1.x zusätzlich als Ressource (so bei allen 1.x-Nutzern), bleibt sie ohne Wirkung und ohne Fehler und
  wird nur gemerkt (``globalThis.FBM_LADER_1X``, für die Meldung „Karten doppelt geladen“, Z-007). Die Karte zeigt dann
  keine Paketzeile und prüft nicht (so wie bei einzeln eingebundenen Karten); in 2.0 ändert sich die Adresse des Laders
  ohnehin mit jedem Inhalt (``?v=`` Stempel), und die Version von 2.0 steht auf der Seite der Integration;
- neuer Name (Z-067): Die Karten aus 1.x kennen 2.0 ab v1.62.3 (B-145) unter beiden Namen (``byd_hvs_manager`` und
  ``fronius_battery_manager``) und beide ID-Präfixe. Ältere Commits holt das Werkzeug nicht mehr (Abbruch);
- die eigenen Dateien von 2.0 aus ``karten/`` (Z-057, PV-Energiefluss), unverändert bis auf den Baustein „Ladestand“ in
  „PV-Energiefluss“: der kommt aus der Akku-Steuerung des Commits und wird auch in ``karten/`` nachgezogen (Z-109). Der Lader bekommt dafür je Datei eine
  Zeile hinter die der 1.x-Karten; ``?v=`` ist dort die Prüfsumme des Inhalts;
- darunter die Ansicht „Neo 3“ (Z-137, ``pv-auswertung-neo3-card.js``). Sie rechnet und schaltet nicht selbst, sondern liest
  private Teile der Karten aus 1.x und von ``pv-ertrag-card``. Nach jedem Holen darum ``node tests/neo3_schnittstelle_test.mjs``
  und ``node tests/neo3_zeichnen_test.mjs`` laufen lassen: Fehlt einer davon im neuen Commit oder findet „Neo 3“ damit nicht mehr, was
  es sucht, wird der Test rot. Die Liste steht in ``tests/neo3_schnittstelle.json``.
  Kommt ein Name aus ``karten/`` auch in ``dist/`` von 1.x vor, bricht das Werkzeug ab und sagt, was zu tun ist;
- ``stand.json``: Commit, Paketversion, Liste mit Prüfsummen und ein kurzer Stempel für ``?v=`` (ändert sich mit
  jedem Inhalt, auch wenn die Version der Integration gleich bleibt).

Bricht ab, wenn eine Karte ein Uhrzeit- oder Datumsfeld des Browsers enthält (``<input … type="time|date|datetime-local">``,
Absturz der Home-Assistant-App am Mac, 1.x B-158 Teil 1 und 2). Geprüft wird nur das ``<input``-Element: Die Ersatz-Elemente
der Karten (``<aks-zeit>``, ``<aks-datum mode="datetime-local">``, ``<az-datum>``) tragen die Namen absichtlich als ``mode``.

``--pruefen``: nichts schreiben, nur sagen, ob ``frontend/`` zum Commit passt (Rückgabe 1, wenn nicht).
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
EIGENE = REPO / "karten"  # eigene Karten von 2.0 (hier bearbeiten, nie in frontend/)
EIGENE_REIHE = (  # Reihenfolge im Lader; das Dashboard zuletzt, es fragt die Karten davor nach ihren Daten
    "pv-energiefluss-card.js",
    "haus-verbraucher-card.js",
    "haus-grundlast-card.js",
    "pv-ertrag-card.js",
    "pv-auswertung-neo3-card.js",  # hinter allen Karten, auf die sie aufsetzt (1.x und pv-ertrag-card)
    "dashboard-energiefluss.js",
)
# Gibt es auch im Paket von 1.x, dort aber oft in einer älteren Fassung: Hier gilt die Datei aus karten/, die aus 1.x und ihre Zeile im
# Lader fallen weg (sonst liefen zwei Fassungen, und die zuerst geladene gewänne). Bearbeitet wird Neo 3 nur an einer Stelle.
EIGENE_STATT_1X = frozenset({"pv-auswertung-neo3-card.js"})
ZIEL = REPO / "custom_components" / "byd_hvs_manager" / "frontend"
QUELLE = REPO.parent / "ha-byd-hvs-hvm-logger"  # 1.x-Karten-Paket (nur lesen)
# 1.80.2 = 91ca991 vom 31.12.2026: Akku-Steuerung 0.65.0, Akku-Zellen 0.58.1, Reiter 0.3.2,
# Akku-Bilanz 0.6.8, PV-Statistik 0.8.7, MPPT-Heatmap 0.8.10, Sonnen-Vorschau 0.4.5, PV-Auswertung 0.13.5. Davor v1.80.1 = 63e758e, v1.80.0 = fef5116, v1.79.7 = 4d2dc37,
# v1.79.5 = 7ff9eae, v1.79.3 = 9865984, v1.79.1 = a8a933c, v1.79.0 = a2f6ff9, v1.78.1 = ae5f238, v1.78.0 = a4e868f, v1.77.0 = dbfb1bc (Ausgleichs-Halten in ganzen Prozent, Suche), 1.75.1 = 0633b8d und
# v1.73.2 = 7f74b91. Ältere Stände: git log -- werkzeuge/karten_holen.py
STANDARD = "91ca991"
# Tag zum Standard, falls er im 1.x-Repository lokal fehlt (so bei v1.57.0 am 14.12.: nur auf GitHub); leer, solange es keinen gibt
STANDARD_TAG = ""
LADER = "ha-byd-hvs-hvm-logger.js"
_ABFANGEN = """// 2.0 (werkzeuge/karten_holen.py): statt der Meldung der Paketversion von 1.x (globalThis.HA_BYD_LOGGER, B-089).
// Ein zusätzlich geladener Lader von 1.x (ab v1.49.0) meldet sich dort; seine Meldung bleibt ohne Wirkung (keine Nummer
// von 1.x in „Akku-Info“) und ohne Fehler, sie wird nur gemerkt – egal, welcher Lader zuerst läuft.
// Z-007: Die Paketversion (nur die Nummer, nie die Adresse) geht einmal je Seite an die Integration; deren Aufräum-Liste
// nennt dann das Karten-Paket von 1.x. Fehler bleiben still (z. B. Integration entladen).
try {
  let gemeldet = false;
  const melden = (v) => {
    const p = v && typeof v.paket === "string" && /^\\d{1,3}\\.\\d{1,3}\\.\\d{1,3}$/.test(v.paket) ? v.paket : null;
    if (!p || gemeldet) return;
    gemeldet = true;
    const senden = (n) => {
      try {
        const ha = document.querySelector("home-assistant"), h = ha && ha.hass;
        if (h && h.connection && h.callWS) h.callWS({ type: "byd_hvs_manager/karten_1x", paket: p }).catch(() => {});
        else if (n < 60) setTimeout(() => senden(n + 1), 2000);
      } catch (e) { /* still */ }
    };
    setTimeout(() => senden(0), 3000);
  };
  const vorher = Object.getOwnPropertyDescriptor(globalThis, "HA_BYD_LOGGER");
  if (vorher && "value" in vorher && vorher.value) { globalThis.FBM_LADER_1X = vorher.value; melden(vorher.value); }
  Object.defineProperty(globalThis, "HA_BYD_LOGGER", { configurable: false, get: () => undefined, set: (v) => { globalThis.FBM_LADER_1X = v; melden(v); } });
} catch (e) { /* schon von einer anderen Fassung von 2.0 belegt */ }
"""
_MELDUNG = re.compile(r"^// Paket-Version und Adresse dieser Datei[^\n]*\n(?://[^\n]*\n)*globalThis\.HA_BYD_LOGGER = [^\n]*\n?", re.M)


def ohne_paketmeldung(lader: bytes) -> bytes:
    """Die Meldung der Paketversion von 1.x im Lader durch das Abfangen ersetzen (siehe oben). Bricht ab, wenn sie anders
    aussieht."""
    text = lader.decode("utf-8")
    neu, n = _MELDUNG.subn(lambda _m: _ABFANGEN, text)
    if "HA_BYD_LOGGER" in _MELDUNG.sub("", text) or n > 1:
        raise SystemExit("Lader: Meldung HA_BYD_LOGGER hat eine unbekannte Form – karten_holen.py anpassen")
    return neu.encode("utf-8")


def neuer_name(name: str, inhalt: bytes) -> bytes:
    """Z-067: Die Karten müssen den neuen Namen ``byd_hvs_manager`` kennen (1.x ab v1.62.3). Sonst Abbruch."""
    if name.endswith("-card.js") and b"fronius_battery_manager" in inhalt and b"byd_hvs_manager" not in inhalt:
        raise SystemExit(f"{name}: kennt 2.0 nur unter dem alten Namen – Karten ab 1.x v1.62.3 holen")
    return inhalt


def eigene() -> dict[str, bytes]:
    """Die eigenen Karten aus ``karten/``. Bricht ab, wenn dort etwas liegt, das der Lader nicht kennt."""
    da = {p.name: p.read_bytes() for p in sorted(EIGENE.glob("*.js"))}
    if set(da) != set(EIGENE_REIHE):
        raise SystemExit(f"karten/ und EIGENE_REIHE passen nicht zusammen: {sorted(set(da) ^ set(EIGENE_REIHE))}")
    return {n: da[n] for n in EIGENE_REIHE}


BAUSTEIN = re.compile(rb"// >>> byd-ladestand\b.*?// <<< byd-ladestand\b", re.S)


def mit_baustein(dazu: dict[str, bytes], steuerung: bytes) -> dict[str, bytes]:
    """Z-109: Die Karte „PV-Energiefluss“ zeigt den Ladestand nach derselben Regel wie die Akku-Karten daneben. Der Baustein
    dafür (1.x B-167, ``cards/byd-sensoren/ladestand.js``) kommt aus der Akku-Steuerung desselben Commits."""
    name = "pv-energiefluss-card.js"
    neu, alt = BAUSTEIN.findall(steuerung), BAUSTEIN.findall(dazu[name])
    if len(neu) != 1 or len(alt) != 1 or neu[0].count(b"(AKS_BYD)") != 1:
        raise SystemExit(f"Baustein byd-ladestand: {len(neu)}× in der Akku-Steuerung, {len(alt)}× in {name} – Karten ab "
                         "1.x B-167 holen oder karten_holen.py anpassen")
    return {**dazu, name: dazu[name].replace(alt[0], neu[0].replace(b"AKS_", b"EFN_"))}


def ohne_eigene(lader: bytes) -> bytes:
    """Die Import-Zeilen der Karten entfernen, die hier aus ``karten/`` kommen (EIGENE_STATT_1X)."""
    zeilen = lader.decode("utf-8").split("\n")
    return "\n".join(z for z in zeilen if not any(z.startswith(f'import "./{n}') for n in EIGENE_STATT_1X)).encode("utf-8")


def mit_eigenen(lader: bytes, dateien: dict[str, bytes]) -> bytes:
    """Je eigener Datei eine Import-Zeile hinter die letzte der 1.x-Karten."""
    zeilen = lader.decode("utf-8").split("\n")
    letzte = max((i for i, z in enumerate(zeilen) if z.startswith('import "./')), default=-1)
    if letzte < 0:
        raise SystemExit("Lader: keine Import-Zeilen gefunden – karten_holen.py anpassen")
    neu = ["// 2.0: eigene Karten aus karten/ (werkzeuge/karten_holen.py)"]
    neu += [f'import "./{n}?v={hashlib.sha256(b).hexdigest()[:10]}";' for n, b in dateien.items()]
    return "\n".join(zeilen[: letzte + 1] + neu + zeilen[letzte + 1 :]).encode("utf-8")


BROWSER_FELD = re.compile(rb"""<input\b[^>]*\btype\s*=\s*["']?(?:time|date|datetime-local)\b""", re.I)


def browser_feld(inhalt: bytes) -> bool:
    """Enthält die Datei ein ``<input>`` mit Typ time, date oder datetime-local? (Nicht ``mode="…"`` der Ersatz-Elemente.)"""
    return bool(BROWSER_FELD.search(inhalt))


def git(*args: str) -> bytes:
    return subprocess.run(["git", "-C", str(QUELLE), *args], check=True, capture_output=True).stdout


def holen(commit: str) -> dict[str, bytes]:
    voll = git("rev-parse", "--verify", f"{commit}^{{commit}}").decode().strip()
    namen = [n for n in git("ls-tree", "--name-only", voll, "dist/").decode().split() if n.endswith(".js")]
    if not namen:
        raise SystemExit(f"{commit}: keine Karten in dist/")
    dateien = {Path(n).name: neuer_name(Path(n).name, git("show", f"{voll}:{n}")) for n in namen}
    version = ""
    if LADER in dateien:
        m = re.search(r'^globalThis\.HA_BYD_LOGGER = \{ paket: "(\d+\.\d+\.\d+)"', dateien[LADER].decode("utf-8"), re.M)
        version = m.group(1) if m else ""
        dateien[LADER] = ohne_paketmeldung(dateien[LADER])
    for name in EIGENE_STATT_1X:
        dateien.pop(name, None)
    dazu = mit_baustein(eigene(), dateien["akku-steuerung-card.js"])
    if doppelt := set(dazu) & set(dateien):
        raise SystemExit(f"Name auch in 1.x vergeben: {sorted(doppelt)}. Diese Karte kommt jetzt aus 1.x: beide Fassungen vergleichen, dann die "
                         "Datei aus karten/ löschen und die Zeile aus EIGENE_REIHE nehmen (oder die eigene Karte umbenennen, wenn es eine andere ist)")
    # Uhrzeit- und Datumsfelder des Browsers lassen die Home-Assistant-App am Mac abstürzen (WebKit öffnet dort einen Picker,
    # den die Mac-Darstellung nicht kann; 1.x B-158 Teil 1 und 2). Wie tools/paket_bauen.py in 1.x: so ein Feld darf nicht
    # wiederkommen.
    if zeit := sorted(n for n, b in {**dateien, **dazu}.items() if browser_feld(b)):
        raise SystemExit(f'{commit}: Uhrzeit-/Datumsfeld (<input type="time|date|datetime-local">) in {zeit} – stürzt die '
                         'Home-Assistant-App am Mac ab (1.x B-158)')
    if LADER in dateien:
        dateien[LADER] = mit_eigenen(ohne_eigene(dateien[LADER]), dazu)
    dateien.update(dazu)
    paket = json.loads(git("show", f"{voll}:hacs.json") or b"{}").get("name", "")
    try:  # Paketversion steht im Tag, falls es einen gibt
        tag = git("describe", "--tags", "--exact-match", voll).decode().strip()
    except subprocess.CalledProcessError:
        tag = STANDARD_TAG if voll.startswith(git("rev-parse", STANDARD).decode().strip()) else ""
    dateien["stand.json"] = stand(voll, tag, paket, version, dateien)
    return dateien


def stand(commit: str, tag: str, paket: str, version: str, dateien: dict[str, bytes]) -> bytes:
    """``version``: Paketversion von 1.x aus dem Lader (ab v1.49.0, sonst leer) – die Aufräum-Liste vergleicht damit."""
    summen = {n: hashlib.sha256(b).hexdigest()[:16] for n, b in sorted(dateien.items())}
    stempel = hashlib.sha256("".join(f"{n}:{s};" for n, s in summen.items()).encode()).hexdigest()[:10]
    return (json.dumps({"commit": commit, "tag": tag, "paket": paket, "version": version, "stempel": stempel,
                        "dateien": summen}, indent=1, ensure_ascii=False) + "\n").encode()


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    commit = args[0] if args else STANDARD
    soll = holen(commit)
    ist = {p.name: p.read_bytes() for p in ZIEL.glob("*")} if ZIEL.is_dir() else {}
    dazu = eigene()
    if "--pruefen" in sys.argv:
        gleich = ist == soll and all(soll[n] == b for n, b in dazu.items())
        print("frontend/ passt zu", commit if gleich else f"{commit}: NEIN ({sorted(set(ist) ^ set(soll)) or 'Inhalt anders'})")
        return 0 if gleich else 1
    ZIEL.mkdir(parents=True, exist_ok=True)
    for name in set(ist) - set(soll):
        (ZIEL / name).unlink()
    for name, inhalt in soll.items():
        (ZIEL / name).write_bytes(inhalt)
        if dazu.get(name, inhalt) != inhalt:  # nur der Baustein aus 1.x (mit_baustein)
            (EIGENE / name).write_bytes(inhalt)
    s = json.loads(soll["stand.json"])
    groesse = sum(len(b) for n, b in soll.items() if n.endswith(".js"))
    print(f"{len(soll) - 1} Dateien aus {s['commit'][:7]} {s['tag']} ({groesse / 1e6:.2f} MB), Stempel {s['stempel']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
