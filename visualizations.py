"""Plotly figure builders. They only draw; all numbers come from analytics.py."""
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

import config

NAVY, BLUE, TEAL, AMBER, RED, GREY = "#0B1F3A", "#2F6FED", "#14B8A6", "#F59E0B", "#EF4444", "#94A3B8"
PALETTE = [BLUE, NAVY, TEAL, AMBER, "#8B5CF6", RED, GREY]
STATUS_COLORS = {"Completed": TEAL, "Cancelled": RED, "Returned": AMBER}
CUR = config.CURRENCY


def _style(fig, title, height=380, legend=True):
    fig.update_layout(
        title=dict(text=title, font=dict(size=16, color=NAVY)), height=height, template="plotly_white",
        font=dict(family="Inter, Segoe UI, sans-serif", size=12, color="#334155"),
        margin=dict(l=10, r=10, t=55, b=10), showlegend=legend, colorway=PALETTE,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        hoverlabel=dict(bgcolor="white", font_size=12),
    )
    return fig


def empty_figure(message="No data for the current filters"):
    fig = go.Figure()
    fig.add_annotation(text=message, showarrow=False, font=dict(size=14, color=GREY))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return _style(fig, "", 300, False)


def _short(s, n=32):
    s = str(s).title()
    return s if len(s) <= n else s[: n - 1] + "…"


def top_products_bar(p: pd.DataFrame, by="units", title=None):
    if p.empty:
        return empty_figure()
    p = p.copy()
    p["label"] = p["description"].map(_short)
    lab = "Units sold" if by == "units" else f"Revenue ({CUR})"
    fig = px.bar(p.iloc[::-1], x=by, y="label", orientation="h", color_discrete_sequence=[BLUE],
                 hover_data={"label": False, "revenue": ":,.2f", "units": ":,", "orders": ":,"},
                 labels={by: lab, "label": ""}, text=by)
    fig.update_traces(texttemplate="%{text:,.0f}", textposition="outside", cliponaxis=False)
    return _style(fig, title or "Top 5 best-selling products", 360, False)


def monthly_revenue_line(m: pd.DataFrame):
    if m.empty:
        return empty_figure()
    fig = go.Figure()
    fig.add_bar(x=m["month"], y=m["orders"], name="Orders", marker_color="#DBEAFE", yaxis="y2",
                hovertemplate="%{x|%b %Y}<br>Orders: %{y:,}<extra></extra>")
    fig.add_scatter(x=m["month"], y=m["revenue"], name=f"Revenue ({CUR})", mode="lines+markers",
                    line=dict(color=BLUE, width=3), hovertemplate="%{x|%b %Y}<br>Revenue: " + CUR + "%{y:,.0f}<extra></extra>")
    fig.update_layout(yaxis=dict(title=f"Revenue ({CUR})", tickprefix=CUR), yaxis2=dict(overlaying="y", side="right", showgrid=False, title="Orders"),
                      legend=dict(orientation="h", y=1.1, x=0))
    return _style(fig, "Monthly revenue growth", 380)


def daily_sales_line(dd: pd.DataFrame):
    if dd.empty:
        return empty_figure()
    dd = dd.copy()
    dd["rolling_7d"] = dd["revenue"].rolling(7, min_periods=1).mean()
    fig = go.Figure()
    fig.add_scatter(x=dd["date"], y=dd["revenue"], name="Daily revenue", mode="lines", line=dict(color="#93C5FD", width=1.5))
    fig.add_scatter(x=dd["date"], y=dd["rolling_7d"], name="7-day average", mode="lines", line=dict(color=NAVY, width=3))
    fig.update_layout(yaxis=dict(tickprefix=CUR), legend=dict(orientation="h", y=1.1, x=0))
    return _style(fig, "Daily sales trend", 360)


def country_bar(c: pd.DataFrame, n=10):
    if c.empty:
        return empty_figure()
    c = c.head(n)
    fig = px.bar(c.iloc[::-1], x="revenue", y="country", orientation="h", color_discrete_sequence=[NAVY],
                 hover_data={"orders": ":,", "customers": ":,"}, labels={"revenue": f"Revenue ({CUR})", "country": ""})
    return _style(fig, f"Country-wise sales (top {len(c)})", 380, False)


def country_map(c: pd.DataFrame):
    if c.empty:
        return empty_figure()
    fig = px.choropleth(c, locations="country", locationmode="country names", color="revenue",
                        color_continuous_scale=["#DBEAFE", BLUE, NAVY], labels={"revenue": f"Revenue ({CUR})"})
    fig.update_layout(coloraxis_colorbar=dict(title=""), geo=dict(showframe=False, bgcolor="rgba(0,0,0,0)"))
    return _style(fig, "Revenue by country (map)", 380, False)


def status_donut(s: pd.DataFrame):
    if s.empty:
        return empty_figure()
    fig = px.pie(s, names="order_status", values="orders", hole=0.55, color="order_status", color_discrete_map=STATUS_COLORS)
    fig.update_traces(textinfo="percent+label", hovertemplate="%{label}<br>%{value:,} orders (%{percent})<extra></extra>")
    return _style(fig, "Order status distribution", 360)


