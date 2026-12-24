import math
from datetime import datetime, timezone

def compute_time_decay_score(reports, lam: float = 0.15):
    """
    reports: list of dicts/rows with 'level' (1-3) and 'timestamp' (UTC string)
    returns: weighted float score between 1.0 and 3.0, or None if no fresh reports
    """
    now = datetime.now(timezone.utc)
    weighted_sum = 0.0
    total_weight = 0.0

    for r in reports:
        # Parse SQLite UTC timestamp
        ts = datetime.strptime(r["timestamp"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        delta_minutes = (now - ts).total_seconds() / 60.0

        # Ignore stale reports older than 30 minutes
        if delta_minutes < 0 or delta_minutes > 30:
            continue

        weight = math.exp(-lam * delta_minutes)
        weighted_sum += r["level"] * weight
        total_weight += weight

    if total_weight == 0.0:
        return None
    return round(weighted_sum / total_weight, 2)

def score_to_level(score: float) -> int:
    if score < 1.67:
        return 1  # Green
    elif score < 2.34:
        return 2  # Yellow
    return 3      # Red