from django.urls import include, path

from jobs import errors

urlpatterns = [path("api/", include("jobs.urls"))]

handler400 = errors.bad_request
handler403 = errors.permission_denied
handler404 = errors.page_not_found
handler500 = errors.server_error
