import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { periodsApi } from '../../api/payroll';
import Alert from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import FormField from '../../components/ui/FormField';
import Modal, { ModalActions } from '../../components/ui/Modal';
import { useApiAction } from '../../hooks/useApiAction';
import { currentMonth } from '../leave/lookups';
import { showFormError } from '../recruitment/formErrors';
import { formatMonth } from './constants';

const schema = z.object({
  month: z.string().regex(/^\d{4}-(0[1-9]|1[0-2])$/, 'Choose a month.'),
});

/**
 * Payroll Officer: generate a period for a month (BR-26). A second period for the same month →
 * 409 period_exists: shown under the field with a link to the existing period.
 */
export default function NewPeriodModal({ open, onClose }) {
  const navigate = useNavigate();
  const [banner, setBanner] = useState(null);
  const [existing, setExisting] = useState(null);
  const {
    register,
    handleSubmit,
    setError,
    reset,
    formState: { errors },
  } = useForm({ resolver: zodResolver(schema), defaultValues: { month: currentMonth() } });

  const mutation = useApiAction(({ month }) => periodsApi.create(month), {
    success: (period) => `Payroll for ${formatMonth(period.month)} generated with ${period.input_count} employees.`,
    onSuccess: (period) => {
      reset();
      onClose();
      navigate(`/payroll/${period.id}`);
    },
    onError: (error, { month }) => {
      if (error.code === 'period_exists') {
        setError('month', { type: 'server', message: `A payroll period for ${formatMonth(month)} already exists.` });
        periodsApi
          .list({ year: month.slice(0, 4), page_size: 12 })
          .then((page) => setExisting(page.results.find((period) => period.label === month) ?? null))
          .catch(() => setExisting(null));
        return true;
      }
      return showFormError(error, setError, ['month'], setBanner);
    },
  });

  function close() {
    setBanner(null);
    setExisting(null);
    reset();
    onClose();
  }

  return (
    <Modal
      open={open}
      onClose={close}
      busy={mutation.isPending}
      title="New payroll period"
      description="Generates an input for every employee paid in that month, prorated from attendance and leave."
    >
      <form
        noValidate
        onSubmit={handleSubmit((values) => {
          setBanner(null);
          setExisting(null);
          mutation.mutate(values);
        })}
      >
        {banner && (
          <Alert tone="danger" className="mb-4">
            {banner}
          </Alert>
        )}
        <FormField type="month" label="Month" required error={errors.month?.message} {...register('month')} />
        {existing && (
          <p className="mt-2 text-sm">
            <Link to={`/payroll/${existing.id}`} onClick={close} className="font-medium text-primary hover:underline">
              Open the {formatMonth(existing.month)} period
            </Link>
          </p>
        )}
        <ModalActions>
          <Button variant="secondary" onClick={close} disabled={mutation.isPending}>
            Cancel
          </Button>
          <Button type="submit" loading={mutation.isPending}>
            Generate
          </Button>
        </ModalActions>
      </form>
    </Modal>
  );
}
