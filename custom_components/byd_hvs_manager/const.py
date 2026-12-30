"""Konstanten von „BYD HVS/HVM Manager“ (2.0, übernommen aus der Begleit-Integration byd_hvs_logger 1.1.0)."""

DOMAIN = "byd_hvs_manager"
NAME = "BYD HVS/HVM Manager"
# Die Begleit-Integration aus 1.x. Läuft sie, startet 2.0 nicht (nebeneinander.py, Z-005 im Backlog 2.0).
LEGACY_DOMAIN = "byd_hvs_logger"
# Der alte Name von 2.0 bis 2.0.0b10 (Z-067). Läuft er, startet diese Fassung nicht; der Dialog übernimmt von ihm.
ALT_DOMAIN = "fronius_battery_manager"
ALT_NAME = "Fronius Battery Manager"
ALT_REPO = "ha-fronius-battery-manager"  # so steht es in der manifest.json der alten Fassung (Prüfung vor dem Löschen)

# Datenordner unter /config – bewusst NICHT /config/www (dort wäre alles ohne Anmeldung abrufbar).
# 2.0 nutzt denselben Ordner wie 1.x weiter (Archiv, BMS-Log), darum der alte Name.
DATA_DIR = "byd_hvs_logger"
ARCHIV_DIR = "archiv"  # Tagesarchiv für „Tag abspielen“: index.json + JJJJMMTT.json (Integration oder archiv/akku_archiv.py)
BMSLOG_FILE = "bmslog/ereignisse.json"  # Ereignisliste für das Fenster „BMS-Log“ (bmslog/byd_bmslog.py --json-out)

# Abfrageintervall: 0 = aus (es gilt das Intervall von byd_hvs), sonst 10–600 s
CONF_POLL = "abfrage_s"
POLL_MIN = 10
POLL_MAX = 600
# Vorgabe für neue Einrichtungen (Z-060, Nutzer 18.12.: „Nur in 2.0 einstellen, Vorgabe 30 s“). byd_hvs selbst bleibt ab Werk
# (600 s); 2.0 stößt es an. Bestehende Einträge und der Umzug behalten ihren Wert.
POLL_DEFAULT = 30
BYD_DOMAIN = "byd_hvs"

# BMS-Ereignislog lesen: Abstand in Stunden (0 = aus – dann liest die Automation des Paketteils bmslog wie bisher)
CONF_BMS = "bmslog_h"
BMS_CHOICES = [0, 2, 3, 6, 12, 24]
BMS_DEFAULT = 3
BMS_MIN_GAP_H = 2  # das Akku-Steuergerät beginnt erst nach ~1,5 h Ruhe wieder bei den neuesten Einträgen
BMS_SERVICE = ("shell_command", "byd_bmslog_lesen")  # aus bmslog/bmslog_paket.yaml des Kartenpakets

# Wer liest das BMS-Log: „intern“ = die Integration selbst (ab 0.2.0), „skript“ = Aktion des Paketteils bmslog wie bisher.
# Fehlt die Einstellung, wird beim ersten Lauf entschieden: gibt es die Aktion des Paketteils, bleibt es beim Skript.
CONF_BMS_SOURCE = "bmslog_quelle"
BMS_SOURCES = ["intern", "skript"]
BMS_DB_OLD = "byd_bmslog.db"  # so legt es das Paket-Skript unter /config an – wird weiterverwendet, nicht verschoben
BMS_DB_NEW = "byd_hvs_logger/bmslog/byd_bmslog.db"
BMS_RETRY_MIN = 30  # nach einem fehlgeschlagenen Lesen einmal so viele Minuten später erneut (ab 0.10.2)
BMS_PAGES = 25  # je Lauf höchstens so viele Seiten (à 20 Einträge) – wie im Paket

# Tagesarchiv schreiben (ab 0.4.0): „intern“ = die Integration selbst (archiv_core.py, erzeugt aus dem Paket-Skript),
# „skript“ = wie bisher die Automation des Paketteils archiv (shell_command.akku_archiv); der Knopf stößt dann diese Aktion an.
# Fehlt die Einstellung: gibt es die Aktion des Paketteils, bleibt es beim Skript.
CONF_ARCHIV_SOURCE = "archiv_quelle"
ARCHIV_SOURCES = ["intern", "skript"]
ARCHIV_SERVICE = ("shell_command", "akku_archiv")  # aus archiv/akku_archiv_paket.yaml des Kartenpakets
ARCHIV_AT = (0, 20)  # täglich ab 00:20 Ortszeit den Vortag – wie die Automation des Paketteils
ARCHIV_CATCHUP = 9  # fehlende Tage der letzten 9 Tage nachholen (wie `--catchup 9`)
ARCHIV_NOTIFY_ID = "akku_tagesarchiv"  # dieselbe Meldung wie bei der Automation des Paketteils

# Akku-Energie im Tagesarchiv aus den Energiezählern des Wechselrichters (ab 0.5.0): beide gesetzt = Energie-Kennzahlen
# (geladen/entladen, Kapazität, kWh je 100 %) aus deren Stundenstatistik statt aus der Leistung von byd_hvs.
CONF_ENERGY_IN = "akku_energie_laden"
CONF_ENERGY_OUT = "akku_energie_entladen"

# Tageslogs im Format des BYD-Loggers (ab 0.7.0): Ordner, in den der Nachtlauf den Vortag zusätzlich mit jeder Abfrage
# schreibt (JJJJMMTT_BATT.log, …_BYD_BMS1.log, …_BYD_BMS1_SEC.log, …_BYD_BMS1_HA.log; ab 2 Türmen je Turm …_BYD_BMS2…).
# Leer = aus. Nur wenn die Integration das Archiv schreibt; HVS mit 1–3 Türmen (ab 0.10.0, vorher nur einer).
CONF_LOGS_DIR = "tageslogs_ordner"
BYD_PREFIX = "byd"  # Anfang der Entitäts-IDs von byd_hvs, wie im Archiv

# Tag, an dem zuletzt ein Modul getauscht wurde (1.x 1.6.0, JJJJ-MM-TT, leer = nie). byd_hvs kennt keine Nummer je Modul:
# Einen Tausch gegen ein gleiches Modul merkt niemand. Die Auswertungen je Modul zählen dann nur, was nach dem Tag kam.
CONF_MODUL_TAUSCH = "modul_getauscht_am"
# Haken im Formular, wird nie gespeichert: Das Datumsfeld von Home Assistant lässt sich selbst nicht leeren.
CONF_TAUSCH_LOESCHEN = "modul_tausch_loeschen"

# Adresse des Akkus (ab 0.9.0): eigene Einstellung. Bis 0.8.0 las die Integration sie bei jedem Lauf aus dem Eintrag
# von byd_hvs. Jetzt steht sie in den eigenen Optionen; der Eintrag von byd_hvs dient nur noch als Vorschlag im Dialog
# und einmal beim Umstieg einer bestehenden Installation (adresse.py).
CONF_HOST = "akku_adresse"
CONF_PORT = "akku_port"
PORT_DEFAULT = 8080

# Kennzahl-Sensoren über alle Zellen (ab 0.9.0, kennzahlen.py): feste Entitäts-IDs – so erwarten sie Karten, Blueprints
# und Importer des Pakets (bisher aus helfer/byd_akku_zellen.yaml oder vier Template-Helfern).
KENNZAHL_IDS = {
    "zellen_spreizung": "sensor.akku_zellen_spreizung",
    "schwaechste_zelle_abweichung": "sensor.akku_schwachste_zelle_abweichung",
    "tiefste_zellspannung": "sensor.akku_tiefste_zellspannung",
    "hoechste_zellspannung": "sensor.akku_hochste_zellspannung",
}

# Links aus den Hinweisen und Dialogen (ab 0.8.0). Sie gehen als Platzhalter in die Texte, nicht in die Übersetzungen;
# die Sprungziele in docs/ prüft tests/test_links.py mit. Sprache: die von Home Assistant (Deutsch, sonst Englisch).
LINK_BYD = "/config/integrations/integration/byd_hvs"  # Seite von byd_hvs unter Geräte & Dienste
LINK_EIGEN = f"/config/integrations/integration/{DOMAIN}"  # die eigene Seite (dort „Konfigurieren“)
LINKS = {
    "de": {
        "l_schritt2": "https://github.com/jdeixi/ha-byd-hvs-hvm-manager/blob/main/docs/anleitung.md#byd_hvs-einrichten",
        "l_hilfe": "https://github.com/jdeixi/ha-byd-hvs-hvm-manager/blob/main/docs/anleitung.md#wenn-etwas-nicht-klappt",
    },
    "en": {
        "l_schritt2": "https://github.com/jdeixi/ha-byd-hvs-hvm-manager/blob/main/docs/guide.md#set-up-byd_hvs",
        "l_hilfe": "https://github.com/jdeixi/ha-byd-hvs-hvm-manager/blob/main/docs/guide.md#if-something-does-not-work",
    },
}

