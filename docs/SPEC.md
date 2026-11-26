# OmniHR — Engineering Spec v1.0

Nov 23, 2026 · Bashir Abdinasir&#32;

Dukumentigan waa isha keliya ee runta ah ee OmniHR. Code-ku wuxuu raacayaa spec-ka; isbeddel kasta oo spec-ka ah wuxuu marka hore galayaa Decision Log-ka.

## 1. Scope, assumptions, constraints

OmniHR waa MVP multi-tenant ah (row-level, BR-37) oo daboolaya 12 feature (F01–F12) iyo 7-da tallaabo ee workflow-ga. Waa la deploy-gareynayaa ka hor **Sabti 28 Nov 2026, 16:00 EAT**.

**Gudaha scope-ka:** 4 roles, F01–F12, 6 screens (Careers, ATS, Interview board, Employee self-service, HR admin, Reports), REST `/api/v1/` + OpenAPI, PostgreSQL, Nginx + HTTPS, tests, docs.

**Assumptions (A-xx):**

- **A-01 Multi-tenant (row-level):** every business record belongs to one Company; users only see their own company's data. OmniTeckno is the main demo company; Horizon Logistics exists to demonstrate isolation. (D-14 — replaces the earlier single-tenant assumption.)
- **A-02 Waqtiga:** waxaa lagu kaydiyaa UTC. Taariikhaha ganacsiga (attendance, leave, payroll month) waxaa lagu xisaabiyaa **Africa/Nairobi (EAT)**.
- **A-03 Toddobaadka shaqada:** Sabti–Khamiis; Jimcuhu waa weekend-ka (setting `WORK_WEEK`, default `SAT,SUN,MON,TUE,WED,THU`), maalintii 8 saac (D-08). Fasaxyada rasmiga ah waxaa lagu kaydiyaa table `PublicHoliday`.
- **A-04 Lacagta:** USD, `Decimal(12,2)`. Payroll waa **simulated**: lacag lama bixinayo, bank-na laguma xirayo.
- **A-05 Email:** waa simulated (console/outbox log). Shaqaalaha cusub waxaa la siinayaa temporary password oo HR-ka hal mar loo muujinayo; login-ka koowaad waxaa lagu qasbayaa password beddel.
- **A-06 Candidates:** user account ma laha. Waxay ka codsadaan Careers (public). Candidate waxaa lagu aqoonsadaa email-kiisa (case-insensitive).

**Known limitations:**

*Payroll*
1. Income tax is a single flat rate (configurable via `PAYROLL_TAX_RATE`, default 5%); progressive tax brackets are not supported.
2. Tax withheld is not tracked through to remittance to the tax authority.
3. Overtime on rest days and public holidays uses the same 1.5× rate as weekday overtime.
4. Payslips and reports are saved as PDF through the browser's print dialog; there is no server-generated PDF download.

*HR workflow*
5. Performance reviews have no formal appeal or employee comment step.
6. When a company has a single HR Admin, that person's own leave cannot be approved by anyone else (a second HR Admin is needed).
7. Offers have no maker-checker step: the same HR Admin can prepare and approve an offer.
8. There is no self-service "forgot password" / OTP flow; HR issues a temporary password that must be changed at first login.
9. There are no in-app notifications; emails are simulated (written to the outbox/console, not sent).

*Deployment & operations*
10. Single server (1 vCPU / 1 GB DigitalOcean droplet); no high availability or load balancing.
11. Nightly database backups are stored on the same server; there is no off-site copy.
12. Demo accounts share a published password and the live demo data is not reset automatically.
13. Frontend tests cover helpers, guards and form validation only; there are no end-to-end browser tests (backend: full pytest suite with high coverage).

**Constraints:** React, Django REST Framework, PostgreSQL, Nginx, Linux VPS (waajib). Hal developer, 4 maalmood.

## 2. Requirements Traceability Matrix

Feature kasta wuxuu leeyahay model, API, roles, screen, sharciyo iyo tests. Feature waa "done" kaliya marka 6-da column oo dhan la xaqiijiyo.

| ID  | Requirement             | Models                                                            | API                                                                    | Roles                          | Screen                                     | Rules              | Tests            |
| --- | ----------------------- | ----------------------------------------------------------------- | ---------------------------------------------------------------------- | ------------------------------ | ------------------------------------------ | ------------------ | ---------------- |
| F01 | Job requisitions        | Job, Department                                                   | `jobs/` + submit/approve/reject/revise/close, `departments/` | HM abuura, HR ansixiya | ATS › Requisitions | BR-01–BR-03, BR-13, BR-38, BR-39 | T-01, T-02, T-03 |
| F02 | Career applications     | Candidate, Application                                            | `public/companies/{slug}/jobs/`, `public/companies/{slug}/jobs/{id}/`, `public/companies/{slug}/applications/`, `applications/` | Public, HR, HM                 | Careers, ATS › Pipeline                    | BR-04–BR-06, BR-37 | T-04, T-05, T-06 |
| F03 | Candidate scoring       | CandidateScore                                                    | `applications/{id}/scores/`                                            | HR, HM                         | ATS › Candidate                            | BR-07              | T-07             |
| F04 | Interview scheduling    | Interview                                                         | `interviews/` + complete/cancel; PATCH = reschedule (D-57)            | HR, HM                         | Interview board                            | BR-08              | T-08, T-09       |
| F05 | Offer letters           | Offer                                                             | `offers/` + submit/approve/send/accept/decline                         | HR (HM read)                   | ATS › Offers                               | BR-09–BR-12        | T-10, T-11, T-12 |
| F06 | Onboarding checklist    | OnboardingTask                                                    | `onboarding-tasks/` + complete, reopen (D-58)                          | HR, HM, Employee               | HR admin › Onboarding, Self-service        | BR-14, BR-15       | T-13, T-14       |
| F07 | Employee profiles       | Employee, User                                                    | `employees/`, `me/`                                                    | HR, HM (team), Employee (self) | HR admin › Employees, Self-service         | BR-16, BR-33       | T-15, T-16       |
| F08 | Leave requests          | LeaveType, LeaveBalance, LeaveLedger, LeaveRequest, PublicHoliday | `leave-*/` + approve/reject/cancel                                     | Employee, HM, HR               | Self-service › Leave, HR admin › Approvals | BR-17–BR-22        | T-17–T-21        |
| F09 | Attendance & timesheets | Attendance                                                        | `attendance/` + clock-in/out, `timesheets/`                            | Employee, HM, HR               | Self-service › Attendance, HR admin        | BR-23–BR-25        | T-22, T-23       |
| F10 | Payroll inputs          | PayrollPeriod, PayrollInput                                       | `payroll-periods/` + generate/submit/approve/return, `payroll-inputs/` | Payroll Officer, HR            | HR admin › Payroll, Self-service › Payslip | BR-26–BR-30        | T-24–T-28        |
| F11 | Performance reviews     | Review                                                            | `reviews/` + submit/acknowledge                                        | HM, HR, Employee               | HR admin › Reviews, Self-service           | BR-31              | T-29             |
| F12 | Offboarding             | Offboarding                                                       | `offboardings/` + complete                                             | HR, HM                         | HR admin › Offboarding                     | BR-32              | T-30, T-31       |
| X01 | Auth, RBAC, tenancy     | User, Company                                                     | `auth/*`, `me/` (returns `company`), `users/` (lookup, D-23)          | Dhammaan                       | Login                                      | BR-33, BR-34, BR-37 | T-32–T-35, T-39, T-40 |
| X02 | Reports                 | (aggregations)                                                    | `reports/*`                                                            | HR, HM, Payroll                | Reports                                    | BR-35              | T-36             |
| X03 | Audit trail             | AuditLog                                                          | `audit-logs/`                                                          | HR                             | HR admin › Audit                           | BR-36              | T-37             |

## 3. Business rules catalogue

Waxaa jira 39 sharci. 3-da assignment-ka ka yimid waa **BR-01, BR-19, BR-29**. Sharci kasta waxaa lagu adkeeyaa **server-ka** (service layer), frontend-kuna wuxuu kaliya muujinayaa error-ka.

