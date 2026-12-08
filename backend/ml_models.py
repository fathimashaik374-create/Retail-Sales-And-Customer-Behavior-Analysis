"""Module 7: Machine Learning (K-Means Customer Segmentation & Sales Forecasting)."""
import os
import joblib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import silhouette_score, mean_absolute_error, mean_squared_error, r2_score
from sklearn.linear_model import Ridge

from config import Config
from backend.analytics import fetch_transactions_df, compute_rfm_table, clean_for_json


SEGMENT_RECOMMENDATIONS = {
    "High-Value Customers": "Reward with VIP loyalty perks, early access launches, and personalized upsell bundles.",
    "Regular Customers": "Maintain engagement with cross-sell recommendations and seasonal member discounts.",
    "New Customers": "Nurture via onboarding email sequences, second-order welcome coupons, and category discovery.",
    "At-Risk Customers": "Trigger win-back campaigns with targeted reactivation offers and feedback surveys.",
}

SEGMENT_COLORS = {
    "High-Value Customers": "#6366f1",
    "Regular Customers": "#2563eb",
    "New Customers": "#10b981",
    "At-Risk Customers": "#f59e0b",
}


def run_customer_segmentation(filters):
    """
    Perform K-Means clustering (k=4) on customer RFM features.
    Maps clusters deterministically to:
      - High-Value Customers
      - Regular Customers
      - New Customers
      - At-Risk Customers
    """
    Config.ensure_directories()
    df = fetch_transactions_df(filters)
    if df.empty or df["customer_id"].nunique() < 4:
        return clean_for_json(
            {
                "error": "At least 4 distinct customers are required under the active filters for K-Means clustering.",
                "segments_summary": [],
                "customers": [],
                "elbow_curve": [],
                "metrics": {},
            }
        )

    rfm = compute_rfm_table(df)
    features = rfm[["recency", "frequency", "monetary"]].values.astype(float)

    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(features)

    n_samples = len(rfm)
    k_target = min(4, n_samples)
    kmeans = KMeans(n_clusters=k_target, random_state=42, n_init=10)
    rfm["cluster_id"] = kmeans.fit_predict(X_scaled)

    # Silhouette score (only defined for 2 <= k < n_samples)
    sil_score = 0.0
    if 2 <= k_target < n_samples:
        sil_score = round(float(silhouette_score(X_scaled, rfm["cluster_id"])), 4)

    # Elbow inertia curve for k = 2..min(7, n_samples)
    elbow_curve = []
    max_k = min(7, n_samples)
    for k in range(2, max_k + 1):
        km_tmp = KMeans(n_clusters=k, random_state=42, n_init=10)
        km_tmp.fit(X_scaled)
        elbow_curve.append({"k": k, "inertia": round(float(km_tmp.inertia_), 2)})

    # Deterministic business mapping of the 4 clusters using centroid statistics
    centroids = (
        rfm.groupby("cluster_id", as_index=False)
        .agg({"recency": "mean", "frequency": "mean", "monetary": "mean", "customer_id": "count"})
    )

    cluster_to_label = {}
    remaining = set(centroids["cluster_id"].tolist())

    if len(remaining) == 4:
        # 1. At-Risk Customers: highest average recency (longest inactive)
        at_risk_cid = int(centroids.loc[centroids["cluster_id"].isin(remaining)].sort_values("recency", ascending=False).iloc[0]["cluster_id"])
        cluster_to_label[at_risk_cid] = "At-Risk Customers"
        remaining.remove(at_risk_cid)

        # 2. High-Value Customers: highest monetary & frequency among remaining
        rem_df = centroids[centroids["cluster_id"].isin(remaining)].copy()
        rem_df["value_rank"] = rem_df["monetary"].rank() + rem_df["frequency"].rank()
        hv_cid = int(rem_df.sort_values("value_rank", ascending=False).iloc[0]["cluster_id"])
        cluster_to_label[hv_cid] = "High-Value Customers"
        remaining.remove(hv_cid)

        # 3. Among last 2: lower frequency / lower recency -> New Customers, higher frequency -> Regular Customers
        rem_df = centroids[centroids["cluster_id"].isin(remaining)].sort_values("frequency", ascending=True)
        new_cid = int(rem_df.iloc[0]["cluster_id"])
        reg_cid = int(rem_df.iloc[1]["cluster_id"])
        cluster_to_label[new_cid] = "New Customers"
        cluster_to_label[reg_cid] = "Regular Customers"
    else:
        ordered_labels = ["High-Value Customers", "Regular Customers", "New Customers", "At-Risk Customers"]
        for i, cid in enumerate(centroids.sort_values("monetary", ascending=False)["cluster_id"].tolist()):
            cluster_to_label[int(cid)] = ordered_labels[i % len(ordered_labels)]

    rfm["segment_label"] = rfm["cluster_id"].map(cluster_to_label)
    rfm["segment_color"] = rfm["segment_label"].map(SEGMENT_COLORS)

    # Save trained K-Means pipeline artifacts
    model_path = os.path.join(Config.MODELS_DIR, "kmeans_segmentation.joblib")
    joblib.dump(
        {"scaler": scaler, "kmeans": kmeans, "cluster_to_label": cluster_to_label},
        model_path,
    )

    # Summary per segment
    total_cust = len(rfm)
    total_rev = max(1e-9, float(rfm["monetary"].sum()))
    seg_summary = (
        rfm.groupby("segment_label", as_index=False)
        .agg(
            {
                "customer_id": "count",
                "recency": "mean",
                "frequency": "mean",
                "monetary": ["mean", "sum"],
                "clv_estimate": "mean",
            }
        )
    )
    seg_summary.columns = [
        "segment", "customers", "avg_recency", "avg_frequency",
        "avg_monetary", "total_revenue", "avg_clv",
    ]
    seg_summary["share_pct"] = ((seg_summary["customers"] / total_cust) * 100.0).round(2)
    seg_summary["revenue_share_pct"] = ((seg_summary["total_revenue"] / total_rev) * 100.0).round(2)
    for col in ["avg_recency", "avg_frequency", "avg_monetary", "total_revenue", "avg_clv"]:
        seg_summary[col] = seg_summary[col].round(2)
    seg_summary["color"] = seg_summary["segment"].map(SEGMENT_COLORS)
    seg_summary["recommendation"] = seg_summary["segment"].map(SEGMENT_RECOMMENDATIONS)

    order_rank = {
        "High-Value Customers": 1,
        "Regular Customers": 2,
        "New Customers": 3,
        "At-Risk Customers": 4,
    }
    seg_summary["sort_order"] = seg_summary["segment"].map(lambda s: order_rank.get(s, 99))
    seg_summary = seg_summary.sort_values("sort_order").drop(columns=["sort_order"])

    customers_out = rfm.sort_values("monetary", ascending=False).to_dict(orient="records")

    return clean_for_json(
        {
            "metrics": {
                "n_clusters": k_target,
                "silhouette_score": sil_score,
                "inertia": round(float(kmeans.inertia_), 2),
                "total_customers": total_cust,
                "model_saved": "models/kmeans_segmentation.joblib",
            },
            "elbow_curve": elbow_curve,
            "segments_summary": seg_summary.to_dict(orient="records"),
            "customers": customers_out,
        }
    )


