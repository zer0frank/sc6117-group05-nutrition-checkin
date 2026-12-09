"""Score paired held-out meal predictions. Usage: python meal_metrics.py measurements.csv"""
import csv
import json
import math
import sys
from collections import defaultdict

NUTRIENTS = ("kcal","protein_g","carbs_g","fat_g")


def report(rows):
    groups = defaultdict(list)
    seen = set()
    for row in rows:
        key = row["meal_id"].strip()
        category = row["category"].strip()
        if not key or key in seen or not category or category == "Overall":
            raise ValueError("Use a unique meal_id and a category on every row.")
        seen.add(key)
        groups["Overall"].append(row)
        groups[category].append(row)
    output = {}
    for group, meals in groups.items():
        metrics = {}
        for nutrient in NUTRIENTS:
            errors = {"baseline": [], "pipeline": []}
            covered = {arm:0 for arm in errors}
            for row in meals:
                truth = float(row["truth_"+nutrient])
                if not math.isfinite(truth) or truth < 0:
                    raise ValueError("Invalid ground truth for "+row["meal_id"])
                observed = {}
                for arm in errors:
                    raw = row[arm+"_"+nutrient].strip()
                    if raw:
                        value = float(raw)
                        if not math.isfinite(value) or value < 0:
                            raise ValueError("Invalid prediction for "+row["meal_id"])
                        observed[arm] = abs(value-truth)
                        covered[arm] += 1
                if len(observed)==2:
                    for arm in errors:
                        errors[arm].append(observed[arm])
            metrics[nutrient] = {"predictions":covered,"paired_n":len(errors["baseline"]),
                                 "paired_MAE":{k:sum(v)/len(v) if v else None for k,v in errors.items()}}
        output[group] = {"meals":len(meals),"metrics":metrics}
    return output


if __name__=="__main__":
    with open(sys.argv[1],encoding="utf-8-sig",newline="") as file:
        result=report(csv.DictReader(file))
    print(json.dumps(result,indent=2))
