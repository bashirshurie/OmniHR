import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { applicationsApi, interviewsApi, KEYS } from '../../api/recruitment';
import Alert from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import FormField from '../../components/ui/FormField';
import Modal, { ModalActions } from '../../components/ui/Modal';
import { useApiAction } from '../../hooks/useApiAction';
import { nairobiLocalToIso, nairobiNowLocal } from '../../lib/format';
import { INTERVIEW_MODES } from './constants';
import { showFormError } from './formErrors';
import { useInterviewers } from './lookups';
import { errorMessage } from './messages';

const FIELDS = ['application', 'interviewer', 'scheduled_at', 'duration_min', 'mode', 'location'];

const schema = z.object({
  application: z.string().min(1, 'Choose an application.'),
  interviewer: z.string().min(1, 'Choose an interviewer.'),
  scheduled_at: z
    .string()
    .min(1, 'Choose a date and time.')
    .refine((value) => new Date(nairobiLocalToIso(value)).getTime() > Date.now(), 'The interview must be in the future.'),
  duration_min: z.coerce
    .number({ error: 'Enter the duration in minutes.' })
    .int('Whole minutes only.')
    .min(1, 'At least 1 minute.')
    .max(480, 'At most 480 minutes (8 hours).'),
  mode: z.enum(INTERVIEW_MODES.map((m) => m.value)),
  location: z.string().trim().max(255, 'At most 255 characters.'),
});

/**
 * Schedule an interview (F04). With `applicationId` the application is fixed (from the
 * application page); otherwise the user picks one in screening or interview.
 */
export default function ScheduleInterviewModal({ open, onClose, applicationId }) {
  const [banner, setBanner] = useState(null);
  const interviewers = useInterviewers();
  const applications = useQuery({
    queryKey: [KEYS.applications, 'schedulable'],
    queryFn: () => applicationsApi.list({ status: ['screening', 'interview'], page_size: 100 }),
    enabled: open && !applicationId,
  });

  const defaults = {
    application: applicationId ? String(applicationId) : '',
    interviewer: '',
    scheduled_at: '',
    duration_min: 60,
    mode: 'video',
    location: '',
  };
  const {
    register,
    handleSubmit,
    setError,
    reset,
    formState: { errors },
  } = useForm({ resolver: zodResolver(schema), defaultValues: defaults });

  function close() {
    setBanner(null);
    reset(defaults);
    onClose();
  }

  const mutation = useApiAction(
    (values) =>
      interviewsApi.create({
        application: Number(values.application),
        interviewer: Number(values.interviewer),
        scheduled_at: nairobiLocalToIso(values.scheduled_at),
        duration_min: values.duration_min,
        mode: values.mode,
        location: values.location,
      }),
    {
      success: 'Interview scheduled.',
      onSuccess: close,
      onError: (error) => {
        if (error.code === 'interviewer_conflict') {
          setError('interviewer', { type: 'server', message: 'Busy at that time.' });
          setError('scheduled_at', { type: 'server', message: 'Overlaps another interview of this interviewer.' });
          setBanner({ title: 'Interviewer not available', message: errorMessage(error) });
          return true;
        }
        return showFormError(error, setError, FIELDS, (message) => setBanner({ message }));
      },
    },
  );

  const busy = mutation.isPending;

  return (
    <Modal
      open={open}
      onClose={close}
      busy={busy}
      size="lg"
      title="Schedule interview"
      description="Times are in East Africa Time (EAT, Nairobi)."
    >
      <form
        noValidate
        onSubmit={handleSubmit((values) => {
          setBanner(null);
          mutation.mutate(values);
        })}
        className="space-y-4"
      >
        {banner && (
          <Alert tone="danger" title={banner.title}>
            {banner.message}
          </Alert>
        )}

        {!applicationId && (
          <FormField as="select" label="Application" required error={errors.application?.message} {...register('application')}>
            <option value="">{applications.isLoading ? 'Loading…' : 'Choose a candidate'}</option>
            {(applications.data?.results ?? []).map((app) => (
              <option key={app.id} value={app.id}>
                {app.candidate.full_name} — {app.job.title} ({app.status})
              </option>
            ))}
          </FormField>
        )}

        <div className="grid gap-4 sm:grid-cols-2">
          <FormField as="select" label="Interviewer" required error={errors.interviewer?.message} {...register('interviewer')}>
            <option value="">{interviewers.isLoading ? 'Loading…' : 'Choose an interviewer'}</option>
            {(interviewers.data?.results ?? []).map((user) => (
              <option key={user.id} value={user.id}>
                {user.full_name} ({user.role === 'HR_ADMIN' ? 'HR' : 'Hiring Manager'})
              </option>
            ))}
          </FormField>
          <FormField
            type="datetime-local"
            label="Date and time (EAT)"
            required
            min={nairobiNowLocal()}
            error={errors.scheduled_at?.message}
            {...register('scheduled_at')}
          />
          <FormField
            type="number"
            label="Duration (minutes)"
            required
            min={1}
            max={480}
            step={15}
            error={errors.duration_min?.message}
            {...register('duration_min')}
          />
          <FormField as="select" label="Mode" required error={errors.mode?.message} {...register('mode')}>
            {INTERVIEW_MODES.map((mode) => (
              <option key={mode.value} value={mode.value}>
                {mode.label}
              </option>
            ))}
          </FormField>
        </div>
        <FormField
          label="Location or meeting link"
          placeholder="e.g. Room 2B or https://meet.example.com/abc"
          error={errors.location?.message}
          {...register('location')}
        />

        <ModalActions>
          <Button variant="secondary" onClick={close} disabled={busy}>
            Cancel
          </Button>
          <Button type="submit" loading={busy}>
            Schedule
          </Button>
        </ModalActions>
      </form>
    </Modal>
  );
}
