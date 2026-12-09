# Plan checks: design and evaluation notes

## Architecture and preserved flows

The uploaded app was a small Streamlit meal logger, not an existing workout planner. `app.py` renders the UI. `photo_ui.py` reviews meal components; `vision.py` sends images to OpenAI and looks up USDA nutrition values. `core.py` routes OCR and parses labels, scales portions and stores confirmed meals in SQLite. Label OCR uses local Tesseract or the configured vision model. The default screen and these flows are retained.

Two routes are added to `app.py`: **Plan checks** calls `plan_ui.py` for edited JSON and labeled fixtures; **Weekly planner** calls `planner_ui.py` for profile forms and everyday planning. Both use `constraints.validate_bundle`. The two validators are independent of Streamlit, network access, credentials and the meal-log database. `demo_data.py` supplies 19 labeled scenarios; `evaluate.py` checks both overall validity and exact failed-rule sets. Future generators should call `validate_bundle` after generation and at every acceptance/export boundary, never trust a model's `valid` field.

`planner.py` assembles a candidate locally: select up to three comparable movements supported by equipment; find training days respecting availability/rest; filter recipe templates by allergies, exclusions and diet; enumerate three-meal combinations; scale portions to the requested training/rest calorie target; rank combinations by budget/protein feasibility, variety, and cost. The generator conservatively reserves at most one seventh of the weekly budget per day. This heuristic can reject a feasible uneven allocation; it is not a complete optimizer. An infeasible candidate remains visible with FAIL instead of weakening the requested constraints. A requested weight increase is still checked rather than silently converted into zero training.

`planner_ui.py` supplies the independent light weekly-workspace design. Profile inputs invalidate previously generated plans; per-day meal/exercise edits revalidate automatically. Durable edit state is separate from temporary widgets, so switching days/panels cannot silently lose changes. The original meal logger is unchanged. User history must be explicitly supplied/confirmed or remains missing; only the clearly marked demo mode uses synthetic history.

## Input contract

`data/valid_week.json` is the complete editable schema example. All plans cover exactly one Mon-Sun week. Do not infer missing days or prices. JSON duplicate keys, NaN and Infinity are rejected by the editor. Unknown profile constraints are blocked rather than ignored.

| Object | Required fields and meanings |
|---|---|
| Bundle | `profile`, `workout`, `previous_workout`, `meals` |
| Profile workout | `equipment` list; `available_days` list of Mon-Sun; `max_training_days` 0-7; `min_rest_days` 1-7; `max_consecutive_days` 1-6; `max_volume_increase_pct` and `max_load_increase_pct` 0-100 |
| Profile meals | `allergens`, `dietary_preferences`, `excluded_ingredients` lists; `daily_budget_sgd`, `weekly_budget_sgd` nonnegative finite numbers; `nutrition_targets` object |
| Profile safety | `health_flags`: empty only when no condition, pregnancy, pain or other review need is declared; any nonempty list blocks both plans |
| Workout/history | `days`: seven objects with `day` and `exercises`; use `[]` for a rest day |
| Exercise | `id`, display `name`, `equipment`, positive integer `sets`/`reps`, nonnegative finite `weight_kg` of external resistance |
| Meals | `currency: "SGD"`, seven `days`, each with nonempty `meals`; each meal has `name` and nonempty `ingredients` |
| Ingredient use | `id` from the local catalog and positive finite `servings`; quantities, cost and nutrients multiply the catalog reference serving |

Supported exercise IDs: `goblet_squat`, `dumbbell_row`, `push_up`, `barbell_squat`, `bench_press`, `lat_pulldown`. Equipment is canonical in `constraints.EXERCISES`. A renamed display label or a model's empty equipment list cannot remove an ID's required equipment. Add reviewed exercise metadata to extend the catalog; a new movement also needs a comparable baseline. All required apparatus must be present (e.g. bench press needs both barbell and bench).

The ingredient catalog has 14 synthetic foods. Costs, portions, nutrients, allergen lists, possible cross-contact and diet tags belong to that catalog, not model-supplied meal totals or claims. Unknown IDs, absent evidence and incomplete catalog fields block approval. `excluded_ingredients` uses exact catalog IDs, not substring matching. Small supported allergen vocabulary: milk, egg, fish, shellfish, tree_nuts, peanut, wheat, soy, sesame; selected case-insensitive aliases include dairy, eggs, peanuts, tree nuts, soya, soybeans, crustaceans and molluscs. Other allergies need reviewed support and currently block approval.

Supported preferences: vegan, vegetarian, pescatarian, gluten_free, dairy_free, halal. Every ingredient must explicitly carry every requested tag. No ingredient in the synthetic catalog is halal-certified, so a halal request is deliberately blocked until evidence is supplied. Unknown preferences such as low_sodium are rejected. Missing tags are not treated as proof of compatibility.

`nutrition_targets: {}` explicitly disables target matching. To enable it, provide both `training` and `rest`, each with `min_kcal`, `max_kcal`, `min_protein_g`. All values must be finite and nonnegative, with min_kcal <= max_kcal. The proposed workout determines which type applies on each day. These are user-provided ranges; the app does not prescribe calorie targets or treatment. Catalog nutrient figures are synthetic, not new HPB/USDA data.

