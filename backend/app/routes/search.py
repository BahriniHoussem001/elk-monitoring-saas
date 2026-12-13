import csv
import io

from flask import Response
from app.services.search_service import export_logs, EXPORT_FIELDS


from datetime import datetime

from flask_smorest import Blueprint, abort
from marshmallow import Schema, fields, validate

from app.services.search_service import search_logs


search_bp = Blueprint(
    "Search",
    __name__,
    url_prefix="/api/logs",
    description="Recherche et consultation des logs"
)


class SearchQuerySchema(Schema):
    page = fields.Integer(
        load_default=1,
        validate=validate.Range(min=1)
    )

    per_page = fields.Integer(
        load_default=50,
        validate=validate.Range(min=1, max=100)
    )

    q = fields.String(load_default=None)

    level = fields.String(
        load_default=None,
        validate=validate.OneOf([
            "INFO", "WARNING", "ERROR", "CRITICAL"
        ])
    )

    service = fields.String(load_default=None)

    status_code = fields.Integer(
        load_default=None,
        validate=validate.Range(min=100, max=599)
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
            values=fields.Raw()
        )
    )


def parse_date(value):
    """Vérifier une date au format ISO 8601."""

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
            message="Date invalide. Utiliser ISO 8601 avec fuseau horaire."
        )


@search_bp.route("/", methods=["GET"])
@search_bp.arguments(SearchQuerySchema, location="query")
@search_bp.response(200, SearchResponseSchema)
def list_logs(args):
    """Rechercher des logs avec filtres et pagination."""

    start_date = parse_date(args.get("start_date"))
    end_date = parse_date(args.get("end_date"))

    if start_date and end_date and start_date > end_date:
        abort(
            422,
            message="La date de début doit précéder la date de fin."
        )

    return search_logs(
        page=args["page"],
        per_page=args["per_page"],
        q=args.get("q"),
        level=args.get("level"),
        service=args.get("service"),
        status_code=args.get("status_code"),
        start_date=args.get("start_date"),
        end_date=args.get("end_date"),
    )

@search_bp.route("/export", methods=["GET"])
@search_bp.arguments(SearchQuerySchema, location="query")
def export_logs_csv(args):
    """Exporter les logs filtrés dans un fichier CSV."""

    start_date = parse_date(args.get("start_date"))
    end_date = parse_date(args.get("end_date"))

    if start_date and end_date and start_date > end_date:
        abort(
            422,
            message="La date de début doit précéder la date de fin."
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
        fieldnames=EXPORT_FIELDS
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
            )
        },
    )

