"""Worker de surveillance périodique des règles d'alerte."""

import argparse
import os
import signal
import time

from app import create_app
from app.services.alert_engine import (
    evaluate_rule,
    mongo_collections,
)
from app.services.alert_delivery import evaluate_rule_with_notifications
from app.services.alert_retry import retry_due_notifications
from app.services.alert_escalation import escalate_due_incidents
from app.services.alert_escalation import notify_due_escalations

INTERVAL_SECONDS = max(
    5,
    int(os.getenv("ALERT_CHECK_INTERVAL_SECONDS", "30")),
)

running = True


def stop_worker(signum, frame):
    global running
    running = False
    print(
        f"[ALERT WORKER] Signal {signum}, arret demande.",
        flush=True,
    )



def check_rules():
    """Evaluer les regles, les notifications et les escalades."""

    app = create_app()
    failures = 0
    checked = 0

    with app.app_context():
        client, rules, _ = mongo_collections()

        try:
            active_rules = list(
                rules.find({"enabled": True})
            )
        finally:
            client.close()

        print(
            f"[ALERT WORKER] {len(active_rules)} "
            "regle(s) active(s).",
            flush=True,
        )

        # 1. Evaluation des regles actives
        for rule in active_rules:
            try:
                result = evaluate_rule_with_notifications(
                    rule,
                    dry_run=False,
                )
                checked += 1

                print(
                    "[ALERT WORKER]",
                    rule["name"],
                    "| triggered:",
                    result["triggered"],
                    "| matched:",
                    result["matched_logs"],
                    "| reason:",
                    result.get("reason", "none"),
                    flush=True,
                )

            except Exception:
                failures += 1
                app.logger.exception(
                    "Echec de la regle %s",
                    rule.get("name"),
                )

        # 2. Retry des notifications en echec
        try:
            retry_due_notifications()

        except Exception:
            failures += 1
            app.logger.exception(
                "Echec du retry des notifications"
            )

        # 3. Escalade automatique des incidents

        # 4. Notifications des escalades
        try:
            notification_stats = notify_due_escalations()

            if notification_stats["sent"]:
                print(
                    "[ALERT WORKER] Notifications d'escalade :",
                    notification_stats["sent"],
                    "envoyee(s).",
                    flush=True,
                )

        except Exception:
            failures += 1
            app.logger.exception(
                "Echec des notifications d'escalade"
            )


        # 4. Resume du cycle
        print(
            f"[ALERT WORKER] Cycle termine : "
            f"{checked} regle(s) evaluee(s), "
            f"{failures} echec(s).",
            flush=True,
        )

    return failures == 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--once",
        action="store_true",
        help="Executer un seul cycle puis quitter",
    )
    args = parser.parse_args()

    if args.once:
        return 0 if check_rules() else 1

    signal.signal(signal.SIGTERM, stop_worker)
    signal.signal(signal.SIGINT, stop_worker)

    print(
        "[ALERT WORKER] Surveillance active, "
        f"intervalle {INTERVAL_SECONDS} secondes.",
        flush=True,
    )

    while running:
        try:
            check_rules()
        except Exception:
            print(
                "[ALERT WORKER] Erreur de cycle, "
                "nouvelle tentative au prochain passage.",
                flush=True,
            )
            import traceback
            traceback.print_exc()

        for _ in range(INTERVAL_SECONDS):
            if not running:
                break
            time.sleep(1)

    print("[ALERT WORKER] Arret propre.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
