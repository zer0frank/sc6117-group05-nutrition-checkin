import unittest
from copy import deepcopy

from constraints import validate_bundle
from demo_data import base_bundle, catalog
from evaluate import evaluate


class ConstraintChecks(unittest.TestCase):
    def setUp(self):
        self.b = base_bundle()
        self.foods = catalog()

    def result(self):
        return validate_bundle(self.b, self.foods)

    def failed(self, kind, rule):
        r = self.result()
        self.assertFalse(r['valid'])
        self.assertIn(rule, [c['code'] for c in r[kind]['checks'] if c['status'] == 'FAIL'])

    def test_all_labeled_scenarios(self):
        for r in evaluate():
            with self.subTest(case=r['name']): self.assertTrue(r['matched'], r)

    def test_exact_budget_boundary_and_fractional_servings(self):
        self.b['profile'].update(daily_budget_sgd=8.7, weekly_budget_sgd=60.9)
        r = self.result()
        self.assertTrue(r['valid'])
        self.assertAlmostEqual(r['meals']['daily_totals'][0]['cost'], 8.7)
        self.assertAlmostEqual(r['meals']['grocery']['rice'], 31.5)
        self.b['profile']['weekly_budget_sgd'] = 60.89
        self.failed('meals', 'BUDGET')

    def test_exact_volume_boundary(self):
        for d in self.b['workout']['days']:
            for e in d['exercises']: e['reps'] = 12
        self.assertTrue(self.result()['valid'])
        self.b['workout']['days'][0]['exercises'][0]['reps'] = 13
        self.failed('workout','PROGRESSION')

    def test_peak_weight_boundary(self):
        self.b['workout']['days'][0]['exercises'][0]['weight_kg'] = 11
        self.assertTrue(self.result()['valid'])
        self.b['workout']['days'][0]['exercises'][0]['weight_kg'] = 11.01
        self.failed('workout','PROGRESSION')

    def test_zero_baseline_and_new_movement(self):
        for d in self.b['previous_workout']['days']:
            for e in d['exercises']: e['weight_kg'] = 0
        self.failed('workout','PROGRESSION')
        self.b = base_bundle()
        self.b['workout']['days'][0]['exercises'][0]['id'] = 'dumbbell_row'
        self.failed('workout','PROGRESSION')

    def test_per_exercise_jump_even_when_week_total_is_unchanged(self):
        for plan in ('workout','previous_workout'):
            for day in self.b[plan]['days']:
                if day['exercises']:
                    second = deepcopy(day['exercises'][0]); second['id'] = 'dumbbell_row'
                    day['exercises'].append(second)
        for d in self.b['workout']['days']:
            if d['exercises']:
                d['exercises'][0]['sets'] = 5
                d['exercises'][1]['sets'] = 1
        self.failed('workout','PROGRESSION')

    def test_cross_week_rest(self):
        self.b['previous_workout']['days'][5]['exercises'] = deepcopy(self.b['workout']['days'][0]['exercises'])
        self.b['previous_workout']['days'][6]['exercises'] = deepcopy(self.b['workout']['days'][0]['exercises'])
        self.failed('workout','REST_DAYS')

    def test_concentrated_sessions_and_aggregate_numeric_overflow(self):
        self.b['workout']['days'][0]['exercises'][0]['sets'] = 9
        self.b['workout']['days'][2]['exercises'] = []
        self.b['workout']['days'][4]['exercises'] = []
        self.failed('workout','PROGRESSION')
        self.b = base_bundle()
        self.b['workout']['days'][0]['exercises'][0].update(sets=10**300, reps=10**300)
        self.failed('workout','PROGRESSION')

    def test_repeating_sunday_monday_streak(self):
        for d in self.b['workout']['days']: d['exercises'] = []
        sample = deepcopy(self.b['previous_workout']['days'][0]['exercises'])
        for i in (0,5,6): self.b['workout']['days'][i]['exercises'] = deepcopy(sample)
        self.b['profile']['available_days'] = ['Mon','Sat','Sun']
        self.failed('workout','REST_DAYS')

    def test_equipment_cannot_be_hidden_by_empty_metadata(self):
        self.b['workout']['days'][0]['exercises'][0]['equipment'] = []
        self.failed('workout','INPUT')

    def test_duplicate_days_and_empty_meals(self):
        self.b['workout']['days'][6]['day'] = 'Mon'
        self.failed('workout','INPUT')
        self.b = base_bundle()
        self.b['meals']['days'][2]['meals'] = []
        self.failed('meals','INPUT')

    def test_malformed_numbers_fail_closed(self):
        for value in (None, True, -1, float('nan'), float('inf'), '3', 1.2, 10**400):
            with self.subTest(value=str(value)[:30]):
                self.b = base_bundle()
                self.b['workout']['days'][0]['exercises'][0]['sets'] = value
                self.failed('workout','INPUT')
        for value in (None, True, -1, 0, float('inf'), '2'):
            self.b = base_bundle()
            self.b['meals']['days'][0]['meals'][0]['ingredients'][0]['servings'] = value
            self.failed('meals','INPUT')

    def test_allergen_aliases_case_and_cross_contact(self):
        self.b['profile']['allergens'] = ['  DAIRY ']
        self.b['meals']['days'][0]['meals'][0]['ingredients'].append({'id':'milk','servings':1})
        self.failed('meals','ALLERGENS')
        self.b = base_bundle()
        self.b['meals']['days'][0]['meals'][0]['ingredients'].append({'id':'oats','servings':1})
        self.failed('meals','ALLERGENS')

    def test_unknown_constraints_and_absent_metadata(self):
        for field, value in [('allergens',['kiwi']),('dietary_preferences',['low_sodium']),('daily_budget_sgd',None)]:
            self.b = base_bundle()
            self.b['profile'][field] = value
            self.failed('meals','INPUT')
        self.b = base_bundle()
        self.b['profile']['sodium_limit'] = 10
        self.failed('meals','INPUT')
        self.b = base_bundle()
        del self.foods['rice']['may_contain']
        self.failed('meals','INPUT')

    def test_diet_constraints_use_catalog_not_plan_claims(self):
        for diet, ingredient in [('gluten_free','bread'),('dairy_free','milk'),('vegetarian','chicken'),('pescatarian','chicken'),('halal','rice')]:
            with self.subTest(diet=diet):
                self.b = base_bundle()
                self.b['profile']['dietary_preferences'] = [diet]
                self.b['meals']['days'][0]['meals'][0]['ingredients'].append({'id':ingredient,'servings':1,'diet_tags':[diet],'allergens':[]})
                self.failed('meals','DIET')

    def test_training_and_rest_targets_are_linked(self):
        self.b['profile']['nutrition_targets'] = {'training':dict(min_kcal=1600,max_kcal=1800,min_protein_g=70),
                                                'rest':dict(min_kcal=0,max_kcal=1700,min_protein_g=0)}
        self.assertTrue(self.result()['valid'])
        self.b['profile']['nutrition_targets']['training']['min_protein_g'] = 100
        self.failed('meals','NUTRITION_TARGETS')
        failed = next(c for c in self.result()['meals']['checks'] if c['code']=='NUTRITION_TARGETS')
        self.assertEqual(len(failed['details']), 3)
        self.assertTrue(all('(training)' in d for d in failed['details']))

    def test_partial_and_nonobject_inputs_do_not_pass(self):
        for bundle in (None, [], '', {}, {'profile':None}, {'profile':[]}):
            with self.subTest(bundle=bundle): self.assertFalse(validate_bundle(bundle,self.foods)['valid'])

    def test_no_input_mutation_or_model_status_trust(self):
        before = deepcopy(self.b)
        self.assertTrue(self.result()['valid'])
        self.assertEqual(before, self.b)
        self.b['valid'] = True
        self.b['profile']['equipment'] = []
        self.failed('workout','EQUIPMENT')


if __name__ == '__main__': unittest.main()
