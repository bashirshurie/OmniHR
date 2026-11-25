import { useState } from 'react';
import { useForm, useWatch } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { useQuery } from '@tanstack/react-query';
import { z } from 'zod';
import { LEAVE_KEYS, leaveRequestsApi } from '../../api/leave';
import Alert from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import FormField from '../../components/ui/FormField';
import Modal, { ModalActions } from '../../components/ui/Modal';
import { Spinner } from '../../components/ui/icons';
import { useApiAction } from '../../hooks/useApiAction';
import { useDebouncedValue } from '../../hooks/useDebouncedValue';
import { businessDate } from '../../lib/format';
import { showFormError } from '../recruitment/formErrors';
import { errorMessage } from '../recruitment/messages';
import { plural, useCalendar } from './lookups';

const FIELDS = ['leave_type', 'start_date', 'end_date', 'reason'];

const schema = z
  .object({
    leave_type: z.string().min(1, 'Choose a leave type.'),
    start_date: z.string().min(1, 'Choose a start date.'),
    end_date: z.string().min(1, 'Choose an end date.'),
    reason: z.string().max(2000, 'At most 2000 characters.'),
  })
  .refine((v) => !v.start_date || !v.end_date || v.end_date >= v.start_date, {
    path: ['end_date'],
    message: 'End date must be on or after the start date.',
  });

/** D-54: leave can be requested up to 31 Dec of next year (the server enforces it too). */
const lastRequestDate = (today) => `${Number(today.slice(0, 4)) + 1}-12-31`;

/** One line per calendar year: a request across 31 Dec spends each year's own balance (D-54). */
function YearSplit({ years }) {
  return (
    <ul className="mt-1 list-disc space-y-0.5 pl-5">
      {years.map((row) => (
        <li key={row.year}>
          {row.year}: {plural(row.working_days, 'working day')} from your {row.year} balance —{' '}
          {row.enough ? `${plural(row.available)} available` : `only ${plural(row.available)} available`}
        </li>
      ))}
    </ul>
  );
}

/**
 * Live preview (leave-requests/preview/): working days with weekends and holidays excluded
 * (BR-17), split per calendar year, and whether each year's balance covers its part (BR-19,
 * D-54). The server re-checks on submit.
 */
function PreviewHint({ values }) {
  // Debounce a string, not the object useWatch hands back (a new identity on every render).
  const key = useDebouncedValue([values.leave_type, values.start_date, values.end_date].join('|'), 300);
  const [leaveType, start, end] = key.split('|');
  const calendar = useCalendar();
  const weekend = calendar.data ? `the weekend (${calendar.data.weekendText})` : 'weekends';
  const ready = Boolean(leaveType && start && end && end >= start);
  const query = useQuery({
    queryKey: [LEAVE_KEYS.preview, leaveType, start, end],
    queryFn: () => leaveRequestsApi.preview({ leave_type: leaveType, start_date: start, end_date: end }),
    enabled: ready,
    retry: false,
  });

  if (!ready) {
    return <p className="text-sm text-muted">Pick a type and dates to see how many working days this uses.</p>;
  }
  if (query.isLoading) {
    return (
      <p className="flex items-center gap-2 text-sm text-muted" role="status">
        <Spinner /> Counting working days…
      </p>
    );
  }
  if (query.isError) return <Alert tone="warning">{errorMessage(query.error)}</Alert>;

  const { working_days: days, available, enough, years = [] } = query.data;
  if (days < 1) {
    return <Alert tone="warning">These dates contain no working days ({weekend} and public holidays are not counted).</Alert>;
  }
  const counted = `${plural(days, 'working day')} (${weekend} and public holidays not counted).`;
  if (available === null) return <Alert tone="info">{counted} This leave type does not use a balance.</Alert>;
  if (years.length > 1) {
    return (
      <Alert tone={enough ? 'success' : 'danger'} title={enough ? undefined : 'Not enough balance'}>
        {counted} The request crosses into a new year, so each year uses its own balance:
        <YearSplit years={years} />
      </Alert>
    );
  }
  const forYear = years[0] ? ` for ${years[0].year}` : '';
  return enough ? (
    <Alert tone="success">
      {counted} You have {plural(available)} available{forYear} — enough.
    </Alert>
  ) : (
    <Alert tone="danger" title="Not enough balance">
      {counted} You only have {plural(available)} available{forYear}.
    </Alert>
  );
}

/** Self-service "Request leave". `types` = leave types of the company. */
export default function RequestLeaveModal({ open, onClose, types = [] }) {
  const [banner, setBanner] = useState(null);
  const today = businessDate();
  const lastDate = lastRequestDate(today);
  const {
    register,
    handleSubmit,
    setError,
    reset,
    control,
    formState: { errors },
  } = useForm({
    resolver: zodResolver(schema),
    defaultValues: { leave_type: '', start_date: '', end_date: '', reason: '' },
  });
  const values = useWatch({ control });

  const mutation = useApiAction(
    (body) => leaveRequestsApi.create({ ...body, leave_type: Number(body.leave_type), reason: body.reason.trim() }),
    {
      success: (leave) => `Leave requested: ${plural(leave.days)} of ${leave.leave_type_name}. Waiting for approval.`,
      onSuccess: () => close(),
      onError: (error) => showFormError(error, setError, FIELDS, setBanner),
    },
  );

  function close() {
    setBanner(null);
    reset();
    onClose();
  }

  return (
    <Modal
      open={open}
      onClose={close}
      busy={mutation.isPending}
      title="Request leave"
      description="Your manager or HR approves it. Pending days are reserved from your balance."
    >
      <form
        noValidate
        onSubmit={handleSubmit((body) => {
          setBanner(null);
          mutation.mutate(body);
        })}
        className="space-y-4"
      >
        {banner && <Alert tone="danger">{banner}</Alert>}
        <FormField as="select" label="Leave type" required error={errors.leave_type?.message} {...register('leave_type')}>
          <option value="">Choose…</option>
          {types.map((type) => (
            <option key={type.id} value={type.id}>
              {type.name}
              {type.is_paid ? '' : ' (unpaid)'}
            </option>
          ))}
        </FormField>
        <div className="grid gap-4 sm:grid-cols-2">
          <FormField
            type="date"
            label="Start date"
            required
            min={today}
            max={lastDate}
            error={errors.start_date?.message}
            {...register('start_date')}
          />
          <FormField
            type="date"
            label="End date"
            required
            min={values.start_date || today}
            max={lastDate}
            error={errors.end_date?.message}
            {...register('end_date')}
          />
        </div>
        <div aria-live="polite">
          <PreviewHint values={values} />
        </div>
        <FormField as="textarea" label="Reason" hint="Optional." error={errors.reason?.message} {...register('reason')} />
        <ModalActions>
          <Button variant="secondary" onClick={close} disabled={mutation.isPending}>
            Cancel
          </Button>
          <Button type="submit" loading={mutation.isPending}>
            Submit request
          </Button>
        </ModalActions>
      </form>
    </Modal>
  );
}
