# Slice S1-a2 — Scoring, interviews, offers (F03, F04, F05)

Read `CLAUDE.md` and `docs/SPEC.md`: §2 rows F03–F05, §3 BR-07…BR-13, §4 rows F03–F05, §5 rows
CandidateScore, Interview, Offer + state machines, §7 RBAC rows Interviews / Offers, §9 T-07…T-12.
Build on S1-a1 (same app, TenantModel, scoped viewsets, `transition()`).

Backend only.

## Scope

1. **Models** (TenantModel): CandidateScore unique (company, application, scorer), criteria 1–5 checks;
   Interview with index (interviewer, scheduled_at); Offer unique per application.
2. **Scores (F03, BR-07):** `GET/POST applications/{id}/scores/` — second POST by the same scorer updates;
   only in `screening`/`interview` → else `invalid_stage`. Application detail now includes `scores` and
   `average_score`.
3. **Interviews (F04, BR-08):** CRUD + `complete` (feedback, rating 1–5), `cancel`, `no_show`. Scheduling
   requires application in screening/interview, future time, interviewer in the same company, and no overlap
   `[scheduled_at, scheduled_at + duration)` → `interviewer_conflict`. Scheduling moves the application to
   `interview`. HM sees interviews for own jobs or where they are the interviewer. Filters: date_from, date_to,
   interviewer, status.
4. **Offers (F05, BR-09…BR-12):** HR creates `draft` (application in `interview`, ≥ 1 completed interview,
   salary within job range, one active offer) else `offer_not_allowed`. Actions `submit`, `approve` (HR),
   `send` (`sent_at`, `expires_at = sent_at + 7 days`, application → `offered`), `accept`, `decline`
   (application → rejected, reason `offer_declined`; job stays open).
5. **Integration contract for S2 — implement exactly this:**
   ```python
   def accept_offer(offer_id: int, actor) -> AcceptResult:
       """Idempotent. Locks the offer row (select_for_update) inside transaction.atomic.
       - already accepted            -> return the previous AcceptResult, create nothing (200)
       - declined / expired / not sent -> BusinessRuleError invalid_transition (409)
       - now > expires_at            -> set status expired, BusinessRuleError offer_expired (409)
       - otherwise: offer -> accepted, application -> hired, close_job_if_filled(job),
         then call on_offer_accepted(offer, actor) in the SAME transaction."""

   def on_offer_accepted(offer, actor) -> None:
       """Extension point. S1: no-op (audit only). S2 will create User + Employee + onboarding tasks +
       leave balances here (BR-14). Any exception must roll back the whole acceptance."""
   ```
   `AcceptResult` = dataclass(offer, application, employee=None). Document the contract in the docstring
   and in `docs/SPEC.md` §5 under the Offer state machine (one short paragraph).
6. `GET offers/{id}/letter/` returns company name, candidate, job title, department, salary, start date,
   expires_at (for the HTML print view, D-10).
7. **Seed:** scores on several applications; 3 interviews (1 completed, 2 upcoming); 2 offers (1 sent, 1
   approved). Idempotent.
8. **Tests:** T-07…T-10, T-12; T-11 idempotency part (second accept → 200, one hired application, no duplicate
   audit side effects); BR-12 decline; BR-13 close on accept; rollback test: if `on_offer_accepted` raises,
   offer/application/job are unchanged; tenant isolation (T-39) for scores/interviews/offers; interviewer from
   another company rejected (T-40).

## Done when

- `pytest` green (show output + coverage). Swagger: full workflow steps 1–4 — job → apply → screening → score →
  interview scheduled + completed → offer → approve → send → accept → application `hired`, job counts updated.
- Output a table **BR-01…BR-13 → tests**, so every rule in recruitment is shown covered.
- Do not commit. Stop with a manual checklist. Do not start S1-b.
