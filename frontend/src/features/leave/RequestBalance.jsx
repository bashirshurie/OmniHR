import { useBalances, useLeaveTypes, plural } from './lookups';

/**
 * The requester's available balance for the request's type and year. `available` already has
 * this pending request reserved (BR-19), so it is what is left if it is approved.
 */
export default function RequestBalance({ request, compact = false }) {
  const types = useLeaveTypes();
  const type = types.data?.find((t) => t.id === request.leave_type);
  const year = Number(request.start_date.slice(0, 4));
  const balances = useBalances({ employee: request.employee, year, enabled: Boolean(type?.requires_balance) });

  if (types.isLoading || balances.isLoading) return <span className="text-muted">…</span>;
  if (type && !type.requires_balance) return <span className="text-muted">No balance needed</span>;
  const balance = balances.data?.find((b) => b.leave_type === request.leave_type);
  if (!balance) return <span className="text-muted">—</span>;

  const available = Number(balance.available);
  const left = request.status === 'pending' ? 'left if approved' : 'available';
  return (
    <span className={available <= 0 ? 'font-medium text-warning' : 'text-ink'}>
      {plural(balance.available)}
      {!compact && <span className="text-muted"> {left}</span>}
    </span>
  );
}
