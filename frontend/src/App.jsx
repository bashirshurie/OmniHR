import { Navigate, Route, Routes } from 'react-router-dom';
import { RequireAuth, RequireRole } from './auth/guards';
import AppLayout from './components/layout/AppLayout';
import { MODULE_ROUTES } from './config/navigation';
import { ALL_ROLES, ROLES } from './config/roles';
import ApprovalsPage from './pages/admin/ApprovalsPage';
import TimesheetsPage from './pages/admin/TimesheetsPage';
import ApplicationDetailPage from './pages/ats/ApplicationDetailPage';
import OfferDetailPage from './pages/ats/OfferDetailPage';
import OfferLetterPage from './pages/ats/OfferLetterPage';
import OffersPage from './pages/ats/OffersPage';
import PipelinePage from './pages/ats/PipelinePage';
import RequisitionDetailPage from './pages/ats/RequisitionDetailPage';
import RequisitionFormPage from './pages/ats/RequisitionFormPage';
import RequisitionsPage from './pages/ats/RequisitionsPage';
import CareersJobPage from './pages/careers/CareersJobPage';
import CareersJobsPage from './pages/careers/CareersJobsPage';
import CareersLayout from './pages/careers/CareersLayout';
import ChangePasswordPage from './pages/ChangePasswordPage';
import DashboardPage from './pages/DashboardPage';
import EmployeeDetailPage from './pages/employees/EmployeeDetailPage';
import EmployeesPage from './pages/employees/EmployeesPage';
import ForbiddenPage from './pages/ForbiddenPage';
import InterviewBoardPage from './pages/interviews/InterviewBoardPage';
import LoginPage from './pages/LoginPage';
import MyAttendancePage from './pages/me/MyAttendancePage';
import MyLeavePage from './pages/me/MyLeavePage';
import MyOnboardingPage from './pages/me/MyOnboardingPage';
import MyPayslipsPage from './pages/me/MyPayslipsPage';
import PayslipPage from './pages/me/PayslipPage';
import MyProfilePage from './pages/me/MyProfilePage';
import NotFoundPage from './pages/NotFoundPage';
import OnboardingDetailPage from './pages/onboarding/OnboardingDetailPage';
import OnboardingPage from './pages/onboarding/OnboardingPage';
import PayrollPeriodDetailPage from './pages/payroll/PayrollPeriodDetailPage';
import PayrollPeriodsPage from './pages/payroll/PayrollPeriodsPage';
import PayrollReportPage from './pages/payroll/PayrollReportPage';
import PlaceholderPage from './pages/PlaceholderPage';
import HolidaysPage from './pages/settings/HolidaysPage';
import LeaveTypesPage from './pages/settings/LeaveTypesPage';

const { HR_ADMIN: HR, HIRING_MANAGER: HM, PAYROLL_OFFICER: PAY } = ROLES;
const RECRUITERS = [HR, HM];

/** Recruitment pages (S1), all HR + HM; finer rules (owner, status) are inside the pages. */
const RECRUITMENT_ROUTES = [
  { path: '/ats/requisitions', element: <RequisitionsPage /> },
  { path: '/ats/requisitions/new', element: <RequisitionFormPage />, roles: [HM] },
  { path: '/ats/requisitions/:id', element: <RequisitionDetailPage /> },
  { path: '/ats/requisitions/:id/edit', element: <RequisitionFormPage />, roles: [HM] },
  { path: '/ats/pipeline', element: <PipelinePage /> },
  { path: '/ats/pipeline/:id', element: <ApplicationDetailPage /> },
  { path: '/ats/offers', element: <OffersPage /> },
  { path: '/ats/offers/:id', element: <OfferDetailPage /> },
  { path: '/interviews', element: <InterviewBoardPage /> },
];

/**
 * People pages (S2). The employee detail is open to every role on purpose: the server scopes it
 * and answers 404 out of scope (BR-33), so another employee's URL shows "not found", not 403.
 */
