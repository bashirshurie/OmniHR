/*
 * Chart colours come only from brand.css tokens (CLAUDE.md), read at runtime so the SVG gets real
 * colour values. Validated with the dataviz palette checker (light surface):
 *   series 1 --omni-blue-600 (#0077B6) · series 2 --omni-blue (#00AEFF)
 *   CVD ΔE 16.9 (deutan) / 17.8 (tritan), normal-vision ΔE 17.3 → PASS.
 *   #00AEFF is below 3:1 on white → every chart has a table view (required relief).
 *   Navy fails the lightness band / chroma floor, so charts use at most two series; a third
 *   measure gets its own single-series chart (never a dual axis).
 */
function token(name, fallbackVar) {
  if (typeof window === 'undefined') return `var(${name})`;
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return value || `var(${fallbackVar ?? name})`;
}

let cached = null;

export function chartTheme() {
  if (!cached) {
    cached = {
      series: [token('--omni-blue-600'), token('--omni-blue')],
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
