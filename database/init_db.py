"""Database initialization and seeding script for MySQL 8.0."""
import os
import sys
import pandas as pd
from werkzeug.security import generate_password_hash

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from config import Config
from backend.db import get_server_connection, reset_pool
from backend.data_generator import generate_retail_dataset


def init_schema_and_seed(force_reseed=False):
    """Create database, tables from schema.sql, default admin, and seed 1,400+ retail records."""
    Config.ensure_directories()

    # Step 1: Create database and tables using schema.sql
    schema_path = os.path.join(BASE_DIR, "database", "schema.sql")
    with open(schema_path, "r", encoding="utf-8") as f:
        schema_sql = f.read()

    conn = get_server_connection(use_database=False)
    cursor = conn.cursor()
    try:
        statements = [stmt.strip() for stmt in schema_sql.split(";") if stmt.strip()]
        for stmt in statements:
            cursor.execute(stmt)
        conn.commit()
    finally:
        cursor.close()
        conn.close()

    reset_pool()

    # Step 2: Seed default admin user and relational retail data
    conn = get_server_connection(use_database=True)
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT COUNT(*) FROM Admins")
        admin_count = cursor.fetchone()[0]
        if admin_count == 0:
            cursor.execute(
                """
                INSERT INTO Admins (full_name, username, email, password_hash, role)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    "System Administrator",
                    "admin",
                    "admin@retailanalytics.com",
                    generate_password_hash("Admin@123"),
                    "Administrator",
                ),
            )
            conn.commit()

        cursor.execute("SELECT COUNT(*) FROM OrderItems")
        existing_items = cursor.fetchone()[0]
        if existing_items > 0 and not force_reseed:
            return {
                "seeded": False,
                "message": f"Database already contains {existing_items} order items.",
            }

        if force_reseed:
            cursor.execute("SET FOREIGN_KEY_CHECKS = 0")
            cursor.execute("TRUNCATE TABLE OrderItems")
            cursor.execute("TRUNCATE TABLE Orders")
            cursor.execute("TRUNCATE TABLE Products")
            cursor.execute("TRUNCATE TABLE Customers")
            cursor.execute("SET FOREIGN_KEY_CHECKS = 1")
            conn.commit()

        customers_df, products_df, orders_df, order_items_df, _ = generate_retail_dataset(save_csv=True)

        cursor.executemany(
            """
            INSERT INTO Customers (customer_id, customer_name, email, city, registration_date)
            VALUES (%s, %s, %s, %s, %s)
            """,
            [tuple(x) for x in customers_df[["customer_id", "customer_name", "email", "city", "registration_date"]].values],
        )

        cursor.executemany(
            """
            INSERT INTO Products (product_id, product_name, category, unit_price)
            VALUES (%s, %s, %s, %s)
            """,
            [
                (r["product_id"], r["product_name"], r["category"], float(r["unit_price"]))
                for _, r in products_df.iterrows()
            ],
        )

        cursor.executemany(
            """
            INSERT INTO Orders (order_id, customer_id, order_date, payment_method, region)
            VALUES (%s, %s, %s, %s, %s)
            """,
            [tuple(x) for x in orders_df[["order_id", "customer_id", "order_date", "payment_method", "region"]].values],
        )

        cursor.executemany(
            """
            INSERT INTO OrderItems (order_id, product_id, quantity, unit_price, discount)
            VALUES (%s, %s, %s, %s, %s)
            """,
            [
                (
                    r["order_id"],
                    r["product_id"],
                    int(r["quantity"]),
                    float(r["unit_price"]),
                    float(r["discount"]),
                )
                for _, r in order_items_df.iterrows()
            ],
        )

        conn.commit()
        return {
            "seeded": True,
            "customers": len(customers_df),
            "products": len(products_df),
            "orders": len(orders_df),
            "order_items": len(order_items_df),
        }
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    reseed = "--reseed" in sys.argv
    result = init_schema_and_seed(force_reseed=reseed)
    print("DB Init Result:", result)
