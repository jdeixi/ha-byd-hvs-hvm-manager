# Änderungen

## 2.0.0 (in Entwicklung, nicht veröffentlicht)

- Neues Repository, Domain `fronius_battery_manager`.
- Übernommen aus der Begleit-Integration `byd_hvs_logger` 1.1.0 (Commit c160d72): Abfrage, Tagesarchiv, BMS-Log,
  Tageslogs, Kennzahlen, Reparatur-Hinweise, Diagnose. Datenordner bleibt `/config/byd_hvs_logger/`.
- Startet nicht, solange die Begleit-Integration aus 1.x eingerichtet ist (Einrichten bricht ab, Eintrag zeigt einen
  Fehler).
- Bringt die Karten mit (Nr. 14): `frontend/` mit den Karten aus dem Karten-Paket v1.44.0 (`werkzeuge/karten_holen.py`),
  geladen über einen statischen Pfad und `add_extra_js_url`, ohne Dashboard-Ressource. Sind dieselben Karten zusätzlich
  als Ressource eingetragen, gilt die Fassung aus der Integration (geprüft auf HA 2026.12.0).