def quantity_hist(d: pd.DataFrame):
    q = d.loc[d["order_status"] == "Completed", "abs_qty"]
    if q.empty:
        return empty_figure()
    cap = q.quantile(0.99)
    fig = px.histogram(q[q <= cap], nbins=40, color_discrete_sequence=[BLUE], labels={"value": "Quantity per line"})
    fig.update_layout(xaxis_title="Quantity per order line", yaxis_title="Lines", bargap=0.05)
    return _style(fig, f"Quantity distribution (99th percentile cap: {cap:,.0f} units)", 360, False)


def customer_scatter(ct: pd.DataFrame, rfm_df: pd.DataFrame | None = None):
    if ct.empty:
        return empty_figure()
    x = ct.copy()
    color = None
    if rfm_df is not None:
        x = x.merge(rfm_df[["customer_id", "segment"]], on="customer_id", how="left")
        color = "segment"
    fig = px.scatter(x, x="orders", y="revenue", size="items", color=color, size_max=28, opacity=0.7, log_x=True, log_y=True,
                     hover_data={"customer_id": True, "orders": True, "revenue": ":,.2f", "items": ":,"},
                     labels={"orders": "Orders (log)", "revenue": f"Revenue ({CUR}, log)"})
    return _style(fig, "Customer purchase behaviour: orders vs revenue (bubble = items)", 440)


def correlation_heatmap(corr: pd.DataFrame | None):
    if corr is None or corr.empty:
        return empty_figure("Not enough customers for a correlation matrix")
    fig = px.imshow(corr.round(2), text_auto=True, color_continuous_scale="RdBu_r", zmin=-1, zmax=1, aspect="auto")
    return _style(fig, "Correlation of customer-level numerical variables", 420, False)


def rfm_segment_bar(s: pd.DataFrame):
    if s.empty:
        return empty_figure()
    fig = px.bar(s, x="segment", y="customers", color="segment", color_discrete_sequence=PALETTE,
                 hover_data={"revenue": ":,.0f", "revenue_share_pct": ":.1f"}, labels={"segment": "", "customers": "Customers"})
    return _style(fig, "RFM customer segments", 380, False)


def pareto_chart(c: pd.DataFrame):
    if c.empty:
        return empty_figure()
    step = max(len(c) // 400, 1)
    c = c.iloc[::step]
    fig = px.area(c, x="customer_pct", y="cum_revenue_pct", color_discrete_sequence=[BLUE],
                  labels={"customer_pct": "% of customers (ranked by spend)", "cum_revenue_pct": "Cumulative % of revenue"})
    fig.add_hline(y=80, line_dash="dot", line_color=GREY)
    return _style(fig, "Customer revenue contribution (Pareto)", 380, False)


def orders_per_customer_hist(ct: pd.DataFrame):
    if ct.empty:
        return empty_figure()
    fig = px.histogram(ct[ct["orders"] <= ct["orders"].quantile(0.99)], x="orders", color_discrete_sequence=[TEAL],
                       labels={"orders": "Orders per customer"})
    fig.update_layout(yaxis_title="Customers", bargap=0.05)
    return _style(fig, "Customer purchase frequency", 360, False)


def weekday_hour_heatmap(p: pd.DataFrame):
    if p.empty:
        return empty_figure()
    fig = px.imshow(p, aspect="auto", color_continuous_scale=["#EFF6FF", BLUE, NAVY], labels=dict(x="Hour of day", y="", color="Orders"))
    return _style(fig, "When customers order (orders by weekday and hour)", 360, False)


def weekday_bar(w: pd.DataFrame):
    if w.empty:
        return empty_figure()
    fig = px.bar(w, x="weekday", y="orders", color_discrete_sequence=[NAVY], labels={"weekday": "", "orders": "Orders"})
    return _style(fig, "Orders by day of week", 340, False)


def product_revenue_bar(p: pd.DataFrame, n=15):
    return top_products_bar(p.head(n), by="revenue", title=f"Product-wise revenue (top {min(n, len(p))})")


def discount_scatter(x: pd.DataFrame):
    fig = px.scatter(x, x="discount_pct", y="abs_qty", color_discrete_sequence=[BLUE],
                     labels={"discount_pct": "Discount (%)", "abs_qty": "Quantity"})
    if len(x) > 2 and x["discount_pct"].nunique() > 1:
        slope, intercept = np.polyfit(x["discount_pct"], x["abs_qty"], 1)
        xs = np.array([x["discount_pct"].min(), x["discount_pct"].max()])
        fig.add_scatter(x=xs, y=slope * xs + intercept, mode="lines", name="Linear fit", line=dict(color=NAVY, dash="dash"))
    return _style(fig, "Discount vs quantity", 360, False)


def return_bar(r: pd.DataFrame):
    if r.empty:
        return empty_figure("No cancelled or returned items")
    r = r.copy()
    r["label"] = r["description"].map(_short)
    fig = px.bar(r.iloc[::-1], x="units", y="label", orientation="h", color_discrete_sequence=[RED], labels={"units": "Units cancelled / returned", "label": ""})
    return _style(fig, "Products with the most cancelled / returned units", 380, False)


def monthly_growth_bar(m: pd.DataFrame):
    m = m.dropna(subset=["mom_growth_pct"])
    if m.empty:
        return empty_figure()
    fig = px.bar(m, x="month", y="mom_growth_pct", color=np.where(m["mom_growth_pct"] >= 0, "Growth", "Decline"),
                 color_discrete_map={"Growth": TEAL, "Decline": RED}, labels={"mom_growth_pct": "MoM change (%)", "month": ""})
    return _style(fig, "Month-over-month revenue change", 340, False)
