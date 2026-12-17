"""End-to-end check on the real cleaned dataset: seed a database, then compare app KPIs with an independent calculation."""
import unittest

import pandas as pd

import analytics as an
import config
from backend import repository
from tests.helpers import temp_db


@unittest.skipUnless(config.CLEAN_FILE.exists(), "run scripts/prepare_data.py first")
class RealDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clean = pd.read_csv(config.CLEAN_FILE, parse_dates=["invoice_date"])
        cls.db = temp_db()
        cls.inserted = repository.bulk_load(cls.db, cls.clean)
        cls.d = an.prepare(repository.fetch_transactions(cls.db))

    def test_all_rows_loaded(self):
        self.assertEqual(self.inserted, len(self.clean))
        self.assertEqual(len(self.d), len(self.clean))

    def test_kpis_match_independent_pandas_calculation(self):
        c = self.clean
        comp = c[c.order_status == "Completed"]
        expected_rev = (comp.quantity * comp.unit_price).sum()
        k = an.kpis(self.d)
        self.assertAlmostEqual(k["total_revenue"], expected_rev, places=2)
        self.assertEqual(k["completed_orders"], comp.invoice_no.nunique())
        self.assertEqual(k["cancelled_orders"], c[c.order_status == "Cancelled"].invoice_no.nunique())
        self.assertEqual(k["total_customers"], c.customer_id.nunique())
        per = comp.dropna(subset=["customer_id"]).groupby("customer_id").invoice_no.nunique()
        self.assertEqual(k["repeat_customers"], int((per > 1).sum()))

    def test_new_entry_changes_kpis_and_delete_restores(self):
        from backend.validation import validate_transaction
        from tests.helpers import valid_raw
        before = an.kpis(self.d)
        res = validate_transaction(valid_raw(invoice_no="ORD7777", quantity=10, unit_price=100.0, customer_id="99999999"))
        out = repository.insert_transaction(self.db, res.data)
        d2 = an.prepare(repository.fetch_transactions(self.db))
        after = an.kpis(d2)
        self.assertAlmostEqual(after["total_revenue"] - before["total_revenue"], 1000.0, places=2)
        self.assertEqual(after["total_customers"], before["total_customers"] + 1)
        self.assertEqual(after["completed_orders"], before["completed_orders"] + 1)
        repository.delete_transaction(self.db, out["record_id"])
        d3 = an.prepare(repository.fetch_transactions(self.db))
        self.assertAlmostEqual(an.kpis(d3)["total_revenue"], before["total_revenue"], places=2)

    def test_full_analytics_suite_runs(self):
        d = self.d
        self.assertIsNotNone(an.rfm(d))
        self.assertGreaterEqual(len(an.generate_insights(d)), 5)
        self.assertFalse(an.monthly_revenue(d).empty)
        self.assertFalse(an.descriptive_stats(d).empty)
        self.assertIsNotNone(an.correlation_matrix(d))


if __name__ == "__main__":
    unittest.main()
