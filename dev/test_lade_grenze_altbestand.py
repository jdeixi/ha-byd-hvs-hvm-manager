"""Lade-Grenze im Altbestand: Umzug-Vorgaben, Urteil der Aufräum-Liste, Vorgaben im Dialog „Bremsen“. Braucht Home
Assistant – im HA-Image:

    docker run --rm -v "$PWD:/w:ro" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:<tag> dev/test_lade_grenze_altbestand.py

Ohne laufendes HA: ein Ersatz für ``hass`` mit den alten Automationen (Blueprint-Pfad und Eingaben wie in HA ab 2024.12,
``raw_blueprint_inputs``). Geprüft wird, was beim Umzug gemerkt wird (``lade_grenze_vorgaben``, ``steuer_fuer_umzug``),
welche Vorgaben der Dialog „Bremsen“ zeigt (``bremsen_vorgaben``: eine Option je Entität aus alter Lade-Bremse und alter
Lade-Grenze) und das Urteil der Aufräum-Liste: „kann gelöscht werden“ nur, wenn kein Wert der alten Lade-Grenze verloren
geht – auch nicht ihr Skript nach dem Lösen.
"""
from types import SimpleNamespace
import sys

sys.path.insert(0, ".")
from custom_components.fronius_battery_manager import altbestand as A  # noqa: E402
from custom_components.fronius_battery_manager import aufraeumen as AR  # noqa: E402
from custom_components.fronius_battery_manager.config_flow import bremsen_vorgaben  # noqa: E402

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


LG = {"soc_entity": "sensor.wr_soc", "power_entity": "sensor.akku_leistung", "mode_entity": "input_select.akku_modus",
      "storage_mode_entity": "select.wr_steuermodus", "pv_limit_entity": "number.wr_pv_grenze",
      "cap_mode_entity": "input_select.meine_grenze", "cap_values_entity": "input_text.meine_grenze_werte",
      "cap_memo_entity": "input_text.meine_grenze_merker", "backup_entities": ["binary_sensor.notstrom"],
      "option_pv_limit": "pv_charge_limit", "release_actions": [{"action": "script.raten_zuruecksetzen"}]}
SOLL = {"lb_leistung": "sensor.akku_leistung", "lb_pv_grenze": "number.wr_pv_grenze", "lg_stufe": "input_select.meine_grenze",
        "lg_werte": "input_text.meine_grenze_werte", "lg_merker": "input_text.meine_grenze_merker",
        "lg_backup": ["binary_sensor.notstrom"], "lb_opt_pv": "pv_charge_limit", "lg_skript": "script.raten_zuruecksetzen"}
alt = auto("automation.alte_lade_grenze", "fronius_akku_lade_grenze.yaml", LG)
h = hass(alt)

# ---- Umzug ----
v = A.lade_grenze_vorgaben(h)
check("Vorgaben: alle Eingaben mit Feld, Skript nach dem Lösen", v == SOLL, v)
check("Vorgaben: englischer Blueprint ebenso",
      A.lade_grenze_vorgaben(hass(auto("automation.x", "fronius_akku_lade_grenze_en.yaml", LG))) == SOLL)
check("Vorgaben: zwei alte Lade-Grenzen → keine",
      A.lade_grenze_vorgaben(hass(alt, auto("automation.y", "fronius_akku_lade_grenze.yaml", LG))) == {})
check("Vorgaben: Skript mit Daten → nicht übernommen",
      "lg_skript" not in A.lade_grenze_vorgaben(hass(auto("automation.x", "fronius_akku_lade_grenze.yaml",
                                                          {**LG, "release_actions": [{"action": "script.x", "data": {"a": 1}}]}))))
check("Vorgaben: script.turn_on auf ein Skript → das Skript",
      A.lade_grenze_vorgaben(hass(auto("automation.x", "fronius_akku_lade_grenze.yaml", {**LG, "release_actions": [
          {"action": "script.turn_on", "target": {"entity_id": "script.y"}}]})))["lg_skript"] == "script.y")
u = A.steuer_fuer_umzug(h)
check("Umzug merkt die Lade-Grenze (ohne Stufe von 2.0)", u.get("lade_grenze") == SOLL, u)
check("Umzug: Lade-Bremse und andere bleiben leer", set(u) == {"lade_grenze"}, sorted(u))
lb = A.lade_bremse_vorgaben(hass(auto("automation.lb", "fronius_akku_lade_bremse.yaml", {
    "pv_limit_entity": "number.andere_grenze", "cap_mode_entity": "input_select.meine_grenze",
    "cap_memo_entity": "input_text.meine_grenze_merker"})))
check("Lade-Bremse ab 1.53.0: Stufe und Merker der Lade-Grenze als lg_…",
      lb == {"lb_pv_grenze": "number.andere_grenze", "lg_stufe": "input_select.meine_grenze",
             "lg_merker": "input_text.meine_grenze_merker"}, lb)

# ---- Dialog „Bremsen“: eine Option je Entität ----
vb, vg = bremsen_vorgaben({}, SOLL)
check("nur alte Lade-Grenze: PV-Ladebegrenzung usw. im Abschnitt Lade-Bremse",
      vb == {"lb_leistung": "sensor.akku_leistung", "lb_pv_grenze": "number.wr_pv_grenze", "lb_opt_pv": "pv_charge_limit"}, vb)
