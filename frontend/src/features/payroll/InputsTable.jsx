import { useEffect, useId, useState } from 'react';
import { Link } from 'react-router-dom';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { inputsApi, PAYROLL_KEYS } from '../../api/payroll';
import Button from '../../components/ui/Button';
import EmptyState from '../../components/ui/EmptyState';
import FilterSelect from '../../components/ui/FilterSelect';
import { AlertIcon, SearchIcon } from '../../components/ui/icons';
import { useDebouncedValue } from '../../hooks/useDebouncedValue';
import { cx } from '../../lib/cx';
import { formatMoney } from '../../lib/format';
import { useDepartments } from '../recruitment/lookups';
import { asDeduction, formatNumber, sumInputs, warnIfTotalsDiffer } from './constants';
import EditInputModal from './EditInputModal';

const num = 'text-right tabular-nums whitespace-nowrap';

const HEADERS = [
  { key: 'employee', label: 'Employee', className: 'min-w-[12rem]' },
  { key: 'working_days', label: 'Working days', className: num },
  { key: 'days_worked', label: 'Days worked', className: num },
  { key: 'prorated_base', label: 'Prorated base', className: num },
  { key: 'overtime', label: 'Overtime', className: num },
  { key: 'unpaid', label: 'Unpaid leave', className: num },
  { key: 'allowances', label: 'Allowances', className: num },
  { key: 'other_deductions', label: 'Other deductions', className: num },
  { key: 'gross', label: 'Gross', className: num },
  { key: 'tax', label: 'Tax', className: num },
  { key: 'net', label: 'Net', className: num },
];

function Pair({ main, sub }) {
  return (
    <>
      <span className="block">{main}</span>
      <span className="block text-xs text-muted">{sub}</span>
    </>
  );
}

function EmployeeCell({ row, payslipLink }) {
  return (
    <div className="min-w-0">
      {payslipLink ? (
        <Link to={`/payslips/${row.id}`} className="font-medium text-primary hover:underline">
          {row.employee_name}
        </Link>
      ) : (
        <span className="font-medium text-ink">{row.employee_name}</span>
      )}
      <span className="block text-xs text-muted">
        <span className="font-mono">{row.employee_no}</span>
        {row.department_name ? ` · ${row.department_name}` : ''}
      </span>
      {row.note && <span className="mt-0.5 block text-xs italic text-muted">“{row.note}”</span>}
    </div>
  );
}

/** Cells after the employee cell, in HEADERS order. */
function figureCells(row) {
  return [
    ['working_days', formatNumber(row.working_days)],
    ['days_worked', formatNumber(row.days_worked)],
    ['prorated_base', formatMoney(row.prorated_base)],
    ['overtime', <Pair main={formatMoney(row.overtime_pay)} sub={`${formatNumber(row.overtime_hours)} h`} />],
    [
      'unpaid',
      <Pair
        main={asDeduction(row.unpaid_deduction)}
        sub={`${formatNumber(row.unpaid_days)} ${Number(row.unpaid_days) === 1 ? 'day' : 'days'}`}
      />,
    ],
    ['allowances', formatMoney(row.allowances)],
    ['other_deductions', asDeduction(row.other_deductions)],
    ['gross', formatMoney(row.gross)],
    ['tax', asDeduction(row.tax)],
    ['net', <span className="font-semibold">{formatMoney(row.net)}</span>],
  ];
}

/**
 * Inputs of one period (read-only table) with search, department filter and a totals row.
 * Draft + Payroll Officer: "Edit" opens a dialog (BR-28). With no search / filter, the totals row
 * shows the server's official gross and net and warns in the console if the browser sum differs.
 */
