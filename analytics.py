"""All analytics. Pure pandas/NumPy: takes DataFrames from the database, returns DataFrames/dicts."""
import numpy as np
import pandas as pd

import config

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def money(v, short=False) -> str:
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "–"
    if short and abs(v) >= 1_000_000:
        return f"{config.CURRENCY}{v / 1_000_000:,.2f}M"
    if short and abs(v) >= 10_000:
        return f"{config.CURRENCY}{v / 1_000:,.1f}K"
    return f"{config.CURRENCY}{v:,.2f}"


# --------------------------------------------------------------------------- prepare / filter
def prepare(df: pd.DataFrame) -> pd.DataFrame:
    """Adds amount/revenue/time columns. Revenue counts Completed orders only."""
    d = df.copy()
    d["discount_pct"] = d["discount_pct"].fillna(0.0)
    d["abs_qty"] = d["quantity"].abs()
    d["amount"] = d["abs_qty"] * d["unit_price"] * (1 - d["discount_pct"] / 100.0)
    d["revenue"] = np.where(d["order_status"] == "Completed", d["amount"], 0.0)
    d["invoice_date"] = pd.to_datetime(d["invoice_date"])
    d["date"] = d["invoice_date"].dt.normalize()
    d["month"] = d["invoice_date"].dt.to_period("M").dt.to_timestamp()
    d["weekday"] = d["invoice_date"].dt.day_name()
    d["hour"] = d["invoice_date"].dt.hour
    return d


def apply_filters(d, date_range=None, countries=None, products=None, statuses=None, customer_id=None):
    m = pd.Series(True, index=d.index)
    if date_range and date_range[0] is not None and date_range[1] is not None:
        m &= (d["date"] >= pd.Timestamp(date_range[0])) & (d["date"] <= pd.Timestamp(date_range[1]))
    if countries:
        m &= d["country"].isin(countries)
    if products:
        m &= d["description"].isin(products)
    if statuses:
        m &= d["order_status"].isin(statuses)
    if customer_id is not None:
        m &= (d["customer_id"] == customer_id).fillna(False).astype(bool)
    return d[m]


def completed(d):
    return d[d["order_status"] == "Completed"]


def with_customer(d):
    return d[d["customer_id"].notna()]


# --------------------------------------------------------------------------- KPIs
def kpis(d: pd.DataFrame) -> dict:
    c = completed(d)
    rev = float(c["revenue"].sum())
    n_completed = int(c["invoice_no"].nunique())
    per_cust = with_customer(c).groupby("customer_id")["invoice_no"].nunique()
    best = c.groupby("description")["abs_qty"].sum()
    return {
        "total_revenue": rev,
        "total_customers": int(with_customer(d)["customer_id"].nunique()),
        "total_orders": int(d["invoice_no"].nunique()),
        "total_products": int(d["stock_code"].nunique()),
        "avg_order_value": rev / n_completed if n_completed else 0.0,
        "repeat_customers": int((per_cust > 1).sum()),
        "completed_orders": n_completed,
        "cancelled_orders": int(d.loc[d["order_status"] == "Cancelled", "invoice_no"].nunique()),
        "returned_orders": int(d.loc[d["order_status"] == "Returned", "invoice_no"].nunique()),
        "best_selling_product": best.idxmax() if len(best) else "–",
        "best_selling_units": int(best.max()) if len(best) else 0,
    }


# --------------------------------------------------------------------------- customers
def customer_table(d: pd.DataFrame) -> pd.DataFrame:
    c = with_customer(completed(d))
    if c.empty:
        return pd.DataFrame()
    g = c.groupby("customer_id").agg(
        orders=("invoice_no", "nunique"), items=("abs_qty", "sum"), revenue=("revenue", "sum"),
        products=("stock_code", "nunique"), first_purchase=("invoice_date", "min"),
        last_purchase=("invoice_date", "max"), country=("country", "first"))
    g["avg_order_value"] = g["revenue"] / g["orders"]
    ref = d["invoice_date"].max().normalize() + pd.Timedelta(days=1)
    g["recency_days"] = (ref - g["last_purchase"]).dt.days
    g["share_of_revenue_pct"] = 100 * g["revenue"] / g["revenue"].sum()
    return g.reset_index().sort_values("revenue", ascending=False)


