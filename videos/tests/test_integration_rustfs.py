import os
import urllib.request
from unittest import skipUnless

from django.conf import settings
from django.test import SimpleTestCase

from config import storage
from videos.upload_rules import build_storage_key


@skipUnless(
    os.environ.get("RUSTFS_INTEGRATION") == "1",
    "Set RUSTFS_INTEGRATION=1 to run against the local RustFS container.",
)
class RustFSIntegrationTests(SimpleTestCase):
    """End-to-end check of presign -> PUT -> HEAD -> delete against RustFS."""

    def test_direct_upload_round_trip(self):
        storage.ensure_bucket()
        storage.set_bucket_cors(settings.CORS_ALLOWED_ORIGINS)

        key = build_storage_key(1, ".mp4")
        url = storage.presign_put(key, "video/mp4")

        request = urllib.request.Request(
            url,
            data=b"integration-test",
            method="PUT",
            headers={"Content-Type": "video/mp4"},
        )
        with urllib.request.urlopen(request) as response:
            self.assertEqual(response.status, 200)

        head = storage.head_object(key)
        self.assertIsNotNone(head)
        self.assertEqual(head["ContentLength"], len(b"integration-test"))
        self.assertEqual(head["ContentType"], "video/mp4")

        origin = settings.CORS_ALLOWED_ORIGINS[0]
        preflight = urllib.request.Request(
            url,
            method="OPTIONS",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "PUT",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        with urllib.request.urlopen(preflight) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(
                response.headers.get("Access-Control-Allow-Origin"), origin
            )

        storage.delete_object(key)
        self.assertIsNone(storage.head_object(key))
