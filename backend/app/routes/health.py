
from flask_smorest import Blueprint
from marshmallow import Schema, fields

health_bp = Blueprint(
    "Health",
    __name__,
    description="Informations et état du backend"
)


class HomeResponseSchema(Schema):
    application = fields.String()
    message = fields.String()
    status = fields.String()


class HealthResponseSchema(Schema):
    service = fields.String()
    status = fields.String()


@health_bp.route("/")
@health_bp.response(200, HomeResponseSchema)
def home():
    """Informations générales de l'application."""
    return {
        "application": "ELK Monitoring SaaS",
        "message": "Backend Flask opérationnel",
        "status": "running"
    }


@health_bp.route("/health")
@health_bp.response(200, HealthResponseSchema)
def health():
    """Vérifier la disponibilité du backend Flask."""
    return {
        "service": "webapp",
        "status": "healthy"
    }
