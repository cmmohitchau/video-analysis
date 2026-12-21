from django.contrib import admin

from .models import Video


@admin.register(Video)
class VideoAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "user", "status", "size_bytes", "created_at")
    list_filter = ("status",)
    search_fields = ("title", "original_filename", "user__email")
    readonly_fields = (
        "user",
        "title",
        "original_filename",
        "content_type",
        "size_bytes",
        "storage_key",
        "status",
        "created_at",
        "updated_at",
    )

    def has_add_permission(self, request):
        return False
