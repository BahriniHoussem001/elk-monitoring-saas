"""Notifications externes pour les incidents ELK."""

import json
import os
import smtplib
from email.message import EmailMessage
from urllib.request import Request, urlopen
from urllib.parse import urlsplit


def _env(name, default=""):
    return os.environ.get(name, default).strip()


def _event_payload(event):
    """Donnees publiques d'un incident, sans secrets SMTP."""
    return {
        "event_id": str(event.get("id", "")),
        "rule_id": str(event.get("rule_id", "")),
        "rule_name": str(event.get("rule_name", "")),
        "severity": str(event.get("severity", "")),
        "status": str(event.get("status", "")),
        "rule_type": str(event.get("rule_type", "")),
        "matched_logs": event.get("matched_logs", 0),
        "threshold": event.get("threshold"),
        "created_at": str(event.get("created_at", "")),
    }


def send_webhook(event):
    """Envoyer une notification JSON vers le webhook configure."""
    url = _env("ALERT_WEBHOOK_URL")

    if not url:
        return "not_configured"

    parsed = urlsplit(url)

    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("ALERT_WEBHOOK_URL invalide.")

    timeout = int(_env("ALERT_WEBHOOK_TIMEOUT") or "10")
    timeout = max(1, min(timeout, 30))

    payload = {
        "event": "alert.created",
        "source": "elk-monitoring-saas",
        "incident": _event_payload(event),
    }

    body = json.dumps(
        payload, ensure_ascii=False
    ).encode("utf-8")

    request = Request(
        url,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": "ELK-Monitoring-SaaS/1.0",
        },
    )

    with urlopen(request, timeout=timeout) as response:
        status = response.status

    if status < 200 or status >= 300:
        raise RuntimeError("Webhook : statut HTTP non valide.")

    return "sent"


def send_email(event, recipients_override=None):
    """Envoyer une notification par SMTP."""
    host = _env("ALERT_SMTP_HOST")
    sender = _env("ALERT_EMAIL_FROM")
    recipients = [
        value.strip()
        for value in (
            recipients_override
            if recipients_override is not None
            else _env("ALERT_EMAIL_TO")
        ).split(",")
        if value.strip()
    ]

    if not host and not sender and not recipients:
        return "not_configured"

    if not host or not sender or not recipients:
        raise ValueError("Configuration SMTP incomplete.")

    port = int(_env("ALERT_SMTP_PORT", "587"))
    security = _env(
        "ALERT_SMTP_SECURITY", "starttls"
    ).lower()

    if security not in ("starttls", "ssl", "none"):
        raise ValueError("Mode de securite SMTP invalide.")

    username = _env("ALERT_SMTP_USER")
    password = os.environ.get("ALERT_SMTP_PASSWORD", "")

    if bool(username) != bool(password):
        raise ValueError(
            "Identifiant et mot de passe SMTP incomplets."
        )

    payload = _event_payload(event)

    message = EmailMessage()
    message["From"] = sender
    message["To"] = ", ".join(recipients)

    message["Subject"] = (
        f"[ELK Alert - Level {event.get('escalation_level', 1)}] "
        + payload["severity"].upper()
        + " - "
        + payload["rule_name"]
    )



    message.set_content(
        "Nouvel incident detecte dans ELK Monitoring SaaS.\n\n"
        + "Regle : " + payload["rule_name"] + "\n"
        + "Gravite : " + payload["severity"] + "\n"
        + "Statut : " + payload["status"] + "\n"
        + "Logs correspondants : "
        + str(payload["matched_logs"]) + "\n"
        + "Seuil : " + str(payload["threshold"]) + "\n"
        + "Date : " + payload["created_at"] + "\n"
        + "Incident ID : " + payload["event_id"] + "\n"
    )

    if security == "ssl":
        connection = smtplib.SMTP_SSL(
            host, port, timeout=10
        )
    else:
        connection = smtplib.SMTP(
            host, port, timeout=10
        )

    with connection as smtp:
        smtp.ehlo()

        if security == "starttls":
            smtp.starttls()
            smtp.ehlo()

        if username:
            smtp.login(username, password)

        smtp.send_message(message)

    return "sent"


def send_notifications(event):
    """
    Envoyer sur chaque canal configure.

    Un echec webhook ne bloque pas l'e-mail, et inversement.
    Aucune exception ni information sensible n'est exposee
    dans le resultat.
    """
    results = {}

    for channel, sender in (
        ("webhook", send_webhook),
        ("email", send_email),
    ):
        try:
            results[channel] = sender(event)
        except Exception:
            results[channel] = "failed"

    return results
