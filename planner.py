"""Agent workout generation and offline reference planning from reviewed catalogs.

This is a deterministic planning demo, not a medical recommendation engine.
Never creates a fictitious completed history for a real user.
"""
import json
from copy import deepcopy
from itertools import combinations, product

from constraints import DAYS, EXERCISES, Invalid, allergen_set, validate_bundle, validate_workout, words, workout_schema
from demo_data import base_bundle, catalog

RECIPES = [
    ('Lentil & vegetable rice bowl', [('rice', 1.5), ('lentils', 1), ('broccoli', 1)]),
    ('Tofu & vegetable rice bowl', [('rice', 1.5), ('tofu', 1), ('broccoli', 1)]),
    ('Lentil & tofu protein bowl', [('rice', 1), ('lentils', 0.8), ('tofu', 0.6), ('broccoli', 1)]),
    ('Chicken & vegetable rice bowl', [('rice', 1.5), ('chicken', 1.5), ('broccoli', 1)]),
    ('Egg & tofu rice bowl', [('rice', 1.5), ('egg', 2), ('tofu', 0.5), ('broccoli', 1)]),
    ('Salmon & vegetable rice bowl', [('rice', 1.5), ('salmon', 1), ('broccoli', 1)]),
    ('Oats & milk breakfast', [('oats', 2), ('milk', 1)]),
    ('Oats & peanut bowl', [('oats', 2), ('peanut', 1)]),
]
NAMES = {'goblet_squat':'Goblet squat', 'dumbbell_row':'Dumbbell row', 'push_up':'Push-up',
         'barbell_squat':'Barbell squat', 'bench_press':'Bench press', 'lat_pulldown':'Lat pulldown'}
FOOD_NAMES = {'rice':'Rice','lentils':'Lentils','broccoli':'Broccoli','tofu':'Tofu','chicken':'Chicken',
              'egg':'Egg','salmon':'Salmon','oats':'Oats','milk':'Milk','peanut':'Peanut',
              'bread':'Bread','shrimp':'Shrimp','almond':'Almond','sesame':'Sesame'}


def demo_history():
    history = base_bundle()['previous_workout']
    for day in history['days']:
        if day['exercises']:
            day['exercises'] += [dict(id='dumbbell_row',name=NAMES['dumbbell_row'],equipment=['dumbbell'],sets=3,reps=10,weight_kg=10),
                                 dict(id='push_up',name=NAMES['push_up'],equipment=['bodyweight'],sets=3,reps=10,weight_kg=0)]
    return history


def build_workout(profile, previous, progression_pct=0):
    gear = set(profile['equipment']) | {'bodyweight'}
    # Keep comparable movements where possible, rather than fabricating a new baseline.
    known = {}
    if isinstance(previous, dict):
        for day in previous.get('days', []):
            if not isinstance(day, dict): continue
            for e in day.get('exercises', []):
                if isinstance(e, dict) and e.get('id') in EXERCISES and EXERCISES[e['id']] <= gear:
                    known.setdefault(e['id'], deepcopy(e))
    if not known:
        for eid in ['goblet_squat','dumbbell_row','push_up']:
            if EXERCISES[eid] <= gear:
                known[eid] = dict(id=eid,name=NAMES[eid],equipment=sorted(EXERCISES[eid]),sets=3,reps=10,weight_kg=0 if eid=='push_up' else 10)
    exercises = list(known.values())[:3]
    for e in exercises:
        e['weight_kg'] = round(e['weight_kg'] * (1+progression_pct/100), 2)
    available = [d for d in DAYS if d in profile['available_days']]
    count = min(len(available), profile['max_training_days'], 7-profile['min_rest_days'])
    fallback = None
    for n in range(count, -1, -1):
        for selected in combinations(available, n):
            plan = dict(days=[dict(day=d,exercises=deepcopy(exercises) if d in selected else []) for d in DAYS])
            checks = validate_workout(plan, profile, previous)
            # Only schedule around rest/availability here. Progression violations remain visible;
            # do not silently turn an unsafe requested increase into a zero-session PASS.
            schedule_ok = all(c['status']=='PASS' for c in checks['checks'] if c['code'] in {'AVAILABLE_DAYS','REST_DAYS'})
            if schedule_ok:
                return plan
            if fallback is None: fallback = plan
    return fallback or dict(days=[dict(day=d,exercises=[]) for d in DAYS])


