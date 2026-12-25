"""Türme-, Leistungs- und Spannungs-Sensor von byd_hvs finden (tuerme.py): Vorgabe, Seriennummer in der ID, deaktiviert,
mehrdeutig, Rollen und was jede Funktion daraus baut (Z-163).
Braucht Home Assistant – im HA-Image:

    docker run --rm -v "$PWD:/w:ro" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:<tag> dev/test_tuerme_finden.py

Ohne laufendes HA: Ersatz für ``hass.states`` und das Entitäten-Register (wie dev/test_je_turm_altbestand.py).
"""
import asyncio
from types import SimpleNamespace
from unittest import mock
import sys

sys.path.insert(0, ".")
from custom_components.byd_hvs_manager import tuerme as T  # noqa: E402
from custom_components.byd_hvs_manager.kalibrierhilfe import kalib_rollen  # noqa: E402
from custom_components.byd_hvs_manager.lade_grenze import lade_grenze_rollen  # noqa: E402
from custom_components.byd_hvs_manager.netzladen_sanft import sanft_rollen  # noqa: E402

fehler = gesamt = 0
SN = "sensor.byd_battery_testserial123_towers"


def check(name, ok, info=""):
    global fehler, gesamt
    fehler += not ok
    gesamt += 1
    print(("✓ " if ok else "✗ ") + name + (f"  ({info})" if info != "" else ""))


def eintrag(eid, uid, platform="byd_hvs", disabled=None, akku="A"):
    return SimpleNamespace(entity_id=eid, unique_id=uid, platform=platform, domain=eid.split(".")[0], disabled_by=disabled,
                           config_entry_id=akku)


def hass(zustaende, eintraege, akkus=(("A", None),)):
    reg = SimpleNamespace(entities={e.entity_id: e for e in eintraege})
    T.er.async_get = lambda _h: reg  # Ersatz für das Register
    st = {eid: SimpleNamespace(state=str(v[0]), attributes=v[1] if isinstance(v, tuple) else {})
          for eid, v in zustaende.items()}
    return SimpleNamespace(states=SimpleNamespace(get=st.get), config_entries=SimpleNamespace(
        async_entries=lambda d: [SimpleNamespace(entry_id=i, disabled_by=a) for i, a in akkus]))


h = hass({"sensor.byd_towers": "2"}, [eintrag("sensor.byd_towers", "byd_XYZ_towers")])
check("sensor.byd_towers da: bleibt", T.finden(h) == T.VORGABE, T.finden(h))
o = {"lg_stufe": "x"}
check("sensor.byd_towers da: Optionen unverändert", T.mit_tuerme(h, o) is o)

h = hass({SN: "2"}, [eintrag(SN, "byd_TESTSERIAL123_towers")])
check("ID mit Seriennummer: gefunden", T.finden(h) == SN, T.finden(h))
check("Vorgabe für Dialog/BMS-Log", T.vorgabe(h) == SN)
o = T.mit_tuerme(h, {"lg_tuerme": "", "ns_tuerme": None})
check("leere Rollen gefüllt", all(o.get(k) == SN for k in T.ROLLEN), o)
o = T.mit_tuerme(h, {"lg_tuerme": "sensor.meine_tuerme"})
check("eingetragene Rolle geht vor", o["lg_tuerme"] == "sensor.meine_tuerme" and o["ns_tuerme"] == SN, o)
LG = {"st_soc": "sensor.s", "st_modus": "input_select.m", "st_steuermodus": "select.s", "lb_pv_grenze": "number.p",
      "lb_leistung": "sensor.l"}
NS = {"st_modus": "input_select.m", "st_leistung": "input_number.l", "st_steuermodus": "select.s", "st_netz_laden": "number.n"}
r = lade_grenze_rollen(T.mit_tuerme(h, LG))
check("Lade-Grenze: Rolle", r is not None and r.tuerme == SN, r and r.tuerme)
r = sanft_rollen(T.mit_tuerme(h, NS))
check("Sanft: Rolle", r is not None and r.tuerme == SN, r and r.tuerme)
r = kalib_rollen(T.mit_tuerme(h, {"st_steuermodus": "select.s", "kh_entladegrenze": "number.e"}))
check("Kalibrierhilfe: Rolle", r is not None and r.tuerme == SN, r and r.tuerme)

h = hass({}, [eintrag(SN, "byd__towers")])
check("ohne Seriennummer (byd__towers): gefunden, auch ohne Zustand", T.finden(h) == SN)
h = hass({SN: "2"}, [eintrag(SN, "byd_SN1_towers", disabled="user")])
check("deaktiviert: nicht", T.finden(h) is None and T.vorgabe(h) == T.VORGABE)
h = hass({SN: "2"}, [eintrag(SN, "byd_SN1_towers", platform="template")])
check("andere Plattform: nicht", T.finden(h) is None)
h = hass({"sensor.x": "2"}, [eintrag("sensor.x", "byd_SN1_tower1_module1"), eintrag("sensor.y", "byd_SN1_towers_alt"),
                             eintrag("number.z", "byd_SN1_towers")])
