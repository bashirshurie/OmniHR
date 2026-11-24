"""Idempotent demo data (fictional): two companies and their users. Safe to run repeatedly.

Passwords are set only when a user is created; an existing user keeps their password unless
`--reset-passwords` is passed (so re-seeding never silently undoes a password change).

OmniTeckno is the main demo company; Horizon Logistics exists to demonstrate tenant isolation
(BR-37)."""

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.models import Role, User
from apps.organization.models import Company
from apps.employees.models import Employee, EmployeeStatus
from apps.attendance.seed import seed_attendance
from apps.employees.seed import seed_employees
from apps.leave.seed import seed_leave, seed_leave_settings
from apps.offboarding.seed import seed_offboarding
from apps.performance.seed import seed_reviews
from apps.payroll.seed import seed_payroll
from apps.recruitment.seed import seed_recruitment

DEMO_PASSWORD = "Demo@12345"

DEMO_COMPANIES = {
    "omniteckno": "OmniTeckno",
    "horizon": "Horizon Logistics",
}

# (company slug, email, full name, role)
DEMO_USERS = [
    ("omniteckno", "hr@omnihr.demo", "Amina Warsame", Role.HR_ADMIN),
    ("omniteckno", "manager@omnihr.demo", "Daniel Otieno", Role.HIRING_MANAGER),
    ("omniteckno", "manager2@omnihr.demo", "Mercy Achieng", Role.HIRING_MANAGER),
    ("omniteckno", "employee@omnihr.demo", "Faith Njeri", Role.EMPLOYEE),
    ("omniteckno", "payroll@omnihr.demo", "Hassan Abdi", Role.PAYROLL_OFFICER),
    # S2: extra employees (D-12: every demo user is also an Employee)
    ("omniteckno", "brian@omnihr.demo", "Brian Kiprop", Role.EMPLOYEE),
    ("omniteckno", "zainab@omnihr.demo", "Zainab Hussein", Role.EMPLOYEE),
    ("omniteckno", "peter@omnihr.demo", "Peter Wekesa", Role.EMPLOYEE),
    ("omniteckno", "amani@omnihr.demo", "Amani Juma", Role.EMPLOYEE),
    ("omniteckno", "lucy@omnihr.demo", "Lucy Chebet", Role.EMPLOYEE),
    ("horizon", "hr@horizon.demo", "Grace Mutua", Role.HR_ADMIN),
    ("horizon", "employee@horizon.demo", "Juma Omondi", Role.EMPLOYEE),
]


class Command(BaseCommand):
    help = "Create the demo companies and users (password for new users: Demo@12345)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset-passwords",
            action="store_true",
            help="Also reset existing demo users' passwords to Demo@12345.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        reset_passwords = options["reset_passwords"]
        companies = {}
        for slug, name in DEMO_COMPANIES.items():
            companies[slug], _ = Company.objects.update_or_create(
                slug=slug, defaults={"name": name, "is_active": True}
            )

        rows = []
        users = {}
        # A user whose employee was offboarded stays inactive (BR-32): a re-seed never revives them.
        terminated = set(
            Employee.objects.filter(status=EmployeeStatus.TERMINATED).values_list("user__email", flat=True)
        )
        for slug, email, full_name, role in DEMO_USERS:
            user, created = User.objects.update_or_create(
                email=email,
                defaults={
                    "company": companies[slug],
                    "full_name": full_name,
                    "role": role,
                    "is_active": email not in terminated,
                    "must_change_password": False,
                },
            )
            users[email] = user
            if created or reset_passwords:
                user.set_password(DEMO_PASSWORD)
                user.save(update_fields=["password", "updated_at"])
                state, password = ("created" if created else "password reset"), DEMO_PASSWORD
            else:
                state, password = "exists", "(unchanged)"
            rows.append((companies[slug].name, role.label, email, password, state))

        summary = seed_recruitment(
            omniteckno=companies["omniteckno"],
            horizon=companies["horizon"],
            users={
                "hr": users["hr@omnihr.demo"],
                "manager": users["manager@omnihr.demo"],
                "manager2": users["manager2@omnihr.demo"],
                "horizon_hr": users["hr@horizon.demo"],
            },
        )
        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("Recruitment demo data (fictional):"))
        for company, counts in summary.items():
            self.stdout.write(
                f"{company:<18} departments={counts['departments']} jobs={counts['jobs']} "
                f"candidates={counts['candidates']} applications={counts['applications']} "
                f"(new: {counts['applications_created']}) new scores={counts['scores']} "
                f"interviews={counts['interviews']} offers={counts['offers']}"
            )

        # Leave types before employees: the hire hook grants their balances (D-33).
        settings_summary = {c.name: seed_leave_settings(c) for c in companies.values()}

        employee_summary = seed_employees(
            omniteckno=companies["omniteckno"],
            horizon=companies["horizon"],
            users={"hr": users["hr@omnihr.demo"], "horizon_hr": users["hr@horizon.demo"]},
        )
        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("Employees (fictional):"))
        for company, counts in employee_summary.items():
            self.stdout.write(f"{company:<18} employees={counts['employees']} (new: {counts['created']})")

        leave_summary = seed_leave(
            omniteckno=companies["omniteckno"],
            horizon=companies["horizon"],
            users={"hr": users["hr@omnihr.demo"]},
        )
        attendance_created = seed_attendance(companies["omniteckno"])
        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("Leave & attendance (fictional):"))
        for company, counts in settings_summary.items():
            self.stdout.write(
                f"{company:<18} new leave types={counts['leave_types']} new holidays={counts['holidays']}"
            )
        self.stdout.write(
            f"{'(all)':<18} backfilled balances={leave_summary['balances']} "
            f"new leave requests={leave_summary['requests']} new attendance records={attendance_created}"
        )

        # After attendance and leave: November's draft reads their overtime and unpaid days.
        payroll_summary = seed_payroll(
            omniteckno=companies["omniteckno"],
            horizon=companies["horizon"],
            users={
                "payroll": users["payroll@omnihr.demo"],
                "hr": users["hr@omnihr.demo"],
                "horizon_hr": users["hr@horizon.demo"],
            },
        )
        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("Payroll (fictional, simulated):"))
        for label, (period_status, created) in payroll_summary.items():
            self.stdout.write(f"{label:<20} status={period_status:<10} {'created' if created else 'exists'}")

        # After payroll: the former employee (left 30 Sep) must not be in October / November.
        reviews_created = seed_reviews(companies["omniteckno"])
        offboarding_summary = seed_offboarding(companies["omniteckno"], users["hr@omnihr.demo"])
        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("Reviews & offboarding (fictional):"))
        self.stdout.write(
            f"{'OmniTeckno':<18} new 2026-H2 reviews={reviews_created} "
            f"new in-progress offboarding={offboarding_summary['in_progress']} "
            f"new completed offboarding={offboarding_summary['completed']}"
        )

        employees = {
            e.user_id: e for e in Employee.objects.filter(user__in=users.values())
        }
        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("Demo users ready (fictional data):"))
        header = (
            f"{'Company':<18} {'Role':<16} {'Email':<24} {'Password':<12} "
            f"{'Employee':<9} {'Status':<11} User"
        )
        self.stdout.write(header)
        self.stdout.write("-" * len(header))
        for company, role_label, email, password, state in rows:
            employee = employees.get(users[email].pk)
            number = employee.employee_no if employee else "-"
            emp_status = employee.status if employee else "-"
            self.stdout.write(
                f"{company:<18} {role_label:<16} {email:<24} {password:<12} "
                f"{number:<9} {emp_status:<11} {state}"
            )
