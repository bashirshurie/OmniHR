import { describe, expect, it } from 'vitest';
import { categoryColors, seriesColor, statusColor } from './chartColors';

// jsdom has no brand.css, so tokens resolve to var(--…) — enough to check which token is used.
describe('chart colours (D-59)', () => {
  it('series use the palette in fixed order, past 8 the "other" colour', () => {
    expect(seriesColor(0)).toBe('var(--omni-chart-1)');
    expect(seriesColor(7)).toBe('var(--omni-chart-8)');
    expect(seriesColor(8)).toBe('var(--omni-chart-other)');
  });

  it('a category keeps its colour whatever subset a chart shows', () => {
    const colors = categoryColors(['Engineering', 'Finance', 'Sales']);
    expect(colors.get('Finance')).toBe('var(--omni-chart-2)');
    expect(categoryColors(['Engineering', 'Finance', 'Sales', 'HR']).get('Finance')).toBe(colors.get('Finance'));
    expect(colors.get('Unknown')).toBe('var(--omni-chart-other)');
  });

  it('status meaning keeps the status tokens', () => {
    expect(statusColor('hired')).toBe('var(--omni-success)');
    expect(statusColor('rejected')).toBe('var(--omni-danger)');
    expect(statusColor('screening')).toBeNull();
  });
});
