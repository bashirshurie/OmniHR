# OmniHR — Testing

## Running the tests

### Backend (pytest, PostgreSQL)

Tests always run against **PostgreSQL**, never SQLite: check constraints, `SELECT … FOR UPDATE` row locks and
the payroll triggers only exist there. The database role needs `CREATEDB` (the runner creates
`test_omnihr`). Settings: `config.settings.test` (set in `backend/pytest.ini`).

```powershell
cd backend
.venv\Scripts\Activate.ps1          # macOS/Linux: source .venv/bin/activate
pytest                              # coverage report is included (pytest.ini adds --cov=apps --cov=config)
pytest tests/test_leave.py -k T19   # one area / one test ID
```

Latest full run (26 Nov 2026): **673 passed**, **99 %** line coverage (10,795 statements, 134 missed).

### Frontend (Vitest)

```powershell
cd frontend
npm test              # vitest run
npm run test:watch    # watch mode
```

Latest run (26 Nov 2026): **60 passed** in 6 files. jsdom + Testing Library; API modules are mocked, so no
network or backend is needed.

## Test layout

```
backend/tests/
├── conftest.py, factories.py, leave_helpers.py   fixtures, factory_boy factories, frozen calendar
├── test_core.py, test_transitions.py             error format, transition() + audit
├── test_auth.py, test_me_and_gate.py             login, throttle, refresh rotation, logout, password-change gate
├── test_tenancy.py                               tenant guard (every view scoped or exempt), cross-tenant ids
├── test_users_lookup.py, test_admin_url.py, test_calendar.py, test_audit.py
├── test_recruitment_jobs.py / _applications.py / _interviews.py / _offers.py
├── test_employees.py                             offer → employee, onboarding, profiles
├── test_leave.py, test_attendance.py, test_payroll.py
├── test_reviews.py, test_offboarding.py, test_reports.py
└── test_workflow_integration.py                  T-38 end-to-end
frontend/src/**/*.test.{js,jsx}                   errors, guards, navigation, schemas, chart colours, reschedule modal
```

Test functions carry the ID in their name (`test_T19_…`), so `pytest -k T19` runs one ID.

## Test plan → tests (T-01 … T-42)

IDs and descriptions come from [SPEC.md](SPEC.md) §9. Each row names one representative test; most IDs have
several (search the file for `T<nn>`).

