# RETAIL SALES AND CUSTOMER BEHAVIOR ANALYSIS (RetailPulse BI)

A full-stack, industry-grade Business Intelligence & Predictive Analytics web application built with **Python, Flask, MySQL, Pandas, NumPy, Scikit-Learn, Plotly, Matplotlib, ReportLab, and Bootstrap 5**.

---

## Key Features (9 Modules & 12 Pages)

1. **Module 1 — Admin Authentication & Session Management** (`/login`, `/register`, `/logout`)
   - Password hashing via Werkzeug (`PBKDF2-SHA256`), MySQL-backed admin accounts, secure Flask session cookies, and `@login_required` guards on pages & REST APIs.
2. **Module 2 — Executive Main Dashboard** (`/dashboard`)
   - 6 live KPI cards (Total Revenue, Total Orders, Total Customers, Total Products, Average Order Value, Total Quantity Sold), monthly revenue & order trends, category donut, top 10 products, regional/payment channels, and searchable recent orders table.
3. **Module 3 — Sales Performance Analytics** (`/sales-analytics`)
   - Interactive granularity switching (**Daily, Weekly, Monthly, Yearly**), 3-period moving average, period-over-period growth %, Year-over-Year overlay, region-wise, category-wise, and product-wise breakdowns.
4. **Module 4 — Customer Behavior Analytics** (`/customer-analytics`)
   - New vs Returning customer cohorts, purchase frequency distribution, spending buckets, loyalty tiers (Platinum/Gold/Silver/Bronze), category & payment preferences, RFM scoring (`1–5`), Customer Lifetime Value (CLV) estimation, and individual customer purchase history inspector.
5. **Module 5 — Data Upload & Automated Data Cleaning Studio** (`/data-upload`, `/data-cleaning`)
   - Supports `.csv`, `.xlsx`, `.xls` uploads. Performs missing value detection/imputation, exact & line-item deduplication, negative quantity removal, invalid price resolution, date standardization (`YYYY-MM-DD`), dtype conversion, `Total Amount` validation, Before-vs-After Quality Reports, cleaned CSV/XLSX downloads, and one-click MySQL upsert.
6. **Module 6 — Product & Category Analytics** (`/product-analytics`)
   - Top-selling vs low-performing SKUs, category bubble analysis, monthly category demand trends, Pareto revenue contribution, and multi-product side-by-side comparison.
7. **Module 7 — Machine Learning** (`/customer-segmentation`, `/sales-forecasting`)
   - **K-Means Customer Segmentation (`k=4`)**: StandardScaler + KMeans on RFM features, Silhouette Score & Elbow Inertia curve, mapped to **High-Value Customers**, **Regular Customers**, **New Customers**, and **At-Risk Customers** with strategic recommendations.
   - **Sales Forecasting**: Scikit-learn `Ridge` regression with trend + Fourier seasonal harmonics, 3/6/12-month horizons, 95% confidence bands, MAE/RMSE/MAPE/R² evaluation, interactive Plotly chart, and Matplotlib diagnostic plot.
8. **Module 8 — Dynamic Interactive Filters**
   - Real-time SQL filtering by Date Range, Product Category, Customer ID, Region, and Payment Method across all dashboards, charts, ML pipelines, and reports.
9. **Module 9 — Executive Reports & Exports** (`/reports`)
   - Live previews and downloadable **CSV** and **PDF (ReportLab)** reports for Sales, Customers, and Products, plus downloadable raw & cleaned datasets.

---

## Project Structure

```
Retail_Sales_Customer_Analysis/
├── app.py                              # Flask app, routes, auth guards, REST APIs
├── config.py                           # Environment configuration & directory paths
├── requirements.txt                    # Python dependencies
├── .env.example                        # Environment variables template
├── README.md                           # Project documentation
├── frontend/
│   └── design_system.md                # UI tokens & layout architecture
├── backend/
│   ├── __init__.py
│   ├── db.py                           # MySQL connection pool & query utilities
│   ├── auth.py                         # Login, registration & session management
│   ├── data_generator.py               # Realistic 1,686-row retail dataset generator
│   ├── data_cleaning.py                # 8-step data cleaning & quality report engine
│   ├── analytics.py                    # SQL + Pandas analytics across all modules
│   ├── ml_models.py                    # K-Means segmentation & Ridge sales forecasting
│   └── report_generator.py             # CSV & ReportLab PDF export generator
├── database/
│   ├── schema.sql                      # 4 relational tables + Admins + constraints/indexes
│   ├── views_and_queries.sql           # Analytical SQL views & queries
│   └── init_db.py                      # Schema creator & MySQL seeder
├── datasets/
│   ├── retail_transactions.csv         # 1,686 clean transaction records
│   └── sample_dirty_retail_data.csv    # Messy sample dataset for Data Cleaning demo
├── models/                             # Saved Scikit-Learn joblib models
├── templates/                          # 12 Bootstrap 5 Jinja2 pages + base & filter partial
├── static/
│   ├── css/style.css                   # Blue/white/purple theme + light/dark mode
│   └── js/                             # main.js & charts.js (Plotly + Module 8 filters)
└── reports/                            # Generated CSV/PDF exports & cleaned datasets
```

---

## Installation & Setup

### 1. Prerequisites
- Python 3.7+ (tested on Python 3.7.0)
- MySQL Server 8.0+

### 2. Install Dependencies
```bash
cd Retail_Sales_Customer_Analysis
pip install -r requirements.txt
```

### 3. Configure MySQL Environment
Copy `.env.example` to `.env` and enter your MySQL credentials:
```bash
copy .env.example .env
```
Edit `.env`:
```ini
SECRET_KEY=your-secret-key
MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=YOUR_MYSQL_PASSWORD
MYSQL_DATABASE=retail_analytics_db
```

### 4. Initialize MySQL Database & Seed Sample Data
```bash
python database/init_db.py
```
This executes `database/schema.sql` (creating `Customers`, `Products`, `Orders`, `OrderItems`, and `Admins`), creates the default admin account, and seeds 220 customers, 40 products, 960 orders, and 1,686 order items.

Default Admin Login:
- **Username:** `admin`
- **Password:** `Admin@123`

### 5. Run the Application
```bash
python app.py
```
Open your browser and visit: `http://127.0.0.1:5000`

---

## Relational Database Schema

- **Customers** (`customer_id` PK, `customer_name`, `email` UNIQUE, `city` INDEX, `registration_date` INDEX)
- **Products** (`product_id` PK, `product_name`, `category` INDEX, `unit_price` CHECK >= 0)
- **Orders** (`order_id` PK, `customer_id` FK, `order_date` INDEX, `payment_method` INDEX, `region` INDEX)
- **OrderItems** (`item_id` PK AUTO_INCREMENT, `order_id` FK, `product_id` FK, `quantity` CHECK > 0, `unit_price`, `discount` CHECK 0..1)
- **Admins** (`admin_id` PK, `full_name`, `username` UNIQUE, `email` UNIQUE, `password_hash`, `role`)
