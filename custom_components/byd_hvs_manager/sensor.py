"""Sensoren „BMS-Log nächster Lesevorgang“, „BMS-Log zuletzt angestoßen“, „BMS letzte Kalibrierung“, „Tagesarchiv“
und die Frühwarnung: „Schwächstes Modul“, „Nutzbare Kapazität“ (Tagesarchiv) und „SOC-Sprung unten“ (BMS-Log); dazu
„Ausgleich aufgeholt“ (Tagesarchiv, wie 1.x Begleit-Integration 1.2.0, B-095) und „Rückstand je Modul“ (Recorder,
modul_soc, wie 1.x 1.3.0, B-096).
Ab 0.9.0 dazu die vier Kennzahl-Sensoren über alle Zellen – die legt kennzahlen.py an, und nur wo die ID frei ist."""

from __future__ import annotations

from datetime import date, datetime
import re
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfElectricPotential, UnitOfEnergy, UnitOfPower
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import modul_soc, sma_lesen, steuern_kern
from .const import CONF_MODUL_TAUSCH
from .entity import IdMixin, device_info


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([BmsTimeSensor(entry, "bmslog_naechster"), BmsTimeSensor(entry, "bmslog_zuletzt"), BmsCalibrationSensor(entry),
                        WeakestModuleSensor(entry), CapacitySensor(entry), BalancingGainSensor(entry), SocJumpSensor(entry),
                        ArchivSensor(entry), ModuleLagSensor(entry),
                        WarnSensor(entry, "zellwarnung"), WarnSensor(entry, "fruehwarnung")])
    if entry.runtime_data.kennzahlen is not None:
        entry.runtime_data.kennzahlen.async_setup_sensors(async_add_entities)
    wr = entry.runtime_data.wr
    if wr is not None and wr.aktiv and wr.modul is not None:  # SMA bzw. Kostal nur lesen (Z-069, Z-071)
        async_add_entities([WrProbeSensor(entry, wr.typ), *(WrWertSensor(entry, wr.typ, k) for k in wr.modul.MESSEN)])
    if wr is not None and wr.geraetetest is not None and wr.geraetetest.erlaubt:  # Gerätetest Kostal/SMA (Stufe 4, Z-079)
        async_add_entities([GeraetetestSensor(entry, wr.typ)])
    if wr is not None and wr.steuern is not None and wr.steuern.erlaubt:  # Kostal/SMA steuern (Stufe 5)
        async_add_entities([WrSteuerungSensor(entry, wr.typ)])


def _tausch(entry: ConfigEntry) -> dict[str, str]:
    """Attribut modul_getauscht_am (1.x 1.6.0), nur wenn eingestellt: Es erklärt, warum ein Sensor nach dem Tausch keinen Wert
    hat oder weniger Tage zählt."""
    tag = entry.options.get(CONF_MODUL_TAUSCH)
    return {CONF_MODUL_TAUSCH: tag} if tag else {}


class BmsTimeSensor(IdMixin, SensorEntity):
    _attr_has_entity_name = True
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, entry: ConfigEntry, key: str) -> None:
        self._entry = entry
        self._key = key
        self._attr_translation_key = key
        self._attr_icon = "mdi:clock-outline" if key == "bmslog_naechster" else "mdi:clock-check-outline"
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = device_info(entry)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._entry.runtime_data.bms.add_listener(self.async_write_ha_state))

    @property
    def native_value(self) -> datetime | None:
        bms = self._entry.runtime_data.bms
        return bms.next_run if self._key == "bmslog_naechster" else bms.last


# Attribute wie beim command_line-Sensor des Paketteils bmslog (sensor.akku_letzte_kalibrierung_bms) – die Karten lesen sie
_SUMMARY_ATTRS = ("letzte_kalibrierung_soc", "letzte_kalibrierung_umin_mv", "kalibrierungen", "kalibrierungen_30_tage",
                  "ereignisse_24h", "letzter_fehler", "akku_uhr_versatz_s", "letzter_lauf", "anzahl", "von", "bis")


