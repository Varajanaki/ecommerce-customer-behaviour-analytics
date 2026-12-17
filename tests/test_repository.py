import unittest
from datetime import datetime, timezone

import pandas as pd

from backend import repository
from backend.timeutils import fmt_time, to_ist
from backend.validation import validate_transaction
from database import DuplicateTransactionError
from tests.helpers import temp_db, valid_raw


def tx(**over):
    r = validate_transaction(valid_raw(**over))
    assert r.ok, r.errors
    return r.data


class RepositoryTests(unittest.TestCase):
    def setUp(self):
        self.db = temp_db()

    def test_create_read_with_server_timestamp(self):
        before = datetime.now(timezone.utc)
        out = repository.insert_transaction(self.db, tx())
        after = datetime.now(timezone.utc)
        self.assertGreaterEqual(out["record_id"], 1)
        self.assertEqual(str(out["created_at"].tzinfo), "UTC")
        # server timestamp is "now" (SQLite stores whole seconds)
        self.assertGreaterEqual(out["created_at"], pd.Timestamp(before).floor("s"))
        self.assertLessEqual(out["created_at"], pd.Timestamp(after) + pd.Timedelta(seconds=1))
        df = repository.fetch_transactions(self.db)
        self.assertEqual(len(df), 1)
        self.assertEqual(df.loc[0, "source"], "app")
        self.assertEqual(df.loc[0, "invoice_no"], "ORD1001")

    def test_record_ids_unique_and_increasing(self):
        a = repository.insert_transaction(self.db, tx(invoice_no="ORD1"))
        b = repository.insert_transaction(self.db, tx(invoice_no="ORD2"))
        self.assertLess(a["record_id"], b["record_id"])

    def test_duplicate_blocked(self):
        repository.insert_transaction(self.db, tx())
        with self.assertRaises(DuplicateTransactionError):
            repository.insert_transaction(self.db, tx())
        self.assertEqual(len(repository.fetch_transactions(self.db)), 1)

    def test_update_changes_row_not_created_at(self):
        out = repository.insert_transaction(self.db, tx())
        self.assertTrue(repository.update_transaction(self.db, out["record_id"], tx(quantity=9, unit_price=3.0)))
        rec = repository.get_transaction(self.db, out["record_id"])
        self.assertEqual(rec["quantity"], 9)
        self.assertEqual(rec["unit_price"], 3.0)
        self.assertEqual(rec["created_at"], out["created_at"])

    def test_update_into_duplicate_blocked_and_missing_id(self):
        repository.insert_transaction(self.db, tx(invoice_no="ORD1"))
        b = repository.insert_transaction(self.db, tx(invoice_no="ORD2"))
        with self.assertRaises(DuplicateTransactionError):
            repository.update_transaction(self.db, b["record_id"], tx(invoice_no="ORD1"))
        self.assertFalse(repository.update_transaction(self.db, 99999, tx()))

    def test_delete(self):
        out = repository.insert_transaction(self.db, tx())
        self.assertTrue(repository.delete_transaction(self.db, out["record_id"]))
        self.assertIsNone(repository.get_transaction(self.db, out["record_id"]))
        self.assertFalse(repository.delete_transaction(self.db, out["record_id"]))

    def test_data_version_changes_on_every_write(self):
        v0 = repository.data_version(self.db)
        a = repository.insert_transaction(self.db, tx(invoice_no="ORD1"))
        v1 = repository.data_version(self.db)
        b = repository.insert_transaction(self.db, tx(invoice_no="ORD2"))
        v2 = repository.data_version(self.db)
        repository.delete_transaction(self.db, a["record_id"])
        v3 = repository.data_version(self.db)
        self.assertEqual(len({v0, v1, v2, v3}), 4)

    def test_recent_activity_only_app_rows_newest_first(self):
        repository.insert_transaction(self.db, tx(invoice_no="ORD1"))
        repository.insert_transaction(self.db, tx(invoice_no="ORD2"))
        ra = repository.recent_activity(self.db, 10)
        self.assertEqual(list(ra["invoice_no"]), ["ORD2", "ORD1"])

    def test_next_invoice_suggestion(self):
        self.assertEqual(repository.next_invoice_suggestion(self.db), "ORD1001")
        repository.insert_transaction(self.db, tx(invoice_no="ORD1005"))
        self.assertEqual(repository.next_invoice_suggestion(self.db), "ORD1006")

    def test_persistence_across_new_connections(self):
        out = repository.insert_transaction(self.db, tx())
        from database import Database
        again = Database(self.db.url)             # simulates an application restart
        self.assertIsNotNone(repository.get_transaction(again, out["record_id"]))

    def test_sql_injection_is_inert(self):
        evil = "X'); DROP TABLE transactions;--"
        repository.insert_transaction(self.db, tx(invoice_no="ORD9", description=evil))
        self.assertEqual(len(repository.fetch_transactions(self.db)), 1)

    def test_bulk_load_is_idempotent(self):
        df = pd.DataFrame({"invoice_no": ["1", "2"], "stock_code": ["A", "B"], "description": ["X", "Y"], "quantity": [1, 2],
                           "unit_price": [1.5, 2.5], "invoice_date": pd.to_datetime(["2026-01-01", "2026-01-02"]),
                           "customer_id": pd.array([5, None], dtype="Int64"), "country": ["UK", "UK"],
                           "order_status": ["Completed", "Completed"]})
        self.assertEqual(repository.bulk_load(self.db, df), 2)
        self.assertEqual(repository.bulk_load(self.db, df), 0)
        self.assertEqual(len(repository.fetch_transactions(self.db)), 2)

    def test_db_constraints_reject_bad_rows_directly(self):
        with self.assertRaises(self.db.integrity_errors):
            self.db.execute("INSERT INTO transactions (invoice_no,stock_code,description,quantity,unit_price,invoice_date,country,dedupe_key)"
                            " VALUES ('a','b','c',1,-5,'2026-01-01','UK','k1')")


class TimeTests(unittest.TestCase):
    def test_utc_to_ist(self):
        ts = pd.Timestamp("2026-12-17 05:15:32", tz="UTC")
        self.assertEqual(fmt_time(ts), "10:45:32 AM IST")
        self.assertEqual(to_ist(ts).strftime("%d-%m-%Y"), "17-12-2026")


if __name__ == "__main__":
    unittest.main()
