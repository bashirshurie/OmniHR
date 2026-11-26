import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { applicationsApi, interviewsApi, KEYS } from '../../api/recruitment';
import Alert from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import FormField from '../../components/ui/FormField';
import Modal, { ModalActions } from '../../components/ui/Modal';
import { useApiAction } from '../../hooks/useApiAction';
import { formatDateTime, isoToNairobiLocal, nairobiLocalToIso, nairobiNowLocal } from '../../lib/format';
import { INTERVIEW_MODES } from './constants';
import { showFormError } from './formErrors';
import { interviewSchema } from './interviewSchema';
import { useInterviewers } from './lookups';
import { errorMessage } from './messages';

const FIELDS = ['application', 'interviewer', 'scheduled_at', 'duration_min', 'mode', 'location'];

function defaultsFor(interview, applicationId) {
  if (interview) {
    return {
      application: String(interview.application ?? ''),
      interviewer: String(interview.interviewer),
      scheduled_at: isoToNairobiLocal(interview.scheduled_at),
      duration_min: interview.duration_min,
      mode: interview.mode,
      location: interview.location ?? '',
    };
  }
  return {
    application: applicationId ? String(applicationId) : '',
    interviewer: '',
    scheduled_at: '',
    duration_min: 60,
    mode: 'video',
    location: '',
  };
}

/** API body: every field on create; on reschedule only what changed (D-57). */
function toBody(values, initial, rescheduling) {
  const body = {
    interviewer: Number(values.interviewer),
    scheduled_at: nairobiLocalToIso(values.scheduled_at),
    duration_min: values.duration_min,
    mode: values.mode,
    location: values.location,
  };
  if (!rescheduling) return { application: Number(values.application), ...body };
  const changed = {};
  for (const key of Object.keys(body)) {
    if (String(values[key]) !== String(initial[key])) changed[key] = body[key];
  }
  return changed;
}

/**
 * Schedule an interview (F04), or reschedule / edit a scheduled one (D-57) when `interview` is given.
 * With `applicationId` the application is fixed (from the application page); otherwise the user
 * picks one in screening or interview. Give the modal `key={interview?.id}` so a different
 * interview starts from its own values.
 */
export default function ScheduleInterviewModal({ open, onClose, applicationId, interview = null }) {
  const rescheduling = Boolean(interview);
  const [banner, setBanner] = useState(null);
  const interviewers = useInterviewers();
  const applications = useQuery({
    queryKey: [KEYS.applications, 'schedulable'],
    queryFn: () => applicationsApi.list({ status: ['screening', 'interview'], page_size: 100 }),
    enabled: open && !applicationId && !rescheduling,
  });

  const defaults = defaultsFor(interview, applicationId);
  const {
    register,
    handleSubmit,
    setError,
    reset,
    formState: { errors },
  } = useForm({
    resolver: zodResolver(
      interviewSchema({ needsApplication: !rescheduling, originalScheduledAt: rescheduling ? defaults.scheduled_at : null }),
    ),
    defaultValues: defaults,
  });

  function close() {
    setBanner(null);
    reset(defaults);
    onClose();
  }

  const mutation = useApiAction(
    (values) => {
      const body = toBody(values, defaults, rescheduling);
      if (!rescheduling) return interviewsApi.create(body);
      // Nothing changed: no request, no audit entry.
      return Object.keys(body).length ? interviewsApi.update(interview.id, body) : Promise.resolve(interview);
    },
    {
      success: (_, values) => {
        if (!rescheduling) return 'Interview scheduled.';
        return values.scheduled_at !== defaults.scheduled_at ? 'Interview rescheduled.' : 'Interview updated.';
      },
      onSuccess: close,
      onError: (error) => {
        if (error.code === 'interviewer_conflict') {
          setError('interviewer', { type: 'server', message: 'Busy at that time.' });
          setError('scheduled_at', { type: 'server', message: 'Overlaps another interview of this interviewer.' });
          setBanner({ title: 'Interviewer not available', message: errorMessage(error) });
          return true;
        }
        if (error.code === 'interview_not_editable') {
          setBanner({ title: 'Cannot be changed', message: errorMessage(error) });
          return true;
        }
        return showFormError(error, setError, FIELDS, (message) => setBanner({ message }));
      },
    },
  );

  const busy = mutation.isPending;
  const roleShort = (role) => (role === 'HR_ADMIN' ? 'HR' : 'Hiring Manager');
  const allInterviewers = interviewers.data?.results ?? [];
  const current = rescheduling ? allInterviewers.find((user) => String(user.id) === defaults.interviewer) : null;
  const currentInterviewerLabel = current ? `${current.full_name} (${roleShort(current.role)})` : interview?.interviewer_name;
  const interviewerOptions = rescheduling
    ? allInterviewers.filter((user) => String(user.id) !== defaults.interviewer)
    : allInterviewers;

  return (
    <Modal
      open={open}
      onClose={close}
      busy={busy}
      size="lg"
      title={rescheduling ? 'Reschedule interview' : 'Schedule interview'}
      description={
        rescheduling
          ? `${interview.candidate_name ? `${interview.candidate_name} — ` : ''}now ${formatDateTime(interview.scheduled_at)}. Times are in East Africa Time (EAT, Nairobi).`
          : 'Times are in East Africa Time (EAT, Nairobi).'
      }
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

        {!applicationId && !rescheduling && (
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
            {/* Reschedule: the current interviewer is an option from the first render (before the list
                loads, and even if they are no longer in it), so the prefilled value is kept. */}
            {rescheduling && (
              <option key={`current-${defaults.interviewer}`} value={defaults.interviewer}>
                {currentInterviewerLabel}
              </option>
            )}
            {interviewerOptions.map((user) => (
              <option key={user.id} value={user.id}>
                {user.full_name} ({roleShort(user.role)})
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
            {rescheduling ? 'Save changes' : 'Schedule'}
          </Button>
        </ModalActions>
      </form>
    </Modal>
  );
}
