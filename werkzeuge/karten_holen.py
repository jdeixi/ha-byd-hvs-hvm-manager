#!/usr/bin/env python3
"""Karten in die Integration holen (Z-006): python3 werkzeuge/karten_holen.py [<commit>] [--pruefen]

Quelle ist das Karten-Paket aus 1.x („eine Quelle“, Entscheidung E2), und zwar ein fester Commit, nie der Arbeitsbaum
(dort arbeitet der Tab „Entwicklung“). Geholt wird der fertige Inhalt von ``dist/`` – den baut 1.x aus ``cards/``.

Schreibt nach ``custom_components/fronius_battery_manager/frontend/``:
- alle ``*.js`` aus ``dist/`` des Commits, unverändert – bis auf eine Zeile im Lader: ``globalThis.HA_BYD_LOGGER = { paket:
  "1.x", … }`` (ab 1.x v1.49.0, B-089). Sonst stünde in „Akku-Info“ die Paketversion von 1.x, und die Prüfung „alte
  Fassung im Browser“ verglich Nummern von 1.x. An ihrer Stelle fängt der Lader von 2.0 die Meldung ab: Lädt der Browser
  den Lader von 1.x zusätzlich als Ressource (so bei allen 1.x-Nutzern), bleibt sie ohne Wirkung und ohne Fehler und
  wird nur gemerkt (``globalThis.FBM_LADER_1X``, für die Meldung „Karten doppelt geladen“, Z-007). Die Karte zeigt dann
  keine Paketzeile und prüft nicht (so wie bei einzeln eingebundenen Karten); in 2.0 ändert sich die Adresse des Laders
  ohnehin mit jedem Inhalt (``?v=`` Stempel), und die Version von 2.0 steht auf der Seite der Integration;
- die eigenen Dateien von 2.0 aus ``karten/`` (Z-057, PV-Energiefluss), unverändert. Der Lader bekommt dafür je Datei eine
  Zeile hinter die der 1.x-Karten; ``?v=`` ist dort die Prüfsumme des Inhalts;
- in der Akku-Steuerung ein Satz je Sprache (``SATZ``, Z-061): Der Hinweis „Reserve hat nicht gehalten“ fragt in 1.x nach dem
  Sensor „in der Automation“; in 2.0 steht er im Dialog der Integration. In 1.x als B-137 vorgemerkt – ändert sich der Satz
  dort, bricht das Holen ab, und ``SATZ`` kann weg;
- ``stand.json``: Commit, Paketversion, Liste mit Prüfsummen und ein kurzer Stempel für ``?v=`` (ändert sich mit
  jedem Inhalt, auch wenn die Version der Integration gleich bleibt).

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
EIGENE_REIHE = ("pv-energiefluss-card.js", "dashboard-energiefluss.js")  # Reihenfolge im Lader
ZIEL = REPO / "custom_components" / "fronius_battery_manager" / "frontend"
QUELLE = REPO.parent / "ha-byd-hvs-hvm-logger"  # 1.x-Karten-Paket (nur lesen)
STANDARD = "6bd5231"  # v1.62.0, getaggt 16.12.2026 (Akku-Steuerung 0.48.0: „Reserve hat nicht gehalten“, B-136; davor v1.61.6 = 2dcbe66, Akku-Zellen 0.51.2: „Abfrage zu selten“ bei „Rückstand je Modul“, B-134; davor v1.61.5 = fecbf5c, Akku-Steuerung 0.47.5: nur Blueprint-Stände, B-132/B-133; davor v1.61.3 = f48f22c, Akku-Steuerung 0.47.3: nur Blueprint-Stände, B-131; davor v1.61.2 = 84f08ff, Akku-Steuerung 0.47.2: Zeitplan „setzt aus“ auch, solange das Ziel noch dem Vollladen gehört, B-130; davor v1.61.1 = f9a7773, Akku-Steuerung 0.47.1: Hinweis statt flacher Kurve ohne Akku-Zähler, B-129; davor v1.61.0 = b545411, Akku-Steuerung 0.47.0: Fahrplan rechnet Zeitplan und fälliges Vollladen mit, B-127; Akku-Zellen 0.51.1: „lernt, 3/5 Messungen“; davor v1.60.0 = 904bf61, Akku-Zellen 0.51.0: Dauerverlust je Modul, 0.50.0: Tiefstwert/jetzt/Höchstwert einzeln schaltbar; davor v1.58.0 = 9d8fabb, Akku-Steuerung 0.46.0: Helfer aus „ids“ von 2.0, B-072 Teil 2; Akku-Zellen 0.49.0: Kapazität brutto, SOC vor/nach Korrektur, Kachel mit den Zählern der Kapazität, B-123–B-125; davor v1.57.0 = d775dfa, Akku-Steuerung 0.45.0: Sensorsuche B-119, Handbetrieb unter 2.0 über das Feld „handbetrieb“ B-121; Akku-Zellen 0.48.0, Akku-Bilanz 0.6.0 Sensorsuche; davor v1.56.0 = ef3ce93, Akku-Zellen 0.47.0 und Akku-Steuerung 0.44.0: Sensorsuche B-111, Zell-Rangliste B-113, Fenster „Paket“ unter 2.0 B-114, Zyklen B-115, Akkugröße B-116, Kopf-Text B-117, Handbetrieb B-118; davor v1.55.1 = 7be9a60, Akku-Zellen 0.43.1 Kapazitäts-Hinweis B-108; v1.55.0: Knopf „Paket“ in Akku-Zellen 0.43.0 und Akku-Steuerung 0.42.0, B-110; davor v1.54.0 = d9a8878, Akku-Zellen 0.42.0, B-100; v1.53.2 = d4053ce, Werte-Kästchen am Handy beim Wischen, B-106; v1.53.1 = 8f6df87 mit Akku-Steuerung 0.41.1, unter 2.0 keine Einrichtung, B-105; v1.53.0 = 81d1974 mit Abo von 2.0 B-101, Lade-Grenze B-102/B-104, Akku-Zellen 0.41.0; 589553a, 4ca6c53, v1.52.1 = 3ef645f)
# Tag zum Standard, falls er im 1.x-Repository lokal fehlt (so bei v1.57.0 am 14.12.: nur auf GitHub)
STANDARD_TAG = "v1.62.0"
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
        if (h && h.connection && h.callWS) h.callWS({ type: "fronius_battery_manager/karten_1x", paket: p }).catch(() => {});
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


STEUERUNG = "akku-steuerung-card.js"
# res.leak_ask, zweiter Satz: 1.x → 2.0
SATZ = (
    ("Steht in der Automation unter „Ladestand“ der Sensor, mit dem er rechnet?", "Ist als „Ladestand“ der Sensor eingetragen, mit dem er rechnet?"),
    ("Is the “state of charge” sensor in the automation the one it uses?", "Is the sensor entered as “state of charge” the one it uses?"),
    ("Nell'automazione il sensore dello stato di carica è quello usato dall'inverter?", "Il sensore inserito per lo stato di carica è quello usato dall'inverter?"),
    ("Dans l'automatisation, le capteur d'état de charge est-il celui de l'onduleur", "Le capteur d'état de charge indiqué est-il celui de l'onduleur"),
    ("¿El sensor de estado de carga de la automatización es el que usa el inversor?", "¿El sensor de estado de carga indicado es el que usa el inversor?"),
    ("O sensor do estado de carga na automação é o que o inversor usa?", "O sensor do estado de carga indicado é o que o inversor usa?"),
    ("Je v automatizaci zadán snímač stavu nabití, se kterým střídač počítá?", "Je zadán snímač stavu nabití, se kterým střídač počítá?"),
    ("Czy w automatyzacji podano czujnik stanu naładowania, którego używa falownik?", "Czy podano czujnik stanu naładowania, którego używa falownik?"),
    ("Ali je v avtomatizaciji vpisan senzor stanja napolnjenosti, ki ga uporablja razsmernik?", "Ali je vpisan senzor stanja napolnjenosti, ki ga uporablja razsmernik?"),
    ("Je li u automatizaciji upisan senzor stanja napunjenosti koji koristi izmjenjivač?", "Je li upisan senzor stanja napunjenosti koji koristi izmjenjivač?"),
    ("Je v automatizácii zadaný snímač stavu nabitia, s ktorým striedač počíta?", "Je zadaný snímač stavu nabitia, s ktorým striedač počíta?"),
    ("Staat in de automatisering de laadtoestandsensor die de omvormer gebruikt?", "Is de laadtoestandsensor ingevuld die de omvormer gebruikt?"),
)


def ohne_automation(karte: bytes) -> bytes:
    """Den Satz in allen 12 Sprachen ersetzen. Fassungen vor 0.48.0 haben ihn nicht und bleiben, wie sie sind."""
    text = karte.decode("utf-8")
    if '"res.leak_ask"' not in text:
        return karte
    for alt, neu in SATZ:
        if text.count(alt) != 1:
            raise SystemExit(f"{STEUERUNG}: Satz nicht (genau einmal) gefunden – in 1.x geändert (B-137)? SATZ anpassen: {alt}")
        text = text.replace(alt, neu)
    return text.encode("utf-8")


def eigene() -> dict[str, bytes]:
    """Die eigenen Karten aus ``karten/``. Bricht ab, wenn dort etwas liegt, das der Lader nicht kennt."""
    da = {p.name: p.read_bytes() for p in sorted(EIGENE.glob("*.js"))}
    if set(da) != set(EIGENE_REIHE):
        raise SystemExit(f"karten/ und EIGENE_REIHE passen nicht zusammen: {sorted(set(da) ^ set(EIGENE_REIHE))}")
    return {n: da[n] for n in EIGENE_REIHE}


def mit_eigenen(lader: bytes, dateien: dict[str, bytes]) -> bytes:
    """Je eigener Datei eine Import-Zeile hinter die letzte der 1.x-Karten."""
    zeilen = lader.decode("utf-8").split("\n")
    letzte = max((i for i, z in enumerate(zeilen) if z.startswith('import "./')), default=-1)
    if letzte < 0:
        raise SystemExit("Lader: keine Import-Zeilen gefunden – karten_holen.py anpassen")
    neu = ["// 2.0: eigene Karten aus karten/ (werkzeuge/karten_holen.py)"]
    neu += [f'import "./{n}?v={hashlib.sha256(b).hexdigest()[:10]}";' for n, b in dateien.items()]
    return "\n".join(zeilen[: letzte + 1] + neu + zeilen[letzte + 1 :]).encode("utf-8")


def git(*args: str) -> bytes:
    return subprocess.run(["git", "-C", str(QUELLE), *args], check=True, capture_output=True).stdout


def holen(commit: str) -> dict[str, bytes]:
    voll = git("rev-parse", "--verify", f"{commit}^{{commit}}").decode().strip()
    namen = [n for n in git("ls-tree", "--name-only", voll, "dist/").decode().split() if n.endswith(".js")]
    if not namen:
        raise SystemExit(f"{commit}: keine Karten in dist/")
    dateien = {Path(n).name: git("show", f"{voll}:{n}") for n in namen}
    version = ""
    if LADER in dateien:
        m = re.search(r'^globalThis\.HA_BYD_LOGGER = \{ paket: "(\d+\.\d+\.\d+)"', dateien[LADER].decode("utf-8"), re.M)
        version = m.group(1) if m else ""
        dateien[LADER] = ohne_paketmeldung(dateien[LADER])
    if STEUERUNG in dateien:
        dateien[STEUERUNG] = ohne_automation(dateien[STEUERUNG])
    dazu = eigene()
    if doppelt := set(dazu) & set(dateien):
        raise SystemExit(f"Name auch in 1.x vergeben: {sorted(doppelt)}")
    if LADER in dateien:
        dateien[LADER] = mit_eigenen(dateien[LADER], dazu)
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
    if "--pruefen" in sys.argv:
        gleich = ist == soll
        print("frontend/ passt zu", commit if gleich else f"{commit}: NEIN ({sorted(set(ist) ^ set(soll)) or 'Inhalt anders'})")
        return 0 if gleich else 1
    ZIEL.mkdir(parents=True, exist_ok=True)
    for name in set(ist) - set(soll):
        (ZIEL / name).unlink()
    for name, inhalt in soll.items():
        (ZIEL / name).write_bytes(inhalt)
    s = json.loads(soll["stand.json"])
    groesse = sum(len(b) for n, b in soll.items() if n.endswith(".js"))
    print(f"{len(soll) - 1} Dateien aus {s['commit'][:7]} {s['tag']} ({groesse / 1e6:.2f} MB), Stempel {s['stempel']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