class BmsCalibrationSensor(IdMixin, SensorEntity):
    """Zeitpunkt der letzten SOC-Feinkalibrierung laut BMS-Ereignislog, dazu die Zusammenfassung als Attribute."""

    _attr_has_entity_name = True
    _attr_translation_key = "letzte_kalibrierung"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:battery-sync"

    def __init__(self, entry: ConfigEntry) -> None:
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_letzte_kalibrierung"
        self._attr_device_info = device_info(entry)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._entry.runtime_data.bms.add_listener(self.async_write_ha_state))

    @property
    def native_value(self) -> datetime | None:
        s = self._entry.runtime_data.bms.summary or {}
        return dt_util.parse_datetime(s["letzte_kalibrierung_iso"]) if s.get("letzte_kalibrierung_iso") else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        bms = self._entry.runtime_data.bms
        s = bms.summary or {}
        return {**{k: s.get(k) for k in _SUMMARY_ATTRS}, "quelle": bms.source, "liest_gerade": bms.reading}


# Nennkapazität je Modul (kWh) wie in der Akku-Zellen-Karte – für „Anteil der Nennkapazität“
_KWH = {"HVS": 2.56, "HVM": 2.76, "LVS": 4.0}
_MODULE = re.compile(r"sensor\.byd_tower_\d+_module_\d+")


# Werte und Attribute der drei Frühwarnungs-Sensoren – an einer Stelle, weil auch die Frühwarnung (warnungen.py) sie
# braucht, und zwar genau so, wie der Blueprint sie aus den Sensoren las.

def modul_wert(health) -> int | None:
    w = health.weakest
    return w["value"] if w else None


def modul_attribute(health) -> dict[str, Any]:
    w = health.weakest or {}
    return {k: w.get(k) for k in ("turm", "modul", "tage", "letzter_tag", "letzter_wert_mv", "soc_letzter_tag",
                                   "vergleich_mv", "aenderung_mv", "module_mv", "soc_grenze")}


def kapazitaet_wert(health) -> float | None:
    c = health.capacity
    return c["value"] if c else None


def kapazitaet_nenn(hass: HomeAssistant) -> float | None:
    typ = hass.states.get("sensor.byd_battery_type")
    per = _KWH.get(typ.state) if typ else None
    n = sum(1 for eid in hass.states.async_entity_ids("sensor") if _MODULE.fullmatch(eid))
    return round(per * n, 2) if per and n else None


def kapazitaet_attribute(hass: HomeAssistant, health) -> dict[str, Any]:
    c = health.capacity or {}
    nom = kapazitaet_nenn(hass)
    out = {k: c.get(k) for k in ("richtung", "gemessen_am", "dauer_h", "entnommen_kwh", "entnommen_am", "geladen_kwh",
                                 "geladen_am", "messungen", "kwh_je_100_soc")}
    out["nenn_kwh"] = nom
    out["anteil_nenn_prozent"] = round(100 * c["value"] / nom) if nom and c.get("value") else None
    return out


def sprung_attribute(bms) -> dict[str, Any]:
    s = bms.summary or {}
    j, o = s.get("sprung_unten") or {}, s.get("sprung_oben") or {}
    return {"zeit": j.get("zeit"), "soc_vorher": j.get("soc"), "ziel": j.get("ziel"), "umin_mv": j.get("umin_mv"),
            "mittel_letzte_5": s.get("sprung_unten_mittel_5"), "oben_punkte": o.get("punkte"), "oben_zeit": o.get("zeit")}


class _HealthSensor(IdMixin, SensorEntity):
    _attr_has_entity_name = True
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry: ConfigEntry, key: str) -> None:
        self._entry = entry
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = device_info(entry)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._entry.runtime_data.health.add_listener(self.async_write_ha_state))


