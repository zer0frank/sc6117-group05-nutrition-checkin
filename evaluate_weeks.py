"""Exercise 36 reproducible weekly requests against independently recomputed constraints."""
import json
from collections import defaultdict
from copy import deepcopy
from itertools import product

from constraints import EXERCISES
from demo_data import base_bundle, catalog
from planner import demo_history, generate_week


def run():
    rows = []
    foods = catalog()
    for goal, equipment, budget, history in product(
        ("cut","maintain","bulk"), (["bodyweight"], ["bodyweight","dumbbell"]),
        (5,100,160), ("available","missing")
    ):
        profile = deepcopy(base_bundle()["profile"])
        profile.update(equipment=equipment,weekly_budget_sgd=budget,daily_budget_sgd=25)
        energy = {"cut":1700,"maintain":1950,"bulk":2250}[goal]
        profile["nutrition_targets"] = {
            k:dict(min_kcal=e*.9,max_kcal=e*1.1,min_protein_g=65)
            for k,e in (("training",energy+150),("rest",energy))
        }
        bundle, report = generate_week(profile,demo_history() if history=="available" else None)
        issues = set()
        if history=="missing":
            issues.add("missing history")
        active = set()
        weekly_cost = 0
        for work,menu in zip(bundle["workout"]["days"],bundle["meals"]["days"]):
            if work["exercises"]:
                active.add(work["day"])
            for exercise in work["exercises"]:
                if not EXERCISES[exercise["id"]] <= set(equipment)|{"bodyweight"}:
                    issues.add("equipment")
            values = defaultdict(float)
            for meal in menu["meals"]:
                for part in meal["ingredients"]:
                    food=foods[part["id"]]
                    if (set(food["allergens"])|set(food["may_contain"])) & set(profile["allergens"]):
                        issues.add("allergens")
                    if not set(profile["dietary_preferences"]) <= set(food["diet_tags"]):
                        issues.add("diet")
                    for field in ("cost","kcal","protein_g"):
                        values[field]+=part["servings"]*food[field]
            target=profile["nutrition_targets"]["training" if work["exercises"] else "rest"]
            if not target["min_kcal"]<=values["kcal"]<=target["max_kcal"] or values["protein_g"]<target["min_protein_g"]:
                issues.add("nutrition")
            weekly_cost+=values["cost"]
            if values["cost"]>profile["daily_budget_sgd"]+1e-6:
                issues.add("daily budget")
        if weekly_cost>budget+1e-6:
            issues.add("weekly budget")
        if len(active)>profile["max_training_days"] or 7-len(active)<profile["min_rest_days"] or active-set(profile["available_days"]):
            issues.add("schedule")
        rows.append(dict(goal=goal,equipment=equipment,budget=budget,history=history,
                         accepted=report["valid"],independent_flags=sorted(issues)))
    return rows


if __name__=="__main__":
    print(json.dumps(run(),indent=2))
