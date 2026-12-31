"""S-1 für Laden & Halten: Blueprint und Python-Ablauf durch dieselben Szenarien, Spuren vergleichen.

  python3 dev/s1/halten_s1.py golden <blueprint_de.yaml> <blueprint_en.yaml>   (braucht jinja2, pyyaml)
      fährt die Szenarien mit dem alten Blueprint, prüft sie mit den Erwartungen von 1.x und schreibt
      dev/s1/golden/laden_halten.json (nur fehlende oder geänderte Szenarien neu, bei anderen Blueprints alle)
  python3 dev/s1/halten_s1.py pruefen [-v]
      fährt dieselben Szenarien mit laden_halten_kern.py, vergleicht jede Spur mit der eingefrorenen und prüft dazu die
      Erwartungen von 1.x

Szenarien und Erwartungen sind die aus ``dev/akku-steuerung/test_laden_halten.py`` von 1.x (Stand d9b92de), dazu „n…“ für
Wege, die dort fehlen (n28: „aus“ nach „Halten bis“, ab Blueprint v1.44.6; n29: aus und gleich wieder ein, ab v1.45.1;
n30–n42: Lade-Bremse gelöst → Sperre nach 10 s, ab v1.47.1, B-088). Ab v1.74.0: k… andere schalten aus (B-187), r… wartende Läufe über
die Notstromreserve (B-179), s… Ende über die Entladesperre (B-183, B-184), w1 Akku-Leistung in kW (B-196) – viele davon nach den Fällen,
die 1.x in einem echten Home Assistant prüft. Ab v1.78.0 (B-206): E… Entladesperre nur für einen Lauf.
Ab v1.79.0: F… Reserve im Halten nachgezogen (B-214), G… verpasstes Ende (B-216), s17 späte Sperre (B-217), J… Start gleich nach einem
Ende (B-237), dazu n61–n95. Ab v1.80.0: U1… Beginn auf der Höhe der Reserve (B-243), U2… gescheiterter Start (B-277). Zeitpunkte, die der alte Test aus einem Probelauf nahm (TZ: Akku-Steuerung wieder
„Automatik“; TZD: direkt gesperrt), rechnet der Probelauf mit dem Blueprint; sie stehen dann fest in der Datei.

„x…“ sind **bewusste Abweichungen** (Kopf von laden_halten_kern.py): Dort hat der Kern eine eigene Erwartung, und seine Spur muss sich
von der des Blueprints unterscheiden – sonst gehört das Szenario zu den anderen.
"""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta
import hashlib
import json
import os
from pathlib import Path
import random
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import halten_welt as W  # noqa: E402

GOLDEN = Path(__file__).resolve().parent / "golden" / "laden_halten.json"
T0 = W.T0
HOLD, BIS, VORHER, MODUS, ZIEL, RES, STM = W.HOLD, W.BIS, W.VORHER, W.MODUS, W.ZIEL, W.RES, W.STM
MARKER, BREMSE, BACKUP, WERTE = W.MARKER, W.BREMSE, W.BACKUP, W.WERTE
U = "nutzer"
MB = {"hold_block": True, "backup_entities": [BACKUP]}
BLOCK = "block_discharging"


def at(m, s=0):
    return T0 + timedelta(minutes=m, seconds=s)


def start_halten(minuten_bis=45, t=None):
    t = t or at(1)
    return [(t - timedelta(seconds=2), BIS, T0 + timedelta(minutes=minuten_bis), U), (t, HOLD, "on", U)]


AUSFALL = {"backup_entities": [BACKUP]}  # „hold_block“ bleibt aus: Die Sperre kommt nur über „e“ (B-206)


def bis_txt(minuten):
    """Zustand von „Halten bis“, wie ihn die Karte als „e“ in die Feineinstellungen schreibt."""
    return (T0 + timedelta(minutes=minuten)).strftime("%Y-%m-%d %H:%M:%S")


def start_einmal(minuten_bis=45, t=at(1), e=None, **rest):
    """Wie die Karte: „Halten bis“, dann „e“ (mit den übrigen Feineinstellungen), dann der Schalter – alles in derselben Sekunde."""
    werte = json.dumps(dict(rest, e=e or bis_txt(minuten_bis)), separators=(",", ":"))
    return [(t, BIS, T0 + timedelta(minutes=minuten_bis), U), (t, WERTE, werte, U), (t, HOLD, "on", U)]


# ---- Erwartungen (wörtlich aus 1.x) ----
HINWEIS = ("Möglicherweise nimmt der Wechselrichter", "The inverter may not accept")
OBEN = ("„Höchste Notstromreserve“ wieder auf 95 % stellen", "“Highest backup reserve” back to 95 %")
NOCH = ("entlädt sich noch bis", "will still discharge to")
GESPERRT = ("Entladen gesperrt", "discharging blocked")


def hat(m, teile):
    return any(h in (m or "") for h in teile)


def hat_hinweis(m):
    return hat(m, HINWEIS)


def fehler(s):
    return [m for t, a, m in s.notes if a == "fehler"]


def gehalten(s):
    return [m for t, a, m in s.notes if a == "halten"]


def kollision(s):
    return [(a, b, w) for a, b, w in s.modbus if (b - a).total_seconds() > 5]


def nach_auto(s):
    auto = [b for a, b, w in s.modbus if w == "steuermodus=auto"]
    halte = [t for t, v in s.web if v > 5]
    return (halte[0] - auto[0]).total_seconds() if auto and halte else None


def NIE_RESERVE(s):
    return not s.web and not s.abgelehnt and float(s.st[VORHER]) == 0 and s.st[RES] == "5"


def schrieb(s, o=None):
    return [t for t, x in s.lh_modbus if o is None or x == o]


def im_wr(s, o, wer="lh"):
    return [b for a, b, w in s.modbus if w == f"steuermodus={o}" + ("" if wer == "steuerung" else f" ({wer})")]


def ende_msg(s):
    return [m for t, a, m in s.notes if a == "ende"]


def haelt(s):
    return s.st[HOLD] == "on" and s.st[MARKER] == "on" and s.st[STM] == BLOCK and s.sperre


def frei(s):
    return s.st[HOLD] == "off" and s.st[MARKER] == "off" and s.st[STM] != BLOCK and not s.sperre