class WeakestModuleSensor(_HealthSensor):
    """Tiefste Zelle des schwächsten Moduls minus Turm-Median beim tiefsten Ladestand (Median der letzten 7 Tage,
    an denen der Ladestand bis 10 % fiel – vergleichbar über die Jahreszeiten). Negativ = tiefer als die anderen."""

    _attr_device_class = SensorDeviceClass.VOLTAGE
    _attr_native_unit_of_measurement = UnitOfElectricPotential.MILLIVOLT
    _attr_suggested_display_precision = 0
    _attr_icon = "mdi:battery-alert-variant-outline"

    def __init__(self, entry: ConfigEntry) -> None:
        super().__init__(entry, "schwaechstes_modul")

    @property
    def native_value(self) -> int | None:
        return modul_wert(self._entry.runtime_data.health)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {**modul_attribute(self._entry.runtime_data.health), **_tausch(self._entry)}


class CapacitySensor(_HealthSensor):
    """Nutzbare Kapazität: zuletzt gemessene Energie von voll bis leer (sonst von leer bis voll) laut Tagesarchiv."""

    _attr_device_class = SensorDeviceClass.ENERGY_STORAGE
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_suggested_display_precision = 1
    _attr_icon = "mdi:battery-heart-variant"

    def __init__(self, entry: ConfigEntry) -> None:
        super().__init__(entry, "nutzbare_kapazitaet")

    @property
    def native_value(self) -> float | None:
        return kapazitaet_wert(self._entry.runtime_data.health)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return kapazitaet_attribute(self.hass, self._entry.runtime_data.health)


class BalancingGainSensor(_HealthSensor):
    """Ausgleich aufgeholt (aus 1.x Begleit-Integration 1.2.0, B-095): wie viel ein Modul in 30 Tagen gegenüber dem Median seines Turms durch den
    Ausgleich aufgeholt hat, gerechnet aus den Ausgleichsminuten im Tagesarchiv × Ausgleichsstrom (keine Messung).
    Zustand: das Modul mit dem größten Wert; je Modul und Zeitraum (7/30/90 Tage) in den Attributen – die Karte
    Akku-Zellen zeigt das im Modulkasten. + = aufgeholt, − = mehr ausgeglichen als der Median.
    Experimentell und darum standardmäßig deaktiviert: Erst wer ihn in HA aktiviert, bekommt Werte und die Zeile in der
    Karte."""

    _attr_native_unit_of_measurement = "Ah"
    _attr_suggested_display_precision = 2
    _attr_icon = "mdi:scale-unbalanced"
    _attr_entity_registry_enabled_default = False  # experimentell: nur, wer den Sensor bewusst aktiviert
    # keine Langzeitstatistik: der Zustand springt zwischen Modulen, und nach dem Abschalten bliebe sie stehen
    _attr_state_class = None

    def __init__(self, entry: ConfigEntry) -> None:
        super().__init__(entry, "ausgleich_aufgeholt")

    @property
    def native_value(self) -> float | None:
        b = self._entry.runtime_data.health.balancing
        return b["value"] if b else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        b = self._entry.runtime_data.health.balancing or {}
        return {**{k: b.get(k) for k in ("turm", "modul", "bis", "strom_ma", "module_ah_7", "module_ah_30", "module_ah_90",
                                          "tage_7", "tage_30", "tage_90", "tage_unvollstaendig_30")}, **_tausch(self._entry)}


class SocJumpSensor(IdMixin, SensorEntity):
    """Wie weit der Ladestand des BMS zuletzt unten danebenlag: Beim Erreichen von „leer“ (tiefste Zelle ≈ 2,85 V)
    zeigte es noch so viele Prozentpunkte mehr und setzte dann auf 1 % (BMS-Log, „Start end SOC calibration“)."""

    _attr_has_entity_name = True
    _attr_translation_key = "soc_sprung_unten"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_icon = "mdi:arrow-collapse-down"

    def __init__(self, entry: ConfigEntry) -> None:
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_soc_sprung_unten"
        self._attr_device_info = device_info(entry)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._entry.runtime_data.bms.add_listener(self.async_write_ha_state))

    @property
    def native_value(self) -> int | None:
        j = (self._entry.runtime_data.bms.summary or {}).get("sprung_unten")
        return j.get("punkte") if j else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return sprung_attribute(self._entry.runtime_data.bms)


