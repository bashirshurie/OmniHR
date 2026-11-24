import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { holidaysApi, LEAVE_KEYS } from '../../api/leave';
import Alert from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import ConfirmDialog from '../../components/ui/ConfirmDialog';
import DataTable from '../../components/ui/DataTable';
import FilterSelect from '../../components/ui/FilterSelect';
import FormField from '../../components/ui/FormField';
import Modal, { ModalActions } from '../../components/ui/Modal';
import PageHeader from '../../components/ui/PageHeader';
import { currentYear, useCalendar } from '../../features/leave/lookups';
import { showFormError } from '../../features/recruitment/formErrors';
import { useApiAction } from '../../hooks/useApiAction';
import { formatDate, formatDayHeading } from '../../lib/format';

const FIELDS = ['date', 'name'];

const schema = z.object({
  date: z.string().min(1, 'Choose a date.'),
  name: z.string().trim().min(1, 'Name is required.').max(120, 'At most 120 characters.'),
});

function HolidayModal({ holiday, onClose }) {
  const [banner, setBanner] = useState(null);
  const editing = Boolean(holiday);
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm({
    resolver: zodResolver(schema),
    defaultValues: holiday ? { date: holiday.date, name: holiday.name } : { date: '', name: '' },
  });

  const mutation = useApiAction(
    (body) => {
      const payload = { date: body.date, name: body.name.trim() };
      return editing ? holidaysApi.update(holiday.id, payload) : holidaysApi.create(payload);
    },
    {
      success: (saved) => `${saved.name} (${formatDate(saved.date)}) ${editing ? 'saved' : 'added'}.`,
      onSuccess: () => onClose(),
      onError: (error) => showFormError(error, setError, FIELDS, setBanner),
    },
  );

  return (
    <Modal
      open
      onClose={onClose}
      busy={mutation.isPending}
      title={editing ? 'Edit public holiday' : 'New public holiday'}
      description="Holidays are not counted as leave days. Requests already made keep their day count."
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
        <FormField
          type="date"
          label="Date"
          required
          hint={editing ? 'The date cannot move while a pending or approved request covers it.' : undefined}
          error={errors.date?.message}
          {...register('date')}
        />
        <FormField label="Name" required error={errors.name?.message} {...register('name')} />
        <ModalActions>
          <Button variant="secondary" onClick={onClose} disabled={mutation.isPending}>
            Cancel
          </Button>
          <Button type="submit" loading={mutation.isPending}>
            {editing ? 'Save' : 'Add holiday'}
          </Button>
        </ModalActions>
      </form>
    </Modal>
  );
}

/** HR settings › Public holidays (BR-17). Delete / move refused with `in_use` under a pending or approved request (D-35). */
export default function HolidaysPage() {
  const thisYear = currentYear();
  const calendar = useCalendar();
  const [year, setYear] = useState(String(thisYear));
  const [editing, setEditing] = useState(null);
  const [deleting, setDeleting] = useState(null);
  const years = [thisYear - 1, thisYear, thisYear + 1].map((y) => ({ value: String(y), label: String(y) }));

  const remove = useApiAction((holiday) => holidaysApi.remove(holiday.id), {
    success: (_, holiday) => `${holiday.name} deleted.`,
    onSuccess: () => setDeleting(null),
    onError: () => setDeleting(null),
  });

  return (
    <>
      <PageHeader
        title="Public holidays"
        description={
          calendar.data
            ? `Company holidays. The weekend (${calendar.data.weekendText}) is never counted either.`
            : 'Company holidays. The weekend is never counted either.'
        }
        breadcrumbs={[{ label: 'Settings' }, { label: 'Public holidays' }]}
        actions={<Button onClick={() => setEditing('new')}>New holiday</Button>}
      />
      <DataTable
        caption="Public holidays"
        queryKey={[LEAVE_KEYS.holidays, 'list']}
        fetchPage={holidaysApi.list}
        params={{ year }}
        searchPlaceholder="Search name…"
        filters={<FilterSelect label="Year" value={year} onChange={setYear} options={years} allLabel="All years" />}
        emptyTitle={year ? `No holidays in ${year}` : 'No holidays yet'}
        emptyAction={<Button onClick={() => setEditing('new')}>New holiday</Button>}
        columns={[
          {
            key: 'date',
            header: 'Date',
            className: 'whitespace-nowrap',
            render: (row) => (
              <div>
                <p className="font-medium text-ink">{formatDate(row.date)}</p>
                <p className="text-xs text-muted">{formatDayHeading(row.date).split(' ')[0]}</p>
              </div>
            ),
          },
          { key: 'name', header: 'Name' },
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
      {editing && <HolidayModal holiday={editing === 'new' ? null : editing} onClose={() => setEditing(null)} />}
      <ConfirmDialog
        open={Boolean(deleting)}
        title={`Delete ${deleting?.name ?? ''}?`}
        description={
          deleting
            ? `${formatDate(deleting.date)} becomes a normal working day for new requests. A holiday inside a pending or approved request cannot be deleted.`
            : ''
        }
        confirmLabel="Delete"
        loading={remove.isPending}
        onConfirm={() => remove.mutate(deleting)}
        onCancel={() => setDeleting(null)}
      />
    </>
  );
}
