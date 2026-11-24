import { useId, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { AUDIT_KEYS, auditApi } from '../../api/audit';
import { KEYS, lookupsApi } from '../../api/recruitment';
import Button from '../../components/ui/Button';
import { DetailList } from '../../components/ui/Card';
import DataTable from '../../components/ui/DataTable';
import FilterSelect from '../../components/ui/FilterSelect';
import Modal, { ModalActions } from '../../components/ui/Modal';
import PageHeader from '../../components/ui/PageHeader';
import { useDebouncedValue } from '../../hooks/useDebouncedValue';
import { formatDateTime } from '../../lib/format';

/** Entities that write audit entries (model names, core.transitions + services). */
const ENTITIES = [
  'Application',
  'Attendance',
  'CandidateScore',
  'Employee',
  'Interview',
  'Job',
  'LeaveRequest',
  'Offboarding',
  'Offer',
  'OnboardingTask',
  'PayrollInput',
  'PayrollPeriod',
  'Review',
  'User',
].map((value) => ({ value, label: value }));

/*
 * Defence in depth for BR-36: the server already scrubs these keys before storing an entry; if one
 * ever slipped through, the page still never shows it.
 */
const SECRET_KEY = /password|token|secret|^(access|refresh|cv|file|content|file_content)$/i;
const SAFE_KEYS = new Set(['must_change_password']);

function redact(value) {
  if (Array.isArray(value)) return value.map(redact);
  if (value && typeof value === 'object') {
    return Object.fromEntries(
      Object.entries(value).map(([key, v]) => [key, SECRET_KEY.test(key) && !SAFE_KEYS.has(key) ? '••• hidden •••' : redact(v)]),
    );
  }
  return value;
}

function TextFilter({ label, value, onChange, type = 'text', placeholder }) {
  const id = useId();
  return (
    <div className="flex items-center gap-2">
      <label htmlFor={id} className="text-sm text-muted">
        {label}
      </label>
      <input
        id={id}
        type={type}
        value={value}
        placeholder={placeholder}
        onChange={(event) => onChange(event.target.value)}
        className="h-10 w-40 rounded-omni border border-line bg-surface px-2 text-sm text-ink placeholder:text-muted hover:border-muted"
      />
    </div>
  );
}

function EntryModal({ entry, onClose }) {
  const changes = redact(entry.changes ?? {});
  const empty = !changes || Object.keys(changes).length === 0;
  return (
    <Modal open onClose={onClose} size="lg" title={entry.action} description={formatDateTime(entry.created_at)}>
      <DetailList
        items={[
          { label: 'Actor', value: entry.actor_name ? `${entry.actor_name} (${entry.actor_email})` : 'System / anonymous' },
          { label: 'Entity', value: `${entry.entity}${entry.entity_id ? ` #${entry.entity_id}` : ''}` },
          { label: 'IP address', value: entry.ip || '—' },
          { label: 'Entry', value: `#${entry.id}` },
        ]}
      />
      <h3 className="mb-2 mt-5 text-sm font-semibold text-ink">Changes</h3>
      {empty ? (
        <p className="text-sm text-muted">No field changes recorded.</p>
      ) : (
        <pre className="max-h-80 overflow-auto rounded-omni border border-line bg-canvas p-3 text-xs text-ink">
          {JSON.stringify(changes, null, 2)}
        </pre>
      )}
      <p className="mt-2 text-xs text-muted">Passwords, tokens and file contents are never recorded (BR-36).</p>
      <ModalActions>
        <Button variant="secondary" onClick={onClose}>
          Close
        </Button>
      </ModalActions>
    </Modal>
  );
}

/** HR admin › Audit log (X03): every audited action of the company, newest first. Read-only. */
export default function AuditLogPage() {
  const [entity, setEntity] = useState('');
  const [action, setAction] = useState('');
  const [actor, setActor] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [selected, setSelected] = useState(null);
  const debouncedAction = useDebouncedValue(action.trim());
  const users = useQuery({
    queryKey: [KEYS.users, 'all'],
    queryFn: () => lookupsApi.users(),
    staleTime: 5 * 60_000,
  });

  return (
    <>
      <PageHeader
        title="Audit log"
        description="Who did what and when: status changes, approvals, sign-ins and data edits. Click a row for the details."
        breadcrumbs={[{ label: 'HR admin' }, { label: 'Audit log' }]}
      />
      <DataTable
        caption="Audit log"
        queryKey={[AUDIT_KEYS.audit]}
        fetchPage={auditApi.list}
        pageSize={25}
        params={{ entity, action: debouncedAction, actor, date_from: dateFrom, date_to: dateTo }}
        searchPlaceholder="Search action, entity, id or email…"
        filters={
          <>
            <FilterSelect label="Entity" value={entity} onChange={setEntity} options={ENTITIES} />
            <TextFilter label="Action" value={action} onChange={setAction} placeholder="e.g. offer.approved" />
            <FilterSelect
              label="Actor"
              value={actor}
              onChange={setActor}
              options={(users.data?.results ?? [])
                .map((u) => ({ value: String(u.id), label: u.full_name }))
                .sort((a, b) => a.label.localeCompare(b.label))}
            />
            <TextFilter label="From" type="date" value={dateFrom} onChange={setDateFrom} />
            <TextFilter label="To" type="date" value={dateTo} onChange={setDateTo} />
          </>
        }
        onRowClick={setSelected}
        emptyTitle="No audit entries"
        emptyDescription="Actions in the system are recorded here."
        columns={[
          {
            key: 'created_at',
            header: 'When',
            className: 'whitespace-nowrap',
            render: (row) => formatDateTime(row.created_at),
          },
          {
            key: 'actor',
            header: 'Actor',
            render: (row) => (
              <div className="min-w-0">
                <p className="truncate">{row.actor_name || 'System'}</p>
                {row.actor_email && <p className="truncate text-xs text-muted">{row.actor_email}</p>}
              </div>
            ),
          },
          {
            key: 'action',
            header: 'Action',
            render: (row) => (
              <button
                type="button"
                onClick={(event) => {
                  event.stopPropagation();
                  setSelected(row);
                }}
                className="font-mono text-xs text-primary hover:underline"
              >
                {row.action}
              </button>
            ),
          },
          {
            key: 'entity',
            header: 'Entity',
            className: 'hidden sm:table-cell whitespace-nowrap',
            render: (row) => `${row.entity}${row.entity_id ? ` #${row.entity_id}` : ''}`,
          },
          { key: 'ip', header: 'IP', className: 'hidden lg:table-cell font-mono text-xs', render: (row) => row.ip || '—' },
        ]}
      />
      {selected && <EntryModal entry={selected} onClose={() => setSelected(null)} />}
    </>
  );
}