# Zellwarnung und Frühwarnung (2.0, Baustein 0 – warnungen.py). Stufen: aus, beobachten (rechnet mit, meldet nicht),
# aktiv. Vorgabe „beobachten“: Laufen die Blueprints aus 1.x noch, käme sonst jede Meldung doppelt.
CONF_WARN_ZIEL = "warn_ziel"  # Dienst notify.<…> (meist mobile_app_…); „seitenleiste“ = Meldung in HA
CONF_WARN_LINK = "warn_link"  # Pfad für den Link in der Meldung (optional)
WARN_SEITENLEISTE = "seitenleiste"
CONF_ZELL_STUFE = "zellwarnung_stufe"
CONF_FRUEH_STUFE = "fruehwarnung_stufe"
STUFE_AUS, STUFE_BEOBACHTEN, STUFE_AKTIV = "aus", "beobachten", "aktiv"
STUFEN = [STUFE_AUS, STUFE_BEOBACHTEN, STUFE_AKTIV]
STUFE_DEFAULT = STUFE_BEOBACHTEN
# Option → Feld in warnungen_kern (Vorgaben dort, gleich wie in den Blueprints)
ZELL_OPTIONEN = {"zell_min_v": "min_cell_v", "zell_min_dauer": "min_cell_minutes", "zell_spreizung_mv": "spread_mv",
                 "zell_spreizung_dauer": "spread_minutes", "zell_fehler_dauer": "error_minutes", "zell_sperre_h": "cooldown_hours"}
FRUEH_OPTIONEN = {"frueh_modul_mv": "module_limit_mv", "frueh_aenderung_mv": "module_change_mv", "frueh_sprung": "jump_limit",
                  "frueh_kapazitaet_pct": "capacity_limit_pct", "frueh_zeit": "check_time", "frueh_max_tage": "max_age_days",
                  "frueh_wiederholen_tage": "repeat_days"}
# Grenzen im Formular (min, max, Schritt, Einheit); auch für die Übernahme aus den 1.x-Blueprints (altbestand.py)
WARN_ZAHLEN = {
    "zell_min_v": (2.5, 3.2, 0.01, "V"), "zell_min_dauer": (0, 60, 1, "min"), "zell_spreizung_mv": (50, 800, 10, "mV"),
    "zell_spreizung_dauer": (0, 120, 1, "min"), "zell_fehler_dauer": (0, 60, 1, "min"), "zell_sperre_h": (0, 48, 1, "h"),
    "frueh_modul_mv": (-1000, 0, 10, "mV"), "frueh_aenderung_mv": (0, 500, 5, "mV"), "frueh_sprung": (0, 50, 1, "%"),
    "frueh_kapazitaet_pct": (0, 100, 1, "%"), "frueh_max_tage": (7, 365, 1, "d"), "frueh_wiederholen_tage": (1, 60, 1, "d"),
}

# Akku-Steuerung (2.0, Baustein 1 – steuerung.py, steuerung_kern.py). Vorgabe „aus“: Ein Eintrag ohne diese Optionen
# (z. B. aus 2.0.0b1) tut nichts. Im Übergang arbeitet sie auf den Helfern von 1.x (die anderen 1.x-Blueprints lesen
# und schreiben dieselben); welche, steht in den Optionen (Vorgabe: die Namen aus der Helfer-Datei von 1.x).
CONF_STEUER_STUFE = "steuerung_stufe"
CONF_STEUER_ZIEL = "steuerung_ziel"  # wie CONF_WARN_ZIEL
# Eigenes Ziel je Funktion, die Meldungen schickt (Z-114, Menü „Meldungen“): Funktion (wie in altbestand) → Option. Nichts oder
# MELDEZIEL_GLEICH: dorthin, wohin auch die Akku-Steuerung meldet (bis 2.0.0b25 die einzige Möglichkeit)
MELDEZIELE = {
    "halten": "meldeziel_halten", "ladesperre": "meldeziel_ladesperre", "vollladen": "meldeziel_vollladen",
    "reserve": "meldeziel_reserve", "kalib": "meldeziel_kalib", "lade_grenze": "meldeziel_lade_grenze",
    "netzziel": "meldeziel_netzziel", "spitzen_modbus": "meldeziel_spitzen_modbus", "woche": "meldeziel_woche",
}
MELDEZIEL_GLEICH = "wie_steuerung"
CONF_STEUER_ERLAUBT = "steuerung_erlaubt"  # Benutzer-IDs, durch Komma getrennt; leer = keine Sperre
CONF_STEUER_SKRIPT = "steuerung_skript"  # script.<…>, läuft 3 s nach „auto“ (optional)
STEUER_ROLLEN = {  # Option → (Feld in steuerung_kern.SteuerRollen, Vorgabe, Pflicht)
    "st_modus": ("modus", "input_select.akku_modus", True),
    "st_leistung": ("leistung", "input_number.akku_ladeleistung", True),
    "st_ziel": ("ziel", "input_number.akku_ziel_ladestand", True),
    "st_dauer": ("dauer", "input_number.akku_hochstdauer", True),
    "st_ende": ("ende", "input_datetime.akku_steuerung_ende", True),
    "st_soc": ("soc", "sensor.byd_state_of_charge", True),
    "st_steuermodus": ("steuermodus", None, True),
    "st_netz_laden": ("netz_laden", None, True),
    "st_netz_entladen": ("netz_entladen", None, True),
    "st_halten": ("halten", "input_boolean.akku_laden_halten", False),
    "st_merker": ("merker", "input_boolean.akku_halten_sperre_eingriff", False),
    "st_bremse": ("bremse", "input_boolean.akku_bremse_eingriff", False),
    "st_handbetrieb": ("handbetrieb", "input_datetime.akku_handbetrieb_bis", False),  # ab 1.56.0 (B-118)
    # Text-Helfer von „Spitzen kappen ohne Web-Zugang“ (Automation von 1.x oder spitzen_modbus.py): Sperrt sie das Entladen, meldet die
    # Steuerung keine vergessene Sperre (ab 1.79.5, B-261)
    "st_spitzen": ("spitzen", "input_text.akku_spitzen_modbus_merker", False),
}
STEUER_OPTIONEN = {"st_opt_auto": ("auto", "auto"), "st_opt_laden": ("laden", "charge_from_grid"),
                   "st_opt_entladen": ("entladen", "discharge_to_grid"), "st_opt_sperren": ("sperren", "block_discharging")}
# Eingaben des Blueprints fronius_akku_steuerung (1.x) → Option (für die Vorgaben aus der alten Automation)
STEUER_BP_EINGABEN = {"mode_entity": "st_modus", "power_entity": "st_leistung", "target_entity": "st_ziel",
                      "duration_entity": "st_dauer", "end_entity": "st_ende", "soc_entity": "st_soc",
                      "storage_mode_entity": "st_steuermodus", "grid_charge_entity": "st_netz_laden",
                      "grid_discharge_entity": "st_netz_entladen", "hold_entity": "st_halten",
                      "block_marker_entity": "st_merker", "brake_active_entity": "st_bremse", "manual_entity": "st_handbetrieb",
                      "peak_memo_entity": "st_spitzen", "option_auto": "st_opt_auto",
                      "option_charge": "st_opt_laden", "option_discharge": "st_opt_entladen", "option_block": "st_opt_sperren",
                      "allowed_users": CONF_STEUER_ERLAUBT}

# Laden & Halten (2.0, Baustein 1 – halten.py, laden_halten_kern.py). Eigene Stufe (Vorgabe „aus“). Gemeinsame Entitäten
# kommen aus den Optionen der Steuerung (st_modus, st_ziel, st_soc, st_steuermodus, st_halten, st_merker, st_bremse), dazu
# Option der Sperre und „auto“, Skript nach „auto“ und Ziel der Meldung – so schreibt Laden & Halten nie einen Helfer, den
# die Steuerung nicht liest.
CONF_HALTEN_STUFE = "halten_stufe"
HALTEN_GEMEINSAM = {"st_modus": "modus", "st_ziel": "ziel", "st_soc": "soc", "st_steuermodus": "steuermodus",
                    "st_halten": "halten", "st_merker": "merker", "st_bremse": "bremse"}
# Speicher-Steuermodus ist Pflicht (im Blueprint nur „empfohlen“): ohne ihn wartet Laden & Halten nicht, bis die Steuerung
# umgeschaltet hat, und schreibt die Reserve, während Modbus noch schaltet (01.12.2026: Akku lud bis 100 %)
HALTEN_PFLICHT_GEMEINSAM = ("st_modus", "st_ziel", "st_soc", "st_halten", "st_steuermodus")
HALTEN_ROLLEN = {  # Option → (Feld in laden_halten_kern.HaltenRollen, Vorgabe, Pflicht)
    "lh_bis": ("bis", "input_datetime.akku_halten_bis", True),
    "lh_vorher": ("vorher", "input_number.akku_halten_reserve_vorher", True),
    "lh_reserve": ("reserve", None, True),
    "lh_ladesperre": ("ladesperre", "input_boolean.akku_halten_ladesperre", False),
    "lh_werte": ("werte", "input_text.akku_halten_werte", False),
    "lh_leistung": ("leistung", "sensor.byd_power", False),
}
HALTEN_LISTEN = {"lh_backup": "backup", "lh_netzstatus": "netzstatus"}  # Option → Feld (Liste von Entitäten)
HALTEN_EINSTELLUNGEN = {  # Option → (Feld in HaltenEinstellungen, Vorgabe)
    "lh_netzladen": ("netzladen", True), "lh_sperre": ("sperre", False), "lh_max_tage": ("max_tage", 3),
    "lh_reserve_max": ("reserve_max", 95), "lh_vorzeichen": ("vorzeichen", "discharge"),
}
# Eingaben des Blueprints fronius_akku_laden_halten (1.x) → Option (für die Vorgaben aus der alten Automation)
HALTEN_BP_EINGABEN = {"until_entity": "lh_bis", "before_entity": "lh_vorher", "reserve_entity": "lh_reserve",
                      "charge_lock_entity": "lh_ladesperre", "values_entity": "lh_werte", "power_entity": "lh_leistung",
                      "power_positive": "lh_vorzeichen", "backup_entities": "lh_backup", "grid_status_entities": "lh_netzstatus",
                      "grid_charge": "lh_netzladen", "hold_block": "lh_sperre", "max_days": "lh_max_tage",
                      "reserve_max": "lh_reserve_max"}

