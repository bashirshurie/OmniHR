import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { attendanceApi } from '../../api/leave';
import Alert from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import FormField from '../../components/ui/FormField';
import Modal, { ModalActions } from '../../components/ui/Modal';
import { useApiAction } from '../../hooks/useApiAction';
import { formatDayHeading, formatTime, nairobiLocalToIso } from '../../lib/format';
import { showFormError } from '../recruitment/formErrors';

const FIELDS = ['clock_in', 'clock_out', 'reason'];
const TIME = /^([01]\d|2[0-3]):[0-5]\d$/;

const schema = z
  .object({
    clock_in: z.string().regex(TIME, 'Enter a time (HH:MM).'),
    clock_out: z.string().regex(TIME, 'Enter a time (HH:MM).'),
    reason: z.string().trim().min(1, 'A reason is required.').max(2000, 'At most 2000 characters.'),
  })
  .refine((v) => v.clock_out > v.clock_in, { path: ['clock_out'], message: 'Clock-out must be after clock-in.' });

/** "HH:MM" in Nairobi of an ISO instant, for a time input. */
const toInput = (iso) => (iso ? formatTime(iso) : '');

/**
 * HR correction of one day (BR-24, D-36): both times on that date, Nairobi time, and a required
 * reason; the record becomes `corrected` and the change is audited by the server.
 */
export default function CorrectAttendanceModal({ day, employeeName, onClose }) {
  const [banner, setBanner] = useState(null);
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm({
    resolver: zodResolver(schema),
    defaultValues: { clock_in: toInput(day.clock_in), clock_out: toInput(day.clock_out), reason: '' },
  });

  const mutation = useApiAction(
    (values) =>
      attendanceApi.correct(day.attendance_id, {
        clock_in: nairobiLocalToIso(`${day.date}T${values.clock_in}`),
        clock_out: nairobiLocalToIso(`${day.date}T${values.clock_out}`),
        reason: values.reason.trim(),
      }),
    {
      success: (record) => `Attendance corrected: ${Number(record.hours).toFixed(2)} h on ${formatDayHeading(day.date)}.`,
      onSuccess: () => onClose(),
      onError: (error) => showFormError(error, setError, FIELDS, setBanner),
    },
  );

  return (
    <Modal
      open
      onClose={onClose}
      busy={mutation.isPending}
      title="Correct attendance"
      description={`${employeeName ?? 'Employee'} · ${formatDayHeading(day.date)}. Times are Nairobi time; the change is audited.`}
    >
      <form
        noValidate
        onSubmit={handleSubmit((values) => {
          setBanner(null);
          mutation.mutate(values);
        })}
        className="space-y-4"
      >
        {banner && <Alert tone="danger">{banner}</Alert>}
        <div className="grid gap-4 sm:grid-cols-2">
          <FormField type="time" label="Clock in" required error={errors.clock_in?.message} {...register('clock_in')} />
          <FormField type="time" label="Clock out" required error={errors.clock_out?.message} {...register('clock_out')} />
        </div>
        <FormField
          as="textarea"
          label="Reason"
          required
          hint="Why the times are changed, e.g. 'Forgot to clock out; confirmed with manager'."
          error={errors.reason?.message}
          {...register('reason')}
        />
        <ModalActions>
          <Button variant="secondary" onClick={onClose} disabled={mutation.isPending}>
            Cancel
          </Button>
          <Button type="submit" loading={mutation.isPending}>
            Save correction
          </Button>
        </ModalActions>
      </form>
    </Modal>
  );
}
