# Video Analysis API

Django + Django REST Framework backend for a video analysis application, with
JWT authentication in the `users` app and CORS configured for a React frontend.

Users upload a video and the backend runs it through a set of analyzers, then
serves the findings back through the API. The analysis dimensions the product
covers:

| Dimension | What it extracts |
|---|---|
| Facial analysis | Faces per scene, expressions, emotion, eye contact, gestures toward camera |
| Body language | Posture, movement, gesture frequency, stage presence, fidgeting |
| Voice analysis | Tone, pitch, pace, volume, pauses, filler words, energy |
| Jokes and humor | Joke detection, punchline timing, laughter/audience reaction |
| Scene analysis | Scene and shot boundaries, setting, on-screen text, pacing |
| Speeches | Transcript, segments, talking time per speaker, topics, key quotes |

An analysis run is the unit of work: one uploaded video in, one result set out,
with each analyzer contributing its own findings.

## Project structure

Each Django app keeps its code in focused modules. Apps with enough code use
packages (`models/`, `serializers/`, `views/`, `tests/`) with an `__init__.py`
that re-exports the public names, so imports stay stable as the app grows.

```
video-analysis/
├── manage.py
├── requirements.txt
├── .env.example
├── .gitignore
├── config/
│   ├── settings.py
│   ├── urls.py
│   ├── asgi.py
│   └── wsgi.py
├── users/
│   ├── migrations/
│   ├── models/
│   │   ├── __init__.py
│   │   └── user.py
│   ├── serializers/
│   │   ├── __init__.py
│   │   └── user.py
│   ├── views/
│   │   ├── __init__.py
│   │   └── auth.py
│   ├── tests/
│   │   ├── __init__.py
│   │   ├── test_models.py
│   │   └── test_auth_api.py
│   ├── admin.py
│   ├── apps.py
│   ├── forms.py
│   └── urls.py
├── videos/          # uploaded videos, metadata, status
├── analysis/        # analysis requests/jobs, per-dimension analyzers
└── results/         # findings produced by analysis runs
```

App responsibilities:

- `users/` — accounts and JWT auth (implemented).
- `videos/` — owns uploaded video files and their metadata; a video is the
  input to an analysis run.
- `analysis/` — requests and tracks analysis runs and holds the analyzers for
  the dimensions above (facial, body language, voice, jokes, scenes, speeches).
- `results/` — stores and serves the findings each analyzer produces for a
  completed run.

`videos/`, `analysis/` and `results/` are currently empty stubs (`models.py`,
`views.py`, `urls.py` mount under `/api/<app>/` but expose no endpoints yet).
Follow the `users/` package layout as they grow.

Conventions to keep the structure consistent:

- Models go in `models/<name>.py` and are exported from `models/__init__.py`.
- Serializers go in `serializers/<name>.py`, views in `views/<name>.py`;
  re-export them from the package `__init__.py`.
- Tests are split per area in `tests/test_<area>.py`.
- New apps follow the same layout once they grow beyond a single file.

## Setup

The project uses PostgreSQL (via `psycopg` 3) — there is no SQLite fallback.

```bash
# 1. Make sure PostgreSQL is running and the database exists
createdb mydb                 # or: psql -U postgres -c "CREATE DATABASE mydb;"

# 2. Install and configure
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env          # then edit DJANGO_SECRET_KEY and the DB_* values
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

## Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `DJANGO_SECRET_KEY` | dev insecure key | Django secret key |
| `DJANGO_DEBUG` | `True` | Debug mode |
| `DJANGO_ALLOWED_HOSTS` | empty | Comma-separated allowed hosts |
| `DJANGO_CORS_ALLOWED_ORIGINS` | local React dev origins | Comma-separated CORS origins |
| `DB_NAME` | required | PostgreSQL database name |
| `DB_USER` | required | PostgreSQL user |
| `DB_PASSWORD` | required | PostgreSQL password |
| `DB_HOST` | required | PostgreSQL host (e.g. `localhost`) |
| `DB_PORT` | required | PostgreSQL port (e.g. `5432`) |

`DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST` and `DB_PORT` have no defaults —
Django fails to start if they are missing from the environment or `.env`.

## Authentication API

Base path: `/api/users/`

| Method | Endpoint | Auth | Rate limit |
|---|---|---|---|
| POST | `register/` | Public | 5/hour |
| POST | `login/` | Public | 10/min |
| POST | `token/refresh/` | Public | 30/min |
| POST | `logout/` | Bearer | — |
| GET, PATCH | `me/` | Bearer | — |
| POST | `me/password/` | Bearer | 5/hour |

- `register/` takes `email`, `full_name`, `password`, `confirm_password`.
- `login/` takes `email` and `password`; returns `access`, `refresh` and `user`.
- Send the access token as `Authorization: Bearer <access>`.
- `logout/` takes `{"refresh": "<refresh token>"}` and blacklists it.
- `me/` returns `id`, `email`, `full_name`, `is_active`, `is_staff`,
  `date_joined`, `created_at`, `updated_at` (timestamps are read-only).
- `me/password/` takes `old_password`, `new_password`, `confirm_password`.
- Access tokens last 30 minutes; refresh tokens last 7 days and rotate on use.

## API documentation

- Swagger UI: `/api/docs/`
- OpenAPI schema: `/api/schema/` (generated with `drf-spectacular`)

## App endpoints

Base paths (all mounted in `config/urls.py`):

| Prefix | App | Status |
|---|---|---|
| `/api/users/` | `users` | Implemented — see Authentication API |
| `/api/videos/` | `videos` | Stub, no endpoints yet |
| `/api/analysis/` | `analysis` | Stub, no endpoints yet |
| `/api/results/` | `results` | Stub, no endpoints yet |

## Tests

```bash
python manage.py test users
```

Run `python manage.py test` once other apps gain endpoints/tests.
