"""
seed_data.py  –  SmartGov AI
Inserts realistic, diverse complaints into the DB for training & demo.

Usage:
    python seed_data.py          # inserts 10 000 rows (default)
    python seed_data.py --rows 500
"""

import argparse
import os
import random
import psycopg2
from datetime import datetime, timedelta

# ── Diverse complaint pool (10 per department) ────────────────────────────────
COMPLAINTS = {
    "water_supply": [
        ("पानी की सप्लाई 3 दिन से बंद है, बच्चे बीमार हो रहे हैं", "high"),
        ("नल में गंदा पानी आ रहा है, बदबू आ रही है", "high"),
        ("Water supply pipeline burst near sector 5", "high"),
        ("पानी का प्रेशर बहुत कम है, ऊपरी मंज़िल तक नहीं पहुँचता", "medium"),
        ("Overhead tank not filled since 2 days", "medium"),
        ("पानी का बिल गलत आया है", "low"),
        ("Water meter installed but no supply", "medium"),
        ("गली में पाइप लीक हो रही है", "medium"),
        ("Tanker not arrived in our area this week", "high"),
        ("पानी की सप्लाई अनियमित है, कभी आती है कभी नहीं", "low"),
    ],
    "electricity": [
        ("बिजली 12 घंटे से नहीं है, ट्रांसफॉर्मर खराब हो गया", "high"),
        ("Power outage since last night, no response from helpline", "high"),
        ("स्ट्रीट लाइट 1 हफ्ते से बंद है, रात को डर लगता है", "medium"),
        ("Electricity bill doubled without reason", "low"),
        ("गली में तार टूटा हुआ है, खतरा है", "high"),
        ("Frequent power cuts during peak summer hours", "medium"),
        ("बिजली का खंभा झुका हुआ है, गिरने का डर है", "high"),
        ("Meter burnt, department not replacing it", "medium"),
        ("Street light ON during daytime wasting electricity", "low"),
        ("New connection applied 3 months ago, no action taken", "low"),
    ],
    "sanitation": [
        ("नाली चोक है, गंदा पानी घर में घुस रहा है", "high"),
        ("Garbage not collected for 5 days, smell unbearable", "high"),
        ("कचरा उठाने वाला नहीं आ रहा है", "medium"),
        ("Open drain near school, kids falling sick", "high"),
        ("Dead animal on road since 2 days, no action", "high"),
        ("सार्वजनिक शौचालय बंद पड़ा है, लोग खुले में जाते हैं", "medium"),
        ("Sewage water overflowing on main road", "high"),
        ("Dustbin overflowing near market", "medium"),
        ("कचरा गाड़ी हफ्ते में एक बार ही आती है", "low"),
        ("Illegal dumping of construction waste on plot", "medium"),
    ],
    "roads": [
        ("सड़क पर बड़े गड्ढे हैं, रात को accident हो गया", "high"),
        ("Pothole on highway caused bike accident, person injured", "high"),
        ("सड़क की मरम्मत 2 साल से नहीं हुई", "medium"),
        ("Road divider broken, vehicles crossing from wrong side", "high"),
        ("फुटपाथ पर अतिक्रमण है, पैदल चलना मुश्किल है", "medium"),
        ("Speed breaker removed, accidents increasing", "medium"),
        ("सड़क पर पानी भरा रहता है बारिश में", "medium"),
        ("Traffic signal not working at main crossing", "high"),
        ("Road marking faded, lane discipline issue", "low"),
        ("Construction debris blocking half the road for weeks", "medium"),
    ],
    "health": [
        ("सरकारी अस्पताल में बेड नहीं मिला, मरीज़ बाहर पड़ा है", "high"),
        ("Ambulance did not arrive despite repeated calls", "high"),
        ("PHC closed during official working hours", "high"),
        ("दवाइयां स्टॉक में नहीं हैं, बाहर से खरीदनी पड़ रही हैं", "medium"),
        ("Doctor absent from government clinic regularly", "medium"),
        ("आंगनवाड़ी में पोषण आहार नहीं मिल रहा", "medium"),
        ("Health camp cancelled without notice", "low"),
        ("Blood bank stock empty, patient suffering", "high"),
        ("Vaccination drive not conducted this month", "medium"),
        ("Medical waste dumped in open area near hospital", "high"),
    ],
}

DEPARTMENTS = list(COMPLAINTS.keys())


def weighted_random_complaint():
    dept = random.choice(DEPARTMENTS)
    text, priority = random.choice(COMPLAINTS[dept])
    # Add slight variation
    variations = ["", " कृपया जल्दी कार्रवाई करें।", " Please resolve urgently.", " आज तक कोई जवाब नहीं।"]
    text += random.choice(variations)
    return dept, text, priority


def seed(rows: int):
    conn = psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        database=os.getenv("DB_NAME", "smartgov_ai"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD", "password"),
    )
    cur = conn.cursor()

    print(f"Inserting {rows:,} complaints …")
    batch = []
    now = datetime.now()

    for i in range(rows):
        dept, text, priority = weighted_random_complaint()
        cid = f"CIT{random.randint(10000, 99999)}"
        # Spread across last 30 days
        created = now - timedelta(
            days=random.randint(0, 30),
            hours=random.randint(0, 23),
            minutes=random.randint(0, 59),
        )
        lang = "hi" if any(c > "\u007F" for c in text) else "en"
        batch.append((cid, text, lang, dept, priority, created))

        if len(batch) == 500:
            cur.executemany(
                """
                INSERT INTO complaints
                    (citizen_id, text, language, department, priority_level, created_at)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                batch,
            )
            conn.commit()
            batch = []
            print(f"  … {i + 1:,} / {rows:,}", end="\r")

    if batch:
        cur.executemany(
            """
            INSERT INTO complaints
                (citizen_id, text, language, department, priority_level, created_at)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            batch,
        )
        conn.commit()

    cur.close()
    conn.close()
    print(f"\n✅ {rows:,} complaints inserted successfully!")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=10_000)
    args = parser.parse_args()
    seed(args.rows)
