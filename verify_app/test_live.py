import json, tempfile, threading, unittest, urllib.request
from pathlib import Path

from verify_app import data, live, server

BBL = "2031970023"


class FakeCursor:
    def __init__(self, conn): self.conn, self.rows = conn, []
    def __enter__(self): return self
    def __exit__(self, *a): pass
    def execute(self, sql, params):
        self.conn.queries.append((sql, params))
        if self.conn.fail:
            raise self.conn.fail
        for key, rows in self.conn.tables.items():
            if key in sql:
                self.rows = rows
                return
        self.rows = []
    def fetchall(self): return self.rows


class FakeConn:
    def __init__(self, tables=None, fail=None): self.tables, self.fail, self.queries, self.closed = tables or {}, fail, [], False
    def cursor(self): return FakeCursor(self)
    def close(self): self.closed = True


TABLES = {
    "from pluto_latest": [{"bbl": BBL, "address": "2290 DAVIDSON AVENUE", "units": 55, "year": 1931, "ownername": "X LLC"}],
    "from hpd_violations\nwhere class": [{"bbl": BBL, "open_c": 131, "before_cut": 40, "latest": "2026-11-20"}],
    "max(inspectiondate)::text as data_through": [{"data_through": "2026-11-26"}],
    "from hpd_registrations r": [
        {"bbl": BBL, "type": "HeadOfficer", "registrationid": 1, "buildingid": 60496, "registered": "2025-01-01", "expires": "2026-09-01",
         "name": "SALVATORE DAVOLA", "business_address": "1 MAIN ST BRONX NY 10458"},
        {"bbl": BBL, "type": "CorporateOwner", "registrationid": 1, "buildingid": 60496, "registered": "2025-01-01", "expires": "2026-09-01",
         "name": "DAVIDSON LLC", "business_address": None}],
    "from hpd_litigations": [{"bbl": BBL, "casetype": "7A", "casestatus": "PENDING", "opened": "2026-05-01", "findingofharassment": None}],
}


def make(conn=None, environ=None, **kw):
    env = {"JUSTFIX_DATABASE_URL": "postgresql://secret-user:secret-pw@secret-host/db"} if environ is None else environ
    return live.Live(pg_connect=lambda dsn: conn, environ=env, **kw)


class Postgres(unittest.TestCase):
    def test_lookups(self):
        conn = FakeConn(TABLES)
        r = make(conn).postgres([BBL])
        self.assertTrue(r["ok"])
        d = r["data"]
        self.assertEqual(d["violations"][BBL]["open_c"], 131)
        self.assertEqual(d["registration"][BBL]["HeadOfficer"]["name"], "SALVATORE DAVOLA")
        self.assertEqual(d["litigation"][BBL][0]["casetype"], "7A")
        self.assertEqual(d["data_through"], "2026-11-26")
        self.assertTrue(conn.closed)

    def test_queries_are_read_only_and_parameterized(self):
        conn = FakeConn(TABLES)
        make(conn).postgres([BBL, "'; drop table x; --"])
        for sql, params in conn.queries:
            self.assertTrue(sql.lstrip().lower().startswith(("select", "with")), sql[:30])
            for bad in ("insert", "update ", "delete", "drop ", "alter ", "truncate", "create "):
                self.assertNotIn(bad, sql.lower())
            self.assertNotIn("drop table", sql)             # values travel as parameters, never in the SQL text
        self.assertEqual(conn.queries[0][1]["bbls"][1], "'; drop table x; --")

    def test_no_credentials_is_unavailable_with_clear_reason(self):
        r = make(FakeConn(), environ={}).postgres([BBL])
        self.assertFalse(r["ok"])
        self.assertIn("JUSTFIX_DATABASE_URL", r["reason"])

    def test_env_order_prefers_justfix(self):
        self.assertEqual(live.pg_dsn({"DATABASE_URL": "c", "POSTGRES_DSN": "b", "JUSTFIX_DATABASE_URL": "a"}), "a")
        self.assertEqual(live.pg_dsn({"DATABASE_URL": "c", "POSTGRES_DSN": "b"}), "b")
        self.assertEqual(live.pg_dsn({"DATABASE_URL": "c"}), "c")
        self.assertIsNone(live.pg_dsn({}))

    def test_failures_never_leak_secrets(self):
        class Boom(Exception): pass
        for fail in (Boom("could not connect to secret-host as secret-user password secret-pw"),):
            r = make(FakeConn(fail=fail)).postgres([BBL])
            self.assertFalse(r["ok"])
            self.assertEqual(r["reason"], "Postgres query failed (Boom)")
        def refuse(dsn): raise OSError("secret-host refused")
        r = live.Live(pg_connect=refuse, environ={"DATABASE_URL": "postgresql://secret-user:secret-pw@secret-host/db"}).postgres([BBL])
        self.assertEqual(r["reason"], "Postgres unreachable (OSError)")
        self.assertNotIn("secret", json.dumps(r))


