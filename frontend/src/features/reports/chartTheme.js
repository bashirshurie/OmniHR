/*
 * Chart chrome (grid, axis, tooltip) from brand.css tokens, read at runtime so the SVG gets real
 * colour values. Series / category / status fills come from chartColors.js (D-59): the categorical
 * palette --omni-chart-1…8 is validated with the dataviz palette checker (see brand.css). Every
 * chart also has a table view, and a third measure gets its own chart (never a dual axis).
 */
import { seriesColor } from './chartColors';

function token(name, fallbackVar) {
  if (typeof window === 'undefined') return `var(${name})`;
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return value || `var(${fallbackVar ?? name})`;
}

let cached = null;

export function chartTheme() {
  if (!cached) {
    cached = {
      series: [seriesColor(0), seriesColor(1)],
      grid: token('--omni-border'),
      axis: token('--omni-text-muted'),
      ink: token('--omni-ink'),
      surface: token('--omni-surface'),
      font: token('--omni-font'),
    };
  }
  return cached;
}

/** 'YYYY-MM' → 'Jan'. */
export function monthShort(key) {
  const [year, month] = key.split('-').map(Number);
  return new Date(Date.UTC(year, month - 1, 1)).toLocaleString('en-GB', { month: 'short', timeZone: 'UTC' });
}

const compact = new Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits: 1 });
export const compactNumber = (value) => compact.format(Number(value) || 0);
