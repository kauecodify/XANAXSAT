// AlertsPanel.jsx — painel de alertas em tempo real (COP orbital).
import React, { useState } from "react";

const SEVERITY_COLOR = {
  critical: "#f55",
  warning: "#fa4",
  info: "#5af",
};

export default function AlertsPanel({ alerts, onAck }) {
  const [acked, setAcked] = useState(new Set());

  function handleAck(alert) {
    setAcked((prev) => new Set(prev).add(alert.alert_id));
    onAck?.(alert.alert_id);
  }

  if (!alerts?.length) return <p style={{ fontSize: 12 }}>Nenhum alerta ativo.</p>;
  return (
    <section style={{ marginTop: 12 }}>
      <h3 style={{ fontSize: 14 }}>Alertas ({alerts.length})</h3>
      <ul style={{ listStyle: "none", padding: 0, fontSize: 12 }}>
        {alerts.map((a) => (
          <li key={a.alert_id}
            style={{
              borderLeft: `4px solid ${SEVERITY_COLOR[a.severity] ?? "#888"}`,
              padding: "4px 8px",
              marginBottom: 4,
              background: "#111",
            }}>
            <strong>{kindLabel(a.kind)}</strong> · {a.description}
            {a.miss_distance_km != null && (
              <span> ({a.miss_distance_km} km)</span>
            )}
            <div>
              {!acked.has(a.alert_id) && (
                <button onClick={() => handleAck(a)} style={{ fontSize: 11, marginTop: 2 }}>
                  Reconhecer
                </button>
              )}
              {acked.has(a.alert_id) && <em style={{ color: "#5a5" }}> reconhecido</em>}
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}

function kindLabel(kind) {
  switch (kind) {
    case "conjunction": return "CONJUNÇÃO";
    case "suspicious_approach": return "APROXIMAÇÃO SUSPEITA";
    case "new_object": return "NOVO OBJETO";
    case "unannounced_maneuver": return "MANOBRA NÃO ANUNCIADA";
    case "anomalous_emission": return "EMISSÃO ANÔMALA";
    default: return kind?.toUpperCase() ?? "ALERTA";
  }
}