| ID   | What is tested                                                                  | BR                  | File                                              | Representative test                                                                                                                                                                  |
| ---- | ------------------------------------------------------------------------------- | ------------------- | ------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| T-01 | Apply to a job that is not open → 409 `job_not_open`                            | BR-01, BR-05        | `test_recruitment_applications.py`                | `test_T01_apply_to_non_open_job_is_409`                                                                                                                                              |
| T-02 | Hiring Manager approves a job → 403                                             | BR-02               | `test_recruitment_jobs.py`                        | `test_T02_hiring_manager_cannot_approve_reject_or_close`                                                                                                                             |
| T-03 | `salary_min > salary_max` → 400 field error                                     | BR-03               | `test_recruitment_jobs.py`                        | `test_T03_invalid_job_fields_are_400_field_errors`                                                                                                                                   |
| T-04 | Second application with the same email → 409                                    | BR-04               | `test_recruitment_applications.py`                | `test_T04_second_application_same_email_is_409`                                                                                                                                      |
| T-05 | `.exe` renamed to `.pdf` → 400 `invalid_file`                                   | BR-06               | `test_recruitment_applications.py`                | `test_T05_non_pdf_content_is_invalid_file`                                                                                                                                           |
| T-06 | Public apply creates Candidate + Application (`applied`)                        | F02                 | `test_recruitment_applications.py`                | `test_T06_public_apply_creates_candidate_and_applied_application`                                                                                                                    |
| T-07 | Score 6 → 400; second score by the same scorer = update                         | BR-07               | `test_recruitment_interviews.py`                  | `test_T07_score_out_of_range_is_400_field_error`                                                                                                                                     |
| T-08 | Interviewer double-booked → 409                                                 | BR-08               | `test_recruitment_interviews.py`                  | `test_T08_interviewer_double_booked_is_409`                                                                                                                                          |
| T-09 | Scheduling moves the application to `interview`                                 | BR-08               | `test_recruitment_interviews.py`                  | `test_T09_scheduling_moves_screening_application_to_interview`                                                                                                                       |
| T-10 | Offer without a completed interview → 409                                       | BR-09               | `test_recruitment_offers.py`                      | `test_T10_offer_without_completed_interview_is_409`                                                                                                                                  |
| T-11 | Accept twice → one Employee, one User                                           | BR-11, BR-14        | `test_recruitment_offers.py`, `test_employees.py` | `test_T11_accept_twice_creates_one_user_and_one_employee`                                                                                                                            |
| T-12 | Accept an expired offer → 409                                                   | BR-10               | `test_recruitment_offers.py`                      | `test_T12_accept_after_expiry_is_409_and_marks_expired`                                                                                                                              |
| T-13 | Accept with an email already used by an employee → 409, everything rolled back  | BR-14               | `test_employees.py`                               | `test_T13_email_in_use_rolls_back_everything`                                                                                                                                        |
| T-14 | All required tasks done → employee `active`                                     | BR-15               | `test_employees.py`                               | `test_T14_completing_last_required_task_activates_employee`                                                                                                                          |
| T-15 | Employee A opens employee B → 404                                               | BR-33               | `test_employees.py`                               | `test_T15_employee_cannot_see_another_employee`                                                                                                                                      |
| T-16 | Employee changes own salary → 400                                               | F07                 | `test_employees.py`                               | `test_T16_employee_cannot_change_protected_fields`                                                                                                                                   |
| T-17 | Leave days exclude weekend (Friday) and public holidays                         | BR-17               | `test_leave.py`                                   | `test_T17_working_days_exclude_friday_and_holidays`                                                                                                                                  |
| T-18 | Overlapping request → 409 `leave_overlap`                                       | BR-18               | `test_leave.py`                                   | `test_T18_overlap_with_pending_or_approved_is_409`                                                                                                                                   |
| T-19 | Request over available → 409; balance never below 0 (DB check)                  | BR-19               | `test_leave.py`                                   | `test_T19_request_over_available_is_409_and_balance_unchanged`                                                                                                                       |
| T-20 | Two concurrent approvals → exactly one succeeds                                 | BR-19               | `test_leave.py`                                   | `test_T20_two_concurrent_approvals_exceeding_balance_exactly_one_succeeds`                                                                                                           |
| T-21 | Self-approval → 403; cancel approved → restore + ledger                         | BR-20–BR-22         | `test_leave.py`                                   | `test_T21_self_approval_is_403`                                                                                                                                                      |
| T-22 | Second clock-in → 409                                                           | BR-23               | `test_attendance.py`                              | `test_T22_second_clock_in_is_409`                                                                                                                                                    |
| T-23 | Clock-in on an approved leave day → 409 `on_leave`                              | BR-25               | `test_attendance.py`                              | `test_T23_clock_in_on_approved_leave_day_is_409`                                                                                                                                     |
| T-24 | Payroll example from SPEC §6 → net 1,196.63                                     | BR-27               | `test_payroll.py`                                 | `test_T24_spec_example_matches_the_written_formula`                                                                                                                                  |
| T-25 | Generate the same month twice → 409                                             | BR-26               | `test_payroll.py`                                 | `test_T25_same_month_twice_is_period_exists`                                                                                                                                         |
| T-26 | Edit an input after approval → 409 `payroll_locked` (API)                       | BR-29               | `test_payroll.py`                                 | `test_T26_api_edit_after_approve_is_payroll_locked`                                                                                                                                  |
| T-27 | Bulk `QuerySet.update()` and raw SQL after approval → refused                   | BR-29               | `test_payroll.py`                                 | `test_T27_trigger_refuses_raw_sql_on_approved_payroll`                                                                                                                               |
| T-28 | Payroll Officer approves → 403                                                  | BR-30               | `test_payroll.py`                                 | `test_T28_payroll_officer_cannot_approve`                                                                                                                                            |
| T-29 | Second review for the same period → 400                                         | BR-31               | `test_reviews.py`                                 | `test_T29_second_review_same_period_is_400_on_period`                                                                                                                                |
| T-30 | Offboarding complete → login 401; records kept                                  | BR-32               | `test_offboarding.py`                             | `test_T30_complete_terminates_and_locks_the_user_out_but_keeps_records`                                                                                                              |
| T-31 | Terminated employee not in the next month's payroll                             | BR-32               | `test_payroll.py`, `test_offboarding.py`          | `test_T31_final_month_prorated_and_next_month_excluded`                                                                                                                              |
| T-32 | Sixth login in a minute → 429                                                   | BR-34               | `test_auth.py`                                    | `test_T32_sixth_login_in_a_minute_is_throttled`                                                                                                                                      |
| T-33 | Refresh after logout → 401                                                      | BR-34               | `test_auth.py`                                    | `test_T33_refresh_after_logout_is_401`                                                                                                                                               |
| T-34 | Old refresh after rotation → 401                                                | BR-34               | `test_auth.py`                                    | `test_T34_old_refresh_after_rotation_is_401`                                                                                                                                         |
| T-35 | Role × endpoint matrix (403 / 404)                                              | BR-33               | spread over every app's test file                 | no single test: parametrized role tests per app, e.g. `test_T02_…` (jobs), `test_role_matrix` (`test_reports.py`), manager vs manager2 ownership tests in `test_recruitment_jobs.py` |
| T-36 | Leave approval changes the summary report immediately                           | BR-35               | `test_reports.py`                                 | `test_T36_leave_approval_changes_the_summary_immediately`                                                                                                                            |
| T-37 | Transition writes an AuditLog entry without the password                        | BR-36               | `test_transitions.py` (+ `test_audit.py`)         | `test_T37_transition_saves_and_writes_audit_entry`                                                                                                                                   |
| T-38 | Integration: the whole 7-step workflow                                          | all                 | `test_workflow_integration.py`                    | `test_T38_full_workflow_end_to_end`                                                                                                                                                  |
| T-39 | Tenant isolation: Horizon HR sees only Horizon; OmniTeckno record → 404         | BR-37               | `test_tenancy.py` + every app file                | e.g. `test_T39_other_company_attendance_is_invisible`                                                                                                                                |
| T-40 | Cross-tenant FK id → 400; `company` in body ignored                             | BR-37               | `test_tenancy.py` + app files                     | `test_T40_cross_tenant_fk_ids_are_400`                                                                                                                                               |
| T-41 | Reschedule a scheduled interview (audit, timeline, 409 / 400 / 403 / 404 cases) | BR-08, BR-33, BR-37 | `test_recruitment_interviews.py`                  | `test_T41_reschedule_moves_time_audits_and_shows_on_application_timeline`                                                                                                            |
| T-42 | HR reopens a completed onboarding task (403 / 409 / 400 / 404 cases)            | BR-15, BR-33, BR-37 | `test_employees.py`                               | `test_T42_reopen_clears_completion_drops_progress_and_keeps_employee_active`                                                                                                         |

