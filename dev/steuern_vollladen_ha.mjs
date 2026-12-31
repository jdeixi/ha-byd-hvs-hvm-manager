// Vollladen über einen Kostal oder SMA (Z-218) im Wegwerf-HA: die Abschnitte von dev/steuern_ha.mjs mit WAS=vollladen.
//   WAS=vollladen TEIL=1 HA_CONTAINER=… HA_TEST_URL=… node dev/test_kostal_steuern_ha.mjs <Ordner>      (oder test_sma_steuern_ha)
// Sechs Abschnitte, jeder richtet sich selbst ein. Am besten jeder in einem eigenen Wegwerf-HA (TEIL=1 … TEIL=6):
//   1 Häkchen, Erinnerung mit Grund, Knopf, erster Lauf bis 100 %: Er wird gespeichert
//   2 nachts von selbst; bei 97 % neu geladen; das BMS bleibt bei 99 % stehen
//   3 Zellwerte weg, Zelle zu hoch, jemand stellt am Steuermodus um, zweites Programm, Verbindung kurz weg: jedes Mal über 95/90 %
//   4 Home Assistant bei 97 % neu gestartet; das Vollladen steht auf „Nur beobachten“
//   5 Die Sonne geht mitten im Laden auf (dauert 40 Minuten)
//   6 bei 97 % von Hand gestoppt: Automatik gewählt, „sofort beenden“, „Alles zurücksetzen“, Häkchen weg; am Tag lädt es nicht von selbst
// Ladestand und Zellen stellt der Test, die Uhrzeit des Rechners bleibt: Nacht wird es durch Zeitzone und Längengrad.
import fs from "node:fs";
import path from "node:path";
import { funktionenAbo } from "./funktionen_abo.mjs";

const STUFE = "input_select.akku_vollladen", ZULETZT = "input_datetime.akku_zuletzt_voll";
const EINGRIFF = "input_boolean.akku_vollladen_eingriff", MERKER = "input_text.akku_vollladen_merker";
const FEIN = "input_text.akku_vollladen_werte";
const ZAHLEN = ["akku_ziel_ladestand", "akku_ladeleistung", "akku_hochstdauer"];
const MODUS = "input_select.akku_modus", AUTOMATIK = "Automatik", H_LADEN = "Laden aus Netz";

