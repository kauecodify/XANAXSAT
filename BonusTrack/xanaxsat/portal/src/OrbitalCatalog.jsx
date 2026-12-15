// OrbitalCatalog.jsx — lista do catálogo orbital.
import React from "react";

export default function OrbitalCatalog({ objects, onSelect, selected }) {
  if (!objects?.length) return <p style={{ fontSize: 12 }}>Catálogo vazio.</p>;
  return (
    <table style={{ width: "100%", fontSize: 12, borderCollapse: "collapse" }}>
      <thead>
        <tr style={{ textAlign: "left", color: "#89a" }}>
          <th>Objeto</th>
          <th>Tipo</th>
          <th>Status</th>
        </tr>
      </thead>
      <tbody>
        {objects.map((o) => (
          <tr key={o.object_id}
            onClick={() => onSelect(o)}
            style={{
              cursor: "pointer",
              background: selected?.object_id === o.object_id ? "#123" : "transparent",
            }}>
            <td>{o.name}</td>
            <td>{o.orbit_type}</td>
            <td>{o.status}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
