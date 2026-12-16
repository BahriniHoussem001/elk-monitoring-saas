
import csv
import hashlib
import io
import json
import math
import os
import uuid
from pathlib import Path

from flask import current_app, request
from flask_smorest import Blueprint, abort
from flask_smorest.fields import Upload
from marshmallow import Schema, fields
from pymongo.errors import DuplicateKeyError, PyMongoError

from elasticsearch import Elasticsearch, ApiError, TransportError
from marshmallow import validate
from app.services.upload_service import get_upload_history

from app.services.upload_service import (
    find_existing_upload,
    save_upload_metadata,
    get_upload_collection,
)


uploads_bp = Blueprint(
    "Uploads",
    __name__,
    url_prefix="/api/uploads",
    description="Validation et importation des fichiers de logs",
)

ALLOWED_EXTENSIONS = {"csv", "json", "txt"}
MAX_FILE_SIZE = 100 * 1024 * 1024

REQUIRED_FIELDS = {
    "timestamp",
    "level",
    "service",
    "endpoint",
    "status_code",
    "response_time_ms",
    "user_id",
}


class UploadSchema(Schema):
    file = Upload(required=True)


class PreviewResponseSchema(Schema):
    filename = fields.String()
    format = fields.String()
    size_bytes = fields.Integer()
    sha256 = fields.String()
    preview = fields.List(fields.Raw())


class ConfirmResponseSchema(Schema):
    message = fields.String()
    upload_id = fields.String()
    filename = fields.String()
    status = fields.String()

class UploadStatusResponseSchema(Schema):
    upload_id = fields.String()
    filename = fields.String()
    expected_count = fields.Integer(allow_none=True)
    indexed_count = fields.Integer()
    status = fields.String()


def validate_file(uploaded_file):
    """Valider un fichier progressivement sans tout charger en RAM."""

    filename = Path(uploaded_file.filename or "").name

    if not filename:
        abort(400, message="Nom du fichier manquant.")

    extension = Path(filename).suffix.lower().lstrip(".")

    if extension not in ALLOWED_EXTENSIONS:
        abort(400, message="Format non autorise.")

    stream = uploaded_file.stream
    digest = hashlib.sha256()
    size = 0

    try:
        stream.seek(0)

        while True:
            chunk = stream.read(64 * 1024)
            if not chunk:
                break

            size += len(chunk)

            if size > MAX_FILE_SIZE:
                abort(413, message="Taille maximale : 100 Mio.")

            digest.update(chunk)

        if size == 0:
            abort(400, message="Le fichier est vide.")

        stream.seek(0)

        reader = io.TextIOWrapper(
            stream,
            encoding="utf-8-sig",
            newline=""
        )

        preview = []
        count = 0

        def add_record(record):
            nonlocal count
            count += 1
            if len(preview) < 10:
                preview.append(record)

        try:
            if extension == "csv":
                rows = csv.DictReader(reader, strict=True)

                if not rows.fieldnames:
                    abort(400, message="En-tete CSV manquant.")

                if not REQUIRED_FIELDS.issubset(rows.fieldnames):
                    abort(400, message="Colonnes CSV manquantes.")

                if not ({"message", "log_message"} & set(rows.fieldnames)):
                    abort(400, message="Colonne message manquante.")

                for row in rows:
                    if None in row or any(
                        value is None or not str(value).strip()
                        for value in row.values()
                    ):
                        abort(400, message="Ligne CSV incomplete.")

                    int(row["status_code"])
                    response_time = float(row["response_time_ms"])

                    if not math.isfinite(response_time):
                        abort(400, message="Temps de reponse invalide.")

                    add_record(row)

            elif extension == "json":
                for line in reader:
                    if not line.strip():
                        continue

                    record = json.loads(line)

                    if not isinstance(record, dict):
                        abort(400, message="Objet JSON attendu.")

                    if not REQUIRED_FIELDS.issubset(record):
                        abort(400, message="Champs JSON manquants.")

                    if not ("message" in record or "log_message" in record):
                        abort(400, message="Message JSON manquant.")

                    add_record(record)

            else:
                from datetime import datetime

                allowed_levels = {
                    "INFO", "WARNING", "ERROR", "CRITICAL"
                }

                for line_number, line in enumerate(reader, start=1):
                    if not line.strip():
                        continue

                    parts = [part.strip() for part in line.split("|", 7)]

                    if len(parts) != 8 or not all(parts):
                        abort(
                            400,
                            message=(
                                f"Ligne {line_number} : "
                                "8 champs obligatoires attendus."
                            )
                        )

                    (
                        timestamp, level, service, endpoint,
                        status_code, response_time_ms,
                        user_id, message
                    ) = parts

                    if level not in allowed_levels:
                        abort(
                            400,
                            message=f"Ligne {line_number} : niveau invalide."
                        )

                    try:
                        datetime.fromisoformat(
                            timestamp.replace("Z", "+00:00")
                        )
                        code = int(status_code)
                        response_time = float(response_time_ms)

                        if not 100 <= code <= 599:
                            raise ValueError()

                        if not math.isfinite(response_time) or response_time < 0:
                            raise ValueError()

                    except ValueError:
                        abort(
                            400,
                            message=(
                                f"Ligne {line_number} : "
                                "date, code HTTP ou temps de reponse invalide."
                            )
                        )

                    add_record({
                        "timestamp": timestamp,
                        "level": level,
                        "service": service,
                        "endpoint": endpoint,
                        "status_code": code,
                        "response_time_ms": response_time,
                        "user_id": user_id,
                        "message": message
                    })

        except (
            csv.Error, ValueError, TypeError,
            json.JSONDecodeError, UnicodeDecodeError
        ):
            abort(400, message="Structure ou encodage du fichier invalide.")

        finally:
            reader.detach()

        if count == 0:
            abort(400, message="Aucun log trouve.")

        return {
            "filename": filename,
            "format": extension,
            "size_bytes": size,
            "sha256": digest.hexdigest(),
            "expected_count": count,
            "preview": preview
        }

    finally:
        stream.seek(0)


