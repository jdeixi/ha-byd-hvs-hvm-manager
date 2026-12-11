// HA BYD HVS/HVM Logger – lädt alle Karten des Pakets (eine Dashboard-Ressource genügt).
// Erzeugt von tools/paket_bauen.py; ?v=… sorgt dafür, dass Browser nach einem Update die neue Fassung laden.
import "./akku-zellen-card.js?v=0.37.0";
import "./akku-steuerung-card.js?v=0.38.5";
import "./akku-bilanz-card.js?v=0.5.0";
import "./pv-statistik-card.js?v=0.7.2";
import "./mppt-heatmap-card.js?v=0.8.3";
import "./sonnen-vorschau-card.js?v=0.4.1";
import "./reiter-card.js?v=0.3.0";
import "./pv-auswertung-neo-card.js?v=0.11.0";
import "./daten-import-card.js?v=0.3.3";
import "./byd-akku-dashboard-card.js?v=0.4.0";
// 2.0: ohne globalThis.HA_BYD_LOGGER – die Version zeigt die Integration (werkzeuge/karten_holen.py)
