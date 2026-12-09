"""Local lookup over the HPB Singapore Food Insights Database (SG FoodID) CSV export.

Per-100 g values only: rows measured per 100 ml (beverages) are skipped because the app
logs grams and we do not assume a density. Rows with any missing macro are skipped, never
filled in. Source: Singapore Food Insights Database (SG FoodID), Health Promotion Board.
"""
import csv
import math
import re
from functools import lru_cache
from pathlib import Path

CSV_PATH = Path(__file__).resolve().parent / "data" / "sgfoodid.csv"
TAG = "SG FoodID"
ATTRIBUTION = ("Contains information from the Singapore Food Insights Database (SG FoodID), "
               "Health Promotion Board, Singapore.")
COLUMNS = ("Energy (kcal) - Per 100", "Protein (g) - Per 100",
           "Carbohydrate (g) - Per 100", "Total Fat (g) - Per 100")
_STOP = {"a", "an", "the", "of", "with", "and", "in", "on", "plate", "bowl", "serving"}
_SERVING = re.compile(r"=\s*([\d.]+)\s*g\b")


def _tokens(text):
    out = set()
    for word in re.findall(r"[a-z]+", text.lower()):
        if word in _STOP:
            continue
        out.add(word[:-1] if len(word) > 3 and word.endswith("s") else word)
    return out


def _number(raw):
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) and value >= 0 else None


@lru_cache(maxsize=1)
def load(path=None):
    """Return a tuple of food records (per 100 g, complete macros only)."""
    foods = []
    with open(path or CSV_PATH, encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            if row.get("Per 100 Unit", "").strip() != "Per 100g":
                continue
            macros = [_number(row.get(c)) for c in COLUMNS]
            if any(m is None for m in macros):
                continue
            serving = row.get("Default Serving Size", "")
            found = _SERVING.search(serving)
            name = row["Food Name"].strip()
            foods.append(dict(name=name, tokens=_tokens(name), macros=macros,
                              category=row.get("Category", ""), serving_text=serving.strip(),
                              serving_g=float(found[1]) if found else None,
                              data_source=row.get("Source of Data", "")))
    return tuple(foods)


def search(query, limit=5, path=None):
    """Rank foods by query-token coverage, then by name brevity. Returns (strong, records)."""
    wanted = _tokens(query)
    if not wanted:
        return False, []
    scored = []
    for food in load(path):
        hit = len(wanted & food["tokens"])
        if hit:
            coverage = hit / len(wanted)
            scored.append((-coverage, -hit / len(food["tokens"]), len(food["name"]), food))
    scored.sort(key=lambda row: row[:3])
    top = [row[3] for row in scored[:limit]]
    return bool(scored) and scored[0][0] == -1.0, top


def label(food):
    extra = f", {food['serving_text']}" if food["serving_text"] and food["serving_text"] != "-" else ""
    return f"{food['name']} ({TAG}{extra})"


def matches(query, limit=5, path=None):
    """Return ({label: [kcal, protein, carbs, fat] per 100 g}, strong_match)."""
    strong, foods = search(query, limit, path)
    return {label(f): list(f["macros"]) for f in foods}, strong


def standard_serving_g(selected_label):
    """Grams of the default serving for a label produced by matches(), else None."""
    m = re.search(rf"\({TAG}, .*?= ([\d.]+) ?g\)$", selected_label)
    return float(m[1]) if m else None
