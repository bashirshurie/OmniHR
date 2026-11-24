import EmptyState from '../../components/ui/EmptyState';
import { formatDays } from './lookups';

/** One card per leave type: entitled / used / pending / available (BR-19). */
export default function BalanceCards({ query, year }) {
  if (query.isLoading) {
    return (
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3" role="status" aria-label="Loading balances">
        {[0, 1].map((i) => (
          <div key={i} className="h-32 animate-pulse rounded-omni-lg border border-line bg-surface" />
        ))}
      </div>
    );
  }
  if (query.isError) {
    return <p className="text-sm text-danger">Could not load your balances. {query.error?.message}</p>;
  }
  const balances = query.data ?? [];
  if (balances.length === 0) {
    return (
      <div className="rounded-omni-lg border border-line bg-surface">
        <EmptyState
          title={`No leave balances for ${year}`}
          description="Balances are granted when you are hired and at the start of each year. Ask HR if one is missing."
        />
      </div>
    );
  }
  return (
    <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
      {balances.map((balance) => {
        const available = Number(balance.available);
        return (
          <li key={balance.id} className="rounded-omni-lg border border-line bg-surface p-5">
            <div className="flex items-baseline justify-between gap-2">
              <h3 className="font-semibold text-ink">{balance.leave_type_name}</h3>
              <span className="text-xs text-muted">{balance.year}</span>
            </div>
            <p className="mt-2 text-3xl font-semibold text-ink">
              {formatDays(balance.available)}
              <span className="ml-1 text-sm font-medium text-muted">days available</span>
            </p>
            <dl className="mt-3 grid grid-cols-3 gap-2 border-t border-line pt-3 text-sm">
              {[
                ['Entitled', balance.entitled],
                ['Used', balance.used],
                ['Pending', balance.pending],
              ].map(([label, value]) => (
                <div key={label}>
                  <dt className="text-xs text-muted">{label}</dt>
                  <dd className="font-medium text-ink">{formatDays(value)}</dd>
                </div>
              ))}
            </dl>
            {available <= 0 && <p className="mt-2 text-xs font-medium text-warning">No days left this year.</p>}
          </li>
        );
      })}
    </ul>
  );
}
