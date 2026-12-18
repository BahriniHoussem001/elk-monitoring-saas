"""Ensure Elasticsearch keyword mapping for alert Regex rules."""

from copy import deepcopy
from datetime import datetime, timezone
from uuid import uuid4

from elasticsearch import Elasticsearch

from app import create_app

TEMPLATE_NAME = "saas-logs-template"
KEYWORD_MAPPING = {
    "type": "keyword",
    "ignore_above": 8191,
}
MAX_DOCUMENTS_PER_INDEX = 20000

app = create_app()
http = app.test_client()

test_index = None
test_document = None
test_rule = None

with app.app_context():
    es = Elasticsearch(
        app.config["ELASTICSEARCH_URL"],
        request_timeout=20,
    )

    try:
        print("\n===== 2. AUDIT AVANT MODIFICATION =====")

        all_mappings = es.indices.get_mapping(index="logs-*")

        indices = {
            name: info
            for name, info in all_mappings.items()
            if name.startswith("logs-")
        }

        if not indices:
            raise RuntimeError("Aucun index logs-* trouve.")

        template_response = es.indices.get_index_template(
            name=TEMPLATE_NAME
        )

        templates = template_response.get("index_templates", [])

        if len(templates) != 1:
            raise RuntimeError(
                "Template saas-logs-template introuvable."
            )

        template = deepcopy(templates[0]["index_template"])

        if "logs-*" not in template.get("index_patterns", []):
            raise RuntimeError(
                "Le template ne couvre pas logs-*."
            )

        # Verifier tous les mappings avant toute modification.
        counts = {}

        for name, info in indices.items():
            properties = (
                info.get("mappings", {})
                .get("properties", {})
            )

            message = properties.get("message", {})

            if message.get("type") != "text":
                raise RuntimeError(
                    f"{name} : type message inattendu : "
                    f"{message.get('type')}"
                )

            count = es.count(index=name)["count"]

            if count > MAX_DOCUMENTS_PER_INDEX:
                raise RuntimeError(
                    f"{name} : {count} documents. "
                    "Mise a jour automatique limitee "
                    "pour eviter une operation trop lourde."
                )

            counts[name] = count

            print(
                f"{name} : {count} documents, "
                "message.type = text"
            )

        template_mappings = (
            template.setdefault("template", {})
            .setdefault("mappings", {})
        )

        template_properties = template_mappings.setdefault(
            "properties", {}
        )

        template_message = template_properties.setdefault(
            "message", {"type": "text"}
        )

        if template_message.get("type") != "text":
            raise RuntimeError(
                "Le champ message du template n'est pas text."
            )

        print("\n===== 3. CORRECTION DU TEMPLATE =====")

        template_message.setdefault("fields", {})[
            "keyword"
        ] = KEYWORD_MAPPING

        es.indices.put_index_template(
            name=TEMPLATE_NAME,
            body=template,
        )

        print("OK : template mis a jour")

        print("\n===== 4. CORRECTION DES INDEX EXISTANTS =====")

        for name, info in indices.items():
            message = (
                info["mappings"]["properties"]["message"]
            )

            keyword = message.get("fields", {}).get("keyword")

            if keyword is None:
                es.indices.put_mapping(
                    index=name,
                    properties={
                        "message": {
                            "type": "text",
                            "fields": {
                                "keyword": KEYWORD_MAPPING
                            },
                        }
                    },
                )

                print(
                    "OK : message.keyword ajoute dans",
                    name,
                )
            elif keyword.get("type") != "keyword":
                raise RuntimeError(
                    f"{name} : message.keyword n'est pas keyword"
                )
            else:
                print(
                    "DEJA PRESENT : message.keyword dans",
                    name,
                )

            # Reindexer uniquement si des documents avec
            # message n'ont pas encore le nouveau sous-champ.
            missing = es.count(
                index=name,
                query={
                    "bool": {
                        "filter": [
                            {"exists": {"field": "message"}}
                        ],
                        "must_not": [
                            {
                                "exists": {
                                    "field": "message.keyword"
                                }
                            }
                        ],
                    }
                },
            )["count"]

            if missing:
                result = es.update_by_query(
                    index=name,
                    query={"exists": {"field": "message"}},
                    conflicts="proceed",
                    refresh=True,
                    wait_for_completion=True,
                    request_timeout=120,
                )

                if result.get("failures"):
                    raise RuntimeError(
                        f"Echecs de mise a jour sur {name}: "
                        + str(result["failures"][:2])
                    )

                print(
                    f"OK : {result.get('updated', 0)} "
                    f"documents actualises dans {name}"
                )
            else:
                print("OK : documents deja compatibles", name)

        print("\n===== 5. TEST DU TEMPLATE FUTUR =====")

        unique = uuid4().hex[:12]
        test_index = "logs-s4-mapping-" + unique

        es.indices.create(index=test_index)

        future_mapping = es.indices.get_mapping(
            index=test_index
        )[test_index]["mappings"]["properties"]

        assert (
            future_mapping["message"]["fields"]["keyword"]["type"]
            == "keyword"
        )

        print("TEST 1/4 : futurs index compatibles")

        es.indices.delete(index=test_index)
        test_index = None

        print("\n===== 6. TEST REGEX SUR UN INDEX REEL =====")

        real_index = sorted(indices.keys())[-1]
        service = "s4-mapping-test-" + unique
        test_document = (real_index, "s4-doc-" + unique)

        es.index(
            index=real_index,
            id=test_document[1],
            document={
                "timestamp": datetime.now(
                    timezone.utc
                ).isoformat(),
                "service": service,
                "message": "Redis ConnectionError",
                "level": "ERROR",
            },
            refresh="wait_for",
        )

        print("TEST 2/4 : log temporaire indexe")

        response = http.post(
            "/api/alerts/rules",
            json={
                "name": "TEST_REGEX_MAPPING_" + unique,
                "rule_type": "regex",
                "pattern": "Redis|ConnectionError",
                "service": service,
                "threshold": 1,
                "window_minutes": 5,
                "severity": "high",
                "cooldown_minutes": 15,
                "enabled": False,
            },
        )

        assert response.status_code == 201, (
            response.get_data(as_text=True)
        )

        test_rule = response.get_json()["id"]

        response = http.post(
            f"/api/alerts/rules/{test_rule}/test"
        )

        assert response.status_code == 200, (
            response.get_data(as_text=True)
        )

        assert response.get_json()["triggered"] is True

        print("TEST 3/4 : Regex sur index reel OK")

        response = http.patch(
            f"/api/alerts/rules/{test_rule}",
            json={"pattern": "MotifAbsentXYZ"},
        )

        assert response.status_code == 200

        response = http.post(
            f"/api/alerts/rules/{test_rule}/test"
        )

        assert response.status_code == 200
        assert response.get_json()["triggered"] is False

        print("TEST 4/4 : motif absent non declenche")

        print("\nRESULTAT : 4/4 TESTS REUSSIS")

    finally:
        print("\n===== 7. NETTOYAGE DES TESTS =====")

        try:
            if test_rule:
                response = http.delete(
                    f"/api/alerts/rules/{test_rule}"
                )
                print(
                    "Regle temporaire : HTTP",
                    response.status_code,
                )

            if test_document:
                es.delete(
                    index=test_document[0],
                    id=test_document[1],
                    refresh=True,
                )
                print("Document temporaire supprime")

            if test_index:
                es.indices.delete(index=test_index)
                print("Index temporaire supprime")

        finally:
            es.close()
