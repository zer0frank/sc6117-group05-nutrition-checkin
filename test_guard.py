import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

import guard
from core import ROOT

PUBLIC = {"PUBLIC_DEMO": "1", "APP_PASSCODE": "correct-horse-battery"}


def spend_script():
    import streamlit as st

    import guard

    used = 0
    try:
        for _ in range(5):
            guard.spend()
            used += 1
    except ValueError as err:
        st.session_state["error"] = str(err)
    st.session_state["used"] = used


def save_script():
    import streamlit as st

    import core

    if st.session_state.get("write"):
        core.save("t-" + st.session_state["write"], "Oats", "label", 40, [150, 5, 27, 3], 40)
    st.session_state["rows"] = len(core.today())
    st.session_state["db"] = core.connect().execute("PRAGMA database_list").fetchone()[2]


class GuardTestCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for target, value in (("guard.TMP_ROOT", Path(tmp.name) / "demo"), ("guard.FAIL_DELAY", 0)):
            started = patch(target, value)
            started.start()
            self.addCleanup(started.stop)
        guard._DAILY.update(day=None, n=0)
        guard._PURGE["at"] = 0.0
        self.tmp = Path(tmp.name)

    def env(self, **extra):
        started = patch.dict(os.environ, {**PUBLIC, **extra})
        started.start()
        self.addCleanup(started.stop)


class LocalModeUnchanged(GuardTestCase):
    def test_everything_is_off_without_public_demo(self):
        with patch.dict(os.environ, {"PUBLIC_DEMO": "", "NUTRITION_LOG_DB": ""}):
            self.assertFalse(guard.enabled())
            for _ in range(1000):
                guard.spend()
            self.assertEqual(guard.db_path("local.sqlite3"), "local.sqlite3")


class PasscodeCheck(GuardTestCase):
    def test_correct_wrong_and_lockout_escalation(self):
        state = {}
        self.assertEqual(guard.check_code(state, "nope", "correct-horse-battery", 0), (False, "Incorrect passcode."))
        for _ in range(guard.MAX_FAILURES - 2):
            guard.check_code(state, "nope", "correct-horse-battery", 0)
        ok, message = guard.check_code(state, "nope", "correct-horse-battery", 0)
        self.assertFalse(ok)
        self.assertIn("Locked for 60 s", message)
        # Even the right passcode is refused while locked, and works after the lock ends.
        self.assertFalse(guard.check_code(state, "correct-horse-battery", "correct-horse-battery", 30)[0])
        self.assertTrue(guard.check_code(state, "correct-horse-battery", "correct-horse-battery", 61)[0])
        # A second lockout is longer.
        for _ in range(guard.MAX_FAILURES):
            result = guard.check_code(state, "nope", "correct-horse-battery", 100)
        self.assertIn("Locked for 120 s", result[1])

    def test_empty_secret_never_matches(self):
        self.assertFalse(guard.check_code({}, "", "", 0)[0])


class GateInApp(GuardTestCase):
    def open_app(self):
        return AppTest.from_file(str(ROOT / "app.py")).run()

    def test_fails_closed_without_or_with_short_passcode(self):
        for passcode in ("", "short"):
            self.env(APP_PASSCODE=passcode)
            ui = self.open_app()
            self.assertIn("not configured", ui.error[0].value)
            self.assertFalse(ui.get("radio"))

    def test_wrong_then_right_passcode(self):
        self.env()
        ui = self.open_app()
        self.assertFalse(ui.get("radio"))  # nothing but the gate is rendered
        ui.text_input(key="gate_code").set_value("wrong-passcode").run()
        ui.button[0].click().run()
        self.assertEqual(ui.error[0].value, "Incorrect passcode.")
        self.assertFalse(ui.get("radio"))
        ui.text_input(key="gate_code").set_value("correct-horse-battery").run()
        ui.button[0].click().run()
        self.assertFalse(ui.exception)
        self.assertEqual(ui.radio(key="workspace").value, "Meal log")
        self.assertIn("Shared demo", ui.info[0].value)


class Budgets(GuardTestCase):
    def test_session_budget_is_per_session(self):
        self.env(SESSION_LLM_CALLS="3")
        for _ in range(2):  # a second visitor gets their own allowance
            ui = AppTest.from_function(spend_script).run()
            self.assertEqual(ui.session_state["used"], 3)
            self.assertIn("3 model calls", ui.session_state["error"])

    def test_daily_budget_is_shared_by_all_sessions(self):
        self.env(GLOBAL_LLM_CALLS_PER_DAY="4")
        first = AppTest.from_function(spend_script).run()
        second = AppTest.from_function(spend_script).run()
        self.assertEqual(first.session_state["used"] + second.session_state["used"], 4)
        self.assertIn("daily model-call limit", second.session_state["error"])

    def test_invalid_limits_fall_back_to_defaults(self):
        self.env(SESSION_LLM_CALLS="lots", GLOBAL_LLM_CALLS_PER_DAY="-5")
        self.assertEqual(guard._number("SESSION_LLM_CALLS", guard.DEFAULT_SESSION_CALLS), guard.DEFAULT_SESSION_CALLS)
        self.assertEqual(guard._number("GLOBAL_LLM_CALLS_PER_DAY", 7), 7)

    def test_model_reply_is_counted_and_blocked_before_any_request(self):
        import vision
        self.env(OPENAI_API_KEY="test-key", GLOBAL_LLM_CALLS_PER_DAY="1")
        reply = {"choices": [{"message": {"content": "ok"}}]}
        with patch("vision.fetch", return_value=reply) as fetch:
            self.assertEqual(vision.model_reply([], "OPENAI_VISION_MODEL"), "ok")
            with self.assertRaisesRegex(ValueError, "daily model-call limit"):
                vision.model_reply([], "OPENAI_VISION_MODEL")
            self.assertEqual(fetch.call_count, 1)


class SecretsStore(GuardTestCase):
    def test_streamlit_secrets_fill_missing_settings_but_environment_wins(self):
        import vision
        secrets = {"OPENAI_API_KEY": "from-secrets", "APP_PASSCODE": "from-secrets", "nested": {"a": "b"}}
        with patch.dict(os.environ, {"OPENAI_API_KEY": "", "APP_PASSCODE": "from-env"}), \
                patch.object(guard.st, "secrets", secrets):
            config = vision.settings()
            self.assertEqual(config["OPENAI_API_KEY"], "from-secrets")
            self.assertEqual(config["APP_PASSCODE"], "from-env")
            self.assertEqual(guard.streamlit_secret("nested"), "")  # tables are never treated as values


class Isolation(GuardTestCase):
    def test_each_session_has_its_own_database(self):
        self.env()
        a = AppTest.from_function(save_script).run()
        b = AppTest.from_function(save_script).run()
        self.assertNotEqual(a.session_state["db"], b.session_state["db"])
        self.assertTrue(a.session_state["db"].startswith(str(guard.TMP_ROOT)))
        a.session_state["write"] = "1"
        a.run()
        b.run()
        self.assertEqual((a.session_state["rows"], b.session_state["rows"]), (1, 0))
        self.assertFalse((ROOT / "meals.sqlite3").exists())

    def test_old_temporary_files_are_purged(self):
        self.env()
        guard.TMP_ROOT.mkdir(parents=True)
        old, fresh = guard.TMP_ROOT / "old.sqlite3", guard.TMP_ROOT / "fresh.sqlite3"
        old.write_text("x")
        fresh.write_text("x")
        os.utime(old, (1, 1))
        guard.db_path("unused")
        self.assertFalse(old.exists())
        self.assertTrue(fresh.exists())


if __name__ == "__main__":
    unittest.main()