def szenarien(P):
    """Alle Szenarien. ``P``: Probezeitpunkte (``TZ``, ``TZD`` als datetime)."""
    R = []
    TZ, TZD = P["TZ"], P["TZD"]

    def add(name, minuten, check, kern=None, **kw):
        """``check``: Erwartung an beide. ``kern``: bewusste Abweichung – ``check`` gilt nur für den Blueprint, ``kern`` für den Kern."""
        R.append({"name": name, "minuten": minuten, "welt": kw, "check": check, "kern": kern})

    def c1(s):
        d = nach_auto(s)
        k = kollision(s)
        ok = (not k and not s.errors and s.st[RES] == "50" and s.peak < 50.2 and d is not None and d >= 15 and s.st[STM] == "auto"
              and [n for n in s.notes if n[1] == "halten"])
        return ok, f"Reserve {s.st[RES]} % {d:.0f} s nach auto, Spitze {s.peak:.2f} %, hängend {len(k)}" if d is not None else f"kein auto/keine Reserve, hängend {k}"
    add("1 Laden bis Ziel und halten", 30, c1, soc=46, user_events=start_halten())

    def c2(s):
        k = kollision(s)
        return (not k and not s.errors and s.st[RES] == "50" and s.peak < 50.2), f"Reserve {s.st[RES]} %, Spitze {s.peak:.2f} %, hängend {len(k)}"
    add("2 ohne Eingabe Steuermodus", 30, c2, soc=46, storage="", user_events=start_halten())

    def c3(s):
        halte = [t for t, v in s.web if v > 5]
        return (not s.errors and s.st[RES] == "50" and bool(halte)), f"Reserve {s.st[RES]} % um {halte[0]:%H:%M:%S}" if halte else "nie gehalten"
    add("3 Steuermodus hängt 5 min", 30, c3, soc=46, user_events=start_halten(), modbus_tot=[(TZ, TZ + timedelta(minutes=5))])

    def c4(s):
        return (not s.errors and s.st[RES] == "5" and s.st[HOLD] == "off" and s.st[MODUS] == "Automatik" and float(s.st[VORHER]) == 0), \
            f"Reserve {s.st[RES]} %, Schalter {s.st[HOLD]}, gemerkt {s.st[VORHER]}"
    add("4 aus während der Wartezeit", 30, c4, soc=46, user_events=start_halten() + [(TZ + timedelta(seconds=8), HOLD, "off", U)])

    def c5(s):
        k = kollision(s)
        return (not k and not s.errors and s.st[RES] == "5" and s.st[HOLD] == "off" and s.st[STM] == "auto"), \
            f"Reserve {s.st[RES]} %, Steuermodus {s.st[STM]}, hängend {len(k)}"
    add("5 Zeit abgelaufen beim Laden", 20, c5, soc=40, ziel=60, user_events=start_halten(minuten_bis=12))
    add("6 aus beim Laden", 20, c5, soc=40, ziel=60, user_events=start_halten() + [(at(6), HOLD, "off", U)])

    def c7(s):
        k = kollision(s)
        return (not k and not s.errors and s.st[RES] == "5" and s.st[HOLD] == "off" and s.st[STM] == "discharge_to_grid"), \
            f"Reserve {s.st[RES]} %, Steuermodus {s.st[STM]}, hängend {len(k)}"
    # ab 1.74.0 (B-187): der Knopf „Jetzt beenden“ – das Laden endet gleich, die Reserve geht zurück, eine Meldung
    def c6b(s):
        k, laden = kollision(s), (s.changed[MODUS] - at(6)).total_seconds()
        e = ende_msg(s)
        ok = (not k and not s.errors and s.st[RES] == "5" and s.st[HOLD] == "off" and s.st[STM] == "auto" and s.st[MODUS] == "Automatik"
              and laden <= 3 and len(e) == 1)
        return ok, f"Laden endet nach {laden:.0f} s, Reserve {s.st[RES]} %, Meldungen „beendet“ {len(e)}"
    add("6b aus beim Laden durch eine andere Automation (Knopf)", 14, c6b, soc=40, ziel=60,
        user_events=start_halten() + [(at(6), HOLD, "off", (None, "knopf"))])
    add("7 Entladen beim Laden", 20, c7, soc=40, ziel=60, user_events=start_halten() + [(at(6), MODUS, "Entladen", U)])

    def c8(s):
        k = kollision(s)
        return (not k and not s.errors and s.st[RES] == "50" and s.st[STM] == "auto"), f"Reserve {s.st[RES]} %, Steuermodus {s.st[STM]}, hängend {len(k)}"
    add("8 Start bei Entladen", 10, c8, soc=60, modus="Entladen", user_events=start_halten())

    def c9(s):
        t = [t for t, v in s.web if v > 5]
        return (not s.errors and s.st[RES] == "50" and t and t[0] <= at(1, 2)), f"Reserve {s.st[RES]} % um {t[0]:%H:%M:%S}" if t else "nie"
    add("9 sofort halten", 5, c9, soc=60, user_events=start_halten())

    def c10(s):
        t = [t for t, v in s.web if v == 5]
        return (not s.errors and s.st[RES] == "5" and t and t[0] <= at(3, 2)), f"Reserve zurück um {t[0]:%H:%M:%S}" if t else "nie"
    add("10 im Halten aus", 5, c10, soc=60, user_events=start_halten() + [(at(3), HOLD, "off", U)])

    # ---- 1.30.0: Obergrenze der Notstromreserve ----
    def c11(s):
        st = [m for t, a, m in s.notes if a == "start"]
        h = gehalten(s)
        ok = (not s.errors and not s.abgelehnt and not fehler(s) and s.st[RES] == "95" and s.peak >= 99.9 and 95 <= s.soc < 99.5
              and len(st) == 1 and re.match(r"(Lädt aus dem Netz bis 100 %|Charging from the grid to 100 %)", st[0]) and "95 %" in st[0]
              and len(h) == 1 and re.match(r"(Hält 95 %|Holding 95 %)", h[0]) and hat(h[0], NOCH))
        return ok, f"Reserve {s.st[RES]} %, abgelehnt {[v for _, v in s.abgelehnt]}, Spitze {s.peak:.1f} %, Ende {s.soc:.1f} %"
    add("11 Ziel 100 %: lädt bis 100 %, hält 95 %", 30, c11, soc=97, ziel=100, lehnt_ab=96, user_events=start_halten(minuten_bis=240))

    def c12(s):
        h = gehalten(s)
        ok = (not s.errors and not s.abgelehnt and not fehler(s) and s.st[RES] == "95" and s.st[HOLD] == "on" and len(h) == 1
              and re.match(r"(Hält 95 %|Holding 95 %)", h[0]) and hat(h[0], NOCH) and "100 %" in h[0])
        return ok, f"Reserve {s.st[RES]} %, Meldung „{(h[0] if h else '')[:150]}…“"
    add("12 Akku voll, sofort halten: 95 %", 5, c12, soc=100, ziel=100, lehnt_ab=96, user_events=start_halten(t=at(0, 5)))

    def c12b(s):
        h = gehalten(s)
        return (not s.errors and not s.abgelehnt and not fehler(s) and s.st[RES] == "95" and len(h) == 1 and hat(h[0], NOCH)), \
            f"Reserve {s.st[RES]} %, Meldung „{(h[0] if h else '')[:110]}…“"

    def c12c(s):
        h = gehalten(s)
        return (not s.errors and not fehler(s) and s.st[RES] == "93" and len(h) == 1 and not hat(h[0], NOCH)
                and ("entlädt sich bis dahin nicht weiter" in h[0] or "is not discharged any further" in h[0])), \
            f"Reserve {s.st[RES]} %, Meldung „{(h[0] if h else '')[:110]}…“"
    add("12b nur halten bei 97 %: 95 %", 5, c12b, soc=97.4, ziel=100, lehnt_ab=96, eingaben={"grid_charge": False}, user_events=start_halten())
    add("12c nur halten bei 93 %: 93 %, ohne Hinweis", 5, c12c, soc=93.4, ziel=100, lehnt_ab=96, eingaben={"grid_charge": False},
        user_events=start_halten())

    def c13(s):
        f = fehler(s)
        alt = "Der Akku wird gerade NICHT gehalten – Wechselrichter bzw. Web-Zugang von fronius_modbus prüfen."
        en = "The battery is NOT being held right now – check the inverter or the web access of fronius_modbus."
        return (not s.errors and len(f) == 1 and not hat_hinweis(f[0]) and (alt in f[0] or en in f[0])), f"Meldung „{(f[0] if f else '')[:150]}…“"
    add("13 Schreiben scheitert bei 50 % (kein Hinweis)", 5, c13, soc=60, lehnt_ab=0, user_events=start_halten())

    def c14(s):
        f = fehler(s)
        ok = (not s.errors and f and s.abgelehnt and s.abgelehnt[0][1] == 100 and hat_hinweis(f[0]) and hat(f[0], OBEN) and "100 %" in f[0]
              and re.match(r"(Achtung|Warning)", f[0]) and gehalten(s) and s.st[RES] == "99")
        return ok, f"abgelehnt {[v for _, v in s.abgelehnt]}, Meldung „{(f[0] if f else '')[:190]}…“, danach Reserve {s.st[RES]} %"
    add("14 Obergrenze 100 %, Wechselrichter lehnt 100 % ab", 60, c14, soc=97, ziel=100, lehnt_ab=100, eingaben={"reserve_max": 100},
        user_events=start_halten(minuten_bis=120))

    def c15(s):
        ids = [k for t, k, m in s.seite]
        f = [m for t, k, m in s.seite if k == "akku_laden_halten_fehler"]
        ok = (not s.errors and ids[:1] == ["akku_laden_halten"] and "akku_laden_halten_fehler" in ids
              and set(ids) == {"akku_laden_halten", "akku_laden_halten_fehler"} and all(re.match(r"(Achtung|Warning)", m) for m in f)
              and ids[-1] == "akku_laden_halten")
        return ok, f"Kennungen {ids}"
    add("15 Vorgabe: Fehler als eigene Meldung", 60, c15, soc=97, ziel=100, lehnt_ab=100, standard_meldung=True, eingaben={"reserve_max": 100},
        user_events=start_halten(minuten_bis=120))

    def c16(n):
        def c(s):
            return (not s.errors and not fehler(s) and s.st[RES] == str(n) and len(gehalten(s)) == 1), f"Reserve {s.st[RES]} % (erwartet {n})"
        return c
    add("16 Feineinstellung 90 %: hält 90 %", 5, c16(90), soc=100, ziel=100, werte='{"o": 90}', user_events=start_halten(t=at(0, 5)))
    add("16 Feineinstellung 30 % gilt als 50 %", 5, c16(50), soc=70, ziel=60, werte='{"o": 30}', user_events=start_halten())
    add("16 Feineinstellung 100 % vor Eingabe 95 %", 5, c16(100), soc=100, ziel=100, werte='{"n": 1, "o": "100"}', user_events=start_halten(t=at(0, 5)))
    for w in ('{"o": "abc"}', '{"o": true}', '{"o": null}', "kaputt", '[1, 2]', ""):
        add(f"17 Feineinstellung unbrauchbar ({w or 'leer'}): Eingabe gilt", 5, c16(95), soc=100, ziel=100, werte=w, user_events=start_halten(t=at(0, 5)))

    def c18(s):
        f, h = fehler(s), gehalten(s)
        ok = (not s.errors and len(f) == 1 and re.match(r"(Achtung|Warning)", f[0]) and not hat_hinweis(f[0]) and s.st[RES] == "95" and len(h) == 1
              and re.match(r"(Nachgeholt: Hält 95 %|Caught up: Holding 95 %)", h[0]) and hat(h[0], NOCH) and [v for _, v in s.abgelehnt] == [95])
        return ok, f"abgelehnt {[v for _, v in s.abgelehnt]}, Reserve {s.st[RES]} %, Meldung „{(h[0] if h else '')[:110]}…“"
    add("18 Neustart: Halten mit 95 % nachgeholt", 12, c18, soc=100, ziel=100, web_tot=[(at(0), at(4))], neustart=[at(7, 30)],
        user_events=start_halten(minuten_bis=240, t=at(0, 5)))
    add("18 Takt: Halten mit 95 % nachgeholt", 20, c18, soc=100, ziel=100, web_tot=[(at(0), at(4))],
        user_events=start_halten(minuten_bis=240, t=at(0, 5)))

    # ---- 1.33.0: Halten über die Entladesperre ----
    def m1(s):
        auto, b = im_wr(s, "auto", "steuerung"), im_wr(s, BLOCK)
        d = (b[0] - auto[0]).total_seconds() if auto and b else None
        st = [m for t, a, m in s.notes if a == "start"]
        ok = (not s.errors and NIE_RESERVE(s) and haelt(s) and len(schrieb(s)) == 1 and d is not None and d >= 15 and s.soc >= 49.9 and not fehler(s)
              and len(st) == 1 and hat(st[0], ("sperrt dann das Entladen", "then blocks discharging")) and len(gehalten(s)) == 1
              and hat(gehalten(s)[0], GESPERRT))
        return ok, f"Sperre {d:.0f} s nach auto, Ladestand am Ende {s.soc:.2f} %" if d is not None else f"keine Sperre; Reserve {s.web}"
    add("M1 Sperre: laden bis Ziel, dann sperren", 30, m1, soc=46, eingaben=MB, user_events=start_halten())
    add("M1 Sperre: Einstellung der Karte (s=1) statt Eingabe", 30, m1, soc=46, eingaben={"backup_entities": [BACKUP]}, werte='{"s": 1}',
        user_events=start_halten())

    def m2(s):
        h, b = gehalten(s), schrieb(s, BLOCK)
        ok = (not s.errors and NIE_RESERVE(s) and haelt(s) and len(b) == 1 and b[0] <= at(0, 7) and s.soc >= 99.9 and len(h) == 1
              and re.match(r"(Hält 100 %|Holding 100 %)", h[0]) and hat(h[0], GESPERRT) and "95" not in h[0] and not fehler(s))
        return ok, f"gesperrt um {b[0]:%H:%M:%S}, Ladestand {s.soc:.2f} %" if b and h else "keine Sperre"
    add("M2 Sperre: sofort halten bei 100 %", 30, m2, soc=100, ziel=100, eingaben=MB, user_events=start_halten(minuten_bis=240, t=at(0, 5)))

    def m3(meldung):
        def c(s):
            b = schrieb(s, BLOCK)
            neu = [m for m in gehalten(s) if hat(m, ("war nicht mehr gesetzt", "was no longer set"))]
            log = [m for t, m in s.logbuch if hat(m, ("neu gesetzt", "set again"))]
            ok = (not s.errors and NIE_RESERVE(s) and haelt(s) and len(b) == 2 and (b[1] - s.rueckfall[0]).total_seconds() <= 300
                  and s.tief >= 59.6 and len(neu) == (1 if meldung else 0) and len(log) == 1 and not fehler(s))
            return ok, f"neu gesperrt {(b[1] - s.rueckfall[0]).total_seconds():.0f} s nach dem Rückfall, Meldungen {len(neu)}, Logbuch {len(log)}" \
                if len(b) > 1 else "nicht neu gesperrt"
        return c
    add("M3 Sperre: fällt nach 58 min, neu gesetzt (mit Meldung)", 90, m3(True), soc=60, eingaben=MB, rueckfall=(at(58), True),
        user_events=start_halten(minuten_bis=240))
    add("M3 Sperre: fällt nach 61 min, neu gesetzt (nur Logbuch)", 90, m3(False), soc=60, eingaben=MB, rueckfall=(at(61), True),
        user_events=start_halten(minuten_bis=240))

    def m3c(s):
        f, b = fehler(s), schrieb(s, BLOCK)
        ok = (not s.errors and NIE_RESERVE(s) and haelt(s) and len(b) == 2 and len(f) == 1
              and hat(f[0], ("entlädt seit 5 Minuten", "has been discharging for 5 minutes"))
              and 300 <= (b[1] - s.rueckfall[0]).total_seconds() <= 310 and s.tief >= 59.5)
        return ok, f"neu geschrieben {(b[1] - s.rueckfall[0]).total_seconds():.0f} s nach dem Rückfall, Warnungen {len(f)}" if len(b) > 1 else "nicht neu geschrieben"
    add("M3c Sperre: wirkt nicht mehr, Auswahl zeigt sie weiter", 90, m3c, soc=60, eingaben=MB, rueckfall=(at(61), False),
        user_events=start_halten(minuten_bis=240))

    def m4(bis_spaetestens):
        def c(s):
            a, e = im_wr(s, "auto"), ende_msg(s)
            ok = (not s.errors and NIE_RESERVE(s) and frei(s) and s.st[STM] == "auto" and len(a) == 1 and a[0] <= bis_spaetestens and len(e) == 1
                  and hat(e[0], ("Entladesperre gelöst", "Discharge block released")) and not fehler(s)
                  and schrieb(s) == schrieb(s, BLOCK)[:1] + schrieb(s, "auto"))
            return ok, f"auto um {a[0]:%H:%M:%S}" if a and e else f"kein auto; Steuermodus {s.st[STM]}, Merker {s.st.get(MARKER)}"
        return c
    add("M4 Sperre: Ende durch die Uhrzeit", 30, m4(at(20, 3)), soc=60, eingaben=MB, user_events=start_halten(minuten_bis=20))
    add("M4 Sperre: Ende durch den Schalter", 30, m4(at(12, 3)), soc=60, eingaben=MB, user_events=start_halten() + [(at(12), HOLD, "off", U)])
    add("M4 Sperre: Ende durch eine andere Automation (Knopf)", 30, m4(at(12, 3)), soc=60, eingaben=MB,
        user_events=start_halten() + [(at(12), HOLD, "off", (None, "knopf"))])

    def m5(s):
        f, e, a = fehler(s), ende_msg(s), im_wr(s, "auto")
        ok = (not s.errors and NIE_RESERVE(s) and frei(s) and s.st[STM] == "auto" and len(f) == 1 and hat(f[0], ("steht noch auf", "is still on"))
              and len(a) == 1 and at(28) <= a[0] <= at(30, 5) and len(e) == 1 and hat(e[0], ("nachträglich gelöst", "released afterwards"))
              and len(schrieb(s, "auto")) >= 11)
        return ok, f"{len(schrieb(s, 'auto'))} Versuche, Fehlermeldungen {len(f)}, gelöst um {a[0]:%H:%M:%S}" if a else f"nie gelöst; Meldungen {len(f)}"
    add("M5 Sperre: Lösen scheitert 8 min", 40, m5, soc=60, eingaben=MB, modbus_verloren=[(at(19, 30), at(28))], user_events=start_halten(minuten_bis=20))

    def m6(s):
        a, e = im_wr(s, "auto"), ende_msg(s)
        d = (a[0] - at(10)).total_seconds() if a else None
        ok = (not s.errors and NIE_RESERVE(s) and frei(s) and d is not None and d <= 3 and len(e) == 1 and hat(e[0], ("Stromausfall erkannt", "power outage detected"))
              and len(s.notes) == 2)
        return ok, f"auto {d:.0f} s nach dem Ausfall" if d is not None else "Sperre nicht gelöst"
    add("M6 Sperre: Stromausfall im Halten", 20, m6, soc=60, eingaben=MB, user_events=start_halten() + [(at(10), BACKUP, "on", None)])

    def m6b(s):  # ab 1.74.0 (B-183): Schalter gleich aus, fertig erst, wenn der Wechselrichter nicht mehr lädt
        d = (s.changed[HOLD] - (TZ + timedelta(seconds=40))).total_seconds() if s.st[HOLD] == "off" else None
        warn, ende = fehler(s), [t for t, a, m in s.notes if a == "ende"]
        ok = (not s.errors and NIE_RESERVE(s) and frei(s) and s.st[STM] == "auto" and not schrieb(s, BLOCK) and d is not None and 0 <= d <= 3
              and len(ende) == 1 and ende[0] >= s.changed[STM] and len(warn) == 1 and "charge_from_grid" in warn[0])
        return ok, f"Schalter aus {d:.0f} s nach dem Ausfall, nie gesperrt, Warnungen {len(warn)}, beendet {[f'{t:%H:%M:%S}' for t in ende]}" \
            if d is not None else f"nicht beendet; Schalter {s.st[HOLD]}"
    add("M6b Sperre: Stromausfall während der Wartezeit", 30, m6b, soc=46, eingaben=MB, modbus_tot=[(TZ, TZ + timedelta(minutes=5))],
        user_events=start_halten() + [(TZ + timedelta(seconds=40), BACKUP, "on", None)])

    def m6c(s):
        h = gehalten(s)
        ok = not s.errors and haelt(s) and len(h) == 1 and hat(h[0], ("keine Sensoren für den Stromausfall", "no sensors for a power outage")) \
            and re.search(r"ACHTUNG|WARNING", h[0])
        return ok, f"Meldung „…{h[0][-150:]}“" if h else "keine Meldung"
    add("M6c Sperre: ohne Ausfall-Sensoren deutliche Warnung", 5, m6c, soc=60, eingaben={"hold_block": True}, user_events=start_halten())

    def m7a(s):
        return (not s.errors and NIE_RESERVE(s) and haelt(s) and len(schrieb(s)) == 1 and len(s.notes) == 1), f"Schreibbefehle {len(schrieb(s))}, Meldungen {len(s.notes)}"

    def m7b(s):  # „seit wann“ des Akku-Modus beginnt mit dem Neustart neu, darum erst der nächste 5-Minuten-Takt (1.x B-267)
        b = schrieb(s, BLOCK)
        return (not s.errors and NIE_RESERVE(s) and haelt(s) and len(b) == 2 and at(20) <= b[1] <= at(25, 2)), \
            f"neu gesperrt um {b[1]:%H:%M:%S}" if len(b) > 1 else "nicht neu gesperrt"

    def m7c(s):
        a, e = im_wr(s, "auto"), ende_msg(s)
        ok = (not s.errors and NIE_RESERVE(s) and frei(s) and a and at(40) <= a[0] <= at(40, 3) and len(e) == 1
              and hat(e[0], ("Zeit während eines Neustarts abgelaufen", "time ran out during a restart")))
        return ok, f"gelöst um {a[0]:%H:%M:%S}" if a else "nicht gelöst"
    add("M7 Sperre: Neustart im Halten, Sperre steht", 30, m7a, soc=60, eingaben=MB, ha_aus=[(at(10), at(20))], user_events=start_halten(minuten_bis=240))
    add("M7 Sperre: Neustart im Halten, Sperre weg", 30, m7b, soc=60, eingaben=MB, ha_aus=[(at(10), at(20))], rueckfall=(at(15), True),
        user_events=start_halten(minuten_bis=240))
    add("M7 Sperre: Zeit läuft ab, während Home Assistant steht", 50, m7c, soc=60, eingaben=MB, ha_aus=[(at(10), at(40))],
        user_events=start_halten(minuten_bis=30))

    def m8(s):
        e = ende_msg(s)
        ok = (not s.errors and NIE_RESERVE(s) and s.st[HOLD] == "off" and s.st[MARKER] == "off" and s.st[STM] == "discharge_to_grid" and not schrieb(s, "auto")
              and len(e) == 1 and hat(e[0], ("„Entladen“ gewählt", "“Discharge” selected")) and [t for t, a, m in s.notes if a == "ende"][0] <= at(10, 5))
        return ok, f"Steuermodus {s.st[STM]}, Merker {s.st[MARKER]}" if e else f"nicht beendet; Schalter {s.st[HOLD]}"
    add("M8 Sperre: Entladen von Hand", 15, m8, soc=60, eingaben=MB, user_events=start_halten() + [(at(10), MODUS, "Entladen", U)])

    def m9(s):
        b = schrieb(s, BLOCK)
        return (not s.errors and NIE_RESERVE(s) and haelt(s) and len(b) == 2 and 69.9 <= s.soc <= 70.3 and not fehler(s)), f"{len(b)}-mal gesperrt, Ladestand {s.soc:.2f} %"

    def m9b(s):
        return (not s.errors and NIE_RESERVE(s) and haelt(s) and len(schrieb(s)) == 1 and len(s.notes) == 1 and s.soc >= 59.9), \
            f"Schreibbefehle {len(schrieb(s))}, Ladestand {s.soc:.2f} %"
    add("M9 Sperre: Ziel im Halten angehoben", 60, m9, soc=60, eingaben=MB, user_events=start_halten(minuten_bis=240) + [(at(10), ZIEL, "70.0", U)])
    add("M9 Sperre: Ziel im Halten gesenkt", 30, m9b, soc=60, eingaben=MB, user_events=start_halten(minuten_bis=240) + [(at(10), ZIEL, "40.0", U)])

    def m10(s):
        b = schrieb(s, BLOCK)
        waehrend = [t for t in schrieb(s) if at(10) <= t <= at(20, 5)]
        log = [m for t, m in s.logbuch if hat(m, ("Lade-Bremse", "charge brake"))]
        ok = (not s.errors and NIE_RESERVE(s) and haelt(s) and len(b) == 2 and not waehrend and at(20, 5) < b[1] <= at(25, 2) and log and not fehler(s))
        return ok, f"während der Bremse {len(waehrend)}, danach gesperrt um {b[1]:%H:%M:%S}, Logbuch {len(log)}" if len(b) > 1 else f"nicht wieder gesperrt ({len(b)})"
    add("M10 Sperre: Lade-Bremse hat Vorrang", 40, m10, soc=60, eingaben=MB, bremse=[(at(10), at(20))], user_events=start_halten(minuten_bis=240))

    def m11(s):
        return (not s.errors and not schrieb(s) and s.st[MARKER] == "off" and s.st[RES] == "50" and float(s.st[VORHER]) == 5 and len(gehalten(s)) == 1
                and hat(gehalten(s)[0], ("(Notstromreserve)", "(backup reserve)"))), f"Reserve {s.st[RES]} %, Schreibbefehle {len(schrieb(s))}"
    add("M11 Sperre gewählt, aber Ladesperre an: Notstromreserve", 5, m11, soc=60, eingaben=MB, ladesperre="on", user_events=start_halten())

    def m12(teil):
        def c(s):
            f = fehler(s)
            ok = (not s.errors and NIE_RESERVE(s) and not schrieb(s) and s.st[HOLD] == "off" and s.st.get(MARKER, "off") == "off" and len(f) == 1
                  and hat(f[0], teil) and len(s.notes) == 1 and s.st[MODUS] == "Automatik")
            return ok, f"Meldung „{f[0][:110]}“" if f else f"keine Fehlermeldung; Schalter {s.st[HOLD]}"
        return c
    add("M12 Sperre: Steuermodus nicht eingetragen", 5, m12(("nicht eingetragen", "is not set")), soc=46, storage="", eingaben=MB, user_events=start_halten())
    add("M12 Sperre: Steuermodus nicht lesbar", 5, m12(("nicht lesbar", "cannot be read")), soc=46, eingaben=MB,
        user_events=[(at(0, 30), STM, "unavailable", None)] + start_halten())
    add("M12 Sperre: Option fehlt", 5, m12(("kennt die Option", "does not know the option")), soc=46, eingaben=MB,
        optionen=["auto", "charge_from_grid", "discharge_to_grid"], user_events=start_halten())
    add("M12 Sperre: Merker-Helfer fehlt", 5, m12(("fehlt", "is missing")), soc=46, eingaben=MB, ohne=[MARKER], user_events=start_halten())
    add("M12 Sperre: Ende nicht in der Zukunft", 5, m12(("liegt nicht in der Zukunft", "is not in the future")), soc=46, eingaben=MB,
        user_events=start_halten(minuten_bis=3))

    def m13a(s):
        return (not s.errors and NIE_RESERVE(s) and frei(s) and len(im_wr(s, "auto")) == 1 and len(ende_msg(s)) == 1), \
            f"zu Ende über die Sperre: {frei(s)}, Reserve nie geschrieben: {NIE_RESERVE(s)}"

    def m13b(s):
        return (not s.errors and not schrieb(s) and s.st[MARKER] == "off" and [v for _, v in s.web] == [50, 5] and s.st[HOLD] == "off"
                and float(s.st[VORHER]) == 0), f"Reserve {[v for _, v in s.web]}, Schreibbefehle {len(schrieb(s))}"
    add("M13 Sperre: Einstellung im Halten ausgeschaltet", 30, m13a, soc=60, werte='{"s": 1}', eingaben={"backup_entities": [BACKUP]},
        user_events=start_halten(minuten_bis=20) + [(at(8), WERTE, '{"s": 0}', U)])
    add("M13 Notstromreserve: Einstellung im Halten eingeschaltet", 30, m13b, soc=60, werte='{"s": 0}', eingaben={"backup_entities": [BACKUP]},
        user_events=start_halten(minuten_bis=20) + [(at(8), WERTE, '{"s": 1}', U)])

    def m14(s):
        f = fehler(s)
        ok = (not s.errors and NIE_RESERVE(s) and s.st[HOLD] == "on" and s.st[MARKER] == "on" and len(schrieb(s, BLOCK)) >= 5 and f
              and hat(f[0], ("ließ sich nicht auf", "could not be set to")) and "charge_and_discharge_limit" in f[0] and not gehalten(s))
        return ok, f"{len(schrieb(s, BLOCK))} Versuche" if f else "keine Fehlermeldung"
    add("M14 Sperre: Auswahl zeigt etwas anderes", 4, m14, soc=60, eingaben=MB, anzeige={BLOCK: "charge_and_discharge_limit"},
        user_events=start_halten(minuten_bis=240))

    def m15(s):
        b = schrieb(s, BLOCK)
        return (not s.errors and NIE_RESERVE(s) and haelt(s) and len(b) == 2 and at(15) <= b[1] <= at(15, 2) and s.tief >= 59.7), \
            f"neu gesperrt um {b[1]:%H:%M:%S}, tiefster Stand {s.tief:.2f} %" if len(b) > 1 else "nicht neu gesperrt"
    add("M15 Sperre: von außen auf auto gestellt", 30, m15, soc=60, eingaben=MB, user_events=start_halten(minuten_bis=240) + [(at(12), STM, "auto", None)])

    def m17a(s):
        return (not s.errors and not schrieb(s) and s.st[MARKER] == "off" and s.st[RES] == "5" and float(s.st[VORHER]) == 0 and s.st[HOLD] == "off"), \
            f"Reserve am Ende {s.st[RES]} %, Schreibbefehle {len(schrieb(s))}"

    def m17b(s):  # Merker noch an, Sperre im Wechselrichter, Modbus antwortet 4 min nicht; Einstellung aus: ab 1.78.0 zuerst lösen, dann Reserve
        h = gehalten(s)
        return (not s.errors and not schrieb(s, BLOCK) and frei(s) and s.st[STM] == "auto" and [v for _, v in s.web] == [50, 5]
                and len(h) == 1 and not hat(h[0], GESPERRT)), \
            f"am Ende gelöst: {frei(s)}, Reserve {[v for _, v in s.web]}, Meldung „{(h[0] if h else '')[:60]}…“"

    def m17c(s):
        return (not s.errors and s.st[MARKER] == "off" and not s.sperre and [o for _, o in s.lh_modbus] == ["auto"] and [v for _, v in s.web] == [50, 5]
                and s.st[HOLD] == "off"), f"Auswahl {[o for _, o in s.lh_modbus]}, Reserve {[v for _, v in s.web]}"
    add("M17 Reserve noch aufzuräumen, Start mit Sperre", 30, m17a, soc=60, reserve=50, vorher=5, eingaben=MB, user_events=start_halten(minuten_bis=20))
    add("M17 Sperre noch aufzuräumen (Modbus hängt), Start mit Reserve", 30, m17b, soc=60, merker="on", eingaben={"backup_entities": [BACKUP]},
        modbus_verloren=[(at(0), at(4))], user_events=[(at(0, 20), STM, BLOCK, None)] + start_halten(minuten_bis=20))
    add("M17 Sperre noch aufzuräumen, Start mit Reserve", 30, m17c, soc=60, merker="on", eingaben={"backup_entities": [BACKUP]},
        user_events=[(at(0, 20), STM, BLOCK, None)] + start_halten(minuten_bis=20))

    def m18(s):
        a, e = im_wr(s, "auto"), ende_msg(s)
        return (not s.errors and NIE_RESERVE(s) and frei(s) and a and a[0] <= at(5, 3) and len(e) == 1 and hat(e[0], ("nachträglich gelöst", "released afterwards"))), \
            f"gelöst um {a[0]:%H:%M:%S}" if a else "nicht gelöst"
    add("M18 Sperre: liegengeblieben, der Takt räumt auf", 10, m18, soc=60, merker="on", eingaben=MB, user_events=[(at(0, 20), STM, BLOCK, None)])

    def m19(s):
        w = [o for _, o in s.lh_modbus]
        return (not s.errors and NIE_RESERVE(s) and w in ([], ["auto"]) and s.out == 100 and s.st[HOLD] == "off" and s.st[MARKER] == "off"
                and s.st[STM] == "auto" and s.st[MODUS] == "Automatik"), f"Steuermodus {s.st[STM]}, Merker {s.st[MARKER]}, Schreibbefehle {w}"
    add("M19 Sperre: aus während der Wartezeit", 30, m19, soc=46, eingaben=MB, user_events=start_halten() + [(TZ + timedelta(seconds=8), HOLD, "off", U)])
    add("M19 Sperre: Zeit abgelaufen beim Laden", 20, m19, soc=40, ziel=60, eingaben=MB, user_events=start_halten(minuten_bis=12))
    add("M19 Sperre: aus beim Laden", 20, m19, soc=40, ziel=60, eingaben=MB, user_events=start_halten() + [(at(6), HOLD, "off", U)])

    def m20(s):
        auto, b = im_wr(s, "auto", "steuerung"), im_wr(s, BLOCK)
        d = (b[0] - auto[0]).total_seconds() if auto and b else None
        return (not s.errors and NIE_RESERVE(s) and haelt(s) and d is not None and d >= 15 and len(schrieb(s)) == 1), f"Sperre {d:.0f} s nach auto" if d is not None else "keine Sperre"
    add("M20 Sperre: Start bei Entladen", 10, m20, soc=60, modus="Entladen", eingaben=MB, user_events=start_halten())

    def m21(s):
        return (not s.errors and NIE_RESERVE(s) and haelt(s) and schrieb(s) and [o for _, o in s.lh_modbus] == [BLOCK, "auto", BLOCK]), \
            f"Schreibbefehle {[o for _, o in s.lh_modbus]}"
    add("M21 Sperre: aus und gleich wieder an", 20, m21, soc=60, eingaben=MB,
        user_events=start_halten(minuten_bis=240) + [(at(10), HOLD, "off", U), (at(10, 2), HOLD, "on", U)])

    def m23(s):
        w = [o for _, o in s.lh_modbus]
        ok = not s.errors and NIE_RESERVE(s) and frei(s) and w == [BLOCK, "auto"] and s.out == 100 and len(ende_msg(s)) == 1 and not fehler(s)
        return ok, f"Schreibbefehle {w}, Entlade-Rate am Ende {s.out} %"
    add("M23 Sperre: Rückfall kurz vor dem Ende, Rate aufgeräumt", 30, m23, soc=60, eingaben=MB, rueckfall=(at(17), True),
        user_events=start_halten(minuten_bis=20))

    def m24(s):
        w = [o for _, o in s.lh_modbus]
        b = schrieb(s, BLOCK)
        return (not s.errors and NIE_RESERVE(s) and frei(s) and w == [BLOCK, "auto"] and s.out == 100 and b[0] <= at(1, 10)), \
            f"Schreibbefehle {w}, gesperrt um {b[0]:%H:%M:%S}" if b else "keine Sperre"
    add("M24 Sperre: Start, während die Kalibrierhilfe begrenzt", 30, m24, soc=60, eingaben=MB,
        user_events=[(at(0, 20), STM, "discharge_limit", None)] + start_halten(minuten_bis=20))

    add("M25 ohne Merker-Helfer: Laden bis Ziel und halten", 30, c1, soc=46, ohne=[MARKER], user_events=start_halten())
    add("M25 ohne Merker-Helfer: im Halten aus", 5, c10, soc=60, ohne=[MARKER], user_events=start_halten() + [(at(3), HOLD, "off", U)])

    # ---- 1.38.0 (B-038): Akku-Steuerung sperrt am Ziel direkt ----
    def d1(s):
        b_st, a_st = im_wr(s, BLOCK, "steuerung"), im_wr(s, "auto", "steuerung")
        h = gehalten(s)
        ok = (not s.errors and NIE_RESERVE(s) and haelt(s) and b_st and not a_st and not fehler(s) and len(h) == 1 and hat(h[0], GESPERRT)
              and s.soc >= s.peak - 1e-9 and s.soc >= 49.9 and not [p for p in s.pending if p[1] == "reset"])
        return ok, f"gesperrt von der Akku-Steuerung um {b_st[0]:%H:%M:%S}, Ladestand {s.soc:.3f} %" if b_st and h else "keine Sperre der Akku-Steuerung"
    add("D1 Akku-Steuerung 1.38.0: laden bis Ziel, direkt sperren", 30, d1, soc=46, eingaben=MB, direkt=True, user_events=start_halten())

    def d2(s):
        b_st, a_st = im_wr(s, BLOCK, "steuerung"), im_wr(s, "auto", "steuerung")
        return (not s.errors and NIE_RESERVE(s) and haelt(s) and len(b_st) == 2 and not a_st and s.soc >= 59.9 and not fehler(s)), \
            f"Sperren der Akku-Steuerung {len(b_st)}×, auto {len(a_st)}×, Ladestand {s.soc:.2f} %"
    add("D2 Akku-Steuerung 1.38.0: Ziel im Halten angehoben", 70, d2, soc=46, eingaben=dict(MB, grid_charge=True), direkt=True,
        user_events=start_halten(minuten_bis=240) + [(at(25), ZIEL, "60", U)])

    def d3(s):
        # Das erste „auto“ nach der Sperre zählt: Ab 1.79.0 (B-217) schreibt Laden & Halten zur Sicherheit rund 10 s später noch einmal „auto“
        b = im_wr(s, BLOCK) + im_wr(s, BLOCK, "steuerung")
        a = [t for t in sorted(im_wr(s, "auto") + im_wr(s, "auto", "steuerung")) if t >= max(b + [TZD])]
        return (not s.errors and NIE_RESERVE(s) and frei(s) and s.st[STM] == "auto" and s.out == 100 and a and (a[0] - TZD).total_seconds() <= 5), \
            f"gelöst {(a[0] - TZD).total_seconds():.0f} s nach der Sperre" if a else f"nicht gelöst; Steuermodus {s.st[STM]}"
    for d in (-1, 0, 1, 2):
        add(f"D3 Akku-Steuerung 1.38.0: Stromausfall {d:+d} s am Ziel", 30, d3, soc=46, eingaben=MB, direkt=True,
            user_events=start_halten() + [(TZD + timedelta(seconds=d), BACKUP, "on", None)])

    def d4(s):
        return (not s.errors and NIE_RESERVE(s) and frei(s) and s.st[STM] == "auto" and s.out == 100), f"Steuermodus {s.st[STM]}, Merker {s.st.get(MARKER)}, Rate {s.out} %"
    for d in (-1, 0, 1, 2, 30):
        add(f"D4 Akku-Steuerung 1.38.0: Schalter aus {d:+d} s am Ziel", 30, d4, soc=46, eingaben=MB, direkt=True,
            user_events=start_halten() + [(TZD + timedelta(seconds=d), HOLD, "off", U)])

    def d5(s):
        b_st = im_wr(s, BLOCK, "steuerung")
        return (not s.errors and NIE_RESERVE(s) and haelt(s) and not b_st and schrieb(s, BLOCK)), f"Sperre der Akku-Steuerung {len(b_st)}×, von Laden & Halten {len(schrieb(s, BLOCK))}×"
    add("D5 Akku-Steuerung 1.38.0: Lade-Bremse beim Ziel", 40, d5, soc=46, eingaben=MB, direkt=True,
        user_events=start_halten() + [(TZD - timedelta(seconds=5), BREMSE, "on", None), (TZD + timedelta(minutes=1), BREMSE, "off", None)])

    def d6(s):
        return (not s.errors and NIE_RESERVE(s) and haelt(s)), f"Steuermodus {s.st[STM]}, Sperre wirkt {s.sperre}, Fehler {len(fehler(s))}"
    add("D6 Akku-Steuerung 1.38.0: Modbus hängt am Ziel 5 min", 40, d6, soc=46, eingaben=MB, direkt=True,
        modbus_tot=[(TZD - timedelta(seconds=1), TZD + timedelta(minutes=5))], user_events=start_halten())

    # ---- neu (nicht im Test von 1.x): Wege, die dort fehlen ----
    def lage(s):
        return s.st[HOLD], s.st[MODUS], s.st[RES], float(s.st[VORHER])

    def k_ende(wann, sekunden, modus="Automatik", grund=("(ausgeschaltet)", "(switched off)")):
        """Über die Notstromreserve: Reserve höchstens ``sekunden`` nach ``wann`` zurück, eine Meldung, am Ende alles aufgeräumt."""
        def c(s):
            e = [(t, m) for t, a, m in s.notes if a in ("ende", "fehler")]
            zurueck = [t for t, v in s.web if v == 5]
            d = (zurueck[0] - wann).total_seconds() if zurueck else None
            ok = (not s.errors and lage(s) == ("off", modus, "5", 0) and d is not None and 0 <= d <= sekunden and len(e) == 1
                  and hat(e[0][1], grund))
            return ok, f"Lage {lage(s)}, Reserve zurück nach {d} s, Meldungen {[m[:90] for _, m in e]}"
        return c
    def keine(s):
        return not s.errors, f"Abbrüche {s.errors}"
    add("n1 Ziel im Halten angehoben (Notstromreserve): lädt nach, hält neu", 60, keine, soc=60,
        user_events=start_halten(minuten_bis=240) + [(at(10), ZIEL, "70.0", U)])
    add("n2 „Halten bis“ über die Höchstdauer gesetzt (Notstromreserve)", 10, keine, soc=60,
        user_events=start_halten(minuten_bis=240) + [(at(5), BIS, T0 + timedelta(days=5), U)])
    add("n3 „Halten bis“ über die Höchstdauer gesetzt (Sperre)", 10, keine, soc=60, eingaben=MB,
        user_events=start_halten(minuten_bis=240) + [(at(5), BIS, T0 + timedelta(days=5), U)])
    add("n4 Start mit „Halten bis“ über der Höchstdauer", 10, keine, soc=46, user_events=start_halten(minuten_bis=6 * 24 * 60))
    add("n5 Stromausfall 30 s im Halten (Notstromreserve)", 10, keine, soc=60, eingaben={"backup_entities": [BACKUP]},
        user_events=start_halten() + [(at(4), BACKUP, "on", None)])
    add("n6 Netzstatus off_grid (Sperre)", 10, keine, soc=60, eingaben={"hold_block": True, "grid_status_entities": ["sensor.netz"]},
        user_events=start_halten() + [(at(4), "sensor.netz", "off_grid", None)])
    add("n7 Neustart nach Ende (Notstromreserve)", 40, keine, soc=60, ha_aus=[(at(10), at(30))], user_events=start_halten(minuten_bis=20))
    add("n9 Akku-Leistung mit Vorzeichen „charge“", 90, keine, soc=60, eingaben=dict(MB, power_positive="charge"),
        rueckfall=(at(61), False), user_events=start_halten(minuten_bis=240))
    add("n10 Höchstdauer aus der Karte (t=1), „Halten bis“ in 2 Tagen", 10, keine, soc=60, werte='{"t": 1}',
        user_events=start_halten(minuten_bis=2 * 24 * 60))
    # aus der Fehlerprobe (Wege, die keine Spur zeigte)
    add("n11 Sperre: „Halten bis“ auf in 45 s gestellt", 10, keine, soc=60, eingaben=MB,
        user_events=start_halten(minuten_bis=240) + [(at(5), BIS, at(5, 45), U)])
    add("n12 Notstromreserve: „Halten bis“ beim Laden auf in 30 s gestellt", 10, keine, soc=40, ziel=60,
        user_events=start_halten(minuten_bis=240) + [(at(5), BIS, at(5, 30), U)])
    add("n13 Sperre: Start, Ende in 4 Minuten", 8, keine, soc=60, eingaben=MB, user_events=start_halten(minuten_bis=5))
    add("n14 Notstromreserve: Start, Ende in 4 Minuten", 8, keine, soc=60, user_events=start_halten(minuten_bis=5))
    for name, zeit in (("110 s", at(12, 51)), ("124 s", at(13, 5))):
        add(f"n15 Sperre: Abgleich {name} nach einem Moduswechsel", 20, keine, soc=60, eingaben=MB,
            user_events=start_halten(minuten_bis=240) + [(at(11), MODUS, "Laden aus Netz", U), (zeit - timedelta(seconds=1), STM, "auto", None),
                                                          (zeit, ZIEL, "55.0", U)])
    add("n16 Notstromreserve: aus durch eine andere Automation (Knopf)", 20, k_ende(at(3), 2), soc=60,
        user_events=start_halten() + [(at(3), HOLD, "off", (None, "knopf"))])
    add("n17 Notstromreserve: Zurückschreiben scheitert, Takt holt nach", 40, keine, soc=60, web_tot=[(at(4), at(30))],
        user_events=start_halten() + [(at(5), HOLD, "off", U)])
    add("n18 Notstromreserve: Halten scheitert, Takt scheitert auch", 40, keine, soc=100, ziel=100, web_tot=[(at(0), at(20))],
        user_events=start_halten(minuten_bis=240, t=at(0, 5)))
    for name, kw in (("Notstromreserve", {}), ("Sperre", {"eingaben": MB})):
        add(f"n19 {name}: Laden knapp vor dem Ziel von Hand beendet", 15, keine, soc=46, **kw,
            user_events=start_halten(minuten_bis=240) + [(at(10, 50), MODUS, "Automatik", U)])
    add("n20 ohne Halten: Laden, dann Entladen (Laden & Halten bleibt still)", 8, keine, soc=40, ziel=60,
        user_events=[(at(1), MODUS, "Laden aus Netz", U), (at(3), MODUS, "Entladen", U)])
    add("n21 Notstromreserve: „Halten bis“ beim Laden über die Höchstdauer", 10, keine, soc=40, ziel=60,
        user_events=start_halten(minuten_bis=240) + [(at(5), BIS, T0 + timedelta(days=5), U)])
    add("n22 Notstromreserve: Ziel gleich der alten Reserve (nichts nachzuholen)", 35, keine, soc=60, ziel=20, reserve=20,
        user_events=start_halten(minuten_bis=240))
    add("n23 Feineinstellung n=0: ohne Netzladen sofort halten", 10, keine, soc=40, ziel=60, werte='{"n": 0}', user_events=start_halten())
    add("n24 Notstromreserve: Start bei Entladen, Wechselrichter hängt", 10, keine, soc=60, modus="Entladen",
        modbus_tot=[(at(0, 50), at(6))], user_events=start_halten())
    add("n25 Notstromreserve: Ziel kurz nicht verfügbar", 10, keine, soc=60,
        user_events=start_halten(minuten_bis=240) + [(at(5), ZIEL, "unavailable", None), (at(6), ZIEL, "50.0", None)])

    # ---- Knöpfe und Link der Push-Meldung (ab Baustein 5) ----
    def knoepfe_ok(link):
        def c(s):
            m = [x for x in s.spur if x[1] == "meldung"]
            mit = [x for x in m if x[2] in ("start", "halten")]
            ende = [x for x in m if x[2] == "ende"]
            ok = bool(mit) and bool(ende) and all(
                len(x) == 8 and x[7] == link and x[6][0]["action"].startswith("AKKU_HALTEN_BEENDEN_")
                and x[6][0]["title"] in ("Jetzt beenden", "Stop now")
                and [k.get("uri") for k in x[6][1:]] == ([link] if link else []) for x in mit)
            ok = ok and all((len(x) == 6 or x[6] == []) and (x[7] if len(x) == 8 else "") == link for x in ende)
            return ok, f"{m!r}"[:400]
        return c
    add("n26 Meldungen mit Link: „Jetzt beenden“ und Seite, Ende ohne Knöpfe", 50, knoepfe_ok("/lovelace/akku?aks=hold"), soc=46,
        user_events=start_halten(), eingaben={"dashboard_url": "/lovelace/akku"})
    add("n27 Meldungen ohne Link: nur „Jetzt beenden“", 50, knoepfe_ok(""), soc=46, user_events=start_halten())
    # ab 1.44.6 (B-079): „aus“ zählt nur, wenn eine Person ausschaltet oder es vor „Halten bis“ geschieht
    ende10 = T0 + timedelta(minutes=10)
    for name, d, wer in (("eine Automation schaltet danach aus – zählt nicht, Takt holt nach", 30, None),
                         ("eine Automation schaltet vorher aus – zählt", -60, None),
                         ("eine Person schaltet danach aus – zählt", 30, U)):
        add(f"n28 Notstromreserve: Zurückschreiben scheitert, {name}", 25, keine, soc=60, web_tot=[(at(9), at(20))],
            user_events=start_halten(minuten_bis=10) + [(ende10 + timedelta(seconds=d), HOLD, "off", wer)])

    # ab 1.45.1 (B-085): aus und gleich wieder ein – ein Fall je geänderter Stelle des Blueprints
    def lh_aus(s):
        return [x[0] for x in s.spur if x[1] == "dienst" and x[2] == "input_boolean.turn_off" and x[3] == HOLD]

    def b085(reserve, nach=0):
        def c(s):
            w = [(int((t - T0).total_seconds()), v) for t, v in s.web]
            ok = (not lh_aus(s) and not s.errors and s.st[HOLD] == "off" and s.st[RES] == "5" and float(s.st[VORHER]) == 0
                  and [v for _, v in w] == reserve and bool(w) and w[0][0] >= nach)
            return ok, (f"Schalter {s.st[HOLD]}, Reserve {s.st[RES]} %, gemerkt {s.st[VORHER]}, Reserve geschrieben {w}, "
                        f"von Laden & Halten ausgeschaltet {lh_aus(s)}, Fehlermeldungen {len(fehler(s))}")
        return c
    # Ende-Lauf hört auf, wenn während seines Wartens wieder eingeschaltet (1.x Prüfstand B-084 Fall lw)
    add("n29 Notstromreserve: aus beim Laden, 6 s später wieder ein über dem Ziel – der neue Start hält", 12,
        b085([45, 5], nach=3 * 60 + 7), soc=46, ziel=60,
        user_events=start_halten() + [(at(3), HOLD, "off", U), (at(3, 6), ZIEL, "45.0", U), (at(3, 7), HOLD, "on", U),
                                      (at(8), HOLD, "off", U)])
    # Ende-Lauf nach „aus“ schaltet am Schluss nicht aus (1.x Prüfstand B-079 Fall 9)
    add("n29 Notstromreserve: aus, Zurückschreiben scheitert, 5 s später wieder ein – bleibt an", 12, b085([50, 50, 5]), soc=60,
        web_tot=[(at(4), at(4, 15))],
        user_events=start_halten(minuten_bis=240) + [(at(4), HOLD, "off", U), (at(4, 5), HOLD, "on", U), (at(10), HOLD, "off", U)])
    # Start liest „vorher“ frisch: das Zurückschreiben gelingt erst, nachdem wieder eingeschaltet wurde
    add("n29 Notstromreserve: aus, wieder ein, das Zurückschreiben wirkt erst danach – „vorher“ frisch", 12, b085([50, 5, 50, 5]),
        soc=60, web_dauer=30,
        user_events=start_halten(minuten_bis=240) + [(at(4), HOLD, "off", U), (at(4, 10), HOLD, "on", U), (at(10), HOLD, "off", U)])
    # Start aus der Warteschlange, Schalter schon wieder aus: beginnt nicht. Ab 1.79.1 (B-271) stellt auch der zweite Lauf „aus“ nichts mehr zurück
    add("n29 Notstromreserve: ein, aus, ein, aus in 20 s – der Start in der Warteschlange beginnt nicht", 6, b085([50, 5]),
        soc=60, web_dauer=30,
        user_events=start_halten(minuten_bis=240) + [(at(1, 10), HOLD, "off", U), (at(1, 15), HOLD, "on", U),
                                                     (at(1, 20), HOLD, "off", U)])

    # ---- ab v1.47.1 (B-088): Lade-Bremse gelöst → Entladesperre 10 s nach ihrem Merker, nicht erst im Abgleich ----
    def los(m):
        return [t for t, x in m.logbuch if hat(x, ("Lade-Bremse gelöst", "charge brake released"))]

    def b088(nach, bis_s=16, meldung=0):  # zweite Sperre „nach“ + 10…bis_s s, Logbuch, Meldungen danach
        def c(s):
            b = schrieb(s, BLOCK)
            spaeter = [n for n in s.notes if n[0] >= nach]
            ok = (not s.errors and NIE_RESERVE(s) and haelt(s) and len(b) == 2 and nach + timedelta(seconds=13) <= b[1] <= nach + timedelta(seconds=bis_s)
                  and len(los(s)) == 1 and len(spaeter) == meldung)
            return ok, (f"gesperrt um {b[1]:%H:%M:%S}, Logbuch {len(los(s))}, Meldungen danach {len(spaeter)}" if len(b) > 1
                        else f"nicht wieder gesperrt ({len(b)}), Steuermodus {s.st[STM]}")
        return c
    add("n30 Sperre: Lade-Bremse löst sich, ihr Skript schreibt 3 s danach „auto“ – Sperre 10 s nach dem Merker", 30, b088(at(20)),
        soc=60, eingaben=MB, bremse=[(at(10), at(20), 3)], user_events=start_halten(minuten_bis=240))
    add("n31 Sperre: Bremse greift in den 10 s wieder ein – Sperre erst nach dem zweiten Lösen", 35, b088(at(27)),
        soc=60, eingaben=MB, bremse=[(at(10), at(20)), (at(20, 8), at(27))], user_events=start_halten(minuten_bis=240))
    add("n32 Sperre: Bremse löst sich zur vollen Stunde – nur Logbuch, keine Meldung", 40, b088(at(30)),
        soc=60, eingaben=MB, bremse=[(at(20), at(30))], user_events=start_halten(minuten_bis=240))

    def n33(meldung):
        def c(s):
            nicht = [t for t, x in s.logbuch if hat(x, ("Entladesperre nicht gesetzt", "discharge block not set"))]
            ok = (not s.errors and NIE_RESERVE(s) and haelt(s) and len(nicht) == 1 and not los(s) and len(fehler(s)) == meldung)
            return ok, f"„nicht gesetzt“ {len(nicht)}, Fehlermeldungen {len(fehler(s))}, Steuermodus {s.st[STM]}"
        return c
    add("n33 Sperre: Bremse löst sich, Sperre scheitert (nicht :00/:30) – Logbuch, keine Meldung", 30, n33(0),
        soc=60, eingaben=MB, bremse=[(at(10), at(20))], modbus_tot=[(at(20, 5), at(24))], user_events=start_halten(minuten_bis=240))
    add("n33 Sperre: Bremse löst sich, Sperre scheitert zur vollen Stunde – Meldung", 40, n33(1),
        soc=60, eingaben=MB, bremse=[(at(20), at(30))], modbus_tot=[(at(30, 5), at(34))], user_events=start_halten(minuten_bis=240))

    def n34(s):
        return (not s.errors and not schrieb(s) and not s.notes and not s.logbuch and s.st[STM] == "auto"), \
            f"Schreibbefehle {len(schrieb(s))}, Meldungen {len(s.notes)}, Logbuch {len(s.logbuch)}"
    add("n34 ohne Halten: Bremse greift ein und löst sich – Laden & Halten bleibt still", 15, n34, soc=60, eingaben=MB,
        bremse=[(at(5), at(10))])

    def n35(s):
        return (not s.errors and NIE_RESERVE(s) and frei(s) and s.st[STM] == "auto" and not [t for t in schrieb(s, BLOCK) if t > at(15)]
                and not los(s)), f"Steuermodus {s.st[STM]}, Merker {s.st[MARKER]}, Sperren nach dem Aus {len([t for t in schrieb(s, BLOCK) if t > at(15)])}"
    add("n35 Sperre: Halten aus, während die Bremse eingreift; dann löst sie sich – keine Sperre", 30, n35, soc=60, eingaben=MB,
        bremse=[(at(10), at(20))], user_events=start_halten(minuten_bis=240) + [(at(15), HOLD, "off", U)])

    def ohne_los(s):
        return (not s.errors and not los(s)), f"Logbuch „gelöst“ {len(los(s))}"
    add("n36 Notstromreserve: Bremse löst sich – nichts", 30, ohne_los, soc=60, bremse=[(at(10), at(20))],
        user_events=start_halten(minuten_bis=240))
    add("n37 Sperre: Merker der Bremse nicht eingetragen – Sperre wie bisher im Abgleich", 30, ohne_los, soc=60,
        eingaben={**MB, "brake_active_entity": ""}, bremse=[(at(10), at(20))], user_events=start_halten(minuten_bis=240))

    def n38(s):
        return (not s.errors and NIE_RESERVE(s) and frei(s) and not los(s) and len(ende_msg(s)) == 1), \
            f"Steuermodus {s.st[STM]}, Merker {s.st[MARKER]}, Ende-Meldungen {len(ende_msg(s))}"
    add("n38 Sperre: Bremse löst sich 16 s vor „Halten bis“ – kein Setzen, Ende wie geplant", 25, n38, soc=60, eingaben=MB,
        bremse=[(at(10), at(20))], user_events=start_halten(minuten_bis=20.5))

    # aus der Fehlerprobe (Lücken, die n30–n38 nicht zeigten)
    def n39(s):
        w = [n for n in s.notes if n[0] >= at(30) and n[1] == "halten"]
        return (not s.errors and NIE_RESERVE(s) and haelt(s) and len(w) == 1), f"Meldungen „halten“ ab 16:00: {len(w)}"
    add("n39 Sperre: fällt vor der vollen Stunde weg, der Takt um :00 setzt sie neu und meldet (wie bisher)", 35, n39, soc=60,
        eingaben=MB, rueckfall=(at(28), True), user_events=start_halten(minuten_bis=240))

    def n40(s):
        e = [t for t, a, m in s.notes if a == "ende"]
        return (not s.errors and bool(e) and e[0] >= at(20, 30)), f"Ende um {e[0]:%H:%M:%S}" if e else "kein Ende"
    add("n40 Notstromreserve: Stromausfall, Bremse löst sich in seinen 30 s – Ende erst nach den 30 s", 25, n40, soc=60,
        eingaben={"backup_entities": [BACKUP]}, bremse=[(at(10), at(20, 6))],
        user_events=start_halten(minuten_bis=240) + [(at(20), BACKUP, "on", None)])

    def n41(s):  # bis v1.73.2 meldete der Takt „nachholen“ um :45 ein misslungenes Lösen; ab 1.74.0 nur noch der Abgleich
        vor = [n for n in s.notes if n[0] < at(30)]
        return (not s.errors and not vor and len(ende_msg(s)) == 1), f"Meldungen vor 16:00: {len(vor)}"
    add("n41 Sperre liegengeblieben, Modbus hängt, Bremse löst sich – Lösen scheitert, keine Meldung", 35, n41,
        soc=60, merker="on", eingaben=MB, modbus_tot=[(at(0, 30), at(30))],
        user_events=[(at(0, 20), STM, BLOCK, None), (at(6), BREMSE, "on", None), (at(7), BREMSE, "off", None)])

    def n41b(s):  # fertig zur halben Stunde: Dann meldet auch der Lauf der Lade-Bremse, dass das Lösen misslang (dazwischen „nachholen“)
        f = [t for t, a, m in s.notes if a == "fehler"]
        return (not s.errors and len(f) == 2 and f[0] < at(33) <= f[1] <= at(37)), f"Warnungen {[f'{t:%H:%M:%S}' for t in f]}"
    add("n41 Sperre … Bremse löst sich kurz vor der halben Stunde – beide Läufe melden", 40, n41b, soc=60, merker="on", eingaben=MB,
        modbus_tot=[(at(0, 30), at(45))],
        user_events=[(at(0, 20), STM, BLOCK, None), (at(6), BREMSE, "on", None), (at(29), BREMSE, "off", None)])

    def n41c(s):  # die Funktion startet um :30 neu (statt Abgleich und „nachholen“), dann nur der Lauf der Lade-Bremse, fertig in Minute 34
        f = [t for t, a, m in s.notes if a == "fehler"]
        return (not s.errors and len(f) == 2 and f[0] < at(31) and at(34) <= f[1] < at(35)), f"Warnungen {[f'{t:%H:%M:%S}' for t in f]}"
    add("n41 Sperre … Bremse löst sich, nachdem die Funktion zur halben Stunde neu startete – ihr Lauf meldet bis Minute 34", 40, n41c, soc=60, merker="on",
        eingaben=MB, modbus_tot=[(at(0, 30), at(45))], auto_aus=[(at(29, 50), at(30, 5))], neustart=[at(30, 5)],
        user_events=[(at(0, 20), STM, BLOCK, None), (at(6), BREMSE, "on", None), (at(29, 55), STM, "unavailable", None),
                     (at(30, 45), STM, BLOCK, None), (at(31, 30), BREMSE, "off", None)])

    # um :00 läuft „nachholen“ vor dem Abgleich; scheitert er, setzt der Abgleich (Minute 2) neu und meldet das (wie bisher)
    def n42(s):
        h = [n for n in s.notes if n[0] >= at(30) and n[1] == "halten"]
        f = [n for n in s.notes if n[0] >= at(30) and n[1] == "fehler"]
        return (not s.errors and NIE_RESERVE(s) and haelt(s) and len(h) == 1 and len(f) == 1), \
            f"ab 16:00 „halten“ {len(h)}, „fehler“ {len(f)}"
    add("n42 Sperre: fällt vor :00 weg, Modbus hängt bis 16:02:45 – „nachholen“ scheitert, der Abgleich setzt und meldet", 36, n42,
        soc=60, eingaben=MB, rueckfall=(at(28), True), modbus_tot=[(at(29, 58), at(32, 45))], user_events=start_halten(minuten_bis=240))
    neu_1_74(add, k_ende, lage, TZ, TZD)
    neu_1_79(add, lage)
    _b238(add)
    _b238_rand(add)
    _b251(add)
    _b271(add)
    _v180(add)
    for i in ENG:
        minuten, kw = zufall_eng(i)
        egal = _mit_lage(lambda s: True)
        add(f"e{i} zufällige Abfolge um einen Ausfall", minuten, egal, kern=egal if i == 407 else None, **kw)  # e407: wie „R in der Pause …“
    for i in ZUFALL:
        minuten, kw = zufall(i)
        add(f"r{i} zufällige Abfolge", minuten, _mit_lage(lambda s: True), **kw)
    return R


