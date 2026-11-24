import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { interviewsApi } from '../../api/recruitment';
import Alert from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import FormField from '../../components/ui/FormField';
import Modal, { ModalActions } from '../../components/ui/Modal';
import { useApiAction } from '../../hooks/useApiAction';
import { showFormError } from './formErrors';

const schema = z.object({
  feedback: z.string().trim().min(1, 'Feedback is required.').max(5000, 'At most 5000 characters.'),
  rating: z.string().min(1, 'Choose a rating.'),
});

/** scheduled → completed with feedback and a 1–5 rating (F04). */
export default function CompleteInterviewModal({ interview, onClose }) {
  const [banner, setBanner] = useState(null);
  const {
    register,
    handleSubmit,
    setError,
    reset,
    formState: { errors },
  } = useForm({ resolver: zodResolver(schema), defaultValues: { feedback: '', rating: '' } });

  function close() {
    setBanner(null);
    reset();
    onClose();
  }

  const mutation = useApiAction(
    (values) => interviewsApi.action(interview.id, 'complete', { feedback: values.feedback, rating: Number(values.rating) }),
    {
      success: 'Interview completed.',
      onSuccess: close,
      onError: (error) => showFormError(error, setError, ['feedback', 'rating'], setBanner),
    },
  );

  return (
    <Modal
      open={Boolean(interview)}
      onClose={close}
      busy={mutation.isPending}
      title="Complete interview"
      description={interview ? `${interview.candidate_name} — ${interview.job_title}` : undefined}
    >
      <form
        noValidate
        className="space-y-4"
        onSubmit={handleSubmit((values) => {
          setBanner(null);
          mutation.mutate(values);
        })}
      >
        {banner && <Alert tone="danger">{banner}</Alert>}
        <FormField as="textarea" label="Feedback" required error={errors.feedback?.message} {...register('feedback')} />
        <FormField as="select" label="Rating" required error={errors.rating?.message} {...register('rating')}>
          <option value="">Choose 1–5</option>
          {[1, 2, 3, 4, 5].map((n) => (
            <option key={n} value={n}>
              {n} — {['Poor', 'Fair', 'Good', 'Very good', 'Excellent'][n - 1]}
            </option>
          ))}
        </FormField>
        <ModalActions>
          <Button variant="secondary" onClick={close} disabled={mutation.isPending}>
            Cancel
          </Button>
          <Button type="submit" loading={mutation.isPending}>
            Mark completed
          </Button>
        </ModalActions>
      </form>
    </Modal>
  );
}