| ID        | Sharciga                                                                                                                                                                                                                                                                             | Error code                               |
| --------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------- |
| **BR-01** | Job wuxuu Careers ka muuqdaa codsiyona qaataa kaliya marka `status = open` (HR Admin ayaa ansixiyey) **iyo** today (Africa/Nairobi) ≤ `closes_on` (open through the end of that day) | `job_not_open` |
| BR-02     | Kaliya HR Admin ayaa approve/reject garayn kara job; reject wuxuu u baahan yahay sabab                                                                                                                                                                                               | `forbidden`                              |
| BR-03     | headcount ≥ 1; salary_min ≤ salary_max; `closes_on` (date) ≥ today (Africa/Nairobi). Checked on create/edit and again at submit and approve | field errors |
| BR-04     | Candidate kasta hal mar ayuu job codsan karaa (unique job+candidate). Email jira → Candidate-ka hore ayaa dib loo isticmaalaa                                                                                                                                                        | `duplicate_application`                  |
| BR-05     | Codsi waxaa la aqbalaa kaliya inta job-ku open yahay iyo today (Africa/Nairobi) ≤ `closes_on` | `job_not_open` |
| BR-06     | CV: PDF kaliya (magic bytes la hubiyo), ≤ 5 MB, magac random ah, kaydin private ah                                                                                                                                                                                                   | `invalid_file`                           |
| BR-07     | Score 1–5 criterion kasta; hal score scorer kasta; kaliya marka application-ku screening/interview yahay                                                                                                                                                                             | `invalid_stage`                          |
| BR-08     | Interview: application screening/interview ah; waqti mustaqbal ah; interviewer-ku waqtigaas kama mashquulsana. Jadwalayntu application-ka waxay u gudbisaa `interview`. Complete / no_show kaliya marka now ≥ `scheduled_at` (D-26); cancel goor kasta. | `interviewer_conflict`, `interview_not_started`, `interview_not_editable` (D-57) (409) |
| BR-09     | Offer: application `interview` ah oo leh ≥ 1 interview completed; hal offer active ah; mushaharku wuxuu ku jiraa range-ka job-ka                                                                                                                                                     | `offer_not_allowed`                      |
| BR-10     | Offer waa inuu HR approve helaa ka hor send; `expires_at` = send + 7 maalmood; accept kadib expiry → `expired`                                                                                                                                                                       | `offer_expired`                          |
| BR-11     | Accept waa **idempotent**: accept labaad wuxuu soo celinayaa natiijadii hore, duplicate ma abuuro. Accept on declined/expired → 409                                                                                                                                                  | `invalid_transition`                     |
| BR-12     | Offer declined → application `rejected` (reason: offer_declined); job-ku open ayuu ahaanayaa                                                                                                                                                                                         | —                                        |
| BR-13     | Marka hired = headcount, job-ka si toos ah ayaa loo xiraa (`closed`)                                                                                                                                                                                                                 | —                                        |
| BR-14     | Offer accepted → hal transaction: User (EMPLOYEE, temp password, must_change_password), Employee (`onboarding`, employee_no `OMN-0001`), onboarding tasks (template), leave balances (prorated). Email User ahaan u jira oo Employee leh → 409, wax walbana waa la rollback-gareeyaa | `email_in_use`                           |
| BR-15     | Marka dhammaan required onboarding tasks la dhammeeyo, Employee-ku wuxuu si toos ah u noqdaa `active`                                                                                                                                                                                | —                                        |
| BR-16     | employee_no waa unique, lama beddeli karo                                                                                                                                                                                                                                            | field error                              |
| BR-17     | Maalmaha fasaxa = maalmaha shaqada start→end (inclusive), aan ku jirin weekends iyo PublicHoliday. PublicHoliday ku dhex jira request pending/approved ah lama tirtiri karo, taariikhdiisana lama beddeli karo (D-35)                                                                | `in_use` (409)                           |
| BR-18     | end ≥ start; ≥ 1 maalin shaqo; start ≥ maanta (HR backdate kara); kuma dhici karo request kale oo pending/approved ah; shaqaaluhu waa inuu yahay `onboarding`, `active` ama `offboarding`; offboarding: end_date ≤ last_day (else 400 on `end_date`, D-53); request-ku wuxuu dhaafi karaa 31 Dec, laakiin kama gudbi karo sannadka xiga (start → 400 on `start_date`, end → 400 on `end_date`, D-54) | `leave_overlap`, `employee_not_eligible` (409) |
| **BR-19** | Available = entitled − used − pending. Submit-ka iyo approve-ka (row lock) labadaba waa la hubiyaa; balance-ku **marna kama yaraan karo 0** (DB check). Sannad kasta balance-kiisa ayaa la hubiyaa: maalmaha request-ka waxaa loo qaybiyaa sannad-sannad (D-54). Balance maqan (sannadkan ama kan xiga, shaqaale u qalma) waxaa si toos ah loo abuuraa (lazy grant, D-54) | `insufficient_balance`                   |
| BR-20     | Approver = manager-ka shaqaalaha ama HR; qofna ma ansixin karo request-kiisa                                                                                                                                                                                                         | `forbidden`                              |
| BR-21     | Approved leave waa la cancel-gareyn karaa ka hor start; maalmaha waa la soo celiyaa                                                                                                                                                                                                  | `invalid_transition`                     |
| BR-22     | Isbeddel kasta oo balance ah wuxuu qorayaa LeaveLedger entry (grant, deduct, restore, adjust) iyo reference. LeaveType leh balances ama requests lama tirtiri karo, `requires_balance`-kiisana lama beddeli karo (D-35)                                                              | `in_use` (409)                           |
| BR-23     | Hal attendance record maalintii (EAT). Clock-in hal mar; clock-out wuxuu u baahan yahay clock-in furan oo maanta ah, hal mar, waana inuu ka dambeeyaa; shaqaaluhu waa inuu yahay `onboarding`, `active` ama `offboarding` (offboarding: only up to last_day, D-53) | `already_clocked_in`, `not_clocked_in`, `already_clocked_out`, `employee_not_eligible` (409) |
| BR-24     | Clock-out la'aan → `incomplete`. Sixitaanka waxaa sameeya HR oo sabab qora (audited)                                                                                                                                                                                                 | —                                        |
| BR-25     | Clock-in laguma samayn karo maalin approved leave ah                                                                                                                                                                                                                                 | `on_leave`                               |
| BR-26     | Hal PayrollPeriod bishii. Generate wuxuu abuuraa input employee kasta oo bishaas shaqeeyey (prorated)                                                                                                                                                                                | `period_exists`                          |
| BR-27     | Lacagaha waxaa lagu xisaabiyaa formula-da Qaybta 6, Decimal, ROUND_HALF_UP                                                                                                                                                                                                           | —                                        |
| BR-28     | Inputs waa la edit-gareyn karaa kaliya `draft`. Submit → `in_review` (read-only); HR approve ama return → `draft` (comment leh)                                                                                                                                                      | `invalid_transition`                     |
| **BR-29** | Period `approved` ah: update/delete lama oggola **jid kasta** (API, admin, bulk QuerySet, iyo PostgreSQL trigger)                                                                                                                                                                    | `payroll_locked` (409)                   |
| BR-30     | Separation of duties: qofka diyaariyey (Payroll Officer) ma ansixin karo; HR Admin ayaa ansixiya                                                                                                                                                                                     | `forbidden`                              |
| BR-31     | Hal review shaqaale kasta period kasta; ratings 1–5; submitted waa read-only; shaqaaluhu wuxuu acknowledge gareeyaa kadib submit                                                                                                                                                     | `invalid_transition`                     |
| BR-32     | Offboarding: initiate → employee `offboarding`. Complete (on/after last_day) → `terminated`, user is_active=False, refresh tokens blacklist. Records waa la hayaa (delete ma jiro); payroll mustaqbalka waa laga saaraa                                                              | `invalid_transition`                     |
| BR-33     | Object aan scope-kaaga ku jirin → **404**. Action aan role-kaaga u oggolayn → **403**. *Tests: manager vs manager2 tests **ownership** isolation (same company); Horizon vs OmniTeckno tests **tenant** isolation (BR-37).* | `not_found` / `forbidden`                |
| BR-34     | Login throttle (5/min IP kasta); refresh rotation + blacklist; logout refresh-ka wuu dilaa; must_change_password wuxuu xiraa endpoints kale                                                                                                                                          | `throttled` / `password_change_required` |
| BR-35     | Reports waxay si toos ah uga xisaabiyaan DB-ga (live), cache ma leh                                                                                                                                                                                                                  | —                                        |
| BR-36     | AuditLog wuxuu qoraa: actor, action, entity, before/after (fields beddelmay), IP, waqti. **Marna ma qoro:** passwords, tokens, CV file content                                                                                                                                       | —                                        |
| **BR-37** | Every query is scoped to the user's company; another company's record → **404**; FK ids from another company → **400** (field error); `company` is never taken from the request body | `not_found` |
| BR-38     | Job waxaa la edit/delete gareyn karaa kaliya marka `draft` (owner HM). Rejected job → HM `revise` → `draft` | `job_not_editable` (409) |
| BR-39     | Department ay records kale (jobs, employees) isticmaalaan lama tirtiri karo | `department_in_use` (409) |

## 4. Acceptance criteria

Feature kasta wuxuu leeyahay hal guul iyo ugu yaraan hal fashil oo la muujin karo. Labaduba waa inay ka shaqeeyaan URL-ka live-ka ah. Sidoo kale, liis kasta wuxuu leeyahay search, filter, pagination iyo empty state.

