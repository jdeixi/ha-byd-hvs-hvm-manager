"""Diagnose: Meldungsziele und Links stehen nirgends drin (Anleitung, Kapitel 9). Braucht Home Assistant – im HA-Image:

    docker run --rm -v "$PWD:/w:ro" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:<tag> dev/test_diagnose_sauber.py

Prüft die Bereinigung, die ``async_get_config_entry_diagnostics`` zum Schluss über alle Daten legt, mit einem Fehler der
Steuerung, wie ihn ``treiber.py`` merkt (``letzte`` → ``fehler`` → ``dienst``/``text``).
"""
import os
import sys
import tempfile
from itertools import product
from types import SimpleNamespace

sys.path.insert(0, ".")
from custom_components.byd_hvs_manager import archiv_core as AC, diagnostics as D  # noqa: E402
from custom_components.byd_hvs_manager.meldetexte import Meldetext, mit_art  # noqa: E402

fehler = gesamt = 0


def check(name, ok, info=""):
    global fehler, gesamt
    fehler += not ok
    gesamt += 1
    print(("✓ " if ok else "✗ ") + name + (f"  ({info})" if info else ""))


sauber = lambda t: D._sauber(D._ohne_ziel(t), ("/config/",), ("akku-keller",))  # noqa: E731 – wie am Ende der Diagnose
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
zahl = {"helfer": {"input_number.akku_x": "3.4499999999999997", "input_number.akku_y": "-12345.678901234567"}}
check("Lange Kommazahlen eines Helfers bleiben", D._tief(zahl, sauber) == zahl, repr(D._tief(zahl, sauber)))
check("Entitäts-IDs bleiben", D._ohne_ziel("input_select.akku_modus / sensor.byd_soc") == "input_select.akku_modus / sensor.byd_soc")

# Seriennummer des Akkus als Teil einer ID (Z-167; erfundene Nummer). „Prüfung“ nennt abgeschaltete Sensoren mit ihrer ID
befund = D._tief({"kopf_aus": ["sensor.byd_x01x234y5678901234_modules", "sensor.keller_x01x234y5678901234"],
                  "balancing_aus": ["sensor.byd_X01X234Y5678901234_cells_balancing"], "text": "X01X234Y5678901234 fehlt",
                  "warnungen": {"byd_quellen": ["sensor.byd_battery_x01x234y5678901234_soc"]}}, sauber)  # auch eingeschaltete
check("Seriennummer in Entitäts-IDs ist weg", "5678901234" not in repr(befund), repr(befund))
check("… welcher Sensor es ist, bleibt", befund["kopf_aus"][0] == "sensor.byd_<Kennung>_modules"
      and befund["balancing_aus"][0] == "sensor.byd_<Kennung>_cells_balancing"
      and befund["warnungen"]["byd_quellen"] == ["sensor.byd_battery_<Kennung>_soc"], repr(befund))
# Gewählte Zähler gehen zuerst durch _kennung: Dort darf vom Anfang der Nummer nichts stehen bleiben
for eid, soll in (("sensor.byd_x01x234y5678901234_charge_total", "sensor.byd_<Kennung>_charge_total"),
                  ("sensor.symo_12345678_energy", "sensor.symo_<Nr>_energy"), ("sensor.byd_charge_total", "sensor.byd_charge_total"),
                  # Gerätekennung, etwa die MAC-Adresse (erfundene Werte)
                  ("sensor.zaehler3em_a0b1c2d3e4f5_total_active_energy", "sensor.zaehler3em_<Kennung>_total_active_energy"),
                  ("sensor.p1_meter_3c39e7aabbcc_total_power_import", "sensor.p1_meter_<Kennung>_total_power_import"),
                  ("sensor.zaehlerem_0a1b2c781234_channel_1_energy", "sensor.zaehlerem_<Kennung>_channel_1_energy"),
                  ("sensor.wr_ab12c3456789_energy", "sensor.wr_<Kennung>_energy"),
                  ("sensor.dose_a0bcdefabcde_energy", "sensor.dose_<Kennung>_energy"),  # MAC mit einer Ziffer
                  ("sensor.dose_a0_bc_de_fa_bc_de_energy", "sensor.dose_<Kennung>_energy"),
                  ("sensor.wr_ab12c3456789", "sensor.wr_<Kennung>"), ("sensor.x_abc123_2103260012_y", "sensor.x_abc123_<Nr>_y"),
                  *((e, e) for e in ("sensor.gen24_10_0_plus_ladeenergie", "sensor.smart_meter_ts_65a_3_wirkenergiebezug",
                                     "sensor.speicher_ladeenergie_gesamt_2026", "sensor.akku_geladen_2024_01_01",
                                     "sensor.stecker1plus1pm_energy", "sensor.batterie1234_energie", "sensor.kosten_2026winter_netz",
                                     "sensor.shelly3em63g3_energy", "sensor.bezug_2026_12_26_10_15_30", "sensor.fassadecafe_energie"))):
    check(f"Gewählter Zähler: „{soll}“", sauber(D._kennung(eid)) == soll, sauber(D._kennung(eid)))
