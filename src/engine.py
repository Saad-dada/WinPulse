from collections import deque
import random
from typing import Any

import numpy as np
import xgboost as xgb

from .artifacts import ArtifactStore
from .config import REQUIRED_FEATURE_ORDER


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def to_overs_notation(balls_bowled: int) -> str:
    completed_overs = balls_bowled // 6
    balls_in_over = balls_bowled % 6
    return f"{completed_overs}.{balls_in_over}"


def compute_rrr_smoothed(target: float, runs_left: float, balls_bowled: int, balls_left: int) -> float:
    if balls_left <= 0:
        rrr = 99.0
    else:
        rrr = runs_left / (balls_left / 6.0)

    progress = balls_bowled / 60.0
    if progress < 1.0:
        base_rrr = target / 20.0
        return (rrr * progress) + (base_rrr * (1.0 - progress))
    return rrr


def compute_pressure_index(rrr_smoothed: float, wickets_fallen: int, progress_ratio: float) -> float:
    return round(rrr_smoothed * wickets_fallen * (progress_ratio + 0.5), 4)


class WinPulseService:
    def __init__(self, store: ArtifactStore):
        self.store = store

    def parse_match_state(self, payload: dict[str, Any]) -> dict[str, Any]:
        required = ["batting_team", "bowling_team", "city", "target", "runs_scored", "balls_bowled", "wickets_fallen"]
        missing = [k for k in required if k not in payload]
        if missing:
            raise ValueError(f"Missing required fields: {', '.join(missing)}")

        batting_team = self.store.resolve_label(payload["batting_team"], self.store.batting_lookup, "batting_team")
        bowling_team = self.store.resolve_label(payload["bowling_team"], self.store.bowling_lookup, "bowling_team")
        city = self.store.resolve_label(payload["city"], self.store.city_lookup, "city")

        if batting_team == bowling_team:
            raise ValueError("batting_team and bowling_team cannot be same")

        target = int(payload["target"])
        runs_scored = int(payload["runs_scored"])
        balls_bowled = int(payload["balls_bowled"])
        wickets_fallen = int(payload["wickets_fallen"])
        wickets_last_18 = int(payload.get("wickets_last_18_balls", 0))

        if target <= 0:
            raise ValueError("target must be > 0")
        if runs_scored < 0:
            raise ValueError("runs_scored cannot be negative")
        if balls_bowled < 0 or balls_bowled > 120:
            raise ValueError("balls_bowled must be between 0 and 120")
        if wickets_fallen < 0 or wickets_fallen > 10:
            raise ValueError("wickets_fallen must be between 0 and 10")
        if wickets_last_18 < 0 or wickets_last_18 > 10:
            raise ValueError("wickets_last_18_balls must be between 0 and 10")

        return {
            "batting_team": batting_team,
            "bowling_team": bowling_team,
            "city": city,
            "target": target,
            "runs_scored": runs_scored,
            "balls_bowled": balls_bowled,
            "wickets_fallen": wickets_fallen,
            "runs_left": max(target - runs_scored, 0),
            "balls_left": max(120 - balls_bowled, 0),
            "wickets_left": max(10 - wickets_fallen, 0),
            "wickets_last_18_balls": wickets_last_18,
        }

    def make_feature_dict(self, state: dict[str, Any]) -> dict[str, float]:
        runs_scored = state["runs_scored"]
        balls_bowled = state["balls_bowled"]
        wickets_fallen = state["wickets_fallen"]
        runs_left = state["runs_left"]
        balls_left = state["balls_left"]
        wickets_left = state["wickets_left"]

        overs_done = balls_bowled / 6.0
        progress_ratio = balls_bowled / 120.0

        crr = (runs_scored / overs_done) if overs_done > 0 else 0.0
        rrr_smoothed = compute_rrr_smoothed(state["target"], runs_left, balls_bowled, balls_left)
        run_rate_diff = crr - rrr_smoothed

        over_num = balls_bowled // 6
        is_powerplay = int(over_num < 6)
        is_middle_overs = int(6 <= over_num < 16)
        is_death_overs = int(over_num >= 16)

        pressure_index = compute_pressure_index(rrr_smoothed, wickets_fallen, progress_ratio)

        return {
            "batting_team_enc": float(self.store.le_batting.transform([state["batting_team"]])[0]),
            "bowling_team_enc": float(self.store.le_bowling.transform([state["bowling_team"]])[0]),
            "city_enc": float(self.store.le_city.transform([state["city"]])[0]),
            "runs_left": float(runs_left),
            "balls_left": float(balls_left),
            "wickets_left": float(wickets_left),
            "target": float(state["target"]),
            "CRR": round(float(crr), 4),
            "RRR_smoothed": float(rrr_smoothed),
            "run_rate_diff": round(float(run_rate_diff), 4),
            "is_powerplay": float(is_powerplay),
            "is_death_overs": float(is_death_overs),
            "is_middle_overs": float(is_middle_overs),
            "wickets_last_18_balls": float(state["wickets_last_18_balls"]),
            "pressure_index": float(pressure_index),
        }

    def predict_state_probability(self, state: dict[str, Any]) -> tuple[float, dict[str, float]]:
        feature_map = self.make_feature_dict(state)
        row = np.array([[feature_map[name] for name in self.store.feature_order]], dtype=float)

        try:
            proba = float(self.store.model.predict_proba(row)[0][1])
        except Exception as exc:
            # Some sklearn/xgboost runtime combinations fail for calibrated wrappers
            # (for example __sklearn_tags__ / classes_ issues). Fall back to base estimator.
            msg = str(exc)
            compatibility_markers = ("__sklearn_tags__", "classes_", "XGBClassifier")
            if not any(marker in msg for marker in compatibility_markers):
                raise

            base_model = getattr(self.store.model, "estimator", None)
            if base_model is None or not hasattr(base_model, "predict_proba"):
                raise RuntimeError(
                    "Model compatibility issue: calibrated model failed and base estimator unavailable."
                ) from exc

            # Backfill legacy attributes expected by some pickled XGBoost estimators.
            if not hasattr(base_model, "use_label_encoder"):
                setattr(base_model, "use_label_encoder", False)

            try:
                proba = float(base_model.predict_proba(row)[0][1])
            except Exception:
                # Final fallback: use raw booster prediction for legacy deserialized models.
                if not hasattr(base_model, "get_booster"):
                    raise
                dmatrix = xgb.DMatrix(row, feature_names=self.store.feature_order)
                booster_pred = base_model.get_booster().predict(dmatrix)
                proba = float(booster_pred[0])

        return proba, feature_map

    def random_over_outcome(
        self,
        state: dict[str, Any],
        rng: random.Random,
        calibration_sign: int = 0,
    ) -> tuple[int, int]:
        runs_left = state["runs_left"]
        balls_left = max(state["balls_left"], 1)
        wickets_left = state["wickets_left"]
        balls_in_over = min(6, balls_left)

        req_per_over = (runs_left / balls_left) * 6.0

        # Use model probability as a symmetric tilt only (no fixed batting uplift).
        p_now, _ = self.predict_state_probability(state)
        confidence = (p_now - 0.5) * 2.0

        # Hard calibration: each simulation samples a target winner from initial probability.
        # As innings progresses, gently steer toward that sampled outcome.
        progress_ratio = state["balls_bowled"] / 120.0
        calibration_strength = 0.1 + (0.45 * progress_ratio)
        calibrated_confidence = clamp(confidence + (calibration_sign * calibration_strength), -1.0, 1.0)
        calibrated_p = (calibrated_confidence + 1.0) / 2.0

        # At p=0.5, expected pace is exactly required pace. Above/below 0.5 shifts equally.
        pace_multiplier = 0.65 + (0.7 * calibrated_p)  # [0.65, 1.35]
        expected_runs = clamp(req_per_over * pace_multiplier, 1.0, 16.0)

        # More uncertainty around 50-50 states; less at extremes.
        uncertainty = 1.9 - (0.9 * abs(calibrated_confidence))
        noise = rng.gauss(0.0, max(0.8, uncertainty))
        runs = int(round(expected_runs + noise))
        max_over_runs = 20
        runs = int(clamp(runs, 0, min(max_over_runs, runs_left + 4)))

        # Wicket model is also symmetric around p=0.5.
        pressure = clamp((req_per_over - 8.0) / 8.0, 0.0, 1.0)
        fragility = clamp((10.0 - wickets_left) / 10.0, 0.0, 1.0)
        ball_wicket_prob = 0.02 + (0.03 * pressure) + (0.02 * fragility) + (0.03 * (0.5 - calibrated_p))
        ball_wicket_prob = clamp(ball_wicket_prob, 0.006, 0.11)

        wickets = 0
        for _ in range(balls_in_over):
            if wickets >= wickets_left:
                break
            if rng.random() < ball_wicket_prob:
                wickets += 1

        over_wicket_cap = 1 if pressure < 0.75 else 2
        wickets = int(clamp(wickets, 0, min(wickets_left, over_wicket_cap, balls_in_over)))
        return runs, wickets

    def build_predict_response(self, payload: dict[str, Any]) -> dict[str, Any]:
        state = self.parse_match_state(payload)
        p_batting, feature_map = self.predict_state_probability(state)
        return {
            "batting_team": state["batting_team"],
            "bowling_team": state["bowling_team"],
            "batting_win_probability": round(p_batting, 6),
            "bowling_win_probability": round(1.0 - p_batting, 6),
            "batting_win_percentage": round(p_batting * 100.0, 2),
            "bowling_win_percentage": round((1.0 - p_batting) * 100.0, 2),
            "features_used": {k: feature_map[k] for k in REQUIRED_FEATURE_ORDER},
            "feature_order": self.store.feature_order,
        }

    def build_simulate_response(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self.build_over_by_over_response(payload)

    def build_over_by_over_response(self, payload: dict[str, Any]) -> dict[str, Any]:
        state = self.parse_match_state(payload)
        randomize = True

        sim_state = dict(state)
        initial_prob, _ = self.predict_state_probability(sim_state)
        timeline: list[dict[str, Any]] = []
        wicket_events = deque([1] * int(sim_state["wickets_last_18_balls"]), maxlen=18)

        seed_value = payload.get("seed")
        rng = random.Random(seed_value)

        # Sample a target winner for this run from initial projected probability.
        # Over many runs, this keeps final win-rate near the projected band.
        target_batting_win = rng.random() < initial_prob
        calibration_sign = 1 if target_batting_win else -1

        generated_plan: list[dict[str, int]] = []
        while sim_state["runs_left"] > 0 and sim_state["balls_left"] > 0 and sim_state["wickets_left"] > 0:
            r, w = self.random_over_outcome(sim_state, rng, calibration_sign=calibration_sign)
            generated_plan.append({"runs": r, "wickets": w})
            # Advance temporary state to keep generation pressure-aware till innings end.
            balls_this_over = min(6, sim_state["balls_left"])
            w_tmp = min(w, sim_state["wickets_left"], balls_this_over)
            sim_state["runs_scored"] += r
            sim_state["balls_bowled"] += balls_this_over
            sim_state["wickets_fallen"] += w_tmp
            sim_state["runs_left"] = max(sim_state["target"] - sim_state["runs_scored"], 0)
            sim_state["balls_left"] = max(120 - sim_state["balls_bowled"], 0)
            sim_state["wickets_left"] = max(10 - sim_state["wickets_fallen"], 0)

        # Replay generated plan from original state to build timeline consistently.
        sim_state = dict(state)
        wicket_events = deque([1] * int(sim_state["wickets_last_18_balls"]), maxlen=18)

        for i, item in enumerate(generated_plan, start=1):
            if sim_state["runs_left"] <= 0 or sim_state["balls_left"] <= 0 or sim_state["wickets_left"] <= 0:
                break

            if isinstance(item, int):
                runs_this_over = int(item)
                wickets_this_over = 0
            elif isinstance(item, dict):
                runs_this_over = int(item.get("runs", 0))
                wickets_this_over = int(item.get("wickets", 0))
            else:
                raise ValueError(f"overs_plan item {i} must be integer or object")

            if runs_this_over < 0:
                raise ValueError(f"overs_plan item {i} has negative runs")
            if wickets_this_over < 0:
                raise ValueError(f"overs_plan item {i} has negative wickets")

            balls_this_over = min(6, sim_state["balls_left"])
            wickets_this_over = min(wickets_this_over, sim_state["wickets_left"], balls_this_over)

            sim_state["runs_scored"] += runs_this_over
            sim_state["balls_bowled"] += balls_this_over
            sim_state["wickets_fallen"] += wickets_this_over

            for _ in range(wickets_this_over):
                wicket_events.append(1)
            for _ in range(max(balls_this_over - wickets_this_over, 0)):
                wicket_events.append(0)

            sim_state["runs_left"] = max(sim_state["target"] - sim_state["runs_scored"], 0)
            sim_state["balls_left"] = max(120 - sim_state["balls_bowled"], 0)
            sim_state["wickets_left"] = max(10 - sim_state["wickets_fallen"], 0)
            sim_state["wickets_last_18_balls"] = int(sum(wicket_events))

            if sim_state["runs_left"] <= 0:
                p_now = 1.0
            elif sim_state["balls_left"] <= 0 or sim_state["wickets_left"] <= 0:
                p_now = 0.0
            else:
                p_now, _ = self.predict_state_probability(sim_state)

            timeline.append(
                {
                    "step": i,
                    "overs": to_overs_notation(sim_state["balls_bowled"]),
                    "runs_in_over": runs_this_over,
                    "wickets_in_over": wickets_this_over,
                    "score": f"{sim_state['runs_scored']}/{sim_state['wickets_fallen']}",
                    "runs_left": sim_state["runs_left"],
                    "balls_left": sim_state["balls_left"],
                    "batting_win_probability": round(p_now, 6),
                    "batting_win_percentage": round(p_now * 100.0, 2),
                }
            )

        if sim_state["runs_left"] <= 0:
            final_p = 1.0
            result_status = "batting_team_won"
            winner = state["batting_team"]
            margin_type = "wickets"
            margin_value = int(sim_state["wickets_left"])
            margin_secondary = int(sim_state["balls_left"])
            summary_text = (
                f"{state['batting_team']} won by {margin_value} wickets"
                + (f" ({margin_secondary} balls left)" if margin_secondary > 0 else "")
            )
        elif sim_state["balls_left"] <= 0 or sim_state["wickets_left"] <= 0:
            final_p = 0.0
            result_status = "bowling_team_won"
            winner = state["bowling_team"]
            margin_type = "runs"
            margin_value = int(sim_state["runs_left"])
            margin_secondary = 0
            summary_text = f"{state['bowling_team']} won by {margin_value} runs"
        else:
            final_p, _ = self.predict_state_probability(sim_state)
            result_status = "incomplete_plan"
            winner = "undecided"
            margin_type = "runs"
            margin_value = int(sim_state["runs_left"])
            margin_secondary = int(sim_state["balls_left"])
            summary_text = f"Simulation incomplete: {margin_value} runs needed from {margin_secondary} balls"

        return {
            "batting_team": state["batting_team"],
            "bowling_team": state["bowling_team"],
            "randomized": randomize,
            "initial_batting_win_probability": round(initial_prob, 6),
            "final_batting_win_probability": round(final_p, 6),
            "final_bowling_win_probability": round(1.0 - final_p, 6),
            "result_status": result_status,
            "winner": winner,
            "margin_type": margin_type,
            "margin_value": margin_value,
            "margin_secondary": margin_secondary,
            "summary_text": summary_text,
            "final_score": f"{sim_state['runs_scored']}/{sim_state['wickets_fallen']}",
            "target": state["target"],
            "overs_simulated": len(timeline),
            "timeline": timeline,
        }