| ID  | Guul (waa inay dhacdaa)                                                                                                   | Fashil (waa in la diidaa, error cad)                                                                                                   |
| --- | ------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| F01 | HM wuxuu abuuraa job → submit → HR approve → status `open`, Careers ka muuqda; badge iyo counts-ku waa is-beddelaan       | Job `draft`/`pending` ah Careers kama muuqdo; HM approve ma samayn karo (403); salary_min > salary_max → field error                   |
| F02 | Candidate ayaa CV PDF ah ku codsada → confirmation; HR/HM wuxuu ku arkaa pipeline-ka `applied`                            | Codsi labaad isla email → `duplicate_application`; .exe/.docx ama > 5 MB → `invalid_file`; job closed → `job_not_open`                 |
| F03 | HM wuxuu score siiyaa (1–5 × 3) → celceliska candidate-ka ayaa la cusbooneysiiyaa                                         | Score 6 → field error; score labaad isla scorer → update (duplicate ma jiro)                                                           |
| F04 | Interview waa la jadwaleeyaa → application `interview`; board-ka ayuu ka muuqdaa; complete + feedback                     | Waqti hore → field error; interviewer isla waqtiga mashquul ah → `interviewer_conflict`                                                |
| F05 | Offer draft → approve → send → accept → application `hired`, employee la abuuray                                          | Offer aan interview completed lahayn → `offer_not_allowed`; accept labaad → isla natiijo, duplicate ma jiro; expired → `offer_expired` |
| F06 | Employee cusub wuxuu leeyahay 6 task; marka la dhammeeyo dhammaan → `active`                                              | Employee ma dhammayn karo task HR-ka loo xilsaaray (403)                                                                               |
| F07 | HR wuxuu raadin karaa/filter gareyn karaa employees; shaqaaluhu wuxuu arkaa profile-kiisa, contact-kana wuu beddeli karaa | Employee A wuxuu codsadaa profile-ka B → 404; employee ma beddeli karo salary-giisa                                                    |
| F08 | Request 3 maalmood → pending (balance reserved) → approve → balance −3, ledger entry                                      | Request ka badan available → `insufficient_balance`; isku dhac → `leave_overlap`; approve naftiisa → 403                               |
| F09 | Clock-in → clock-out → hours la xisaabiyey; timesheet-ka bisha ayaa muujiya                                               | Clock-in labaad → `already_clocked_in`; clock-in maalin fasax ah → `on_leave`                                                          |
| F10 | Generate → inputs → edit draft → submit → HR approve → 🔒 locked; payslip-ka shaqaalaha ayaa muuqda                       | Edit kadib approve → 409 `payroll_locked`; Payroll Officer approve → 403; employee payslip qof kale → 404                              |
| F11 | HM wuxuu abuuraa review → submit → shaqaaluhu acknowledge                                                                 | Review labaad isla period → field error; edit kadib submit → `invalid_transition`                                                      |
| F12 | Initiate → checklist → complete → `terminated`; user-ku login ma samayn karo; records waa jiraan                          | Complete ka hor last_day → `invalid_transition`; employee terminated payroll-ka cusub kuma jiro                                        |
| X01 | Login role kasta → menu ku habboon; refresh browser → isla session iyo isla xog                                           | 6 login khaldan/daqiiqo → `throttled`; refresh token kadib logout → 401                                                                |
| X02 | Job cusub ama leave approved → report-ku isla markiiba wuu is-beddelaa                                                    | Employee reports ma arko (403)                                                                                                         |

## 5. Data model

Waxaa jira 22 table oo ganacsi ah (19-kii hore iyo LeaveLedger, PublicHoliday iyo Company). Table kasta wuxuu leeyahay `id`, `created_at`, `updated_at`; kuwa ownership-ka lehna waxay leeyihiin `created_by`. Delete-ku waa `PROTECT` meel kasta oo taariikh ah. ERD diagram-ka waxaa laga soo saarayaa models-ka (`graph_models`), sidaas darteed had iyo jeer wuu u dhigmaa code-ka.

**Multi-tenancy (BR-37, D-14):** every business table carries a `company` FK (`TenantModel`: indexed, `PROTECT`), set by the server from the user and never from the request body. Uniqueness that is per organisation includes `company` (e.g. `unique(company, employee_no)`); uniques on a tenant-owned parent FK (e.g. `unique(job, candidate)`) are per company already. Exceptions: `User.email` stays **globally** unique (simpler login); `AuditLog.company` is nullable (entries not attributable to a company, e.g. a failed login for an unknown email).

### Entities iyo xiriirrada

| Entity         | Fields muhiim ah                                                                                                                            | FK / xiriir                                                             | Constraints, indexes                                                         |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------- | ---------------------------------------------------------------------------- |
| Company        | name, slug, is_active                                                                                                                       | —                                                                       | slug unique                                                                  |
| User           | email, full_name, role, is_active, must_change_password                                                                                     | company → Company (required unless superuser)                           | email unique (lower) — global; check company not null unless superuser       |
| Department     | name                                                                                                                                        | head → User                                                             | unique(company, name)                                                        |
| Job            | title, description, headcount, salary_min/max (per month), status, closes_on (date, EAT), approved_at, reject_reason                                                | department → Department; hiring_manager, approved_by → User             | check min ≤ max; check headcount ≥ 1; idx(status)                            |
| Candidate      | full_name, email, phone                                                                                                                     | —                                                                       | unique(company, lower(email)) — each company owns its candidates             |
| Application    | status, cover_letter, source, rejected_reason, cv_file (the CV sent with this application; private, UUID name) | job → Job; candidate → Candidate | unique(company, job, candidate); idx(job, status) |
| CandidateScore | skills, experience, culture (1–5), comment                                                                                                  | application → Application; scorer → User                                | unique(application, scorer); check 1–5                                       |
| Interview      | scheduled_at, duration_min, mode, location, status, feedback, rating                                                                        | application → Application; interviewer → User                           | idx(interviewer, scheduled_at)                                               |
| Offer          | salary (per month), start_date, status, sent_at, expires_at, responded_at                                                                               | application 1:1; approved_by → User                                     | unique(application)                                                          |
| Employee       | employee_no, job_title, hire_date, base_salary (per month), status, phone, address                                                                      | user 1:1; department → Department; manager → Employee; offer 1:1 (null) | unique(company, employee_no); idx(status)                                    |
| OnboardingTask | title, owner_role, required, due_date, completed_at                                                                                         | employee → Employee; completed_by → User                                | idx(employee)                                                                |
| PublicHoliday  | date, name                                                                                                                                  | —                                                                       | unique(company, date)                                                        |
| LeaveType      | name, annual_days, is_paid, requires_balance                                                                                                | —                                                                       | unique(company, name)                                                        |
| LeaveBalance   | year, entitled, used, pending                                                                                                               | employee → Employee; leave_type → LeaveType                             | unique(employee, type, year); **check used + pending ≤ entitled**; check ≥ 0 |
| LeaveLedger    | kind (grant, reserve, release, deduct, restore, adjust), days, note                                                                         | balance → LeaveBalance; request → LeaveRequest (null); actor → User     | idx(balance)                                                                 |
| LeaveRequest   | start_date, end_date, days, reason, status, decision_note                                                                                   | employee → Employee; leave_type → LeaveType; decided_by → User          | check end ≥ start; idx(employee, status)                                     |
| Attendance     | date, clock_in, clock_out, hours, status, correction_reason                                                                                 | employee → Employee; corrected_by → User                                | unique(employee, date)                                                       |
| PayrollPeriod  | month (YYYY-MM-01), status, submitted_at, approved_at, return_note                                                                          | prepared_by, approved_by → User                                         | unique(company, month)                                                       |
| PayrollInput   | working_days, days_worked, base, overtime_hours, overtime_pay, allowances, unpaid_days, unpaid_deduction, tax, other_deductions, gross, net, note; snapshot (D-42): employee_name, employee_no, department_name, job_title | period → PayrollPeriod; employee → Employee (same company as the period, D-44) | unique(period, employee); check net ≥ 0                                      |
| Review         | period (`YYYY-H1`/`YYYY-H2`), quality, delivery, teamwork, communication (1–5, null while draft), overall (average, 2 dp), goals, strengths, improvements, employee_comment, status, submitted_at, acknowledged_at (D-49) | employee → Employee; reviewer → User                                    | unique(company, employee, period); check ratings 1–5                         |
| Offboarding    | last_day, reason, notes, checklist (JSON: key, title, done, done_by, done_at), status, completed_at (D-48)                                  | employee 1:1; initiated_by, completed_by → User                         | unique(employee)                                                             |
| AuditLog       | action, entity, entity_id, changes (JSON), ip, created_at                                                                                   | actor → User (null); company → Company (null)                           | append-only; idx(entity, entity_id)                                          |

**Sida records-ka la isugu xiro (joins):** Candidate → Application → Offer → Employee → (LeaveRequest, Attendance, PayrollInput, Review, Offboarding). Employee-ga wuxuu xusuustaa `offer`-kii laga abuuray, sidaas darteed sooyaalka hiring-ka waa la raadraaci karaa.

### State machines

| Entity        | Transitions                                                                            | Cidda                                            |
| ------------- | -------------------------------------------------------------------------------------- | ------------------------------------------------ |
| Job           | draft → pending_approval → open → closed · pending_approval → rejected → draft         | HM submit/revise; HR approve/reject/close               |
| Application   | applied → screening → interview → offered → hired · (mid kasta) → rejected / withdrawn | HR, HM                                           |
| Interview     | scheduled → completed / no_show (only once now ≥ scheduled_at, D-26) · scheduled → cancelled (any time) · edit / reschedule / delete only while scheduled (D-57) | HR, interviewer                                  |
| Offer         | draft → pending_approval → approved → sent → accepted / declined / expired             | HR; accept/decline = HR oo candidate-ka matalaya |
| Employee      | onboarding → active → offboarding → terminated · onboarding → offboarding · offboarding → active (offboarding cancelled, D-48) | System (BR-15), HR, HM (initiate)                |
| LeaveRequest  | pending → approved / rejected / cancelled · approved → cancelled (ka hor start)        | Employee, manager, HR                            |
| Attendance    | open → complete / incomplete → corrected                                               | Employee, system, HR                             |
| PayrollPeriod | draft → in_review → approved 🔒 · in_review → draft (return)                           | Payroll Officer, HR                              |
| Review        | draft → submitted → acknowledged                                                       | HM/HR, Employee                                  |
| Offboarding   | initiated → completed / cancelled · cancelled → initiated (re-initiate, D-48)          | HR, HM (initiate)                                |

