import { z } from 'zod';
import { ROLES } from '../../config/roles';

/** Add employee (F07). The server checks it again; salary ≥ 0 matches the DB constraint (BR-16). */
export const employeeSchema = z.object({
  full_name: z.string().trim().min(1, 'Enter the full name.').max(150),
  email: z.string().trim().min(1, 'Enter the email address.').email('Enter a valid email address.'),
  role: z.enum(Object.values(ROLES)),
  department: z.string().min(1, 'Choose a department.'),
  manager: z.string(),
  job_title: z.string().trim().min(1, 'Enter the job title.').max(150),
  hire_date: z.string().min(1, 'Choose the hire date.'),
  base_salary: z.coerce.number({ error: 'Enter the monthly salary.' }).min(0, 'The salary cannot be negative.'),
});
