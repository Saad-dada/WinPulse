from flask import Blueprint, jsonify, render_template, request

from .config import MODEL_DIR, STRICT_MODEL_PARITY
from .engine import WinPulseService
from .live_matches import get_live_matches


def build_api_blueprint(service: WinPulseService):
    bp = Blueprint("api", __name__)

    @bp.get("/")
    def index():
        teams = sorted(set(service.store.le_batting.classes_))
        cities = sorted(set(service.store.le_city.classes_))
        return render_template("index.html", teams=teams, cities=cities)

    @bp.get("/health")
    def health():
        return jsonify(
            {
                "status": "ok",
                "model_loaded": service.store.model is not None,
                "model_version": service.store.metadata.get("version"),
                "feature_order": service.store.feature_order,
                "model_dir": str(MODEL_DIR),
                "strict_model_parity": STRICT_MODEL_PARITY,
            }
        )

    @bp.post("/predict")
    def predict():
        try:
            payload = request.get_json(force=True)
            return jsonify(service.build_predict_response(payload)), 200
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        except Exception as exc:
            return jsonify({"error": f"Prediction failed: {exc}"}), 500

    @bp.post("/simulate")
    def simulate():
        try:
            payload = request.get_json(force=True)
            return jsonify(service.build_simulate_response(payload)), 200
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        except Exception as exc:
            return jsonify({"error": f"Simulation failed: {exc}"}), 500

    @bp.post("/simulate-over-by-over")
    def simulate_over_by_over():
        try:
            payload = request.get_json(force=True)
            return jsonify(service.build_over_by_over_response(payload)), 200
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        except Exception as exc:
            return jsonify({"error": f"Simulation failed: {exc}"}), 500

    @bp.get("/live-matches")
    def live_matches():
        force_refresh = request.args.get("force", "0") == "1"
        return jsonify(get_live_matches(force_refresh=force_refresh)), 200

    return bp
