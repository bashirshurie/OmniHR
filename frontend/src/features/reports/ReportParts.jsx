import { Bar, BarChart, CartesianGrid, Cell, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import Button from '../../components/ui/Button';
import Card from '../../components/ui/Card';
import EmptyState from '../../components/ui/EmptyState';
import { cx } from '../../lib/cx';
import { chartTheme } from './chartTheme';
import { downloadCsv } from './csv';

/** A report block: title, a short "what this shows" line, optional CSV export, content. */
export function ReportSection({ title, about, csv, children, className }) {
  return (
    <Card
      title={title}
      className={className}
      actions={
        csv &&
        csv.rows.length > 0 && (
          <Button size="sm" variant="secondary" onClick={() => downloadCsv(csv.filename, csv.columns, csv.rows)}>
            Export CSV
          </Button>
        )
      }
    >
      {about && <p className="-mt-1 mb-4 text-sm text-muted">{about}</p>}
      {children}
    </Card>
  );
}

/**
 * Plain table for report rows. columns: [{ key, header, render?, numeric? }].
 * `footer` = a totals row (same keys).
 */
export function ReportTable({ caption, columns, rows, footer, rowKey = (row, i) => i }) {
  if (!rows.length) return <p className="text-sm text-muted">No rows for this selection.</p>;
  const show = (column, row) => (column.render ? column.render(row) : row[column.key]);
  return (
    <div className="-mx-5 overflow-x-auto">
      <table className="min-w-full text-left text-sm">
        <caption className="sr-only">{caption}</caption>
        <thead className="bg-canvas text-xs font-semibold uppercase tracking-wide text-muted">
          <tr>
            {columns.map((c) => (
              <th key={c.key} scope="col" className={cx('whitespace-nowrap px-5 py-2.5', c.numeric && 'text-right', c.className)}>
                {c.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {rows.map((row, i) => (
            <tr key={rowKey(row, i)}>
              {columns.map((c) => (
                <td key={c.key} className={cx('px-5 py-2.5 text-ink', c.numeric && 'text-right tabular-nums', c.className)}>
                  {show(c, row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
        {footer && (
          <tfoot className="border-t-2 border-line font-semibold">
            <tr>
              {columns.map((c) => (
                <td key={c.key} className={cx('px-5 py-2.5 text-ink', c.numeric && 'text-right tabular-nums', c.className)}>
                  {footer[c.key] ?? ''}
                </td>
              ))}
            </tr>
          </tfoot>
        )}
      </table>
    </div>
  );
}

/**
 * Bar chart with the chart palette (chartColors.js, D-59). Hover tooltip, a legend for two series,
 * recessive grid, 4px rounded data ends, a 2px gap between bars, and a "Show as table" view
 * underneath (identity and values never depend on colour alone).
 *
 * series: [{ key, label, color? }] — color overrides the i-th palette colour (e.g. a status token).
 * colorOf(row): single series only — one colour per category (stable via categoryColors), the
 * category is named on the axis so no legend is needed.
 * format(value) for axis / tooltip / table · xFormat(category).
 * layout 'vertical' = horizontal bars (long category names, funnels).
 */
export function BarChartBox({ data, xKey, xLabel, xFormat = (v) => v, series, format = (v) => v, axisFormat, layout = 'horizontal', height = 280, title, colorOf }) {
  const theme = chartTheme();
  const horizontalBars = layout === 'vertical';
  const tick = { fill: theme.axis, fontSize: 12 };
  const rows = data.map((row) => ({ ...row, ...Object.fromEntries(series.map((s) => [s.key, Number(row[s.key]) || 0])) }));
  const categoryAxis = { dataKey: xKey, tickFormatter: xFormat, tick, tickLine: false, axisLine: { stroke: theme.grid } };
  const valueAxis = { tickFormatter: axisFormat ?? format, tick, tickLine: false, axisLine: false, allowDecimals: false };

  return (
    <figure>
      <div style={{ height }} role="img" aria-label={`${title ?? 'Chart'}: see the table below for the values.`}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={rows}
            layout={layout}
            barGap={2}
            barCategoryGap={horizontalBars ? 6 : '20%'}
            margin={{ top: 8, right: 16, bottom: 0, left: horizontalBars ? 8 : 0 }}
          >
            <CartesianGrid stroke={theme.grid} strokeDasharray="0" vertical={horizontalBars} horizontal={!horizontalBars} />
            {horizontalBars ? (
              <>
                <XAxis type="number" {...valueAxis} />
                <YAxis type="category" width={110} {...categoryAxis} />
              </>
            ) : (
              <>
                <XAxis {...categoryAxis} />
                <YAxis width={56} {...valueAxis} />
              </>
            )}
            <Tooltip
              cursor={{ fill: theme.grid, opacity: 0.45 }}
              formatter={(value, name) => [format(value), name]}
              labelFormatter={xFormat}
              contentStyle={{
                borderRadius: 8,
                border: `1px solid ${theme.grid}`,
                background: theme.surface,
                color: theme.ink,
                fontSize: 13,
              }}
              labelStyle={{ color: theme.ink, fontWeight: 600 }}
              itemStyle={{ color: theme.ink }}
            />
            {series.length > 1 && (
              <Legend
                verticalAlign="top"
                align="right"
                iconType="square"
                height={28}
                formatter={(value) => <span style={{ color: theme.ink, fontSize: 13 }}>{value}</span>}
              />
            )}
            {series.map((s, i) => (
              <Bar
                key={s.key}
                dataKey={s.key}
                name={s.label}
                fill={s.color ?? theme.series[i]}
                radius={horizontalBars ? [0, 4, 4, 0] : [4, 4, 0, 0]}
                maxBarSize={horizontalBars ? 22 : 36}
                isAnimationActive={false}
              >
                {colorOf && series.length === 1 && rows.map((row) => <Cell key={String(row[xKey])} fill={colorOf(row)} />)}
              </Bar>
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
      <details className="mt-3 text-sm">
        <summary className="cursor-pointer text-primary hover:underline">Show as table</summary>
        <div className="mt-2">
          <ReportTable
            caption={title ?? 'Chart data'}
            rows={rows}
            columns={[
              { key: xKey, header: xLabel ?? '', render: (row) => xFormat(row[xKey]) },
              ...series.map((s) => ({ key: s.key, header: s.label, numeric: true, render: (row) => format(row[s.key]) })),
            ]}
          />
        </div>
      </details>
    </figure>
  );
}

/** Report-level empty state ("nothing for this year"). */
export function ReportEmpty({ title, description }) {
  return (
    <div className="rounded-omni-lg border border-line bg-surface">
      <EmptyState title={title} description={description} />
    </div>
  );
}

/** Loading skeleton for a report tab. */
export function ReportSkeleton() {
  return (
    <div className="space-y-4" role="status" aria-label="Loading report">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="h-28 animate-pulse rounded-omni-lg bg-surface" />
        ))}
      </div>
      <div className="h-80 animate-pulse rounded-omni-lg bg-surface" />
    </div>
  );
}

/** Grid of stat tiles. */
export function TileGrid({ children }) {
  return <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{children}</div>;
}
