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


if __name__ == "__main__":
    unittest.main()