class ArchivSensor(IdMixin, SensorEntity):
    """Neuester Tag im Tagesarchiv – gleich, wer schreibt (Integration oder Skript). Ist das nicht gestern, fehlt etwas.
    Das Attribut archiv_quelle sagt der Automation des Paketteils archiv, ob die Integration selbst schreibt."""

    _attr_has_entity_name = True
    _attr_translation_key = "tagesarchiv"
    _attr_device_class = SensorDeviceClass.DATE
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:archive-clock-outline"

    def __init__(self, entry: ConfigEntry) -> None:
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_tagesarchiv"
        self._attr_device_info = device_info(entry)

    async def async_added_to_hass(self) -> None:
        rt = self._entry.runtime_data
        self.async_on_remove(rt.archiv.add_listener(self.async_write_ha_state))
        self.async_on_remove(rt.health.add_listener(self.async_write_ha_state))

    @property
    def native_value(self) -> date | None:
        day = (self._entry.runtime_data.health.info or {}).get("neuester_tag")
        try:
            return date.fromisoformat(day) if day else None
        except ValueError:
            return None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        rt = self._entry.runtime_data
        info, a = rt.health.info or {}, rt.archiv
        mtime = info.get("geaendert")
        return {"tage": info.get("tage"), "geaendert": dt_util.utc_from_timestamp(mtime).isoformat() if mtime else None,
                "archiv_quelle": a.source, "letzter_lauf": a.last.isoformat() if a.last else None,
                "letzter_lauf_ok": a.ok, "ergebnis": a.result, "schreibt_gerade": a.writing,
                "energie_quelle": "wechselrichter" if a.energy else "bms", "energie_zaehler": list(a.energy) if a.energy else None,
                "tage_energie_zaehler": info.get("tage_zaehler"),
                "tageslogs_ordner": a.logs_dir, "tageslogs_heute": a.logs_today}


class WarnSensor(IdMixin, SensorEntity):
    """Zell- bzw. Frühwarnung (2.0): wann zuletzt gemeldet – bei „beobachten“: wann gemeldet worden wäre."""

    _attr_has_entity_name = True
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, entry: ConfigEntry, art: str) -> None:
        self._entry, self._art = entry, art
        self._attr_translation_key = art
        self._attr_unique_id = f"{entry.entry_id}_{art}"
        self._attr_device_info = device_info(entry)
        self._attr_icon = "mdi:battery-alert" if art == "zellwarnung" else "mdi:battery-clock-outline"

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._entry.runtime_data.warnungen.add_listener(self.async_write_ha_state))

    @property
    def native_value(self) -> datetime | None:
        z = (self._entry.runtime_data.warnungen.letzte.get(self._art) or {}).get("zeit")
        return dt_util.parse_datetime(z) if z else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        w = self._entry.runtime_data.warnungen
        z = w.letzte.get(self._art) or {}
        out = {"stufe": w.stufe(self._art), "titel": z.get("titel"), "text": z.get("text"),
               "stufe_damals": z.get("stufe"), "gesendet_an": z.get("gesendet_an")}
        if self._art == "zellwarnung":
            out["grund"] = z.get("grund")
        else:
            p = w.frueh_pruefung or {}
            out.update(befunde=z.get("befunde"), letzte_pruefung=p.get("zeit"), befunde_letzte_pruefung=p.get("befunde"))
        return out


