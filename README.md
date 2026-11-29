# ELK Monitoring SaaS

Mini-projet : Application de monitoring et d'analyse
de logs avec ELK, NoSQL et interface web.

## Scénario
D — Application Web SaaS

## Technologies
- Elasticsearch
- Logstash
- Kibana
- Flask
- MongoDB
- Redis
- Docker Compose

## Organisation du projet
Phase 1 : Analyse et conception
Phase 2 : Infrastructure
Phase 3 : Pipeline ELK
Phase 4 : Backend et NoSQL
Phase 5 : Frontend
Phase 6 : Visualisation et fonctionnalités avancées
Phase 7 : Tests et validation
Phase 8 : Documentation et livraison

## Gestion du projet
- GitHub : versionnement du code et des documents
- Jira : suivi des tâches et de l'avancement

## Infrastructure — Sprint 2

### Objectif

Mettre en place une infrastructure Docker permettant de centraliser, traiter, indexer et consulter les logs techniques d'une application SaaS simulée.

### Technologies utilisées

- Docker Desktop avec WSL2 (environnement Linux)
- Elasticsearch 8.19.26
- Logstash 8.19.26
- Kibana 8.19.26
- MongoDB 7
- Redis 7
- Python 3.12 et Flask 3

### Services Docker

| Service | Fonction | Accès |
|---|---|---|
| Elasticsearch | Indexation et recherche | http://localhost:9200 |
| Logstash | Lecture et transformation CSV/JSON | Interne à Docker |
| Kibana | Consultation des logs | http://localhost:5602 |
| MongoDB | Stockage des métadonnées | Interne à Docker |
| Redis | Cache | Interne à Docker |
| Flask | Backend web minimal | http://localhost:8000 |

### Démarrage de l'infrastructure

Prérequis : Docker Desktop en cours d'exécution et Docker Compose disponible.

Depuis la racine du projet :

```bash
docker compose up -d --build
```

Vérifier les conteneurs :

```bash
docker compose ps
```

### Génération des logs SaaS

Exécuter :

```bash
python scripts/generate_logs.py
```

Le script génère 100 événements simulés, enregistrés en deux formats :

- `data/uploads/saas_logs.csv` : 100 entrées et un en-tête.
- `data/uploads/saas_logs.json` : 100 entrées JSON Lines.

Les fichiers sont lus par Logstash et indexés dans Elasticsearch.

### Vérifications

**Elasticsearch**

```bash
curl http://localhost:9200/
curl "http://localhost:9200/_cat/indices/logs-*?v"
curl "http://localhost:9200/logs-*/_count"
```

**MongoDB**

```bash
docker compose exec mongodb mongosh --quiet --eval "db.adminCommand('ping')"
```

**Redis**

```bash
docker compose exec redis redis-cli ping
```

**Flask**

```bash
curl http://localhost:8000/health
```

**Kibana**

Ouvrir `http://localhost:5602` et consulter les documents dans Discover.

### Résultats du Sprint 2

- Six services Docker démarrés simultanément.
- Elasticsearch et Logstash fonctionnels.
- 200 documents indexés : 100 CSV et 100 JSON.
- Index `logs-2026.11` en état `green`.
- Visualisation des documents dans Kibana Discover.
- MongoDB et Redis opérationnels.
- Backend Flask accessible et endpoint `/health` fonctionnel.

### Limites actuelles

Le backend Flask est encore minimal. Les fonctionnalités d'import, de recherche, d'export CSV et d'intégration applicative de MongoDB et Redis seront développées pendant le Sprint 3.

Les trois visualisations analytiques et le dashboard Kibana complet seront également réalisés au Sprint 3.

La configuration actuelle est destinée uniquement au développement local. Elle ne constitue pas un déploiement sécurisé pour la production.