check("Gewählter Zähler: keiner", D._kennung(None) is None)
# dieselbe Kennung mitten im Satz, wie sie der Fehler eines Dienstes nennt (erfundene Werte)
for satz, soll in (("Value 99.0 for number.wr_a0b1c2d3e4f5_reserve is outside valid range 5 - 95",
                    "Value 99.0 for number.wr_<Kennung>_reserve is outside valid range 5 - 95"),
                   ("„sensor.symo_12345678_energy“, sensor.byd_soc", "„sensor.symo_<Nr>_energy“, sensor.byd_soc"),
                   *((x, x) for x in ("Notstromreserve 5 → 12 % (z.b. 20261226)", "input_number.akku_ziel_ladestand: 80.0",
                                      "2026-12-26T12:00:00.123456+01:00", "Fassung 2.0.0b22"))):
    check(f"Satz: „{soll}“", D._kennungen(satz) == soll, D._kennungen(satz))
for ziel in ("notify.mobile_app_a0b1c2d3e4f5_testhandy", "notify.mobile_app_x01x234y5678901234_testhandy"):  # Name hinter einer Kennung
    check(f"Meldungsziel mit Kennung ganz weg ({len(ziel)} Zeichen)", sauber(ziel) == "notify.<…>"
          and sauber(f"Action {ziel} not found") == "Action notify.<…> not found", sauber(ziel))
# Ordner und Rechnernamen zuerst: Eine Kennung darin ließe sonst den Rest des Namens stehen
for text, soll in (("kein Zugriff auf /share/sensor.a0b1c2d3e4f5_testname/x.db", "kein Zugriff auf <Pfad>"),
                   ("akku-keller:8080 zu sensor.dose_a0bcdefabcde_energy", "<Adresse> zu sensor.dose_<Kennung>_energy")):
    check(f"Reihenfolge: „{soll}“", sauber(text) == soll, sauber(text))
doppelt = D._helfer(SimpleNamespace(states=SimpleNamespace(async_all=lambda: [
    SimpleNamespace(entity_id=f"input_number.akku_{k}_ziel", state=w) for k, w in (("a0b1c2d3e4f5", "1"), ("a0b1c2d3e4f6", "2"), ("a0b1c2d3e4f7", "3"))])))
check("Helfer: gleiche bereinigte ID überschreibt nichts", doppelt == {"input_number.akku_<Kennung>_ziel": "1",
      "input_number.akku_<Kennung>_ziel (2)": "2", "input_number.akku_<Kennung>_ziel (3)": "3"}, repr(doppelt))
for gespeichert in ("/share/Max Muster/byd/", "/share/Max Muster/byd"):
    t = D._sauber("Kein Zugriff auf /share/Max Muster/byd", (*D._ordner(gespeichert), "/config/"), ())  # nicht an „Zielordner“ erkannt
    check(f"Ordner der Tageslogs „{gespeichert[-4:]}“ in einem anderen Text: ganz weg", t == "Kein Zugriff auf …", t)
for leer in (None, "", "  ", "/", "//", "/.", "/share/.."):
    t = D._sauber("a/b – c /mnt/nas/muster/x", D._ordner(leer))
    check(f"Ordner {leer!r} ersetzt nichts Falsches", t == "a/b – c <Pfad>", t)