class Neo(unittest.TestCase):
    class Session:
        def __init__(self, parent): self.p = parent
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def run(self, q, params):
            self.p.runs.append((q, params, self.p.kw))
            rows = self.p.rows.pop(0) if self.p.rows else []
            return [type("R", (), {"data": lambda s, r=r: r})() for r in rows]

    class Driver:
        def __init__(self, rows, fail=None): self.rows, self.fail, self.runs, self.kw = rows, fail, [], None
        def session(self, **kw):
            if self.fail: raise self.fail
            self.kw = kw
            return Neo.Session(self)
        def close(self): pass

    ENV = {"NEO4J_URI": "bolt://secret-host", "NEO4J_USER": "u", "NEO4J_PASSWORD": "secret-pw"}

    def test_single_node_cluster(self):
        node = {"nodeId": 7, "name": "A", "addr": "x"}
        drv = self.Driver([[{"bbl": BBL, "pid": "9-1", "landlords": [node]}], []])
        r = live.Live(environ=self.ENV, neo_driver=lambda uri, auth: drv).neo4j([BBL])
        self.assertTrue(r["ok"])
        self.assertEqual(r["data"]["evidence"]["strength"], "single")
        self.assertEqual(drv.kw["default_access_mode"], "READ")

    def test_missing_credentials_and_failure(self):
        self.assertIn("NEO4J_URI", live.Live(environ={}).neo4j([BBL])["reason"])
        class Down(Exception): pass
        drv = self.Driver([], fail=Down("secret-host down"))
        r = live.Live(environ=self.ENV, neo_driver=lambda uri, auth: drv).neo4j([BBL])
        self.assertEqual(r["reason"], "Neo4j unavailable (Down)")
        self.assertNotIn("secret", json.dumps(r))


class Compare(unittest.TestCase):
    def test_drift_labels(self):
        self.assertEqual(live.drift(100, 100)["kind"], "same")
        self.assertEqual(live.drift(100, 103)["kind"], "small")
        self.assertEqual(live.drift(20, 22)["kind"], "small")
        big = live.drift(100, 160, "2026-11-26")
        self.assertEqual(big["kind"], "large")
        self.assertIn("needs an explanation", big["text"])
        self.assertIn("snapshot through 2026-11-26", big["text"])
        self.assertIn("live through 2026-12-16", live.drift(100, 160, "2026-11-26", "2026-12-16")["text"])
        self.assertEqual(live.drift(None, 5)["kind"], "unknown")

    def test_cluster_live_merges_both_sources(self):
        neo = Neo.Driver([[{"bbl": BBL, "pid": "9-1", "landlords": []}]])
        lv = make(FakeConn(TABLES), environ={"JUSTFIX_DATABASE_URL": "x", **Neo.ENV}, neo_driver=lambda uri, auth: neo)
        out = live.cluster_live(lv, {"bbls": [BBL]}, {BBL: {"units": 55, "open_c": 130}})
        b = out["buildings"][BBL]
        self.assertEqual(b["open_c"], 131)
        self.assertEqual(b["open_c_drift"]["kind"], "small")
        self.assertEqual(b["before_2022"], 40)
        self.assertTrue(b["open_7a"])
        self.assertEqual(b["building_id"], 60496)
        self.assertEqual(b["units_drift"]["kind"], "same")
        self.assertTrue(out["postgres"]["ok"] and out["neo4j"]["ok"])

    def test_one_source_down_other_still_shown(self):
        lv = make(FakeConn(TABLES), environ={"JUSTFIX_DATABASE_URL": "x"})
        out = live.cluster_live(lv, {"bbls": [BBL]}, {})
        self.assertTrue(out["postgres"]["ok"])
        self.assertFalse(out["neo4j"]["ok"])
        self.assertIn("131", str(out["buildings"][BBL]["open_c"]))


class Endpoint(unittest.TestCase):
    def get(self, app, path):
        srv = server.make_server(app, 0)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}{path}") as r:
                return json.loads(r.read())
        finally:
            srv.shutdown(); srv.server_close()

    def test_off_and_unknown(self):
        app = server.App(data.DEFAULT_SNAPSHOT, 86, open_data=False)
        self.assertEqual(self.get(app, "/api/live?pid=2963-1"), {"enabled": False})

    def test_unreachable_databases_do_not_break_the_page(self):
        app = server.App(data.DEFAULT_SNAPSHOT, 86, open_data=False, live=live.Live(environ={}))
        d = self.get(app, "/api/live?pid=2963-1")
        self.assertTrue(d["enabled"])
        self.assertFalse(d["postgres"]["ok"])
        self.assertFalse(d["neo4j"]["ok"])
        base = self.get(app, "/api/cluster?pid=2963-1")        # the saved-data page is unaffected
        self.assertEqual(len(base["buildings"]), 3)
        self.assertEqual(len(self.get(app, "/api/clusters")["clusters"]), 22)


if __name__ == "__main__":
    unittest.main()
