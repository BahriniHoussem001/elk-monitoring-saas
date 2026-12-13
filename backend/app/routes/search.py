
import csv
import io
from datetime import datetime

from flask import Response
from flask_smorest import Blueprint, abort
from marshmallow import Schema, fields, validate
from app.services.search_history_service import save_search_history
from app.services.search_history_service import get_recent_searches
from flask import current_app
from pymongo.errors import PyMongoError
from app.services.search_service import (
    EXPORT_FIELDS,
    export_logs,
    search_logs,
    search_logs_cursor,
)
from redis.exceptions import RedisError

from app.services.redis_service import (
    get_cached_search,
    cache_search_result,
)


search_bp = Blueprint(
    "Search",
    __name__,
    url_prefix="/api/logs",
    description="Recherche, filtrage et exportation des logs",
)


# ============================================================
# SCHEMAS : RECHERCHE CLASSIQUE
# ============================================================

class SearchQuerySchema(Schema):
    page = fields.Integer(
        load_default=1,
        validate=validate.Range(min=1),
    )

    per_page = fields.Integer(
        load_default=50,
        validate=validate.Range(min=1, max=100),
    )

    q = fields.String(load_default=None)

    level = fields.String(
        load_default=None,
        validate=validate.OneOf([
            "INFO",
            "WARNING",
            "ERROR",
            "CRITICAL",
        ]),
    )

    service = fields.String(load_default=None)

    status_code = fields.Integer(
        load_default=None,
        validate=validate.Range(min=100, max=599),
    )

    start_date = fields.String(load_default=None)
    end_date = fields.String(load_default=None)


class SearchResponseSchema(Schema):
    total = fields.Integer()
    page = fields.Integer()
    per_page = fields.Integer()

    results = fields.List(
        fields.Dict(
            keys=fields.String(),
            values=fields.Raw(),
        )
    )


# ============================================================
# SCHEMAS : PAGINATION PAR CURSEUR
# ============================================================

class CursorQuerySchema(Schema):
    per_page = fields.Integer(
        load_default=5,
        validate=validate.Range(min=1, max=100),
    )

    cursor = fields.String(
        load_default=None,
        allow_none=True,
    )

    q = fields.String(load_default=None)

    level = fields.String(
        load_default=None,
        validate=validate.OneOf([
            "INFO",
            "WARNING",
            "ERROR",
            "CRITICAL",
        ]),
    )

    service = fields.String(load_default=None)

    status_code = fields.Integer(
        load_default=None,
        validate=validate.Range(min=100, max=599),
    )

    start_date = fields.String(load_default=None)
    end_date = fields.String(load_default=None)


class CursorResponseSchema(Schema):
    total = fields.Integer()
    count = fields.Integer()

    results = fields.List(
        fields.Dict(
            keys=fields.String(),
            values=fields.Raw(),
        )
    )

    next_cursor = fields.String(
        allow_none=True,
    )


# ============================================================
# VALIDATION DES DATES
# ============================================================

def parse_date(value):
    """Valider une date ISO 8601 avec fuseau horaire."""

    if not value:
        return None

    try:
        parsed = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

        if parsed.tzinfo is None:
            raise ValueError("Fuseau horaire manquant")

        return parsed

    except ValueError:
        abort(
            422,
            message=(
                "Date invalide. "
                "Utiliser ISO 8601 avec fuseau horaire."
            ),
        )


def validate_date_range(start_date, end_date):
    """Vérifier les dates et leur ordre."""

    start = parse_date(start_date)
    end = parse_date(end_date)

    if start and end and start > end:
        abort(
            422,
            message="La date de début doit précéder la date de fin.",
        )


# ============================================================
# ROUTE 1 : RECHERCHE ET PAGINATION CLASSIQUE
# GET /api/logs/
# ============================================================

@search_bp.route("/", methods=["GET"])
@search_bp.arguments(SearchQuerySchema, location="query")
@search_bp.response(200, SearchResponseSchema)

