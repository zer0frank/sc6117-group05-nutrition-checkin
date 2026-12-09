import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from core import ROOT, save
from demo_data import base_bundle
from journal import accept, day_plan, load_plan, record_session, reschedule, session


class ReleaseChecks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ,NUTRITION_LOG_DB=str(Path(tmp.name)/"journal.db"))
        env.start()
        self.addCleanup(env.stop)

    def test_plan_reload_and_stale_revision(self):
        day = date(2026,12,7)
        bundle = base_bundle()
        accept(day,bundle,0)
        self.assertEqual(load_plan(day),(1,bundle))
        with self.assertRaises(ValueError):
            accept(day,bundle,0)

    def test_missed_swap_preserves_food_and_actual_session(self):
        day = date(2026,12,7)
        later = date(2026,12,8)
        bundle = base_bundle()
        bundle["profile"]["nutrition_targets"] = {k:dict(min_kcal=0,max_kcal=10000,min_protein_g=0) for k in ("training","rest")}
        bundle["profile"]["available_days"].append("Tue")
        accept(day,bundle,0)
        with patch("journal.local_day",return_value=day):
            record_session(day,"Missed",[])
            revised = reschedule(bundle,day,later)
            accept(day,revised,1)
        self.assertEqual(session(day),("Missed",[]))
        self.assertTrue(day_plan(revised,later)[0])
        self.assertFalse(day_plan(revised,day)[0])
        self.assertEqual(day_plan(revised,later)[2],day_plan(bundle,day)[2])
        self.assertEqual(load_plan(day)[0],2)

    def test_repeat_and_week_view(self):
        save("first","Oats","label",40,[150,5,27,3],40)
        ui = AppTest.from_file(str(ROOT/"app.py")).run()
        ui.button(key='more_Usual meals').click().run()
        ui.number_input[0].set_value(60.0).run()
        next(b for b in ui.button if b.label == "Log this portion").click().run()
        self.assertEqual(ui.metric[0].value,"375")
        ui.radio(key="workspace").set_value("Diary").run()
        self.assertFalse(ui.exception)
        self.assertEqual(len(ui.dataframe[0].value),7)

    def test_chinese_navigation_and_coach(self):
        ui = AppTest.from_file(str(ROOT/"app.py")).run()
        ui.toggle(key="capture_chinese").set_value(True).run()
        ui.radio(key="workspace").set_value("Diary").run()
        self.assertEqual(ui.title[-1].value, "饮食日记")
        self.assertIn("蛋白质（g）", ui.dataframe[0].value.columns)
        ui.radio(key="workspace").set_value("Training").run()
        self.assertIn("杠铃深蹲", ui.multiselect[0].options)
        ui.multiselect[0].set_value(["barbell_squat"]).run()
        self.assertIn("部分完成", ui.radio[-1].options)
        ui.radio(key="workspace").set_value("Weekly planner").run()
        self.assertIn("维持体重", ui.selectbox(key="weekly_goal").options)
        ui.radio(key="workspace").set_value("Plan checks").run()
        self.assertEqual(ui.title[-1].value, "训练与餐食计划检查")
        ui.button(key="daily_coach").click().run()
        self.assertEqual(ui.text_input[-1].label, "想了解今天的饮食或训练？")
        ui.toggle(key="capture_chinese").set_value(False).run()
        self.assertEqual(ui.title[-1].value, "Workout & meal plan checks")
        self.assertFalse(ui.exception)

    def test_training_date_survives_planner_and_checks(self):
        mon, tue = date(2026,12,7), date(2026,12,8)
        accept(mon, base_bundle(), 0)
        with patch("journal_ui.local_day", return_value=tue):
            ui = AppTest.from_file(str(ROOT/"app.py")).run()
            ui.radio(key="workspace").set_value("Training").run()
            self.assertIn("Scheduled rest day", [x.value for x in ui.markdown])
            for page in ("Weekly planner", "Plan checks"):
                ui.date_input(key="training_date_input").set_value(mon).run()
                ui.radio(key="workspace").set_value(page).run()
                ui.radio(key="workspace").set_value("Training").run()
                self.assertEqual(ui.date_input(key="training_date_input").value, mon)
                self.assertTrue(ui.number_input)
                ui.date_input(key="training_date_input").set_value(tue).run()
                self.assertFalse(ui.number_input)
                self.assertIn("Scheduled rest day", [x.value for x in ui.markdown])
                self.assertFalse(ui.exception)

    def test_entry_type_after_diary_round_trip(self):
        ui = AppTest.from_file(str(ROOT/"app.py")).run()
        ui.toggle(key="capture_chinese").set_value(True).run()
        for active, other, uploader in (("entry_label", "entry_meal", "label_upload"),
                                       ("entry_meal", "entry_label", "meal_upload")):
            ui.button(key=active).click().run()
            ui.radio(key="workspace").set_value("Diary").run()
            ui.radio(key="workspace").set_value("Meal log").run()
            self.assertEqual(ui.button(key=active).proto.type, "primary")
            self.assertEqual(ui.button(key=other).proto.type, "secondary")
            self.assertEqual(ui.get("file_uploader")[0].proto.id.split("-")[-1], uploader)
            self.assertFalse(ui.exception)