class ModuleLagSensor(IdMixin, SensorEntity):
    """Rückstand je Modul (ab 1.3.0, „A mit C“): wie viel Ladung ein Modul gegenüber dem Median der Module seines Turms
    weniger hat (Ah, + = weniger geladen). Gemessen beim Laden an der Stufe um 3,34 V, dazwischen mit den
    Ausgleichsminuten fortgeschrieben, mit Spanne. Den Widerstand je Zelle lernt die Integration selbst aus den
    Stromsprüngen. Zustand: das Modul mit dem größten Rückstand; alles je Turm und Modul in den Attributen – die Karte
    Akku-Zellen zeigt es im Modulkasten. Experimentell und darum ab Werk deaktiviert: Erst wer ihn aktiviert, startet das
    Lernen (stündlich, aus dem Recorder)."""

    _attr_has_entity_name = True
    _attr_translation_key = "modul_rueckstand"
    _attr_native_unit_of_measurement = "Ah"
    _attr_suggested_display_precision = 2
    _attr_icon = "mdi:battery-sync-outline"
    _attr_entity_registry_enabled_default = False  # experimentell: nur, wer den Sensor bewusst aktiviert
    _attr_state_class = None  # keine Langzeitstatistik: der Zustand springt zwischen Modulen

    def __init__(self, entry: ConfigEntry) -> None:
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_modul_rueckstand"
        self._attr_device_info = device_info(entry)

    async def async_added_to_hass(self) -> None:
        ms = self._entry.runtime_data.modul_soc
        if ms is not None:
            self.async_on_remove(ms.add_listener(self.async_write_ha_state))

    def _data(self) -> list[dict]:
        ms = self._entry.runtime_data.modul_soc
        return ((ms.data if ms else None) or {}).get("tuerme", [])

    def _max(self) -> tuple[float, int, int] | None:
        cand = [(m["ah"], t["turm"], k + 1) for t in self._data() for k, m in enumerate(t["module"]) if m["ah"] is not None]
        return max(cand) if cand else None

    @property
    def native_value(self) -> float | None:
        m = self._max()
        return m[0] if m else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        tw, ms = self._data(), self._entry.runtime_data.modul_soc
        mx = self._max()

        def zeit(t):
            return dt_util.utc_from_timestamp(t).isoformat() if t else None

        def je(key):
            return [[m[key] for m in t["module"]] for t in tw]

        return {"turm": mx[1] if mx else None, "modul": mx[2] if mx else None,
                "rueckstand_ah": je("ah"), "spanne_ah": je("spanne"), "status": je("status"), "messwert_ah": je("messwert"),
                "gemessen_am": [[zeit(m["gemessen"]) for m in t["module"]] for t in tw],
                "ah_zelle": [t["ah_zelle"] for t in tw],
                "widerstand_spruenge": [t["spruenge"] for t in tw], "widerstand_min": modul_soc.R_MIN,
                "widerstand_bereit": [t["r_bereit"] for t in tw], "widerstand_modul_mohm": [t["r_modul"] for t in tw],
                # ab 1.x 1.4.1: üblicher Abstand der letzten Abfragen mit Strom; über dem Höchstwert (80 s) kommt kein Sprung dazu
                "abfrage_abstand_s": [t["abstand"] for t in tw], "abfrage_abstand_max_s": int(modul_soc.TAKT_MAX_S),
                "grund": [t["grund"] for t in tw], "uebersprungen": [t["skip"] for t in tw],
                "letzte_messung": [None if not t["letzte_messung"] else
                                   {"zeit": zeit(t["letzte_messung"]["t"]), "strom_a": t["letzte_messung"]["strom"],
                                    "zellen": t["letzte_messung"]["zellen"]} for t in tw],
                "strom_max_a": modul_soc.STROM_MAX_A, "stufen_mv": list(modul_soc.STUFEN),
                "letzter_lauf": ms.letzter_lauf.isoformat() if ms and ms.letzter_lauf else None,
                "fehler": ms.fehler if ms else None,
                # ab 1.3.1: Turmnummer je Listenplatz (fehlt einem Turm das Ergebnis, rutschen die übrigen nach vorn),
                # ob gerade gerechnet wird und warum ein Turm kein Ergebnis hat – die Karte zeigt sonst gar nichts
                "tuerme": [t["turm"] for t in tw], "rechnet": bool(ms and ms.rechnet),
                "ohne_ergebnis": dict((ms.info.get("ohne") or {}) if ms else {}),
                "hinweis": "keine_module" if ms and ms.info.get("tuerme") == [] else None,
                # ab 1.x 1.4.0: Dauerverlust je Modul gegen den Median (Ah/Tag, + = fällt weiter zurück), aus den Messungen
                "verlust_ah_tag": je("verlust"), "verlust_unsicherheit": je("verlust_sd"), "verlust_status": je("verlust_status"),
                "verlust_messungen": [t["verlust_messungen"] for t in tw], "verlust_tage": [t["verlust_tage"] for t in tw],
                "verlust_grenze_ah_tag": [t["verlust_grenze"] for t in tw],  # „keiner“ = sicher darunter
                "verlust_min": {"messungen": modul_soc.VERLUST_N, "tage": modul_soc.VERLUST_TAGE},
                "ausgleich_ma": [t["ausgleich_ma"] for t in tw], **_tausch(self._entry)}


