// XanaxSatDashboard.jsx — COP orbital (CesiumJS), extensão do BioMapSatWeb Portal.
import React, { useEffect, useRef, useState } from "react";
import * as Cesium from "cesium";
import "cesium/Build/Cesium/Widgets/widgets.css";
import { listObjects, listAlerts, openStream, ackAlert } from "./api.js";
import AlertsPanel from "./AlertsPanel.jsx";
import OrbitalCatalog from "./OrbitalCatalog.jsx";

export default function XanaxSatDashboard() {
  const viewerRef = useRef(null);
  const entityByIdRef = useRef(new Map());
  const [objects, setObjects] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [filter, setFilter] = useState("ALL");
  const [selected, setSelected] = useState(null);

  useEffect(() => {
    const viewer = new Cesium.Viewer(viewerRef.current, {
      timeline: false,
      animation: false,
      baseLayerPicker: false,
      geocoder: false,
    });
    Cesium.Ion.defaultAccessToken = import.meta.env?.VITE_CESIUM_TOKEN ?? "";
    viewerRef.current._viewer = viewer;

    listObjects({ limit: 500 })
      .then((res) => {
        setObjects(res.objects);
        for (const obj of res.objects) addEntity(viewer, obj);
      })
      .catch(() => {});

    listAlerts().then((res) => setAlerts(res.alerts)).catch(() => {});

    const ws = openStream(["positions", "tracks", "alerts"], {
      positions: (payload) => payload && updateEntity(viewer, payload),
      tracks: () => {},
      alerts: (payload) => payload && setAlerts((prev) => [payload, ...prev].slice(0, 200)),
    });
    return () => {
      ws.close();
      viewer.destroy();
    };
  }, []);

  function addEntity(viewer, obj) {
    const el = obj.elements ?? {};
    const color = colorByType(obj.orbit_type);
    const entity = viewer.entities.add({
      id: obj.object_id,
      name: obj.name,
      point: { pixelSize: 8, color },
      label: {
        text: obj.name,
        font: "12px sans-serif",
        pixelOffset: new Cesium.Cartesian2(0, -14),
        fillColor: Cesium.Color.WHITE,
        showBackground: true,
        backgroundColor: new Cesium.Color(0, 0, 0, 0.6),
      },
    });
    entityByIdRef.current.set(obj.object_id, entity);
  }

  function updateEntity(viewer, pos) {
    const entity = entityByIdRef.current.get(pos.object_id);
    if (!entity || !pos.position_km) return;
    const [x, y, z] = pos.position_km;
    entity.position = new Cesium.ConstantPositionProperty(
      Cesium.Cartesian3.fromDegrees(
        ((Math.atan2(y, x) * 180) / Math.PI) - (viewer.clock.currentTime ? 0 : 0),
        (Math.asin(z / Math.hypot(x, y, z)) * 180) / Math.PI,
        Math.hypot(x, y, z) - 6378.137
      )
    );
  }

  function colorByType(type) {
    switch (type) {
      case "LEO": return Cesium.Color.LIME;
      case "MEO": return Cesium.Color.CYAN;
      case "GEO": return Cesium.Color.ORANGE;
      case "HEO": return Cesium.Color.MAGENTA;
      default: return Cesium.Color.GRAY;
    }
  }

  const visible = objects.filter((o) => filter === "ALL" || o.orbit_type === filter);

  return (
    <div className="xanaxsat-dashboard" style={{ display: "flex", height: "100vh" }}>
      <aside style={{ width: 340, overflowY: "auto", padding: 12, borderRight: "1px solid #333" }}>
        <h2 style={{ color: "#7df" }}>XanaxSat — COP Orbital</h2>
        <div>
          {["ALL", "LEO", "MEO", "GEO", "HEO"].map((t) => (
            <button key={t} onClick={() => setFilter(t)}
              style={{ margin: 2, fontWeight: filter === t ? "bold" : "normal" }}>
              {t}
            </button>
          ))}
        </div>
        <OrbitalCatalog objects={visible} onSelect={setSelected} selected={selected} />
        <AlertsPanel alerts={alerts} onAck={(id) => ackAlert(id).catch(() => {})} />
        {selected && (
          <div style={{ marginTop: 12, fontSize: 12 }}>
            <h3>{selected.name}</h3>
            <div>ID: {selected.object_id}</div>
            <div>Tipo: {selected.orbit_type} · Status: {selected.status}</div>
            <div>Fonte: {selected.source}</div>
          </div>
        )}
      </aside>
      <main style={{ flex: 1 }}>
        <div ref={viewerRef} style={{ width: "100%", height: "100%" }} />
      </main>
    </div>
  );
}
