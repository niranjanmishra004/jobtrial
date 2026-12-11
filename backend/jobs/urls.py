from django.urls import path

from . import views

urlpatterns = [
    path("health/", views.health),
    path("parse-resume/", views.parse_resume),
    path("suggest-roles/", views.suggest_roles),
    path("auth/google/", views.google_auth),
    path("search/", views.search),
]
