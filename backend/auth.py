"""Module 1: Admin authentication, registration, and session management."""
from functools import wraps
from flask import session, redirect, url_for, request, jsonify, flash
from werkzeug.security import generate_password_hash, check_password_hash
from backend.db import query_one, execute_write


def login_required(view_func):
    """Protect routes and JSON APIs behind an authenticated admin session."""

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not session.get("admin_id"):
            if request.path.startswith("/api/"):
                return jsonify({"error": "Authentication required", "authenticated": False}), 401
            flash("Please sign in to access the analytics workspace.", "warning")
            return redirect(url_for("login", next=request.path))
        return view_func(*args, **kwargs)

    return wrapped


def authenticate_admin(identifier, password):
    """Validate username or email and password against the Admins table."""
    identifier = (identifier or "").strip()
    if not identifier or not password:
        return None, "Username/email and password are required."

    admin = query_one(
        """
        SELECT admin_id, full_name, username, email, password_hash, role
        FROM Admins
        WHERE username = %s OR email = %s
        LIMIT 1
        """,
        (identifier, identifier),
    )
    if not admin or not check_password_hash(admin["password_hash"], password):
        return None, "Invalid credentials. Please verify your username and password."

    execute_write("UPDATE Admins SET last_login = NOW() WHERE admin_id = %s", (admin["admin_id"],))
    return admin, None


def register_admin(full_name, username, email, password, confirm_password, role="Analyst"):
    """Register a new admin/analyst user after validating uniqueness and password rules."""
    full_name = (full_name or "").strip()
    username = (username or "").strip().lower()
    email = (email or "").strip().lower()
    role = (role or "Analyst").strip() or "Analyst"

    if not full_name or len(full_name) < 2:
        return None, "Full name must be at least 2 characters."
    if not username or len(username) < 3 or " " in username:
        return None, "Username must be at least 3 characters without spaces."
    if not email or "@" not in email or "." not in email:
        return None, "Please provide a valid email address."
    if not password or len(password) < 6:
        return None, "Password must be at least 6 characters long."
    if password != confirm_password:
        return None, "Passwords do not match."

    existing_user = query_one(
        "SELECT admin_id FROM Admins WHERE username = %s OR email = %s LIMIT 1",
        (username, email),
    )
    if existing_user:
        return None, "An account with that username or email already exists."

    res = execute_write(
        """
        INSERT INTO Admins (full_name, username, email, password_hash, role)
        VALUES (%s, %s, %s, %s, %s)
        """,
        (full_name, username, email, generate_password_hash(password), role),
    )
    return {
        "admin_id": res["lastrowid"],
        "full_name": full_name,
        "username": username,
        "email": email,
        "role": role,
    }, None


def start_admin_session(admin):
    """Populate Flask session for the authenticated admin."""
    session.clear()
    session.permanent = True
    session["admin_id"] = admin["admin_id"]
    session["admin_name"] = admin["full_name"]
    session["admin_username"] = admin["username"]
    session["admin_email"] = admin["email"]
    session["admin_role"] = admin.get("role", "Analyst")


def clear_admin_session():
    """Clear current admin session."""
    session.clear()
