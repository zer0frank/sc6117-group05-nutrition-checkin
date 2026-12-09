# Demo scripts

Rehearsal scripts for the live presentation. Use a separate `NUTRITION_LOG_DB` for rehearsals so the real diary is untouched.

## Four-minute walkthrough

1. In **Meal log**, photograph lunch or choose **Describe meal**. Include cooking method and portion notes. Review each identified item, choose a nutrition reference (SG FoodID first, USDA fallback), adjust grams, then confirm. **Usual meals** reuses an earlier confirmed reference and portion. For an offline rehearsal with Tesseract installed, open **More ways to log → Sample label** and enter 60 g of oats.
2. In **Weekly planner**, select the week, budget, dietary constraints, equipment, available days and training history. The default demonstration history is fictional. Generate a week, review the workouts, meals and groceries, then accept. The accepted version is saved locally; subsequent draft edits take effect on acceptance. A saved week is visible after a browser refresh.
3. In **Diary**, select a date. The page shows meals, source data, seven days of totals and any applicable training/rest targets. Empty days are blank. **Coach** in the top navigation opens a summary of today's actual log and accepted plan.
4. In **Training**, record actual reps and weight for each completed set. Without a plan, select exercises and log a baseline. A missed planned workout may move to an eligible later rest day after validation. Moving a session swaps its planned meals and targets, retaining observed intake and the missed-session record. Next week's planner can read completed training from the previous week. Two consecutive partial sessions suggest holding weights and a deload. A partial session is a simple proxy for difficulty.

## Three-minute constraint demo

1. Top navigation **Plan checks**. The initial **PASS - compatible week** shows both validators passing. Click **Accept checked plan** to enable a JSON download.
2. Select **FAIL - missing equipment**, then **FAIL - sudden weight jump**. Show the named failed rules, affected exercises, observed values and suggested fixes. Acceptance is disabled.
3. Select **FAIL - peanut allergen**, **FAIL - weekly food budget**, then **FAIL - vegan preference**. Each exposes the specific meal/ingredient or cost violation. The may-contain case also blocks acceptance.
4. For a live repair, select missing equipment and edit `profile.equipment` from `[]` to `["dumbbell"]` in the editor. Click outside it. Results automatically change to PASS. Accept, then set `daily_budget_sgd` to `5`: acceptance is immediately revoked and the plan is blocked.
5. Return to **Meal log** and demonstrate the original photo or pasted-label flow. Plan checks do not alter the recorded intake database.

The editor contains the profile, proposed weekly workout, completed prior-week workout and seven-day meal plan. It supports edited/imported structured plans, independently of the weekly planning agent. See [CONSTRAINTS.md](CONSTRAINTS.md) for the schema, policies, extension points and known limits.

## Two-minute photo check-in

1. Open Meal photo and take a picture of lunch, or upload a clear photo. Say: “I want to log this lunch, but I do not know the weight of each ingredient.”
2. Show the inferred dish, visible components, estimated portions and uncertainty. Say: “The agent identified these foods. I can correct a search term if the preparation is different.”
3. Check each nutrition match and edit one portion. Say: “I only ate half the rice, so I will adjust the amount before saving.”
4. Confirm the meal, show the daily totals, and expand the saved entry to show the ingredient weights and reference IDs.

The automated photo-flow test supplies simulated vision and USDA responses. A live model accuracy or latency measurement requires the course API key. The label workflow below can be rehearsed offline with Tesseract installed.

## Offline label demo

Install Tesseract with English language data, set `OCR_BACKEND=tesseract` and start the app using the quick-start commands. Use **Sample label** to rehearse the OCR flow. Confirmed meals are saved to `meals.sqlite3` (git-ignored). Use a separate `NUTRITION_LOG_DB` for rehearsals.

## Alternative label check-in

| Time | Show | Say |
|---|---|---|
| 0:00–0:15 | Open Meal log. | “Our Track 3 prototype helps people log what they actually ate. Today I’ll take one breakfast from a label image all the way to a saved meal.” |
| 0:15–0:45 | Choose Sample label and click Read label. Expand Text read from the label. | “Here’s a transcription of an oats label. The app reads the image locally (Tesseract) or with the vision model. The serving size is 40 grams, and one serving contains 150 calories. I can check every extracted field against the image.” |
| 0:45–1:15 | Enter 60 in How much did you eat? | “I ate 60 grams. That’s one and a half servings. The preview now shows 225 calories, 7.5 grams of protein, 40.5 grams of carbs and 4.5 grams of fat. The daily log hasn’t changed yet.” |
| 1:15–1:45 | Click Confirm and log meal. Expand the saved meal. Refresh. | “Now I confirm it. Today’s totals update, and the saved meal includes the portion and the label source. Refreshing keeps the entry.” |
| 1:45–2:00 | Point to the saved result. | “Our interface test reads the image and checks all four totals after saving. We also tested a missing protein value. The user has to fill it in before saving.” |
