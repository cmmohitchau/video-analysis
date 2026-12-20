from django.test import TestCase

from users.models import User

STRONG_PASSWORD = "S3curePass!234"


class UserModelTests(TestCase):
    def test_create_user_normalizes_email_and_hashes_password(self):
        user = User.objects.create_user(
            email="Jane@Example.COM", password=STRONG_PASSWORD, full_name="Jane Doe"
        )

        self.assertEqual(user.email, "jane@example.com")
        self.assertTrue(user.check_password(STRONG_PASSWORD))
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertEqual(str(user), "jane@example.com")

    def test_create_user_requires_email(self):
        with self.assertRaises(ValueError):
            User.objects.create_user(email="", password=STRONG_PASSWORD)

    def test_create_superuser_sets_flags(self):
        user = User.objects.create_superuser(
            email="admin@example.com", password=STRONG_PASSWORD, full_name="Admin"
        )

        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)

    def test_metadata_timestamps(self):
        user = User.objects.create_user(
            email="jane@example.com", password=STRONG_PASSWORD, full_name="Jane Doe"
        )
        created_at = user.created_at
        updated_at = user.updated_at

        self.assertIsNotNone(created_at)
        self.assertIsNotNone(updated_at)

        user.full_name = "Jane Smith"
        user.save()
        user.refresh_from_db()

        self.assertEqual(user.created_at, created_at)
        self.assertGreaterEqual(user.updated_at, updated_at)
