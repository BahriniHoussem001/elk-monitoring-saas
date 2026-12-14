from flask_smorest import Blueprint
from marshmallow import Schema, fields, validate

from app.services.dashboard_service import get_dashboard_summary

from app.services.dashboard_service import (
    get_dashboard_summary,
    get_recent_imports,
)
from app.services.dashboard_service import (
    get_dashboard_summary,
    get_recent_imports,
    get_dashboard_charts,
)
from app.services.service_health_service import get_services_health

dashboard_bp = Blueprint(
    "Dashboard",
    __name__,
    url_prefix="/api/dashboard",
    description="Statistiques du Dashboard ELK Monitoring SaaS",
)


class DashboardSummarySchema(Schema):
    total_logs = fields.Integer()
    today_logs = fields.Integer()
    error_logs = fields.Integer()
    imported_files = fields.Integer()
    generated_at = fields.String()


@dashboard_bp.route("/summary", methods=["GET"])
@dashboard_bp.response(200, DashboardSummarySchema)
def dashboard_summary():
    """Récupérer les quatre indicateurs réels du Dashboard."""

    return get_dashboard_summary()

# ============================================================
# SCHEMAS : IMPORTS RECENTS
# ============================================================

class RecentImportsQuerySchema(Schema):
    limit = fields.Integer(
        load_default=5,
        validate=validate.Range(min=1, max=20),
    )


class RecentImportItemSchema(Schema):
    upload_id = fields.String()
    filename = fields.String()
    format = fields.String()
    logs = fields.Integer()
    status = fields.String()
    created_at = fields.String(allow_none=True)


class RecentImportsResponseSchema(Schema):
    count = fields.Integer()
    results = fields.List(
        fields.Nested(RecentImportItemSchema)
    )


# ============================================================
# GET /api/dashboard/recent-imports
# ============================================================

@dashboard_bp.route("/recent-imports", methods=["GET"])
@dashboard_bp.arguments(RecentImportsQuerySchema, location="query")
@dashboard_bp.response(200, RecentImportsResponseSchema)
def dashboard_recent_imports(args):
    """Consulter les derniers fichiers importés."""

    return get_recent_imports(limit=args["limit"])

# ============================================================
# SCHEMAS : GRAPHIQUES DASHBOARD
# ============================================================

class DashboardChartItemSchema(Schema):
    date = fields.String()
    total_logs = fields.Integer()
    average_response_ms = fields.Float(allow_none=True)
    http_5xx = fields.Integer()
    unique_users = fields.Integer()


class DashboardChartsResponseSchema(Schema):
    granularity = fields.String()
    timezone = fields.String()
    count = fields.Integer()
    results = fields.List(
        fields.Nested(DashboardChartItemSchema)
    )


# ============================================================
# GET /api/dashboard/charts
# ============================================================

@dashboard_bp.route("/charts", methods=["GET"])
@dashboard_bp.response(200, DashboardChartsResponseSchema)
def dashboard_charts():
    """Statistiques quotidiennes réelles des logs."""

    return get_dashboard_charts()

# ============================================================
# SCHEMAS : ETAT DES SERVICES
# ============================================================

class ServiceHealthItemSchema(Schema):
    name = fields.String()
    status = fields.String()
    detail = fields.String()


class ServicesHealthResponseSchema(Schema):
    count = fields.Integer()
    services = fields.List(
        fields.Nested(ServiceHealthItemSchema)
    )


# ============================================================
# GET /api/dashboard/services
# ============================================================

@dashboard_bp.route("/services", methods=["GET"])
@dashboard_bp.response(200, ServicesHealthResponseSchema)
def dashboard_services():
    """Consulter l'état réel des six services."""

    return get_services_health()
