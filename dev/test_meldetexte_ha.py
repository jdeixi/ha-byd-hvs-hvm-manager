"""Ergebnisse und Gründe von Tagesarchiv, Tageslogs, BMS-Log und „Rückstand je Modul“ in der Sprache von Home Assistant:
Attribute der Sensoren, Fehler der Knöpfe und des Dialogs, die Meldung in der Seitenleiste, das Fenster „BMS-Log“. Mit dem
echten Kern von Home Assistant, ohne Akku und ohne Recorder. Braucht das HA-Image:

    docker run --rm -v "$PWD:/w:ro" -w /w --entrypoint python \\
        ghcr.io/home-assistant/home-assistant:<tag> dev/test_meldetexte_ha.py

Gespeichert und ins Protokoll geschrieben wird Deutsch wie vor der Umstellung. Die Texte der Läufe selbst prüft
tests/test_meldetexte.py.
"""
import asyncio
import json
import logging
from pathlib import Path
import re
import sys
import tempfile
from types import SimpleNamespace
from unittest import mock

sys.path[:0] = [".", "tests"]
sys.dont_write_bytecode = True
from homeassistant.config_entries import ConfigEntryState  # noqa: E402
from homeassistant.core import HomeAssistant, SupportsResponse  # noqa: E402
from homeassistant.exceptions import HomeAssistantError  # noqa: E402

import custom_components.byd_hvs_manager as K  # noqa: E402
from custom_components.byd_hvs_manager import button, meldetexte, sensor, sprachen  # noqa: E402
from custom_components.byd_hvs_manager.const import (  # noqa: E402
    ARCHIV_SERVICE, BMS_SERVICE, BMSLOG_FILE, CONF_ARCHIV_SOURCE, CONF_BMS_SOURCE, CONF_HOST, CONF_LOGS_DIR, DOMAIN)
import test_meldetexte as T  # noqa: E402

SPRACHEN = ("de", "en", "qps")  # „qps“: jeder englische Text in Klammern, wie eine fertige Übersetzung
sprachen._GELADEN["qps"] = {"meldetexte": {x: f"⟦{x}⟧" for x in meldetexte.TEXTE["en"].values()}}
TAG = r"\d{4}-\d\d-\d\d"
fehler = gesamt = 0
protokoll = []


class Mitschrift(logging.Handler):
    def emit(self, record):
        protokoll.append(record.getMessage())


def check(name, ok, info=""):
    global fehler, gesamt
    fehler += not ok
    gesamt += 1
    if not ok:
        print(f"✗ {name}  ({info})")


def drei(hass, name, wert, de, en):
    """``wert()`` in allen drei Sprachen; ``de``/``en`` sind Muster für den ganzen Text."""
    for sp in SPRACHEN:
        hass.config.language = sp
        w = wert()
        text = re.sub("[⟦⟧]", "", w) if sp == "qps" else w
        ok = re.fullmatch(de if sp == "de" else en, text) and type(w) is str and ("⟦" in w) == (sp == "qps")
        check(f"{name} [{sp}]", ok, repr(w))
    hass.config.language = "de"


class Aufbau:
    def __init__(self, ordner):
        self.hass = hass = HomeAssistant(ordner)
        hass.config.time_zone = "UTC"
        hass.config.language = "de"
        self.daten = Path(ordner) / "byd"
        self.meldungen = []
        self.entry = SimpleNamespace(options={}, entry_id="t", state=ConfigEntryState.LOADED, runtime_data=None)
        hass.config_entries = SimpleNamespace(async_entries=lambda *_: [self.entry])
        K._make_dirs(self.daten)
        health = SimpleNamespace(info={}, async_refresh=self._nichts)
        self.bms = K.BmsScheduler(hass, self.entry, self.daten)
        self.archiv = K.ArchivScheduler(hass, self.entry, self.daten, health)
        self.modul = K.ModulSoc(hass, self.entry)
        self.entry.runtime_data = SimpleNamespace(bms=self.bms, archiv=self.archiv, health=health, modul_soc=self.modul)

        async def melden(call):
            self.meldungen.append(call.data)
        for dienst in ("create", "dismiss"):
            hass.services.async_register("persistent_notification", dienst, melden)

    async def _nichts(self):
        return None

    def gespeichert(self, name):
        datei = Path(self.hass.config.config_dir) / ".storage" / f"{DOMAIN}.{name}"
        return json.loads(datei.read_text(encoding="utf-8"))["data"]

    async def knopf(self, klasse):
        k = klasse.__new__(klasse)
        k._entry, k.hass = self.entry, self.hass
        try:
            await k.async_press()
        except HomeAssistantError as err:
            return str(err)
        return None


