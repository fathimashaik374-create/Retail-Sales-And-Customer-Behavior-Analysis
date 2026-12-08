"""Module 5: Retail dataset ingestion, data cleaning, validation, quality reporting, and DB import."""
import os
import re
from datetime import datetime
import numpy as np
import pandas as pd
from config import Config
from backend.db import get_db_cursor

CANONICAL_COLUMNS = [
    "Order ID",
    "Order Date",
    "Customer ID",
    "Customer Name",
    "Product ID",
    "Product Name",
    "Category",
    "Quantity",
    "Unit Price",
    "Discount",
    "Total Amount",
    "Region",
    "Payment Method",
]

OPTIONAL_COLUMNS = ["Email", "City", "Registration Date"]

COLUMN_ALIASES = {
    "order_id": "Order ID",
    "orderid": "Order ID",
    "order id": "Order ID",
    "order_date": "Order Date",
    "orderdate": "Order Date",
    "order date": "Order Date",
    "date": "Order Date",
    "customer_id": "Customer ID",
    "customerid": "Customer ID",
    "customer id": "Customer ID",
    "customer_name": "Customer Name",
    "customername": "Customer Name",
    "customer name": "Customer Name",
    "email": "Email",
    "city": "City",
    "registration_date": "Registration Date",
    "registration date": "Registration Date",
    "product_id": "Product ID",
    "productid": "Product ID",
    "product id": "Product ID",
    "product_name": "Product Name",
    "productname": "Product Name",
    "product name": "Product Name",
    "category": "Category",
    "quantity": "Quantity",
    "qty": "Quantity",
    "unit_price": "Unit Price",
    "unitprice": "Unit Price",
    "unit price": "Unit Price",
    "price": "Unit Price",
    "discount": "Discount",
    "total_amount": "Total Amount",
    "totalamount": "Total Amount",
    "total amount": "Total Amount",
    "total": "Total Amount",
    "region": "Region",
    "payment_method": "Payment Method",
    "paymentmethod": "Payment Method",
    "payment method": "Payment Method",
    "payment": "Payment Method",
}


def read_uploaded_dataframe(filepath):
    """Read CSV or Excel (.xlsx/.xls) file into a Pandas DataFrame."""
    ext = os.path.splitext(filepath)[1].lower()
    if ext == ".csv":
        df = pd.read_csv(filepath)
    elif ext == ".xlsx":
        df = pd.read_excel(filepath, engine="openpyxl")
    elif ext == ".xls":
        df = pd.read_excel(filepath, engine="xlrd")
    else:
        raise ValueError(f"Unsupported file extension: {ext}. Upload CSV, XLSX, or XLS.")
    return df


def _standardize_columns(df):
    """Map column aliases to canonical names."""
    rename_map = {}
    for col in df.columns:
        key = str(col).strip().lower().replace("-", " ")
        key_compact = re.sub(r"\s+", " ", key)
        if key_compact in COLUMN_ALIASES:
            rename_map[col] = COLUMN_ALIASES[key_compact]
    return df.rename(columns=rename_map)


def _parse_numeric_value(val):
    """Extract numeric float from messy strings like '$129.99', '15%', etc."""
    if pd.isna(val):
        return np.nan
    s = str(val).strip()
    if s == "" or s.lower() in {"nan", "none", "null", "n/a", "na", "-"}:
        return np.nan
    is_percent = "%" in s
    cleaned = re.sub(r"[^0-9.\-]", "", s)
    if cleaned in {"", "-", "."}:
        return np.nan
    try:
        num = float(cleaned)
        if is_percent:
            num = num / 100.0
        return num
    except ValueError:
        return np.nan


def _parse_date_series(series):
    """Parse mixed date formats cleanly into pandas datetime64."""
    parsed = pd.to_datetime(series, errors="coerce", infer_datetime_format=True)
    # Retry failed entries with dayfirst=True for DD/MM/YYYY
    mask_na = parsed.isna() & series.notna()
    if mask_na.any():
        retry = pd.to_datetime(series[mask_na], errors="coerce", dayfirst=True)
        parsed.loc[mask_na] = retry
    return parsed


