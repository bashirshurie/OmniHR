# OmniHR — Data model (ERD)

Generated from the Django models in `backend/apps/*/models.py` (22 models) and the payroll trigger migration.
Diagrams show primary keys, foreign keys and the key business fields only. Every table also has `id`,
`created_at` and `updated_at`; historical links use `on_delete=PROTECT`. Statuses and transitions:
[SPEC.md](SPEC.md) §5 (state machines).

**Tenant scoping (BR-37).** Every model except `Company` carries a `company` FK and is scoped to the user's
company. For readability the diagrams below draw the `company` link only in the first block; read every other
entity as `Company ||--o{ <Entity>`. `User.company` is nullable only for a superuser (check constraint) and
`AuditLog.company` is nullable for entries not attributable to a company.

Notation: `||--o{` one-to-many, `||--o|` one-to-zero-or-one, `}o--o|` many-to-optional. `PK` primary key, `FK`
foreign key, `UK` unique.

## 1. Organisation & accounts

```mermaid
erDiagram
    Company ||--o{ User : "employs"
    Company ||--o{ Department : "has"
    Company ||--o{ AuditLog : "scopes (nullable)"
    User |o--o{ Department : "heads (optional)"
    User |o--o{ AuditLog : "actor (nullable)"

    Company {
        bigint id PK
        string name
        string slug UK
        bool is_active
    }
    User {
        bigint id PK
        bigint company_id FK "null only for superuser"
        string email UK "lower(email) unique, global"
        string full_name
        string role "HR_ADMIN | HIRING_MANAGER | EMPLOYEE | PAYROLL_OFFICER"
        bool is_active
        bool must_change_password
    }
    Department {
        bigint id PK
        bigint company_id FK
        string name "unique per company"
        bigint head_id FK "User, nullable"
    }
    AuditLog {
        bigint id PK
        bigint company_id FK "nullable"
        bigint actor_id FK "User, nullable"
        string action
        string entity
        string entity_id
        json changes "before/after of changed fields"
        inet ip
        datetime created_at
    }
```

## 2. Recruitment

```mermaid
erDiagram
    Department ||--o{ Job : "has"
    User ||--o{ Job : "hiring_manager"
    Job ||--o{ Application : "receives"
    Candidate ||--o{ Application : "submits"
    Application ||--o{ CandidateScore : "scored by"
    User ||--o{ CandidateScore : "scorer"
    Application ||--o{ Interview : "has"
    User ||--o{ Interview : "interviewer"
    Application ||--o| Offer : "1:1"

    Job {
        bigint id PK
        bigint department_id FK
        bigint hiring_manager_id FK "User"
        bigint approved_by_id FK "User, nullable"
        string title
        int headcount "check >= 1"
        decimal salary_min "per month, check <= salary_max"
        decimal salary_max
        string status "draft | pending_approval | open | closed | rejected"
        date closes_on "Africa/Nairobi"
    }
    Candidate {
        bigint id PK
        string full_name
        string email "unique per company, case-insensitive"
        string phone
    }
    Application {
        bigint id PK
        bigint job_id FK
        bigint candidate_id FK
        string status "applied | screening | interview | offered | hired | rejected | withdrawn"
        string source
        file cv_file "private, UUID name"
        text rejected_reason
    }
    CandidateScore {
        bigint id PK
        bigint application_id FK
        bigint scorer_id FK "User"
        int skills "1-5"
        int experience "1-5"
        int culture "1-5"
    }
    Interview {
        bigint id PK
        bigint application_id FK
        bigint interviewer_id FK "User"
        datetime scheduled_at
        int duration_min "1-480"
        string mode "onsite | video | phone"
        string status "scheduled | completed | cancelled | no_show"
        int rating "1-5, nullable"
    }
    Offer {
        bigint id PK
        bigint application_id FK "UK (1:1)"
        bigint approved_by_id FK "User, nullable"
        decimal salary "per month, >= 0"
        date start_date
        string status "draft | pending_approval | approved | sent | accepted | declined | expired"
        datetime expires_at "sent + 7 days"
    }
```

## 3. Employees & onboarding

```mermaid
erDiagram
    User ||--|| Employee : "1:1"
    Department ||--o{ Employee : "has"
    Employee |o--o{ Employee : "manager (nullable)"
    Offer |o--o| Employee : "hired from (nullable, 1:1)"
    Employee ||--o{ OnboardingTask : "has"
    User |o--o{ OnboardingTask : "completed_by"

    Employee {
        bigint id PK
        bigint user_id FK "UK (1:1)"
        bigint department_id FK
        bigint manager_id FK "Employee, nullable"
        bigint offer_id FK "Offer, UK, nullable"
        string employee_no "unique per company, immutable"
        string job_title
        date hire_date
        decimal base_salary "per month, >= 0"
        string status "onboarding | active | offboarding | terminated"
    }
    OnboardingTask {
        bigint id PK
        bigint employee_id FK
        bigint completed_by_id FK "User, nullable"
        string title
        string owner_role "HR_ADMIN | HIRING_MANAGER | EMPLOYEE"
        bool required
        date due_date
        datetime completed_at "null = open"
    }
```

