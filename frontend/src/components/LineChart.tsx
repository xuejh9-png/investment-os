/**
 * Dependency-free line chart.
 *
 * The project ships no chart library on purpose (bundle size, and the prototype must open
 * over file://). Everything here is plain SVG with theme CSS variables, so light/dark both
 * read correctly. Series are normalised to a common baseline before plotting: research
 * curves are compared by shape and relative return, never by absolute yuan.
 */

import { useMemo } from "react";
import { cn } from "../lib/cn";

export interface ChartSeries {
  label: string;
  color: string;
  points: { date: string; value: number }[];
  dashed?: boolean;
  area?: boolean;
}

const W = 1000;
const PAD = 14;

function downsample<T>(items: T[], maxPoints = 260): T[] {
  if (items.length <= maxPoints) return items;
  const step = (items.length - 1) / (maxPoints - 1);
  return Array.from({ length: maxPoints }, (_, i) => items[Math.round(i * step)]);
}

export function LineChart({
  series,
  height = 240,
  format = (v: number) => `${v.toFixed(0)}`,
  showLegend = true,
  className,
}: {
  series: ChartSeries[];
  height?: number;
  format?: (value: number) => string;
  showLegend?: boolean;
  className?: string;
}) {
  const prepared = useMemo(() => {
    const cleaned = series
      .map((s) => ({ ...s, points: downsample(s.points.filter((p) => Number.isFinite(p.value))) }))
      .filter((s) => s.points.length > 1);
    if (!cleaned.length) return null;
    const all = cleaned.flatMap((s) => s.points.map((p) => p.value));
    const min = Math.min(...all);
    const max = Math.max(...all);
    const span = max - min || 1;
    const y = (value: number) => height - PAD - ((value - min) / span) * (height - PAD * 2);
    const paths = cleaned.map((s) => {
      const n = s.points.length;
      const x = (i: number) => PAD + (i / (n - 1)) * (W - PAD * 2);
      const line = s.points
        .map((p, i) => `${i === 0 ? "M" : "L"}${x(i).toFixed(1)} ${y(p.value).toFixed(1)}`)
        .join(" ");
      const area = `${line} L${x(n - 1).toFixed(1)} ${height - PAD} L${x(0).toFixed(1)} ${height - PAD} Z`;
      return { ...s, line, area };
    });
    return { paths, min, max, y };
  }, [series, height]);

  if (!prepared) {
    return (
      <div
        className={cn("grid place-items-center rounded-card border border-line bg-surface-2 text-sm text-text-muted", className)}
        style={{ height }}
      >
        暂无可绘制的数据
      </div>
    );
  }

  return (
    <div className={className}>
      <svg viewBox={`0 0 ${W} ${height}`} width="100%" height={height} role="img" aria-label="净值曲线">
        {[0.25, 0.5, 0.75].map((ratio) => (
          <line
            key={ratio}
            x1={PAD}
            x2={W - PAD}
            y1={PAD + ratio * (height - PAD * 2)}
            y2={PAD + ratio * (height - PAD * 2)}
            stroke="var(--grid)"
            strokeWidth={1}
          />
        ))}
        {prepared.paths.map((s) => (
          <g key={s.label}>
            {s.area ? <path d={s.area} fill={s.color} opacity={0.08} /> : null}
            <path
              d={s.line}
              fill="none"
              stroke={s.color}
              strokeWidth={1.6}
              strokeDasharray={s.dashed ? "5 4" : undefined}
              strokeLinejoin="round"
              strokeLinecap="round"
            />
          </g>
        ))}
      </svg>
      {showLegend ? (
        <div className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-text-muted">
          {prepared.paths.map((s) => (
            <span key={s.label} className="inline-flex items-center gap-1.5">
              <span className="inline-block h-[2px] w-3 rounded" style={{ background: s.color }} />
              {s.label}
              <span className="tabular-nums text-text-secondary">{format(s.points[s.points.length - 1].value)}</span>
            </span>
          ))}
          <span className="ml-auto tabular-nums">
            {prepared.min.toFixed(1)} – {prepared.max.toFixed(1)}
          </span>
        </div>
      ) : null}
    </div>
  );
}

/** Compute a drawdown series (percent below running peak) from an equity curve. */
export function drawdownSeries(points: { date: string; value: number }[]): { date: string; value: number }[] {
  let peak = 0;
  return points.map((p) => {
    peak = Math.max(peak, p.value);
    const dd = peak > 0 ? (p.value / peak - 1) * 100 : 0;
    return { date: p.date, value: dd };
  });
}
