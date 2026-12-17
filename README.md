# RetailPulse Analytics
**E-Commerce Customer Behaviour & Real-Time Sales Analytics Platform** - Streamlit · PostgreSQL (Neon) · Pandas/NumPy · Plotly

Built on the *Online Retail* dataset (541,909 raw rows, UK retailer, Dec 2010 - Dec 2011). Users can add, edit and delete transactions
in the app; every change is stored permanently in PostgreSQL and all KPIs/charts are recomputed from the database.

## Architecture
```
app.py                  Streamlit UI only (8 pages, CSS theme, filters, forms)
analytics.py            all calculations (KPIs, RFM, statistics, insights, report tables)
visualizations.py       Plotly figures
database.py             connection layer (PostgreSQL via psycopg2; SQLite only for local dev/tests)
backend/repository.py   CRUD + queries, parameterised SQL
backend/validation.py   input validation + duplicate key
backend/cleaning.py     documented cleaning rules for the raw dataset
backend/timeutils.py    UTC storage -> IST display
schema/postgres.sql     table, constraints, indexes (run automatically on start)
scripts/prepare_data.py raw .xlsx  -> cleaned CSV + rejected rows + cleaning_report.json
scripts/seed_database.py cleaned CSV -> database (idempotent)
tests/                  unittest suite (pytest also works)
```
**Database design:** `record_id` (BIGSERIAL PK) · `created_at` / `updated_at` (`TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP` - server clock, UTC, never user-entered) ·
`CHECK` constraints (price > 0, quantity <> 0, status, discount 0-100) · `dedupe_key` (md5 of invoice+product+qty+price+date+customer) with a `UNIQUE` constraint to block duplicates.
`invoice_date` (purchase date) and `created_at` (when entered into the app) are separate columns and shown separately.

## Run locally
```bash
python -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp /path/to/Online_Retail.xlsx data/raw/
python scripts/prepare_data.py            # cleans -> data/processed/ (raw file untouched, ~30 s)
python scripts/seed_database.py           # no DATABASE_URL set => local SQLite file, for development only
streamlit run app.py
```

## 1) Create the Neon PostgreSQL database (you must do this - needs your account)
1. Sign up at https://neon.tech -> **Create project** (any region). Free tier = 0.5 GB; this dataset needs roughly 150-250 MB with indexes.
2. On the project dashboard click **Connect**, copy the connection string (`postgresql://user:pass@ep-...neon.tech/neondb?sslmode=require`).
3. Load the historical data **from your computer** (one time, ~3-8 minutes depending on your connection):
```bash
# macOS/Linux
DATABASE_URL="postgresql://user:pass@ep-...neon.tech/neondb?sslmode=require" python scripts/seed_database.py
# Windows PowerShell
$env:DATABASE_URL="postgresql://user:pass@ep-...neon.tech/neondb?sslmode=require"; python scripts/seed_database.py
```
Safe to re-run: duplicates are skipped. The password lives only in your environment / Streamlit secrets - never in the repo.

## 2) Push to GitHub (you must do this - needs your account)
Create a **new, empty** repository on github.com (e.g. `retailpulse-analytics`) - do not reuse an existing repo unless you intend to add to it.
```bash
git init
git add .
git status                      # confirm .streamlit/secrets.toml and data/raw/*.xlsx are NOT listed
git commit -m "RetailPulse analytics platform"
git branch -M main
git remote add origin https://github.com/<your-username>/retailpulse-analytics.git
git push -u origin main         # sign in with your GitHub account / personal access token when asked
```
If you already have a repo with earlier work, clone it and copy these files in on a new branch (`git checkout -b analytics-app`) instead of force-pushing.

## 3) Deploy on Streamlit Community Cloud
1. https://share.streamlit.io -> **Create app** -> pick your repo, branch `main`, main file `app.py`.
2. **Advanced settings -> Secrets**, paste (with your real Neon string):
```toml
[database]
url = "postgresql://USER:PASSWORD@ep-xxxx-pooler.REGION.aws.neon.tech/neondb?sslmode=require"
```
3. Deploy. The app creates the table if missing and reads/writes Neon. SQLite is **not** persistent on Streamlit Cloud - the sidebar warns if SQLite is being used.
4. Your public URL looks like `https://<your-app-name>.streamlit.app`.

## Tests
```bash
python -m unittest discover -s tests -t . -v      # or: pytest
```
See `TEST_RESULTS.md` for what was executed and the manual checklist for the deployed app.

## Pages
Executive Overview · Customer Analytics (frequency, repeat, top-5, Pareto, RFM, weekday/hour patterns) · Sales & Revenue (monthly/daily, country, product, status, returns) ·
Product Performance · Orders & Transactions (search, edit, delete with confirmation, CSV) · Real-Time Data Entry (+ Recent Activity in IST) · Business Insights (computed recommendations + statistics) · Data Explorer (data quality report, coverage).

## Data notes (read before the demo)
* **Currency is GBP (£).** The dataset is a UK retailer; no conversion to ₹ is applied (that would invent an exchange-rate assumption). Change `CURRENCY` in `config.py` if you want a different symbol.
* **Revenue** = |qty| x unit price x (1 - discount%), for *Completed* orders only (gross of later cancellations, which are reported separately).
* **Order status:** invoices starting with `C` are *Cancelled*. The data cannot identify *Returned*, so that status exists only for orders entered in the app.
* **Unavailable (not fabricated):** customer age, city, product category, payment method, customer rating, and discount for original rows. The app shows explicit "unavailable" messages; the discount-quantity analysis activates only when enough discounted app-entered orders exist.
* **Cleaning** (all logged in `data/processed/cleaning_report.json`, every removed row kept in `rejected_rows.csv.gz`): 541,909 -> 531,234 rows. Removed: 2,916 non-product codes (POST, fees...), 2,500 price <= 0, 5,259 duplicate lines. 131,580 rows without CustomerID are kept for revenue but excluded from customer analytics.
* **Mentor assignment mapping:** Q6-7, 10, 27 (age/city/category histogram), 17/26 (payment), 31 (city/category/payment filters) are impossible on this dataset; everything else is covered (Q16 weekday: Sales page; Q22/28 discount: Business Insights -> Statistical analysis once discount data exists).