def _build_time_features(month_index, month_of_year):
    """Construct trend + harmonic seasonal features for monthly sales forecasting."""
    t = np.asarray(month_index, dtype=float)
    m = np.asarray(month_of_year, dtype=float)
    return np.column_stack(
        [
            t,
            np.sin(2.0 * np.pi * m / 12.0),
            np.cos(2.0 * np.pi * m / 12.0),
            np.sin(4.0 * np.pi * m / 12.0),
            np.cos(4.0 * np.pi * m / 12.0),
        ]
    )


def run_sales_forecasting(filters, horizon=6):
    """
    Forecast future monthly revenue using Scikit-learn Ridge regression with
    trend + Fourier seasonal harmonics, confidence intervals, and Matplotlib diagnostic plot.
    """
    Config.ensure_directories()
    horizon = max(1, min(24, int(horizon or 6)))
    df = fetch_transactions_df(filters)
    if df.empty:
        return clean_for_json(
            {
                "error": "No historical sales data available for the selected filters.",
                "historical": [],
                "forecast": [],
                "metrics": {},
            }
        )

    df["month_period"] = df["order_date"].dt.to_period("M")
    monthly = (
        df.groupby("month_period", as_index=False)
        .agg({"total_amount": "sum", "order_id": "nunique"})
        .sort_values("month_period")
        .reset_index(drop=True)
    )
    monthly.columns = ["month_period", "revenue", "orders"]

    # Fill any missing calendar months within the range with interpolated/zero continuity
    full_range = pd.period_range(monthly["month_period"].min(), monthly["month_period"].max(), freq="M")
    monthly = (
        monthly.set_index("month_period")
        .reindex(full_range)
        .rename_axis("month_period")
        .reset_index()
    )
    monthly["revenue"] = monthly["revenue"].fillna(0.0).astype(float)
    monthly["orders"] = monthly["orders"].fillna(0).astype(int)
    monthly["month_str"] = monthly["month_period"].astype(str)
    monthly["t"] = np.arange(len(monthly), dtype=float)
    monthly["month_num"] = monthly["month_period"].apply(lambda p: p.month).astype(float)

    n_hist = len(monthly)
    if n_hist < 3:
        return clean_for_json(
            {
                "error": "At least 3 months of historical data are needed to train the sales forecasting model.",
                "historical": [],
                "forecast": [],
                "metrics": {},
            }
        )

    X_all = _build_time_features(monthly["t"].values, monthly["month_num"].values)
    y_all = monthly["revenue"].values

    # Evaluate on holdout (last min(3, n_hist//4) months) if enough data, else in-sample
    holdout_n = min(3, max(1, n_hist // 5)) if n_hist >= 8 else 0
    scaler = StandardScaler()

    if holdout_n > 0:
        X_train, y_train = X_all[:-holdout_n], y_all[:-holdout_n]
        X_test, y_test = X_all[-holdout_n:], y_all[-holdout_n:]
        X_train_s = scaler.fit_transform(X_train)
        X_test_s = scaler.transform(X_test)
        eval_model = Ridge(alpha=1.5)
        eval_model.fit(X_train_s, y_train)
        y_val_pred = np.maximum(0.0, eval_model.predict(X_test_s))
        mae = float(mean_absolute_error(y_test, y_val_pred))
        rmse = float(np.sqrt(mean_squared_error(y_test, y_val_pred)))
        nonzero = y_test > 0
        mape = float(np.mean(np.abs((y_test[nonzero] - y_val_pred[nonzero]) / y_test[nonzero])) * 100.0) if nonzero.any() else 0.0
    else:
        mae, rmse, mape = 0.0, 0.0, 0.0

    # Refit on full history for future forecasting
    full_scaler = StandardScaler()
    X_full_s = full_scaler.fit_transform(X_all)
    model = Ridge(alpha=1.2)
    model.fit(X_full_s, y_all)
    fitted_hist = np.maximum(0.0, model.predict(X_full_s))
    r2 = float(r2_score(y_all, fitted_hist))

    residuals = y_all - fitted_hist
    resid_std = float(np.std(residuals, ddof=1)) if len(residuals) > 2 else float(np.std(residuals))
    if holdout_n == 0:
        mae = float(mean_absolute_error(y_all, fitted_hist))
        rmse = float(np.sqrt(mean_squared_error(y_all, fitted_hist)))
        nonzero = y_all > 0
        mape = float(np.mean(np.abs((y_all[nonzero] - fitted_hist[nonzero]) / y_all[nonzero])) * 100.0) if nonzero.any() else 0.0

    # Future period generation
    last_period = monthly["month_period"].iloc[-1]
    future_periods = [last_period + i for i in range(1, horizon + 1)]
    future_t = np.arange(n_hist, n_hist + horizon, dtype=float)
    future_m = np.array([p.month for p in future_periods], dtype=float)
    X_fut = _build_time_features(future_t, future_m)
    X_fut_s = full_scaler.transform(X_fut)
    fut_preds = np.maximum(0.0, model.predict(X_fut_s))

    # Prediction interval widens slightly with forecast step
    step_scale = 1.0 + 0.06 * np.arange(1, horizon + 1)
    margin = 1.96 * resid_std * step_scale
    fut_lower = np.maximum(0.0, fut_preds - margin)
    fut_upper = np.maximum(fut_preds, fut_preds + margin)

    # Save forecast model artifact
    model_path = os.path.join(Config.MODELS_DIR, "sales_forecast.joblib")
    joblib.dump({"scaler": full_scaler, "model": model, "resid_std": resid_std}, model_path)

    historical_out = []
    for i in range(n_hist):
        historical_out.append(
            {
                "month": monthly["month_str"].iloc[i],
                "actual_revenue": round(float(y_all[i]), 2),
                "fitted_revenue": round(float(fitted_hist[i]), 2),
                "orders": int(monthly["orders"].iloc[i]),
            }
        )

    forecast_out = []
    for i, p in enumerate(future_periods):
        forecast_out.append(
            {
                "month": str(p),
                "predicted_revenue": round(float(fut_preds[i]), 2),
                "lower_bound": round(float(fut_lower[i]), 2),
                "upper_bound": round(float(fut_upper[i]), 2),
            }
        )

    # Generate Matplotlib diagnostic plot in static/images/forecast_chart.png
    img_dir = os.path.join(Config.STATIC_DIR, "images")
    os.makedirs(img_dir, exist_ok=True)
    chart_path = os.path.join(img_dir, "forecast_chart.png")

    fig, ax = plt.subplots(figsize=(10, 4.2), dpi=130)
    hist_x = np.arange(n_hist)
    fut_x = np.arange(n_hist, n_hist + horizon)
    ax.plot(hist_x, y_all, marker="o", linewidth=2.2, color="#2563eb", label="Historical Actual Sales")
    ax.plot(hist_x, fitted_hist, linestyle="--", linewidth=1.6, color="#7c3aed", label="Model Fit")
    ax.plot(
        np.concatenate([[hist_x[-1]], fut_x]),
        np.concatenate([[y_all[-1]], fut_preds]),
        marker="s",
        linewidth=2.4,
        color="#10b981",
        label=f"{horizon}-Month Forecast",
    )
    ax.fill_between(fut_x, fut_lower, fut_upper, color="#10b981", alpha=0.18, label="95% Confidence Interval")

    all_labels = [h["month"] for h in historical_out] + [f["month"] for f in forecast_out]
    all_x = np.arange(len(all_labels))
    step = max(1, len(all_labels) // 10)
    ax.set_xticks(all_x[::step])
    ax.set_xticklabels(all_labels[::step], rotation=30, ha="right", fontsize=8.5)
    ax.set_title("Monthly Retail Sales Forecast (Scikit-Learn Ridge + Seasonal Harmonics)", fontsize=11, fontweight="bold")
    ax.set_ylabel("Revenue ($)")
    ax.grid(True, linestyle=":", alpha=0.5)
    ax.legend(loc="upper left", fontsize=8.5)
    fig.tight_layout()
    fig.savefig(chart_path)
    plt.close(fig)

    total_predicted = float(np.sum(fut_preds))
    avg_hist = float(np.mean(y_all))
    avg_fut = float(np.mean(fut_preds))
    projected_growth_pct = round(((avg_fut - avg_hist) / avg_hist) * 100.0, 2) if avg_hist > 0 else 0.0

    return clean_for_json(
        {
            "horizon": horizon,
            "metrics": {
                "mae": round(mae, 2),
                "rmse": round(rmse, 2),
                "mape_pct": round(mape, 2),
                "r2_score": round(r2, 4),
                "months_trained": n_hist,
                "total_predicted_revenue": round(total_predicted, 2),
                "avg_monthly_forecast": round(avg_fut, 2),
                "projected_growth_pct": projected_growth_pct,
                "model_saved": "models/sales_forecast.joblib",
                "matplotlib_chart_url": "/static/images/forecast_chart.png",
            },
            "historical": historical_out,
            "forecast": forecast_out,
        }
    )
