from datetime import datetime, timedelta, timezone
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from database import get_connection, init_db
from scoring import compute_time_decay_score, score_to_level

app = FastAPI(title="CoachCrowd API")
@app.get("/admin/reports")
def get_all_reports():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM reports ORDER BY timestamp DESC LIMIT 50")
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]
    
# Allow your local frontend/index.html to call this API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

init_db()

class ReportIn(BaseModel):
    train_id: str
    coach_no: int = Field(..., ge=1, le=12)
    level: int = Field(..., ge=1, le=3)
    source: str = Field(default="user", pattern="^(user|cv_cam)$")
    device_hash: str

@app.post("/report")
def submit_report(report: ReportIn):
    conn = get_connection()
    cursor = conn.cursor()

    # Spam Protection: 1 vote per device per coach per 5 minutes (skip for cv_cam)
    if report.source == "user":
        five_mins_ago = (datetime.now(timezone.utc) - timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")
        cursor.execute(
            """
            SELECT id FROM reports
            WHERE train_id = ? AND coach_no = ? AND device_hash = ? AND timestamp >= ?
            """,
            (report.train_id, report.coach_no, report.device_hash, five_mins_ago),
        )
        if cursor.fetchone():
            conn.close()
            raise HTTPException(
                status_code=429,
                detail="Rate limit: You already reported this coach in the last 5 minutes."
            )

    cursor.execute(
        """
        INSERT INTO reports (train_id, coach_no, level, source, device_hash)
        VALUES (?, ?, ?, ?, ?)
        """,
        (report.train_id, report.coach_no, report.level, report.source, report.device_hash),
    )
    conn.commit()
    conn.close()
    return {"status": "ok", "message": f"Report saved for Coach {report.coach_no}"}

@app.get("/predict/{train_id}")
def predict_train(train_id: str):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM trains WHERE train_id = ?", (train_id,))
    train = cursor.fetchone()
    if not train:
        conn.close()
        raise HTTPException(status_code=404, detail="Train not found")

    today = datetime.now().weekday()
    result = []

    for coach_no in range(1, train["coach_count"] + 1):
        # 1. Fetch recent reports for Layer 2
        cursor.execute(
            "SELECT level, timestamp FROM reports WHERE train_id = ? AND coach_no = ?",
            (train_id, coach_no),
        )
        reports = cursor.fetchall()
        live_score = compute_time_decay_score(reports)

        if live_score is not None:
            final_score = live_score
            source = "Live"
        else:
            # 2. Fallback to Layer 1 Historical Baseline
            cursor.execute(
                """
                SELECT avg_score FROM historical_baseline
                WHERE train_id = ? AND coach_no = ? AND day_of_week = ? AND time_slot = 'morning_rush'
                """,
                (train_id, coach_no, today),
            )
            row = cursor.fetchone()
            final_score = row["avg_score"] if row else 2.0
            source = "Estimated"

        result.append({
            "coach": coach_no,
            "score": final_score,
            "level": score_to_level(final_score),
            "source": source,
        })

    conn.close()
    return {"train_id": train_id, "route_name": train["route_name"], "coaches": result}