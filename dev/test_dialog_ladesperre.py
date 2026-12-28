"""Dialog „Laden & Halten“: Der Abschnitt „Ladesperre“ ist beim Umzug aufgeklappt (Z-200). Läuft im HA-Abbild:
docker run --rm --network none -v "$PWD:/w:ro" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:<Fassung> dev/test_dialog_ladesperre.py"""
import sys

sys.path.insert(0, ".")
from custom_components.byd_hvs_manager.config_flow import _halten_schema  # noqa: E402
from custom_components.byd_hvs_manager.const import CONF_LADESPERRE_STUFE  # noqa: E402

fehler = 0
for name, o, alte, soll in (
        ("ohne alte Automation: zugeklappt wie bisher", {}, [], True),
        ("alte läuft, eigene Stufe noch nie gespeichert: offen", {}, ["automation.x"], False),
        ("alte läuft, eigene Stufe „Aus“: offen", {CONF_LADESPERRE_STUFE: "aus"}, ["automation.x"], False),
        ("alte läuft, eigene beobachtet schon: zu", {CONF_LADESPERRE_STUFE: "beobachten"}, ["automation.x"], True)):
    abschnitt = next(v for k, v in _halten_schema(o, {}, alte).schema.items() if str(k) == "ladesperre")
    ok = abschnitt.options["collapsed"] is soll
    fehler += not ok
    print("✓" if ok else "✗", name)
print(f"\n{4 - fehler} bestanden, {fehler} fehlgeschlagen")
sys.exit(1 if fehler else 0)
