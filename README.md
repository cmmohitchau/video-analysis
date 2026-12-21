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

# 2. Start RustFS (S3-compatible object storage) locally
docker compose up -d rustfs

# 3. Install and configure
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env          # then edit DJANGO_SECRET_KEY and the DB_* values
python manage.py migrate
python manage.py setup_rustfs # create the bucket and CORS rules for uploads
python manage.py createsuperuser
python manage.py runserver
```

`setup_rustfs` is idempotent: it creates `RUSTFS_BUCKET` when missing and applies
bucket CORS from `DJANGO_CORS_ALLOWED_ORIGINS`, which is what lets a browser
upload straight to RustFS from your frontend origin.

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
| `RUSTFS_ENDPOINT_URL` | `http://localhost:9000` | S3 API address the backend uses |
| `RUSTFS_PUBLIC_ENDPOINT_URL` | `RUSTFS_ENDPOINT_URL` | Address baked into presigned URLs (must be reachable by the browser) |
| `RUSTFS_ACCESS_KEY` | required | RustFS access key |
| `RUSTFS_SECRET_KEY` | required | RustFS secret key |
| `RUSTFS_BUCKET` | `videos` | Bucket that stores uploaded videos |
| `RUSTFS_REGION` | `us-east-1` | Signing region (RustFS accepts any) |
| `RUSTFS_PRESIGN_EXPIRY` | `900` | Presigned upload URL lifetime, in seconds |
| `RUSTFS_MAX_UPLOAD_BYTES` | `2147483648` (2 GiB) | Maximum accepted video size |

`DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST` and `DB_PORT` have no defaults —
Django fails to start if they are missing from the environment or `.env`.
`RUSTFS_ACCESS_KEY` and `RUSTFS_SECRET_KEY` are required for the same reason.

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

## Video uploads

Base path: `/api/videos/`

Uploads go **straight from the browser to RustFS**; the API only signs the URL
and records the result, so the backend never receives the file bytes.

| Method | Endpoint | Auth | Rate limit |
|---|---|---|---|
| POST | `presign/` | Bearer | 60/hour |
| POST | `/api/videos/` | Bearer | 60/hour |
| GET | `/api/videos/` | Bearer | — |
| GET | `/api/videos/<id>/` | Bearer | — |
| DELETE | `/api/videos/<id>/` | Bearer | — |

Flow:

1. `POST presign/` with `filename`, `content_type`, `size_bytes`. The backend
   validates the type, checks the size cap, generates a key under
   `videos/<user id>/`, and returns a presigned `PUT` URL.
2. The browser `PUT`s the file to `upload_url` with exactly the returned
   `headers`. No `Authorization` header is sent to RustFS.
3. `POST /api/videos/` with `storage_key` and `original_filename` (optional
   `title`, `content_type`). The backend HEADs the object, verifies its size and
   content type, and only then creates the video record.

A video row only exists after a verified upload; rejected objects are deleted.
`GET /api/videos/` is paginated (10 per page), ordered newest first, and accepts
`?status=uploaded|processing|failed`.

Accepted upload types and the content type each must declare:

| Extension | `content_type` |
|---|---|
| `.mp4` | `video/mp4` |
| `.m4v` | `video/x-m4v` |
| `.mov` | `video/quicktime` |
| `.webm` | `video/webm` |
| `.mkv` | `video/x-matroska` |

Send the canonical type from this table rather than `file.type`: browsers report
nothing for some `.mkv` files and may report `.m4v` as `video/mp4`.

```js
// 1. Ask the backend for a presigned URL.
const presign = await fetch("http://localhost:8000/api/videos/presign/", {
  method: "POST",
  headers: {
    "Content-Type": "application/json",
    Authorization: `Bearer ${access}`,
  },
  body: JSON.stringify({
    filename: file.name,
    content_type: "video/mp4",
    size_bytes: file.size,
  }),
}).then((response) => response.json());

// 2. Upload directly to RustFS. Use the returned headers verbatim.
await fetch(presign.upload_url, {
  method: presign.method,
  headers: presign.headers,
  body: file,
});

// 3. Register the uploaded object with the backend.
const video = await fetch("http://localhost:8000/api/videos/", {
  method: "POST",
  headers: {
    "Content-Type": "application/json",
    Authorization: `Bearer ${access}`,
  },
  body: JSON.stringify({
    storage_key: presign.storage_key,
    original_filename: file.name,
  }),
}).then((response) => response.json());
```

Presigned URLs expire after `RUSTFS_PRESIGN_EXPIRY` seconds (15 minutes by
default). Single `PUT` uploads are capped at 2 GiB by default; larger files
would need multipart uploads, which are not implemented. Objects uploaded but
never registered are left in the bucket — there is no cleanup job yet.

## API documentation

- Swagger UI: `/api/docs/`
- OpenAPI schema: `/api/schema/` (generated with `drf-spectacular`)

## App endpoints

Base paths (all mounted in `config/urls.py`):

| Prefix | App | Status |
|---|---|---|
| `/api/users/` | `users` | Implemented — see Authentication API |
| `/api/videos/` | `videos` | Implemented — see Video uploads |
| `/api/analysis/` | `analysis` | Stub, no endpoints yet |
| `/api/results/` | `results` | Stub, no endpoints yet |

## Tests

```bash
python manage.py test users videos
```

The video tests mock the storage helpers, so no RustFS is needed. To exercise
the real presign → PUT → HEAD → delete path against the local container:

```bash
RUSTFS_INTEGRATION=1 python manage.py test videos.tests.test_integration_rustfs
```
