from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import AttendanceViewSet, TimesheetView

router = SimpleRouter()
router.register("attendance", AttendanceViewSet, basename="attendance")

urlpatterns = [
    path("timesheets/", TimesheetView.as_view(), name="timesheets"),
    *router.urls,
]
