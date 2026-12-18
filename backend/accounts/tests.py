import re

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from datetime import timedelta
from django.utils import timezone
from django.core.management import call_command

User = get_user_model()


@override_settings(
    MAILERS={
        "default": {
            "BACKEND": "django.core.mail.backends.locmem.EmailBackend",
        },
    }
)
class AuthenticationTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="test_user",
            email="test@example.com",
            password="safe-password-123",
        )

    def test_user_can_log_in_with_correct_credentials(self):
        response = self.client.post(
            reverse("login"),
            {
                "username": "test_user",
                "password": "safe-password-123",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("_auth_user_id", self.client.session)

    def test_login_rejects_wrong_password(self):
        response = self.client.post(
            reverse("login"),
            {
                "username": "test_user",
                "password": "wrong-password",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_authenticated_user_can_log_out(self):
        self.client.force_login(self.user)

        response = self.client.post(reverse("logout"))

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_account_is_locked_after_five_failed_logins(self):
        for _ in range(5):
            self.client.post(
                reverse("login"),
                {
                    "username": "test_user",
                    "password": "wrong-password",
                },
                format="json",
            )

        response = self.client.post(
            reverse("login"),
            {
                "username": "test_user",
                "password": "safe-password-123",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_password_reset_link_works_only_once(self):
        response = self.client.post(
            reverse("password-reset"),
            {"email": "test@example.com"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 1)

        match = re.search(
            r"http://testserver(?P<path>/api/auth/password-reset-confirm/\S+/)",
            mail.outbox[0].body,
        )
        self.assertIsNotNone(match)

        reset_url = match.group("path")

        response = self.client.post(
            reset_url,
            {"new_password": "Different-passphrase-456!"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        response = self.client.post(
            reverse("login"),
            {
                "username": "test_user",
                "password": "Different-passphrase-456!",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        response = self.client.post(
            reset_url,
            {"new_password": "Another-passphrase-789!"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_session_expires_after_fifteen_minutes_of_inactivity(self):
        self.client.force_login(self.user)

        session = self.client.session
        session["last_activity"] = (
            timezone.now() - timedelta(minutes=16)
        ).isoformat()
        session.save()

        response = self.client.get(reverse("expense-list"))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_meaningful_authenticated_request_refreshes_activity(self):
        self.client.force_login(self.user)

        old_activity = timezone.now() - timedelta(minutes=14)
        session = self.client.session
        session["last_activity"] = old_activity.isoformat()
        session.save()

        response = self.client.get(reverse("expense-list"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        updated_activity = self.client.session["last_activity"]
        self.assertNotEqual(updated_activity, old_activity.isoformat())

    def test_background_polling_does_not_refresh_activity(self):
        self.client.force_login(self.user)

        old_activity = timezone.now() - timedelta(minutes=14)
        session = self.client.session
        session["last_activity"] = old_activity.isoformat()
        session.save()

        self.client.get("/api/notifications/poll/")

        self.assertEqual(
            self.client.session["last_activity"],
            old_activity.isoformat(),
        )

    def test_administrator_can_reset_a_locked_account(self):
        for _ in range(5):
            self.client.post(
                reverse("login"),
                {
                    "username": "test_user",
                    "password": "wrong-password",
                },
                format="json",
            )

        call_command("axes_reset_username", "test_user")

        response = self.client.post(
            reverse("login"),
            {
                "username": "test_user",
                "password": "safe-password-123",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
