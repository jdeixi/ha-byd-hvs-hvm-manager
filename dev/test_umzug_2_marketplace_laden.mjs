// Z-067, letzter Schritt von Weg C mit echtem GitHub: im eingebauten Marketplace wieder herunterladen.
// Läuft im selben Ordner nach `WEG=C node dev/test_umzug_2_marketplace.mjs` (dort ohne GitHub); der Container ist jetzt
// MIT GitHub neu gestartet (ohne OHNE_GITHUB, ohne MIT_2ALT, mit NEU_SPAETER=1):
//   SCHRITT=laden  node dev/test_umzug_2_marketplace_laden.mjs <Ordner>   – herunterladen, was angeboten wird, Neustart
//   SCHRITT=update node dev/test_umzug_2_marketplace_laden.mjs <Ordner>   – ein späteres Update über die Update-Entität;
//     VORHER=<Tag> installiert vorher diese Version (z. B. v2.0.0b12), damit es ein Update gibt; sonst muss `main`
//     auf GitHub inzwischen weiter sein als das Installierte.
// Lädt nur das öffentliche Repository des Pakets herunter, anonym (ohne GitHub-Konto). Nur Testdaten.
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import crypto from "node:crypto";
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CONTAINER = process.env.HA_CONTAINER || "zwei-null-ha";
const NEU = "byd_hvs_manager", ALT = "fronius_battery_manager", RID = "1489876124";
const SCHRITT = process.env.SCHRITT || "laden", VORHER = process.env.VORHER || "";
const dir = process.argv[2];
if (!dir) { console.error("Ordner fehlt"); process.exit(2); }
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
const eintraege = (domain) => ha.callWS({ type: "config_entries/get", domain });
const zustandE = async (domain) => (await eintraege(domain)).map((e) => e.state).join(",");
const warteAuf = async (domain, soll, s = 60) => { for (let i = 0; i < s; i++) { if ((await zustandE(domain)) === soll) return true; await sleep(1000); } return false; };
const speicher = (name) => { const q = path.join(dir, ".storage", name); return fs.existsSync(q) ? JSON.parse(fs.readFileSync(q, "utf8")) : null; };
// Ohne die gepackten Karten (Z-090): die legt 2.0 beim Start selbst an, je nach Zeitpunkt vor oder nach dem Abbild
const abbild = (d) => { const out = {}; const lauf = (x) => { if (!fs.existsSync(x)) return; for (const n of fs.readdirSync(x)) { if (n === "__pycache__" || n.endsWith(".js.gz") || n.startsWith(".packen-")) continue; const q = path.join(x, n); if (fs.statSync(q).isDirectory()) lauf(q); else out[path.relative(d, q)] = crypto.createHash("sha1").update(fs.readFileSync(q)).digest("hex"); } }; lauf(d); return out; };
const ORDNER_ALT = path.join(dir, "custom_components", ALT), ORDNER_NEU = path.join(dir, "custom_components", NEU);
const version = () => { try { return JSON.parse(fs.readFileSync(path.join(ORDNER_NEU, "manifest.json"), "utf8")).version; } catch { return "–"; } };
const mp = async (type, data = {}) => { try { return { ok: true, r: await ha.callWS({ type, ...data }) }; } catch (e) { return { ok: false, code: e.code, msg: e.message }; } };
// Die Liste ist mit dem Katalog über 4 MB groß – zu groß für den WebSocket von Node; darum im Container mit Python holen
const LISTE_PY = `import asyncio, aiohttp, os, json
async def main():
    async with aiohttp.ClientSession() as s:
        r = await s.post("http://127.0.0.1:8123/auth/token", data={"grant_type": "refresh_token", "refresh_token": os.environ["RT"], "client_id": os.environ["CID"]})
        tok = (await r.json())["access_token"]
        async with s.ws_connect("http://127.0.0.1:8123/api/websocket", max_msg_size=0) as ws:
            await ws.receive_json(); await ws.send_json({"type": "auth", "access_token": tok}); await ws.receive_json()
            await ws.send_json({"id": 1, "type": "marketplace/repositories/list"})
            res = json.loads((await ws.receive(timeout=120)).data).get("result") or []
            print(json.dumps({"anzahl": len(res), "repo": next((x for x in res if str(x["id"]) == os.environ["RID"]), None)}))
asyncio.run(main())
`;
let katalog = 0;
const repo = async () => {
  const rt = JSON.parse(fs.readFileSync(path.join(dir, "testzugang.json"), "utf8")).refresh_token;
  const out = JSON.parse(execFileSync("docker", ["exec", "-i", "-e", "RT", "-e", "CID", "-e", "RID", CONTAINER, "python3", "-"],
    { input: LISTE_PY, encoding: "utf8", env: { ...process.env, RT: rt, CID: URL0 + "/", RID }, maxBuffer: 16 * 1024 * 1024 }));
  katalog = out.anzahl;
  return out.repo || undefined;
};
const kurz = (rp) => rp ? J({ installiert: rp.installed, domain: rp.domain, name: rp.name, installiert_als: rp.installed_version, angeboten: rp.available_version, status: rp.status, ordner: (rp.local_path || "").split("/").slice(-2).join("/") }) : "fehlt";
const mpHinweise = async () => ((await ha.callWS({ type: "repairs/list_issues" })).issues || []).filter((i) => i.domain === "marketplace").map((i) => i.issue_id);
const log = () => execFileSync("sh", ["-c", `docker logs ${CONTAINER} 2>&1`], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });

// Stand des Eintrags, um vorher/nachher zu vergleichen
async function bild() {
  const e = (await eintraege(NEU))[0];
  const rg = await ha.callWS({ type: "config/entity_registry/list" });
  const meine = rg.filter((x) => e && x.config_entry_id === e.entry_id);
  const dev = (await ha.callWS({ type: "config/device_registry/list" })).find((d) => d.identifiers.some((i) => i[0] === NEU));
  const ce = ((speicher("core.config_entries") || {}).data || { entries: [] }).entries.find((x) => e && x.entry_id === e.entry_id);
  return { entry: e && e.entry_id, zustand: e && e.state, ids: meine.map((x) => x.entity_id).sort(), name: (meine.find((x) => x.name === "Mein Name") || {}).entity_id,
    geraet: dev && dev.id, raum: dev && dev.area_id, optionen: ce ? J(ce.options) : null };
}
async function verlauf(id, seit) {
  const h = await ha.callWS({ type: "history/history_during_period", start_time: seit, entity_ids: [id], minimal_response: true, no_attributes: true });
  return (h[id] || []).length;
}
function vergleich(was, a, b) {
  check(`${was}: derselbe Eintrag, alle ${a.ids.length} Entitäts-IDs, „Mein Name“, Gerät, Raum, Einstellungen`,
    a.entry === b.entry && J(a.ids) === J(b.ids) && a.name === b.name && !!b.name && a.geraet === b.geraet && a.raum === b.raum && !!b.raum && a.optionen === b.optionen,
    `${b.ids.length}/${a.ids.length} IDs, Name ${b.name ? "da" : "weg"}, Gerät ${a.geraet === b.geraet ? "dasselbe" : "anders"}, Raum ${b.raum ? "da" : "weg"}, Einstellungen ${a.optionen === b.optionen ? "gleich" : "anders"}`);
}
const keinDomainChanged = () => !/domain_changed|Domain .* geändert|domain changed/i.test(log());

