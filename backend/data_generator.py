"""Realistic retail dataset generator for 1,400+ consistent transaction records."""
import os
import random
from datetime import datetime, timedelta
import numpy as np
import pandas as pd
from config import Config

SEED = 42

FIRST_NAMES = [
    "Aarav", "Vivaan", "Aditya", "Vihaan", "Arjun", "Sai", "Reyansh", "Ayaan",
    "Krishna", "Ishaan", "Diya", "Ananya", "Saanvi", "Aadhya", "Kiara", "Myra",
    "Pari", "Riya", "Navya", "Ira", "Rohan", "Kabir", "Neha", "Priya",
    "Sneha", "Vikram", "Karan", "Meera", "Pooja", "Rahul", "Siddharth", "Tanvi",
    "Nikhil", "Shruti", "Dev", "Maya", "Harsh", "Kriti", "Yash", "Nandini",
]

LAST_NAMES = [
    "Sharma", "Verma", "Patel", "Reddy", "Nair", "Mehta", "Gupta", "Iyer",
    "Joshi", "Kulkarni", "Rao", "Malhotra", "Singh", "Bhat", "Kapoor", "Das",
    "Chauhan", "Bose", "Menon", "Saxena", "Agarwal", "Chopra", "Desai", "Sen",
]

REGION_CITIES = {
    "North": ["New Delhi", "Chandigarh", "Jaipur", "Lucknow"],
    "South": ["Bengaluru", "Chennai", "Hyderabad", "Kochi"],
    "West": ["Mumbai", "Pune", "Ahmedabad", "Surat"],
    "East": ["Kolkata", "Bhubaneswar", "Patna", "Guwahati"],
    "Central": ["Indore", "Bhopal", "Nagpur", "Raipur"],
}

PAYMENT_METHODS = [
    ("Credit Card", 0.28),
    ("UPI", 0.30),
    ("Debit Card", 0.18),
    ("Net Banking", 0.10),
    ("Digital Wallet", 0.08),
    ("Cash on Delivery", 0.06),
]

