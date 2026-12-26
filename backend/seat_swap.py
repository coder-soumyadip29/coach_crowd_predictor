import json
import os
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel, Field
from pywebpush import webpush, WebPushException

from database import get_connection

router = APIRouter(prefix="/api/seat-swap", tags=["Seat Swap"])

# Set these in your environment (.env or Render/hosting dashboard)
VAPID_PUBLIC_KEY = os.getenv("VAPID_PUBLIC_KEY", "")
VAPID_PRIVATE_KEY = os.getenv("VAPID_PRIVATE_KEY", "")
VAPID_CLAIMS = {"sub": os.getenv("VAPID_EMAIL", "mailto:admin@coachcrowd.local")}


class PassengerCheckIn(BaseModel):
    train_number: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    phone: str = Field(..., min_length=10)
    email: str | None = ""
    coach: str = Field(..., min_length=1)
    seat_no: str = Field(..., min_length=1)
    travel_class: str
    berth_type: str
    push_subscription: dict | None = None
    destination_eta: str | None = None  # ISO timestamp from QR code


class SwapRequestIn(BaseModel):
    train_number: str
    requester_name: str
    requester_phone: str
    requester_email: str | None = ""
    current_coach: str
    current_seat: str
    current_class: str
    current_berth: str
    desired_class: str
    desired_berth: str
    swap_type: str = Field(default="FREE", pattern="^(FREE|PAID)$")
    compensation_amount: int = Field(default=0, ge=0)
    reason: str | None = ""


class SwapAcceptIn(BaseModel):
    acceptor_name: str
    acceptor_phone: str
    acceptor_seat: str


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")


def purge_expired_passengers():
    """Remove passengers whose train has reached its destination."""
    conn = get_connection()
    conn.execute("DELETE FROM active_passengers WHERE expires_at <= ?", (utc_now_iso(),))
    conn.commit()
    conn.close()


def send_background_push(train_number: str, exclude_phone: str, title: str, body: str, url: str):
    """Send Web Push notifications to all active checked-in passengers on the same train."""
    if not VAPID_PUBLIC_KEY or not VAPID_PRIVATE_KEY:
        return  # Skip push silently if VAPID keys are not configured yet

    purge_expired_passengers()
    conn = get_connection()
    passengers = conn.execute(
        """
        SELECT id, push_subscription FROM active_passengers
        WHERE train_number = ?
          AND phone != ?
          AND push_subscription IS NOT NULL
          AND expires_at > ?
        """,
        (train_number, exclude_phone, utc_now_iso()),
    ).fetchall()
    conn.close()

    payload = json.dumps({"title": title, "body": body, "url": url})

    for p in passengers:
        try:
            webpush(
                subscription_info=json.loads(p["push_subscription"]),
                data=payload,
                vapid_private_key=VAPID_PRIVATE_KEY,
                vapid_claims=VAPID_CLAIMS,
            )
        except WebPushException as ex:
            if ex.response and ex.response.status_code in (404, 410):
                c = get_connection()
                c.execute("UPDATE active_passengers SET push_subscription = NULL WHERE id = ?", (p["id"],))
                c.commit()
                c.close()


@router.get("/vapid-public-key")
def get_vapid_public_key():
    return {"publicKey": VAPID_PUBLIC_KEY}


@router.post("/checkin")
def checkin_passenger(data: PassengerCheckIn):
    purge_expired_passengers()
    train_no = data.train_number.strip().upper()
    expires_at = data.destination_eta or (datetime.now(timezone.utc) + timedelta(hours=18)).strftime("%Y-%m-%dT%H:%M:%S")
    sub_json = json.dumps(data.push_subscription) if data.push_subscription else None

    conn = get_connection()
    conn.execute(
        """
        INSERT INTO active_passengers (
            train_number, name, phone, email, coach, seat_no,
            travel_class, berth_type, push_subscription, expires_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(train_number, phone) DO UPDATE SET
            name = excluded.name,
            coach = excluded.coach,
            seat_no = excluded.seat_no,
            travel_class = excluded.travel_class,
            berth_type = excluded.berth_type,
            push_subscription = COALESCE(excluded.push_subscription, active_passengers.push_subscription),
            expires_at = excluded.expires_at
        """,
        (
            train_no, data.name.strip(), data.phone.strip(), (data.email or "").strip(),
            data.coach.strip().upper(), data.seat_no.strip().upper(),
            data.travel_class, data.berth_type, sub_json, expires_at,
        ),
    )
    conn.commit()
    conn.close()
    return {"status": "checked_in", "train_number": train_no, "expires_at": expires_at}


@router.get("/passengers/{train_number}/count")
def active_passenger_count(train_number: str):
    purge_expired_passengers()
    conn = get_connection()
    row = conn.execute(
        "SELECT COUNT(*) AS cnt FROM active_passengers WHERE train_number = ? AND expires_at > ?",
        (train_number.strip().upper(), utc_now_iso()),
    ).fetchone()
    conn.close()
    return {"train_number": train_number.strip().upper(), "active_count": row["cnt"]}


