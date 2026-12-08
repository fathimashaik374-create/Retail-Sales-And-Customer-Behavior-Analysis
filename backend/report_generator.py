"""Module 9: Sales, Customer, Product report generation with CSV and PDF (ReportLab) exports."""
import io
import os
from datetime import datetime
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    Image as RLImage,
)

from config import Config
from backend.analytics import (
    fetch_transactions_df,
    compute_rfm_table,
    clean_for_json,
)


def build_report_dataframe(report_type, filters):
    """Build summary KPIs, title, and DataFrame for sales, customer, or product report."""
    df = fetch_transactions_df(filters)
    rtype = (report_type or "sales").lower()

    if df.empty:
        return {
            "report_type": rtype,
            "title": f"{rtype.title()} Analytics Report",
            "kpis": [],
            "columns": [],
            "rows": [],
            "df": pd.DataFrame(),
        }

    total_rev = float(df["total_amount"].sum())
    total_orders = int(df["order_id"].nunique())
    total_customers = int(df["customer_id"].nunique())
    total_qty = int(df["quantity"].sum())

    if rtype == "customer":
        rfm = compute_rfm_table(df).sort_values("monetary", ascending=False)
        out_df = rfm[
            [
                "customer_id",
                "customer_name",
                "city",
                "frequency",
                "recency",
                "monetary",
                "avg_order_value",
                "rfm_segment",
                "clv_estimate",
            ]
        ].rename(
            columns={
                "customer_id": "Customer ID",
                "customer_name": "Customer Name",
                "city": "City",
                "frequency": "Orders",
                "recency": "Recency (Days)",
                "monetary": "Total Spend ($)",
                "avg_order_value": "Avg Order ($)",
                "rfm_segment": "RFM Segment",
                "clv_estimate": "Est. CLV ($)",
            }
        )
        title = "Customer Behavior & RFM Analytics Report"
        kpis = [
            ("Total Customers", f"{total_customers:,}"),
            ("Repeat Customers", f"{int((rfm['frequency'] > 1).sum()):,}"),
            ("Avg Customer Spend", f"${rfm['monetary'].mean():,.2f}"),
            ("Avg Est. CLV", f"${rfm['clv_estimate'].mean():,.2f}"),
        ]
    elif rtype == "product":
        prod = (
            df.groupby(["product_id", "product_name", "category"], as_index=False)
            .agg(
                {
                    "quantity": "sum",
                    "order_id": "nunique",
                    "unit_price": "mean",
                    "discount": "mean",
                    "total_amount": "sum",
                }
            )
            .sort_values("total_amount", ascending=False)
        )
        prod["unit_price"] = prod["unit_price"].round(2)
        prod["discount"] = (prod["discount"] * 100.0).round(2)
        prod["total_amount"] = prod["total_amount"].round(2)
        prod["share_pct"] = ((prod["total_amount"] / max(total_rev, 1e-9)) * 100.0).round(2)

        out_df = prod.rename(
            columns={
                "product_id": "Product ID",
                "product_name": "Product Name",
                "category": "Category",
                "quantity": "Units Sold",
                "order_id": "Orders",
                "unit_price": "Avg Price ($)",
                "discount": "Avg Disc (%)",
                "total_amount": "Revenue ($)",
                "share_pct": "Rev Share (%)",
            }
        )
        title = "Product Performance & Demand Report"
        kpis = [
            ("Active Products", f"{len(prod):,}"),
            ("Total Units Sold", f"{total_qty:,}"),
            ("Total Product Revenue", f"${total_rev:,.2f}"),
            ("Top Product", str(prod.iloc[0]["product_name"])),
        ]
    else:
        # Sales report (monthly + region + transaction summary)
        sales = df.copy()
        sales["Order Date"] = sales["order_date"].dt.strftime("%Y-%m-%d")
        out_df = (
            sales[
                [
                    "order_id",
                    "Order Date",
                    "customer_id",
                    "customer_name",
                    "product_name",
                    "category",
                    "region",
                    "payment_method",
                    "quantity",
                    "unit_price",
                    "discount",
                    "total_amount",
                ]
            ]
            .sort_values(["Order Date", "order_id"], ascending=[False, False])
            .rename(
                columns={
                    "order_id": "Order ID",
                    "customer_id": "Customer ID",
                    "customer_name": "Customer Name",
                    "product_name": "Product Name",
                    "category": "Category",
                    "region": "Region",
                    "payment_method": "Payment",
                    "quantity": "Qty",
                    "unit_price": "Unit Price ($)",
                    "discount": "Discount",
                    "total_amount": "Total ($)",
                }
            )
        )
        title = "Retail Sales Performance Report"
        aov = total_rev / total_orders if total_orders > 0 else 0.0
        kpis = [
            ("Total Revenue", f"${total_rev:,.2f}"),
            ("Total Orders", f"{total_orders:,}"),
            ("Average Order Value", f"${aov:,.2f}"),
            ("Total Units Sold", f"{total_qty:,}"),
        ]

    return {
        "report_type": rtype,
        "title": title,
        "kpis": kpis,
        "columns": list(out_df.columns),
        "rows": clean_for_json(out_df.head(150).to_dict(orient="records")),
        "total_rows": int(len(out_df)),
        "df": out_df,
    }