# Meldungen des echten logs_target: Ordner mit Leerzeichen, Einhängepunkt, früherer Ordner (Feld geleert oder geändert)
FEHLT = "fehlt (Freigabe nicht verbunden?) – er wird nicht von selbst angelegt"
with tempfile.TemporaryDirectory() as tmp:
    tmp = os.path.realpath(tmp)
    ha = os.path.join(tmp, "config")
    out, db = os.path.join(ha, "byd_hvs_logger", "archiv"), os.path.join(ha, "home-assistant_v2.db")
    basis, www = os.path.join(tmp, "Max Muster", "logs privat"), os.path.join(ha, "www", "Max Muster")
    os.makedirs(out)
    os.makedirs(www)
    for wie, einst in (("wie gemeldet", basis), ("„/“ am Ende", basis + "/"), ("„//“ und „/./“", basis.replace("/logs", "//./logs") + "//"),
                       ("Leerzeichen außen", f" {basis}/ "), ("Feld leer", None), ("geändert", "/share/neu"), ("darüber", os.path.dirname(basis))):
        t = D._sauber(f"archiviert; Tageslogs: {AC.logs_target(basis, out, db)[1]}", (*D._ordner(einst), ha + "/"))
        check(f"Ordner, Einstellung {wie}: ganz weg", t == f"archiviert; Tageslogs: Zielordner … {FEHLT}", t)
    gemein = os.path.join(tmp, "Akku fehlt (Max Muster)", "byd")  # der Ordner heißt wie das Ende der Meldung
    for einst in (gemein, None):
        t = D._sauber(f"Tageslogs: {AC.logs_target(gemein, out, db)[1]}", (*D._ordner(einst), ha + "/"))
        check(f"Ordner „… fehlt (…)“, {'eingestellt' if einst else 'Feld leer'}: ganz weg", t == f"Tageslogs: Zielordner … {FEHLT}", t)
    t = D._sauber(Meldetext("ordner_gesperrt", pfad="/", fehler="OSError"), ())
    check("Ordner „/“: der Grund bleibt", t == "Zielordner … ist nicht beschreibbar (OSError)", t)
    for alt, ende in (("/muster", FEHLT), (os.path.join(ha, "akkulogs_muster"), FEHLT),
                      (www, "liegt unter www – dort wäre alles ohne Anmeldung abrufbar")):
        t = D._sauber(AC.logs_target(alt, out, db)[1], (*D._ordner(None), ha + "/"))
        check(f"früherer Ordner: „{ende[:16]}…“ ohne Rest", t == f"Zielordner … {ende}", t)
    t = D._sauber(Meldetext("ordner_gesperrt", pfad=basis, fehler="PermissionError"), ())
    check("früherer Ordner: „nicht beschreibbar“ ohne Rest", t == "Zielordner … ist nicht beschreibbar (PermissionError)", t)
    merkliste = AC._logs_ledger
    for wie, mnt in (("darüber", os.path.dirname(basis)), ("hinter einem Link", "/mnt/Haus Muster, Max/nas privat"), ("mit dem Wortlaut der Meldung", "/mnt/NAS fehlt (Max), der jetzt nicht da ist Muster"),
                     ("ohne Leerzeichen", "/share/nas")):
        AC._logs_ledger = lambda out, m=mnt: {"mnt": {basis: m}}
        grund = AC.logs_target(basis + "/", out, db)[1]
        AC._logs_ledger = merkliste
        t = D._sauber(grund, D._ordner(basis + "/"))
        check(f"Einhängepunkt {wie}: weg", mnt in grund and t == "Zielordner … lag bisher auf dem eingebundenen Speicher …, der jetzt "
              "nicht da ist (Freigabe nicht verbunden?) – nichts geschrieben", t)
        if "nicht da" not in mnt:
            t = D._sauber(grund[:grund.index("Speicher ") + 9 + len(mnt)], ())
            check(f"Einhängepunkt {wie}: abgeschnittene Meldung", t == "Zielordner … lag bisher auf dem eingebundenen Speicher …", t)
# Schreibfehler: der Dateiname bleibt, der Ordner geht, auch mit Sonderzeichen und mit zwei Dateinamen (os.replace)
ORDNER = {"geschütztes Leerzeichen": "Max\xa0Muster", "Backslash": "Max\\Muster", "Anführungszeichen": "Max' \"Ablage\" Muster",
          "Umlaut": "Max Müster", "Apostroph": "Max's Müster", "Datum im Ordner": "20251130_BATT Max Muster"}
