import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { LEAVE_KEYS, leaveTypesApi } from '../../api/leave';
import Alert from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import ConfirmDialog from '../../components/ui/ConfirmDialog';
import DataTable from '../../components/ui/DataTable';
import FilterSelect from '../../components/ui/FilterSelect';
import FormField from '../../components/ui/FormField';
import Modal, { ModalActions } from '../../components/ui/Modal';
import PageHeader from '../../components/ui/PageHeader';
import StatusBadge from '../../components/ui/StatusBadge';
import { formatDays } from '../../features/leave/lookups';
import { showFormError } from '../../features/recruitment/formErrors';
import { useApiAction } from '../../hooks/useApiAction';

const FIELDS = ['name', 'annual_days', 'is_paid', 'requires_balance'];

const schema = z.object({
  name: z.string().trim().min(1, 'Name is required.').max(60, 'At most 60 characters.'),
  annual_days: z.coerce
    .number({ error: 'Enter a number.' })
    .min(0, 'Must be between 0 and 365.')
    .max(365, 'Must be between 0 and 365.')
    .refine((n) => Number.isInteger(n * 2), 'Use whole or half days.'),
  is_paid: z.boolean(),
  requires_balance: z.boolean(),
});

function Checkbox({ label, hint, ...props }) {
  return (
    <label className="flex items-start gap-3 text-sm text-ink">
      <input type="checkbox" className="mt-0.5 h-4 w-4 rounded border-line accent-primary" {...props} />
      <span>
        <span className="font-medium">{label}</span>
        {hint && <span className="block text-xs text-muted">{hint}</span>}
      </span>
    </label>
  );
}

function LeaveTypeModal({ type, onClose }) {
  const [banner, setBanner] = useState(null);
  const editing = Boolean(type);
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm({
    resolver: zodResolver(schema),
    defaultValues: type
      ? { name: type.name, annual_days: Number(type.annual_days), is_paid: type.is_paid, requires_balance: type.requires_balance }
      : { name: '', annual_days: 0, is_paid: true, requires_balance: true },
  });

  const mutation = useApiAction(
    (body) => {
      const payload = { ...body, name: body.name.trim(), annual_days: String(body.annual_days) };
      return editing ? leaveTypesApi.update(type.id, payload) : leaveTypesApi.create(payload);
    },
    {
      success: (saved) => `Leave type "${saved.name}" ${editing ? 'saved' : 'created'}.`,
      onSuccess: () => onClose(),
      onError: (error) => showFormError(error, setError, FIELDS, setBanner),
    },
  );

  return (
    <Modal
      open
      onClose={onClose}
      busy={mutation.isPending}
      title={editing ? 'Edit leave type' : 'New leave type'}
      description="New balances use the annual days; existing balances are not changed."
    >
      <form
        noValidate
        className="space-y-4"
        onSubmit={handleSubmit((body) => {
          setBanner(null);
          mutation.mutate(body);
        })}
      >
        {banner && <Alert tone="danger">{banner}</Alert>}
        <FormField label="Name" required error={errors.name?.message} {...register('name')} />
        <FormField
          type="number"
          step="0.5"
          min="0"
          max="365"
          label="Days per year"
          required
          error={errors.annual_days?.message}
          {...register('annual_days')}
        />
        <Checkbox label="Paid" hint="Unpaid leave is deducted in payroll." {...register('is_paid')} />
        <Checkbox
          label="Uses a balance"
          hint={
            editing
              ? 'Cannot change once the type has balances or requests.'
              : 'Requests are checked against the yearly balance.'
          }
          {...register('requires_balance')}
        />
        <ModalActions>
          <Button variant="secondary" onClick={onClose} disabled={mutation.isPending}>
            Cancel
          </Button>
          <Button type="submit" loading={mutation.isPending}>
            {editing ? 'Save' : 'Create'}
          </Button>
        </ModalActions>
      </form>
    </Modal>
  );
}

/** HR settings › Leave types (F08). Delete refused with `in_use` once a type has balances or requests (D-35). */
export default function LeaveTypesPage() {
  const [editing, setEditing] = useState(null); // null | 'new' | type
  const [deleting, setDeleting] = useState(null);
  const [paid, setPaid] = useState('');

  const remove = useApiAction((type) => leaveTypesApi.remove(type.id), {
    success: (_, type) => `Leave type "${type.name}" deleted.`,
    onSuccess: () => setDeleting(null),
    onError: () => setDeleting(null),
  });

  return (
    <>
      <PageHeader
        title="Leave types"
        description="The kinds of leave employees can request."
        breadcrumbs={[{ label: 'Settings' }, { label: 'Leave types' }]}
        actions={<Button onClick={() => setEditing('new')}>New leave type</Button>}
      />
      <DataTable
        caption="Leave types"
        queryKey={[LEAVE_KEYS.leaveTypes, 'list']}
        fetchPage={leaveTypesApi.list}
        params={{ is_paid: paid }}
        searchPlaceholder="Search name…"
        filters={
          <FilterSelect
            label="Paid"
            value={paid}
            onChange={setPaid}
            options={[
              { value: 'true', label: 'Paid' },
              { value: 'false', label: 'Unpaid' },
            ]}
          />
        }
        emptyTitle="No leave types yet"
        emptyAction={<Button onClick={() => setEditing('new')}>New leave type</Button>}
        columns={[
          { key: 'name', header: 'Name', render: (row) => <span className="font-medium">{row.name}</span> },
          { key: 'annual_days', header: 'Days / year', render: (row) => formatDays(row.annual_days) },
          {
            key: 'is_paid',
            header: 'Pay',
            render: (row) => <StatusBadge tone={row.is_paid ? 'success' : 'neutral'} label={row.is_paid ? 'Paid' : 'Unpaid'} />,
          },
          {
            key: 'requires_balance',
            header: 'Balance',
            className: 'hidden sm:table-cell',
            render: (row) => (row.requires_balance ? 'Uses a balance' : <span className="text-muted">No balance</span>),
          },
          {
            key: 'actions',
            header: <span className="sr-only">Actions</span>,
            className: 'text-right',
            render: (row) => (
              <div className="flex justify-end gap-2">
                <Button variant="secondary" size="sm" onClick={() => setEditing(row)}>
                  Edit
                </Button>
                <Button variant="secondary" size="sm" onClick={() => setDeleting(row)}>
                  Delete
                </Button>
              </div>
            ),
          },
        ]}
      />
      {editing && <LeaveTypeModal type={editing === 'new' ? null : editing} onClose={() => setEditing(null)} />}
      <ConfirmDialog
        open={Boolean(deleting)}
        title={`Delete "${deleting?.name ?? ''}"?`}
        description="Only a type with no balances and no requests can be deleted. This cannot be undone."
        confirmLabel="Delete"
        loading={remove.isPending}
        onConfirm={() => remove.mutate(deleting)}
        onCancel={() => setDeleting(null)}
      />
    </>
  );
}
