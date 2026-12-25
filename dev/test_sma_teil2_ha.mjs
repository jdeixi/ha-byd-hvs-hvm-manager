// SMA-Gerätetest Teil 2 im Wegwerf-HA gegen den Nachbau dev/nachbau/sma_wr – nur am Nachbau:
//   OHNE_FM=1 SMA_WR=1 HA_TAG=2026.12.3 HA_CONTAINER=… HA_PORT=… sh dev/wegwerf_ha.sh <Ordner> start
//   HA_CONTAINER=… HA_TEST_URL=… node dev/test_sma_teil2_ha.mjs <Ordner>
// Neuer Ordner je Lauf (der Test löscht am Ende den Eintrag). Was er der Reihe nach prüft, steht in dev/teil2_ha.mjs. Hier
// steht, was beim SMA gilt: sieben Schritte, immer der ganze Satz aus sechs Registern, laden höchstens 3000 W, entladen
// höchstens 500 W erzwungen, am Ende einmal „Automatik offen“. Nur Testdaten.
import { J, folge, teil2 } from "./teil2_ha.mjs";

const FREI = 10000, REGISTER = [40793, 40795, 40797, 40799, 40801, 41259];
const automatik = (entladen) => [[41259, 1438], [40793, 0], [40797, 0], [40795, FREI], [40799, entladen], [40801, 0]];
const netzladen = (w) => [[40795, w], [40793, w], [41259, 2289], [40797, 0], [40799, FREI], [40801, 0]];
const ENTLADEN = [[40799, 500], [40797, 500], [41259, 2290], [40793, 0], [40795, FREI], [40801, 0]];
const optionen = { smt_erlaubt: true, smt_bestaetigt: true, smt_netzladen: true, smt_entladen: true, smt_rueckfall: 60,
  smt_schritt: 60, smt_hoch: true };

await teil2({
  typ: "sma", name: "SMA", nb: "sma_wr", port: 5502, geraet: 3, dialog: "sma_geraetetest", optionen,
  netzladen: "smt_netzladen", schrittdauer: "smt_schritt",
  nachbau: { rueckfall_s: 60 },
  last: (w) => ({ werte: { 31393: 0, 31395: w } }),
  rueckweg: automatik(FREI),
  zuKurz: [["30 s je Schritt", { smt_schritt: 30 }, /mindestens 60 s je Schritt/]],
  neueFelder: ["wr_anlage", "smt_hoch"], altAbgelehnt: null,
  ablehnungen: [
    ["Ladestand 85 %", { 30845: 85 }, /30 und 80/],
    ["31061 = 1130", { 31061: 1130 }, /31061/],
  ],
  async dialogPruefen({ dialog, check }) {
    const f = await dialog(), hoch = (f.data_schema || []).find((x) => x.name === "smt_hoch");
    check("Dialog: „Netzladen mit 1500 und 3000 W“ ab Werk aus", hoch?.default === false,
      J((f.data_schema || []).map((x) => x.name)));
  },
  schritte: ["netzladen", "sperre_direkt", "rueckfall_laden", "rueckfall_entladen", "netzladen_1500", "netzladen_3000",
    "automatik"],
  erwartet: [["netzladen", "ergebnis", "folgt"], ["sperre_direkt", "code", "wirkt_sofort"],
    ["rueckfall_laden", "rueckfall", "faellt_zurueck"], ["rueckfall_entladen", "rueckfall", "faellt_zurueck"],
    ["rueckfall_entladen", "grund", "wie_grenze"], ["netzladen_1500", "ergebnis", "folgt"],
    ["netzladen_3000", "ergebnis", "folgt"], ["automatik", "ergebnis", "folgt"], ["automatik", "spitze_w", 1500]],
  schreibfolge(n, check) {
    const W = n.geschrieben_werte, saetze = [];
    for (let i = 0; i < W.length; i += 6) saetze.push(W.slice(i, i + 6));
    check("nur 41259 und 40793–40801 geschrieben", J([...new Set(W.map(([r]) => r))].sort()) === J(REGISTER));
    check("nur ganze Sätze: 500 W laden, Sperre, laden, 500 W entladen, 1500 W, 3000 W laden, Automatik offen",
      J(folge(saetze)) === J([netzladen(500), automatik(0), netzladen(500), ENTLADEN, netzladen(1500), netzladen(3000),
        automatik(FREI)]),
      J(folge(saetze).map((x) => Object.fromEntries(x))).slice(0, 900));
    check("„Automatik offen“ genau einmal, als letztes", saetze.filter((x) => J(x) === J(automatik(FREI))).length === 1);
    check("nie mehr als 3000 W erzwungen, auch nicht zwischen zwei Registern", n.zwang_max_w === 3000, `${n.zwang_max_w} W`);
  },
  gespeichert(sp, check) {
    const b = sp.befehle || {};
    check("Speicher: Gerätetyp als Nummer, Firmware roh, keine UI-Version",
      sp.rahmen?.modell === "Typ 19048" && !!sp.rahmen?.firmware && sp.rahmen.ui === null,
      J({ ...sp.rahmen, anlage: undefined }));
    check("Speicher: Netzladen 500, 1500 und 3000 W und „Automatik offen“ belegt, Entladen 500 W nicht prüfbar",
      ["500", "1500", "3000"].every((w) => b.netzladen?.[w]?.urteil === "folgt") &&
      b.frei_entladen?.["0"]?.urteil === "folgt" && b.entladen?.["500"]?.urteil === "nicht_pruefbar" && !b.entladen_sperren,
      J(b).slice(0, 600));
    check("Speicher: Befund T1", sp.befunde?.T1?.code === "wirkt_sofort", J(sp.befunde));
    for (const k of ["netzladen", "entladen"]) {
      const z = sp.rueckfall?.[k];
      check(`Speicher: Rückfall aus „${k}“ mit gemessener Zeit (60 s, Raster 10 s)`,
        z?.urteil === "faellt_zurueck" && z.zeit_s >= 55 && z.zeit_s <= 80, J(z));
    }
  },
});
