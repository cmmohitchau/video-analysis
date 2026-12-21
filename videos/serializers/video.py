from django.conf import settings
from rest_framework import serializers

from ..models import Video
from ..upload_rules import (
    ALLOWED_UPLOAD_TYPES,
    expected_content_type,
    filename_extension,
    parse_storage_key,
)


class PresignUploadSerializer(serializers.Serializer):
    filename = serializers.CharField(max_length=255)
    content_type = serializers.CharField(max_length=100)
    size_bytes = serializers.IntegerField(min_value=1)

    def validate(self, attrs):
        extension = filename_extension(attrs["filename"])
        if extension is None:
            allowed = ", ".join(sorted(ALLOWED_UPLOAD_TYPES))
            raise serializers.ValidationError(
                {"filename": f"Unsupported file type. Allowed: {allowed}."}
            )

        expected = expected_content_type(extension)
        declared = attrs["content_type"].strip().lower()
        if declared != expected:
            raise serializers.ValidationError(
                {"content_type": f"{extension} uploads must use {expected}."}
            )

        if attrs["size_bytes"] > settings.RUSTFS_MAX_UPLOAD_BYTES:
            raise serializers.ValidationError(
                {
                    "size_bytes": (
                        "File is larger than the "
                        f"{settings.RUSTFS_MAX_UPLOAD_BYTES} byte limit."
                    )
                }
            )

        attrs["extension"] = extension
        attrs["content_type"] = declared
        return attrs


class PresignUploadResponseSerializer(serializers.Serializer):
    storage_key = serializers.CharField()
    upload_url = serializers.CharField()
    method = serializers.CharField()
    headers = serializers.DictField(child=serializers.CharField())
    expires_in = serializers.IntegerField()


class VideoCreateSerializer(serializers.Serializer):
    storage_key = serializers.CharField(max_length=255)
    original_filename = serializers.CharField(max_length=255)
    title = serializers.CharField(
        max_length=255, required=False, allow_blank=False
    )
    content_type = serializers.CharField(
        max_length=100, required=False, allow_blank=False
    )

    def validate_storage_key(self, value):
        parsed = parse_storage_key(value)
        if parsed is None:
            raise serializers.ValidationError("Invalid storage key.")
        if parsed[0] != self.context["request"].user.id:
            raise serializers.ValidationError(
                "This storage key belongs to another user."
            )
        if Video.objects.filter(storage_key=value).exists():
            raise serializers.ValidationError(
                "This upload has already been registered."
            )
        return value

    def validate(self, attrs):
        _, extension = parse_storage_key(attrs["storage_key"])
        expected = expected_content_type(extension)

        declared = attrs.get("content_type")
        if declared is not None and declared.strip().lower() != expected:
            raise serializers.ValidationError(
                {"content_type": f"Uploaded objects of this type must be {expected}."}
            )

        if filename_extension(attrs["original_filename"]) != extension:
            raise serializers.ValidationError(
                {
                    "original_filename": (
                        "The filename extension must match the uploaded object."
                    )
                }
            )

        # Keep only the file name, never a client-supplied path.
        attrs["original_filename"] = (
            str(attrs["original_filename"]).replace("\\", "/").rsplit("/", 1)[-1]
        )
        attrs["expected_content_type"] = expected
        return attrs


def default_title(filename: str) -> str:
    """Derive a human title from the original filename's stem."""
    name = str(filename).replace("\\", "/").rsplit("/", 1)[-1]
    stem = name.rsplit(".", 1)[0] or "Untitled video"
    return stem[:255]


class VideoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Video
        fields = [
            "id",
            "title",
            "original_filename",
            "content_type",
            "size_bytes",
            "storage_key",
            "status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields
