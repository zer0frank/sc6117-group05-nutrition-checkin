"""Synthetic fixtures for repeatable demonstrations; not real nutrition evidence."""
import json
from copy import deepcopy
from pathlib import Path

DATA = Path(__file__).resolve().parent / 'data'


def catalog():
    return json.loads((DATA / 'ingredients.json').read_text(encoding='utf-8'))


def base_bundle():
    return json.loads((DATA / 'valid_week.json').read_text(encoding='utf-8'))


def scenarios():
    """Each case holds its inputs and independently specified expected failed rules."""
    cases = []

    def add(name, mutate, workout=(), meals=()):
        b = deepcopy(base_bundle())
        mutate(b)
        cases.append(dict(name=name, bundle=b, expected_workout=list(workout), expected_meals=list(meals)))

    add('PASS - compatible week', lambda b: None)
    add('FAIL - missing equipment', lambda b: b['profile'].update(equipment=[]), ['EQUIPMENT'])
    add('FAIL - unavailable training day', lambda b: b['profile'].update(available_days=['Mon', 'Fri']), ['AVAILABLE_DAYS'])
    add('FAIL - too many training days', lambda b: b['profile'].update(max_training_days=2), ['AVAILABLE_DAYS'])
    add('FAIL - too few rest days', lambda b: b['profile'].update(min_rest_days=5), ['REST_DAYS'])
    def no_rest(b):
        for d in b['workout']['days']:
            d['exercises'] = deepcopy(b['workout']['days'][0]['exercises'])
    add('FAIL - no rest all week', no_rest, ['AVAILABLE_DAYS', 'REST_DAYS', 'PROGRESSION'])
    def jump(b): b['workout']['days'][0]['exercises'][0]['sets'] = 8
    add('FAIL - sudden volume jump', jump, ['PROGRESSION'])
    def weight(b): b['workout']['days'][0]['exercises'][0]['weight_kg'] = 40
    add('FAIL - sudden weight jump', weight, ['PROGRESSION'])
    add('FAIL - missing training history', lambda b: b.update(previous_workout=None), ['PROGRESSION'])
    def food(b, iid): b['meals']['days'][0]['meals'][0]['ingredients'].append(dict(id=iid, servings=1))
    add('FAIL - peanut allergen', lambda b: food(b, 'peanut'), meals=['ALLERGENS'])
    add('FAIL - may-contain allergen', lambda b: food(b, 'oats'), meals=['ALLERGENS'])
    add('FAIL - daily food budget', lambda b: b['profile'].update(daily_budget_sgd=5), meals=['BUDGET'])
    add('FAIL - weekly food budget', lambda b: b['profile'].update(weekly_budget_sgd=40), meals=['BUDGET'])
    add('FAIL - vegan preference', lambda b: food(b, 'chicken'), meals=['DIET'])
    add('FAIL - excluded ingredient', lambda b: b['profile'].update(excluded_ingredients=['lentils']), meals=['DIET'])
    add('FAIL - unknown ingredient', lambda b: food(b, 'mystery_sauce'), meals=['INPUT'])
    add('FAIL - health review needed', lambda b: b['profile'].update(health_flags=['pain']), ['SAFETY'], ['SAFETY'])
    def targets(b):
        b['profile']['nutrition_targets'] = {k: dict(min_kcal=0, max_kcal=5000, min_protein_g=100) for k in ['training','rest']}
    add('FAIL - user protein target', targets, meals=['NUTRITION_TARGETS'])
    def deload(b):
        for d in b['workout']['days']:
            for e in d['exercises']: e['sets'] = 2
    add('PASS - reduced training week', deload)
    return cases
