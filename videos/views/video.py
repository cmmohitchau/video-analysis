from django.conf import settings
from django.db import IntegrityError
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from config import storage

from ..models import Video
from ..pagination import VideoPagination
from ..serializers import VideoCreateSerializer, VideoSerializer
from ..serializers.video import default_title


@extend_schema_view(
    create=extend_schema(
        request=VideoCreateSerializer,
        responses={201: VideoSerializer},
    ),
)
class VideoListCreateView(generics.ListCreateAPIView):
    serializer_class = VideoSerializer
    pagination_class = VideoPagination
    throttle_scope = "video_upload"

    def get_serializer_class(self):
        if self.request.method == "POST":
            return VideoCreateSerializer
        return VideoSerializer

    def get_queryset(self):
        queryset = Video.objects.filter(user=self.request.user)
        status_filter = self.request.query_params.get("status")
        if status_filter is not None:
            if status_filter not in Video.Status.values:
                raise ValidationError(
                    {
                        "status": [
                            "Invalid status. Choose from: "
                            f"{', '.join(Video.Status.values)}."
                        ]
                    }
                )
            queryset = queryset.filter(status=status_filter)
        return queryset

    def get_throttles(self):
        # Only registering a video is rate limited; browsing is not.
        if self.request.method == "POST":
            return [ScopedRateThrottle()]
        return []

    def create(self, request, *args, **kwargs):
        serializer = VideoCreateSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        storage_key = data["storage_key"]

        try:
            head = storage.head_object(storage_key)
        except storage.StorageError:
            return Response(
                {"detail": "Object storage is unavailable."},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        if head is None:
            return Response(
                {"storage_key": ["No uploaded object was found for this key."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        size_bytes = int(head.get("ContentLength") or 0)
        stored_content_type = (
            str(head.get("ContentType") or "").split(";")[0].strip().lower()
        )
        expected_content_type = data["expected_content_type"]

        problem = None
        if size_bytes <= 0:
            problem = "The uploaded object is empty."
        elif size_bytes > settings.RUSTFS_MAX_UPLOAD_BYTES:
            problem = (
                "The uploaded object is larger than the "
                f"{settings.RUSTFS_MAX_UPLOAD_BYTES} byte limit."
            )
        elif stored_content_type != expected_content_type:
            problem = (
                "The uploaded object has an unexpected content type "
                f"({stored_content_type or 'unknown'})."
            )

        if problem is not None:
            # A rejected upload never becomes a video row; don't leave the
            # object behind either.
            try:
                storage.delete_object(storage_key)
            except storage.StorageError:
                pass
            return Response(
                {"storage_key": [problem]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            video = Video.objects.create(
                user=request.user,
                title=data.get("title") or default_title(data["original_filename"]),
                original_filename=data["original_filename"],
                content_type=expected_content_type,
                size_bytes=size_bytes,
                storage_key=storage_key,
            )
        except IntegrityError:
            return Response(
                {"storage_key": ["This upload has already been registered."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            VideoSerializer(video).data, status=status.HTTP_201_CREATED
        )


class VideoDetailView(generics.RetrieveDestroyAPIView):
    serializer_class = VideoSerializer

    def get_queryset(self):
        return Video.objects.filter(user=self.request.user)

    def destroy(self, request, *args, **kwargs):
        video = self.get_object()
        try:
            storage.delete_object(video.storage_key)
        except storage.StorageError:
            return Response(
                {
                    "detail": (
                        "Object storage is unavailable; the video was not "
                        "deleted."
                    )
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )
        video.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
