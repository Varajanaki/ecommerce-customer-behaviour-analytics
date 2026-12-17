-- PostgreSQL / Neon schema. Safe to run repeatedly.
CREATE TABLE IF NOT EXISTS transactions (
    record_id     BIGSERIAL PRIMARY KEY,                       -- unique record ID
    invoice_no    VARCHAR(20)   NOT NULL,
    stock_code    VARCHAR(30)   NOT NULL,
    description   TEXT          NOT NULL,
    quantity      INTEGER       NOT NULL CHECK (quantity <> 0),
    unit_price    NUMERIC(12,4) NOT NULL CHECK (unit_price > 0),
    invoice_date  TIMESTAMP     NOT NULL,                      -- when the purchase happened
    customer_id   INTEGER,                                     -- NULL = guest / unknown customer
    country       VARCHAR(60)   NOT NULL,
    order_status  VARCHAR(12)   NOT NULL DEFAULT 'Completed'
                  CHECK (order_status IN ('Completed','Cancelled','Returned')),
    discount_pct  NUMERIC(5,2)  CHECK (discount_pct IS NULL OR (discount_pct >= 0 AND discount_pct <= 100)),
    source        VARCHAR(10)   NOT NULL DEFAULT 'original' CHECK (source IN ('original','app')),
    dedupe_key    CHAR(32)      NOT NULL UNIQUE,               -- md5 of the business key: blocks duplicates
    created_at    TIMESTAMPTZ   NOT NULL DEFAULT CURRENT_TIMESTAMP,  -- server clock, stored in UTC
    updated_at    TIMESTAMPTZ   NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_tx_invoice_date ON transactions (invoice_date);
CREATE INDEX IF NOT EXISTS idx_tx_customer     ON transactions (customer_id);
CREATE INDEX IF NOT EXISTS idx_tx_stock        ON transactions (stock_code);
CREATE INDEX IF NOT EXISTS idx_tx_invoice_no   ON transactions (invoice_no);
CREATE INDEX IF NOT EXISTS idx_tx_created_at   ON transactions (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_tx_updated_at   ON transactions (updated_at);
