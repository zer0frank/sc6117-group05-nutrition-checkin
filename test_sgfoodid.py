import unittest
from unittest.mock import patch

import sgfoodid


class SgFoodIdChecks(unittest.TestCase):
    def test_hawker_dishes_found_per_100g_with_standard_serving(self):
        found, strong = sgfoodid.matches("roasted chicken rice")
        self.assertTrue(strong)
        name = next(k for k in found if k.startswith("Roasted chicken rice"))
        self.assertEqual(found[name], [178.0, 8.22, 23.3, 5.8])
        self.assertEqual(sgfoodid.standard_serving_g(name), 363.0)

    def test_ml_rows_and_incomplete_rows_are_never_returned(self):
        foods = sgfoodid.load()
        self.assertTrue(all(len(f["macros"]) == 4 and all(m >= 0 for m in f["macros"]) for f in foods))
        self.assertFalse(any(f["category"] == "Beverages" and "ml" in f["serving_text"] and f["serving_g"] is None
                             for f in foods))
        self.assertEqual(sgfoodid.matches("kopi")[0], {})

    def test_unknown_dish_is_not_strong_and_not_invented(self):
        found, strong = sgfoodid.matches("qwertyuiop zzzz")
        self.assertEqual(found, {})
        self.assertFalse(strong)

    def test_standard_serving_only_for_sg_labels(self):
        self.assertIsNone(sgfoodid.standard_serving_g("Rice, cooked (FDC 123)"))

    def test_lookup_prefers_local_and_skips_network_on_strong_match(self):
        import vision
        with patch("vision.usda_lookup", side_effect=AssertionError("network used")):
            self.assertIn("Laksa (SG FoodID, 1 bowl(s) = 604g)", vision.lookup("laksa"))

    def test_lookup_falls_back_to_usda_when_no_strong_match(self):
        import vision
        with patch("vision.usda_lookup", return_value={"Kopi test (FDC 1)": [1, 1, 1, 1]}) as remote:
            self.assertIn("Kopi test (FDC 1)", vision.lookup("kopi"))
            self.assertEqual(remote.call_count, 1)

    def test_lookup_returns_partial_local_when_usda_down(self):
        import vision
        with patch("vision.usda_lookup", side_effect=ValueError("USDA unavailable")):
            self.assertTrue(vision.lookup("economy rice fish"))
            with self.assertRaises(ValueError):
                vision.lookup("qwertyuiop zzzz")


if __name__ == "__main__":
    unittest.main()
