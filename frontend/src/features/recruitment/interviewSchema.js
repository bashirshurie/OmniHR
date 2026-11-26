import { z } from 'zod';
import { nairobiLocalToIso } from '../../lib/format';
import { INTERVIEW_MODES } from './constants';

/**
 * Schedule / reschedule form (F04, D-57). The server checks the same rules again (BR-08, D-18).
 * `needsApplication`: false when rescheduling (the application cannot change).
 * `originalScheduledAt`: on reschedule the current time ('YYYY-MM-DDTHH:mm'); the time must be in the
 * future only when it is changed, so the location of an interview that has started can still be fixed.
 * There is no end time: start + duration (1–480 min) is the slot, so the end is always after the start.
 */
export function interviewSchema({ needsApplication = true, originalScheduledAt = null, now = () => Date.now() } = {}) {
  return z.object({
    application: needsApplication ? z.string().min(1, 'Choose an application.') : z.string().optional(),
    interviewer: z.string().min(1, 'Choose an interviewer.'),
    scheduled_at: z
      .string()
      .min(1, 'Choose a date and time.')
      .refine(
        (value) => value === originalScheduledAt || new Date(nairobiLocalToIso(value)).getTime() > now(),
        'The interview must be in the future.',
      ),
    duration_min: z.coerce
      .number({ error: 'Enter the duration in minutes.' })
      .int('Whole minutes only.')
      .min(1, 'At least 1 minute.')
      .max(480, 'At most 480 minutes (8 hours).'),
    mode: z.enum(INTERVIEW_MODES.map((m) => m.value)),
    location: z.string().trim().max(255, 'At most 255 characters.'),
  });
}
