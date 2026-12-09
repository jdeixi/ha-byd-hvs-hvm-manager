// Schreibender Zugang NUR zum Wegwerf-HA 2.0 auf diesem Rechner (dev/wegwerf_ha.sh). Legt beim ersten Mal einen Testbenutzer an.
import fs from "node:fs"; import path from "node:path"; import crypto from "node:crypto";
const URL0 = process.env.HA_TEST_URL || "http://127.0.0.1:8200";  // zweiter Wegwerf-HA: HA_TEST_URL setzen
const post = (p, b, t) => fetch(URL0 + p, { method: "POST", headers: { ...(typeof b === "string" ? { "Content-Type": "application/x-www-form-urlencoded" } : { "Content-Type": "application/json" }), ...(t ? { Authorization: `Bearer ${t}` } : {}) }, body: typeof b === "string" ? b : JSON.stringify(b) });
export async function haTest(dir) {
  const f = path.join(dir, "testzugang.json");
  if (!fs.existsSync(f)) {
    const r = await (await post("/api/onboarding/users", { client_id: URL0 + "/", name: "Test", username: "test", password: crypto.randomUUID(), language: "de" })).json();
    const t = await (await post("/auth/token", `grant_type=authorization_code&code=${r.auth_code}&client_id=${encodeURIComponent(URL0 + "/")}`)).json();
    fs.writeFileSync(f, JSON.stringify(t), { mode: 0o600 });
    for (const s of ["core_config", "analytics"]) await post(`/api/onboarding/${s}`, {}, t.access_token);
    await post("/api/onboarding/integration", { client_id: URL0 + "/", redirect_uri: URL0 + "/" }, t.access_token);
  }
  const rt = JSON.parse(fs.readFileSync(f)).refresh_token;
  const token = (await (await post("/auth/token", `grant_type=refresh_token&refresh_token=${rt}&client_id=${encodeURIComponent(URL0 + "/")}`)).json()).access_token;
  const ws = new WebSocket(URL0.replace("http", "ws") + "/api/websocket"), wait = new Map();
  let id = 0;
  await new Promise((ok, no) => {
    ws.onmessage = (e) => {
      const m = JSON.parse(e.data);
      if (m.type === "auth_required") ws.send(JSON.stringify({ type: "auth", access_token: token }));
      else if (m.type === "auth_ok") ok(); else if (m.type === "auth_invalid") no(new Error("auth"));
      else if (wait.has(m.id)) { const p = wait.get(m.id); wait.delete(m.id); m.success ? p[0](m.result) : p[1](Object.assign(new Error(m.error.message), m.error)); }
    };
    ws.onerror = no;
  });
  return {
    callWS: (c) => new Promise((ok, no) => { wait.set(++id, [ok, no]); ws.send(JSON.stringify({ id, ...c })); }),
    fetchWithAuth: (p, o = {}) => fetch(URL0 + p, { ...o, headers: { ...o.headers, Authorization: `Bearer ${token}` } }),
    api: async (p, b) => (await post(p, b, token)).json(), close: () => ws.close(),
  };
}
