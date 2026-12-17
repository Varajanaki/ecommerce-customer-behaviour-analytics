"""Step 2: load the cleaned dataset into the database (idempotent - safe to re-run).

    DATABASE_URL="postgresql://user:pass@host/db?sslmode=require" python scripts/seed_database.py
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config
from backend import repository
from database import Database


def main():
    db = Database()
    print(f"Target database: {db.label}")
    db.init_schema()
    df = pd.read_csv(config.CLEAN_FILE, parse_dates=["invoice_date"])
    added = repository.bulk_load(db, df, progress=lambda a, b: print(f"  {a:,}/{b:,}", end="\r"))
    total = db.execute("SELECT COUNT(*) FROM transactions")[0][0]
    print(f"\nInserted {added:,} new rows. Table now holds {total:,} rows.")


if __name__ == "__main__":
    main()