## 4. Leave & attendance

```mermaid
erDiagram
    Employee ||--o{ LeaveBalance : "has"
    LeaveType ||--o{ LeaveBalance : "of type"
    LeaveBalance ||--o{ LeaveLedger : "entries"
    LeaveRequest |o--o{ LeaveLedger : "reference (nullable)"
    Employee ||--o{ LeaveRequest : "requests"
    LeaveType ||--o{ LeaveRequest : "of type"
    User |o--o{ LeaveRequest : "decided_by"
    Employee ||--o{ Attendance : "records"

    PublicHoliday {
        bigint id PK
        date date "unique per company"
        string name
    }
    LeaveType {
        bigint id PK
        string name "unique per company"
        decimal annual_days ">= 0"
        bool is_paid
        bool requires_balance
    }
    LeaveBalance {
        bigint id PK
        bigint employee_id FK
        bigint leave_type_id FK
        int year "unique (employee, type, year)"
        decimal entitled ">= 0"
        decimal used "used <= entitled - pending"
        decimal pending ">= 0"
    }
    LeaveLedger {
        bigint id PK
        bigint balance_id FK
        bigint request_id FK "nullable"
        bigint actor_id FK "User, nullable"
        string kind "grant | reserve | release | deduct | restore | adjust"
        decimal days ">= 0"
    }
    LeaveRequest {
        bigint id PK
        bigint employee_id FK
        bigint leave_type_id FK
        bigint decided_by_id FK "User, nullable"
        date start_date
        date end_date "check >= start_date"
        decimal days "working days, > 0"
        string status "pending | approved | rejected | cancelled"
    }
    Attendance {
        bigint id PK
        bigint employee_id FK
        bigint corrected_by_id FK "User, nullable"
        date date "unique (employee, date)"
        datetime clock_in
        datetime clock_out "null or > clock_in"
        decimal hours "0-16"
        string status "open | complete | incomplete | corrected"
    }
```

## 5. Payroll

```mermaid
erDiagram
    User ||--o{ PayrollPeriod : "prepared_by"
    User |o--o{ PayrollPeriod : "approved_by"
    PayrollPeriod ||--o{ PayrollInput : "contains"
    Employee ||--o{ PayrollInput : "paid in"

    PayrollPeriod {
        bigint id PK
        bigint prepared_by_id FK "User (Payroll Officer)"
        bigint approved_by_id FK "User (HR Admin), nullable"
        date month "first day of month, unique per company"
        string status "draft | in_review | approved (locked)"
        datetime submitted_at
        datetime approved_at
        text return_note
    }
    PayrollInput {
        bigint id PK
        bigint period_id FK
        bigint employee_id FK "unique (period, employee)"
        string employee_name "snapshot"
        string employee_no "snapshot"
        int working_days
        int days_worked
        decimal base
        decimal overtime_pay
        decimal unpaid_deduction
        decimal allowances ">= 0"
        decimal tax
        decimal other_deductions ">= 0"
        decimal gross
        decimal net ">= 0"
    }
```

## 6. Performance & offboarding

```mermaid
erDiagram
    Employee ||--o{ Review : "reviewed in"
    User ||--o{ Review : "reviewer"
    Employee ||--o| Offboarding : "1:1"
    User ||--o{ Offboarding : "initiated_by"
    User |o--o{ Offboarding : "completed_by"

    Review {
        bigint id PK
        bigint employee_id FK
        bigint reviewer_id FK "User"
        string period "YYYY-H1 | YYYY-H2, unique per (company, employee)"
        int quality "1-5, null while draft"
        int delivery "1-5"
        int teamwork "1-5"
        int communication "1-5"
        decimal overall "average, 2 dp"
        string status "draft | submitted | acknowledged"
    }
    Offboarding {
        bigint id PK
        bigint employee_id FK "UK (1:1)"
        bigint initiated_by_id FK "User"
        bigint completed_by_id FK "User, nullable"
        date last_day
        string reason
        json checklist "key, title, done, done_by, done_at"
        string status "initiated | completed | cancelled"
    }
```

The full hiring trail is traceable: `Candidate → Application → Offer → Employee`, and the employee's leave,
attendance, payroll inputs, reviews and offboarding hang off `Employee`.

## Constraints by app

Database constraint names are given where they exist, so they can be found in the migrations.

### organization / accounts / audit

