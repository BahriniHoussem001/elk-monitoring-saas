

from flask import current_app, g
from pymongo import MongoClient


def get_mongo_database():
    """Récupérer la base MongoDB pour la requête courante."""

    if "mongo_client" not in g:
        g.mongo_client = MongoClient(
            current_app.config["MONGO_URI"],
            serverSelectionTimeoutMS=3000,
        )

    return g.mongo_client["elk_monitoring"]


def close_mongo_connection(error=None):
    """Fermer le client MongoDB après la requête."""

    client = g.pop("mongo_client", None)

    if client is not None:
        client.close()
