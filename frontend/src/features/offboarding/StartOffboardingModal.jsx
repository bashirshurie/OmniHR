import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { employeesApi, PEOPLE_KEYS } from '../../api/employees';
import { offboardingsApi } from '../../api/offboarding';
import { useAuth } from '../../auth/AuthProvider';
import Alert from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import FormField from '../../components/ui/FormField';
import Modal, { ModalActions } from '../../components/ui/Modal';
import { useApiAction } from '../../hooks/useApiAction';
import { businessDate, formatDate } from '../../lib/format';
import { showFormError } from '../recruitment/formErrors';
import { OFFBOARDABLE, REASON_OPTIONS } from './constants';

const schema = z.object({
  employee: z.string().min(1, 'Choose an employee.'),
  last_day: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, 'Choose the last working day.'),
  reason: z.string().min(1, 'Choose a reason.'),
  notes: z.string().max(2000, 'At most 2000 characters.'),
});

const FIELDS = Object.keys(schema.shape);

/**
 * Start an offboarding (F12, D-48): HR for anyone, a Hiring Manager for their team (last day today
 * or later). `employee` preselects one (from the profile); otherwise a picker is shown.
 */
export default function StartOffboardingModal({ open, onClose, employee }) {
  const { user } = useAuth();
  const navigate = useNavigate();
  const isHM = user.role === 'HIRING_MANAGER';
  const [banner, setBanner] = useState(null);
  const today = businessDate();

  const candidates = useQuery({
    queryKey: [PEOPLE_KEYS.employees, 'offboardable', isHM ? user.employee_id : 'all'],
    queryFn: () =>
      employeesApi.list({
        status: OFFBOARDABLE,
        ordering: 'user__full_name',
        page_size: 100,
        ...(isHM ? { manager: user.employee_id ?? -1 } : {}),
      }),
    select: (page) => page.results.filter((e) => e.user !== user.id),
    enabled: open && !employee,
  });

  const {
    register,
    handleSubmit,
    setError,
    reset,
    watch,
    formState: { errors },
  } = useForm({
    resolver: zodResolver(schema),
    // Callers mount this modal only while it is open, so defaults are fresh each time.
    defaultValues: { employee: employee ? String(employee.id) : '', last_day: '', reason: '', notes: '' },
  });

  const selectedId = watch('employee');
  const selected = employee ?? candidates.data?.find((e) => String(e.id) === selectedId);
  // D-48: last day ≥ hire date; a manager only today or later.
  const minDay = isHM ? [today, selected?.hire_date].filter(Boolean).sort().at(-1) : selected?.hire_date;

  const mutation = useApiAction(
    (values) =>
      offboardingsApi.create({
        employee: Number(values.employee),
        last_day: values.last_day,
        reason: values.reason,
        notes: values.notes.trim(),
      }),
    {
      success: (record) => `Offboarding started for ${record.employee_name}. Last day ${formatDate(record.last_day)}.`,
      onSuccess: (record) => {
        reset();
        onClose();
        navigate(`/admin/offboarding/${record.id}`);
      },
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
      title={employee ? `Start offboarding: ${employee.full_name}` : 'Start offboarding'}
      description="The employee stays on until the last day (they can still clock in and request leave up to it). HR completes the offboarding after the checklist is done."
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
        {!employee && (
          <FormField
            as="select"
            label="Employee"
            required
            error={errors.employee?.message}
            hint={isHM ? 'You can offboard the employees you manage.' : 'Only onboarding or active employees.'}
            {...register('employee')}
          >
            <option value="">{candidates.isLoading ? 'Loading…' : 'Choose an employee'}</option>
            {(candidates.data ?? []).map((e) => (
              <option key={e.id} value={e.id}>
                {e.full_name} ({e.employee_no})
              </option>
            ))}
          </FormField>
        )}
        <FormField
          type="date"
          label="Last working day"
          required
          min={minDay}
          error={errors.last_day?.message}
          hint={selected ? `Hired ${formatDate(selected.hire_date)}.` : undefined}
          {...register('last_day')}
        />
        <FormField as="select" label="Reason" required error={errors.reason?.message} {...register('reason')}>
          <option value="">Choose a reason</option>
          {REASON_OPTIONS.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </FormField>
        <FormField as="textarea" label="Notes" maxLength={2000} error={errors.notes?.message} {...register('notes')} />
        <ModalActions>
          <Button variant="secondary" onClick={close} disabled={mutation.isPending}>
            Cancel
          </Button>
          <Button type="submit" loading={mutation.isPending}>
            Start offboarding
          </Button>
        </ModalActions>
      </form>
    </Modal>
  );
}
