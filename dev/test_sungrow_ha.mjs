// Sungrow nur lesen (Z-072) im Wegwerf-HA gegen den Nachbau dev/nachbau/sungrow_wr (Modbus TCP 127.0.0.1:7502 im
// Container), dazu der Nachbau SMA für den Wechsel.
//   OHNE_FM=1 SMA_WR=1 SUNGROW_WR=1 sh dev/wegwerf_ha.sh <Ordner> start ; node dev/test_sungrow_ha.mjs <Ordner>
// Prüft: Dialog (Sungrow in der Liste, 502/3 → 502/1, SMA bleibt 502/3), Lese-Probe mit Modell SH10RT-V112, laufende
// Werte, alte Firmware ohne 5213, falsche Wortfolge (leer statt Unsinn), EMS-Modus und Mindest-Ladestand, stummes Gerät
// (laufend und bei der Probe) hält 120 s Pause und kommt von selbst zurück, Diagnose ohne Adresse, Wechsel auf Fronius ohne verwaiste Entitäten – und dass nie eine
// Schreib-Anfrage, nie eine Seriennummer und nie eine falsche Funktion ankam. Nur Testdaten.
import fs from "node:fs";
import { execFileSync } from "node:child_process";
import { haTest } from "./ha_test.mjs";

const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200", CONTAINER = process.env.HA_CONTAINER || "zwei-null-ha";
const NEU = "byd_hvs_manager", ADR = "127.0.0.1", PORT = 7502;
const dir = process.argv[2];
if (!dir) { console.error("Ordner des Wegwerf-HA fehlt"); process.exit(2); }
let ok = 0, fail = 0;
const check = (name, cond, info = "") => { cond ? ok++ : fail++; console.log(`${cond ? "✓" : "✗"} ${name}${info !== "" ? `  (${info})` : ""}`); return cond; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const J = (x) => JSON.stringify(x);

for (let i = 0; ; i++) { try { if ((await fetch(URL0 + "/manifest.json")).ok) break; } catch { /* startet noch */ } if (i > 180) process.exit(2); await sleep(1000); }
const ha = await haTest(dir);
for (let i = 0; i < 120; i++) { if ((await ha.callWS({ type: "get_config" })).state === "RUNNING") break; await sleep(1000); }
const eintraege = (domain) => ha.callWS({ type: "config_entries/get", domain });
const dienst = (d, s, data = {}, antwort = false) => ha.callWS({ type: "call_service", domain: d, service: s, service_data: data, ...(antwort ? { return_response: true } : {}) });
const nachbau = async () => (await dienst("sungrow_wr", "zustand", {}, true)).response;
const zustand = async (id) => (await ha.callWS({ type: "get_states" })).find((s) => s.entity_id === id);
const bis = async (f, ms = 20000) => { const t = Date.now(); for (;;) { const v = await f(); if (v || Date.now() - t > ms) return v; await sleep(1000); } };

check("Nachbau Sungrow läuft", (await nachbau()) !== undefined, J(await nachbau()));
if (!(await eintraege("byd_hvs")).length) {
  const f = await ha.api("/api/config/config_entries/flow", { handler: "byd_hvs" });
  check("Nachbau byd_hvs eingerichtet", f.type === "create_entry", f.type);
  await sleep(3000);
}
await dienst("byd_hvs", "nachbau_setzen", { werte: { soc: 55 } });

let e = (await eintraege(NEU))[0];
if (!e) {
  const f = await ha.api("/api/config/config_entries/flow", { handler: NEU });
  const r = await ha.api(`/api/config/config_entries/flow/${f.flow_id}`, { abfrage_s: 0, bmslog_h: "0", akku_port: 8080 });
  check("2.0 eingerichtet", r.type === "create_entry", r.type);
}
e = await bis(async () => { const x = (await eintraege(NEU))[0]; return x && x.state === "loaded" ? x : null; }, 30000);
check("2.0 läuft", !!e);

async function wrDialog(eingabe) {
  const a = await ha.api("/api/config/config_entries/options/flow", { handler: e.entry_id });
  const b = await ha.api(`/api/config/config_entries/options/flow/${a.flow_id}`, { next_step_id: "wechselrichter" });
  if (!eingabe) return b;
  return ha.api(`/api/config/config_entries/options/flow/${b.flow_id}`, eingabe);
}
const vorgaben = (f) => J(f.data_schema.map((k) => [k.name, k.default ?? null]));
const geladen = async () => { await sleep(5000); e = await bis(async () => { const x = (await eintraege(NEU))[0]; return x && x.state === "loaded" ? x : null; }, 30000); };
const leer = await wrDialog();
const arten = ((leer.data_schema.find((k) => k.name === "wr_typ") || {}).selector || {}).select?.options;
check("Dialog: Sungrow in der Liste", J(arten) === J(["fronius", "sma", "kostal", "sungrow"]), J(arten));
let r = await wrDialog({ wr_typ: "sungrow", wr_host: "", wr_port: 502, wr_geraet: 3 });
check("Sungrow ohne Adresse: Fehler", r.type === "form" && (r.errors || {}).wr_host === "wr_host", `${r.type} ${J(r.errors)}`);

// ---- Sungrow mit 502/3 → 502/1; SMA mit 502/3 bleibt 502/3 ----
r = await wrDialog({ wr_typ: "sungrow", wr_host: ADR, wr_port: 502, wr_geraet: 3 });
check("Sungrow mit den SMA-Werten speichern", r.type === "create_entry", r.type);
await geladen();
check("Dialog danach: Sungrow, 502, 1", vorgaben(await wrDialog()) === J([["wr_typ", "sungrow"], ["wr_host", null], ["wr_port", 502], ["wr_geraet", 1]]), vorgaben(await wrDialog()));
r = await wrDialog({ wr_typ: "sma", wr_host: ADR, wr_port: 502, wr_geraet: 3 });
await geladen();
check("SMA mit 502/3 bleibt 502/3", r.type === "create_entry" && vorgaben(await wrDialog()) ===
  J([["wr_typ", "sma"], ["wr_host", null], ["wr_port", 502], ["wr_geraet", 3]]), vorgaben(await wrDialog()));

// ---- Sungrow mit Port des Nachbaus ----
r = await wrDialog({ wr_typ: "sungrow", wr_host: ` ${ADR} `, wr_port: PORT, wr_geraet: 1 });
check("Sungrow mit Port 7502 speichern", r.type === "create_entry", `${r.type} ${J(r.errors || {})}`);
await geladen();
const reg = async () => (await ha.callWS({ type: "config/entity_registry/list" })).filter((x) => x.platform === NEU);
const id = async (schluessel) => ((await reg()).find((x) => x.unique_id === `${e.entry_id}_${schluessel}`) || {}).entity_id;
const probeId = await bis(() => id("sungrow_probe"), 30000);
check("Sensor „Sungrow-Lese-Probe“ angelegt", !!probeId, probeId);
const knopfId = await id("sungrow_probe_knopf");
check("Knopf „Sungrow-Lese-Probe starten“ angelegt", !!knopfId, knopfId);
const wId = {};
for (const k of ["soc", "akku_w", "netz_w", "ac_w"]) wId[k] = await id(`sungrow_${k}`);
check("vier Wert-Sensoren angelegt", Object.values(wId).every(Boolean), J(wId));
let alle = (await reg()).map((x) => x.unique_id);
check("keine SMA-Entitäten mehr", !alle.some((u) => u.includes("_sma_")), J(alle.filter((u) => u.includes("_sma_"))));
const namen = (await ha.callWS({ type: "get_states" })).filter((s) => [probeId, knopfId, ...Object.values(wId)].includes(s.entity_id))
  .map((s) => s.attributes.friendly_name);
check("Namen auf Deutsch", namen.some((n) => /Sungrow-Lese-Probe$/.test(n)) && namen.some((n) => /Sungrow Leistung am Zähler$/.test(n)), J(namen));
let p = await bis(async () => { const s = await zustand(probeId); return s && s.state === "bestanden" ? s : null; }, 60000);
check("Probe: bestanden", !!p, p ? "" : J((await zustand(probeId))?.attributes).slice(0, 300));
check("Probe: Modell SH10RT-V112, Firmware", p && p.attributes.modell === "SH10RT-V112" &&
  p.attributes.firmware === "SAPPHIRE-H_01011.95.12 · WINET-S_V200.00.01", p && J([p.attributes.modell, p.attributes.firmware]));
check("Probe: Werte", p && p.attributes.wert_soc === 57.3 && p.attributes.wert_akku_w === -800 && p.attributes.wert_min_soc === 5 &&
  p.attributes.wert_ems_modus === 0 && p.attributes.wert_spannung_v === 402.1, p && J(p.attributes).slice(0, 400));
check("Probe: keine Hinweise, alles lesbar", p && J(p.attributes.hinweise) === "[]" && J(p.attributes.nicht_lesbar) === "[]",
  p && J([p.attributes.hinweise, p.attributes.nicht_lesbar]));
const st = async (k) => (await zustand(wId[k])).state;
check("Ladestand 57,3 %, Akku −800 W, Zähler −350 W, AC 1830 W",
  J([await st("soc"), await st("akku_w"), await st("netz_w"), await st("ac_w")]) === J(["57.3", "-800", "-350", "1830"]),
  J([await st("soc"), await st("akku_w"), await st("netz_w"), await st("ac_w")]));
let n = await nachbau();
check("nur 04 und 03, keine Schreib-Anfrage, keine Seriennummer, keine falsche Funktion", J(Object.keys(n.anfragen)) === J(["3", "4"]) &&
  n.schreiben === 0 && n.serien === 0 && n.falsch === 0, J(n));
check("höchstens eine Verbindung zugleich, danach zu", n.hoechstens_offen === 1 && n.offen === 0, J(n));

// ---- laufendes Lesen ----
await dienst("sungrow_wr", "setzen", { eingang: { 13022: ["u16", 630], 5213: ["s32", 1500] } });
const neu = await bis(async () => (await st("soc")) === "63.0" ? true : null, 45000);
check("laufendes Lesen: Ladestand 63 %, Akku 1500 W", !!neu && (await st("akku_w")) === "1500", `${await st("soc")} ${await st("akku_w")}`);

// ---- alte Firmware, falsche Wortfolge, EMS/Mindest-Ladestand, unbekanntes Gerät ----
await dienst("sungrow_wr", "setzen", { weg: [5213] });
await dienst("button", "press", { entity_id: knopfId });
p = await bis(async () => { const s = await zustand(probeId); return s && J(s.attributes.hinweise) === J(["akku_w_alte_firmware"]) ? s : null; }, 60000);
check("alte Firmware (ohne 5213): bestanden, Hinweis, Akku leer", p && p.state === "bestanden" && (await st("akku_w")) === "unknown",
  p ? `${p.state} ${await st("akku_w")}` : J((await zustand(probeId)).attributes.hinweise));
await dienst("sungrow_wr", "setzen", { eingang: { 5213: ["s32", 1500] }, abcd: true });
await dienst("button", "press", { entity_id: knopfId });
p = await bis(async () => { const s = await zustand(probeId); return s && J(s.attributes.hinweise) === J(["byte_reihenfolge"]) ? s : null; }, 60000);
check("falsche Wortfolge: Hinweis", !!p, J((await zustand(probeId)).attributes.hinweise));
check("falsche Wortfolge: Akku, Zähler, AC leer statt Unsinn, Ladestand bleibt",
  J([await st("akku_w"), await st("netz_w"), await st("ac_w"), await st("soc")]) === J(["unknown", "unknown", "unknown", "63.0"]),
  J([await st("akku_w"), await st("netz_w"), await st("ac_w"), await st("soc")]));
await sleep(35000);
check("… auch nach dem laufenden Lesen", J([await st("akku_w"), await st("netz_w")]) === J(["unknown", "unknown"]), J([await st("akku_w"), await st("netz_w")]));
await dienst("sungrow_wr", "setzen", { abcd: false, halte: { 13049: ["u16", 2], 13058: ["u16", 700] }, eingang: { 4999: ["u16", 4660] } });
await dienst("button", "press", { entity_id: knopfId });
p = await bis(async () => { const s = await zustand(probeId); return s && s.attributes.modell === "0x1234" ? s : null; }, 60000);
check("EMS 2, Mindest-Ladestand 70 %, Gerät 0x1234: drei Hinweise", p && J(p.attributes.hinweise) ===
  J(["geraetetyp_unbekannt", "ems_nicht_eigenverbrauch", "min_soc_ueber_ladestand"]), p ? J(p.attributes.hinweise) : "unverändert");
check("richtige Wortfolge: Zähler wieder −350 W", (await st("netz_w")) === "-350", await st("netz_w"));
await dienst("sungrow_wr", "setzen", { halte: { 13049: ["u16", 0], 13058: ["u16", 50] }, eingang: { 4999: ["u16", 3599] } });

// ---- stumm im laufenden Lesen (ohne Knopf): Pause 120 s, kommt von selbst zurück ----
await dienst("sungrow_wr", "setzen", { stumm: true });
let weg = await bis(async () => (await st("soc")) === "unavailable" ? true : null, 60000);
check("stumm ohne Knopf: Werte nicht verfügbar", !!weg, await st("soc"));
const s0 = (await nachbau()).verbindungen;
await sleep(70000);
const s1 = (await nachbau()).verbindungen;
check("stumm ohne Knopf: in der Pause kein neuer Versuch", s0 === s1, `${s0} → ${s1}`);
await dienst("sungrow_wr", "setzen", { stumm: false });
weg = await bis(async () => (await st("soc")) === "63.0" ? true : null, 150000);
check("stumm ohne Knopf: Werte kommen von selbst wieder", !!weg, await st("soc"));
check("… die Probe blieb „bestanden“", (await zustand(probeId)).state === "bestanden", (await zustand(probeId)).state);

// ---- antwortet erst und schweigt dann (Ladestand ja, Leistungen nicht): ebenfalls 120 s Pause ----
await dienst("sungrow_wr", "setzen", { still: [5213, 5600, 13033] });
weg = await bis(async () => (await st("akku_w")) === "unknown" ? true : null, 60000);
check("teils stumm: Ladestand da, Leistungen leer", !!weg && (await st("soc")) === "63.0", `${await st("soc")} ${await st("akku_w")}`);
const t0v = (await nachbau()).verbindungen;
await sleep(70000);
const t1v = (await nachbau()).verbindungen;
check("teils stumm: in der Pause kein neuer Versuch", t0v === t1v, `${t0v} → ${t1v}`);
await dienst("sungrow_wr", "setzen", { still: [] });
weg = await bis(async () => (await st("akku_w")) === "1500" ? true : null, 150000);
check("teils stumm: Leistungen kommen von selbst wieder", !!weg, await st("akku_w"));

// ---- stumm bei der Probe (Knopf), kommt von selbst zurück (Pause 120 s) ----
await dienst("sungrow_wr", "setzen", { stumm: true });
await dienst("button", "press", { entity_id: knopfId });
p = await bis(async () => { const s = await zustand(probeId); return s && s.state === "keine_verbindung" ? s : null; }, 60000);
check("stummes Gerät: keine Verbindung, Werte nicht verfügbar", !!p && (await st("soc")) === "unavailable", p ? await st("soc") : (await zustand(probeId)).state);
const v0 = (await nachbau()).verbindungen;
await sleep(60000);
const v1 = (await nachbau()).verbindungen;
check("ohne Verbindung: in der Pause (120 s) kein neuer Versuch", v0 === v1, `${v0} → ${v1}`);
await dienst("sungrow_wr", "setzen", { stumm: false });
p = await bis(async () => { const s = await zustand(probeId); return s && s.state === "bestanden" ? s : null; }, 150000);
check("Gerät wieder da: Probe läuft von selbst wieder (ohne Knopf)", !!p && (await st("soc")) === "63.0", `${(await zustand(probeId)).state} ${await st("soc")}`);

// ---- Diagnose ----
const dg = await (await ha.fetchWithAuth(`/api/diagnostics/config_entry/${e.entry_id}`)).json();
const w = (dg.data || dg).wechselrichter || {};
check("Diagnose: Sungrow, Adresse gesetzt, Port geschwärzt, Gerät 1, Probe dabei", w.typ === "sungrow" && w.adresse_gesetzt === true &&
  w.port === "**REDACTED**" && w.geraet === 1 && !!w.probe, J(w).slice(0, 300));
check("Diagnose: Adresse steht nirgends", !J(dg).includes(ADR), J(dg).match(/.{40}127\.0\.0\.1.{20}/)?.[0] || "");

// ---- Stand der Funktionen für die Karte (1.x B-153): ohne Übersetzer kann keine Funktion den Akku steuern ----
const funktionenStand = async () => {
  const rt = JSON.parse(fs.readFileSync(`${dir}/testzugang.json`)).refresh_token;
  const tok = (await (await fetch(URL0 + "/auth/token", { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: `grant_type=refresh_token&refresh_token=${rt}&client_id=${encodeURIComponent(URL0 + "/")}` })).json()).access_token;
  const ws = new WebSocket(URL0.replace("http", "ws") + "/api/websocket");
  return await new Promise((ok_, no) => {
    const t = setTimeout(() => { ws.close(); no(new Error("kein Stand")); }, 10000);
    ws.onmessage = (m) => {
      const x = JSON.parse(m.data);
      if (x.type === "auth_required") ws.send(J({ type: "auth", access_token: tok }));
      else if (x.type === "auth_ok") ws.send(J({ id: 1, type: `${NEU}/funktionen` }));
      else if (x.type === "event" && x.id === 1) { clearTimeout(t); ws.close(); ok_(x.event); }
    };
    ws.onerror = no;
  });
};
const fs0 = await funktionenStand();
const fl = Object.entries(fs0.funktionen || {});
const V = "fronius_akku_vollladen";
check("Funktionen: oben „wr“ = sungrow, 14 von 15 mit grund „wechselrichter“, wirksam aus",
  fs0.wr === "sungrow" && fl.length === 15 && fl.every(([k, f]) => f.wirksam === "aus" && f.grund === (k === V ? null : "wechselrichter")),
  J({ wr: fs0.wr, n: fl.length, anders: fl.filter(([, f]) => f.grund !== "wechselrichter").map(([k, f]) => `${k}:${f.grund}`) }));

// Z-235: Das Vollladen erinnert auch hier, dafür braucht es keinen Steuermodus
{ const a = await ha.api("/api/config/config_entries/options/flow", { handler: e.entry_id });
  const b = await ha.api(`/api/config/config_entries/options/flow/${a.flow_id}`, { next_step_id: "vollladen" });
  const x = await ha.api(`/api/config/config_entries/options/flow/${b.flow_id}`, { vollladen_stufe: "aktiv", einstellungen: { vl_pruefzeit: "01:00:00", vl_ladeleistung: 1500, vl_hoechstdauer: 10,
    vl_end_spannung: 3.45, vl_endleistung: 500, vl_abbruch: 3.7, vl_neuer_versuch: 3, vl_ankuendigen: 0, vl_voll_soc: 99.5, vl_kapazitaet: 12.8 }, entitaeten: {} });
  await geladen(); const v = (await funktionenStand()).funktionen[V];
  check("Vollladen „Aktiv“ mit Sungrow: wirksam „aktiv“, nur_erinnern, kein Grund", x.type === "create_entry" && v.wirksam === "aktiv" && v.nur_erinnern === true && v.grund === null, `${x.type} ${J(x.errors || {})} ${J(v)}`); }

// ---- zurück auf Fronius ----
r = await wrDialog({ wr_typ: "fronius", wr_host: ADR, wr_port: 502, wr_geraet: 1 });
check("zurück auf Fronius speichern", r.type === "create_entry", r.type);
await sleep(8000);
alle = (await reg()).map((x) => x.unique_id);
check("Fronius: keine Sungrow-, SMA- oder Kostal-Entitäten", !alle.some((u) => /_(sma|kostal|sungrow)_/.test(u)), J(alle.filter((u) => /_(sma|kostal|sungrow)_/.test(u))));
const a1 = (await nachbau()).anfragen;
await sleep(35000);
const a2 = (await nachbau()).anfragen;
check("mit Fronius fragt 2.0 den Sungrow nicht mehr", J(a1) === J(a2), `${J(a1)} → ${J(a2)}`);
e = (await eintraege(NEU))[0];
check("2.0 läuft weiter", e.state === "loaded", e.state);

n = await nachbau();
check("über den ganzen Test: keine Schreib-Anfrage, keine Seriennummer, keine falsche Funktion, nur 03/04",
  n.schreiben === 0 && n.serien === 0 && n.falsch === 0 && Object.keys(n.anfragen).every((k) => k === "3" || k === "4"), J(n));
const log = execFileSync("sh", ["-c", `docker logs ${CONTAINER} 2>&1`], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
const fehler = log.split("\n").filter((z) => /ERROR|Traceback/.test(z) && /byd_hvs_manager|sungrow_wr|sma_wr/.test(z));
check("keine Fehler im Protokoll", fehler.length === 0, fehler.slice(0, 3).join(" | ").slice(0, 400));
check("Protokoll ohne Adresse in Sungrow-Zeilen", !log.split("\n").some((z) => /Sungrow/.test(z) && z.includes(ADR)));

ha.close();
console.log(`\n${ok} bestanden, ${fail} fehlgeschlagen`);
process.exit(fail ? 1 : 0);
