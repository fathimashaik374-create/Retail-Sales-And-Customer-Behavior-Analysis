"""Verification suite for data generator, data cleaning, analytics, ML, reports, and Flask routes."""
import os
import sys
import pandas as pd

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from config import Config
from backend.data_generator import generate_retail_dataset
from backend.data_cleaning import read_uploaded_dataframe, clean_retail_dataframe
from backend.db import test_connection
import app as flask_app_module


def test_dataset_and_cleaning():
    c_df, p_df, o_df, oi_df, flat_df = generate_retail_dataset(save_csv=True)
    assert len(flat_df) >= 1000, f"Expected >= 1000 rows, got {len(flat_df)}"
    assert set(o_df["customer_id"]).issubset(set(c_df["customer_id"]))
    assert set(oi_df["order_id"]).issubset(set(o_df["order_id"]))
    assert set(oi_df["product_id"]).issubset(set(p_df["product_id"]))

    dirty_path = os.path.join(Config.DATASETS_DIR, "sample_dirty_retail_data.csv")
    raw_df = read_uploaded_dataframe(dirty_path)
    res = clean_retail_dataframe(raw_df, source_filename="sample_dirty_retail_data.csv")
    assert res["before"]["total_issues"] > 0, "Expected dirty dataset to have detected issues"
    assert res["after"]["missing_values"] == 0, "Expected 0 missing values after cleaning"
    assert res["after"]["negative_quantities"] == 0, "Expected 0 negative quantities after cleaning"
    assert res["after"]["invalid_prices"] == 0, "Expected 0 invalid prices after cleaning"
    assert res["after"]["duplicate_rows"] == 0, "Expected 0 duplicates after cleaning"
    assert res["after"]["quality_score"] > res["before"]["quality_score"]
    assert os.path.exists(res["cleaned_csv_path"])
    assert os.path.exists(os.path.join(Config.CLEANED_DIR, res["cleaned_xlsx_filename"]))
    print("[PASS] Dataset generation & Data Cleaning pipeline verified.")


def test_flask_auth_and_static_routes():
    client = flask_app_module.app.test_client()
    r = client.get("/login")
    assert r.status_code == 200
    r2 = client.get("/register")
    assert r2.status_code == 200
    # Unauthenticated protected route redirects to login
    r3 = client.get("/dashboard")
    assert r3.status_code == 302
    # Unauthenticated API returns 401
    r4 = client.get("/api/dashboard")
    assert r4.status_code == 401
    print("[PASS] Flask login/register & auth protection routes verified.")


def test_mysql_end_to_end_if_configured():
    ok, msg = test_connection()
    if not ok:
        print(f"[SKIP] MySQL live DB tests skipped (DB not initialized/configured yet): {msg}")
        return False

    from backend.analytics import (
        get_filter_options,
        get_dashboard_data,
        get_sales_analysis,
        get_customer_analysis,
        get_product_analysis,
    )
    from backend.ml_models import run_customer_segmentation, run_sales_forecasting
    from backend.report_generator import generate_csv_export, generate_pdf_export

    opts = get_filter_options()
    assert len(opts["categories"]) >= 5
    dash = get_dashboard_data({})
    assert dash["kpis"]["total_orders"] >= 900
    sales = get_sales_analysis({}, granularity="monthly")
    assert len(sales["time_series"]) >= 12
    cust = get_customer_analysis({})
    assert len(cust["rfm_segments"]) >= 3
    prod = get_product_analysis({})
    assert len(prod["top_by_revenue"]) == 10
    seg = run_customer_segmentation({})
    assert len(seg["segments_summary"]) == 4
    fc = run_sales_forecasting({}, horizon=6)
    assert len(fc["forecast"]) == 6
    csv_path, _ = generate_csv_export("sales", {})
    pdf_path, _ = generate_pdf_export("sales", {})
    assert os.path.exists(csv_path) and os.path.exists(pdf_path)

    # Full authenticated Flask client test
    client = flask_app_module.app.test_client()
    login_resp = client.post("/login", data={"username": "admin", "password": "Admin@123"}, follow_redirects=True)
    assert login_resp.status_code == 200
    for route in [
        "/dashboard",
        "/sales-analytics",
        "/customer-analytics",
        "/product-analytics",
        "/data-upload",
        "/data-cleaning",
        "/customer-segmentation",
        "/sales-forecasting",
        "/reports",
        "/about",
        "/api/dashboard",
        "/api/sales?granularity=weekly",
        "/api/customers",
        "/api/products",
        "/api/ml/segmentation",
        "/api/ml/forecast?horizon=6",
        "/api/reports/preview?type=customer",
    ]:
        resp = client.get(route)
        assert resp.status_code == 200, f"Route {route} returned {resp.status_code}"

    print("[PASS] Full MySQL + Analytics + ML + PDF/CSV + 12-page Flask test suite passed!")
    return True


