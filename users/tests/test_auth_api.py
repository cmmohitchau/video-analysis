from django.core.cache import cache
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from users.models import User

STRONG_PASSWORD = "S3curePass!234"


class AuthAPITests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            email="jane@example.com",
            password=STRONG_PASSWORD,
            full_name="Jane Doe",
        )
        self.register_url = reverse("users:register")
        self.login_url = reverse("users:login")
        self.refresh_url = reverse("users:token-refresh")
        self.logout_url = reverse("users:logout")
        self.me_url = reverse("users:me")
        self.password_url = reverse("users:password-change")

    def login(self, email="jane@example.com", password=STRONG_PASSWORD):
        return self.client.post(
            self.login_url, {"email": email, "password": password}, format="json"
        )

    def authenticate(self, access):
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")

    # Register

    def test_register_success(self):
        response = self.client.post(
            self.register_url,
            {
                "email": "New.User@Example.com",
                "full_name": "New User",
                "password": STRONG_PASSWORD,
                "confirm_password": STRONG_PASSWORD,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["email"], "new.user@example.com")
        self.assertEqual(response.data["full_name"], "New User")
        self.assertNotIn("password", response.data)
        self.assertNotIn("confirm_password", response.data)

        user = User.objects.get(email="new.user@example.com")
        self.assertTrue(user.check_password(STRONG_PASSWORD))

    def test_register_password_mismatch(self):
        response = self.client.post(
            self.register_url,
            {
                "email": "new@example.com",
                "full_name": "New User",
                "password": STRONG_PASSWORD,
                "confirm_password": "DifferentPass!234",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("confirm_password", response.data)
        self.assertFalse(User.objects.filter(email="new@example.com").exists())

    def test_register_duplicate_email(self):
        response = self.client.post(
            self.register_url,
            {
                "email": "JANE@example.com",
                "full_name": "Jane Clone",
                "password": STRONG_PASSWORD,
                "confirm_password": STRONG_PASSWORD,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("email", response.data)

    def test_register_weak_password(self):
        response = self.client.post(
            self.register_url,
            {
                "email": "new@example.com",
                "full_name": "New User",
                "password": "123",
                "confirm_password": "123",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("password", response.data)

    # Login / refresh / logout

    def test_login_success(self):
        response = self.login()

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)
        self.assertEqual(response.data["user"]["email"], "jane@example.com")
        self.assertNotIn("password", response.data["user"])

    def test_login_wrong_password(self):
        response = self.login(password="WrongPass!234")

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_refresh_rotates_and_blacklists_old_token(self):
        first_refresh = self.login().data["refresh"]

        response = self.client.post(
            self.refresh_url, {"refresh": first_refresh}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)
        self.assertNotEqual(response.data["refresh"], first_refresh)

        reused = self.client.post(
            self.refresh_url, {"refresh": first_refresh}, format="json"
        )
        self.assertEqual(reused.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_logout_blacklists_refresh_token(self):
        tokens = self.login().data
        self.authenticate(tokens["access"])

        response = self.client.post(
            self.logout_url, {"refresh": tokens["refresh"]}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

        refresh = self.client.post(
            self.refresh_url, {"refresh": tokens["refresh"]}, format="json"
        )
        self.assertEqual(refresh.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_logout_requires_authentication(self):
        response = self.client.post(
            self.logout_url, {"refresh": "whatever"}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_logout_with_invalid_token(self):
        tokens = self.login().data
        self.authenticate(tokens["access"])

        response = self.client.post(
            self.logout_url, {"refresh": "not-a-token"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    # Me

    def test_me_requires_authentication(self):
        response = self.client.get(self.me_url)

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_me_get_and_patch(self):
        tokens = self.login().data
        self.authenticate(tokens["access"])

        response = self.client.get(self.me_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["email"], "jane@example.com")
        self.assertEqual(response.data["full_name"], "Jane Doe")
        self.assertIn("created_at", response.data)
        self.assertIn("updated_at", response.data)

        patch = self.client.patch(
            self.me_url, {"full_name": "Jane Smith"}, format="json"
        )
        self.assertEqual(patch.status_code, status.HTTP_200_OK)
        self.assertEqual(patch.data["full_name"], "Jane Smith")
        self.user.refresh_from_db()
        self.assertEqual(self.user.full_name, "Jane Smith")

    def test_me_patch_ignores_metadata_fields(self):
        tokens = self.login().data
        self.authenticate(tokens["access"])

        response = self.client.patch(
            self.me_url,
            {
                "created_at": "2000-01-01T00:00:00Z",
                "updated_at": "2000-01-01T00:00:00Z",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotEqual(response.data["created_at"], "2000-01-01T00:00:00Z")
        self.assertNotEqual(response.data["updated_at"], "2000-01-01T00:00:00Z")

    # Password change

    def test_password_change_success(self):
        tokens = self.login().data
        self.authenticate(tokens["access"])
        new_password = "NewS3curePass!456"

        response = self.client.post(
            self.password_url,
            {
                "old_password": STRONG_PASSWORD,
                "new_password": new_password,
                "confirm_password": new_password,
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.assertEqual(self.login().status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(
            self.login(password=new_password).status_code, status.HTTP_200_OK
        )

    def test_password_change_wrong_old_password(self):
        tokens = self.login().data
        self.authenticate(tokens["access"])

        response = self.client.post(
            self.password_url,
            {
                "old_password": "WrongPass!234",
                "new_password": "NewS3curePass!456",
                "confirm_password": "NewS3curePass!456",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("old_password", response.data)

    def test_password_change_mismatch(self):
        tokens = self.login().data
        self.authenticate(tokens["access"])

        response = self.client.post(
            self.password_url,
            {
                "old_password": STRONG_PASSWORD,
                "new_password": "NewS3curePass!456",
                "confirm_password": "AnotherPass!789",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("confirm_password", response.data)
