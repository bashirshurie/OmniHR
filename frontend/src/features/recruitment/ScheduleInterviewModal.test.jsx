import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../../api/errors';
import { interviewsApi, lookupsApi } from '../../api/recruitment';
import { ToastProvider } from '../../components/ui/Toast';
import ScheduleInterviewModal from './ScheduleInterviewModal';

// No network: only the two calls the modal makes are replaced, the rest of the module is real.
vi.mock('../../api/recruitment', async (importOriginal) => {
  const real = await importOriginal();
  return {
    ...real,
    interviewsApi: { ...real.interviewsApi, update: vi.fn(), create: vi.fn() },
    lookupsApi: { ...real.lookupsApi, users: vi.fn() },
  };
});

const INTERVIEWERS = {
  count: 2,
  results: [
    { id: 7, full_name: 'Amina Yusuf', role: 'HR_ADMIN' },
    { id: 9, full_name: 'Daniel Otieno', role: 'HIRING_MANAGER' },
  ],
};

// 3 days ahead, 10:00 EAT = 07:00 UTC.
const day = new Date(Date.now() + 3 * 86_400_000).toISOString().slice(0, 10);
const INTERVIEW = {
  id: 42,
  application: 5,
  candidate_name: 'Grace Wanjiru',
  job_title: 'Accountant',
  interviewer: 9,
  interviewer_name: 'Daniel Otieno',
  scheduled_at: `${day}T07:00:00Z`,
  duration_min: 45,
  mode: 'onsite',
  location: 'Room 2B',
  status: 'scheduled',
};

function renderModal(props = {}) {
  const onClose = vi.fn();
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <ScheduleInterviewModal open interview={INTERVIEW} onClose={onClose} {...props} />
      </ToastProvider>
    </QueryClientProvider>,
  );
  return { onClose };
}

describe('ScheduleInterviewModal — reschedule (D-57)', () => {
  beforeEach(() => {
    vi.mocked(lookupsApi.users).mockResolvedValue(INTERVIEWERS);
    vi.mocked(interviewsApi.update).mockReset();
  });

  it('opens prefilled with the current values in EAT, without the application picker', async () => {
    renderModal();
    expect(screen.getByRole('dialog', { name: 'Reschedule interview' })).toBeInTheDocument();
    expect(screen.getByLabelText(/Date and time/)).toHaveValue(`${day}T10:00`);
    expect(screen.getByLabelText(/Duration/)).toHaveValue(45);
    expect(screen.getByLabelText(/^Mode/)).toHaveValue('onsite');
    expect(screen.getByLabelText(/Location or meeting link/)).toHaveValue('Room 2B');
    expect(screen.getByLabelText(/Interviewer/)).toHaveValue('9');
    // Still selected once the interviewer list has loaded.
    await screen.findByRole('option', { name: 'Amina Yusuf (HR)' });
    expect(screen.getByLabelText(/Interviewer/)).toHaveValue('9');
    expect(screen.getByRole('option', { name: 'Daniel Otieno (Hiring Manager)' })).toBeInTheDocument();
    expect(screen.queryByLabelText(/^Application/)).not.toBeInTheDocument();
  });

  it('shows client validation errors and sends nothing', async () => {
    const user = userEvent.setup();
    renderModal();
    const duration = screen.getByLabelText(/Duration/);
    await user.clear(duration);
    await user.type(duration, '0');
    await user.click(screen.getByRole('button', { name: 'Save changes' }));
    expect(await screen.findByText('At least 1 minute.')).toBeInTheDocument();
    expect(interviewsApi.update).not.toHaveBeenCalled();
  });

  it('PATCHes only the changed fields and closes on success', async () => {
    const user = userEvent.setup();
    vi.mocked(interviewsApi.update).mockResolvedValue({ ...INTERVIEW, location: 'Room 7' });
    const { onClose } = renderModal();
    const location = screen.getByLabelText(/Location or meeting link/);
    await user.clear(location);
    await user.type(location, 'Room 7');
    await user.click(screen.getByRole('button', { name: 'Save changes' }));
    await waitFor(() => expect(interviewsApi.update).toHaveBeenCalledWith(42, { location: 'Room 7' }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(await screen.findByText('Interview updated.')).toBeInTheDocument();
  });

  it('puts server field errors under their inputs', async () => {
    const user = userEvent.setup();
    vi.mocked(interviewsApi.update).mockRejectedValue(
      new ApiError({
        status: 400,
        code: 'validation_error',
        message: 'Some fields are invalid.',
        fields: { interviewer: ['The interviewer must be an active HR Admin or Hiring Manager.'] },
      }),
    );
    const { onClose } = renderModal();
    await screen.findByRole('option', { name: 'Amina Yusuf (HR)' });
    await user.selectOptions(screen.getByLabelText(/Interviewer/), '7');
    await user.click(screen.getByRole('button', { name: 'Save changes' }));
    expect(await screen.findByText('The interviewer must be an active HR Admin or Hiring Manager.')).toBeInTheDocument();
    expect(screen.getByLabelText(/Interviewer/)).toHaveAttribute('aria-invalid', 'true');
    expect(onClose).not.toHaveBeenCalled();
  });

  it('interview_not_editable (409) → banner, modal stays open', async () => {
    const user = userEvent.setup();
    vi.mocked(interviewsApi.update).mockRejectedValue(
      new ApiError({ status: 409, code: 'interview_not_editable', message: "Only scheduled interviews can be changed; this one is 'completed'." }),
    );
    renderModal();
    const location = screen.getByLabelText(/Location or meeting link/);
    await user.type(location, ' (2nd floor)');
    await user.click(screen.getByRole('button', { name: 'Save changes' }));
    expect(await screen.findByText('Cannot be changed')).toBeInTheDocument();
  });
});
