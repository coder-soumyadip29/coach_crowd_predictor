from datetime import datetime, timedelta, timezone
from database import get_connection

def update_baselines():
    conn = get_connection()
    cursor = conn.cursor()

    seven_days_ago = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S")
    today = datetime.now().weekday()

    # Calculate weekly average per train and coach from the last 7 days
    cursor.execute(
        """
        SELECT train_id, coach_no, AVG(level) as weekly_avg, COUNT(*) as report_count
        FROM reports
        WHERE timestamp >= ?
        GROUP BY train_id, coach_no
        """,
        (seven_days_ago,),
    )
    rows = cursor.fetchall()

    if not rows:
        print("No reports in the last 7 days to learn from.")
        conn.close()
        return

    updated_count = 0
    for row in rows:
        train_id = row["train_id"]
        coach_no = row["coach_no"]
        weekly_avg = row["weekly_avg"]

        cursor.execute(
            """
            SELECT avg_score FROM historical_baseline
            WHERE train_id = ? AND coach_no = ? AND day_of_week = ? AND time_slot = 'morning_rush'
            """,
            (train_id, coach_no, today),
        )
        existing = cursor.fetchone()

        if existing:
            old_baseline = existing["avg_score"]
            new_baseline = round((0.7 * old_baseline) + (0.3 * weekly_avg), 2)
            cursor.execute(
                """
                UPDATE historical_baseline
                SET avg_score = ?
                WHERE train_id = ? AND coach_no = ? AND day_of_week = ? AND time_slot = 'morning_rush'
                """,
                (new_baseline, train_id, coach_no, today),
            )
            print(f"{train_id} Coach {coach_no}: {old_baseline} -> {new_baseline} (based on {row['report_count']} reports)")
            updated_count += 1

    conn.commit()
    conn.close()
    print(f"Done! Updated {updated_count} coach baseline(s).")

if __name__ == "__main__":
    update_baselines()