@uploads_bp.route("/preview", methods=["POST"])
@uploads_bp.arguments(UploadSchema, location="files")
@uploads_bp.response(200, PreviewResponseSchema)
def preview_upload(args):
    """Valider et prévisualiser sans enregistrer."""

    result = validate_file(args["file"])

    return {
        "filename": result["filename"],
        "format": result["format"],
        "size_bytes": result["size_bytes"],
        "sha256": result["sha256"],
        "preview": result["preview"],
    }


@uploads_bp.route("/confirm", methods=["POST"])
@uploads_bp.doc(parameters=[{
    "name": "sha256",
    "in": "query",
    "required": True,
    "schema": {"type": "string"},
    "description": "Empreinte SHA-256 obtenue lors de la prévisualisation",
}])
@uploads_bp.arguments(UploadSchema, location="files")
@uploads_bp.response(201, ConfirmResponseSchema)

def confirm_upload(args):
    """Confirmer un import et enregistrer son historique MongoDB."""

    expected_sha256 = request.args.get("sha256", "").lower()

    if len(expected_sha256) != 64 or any(
        char not in "0123456789abcdef"
        for char in expected_sha256
    ):
        abort(400, message="Empreinte SHA-256 invalide.")

    result = validate_file(args["file"])

    if result["sha256"] != expected_sha256:
        abort(
            400,
            message="Le fichier ne correspond pas à la prévisualisation."
        )

  

    upload_folder = current_app.config.get("UPLOAD_FOLDER")

    if not upload_folder:
        abort(500, message="Dossier d'importation non configuré.")

    # 1. Vérifier si le fichier existe déjà dans MongoDB.
    try:
        existing = find_existing_upload(result["sha256"])
    except PyMongoError:
        current_app.logger.exception("Erreur MongoDB")
        abort(503, message="MongoDB indisponible.")

    if existing:
        abort(
            409,
            message="Ce fichier a déjà été importé."
        )

    # 2. Préparer un nom unique.
    upload_id = uuid.uuid4().hex
    stored_filename = f"{upload_id}.{result['format']}"

    destination = Path(upload_folder)
    destination.mkdir(parents=True, exist_ok=True)

    final_path = destination / stored_filename
    temporary_path = destination / f"{stored_filename}.part"

    # 3. Écrire dans un fichier temporaire.
    try:
        with open(temporary_path, "xb") as output:
            source_stream = args["file"].stream
            source_stream.seek(0)
            written_digest = hashlib.sha256()
            written_size = 0

            while True:
                chunk = source_stream.read(64 * 1024)
                if not chunk:
                    break

                output.write(chunk)
                written_digest.update(chunk)
                written_size += len(chunk)
    except OSError:
        current_app.logger.exception("Erreur écriture fichier")
        abort(500, message="Impossible de préparer le fichier.")

    if (
        written_size != result["size_bytes"]
        or written_digest.hexdigest() != result["sha256"]
    ):
        temporary_path.unlink(missing_ok=True)
        abort(409, message="Le fichier a change pendant la confirmation.")

    # 4. Enregistrer les métadonnées dans MongoDB.
    try:
        save_upload_metadata(
            upload_id=upload_id,
            original_filename=result["filename"],
            stored_filename=stored_filename,
            sha256=result["sha256"],
            file_format=result["format"],
            size_bytes=result["size_bytes"],
            expected_count=result["expected_count"],
        )

    except DuplicateKeyError:
        temporary_path.unlink(missing_ok=True)
        abort(
            409,
            message="Ce fichier a déjà été importé."
        )

    except PyMongoError:
        temporary_path.unlink(missing_ok=True)
        current_app.logger.exception("Erreur MongoDB")
        abort(503, message="Enregistrement MongoDB impossible.")

    # 5. Publier le fichier pour Logstash.
    try:
        os.replace(temporary_path, final_path)

    except OSError:
        current_app.logger.exception("Erreur publication fichier")

        # Annuler les métadonnées si la publication échoue.
        try:
            get_upload_collection().delete_one(
                {"upload_id": upload_id}
            )
        except PyMongoError:
            current_app.logger.exception(
                "Nettoyage MongoDB impossible"
            )

        temporary_path.unlink(missing_ok=True)

        abort(500, message="Impossible de publier le fichier.")

    return {
        "message": "Importation confirmée et enregistrée dans MongoDB.",
        "upload_id": upload_id,
        "filename": stored_filename,
        "status": "saved",
    }