def generate_csv_export(report_type, filters):
    """Export the requested report as a CSV file and return (filepath, filename)."""
    Config.ensure_directories()
    rep = build_report_dataframe(report_type, filters)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{rep['report_type']}_report_{ts}.csv"
    filepath = os.path.join(Config.REPORTS_DIR, filename)
    rep["df"].to_csv(filepath, index=False)
    return filepath, filename


def _build_pdf_chart_buffer(report_type, rep_df):
    """Generate a compact Matplotlib summary bar chart for embedding inside the PDF report."""
    if rep_df.empty:
        return None
    fig, ax = plt.subplots(figsize=(7.8, 2.5), dpi=140)
    if report_type == "customer":
        seg = rep_df.groupby("RFM Segment")["Total Spend ($)"].sum().sort_values(ascending=True)
        seg.plot(kind="barh", ax=ax, color="#6366f1")
        ax.set_title("Revenue Contribution by RFM Customer Segment", fontsize=10, fontweight="bold")
        ax.set_xlabel("Total Spend ($)")
    elif report_type == "product":
        top10 = rep_df.head(8).iloc[::-1]
        ax.barh(top10["Product Name"], top10["Revenue ($)"], color="#2563eb")
        ax.set_title("Top Performing Products by Revenue", fontsize=10, fontweight="bold")
        ax.set_xlabel("Revenue ($)")
    else:
        tmp = rep_df.copy()
        tmp["Month"] = tmp["Order Date"].str.slice(0, 7)
        mon = tmp.groupby("Month")["Total ($)"].sum().sort_index()
        ax.plot(mon.index, mon.values, marker="o", linewidth=2, color="#2563eb")
        ax.fill_between(range(len(mon)), mon.values, color="#6366f1", alpha=0.14)
        step = max(1, len(mon) // 8)
        ax.set_xticks(range(0, len(mon), step))
        ax.set_xticklabels(list(mon.index)[::step], rotation=25, ha="right", fontsize=8)
        ax.set_title("Monthly Sales Revenue Trend", fontsize=10, fontweight="bold")
        ax.set_ylabel("Revenue ($)")

    ax.grid(True, linestyle=":", alpha=0.45)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    buf.seek(0)
    return buf


def generate_pdf_export(report_type, filters):
    """Generate a formatted ReportLab PDF report and return (filepath, filename)."""
    Config.ensure_directories()
    rep = build_report_dataframe(report_type, filters)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{rep['report_type']}_report_{ts}.pdf"
    filepath = os.path.join(Config.REPORTS_DIR, filename)

    doc = SimpleDocTemplate(
        filepath,
        pagesize=landscape(A4),
        leftMargin=0.45 * inch,
        rightMargin=0.45 * inch,
        topMargin=0.45 * inch,
        bottomMargin=0.45 * inch,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Heading1"],
        fontSize=18,
        textColor=colors.HexColor("#1e3a8a"),
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "ReportSub",
        parent=styles["Normal"],
        fontSize=9.5,
        textColor=colors.HexColor("#475569"),
        spaceAfter=10,
    )

    elements = []
    elements.append(Paragraph("RETAIL SALES AND CUSTOMER BEHAVIOR ANALYSIS", subtitle_style))
    elements.append(Paragraph(rep["title"], title_style))

    active_filters = [f"{k}: {v}" for k, v in (filters or {}).items() if v]
    filter_text = " | ".join(active_filters) if active_filters else "All Historical Records (No Filters Applied)"
    elements.append(
        Paragraph(
            f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} &nbsp;&bull;&nbsp; Scope: {filter_text}",
            subtitle_style,
        )
    )

    # KPI Summary Strip
    if rep["kpis"]:
        kpi_headers = [k[0] for k in rep["kpis"]]
        kpi_values = [k[1] for k in rep["kpis"]]
        kpi_tbl = Table([kpi_headers, kpi_values], colWidths=[2.5 * inch] * len(rep["kpis"]))
        kpi_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef2ff")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#4338ca")),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, 0), 9),
                    ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 1), (-1, 1), 12),
                    ("TEXTCOLOR", (0, 1), (-1, 1), colors.HexColor("#0f172a")),
                    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                    ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#c7d2fe")),
                    ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#e2e8f0")),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        elements.append(kpi_tbl)
        elements.append(Spacer(1, 10))

    # Chart
    chart_buf = _build_pdf_chart_buffer(rep["report_type"], rep["df"])
    if chart_buf is not None:
        elements.append(RLImage(chart_buf, width=8.6 * inch, height=2.6 * inch))
        elements.append(Spacer(1, 10))

    # Detailed Table (top 45 rows to keep PDF snappy & readable)
    df_sub = rep["df"].head(45)
    if not df_sub.empty:
        # Select concise columns if too wide
        cols = list(df_sub.columns)
        if len(cols) > 9:
            cols = cols[:9]
            df_sub = df_sub[cols]
        table_data = [cols]
        for _, r in df_sub.iterrows():
            table_data.append([str(r[c])[:28] for c in cols])

        avail_width = 10.7 * inch
        col_w = avail_width / len(cols)
        data_tbl = Table(table_data, colWidths=[col_w] * len(cols), repeatRows=1)
        data_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2563eb")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, 0), 8),
                    ("FONTSIZE", (0, 1), (-1, -1), 7.5),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                    ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ("ALIGN", (0, 0), (-1, -1), "LEFT"),
                ]
            )
        )
        elements.append(data_tbl)
    else:
        elements.append(Paragraph("No records found for the selected filters.", styles["Normal"]))

    doc.build(elements)
    return filepath, filename


