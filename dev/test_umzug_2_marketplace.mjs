// Umstieg vom alten Namen mit dem in HA eingebauten Marketplace (Z-067), ohne Download.
//   OHNE_EINRICHTEN=1 ALT_MODUS= MIT_2ALT=v2.0.0b10 NEU_SPAETER=1 OHNE_GITHUB=1 WEG=B sh dev/wegwerf_ha.sh <Ordner> start
//   WEG=B node dev/test_umzug_2_marketplace.mjs <Ordner>
// Ausgangslage wie bei Nutzern, die 2.0 bis b10 über den Marketplace als eigenes Repository geholt haben: Ordner
// custom_components/fronius_battery_manager (aus dem Tag) und der Marketplace-Speicher „installiert, Domain
// fronius_battery_manager“. GitHub ist im Container gesperrt: Herunterladen und Update gehen hier nicht, dafür gilt der
// Code des Marketplace (Abschnitt in der Ausgabe). Die neue Fassung legt der Test als Kopie hin – so wie von Hand oder
// wie sie der Marketplace hinlegen würde (dieselben Dateien).
// WEG=A: wie die Meldung sagt – alten Eintrag löschen, deinstallieren, Neustart, neue Fassung, Neustart, neu einrichten.
// WEG=B: neue Fassung von Hand dazu, Umstieg, Reparatur, dann im Marketplace deinstallieren.
// WEG=C: wie B, aber statt Deinstallieren nur Neustart (der Marketplace vergisst eine Installation ohne Ordner).
// NEU_QUELLE=<Ordner>: neue Fassung von dort (z. B. aus `git archive v2.0.0b12`), sonst KOMPONENTE.
// MP_COMMIT=1: b10 über einen Commit installiert (wer `main` folgt: installed_commit, keine Version).
// STATISTIK=1: Langzeit-Statistik prüfen (wartet auf die 5-Minuten-Statistik vor und nach dem Umstieg, ~10 min länger).
// Nur Testdaten (Adresse aus TEST-NET-1).
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import crypto from "node:crypto";
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CONTAINER = process.env.HA_CONTAINER || "zwei-null-ha";
const NEU = "byd_hvs_manager", ALT = "fronius_battery_manager", WEG = process.env.WEG || "B";
const REPO = "jdeixi/ha-byd-hvs-hvm-manager", RID = "1489876124";
const dir = process.argv[2], KOMP = process.env.NEU_QUELLE || process.env.KOMPONENTE;
const MP_COMMIT = process.env.MP_COMMIT === "1", STATISTIK = process.env.STATISTIK === "1";
if (!dir || !KOMP) { console.error("Ordner oder KOMPONENTE fehlt"); process.exit(2); }
let ok = 0, fail = 0;
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} ${name}${info !== "" ? `  (${info})` : ""}`); return cond; };
const befund = [];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const J = (x) => JSON.stringify(x);

let ha;
async function verbinden() {
  for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 180) process.exit(2); await sleep(1000); }
  ha = await haTest(dir);
  for (let i = 0; i < 120; i++) { if ((await ha.callWS({ type: "get_config" })).state === "RUNNING") break; await sleep(1000); }
  await sleep(4000);
}
async function neustart() { ha.close(); execFileSync("docker", ["restart", CONTAINER]); await verbinden(); }
const flow = (handler) => ha.api("/api/config/config_entries/flow", { handler, show_advanced_options: false });
const step = (id, data) => ha.api(`/api/config/config_entries/flow/${id}`, data);
const eintraege = (domain) => ha.callWS({ type: "config_entries/get", domain });
const zustandE = async (domain) => (await eintraege(domain)).map((e) => e.state).join(",");
const warteAuf = async (domain, soll, s = 40) => { for (let i = 0; i < s; i++) { if ((await zustandE(domain)) === soll) return true; await sleep(1000); } return false; };
const register = () => ha.callWS({ type: "config/entity_registry/list" });
const geraete = () => ha.callWS({ type: "config/device_registry/list" });
const zustaende = async () => Object.fromEntries((await ha.callWS({ type: "get_states" })).map((s) => [s.entity_id, s.state]));
const speicher = (name) => { const q = path.join(dir, ".storage", name); return fs.existsSync(q) ? JSON.parse(fs.readFileSync(q, "utf8")) : null; };
const schreiben = (name, data) => fs.writeFileSync(path.join(dir, ".storage", name), J({ version: 1, minor_version: 1, key: name, data }));
// Ohne die gepackten Karten (Z-090): die legt 2.0 beim Start selbst an, je nach Zeitpunkt vor oder nach dem Abbild
const abbild = (d) => { const out = {}; const lauf = (x) => { if (!fs.existsSync(x)) return; for (const n of fs.readdirSync(x)) { if (n === "__pycache__" || n.endsWith(".js.gz") || n.startsWith(".packen-")) continue; const q = path.join(x, n); if (fs.statSync(q).isDirectory()) lauf(q); else out[path.relative(d, q)] = crypto.createHash("sha1").update(fs.readFileSync(q)).digest("hex"); } }; lauf(d); return out; };
const optionen = (id) => { const e = ((speicher("core.config_entries") || {}).data || { entries: [] }).entries.find((x) => x.entry_id === id); return e ? e.options : null; };
const ORDNER_ALT = path.join(dir, "custom_components", ALT), ORDNER_NEU = path.join(dir, "custom_components", NEU);
const ARCHIV = path.join(dir, "byd_hvs_logger", "archiv");
const mp = async (type, data = {}) => { try { return { ok: true, r: await ha.callWS({ type, ...data }) }; } catch (e) { return { ok: false, code: e.code, msg: e.message }; } };
const repo = async () => ((await mp("marketplace/repositories/list")).r || []).find((x) => String(x.id) === RID);
const mpHinweise = async () => ((await ha.callWS({ type: "repairs/list_issues" })).issues || []).filter((i) => i.domain === "marketplace").map((i) => i.issue_id);
const log = () => execFileSync("sh", ["-c", `docker logs ${CONTAINER} 2>&1`], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
const neuHinlegen = () => fs.cpSync(KOMP, ORDNER_NEU, { recursive: true, filter: (q) => !q.includes("__pycache__") });

await verbinden();
check(`Weg ${WEG}: alte Fassung liegt im Ordner, neue nicht`, fs.existsSync(path.join(ORDNER_ALT, "manifest.json")) && !fs.existsSync(ORDNER_NEU));
let gesperrt = true;
try { execFileSync("docker", ["exec", CONTAINER, "python3", "-c", "import socket; socket.create_connection(('api.github.com', 443), 3)"], { stdio: "ignore" }); gesperrt = false; } catch { /* gesperrt */ }
check("GitHub im Container gesperrt (nichts wird heruntergeladen)", gesperrt);
if (!gesperrt) process.exit(1);
check("Marketplace eingerichtet", (await eintraege("marketplace")).some((e) => e.state === "loaded"), await zustandE("marketplace"));

// 1) Marketplace-Speicher wie nach „b10 über den Marketplace installiert“ (eigenes Repository)
ha.close();
execFileSync("docker", ["stop", CONTAINER]);
const jetztS = Math.floor(Date.now() / 1000);
schreiben("marketplace.common", { archived_repositories: [], renamed_repositories: {}, ignored_repositories: [], custom_repositories: [RID] });
schreiben("marketplace.repositories", { [RID]: {
  full_name: REPO, category: "integration", domain: ALT, installed: true, installed_commit: "b603306",
  ...(MP_COMMIT ? { last_commit: "b603306" } : { version_installed: "v2.0.0b10", releases: true, show_beta: true, last_version: "v2.0.0b10" }),
  config_flow: true, manifest_name: "Fronius Battery Manager", default_branch: "main",
  last_fetched: jetztS, repository_manifest: { name: "Fronius Battery Manager", homeassistant: "2024.11.0" } } });
execFileSync("docker", ["start", CONTAINER]);
await verbinden();
let rp = await repo();
check(`Marketplace: Repository als installiert${MP_COMMIT ? " (über Commit b603306)" : ""}, Domain fronius_battery_manager, eigenes Repository`,
  !!rp && rp.installed && rp.domain === ALT && rp.custom && rp.local_path.endsWith(`custom_components/${ALT}`) && (!MP_COMMIT || /b603306/.test(String(rp.installed_version))),
  rp ? J([rp.installed, rp.domain, rp.custom, rp.installed_version, rp.local_path.split("/").slice(-2).join("/")]) : "fehlt");
befund.push(`Neue Fassung aus ${process.env.NEU_QUELLE ? process.env.NEU_QUELLE.split("/").slice(-3).join("/") : "dem Arbeitsstand"}, Fronius ${process.env.OHNE_FM ? "nicht da" : "Nachbau da"}`);
const tStat = new Date(Date.now() - 3600e3).toISOString();

// 2) alte Fassung einrichten, mit Daten
if (!(await eintraege("byd_hvs")).length) await flow("byd_hvs");
await sleep(3000);
const zuletzt = new Date(Math.floor(Date.now() / 1000) * 1000 - 3600e3);
schreiben(`${ALT}.bmslog`, { last: zuletzt.toISOString() });
fs.mkdirSync(ARCHIV, { recursive: true });
fs.writeFileSync(path.join(ARCHIV, "20260102.json"), J({ day: "2026-01-02", test: true }));
const OPT = { abfrage_s: 45, bmslog_h: 3, akku_adresse: "192.0.2.10", akku_port: 8081 };
let f = await flow(ALT), r = await step(f.flow_id, OPT);
check("alte Fassung eingerichtet und läuft", r.type === "create_entry" && await warteAuf(ALT, "loaded"), r.type);
await sleep(6000);
const alt = (await eintraege(ALT))[0];
let reg = await register();
const vonAlt = reg.filter((e) => e.config_entry_id === alt.entry_id);
const sensoren = vonAlt.filter((e) => e.entity_id.startsWith("sensor.") && !e.disabled_by);
const umbenannt = sensoren[0].entity_id;
await ha.callWS({ type: "config/entity_registry/update", entity_id: umbenannt, name: "Mein Name" });
const raum = (await ha.callWS({ type: "config/area_registry/create", name: "Testraum" })).area_id;
const geraetAlt = (await geraete()).find((d) => d.identifiers.some((i) => i[0] === ALT));
await ha.callWS({ type: "config/device_registry/update", device_id: geraetAlt.id, area_id: raum });
await sleep(3000);
const idsAlt = vonAlt.map((e) => e.entity_id).sort();
const OPTIONEN_ALT = optionen(alt.entry_id);
const zVorher = await zustaende();
const kennzahl = idsAlt.find((i) => i === "sensor.akku_tiefste_zellspannung") || sensoren.find((e) => !isNaN(parseFloat(zVorher[e.entity_id]))).entity_id;
const archivVorher = J(abbild(ARCHIV));
const t0 = new Date(Date.now() - 600e3).toISOString();
befund.push(`alte Fassung: ${idsAlt.length} Entitäten, Gerät mit Raum, Kennzahl ${kennzahl}`);
// Langzeit-Statistik: HA rechnet alle 5 Minuten; erst eine Zeile der alten Fassung abwarten
const statIds = async () => (await ha.callWS({ type: "recorder/list_statistic_ids" })).map((x) => x.statistic_id);
const statZeilen = async (id) => ((await ha.callWS({ type: "recorder/statistics_during_period", start_time: tStat, statistic_ids: [id], period: "5minute", types: ["mean"] }))[id] || []);
let statId = null, alteStat = [], tUmstieg = Date.now();
if (STATISTIK) {
  for (let i = 0; i < 80 && !statId; i++) {
    const da = await statIds();
    const kand = [kennzahl, ...idsAlt].filter((x) => da.includes(x));
    for (const k of kand) { if ((await statZeilen(k)).length) { statId = k; break; } }
    if (!statId) await sleep(6000);
  }
  alteStat = (await statIds()).filter((x) => idsAlt.includes(x));
  check("Statistik: alte Fassung hat 5-Minuten-Statistik", !!statId, `${statId} · ${alteStat.length} Statistik-IDs der alten Fassung`);
}

// 3) Deinstallieren mit Eintrag: verweigert, auch ausgeschaltet
let u = await mp("marketplace/repository/uninstall", { repository: RID });
check("Deinstallieren mit altem Eintrag: verweigert (repository_in_use), nichts gelöscht", !u.ok && u.code === "repository_in_use" && fs.existsSync(ORDNER_ALT), J(u));
await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: "user" });
await sleep(3000);
u = await mp("marketplace/repository/uninstall", { repository: RID });
check("… auch mit ausgeschaltetem Eintrag verweigert", !u.ok && u.code === "repository_in_use" && fs.existsSync(ORDNER_ALT), J(u));
await ha.callWS({ type: "config_entries/disable", entry_id: alt.entry_id, disabled_by: null });
check("alte Fassung wieder an", await warteAuf(ALT, "loaded"));

async function stand(name) {
  const z = await zustaende(), rg = await register(), devs = await geraete();
  const neu = (await eintraege(NEU))[0];
  const meine = rg.filter((e) => neu && e.config_entry_id === neu.entry_id);
  const gleich = idsAlt.filter((i) => meine.some((e) => e.entity_id === i));
  const dev = devs.find((d) => d.identifiers.some((i) => i[0] === NEU));
  const opt = neu ? optionen(neu.entry_id) : null;
  const optGleich = !!opt && ["abfrage_s", "bmslog_h", "akku_adresse", "akku_port"].every((k) => J(opt[k]) === J(OPTIONEN_ALT[k]));
  const lz = z[meine.map((e) => e.entity_id).find((i) => /bms_log_zuletzt/.test(i))];
  const hist = await ha.callWS({ type: "history/history_during_period", start_time: t0, entity_ids: [kennzahl], minimal_response: true, no_attributes: true });
  const zeilen = (hist[kennzahl] || []).length;
  befund.push(`${name}: neue Fassung ${neu ? neu.state : "–"}; Entitäts-IDs gleich ${gleich.length}/${idsAlt.length}` +
    `${gleich.length < idsAlt.length ? ` (anders z. B. ${idsAlt.filter((i) => !gleich.includes(i)).slice(0, 2).join(", ")})` : ""}; ` +
    `„Mein Name“ ${(meine.find((e) => e.entity_id === umbenannt) || {}).name === "Mein Name" ? "da" : "weg"}; Gerät ${dev ? (dev.id === geraetAlt.id ? "dasselbe" : "neu") : "–"}` +
    `${dev ? `, Raum ${dev.area_id === raum ? "da" : "weg"}` : ""}; Einstellungen ${optGleich ? "gleich" : "Werkseinstellung/anders"}; ` +
    `BMS-Log zuletzt ${lz && Date.parse(lz) === zuletzt.getTime() ? "übernommen" : `nicht übernommen (${lz})`}; ` +
    `Verlauf ${kennzahl}: ${zeilen} Zeilen seit vor dem Umstieg; Tagesarchiv-Ordner ${J(abbild(ARCHIV)) === archivVorher ? "unverändert" : "geändert"}`);
  return { neu, meine, gleich, dev, optGleich };
}

if (WEG === "A") {
  // 4A) wie die Meldung: Eintrag löschen → deinstallieren → Neustart → neue Fassung → Neustart → neu einrichten
  const del = await ha.fetchWithAuth(`/api/config/config_entries/entry/${alt.entry_id}`, { method: "DELETE" });
  check("A: alter Eintrag gelöscht", del.ok && !(await eintraege(ALT)).length, String(del.status));
  u = await mp("marketplace/repository/uninstall", { repository: RID });
  rp = await repo();
  check("A: Deinstallieren klappt, alter Ordner weg", u.ok && !fs.existsSync(ORDNER_ALT) && rp && !rp.installed, J([u, rp && rp.installed]));
  befund.push(`A: Marketplace-Hinweise nach dem Deinstallieren: ${J(await mpHinweise())}`);
  await neustart();
  const reste = fs.readdirSync(path.join(dir, ".storage")).filter((n) => n.startsWith(`${ALT}.`));
  const er = speicher("core.entity_registry").data, dr = speicher("core.device_registry").data;
  const geloescht = (er.deleted_entities || []).filter((e) => e.platform === ALT);
  befund.push(`A: nach Löschen + Deinstallieren + Neustart liegen noch: .storage ${J(reste)}, byd_hvs_logger/archiv ${J(abbild(ARCHIV)) === archivVorher ? "unverändert" : "geändert"}, ` +
    `${geloescht.length} gelöschte Entitäten im Register (mit alten IDs), ${(dr.deleted_devices || []).filter((d) => d.identifiers.some((i) => i[0] === ALT)).length} gelöschtes Gerät`);
  neuHinlegen();  // = „Herunterladen“ im Marketplace (dieselben Dateien)
  await neustart();
  f = await flow(NEU);
  befund.push(`A: Einrichten der neuen Fassung beginnt mit Schritt „${f.step_id || f.type}“ (Umstieg-Dialog: ${f.step_id === "umzug2" ? "ja" : "nein"})`);
  r = f.step_id === "user" ? await step(f.flow_id, OPT) : f;
  check("A: neue Fassung eingerichtet (mit denselben Angaben)", r.type === "create_entry" && await warteAuf(NEU, "loaded"), `${r.type} ${r.step_id || r.reason || ""}`);
  await sleep(8000);
  await stand("A nach Neu-Einrichten");
} else {
  // 4B/C) neue Fassung von Hand dazu → Neustart → hinzufügen → Umstieg → Reparatur
  tUmstieg = Date.now();
  neuHinlegen();
  await neustart();
  f = await flow(NEU);
  check("B: Dialog „Umstieg“ erscheint", f.type === "form" && f.step_id === "umzug2", `${f.type} ${f.step_id || f.reason || ""}`);
  befund.push(`Dialog: Schritt ${f.step_id}, Platzhalter ${J(f.description_placeholders || {})}`);
  r = await step(f.flow_id, {});
  check("B: Umstieg erledigt, alte aus, neue läuft", r.type === "create_entry" && await warteAuf(NEU, "loaded") && (await eintraege(ALT))[0].disabled_by === "user", r.type);
  await sleep(5000);
  rp = await repo();
  check("B: Marketplace hält das Repository noch für installiert (alte Domain)", !!rp && rp.installed && rp.domain === ALT, rp ? J([rp.installed, rp.domain]) : "fehlt");
  const fx = await ha.api("/api/repairs/issues/fix", { handler: NEU, issue_id: "alt2_entfernen" });
  const fr = fx.flow_id ? await ha.api(`/api/repairs/issues/fix/${fx.flow_id}`, {}) : fx;
  check("B: Reparatur entfernt alten Eintrag und alten Ordner", fr.type === "create_entry" && !(await eintraege(ALT)).length && !fs.existsSync(ORDNER_ALT), `${fr.type} ${fr.reason || ""}`);
  await sleep(3000);
  const neuVorher = J(abbild(ORDNER_NEU));
  if (WEG === "B") {
    u = await mp("marketplace/repository/uninstall", { repository: RID });
    rp = await repo();
    check("B: Deinstallieren im Marketplace klappt jetzt", u.ok && rp && !rp.installed, J([u, rp && rp.installed]));
    befund.push(`B: Marketplace-Hinweise nach dem Deinstallieren: ${J(await mpHinweise())}`);
    check("B: Deinstallieren lässt den neuen Ordner unverändert", J(abbild(ORDNER_NEU)) === neuVorher);
    check("B: … und den neuen Eintrag (läuft)", await warteAuf(NEU, "loaded"), await zustandE(NEU));
    await neustart();
  } else {
    await neustart();
    rp = await repo();
    check("C: nach dem Neustart vergisst der Marketplace die Installation (Ordner fehlt)", !!rp && !rp.installed, rp ? J([rp.installed, rp.domain]) : "fehlt");
  }
  check(`${WEG}: neuer Ordner nach dem Neustart unverändert`, J(abbild(ORDNER_NEU)) === neuVorher);
  check(`${WEG}: neue Fassung läuft nach dem Neustart`, await warteAuf(NEU, "loaded"), await zustandE(NEU));
  const tNach = Date.now();
  const s = await stand(`${WEG} nach dem Neustart`);
  if (STATISTIK && statId) {
    let zeilen = [];
    for (let i = 0; i < 80; i++) { zeilen = await statZeilen(statId); if (zeilen.some((z) => z.end > tNach)) break; await sleep(6000); }
    const vor = zeilen.filter((z) => z.end <= tUmstieg).length, nach = zeilen.filter((z) => z.end > tNach).length;
    check(`Statistik: ${statId} läuft unter derselben ID weiter (Zeilen vor dem Umstieg und nach dem Neustart)`, vor > 0 && nach > 0, `${vor} vorher, ${nach} nachher`);
    const jetzt = await statIds();
    check("Statistik: alle Statistik-IDs der alten Fassung noch da", alteStat.every((x) => jetzt.includes(x)), alteStat.filter((x) => !jetzt.includes(x)).join(", "));
    const pruef = await ha.callWS({ type: "recorder/validate_statistics" });
    const probleme = alteStat.filter((x) => (pruef[x] || []).length).map((x) => `${x}: ${J(pruef[x])}`);
    check("Statistik: keine Statistik-Probleme (Einheit, Zustandsklasse)", !probleme.length, probleme.slice(0, 2).join(" | "));
  }
  check(`${WEG}: alle Entitäts-IDs, Gerät, Raum und Einstellungen übernommen`, s.gleich.length === idsAlt.length && s.dev && s.dev.id === geraetAlt.id && s.dev.area_id === raum && s.optGleich,
    `${s.gleich.length}/${idsAlt.length} ${s.dev && s.dev.id === geraetAlt.id} ${s.optGleich}`);
  rp = await repo();
  befund.push(`${WEG}: Marketplace danach: installiert ${rp && rp.installed}, Domain ${rp && rp.domain}, Hinweise ${J(await mpHinweise())}`);
  // Ein Herunterladen wäre jetzt möglich (nicht installiert); offline nicht ausführbar. Was passieren würde, steht im Code.
  const inst = await mp("marketplace/repository/install", { repository: RID });
  befund.push(`${WEG}: Herunterladen offline: ${inst.ok ? "ok?!" : `${inst.code} (erwartet: kein GitHub)`}; neuer Ordner danach ${J(abbild(ORDNER_NEU)) === neuVorher ? "unverändert" : "GEÄNDERT"}`);
}

const fehler = log().split("\n").filter((z) => /ERROR|Traceback/.test(z) && /byd_hvs_manager/.test(z));
befund.push(`Protokoll: ${fehler.length} Fehlerzeilen von byd_hvs_manager${fehler.length ? `: ${fehler.slice(0, 2).join(" | ").slice(0, 300)}` : ""}`);
const mpLog = log().split("\n").filter((z) => /marketplace/i.test(z) && /ERROR|WARNING/.test(z) && !/github|GitHub|catalog|Cannot connect|hacs\.xyz/.test(z));
befund.push(`Marketplace-Meldungen (ohne GitHub-Sperre): ${mpLog.length ? mpLog.slice(0, 3).join(" | ").slice(0, 400) : "–"}`);
ha.close();
console.log("\nBefund:\n- " + befund.join("\n- "));
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
