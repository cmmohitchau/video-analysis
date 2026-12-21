"""S3-compatible object storage helpers backed by RustFS.

RustFS speaks the S3 API, so boto3 works against it unchanged. Two endpoints
are configured on purpose: ``RUSTFS_ENDPOINT_URL`` is what the backend uses to
inspect objects, while ``RUSTFS_PUBLIC_ENDPOINT_URL`` is the host baked into
presigned URLs. The host is part of the SigV4 signature, so the URL handed to
the browser must be signed for the address the browser will actually reach.
"""

from __future__ import annotations

from functools import lru_cache

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from django.conf import settings

# Error codes RustFS/S3 return when an object or bucket is simply absent.
_MISSING_CODES = {"404", "NoSuchKey", "NoSuchBucket", "NotFound"}


class StorageError(Exception):
    """Raised when the object store cannot satisfy a request."""


@lru_cache(maxsize=4)
def _client(endpoint_url: str):
    return boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        aws_access_key_id=settings.RUSTFS_ACCESS_KEY,
        aws_secret_access_key=settings.RUSTFS_SECRET_KEY,
        region_name=settings.RUSTFS_REGION,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            retries={"max_attempts": 2},
        ),
    )


def _internal_client():
    return _client(settings.RUSTFS_ENDPOINT_URL)


def _public_client():
    return _client(settings.RUSTFS_PUBLIC_ENDPOINT_URL)


def _error_code(exc: ClientError) -> str:
    return str(exc.response.get("Error", {}).get("Code", ""))


def presign_put(key: str, content_type: str, expires_in: int | None = None) -> str:
    """Return a presigned PUT URL for ``key``.

    ``Content-Type`` is part of the signature, so the client must send back
    exactly this value. Content-Length is deliberately not signed: browsers
    upload a ``File`` body with a known length, but signing it would break
    clients that stream with chunked transfer encoding.
    """
    params = {
        "Bucket": settings.RUSTFS_BUCKET,
        "Key": key,
        "ContentType": content_type,
    }
    try:
        return _public_client().generate_presigned_url(
            "put_object",
            Params=params,
            ExpiresIn=expires_in or settings.RUSTFS_PRESIGN_EXPIRY,
            HttpMethod="PUT",
        )
    except BotoCoreError as exc:
        raise StorageError("Could not sign the upload URL.") from exc


def head_object(key: str) -> dict | None:
    """Return object metadata, or ``None`` when the object does not exist."""
    try:
        return _internal_client().head_object(
            Bucket=settings.RUSTFS_BUCKET, Key=key
        )
    except ClientError as exc:
        if _error_code(exc) in _MISSING_CODES:
            return None
        raise StorageError("Could not read the uploaded object.") from exc
    except BotoCoreError as exc:
        raise StorageError("Could not reach the object store.") from exc


def delete_object(key: str) -> None:
    """Delete ``key``; a missing object is treated as success."""
    try:
        _internal_client().delete_object(Bucket=settings.RUSTFS_BUCKET, Key=key)
    except ClientError as exc:
        if _error_code(exc) in _MISSING_CODES:
            return
        raise StorageError("Could not delete the stored object.") from exc
    except BotoCoreError as exc:
        raise StorageError("Could not reach the object store.") from exc


def ensure_bucket() -> bool:
    """Create the configured bucket if needed. Returns True when created."""
    bucket = settings.RUSTFS_BUCKET
    client = _internal_client()
    try:
        client.head_bucket(Bucket=bucket)
        return False
    except ClientError as exc:
        if _error_code(exc) not in _MISSING_CODES:
            raise StorageError(f"Could not inspect bucket {bucket!r}.") from exc
    except BotoCoreError as exc:
        raise StorageError("Could not reach the object store.") from exc

    try:
        client.create_bucket(Bucket=bucket)
    except (ClientError, BotoCoreError) as exc:
        raise StorageError(f"Could not create bucket {bucket!r}.") from exc
    return True


def set_bucket_cors(origins: list[str]) -> None:
    """Allow browsers on ``origins`` to PUT directly to the bucket."""
    if not origins:
        return
    try:
        _internal_client().put_bucket_cors(
            Bucket=settings.RUSTFS_BUCKET,
            CORSConfiguration={
                "CORSRules": [
                    {
                        "AllowedOrigins": origins,
                        "AllowedMethods": ["GET", "PUT", "HEAD"],
                        "AllowedHeaders": ["*"],
                        "ExposeHeaders": ["ETag", "Content-Type"],
                        "MaxAgeSeconds": 3600,
                    }
                ]
            },
        )
    except (ClientError, BotoCoreError) as exc:
        raise StorageError("Could not configure bucket CORS.") from exc
