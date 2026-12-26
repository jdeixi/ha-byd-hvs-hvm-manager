"""S-1 für Laden & Halten: Blueprint und Python-Ablauf durch dieselben Szenarien, Spuren vergleichen.

  python3 dev/s1/halten_s1.py golden <blueprint_de.yaml> <blueprint_en.yaml>   (braucht jinja2, pyyaml)
      fährt die Szenarien mit dem alten Blueprint, prüft sie mit den Erwartungen von 1.x und schreibt
      dev/s1/golden/laden_halten.json (nur fehlende oder geänderte Szenarien neu, bei anderen Blueprints alle)
  python3 dev/s1/halten_s1.py pruefen [-v]
      fährt dieselben Szenarien mit laden_halten_kern.py, vergleicht jede Spur mit der eingefrorenen und prüft dazu die
      Erwartungen von 1.x

Szenarien und Erwartungen sind die aus ``dev/akku-steuerung/test_laden_halten.py`` von 1.x (Stand ae5f238), dazu „n…“ für
Wege, die dort fehlen (n28: „aus“ nach „Halten bis“, ab Blueprint v1.44.6; n29: aus und gleich wieder ein, ab v1.45.1;
n30–n42: Lade-Bremse gelöst → Sperre nach 10 s, ab v1.47.1, B-088). Ab v1.74.0: k… andere schalten aus (B-187), r… wartende Läufe über
die Notstromreserve (B-179), s… Ende über die Entladesperre (B-183, B-184), w1 Akku-Leistung in kW (B-196) – viele davon nach den Fällen,
die 1.x in einem echten Home Assistant prüft. Ab v1.78.0 (B-206): E… Entladesperre nur für einen Lauf. Zeitpunkte, die der alte Test aus einem Probelauf nahm (TZ: Akku-Steuerung wieder
„Automatik“; TZD: direkt gesperrt), rechnet der Probelauf mit dem Blueprint; sie stehen dann fest in der Datei.

„x…“ sind **bewusste Abweichungen** (Kopf von laden_halten_kern.py): Dort hat der Kern eine eigene Erwartung, und seine Spur muss sich
von der des Blueprints unterscheiden – sonst gehört das Szenario zu den anderen.
"""
from __future__ import annotations

