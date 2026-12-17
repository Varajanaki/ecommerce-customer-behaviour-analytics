import unittest
from datetime import datetime, timedelta, timezone

from backend.validation import make_dedupe_key, validate_transaction
from tests.helpers import valid_raw


class ValidationTests(unittest.TestCase):
    def test_valid_transaction_is_normalised(self):
        r = validate_transaction(valid_raw(invoice_no=" ord1001 ", description="  white   heart "))
        self.assertTrue(r.ok, r.errors)
        self.assertEqual(r.data["invoice_no"], "ORD1001")
        self.assertEqual(r.data["description"], "WHITE HEART")
        self.assertEqual(r.data["customer_id"], 17850)
        self.assertEqual(len(r.data["dedupe_key"]), 32)

    def test_missing_required_fields(self):
        r = validate_transaction(valid_raw(invoice_no="", stock_code="", description="", country="", invoice_date=None))
        self.assertGreaterEqual(len(r.errors), 5)

    def test_invalid_price(self):
        for bad in (0, -1, "abc", 1_000_000):
            self.assertFalse(validate_transaction(valid_raw(unit_price=bad)).ok, bad)

    def test_invalid_quantity(self):
        for bad in (0, 1.5, "x", 10**7):
            self.assertFalse(validate_transaction(valid_raw(quantity=bad)).ok, bad)
        self.assertFalse(validate_transaction(valid_raw(quantity=-2, order_status="Completed")).ok)
        self.assertTrue(validate_transaction(valid_raw(quantity=-2, order_status="Cancelled")).ok)

    def test_future_date_rejected(self):
        self.assertFalse(validate_transaction(valid_raw(invoice_date=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=30))).ok)

    def test_discount_range(self):
        self.assertFalse(validate_transaction(valid_raw(discount_pct=101)).ok)
        self.assertFalse(validate_transaction(valid_raw(discount_pct=-1)).ok)
        self.assertTrue(validate_transaction(valid_raw(discount_pct=12.5)).ok)

    def test_customer_optional_but_numeric(self):
        self.assertTrue(validate_transaction(valid_raw(customer_id="")).ok)
        self.assertIsNone(validate_transaction(valid_raw(customer_id="")).data["customer_id"])
        self.assertFalse(validate_transaction(valid_raw(customer_id="abc")).ok)

    def test_cancel_prefix_requires_cancel_status(self):
        self.assertFalse(validate_transaction(valid_raw(invoice_no="C500", order_status="Completed")).ok)
        self.assertTrue(validate_transaction(valid_raw(invoice_no="C500", order_status="Cancelled", quantity=-1)).ok)

    def test_dedupe_key_is_stable_and_sensitive(self):
        dt = datetime(2026, 1, 1, 9, 0)
        a = make_dedupe_key("A", "x", 1, 2.5, dt, 5)
        self.assertEqual(a, make_dedupe_key("A", "X", 1, 2.5, dt, 5))
        self.assertNotEqual(a, make_dedupe_key("A", "x", 2, 2.5, dt, 5))
        self.assertNotEqual(a, make_dedupe_key("A", "x", 1, 2.5, dt, None))


if __name__ == "__main__":
    unittest.main()
