import { Link, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { payslipsApi, PAYROLL_KEYS } from '../../api/payroll';
import logoOnLight from '../../assets/brand/omniteckno-logo-on-light.png';
import { useAuth } from '../../auth/AuthProvider';
import Button from '../../components/ui/Button';
import EmptyState from '../../components/ui/EmptyState';
import { AlertIcon, ChevronLeftIcon, SearchIcon } from '../../components/ui/icons';
import { centsToString, formatMonth, formatNumber, toCents } from '../../features/payroll/constants';
import { formatDate, formatMoney } from '../../lib/format';

function deduction(value) {
  return Number(value) ? `−${formatMoney(value)}` : formatMoney(value);
}

/**
 * Payslip print view (F10; like the offer letter: HTML + window.print(), D-10). Outside the app
 * layout. Every figure and the employee details come from the approved snapshot (D-42); anyone
 * else's payslip → 404 "not found" (D-45).
 */
export default function PayslipPage() {
  const { id } = useParams();
  const { user } = useAuth();
  const query = useQuery({ queryKey: [PAYROLL_KEYS.payslips, 'detail', id], queryFn: () => payslipsApi.get(id) });

  const mine = query.data?.employee === user.employee_id;
  const back = mine || !['HR_ADMIN', 'PAYROLL_OFFICER'].includes(user.role)
    ? { to: '/me/payslips', label: 'Back to my payslips' }
    : { to: `/payroll/${query.data?.period}`, label: 'Back to the payroll period' };

  if (query.isLoading) {
    return <div className="mx-auto mt-10 h-[600px] max-w-3xl animate-pulse rounded-omni-lg bg-surface" role="status" aria-label="Loading" />;
  }
  if (query.isError) {
    const notFound = query.error?.status === 404;
    return (
      <div className="mx-auto max-w-3xl p-4 sm:p-8">
        <div className="rounded-omni-lg border border-line bg-surface">
          <EmptyState
            icon={notFound ? SearchIcon : AlertIcon}
            title={notFound ? 'Payslip not found' : 'Could not load the payslip'}
            description={notFound ? 'It does not exist or you do not have access to it.' : query.error?.message}
            action={
              <Link to="/me/payslips" className="text-sm font-medium text-primary hover:underline">
                Go to my payslips
              </Link>
            }
          />
        </div>
      </div>
    );
  }

  const slip = query.data;
  const earnings = [
    [`Prorated base (${formatNumber(slip.days_worked)} of ${formatNumber(slip.working_days)} working days)`, formatMoney(slip.prorated_base)],
    [`Overtime (${formatNumber(slip.overtime_hours)} h)`, formatMoney(slip.overtime_pay)],
    ['Allowances', formatMoney(slip.allowances)],
    [`Unpaid leave (${formatNumber(slip.unpaid_days)} ${Number(slip.unpaid_days) === 1 ? 'day' : 'days'})`, deduction(slip.unpaid_deduction)],
  ];
  const deductions = [
    ['Tax', deduction(slip.tax)],
    ['Other deductions', deduction(slip.other_deductions)],
  ];

  const row = ([label, value], strong = false) => (
    <tr key={label} className={strong ? 'font-semibold' : undefined}>
      <th scope="row" className="px-4 py-2.5 text-left font-normal text-ink">
        {strong ? <strong>{label}</strong> : label}
      </th>
      <td className="whitespace-nowrap px-4 py-2.5 text-right tabular-nums">{value}</td>
    </tr>
  );

  return (
    <div className="min-h-full bg-canvas print:bg-white">
      <div className="mx-auto flex max-w-3xl flex-wrap items-center justify-between gap-3 px-4 py-4 sm:px-8 print:hidden">
        <Link to={back.to} className="inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline">
          <ChevronLeftIcon className="h-4 w-4" />
          {back.label}
        </Link>
        <Button onClick={() => window.print()}>Print / Save as PDF</Button>
      </div>

      <article className="mx-auto max-w-3xl bg-surface px-6 py-10 shadow-sm sm:rounded-omni-lg sm:px-12 print:max-w-none print:rounded-none print:px-0 print:py-0 print:shadow-none">
        <header className="flex flex-col gap-4 border-b border-line pb-6 sm:flex-row sm:items-start sm:justify-between print:flex-row">
          <img src={logoOnLight} alt="OmniTeckno" className="h-10 w-auto self-start" />
          <div className="text-sm text-muted sm:text-right print:text-right">
            <p className="font-semibold text-ink">{slip.company_name}</p>
            <p>Payslip — {formatMonth(slip.period_month)}</p>
            <p>Approved {formatDate(slip.approved_at)}</p>
          </div>
        </header>

        <h1 className="mt-6 text-xl font-semibold text-ink">Payslip for {formatMonth(slip.period_month)}</h1>

        <dl className="mt-4 grid gap-4 text-sm sm:grid-cols-2 print:grid-cols-2">
          {[
            ['Employee', slip.employee_name],
            ['Employee no', <span className="font-mono">{slip.employee_no}</span>],
            ['Department', slip.department_name || '—'],
            ['Job title', slip.job_title || '—'],
            ['Pay period', `${formatMonth(slip.period_month)} (${slip.period_label})`],
            ['Monthly base salary', formatMoney(slip.base)],
          ].map(([label, value]) => (
            <div key={label}>
              <dt className="text-xs font-medium uppercase tracking-wide text-muted">{label}</dt>
              <dd className="mt-0.5 font-medium text-ink">{value}</dd>
            </div>
          ))}
        </dl>

        <div className="mt-8 grid gap-6 md:grid-cols-2 print:grid-cols-2">
          <table className="w-full self-start border border-line text-sm">
            <caption className="bg-canvas px-4 py-2 text-left text-xs font-semibold uppercase tracking-wide text-muted print:bg-white">
              Earnings
            </caption>
            <tbody className="divide-y divide-line">
              {earnings.map((item) => row(item))}
              {row(['Gross pay', formatMoney(slip.gross)], true)}
            </tbody>
          </table>
          <table className="w-full self-start border border-line text-sm">
            <caption className="bg-canvas px-4 py-2 text-left text-xs font-semibold uppercase tracking-wide text-muted print:bg-white">
              Deductions
            </caption>
            <tbody className="divide-y divide-line">
              {deductions.map((item) => row(item))}
              {row(['Total deductions', deduction(centsToString(toCents(slip.tax) + toCents(slip.other_deductions)))], true)}
            </tbody>
          </table>
        </div>

        <div className="mt-8 flex flex-col gap-1 rounded-omni-lg border-2 border-primary px-5 py-4 sm:flex-row sm:items-center sm:justify-between print:flex-row print:items-center print:justify-between">
          <span className="text-sm font-semibold uppercase tracking-wide text-muted">Net pay</span>
          <span className="text-3xl font-semibold tabular-nums text-ink">{formatMoney(slip.net)}</span>
        </div>

        <p className="mt-8 text-xs text-muted">
          Gross pay = prorated base + overtime + allowances − unpaid leave. Net pay = gross pay − tax − other deductions. Amounts in USD. Simulated payroll: no payment is made by this system. Generated
          from the approved payroll of {formatMonth(slip.period_month)}; the figures cannot change.
        </p>
      </article>
      <div className="h-10 print:hidden" />
    </div>
  );
}
