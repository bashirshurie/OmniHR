import { cx } from '../../lib/cx';

/** White panel with an optional title row (title + actions). */
export default function Card({ title, actions, children, className, bodyClassName }) {
  return (
    <section className={cx('rounded-omni-lg border border-line bg-surface', className)}>
      {(title || actions) && (
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-5 py-3">
          {title && <h2 className="text-base font-semibold text-ink">{title}</h2>}
          {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
        </div>
      )}
      <div className={cx('p-5', bodyClassName)}>{children}</div>
    </section>
  );
}

/** Definition list grid for record details. items: [{label, value}] */
export function DetailList({ items, className }) {
  return (
    <dl className={cx('grid gap-4 sm:grid-cols-2', className)}>
      {items.map((item) => (
        <div key={item.label} className="min-w-0">
          <dt className="text-xs font-medium uppercase tracking-wide text-muted">{item.label}</dt>
          <dd className="mt-1 break-words text-sm text-ink">{item.value ?? '—'}</dd>
        </div>
      ))}
    </dl>
  );
}
