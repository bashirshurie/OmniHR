import { useId } from 'react';

/** Compact labelled date input for list filters ('' = no limit). */
export default function DateFilter({ label, value, onChange, min, max }) {
  const id = useId();
  return (
    <div className="flex items-center gap-2">
      <label htmlFor={id} className="text-sm text-muted">
        {label}
      </label>
      <input
        id={id}
        type="date"
        value={value}
        min={min}
        max={max}
        onChange={(event) => onChange(event.target.value)}
        className="h-10 rounded-omni border border-line bg-surface px-2 text-sm text-ink hover:border-muted"
      />
    </div>
  );
}
