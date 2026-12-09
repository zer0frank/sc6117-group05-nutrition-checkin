import io
import json
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from streamlit.testing.v1 import AppTest

import vision
from core import ROOT, SAMPLE, today


class PhotoChecks(unittest.TestCase):
    def test_photo_review_and_log(self):
        path = ROOT / (".test-" + uuid4().hex + ".sqlite3")
        self.addCleanup(path.unlink, missing_ok=True)
        recognized = {"dish": "Rice bowl", "uncertainty": "Check the rice portion.",
                      "items": [{"food": "cooked rice", "grams": 150}]}
        ref = {"Rice, cooked (FDC test)": [130, 2.7, 28, 0.3]}
        with patch.dict(os.environ, NUTRITION_LOG_DB=str(path)), \
             patch("streamlit.file_uploader", return_value=io.BytesIO(SAMPLE.read_bytes())), \
             patch("vision.recognize", return_value=recognized) as identify, \
             patch("vision.lookup", return_value=ref):
            ui = AppTest.from_file(str(ROOT / "app.py"), default_timeout=40).run()
            self.assertFalse(ui.exception)
            self.assertEqual(ui.button(key="entry_meal").proto.type, "primary")
            self.assertEqual(next(w.value for w in ui.text_input if w.label=="Meal name"), "Rice bowl")
            self.assertEqual(today(), [])
            ui.number_input[0].set_value(100.0).run()
            next(w for w in ui.button if w.label=="Confirm and log meal").click().run()
            self.assertFalse(ui.exception)
            self.assertEqual(today()[0]["totals"], [130, 2.7, 28, 0.3])
            self.assertEqual(identify.call_count, 1)

    def test_language_switch_preserves_meal_review(self):
        path = ROOT / (".test-" + uuid4().hex + ".sqlite3")
        self.addCleanup(path.unlink, missing_ok=True)
        result = dict(dish="Chicken rice", dish_zh="鸡饭", uncertainty="Check portion.",
                      uncertainty_zh="请核对份量。", items=[dict(food="cooked chicken",
                      food_zh="熟鸡肉", grams=120)])
        with (patch.dict(os.environ, NUTRITION_LOG_DB=str(path)),
              patch("streamlit.file_uploader", return_value=io.BytesIO(SAMPLE.read_bytes())),
              patch("vision.recognize", return_value=result) as identify,
              patch("photo_ui.nutrition_matches", return_value=({"Chicken (FDC test)":[150,25,0,5]}, "2026-12-08"))):
            ui = AppTest.from_file(str(ROOT/"app.py")).run()
            ui.number_input[0].set_value(80.0).run()
            ui.toggle(key="capture_chinese").set_value(True).run()
            self.assertEqual(ui.number_input[0].value, 80.0)
            self.assertIn("鸡饭", [x.value for x in ui.text_input])
            self.assertIn("请核对份量。", [x.value for x in ui.caption])
            next(b for b in ui.button if b.label=="确认并记录餐食").click().run()
            self.assertEqual(today()[0]["totals"], [120,20,0,4])
            self.assertEqual(identify.call_count, 1)
            self.assertFalse(ui.exception)

    def test_vision_request_contains_pixels(self):
        answer = {"dish": "Rice", "uncertainty": "Estimate", "items": [{"food": "rice", "grams": 120}]}
        reply = {"choices": [{"message": {"content": json.dumps(answer)}}]}
        with patch.dict(os.environ, OPENAI_API_KEY="test"), patch("vision.fetch", return_value=reply) as send:
            self.assertEqual(vision.recognize(SAMPLE.read_bytes()), answer)
            body = json.loads(send.call_args.args[0].data)
            url = body["messages"][0]["content"][1]["image_url"]["url"]
            self.assertTrue(url.startswith("data:image/jpeg;base64,"))

    def test_no_key(self):
        with patch("vision.settings", return_value={}), self.assertRaisesRegex(ValueError, "OPENAI_API_KEY"):
            vision.recognize(b"photo")

    def test_invalid_photo(self):
        with self.assertRaises(ValueError):
            vision.photo_url(b"broken")
