"""Tests for map.py's optional "not held by an HDFC" test (--exclude-hdfc). No database needed."""
import importlib.util
import re
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path

_spec = importlib.util.spec_from_file_location("wl_map", Path(__file__).with_name("map.py"))
m = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m)


def lot(bbl, units=10, openc=5, **kw):
    base = {"bbl": bbl, "address": "1 X ST", "units": units, "year": 1960, "lat": 40.8, "lon": -73.9, "openc": openc,
            "recent": 0, "pu": 0.5, "pr": 1.0, "rs": True, "rsunits": units, "afford": False, "programs": None,
            "sevena": False}
    return {**base, **kw}


class StubDB:
    chunk_size = 10 ** 9

    def __init__(self, lots, hdfc_rows):
        self.lots, self.hdfc_rows, self.calls = lots, hdfc_rows, []

    def sql(self, name, query, /, **params):
        self.calls.append(name)
        return {"lots": self.lots, "hdfc": self.hdfc_rows, "meta": [{}], "boro": [], "hpd": []}.get(name, [])

    def cypher(self, name, /, **params):
        self.calls.append(name)
        return []


ARGS = dict(min_units=6, recent_since="2024-12-01", erp_since="2024-12-09", cut=0.0, radius=400, min_cluster=3)


class Pattern(unittest.TestCase):
    def test_matches_hdfc_names_only(self):
        pat = re.compile(m.HDFC_PATTERN, re.I)
        for yes in ("WEEKS AVENUE HDFC", "Hdfc of Bronx", "BRONX HOUSING DEVELOPMENT FUND CORP", "FOO HSG DEV FUND", "X HOUSING DEV CORP"):
            self.assertTrue(pat.search(yes), yes)
        for no in ("ACME REALTY LLC", "2031 GRAND CONCOURSE ASSOCIATES", None and "", "HIGH DEVELOPERS INC"):
            self.assertFalse(pat.search(no or ""), no)


class Test(unittest.TestCase):
    def test_held_keeps_only_flagged(self):
        db = StubDB([], [{"bbl": "1", "exempt_hdfc": True, "hpd_owner_hdfc": False},
                         {"bbl": "2", "exempt_hdfc": False, "hpd_owner_hdfc": False},
                         {"bbl": "3", "exempt_hdfc": False, "hpd_owner_hdfc": True}])
        self.assertEqual(m.hdfc_held(db, ["1", "2", "3"]),
                         {"1": {"exempt_hdfc": True, "hpd_owner_hdfc": False}, "3": {"exempt_hdfc": False, "hpd_owner_hdfc": True}})

    def test_fetch_excludes_flagged_buildings_but_not_from_the_district_rate(self):
        lots = [lot("1"), lot("2")]
        rows = [{"bbl": "1", "exempt_hdfc": True, "hpd_owner_hdfc": False}, {"bbl": "2", "exempt_hdfc": False, "hpd_owner_hdfc": False}]
        on = StubDB(lots, rows)
        d = m.fetch(on, Namespace(**ARGS, exclude_hdfc=True), {}, "t", meta={})
        self.assertIn("hdfc", on.calls)
        self.assertEqual(d["rate"], 0.5)                                    # still over both buildings
        self.assertIn("hdfc", lots[0])                                      # the flagged building is marked
        self.assertNotIn("hdfc", lots[1])

    def test_off_by_default_runs_no_hdfc_query(self):
        db = StubDB([lot("1")], [{"bbl": "1", "exempt_hdfc": True, "hpd_owner_hdfc": True}])
        m.fetch(db, Namespace(**ARGS), {}, "t", meta={})
        self.assertNotIn("hdfc", db.calls)

    def test_flagged_building_never_reaches_the_graph_lookup(self):
        seen = []

        class DB(StubDB):
            def cypher(self, name, /, **params):
                seen.append((name, params.get("bbls")))
                return []
        db = DB([lot("1"), lot("2")], [{"bbl": "1", "exempt_hdfc": False, "hpd_owner_hdfc": True}])
        m.fetch(db, Namespace(**ARGS, exclude_hdfc=True), {}, "t", meta={})
        self.assertEqual(seen[0], ("lot_graph", ["2"]))

    def test_fixture_without_hdfc_rows_stops(self):
        import json
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump({"lots": []}, f)
        with self.assertRaises(SystemExit):
            m.hdfc_held(m.FixtureBackend(f.name), ["1"])

    def test_snapshot_params_unchanged_unless_on(self):
        res = [{"ad": 86, "data": {"meta": {}, "ranked": []}}]
        base = dict(tops=[10], radius=400, min_cluster=3, min_units=6, recent_since="x", cut=0.0, snapshot_label="", fixture=None)
        self.assertNotIn("exclude_hdfc", m.snapshot(res, Namespace(**base))["params"])
        self.assertTrue(m.snapshot(res, Namespace(**base, exclude_hdfc=True))["params"]["exclude_hdfc"])


if __name__ == "__main__":
    unittest.main()