Every ID is covered. T-35 is the only one without a dedicated test function: the role × action matrix is
asserted inside each app's permission tests.

## Concurrency tests

- **Leave (T-20, D-54):** two threads with separate database connections approve (or submit) requests that
  together exceed one balance; exactly one wins with 409 `insufficient_balance` for the other, because the
  service locks the balance row (`select_for_update`) before checking. Concurrent first requests create exactly
  one balance row (employee row locked first).
- **Payroll:** two concurrent "generate" calls for the same month create one period, and an input edit racing
  an uncommitted approval ends in `payroll_locked` — the period row is locked by the service and read
  `FOR SHARE` by the trigger, so the two never interleave.

## Database-trigger tests

- **T-27:** with the ORM bypassed, raw `UPDATE`, `DELETE`, `INSERT` and "move to / from another period"
  statements against an approved period's inputs are all rejected by the PostgreSQL triggers, while bulk
  writes on draft rows still work (`test_bulk_writes_on_draft_rows_still_work`).
- **Mapping:** a trigger error reaching the API (`payroll_locked: …`, `company_mismatch: …`) is returned as 409
  with the matching code in the standard error format.

## Manual test script (live site)

Use <https://omnihr.me>, password `Demo@12345` for every demo account. A private / incognito window per role
avoids logging each other out. This script follows the 7-step workflow and is the outline of the demo video.