export function vollladen(t) {
  const { H, NEU, DATEI, J, check, bis, sleep, dienst, zustand, dialog, reg, saetze, gleich, kommt, kurz, ruhe, frei, gesperrt, setzen,
    helfer, helferStellen, zahlStellen, waehlen, leistung, versuch, grund, kamMeldung, meldungen, nichtsSeit, einrichten, aktivStellen,
    loeschen, lage, gewaehlt, lesen, alsBenutzer, neuladen, geladen, wiederAuf, neustart, druecken, stufe, wirksam, diagnose, nb } = t;
  const wert = async (id) => (await zustand(id))?.state;
  const vorlage = async (x) => (await (await t.ha().fetchWithAuth("/api/template", { method: "POST",
    headers: { "Content-Type": "application/json" }, body: J({ template: x }) })).text()).trim();

  // ---- Der Akku: Wechselrichter und BMS zeigen denselben Ladestand, das BMS meldet sich alle 20 s ----
  let puls, zellen = 3350;
  const melden = (werte = {}) => dienst("byd_hvs", "nachbau_setzen",
    { werte, zellen: { 1.1: Array(16).fill(zellen), 1.2: Array(16).fill(zellen - 10) } });
  const pulsAn = () => { clearInterval(puls); puls = setInterval(() => melden().catch(() => {}), 20000); };
  const pulsAus = () => clearInterval(puls);
  async function akku(soc, mv = zellen) {
    zellen = mv;
    await setzen({ werte: H.soc(soc) });
    await melden({ soc });
  }

  // ---- 2.0 ----
  const knopf = async () => (await reg()).find((x) => x.unique_id.endsWith("_vollladen_start"))?.entity_id;
  async function vollladenStufe(s, uhr = "12:00:00") {
    const zelle = (await reg()).find((x) => /hoechste_zellspannung$/.test(x.unique_id) && !x.disabled_by)?.entity_id;
    const r = await dialog("vollladen", { vollladen_stufe: s, entitaeten: { vl_zelle_max: zelle },
      einstellungen: { vl_pruefzeit: uhr, vl_ladeleistung: 2500, vl_hoechstdauer: 4, vl_end_spannung: 3.45, vl_endleistung: 500,
        vl_abbruch: 3.7, vl_neuer_versuch: 3, vl_ankuendigen: 0, vl_voll_soc: 99.5, vl_kapazitaet: 2 } });
    check(`Vollladen „${s}“, Prüfzeit ${uhr.slice(0, 5)}`, r.type === "create_entry" && await bis(async () => {
      const x = await zustand(zelle); return x && Number(x.state) > 3; }, 30000), `${r.type} ${J(r.errors || {})} ${await wert(zelle)}`);
    await wiederBereit();
  }
  /** Jedes Speichern lädt 2.0 neu: Bis es den Wechselrichter wieder gelesen hat, darf es nichts und lehnt den Knopf ab. */
  const wiederBereit = async () => {
    await frei("nach dem Speichern");
    check("… die Akku-Steuerung ist „Aktiv“", await bis(async () => await wirksam() === "aktiv", 60000), await wirksam());
  };
  const gleichGeprueft = () =>
    vorlage("{{ (now() + timedelta(seconds=120 if now().second > 35 else 60)).strftime('%H:%M') }}:00");
  const faellig = async () => dienst("input_datetime", "set_datetime",
    { entity_id: ZULETZT, timestamp: Math.round(Date.now() / 1000) - 30 * 86400 });
  const mitHaekchen = async () => {
    const r = await dialog("wr_steuern", { ...H.haken(true), wr_steuern_voll: true });
    check("Häkchen „von selbst voll laden“ gespeichert", r.type === "create_entry", `${r.type} ${J(r.errors || {})}`);
    await wiederBereit();
  };
  /** Alles bereit, Ladestand 57 %, Ziel 80 %, 1000 W, 2 h: So soll es danach wieder stehen. */
  async function bereit(ergebnisse = {}) {
    await einrichten({ ergebnisse: { teil: 2, nach_sollwert: H.mit_pause, ...ergebnisse } });
    pulsAn();
    await akku(57, 3350);
    await aktivStellen();
    await werteStellen();
  }
  const werteStellen = async () => {
    for (const [i, name] of ZAHLEN.entries()) await zahlStellen(name, [80, 1000, 2][i]);
  };
  async function druecktKnopf(was) {
    const eid = await knopf(), ab = Date.now();
    let x; // Die Meldung vom letzten Mal darf noch ausstehen: dann ein paar Minuten lang noch einmal
    await bis(async () => { x = await versuch(() => druecken(eid)); return !x || !/läuft schon/.test(grund(x)); }, 330000);
    const da = !x && await kommt(H.satz.laden(1500), ab, 90000);
    check(`${was}: Knopf „Vollladen jetzt starten“, 1500 W kommen an, mehr zeigte der Gerätetest nicht`, da,
      x ? grund(x) : `${kurz(await saetze(ab))} ${J(await meldungen())}`);
    return da;
  }
  async function laedtWeiter(was, satz = H.satz.laden(1500)) {
    await ruhe();
    const ab = Date.now();
    await sleep(2 * H.takt_ms + 5000);
    await ruhe();
    const seither = await saetze(ab);
    return check(`${was}: lädt weiter`, seither.length >= 1 && seither.every((s) => gleich(s.satz, satz)) &&
      (await lage())?.zustand === "steuert" && await helfer() === H_LADEN,
      `${await helfer()} ${J((await lage())?.zustand)} ${kurz(seither)}`);
  }
  /** Der Wächter hat aufgeräumt: Eingriff aus, Akku-Modus „Automatik“, Ziel, Leistung und Höchstdauer wie vorher. */
  async function aufgeraeumt(was) {
    const da = async () => [await helfer(), await wert(EINGRIFF), ...await Promise.all(ZAHLEN.map((n) => wert(`input_number.${n}`)))];
    const ist = async () => { const x = await da(); return x[0] === AUTOMATIK && x[1] === "off" && Number(x[2]) === 80 &&
      Number(x[3]) === 1000 && Number(x[4]) === 2; };
    check(`${was}: Akku-Modus „Automatik“, Eingriff aus, Ziel, Leistung und Höchstdauer wie vorher`, await bis(ist, 60000), J(await da()));
  }
  const endet = async (was, ab, ms) => {
    const s = await kommt(H.satz.beenden, ab, ms);
    check(`${was}: das Beenden kommt an`, s, kurz(await saetze(ab)));
    return s;
  };
  /** Die Meldung am Ende kommt, sobald das BMS 100 % zeigt oder nach 3 Minuten. */
  const endmeldung = async (was, ab, ...muster) => check(`${was}: die Meldung am Ende sagt es`,
    await bis(() => kamMeldung(ab, ...muster), 240000), J(await meldungen()));
  const zurueckAuf57 = async () => { await setzen({ akku_voll: false }); await akku(57, 3350); };

  // ---- Uhrzeit und Sonne ----
  /** In Home Assistant ist es jetzt kurz nach 1 Uhr, am Äquator: Die Sonne geht dort um 6 auf. Gilt ab dem nächsten Start. */
  const nacht = () => esIst(1);
  function esIst(stunde) {
    let o = stunde - new Date().getUTCHours();
    if (o < -11) o += 24;
    const zone = o === 0 ? "Etc/GMT" : `Etc/GMT${o > 0 ? "-" : "+"}${Math.abs(o)}`, datei = path.join(t.dir, "configuration.yaml");
    const neu = fs.readFileSync(datei, "utf8").replace(/^ {2}(latitude|longitude): .*\n/gm, "")
      .replace(/^ {2}time_zone: .*$/m, `  time_zone: ${zone}\n  latitude: 0.01\n  longitude: ${o * 15}`);
    fs.writeFileSync(datei, neu);
    return { zone, laenge: o * 15 };
  }
  const sonne = async () => Date.parse(await vorlage("{{ state_attr('sun.sun', 'next_rising') }}"));

  // ---- 1 ----
  async function ersterLauf() {
    await bereit();
    check("ohne das Häkchen gibt es den Knopf nicht", !(await knopf()), await knopf());
    await faellig();
    await dienst("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
    let ab = Date.now();
    await vollladenStufe("aktiv", await gleichGeprueft());
    check("fällig, Stufe „Aktiv“, kein Häkchen: Es kommt nur die Erinnerung, mit dem Grund",
      await bis(() => kamMeldung(ab, /Von selbst lädt 2\.0 ihn heute nicht/, /Häkchen „2\.0 darf den Akku von selbst voll laden“ fehlt/), 150000),
      J(await meldungen()));
    await nichtsSeit(ab, "kein Häkchen", H.takt_ms);

    let r = await dialog("wr_steuern", { ...H.haken(false), wr_steuern_voll: true });
    check("nur das letzte Häkchen: abgelehnt", r.errors?.base === "voll_alle_haekchen", `${r.type} ${J(r.errors || {})}`);
    await mitHaekchen();
    check("… das Vollladen der Karte ging dabei von „Aktiv“ auf „Nur erinnern“", await wert(STUFE) === "Nur erinnern", await wert(STUFE));
    const eid = await bis(knopf, 20000);
    check("… der Knopf ist da", eid, eid);
    await dienst("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
    ab = Date.now();
    await vollladenStufe("aktiv", await gleichGeprueft());
    check("mit Häkchen, noch kein erster Lauf: wieder nur die Erinnerung, mit dem Grund",
      await bis(() => kamMeldung(ab, /Der erste Lauf fehlt noch/), 150000), J(await meldungen()));
    await nichtsSeit(ab, "kein erster Lauf", H.takt_ms);

    ab = Date.now();
    const http = await alsBenutzer(eid);
    check("Knopf ohne Admin-Rechte: abgelehnt", !http.ok, `${http.status}`);
    await akku(96);
    await sleep(H.takt_ms);
    let x = await versuch(() => druecken(eid));
    check("Knopf bei 96 %: abgelehnt, mit Grund", /schon fast voll/.test(grund(x)), grund(x));
    await akku(57);
    await stufe("beobachten");
    x = await versuch(() => druecken(eid));
    check("Knopf, Akku-Steuerung „Nur beobachten“: abgelehnt, mit Grund", /Akku-Steuerung von 2\.0 steht nicht auf „Aktiv“/.test(grund(x)), grund(x));
    await nichtsSeit(ab, "abgelehnte Knöpfe", 5000);
    await aktivStellen();
    r = await dialog("wr_steuern");
    check("Dialog: noch kein Lauf", r.description_placeholders?.voll === "noch keiner", J(r.description_placeholders?.voll));

    ab = Date.now();
    const abo = await funktionenAbo(process.env.HA_TEST_URL || "http://127.0.0.1:8200", t.dir);  // wie die Karte, vor dem Start
    const karte = () => abo.liste.map((x) => x.funktionen.fronius_akku_vollladen.nur_erinnern);
    check("Karte: Es erinnert nur (Z-235)", abo.vollladen().wirksam === "aktiv" && J(karte()) === "[true]", J(abo.vollladen()));
    if (!await druecktKnopf("erster Lauf")) return;
    check("Karte: Jetzt lädt es", await bis(() => karte().at(-1) === false, 15000), J(karte()));
    check("… Ziel 100 %, Eingriff an", Number(await wert("input_number.akku_ziel_ladestand")) === 100 && await wert(EINGRIFF) === "on");
    check("… die Meldung sagt „Bleib dabei“", await kamMeldung(ab, /Bleib dabei/), J(await meldungen()));
    for (const p of [H.oben, 97, 99]) {
      await akku(p);
      await laedtWeiter(`bei ${p} %`);
    }
    await ruhe();
    ab = Date.now();
    await akku(99, 3460);
    check("höchste Zelle über 3,45 V: 500 W kommen an", await kommt(H.satz.laden_gesenkt(500), ab, 120000), kurz(await saetze(ab)));
    await laedtWeiter("mit 500 W bei 99 %", H.satz.laden(500));
    await ruhe();
    ab = Date.now();
    await akku(100, 3480);
    await endet("100 %", ab, 60000);
    await aufgeraeumt("100 %");
    await frei("100 %");
    await endmeldung("100 %", ab, /Der erste Lauf ist gespeichert/);
    check("… die Karte erfährt es ohne Neuladen: Ab jetzt lädt es von selbst", await bis(() => karte().at(-1) === false, 10000) && J(karte().slice(0, 2)) === "[true,false]", J(karte()));
    abo.zu();
    const v = await bis(() => lesen(DATEI)?.data?.[H.typ]?.voll, 15000);
    check("… der Lauf steht im Speicher", v?.soc === 100 && v.zelle_v >= 3.46 && v.zelle_v <= 3.48 && v.dauer_s > 60, J(v));
    check("… „zuletzt voll“ ist jetzt", Date.now() / 1000 - (await zustand(ZULETZT)).attributes.timestamp < 900, await wert(ZULETZT));
    r = await dialog("wr_steuern");
    check("… der Dialog zeigt ihn", /^\d\d\.\d\d\.\d{4}, 100 %$/.test(r.description_placeholders?.voll), J(r.description_placeholders?.voll));
    const d = JSON.parse(await diagnose()).data;
    check("… die Diagnose auch", /"erster_lauf":\{"datum"/.test(J(d)) && !J(d).includes("host.docker.internal"));
    pulsAus();
    await loeschen();
  }

  // ---- 2 ----
  async function vonSelbst() {
    const { zone } = nacht();
    await bereit({ voll: true });
    await mitHaekchen();
    const uhr = await vorlage("{{ now().strftime('%H:%M') }}");
    check(`In Home Assistant ist es Nacht (${zone})`, /^0[12]:/.test(uhr), uhr);
    await dienst("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
    await faellig();
    const vorher = await wert(ZULETZT);
    let ab = Date.now();
    await vollladenStufe("aktiv", await gleichGeprueft());
    if (!check("zur Prüfzeit lädt es von selbst: 1500 W kommen an", await kommt(H.satz.laden(1500), ab, 240000),
      `${kurz(await saetze(ab))} ${J(await meldungen())}`)) return;
    check("… mit einer Meldung, ohne „Bleib dabei“", await kamMeldung(ab, /Lädt jetzt aus dem Netz auf 100 %/) &&
      !(await kamMeldung(ab, /Bleib dabei/)), J(await meldungen()));
    await akku(97);
    await laedtWeiter("bei 97 %");
    await sleep(130000); // die 5-Minuten-Prüfung greift erst, wenn der Akku-Modus 2 Minuten steht
    await ruhe();
    await neuladen();
    ab = Date.now();
    await geladen();
    await wiederAuf("bei 97 % neu geladen", ab);
    await laedtWeiter("neu geladen, bei 97 %");

    await akku(99);
    await ruhe();
    ab = Date.now();
    await setzen({ akku_voll: true });
    const s = await endet("bei 99 % nimmt der Akku nichts mehr auf", ab, 780000);
    check("… nach 10 Minuten, nicht früher", s && s.von - ab > 540000, s && `${Math.round((s.von - ab) / 1000)} s`);
    await aufgeraeumt("bei 99 % voll genug");
    await frei("bei 99 % voll genug");
    await endmeldung("bei 99 % voll genug", ab, /nahm 10 Minuten lang nichts mehr auf/);
    check("… „zuletzt voll“ bleibt, wie es war: Es waren keine 100 %", await wert(ZULETZT) === vorher, `${vorher} → ${await wert(ZULETZT)}`);
    pulsAus();
    await loeschen();
  }

  // ---- 3 ----
  async function dazwischen() {
    await bereit();
    await mitHaekchen();
    await vollladenStufe("aktiv");

    // Zellwerte weg: unter 95/90 % egal, darüber nicht
    if (await druecktKnopf("Zellwerte weg")) {
      await akku(97);
      await laedtWeiter("bei 97 %");
      pulsAus();
      const ab = Date.now();
      await gesperrt("keine Zellwerte mehr", "bis_automatik", "soc_oben", 330000);
      check("… nach 3 Minuten, nicht früher", Date.now() - ab > 150000, `${Math.round((Date.now() - ab) / 1000)} s`);
      await endet("keine Zellwerte mehr", ab, 60000);
      await aufgeraeumt("keine Zellwerte mehr");
      await endmeldung("keine Zellwerte mehr", ab, /Zellspannung war über 2 Minuten nicht lesbar/);
      pulsAn();
      await zurueckAuf57();
      await waehlen("auto");
      await frei("„auto“ gewählt");
    }

    // Eine Zelle zu hoch
    if (await druecktKnopf("Zelle zu hoch")) {
      await akku(97);
      await laedtWeiter("bei 97 %");
      const ab = Date.now();
      await akku(98, 3710);
      await endet("Zelle bei 3,71 V", ab, 180000);
      await aufgeraeumt("Zelle bei 3,71 V");
      await frei("Zelle bei 3,71 V");
      await endmeldung("Zelle bei 3,71 V", ab, /Eine Zelle wurde zu hoch/, /Als erster Lauf zählt das noch nicht/);
      await zurueckAuf57();
    }

    // Verbindung kurz weg, dann stellt jemand am Steuermodus selbst Laden ein: Für ihn gilt wieder die Grenze
    if (await druecktKnopf("jemand übernimmt")) {
      await akku(97);
      await laedtWeiter("bei 97 %");
      await setzen({ stumm: true });
      await sleep(H.typ === "kostal" ? 60000 : 75000);
      await setzen({ stumm: false });
      await sleep(H.takt_ms + 10000);
      await laedtWeiter("Verbindung war eine Minute weg");
      await ruhe();
      const ab = Date.now();
      const x = await versuch(async () => { await waehlen("charge_from_grid"); await leistung("laden", 500); });
      await gesperrt("Steuermodus und Leistung bei 97 % von Hand gewählt", "bis_automatik", "soc_oben", 120000);
      await endet("von Hand gewählt", ab, 60000);
      await aufgeraeumt(`von Hand gewählt (${x ? grund(x) : "angenommen"})`);
      await zurueckAuf57();
      await waehlen("auto");
      await frei("„auto“ gewählt");
    }

    // Ein zweites Programm schreibt ab 90 % dazwischen
    if (await druecktKnopf("zweites Programm")) {
      await akku(97);
      await laedtWeiter("bei 97 %");
      await setzen({ werte: H.zweites.werte });
      const ab = Date.now();
      await nb.ruf("zweites_programm", { satz: H.zweites.satz, alle_s: 1 });
      await gesperrt("zweites Programm bei 97 %", "bis_freigabe", "zweites", 300000);
      await aufgeraeumt("zweites Programm");
      await nb.ruf("zweites_programm");
      check("… kein Lauf gespeichert", !lesen(DATEI)?.data?.[H.typ]?.voll, J(lesen(DATEI)?.data?.[H.typ]?.voll));
      await sleep(5000);
      const s = (await saetze(ab)).at(-1);
      check("… zuletzt steht das Beenden da", s && gleich(s.satz, H.satz.beenden), kurz([s]));
    }
    pulsAus();
    await loeschen();
  }

  // ---- 4 ----
  async function neustartMittendrin() {
    await bereit();
    await mitHaekchen();
    await vollladenStufe("aktiv");
    if (!await druecktKnopf("Neustart")) return;
    await akku(97);
    await laedtWeiter("bei 97 %");
    await sleep(130000);
    await ruhe();
    pulsAus();
    let ab = Date.now();
    await neustart();
    pulsAn();
    await bis(async () => await helfer() === AUTOMATIK, 600000);
    await aufgeraeumt("bei 97 % neu gestartet");
    await sleep(H.takt_ms + 5000);
    const seither = await saetze(ab), geladen_ = seither.filter((s) => gleich(s.satz, H.satz.laden(1500)));
    check("… höchstens drei Runden wurde noch geladen", geladen_.length <= 3, kurz(seither));
    check("… zuletzt steht das Beenden da", gleich(seither.at(-1)?.satz || [], H.satz.beenden), kurz(seither.slice(-2)));
    check("… kein Lauf gespeichert", !lesen(DATEI)?.data?.[H.typ]?.voll);
    await waehlen("auto");
    await frei("nach dem Neustart");

    // „Nur beobachten“: Der Knopf startet nichts, und wer sonst lädt, hört bei 95/90 % auf
    await zurueckAuf57();
    await vollladenStufe("beobachten");
    ab = Date.now();
    const x = await versuch(async () => druecken(await knopf()));
    check("Vollladen „Nur beobachten“, Knopf: abgelehnt, mit Grund", /steht in 2\.0 nicht auf „Aktiv“/.test(grund(x)), grund(x));
    await nichtsSeit(ab, "Vollladen „Nur beobachten“", 5000);
    await zahlStellen("akku_ziel_ladestand", 100);
    await dienst("input_boolean", "turn_on", { entity_id: EINGRIFF });
    await helferStellen(H_LADEN);
    check("Akku-Modus von Hand auf „Laden aus Netz“: 1000 W kommen an", await kommt(H.satz.laden(1000), ab, 60000), kurz(await saetze(ab)));
    ab = Date.now();
    await akku(97);
    await gesperrt("… bei 97 %, auch mit eingeschaltetem Eingriff", "bis_automatik", "soc_oben", 120000);
    await endet("… bei 97 %", ab, 60000);
    await dienst("input_boolean", "turn_off", { entity_id: EINGRIFF });
    pulsAus();
    await loeschen();
  }

  // ---- 5 ----
  async function sonnenaufgang() {
    const { zone, laenge } = nacht();
    await bereit({ voll: true });
    await mitHaekchen();
    await dienst("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
    await faellig();
    await akku(98);
    await sleep(3000);
    // Von 98 % bis 100 % braucht es (2 kWh) mit Spielraum 35 Minuten: Die Sonne soll 38 Minuten nach der Prüfzeit aufgehen
    const uhr = await gleichGeprueft();
    const start = Date.parse(await vorlage(`{{ today_at('${uhr.slice(0, 5)}').isoformat() }}`)), ziel = start + 38 * 60000;
    let auf = await sonne(), l = laenge;
    for (let i = 0; i < 3 && Math.abs(auf - ziel) > 20000; i++) { // 1 Grad sind 4 Minuten
      l -= (ziel - auf) / 240000;
      l = ((l + 540) % 360) - 180;
      await t.ha().callWS({ type: "config/core/update", latitude: 0.01, longitude: Math.round(l * 1000) / 1000 });
      await sleep(3000);
      auf = await sonne();
    }
    check(`Prüfzeit ${uhr} (${zone}), Sonnenaufgang 38 Minuten danach`, Math.abs(auf - ziel) < 60000, `${(auf - start) / 60000} min`);
    let ab = Date.now();
    await vollladenStufe("aktiv", uhr);
    if (!check("98 %, es lädt von selbst: 1500 W kommen an", await kommt(H.satz.laden(1500), ab, 240000),
      `${kurz(await saetze(ab))} ${J(await meldungen())}`)) return;
    await laedtWeiter("bei 98 %");
    await sleep(Math.max(0, auf - Date.now() - 120000));
    await laedtWeiter("kurz vor Sonnenaufgang");
    ab = Date.now();
    const s = await endet("Sonnenaufgang", ab, 240000);
    check("… nicht vorher", s && s.von >= auf - 5000, s && `${Math.round((s.von - auf) / 1000)} s danach`);
    await aufgeraeumt("Sonnenaufgang");
    await frei("Sonnenaufgang");
    await endmeldung("Sonnenaufgang", ab, /Die Sonne ging auf/);
    pulsAus();
    await loeschen();
  }

  // ---- 6 ----
  async function vonHandGestoppt() {
    const { zone } = esIst(12);
    await bereit();
    await mitHaekchen();
    await vollladenStufe("aktiv");
    const taste = async (k) => (await reg()).find((x) => x.unique_id.endsWith(`_${H.typ}_${k}`))?.entity_id;
    const mittendrin = async (was) => {
      if (!await druecktKnopf(was)) return false;
      await akku(97);
      await laedtWeiter("bei 97 %");
      await ruhe();
      return true;
    };
    const danach = async (was, ab, ...muster) => {
      await aufgeraeumt(was);
      await endmeldung(was, ab, /Als erster Lauf zählt das noch nicht/, ...muster);
      check("… kein Lauf gespeichert", !lesen(DATEI)?.data?.[H.typ]?.voll, J(lesen(DATEI)?.data?.[H.typ]?.voll));
      await zurueckAuf57();
    };

    // „Jetzt beenden“ der Karte stellt den Akku-Modus auf „Automatik“
    if (await mittendrin("„Jetzt beenden“")) {
      const ab = Date.now();
      await helferStellen(AUTOMATIK);
      await endet("„Jetzt beenden“ bei 97 %", ab, 30000);
      await frei("„Jetzt beenden“ bei 97 %");
      await danach("„Jetzt beenden“ bei 97 %", ab);
    }

    // Der Knopf „sofort beenden“ am Wechselrichter sperrt, bis jemand wieder freigibt
    if (await mittendrin("„sofort beenden“")) {
      const ab = Date.now();
      await druecken(await taste("steuerung_beenden"));
      await endet("„sofort beenden“ bei 97 %", ab, 30000);
      await gesperrt("„sofort beenden“ bei 97 %", "bis_freigabe", "knopf");
      await danach("„sofort beenden“ bei 97 %", ab);
      await druecken(await taste("steuerung_freigeben"));
      await frei("„wieder freigeben“");
    }

    if (await mittendrin("„Alles zurücksetzen“")) {
      const ab = Date.now(), zurueck = (mehr = {}) => t.ha().callWS({ type: `${NEU}/zuruecksetzen`, ...mehr });
      await zurueck({ starten: true });
      await endet("„Alles zurücksetzen“ bei 97 %", ab, 60000);
      const r = await bis(async () => { const z = await zurueck(); return z.phase !== "laeuft" ? z : null; }, 420000);
      check("… fertig, nichts offen", ["fertig", "nachgeholfen"].includes(r?.phase) && !(r.offen || []).length, J(r));
      await frei("„Alles zurücksetzen“ bei 97 %", H.pause_ms + 90000);
      await danach("„Alles zurücksetzen“ bei 97 %", ab);
      await werteStellen();
    }

    if (await mittendrin("Häkchen weg")) {
      const ab = Date.now();
      const r = await dialog("wr_steuern", { ...H.haken(true), wr_steuern_voll: false });
      check("Häkchen bei 97 % herausgenommen", r.type === "create_entry", `${r.type} ${J(r.errors || {})}`);
      await endet("Häkchen weg", ab, 120000);
      await danach("Häkchen weg", ab, /Häkchen „2\.0 darf den Akku von selbst voll laden“ ist weg/);
      await frei("Häkchen weg");
      const seither = await saetze(ab);
      check("… danach wurde nicht noch einmal geladen", seither.every((s) => gleich(s.satz, H.satz.beenden)), kurz(seither));
      check("… den Knopf gibt es nicht mehr", !(await knopf()), await knopf());
    }
    pulsAus();
    await loeschen();

    // Am Tag lädt es nicht von selbst, auch nach dem ersten Lauf. Es zählt die Prüfzeit der Karte, nicht die im Dialog
    await bereit({ voll: true });
    await mitHaekchen();
    const uhr = await vorlage("{{ now().strftime('%H:%M') }}");
    check(`In Home Assistant ist es Mittag (${zone})`, /^1[23]:/.test(uhr), uhr);
    await dienst("input_select", "select_option", { entity_id: STUFE, option: "Aktiv" });
    await vollladenStufe("aktiv", "01:00:00");
    await faellig();
    const ab = Date.now(), pruef = (await gleichGeprueft()).slice(0, 5);
    await dienst("input_text", "set_value", { entity_id: FEIN, value: J({ u: pruef }) });
    check(`fällig, Prüfzeit der Karte ${pruef}: Es kommt nur die Erinnerung, mit dem Grund`,
      await bis(() => kamMeldung(ab, /Von selbst lädt 2\.0 nur nachts/), 180000), `${await wert(FEIN)} ${J(await meldungen())}`);
    await nichtsSeit(ab, "am Tag", H.takt_ms);
    await dienst("input_text", "set_value", { entity_id: FEIN, value: "" });
    pulsAus();
    await loeschen();
  }

  return [["Häkchen, Knopf, erster Lauf", ersterLauf], ["nachts von selbst", vonSelbst], ["Störungen über 95/90 %", dazwischen],
    ["Neustart, „Nur beobachten“", neustartMittendrin], ["Sonnenaufgang", sonnenaufgang],
    ["bei 97 % von Hand gestoppt, am Tag", vonHandGestoppt]]
    .map(([name, tun]) => [name, async () => { try { await tun(); } finally { pulsAus(); } }]);
}
