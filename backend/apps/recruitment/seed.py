"""Demo recruitment data (fictional; emails use the reserved example.com domain).

Idempotent: records are looked up by natural keys and only created when missing, so re-running
the seed never overwrites progress made during a demo (statuses, edits)."""

from dataclasses import dataclass
from datetime import timedelta

from django.core.files.base import ContentFile
from django.utils import timezone

from apps.organization.models import Department

from .models import Application, ApplicationStatus, Candidate, Job, JobStatus
from .services import business_today

A = ApplicationStatus

CANDIDATE_NAMES = [
    "Achieng Odhiambo", "Baraka Mwangi", "Chebet Kiprono", "Dalmar Hirsi", "Esther Wanjiru",
    "Farah Nuur", "Gideon Kamau", "Halima Yusuf", "Ibrahim Said", "Joy Atieno",
    "Kevin Mutiso", "Leila Abdullahi", "Moses Kariuki", "Nasra Ali", "Otieno Ouma",
    "Purity Njoki", "Qasim Jama", "Rehema Mohamed", "Samuel Kiptoo", "Tabitha Akinyi",
]  # fmt: skip


@dataclass(frozen=True)
class JobSpec:
    key: str
    title: str
    department: str
    manager: str  # "manager" | "manager2" | "hr"
    status: str
    headcount: int
    salary: tuple[int, int]
    closes_in_days: int
    reject_reason: str = ""


OMNI_DEPARTMENTS = {"Engineering": "manager", "Operations": "manager2", "Finance": None}
OMNI_JOBS = [
    JobSpec("backend", "Backend Engineer (Django)", "Engineering", "manager", JobStatus.OPEN, 2, (1800, 2600), 30),
    JobSpec("support", "Customer Support Lead", "Operations", "manager2", JobStatus.OPEN, 1, (900, 1300), 21),
    JobSpec("frontend", "Frontend Engineer (React)", "Engineering", "manager", JobStatus.PENDING_APPROVAL, 1, (1600, 2300), 28),
    JobSpec("analyst", "Data Analyst", "Finance", "manager2", JobStatus.DRAFT, 1, (1200, 1700), 35),
    JobSpec("warehouse", "Warehouse Supervisor", "Operations", "manager2", JobStatus.CLOSED, 1, (800, 1100), -5),
    JobSpec("intern", "Marketing Intern", "Operations", "manager", JobStatus.REJECTED, 1, (300, 450), 20,
            "Budget for this role is not approved this quarter."),
]  # fmt: skip

# (candidate index, job key, status): 30 applications; candidates 10–13 applied to two jobs (BR-04).
OMNI_APPLICATIONS = (
    [(i, "backend", s) for i, s in zip(range(0, 14), [A.APPLIED] * 5 + [A.SCREENING] * 4 + [A.INTERVIEW] * 3 + [A.REJECTED] * 2)]
    + [(i, "support", s) for i, s in zip(range(10, 20), [A.APPLIED] * 4 + [A.SCREENING] * 3 + [A.INTERVIEW] * 2 + [A.REJECTED])]
    + [(i, "warehouse", s) for i, s in zip(range(14, 20), [A.REJECTED] * 5 + [A.WITHDRAWN])]
)  # fmt: skip

HORIZON_DEPARTMENTS = {"Fleet Operations": None}
HORIZON_JOBS = [
    JobSpec("coordinator", "Logistics Coordinator", "Fleet Operations", "hr", JobStatus.OPEN, 1, (700, 1000), 25),
]  # fmt: skip
# Candidate 0 also applies at Horizon: same email, a separate Candidate owned by Horizon (BR-37).
HORIZON_APPLICATIONS = [(0, "coordinator", A.APPLIED), (19, "coordinator", A.SCREENING)]


def dummy_pdf(text: str) -> bytes:
    """A tiny, valid one-page PDF (fictional CV placeholder)."""
    safe = text.replace("\\", "").replace("(", "").replace(")", "")
    stream = f"BT /F1 18 Tf 72 720 Td (Curriculum Vitae - {safe}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


def _email(name: str) -> str:
    return name.lower().replace(" ", ".") + "@example.com"


def _seed_company(company, users: dict, departments: dict, jobs: list, applications: list) -> dict:
    today = business_today()
    depts = {}
    for name, head_key in departments.items():
        depts[name], _ = Department.objects.get_or_create(
            company=company, name=name, defaults={"head": users.get(head_key)}
        )

    job_by_key = {}
    for spec in jobs:
        approved = spec.status in (JobStatus.OPEN, JobStatus.CLOSED)
        job_by_key[spec.key], _ = Job.objects.get_or_create(
            company=company,
            title=spec.title,
            defaults={
                "description": f"{spec.title} at {company.name}. Fictional demo job description.",
                "department": depts[spec.department],
                "hiring_manager": users[spec.manager],
                "headcount": spec.headcount,
                "salary_min": spec.salary[0],
                "salary_max": spec.salary[1],
                "status": spec.status,
                "closes_on": today + timedelta(days=spec.closes_in_days),
                "approved_at": timezone.now() if approved else None,
                "approved_by": users["hr"] if approved else None,
                "reject_reason": spec.reject_reason,
            },
        )

    created = 0
    candidates = set()
    for index, job_key, status in applications:
        name = CANDIDATE_NAMES[index]
        candidate, _ = Candidate.objects.get_or_create(
            company=company,
            email=_email(name),
            defaults={"full_name": name, "phone": f"+2547{index:08d}"},
        )
        candidates.add(candidate.pk)
        application, was_created = Application.objects.get_or_create(
            company=company,
            job=job_by_key[job_key],
            candidate=candidate,
            defaults={
                "status": status,
                "cover_letter": f"Dear hiring team, I would like to apply for {job_by_key[job_key].title}.",
                "rejected_reason": "Not enough relevant experience." if status == A.REJECTED else "",
            },
        )
        if was_created:
            application.cv_file.save("cv.pdf", ContentFile(dummy_pdf(name)), save=True)
            created += 1
    return {
        "departments": len(depts),
        "jobs": len(job_by_key),
        "candidates": len(candidates),
        "applications": len(applications),
        "applications_created": created,
    }


def seed_recruitment(*, omniteckno, horizon, users: dict) -> dict:
    """`users` maps keys (manager, manager2, hr, horizon_hr) to User objects."""
    omni_users = {"manager": users["manager"], "manager2": users["manager2"], "hr": users["hr"]}
    horizon_users = {"hr": users["horizon_hr"]}
    return {
        omniteckno.name: _seed_company(
            omniteckno, omni_users, OMNI_DEPARTMENTS, OMNI_JOBS, OMNI_APPLICATIONS
        ),
        horizon.name: _seed_company(
            horizon, horizon_users, HORIZON_DEPARTMENTS, HORIZON_JOBS, HORIZON_APPLICATIONS
        ),
    }
