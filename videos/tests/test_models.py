from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from users.models import User
from videos.models import Video


class VideoModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="owner@example.com",
            password="S3curePass!234",
            full_name="Owner",
        )

    def test_defaults_to_uploaded(self):
        video = Video.objects.create(
            user=self.user,
            title="Clip",
            original_filename="clip.mp4",
            content_type="video/mp4",
            size_bytes=1024,
            storage_key="videos/1/" + "a" * 32 + ".mp4",
        )

        self.assertEqual(video.status, Video.Status.UPLOADED)
        self.assertEqual(str(video), "Clip")

    def test_orders_newest_first(self):
        keys = ["b" * 32, "c" * 32]
        created = []
        for index, token in enumerate(keys):
            video = Video.objects.create(
                user=self.user,
                title=f"Clip {index}",
                original_filename="clip.mp4",
                content_type="video/mp4",
                size_bytes=1,
                storage_key=f"videos/{self.user.id}/{token}.mp4",
            )
            created.append(video)

        # auto_now_add can give both rows the same timestamp.
        Video.objects.filter(pk=created[0].pk).update(
            created_at=timezone.now() - timedelta(minutes=1)
        )

        self.assertEqual(
            [video.title for video in Video.objects.all()],
            ["Clip 1", "Clip 0"],
        )
