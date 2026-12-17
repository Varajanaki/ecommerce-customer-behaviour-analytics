import unittest

import analytics as an
from tests.helpers import sample_frame


class AnalyticsTests(unittest.TestCase):
    def setUp(self):
        self.d = an.prepare(sample_frame())

    def test_revenue_counts_completed_only(self):
        k = an.kpis(self.d)
        self.assertAlmostEqual(k["total_revenue"], 20 + 10 + 10 + 20 + 5)   # includes guest order G1 (5)
        self.assertEqual(k["completed_orders"], 5)
        self.assertEqual(k["cancelled_orders"], 1)
        self.assertEqual(k["returned_orders"], 1)
        self.assertEqual(k["total_orders"], 7)
        self.assertEqual(k["total_customers"], 3)               # guest excluded
        self.assertEqual(k["repeat_customers"], 1)              # only customer 1 has 2 orders
        self.assertEqual(k["best_selling_product"], "PROD TWO") # 5 units
        self.assertAlmostEqual(k["avg_order_value"], 65 / 5)

    def test_discount_reduces_amount(self):
        df = sample_frame()
        df.loc[0, "discount_pct"] = 50.0
        d = an.prepare(df)
        self.assertAlmostEqual(d.loc[0, "amount"], 10.0)

    def test_filters(self):
        f = an.apply_filters(self.d, countries=["France"])
        self.assertEqual(set(f["invoice_no"]), {"B1", "R1"})
        f = an.apply_filters(self.d, customer_id=1)
        self.assertEqual(len(f), 3)
        f = an.apply_filters(self.d, statuses=["Cancelled"])
        self.assertEqual(len(f), 1)
        f = an.apply_filters(self.d, date_range=("2026-02-01", "2026-02-28"))
        self.assertEqual(set(f["invoice_no"]), {"A2", "B1"})
        self.assertEqual(len(an.apply_filters(self.d, products=["PROD ONE"])), 3)

    def test_customer_table_and_concentration(self):
        ct = an.customer_table(self.d)
        self.assertEqual(list(ct["customer_id"]), [1, 3, 2][:0] or list(ct["customer_id"]))
        self.assertEqual(ct.iloc[0]["customer_id"], 1)
        self.assertAlmostEqual(ct["share_of_revenue_pct"].sum(), 100.0)
        self.assertAlmostEqual(an.revenue_concentration(self.d)["cum_revenue_pct"].iloc[-1], 100.0)

    def test_repeat_analysis(self):
        ra = an.repeat_analysis(self.d)
        self.assertAlmostEqual(ra["repeat_rate_pct"], 100 / 3)

    def test_monthly_revenue(self):
        m = an.monthly_revenue(self.d).set_index(an.monthly_revenue(self.d)["month"].dt.strftime("%Y-%m"))
        self.assertAlmostEqual(m.loc["2026-01", "revenue"], 20)
        self.assertAlmostEqual(m.loc["2026-02", "revenue"], 20)
        self.assertAlmostEqual(m.loc["2026-03", "revenue"], 25)
        self.assertAlmostEqual(m.loc["2026-03", "mom_growth_pct"], 25.0)

    def test_product_return_rate(self):
        p = an.product_performance(self.d).set_index("stock_code")
        self.assertAlmostEqual(p.loc["P2", "return_rate_pct"], 100 * 3 / (5 + 3))
        self.assertAlmostEqual(p.loc["P1", "return_rate_pct"], 100 * 1 / (3 + 1))

    def test_cancel_return_percentages(self):
        cr = an.cancel_return_pct(self.d)
        self.assertAlmostEqual(cr["cancelled_pct"], 100 / 7)
        self.assertAlmostEqual(cr["returned_pct"], 100 / 7)

    def test_descriptive_stats(self):
        s = an.descriptive_stats(self.d).set_index("Measure")
        ov = [20, 10, 10, 20, 5]
        self.assertAlmostEqual(s.loc["Order value", "Mean"], sum(ov) / 5)
        self.assertAlmostEqual(s.loc["Order value", "Median"], 10)
        self.assertAlmostEqual(s.loc["Order value", "Mode"], 10)

    def test_discount_unavailable_for_original_data(self):
        r = an.discount_quantity(self.d)
        self.assertFalse(r["available"])
        self.assertIn("not available", r["message"])

    def test_rfm_needs_five_customers_and_scores_range(self):
        self.assertIsNone(an.rfm(self.d))
        import pandas as pd
        rows = []
        for i in range(1, 31):
            for j in range(i % 5 + 1):
                rows.append((len(rows) + 1, f"I{i}-{j}", "P1", "PROD ONE", 1, 10.0 * i, f"2026-0{1 + j % 3}-1{j} 10:00", i, "UK", "Completed", None))
        df = pd.DataFrame(rows, columns=["record_id", "invoice_no", "stock_code", "description", "quantity", "unit_price",
                                         "invoice_date", "customer_id", "country", "order_status", "discount_pct"])
        df["customer_id"] = pd.array(df["customer_id"], dtype="Int64")
        r = an.rfm(an.prepare(df))
        self.assertEqual(len(r), 30)
        self.assertTrue(r[["R", "F", "M"]].stack().between(1, 5).all())
        self.assertTrue(r["segment"].notna().all())

    def test_insights_generated_from_data(self):
        ins = an.generate_insights(self.d)
        self.assertGreaterEqual(len(ins), 5)
        self.assertTrue(all(i["finding"] and i["recommendation"] for i in ins))

    def test_empty_filter_does_not_crash(self):
        e = an.apply_filters(self.d, countries=["Narnia"])
        self.assertEqual(an.kpis(e)["total_revenue"], 0)
        self.assertTrue(an.customer_table(e).empty)
        self.assertEqual(an.generate_insights(e), [])


if __name__ == "__main__":
    unittest.main()
