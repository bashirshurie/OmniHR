from rest_framework.routers import SimpleRouter

from .views import (
    LeaveBalanceViewSet,
    LeaveLedgerViewSet,
    LeaveRequestViewSet,
    LeaveTypeViewSet,
    PublicHolidayViewSet,
)

router = SimpleRouter()
router.register("leave-types", LeaveTypeViewSet, basename="leave-type")
router.register("public-holidays", PublicHolidayViewSet, basename="public-holiday")
router.register("leave-balances", LeaveBalanceViewSet, basename="leave-balance")
router.register("leave-ledger", LeaveLedgerViewSet, basename="leave-ledger")
router.register("leave-requests", LeaveRequestViewSet, basename="leave-request")

urlpatterns = router.urls