def _compute_quality_metrics(df, stage="before"):
    """Compute detailed data quality metrics for before/after comparison."""
    total_rows = int(len(df))
    total_cols = int(len(df.columns))

    # Missing values (treat empty/whitespace-only strings as missing too)
    missing_per_col = {}
    total_missing = 0
    for col in df.columns:
        s = df[col]
        if s.dtype == object:
            empty_mask = s.isna() | (s.astype(str).str.strip().isin(["", "nan", "None", "null", "N/A", "NA"]))
            cnt = int(empty_mask.sum())
        else:
            cnt = int(s.isna().sum())
        missing_per_col[str(col)] = cnt
        total_missing += cnt

    duplicate_rows = int(df.duplicated().sum())
    order_prod_dups = 0
    if "Order ID" in df.columns and "Product ID" in df.columns:
        order_prod_dups = int(df.duplicated(subset=["Order ID", "Product ID"]).sum())

    # Negative/zero quantities
    neg_qty = 0
    if "Quantity" in df.columns:
        q_num = df["Quantity"].apply(_parse_numeric_value)
        neg_qty = int((q_num.notna() & (q_num <= 0)).sum())

    # Invalid prices (<= 0 or non-numeric non-null)
    inv_price = 0
    if "Unit Price" in df.columns:
        p_raw = df["Unit Price"]
        p_num = p_raw.apply(_parse_numeric_value)
        non_null = p_raw.notna() & (~p_raw.astype(str).str.strip().isin(["", "nan", "None", "N/A", "NA"]))
        inv_price = int(((p_num.notna() & (p_num <= 0)) | (non_null & p_num.isna())).sum())

    # Invalid dates
    inv_dates = 0
    date_format_issues = 0
    if "Order Date" in df.columns:
        d_raw = df["Order Date"]
        parsed_d = _parse_date_series(d_raw)
        inv_dates = int((d_raw.notna() & parsed_d.isna()).sum())
        if stage == "before":
            iso_pattern = re.compile(r"^\d{4}-\d{2}-\d{2}$")
            non_iso = d_raw.dropna().astype(str).apply(lambda x: not bool(iso_pattern.match(x.strip())))
            date_format_issues = int(non_iso.sum())

    # Total mismatches
    total_mismatches = 0
    if all(c in df.columns for c in ("Quantity", "Unit Price", "Discount", "Total Amount")):
        q_v = df["Quantity"].apply(_parse_numeric_value)
        p_v = df["Unit Price"].apply(_parse_numeric_value)
        d_v = df["Discount"].apply(_parse_numeric_value).fillna(0.0)
        d_v = d_v.apply(lambda x: x / 100.0 if x > 1.0 else x)
        t_v = df["Total Amount"].apply(_parse_numeric_value)
        expected = (q_v * p_v * (1.0 - d_v)).round(2)
        valid_cmp = q_v.notna() & p_v.notna() & t_v.notna() & (q_v > 0) & (p_v > 0)
        total_mismatches = int((valid_cmp & ((expected - t_v).abs() > 0.05)).sum())

    total_issues = total_missing + duplicate_rows + neg_qty + inv_price + inv_dates + date_format_issues + total_mismatches
    total_cells = max(1, total_rows * max(1, total_cols))
    quality_score = round(max(0.0, 100.0 * (1.0 - (total_issues / float(total_cells)))), 2)

    dtypes_summary = {str(col): str(df[col].dtype) for col in df.columns}

    return {
        "rows": total_rows,
        "columns": total_cols,
        "missing_values": total_missing,
        "missing_per_column": missing_per_col,
        "duplicate_rows": duplicate_rows,
        "duplicate_order_items": order_prod_dups,
        "negative_quantities": neg_qty,
        "invalid_prices": inv_price,
        "invalid_dates": inv_dates,
        "non_standard_date_formats": date_format_issues,
        "total_amount_mismatches": total_mismatches,
        "total_issues": int(total_issues),
        "quality_score": quality_score,
        "dtypes": dtypes_summary,
    }


