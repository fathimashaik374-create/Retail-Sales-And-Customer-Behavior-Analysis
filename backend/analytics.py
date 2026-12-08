"""Modules 2, 3, 4, 6, 8: SQL-backed retail analytics engine with dynamic filtering."""
from datetime import date, datetime
from decimal import Decimal
import numpy as np
import pandas as pd
from backend.db import query_all


def clean_for_json(obj):
    """Recursively convert NumPy/Pandas/Decimal/Date types into JSON-safe native Python types."""
    if isinstance(obj, dict):
        return {str(k): clean_for_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [clean_for_json(v) for v in obj]
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        val = float(obj)
        return None if (np.isnan(val) or np.isinf(val)) else val
    if isinstance(obj, float):
        return None if (np.isnan(obj) or np.isinf(obj)) else obj
    if isinstance(obj, (pd.Timestamp, datetime, date)):
        return obj.strftime("%Y-%m-%d")
    if isinstance(obj, np.ndarray):
        return [clean_for_json(v) for v in obj.tolist()]
    if pd.isna(obj) if not isinstance(obj, (str, bytes, bool)) else False:
        return None
    return obj


def parse_filters(args):
    """Extract standardized Module 8 interactive filter parameters from request args."""
    def _norm(val):
        if val is None:
            return None
        s = str(val).strip()
        if s == "" or s.upper() == "ALL":
            return None
        return s

    return {
        "start_date": _norm(args.get("start_date")),
        "end_date": _norm(args.get("end_date")),
        "category": _norm(args.get("category")),
        "customer_id": _norm(args.get("customer_id")),
        "region": _norm(args.get("region")),
        "payment_method": _norm(args.get("payment_method")),
    }


def _build_where_clause(filters):
    """Build parameterized SQL WHERE clause for the 4-table retail join."""
    clauses = ["1=1"]
    params = []
    if filters.get("start_date"):
        clauses.append("o.order_date >= %s")
        params.append(filters["start_date"])
    if filters.get("end_date"):
        clauses.append("o.order_date <= %s")
        params.append(filters["end_date"])
    if filters.get("category"):
        clauses.append("p.category = %s")
        params.append(filters["category"])
    if filters.get("customer_id"):
        clauses.append("c.customer_id = %s")
        params.append(filters["customer_id"])
    if filters.get("region"):
        clauses.append("o.region = %s")
        params.append(filters["region"])
    if filters.get("payment_method"):
        clauses.append("o.payment_method = %s")
        params.append(filters["payment_method"])
    return " AND ".join(clauses), tuple(params)


def get_filter_options():
    """Return dynamic dropdown options and date bounds from MySQL."""
    categories = [r["category"] for r in query_all("SELECT DISTINCT category FROM Products ORDER BY category")]
    regions = [r["region"] for r in query_all("SELECT DISTINCT region FROM Orders ORDER BY region")]
    payment_methods = [
        r["payment_method"] for r in query_all("SELECT DISTINCT payment_method FROM Orders ORDER BY payment_method")
    ]
    customers = query_all(
        "SELECT customer_id, customer_name FROM Customers ORDER BY customer_id"
    )
    products = query_all(
        "SELECT product_id, product_name, category FROM Products ORDER BY product_name"
    )
    bounds = query_all("SELECT MIN(order_date) AS min_date, MAX(order_date) AS max_date FROM Orders")
    min_date = bounds[0]["min_date"].strftime("%Y-%m-%d") if bounds and bounds[0]["min_date"] else ""
    max_date = bounds[0]["max_date"].strftime("%Y-%m-%d") if bounds and bounds[0]["max_date"] else ""

    return clean_for_json(
        {
            "categories": categories,
            "regions": regions,
            "payment_methods": payment_methods,
            "customers": customers,
            "products": products,
            "min_date": min_date,
            "max_date": max_date,
        }
    )


def fetch_transactions_df(filters):
    """Execute SQL join across Customers, Products, Orders, OrderItems with active filters."""
    where_sql, params = _build_where_clause(filters)
    sql = f"""
        SELECT
            o.order_id,
            o.order_date,
            c.customer_id,
            c.customer_name,
            c.email,
            c.city,
            c.registration_date,
            p.product_id,
            p.product_name,
            p.category,
            oi.item_id,
            oi.quantity,
            oi.unit_price,
            oi.discount,
            ROUND(oi.quantity * oi.unit_price * (1 - oi.discount), 2) AS total_amount,
            o.region,
            o.payment_method
        FROM OrderItems oi
        INNER JOIN Orders o ON oi.order_id = o.order_id
        INNER JOIN Customers c ON o.customer_id = c.customer_id
        INNER JOIN Products p ON oi.product_id = p.product_id
        WHERE {where_sql}
        ORDER BY o.order_date ASC, o.order_id ASC
    """
    rows = query_all(sql, params)
    if not rows:
        return pd.DataFrame(
            columns=[
                "order_id", "order_date", "customer_id", "customer_name", "email",
                "city", "registration_date", "product_id", "product_name", "category",
                "item_id", "quantity", "unit_price", "discount", "total_amount",
                "region", "payment_method",
            ]
        )

    df = pd.DataFrame(rows)
    df["order_date"] = pd.to_datetime(df["order_date"])
    df["registration_date"] = pd.to_datetime(df["registration_date"])
    df["quantity"] = df["quantity"].astype(int)
    df["unit_price"] = df["unit_price"].astype(float)
    df["discount"] = df["discount"].astype(float)
    df["total_amount"] = df["total_amount"].astype(float)
    return df


def _empty_kpis():
    return {
        "total_revenue": 0.0,
        "total_orders": 0,
        "total_customers": 0,
        "total_products": 0,
        "avg_order_value": 0.0,
        "total_quantity": 0,
    }


def get_dashboard_data(filters):
    """Module 2: Main Dashboard KPIs, trends, category/product breakdown, and recent orders."""
    df = fetch_transactions_df(filters)
    if df.empty:
        return clean_for_json(
            {
                "kpis": _empty_kpis(),
                "monthly_trend": [],
                "category_sales": [],
                "top_products": [],
                "region_sales": [],
                "payment_sales": [],
                "recent_orders": [],
            }
        )

    total_revenue = round(float(df["total_amount"].sum()), 2)
    total_orders = int(df["order_id"].nunique())
    total_customers = int(df["customer_id"].nunique())
    total_products = int(df["product_id"].nunique())
    avg_order_value = round(total_revenue / total_orders, 2) if total_orders > 0 else 0.0
    total_quantity = int(df["quantity"].sum())

    # Monthly sales trend
    df["month"] = df["order_date"].dt.to_period("M").astype(str)
    monthly = (
        df.groupby("month", as_index=False)
        .agg({"total_amount": "sum", "order_id": "nunique", "quantity": "sum"})
        .sort_values("month")
    )
    monthly.columns = ["month", "revenue", "orders", "quantity"]
    monthly["revenue"] = monthly["revenue"].round(2)
    monthly["aov"] = (monthly["revenue"] / monthly["orders"].replace(0, np.nan)).fillna(0).round(2)

    # Category-wise sales
    cat_df = (
        df.groupby("category", as_index=False)
        .agg({"total_amount": "sum", "order_id": "nunique", "quantity": "sum"})
        .sort_values("total_amount", ascending=False)
    )
    cat_df.columns = ["category", "revenue", "orders", "quantity"]
    cat_df["revenue"] = cat_df["revenue"].round(2)
    cat_df["share_pct"] = ((cat_df["revenue"] / max(total_revenue, 1e-9)) * 100).round(2)

    # Top 10 selling products
    prod_df = (
        df.groupby(["product_id", "product_name", "category"], as_index=False)
        .agg({"total_amount": "sum", "quantity": "sum", "order_id": "nunique"})
        .sort_values("total_amount", ascending=False)
        .head(10)
    )
    prod_df.columns = ["product_id", "product_name", "category", "revenue", "quantity", "orders"]
    prod_df["revenue"] = prod_df["revenue"].round(2)

    # Region & Payment breakdown
    reg_df = (
        df.groupby("region", as_index=False)
        .agg({"total_amount": "sum", "order_id": "nunique"})
        .sort_values("total_amount", ascending=False)
    )
    reg_df.columns = ["region", "revenue", "orders"]
    reg_df["revenue"] = reg_df["revenue"].round(2)

    pay_df = (
        df.groupby("payment_method", as_index=False)
        .agg({"total_amount": "sum", "order_id": "nunique"})
        .sort_values("total_amount", ascending=False)
    )
    pay_df.columns = ["payment_method", "revenue", "orders"]
    pay_df["revenue"] = pay_df["revenue"].round(2)

    # Recent 15 orders aggregated at order level
    recent_df = (
        df.groupby(["order_id", "order_date", "customer_id", "customer_name", "region", "payment_method"], as_index=False)
        .agg(
            {
                "total_amount": "sum",
                "quantity": "sum",
                "category": lambda s: ", ".join(sorted(set(s))),
            }
        )
        .sort_values(["order_date", "order_id"], ascending=[False, False])
        .head(15)
    )
    recent_df["order_date"] = recent_df["order_date"].dt.strftime("%Y-%m-%d")
    recent_df["total_amount"] = recent_df["total_amount"].round(2)

    return clean_for_json(
        {
            "kpis": {
                "total_revenue": total_revenue,
                "total_orders": total_orders,
                "total_customers": total_customers,
                "total_products": total_products,
                "avg_order_value": avg_order_value,
                "total_quantity": total_quantity,
            },
            "monthly_trend": monthly.to_dict(orient="records"),
            "category_sales": cat_df.to_dict(orient="records"),
            "top_products": prod_df.to_dict(orient="records"),
            "region_sales": reg_df.to_dict(orient="records"),
            "payment_sales": pay_df.to_dict(orient="records"),
            "recent_orders": recent_df.to_dict(orient="records"),
        }
    )


def get_sales_analysis(filters, granularity="monthly"):
    """Module 3: Daily, Weekly, Monthly, Yearly sales analysis, growth comparison & breakdowns."""
    df = fetch_transactions_df(filters)
    if df.empty:
        return clean_for_json(
            {
                "granularity": granularity,
                "time_series": [],
                "growth_summary": {},
                "product_sales": [],
                "region_sales": [],
                "category_sales": [],
                "yearly_comparison": [],
            }
        )

    gran = (granularity or "monthly").lower()
    if gran == "daily":
        df["period"] = df["order_date"].dt.strftime("%Y-%m-%d")
    elif gran == "weekly":
        df["period"] = df["order_date"].dt.to_period("W").apply(lambda p: p.start_time.strftime("%Y-%m-%d"))
    elif gran == "yearly":
        df["period"] = df["order_date"].dt.strftime("%Y")
    else:
        gran = "monthly"
        df["period"] = df["order_date"].dt.to_period("M").astype(str)

    ts = (
        df.groupby("period", as_index=False)
        .agg({"total_amount": "sum", "order_id": "nunique", "quantity": "sum"})
        .sort_values("period")
        .reset_index(drop=True)
    )
    ts.columns = ["period", "revenue", "orders", "quantity"]
    ts["revenue"] = ts["revenue"].round(2)
    ts["avg_order_value"] = (ts["revenue"] / ts["orders"].replace(0, np.nan)).fillna(0).round(2)
    ts["growth_pct"] = (ts["revenue"].pct_change() * 100.0).replace([np.inf, -np.inf], np.nan).fillna(0.0).round(2)
    ts["moving_avg"] = ts["revenue"].rolling(window=min(3, len(ts)), min_periods=1).mean().round(2)

    # Yearly comparison
    df["year"] = df["order_date"].dt.strftime("%Y")
    df["month_num"] = df["order_date"].dt.month
    yearly_df = (
        df.groupby(["year", "month_num"], as_index=False)
        .agg({"total_amount": "sum", "order_id": "nunique"})
        .sort_values(["year", "month_num"])
    )
    yearly_df.columns = ["year", "month_num", "revenue", "orders"]
    yearly_df["revenue"] = yearly_df["revenue"].round(2)

    best_row = ts.loc[ts["revenue"].idxmax()]
    non_first_growth = ts["growth_pct"].iloc[1:] if len(ts) > 1 else ts["growth_pct"]
    latest_growth = float(ts["growth_pct"].iloc[-1]) if len(ts) > 1 else 0.0

    # First-half vs Second-half comparison
    mid = max(1, len(ts) // 2)
    first_half_rev = float(ts["revenue"].iloc[:mid].sum())
    second_half_rev = float(ts["revenue"].iloc[mid:].sum()) if len(ts) > 1 else first_half_rev
    half_growth_pct = round(((second_half_rev - first_half_rev) / first_half_rev) * 100.0, 2) if first_half_rev > 0 else 0.0

    total_rev = float(df["total_amount"].sum())

    # Product-wise sales
    prod_df = (
        df.groupby(["product_id", "product_name", "category"], as_index=False)
        .agg({"total_amount": "sum", "quantity": "sum", "order_id": "nunique", "discount": "mean"})
        .sort_values("total_amount", ascending=False)
    )
    prod_df.columns = ["product_id", "product_name", "category", "revenue", "quantity", "orders", "avg_discount"]
    prod_df["revenue"] = prod_df["revenue"].round(2)
    prod_df["avg_discount"] = (prod_df["avg_discount"] * 100).round(2)

    # Region-wise sales
    reg_df = (
        df.groupby("region", as_index=False)
        .agg({"total_amount": "sum", "order_id": "nunique", "quantity": "sum"})
        .sort_values("total_amount", ascending=False)
    )
    reg_df.columns = ["region", "revenue", "orders", "quantity"]
    reg_df["revenue"] = reg_df["revenue"].round(2)
    reg_df["aov"] = (reg_df["revenue"] / reg_df["orders"].replace(0, np.nan)).fillna(0).round(2)
    reg_df["share_pct"] = ((reg_df["revenue"] / max(total_rev, 1e-9)) * 100).round(2)

    # Category-wise sales
    cat_df = (
        df.groupby("category", as_index=False)
        .agg({"total_amount": "sum", "order_id": "nunique", "quantity": "sum"})
        .sort_values("total_amount", ascending=False)
    )
    cat_df.columns = ["category", "revenue", "orders", "quantity"]
    cat_df["revenue"] = cat_df["revenue"].round(2)
    cat_df["aov"] = (cat_df["revenue"] / cat_df["orders"].replace(0, np.nan)).fillna(0).round(2)
    cat_df["share_pct"] = ((cat_df["revenue"] / max(total_rev, 1e-9)) * 100).round(2)

    return clean_for_json(
        {
            "granularity": gran,
            "time_series": ts.to_dict(orient="records"),
            "growth_summary": {
                "total_revenue": round(total_rev, 2),
                "total_orders": int(df["order_id"].nunique()),
                "latest_growth_pct": round(latest_growth, 2),
                "avg_period_growth_pct": round(float(non_first_growth.mean()), 2) if len(non_first_growth) else 0.0,
                "half_period_growth_pct": half_growth_pct,
                "best_period": str(best_row["period"]),
                "best_period_revenue": round(float(best_row["revenue"]), 2),
            },
            "yearly_comparison": yearly_df.to_dict(orient="records"),
            "product_sales": prod_df.to_dict(orient="records"),
            "region_sales": reg_df.to_dict(orient="records"),
            "category_sales": cat_df.to_dict(orient="records"),
        }
    )


def compute_rfm_table(df):
    """Compute Recency, Frequency, Monetary scores, RFM Segment, and CLV per customer."""
    if df.empty:
        return pd.DataFrame()

    ref_date = df["order_date"].max() + pd.Timedelta(days=1)
    rfm = df.groupby(["customer_id", "customer_name", "city"], as_index=False).agg(
        {
            "order_date": ["min", "max"],
            "order_id": "nunique",
            "total_amount": "sum",
            "quantity": "sum",
        }
    )
    rfm.columns = [
        "customer_id", "customer_name", "city",
        "first_order", "last_order", "frequency", "monetary", "total_units",
    ]
    rfm["recency"] = (ref_date - rfm["last_order"]).dt.days.astype(int)
    rfm["monetary"] = rfm["monetary"].round(2)
    rfm["avg_order_value"] = (rfm["monetary"] / rfm["frequency"].replace(0, 1)).round(2)

    # Safe quantile scoring using rank(method='first') so ties never fail qcut
    n = len(rfm)
    if n >= 5:
        rfm["r_score"] = pd.qcut(rfm["recency"].rank(method="first"), 5, labels=[5, 4, 3, 2, 1]).astype(int)
        rfm["f_score"] = pd.qcut(rfm["frequency"].rank(method="first"), 5, labels=[1, 2, 3, 4, 5]).astype(int)
        rfm["m_score"] = pd.qcut(rfm["monetary"].rank(method="first"), 5, labels=[1, 2, 3, 4, 5]).astype(int)
    else:
        rfm["r_score"] = 3
        rfm["f_score"] = 3
        rfm["m_score"] = 3

    rfm["rfm_score"] = rfm["r_score"].astype(str) + rfm["f_score"].astype(str) + rfm["m_score"].astype(str)

    def _assign_rfm_segment(row):
        r, f, m = row["r_score"], row["f_score"], row["m_score"]
        if r >= 4 and f >= 4 and m >= 4:
            return "Champions"
        if f >= 3 and m >= 3 and r >= 3:
            return "Loyal Customers"
        if r >= 4 and f <= 2:
            return "New / Recent"
        if r <= 2 and (f >= 3 or m >= 3):
            return "At Risk"
        if r <= 2 and f <= 2:
            return "Hibernating"
        return "Potential Loyalist"

    rfm["rfm_segment"] = rfm.apply(_assign_rfm_segment, axis=1)

    # CLV Estimation: Avg Order Value * Annualized Purchase Frequency * Expected 2-Year Lifespan
    span_days = np.maximum(30.0, (df["order_date"].max() - df["order_date"].min()).days)
    annual_factor = 365.0 / span_days
    rfm["clv_estimate"] = (rfm["avg_order_value"] * (rfm["frequency"] * annual_factor) * 2.0).round(2)
    rfm["first_order"] = rfm["first_order"].dt.strftime("%Y-%m-%d")
    rfm["last_order"] = rfm["last_order"].dt.strftime("%Y-%m-%d")
    return rfm


def get_customer_analysis(filters, selected_customer_id=None):
    """Module 4: Customer behavior, New vs Returning, Frequency, Preferences, Loyalty, RFM, CLV."""
    df = fetch_transactions_df(filters)
    if df.empty:
        return clean_for_json(
            {
                "summary": {},
                "new_vs_returning_trend": [],
                "frequency_distribution": [],
                "spending_buckets": [],
                "loyalty_tiers": [],
                "category_preferences": [],
                "payment_preferences": [],
                "rfm_segments": [],
                "rfm_customers": [],
                "customer_list": [],
                "selected_customer": None,
            }
        )

    # Global first order date per customer for accurate New vs Returning classification
    first_orders = query_all("SELECT customer_id, MIN(order_date) AS global_first_order FROM Orders GROUP BY customer_id")
    first_map = {r["customer_id"]: pd.Timestamp(r["global_first_order"]) for r in first_orders}

    # Order-level table
    orders_lvl = (
        df.groupby(["order_id", "order_date", "customer_id", "customer_name", "payment_method", "region"], as_index=False)
        .agg({"total_amount": "sum", "quantity": "sum"})
        .sort_values("order_date")
    )
    orders_lvl["customer_type"] = orders_lvl.apply(
        lambda r: "New" if r["order_date"] <= first_map.get(r["customer_id"], r["order_date"]) else "Returning",
        axis=1,
    )
    orders_lvl["month"] = orders_lvl["order_date"].dt.to_period("M").astype(str)

    nvr_trend = (
        orders_lvl.groupby(["month", "customer_type"], as_index=False)
        .agg({"order_id": "nunique", "total_amount": "sum"})
        .sort_values("month")
    )
    nvr_trend.columns = ["month", "customer_type", "orders", "revenue"]
    nvr_trend["revenue"] = nvr_trend["revenue"].round(2)

    # Customer-level aggregation
    rfm = compute_rfm_table(df)
    new_cust_count = int((rfm["frequency"] == 1).sum())
    ret_cust_count = int((rfm["frequency"] > 1).sum())
    total_cust = max(1, len(rfm))

    new_rev = round(float(orders_lvl.loc[orders_lvl["customer_type"] == "New", "total_amount"].sum()), 2)
    ret_rev = round(float(orders_lvl.loc[orders_lvl["customer_type"] == "Returning", "total_amount"].sum()), 2)

    # Purchase frequency distribution
    def _freq_bin(f):
        if f == 1:
            return "1 Order"
        if f == 2:
            return "2 Orders"
        if f <= 4:
            return "3-4 Orders"
        if f <= 7:
            return "5-7 Orders"
        return "8+ Orders"

    rfm["freq_bin"] = rfm["frequency"].apply(_freq_bin)
    freq_order = ["1 Order", "2 Orders", "3-4 Orders", "5-7 Orders", "8+ Orders"]
    freq_dist_df = rfm.groupby("freq_bin", as_index=False).agg({"customer_id": "count", "monetary": "mean"})
    freq_dist_df.columns = ["bucket", "customers", "avg_spend"]
    freq_dist_df["avg_spend"] = freq_dist_df["avg_spend"].round(2)
    freq_dist_df["sort_idx"] = freq_dist_df["bucket"].apply(lambda x: freq_order.index(x) if x in freq_order else 99)
    freq_dist_df = freq_dist_df.sort_values("sort_idx").drop(columns=["sort_idx"])

    # Spending pattern buckets
    spend_bins = [0, 250, 750, 1500, 3000, float("inf")]
    spend_labels = ["Under $250", "$250 - $750", "$750 - $1,500", "$1,500 - $3,000", "$3,000+"]
    rfm["spend_bucket"] = pd.cut(rfm["monetary"], bins=spend_bins, labels=spend_labels, include_lowest=True)
    spend_df = rfm.groupby("spend_bucket", as_index=False).agg({"customer_id": "count", "monetary": "sum"})
    spend_df.columns = ["bucket", "customers", "total_revenue"]
    spend_df["bucket"] = spend_df["bucket"].astype(str)
    spend_df["customers"] = spend_df["customers"].fillna(0).astype(int)
    spend_df["total_revenue"] = spend_df["total_revenue"].fillna(0).round(2)

    # Loyalty tiers
    def _loyalty_tier(row):
        if row["frequency"] >= 6 and row["monetary"] >= 1800:
            return "Platinum"
        if row["frequency"] >= 4 and row["monetary"] >= 900:
            return "Gold"
        if row["frequency"] >= 2:
            return "Silver"
        return "Bronze"

    rfm["loyalty_tier"] = rfm.apply(_loyalty_tier, axis=1)
    loyalty_df = (
        rfm.groupby("loyalty_tier", as_index=False)
        .agg({"customer_id": "count", "monetary": "sum", "clv_estimate": "mean"})
    )
    loyalty_df.columns = ["tier", "customers", "revenue", "avg_clv"]
    loyalty_df["revenue"] = loyalty_df["revenue"].round(2)
    loyalty_df["avg_clv"] = loyalty_df["avg_clv"].round(2)

    # Customer preferences (Category & Payment Method)
    cat_pref = (
        df.groupby("category", as_index=False)
        .agg({"customer_id": "nunique", "total_amount": "sum", "quantity": "sum"})
        .sort_values("customer_id", ascending=False)
    )
    cat_pref.columns = ["category", "unique_customers", "revenue", "units"]
    cat_pref["revenue"] = cat_pref["revenue"].round(2)

    pay_pref = (
        orders_lvl.groupby("payment_method", as_index=False)
        .agg({"customer_id": "nunique", "order_id": "nunique", "total_amount": "sum"})
        .sort_values("order_id", ascending=False)
    )
    pay_pref.columns = ["payment_method", "unique_customers", "orders", "revenue"]
    pay_pref["revenue"] = pay_pref["revenue"].round(2)

    # RFM Segment summary
    rfm_seg_df = (
        rfm.groupby("rfm_segment", as_index=False)
        .agg({"customer_id": "count", "recency": "mean", "frequency": "mean", "monetary": "mean", "clv_estimate": "mean"})
        .sort_values("monetary", ascending=False)
    )
    rfm_seg_df.columns = ["segment", "customers", "avg_recency", "avg_frequency", "avg_monetary", "avg_clv"]
    for c in ["avg_recency", "avg_frequency", "avg_monetary", "avg_clv"]:
        rfm_seg_df[c] = rfm_seg_df[c].round(2)

    # Selected customer purchase history & profile
    rfm_sorted = rfm.sort_values("monetary", ascending=False)
    target_cid = selected_customer_id if selected_customer_id in set(rfm_sorted["customer_id"]) else rfm_sorted["customer_id"].iloc[0]
    cust_df = df[df["customer_id"] == target_cid].copy()
    cust_rfm = rfm[rfm["customer_id"] == target_cid].iloc[0]

    fav_cat = cust_df.groupby("category")["total_amount"].sum().idxmax()
    pref_pay = cust_df["payment_method"].mode().iloc[0]
    history = (
        cust_df.groupby(["order_id", "order_date", "payment_method", "region"], as_index=False)
        .agg(
            {
                "total_amount": "sum",
                "quantity": "sum",
                "product_name": lambda s: ", ".join(list(s)[:3]) + ("..." if len(s) > 3 else ""),
            }
        )
        .sort_values("order_date", ascending=False)
    )
    history["order_date"] = history["order_date"].dt.strftime("%Y-%m-%d")
    history["total_amount"] = history["total_amount"].round(2)

    selected_customer = {
        "customer_id": target_cid,
        "customer_name": cust_rfm["customer_name"],
        "city": cust_rfm["city"],
        "email": str(cust_df["email"].iloc[0]),
        "registration_date": cust_df["registration_date"].iloc[0].strftime("%Y-%m-%d"),
        "total_orders": int(cust_rfm["frequency"]),
        "total_spent": float(cust_rfm["monetary"]),
        "avg_order_value": float(cust_rfm["avg_order_value"]),
        "recency_days": int(cust_rfm["recency"]),
        "rfm_segment": str(cust_rfm["rfm_segment"]),
        "loyalty_tier": str(cust_rfm["loyalty_tier"]),
        "clv_estimate": float(cust_rfm["clv_estimate"]),
        "favorite_category": str(fav_cat),
        "preferred_payment": str(pref_pay),
        "history": history.to_dict(orient="records"),
    }

    customer_list = rfm_sorted[["customer_id", "customer_name"]].to_dict(orient="records")

    return clean_for_json(
        {
            "summary": {
                "total_customers": len(rfm),
                "new_one_time_customers": new_cust_count,
                "returning_customers": ret_cust_count,
                "repeat_purchase_rate": round((ret_cust_count / total_cust) * 100.0, 2),
                "new_order_revenue": new_rev,
                "returning_order_revenue": ret_rev,
                "avg_clv": round(float(rfm["clv_estimate"].mean()), 2),
                "avg_frequency": round(float(rfm["frequency"].mean()), 2),
            },
            "new_vs_returning_trend": nvr_trend.to_dict(orient="records"),
            "frequency_distribution": freq_dist_df.to_dict(orient="records"),
            "spending_buckets": spend_df.to_dict(orient="records"),
            "loyalty_tiers": loyalty_df.to_dict(orient="records"),
            "category_preferences": cat_pref.to_dict(orient="records"),
            "payment_preferences": pay_pref.to_dict(orient="records"),
            "rfm_segments": rfm_seg_df.to_dict(orient="records"),
            "rfm_customers": rfm_sorted.head(100).to_dict(orient="records"),
            "customer_list": customer_list,
            "selected_customer": selected_customer,
        }
    )


def get_product_analysis(filters, compare_ids=None):
    """Module 6: Top/Low performing products, category analysis, demand trends & comparison."""
    df = fetch_transactions_df(filters)
    if df.empty:
        return clean_for_json(
            {
                "summary": {},
                "top_by_revenue": [],
                "top_by_quantity": [],
                "low_performing": [],
                "category_analysis": [],
                "demand_trend": [],
                "pareto": [],
                "comparison": [],
                "all_products": [],
            }
        )

    prod = (
        df.groupby(["product_id", "product_name", "category"], as_index=False)
        .agg(
            {
                "total_amount": "sum",
                "quantity": "sum",
                "order_id": "nunique",
                "unit_price": "mean",
                "discount": "mean",
            }
        )
        .sort_values("total_amount", ascending=False)
        .reset_index(drop=True)
    )
    prod.columns = ["product_id", "product_name", "category", "revenue", "quantity", "orders", "avg_price", "avg_discount"]
    prod["revenue"] = prod["revenue"].round(2)
    prod["avg_price"] = prod["avg_price"].round(2)
    prod["avg_discount_pct"] = (prod["avg_discount"] * 100.0).round(2)
    prod["avg_qty_per_order"] = (prod["quantity"] / prod["orders"].replace(0, 1)).round(2)

    total_rev = max(1e-9, float(prod["revenue"].sum()))
    prod["revenue_share_pct"] = ((prod["revenue"] / total_rev) * 100.0).round(2)
    prod["cumulative_pct"] = ((prod["revenue"].cumsum() / total_rev) * 100.0).round(2)

    top_rev = prod.head(10)
    top_qty = prod.sort_values("quantity", ascending=False).head(10)
    low_perf = prod.sort_values("revenue", ascending=True).head(10)

    cat_df = (
        df.groupby("category", as_index=False)
        .agg(
            {
                "product_id": "nunique",
                "total_amount": "sum",
                "quantity": "sum",
                "order_id": "nunique",
                "unit_price": "mean",
                "discount": "mean",
            }
        )
        .sort_values("total_amount", ascending=False)
    )
    cat_df.columns = ["category", "product_count", "revenue", "quantity", "orders", "avg_price", "avg_discount"]
    cat_df["revenue"] = cat_df["revenue"].round(2)
    cat_df["avg_price"] = cat_df["avg_price"].round(2)
    cat_df["avg_discount_pct"] = (cat_df["avg_discount"] * 100.0).round(2)
    cat_df["share_pct"] = ((cat_df["revenue"] / total_rev) * 100.0).round(2)

    # Monthly demand trend by category
    df["month"] = df["order_date"].dt.to_period("M").astype(str)
    demand_df = (
        df.groupby(["month", "category"], as_index=False)
        .agg({"quantity": "sum", "total_amount": "sum"})
        .sort_values("month")
    )
    demand_df.columns = ["month", "category", "quantity", "revenue"]
    demand_df["revenue"] = demand_df["revenue"].round(2)

    # Product comparison (selected IDs or top 4 products)
    valid_ids = set(prod["product_id"].tolist())
    chosen = [pid for pid in (compare_ids or []) if pid in valid_ids]
    if not chosen:
        chosen = prod["product_id"].head(4).tolist()
    comp_df = prod[prod["product_id"].isin(chosen)].copy()

    return clean_for_json(
        {
            "summary": {
                "total_products": len(prod),
                "total_categories": len(cat_df),
                "top_product_name": str(top_rev.iloc[0]["product_name"]),
                "top_product_revenue": float(top_rev.iloc[0]["revenue"]),
                "lowest_product_name": str(low_perf.iloc[0]["product_name"]),
                "lowest_product_revenue": float(low_perf.iloc[0]["revenue"]),
                "avg_product_revenue": round(float(prod["revenue"].mean()), 2),
            },
            "top_by_revenue": top_rev.to_dict(orient="records"),
            "top_by_quantity": top_qty.to_dict(orient="records"),
            "low_performing": low_perf.to_dict(orient="records"),
            "category_analysis": cat_df.to_dict(orient="records"),
            "demand_trend": demand_df.to_dict(orient="records"),
            "pareto": prod.head(20).to_dict(orient="records"),
            "comparison": comp_df.to_dict(orient="records"),
            "all_products": prod.to_dict(orient="records"),
        }
    )
