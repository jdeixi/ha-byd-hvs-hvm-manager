"""Nachbau von fronius_modbus für den Wegwerf-HA 2.0 (nur Tests, nie in einem echten HA).

In configuration.yaml: ``fronius_modbus:``. Legt an (Plattform fronius_modbus, also auch im Filter „integration:
fronius_modbus“ der Dialoge zu finden):

- ``select.nachbau_wr_speicher_steuermodus`` – Optionen wie fronius_modbus (auto, charge_from_grid, …)
- ``number.nachbau_wr_netz_ladeleistung``, ``number.nachbau_wr_netz_entladeleistung``, ``number.nachbau_wr_notstromreserve``,
  ``number.nachbau_wr_pv_ladegrenze`` (Lade-Bremse; Vorgabe 12800 W), ``number.nachbau_wr_entladegrenze`` (Kalibrierhilfe;
  Vorgabe 12800 W)
- ``sensor.nachbau_wr_ladestand``
- ``select.nachbau_wr_eigenverbrauchs_optimierung`` (auto / manual) und ``number.nachbau_wr_ziel_einspeisung`` (W, ±1000000,
  Schritt 10) – wie fronius_modbus mit Web-Zugang: die Ziel-Einspeisung ist nur bei „manual“ lesbar (nach ``nachlauf``
  Sekunden) und behält ihren Wert (am Anfang 20 W)

Aktion ``fronius_modbus.nachbau_setzen`` (alles optional):
  fehler: true  → jedes Schreiben scheitert mit „Writing to the inverter failed: ModbusConnectionError“ (wie 01.12.)
  zahl_fehler: true → nur das Schreiben der Netz-Lade-/Entladeleistung scheitert (wie 10.12.: Modus gesetzt, 0 W)
  zahlen: {"netz_ladeleistung": 0} → Zahlen von außen setzen (kein Schreiben, z. B. der Wechselrichter fällt auf 0 W)
  weg: true     → alle Entitäten nicht verfügbar (HA überspringt dann Aufrufe ohne Fehler)
  soc: 42.5     → Ladestand
  modus: "auto" → Steuermodus von außen (kein Schreiben, z. B. der Wechselrichter fällt selbst zurück)
  optimierung: "auto" / einspeisung: 0 → Eigenverbrauchs-Optimierung / Ziel-Einspeisung von außen (von Hand im Fronius-Web)
  web_fehler: true → Schreiben über den Web-Zugang scheitert (Optimierung, Ziel-Einspeisung)
  web_tot: true    → Schreiben über den Web-Zugang „gelingt“, ändert aber nichts
  ziel_verlieren: 1 → die nächsten n Schreibbefehle der Ziel-Einspeisung „gelingen“, ändern aber nichts (B-082; in der
                   Liste als „ziel_einspeisung verloren“)
  ziel_max: 1000   → der Wechselrichter nimmt bei der Ziel-Einspeisung höchstens so viel (Betrag; 0 = keine Grenze)
  nachlauf: 4      → Sekunden, bis die Ziel-Einspeisung nach „manual“ lesbar ist (Vorgabe 0)
  verzoegern: {"notstromreserve": 20} → Schreiben dieser Zahl wird angenommen (steht in der Liste), wirkt aber erst nach
                   so vielen Sekunden (langsamer Web-Zugang; B-085). {} = alles sofort. {"steuermodus": 4} → jeder Befehl an den
                   Steuermodus braucht so lange, einer nach dem anderen; erst danach gilt er und steht in der Liste (Z-125)
  rueckfall: {"wert": "auto", "nach": 9} → ein zweites Programm schreibt den Steuermodus so viele Sekunden nach jedem
                   Setzen (auf einen anderen Wert) wieder auf „wert“ (B-073; nicht in der Liste). {} = aus
  pv_echt: true   → die PV-Ladegrenze wie fronius_modbus (laut Blueprint Lade-Grenze, 1.x 1.53.0): nur bei
                   „pv_charge_limit“ und „block_discharging“ verfügbar; das Wählen von „pv_charge_limit“ stellt sie aufs
                   Maximum (12800 W), „block_discharging“ nur mit pv_block_max: true (sonst behält sie ihren Wert).
                   false = immer verfügbar, behält ihren Wert (wie bisher)
  alt: {"input_boolean.x": 7200} → „zuletzt geändert“ dieser Entitäten so viele Sekunden zurück (Zustand bleibt; für
                   Bedingungen wie „seit einer Stunde aus“, die ein Wegwerf-HA sonst erst nach dieser Zeit erfüllt)
  merken: true  → Steuermodus, Zahlen und Ladestand stehen ab jetzt in ``nachbau_wr.json`` im Konfigurationsordner und gelten auch nach
                   einem Neustart oder Absturz von HA, wie bei einem echten Wechselrichter (dev/test_absturz_ha.mjs)
Beim Start von HA steht der Ladestand auf 50 %, außer in ``nachbau_soc.txt`` im Konfigurationsordner steht ein anderer.
Jeder gelungene Schreibvorgang steht in ``sensor.nachbau_wr_schreiben`` (Zustand = Anzahl, Attribut ``liste``).
"""

