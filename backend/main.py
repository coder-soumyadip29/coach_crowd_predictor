from datetime import datetime, timedelta, timezone
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from database import get_connection, init_db
from scoring import compute_time_decay_score, score_to_level
from seat_swap import router as seat_swap_router

import math

import os
import httpx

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
app.include_router(seat_swap_router)
class LoginIn(BaseModel):
    phone_or_email: str = Field(..., min_length=3)
    display_name: str = Field(..., min_length=1)

class ReportIn(BaseModel):
    train_id: str
    coach_no: int = Field(..., ge=1, le=12)
    level: int = Field(..., ge=1, le=3)
    source: str = Field(default="user", pattern="^(user|cv_cam)$")
    device_hash: str
    user_id: int | None = None
    train_name: str | None = None

@app.post("/auth/login")
def login_user(payload: LoginIn):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT INTO users (phone_or_email, display_name)
        VALUES (?, ?)
        ON CONFLICT(phone_or_email) DO UPDATE SET display_name = excluded.display_name
        """,
        (payload.phone_or_email.strip(), payload.display_name.strip()),
    )
    conn.commit()
    cursor.execute(
        "SELECT user_id, phone_or_email, display_name FROM users WHERE phone_or_email = ?",
        (payload.phone_or_email.strip(),),
    )
    user = dict(cursor.fetchone())
    conn.close()
    return user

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
        INSERT INTO reports (train_id, coach_no, level, source, device_hash, user_id, train_name)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (report.train_id, report.coach_no, report.level, report.source, report.device_hash, report.user_id, report.train_name),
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
    coach_count = train["coach_count"] if train else 12
    route_name = train["route_name"] if train else f"Train {train_id}"

    today = datetime.now().weekday()
    result = []

    for coach_no in range(1, coach_count + 1):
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
    return {"train_id": train_id, "route_name": route_name, "coaches": result}

@app.get("/trains")
def list_trains(query: str | None = None):
    """List all trains, or filter by train_id / route_name."""
    conn = get_connection()
    cursor = conn.cursor()

    if query:
        like = f"%{query}%"
        cursor.execute(
            "SELECT * FROM trains WHERE train_id LIKE ? OR route_name LIKE ?",
            (like, like),
        )
    else:
        cursor.execute("SELECT * FROM trains ORDER BY departure_time ASC")

    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.get("/trains/{train_id}/schedule")
def get_train_schedule(train_id: str):
    """Return full station timeline, arrival/departure times, and platform numbers."""
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM trains WHERE train_id = ?", (train_id,))
    train = cursor.fetchone()
    if not train:
        conn.close()
        raise HTTPException(status_code=404, detail="Train not found")

    cursor.execute(
        """
        SELECT station_name, stop_order, arrival_time, departure_time, platform_no
        FROM stops
        WHERE train_id = ?
        ORDER BY stop_order ASC
        """,
        (train_id,),
    )
    stops = [dict(r) for r in cursor.fetchall()]
    conn.close()

    return {
        "train_id": train["train_id"],
        "route_name": train["route_name"],
        "coach_count": train["coach_count"],
        "departure_time": train["departure_time"],
        "stops": stops,
    }


@app.get("/admin/reports")
def get_admin_reports():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT
            u.display_name AS user_name,
            u.phone_or_email AS contact,
            r.train_id,
            r.coach_no,
            r.level,
            r.source,
            r.timestamp
        FROM reports r
        LEFT JOIN users u ON r.user_id = u.user_id
        ORDER BY r.timestamp DESC, r.id DESC
        """
    )
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows



import json
from pathlib import Path

STATIONS_FILE = Path(__file__).parent / "stations.json"
with open(STATIONS_FILE, "r", encoding="utf-8") as f:
    RAW_STATIONS = json.load(f)

STATIONS_COORDS = [
    {
        "code": s["code"],
        "name": s["name"],
        "lat": s["coordinates"]["latitude"],
        "lng": s["coordinates"]["longitude"],
    }
    for s in RAW_STATIONS
    if s.get("coordinates") and s["coordinates"].get("latitude") is not None
]

def haversine_km(lat1, lon1, lat2, lon2):
    R = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * R * math.asin(math.sqrt(a)), 2)

@app.get("/stations/nearest")
def get_nearest_stations(lat: float, lng: float, limit: int = 3):
    ranked = [
        {**s, "distance_km": haversine_km(lat, lng, s["lat"], s["lng"])}
        for s in STATIONS_COORDS
    ]
    ranked.sort(key=lambda x: x["distance_km"])
    return ranked[:limit]

  
RAILRADAR_API_KEY = os.getenv("RAILRADAR_API_KEY", "")
RAILRADAR_BASE = "https://api.railradar.in/v1"

@app.get("/trains/between")
async def trains_between_stations(
    from_station: str,
    to_station: str,
    date: str | None = None,
    live: bool = False,
):
    """
    Search upcoming trains between any two station codes (e.g., KPA -> SDAH, BDC -> HWH).
    Uses RailRadar API when RAILRADAR_API_KEY is configured.
    """
    if not RAILRADAR_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="RAILRADAR_API_KEY is not set in environment variables.",
        )

    url = f"{RAILRADAR_BASE}/trains/between/{from_station.upper()}/{to_station.upper()}"
    params = {"live": str(live).lower()}
    if date:
        params["date"] = date

    headers = {"Authorization": f"Bearer {RAILRADAR_API_KEY}"}

    async with httpx.AsyncClient(timeout=10.0) as client:
        res = await client.get(url, params=params, headers=headers)

    if res.status_code != 200:
        raise HTTPException(status_code=res.status_code, detail=res.text)

    return res.json()

@app.get("/stations/search")
def search_stations(q: str, limit: int = 10):
    query = q.strip().lower()
    if not query:
        return []

    starts_with = []
    contains = []

    for s in STATIONS_COORDS:
        name_l = s["name"].lower()
        code_l = s["code"].lower()
        if name_l.startswith(query) or code_l.startswith(query):
            starts_with.append({"code": s["code"], "name": s["name"]})
        elif query in name_l or query in code_l:
            contains.append({"code": s["code"], "name": s["name"]})

    # Prioritize stations that start with the typed letter (e.g. "S" -> Sealdah first)
    return (starts_with + contains)[:limit]

@app.get("/trains/{train_number}/status")
async def get_train_live_status(train_number: str):
    """
    Fetches live running status / current station for a train via RailRadar.
    """
    if not RAILRADAR_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="RAILRADAR_API_KEY is not set in environment variables.",
        )

    url = f"{RAILRADAR_BASE}/trains/{train_number}/live"
    headers = {"Authorization": f"Bearer {RAILRADAR_API_KEY}"}

    async with httpx.AsyncClient(timeout=10.0) as client:
        res = await client.get(url, headers=headers)

    if res.status_code != 200:
        return {
            "available": False,
            "train_number": train_number,
            "message": "Live station tracking not available right now (check schedule).",
        }

    return {"available": True, "train_number": train_number, "data": res.json()}