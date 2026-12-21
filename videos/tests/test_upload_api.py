import uuid
from unittest.mock import patch

from django.core.cache import cache
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from config.storage import StorageError
from users.models import User
from videos.models import Video

PASSWORD = "S3curePass!234"


def storage_key(user_id: int, extension: str = ".mp4") -> str:
    return f"videos/{user_id}/{uuid.uuid4().hex}{extension}"


class UploadAPITests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            email="owner@example.com",
            password=PASSWORD,
            full_name="Owner",
        )
        self.other = User.objects.create_user(
            email="other@example.com",
            password=PASSWORD,
            full_name="Other",
        )
        self.client.force_authenticate(self.user)
        self.presign_url = reverse("videos:presign")
        self.list_url = reverse("videos:list")

    def make_video(self, user=None, **overrides):
        values = {
            "user": user or self.user,
            "title": "Clip",
            "original_filename": "clip.mp4",
            "content_type": "video/mp4",
            "size_bytes": 1024,
            "storage_key": storage_key((user or self.user).id),
        }
        values.update(overrides)
        return Video.objects.create(**values)

    def detail_url(self, video):
        return reverse("videos:detail", args=[video.pk])

    def presign(self, **overrides):
        payload = {
            "filename": "clip.mp4",
            "content_type": "video/mp4",
            "size_bytes": 1024,
        }
        payload.update(overrides)
        return self.client.post(self.presign_url, payload, format="json")

    def register(self, **overrides):
        payload = {
            "storage_key": storage_key(self.user.id),
            "original_filename": "clip.mp4",
            "title": "My clip",
        }
        payload.update(overrides)
        return self.client.post(self.list_url, payload, format="json")

    # Presign

    def test_presign_requires_authentication(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.presign().status_code, status.HTTP_401_UNAUTHORIZED)

    @patch("config.storage.presign_put", return_value="http://storage/put")
    def test_presign_returns_upload_contract(self, presign_put):
        response = self.presign()

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        key = response.data["storage_key"]
        self.assertRegex(
            key,
            rf"^videos/{self.user.id}/[0-9a-f]{{32}}\.mp4$",
        )
        self.assertEqual(response.data["upload_url"], "http://storage/put")
        self.assertEqual(response.data["method"], "PUT")
        self.assertEqual(response.data["headers"], {"Content-Type": "video/mp4"})
        self.assertEqual(response.data["expires_in"], 900)
        presign_put.assert_called_once_with(key, "video/mp4")

    def test_presign_rejects_unsupported_extension(self):
        response = self.presign(filename="notes.txt", content_type="text/plain")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("filename", response.data)

    def test_presign_rejects_mismatched_content_type(self):
        response = self.presign(content_type="video/webm")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("content_type", response.data)

    def test_presign_rejects_oversized_file(self):
        response = self.presign(size_bytes=2 * 1024**3 + 1)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("size_bytes", response.data)

    @patch(
        "config.storage.presign_put",
        side_effect=StorageError("down"),
    )
    def test_presign_reports_storage_failure(self, presign_put):
        response = self.presign()

        self.assertEqual(response.status_code, status.HTTP_502_BAD_GATEWAY)

    # Register

    def test_register_requires_authentication(self):
        self.client.force_authenticate(None)
        self.assertEqual(
            self.register().status_code, status.HTTP_401_UNAUTHORIZED
        )

    @patch("config.storage.head_object")
    def test_register_creates_video_from_head(self, head_object):
        head_object.return_value = {
            "ContentLength": 2048,
            "ContentType": "video/mp4",
        }
        key = storage_key(self.user.id)

        response = self.register(storage_key=key)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        video = Video.objects.get(storage_key=key)
        self.assertEqual(video.user, self.user)
        self.assertEqual(video.title, "My clip")
        self.assertEqual(video.original_filename, "clip.mp4")
        self.assertEqual(video.size_bytes, 2048)
        self.assertEqual(video.content_type, "video/mp4")
        self.assertEqual(video.status, Video.Status.UPLOADED)
        self.assertEqual(response.data["id"], video.id)

    @patch("config.storage.head_object")
    def test_register_defaults_title_to_filename_stem(self, head_object):
        head_object.return_value = {
            "ContentLength": 10,
            "ContentType": "video/mp4",
        }
        key = storage_key(self.user.id)

        response = self.client.post(
            self.list_url,
            {"storage_key": key, "original_filename": "clip.mp4"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Video.objects.get(storage_key=key).title, "clip")

    @patch("config.storage.head_object", return_value=None)
    def test_register_rejects_missing_object(self, head_object):
        response = self.register()

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("storage_key", response.data)
        self.assertEqual(Video.objects.count(), 0)

    @patch("config.storage.head_object")
    def test_register_rejects_another_users_key(self, head_object):
        response = self.register(storage_key=storage_key(self.other.id))

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("storage_key", response.data)
        head_object.assert_not_called()

    @patch("config.storage.delete_object")
    @patch("config.storage.head_object")
    def test_register_rejects_oversized_object(self, head_object, delete_object):
        head_object.return_value = {
            "ContentLength": 2 * 1024**3 + 1,
            "ContentType": "video/mp4",
        }
        key = storage_key(self.user.id)

        response = self.register(storage_key=key)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        delete_object.assert_called_once_with(key)
        self.assertEqual(Video.objects.count(), 0)

    @patch("config.storage.delete_object")
    @patch("config.storage.head_object")
    def test_register_rejects_wrong_content_type(
        self, head_object, delete_object
    ):
        head_object.return_value = {
            "ContentLength": 10,
            "ContentType": "video/webm",
        }
        key = storage_key(self.user.id)

        response = self.register(storage_key=key)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        delete_object.assert_called_once_with(key)
        self.assertEqual(Video.objects.count(), 0)

    def test_register_rejects_duplicate_key(self):
        video = self.make_video()

        response = self.register(storage_key=video.storage_key)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("storage_key", response.data)

    def test_register_rejects_mismatched_filename(self):
        response = self.register(original_filename="clip.mov")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("original_filename", response.data)

    def test_register_rejects_invalid_key(self):
        response = self.register(storage_key="videos/../secrets.mp4")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("storage_key", response.data)

    @patch("config.storage.head_object", side_effect=StorageError("down"))
    def test_register_reports_storage_failure(self, head_object):
        response = self.register()

        self.assertEqual(response.status_code, status.HTTP_502_BAD_GATEWAY)
        self.assertEqual(Video.objects.count(), 0)

    # List

    def test_list_only_returns_own_videos(self):
        mine = self.make_video()
        self.make_video(user=self.other)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["id"], mine.id)

    def test_list_is_paginated_at_ten(self):
        for _ in range(12):
            self.make_video()

        response = self.client.get(self.list_url)

        self.assertEqual(response.data["count"], 12)
        self.assertEqual(len(response.data["results"]), 10)
        self.assertIsNotNone(response.data["next"])

    def test_list_filters_by_status(self):
        uploaded = self.make_video()
        failed = self.make_video(status=Video.Status.FAILED)

        response = self.client.get(self.list_url, {"status": "failed"})

        ids = [item["id"] for item in response.data["results"]]
        self.assertEqual(ids, [failed.id])
        self.assertNotIn(uploaded.id, ids)

    def test_list_rejects_invalid_status(self):
        response = self.client.get(self.list_url, {"status": "banana"})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("status", response.data)

    # Detail / delete

    def test_retrieve_returns_own_video(self):
        video = self.make_video()

        response = self.client.get(self.detail_url(video))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["id"], video.id)

    def test_retrieve_hides_other_users_video(self):
        video = self.make_video(user=self.other)

        response = self.client.get(self.detail_url(video))

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    @patch("config.storage.delete_object")
    def test_delete_removes_object_and_row(self, delete_object):
        video = self.make_video()

        response = self.client.delete(self.detail_url(video))

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        delete_object.assert_called_once_with(video.storage_key)
        self.assertFalse(Video.objects.filter(pk=video.pk).exists())

    @patch(
        "config.storage.delete_object",
        side_effect=StorageError("down"),
    )
    def test_delete_keeps_row_when_storage_fails(self, delete_object):
        video = self.make_video()

        response = self.client.delete(self.detail_url(video))

        self.assertEqual(response.status_code, status.HTTP_502_BAD_GATEWAY)
        self.assertTrue(Video.objects.filter(pk=video.pk).exists())

    def test_delete_hides_other_users_video(self):
        video = self.make_video(user=self.other)

        response = self.client.delete(self.detail_url(video))

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertTrue(Video.objects.filter(pk=video.pk).exists())
