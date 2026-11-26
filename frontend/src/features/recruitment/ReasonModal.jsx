import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import Alert from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import FormField from '../../components/ui/FormField';
import Modal, { ModalActions } from '../../components/ui/Modal';
import { useApiAction } from '../../hooks/useApiAction';
import { showFormError } from './formErrors';

export function reasonSchema({ minLength = 1, maxLength = 2000 } = {}) {
  return z.object({
    reason: z
      .string()
      .trim()
      .min(1, 'A reason is required.')
      .min(minLength, `At least ${minLength} characters.`)
      .max(maxLength, `At most ${maxLength} characters.`),
  });
}

/**
 * "Reject with reason" dialog. `action(reason)` performs the request; success toast and query
 * refresh come from useApiAction. `minLength` / `maxLength` follow the server's rule for the reason.
 */
export default function ReasonModal({
  open,
  onClose,
  title,
  description,
  label = 'Reason',
  confirmLabel,
  success,
  action,
  minLength = 1,
  maxLength = 2000,
}) {
  const [banner, setBanner] = useState(null);
  const [schema] = useState(() => reasonSchema({ minLength, maxLength }));
  const {
    register,
    handleSubmit,
    setError,
    reset,
    formState: { errors },
  } = useForm({ resolver: zodResolver(schema), defaultValues: { reason: '' } });

  const mutation = useApiAction(({ reason }) => action(reason), {
    success,
    onSuccess: () => {
      reset();
      onClose();
    },
    onError: (error) => showFormError(error, setError, ['reason'], setBanner),
  });

  function close() {
    setBanner(null);
    reset();
    onClose();
  }

  return (
    <Modal open={open} onClose={close} busy={mutation.isPending} title={title} description={description}>
      <form
        noValidate
        onSubmit={handleSubmit((values) => {
          setBanner(null);
          mutation.mutate(values);
        })}
      >
        {banner && (
          <Alert tone="danger" className="mb-4">
            {banner}
          </Alert>
        )}
        <FormField as="textarea" label={label} required error={errors.reason?.message} {...register('reason')} />
        <ModalActions>
          <Button variant="secondary" onClick={close} disabled={mutation.isPending}>
            Cancel
          </Button>
          <Button type="submit" variant="danger" loading={mutation.isPending}>
            {confirmLabel}
          </Button>
        </ModalActions>
      </form>
    </Modal>
  );
}