def build_meals(profile, workout, foods):
    recipes = []
    try:
        allergies = allergen_set(profile['allergens'],'allergens')
        diets = words(profile['dietary_preferences'],'dietary_preferences')
        excluded = set(profile['excluded_ingredients'])
        for name, ingredients in RECIPES:
            if all(iid not in excluded and not allergies & (allergen_set(foods[iid]['allergens'],iid) | allergen_set(foods[iid]['may_contain'],iid))
                   and diets <= set(foods[iid]['diet_tags']) for iid,_ in ingredients):
                recipes.append((name,ingredients))
    except (Invalid, KeyError, TypeError):
        recipes = []
    active = {d['day'] for d in workout['days'] if d['exercises']}
    days, used = [], {}
    for day in DAYS:
        kind = 'training' if day in active else 'rest'
        target = profile['nutrition_targets'].get(kind)
        desired = (target['min_kcal']+target['max_kcal'])/2 if target else 1800
        cap = min(profile['daily_budget_sgd'], profile['weekly_budget_sgd']/7)
        options = []
        for trio in product(recipes, repeat=3):
            raw_kcal = sum(foods[iid]['kcal']*amount for _,parts in trio for iid,amount in parts)
            scale = desired/raw_kcal
            meals = [dict(name=name,ingredients=[dict(id=iid,servings=round(amount*scale,6)) for iid,amount in parts]) for name,parts in trio]
            cost = sum(foods[i['id']]['cost']*i['servings'] for m in meals for i in m['ingredients'])
            protein = sum(foods[i['id']]['protein_g']*i['servings'] for m in meals for i in m['ingredients'])
            fits = cost <= cap+1e-8 and (not target or protein >= target['min_protein_g'])
            names = [m['name'] for m in meals]
            # Prefer a fitting day, variety across days/within a day, then lower cost.
            score = (not fits, sum(used.get(name,0) for name in names), 3-len(set(names)), cost)
            options.append((score,meals))
        meals = min(options,key=lambda row:row[0])[1] if options else []
        for meal in meals: used[meal['name']] = used.get(meal['name'],0)+1
        days.append(dict(day=day,meals=meals))
    return dict(currency='SGD',days=days)


def generate_week(profile, previous, progression_pct=0):
    """Return a candidate plus checks. An infeasible request stays a blocked draft."""
    foods = catalog()
    workout = build_workout(profile,previous,progression_pct)
    meals = build_meals(profile,workout,foods)
    bundle = dict(profile=deepcopy(profile),workout=workout,previous_workout=deepcopy(previous),meals=meals)
    return bundle, validate_bundle(bundle,foods)

def generate_agent_week(inputs, start):
    """Ask the model for the workout, then derive meals from its actual training days."""
    from vision import model_reply
    movement = {"type": "object", "additionalProperties": False,
                "required": ["id", "sets", "reps", "weight_kg"],
                "properties": {"id": {"type": "string", "enum": list(NAMES)},
                               "sets": {"type": "integer"}, "reps": {"type": "integer"},
                               "weight_kg": {"type": "number"}}}
    day_schema = {"type": "object", "additionalProperties": False, "required": ["day", "exercises"],
                  "properties": {"day": {"type": "string", "enum": list(DAYS)},
                                 "exercises": {"type": "array", "items": movement}}}
    schema = {"type": "object", "additionalProperties": False, "required": ["days"],
              "properties": {"days": {"type": "array", "items": day_schema}}}
    prompt = ("Design the user's seven-day strength workout. Return Mon through Sun once each, "
              "using [] for rest days. Schedule the requested number of sessions where feasible. "
              "Use only available equipment and the supplied exercise catalog. Use comparable movements "
              "from completed history when available. Respect recovery, progression limits and the goal. "
              "Use external kg (zero for bodyweight), 1-30 sets and 1-500 reps. For a deload reduce sets "
              "from the baseline, with at least one set per exercise. Do not invent past training.")
    request = dict(week_start=start.isoformat(), goal=inputs["goal"], profile=inputs["profile"],
                   completed_history=inputs["previous"], requested_increase_pct=inputs["progression"],
                   deload=inputs["deload"], catalog={eid:sorted(gear) for eid,gear in EXERCISES.items()})
    raw = model_reply([{"role":"system","content":prompt},
                       {"role":"user","content":json.dumps(request, allow_nan=False)}],
                      "OPENAI_PLANNER_MODEL", {"type":"json_schema","json_schema":{
                          "name":"weekly_workout","strict":True,"schema":schema}})
    try:
        workout = json.loads(raw)
        for day in workout["days"]:
            for exercise in day["exercises"]:
                eid = exercise["id"]
                exercise["name"] = NAMES[eid]
                exercise["equipment"] = sorted(EXERCISES[eid])
                if (type(exercise["sets"]) is not int or not 1 <= exercise["sets"] <= 30
                    or type(exercise["reps"]) is not int or not 1 <= exercise["reps"] <= 500):
                    raise ValueError("Invalid sets or repetitions.")
        workout["days"] = workout_schema(workout)
    except (KeyError, TypeError, ValueError, OverflowError, RecursionError) as err:
        raise ValueError("The agent returned an invalid workout. Generate the week again.") from err
    return dict(profile=deepcopy(inputs["profile"]), previous_workout=deepcopy(inputs["previous"]),
                workout=workout, meals=build_meals(inputs["profile"], workout, catalog()))
