"""MySQL database connection and query execution utilities."""
from contextlib import contextmanager
import mysql.connector
from mysql.connector import pooling, Error as MySQLError
from config import Config

_pool = None


def get_pool():
    """Return a lazily initialized MySQL connection pool."""
    global _pool
    if _pool is None:
        _pool = pooling.MySQLConnectionPool(
            pool_name="retail_analytics_pool",
            pool_size=10,
            pool_reset_session=True,
            host=Config.MYSQL_HOST,
            port=Config.MYSQL_PORT,
            user=Config.MYSQL_USER,
            password=Config.MYSQL_PASSWORD,
            database=Config.MYSQL_DATABASE,
            charset="utf8mb4",
            use_unicode=True,
        )
    return _pool


def reset_pool():
    """Reset the connection pool (useful after DB initialization or config change)."""
    global _pool
    _pool = None


def get_server_connection(use_database=True):
    """Create a standalone MySQL connection (used for schema initialization or health checks)."""
    kwargs = {
        "host": Config.MYSQL_HOST,
        "port": Config.MYSQL_PORT,
        "user": Config.MYSQL_USER,
        "password": Config.MYSQL_PASSWORD,
        "charset": "utf8mb4",
        "use_unicode": True,
    }
    if use_database:
        kwargs["database"] = Config.MYSQL_DATABASE
    return mysql.connector.connect(**kwargs)


@contextmanager
def get_db_cursor(dictionary=True, commit=False):
    """Context manager yielding a MySQL cursor from the pool with automatic cleanup."""
    conn = None
    cursor = None
    try:
        conn = get_pool().get_connection()
        cursor = conn.cursor(dictionary=dictionary)
        yield cursor
        if commit:
            conn.commit()
    except Exception:
        if conn is not None and commit:
            conn.rollback()
        raise
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


def query_all(sql, params=None):
    """Execute a SELECT query and return all rows as a list of dicts."""
    with get_db_cursor(dictionary=True) as cursor:
        cursor.execute(sql, params or ())
        return cursor.fetchall()


def query_one(sql, params=None):
    """Execute a SELECT query and return a single row dict or None."""
    with get_db_cursor(dictionary=True) as cursor:
        cursor.execute(sql, params or ())
        return cursor.fetchone()


def execute_write(sql, params=None):
    """Execute an INSERT/UPDATE/DELETE statement and return lastrowid and rowcount."""
    with get_db_cursor(dictionary=False, commit=True) as cursor:
        cursor.execute(sql, params or ())
        return {"lastrowid": cursor.lastrowid, "rowcount": cursor.rowcount}


def test_connection():
    """Verify whether the MySQL database is reachable and schema tables exist."""
    try:
        row = query_one("SELECT COUNT(*) AS cnt FROM Orders")
        return True, f"Connected to MySQL ({Config.MYSQL_DATABASE}), Orders={row['cnt']}"
    except MySQLError as exc:
        return False, str(exc)
