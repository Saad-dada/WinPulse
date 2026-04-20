from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
MODEL_DIR = BASE_DIR / "model"

REQUIRED_FEATURE_ORDER = [
    "batting_team_enc",
    "bowling_team_enc",
    "city_enc",
    "runs_left",
    "balls_left",
    "wickets_left",
    "target",
    "CRR",
    "RRR_smoothed",
    "run_rate_diff",
    "is_powerplay",
    "is_death_overs",
    "is_middle_overs",
    "wickets_last_18_balls",
    "pressure_index",
]
