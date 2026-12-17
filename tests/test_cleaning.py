import unittest

import pandas as pd

from backend.cleaning import clean_dataset


def raw_frame():
    rows = [
        ("536365", "85123A", "WHITE HANGING HEART", 6, "2010-12-01 08:26", 2.55, 17850.0, "United Kingdom"),
        ("536365", "85123A", "WHITE HANGING HEART", 6, "2010-12-01 08:26", 2.55, 17850.0, "United Kingdom"),  # exact duplicate
        ("536366", "71053", "WHITE METAL LANTERN", 6, "2010-12-01 08:28", 3.39, None, "United Kingdom"),     # guest: keep
        ("536367", "POST", "POSTAGE", 1, "2010-12-01 08:30", 18.0, 12583.0, "France"),                       # non-product
        ("536368", "22728", "ALARM CLOCK", 4, "2010-12-01 08:31", 0.0, 12583.0, "France"),                  # price 0
        ("536369", "22727", "ALARM CLOCK RED", 0, "2010-12-01 08:32", 3.75, 12583.0, "France"),             # qty 0
        ("C536379", "22423", "REGENCY CAKESTAND", -1, "2010-12-01 09:41", 25.0, 14527.0, "United Kingdom"),  # cancelled: keep
        ("C536380", "22424", "REGENCY CAKESTAND 2", 2, "2010-12-01 09:42", 25.0, 14527.0, "United Kingdom"), # inconsistent
        ("536381", "22425", "STOCK ADJUST", -5, "2010-12-01 09:43", 4.0, 14527.0, "United Kingdom"),        # negative non-cancel
        ("536382", "22426", None, 2, "2010-12-01 09:44", 1.0, 14527.0, "United Kingdom"),                   # missing description
        ("536383", "22426", "WOODEN FRAME", 2, "2010-12-02 09:44", 1.0, 14527.0, "United Kingdom"),
    ]
    return pd.DataFrame(rows, columns=["InvoiceNo", "StockCode", "Description", "Quantity", "InvoiceDate", "UnitPrice", "CustomerID", "Country"])


class CleaningTests(unittest.TestCase):
    def setUp(self):
        self.raw = raw_frame()
        self.snapshot = self.raw.copy()
        self.clean, self.rej, self.report = clean_dataset(self.raw)

    def test_raw_is_not_modified(self):
        pd.testing.assert_frame_equal(self.raw, self.snapshot)

    def test_every_row_accounted_for(self):
        self.assertEqual(len(self.clean) + len(self.rej), len(self.raw))
        self.assertTrue(self.rej["reject_reason"].notna().all())

    def test_rules(self):
        c = self.clean
        self.assertEqual(c[(c.invoice_no == "536365")].shape[0], 1)          # duplicate removed
        self.assertNotIn("POST", set(c.stock_code))
        self.assertTrue((c.unit_price > 0).all())
        self.assertTrue((c.quantity != 0).all())
        self.assertIn("536366", set(c.invoice_no))                           # guest row kept
        self.assertTrue(c.loc[c.invoice_no == "536366", "customer_id"].isna().all())
        self.assertEqual(c.loc[c.invoice_no == "C536379", "order_status"].iloc[0], "Cancelled")
        self.assertNotIn("C536380", set(c.invoice_no))
        self.assertNotIn("536381", set(c.invoice_no))

    def test_missing_description_filled_from_same_code(self):
        self.assertEqual(self.clean.loc[self.clean.invoice_no == "536382", "description"].iloc[0], "WOODEN FRAME")

    def test_report_documents_rules(self):
        self.assertEqual(self.report["rows_raw"], len(self.raw))
        self.assertEqual(self.report["rows_clean"], len(self.clean))
        self.assertIn("Customer age", self.report["unsupported_fields"])
        self.assertGreaterEqual(len(self.report["rules"]), 6)


if __name__ == "__main__":
    unittest.main()
