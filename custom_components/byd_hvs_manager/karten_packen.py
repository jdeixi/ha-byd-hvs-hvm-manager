"""Karten gepackt ausliefern (Z-090) – reines Python, ohne Home Assistant.

Der Webserver von Home Assistant (aiohttp) liefert zu einer Datei ``x.js`` von selbst ``x.js.gz`` aus, wenn es die gibt
und der Browser „gzip“ annimmt. Ob die ``.gz`` zu ``x.js`` passt, prüft er nicht. Die Karten (rund 3,4 MB, die der Lader
auf jeder Seite holt) gehen so mit etwa 1 MB über die Leitung; die Karten selbst bleiben, wie sie sind.

Die ``.gz`` stehen nicht im Repository. 2.0 legt sie beim Start im eigenen Ordner ``frontend/`` an:

- ``aufraeumen(ordner)`` läuft vor dem Anmelden des Pfads. Jede ``.gz``, die nicht genau ihre ``.js`` enthält, deren
  ``.js`` fehlt oder die kaputt ist, wird gelöscht, dazu liegengebliebene Zwischendateien. Nach einem Update (Marketplace
  oder von Hand kopiert) geht so ab dem Neustart, den das Update ohnehin braucht, keine alte Fassung mehr gepackt raus.
  Bis dahin liefert aiohttp die alte ``.gz`` – passend zum noch laufenden alten Python-Teil.
- ``packen(ordner)`` legt danach die fehlenden an, im Hintergrund. Bis dahin geht die ``.js`` ungepackt raus. Jede
  ``.gz`` entsteht erst als Zwischendatei und wird dann umbenannt, ist also nie halb geschrieben.

Klappt das Schreiben nicht (Ordner schreibgeschützt, Platte voll), bleibt alles ungepackt – wie vor Z-090.
"""

from __future__ import annotations

import gzip
import hashlib
import os
import tempfile
import zlib
from pathlib import Path

ENDUNG = ".gz"
ZWISCHEN = (".packen-", ".tmp")  # Vorsilbe und Endung der Zwischendateien (beginnen mit einem Punkt)
KLEINST = 1024  # kleinere Dateien bleiben ungepackt
STUFE = 9


def kennung(ordner: Path) -> str:
    """Kennung für genau diesen Stand der Dateien: Name, Größe, Änderungs- und Statuszeit jeder ``.js``. Die Statuszeit setzt
    das Dateisystem auch dann neu, wenn beim Kopieren die Änderungszeit erhalten bleibt. Dazu die Statuszeit des Ordners der
    Integration: Wer beim Update oder auf dem Rückweg nur Ordner umbenennt, ändert an den Dateien darin nichts, an ihm schon.
    (Nicht die von ``ordner`` selbst: Dort legt ``packen`` die ``.gz`` an.) OSError geht nach oben."""
    teile = [(p.name, (s := p.stat()).st_size, s.st_mtime_ns, s.st_ctime_ns) for p in _js(ordner)]
    return hashlib.sha256(repr((ordner.parent.stat().st_ctime_ns, teile)).encode()).hexdigest()[:12]


def _js(ordner: Path) -> list[Path]:
    return sorted(p for p in ordner.glob("*.js") if p.is_file())


def _passt(js: Path, gz: Path) -> bool:
    try:
        return gzip.decompress(gz.read_bytes()) == js.read_bytes()
    except (OSError, EOFError, zlib.error, gzip.BadGzipFile):
        return False


def _weg(p: Path) -> bool:
    try:
        p.unlink()
        return True
    except FileNotFoundError:
        return False


def aufraeumen(ordner: Path) -> list[str]:
    """Jede ``.gz``, die nicht genau zu ihrer ``.js`` passt, löschen (auch Zwischendateien). Gibt die Namen zurück.

    Ein Fehler beim Löschen geht als OSError nach oben: Dann darf der Pfad nicht angemeldet werden, sonst ginge eine alte
    Fassung raus (siehe ``karten.async_an``).
    """
    if not ordner.is_dir():
        return []
    weg: list[str] = []
    for p in sorted(ordner.iterdir()):
        n = p.name
        if n.startswith(ZWISCHEN[0]) and n.endswith(ZWISCHEN[1]):
            if _weg(p):
                weg.append(n)
        elif n.endswith(ENDUNG) and p.is_file():
            js = p.with_name(n[: -len(ENDUNG)])
            if not (js.is_file() and _passt(js, p)) and _weg(p):
                weg.append(n)
    return weg


def packen(ordner: Path) -> list[str]:
    """Fehlende ``.gz`` anlegen (nur für ``.js`` ab ``KLEINST`` Bytes, die gepackt kleiner sind). Gibt die Namen zurück.

    Nie halb geschrieben: Zwischendatei im selben Ordner, dann ``os.replace``. Fehler beim Schreiben bleiben still (die
    Datei geht dann ungepackt raus); die Zwischendatei wird entfernt.
    """
    neu: list[str] = []
    for js in _js(ordner):
        gz = js.with_name(js.name + ENDUNG)
        if gz.exists():
            continue
        try:
            daten = js.read_bytes()
        except OSError:
            continue
        if len(daten) < KLEINST:
            continue
        gepackt = gzip.compress(daten, compresslevel=STUFE, mtime=0)
        if len(gepackt) >= len(daten):
            continue
        tmp = None
        try:
            fd, name = tempfile.mkstemp(prefix=ZWISCHEN[0], suffix=ZWISCHEN[1], dir=ordner)
            tmp = Path(name)
            with os.fdopen(fd, "wb") as f:
                f.write(gepackt)
            os.chmod(tmp, 0o644)
            # Die .js kann sich während des Packens geändert haben (Update im laufenden Betrieb): nur passend übernehmen
            if js.read_bytes() != daten:
                continue
            os.replace(tmp, gz)
            tmp = None
            neu.append(gz.name)
        except OSError:
            continue
        finally:
            if tmp is not None:
                _weg(tmp)
    return neu