# Ladesperre beim Halten (2.0, Baustein 2 – ladesperre.py, ladesperre_kern.py). Eigene Stufe (Vorgabe „aus“), eigener
# Abschnitt im Dialog „Laden & Halten“. Gemeinsame Entitäten aus der Steuerung (Schalter „Laden & Halten“, Akku-Modus,
# Ziel-Ladestand, Speicher-Steuermodus, Merker der Entladesperre, Option „auto“) und aus Laden & Halten (Schalter
# „Ladesperre“, Akku-Leistung und ihr Vorzeichen) – wie in 1.x lesen alle dieselben Helfer.
CONF_LADESPERRE_STUFE = "ladesperre_stufe"
LADESPERRE_GEMEINSAM = {"st_halten": "halten", "st_modus": "modus", "st_ziel": "ziel", "st_steuermodus": "steuermodus",
                        "st_merker": "halten_merker", "lh_ladesperre": "sperre", "lh_leistung": "leistung"}
LADESPERRE_PFLICHT_GEMEINSAM = ("st_halten", "st_modus", "st_ziel", "st_steuermodus", "lh_ladesperre")
LADESPERRE_ROLLEN = {  # Option → (Feld in ladesperre_kern.LadesperreRollen, Vorgabe, Pflicht)
    "ls_merker": ("merker", "input_boolean.akku_ladesperre_eingriff", True),
    "ls_ziel_vorher": ("ziel_vorher", "input_number.akku_halten_ziel_vorher", True),
}
# Option „Laden sperren“ – nicht st_opt_sperren: das ist die Entladesperre der Steuerung
LADESPERRE_OPTIONEN = {"ls_opt_sperren": "block_charging"}
# Eingaben des Blueprints fronius_akku_ladesperre (1.x) → Option (nur die eigenen; die gemeinsamen stehen in den Dialogen
# „Akku-Steuerung“ und „Laden & Halten“)
LADESPERRE_BP_EINGABEN = {"marker_entity": "ls_merker", "target_before_entity": "ls_ziel_vorher", "option_block": "ls_opt_sperren"}

# Lade-Bremse (2.0, Baustein 2 – lade_bremse.py, lade_bremse_kern.py). Eigene Stufe (Vorgabe „aus“) im Dialog „Bremsen“.
# Die Stufe aus 1.x (Helfer „Stufe der Lade-Bremse“: Aus / Nur beobachten / Aktiv, die Karte schaltet ihn) bleibt eine
# Rolle: Die Stufe der Integration sagt nur, wer ausführt (1.x oder 2.0) und ob 2.0 schreibt. Gemeinsam mit der
# Steuerung: Akku-Modus, Speicher-Steuermodus, Ladestand, Merker „Bremse greift ein“, Option „auto“.
CONF_LADE_BREMSE_STUFE = "lade_bremse_stufe"
CONF_LADE_BREMSE_SKRIPT = "lb_skript"  # script.<…> nach dem Lösen (in 1.x „Zusätzliche Aktionen nach dem Lösen“)
LADE_BREMSE_GEMEINSAM = {"st_modus": "modus", "st_steuermodus": "steuermodus", "st_soc": "soc", "st_bremse": "eingriff"}
LADE_BREMSE_PFLICHT_GEMEINSAM = ("st_modus", "st_steuermodus", "st_soc", "st_bremse")
LADE_BREMSE_ROLLEN = {  # Option → (Feld in lade_bremse_kern.LadeBremseRollen, Vorgabe, Pflicht)
    "lb_pv_grenze": ("pv_grenze", None, True),
    "lb_zelle_max": ("zelle_max", KENNZAHL_IDS["hoechste_zellspannung"], True),
    "lb_leistung": ("leistung", "sensor.byd_power", True),
    "lb_zelle_nr": ("zelle_nr", "sensor.byd_tower_1_voltage_max_cell_no", False),
    "lb_zellen": ("zellen_je_modul", "sensor.byd_modulecellcount", False),
    "lb_stufe": ("stufe", "input_select.akku_lade_bremse", True),
    "lb_start": ("start", "input_number.akku_bremse_start", True),
    "lb_frei": ("frei", "input_number.akku_bremse_freigabe", True),
    "lb_mindest": ("mindest", "input_number.akku_bremse_mindestleistung", True),
    "lb_grenze": ("grenze", "input_number.akku_bremse_grenze", True),
}
LADE_BREMSE_EINSTELLUNGEN = {"lb_freigabe": ("freigabe", 12800), "lb_opt_pv": ("opt_pv_grenze", "pv_charge_limit")}
# Eingaben des Blueprints fronius_akku_lade_bremse (1.x) → Option (nur die eigenen)
LADE_BREMSE_BP_EINGABEN = {"pv_limit_entity": "lb_pv_grenze", "cell_max_entity": "lb_zelle_max", "power_entity": "lb_leistung",
                           "cell_max_no_entity": "lb_zelle_nr", "cells_per_module_entity": "lb_zellen",
                           "brake_mode_entity": "lb_stufe", "brake_start_entity": "lb_start", "brake_release_entity": "lb_frei",
                           "brake_min_power_entity": "lb_mindest", "brake_limit_entity": "lb_grenze",
                           "release_power": "lb_freigabe", "option_pv_limit": "lb_opt_pv",
                           # ab 1.53.0: Stufe und Merker der Lade-Grenze (Optionen der Lade-Grenze, eine je Entität)
                           "cap_mode_entity": "lg_stufe", "cap_memo_entity": "lg_merker"}

# Lade-Grenze (2.0 – lade_grenze.py, lade_grenze_kern.py; aus 1.x fa55ba9, B-102, Paket 1.53.0). Eigene Stufe (Vorgabe
# „aus“) im Dialog „Bremsen“. Der Helfer „Stufe der Lade-Grenze“ von 1.x bleibt der Schalter der Karte. Eine Option je
# Entität: Gemeinsam mit der Steuerung Akku-Modus, Speicher-Steuermodus, Ladestand, Merker „Bremse greift ein“ und die
# Optionen „auto“ / „Entladen sperren“; mit der Lade-Bremse die PV-Ladebegrenzung, die Akku-Leistung, Stufe und Grenze der
# Bremse und die Option „PV-Ladebegrenzung“; die Notstrom-Sensoren leer = die von Laden & Halten. Die Lade-Bremse liest
# Stufe und Merker der Lade-Grenze (sie gibt beim Lösen an sie zurück).
CONF_LADE_GRENZE_STUFE = "lade_grenze_stufe"
CONF_LADE_GRENZE_SKRIPT = "lg_skript"  # script.<…> nach dem Lösen (in 1.x „Zusätzliche Aktionen nach dem Lösen“)
LADE_GRENZE_GEMEINSAM = {"st_modus": "modus", "st_steuermodus": "steuermodus", "st_soc": "soc", "st_bremse": "bremse_eingriff"}
LADE_GRENZE_PFLICHT_GEMEINSAM = ("st_modus", "st_steuermodus", "st_soc")
LADE_GRENZE_VON_BREMSE = {"lb_pv_grenze": "pv_grenze", "lb_leistung": "leistung", "lb_stufe": "bremse_stufe",
                          "lb_grenze": "bremse_grenze"}  # Option der Lade-Bremse → Feld in LadeGrenzeRollen
LADE_GRENZE_PFLICHT_BREMSE = ("lb_pv_grenze", "lb_leistung")
LADE_GRENZE_ROLLEN = {  # Option → (Feld in lade_grenze_kern.LadeGrenzeRollen, Vorgabe, Pflicht)
    "lg_stufe": ("stufe", "input_select.akku_lade_grenze", True),
    "lg_werte": ("werte", "input_text.akku_lade_grenze_werte", False),
    "lg_merker": ("merker", "input_text.akku_lade_grenze_merker", True),
    "lg_tuerme": ("tuerme", "sensor.byd_towers", False),  # Anzahl Türme für „Grenze je Turm“ (1.x 1.63.0, Z-070)
}
LADE_GRENZE_LISTEN = {"lg_backup": ("backup", "lh_backup"), "lg_netzstatus": ("netzstatus", "lh_netzstatus")}
# Eingaben des Blueprints fronius_akku_lade_grenze (1.x) → Option: die eigenen und die, die der Dialog „Bremsen“ im
# Abschnitt Lade-Bremse speichert (nicht die der Steuerung – die speichert dieser Dialog nicht)
LADE_GRENZE_BP_EINGABEN = {"cap_mode_entity": "lg_stufe", "cap_values_entity": "lg_werte", "cap_memo_entity": "lg_merker",
                           "backup_entities": "lg_backup", "grid_status_entities": "lg_netzstatus",
                           "pv_limit_entity": "lb_pv_grenze", "power_entity": "lb_leistung", "brake_mode_entity": "lb_stufe",
                           "brake_limit_entity": "lb_grenze", "option_pv_limit": "lb_opt_pv", "towers_entity": "lg_tuerme"}

