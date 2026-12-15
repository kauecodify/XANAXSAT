// Cliente da xanaxsat-api para o portal BioMapSatWeb.
const BASE = import.meta.env?.VITE_XANAXSAT_API ?? "http://localhost:8080";
const PROFILE = import.meta.env?.VITE_XANAXSAT_PROFILE ?? "operator";

async function request(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
  return res.json();
}

export function health() {
  return request("/healthz");
}

export function listObjects({ orbitType, status, limit = 200, offset = 0 } = {}) {
  const q = new URLSearchParams({ limit, offset, profile: PROFILE });
  if (orbitType) q.set("orbit_type", orbitType);
  if (status) q.set("status", status);
  return request(`/v1/catalog/objects?${q}`);
}

export function getObject(objectId) {
  return request(`/v1/catalog/objects/${encodeURIComponent(objectId)}?profile=${PROFILE}`);
}

export function listAlerts({ kind, severity } = {}) {
  const q = new URLSearchParams({ profile: PROFILE });
  if (kind) q.set("kind", kind);
  if (severity) q.set("severity", severity);
  return request(`/v1/alerts?${q}`);
}

export function ackAlert(alertId, note = "") {
  return request(`/v1/alerts/${encodeURIComponent(alertId)}/ack`, {
    method: "POST",
    body: JSON.stringify({ profile: PROFILE, note }),
  });
}

export function auditRoots() {
  return request(`/v1/audit/roots?profile=auditor`);
}

export function auditProof(entryId) {
  return request(`/v1/audit/proof/${encodeURIComponent(entryId)}?profile=auditor`);
}

// WebSocket em tempo real: posições, trilhas e alertas.
export function openStream(topics, handlers) {
  const wsProto = BASE.startsWith("https") ? "wss" : "ws";
  const ws = new WebSocket(`${wsProto}://${BASE.replace(/^https?:\/\//, "")}/v1/ws`);
  ws.onopen = () => ws.send(JSON.stringify({ action: "subscribe", topics }));
  ws.onmessage = (ev) => {
    try {
      const msg = JSON.parse(ev.data);
      if (msg.topic && handlers[msg.topic]) handlers[msg.topic](msg.payload);
    } catch {
      /* ignora mensagens inválidas */
    }
  };
  return ws;
}
