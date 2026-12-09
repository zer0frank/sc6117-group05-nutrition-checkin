import unittest
from copy import deepcopy

from demo_data import base_bundle
from planner import demo_history, generate_week


def profile():
    p=base_bundle()['profile']
    p.update(daily_budget_sgd=15,weekly_budget_sgd=100,nutrition_targets={
        'training':dict(min_kcal=1890,max_kcal=2310,min_protein_g=80),
        'rest':dict(min_kcal=1620,max_kcal=1980,min_protein_g=70)})
    return p


class WeeklyPlanning(unittest.TestCase):
    def test_default_week_is_linked_and_passes(self):
        bundle,result=generate_week(profile(),demo_history())
        self.assertTrue(result['valid'],result)
        self.assertEqual(sum(bool(d['exercises']) for d in bundle['workout']['days']),3)
        totals=result['meals']['daily_totals']
        self.assertAlmostEqual(totals[0]['kcal'],2100,places=2)
        self.assertAlmostEqual(totals[1]['kcal'],1800,places=2)
        self.assertTrue(all(len(d['meals'])==3 for d in bundle['meals']['days']))

    def test_schedule_respects_equipment_availability_and_rest(self):
        p=profile(); p.update(equipment=['bodyweight'],available_days=['Tue','Wed','Thu','Fri'],max_training_days=3)
        bundle,result=generate_week(p,demo_history())
        self.assertTrue(result['valid'],result)
        for day in bundle['workout']['days']:
            if day['exercises']:
                self.assertIn(day['day'],p['available_days'])
                self.assertTrue(all(e['id']=='push_up' for e in day['exercises']))

    def test_generator_filters_allergens_and_preferences(self):
        p=profile(); p.update(allergens=['soy','peanut','milk'],dietary_preferences=['vegan'])
        bundle,result=generate_week(p,demo_history())
        self.assertTrue(result['valid'],result)
        ids={i['id'] for d in bundle['meals']['days'] for m in d['meals'] for i in m['ingredients']}
        self.assertFalse(ids & {'tofu','peanut','milk','chicken','egg','salmon','oats'})

    def test_infeasible_budget_not_silently_relaxed(self):
        p=profile(); p.update(daily_budget_sgd=1,weekly_budget_sgd=7)
        bundle,result=generate_week(p,demo_history())
        self.assertFalse(result['valid'])
        self.assertEqual(bundle['profile']['weekly_budget_sgd'],7)
        self.assertTrue(any(c['code']=='BUDGET' and c['status']=='FAIL' for c in result['meals']['checks']))

    def test_unknown_history_and_requested_load_jump_block(self):
        _,r=generate_week(profile(),None)
        self.assertFalse(r['valid'])
        _,r=generate_week(profile(),demo_history(),50)
        self.assertFalse(r['valid'])
        self.assertTrue(any(c['code']=='PROGRESSION' and c['status']=='FAIL' for c in r['workout']['checks']))

    def test_no_compatible_recipes_or_health_flags_block(self):
        p=profile(); p['dietary_preferences']=['halal']
        bundle,r=generate_week(p,demo_history())
        self.assertFalse(r['valid'])
        self.assertTrue(all(not d['meals'] for d in bundle['meals']['days']))
        p=profile(); p['health_flags']=['pain']
        _,r=generate_week(p,demo_history())
        self.assertFalse(r['valid'])

    def test_generator_does_not_modify_inputs(self):
        p,h=profile(),demo_history()
        before=deepcopy((p,h))
        generate_week(p,h)
        self.assertEqual((p,h),before)


if __name__=='__main__': unittest.main()
