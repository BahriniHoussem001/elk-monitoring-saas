
from flask import Flask
from flask_smorest import Api

from app.config import Config
from app.routes.health import health_bp


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    api = Api(app)

    # Enregistre les routes et leur documentation OpenAPI
    api.register_blueprint(health_bp)

    return app
