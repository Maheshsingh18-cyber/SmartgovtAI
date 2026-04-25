"""
train_models.py  –  SmartGov AI  (production training pipeline)

Run inside Docker:
    docker exec -it smartgov-backend python train_models.py

Or locally:
    python train_models.py
"""

import os
import random
import logging
import numpy as np
import pandas as pd
import psycopg2
import joblib

from sklearn.model_selection import train_test_split, StratifiedKFold, cross_val_score
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor, GradientBoostingRegressor
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import LabelEncoder
from sklearn.metrics import classification_report, accuracy_score

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

os.makedirs("models", exist_ok=True)

# ── Database helpers ──────────────────────────────────────────────────────────

def get_conn():
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        database=os.getenv("DB_NAME", "smartgov_ai"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD", "password"),
    )


def load_dataset() -> pd.DataFrame:
    conn = get_conn()
    df = pd.read_sql(
        "SELECT text, department, priority_level FROM complaints WHERE department IS NOT NULL",
        conn,
    )
    conn.close()
    log.info(f"Loaded {len(df)} complaints from DB. Department distribution:\n{df['department'].value_counts()}")
    return df


# ── Augmentation ──────────────────────────────────────────────────────────────
# Real-world bilingual paraphrases per department. In production, replace/extend
# with data from pgportal.gov.in exports or a crowd-sourced corpus.

AUGMENTED_CORPUS = [
    # water_supply
    ("पानी की सप्लाई 3 दिन से बंद है", "water_supply", "high"),
    ("नल में पानी नहीं आ रहा, बच्चे प्यासे हैं", "water_supply", "high"),
    ("water supply stopped since yesterday evening", "water_supply", "high"),
    ("गंदा पानी आ रहा है, बदबू आती है", "water_supply", "medium"),
    ("pipe leaking on main road, water wasted", "water_supply", "medium"),
    ("पानी का प्रेशर बहुत कम है", "water_supply", "low"),
    ("water pressure very low in our colony", "water_supply", "low"),

    # electricity
    ("बिजली 12 घंटे से नहीं है, ट्रांसफॉर्मर जल गया", "electricity", "high"),
    ("power cut for 2 days, food spoiling in fridge", "electricity", "high"),
    ("स्ट्रीट लाइट खराब है, चोरी का डर है", "electricity", "medium"),
    ("street light not working since a week", "electricity", "medium"),
    ("bijli bill mein galti hui hai", "electricity", "low"),
    ("wrong electricity bill received", "electricity", "low"),

    # sanitation
    ("नाली चोक है, गंदा पानी बह रहा है", "sanitation", "high"),
    ("garbage not collected for 5 days, smell unbearable", "sanitation", "high"),
    ("कचरा उठाने वाला नहीं आया", "sanitation", "medium"),
    ("drainage blocked near school", "sanitation", "medium"),
    ("open defecation near park, please act", "sanitation", "high"),

    # roads
    ("सड़क पर बड़े गड्ढे हैं, accident हो गया", "roads", "high"),
    ("pothole on main road caused injury to biker", "roads", "high"),
    ("road repair needed before monsoon", "roads", "medium"),
    ("सड़क की मरम्मत कब होगी", "roads", "medium"),
    ("footpath encroached by vendor, pedestrians at risk", "roads", "low"),

    # health
    ("hospital mein bed nahi mila, patient critical", "health", "high"),
    ("दवाइयां खत्म हो गई हैं सरकारी अस्पताल में", "health", "high"),
    ("PHC closed during working hours", "health", "medium"),
    ("doctor absent at government clinic", "health", "medium"),
    ("ambulance did not arrive on time", "health", "high"),
]


def augment_dataset(df: pd.DataFrame, target_per_class: int = 1000) -> pd.DataFrame:
    """
    Augment the DB dataset with the curated corpus and simple string
    perturbations to ensure each class has at least `target_per_class` samples.
    """
    base = pd.DataFrame(AUGMENTED_CORPUS, columns=["text", "department", "priority_level"])
    combined = pd.concat([df, base], ignore_index=True)

    augmented_rows = []
    for dept, group in combined.groupby("department"):
        needed = max(0, target_per_class - len(group))
        if needed == 0:
            continue
        samples = group.sample(n=needed, replace=True, random_state=42)
        # Simple perturbation: add trailing punctuation variants
        symbols = [".", "!", "?", "...", ""]
        samples = samples.copy()
        samples["text"] = samples["text"].apply(
            lambda t: t + random.choice(symbols)
        )
        augmented_rows.append(samples)

    if augmented_rows:
        combined = pd.concat([combined] + augmented_rows, ignore_index=True)

    combined = combined.sample(frac=1, random_state=42).reset_index(drop=True)
    log.info(f"Dataset after augmentation: {len(combined)} samples\n{combined['department'].value_counts()}")
    return combined