| #   | Account                                               | Screen                                           | Do                                                                                                      | Expect                                                                                         |
| --- | ----------------------------------------------------- | ------------------------------------------------ | ------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| 1a  | `manager@omnihr.demo`                                 | ATS › Requisitions › New                         | Create a job (Engineering, headcount 1, monthly salary range, closing date in the future); **Submit**   | Status `pending_approval`; not on the careers site yet                                         |
| 1b  | `manager@omnihr.demo`                                 | same job                                         | Try to approve                                                                                          | No approve action for HM (API: 403)                                                            |
| 1c  | `hr@omnihr.demo`                                      | ATS › Requisitions                               | **Approve** the job                                                                                     | Status `open`                                                                                  |
| 2a  | anonymous                                             | `/careers/omniteckno`                            | Open the job, apply with a small PDF CV                                                                 | Confirmation                                                                                   |
| 2b  | anonymous                                             | same                                             | Apply again with the same email; then with a non-PDF file                                               | `duplicate_application`; `invalid_file` on the CV field                                        |
| 3a  | `manager@omnihr.demo`                                 | ATS › Pipeline › candidate                       | Move to screening; add a score (1–5 × 3)                                                                | Average shown; timeline shows the status change                                                |
| 3b  | `manager@omnihr.demo`                                 | Interview board / application                    | **Schedule** an interview; then **Reschedule** it                                                       | Application in `interview`; timeline shows "Interview rescheduled from … to …"                 |
| 3c  | `manager@omnihr.demo`                                 | Interview board                                  | **Complete** with feedback and rating once the start time has passed                                    | Interview `completed` (before the start time the board shows when it can be completed)         |
| 4   | `hr@omnihr.demo`                                      | ATS › Offers                                     | Create an offer within the job's salary range → submit → approve → send → record **accept**             | Application `hired`; employee created; temporary password shown once                           |
| 5a  | new employee (temporary password)                     | Login                                            | Sign in                                                                                                 | Forced to change the password first                                                            |
| 5b  | `hr@omnihr.demo`, `manager@omnihr.demo`, new employee | HR admin › Onboarding; Self-service › Onboarding | Complete the HR, manager and employee tasks                                                             | After the last required task the employee is `active`                                          |
| 6a  | `employee@omnihr.demo`                                | Self-service › Leave                             | Preview and request 2 working days; then request more days than available                               | Days exclude Fridays and holidays; `pending`; second request refused with the per-year message |
| 6b  | `manager@omnihr.demo`                                 | HR admin › Approvals                             | **Approve** Faith's request                                                                             | Balance drops; Reports update immediately                                                      |
| 6c  | `employee@omnihr.demo`                                | Self-service › Attendance                        | Clock in, clock out; try clock in again                                                                 | Hours on the timesheet; second clock-in refused                                                |
| 7a  | `payroll@omnihr.demo`                                 | Payroll periods                                  | Open the draft month (or generate the next one), recalculate, review inputs, **Submit**; try to approve | `in_review`; approve not available to the preparer (403)                                       |
| 7b  | `hr@omnihr.demo`                                      | Payroll periods › period                         | **Approve**                                                                                             | Locked 🔒; editing an input is refused (`payroll_locked`)                                      |
| 7c  | `employee@omnihr.demo`                                | Self-service › Payslips                          | Open the payslip; print to PDF                                                                          | Payslip of the approved month                                                                  |
| X   | `hr@horizon.demo`                                     | Dashboard, Employees, Jobs                       | Browse; paste an OmniTeckno URL (e.g. an employee page)                                                 | Only Horizon data; OmniTeckno URL → not found                                                  |

**Before recording:** on the live site, **November 2026** is in **Draft** (use it in step 7a to show submit → approve → lock) and **October 2026** is already **Approved** and locked (use it to show that a locked period cannot be edited).
For step 3, schedule the demo interview so its start time is **15–30 minutes before recording** — an interview can only be marked complete after its start time. Use a different, future interview to demonstrate **Reschedule**.
