import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "coach_crowd.db"

def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # Lets us access columns by name
    return conn

def init_db():
    conn = get_connection()
    cursor = conn.cursor()



    cursor.execute("""
        CREATE TABLE IF NOT EXISTS trains (
            train_id TEXT PRIMARY KEY,
            route_name TEXT NOT NULL,
            coach_count INTEGER NOT NULL,
            departure_time TEXT NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY AUTOINCREMENT,
            phone_or_email TEXT NOT NULL UNIQUE,
            display_name TEXT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS stops (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            train_id TEXT NOT NULL,
            station_name TEXT NOT NULL,
            stop_order INTEGER NOT NULL,
            arrival_time TEXT NOT NULL,
            departure_time TEXT NOT NULL,
            platform_no INTEGER NOT NULL,
            FOREIGN KEY (train_id) REFERENCES trains(train_id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            train_id TEXT NOT NULL,
            coach_no INTEGER NOT NULL,
            level INTEGER NOT NULL CHECK(level IN (1, 2, 3)),
            source TEXT NOT NULL CHECK(source IN ('user', 'cv_cam')),
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            device_hash TEXT NOT NULL,
            user_id INTEGER,
            train_name TEXT,
            FOREIGN KEY (train_id) REFERENCES trains(train_id),
            FOREIGN KEY (user_id) REFERENCES users(user_id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS historical_baseline (
            train_id TEXT NOT NULL,
            coach_no INTEGER NOT NULL,
            day_of_week INTEGER NOT NULL,
            time_slot TEXT NOT NULL,
            avg_score REAL NOT NULL,
            PRIMARY KEY (train_id, coach_no, day_of_week, time_slot),
            FOREIGN KEY (train_id) REFERENCES trains(train_id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS stops (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            train_id TEXT NOT NULL,
            station_name TEXT NOT NULL,
            stop_order INTEGER NOT NULL,
            arrival_time TEXT NOT NULL,
            departure_time TEXT NOT NULL,
            platform_no INTEGER NOT NULL,
            FOREIGN KEY (train_id) REFERENCES trains(train_id)
        )
    """)

    try:
        cursor.execute("ALTER TABLE reports ADD COLUMN train_name TEXT")
    except sqlite3.OperationalError:
        pass

    conn.commit()
    conn.close()