def test_analytics_ml_reports_with_sample_data():
    """Verify analytics, K-Means, forecasting, and CSV/PDF reports against generated dataset."""
    from unittest.mock import patch
    import backend.analytics as analytics_mod

    csv_path = os.path.join(Config.DATASETS_DIR, "retail_transactions.csv")
    df = pd.read_csv(csv_path)
    df = df.rename(
        columns={
            "Order ID": "order_id",
            "Order Date": "order_date",
            "Customer ID": "customer_id",
            "Customer Name": "customer_name",
            "Email": "email",
            "City": "city",
            "Registration Date": "registration_date",
            "Product ID": "product_id",
            "Product Name": "product_name",
            "Category": "category",
            "Quantity": "quantity",
            "Unit Price": "unit_price",
            "Discount": "discount",
            "Total Amount": "total_amount",
            "Region": "region",
            "Payment Method": "payment_method",
        }
    )
    df["item_id"] = range(1, len(df) + 1)
    df["order_date"] = pd.to_datetime(df["order_date"]).dt.date
    df["registration_date"] = pd.to_datetime(df["registration_date"]).dt.date
    records = df.to_dict(orient="records")

    first_orders = (
        df.groupby("customer_id", as_index=False)["order_date"]
        .min()
        .rename(columns={"order_date": "global_first_order"})
        .to_dict(orient="records")
    )

    def fake_query_all(sql, params=None):
        if "MIN(order_date) AS global_first_order" in sql:
            return first_orders
        return records

    with patch.object(analytics_mod, "query_all", side_effect=fake_query_all):
        from backend.ml_models import run_customer_segmentation, run_sales_forecasting
        from backend.report_generator import generate_csv_export, generate_pdf_export

        dash = analytics_mod.get_dashboard_data({})
        assert dash["kpis"]["total_orders"] == 960
        assert dash["kpis"]["total_customers"] == 220
        assert len(dash["top_products"]) == 10

        for gran in ("daily", "weekly", "monthly", "yearly"):
            sa = analytics_mod.get_sales_analysis({}, granularity=gran)
            assert len(sa["time_series"]) > 0

        ca = analytics_mod.get_customer_analysis({})
        assert ca["summary"]["total_customers"] == 220
        assert len(ca["rfm_segments"]) >= 3
        assert ca["selected_customer"] is not None

        pa = analytics_mod.get_product_analysis({})
        assert len(pa["top_by_revenue"]) == 10
        assert len(pa["comparison"]) >= 1

        seg = run_customer_segmentation({})
        assert len(seg["segments_summary"]) == 4
        assert set(s["segment"] for s in seg["segments_summary"]) == {
            "High-Value Customers",
            "Regular Customers",
            "New Customers",
            "At-Risk Customers",
        }
        assert os.path.exists(os.path.join(Config.MODELS_DIR, "kmeans_segmentation.joblib"))

        fc = run_sales_forecasting({}, horizon=6)
        assert len(fc["forecast"]) == 6
        assert os.path.exists(os.path.join(Config.MODELS_DIR, "sales_forecast.joblib"))
        assert os.path.exists(os.path.join(Config.STATIC_DIR, "images", "forecast_chart.png"))

        for rtype in ("sales", "customer", "product"):
            csv_f, _ = generate_csv_export(rtype, {})
            pdf_f, _ = generate_pdf_export(rtype, {})
            assert os.path.exists(csv_f) and os.path.getsize(csv_f) > 100
            assert os.path.exists(pdf_f) and os.path.getsize(pdf_f) > 1000

    print("[PASS] Analytics, K-Means Segmentation, Sales Forecasting & CSV/PDF Reports verified.")


if __name__ == "__main__":
    test_dataset_and_cleaning()
    test_flask_auth_and_static_routes()
    test_analytics_ml_reports_with_sample_data()
    test_mysql_end_to_end_if_configured()
