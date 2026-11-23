import PageHeader from '../components/ui/PageHeader';
import EmptyState from '../components/ui/EmptyState';

/** Stand-in for a module page until its slice is built. */
export default function PlaceholderPage({ item }) {
  return (
    <>
      <PageHeader
        title={item.label}
        breadcrumbs={[{ label: 'Dashboard', to: '/' }, { label: item.group }, { label: item.label }]}
      />
      <div className="rounded-omni-lg border border-line bg-surface">
        <EmptyState
          title={`${item.label} is coming in ${item.slice}`}
          description="This module is part of a later slice. The menu and permissions are already in place."
        />
      </div>
    </>
  );
}
