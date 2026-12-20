from app.routes.alerts import alerts_bp

from flask import Flask
from flask_smorest import Api


from app.config import Config
from app.routes.health import health_bp
from app.routes.uploads import uploads_bp
from app.routes.search import search_bp
from app.services.mongo_service import close_mongo_connection
from app.routes.dashboard import dashboard_bp
from app.routes.anomalies import anomalies_bp



def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    api = Api(app)
    api.register_blueprint(uploads_bp)

    # Enregistre les routes et leur documentation OpenAPI
    api.register_blueprint(health_bp)
    api.register_blueprint(search_bp)
    app.teardown_appcontext(close_mongo_connection)
    api.register_blueprint(dashboard_bp)
    

    api.register_blueprint(alerts_bp)
    app.register_blueprint(anomalies_bp)
    return app
