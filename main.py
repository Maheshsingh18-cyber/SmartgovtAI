from fastapi import FastAPI, UploadFile, File, Form, HTTPException, BackgroundTasks, Depends
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import psycopg2
from psycopg2.pool import ThreadedConnectionPool
from psycopg2.extras import RealDictCursor
import joblib
import numpy as np
from datetime import datetime
import os
import uuid
import logging
from typing import Optional
import asyncio
from concurrent.futures import ThreadPoolExecutor

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

# ── Thread pool for CPU-heavy tasks (OCR, model inference) ───────────────────
executor = ThreadPoolExecutor(max_workers=4)

# ── DB Connection Pool ────────────────────────────────────────────────────────
_pool: Optional[ThreadedConnectionPool] = None

def get_pool() -> ThreadedConnectionPool:
    global _pool
    if _pool is None:
        _pool = ThreadedConnectionPool(
            minconn=2,
            maxconn=20,
            host=os.getenv("DB_HOST", "localhost"),
            database=os.getenv("DB_NAME", "smartgov_ai"),
            user=os.getenv("DB_USER", "postgres"),
            password=os.getenv("DB_PASSWORD", "password"),
            cursor_factory=RealDictCursor,
        )
        log.info("DB connection pool initialised (2–20 connections)")
    return _pool

class DBConn:
    """Context manager that borrows/returns a pooled connection."""
    def __enter__(self):
        self.conn = get_pool().getconn()
        self.conn.autocommit = False
        return self.conn

    def __exit__(self, exc_type, *_):
        if exc_type:
            self.conn.rollback()
        else:
            self.conn.commit()
        get_pool().putconn(self.conn)

# ── Model Registry ────────────────────────────────────────────────────────────
models: dict = {}

def load_models():
    required = {
        "classifier":  "models/classifier_real.pkl",
        "bert_encoder":"models/bert_encoder.pkl",
        "queue_model": "models/queue_predictor_real.pkl",
    }
    for name, path in required.items():
        if not os.path.exists(path):
            log.warning(f"Model file missing: {path} – endpoint will return 503 until trained.")
            models[name] = None
        else:
            try:
                models[name] = joblib.load(path)
                log.info(f"Loaded model: {name}")
            except Exception as e:
                log.error(f"Failed to load {name}: {e}")
                models[name] = None

    # OCR is optional – only load if easyocr is installed
    try:
        import easyocr
        models["ocr"] = easyocr.Reader(["en", "hi"], gpu=False)
        log.info("OCR reader ready")
    except ImportError:
        log.warning("easyocr not installed – document verification disabled")
        models["ocr"] = None

# ── App Lifecycle ─────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    load_models()
    get_pool()          # warm up the pool
    yield
    if _pool:
        _pool.closeall()
    executor.shutdown(wait=False)

app = FastAPI(title="SmartGov AI", version="2.0.0", lifespan=lifespan)

ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "http://localhost:3000").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Helpers ───────────────────────────────────────────────────────────────────
def require_model(name: str):
    if models.get(name) is None:
        raise HTTPException(status_code=503, detail=f"Model '{name}' not loaded. Run train_models.py first.")
    return models[name]

def calculate_urgency(text: str) -> float:
    urgency_keywords = {
        "high":   ["मर रहा", "emergency", "तुरंत", "danger", "accident", "fire", "death"],
        "medium": ["जल्दी", "urgent", "problem", "issue", "समस्या"],
    }
    score = 0.0
    text_lower = text.lower()
    for level, keywords in urgency_keywords.items():
        for kw in keywords:
            if kw in text_lower:
                score += 0.3 if level == "high" else 0.15
    return min(1.0, score)

def _run_ocr_sync(file_path: str, complaint_id: int):
    """Blocking OCR + DB write – runs in thread pool."""
    import cv2
    ocr_reader = models.get("ocr")
    if ocr_reader is None:
        return

    try:
        img = cv2.imread(file_path)
        if img is None:
            log.error(f"cv2 could not read {file_path}")
            return
        results = ocr_reader.readtext(img)
        extracted = " ".join(r[1] for r in results)

        # Simple authenticity heuristic – replace with real model when available
        has_text = len(extracted.strip()) > 20
        confidence = 0.85 if has_text else 0.40
        is_authentic = has_text

        with DBConn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO documents (complaint_id, file_path, extracted_text,
                                          is_authentic, confidence_score)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (complaint_id, file_path, extracted[:500], is_authentic, confidence),
                )
        log.info(f"OCR complete for complaint {complaint_id}")
    except Exception as e:
        log.error(f"OCR task failed: {e}")
    finally:
        # Clean up temp file
        try:
            os.remove(file_path)
        except OSError:
            pass

