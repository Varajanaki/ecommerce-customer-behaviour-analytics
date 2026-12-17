import tempfile
from datetime import datetime

import pandas as pd

from database import Database


def temp_db() -> Database:
    d = tempfile.mkdtemp()
    db = Database(f"sqlite:///{d}/test.db")
    db.init_schema()
    return db


def valid_raw(**over) -> dict:
    raw = dict(invoice_no="ORD1001", stock_code="85123A", description="white hanging heart", quantity=3,
               unit_price=2.55, invoice_date=datetime(2026, 12, 1, 10, 30), customer_id="17850",
               country="United Kingdom", order_status="Completed", discount_pct=0)
    raw.update(over)
    return raw


def sample_frame() -> pd.DataFrame:
    """Hand-checkable dataset. Completed revenue: A1=2*10=20, A2=1*10=10 (cust 1), B1=5*2=10 (cust 2), C1=4*5=20 (cust 3)."""
    rows = [
        (1, "A1", "P1", "PROD ONE", 2, 10.0, "2026-01-05 10:00", 1, "UK", "Completed", None),
        (2, "A2", "P1", "PROD ONE", 1, 10.0, "2026-02-05 11:00", 1, "UK", "Completed", None),
        (3, "B1", "P2", "PROD TWO", 5, 2.0, "2026-02-06 12:00", 2, "France", "Completed", None),
        (4, "C1", "P3", "PROD THREE", 4, 5.0, "2026-03-07 13:00", 3, "UK", "Completed", None),
        (5, "CA1", "P1", "PROD ONE", -1, 10.0, "2026-03-08 14:00", 1, "UK", "Cancelled", None),
        (6, "R1", "P2", "PROD TWO", 3, 2.0, "2026-03-09 15:00", 2, "France", "Returned", None),
        (7, "G1", "P4", "PROD FOUR", 1, 5.0, "2026-03-10 16:00", None, "UK", "Completed", None),
    ]
    cols = ["record_id", "invoice_no", "stock_code", "description", "quantity", "unit_price", "invoice_date",
            "customer_id", "country", "order_status", "discount_pct"]
    df = pd.DataFrame(rows, columns=cols)
    df["customer_id"] = pd.array(df["customer_id"], dtype="Int64")
    df["invoice_date"] = pd.to_datetime(df["invoice_date"])
    return df
