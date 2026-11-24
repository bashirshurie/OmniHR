from rest_framework.routers import SimpleRouter

from .views import PayrollInputViewSet, PayrollPeriodViewSet, PayslipViewSet

router = SimpleRouter()
router.register("payroll-periods", PayrollPeriodViewSet, basename="payroll-period")
router.register("payroll-inputs", PayrollInputViewSet, basename="payroll-input")
router.register("payslips", PayslipViewSet, basename="payslip")

urlpatterns = router.urls
