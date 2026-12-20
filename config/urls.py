"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
"""
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/users/', include('users.urls')),
    path('api/videos/', include('videos.urls')),
    path('api/analysis/', include('analysis.urls')),
    path('api/results/', include('results.urls')),
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    
    # Renders the interactive Swagger UI (Your Postman-like dashboard)
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
]
