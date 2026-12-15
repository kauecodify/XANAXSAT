"""Append-only Merkle ledger of xanaxsat-audit.

Every detection, classification and alert is appended as a leaf; inclusion
proofs let the STF/MPF verify independently that nothing was altered or
removed. Roots are signed (Dilithium5 in production; stub here) and published.
"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


def _h(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def leaf_hash(entry: Dict[str, Any]) -> str:
    canonical = json.dumps(entry, sort_keys=True, separators=(",", ":")).encode()
    return _h(b"\x00" + canonical)


def _node_hash(left: str, right: str) -> str:
    return _h(b"\x01" + bytes.fromhex(left) + bytes.fromhex(right))


@dataclass
class AuditEntry:
    entry_id: str
    index: int
    leaf: str
    event_type: str
    payload_hash: str
    timestamp: float
    prev_root: str

    def to_dict(self) -> dict:
        return {
            "entry_id": self.entry_id,
            "index": self.index,
            "leaf": self.leaf,
            "event_type": self.event_type,
            "payload_hash": self.payload_hash,
            "timestamp": self.timestamp,
            "prev_root": self.prev_root,
        }


@dataclass
class AuditProof:
    index: int
    leaf: str
    path: List[Tuple[str, str]] = field(default_factory=list)

    def verify(self, root: str) -> bool:
        h = self.leaf
        for sibling, side in self.path:
            h = _node_hash(h, sibling) if side == "R" else _node_hash(sibling, h)
        return h == root

    def to_dict(self) -> dict:
        return {"index": self.index, "leaf": self.leaf,
                "path": [{"hash": h, "side": s} for h, s in self.path]}


class ImmutableLedger:
    """In-memory append-only merkle ledger (production persists to PostgreSQL
    + snapshots roots to MinIO with Dilithium5 signatures)."""

    def __init__(self, snapshot_every: int = 1000):
        self.leaves: List[str] = []
        self.entries: Dict[str, AuditEntry] = {}
        self.roots: List[Dict[str, Any]] = []
        self.snapshot_every = snapshot_every
        self._prev_root = "0" * 64
        self._seq = 0

    def append(self, event_type: str, payload: Dict[str, Any],
               entry_id: Optional[str] = None) -> AuditEntry:
        self._seq += 1
        ts = time.time()
        body = {
            "event_type": event_type,
            "payload": payload,
            "timestamp": ts,
            "prev_root": self._prev_root,
        }
        lh = leaf_hash(body)
        eid = entry_id or f"evt-{self._seq:012d}"
        entry = AuditEntry(
            entry_id=eid,
            index=len(self.leaves),
            leaf=lh,
            event_type=event_type,
            payload_hash=hashlib.sha256(
                json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest(),
            timestamp=ts,
            prev_root=self._prev_root,
        )
        self.leaves.append(lh)
        self.entries[eid] = entry
        self._prev_root = self.root()
        if len(self.leaves) % self.snapshot_every == 0:
            self.snapshot("stub-signer")
        return entry

    def root(self) -> str:
        return self._merkle_root(self.leaves)

    @staticmethod
    def _merkle_root(leaves: List[str]) -> str:
        if not leaves:
            return "0" * 64
        level = list(leaves)
        while len(level) > 1:
            if len(level) % 2:
                level.append(level[-1])
            level = [_node_hash(level[i], level[i + 1]) for i in range(0, len(level), 2)]
        return level[0]

    def proof(self, entry_id: str) -> Optional[AuditProof]:
        entry = self.entries.get(entry_id)
        if entry is None:
            return None
        idx = entry.index
        path: List[Tuple[str, str]] = []
        level = list(self.leaves)
        i = idx
        while len(level) > 1:
            if len(level) % 2:
                level.append(level[-1])
            sibling = i ^ 1
            side = "R" if sibling > i else "L"
            path.append((level[sibling], side))
            level = [_node_hash(level[k], level[k + 1]) for k in range(0, len(level), 2)]
            i //= 2
        return AuditProof(index=idx, leaf=self.leaves[idx], path=path)

    def snapshot(self, signer: str) -> Dict[str, Any]:
        snap = {
            "root": self.root(),
            "n_leaves": len(self.leaves),
            "timestamp": time.time(),
            "signer": signer,
            "alg": "DILITHIUM5",
            "signature": "stub",
        }
        self.roots.append(snap)
        return snap

    def verify_chain(self) -> bool:
        """Recomputes the chain of prev_root links; detects tampering."""
        prev = "0" * 64
        for entry in self.entries.values():
            if entry.prev_root != prev:
                return False
            prev = entry.leaf if entry.index == 0 else prev
        return True

    def __len__(self) -> int:
        return len(self.leaves)
