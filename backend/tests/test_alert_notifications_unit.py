"""Tests unitaires sans connexion reseau reelle."""

import importlib.util
from pathlib import Path
from unittest.mock import MagicMock, patch
import os
import json
import unittest

MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "app/services/alert_notifications.py"
)

spec = importlib.util.spec_from_file_location(
    "alert_notifications_test_module", MODULE_PATH
)
notifications = importlib.util.module_from_spec(spec)
spec.loader.exec_module(notifications)

EVENT = {
    "id": "incident-test-001",
    "rule_id": "rule-test",
    "rule_name": "Latence API",
    "severity": "high",
    "status": "active",
    "rule_type": "response_time",
    "matched_logs": 3,
    "threshold": 3000,
    "created_at": "2026-12-17T10:00:00+00:00",
}

CONFIG_KEYS = [
    "ALERT_WEBHOOK_URL",
    "ALERT_WEBHOOK_TIMEOUT",
    "ALERT_SMTP_HOST",
    "ALERT_SMTP_PORT",
    "ALERT_SMTP_SECURITY",
    "ALERT_SMTP_USER",
    "ALERT_SMTP_PASSWORD",
    "ALERT_EMAIL_FROM",
    "ALERT_EMAIL_TO",
]


class AlertNotificationsTests(unittest.TestCase):

    def setUp(self):
        self.patch_env = patch.dict(
            os.environ,
            {key: "" for key in CONFIG_KEYS},
        )
        self.patch_env.start()

    def tearDown(self):
        self.patch_env.stop()

    def test_no_channel_configured(self):
        result = notifications.send_notifications(EVENT)
        self.assertEqual(
            result,
            {"webhook": "not_configured",
             "email": "not_configured"},
        )

    def test_webhook_json_payload(self):
        os.environ["ALERT_WEBHOOK_URL"] = (
            "https://example.org/alerts"
        )

        response = MagicMock()
        response.status = 200
        response.__enter__.return_value = response

        with patch.object(
            notifications, "urlopen", return_value=response
        ) as mocked:
            result = notifications.send_webhook(EVENT)

        self.assertEqual(result, "sent")

        request = mocked.call_args.args[0]
        payload = json.loads(request.data.decode("utf-8"))

        self.assertEqual(payload["event"], "alert.created")
        self.assertEqual(
            payload["incident"]["rule_name"], "Latence API"
        )

    def test_invalid_webhook_refused(self):
        os.environ["ALERT_WEBHOOK_URL"] = "ftp://invalid"

        with self.assertRaises(ValueError):
            notifications.send_webhook(EVENT)

    def test_smtp_email(self):
        os.environ.update({
            "ALERT_SMTP_HOST": "smtp.example.org",
            "ALERT_SMTP_PORT": "587",
            "ALERT_SMTP_SECURITY": "starttls",
            "ALERT_SMTP_USER": "test-user",
            "ALERT_SMTP_PASSWORD": "test-secret",
            "ALERT_EMAIL_FROM": "alerts@example.org",
            "ALERT_EMAIL_TO": "admin@example.org",
        })

        connection = MagicMock()
        connection.__enter__.return_value = connection

        with patch.object(
            notifications.smtplib,
            "SMTP",
            return_value=connection,
        ) as mocked:
            result = notifications.send_email(EVENT)

        self.assertEqual(result, "sent")
        mocked.assert_called_once()
        connection.starttls.assert_called_once()
        connection.login.assert_called_once_with(
            "test-user", "test-secret"
        )
        connection.send_message.assert_called_once()

    def test_partial_smtp_config_refused(self):
        os.environ["ALERT_SMTP_HOST"] = (
            "smtp.example.org"
        )

        with self.assertRaises(ValueError):
            notifications.send_email(EVENT)

    def test_failure_isolated_by_channel(self):
        with patch.object(
            notifications,
            "send_webhook",
            side_effect=RuntimeError("temporary failure"),
        ), patch.object(
            notifications,
            "send_email",
            return_value="sent",
        ):
            result = notifications.send_notifications(EVENT)

        self.assertEqual(result["webhook"], "failed")
        self.assertEqual(result["email"], "sent")


if __name__ == "__main__":
    unittest.main(verbosity=2)
