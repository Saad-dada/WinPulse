from flask import Flask

from .artifacts import ArtifactStore
from .engine import WinPulseService
from .routes import build_api_blueprint


def create_app() -> Flask:
    app = Flask(__name__, template_folder="../templates", static_folder="../static")

    store = ArtifactStore.load()
    service = WinPulseService(store)

    app.register_blueprint(build_api_blueprint(service))
    return app