def attribut(klasse, a, name):
    s = klasse.__new__(klasse)
    s._entry = a.entry
    return lambda: s.extra_state_attributes[name]


async def bmslog(a):
    hass, bms = a.hass, a.bms
    await bms.async_load()
    drei(hass, "BMS-Log: Adresse fehlt", bms.cannot_run, "Adresse des Akkus fehlt – unter „Konfigurieren“ eintragen",
         "The battery's address is missing. Enter it under “Configure”")
    a.entry.options = {CONF_BMS_SOURCE: "skript"}
    aktion = ".".join(BMS_SERVICE)
    drei(hass, "BMS-Log: Aktion fehlt", bms.cannot_run,
         f"Aktion {aktion} fehlt – Paketteil bmslog einbauen oder „BMS-Log lesen durch“ auf Integration stellen",
         f"Action {aktion} is missing. Install the package part bmslog or set “Read BMS log by” to Integration")
    a.entry.options = {CONF_HOST: "192.0.2.1"}
    bms.reading = True
    drei(hass, "BMS-Log: läuft", bms.cannot_run,
         r"Das BMS-Log wird gerade gelesen\.", r"The BMS log is being read right now\.")
    hass.config.language = "qps"
    check("Knopf „BMS-Log jetzt lesen“", await a.knopf(button.BmsReadButton) == "⟦The BMS log is being read right now.⟧")
    bms.reading = False
    check("BMS-Log: bereit", bms.cannot_run() is None)
    with mock.patch.object(K.bmslog_core, "_sleep"), \
            mock.patch.object(K.bmslog_core.socket, "create_connection", side_effect=OSError):
        await bms.async_run()
    de, en = TAG + r" \d\d:\d\d Fehler: Akku nicht erreichbar", TAG + r" \d\d:\d\d error: battery cannot be reached"
    drei(hass, "BMS-Log: Ergebnis", lambda: bms.result, de, en)
    letzter = attribut(sensor.BmsCalibrationSensor, a, "letzter_lauf")
    drei(hass, "Sensor „letzte Kalibrierung“", letzter, de, en)
    check("Protokoll auf Deutsch", any(re.search("BMS-Log: " + de, x) for x in protokoll), protokoll[-3:])
    # die Liste für das Fenster „BMS-Log“: die Datei bleibt, wie sie ist, nur die Antwort ist übersetzt
    pfad, view = a.daten / BMSLOG_FILE, K.BmsLogView(hass, a.daten)
    datei = pfad.read_bytes()
    lauf = json.loads(datei)["zusammenfassung"]["letzter_lauf"]
    check("Datei auf Deutsch", re.fullmatch(de, lauf), lauf)
    for sp in SPRACHEN:
        hass.config.language = sp
        r = await view.get(None)
        if sp == "de":
            check("Liste [de]: die Datei selbst", type(r).__name__ == "FileResponse", r)
            continue
        j = json.loads(r.body)
        soll = json.loads(datei)
        soll["zusammenfassung"]["letzter_lauf"] = letzter()
        check(f"Liste [{sp}]", (j, r.content_type, r.headers["Cache-Control"]) == (soll, "application/json", "no-cache"), j)
    check("Datei unverändert", pfad.read_bytes() == datei)
    pfad.write_text(json.dumps({"zusammenfassung": {"letzter_lauf": "vom Skript"}}))
    check("Liste von einem anderen Lauf: die Datei selbst", type(await view.get(None)).__name__ == "FileResponse")
    pfad.unlink()
    try:
        await view.get(None)
        check("ohne Datei: 404", False)
    except K.web.HTTPNotFound:
        check("ohne Datei: 404", True)
    neu = K.BmsScheduler(hass, a.entry, a.daten)  # nach einem Neustart: aus der Datenbank
    await neu.async_load()
    a.entry.runtime_data.bms = neu
    drei(hass, "nach dem Neustart", letzter, de, en)
    neu.shutdown()
    bms.shutdown()
    K.bmslog_core.STOP.clear()


