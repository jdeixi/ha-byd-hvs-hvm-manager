"""Stand der Funktionen für die Akku-Steuerungs-Karte (Z-008 Punkt 2 / 1.x B-101 Teil 2) – ohne Home Assistant (testbar).

Die Karte fragt über ``byd_hvs_manager/funktionen`` (befehle.py), welche Funktion 2.0 ausführt. Ohne diese
Antwort meldete sie unter 2.0 „Keine Automation – schaltet nichts“, obwohl 2.0 steuert (B-063 kennt 2.0 nicht).

Form (Format 1, abgestimmt mit „Entwicklung“ am 12.12.)::

    {"v": 1, "geladen": true, "funktionen": {"<Basisname des 1.x-Blueprints>": {
        "an": bool,              # Stufe im Menü von 2.0 ≠ „aus“
        "stufe": "aus" | "beobachten" | "aktiv",   # Menü von 2.0 (Optionen), getrennt vom Stufen-Helfer der Karte
        "wirksam": "aus" | "beobachten" | "aktiv", # was gerade gilt; den Stufen-Helfer rechnet die Karte selbst ein
        "grund": None | "alte_automation" | "nicht_pruefbar" | "nicht_bereit"   # nur wenn wirksam ≠ stufe
                 | "wechselrichter",      # ab 2.0.0b14 (1.x B-153): der Wechselrichter kann das nicht, s. u.
        "alte": [entity_id, …],  # eingeschaltete alte Automationen derselben Funktion (aus dem Blueprint)
                                 # – bei jeder Stufe gefüllt, auch „beobachten“ (dann ist grund None). Die Karte ab 0.55.4
                                 # (1.x B-162) braucht das: nicht leer = „alte Automation steuert“ statt „schaltet nicht“.
        "helfer": [entity_id, …],# Stufen-Helfer, die 2.0 für die Funktion liest (Netzziel: zwei)
        "handbetrieb": entity_id # nur „fronius_akku_steuerung“, ab 2.0.0b7 (Z-048 / 1.x B-118, abgestimmt 14.12.):
                                 # der Helfer „Handbetrieb bis“, den 2.0 liest. Fehlt, solange die Steuerung nicht läuft
                                 # (Stufe aus, nicht bereit) oder 2.0 den Handbetrieb nicht kennt (b6 und früher).
        "steuermodus": entity_id | None,  # diese zwei nur „fronius_akku_steuerung“, ab 2.0.0b26 (Z-118), immer, auch bei
        "skript": entity_id | None,       # Stufe „aus“: der Speicher-Steuermodus und das Skript zum Zurücksetzen aus dem
                                 # Dialog. Damit muss die Karte beides nicht erraten (1.x B-171). None = nichts eingetragen.
        "neuer_versuch": int     # nur „fronius_akku_vollladen“, ab 2.0.0b15 (Z-089 / 1.x B-159, abgestimmt 20.12.):
                                 # „Neuer Versuch“ aus dem Dialog Vollladen, ganze Tage 1–14 – immer, unabhängig von der
                                 # Stufe (Einstellung, kein Zustand). Die Karte nimmt wie der Wächter: Feinwert n, sonst
                                 # dieses Feld, sonst 3.
                                 # Ab Karte 0.55.4 (1.x B-162) nur, wenn „alte“ leer ist: Sonst steuert noch die alte
                                 # Automation, und es zählen deren Tage (Feinwert n, sonst 3).
        "pruefzeit": "HH:MM"     # nur „fronius_akku_vollladen“, ab 2.0.0b18 (Z-115 / 1.x B-157, abgestimmt 22.12.):
                                 # Prüfzeit aus dem Dialog Vollladen – immer, unabhängig von der Stufe. Die Karte (ab
                                 # 0.57.0) nimmt wie der Wächter: Feinwert u, sonst dieses Feld, sonst 01:00 – auch das
                                 # nur, wenn „alte“ leer ist, und nur bei Administratoren (Abo).
        "nur_erinnern": bool,    # nur „fronius_akku_vollladen“, ab 2.0.0b27 (Z-235), immer: Auch bei „Aktiv“ kommt nur die
                                 # Erinnerung, geladen wird nicht (Kostal, SMA oder Sungrow ohne Vollladen am Wechselrichter,
                                 # Z-132). Unabhängig von der Stufe: Bei „aus“ das, was bei „Aktiv“ gälte (Z-242). Kostal und
                                 # SMA: Ab dem gespeicherten ersten Lauf false, und auch, solange der erste Lauf lädt. Jeder
                                 # Wechsel kommt über das Abo.
        "kann": [str, …],        # nur „fronius_akku_ausgleich“, ab 2.0.0b21 (Z-158 / 1.x B-213, abgestimmt 25.12.), immer:
                                 # „werte“ = 2.0 liest input_text.akku_ausgleich_werte, „suche“ = 2.0 kann das Ziel selbst
                                 # suchen (liest dort a und input_text.akku_ausgleich_gelernt). Fehlt das Feld (bis b20),
                                 # bietet die Karte beides nur mit einer 1.x-Automation an.
                                 # Ab 2.0.0b22 auch „fronius_akku_laden_halten“ (Z-150 / 1.x B-206): „halten_e“ = 2.0 versteht den
                                 # Schlüssel „e“ in den Feineinstellungen (Entladesperre nur für einen Lauf). Ohne ihn fragt die
                                 # Karte nicht, ob sie über der höchsten Notstromreserve halten soll.
        "suche": bool,           # nur „fronius_akku_ausgleich“, ab 2.0.0b21, immer: „Ziel selbst suchen“ aus dem Dialog.
                                 # Der Helfer (a) geht vor; zählt nur, wenn „alte“ leer ist.
        "reserve_max": int,      # diese drei nur „fronius_akku_laden_halten“, ab 2.0.0b22 (Z-150 / 1.x B-206), immer
        "sperre": bool,          # (halten.halten_felder): „Höchste Notstromreserve“ (50–100) und „Halten über Entladesperre“
        "ausfall": bool          # aus dem Dialog – die Helfer o und s gehen vor; sieht 2.0 einen Stromausfall (Sensor eingetragen)?
        "ein": bool,             # diese drei nur „fronius_akku_spitzen_modbus“, ab 2.0.0b26 (Z-117): Schalter und Vorrat in %
        "vorrat": int,           # aus dem Dialog (in 1.x „kd“ und „s“ im Helfer der Lastspitzen, die 2.0 dort nicht liest) – immer;
        "merker": entity_id      # ihr Text-Helfer, solange die Funktion läuft
    }, …},
     "ids": {"<1.x-Vorgabe>": entity_id, …},   # ab 2.0.0b7 (Z-049 / 1.x B-072 Teil 2, abgestimmt 14.12.)
     "ids_konflikt": ["<1.x-Vorgabe>", …],
     "wr": "fronius" | "sma" | "kostal" | "sungrow"}   # ab 2.0.0b14 (1.x B-153): nur für Texte, nie für Entscheidungen

``grund: "wechselrichter"`` (ab 2.0.0b14, abgestimmt mit „Entwicklung“ am 19.12., 1.x B-153) – zwei Fälle, nur mit einem
anderen Wechselrichter als Fronius (Dialog „Wechselrichter“):

- **Es fehlt eine Entität, die nur ein Fronius liefert** (``WR_ROLLEN``, z. B. die Notstromreserve für Laden & Halten), und
  der Kern ist nicht gebaut: dann ``wirksam: "aus"`` – auch bei Stufe „aus“ (die Karte soll die Funktion dann nicht
  anbieten). Ist eine solche Entität eingetragen und da (jede Zahl in % geht als Notstromreserve), gilt die Funktion wie
  sonst. **Ohne Übersetzer** (Sungrow) fehlt dazu der Speicher-Steuermodus: Dann kann keine Funktion den Akku steuern,
  auch nicht über die Akku-Steuerung – alle bekommen ``wirksam: "aus"``, solange keine Entität eingetragen und da ist.
  Ausnahme ab 2.0.0b27 (Z-235): das Vollladen. Es erinnert auch dort und gilt darum wie sonst, mit ``nur_erinnern``.
- **Die Funktion arbeitet mit den trockenen Steuer-Entitäten** von 2.0 (Kostal/SMA, Teststufe 3) und steht auf „Aktiv“:
  ``wirksam: "beobachten"`` (statt bisher ``grund: "alte_automation"``).

Welche Funktion bei welchem Wechselrichter nicht geht, entscheidet 2.0; die Karte wertet nur ``grund`` aus. ``v`` bleibt 1
(nur Felder dazu).

``ids``: Rollen mit fester Vorgabe (``const.*_ROLLEN``), die 2.0 auf eine andere Entität stellt – Schlüssel die Vorgabe
(= die feste ID der Karte von 1.x), Wert die Entität, die 2.0 liest. Nur Abweichungen; fehlt ein Schlüssel, gilt die
Vorgabe. Unabhängig von der Stufe (Einstellung, kein Zustand). Eine leere Rolle bekommt in 2.0 die Vorgabe – ``null``
kommt deshalb nicht vor (die Karte nähme es als „fehlt“). Haben mehrere Rollen dieselbe Vorgabe und zeigen auf
verschiedene Ziele (eine Rolle auf der Vorgabe zählt mit), fehlt der Schlüssel in ``ids`` und steht in ``ids_konflikt``
(heute möglich bei ``input_select.akku_netzladen_sanft``, ``sensor.akku_hochste_zellspannung`` und Sensoren von
byd_hvs). Rollen ohne feste Vorgabe (folgen anderen Rollen, z. B. Zellen der Winter-Schonung) gehören nicht hinein.

Schlüssel: die zwölf aus ``AKS_AUTO_BP`` der Karte (ab 0.40.0 mit der Lade-Grenze), dazu ``fronius_akku_laden_halten`` (Ausgleichs-Halten braucht es)
und ``fronius_akku_steuerung``. Unbekannte Schlüssel ignoriert die Karte, fehlende nimmt sie wie ohne 2.0.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

FORMAT = 1
AUS, BEOBACHTEN, AKTIV = "aus", "beobachten", "aktiv"
ALTE_AUTOMATION, NICHT_PRUEFBAR, NICHT_BEREIT = "alte_automation", "nicht_pruefbar", "nicht_bereit"
WECHSELRICHTER = "wechselrichter"  # ab 2.0.0b14 (1.x B-153)

# Basisname des 1.x-Blueprints → (Attribut in runtime_data, Felder der Stufen-Helfer in kern.r)
FUNKTIONEN: dict[str, tuple[str, tuple[str, ...]]] = {
    "fronius_akku_steuerung": ("steuerung", ()),
    "fronius_akku_laden_halten": ("halten", ()),
    "fronius_akku_zeitplan": ("zeitplan", ("stufe",)),
    "fronius_akku_vollladen": ("vollladen", ("stufe",)),
    "akku_reserve_nachfuehren": ("reserve", ("stufe",)),  # ohne „fronius_“ (wie in 1.x)
    "fronius_akku_lade_bremse": ("lade_bremse", ("stufe",)),
    "fronius_akku_netzladen_sanft": ("sanft", ("stufe",)),
    "fronius_akku_entlade_bremse": ("entlade_bremse", ("stufe",)),
    "fronius_akku_kalibrierhilfe": ("kalib", ("stufe",)),
    "fronius_akku_lastspitzen": ("lastspitzen", ("stufe",)),
    "fronius_akku_netzziel": ("netzziel", ("stufe_k", "stufe_f")),
    "fronius_akku_spitzen_modbus": ("spitzen_modbus", ("stufe",)),  # ab 2.0.0b26 (Z-117)
    "fronius_akku_winter_schonung": ("winter", ("stufe",)),
    "fronius_akku_ausgleich": ("ausgleich", ("stufe",)),
    "fronius_akku_lade_grenze": ("lade_grenze", ("stufe",)),  # ab Karte 0.40.0 (1.x fa55ba9, B-102)
}
# Entitäten, die nur ein Fronius (fronius_modbus mit Web-Zugang) liefert und die 2.0 mit SMA, Kostal oder Sungrow nicht
# ersetzt (die trockenen Steuer-Entitäten der Teststufe 3 sind nur Steuermodus und Netz-Lade-/Entladeleistung). Je Funktion
# eine Liste von Rollen; jede Rolle ist eine Kette von Optionen – die erste gesetzte gilt (leer = die nächste, wie in den
# Treibern). Fehlt eine Rolle (nichts gesetzt oder die Entität gibt es nicht), kann der Wechselrichter die Funktion nicht.
WR_ROLLEN: dict[str, tuple[tuple[str, ...], ...]] = {
    "fronius_akku_laden_halten": (("lh_reserve",),),
    "fronius_akku_zeitplan": (("lh_reserve",),),  # setzt die Reserve wie Laden & Halten
    "akku_reserve_nachfuehren": (("rn_reserve", "lh_reserve"),),
    "fronius_akku_entlade_bremse": (("eb_reserve", "lh_reserve"),),
    "fronius_akku_winter_schonung": (("ws_reserve", "lh_reserve"),),
    "fronius_akku_ausgleich": (("ag_reserve", "lh_reserve"),),
    "fronius_akku_lade_bremse": (("lb_pv_grenze",),),
    "fronius_akku_kalibrierhilfe": (("kh_entladegrenze",),),
    "fronius_akku_spitzen_modbus": (("sm_entladegrenze", "kh_entladegrenze"),),
    "fronius_akku_netzziel": (("nz_optimierung",), ("nz_einspeisung",)),
}
WR_FRONIUS = "fronius"


# Ohne Übersetzer (Sungrow: nur lesen) gibt es keinen Speicher-Steuermodus. Alle Funktionen steuern den Akku – direkt oder
# über die Akku-Steuerung (Akku-Modus) –, also fehlt ihnen dann diese Rolle.
WR_OHNE_UEBERSETZER: tuple[tuple[str, ...], ...] = (("st_steuermodus",),)


def aktive(laufzeit: Any) -> list[str]:
    """Funktionen auf „Aktiv“ – solange startet kein Gerätetest. ``laufzeit``: runtime_data des Eintrags. Ein Vollladen, das
    ohne steuerbaren Wechselrichter nur erinnert (Z-132), zählt nicht: Es stellt weder Akku-Modus noch Wechselrichter um."""
    erg = []
    for schluessel, (attr, _felder) in FUNKTIONEN.items():
        t = getattr(laufzeit, attr, None)
        if getattr(t, "stufe", None) == AKTIV and not getattr(t, "nur_erinnern", False):
            erg.append(schluessel)
    return erg


def wr_fehlt(schluessel: str, options: dict[str, Any], gibt_es: Callable[[str], bool],
             rollen: tuple[tuple[str, ...], ...] | None = None) -> bool:
    """Fehlt der Funktion eine Entität, die nur ein Fronius liefert? ``gibt_es(entity_id)``: Zustand vorhanden;
    ``rollen``: statt ``WR_ROLLEN[schluessel]`` diese Ketten prüfen."""
    for kette in WR_ROLLEN.get(schluessel, ()) if rollen is None else rollen:
        ziel = next((str(options.get(o)).strip() for o in kette if str(options.get(o) or "").strip()), "")
        if not ziel or not gibt_es(ziel):
            return True
    return False


def wr_kann_nicht(schluessel: str, options: dict[str, Any], gibt_es: Callable[[str], bool], bereit: bool,
                  uebersetzer: bool, erinnert: bool = False) -> bool:
    """Kann der Wechselrichter (nicht Fronius, Home Assistant läuft) die Funktion nicht? ``bereit``: Kern gebaut – dann
    sind ihre eigenen Rollen da, nur der Weg über die Akku-Steuerung kann noch fehlen; ``uebersetzer``: 2.0 hat für
    diesen Hersteller trockene Steuer-Entitäten (Kostal, SMA); ``erinnert``: Die Funktion kommt ohne Wechselrichter aus,
    weil sie dann nur erinnert (Vollladen, Z-235)."""
    if erinnert:
        return False
    if not bereit and wr_fehlt(schluessel, options, gibt_es):
        return True
    return not uebersetzer and wr_fehlt(schluessel, options, gibt_es, WR_OHNE_UEBERSETZER)


# Zusätzliche Felder je Eintrag: Feld in kern.r → Schlüssel im Eintrag (nur, wenn gesetzt)
ZUSATZ: dict[str, tuple[str, ...]] = {"fronius_akku_steuerung": ("handbetrieb",), "fronius_akku_spitzen_modbus": ("merker",)}


# Einstellungen je Eintrag (immer, unabhängig von der Stufe): Option → (Schlüssel im Eintrag, Vorgabe, kleinster, größter Wert)
EINSTELLUNGEN: dict[str, dict[str, tuple[str, int, int, int]]] = {
    "fronius_akku_vollladen": {"vl_neuer_versuch": ("neuer_versuch", 3, 1, 14)},  # Z-089 / 1.x B-159
    "fronius_akku_spitzen_modbus": {"sm_vorrat": ("vorrat", 20, 10, 50)},  # Z-117; in 1.x „s“ im Helfer
}


# Was 2.0 bei einer Funktion schon kann, und Schalter aus dem Dialog (Option → Schlüssel im Eintrag) – beides immer
KANN: dict[str, tuple[str, ...]] = {"fronius_akku_ausgleich": ("werte", "suche"), "fronius_akku_laden_halten": ("halten_e",)}
SCHALTER: dict[str, dict[str, str]] = {"fronius_akku_ausgleich": {"ag_suche": "suche"},
                                       "fronius_akku_spitzen_modbus": {"sm_ein": "ein"}}  # in 1.x „kd“ im Helfer


def einstellungen(schluessel: str, options: dict[str, Any]) -> dict[str, Any]:
    """Felder aus ``EINSTELLUNGEN`` für einen Eintrag: ganze Zahlen im Bereich; fehlt die Option oder ist sie keine Zahl,
    die Vorgabe (wie der Wächter, vollladen.vollladen_einstellungen). Dazu ``KANN`` und ``SCHALTER`` (nur ``True`` ist an,
    wie im Treiber)."""
    erg: dict[str, Any] = {feld: options.get(opt) is True for opt, feld in SCHALTER.get(schluessel, {}).items()}
    if schluessel in KANN:
        erg["kann"] = list(KANN[schluessel])
    for opt, (feld, vorgabe, lo, hi) in EINSTELLUNGEN.get(schluessel, {}).items():
        try:
            x = float(options.get(opt, vorgabe))
        except (TypeError, ValueError):
            x = float(vorgabe)
        if x != x or x in (float("inf"), float("-inf")):  # NaN, unendlich
            x = float(vorgabe)
        erg[feld] = int(min(max(round(x), lo), hi))
    return erg


def eintrag(stufe: str, bereit: bool, wirksam: str, alte: list[str] | None, helfer: list[str | None],
            zusatz: dict[str, str | None] | None = None, wr_kann_nicht: bool = False, trocken: bool = False) -> dict[str, Any]:
    """Ein Eintrag. ``bereit``: Kern gebaut (sonst fehlt eine Pflicht-Entität); ``wirksam``: Treiber.wirksam();
    ``alte``: Treiber.alte() (None = nicht prüfbar); ``zusatz``: Felder aus ZUSATZ (leer oder None = weglassen);
    ``wr_kann_nicht``: Ergebnis von ``wr_kann_nicht()`` (nur ohne Fronius);
    ``trocken``: Treiber arbeitet mit trockenen Steuer-Entitäten (Treiber.trocken())."""
    stufe = stufe if stufe in (AUS, BEOBACHTEN, AKTIV) else AUS
    grund = None
    if wr_kann_nicht:
        wirksam, grund = AUS, WECHSELRICHTER
    elif stufe == AUS:
        wirksam = AUS
    elif not bereit:
        wirksam, grund = AUS, NICHT_BEREIT
    else:
        wirksam = wirksam if wirksam in (AUS, BEOBACHTEN, AKTIV) else BEOBACHTEN
        if wirksam != stufe:
            grund = WECHSELRICHTER if trocken else NICHT_PRUEFBAR if alte is None else ALTE_AUTOMATION
    e = {"an": stufe != AUS, "stufe": stufe, "wirksam": wirksam, "grund": grund,
         "alte": sorted(str(a) for a in (alte or [])), "helfer": [str(h) for h in helfer if h]}
    if stufe != AUS and bereit:
        e.update({k: str(v) for k, v in (zusatz or {}).items() if v})
    return e


def ids(options: dict[str, Any], tabellen: Iterable[dict[str, tuple]]) -> tuple[dict[str, str], list[str]]:
    """``ids`` und ``ids_konflikt`` aus den Optionen. ``tabellen``: die ``*_ROLLEN`` aus const.py (Option → (Feld,
    Vorgabe, Pflicht)); Einträge ohne feste Vorgabe (None, oder nur (Feld, Pflicht) wie beim Netzladen nach Strompreis)
    zählen nicht. Ziel wie in den Treibern: ``options.get(opt) or vorgabe``."""
    ziele: dict[str, set[str]] = {}
    for tabelle in tabellen:
        for opt, eintrag in tabelle.items():
            vorgabe = eintrag[1] if len(eintrag) >= 3 else None
            if not isinstance(vorgabe, str) or "." not in vorgabe:
                continue
            ziel = str(options.get(opt) or vorgabe).strip() or vorgabe
            ziele.setdefault(vorgabe, set()).add(ziel)
    abweichend = {v: next(iter(z)) for v, z in ziele.items() if len(z) == 1 and next(iter(z)) != v}
    return dict(sorted(abweichend.items())), sorted(v for v, z in ziele.items() if len(z) > 1)


def steuer_felder(options: dict[str, Any]) -> dict[str, str | None]:
    """„steuermodus“ und „skript“ der Akku-Steuerung aus den Optionen (Z-118), None = nicht eingetragen."""
    return {feld: str(options.get(opt) or "").strip() or None for feld, opt in (("steuermodus", "st_steuermodus"), ("skript", "steuerung_skript"))}


def stand(geladen: bool, funktionen: dict[str, dict[str, Any]] | None = None,
          kennungen: tuple[dict[str, str], list[str]] | None = None, wr: str | None = None) -> dict[str, Any]:
    """Die ganze Antwort. ``kennungen``: Ergebnis von ``ids()``; ``wr``: Wechselrichter aus dem Dialog (nur geladen)."""
    i, k = kennungen if geladen and kennungen else ({}, [])
    s = {"v": FORMAT, "geladen": bool(geladen), "funktionen": dict(funktionen or {}) if geladen else {},
         "ids": dict(i), "ids_konflikt": list(k)}
    if geladen and wr:
        s["wr"] = str(wr)
    return s