def neu_1_74(add, k_ende, lage, TZ, TZD):
    """Ab v1.74.0: B-179, B-183, B-184, B-187, B-196."""
    KNOPF = (None, "knopf", "knopf-1")  # eine andere Automation, immer derselbe Lauf

    # ---- B-187: wer schaltet aus? ----
    def bleibt(soll, meldungen=1):
        def c(s):
            e = [m for t, a, m in s.notes if a in ("ende", "fehler")]
            return (not s.errors and lage(s) == soll and len(e) == meldungen), f"Lage {lage(s)}, Meldungen {[m[:90] for m in e]}"
        return c
    neues_laden = bleibt(("off", "Laden aus Netz", "5", 0))
    add("k1 Reserve: andere Automation schaltet aus und wählt gleich „Laden aus Netz“ – das neue Laden bleibt", 5, neues_laden, soc=60, ziel=90,
        eingaben={"grid_charge": False}, user_events=start_halten() + [(at(3), HOLD, "off", KNOPF), (at(3), MODUS, "Laden aus Netz", KNOPF)])
    add("k2 Reserve: andere Automation wählt „Laden aus Netz“ und schaltet 10 s später aus – dieses Laden endet", 8, k_ende(at(3, 10), 30),
        soc=60, ziel=90, eingaben={"grid_charge": False},
        user_events=start_halten() + [(at(3), MODUS, "Laden aus Netz", KNOPF), (at(3, 10), HOLD, "off", KNOPF)])
    add("k3 Reserve: ausgeschaltet, während der Start noch wartet; 10 s danach „Laden aus Netz“ gewählt – das bleibt", 5, neues_laden, soc=60,
        ziel=90, eingaben={"grid_charge": False}, web_dauer=30,
        user_events=start_halten() + [(at(1, 5), HOLD, "off", U), (at(1, 15), MODUS, "Laden aus Netz", U)])
    add("k4 Reserve: ausgeschaltet, während der Start noch wartet; 3 s danach „Laden aus Netz“ (5 s Spielraum) – das endet", 5,
        bleibt(("off", "Automatik", "5", 0)), soc=60, ziel=90, eingaben={"grid_charge": False}, web_dauer=30,
        user_events=start_halten() + [(at(1, 5), HOLD, "off", U), (at(1, 8), MODUS, "Laden aus Netz", U)])

    def k5(s):
        return (not s.errors and lage(s) == ("on", "Automatik", "50", 5) and not fehler(s)), f"Lage {lage(s)}"
    add("k5 Reserve: andere Automation schaltet aus und gleich wieder ein – hält weiter", 8, k5, soc=60,
        user_events=start_halten() + [(at(3), HOLD, "off", KNOPF), (at(3), HOLD, "on", KNOPF)])
    add("k6 Reserve: andere Automation schaltet aus, während der Start noch auf die Reserve wartet", 8, k_ende(at(1, 30), 35), soc=60,
        web_dauer=30, user_events=start_halten() + [(at(1, 5), HOLD, "off", KNOPF)])
    add("k7 Reserve: Stromausfall, der Start hängt an der Meldung, andere Automation schaltet aus – das Laden endet", 8,
        k_ende(at(1, 20), 30), soc=40, ziel=90, eingaben={"backup_entities": [BACKUP]}, meldung_dauer=20,
        user_events=start_halten() + [(at(1), BACKUP, "on", None), (at(1, 3), HOLD, "off", KNOPF)])

    # das eigene Ausschalten zählt nicht, auch wenn ein Takt dahinter wartet – sonst käme die Meldung doppelt (B-079)
    def eigenes(modus, grund):
        def c(s):
            m = [m for t, a, m in s.notes if a in ("ende", "fehler")]
            ok = (not s.errors and s.st[HOLD] == "off" and s.st[MODUS] == modus and float(s.st[VORHER]) == 5 and len(m) == 1
                  and hat(m[0], grund) and hat(m[0], ("steht noch", "is still")))
            return ok, f"Lage {lage(s)}, Meldungen {[x[:120] for x in m]}"
        return c
    ausfall, entladen = ("Stromausfall", "power outage"), ("„Entladen“ gewählt", "“Discharge” selected")
    for name, wann in (("ein Takt wartet dahinter", at(14, 20)), ("kein Takt wartet", at(5))):
        add(f"k8 Reserve: Stromausfall, sie lässt sich nicht zurückstellen, {name} – eine Meldung", 20 if wann > at(10) else 9,
            eigenes("Automatik", ausfall), soc=60, eingaben={"backup_entities": [BACKUP]}, web_tot=[(at(2), at(60))],
            user_events=start_halten() + [(wann, BACKUP, "on", None)])
        add(f"k9 Reserve: „Entladen“ gewählt, sie lässt sich nicht zurückstellen, {name} – eine Meldung", 20 if wann > at(10) else 9,
            eigenes("Entladen", entladen), soc=40, ziel=90, reserve=5, web_tot=[(at(0), at(60))],
            user_events=start_halten() + [(at(1, 10), RES, "50", None), (wann, MODUS, "Entladen", U)])
    # jemand anderes schaltet aus, während das Ende noch auf die Reserve wartet: erledigt, keine zweite Meldung – eine Person zählt immer
    def zwei(s):
        m = [m for t, a, m in s.notes if a in ("ende", "fehler")]
        return (not s.errors and lage(s)[0] == "off" and len(m) == 2 and hat(m[0], ausfall) and hat(m[1], ("(ausgeschaltet)", "(switched off)"))), \
            f"Lage {lage(s)}, Meldungen {[x[:90] for x in m]}"
    for name, wer, check in (("eine andere Automation", KNOPF, eigenes("Automatik", ausfall)), ("eine Person", U, zwei)):
        add(f"k13 Reserve: Stromausfall, sie lässt sich nicht zurückstellen, {name} schaltet währenddessen aus", 10, check, soc=60,
            eingaben={"backup_entities": [BACKUP]}, web_tot=[(at(2), at(60))],
            user_events=start_halten() + [(at(5), BACKUP, "on", None), (at(5, 45), HOLD, "off", wer)])
    add("k14 Reserve: „Entladen“ gewählt, sie lässt sich nicht zurückstellen, eine andere Automation schaltet währenddessen aus", 10,
        eigenes("Entladen", entladen), soc=40, ziel=90, reserve=5, web_tot=[(at(0), at(60))],
        user_events=start_halten() + [(at(1, 10), RES, "50", None), (at(5), MODUS, "Entladen", U), (at(5, 45), HOLD, "off", KNOPF)])
    add("k15 Reserve: Stromausfall seit 10 s, eine andere Automation schaltet aus, kein Lauf unterwegs – zählt", 8, k_ende(at(5, 10), 2), soc=60,
        eingaben={"backup_entities": [BACKUP]}, user_events=start_halten() + [(at(5), BACKUP, "on", None), (at(5, 10), HOLD, "off", KNOPF)])
    # der Start lehnt ab und schaltet selbst wieder aus: Ein von Hand gewähltes Laden läuft weiter, die alte Reserve steht wieder (B-271)
    add("k10 Reserve: Start abgelehnt („Halten bis“ zu nah), von Hand gewähltes Laden läuft weiter", 4,
        bleibt(("off", "Laden aus Netz", "5", 0)), soc=40, ziel=90, reserve=50, vorher=5, modus="Laden aus Netz",
        user_events=start_halten(minuten_bis=4))

    def k11(s):  # der Steuermodus steht danach auf „auto“ oder „Laden“, je nachdem, wer zuletzt schrieb: das richtet die Akku-Steuerung
        e = ende_msg(s)
        return (not s.errors and frei(s) and s.st[MODUS] == "Laden aus Netz" and len(e) == 1), \
            f"Lage {lage(s)}, Steuermodus {s.st[STM]}, Merker {s.st[MARKER]}, Meldungen {len(e)}"
    add("k11 Sperre: andere Automation schaltet aus und wählt gleich „Laden aus Netz“ – das neue Laden bleibt", 6, k11, soc=60, ziel=90,
        eingaben={**MB, "grid_charge": False}, user_events=start_halten() + [(at(3), HOLD, "off", KNOPF), (at(3), MODUS, "Laden aus Netz", KNOPF)])

    def k12(s):
        e = ende_msg(s)
        return (not s.errors and frei(s) and s.st[MODUS] == "Automatik" and s.st[STM] == "auto" and len(e) == 1), \
            f"Lage {lage(s)}, Steuermodus {s.st[STM]}, Merker {s.st[MARKER]}, Meldungen {len(e)}"
    add("k12 Sperre: andere Automation wählt „Laden aus Netz“ und schaltet 10 s später aus – dieses Laden endet", 8, k12, soc=60, ziel=90,
        eingaben={**MB, "grid_charge": False},
        user_events=start_halten() + [(at(3), MODUS, "Laden aus Netz", KNOPF), (at(3, 10), HOLD, "off", KNOPF)])

    # ---- bewusste Abweichungen: Der Kern erkennt das eigene Ausschalten am Lauf, nicht am Kontext der Automation ----
    def x1_alt(s):
        zurueck = [t for t, v in s.web if v == 5]
        return bool(zurueck) and zurueck[0] >= at(15), f"Reserve zurück um {zurueck[0]:%H:%M:%S} (Takt)" if zurueck else "nie zurück"
    add("x1 Reserve: andere Automation ändert das Ziel und schaltet 2 s später aus", 20, x1_alt, kern=k_ende(at(4, 2), 2), soc=60,
        user_events=start_halten() + [(at(4), ZIEL, "45.0", KNOPF), (at(4, 2), HOLD, "off", KNOPF)])

    def x2(warnungen):
        def c(s):
            f = fehler(s)
            return (not s.errors and frei(s) and len(f) == warnungen and len(ende_msg(s)) == 1), f"Warnungen {len(f)}: {[m[:60] for m in f]}"
        return c
    add("x2 Sperre: Stromausfall, sie lässt sich nicht lösen, der Abgleich wartet schon dahinter", 28, x2(2), kern=x2(1), soc=60, eingaben=MB,
        modbus_verloren=[(at(3), at(20))], user_events=start_halten() + [(at(3, 30), BACKUP, "on", None)])

    # ---- B-179: Läufe, die gewartet haben ----
    def r1(s):
        aus = [x[0] for x in s.spur if x[1] == "dienst" and x[2] == "input_boolean.turn_off" and x[3] == HOLD]
        return (not s.errors and not aus and lage(s) == ("on", "Automatik", "50", 5)), f"Lage {lage(s)}, von Laden & Halten ausgeschaltet {aus}"
    add("r1 Reserve: wieder eingeschaltet, während sie gerade nachgeholt wird – bleibt an", 20, r1, soc=60, web_dauer=30,
        web_tot=[(at(4), at(14))], user_events=start_halten(minuten_bis=240) + [(at(5), HOLD, "off", U), (at(15, 10), HOLD, "on", U)])
    add("r2 Reserve: das Nachholen wartet noch hinter dem Ende, da schaltet jemand wieder ein – der neue Start übernimmt", 20, r1, soc=60,
        web_tot=[(at(4), at(15, 30))], user_events=start_halten(minuten_bis=240) + [(at(14), HOLD, "off", U), (at(15, 10), HOLD, "on", U)])

    def r3(s):
        oben = [t for t, v in s.web if v > 5 and t > at(10)]
        return (not s.errors and not oben and lage(s) == ("off", "Automatik", "5", 0)), f"Lage {lage(s)}, danach angehoben {len(oben)}×"
    add("r3 Reserve: ein Takt wartet hinter dem Ende bei Stromausfall – sie bleibt unten", 20, r3, soc=60, eingaben={"backup_entities": [BACKUP]},
        web_tot=[(at(14), at(15, 20))], user_events=start_halten() + [(at(14, 20), BACKUP, "on", None), (at(15, 30), RES, "5", None)])
    add("r4 Reserve: während der Wartezeit nach dem Laden ist der gemerkte Wert weg – kein Anheben", 20, r3, soc=46,
        user_events=start_halten() + [(TZ + timedelta(seconds=8), VORHER, "0.0", U), (at(19), HOLD, "off", U)])

    def r5(s):
        m = [m for t, a, m in s.notes if a == "fehler"]
        return (not s.errors and len(m) == 1 and hat(m[0], ("steht noch auf 50 % statt 5 %", "is still 50 % instead of 5 %"))
                and not hat(m[0], ("nachträglich", "afterwards"))), f"Meldungen {[x[:120] for x in m]}"
    add("r5 Reserve: Neustart, Schalter aus, sie lässt sich nicht zurückstellen – die Meldung behauptet nichts Falsches", 8, r5, soc=60,
        reserve=50, vorher=5, web_tot=[(at(0), at(60))], neustart=[at(3)])

    def r6(s):
        m = [m for t, a, m in s.notes]
        return (not s.errors and lage(s) == ("off", "Automatik", "5", 0) and len(m) == 1
                and hat(m[0], ("nachträglich wieder auf 5 %", "back to 5 % afterwards"))), f"Lage {lage(s)}, Meldungen {m}"
    add("r6 Reserve: Neustart, Schalter aus, sie lässt sich zurückstellen – „nachträglich“", 8, r6, soc=60, reserve=50, vorher=5,
        neustart=[at(3)])

    # ---- B-183: Ende, während die Akku-Steuerung noch umstellt ----
    def s1(warnungen=0, spaetestens=None):
        """Am Ende alles frei, ein Ende; solange die Sperre steht oder kommen kann, sagt keine Meldung, sie sei gelöst."""
        def c(s):
            e = [t for t, a, m in s.notes if a == "ende"]
            f = fehler(s)
            ok = (not s.errors and NIE_RESERVE(s) and frei(s) and s.st[STM] == "auto" and s.st[MODUS] == "Automatik" and len(e) == 1
                  and e[0] >= s.changed[STM] and len(f) == warnungen and (spaetestens is None or e[0] <= spaetestens))
            return ok, (f"Steuermodus {s.st[STM]} seit {s.changed[STM]:%H:%M:%S}, Merker {s.st[MARKER]}, Ende {[f'{t:%H:%M:%S}' for t in e]}, "
                        f"Warnungen {[m[:110] for m in f]}")
        return c
    ziel_erreicht = TZD - timedelta(seconds=1)
    for name, kw in (("der Schalter geht aus", {"user_events": start_halten() + [(ziel_erreicht + timedelta(seconds=2), HOLD, "off", U)]}),
                     ("eine andere Automation schaltet aus", {"user_events": start_halten() + [(ziel_erreicht + timedelta(seconds=2), HOLD, "off", KNOPF)]}),
                     ("Stromausfall", {"user_events": start_halten() + [(ziel_erreicht + timedelta(seconds=2), BACKUP, "on", None)]})):
        add(f"s1 Sperre: die direkte Sperre am Ziel kommt erst nach 25 s an, inzwischen {name}", 25, s1(), soc=46, eingaben=MB, direkt=True,
            direkt_dauer=25, **kw)
        # … und „auto“ der Akku-Steuerung geht verloren: Laden & Halten löst sie selbst
        add(f"s2 Sperre: … inzwischen {name}, die Akku-Steuerung löst sie nicht", 25, s1(), soc=46, eingaben=MB, direkt=True, direkt_dauer=25,
            steuerung_verloren=[(ziel_erreicht + timedelta(seconds=26), at(60))], **kw)
        add(f"s3 Sperre: … inzwischen {name}, danach nimmt der Wechselrichter 5 min nichts an", 30, s1(1), soc=46, eingaben=MB, direkt=True,
            direkt_dauer=25, steuerung_verloren=[(ziel_erreicht + timedelta(seconds=26), at(60))],
            modbus_verloren=[(ziel_erreicht + timedelta(seconds=20), ziel_erreicht + timedelta(minutes=5))], **kw)

    add("s1 Sperre: … der Schalter geht aus, der Steuermodus ist vor jedem neuen Wert kurz nicht verfügbar", 25, s1(), soc=46, eingaben=MB,
        direkt=True, direkt_dauer=25, flackert=("vorher", 4),  # lädt dadurch 4 s später
        user_events=start_halten() + [(ziel_erreicht + timedelta(seconds=6), HOLD, "off", U)])

    # … und gleich wieder ein: Am Ende steht die neue Sperre, der neue Start bleibt an (Wechselrichter mit 4 s, test_sperre_langsam_ha.mjs)
    def s1c(s):
        g = [t for t, a, m in s.notes if a == "halten"]
        return (not s.errors and NIE_RESERVE(s) and s.st[HOLD] == "on" and s.st[MARKER] == "on" and s.st[STM] == BLOCK
                and s.st[MODUS] == "Automatik" and len(g) == 1 and not fehler(s)), \
            f"Steuermodus {s.st[STM]} seit {s.changed[STM]:%H:%M:%S}, Merker {s.st[MARKER]}, Meldungen {len(s.notes)}"
    for nach in (2, 4, 6):
        add(f"s1 Sperre: … nach 4 s, der Schalter geht aus und {nach} s später wieder ein – die neue Sperre bleibt", 17, s1c, soc=46, eingaben=MB,
            direkt=True, direkt_dauer=4, user_events=start_halten() + [(ziel_erreicht + timedelta(seconds=2), HOLD, "off", U),
                                                                       (ziel_erreicht + timedelta(seconds=2 + nach), HOLD, "on", U)])

    def s4(s):
        f, e = fehler(s), [(t, m) for t, a, m in s.notes if a == "ende"]
        ok = (not s.errors and NIE_RESERVE(s) and s.st[HOLD] == "off" and s.st[MARKER] == "off" and not schrieb(s) and len(f) == 1
              and "charge_from_grid" in f[0] and len(e) == 1 and e[0][0] >= at(21)
              and hat(e[0][1], ("nicht mehr gesetzt (Speicher-Steuermodus „charge_from_grid“, Akku-Modus „Automatik“)",
                                "no longer set (storage control mode “charge_from_grid”, battery mode “Automatic”)")))
        return ok, f"Warnungen {len(f)}, Ende {[(f'{t:%H:%M:%S}', m[:110]) for t, m in e]}"
    for name, kw in (("Schalter aus", {"user_events": start_halten() + [(at(6), HOLD, "off", U)]}),
                     ("Zeit um", {"user_events": start_halten(minuten_bis=6, t=at(0, 5))}),
                     ("Schalter aus durch eine andere Automation", {"user_events": start_halten() + [(at(6), HOLD, "off", KNOPF)]})):
        add(f"s4 Sperre: Ende beim Laden ({name}), der Wechselrichter lädt einfach weiter – eine Warnung, nach 15 min aufgeräumt", 30, s4,
            soc=40, ziel=90, eingaben=MB, modbus_tot=[(at(5, 50), at(60))], **kw)

    def s5(s):
        return (not s.errors and NIE_RESERVE(s) and s.st[HOLD] == "on" and s.st[MARKER] == "on" and s.st[STM] == BLOCK
                and s.st[MODUS] == "Automatik" and len(gehalten(s)) == 1 and not fehler(s)), \
            f"Lage {lage(s)}, Steuermodus {s.st[STM]}, Merker {s.st[MARKER]}"
    add("s5 Sperre: kurzer Stromausfall beim Laden, sofort wieder eingeschaltet – das Ende schaltet den neuen Start nicht aus", 10, s5, soc=60,
        ziel=90, eingaben=MB, modbus_tot=[(at(5, 55), at(6, 30))],
        user_events=start_halten(minuten_bis=240) + [(at(6), BACKUP, "on", None), (at(6, 5), BACKUP, "off", None), (at(6, 8), ZIEL, "50.0", U),
                                                      (at(6, 10), HOLD, "on", U)])

    def s5b(s):
        return (not s.errors and NIE_RESERVE(s) and s.st[HOLD] == "on" and s.st[MARKER] == "on" and s.st[STM] == BLOCK), \
            f"Lage {lage(s)}, Steuermodus {s.st[STM]}, Merker {s.st[MARKER]}"
    add("s5 Sperre: Schalter aus beim Laden, Steuermodus 5 s nicht verfügbar, dabei wieder ein – der neue Start bleibt an", 10, s5b, soc=60,
        ziel=90, eingaben=MB, modbus_tot=[(at(5, 50), at(6, 40))],
        user_events=start_halten(minuten_bis=240) + [(at(5, 58), STM, "unavailable", None), (at(6), HOLD, "off", U), (at(6, 2), ZIEL, "50.0", U),
                                                      (at(6, 3), HOLD, "on", U), (at(6, 5), STM, "charge_from_grid", None)])

    # „Laden aus Netz“ steht am Wechselrichter, ohne dass die Akku-Steuerung gerade umstellt: nur 15 min nach dem Moduswechsel ein Fall
    def s14(warnungen, ab, bis):
        def c(s):
            f, e = fehler(s), [t for t, a, m in s.notes if a == "ende"]
            return (not s.errors and NIE_RESERVE(s) and s.st[HOLD] == "off" and s.st[MARKER] == "off" and len(f) == warnungen and len(e) == 1
                    and ab <= e[0] <= bis), f"Warnungen {len(f)}, Ende {[f'{t:%H:%M:%S}' for t in e]}"
        return c
    for wann, check in ((12, s14(1, at(15), at(16))), (25, s14(0, at(25), at(25, 2)))):
        add(f"s14 Sperre: der Wechselrichter lädt im Halten von selbst, Schalter aus {wann} min nach dem Moduswechsel", 32, check, soc=60,
            eingaben=MB, user_events=start_halten() + [(at(wann - 4), STM, "charge_from_grid", None), (at(wann), HOLD, "off", U)])

    def s15(s):
        e = [t for t, a, m in s.notes if a == "ende"]
        return (not s.errors and NIE_RESERVE(s) and s.st[MODUS] == "Laden aus Netz" and frei(s) and not fehler(s) and len(e) == 1
                and at(6, 20) <= e[0] <= at(6, 22)), f"Lage {lage(s)}, Merker {s.st[MARKER]}, Ende {[f'{t:%H:%M:%S}' for t in e]}"
    add("s15 Sperre: Schalter aus beim Laden, 20 s später wieder „Laden aus Netz“ gewählt – wartet nicht weiter", 10, s15, soc=40, ziel=90,
        eingaben=MB, modbus_tot=[(at(5, 50), at(60))],
        user_events=start_halten() + [(at(6), HOLD, "off", U), (at(6, 20), MODUS, "Laden aus Netz", U)])

    def s16(s):
        return (not s.errors and not schrieb(s, "auto") and s.st[MARKER] == "off" and s.st[MODUS] == "Laden aus Netz"), \
            f"Lage {lage(s)}, Merker {s.st[MARKER]}, „auto“ geschrieben {len(schrieb(s, 'auto'))}×"
    add("s16 Sperre: Merker liegengeblieben, „Laden aus Netz“ gewählt, Steuermodus auf „auto“ – schreibt nicht „auto“ nach", 8, s16, soc=40,
        ziel=90, eingaben=MB, merker="on", modus="Laden aus Netz", user_events=[(at(3), STM, "auto", None)])

    # der Steuermodus ist beim Schreiben kurz nicht verfügbar (wie bei fronius_modbus): kein Fehlalarm
    def s6(s):
        e = ende_msg(s)
        return (not s.errors and NIE_RESERVE(s) and frei(s) and s.st[STM] == "auto" and not fehler(s) and len(e) == 1
                and hat(e[0], ("Beendet (", "Ended ("))), f"Steuermodus {s.st[STM]}, Merker {s.st[MARKER]}, Meldungen {[m[:90] for m in e + fehler(s)]}"
    for wo in ("vorher", "nachher"):
        for name, sz in (("Schalter aus beim Laden", {"soc": 40, "ziel": 90, "user_events": start_halten() + [(at(6), HOLD, "off", U)]}),
                         ("Schalter aus im Halten", {"soc": 60, "user_events": start_halten() + [(at(6), HOLD, "off", U)]}),
                         ("Stromausfall beim Laden", {"soc": 40, "ziel": 90, "user_events": start_halten() + [(at(6), BACKUP, "on", None)]}),
                         ("Zeit abgelaufen", {"soc": 60, "user_events": start_halten(minuten_bis=8)})):
            add(f"s6 Sperre: Steuermodus kurz {wo} nicht verfügbar, {name} – eine Meldung, kein Fehlalarm", 14, s6, eingaben=MB,
                flackert=(wo, 4), **sz)

    def s7(s):
        f, e = [m for t, a, m in s.notes if a == "fehler"], ende_msg(s)
        ok = (not s.errors and NIE_RESERVE(s) and s.st[HOLD] == "off" and s.st[MARKER] == "off" and len(f) == 1
              and hat(f[0], ("„unavailable“ – das Entladen ist vielleicht noch gesperrt", "“unavailable” – discharging is possibly still blocked"))
              and len(e) == 1 and hat(e[0], ("steht wieder auf „auto“ – der Akku darf", "is back on “auto” – the battery may")))
        return ok, f"Merker {s.st[MARKER]}, Meldungen {[m[:150] for m in f + e]}"
    add("s7 Sperre: Steuermodus minutenlang nicht verfügbar, Schalter aus – „vielleicht noch gesperrt“, dann wieder „auto“", 25, s7, soc=60,
        eingaben=MB, user_events=start_halten() + [(at(5), STM, "unavailable", None), (at(6), HOLD, "off", U), (at(18), STM, "auto", None)])
    add("s8 Sperre: Steuermodus 10 s nicht verfügbar, dabei Schalter aus – wartet und löst dann", 12, s6, soc=60, eingaben=MB,
        user_events=start_halten() + [(at(5, 58), STM, "unavailable", None), (at(6), HOLD, "off", U), (at(6, 8), STM, BLOCK, None)])

    def s9(s):  # neu gewähltes „Laden aus Netz“ bleibt, und niemand sagt, der Akku dürfe entladen
        e = ende_msg(s)
        ok = (not s.errors and NIE_RESERVE(s) and s.st[MODUS] == "Laden aus Netz" and s.st[STM] == "charge_from_grid" and s.st[MARKER] == "off"
              and len(fehler(s)) == 1 and len(e) == 1 and not hat(e[0], ("darf wieder entladen", "may discharge again"))
              and hat(e[0], ("Akku-Modus „Laden aus Netz“", "battery mode “Charge from grid”")))
        return ok, f"Lage {lage(s)}, Steuermodus {s.st[STM]}, Merker {s.st[MARKER]}, Meldungen {[m[:110] for m in e]}"
    add("s9 Sperre: lässt sich nicht lösen, jemand wählt „Laden aus Netz“ – beim Aufräumen kein „darf wieder entladen“", 25, s9, soc=60,
        ziel=90, eingaben={**MB, "grid_charge": False}, modbus_verloren=[(at(5), at(60))],
        user_events=start_halten() + [(at(6), HOLD, "off", U), (at(9), MODUS, "Laden aus Netz", U)])

    def s10(s):
        f = [t for t, a, m in s.notes if a == "fehler"]
        return (not s.errors and len(f) == 3 and at(26) <= f[0] <= at(27) and at(60) <= f[1] <= at(66) and at(90) <= f[2] <= at(96)), \
            f"Warnungen um {[f'{t:%H:%M:%S}' for t in f]}"
    add("s10 Sperre: lässt sich lange nicht lösen – sofort gemeldet, dann nur zur halben Stunde und frühestens 10 min danach", 100, s10, soc=60,
        eingaben=MB, modbus_verloren=[(at(23, 30), at(200))], user_events=start_halten(minuten_bis=24))

    def s11(s):
        f = [(t, m) for t, a, m in s.notes if a == "fehler"]
        return (not s.errors and len(f) == 2 and f[1][0] >= at(12)), f"Warnungen {[(f'{t:%H:%M:%S}', m[:80]) for t, m in f]}"
    add("s11 Sperre: lässt sich nicht lösen, Neustart – die Warnung kommt noch einmal", 16, s11, soc=60, eingaben=MB,
        modbus_verloren=[(at(5), at(60))], ha_aus=[(at(10), at(12))], user_events=start_halten() + [(at(6), HOLD, "off", U)])

    # ---- B-184: das Setzen der Sperre misslingt gerade ----
    def s12(s):
        b, m = [t for t in schrieb(s, BLOCK) if at(1, 12) <= t <= at(6)], [x for x in s.notes if x[0] <= at(6)]
        return (not s.errors and NIE_RESERVE(s) and len(schrieb(s, BLOCK)) >= 1 and not b and not m and s.st[MODUS] == "Laden aus Netz"
                and s.st[STM] == "charge_from_grid" and s.st[HOLD] == "on" and s.st[MARKER] == "on"), \
            f"Lage {lage(s)}, Steuermodus {s.st[STM]}, Sperr-Befehle danach {len(b)}, Meldungen {len(m)}"
    for sek in (4, 15):
        add(f"s12 Sperre: „Laden aus Netz“ gewählt, {sek} s nachdem der erste Sperr-Befehl verloren ging – kein weiterer, keine Meldung", 6, s12,
            soc=60, ziel=90, eingaben={**MB, "grid_charge": False}, modbus_verloren=[(at(0), at(1, 12))],
            user_events=start_halten() + [(at(1, sek), MODUS, "Laden aus Netz", U)])

    def s12b(s):  # ab 1.79.0 (B-217) wartet das Ende dabei 10 s auf eine späte Sperre und schreibt „auto“ nach
        e = [t for t, a, m in s.notes if a == "ende"]
        return (not s.errors and NIE_RESERVE(s) and frei(s) and s.st[MODUS] == "Automatik" and not fehler(s) and len(e) == 1 and e[0] <= at(1, 20)), \
            f"Lage {lage(s)}, Merker {s.st[MARKER]}, Ende {[f'{t:%H:%M:%S}' for t in e]}"
    add("s12 Sperre: … und gleich danach ausgeschaltet – das Ende kommt sofort dran", 6, s12b, soc=60, ziel=90,
        eingaben={**MB, "grid_charge": False}, modbus_verloren=[(at(0), at(1, 12))],
        user_events=start_halten() + [(at(1, 3), MODUS, "Laden aus Netz", U), (at(1, 5), HOLD, "off", U)])

    def s13(s):
        m = [x for x in s.notes if hat(x[2], ("neuer Versuch", "retrying"))]
        return (not s.errors and NIE_RESERVE(s) and frei(s) and s.st[STM] == "auto" and not m and not gehalten(s) and len(ende_msg(s)) == 1
                and [t for t, a, _ in s.notes if a == "ende"][0] <= at(1, 24)), \
            f"Steuermodus {s.st[STM]}, Merker {s.st[MARKER]}, Meldungen {[x[2][:80] for x in s.notes]}"
    add("s13 Sperre: ausgeschaltet, während sie noch versucht wird – hört gleich auf, keine Meldung „neuer Versuch“", 6, s13, soc=60, eingaben=MB,
        modbus_verloren=[(at(0), at(1, 12))], user_events=start_halten() + [(at(1, 14), HOLD, "off", U)])

    # ---- B-196: Akku-Leistung in kW ----
    def w1(s):
        f, b = fehler(s), schrieb(s, BLOCK)
        log = [m for t, m in s.logbuch if hat(m, ("(0.4 kW)",))]
        ok = (not s.errors and NIE_RESERVE(s) and haelt(s) and len(b) == 2 and len(f) == 1 and hat(f[0], ("(0.4 kW)",)) and len(log) == 1
              and 300 <= (b[1] - s.rueckfall[0]).total_seconds() <= 310)
        return ok, f"neu geschrieben {(b[1] - s.rueckfall[0]).total_seconds():.0f} s nach dem Rückfall, Warnung „{f[0][:110] if f else ''}“" \
            if len(b) > 1 else "nicht neu geschrieben"
    add("w1 Sperre: wirkt nicht mehr, Akku-Leistung in kW – gleicher Ablauf wie M3c", 90, w1, soc=60, eingaben=MB, rueckfall=(at(61), False),
        einheit="kW", user_events=start_halten(minuten_bis=240))

    # ---- B-206 (1.78.0): Entladesperre nur für diesen Lauf (Schlüssel „e“ in den Feineinstellungen = Zustand von „Halten bis“) ----
    def e1(s):  # „e“ ist beim Start verbraucht, die Reserve nie geschrieben
        st, h = [m for t, a, m in s.notes if a == "start"], gehalten(s)
        ok = (not s.errors and NIE_RESERVE(s) and haelt(s) and not fehler(s) and s.st[WERTE] == "{}" and s.werte_log == [(at(1), "{}")]
              and s.soc >= 99.9 and len(st) == 1 and hat(st[0], ("sperrt dann das Entladen", "then blocks discharging")) and len(h) == 1
              and hat(h[0], GESPERRT) and "100 %" in h[0])
        return ok, f"Ladestand {s.soc:.2f} %, Feineinstellungen {s.st[WERTE]!r}, Meldung „{(h[0] if h else '')[:60]}…“"
    for d in (False, True):
        add(f"E1 Einmal-Sperre: laden bis 100 % und dort halten{' (direkt)' if d else ''}", 60, e1, soc=97, ziel=100, lehnt_ab=96, werte="",
            direkt=d, eingaben=AUSFALL, user_events=start_einmal(240))

    def e2(s):  # Akku schon voll: sofort gesperrt; am Ende gelöst, ohne „e“
        w = [o for _, o in s.lh_modbus]
        return (not s.errors and NIE_RESERVE(s) and frei(s) and w == [BLOCK, "auto"] and schrieb(s, BLOCK)[0] <= at(1, 2) and s.st[WERTE] == "{}"
                and s.tief >= 99.8 - 400 / 128 / 6 and s.out == 100), f"Schreibbefehle {w}, tiefster Stand {s.tief:.2f} %"
    add("E2 Einmal-Sperre: Akku voll, sofort halten, Ende", 30, e2, soc=100, ziel=100, lehnt_ab=96, werte="", eingaben=AUSFALL,
        user_events=start_einmal(20))

    def e3(reserve, werte):  # „e“ gilt nicht: über die Notstromreserve mit 95 (bzw. „o“); verbraucht ist es trotzdem, die übrigen Werte bleiben
        def c(s):
            return (not s.errors and not s.lh_modbus and s.st[MARKER] == "off" and s.st[RES] == str(reserve) and s.st[WERTE] == werte), \
                f"Reserve {s.st[RES]} % (erwartet {reserve}), Feineinstellungen {s.st[WERTE]!r}"
        return c
    add("E3 Einmal-Sperre: andere Zeit gilt nicht", 5, e3(95, '{"n":1}'), soc=100, ziel=100, werte="", eingaben=AUSFALL,
        user_events=start_einmal(e=bis_txt(60), n=1))
    add("E3 Einmal-Sperre: Ziel nicht über der Obergrenze", 5, e3(95, "{}"), soc=97, ziel=95, werte="", eingaben=AUSFALL, user_events=start_einmal())
    add("E3 Einmal-Sperre: Obergrenze 100 %", 5, e3(100, '{"o":100}'), soc=100, ziel=100, werte="", eingaben=AUSFALL,
        user_events=start_einmal(t=at(0, 5), o=100))
    add("E3 Einmal-Sperre: Ladesperre an", 5, e3(95, "{}"), soc=100, ziel=100, werte="", ladesperre="on", eingaben=AUSFALL,
        user_events=start_einmal())
    add("E3 Einmal-Sperre: Reserve noch zurückzustellen", 5, e3(95, "{}"), soc=100, ziel=100, werte="", reserve=50, vorher=5, eingaben=AUSFALL,
        user_events=start_einmal())
    add("E3 Einmal-Sperre: Unsinn im Text", 5, e3(95, '{"e":"' + bis_txt(45)), soc=100, ziel=100, werte='{"e":"' + bis_txt(45), eingaben=AUSFALL,
        user_events=start_halten())

    def e4(s):  # Obergrenze 90 („o“), Ziel 93: gesperrt; „o“ und „n“ bleiben stehen
        return (not s.errors and NIE_RESERVE(s) and haelt(s) and s.st[WERTE] == '{"n":0,"o":90}'), f"Merker {s.st[MARKER]}, Feineinstellungen {s.st[WERTE]!r}"
    add("E4 Einmal-Sperre: Obergrenze 90 %, Ziel 93 %", 5, e4, soc=93.4, ziel=93, werte="", eingaben=AUSFALL, user_events=start_einmal(n=0, o=90))

    def e5(s):  # nur für einen Lauf: ein zweiter Start mit demselben „Halten bis“ (wie ein Zeitplan) hält über die Notstromreserve
        return (not s.errors and [o for _, o in s.lh_modbus] == [BLOCK, "auto"] and s.st[MARKER] == "off" and s.st[RES] == "95" and s.st[HOLD] == "on"), \
            f"Schreibbefehle {[o for _, o in s.lh_modbus]}, Reserve {s.st[RES]} %"
    add("E5 Einmal-Sperre: zweiter Lauf mit demselben Ende", 20, e5, soc=100, ziel=100, werte="", eingaben=AUSFALL,
        user_events=start_einmal(240) + [(at(5), HOLD, "off", U), (at(10), HOLD, "on", None)])

    def e6(s):  # gleich wieder aus bzw. „Halten bis“ zu nah: verbraucht, nichts bleibt gesperrt
        return (not s.errors and NIE_RESERVE(s) and frei(s) and s.out == 100 and s.st[WERTE] == "{}"), \
            f"Schalter {s.st[HOLD]}, Steuermodus {s.st[STM]}, Feineinstellungen {s.st[WERTE]!r}"
    add("E6 Einmal-Sperre: sofort wieder aus", 5, e6, soc=100, ziel=100, werte="", eingaben=AUSFALL,
        user_events=start_einmal() + [(at(1), HOLD, "off", U)])
    add("E6 Einmal-Sperre: Ende zu nah", 5, e6, soc=100, ziel=100, werte="", eingaben=AUSFALL, user_events=start_einmal(4))

    def e7(s):  # Neustart: der Merker entscheidet, „e“ ist längst weg
        return (not s.errors and NIE_RESERVE(s) and haelt(s) and s.st[WERTE] == "{}" and s.soc >= 99.5), \
            f"Ladestand {s.soc:.2f} %, Merker {s.st[MARKER]}, Sperre wirkt {s.sperre}"
    add("E7 Einmal-Sperre: Neustart beim Laden", 60, e7, soc=95, ziel=100, werte="", eingaben=AUSFALL, ha_aus=[(at(4), at(6))],
        user_events=start_einmal(240))
    add("E7 Einmal-Sperre: Neustart im Halten", 30, e7, soc=100, ziel=100, werte="", eingaben=AUSFALL, ha_aus=[(at(10), at(14))],
        user_events=start_einmal(240))

    def e8(s):  # der Start wartet in der Schlange (das Ende davor löst noch): inzwischen geändertes „t“ bleibt, die Wahl gilt
        return (not s.errors and NIE_RESERVE(s) and haelt(s) and s.st[WERTE] == '{"t":5}' and s.werte_log[-1][0] > at(10, 6)), \
            f"verbraucht {[f'{t:%H:%M:%S}' for t, _ in s.werte_log]}, Feineinstellungen {s.st[WERTE]!r}"
    add("E8 Einmal-Sperre: Start wartet, Feineinstellung inzwischen geändert", 30, e8, soc=100, ziel=100, werte="", eingaben=AUSFALL,
        modbus_verloren=[(at(9), at(10, 40))], user_events=start_einmal(240) + [(at(10), HOLD, "off", U)] + start_einmal(240, t=at(10, 2))
        + [(at(10, 6), WERTE, json.dumps({"e": bis_txt(240), "t": 5}, separators=(",", ":")), U)])

    def e9(s):  # Merker-Helfer fehlt: startet nicht, sagt warum; „e“ verbraucht
        f = fehler(s)
        return (not s.errors and s.st[HOLD] == "off" and len(f) == 1 and MARKER in f[0] and s.st[WERTE] == "{}" and not s.web), \
            f"Meldung „{(f[0] if f else '')[:80]}…“"
    add("E9 Einmal-Sperre: Merker-Helfer fehlt", 5, e9, soc=100, ziel=100, werte="", ohne=[MARKER], eingaben=AUSFALL, user_events=start_einmal())

    # Stromausfall, Lade-Bremse, zurückgestelltes Ziel (Vollladen endet): wie mit dem Dauer-Schalter
    def e10a(s):
        a = im_wr(s, "auto")
        return (not s.errors and NIE_RESERVE(s) and frei(s) and a and a[0] <= at(10, 3)), f"gelöst um {a[0]:%H:%M:%S}" if a else "nicht gelöst"

    def e10b(s):
        b = schrieb(s, BLOCK)
        return (not s.errors and NIE_RESERVE(s) and haelt(s) and len(b) == 2), f"gesperrt um {[f'{t:%H:%M:%S}' for t in b]}, tiefster Stand {s.tief:.2f} %"

    def e10c(s):
        return (not s.errors and NIE_RESERVE(s) and haelt(s) and s.soc >= 99.9 and s.st[MODUS] == "Automatik"), f"Ladestand {s.soc:.2f} %, Ziel {s.st[ZIEL]}"
    add("E10 Einmal-Sperre: Stromausfall", 15, e10a, soc=100, ziel=100, werte="", eingaben=AUSFALL,
        user_events=start_einmal(240) + [(at(10), BACKUP, "on", None)])
    add("E10 Einmal-Sperre: Lade-Bremse greift ein", 30, e10b, soc=100, ziel=100, werte="", eingaben=AUSFALL, bremse=[(at(10), at(16))],
        user_events=start_einmal(240))
    add("E10 Einmal-Sperre: Ziel wieder auf 80 % gestellt", 30, e10c, soc=100, ziel=100, werte="", eingaben=AUSFALL,
        user_events=start_einmal(240) + [(at(10), ZIEL, "80.0", None)])

    # Am Ende lässt sich die Sperre nicht lösen (Merker bleibt an), und vor dem nächsten Versuch startet der Zeitplan über die Reserve: Der
    # Start löst die alte Sperre zuerst; nie wird sie noch einmal gesetzt. Geht es nicht, startet er nicht und sagt es.
    def zeitplan(t, ziel="60", bis=240):
        return [(t, ZIEL, ziel, None), (t, BIS, T0 + timedelta(minutes=bis), None), (t, HOLD, "on", None)]

    def e11a(s):
        return (not s.errors and len(schrieb(s, BLOCK)) == 1 and s.st[MARKER] == "off" and s.st[STM] == "auto" and s.out == 100
                and s.st[RES] == "60" and s.st[HOLD] == "on"), \
            f"gesperrt {len(schrieb(s, BLOCK))}×, Steuermodus {s.st[STM]}, Merker {s.st[MARKER]}, Reserve {s.st[RES]} %, Schalter {s.st[HOLD]}"

    def e11b(warnungen):
        def c(s):
            f = [x for x in fehler(s) if hat(x, ("vom letzten Lauf ist noch nicht gelöst", "of the last run is not released yet", "nicht lesbar", "cannot be read"))]
            return (not s.errors and len(schrieb(s, BLOCK)) == 1 and NIE_RESERVE(s) and frei(s) and s.st[STM] == "auto" and s.out == 100
                    and len(f) == 1 and len(fehler(s)) == warnungen), \
                f"gesperrt {len(schrieb(s, BLOCK))}×, Steuermodus {s.st[STM]}, Merker {s.st[MARKER]}, Warnungen {[x[:60] for x in fehler(s)]}"
        return c
    for art, wie in (("modbus_verloren", "Schreiben geht verloren"), ("modbus_tot", "nicht verfügbar")):
        add(f"E11 Einmal-Sperre: Lösen scheitert ({wie}), dann Zeitplan über die Reserve", 60, e11a, soc=100, ziel=100, werte="", eingaben=AUSFALL,
            **{art: [(at(18), at(23, 30))]}, user_events=start_einmal(20) + zeitplan(at(24)))
        # Bis 1.79.6 hielt der Blueprint das eigene Ausschalten hier für ein fremdes und warnte noch einmal („beendet“, B-277)
        add(f"E11 Einmal-Sperre: Lösen scheitert auch beim nächsten Start ({wie})", 60, e11b(2), soc=100, ziel=100, werte="",
            eingaben=AUSFALL, **{art: [(at(18), at(33))]}, user_events=start_einmal(20) + zeitplan(at(24)))
    # wie Zeitplan, Winter-Schonung und Ausgleichs-Halten schreiben: Ziel und Ende kurz vor dem Schalter (beide lösen selbst schon einen Lauf aus)
    add("E11 Einmal-Sperre: Lösen scheitert, Zeitplan schreibt Ziel und Ende vorher", 60, e11a, soc=100, ziel=100, werte="", eingaben=AUSFALL,
        modbus_verloren=[(at(18), at(25))], user_events=start_einmal(20) + zeitplan(at(23, 58))[:2] + zeitplan(at(24))[2:])

    def e11c(s):  # der Dauer-Schalter bleibt, wie er war: der neue Lauf hält weiter über die Entladesperre
        return (not s.errors and NIE_RESERVE(s) and haelt(s)), f"Steuermodus {s.st[STM]}, Merker {s.st[MARKER]}"
    add("E11 Entladesperre dauerhaft: Lösen scheitert, dann Zeitplan", 60, e11c, soc=100, ziel=100, eingaben=MB,
        modbus_verloren=[(at(18), at(23, 30))], user_events=start_halten(minuten_bis=20) + zeitplan(at(24)))

    # Wege, die im Test von 1.x fehlen: Merker vom letzten Lauf noch an, der Start hält über die Notstromreserve
    def n_reserve(auto, reserve="50"):
        def c(s):
            return (not s.errors and not fehler(s) and not schrieb(s, BLOCK) and len(schrieb(s, "auto")) == auto and s.st[MARKER] == "off"
                    and s.st[HOLD] == "on" and s.st[RES] == reserve), \
                f"„auto“ {len(schrieb(s, 'auto'))}×, Merker {s.st[MARKER]}, Reserve {s.st[RES]} %, Warnungen {[x[:80] for x in fehler(s)]}"
        return c

    def n_nicht(*texte):
        def c(s):
            f = fehler(s)
            return (not s.errors and NIE_RESERVE(s) and s.st[HOLD] == "off" and len(f) == 1 and hat(f[0], texte)), \
                f"Schalter {s.st[HOLD]}, Merker {s.st[MARKER]}, Warnungen {[x[:120] for x in f]}"
        return c
    alt = {"soc": 60, "merker": "on", "eingaben": AUSFALL}
    spaet = {**alt, "merker": "off"}  # „Halten bis“ räumt eine alte Sperre schon auf: Merker erst danach an
    add("n43 Alte Sperre: Steuermodus erst nach 40 s wieder lesbar – löst und hält über die Reserve", 4, n_reserve(1), **alt,
        user_events=[(at(0, 50), STM, "unavailable", None)] + start_halten() + [(at(1, 40), STM, "auto", None)])
    add("n44 Alte Sperre: Steuermodus nach 75 s noch nicht lesbar – startet nicht", 4, n_nicht("nicht lesbar", "cannot be read"), **spaet,
        user_events=[(at(0, 20), BIS, at(45), U), (at(0, 30), MARKER, "on", None), (at(0, 50), STM, "unavailable", None), (at(1), HOLD, "on", U), (at(2, 30), STM, "auto", None)])
    add("n45 Alte Sperre: „Automatik“, aber der Wechselrichter lädt noch – startet nicht", 4, n_nicht("„charge_from_grid“", "“charge_from_grid”"),
        **{**spaet, "ziel": 90}, modus="Laden aus Netz", modbus_tot=[(at(0, 50), at(3))],
        user_events=[(at(0, 20), BIS, at(45), U), (at(0, 30), MARKER, "on", None), (at(0, 55), MODUS, "Automatik", U), (at(1), HOLD, "on", U)])

    def n46(s):
        return (not s.errors and not fehler(s) and not s.lh_modbus and s.changed[MARKER] == at(18) and s.st[MARKER] == "off" and s.st[HOLD] == "on"), \
            f"Merker {s.st[MARKER]} seit {s.changed[MARKER]:%H:%M:%S}, Schreibbefehle {len(s.lh_modbus)}, Warnungen {[x[:80] for x in fehler(s)]}"
    add("n46 Alte Sperre: … seit über 15 min – es kommt keine Sperre mehr, der Lauf startet", 19, n46, **{**spaet, "ziel": 90}, modus="Laden aus Netz",
        modbus_tot=[(at(0, 50), at(30))],
        user_events=[(at(0, 20), BIS, at(45), U), (at(0, 30), MARKER, "on", None), (at(0, 55), MODUS, "Automatik", U), (at(17), HOLD, "on", U)])
    add("n47 Alte Sperre: inzwischen begrenzt die Lade-Bremse – schreibt nichts und hält über die Reserve", 4, n_reserve(0), **spaet,
        user_events=[(at(0, 20), BIS, at(45), U), (at(0, 30), MARKER, "on", None), (at(0, 50), STM, "pv_charge_limit", None),
                     (at(1), HOLD, "on", U)])
    def n48(s):
        return (not s.errors and not fehler(s) and not s.web and not s.lh_modbus and s.st[MARKER] == "off" and s.st[HOLD] == "on"
                and s.st[STM] == "charge_from_grid"), f"Merker {s.st[MARKER]}, Steuermodus {s.st[STM]}, Schreibbefehle {len(s.lh_modbus)}"
    add("n48 Alte Sperre: „auto“, aber der Akku-Modus steht nicht auf „Automatik“ – kein „auto“ dazwischen", 6, n48, **{**spaet, "ziel": 90},
        modbus_tot=[(at(0, 50), at(1, 5))],
        user_events=[(at(0, 20), BIS, at(45), U), (at(0, 30), MARKER, "on", None), (at(0, 55), MODUS, "Laden aus Netz", U), (at(1), HOLD, "on", U)])
    add("n49 Alte Sperre: Akku-Modus gewechselt, der Wechselrichter zeigt noch die Sperre – wartet auf die Akku-Steuerung", 6, n48, **{**spaet, "ziel": 90},
        modbus_tot=[(at(0, 50), at(1, 30))],
        user_events=[(at(0, 20), BIS, at(45), U), (at(0, 30), MARKER, "on", None), (at(0, 40), STM, BLOCK, None),
                     (at(0, 55), MODUS, "Laden aus Netz", U), (at(1), HOLD, "on", U)])

    def n50(s):
        return (not s.errors and NIE_RESERVE(s) and frei(s) and s.st[STM] == "auto" and s.werte_log == [] and not gehalten(s)[1:]), \
            f"Merker {s.st[MARKER]}, Steuermodus {s.st[STM]}, Meldungen {[(a, m[:50]) for _, a, m in s.notes]}"
    add("n50 Alte Sperre: ein und gleich wieder aus, während das Ende noch löst – nur Aufräumen", 20, n50, soc=60, eingaben=MB,
        modbus_verloren=[(at(9), at(16))], user_events=start_halten(240) + [(at(9, 30), WERTE, '{"s":0}', U), (at(10), HOLD, "off", U),
                                                                             (at(10, 2), HOLD, "on", U), (at(10, 5), HOLD, "off", U)])

    # „e“: was gilt und was nicht
    add("n51 Einmal-Sperre: „e“ ist keine Zeit – verbraucht, Reserve", 5, e3(95, '{"t":5}'), soc=100, ziel=100, werte='{"e":5,"t":5}', eingaben=AUSFALL,
        user_events=start_halten())

    def n52(s):  # Ziel bzw. Ende ändern sich, während der Start wartet: Es zählt, was gilt, wenn er drankommt
        return (not s.errors and len(schrieb(s, BLOCK)) == 1 and s.st[MARKER] == "off" and s.st[HOLD] == "on" and s.st[RES] in ("80", "95")
                and s.st[WERTE] == "{}"), f"gesperrt {len(schrieb(s, BLOCK))}×, Merker {s.st[MARKER]}, Reserve {s.st[RES]} %"
    warten = {"soc": 100, "ziel": 100, "werte": "", "eingaben": AUSFALL, "modbus_verloren": [(at(9), at(10, 40))]}
    zweimal = start_einmal(240) + [(at(10), HOLD, "off", U)] + start_einmal(240, t=at(10, 2))
    add("n52 Einmal-Sperre: Start wartet, Ziel inzwischen 80 % – über die Reserve", 30, n52, **warten, user_events=zweimal + [(at(10, 6), ZIEL, "80.0", None)])
    add("n52 Einmal-Sperre: Start wartet, „Halten bis“ inzwischen anders – über die Reserve", 30, n52, **warten,
        user_events=zweimal + [(at(10, 6), BIS, T0 + timedelta(minutes=300), U)])

    def n53(s):
        return (not s.errors and NIE_RESERVE(s) and haelt(s) and s.st[WERTE] == "{}" and s.attrs[BIS]["timestamp"] == (at(1) + timedelta(days=3)).timestamp()), \
            f"Halten bis {s.st[BIS]}, Merker {s.st[MARKER]}"
    add("n53 Einmal-Sperre: „Halten bis“ in 5 Tagen – gilt, auf 3 Tage begrenzt", 5, n53, soc=100, ziel=100, werte="", eingaben=AUSFALL,
        user_events=start_einmal(5 * 1440))

    def n54(s):  # die alte Sperre steht noch, und auch der neue Lauf soll sperren: kein „auto“ dazwischen
        a = [t for t in schrieb(s, "auto") if t >= at(25)]
        return (not s.errors and NIE_RESERVE(s) and haelt(s) and not a and s.st[WERTE] == "{}"), f"„auto“ nach dem Start {len(a)}×, Merker {s.st[MARKER]}"
    add("n54 Einmal-Sperre: Lösen scheitert, der nächste Lauf sperrt wieder – ohne Lösen dazwischen", 40, n54, soc=100, ziel=100, werte="",
        eingaben=AUSFALL, modbus_verloren=[(at(18), at(25))], user_events=start_einmal(20) + start_einmal(240, t=at(24, 5)))

    # Lücken, die beim Gegenlesen auffielen (26.12.): leere „e“, Reihenfolge der Hindernisse, Änderungen während des Lösens
    for wort in ("null", '""', "false"):
        add(f"n55 Einmal-Sperre: „e“ ist {wort} – verbraucht, Reserve", 5, e3(95, '{"t":5}'), soc=100, ziel=100, werte=f'{{"e":{wort},"t":5}}',
            eingaben=AUSFALL, user_events=start_halten())
    haengt = [(at(0, 20), BIS, at(45), U), (at(0, 30), MARKER, "on", None), (at(0, 40), STM, BLOCK, None)]
    add("n56 Alte Sperre hängt, und die Option fehlt: gemeldet wird die alte Sperre", 4, n_nicht("vom letzten Lauf ist noch nicht gelöst", "of the last run is not released yet"),
        **spaet, optionen=["auto", "charge_from_grid"], modbus_verloren=[(at(0, 40), at(4))], user_events=haengt + [(at(1), HOLD, "on", U)])
    add("n57 Alte Sperre: Steuermodus nicht mehr eingetragen – startet nicht", 4, n_nicht("nicht eingetragen", "is not set"), **spaet, storage="",
        user_events=[*haengt[:2], (at(1), HOLD, "on", U)])

    def n58(reserve, werte):  # während des Lösens geändert: gilt erst ab dem nächsten Lauf, geht aber nicht verloren
        def c(s):
            return n_reserve(2, reserve)(s)[0] and s.st[WERTE] == werte, f"Feineinstellungen {s.st[WERTE]!r}, {n_reserve(2, reserve)(s)[1]}"
        return c
    stumm = {**spaet, "werte": "", "soc": 62, "ziel": 60, "modbus_tot": [(at(0, 50), at(1, 30))]}
    for was, neu in (("„Höchste Notstromreserve“", '{"o":55}'), ("„Halten über Entladesperre“", '{"s":1}')):
        add(f"n58 Alte Sperre: {was} ändert sich während des Lösens", 5, n58("60", neu), **stumm,
            user_events=haengt + [(at(1), HOLD, "on", U), (at(1, 10), WERTE, neu, U)])
    add("n59 Alte Sperre: Ladesperre geht während des Lösens an", 5, n_reserve(2, "60"), **stumm,
        user_events=haengt + [(at(1), HOLD, "on", U), (at(1, 10), W.LADESPERRE, "on", U)])

    def n60(s):  # ab 1.79.0 (B-237) zählt, was gilt, wenn der Start drankommt: Die Reserve ist zurückgestellt, 20 s später steht die Sperre
        b = schrieb(s, BLOCK)
        return (not s.errors and not fehler(s) and haelt(s) and s.st[WERTE] == "{}" and s.st[RES] == "5" and float(s.st[VORHER]) == 0
                and [v for _, v in s.web] == [95, 5] and b and b[0] == at(10, 25)), \
            f"gesperrt {len(schrieb(s, BLOCK))}×, Merker {s.st[MARKER]}, Reserve {s.st[RES]} %, vorher {s.st[VORHER]}, Meldungen {[(a, m[:60]) for _, a, m in s.notes]}"
    add("n60 Einmal-Sperre: Start, während der Lauf davor noch die Reserve zurückstellt – sperrt danach", 20, n60, soc=100, ziel=95, werte="", eingaben=AUSFALL, web_dauer=5,
        user_events=start_halten(240) + [(at(10), HOLD, "off", U), (at(10, 1), ZIEL, "100.0", U)] + start_einmal(240, t=at(10, 2)))


