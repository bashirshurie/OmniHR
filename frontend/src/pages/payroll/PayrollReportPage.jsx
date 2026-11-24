import { useEffect } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { inputsApi, periodsApi, PAYROLL_KEYS } from '../../api/payroll';
import logoOnLight from '../../assets/brand/omniteckno-logo-on-light.png';
import { useAuth } from '../../auth/AuthProvider';
import Alert from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import EmptyState from '../../components/ui/EmptyState';
import { AlertIcon, ChevronLeftIcon, LockIcon, SearchIcon } from '../../components/ui/icons';
import StatusBadge from '../../components/ui/StatusBadge';
import { asDeduction, formatMonth, formatNumber, sumInputs, warnIfTotalsDiffer } from '../../features/payroll/constants';
import { formatDate, formatDateTime, formatMoney } from '../../lib/format';

/** Landscape A4 only while this page is mounted (the <style> leaves with it). */
const PRINT_CSS = '@page { size: A4 landscape; margin: 12mm; }';

const num = 'px-2 py-1.5 text-right tabular-nums whitespace-nowrap';

function Signature({ title, name, date }) {
  return (
    <div className="min-w-0">
      <p className="text-xs font-medium uppercase tracking-wide text-muted">{title}</p>
      <p className="mt-1 font-medium text-ink">{name || '—'}</p>
      <p className="text-xs text-muted">{date ? formatDateTime(date) + ' (EAT)' : 'Not yet'}</p>
      <div className="mt-10 grid grid-cols-[1fr_8rem] gap-6 text-xs text-muted">
        <div className="border-t border-ink pt-1">Signature</div>
        <div className="border-t border-ink pt-1">Date</div>
      </div>
    </div>
  );
}

/**
 * Payroll report print view (S4-b): HR Admin and Payroll Officer, outside the app layout like the
 * payslip (D-10: HTML + window.print()). Gross and net totals are the server's; the browser sum is
 * cross-checked against them (console warning on a difference).
 */
