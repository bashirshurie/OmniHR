import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { jobsApi, KEYS } from '../../api/recruitment';
import Alert from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import FormField from '../../components/ui/FormField';
import PageHeader from '../../components/ui/PageHeader';
import QueryState from '../../components/ui/QueryState';
import { showFormError } from '../../features/recruitment/formErrors';
import { useDepartments } from '../../features/recruitment/lookups';
import { useApiAction } from '../../hooks/useApiAction';
import { businessDate } from '../../lib/format';

const FIELDS = ['title', 'description', 'department', 'headcount', 'salary_min', 'salary_max', 'closes_on'];

const money = (label) =>
  z.coerce.number({ error: `Enter the ${label}.` }).min(0, 'Salary cannot be negative.').max(9_999_999_999.99, 'Too large.');

// BR-03: headcount ≥ 1; salary_min ≤ salary_max; closing date today or later.
const schema = z
  .object({
    title: z.string().trim().min(1, 'Title is required.').max(150, 'At most 150 characters.'),
    description: z.string().trim().min(1, 'Description is required.'),
    department: z.string().min(1, 'Choose a department.'),
    headcount: z.coerce.number({ error: 'Enter the headcount.' }).int('Whole number only.').min(1, 'Headcount must be at least 1.'),
    salary_min: money('minimum salary'),
    salary_max: money('maximum salary'),
    closes_on: z
      .string()
      .min(1, 'Choose a closing date.')
      .refine((value) => value >= businessDate(), 'Closing date must be today or later.'),
  })
  .refine((v) => v.salary_min <= v.salary_max, {
    path: ['salary_max'],
    message: 'Maximum salary must be greater than or equal to the minimum.',
  });

const EMPTY = { title: '', description: '', department: '', headcount: 1, salary_min: '', salary_max: '', closes_on: '' };

function RequisitionForm({ job }) {
  const navigate = useNavigate();
  const departments = useDepartments();
  const [banner, setBanner] = useState(null);
  const editing = Boolean(job);

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm({
    resolver: zodResolver(schema),
    defaultValues: job
      ? {
          title: job.title,
          description: job.description,
          department: String(job.department),
          headcount: job.headcount,
          salary_min: job.salary_min,
          salary_max: job.salary_max,
          closes_on: job.closes_on,
        }
      : EMPTY,
  });

  const mutation = useApiAction(
    (values) => {
      const body = {
        ...values,
        department: Number(values.department),
        salary_min: values.salary_min.toFixed(2),
        salary_max: values.salary_max.toFixed(2),
      };
      return editing ? jobsApi.update(job.id, body) : jobsApi.create(body);
    },
    {
      success: editing ? 'Requisition saved.' : 'Draft requisition created.',
      onSuccess: (saved) => navigate(`/ats/requisitions/${saved.id}`),
      onError: (error) => showFormError(error, setError, FIELDS, setBanner),
    },
  );

  const cancelTo = editing ? `/ats/requisitions/${job.id}` : '/ats/requisitions';

  return (
    <form
      noValidate
      onSubmit={handleSubmit((values) => {
        setBanner(null);
        mutation.mutate(values);
      })}
      className="space-y-5 rounded-omni-lg border border-line bg-surface p-5 sm:p-6"
    >
      {banner && <Alert tone="danger">{banner}</Alert>}
      <FormField label="Job title" required error={errors.title?.message} {...register('title')} />
      <FormField
        as="textarea"
        label="Description"
        required
        className="[&_textarea]:min-h-40"
        error={errors.description?.message}
        {...register('description')}
      />
      <div className="grid gap-5 sm:grid-cols-2">
        <FormField as="select" label="Department" required error={errors.department?.message} {...register('department')}>
          <option value="">{departments.isLoading ? 'Loading…' : 'Choose a department'}</option>
          {(departments.data?.results ?? []).map((d) => (
            <option key={d.id} value={d.id}>
              {d.name}
            </option>
          ))}
        </FormField>
        <FormField type="number" label="Headcount" required min={1} step={1} error={errors.headcount?.message} {...register('headcount')} />
        <FormField
          type="number"
          label="Minimum monthly salary (USD)"
          required
          min={0}
          step="0.01"
          error={errors.salary_min?.message}
          {...register('salary_min')}
        />
        <FormField
          type="number"
          label="Maximum monthly salary (USD)"
          required
          min={0}
          step="0.01"
          error={errors.salary_max?.message}
          {...register('salary_max')}
        />
        <FormField
          type="date"
          label="Applications close on"
          required
          min={businessDate()}
          error={errors.closes_on?.message}
          {...register('closes_on')}
        />
      </div>
      <div className="flex flex-col-reverse gap-2 border-t border-line pt-5 sm:flex-row sm:justify-end">
        <Link
          to={cancelTo}
          className="inline-flex h-10 items-center justify-center rounded-omni border border-line px-4 text-sm font-medium text-ink hover:bg-canvas"
        >
          Cancel
        </Link>
        <Button type="submit" loading={mutation.isPending}>
          {editing ? 'Save changes' : 'Create draft'}
        </Button>
      </div>
    </form>
  );
}

/** Create (/ats/requisitions/new) or edit (/ats/requisitions/:id/edit) — Hiring Manager, draft only. */
export default function RequisitionFormPage() {
  const { id } = useParams();
  const query = useQuery({ queryKey: [KEYS.jobs, id], queryFn: () => jobsApi.get(id), enabled: Boolean(id) });

  if (!id) {
    return (
      <>
        <PageHeader
          title="New requisition"
          description="Saved as a draft; submit it for HR approval when ready."
          breadcrumbs={[{ label: 'ATS' }, { label: 'Requisitions', to: '/ats/requisitions' }, { label: 'New' }]}
        />
        <RequisitionForm />
      </>
    );
  }

  return (
    <QueryState query={query}>
      {(job) => (
        <>
          <PageHeader
            title={`Edit: ${job.title}`}
            breadcrumbs={[
              { label: 'ATS' },
              { label: 'Requisitions', to: '/ats/requisitions' },
              { label: job.title, to: `/ats/requisitions/${job.id}` },
              { label: 'Edit' },
            ]}
          />
          {job.status === 'draft' ? (
            <RequisitionForm job={job} />
          ) : (
            <Alert tone="warning" title="This requisition cannot be edited">
              Only draft requisitions can be changed; this one is {job.status.replace(/_/g, ' ')}.{' '}
              <Link to={`/ats/requisitions/${job.id}`} className="font-medium underline">
                Back to the requisition
              </Link>
            </Alert>
          )}
        </>
      )}
    </QueryState>
  );
}
