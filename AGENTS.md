# AGENTS.md

Guidance for coding agents working in this repo. Human setup and API reference live in `README.md`.

## Commands

Use the project virtualenv at `.venv/bin/python`:

- Check: `.venv/bin/python manage.py check`
- Tests: `.venv/bin/python manage.py test users videos`
- Migrations: `.venv/bin/python manage.py makemigrations` then `migrate`
- Bucket setup: `.venv/bin/python manage.py setup_rustfs` (idempotent)
- Dev server: `.venv/bin/python manage.py runserver`
- Docker: `docker compose up --build` (runs `migrate` then `runserver 0.0.0.0:8000`, bind-mounts the repo, loads `.env` if present)

Run `check` and the affected tests before finishing. The Docker setup is for local dev only; no Dockerfile installs gunicorn or production settings.

## Product domain

This is a video analysis backend. A user uploads a video (`videos`), an
analysis run processes it (`analysis`), and findings are stored/served
(`results`). The analyzers cover these dimensions:

- **Facial analysis** — faces per scene, expressions, emotion, eye contact.
- **Body language** — posture, gestures, movement, stage presence.
- **Voice analysis** — tone, pitch, pace, volume, pauses, filler words.
- **Jokes/humor** — joke detection, punchline timing, audience reaction.
- **Scene analysis** — scene/shot boundaries, setting, on-screen text, pacing.
- **Speeches** — transcript, speaker turns, talking time, topics, key quotes.

Keep the domain model centered on a video → analysis run → results flow; each
analyzer produces its own findings for a run rather than bolting data onto the
video or user model directly.

## Architecture

- `config/` — settings and root URLs. Environment variables load from `.env` (see `.env.example`); non-database settings have dev defaults in `config/settings.py`, but the `DB_*` variables are required and read with `decouple.config` (no defaults). `config/storage.py` is the shared S3 client (boto3) for RustFS.
- `users/` — custom user model and JWT auth. Packaged layout: `models/`, `serializers/`, `views/`, `tests/`, each `__init__.py` re-exporting public names. Put new users code in the matching package and re-export it from `__init__.py`.
- `videos/` — uploaded videos and their metadata. Input to an analysis run.
  Implemented: presign → direct-to-RustFS upload → register, plus list/detail/delete.
- `analysis/` — analysis runs/jobs and the per-dimension analyzers (facial, body language, voice, jokes, scenes, speeches).
- `results/` — findings produced by completed analysis runs.
- `videos/` follows the `users/` package layout; `analysis/` and `results/` are
  still flat stubs (`models.py`, `views.py`, `urls.py` with empty `urlpatterns`).
  Follow the `users/` package layout once an app outgrows a single file; don't
  leave new code in the flat stub files.
- API routes mount in `config/urls.py` under `/api/<app>/`; each app owns its `urls.py` with `app_name`. OpenAPI schema/docs are served at `/api/schema/` and `/api/docs/` via `drf-spectacular`.
- `Dockerfile` / `docker-compose.yml`: the Dockerfile builds the dev server on Python 3.14 with the source bind-mounted over `/app`; `docker-compose.yml` runs RustFS locally on ports 9000/9001 with an `object-store` volume and loads `.env`. Compose defines no database service — it expects a reachable PostgreSQL host configured through `DB_*`.

## Auth invariants

- `AUTH_USER_MODEL = "users.User"`. Import `users.models.User` or use `settings.AUTH_USER_MODEL`; `auth.User` is not the user model.
- Login is email-only (`USERNAME_FIELD = "email"`). `UserManager.create_user` / `create_superuser` take `(email, password, full_name=...)`. Emails are lowercased on model save, serializer input, and login.
- `password` is hashed by Django; `confirm_password` is serializer-only and never stored.
- DRF default permission is `IsAuthenticated`; public auth views opt out with `AllowAny`. Clients authenticate with `Authorization: Bearer <access>`; session auth stays enabled for admin and the browsable API.
- Logout and refresh rotation blacklist tokens via `rest_framework_simplejwt.token_blacklist`; keep that app installed.
- Auth endpoints use `ScopedRateThrottle`; rates live in `REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]`. API tests clear the cache in `setUp` so throttle counters reset.
- `created_at` / `updated_at` are auto-managed and read-only in `UserSerializer`; `date_joined` remains for `AbstractBaseUser`/admin compatibility.
- `is_staff` is declared on `User` (not provided by `AbstractBaseUser`) solely to gate Django admin access; `UserManager` sets it `False` for `create_user` and requires `True` for `create_superuser`. Keep it read-only in serializers.

## Video upload invariants

- Uploads are direct-to-RustFS: the backend signs a `PUT` URL and never proxies file bytes. `config/storage.py` owns all S3 calls.
- Object keys are backend-generated as `videos/<user_id>/<32 hex chars>.<ext>`; never derive a key from client input. `videos/upload_rules.py` is the single source of allowed extensions/types and key parsing.
- A `Video` row is created only after `HEAD` confirms the object exists, is within `RUSTFS_MAX_UPLOAD_BYTES`, and has the expected content type. Rejected objects are deleted.
- Presigned URLs are signed for `RUSTFS_PUBLIC_ENDPOINT_URL`, not the backend endpoint; the host is part of the signature. `Content-Type` is signed, `Content-Length` is not.
- `setup_rustfs` creates the bucket and applies bucket CORS from `DJANGO_CORS_ALLOWED_ORIGINS`; without that CORS rule browser uploads fail preflight.
- Videos are owner-scoped (`user` FK) and the list is paginated at 10. Presign/register share the `video_upload` throttle scope.

## Database and migrations

- PostgreSQL via `django.db.backends.postgresql` (psycopg 3), configured by the required `DB_NAME` / `DB_USER` / `DB_PASSWORD` / `DB_HOST` / `DB_PORT` environment variables. There is no SQLite fallback, so `check`, migrations, and tests all need a reachable database. The custom user model predates migrations, so schema changes belong in `users/migrations/`.
- Django 6.1 rejects `auto_now`/`auto_now_add` combined with `default` (check E160). When adding such a field to an existing table, hand-write the `AddField` with `default=timezone.now` and `preserve_default=False` — see `users/migrations/0002_user_created_at_updated_at.py`.

## Conventions

- Public imports: `from users.models import User`, `from users.serializers import ...`, `from users.views import ...`.
- Tests live in `users/tests/`: `TestCase` for models, DRF `APITestCase` for API. Use strong passwords so Django's password validators pass.
- CORS origins come from `DJANGO_CORS_ALLOWED_ORIGINS` (comma-separated); defaults cover React dev servers on ports 3000 and 5173.
