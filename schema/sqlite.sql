-- SQLite schema: local development and automated tests ONLY (not persistent on Streamlit Cloud).
CREATE TABLE IF NOT EXISTS transactions (
    record_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_no    TEXT    NOT NULL,
    stock_code    TEXT    NOT NULL,
    description   TEXT    NOT NULL,
    quantity      INTEGER NOT NULL CHECK (quantity <> 0),
    unit_price    NUMERIC NOT NULL CHECK (unit_price > 0),
    invoice_date  TEXT    NOT NULL,
    customer_id   INTEGER,
    country       TEXT    NOT NULL,
    order_status  TEXT    NOT NULL DEFAULT 'Completed'
                  CHECK (order_status IN ('Completed','Cancelled','Returned')),
    discount_pct  NUMERIC CHECK (discount_pct IS NULL OR (discount_pct >= 0 AND discount_pct <= 100)),
    source        TEXT    NOT NULL DEFAULT 'original' CHECK (source IN ('original','app')),
    dedupe_key    TEXT    NOT NULL UNIQUE,
    created_at    TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,   -- UTC
    updated_at    TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_tx_invoice_date ON transactions (invoice_date);
CREATE INDEX IF NOT EXISTS idx_tx_customer     ON transactions (customer_id);
CREATE INDEX IF NOT EXISTS idx_tx_stock        ON transactions (stock_code);
CREATE INDEX IF NOT EXISTS idx_tx_invoice_no   ON transactions (invoice_no);
CREATE INDEX IF NOT EXISTS idx_tx_updated_at   ON transactions (updated_at);
