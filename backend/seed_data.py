from database import get_connection, init_db

def seed():
    init_db()
    conn = get_connection()
    cursor = conn.cursor()

    trains = [
        ("sealdah_0815", "8:15 AM Sealdah Local (via Kanchrapara)", 12, "08:15"),
        ("ranaghat_0840", "8:40 AM Ranaghat Local (via Kanchrapara)", 12, "08:40"),
    ]
    cursor.executemany(
        "INSERT OR IGNORE INTO trains VALUES (?, ?, ?, ?)", trains
    )

    # Heuristic baseline: 1.0 = Green, 2.0 = Yellow, 3.0 = Red
    sealdah_scores = [1.0, 1.0, 2.0, 2.0, 3.0, 3.0, 3.0, 3.0, 2.0, 2.0, 1.0, 1.0]
    ranaghat_scores = [1.0, 2.0, 2.0, 3.0, 3.0, 2.0, 2.0, 3.0, 3.0, 2.0, 1.0, 1.0]

    for day in range(7):  # 0=Monday ... 6=Sunday
        for coach_idx, score in enumerate(sealdah_scores, start=1):
            cursor.execute(
                "INSERT OR REPLACE INTO historical_baseline VALUES (?, ?, ?, ?, ?)",
                ("sealdah_0815", coach_idx, day, "morning_rush", score),
            )
        for coach_idx, score in enumerate(ranaghat_scores, start=1):
            cursor.execute(
                "INSERT OR REPLACE INTO historical_baseline VALUES (?, ?, ?, ?, ?)",
                ("ranaghat_0840", coach_idx, day, "morning_rush", score),
            )

    # Seed realistic stops (idempotent: clear old stops first)
    cursor.execute("DELETE FROM stops WHERE train_id IN ('sealdah_0815', 'ranaghat_0840')")
    stops = [
        ("sealdah_0815", "Kalyani", 1, "08:05", "08:06", 2),
        ("sealdah_0815", "Kanchrapara", 2, "08:14", "08:15", 1),
        ("sealdah_0815", "Naihati", 3, "08:28", "08:30", 3),
        ("sealdah_0815", "Barrackpore", 4, "08:45", "08:46", 2),
        ("sealdah_0815", "Dum Dum", 5, "09:05", "09:07", 4),
        ("sealdah_0815", "Sealdah", 6, "09:22", "09:22", 6),
        ("ranaghat_0840", "Sealdah", 1, "07:35", "07:35", 5),
        ("ranaghat_0840", "Dum Dum", 2, "07:50", "07:52", 1),
        ("ranaghat_0840", "Barrackpore", 3, "08:10", "08:11", 1),
        ("ranaghat_0840", "Naihati", 4, "08:26", "08:28", 2),
        ("ranaghat_0840", "Kanchrapara", 5, "08:39", "08:40", 2),
        ("ranaghat_0840", "Ranaghat", 6, "09:05", "09:05", 1),
    ]
    cursor.executemany(
        """
        INSERT INTO stops (train_id, station_name, stop_order, arrival_time, departure_time, platform_no)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        stops,
    )

    conn.commit()

    # Clear old stops so re-running seed_data.py doesn't duplicate rows
    cursor.execute("DELETE FROM stops")

    stops = [
        # 8:15 AM Sealdah Local (Kanchrapara -> Sealdah)
        ("sealdah_0815", "Kanchrapara", 1, "08:13", "08:15", 2),
        ("sealdah_0815", "Halisahar",   2, "08:19", "08:20", 2),
        ("sealdah_0815", "Naihati",     3, "08:26", "08:28", 1),
        ("sealdah_0815", "Barrackpore", 4, "08:42", "08:44", 3),
        ("sealdah_0815", "Dum Dum",     5, "09:05", "09:07", 2),
        ("sealdah_0815", "Sealdah",     6, "09:20", "09:20", 6),

        # 8:40 AM Ranaghat Local (Kanchrapara -> Ranaghat)
        ("ranaghat_0840", "Kanchrapara", 1, "08:38", "08:40", 3),
        ("ranaghat_0840", "Kalyani",     2, "08:45", "08:46", 2),
        ("ranaghat_0840", "Chakdaha",    3, "08:58", "08:59", 1),
        ("ranaghat_0840", "Ranaghat",    4, "09:15", "09:15", 4),
    ]
    cursor.executemany(
        """
        INSERT INTO stops (train_id, station_name, stop_order, arrival_time, departure_time, platform_no)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        stops,
    )
    
    conn.close()
    print("Database created and seeded successfully!")

if __name__ == "__main__":
    seed()