def _quintile(s: pd.Series, higher_is_better: bool) -> pd.Series:
    r = s.rank(method="first", ascending=higher_is_better)
    return pd.qcut(r, 5, labels=[1, 2, 3, 4, 5]).astype(int)


def rfm(d: pd.DataFrame) -> pd.DataFrame | None:
    """RFM scores (1-5 quintiles) + named segment. Needs >= 5 customers."""
    ct = customer_table(d)
    if len(ct) < 5:
        return None
    r = ct[["customer_id", "recency_days", "orders", "revenue"]].copy()
    r["R"] = _quintile(r["recency_days"], higher_is_better=False)
    r["F"] = _quintile(r["orders"], True)
    r["M"] = _quintile(r["revenue"], True)
    conds = [
        (r.R >= 4) & (r.F >= 4) & (r.M >= 4),
        (r.F >= 4) & (r.R >= 3),
        (r.R >= 4) & (r.F == 1),
        (r.R >= 4) & (r.F.between(2, 3)),
        (r.R <= 2) & (r.F >= 3),
        (r.R <= 2) & (r.F <= 2),
    ]
    names = ["Champions", "Loyal Customers", "New Customers", "Potential Loyalists", "At Risk", "Hibernating"]
    r["segment"] = np.select(conds, names, default="Needs Attention")
    return r.sort_values("revenue", ascending=False)


def rfm_summary(r: pd.DataFrame) -> pd.DataFrame:
    s = r.groupby("segment").agg(customers=("customer_id", "count"), revenue=("revenue", "sum"),
                                 avg_recency_days=("recency_days", "mean"), avg_orders=("orders", "mean"))
    s["revenue_share_pct"] = 100 * s["revenue"] / s["revenue"].sum()
    return s.reset_index().sort_values("revenue", ascending=False)


def repeat_analysis(d: pd.DataFrame) -> dict:
    ct = customer_table(d)
    if ct.empty:
        return {}
    rep = ct[ct["orders"] > 1]
    return {
        "customers": len(ct), "repeat": len(rep), "one_time": len(ct) - len(rep),
        "repeat_rate_pct": 100 * len(rep) / len(ct),
        "repeat_revenue_share_pct": 100 * rep["revenue"].sum() / ct["revenue"].sum(),
        "avg_orders_per_customer": float(ct["orders"].mean()),
    }


def revenue_concentration(d: pd.DataFrame) -> pd.DataFrame:
    """Cumulative revenue contribution (Pareto) over customers ranked by spend."""
    ct = customer_table(d)
    if ct.empty:
        return ct
    ct = ct.reset_index(drop=True)
    ct["customer_rank"] = ct.index + 1
    ct["customer_pct"] = 100 * ct["customer_rank"] / len(ct)
    ct["cum_revenue_pct"] = ct["share_of_revenue_pct"].cumsum()
    return ct[["customer_rank", "customer_pct", "revenue", "cum_revenue_pct"]]


def weekday_hour_orders(d: pd.DataFrame) -> pd.DataFrame:
    c = completed(d).drop_duplicates("invoice_no")
    p = c.pivot_table(index="weekday", columns="hour", values="invoice_no", aggfunc="count", fill_value=0)
    return p.reindex([w for w in WEEKDAYS if w in p.index])


def weekday_orders(d: pd.DataFrame) -> pd.DataFrame:
    c = completed(d).drop_duplicates("invoice_no")
    s = c.groupby("weekday").agg(orders=("invoice_no", "count")).reindex(WEEKDAYS).fillna(0).reset_index()
    return s


