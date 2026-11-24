from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import EmployeeViewSet, MyEmployeeView, OnboardingTaskViewSet

router = SimpleRouter()
router.register("employees", EmployeeViewSet, basename="employee")
router.register("onboarding-tasks", OnboardingTaskViewSet, basename="onboarding-task")

urlpatterns = [
    path("me/employee/", MyEmployeeView.as_view(), name="me-employee"),
    *router.urls,
]