def neu_1_79(add, lage):  # noqa: C901 – eine Liste von Fällen
    """Ab v1.79.0: B-214, B-216, B-217, B-237. F…, G…, J… und s17 sind die Abläufe des Tests von 1.x, n61 ff. füllen die Lücken."""
    ZU_HOCH, NICHT = ("so lange zu hoch gehalten", "held too high until then"), ("gerade NICHT gehalten", "NOT being held right now")
    NUR_ZIEL, NOCHMAL = ("Danach das Ziel noch einmal ändern", "Then change the target once more"), ("alle 15 Minuten", "every 15 minutes")
    NACH, ZIEHT = ("Nachgeholt: Hält %d %%", "Caught up: Holding %d %%"), ("Nachgezogen: Hält %d %%", "Raised: Holding %d %%")
    NUR = {"grid_charge": False}

    def hin(s):
        return [v for _, v in s.web]

    def H(bis=240, t=at(1)):
        return start_halten(minuten_bis=bis, t=t)

    def beginnt(m, muster, n):
        return any((m or "").startswith(x % n) for x in muster)

    def nachgeholt(s, n):
        return len([m for m in gehalten(s) if beginnt(m, NACH, n) or beginnt(m, ZIEHT, n)])

    # ---- B-214: die Reserve im Halten nachziehen ----
    def f1(s):
        f = fehler(s)
        return (not s.errors and s.st[RES] == "60" and hin(s) == [80, 60] and len(f) == 1 and beginnt(gehalten(s)[-1], NACH, 60)
                and hat(f[0], ZU_HOCH) and hat(f[0], NOCHMAL) and not hat(f[0], NICHT)), f"geschrieben {hin(s)}, Fehler {[m[-150:] for m in f]}"
    add("F1 Ziel gesenkt, Schreiben verloren: nachgeholt", 40, f1, soc=85, ziel=80, web_tot=[(at(5), at(9))], user_events=H() + [(at(5), ZIEL, "60.0", U)])
    add("F1 Ziel gesenkt, Schreiben verloren, nur halten: nachgeholt", 40, f1, soc=85, ziel=80, web_tot=[(at(5), at(9))], eingaben=NUR,
        user_events=H() + [(at(5), ZIEL, "60.0", U)])

    def f2(s):
        f = fehler(s)
        return (not s.errors and hin(s) == [50, 59] and len(f) == 1 and nachgeholt(s, 59) == 1 and s.soc >= 59 and hat(f[0], NICHT)
                and hat(f[0], NOCHMAL) and not hat(f[0], ZU_HOCH)), f"geschrieben {hin(s)}, Ladestand {s.soc:.1f} %, Fehler {[m[-150:] for m in f]}"
    add("F2 Ziel angehoben, Schreiben nach dem Laden verloren: nachgeholt", 40, f2, soc=58, ziel=50, web_tot=[(at(5), at(16))],
        user_events=H() + [(at(5), ZIEL, "60.0", U)])

    def nur(*werte, meldungen=None):
        def c(s):
            return (not s.errors and hin(s) == list(werte) and len(gehalten(s)) == (len(werte) if meldungen is None else meldungen)), \
                f"geschrieben {hin(s)}, Meldungen {len(gehalten(s))}, Ladestand {s.soc:.1f} %"
        return c
    add("F3 Ladestand sinkt unter die Reserve: kein Nachziehen", 235, nur(60), soc=62, ziel=60, user_events=H(),
        stand=[(at(60 * i + 40), 60 - i) for i in range(4)])

    def f4(*werte):
        def c(s):
            return nur(*werte)(s)[0] and all(beginnt(m, ZIEHT, v) for m, v in zip(gehalten(s)[1:], werte[1:])), nur(*werte)(s)[1]
        return c
    ABGEBROCHEN = [(at(8), MODUS, "Automatik", U)]
    add("F4 Laden vor dem Ziel beendet, Sonne lädt weiter: Halten zieht nach", 120, f4(52, 62, 65, 70), soc=50, ziel=70, user_events=H() + ABGEBROCHEN,
        stand=[(at(25), 54.5), (at(40), 61.4), (at(55), 62.6), (at(70), 66.0), (at(85), 75.0)])
    add("F4 nur halten, Sonne lädt weiter: bleibt beim Stand", 120, nur(39), soc=40, ziel=70, eingaben=NUR, user_events=H(),
        stand=[(at(25), 54.5), (at(70), 75.0)])
    add("F4 Sensor zeigt 3 Punkte mehr als der Wechselrichter: kein Hochschaukeln", 235, nur(50), soc=45, ziel=90, soc_versatz=3,
        user_events=H() + ABGEBROCHEN)
    add("F5 Takt mitten im Schreiben (Ziel gesenkt): ein Schreiben, eine Meldung", 40, nur(80, 60), soc=85, ziel=80, web_dauer=8,
        user_events=H() + [(at(14, 57), ZIEL, "60.0", U)])
    add("F5 Takt mitten im Warten nach dem Laden: ein Schreiben, eine Meldung", 40, nur(50), soc=49, ziel=50, web_dauer=8,
        user_events=H(t=at(9)) + [(at(14, 45), MODUS, "Automatik", U)], stand=[(at(14, 30), 50.4)])
    add("F6 Ziel nicht lesbar: nichts schreiben", 40, nur(60), soc=62, ziel=60, user_events=H() + [(at(5), ZIEL, "unavailable", None)])

    def f6b(s):
        return (not s.errors and hin(s) == [38] and s.web[0][0] == at(30) and len(fehler(s)) == 1 and beginnt(gehalten(s)[0], NACH, 38)), \
            f"geschrieben {hin(s)}, Fehler {len(fehler(s))}"
    add("F6 nur halten, erstes Anheben verloren, Ladestand beim Takt nicht lesbar: später richtig", 60, f6b, soc=40, ziel=80, eingaben=NUR,
        soc_weg=(at(14), at(17)), web_tot=[(at(0), at(5))], user_events=H())

    def f7(s):
        f = fehler(s)
        return (not s.errors and hin(s) == [50] and len(f) == 1 and hat(f[0], NUR_ZIEL) and hat(f[0], NICHT) and not hat(f[0], NOCHMAL)), \
            f"geschrieben {hin(s)}, Fehler {[m[-90:] for m in f]}"
    add("F7 nur halten, Ziel angehoben, Schreiben verloren: ehrliche Meldung", 40, f7, soc=85, ziel=50, eingaben=NUR, web_tot=[(at(5), at(9))],
        user_events=H() + [(at(5), ZIEL, "80.0", U)])

    # Grenzen: wann nachgezogen wird …
    def n61(werte, fehlt):
        def c(s):
            f = fehler(s)
            return (not s.errors and hin(s) == werte and len(f) == 1 and hat(f[0], fehlt)), f"geschrieben {hin(s)}, Fehler {[m[:170] for m in f]}"
        return c
    for ziel, check in (("59.0", n61([60], ZU_HOCH)), ("58.0", n61([60, 58], ZU_HOCH))):
        add(f"n61 Reserve: Ziel von 60 auf {ziel[:2]} gesenkt, Schreiben verloren – erst ab 2 Punkten nachgeholt", 40, check, soc=65, ziel=60,
            web_tot=[(at(5), at(9))], user_events=H() + [(at(5), ZIEL, ziel, U)])
    add("n62 Reserve: von Hand über die höchste Notstromreserve gestellt – der Takt senkt sie", 20, nur(95, 95), soc=100, ziel=100,
        user_events=H(t=at(0, 5)) + [(at(5), RES, "98", U)])
    add("n62 Reserve: von Hand 1 Punkt über der höchsten Notstromreserve – bleibt", 20, nur(95), soc=100, ziel=100,
        user_events=H(t=at(0, 5)) + [(at(5), RES, "96", U)])
    add("n63 Reserve: Ziel gesenkt, Schreiben verloren, Ladestand beim Takt nicht lesbar – gesenkt wird trotzdem", 20, nur(80, 60), soc=85, ziel=80,
        web_tot=[(at(5), at(9))], soc_weg=(at(14), at(17)), user_events=H() + [(at(5), ZIEL, "60.0", U)])
    for ziel, werte in (("4.0", (50,)), ("5.0", (50, 5))):
        add(f"n64 Reserve: Ziel auf {ziel[0]} gesenkt, Schreiben verloren – unter 5 gilt das Ziel als nicht lesbar", 20, nur(*werte), soc=60,
            web_tot=[(at(5), at(9))], user_events=H() + [(at(5), ZIEL, ziel, U)])

    # … und was gilt, wenn der Takt erst wartet: Reserve, Ladestand oder Ziel sind dann anders als beim Auslösen
    def spaeter(werte, um):
        def c(s):
            return (not s.errors and hin(s) == werte and s.web[-1][0] == um), f"geschrieben {[(f'{t:%H:%M:%S}', v) for t, v in s.web]}"
        return c
    spaet = {"soc": 60, "web_tot": [(at(14), at(15, 5))]}
    add("n65 Reserve: beim Takt nicht lesbar, wieder da, bis er drankommt – erst der nächste holt nach", 32, spaeter([50], at(30)), **spaet,
        user_events=H(t=at(14, 50)) + [(at(14, 55), RES, "unavailable", None), (at(15, 30), RES, "5", None)])
    add("n66 Reserve: nicht mehr lesbar, bis der Takt drankommt – erst der nächste holt nach", 32, spaeter([50], at(30)), **spaet,
        user_events=H(t=at(14, 50)) + [(at(15, 30), RES, "unavailable", None), (at(20), RES, "5", None)])
    add("n67 Reserve: Ziel angehoben, Schreiben verloren, Ladestand beim Takt nicht lesbar – erst der nächste holt nach", 40,
        spaeter([50, 59], at(30)), soc=58, ziel=50, web_tot=[(at(5), at(14))], soc_weg=(at(14, 30), at(17)), user_events=H() + [(at(5), ZIEL, "60.0", U)])
    for name, ziel, web, res in (("steht noch auf dem Wert von vorher", 50, [(at(14), at(15, 5))], None),
                                 ("steht zu tief", 60, [(at(14, 50), at(15, 5))], "40")):
        add(f"n68 Reserve {name}, Ladestand beim Takt nicht lesbar, dann stellt sie jemand hoch – dieser Takt lässt sie", 24,
            nur(*([] if res is None else [60]), meldungen=0 if res is None else 1), soc=62, ziel=ziel, web_tot=web, soc_weg=(at(14, 59), at(15, 2)),
            user_events=(H(t=at(14, 50)) if res is None else H() + [(at(14, 40), RES, res, U), (at(14, 50), ZIEL, "61.0", U)])
            + [(at(15, 30), RES, "90", U)])
    add("n69 Reserve: Sonne lädt weiter – unter dem Ziel erst ab 10 Punkten, die letzten 5 Punkte ab 2", 80, f4(52, 62, 65, 67), soc=50, ziel=70,
        user_events=H() + ABGEBROCHEN, stand=[(at(14), 62.9), (at(29), 64.9), (at(44), 65.9), (at(59), 66.9), (at(74), 67.9)])
    add("n70 Reserve: Ziel über der höchsten Notstromreserve – die letzten 5 Punkte zählen bis zu ihr", 20, f4(84, 90), soc=82, ziel=100,
        user_events=H() + ABGEBROCHEN, stand=[(at(14), 90.9)])
    for stand, werte in ((51.9, (50,)), (52.9, (50, 52))):
        add(f"n71 Reserve: Takt wartet hinter dem Anheben, Akku inzwischen bei {stand} % – nur ab 2 Punkten noch einmal", 25, f4(*werte), soc=48,
            ziel=53, web_dauer=8, user_events=H(t=at(9)) + [(at(14, 45), MODUS, "Automatik", U)], stand=[(at(14, 40), 50.4), (at(14, 55), stand)])

    def n72(s):
        return (not s.errors and hin(s) == [6] and beginnt(gehalten(s)[0], NACH, 6)), f"geschrieben {hin(s)}, Meldungen {gehalten(s)}"
    add("n72 Reserve: erstes Anheben um 1 Punkt verloren – nachgeholt", 20, n72, soc=6.9, ziel=50, eingaben=NUR, web_tot=[(at(0), at(5))], user_events=H())
    add("n73 Reserve: Takt wartet hinter dem Senken, Ladestand beim Auslösen nicht lesbar – hebt nicht auf das Ziel an", 25, nur(80, 55), soc=85, ziel=80, eingaben=NUR,
        web_dauer=8, stand=[(at(14, 30), 55.0)], soc_weg=(at(14, 59), at(15, 2)), user_events=H() + [(at(14, 57), ZIEL, "60.0", U)])
    add("n74 Reserve: Ziel um 1 Punkt angehoben, nur halten – gleich geschrieben", 10, nur(50, 51), soc=60, eingaben=NUR,
        user_events=H() + [(at(5), ZIEL, "51.0", U)])

    # Neustart mitten im Halten
    def n75(s):
        return (not s.errors and hin(s) == [80, 60] and s.web[-1][0] == at(12) and beginnt(gehalten(s)[-1], NACH, 60)), \
            f"geschrieben {[(f'{t:%H:%M:%S}', v) for t, v in s.web]}"
    add("n75 Reserve: Ziel gesenkt, Schreiben verloren, Neustart – gleich nachgeholt", 20, n75, soc=85, ziel=80, web_tot=[(at(5), at(9))],
        ha_aus=[(at(10), at(12))], user_events=H() + [(at(5), ZIEL, "60.0", U)])
    add("n76 Reserve: Neustart, die Sonne hat inzwischen geladen – nachgezogen", 14, f4(52, 65), soc=50, ziel=70, ha_aus=[(at(10), at(12))],
        user_events=H() + ABGEBROCHEN, stand=[(at(11), 65.9)])

    # Was die Meldung verspricht, wenn das Schreiben nicht ankommt
    def verspricht(satz, stelle=NICHT, hoch=False):
        def c(s):
            f = [m for t, a, m in s.notes if a == "fehler"][-1:]
            anderer = NUR_ZIEL if satz is NOCHMAL else NOCHMAL
            return (not s.errors and bool(f) and hat(f[0], satz) and hat(f[0], stelle) and not hat(f[0], anderer) and hat_hinweis(f[0]) == hoch), \
                f"Fehler {[m[-220:] for m in f]}"
        return c
    add("n77 Reserve: Ziel von 100 auf 97 gesenkt, der Wechselrichter lehnt ab – zu hoch, mit Hinweis auf 95 %", 20, verspricht(NOCHMAL, ZU_HOCH, True),
        soc=100, ziel=100, lehnt_ab=96, eingaben={"reserve_max": 100}, user_events=H(t=at(0, 5)) + [(at(5), RES, "100", U), (at(6), ZIEL, "97.0", U)])
    for start, ziel, stand, satz in ((80, 90, 84.5, NUR_ZIEL), (80, 90, 85.5, NOCHMAL), (50, 90, 59.5, NUR_ZIEL), (50, 90, 60.5, NOCHMAL),
                                     (85, 100, 89.5, NUR_ZIEL), (85, 100, 90.5, NOCHMAL)):
        add(f"n78 Reserve: hält {start} %, Ziel {ziel} %, Laden bei {stand} % abgebrochen, Schreiben verloren – sagt, ob der Takt es nachholt", 14,
            verspricht(satz), soc=start + 0.9, ziel=start, web_tot=[(at(5), at(14))],
            user_events=H() + [(at(5), ZIEL, f"{ziel}.0", U), (at(6, 10), MODUS, "Automatik", U)], stand=[(at(6), stand)])

    def n79(s):
        return verspricht(NOCHMAL)(s)[0] and nur(55)(s)[0], f"{verspricht(NOCHMAL)(s)[1]}, {nur(55)(s)[1]}"
    add("n79 Reserve: nur halten, noch nie angehoben, Ziel geändert – der Takt holt es nach", 20, n79, soc=60, ziel=50, eingaben=NUR,
        web_tot=[(at(0), at(9))], user_events=H() + [(at(5), ZIEL, "55.0", U)])
    add("n80 Reserve: nicht lesbar nach dem Schreiben – „NICHT gehalten“, neuer Versuch", 10, verspricht(NOCHMAL), soc=85, ziel=80, eingaben=NUR,
        web_tot=[(at(5), at(9))], user_events=H() + [(at(5), ZIEL, "60.0", U), (at(5, 30), RES, "unavailable", None), (at(9), RES, "80", None)])

    # ---- B-216: die Uhrzeit „Halten bis“ verpasst ----
    VERPASST = ("Zeit abgelaufen, nachgeholt", "missed, caught up")

    def zurueck_auf(s, n=5):
        return [t for t, v in s.web if v == n]

    def g1(spaetestens, fruehestens=at(45)):
        def c(s):
            e, z = ende_msg(s), zurueck_auf(s)
            return (not s.errors and lage(s) == ("off", "Automatik", "5", 0) and s.st[STM] == "auto" and len(z) == 1 and fruehestens <= z[0] <= spaetestens
                    and len(e) == 1 and hat(e[0], VERPASST)), f"Lage {lage(s)}, zurück um {[f'{t:%H:%M:%S}' for t in z]}, Meldungen {[m[:80] for m in e]}"
        return c
    AUS30 = [(at(29, 50), at(30, 10))]
    add("G1 Ende verpasst (neu geladen): der Takt beendet", 60, g1(at(45, 5)), soc=62, ziel=60, auto_aus=AUS30, user_events=H(30))
    add("G1 Ende verpasst beim Laden: der Takt beendet auch das Laden", 60, g1(at(47)), soc=40, ziel=80, auto_aus=AUS30, user_events=H(30))

    def g2(s):
        e = ende_msg(s)
        return (not s.errors and lage(s)[2:] == ("5", 0) and s.st[HOLD] == "off" and len(zurueck_auf(s)) == 1 and len(e) == 1
                and not hat(e[0], ("nachgeholt", "caught up"))), f"geschrieben {hin(s)}, Meldungen {[m[:60] for m in e]}"
    add("G2 Ende genau zur Viertelstunde: einmal", 60, g2, soc=62, ziel=60, web_dauer=8, user_events=H(30))
    add("G2 Ende beim Laden kurz vor der Viertelstunde: einmal", 60, g2, soc=40, ziel=80, web_dauer=8, user_events=H(29))

    def g3(s):
        return (not s.errors and lage(s)[2:] == ("5", 0) and s.st[HOLD] == "off" and len(fehler(s)) == 1 and len(ende_msg(s)) == 1), \
            f"Lage {lage(s)}, Fehler {len(fehler(s))}, beendet {len(ende_msg(s))}"
    add("G3 Ende zur Viertelstunde, Zurückschreiben scheitert: eine Warnung", 60, g3, soc=62, ziel=60, web_tot=[(at(29), at(34))], user_events=H(30))
    add("G3 Ende um 14, Zurückschreiben scheitert: eine Warnung", 60, g3, soc=62, ziel=60, web_tot=[(at(28), at(34))], user_events=H(29))
    add("G4 Ende verpasst, Zurückschreiben scheitert: eine Warnung", 90, g3, soc=62, ziel=60, auto_aus=AUS30, web_tot=[(at(44), at(49))],
        user_events=H(30))

    def g5(s):
        return (not s.errors and NIE_RESERVE(s) and frei(s) and len(ende_msg(s)) == 1), \
            f"Schalter {s.st[HOLD]}, Steuermodus {s.st[STM]}, Meldungen {len(ende_msg(s))}"
    add("G5 Entladesperre: Ende verpasst, der Takt löst", 60, g5, soc=62, ziel=60, eingaben=MB, auto_aus=AUS30, user_events=H(30))

    def g6(s):
        return (not s.errors and lage(s) == ("on", "Automatik", "60", 5) and not ende_msg(s) and len(fehler(s)) == 1 and len(gehalten(s)) == 2), \
            f"Lage {lage(s)}, beendet {len(ende_msg(s))}, Fehler {len(fehler(s))}, hält {len(gehalten(s))}"
    add("G6 Zurückschreiben scheitert, neuer Start während des Nachholens: bleibt an", 60, g6, soc=62, ziel=60, web_tot=[(at(28), at(32, 30))],
        user_events=H(29) + [(at(31, 58), BIS, at(200), U), (at(32), HOLD, "on", U)])

    def g7(s):
        return (not s.errors and lage(s) == ("off", "Automatik", "5", 0) and len(zurueck_auf(s)) == 1 and len(ende_msg(s)) == 1), \
            f"zurückgestellt um {[f'{t:%H:%M:%S}' for t in zurueck_auf(s)]}, Meldungen {len(ende_msg(s))}"
    add("G7 aus beim Laden kurz vor der Viertelstunde: einmal", 40, g7, soc=40, ziel=80, web_dauer=5, user_events=H() + [(at(14, 50), HOLD, "off", U)])
    add("G7 aus im Halten kurz vor der Viertelstunde: einmal", 40, g7, soc=85, ziel=80, web_dauer=8, user_events=H() + [(at(14, 57), HOLD, "off", U)])

    def n81(s):
        return (not s.errors and hin(s) == [50] and s.st[HOLD] == "on" and not ende_msg(s)), f"geschrieben {hin(s)}, Schalter {s.st[HOLD]}"
    add("n81 Reserve: „Halten bis“ nicht lesbar – der Takt beendet nicht", 20, n81, soc=60, auto_aus=[(at(5), at(6))],
        user_events=H() + [(at(5, 30), BIS, None, None)])
    add("n82 Reserve: Ende 1 min vor dem Takt verpasst – er beendet", 20, g1(at(15), at(15)), soc=60, auto_aus=[(at(13, 50), at(14, 10))], user_events=H(14))
    add("n82 Reserve: Ende 59 s vor dem Takt verpasst – erst der nächste beendet", 40, g1(at(30), at(30)), soc=60, auto_aus=[(at(13, 50), at(14, 10))],
        user_events=[(at(1), BIS, at(14, 1), U), (at(1), HOLD, "on", U)])
    add("n83 Reserve: Neustart, während sie nach dem Ausschalten zurückgestellt wird – einmal", 8, g7, soc=60, web_dauer=30, neustart=[at(3, 10)],
        user_events=H() + [(at(3), HOLD, "off", U)])
    add("n84 Reserve: Stromausfall kurz vor „Halten bis“ – beide Enden, eine Meldung", 25, g7, soc=60, web_dauer=30, eingaben=AUSFALL,
        user_events=H(20) + [(at(19, 40), BACKUP, "on", None)])

    def n85(s):  # von Hand ist auch der Merker weg, sonst käme der Takt hier nicht vorbei
        return (not s.errors and s.st[HOLD] == "on" and not ende_msg(s) and not s.web), f"Lage {lage(s)}, Meldungen {[m[:60] for _, _, m in s.notes]}"
    add("n85 Verpasstes Ende: „Halten bis“ verlängert, während der Takt wartet – beendet nicht", 25, n85, soc=60, eingaben=MB,
        modbus_verloren=[(at(9, 40), at(60))],
        user_events=H(14) + [(at(9, 50), STM, "auto", None), (at(12, 55), ZIEL, "55.0", U), (at(15, 10), BIS, at(240), U), (at(16), MARKER, "off", U)])

    # ---- B-237, B-085: wieder ein, während das Ende noch wartet; steht die Reserve schon auf „vorher“, gilt sie als zurückgestellt ----
    for name, extra, vorher in (("gemerkt ist nichts mehr, die Reserve steht auf 0 – nichts geschrieben", [(at(4, 5), VORHER, "0.0", U)], 0),
                                ("beides von Hand auf 7 gestellt – zählt als zurückgestellt", [(at(4, 5), VORHER, "7.0", U), (at(4, 5), RES, "7", U)], 1)):
        def n86(s, vorher=vorher):
            nullen = [x for x in s.spur if x[1] == "dienst" and x[3] == VORHER and x[4]["value"] == 0]
            return (not s.errors and s.st[HOLD] == "on" and len(nullen) == vorher), f"Lage {lage(s)}, „vorher“ {len(nullen)}× auf 0"
        add(f"n86 Reserve: aus beim Laden und wieder ein, {name}", 6, n86, soc=40, ziel=60, reserve=0,
            user_events=H() + [(at(4), HOLD, "off", U), *extra, (at(4, 7), HOLD, "on", U)])

    # ---- B-237: Der Start liest „vorher“ und die Ladesperre, wenn er drankommt ----
    def j1(s):
        return (not s.errors and haelt(s) and hin(s) == [95, 5] and s.st[RES] == "5" and float(s.st[VORHER]) == 0 and s.st[WERTE] == "{}"), \
            f"Lage {lage(s)}, geschrieben {hin(s)}, gesperrt um {[f'{t:%H:%M:%S}' for t in schrieb(s, BLOCK)]}"
    WEG = [(at(8), HOLD, "off", U)]
    voll = {"soc": 100, "ziel": 100, "werte": "", "eingaben": AUSFALL}
    add("J1 Einmal-Sperre gleich nach einem Ende über die Reserve: sperrt, wenn sie zurück ist", 30, j1, **voll, web_dauer=8,
        user_events=H() + WEG + start_einmal(240, t=at(8, 3)))

    def j2(s):
        return (not s.errors and lage(s) == ("on", "Automatik", "95", 5) and s.st[MARKER] == "off" and not s.lh_modbus), f"Lage {lage(s)}, Merker {s.st[MARKER]}"
    add("J2 Einmal-Sperre, Zurückstellen scheitert: weiter über die Reserve", 14, j2, **voll, web_dauer=8, web_tot=[(at(7), at(11))],
        user_events=H() + WEG + start_einmal(240, t=at(8, 3)))

    def j3(s):
        return (not s.errors and haelt(s) and not s.web and s.st[RES] == "5" and float(s.st[VORHER]) == 0), f"Lage {lage(s)}, geschrieben {hin(s)}"
    for n in (3, 10, 20):
        add(f"J3 beim Laden aus, {n} s später Start mit Einmal-Sperre: sperrt nach dem Laden", 70, j3, **{**voll, "soc": 85}, web_dauer=5,
            user_events=H() + [(at(4), HOLD, "off", U)] + start_einmal(200, t=at(4, n)))

    def n87(sperrt):
        def c(s):
            return (not s.errors and s.st[HOLD] == "on" and (haelt(s) if sperrt else s.st[MARKER] == "off" and s.st[RES] == "50")), \
                f"Lage {lage(s)}, Merker {s.st[MARKER]}"
        return c
    for vor, nach in (("off", "on"), ("on", "off")):
        add(f"n87 Entladesperre: der Start wartet, die Ladesperre geht inzwischen {'an – über die Reserve' if nach == 'on' else 'aus – sperrt'}", 16,
            n87(nach == "off"), soc=60, eingaben=MB, modbus_verloren=[(at(9), at(10, 40))],
            user_events=H() + [(at(10), HOLD, "off", U), (at(10, 1), W.LADESPERRE, vor, U), (at(10, 2), HOLD, "on", U), (at(10, 6), W.LADESPERRE, nach, U)])

    def n88(s):
        b = schrieb(s, BLOCK)
        return (not s.errors and haelt(s) and b[:1] == [at(1, 20)] and b[1:] == [at(15)]), f"gesperrt um {[f'{t:%H:%M:%S}' for t in b]}"
    add("n88 Entladesperre: eine Reserve ist noch gemerkt – 20 s Abstand nur beim Start", 20, n88, soc=60, eingaben=MB, vorher=5,
        user_events=[(at(0, 59), MARKER, "on", U)] + H() + [(at(12), STM, "auto", None)])
    for name, was in (("Schalter aus", (HOLD, "off", U)), ("Stromausfall", (BACKUP, "on", None))):
        add(f"n89 Entladesperre: {name} in den 20 s nach dem Zurückstellen – keine Sperre", 12, lambda s: (not s.errors and frei(s) and not schrieb(s, BLOCK),
            f"Lage {lage(s)}, gesperrt {len(schrieb(s, BLOCK))}×"), **voll, web_dauer=8, user_events=H() + WEG + start_einmal(240, t=at(8, 3)) + [(at(8, 15), *was)])

    # ---- B-217: „Entladen sperren“ der Akku-Steuerung hängt und kommt erst nach ihrem „auto“ an ----
    def s17(warnungen=0):
        def c(s):
            return (not s.errors and NIE_RESERVE(s) and frei(s) and s.out == 100 and len(ende_msg(s)) == 1 and len(fehler(s)) == warnungen), \
                f"Lage {lage(s)}, Merker {s.st[MARKER]}, geschrieben {[(f'{t:%H:%M:%S}', o) for t, o in s.lh_modbus]}, Warnungen {len(fehler(s))}"
        return c
    # 12 s: Sie kommt genau während des zweiten „auto“ an. Der Merker bleibt dann an, und der 5-Minuten-Takt löst
    for n, warnungen in ((3, 0), (8, 0), (12, 1)):
        add(f"s17 Sperre: späte Sperre {n} s nach „auto“ – wird gelöst", 40, s17(warnungen), soc=40, ziel=80, eingaben=MB, modbus_tot=[(at(20), at(20, 15))],
            spaet=[(at(20, 15 + n), BLOCK)], user_events=H(20))

    def n90(s):
        return (not s.errors and not s.web and s.st[HOLD] == "off" and len(ende_msg(s)) == 1 and hat(ende_msg(s)[0], VERPASST) and "5 %" not in ende_msg(s)[0]), \
            f"Lage {lage(s)}, Meldungen {ende_msg(s)}"
    add("n90 Reserve: Start und Ende verpasst, nichts gemerkt – der Takt schaltet nur aus", 20, n90, soc=60, user_events=H(10),
        auto_aus=[(at(0, 50), at(1, 10)), (at(9, 50), at(10, 10))])

    # ---- B-179: Stromausfall beendet, während „Ziel geändert“ oder der Takt wartet – nicht wieder anheben ----
    for was, extra in (("Ziel geändert", [(at(15, 5), ZIEL, "55.0", U)]), ("der Takt will nachholen", [(at(5), ZIEL, "55.0", U)])):
        add(f"n91 Reserve: Stromausfall beendet gerade, {was} – bleibt zurückgestellt", 25, g7, soc=60, web_dauer=30, eingaben=AUSFALL,
            web_tot=[(at(4), at(10))] if extra[0][0] == at(5) else [], user_events=H() + [*extra, (at(14, 20), BACKUP, "on", None)])

    # ---- B-214, B-237: Der Takt wartet hinter einem Schreiben, das nicht ankommt; es zählt, was beim Auslösen war UND was jetzt ist ----
    AB_1450 = [(at(14, 50), at(16, 55))]
    for was, ziel, neu, nach, extra in (("1 Punkt über dem Ziel", 61, "60.0", 60, {}), ("1 Punkt unter dem Ziel", 60, "61.0", 61, {}),
                                        ("über dem Ladestand", 60, "61.0", 58, {"eingaben": NUR, "stand": [(at(14, 40), 58.0)]})):
        add(f"n92 Reserve: beim Takt {was}, dann stellt sie jemand hoch – erst der nächste senkt sie", 32, spaeter([ziel, nach], at(30)), soc=62, ziel=ziel,
            web_tot=AB_1450, user_events=H() + [(at(14, 50), ZIEL, neu, U), (at(15, 30), RES, "90", U)], **extra)
    add("n93 Reserve: Ziel gesenkt, Schreiben verloren, dann von Hand auf 1 Punkt darüber gestellt – der Takt lässt sie", 24, nur(80, meldungen=1), soc=85,
        ziel=80, web_tot=AB_1450, user_events=H() + [(at(14, 50), ZIEL, "60.0", U), (at(15, 30), RES, "61", U)])
    add("n94 Reserve: Neustart, während der Takt nachholt – ein Schreiben, eine Meldung", 20, nur(80, 60), soc=85, ziel=80, web_dauer=8,
        web_tot=[(at(5), at(9))], neustart=[at(15, 3)], user_events=H() + [(at(5), ZIEL, "60.0", U)])

    def n95(s):
        nullen = [x for x in s.spur if x[1] == "dienst" and x[3] == VORHER and x[4]["value"] == 0]
        return (not s.errors and s.st[HOLD] == "on" and len(nullen) == 1), f"Lage {lage(s)}, „vorher“ {len(nullen)}× auf 0"
    add("n95 Reserve: Zurückstellen scheitert, der Takt wartet, von Hand beides auf 7 und wieder ein – zählt als zurückgestellt", 20, n95, soc=60,
        web_tot=[(at(14, 50), at(16, 59))],
        user_events=H() + [(at(14, 57), HOLD, "off", U), (at(15, 10), VORHER, "7.0", U), (at(15, 10), RES, "7", U), (at(15, 20), HOLD, "on", U)])


