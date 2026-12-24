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

    conn.commit()
    conn.close()
    print("Database created and seeded successfully!")

if __name__ == "__main__":
    seed()