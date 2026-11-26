/*
 * The one place chart colours are chosen (D-59). Every Recharts chart takes its fills from here, so
 * a series or category has the same colour in every chart. Values are brand.css tokens read at
 * runtime (SVG needs real colours; no hex in components).
 *
 *  seriesColor(i)            i-th measure of a multi-series chart (fixed order, never cycled)
 *  categoryColors(domain)    stable colour per category: position in the FULL domain (e.g. every
 *                            department by id), so a filter never repaints the others
 *  statusColor(status)       status meaning (hired / rejected / exits …) keeps the status tokens
 */
export const CHART_SLOTS = 8;

function token(name) {
  if (typeof window === 'undefined' || typeof document === 'undefined') return `var(${name})`;
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return value || `var(${name})`;
}

const slotToken = (i) => (i >= 0 && i < CHART_SLOTS ? `--omni-chart-${i + 1}` : '--omni-chart-other');

export function seriesColor(index) {
  return token(slotToken(index));
}

/**
 * Map of category → colour. `domain` is the full list of categories in a stable order (ids
 * ascending, a fixed stage order …); categories past the 8th — or not in the domain — share
 * the "other" colour instead of a generated hue.
 */
export function categoryColors(domain) {
  const map = new Map();
  [...new Set(domain)].forEach((key, i) => map.set(key, token(slotToken(i))));
  const other = token('--omni-chart-other');
  return { get: (key) => map.get(key) ?? other, map };
}

const STATUS_TOKENS = {
  hired: '--omni-success',
  accepted: '--omni-success',
  hires: '--omni-success',
  rejected: '--omni-danger',
  exits: '--omni-warning',
  withdrawn: '--omni-text-muted',
};

/** Status-meaning colour, or null when the key carries no status meaning. */
export function statusColor(key) {
  return STATUS_TOKENS[key] ? token(STATUS_TOKENS[key]) : null;
}
