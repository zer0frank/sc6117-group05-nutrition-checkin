# Nutrition Check-in

SC6117 capstone, Track 3 (Nutrition & Training Agent). A single-user, local Streamlit app that

- turns a meal photo, a text description or a nutrition label into logged calories and macros **without letting the model guess the numbers**: the model only recognises the dish, then code looks it up in a nutrition database and does the arithmetic;
- keeps a diary and a training log;
- proposes a weekly workout with an LLM agent, builds meals for the training and rest days in code, and **blocks acceptance unless a deterministic validator passes** (equipment, available days, rest days, load jumps, allergens, diet, budget, calorie and protein targets).

- Group05, team members: Cai Bingyi, Fang Xiaomin, Liu Zhongqiao, Ma Xuchen, Yang Mingyang, Zhang Haoxi, Zhang Yihang. track: Track 3: Nutrition & Training

## Requirements

- Python 3.10 to 3.13 (3.12 is pinned in `.python-version`; 3.14 is not supported yet because Streamlit 1.51 requires `pyarrow<22`) and [uv](https://docs.astral.sh/uv/), which downloads the right Python for you
- An OpenAI API key for photo recognition, vision label OCR, the coach and the weekly planner agent
- Optional: Tesseract (with English data) for offline label OCR; a USDA FoodData Central key for the fallback lookup

Everything runs locally. No cloud services are required beyond the OpenAI and USDA HTTP APIs.

## Quick start

```sh
git clone <repository-url>
cd <repository>
cp .env.example .env          # then set OPENAI_API_KEY (Windows: copy .env.example .env)
uv sync --locked
uv run streamlit run app.py --server.port 8517
```

Open http://127.0.0.1:8517. Never commit `.env`; it is git-ignored.

Without an API key you can still use **Plan checks**, label text pasting, the diary and the training log. Photo recognition, vision OCR, the coach and the weekly planner agent need `OPENAI_API_KEY`.

### Configuration (`.env`)

| Variable | Purpose |
|---|---|
| `OPENAI_API_KEY` | Photo/text recognition, label OCR fallback, coach, weekly planner |
| `OPENAI_VISION_MODEL`, `OPENAI_PLANNER_MODEL` | Optional model overrides (default `gpt-4.1-mini`) |
| `FDC_API_KEY` | Optional USDA key; `DEMO_KEY` (rate limited) is used if empty |
| `OCR_BACKEND` | `auto` (Tesseract if on PATH, else vision model), `tesseract` (local only) or `vision` |
| `NUTRITION_LOG_DB` | Optional path of the SQLite log (default `meals.sqlite3`, git-ignored). Use a separate file for rehearsals |
| `PUBLIC_DEMO`, `APP_PASSCODE`, `SESSION_LLM_CALLS`, `GLOBAL_LLM_CALLS_PER_DAY` | Public deployment only: passcode gate, model-call budgets, per-session data. Leave empty locally. See [docs/DEPLOY.md](docs/DEPLOY.md) |

Non-empty `.env` values take priority over exported environment variables. On Streamlit Community Cloud the same keys can come from the app's Secrets.

### Public demo (optional)

The system runs locally from this README; a hosted copy is optional. A public URL needs the guards in `guard.py` (passcode, per-session and daily model-call budgets, per-session temporary data). Setup, limits and a verification checklist: [docs/DEPLOY.md](docs/DEPLOY.md).

## How it works

| Job | Module | What it does | What it does not do |
|---|---|---|---|
| Recognise the food | `vision.py` | Names the dish and its parts from a photo or text, with a stated uncertainty | Give calories |
| Look up nutrition | `sgfoodid.py`, `vision.py` | Per-100 g values from the HPB SG FoodID export (local, offline), USDA FoodData Central only when SG FoodID has no full match | Invent values: no match means the user picks or corrects a term |
| Scale the portion | `photo_ui.py`, `core.py` | Standard-serving selector (0.5x-2x) and gram editor; all arithmetic in code | Let the model do the maths |
| Read a label | `core.py` | Tesseract or vision-model transcription, then strict parsing of a single-column English label | Fill a missing nutrient |
| Remember and report | `core.py`, `journal.py`, `journal_ui.py` | Confirmed meals, usual meals, diary, training sessions, accepted plans (SQLite) | Store anything remotely |
| Plan the week | `planner.py`, `planner_ui.py` | Agent proposes the workout (JSON-schema constrained, closed exercise catalog); code builds meals | Give medical or injury advice |
| Check the plan | `constraints.py`, `plan_ui.py` | Deterministic validator with named rules, observed values and suggested fixes; acceptance is re-validated at the action boundary | Trust a model-supplied "valid" flag |

Schema, policies, extension points and known limits of the validator: [docs/CONSTRAINTS.md](docs/CONSTRAINTS.md). Demo rehearsal scripts: [docs/DEMO.md](docs/DEMO.md).

## Tests and checks

```sh
uv run python -m unittest        # 76 tests, includes Streamlit AppTest flows; no API key needed
uv run ruff check .
uv run python evaluate.py        # 19 constraint regression scenarios
uv run python evaluate_weeks.py  # 36 synthetic generated weeks through the validator
```

CI (`.github/workflows/ci.yml`) runs `uv sync --locked`, lint and the test suite on every push. Tests create isolated log databases and mock all network calls.

## Evaluation

- **Constraint validator:** `evaluate.py` and `data/evaluation-results.json` (19 scenarios); `evaluate_weeks.py` and `data/generated-week-results.json` (36 synthetic weeks from the deterministic reference generator, not from the LLM agent). These use a synthetic teaching catalog and show the validator works, not that plans are good.
- **Macro accuracy:** copy `data/meal_measurements_template.csv`, enter independently labelled meals plus the direct-model and pipeline predictions, then run `uv run python meal_metrics.py measurements.csv` for paired MAE per category and per-arm coverage. The required 30-meal comparison is reported in the course evaluation document, not by the test suite.
- Hawker-dish ground truth taken from SG FoodID is not independent of the pipeline that also uses SG FoodID; label that category accordingly.

## Safety and known limits

- Not medical advice. Pain, injury, pregnancy and health conditions should be referred to a professional.
- Allergen, diet and budget rules, load-jump limits and rest-day rules are enforced by `constraints.py`, not by prompts.
- Beverages recorded per 100 ml in SG FoodID are skipped (the app logs grams); they fall back to USDA.
- The weekly meal planner uses a small teaching catalog with synthetic prices and nutrition. It is not a Singapore menu.
- Label OCR supports single-column English labels with a mass-based serving size.
- Live accuracy and latency depend on the OpenAI and USDA APIs; rate limits can affect demos.

## Repository layout

```
app.py              Streamlit entry point and navigation
core.py             Label parsing, OCR dispatch, meal persistence
vision.py           OpenAI calls, nutrition lookup (SG FoodID then USDA)
sgfoodid.py         Local SG FoodID search
guard.py            Public-deployment guards (off unless PUBLIC_DEMO is set)
photo_ui.py         Meal photo / text capture and review
journal.py          Plans, sessions and diary storage
journal_ui.py       Diary and training screens
planner.py          Workout agent and offline reference planner
planner_ui.py       Weekly planner screen
constraints.py      Deterministic plan validator
plan_ui.py          Plan checks screen
demo_data.py        Teaching catalog and fixtures
evaluate*.py, meal_metrics.py   Evaluation scripts
data/               SG FoodID export, fixtures, evaluation outputs, sample label
docs/               Validator reference, demo scripts, deployment guide
test_*.py           Unit and AppTest suites
```

## Data attribution

Contains information from the Singapore Food Insights Database (SG FoodID), Health Promotion Board, Singapore. See [NOTICE.md](NOTICE.md).
