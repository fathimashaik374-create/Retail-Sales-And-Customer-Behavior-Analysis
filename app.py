"""Main Flask application for Retail Sales and Customer Behavior Analysis."""
import os
from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    session,
    flash,
    jsonify,
    send_from_directory,
    send_file,
)
from werkzeug.utils import secure_filename

from config import Config
from backend.db import test_connection
from backend.auth import (
    login_required,
    authenticate_admin,
    register_admin,
    start_admin_session,
    clear_admin_session,
)
from backend.analytics import (
    parse_filters,
    get_filter_options,
    get_dashboard_data,
    get_sales_analysis,
    get_customer_analysis,
    get_product_analysis,
    clean_for_json,
)
from backend.data_cleaning import (
    read_uploaded_dataframe,
    clean_retail_dataframe,
    import_cleaned_csv_to_mysql,
)
from backend.ml_models import run_customer_segmentation, run_sales_forecasting
from backend.report_generator import (
    build_report_dataframe,
    generate_csv_export,
    generate_pdf_export,
    list_available_datasets,
)

app = Flask(__name__)
app.config.from_object(Config)
Config.ensure_directories()


def _allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in Config.ALLOWED_EXTENSIONS


@app.context_processor
def inject_global_context():
    """Inject admin session info and active navigation state into all templates."""
    return {
        "current_admin": {
            "id": session.get("admin_id"),
            "name": session.get("admin_name", "Admin"),
            "username": session.get("admin_username", ""),
            "role": session.get("admin_role", "Analyst"),
        }
    }


# ---------------------------------------------------------------------------
# MODULE 1: AUTHENTICATION ROUTES (Login, Register, Logout)
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    if session.get("admin_id"):
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("admin_id"):
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        identifier = request.form.get("username", "")
        password = request.form.get("password", "")
        try:
            admin, err = authenticate_admin(identifier, password)
        except Exception as exc:
            err = f"Database connection error: {exc}"
            admin = None

        if err:
            flash(err, "danger")
            return render_template("login.html")

        start_admin_session(admin)
        flash(f"Welcome back, {admin['full_name']}!", "success")
        next_url = request.args.get("next")
        if next_url and next_url.startswith("/"):
            return redirect(next_url)
        return redirect(url_for("dashboard"))

    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if session.get("admin_id"):
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        full_name = request.form.get("full_name", "")
        username = request.form.get("username", "")
        email = request.form.get("email", "")
        role = request.form.get("role", "Analyst")
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        try:
            admin, err = register_admin(full_name, username, email, password, confirm_password, role)
        except Exception as exc:
            err = f"Registration failed: {exc}"
            admin = None

        if err:
            flash(err, "danger")
            return render_template("register.html")

        flash("Account created successfully! Please sign in.", "success")
        return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/logout")
def logout():
    clear_admin_session()
    flash("You have been logged out securely.", "info")
    return redirect(url_for("login"))


# ---------------------------------------------------------------------------
# APPLICATION PAGES (12 Total Pages)
# ---------------------------------------------------------------------------

@app.route("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html", active_page="dashboard")


@app.route("/sales-analytics")
@login_required
def sales_analytics():
    return render_template("sales_analytics.html", active_page="sales")


@app.route("/customer-analytics")
@login_required
def customer_analytics():
    return render_template("customer_analytics.html", active_page="customers")


@app.route("/product-analytics")
@login_required
def product_analytics():
    return render_template("product_analytics.html", active_page="products")


@app.route("/data-upload")
@login_required
def data_upload():
    return render_template("data_upload.html", active_page="upload")


@app.route("/data-cleaning")
@login_required
def data_cleaning():
    return render_template(
        "data_cleaning.html",
        active_page="cleaning",
        last_uploaded_name=session.get("last_uploaded_name"),
    )


@app.route("/customer-segmentation")
@login_required
def customer_segmentation():
    return render_template("customer_segmentation.html", active_page="segmentation")


@app.route("/sales-forecasting")
@login_required
def sales_forecasting():
    return render_template("sales_forecasting.html", active_page="forecasting")


@app.route("/reports")
@login_required
def reports():
    return render_template("reports.html", active_page="reports")


@app.route("/about")
@login_required
def about():
    return render_template("about.html", active_page="about")


# ---------------------------------------------------------------------------
# JSON APIs FOR INTERACTIVE DASHBOARDS, FILTERS, ML & CLEANING
# ---------------------------------------------------------------------------

@app.route("/api/health")
def api_health():
    ok, msg = test_connection()
    return jsonify({"status": "ok" if ok else "error", "database": msg}), (200 if ok else 500)


@app.route("/api/filters")
@login_required
def api_filters():
    return jsonify(get_filter_options())


@app.route("/api/dashboard")
@login_required
def api_dashboard():
    filters = parse_filters(request.args)
    return jsonify(get_dashboard_data(filters))


@app.route("/api/sales")
@login_required
def api_sales():
    filters = parse_filters(request.args)
    granularity = request.args.get("granularity", "monthly")
    return jsonify(get_sales_analysis(filters, granularity=granularity))


@app.route("/api/customers")
@login_required
def api_customers():
    filters = parse_filters(request.args)
    selected_cid = request.args.get("selected_customer_id")
    return jsonify(get_customer_analysis(filters, selected_customer_id=selected_cid))


@app.route("/api/products")
@login_required
def api_products():
    filters = parse_filters(request.args)
    compare_raw = request.args.get("compare_ids", "")
    compare_ids = [x.strip() for x in compare_raw.split(",") if x.strip()]
    return jsonify(get_product_analysis(filters, compare_ids=compare_ids))