| Model | Purpose | Important constraints | Statuses |
|---|---|---|---|
| Company | The tenant | `slug` unique | — |
| Department | Organisational unit | `department_company_name_uq` (company, name); in-use department cannot be deleted (409 `department_in_use`) | — |
| User | Login identity, one role | `user_email_lower_unique` (global, case-insensitive); `user_company_required_unless_superuser` (check) | — |
| AuditLog | Who did what, when, from where | Append-only (model and QuerySet refuse update / delete); index `audit_entity_idx` (entity, entity_id) | — |

### recruitment

| Model | Purpose | Important constraints | Statuses |
|---|---|---|---|
| Job | Requisition | Checks `job_salary_min_lte_max`, `job_headcount_gte_1`, `job_salary_min_gte_0`; index (company, status); editable only in `draft` (409 `job_not_editable`) | draft → pending_approval → open → closed; pending_approval → rejected → draft |
| Candidate | Applicant (no user account) | `candidate_company_email_lower_uq` (company, lower(email)) | — |
| Application | One candidate for one job, with its CV | `application_company_job_candidate_uq` (BR-04); index (job, status) | applied → screening → interview → offered → hired; any open stage → rejected / withdrawn |
| CandidateScore | 1–5 ratings by one scorer | `score_company_application_scorer_uq`; checks `score_skills_1_5`, `score_experience_1_5`, `score_culture_1_5` | — |
| Interview | Scheduled interview | Checks `interview_duration_1_480`, `interview_rating_1_5`; index `interview_interviewer_at_idx` (overlap check, BR-08) | scheduled → completed / no_show / cancelled |
| Offer | Offer letter | One per application (1:1); check `offer_salary_gte_0`; index (company, status) | draft → pending_approval → approved → sent → accepted / declined / expired |

### employees

| Model | Purpose | Important constraints | Statuses |
|---|---|---|---|
| Employee | Employment record | `employee_company_no_uq` (company, employee_no); check `employee_base_salary_gte_0`; `user` and `offer` 1:1; never deleted (no DELETE endpoint) | onboarding → active → offboarding → terminated; onboarding → offboarding; offboarding → active (offboarding cancelled) |
| OnboardingTask | Checklist item | Index (employee); done = `completed_at` set | — |

### leave / attendance

| Model | Purpose | Important constraints | Statuses |
|---|---|---|---|
| PublicHoliday | Non-working date | `holiday_company_date_uq`; cannot be deleted or moved while inside a pending / approved request (409 `in_use`) | — |
| LeaveType | Annual, Sick, Unpaid, … | `leavetype_company_name_uq`; check `leavetype_annual_days_gte_0`; in-use type cannot be deleted (409 `in_use`) | — |
| LeaveBalance | Entitlement per employee, type, year | `leavebalance_emp_type_year_uq`; **`leavebalance_non_negative`** (entitled, used, pending ≥ 0) and **`leavebalance_within_entitled`** (used ≤ entitled − pending) — the database half of BR-19 | — |
| LeaveLedger | Every balance movement | Check `leaveledger_days_gte_0`; index (balance) | — |
| LeaveRequest | Leave request | Checks `leaverequest_end_gte_start`, `leaverequest_days_gt_0`; index (employee, status) | pending → approved / rejected / cancelled; approved → cancelled (before start) |
| Attendance | One day's clock record | `attendance_employee_date_uq` (one per day); checks `attendance_out_after_in`, `attendance_hours_0_16` | open → complete / incomplete → corrected |

### payroll

| Model | Purpose | Important constraints | Statuses |
|---|---|---|---|
| PayrollPeriod | One month's payroll | `payroll_period_company_month_uq` (BR-26); check `payroll_period_month_first_day`; **trigger `payroll_period_lock`**: UPDATE or DELETE of an approved row raises `payroll_locked` | draft → in_review → approved 🔒; in_review → draft (return) |
| PayrollInput | One employee's figures in a period, with a name / number / department / title snapshot | `payroll_input_period_employee_uq`; checks `payroll_input_net_gte_0`, `payroll_input_manual_amounts_gte_0`; **trigger `payroll_input_lock`**: refuses INSERT into, UPDATE of, DELETE from, or moving a row out of an approved period (reads the period `FOR SHARE`), and refuses a company different from the period's or employee's (`company_mismatch`) | follows its period |

The triggers are created in `apps/payroll/migrations/0002_payroll_lock_triggers.py`. In addition, the models
and QuerySets refuse `save()`, `delete()`, `update()` and bulk `delete()` on approved rows, and the Django admin
shows payroll read-only (BR-29).

### performance / offboarding

| Model | Purpose | Important constraints | Statuses |
|---|---|---|---|
| Review | Half-year review | `review_company_employee_period_uq`; checks `review_quality_1_5`, `review_delivery_1_5`, `review_teamwork_1_5`, `review_communication_1_5` (null allowed while draft); index (status) | draft → submitted → acknowledged |
| Offboarding | Exit process with checklist | One per employee (1:1); index (status) | initiated → completed / cancelled; cancelled → initiated |