@uploads_bp.route("/<string:upload_id>/status", methods=["GET"])
@uploads_bp.response(200, UploadStatusResponseSchema)
def get_upload_status(upload_id):
    """Vérifier le statut d'indexation d'un fichier."""

    # 1. Rechercher l'importation dans MongoDB.
    try:
        collection = get_upload_collection()
        upload = collection.find_one({"upload_id": upload_id})

    except PyMongoError:
        current_app.logger.exception("Erreur MongoDB")
        abort(503, message="MongoDB indisponible.")

    if upload is None:
        abort(404, message="Importation introuvable.")

    # 2. Vérifier les documents dans Elasticsearch.
    elasticsearch_url = current_app.config["ELASTICSEARCH_URL"]

    es = Elasticsearch(elasticsearch_url)

    source_file = (
        "/usr/share/logstash/uploads/"
        + upload["stored_filename"]
    )

    try:
        response = es.count(
            index="logs-*",
            query={
                "term": {
                    "source_file": source_file
                }
            }
        )

        indexed_count = response["count"]

    except (ApiError, TransportError):
        current_app.logger.exception("Erreur Elasticsearch")
        abort(503, message="Erreur de communication avec Elasticsearch.")

    # 3. Comparer le nombre attendu avec le nombre trouvé.
    expected_count = upload.get("expected_count")

    if expected_count is None:
        status = "unknown"

    elif indexed_count == expected_count:
        status = "indexed"

    elif indexed_count == 0:
        status = "saved"

    elif indexed_count < expected_count:
        status = "indexing"

    else:
        status = "count_mismatch"

    # 4. Mettre à jour MongoDB.
    try:
        collection.update_one(
            {"upload_id": upload_id},
            {
                "$set": {
                    "status": status,
                    "indexed_count": indexed_count,
                }
            }
        )

    except PyMongoError:
        current_app.logger.exception("Erreur mise à jour MongoDB")
        abort(503, message="Mise à jour MongoDB impossible.")

    return {
        "upload_id": upload_id,
        "filename": upload["stored_filename"],
        "expected_count": expected_count,
        "indexed_count": indexed_count,
        "status": status,
    }

# ============================================================
# HISTORIQUE DES IMPORTATIONS
# ============================================================

class UploadHistoryQuerySchema(Schema):
    page = fields.Integer(
        load_default=1,
        validate=validate.Range(min=1),
    )

    per_page = fields.Integer(
        load_default=10,
        validate=validate.Range(min=1, max=100),
    )

    status = fields.String(
        validate=validate.OneOf([
            "saved",
            "indexing",
            "indexed",
            "count_mismatch",
            "unknown",
        ])
    )

    date_from = fields.Date()
    date_to = fields.Date()

    sort_order = fields.String(
        load_default="desc",
        validate=validate.OneOf(["asc", "desc"]),
    )


class UploadHistoryItemSchema(Schema):
    upload_id = fields.String()
    filename = fields.String()
    format = fields.String()
    size_bytes = fields.Integer()
    created_at = fields.String(allow_none=True)
    status = fields.String()
    expected_count = fields.Integer(allow_none=True)
    indexed_count = fields.Integer()


class UploadHistoryResponseSchema(Schema):
    page = fields.Integer()
    per_page = fields.Integer()
    total = fields.Integer()
    total_pages = fields.Integer()
    results = fields.List(
        fields.Nested(UploadHistoryItemSchema)
    )


# ============================================================
# GET /api/uploads/history
# ============================================================

@uploads_bp.route("/history", methods=["GET"])
@uploads_bp.arguments(
    UploadHistoryQuerySchema,
    location="query",
)
@uploads_bp.response(200, UploadHistoryResponseSchema)
def upload_history(args):
    """Consulter les imports avec filtres et pagination."""

    date_from = args.get("date_from")
    date_to = args.get("date_to")

    if date_from and date_to and date_from > date_to:
        abort(
            400,
            message=(
                "La date de début doit être "
                "antérieure ou égale à la date de fin."
            ),
        )

    return get_upload_history(
        page=args["page"],
        per_page=args["per_page"],
        status=args.get("status"),
        date_from=date_from,
        date_to=date_to,
        sort_order=args["sort_order"],
    )


