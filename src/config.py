import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# Override priority:
# 1) WINPULSE_MODEL_DIR (absolute or workspace-relative path)
# 2) WINPULSE_MODEL_VERSION (subfolder under model/, default: v2)
_model_dir_override = os.getenv("WINPULSE_MODEL_DIR", "").strip()
if _model_dir_override:
    _candidate = Path(_model_dir_override)
    MODEL_DIR = _candidate if _candidate.is_absolute() else (BASE_DIR / _candidate)
else:
    MODEL_VERSION = os.getenv("WINPULSE_MODEL_VERSION", "v2").strip() or "v2"
    MODEL_DIR = BASE_DIR / "model" / MODEL_VERSION


def _env_flag(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


# When enabled, prediction must use calibrated model predict_proba path only.
# If compatibility fallback is needed, raise an error instead of silently switching paths.
STRICT_MODEL_PARITY = _env_flag("WINPULSE_STRICT_MODEL_PARITY", default=False)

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