import asyncio
import json
from pathlib import Path

from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.helpers.discovery import async_load_platform

DOMAIN = "fronius_modbus"
OPTIONEN = ["auto", "pv_charge_limit", "discharge_limit", "charge_and_discharge_limit", "charge_from_grid",
            "discharge_to_grid", "block_discharging", "block_charging"]


class Zustand:
    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.fehler = False
        self.zahl_fehler = False
        self.weg = False
        self.soc = 50.0
        self.modus = "auto"
        self.zahlen = {"netz_ladeleistung": 0.0, "netz_entladeleistung": 0.0, "notstromreserve": 5.0, "pv_ladegrenze": 12800.0,
                       "entladegrenze": 12800.0}
        self.optimierung = "auto"
        self.einspeisung = 20.0
        self.web_fehler = False
        self.web_tot = False
        self.ziel_verlieren = 0
        self.ziel_max = 0.0
        self.nachlauf = 0.0
        self.verzoegern: dict = {}
        self.bus = asyncio.Lock()  # der Steuermodus nimmt einen Befehl nach dem anderen
        self.rueckfall: dict = {}
        self.pv_echt = False  # PV-Ladegrenze nur in pv_charge_limit / block_discharging (Lade-Grenze, 1.53.0)
        self.pv_block_max = False
        self.lesbar = False  # Ziel-Einspeisung lesbar (erst nach „manual“ und dem Nachlauf)
        self.liste: list = []
        self.entitaeten: list = []
        self.datei = Path(hass.config.path("nachbau_wr.json"))
        self.merken = False

    def laden(self) -> None:
        if self.datei.exists():
            d = json.loads(self.datei.read_text(encoding="utf-8"))
            self.modus, self.soc, self.merken = d["modus"], d["soc"], True
            self.zahlen.update(d["zahlen"])

    def sichern(self) -> None:
        """Nach dem laufenden Schreibvorgang: Dann steht der neue Wert schon in ``zahlen`` oder ``modus``."""
        if self.merken:
            stand = lambda: json.dumps({"modus": self.modus, "soc": self.soc, "zahlen": self.zahlen})  # noqa: E731
            self.hass.loop.call_soon(lambda: self.datei.write_text(stand(), encoding="utf-8"))

    def schreiben(self, was: str, wert) -> None:
        from homeassistant.exceptions import HomeAssistantError  # noqa: PLC0415
        if self.fehler or (self.zahl_fehler and was in ("netz_ladeleistung", "netz_entladeleistung")):
            raise HomeAssistantError("Writing to the inverter failed: ModbusConnectionError")
        self.liste.append([was, wert])
        self.sichern()
        self.hass.states.async_set("sensor.nachbau_wr_schreiben", str(len(self.liste)), {"liste": list(self.liste)})

    def web_schreiben(self, was: str, wert) -> bool:
        """Schreiben über den Web-Zugang. False = „gelingt“, ändert aber nichts (web_tot)."""
        from homeassistant.exceptions import HomeAssistantError  # noqa: PLC0415
        if self.web_fehler:
            raise HomeAssistantError("Fronius web API request failed")
        if self.web_tot:
            return False
        self.eintragen(was, wert)
        return True

    def eintragen(self, was: str, wert) -> None:
        self.liste.append([was, wert])
        self.sichern()
        self.hass.states.async_set("sensor.nachbau_wr_schreiben", str(len(self.liste)), {"liste": list(self.liste)})

    def optimierung_setzen(self, option: str) -> None:
        """Umschalten; bei „manual“ wird die Ziel-Einspeisung erst nach dem Nachlauf lesbar."""
        self.optimierung = option
        if option != "manual":
            self.lesbar = False
        elif not self.lesbar:
            if self.nachlauf > 0:
                @callback
                def lesbar(_jetzt) -> None:  # im Event-Loop (ohne @callback liefe es in einem Thread)
                    if self.optimierung == "manual":
                        self.lesbar = True
                        self.aktualisieren()
                from homeassistant.helpers.event import async_call_later  # noqa: PLC0415
                async_call_later(self.hass, self.nachlauf, lesbar)
            else:
                self.lesbar = True

    def pv_da(self) -> bool:
        """PV-Ladegrenze lesbar (mit pv_echt nur in pv_charge_limit / block_discharging)."""
        return not self.pv_echt or self.modus in ("pv_charge_limit", "block_discharging")

    def modus_gewaehlt(self, option: str) -> None:
        """Mit pv_echt: Wählen setzt die PV-Ladegrenze aufs Maximum (pv_charge_limit; block_discharging mit pv_block_max)."""
        if self.pv_echt and (option == "pv_charge_limit" or (option == "block_discharging" and self.pv_block_max)):
            self.zahlen["pv_ladegrenze"] = 12800.0

    def aktualisieren(self) -> None:
        for e in self.entitaeten:
            e.async_write_ha_state()


