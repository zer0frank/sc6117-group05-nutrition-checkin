import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from core import ROOT
from plan_ui import parse


class PlanUI(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = patch.dict(os.environ, NUTRITION_LOG_DB=str(Path(self.tmp.name)/'test.sqlite3'))
        env.start(); self.addCleanup(env.stop)
        self.ui = AppTest.from_file(str(ROOT/'app.py'), default_timeout=20).run()
        self.ui.radio(key='workspace').set_value('Plan checks').run()
        self.assertFalse(self.ui.exception)

    def test_accept_then_edit_revokes_and_blocks(self):
        ui = self.ui
        self.assertFalse(ui.button(key='accept_plan').disabled)
        ui.button(key='accept_plan').click().run()
        self.assertIn('Accepted for this session', ' '.join(e.value for e in ui.success))
        b = json.loads(ui.text_area(key='plan_json').value)
        b['profile']['equipment'] = []
        ui.text_area(key='plan_json').set_value(json.dumps(b)).run()
        self.assertFalse(ui.exception)
        self.assertTrue(ui.button(key='accept_plan').disabled)
        self.assertNotIn('accepted_plan', ui.session_state)
        self.assertTrue(any('EQUIPMENT' in e.label for e in ui.expander))
        b['profile']['equipment'] = ['dumbbell']
        ui.text_area(key='plan_json').set_value(json.dumps(b)).run()
        self.assertFalse(ui.button(key='accept_plan').disabled)
        self.assertNotIn('accepted_plan', ui.session_state)

    def test_every_demo_case_matches_button_gate(self):
        ui = self.ui
        options = list(ui.selectbox(key='plan_case').options)
        for name in options:
            with self.subTest(name=name):
                ui.selectbox(key='plan_case').set_value(name).run()
                self.assertFalse(ui.exception)
                self.assertEqual(ui.button(key='accept_plan').disabled, name.startswith('FAIL'))

    def test_bad_json_and_missing_data_clear_acceptance(self):
        ui = self.ui
        ui.button(key='accept_plan').click().run()
        for raw in ('{', 'null', '{}', '{"profile": NaN}'):
            ui.text_area(key='plan_json').set_value(raw).run()
            self.assertFalse(ui.exception)
            self.assertTrue(ui.button(key='accept_plan').disabled)
            self.assertNotIn('accepted_plan', ui.session_state)

    def test_original_navigation_remains_available(self):
        self.ui.radio(key='workspace').set_value('Meal log').run()
        self.assertFalse(self.ui.exception)
        self.assertEqual(self.ui.button(key="entry_meal").proto.type, "primary")
        self.ui.button(key='more_Paste label text').click().run()
        self.assertTrue(self.ui.text_area)

    def test_duplicate_json_fields_rejected(self):
        with self.assertRaisesRegex(ValueError,'Duplicate'):
            parse('{"profile": {}, "profile": {}}')

    def test_navigation_preserves_selected_scenario_and_edited_draft(self):
        ui = self.ui
        name = 'FAIL - weekly food budget'
        ui.selectbox(key='plan_case').set_value(name).run()
        bundle = json.loads(ui.text_area(key='plan_json').value)
        bundle['profile']['weekly_budget_sgd'] = 12.34
        edited = json.dumps(bundle)
        ui.text_area(key='plan_json').set_value(edited).run()
        for destination in ('Meal log', 'Weekly planner'):
            ui.radio(key='workspace').set_value(destination).run()
            ui.radio(key='workspace').set_value('Plan checks').run()
            self.assertFalse(ui.exception)
            self.assertEqual(ui.selectbox(key='plan_case').value, name)
            self.assertEqual(ui.text_area(key='plan_json').value, edited)
            self.assertTrue(ui.button(key='accept_plan').disabled)

    def test_empty_draft_is_explained_and_can_be_restored(self):
        ui = self.ui
        ui.button(key='accept_plan').click().run()
        ui.text_area(key='plan_json').set_value(' ').run()
        self.assertNotIn('accepted_plan', ui.session_state)
        self.assertTrue(ui.button(key='accept_plan').disabled)
        self.assertTrue(any('No plan to check' in w.value for w in ui.warning))
        self.assertFalse(ui.error)
        ui.radio(key='workspace').set_value('Meal log').run()
        ui.radio(key='workspace').set_value('Plan checks').run()
        self.assertEqual(ui.text_area(key='plan_json').value, ' ')
        ui.button(key='restore_check_example').click().run()
        self.assertFalse(ui.exception)
        self.assertTrue(json.loads(ui.text_area(key='plan_json').value)['profile'])
        self.assertFalse(ui.button(key='accept_plan').disabled)


if __name__ == '__main__': unittest.main()
