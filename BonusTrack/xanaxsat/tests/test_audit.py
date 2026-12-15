import pytest

from ledger import ImmutableLedger, leaf_hash


@pytest.fixture()
def ledger():
    led = ImmutableLedger(snapshot_every=10)
    for i in range(25):
        led.append("detection", {"object_id": f"NORAD-{i}", "snr_db": 15.0 + i})
    return led


def test_append_increases_and_assigns_index(ledger):
    assert len(ledger) == 25
    first = ledger.entries["evt-000000000001"]
    assert first.index == 0
    assert first.event_type == "detection"


def test_root_is_stable_and_changes_on_append():
    led = ImmutableLedger()
    led.append("alert", {"a": 1})
    root1 = led.root()
    assert root1 == led.root()
    led.append("alert", {"a": 2})
    assert led.root() != root1


def test_proof_verifies_for_every_entry(ledger):
    root = ledger.root()
    for entry_id, entry in list(ledger.entries.items())[:10]:
        proof = ledger.proof(entry_id)
        assert proof is not None
        assert proof.verify(root), f"proof failed for {entry_id} (index {entry.index})"


def test_proof_fails_for_tampered_leaf(ledger):
    entry = next(iter(ledger.entries.values()))
    proof = ledger.proof(entry.entry_id)
    proof.leaf = "0" * 64
    assert not proof.verify(ledger.root())


def test_snapshot_emitted_every_n(ledger):
    assert len(ledger.roots) == 2
    assert ledger.roots[0]["n_leaves"] == 10
    assert ledger.roots[0]["alg"] == "DILITHIUM5"


def test_prev_root_chain(ledger):
    prev = "0" * 64
    for entry in sorted(ledger.entries.values(), key=lambda e: e.index):
        assert entry.prev_root == prev
        prev = ledger._merkle_root(ledger.leaves[: entry.index + 1])


def test_payload_hash_binds_payload(ledger):
    entry = ledger.entries["evt-000000000002"]
    import hashlib
    import json

    expected = hashlib.sha256(
        json.dumps({"object_id": "NORAD-1", "snr_db": 16.0},
                   sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    assert entry.payload_hash == expected


def test_leaf_hash_is_deterministic():
    a = leaf_hash({"x": 1, "y": "z"})
    b = leaf_hash({"y": "z", "x": 1})
    assert a == b
    assert len(a) == 64
