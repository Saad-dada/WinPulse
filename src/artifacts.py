import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib

from .config import MODEL_DIR, REQUIRED_FEATURE_ORDER


@dataclass
class ArtifactStore:
    model: Any
    le_batting: Any
    le_bowling: Any
    le_city: Any
    metadata: dict
    feature_order: list[str]
    batting_lookup: dict[str, str]
    bowling_lookup: dict[str, str]
    city_lookup: dict[str, str]

    @staticmethod
    def normalize_key(value: str) -> str:
        return str(value).strip().lower()

    @classmethod
    def _build_lookup(cls, classes) -> dict[str, str]:
        return {cls.normalize_key(v): str(v) for v in classes}

    @classmethod
    def load(cls, model_dir: Path = MODEL_DIR) -> "ArtifactStore":
        model = joblib.load(model_dir / "winpulse_model.pkl")
        le_batting = joblib.load(model_dir / "le_batting.pkl")
        le_bowling = joblib.load(model_dir / "le_bowling.pkl")
        le_city = joblib.load(model_dir / "le_city.pkl")

        with (model_dir / "model_metadata.json").open("r", encoding="utf-8") as f:
            metadata = json.load(f)

        base_estimator = getattr(model, "estimator", model)
        if hasattr(base_estimator, "feature_names_in_"):
            feature_order = [str(x) for x in base_estimator.feature_names_in_]
        else:
            feature_order = REQUIRED_FEATURE_ORDER.copy()

        return cls(
            model=model,
            le_batting=le_batting,
            le_bowling=le_bowling,
            le_city=le_city,
            metadata=metadata,
            feature_order=feature_order,
            batting_lookup=cls._build_lookup(le_batting.classes_),
            bowling_lookup=cls._build_lookup(le_bowling.classes_),
            city_lookup=cls._build_lookup(le_city.classes_),
        )

    def resolve_label(self, raw_value: str, lookup: dict[str, str], label_name: str) -> str:
        key = self.normalize_key(raw_value)
        if key not in lookup:
            raise ValueError(f"Invalid {label_name}: '{raw_value}'")
        return lookup[key]