check("nur alte Lade-Grenze: ihre eigenen im Abschnitt Lade-Grenze", vg == {k: x for k, x in SOLL.items() if k.startswith("lg_")}, vg)
vb, vg = bremsen_vorgaben(lb, {})
check("nur alte Lade-Bremse: Stufe und Merker der Lade-Grenze im Abschnitt Lade-Grenze",
      vb == {"lb_pv_grenze": "number.andere_grenze"} and vg == {"lg_stufe": "input_select.meine_grenze",
                                                                 "lg_merker": "input_text.meine_grenze_merker"}, (vb, vg))
vb, vg = bremsen_vorgaben({**lb, "lg_stufe": "input_select.aus_der_bremse"}, SOLL)
check("beide: PV-Ladebegrenzung aus der Lade-Bremse, Stufe aus der Lade-Grenze",
      vb["lb_pv_grenze"] == "number.andere_grenze" and vb["lb_leistung"] == "sensor.akku_leistung"
      and vg["lg_stufe"] == "input_select.meine_grenze" and "lb_pv_grenze" not in vg and "lg_stufe" not in vb, (vb, vg))

# ---- Aufräum-Liste: Urteil für die EINZIGE alte Lade-Grenze ----
# Optionen, wie sie der Dialog „Bremsen“ nach dem Speichern hält (dazu die gemeinsamen Rollen aus „Akku-Steuerung“)
GEMEINSAM = {"st_soc": "sensor.wr_soc", "st_modus": "input_select.akku_modus", "st_steuermodus": "select.wr_steuermodus"}
OPT = {**GEMEINSAM, **SOLL}


def urteil(options, gemerkt=None, ent=alt):
    return A._eingaben_urteil(h, "lade_grenze", options, gemerkt or {}, ent)


check("Dialog nie gespeichert → „erst den Dialog speichern“", urteil(GEMEINSAM)[0] == AR.SPEICHERN, urteil(GEMEINSAM))
check("alles gespeichert → „kann gelöscht werden“", urteil(OPT) == (AR.WEG, ()), urteil(OPT))
ohne = {k: x for k, x in OPT.items() if k != "lg_skript"}
check("Skript nicht gespeichert → „erst speichern“ (sonst ginge es verloren)", urteil(ohne)[0] == AR.SPEICHERN, urteil(ohne))
check("Skript beim Umzug gemerkt → „kann gelöscht werden“", urteil(ohne, {"lade_grenze": SOLL}) == (AR.WEG, ()))
check("anderes Skript in den Optionen → „selbst vergleichen“", urteil({**OPT, "lg_skript": "script.anders"})[0] == AR.ANDERS)
check("andere PV-Ladebegrenzung in den Optionen → „selbst vergleichen“",
      urteil({**OPT, "lb_pv_grenze": "number.andere"})[0] == AR.ANDERS)
r = urteil({k: x for k, x in OPT.items() if k != "st_soc"})
check("Ladestand nirgends in 2.0 → „selbst prüfen“ mit der Entität", r == (AR.FREMD, ("sensor.wr_soc",)), r)
# Grenzfall: alte Lade-Bremse und alte Lade-Grenze nennen verschiedene PV-Ladebegrenzungen. Der Dialog zeigt die der
# Lade-Bremse (bremsen_vorgaben) – die Lade-Grenze darf dann nie „kann gelöscht werden“ heißen.
lb_alt = auto("automation.alte_lade_bremse", "fronius_akku_lade_bremse.yaml", {"pv_limit_entity": "number.andere_grenze"})
h2 = hass(alt, lb_alt)
vb2, vg2 = bremsen_vorgaben(A.lade_bremse_vorgaben(h2), A.lade_grenze_vorgaben(h2))
gesp = {**GEMEINSAM, **vb2, **vg2}  # so speichert der Dialog ohne Änderung
r_vor = A._eingaben_urteil(h2, "lade_grenze", GEMEINSAM, {}, alt)
r_nach = A._eingaben_urteil(h2, "lade_grenze", gesp, {}, alt)
check("verschiedene PV-Ladebegrenzungen: Dialog zeigt die der Lade-Bremse", gesp["lb_pv_grenze"] == "number.andere_grenze", gesp)
check("verschiedene PV-Ladebegrenzungen: vor dem Speichern „erst speichern“, danach „selbst vergleichen“, nie „weg“",
      r_vor[0] == AR.SPEICHERN and r_nach[0] == AR.ANDERS, (r_vor, r_nach))
blind = SimpleNamespace(entity_id="automation.z", referenced_blueprint=None)
check("ohne Blueprint-Eingaben → „nicht lesbar“", urteil(OPT, ent=blind)[0] == AR.UNLESBAR)
check("Aufräum-Liste kennt die Lade-Grenze (Stufe, Blueprints)", A._AUFRAEUM["lade_grenze"][2] == A.LADE_GRENZE_BLUEPRINTS
      and "fronius_akku_lade_grenze_en.yaml" in A.ALLE_BLUEPRINTS)

print(f"{gesamt - fehler} bestanden, {fehler} fehlgeschlagen")
sys.exit(1 if fehler else 0)
