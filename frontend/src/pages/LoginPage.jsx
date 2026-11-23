import { useState } from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { applyFieldErrors } from '../api/errors';
import { useAuth } from '../auth/AuthProvider';
import Button from '../components/ui/Button';
import FormField from '../components/ui/FormField';
import { AlertIcon } from '../components/ui/icons';
import { cx } from '../lib/cx';
import AuthShell from './AuthShell';
import SplashScreen from './SplashScreen';

const schema = z.object({
  email: z.string().trim().min(1, 'Email is required.').pipe(z.email('Enter a valid email address.')),
  password: z.string().min(1, 'Password is required.'),
});

/** Only same-app paths from router state (never an absolute or protocol-relative URL). */
function safeRedirect(location) {
  const from = location.state?.from;
  const path = from ? `${from.pathname ?? ''}${from.search ?? ''}` : '';
  return path.startsWith('/') && !path.startsWith('//') && path !== '/login' ? path : '/';
}

function throttleMessage(error) {
  const seconds = error.retryAfter ?? Number.parseInt(error.message.match(/(\d+)\s*second/)?.[1], 10);
  return Number.isFinite(seconds)
    ? `Too many sign-in attempts. Please wait ${seconds} seconds and try again.`
    : 'Too many sign-in attempts. Please wait a minute and try again.';
}

export default function LoginPage() {
  const { status, user, login } = useAuth();
  const location = useLocation();
  const [banner, setBanner] = useState(null); // {tone: 'warning' | 'danger', message}

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm({ resolver: zodResolver(schema), defaultValues: { email: '', password: '' } });

  if (status === 'loading') return <SplashScreen />;
  if (status === 'authenticated') {
    return <Navigate to={user.must_change_password ? '/change-password' : safeRedirect(location)} replace />;
  }

  async function onSubmit(values) {
    setBanner(null);
    try {
      await login(values.email, values.password);
    } catch (error) {
      if (error.status === 429 || error.code === 'throttled') {
        setBanner({ tone: 'warning', message: throttleMessage(error) });
      } else if (error.code === 'invalid_credentials') {
        setError('password', { type: 'server', message: 'Invalid email or password.' }, { shouldFocus: true });
      } else {
        const message = applyFieldErrors(error, setError, ['email', 'password']);
        if (message) setBanner({ tone: 'danger', message });
      }
    }
  }

  return (
    <AuthShell>
      <h2 className="text-2xl font-semibold text-ink">Sign in</h2>
      <p className="mt-1 text-sm text-muted">Use your OmniHR work account.</p>

      {banner && (
        <div
          role="alert"
          className={cx(
            'mt-6 flex items-start gap-2 rounded-omni border px-3 py-2.5 text-sm',
            banner.tone === 'warning'
              ? 'border-warning/30 bg-warning/10 text-warning'
              : 'border-danger/30 bg-danger/10 text-danger',
          )}
        >
          <AlertIcon className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{banner.message}</span>
        </div>
      )}

      <form onSubmit={handleSubmit(onSubmit)} noValidate className="mt-6 space-y-4">
        <FormField
          label="Email"
          type="email"
          autoComplete="username"
          inputMode="email"
          required
          error={errors.email?.message}
          {...register('email')}
        />
        <FormField
          label="Password"
          type="password"
          autoComplete="current-password"
          required
          error={errors.password?.message}
          {...register('password')}
        />
        <Button type="submit" loading={isSubmitting} className="w-full">
          Sign in
        </Button>
      </form>
    </AuthShell>
  );
}