# Entlade-Bremse (2.0, Baustein 2 – entlade_bremse.py, entlade_bremse_kern.py). Eigene Stufe (Vorgabe „aus“) im Dialog
# „Bremsen“. Der Helfer „Stufe der Entlade-Bremse“ von 1.x bleibt eine Rolle (die Karte schaltet ihn). Gemeinsam mit der
# Steuerung: Akku-Modus, Ladestand, Schalter „Laden & Halten“. Die Notstromreserve ist eine eigene Rolle; leer = die von
# Laden & Halten (lh_reserve), Notstrom-Sensoren ebenso (lh_backup, lh_netzstatus).
CONF_ENTLADE_BREMSE_STUFE = "entlade_bremse_stufe"
ENTLADE_BREMSE_GEMEINSAM = {"st_modus": "modus", "st_soc": "soc", "st_halten": "halten"}
ENTLADE_BREMSE_ROLLEN = {  # Option → (Feld in entlade_bremse_kern.EntladeBremseRollen, Vorgabe, Pflicht)
    "eb_zelle_min": ("zelle_min", KENNZAHL_IDS["tiefste_zellspannung"], True),
    "eb_leistung": ("leistung", "sensor.byd_power", True),
    "eb_reserve": ("reserve", None, True),  # leer = lh_reserve
    "eb_zelle_nr": ("zelle_nr", "sensor.byd_tower_1_voltage_min_cell_no", False),
    "eb_zellen": ("zellen_je_modul", "sensor.byd_modulecellcount", False),
    "eb_leer": ("leer", None, False),  # leer = der eigene Sensor „SOC-Sprung unten“
    "eb_stufe": ("stufe", "input_select.akku_entlade_bremse", True),
    "eb_eingriff": ("eingriff", "input_boolean.akku_entlade_bremse_eingriff", True),
    "eb_merker": ("merker", "input_text.akku_entlade_bremse_merker", True),
    "eb_werte": ("werte", "input_text.akku_entlade_bremse_werte", False),
    "eb_kalib": ("kalib", "input_boolean.akku_kalibrierhilfe_eingriff", True),
}
ENTLADE_BREMSE_LISTEN = {"eb_backup": ("backup", "lh_backup"), "eb_netzstatus": ("netzstatus", "lh_netzstatus")}
ENTLADE_BREMSE_EINSTELLUNGEN = {"eb_schwelle": ("schwelle", 3.0), "eb_max_soc": ("max_soc", 25),
                                "eb_ausnahme_tage": ("ausnahme_tage", 14)}
# Eingaben des Blueprints fronius_akku_entlade_bremse (1.x) → Option (nur die eigenen)
ENTLADE_BREMSE_BP_EINGABEN = {"cell_min_entity": "eb_zelle_min", "power_entity": "eb_leistung", "reserve_entity": "eb_reserve",
                              "cell_min_no_entity": "eb_zelle_nr", "cells_per_module_entity": "eb_zellen",
                              "backup_entities": "eb_backup",  # last_empty_entity nicht: 2.0 hat den eigenen Sensor
                              "grid_status_entities": "eb_netzstatus", "stage_entity": "eb_stufe",
                              "active_entity": "eb_eingriff", "memo_entity": "eb_merker", "values_entity": "eb_werte",
                              "cal_active_entity": "eb_kalib", "stop_voltage": "eb_schwelle", "max_soc": "eb_max_soc",
                              "exception_days": "eb_ausnahme_tage"}

# Vollladen-Wächter (2.0, Baustein 2 – vollladen.py, vollladen_kern.py). Eigene Stufe (Vorgabe „aus“) im Dialog
# „Vollladen“. Der Helfer „Stufe Vollladen“ von 1.x bleibt eine Rolle (die Karte schaltet ihn). Gemeinsam mit der
# Steuerung: Akku-Modus, Ziel, Ladeleistung, Höchstdauer, Schalter „Laden & Halten“. Der Ladestand ist eine eigene Rolle
# (Z-173): Ob der Akku voll ist, weiß nur das BMS; die Steuerung darf auch nach dem Wechselrichter laden. Leer = der der
# Steuerung (vollladen.vorgabe_eigen). Die Meldung geht wie die der Steuerung (Option steuerung_ziel).
CONF_VOLLLADEN_STUFE = "vollladen_stufe"
VOLLLADEN_GEMEINSAM = {"st_modus": "modus", "st_ziel": "ziel", "st_leistung": "leistung", "st_dauer": "dauer",
                       "st_halten": "halten"}
VOLLLADEN_PFLICHT_GEMEINSAM = ("st_modus", "st_ziel", "st_leistung", "st_dauer")
VOLLLADEN_ROLLEN = {  # Option → (Feld in vollladen_kern.VollladenRollen, Vorgabe, Pflicht); Vorgabe None: siehe oben
    "vl_soc": ("soc", None, True),
    "vl_zelle_max": ("zelle_max", KENNZAHL_IDS["hoechste_zellspannung"], True),
    "vl_stufe": ("stufe", "input_select.akku_vollladen", True),
    "vl_tage": ("tage", "input_number.akku_vollladen_tage", True),
    "vl_zuletzt": ("zuletzt", "input_datetime.akku_zuletzt_voll", True),
    "vl_eingriff": ("eingriff", "input_boolean.akku_vollladen_eingriff", True),
    "vl_merker": ("merker", "input_text.akku_vollladen_merker", True),
    "vl_sanft": ("sanft", "input_select.akku_netzladen_sanft", False),
    "vl_werte": ("werte", "input_text.akku_vollladen_werte", False),
    "vl_aussetzen": ("aussetzen", "input_datetime.akku_vollladen_aussetzen", False),
}
VOLLLADEN_EINSTELLUNGEN = {  # Option → (Feld in vollladen_kern.VollladenEinstellungen, Vorgabe)
    "vl_voll_soc": ("voll_soc", 99.5), "vl_kapazitaet": ("kapazitaet", 12.8), "vl_ladeleistung": ("ladeleistung", 1500),
    "vl_end_spannung": ("end_spannung", 3.45), "vl_endleistung": ("endleistung", 500), "vl_abbruch": ("abbruch", 3.7),
    "vl_hoechstdauer": ("hoechstdauer", 10), "vl_neuer_versuch": ("neuer_versuch", 3), "vl_ankuendigen": ("ankuendigen", 3),
}
CONF_VOLLLADEN_PRUEFZEIT, VOLLLADEN_PRUEFZEIT = "vl_pruefzeit", "01:00:00"
# Eingaben des Blueprints fronius_akku_vollladen (1.x) → Option (nur die eigenen; Meldung und Link nicht)
VOLLLADEN_BP_EINGABEN = {"soc_entity": "vl_soc", "cell_max_entity": "vl_zelle_max", "stage_entity": "vl_stufe", "days_entity": "vl_tage",
                         "last_entity": "vl_zuletzt", "marker_entity": "vl_eingriff", "memo_entity": "vl_merker",
                         "gentle_entity": "vl_sanft", "values_entity": "vl_werte", "skip_entity": "vl_aussetzen",
                         "full_soc": "vl_voll_soc", "capacity_kwh": "vl_kapazitaet", "check_time": "vl_pruefzeit",
                         "charge_power": "vl_ladeleistung", "taper_voltage": "vl_end_spannung", "taper_power": "vl_endleistung",
                         "cutoff_voltage": "vl_abbruch", "max_hours": "vl_hoechstdauer", "retry_days": "vl_neuer_versuch",
                         "announce_hours": "vl_ankuendigen"}

# Sanftes Netzladen (2.0, Baustein 3 – netzladen_sanft.py, netzladen_sanft_kern.py). Eigene Stufe (Vorgabe „aus“) im Dialog
# „Sanftes Netzladen“. Der Helfer „Stufe Sanftes Netzladen“ von 1.x bleibt eine Rolle (die Karte schaltet ihn). Gemeinsam
# mit der Steuerung: Akku-Modus, Ladeleistung, Ende, Speicher-Steuermodus, Netz-Ladeleistung und die Option „Laden aus Netz“.
CONF_SANFT_STUFE = "sanft_stufe"
SANFT_GEMEINSAM = {"st_modus": "modus", "st_leistung": "leistung", "st_ende": "ende", "st_steuermodus": "steuermodus",
                   "st_netz_laden": "netz_leistung"}
SANFT_PFLICHT_GEMEINSAM = ("st_modus", "st_leistung", "st_steuermodus", "st_netz_laden")
SANFT_ROLLEN = {  # Option → (Feld in netzladen_sanft_kern.SanftRollen, Vorgabe, Pflicht)
    "ns_zelle_max": ("zelle_max", KENNZAHL_IDS["hoechste_zellspannung"], True),
    "ns_zelle_nr": ("zelle_nr", "sensor.byd_tower_1_voltage_max_cell_no", False),
    "ns_zellen": ("zellen_je_modul", "sensor.byd_modulecellcount", False),
    "ns_stufe": ("stufe", "input_select.akku_netzladen_sanft", True),
    "ns_merker": ("merker", "input_text.akku_netzladen_sanft_merker", True),
    "ns_werte": ("werte", "input_text.akku_netzladen_sanft_werte", False),
    "ns_tuerme": ("tuerme", "sensor.byd_towers", False),  # Anzahl Türme für „Leistung je Turm“ (1.x 1.63.0, Z-070)
}
CONF_NS_JE_TURM = "ns_je_turm"  # Leistungen der Stufen je Turm (Eingabe per_tower; die Karte überschreibt sie mit „t“)
SANFT_EINSTELLUNGEN = {  # Option → (Feld in netzladen_sanft_kern.SanftEinstellungen, Vorgabe)
    "ns_stufe1_spannung": ("stufe1_spannung", 3.4), "ns_stufe1_leistung": ("stufe1_leistung", 1200),
    "ns_stufe2_spannung": ("stufe2_spannung", 3.41), "ns_stufe2_leistung": ("stufe2_leistung", 600),
    "ns_hinweis": ("hinweis_min", 45),
}
# Eingaben des Blueprints fronius_akku_netzladen_sanft (1.x) → Option (nur die eigenen; die gemeinsamen stehen im Dialog
# „Akku-Steuerung“)
SANFT_BP_EINGABEN = {"cell_max_entity": "ns_zelle_max", "cell_max_no_entity": "ns_zelle_nr",
                     "cells_per_module_entity": "ns_zellen", "stage_entity": "ns_stufe", "memo_entity": "ns_merker",
                     "values_entity": "ns_werte", "stage1_voltage": "ns_stufe1_spannung", "stage1_power": "ns_stufe1_leistung",
                     "stage2_voltage": "ns_stufe2_spannung", "stage2_power": "ns_stufe2_leistung", "hint_minutes": "ns_hinweis",
                     "towers_entity": "ns_tuerme", "per_tower": CONF_NS_JE_TURM}

