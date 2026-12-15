"""xanaxsat-api — REST/gRPC/WebSocket gateway for the BioMapSatWeb portal."""
from __future__ import annotations

import asyncio
import json
import os
import time
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from catalog_db import CatalogDB
from ledger import ImmutableLedger

app = FastAPI(title="xanaxsat-api", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("XANAXSAT_CORS", "https://portal.biomapsatweb.br").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

db = CatalogDB()
ledger = ImmutableLedger()
ALLOWED_ORIGINS = {"operator", "analyst", "manager", "auditor", "partner"}


def current_profile(profile: str = Query("operator")) -> str:
    """Stub RBAC: in production, OIDC + PKI of BioMapSatWeb."""
    if profile not in ALLOWED_ORIGINS:
        raise HTTPException(403, "unknown profile")
    return profile


def require_profile(profile: str, *allowed: str) -> None:
    if profile not in allowed:
        raise HTTPException(403, f"profile {profile} not allowed")


class AckIn(BaseModel):
    profile: str = "operator"
    note: str = ""


@app.get("/healthz")
def healthz():
    return {"ok": True, "catalog": db.count(), "ledger": len(ledger)}


@app.get("/v1/catalog/objects")
def catalog_objects(orbit_type: Optional[str] = None, status: Optional[str] = None,
                    limit: int = Query(100, le=1000), offset: int = 0,
                    profile: str = Depends(current_profile)):
    objs = db.query(orbit_type=orbit_type, status=status, limit=limit, offset=offset)
    return {"total": db.count(), "objects": [o.to_dict() for o in objs]}


@app.get("/v1/alerts")
def list_alerts(kind: Optional[str] = None, severity: Optional[str] = None,
                profile: str = Depends(current_profile)):
    require_profile(profile, "operator", "analyst", "manager", "auditor")
    return {"alerts": list(_recent_alerts(kind, severity))}


def _recent_alerts(kind: Optional[str] = None, severity: Optional[str] = None):
    for a in ALERT_CACHE:
        if (kind is None or a["kind"] == kind) and (severity is None or a["severity"] == severity):
            yield a


ALERT_CACHE: list = []


@app.post("/v1/alerts/{alert_id}/ack")
def ack_alert(alert_id: str, body: AckIn):
    require_profile(body.profile, "operator", "manager")
    ledger.append("alert_ack", {"alert_id": alert_id, "note": body.note,
                                "profile": body.profile})
    return {"ack": True, "alert_id": alert_id}


@app.get("/v1/audit/roots")
def audit_roots(profile: str = Depends(current_profile)):
    require_profile(profile, "auditor", "manager")
    return {"current_root": ledger.root(), "snapshots": ledger.roots}


@app.get("/v1/audit/proof/{entry_id}")
def audit_proof(entry_id: str, profile: str = Depends(current_profile)):
    require_profile(profile, "auditor", "manager")
    p = ledger.proof(entry_id)
    if p is None:
        raise HTTPException(404, "entry not found")
    return {**p.to_dict(), "root": ledger.root(), "valid": p.verify(ledger.root())}


@app.websocket("/v1/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    try:
        while True:
            raw = await ws.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                await ws.send_text(json.dumps({"error": "invalid json"}))
                continue
            action = msg.get("action")
            if action == "subscribe":
                topics = msg.get("topics", ["alerts"])
                await ws.send_text(json.dumps({"subscribed": topics}))
                if "alerts" in topics:
                    await ws.send_text(json.dumps({"topic": "alerts", "payload": None}))
            else:
                await ws.send_text(json.dumps({"error": "unknown action"}))
    except WebSocketDisconnect:
        return


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8080")))