check("Modul, falsches Ende, keine sensor-Domain: nicht", T.finden(h) is None)
check("nichts gefunden: Optionen unverändert", T.mit_tuerme(h, {}) == {})

alt = "sensor.byd_towers_2"
h = hass({SN: "2"}, [eintrag(alt, "byd__towers"), eintrag(SN, "byd_SN1_towers")])
check("verwaister Eintrag ohne Zustand: der lebende gilt", T.finden(h) == SN, T.finden(h))
h = hass({SN: "2", alt: ("2", {"restored": True})}, [eintrag(alt, "byd__towers"), eintrag(SN, "byd_SN1_towers")])
check("Platzhalter (restored): der lebende gilt", T.finden(h) == SN, T.finden(h))
h = hass({SN: "2", alt: "1"}, [eintrag(alt, "byd_SN2_towers"), eintrag(SN, "byd_SN1_towers")])
check("zwei lebende: mehrdeutig → Vorgabe", T.finden(h) is None and T.mit_tuerme(h, {}) == {})

# ---- Akku-Leistung und -Spannung in jeder Funktion, die sie liest (Z-163) ----
from custom_components.byd_hvs_manager import (ausgleich, entlade_bremse, halten, kalibrierhilfe, lade_bremse,  # noqa: E402
                                               lade_grenze, ladesperre)

P, U = "sensor.byd_battery_testserial123_power", "sensor.byd_battery_testserial123_battery_voltage"
BYD = [eintrag(P, "byd_TESTSERIAL123_power"), eintrag(U, "byd_TESTSERIAL123_battery_voltage")]
OPT = {"st_soc": "sensor.s", "st_modus": "input_select.m", "st_steuermodus": "select.s", "st_netz_laden": "number.n",
       "st_netz_entladen": "number.e", "lb_pv_grenze": "number.p", "lh_reserve": "number.r", "eb_reserve": "number.r",
       "kh_entladegrenze": "number.g"}
TREIBER = (("Lade-Bremse", lade_bremse.LadeBremseTreiber), ("Lade-Grenze", lade_grenze.LadeGrenzeTreiber),
           ("Entlade-Bremse", entlade_bremse.EntladeBremseTreiber), ("Laden & Halten", halten.LadenHaltenTreiber),
           ("Ladesperre", ladesperre.LadesperreTreiber), ("Kalibrierhilfe", kalibrierhilfe.KalibrierhilfeTreiber),
           ("Ausgleichs-Halten", ausgleich.AusgleichTreiber))


def rollen(klasse, h, **mehr):
    """Die Rollen, mit denen der Treiber seinen Kern baut."""
    h.config = SimpleNamespace(language="de")
    t = klasse.__new__(klasse)
    t.hass, t.entry = h, SimpleNamespace(options={**OPT, **mehr}, entry_id="e", runtime_data=None)
    kerne = []
    klasse_test = type("T", (klasse,), {"stufe": "beobachten", "_kern_setzen": lambda _s, k: kerne.append(k),
                                        "_leer_sensor": lambda _s: None})
    t.__class__ = klasse_test
    ok = t._bauen()
    return kerne[0].r if ok and kerne else None


for name, klasse in TREIBER:
    anders, da = hass({P: "500", U: "210"}, BYD), hass({"sensor.byd_power": "1", P: "500", "sensor.byd_battery_voltage": "2"}, BYD)
    r = rollen(klasse, anders)
    check(f"{name}: Akku-Leistung bei anderer ID gefunden", r is not None and r.leistung == P, r and r.leistung)
    r = rollen(klasse, da)
    check(f"{name}: gibt es sensor.byd_power, bleibt er", r is not None and r.leistung == T.LEISTUNG, r and r.leistung)
    r = rollen(klasse, anders, lb_leistung="sensor.a", eb_leistung="sensor.a", lh_leistung="sensor.a", kh_leistung="sensor.a")
    check(f"{name}: eingetragener Sensor geht vor", r is not None and r.leistung == "sensor.a", r and r.leistung)
    r = rollen(klasse, hass({}, []))
    check(f"{name}: nichts gefunden, Vorgabe bleibt", r is not None and r.leistung == T.LEISTUNG, r and r.leistung)
r = rollen(kalibrierhilfe.KalibrierhilfeTreiber, hass({P: "500", U: "210"}, BYD))
check("Kalibrierhilfe: Spannung bei anderer ID gefunden", r is not None and r.spannung == U, r and r.spannung)
r = rollen(kalibrierhilfe.KalibrierhilfeTreiber, hass({P: "500", U: "210"}, BYD), kh_spannung="sensor.u")
check("Kalibrierhilfe: eingetragene Spannung geht vor", r is not None and r.spannung == "sensor.u", r and r.spannung)
h = hass({U: "210"}, [eintrag(U, "byd_TESTSERIAL123_max_battery_voltage"), eintrag(P, "byd_TESTSERIAL123_charge_power")])
check("ähnliche Kennung: nicht", T.kopf(h, T.SPANNUNG) == T.SPANNUNG and T.kopf(h, T.LEISTUNG) == T.LEISTUNG)
check("andere Entität: unverändert", T.kopf(h, "sensor.x") == "sensor.x" and T.kopf(h, None) is None)

