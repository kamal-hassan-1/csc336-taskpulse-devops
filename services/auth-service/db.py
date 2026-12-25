import os
import time
import psycopg2
from psycopg2.extras import RealDictCursor


def get_db_config():
    return {
        "host": os.environ.get("DB_HOST", "postgres"),
        "port": int(os.environ.get("DB_PORT", "5432")),
        "dbname": os.environ.get("DB_NAME", "taskpulse"),
        "user": os.environ.get("DB_USER", "taskpulse"),
        "password": os.environ.get("DB_PASSWORD", "taskpulse_secret"),
    }


def get_connection():
    return psycopg2.connect(**get_db_config(), cursor_factory=RealDictCursor)


def init_db(retries=15, delay=2):
    last_error = None
    for attempt in range(1, retries + 1):
        try:
            with get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        CREATE TABLE IF NOT EXISTS users (
                            id SERIAL PRIMARY KEY,
                            name VARCHAR(120) NOT NULL,
                            email VARCHAR(180) UNIQUE NOT NULL,
                            password_hash TEXT NOT NULL,
                            role VARCHAR(32) NOT NULL DEFAULT 'member',
                            created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
                        );
                        """
                    )
                conn.commit()
            return True
        except Exception as exc:
            last_error = exc
            if attempt < retries:
                time.sleep(delay)
    raise RuntimeError(f"Failed to initialize auth database after {retries} attempts: {last_error}")


def check_db_ready():
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1;")
            return cur.fetchone() is not None
