import { describe, expect, it } from 'vitest';
import { employeeSchema } from './employees/employeeSchema';
import { lastRequestDate, leaveRequestSchema } from './leave/leaveSchema';
import { interviewSchema } from './recruitment/interviewSchema';
import { reasonSchema } from './recruitment/ReasonModal';

/** { field: first message } of a failed parse, {} when valid. */
function errorsOf(schema, values) {
  const result = schema.safeParse(values);
  if (result.success) return {};
  const errors = {};
  for (const issue of result.error.issues) {
    const key = issue.path.join('.');
    if (!(key in errors)) errors[key] = issue.message;
  }
  return errors;
}

describe('leave request schema (BR-18, D-54)', () => {
  const schema = leaveRequestSchema({ today: '2026-11-26' });
  const valid = { leave_type: '1', start_date: '2026-12-01', end_date: '2026-12-03', reason: '' };

  it('accepts a normal request and one crossing 31 Dec', () => {
    expect(errorsOf(schema, valid)).toEqual({});
    expect(errorsOf(schema, { ...valid, start_date: '2026-12-29', end_date: '2027-01-04' })).toEqual({});
  });

  it('end before start → error on end_date; the same day is fine', () => {
    expect(errorsOf(schema, { ...valid, end_date: '2026-11-30' })).toEqual({
      end_date: 'End date must be on or after the start date.',
    });
    expect(errorsOf(schema, { ...valid, end_date: valid.start_date })).toEqual({});
  });

  it('nothing after 31 Dec of next year', () => {
    expect(lastRequestDate('2026-11-26')).toBe('2027-12-31');
    expect(errorsOf(schema, { ...valid, end_date: '2028-01-03' })).toHaveProperty('end_date', expect.stringContaining('2027-12-31'));
    expect(errorsOf(schema, { ...valid, start_date: '2028-01-02', end_date: '2028-01-03' })).toHaveProperty('start_date');
    expect(errorsOf(schema, { ...valid, end_date: '2027-12-31' })).toEqual({});
  });

  it('requires the type and both dates', () => {
    const errors = errorsOf(schema, { leave_type: '', start_date: '', end_date: '', reason: '' });
    expect(Object.keys(errors).sort()).toEqual(['end_date', 'leave_type', 'start_date']);
  });
});

describe('add employee schema (F07)', () => {
  const valid = {
    full_name: 'Asha Noor',
    email: 'asha@example.com',
    role: 'EMPLOYEE',
    department: '2',
    manager: '',
    job_title: 'Accountant',
    hire_date: '2026-12-01',
    base_salary: '1200',
  };

  it('accepts a complete employee', () => {
    expect(errorsOf(employeeSchema, valid)).toEqual({});
  });

  it('requires name, a valid email, department, job title and hire date', () => {
    const errors = errorsOf(employeeSchema, {
      ...valid,
      full_name: ' ',
      email: 'not-an-email',
      department: '',
      job_title: '',
      hire_date: '',
    });
    expect(Object.keys(errors).sort()).toEqual(['department', 'email', 'full_name', 'hire_date', 'job_title']);
    expect(errors.email).toBe('Enter a valid email address.');
  });

  it('salary must be a number and not negative (≥ 0, like the server and the DB constraint)', () => {
    expect(errorsOf(employeeSchema, { ...valid, base_salary: '-1' })).toEqual({ base_salary: 'The salary cannot be negative.' });
    expect(errorsOf(employeeSchema, { ...valid, base_salary: 'abc' })).toHaveProperty('base_salary');
    expect(errorsOf(employeeSchema, { ...valid, base_salary: '0' })).toEqual({});
  });

  it('rejects an unknown role', () => {
    expect(errorsOf(employeeSchema, { ...valid, role: 'CEO' })).toHaveProperty('role');
  });
});

describe('interview schedule / reschedule schema (BR-08, D-57)', () => {
  const now = () => Date.parse('2026-11-26T09:00:00+03:00');
  const valid = {
    application: '5',
    interviewer: '2',
    scheduled_at: '2026-11-27T10:00',
    duration_min: '60',
    mode: 'video',
    location: '',
  };

  it('schedule: accepts a future slot, needs an application', () => {
    const schema = interviewSchema({ now });
    expect(errorsOf(schema, valid)).toEqual({});
    expect(errorsOf(schema, { ...valid, application: '' })).toEqual({ application: 'Choose an application.' });
  });

  it('the start must be in the future (EAT)', () => {
    expect(errorsOf(interviewSchema({ now }), { ...valid, scheduled_at: '2026-11-26T08:59' })).toEqual({
      scheduled_at: 'The interview must be in the future.',
    });
  });

  it('end after start: the duration is 1–480 whole minutes', () => {
    const schema = interviewSchema({ now });
    expect(errorsOf(schema, { ...valid, duration_min: '0' })).toEqual({ duration_min: 'At least 1 minute.' });
    expect(errorsOf(schema, { ...valid, duration_min: '481' })).toEqual({ duration_min: 'At most 480 minutes (8 hours).' });
    expect(errorsOf(schema, { ...valid, duration_min: '30.5' })).toEqual({ duration_min: 'Whole minutes only.' });
  });

  it('reschedule: no application; an unchanged past start is allowed, a changed one must be future', () => {
    const schema = interviewSchema({ needsApplication: false, originalScheduledAt: '2026-11-26T08:00', now });
    const edit = { ...valid, application: undefined, scheduled_at: '2026-11-26T08:00', location: 'Room 4' };
    expect(errorsOf(schema, edit)).toEqual({});
    expect(errorsOf(schema, { ...edit, scheduled_at: '2026-11-26T08:30' })).toEqual({
      scheduled_at: 'The interview must be in the future.',
    });
  });
});

describe('reason schema (reopen an onboarding task, D-58)', () => {
  it('trims and requires 5–500 characters', () => {
    const schema = reasonSchema({ minLength: 5, maxLength: 500 });
    expect(errorsOf(schema, { reason: '' })).toEqual({ reason: 'A reason is required.' });
    expect(errorsOf(schema, { reason: '  oops  ' })).toEqual({ reason: 'At least 5 characters.' });
    expect(errorsOf(schema, { reason: 'Signed the wrong contract' })).toEqual({});
    expect(errorsOf(schema, { reason: 'x'.repeat(501) })).toEqual({ reason: 'At most 500 characters.' });
  });
});