# ── Classification Model ──────────────────────────────────────────────────────

def train_classification_model():
    log.info("Training classification model …")

    # Try BERT; fall back to TF-IDF if sentence-transformers unavailable
    try:
        from sentence_transformers import SentenceTransformer
        encoder = SentenceTransformer("ai4bharat/indic-bert")
        log.info("Using indic-bert embeddings")
        use_bert = True
    except ImportError:
        from sklearn.feature_extraction.text import TfidfVectorizer
        encoder = TfidfVectorizer(max_features=8000, ngram_range=(1, 2))
        log.info("sentence-transformers not installed – falling back to TF-IDF")
        use_bert = False

    df = load_dataset()
    df = augment_dataset(df)

    texts = df["text"].tolist()

    if use_bert:
        log.info("Encoding texts with BERT (this may take a few minutes) …")
        X = encoder.encode(texts, batch_size=64, show_progress_bar=True)
    else:
        X = encoder.fit_transform(texts)

    y = df["department"].values

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    clf = RandomForestClassifier(
        n_estimators=300,
        max_depth=None,
        min_samples_leaf=2,
        n_jobs=-1,
        random_state=42,
    )
    clf.fit(X_train, y_train)

    y_pred = clf.predict(X_test)
    acc = accuracy_score(y_test, y_pred)
    log.info(f"Test accuracy: {acc:.2%}")
    log.info("\n" + classification_report(y_test, y_pred))

    # 5-fold CV for honest estimate
    cv_scores = cross_val_score(clf, X, y, cv=StratifiedKFold(5), scoring="accuracy", n_jobs=-1)
    log.info(f"5-fold CV accuracy: {cv_scores.mean():.2%} ± {cv_scores.std():.2%}")

    joblib.dump(clf, "models/classifier_real.pkl")
    joblib.dump(encoder, "models/bert_encoder.pkl")
    log.info("Classification model saved ✓")


# ── Queue Prediction Model ────────────────────────────────────────────────────

def generate_queue_training_data() -> pd.DataFrame:
    """
    Generate realistic synthetic queue data.
    Peak pattern: 9-11 AM and 2-4 PM on weekdays.
    """
    rows = []
    for weekday in range(7):
        for hour in range(7, 21):
            # Realistic crowd patterns
            if weekday < 5:  # Mon-Fri
                base = 30 + 50 * np.exp(-0.5 * ((hour - 10) / 2) ** 2) \
                          + 40 * np.exp(-0.5 * ((hour - 15) / 1.5) ** 2)
            else:  # Weekends
                base = 20 + 30 * np.exp(-0.5 * ((hour - 11) / 2) ** 2)

            for _ in range(10):  # 10 samples per slot
                noise = np.random.normal(0, 5)
                count = max(5, int(base + noise))
                wait = max(5, int(count * 0.8 + np.random.normal(0, 3)))
                rows.append({"hour": hour, "weekday": weekday,
                             "people_count": count, "wait_time": wait})

    return pd.DataFrame(rows)


def train_queue_model():
    log.info("Training queue prediction model …")

    # Try loading real queue data from DB first
    try:
        conn = get_conn()
        df = pd.read_sql(
            "SELECT EXTRACT(HOUR FROM recorded_at)::int AS hour, "
            "       EXTRACT(DOW  FROM recorded_at)::int AS weekday, "
            "       people_count, estimated_wait_time AS wait_time "
            "FROM queue_data WHERE people_count IS NOT NULL",
            conn,
        )
        conn.close()
        if len(df) < 100:
            raise ValueError("Not enough real queue data – using synthetic")
        log.info(f"Loaded {len(df)} real queue records from DB")
    except Exception as e:
        log.warning(f"{e}. Generating synthetic queue data.")
        df = generate_queue_training_data()

    X = df[["hour", "weekday", "people_count"]].values
    y = df["wait_time"].values

    model = GradientBoostingRegressor(
        n_estimators=200, learning_rate=0.05, max_depth=4, random_state=42
    )
    model.fit(X, y)

    from sklearn.metrics import mean_absolute_error
    preds = model.predict(X)
    log.info(f"Queue model MAE (train): {mean_absolute_error(y, preds):.1f} min")

    joblib.dump(model, "models/queue_predictor_real.pkl")
    log.info("Queue model saved ✓")


# ── Entry Point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    train_classification_model()
    train_queue_model()
    log.info("All models trained and saved. Restart the API server to load them.")
