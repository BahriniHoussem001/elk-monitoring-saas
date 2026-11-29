
import csv
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

random.seed(42)

OUTPUT = Path(__file__).resolve().parents[1] / "data" / "uploads"
OUTPUT.mkdir(parents=True, exist_ok=True)

services = [
    ("auth-service", "/api/login"),
    ("payment-api", "/api/payments"),
    ("user-api", "/api/users"),
    ("database-service", "/api/data"),
]

records = []
now = datetime.now(timezone.utc)

for i in range(100):
    service, endpoint = random.choice(services)
    level = random.choices(
        ["INFO", "WARNING", "ERROR", "CRITICAL"],
        weights=[65, 20, 12, 3],
    )[0]

    status_code = {
        "INFO": 200,
        "WARNING": 429,
        "ERROR": 500,
        "CRITICAL": 503,
    }[level]

    records.append({
        "timestamp": (
            now - timedelta(minutes=random.randint(0, 1440))
        ).isoformat(),
        "level": level,
        "service": service,
        "endpoint": endpoint,
        "status_code": status_code,
        "response_time_ms": round(random.uniform(20, 3500), 2),
        "user_id": f"user_{random.randint(1, 30)}",
        "message": f"{service} returned HTTP {status_code}",
    })

# JSON Lines : un événement JSON par ligne
json_path = OUTPUT / "saas_logs.json"
with json_path.open("w", encoding="utf-8") as file:
    for record in records:
        file.write(json.dumps(record, ensure_ascii=False) + "\n")

# CSV : même structure, avec log_message pour le pipeline
csv_path = OUTPUT / "saas_logs.csv"
columns = [
    "timestamp", "level", "service", "endpoint",
    "status_code", "response_time_ms", "user_id",
    "log_message",
]

with csv_path.open("w", newline="", encoding="utf-8") as file:
    writer = csv.DictWriter(file, fieldnames=columns)
    writer.writeheader()

    for record in records:
        csv_record = record.copy()
        csv_record["log_message"] = csv_record.pop("message")
        writer.writerow(csv_record)

print(f"100 logs générés dans {json_path}")
print(f"100 logs générés dans {csv_path}")
print("Total attendu pour le premier test : 200 événements")
