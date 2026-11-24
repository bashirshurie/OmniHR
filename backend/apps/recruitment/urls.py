from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import (
    ApplicationViewSet,
    InterviewViewSet,
    JobViewSet,
    OfferViewSet,
    PublicApplicationCreateView,
    PublicJobViewSet,
)

router = SimpleRouter()
router.register("jobs", JobViewSet, basename="job")
router.register("applications", ApplicationViewSet, basename="application")
router.register("interviews", InterviewViewSet, basename="interview")
router.register("offers", OfferViewSet, basename="offer")
router.register(
    r"public/companies/(?P<slug>[-a-zA-Z0-9_]+)/jobs", PublicJobViewSet, basename="public-job"
)

urlpatterns = [
    path(
        "public/companies/<slug:slug>/applications/",
        PublicApplicationCreateView.as_view(),
        name="public-application-create",
    ),
    *router.urls,
]
