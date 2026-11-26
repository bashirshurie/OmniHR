import { z } from 'zod';
import { businessDate } from '../../lib/format';

/** D-54: leave can be requested up to 31 Dec of next year (the server enforces it too). */
export const lastRequestDate = (today) => `${Number(today.slice(0, 4)) + 1}-12-31`;

/** Leave request form (BR-18, D-54). `today` is the Nairobi business date ('YYYY-MM-DD'). */
export function leaveRequestSchema({ today = businessDate() } = {}) {
  const last = lastRequestDate(today);
  const tooLate = `Leave can be requested up to ${last} at the latest.`;
  return z
    .object({
      leave_type: z.string().min(1, 'Choose a leave type.'),
      start_date: z.string().min(1, 'Choose a start date.'),
      end_date: z.string().min(1, 'Choose an end date.'),
      reason: z.string().max(2000, 'At most 2000 characters.'),
    })
    .refine((v) => !v.start_date || !v.end_date || v.end_date >= v.start_date, {
      path: ['end_date'],
      message: 'End date must be on or after the start date.',
    })
    .refine((v) => !v.start_date || v.start_date <= last, { path: ['start_date'], message: tooLate })
    .refine((v) => !v.end_date || v.end_date <= last, { path: ['end_date'], message: tooLate });
}
