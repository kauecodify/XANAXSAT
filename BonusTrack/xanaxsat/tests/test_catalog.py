import time

from catalog_db import CatalogDB, OrbitalElements, SpaceObject, classify_orbit, parse_tle

TLE_LINE1 = "1 44874U 19092A   26001.00000000  .00001000  00000-0  50000-4 0  9998"
TLE_LINE2 = "2 44874  97.9400 120.0000 0015000 200.0000 160.0000 14.80000000123456"


def test_ingest_public_tle():
    db = CatalogDB()
    obj = db.ingest_tle("CBERS-like", TLE_LINE1, TLE_LINE2, country="BR")
    assert obj.object_id == "NORAD-44874"
    assert obj.country == "BR"
    assert 14.0 < obj.elements.mean_motion_rev_day < 16.0
    assert obj.orbit_type == "LEO"


def test_ingest_tle_is_idempotent():
    db = CatalogDB()
    db.ingest_tle("A", TLE_LINE1, TLE_LINE2)
    db.ingest_tle("A-updated", TLE_LINE1, TLE_LINE2)
    assert db.count() == 1
    assert db.get("NORAD-44874").name == "A-updated"


def test_parse_tle_fields():
    el = parse_tle("X", TLE_LINE1, TLE_LINE2)
    assert abs(el.inclination_deg - 97.94) < 1e-6
    assert abs(el.raan_deg - 120.0) < 1e-6
    assert abs(el.eccentricity - 0.0015) < 1e-7
    assert abs(el.argp_deg - 200.0) < 1e-6
    assert abs(el.mean_anomaly_deg - 160.0) < 1e-6
    assert abs(el.mean_motion_rev_day - 14.8) < 1e-6
    assert abs(el.bstar - 5.0e-5) < 1e-9


def test_create_uncatalogued_object():
    db = CatalogDB()
    el = OrbitalElements(object_id="pending", name="tbd", mean_motion_rev_day=1.0027,
                         inclination_deg=0.05)
    obj = db.create_uncatalogued(el)
    assert obj.object_id.startswith("XS-")
    assert obj.status == "uncatalogued"
    assert obj.uncatalogued is True


def test_nearest_correlation():
    db = CatalogDB()
    db.ingest_tle("LEO-A", TLE_LINE1, TLE_LINE2)
    match = db.nearest(alt_km=700.0, inclination_deg=97.9)
    assert match is not None
    assert match.object_id == "NORAD-44874"
    assert db.nearest(alt_km=36000.0, inclination_deg=1.0) is None


def test_update_elements_from_observation():
    db = CatalogDB()
    db.ingest_tle("A", TLE_LINE1, TLE_LINE2)
    obj = db.update_elements_from_observation("NORAD-44874", alt_km=705.0,
                                              inclination_deg=97.95,
                                              mean_motion_rev_day=14.79)
    assert abs(obj.elements.mean_motion_rev_day - 14.79) < 1e-9
    assert obj.orbit_type == "LEO"


def test_query_filters():
    db = CatalogDB()
    db.ingest_tle("LEO", TLE_LINE1, TLE_LINE2)
    geo_el = OrbitalElements(object_id="GEO-1", name="GEO sat",
                             mean_motion_rev_day=1.0027, inclination_deg=0.05)
    db.upsert(SpaceObject(object_id="GEO-1", name="GEO sat", elements=geo_el,
                          status="active", orbit_type=geo_el.orbit_type))
    assert [o.object_id for o in db.query(orbit_type="GEO")] == ["GEO-1"]
    assert db.query(status="debris") == []


def test_classify_orbit_boundaries():
    assert classify_orbit(400.0) == "LEO"
    assert classify_orbit(20000.0) == "MEO"
    assert classify_orbit(35786.0) == "GEO"
    assert classify_orbit(42000.0) == "HEO"


def test_object_roundtrip_dict():
    db = CatalogDB()
    obj = db.ingest_tle("A", TLE_LINE1, TLE_LINE2)
    restored = SpaceObject.from_dict(obj.to_dict())
    assert restored.object_id == obj.object_id
    assert abs(restored.elements.inclination_deg - obj.elements.inclination_deg) < 1e-12