await verbinden();
let offen = false;
try { execFileSync("docker", ["exec", CONTAINER, "python3", "-c", "import socket; socket.create_connection(('api.github.com', 443), 5)"], { stdio: "ignore" }); offen = true; } catch { /* gesperrt */ }
check("GitHub im Container erreichbar", offen);
if (!offen) process.exit(1);
const info = (await mp("marketplace/info")).r || {};
befund.push(`Marketplace: GitHub-Konto verbunden ${info.github_connected}, Warnung bestätigt ${info.warning_accepted}`);
check("ohne GitHub-Konto (anonym)", info.github_connected === false, J(info.github_connected));
const vorher = await bild();
check("Ausgangslage: neue Fassung läuft, alter Ordner weg", vorher.zustand === "loaded" && !fs.existsSync(ORDNER_ALT) && vorher.ids.length > 0,
  `${vorher.zustand}, ${vorher.ids.length} IDs, Version ${version()}`);
const kennzahl = vorher.ids.find((i) => i === "sensor.akku_tiefste_zellspannung") || vorher.ids.find((i) => i.startsWith("sensor."));
const t0 = new Date(Date.now() - 3 * 3600e3).toISOString();
const verlaufVorher = await verlauf(kennzahl, t0);

if (!info.warning_accepted) {
  // Der Forum-Nutzer hat die Warnung beim Installieren von b10 schon bestätigt; hier fehlt sie nur, weil der Test den Speicher geschrieben hat
  const w = await mp("marketplace/warning/accept");
  befund.push(`Warnung im Test bestätigt (${w.ok ? "ok" : w.code}); der Forum-Nutzer hat sie schon beim Installieren von b10 bestätigt`);
}

async function installieren(was, daten) {
  const vorVersion = version(), vorAbbild = J(abbild(ORDNER_NEU));
  const t = Date.now();
  const r = await mp("marketplace/repository/install", { repository: RID, ...daten });
  befund.push(`${was}: install ${r.ok ? "ok" : `${r.code} ${r.msg}`} in ${Math.round((Date.now() - t) / 1000)} s; Ordner ${J(abbild(ORDNER_NEU)) === vorAbbild ? "unverändert" : "ersetzt"}, Version ${vorVersion} → ${version()}; Hinweise ${J(await mpHinweise())}`);
  return r;
}

