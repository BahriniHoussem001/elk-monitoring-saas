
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
