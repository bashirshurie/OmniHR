import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from './AuthProvider';
import SplashScreen from '../pages/SplashScreen';
import ForbiddenPage from '../pages/ForbiddenPage';

/** Signed-in users only; a user with must_change_password can only reach /change-password (BR-34). */
export function RequireAuth({ children }) {
  const { status, user, bootError, retryBootstrap } = useAuth();
  const location = useLocation();

  if (status === 'loading') return <SplashScreen error={bootError} onRetry={retryBootstrap} />;
  if (status !== 'authenticated') {
    return <Navigate to="/login" replace state={{ from: location }} />;
  }
  if (user.must_change_password && location.pathname !== '/change-password') {
    return <Navigate to="/change-password" replace />;
  }
  return children ?? <Outlet />;
}

/** Only the given roles; others see the permission-denied page at the same URL. */
export function RequireRole({ roles, children }) {
  const { user } = useAuth();
  if (!user || !roles.includes(user.role)) return <ForbiddenPage />;
  return children ?? <Outlet />;
}