def clean_retail_dataframe(raw_df, source_filename="uploaded_dataset.csv"):
    """
    Execute the complete 8-step retail data cleaning pipeline:
    1. Missing value detection & handling
    2. Duplicate removal
    3. Negative/zero quantity detection & correction
    4. Invalid price/discount detection & correction
    5. Date format correction (ISO YYYY-MM-DD)
    6. Data type conversion
    7. Data validation & Total Amount recomputation
    8. Export cleaned CSV & XLSX + detailed Before/After report
    """
    Config.ensure_directories()
    df = _standardize_columns(raw_df.copy())

    before_metrics = _compute_quality_metrics(df, stage="before")
    audit_log = []

    # Check required schema presence
    required_min = ["Order ID", "Order Date", "Customer ID", "Product ID", "Quantity", "Unit Price"]
    missing_req = [col for col in required_min if col not in df.columns]
    if missing_req:
        raise ValueError(
            "Dataset is missing required columns: " + ", ".join(missing_req)
        )

    # Ensure optional/standard display columns exist
    defaults = {
        "Customer Name": "Unknown Customer",
        "Product Name": "Unnamed Product",
        "Category": "General Retail",
        "Discount": 0.0,
        "Total Amount": np.nan,
        "Region": "Central",
        "Payment Method": "Credit Card",
    }
    for col, default_val in defaults.items():
        if col not in df.columns:
            df[col] = default_val

    # Step 1: Trim whitespace and normalize blank strings to NaN
    for col in df.select_dtypes(include=[object]).columns:
        df[col] = df[col].apply(lambda x: x.strip() if isinstance(x, str) else x)
        df[col] = df[col].replace({"": np.nan, "nan": np.nan, "None": np.nan, "null": np.nan, "N/A": np.nan, "NA": np.nan})

    # Step 2: Duplicate removal (exact rows & duplicate Order ID + Product ID)
    rows_before_dup = len(df)
    df = df.drop_duplicates().copy()
    exact_dups_removed = rows_before_dup - len(df)
    if exact_dups_removed > 0:
        audit_log.append(f"Removed {exact_dups_removed} exact duplicate row(s).")

    # Step 3: Drop rows missing critical identifiers (Order ID, Customer ID, Product ID)
    crit_before = len(df)
    df = df.dropna(subset=["Order ID", "Customer ID", "Product ID"]).copy()
    crit_dropped = crit_before - len(df)
    if crit_dropped > 0:
        audit_log.append(f"Dropped {crit_dropped} row(s) missing Order/Customer/Product IDs.")

    # Deduplicate same Order ID + Product ID keeping first valid occurrence
    op_before = len(df)
    df = df.drop_duplicates(subset=["Order ID", "Product ID"], keep="first").copy()
    op_dropped = op_before - len(df)
    if op_dropped > 0:
        audit_log.append(f"Removed {op_dropped} duplicate (Order ID, Product ID) line item(s).")

    # Step 4: Date format correction
    parsed_dates = _parse_date_series(df["Order Date"])
    bad_date_count = int(parsed_dates.isna().sum())
    if bad_date_count > 0:
        df = df.loc[parsed_dates.notna()].copy()
        parsed_dates = parsed_dates.loc[df.index]
        audit_log.append(f"Removed {bad_date_count} row(s) with unparseable Order Date.")
    df["Order Date"] = parsed_dates.dt.strftime("%Y-%m-%d")
    if before_metrics["non_standard_date_formats"] > 0:
        audit_log.append(
            f"Standardized {before_metrics['non_standard_date_formats']} date value(s) to ISO YYYY-MM-DD format."
        )

    if "Registration Date" in df.columns:
        reg_parsed = _parse_date_series(df["Registration Date"])
        df["Registration Date"] = reg_parsed.fillna(pd.to_datetime(df["Order Date"])).dt.strftime("%Y-%m-%d")

    # Step 5: Numeric parsing, negative quantity & invalid price handling
    df["Quantity"] = df["Quantity"].apply(_parse_numeric_value)
    neg_qty_mask = df["Quantity"].isna() | (df["Quantity"] <= 0)
    neg_qty_count = int(neg_qty_mask.sum())
    if neg_qty_count > 0:
        # Convert negative magnitudes only? Best practice in validation is to remove/quarantine invalid <=0 rows
        # or if negative sign was typo, log removal for strict retail accuracy.
        df = df.loc[~neg_qty_mask].copy()
        audit_log.append(f"Removed {neg_qty_count} row(s) with missing or non-positive Quantity (<= 0).")
    df["Quantity"] = df["Quantity"].round().astype(int)

    df["Unit Price"] = df["Unit Price"].apply(_parse_numeric_value)
    # Impute missing/invalid Unit Price from Product ID median if available, else drop
    prod_median_price = df.loc[df["Unit Price"] > 0].groupby("Product ID")["Unit Price"].median().to_dict()
    inv_price_mask = df["Unit Price"].isna() | (df["Unit Price"] <= 0)
    inv_price_count = int(inv_price_mask.sum())
    fixed_price_count = 0
    dropped_price_count = 0
    if inv_price_count > 0:
        for idx in df.index[inv_price_mask]:
            pid = df.at[idx, "Product ID"]
            if pid in prod_median_price and prod_median_price[pid] > 0:
                df.at[idx, "Unit Price"] = round(float(prod_median_price[pid]), 2)
                fixed_price_count += 1
            else:
                df.at[idx, "Unit Price"] = np.nan
        still_bad = df["Unit Price"].isna() | (df["Unit Price"] <= 0)
        dropped_price_count = int(still_bad.sum())
        df = df.loc[~still_bad].copy()
        audit_log.append(
            f"Resolved {inv_price_count} invalid Unit Price row(s): "
            f"{fixed_price_count} imputed via product catalog median, {dropped_price_count} unrecoverable removed."
        )
    df["Unit Price"] = df["Unit Price"].astype(float).round(2)

    # Discount normalization (convert e.g. 20 -> 0.20, clamp 0.0..0.90, impute NaN -> 0.0)
    df["Discount"] = df["Discount"].apply(_parse_numeric_value)
    disc_missing = int(df["Discount"].isna().sum())
    df["Discount"] = df["Discount"].fillna(0.0)
    df["Discount"] = df["Discount"].apply(lambda x: x / 100.0 if x > 1.0 else x)
    df["Discount"] = df["Discount"].clip(lower=0.0, upper=0.90).round(2)
    if disc_missing > 0:
        audit_log.append(f"Imputed {disc_missing} missing Discount value(s) with 0.00.")

    # Step 6: Missing categorical/text imputation & casing standardization
    if df["Customer Name"].isna().any():
        miss_cn = int(df["Customer Name"].isna().sum())
        # Try filling from existing Customer ID mapping first
        cid_name_map = df.dropna(subset=["Customer Name"]).groupby("Customer ID")["Customer Name"].first().to_dict()
        df["Customer Name"] = df.apply(
            lambda r: cid_name_map.get(r["Customer ID"], f"Customer {r['Customer ID']}")
            if pd.isna(r["Customer Name"])
            else r["Customer Name"],
            axis=1,
        )
        audit_log.append(f"Imputed {miss_cn} missing Customer Name value(s).")

    if df["Product Name"].isna().any():
        miss_pn = int(df["Product Name"].isna().sum())
        pid_name_map = df.dropna(subset=["Product Name"]).groupby("Product ID")["Product Name"].first().to_dict()
        df["Product Name"] = df.apply(
            lambda r: pid_name_map.get(r["Product ID"], f"Product {r['Product ID']}")
            if pd.isna(r["Product Name"])
            else r["Product Name"],
            axis=1,
        )
        audit_log.append(f"Imputed {miss_pn} missing Product Name value(s).")

    for cat_col, mode_fallback in [("Category", "General Retail"), ("Region", "Central"), ("Payment Method", "Credit Card")]:
        miss_cnt = int(df[cat_col].isna().sum())
        mode_vals = df[cat_col].dropna().mode()
        fill_val = str(mode_vals.iloc[0]) if len(mode_vals) > 0 else mode_fallback
        if miss_cnt > 0:
            df[cat_col] = df[cat_col].fillna(fill_val)
            audit_log.append(f"Imputed {miss_cnt} missing {cat_col} value(s) using mode ('{fill_val}').")
        # Normalize title casing (preserving UPI)
        df[cat_col] = df[cat_col].astype(str).str.strip().apply(
            lambda v: "UPI" if v.upper() == "UPI" else v.title()
        )

    # Step 7: Data validation & Total Amount recomputation
    recomputed = (df["Quantity"] * df["Unit Price"] * (1.0 - df["Discount"])).round(2)
    if "Total Amount" in df.columns:
        prev_total = df["Total Amount"].apply(_parse_numeric_value)
        mismatch_cnt = int((prev_total.isna() | ((prev_total - recomputed).abs() > 0.05)).sum())
        if mismatch_cnt > 0:
            audit_log.append(f"Recalculated and validated {mismatch_cnt} Total Amount value(s).")
    df["Total Amount"] = recomputed

    # Reorder columns cleanly
    ordered_cols = [c for c in CANONICAL_COLUMNS if c in df.columns] + [
        c for c in OPTIONAL_COLUMNS if c in df.columns
    ]
    extra_cols = [c for c in df.columns if c not in ordered_cols]
    df = df[ordered_cols + extra_cols].reset_index(drop=True)

    after_metrics = _compute_quality_metrics(df, stage="after")

    # Save cleaned CSV and XLSX files for download
    stem = re.sub(r"[^A-Za-z0-9_\-]", "_", os.path.splitext(os.path.basename(source_filename))[0])
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    cleaned_csv_name = f"cleaned_{stem}_{timestamp}.csv"
    cleaned_xlsx_name = f"cleaned_{stem}_{timestamp}.xlsx"
    cleaned_csv_path = os.path.join(Config.CLEANED_DIR, cleaned_csv_name)
    cleaned_xlsx_path = os.path.join(Config.CLEANED_DIR, cleaned_xlsx_name)

    df.to_csv(cleaned_csv_path, index=False)
    df.to_excel(cleaned_xlsx_path, index=False, engine="openpyxl")

    # Build column-level comparison summary
    column_summary = []
    for col in df.columns:
        column_summary.append(
            {
                "column": col,
                "dtype": str(df[col].dtype),
                "missing_before": before_metrics["missing_per_column"].get(col, 0),
                "missing_after": after_metrics["missing_per_column"].get(col, 0),
                "unique_values": int(df[col].nunique()),
            }
        )

    preview_rows = df.head(100).fillna("").to_dict(orient="records")

    return {
        "source_filename": source_filename,
        "cleaned_csv_filename": cleaned_csv_name,
        "cleaned_xlsx_filename": cleaned_xlsx_name,
        "cleaned_csv_path": cleaned_csv_path,
        "before": before_metrics,
        "after": after_metrics,
        "audit_log": audit_log,
        "column_summary": column_summary,
        "preview_rows": preview_rows,
        "columns": list(df.columns),
    }


