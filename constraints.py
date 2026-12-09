"""Deterministic, fail-closed plan checks. No model calls or credentials required.

Thresholds are configurable demo policies, not clinical safety guarantees.
All plans cover one complete Monday-Sunday week; meals use catalog serving IDs.
"""
import math
import re

DAYS = ('Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun')
ALLERGENS = {'milk', 'egg', 'fish', 'shellfish', 'tree_nuts', 'peanut', 'wheat', 'soy', 'sesame'}
DIETS = {'vegan', 'vegetarian', 'pescatarian', 'gluten_free', 'dairy_free', 'halal'}
EXERCISES = {'goblet_squat': {'dumbbell'}, 'dumbbell_row': {'dumbbell'},
             'push_up': {'bodyweight'}, 'barbell_squat': {'barbell', 'squat_rack'},
             'bench_press': {'barbell', 'bench'}, 'lat_pulldown': {'cable_machine'}}
ALIASES = {'dairy': 'milk', 'eggs': 'egg', 'peanuts': 'peanut', 'nuts': 'tree_nuts',
           'tree nuts': 'tree_nuts', 'soya': 'soy', 'soybeans': 'soy',
           'crustaceans': 'shellfish', 'molluscs': 'shellfish'}


class Invalid(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise Invalid(message)


def number(value, path, minimum=0, maximum=None, integer=False):
    try:
        finite = type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        finite = False
    require(finite, f'{path}: enter a finite number.')
    require(value >= minimum and (maximum is None or value <= maximum), f'{path}: number outside allowed range.')
    require(not integer or int(value) == value, f'{path}: enter a whole number.')
    return value


def words(value, path):
    require(isinstance(value, list), f'{path}: expected a list (use [] for none).')
    require(all(isinstance(v, str) and v.strip() for v in value), f'{path}: names must be non-empty text.')
    return {re.sub(r'\s+', ' ', v.strip().lower()) for v in value}


def allergen_set(value, path):
    result = {ALIASES.get(v, v) for v in words(value, path)}
    require(result <= ALLERGENS, f'{path}: unsupported allergen(s): {sorted(result - ALLERGENS)}. Review required.')
    return result


def week(plan, field):
    require(isinstance(plan, dict), 'Plan must be an object.')
    days = plan.get('days')
    require(isinstance(days, list) and len(days) == 7, 'Include exactly seven days, Mon-Sun; do not omit rest days.')
    require(all(isinstance(d, dict) for d in days), 'Every day must be an object.')
    require({d.get('day') for d in days if isinstance(d.get('day'), str)} == set(DAYS),
            'Each of Mon-Sun must appear exactly once.')
    for day in days:
        require(isinstance(day.get(field), list), f'{day["day"]}.{field}: expected a list.')
    return sorted(days, key=lambda d: DAYS.index(d['day']))


def check(code, errors, success, fix):
    return dict(code=code, status='FAIL' if errors else 'PASS',
                details=errors or [success], suggestion=fix if errors else '')


def report(checks, **extra):
    return dict(valid=bool(checks) and all(c['status'] == 'PASS' for c in checks), checks=checks, **extra)


def invalid_report(error):
    return report([check('INPUT', [str(error)], '', 'Correct the missing or malformed input, then recheck.')])


def safety(profile):
    require(isinstance(profile, dict), 'Profile must be an object.')
    supported = {'health_flags', 'equipment', 'available_days', 'max_training_days', 'min_rest_days',
                 'max_consecutive_days', 'max_volume_increase_pct', 'max_load_increase_pct',
                 'allergens', 'dietary_preferences', 'excluded_ingredients', 'daily_budget_sgd',
                 'weekly_budget_sgd', 'nutrition_targets'}
    require(set(profile) <= supported, f'Unsupported profile constraints: {sorted(set(profile)-supported)}. Review required.')
    flags = profile.get('health_flags')
    words(flags, 'health_flags')
    return check('SAFETY', ['Health condition, pregnancy, pain or another review flag: ' + ', '.join(flags)] if flags else [],
                 'No health review flags declared.', 'Seek a qualified professional before adopting this plan. No treatment advice is generated.')


def workout_schema(plan):
    days = week(plan, 'exercises')
    for day in days:
        ids = set()
        for e in day['exercises']:
            path = day['day']
            require(isinstance(e, dict), f'{path}: exercise must be an object.')
            require(isinstance(e.get('id'), str) and e['id'].strip(), f'{path}: exercise id required.')
            require(e['id'] not in ids, f'{path}: duplicate exercise id {e["id"]}; combine its sets.')
            ids.add(e['id'])
            require(isinstance(e.get('name'), str) and e['name'].strip(), f'{path}: exercise name required.')
            path += '.' + e['id']
            gear = words(e.get('equipment'), path + '.equipment')
            require(e['id'] in EXERCISES, f'{path}: unknown exercise; reviewed exercise metadata required.')
            require(gear == EXERCISES[e['id']], f'{path}: equipment must match exercise catalog: {sorted(EXERCISES[e["id"]])}.')
            number(e.get('sets'), path + '.sets', 1, integer=True)
            number(e.get('reps'), path + '.reps', 1, integer=True)
            number(e.get('weight_kg'), path + '.weight_kg')
    return days


def metrics(days):
    result = {}
    for day in days:
        for e in day['exercises']:
            reps = number(e['sets'] * e['reps'], 'Session repetitions')
            load = number(reps * e['weight_kg'], 'Session external load-volume')
            r = result.setdefault(e['id'], dict(reps=0, load=0, peak=0, peak_reps=0, peak_load=0))
            r['reps'] += reps
            r['load'] += load
            r['peak'] = max(r['peak'], e['weight_kg'])
            r['peak_reps'] = max(r['peak_reps'], reps)
            r['peak_load'] = max(r['peak_load'], load)
            for value in r.values(): number(value, 'Training totals')
    return result


def validate_workout(plan, profile, previous):
    try:
        checks = [safety(profile)]
        days = workout_schema(plan)
        gear = words(profile.get('equipment'), 'equipment')
        available = profile.get('available_days')
        words(available, 'available_days')
        require(set(available) <= set(DAYS), 'available_days: use Mon-Sun.')
        limit = number(profile.get('max_training_days'), 'max_training_days', 0, 7, True)
        rest_min = number(profile.get('min_rest_days'), 'min_rest_days', 1, 7, True)
        consecutive_max = number(profile.get('max_consecutive_days'), 'max_consecutive_days', 1, 6, True)
        volume_pct = number(profile.get('max_volume_increase_pct'), 'max_volume_increase_pct', 0, 100)
        load_pct = number(profile.get('max_load_increase_pct'), 'max_load_increase_pct', 0, 100)
        active = [d['day'] for d in days if d['exercises']]
        errors = []
        for d in days:
            for e in d['exercises']:
                missing = words(e['equipment'], 'equipment') - gear - {'bodyweight'}
                if missing:
                    errors.append(f'{d["day"]} / {e["name"]}: unavailable equipment: {", ".join(sorted(missing))}.')
        checks.append(check('EQUIPMENT', errors, 'All declared equipment is available.', 'Replace the exercise or provide the missing equipment.'))
        errors = [f'Training on unavailable day: {d}.' for d in active if d not in available]
        if len(active) > limit:
            errors.append(f'{len(active)} training days exceeds your limit of {limit}.')
        checks.append(check('AVAILABLE_DAYS', errors, f'{len(active)} training days fit your availability.', 'Move or remove sessions to fit available days.'))
        errors = []
        if 7 - len(active) < rest_min:
            errors.append(f'Only {7-len(active)} rest days; at least {rest_min} required.')
        # Cyclic run also checks Sun -> Mon for a repeating weekly schedule.
        streak = longest = 0
        for d in days * 2:
            streak = streak + 1 if d['exercises'] else 0
            longest = max(longest, streak)
        longest = min(longest, 7)
        if longest > consecutive_max:
            errors.append(f'{longest} consecutive training days (including Sun-Mon); limit {consecutive_max}.')
        checks.append(check('REST_DAYS', errors, f'{7-len(active)} rest days; longest training streak {longest}.', 'Insert rest days and separate consecutive sessions.'))
        errors = []
        try:
            old_days = workout_schema(previous)
            old, new = metrics(old_days), metrics(days)
            # Include the actual previous Sunday -> planned Monday boundary too.
            tail = head = 0
            for d in reversed(old_days):
                if not d['exercises']: break
                tail += 1
            for d in days:
                if not d['exercises']: break
                head += 1
            if tail + head > consecutive_max:
                checks[3]['status'] = 'FAIL'
                checks[3]['details'] = [f'Previous week / new week boundary: {tail+head} consecutive training days; limit {consecutive_max}.']
                checks[3]['suggestion'] = 'Rest before beginning this week.'
            for key, label in [('reps', 'total repetitions'), ('load', 'external load-volume (kg-reps)')]:
                before = sum(e[key] for e in old.values())
                after = sum(e[key] for e in new.values())
                if after > before * (1 + volume_pct/100) + 1e-8:
                    errors.append(f'Weekly {label}: {before:g} -> {after:g}; allowed increase {volume_pct:g}%.')
                before_peak = max(sum(e[key] for e in metrics([d]).values()) for d in old_days)
                after_peak = max(sum(e[key] for e in metrics([d]).values()) for d in days)
                if after_peak > before_peak * (1 + volume_pct/100) + 1e-8:
                    errors.append(f'Peak session {label}: {before_peak:g} -> {after_peak:g}; allowed increase {volume_pct:g}%.')
            for eid, curr in new.items():
                if eid not in old:
                    errors.append(f'{eid}: no comparable previous exercise; review a starting baseline.')
                    continue
                for key, pct, label in [('reps', volume_pct, 'repetitions'), ('load', volume_pct, 'load-volume'), ('peak', load_pct, 'peak weight (kg)'),
                                        ('peak_reps', volume_pct, 'peak session repetitions'), ('peak_load', volume_pct, 'peak session load-volume')]:
                    before, after = old[eid][key], curr[key]
                    if after > before * (1 + pct/100) + 1e-8:
                        errors.append(f'{eid} {label}: {before:g} -> {after:g}; allowed increase {pct:g}%.')
        except Invalid as err:
            errors.append('Progression cannot be checked (proposed / previous week): ' + str(err))
        checks.append(check('PROGRESSION', errors, 'Weekly and per-exercise changes are within the configured limits.',
                            'Reduce the increase or supply a comparable completed prior week. A missing/zero baseline cannot approve an increase.'))
        return report(checks)
    except Invalid as err:
        return invalid_report(err)


def validate_meals(plan, profile, catalog, training_days=()):
    try:
        checks = [safety(profile)]
        days = week(plan, 'meals')
        require(plan.get('currency') == 'SGD', 'Meal plan currency must be SGD; conversion is not assumed.')
        allergies = allergen_set(profile.get('allergens'), 'allergens')
        diets = words(profile.get('dietary_preferences'), 'dietary_preferences')
        require(diets <= DIETS, f'Unsupported dietary constraints: {sorted(diets-DIETS)}. Review required.')
        excluded = words(profile.get('excluded_ingredients'), 'excluded_ingredients')
        require(excluded <= set(catalog), f'Unknown excluded ingredient IDs: {sorted(excluded-set(catalog))}.')
        daily_budget = number(profile.get('daily_budget_sgd'), 'daily_budget_sgd')
        weekly_budget = number(profile.get('weekly_budget_sgd'), 'weekly_budget_sgd')
        targets = profile.get('nutrition_targets')
        require(isinstance(targets, dict), 'nutrition_targets: use {} to disable, or training/rest target objects.')
        require(set(targets) <= {'training', 'rest'}, 'Unknown nutrition target day type.')
        if targets:
            require(set(targets) == {'training', 'rest'}, 'Specify both training and rest targets.')
        for kind, target in targets.items():
            require(isinstance(target, dict) and set(target) == {'min_kcal', 'max_kcal', 'min_protein_g'}, f'{kind}: specify min_kcal, max_kcal and min_protein_g.')
            for key, value in target.items(): number(value, kind+'.'+key)
            require(target['max_kcal'] >= target['min_kcal'], f'{kind}: max_kcal must be >= min_kcal.')
        errors = {c: [] for c in ('ALLERGENS', 'DIET', 'BUDGET', 'NUTRITION_TARGETS')}
        totals, grocery = [], {}
        for day in days:
            require(bool(day['meals']), f'{day["day"]}: full-day meal plan required; empty days cannot pass.')
            total = dict(day=day['day'], cost=0.0, kcal=0.0, protein_g=0.0)
            for meal in day['meals']:
                require(isinstance(meal, dict) and isinstance(meal.get('name'), str) and meal['name'].strip(), 'Each meal needs a name.')
                path = day['day'] + ' / ' + meal['name']
                ingredients = meal.get('ingredients')
                require(isinstance(ingredients, list) and bool(ingredients), path + ': ingredient list required.')
                for item in ingredients:
                    require(isinstance(item, dict) and isinstance(item.get('id'), str), path + ': ingredient id required.')
                    iid = item['id']
                    require(iid in catalog, path + ': unknown ingredient ' + iid + '; supply reviewed catalog evidence before use.')
                    amount = number(item.get('servings'), path+'.'+iid+'.servings', 0.001)
                    food = catalog[iid]
                    require(food.get('evidence'), iid + ': catalog evidence missing.')
                    allergens = allergen_set(food.get('allergens'), iid+'.allergens') | allergen_set(food.get('may_contain'), iid+'.may_contain')
                    tags = words(food.get('diet_tags'), iid+'.diet_tags')
                    hit = allergies & allergens
                    if hit: errors['ALLERGENS'].append(f'{path} / {iid}: contains or may contain {", ".join(sorted(hit))}.')
                    missing = diets - tags
                    if missing: errors['DIET'].append(f'{path} / {iid}: not verified for {", ".join(sorted(missing))}.')
                    if iid in excluded: errors['DIET'].append(f'{path}: excluded ingredient {iid}.')
                    for key in ('cost', 'kcal', 'protein_g'):
                        total[key] += number(food.get(key), iid+'.'+key) * amount
                    grocery[iid] = grocery.get(iid, 0) + amount
            require(all(math.isfinite(total[k]) for k in ('cost','kcal','protein_g')), 'Meal totals exceed numeric limits.')
            if total['cost'] > daily_budget + 1e-8:
                errors['BUDGET'].append(f'{day["day"]}: SGD {total["cost"]:.2f} exceeds daily budget {daily_budget:.2f}.')
            kind = 'training' if day['day'] in training_days else 'rest'
            if targets:
                t = targets[kind]
                if not t['min_kcal'] <= total['kcal'] <= t['max_kcal']:
                    errors['NUTRITION_TARGETS'].append(f'{day["day"]} ({kind}): {total["kcal"]:.0f} kcal outside {t["min_kcal"]:g}-{t["max_kcal"]:g}.')
                if total['protein_g'] < t['min_protein_g']:
                    errors['NUTRITION_TARGETS'].append(f'{day["day"]} ({kind}): protein {total["protein_g"]:.1f} g below {t["min_protein_g"]:g} g.')
            totals.append(total)
        weekly = sum(t['cost'] for t in totals)
        if weekly > weekly_budget + 1e-8:
            errors['BUDGET'].append(f'Week: SGD {weekly:.2f} exceeds weekly budget {weekly_budget:.2f}.')
        messages = {
            'ALLERGENS': ('No declared allergen matches in the fixture catalog.', 'Replace all implicated ingredients; check product labels and cross-contact evidence.'),
            'DIET': ('All requested dietary tags and ingredient exclusions match.', 'Use ingredients verified for every requested preference.'),
            'BUDGET': (f'Estimated week cost SGD {weekly:.2f}; each day also fits.', 'Reduce portions/cost or explicitly revise the budget.'),
            'NUTRITION_TARGETS': ('User-set training/rest targets met.' if targets else 'No nutrition targets requested; this check is not a health assessment.', 'Adjust portions to the user-set training/rest targets.')}
        for code, (success, fix) in messages.items(): checks.append(check(code, errors[code], success, fix))
        return report(checks, daily_totals=totals, grocery=grocery)
    except Invalid as err:
        return invalid_report(err)


def validate_bundle(bundle, catalog):
    """Single acceptance boundary used by both UI and evaluation. Never trust saved status."""
    if not isinstance(bundle, dict):
        bad = invalid_report('Bundle must be an object.')
        return dict(valid=False, workout=bad, meals=bad)
    workout = validate_workout(bundle.get('workout'), bundle.get('profile'), bundle.get('previous_workout'))
    try:
        active = [d['day'] for d in workout_schema(bundle.get('workout')) if d['exercises']]
    except Invalid:
        active = []
    meals = validate_meals(bundle.get('meals'), bundle.get('profile'), catalog, active)
    return dict(valid=workout['valid'] and meals['valid'], workout=workout, meals=meals)