# Zeitplan (2.0, Baustein 3 – zeitplan.py, zeitplan_kern.py). Eigene Stufe (Vorgabe „aus“) im Dialog „Zeitplan“. Der
# Helfer „Stufe Zeitplan“ von 1.x bleibt eine Rolle (die Karte schaltet ihn, die Karte schreibt auch die Zeiten).
# Gemeinsam: Akku-Modus, Ziel, Ladestand, Schalter „Laden & Halten“ und Merker der Entladesperre (Dialog „Akku-Steuerung“),
# „Halten bis“, gemerkte Reserve und Notstromreserve (Dialog „Laden & Halten“), die Helfer und die Prüfzeit des
# Vollladen-Wächters (Dialog „Vollladen“; die Helfer von 1.x als Vorgabe, auch wenn das Vollladen von 2.0 aus ist).
CONF_ZEITPLAN_STUFE = "zeitplan_stufe"
ZEITPLAN_GEMEINSAM = {  # Option → Feld in zeitplan_kern.ZeitplanRollen (Vorgaben aus STEUER/HALTEN/VOLLLADEN_ROLLEN)
    "st_modus": "modus", "st_ziel": "ziel", "st_soc": "soc", "st_halten": "halten", "st_merker": "sperre",
    "lh_bis": "bis", "lh_vorher": "vorher", "lh_reserve": "reserve",
    "vl_stufe": "voll_stufe", "vl_zuletzt": "voll_zuletzt", "vl_tage": "voll_tage", "vl_werte": "voll_werte",
    "vl_aussetzen": "voll_aussetzen", "vl_merker": "voll_merker",
}
ZEITPLAN_PFLICHT_GEMEINSAM = ("st_modus", "st_ziel", "st_soc", "st_halten", "lh_bis", "lh_vorher", "lh_reserve")
ZEITPLAN_ROLLEN = {  # Option → (Feld in zeitplan_kern.ZeitplanRollen, Vorgabe, Pflicht)
    "zp_stufe": ("stufe", "input_select.akku_zeitplan", True),
    "zp_plan": ("plan", "input_text.akku_zeitplan_zeiten", True),
    "zp_merker": ("merker", "input_text.akku_zeitplan_merker", True),
}
# Eingaben des Blueprints fronius_akku_zeitplan (1.x) → Option (nur die eigenen)
ZEITPLAN_BP_EINGABEN = {"stage_entity": "zp_stufe", "plan_entity": "zp_plan", "memo_entity": "zp_merker"}

# Netzziel – Spitzen kappen und Einspeisen (2.0, Baustein 3 – netzziel.py, netzziel_kern.py). Eigene Stufe (Vorgabe „aus“)
# im Dialog „Netzziel“. Die Helfer „Stufe Lastspitzen“ und „Stufe Einspeisen“ von 1.x bleiben Rollen (die Karte schaltet sie
# und schreibt ihre Einstellungen). Gemeinsam mit der Steuerung: Speicher-Steuermodus, Ladestand, Akku-Modus und Schalter
# „Laden & Halten“. Eigen: Eigenverbrauchs-Optimierung und Ziel-Einspeisung (fronius_modbus mit Web-Zugang), Vorhersage.
CONF_NETZZIEL_STUFE = "netzziel_stufe"
NETZZIEL_GEMEINSAM = {"st_steuermodus": "steuermodus", "st_soc": "soc", "st_modus": "modus", "st_halten": "halten"}
NETZZIEL_PFLICHT_GEMEINSAM = ("st_steuermodus", "st_soc", "st_modus", "st_halten")
NETZZIEL_ROLLEN = {  # Option → (Feld in netzziel_kern.NetzzielRollen, Vorgabe, Pflicht)
    "nz_optimierung": ("optimierung", None, True),
    "nz_einspeisung": ("einspeisung", None, True),
    "nz_prognose": ("prognose", None, False),
    "nz_stufe_k": ("stufe_k", "input_select.akku_lastspitzen", True),
    "nz_werte_k": ("werte_k", "input_text.akku_lastspitzen_werte", True),
    "nz_stufe_f": ("stufe_f", "input_select.akku_einspeisen", True),
    "nz_werte_f": ("werte_f", "input_text.akku_einspeisen_werte", True),
    "nz_merker": ("merker", "input_text.akku_netzziel_merker", True),
}
CONF_NZ_PROGNOSE_MIN = "nz_prognose_min"  # kWh; die Feineinstellung der Karte geht vor
NZ_PROGNOSE_MIN = 25
# Eingaben des Blueprints fronius_akku_netzziel (1.x) → Option (nur die eigenen)
NETZZIEL_BP_EINGABEN = {"optimisation_entity": "nz_optimierung", "feed_target_entity": "nz_einspeisung",
                        "forecast_entity": "nz_prognose", "forecast_min": CONF_NZ_PROGNOSE_MIN, "peak_stage_entity": "nz_stufe_k",
                        "peak_values_entity": "nz_werte_k", "feed_stage_entity": "nz_stufe_f", "feed_values_entity": "nz_werte_f",
                        "memo_entity": "nz_merker"}

# Lastspitzen – Monatsspitze zählen und Netzladen begrenzen (2.0, Baustein 4 – lastspitzen.py, lastspitzen_kern.py). Eigene
# Stufe (Vorgabe „aus“) im Dialog „Lastspitzen“. Gemeinsam (die Vorgabe steht in der Tabelle, der die Option gehört): mit der
# Steuerung Speicher-Steuermodus, Netz-Ladeleistung, Akku-Modus und Ladeleistung, mit Netzziel die Helfer „Stufe
# Lastspitzen“ und „Einstellungen Lastspitzen“ (die Karte schaltet Begrenzen und Spitzen kappen mit demselben Helfer), mit
# Sanftes Netzladen dessen Stufe und Merker. Eigen: Bezugszähler, Netzleistung, Helfer „Monatsspitzen“ und Merker.
CONF_LASTSPITZEN_STUFE = "lastspitzen_stufe"
LASTSPITZEN_GEMEINSAM = {"st_steuermodus": "steuermodus", "st_netz_laden": "netz_laden", "st_modus": "modus",
                         "st_leistung": "leistung", "nz_stufe_k": "stufe", "nz_werte_k": "werte", "ns_stufe": "sanft_stufe",
                         "ns_merker": "sanft_merker"}
LASTSPITZEN_PFLICHT_GEMEINSAM = tuple(LASTSPITZEN_GEMEINSAM)
LASTSPITZEN_ROLLEN = {  # Option → (Feld in lastspitzen_kern.LastspitzenRollen, Vorgabe, Pflicht)
    "sp_zaehler": ("zaehler", None, True),
    "sp_netzleistung": ("netzleistung", None, True),
    "sp_monate": ("monate", "input_text.akku_lastspitzen_monate", True),
    "sp_merker": ("merker", "input_text.akku_lastspitzen_merker", True),
}
# Eingaben des Blueprints fronius_akku_lastspitzen (1.x) → Option (nur die eigenen)
LASTSPITZEN_BP_EINGABEN = {"import_entity": "sp_zaehler", "grid_power_entity": "sp_netzleistung", "months_entity": "sp_monate",
                           "memo_entity": "sp_merker"}

# Spitzen kappen ohne Web-Zugang (2.0, Z-117; spitzen_modbus.py, spitzen_modbus_kern.py): nur über Modbus, ohne Netzziel. Gemeinsam:
# Akku-Steuerung, Entlade-Bremse (Merker der Kalibrierhilfe), Netzziel (Stufe, Werte, Merker) und Lastspitzen (Monatsspitzen). Eigen:
# Entladebegrenzung (leer = die der Kalibrierhilfe), Netzleistung (leer = die von „Lastspitzen“), Akku-Leistung.
CONF_SPITZEN_MODBUS_STUFE = "spitzen_modbus_stufe"
CONF_SPITZEN_MODBUS_EIN = "sm_ein"  # in 1.x „kd“ im Helfer der Karte; die Karte zeigt den Schalter mit 2.0 nicht
CONF_SPITZEN_MODBUS_SKRIPT = "sm_skript"  # script.<…> nach dem Lösen; nie gespeichert = das der Akku-Steuerung
SPITZEN_MODBUS_GEMEINSAM = {"st_steuermodus": "steuermodus", "st_soc": "soc", "st_modus": "modus", "st_halten": "halten",
                            "st_merker": "halte_sperre", "st_bremse": "bremse", "st_handbetrieb": "handbetrieb", "st_spitzen": "merker",
                            "eb_kalib": "kalib", "nz_stufe_k": "stufe", "nz_werte_k": "werte", "nz_merker": "netzziel",
                            "sp_monate": "monate"}
SPITZEN_MODBUS_PFLICHT_GEMEINSAM = ("st_steuermodus", "st_soc", "st_modus", "st_halten", "st_spitzen", "nz_stufe_k", "nz_werte_k",
                                    "sp_monate")
