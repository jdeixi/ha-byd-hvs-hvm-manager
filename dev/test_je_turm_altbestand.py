"""„je Turm“ (1.x 1.63.0, Z-070) im Altbestand: Umzug-Vorgaben, Dialog-Vorgaben, Urteil der Aufräum-Liste, Einstellungen.
Braucht Home Assistant – im HA-Image:

    docker run --rm -v "$PWD:/w:ro" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:<tag> dev/test_je_turm_altbestand.py

Ohne laufendes HA: ein Ersatz für ``hass`` mit den alten Automationen (wie dev/test_lade_grenze_altbestand.py). Geprüft
wird, dass die neuen Eingaben der Blueprints 1.63.0 (``towers_entity`` bei Lade-Grenze und sanftem Netzladen,
``per_tower`` beim sanften Netzladen) beim Umzug und im Dialog ankommen und dass die Aufräum-Liste eine alte Automation
mit „Leistung je Turm“ nie „kann gelöscht werden“ nennt, solange 2.0 den Schalter nicht genauso hat.
"""
from types import SimpleNamespace
import sys

sys.path.insert(0, ".")
from custom_components.byd_hvs_manager import altbestand as A  # noqa: E402
from custom_components.byd_hvs_manager import aufraeumen as AR  # noqa: E402
from custom_components.byd_hvs_manager.config_flow import _sanft_schema  # noqa: E402
from custom_components.byd_hvs_manager.const import CONF_NS_JE_TURM  # noqa: E402
from custom_components.byd_hvs_manager.netzladen_sanft import sanft_einstellungen, sanft_rollen  # noqa: E402
from custom_components.byd_hvs_manager.lade_grenze import lade_grenze_rollen  # noqa: E402

fehler = gesamt = 0


def check(name, ok, info=""):
    global fehler, gesamt
    fehler += not ok
    gesamt += 1
    print(("✓ " if ok else "✗ ") + name + (f"  ({info})" if info != "" else ""))


def auto(eid, datei, eingaben):
    return SimpleNamespace(entity_id=eid, referenced_blueprint=f"jdeixi/{datei}",
                           raw_blueprint_inputs={"use_blueprint": {"path": f"jdeixi/{datei}", "input": dict(eingaben)}})


def hass(*automationen):
    return SimpleNamespace(data={"automation": SimpleNamespace(entities=list(automationen))})


# ---- Lade-Grenze: towers_entity ----
LG = {"cap_mode_entity": "input_select.meine_grenze", "cap_values_entity": "input_text.meine_grenze_werte",
      "cap_memo_entity": "input_text.meine_grenze_merker", "towers_entity": "sensor.meine_tuerme"}
v = A.lade_grenze_vorgaben(hass(auto("automation.lg", "fronius_akku_lade_grenze.yaml", LG)))
check("Lade-Grenze: Anzahl Türme übernommen", v.get("lg_tuerme") == "sensor.meine_tuerme", v)
v = A.lade_grenze_vorgaben(hass(auto("automation.lg", "fronius_akku_lade_grenze.yaml",
                                     {k: x for k, x in LG.items() if k != "towers_entity"})))
check("Lade-Grenze: ohne Eingabe keine Vorgabe (der Dialog zeigt sensor.byd_towers)", "lg_tuerme" not in v, v)
r = lade_grenze_rollen({"st_soc": "sensor.s", "st_modus": "input_select.m", "st_steuermodus": "select.s",
                        "lb_pv_grenze": "number.p", "lb_leistung": "sensor.l"})
check("Lade-Grenze: Rolle Anzahl Türme, Vorgabe sensor.byd_towers", r is not None and r.tuerme == "sensor.byd_towers",
      r and r.tuerme)
r = lade_grenze_rollen({"st_soc": "sensor.s", "st_modus": "input_select.m", "st_steuermodus": "select.s",
                        "lb_pv_grenze": "number.p", "lb_leistung": "sensor.l", "lg_tuerme": "sensor.meine_tuerme"})
check("Lade-Grenze: eigene Anzahl Türme", r is not None and r.tuerme == "sensor.meine_tuerme", r and r.tuerme)

# Aufräum-Liste: alte Lade-Grenze mit eigener Anzahl Türme – nie „kann gelöscht werden“, solange 2.0 sie nicht hat
LG_VOLL = {**LG, "soc_entity": "sensor.wr_soc", "power_entity": "sensor.akku_leistung", "mode_entity": "input_select.akku_modus",
           "storage_mode_entity": "select.wr_steuermodus", "pv_limit_entity": "number.wr_pv_grenze"}
lg_alt = auto("automation.alte_lade_grenze", "fronius_akku_lade_grenze.yaml", LG_VOLL)
h_lg = hass(lg_alt)
LG_OPT = {"st_soc": "sensor.wr_soc", "st_modus": "input_select.akku_modus", "st_steuermodus": "select.wr_steuermodus",
          "lb_leistung": "sensor.akku_leistung", "lb_pv_grenze": "number.wr_pv_grenze", "lg_stufe": "input_select.meine_grenze",
          "lg_werte": "input_text.meine_grenze_werte", "lg_merker": "input_text.meine_grenze_merker"}
r = A._eingaben_urteil(h_lg, "lade_grenze", LG_OPT, {}, lg_alt)
check("Lade-Grenze: Anzahl Türme nicht gespeichert → nie „kann gelöscht werden“", r[0] != AR.WEG, r)
r = A._eingaben_urteil(h_lg, "lade_grenze", {**LG_OPT, "lg_tuerme": "sensor.meine_tuerme"}, {}, lg_alt)
check("Lade-Grenze: Anzahl Türme gespeichert → „kann gelöscht werden“", r == (AR.WEG, ()), r)
r = A._eingaben_urteil(h_lg, "lade_grenze", {**LG_OPT, "lg_tuerme": "sensor.andere"}, {}, lg_alt)
check("Lade-Grenze: andere Anzahl Türme → „selbst vergleichen“", r[0] == AR.ANDERS, r)