export default function PayrollReportPage() {
  const { id } = useParams();
  const { user } = useAuth();
  const periodQuery = useQuery({ queryKey: [PAYROLL_KEYS.periods, 'detail', id], queryFn: () => periodsApi.get(id) });
  const inputsQuery = useQuery({
    queryKey: [PAYROLL_KEYS.inputs, { period: id, report: true }],
    queryFn: () => inputsApi.listAll({ period: id }),
    enabled: periodQuery.isSuccess,
  });

  const period = periodQuery.data;
  const rows = inputsQuery.data ?? [];
  const totals = sumInputs(rows);
  const settled = periodQuery.isSuccess && inputsQuery.isSuccess && !periodQuery.isFetching && !inputsQuery.isFetching;

  useEffect(() => {
    if (settled) warnIfTotalsDiffer(period, rows, totals);
    // totals is derived from rows, so rows is the dependency.
  }, [settled, period, rows]);

  const back = (
    <Link to={`/payroll/${id}`} className="inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline">
      <ChevronLeftIcon className="h-4 w-4" />
      Back to the payroll period
    </Link>
  );

  if (periodQuery.isLoading || (periodQuery.isSuccess && inputsQuery.isLoading)) {
    return <div className="mx-auto mt-10 h-[600px] max-w-6xl animate-pulse rounded-omni-lg bg-surface" role="status" aria-label="Loading" />;
  }
  const error = periodQuery.error ?? inputsQuery.error;
  if (error) {
    const notFound = error.status === 404;
    return (
      <div className="mx-auto max-w-3xl p-4 sm:p-8">
        <div className="rounded-omni-lg border border-line bg-surface">
          <EmptyState
            icon={notFound ? SearchIcon : AlertIcon}
            title={notFound ? 'Payroll period not found' : 'Could not load the payroll report'}
            description={notFound ? 'It does not exist or you do not have access to it.' : error.message}
            action={
              <Link to="/payroll" className="text-sm font-medium text-primary hover:underline">
                Go to payroll periods
              </Link>
            }
          />
        </div>
      </div>
    );
  }

  const locked = period.is_locked || period.status === 'approved';

  return (
    <div className="min-h-full bg-canvas print:bg-white">
      <style>{PRINT_CSS}</style>
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-4 sm:px-8 print:hidden">
        {back}
        <Button onClick={() => window.print()}>Print / Save as PDF</Button>
      </div>
      {!locked && (
        <div className="mx-auto max-w-6xl px-4 pb-4 sm:px-8 print:hidden">
          <Alert tone="warning" title="Not final">
            This payroll is “{period.status.replace(/_/g, ' ')}”. The printed report is marked as not approved.
          </Alert>
        </div>
      )}

      <article className="mx-auto max-w-6xl bg-surface px-6 py-8 shadow-sm sm:rounded-omni-lg sm:px-10 print:max-w-none print:rounded-none print:px-0 print:py-0 print:shadow-none">
        <header className="flex flex-col gap-4 border-b border-line pb-5 sm:flex-row sm:items-start sm:justify-between print:flex-row">
          <img src={logoOnLight} alt="OmniTeckno" className="h-10 w-auto self-start" />
          <div className="text-sm text-muted sm:text-right print:text-right">
            <p className="font-semibold text-ink">{user.company?.name ?? '—'}</p>
            <p>Payroll report — {formatMonth(period.month)}</p>
            <p>Printed {formatDate(new Date().toISOString())}</p>
          </div>
        </header>

        <div className="mt-5 flex flex-wrap items-center gap-x-6 gap-y-2">
          <h1 className="text-xl font-semibold text-ink">Payroll {formatMonth(period.month)}</h1>
          {locked ? (
            <span className="inline-flex items-center gap-1.5 rounded-full bg-success/10 px-2.5 py-0.5 text-sm font-semibold text-success ring-1 ring-inset ring-success/25">
              <LockIcon className="h-4 w-4" />
              Locked
            </span>
          ) : (
            <>
              <StatusBadge status={period.status} />
              <span className="text-sm font-semibold uppercase tracking-widest text-danger">Not approved — not final</span>
            </>
          )}
          <span className="text-sm text-muted">
            {period.input_count} employees · currency USD
          </span>
        </div>

        <div className="mt-5 overflow-x-auto print:overflow-visible">
          <table className="min-w-full border border-line text-left text-xs">
            <caption className="sr-only">Payroll inputs for {period.label}</caption>
            <thead className="bg-canvas font-semibold uppercase tracking-wide text-muted print:bg-white">
              <tr className="border-b border-line">
                <th scope="col" className="px-2 py-2">No</th>
                <th scope="col" className="px-2 py-2">Employee</th>
                <th scope="col" className="px-2 py-2">Department</th>
                <th scope="col" className="px-2 py-2 text-right">Days</th>
                <th scope="col" className="px-2 py-2 text-right">Prorated base</th>
                <th scope="col" className="px-2 py-2 text-right">Overtime</th>
                <th scope="col" className="px-2 py-2 text-right">Unpaid</th>
                <th scope="col" className="px-2 py-2 text-right">Allowances</th>
                <th scope="col" className="px-2 py-2 text-right">Other ded.</th>
                <th scope="col" className="px-2 py-2 text-right">Gross</th>
                <th scope="col" className="px-2 py-2 text-right">Tax</th>
                <th scope="col" className="px-2 py-2 text-right">Net</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line text-ink">
              {rows.map((row) => (
                <tr key={row.id} className="break-inside-avoid">
                  <td className="px-2 py-1.5 font-mono">{row.employee_no}</td>
                  <td className="px-2 py-1.5">{row.employee_name}</td>
                  <td className="px-2 py-1.5">{row.department_name || '—'}</td>
                  <td className={num}>
                    {formatNumber(row.days_worked)}/{formatNumber(row.working_days)}
                  </td>
                  <td className={num}>{formatMoney(row.prorated_base)}</td>
                  <td className={num}>
                    {formatMoney(row.overtime_pay)}
                    {Number(row.overtime_hours) > 0 && <span className="text-muted"> ({formatNumber(row.overtime_hours)} h)</span>}
                  </td>
                  <td className={num}>{asDeduction(row.unpaid_deduction)}</td>
                  <td className={num}>{formatMoney(row.allowances)}</td>
                  <td className={num}>{asDeduction(row.other_deductions)}</td>
                  <td className={num}>{formatMoney(row.gross)}</td>
                  <td className={num}>{asDeduction(row.tax)}</td>
                  <td className={`${num} font-semibold`}>{formatMoney(row.net)}</td>
                </tr>
              ))}
              {rows.length === 0 && (
                <tr>
                  <td colSpan={12} className="px-2 py-6 text-center text-muted">
                    No employees in this period.
                  </td>
                </tr>
              )}
            </tbody>
            <tfoot className="border-t-2 border-ink font-semibold text-ink">
              <tr className="break-inside-avoid">
                <th scope="row" colSpan={9} className="px-2 py-2 text-right">
                  Total ({period.input_count} employees)
                </th>
                <td className={num}>{formatMoney(period.total_gross)}</td>
                <td className={num}>{asDeduction(totals.tax)}</td>
                <td className={num}>{formatMoney(period.total_net)}</td>
              </tr>
            </tfoot>
          </table>
        </div>

        <section aria-label="Sign-off" className="mt-10 grid gap-10 break-inside-avoid sm:grid-cols-2 print:grid-cols-2">
          <Signature title="Prepared by (Payroll Officer)" name={period.prepared_by_name} date={period.submitted_at ?? period.created_at} />
          <Signature title="Approved by (HR Admin)" name={period.approved_by_name} date={period.approved_at} />
        </section>

        <p className="mt-8 text-xs text-muted">
          Gross = prorated base + overtime + allowances − unpaid leave. Net = gross − tax − other deductions. Simulated
          payroll: no payment is made by this system.
          {locked && ' Approved payroll is locked; these figures cannot change.'}
        </p>
      </article>
      <div className="h-10 print:hidden" />
    </div>
  );
}
