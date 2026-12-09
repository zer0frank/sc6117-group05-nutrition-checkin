import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from streamlit.testing.v1 import AppTest

from core import ROOT, SAMPLE, extract, portion_values, read_image, save, today


class NutritionChecks(unittest.TestCase):
    def setUp(self):
        db = ROOT / (".test-" + uuid4().hex + ".sqlite3")
        self.addCleanup(db.unlink, missing_ok=True)
        env = patch.dict(os.environ, NUTRITION_LOG_DB=str(db))
        env.start()
        self.addCleanup(env.stop)

    def test_photo_to_persistent_dashboard(self):
        ui = AppTest.from_file(str(ROOT / "app.py"), default_timeout=40).run()
        ui.button(key='more_Sample label').click().run()
        with patch("core.shutil.which", return_value=None), patch("vision.settings", return_value={}), \
             patch("vision.model_reply", return_value="Serving size 40 g\nCalories 150\nProtein 5 g\nTotal carbohydrate 27 g\nTotal fat 3 g") as ocr:
            next(b for b in ui.button if b.label == "Read label").click().run()
        self.assertTrue(ocr.call_args.args[0][1]["content"][0]["image_url"]["url"].startswith("data:image/jpeg;base64,"))
        self.assertFalse(ui.exception)
        self.assertEqual([w.value for w in ui.number_input[:5]], [40, 150, 5, 27, 3])
        self.assertTrue(next(b for b in ui.button if b.label == "Confirm and log meal").disabled)
        ui.number_input[-1].set_value(60.0).run()
        self.assertEqual(today(), [])
        next(b for b in ui.button if b.label == "Confirm and log meal").click().run()
        self.assertFalse(ui.exception)
        self.assertEqual([m.value for m in ui.metric], ["225", "7.5", "40.5", "4.5"])
        fresh = AppTest.from_file(str(ROOT / "app.py"), default_timeout=40).run()
        self.assertEqual(fresh.metric[0].value, "225")
        self.assertEqual(len(today()), 1)

    def test_local_ocr_reads_stdin_without_a_shell(self):
        import subprocess
        with patch("vision.settings", return_value={"OCR_BACKEND":"tesseract"}), \
             patch("core.shutil.which", return_value="tesseract"), \
             patch("core.subprocess.run", return_value=subprocess.CompletedProcess([], 0, b"Protein 5 g")) as run:
            image = SAMPLE.read_bytes()
            self.assertEqual(read_image(image), "Protein 5 g")
            self.assertEqual(run.call_args.args[0][:3], ["tesseract", "stdin", "stdout"])
            self.assertEqual(run.call_args.kwargs["input"], image)

    def test_local_only_ocr_never_calls_cloud(self):
        with patch("vision.settings", return_value={"OCR_BACKEND":"tesseract"}), \
             patch("core.shutil.which", return_value=None), patch("vision.transcribe_label") as cloud:
            with self.assertRaisesRegex(ValueError, "Install Tesseract"):
                read_image(SAMPLE.read_bytes())
            cloud.assert_not_called()

    def test_missing_protein_blocks_confirmation(self):
        ui = AppTest.from_file(str(ROOT / "app.py"), default_timeout=40).run()
        ui.button(key='more_Paste label text').click().run()
        ui.text_area[0].set_value("Per 100 g\nCalories 210\nFat 4 g\nCarbohydrates 39 g").run()
        next(b for b in ui.button if b.label == "Read label").click().run()
        ui.text_input[0].set_value("Cereal").run()
        ui.number_input[-1].set_value(50.0).run()
        self.assertTrue(next(b for b in ui.button if b.label == "Confirm and log meal").disabled)
        ui.number_input[2].set_value(6.0).run()
        next(b for b in ui.button if b.label == "Confirm and log meal").click().run()
        self.assertEqual(today()[0]["totals"], [105, 3, 19.5, 2])

    def test_zero_and_nonfinite_weights(self):
        for basis, eaten in [(0, 10), (10, 0), (40, -5), (40, float("nan"))]:
            with self.assertRaises(ValueError):
                portion_values(basis, [150, 5, 27, 3], eaten)

    def test_replay(self):
        for _ in range(2):
            save("same", "Oats", "test", 40, [150, 5, 27, 3], 60)
        self.assertEqual(len(today()), 1)

    def test_unreadable_photo(self):
        with self.assertRaises(ValueError):
            read_image(b"not an image")

    def test_ambiguous_columns(self):
        with self.assertRaises(ValueError):
            extract("Per 100 g | Per serving\nProtein 5 g 10 g")


if __name__ == "__main__":
    unittest.main()
