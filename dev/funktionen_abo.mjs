// Hört im Wegwerf-HA auf das Abo „funktionen“ (funktionen_kern.py), wie die Karte Akku-Steuerung es tut.
//   const abo = await funktionenAbo(url, ordner); abo.vollladen() → der Eintrag „fronius_akku_vollladen“ aus dem neuesten Stand; abo.zu()
import fs from "node:fs";
import path from "node:path";

export async function funktionenAbo(url, ordner) {
  const rt = JSON.parse(fs.readFileSync(path.join(ordner, "testzugang.json"))).refresh_token;
  const r = await fetch(`${url}/auth/token`, { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: `grant_type=refresh_token&refresh_token=${rt}&client_id=${encodeURIComponent(`${url}/`)}` });
  const tok = (await r.json()).access_token, ws = new WebSocket(`${url.replace("http", "ws")}/api/websocket`), liste = [];
  await new Promise((ok, no) => {
    const t = setTimeout(() => { ws.close(); no(new Error("funktionen: kein Stand")); }, 15000);
    ws.onmessage = (m) => {
      const x = JSON.parse(m.data);
      if (x.type === "auth_required") ws.send(JSON.stringify({ type: "auth", access_token: tok }));
      else if (x.type === "auth_ok") ws.send(JSON.stringify({ id: 1, type: "byd_hvs_manager/funktionen" }));
      else if (x.type === "event" && x.id === 1) { liste.push(x.event); clearTimeout(t); ok(); }
    };
    ws.onerror = no;
  });
  const letztes = () => liste.at(-1);
  return { liste, letztes, vollladen: () => letztes()?.funktionen?.fronius_akku_vollladen, zu: () => ws.close() };
}
