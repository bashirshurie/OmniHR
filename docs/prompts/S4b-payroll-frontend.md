# Slice S4-b — Payroll frontend

Read `CLAUDE.md`, `docs/SPEC.md` §2 row F10, §4 row F10, §7 RBAC row Payroll, and the S4-a API in Swagger.
Reuse the shell and shared components. No backend changes unless a real bug blocks you — then stop and tell me.

## Scope

1. **Payroll › Periods:** list (month, status badge, employee count, total net, prepared by / approved by);
   "New period" (month picker) for Payroll Officer with a clear `period_exists` message.
2. **Period detail:** status bar showing draft → in review → approved; table of inputs (employee, working days,
   days worked, prorated base, overtime h / pay, unpaid days / deduction, allowances, other deductions, gross,
   tax, net) with search/department filter and a totals row; right-aligned money in USD.
   - Draft (Payroll Officer): inline edit of allowances / other deductions / note with field errors (net < 0),
     "Recalculate" and "Submit for approval" (ConfirmDialog).
   - In review (HR): "Approve" (ConfirmDialog: "This locks the payroll permanently") and "Return" (Modal with
     required note). The return note is shown on the period when it is back in draft.
   - Approved: a clear locked banner with a lock icon, no edit controls anywhere; if the server still answers
     `payroll_locked`, show the message.
   - "Export CSV" for HR and Payroll Officer.
3. **Self-service › Payslips:** my approved payslips list; payslip print view (OmniTeckno logo, company,
   employee no, name, department, period, full breakdown, net pay) with "Print / Save as PDF" and a print
   stylesheet like the offer letter.
4. **Dashboards:** HR "Payroll awaiting approval" tile live; Payroll Officer tiles (current period status,
   total net); employee "Latest payslip" tile with a link.
5. Remove the S4 placeholders from navigation; HM and Employee never see the Payroll menu.

## Done when

- `npm run build` passes.
- Browser run: payroll@ creates/opens November → edits an allowance → recalculates → submits; hr@ returns it with
  a note → payroll@ fixes and resubmits → hr@ approves → locked banner, no edit controls; employee@ now sees the
  November payslip and prints it; employee@ cannot open another payslip URL (not found); manager@ has no Payroll
  menu and gets the permission page on `/payroll`; hr@horizon sees nothing from OmniTeckno. 1440 / 768 / 390 px.
- Do not commit. Stop with a manual checklist. Do not start S5.
