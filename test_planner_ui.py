import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from core import ROOT
from planner import demo_history


class WeeklyPlannerUI(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        env=patch.dict(os.environ,NUTRITION_LOG_DB=str(Path(self.tmp.name)/'log.sqlite3'))
        env.start(); self.addCleanup(env.stop)
        model = patch("vision.model_reply", return_value=json.dumps(demo_history()))
        self.model = model.start()
        self.addCleanup(model.stop)
        self.ui=AppTest.from_file(str(ROOT/'app.py'),default_timeout=40).run()
        self.ui.radio(key='workspace').set_value('Weekly planner').run()
        self.assertFalse(self.ui.exception)
        self.ui.button(key='weekly_generate').click().run()
        self.assertFalse(self.ui.exception)

    def test_generation_uses_agent_workout(self):
        self.assertEqual(self.model.call_count, 1)
        messages, setting, response_format = self.model.call_args.args
        self.assertEqual(setting, "OPENAI_PLANNER_MODEL")
        self.assertIn("completed_history", json.loads(messages[1]["content"]))
        self.assertTrue(response_format["json_schema"]["strict"])
        workout = demo_history()
        workout["days"][0]["exercises"][0]["reps"] = 7
        self.model.return_value = json.dumps(workout)
        self.ui.button(key="weekly_generate").click().run()
        self.assertEqual(self.ui.session_state["weekly_candidate"]["workout"]["days"][0]["exercises"][0]["reps"], 7)

    def test_invalid_agent_output_cannot_be_accepted(self):
        self.model.return_value = '{"days":[]}'
        self.ui.button(key="weekly_generate").click().run()
        self.assertTrue(self.ui.error)
        self.assertNotIn("weekly_candidate", self.ui.session_state)

    def test_generate_accept_then_profile_edit_revokes(self):
        ui=self.ui
        self.assertFalse(ui.button(key='weekly_accept').disabled)
        ui.button(key='weekly_accept').click().run()
        self.assertIn('weekly_accepted',ui.session_state)
        ui.number_input(key='weekly_budget').set_value(5.0).run()
        self.assertNotIn('weekly_accepted',ui.session_state)
        self.assertTrue(ui.button(key='weekly_accept').disabled)
        ui.button(key='weekly_generate').click().run()
        self.assertTrue(ui.button(key='weekly_accept').disabled)
        self.assertFalse(ui.exception)

    def test_training_edit_blocks_and_survives_day_switch(self):
        ui=self.ui
        ui.button(key='weekly_accept').click().run()
        key='edit_1_Mon_goblet_squat_weight_kg'
        ui.number_input(key=key).set_value(40.0).run()
        self.assertTrue(ui.button(key='weekly_accept').disabled)
        self.assertNotIn('weekly_accepted',ui.session_state)
        ui.radio(key='weekly_selected_day').set_value('Tue').run()
        ui.radio(key='weekly_selected_day').set_value('Mon').run()
        self.assertEqual(ui.number_input(key=key).value,40.0)
        self.assertTrue(ui.button(key='weekly_accept').disabled)
        ui.number_input(key=key).set_value(10.0).run()
        self.assertFalse(ui.button(key='weekly_accept').disabled)

    def test_allergen_swap_blocks_and_survives_navigation(self):
        ui=self.ui
        ui.radio(key='weekly_panel').set_value('Meal plan').run()
        key='meal_1_Mon_0_recipe'
        original=ui.selectbox(key=key).value
        ui.selectbox(key=key).set_value('Oats & peanut bowl').run()
        self.assertTrue(ui.button(key='weekly_accept').disabled)
        ui.radio(key='weekly_panel').set_value('Constraint checks').run()
        self.assertTrue(any('ALLERGENS' in e.label and 'FAIL' in e.label for e in ui.expander))
        ui.radio(key='weekly_panel').set_value('Meal plan').run()
        ui.radio(key='weekly_selected_day').set_value('Wed').run()
        ui.radio(key='weekly_selected_day').set_value('Mon').run()
        self.assertEqual(ui.selectbox(key=key).value,'Oats & peanut bowl')
        ui.selectbox(key=key).set_value(original).run()
        self.assertFalse(ui.button(key='weekly_accept').disabled)

    def test_no_history_is_never_fabricated(self):
        ui=self.ui
        ui.radio(key='weekly_history_mode').set_value('No training history yet').run()
        ui.button(key='weekly_generate').click().run()
        self.assertTrue(ui.button(key='weekly_accept').disabled)
        self.assertIsNone(ui.session_state['weekly_candidate']['previous_workout'])


if __name__=='__main__': unittest.main()