PRODUCTS_CATALOG = [
    # Electronics
    ("PROD-101", "Wireless Noise-Canceling Headphones", "Electronics", 149.99),
    ("PROD-102", "Smart Fitness Watch Pro", "Electronics", 199.99),
    ("PROD-103", "USB-C Fast Charging Hub", "Electronics", 39.99),
    ("PROD-104", "Bluetooth Portable Speaker", "Electronics", 79.99),
    ("PROD-105", "4K Webcam Ultra HD", "Electronics", 119.99),
    ("PROD-106", "Mechanical Gaming Keyboard", "Electronics", 94.99),
    ("PROD-107", "Ergonomic Wireless Mouse", "Electronics", 44.99),
    ("PROD-108", "27-Inch IPS Office Monitor", "Electronics", 289.99),
    # Fashion & Apparel
    ("PROD-201", "Classic Denim Jacket", "Fashion & Apparel", 69.99),
    ("PROD-202", "Cotton Oxford Casual Shirt", "Fashion & Apparel", 38.99),
    ("PROD-203", "Running Sneakers AirFlex", "Fashion & Apparel", 89.99),
    ("PROD-204", "Slim Fit Chino Trousers", "Fashion & Apparel", 49.99),
    ("PROD-205", "Merino Wool Crew Sweater", "Fashion & Apparel", 74.99),
    ("PROD-206", "Leather Crossbody Tote Bag", "Fashion & Apparel", 115.00),
    ("PROD-207", "Polarized Aviator Sunglasses", "Fashion & Apparel", 54.99),
    # Home & Kitchen
    ("PROD-301", "Programmable Espresso Maker", "Home & Kitchen", 189.99),
    ("PROD-302", "Stainless Steel Air Fryer 5L", "Home & Kitchen", 129.99),
    ("PROD-303", "Non-Stick Ceramic Cookware Set", "Home & Kitchen", 159.99),
    ("PROD-304", "HEPA Smart Air Purifier", "Home & Kitchen", 174.99),
    ("PROD-305", "Memory Foam Orthopedic Pillow", "Home & Kitchen", 42.99),
    ("PROD-306", "LED Desk Lamp with Dimmer", "Home & Kitchen", 34.99),
    ("PROD-307", "Insulated Vacuum Flask 1L", "Home & Kitchen", 26.99),
    # Beauty & Personal Care
    ("PROD-401", "Vitamin C Brightening Serum", "Beauty & Personal Care", 32.99),
    ("PROD-402", "Hydrating Hyaluronic Moisturizer", "Beauty & Personal Care", 28.99),
    ("PROD-403", "Ionic Salon Hair Dryer", "Beauty & Personal Care", 64.99),
    ("PROD-404", "Organic Argan Hair Oil", "Beauty & Personal Care", 22.99),
    ("PROD-405", "Electric Sonic Toothbrush", "Beauty & Personal Care", 58.99),
    ("PROD-406", "Charcoal Detox Face Cleanser", "Beauty & Personal Care", 19.99),
    # Sports & Fitness
    ("PROD-501", "Anti-Slip TPE Yoga Mat", "Sports & Fitness", 35.99),
    ("PROD-502", "Adjustable Dumbbell Pair 20kg", "Sports & Fitness", 145.00),
    ("PROD-503", "Resistance Bands 5-Pack Set", "Sports & Fitness", 24.99),
    ("PROD-504", "Insulated Sports Hydration Bottle", "Sports & Fitness", 21.99),
    ("PROD-505", "Digital Jump Rope Counter", "Sports & Fitness", 18.99),
    ("PROD-506", "Foam Muscle Recovery Roller", "Sports & Fitness", 29.99),
    # Books & Stationery
    ("PROD-601", "Data Science & Analytics Handbook", "Books & Stationery", 45.00),
    ("PROD-602", "Hardcover Dotted Bullet Journal", "Books & Stationery", 16.99),
    ("PROD-603", "Fountain Pen Executive Gift Set", "Books & Stationery", 52.00),
    ("PROD-604", "Python for Business Intelligence", "Books & Stationery", 48.50),
    ("PROD-605", "Desk Organizer Bamboo Caddy", "Books & Stationery", 31.99),
    ("PROD-606", "Ergonomic Laptop Stand Riser", "Books & Stationery", 41.99),
]


def _weighted_choice(rng, choices):
    items, weights = zip(*choices)
    return rng.choices(items, weights=weights, k=1)[0]


