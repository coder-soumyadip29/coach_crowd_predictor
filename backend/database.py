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

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS active_passengers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            train_number TEXT NOT NULL,
            name TEXT NOT NULL,
            phone TEXT NOT NULL,
            email TEXT,
            coach TEXT NOT NULL,
            seat_no TEXT NOT NULL,
            travel_class TEXT NOT NULL,
            berth_type TEXT NOT NULL,
            push_subscription TEXT,
            expires_at TEXT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(train_number, phone)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS seat_swap_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            train_number TEXT NOT NULL,
            requester_name TEXT NOT NULL,
            requester_phone TEXT NOT NULL,
            requester_email TEXT,
            current_coach TEXT NOT NULL,
            current_seat TEXT NOT NULL,
            current_class TEXT NOT NULL,
            current_berth TEXT NOT NULL,
            desired_class TEXT NOT NULL,
            desired_berth TEXT NOT NULL,
            swap_type TEXT DEFAULT 'FREE',
            compensation_amount INTEGER DEFAULT 0,
            reason TEXT,
            status TEXT DEFAULT 'OPEN',
            acceptor_name TEXT,
            acceptor_phone TEXT,
            acceptor_seat TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)

    try:
        cursor.execute("ALTER TABLE reports ADD COLUMN train_name TEXT")
    except sqlite3.OperationalError:
        pass

    conn.commit()
    conn.close()