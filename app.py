"""RetailPulse Analytics - Streamlit front end. UI only: data via backend/, numbers via analytics.py."""
import inspect
import json
from datetime import datetime

import pandas as pd
import streamlit as st

import analytics as an
import config
import visualizations as viz
from backend import repository
from backend.timeutils import IST, add_ist_columns, fmt_date, fmt_time
from backend.validation import validate_transaction
from database import Database, DatabaseError, DuplicateTransactionError

st.set_page_config(page_title=config.APP_NAME, page_icon="📊", layout="wide", initial_sidebar_state="expanded")

CSS = """
<style>
html, body, [class*="css"] { font-family: 'Inter','Segoe UI',sans-serif; }
.block-container { padding-top: 1.6rem; max-width: 1400px; }
[data-testid="stSidebar"] { background: #0B1F3A; }
[data-testid="stSidebar"] * { color: #E2E8F0 !important; }
[data-testid="stSidebar"] .stRadio label { padding: 6px 4px; font-weight: 500; }
[data-testid="stSidebar"] hr { border-color: #1E3A5F; }
h1, h2, h3 { color: #0B1F3A; letter-spacing: -0.01em; }
.page-title { font-size: 1.9rem; font-weight: 700; color: #0B1F3A; margin-bottom: 0; }
.page-sub { color: #64748B; margin-bottom: 1.2rem; }
.kpi { background: #fff; border: 1px solid #E2E8F0; border-left: 4px solid #2F6FED; border-radius: 10px;
       padding: 14px 16px; box-shadow: 0 1px 3px rgba(15,23,42,.06); min-height: 96px; }
.kpi .label { font-size: .72rem; color: #64748B; text-transform: uppercase; letter-spacing: .06em; font-weight: 600; }
.kpi .value { font-size: 1.55rem; font-weight: 700; color: #0B1F3A; line-height: 1.25; word-break: break-word; }
.kpi .sub { font-size: .75rem; color: #94A3B8; }
.kpi.red { border-left-color: #EF4444; } .kpi.amber { border-left-color: #F59E0B; } .kpi.teal { border-left-color: #14B8A6; }
.insight { background: #fff; border: 1px solid #E2E8F0; border-radius: 12px; padding: 16px 18px; margin-bottom: 10px; }
.insight h4 { margin: 0 0 6px 0; color: #0B1F3A; }
.insight .rec { color: #1D4ED8; font-weight: 500; margin-top: 6px; }
.pill { display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: .72rem; font-weight: 600; background: #DBEAFE; color: #1D4ED8; }
.pill.warn { background: #FEF3C7; color: #92400E; }
div.stButton > button, div.stFormSubmitButton > button { border-radius: 8px; font-weight: 600; }
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


# --------------------------------------------------------------------------- infrastructure
@st.cache_resource(show_spinner=False)
def get_db() -> Database:
    db = Database()
    db.init_schema()
    return db


@st.cache_data(show_spinner="Loading latest records from the database…")
def load_data(_db: Database, version: str) -> pd.DataFrame:
    """`version` changes on every insert/update/delete, so the cache refreshes automatically."""
    raw = repository.fetch_transactions(_db)
    if raw.empty:
        return raw
    return an.prepare(raw)


def refresh():
    load_data.clear()


def kpi(label, value, sub="", tone=""):
    st.markdown(f'<div class="kpi {tone}"><div class="label">{label}</div><div class="value">{value}</div>'
                f'<div class="sub">{sub}</div></div>', unsafe_allow_html=True)


def header(title, sub):
    st.markdown(f'<div class="page-title">{title}</div><div class="page-sub">{sub}</div>', unsafe_allow_html=True)


def unavailable(what, why="The Online Retail dataset does not contain this field, so it is not fabricated."):
    st.info(f"**{what} – unavailable.** {why}", icon="ℹ️")


_NEW_PLOTLY_API = "width" in inspect.signature(st.plotly_chart).parameters


def chart(fig):
    """Full-width Plotly chart that works on both old and new Streamlit versions."""
    if _NEW_PLOTLY_API:
        st.plotly_chart(fig, width="stretch")
    else:
        st.plotly_chart(fig, use_container_width=True)


def download(label, df, name):
    st.download_button(label, an.to_csv_bytes(df), file_name=name, mime="text/csv")


# --------------------------------------------------------------------------- sidebar
PAGES = ["📊 Executive Overview", "👥 Customer Analytics", "💰 Sales & Revenue", "📦 Product Performance",
         "🧾 Orders & Transactions", "⚡ Real-Time Data Entry", "💡 Business Insights", "🔎 Data Explorer"]

try:
    db = get_db()
    version = repository.data_version(db)
except DatabaseError as exc:
    st.error(f"**Database connection failed.** {exc}")
    st.markdown("Check `[database] url` in Streamlit secrets (see README), that the Neon project is awake, "
                "and that the URL ends with `?sslmode=require`.")
    st.stop()
except Exception as exc:  # unexpected driver errors
    st.error(f"Unexpected database error: {exc}")
    st.stop()

st.sidebar.markdown(f"## 📊 {config.APP_NAME}")
st.sidebar.caption("E-commerce customer behaviour & real-time sales analytics")
page = st.sidebar.radio("Navigate", PAGES, label_visibility="collapsed")
st.sidebar.markdown("---")

data = load_data(db, version)
has_data = not data.empty


def sidebar_filters(d: pd.DataFrame) -> pd.DataFrame:
    st.sidebar.markdown("### Filters")
    lo, hi = d["date"].min().date(), d["date"].max().date()
    rng = st.sidebar.date_input("Date range", (lo, hi), min_value=lo, max_value=hi)
    rng = tuple(rng) if isinstance(rng, (list, tuple)) else (rng, rng)
    if len(rng) == 1:
        rng = (rng[0], hi)
    countries = st.sidebar.multiselect("Country", sorted(d["country"].astype(str).unique()))
    products = st.sidebar.multiselect("Product", sorted(d["description"].unique()))
    statuses = st.sidebar.multiselect("Order status", list(config.STATUSES))
    cid_txt = st.sidebar.text_input("Customer ID", placeholder="e.g. 17850")
    st.sidebar.caption("Product category: not in the dataset (filter unavailable).")
    cid = None
    if cid_txt.strip():
        if cid_txt.strip().isdigit():
            cid = int(cid_txt.strip())
        else:
            st.sidebar.warning("Customer ID must be a number.")
    return an.apply_filters(d, rng, countries, products, statuses, cid)


if has_data and page != PAGES[5]:
    df = sidebar_filters(data)
else:
    df = data

st.sidebar.markdown("---")
st.sidebar.caption(f"Database: **{db.label}** · {len(data):,} records")
if not db.is_postgres:
    st.sidebar.warning("Local SQLite in use. Configure PostgreSQL for permanent cloud storage.")


def need_data():
    if not has_data:
        st.warning("The database is empty. Load the historical dataset with `python scripts/seed_database.py` "
                   "or add transactions on the **Real-Time Data Entry** page.")
        return True
    if df.empty:
        st.warning("No records match the selected filters.")
        return True
    return False


def recent_activity_table(limit=10):
    ra = repository.recent_activity(db, limit)
    if ra.empty:
        st.caption("No transactions have been entered through the app yet.")
        return
    ra = add_ist_columns(ra)
    ra["Amount"] = (ra["quantity"].abs() * ra["unit_price"] * (1 - ra["discount_pct"].fillna(0) / 100)).map(an.money)
    ra["Invoice Date (purchase)"] = ra["invoice_date"].dt.strftime("%d-%m-%Y %H:%M")
    st.dataframe(ra[["record_id", "invoice_no", "description", "quantity", "Amount", "order_status",
                     "Invoice Date (purchase)", "Entered Date", "Entered Time"]]
                 .rename(columns={"record_id": "Record ID", "invoice_no": "Order ID", "description": "Product",
                                  "quantity": "Qty", "order_status": "Status"}), hide_index=True)


# --------------------------------------------------------------------------- 1. Executive overview
def page_overview():
    header("Executive Overview", "Live KPIs computed from the database for the selected filters")
    if need_data():
        return
    k = an.kpis(df)
    r1 = st.columns(5)
    with r1[0]: kpi("Total revenue", an.money(k["total_revenue"], True), "Completed orders", "teal")
    with r1[1]: kpi("Total customers", f"{k['total_customers']:,}", "Identified customers")
    with r1[2]: kpi("Total orders", f"{k['total_orders']:,}", "All statuses")
    with r1[3]: kpi("Total products", f"{k['total_products']:,}", "Distinct StockCodes")
    with r1[4]: kpi("Avg order value", an.money(k["avg_order_value"]), "Revenue / completed orders")
    st.write("")
    r2 = st.columns(5)
    with r2[0]: kpi("Repeat customers", f"{k['repeat_customers']:,}", ">1 completed order")
    with r2[1]: kpi("Completed orders", f"{k['completed_orders']:,}")
    with r2[2]: kpi("Cancelled orders", f"{k['cancelled_orders']:,}", "", "red")
    with r2[3]: kpi("Returned orders", f"{k['returned_orders']:,}", "App-entered orders only", "amber")
    with r2[4]: kpi("Best-selling product", k["best_selling_product"].title()[:34], f"{k['best_selling_units']:,} units")
    st.write("")
    c1, c2 = st.columns([3, 2])
    with c1: chart(viz.monthly_revenue_line(an.monthly_revenue(df)))
    with c2: chart(viz.status_donut(an.status_distribution(df)))
    c3, c4 = st.columns(2)
    with c3: chart(viz.top_products_bar(an.top_products(df, 5, "units")))
    with c4: chart(viz.country_bar(an.country_revenue(df), 8))
    st.markdown("#### 🕒 Recent activity")
    st.caption("Latest transactions entered through the app. Entered Date/Time = server timestamp (stored UTC, shown IST).")
    recent_activity_table(8)


# --------------------------------------------------------------------------- 2. Customer analytics
def page_customers():
    header("Customer Analytics", "Purchase frequency, repeat behaviour, spend concentration and RFM segmentation")
    if need_data():
        return
    ct = an.customer_table(df)
    if ct.empty:
        st.warning("No identified customers in the current selection (guest orders have no CustomerID).")
        return
    ra = an.repeat_analysis(df)
    a, b, c, e = st.columns(4)
    with a: kpi("Customers", f"{ra['customers']:,}")
    with b: kpi("Repeat customers", f"{ra['repeat']:,}", f"{ra['repeat_rate_pct']:.1f}% of customers", "teal")
    with c: kpi("Repeat revenue share", f"{ra['repeat_revenue_share_pct']:.1f}%")
    with e: kpi("Avg orders / customer", f"{ra['avg_orders_per_customer']:.2f}")
    st.write("")
    st.markdown("#### 🏆 Top 5 customers by spending")
    top5 = ct.head(5)[["customer_id", "country", "orders", "items", "revenue", "share_of_revenue_pct"]].copy()
    top5["revenue"] = top5["revenue"].map(an.money)
    top5["share_of_revenue_pct"] = top5["share_of_revenue_pct"].map(lambda v: f"{v:.2f}%")
    st.dataframe(top5.rename(columns={"customer_id": "Customer ID", "share_of_revenue_pct": "Revenue share"}), hide_index=True)
    c1, c2 = st.columns(2)
    with c1: chart(viz.orders_per_customer_hist(ct))
    with c2: chart(viz.pareto_chart(an.revenue_concentration(df)))
    r = an.rfm(df)
    st.markdown("#### 🎯 RFM segmentation")
    if r is None:
        st.info("RFM needs at least 5 identified customers.")
    else:
        s = an.rfm_summary(r)
        c1, c2 = st.columns([2, 3])
        with c1: chart(viz.rfm_segment_bar(s))
        with c2:
            st.dataframe(s.round(2).rename(columns={"avg_recency_days": "avg recency (days)"}), hide_index=True)
            st.caption("R/F/M = 1–5 quintile scores (recency, frequency, monetary) over the filtered period.")
    chart(viz.customer_scatter(ct, r))
    c1, c2 = st.columns(2)
    with c1: chart(viz.weekday_hour_heatmap(an.weekday_hour_orders(df)))
    with c2: chart(viz.weekday_bar(an.weekday_orders(df)))
    st.markdown("#### 🛍️ Product preferences by customer")
    cid = st.selectbox("Choose a customer", ct["customer_id"].astype(int).tolist()[:500], help="Top 500 customers by revenue")
    st.dataframe(an.customer_product_preferences(df, cid).round(2), hide_index=True)
    st.markdown("#### Unavailable analyses")
    unavailable("Age-group, city and category preferences", "Customer age, city and product category are not in the dataset.")
    st.markdown("#### Download")
    download("⬇️ Customer analytics report (CSV)", an.customer_report(df), "customer_analytics_report.csv")


# --------------------------------------------------------------------------- 3. Sales
def page_sales():
    header("Sales & Revenue Analytics", "Trends, countries, products and order status")
    if need_data():
        return
    m = an.monthly_revenue(df)
    k = an.kpis(df)
    a, b, c = st.columns(3)
    with a: kpi("Total revenue", an.money(k["total_revenue"]), "Completed orders", "teal")
    if len(m):
        best = m.loc[m["revenue"].idxmax()]
        with b: kpi("Best month", best["month"].strftime("%b %Y"), an.money(best["revenue"], True))
    wd = an.weekday_orders(df)
    if wd["orders"].sum() > 0:
        with c: kpi("Busiest weekday", wd.loc[wd["orders"].idxmax(), "weekday"], "by completed orders")
    st.write("")
    chart(viz.monthly_revenue_line(m))
    c1, c2 = st.columns(2)
    with c1: chart(viz.monthly_growth_bar(m))
    with c2: chart(viz.daily_sales_line(an.daily_sales(df)))
    cr = an.country_revenue(df)
    c1, c2 = st.columns(2)
    with c1: chart(viz.country_bar(cr, 10))
    with c2: chart(viz.country_map(cr))
    chart(viz.product_revenue_bar(an.product_performance(df), 15))
    c1, c2 = st.columns(2)
    with c1: chart(viz.status_donut(an.status_distribution(df)))
    with c2:
        st.markdown("##### Order status analysis")
        st.dataframe(an.status_distribution(df).round(2), hide_index=True)
    st.markdown("#### Product return analysis")
    ret = an.return_analysis(df)
    chart(viz.return_bar(ret["by_product"]))
    st.markdown("#### Payment method analysis")
    unavailable("Payment method", "No payment information exists in the Online Retail data.")
    st.markdown("#### Monthly summary")
    st.dataframe(an.sales_summary_report(df), hide_index=True)
    download("⬇️ Sales summary report (CSV)", an.sales_summary_report(df), "sales_summary_report.csv")


# --------------------------------------------------------------------------- 4. Products
def page_products():
    header("Product Performance", "Best and lowest performers, quantities and returns")
    if need_data():
        return
    p = an.product_performance(df)
    c1, c2 = st.columns(2)
    with c1: chart(viz.top_products_bar(an.top_products(df, 10, "revenue"), "revenue", "Top 10 products by revenue"))
    with c2: chart(viz.top_products_bar(an.lowest_products(df, 10), "revenue", "Lowest-performing products (by revenue)"))
    c1, c2 = st.columns(2)
    with c1: chart(viz.quantity_hist(df))
    with c2: chart(viz.return_bar(an.return_analysis(df)["by_product"]))
    st.markdown("#### Product table")
    q = st.text_input("Search product name or code")
    t = p[p["description"].str.contains(q.upper(), na=False) | p["stock_code"].str.contains(q.upper(), na=False)] if q else p
    st.dataframe(t.round(2).head(1000), hide_index=True)
    st.caption(f"Showing {min(len(t), 1000):,} of {len(t):,} products. Category not available in dataset.")
    download("⬇️ Product performance report (CSV)", an.product_report(df), "product_performance_report.csv")


# --------------------------------------------------------------------------- 5. Orders & CRUD
def edit_defaults(rec: dict | None) -> dict:
    now = datetime.now(IST)
    if rec is None:
        return dict(invoice_no="", stock_code="", description="", quantity=1, unit_price=1.0, date=now.date(),
                    time=now.time().replace(second=0, microsecond=0), customer_id="", country="United Kingdom",
                    status="Completed", discount=0.0)
    dt = pd.Timestamp(rec["invoice_date"])
    cid = rec["customer_id"]
    return dict(invoice_no=rec["invoice_no"], stock_code=rec["stock_code"], description=rec["description"],
                quantity=int(rec["quantity"]), unit_price=float(rec["unit_price"]), date=dt.date(), time=dt.time(),
                customer_id="" if pd.isna(cid) else str(int(cid)), country=rec["country"], status=rec["order_status"],
                discount=0.0 if pd.isna(rec["discount_pct"]) else float(rec["discount_pct"]))


def transaction_form(key, d, countries, submit_label):
    with st.form(key):
        st.markdown("**Original dataset fields**")
        c1, c2, c3 = st.columns(3)
        invoice_no = c1.text_input("Invoice / Order ID *", d["invoice_no"])
        stock_code = c2.text_input("Product ID (StockCode) *", d["stock_code"])
        customer = c3.text_input("Customer ID", d["customer_id"], help="Leave blank for a guest / unknown customer.")
        description = st.text_input("Product Name *", d["description"])
        c4, c5, c6, c7 = st.columns(4)
        quantity = c4.number_input("Quantity *", value=int(d["quantity"]), step=1)
        price = c5.number_input(f"Unit Price ({config.CURRENCY}) *", min_value=0.0, value=float(d["unit_price"]), step=0.01, format="%.3f")
        inv_date = c6.date_input("Invoice Date *", d["date"])
        inv_time = c7.time_input("Invoice Time *", d["time"], step=60)
        idx = countries.index(d["country"]) if d["country"] in countries else 0
        c8, c9 = st.columns(2)
        country_sel = c8.selectbox("Country *", countries, index=idx)
        new_country = c9.text_input("Country not in the list? Type it here")
        st.markdown('**Optional business inputs** <span class="pill warn">not in original dataset</span>', unsafe_allow_html=True)
        c10, c11 = st.columns(2)
        status = c10.selectbox("Order Status", list(config.STATUSES), index=list(config.STATUSES).index(d["status"]),
                               help="Original data derives this from the invoice prefix 'C' (cancelled).")
        discount = c11.number_input("Discount (%)", min_value=0.0, max_value=100.0, value=float(d["discount"]), step=0.5)
        submitted = st.form_submit_button(submit_label, type="primary")
    raw = dict(invoice_no=invoice_no, stock_code=stock_code, description=description, quantity=quantity,
               unit_price=price, invoice_date=datetime.combine(inv_date, inv_time), customer_id=customer,
               country=new_country.strip() or country_sel, order_status=status, discount_pct=discount)
    return submitted, raw


def country_list():
    base = sorted(data["country"].astype(str).unique()) if has_data else []
    return base or ["United Kingdom"]


def page_orders():
    header("Order & Transaction Management", "Browse, edit and delete stored transactions (full CRUD on the database)")
    if not has_data:
        st.warning("No transactions stored yet.")
        return
    c1, c2, c3 = st.columns([2, 2, 1])
    inv_q = c1.text_input("Search Invoice / Order ID")
    src = c2.selectbox("Source", ["All records", "Entered via app", "Original dataset"])
    limit = c3.selectbox("Rows", [200, 500, 1000, 2000], index=1)
    t = df
    if inv_q:
        t = t[t["invoice_no"].str.contains(inv_q.strip().upper(), na=False)]
    if src != "All records":
        t = t[t["source"].astype(str) == ("app" if src.startswith("Entered") else "original")]
    t = t.sort_values(["created_at", "record_id"], ascending=False).head(limit)
    shown = add_ist_columns(t)
    shown["Invoice Date (purchase)"] = shown["invoice_date"].dt.strftime("%d-%m-%Y %H:%M")
    st.dataframe(shown[["record_id", "invoice_no", "stock_code", "description", "quantity", "unit_price", "amount", "order_status",
                        "customer_id", "country", "Invoice Date (purchase)", "source", "Entered Date", "Entered Time"]].round(2), hide_index=True)
    st.caption("Sidebar filters apply. Original rows show the time they were loaded into the database, not their purchase date.")
    download("⬇️ Download filtered transactions (CSV)", df.drop(columns=["date", "month", "weekday", "hour"], errors="ignore"), "transactions_filtered.csv")

    st.markdown("---")
    st.markdown("#### ✏️ Edit or delete a record")
    rid = st.number_input("Record ID", min_value=1, step=1, value=int(t["record_id"].iloc[0]) if len(t) else 1)
    try:
        rec = repository.get_transaction(db, int(rid))
    except DatabaseError as exc:
        st.error(str(exc))
        return
    if rec is None:
        st.info("No record with that ID.")
        return
    st.caption(f"Record {rec['record_id']} · created {fmt_date(rec['created_at'])} {fmt_time(rec['created_at'])} · "
               f"last updated {fmt_date(rec['updated_at'])} {fmt_time(rec['updated_at'])}")
    submitted, raw = transaction_form(f"edit_{rid}_{rec['updated_at']}", edit_defaults(rec), country_list(), "💾 Save changes")
    if submitted:
        res = validate_transaction(raw)
        if not res.ok:
            for e in res.errors: st.error(e)
        else:
            try:
                with st.spinner("Updating…"):
                    ok = repository.update_transaction(db, int(rid), res.data)
                if ok:
                    refresh()
                    st.success(f"Record {rid} updated.")
                    st.rerun()
            except DuplicateTransactionError as exc:
                st.error(str(exc))
            except DatabaseError as exc:
                st.error(str(exc))
    with st.expander("🗑️ Delete this record"):
        st.warning(f"This permanently deletes record {rid} ({rec['invoice_no']} · {rec['description']}).")
        sure = st.checkbox("I understand this cannot be undone", key=f"del_ok_{rid}")
        if st.button("Delete record", disabled=not sure, key=f"del_{rid}"):
            try:
                if repository.delete_transaction(db, int(rid)):
                    refresh()
                    st.success(f"Record {rid} deleted.")
                    st.rerun()
            except DatabaseError as exc:
                st.error(str(exc))


# --------------------------------------------------------------------------- 6. Data entry
def page_entry():
    header("Real-Time Data Entry", "New transactions are saved permanently in the database and appear in every dashboard immediately")
    st.markdown('<span class="pill">Original Invoice Date = when the purchase happened</span> &nbsp; '
                '<span class="pill">Record Created = server timestamp when saved (UTC, shown in IST)</span>', unsafe_allow_html=True)
    st.write("")
    options = ["➕ New product"]
    lookup = {}
    if has_data:
        prod = (data.sort_values("invoice_date").groupby("stock_code").agg(description=("description", "last"), price=("unit_price", "last")))
        lookup = {f"{sc} – {r.description.title()[:50]}": (sc, r.description, float(r.price)) for sc, r in prod.head(6000).iterrows()}
        options += list(lookup)
    pick = st.selectbox("Start from an existing product (optional – autofills Product ID, name and last price)", options)
    d = edit_defaults(None)
    d["invoice_no"] = repository.next_invoice_suggestion(db)
    if pick in lookup:
        d["stock_code"], d["description"], d["unit_price"] = lookup[pick]
    submitted, raw = transaction_form(f"new_{abs(hash(pick))}", d, country_list(), "✅ Submit transaction")
    if submitted:
        res = validate_transaction(raw)
        if not res.ok:
            for e in res.errors: st.error(e)
        else:
            try:
                with st.spinner("Saving to the database…"):
                    out = repository.insert_transaction(db, res.data)
                refresh()
                amt = abs(res.data["quantity"]) * res.data["unit_price"] * (1 - res.data["discount_pct"] / 100)
                st.success("Transaction saved successfully.")
                st.toast("Saved to database", icon="✅")
                st.markdown(f"**Order ID:** {res.data['invoice_no']} &nbsp;·&nbsp; **Record ID:** {out['record_id']}  \n"
                            f"**Transaction Amount:** {an.money(amt)}  \n"
                            f"**Original Invoice Date:** {res.data['invoice_date'].strftime('%d-%m-%Y %I:%M %p')}  \n"
                            f"**Data Entered Date:** {fmt_date(out['created_at'])}  \n"
                            f"**Data Entered Time:** {fmt_time(out['created_at'])}")
            except DuplicateTransactionError as exc:
                st.error(str(exc))
            except DatabaseError as exc:
                st.error(f"Database error – nothing was saved. {exc}")
    st.markdown("#### 🕒 Recent activity")
    recent_activity_table(10)


# --------------------------------------------------------------------------- 7. Insights + statistics
def page_insights():
    header("Business Insights", "Findings and recommendations computed from the filtered data, plus statistical analysis")
    if need_data():
        return
    tab1, tab2 = st.tabs(["💡 Insights & recommendations", "📐 Statistical analysis"])
    with tab1:
        for ins in an.generate_insights(df):
            st.markdown(f'<div class="insight"><h4>{ins["title"]}</h4><div>{ins["finding"]}</div>'
                        f'<div class="rec">➜ {ins["recommendation"]}</div></div>', unsafe_allow_html=True)
            if ins["table"] is not None:
                with st.expander("Supporting data"):
                    st.dataframe(ins["table"].round(2), hide_index=True)
    with tab2:
        st.markdown("#### Descriptive statistics")
        st.dataframe(an.descriptive_stats(df).round(2), hide_index=True)
        cr = an.cancel_return_pct(df)
        a, b, c, e = st.columns(4)
        with a: kpi("Cancelled orders", f"{cr['cancelled_pct']:.2f}%", "of all orders", "red")
        with b: kpi("Returned orders", f"{cr['returned_pct']:.2f}%", "of all orders", "amber")
        with c: kpi("Cancelled lines", f"{cr['cancelled_lines_pct']:.2f}%", "of all order lines", "red")
        with e: kpi("Returned lines", f"{cr['returned_lines_pct']:.2f}%", "of all order lines", "amber")
        st.write("")
        c1, c2 = st.columns(2)
        with c1: chart(viz.correlation_heatmap(an.correlation_matrix(df)))
        with c2:
            st.markdown("##### Discount vs quantity")
            dq = an.discount_quantity(df)
            if dq["available"]:
                st.metric("Pearson correlation", f"{dq['pearson_r']:.3f}", help=f"{dq['rows']} discounted lines")
                chart(viz.discount_scatter(dq["data"]))
            else:
                unavailable("Discount–quantity relationship", dq["message"])


# --------------------------------------------------------------------------- 8. Explorer
def page_explorer():
    header("Data Explorer", "Browse the data, review data quality and see which analyses the dataset supports")
    if need_data():
        return
    t1, t2, t3 = st.tabs(["Browse data", "Data quality & cleaning", "Dataset coverage"])
    with t1:
        cols = st.multiselect("Columns", list(df.columns), default=["record_id", "invoice_no", "stock_code", "description", "quantity",
                                                                   "unit_price", "amount", "invoice_date", "customer_id", "country", "order_status"])
        st.dataframe(df[cols].head(2000), hide_index=True)
        st.caption(f"{len(df):,} rows match the filters (first 2,000 shown).")
        download("⬇️ Download filtered transactions (CSV)", df.drop(columns=["date", "month", "weekday", "hour"], errors="ignore"), "transactions_filtered.csv")
    with t2:
        if config.REPORT_FILE.exists():
            rep = json.loads(config.REPORT_FILE.read_text())
            a, b, c = st.columns(3)
            with a: kpi("Raw rows", f"{rep['rows_raw']:,}")
            with b: kpi("Clean rows", f"{rep['rows_clean']:,}", "", "teal")
            with c: kpi("Removed rows", f"{rep['rows_rejected']:,}", "every one is logged with a reason", "red")
            st.markdown("##### Missing values in the raw data")
            st.dataframe(pd.DataFrame({"column": list(rep["profile"]["missing_values"]), "missing": list(rep["profile"]["missing_values"].values())}), hide_index=True)
            st.markdown("##### Cleaning rules applied")
            st.dataframe(pd.DataFrame(rep["rules"]).rename(columns={"rule": "Rule", "rows_affected": "Rows affected"}), hide_index=True)
            st.caption("The raw Excel file is never modified; the cleaned dataset is a separate file.")
        else:
            st.info("Run `python scripts/prepare_data.py` to generate the cleaning report.")
    with t3:
        st.dataframe(pd.DataFrame([
            ("Customer ID, Order ID, Order Date, Product, Quantity, Unit Price, Country", "Available (original dataset)"),
            ("Total amount", "Calculated = |Quantity| × Unit Price × (1 − Discount%)"),
            ("Order status", "Derived (invoice prefix 'C' = Cancelled); Returned only for app-entered orders"),
            ("Discount", "Not in original data; optional input for new transactions"),
            ("Customer age / City", "Unavailable – not fabricated"),
            ("Product category", "Unavailable – not fabricated"),
            ("Payment method", "Unavailable – not fabricated"),
            ("Customer rating", "Unavailable – not fabricated"),
        ], columns=["Field", "Status"]), hide_index=True)


{PAGES[0]: page_overview, PAGES[1]: page_customers, PAGES[2]: page_sales, PAGES[3]: page_products,
 PAGES[4]: page_orders, PAGES[5]: page_entry, PAGES[6]: page_insights, PAGES[7]: page_explorer}[page]()
