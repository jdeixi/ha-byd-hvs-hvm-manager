"""S-1 für Laden & Halten: Blueprint und Python-Ablauf durch dieselben Szenarien, Spuren vergleichen.

  python3 dev/s1/halten_s1.py golden <blueprint_de.yaml> <blueprint_en.yaml>   (braucht jinja2, pyyaml)
      fährt die Szenarien mit dem alten Blueprint, prüft sie mit den Erwartungen von 1.x und schreibt
      dev/s1/golden/laden_halten.json (nur fehlende oder geänderte Szenarien neu)
  python3 dev/s1/halten_s1.py pruefen [-v]
      fährt dieselben Szenarien mit laden_halten_kern.py, vergleicht jede Spur mit der eingefrorenen und prüft dazu die
      Erwartungen von 1.x

Szenarien und Erwartungen sind die aus ``dev/akku-steuerung/test_laden_halten.py`` von 1.x (v1.44.2), dazu „n…“ für
Wege, die dort fehlen (n28: „aus“ nach „Halten bis“, ab Blueprint v1.44.6; n29: aus und gleich wieder ein, ab v1.45.1;
n30–n42: Lade-Bremse gelöst → Sperre nach 10 s, ab v1.47.1, B-088). Zeitpunkte, die der alte Test aus einem Probelauf nahm (TZ: Akku-Steuerung wieder „Automatik“;
TZD: direkt gesperrt), rechnet der Probelauf mit dem Blueprint; sie stehen dann fest in der Datei.
"""
from __future__ import annotations

from datetime import datetime, timedelta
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

    def add(name, minuten, check, **kw):
        R.append({"name": name, "minuten": minuten, "welt": kw, "check": check})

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
        ok = (not s.errors and NIE_RESERVE(s) and frei(s) and s.st[STM] == "auto" and 1 <= len(f) <= 3 and all(hat(m, ("steht noch auf", "is still on")) for m in f)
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

    def m6b(s):
        aus = [t for t, a, m in s.notes if a == "ende"]
        d = (aus[0] - (TZ + timedelta(seconds=40))).total_seconds() if aus else None
        ok = (not s.errors and NIE_RESERVE(s) and s.st[HOLD] == "off" and s.st[MARKER] == "off" and not schrieb(s) and d is not None and d <= 3)
        return ok, f"beendet {d:.0f} s nach dem Ausfall, nie gesperrt" if d is not None else f"nicht beendet; Schalter {s.st[HOLD]}"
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
              and len(e) == 1 and "Entladen" in e[0] and e and [t for t, a, m in s.notes if a == "ende"][0] <= at(10, 5))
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

    def m17b(s):
        h = gehalten(s)
        return (not s.errors and NIE_RESERVE(s) and frei(s) and s.st[STM] == "auto" and len(im_wr(s, "auto")) == 1 and len(h) == 1 and hat(h[0], GESPERRT)), \
            f"am Ende gelöst: {frei(s)}, Reserve nie geschrieben: {NIE_RESERVE(s)}"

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
    add("n16 Notstromreserve: aus durch eine andere Automation (Knopf)", 20, keine, soc=60,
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

    def n41(s):  # der Takt „nachholen“ um :45 meldet ein misslungenes Lösen immer – bis dahin nichts
        vor = [n for n in s.notes if n[0] < at(15)]
        return (not s.errors and not vor), f"Meldungen vor 15:45: {len(vor)}"
    add("n41 Sperre liegengeblieben, Modbus hängt, Bremse löst sich – Lösen scheitert, keine Meldung bis zum Takt um :45", 35, n41,
        soc=60, merker="on", eingaben=MB, modbus_tot=[(at(0, 30), at(30))],
        user_events=[(at(0, 20), STM, BLOCK, None), (at(6), BREMSE, "on", None), (at(7), BREMSE, "off", None)])

    # um :00 läuft „nachholen“ vor dem Abgleich; scheitert er, setzt der Abgleich (Minute 2) neu und meldet das (wie bisher)
    def n42(s):
        h = [n for n in s.notes if n[0] >= at(30) and n[1] == "halten"]
        f = [n for n in s.notes if n[0] >= at(30) and n[1] == "fehler"]
        return (not s.errors and NIE_RESERVE(s) and haelt(s) and len(h) == 1 and len(f) == 1), \
            f"ab 16:00 „halten“ {len(h)}, „fehler“ {len(f)}"
    add("n42 Sperre: fällt vor :00 weg, Modbus hängt bis 16:02:45 – „nachholen“ scheitert, der Abgleich setzt und meldet", 36, n42,
        soc=60, eingaben=MB, rueckfall=(at(28), True), modbus_tot=[(at(29, 58), at(32, 45))], user_events=start_halten(minuten_bis=240))
    return R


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


def bewerten(sz, w):
    ok, msg = sz["check"](w)
    kw = sz["welt"]
    gewollt = (kw.get("eingaben") or {}).get("hold_block") or '"s": 1' in (kw.get("werte") or "") or kw.get("merker") == "on" \
        or any(e == WERTE for _, e, _, _ in kw.get("user_events") or ())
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
    out = {"blueprint_de": Path(de).name, "blueprint_en": Path(en).name, "proben": _kodieren(P), "szenarien": []}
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
    ok = gesamt = erwartung = 0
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
            e_ok, msg = bewerten(sz, w)
            erwartung += not e_ok
            ist = json.loads(json.dumps(spur(w), ensure_ascii=False, default=str))
            soll = eintrag[sprache]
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
    print(f"\n{ok}/{gesamt} Spuren gleich ({len(g['szenarien'])} Szenarien, je Deutsch und Englisch), Erwartungen von 1.x verfehlt: {erwartung}")
    return ok == gesamt and still


if __name__ == "__main__":
    if sys.argv[1] == "golden":
        golden(sys.argv[2], sys.argv[3])
    else:
        sys.exit(0 if pruefen("-v" in sys.argv) else 1)
