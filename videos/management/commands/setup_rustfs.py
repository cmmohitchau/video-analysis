from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from config import storage


class Command(BaseCommand):
    help = "Create the RustFS bucket and configure CORS for direct uploads."

    def handle(self, *args, **options):
        try:
            created = storage.ensure_bucket()
        except storage.StorageError as exc:
            raise CommandError(str(exc)) from exc

        if created:
            self.stdout.write(
                self.style.SUCCESS(f"Created bucket {settings.RUSTFS_BUCKET!r}.")
            )
        else:
            self.stdout.write(f"Bucket {settings.RUSTFS_BUCKET!r} already exists.")

        origins = settings.CORS_ALLOWED_ORIGINS
        if not origins:
            self.stdout.write(
                self.style.WARNING("No CORS origins configured; skipping CORS.")
            )
            return

        try:
            storage.set_bucket_cors(origins)
        except storage.StorageError as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write(
            self.style.SUCCESS(
                f"Allowed direct uploads from: {', '.join(origins)}."
            )
        )
