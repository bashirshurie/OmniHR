import { lazy, Suspense } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { RequireAuth, RequireRole } from './auth/guards';
import AppLayout from './components/layout/AppLayout';
import { PageSkeleton } from './components/ui/QueryState';
import { ALL_ROLES, ROLES } from './config/roles';
import ChangePasswordPage from './pages/ChangePasswordPage';
import DashboardPage from './pages/DashboardPage';
import ForbiddenPage from './pages/ForbiddenPage';
import LoginPage from './pages/LoginPage';
import NotFoundPage from './pages/NotFoundPage';
import SplashScreen from './pages/SplashScreen';

/*
 * Route-level code splitting (S5-b): the shell (login, layout, dashboard, error pages) is in the
 * main bundle; every module page is its own chunk, loaded on first visit. Recharts is imported
 * only by the Reports page, so it never loads anywhere else. Inside the layout the fallback is
 * the standard page skeleton (the sidebar stays); outside it (print views, careers) the splash.
 */
// Recruitment (S1)
const RequisitionsPage = lazy(() => import('./pages/ats/RequisitionsPage'));
const RequisitionFormPage = lazy(() => import('./pages/ats/RequisitionFormPage'));
const RequisitionDetailPage = lazy(() => import('./pages/ats/RequisitionDetailPage'));
const PipelinePage = lazy(() => import('./pages/ats/PipelinePage'));
const ApplicationDetailPage = lazy(() => import('./pages/ats/ApplicationDetailPage'));
const OffersPage = lazy(() => import('./pages/ats/OffersPage'));
const OfferDetailPage = lazy(() => import('./pages/ats/OfferDetailPage'));
const InterviewBoardPage = lazy(() => import('./pages/interviews/InterviewBoardPage'));
// Careers site (public)
const CareersLayout = lazy(() => import('./pages/careers/CareersLayout'));
const CareersJobsPage = lazy(() => import('./pages/careers/CareersJobsPage'));
const CareersJobPage = lazy(() => import('./pages/careers/CareersJobPage'));
// People (S2)
const EmployeesPage = lazy(() => import('./pages/employees/EmployeesPage'));
const EmployeeDetailPage = lazy(() => import('./pages/employees/EmployeeDetailPage'));
const OnboardingPage = lazy(() => import('./pages/onboarding/OnboardingPage'));
const OnboardingDetailPage = lazy(() => import('./pages/onboarding/OnboardingDetailPage'));
const MyProfilePage = lazy(() => import('./pages/me/MyProfilePage'));
const MyOnboardingPage = lazy(() => import('./pages/me/MyOnboardingPage'));
// Leave & attendance (S3)
const MyLeavePage = lazy(() => import('./pages/me/MyLeavePage'));
const MyAttendancePage = lazy(() => import('./pages/me/MyAttendancePage'));
const ApprovalsPage = lazy(() => import('./pages/admin/ApprovalsPage'));
const TimesheetsPage = lazy(() => import('./pages/admin/TimesheetsPage'));
const LeaveTypesPage = lazy(() => import('./pages/settings/LeaveTypesPage'));
const HolidaysPage = lazy(() => import('./pages/settings/HolidaysPage'));
// Payroll (S4)
const PayrollPeriodsPage = lazy(() => import('./pages/payroll/PayrollPeriodsPage'));
const PayrollPeriodDetailPage = lazy(() => import('./pages/payroll/PayrollPeriodDetailPage'));
const MyPayslipsPage = lazy(() => import('./pages/me/MyPayslipsPage'));
// Reviews, offboarding, reports, audit (S5)
const ReviewsPage = lazy(() => import('./pages/reviews/ReviewsPage'));
const ReviewFormPage = lazy(() => import('./pages/reviews/ReviewFormPage'));
const ReviewDetailPage = lazy(() => import('./pages/reviews/ReviewDetailPage'));
const MyReviewsPage = lazy(() => import('./pages/me/MyReviewsPage'));
const OffboardingPage = lazy(() => import('./pages/offboarding/OffboardingPage'));
const OffboardingDetailPage = lazy(() => import('./pages/offboarding/OffboardingDetailPage'));
const AuditLogPage = lazy(() => import('./pages/admin/AuditLogPage'));
const ReportsPage = lazy(() => import('./pages/reports/ReportsPage'));
// Print views (outside the layout)
const OfferLetterPage = lazy(() => import('./pages/ats/OfferLetterPage'));
const PayslipPage = lazy(() => import('./pages/me/PayslipPage'));
const PayrollReportPage = lazy(() => import('./pages/payroll/PayrollReportPage'));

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

/**
 * S5 pages. Reviews: write HR + HM; the detail is every role's (server scope, drafts of yourself
 * 404, D-49). Offboarding: HR + HM + Payroll (read) (D-48). Audit: HR. Reports: no Employee (D-47).
 */
const S5_ROUTES = [
  { path: '/admin/reviews', element: <ReviewsPage />, roles: RECRUITERS },
  { path: '/admin/reviews/new', element: <ReviewFormPage />, roles: RECRUITERS },
  { path: '/admin/reviews/:id/edit', element: <ReviewFormPage />, roles: RECRUITERS },
  { path: '/reviews/:id', element: <ReviewDetailPage />, roles: ALL_ROLES },
  { path: '/me/reviews', element: <MyReviewsPage />, roles: ALL_ROLES },
  { path: '/admin/offboarding', element: <OffboardingPage />, roles: [HR, HM, PAY] },
  { path: '/admin/offboarding/:id', element: <OffboardingDetailPage />, roles: [HR, HM, PAY] },
  { path: '/admin/audit', element: <AuditLogPage />, roles: [HR] },
  { path: '/reports', element: <ReportsPage />, roles: [HR, HM, PAY] },
];

/** A signed-in page outside the layout (print views), lazily loaded behind the splash screen. */
function Standalone({ roles, children }) {
  return (
    <RequireAuth>
      <Suspense fallback={<SplashScreen />}>{roles ? <RequireRole roles={roles}>{children}</RequireRole> : children}</Suspense>
    </RequireAuth>
  );
}

export default function App() {
  return (
    <Routes>
      {/* Public */}
      <Route path="/login" element={<LoginPage />} />
      <Route path="/careers" element={<Navigate to="/careers/omniteckno" replace />} />
      <Route
        path="/careers/:slug"
        element={
          <Suspense fallback={<SplashScreen />}>
            <CareersLayout />
          </Suspense>
        }
      >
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
          <Standalone roles={RECRUITERS}>
            <OfferLetterPage />
          </Standalone>
        }
      />

      {/* Payslip print view: every role; anyone else's payslip is a server 404 (D-45). */}
      <Route
        path="/payslips/:id"
        element={
          <Standalone>
            <PayslipPage />
          </Standalone>
        }
      />

      {/* Payroll report print view: HR + Payroll only, like the periods (D-45). */}
      <Route
        path="/payroll/:id/report"
        element={
          <Standalone roles={[PAY, HR]}>
            <PayrollReportPage />
          </Standalone>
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
        {[...RECRUITMENT_ROUTES, ...PEOPLE_ROUTES, ...LEAVE_ROUTES, ...PAYROLL_ROUTES, ...S5_ROUTES].map((route) => (
          <Route
            key={route.path}
            path={route.path}
            element={
              <RequireRole roles={route.roles ?? RECRUITERS}>
                <Suspense fallback={<PageSkeleton />}>{route.element}</Suspense>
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
