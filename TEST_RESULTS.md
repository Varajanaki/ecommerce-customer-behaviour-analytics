# Test results

## Executed in the build environment (46 automated tests, all passing; 1 skipped)
Command: `python -m unittest discover -s tests -t .` -> `Ran 46 tests ... OK (skipped=1)`

| Area | What was verified |
|---|---|
| Validation | required fields, invalid price (0, negative, text, absurd), invalid quantity (0, fractional, text, huge, negative on Completed), future date, discount 0-100, optional numeric customer ID, `C`-invoice vs status, dedupe-key stability |
| Repository / DB (SQLite) | CREATE returns unique increasing record IDs and a **server-generated UTC timestamp**; READ; UPDATE keeps `created_at`; DELETE; duplicate insert blocked (and duplicate via UPDATE); missing-ID update/delete; data survives a new connection (restart simulation); SQL-injection string stored inertly; DB CHECK constraints reject bad rows even bypassing the app; idempotent bulk load; cache-version changes on every write |
| Time | UTC 05:15:32 -> `10:45:32 AM IST`, `17-12-2026` |
| Cleaning | raw frame unchanged; every row either cleaned or in rejected set with a reason; each rule (dupes, non-product codes, price/qty, cancellations, guest rows kept, description fill) |
| Analytics | KPIs vs hand-calculated values, discount maths, every filter, customer table/Pareto, repeat rate, monthly growth, return rate, cancel/return %, mean/median/mode, RFM scores 1-5, insights, empty-filter safety |
| **Real dataset** | 531,234 cleaned rows loaded; KPIs equal an independent pandas calculation; inserting a transaction changes revenue/customers/orders by the exact amount and deleting it restores the original values |

Also executed (not part of the suite): all 8 `app.py` pages run to completion on the 531K-row database, plus the form submit -> insert, second insert, edit and delete code paths, using *stand-in* Streamlit/Plotly modules.

## NOT executed here - you must verify (this sandbox has no internet, Streamlit, Plotly or PostgreSQL)
* The app has **never been rendered in a real browser**; layout/CSS and Plotly figure options are unverified (the Plotly test file skips here and will run on your machine).
* **PostgreSQL / Neon was never contacted.** The same repository code was tested on SQLite; the PostgreSQL-specific path (`psycopg2`, `execute_values`, `schema/postgres.sql`) is unexecuted.
* No deployment was done, so there is **no public URL**.

## Manual checklist for the deployed app (your Tests 1-10)
1. Open the public URL. 2. Real-Time Data Entry -> fill the form. 3. Submit. 4. In Neon SQL Editor: `SELECT * FROM transactions WHERE source='app' ORDER BY record_id DESC LIMIT 5;`
5. Confirm the *Data Entered Date/Time* shown (IST) matches `created_at` (UTC) + 5:30. 6. Orders & Transactions -> search the invoice. 7. Executive Overview KPIs/charts changed.
8. Refresh the browser (and reboot the app) - the record remains. 9. Edit it; re-run the SQL query. 10. Delete with the confirmation box; KPIs revert.
Also try: submitting the same transaction twice (duplicate error), blank fields, price 0, quantity 0, discount 150.