@app.route("/api/ml/segmentation")
@login_required
def api_ml_segmentation():
    filters = parse_filters(request.args)
    return jsonify(run_customer_segmentation(filters))


@app.route("/api/ml/forecast")
@login_required
def api_ml_forecast():
    filters = parse_filters(request.args)
    horizon = request.args.get("horizon", 6)
    return jsonify(run_sales_forecasting(filters, horizon=horizon))


# ---------------------------------------------------------------------------
# MODULE 5: DATA UPLOAD & CLEANING APIs
# ---------------------------------------------------------------------------

@app.route("/api/upload", methods=["POST"])
@login_required
def api_upload_dataset():
    if "file" not in request.files:
        return jsonify({"error": "No file part provided."}), 400
    file = request.files["file"]
    if not file or file.filename == "":
        return jsonify({"error": "No file selected."}), 400
    if not _allowed_file(file.filename):
        return jsonify({"error": "Unsupported file format. Please upload CSV, XLSX, or XLS."}), 400

    filename = secure_filename(file.filename)
    save_path = os.path.join(Config.UPLOADS_DIR, filename)
    file.save(save_path)

    try:
        raw_df = read_uploaded_dataframe(save_path)
        session["last_uploaded_file"] = save_path
        session["last_uploaded_name"] = filename
        preview = clean_for_json(raw_df.head(50).fillna("").to_dict(orient="records"))
        return jsonify(
            {
                "status": "uploaded",
                "filename": filename,
                "rows": int(len(raw_df)),
                "columns": [str(c) for c in raw_df.columns],
                "preview": preview,
            }
        )
    except Exception as exc:
        return jsonify({"error": f"Failed to parse uploaded file: {exc}"}), 400


@app.route("/api/clean/run", methods=["POST"])
@login_required
def api_run_cleaning():
    payload = request.get_json(silent=True) or {}
    use_sample_dirty = bool(payload.get("use_sample_dirty", False))

    if use_sample_dirty:
        target_path = os.path.join(Config.DATASETS_DIR, "sample_dirty_retail_data.csv")
        source_name = "sample_dirty_retail_data.csv"
    else:
        target_path = session.get("last_uploaded_file")
        source_name = session.get("last_uploaded_name", "uploaded_dataset.csv")

    if not target_path or not os.path.exists(target_path):
        # Fallback to sample dirty dataset if nothing uploaded yet and explicitly requested
        return jsonify(
            {
                "error": "No uploaded dataset found in session. Please upload a CSV/Excel file or click 'Load & Clean Sample Messy Dataset'."
            }
        ), 400

    try:
        raw_df = read_uploaded_dataframe(target_path)
        result = clean_retail_dataframe(raw_df, source_filename=source_name)
        session["last_cleaned_csv"] = result["cleaned_csv_path"]
        session["last_cleaned_csv_name"] = result["cleaned_csv_filename"]
        session["last_cleaned_xlsx_name"] = result["cleaned_xlsx_filename"]
        # Do not expose full server path in JSON
        result_public = {k: v for k, v in result.items() if k != "cleaned_csv_path"}
        return jsonify(clean_for_json(result_public))
    except Exception as exc:
        return jsonify({"error": f"Data cleaning failed: {exc}"}), 400


@app.route("/api/clean/import-db", methods=["POST"])
@login_required
def api_import_cleaned_to_db():
    csv_path = session.get("last_cleaned_csv")
    if not csv_path or not os.path.exists(csv_path):
        return jsonify({"error": "No cleaned dataset available to import. Run Data Cleaning first."}), 400

    try:
        stats = import_cleaned_csv_to_mysql(csv_path)
        return jsonify({"status": "imported", "stats": stats})
    except Exception as exc:
        return jsonify({"error": f"Database import failed: {exc}"}), 500


@app.route("/download/cleaned/<path:filename>")
@login_required
def download_cleaned_file(filename):
    safe_name = os.path.basename(filename)
    return send_from_directory(Config.CLEANED_DIR, safe_name, as_attachment=True)


@app.route("/download/dataset/<path:filename>")
@login_required
def download_dataset_file(filename):
    safe_name = os.path.basename(filename)
    return send_from_directory(Config.DATASETS_DIR, safe_name, as_attachment=True)


# ---------------------------------------------------------------------------
# MODULE 9: REPORTS APIs & EXPORTS
# ---------------------------------------------------------------------------

@app.route("/api/reports/preview")
@login_required
def api_reports_preview():
    filters = parse_filters(request.args)
    report_type = request.args.get("type", "sales")
    rep = build_report_dataframe(report_type, filters)
    return jsonify(
        clean_for_json(
            {
                "report_type": rep["report_type"],
                "title": rep["title"],
                "kpis": [{"label": k[0], "value": k[1]} for k in rep["kpis"]],
                "columns": rep["columns"],
                "rows": rep["rows"],
                "total_rows": rep["total_rows"],
                "datasets": list_available_datasets(),
            }
        )
    )


@app.route("/api/reports/export/csv")
@login_required
def api_export_csv():
    filters = parse_filters(request.args)
    report_type = request.args.get("type", "sales")
    filepath, filename = generate_csv_export(report_type, filters)
    return send_file(filepath, as_attachment=True, download_name=filename)


@app.route("/api/reports/export/pdf")
@login_required
def api_export_pdf():
    filters = parse_filters(request.args)
    report_type = request.args.get("type", "sales")
    filepath, filename = generate_pdf_export(report_type, filters)
    return send_file(filepath, as_attachment=True, download_name=filename)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
