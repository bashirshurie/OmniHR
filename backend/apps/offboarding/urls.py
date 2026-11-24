from rest_framework.routers import SimpleRouter

from .views import OffboardingViewSet

router = SimpleRouter()
router.register("offboardings", OffboardingViewSet, basename="offboarding")

urlpatterns = router.urls
