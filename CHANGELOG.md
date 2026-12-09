# Änderungen

## 2.0.0 (in Entwicklung, nicht veröffentlicht)

- Neues Repository, Domain `fronius_battery_manager`.
- Übernommen aus der Begleit-Integration `byd_hvs_logger` 1.1.0 (Commit c160d72): Abfrage, Tagesarchiv, BMS-Log,
  Tageslogs, Kennzahlen, Reparatur-Hinweise, Diagnose. Datenordner bleibt `/config/byd_hvs_logger/`.
- Startet nicht, solange die Begleit-Integration aus 1.x eingerichtet ist (Einrichten bricht ab, Eintrag zeigt einen
  Fehler).