async def tagesarchiv(a):
    hass, ar = a.hass, a.archiv
    await ar.async_load()
    aus = r"Der Recorder von Home Assistant läuft nicht – ohne ihn gibt es keine Daten für das Tagesarchiv\."
    off = r"The recorder of Home Assistant is not running\. Without it there is no data for the daily archive\."
    drei(hass, "Archiv: Recorder aus", ar.cannot_run, aus, off)
    hass.config.language = "qps"
    check("Knopf „Tagesarchiv jetzt schreiben“", (await a.knopf(button.ArchivWriteButton) or "").startswith("⟦The recorder"))
    check("Dialog: Ordner", (m := await ar.async_logs_grund("/x")) == ("logs_bad", {"fehler": ar.cannot_run()}), m)
    check("Dialog: Zähler", await ar.async_check_energy(("sensor.a", "sensor.b")) == {"fehler": ar.cannot_run()})
    check("Dialog: feste Gründe", await ar.async_logs_grund("x") == ("logs_pfad", {}))
    check("deutscher Text der Prüfung", re.fullmatch(aus, await ar.async_check_logs("/x")))
    for sp, start in (("en", "Error: The recorder"), ("qps", "⟦Error: ⟦The recorder"), ("de", "Fehler: Der Recorder")):
        hass.config.language = sp
        await ar.async_run()
        await hass.async_block_till_done()
        check(f"Meldung [{sp}]", a.meldungen[-1]["message"].startswith(start), a.meldungen[-1])
        await asyncio.sleep(0)
        g = a.gespeichert("archiv")
        check(f"gespeichert [{sp}]", re.fullmatch("Fehler: " + aus, g["result"]), g)
        check(f"gespeichert [{sp}], Felder", set(g) == {"last", "ok", "result", "result_code"}, g)
    ergebnis = attribut(sensor.ArchivSensor, a, "ergebnis")
    drei(hass, "Sensor „Tagesarchiv“", ergebnis, "Fehler: " + aus, "Error: " + off)
    check("Protokoll auf Deutsch", any(re.search("Tagesarchiv: Fehler: " + aus, x) for x in protokoll))
    neu = K.ArchivScheduler(hass, a.entry, a.daten, ar.health)  # nach einem Neustart: aus der Statusdatei
    await neu.async_load()
    a.entry.runtime_data.archiv = neu
    drei(hass, "nach dem Neustart", ergebnis, "Fehler: " + aus, "Error: " + off)
    # von einer älteren Fassung gespeichert
    await neu._store.async_save({"last": None, "ok": True, "result": "archiviert: nichts Neues"})
    await neu.async_load()
    hass.config.language = "en"
    check("Stand einer älteren Fassung", ergebnis() == "archiviert: nichts Neues", ergebnis())
    neu.shutdown()
    a.entry.runtime_data.archiv = ar

    # über die Aktion des Pakets
    aktion = ".".join(ARCHIV_SERVICE)
    a.entry.options = {CONF_ARCHIV_SOURCE: "skript"}
    fehlt = f"Aktion {aktion} fehlt – Paketteil archiv einbauen oder „Tagesarchiv schreiben durch“ auf Integration stellen"
    weg = f"Action {aktion} is missing. Install the package part archiv or set “Write daily archive by” to Integration"
    drei(hass, "Aktion fehlt", ar.cannot_run, fehlt, weg)
    await ar.async_run()
    drei(hass, "Aktion fehlt, Ergebnis", ergebnis, "Fehler: " + fehlt, "Error: " + weg)
    antwort = {}

    async def skript(_call):
        if isinstance(antwort["x"], Exception):
            raise antwort["x"]
        return antwort["x"]
    hass.services.async_register(*ARCHIV_SERVICE, skript, supports_response=SupportsResponse.OPTIONAL)
    for x, de, en in (({"returncode": 3}, "Fehler: Rückgabewert 3", "Error: return code 3"),
                      ({"returncode": 1, "stderr": "Text"}, "Fehler: Text", "Error: Text"),
                      (HomeAssistantError("Zeit um"), "Fehler: Zeit um", "Error: Zeit um"),
                      (RuntimeError("x"), "Fehler: RuntimeError: x", "Error: RuntimeError: x")):
        antwort["x"] = x
        await ar.async_run()
        drei(hass, f"Aktion: {x!r}", ergebnis, de, en)
    antwort["x"] = {"returncode": 0, "stdout": "archiviert: 3 Tage"}
    await ar.async_run()
    hass.config.language = "en"
    check("Aktion: ihr eigener Text", (ergebnis(), ar.ok) == ("archiviert: 3 Tage", True), ergebnis())
    check("ohne Code gespeichert", a.gespeichert("archiv")["result_code"] is None)

    # Tageslogs
    a.entry.options = {}
    drei(hass, "kein Ordner", ar.logs_cannot,
         r"Kein Ordner für die Tageslogs eingestellt \(Einstellungen der Integration: „Tageslogs – Ordner“\)\.",
         r"No folder is set for the daily logs \(settings of the integration: “Daily logs – folder”\)\.")
    a.entry.options = {CONF_LOGS_DIR: str(a.daten / "tage"), CONF_ARCHIV_SOURCE: "skript"}
    drei(hass, "nur mit der Integration", ar.logs_cannot,
         r"Tageslogs gibt es nur, wenn die Integration das Tagesarchiv schreibt \(„Tagesarchiv schreiben durch“\)\.",
         r"Daily logs only work if the integration writes the daily archive \(“Write daily archive by”\)\.")
    a.entry.options = {CONF_LOGS_DIR: str(a.daten / "tage"), CONF_ARCHIV_SOURCE: "intern"}
    ar.writing = True
    for f in (ar.cannot_run, ar.logs_cannot):
        drei(hass, "schreibt gerade", f,
             r"Das Tagesarchiv wird gerade geschrieben\.", r"The daily archive is being written right now\.")
    ar.writing = False
    hass.config.components.add("recorder")
    (a.daten / "db").mkdir()
    ar._con = lambda: db
    db = T.Db(a.daten / "db", tage=(0, 1))
    hass.config.language = "qps"
    check("Knopf „Tageslogs von heute“", await a.knopf(button.LogsTodayButton) is None, ar.logs_today)
    drei(hass, "Tageslogs heute", attribut(sensor.ArchivSensor, a, "tageslogs_heute"),
         TAG + r" \d\d:\d\d: Tageslogs: " + TAG + r" \(120 Zeilen, bis jetzt\)",
         TAG + r" \d\d:\d\d: Daily logs: " + TAG + r" \(120 lines so far\)")
    await ar.async_run()
    drei(hass, "Lauf mit Tageslogs", ergebnis, f"archiviert: {TAG} \\(60 Schritte, ha\\); Tageslogs: {TAG} \\(120 Zeilen\\)",
         f"archived: {TAG} \\(60 steps, ha\\); Daily logs: {TAG} \\(120 lines\\)")
    a.entry.options[CONF_LOGS_DIR] = "/gibt/es/nicht"
    hass.config.language = "en"
    fehlt = "target folder /gibt/es/nicht is missing (share not connected?) and is not created automatically"
    check("Knopf meldet den Grund", (m := await a.knopf(button.LogsTodayButton)) == "Daily logs: " + fehlt, m)
    check("Dialog: Ordner fehlt", (m := await ar.async_logs_grund("/gibt/es/nicht")) == ("logs_bad", {"fehler": fehlt}), m)
    m = await ar.async_check_energy(("sensor.a", "sensor.b"))
    check("Dialog: Zähler fehlt", m["fehler"].startswith("no long-term statistics for sensor.a"), m)
    check("Dialog: Zähler gelesen", "fehler" not in (m := await ar.async_check_energy(T.ZAEHLER)), m)
    # Import von Tagen: Fehler, die keinen eigenen Text haben
    view = K.ArchivImportView(hass, a.daten)
    lock = str(a.daten / "archiv" / ".lock")
    err = SystemExit(meldetexte.Meldetext("archiv_sperrdatei", pfad=lock))
    r = await view._run({"hass_user": SimpleNamespace(is_admin=True)}, mock.Mock(side_effect=err))
    check("Import", (r.status, json.loads(r.body)["message"]) == (500, f"lock file {lock} cannot be created"), r.body)
    ar.shutdown()
    K.archiv_core.STOP.clear()