# ---- Sanftes Netzladen: per_tower, towers_entity ----
NS = {"cell_max_entity": "sensor.zelle_max", "stage_entity": "input_select.mein_sanft",
      "memo_entity": "input_text.mein_sanft_merker", "values_entity": "input_text.mein_sanft_werte",
      "mode_entity": "input_select.akku_modus", "power_entity": "input_number.akku_ladeleistung",
      "storage_mode_entity": "select.wr_steuermodus", "grid_charge_entity": "number.wr_netz_laden",
      "stage1_power": 1000, "per_tower": True, "towers_entity": "sensor.meine_tuerme"}
alt = auto("automation.alte_sanft", "fronius_akku_netzladen_sanft.yaml", NS)
h = hass(alt)
v = A.sanft_vorgaben(h)
check("Sanft: „Leistung je Turm“ an übernommen (als Wahrheitswert)", v.get(CONF_NS_JE_TURM) is True, v)
check("Sanft: Anzahl Türme und Stufe-1-Leistung übernommen",
      v.get("ns_tuerme") == "sensor.meine_tuerme" and v.get("ns_stufe1_leistung") == 1000, v)
v = A.sanft_vorgaben(hass(auto("automation.x", "fronius_akku_netzladen_sanft_en.yaml", {**NS, "per_tower": False})))
check("Sanft (englisch): „Leistung je Turm“ aus übernommen", v.get(CONF_NS_JE_TURM) is False, v)
v = A.sanft_vorgaben(hass(auto("automation.x", "fronius_akku_netzladen_sanft.yaml",
                               {k: x for k, x in NS.items() if k != "per_tower"})))
check("Sanft: ohne Eingabe (Blueprint vor 1.63.0 oder Vorgabe) keine Vorgabe", CONF_NS_JE_TURM not in v, v)
u = A.steuer_fuer_umzug(h)
check("Umzug merkt „Leistung je Turm“", (u.get("sanft") or {}).get(CONF_NS_JE_TURM) is True, u.get("sanft"))

# Dialog: Vorgabe aus der alten Automation, eigene Einstellung geht vor
def schalter(o, vorgaben):
    s = _sanft_schema(o, vorgaben).schema
    for k, sec in s.items():
        if str(k) == "einstellungen":
            for kk in sec.schema.schema:
                if str(kk) == CONF_NS_JE_TURM:
                    return kk.default()
    return None


check("Dialog: ohne alte Automation aus", schalter({}, {}) is False)
check("Dialog: alte Automation mit „je Turm“ → an", schalter({}, A.sanft_vorgaben(h)) is True)
check("Dialog: eigene Einstellung „aus“ geht vor", schalter({CONF_NS_JE_TURM: False}, A.sanft_vorgaben(h)) is False)

# Einstellungen des Kerns
check("Kern: an nur mit True", sanft_einstellungen({CONF_NS_JE_TURM: True}, "de").je_turm is True
      and sanft_einstellungen({}, "de").je_turm is False and sanft_einstellungen({CONF_NS_JE_TURM: "ja"}, "de").je_turm is False)
r = sanft_rollen({"st_modus": "input_select.m", "st_leistung": "input_number.l", "st_steuermodus": "select.s",
                  "st_netz_laden": "number.n"})
check("Kern: Rolle Anzahl Türme, Vorgabe sensor.byd_towers", r is not None and r.tuerme == "sensor.byd_towers", r and r.tuerme)

# ---- Aufräum-Liste: Urteil für die EINZIGE alte Automation „Sanftes Netzladen“ ----
GEMEINSAM = {"st_modus": "input_select.akku_modus", "st_leistung": "input_number.akku_ladeleistung",
             "st_steuermodus": "select.wr_steuermodus", "st_netz_laden": "number.wr_netz_laden"}
EIGEN = {"ns_zelle_max": "sensor.zelle_max", "ns_stufe": "input_select.mein_sanft", "ns_merker": "input_text.mein_sanft_merker",
         "ns_werte": "input_text.mein_sanft_werte", "ns_stufe1_leistung": 1000, "ns_tuerme": "sensor.meine_tuerme"}


def urteil(options, gemerkt=None):
    return A._eingaben_urteil(h, "sanft", options, gemerkt or {}, alt)


r = urteil({**GEMEINSAM, **EIGEN})
check("„je Turm“ nicht gespeichert → „erst speichern“ (sonst ginge es verloren)", r[0] == AR.SPEICHERN, r)
r = urteil({**GEMEINSAM, **EIGEN, CONF_NS_JE_TURM: True})
check("„je Turm“ gespeichert → „kann gelöscht werden“", r == (AR.WEG, ()), r)
r = urteil({**GEMEINSAM, **EIGEN, CONF_NS_JE_TURM: False})
check("„je Turm“ in 2.0 aus → „selbst vergleichen“", r[0] == AR.ANDERS, r)
r = urteil({**GEMEINSAM, **EIGEN}, {"sanft": {CONF_NS_JE_TURM: True}})
check("„je Turm“ beim Umzug gemerkt → „kann gelöscht werden“", r == (AR.WEG, ()), r)

print(f"{gesamt - fehler} bestanden, {fehler} fehlgeschlagen")
sys.exit(1 if fehler else 0)
