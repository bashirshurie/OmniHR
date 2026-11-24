import { businessDate } from '../../lib/format';

/** The four ratings (D-49), in form order. */
export const CRITERIA = [
  { key: 'quality', label: 'Quality of work', hint: 'Accuracy, thoroughness, standards' },
  { key: 'delivery', label: 'Delivery', hint: 'Meets deadlines and commitments' },
  { key: 'teamwork', label: 'Teamwork', hint: 'Collaboration and support for others' },
  { key: 'communication', label: 'Communication', hint: 'Clear, timely, respectful' },
];

export const RATING_LABELS = {
  1: 'Poor',
  2: 'Needs improvement',
  3: 'Meets expectations',
  4: 'Exceeds expectations',
  5: 'Outstanding',
};

export const REVIEW_STATUS_OPTIONS = [
  { value: 'draft', label: 'Draft' },
  { value: 'submitted', label: 'Submitted' },
  { value: 'acknowledged', label: 'Acknowledged' },
];

/** Half-year period of a business date: 'YYYY-H1' (Jan–Jun) or 'YYYY-H2'. */
export function periodOf(isoDate = businessDate()) {
  const [year, month] = isoDate.split('-').map(Number);
  return `${year}-H${month <= 6 ? 1 : 2}`;
}

/** Periods for pickers and filters: this year and last year, newest first. */
export function periodOptions() {
  const year = Number(businessDate().slice(0, 4));
  return [year, year - 1].flatMap((y) => [`${y}-H2`, `${y}-H1`]).map((p) => ({ value: p, label: formatPeriod(p) }));
}

/** '2026-H2' → 'H2 2026 (Jul–Dec)'. */
export function formatPeriod(period) {
  const match = /^(\d{4})-H([12])$/.exec(period || '');
  if (!match) return period || '—';
  return `H${match[2]} ${match[1]} (${match[2] === '1' ? 'Jan–Jun' : 'Jul–Dec'})`;
}

/**
 * Live overall = average of the four ratings, 2 dp, ROUND_HALF_UP — the same rule as the server
 * (D-49). Integer arithmetic in hundredths, so 3.125 never becomes 3.12. Null until all four are set.
 */
export function computeOverall(values) {
  const ratings = CRITERIA.map(({ key }) => Number(values[key]));
  if (ratings.some((r) => !Number.isInteger(r) || r < 1 || r > 5)) return null;
  const sum = ratings.reduce((a, b) => a + b, 0);
  // sum / 4 in hundredths = sum * 25 exactly (an integer), so no rounding is ever needed.
  const hundredths = sum * 25;
  return `${Math.floor(hundredths / 100)}.${String(hundredths % 100).padStart(2, '0')}`;
}

export function formatOverall(value) {
  return value == null || value === '' ? '—' : `${Number(value).toFixed(2)} / 5`;
}
