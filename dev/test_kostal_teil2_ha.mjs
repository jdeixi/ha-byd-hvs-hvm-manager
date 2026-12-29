// Kostal-Gerätetest Teil 2 im Wegwerf-HA gegen den Nachbau dev/nachbau/kostal_wr – nur am Nachbau:
//   OHNE_FM=1 KOSTAL_WR=1 HA_TAG=2026.12.3 HA_CONTAINER=… HA_PORT=… sh dev/wegwerf_ha.sh <Ordner> start
//   HA_CONTAINER=… HA_TEST_URL=… node dev/test_kostal_teil2_ha.mjs <Ordner>
// Neuer Ordner je Lauf (der Test löscht am Ende den Eintrag). Was er der Reihe nach prüft, steht in dev/teil2_ha.mjs. Hier
// steht, was beim Kostal gilt: elf Schritte, nur 1034/1038/1040, laden höchstens 3000 W, entladen höchstens 500 W, am Ende
// beide Grenzen wieder offen. Mit „pause“ hinter dem Ordner steht der Akku nach dem Rückfall aus „Entladen“ erst 75 s still,
// dann wartet der Schritt „Rückgabe“ länger als sonst. Nur Testdaten.
import { J, folge, teil2 } from "./teil2_ha.mjs";

const PAUSE = process.argv.includes("pause");
const SOLL = 1034, LADEN = 1038, ENTLADEN = 1040, OFFEN = 5000;
const optionen = { kt_erlaubt: true, kt_bestaetigt: true, kt_wartezeit: 60, kt_netzladen: true, kt_schritt: 60,
  kt_ui: "V01.30.00", kt_hoch: true };

