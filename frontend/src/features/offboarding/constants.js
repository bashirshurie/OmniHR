/** Offboarding reasons and statuses (F12, D-48); mirror backend OffboardingReason / OffboardingStatus. */
export const REASON_OPTIONS = [
  { value: 'resignation', label: 'Resignation' },
  { value: 'termination', label: 'Termination' },
  { value: 'contract_end', label: 'Contract end' },
  { value: 'other', label: 'Other' },
];

export const OFFBOARDING_STATUS_OPTIONS = [
  { value: 'initiated', label: 'In progress' },
  { value: 'completed', label: 'Completed' },
  { value: 'cancelled', label: 'Cancelled' },
];

export const reasonLabel = (value) => REASON_OPTIONS.find((o) => o.value === value)?.label ?? value;

/** Badge text: "initiated" reads as "In progress" to people. */
export const statusLabel = (value) => OFFBOARDING_STATUS_OPTIONS.find((o) => o.value === value)?.label;

/** Employees who can be offboarded (D-48): onboarding or active. */
export const OFFBOARDABLE = ['onboarding', 'active'];