@router.post("/request")
def create_swap_request(data: SwapRequestIn, background_tasks: BackgroundTasks):
    train_no = data.train_number.strip().upper()
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO seat_swap_requests (
            train_number, requester_name, requester_phone, requester_email,
            current_coach, current_seat, current_class, current_berth,
            desired_class, desired_berth, swap_type, compensation_amount, reason
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            train_no, data.requester_name.strip(), data.requester_phone.strip(),
            (data.requester_email or "").strip(),
            data.current_coach.strip().upper(), data.current_seat.strip().upper(),
            data.current_class, data.current_berth,
            data.desired_class, data.desired_berth,
            data.swap_type, data.compensation_amount if data.swap_type == "PAID" else 0,
            (data.reason or "").strip(),
        ),
    )
    req_id = cur.lastrowid
    conn.commit()
    created = dict(cur.execute("SELECT * FROM seat_swap_requests WHERE id = ?", (req_id,)).fetchone())
    conn.close()

    fee_text = f" (₹{created['compensation_amount']} offered)" if created["swap_type"] == "PAID" else ""
    background_tasks.add_task(
        send_background_push,
        train_no,
        created["requester_phone"],
        f"Train {train_no}: Seat Swap Request",
        f"{created['requester_name']} ({created['current_coach']}-{created['current_seat']}) wants {created['desired_berth']} ({created['desired_class']}){fee_text}.",
        f"/?section=swap&train={train_no}&highlight={req_id}",
    )
    return {"status": "created", "request": created}


@router.get("/requests/{train_number}")
def list_swap_requests(train_number: str):
    train_no = train_number.strip().upper()
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM seat_swap_requests WHERE train_number = ? AND status = 'OPEN' ORDER BY created_at DESC",
        (train_no,),
    ).fetchall()
    conn.close()
    return {"train_number": train_no, "requests": [dict(r) for r in rows]}


@router.post("/accept/{request_id}")
def accept_swap_request(request_id: int, data: SwapAcceptIn, background_tasks: BackgroundTasks):
    conn = get_connection()
    cur = conn.cursor()
    existing = cur.execute("SELECT * FROM seat_swap_requests WHERE id = ?", (request_id,)).fetchone()

    if not existing:
        conn.close()
        raise HTTPException(status_code=404, detail="Swap request not found")
    if existing["status"] != "OPEN":
        conn.close()
        raise HTTPException(status_code=400, detail="This swap request has already been accepted")

    cur.execute(
        """
        UPDATE seat_swap_requests
        SET status = 'ACCEPTED', acceptor_name = ?, acceptor_phone = ?, acceptor_seat = ?
        WHERE id = ?
        """,
        (data.acceptor_name.strip(), data.acceptor_phone.strip(), data.acceptor_seat.strip().upper(), request_id),
    )
    conn.commit()
    updated = dict(cur.execute("SELECT * FROM seat_swap_requests WHERE id = ?", (request_id,)).fetchone())
    conn.close()

    # Notify the original requester in the background as well
    background_tasks.add_task(
        send_background_push,
        updated["train_number"],
        data.acceptor_phone.strip(),
        f"Swap Accepted on Train {updated['train_number']}!",
        f"{data.acceptor_name} ({data.acceptor_seat}) accepted your swap. Call {data.acceptor_phone}.",
        f"/?section=swap&train={updated['train_number']}",
    )
    return {"status": "accepted", "request": updated}

    @router.get("/test-push/{train_number}")
def test_push_delivery(train_number: str):
    train_no = train_number.strip().upper()
    if not VAPID_PUBLIC_KEY or not VAPID_PRIVATE_KEY:
        return {"error": "VAPID_PUBLIC_KEY or VAPID_PRIVATE_KEY is missing in Render env"}

    conn = get_connection()
    rows = conn.execute(
        "SELECT id, name, phone, push_subscription, expires_at FROM active_passengers WHERE train_number = ?",
        (train_no,),
    ).fetchall()
    conn.close()

    results = []
    for r in rows:
        if not r["push_subscription"]:
            results.append({"phone": r["phone"], "status": "NO_SUBSCRIPTION_SAVED"})
            continue
        try:
            webpush(
                subscription_info=json.loads(r["push_subscription"]),
                data=json.dumps({
                    "title": f"Test Alert • Train {train_no}",
                    "body": "If you see this, background push is working!",
                    "url": f"/?section=swap&train={train_no}"
                }),
                vapid_private_key=VAPID_PRIVATE_KEY,
                vapid_claims=VAPID_CLAIMS.copy(),
            )
            results.append({"phone": r["phone"], "status": "SENT_OK"})
        except Exception as ex:
            results.append({"phone": r["phone"], "status": "FAILED", "error": repr(ex)})

    return {"train_number": train_no, "checked_in_count": len(rows), "results": results}