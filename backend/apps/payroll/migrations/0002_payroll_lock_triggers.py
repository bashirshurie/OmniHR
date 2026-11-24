"""BR-29 / D-06: the database itself refuses changes to approved payroll, whatever the path
(ORM, bulk QuerySet, raw SQL, psql). Errors start with "payroll_locked:"; the API's exception
handler maps them to 409 payroll_locked.

- payroll_payrollperiod: UPDATE or DELETE of a row whose stored status is 'approved'.
- payroll_payrollinput: INSERT into, UPDATE of, DELETE from, or moving a row out of (period_id
  change) an approved period. The period row is read FOR SHARE, so an input write waits for a
  concurrent approval (and vice versa) instead of reading a stale status.
- payroll_payrollinput: company_id must equal the period's and the employee's (BR-37) →
  "company_mismatch:".
"""

from django.db import migrations

FORWARD = r"""
CREATE OR REPLACE FUNCTION payroll_period_lock() RETURNS trigger AS $$
BEGIN
    IF OLD.status = 'approved' THEN
        RAISE EXCEPTION 'payroll_locked: payroll period % is approved and cannot be changed', OLD.id
            USING ERRCODE = 'P0001';
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER payroll_period_lock
    BEFORE UPDATE OR DELETE ON payroll_payrollperiod
    FOR EACH ROW EXECUTE FUNCTION payroll_period_lock();

CREATE OR REPLACE FUNCTION payroll_input_lock() RETURNS trigger AS $$
DECLARE
    period_status varchar;
    period_company bigint;
    employee_company bigint;
BEGIN
    IF TG_OP IN ('UPDATE', 'DELETE') THEN
        SELECT status INTO period_status FROM payroll_payrollperiod WHERE id = OLD.period_id FOR SHARE;
        IF period_status = 'approved' THEN
            RAISE EXCEPTION 'payroll_locked: payroll input % belongs to an approved period', OLD.id
                USING ERRCODE = 'P0001';
        END IF;
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;

    SELECT status, company_id INTO period_status, period_company
        FROM payroll_payrollperiod WHERE id = NEW.period_id FOR SHARE;
    IF period_status = 'approved' THEN
        RAISE EXCEPTION 'payroll_locked: payroll period % is approved and cannot be changed', NEW.period_id
            USING ERRCODE = 'P0001';
    END IF;
    SELECT company_id INTO employee_company FROM employees_employee WHERE id = NEW.employee_id;
    IF NEW.company_id IS DISTINCT FROM period_company OR NEW.company_id IS DISTINCT FROM employee_company THEN
        RAISE EXCEPTION 'company_mismatch: payroll input, period and employee must belong to one company'
            USING ERRCODE = 'P0001';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER payroll_input_lock
    BEFORE INSERT OR UPDATE OR DELETE ON payroll_payrollinput
    FOR EACH ROW EXECUTE FUNCTION payroll_input_lock();
"""

REVERSE = r"""
DROP TRIGGER IF EXISTS payroll_input_lock ON payroll_payrollinput;
DROP FUNCTION IF EXISTS payroll_input_lock();
DROP TRIGGER IF EXISTS payroll_period_lock ON payroll_payrollperiod;
DROP FUNCTION IF EXISTS payroll_period_lock();
"""


class Migration(migrations.Migration):
    dependencies = [
        ("payroll", "0001_initial"),
        ("employees", "__first__"),
    ]

    operations = [migrations.RunSQL(FORWARD, REVERSE)]
