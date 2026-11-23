from django.urls import include, path
from rest_framework.routers import SimpleRouter

from config.urls import urlpatterns as project_urlpatterns

from .views import FolderStatsView, FolderViewSet, NoteViewSet

router = SimpleRouter()
router.register("folders", FolderViewSet, basename="test-folder")
router.register("notes", NoteViewSet, basename="test-note")

urlpatterns = [
    path("api/v1/test/folder-stats/", FolderStatsView.as_view(), name="test-folder-stats"),
    path("api/v1/test/", include(router.urls)),
    *project_urlpatterns,
]
