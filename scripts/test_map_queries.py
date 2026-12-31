import argparse
import importlib.util
import unittest
from pathlib import Path

_spec = importlib.util.spec_from_file_location("wl_map_q", Path(__file__).with_name("map.py"))
wl_map = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(wl_map)


class PortfolioSchemaNames(unittest.TestCase):
    def test_current_graph_names(self):
        for name in ("lot_graph", "portfolio_info"):
            self.assertIn("IN_PORTFOLIO", wl_map.Q[name].replace("IN_WATCHLINE_PORTFOLIO", ""))
        self.assertIn(":Portfolio", wl_map.Q["lot_graph"])
        self.assertIn(":Portfolio", wl_map.Q["portfolio_info"])

    def test_old_names_gone(self):
        text = " ".join(wl_map.Q.values())
        self.assertNotIn("Watchline_Portfolio", text)
        self.assertNotIn("IN_WATCHLINE_PORTFOLIO", text)

    def test_edges_have_no_inwatchline_filter_and_include_company(self):
        text = " ".join(wl_map.Q.values())
        self.assertNotIn("inWatchline", text)
        self.assertIn("CONNECTED_BY_COMPANY", wl_map.Q["path"])

    def test_pg_dsn_reads_only_justfix(self):
        self.assertEqual(wl_map.pg_dsn({"DATABASE_URL": "c", "POSTGRES_DSN": "b", "JUSTFIX_DATABASE_URL": "a"}), "a")
        self.assertIsNone(wl_map.pg_dsn({"DATABASE_URL": "c", "POSTGRES_DSN": "b"}))
        self.assertIsNone(wl_map.pg_dsn({}))


class ProgramSources(unittest.TestCase):
    def test_programs_come_from_the_database(self):
        sql = wl_map.SQL_LOTS
        for table in ("hpd_aep", "hpd_omo_charges", "hpd_hwo_charges", "hpd_affordable_building"):
            self.assertIn(table, sql)
        self.assertFalse(hasattr(wl_map, "load_program_flags"))

    def test_aep_active_only_and_no_commercial_demolition(self):
        self.assertIn("currentstatus = 'AEP Active'", wl_map.SQL_LOTS)
        self.assertIn("demolition is distinct from 'COMM DEMOL'", wl_map.SQL_LOTS)
        self.assertIn("%(erp_since)s", wl_map.SQL_LOTS)

    def test_fetch_keeps_the_rows_flags(self):
        row = {"bbl": "1", "units": 10, "openc": 20, "pr": 1.0, "rs": False, "afford": False, "sevena": False,
               "aep": 1, "erp": None, "fin": None}
        seen = {}

        class Db:
            chunk_size = 100

            def sql(self, name, query, /, **params):
                seen.update(params)
                return [row]

            def cypher(self, name, /, **params):
                return []

        args = argparse.Namespace(min_units=6, recent_since="2024-12-01", erp_since="2024-12-09", cut=0.0,
                                  radius=400, min_cluster=3)
        wl_map.fetch(Db(), args, {}, "test")
        self.assertEqual((row["aep"], row["prog"], seen["erp_since"]), (1, True, "2024-12-09"))


if __name__ == "__main__":
    unittest.main()
