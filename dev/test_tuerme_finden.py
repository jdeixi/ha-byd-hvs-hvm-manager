"""Türme-Sensor von byd_hvs finden (tuerme.py): Vorgabe, Seriennummer in der ID, deaktiviert, mehrdeutig, Rollen.
Braucht Home Assistant – im HA-Image:

    docker run --rm -v "$PWD:/w:ro" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:<tag> dev/test_tuerme_finden.py

Ohne laufendes HA: Ersatz für ``hass.states`` und das Entitäten-Register (wie dev/test_je_turm_altbestand.py).
"""
from types import SimpleNamespace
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


def eintrag(eid, uid, platform="byd_hvs", disabled=None):
    return SimpleNamespace(entity_id=eid, unique_id=uid, platform=platform, domain=eid.split(".")[0], disabled_by=disabled)


def hass(zustaende, eintraege):
    reg = SimpleNamespace(entities={e.entity_id: e for e in eintraege})
    T.er.async_get = lambda _h: reg  # Ersatz für das Register
    st = {eid: SimpleNamespace(state=str(v[0]), attributes=v[1] if isinstance(v, tuple) else {})
          for eid, v in zustaende.items()}
    return SimpleNamespace(states=SimpleNamespace(get=st.get))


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

print(f"\n{gesamt - fehler} bestanden, {fehler} fehlgeschlagen")
sys.exit(1 if fehler else 0)
