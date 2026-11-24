import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { employeesApi } from '../../api/employees';
import Alert from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import FormField from '../../components/ui/FormField';
import Modal, { ModalActions } from '../../components/ui/Modal';
import { useApiAction } from '../../hooks/useApiAction';
import { showFormError } from '../recruitment/formErrors';
import { useDepartments } from '../recruitment/lookups';
import { HR_EDITABLE, SELF_EDITABLE } from './constants';
import { useManagerOptions } from './lookups';

const contact = {
  phone: z.string().trim().max(30, 'At most 30 characters.'),
  address: z.string().trim().max(255, 'At most 255 characters.'),
};

const SCHEMAS = {
  self: z.object(contact),
  hr: z.object({
    ...contact,
    job_title: z.string().trim().min(1, 'Enter the job title.').max(150),
    department: z.string().min(1, 'Choose a department.'),
    manager: z.string(),
    hire_date: z.string().min(1, 'Choose the hire date.'),
    base_salary: z.coerce.number({ error: 'Enter the monthly salary.' }).min(0, 'The salary cannot be negative.'),
  }),
};

function toForm(employee) {
  return {
    phone: employee.phone ?? '',
    address: employee.address ?? '',
    job_title: employee.job_title ?? '',
    department: employee.department ? String(employee.department) : '',
    manager: employee.manager ? String(employee.manager) : '',
    hire_date: employee.hire_date ?? '',
    base_salary: employee.base_salary ?? '',
  };
}

function toBody(mode, values) {
  if (mode === 'self') return { phone: values.phone, address: values.address };
  return {
    ...values,
    department: Number(values.department),
    manager: values.manager ? Number(values.manager) : null,
    base_salary: values.base_salary.toFixed(2),
  };
}

/**
 * Edit an employee. mode="hr": the D-29 fields; mode="self": phone and address only (D-32).
 * Employee no and status are never editable (BR-16). Render only while open.
 */
export default function EditEmployeeModal({ employee, mode, onClose }) {
  const [banner, setBanner] = useState(null);
  const isHR = mode === 'hr';
  const departments = useDepartments();
  const managers = useManagerOptions({ enabled: isHR });
  const fields = isHR ? HR_EDITABLE : SELF_EDITABLE;

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm({ resolver: zodResolver(SCHEMAS[mode]), defaultValues: toForm(employee) });

  const mutation = useApiAction((values) => employeesApi.update(employee.id, toBody(mode, values)), {
    success: isHR ? 'Employee updated.' : 'Contact details updated.',
    onSuccess: () => onClose(),
    onError: (error) => showFormError(error, setError, fields, setBanner),
  });

  return (
    <Modal
      open
      size={isHR ? 'lg' : 'md'}
      onClose={onClose}
      busy={mutation.isPending}
      title={isHR ? `Edit ${employee.full_name}` : 'Edit contact details'}
      description={
        isHR
          ? `Employee no ${employee.employee_no} and the status cannot be changed here.`
          : 'You can change your phone and address. Ask HR to change anything else.'
      }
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
          <Alert tone="danger" title="Changes not saved">
            {banner}
          </Alert>
        )}
        <div className={isHR ? 'grid gap-4 sm:grid-cols-2' : 'space-y-4'}>
          {isHR && (
            <>
              <FormField label="Job title" required error={errors.job_title?.message} {...register('job_title')} />
              <FormField as="select" label="Department" required error={errors.department?.message} {...register('department')}>
                <option value="">Choose a department</option>
                {(departments.data?.results ?? []).map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name}
                  </option>
                ))}
              </FormField>
              <FormField as="select" label="Manager" hint="Optional" error={errors.manager?.message} {...register('manager')}>
                <option value="">No manager</option>
                {(managers.data ?? [])
                  .filter((m) => m.value !== String(employee.id))
                  .map((m) => (
                    <option key={m.value} value={m.value}>
                      {m.label}
                    </option>
                  ))}
              </FormField>
              <FormField
                label="Hire date"
                type="date"
                required
                hint="Does not move existing onboarding due dates."
                error={errors.hire_date?.message}
                {...register('hire_date')}
              />
              <FormField
                label="Monthly salary (USD)"
                type="number"
                min={0}
                step="0.01"
                required
                error={errors.base_salary?.message}
                {...register('base_salary')}
              />
            </>
          )}
          <FormField label="Phone" type="tel" autoComplete="tel" error={errors.phone?.message} {...register('phone')} />
          <FormField
            label="Address"
            autoComplete="street-address"
            className={isHR ? 'sm:col-span-2' : undefined}
            error={errors.address?.message}
            {...register('address')}
          />
        </div>
        <ModalActions>
          <Button variant="secondary" onClick={onClose} disabled={mutation.isPending}>
            Cancel
          </Button>
          <Button type="submit" loading={mutation.isPending}>
            Save changes
          </Button>
        </ModalActions>
      </form>
    </Modal>
  );
}