const PEOPLE_ROUTES = [
  { path: '/admin/employees', element: <EmployeesPage />, roles: [HR, HM, PAY] },
  { path: '/admin/employees/:id', element: <EmployeeDetailPage />, roles: ALL_ROLES },
  { path: '/admin/onboarding', element: <OnboardingPage />, roles: RECRUITERS },
  { path: '/admin/onboarding/:id', element: <OnboardingDetailPage />, roles: RECRUITERS },
  { path: '/me/profile', element: <MyProfilePage />, roles: ALL_ROLES },
  { path: '/me/onboarding', element: <MyOnboardingPage />, roles: ALL_ROLES },
];

/** Leave & attendance pages (S3). Data scope (own / team / all) is the server's (BR-33). */
const LEAVE_ROUTES = [
  { path: '/me/leave', element: <MyLeavePage />, roles: ALL_ROLES },
  { path: '/me/attendance', element: <MyAttendancePage />, roles: ALL_ROLES },
  { path: '/admin/approvals', element: <ApprovalsPage />, roles: RECRUITERS },
  { path: '/admin/timesheets', element: <TimesheetsPage />, roles: [HR, HM, PAY] },
  { path: '/settings/leave-types', element: <LeaveTypesPage />, roles: [HR] },
  { path: '/settings/holidays', element: <HolidaysPage />, roles: [HR] },
];

/**
 * Payroll pages (S4). Periods are HR + Payroll only (HM / Employee → permission page, D-45);
 * My payslips is every role's (own payslips; the server scopes, D-45).
 */
const PAYROLL_ROUTES = [
  { path: '/payroll', element: <PayrollPeriodsPage />, roles: [PAY, HR] },
  { path: '/payroll/:id', element: <PayrollPeriodDetailPage />, roles: [PAY, HR] },
  { path: '/me/payslips', element: <MyPayslipsPage />, roles: ALL_ROLES },
];

export default function App() {
  return (
    <Routes>
      {/* Public */}
      <Route path="/login" element={<LoginPage />} />
      <Route path="/careers" element={<Navigate to="/careers/omniteckno" replace />} />
      <Route path="/careers/:slug" element={<CareersLayout />}>
        <Route index element={<CareersJobsPage />} />
        <Route path="jobs/:jobId" element={<CareersJobPage />} />
      </Route>

      {/* Signed in, outside the layout */}
      <Route
        path="/change-password"
        element={
          <RequireAuth>
            <ChangePasswordPage />
          </RequireAuth>
        }
      />
      <Route
        path="/offers/:id/letter"
        element={
          <RequireAuth>
            <RequireRole roles={RECRUITERS}>
              <OfferLetterPage />
            </RequireRole>
          </RequireAuth>
        }
      />

      {/* Payslip print view: every role; anyone else's payslip is a server 404 (D-45). */}
      <Route
        path="/payslips/:id"
        element={
          <RequireAuth>
            <PayslipPage />
          </RequireAuth>
        }
      />

      {/* Payroll report print view: HR + Payroll only, like the periods (D-45). */}
      <Route
        path="/payroll/:id/report"
        element={
          <RequireAuth>
            <RequireRole roles={[PAY, HR]}>
              <PayrollReportPage />
            </RequireRole>
          </RequireAuth>
        }
      />

      {/* Signed in, inside the layout */}
      <Route
        element={
          <RequireAuth>
            <AppLayout />
          </RequireAuth>
        }
      >
        <Route index element={<DashboardPage />} />
        {[...RECRUITMENT_ROUTES, ...PEOPLE_ROUTES, ...LEAVE_ROUTES, ...PAYROLL_ROUTES].map((route) => (
          <Route
            key={route.path}
            path={route.path}
            element={<RequireRole roles={route.roles ?? RECRUITERS}>{route.element}</RequireRole>}
          />
        ))}
        {MODULE_ROUTES.filter((item) => item.slice).map((item) => (
          <Route
            key={item.to}
            path={item.to}
            element={
              <RequireRole roles={item.roles}>
                <PlaceholderPage item={item} />
              </RequireRole>
            }
          />
        ))}
        <Route path="/403" element={<ForbiddenPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
