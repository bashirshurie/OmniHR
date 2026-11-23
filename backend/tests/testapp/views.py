"""Test-only API (mounted by tests/testapp/urls.py via @pytest.mark.urls) that exercises the
tenancy building blocks the way S1+ ViewSets will use them."""

from rest_framework import viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.tenancy import (
    TenantModelSerializer,
    TenantScopedAPIViewMixin,
    TenantScopedViewSetMixin,
)

from .models import Folder, Note


class FolderSerializer(TenantModelSerializer):
    class Meta:
        model = Folder
        fields = ["id", "company", "name"]


class NoteSerializer(TenantModelSerializer):
    class Meta:
        model = Note
        fields = ["id", "company", "title", "folder", "assignee"]


class FolderViewSet(TenantScopedViewSetMixin, viewsets.ModelViewSet):
    queryset = Folder.objects.all()
    serializer_class = FolderSerializer


class NoteViewSet(TenantScopedViewSetMixin, viewsets.ModelViewSet):
    queryset = Note.objects.all()
    serializer_class = NoteSerializer


class FolderStatsView(TenantScopedAPIViewMixin, APIView):
    """A non-generic, report-style view (like S5 reports/summary)."""

    def get(self, request):
        return Response({"company": self.company.slug, "folders": self.scope(Folder.objects.all()).count()})