def list_available_datasets():
    """Return downloadable datasets (main generated dataset + cleaned datasets)."""
    Config.ensure_directories()
    files = []

    main_ds = os.path.join(Config.DATASETS_DIR, "retail_transactions.csv")
    if os.path.exists(main_ds):
        files.append(
            {
                "filename": "retail_transactions.csv",
                "folder": "datasets",
                "label": "Master Retail Transactions Dataset (Clean)",
                "size_kb": round(os.path.getsize(main_ds) / 1024.0, 1),
                "modified": datetime.fromtimestamp(os.path.getmtime(main_ds)).strftime("%Y-%m-%d %H:%M"),
            }
        )

    dirty_ds = os.path.join(Config.DATASETS_DIR, "sample_dirty_retail_data.csv")
    if os.path.exists(dirty_ds):
        files.append(
            {
                "filename": "sample_dirty_retail_data.csv",
                "folder": "datasets",
                "label": "Sample Messy Retail Dataset (For Data Cleaning Demo)",
                "size_kb": round(os.path.getsize(dirty_ds) / 1024.0, 1),
                "modified": datetime.fromtimestamp(os.path.getmtime(dirty_ds)).strftime("%Y-%m-%d %H:%M"),
            }
        )

    for fname in sorted(os.listdir(Config.CLEANED_DIR), reverse=True):
        fpath = os.path.join(Config.CLEANED_DIR, fname)
        if os.path.isfile(fpath) and (fname.endswith(".csv") or fname.endswith(".xlsx")):
            files.append(
                {
                    "filename": fname,
                    "folder": "cleaned",
                    "label": f"Cleaned Upload ({fname})",
                    "size_kb": round(os.path.getsize(fpath) / 1024.0, 1),
                    "modified": datetime.fromtimestamp(os.path.getmtime(fpath)).strftime("%Y-%m-%d %H:%M"),
                }
            )

    return files
