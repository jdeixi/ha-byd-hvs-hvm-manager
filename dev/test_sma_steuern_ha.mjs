// 2.0 steuert den Akku über einen SMA, im Wegwerf-HA gegen den Nachbau – nur am Nachbau:
//   OHNE_FM=1 HA_TAG=2026.12.3 HA_CONTAINER=… HA_PORT=… sh dev/wegwerf_ha.sh <Ordner> start
//   TEIL=1/3 HA_CONTAINER=… HA_TEST_URL=… node dev/test_sma_steuern_ha.mjs <Ordner>
// Neuer Ordner je Lauf. Was er der Reihe nach prüft und was TEIL bedeutet, steht in dev/steuern_ha.mjs. Hier steht, was beim
// SMA gilt: 2.0 schreibt jede Minute immer den ganzen Satz aus sechs Registern, liest alle 30 s und beendet mit „Automatik
// offen“. Das schreibt es auch einmal vor dem ersten Befehl nach einem Start. Nur Testdaten.
import { steuern } from "./steuern_ha.mjs";

const FREI = 10000, REGISTER = [41259, 40793, 40795, 40797, 40799, 40801];
const automatik = (laden, entladen) =>
  [[41259, 1438], [40793, 0], [40797, 0], [40795, laden], [40799, entladen], [40801, 0]];
const rest = [[41259, 2289], [40797, 0], [40799, FREI], [40801, 0]];
const OFFEN = automatik(FREI, FREI);

await steuern({
  typ: "sma", name: "SMA", geraet: 3,
  reihenfolge: true,
  takt_ms: 60000, satz_ms: 8000, frist_ms: 60000,
  zeit_s: 120, pause_ms: 60000, neu_ab_ms: 150000,
  nachbau: (zeit_s) => ({ rueckfall_s: zeit_s }),
  test: { dialog: "sma_geraetetest", optionen: () => ({ smt_erlaubt: true, smt_bestaetigt: true, smt_netzladen: true,
    smt_entladen: true, smt_rueckfall: 60, smt_schritt: 60, smt_hoch: false }) },
  netzHaken: false,
  haken: (an) => ({ wr_steuern_erlaubt: an, wr_steuern_allein: an }),
  direkt: "wirkt_sofort", mit_pause: "laedt_weiter",
  satz: {
    laden: (w) => [[40795, w], [40793, w], ...rest],
    laden_gesenkt: (w) => [[40793, w], [40795, w], ...rest], // beim Senken die kleinste Leistung zuerst
    entladen: (w) => [[40799, w], [40797, w], [41259, 2290], [40793, 0], [40795, FREI], [40801, 0]],
    entladen_sperren: automatik(FREI, 0), laden_sperren: automatik(0, FREI),
    beenden: OFFEN, beenden_nach_sperre: OFFEN },
  davor: [OFFEN],
  weg: { 31061: 1130 }, da: { 31061: 1129 },
  oben: 90, soc: (p) => ({ 30845: p }),
  voll: { 30845: 91 }, normal: { 30845: 57 },
  unlesbar: { 30845: 150 }, // kein Ladestand: Die Lese-Probe besteht nicht
  falsch: { 30053: 9999 }, richtig: { 30053: 19048 },
  firmware: { 30059: 0x03280052 }, firmware_alt: { 30059: 0x03270052 },
  zweites: { werte: { 31393: 0, 31395: 600 }, satz: [[41259, 1438]] }, // zurück auf Automatik, und der Akku entlädt ins Haus
  unbedenklich: (satz) => satz.every(([r, w]) => REGISTER.includes(r) && (r === 41259 ? [1438, 2289, 2290].includes(w) :
    w === FREI || (w >= 0 && w <= 1500))),
  gesamt: (n) => n.zwang_max_w <= 1500, // auch zwischen zwei Registern nie mehr erzwungen
});
