"""Demo reviews 2026-H2 (fictional, F11). Idempotent: a review that already exists for the employee
and period is left as it is (edits and acknowledgements made during a demo survive a re-seed).
Created through the services, so the seed follows the same rules as the API (BR-31)."""

from apps.employees.models import Employee

from . import services
from .models import Review, ReviewStatus

PERIOD = "2026-H2"

# (reviewed employee, reviewer, target status, ratings q/d/t/c, goals, strengths, improvements, comment)
REVIEWS = [
    (
        "employee@omnihr.demo", "manager@omnihr.demo", ReviewStatus.ACKNOWLEDGED, (4, 5, 4, 4),
        "Own the payroll UI end to end in 2027-H1.", "Ships reliable features on time.",
        "Write design notes before large changes.", "Thanks, agreed on the design notes.",
    ),
    (
        "brian@omnihr.demo", "manager@omnihr.demo", ReviewStatus.ACKNOWLEDGED, (5, 4, 4, 3),
        "Lead the API performance work.", "Deep backend knowledge; strong code reviews.",
        "Share progress earlier with the team.", "",
    ),
    (
        "amani@omnihr.demo", "manager2@omnihr.demo", ReviewStatus.SUBMITTED, (3, 4, 5, 4),
        "Reduce average ticket resolution time by 15%.", "Customers praise the tone and patience.",
        "Document recurring issues in the knowledge base.", "",
    ),
    (
        "lucy@omnihr.demo", "hr@omnihr.demo", ReviewStatus.DRAFT, (4, 4, None, None),
        "Automate the month-end reconciliation.", "Accurate and well organised.", "", "",
    ),
]  # fmt: skip


def seed_reviews(company) -> int:
    created = 0
    for email, reviewer_email, target, ratings, goals, strengths, improvements, comment in REVIEWS:
        employee = Employee.objects.select_related("user", "manager").filter(company=company, user__email=email).first()
        reviewer = Employee.objects.select_related("user").filter(company=company, user__email=reviewer_email).first()
        if employee is None or reviewer is None:
            continue
        if Review.objects.filter(company=company, employee=employee, period=PERIOD).exists():
            continue
        data = dict(
            period=PERIOD, goals=goals, strengths=strengths, improvements=improvements,
            **dict(zip(("quality", "delivery", "teamwork", "communication"), ratings, strict=True)),
        )  # fmt: skip
        review = services.create_review(actor=reviewer.user, employee=employee, data=data)
        created += 1
        if target in (ReviewStatus.SUBMITTED, ReviewStatus.ACKNOWLEDGED):
            review = services.submit(review, reviewer.user)
        if target == ReviewStatus.ACKNOWLEDGED:
            services.acknowledge(review, employee.user, comment)
    return created
