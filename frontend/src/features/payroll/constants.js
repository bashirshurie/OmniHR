import { formatMoney } from '../../lib/format';

/** PayrollPeriod state machine (SPEC §5): draft → in_review → approved 🔒 · in_review → draft (return). */
export const PERIOD_STEPS = [
  { status: 'draft', label: 'Draft' },
  { status: 'in_review', label: 'In review' },
  { status: 'approved', label: 'Approved' },
];

export const PERIOD_STATUS_OPTIONS = PERIOD_STEPS.map((step) => ({ value: step.status, label: step.label }));

const monthFmt = new Intl.DateTimeFormat('en-GB', { month: 'long', year: 'numeric', timeZone: 'UTC' });

/** 'YYYY-MM' or 'YYYY-MM-DD' → "November 2026". */
export function formatMonth(value) {
  if (!value) return '—';
  const [y, m] = value.split('-').map(Number);
  return monthFmt.format(Date.UTC(y, m - 1, 1));
}

/** Money string (Decimal from the API) → integer cents, so sums never drift. */
export function toCents(value) {
  if (value === null || value === undefined || value === '') return 0;
  const [whole, fraction = ''] = String(value).trim().split('.');
  const negative = whole.startsWith('-');
  const cents = Math.abs(Number(whole)) * 100 + Number(fraction.padEnd(2, '0').slice(0, 2));
  return negative ? -cents : cents;
}

export function centsToString(cents) {
  const sign = cents < 0 ? '-' : '';
  const abs = Math.abs(cents);
  return `${sign}${Math.floor(abs / 100)}.${String(abs % 100).padStart(2, '0')}`;
}

/** Money columns of an input (all Decimal(12,2)); summed in the totals row. */
export const MONEY_FIELDS = [
  'prorated_base',
  'overtime_pay',
  'unpaid_deduction',
  'allowances',
  'other_deductions',
  'gross',
  'tax',
  'net',
];

/** Plain-number columns summed in the totals row (days and hours, 2 decimals at most). */
export const NUMBER_FIELDS = ['days_worked', 'overtime_hours', 'unpaid_days'];

/** Totals of a list of inputs: money as strings (exact), numbers as numbers. */
export function sumInputs(rows) {
  const totals = {};
  for (const field of [...MONEY_FIELDS, ...NUMBER_FIELDS]) {
    totals[field] = centsToString(rows.reduce((sum, row) => sum + toCents(row[field]), 0));
  }
  return totals;
}

/** Plain decimal (days, hours) without trailing zeros: "21.00" → "21", "2.50" → "2.5". */
export function formatNumber(value) {
  if (value === null || value === undefined || value === '') return '—';
  return String(Number(value));
}

/** Decimal string → BigInt scaled by 10^places (exact; no floats). "0.05", 2 → 5n. */
function scaled(value, places) {
  const [whole, fraction = ''] = String(value).trim().replace(/^-/, '').split('.');
  const result = BigInt(whole || '0') * 10n ** BigInt(places) + BigInt((fraction + '0'.repeat(places)).slice(0, places) || '0');
  return String(value).trim().startsWith('-') ? -result : result;
}

/** a / b rounded half up (away from zero on ties), like Decimal ROUND_HALF_UP; b > 0. */
function divideHalfUp(a, b) {
  const sign = a < 0n ? -1n : 1n;
  const abs = a < 0n ? -a : a;
  return sign * ((abs * 2n + b) / (2n * b));
}

/**
 * Preview of an input after an edit of allowances / other deductions (SPEC §6, calculations.py):
 * gross = prorated base − unpaid + overtime + allowances; tax = round_half_up(gross × rate);
 * net = gross − tax − other deductions. Only allowances change gross, so
 * new gross = current gross − current allowances + new allowances. Exact cents; the server stays
 * the authority. Returns strings, or null when an amount is not a valid number.
 */
export function previewTotals(row, { allowances, other_deductions: otherDeductions }, taxRate) {
  const valid = (value) => /^\d{1,10}(\.\d{1,2})?$/.test(String(value ?? '').trim());
  if (!valid(allowances) || !valid(otherDeductions) || taxRate == null) return null;
  const places = (String(taxRate).split('.')[1] ?? '').length;
  const rate = scaled(taxRate, places);
  const denominator = 10n ** BigInt(places);
  const gross = scaled(row.gross, 2) - scaled(row.allowances, 2) + scaled(allowances, 2);
  const tax = divideHalfUp(gross * rate, denominator);
  const net = gross - tax - scaled(otherDeductions, 2);
  return { gross: centsToString(Number(gross)), tax: centsToString(Number(tax)), net: centsToString(Number(net)) };
}

/**
 * Cross-check (S4-b): with the whole period on screen, the browser sum must equal the server's
 * totals; a difference means a rounding bug, so it is logged for developers.
 */
export function warnIfTotalsDiffer(period, rows, totals) {
  const mismatches = [
    ['rows', rows.length, period.input_count],
    ['gross', totals.gross, period.total_gross],
    ['net', totals.net, period.total_net],
  ].filter(([, browser, server]) => String(browser) !== String(server));
  if (mismatches.length) {
    console.warn(
      `[payroll] Period ${period.label}: browser totals differ from the server's.`,
      Object.fromEntries(mismatches.map(([name, browser, server]) => [name, { browser, server }])),
    );
  }
}

/** Deductions are shown with a minus sign when not zero. */
export function asDeduction(value) {
  return Number(value) ? `−${formatMoney(value)}` : formatMoney(value);
}