## Rules and decisions

1. **Equipment:** required catalog equipment must be available; bodyweight does not require equipment.
2. **Availability:** each active day must be available and the distinct-day total must not exceed the user's limit. Multiple movements on one day count as one training day.
3. **Rest:** the full week must contain at least the requested rest days. Consecutive-day checks cover both a repeating Sun-Mon schedule and the actual prior-week-to-new-week boundary.
4. **Progression:** compute weekly and per-exercise total repetitions (`sets * reps`), external load-volume (`sets * reps * weight_kg`) and per-exercise peak weight. Peak session repetitions/load-volume are also compared, both for the whole session and each exercise, to catch concentration of an unchanged weekly total into one day. Repetitions/load-volume are limited by `max_volume_increase_pct`; peak weight by `max_load_increase_pct`. The defaults (+20% and +10%) are illustrative configurable policy thresholds, not established medical safety limits. An exact threshold passes; larger changes fail. Per-exercise checks prevent a spike being masked by decreases elsewhere. Missing history, a new exercise or an increase from a zero baseline blocks automatic approval. Deload/reduced weeks may pass. Bodyweight volume is tracked via repetitions; zero external weight is not zero effort.
5. **Allergens:** both declared contents and may-contain entries are compared with the user's canonicalized allergies. Any hit blocks acceptance.
6. **Budget:** every day's summed portion cost and the full seven-day cost must fit their separate SGD limits. Comparison uses a tiny floating-point tolerance; rounding for display cannot hide an over-budget result.
7. **Diet and targets:** all requested diet tags, ingredient exclusions, and optional training/rest nutrition ranges must match.
8. **Safety/data quality:** flags require professional review; malformed/missing inputs fail closed. There is no generic override to mark a failed plan valid.

Every result contains `valid` plus named `checks` with `status`, `details`, and `suggestion`. Failed drafts remain visible for correction but cannot be accepted or downloaded as accepted. Acceptance is session-only and tied to a fingerprint of the complete inputs. Any changed input, invalid JSON or failed recheck clears it. Reopening a downloaded plan always requires validation again. The original actual-intake logger records what was eaten; it does not certify it as safe and is intentionally not blocked by planning rules.

## Representative evaluation

Run `python evaluate.py`; output is deterministic JSON, with a failing exit code if an expected outcome or failed-rule set differs. The 19 hand-authored scenarios include 2 passing cases and 17 blocking cases. They cover unavailable equipment/days, training-day count, insufficient/no rest, volume/weight spikes, missing history, allergen contents/cross-contact, daily/weekly budgets, vegan conflict, ingredient exclusion, unknown ingredient, health flags and protein targets. `data/evaluation-results.json` records the run.

The 46-test suite adds exact budget/progression boundaries, per-exercise spikes masked by aggregate volume, week-boundary rest, malformed numbers, missing data, alias normalization, diet evidence, training/rest linkage, and UI checks for every scenario, edit/recheck, stale acceptance, invalid JSON and navigation. Weekly generator tests cover filtering, impossible budgets, missing history and immutable inputs; planner UI tests cover changing profiles, meal swaps, workout changes and edits surviving day/panel switches. Original photo, OCR, label, portion and SQLite tests remain, with more tolerant cold-start timeouts. API photo tests use mocks; they are not live recognition-accuracy measurements.

These fixtures are development/regression examples, not an independent holdout set, not generated-model benchmark results, and not the capstone's required 30-meal nutrition evaluation. No accuracy percentage about real-world safety is claimed. To perform the final evaluation, collect independent generated plans, label expected violations before running the checker, and report false passes/false failures per rule, with particular attention to allergy/load failures.

## Limits and extension points

- The offline weekly assembler uses eight recipe templates and a small exercise catalog. It is not an autonomous LLM service, exercise adherence tracker or multiweek periodization system.
- The exercise list and ingredient list are intentionally closed; extend reviewed metadata rather than guessing missing equipment, allergen, certification or pricing information.
- Prices are per portion consumed, excluding package-size purchases, delivery and waste. Add purchasing rules if those are needed for the budget definition.
- Repetition and external-load metrics cannot assess technique, effort, fatigue, injury, recovery or every exercise modality. A rule PASS is not a clinical guarantee.
- Ingredient evidence is clearly marked as synthetic. Real use needs product-specific reviewed labels, current prices, portion evidence and cross-contact information. The original image recognizer is not an allergen detector.
- User settings are self-declared. Editing a limit changes the policy being tested; it does not establish that a higher limit is medically safe.
- The JSON scenario editor keeps its acceptance in the session. The weekly planner stores accepted plans in SQLite alongside the training and meal logs.
- No credentials, databases, virtual environments or machine-specific paths are included in the delivery ZIP. `.env.example` contains configuration examples and no credentials.

## 0.3.1 interface and state fix

The weekly planner supports both interface languages. Plan checks stores its selected scenario and draft independently of Streamlit widget keys. Leaving the page no longer deletes the editor contents on return. Explicitly empty drafts remain blocked and can be restored with Restore selected example; malformed JSON receives a focused format error. New regression tests verify returning from both other workspaces, preservation of edited nondefault scenarios, and clearing/restoring a draft.
