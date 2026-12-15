import time

from fusion_engine import FusionEngine, Observation


def obs(angle_deg, t=None, sensor="sdr", sensor_id="edge-01", quality=0.8,
        range_km=800.0, obs_id="o"):
    return Observation(
        obs_id=f"{obs_id}-{angle_deg}-{t}",
        sensor_type=sensor,
        sensor_id=sensor_id,
        time_s=t if t is not None else time.time(),
        angle_deg=angle_deg,
        range_km=range_km,
        quality=quality,
    )


def test_first_observation_creates_orphan_then_track():
    eng = FusionEngine()
    o1 = obs(45.0, t=100.0)
    assert eng.process(o1) is None
    group = eng.orphan_pool["9:sdr"]
    assert len(group) == 1
    o2 = obs(45.2, t=101.0)
    o3 = obs(44.9, t=102.0)
    eng.process(o2)
    eng.process(o3)
    promoted = eng.promoted_orphans()
    assert len(promoted) == 1
    track = eng.create_track(promoted[0])
    assert track.n_obs == 3
    assert track.track_id.startswith("trk-")


def test_association_into_existing_track():
    eng = FusionEngine()
    tr = eng.create_track([obs(30.0, t=100.0), obs(30.1, t=101.0)])
    matched = eng.process(obs(30.2, t=102.0))
    assert matched is not None
    assert matched.track_id == tr.track_id
    assert tr.n_obs == 3
    assert "sdr" in tr.sources


def test_gate_rejects_far_observations():
    eng = FusionEngine(gate_angle_deg=5.0)
    eng.create_track([obs(0.0, t=100.0), obs(1.0, t=101.0)])
    result = eng.process(obs(60.0, t=102.0))
    assert result is None


def test_range_gate():
    eng = FusionEngine(gate_angle_deg=5.0, gate_range_km=50.0)
    eng.create_track([obs(10.0, t=100.0, range_km=800.0),
                      obs(10.1, t=101.0, range_km=800.0)])
    assert eng.process(obs(10.1, t=102.0, range_km=780.0)) is not None
    assert eng.process(obs(10.1, t=103.0, range_km=1500.0)) is None


def test_confidence_grows_with_observations():
    eng = FusionEngine()
    tr = eng.create_track([obs(5.0, t=0.0, quality=0.9), obs(5.0, t=1.0, quality=0.9)])
    c0 = tr.confidence
    for i in range(2, 12):
        eng.process(obs(5.0, t=float(i), quality=0.9))
    assert tr.confidence > c0
    assert tr.confidence <= 0.99


def test_multi_sensor_sources():
    eng = FusionEngine()
    tr = eng.create_track([obs(20.0, t=0.0, sensor="sdr"),
                           obs(20.1, t=1.0, sensor="radar")])
    eng.process(obs(20.1, t=2.0, sensor="eoir"))
    assert tr.sources == {"sdr", "radar", "eoir"}


def test_object_id_linked_once():
    eng = FusionEngine()
    o1 = obs(50.0, t=0.0)
    o1.object_id = "NORAD-44874"
    tr = eng.create_track([o1, obs(50.1, t=1.0)])
    eng.process(obs(50.1, t=2.0, obs_id="x"))
    assert tr.object_id == "NORAD-44874"


def test_match_to_catalog_majority():
    eng = FusionEngine()
    group = [obs(1.0, t=0), obs(1.1, t=1), obs(1.2, t=2)]
    lookup = lambda o: "NORAD-1" if o.time_s < 2 else "NORAD-2"
    assert eng.match_to_catalog(group, lookup) == "NORAD-1"
    assert eng.match_to_catalog(group, lambda o: None) is None
