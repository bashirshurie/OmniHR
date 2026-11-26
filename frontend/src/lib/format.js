/** Business dates and times are shown in Africa/Nairobi (UTC+3, no DST) — CLAUDE.md. */
export const BUSINESS_TZ = 'Africa/Nairobi';
export const BUSINESS_OFFSET = '+03:00';
export const CURRENCY = 'USD';

const DATE_ONLY = /^\d{4}-\d{2}-\d{2}$/;

const dateFmt = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: BUSINESS_TZ });
const calendarFmt = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' });
const dateTimeFmt = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  timeZone: BUSINESS_TZ,
});
const timeFmt = new Intl.DateTimeFormat('en-GB', { hour: '2-digit', minute: '2-digit', timeZone: BUSINESS_TZ });
const dayHeadingFmt = new Intl.DateTimeFormat('en-GB', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' });
const isoDayFmt = new Intl.DateTimeFormat('en-CA', { year: 'numeric', month: '2-digit', day: '2-digit', timeZone: BUSINESS_TZ });

function calendarUtc(isoDate) {
  const [y, m, d] = isoDate.split('-').map(Number);
  return Date.UTC(y, m - 1, d);
}

/** 'YYYY-MM-DD' of an instant (default: now) in Nairobi. */
export function businessDate(value = new Date()) {
  return isoDayFmt.format(new Date(value));
}

/** 'YYYY-MM-DD' plus n calendar days. */
export function addDays(isoDate, days) {
  return new Date(calendarUtc(isoDate) + days * 86_400_000).toISOString().slice(0, 10);
}

/** A date-only value is a calendar date; a timestamp is shown as its Nairobi date. */
export function formatDate(value) {
  if (!value) return '—';
  return DATE_ONLY.test(value) ? calendarFmt.format(calendarUtc(value)) : dateFmt.format(new Date(value));
}

export function formatDateTime(value) {
  return value ? dateTimeFmt.format(new Date(value)) : '—';
}

export function formatTime(value) {
  return value ? timeFmt.format(new Date(value)) : '—';
}

/** Heading for a 'YYYY-MM-DD' group, e.g. "Wednesday 25 November". */
export function formatDayHeading(isoDate) {
  return dayHeadingFmt.format(calendarUtc(isoDate));
}

export function formatMoney(value, currency = CURRENCY) {
  if (value === null || value === undefined || value === '') return '—';
  return new Intl.NumberFormat('en-US', { style: 'currency', currency, maximumFractionDigits: 2 }).format(Number(value));
}

/** A <input type="datetime-local"> value read as Nairobi time → ISO string with offset for the API. */
export function nairobiLocalToIso(localValue) {
  if (!localValue) return '';
  const withSeconds = localValue.length === 16 ? `${localValue}:00` : localValue;
  return `${withSeconds}${BUSINESS_OFFSET}`;
}

/** An API timestamp → its Nairobi wall time as a datetime-local value ('YYYY-MM-DDTHH:mm'). */
export function isoToNairobiLocal(value) {
  if (!value) return '';
  return new Date(new Date(value).getTime() + 3 * 3_600_000).toISOString().slice(0, 16);
}

/** Now in Nairobi as a datetime-local value ('YYYY-MM-DDTHH:mm'), for the input's `min`. */
export function nairobiNowLocal() {
  const now = new Date(Date.now() + 3 * 3_600_000);
  return now.toISOString().slice(0, 16);
}

export function humanize(value = '') {
  const text = String(value).replace(/_/g, ' ');
  return text.charAt(0).toUpperCase() + text.slice(1);
}