# ── Routes ────────────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    model_status = {k: (v is not None) for k, v in models.items()}
    return {"status": "ok", "models": model_status}


@app.post("/api/v1/classify")
async def classify_complaint(text: str, citizen_id: str):
    encoder   = require_model("bert_encoder")
    clf       = require_model("classifier")

    loop = asyncio.get_event_loop()

    # Run CPU-heavy embedding in thread pool so event loop stays free
    embedding = await loop.run_in_executor(executor, lambda: encoder.encode([text]))

    dept       = clf.predict(embedding)[0]
    confidence = float(clf.predict_proba(embedding).max())
    urgency    = calculate_urgency(text)
    priority   = "high" if urgency > 0.7 else "medium" if urgency > 0.4 else "low"

    with DBConn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO complaints
                    (citizen_id, text, predicted_category, department,
                     priority_level, urgency_score)
                VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING id, created_at
                """,
                (citizen_id, text, dept, dept, priority, urgency),
            )
            row = cur.fetchone()

    return {
        "success":      True,
        "complaint_id": row["id"],
        "created_at":   row["created_at"].isoformat(),
        "department":   dept,
        "priority":     priority,
        "urgency_score":urgency,
        "confidence":   confidence,
    }


@app.post("/api/v1/verify-document")
async def verify_document(
    background_tasks: BackgroundTasks,
    complaint_id: int = Form(...),
    file: UploadFile = File(...),
):
    # Validate file type
    allowed_types = {"image/jpeg", "image/png", "image/webp", "application/pdf"}
    if file.content_type not in allowed_types:
        raise HTTPException(status_code=400, detail=f"Unsupported file type: {file.content_type}")

    upload_dir = os.getenv("UPLOAD_DIR", "uploads")
    os.makedirs(upload_dir, exist_ok=True)
    safe_name  = f"{uuid.uuid4()}_{os.path.basename(file.filename or 'doc')}"
    file_path  = os.path.join(upload_dir, safe_name)

    content = await file.read()
    with open(file_path, "wb") as f:
        f.write(content)

    # Offload OCR to background – respond immediately
    background_tasks.add_task(
        asyncio.get_event_loop().run_in_executor,
        executor,
        _run_ocr_sync,
        file_path,
        complaint_id,
    )

    return {
        "success":     True,
        "status":      "processing",
        "complaint_id":complaint_id,
        "message":     "Document received. Verification running in background.",
    }


@app.post("/api/v1/queue-predict")
async def predict_queue(location_id: str, people_count: Optional[int] = None):
    queue_model = require_model("queue_model")

    hour    = datetime.now().hour
    weekday = datetime.now().weekday()
    count   = people_count if people_count is not None else 50

    features  = np.array([[hour, weekday, count]])
    wait_time = int(queue_model.predict(features)[0])
    crowd     = "HIGH" if wait_time > 45 else "MEDIUM" if wait_time > 20 else "LOW"

    with DBConn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO queue_data (location_id, people_count, crowd_level,
                                        estimated_wait_time)
                VALUES (%s, %s, %s, %s)
                """,
                (location_id, count, crowd, wait_time),
            )

    # Best visit: slot with lowest predicted load (naive: 10-12)
    return {
        "location_id":        location_id,
        "crowd_level":        crowd,
        "estimated_wait_time":f"{wait_time} minutes",
        "best_visit_time":    "10:00 AM – 12:00 PM",
    }


@app.get("/api/v1/analytics")
async def get_analytics(hours: int = 24):
    if hours < 1 or hours > 8760:
        raise HTTPException(status_code=400, detail="hours must be between 1 and 8760")

    with DBConn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    department,
                    COUNT(*)                                                        AS total,
                    COUNT(CASE WHEN priority_level = 'high' THEN 1 END)            AS urgent,
                    ROUND(AVG(
                        EXTRACT(EPOCH FROM (updated_at - created_at)) / 3600
                    )::numeric, 2)                                                  AS avg_resolution_hours
                FROM complaints
                WHERE created_at > NOW() - INTERVAL '1 hour' * %s
                GROUP BY department
                ORDER BY total DESC
                """,
                (hours,),
            )
            rows = cur.fetchall()

    return {"hours": hours, "generated_at": datetime.utcnow().isoformat(), "data": rows}


@app.get("/api/v1/complaints/{complaint_id}")
async def get_complaint(complaint_id: int):
    with DBConn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM complaints WHERE id = %s", (complaint_id,))
            row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Complaint not found")
    return row


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=False, workers=2)