**Offer acceptance contract (S1 → S2):** `accept_offer(offer_id, actor) -> AcceptResult(offer, application, employee=None)` locks the offer row (`select_for_update`) inside `transaction.atomic` and is idempotent: an already accepted offer returns the previous result and creates nothing (200); declined / expired / not-sent → `invalid_transition` (409); past `expires_at` → the offer is set to `expired` (committed, application → `rejected`, reason `offer_expired`, D-21) and `offer_expired` (409) is raised. Otherwise offer → `accepted`, application → `hired`, `close_job_if_filled(job)` (BR-13), then `on_offer_accepted(offer, actor)` runs in the **same** transaction. In S1 that hook only writes an audit entry; S2 creates User + Employee + onboarding tasks + leave balances there (BR-14), and any exception it raises rolls back the whole acceptance.

Transition kasta wuxuu maraa `transition(obj, to, actor)` oo hubiya map-ka kor ku xusan, ku dhex jira `transaction.atomic`, kuna qora AuditLog. Status-ka si toos ah (PATCH) looma beddeli karo.

## 6. Formulas

Xisaab kasta waa function saafi ah (pure function) oo ku jira `calculations.py`, waxaana lagu tijaabiyaa tusaalaha hoose. Lacagta waxaa la round-gareeyaa heer component (2 decimals, ROUND_HALF_UP), kadibna waa la isku daraa.

### Leave

- **Maalmaha fasaxa (BR-17):** tirada taariikhaha `d` ee \[start, end\] ee maalin shaqo ah (`WORK_WEEK`) oo aan ku jirin `PublicHoliday`.
- **Available (BR-19):** `entitled − used − pending`. Submit: pending += days (ledger `reserve`). Approve: pending −= days, used += days (`release` + `deduct`). Reject/cancel pending: pending −= days (`release`). Cancel approved: used −= days (`restore`). Request ka gudba 31 Dec: `days` waxaa loo qaybiyaa sannad kasta (`working_days_by_year`), tallaabo kastana waxay ku dhacdaa balance-ka sannadkaas, ledger entry gooni ah sannad kasta (D-54).
- **Entitlement-ka shaqaale cusub:** `annual_days × bilaha haray (bisha shaqada lagu bilaabay ayaa ku jirta) ÷ 12`, loo round-gareeyo 0.5 ugu dhow. Seed: Annual 21, Sick 10 (paid), Unpaid (balance ma laha).

### Attendance

- **Hours:** `clock_out − clock_in` saacado ahaan, 2 decimals, ugu badnaan 16.
- **Overtime maalintii:** `max(0, hours − 8)`, kaliya maalmaha `complete` ah.

### Payroll (bishii, shaqaale kasta)

**Salary amounts are per month (D-24):** `Employee.base_salary`, `Offer.salary` and `Job.salary_min/max` are all **monthly** gross amounts; on hire `base_salary = offer.salary` with no conversion.

| Qayb             | Formula                                                                                       |
| ---------------- | --------------------------------------------------------------------------------------------- |
| working_days     | Maalmaha shaqada ee bisha (WORK_WEEK, PublicHoliday laga reebay)                              |
| days_worked      | Maalmaha shaqada ee u dhexeeya max(hire_date, 1-da bisha) iyo min(last_day, dhammaadka bisha) |
| prorated_base    | base_salary × days_worked ÷ working_days                                                      |
| daily_rate       | base_salary ÷ working_days                                                                    |
| hourly_rate      | daily_rate ÷ 8                                                                                |
| overtime_pay     | overtime_hours × hourly_rate × 1.5                                                            |
| unpaid_deduction | unpaid_days (approved, leave type aan paid ahayn) × daily_rate                                |
| gross            | prorated_base − unpaid_deduction + overtime_pay + allowances                                  |
| tax (simulated)  | gross × `PAYROLL_TAX_RATE` (default 5%)                                                       |
| net              | gross − tax − other_deductions; waa inuu ≥ 0 yahay                                            |

**Tusaale la tijaabin karo (T-24):** Nov 2026, 26 maalmood shaqo (Sabti–Khamiis, D-08), fasax rasmi ah ma jiro. base 1,200.00; bisha oo dhan ayuu shaqeeyey; overtime 6 saac; unpaid 2 maalmood; allowances 100.00; other 0.

- daily_rate = 1,200.00 ÷ 26 = 46.153846 · hourly_rate = 5.769231
- overtime_pay = 6 × 5.769231 × 1.5 = **51.92**
- unpaid_deduction = 2 × 46.153846 = **92.31**
- gross = 1,200.00 − 92.31 + 51.92 + 100.00 = **1,259.61**
- tax = 5% × 1,259.61 = **62.98**
- net = 1,259.61 − 62.98 − 0 = **1,196.63**

## 7. RBAC iyo security

Permissions-ka waxaa lagu adkeeyaa saddex lakab: **tenant** (`TenantScopedViewSetMixin`: `company = user.company` marka hore, BR-37), **role** (DRF permission class, action kasta) iyo **object scope** (`get_queryset` ayaa xaddida waxa la arki karo). "Own" = records-ka qofka; "Team" = shaqaalaha uu manager u yahay; "Own jobs" = job-yada uu hiring_manager u yahay.

| Resource                                            | HR Admin                              | Hiring Manager                          | Employee                                   | Payroll Officer              |
| --------------------------------------------------- | ------------------------------------- | --------------------------------------- | ------------------------------------------ | ---------------------------- |
| Jobs                                                | Dhammaan + approve/reject/close       | Own jobs: create, edit (draft), submit  | —                                          | —                            |
| Applications, scores                                | Dhammaan                              | Own jobs                                | —                                          | —                            |
| Interviews                                          | Dhammaan                              | Own jobs + kuwa uu interviewer ka yahay | —                                          | —                            |
| Offers                                              | Create, approve, send, accept/decline | Own jobs (read)                         | —                                          | —                            |
| Employees                                           | Dhammaan (CRUD)                       | Team (read)                             | Own (read; phone/address edit)             | Read (payroll fields)        |
| Onboarding tasks                                    | Dhammaan                              | Team                                    | Own (complete tasks `owner_role=EMPLOYEE`) | —                            |
| Leave                                               | Dhammaan + approve                    | Team approve/reject                     | Own create/cancel                          | Read                         |
| Attendance                                          | Dhammaan + correct                    | Team (read)                             | Own clock-in/out                           | Read                         |
| Payroll                                             | Approve / return                      | Own payslip (approved kaliya, D-45)     | Own payslip (approved kaliya)              | Generate, edit draft, submit |
| Reviews                                             | Dhammaan                              | Team create/submit                      | Own read + acknowledge                     | —                            |
| Offboarding (D-48)                                  | Dhammaan + complete/cancel            | Team initiate + handover/equipment items | Own (read)                                | Read                         |
| Reports (D-47)                                      | Dhammaan                              | Summary, Recruitment (own jobs), Headcount/Leave/Attendance (team) | —                               | Summary, Payroll             |
| Audit log                                           | Read                                  | —                                       | —                                          | —                            |
| Admin/settings (departments, leave types, holidays) | CRUD                                  | Read                                    | Read                                       | Read                         |

### Security checklist

- [ ] Passwords: Argon2 (`argon2-cffi`) + Django password validators
- [ ] JWT: access 15 daqiiqo (memory); refresh 1 maalin, httpOnly + Secure + SameSite=Strict cookie, path `/api/v1/auth/`; rotation + blacklist
- [ ] CSRF: refresh/logout (cookie-based) waxay u baahan yihiin `X-CSRFToken` (double-submit); API-ga kale waa Bearer
- [ ] Login throttle 5/daqiiqo IP kasta; public applications throttle 10/saac IP kasta
- [ ] Object-level isolation: 404 meel kasta (BR-33); tests role kasta
- [ ] Tenant isolation (BR-37): every non-public API view uses `TenantScopedViewSetMixin` (guard test); client FK ids go through `TenantPrimaryKeyRelatedField`; Horizon vs OmniTeckno tests
- [ ] Input: serializers + model constraints; ORM kaliya (raw SQL ma jiro, trigger-ka mooyee); React wuxuu escape-gareeyaa output-ka (`dangerouslySetInnerHTML` ma jiro)
- [ ] Uploads: PDF magic bytes, ≤ 5 MB, UUID filename, `MEDIA_ROOT` private, download-ku wuxuu maraa view auth leh (`X-Accel-Redirect`)
- [ ] Production: `DEBUG=False`, `ALLOWED_HOSTS`, `SECURE_*` (HSTS, SSL redirect, secure cookies), `X-Frame-Options`, `Referrer-Policy`, CSP aasaasi ah (Nginx)
- [ ] CORS: production waa same-origin (CORS waa xiran yahay); dev kaliya `localhost:5173`
- [ ] Secrets: `.env` (git-ka kuma jiro), `.env.example` ayaa la soo gudbinayaa
- [ ] PostgreSQL: `localhost` kaliya, user gaar ah oo aan superuser ahayn
- [ ] Server: UFW 22/80/443, SSH key kaliya (password login waa xiran yahay)
- [ ] Audit trail (BR-36); data-du waa fictional oo dhan

## 8. API conventions iyo error standard

API contract-ka buuxa waa OpenAPI-ga laga soo saaro code-ka (`/api/v1/schema/`, Swagger `/api/v1/docs/`), sidaas darteed marna kama duwanaado code-ka. Endpoint-yada liiska waxay ku jiraan RTM-ka (Qaybta 2).

