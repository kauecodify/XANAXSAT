"""xanaxsat-audit — immutable ledger service (FastAPI)."""
from __future__ import annotations

import os

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from ledger import ImmutableLedger

app = FastAPI(title="xanaxsat-audit", version="0.1.0")
ledger = ImmutableLedger(snapshot_every=int(os.environ.get("XANAXSAT_SNAPSHOT_EVERY", "1000")))


class EventIn(BaseModel):
    event_type: str
    payload: dict
    entry_id: str | None = None


@app.get("/healthz")
def healthz():
    return {"ok": True, "entries": len(ledger), "root": ledger.root()}


@app.post("/v1/audit/append")
def append(event: EventIn):
    entry = ledger.append(event.event_type, event.payload, event.entry_id)
    return entry.to_dict()


@app.get("/v1/audit/roots")
def roots():
    return {"current_root": ledger.root(), "snapshots": ledger.roots}


@app.get("/v1/audit/entries")
def entries(limit: int = 100, offset: int = 0):
    vals = sorted(ledger.entries.values(), key=lambda e: e.index)
    return {"entries": [e.to_dict() for e in vals[offset:offset + limit]]}


@app.get("/v1/audit/proof/{entry_id}")
def proof(entry_id: str):
    p = ledger.proof(entry_id)
    if p is None:
        raise HTTPException(404, "entry not found")
    return {**p.to_dict(), "root": ledger.root(), "valid": p.verify(ledger.root())}
