import { useId } from 'react';

/** Compact labelled <select> for list filters. options: [{value, label}]; '' = all. */
export default function FilterSelect({ label, value, onChange, options, allLabel = 'All' }) {
  const id = useId();
  return (
    <div className="flex items-center gap-2">
      <label htmlFor={id} className="text-sm text-muted">
        {label}
      </label>
      <select
        id={id}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="h-10 max-w-[14rem] rounded-omni border border-line bg-surface px-2 text-sm text-ink hover:border-muted"
      >
        <option value="">{allLabel}</option>
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </div>
  );
}