- **Base:** `/api/v1/`, JSON, `snake_case`, taariikhaha ISO 8601.
- **Liisaska:** `?page=1&page_size=20` (max 100), `?search=`, filters (`?status=open&department=3`), `?ordering=-created_at`. Response: `{count, next, previous, results}`.
- **Status transitions:** `POST /{resource}/{id}/{action}/` (tusaale `jobs/12/approve/`). PATCH status ma beddeli karo.
- **Status codes:** 200/201 guul · 400 validation · 401 auth la'aan · 403 role · 404 ma jiro / scope-ka kuma jiro / company kale (BR-37) · 400 also `negative_net` (payroll recalculate, D-44) · 409 business rule (transition, lock `payroll_locked`, duplicate `period_exists`, `company_mismatch` (records of two companies, D-45), `job_not_editable`, `department_in_use`, `interview_not_started`, `interview_not_editable` (D-57), `task_not_completed` (D-58), `checklist_incomplete` (D-50), `leave_overlap`, `insufficient_balance`, `employee_not_eligible`, `in_use`, `already_clocked_in`, `not_clocked_in`, `already_clocked_out`, `on_leave`) · 429 throttle.
- **Error format (mid keliya):**

```json
{
  "error": {
    "code": "insufficient_balance",
    "message": "Requested 5 days but only 3 are available.",
    "fields": { "end_date": ["Exceeds available balance."] }
  }
}
```

- **Frontend:** `fields` → error-ka field-ka hoostiisa; `message` → toast; 403 → bogga "permission denied"; 401 → refresh mar keliya, haddii uu fashilo → login.
- **Public (Careers, no auth), scoped by company slug:** `GET public/companies/{slug}/jobs/`, `GET public/companies/{slug}/jobs/{id}/`, `POST public/companies/{slug}/applications/` (implemented in S1). Unknown slug or a job of another company → 404.
- **Lookups:** `GET users/?role=HR_ADMIN&role=HIRING_MANAGER&search=` → `{id, full_name, role}` of active users of the caller's company (HR_ADMIN, HIRING_MANAGER only; D-23).
- **Health:** `GET /health/` → `{"status": "ok", "db": "ok"}` (DB ping).

## 9. Test plan

Coverage-ka waxaa lagu cabbiraa sharciyada, ma aha tirada tests-ka: **BR kasta oo leh error code wuxuu leeyahay ugu yaraan hal test.** Tests-ku waxay ku socdaan **PostgreSQL** (`pytest-django`, `factory_boy`), maadaama constraints-ka iyo `select_for_update` aysan SQLite ku shaqayn.

| Heer        | Waxa la tijaabinayo                                                               | Qalab              |
| ----------- | --------------------------------------------------------------------------------- | ------------------ |
| Unit        | `calculations.py`, transition maps                                                | pytest             |
| API         | Validation, status codes, error format, pagination/search                         | DRF APIClient      |
| Permission  | Role × action (403) iyo object isolation (404)                                    | parametrized tests |
| Integration | Workflow-ga oo dhan: job → apply → interview → offer → employee → leave → payroll | hal test dheer     |
| Frontend    | `api/errors.js`, route guards, navigation config, Zod form schemas, chart colours, reschedule modal (D-60) | Vitest + Testing Library (`npm test`) |

| ID   | Test                                                                         | BR           |
| ---- | ---------------------------------------------------------------------------- | ------------ |
| T-01 | Application job aan open ahayn → 409 `job_not_open`                          | BR-01, BR-05 |
| T-02 | HM approve job → 403                                                         | BR-02        |
| T-03 | salary_min > salary_max → 400 field error                                    | BR-03        |
| T-04 | Codsi labaad isla email → 409                                                | BR-04        |
| T-05 | CV .exe oo loo beddelay .pdf → 400 `invalid_file`                            | BR-06        |
| T-06 | Public apply → Candidate + Application, applied                              | F02          |
| T-07 | Score 6 → 400; score labaad = update                                         | BR-07        |
| T-08 | Interviewer laba interview isla waqti → 409                                  | BR-08        |
| T-09 | Jadwalayn → application `interview`                                          | BR-08        |
| T-10 | Offer interview completed la'aan → 409                                       | BR-09        |
| T-11 | Accept laba jeer → hal Employee, hal User                                    | BR-11, BR-14 |
| T-12 | Accept offer expired → 409                                                   | BR-10        |
| T-13 | Accept + email jira oo Employee leh → 409, wax la abuuray ma jiro (rollback) | BR-14        |
| T-14 | Tasks oo dhan la dhammeeyey → `active`                                       | BR-15        |
| T-15 | Employee A → profile B → 404                                                 | BR-33        |
| T-16 | Employee salary beddel → 400/ignored                                         | F07          |
| T-17 | Leave days: weekend + holiday laga reebay                                    | BR-17        |
| T-18 | Request isku dhac → 409 `leave_overlap`                                      | BR-18        |
| T-19 | Request > available → 409; balance marna < 0                                 | BR-19        |
| T-20 | Laba approve isla mar (concurrency) → hal guul                               | BR-19        |
| T-21 | Approve naftiisa → 403; cancel approved → restore + ledger                   | BR-20–BR-22  |
| T-22 | Clock-in labaad → 409                                                        | BR-23        |
| T-23 | Clock-in maalin fasax → 409 `on_leave`                                       | BR-25        |
| T-24 | Tusaalaha payroll (Qaybta 6) → net 1,196.63                                  | BR-27        |
| T-25 | Generate laba jeer isla bil → 409                                            | BR-26        |
| T-26 | Edit input kadib approve → 409 `payroll_locked` (API)                        | BR-29        |
| T-27 | Bulk `QuerySet.update()` + raw SQL UPDATE kadib approve → la diiday          | BR-29        |
| T-28 | Payroll Officer approve → 403                                                | BR-30        |
| T-29 | Review labaad isla period → 400                                              | BR-31        |
| T-30 | Offboarding complete → user login 401; records waa jiraan                    | BR-32        |
| T-31 | Terminated kuma jiro payroll bisha xigta                                     | BR-32        |
| T-32 | Login 6 jeer → 429                                                           | BR-34        |
| T-33 | Refresh kadib logout → 401                                                   | BR-34        |
| T-34 | Refresh token hore kadib rotation → 401                                      | BR-34        |
| T-35 | Role kasta × endpoint matrix (403/404). *Note (S0-c): the **ownership** part (manager vs manager2, own jobs → 404) is delivered in **S1-a1** when Job exists; tenant tests (T-39, Horizon vs OmniTeckno) are **not** ownership proof.* | BR-33        |
| T-36 | Leave approve → reports summary isla markiiba wuu is-beddelaa                | BR-35        |
| T-37 | Transition → AuditLog entry; password ma ku jiro                             | BR-36        |
| T-38 | **Integration:** workflow-ga oo dhan 7 tallaabo                              | Dhammaan     |
| T-39 | Tenant isolation: Horizon HR sees only Horizon records; OmniTeckno record list/detail/update/delete → 404 | BR-37        |
| T-40 | Cross-tenant FK id (tenant model or User) → 400 field error; `company` in body ignored         | BR-37        |
| T-41 | Reschedule a scheduled interview → saved, `interview.updated` audit, shown in the application's `interview_history`; completed / cancelled / no_show → 409 `interview_not_editable`; past time, duration 0 / > 480, foreign-company or non-HR/HM interviewer → 400; Employee / Payroll → 403; HM who is only the interviewer → 403; other company → 404 | BR-08, BR-33, BR-37 |
| T-42 | HR reopens a completed onboarding task → open again, progress drops, employee status unchanged, audit holds the reason; not HR → 403; open task → 409 `task_not_completed`; reason < 5 characters → 400; terminated employee → 409; other company → 404 | BR-15, BR-33, BR-37 |

Amarka: `pytest --cov` (README-ga ayuu ku jiraa). Manual: acceptance criteria-da (Qaybta 4) waxaa lagu tijaabinayaa URL-ka live-ka ah Jimce.

## 10. Slice plan, AI rules, decision log

### Slice plan

Design-ka (spec-kan) waa hal mar; dhismuhu waa slice-slice. Slice kasta wuxuu maraa: requirements → models + migration → service + API + permissions → tests → UI → integration → manual verify → commit. Slice ma bilaabmo ilaa kii ka horreeyey tests-kiisu cagaar yihiin.

| Slice                            | Waqti                   | Scope                                                                                                                                                                                               | Done marka                                                       |
| -------------------------------- | ----------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------- |
| S0 Foundation                    | Talaado 24, subax–galab | Repo, settings, User/roles, JWT + CSRF cookie, `/me`, error handler, scoping base, AuditLog, `transition()`, React scaffold, brand tokens, layout, login, route guards, shared components, PG tests | Role kasta wuu soo galaa, menu-giisa ayuu arkaa; `pytest` cagaar |
| S0.5 Deploy skeleton             | Talaado 24, habeen      | EC2, UFW, PostgreSQL, Gunicorn, Nginx, certbot, `/health/`                                                                                                                                          | Login wuxuu ka shaqeeyaa URL HTTPS ah                            |
| S1 Recruitment                   | Arbaco 25               | F01–F05 + Careers, ATS, Interview board                                                                                                                                                             | Workflow 1–4 UI-ga ayuu ka shaqeeyaa; T-01–T-12                  |
| S2 Onboarding & employees        | Khamiis 26, subax       | F06–F07, offer accept → employee                                                                                                                                                                    | Tallaabada 5; T-13–T-16                                          |
| S3 Leave & attendance            | Khamiis 26, galab       | F08–F09 + ledger + holidays                                                                                                                                                                         | Tallaabada 6; T-17–T-23                                          |
| S4 Payroll                       | Jimce 27, subax         | F10 + trigger + payslip                                                                                                                                                                             | Tallaabada 7; T-24–T-28                                          |
| S5 Reviews, offboarding, reports | Jimce 27, duhur         | F11, F12, Reports                                                                                                                                                                                   | T-29–T-38                                                        |
| S6 Release                       | Jimce 27, galab–habeen  | Final deploy, seed, README, docs, screenshots, video                                                                                                                                                | Submission checklist oo buuxa                                    |
| Buffer                           | Sabti 28, subax         | Bugs; dir ka hor **12:00**                                                                                                                                                                          | Email la diray                                                   |

