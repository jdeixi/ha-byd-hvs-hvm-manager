"""Diagnose: Meldungsziele und Links stehen nirgends drin (Anleitung, Kapitel 9). Braucht Home Assistant – im HA-Image:

    docker run --rm -v "$PWD:/w:ro" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:<tag> dev/test_diagnose_sauber.py

Prüft die Bereinigung, die ``async_get_config_entry_diagnostics`` zum Schluss über alle Daten legt, mit einem Fehler der
Steuerung, wie ihn ``treiber.py`` merkt (``letzte`` → ``fehler`` → ``dienst``/``text``).
"""
import sys

sys.path.insert(0, ".")
from custom_components.fronius_battery_manager import diagnostics as D  # noqa: E402

fehler = gesamt = 0


def check(name, ok, info=""):
    global fehler, gesamt
    fehler += not ok
    gesamt += 1
    print(("✓ " if ok else "✗ ") + name + (f"  ({info})" if info else ""))


sauber = lambda t: D._ohne_ziel(D._sauber(t, ("/config/",), ("akku-keller",)))  # noqa: E731
roh = {"steuerung": {"stufe": "aktiv", "letzte": {"fehler": {
    "zeit": "2026-12-11T12:00:00+01:00", "dienst": "notify.mobile_app_testhandy",
    "text": "Fehler bei notify.mobile_app_testhandy: https://mein.example.org/akku?x=1 nicht erreichbar, "
            "akku-keller:8080 192.0.2.10 /config/byd_hvs_logger/x.json"}}},
    "liste": ["notify.mobile_app_testhandy2", "homeassistant://navigate/akku"], "zahl": 3, "an": True}
neu = D._tief(roh, sauber)
text = repr(neu)
for wort in ("testhandy", "example.org", "navigate", "akku-keller", "192.0.2", "/config/"):
    check(f"„{wort}“ ist weg", wort not in text, text if wort in text else "")
check("Dienst bleibt als Art erkennbar", neu["steuerung"]["letzte"]["fehler"]["dienst"] == "notify.<…>",
      neu["steuerung"]["letzte"]["fehler"]["dienst"])
check("Zeit, Zahlen und Wahrheitswerte unverändert", neu["steuerung"]["letzte"]["fehler"]["zeit"] == roh["steuerung"][
    "letzte"]["fehler"]["zeit"] and neu["zahl"] == 3 and neu["an"] is True)
check("Entitäts-IDs bleiben", D._ohne_ziel("input_select.akku_modus / sensor.byd_soc") == "input_select.akku_modus / sensor.byd_soc")
print(f"{gesamt - fehler} bestanden, {fehler} fehlgeschlagen")
sys.exit(1 if fehler else 0)
