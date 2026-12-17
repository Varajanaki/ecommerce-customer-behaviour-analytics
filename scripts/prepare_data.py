"""Step 1: build the cleaned dataset from the raw Excel file (raw file is left untouched).

    python scripts/prepare_data.py [path/to/Online_Retail.xlsx]
"""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config
from backend.cleaning import clean_dataset


def main():
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else config.RAW_FILE
    print(f"Reading {src} ...")
    raw = pd.read_excel(src)
    clean, rejected, report = clean_dataset(raw)
    config.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    clean.to_csv(config.CLEAN_FILE, index=False)
    rejected.to_csv(config.REJECTED_FILE, index=False)
    config.REPORT_FILE.write_text(json.dumps(report, indent=2, default=str))
    print(f"raw={report['rows_raw']:,}  clean={report['rows_clean']:,}  rejected={report['rows_rejected']:,}")
    for r in report["rules"]:
        print(f"  - {r['rows_affected']:>7,}  {r['rule']}")


if __name__ == "__main__":
    main()