for (wie, name), datei, da in product(ORDNER.items(), ("20261226_BATT.log", "20261226_BYD_BMS1.log", "20261226_BYD_BMS2_SEC.log"), (True, False)):
    q, z = f"/share/{name}/logs/{datei}", '"' if wie == "Apostroph" else "'"  # Python nimmt dann doppelte Anführungszeichen
    t = D._sauber(Meldetext("logs_fehler", fehler=mit_art(FileNotFoundError(2, "No such file or directory", q + ".tmp", None, q))),
                  D._ordner(f"/share/{name}/logs/" if da else None))
    check(f"Schreibfehler, {wie}, {datei[9:]}, {'eingestellt' if da else 'Feld leer'}: Ordner weg", t.endswith(
        f"FileNotFoundError: [Errno 2] No such file or directory: {z}…/{datei}.tmp{z} -> {z}…/{datei}{z})")
        and not any(x in t for x in ("Max", "Ablage", "Müster", "share")), t)
t = D._sauber("'/20261225_BYD_BMS1.log.tmp' -> '/20261225_BYD_BMS1.log'")
check("Schreibfehler im Ordner „/“: beide Dateinamen bleiben", t == "'…/20261225_BYD_BMS1.log.tmp' -> '…/20261225_BYD_BMS1.log'", t)
# Tagesarchiv durch das Skript von 1.x: Texte von shell_command und argparse, der Ordner steht im Befehl
for roh, soll in (
        ("Fehler: Timed out running command: `python3 /config/scripts/akku_archiv.py {{ args | default('--logs \"/config/Max Muster/byd\"') }}`, "
         "after: 60 seconds", "Fehler: Timed out running command: `… --logs`, after: 60 seconds"),
        ("Fehler: Timed out running command: ``, after: 60 seconds", "Fehler: Timed out running command: `…`, after: 60 seconds"),
        ("usage: akku_archiv.py [-h] [--db DB]\nakku_archiv.py: error: unrecognized arguments: Muster/byd",
         "usage: akku_archiv.py [-h] [--db DB]\nakku_archiv.py: error: unrecognized arguments: …"),
        ("error: unrecognized arguments: --logs /share/Max Muster/byd --energie-in sensor.a", "error: unrecognized arguments: … --logs"),
        ("error: unrecognized arguments: --logs-dir /share/Max Muster", "error: unrecognized arguments: … --…"),
        ("error: ambiguous option: --log=/share/Max Muster could match --logs, --logs-today", "error: ambiguous option: … --… could match --logs, --logs-today"),
        ("error: argument --catchup: invalid int value: '9 --logs /share/Max'", "error: argument --catchup: invalid int value: … --logs"),
        ("error: argument --energy-check: ignored explicit argument 'Muster'", "error: argument --energy-check: ignored explicit argument …"),
        # falsche Anführungszeichen in der YAML-Datei: Jinja oder die Shell nennt ein Stück des Ordners
        ("Fehler: TemplateSyntaxError: expected token ',', got 'Muster'", "Fehler: TemplateSyntaxError: … expected token"),
        ("Fehler: UndefinedError: 'muster' is undefined", "Fehler: UndefinedError: … is undefined"),
        ("Fehler: /bin/sh: Muster/byd: not found\nDatenbank nicht lesbar", "Fehler: <Pfad>: … not found\nDatenbank nicht lesbar"),
        ("Fehler: /bin/sh: python3: not found", "Fehler: <Pfad>: python3: not found"),
        # der einzige Ordner ohne Anführungszeichen neben den Meldungen oben
        (Meldetext("archiv_sperrdatei", pfad="/share/Max Muster/archiv/.akku_archiv.lock"), "Sperrdatei … lässt sich nicht anlegen"),
        (Meldetext("archiv_sperrdatei", pfad="/config/byd_hvs_logger/Max Muster/.akku_archiv.lock"), "Sperrdatei … lässt sich nicht anlegen"),
        (Meldetext("archiv_sperrdatei", pfad="/config/byd_hvs_logger/archiv/.akku_archiv.lock"),
         "Sperrdatei …byd_hvs_logger/archiv/.akku_archiv.lock lässt sich nicht anlegen"),
        (f'  File "/config/scripts/akku_archiv.py", line 7\nOSError: {OSError(30, "Read-only file system", "/share/Max Muster/archiv")}',
         '  File "…scripts/akku_archiv.py", line 7\nOSError: [Errno 30] Read-only file system: \'<Pfad>\''),
        (f"OSError: {OSError(30, 'x', '/config/Max Muster/archiv')}", "OSError: [Errno 30] x: '<Pfad>'"),
        ("kein Zugriff: '/config/byd_hvs_logger/x.json' und '/share/nas/y.db'", "kein Zugriff: '…byd_hvs_logger/x.json' und '<Pfad>'")):
    t = D._sauber(roh, ("/config/",))
    check(f"… „{soll[-40:]!r}“: zweimal wie einmal", D._sauber(t, ("/config/",)) == t, D._sauber(t, ("/config/",)))
    check(f"Skript und Pfade in Anführungszeichen: „{soll[-40:]!r}“", t == soll, t)