class WrProbeSensor(IdMixin, SensorEntity):
    """Ergebnis der Lese-Probe von SMA (Z-069) bzw. Kostal (Z-071): bestanden / nicht bestanden / keine Verbindung,
    Einzelheiten als Attribute. Kennung und Name je Hersteller (``sma_probe`` bleibt wie in b12)."""

    _attr_has_entity_name = True
    _attr_icon = "mdi:clipboard-check-outline"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [sma_lesen.BESTANDEN, sma_lesen.NICHT_BESTANDEN, sma_lesen.KEINE_VERBINDUNG]

    def __init__(self, entry: ConfigEntry, typ: str) -> None:
        self._entry = entry
        self._attr_translation_key = f"{typ}_probe"
        self._attr_unique_id = f"{entry.entry_id}_{typ}_probe"
        self._attr_device_info = device_info(entry)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._entry.runtime_data.wr.add_listener(self.async_write_ha_state))

    @property
    def native_value(self) -> str | None:
        p = self._entry.runtime_data.wr.probe
        return p["zustand"] if p else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        rt = self._entry.runtime_data.wr
        if not rt.probe:
            return None
        p = rt.probe
        a = {"zeit": rt.probe_zeit.isoformat() if rt.probe_zeit else None, "modell": p.get("modell"),
             "hinweise": p["hinweise"], "nicht_lesbar": p["nicht_lesbar"]}
        a.update(rt.art.attribute(p))  # je Hersteller (SMA: funktion_04; Kostal: firmware, reihenfolge; Sungrow: firmware)
        return {**a, "fehler": p["fehler"], "byd_soc": p["byd_soc"], **{f"wert_{k}": v for k, v in p["werte"].items()}}


class GeraetetestSensor(IdMixin, SensorEntity):
    """Gerätetest von Kostal oder SMA (Stufe 4, Z-079): bereit / läuft / fertig / abgebrochen; Schritt, Gründe,
    Protokoll und gespeicherte Ergebnisse als Attribute (ohne Adresse, ohne Seriennummer). Das Logbuch hängt an diesem
    Sensor."""

    _attr_has_entity_name = True
    _attr_icon = "mdi:clipboard-pulse-outline"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["bereit", "laeuft", "fertig", "abgebrochen"]
    _attr_should_poll = False
    # Mehr als 16 KB Attribute speichert der Recorder nicht, und zwar dann gar keine; das Protokoll von Teil 2 ist zu lang
    _unrecorded_attributes = frozenset({"ergebnisse", "protokoll"})

    def __init__(self, entry: ConfigEntry, typ: str) -> None:
        self._entry = entry
        self._attr_translation_key = f"{typ}_geraetetest"
        self._attr_unique_id = f"{entry.entry_id}_{typ}_geraetetest"
        self._attr_device_info = device_info(entry)

    async def async_added_to_hass(self) -> None:
        gt = self._entry.runtime_data.wr.geraetetest
        gt.sensor(self.entity_id)
        self.async_on_remove(gt.add_listener(self.async_write_ha_state))

    @property
    def native_value(self) -> str:
        return self._entry.runtime_data.wr.geraetetest.zustand

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self._entry.runtime_data.wr.geraetetest.attribute()


