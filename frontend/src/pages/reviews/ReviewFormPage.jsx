import { useEffect, useRef, useState } from 'react';
import { Navigate, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { Controller, useForm, useWatch } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { REVIEW_KEYS, reviewsApi } from '../../api/performance';
import { useAuth } from '../../auth/AuthProvider';
import Alert from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import Card from '../../components/ui/Card';
import ConfirmDialog from '../../components/ui/ConfirmDialog';
import FormField from '../../components/ui/FormField';
import PageHeader from '../../components/ui/PageHeader';
import QueryState from '../../components/ui/QueryState';
import { useApiAction } from '../../hooks/useApiAction';
import { showFormError } from '../../features/recruitment/formErrors';
import {
  computeOverall,
  CRITERIA,
  formatOverall,
  formatPeriod,
  periodOf,
  periodOptions,
} from '../../features/reviews/constants';
import { useReviewableEmployees } from '../../features/reviews/lookups';
import RatingInput from '../../features/reviews/RatingInput';

const rating = z.string().regex(/^[1-5]?$/);
const text = z.string().max(5000, 'At most 5000 characters.');

const schema = z.object({
  employee: z.string().min(1, 'Choose an employee.'),
  period: z.string().regex(/^\d{4}-H[12]$/, 'Choose a period.'),
  quality: rating,
  delivery: rating,
  teamwork: rating,
  communication: rating,
  goals: text,
  strengths: text,
  improvements: text,
});

const FIELDS = Object.keys(schema.shape);

function toForm(review, preset) {
  const value = (v) => (v == null ? '' : String(v));
  return {
    employee: review ? String(review.employee) : (preset ?? ''),
    period: review?.period ?? periodOf(),
    quality: value(review?.quality),
    delivery: value(review?.delivery),
    teamwork: value(review?.teamwork),
    communication: value(review?.communication),
    goals: review?.goals ?? '',
    strengths: review?.strengths ?? '',
    improvements: review?.improvements ?? '',
  };
}

/** Form values → API body. Empty ratings are null (allowed while draft, D-49). */
function toBody(values, { withEmployee }) {
  const body = {
    period: values.period,
    goals: values.goals,
    strengths: values.strengths,
    improvements: values.improvements,
  };
  for (const { key } of CRITERIA) body[key] = values[key] ? Number(values[key]) : null;
  if (withEmployee) body.employee = Number(values.employee);
  return body;
}

function ReviewForm({ review }) {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const isNew = !review;
  const [banner, setBanner] = useState(null);
  const [confirming, setConfirming] = useState(false);
  const employees = useReviewableEmployees(user, { enabled: isNew });

  const {
    register,
    control,
    handleSubmit,
    setError,
    reset,
    formState: { errors, isDirty },
  } = useForm({ resolver: zodResolver(schema), defaultValues: toForm(review, searchParams.get('employee')) });

  useEffect(() => reset(toForm(review, searchParams.get('employee'))), [review, reset, searchParams]);

  const values = useWatch({ control });
  const overall = computeOverall(values);

  const onError = (error) => {
    setConfirming(false);
    return showFormError(error, setError, FIELDS, setBanner);
  };

  /** Create or update the draft; returns the saved review. */
  const save = (formValues) =>
    isNew
      ? reviewsApi.create(toBody(formValues, { withEmployee: true }))
      : reviewsApi.update(review.id, toBody(formValues, { withEmployee: false }));

  const saveDraft = useApiAction(save, {
    success: 'Draft saved.',
    onSuccess: (saved) => {
      if (isNew) navigate(`/admin/reviews/${saved.id}/edit`, { replace: true });
      else reset(toForm(saved));
    },
    onError,
  });

  // A new review is created as a draft first; if submitting it then fails, continue on the draft's
  // edit page so a retry updates that draft instead of creating a second one (BR-31).
  const createdId = useRef(null);
  const submit = useApiAction(
    async (formValues) => {
      const saved = await save(formValues);
      if (isNew) createdId.current = saved.id;
      return reviewsApi.submit(saved.id);
    },
    {
      success: (saved) => `Review submitted. ${saved.employee_name} can now read and acknowledge it.`,
      onSuccess: (saved) => navigate(`/reviews/${saved.id}`, { replace: true }),
      onError: (error) => {
        if (createdId.current) {
          // The page remounts on the edit URL, so the error goes to a toast instead of the banner.
          navigate(`/admin/reviews/${createdId.current}/edit`, { replace: true });
          return false;
        }
        return onError(error);
      },
    },
  );

  const busy = saveDraft.isPending || submit.isPending;

  /** Submitting needs all four ratings (D-49); show which are missing before asking to confirm. */
  function requestSubmit(formValues) {
    const missing = CRITERIA.filter(({ key }) => !formValues[key]);
    if (missing.length) {
      missing.forEach(({ key }) => setError(key, { type: 'required', message: 'Rate this before submitting.' }));
      setBanner('Rate all four areas before submitting. You can save a draft at any time.');
      return;
    }
    setConfirming(true);
  }

  return (
    <form
      noValidate
      onSubmit={handleSubmit((formValues) => {
        setBanner(null);
        saveDraft.mutate(formValues);
      })}
      className="space-y-6"
    >
      {banner && <Alert tone="danger">{banner}</Alert>}

      <Card title="Employee and period">
        <div className="grid gap-4 sm:grid-cols-2">
          {isNew ? (
            <FormField
              as="select"
              label="Employee"
              required
              error={errors.employee?.message}
              disabled={busy}
              hint={user.role === 'HIRING_MANAGER' ? 'You can review the employees you manage.' : undefined}
              {...register('employee')}
            >
              <option value="">{employees.isLoading ? 'Loading…' : 'Choose an employee'}</option>
              {(employees.data ?? []).map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </FormField>
          ) : (
            <div>
              <p className="text-sm font-medium text-ink">Employee</p>
              <p className="mt-2 text-sm text-ink">
                {review.employee_name} <span className="font-mono text-muted">({review.employee_no})</span>
              </p>
            </div>
          )}
          <FormField as="select" label="Period" required error={errors.period?.message} disabled={busy} {...register('period')}>
            {periodOptions().map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </FormField>
        </div>
      </Card>

      <Card
        title="Ratings"
        actions={
          <p className="text-sm text-ink" aria-live="polite">
            Overall <span className="font-semibold">{overall ? formatOverall(overall) : '— (rate all four)'}</span>
          </p>
        }
      >
        <div className="grid gap-6 md:grid-cols-2">
          {CRITERIA.map((criterion) => (
            <Controller
              key={criterion.key}
              name={criterion.key}
              control={control}
              render={({ field }) => (
                <RatingInput
                  label={criterion.label}
                  hint={criterion.hint}
                  value={field.value}
                  onChange={field.onChange}
                  error={errors[criterion.key]?.message}
                  disabled={busy}
                />
              )}
            />
          ))}
        </div>
        <p className="mt-4 text-xs text-muted">1 Poor · 2 Needs improvement · 3 Meets · 4 Exceeds · 5 Outstanding</p>
      </Card>

      <Card title="Feedback">
        <div className="space-y-4">
          <FormField as="textarea" label="Goals" maxLength={5000} error={errors.goals?.message} disabled={busy} {...register('goals')} />
          <FormField
            as="textarea"
            label="Strengths"
            maxLength={5000}
            error={errors.strengths?.message}
            disabled={busy}
            {...register('strengths')}
          />
          <FormField
            as="textarea"
            label="Areas to improve"
            maxLength={5000}
            error={errors.improvements?.message}
            disabled={busy}
            {...register('improvements')}
          />
        </div>
      </Card>

      <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
        <Button variant="secondary" onClick={() => navigate(review ? `/reviews/${review.id}` : '/admin/reviews')} disabled={busy}>
          Cancel
        </Button>
        <Button type="submit" variant="secondary" loading={saveDraft.isPending} disabled={busy || (!isNew && !isDirty)}>
          Save draft
        </Button>
        <Button
          onClick={handleSubmit((formValues) => {
            setBanner(null);
            requestSubmit(formValues);
          })}
          loading={submit.isPending}
          disabled={busy}
        >
          Submit review
        </Button>
      </div>

      <ConfirmDialog
        open={confirming}
        variant="primary"
        title="Submit this review?"
        description={`After submitting, the review is read-only for everyone and the employee is asked to acknowledge it. Overall: ${formatOverall(overall)} for ${formatPeriod(values.period)}.`}
        confirmLabel="Submit review"
        loading={submit.isPending}
        onCancel={() => setConfirming(false)}
        onConfirm={handleSubmit((formValues) => submit.mutate(formValues))}
      />
    </form>
  );
}

/** New review (/admin/reviews/new) or edit a draft (/admin/reviews/:id/edit). HR or the manager. */
export default function ReviewFormPage() {
  const { id } = useParams();
  const query = useQuery({
    queryKey: [REVIEW_KEYS.reviews, id],
    queryFn: () => reviewsApi.get(id),
    enabled: Boolean(id),
  });
  const crumbs = [{ label: 'HR admin' }, { label: 'Reviews', to: '/admin/reviews' }];

  if (!id) {
    return (
      <>
        <PageHeader
          title="New review"
          description="Rate four areas from 1 to 5 and add feedback. Save a draft any time; submit when it is final."
          breadcrumbs={[...crumbs, { label: 'New' }]}
        />
        <ReviewForm />
      </>
    );
  }

  return (
    <QueryState query={query}>
      {(review) =>
        review.status !== 'draft' ? (
          // Submitted reviews are read-only (D-49): show the detail instead.
          <Navigate to={`/reviews/${review.id}`} replace />
        ) : (
          <>
            <PageHeader
              title={`Review: ${review.employee_name}`}
              description={`${formatPeriod(review.period)} · draft`}
              breadcrumbs={[...crumbs, { label: review.employee_name }]}
            />
            <ReviewForm review={review} />
          </>
        )
      }
    </QueryState>
  );
}