export default function InputsTable({ period, periodFetching, canEdit, locked }) {
  const searchId = useId();
  const [search, setSearch] = useState('');
  const [department, setDepartment] = useState('');
  const [editing, setEditing] = useState(null);
  const debouncedSearch = useDebouncedValue(search.trim());
  const departments = useDepartments();

  const params = {
    period: period.id,
    ...(debouncedSearch ? { search: debouncedSearch } : {}),
    ...(department ? { department_name: department } : {}),
  };
  const query = useQuery({
    queryKey: [PAYROLL_KEYS.inputs, params],
    queryFn: () => inputsApi.listAll(params),
    placeholderData: keepPreviousData,
  });

  const rows = query.data ?? [];
  const filtered = Boolean(debouncedSearch || department);
  const totals = sumInputs(rows);
  const showingAll = !filtered && query.isSuccess && !query.isPlaceholderData;

  // Only when the inputs and the period are both settled, so a save in flight never warns.
  const settled = showingAll && !query.isFetching && !periodFetching;
  useEffect(() => {
    if (settled) warnIfTotalsDiffer(period, rows, totals);
  }, [settled, rows.length, totals.gross, totals.net, period.input_count, period.total_gross, period.total_net]);

  const totalGross = showingAll ? period.total_gross : totals.gross;
  const totalNet = showingAll ? period.total_net : totals.net;

  const departmentOptions = (departments.data?.results ?? []).map((item) => ({ value: item.name, label: item.name }));
  const editable = canEdit && !locked;
  const columnCount = HEADERS.length + (editable ? 1 : 0);

  return (
    <div className="rounded-omni-lg border border-line bg-surface">
      <div className="flex flex-col gap-3 border-b border-line p-4 sm:flex-row sm:items-center">
        <div className="relative w-full sm:max-w-xs">
          <label htmlFor={searchId} className="sr-only">
            Search employees
          </label>
          <SearchIcon className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" />
          <input
            id={searchId}
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search name or employee no…"
            className="h-10 w-full rounded-omni border border-line bg-surface pl-9 pr-3 text-sm text-ink placeholder:text-muted hover:border-muted"
          />
        </div>
        <FilterSelect label="Department" value={department} onChange={setDepartment} options={departmentOptions} />
        <p className="text-sm text-muted sm:ml-auto" aria-live="polite">
          {query.isSuccess && (filtered ? `${rows.length} of ${period.input_count} employees` : `${rows.length} employees`)}
        </p>
      </div>

      <div className="overflow-x-auto">
        <table className="min-w-full text-left text-sm" aria-busy={query.isFetching || undefined}>
          <caption className="sr-only">Payroll inputs for {period.label}</caption>
          <thead className="bg-canvas text-xs font-semibold uppercase tracking-wide text-muted">
            <tr>
              {HEADERS.map((header) => (
                <th key={header.key} scope="col" className={cx('px-4 py-3', header.className)}>
                  {header.label}
                </th>
              ))}
              {editable && (
                <th scope="col" className="px-4 py-3">
                  <span className="sr-only">Actions</span>
                </th>
              )}
            </tr>
          </thead>
          <tbody className={cx('divide-y divide-line', query.isFetching && !query.isLoading && 'opacity-60')}>
            {query.isLoading &&
              Array.from({ length: 5 }, (_, i) => (
                <tr key={`skeleton-${i}`}>
                  {Array.from({ length: columnCount }, (__, j) => (
                    <td key={j} className="px-4 py-3">
                      <div className="h-4 w-3/4 animate-pulse rounded bg-canvas" />
                    </td>
                  ))}
                </tr>
              ))}

            {query.isError && !query.isLoading && (
              <tr>
                <td colSpan={columnCount}>
                  <EmptyState
                    icon={AlertIcon}
                    title="Could not load the payroll inputs"
                    description={query.error?.message}
                    action={
                      <Button variant="secondary" size="sm" onClick={() => query.refetch()}>
                        Try again
                      </Button>
                    }
                  />
                </td>
              </tr>
            )}

            {query.isSuccess && rows.length === 0 && (
              <tr>
                <td colSpan={columnCount}>
                  <EmptyState
                    title={filtered ? 'No employees match your search' : 'No employees in this period'}
                    description={
                      filtered
                        ? 'Try a different search term or clear the department filter.'
                        : 'Nobody was payable in this month. Recalculate after adding employees.'
                    }
                  />
                </td>
              </tr>
            )}

            {query.isSuccess &&
              rows.map((row) => (
                <tr key={row.id} className="align-top">
                  <td className="px-4 py-3">
                    <EmployeeCell row={row} payslipLink={locked} />
                  </td>
                  {figureCells(row).map(([key, value]) => (
                    <td key={key} className={cx('px-4 py-3 text-ink', num)}>
                      {value}
                    </td>
                  ))}
                  {editable && (
                    <td className="px-4 py-3 text-right">
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => setEditing(row)}
                        aria-label={`Edit ${row.employee_name}`}
                      >
                        Edit
                      </Button>
                    </td>
                  )}
                </tr>
              ))}
          </tbody>
          {query.isSuccess && rows.length > 0 && (
            <tfoot className="border-t-2 border-line bg-canvas font-semibold text-ink">
              <tr>
                <th scope="row" className="px-4 py-3 text-left">
                  {filtered ? `Total (${rows.length} shown)` : 'Total'}
                </th>
                <td className={cx('px-4 py-3', num)} />
                <td className={cx('px-4 py-3', num)}>{formatNumber(totals.days_worked)}</td>
                <td className={cx('px-4 py-3', num)}>{formatMoney(totals.prorated_base)}</td>
                <td className={cx('px-4 py-3', num)}>
                  <Pair main={formatMoney(totals.overtime_pay)} sub={`${formatNumber(totals.overtime_hours)} h`} />
                </td>
                <td className={cx('px-4 py-3', num)}>
                  <Pair main={asDeduction(totals.unpaid_deduction)} sub={`${formatNumber(totals.unpaid_days)} days`} />
                </td>
                <td className={cx('px-4 py-3', num)}>{formatMoney(totals.allowances)}</td>
                <td className={cx('px-4 py-3', num)}>{asDeduction(totals.other_deductions)}</td>
                <td className={cx('px-4 py-3', num)}>{formatMoney(totalGross)}</td>
                <td className={cx('px-4 py-3', num)}>{asDeduction(totals.tax)}</td>
                <td className={cx('px-4 py-3', num)}>{formatMoney(totalNet)}</td>
                {editable && <td />}
              </tr>
            </tfoot>
          )}
        </table>
      </div>

      {editing && <EditInputModal row={editing} taxRate={period.tax_rate} onClose={() => setEditing(null)} />}
    </div>
  );
}