SPITZEN_MODBUS_ROLLEN = {  # Option → (Feld in spitzen_modbus_kern.SpitzenModbusRollen, Vorgabe, Pflicht)
    "sm_entladegrenze": ("entladegrenze", None, True),
    "sm_netzleistung": ("netzleistung", None, True),
    "sm_leistung": ("leistung", "sensor.byd_power", True),
}
SPITZEN_MODBUS_ERSATZ = {"sm_entladegrenze": "kh_entladegrenze", "sm_netzleistung": "sp_netzleistung", "sm_freigabe": "kh_freigabe",
                         "sm_opt_grenze": "kh_opt_grenze"}  # leer bzw. nie gespeichert: die andere Option
SPITZEN_MODBUS_LISTEN = {"sm_backup": ("backup", "lh_backup"), "sm_netzstatus": ("netzstatus", "lh_netzstatus")}
SPITZEN_MODBUS_EINSTELLUNGEN = {"sm_vorrat": ("vorrat", 20), "sm_freigabe": ("freigabe", 12800)}
SPITZEN_MODBUS_TEXTE = {"sm_opt_grenze": ("opt_grenze", "discharge_limit")}
# Eingaben des Blueprints fronius_akku_spitzen_modbus (1.x) → Option (nur die eigenen; Schalter und Vorrat stehen im Helfer der Karte)
SPITZEN_MODBUS_BP_EINGABEN = {"grid_power_entity": "sm_netzleistung", "discharge_limit_entity": "sm_entladegrenze",
                              "power_entity": "sm_leistung", "release_power": "sm_freigabe", "option_limit": "sm_opt_grenze",
                              "backup_entities": "sm_backup", "grid_status_entities": "sm_netzstatus"}

# Reserve nachführen (2.0, Baustein 4 – reserve.py, reserve_kern.py). Eigene Stufe (Vorgabe „aus“) im Dialog „Reserve
# nachführen“. Der Helfer „Akku Reserve nachführen“ von 1.x bleibt der Schalter der Karte. Gemeinsam (nur gelesen): mit der
# Steuerung Akku-Modus und Schalter „Laden & Halten“, mit Laden & Halten die Reserve von vorher, mit der Entlade-Bremse
# deren Merker und der Merker der Kalibrierhilfe (alles Pausen). Notstromreserve, Ladestand und Notstrom-Sensoren sind
# eigene Rollen; leer = die von Laden & Halten bzw. der Steuerung.
CONF_RESERVE_STUFE = "reserve_stufe"
RESERVE_GEMEINSAM = {"st_modus": "modus", "st_halten": "halten", "lh_vorher": "halten_vorher", "eb_merker": "bremse_merker",
                     "eb_kalib": "kalib"}
RESERVE_ROLLEN = {  # Option → (Feld in reserve_kern.ReserveRollen, Vorgabe, Pflicht)
    "rn_reserve": ("reserve", None, True),  # leer = lh_reserve
    "rn_soc": ("soc", None, True),  # leer = st_soc
    "rn_stufe": ("stufe", "input_select.akku_reserve_nachfuhren", True),
    "rn_start": ("start", "input_number.akku_reserve_start", True),
    "rn_untergrenze": ("untergrenze", "input_number.akku_reserve_untergrenze", True),
    "rn_merker": ("merker", "input_text.akku_reserve_merker", True),
    "rn_werte": ("werte", "input_text.akku_reserve_werte", False),
}
RESERVE_LISTEN = {"rn_backup": ("backup", "lh_backup"), "rn_netzstatus": ("netzstatus", "lh_netzstatus")}
RESERVE_EINSTELLUNGEN = {"rn_abstand": ("abstand", 1), "rn_bestaetigung": ("bestaetigung", 10), "rn_reserve_max": ("reserve_max", 95)}
# Eingaben des Blueprints akku_reserve_nachfuehren (1.x) → Option (nur die eigenen)
RESERVE_BP_EINGABEN = {"soc_entity": "rn_soc", "reserve_entity": "rn_reserve", "stage_entity": "rn_stufe",
                       "start_entity": "rn_start", "floor_entity": "rn_untergrenze", "memo_entity": "rn_merker",
                       "values_entity": "rn_werte", "backup_entities": "rn_backup", "grid_status_entities": "rn_netzstatus",
                       "margin": "rn_abstand", "confirm_minutes": "rn_bestaetigung", "reserve_max": "rn_reserve_max"}

# Winter-Schonung (2.0, Baustein 4 – winter_schonung.py, winter_schonung_kern.py). Eigene Stufe (Vorgabe „aus“) im Dialog
# „Winter-Schonung“. Der Helfer „Akku Winter-Schonung“ von 1.x bleibt Rolle (die Karte schaltet ihn und schreibt die
# Feineinstellungen). Gemeinsam (Vorgaben aus STEUER/HALTEN/ENTLADE_BREMSE/VOLLLADEN_ROLLEN): Akku-Modus, Ziel, Schalter
# „Laden & Halten“ und Merker der Entladesperre (Steuerung), „Halten bis“ und gemerkte Reserve (Laden & Halten), Merker der
# Kalibrierhilfe (Bremsen), die Helfer und die Prüfzeit des Vollladen-Wächters. Tiefste Zelle, Ladestand, Notstromreserve
# und Notstrom-Sensoren sind eigene Rollen; leer = die der Entlade-Bremse, der Steuerung bzw. von Laden & Halten.
CONF_WINTER_STUFE = "winter_stufe"
WINTER_GEMEINSAM = {  # Option → Feld in winter_schonung_kern.WinterRollen
    "st_modus": "modus", "st_ziel": "ziel", "st_halten": "halten", "st_merker": "sperre",
    "lh_bis": "bis", "lh_vorher": "vorher", "eb_kalib": "kalib",
    "vl_stufe": "voll_stufe", "vl_zuletzt": "voll_zuletzt", "vl_tage": "voll_tage", "vl_werte": "voll_werte",
    "vl_aussetzen": "voll_aussetzen", "vl_merker": "voll_merker",
}
WINTER_PFLICHT_GEMEINSAM = ("st_modus", "st_ziel", "st_halten", "lh_bis", "lh_vorher", "eb_kalib")
WINTER_ROLLEN = {  # Option → (Feld in winter_schonung_kern.WinterRollen, Vorgabe, Pflicht); Vorgabe None: siehe oben
    "ws_zelle_min": ("zelle_min", None, True),
    "ws_soc": ("soc", None, True),
    "ws_reserve": ("reserve", None, True),
    "ws_stufe": ("stufe", "input_select.akku_winter_schonung", True),
    "ws_merker": ("merker", "input_text.akku_winter_schonung_merker", True),
    "ws_werte": ("werte", "input_text.akku_winter_schonung_werte", False),
}
WINTER_LISTEN = {"ws_backup": ("backup", "lh_backup"), "ws_netzstatus": ("netzstatus", "lh_netzstatus")}  # leer = Laden & Halten
WINTER_EINSTELLUNGEN = {  # Option → (Feld in winter_schonung_kern.WinterEinstellungen, Vorgabe)
    "ws_spannung": ("spannung", 3.0), "ws_max_soc": ("max_soc", 5), "ws_stunden": ("stunden", 6), "ws_ziel": ("ziel", 10),
    "ws_halten": ("halten", 24),
}
# Netzladen nach Strompreis (2.0, Z-047 – preisladen.py, preisladen_kern.py). Neu in 2.0, ohne Blueprint in 1.x: Stufe und
# Einstellungen nur im Dialog „Netzladen nach Strompreis“ (Vorgabe „aus“), Merker als eigene text-Entität (text.py).
# Gemeinsam: Akku-Modus, Ziel, Ladestand, Schalter „Laden & Halten“ und Merker der Entladesperre (Dialog „Akku-Steuerung“), „Halten bis“, gemerkte
# Reserve, Notstromreserve und Notstrom-Sensoren (Dialog „Laden & Halten“), Merker der Kalibrierhilfe (Entlade-Bremse),
# die Helfer des Vollladen-Wächters und des Zeitplans (nur gelesen: er weicht ihnen aus).
CONF_PREISLADEN_STUFE = "preisladen_stufe"
PREISLADEN_GEMEINSAM = {  # Option → Feld in preisladen_kern.PreisRollen (Vorgaben aus den Tabellen der anderen Dialoge)
    "st_modus": "modus", "st_ziel": "ziel", "st_soc": "soc", "st_halten": "halten", "st_merker": "sperre",
    "lh_bis": "bis", "lh_vorher": "vorher", "lh_reserve": "reserve", "eb_kalib": "kalib",
    "vl_stufe": "voll_stufe", "vl_zuletzt": "voll_zuletzt", "vl_tage": "voll_tage", "vl_werte": "voll_werte",
    "vl_aussetzen": "voll_aussetzen", "vl_merker": "voll_merker", "zp_stufe": "zp_stufe", "zp_plan": "zp_plan",
}
PREISLADEN_PFLICHT_GEMEINSAM = ("st_modus", "st_ziel", "st_soc", "st_halten", "lh_bis", "lh_vorher", "lh_reserve")
PREISLADEN_ROLLEN = {  # Option → (Feld in preisladen_kern.PreisRollen, Pflicht); keine Vorgaben (eigene Sensoren)
    "pl_preis": ("preis", True),
    "pl_prognose_heute": ("prognose_heute", False),
    "pl_prognose_morgen": ("prognose_morgen", False),
}
PREISLADEN_LISTEN = {"backup": "lh_backup", "netzstatus": "lh_netzstatus"}  # Feld → Option von Laden & Halten
PREISLADEN_ZEITEN = {"pl_von": ("von", "22:00"), "pl_bis": ("bis", "06:00")}  # Option → (Feld, Vorgabe „HH:MM“)
PREISLADEN_ZAHLEN = {  # Option → (Feld in preisladen_kern.PreisEinstellungen, Vorgabe)
    "pl_stunden": ("stunden", 3), "pl_ziel": ("ziel", 80), "pl_prognose_max": ("prognose_max", 10),
    "pl_abstand": ("abstand", 20),
}
CONF_PL_PREIS_MAX = "pl_preis_max"  # höchster Preis (Einheit der Preisliste); fehlt = egal
CONF_PL_ATTRIBUT = "pl_attribut"  # Attribut mit der Preisliste; leer = bekannte Formate
PREISLADEN_MERKER_ID = "preisladen_merker"  # unique_id: <entry_id>_preisladen_merker

