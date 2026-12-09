# Deploying to Streamlit Community Cloud

The app has no user accounts and uses one server-side OpenAI key, so a public URL is unsafe by default:
anyone with the link could spend the key's budget and would share one diary database. `guard.py` closes
those gaps. It does nothing unless `PUBLIC_DEMO` is set, so local runs are unchanged.

## What the guards do

| Guard | Behaviour |
|---|---|
| Passcode gate | With `PUBLIC_DEMO=1` nothing renders until `APP_PASSCODE` (8+ characters) is entered. If the passcode is missing or too short the app refuses to start (fails closed). Five wrong attempts lock the session for 60 s, doubling after each lockout up to 15 min. |
| Model-call budgets | Every OpenAI call goes through `vision.model_reply`, which counts it against `SESSION_LLM_CALLS` (default 25 per browser session) and `GLOBAL_LLM_CALLS_PER_DAY` (default 300 per server process per UTC day). When a budget is used up the UI shows an error and no request is sent. |
| Data isolation | Each browser session writes to its own temporary SQLite file, never the shared `meals.sqlite3`. Files older than 6 hours are deleted. A banner tells visitors not to enter personal information. |

## Limits you should know about

- The per-session budget resets when a visitor reloads the page, and passcode throttling is per session. The daily cap and a spending limit on the OpenAI project are what protect the key. Use a long random passcode.
- The daily counter lives in server memory, so it resets when the app restarts or wakes from sleep.
- Data is temporary by design: reloading the page starts a new, empty session. This is a demo environment, not a place to keep a real diary.
- Nothing here replaces the platform's own access control. Community Cloud can also restrict who may open an app (Share settings), but only one app per workspace can be private.

## Before you deploy

1. In the OpenAI dashboard create a **separate project and API key for this demo** and set a monthly spending limit on that project. Never reuse your main key. Revoke the key after grading.
2. Make sure no secret is in the repository or its history, for example `git log -p | grep -iE "sk-[A-Za-z0-9_-]{20,}"`. If one ever was, revoke it.
3. Push the repository to GitHub (public). `.env`, `.streamlit/secrets.toml` and `*.sqlite3` are git-ignored.

## Deploy

1. Sign in at https://share.streamlit.io with the GitHub account that owns the repository.
2. **Create app**, choose the repository, branch `main` and main file `app.py`.
3. Open **Advanced settings**, pick **Python 3.12** (3.10 to 3.13 work; do not pick 3.14, whose pyarrow build is missing for the pinned Streamlit) and paste the secrets from [`.streamlit/secrets.toml.example`](../.streamlit/secrets.toml.example) with real values.
4. Deploy. If the build does not install the locked dependencies, run `uv export --no-dev --no-hashes -o requirements.txt`, commit the file and redeploy.
5. Share the passcode with the instructor and teammates separately (for example in the submission notes). Do not put it in the repository, slides or README.

## Verify (use a private browser window)

- The page shows only the passcode form. A wrong passcode is rejected.
- After the right passcode the banner appears and the app works. Log a meal, reload the page: the diary is empty again.
- Use two different browsers: a meal logged in one is not visible in the other.
- Trigger more model calls than `SESSION_LLM_CALLS` (set it to 2 temporarily): the app reports the limit and sends nothing further.

## Operating notes

- Community Cloud puts apps to sleep after a period without visitors and offers no always-on option. Open the app yourself shortly before a live demo and wake it if needed.
- Keep the local run (`uv sync --locked` then `uv run streamlit run app.py`) as the primary demo path and the backup video as insurance; the deployed link is a convenience for reviewers.
- If the deployed app does not load, a first thing to try is removing `address = "127.0.0.1"` from `.streamlit/config.toml`. That line keeps local runs off the network; the platform normally sets its own server flags.
- After grading, delete the app or rotate the key.