if (SCHRITT === "laden") {
  let rp = await repo();
  befund.push(`vor dem Laden, Liste (${katalog} Repositorys im Marketplace): ${kurz(rp)}`);
  // Seite des Repositorys öffnen: holt die Daten frisch von GitHub
  const seite = await mp("marketplace/repository/info", { repository_id: RID });
  const s = seite.r || {};
  befund.push(`Seite: ${seite.ok ? J({ domain: s.domain, name: s.name, installiert: s.installed, angeboten: s.available_version, nach: s.version_or_commit, releases: (s.releases || []).slice(0, 4), beta: s.beta, zweig: s.default_branch, kann: s.can_install }) : `${seite.code} ${seite.msg}`}`);
  check("Seite: Domain jetzt byd_hvs_manager, nicht installiert", seite.ok && s.domain === NEU && s.installed === false, seite.ok ? `${s.domain} ${s.installed}` : seite.code);
  const r = await installieren("Herunterladen (was angeboten wird)", {});
  check("Herunterladen geht ohne GitHub-Konto, ohne domain_changed", r.ok && keinDomainChanged(), r.ok ? "ok" : `${r.code} ${r.msg}`);
  rp = await repo();
  befund.push(`nach dem Laden, vor dem Neustart: ${kurz(rp)}`);
  check("Ordner byd_hvs_manager ist die Fassung von GitHub", rp && rp.installed && version() !== "2.0.0b12", `Version ${version()}`);
  check("kein alter Ordner fronius_battery_manager angelegt", !fs.existsSync(ORDNER_ALT));
  await neustart();
} else {
  if (VORHER) {
    const r = await installieren(`Version ${VORHER} gewählt`, { version: VORHER });
    check(`${VORHER} installiert`, r.ok, r.ok ? version() : `${r.code} ${r.msg}`);
    await neustart();
    check(`${VORHER} läuft nach dem Neustart`, await warteAuf(NEU, "loaded"), await zustandE(NEU));
  }
  const ref = await mp("marketplace/repository/refresh", { repository: RID });
  befund.push(`Aktualisieren der Repository-Daten: ${ref.ok ? "ok" : `${ref.code} ${ref.msg}`}`);
  const rp = await repo();
  const reg = await ha.callWS({ type: "config/entity_registry/list" });
  const upd = reg.find((e) => e.platform === "marketplace" && e.entity_id.startsWith("update.") && e.unique_id === RID) ||
    reg.find((e) => e.platform === "marketplace" && e.entity_id.startsWith("update.") && /byd|fronius|hvs/i.test(e.entity_id));
  const st = upd ? (await ha.callWS({ type: "get_states" })).find((x) => x.entity_id === upd.entity_id) : null;
  befund.push(`Update-Entität: ${upd ? upd.entity_id : "keine"}; ${st ? J({ zustand: st.state, installiert: st.attributes.installed_version, neu: st.attributes.latest_version, titel: st.attributes.title }) : "–"}; Liste: ${kurz(rp)}`);
  check("ein Update wird angeboten", !!st && st.state === "on", st ? st.state : "keine Entität");
  if (st && st.state === "on") {
    const vorVersion = version();
    let fehler = null;
    try { await ha.callWS({ type: "call_service", domain: "update", service: "install", target: { entity_id: upd.entity_id }, service_data: {} }); } catch (e) { fehler = `${e.code} ${e.message}`; }
    await sleep(3000);
    befund.push(`Update installiert: ${fehler || "ok"}; Version ${vorVersion} → ${version()}; Hinweise ${J(await mpHinweise())}`);
    check("Update läuft ohne Meldung, ohne domain_changed", !fehler && keinDomainChanged(), fehler || "");
    await neustart();
    const st2 = (await ha.callWS({ type: "get_states" })).find((x) => x.entity_id === upd.entity_id);
    befund.push(`nach dem Neustart: Update-Entität ${st2 ? J({ zustand: st2.state, installiert: st2.attributes.installed_version, neu: st2.attributes.latest_version }) : "–"}`);
  }
}

// gemeinsam: nach dem Neustart
check("neue Fassung läuft nach dem Neustart", await warteAuf(NEU, "loaded"), await zustandE(NEU));
await sleep(5000);
const nachher = await bild();
vergleich("nach dem Neustart", vorher, nachher);
const verlaufNachher = await verlauf(kennzahl, t0);
check(`Verlauf ${kennzahl} bleibt und läuft weiter`, verlaufNachher >= verlaufVorher && verlaufVorher > 0, `${verlaufVorher} → ${verlaufNachher} Zeilen`);
const rp = await repo();
befund.push(`Marketplace danach: ${kurz(rp)}; Hinweise ${J(await mpHinweise())}`);
check("Marketplace: installiert, Domain byd_hvs_manager, Ordner byd_hvs_manager, neuer Name",
  !!rp && rp.installed && rp.domain === NEU && (rp.local_path || "").endsWith(`custom_components/${NEU}`) && /BYD HVS\/HVM Manager/.test(rp.name || ""), kurz(rp));
check("kein alter Ordner fronius_battery_manager", !fs.existsSync(ORDNER_ALT));
check("keine Meldung domain_changed im Protokoll", keinDomainChanged());
const fehler = log().split("\n").filter((z) => /ERROR|Traceback/.test(z) && /byd_hvs_manager/.test(z));
befund.push(`Protokoll: ${fehler.length} Fehlerzeilen von byd_hvs_manager${fehler.length ? `: ${fehler.slice(0, 2).join(" | ").slice(0, 300)}` : ""}`);
const mpLog = log().split("\n").filter((z) => /marketplace/i.test(z) && /ERROR|WARNING/.test(z));
befund.push(`Marketplace-Meldungen: ${mpLog.length ? mpLog.slice(0, 4).join(" | ").slice(0, 600) : "–"}`);
ha.close();
console.log("\nBefund:\n- " + befund.join("\n- "));
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