async def async_setup(hass: HomeAssistant, config) -> bool:
    z = hass.data[DOMAIN] = Zustand(hass)
    await hass.async_add_executor_job(z.laden)
    start = Path(hass.config.path("nachbau_soc.txt"))
    z.soc = await hass.async_add_executor_job(lambda: float(start.read_text(encoding="utf-8")) if start.exists() else z.soc)
    hass.states.async_set("sensor.nachbau_wr_schreiben", "0", {"liste": []})

    async def setzen(call: ServiceCall) -> None:
        d = call.data
        if "fehler" in d:
            z.fehler = bool(d["fehler"])
        if "zahl_fehler" in d:
            z.zahl_fehler = bool(d["zahl_fehler"])
        for k, v in dict(d.get("zahlen") or {}).items():
            z.zahlen[k] = float(v)
        if "weg" in d:
            z.weg = bool(d["weg"])
        if "soc" in d:
            z.soc = float(d["soc"])
        if "modus" in d:
            z.modus = str(d["modus"])
        for k in ("web_fehler", "web_tot"):
            if k in d:
                setattr(z, k, bool(d[k]))
        if "ziel_verlieren" in d:
            z.ziel_verlieren = int(d["ziel_verlieren"])
        if "ziel_max" in d:
            z.ziel_max = float(d["ziel_max"])
        if "nachlauf" in d:
            z.nachlauf = float(d["nachlauf"])
        if "verzoegern" in d:
            z.verzoegern = {k: float(v) for k, v in dict(d["verzoegern"] or {}).items()}
        if "rueckfall" in d:
            z.rueckfall = dict(d["rueckfall"] or {})
        for k in ("pv_echt", "pv_block_max"):
            if k in d:
                setattr(z, k, bool(d[k]))
        if "einspeisung" in d:
            z.einspeisung = float(d["einspeisung"])
        if "optimierung" in d:
            z.optimierung_setzen(str(d["optimierung"]))
        if "alt" in d:
            import time  # noqa: PLC0415
            for eid, sek in dict(d["alt"]).items():
                if (st := hass.states.get(eid)) is not None:  # gleicher Zustand, nur die Zeit zurück (force_update)
                    hass.states.async_set(eid, st.state, st.attributes, force_update=True, timestamp=time.time() - float(sek))
        if "merken" in d:
            z.merken = bool(d["merken"])
        z.sichern()
        if d.get("liste_leeren"):
            z.liste.clear()
            hass.states.async_set("sensor.nachbau_wr_schreiben", "0", {"liste": []})
        z.aktualisieren()

    hass.services.async_register(DOMAIN, "nachbau_setzen", setzen)
    for plattform in ("select", "number", "sensor"):
        hass.async_create_task(async_load_platform(hass, plattform, DOMAIN, {}, config))
    return True
