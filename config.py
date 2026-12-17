"""Central configuration (no secrets live here)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
RAW_FILE = DATA_DIR / "raw" / "Online_Retail.xlsx"          # original dataset - never modified
PROCESSED_DIR = DATA_DIR / "processed"
CLEAN_FILE = PROCESSED_DIR / "online_retail_clean.csv.gz"   # separate cleaned dataset
REJECTED_FILE = PROCESSED_DIR / "rejected_rows.csv.gz"      # every removed row + reason
REPORT_FILE = PROCESSED_DIR / "cleaning_report.json"        # documented cleaning rules
LOCAL_SQLITE = DATA_DIR / "local_dev.db"                    # local development fallback only

APP_NAME = "RetailPulse Analytics"
# The Online Retail dataset is a UK retailer: prices are GBP. No conversion is applied.
CURRENCY = "£"
DISPLAY_TZ = "Asia/Kolkata"       # timestamps are stored in UTC, displayed in IST
STATUSES = ("Completed", "Cancelled", "Returned")

# StockCodes that are fees/postage/adjustments rather than products.
NON_PRODUCT_CODES = {
    "POST", "D", "DOT", "M", "BANK CHARGES", "CRUK", "S", "AMAZONFEE", "B",
    "PADS", "C2", "ADJUST", "ADJUST2", "TEST001", "TEST002",
}
