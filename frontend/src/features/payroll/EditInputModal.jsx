import { useState } from 'react';
import { useForm, useWatch } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { inputsApi } from '../../api/payroll';
import Alert from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import { DetailList } from '../../components/ui/Card';
import FormField from '../../components/ui/FormField';
import Modal, { ModalActions } from '../../components/ui/Modal';
import { useApiAction } from '../../hooks/useApiAction';
import { cx } from '../../lib/cx';
import { formatMoney } from '../../lib/format';
import { showFormError } from '../recruitment/formErrors';
import { formatNumber, previewTotals } from './constants';

const money = z
  .string()
  .trim()
  .min(1, 'Enter an amount (0 if none).')
  .regex(/^\d{1,10}(\.\d{1,2})?$/, 'A positive amount with at most 2 decimals.');

const schema = z.object({
  allowances: money,
  other_deductions: money,
  note: z.string().max(500, 'At most 500 characters.'),
});

const FIELDS = ['allowances', 'other_deductions', 'note'];

function PreviewRow({ label, current, next, strong = false, negative = false }) {
  const changed = next != null && next !== current;
  return (
    <tr className={strong ? 'font-semibold' : undefined}>
      <th scope="row" className="py-1.5 pr-4 text-left font-medium text-muted">
        {label}
      </th>
      <td className="whitespace-nowrap py-1.5 text-right tabular-nums text-muted">{formatMoney(current)}</td>
      <td aria-hidden="true" className="px-2 py-1.5 text-center text-muted">
        →
      </td>
      <td
        className={cx(
          'whitespace-nowrap py-1.5 text-right tabular-nums',
          negative ? 'text-danger' : changed ? 'text-primary' : 'text-ink',
        )}
      >
        {next == null ? '—' : formatMoney(next)}
      </td>
    </tr>
  );
}

/**
 * Draft, Payroll Officer (BR-28): edit allowances, other deductions and note of one input.
 * The preview uses the server's tax rate (D-46) and the same cents rounding as the server, but
 * the server stays the authority: after saving, its figures are shown (toast + table refetch).
 */
export default function EditInputModal({ row, taxRate, onClose }) {
  const [banner, setBanner] = useState(null);
  const {
    register,
    handleSubmit,
    setError,
    control,
    formState: { errors },
  } = useForm({
    resolver: zodResolver(schema),
    defaultValues: { allowances: row.allowances, other_deductions: row.other_deductions, note: row.note ?? '' },
  });
  const [allowances, otherDeductions] = useWatch({ control, name: ['allowances', 'other_deductions'] });
  const preview = previewTotals(row, { allowances, other_deductions: otherDeductions }, taxRate);
  const negativeNet = preview != null && preview.net.startsWith('-');

  const mutation = useApiAction((values) => inputsApi.update(row.id, values), {
    success: (saved) =>
      `Saved ${saved.employee_name}: gross ${formatMoney(saved.gross)}, tax ${formatMoney(saved.tax)}, net ${formatMoney(saved.net)}.`,
    onSuccess: onClose,
    onError: (error) => showFormError(error, setError, FIELDS, setBanner),
  });

  return (
    <Modal
      open
      size="lg"
      onClose={onClose}
      busy={mutation.isPending}
      title={`Edit ${row.employee_name}`}
      description="Allowances, other deductions and the note. Everything else comes from attendance, leave and the employee record."
    >
      <form
        noValidate
        onSubmit={handleSubmit((values) => {
          setBanner(null);
          mutation.mutate(values);
        })}
      >
        {banner && (
          <Alert tone="danger" className="mb-4">
            {banner}
          </Alert>
        )}

        <section aria-label="Employee summary" className="mb-5 rounded-omni border border-line bg-canvas p-4">
          <DetailList
            className="sm:grid-cols-3"
            items={[
              { label: 'Employee', value: row.employee_name },
              { label: 'Employee no', value: <span className="font-mono">{row.employee_no}</span> },
              { label: 'Department', value: row.department_name || '—' },
              {
                label: 'Base',
                value: (
                  <>
                    {formatMoney(row.base)} / month
                    <span className="block text-xs text-muted">
                      Prorated {formatMoney(row.prorated_base)} ({formatNumber(row.days_worked)} of{' '}
                      {formatNumber(row.working_days)} days)
                    </span>
                  </>
                ),
              },
              { label: 'Overtime', value: `${formatMoney(row.overtime_pay)} (${formatNumber(row.overtime_hours)} h)` },
              {
                label: 'Unpaid leave',
                value: `−${formatMoney(row.unpaid_deduction)} (${formatNumber(row.unpaid_days)} ${
                  Number(row.unpaid_days) === 1 ? 'day' : 'days'
                })`,
              },
            ]}
          />
        </section>

        <div className="grid gap-4 sm:grid-cols-2">
          <FormField
            label="Allowances (USD)"
            inputMode="decimal"
            required
            error={errors.allowances?.message}
            {...register('allowances')}
          />
          <FormField
            label="Other deductions (USD)"
            inputMode="decimal"
            required
            error={errors.other_deductions?.message}
            {...register('other_deductions')}
          />
          <FormField
            as="textarea"
            label="Note"
            className="sm:col-span-2"
            hint="Why this allowance or deduction (optional, max 500 characters)."
            error={errors.note?.message}
            {...register('note')}
          />
        </div>

        <section aria-label="Preview" aria-live="polite" className="mt-5 rounded-omni border border-line p-4">
          <h3 className="text-sm font-semibold text-ink">Preview: current → new</h3>
          <table className="mt-2 w-full text-sm">
            <tbody>
              <PreviewRow label="Gross" current={row.gross} next={preview?.gross} />
              <PreviewRow label="Tax" current={row.tax} next={preview?.tax} />
              <PreviewRow label="Net" current={row.net} next={preview?.net} strong negative={negativeNet} />
            </tbody>
          </table>
          {negativeNet ? (
            <p className="mt-2 text-xs font-medium text-danger">Net pay cannot go below zero; the server will refuse this.</p>
          ) : (
            <p className="mt-2 text-xs text-muted">
              Estimate with the server’s tax rate ({(Number(taxRate) * 100).toFixed(2).replace(/\.?0+$/, '')} %). The saved figures come from the server.
            </p>
          )}
        </section>

        <ModalActions>
          <Button variant="secondary" onClick={onClose} disabled={mutation.isPending}>
            Cancel
          </Button>
          <Button type="submit" loading={mutation.isPending}>
            Save
          </Button>
        </ModalActions>
      </form>
    </Modal>
  );
}
