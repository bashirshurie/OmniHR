import { describe, expect, it } from 'vitest';
import { NAV_ICONS } from '../components/ui/icons';
import { menuForRole, NAV_GROUPS } from './navigation';
import { ALL_ROLES, ROLES } from './roles';

const items = NAV_GROUPS.flatMap((group) => group.items);
const labelsFor = (role) => menuForRole(role).flatMap((group) => group.items.map((item) => item.label));

describe('navigation config', () => {
  it('every item has a label, a path, known roles and a known icon', () => {
    for (const item of items) {
      expect(item.label, JSON.stringify(item)).toEqual(expect.any(String));
      expect(item.to, item.label).toMatch(/^\//);
      expect(item.roles.length, item.label).toBeGreaterThan(0);
      expect(item.roles.every((role) => ALL_ROLES.includes(role)), item.label).toBe(true);
      expect(NAV_ICONS[item.icon], `${item.label}: icon "${item.icon}"`).toBeDefined();
    }
  });

  it('has no duplicate paths', () => {
    const paths = items.map((item) => item.to);
    expect(new Set(paths).size).toBe(paths.length);
  });

  it('HR Admin menu has Employees, Payroll and Reports', () => {
    expect(labelsFor(ROLES.HR_ADMIN)).toEqual(expect.arrayContaining(['Employees', 'Payroll periods', 'Reports']));
  });

  it('Employee menu is self-service: no Employees, Payroll or Reports', () => {
    const labels = labelsFor(ROLES.EMPLOYEE);
    for (const hidden of ['Employees', 'My team', 'Payroll periods', 'Reports', 'Audit log', 'Pipeline']) {
      expect(labels).not.toContain(hidden);
    }
    expect(labels).toEqual(expect.arrayContaining(['Dashboard', 'Leave', 'Payslips']));
  });

  it('a Hiring Manager sees Employees as "My team"; empty groups are dropped', () => {
    const menu = menuForRole(ROLES.HIRING_MANAGER);
    expect(labelsFor(ROLES.HIRING_MANAGER)).toContain('My team');
    expect(menu.every((group) => group.items.length > 0)).toBe(true);
    expect(menu.map((group) => group.label)).not.toContain('Payroll');
  });
});
