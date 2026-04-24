# WinPulse

WinPulse is an IPL win probability web app built with Flask, XGBoost, and a calibrated classifier. It combines a model-driven pre-outcome estimate with over-by-over simulation and a live match panel sourced from Cricbuzz.

## Highlights

- Model-based win probability prediction for second-innings chase states
- Over-by-over simulation with randomized mode and manual scenario mode
- Batch simulation in the UI (100 runs by default)
- Statistical interpretation in UI summary, including win-rate confidence interval
- Live match scraping and normalization with IPL-focused filtering
- Demo match cards for quick experimentation
- Modular backend structure under src

## Tech stack

- Python 3.x
- Flask
- NumPy, Pandas, scikit-learn, XGBoost, joblib
- requests + BeautifulSoup for live score scraping
- Vanilla JavaScript + Chart.js for UI rendering

## Repository structure

- app.py: entry point for running the Flask app
- src/__init__.py: app factory and blueprint registration
- src/artifacts.py: model and encoder artifact loading
- src/config.py: runtime config constants
- src/engine.py: feature generation, prediction, and simulation logic
- src/routes.py: API routes for health, predict, simulate, and live data
- src/live_matches.py: Cricbuzz scraping, parsing, filtering, and cache behavior
- templates/index.html: UI markup and layout
- static/css/styles.css: UI styling
- static/js/app.js: frontend behavior, API calls, charts, and summaries
- model/v2/model_metadata.json: active metadata (default model version)
- requirements.txt: Python dependencies

## Quick start

1. Create and activate virtual environment (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

2. Install dependencies

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

3. Run the app

```powershell
python app.py
```

4. Open in browser

http://127.0.0.1:5000

## Model selection (no code change required)

By default, the app loads artifacts from model/v2.

You can override this at runtime with environment variables:

- WINPULSE_MODEL_VERSION: loads from model/<version> (for example v1 or v2)
- WINPULSE_MODEL_DIR: explicit folder path (absolute or workspace-relative). This has higher priority than WINPULSE_MODEL_VERSION.
- WINPULSE_STRICT_MODEL_PARITY: if set to 1, only calibrated model predict_proba path is allowed (no compatibility fallback).

Windows PowerShell examples:

```powershell
$env:WINPULSE_MODEL_VERSION = "v1"
python app.py
```

```powershell
$env:WINPULSE_MODEL_DIR = "model/v2"
python app.py
```

```powershell
$env:WINPULSE_MODEL_DIR = "model/v2"
$env:WINPULSE_STRICT_MODEL_PARITY = "1"
python app.py
```

Use strict parity mode when you need local output to match Colab inference behavior as closely as possible. If strict mode fails, align library versions first (especially scikit-learn and xgboost).

## How prediction works

WinPulse expects a second-innings chase state and computes engineered features before passing them to the trained model.

Model feature order:

- batting_team_enc
- bowling_team_enc
- city_enc
- runs_left
- balls_left
- wickets_left
- target
- CRR
- RRR_smoothed
- run_rate_diff
- is_powerplay
- is_death_overs
- is_middle_overs
- wickets_last_18_balls
- pressure_index

Key formulas:

- RRR_smoothed = raw_rrr * (0.35 + 0.65 * progress_ratio)
- pressure_index = RRR_smoothed * wickets_fallen * (progress_ratio + 0.5)

## Simulation modes

WinPulse supports two simulation paths:

1. Manual overs plan
- You provide over outcomes ahead of time.
- Each item can be an integer runs value or an object with runs and wickets.

2. Randomized simulation
- The engine generates over outcomes under pressure-aware logic.
- Optional seed enables reproducible runs.
- A hard calibration rule samples a target winner per run from the initial model probability,
  then applies a gradual symmetric steering signal so batch outcomes stay closer to projected probability bands.

UI behavior:

- Auto Simulate runs randomized simulation multiple times (default 100 runs)
- Summary shows batting wins and percent, min and max final probabilities, and a 95 percent confidence interval for simulated win rate
- Batch final win rate is expected to be closer to initial projected probability than unconstrained Monte Carlo

## Live matches

Endpoint:

- GET /live-matches

What it does:

- Scrapes Cricbuzz match pages and embedded state
- Filters to IPL-relevant entries
- Extracts chase context (target, score, wickets, balls bowled)
- Prioritizes latest score snapshot for Use Match
- Caches responses in-memory with refresh support

Query parameters:

- force=1: bypass cache and fetch fresh data

High-level response shape:

```json
{
  "source": "Cricbuzz",
  "fetched_at_unix": 1730000000,
  "count": 12,
  "matches": [],
  "demo_matches": [],
  "error": null
}
```

Notes:

- Use Match is disabled for first-innings states in the UI
- Demo cards are always visible and include first and second innings examples

## API reference

### GET /health

Returns service and model availability metadata.

### POST /predict

Predict batting-side win probability from current chase state.

Example request:

```json
{
  "batting_team": "Mumbai Indians",
  "bowling_team": "Chennai Super Kings",
  "city": "Mumbai",
  "target": 180,
  "runs_scored": 100,
  "balls_bowled": 90,
  "wickets_fallen": 6,
  "wickets_last_18_balls": 2
}
```

### POST /simulate

Run a simulation from current match state.

Manual plan example:

```json
{
  "batting_team": "Mumbai Indians",
  "bowling_team": "Chennai Super Kings",
  "city": "Mumbai",
  "target": 180,
  "runs_scored": 100,
  "balls_bowled": 90,
  "wickets_fallen": 6,
  "wickets_last_18_balls": 2,
  "overs_plan": [
    {"runs": 12, "wickets": 0},
    {"runs": 8, "wickets": 1},
    {"runs": 10, "wickets": 0}
  ]
}
```

Randomized example:

```json
{
  "batting_team": "Mumbai Indians",
  "bowling_team": "Chennai Super Kings",
  "city": "Mumbai",
  "target": 180,
  "runs_scored": 100,
  "balls_bowled": 90,
  "wickets_fallen": 6,
  "wickets_last_18_balls": 2,
  "randomize": true,
  "overs_to_simulate": 5,
  "seed": 42
}
```

### GET /live-matches

Returns normalized live and demo match cards consumed by the frontend.

## Validation and assumptions

- Designed around IPL teams and cities listed in model metadata
- Input validation rejects unsupported teams, bowling equals batting, and invalid numeric ranges
- Prediction is most meaningful for second-innings chase situations

## Common troubleshooting

1. Import error for BeautifulSoup

Install dependencies again:

```powershell
python -m pip install -r requirements.txt
```

2. Model loading or sklearn version warnings

- If deployed with xgboost 1.7.6 (for smaller serverless bundles), use scikit-learn 1.5.2 to avoid sklearn tag compatibility issues.
- If warnings appear but endpoints work, they can be non-fatal in development

3. Live matches look stale

- Use GET /live-matches?force=1
- The UI also refreshes periodically

4. Simulation results look noisy

- Single-run outcomes are volatile by design
- Use batch simulation for more stable interpretation

## Development notes

- Flask debug server is for local development only
- Keep model artifact files and metadata aligned when retraining
- If teams or cities change, update model/model_metadata.json and retrain or remap encoders as needed

## License

Add your project license terms here.