class WrSteuerungSensor(IdMixin, SensorEntity):
    """„Kostal-Steuerung“/„SMA-Steuerung“ (Stufe 5): was 2.0 gerade am Wechselrichter stellt, und warum nicht. Das Logbuch
    hängt an diesem Sensor."""

    _attr_has_entity_name = True
    _attr_icon = "mdi:battery-sync"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = list(steuern_kern.ZUSTAENDE)
    _attr_should_poll = False
    _unrecorded_attributes = frozenset({"letztes_schreiben", "register"})
    TAKT_S = 30  # so oft höchstens, wenn sich nur ``letztes_schreiben`` geändert hat

    def __init__(self, entry: ConfigEntry, typ: str) -> None:
        self._steuern = entry.runtime_data.wr.steuern
        self._attr_translation_key = f"{typ}_steuerung"
        self._attr_unique_id = f"{entry.entry_id}_{typ}_steuerung"
        self._attr_device_info = device_info(entry)
        self._gezeigt: tuple[Any, ...] = ()
        self._zeit = 0.0

    async def async_added_to_hass(self) -> None:
        self._steuern.sensor(self.entity_id)
        self._lesen()
        self.async_on_remove(self._steuern.add_listener(self._nachsehen))

    def _lesen(self) -> bool:
        """→ Hat sich mehr geändert als die Uhrzeit des letzten Schreibens?"""
        self._attr_native_value, self._attr_extra_state_attributes = self._steuern.zustand, self._steuern.attribute()
        rest = {k: v for k, v in self._attr_extra_state_attributes.items() if k != "letztes_schreiben"}
        alt, self._gezeigt = self._gezeigt, (self._attr_native_value, rest)
        return self._gezeigt != alt

    @callback
    def _nachsehen(self) -> None:
        jetzt = self.hass.loop.time()
        if self._lesen() or jetzt - self._zeit >= self.TAKT_S or not self._steuern.beschaeftigt:
            self._zeit = jetzt
            self.async_write_ha_state()


_WR_WERTE: dict[str, tuple[str | None, str | None, str]] = {  # Schlüssel → Einheit, Geräteklasse, Symbol
    "soc": (PERCENTAGE, SensorDeviceClass.BATTERY, "mdi:battery"),
    "laden_w": (UnitOfPower.WATT, SensorDeviceClass.POWER, "mdi:battery-arrow-up"),
    "entladen_w": (UnitOfPower.WATT, SensorDeviceClass.POWER, "mdi:battery-arrow-down"),
    "ac_w": (UnitOfPower.WATT, SensorDeviceClass.POWER, "mdi:solar-power-variant"),
    "akku_w": (UnitOfPower.WATT, SensorDeviceClass.POWER, "mdi:battery-sync"),  # minus = laden, plus = entladen
    "netz_w": (UnitOfPower.WATT, SensorDeviceClass.POWER, "mdi:transmission-tower"),  # Kostal, Sungrow: am Zähler
}


class WrWertSensor(IdMixin, SensorEntity):
    """Ein laufend gelesener Wert von SMA (Z-069) bzw. Kostal (Z-071). Nicht gelesen = unbekannt, nie der alte Wert."""

    _attr_has_entity_name = True
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry: ConfigEntry, typ: str, key: str) -> None:
        self._entry, self._key = entry, key
        self._attr_translation_key = f"{typ}_{key}"
        self._attr_unique_id = f"{entry.entry_id}_{typ}_{key}"
        self._attr_native_unit_of_measurement, self._attr_device_class, self._attr_icon = _WR_WERTE[key]
        self._attr_device_info = device_info(entry)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._entry.runtime_data.wr.add_listener(self.async_write_ha_state))

    @property
    def available(self) -> bool:
        rt = self._entry.runtime_data.wr
        return rt.zuletzt is not None and rt.fehler is None

    @property
    def native_value(self) -> float | int | None:
        return self._entry.runtime_data.wr.werte.get(self._key)
