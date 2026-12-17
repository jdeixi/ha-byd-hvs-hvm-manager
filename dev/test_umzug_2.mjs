// Umstieg vom alten Namen (Z-067): 2.0 hieß bis 2.0.0b10 „Fronius Battery Manager“ (fronius_battery_manager).
//   MIT_2ALT=v2.0.0b10 sh dev/wegwerf_ha.sh <neuer Ordner> start ; node dev/test_umzug_2.mjs <neuer Ordner>
// So wie nach einem Update über den Marketplace: alte Fassung im Ordner custom_components/fronius_battery_manager und
// eingerichtet, neue daneben, noch ohne Eintrag. Ablauf: alte einrichten, Zustand setzen, Einstellungen, Entitäten und
// Gerät anpassen (Name, Symbol, Raum, Label, aus, versteckt) → neue hinzufügen → Dialog „Umstieg“ → alles da →
// Sperre, wenn die alte wieder angeht → Reparatur entfernt alten Eintrag und Ordner → Neustart.
// VORHER_AUS=1: Der Nutzer hat die alte Fassung schon selbst ausgeschaltet (der Dialog schaltet dann nichts).
// Startet den Container zweimal neu. Nur Testdaten (Adresse aus TEST-NET-1).
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import crypto from "node:crypto";
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CONTAINER = process.env.HA_CONTAINER || "zwei-null-ha";
const NEU = "byd_hvs_manager", ALT = "fronius_battery_manager", VORHER_AUS = process.env.VORHER_AUS === "1";
const STORES = ["bmslog", "archiv", "modul_soc", "warnungen"];
const dir = process.argv[2];
if (!dir) { console.error("Ordner fehlt"); process.exit(2); }
let ok = 0, fail = 0;
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} ${name}${info !== "" ? `  (${info})` : ""}`); return cond; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const J = (x) => JSON.stringify(x);
const sortiert = (x) => (Array.isArray(x) ? x.map(sortiert) : x && typeof x === "object" ? Object.fromEntries(Object.keys(x).sort().map((k) => [k, sortiert(x[k])])) : x);
const S = (x) => J(sortiert(x));
const messung = [];

let ha;
async function verbinden() {
  for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 180) process.exit(2); await sleep(1000); }
  ha = await haTest(dir);
  for (let i = 0; i < 120; i++) { if ((await ha.callWS({ type: "get_config" })).state === "RUNNING") break; await sleep(1000); }
  await sleep(3000);
}
async function neustart() { ha.close(); execFileSync("docker", ["restart", CONTAINER]); await verbinden(); }
await verbinden();
const flow = (handler) => ha.api("/api/config/config_entries/flow", { handler, show_advanced_options: false });
const step = (id, data) => ha.api(`/api/config/config_entries/flow/${id}`, data);
const eintraege = (domain) => ha.callWS({ type: "config_entries/get", domain });
const zustandE = async (domain) => (await eintraege(domain)).map((e) => e.state).join(",");
const warteAuf = async (domain, soll, s = 40) => { for (let i = 0; i < s; i++) { if ((await zustandE(domain)) === soll) return true; await sleep(1000); } return false; };
const sperren = (entry_id, aus) => ha.callWS({ type: "config_entries/disable", entry_id, disabled_by: aus ? "user" : null });
const register = () => ha.callWS({ type: "config/entity_registry/list" });
const geraete = () => ha.callWS({ type: "config/device_registry/list" });
const eintraegeVon = (d) => d.config_entries || (d.config_entry_id ? [d.config_entry_id] : []);
const zustaende = async () => Object.fromEntries((await ha.callWS({ type: "get_states" })).map((s) => [s.entity_id, s.state]));
const vorlage = async (tpl) => (await (await ha.fetchWithAuth("/api/template", { method: "POST", body: J({ template: tpl }) })).text()).trim();
const hinweise = async () => ((await ha.callWS({ type: "repairs/list_issues" })).issues || []).filter((i) => i.domain === NEU).map((i) => i.issue_id);
const abbild = (d) => { const out = {}; const lauf = (x) => { if (!fs.existsSync(x)) return; for (const n of fs.readdirSync(x)) { const q = path.join(x, n); if (fs.statSync(q).isDirectory()) lauf(q); else out[path.relative(d, q)] = crypto.createHash("sha1").update(fs.readFileSync(q)).digest("hex"); } }; lauf(d); return out; };
const speicher = (name) => { const q = path.join(dir, ".storage", name); return fs.existsSync(q) ? JSON.parse(fs.readFileSync(q, "utf8")) : null; };
const schreiben = (name, data) => fs.writeFileSync(path.join(dir, ".storage", name), J({ version: 1, minor_version: 1, key: name, data }));
const ARCHIV = path.join(dir, "byd_hvs_logger", "archiv"), ORDNER_ALT = path.join(dir, "custom_components", ALT);

check("alte Fassung liegt im Ordner (wie nach dem Update)", fs.existsSync(path.join(ORDNER_ALT, "manifest.json")));
if ((await eintraege(NEU)).length || (await eintraege(ALT)).length) { console.error("Ordner nicht frisch"); process.exit(2); }

// 1) Nachbau byd_hvs; Zustand der alten Fassung vorgeben, bevor sie ihn lädt
if (!(await eintraege("byd_hvs")).length) await flow("byd_hvs");
await sleep(3000);
const jetzt = Math.floor(Date.now() / 1000) * 1000;
const zuletzt = new Date(jetzt - 3600e3);
const archivZuletzt = await vorlage("{{ now().replace(hour=0, minute=25, second=0, microsecond=0).isoformat() }}");
const MARKE = {
  bmslog: { last: zuletzt.toISOString() },
  archiv: { last: archivZuletzt, ok: true, result: "Test" },
  modul_soc: { zustand: null, takt_seit: jetzt / 1000 - 7200, letzter_lauf: new Date(jetzt - 5400e3).toISOString() },
  warnungen: { zell_zuletzt: new Date(jetzt - 86400e3).toISOString(), frueh_zuletzt: new Date(jetzt - 2 * 86400e3).toISOString(), zell_letzte: null, frueh_letzte: null, frueh_pruefung: null },
};
for (const n of STORES) schreiben(`${ALT}.${n}`, MARKE[n]);
fs.mkdirSync(ARCHIV, { recursive: true });
fs.writeFileSync(path.join(ARCHIV, "20260102.json"), J({ day: "2026-01-02", test: true }));

// 2) alte Fassung einrichten
const OPT = { abfrage_s: 45, bmslog_h: 3, akku_adresse: "192.0.2.10", akku_port: 8081 };
let f = await flow(ALT), r = await step(f.flow_id, OPT);
check("alte Fassung eingerichtet", r.type === "create_entry", r.type + " " + (f.step_id || f.reason || ""));
check("alte Fassung läuft", await warteAuf(ALT, "loaded"));
await sleep(6000);
const alt = (await eintraege(ALT))[0];

// 3) wie ein Nutzer: Einstellungen über die eigenen Entitäten, Anpassungen an Entitäten und Gerät
let reg = await register();
const vonAlt = () => reg.filter((e) => e.config_entry_id === alt.entry_id);
const geaendert = [];
const nummer = vonAlt().find((e) => e.entity_id.startsWith("number.") && /abfrage|polling/.test(e.entity_id));
if (nummer) {
  try { await ha.callWS({ type: "call_service", domain: "number", service: "set_value", target: { entity_id: nummer.entity_id }, service_data: { value: 30 } }); geaendert.push(`${nummer.entity_id}=30`); } catch (e) { messung.push(`Abfrage nicht gesetzt: ${e.message}`); }
}
const zs = await ha.callWS({ type: "get_states" });
for (const e of vonAlt().filter((x) => x.entity_id.startsWith("select.") && !x.disabled_by && !/bms|log/.test(x.entity_id)).slice(0, 3)) {
  const st = zs.find((s) => s.entity_id === e.entity_id), opts = (st && st.attributes.options) || [];
  const anders = opts.find((o) => o !== st.state);
  if (!anders) continue;
  try { await ha.callWS({ type: "call_service", domain: "select", service: "select_option", target: { entity_id: e.entity_id }, service_data: { option: anders } }); geaendert.push(`${e.entity_id}=${anders}`); } catch (err) { messung.push(`${e.entity_id} nicht gesetzt: ${err.message}`); }
}
messung.push(`geändert über Entitäten der alten Fassung: ${geaendert.join(", ") || "–"}`);
await sleep(8000);  // Optionen geändert → die alte Fassung lädt sich neu
check("alte Fassung läuft nach den Änderungen", await warteAuf(ALT, "loaded"));
const raum = (await ha.callWS({ type: "config/area_registry/create", name: "Testraum" })).area_id;
let label = null;
try { label = (await ha.callWS({ type: "config/label_registry/create", name: "Testlabel" })).label_id; } catch { /* älteres HA */ }
reg = await register();
const sensoren = vonAlt().filter((e) => e.entity_id.startsWith("sensor.") && !e.disabled_by);
const umbenannt = sensoren[0].entity_id, versteckt = sensoren[1].entity_id;
const vomNutzerAus = (vonAlt().find((e) => e.entity_id.startsWith("button.") && !e.disabled_by) || sensoren[2]).entity_id;
await ha.callWS({ type: "config/entity_registry/update", entity_id: umbenannt, name: "Mein Name", icon: "mdi:test-tube", area_id: raum, ...(label ? { labels: [label] } : {}) });
await ha.callWS({ type: "config/entity_registry/update", entity_id: versteckt, hidden_by: "user" });
await ha.callWS({ type: "config/entity_registry/update", entity_id: vomNutzerAus, disabled_by: "user" });
const geraetAlt = (await geraete()).find((d) => d.identifiers.some((i) => i[0] === ALT && i[1] === alt.entry_id));
check("alte Fassung hat ein Gerät", !!geraetAlt);
await ha.callWS({ type: "config/device_registry/update", device_id: geraetAlt.id, area_id: raum, name_by_user: "Mein Akku-Manager" });
await sleep(35000);  // „vom Nutzer aus“ → HA lädt den Eintrag nach 30 s neu
await warteAuf(ALT, "loaded");
reg = await register();
const vorher = Object.fromEntries(vonAlt().map((e) => [e.entity_id, e]));
const ids = Object.keys(vorher).sort();
const schluessel = Object.fromEntries(ids.map((i) => [i, vorher[i].unique_id.slice(alt.entry_id.length + 1)]));
check("alte Fassung hat Entitäten, Anpassungen gesetzt", ids.length >= 14 && vorher[umbenannt].name === "Mein Name" && vorher[versteckt].hidden_by === "user" && vorher[vomNutzerAus].disabled_by === "user", `${ids.length}`);
const zVorher = await zustaende();
const kennzahl = ids.find((i) => i === "sensor.akku_tiefste_zellspannung") || sensoren.find((e) => !isNaN(parseFloat(zVorher[e.entity_id]))).entity_id;
messung.push(`alte Fassung: ${ids.length} Entitäten, Kennzahl ${kennzahl} = ${zVorher[kennzahl]}, Gerät „${geraetAlt.name}“`);
const t0 = new Date().toISOString();
await sleep(2000);
// Optionen des alten Eintrags: über das Formular „Allgemein“ nicht vollständig sichtbar – darum aus .storage
const optionen = (id) => { const e = ((speicher("core.config_entries") || {}).data || { entries: [] }).entries.find((x) => x.entry_id === id); return e ? e.options : null; };
await sleep(3000);
const OPTIONEN_ALT = optionen(alt.entry_id);
check("Einstellungen der alten Fassung gelesen (mit den Änderungen)", !!OPTIONEN_ALT && OPTIONEN_ALT.akku_port === 8081 && (!nummer || OPTIONEN_ALT.abfrage_s === 30), J(OPTIONEN_ALT && [OPTIONEN_ALT.abfrage_s, Object.keys(OPTIONEN_ALT).length]));
const BMS_H = Number(OPTIONEN_ALT.bmslog_h ?? 3);
if (VORHER_AUS) { await sperren(alt.entry_id, true); await sleep(3000); }
const archivVorher = abbild(ARCHIV);

// 4) neue Fassung hinzufügen: Dialog „Umstieg“
f = await flow(NEU);
check("Dialog fragt „Umstieg von Fronius Battery Manager“ mit Zahl der Entitäten", f.type === "form" && f.step_id === "umzug2" && f.description_placeholders && f.description_placeholders.anzahl === String(ids.length) && f.description_placeholders.alt === "Fronius Battery Manager",
  `${f.type} ${f.step_id || f.reason || ""} ${J(f.description_placeholders || {})}`);
const storesAlt = Object.fromEntries(STORES.map((n) => [n, (speicher(`${ALT}.${n}`) || {}).data]));
r = await step(f.flow_id, {});
check("eingerichtet", r.type === "create_entry", r.type + " " + (r.reason || ""));
check("alte Fassung ausgeschaltet (vom Nutzer), nicht gelöscht", (await eintraege(ALT)).length === 1 && (await eintraege(ALT))[0].disabled_by === "user", J((await eintraege(ALT)).map((e) => [e.state, e.disabled_by])));
check("neue Fassung läuft", await warteAuf(NEU, "loaded"));
await sleep(5000);
const neu = (await eintraege(NEU))[0];
const storesAltDanach = Object.fromEntries(STORES.map((n) => [n, (speicher(`${ALT}.${n}`) || {}).data]));
messung.push(`Speicher der alten Fassung zwischen Dialog und Umstieg ${J(storesAlt) === J(storesAltDanach) ? "unverändert" : "geändert: " + STORES.filter((n) => J(storesAlt[n]) !== J(storesAltDanach[n])).join(", ")}`);

async function pruefen(name, mitAlt) {
  const reg = await register(), z = await zustaende(), devs = await geraete();
  const meine = ids.map((i) => reg.find((e) => e.entity_id === i));
  check(`${name}: alle ${ids.length} IDs noch da`, meine.every(Boolean), ids.filter((i, k) => !meine[k]).join(", "));
  check(`${name}: gehören jetzt der neuen Fassung (Plattform, Eintrag, unique_id)`, meine.every((e) => e && e.platform === NEU && e.config_entry_id === neu.entry_id && e.unique_id === `${neu.entry_id}_${schluessel[e.entity_id]}`),
    J(meine.filter((e) => e && (e.platform !== NEU || e.unique_id !== `${neu.entry_id}_${schluessel[e.entity_id]}`)).map((e) => [e.entity_id, e.platform, e.unique_id])));
  const feld = (e, k) => J(e[k] ?? null), FELDER = ["name", "icon", "area_id", "hidden_by", "labels", "device_class", "entity_category"];
  const anders = meine.filter(Boolean).flatMap((e) => FELDER.filter((k) => feld(e, k) !== feld(vorher[e.entity_id], k)).map((k) => `${e.entity_id}.${k}: ${feld(vorher[e.entity_id], k)} → ${feld(e, k)}`));
  check(`${name}: Anpassungen der Entitäten gleich (Name, Symbol, Raum, Label, versteckt)`, !anders.length, anders.slice(0, 4).join("; "));
  const aus = meine.filter((e) => e && e.disabled_by).map((e) => [e.entity_id, e.disabled_by]);
  const sollAus = ids.filter((i) => vorher[i].disabled_by).map((i) => [i, vorher[i].disabled_by]);
  check(`${name}: ausgeschaltet genau wie vorher (vom Nutzer, ab Werk)`, J(aus) === J(sollAus), J(aus));
  const dev = devs.find((d) => d.id === geraetAlt.id);
  check(`${name}: dasselbe Gerät (ID), jetzt an der neuen Fassung`, !!dev && J(eintraegeVon(dev)) === J([neu.entry_id]) && dev.identifiers.some((i) => i[0] === NEU && i[1] === neu.entry_id) && !dev.identifiers.some((i) => i[0] === ALT),
    dev ? J([eintraegeVon(dev), dev.identifiers]) : "weg");
  check(`${name}: Gerät behält Raum und Namen, heißt ab Werk „BYD HVS/HVM Manager“, eingeschaltet`, !!dev && dev.area_id === raum && dev.name_by_user === "Mein Akku-Manager" && dev.name === "BYD HVS/HVM Manager" && !dev.disabled_by,
    dev ? J([dev.area_id, dev.name_by_user, dev.name, dev.disabled_by]) : "weg");
  check(`${name}: Entitäten am selben Gerät`, meine.every((e) => !e || e.device_id === vorher[e.entity_id].device_id), J(meine.filter((e) => e && e.device_id !== vorher[e.entity_id].device_id).map((e) => e.entity_id)));
  check(`${name}: nur ein Gerät der neuen Fassung`, devs.filter((d) => d.identifiers.some((i) => i[0] === NEU)).length === 1);
  check(`${name}: keine ID mit „_2“ der neuen Fassung`, !reg.some((e) => e.platform === NEU && /_2$/.test(e.entity_id)), reg.filter((e) => e.platform === NEU && /_2$/.test(e.entity_id)).map((e) => e.entity_id).join(", "));
  // was vorher einen Wert hatte, hat wieder einen (der Knopf „Tageslogs von heute“ ist ohne Ordner immer „nicht verfügbar“)
  const ohne = (i) => vorher[i].disabled_by || [undefined, "unavailable"].includes(zVorher[i]);
  check(`${name}: Werte da (alle, die vorher einen hatten)`, ids.filter((i) => !ohne(i)).every((i) => z[i] !== undefined && z[i] !== "unavailable"), J(ids.filter((i) => !ohne(i) && (z[i] === undefined || z[i] === "unavailable"))));
  check(`${name}: Einstellungen genau wie bei der alten Fassung`, S(optionen(neu.entry_id)) === S(OPTIONEN_ALT), `${Object.keys(optionen(neu.entry_id) || {}).length}/${Object.keys(OPTIONEN_ALT).length}`);
  const lz = z[ids.find((i) => /bms_log_zuletzt/.test(i))], nx = z[ids.find((i) => /bms_log_nachster/.test(i))];
  check(`${name}: BMS-Log zuletzt wie bei der alten Fassung, nächstes Lesen ${BMS_H} h danach`, Date.parse(lz) === zuletzt.getTime() && Date.parse(nx) === zuletzt.getTime() + BMS_H * 3600e3, `${lz} / ${nx}`);
  check(`${name}: Tagesarchiv-Ordner unverändert`, J(abbild(ARCHIV)) === J(archivVorher));
  if (mitAlt !== undefined) check(`${name}: alter Eintrag ${mitAlt ? "bleibt, ausgeschaltet" : "weg"}`, mitAlt ? (await eintraege(ALT)).length === 1 && (await eintraege(ALT))[0].disabled_by === "user" : !(await eintraege(ALT)).length);
}
await pruefen("Umstieg", true);
{
  const d = (speicher("core.config_entries").data.entries.find((x) => x.entry_id === neu.entry_id) || {}).data || {};
  check("Umstieg: Marken im neuen Eintrag (von, Quelle 2.0, Ergebnis)", d.umzug_von === alt.entry_id && d.umzug_quelle === "2.0" && d.umzug_erledigt && d.umzug_erledigt.entitaeten === ids.length && d.umzug_erledigt.geraet === "umgehängt", J(d));
  for (const n of STORES) {
    const neuS = (speicher(`${NEU}.${n}`) || {}).data;
    check(`Umstieg: Speicher „${n}“ übernommen`, J(neuS) === J(storesAltDanach[n]) || (n === "modul_soc" && neuS && neuS.letzter_lauf === storesAltDanach[n].letzter_lauf && neuS.takt_seit === storesAltDanach[n].takt_seit),
      `${J(neuS).slice(0, 90)} / ${J(storesAltDanach[n]).slice(0, 90)}`);
  }
  const az = (speicher(`${NEU}.archiv`) || {}).data || {};
  check("Umstieg: Tagesarchiv-Zustand (letzter Lauf heute 00:25)", az.last === archivZuletzt && az.ok === true, J(az));
  const verlauf = await ha.callWS({ type: "history/history_during_period", start_time: new Date(Date.parse(t0) - 600e3).toISOString().replace(/\.\d+Z$/, "Z"), entity_ids: [kennzahl], minimal_response: true, no_attributes: true });
  const zeilen = verlauf[kennzahl] || [];
  const zeit = (x) => (x.lu !== undefined ? x.lu * 1000 : Date.parse(x.last_updated || x.last_changed || ""));
  check("Umstieg: Verlauf reicht über den Umstieg zurück", zeilen.some((x) => zeit(x) < Date.parse(t0)), `${zeilen.length} Zeilen, ${kennzahl}, erste ${zeilen.length ? new Date(zeit(zeilen[0])).toISOString() : "–"}`);
  check("Umstieg: Hinweis „alte Fassung entfernen“ unter Reparaturen", (await hinweise()).includes("alt2_entfernen"), J(await hinweise()));
  check("Umstieg: Karten der neuen Fassung erreichbar", (await fetch(URL0 + "/byd_hvs_manager/frontend/ha-byd-hvs-hvm-logger.js")).ok);
}

// 5) Sperre: alte Fassung wieder an → neue hält an; Reparatur löscht dann nichts
await sperren(alt.entry_id, false);
check("Sperre: neue Fassung hält an, wenn die alte eingeschaltet wird", await warteAuf(NEU, "setup_error", 30), await zustandE(NEU));
check("Sperre: alte Fassung läuft wieder", await warteAuf(ALT, "loaded", 30), await zustandE(ALT));
await sleep(4000);
{
  const zwei = (await register()).filter((e) => e.config_entry_id === alt.entry_id);
  messung.push(`alte Fassung wieder an: ${zwei.length} neue Entitäten, z. B. ${zwei.slice(0, 3).map((e) => e.entity_id).join(", ") || "–"}`);
  const fx = await ha.api("/api/repairs/issues/fix", { handler: NEU, issue_id: "alt2_entfernen" });
  const fr = fx.flow_id ? await ha.api(`/api/repairs/issues/fix/${fx.flow_id}`, {}) : fx;
  check("Sperre: Reparatur bricht ab, solange die alte läuft (nichts gelöscht)", fr.type === "abort" && fr.reason === "alt2_laeuft" && (await eintraege(ALT)).length === 1 && fs.existsSync(ORDNER_ALT), `${fr.type} ${fr.reason || ""}`);
}
await sperren(alt.entry_id, true);
await sleep(3000);
await ha.api(`/api/config/config_entries/entry/${neu.entry_id}/reload`, {});
check("Sperre: alte aus, neue neu geladen → läuft", await warteAuf(NEU, "loaded"));
await sleep(4000);

// 6) Reparatur: alten Eintrag und Ordner entfernen
{
  const fx = await ha.api("/api/repairs/issues/fix", { handler: NEU, issue_id: "alt2_entfernen" });
  check("Reparatur: Dialog nennt Eintrag und Ordner", fx.type === "form" && fx.step_id === "confirm" && fx.description_placeholders && fx.description_placeholders.eintraege === "1" && fx.description_placeholders.ordner === `custom_components/${ALT}`,
    `${fx.type} ${fx.step_id || fx.reason || ""} ${J(fx.description_placeholders || {})}`);
  const fr = await ha.api(`/api/repairs/issues/fix/${fx.flow_id}`, {});
  check("Reparatur: erledigt", fr.type === "create_entry", `${fr.type} ${fr.reason || ""}`);
  await sleep(3000);
  check("Reparatur: alter Eintrag weg", !(await eintraege(ALT)).length);
  check("Reparatur: alter Ordner weg", !fs.existsSync(ORDNER_ALT));
  check("Reparatur: Hinweis weg", !(await hinweise()).includes("alt2_entfernen"), J(await hinweise()));
  check("Reparatur: keine Entitäten der alten Plattform mehr (auch nicht die vom Wieder-Einschalten)", !(await register()).some((e) => e.platform === ALT));
  check("Reparatur: kein Gerät der alten Fassung mehr", !(await geraete()).some((d) => d.identifiers.some((i) => i[0] === ALT)));
}
await pruefen("Nach der Reparatur", false);

// 7) Neustart: alles noch da, Umstieg nicht wiederholt, kein Hinweis
const erledigt = J(speicher("core.config_entries").data.entries.find((x) => x.entry_id === neu.entry_id).data.umzug_erledigt);
await neustart();
check("Neustart: neue Fassung läuft", await warteAuf(NEU, "loaded"));
await sleep(5000);
await pruefen("Nach dem Neustart", false);
check("Neustart: Umstieg nicht wiederholt", J(speicher("core.config_entries").data.entries.find((x) => x.entry_id === neu.entry_id).data.umzug_erledigt) === erledigt);
check("Neustart: kein Hinweis „alte Fassung entfernen“", !(await hinweise()).includes("alt2_entfernen"));
// 8) Karten nach dem Umstieg (nur mit KARTEN=1 und Chrome auf CHROME_PORT, sh dev/chrome.sh start): Die IDs heißen weiter
// …fronius_battery_manager_…, die Plattform ist byd_hvs_manager. Finden die Karten Abfrageintervall und nutzbare Kapazität?
if (process.env.KARTEN === "1") {
  const CPORT = process.env.CHROME_PORT || "9350";
  const reg = await ha.callWS({ type: "config/entity_registry/list" });
  const soll = (tk) => (reg.find((e) => e.platform === NEU && e.translation_key === tk && !e.disabled_by) || {}).entity_id || null;
  const sollPoll = soll("abfrageintervall"), sollKap = soll("nutzbare_kapazitaet");
  const page = await (await fetch(`http://127.0.0.1:${CPORT}/json/new?about:blank`, { method: "PUT" })).json();
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((r) => ws.addEventListener("open", r, { once: true }));
  let nr = 0; const pend = new Map();
  ws.addEventListener("message", (e) => { const m = JSON.parse(e.data); if (m.id && pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); } });
  const send = (method, params = {}) => new Promise((res) => { const i = ++nr; pend.set(i, res); ws.send(J({ id: i, method, params })); });
  const ev = async (expr) => { const r = await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true }); if (r.result.exceptionDetails) throw new Error(r.result.exceptionDetails.text); return r.result.result.value; };
  const bis = async (expr, ms = 60000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { try { const v = await ev(expr); if (v) return v; } catch { /* lädt noch */ } await sleep(300); } return null; };
  await send("Page.enable"); await send("Runtime.enable");
  const rt = JSON.parse(fs.readFileSync(path.join(dir, "testzugang.json"))).refresh_token;
  await send("Page.addScriptToEvaluateOnNewDocument", { source: `try { localStorage.setItem("hassTokens", ${J(J({ access_token: "", token_type: "Bearer", expires_in: 1800, expires: 0, hassUrl: URL0, clientId: URL0 + "/", refresh_token: rt }))}); } catch (e) {}` });
  await send("Page.navigate", { url: `${URL0}/config/integrations` });
  const bereit = await bis(`(() => { const h = document.querySelector("home-assistant"); return !!(h && h.hass && h.hass.entities && Object.keys(h.hass.entities).length && customElements.get("akku-zellen-card") && customElements.get("akku-bilanz-card")); })()`);
  check("Karten: im Browser geladen", !!bereit);
  const r = bereit ? await ev(`(() => {
    const h = document.querySelector("home-assistant").hass;
    const z = document.createElement("akku-zellen-card"); z._hass = h;
    const b = document.createElement("akku-bilanz-card"); b._hass = h;
    const d = b._lgDom(), E = Object.values(h.entities).find((e) => e.platform === d && e.translation_key === "nutzbare_kapazitaet");
    return { poll: z._pollEnt(), pollWert: z._pollCur(), dZ: z._lgDom(), dB: d, kap: E ? E.entity_id : null, kapZustand: E && h.states[E.entity_id] ? h.states[E.entity_id].state : null };
  })()`) : {};
  messung.push(`Karten nach dem Umstieg: ${J(r)}`);
  check("Karten: Begleit-Integration erkannt (Zellen, Bilanz)", r.dZ === NEU && r.dB === NEU, `${r.dZ} / ${r.dB}`);
  check("Karten: Abfrageintervall gefunden (alte ID)", !!sollPoll && r.poll === sollPoll && sollPoll.includes(ALT), `${r.poll} soll ${sollPoll}`);
  check("Karten: Abfrageintervall-Wert = vor dem Umstieg geändert (30)", r.pollWert === 30, String(r.pollWert));
  check("Karten: nutzbare Kapazität gefunden (alte ID)", !!sollKap && r.kap === sollKap && sollKap.includes(ALT), `${r.kap} soll ${sollKap}`);
  ws.close();
}

const fehler = execFileSync("docker", ["logs", CONTAINER], { encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] }).split("\n").filter((z) => /ERROR|Traceback/.test(z) && /byd_hvs_manager|fronius_battery_manager/.test(z));
messung.push(`Fehler im Log (beide Namen): ${fehler.length}${fehler.length ? " – " + fehler.slice(-2).join(" | ").slice(0, 300) : ""}`);

ha.close();
console.log("\nGemessen:\n" + messung.map((m) => "  · " + m).join("\n"));
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