# ---- Zwei Akkus: nie die Leistung des anderen zu den Zellwerten des ersten ----
B, ZWEI = eintrag("sensor.byd_battery_b2_power", "byd_B2_power", akku="B"), (("A", None), ("B", None))
A = eintrag(P, "byd_TESTSERIAL123_power")
check("zwei Akkus, beide da: der erste", T.kopf(hass({P: "500", B.entity_id: "6000"}, [A, B], ZWEI), T.LEISTUNG) == P)
check("zwei Akkus, der erste kommt später: trotzdem der erste",
      T.kopf(hass({P: ("500", {"restored": True}), B.entity_id: "6000"}, [A, B], ZWEI), T.LEISTUNG) == P)
check("zwei Akkus, Sensor des ersten abgeschaltet: Vorgabe, nicht der andere",
      T.kopf(hass({B.entity_id: "6000"}, [eintrag(P, "byd_TESTSERIAL123_power", disabled="user"), B], ZWEI), T.LEISTUNG) == T.LEISTUNG)
B0 = eintrag(T.LEISTUNG, "byd_B2_power", akku="B")
check("zwei Akkus, sensor.byd_power gehört zum zweiten: der Sensor des ersten",
      T.kopf(hass({P: "500", T.LEISTUNG: "6000"}, [A, B0], ZWEI), T.LEISTUNG) == P)
check("erster Akku abgeschaltet: der zweite", T.kopf(hass({B.entity_id: "6000"}, [A, B], (("A", "user"), ("B", None))), T.LEISTUNG) == B.entity_id)

# ---- Dialoge: ein in b21 gespeicherter Vorschlag zeigt den Sensor, mit dem 2.0 rechnet ----
from custom_components.byd_hvs_manager import config_flow as CF  # noqa: E402


def vorschlaege(schema):
    """Vorschläge aus einem Formular, auch aus seinen Abschnitten → {Option: Wert}"""
    aus = {}
    for k, v in schema.schema.items():
        if (d := getattr(k, "description", None)) and "suggested_value" in d:
            aus[str(k)] = d["suggested_value"]
        if hasattr(v, "schema") and hasattr(v.schema, "schema"):
            aus.update(vorschlaege(v.schema))
    return aus


def dialog(schritt, h, options):
    h.config = SimpleNamespace(language="de")
    f = CF.FroniusBatteryManagerOptionsFlow.__new__(CF.FroniusBatteryManagerOptionsFlow)
    f.hass, f._entry = h, SimpleNamespace(options=options, data={}, entry_id="e")
    f._vorgaben = lambda art: {}
    gezeigt = []
    f.async_show_form = lambda **kw: gezeigt.append(kw) or kw
    alte = {n: lambda *_a, **_k: [] for n in vars(CF.altbestand) if n.startswith("alte_")}  # keine alten Automationen
    with mock.patch.multiple(CF.altbestand, **alte):
        asyncio.run(getattr(f, f"async_step_{schritt}")())
    return vorschlaege(gezeigt[0]["data_schema"])


B21 = {"lh_leistung": T.LEISTUNG, "lb_leistung": T.LEISTUNG, "eb_leistung": T.LEISTUNG, "kh_leistung": T.LEISTUNG, "kh_spannung": T.SPANNUNG}
for schritt, soll in (("laden_halten", {"lh_leistung": P}), ("bremsen", {"lb_leistung": P, "eb_leistung": P}),
                      ("kalibrierhilfe", {"kh_leistung": P, "kh_spannung": U})):
    for was, o, will in (("nie gespeichert", {}, soll), ("in b21 gespeichert", B21, soll),
                         ("selbst eingetragen", {k: "sensor.a" for k in B21}, {k: "sensor.a" for k in soll})):
        v = dialog(schritt, hass({P: "500", U: "210"}, BYD), {**OPT, **o})
        check(f"Dialog {schritt}, {was}", {k: v.get(k) for k in soll} == will, {k: v.get(k) for k in soll})
    v = dialog(schritt, hass({T.LEISTUNG: "1", T.SPANNUNG: "2", P: "500", U: "210"}, BYD), {**OPT, **B21})
    check(f"Dialog {schritt}: gibt es sensor.byd_power, bleibt er", all(v.get(k) == B21[k] for k in soll), {k: v.get(k) for k in soll})

print(f"\n{gesamt - fehler} bestanden, {fehler} fehlgeschlagen")
sys.exit(1 if fehler else 0)