**Cut list (haddii aan ka dib dhacno, sidan u goo):** charts → stat tiles · pipeline kanban → table · attendance correction UI → admin kaliya · F11 UI fudud. 12-ka feature iyo 3-da sharci **lama gooyo**.

**Deployment:** production topology and runbook (first install, update, backup/restore, logs, rollback) → [`deploy/README.md`](../deploy/README.md) (D-55).

### AI working rules

1. Spec-kan waa isha runta. AI ma beddeli karo architecture ama business rule iyadoo aan Decision Log-ka la marin.
2. Hal task oo cad mar kasta (hal slice-step). AI marka hore wuxuu akhriyaa qaybaha spec-ka iyo files-ka la xiriira.
3. Isbeddel kasta waxaa laga akhriyaa `git diff` ka hor commit.
4. Tests waa la ordiyaa; natiijada ayaa la eegaa. "Done" = tests cagaar + manual verify, ma aha AI oo sidaas yiri.
5. Requirement mugdi ku jira → su'aal ayaa la weydiiyaa, lama qiyaaso.
6. Commit kasta hal ujeeddo: `feat(leave): enforce BR-19 balance check`.

### Decision log

| ID   | Go'aan                                                                           | Sabab                                                                    | Status                             |
| ---- | -------------------------------------------------------------------------------- | ------------------------------------------------------------------------ | ---------------------------------- |
| D-01 | Stack: React + Vite, DRF, PostgreSQL 16, Nginx, Gunicorn (systemd)               | Assignment + video cad                                                   | Approved                           |
| D-02 | Vertical slices; design hal mar                                                  | Khaladaadka integration goor hore                                        | Approved                           |
| D-03 | Single tenant, object-level isolation (404)                                      | A-01 (old)                                                               | **Superseded by D-14 (24 Nov)**    |
| D-04 | JWT: access memory, refresh httpOnly cookie + CSRF + rotation                    | XSS iyo CSRF labadaba                                                    | Approved                           |
| D-05 | Leave ledger + `pending` field                                                   | Audit iyo sixitaan                                                       | Approved                           |
| D-06 | Payroll lock: app layer + PostgreSQL trigger                                     | BR-29 jid kasta                                                          | Approved                           |
| D-07 | Payroll approver = HR Admin (four-eyes)                                          | Separation of duties                                                     | **Approved (23 Nov)**              |
| D-08 | Toddobaadka shaqada Sabti–Khamiis (Jimce = weekend), 8 saac maalintii            | A-03, configurable (`WORK_WEEK`)                                         | **Approved (24 Nov)**              |
| D-09 | Hosting: AWS EC2 t3.small + DuckDNS + Let's Encrypt                              | Bilaash / credits                                                        | Approved (AWS verification sugaya) |
| D-10 | Offer letter = HTML print view, PDF ma jiro                                      | Waqti                                                                    | Approved                           |
| D-11 | Brand: blue #00AEFF (logo), buttons/links #0077B6, ink #0B1220; tokens brand.css | Logo rasmiga ah; #00AEFF + qoraal cad wuxuu ku dhacayaa WCAG AA (2.47:1) | Approved                           |
| D-12 | Self-service menu waxaa arka 4-ta role oo dhan (HR, HM, Payroll sidoo kale waa shaqaale)  | S2 seed-ku wuxuu siinayaa Employee records                               | **Approved (24 Nov)**              |
| D-13 | Frontend: JavaScript (TypeScript ma jiro), Vitest ma jiro                         | Waqti; `npm run build` + manual verify                                   | **Approved (24 Nov)**              |
| D-14 | Row-level multi-tenancy (Company FK + scoped querysets), replaces single-tenant A-01 | Assessment: "cannot access another tenant's data"; cheapest before any HR model (S0-c) | **Approved (24 Nov)** |
| D-15 | CV is stored per Application (`Application.cv_file`); Candidate has no file | A candidate may apply to several jobs (BR-04); each application keeps the CV it was sent with | **Approved (24 Nov)** |
| D-16 | `Job.closes_on` is a date (Africa/Nairobi), open through the end of that day | Simpler for HR forms; matches business dates (A-02) | **Approved (24 Nov)** |
| D-17 | Owner HM `revise` action: rejected → draft | The state machine had no actor for rejected → draft | **Approved (24 Nov)** |
| D-18 | Interviewer = active user of the same company with role HR_ADMIN or HIRING_MANAGER; other roles → 400 field error on `interviewer` | Only those roles see the interview board (D-12) | **Approved (24 Nov)** |
| D-19 | Interviewer overlap (BR-08) counts only `scheduled` interviews over `[scheduled_at, scheduled_at + duration)`; completed / cancelled / no_show free the slot | A cancelled slot must be bookable again | **Approved (24 Nov)** |
| D-20 | Offer `salary` / `start_date` editable (PATCH) only while `draft`, salary re-checked against the job range; offers are never deleted | One offer per application (BR-09) — a typo must be fixable; history is kept | **Approved (24 Nov)** |
| D-21 | Offer expiry: a `sent` offer past `expires_at` becomes `expired` lazily (on accept/decline) or via `manage.py expire_offers` (cron); the application → `rejected`, reason `offer_expired`. API exposes `is_expired` | Expired offers must not leave applications stuck in `offered` | **Approved (24 Nov)** |
| D-22 | Offer submit and approve may be done by the same HR user (MVP) | Single HR Admin in the demo; listed under Known limitations | **Approved (24 Nov)** |
| D-23 | Users lookup: `GET users/` (read-only) returns `id, full_name, role` of **active** users of the caller's company; HR_ADMIN and HIRING_MANAGER only (other roles 403); filters `?role=` (repeatable), `?search=` (full_name); usual pagination. Applications list gets `?created_from=` (date, Africa/Nairobi, inclusive) | Interview scheduling and the board need an interviewer picker (D-18); dashboards need "new applications in the last 7 days". No user management in this endpoint | **Approved (24 Nov)** |
| D-24 | All salary amounts are **per month** (gross): `Job.salary_min/max`, `Offer.salary`, `Employee.base_salary`; UI labels say "Monthly salary" | Payroll formulas (§6) use a monthly base; one unit end to end means no conversion when an offer becomes an Employee (S2) | **Approved (24 Nov)** |
| D-25 | Application detail exposes read-only `status_history` (from AuditLog entries of that application: `at`, `from_status`, `to_status`, `actor_name`, `reason`; no IP) so HR and the owner HM see status changes on the timeline; `audit-logs/` stays HR-only | The timeline only showed "Last change"; the audit log is the existing record of every transition (BR-36) | **Approved (24 Nov)** |
| D-26 | Interview `complete` and `no_show` are allowed only when now ≥ `scheduled_at`; earlier → 409 `interview_not_started`. `cancel` stays allowed any time. The board hides Complete / No-show before the start and shows "Can be completed from <time>" | Feedback for an interview that has not happened is meaningless, and BR-09 (offer needs a completed interview) must not be bypassed | **Approved (24 Nov)** |
| D-27 | Employees are never deleted: no DELETE on `employees/` (405); an employee leaves only through offboarding (F12) | BR-32 keeps records; §7 "CRUD" for HR means create/read/update | **Approved (24 Nov)** |
| D-28 | `base_salary` is visible to HR, Payroll Officer and the employee themself; a Hiring Manager does not see it for team members (field is null) | Salary is sensitive; HM only needs the team list | **Approved (24 Nov)** |
| D-29 | HR PATCH on `employees/` may change only `job_title, department, manager, base_salary, hire_date, phone, address`. `employee_no` / `status` in the body → 400 field error. Name, email and role are not editable here (no user management). Changing `hire_date` does not move existing onboarding due dates | Small, auditable surface; BR-16 | **Approved (24 Nov)** |
| D-30 | `create_employee` with the email of an existing user of the **same** company who has no Employee links that user: role and password are kept, no temporary password is issued. Another company's user, or a user who already has an Employee → `email_in_use` (409) | Internal hires and the S2 seed (every demo user becomes an employee, D-12) | **Approved (24 Nov)** |
| D-31 | Seed: Amina (HR) has no manager and is the manager of Daniel, Mercy and Hassan | The prompt left the managers of the demo managers open | **Approved (24 Nov)** |
| D-32 | Self access for every role (D-12): any user may read their own Employee record (`employees/{own id}/`, `me/employee/`) and PATCH `phone` / `address` on it (other fields → 400). HM scope = team ∪ self; Payroll = all (read) ∪ self; Employee = self. HR keeps the D-29 set on everyone, themself included. HM sees their own `base_salary`. **Onboarding tasks:** every user, whatever their role, lists their own tasks and completes their own `owner_role=EMPLOYEE` tasks; scope is HR = all, HM = team ∪ self, everyone else (Payroll included) = self, so another employee's task → 404 | HR, HM and Payroll users are employees too | **Approved (24 Nov)** |
| D-33 | Leave balances on hire (`on_employee_created`): one LeaveBalance per `requires_balance` type for `max(hire_date.year, current year)`, prorated by `prorated_entitlement` only when hired in that year (otherwise the full `annual_days`), with a `grant` ledger entry. `manage.py grant_leave_year <year>` (idempotent) grants the full year to every onboarding/active employee who has no balance for it. Since D-54 the command is optional (bulk/cron); a missing balance is also granted on demand | The literal "hire year" gives employees hired years ago a useless old balance | **Approved (24 Nov)** |
| D-34 | ~~A leave request must start and end in the same calendar year (else 400 on `end_date`); its balance is the one of `start_date.year`~~ | Balances are per year | **Superseded by D-54 (25 Nov)** |
| D-35 | Delete rules: a LeaveType with any balance or request → `in_use` (409); a PublicHoliday inside a pending/approved leave request → `in_use` (409); otherwise deleted. Stored `days` of existing requests are never recalculated | Keeps the ledger and approved days consistent | **Approved (24 Nov)** |
| D-36 | HR correction (`attendance/{id}/correct/`) is allowed on `incomplete`, `complete` and `corrected` records (→ `corrected`); an `open` record of today cannot be corrected. Overtime for payroll counts `complete` and `corrected` days | Wrong clock times on a complete day must be fixable; a corrected day has real hours | **Approved (24 Nov)** |
| D-37 | Timesheet day status: a record → `present` (complete / corrected, or open today) or `incomplete` (incomplete, or open on a past day); without a record: `holiday` › `weekend` › `on_leave` (approved leave on a working day, so leave totals equal the request's days) › `absent` (past working day). Today/future working days without a record and days before the hire date → `null` | One status per day, no guessing about the future | **Approved (24 Nov)** |
| D-38 | Leave approver: HR Admin, or a Hiring Manager who is the employee's manager (`Employee.manager`); never the requester (`forbidden`, 403). Payroll Officer reads all leave/attendance, never approves | BR-20; listed under Known limitations (single HR without a manager) | **Approved (24 Nov)** |
| D-39 | `leave-requests/?exclude_self=true` leaves out the caller's own requests. The approvals queue and the HR "Pending leave approvals" / HM "Team leave requests" tiles use it (server-side pagination); own requests stay in My leave. `leave-requests/preview/` applies the same range rules as create (end ≥ start → 400 on `end_date`; nothing past next year, D-54) | Nobody approves their own leave (BR-20); preview and submit must agree | **Approved (24 Nov)** |
| D-40 | Login throttle rate from env `LOGIN_THROTTLE_RATE`, default `5/min` (production, BR-34); local dev may raise it (e.g. `30/min`); the test settings always use `5/min` (T-32) | Signing in as several demo users during manual testing tripped the limit | **Approved (24 Nov)** |
| D-41 | The work week comes only from `WORK_WEEK` (D-08) and is exposed by `GET calendar/` (`work_week`, `weekend`, `work_day_hours`, `timezone`, any signed-in user); the frontend takes its week/weekend texts from it, never from a constant. The effective value is logged once at startup and invalid codes stop startup. `.env` never overrides a real OS variable, but keys copied from `.env` by `runserver`'s autoreloader parent are re-read on reload, and editing `.env` reloads the dev server | A long-running dev server kept the old Mon–Fri `.env` value across reloads (timesheet showed Fridays as absent) | **Approved (24 Nov)** |
| D-42 | PayrollInput keeps a snapshot of `employee_name`, `employee_no`, `department_name`, `job_title`, taken at generate and refreshed by recalculate while the period is draft, frozen once approved. Payslips and the CSV export read only the snapshot, never the live Employee | A payslip is a historical record: renaming an employee or moving them to another department must not change an approved payslip | **Approved (24 Nov)** |
| D-43 | BR-30 is checked as `actor ≠ period.prepared_by` (no `submitted_by` field; only a Payroll Officer may submit, and that role cannot approve) → 403 `forbidden`; the AuditLog keeps the actor of every submit / approve / return. Payslips (`payslips/`) list inputs of **approved** periods only: HR Admin and Payroll Officer see everyone's, every other role only their own (else 404) — see D-45. Editing inputs or recalculating an `in_review` period → 409 `invalid_transition`; an approved one → 409 `payroll_locked` | Four-eyes without an extra model field; draft figures are never shown as a payslip | **Approved (24 Nov)** |
| D-44 | Recalculate is all-or-nothing: if any input's net would be below zero → 400 `negative_net` with `fields.employee_no` listing the employees, and nothing changes. Recalculate also adds newly payable employees and removes inputs of employees no longer payable. Generate, recalculate, input edits, submit, approve and return lock the period row (`SELECT … FOR UPDATE`). A PayrollInput's employee and period must belong to its company (model `save()` and the trigger, `company_mismatch`). The trigger also refuses INSERT into an approved period and moving an input out of one, and reads the period `FOR SHARE` so an input write and an approval never interleave | Keeps a draft consistent; BR-29 holds under concurrency and below the ORM | **Approved (24 Nov)** |
| D-45 | Payslip self access (D-12, D-32): every role, Hiring Manager included, lists and opens their **own** payslips of approved periods; only HR Admin and Payroll Officer see other people's. Anyone else's payslip (a team member's included) → 404. `payroll-periods/` and `payroll-inputs/` stay HR Admin / Payroll Officer only (others 403). `payroll-inputs/?department_name=` filters on the snapshot (D-42, case-insensitive exact). The trigger's `company_mismatch` maps to 409 `company_mismatch` | A Hiring Manager is also an employee and is paid; supersedes the HM "—" for payslips in §7 and the HM 403 in D-43 | **Approved (24 Nov)** |
| D-46 | `payroll-periods/` returns a read-only `tax_rate` (the server's `PAYROLL_TAX_RATE` as a string, e.g. `"0.05"`) so the input edit dialog can preview gross / tax / net exactly; the server still computes and stores every figure. The CSV export (`payroll-periods/{id}/export/`) starts with a UTF-8 BOM | The rate is configurable (env), so the UI must not hard-code 5 %; without a BOM Excel misreads non-ASCII names | **Approved (24 Nov)** |
| D-47 | Reports RBAC (X02): Employee → 403 on every report. `reports/summary/` → HR, HM and Payroll Officer, each with role-specific numbers. `reports/recruitment/` → HR (all jobs), HM (own jobs). `reports/headcount/`, `reports/leave/`, `reports/attendance/` → HR (everyone), HM (their team = employees they manage). `reports/payroll/` → HR and Payroll Officer only (approved periods). Every report takes `year` (default current year, EAT) and is computed live (BR-35) | The S5 prompt gives a Hiring Manager team reports and every non-employee role a summary; supersedes the §7 Reports row | **Approved (24 Nov)** |
| D-48 | Offboarding state machine: initiated → completed / cancelled; cancelled → initiated (re-initiating reuses the 1:1 record with a fresh checklist). Initiate: HR or the employee's manager (never oneself, 403), employee `onboarding` or `active` → `offboarding`; `last_day ≥ hire_date`, a manager only today or later. Checklist template: equipment, access, handover, exit_interview, final_settlement; HR ticks any item, the manager only `handover` / `equipment`. Complete: HR only, on/after `last_day`, every item done → employee `terminated`, user `is_active=False`, refresh tokens blacklisted, leave settled (D-51), open attendance → `incomplete`. Cancel: HR, before completion → employee back to `active`. Scope: HR all, HM team ∪ own, Payroll Officer read all, Employee own (read) | The spec had no cancel path and no actor for onboarding → offboarding | **Approved (24 Nov)** |
| D-49 | Review stores four rating columns (quality, delivery, teamwork, communication; 1–5 DB check, null allowed while draft, all four required to submit) and a server-computed `overall` (average, 2 dp, ROUND_HALF_UP), plus goals, strengths, improvements and `employee_comment` (set on acknowledge). Create/edit/submit: HR or the employee's manager, never one's own review (403); `reviewer` = the actor. A draft is never visible to the reviewed employee, whatever their role (404) | Columns let PostgreSQL enforce 1–5; supersedes `ratings (JSON)` / `comments` in §5 | **Approved (24 Nov)** |
| D-50 | Completing an offboarding with any checklist item open → 409 `checklist_incomplete` (`fields.checklist` lists the open keys); before `last_day` → 409 `invalid_transition` (BR-32) | The prompt asked for a 409 without naming a code | **Approved (24 Nov)** |
| D-51 | Leave on offboarding completion (one transaction, system action, audited): pending requests → `cancelled` (reservation released); approved requests starting after `last_day` → `cancelled` with a `restore` ledger entry; an approved request that starts on/before `last_day` and ends after it is **truncated**: `end_date = last_day`, `days` recomputed with `working_days`, the difference restored with a `restore` ledger entry (`leaverequest.truncated`); a truncated request left with 0 working days is cancelled instead. These bypass BR-21's "before start" rule | An employee who has left must not keep future leave, and the balance must stay consistent with the ledger | **Approved (24 Nov)** |
| D-52 | Payroll employment window: `employment_end_date(employee)` = `last_day` of the employee's initiated or completed offboarding (None otherwise). A terminated employee is payable only in months that contain days up to their `last_day`. `unpaid_leave_days` and `overtime_hours` count only days inside `[hire_date, employment_end_date]`, so a final month is prorated once and never double-deducted (T-31) | Implements the S4 placeholder | **Approved (24 Nov)** |
| D-53 | Notice period: an employee in `offboarding` keeps working until `last_day`. Clock-in and clock-out are allowed for `offboarding` (as for `onboarding` / `active`) on days up to and including `last_day`; after it → 409 `employee_not_eligible`. Leave requests are allowed for `offboarding` only when `end_date ≤ last_day`, otherwise 400 field error on `end_date` naming the last day; the preview applies the same rule (D-39). `terminated` employees can do neither. Updates BR-18 and BR-23 | An employee serving notice (e.g. Peter, last day 15 Dec) still works and may take leave inside employment | **Approved (24 Nov)** |
| D-54 | Leave works without anyone running a command, and a request may cross 31 Dec (supersedes D-34). **Years:** a request may cover the current and the next calendar year only; a later `start_date` → 400 on `start_date`, a later `end_date` → 400 on `end_date` (create and preview). **Lazy grant:** when preview or create needs the balance of (employee, balance-requiring type, year) and it does not exist, and the year is the current or the next one and the employee is eligible that year (onboarding/active/offboarding, hired on or before it, `employment_end_date` not before it), it is created in the same transaction with `prorated_entitlement` (prorated only in the hire year) and a `grant` ledger entry, audited as a system action (`leavebalance.granted`, actor null). An ineligible year has no balance → 0 available. Every grant locks the Employee row first (lock order employee → balance), so concurrent first requests create exactly one balance row. `grant_leave_year` stays as the optional bulk/cron command. **Split per year:** the working days are counted per calendar year; create checks and reserves each year's part against that year's balance (balances row-locked in year order, one transaction, a `reserve` entry per year); approve, reject, cancel and offboarding settlement release/deduct/restore per year from what the ledger holds for that request per year. `insufficient_balance` (409) names the year: "Requested 3 days from the 2027 balance but only 2 are available." **Preview** returns the totals (`working_days`, `available` = sum, `enough` = every year enough) plus `years: [{year, working_days, available, enough}]`; the UI shows the per-year split. Updates BR-18, BR-19 | Employees request leave whenever they want (e.g. 2027 leave in Nov 2026, or 29 Dec → 4 Jan) without HR first running a yearly command; balances stay per year | **Approved (25 Nov)** |
| D-55 | Deploy topology (S6): one DigitalOcean droplet (FRA1, Ubuntu 24.04, 1 GB RAM + 2 GB swap) at `https://omnihr.me` / `www.omnihr.me` (replaces EC2 in S0.5). Nginx terminates TLS (Let's Encrypt, certbot `--redirect`), serves the SPA from `/srv/omnihr/app/frontend/dist` (`/assets/` cached 1 y, `index.html` no-cache), `/static/` from `/srv/omnihr/static`, CVs only via `X-Accel-Redirect` to an `internal` `/protected-media/` (`USE_X_ACCEL=True`), and proxies `/api/`, `/admin/`, `/health/` to Gunicorn (systemd `omnihr`, 2 workers, user `deploy`, unix socket). PostgreSQL 16 on localhost only, role `omnihr` not superuser; UFW allows only SSH/80/443. Settings `config.settings.prod` from `/srv/omnihr/.env` (chmod 600, generated secrets). HSTS 1 y **without** includeSubDomains/preload; refresh cookie stays `Secure; HttpOnly; SameSite=Strict; Path=/api/v1/auth/` (§7); basic CSP from Nginx on SPA/static responses only. `NUM_PROXIES=1`, `LOGIN_THROTTLE_RATE=5/min`. `deploy/update.sh` backs up the DB before every migrate; daily `pg_dump -Fc` at 02:30 EAT, newest 14 kept. Runbook: `deploy/README.md` | Single box is enough for the assessment and fits the budget; same-origin keeps CORS off and cookies first-party | **Proposed (25 Nov)** |
| D-56 | Django admin moves off `/admin/` (amends D-55). The SPA owns `/admin/*`; on refresh/direct link Nginx used to proxy those to Django, showing the Django admin login. Django admin is served at `DJANGO_ADMIN_URL` (env, one segment + `/`; dev default `django-admin/`; prod must set a non-guessable value, `bootstrap.sh` generates `ops-<16 hex>/`; `admin`, `api`, `static`, `assets`, `health`, `media`, `protected-media` refused). Nginx proxies only `/api/`, `= /health/` and the admin prefix, which comes from `/etc/nginx/snippets/omnihr-admin.conf` rendered from `.env` by `deploy/admin-nginx.sh` and installed by `update.sh` when it changes (sudo + `nginx -t` + reload). `/admin/` falls through to the SPA; Django answers 404 for it | SPA deep links must survive a refresh; an obscure admin path cuts drive-by login attempts; generating the Nginx prefix from the same env value keeps the two in step | **Proposed (25 Nov)** |
| D-57 | Interview reschedule / edit reuses `PATCH interviews/{id}/` → `update_interview` (no new endpoint): only while `scheduled` (completed / cancelled / no_show → 409 **`interview_not_editable`**, replacing `invalid_transition` for edit and delete), application still in screening/interview (`invalid_stage`), row locked (`select_for_update`). Editable: `interviewer`, `scheduled_at`, `duration_min`, `mode`, `location` — the fields the schedule form has (one interviewer per interview; end = start + duration; no notes field; scheduling sends no invitation, so a reschedule sends none). Same checks as scheduling: a changed time must be in the future, an active HR/HM interviewer of the company (D-18), no overlap (BR-08, D-19), duration 1–480. RBAC as scheduling: HR or the job's hiring manager; an HM who is only the interviewer → 403. A PATCH that changes nothing writes no audit entry. The `interview.updated` audit entry (`{field: [old, new]}`) feeds a new read-only `interview_history` on the application detail (`at`, `interview`, `actor_name`, `scheduled_at` = [old, new] or null, `changed`), shown on the timeline as "Interview rescheduled from X to Y by Z" (D-25 style). UI: **Reschedule** on board cards and in the application's interview list (scheduled only), a prefilled modal shared with scheduling | Scheduled interviews could not be changed from the UI; a reschedule must be checked like a new booking and leave history | **Proposed (26 Nov)** |
| D-58 | HR re-opens a completed onboarding task: `POST onboarding-tasks/{id}/reopen/ {reason}`. HR Admin only (others 403; out of scope → 404 first). `reason` required, ≥ 5 characters after trimming (400 on `reason`). Not completed → 409 **`task_not_completed`**; employee `terminated` → 409 `employee_not_eligible`. Clears `completed_at` / `completed_by`; audit `onboarding_task.reopened` holds the reason and the old completion. `OnboardingTask` has no status field (done = `completed_at` set), so — like `complete_task` — it locks employee → task in one transaction and audits directly instead of using `transition()`. Progress is derived, so it drops by itself; employee status, user account, leave and payroll are **not** changed (an `active` employee stays active; completing the task again does not re-run BR-15). The serializer adds `can_reopen`. UI: **Reopen** on done tasks for HR, with a reason dialog; the checklist shows "In progress" for an active employee with an open required task. The HR Onboarding list still lists `onboarding` employees only | An HR mistake on the checklist could not be corrected (removes the S2 limitation) | **Proposed (26 Nov)** |
| D-59 | Chart palette: categorical tokens `--omni-chart-1…8` (+ `--omni-chart-other`) in `brand.css`, starting with OmniTeckno blue `#0077B6`; validated with the dataviz palette checker on white (lightness band, chroma floor, adjacent-pair CVD ΔE ≥ 9.2, normal-vision ΔE ≥ 19, every colour ≥ 3:1; no red). `features/reports/chartColors.js` is the one helper: `seriesColor(i)` in fixed order (never cycled; past 8 → "other"); `categoryColors(domain)` gives a category the colour of its position in the full domain (departments by id), so a department has the same colour in every chart; `statusColor()` keeps the status tokens where colour means status (hired / rejected / withdrawn in the funnel, hires / exits). Category bars are always named on the axis and in the table view (not every pair is CVD-distinct). Recharts stays lazy-loaded with the Reports page; no new runtime dependency | Two series colours made category charts hard to read | **Proposed (26 Nov)** |
| D-60 | Frontend unit tests: Vitest 5.1 (supports Vite ^6.4; 3.2.x had open advisories) + Testing Library + jsdom, dev dependencies only; `npm test` = `vitest run`, `npm run test:watch` = `vitest`. Config in `vite.config.js` (`test` block, setup `src/test/setup.js`, files `src/**/*.test.{js,jsx}`). No network: API modules are mocked. Covered: `api/errors.js`, route guards, `config/navigation.js`, the leave / add-employee / interview / reason Zod schemas (moved to their own modules), chart colours and the reschedule modal. Test files are never imported by the app, so `vite build` leaves them out; `deploy/update.sh` (`npm ci && npm run build`) is unchanged. The leave schema now also enforces the D-54 "up to 31 Dec of next year" limit (before: only the date input's `max`) | The assessment asks for frontend tests; fast unit tests catch regressions in shared helpers and form rules | **Proposed (26 Nov)** |