def customer_product_preferences(d: pd.DataFrame, customer_id: int, n: int = 10) -> pd.DataFrame:
    c = completed(d[d["customer_id"] == customer_id])
    return (c.groupby(["stock_code", "description"]).agg(units=("abs_qty", "sum"), spend=("revenue", "sum"))
              .sort_values("spend", ascending=False).head(n).reset_index())


# --------------------------------------------------------------------------- sales
def monthly_revenue(d: pd.DataFrame) -> pd.DataFrame:
    c = completed(d)
    m = c.groupby("month").agg(revenue=("revenue", "sum"), orders=("invoice_no", "nunique"),
                               customers=("customer_id", "nunique"), units=("abs_qty", "sum")).reset_index()
    m["avg_order_value"] = m["revenue"] / m["orders"].replace(0, np.nan)
    m["mom_growth_pct"] = m["revenue"].pct_change() * 100
    return m


def daily_sales(d: pd.DataFrame) -> pd.DataFrame:
    c = completed(d)
    return c.groupby("date").agg(revenue=("revenue", "sum"), orders=("invoice_no", "nunique")).reset_index()


def product_performance(d: pd.DataFrame) -> pd.DataFrame:
    c = completed(d)
    p = c.groupby(["stock_code", "description"]).agg(
        revenue=("revenue", "sum"), units=("abs_qty", "sum"), orders=("invoice_no", "nunique"),
        customers=("customer_id", "nunique")).reset_index()
    lost = d[d["order_status"] != "Completed"].groupby("stock_code")["abs_qty"].sum().rename("cancelled_returned_units")
    p = p.merge(lost, on="stock_code", how="outer").fillna({"cancelled_returned_units": 0})
    p["description"] = p["description"].fillna(p["stock_code"])
    for col in ("revenue", "units", "orders", "customers"):
        p[col] = p[col].fillna(0)
    sold = p["units"] + p["cancelled_returned_units"]
    p["return_rate_pct"] = np.where(sold > 0, 100 * p["cancelled_returned_units"] / sold, 0.0)
    return p.sort_values("revenue", ascending=False)


def top_products(d, n=5, by="units"):
    p = product_performance(d)
    return p.sort_values(by, ascending=False).head(n)


def lowest_products(d, n=10, min_orders=1):
    p = product_performance(d)
    p = p[(p["revenue"] > 0) & (p["orders"] >= min_orders)]
    return p.sort_values("revenue").head(n)


def country_revenue(d: pd.DataFrame) -> pd.DataFrame:
    c = completed(d)
    return (c.groupby("country").agg(revenue=("revenue", "sum"), orders=("invoice_no", "nunique"),
                                     customers=("customer_id", "nunique"))
              .reset_index().sort_values("revenue", ascending=False))


def status_distribution(d: pd.DataFrame) -> pd.DataFrame:
    s = d.groupby("order_status").agg(orders=("invoice_no", "nunique"), lines=("record_id", "count"),
                                      value=("amount", "sum")).reset_index()
    s["orders_pct"] = 100 * s["orders"] / s["orders"].sum() if len(s) else 0
    return s


def return_analysis(d: pd.DataFrame, n: int = 10) -> dict:
    bad = d[d["order_status"] != "Completed"]
    by_product = (bad.groupby(["stock_code", "description"]).agg(units=("abs_qty", "sum"), value=("amount", "sum"),
                                                                 orders=("invoice_no", "nunique"))
                     .sort_values("units", ascending=False).head(n).reset_index())
    by_month = bad.groupby("month").agg(orders=("invoice_no", "nunique"), value=("amount", "sum")).reset_index()
    by_country = bad.groupby("country").agg(orders=("invoice_no", "nunique"), value=("amount", "sum")).reset_index()
    return {"by_product": by_product, "by_month": by_month, "by_country": by_country}