# Eingaben des Blueprints fronius_akku_winter_schonung (1.x) → Option (nur die eigenen)
WINTER_BP_EINGABEN = {"cell_min_entity": "ws_zelle_min", "soc_entity": "ws_soc", "reserve_entity": "ws_reserve",
                      "stage_entity": "ws_stufe", "memo_entity": "ws_merker", "values_entity": "ws_werte",
                      "backup_entities": "ws_backup", "grid_status_entities": "ws_netzstatus", "cell_voltage": "ws_spannung",
                      "max_soc": "ws_max_soc", "low_hours": "ws_stunden", "target": "ws_ziel", "hold_hours": "ws_halten"}

# Kalibrierhilfe (2.0, Baustein 5 – kalibrierhilfe.py, kalibrierhilfe_kern.py). Eigene Stufe (Vorgabe „aus“) im Dialog
# „Kalibrierhilfe“. Der Helfer „Akku Kalibrierhilfe“ von 1.x bleibt Rolle (die Karte schaltet ihn und schreibt die
# Feineinstellungen). Gemeinsam: Akku-Modus, Ladestand, Speicher-Steuermodus, Merker „Bremse greift ein“, Schalter
# „Laden & Halten“ und Option „auto“ (Steuerung), Merker „Kalibrierhilfe greift ein“ (Bremsen: die Entlade-Bremse liest
# ihn). Eigen: Akku-Leistung, tiefste Zelle (leer = die der Entlade-Bremse), Akkuspannung, Türme, Entladebegrenzung
# (Wechselrichter), die Helfer Stufe, zuletzt und Feineinstellungen.
CONF_KALIB_STUFE = "kalib_stufe"
CONF_KALIB_SKRIPT = "kh_skript"  # script.<…> nach dem Lösen (in 1.x „Zusätzliche Aktionen nach dem Lösen“)
KALIB_GEMEINSAM = {"st_soc": "soc", "st_modus": "modus", "st_steuermodus": "steuermodus", "st_bremse": "bremse",
                   "st_halten": "halten", "eb_kalib": "eingriff"}
KALIB_PFLICHT_GEMEINSAM = ("st_soc", "st_steuermodus", "eb_kalib")
KALIB_ROLLEN = {  # Option → (Feld in kalibrierhilfe_kern.KalibRollen, Vorgabe, Pflicht); Vorgabe None: siehe oben
    "kh_leistung": ("leistung", "sensor.byd_power", True),
    "kh_zelle_min": ("zelle_min", None, True),
    "kh_spannung": ("spannung", "sensor.byd_battery_voltage", True),
    "kh_tuerme": ("tuerme", "sensor.byd_towers", True),
    "kh_entladegrenze": ("entladegrenze", None, True),
    "kh_stufe": ("stufe", "input_select.akku_kalibrierhilfe", True),
    "kh_zuletzt": ("zuletzt", "input_datetime.akku_kalibrierhilfe_zuletzt", True),
    "kh_werte": ("werte", "input_text.akku_kalibrierhilfe_werte", False),
}
KALIB_EINSTELLUNGEN = {  # Option → (Feld in kalibrierhilfe_kern.KalibEinstellungen, Vorgabe)
    "kh_freigabe": ("freigabe", 12800), "kh_start_soc": ("start_soc", 30), "kh_strom": ("strom", 1.7),
    "kh_stopp": ("stopp", 3.14), "kh_tage": ("tage", 3),
}
KALIB_ZEITEN = {"kh_start": ("start", "02:00:00"), "kh_ende": ("ende", "10:00:00")}
KALIB_TEXTE = {"kh_opt_grenze": ("opt_grenze", "discharge_limit")}
# Eingaben des Blueprints fronius_akku_kalibrierhilfe (1.x) → Option (nur die eigenen; Meldung nicht, Aktionen eigens)
KALIB_BP_EINGABEN = {"power_entity": "kh_leistung", "cell_min_entity": "kh_zelle_min", "voltage_entity": "kh_spannung",
                     "towers_entity": "kh_tuerme", "cal_mode_entity": "kh_stufe", "last_run_entity": "kh_zuletzt",
                     "values_entity": "kh_werte", "discharge_limit_entity": "kh_entladegrenze",
                     "option_limit": "kh_opt_grenze", "release_power": "kh_freigabe", "start_time": "kh_start",
                     "end_time": "kh_ende", "start_soc": "kh_start_soc", "current_per_tower": "kh_strom",
                     "stop_voltage": "kh_stopp", "min_days": "kh_tage"}

# Ausgleichs-Halten (2.0, Baustein 5 – ausgleich.py, ausgleich_kern.py). Eigene Stufe (Vorgabe „aus“) im Dialog
# „Ausgleichs-Halten“. Der Helfer „Akku Ausgleichs-Halten“ von 1.x bleibt Rolle (die Karte schaltet ihn). Gemeinsam:
# Akku-Modus, Ziel, Schalter „Laden & Halten“, Merker „Laden & Halten hält über die Entladesperre“ (Steuerung), „Halten
# bis“, Feinwerte, Akku-Leistung und ihr Vorzeichen (Laden & Halten), Merker der Kalibrierhilfe (Bremsen), Helfer und
# Prüfzeit des Vollladens. Eigen:
# Zellen, Spreizung, Ladestand, Notstromreserve und Notstrom-Sensoren (leer = die der Bremsen, der Steuerung bzw. von
# Laden & Halten), die Helfer Stufe und Merker.
CONF_AUSGLEICH_STUFE = "ausgleich_stufe"
AUSGLEICH_GEMEINSAM = {  # Option → Feld in ausgleich_kern.AusgleichRollen
    "st_modus": "modus", "st_ziel": "ziel", "st_halten": "halten", "st_merker": "sperre", "lh_bis": "bis",
    "lh_werte": "halten_werte", "lh_leistung": "leistung", "eb_kalib": "kalib", "vl_stufe": "voll_stufe", "vl_zuletzt": "voll_zuletzt",
    "vl_tage": "voll_tage", "vl_werte": "voll_werte", "vl_aussetzen": "voll_aussetzen", "vl_merker": "voll_merker",
}
AUSGLEICH_PFLICHT_GEMEINSAM = ("st_modus", "st_ziel", "st_halten", "st_merker", "lh_bis", "eb_kalib")
AUSGLEICH_ROLLEN = {  # Option → (Feld in ausgleich_kern.AusgleichRollen, Vorgabe, Pflicht); Vorgabe None: siehe oben
    "ag_zelle_min": ("zelle_min", None, True),
    "ag_zelle_max": ("zelle_max", None, True),
    "ag_spreizung": ("spreizung", KENNZAHL_IDS["zellen_spreizung"], True),
    "ag_soc": ("soc", None, True),
    "ag_reserve": ("reserve", None, True),
    "ag_stufe": ("stufe", "input_select.akku_ausgleich", True),
    "ag_merker": ("merker", "input_text.akku_ausgleich_merker", True),
    "ag_werte": ("werte", "input_text.akku_ausgleich_werte", False),
    # „Ziel selbst suchen“ (experimentell, 1.x B-213). Letzte Kalibrierung leer = der eigene Sensor (BMS-Log)
    "ag_gelernt": ("gelernt", "input_text.akku_ausgleich_gelernt", False),
    "ag_kal": ("kal_letzte", None, False),
}
AUSGLEICH_LISTEN = {"ag_backup": ("backup", "lh_backup"), "ag_netzstatus": ("netzstatus", "lh_netzstatus")}
AUSGLEICH_EINSTELLUNGEN = {  # Option → (Feld in ausgleich_kern.AusgleichEinstellungen, Vorgabe)
    "ag_start_soc_max": ("start_soc_max", 45), "ag_oben": ("oben", 80), "ag_fenster": ("fenster", 70),
    "ag_fenster_zelle": ("fenster_zelle", 3.21), "ag_fenster_spreizung": ("fenster_spreizung", 25),
    "ag_ende_spreizung": ("ende_spreizung", 20), "ag_ende_minuten": ("ende_minuten", 45),
    "ag_pruef_minuten": ("pruef_minuten", 20), "ag_halte_zelle": ("halte_zelle", 3.2),
    "ag_zelle_abbruch": ("zelle_abbruch", 3.65), "ag_soc_abbruch": ("soc_abbruch", 85), "ag_oben_stunden": ("oben_stunden", 6),
    "ag_such_mv": ("such_mv", 15), "ag_such_minuten": ("such_minuten", 3), "ag_such_unten": ("such_unten", 65),
}
AUSGLEICH_SUCHE = "ag_suche"  # „Ziel selbst suchen“ (experimentell), Vorgabe aus; der Schalter in der Karte geht vor
AUSGLEICH_ZEITEN = {"ag_start": ("start", "17:00:00"), "ag_ende": ("ende", "12:00:00")}
# Eingaben des Blueprints fronius_akku_ausgleich (1.x) → Option (nur die eigenen)
AUSGLEICH_BP_EINGABEN = {"cell_min_entity": "ag_zelle_min", "cell_max_entity": "ag_zelle_max", "spread_entity": "ag_spreizung",
                         "soc_entity": "ag_soc", "reserve_entity": "ag_reserve", "backup_entities": "ag_backup",
                         "grid_status_entities": "ag_netzstatus", "stage_entity": "ag_stufe", "memo_entity": "ag_merker",
                         "values_entity": "ag_werte",
                         "start_time": "ag_start", "end_time": "ag_ende", "start_soc_max": "ag_start_soc_max", "top": "ag_oben",
                         "window": "ag_fenster", "window_cell_min": "ag_fenster_zelle",
                         "window_spread_min": "ag_fenster_spreizung", "end_spread": "ag_ende_spreizung",
                         "end_minutes": "ag_ende_minuten", "check_minutes": "ag_pruef_minuten", "hold_cell_min": "ag_halte_zelle",
                         "cell_max_abort": "ag_zelle_abbruch", "soc_abort": "ag_soc_abbruch", "top_hours": "ag_oben_stunden",
                         "learn_entity": "ag_gelernt", "search_mv": "ag_such_mv", "search_minutes": "ag_such_minuten",
                         "search_low": "ag_such_unten", "cal_last_entity": "ag_kal"}

