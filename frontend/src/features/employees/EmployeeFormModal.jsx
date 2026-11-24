import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { employeesApi, withoutTempPassword } from '../../api/employees';
import Alert from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import FormField from '../../components/ui/FormField';
import Modal, { ModalActions } from '../../components/ui/Modal';
import { ROLE_LABELS, ROLES } from '../../config/roles';
import { useApiAction } from '../../hooks/useApiAction';
import { businessDate } from '../../lib/format';
import { showFormError } from '../recruitment/formErrors';
import { useDepartments } from '../recruitment/lookups';
import { useManagerOptions } from './lookups';

const FIELDS = ['full_name', 'email', 'role', 'department', 'manager', 'job_title', 'hire_date', 'base_salary'];

const schema = z.object({
  full_name: z.string().trim().min(1, 'Enter the full name.').max(150),
  email: z.string().trim().min(1, 'Enter the email address.').email('Enter a valid email address.'),
  role: z.enum(Object.values(ROLES)),
  department: z.string().min(1, 'Choose a department.'),
  manager: z.string(),
  job_title: z.string().trim().min(1, 'Enter the job title.').max(150),
  hire_date: z.string().min(1, 'Choose the hire date.'),
  base_salary: z.coerce.number({ error: 'Enter the monthly salary.' }).min(0, 'The salary cannot be negative.'),
});

const DEFAULTS = {
  full_name: '',
  email: '',
  role: ROLES.EMPLOYEE,
  department: '',
  manager: '',
  job_title: '',
  hire_date: businessDate(),
  base_salary: '',
};

/**
 * HR "Add employee" (POST employees/). On success `onCreated(employee, tempPassword)` is called
 * from inside the mutation function, so the password is never part of the cached mutation result.
 * Render it only while open so the form starts fresh.
 */
export default function EmployeeFormModal({ onClose, onCreated }) {
  const [banner, setBanner] = useState(null);
  const departments = useDepartments();
  const managers = useManagerOptions();

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm({ resolver: zodResolver(schema), defaultValues: DEFAULTS });

  const mutation = useApiAction(
    (values) =>
      withoutTempPassword(
        employeesApi.create({
          ...values,
          department: Number(values.department),
          manager: values.manager ? Number(values.manager) : null,
          base_salary: values.base_salary.toFixed(2),
        }),
        (employee, password) => {
          // Close the form first so the handoff dialog is the only one open.
          onClose();
          onCreated(employee, password);
        },
      ),
    {
      success: (employee) => `${employee.full_name} added as ${employee.employee_no}.`,
      onError: (error) => showFormError(error, setError, FIELDS, setBanner),
    },
  );

  return (
    <Modal
      open
      size="lg"
      onClose={onClose}
      busy={mutation.isPending}
      title="Add employee"
      description="Creates the user account, the employee record and the onboarding checklist."
    >
      <form
        noValidate
        className="space-y-4"
        onSubmit={handleSubmit((values) => {
          setBanner(null);
          mutation.mutate(values);
        })}
      >
        {banner && (
          <Alert tone="danger" title="Employee not added">
            {banner}
          </Alert>
        )}
        <div className="grid gap-4 sm:grid-cols-2">
          <FormField label="Full name" required autoComplete="off" error={errors.full_name?.message} {...register('full_name')} />
          <FormField
            label="Email"
            type="email"
            required
            autoComplete="off"
            error={errors.email?.message}
            {...register('email')}
          />
          <FormField as="select" label="Role" required error={errors.role?.message} {...register('role')}>
            {Object.entries(ROLE_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </FormField>
          <FormField as="select" label="Department" required error={errors.department?.message} {...register('department')}>
            <option value="">{departments.isLoading ? 'Loading…' : 'Choose a department'}</option>
            {(departments.data?.results ?? []).map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
              </option>
            ))}
          </FormField>
          <FormField
            as="select"
            label="Manager"
            hint="Optional"
            error={errors.manager?.message}
            {...register('manager')}
          >
            <option value="">{managers.isLoading ? 'Loading…' : 'No manager'}</option>
            {(managers.data ?? []).map((m) => (
              <option key={m.value} value={m.value}>
                {m.label}
              </option>
            ))}
          </FormField>
          <FormField label="Job title" required error={errors.job_title?.message} {...register('job_title')} />
          <FormField label="Hire date" type="date" required error={errors.hire_date?.message} {...register('hire_date')} />
          <FormField
            label="Monthly salary (USD)"
            type="number"
            min={0}
            step="0.01"
            required
            error={errors.base_salary?.message}
            {...register('base_salary')}
          />
        </div>
        <ModalActions>
          <Button variant="secondary" onClick={onClose} disabled={mutation.isPending}>
            Cancel
          </Button>
          <Button type="submit" loading={mutation.isPending}>
            Add employee
          </Button>
        </ModalActions>
      </form>
    </Modal>
  );
}
