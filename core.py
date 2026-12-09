import json
import math
import os
import re
import shutil
import sqlite3
import subprocess
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

import guard

ROOT = Path(__file__).resolve().parent
SAMPLE = ROOT / "data" / "samples" / "oats-label.png"
SOURCE = "https://digitalassets.pepsico.com/m/3462d84914f5228c/original/00030000010204_L1.pdf"
FIELDS = ("Energy (kcal)", "Protein (g)", "Carbohydrate (g)", "Fat (g)")
SINGAPORE = timezone(timedelta(hours=8))


def read_image(data):
    if len(data) > 8_000_000:
        raise ValueError("Use a JPG or PNG under 8 MB, or paste its label text.")
    import vision
    backend = vision.settings().get("OCR_BACKEND", "auto").lower()
    if backend not in {"auto", "tesseract", "vision"}:
        raise ValueError("Set OCR_BACKEND to auto, tesseract or vision in .env.")
    binary = shutil.which("tesseract") if backend != "vision" else None
    if binary is None:
        if backend == "tesseract":
            raise ValueError("Install Tesseract with English language data and add it to PATH.")
        return vision.transcribe_label(data)
    try:
        run = subprocess.run([binary, "stdin", "stdout", "-l", "eng", "--psm", "6"],
                             input=data, capture_output=True, timeout=25)
    except (OSError, subprocess.TimeoutExpired) as err:
        raise ValueError("Local OCR unavailable. Check Tesseract or paste the label text.") from err
    if run.returncode:
        raise ValueError("Tesseract could not read the image. Check English language data or paste the label text.")
    return run.stdout.decode("utf-8").strip()


def extract(text):
    # One English, gram-based nutrition column. Never infer missing nutrients.
    if re.search(r"per\s*100\s*g", text, re.I) and re.search(r"per\s*serving", text, re.I):
        raise ValueError("Two reference columns found. Paste just one with its reference weight.")
    patterns = [
        r"(?:servingsize.*?|per)(\d+(?:\.\d+)?)g",
        r"(?:calories|energy)(\d+(?:\.\d+)?)(?:kcal)?$",
        r"protein(\d+(?:\.\d+)?)g",
        r"(?:total)?carbohydrates?(\d+(?:\.\d+)?)g",
        r"(?:total)?fat(\d+(?:\.\d+)?)g",
    ]
    rows = [re.sub(r"[\s:]", "", line.lower()).replace("totai", "total") for line in text.splitlines()]
    values = []
    for pattern in patterns:
        hits = [float(m[1]) for row in rows if (m := re.match(pattern, row))]
        values.append(hits[0] if len(hits) == 1 else None)
    return values


def portion_values(basis, nutrients, grams):
    values = (basis, grams, *nutrients)
    if len(nutrients) != 4 or any(x is None or not math.isfinite(x) or x < 0 for x in values):
        raise ValueError("Complete every label field using a finite, non-negative number.")
    if not basis or not grams:
        raise ValueError("Enter positive weights for the reference serving and your portion.")
    return [round(x * grams / basis, 6) for x in nutrients]


def connect():
    default = os.getenv("NUTRITION_LOG_DB", str(ROOT / "meals.sqlite3"))
    db = sqlite3.connect(guard.db_path(default))
    db.execute("CREATE TABLE IF NOT EXISTS meals (token TEXT PRIMARY KEY, day TEXT, record TEXT)")
    return db


def save(token, name, source, basis, nutrients, grams):
    if not name.strip():
        raise ValueError("Enter a food name.")
    totals = portion_values(basis, nutrients, grams)
    record = dict(name=name.strip(), source=source, basis=basis, label=nutrients, grams=grams, totals=totals)
    with closing(connect()) as db, db:
        db.execute("INSERT OR IGNORE INTO meals VALUES (?, ?, ?)",
                   (token, datetime.now(SINGAPORE).date().isoformat(), json.dumps(record)))


def today():
    with closing(connect()) as db, db:
        return [json.loads(row[0]) for row in db.execute(
            "SELECT record FROM meals WHERE day=? ORDER BY rowid DESC",
            (datetime.now(SINGAPORE).date().isoformat(),))]
