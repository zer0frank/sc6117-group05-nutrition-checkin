"""Guards for a public deployment (for example Streamlit Community Cloud).

Everything here is OFF unless PUBLIC_DEMO is truthy, so local runs, scripts and the test suite behave
as before. When it is ON the app fails closed:

* a shared passcode (APP_PASSCODE, at least 8 characters) must be entered before anything else runs;
* every model call is counted against a per-session and a per-day server-wide budget;
* each browser session gets its own temporary SQLite file, so visitors never see each other's data.

Limits: the per-session budget resets when a visitor reloads the page, so the server-wide daily cap
(plus a spending limit on the OpenAI project) is what actually protects the API key. Passcode attempts
are throttled per session only, so choose a long random passcode.
"""
import hmac
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import streamlit as st

# Keys that may come from .env, environment variables or Streamlit's secrets store.
SECRET_KEYS = ("OPENAI_API_KEY", "OPENAI_VISION_MODEL", "OPENAI_PLANNER_MODEL", "FDC_API_KEY", "OCR_BACKEND",
               "PUBLIC_DEMO", "APP_PASSCODE", "SESSION_LLM_CALLS", "GLOBAL_LLM_CALLS_PER_DAY")
MIN_PASSCODE = 8
MAX_FAILURES = 5
BASE_LOCK_SECONDS = 60
MAX_LOCK_SECONDS = 900
FAIL_DELAY = 1.0
DEFAULT_SESSION_CALLS = 25
DEFAULT_GLOBAL_CALLS = 300
TMP_ROOT = Path(tempfile.gettempdir()) / "nutrition-checkin-demo"
TMP_MAX_AGE = 6 * 3600
BANNER = ("Shared demo: do not enter personal information. Data is temporary, private to this browser session "
          "and cleared on reload or restart. 共享演示环境：请勿输入个人信息，数据仅限当前会话，刷新后会清除。")

_LOCK = threading.Lock()
_DAILY = {"day": None, "n": 0}
_PURGE = {"at": 0.0}


def streamlit_secret(name):
    """Read one key from Streamlit's secrets store; empty string when there is none."""
    try:
        value = st.secrets.get(name)
    except Exception:  # no secrets file, or running outside Streamlit
        return ""
    return str(value).strip() if value is not None and not hasattr(value, "keys") else ""


def _cfg(name, default=""):
    from vision import settings  # imported lazily: vision imports this module
    value = settings().get(name)
    return str(value).strip() if value and str(value).strip() else default


def _number(name, default):
    try:
        value = int(_cfg(name, str(default)))
    except ValueError:
        return default
    return value if value >= 0 else default


def enabled():
    return _cfg("PUBLIC_DEMO").lower() in {"1", "true", "yes", "on"}


def check_code(state, supplied, secret, now):
    """Pure passcode check with escalating lockout. `state` is a dict kept per visitor session."""
    if now < state.get("locked_until", 0):
        return False, f"Too many attempts. Try again in {int(state['locked_until'] - now) + 1} s."
    if secret and hmac.compare_digest(supplied.encode(), secret.encode()):
        state["failures"] = 0
        return True, ""
    state["failures"] = state.get("failures", 0) + 1
    if state["failures"] >= MAX_FAILURES:
        strikes = state["strikes"] = state.get("strikes", 0) + 1
        state["failures"] = 0
        wait = min(BASE_LOCK_SECONDS * 2 ** (strikes - 1), MAX_LOCK_SECONDS)
        state["locked_until"] = now + wait
        return False, f"Too many attempts. Locked for {wait} s."
    return False, "Incorrect passcode."


def gate():
    """Call once at the top of app.py, before any other widget. No-op unless PUBLIC_DEMO is on."""
    if not enabled():
        return
    secret = _cfg("APP_PASSCODE")
    if len(secret) < MIN_PASSCODE:
        st.error(f"This public demo is not configured: set APP_PASSCODE (at least {MIN_PASSCODE} characters) "
                 "in the app secrets.")
        st.stop()
    if not st.session_state.get("_authed"):
        st.title("Nutrition Check-in")
        st.caption("Private demo 私人演示 · Enter the passcode that came with the course submission.")
        with st.form("passcode_gate"):
            code = st.text_input("Passcode 口令", type="password", key="gate_code")
            submitted = st.form_submit_button("Enter 进入")
        if submitted:
            ok, message = check_code(st.session_state.setdefault("_gate", {}), code, secret, time.time())
            if ok:
                st.session_state["_authed"] = True
                st.rerun()
            st.error(message)
            time.sleep(FAIL_DELAY)
        st.stop()
    st.info(BANNER)


def _session_counter():
    from streamlit.runtime.scriptrunner import get_script_run_ctx
    if get_script_run_ctx(suppress_warning=True) is None:
        return None
    return st.session_state.setdefault("_llm", {"n": 0})


def spend():
    """Count one model call; raise ValueError (shown in the UI) when a budget is exhausted."""
    if not enabled():
        return
    session_cap = _number("SESSION_LLM_CALLS", DEFAULT_SESSION_CALLS)
    daily_cap = _number("GLOBAL_LLM_CALLS_PER_DAY", DEFAULT_GLOBAL_CALLS)
    counter = _session_counter()
    with _LOCK:
        today = datetime.now(timezone.utc).date().isoformat()
        if _DAILY["day"] != today:
            _DAILY.update(day=today, n=0)
        if _DAILY["n"] >= daily_cap:
            raise ValueError("The shared demo has reached its daily model-call limit. Try again tomorrow, "
                             "or run the app locally with your own key.")
        if counter is not None and counter["n"] >= session_cap:
            raise ValueError(f"This session has used its {session_cap} model calls.")
        _DAILY["n"] += 1
        if counter is not None:
            counter["n"] += 1


def _purge_old_files():
    now = time.time()
    if now - _PURGE["at"] < 600:
        return
    _PURGE["at"] = now
    for path in TMP_ROOT.glob("*.sqlite3*"):
        try:
            if now - path.stat().st_mtime > TMP_MAX_AGE:
                path.unlink()
        except OSError:
            pass


def db_path(default):
    """SQLite path: `default` normally, a private temporary file per browser session in public mode."""
    if not enabled():
        return default
    TMP_ROOT.mkdir(parents=True, exist_ok=True)
    _purge_old_files()
    from streamlit.runtime.scriptrunner import get_script_run_ctx
    sid = st.session_state.setdefault("_sid", uuid4().hex) if get_script_run_ctx(suppress_warning=True) else "no-session"
    return str(TMP_ROOT / f"{sid}.sqlite3")
