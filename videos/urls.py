from django.urls import path

from .views import PresignUploadView, VideoDetailView, VideoListCreateView

app_name = "videos"

urlpatterns = [
    path("", VideoListCreateView.as_view(), name="list"),
    path("presign/", PresignUploadView.as_view(), name="presign"),
    path("<int:pk>/", VideoDetailView.as_view(), name="detail"),
]
