import { Navigate, Route, Routes } from 'react-router-dom';
import { RequireAuth, RequireRole } from './auth/guards';
import AppLayout from './components/layout/AppLayout';
import { MODULE_ROUTES } from './config/navigation';
import { ROLES } from './config/roles';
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
import ForbiddenPage from './pages/ForbiddenPage';
import InterviewBoardPage from './pages/interviews/InterviewBoardPage';
import LoginPage from './pages/LoginPage';
import NotFoundPage from './pages/NotFoundPage';
import PlaceholderPage from './pages/PlaceholderPage';

const { HR_ADMIN: HR, HIRING_MANAGER: HM } = ROLES;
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

      {/* Signed in, inside the layout */}
      <Route
        element={
          <RequireAuth>
            <AppLayout />
          </RequireAuth>
        }
      >
        <Route index element={<DashboardPage />} />
        {RECRUITMENT_ROUTES.map((route) => (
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