def _netz(s):
    return [b for a, b, w in s.modbus if w.startswith("steuermodus=charge_from_grid")]


def _hin(s):
    return [v for _, v in s.web]


def _weg(m, s=0, dauer=40):
    """Der Ladestand fällt 10 s vor dem Ereignis aus."""
    return (at(m, s) - timedelta(seconds=10), at(m, s) + timedelta(seconds=dauer - 10))


UNLESBAR = ("Der Ladestand ist nicht lesbar", "The state of charge cannot be read")
ENTL = ("Inzwischen wurde „Entladen“ gewählt", "“Discharge” was selected")
ABBR = ("Der Start wurde unterbrochen", "The start was interrupted")
BLEIBT = ("Es bleibt bei 50 % Notstromreserve", "The backup reserve stays at 50 %")
SPERRE_WAEHLEN = ("Dabei die Entladesperre noch einmal wählen", "Select the discharge block again")
NUR_HALTEN = {"grid_charge": False}


def _unlesbar(s):
    return [m for m in fehler(s) if hat(m, UNLESBAR)]


def _lage(s):
    return (f"Reserve {s.st[RES]}, Modus {s.st[MODUS]}, Schalter {s.st[HOLD]}, vorher {s.st[VORHER]}, Merker {s.st.get(MARKER)}, Steuermodus {s.st[STM]}, "
            f"Ladestand {s.soc:.1f} %, geschrieben {_hin(s)}, gesichert {len(s.gesichert)}×, Meldungen {[(f'{t:%H:%M:%S}', a) for t, a, _ in s.notes]}")