def cancel_return_pct(d: pd.DataFrame) -> dict:
    n = d["invoice_no"].nunique()
    if not n:
        return {"cancelled_pct": 0.0, "returned_pct": 0.0, "cancelled_lines_pct": 0.0, "returned_lines_pct": 0.0}
    lines = len(d)
    return {
        "cancelled_pct": 100 * d.loc[d.order_status == "Cancelled", "invoice_no"].nunique() / n,
        "returned_pct": 100 * d.loc[d.order_status == "Returned", "invoice_no"].nunique() / n,
        "cancelled_lines_pct": 100 * (d.order_status == "Cancelled").sum() / lines,
        "returned_lines_pct": 100 * (d.order_status == "Returned").sum() / lines,
    }


# --------------------------------------------------------------------------- statistics
def order_values(d: pd.DataFrame) -> pd.Series:
    c = completed(d)
    return c.groupby("invoice_no")["revenue"].sum()


def descriptive_stats(d: pd.DataFrame) -> pd.DataFrame:
    ov = order_values(d)
    cs = customer_table(d)
    qty = completed(d)["abs_qty"]
    rows = []

    def add(name, s, decimals=2):
        if len(s) == 0:
            return
        mode = s.round(decimals).mode()
        rows.append({"Measure": name, "Mean": s.mean(), "Median": s.median(),
                     "Mode": mode.iloc[0] if len(mode) else np.nan, "Std. deviation": s.std(),
                     "Min": s.min(), "Max": s.max(), "Count": int(len(s))})
    add("Order value", ov)
    if not cs.empty:
        add("Customer total spending", cs["revenue"])
    add("Line quantity (units)", qty.astype(float), 0)
    return pd.DataFrame(rows)


def discount_quantity(d: pd.DataFrame, min_rows: int = 30) -> dict:
    """Only rows entered through the app can carry a discount; original data has none."""
    x = completed(d)
    x = x[x["discount_pct"] > 0]
    if len(x) < min_rows or x["discount_pct"].nunique() < 2:
        return {"available": False, "rows": int(len(x)),
                "message": f"Discount data is not available for the original dataset. Only {len(x)} discounted "
                           f"transaction(s) exist (need at least {min_rows} with varying discounts)."}
    corr = float(x["discount_pct"].corr(x["abs_qty"]))
    return {"available": True, "rows": int(len(x)), "pearson_r": corr, "data": x[["discount_pct", "abs_qty"]]}


def correlation_matrix(d: pd.DataFrame) -> pd.DataFrame | None:
    ct = customer_table(d)
    if len(ct) < 3:
        return None
    cols = {"orders": "Orders", "items": "Items bought", "revenue": "Revenue", "products": "Distinct products",
            "avg_order_value": "Avg order value", "recency_days": "Recency (days)"}
    return ct[list(cols)].rename(columns=cols).corr()