# Knöpfe in Meldungen (2.0, Baustein 5 – knoepfe.py, knoepfe_kern.py). Eigene Stufe (Vorgabe „aus“) im Dialog „Knöpfe in
# Meldungen“. Gemeinsam: Schalter „Laden & Halten“ (Steuerung), „Vollladen aussetzen bis“ (Vollladen). Eigen: die Personen,
# deren Benutzer die Knöpfe benutzen dürfen (ohne Eintrag niemand), und der Link in den Meldungen von Vollladen und Laden
# & Halten (öffnet die Seite mit der Akku-Steuerungs-Karte; gilt auch ohne Knöpfe). Knöpfe und Link hängt 2.0 nur an
# Meldungen an die Companion-App (notify.mobile_app_…).
CONF_KNOEPFE_STUFE = "knoepfe_stufe"
CONF_KNOEPFE_PERSONEN = "kn_personen"  # [person.<…>]
CONF_KNOEPFE_LINK = "kn_link"  # Pfad, z. B. /lovelace/steuerung (in 1.x „Link in der Meldung“ von Vollladen und Laden & Halten)
KNOEPFE_GEMEINSAM = {"st_halten": "halten", "vl_aussetzen": "aussetzen"}
KNOEPFE_PFLICHT_GEMEINSAM = ("st_halten", "vl_aussetzen")

# Wochenbericht (2.0, Baustein 5 – wochenbericht.py, wochenbericht_kern.py). Eigene Stufe (Vorgabe „aus“) im Dialog
# „Wochenbericht“. Gemeinsam: Akku-Modus und Ladestand (Steuerung), Link (Knöpfe in Meldungen), Nennkapazität (Vollladen,
# solange keine eigene). Eigen: Merker (Text-Helfer von 1.x), letzte Kalibrierung des BMS (leer = der eigene Sensor),
# Stufen der Automatiken (leer = die elf Helfer von 1.x), PV-Leistung und Strompreis (optional), Wochentag und Uhrzeit.
CONF_WOCHE_STUFE = "woche_stufe"
WOCHE_GEMEINSAM = {"st_modus": "modus", "st_soc": "soc"}
WOCHE_PFLICHT_GEMEINSAM = ("st_modus", "st_soc")
WOCHE_ROLLEN = {  # Option → (Feld in wochenbericht_kern.WochenberichtRollen, Vorgabe, Pflicht); Vorgabe None: siehe oben
    "wb_merker": ("merker", "input_text.akku_wochenbericht_merker", True),
    "wb_kal": ("kalibrierung", None, False),
}
WOCHE_LISTEN = {"wb_stufen": "stufen", "wb_pv": "pv", "wb_preis": "preis"}
WOCHE_KAPAZITAET = "wb_kapazitaet"  # kWh; leer = die des Vollladens (vl_kapazitaet), sonst 12,8
WOCHE_TAG, WOCHE_TAG_VORGABE = "wb_tag", "0"  # Montag = 0
WOCHE_UHRZEIT, WOCHE_UHRZEIT_VORGABE = "wb_uhrzeit", "09:00:00"
# Eingaben des Blueprints akku_wochenbericht (1.x) → Option (nur die eigenen; Link und Meldung nicht)
WOCHE_BP_EINGABEN = {"memo_entity": "wb_merker", "stage_entities": "wb_stufen", "calibration_entity": "wb_kal",
                     "pv_entities": "wb_pv", "price_entities": "wb_preis", "capacity_kwh": "wb_kapazitaet",
                     "report_day": "wb_tag", "report_time": "wb_uhrzeit"}

# Eigene Ladestand-Rollen, die leer den der Steuerung (st_soc) nehmen. Ihre Dialoge speichern sie nur, wenn sie davon
# abweichen: So folgen sie, wenn man dort später einen anderen Sensor wählt. Den der alten Automation schlagen sie nur
# beim ersten Mal vor (altbestand.dialog_vorgaben).
SOC_WIE_STEUERUNG = ("vl_soc", "ag_soc")

# Alle Rollen-Tabellen (Option → (Feld, Vorgabe, Pflicht)) – für das Feld „ids“ im Abo funktionen (befehle.py,
# funktionen_kern.ids; Z-049 / 1.x B-072 Teil 2). Eine neue *_ROLLEN-Tabelle gehört hier hinein (Test prüft das).
ROLLEN_TABELLEN = (STEUER_ROLLEN, HALTEN_ROLLEN, LADESPERRE_ROLLEN, LADE_BREMSE_ROLLEN, LADE_GRENZE_ROLLEN,
                   ENTLADE_BREMSE_ROLLEN, VOLLLADEN_ROLLEN, SANFT_ROLLEN, ZEITPLAN_ROLLEN, NETZZIEL_ROLLEN,
                   LASTSPITZEN_ROLLEN, SPITZEN_MODBUS_ROLLEN, RESERVE_ROLLEN, WINTER_ROLLEN, PREISLADEN_ROLLEN, KALIB_ROLLEN,
                   AUSGLEICH_ROLLEN, WOCHE_ROLLEN)

# Wechselrichter (Z-069, Z-071, Z-072): Fronius wie bisher; SMA, Kostal und Sungrow nur lesend (Stufe 2 des Testplans für andere
# Wechselrichter)
CONF_WR_TYP, CONF_WR_HOST, CONF_WR_PORT, CONF_WR_GERAET = "wr_typ", "wr_host", "wr_port", "wr_geraet"
WR_TYP_FRONIUS, WR_TYP_SMA, WR_TYP_KOSTAL, WR_TYP_SUNGROW = "fronius", "sma", "kostal", "sungrow"
WR_LESEN_TYPEN = (WR_TYP_SMA, WR_TYP_KOSTAL, WR_TYP_SUNGROW)  # nur lesen, mit Adresse
WR_VORGABEN = {WR_TYP_SMA: (502, 3), WR_TYP_KOSTAL: (1502, 71), WR_TYP_SUNGROW: (502, 1)}  # Port, Gerät (Unit-ID)
WR_PORT_DEFAULT, WR_GERAET_DEFAULT = WR_VORGABEN[WR_TYP_SMA]
WR_TAKT_S = 30  # laufendes Lesen
# Zufallszahl für „dieser Wechselrichter an dieser Adresse“, neu bei jeder Änderung im Dialog „Wechselrichter“. Nur damit
# erkennt der Speicher der Gerätetests einen anderen Wechselrichter, ohne die Adresse zu kennen (testergebnisse.py).
CONF_WR_ANLAGE = "wr_anlage"
# Kostal-Gerätetest (Stufe 4 des Testplans, Z-079): Dialog „Kostal-Gerätetest“, nur mit Kostal und Adresse. Ohne beide
# Häkchen und Wartezeit legt 2.0 weder Knöpfe noch Sensor an und schreibt nie (geraetetest.py, kostal_schreiben.py).
CONF_KT_ERLAUBT, CONF_KT_BESTAETIGT, CONF_KT_NETZLADEN = "kt_erlaubt", "kt_bestaetigt", "kt_netzladen"
CONF_KT_WARTEZEIT, CONF_KT_SCHRITT = "kt_wartezeit", "kt_schritt"
CONF_KT_UI, CONF_KT_HOCH = "kt_ui", "kt_hoch"  # Version der Oberfläche (Web-Portal); Netzladen 1500/3000 W in Teil 2
# SMA-Gerätetest (Stufe 4 des Testplans): Dialog „SMA-Gerätetest“, nur mit SMA und Adresse. Ohne beide Häkchen legt 2.0 weder
# Knöpfe noch Sensor an und schreibt nie (geraetetest_sma.py, sma_schreiben.py).
CONF_SMT_ERLAUBT, CONF_SMT_BESTAETIGT = "smt_erlaubt", "smt_bestaetigt"
CONF_SMT_NETZLADEN, CONF_SMT_ENTLADEN = "smt_netzladen", "smt_entladen"
CONF_SMT_RUECKFALL, CONF_SMT_SCHRITT = "smt_rueckfall", "smt_schritt"
CONF_SMT_HOCH = "smt_hoch"  # Netzladen mit 1500/3000 W in Teil 2