def _mit_lage(f):
    return lambda s: (not s.errors and bool(f(s)), _lage(s) + (f", ABBRUCH {s.errors}" if s.errors else ""))


def _b238(add):
    """Ladestand kurz nicht lesbar (1.x 1.79.0). ``K…`` und „Warten …“ sind die Abläufe des Tests von 1.x, ``k2x`` ff. füllen die Lücken."""
    def H(bis=240, t=at(1)):
        return start_halten(minuten_bis=bis, t=t)

    def nur(werte, laden=0):
        return _mit_lage(lambda s: _hin(s) == werte and len(_netz(s)) == laden and not fehler(s))
    for d in (20, 40, 150):
        add(f"K1 Ladestand {d} s weg beim Einschalten: lädt, hält dann", 80, _mit_lage(
            lambda s: len(_netz(s)) == 1 and _hin(s) == [60] and s.web[0][0] > _netz(s)[0] + timedelta(minutes=5) and s.soc >= 59.9 and not fehler(s)),
            soc=40, ziel=60, soc_weg=_weg(1, dauer=d), user_events=H())
    add("K2 Ladestand weg beim Einschalten, nur halten: hält den Ladestand", 40, nur([39]), soc=40, ziel=80, eingaben=NUR_HALTEN, soc_weg=_weg(1), user_events=H())
    add("K5 Ladestand weg beim Einschalten, Netzladen läuft schon: läuft weiter", 60, _mit_lage(
        lambda s: _hin(s) == [60] and not _netz(s) and s.soc >= 59.9 and all(b > at(25) for _, b, w in s.modbus if w == "steuermodus=auto")),
        soc=50, ziel=60, modus="Laden aus Netz", soc_weg=_weg(1), user_events=H())
    add("K2 Ladestand weg am Ende des Ladens: hält den erreichten Stand", 60, nur([52], 1), soc=50, ziel=80, soc_weg=_weg(8),
        user_events=H() + [(at(8), MODUS, "Automatik", U)])
    add("K2 Ladestand weg, Ziel im Halten angehoben: lädt nach", 60, nur([60, 70], 1), soc=62, ziel=60, soc_weg=_weg(5), user_events=H() + [(at(5), ZIEL, "70.0", U)])
    add("K2 Ladestand weg, Ziel gesenkt: senkt sofort", 6, nur([60, 50]), soc=62, ziel=60, soc_weg=(at(4), at(30)), user_events=H() + [(at(5), ZIEL, "50.0", U)])
    add("K2 Ladestand weg, Ziel gesenkt, liegt aber über der Reserve", 30, nur([40, 40]), soc=40.5, ziel=80, eingaben=NUR_HALTEN, soc_weg=_weg(5),
        user_events=H() + [(at(5), ZIEL, "70.0", U)])

    def k6(s):
        return s.st[HOLD] == "off" and not _hin(s) and not s.lh_modbus and float(s.st[VORHER]) == 0 and len(_unlesbar(s)) == 1 and len(s.notes) == 1
    for m in (9, 13):
        add(f"K6 Ladestand bleibt {m} min weg beim Einschalten: startet nicht", 40, _mit_lage(k6), soc=40, ziel=60, soc_weg=(at(0), at(m)), user_events=H())
        add(f"K6 Ladestand schon {m} min weg, dann eingeschaltet: startet nicht", 40, _mit_lage(k6), soc=40, ziel=60, soc_weg=(at(0), at(40)), user_events=H(t=at(m)))
    add("K6 Ladestand bleibt weg beim Einschalten, laufendes Netzladen bleibt", 8, _mit_lage(lambda s: k6(s) and s.st[MODUS] == "Laden aus Netz"), soc=40, ziel=60,
        modus="Laden aus Netz", soc_weg=(at(0), at(13)), user_events=H())
    add("K6 Entladesperre: Ladestand bleibt weg beim Einschalten: startet nicht", 40, _mit_lage(lambda s: k6(s) and not hat(s.notes[0][2], SPERRE_WAEHLEN)),
        soc=40, ziel=60, eingaben=MB, soc_weg=(at(0), at(13)), user_events=H())
    add("K6 Einmal-Sperre: Ladestand bleibt weg: startet nicht, sagt „Entladesperre noch einmal wählen“", 20,
        _mit_lage(lambda s: k6(s) and hat(s.notes[0][2], SPERRE_WAEHLEN)), soc=90, ziel=98, eingaben=AUSFALL, werte="", soc_weg=(at(0), at(13)), user_events=start_einmal(240))
    add("K1 Einmal-Sperre: Ladestand 40 s weg: lädt, sperrt dann", 40, _mit_lage(lambda s: NIE_RESERVE(s) and len(_netz(s)) == 1 and haelt(s) and s.soc >= 97.9),
        soc=95, ziel=98, eingaben=AUSFALL, werte="", soc_weg=_weg(1), user_events=start_einmal(240))
    add("K7 Ladestand bleibt weg am Ende des Ladens: Takt holt nach", 50, _mit_lage(lambda s: len(_unlesbar(s)) == 1 and len(_hin(s)) == 1 and 50 <= _hin(s)[0] <= 53),
        soc=50, ziel=80, soc_weg=(at(7, 50), at(20)), user_events=H() + [(at(8), MODUS, "Automatik", U)])
    add("K8 Ladestand bleibt weg, Ziel angehoben: Meldung, Reserve bleibt", 14, _mit_lage(
        lambda s: _hin(s) == [60] and len(_unlesbar(s)) == 1 and s.st[HOLD] == "on" and s.st[MODUS] == "Automatik"), soc=62, ziel=60, soc_weg=(at(4), at(40)),
        user_events=H() + [(at(5), ZIEL, "70.0", U)])
    add("K8 Entladesperre: Ladestand bleibt weg, Ziel angehoben: Meldung, hält weiter", 14, _mit_lage(
        lambda s: NIE_RESERVE(s) and len(_unlesbar(s)) == 1 and haelt(s)), soc=62, ziel=60, eingaben=MB, soc_weg=(at(4), at(40)), user_events=H() + [(at(5), ZIEL, "70.0", U)])
    add("K9 Entladesperre: Ladestand weg beim Einschalten: lädt, sperrt dann", 80, _mit_lage(
        lambda s: NIE_RESERVE(s) and len(_netz(s)) == 1 and len(schrieb(s, BLOCK)) == 1 and schrieb(s, BLOCK)[0] > _netz(s)[0] + timedelta(minutes=5) and haelt(s) and s.soc >= 59.9),
        soc=40, ziel=60, eingaben=MB, soc_weg=_weg(1), user_events=H())
    add("K9 Entladesperre: Ladestand weg, Ziel angehoben: lädt nach", 60, _mit_lage(lambda s: NIE_RESERVE(s) and len(_netz(s)) == 1 and haelt(s) and s.soc >= 69.9),
        soc=62, ziel=60, eingaben=MB, soc_weg=_weg(5), user_events=H() + [(at(5), ZIEL, "70.0", U)])
    add("K9 Entladesperre ohne Netzladen: sperrt sofort, ohne „Hält 0 %“", 20, _mit_lage(
        lambda s: NIE_RESERVE(s) and not _netz(s) and len(schrieb(s, BLOCK)) == 1 and (schrieb(s, BLOCK)[0] - at(1)).total_seconds() < 10
        and not any(" 0 %" in (m or "") for _, _, m in s.notes)), soc=40, ziel=60, eingaben=dict(MB, grid_charge=False), soc_weg=_weg(1), user_events=H())

    def k10(s):
        return not _hin(s) and s.st[HOLD] == "off" and float(s.st[VORHER]) == 0 and not s.lh_modbus and not _netz(s)
    add("K10 Warten auf den Ladestand, dabei ausgeschaltet", 30, _mit_lage(lambda s: k10(s) and not s.notes), soc=40, ziel=60, soc_weg=(at(0), at(4)),
        user_events=H() + [(at(2), HOLD, "off", U)])
    add("K10 Warten auf den Ladestand, dabei Stromausfall", 30, _mit_lage(k10), soc=40, ziel=60, eingaben=AUSFALL, soc_weg=(at(0), at(4)),
        user_events=H() + [(at(2), BACKUP, "on", None)])
    add("K10 Warten nach dem Laden, dabei „Entladen“ gewählt", 30, _mit_lage(lambda s: not _hin(s) and not fehler(s) and s.st[RES] == "5" and s.st[MODUS] == "Entladen"),
        soc=50, ziel=80, soc_weg=(at(7, 50), at(10)), user_events=H() + [(at(8), MODUS, "Automatik", U), (at(9), MODUS, "Entladen", U)])

    # ---- Während der Start auf den Ladestand wartet (0:50 bis 1:40, Start bei 1:00), passiert noch etwas ----
    def zuletzt(reserve, modus="Automatik", halten="on", texte=None, gut=lambda s: True):
        return _mit_lage(lambda s: (s.st[RES], s.st[MODUS], s.st[HOLD]) == (str(reserve), modus, halten) and (texte is None or len(s.notes) == texte)
                         and not kollision(s) and gut(s))

    def letzte(s, was):
        return bool(s.notes) and hat(s.notes[-1][2], was)
    luecke = (at(0, 50), at(1, 40))

    def warten(name, minuten, check, soc=50, soc_weg=luecke, **kw):
        add("K20 Warten beim Einschalten: " + name, minuten, check, soc=soc, soc_weg=soc_weg, **kw)
    warten("neues Ziel gilt", 60, zuletzt(60, texte=2, gut=lambda s: len(_netz(s)) == 1 and s.soc >= 59.8), ziel=40, user_events=H() + [(at(1, 20), ZIEL, "60.0", U)])
    warten("neues Ziel, nur halten: hält nur einmal", 20, zuletzt(49, texte=1), ziel=40, eingaben=NUR_HALTEN, user_events=H() + [(at(1, 20), ZIEL, "60.0", U)])
    for name, ein in (("Reserve", None), ("Entladesperre", MB)):
        for von in ("Automatik", "Laden aus Netz"):
            warten(f"„Entladen“ gewählt gilt ({name}, vorher {von})", 20, zuletzt(5, "Entladen", "off", 1, lambda s: letzte(s, ENTL) and not _netz(s)
                   and not s.lh_modbus and s.st[MARKER] == "off"), ziel=80, modus=von, eingaben=ein, user_events=H() + [(at(1, 20), MODUS, "Entladen", U)])
        warten(f"„Halten bis“ auf jetzt gestellt ({name})", 20, zuletzt(5, halten="off", texte=1, gut=lambda s: not s.web and not _netz(s) and not s.lh_modbus
               and s.notes[0][1] == "ende" and s.notes[0][0] < at(2)), ziel=80, eingaben=ein, user_events=H() + [(at(1, 20), BIS, at(1, 20), (None, "zeitplan"))])
        for was, kw in (("Automationen neu geladen", {"auto_aus": [(at(2), at(2, 5))]}), ("Home Assistant neu gestartet", {"ha_aus": [(at(2), at(3))]})):
            warten(f"{was}: gemeldet statt „läuft“ ({name})", 20, zuletzt(5, halten="off", texte=1, gut=lambda s: letzte(s, ABBR) and float(s.st[VORHER]) == 0
                   and s.st[MARKER] == "off"), ziel=80, eingaben=ein, soc_weg=(at(0, 50), at(3)), user_events=H(), **kw)
    warten("Laden endet am Ziel", 12, zuletzt(59, texte=1, gut=lambda s: len(_hin(s)) == 1 and not _netz(s)), soc=58.6, ziel=60, modus="Laden aus Netz",
           soc_weg=(at(0, 50), at(3, 20)), user_events=H() + [(at(3, 20), MODUS, "Automatik", None)])
    for name, ein in (("von Hand vor dem Ziel", None), ("bei „nur halten“", NUR_HALTEN)):
        warten(f"Laden endet {name}", 20, zuletzt(50, texte=1, gut=lambda s: len(_hin(s)) == 1 and not _netz(s)), ziel=80, modus="Laden aus Netz", eingaben=ein,
               user_events=H() + [(at(1, 39), MODUS, "Automatik", U)])
    warten("Laden endet von Hand (Entladesperre)", 20, zuletzt(5, texte=1, gut=lambda s: haelt(s) and not _netz(s)), ziel=80, modus="Laden aus Netz", eingaben=MB,
           user_events=H() + [(at(1, 39), MODUS, "Automatik", U)])
    warten("„Entladen“ lief, endet beim Warten: erst Modbus, dann die Reserve", 20, zuletzt(49, texte=1), ziel=80, modus="Entladen", eingaben=NUR_HALTEN,
           user_events=H() + [(at(1, 38), MODUS, "Automatik", U)])
    warten("„Entladen“ lief, endet beim Warten (Entladesperre)", 20, zuletzt(5, texte=1, gut=haelt), ziel=50, modus="Entladen", eingaben=dict(MB),
           user_events=H() + [(at(1, 38), MODUS, "Automatik", U)])
    warten("„Halten bis“ in 6 min, Ausfall 100 s: startet noch", 5, zuletzt(5, "Laden aus Netz", texte=1), soc=40, ziel=60, soc_weg=(at(0, 50), at(2, 30)), user_events=H(7))
    warten("„Halten bis“ in 6 min, Ausfall 100 s: startet noch (Entladesperre)", 5, zuletzt(5, "Laden aus Netz", texte=1), soc=40, ziel=60, eingaben=MB,
           soc_weg=(at(0, 50), at(2, 30)), user_events=H(7))

    # ---- Der Ladestand bleibt über 3 min weg: Es steht nur da, was auch passiert ----
    def ohne_minus(s):
        return not any("-1 %" in (m or "") for _, _, m in s.notes)
    add("K30 Nachladen endet, Ladestand bleibt weg: sagt, dass die Reserve bleibt", 40, _mit_lage(
        lambda s: _hin(s) == [50] and len(_unlesbar(s)) == 1 and hat(s.notes[-1][2], BLEIBT)), soc=50.6, ziel=50, soc_weg=(at(7, 50), at(13)),
        user_events=H() + [(at(2), ZIEL, "90.0", U), (at(8), MODUS, "Automatik", U)])
    add("K30 Laden endet, Reserve steht schon auf dem Ziel: kein Warten, keine Warnung", 20, _mit_lage(lambda s: _hin(s) == [60, 60] and not fehler(s) and ohne_minus(s)),
        soc=62, ziel=60, soc_weg=(at(7, 50), at(15)), user_events=H() + [(at(4), MODUS, "Laden aus Netz", U), (at(8), MODUS, "Automatik", U)])
    add("K30 Ziel viermal geändert im langen Ausfall: eine Meldung", 20, _mit_lage(lambda s: _hin(s) == [60] and len(_unlesbar(s)) == 1), soc=62, ziel=60,
        soc_weg=(at(4), at(34)), user_events=H() + [(at(5, 5 * i), ZIEL, str(65.0 + 5 * i), U) for i in range(4)])
    add("K30 Ziel geändert, „Halten bis“ kommt beim Warten: endet pünktlich, ohne Warnung", 15, _mit_lage(
        lambda s: _hin(s) == [60, 5] and s.web[-1][0] <= at(10, 2) and not fehler(s) and ohne_minus(s)), soc=62, ziel=60, soc_weg=(at(4), at(34)),
        user_events=H(10) + [(at(8, 30), ZIEL, "70.0", U)])
    add("K30 Ziel von 95 auf 100 % im Ausfall: lädt nach", 40, _mit_lage(lambda s: s.soc >= 98 and len(_netz(s)) == 1 and ohne_minus(s)), soc=96, ziel=95, lehnt_ab=96,
        soc_weg=(at(4, 50), at(5, 30)), user_events=H() + [(at(5), ZIEL, "100.0", U)])
    add("K30 Ende von Hand, Ladestand weg: Meldung ohne Ladestand", 20, _mit_lage(lambda s: _hin(s) == [60, 5] and not hat(s.notes[-1][2], ("Akku ", "battery "))),
        soc=62, ziel=60, soc_weg=(at(4), at(34)), user_events=H() + [(at(9), HOLD, "off", U)])
    add("K30 Entladesperre: Ende von Hand, Ladestand weg: Meldung ohne Ladestand", 20, _mit_lage(lambda s: frei(s) and " %" not in s.notes[-1][2]), soc=62, ziel=60,
        eingaben=MB, soc_weg=(at(4), at(34)), user_events=H() + [(at(9), HOLD, "off", U)])
    add("K30 „Halten bis“ kurz nicht verfügbar: hält weiter", 20, _mit_lage(lambda s: s.st[HOLD] == "on" and _hin(s) == [60] and len(s.notes) == 1), soc=62, ziel=60,
        user_events=H() + [(at(5), BIS, None, None), (at(5, 20), BIS, at(240), None)])

    # ---- Schreiben verloren: „neuer Versuch“ steht nur da, wenn der Takt es wirklich nachholt ----
    versuch, zu_hoch = ("Neuer Versuch alle 15 Minuten", "every 15 minutes"), ("zu hoch gehalten", "held too high")

    def verloren(nochmal, oben, holt):
        return _mit_lage(lambda s: len(fehler(s)) == 1 and hat(fehler(s)[0], versuch) != nochmal and hat(fehler(s)[0], zu_hoch) == oben and int(s.st[RES]) == holt)
    for name, z0, z1, kw, e in (("um 1 Punkt gesenkt", 60, 59, {}, verloren(True, True, 60)), ("um 10 Punkte gesenkt", 60, 50, {}, verloren(False, True, 50)),
                                ("unter die Dauerreserve gesenkt", 80, 70, {"reserve": 80}, verloren(False, True, 70))):
        add(f"K31 Ziel {name}, Schreiben verloren: die Meldung stimmt", 40, e, soc=85, ziel=z0, web_tot=[(at(4, 50), at(10))],
            user_events=H() + [(at(5), ZIEL, str(float(z1)), U)], **kw)
    add("K31 nur halten, Ziel angehoben, Reserve danach nicht lesbar: „Ziel noch einmal ändern“", 14, _mit_lage(
        lambda s: len(fehler(s)) == 1 and not hat(fehler(s)[0], versuch)), soc=70, ziel=60, eingaben=NUR_HALTEN, web_tot=[(at(4, 50), at(12))],
        user_events=H() + [(at(5), ZIEL, "70.0", U), (at(5, 1), RES, "unavailable", None), (at(12), RES, "60", None)])