# --------------------------------------------------------------------------- insights
def generate_insights(d: pd.DataFrame) -> list[dict]:
    """Every sentence is computed from the filtered data - nothing is hard-coded."""
    out = []
    c = completed(d)
    if c.empty:
        return out
    total = c["revenue"].sum()

    p = product_performance(d)
    top = p.head(5)
    share = 100 * top["revenue"].sum() / total
    out.append({"title": "Products to promote",
                "finding": f"The top 5 products by revenue ({', '.join(top['description'].str.title().head(3))} and 2 more) "
                           f"generate {share:.1f}% of revenue. Best seller by revenue: {top.iloc[0]['description'].title()} "
                           f"({money(top.iloc[0]['revenue'], True)}).",
                "recommendation": "Feature these products in campaigns, bundles and homepage placement, and keep them in stock.",
                "table": top[["description", "revenue", "units", "return_rate_pct"]]})

    ctry = country_revenue(d)
    lead = ctry.iloc[0]
    txt = f"{lead['country']} leads with {money(lead['revenue'], True)} ({100 * lead['revenue'] / total:.1f}% of revenue)."
    rec = "Protect the core market."
    if len(ctry) > 1:
        o = ctry[ctry["country"] != lead["country"]].iloc[0]
        txt += f" Largest other market: {o['country']} ({money(o['revenue'], True)}, {int(o['customers'])} customers)."
        rec = f"Protect {lead['country']}, and test targeted promotions in {o['country']} and other emerging markets to reduce dependence on one country."
    out.append({"title": "Highest-revenue countries", "finding": txt, "recommendation": rec, "table": ctry.head(5)})

    ct = customer_table(d)
    if not ct.empty:
        top10 = ct.head(10)
        t10 = 100 * top10["revenue"].sum() / ct["revenue"].sum()
        out.append({"title": "Customers contributing the most revenue",
                    "finding": f"The top 10 identified customers contribute {t10:.1f}% of identified-customer revenue; "
                               f"the #1 customer ({int(top10.iloc[0]['customer_id'])}) alone contributes {top10.iloc[0]['share_of_revenue_pct']:.1f}%.",
                    "recommendation": "Create a VIP/wholesale programme (dedicated support, early access, volume pricing) for these accounts.",
                    "table": top10[["customer_id", "orders", "revenue", "share_of_revenue_pct"]]})
        ra = repeat_analysis(d)
        out.append({"title": "Improving repeat purchases",
                    "finding": f"{ra['repeat_rate_pct']:.1f}% of customers ({ra['repeat']:,} of {ra['customers']:,}) bought more than once and "
                               f"generate {ra['repeat_revenue_share_pct']:.1f}% of revenue. {ra['one_time']:,} customers bought only once.",
                    "recommendation": "Send a post-purchase follow-up (e.g. a second-order incentive) to one-time buyers, and re-engage 'At Risk' RFM customers.",
                    "table": None})

    cr = cancel_return_pct(d)
    rp = return_analysis(d, 5)["by_product"]
    if len(rp):
        names = ", ".join(rp["description"].str.title().head(3))
        out.append({"title": "Reducing product returns / cancellations",
                    "finding": (f"{cr['cancelled_pct']:.1f}% of orders are cancelled" + (f" and {cr['returned_pct']:.1f}% returned. " if cr["returned_pct"] else
                                " (the original data cannot separate returns from cancellations). ")) +
                               f"Most cancelled/returned units: {names}.",
                    "recommendation": "Audit descriptions, photos and quality for these products, and check whether bulk-order cancellations cluster around specific months.",
                    "table": rp})
    else:
        out.append({"title": "Reducing product returns / cancellations",
                    "finding": "No cancelled or returned orders in the current selection.",
                    "recommendation": "Keep monitoring return rates as new orders are entered.", "table": None})

    low = lowest_products(d, 5)
    if len(low):
        pos = p.loc[p["revenue"] > 0, "revenue"]
        n_bottom = int((pos <= pos.quantile(0.1)).sum())
        out.append({"title": "Poorly performing products",
                    "finding": f"{n_bottom:,} products fall in the bottom 10% of revenue (among products with sales). "
                               f"Lowest earners: {', '.join(low['description'].str.title().head(3))} (each < {money(low['revenue'].max())}).",
                    "recommendation": "Review for discounting, bundling or range rationalisation instead of restocking.",
                    "table": low[["description", "revenue", "units"]]})
    return out


# --------------------------------------------------------------------------- downloadable reports
def sales_summary_report(d: pd.DataFrame) -> pd.DataFrame:
    return _round(monthly_revenue(d).assign(month=lambda x: x["month"].dt.strftime("%Y-%m")))


def customer_report(d: pd.DataFrame) -> pd.DataFrame:
    ct = customer_table(d)
    r = rfm(d)
    if ct.empty:
        return ct
    if r is not None:
        ct = ct.merge(r[["customer_id", "R", "F", "M", "segment"]], on="customer_id", how="left")
    return _round(ct)


def product_report(d: pd.DataFrame) -> pd.DataFrame:
    return _round(product_performance(d))


def _round(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    num = df.select_dtypes("number").columns
    df[num] = df[num].round(2)
    return df


def to_csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8")
