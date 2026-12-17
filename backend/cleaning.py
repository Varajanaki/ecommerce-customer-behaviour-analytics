"""Documented, rule-based cleaning of the raw Online Retail dataset.

The raw file is never modified. Every removed row is returned in a separate
'rejected' frame together with the rule that removed it.
"""
import pandas as pd

import config

OUT_COLS = ["invoice_no", "stock_code", "description", "quantity", "unit_price",
            "invoice_date", "customer_id", "country", "order_status"]


def clean_dataset(raw: pd.DataFrame):
    report: dict = {"rows_raw": int(len(raw)), "profile": {}, "rules": []}
    df = raw.copy()
    df.columns = [str(c).strip() for c in df.columns]

    # ---- profiling (before any change) ---------------------------------
    report["profile"]["missing_values"] = {c: int(df[c].isna().sum()) for c in df.columns}
    report["profile"]["exact_duplicate_rows"] = int(df.duplicated().sum())
    report["profile"]["cancelled_invoice_lines"] = int(df["InvoiceNo"].astype(str).str.startswith("C").sum())
    report["profile"]["price_le_zero"] = int((pd.to_numeric(df["UnitPrice"], errors="coerce") <= 0).sum())
    report["profile"]["quantity_le_zero"] = int((pd.to_numeric(df["Quantity"], errors="coerce") <= 0).sum())
    report["profile"]["date_range"] = [str(pd.to_datetime(df["InvoiceDate"]).min()), str(pd.to_datetime(df["InvoiceDate"]).max())]

    # ---- data type correction ------------------------------------------
    df["InvoiceNo"] = df["InvoiceNo"].astype(str).str.strip().str.upper()
    df["StockCode"] = df["StockCode"].astype(str).str.strip().str.upper()
    df["Description"] = df["Description"].astype("object").where(df["Description"].notna(), None)
    df["Description"] = df["Description"].map(lambda s: " ".join(str(s).split()).upper() if s else None)
    df["Country"] = df["Country"].astype(str).str.strip()
    df["InvoiceDate"] = pd.to_datetime(df["InvoiceDate"])
    df["Quantity"] = pd.to_numeric(df["Quantity"], errors="coerce")
    df["UnitPrice"] = pd.to_numeric(df["UnitPrice"], errors="coerce")
    df["CustomerID"] = pd.array(pd.to_numeric(df["CustomerID"], errors="coerce"), dtype="Int64")
    df["is_cancel"] = df["InvoiceNo"].str.startswith("C")
    report["rules"].append({"rule": "Data types corrected (text trimmed/upper-cased, dates parsed, CustomerID -> integer)", "rows_affected": 0})

    rejected = []

    def reject(mask, reason):
        nonlocal df
        n = int(mask.sum())
        if n:
            r = df[mask].copy()
            r["reject_reason"] = reason
            rejected.append(r)
            df = df[~mask]
        report["rules"].append({"rule": reason, "rows_affected": n})

    reject(df["StockCode"].isin(config.NON_PRODUCT_CODES),
           "Removed non-product StockCodes (postage, fees, manual adjustments, test codes)")
    reject(df["UnitPrice"].isna() | (df["UnitPrice"] <= 0), "Removed invalid price (UnitPrice missing or <= 0)")
    reject(df["Quantity"].isna() | (df["Quantity"] == 0), "Removed invalid quantity (missing or zero)")
    reject((df["Quantity"] < 0) & ~df["is_cancel"],
           "Removed negative quantity on non-cancellation invoices (stock adjustments/write-offs)")
    reject((df["Quantity"] > 0) & df["is_cancel"],
           "Removed cancellation invoices (prefix 'C') carrying a positive quantity (inconsistent)")
    key = ["InvoiceNo", "StockCode", "Quantity", "UnitPrice", "InvoiceDate", "CustomerID"]
    reject(df.duplicated(subset=key, keep="first"), "Removed duplicate transaction lines (same invoice, product, qty, price, date, customer)")

    # ---- description standardisation -----------------------------------
    modal = (df.dropna(subset=["Description"]).groupby("StockCode")["Description"]
               .agg(lambda s: s.value_counts().index[0]))
    multi = int((df.dropna(subset=["Description"]).groupby("StockCode")["Description"].nunique() > 1).sum())
    df["Description"] = df["StockCode"].map(modal).fillna("UNKNOWN PRODUCT")
    report["rules"].append({"rule": "Product name standardised to the most frequent description per StockCode "
                                    f"({multi} StockCodes had several spellings); missing names filled from the same code, else 'UNKNOWN PRODUCT'",
                            "rows_affected": 0})

    # ---- derived fields -------------------------------------------------
    df["order_status"] = df["is_cancel"].map({True: "Cancelled", False: "Completed"})
    report["rules"].append({"rule": "order_status derived: invoice prefix 'C' -> Cancelled, else Completed. "
                                    "The dataset cannot distinguish 'Returned' from 'Cancelled'; 'Returned' is available for newly entered orders only.",
                            "rows_affected": int(df["is_cancel"].sum())})
    report["rules"].append({"rule": "Rows with missing CustomerID are KEPT (valid sales) but excluded from customer-level analytics",
                            "rows_affected": int(df["CustomerID"].isna().sum())})
    report["rules"].append({"rule": "Revenue = |Quantity| x UnitPrice x (1 - Discount%). Original data has no discount, so Discount is 0 for original rows.",
                            "rows_affected": 0})

    out = df.rename(columns={"InvoiceNo": "invoice_no", "StockCode": "stock_code", "Description": "description",
                             "Quantity": "quantity", "UnitPrice": "unit_price", "InvoiceDate": "invoice_date",
                             "CustomerID": "customer_id", "Country": "country"})[OUT_COLS]
    out = out.astype({"quantity": "int64", "unit_price": "float64"}).reset_index(drop=True)
    rej = pd.concat(rejected, ignore_index=True) if rejected else pd.DataFrame()

    report["rows_clean"] = int(len(out))
    report["rows_rejected"] = int(len(rej))
    report["clean_summary"] = {
        "customers": int(out["customer_id"].nunique()), "products": int(out["stock_code"].nunique()),
        "invoices": int(out["invoice_no"].nunique()), "countries": int(out["country"].nunique()),
        "cancelled_lines": int((out["order_status"] == "Cancelled").sum()),
    }
    report["unsupported_fields"] = ["Customer age", "City", "Product category", "Payment method",
                                    "Customer rating", "Discount (original rows)"]
    return out, rej, report