def import_cleaned_csv_to_mysql(csv_path):
    """Upsert cleaned transaction CSV rows into the 4 normalized MySQL tables."""
    df = pd.read_csv(csv_path)
    if df.empty:
        return {"inserted_orders": 0, "inserted_items": 0}

    customers_seen = {}
    products_seen = {}
    orders_seen = {}
    items_list = []

    for _, row in df.iterrows():
        cid = str(row["Customer ID"]).strip()
        cname = str(row.get("Customer Name", f"Customer {cid}")).strip()
        email = str(row.get("Email", "")).strip()
        if not email or email.lower() in {"nan", "none"}:
            safe_cid = re.sub(r"[^a-zA-Z0-9]", "", cid).lower()
            email = f"{safe_cid}@retailmail.com"
        city = str(row.get("City", "")).strip()
        if not city or city.lower() in {"nan", "none"}:
            city = str(row.get("Region", "Central")).strip()
        reg_date = str(row.get("Registration Date", row["Order Date"])).strip()
        if not reg_date or reg_date.lower() in {"nan", "none"}:
            reg_date = str(row["Order Date"]).strip()

        customers_seen[cid] = (cid, cname, email, city, reg_date)

        pid = str(row["Product ID"]).strip()
        pname = str(row.get("Product Name", f"Product {pid}")).strip()
        category = str(row.get("Category", "General Retail")).strip()
        uprice = round(float(row["Unit Price"]), 2)
        products_seen[pid] = (pid, pname, category, uprice)

        oid = str(row["Order ID"]).strip()
        odate = str(row["Order Date"]).strip()
        pmethod = str(row.get("Payment Method", "Credit Card")).strip()
        region = str(row.get("Region", "Central")).strip()
        orders_seen[oid] = (oid, cid, odate, pmethod, region)

        qty = int(row["Quantity"])
        disc = round(float(row.get("Discount", 0.0)), 2)
        items_list.append((oid, pid, qty, uprice, disc))

    with get_db_cursor(dictionary=False, commit=True) as cursor:
        cursor.executemany(
            """
            INSERT INTO Customers (customer_id, customer_name, email, city, registration_date)
            VALUES (%s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                customer_name = VALUES(customer_name),
                city = VALUES(city)
            """,
            list(customers_seen.values()),
        )
        cursor.executemany(
            """
            INSERT INTO Products (product_id, product_name, category, unit_price)
            VALUES (%s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                product_name = VALUES(product_name),
                category = VALUES(category),
                unit_price = VALUES(unit_price)
            """,
            list(products_seen.values()),
        )
        cursor.executemany(
            """
            INSERT INTO Orders (order_id, customer_id, order_date, payment_method, region)
            VALUES (%s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                order_date = VALUES(order_date),
                payment_method = VALUES(payment_method),
                region = VALUES(region)
            """,
            list(orders_seen.values()),
        )
        cursor.executemany(
            """
            INSERT INTO OrderItems (order_id, product_id, quantity, unit_price, discount)
            VALUES (%s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                quantity = VALUES(quantity),
                unit_price = VALUES(unit_price),
                discount = VALUES(discount)
            """,
            items_list,
        )

    return {
        "customers_upserted": len(customers_seen),
        "products_upserted": len(products_seen),
        "orders_upserted": len(orders_seen),
        "items_upserted": len(items_list),
    }