def _b238_rand(add):
    """Randfälle rund um den Ausfall: eingereihte Läufe, letzte Minute, zwei Dinge in derselben Sekunde."""
    H = start_halten

    def rand(name, minuten, check, **kw):
        add("K40 " + name, minuten, _mit_lage(check), **kw)

    def steht(reserve, halten="on", modus="Automatik", texte=None):
        return lambda s: (s.st[RES], s.st[HOLD], s.st[MODUS]) == (str(reserve), halten, modus) and (texte is None or len(s.notes) == texte)
    rand("Merker von Hand aus, dann neues Ziel: erst der Takt sagt etwas", 14, lambda s: s.st[HOLD] == "on" and s.sperre and len(s.notes) == 1, soc=62, ziel=60, eingaben=MB,
         soc_weg=(at(4, 50), at(20)), user_events=H(240) + [(at(4), MARKER, "off", U), (at(5), ZIEL, "70.0", U)])
    rand("Entladesperre: neues Ziel wartet in der Schlange, dann fehlt der Ladestand: lädt nach", 25, lambda s: len(_netz(s)) == 1 and not _unlesbar(s), soc=62, ziel=60,
         eingaben=MB, soc_weg=(at(1, 10), at(3)), modbus_tot=[(at(0, 55), at(1, 30))], user_events=H(240) + [(at(1, 5), ZIEL, "70.0", U)])
    rand("Entladesperre lässt sich nicht lösen, neues Ziel ohne Ladestand: löst sie", 20, lambda s: frei(s) and s.modbus[-1][1] < at(14), soc=62, ziel=60, eingaben=MB,
         soc_weg=(at(13, 10), at(18)), modbus_tot=[(at(7, 50), at(13, 10))], user_events=H(240) + [(at(8), HOLD, "off", U), (at(13, 20), ZIEL, "70.0", U)])
    rand("Merker von Hand an, Laden endet ohne Ladestand: sperrt sofort", 25, lambda s: schrieb(s, BLOCK)[0] < at(9), soc=50, ziel=80, soc_weg=(at(7, 50), at(9, 30)),
         user_events=H(240) + [(at(7), MARKER, "on", U), (at(8), MODUS, "Automatik", U)])
    rand("nur halten, neues Ziel über der Höchstreserve: keine Warnung", 14, lambda s: _hin(s)[:1] == [95] and not _unlesbar(s), soc=97.5, ziel=96, eingaben=NUR_HALTEN,
         lehnt_ab=96, soc_weg=(at(4, 50), at(14)), user_events=H(240) + [(at(5), ZIEL, "100.0", U)])
    rand("neues Ziel, beim Warten „Laden aus Netz“ und zurück: eine Warnung", 14, lambda s: steht(60)(s) and len(_unlesbar(s)) == 1, soc=62, ziel=60, soc_weg=(at(4, 50), at(14)),
         user_events=H(240) + [(at(5), ZIEL, "70.0", U), (at(5, 50), MODUS, "Laden aus Netz", U), (at(6, 40), MODUS, "Automatik", U)])
    rand("Laden endet beim Warten, die Reserve steht schon da: meldet, dass es hält", 14, steht(50, texte=1), soc=50, ziel=80, modus="Laden aus Netz", reserve=50,
         soc_weg=(at(0, 50), at(1, 40)), user_events=H(240) + [(at(1, 39), MODUS, "Automatik", U)])
    rand("aus und wieder ein, „Laden aus Netz“ endet in der Schlange: lädt trotzdem", 40, lambda s: s.st[HOLD] == "on" and s.st[MODUS] == "Laden aus Netz" and s.soc > 50, soc=40, ziel=60, web_dauer=40,
         user_events=H(240) + [(at(4), HOLD, "off", U), (at(4, 3), HOLD, "on", U), (at(4, 6), MODUS, "Laden aus Netz", U), (at(4, 10), MODUS, "Automatik", U)])
    rand("Entladesperre: Ladestand kommt genau in der letzten Minute zurück", 14, frei, soc=62, ziel=60, eingaben=MB, soc_weg=(at(7, 50), at(9)),
         user_events=H(10) + [(at(8), ZIEL, "70.0", U)])
    rand("beim Warten zugleich ausgeschaltet und „Entladen“: keine Meldung", 14, steht(5, "off", "Entladen", 0), soc=40, ziel=60, soc_weg=(at(0, 50), at(6)),
         user_events=H(240) + [(at(1, 20), HOLD, "off", U), (at(1, 20), MODUS, "Entladen", U)])
    rand("„vorher“ im Takt nicht lesbar: hält weiter", 25, steht(60, texte=1), soc=62, ziel=60,
         user_events=H(240) + [(at(14, 50), VORHER, "unavailable", None), (at(15, 20), VORHER, "5.0", None)])
    rand("im Takt eingeschaltet, gleich danach „Halten bis“ auf jetzt: endet, nicht „unterbrochen“", 25, lambda s: steht(5, "off", texte=1)(s) and not hat(s.notes[0][2], ABBR),
         soc=62, ziel=60, soc_weg=(at(14, 20), at(22)), user_events=H(240, at(15)) + [(at(15, 30), BIS, at(15, 30), U)])
    rand("Entladesperre: aus, ein und „Entladen“ in derselben Sekunde", 14, lambda s: s.st[HOLD] == "off" and s.st[MODUS] == "Entladen" and s.st[MARKER] == "off", soc=62, ziel=60,
         eingaben=MB, user_events=H(240) + [(at(8), HOLD, "off", U), (at(8), HOLD, "on", U), (at(8), MODUS, "Entladen", U)])


def _b251(add):
    """Home Assistant stürzt ab (1.x 1.79.0): Gesichert ist nur, was der Ablauf selbst sichern ließ."""
    def aus(s):
        return (s.st[HOLD] == "off" and float(s.st[VORHER]) == 0 and s.st[MARKER] == "off" and s.st[RES] == "5" and not s.sperre and s.st[STM] == "auto")
    for name, ein in (("Reserve", None), ("Entladesperre", MB)):
        grund = {"soc": 80, "ziel": 50, "eingaben": ein}
        for wann, minute in (("gleich nach dem Beginn", 3), ("nach 10 min", 11)):
            ab = [(at(minute), at(minute + 2))]
            add(f"P1 Absturz {wann}: hält weiter ({name})", 30, _mit_lage(lambda s: s.st[HOLD] == "on" and (s.st[RES] == "50" or s.sperre)), **grund, absturz=ab,
                user_events=start_halten())
            add(f"P1 Absturz {wann}: stellt zur Endzeit zurück ({name})", 60, _mit_lage(lambda s: aus(s) and len(s.gesichert) == 2), **grund, absturz=ab,
                user_events=start_halten())
        add(f"P2 Absturz nach dem Ausschalten von Hand: bleibt aus ({name})", 60, _mit_lage(lambda s: aus(s) and len(s.gesichert) == 3), **grund,
            absturz=[(at(24), at(26))], user_events=start_halten(120) + [(at(20), HOLD, "off", U)])
        add(f"P3 Absturz gleich nach dem Ausschalten, noch nicht zurückgestellt: bleibt aus ({name})", 60, _mit_lage(aus), **grund, web_dauer=40,
            absturz=[(at(20, 3) if ein else at(20, 20), at(22))], user_events=start_halten(600) + [(at(20), HOLD, "off", U)])
        add(f"P4 beim Laden ausgeschaltet: kein halber Stand gesichert ({name})", 30, _mit_lage(
            lambda s: aus(s) and s.st[MODUS] == "Automatik" and not s.halb and len(s.gesichert) > 1 and at(8) <= s.gesichert[-2] <= at(8, 2)), soc=20, ziel=50, eingaben=ein,
            user_events=start_halten(120) + [(at(8), HOLD, "off", U)])
        add(f"P5 erst laden: davor kein halber Stand gesichert ({name})", 5, _mit_lage(lambda s: s.st[MODUS] == "Laden aus Netz" and not s.gesichert), soc=20, ziel=50,
            eingaben=ein, user_events=start_halten(120))
        add(f"P5 lädt schon aus dem Netz: gleich gesichert ({name})", 5, _mit_lage(lambda s: s.st[MODUS] == "Laden aus Netz" and len(s.gesichert) == 1), soc=20, ziel=50,
            modus="Laden aus Netz", eingaben=ein, user_events=start_halten(120))
        add(f"P6 ohne Absturz: zweimal gesichert, nie im Takt ({name})", 170, _mit_lage(lambda s: aus(s) and len(s.gesichert) == 2), **grund, user_events=start_halten(150))
    add("P7 Zeit im Neustart abgelaufen, Reserve erst 10 s später da: gleich zurück", 24, _mit_lage(aus), soc=80, ziel=50, ha_aus=[(at(16), at(20))],
        web_tot=[(at(16), at(20, 10))], user_events=start_halten(18) + [(at(16), RES, "unavailable", None), (at(20, 10), RES, "50", None)])


def _b271(add):
    """Es hält und lädt nach, wird aus- und gleich wieder eingeschaltet, und der neue Start scheitert (1.x 1.79.1): Der Lauf „aus“ hört auf, weil
    der neue Start übernimmt (B-085). Startet der nicht, stellt er die alte Reserve selbst zurück. ``R…`` sind die Abläufe des Tests von 1.x."""
    zukunft = ("liegt nicht in der Zukunft", "is not in the future")
    wieder5 = ("Notstromreserve wieder 5 %", "Backup reserve back to 5 %")

    def zurueck(grund, bis=(21, 0), n=1, modus="Automatik"):
        def f(s):
            neu = [m for t, _, m in s.notes if t > at(16)]
            z = [t for t, v in s.web if t > at(16) and v == 5]
            return (s.st[HOLD] == "off" and s.st[RES] == "5" and float(s.st[VORHER]) == 0 and s.st[MODUS] == modus and len(z) == 1 and z[0] <= at(*bis)
                    and len(neu) == n and hat(neu[-1], grund) and hat(neu[-1], wieder5))
        return _mit_lage(f)

    def nach(t=16, s=10, bis=120):  # hält 60 %, Ziel auf 95 % angehoben, lädt nach; aus und nach ``s`` Sekunden wieder ein
        return start_halten(bis) + [(at(5), ZIEL, "95.0", U), (at(t), HOLD, "off", U), (at(t, s), HOLD, "on", U)]

    def x(name, check, ev, minuten=29, **kw):
        add("R " + name, minuten, check, **{"soc": 62, "ziel": 60, "user_events": ev, **kw})
    x("Ladestand bleibt weg", zurueck(UNLESBAR), nach(), soc_weg=(at(16, 5), at(40)))
    x("Ladestand bleibt weg, erst nach 18 s wieder ein", zurueck(UNLESBAR), nach(s=18), soc_weg=(at(16, 5), at(40)))
    x("„Halten bis“ zu nah, erst nach 18 s wieder ein", zurueck(zukunft, (17, 30)), nach(s=18) + [(at(16, 5), BIS, at(18), U)])
    x("„Halten bis“ zu nah", zurueck(zukunft, (17, 30)), nach() + [(at(16, 5), BIS, at(18), U)])
    x("„Halten bis“ vorbei", zurueck(zukunft, (17, 30)), nach() + [(at(16, 5), BIS, at(12), U)])
    x("Ladestand bleibt weg, der 15-Minuten-Takt fällt in das Warten", zurueck(UNLESBAR, (33, 0)), nach(28), 44, soc_weg=(at(28, 5), at(44)))
    x("Ladestand bleibt weg, langsamer Web-Zugang", zurueck(UNLESBAR), nach(), soc_weg=(at(16, 5), at(40)), web_dauer=20)
    x("Laden aus Netz gewählt, während der Start wartet: das Laden bleibt", zurueck(UNLESBAR, modus="Laden aus Netz"),
      nach() + [(at(18), MODUS, "Laden aus Netz", U)], soc_weg=(at(16, 5), at(40)))
    startet = _mit_lage(lambda s: s.st[HOLD] == "on" and float(s.st[VORHER]) == 5 and s.st[MODUS] == "Laden aus Netz" and not any(
        hat(m, ("nicht lesbar (6", "cannot be read (6")) for _, _, m in s.notes))
    x("noch einmal eingeschaltet, sobald der Ladestand da ist: startet", startet, nach() + [(at(19, 50), HOLD, "on", U)], 24, soc_weg=(at(16, 5), at(19, 45)))
    # Bis 1.79.6 hielt der Blueprint in diesen beiden Fällen sein eigenes Ausschalten für ein fremdes (B-277)
    x("während des Zurückstellens noch einmal eingeschaltet", startet, nach() + [(at(20, 15), HOLD, "on", U)], 26, soc_weg=(at(16, 5), at(20, 10)), web_dauer=60)

    def misslingt(meldungen):
        def f(s):
            neu = [m for t, _, m in s.notes if t > at(16)]
            return (s.st[HOLD] == "off" and s.st[RES] == "5" and float(s.st[VORHER]) == 0 and len(neu) == meldungen and hat(neu[0], UNLESBAR)
                    and hat(neu[0], ("steht noch auf 60 % statt 5 %", "is still 60 % instead of 5 %")))
        return _mit_lage(f)
    x("Reserve lässt sich nicht schreiben: Die Meldung sagt es, der Takt holt es nach", misslingt(2), nach(), 34, soc_weg=(at(16, 5), at(40)),
      web_tot=[(at(17), at(28))])
    # „nur dieses Mal“ mit Entladesperre gestartet: Die Meldung nennt auch die Sperre
    x("mit Entladesperre „nur dieses Mal“, Ladestand bleibt weg", _mit_lage(lambda s: s.st[HOLD] == "off" and s.st[RES] == "5" and hat(s.notes[-1][2], SPERRE_WAEHLEN)
                                                                       and hat(s.notes[-1][2], wieder5)),
      nach(bis=120)[:-1] + [(at(16, 5), ZIEL, "100.0", U), (at(16, 8), WERTE, '{"e": "%s"}' % bis_txt(120), U), (at(16, 10), HOLD, "on", U)],
      eingaben=dict(AUSFALL, **{k: v for k, v in MB.items() if k != "hold_block"}), soc_weg=(at(16, 6), at(40)))
    # Endet der alte Lauf mit „Halten bis“ in derselben Minute oder fällt der Strom aus, bleibt es bei einem Ende
    x("Stromausfall beim Warten: Der Lauf dazu beendet", _mit_lage(lambda s: s.st[HOLD] == "off" and s.st[RES] == "5" and float(s.st[VORHER]) == 0), nach()
      + [(at(18), BACKUP, "on", None)], eingaben=AUSFALL, soc_weg=(at(16, 5), at(40)))
    x("Ladestand kommt zurück: der Start hält neu", _mit_lage(lambda s: s.st[HOLD] == "on" and float(s.st[VORHER]) == 5 and not _unlesbar(s)), nach(),
      soc_weg=(at(16, 5), at(17)))
    # Der gescheiterte Start wartet nach einem Moduswechsel 20 s; wird darin wieder eingeschaltet, übernimmt der neue Start (Reserve bleibt oben)
    # Bewusste Abweichung: Der Kern kommt nach einem gescheiterten Start immer noch einmal vorbei (hier sichert er nur), der Blueprint nur, wenn
    # der Kontext der Automation nicht mehr der dieses Starts ist
    pause = _mit_lage(lambda s: s.st[HOLD] == "on" and float(s.st[VORHER]) == 5 and 5 not in [v for _, v in s.web])
    add("R in der Pause nach dem Moduswechsel wieder eingeschaltet", 12, pause, kern=pause,
        soc=62, ziel=60, vorher=5, reserve=60, soc_weg=(at(0, 30), at(4, 5)),
        user_events=start_halten(120) + [(at(3, 50), MODUS, "Laden aus Netz", U), (at(4, 12), HOLD, "on", U)])
    # In derselben Sekunde aus und wieder ein: Der erste Start merkt sich die Reserve erst, nachdem der zweite ausgelöst hat
    x("aus und ein in einer Sekunde, dann bleibt der Ladestand weg", _mit_lage(lambda s: s.st[HOLD] == "off" and s.st[RES] == "5" and float(s.st[VORHER]) == 0
                                                                          and len(s.notes) == 2 and hat(s.notes[-1][2], wieder5)),
      start_halten(120) + [(at(1, 20), HOLD, "off", U), (at(1, 20), HOLD, "on", U)], 12, soc_weg=[(at(0, 50), at(1, 40)), (at(1, 45), at(11))], web_dauer=40)


