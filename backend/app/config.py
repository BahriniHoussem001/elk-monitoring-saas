
import os


class Config:
    ELASTICSEARCH_URL = os.getenv(
        "ELASTICSEARCH_URL",
        "http://elasticsearch:9200"
    )

    MONGO_URI = os.getenv(
        "MONGO_URI",
        "mongodb://mongodb:27017/"
    )

    REDIS_HOST = os.getenv("REDIS_HOST", "redis")

    UPLOAD_FOLDER = os.getenv(
        "UPLOAD_FOLDER",
        "/app/uploads"
    )

    # Documentation Swagger / OpenAPI
    API_TITLE = "ELK Monitoring SaaS API"
    API_VERSION = "1.0.0"
    OPENAPI_VERSION = "3.0.3"

    OPENAPI_URL_PREFIX = "/"
    OPENAPI_JSON_PATH = "openapi.json"

    OPENAPI_SWAGGER_UI_PATH = "/swagger"
    OPENAPI_SWAGGER_UI_URL = (
        "https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/"
    )