# Orte von 2.0, 1.x und Home Assistant bleiben lesbar, aber nur direkt im Konfigurationsordner; eigene Ordner darin nicht
for ort in ("byd_hvs_logger/archiv/index.json", "byd_hvs_logger/bmslog/byd_bmslog.db.lock", "custom_components/byd_hvs_manager/frontend/akku-steuerung-card.js",
            "custom_components/fronius_battery_manager", ".storage/byd_hvs_manager.geraetetest", ".storage/byd_hvs_logger.archiv", ".storage/core.config",
            "home-assistant_v2.db-wal", "scripts/akku_archiv.py"):
    t = D._sauber(f"[Errno 30] x: '/config/{ort}', '/config/muster/{ort}', '/share/{ort}'", ("/config/",))
    check(f"Ort „{ort}“ bleibt, unter einem fremden Ordner nicht", t == f"[Errno 30] x: '…{ort}', '<Pfad>', '<Pfad>'", t)
for ort in ("muster", "muster/archiv", "scripts/Muster/x.py", "byd_hvs_logger/Muster/x.json", "custom_components/muster/x.py", ".storage/muster", "blueprints/automation/muster/x.yaml"):
    t = D._sauber(f"[Errno 13] x: '/config/{ort}'", ("/config/",))
    check(f"eigener Ordner „{ort}“: weg", t == "[Errno 13] x: '<Pfad>'", t)
for name in ('Max"/20251130_BATT.log"Muster', "Max'/20251130_BATT.log'Muster", "20251130_BATT.log Max"):  # Ordner wie eine Logdatei
    t = D._sauber(f"{OSError(28, 'x', f'/share/{name}/20261226_BATT.log.tmp')}")
    check(f"Ordner „{name}“: weg, die Datei bleibt", t.replace('"', "'") == "[Errno 28] x: '…/20261226_BATT.log.tmp'", t)
t = D._sauber("A ([Errno 13] y: '/config/home-assistant_v2.db'); B ([Errno 28] x: '/share/Max x/20261225_BATT.log.tmp')", ("/config/",))
check("Zwei Pfade in einer Zeile: beide Fehler bleiben", t == "A ([Errno 13] y: '…home-assistant_v2.db'); B ([Errno 28] x: '…/20261225_BATT.log.tmp')", t)
# Datenbank im Netz: Rechner und Benutzer weg, Art und Nummer bleiben, der Text danach auch
HINTEN = "(Background on this error at: https://sqlalche.me/e/20/e3q8)"
for roh, soll in (
        ("(MySQLdb.OperationalError) (2005, \"Unknown server host 'nas-muster.fritz.box' (-3)\")\n" + HINTEN, "(MySQLdb.OperationalError) (2005, …)"),
        ("(pymysql.err.OperationalError) (1045, \"Access denied for user 'muster'@'nas' (using password: YES)\")\n[SQL: SELECT 1]\n" + HINTEN,
         "(pymysql.err.OperationalError) (1045, …)"),
        ('(psycopg2.OperationalError) connection to server at "nas-muster.fritz.box" (192.0.2.7), port 5432 failed: Connection refused\n\tIs the '
         "server running?\n" + HINTEN, "(psycopg2.OperationalError) … Connection refused"),
        ('(psycopg2.OperationalError) could not translate host name "nas-muster" to address: Try again\n' + HINTEN,
         "(psycopg2.OperationalError) … could not translate host name"),
        ('(psycopg2.OperationalError) FATAL:  Zugriff für Benutzer "muster" auf nas\n' + HINTEN, "(psycopg2.OperationalError) …"),
        ("(mysql.connector.errors.OperationalError) (2005, \"Unknown server host 'nas-muster'\")\n" + HINTEN,
         "(mysql.connector.errors.OperationalError) (2005, …)"),
        ("(mariadb.OperationalError) (2005, \"Unknown server host 'nas-muster'\")\n" + HINTEN, "(mariadb.OperationalError) (2005, …)"),
        # Texte des HA-Containers (musl), nicht die von glibc
        *((f'(psycopg2.OperationalError) connection to server at "nas-muster" (192.0.2.7), port 5432 failed: {g}\n' + HINTEN, f"(psycopg2.OperationalError) … {g}")
          for g in ("Host is unreachable", "Operation timed out", "Network unreachable")),
        ("(MySQLdb.OperationalError) (2006, 'Server has gone away')", "(MySQLdb.OperationalError) (2006, …)")):
    t = D._sauber(Meldetext("db_lesen", fehler=f"OperationalError: {roh}"), ())
    voll = f"Datenbank nicht lesbar (OperationalError: {soll}" + (")" if HINTEN in roh else "")
    check(f"Datenbank im Netz: „{soll[:44]}“", t == voll and D._sauber(t) == t, t)
    t = D._sauber(Meldetext("archiv_zaehler_weg", fehler=f"OperationalError: {roh}"), ())
    check("… mit Text dahinter", not any(x in t for x in ("muster", "nas")) and ("Energie dieses Laufs vom BMS" in t) == (HINTEN in roh), t)