def list_logs(args):
    """Rechercher les logs avec cache Redis et historique MongoDB."""

    validate_date_range(
        args.get("start_date"),
        args.get("end_date"),
    )

    # Paramètres utilisés pour identifier la recherche en cache.
    cache_params = {
        "page": args["page"],
        "per_page": args["per_page"],
        "q": args.get("q"),
        "level": args.get("level"),
        "service": args.get("service"),
        "status_code": args.get("status_code"),
        "start_date": args.get("start_date"),
        "end_date": args.get("end_date"),
    }

    result = None

    # 1. Chercher d'abord dans Redis.
    try:
        result = get_cached_search(cache_params)
    except (RedisError, ValueError, TypeError):
        current_app.logger.warning(
            "Cache Redis indisponible ou invalide.",
            exc_info=True,
        )

    # 2. Si aucun résultat dans Redis, interroger Elasticsearch.
    if result is None:
        result = search_logs(**cache_params)

        # 3. Conserver les résultats dans Redis.
        try:
            cache_search_result(cache_params, result)
        except (RedisError, ValueError, TypeError):
            current_app.logger.warning(
                "Impossible d'enregistrer le cache Redis.",
                exc_info=True,
            )

    # 4. Enregistrer l'historique dans MongoDB.
    history_filters = {
        key: value
        for key, value in cache_params.items()
        if key not in ("page", "per_page")
    }

    try:
        save_search_history(
            filters=history_filters,
            total_results=result["total"],
        )
    except PyMongoError:
        current_app.logger.warning(
            "Historique MongoDB indisponible.",
            exc_info=True,
        )

    return result



   



# ============================================================
# ROUTE 2 : EXPORT CSV
# GET /api/logs/export
# ============================================================

@search_bp.route("/export", methods=["GET"])
@search_bp.arguments(SearchQuerySchema, location="query")
def export_logs_csv(args):
    """Exporter les logs filtrés au format CSV."""

    validate_date_range(
        args.get("start_date"),
        args.get("end_date"),
    )

    try:
        records = export_logs(
            q=args.get("q"),
            level=args.get("level"),
            service=args.get("service"),
            status_code=args.get("status_code"),
            start_date=args.get("start_date"),
            end_date=args.get("end_date"),
        )

    except ValueError as error:
        abort(422, message=str(error))

    output = io.StringIO(newline="")

    writer = csv.DictWriter(
        output,
        fieldnames=EXPORT_FIELDS,
    )

    writer.writeheader()
    writer.writerows(records)

    csv_content = output.getvalue().encode("utf-8-sig")

    return Response(
        csv_content,
        mimetype="text/csv",
        headers={
            "Content-Disposition": (
                'attachment; filename="logs_export.csv"'
            ),
        },
    )


# ============================================================
# ROUTE 3 : PAGINATION STABLE PAR CURSEUR
# GET /api/logs/cursor
# ============================================================

@search_bp.route("/cursor", methods=["GET"])
@search_bp.arguments(CursorQuerySchema, location="query")
@search_bp.response(200, CursorResponseSchema)
def list_logs_cursor(args):
    """Consulter les logs avec PIT et search_after."""

    validate_date_range(
        args.get("start_date"),
        args.get("end_date"),
    )

    try:
        return search_logs_cursor(
            per_page=args["per_page"],
            cursor=args.get("cursor"),
            q=args.get("q"),
            level=args.get("level"),
            service=args.get("service"),
            status_code=args.get("status_code"),
            start_date=args.get("start_date"),
            end_date=args.get("end_date"),
        )

    except (ValueError, KeyError, TypeError):
        abort(
            422,
            message="Curseur de pagination invalide.",
        )

# ============================================================
# SCHEMAS : HISTORIQUE DES RECHERCHES
# ============================================================

class SearchHistoryQuerySchema(Schema):
    limit = fields.Integer(
        load_default=20,
        validate=validate.Range(min=1, max=100),
    )


class SearchHistoryItemSchema(Schema):
    filters = fields.Dict(
        keys=fields.String(),
        values=fields.Raw(),
    )
    total_results = fields.Integer()
    created_at = fields.DateTime()


class SearchHistoryResponseSchema(Schema):
    count = fields.Integer()
    results = fields.List(
        fields.Nested(SearchHistoryItemSchema)
    )


# ============================================================
# ROUTE 4 : HISTORIQUE DES RECHERCHES
# GET /api/logs/history
# ============================================================

@search_bp.route("/history", methods=["GET"])
@search_bp.arguments(SearchHistoryQuerySchema, location="query")
@search_bp.response(200, SearchHistoryResponseSchema)
def list_search_history(args):
    """Consulter les recherches récemment effectuées."""

    history = get_recent_searches(limit=args["limit"])

    return {
        "count": len(history),
        "results": history,
    }

