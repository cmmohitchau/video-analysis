from django.conf import settings
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from config import storage

from ..serializers import (
    PresignUploadResponseSerializer,
    PresignUploadSerializer,
)
from ..upload_rules import build_storage_key


class PresignUploadView(APIView):
    """Hand the browser a short-lived URL for a direct PUT to RustFS."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "video_upload"

    @extend_schema(
        request=PresignUploadSerializer,
        responses={200: PresignUploadResponseSerializer},
    )
    def post(self, request):
        serializer = PresignUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        storage_key = build_storage_key(request.user.id, data["extension"])
        try:
            upload_url = storage.presign_put(storage_key, data["content_type"])
        except storage.StorageError:
            return Response(
                {"detail": "Object storage is unavailable."},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        return Response(
            {
                "storage_key": storage_key,
                "upload_url": upload_url,
                "method": "PUT",
                "headers": {"Content-Type": data["content_type"]},
                "expires_in": settings.RUSTFS_PRESIGN_EXPIRY,
            }
        )
