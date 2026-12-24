# 🚆 CoachCrowd — Coach-Level Train Crowd Predictor

[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![SQLite](https://img.shields.io/badge/Database-SQLite-003B57?style=flat-square&logo=sqlite&logoColor=white)](https://www.sqlite.org/)
[![TailwindCSS](https://img.shields.io/badge/Frontend-Tailwind_CSS-38B2AC?style=flat-square&logo=tailwind-css&logoColor=white)](https://tailwindcss.com/)
[![YOLOv8](https://img.shields.io/badge/CV-YOLOv8-00FFFF?style=flat-square)](https://github.com/ultralytics/ultralytics)

> **Know where on the platform to stand *before* the train arrives.**  
> Existing transit apps tell commuters *when* a train arrives and *which platform*—not which coach has seats vs. which is dangerously packed.

---

## 🏗️ 3-Layer Hybrid Architecture

```mermaid
flowchart LR
    A[Commuter UI / Admin] -->|POST /report| B[FastAPI Backend]
    C[YOLOv8 CV Demo] -->|POST /report cv_cam| B
    B -->|Store| D[(SQLite: coach_crowd.db)]
    B -->|GET /predict/train_id| E{Recent Reports < 30m?}
    E -->|Yes| F[Layer 2: Exponential Time-Decay]
    E -->|No| G[Layer 1: Historical Baseline]
    D -->|update_baseline.py| G
```

1. **Layer 1 — Historical Baseline (Cold-Start & Self-Learning)**
   - Uses station-exit heuristics on Day 1 (clearly labeled as *Estimated* in the UI).
   - Updates automatically from live reports using a rolling average:
     `new_baseline = (0.7 * old_baseline) + (0.3 * weekly_average)`
2. **Layer 2 — Live Crowdsourced Reports (Time-Decay Scoring)**
   - Recent reports matter more than old ones via exponential decay (`λ = 0.15`, 30-minute window):
     `Score = sum(level_i * exp(-lambda * delta_t_i)) / sum(exp(-lambda * delta_t_i))`
   - Includes spam protection (1 vote per device per 5 minutes per coach) and smooth fallback to Layer 1 if no recent reports exist.
3. **Layer 3 — AI Computer Vision Demo (`cv_demo/`)**
   - Uses **YOLOv8 (`yolov8n.pt`) + OpenCV** to count people (`class=[0]`) inside a defined Region of Interest (ROI) on platform footage and push live `cv_cam` updates to the backend.

---

## 📁 Project Structure

```text
Coach- Crowd/
├── .gitignore
├── README.md
├── backend/
│   ├── coach_crowd.db       # SQLite database (trains, reports, historical_baseline)
│   ├── database.py          # DB connection & schema initialization
│   ├── main.py              # FastAPI app (/predict/{train_id}, /report)
│   ├── requirements.txt     # Python dependencies
│   ├── scoring.py           # Time-decay scoring & level mapping (1=Green, 2=Yellow, 3=Red)
│   ├── seed_data.py         # Seeds initial trains & 7-day baseline
│   └── update_baseline.py   # Rolling-average baseline updater
├── cv_demo/
│   └── detect_crowd.py      # YOLOv8 + OpenCV platform crowd counter
└── frontend/
    ├── index.html           # Commuter coach-predictor & one-tap reporting UI
    └── admin.html           # Admin dashboard view
```

---

## 🚀 Quick Start

<details>
<summary><b>1. Start the Backend (FastAPI)</b></summary>

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate      # Windows
pip install -r requirements.txt
python seed_data.py
uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

- Swagger API Docs: `http://127.0.0.1:8000/docs`

</details>

<details>
<summary><b>2. Open the Frontend</b></summary>

```bash
python -m http.server 5500 --directory frontend
```

- **Commuter UI:** `http://127.0.0.1:5500/`
- **Admin UI:** `http://127.0.0.1:5500/admin.html`

</details>

<details>
<summary><b>3. (Optional) Update Baselines & Run CV Demo</b></summary>

```bash
# Update Layer 1 baselines from the last 7 days of reports
python backend/update_baseline.py

# Run YOLOv8 computer vision demo
cd cv_demo
python detect_crowd.py
```

</details>

---

## 🔌 API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/predict/{train_id}` | Returns 12-coach crowd scores, levels (`1`–`3`), and source (`Live` or `Estimated`) |
| `POST` | `/report` | Submits a crowd report (`user` or `cv_cam`) with 5-minute per-device rate limiting |

---

## 🛠️ Tech Stack
- **Frontend:** HTML, Tailwind CSS, Vanilla JavaScript
- **Backend:** Python, FastAPI, Uvicorn
- **Database:** SQLite (`trains`, `reports`, `historical_baseline`)
- **AI / CV:** Ultralytics YOLOv8, OpenCV