def generate_retail_dataset(
    n_customers=220,
    n_orders=960,
    start_date_str="2024-12-01",
    end_date_str="2026-11-30",
    save_csv=True,
):
    """
    Generate normalized Customers, Products, Orders, OrderItems DataFrames
    plus a denormalized retail_transactions DataFrame (>1,400 line items).
    """
    rng = random.Random(SEED)
    np_rng = np.random.RandomState(SEED)

    start_dt = datetime.strptime(start_date_str, "%Y-%m-%d")
    end_dt = datetime.strptime(end_date_str, "%Y-%m-%d")
    total_days = (end_dt - start_dt).days

    # 1. Products
    products_df = pd.DataFrame(
        PRODUCTS_CATALOG,
        columns=["product_id", "product_name", "category", "unit_price"],
    )

    # 2. Customers with distinct behavioral archetypes for realistic K-Means clustering
    # Archetypes: vip (18%), regular (42%), new (20%), at_risk (20%)
    archetypes = (
        ["vip"] * int(n_customers * 0.18)
        + ["regular"] * int(n_customers * 0.42)
        + ["new"] * int(n_customers * 0.20)
    )
    while len(archetypes) < n_customers:
        archetypes.append("at_risk")
    rng.shuffle(archetypes)

    customers_rows = []
    customer_meta = {}
    used_emails = set()

    for idx in range(1, n_customers + 1):
        cid = f"CUST-{1000 + idx}"
        fname = rng.choice(FIRST_NAMES)
        lname = rng.choice(LAST_NAMES)
        full_name = f"{fname} {lname}"
        email = f"{fname.lower()}.{lname.lower()}{1000 + idx}@retailmail.com"
        while email in used_emails:
            email = f"{fname.lower()}.{lname.lower()}{1000 + idx}x@retailmail.com"
        used_emails.add(email)

        region = rng.choice(list(REGION_CITIES.keys()))
        city = rng.choice(REGION_CITIES[region])
        arch = archetypes[idx - 1]

        if arch == "new":
            # Registered in the last 60 days
            reg_offset = rng.randint(max(0, total_days - 60), total_days - 3)
        elif arch == "at_risk":
            reg_offset = rng.randint(0, int(total_days * 0.45))
        else:
            reg_offset = rng.randint(0, int(total_days * 0.65))

        reg_date = (start_dt + timedelta(days=reg_offset)).strftime("%Y-%m-%d")
        customers_rows.append(
            {
                "customer_id": cid,
                "customer_name": full_name,
                "email": email,
                "city": city,
                "registration_date": reg_date,
            }
        )
        customer_meta[cid] = {
            "region": region,
            "arch": arch,
            "reg_date": datetime.strptime(reg_date, "%Y-%m-%d"),
            "fav_category": rng.choice(products_df["category"].unique().tolist()),
        }

    customers_df = pd.DataFrame(customers_rows)

    # 3. Orders & OrderItems with monthly growth + seasonal peaks
    orders_rows = []
    order_items_rows = []

    # Build month weight distribution (24 months with upward growth + Q4 holiday spike)
    month_starts = pd.date_range(start=start_dt, end=end_dt, freq="MS")
    month_weights = []
    for m_idx, m_dt in enumerate(month_starts):
        trend = 1.0 + 0.032 * m_idx  # steady growth over 24 months
        season = 1.0
        if m_dt.month in (11, 12):
            season = 1.48  # festive / holiday peak
        elif m_dt.month in (6, 7):
            season = 1.18  # mid-year sale
        elif m_dt.month in (2, 8):
            season = 0.88
        month_weights.append(trend * season)
    month_weights = np.array(month_weights) / np.sum(month_weights)

    # Allocate orders by archetype behavior
    vip_cids = [c for c, m in customer_meta.items() if m["arch"] == "vip"]
    reg_cids = [c for c, m in customer_meta.items() if m["arch"] == "regular"]
    new_cids = [c for c, m in customer_meta.items() if m["arch"] == "new"]
    risk_cids = [c for c, m in customer_meta.items() if m["arch"] == "at_risk"]

    # Pre-assign order dates and customer IDs
    order_assignments = []
    # Guarantee new customers have 1-2 recent orders and at-risk have older orders only
    for cid in new_cids:
        reg_dt = customer_meta[cid]["reg_date"]
        span = max(1, (end_dt - reg_dt).days)
        for _ in range(rng.choice([1, 1, 2])):
            odt = reg_dt + timedelta(days=rng.randint(0, span))
            order_assignments.append((cid, odt))

    for cid in risk_cids:
        reg_dt = customer_meta[cid]["reg_date"]
        cutoff = end_dt - timedelta(days=150)
        max_dt = max(reg_dt + timedelta(days=5), cutoff)
        span = max(1, (max_dt - reg_dt).days)
        for _ in range(rng.choice([1, 2, 2])):
            odt = reg_dt + timedelta(days=rng.randint(0, span))
            order_assignments.append((cid, min(odt, cutoff)))

    # Remaining orders distributed between VIP (heavy) and Regular customers
    while len(order_assignments) < n_orders:
        m_idx = int(np_rng.choice(len(month_starts), p=month_weights))
        m_start = month_starts[m_idx].to_pydatetime()
        next_m = (m_start.replace(day=28) + timedelta(days=4)).replace(day=1)
        m_end = min(end_dt, next_m - timedelta(days=1))
        day_offset = rng.randint(0, max(0, (m_end - m_start).days))
        odt = m_start + timedelta(days=day_offset)

        if rng.random() < 0.42:
            cid = rng.choice(vip_cids)
        else:
            cid = rng.choice(reg_cids)
        reg_dt = customer_meta[cid]["reg_date"]
        if odt < reg_dt:
            odt = reg_dt + timedelta(days=rng.randint(0, max(1, (end_dt - reg_dt).days)))
        order_assignments.append((cid, odt))

    # Sort chronologically and assign Order IDs
    order_assignments.sort(key=lambda x: x[1])
    products_by_cat = {
        cat: grp.to_dict("records") for cat, grp in products_df.groupby("category")
    }
    all_products = products_df.to_dict("records")

    for o_idx, (cid, odt) in enumerate(order_assignments, start=1):
        oid = f"ORD-{10000 + o_idx}"
        meta = customer_meta[cid]
        region = meta["region"] if rng.random() < 0.88 else rng.choice(list(REGION_CITIES.keys()))
        payment = _weighted_choice(rng, PAYMENT_METHODS)

        orders_rows.append(
            {
                "order_id": oid,
                "customer_id": cid,
                "order_date": odt.strftime("%Y-%m-%d"),
                "payment_method": payment,
                "region": region,
            }
        )

        # VIP orders have more items and higher-priced products/quantities
        if meta["arch"] == "vip":
            n_items = rng.choices([1, 2, 3, 4], weights=[0.25, 0.38, 0.25, 0.12], k=1)[0]
            qty_choices = [1, 2, 3, 4, 5]
            qty_weights = [0.25, 0.35, 0.22, 0.12, 0.06]
        else:
            n_items = rng.choices([1, 2, 3], weights=[0.62, 0.28, 0.10], k=1)[0]
            qty_choices = [1, 2, 3]
            qty_weights = [0.65, 0.25, 0.10]

        chosen_pids = set()
        for _ in range(n_items):
            # Customer affinity to favorite category 55% of the time
            if rng.random() < 0.55:
                pool = products_by_cat[meta["fav_category"]]
            else:
                pool = all_products
            prod = rng.choice(pool)
            attempts = 0
            while prod["product_id"] in chosen_pids and attempts < 10:
                prod = rng.choice(all_products)
                attempts += 1
            if prod["product_id"] in chosen_pids:
                continue
            chosen_pids.add(prod["product_id"])

            qty = rng.choices(qty_choices, weights=qty_weights, k=1)[0]
            discount = rng.choices(
                [0.00, 0.05, 0.10, 0.15, 0.20, 0.25],
                weights=[0.42, 0.20, 0.18, 0.10, 0.07, 0.03],
                k=1,
            )[0]
            order_items_rows.append(
                {
                    "order_id": oid,
                    "product_id": prod["product_id"],
                    "quantity": qty,
                    "unit_price": round(float(prod["unit_price"]), 2),
                    "discount": discount,
                }
            )

    orders_df = pd.DataFrame(orders_rows)
    order_items_df = pd.DataFrame(order_items_rows)

    # Build denormalized flat transaction CSV consistent with all 4 relational tables
    flat_df = (
        order_items_df.merge(orders_df, on="order_id", how="inner")
        .merge(customers_df, on="customer_id", how="inner")
        .merge(products_df[["product_id", "product_name", "category"]], on="product_id", how="inner")
    )
    flat_df["total_amount"] = (
        flat_df["quantity"] * flat_df["unit_price"] * (1.0 - flat_df["discount"])
    ).round(2)

    flat_export = flat_df[
        [
            "order_id",
            "order_date",
            "customer_id",
            "customer_name",
            "email",
            "city",
            "registration_date",
            "product_id",
            "product_name",
            "category",
            "quantity",
            "unit_price",
            "discount",
            "total_amount",
            "region",
            "payment_method",
        ]
    ].rename(
        columns={
            "order_id": "Order ID",
            "order_date": "Order Date",
            "customer_id": "Customer ID",
            "customer_name": "Customer Name",
            "email": "Email",
            "city": "City",
            "registration_date": "Registration Date",
            "product_id": "Product ID",
            "product_name": "Product Name",
            "category": "Category",
            "quantity": "Quantity",
            "unit_price": "Unit Price",
            "discount": "Discount",
            "total_amount": "Total Amount",
            "region": "Region",
            "payment_method": "Payment Method",
        }
    )

    if save_csv:
        Config.ensure_directories()
        clean_path = os.path.join(Config.DATASETS_DIR, "retail_transactions.csv")
        flat_export.to_csv(clean_path, index=False)

        # Create realistic dirty sample dataset for Module 5 Data Cleaning demonstration
        dirty_df = flat_export.sample(n=min(180, len(flat_export)), random_state=SEED).copy().reset_index(drop=True)
        # Convert numeric columns to object where strings/messy entries will be injected
        dirty_df["Order Date"] = dirty_df["Order Date"].astype(object)
        dirty_df["Quantity"] = dirty_df["Quantity"].astype(object)
        dirty_df["Unit Price"] = dirty_df["Unit Price"].astype(object)
        dirty_df["Discount"] = dirty_df["Discount"].astype(object)

        # Inject missing values
        for idx in [3, 14, 29, 44, 67, 89, 112]:
            dirty_df.loc[idx, "Customer Name"] = None
        for idx in [7, 25, 53, 98, 134]:
            dirty_df.loc[idx, "Region"] = ""
        for idx in [11, 36, 72, 120]:
            dirty_df.loc[idx, "Payment Method"] = np.nan
        for idx in [19, 61, 105]:
            dirty_df.loc[idx, "Discount"] = np.nan

        # Inject negative or zero quantities
        for idx, val in [(5, -3), (22, -1), (48, 0), (83, -5), (141, -2)]:
            dirty_df.loc[idx, "Quantity"] = val

        # Inject invalid prices (negative, zero, currency symbol strings)
        dirty_df.loc[9, "Unit Price"] = -45.00
        dirty_df.loc[31, "Unit Price"] = 0.00
        dirty_df.loc[58, "Unit Price"] = "$129.99"
        dirty_df.loc[94, "Unit Price"] = -19.50
        dirty_df.loc[128, "Unit Price"] = "N/A"

        # Inject mixed date formats & invalid date
        dirty_df.loc[12, "Order Date"] = "15/03/2025"
        dirty_df.loc[39, "Order Date"] = "07-11-2025"
        dirty_df.loc[77, "Order Date"] = "2026/04/19"
        dirty_df.loc[115, "Order Date"] = "Nov 05, 2025"
        dirty_df.loc[150, "Order Date"] = "invalid-date"

        # Inject percentage strings in Discount and wrong Total Amount
        dirty_df.loc[16, "Discount"] = "15%"
        dirty_df.loc[64, "Discount"] = 20  # 20% expressed as whole number
        dirty_df.loc[101, "Total Amount"] = 99999.99  # inconsistent total

        # Inject whitespace issues
        dirty_df.loc[20, "Category"] = "  electronics  "
        dirty_df.loc[70, "Region"] = " north "

        # Inject exact duplicate rows
        dup_rows = dirty_df.iloc[[0, 1, 2, 10, 24, 50]].copy()
        dirty_df = pd.concat([dirty_df, dup_rows], ignore_index=True)

        dirty_path = os.path.join(Config.DATASETS_DIR, "sample_dirty_retail_data.csv")
        dirty_df.to_csv(dirty_path, index=False)

    return customers_df, products_df, orders_df, order_items_df, flat_export


if __name__ == "__main__":
    c_df, p_df, o_df, oi_df, flat_df = generate_retail_dataset(save_csv=True)
    print(
        f"Generated: Customers={len(c_df)}, Products={len(p_df)}, "
        f"Orders={len(o_df)}, OrderItems={len(oi_df)}, FlatRows={len(flat_df)}"
    )