await teil2({
  typ: "kostal", name: "Kostal", nb: "kostal_wr", port: 6502, geraet: 71, dialog: "kostal_geraetetest", optionen,
  netzladen: "kt_netzladen", schrittdauer: "kt_schritt",
  nachbau: { wartezeit_s: 60, ...(PAUSE && { pause_s: 75 }) },
  last: (w) => ({ werte: { 582: ["s16", w] } }),
  rueckweg: [[SOLL, 0], [LADEN, OFFEN], [ENTLADEN, OFFEN]],
  zuKurz: [["30 s je Schritt", { kt_schritt: 30 }, /mindestens 60 s je Schritt/],
    ["30 s Wartezeit", { kt_wartezeit: 30 }, /mindestens 60 s Wartezeit/]],
  neueFelder: ["wr_anlage", "kt_ui", "kt_hoch"], altAbgelehnt: /UI/,
  ablehnungen: [
    ["Ladestand 57 % bei Mindest-Ladestand 50 %", { 1042: ["f32", 50] }, /10 Punkte/],
    ["Mindest-Ladestand 72 %", { 1042: ["f32", 72] }, /zu hoch: im Web-Portal tiefer stellen/],
    ["1080 = 0", { 1080: ["u16", 0] }, /Extern über Protokoll \(Modbus TCP\)/],
  ],
  async dialogPruefen({ dialog, check, mitWerten }) {
    const f = await dialog();
    const feld = (k) => (f.data_schema || []).find((x) => x.name === k);
    check("Dialog: „Netzladen mit 1500 und 3000 W“ ab Werk aus, Feld für die UI-Version da",
      feld("kt_hoch")?.default === false && !!feld("kt_ui"), J((f.data_schema || []).map((x) => x.name)));
    const P = (x) => x.description_placeholders || {};
    check("Dialog nennt den nötigen Ladestand für Teil 2 samt Rechnung (5 % + 10)",
      P(f).soc_min === "**15 %** (Mindest-Ladestand 5 % + 10)" && P(f).soc_hinweis === "", J(P(f)));
    await mitWerten({ 1042: ["f32", 72] }, async () => {
      const g = P(await dialog());
      check("Mindest-Ladestand 72 %: Der Dialog sagt, dass er zu hoch ist und was hilft",
        g.soc_min === "**82 %** (Mindest-Ladestand 72 % + 10)" && /für Teil 2 zu hoch:\*\* Stell ihn/.test(g.soc_hinweis), J(g));
    });
    const { kt_ui: _ui, ...ohne } = optionen;
    for (const [was, eingabe] of [["ohne UI-Version", ohne], ["UI-Version ohne Ziffer", { ...optionen, kt_ui: "neu" }],
      ["UI-Version nur aus Leerzeichen", { ...optionen, kt_ui: "  " }]]) {
      const r = await dialog(eingabe);
      check(`Dialog: ${was} abgelehnt`, r.type === "form" && r.errors?.kt_ui === "kt_ui", `${r.type} ${J(r.errors || {})}`);
    }
  },
  schritte: ["netzladen", "sperre_nach_laden", "halt", "loslassen", "grenze_nach_halt", "netzladen_1500", "netzladen_3000",
    "entladen", "rueckgabe", "entladen_sperren", "freigeben"],
  erwartet: [["netzladen", "ergebnis", "folgt"], ["sperre_nach_laden", "code", "lebt_weiter"], ["halt", "code", "steht"],
    ["loslassen", "code", "regelt_selbst"], ["grenze_nach_halt", "code", "grenze_wirkt"],
    ["netzladen_1500", "ergebnis", "folgt"], ["netzladen_3000", "ergebnis", "folgt"], ["entladen", "ergebnis", "folgt"],
    ["rueckgabe", "rueckfall", "faellt_zurueck"], ["entladen_sperren", "ergebnis", "folgt"],
    ["freigeben", "ergebnis", "folgt"]],
  // der letzte Befehl gilt da noch: Das Logbuch sagt, ab wann der Kostal wieder auf „Intern“ darf (Z-214)
  fertig: /^fertig\. Stell den Kostal erst ab \d\d:\d\d Uhr wieder auf intern, sonst /,
  schreibfolge(n, check) {
    const W = n.geschrieben_werte, je = (reg) => folge(W.filter(([r]) => r === reg).map(([, w]) => w));
    check("nur 1034/1038/1040 geschrieben, keine Seriennummer gelesen",
      W.every(([r]) => [SOLL, LADEN, ENTLADEN].includes(r)) && n.serien === 0);
    check("Sollwerte der Reihe nach: −500, 0, −1500, −3000, +500", J(je(SOLL)) === J([-500, 0, -1500, -3000, 500]),
      J(je(SOLL)));
    check("Entladegrenze der Reihe nach: offen, 0, offen, 500, offen, 0, offen",
      J(je(ENTLADEN)) === J([OFFEN, 0, OFFEN, 500, OFFEN, 0, OFFEN]), J(je(ENTLADEN)));
    check("Ladegrenze immer offen", J(je(LADEN)) === J([OFFEN]), J(je(LADEN)));
    check("zuletzt einmal beide Grenzen offen, kein Sollwert",
      J([...W.slice(-2)].sort()) === J([[LADEN, OFFEN], [ENTLADEN, OFFEN]]) && W.at(-3)[1] === 0, J(W.slice(-4)));
  },
  gespeichert(sp, check) {
    const b = sp.befehle || {}, bf = sp.befunde || {};
    check("Speicher: Gerät mit UI-Version, wie sie zählt",
      sp.rahmen?.ui === "1.30" && !!sp.rahmen?.modell && /^MC .+ · IOC .+/.test(sp.rahmen?.firmware || ""),
      J({ ...sp.rahmen, anlage: undefined }));
    check("Speicher: Netzladen 500, 1500 und 3000 W, Entladen, Sperre und Grenze belegt",
      ["500", "1500", "3000"].every((w) => b.netzladen?.[w]?.urteil === "folgt") &&
      b.entladen?.["500"]?.urteil === "folgt" && b.entladen_sperren?.["0"]?.urteil === "folgt" &&
      b.entladegrenze?.["0"]?.urteil === "folgt", J(b).slice(0, 600));
    check("Speicher: alle vier Befunde",
      J(["A1", "A2", "A3", "A4"].map((k) => bf[k]?.code)) === J(["lebt_weiter", "steht", "regelt_selbst", "grenze_wirkt"]),
      J(bf));
    const z = sp.rueckfall?.entladen;
    const [von, bis] = PAUSE ? [125, 170] : [55, 95];
    check(`Speicher: Rückfall mit gemessener Zeit (60 s Wartezeit${PAUSE ? " und 75 s Pause" : ""}, Raster 10 s), Werte für „offen“`,
      z?.urteil === "faellt_zurueck" && z.zeit_s >= von && z.zeit_s <= bis &&
      sp.offen?.laden_w === OFFEN && sp.offen?.entladen_w === OFFEN, J([z, sp.offen]));
  },
  logbuch(lb, check) {
    const n = lb.filter((z) => /entlädt noch nicht lange genug von selbst: höchstens 120 s länger warten/.test(z)).length;
    check(PAUSE ? "Logbuch: Die Rückgabe wartete einmal länger" : "Logbuch: kein Schritt wartete länger", n === (PAUSE ? 1 : 0), n);
  },
});
