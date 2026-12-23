// HA BYD HVS/HVM Logger – lädt alle Karten des Pakets (eine Dashboard-Ressource genügt).
// Erzeugt von tools/paket_bauen.py; ?v=… sorgt dafür, dass Browser nach einem Update die neue Fassung laden.
import "./akku-zellen-card.js?v=0.54.0";
import "./akku-steuerung-card.js?v=0.57.2";
import "./akku-bilanz-card.js?v=0.6.2";
import "./pv-statistik-card.js?v=0.8.0";
import "./mppt-heatmap-card.js?v=0.8.4";
import "./sonnen-vorschau-card.js?v=0.4.2";
import "./reiter-card.js?v=0.3.1";
import "./pv-auswertung-neo-card.js?v=0.13.0";
import "./daten-import-card.js?v=0.3.5";
import "./byd-akku-dashboard-card.js?v=0.4.3";
// 2.0: eigene Karten aus karten/ (werkzeuge/karten_holen.py)
import "./pv-energiefluss-card.js?v=5584a017d6";
import "./haus-verbraucher-card.js?v=2c44e183ba";
import "./haus-grundlast-card.js?v=04acbdc1cb";
import "./pv-ertrag-card.js?v=8a48bcb30d";
import "./pv-auswertung-neo3-card.js?v=bc5467b22d";
import "./dashboard-energiefluss.js?v=860268ebe0";
// 2.0 (werkzeuge/karten_holen.py): statt der Meldung der Paketversion von 1.x (globalThis.HA_BYD_LOGGER, B-089).
// Ein zusätzlich geladener Lader von 1.x (ab v1.49.0) meldet sich dort; seine Meldung bleibt ohne Wirkung (keine Nummer
// von 1.x in „Akku-Info“) und ohne Fehler, sie wird nur gemerkt – egal, welcher Lader zuerst läuft.
// Z-007: Die Paketversion (nur die Nummer, nie die Adresse) geht einmal je Seite an die Integration; deren Aufräum-Liste
// nennt dann das Karten-Paket von 1.x. Fehler bleiben still (z. B. Integration entladen).
try {
  let gemeldet = false;
  const melden = (v) => {
    const p = v && typeof v.paket === "string" && /^\d{1,3}\.\d{1,3}\.\d{1,3}$/.test(v.paket) ? v.paket : null;
    if (!p || gemeldet) return;
    gemeldet = true;
    const senden = (n) => {
      try {
        const ha = document.querySelector("home-assistant"), h = ha && ha.hass;
        if (h && h.connection && h.callWS) h.callWS({ type: "byd_hvs_manager/karten_1x", paket: p }).catch(() => {});
        else if (n < 60) setTimeout(() => senden(n + 1), 2000);
      } catch (e) { /* still */ }
    };
    setTimeout(() => senden(0), 3000);
  };
  const vorher = Object.getOwnPropertyDescriptor(globalThis, "HA_BYD_LOGGER");
  if (vorher && "value" in vorher && vorher.value) { globalThis.FBM_LADER_1X = vorher.value; melden(vorher.value); }
  Object.defineProperty(globalThis, "HA_BYD_LOGGER", { configurable: false, get: () => undefined, set: (v) => { globalThis.FBM_LADER_1X = v; melden(v); } });
} catch (e) { /* schon von einer anderen Fassung von 2.0 belegt */ }
