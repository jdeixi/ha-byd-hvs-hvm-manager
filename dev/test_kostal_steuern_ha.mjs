// 2.0 steuert den Akku über einen Kostal, im Wegwerf-HA gegen den Nachbau – nur am Nachbau:
//   OHNE_FM=1 HA_TAG=2026.12.3 HA_CONTAINER=… HA_PORT=… sh dev/wegwerf_ha.sh <Ordner> start
//   TEIL=1/3 HA_CONTAINER=… HA_TEST_URL=… node dev/test_kostal_steuern_ha.mjs <Ordner>
// Neuer Ordner je Lauf. Was er der Reihe nach prüft und was TEIL bedeutet, steht in dev/steuern_ha.mjs. Hier steht, was beim
// Kostal gilt: 2.0 schreibt alle 15 s, Laden und Entladen als Sollwert 1034 (minus = laden) mit offenen Grenzen, die
// Sperren nur über 1038/1040. Nach einem Sollwert wartet eine Sperre die Wartezeit und 60 s. Nur Testdaten.
import { steuern } from "./steuern_ha.mjs";

const SOLL = 1034, LADEN = 1038, ENTLADEN = 1040, OFFEN = 5000;
const offen = [[LADEN, OFFEN], [ENTLADEN, OFFEN]], laden = (w) => [[SOLL, -w], ...offen];

await steuern({
  typ: "kostal", name: "Kostal", geraet: 71,
  reihenfolge: false,
  takt_ms: 15000, satz_ms: 3000, frist_ms: 30000,
  zeit_s: 60, pause_ms: 122000, neu_ab_ms: 60000, // gemessen sind 2 s mehr als die Wartezeit, dazu 60 s Pause
  nachbau: (zeit_s) => ({ wartezeit_s: zeit_s }),
  test: { dialog: "kostal_geraetetest", optionen: (zeit_s) => ({ kt_erlaubt: true, kt_bestaetigt: true, kt_wartezeit: zeit_s,
    kt_netzladen: true, kt_schritt: 60, kt_ui: "V01.30.00", kt_hoch: false }) },
  netzHaken: true,
  haken: (an, netz = an) => ({ wr_steuern_erlaubt: an, wr_steuern_allein: an, wr_steuern_netz: netz }),
  direkt: "sofort_weg", mit_pause: "lebt_weiter",
  satz: { laden, laden_gesenkt: laden, entladen: (w) => [[SOLL, w], ...offen],
    entladen_sperren: [[LADEN, OFFEN], [ENTLADEN, 0]], laden_sperren: [[LADEN, 0], [ENTLADEN, OFFEN]],
    beenden: [[SOLL, 0], ...offen], beenden_nach_sperre: offen },
  davor: [], // nach einem Start schreibt 2.0 vor dem ersten Befehl nichts
  weg: { 1080: ["u16", 0] }, da: { 1080: ["u16", 2] },
  oben: 95, soc: (p) => ({ 514: ["u16", p], 210: ["f32", p] }),
  voll: { 514: ["u16", 96], 210: ["f32", 96] }, normal: { 514: ["u16", 57], 210: ["f32", 57.4] },
  unlesbar: { 514: ["u16", 150], 210: ["f32", 150] }, // kein Ladestand: Die Lese-Probe besteht nicht
  falsch: { 768: ["str:32", "PIKO IQ 5.5"] }, richtig: { 768: ["str:32", "PLENTICORE plus 5.5"] },
  firmware: { 38: ["str:8", "01.53"] }, firmware_alt: { 38: ["str:8", "01.52"] },
  zweites: { werte: {}, satz: [[SOLL, 1000]] }, // entlädt, während 2.0 lädt
  unbedenklich: (satz) => satz.every(([r, w]) => (r === SOLL ? w >= -1500 && w <= 500 :
    [LADEN, ENTLADEN].includes(r) && [0, OFFEN].includes(w))),
  gesamt: (n) => n.serien === 0, // nie eine Seriennummer gelesen
});
