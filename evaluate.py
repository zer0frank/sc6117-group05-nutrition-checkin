"""Run deterministic regression fixtures, not a clinical or model accuracy study."""
import json

from constraints import validate_bundle
from demo_data import catalog, scenarios


def evaluate():
    rows = []
    for case in scenarios():
        result = validate_bundle(case['bundle'], catalog())
        observed = {kind: sorted(c['code'] for c in result[kind]['checks'] if c['status'] == 'FAIL')
                    for kind in ('workout', 'meals')}
        matched = all(observed[k] == sorted(case['expected_'+k]) for k in observed)
        expected_valid = not case['expected_workout'] and not case['expected_meals']
        rows.append(dict(name=case['name'], expected_valid=expected_valid, actual_valid=result['valid'],
                         failed_rules=observed, matched=matched and result['valid'] == expected_valid))
    return rows


if __name__ == '__main__':
    rows = evaluate()
    print(json.dumps(dict(cases=len(rows), matched=sum(r['matched'] for r in rows), results=rows), indent=2))
    raise SystemExit(0 if all(r['matched'] for r in rows) else 1)
