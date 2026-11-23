import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { applyFieldErrors } from '../api/errors';
import { useAuth } from '../auth/AuthProvider';
import Button from '../components/ui/Button';
import FormField from '../components/ui/FormField';
import { AlertIcon } from '../components/ui/icons';
import { useToast } from '../components/ui/Toast';
import AuthShell from './AuthShell';

const schema = z
  .object({
    current_password: z.string().min(1, 'Current password is required.'),
    new_password: z.string().min(8, 'Use at least 8 characters.'),
    confirm_password: z.string().min(1, 'Repeat the new password.'),
  })
  .refine((values) => values.new_password === values.confirm_password, {
    path: ['confirm_password'],
    message: 'Passwords do not match.',
  });

/** BR-34: forced after a temporary password; also reachable voluntarily. */
export default function ChangePasswordPage() {
  const { user, changePassword, logout } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const [formError, setFormError] = useState(null);
  const forced = user.must_change_password;

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm({
    resolver: zodResolver(schema),
    defaultValues: { current_password: '', new_password: '', confirm_password: '' },
  });

  async function onSubmit({ current_password, new_password }) {
    setFormError(null);
    try {
      await changePassword({ current_password, new_password });
      toast.success('Your password has been changed.');
      navigate('/', { replace: true });
    } catch (error) {
      const message = applyFieldErrors(error, setError, ['current_password', 'new_password']);
      if (message) setFormError(message);
    }
  }

  async function handleLogout() {
    await logout();
    navigate('/login', { replace: true });
  }

  return (
    <AuthShell>
      <h2 className="text-2xl font-semibold text-ink">Change your password</h2>
      <p className="mt-1 text-sm text-muted">
        {forced
          ? `Welcome, ${user.full_name}. You signed in with a temporary password — choose a new one to continue.`
          : 'Choose a new password. Other devices will be signed out.'}
      </p>

      {formError && (
        <div
          role="alert"
          className="mt-6 flex items-start gap-2 rounded-omni border border-danger/30 bg-danger/10 px-3 py-2.5 text-sm text-danger"
        >
          <AlertIcon className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{formError}</span>
        </div>
      )}

      <form onSubmit={handleSubmit(onSubmit)} noValidate className="mt-6 space-y-4">
        <FormField
          label="Current password"
          type="password"
          autoComplete="current-password"
          required
          error={errors.current_password?.message}
          {...register('current_password')}
        />
        <FormField
          label="New password"
          type="password"
          autoComplete="new-password"
          required
          hint="At least 8 characters; not too common and not similar to your name or email."
          error={errors.new_password?.message}
          {...register('new_password')}
        />
        <FormField
          label="Confirm new password"
          type="password"
          autoComplete="new-password"
          required
          error={errors.confirm_password?.message}
          {...register('confirm_password')}
        />
        <Button type="submit" loading={isSubmitting} className="w-full">
          Change password
        </Button>
      </form>

      <p className="mt-6 text-center text-sm text-muted">
        {forced ? (
          <button type="button" onClick={handleLogout} className="font-medium text-primary hover:underline">
            Sign out instead
          </button>
        ) : (
          <Link to="/" className="font-medium text-primary hover:underline">
            Back to dashboard
          </Link>
        )}
      </p>
    </AuthShell>
  );
}
