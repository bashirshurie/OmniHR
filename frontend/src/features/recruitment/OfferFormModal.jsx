import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { jobsApi, KEYS, offersApi } from '../../api/recruitment';
import Alert from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import FormField from '../../components/ui/FormField';
import Modal, { ModalActions } from '../../components/ui/Modal';
import { useApiAction } from '../../hooks/useApiAction';
import { businessDate, formatMoney } from '../../lib/format';
import { showFormError } from './formErrors';

function buildSchema(job) {
  const min = job ? Number(job.salary_min) : null;
  const max = job ? Number(job.salary_max) : null;
  return z.object({
    salary: z.coerce
      .number({ error: 'Enter the salary.' })
      .positive('Enter the salary.')
      .refine((v) => min === null || (v >= min && v <= max), `Must be within the job's range (${min}–${max}).`),
    start_date: z
      .string()
      .min(1, 'Choose a start date.')
      .refine((v) => v >= businessDate(), 'The start date must be today or later.'),
  });
}

/**
 * Create a draft offer from an application, or edit a draft offer (salary, start date — D-20).
 * The job's salary range is shown and checked; the server stays the authority (offer_not_allowed).
 * Render it only while open (`{open && <OfferFormModal open … />}`) so the form starts fresh.
 */
export default function OfferFormModal({ open, onClose, jobId, applicationId, offer, onSaved }) {
  const [banner, setBanner] = useState(null);
  const job = useQuery({ queryKey: [KEYS.jobs, jobId], queryFn: () => jobsApi.get(jobId), enabled: open && Boolean(jobId) });
  const editing = Boolean(offer);
  const defaults = { salary: offer?.salary ?? '', start_date: offer?.start_date ?? '' };

  const {
    register,
    handleSubmit,
    setError,
    reset,
    formState: { errors },
  } = useForm({
    resolver: (values, ctx, opts) => zodResolver(buildSchema(job.data))(values, ctx, opts),
    defaultValues: defaults,
  });

  function close() {
    setBanner(null);
    reset(defaults);
    onClose();
  }

  const mutation = useApiAction(
    (values) => {
      const body = { salary: values.salary.toFixed(2), start_date: values.start_date };
      return editing ? offersApi.update(offer.id, body) : offersApi.create({ ...body, application: applicationId });
    },
    {
      success: editing ? 'Offer updated.' : 'Draft offer created.',
      onSuccess: (saved) => {
        close();
        onSaved?.(saved);
      },
      onError: (error) => showFormError(error, setError, ['salary', 'start_date'], setBanner),
    },
  );

  return (
    <Modal
      open={open}
      onClose={close}
      busy={mutation.isPending}
      title={editing ? 'Edit offer' : 'Create offer'}
      description={editing ? 'Only draft offers can be changed.' : 'The offer starts as a draft; submit it for approval next.'}
    >
      <form
        noValidate
        className="space-y-4"
        onSubmit={handleSubmit((values) => {
          setBanner(null);
          mutation.mutate(values);
        })}
      >
        {banner && (
          <Alert tone="danger" title="Offer not saved">
            {banner}
          </Alert>
        )}
        <FormField
          type="number"
          label="Monthly salary (USD)"
          required
          min={0}
          step="0.01"
          hint={
            job.data
              ? `Job range: ${formatMoney(job.data.salary_min)} – ${formatMoney(job.data.salary_max)} per month`
              : job.isLoading
                ? 'Loading the job’s salary range…'
                : undefined
          }
          error={errors.salary?.message}
          {...register('salary')}
        />
        <FormField
          type="date"
          label="Start date"
          required
          min={businessDate()}
          error={errors.start_date?.message}
          {...register('start_date')}
        />
        <ModalActions>
          <Button variant="secondary" onClick={close} disabled={mutation.isPending}>
            Cancel
          </Button>
          <Button type="submit" loading={mutation.isPending}>
            {editing ? 'Save changes' : 'Create draft offer'}
          </Button>
        </ModalActions>
      </form>
    </Modal>
  );
}