for ordner in ("/srv/home assistant/", "/Users/Max Muster/.homeassistant/"):
    t = D._sauber(f"[Errno 13] Permission denied: '{ordner}byd_hvs_logger/archiv/x.lock' und '{ordner}Max Muster/y'", ("", ordner))
    check(f"Konfigurationsordner mit Leerzeichen „{ordner[:9]}…“: die Datei bleibt lesbar",
          t == "[Errno 13] Permission denied: '…byd_hvs_logger/archiv/x.lock' und '<Pfad>'", t)
t = D._sauber("(sqlite3.OperationalError) no such table: states")
check("SQLite-Fehler bleibt lesbar", t == "(sqlite3.OperationalError) no such table: states", t)
# Schlüssel ändert _tief nicht: Helfer stehen schon ohne Nummer da
helfer = D._helfer(SimpleNamespace(states=SimpleNamespace(async_all=lambda: [
    SimpleNamespace(entity_id="input_number.akku_x01x234y5678901234_ziel", state="80"),
    SimpleNamespace(entity_id="input_text.akku_merker", state="abc")])))
check("Helfer: Nummer im Namen ist weg", helfer == {"input_number.akku_<Kennung>_ziel": "80", "input_text.akku_merker": "Text, 3 Zeichen"}, repr(helfer))
for eid in ("sensor.byd_tower_1_module_1", "input_number.akku_ladegrenze_einschalten", "sensor.smart_meter_wirkenergiebezug_2026",
            "sensor.byd_battery_voltage", "automation.akku_ausgleichshalten12", "0x0327005200000000"):
    check(f"„{eid}“ bleibt", sauber(eid) == eid, sauber(eid))


class _Sma:  # SMA nur lesen (Z-069): was wr_lesen.WrLesen.diagnose() liefert, mit Testwerten
    aktiv = True

    @staticmethod
    def diagnose():
        return {"port": 502, "geraet": 3, "fehler": None, "werte": {"soc": 57},
                "probe": {"zustand": "bestanden", "modell": "STP5.0-3SE-40", "werte": {"firmware": "0x03270052"},
                          "hinweise": [], "nicht_lesbar": [], "fehler": None, "byd_soc": 55.0}}


opt = {"wr_typ": "sma", "wr_host": "sma-keller", "host": "akku-keller"}
w = D._wechselrichter(opt, _Sma())
check("Wechselrichter: Art und „Adresse gesetzt“ ohne Adresse", w["typ"] == "sma" and w["adresse_gesetzt"] is True
      and "sma-keller" not in repr(w), repr(w)[:200])
check("Wechselrichter: Probe dabei", w["probe"]["zustand"] == "bestanden" and w["probe"]["modell"] == "STP5.0-3SE-40")
check("Wechselrichter: Fronius ohne SMA-Teil", D._wechselrichter({}, None) == {"typ": "fronius", "adresse_gesetzt": False})
from homeassistant.components.diagnostics import async_redact_data  # noqa: E402
geschwaerzt = async_redact_data({"einstellungen": opt}, D._SCHWAERZEN)
check("Adresse des Wechselrichters als Einstellung geschwärzt", "sma-keller" not in repr(geschwaerzt), repr(geschwaerzt))
t = D._sauber("SMA-Wechselrichter sma-keller:502 antwortet nicht", (), ("akku-keller", "sma-keller"))
check("Name des Wechselrichters im Text ersetzt", "sma-keller" not in t, t)
print(f"{gesamt - fehler} bestanden, {fehler} fehlgeschlagen")
sys.exit(1 if fehler else 0)