async def anleitung(a):
    """Die Links in Dialogen und Hinweisen: Die Anleitung gibt es auf Deutsch und auf Englisch."""
    P = K.pruefung
    for sp, soll in (("de", "de"), ("en", "en"), ("fr", "en"), ("sv", "en"), (None, "en")):
        a.hass.config.language = sp
        check(f"Anleitung [{sp}]", P.links(a.hass) == {"l_byd": P.LINK_BYD, "l_eigen": P.LINK_EIGEN, **P.LINKS[soll]})
    a.hass.config.language = "de"


async def modul_rueckstand(a):
    hass, ms = a.hass, a.modul
    hass.data.pop("recorder_instance", None)
    with mock.patch.object(ms, "aktiv", return_value=True), mock.patch.object(
            K.modul_soc, "lauf", side_effect=K.recorder_lesen.LeseFehler(meldetexte.Meldetext("db_stumm", n=300))):
        await ms.async_run()
        drei(hass, "Sensor „Rückstand je Modul“", attribut(sensor.ModuleLagSensor, a, "fehler"),
             r"Datenbank antwortet nicht \(über 300 s\)", r"database does not respond \(for over 300 s\)")
        hass.config.language = "en"
        check("Diagnose auf Deutsch", (m := ms.diagnose()["fehler"]) == "Datenbank antwortet nicht (über 300 s)", m)
    with mock.patch.object(K.modul_soc, "lauf", side_effect=RuntimeError("x")):
        await ms.async_run()
    check("unerwarteter Fehler", ms.fehler == "RuntimeError: x", ms.fehler)


async def main():
    K.tuerme.vorgabe = lambda _hass: "sensor.byd_towers"  # ohne Verzeichnis der Entitäten
    logging.getLogger("custom_components").addHandler(Mitschrift())
    logging.getLogger("custom_components").setLevel(logging.INFO)
    logging.getLogger("custom_components").propagate = False
    for teil in (bmslog, tagesarchiv, anleitung, modul_rueckstand):
        with tempfile.TemporaryDirectory() as ordner:
            a = Aufbau(ordner)
            await teil(a)
            await a.hass.async_block_till_done()
            await a.hass.async_stop(force=True)


asyncio.run(main())
print(f"\n{gesamt - fehler} bestanden, {fehler} fehlgeschlagen")
sys.exit(1 if fehler else 0)
