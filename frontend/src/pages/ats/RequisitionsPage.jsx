import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { jobsApi, KEYS } from '../../api/recruitment';
import { useAuth } from '../../auth/AuthProvider';
import DataTable from '../../components/ui/DataTable';
import FilterSelect from '../../components/ui/FilterSelect';
import PageHeader from '../../components/ui/PageHeader';
import StatusBadge from '../../components/ui/StatusBadge';
import { JOB_STATUS_OPTIONS } from '../../features/recruitment/constants';
import { useDepartments } from '../../features/recruitment/lookups';
import { formatDate } from '../../lib/format';

const linkButton =
  'inline-flex h-10 items-center rounded-omni bg-primary px-4 text-sm font-medium text-white hover:bg-primary-hover';

export default function RequisitionsPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const isHM = user.role === 'HIRING_MANAGER';
  const [status, setStatus] = useState('');
  const [department, setDepartment] = useState('');
  const departments = useDepartments();

  return (
    <>
      <PageHeader
        title="Job requisitions"
        description={isHM ? 'Your requisitions and their approval status.' : 'All requisitions in the company.'}
        breadcrumbs={[{ label: 'ATS' }, { label: 'Requisitions' }]}
        actions={
          isHM && (
            <Link to="/ats/requisitions/new" className={linkButton}>
              New requisition
            </Link>
          )
        }
      />
      <DataTable
        caption="Job requisitions"
        queryKey={[KEYS.jobs, 'list']}
        fetchPage={jobsApi.list}
        params={{ status, department }}
        searchPlaceholder="Search job title…"
        filters={
          <>
            <FilterSelect label="Status" value={status} onChange={setStatus} options={JOB_STATUS_OPTIONS} />
            <FilterSelect
              label="Department"
              value={department}
              onChange={setDepartment}
              options={(departments.data?.results ?? []).map((d) => ({ value: String(d.id), label: d.name }))}
            />
          </>
        }
        onRowClick={(row) => navigate(`/ats/requisitions/${row.id}`)}
        emptyTitle="No requisitions yet"
        emptyDescription={isHM ? 'Create a requisition to start hiring.' : 'Hiring managers create requisitions.'}
        columns={[
          {
            key: 'title',
            header: 'Title',
            render: (row) => (
              <Link
                to={`/ats/requisitions/${row.id}`}
                className="font-medium text-ink hover:text-primary hover:underline"
                onClick={(event) => event.stopPropagation()}
              >
                {row.title}
              </Link>
            ),
          },
          { key: 'department_name', header: 'Department', className: 'hidden md:table-cell' },
          { key: 'hiring_manager_name', header: 'Hiring manager', className: 'hidden lg:table-cell' },
          { key: 'status', header: 'Status', render: (row) => <StatusBadge status={row.status} /> },
          { key: 'applications_count', header: 'Applications', className: 'text-right' },
          {
            key: 'closes_on',
            header: 'Closes',
            className: 'hidden sm:table-cell whitespace-nowrap',
            render: (row) => formatDate(row.closes_on),
          },
        ]}
      />
    </>
  );
}