def _v180(add):
    """Neu in 1.x 1.80.0. ``U1…``: „nur halten“ beginnt auf der Höhe der Reserve (B-243), ``U2…``: Der gescheiterte Start warnt nur einmal
    (B-277). Beides nach dem Test von 1.x, dazu eigene Fälle („eigen“)."""
    def H(bis=240, t=at(1)):
        return start_halten(minuten_bis=bis, t=t)

    def u1(web, vorher, meldungen=1):
        def f(s):
            return ([v for _, v in s.web] == web and s.st[RES] == str(web[-1]) and float(s.st[VORHER]) == vorher
                    and len([m for _, a, m in s.notes if a == "halten"]) == meldungen and not any(re.search(r"\d[.,]4 %", m or "") for _, _, m in s.notes))
        return _mit_lage(f)

    def nur(name, check, soc, ev, minuten=90, reserve=50, ziel=80, stand=((at(12), 52.6), (at(25), 55.5), (at(55), 70.0)), **kw):
        add("U1 nur halten: " + name, minuten, check, **{"soc": soc, "reserve": reserve, "ziel": ziel, "eingaben": NUR_HALTEN, "user_events": ev, "stand": list(stand), **kw})
    hoeher = [(at(30), ZIEL, "90.0", U)]
    nur("auf der Höhe der Reserve, Sonne lädt: bleibt", u1([50], 50.4), 50.4, H())
    nur("unter der Reserve, Sonne lädt: bleibt", u1([48], 50.4), 48.3, H())
    nur("… danach Ende: wieder 50 %, Helfer auf 0", u1([50, 50], 0), 50.4, H(60))
    nur("… Home Assistant startet dazwischen neu: bleibt", u1([50], 50.4), 50.4, H(), neustart=[at(40)])
    nur("auf der Höhe der Reserve, Ziel angehoben: neuer Stand", u1([50, 55], 50, 2), 50.4, H() + hoeher)
    nur("… und dieses Anheben geht verloren: nachgeholt", u1([50, 54], 50, 2), 50.4, H() + [(at(30, 10), ZIEL, "90.0", U)],
        stand=((at(12), 52.6), (at(25), 55.5)), web_tot=[(at(30, 5), at(34))])
    nur("über der Reserve, Anheben verloren: nachgeholt", u1([59], 20), 60.4, H(), reserve=20, stand=(), web_tot=[(at(0), at(5))])
    nur("unter der Reserve, Schreiben verloren: später nachgeholt", u1([52], 50), 48.3, H(), stand=((at(12), 52.6), (at(25), 55.5)), web_tot=[(at(0), at(5))])
    nur("Ziel auf der Höhe der Reserve: nichts zu merken", u1([50], 50), 50.4, H(), ziel=50)
    nur("eigen: höchste Notstromreserve auf der Höhe der Reserve: nichts zu merken", u1([50], 50), 50.4, H(), eingaben=dict(NUR_HALTEN, reserve_max=50))
    nur("eigen: in der Karte aus-, wieder eingeschaltet: Marke und Reserve wie zuvor", u1([50, 50, 55], 50, 2), 50.4, H() + [(at(30), HOLD, "off", U)] + H(t=at(33)))
    nur("eigen: Marke steht, Netzladen eingeschaltet: Der Takt zieht nach", u1([50, 69], 50, 2), 50.4, H() + [(at(50), WERTE, '{"n": 1}', U)], werte="")
    nur("eigen: Stromausfall beendet: wieder 50 %, Helfer auf 0", u1([50, 50], 0), 50.4, H() + [(at(40), BACKUP, "on", None)],
        eingaben=dict(NUR_HALTEN, backup_entities=[BACKUP]))
    nur("eigen: „Laden aus Netz“ von Hand, danach hält es höher: ganze Zahl", u1([50, 51], 50, 2), 50.4,
        H() + [(at(30), MODUS, "Laden aus Netz", U), (at(35), MODUS, "Automatik", U)], minuten=50, stand=())

    zukunft = ("liegt nicht in der Zukunft", "is not in the future")
    noch = ("ist noch nicht gelöst", "is not released yet")
    nachtraeglich = ("nachträglich", "afterwards")
    ohne_sperre = ("Der Speicher-Steuermodus steht wieder auf", "The storage control mode is back on")

    def eine(warnung, spaetestens, modus="Automatik", danach=nachtraeglich):
        def f(s):
            neu = [(a, m or "") for t, a, m in s.notes if t > at(16)]
            zurueck = [t for t, v in s.web if t > at(16) and v == 5] or [t for t, o in s.lh_modbus if o == "auto" and t > at(16)]
            return (s.st[HOLD] == "off" and s.st[RES] == "5" and float(s.st[VORHER]) == 0 and s.st[MARKER] == "off" and s.st[MODUS] == modus
                    and s.st[STM] == W.SOLL[modus] and zurueck and zurueck[-1] <= at(spaetestens) and [a for a, _ in neu] == ["fehler", "ende"]
                    and hat(neu[0][1], warnung) and hat(neu[1][1], danach))
        return _mit_lage(f)

    def nach(t=16, s=10, bis=120):  # wie bei B-271: hält 60 %, lädt nach; aus und nach ``s`` Sekunden wieder ein
        return start_halten(bis) + [(at(5), ZIEL, "95.0", U), (at(t), HOLD, "off", U), (at(t, s), HOLD, "on", U)]

    def ab(m, sek):
        return [(at(0, 1), STM, BLOCK, None)] + start_halten(200, at(m, sek))

    def start(name, check, ev, minuten=44, **kw):
        add("U2 Start gescheitert, Aufräumen misslingt: " + name, minuten, check, **{"soc": 62, "ziel": 60, "user_events": ev, **kw})
    weg = (at(16, 5), at(40))
    start("„Halten bis“ zu nah, eine Warnung", eine(zukunft, 31), nach() + [(at(16, 5), BIS, at(18), U)], web_tot=[(at(16, 15), at(28))])
    start("Ladestand weg, eine Warnung", eine(UNLESBAR, 31), nach(), soc_weg=weg, web_tot=[(at(17), at(28))])
    start("der zweite Versuch gleich danach klappt", eine(UNLESBAR, 23), nach(), soc_weg=weg, web_tot=[(at(17), at(21, 10))])
    start("beim Warten gewähltes „Laden aus Netz“ bleibt", eine(UNLESBAR, 31, "Laden aus Netz"), nach() + [(at(18), MODUS, "Laden aus Netz", U)],
          soc_weg=weg, web_tot=[(at(17), at(28))])
    start("eigen: „Entladen“ beim Warten gewählt", _mit_lage(lambda s: s.st[HOLD] == "off" and s.st[RES] == "5" and float(s.st[VORHER]) == 0 and s.st[MODUS] == "Entladen"),
          nach() + [(at(18), MODUS, "Entladen", U)], soc_weg=weg, web_tot=[(at(17), at(28))])
    start("eigen: wieder eingeschaltet, während der zweite Versuch läuft", _mit_lage(lambda s: s.st[HOLD] == "on" and float(s.st[VORHER]) == 5),
          nach() + [(at(21), HOLD, "on", U)], soc_weg=(at(16, 5), at(20, 30)), web_tot=[(at(17), at(28))])
    start("eigen: langsamer Web-Zugang, eine Warnung", eine(UNLESBAR, 31), nach(), soc_weg=weg, web_tot=[(at(17), at(28))], web_dauer=30)
    start("Rest der Entladesperre, eine Warnung", eine(noch, 31, danach=(*nachtraeglich, *ohne_sperre)), ab(17, 0), merker="on", modbus_verloren=[(at(0), at(29))])
    start("Rest der Entladesperre, Start wartet hinter dem Takt", eine(noch, 31, danach=(*nachtraeglich, *ohne_sperre)), ab(20, 5), merker="on", modbus_verloren=[(at(0), at(29))])

    # Eine andere Automation, die auf das Einschalten reagiert, schaltet gleich wieder aus, während der Start noch schreibt
    gleich_aus = H(120) + [(at(1, 5), HOLD, "off", (None, "@davor"))]
    start("eine andere Automation schaltet gleich wieder aus", _mit_lage(lambda s: s.st[HOLD] == "off" and s.st[RES] == "5" and float(s.st[VORHER]) == 0
          and [v for _, v in s.web] == [60, 5] and s.web[-1][0] <= at(2)), gleich_aus, web_dauer=20)
    start("… und beim Laden: das Laden endet mit", _mit_lage(lambda s: s.st[HOLD] == "off" and s.st[RES] == "5" and float(s.st[VORHER]) == 0 and s.st[MODUS] == "Automatik"),
          gleich_aus, soc=30, web_dauer=20)
    start("eigen: … über die Entladesperre", _mit_lage(lambda s: frei(s) and s.st[STM] == "auto"), gleich_aus, eingaben=MB)
    # aus der Fehlerprobe
    start("eigen: … beim Laden, solange der Start noch meldet: das Laden endet mit", _mit_lage(lambda s: s.st[HOLD] == "off" and float(s.st[VORHER]) == 0
          and s.st[MODUS] == "Automatik"), gleich_aus, soc=30, meldung_dauer=20)
    start("eigen: … beim Laden, solange der Start noch meldet, über die Entladesperre", _mit_lage(lambda s: frei(s) and s.st[MODUS] == "Automatik"), gleich_aus,
          eingaben=MB, soc=30, meldung_dauer=20)
    start("eigen: … über die Entladesperre, solange der Start auf den Ladestand wartet", _mit_lage(lambda s: frei(s) and s.st[STM] == "auto"), gleich_aus, eingaben=MB,
          soc_weg=(at(0, 30), at(9)))
    start("eigen: „Halten bis“ war beim Einschalten schon vorbei", _mit_lage(lambda s: s.st[HOLD] == "off" and s.st[RES] == "5" and float(s.st[VORHER]) == 0),
          nach() + [(at(16, 5), BIS, at(16, 8), U)], web_tot=[(at(16, 15), at(28))])
    start("eigen: … über die Entladesperre, beim Laden", _mit_lage(lambda s: frei(s) and s.st[STM] == "auto" and s.st[MODUS] == "Automatik"), gleich_aus, eingaben=MB, soc=30)


# ---- Zufällige Abfolgen: Ausfälle des Ladestands, Umschalten, Neustarts und Abstürze durcheinander ----

ZUFALL = (*range(60), 151)
ENG = (*range(40), 84, 97, 107, 162, 197, 241, 262, 447, 535,
       72, 171, 407, 547, 928)  # B-271: beim Warten ausgeschaltet, mit Entladesperre und ohne nötigen Ladestand, Ende in 1–5 min
# Nicht dabei sind Folgen, in denen der Blueprint sein eigenes Ausschalten für ein fremdes hält, weil schon ein Lauf wartet (z. B. 330, 464, eng 62)


def zufall(i):
    """Ein Ablauf aus der Kennzahl ``i``: (Minuten, Welt)."""
    z = random.Random(7000 + i)
    ein = z.choice([None, None, {"backup_entities": [BACKUP]}, NUR_HALTEN, MB, MB, dict(MB, grid_charge=False)])
    minuten = z.choice([25, 35, 45])
    def t(a=0, b=None):
        return at(0, z.randrange(int(a * 60) + 1, int((b or minuten - 3) * 60)))
    beginn = at(1, z.randrange(0, 60))
    kw = {"soc": z.choice([30, 47, 50, 58, 62, 80, 96]), "ziel": z.choice([40, 50, 60, 70, 95, 100]), "eingaben": ein,
          "modus": z.choice(["Automatik"] * 3 + ["Laden aus Netz", "Entladen"])}
    ereig = start_halten(z.choice([7, 15, 20, 30, 240]), beginn)
    wer = [U, U, (None, "zeitplan"), None]
    for _ in range(z.randrange(1, 5)):
        art, wann = z.random(), t(1.2) if z.random() < 0.6 else at(1) + timedelta(seconds=z.randrange(20, 300))
        if art < 0.25:
            ereig.append((wann, ZIEL, str(float(z.choice([40, 50, 59, 60, 61, 70, 90, 100]))), z.choice(wer)))
        elif art < 0.45:
            ereig.append((wann, MODUS, z.choice(["Automatik", "Automatik", "Laden aus Netz", "Entladen"]), z.choice(wer)))
        elif art < 0.65:
            ereig.append((wann, HOLD, "off", U))
            if z.random() < 0.5:
                ereig += start_halten(z.choice([20, 40, 240]), wann + timedelta(seconds=z.choice([5, 40, 200])))
        elif art < 0.78:
            ereig.append((wann, BIS, wann + timedelta(seconds=z.choice([0, 60, 400, 3000])), z.choice(wer)))
        elif art < 0.88:
            ereig.append((wann, RES, z.choice(["5", "20", "60", "90"]), U))
        elif ein and BACKUP in ein.get("backup_entities", ()):
            ereig += [(wann, BACKUP, "on", None), (wann + timedelta(seconds=z.choice([30, 400])), BACKUP, "off", None)]
    kw["user_events"] = sorted(ereig, key=lambda x: x[0])
    weg = []
    for start in [beginn - timedelta(seconds=z.randrange(1, 40))] * (z.random() < 0.6) + [x[0] - timedelta(seconds=5) for x in ereig[2:] if z.random() < 0.4]:
        weg.append((start, start + timedelta(seconds=z.choice([20, 40, 100, 175, 240, 700]))))
    if weg:
        kw["soc_weg"] = sorted(weg)
    if z.random() < 0.35:
        kw["web_dauer"] = z.choice([5, 40, 130])
    if z.random() < 0.2:
        a = t(1)
        kw["web_tot"] = [(a, a + timedelta(minutes=z.choice([2, 5, 12])))]
    x = z.random()
    if x < 0.45:
        a = t(1.2, 12)
        kw["auto_aus" if x < 0.15 else "ha_aus" if x < 0.3 else "absturz"] = [(a, a + timedelta(seconds=z.choice([5, 40, 90, 400])))]
    return minuten, kw


def zufall_eng(i):
    """Wie ``zufall``, aber eng um einen Ausfall des Ladestands: beim Einschalten, am Ende des Ladens oder beim neuen Ziel. (Minuten, Welt)"""
    z = random.Random(90000 + i)
    ein = z.choice([None, None, NUR_HALTEN, NUR_HALTEN, MB, MB, dict(MB, grid_charge=False), AUSFALL])
    lage, soc, ziel = z.choice(["start", "start", "geladen", "ziel", "ziel"]), z.choice([47, 58.7, 62, 80, 97]), z.choice([40, 50, 58, 60, 70, 96, 100])
    kw = {"soc": soc, "ziel": ziel, "eingaben": ein, "modus": z.choice(["Automatik", "Automatik", "Laden aus Netz", "Entladen"]) if lage == "start" else "Automatik"}
    for name, werte in (("vorher", (0, 0, 0, 10)), ("ladesperre", ("off", "off", "on")), ("merker", ("off", "off", "off", "on")), ("reserve", (5, 5, 20, 60))):
        kw[name] = z.choice(werte)
    dann = at(1) if lage == "start" else at(z.choice([4, 6, 8]))  # da passiert es; der Ladestand ist dann schon weg
    ende = z.choice([6, 7, 9, 12, 60, 240])
    ereig = start_einmal(ende) if ein is AUSFALL and z.random() < 0.7 else start_halten(ende)
    if ein is AUSFALL:
        kw["werte"] = ""
    if lage == "geladen":
        ereig += [(dann - timedelta(seconds=z.choice([30, 90])), MODUS, "Laden aus Netz", U), (dann, MODUS, z.choice(["Automatik", "Automatik", "Entladen"]), z.choice([U, None]))]
    elif lage == "ziel":
        ereig.append((dann, ZIEL, str(float(z.choice([40, 50, 57, 61, 70, 90, 97, 100]))), U))
    weg = dann - timedelta(seconds=z.choice([1, 5, 30]))
    zurueck = weg + timedelta(seconds=z.choice([20, 60, 100, 170, 185, 300, 900]))
    kw["soc_weg"] = [(weg, zurueck)]
    for _ in range(z.choice([0, 1, 1, 2, 3])):
        wann, art = dann + timedelta(seconds=z.choice([0, 1, 10, 50, 100, 178, 181, 200, 260])), z.random()
        wer = z.choice([U, (None, "zeitplan"), None])
        if art < 0.3:
            ereig.append((wann, ZIEL, str(float(z.choice([40, 50, 57, 61, 70, 90, 97, 100]))), wer))
        elif art < 0.55:
            ereig.append((wann, MODUS, z.choice(["Automatik", "Automatik", "Laden aus Netz", "Entladen"]), wer))
        elif art < 0.7:
            ereig.append((wann, HOLD, "off", U))
            if z.random() < 0.6:
                ereig += start_halten(z.choice([9, 60]), wann + timedelta(seconds=z.choice([3, 30])))
        elif art < 0.85:
            ereig.append((wann, BIS, wann + timedelta(seconds=z.choice([0, 59, 90, 200, 3000, 5 * 86400])), wer))
        elif ein and BACKUP in ein.get("backup_entities", ()):
            ereig += [(wann, BACKUP, "on", None), (wann + timedelta(seconds=z.choice([30, 400])), BACKUP, "off", None)]
        elif z.random() < 0.5:
            ereig.append((wann, MARKER, z.choice(["off", "on"]), U))
        else:
            kw[z.choice(["auto_aus", "ha_aus"])] = [(wann, wann + timedelta(seconds=z.choice([5, 60, 200])))]
    kw["user_events"] = sorted(ereig, key=lambda x: x[0])
    if z.random() < 0.15:
        kw["web_dauer"] = z.choice([5, 40])
    if z.random() < 0.1:
        kw["web_tot"] = [(dann, dann + timedelta(minutes=z.choice([2, 8])))]
    if z.random() < 0.15:
        kw["lehnt_ab"] = 96
    return z.choice([18, 24, 35]), kw


# ---- Ablauf, Einfrieren, Vergleich ----

def _kodieren(x):
    if isinstance(x, datetime):
        return {"t": int((x - T0).total_seconds())}
    if isinstance(x, (list, tuple)):
        return [_kodieren(v) for v in x]
    if isinstance(x, dict):
        return {k: _kodieren(v) for k, v in x.items()}
    return x


def _dekodieren(x):
    if isinstance(x, dict) and set(x) == {"t"}:
        return T0 + timedelta(seconds=x["t"])
    if isinstance(x, list):
        return [_dekodieren(v) for v in x]
    if isinstance(x, dict):
        return {k: _dekodieren(v) for k, v in x.items()}
    return x


def lauf(aus, sz, bis=None):
    w = W.Welt(aus, **sz["welt"])
    for _ in range(sz["minuten"] * 60):
        w.step()
        if bis and bis(w):
            break
    return w


def bewerten(sz, w, kern=False):
    ok, msg = (sz["kern"] if kern and sz["kern"] else sz["check"])(w)
    kw = sz["welt"]
    gewollt = (kw.get("eingaben") or {}).get("hold_block") or '"s": 1' in (kw.get("werte") or "") or kw.get("merker") == "on" \
        or any(e == WERTE or (e == MARKER and v == "on") for _, e, v, _ in kw.get("user_events") or ())
    if w.lh_modbus and not gewollt:
        ok, msg = False, msg + " – SCHREIBT IN DIE AUSWAHL, obwohl „Halten über Entladesperre“ aus ist"
    return bool(ok), msg


def spur(w):
    return {"spur": [list(x) for x in w.spur], **w.ende()}


def proben(de):
    p = {"minuten": 30, "welt": {"soc": 46, "user_events": start_halten()}}
    tz = lauf(W.BlueprintAusfuehrer(de), p, lambda w: w.st[MODUS] == "Automatik" and w.now > at(2)).now
    p = {"minuten": 30, "welt": {"soc": 46, "eingaben": MB, "direkt": True, "user_events": start_halten()}}
    tzd = lauf(W.BlueprintAusfuehrer(de), p, lambda w: w.st[STM] == BLOCK).now
    return {"TZ": tz, "TZD": tzd}


def _def(sz):
    return _kodieren({"name": sz["name"], "minuten": sz["minuten"], "welt": sz["welt"]})


def _golden_teil(de, en, probe, nummern):
    """Ein Prozess: diese Szenarien mit beiden Blueprints fahren."""
    liste, aus = szenarien(_dekodieren(probe)), []
    laeufer = [(sprache, W.BlueprintAusfuehrer(pfad)) for sprache, pfad in (("de", de), ("en", en))]
    for n in nummern:
        sz, eintrag, zeilen, fehlt = liste[n], _def(liste[n]), [], 0
        for sprache, ausfuehrer in laeufer:
            w = lauf(ausfuehrer, sz)
            ok, msg = bewerten(sz, w)
            fehlt += not ok
            zeilen.append(f"{'ok ' if ok else 'FEHLER'} {sz['name']} [{sprache}]: {msg}")
            eintrag[sprache] = json.loads(json.dumps(spur(w), ensure_ascii=False, default=str))
        aus.append((n, eintrag, zeilen, fehlt))
    return aus


def _verteilt(funktion, nummern, *fest):
    """``funktion(*fest, teil)`` auf mehrere Prozesse verteilt, die Ergebnisse nach der Nummer geordnet."""
    n = max(1, min(8, (os.cpu_count() or 2) - 2))
    with ProcessPoolExecutor(n) as pool:
        teile = [pool.submit(funktion, *fest, nummern[k::n * 4]) for k in range(n * 4)]
        return sorted((x for t in teile for x in t.result()), key=lambda x: x[0])


def golden(de, en):
    alt = json.loads(GOLDEN.read_text(encoding="utf-8")) if GOLDEN.exists() else {"szenarien": []}
    P = proben(de)
    stand = hashlib.sha256(Path(de).read_bytes() + Path(en).read_bytes() + Path(W.__file__).read_bytes()).hexdigest()[:16]
    if alt.get("stand") != stand:  # andere Blueprints oder andere Welt: jede Spur neu
        alt = {"szenarien": []}
    out = {"blueprint_de": Path(de).name, "blueprint_en": Path(en).name, "stand": stand, "proben": _kodieren(P), "szenarien": []}
    frueher = {g["name"]: g for g in alt["szenarien"]}
    fertig, offen, namen = {}, [], set()
    for n, sz in enumerate(szenarien(P)):
        assert sz["name"] not in namen, "doppelter Name " + sz["name"]
        namen.add(sz["name"])
        d, g = _def(sz), frueher.get(sz["name"], {})
        if all(g.get(k) == d[k] for k in d):
            fertig[n] = g
        else:
            offen.append(n)
    fehlt = 0
    for n, eintrag, zeilen, f in _verteilt(_golden_teil, offen, de, en, _kodieren(P)):
        fertig[n], fehlt = eintrag, fehlt + f
        print("\n".join(zeilen), flush=True)
    out["szenarien"] = [fertig[n] for n in sorted(fertig)]
    GOLDEN.parent.mkdir(exist_ok=True)
    GOLDEN.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"\n{len(out['szenarien'])} Szenarien eingefroren, Erwartungen von 1.x mit dem Blueprint verfehlt: {fehlt}")


def _pruefen_teil(laut, nummern):
    """Ein Prozess: diese Szenarien mit dem Kern fahren und mit den eingefrorenen Spuren vergleichen."""
    g = json.loads(GOLDEN.read_text(encoding="utf-8"))
    liste = {sz["name"]: sz for sz in szenarien(_dekodieren(g["proben"]))}
    return [(n, *_vergleich(g["szenarien"][n], liste.get(g["szenarien"][n]["name"]), laut)) for n in nummern]


def _vergleich(eintrag, sz, laut):
    """(gleich, verglichen, Erwartung verfehlt, bewusst anders belegt, bewusste Abweichungen, Zeilen)"""
    ok = gesamt = erwartung = anders = abweichungen = 0
    z = []
    if sz is None or _def(sz) != {k: eintrag[k] for k in ("name", "minuten", "welt")}:
        return 0, 2, 0, 0, 0, [f"VERALTET {eintrag['name']}: Szenario geändert – Golden neu erzeugen"]
    sz = dict(sz, welt=_dekodieren(eintrag["welt"]))
    for sprache in ("de", "en"):
        gesamt += 1
        w = lauf(W.KernAusfuehrer(sprache), sz)
        e_ok, msg = bewerten(sz, w, kern=True)
        erwartung += not e_ok
        ist = json.loads(json.dumps(spur(w), ensure_ascii=False, default=str))
        soll = eintrag[sprache]
        if sz["kern"]:  # bewusste Abweichung: eigene Erwartung, und die Spur muss sich unterscheiden
            gesamt -= 1
            anders += e_ok and ist != soll
            fertig = "ok " if e_ok and ist != soll else "FEHLER"
            if laut or fertig == "FEHLER":
                z.append(f"{fertig} {sz['name']} [{sprache}], bewusst anders: {msg}" + ("" if ist != soll else " – Spur gleich, keine Abweichung"))
            abweichungen += 1
            continue
        if ist == soll and e_ok:
            ok += 1
            if laut:
                z.append(f"ok  {sz['name']} [{sprache}]: {msg}")
            continue
        z.append(f"FEHLER {sz['name']} [{sprache}]" + ("" if e_ok else f" – Erwartung von 1.x verfehlt: {msg}"))
        for k in ("zustaende", "soc", "spitze", "sperre", "raten"):
            if ist[k] != soll[k]:
                z.append(f"   {k}: Kern {ist[k]} / Blueprint {soll[k]}")
        a, b = ist["spur"], soll["spur"]
        for i in range(max(len(a), len(b))):
            x = a[i] if i < len(a) else None
            y = b[i] if i < len(b) else None
            if x != y:
                z.append(f"   erster Unterschied bei Eintrag {i}:\n     Kern      {x}\n     Blueprint {y}")
                break
    return ok, gesamt, erwartung, anders, abweichungen, z


def pruefen(laut=False):
    g = json.loads(GOLDEN.read_text(encoding="utf-8"))
    ok = gesamt = erwartung = anders = abweichungen = 0
    if os.environ.get("FP_KURZ"):  # Fehlerprobe: Viele laufen zugleich, und der erste Unterschied genügt
        liste = {sz["name"]: sz for sz in szenarien(_dekodieren(g["proben"]))}
        for eintrag in g["szenarien"]:
            gleich, verglichen, _, belegt, bewusst, _ = _vergleich(eintrag, liste.get(eintrag["name"]), False)
            if gleich != verglichen or belegt != bewusst:
                return False
            ok, gesamt = ok + gleich, gesamt + verglichen
    else:
        for _, *zahlen, zeilen in _verteilt(_pruefen_teil, list(range(len(g["szenarien"]))), laut):
            ok, gesamt, erwartung, anders, abweichungen = (a + b for a, b in zip((ok, gesamt, erwartung, anders, abweichungen), zahlen))
            if zeilen:
                print("\n".join(zeilen))
    # 1.x M22: Ohne Merker starten die vier Auslöser der Sperre keinen Lauf (kein „ausgelöst“ im Logbuch)
    w = W.Welt(W.KernAusfuehrer("de"), soc=60)
    still = all(w.aus.kern.schnappschuss(w.aus.kw, W.A.Ausloeser(i)) is None for i in ("abgleich", "entlaedt", "ausfall_sofort", "entladen"))
    print(f"{'ok ' if still else 'FEHLER'} ohne Merker: die vier Auslöser der Sperre starten keinen Lauf")
    print(f"\n{ok}/{gesamt} Spuren gleich ({len(g['szenarien'])} Szenarien, je Deutsch und Englisch), Erwartungen von 1.x verfehlt: {erwartung}, "
          f"bewusste Abweichungen belegt: {anders}/{abweichungen}")
    return ok == gesamt and still and anders == abweichungen


if __name__ == "__main__":
    if sys.argv[1] == "golden":
        golden(sys.argv[2], sys.argv[3])
    else:
        sys.exit(0 if pruefen("-v" in sys.argv) else 1)
