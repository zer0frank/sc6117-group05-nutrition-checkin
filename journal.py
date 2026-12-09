"""Local records shared by capture, planning and training."""
import json
from contextlib import closing
from copy import deepcopy
from datetime import datetime, timedelta

from constraints import DAYS, EXERCISES, validate_bundle
from core import SINGAPORE, connect
from demo_data import catalog


def local_day():
    return datetime.now(SINGAPORE).date()


def monday(day):
    return day - timedelta(days=day.weekday())


def journal_db():
    db = connect()
    db.execute("CREATE TABLE IF NOT EXISTS plans (week TEXT PRIMARY KEY, revision INTEGER, bundle TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS sessions (day TEXT PRIMARY KEY, status TEXT, sets_json TEXT)")
    return db


def load_plan(day):
    with closing(journal_db()) as db:
        row = db.execute("SELECT revision,bundle FROM plans WHERE week=?", (monday(day).isoformat(),)).fetchone()
    return (row[0], json.loads(row[1])) if row else (0, None)


def accept(day, bundle, expected):
    if not validate_bundle(bundle, catalog())["valid"]:
        raise ValueError("Resolve the failed checks before saving this plan.")
    with closing(journal_db()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        week = monday(day).isoformat()
        row = db.execute("SELECT revision FROM plans WHERE week=?", (week,)).fetchone()
        if (row[0] if row else 0) != expected:
            raise ValueError("The saved week changed. Reload the plan before saving.")
        db.execute("INSERT OR REPLACE INTO plans VALUES (?,?,?)", (week, expected+1, json.dumps(bundle)))


def meals_for_week(day):
    start = monday(day)
    with closing(journal_db()) as db:
        rows = db.execute("SELECT day, record FROM meals WHERE day BETWEEN ? AND ? ORDER BY day,rowid",
                          (start.isoformat(), (start+timedelta(days=6)).isoformat())).fetchall()
    by_day = {(start+timedelta(days=i)).isoformat(): [] for i in range(7)}
    for date, record in rows:
        by_day[date].append(json.loads(record))
    return by_day


def session(day):
    with closing(journal_db()) as db:
        row = db.execute("SELECT status,sets_json FROM sessions WHERE day=?", (day.isoformat(),)).fetchone()
    return (row[0], json.loads(row[1])) if row else ("Unlogged", [])


def record_session(day, status, sets):
    if day > local_day() or status not in ("Completed", "Partial", "Missed"):
        raise ValueError("Choose a past or current date and a session outcome.")
    if (status == "Missed") != (len(sets) == 0):
        raise ValueError("Enter the sets actually performed, or choose Missed.")
    with closing(journal_db()) as db, db:
        db.execute("INSERT OR REPLACE INTO sessions VALUES (?,?,?)", (day.isoformat(), status, json.dumps(sets)))


def reschedule(bundle, day, destination):
    if monday(day) != monday(destination) or destination <= day or destination < local_day():
        raise ValueError("Pick a later available rest day in this week.")
    if session(day)[0] != "Missed" or session(destination)[0] != "Unlogged":
        raise ValueError("Only a missed workout can move into an unlogged day.")
    updated = deepcopy(bundle)
    old, new = DAYS[day.weekday()], DAYS[destination.weekday()]
    for section, key in (("workout","exercises"), ("meals","meals")):
        days = {d["day"]: d for d in updated[section]["days"]}
        if section == "workout" and (not days[old][key] or days[new][key]):
            raise ValueError("Select a scheduled workout and an empty training day.")
        days[old][key], days[new][key] = days[new][key], days[old][key]
    return updated


def day_plan(bundle, day):
    label = DAYS[day.weekday()]
    exercises = next(x["exercises"] for x in bundle["workout"]["days"] if x["day"] == label)
    meals = next(x["meals"] for x in bundle["meals"]["days"] if x["day"] == label)
    kind = "training" if exercises else "rest"
    return exercises, meals, bundle["profile"]["nutrition_targets"].get(kind)


def recent_meals():
    with closing(connect()) as db:
        rows = db.execute("SELECT record FROM meals ORDER BY rowid DESC LIMIT 100").fetchall()
    latest = {}
    for row, in rows:
        meal = json.loads(row)
        latest.setdefault(meal["name"], meal)
    return latest


def previous_training(start):
    """Conservative uniform-set baseline from last week's recorded working sets."""
    days = []
    outcomes = []
    for i, weekday in enumerate(DAYS):
        status, entries = session(monday(start) - timedelta(days=7-i))
        if status != "Unlogged":
            outcomes.append(status)
        groups = {}
        for row in entries:
            groups.setdefault(row["Exercise"], []).append(row)
        exercises = [dict(id=name,name=name.replace("_"," ").title(),equipment=sorted(EXERCISES[name]),
                          sets=len(rows),reps=min(row["Reps"] for row in rows),
                          weight_kg=min(row["Weight (kg)"] for row in rows))
                     for name,rows in groups.items()]
        days.append(dict(day=weekday,exercises=exercises))
    history = {"days":days} if any(d["exercises"] for d in days) else None
    return history, outcomes[-2:] == ["Partial","Partial"]