from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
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

    def m7b(s):
        b = schrieb(s, BLOCK)
        return (not s.errors and NIE_RESERVE(s) and haelt(s) and len(b) == 2 and at(20) <= b[1] <= at(20, 2)), \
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
        a = sorted(im_wr(s, "auto") + im_wr(s, "auto", "steuerung"))
        return (not s.errors and NIE_RESERVE(s) and frei(s) and s.st[STM] == "auto" and s.out == 100 and a and (a[-1] - TZD).total_seconds() <= 5), \
            f"gelöst {(a[-1] - TZD).total_seconds():.0f} s nach der Sperre" if a else f"nicht gelöst; Steuermodus {s.st[STM]}"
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
    # Start aus der Warteschlange, Schalter schon wieder aus: beginnt nicht
    add("n29 Notstromreserve: ein, aus, ein, aus in 20 s – der Start in der Warteschlange beginnt nicht", 6, b085([50, 5, 5]),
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

    def n41c(s):  # Neustart um :30 (statt Abgleich und „nachholen“), dann nur der Lauf der Lade-Bremse, fertig in Minute 34
        f = [t for t, a, m in s.notes if a == "fehler"]
        return (not s.errors and len(f) == 2 and f[0] < at(31) and at(34) <= f[1] < at(35)), f"Warnungen {[f'{t:%H:%M:%S}' for t in f]}"
    add("n41 Sperre … Bremse löst sich nach einem Neustart zur halben Stunde – ihr Lauf meldet bis Minute 34", 40, n41c, soc=60, merker="on",
        eingaben=MB, modbus_tot=[(at(0, 30), at(45))], ha_aus=[(at(29, 50), at(30, 5))],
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
    # der Start lehnt ab und schaltet selbst wieder aus: Ein von Hand gewähltes Laden läuft weiter (alte Reserve noch gemerkt)
    add("k10 Reserve: Start abgelehnt („Halten bis“ zu nah), von Hand gewähltes Laden läuft weiter", 4,
        bleibt(("off", "Laden aus Netz", "50", 5)), soc=40, ziel=90, reserve=50, vorher=5, modus="Laden aus Netz",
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

    def s12b(s):
        e = [t for t, a, m in s.notes if a == "ende"]
        return (not s.errors and NIE_RESERVE(s) and frei(s) and s.st[MODUS] == "Automatik" and not fehler(s) and len(e) == 1 and e[0] <= at(1, 9)), \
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
        # bewusste Abweichung wie x2: Der Blueprint hält das eigene Ausschalten für ein fremdes und warnt danach noch einmal („beendet“)
        add(f"x3 Einmal-Sperre: Lösen scheitert auch beim nächsten Start ({wie})", 60, e11b(3), kern=e11b(2), soc=100, ziel=100, werte="",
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

    def n60(s):  # wie 1.x: Beim Auslösen war die alte Reserve noch gemerkt, darum gilt die Sperre nicht – die Meldung nennt die Notstromreserve
        return (not s.errors and not fehler(s) and s.st[HOLD] == "on" and s.st[WERTE] == "{}" and not s.lh_modbus and s.st[RES] == "95"), \
            f"gesperrt {len(schrieb(s, BLOCK))}×, Merker {s.st[MARKER]}, Reserve {s.st[RES]} %, vorher {s.st[VORHER]}, Meldungen {[(a, m[:60]) for _, a, m in s.notes]}"
    add("n60 Einmal-Sperre: Start, während der Lauf davor noch die Reserve zurückstellt – über die Reserve", 20, n60, soc=100, ziel=95, werte="", eingaben=AUSFALL, web_dauer=5,
        user_events=start_halten(240) + [(at(10), HOLD, "off", U), (at(10, 1), ZIEL, "100.0", U)] + start_einmal(240, t=at(10, 2)))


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


def golden(de, en):
    alt = json.loads(GOLDEN.read_text(encoding="utf-8")) if GOLDEN.exists() else {"szenarien": []}
    P = proben(de)
    stand = hashlib.sha256(Path(de).read_bytes() + Path(en).read_bytes() + Path(W.__file__).read_bytes()).hexdigest()[:16]
    if alt.get("stand") != stand:  # andere Blueprints oder andere Welt: jede Spur neu
        alt = {"szenarien": []}
    out = {"blueprint_de": Path(de).name, "blueprint_en": Path(en).name, "stand": stand, "proben": _kodieren(P), "szenarien": []}
    namen = set()
    fehlt = 0
    for sz in szenarien(P):
        assert sz["name"] not in namen, "doppelter Name " + sz["name"]
        namen.add(sz["name"])
        d = _def(sz)
        frueher = next((g for g in alt["szenarien"] if all(g.get(k) == d[k] for k in d)), None)
        if frueher:
            out["szenarien"].append(frueher)
            continue
        eintrag = dict(d)
        for sprache, pfad in (("de", de), ("en", en)):
            w = lauf(W.BlueprintAusfuehrer(pfad), sz)
            ok, msg = bewerten(sz, w)
            if not ok:
                fehlt += 1
            print(f"{'ok ' if ok else 'FEHLER'} {sz['name']} [{sprache}]: {msg}", flush=True)
            eintrag[sprache] = json.loads(json.dumps(spur(w), ensure_ascii=False, default=str))
        out["szenarien"].append(eintrag)
    GOLDEN.parent.mkdir(exist_ok=True)
    GOLDEN.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"\n{len(out['szenarien'])} Szenarien eingefroren, Erwartungen von 1.x mit dem Blueprint verfehlt: {fehlt}")


def pruefen(laut=False):
    g = json.loads(GOLDEN.read_text(encoding="utf-8"))
    P = _dekodieren(g["proben"])
    liste = {sz["name"]: sz for sz in szenarien(P)}
    ok = gesamt = erwartung = anders = abweichungen = 0
    for eintrag in g["szenarien"]:
        sz = liste.get(eintrag["name"])
        if sz is None or _def(sz) != {k: eintrag[k] for k in ("name", "minuten", "welt")}:
            print(f"VERALTET {eintrag['name']}: Szenario geändert – Golden neu erzeugen")
            gesamt += 2
            continue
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
                    print(f"{fertig} {sz['name']} [{sprache}], bewusst anders: {msg}" + ("" if ist != soll else " – Spur gleich, keine Abweichung"))
                abweichungen += 1
                continue
            if ist == soll and e_ok:
                ok += 1
                if laut:
                    print(f"ok  {sz['name']} [{sprache}]: {msg}")
                continue
            print(f"FEHLER {sz['name']} [{sprache}]" + ("" if e_ok else f" – Erwartung von 1.x verfehlt: {msg}"))
            for k in ("zustaende", "soc", "spitze", "sperre", "raten"):
                if ist[k] != soll[k]:
                    print(f"   {k}: Kern {ist[k]} / Blueprint {soll[k]}")
            a, b = ist["spur"], soll["spur"]
            for i in range(max(len(a), len(b))):
                x = a[i] if i < len(a) else None
                y = b[i] if i < len(b) else None
                if x != y:
                    print(f"   erster Unterschied bei Eintrag {i}:\n     Kern      {x}\n     Blueprint {y}")
                    break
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
