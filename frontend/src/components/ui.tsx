/**
 * Shared primitives. Deliberately small: a tag, a provenance chip, a metric tile, a
 * section header, a quiet table shell. Nothing here invents a layout the pages then
 * have to fight.
 */

import type { ReactNode } from "react";
import { AlertTriangle, CheckCircle2, CircleDashed, ExternalLink, Info, XCircle } from "lucide-react";
import { cn } from "../lib/cn";
import { formatDateTime, EM_DASH } from "../lib/format";
import { api } from "../api/client";
import type { Provenance, Reliability } from "../types";

/* ------------------------------------------------------------------ card */

export function Card({
  className,
  children,
  as: As = "section",
}: {
  className?: string;
  children: ReactNode;
  as?: "section" | "div" | "aside";
}) {
  return <As className={cn("card", className)}>{children}</As>;
}

export function SectionHeader({
  title,
  hint,
  right,
  className,
  icon,
}: {
  title: ReactNode;
  hint?: ReactNode;
  right?: ReactNode;
  className?: string;
  /** Optional leading glyph; purely decorative, keeps the heading row compact. */
  icon?: ReactNode;
}) {
  return (
    <div className={cn("mb-3 flex items-end justify-between gap-4", className)}>
      <div className="min-w-0">
        <h2 className="flex items-center gap-1.5 text-md font-semibold tracking-[-0.01em] text-text">
          {icon ? <span className="text-text-muted">{icon}</span> : null}
          {title}
        </h2>
        {hint ? <p className="mt-0.5 text-sm text-text-muted">{hint}</p> : null}
      </div>
      {right ? <div className="shrink-0 text-sm text-text-muted">{right}</div> : null}
    </div>
  );
}

/* ------------------------------------------------------------------ tag */

export type TagTone = "neutral" | "warn" | "ok" | "accent";

const TAG_TONES: Record<TagTone, string> = {
  neutral: "border-line bg-surface-2 text-text-secondary",
  warn: "border-transparent bg-warn-bg text-warn",
  ok: "border-transparent bg-ok-bg text-ok",
  accent: "border-transparent bg-accent-bg text-accent",
};

export function Tag({
  tone = "neutral",
  children,
  className,
  title,
}: {
  tone?: TagTone;
  children: ReactNode;
  className?: string;
  title?: string;
}) {
  return (
    <span
      title={title}
      className={cn(
        "inline-flex items-center gap-1 rounded-[5px] border px-1.5 py-[1px] text-2xs font-medium leading-[16px] whitespace-nowrap",
        TAG_TONES[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}

export function SeverityTag({ severity }: { severity: "critical" | "high" | "medium" | "low" }) {
  const map = {
    critical: { tone: "warn" as TagTone, label: "关键" },
    high: { tone: "warn" as TagTone, label: "高优先级" },
    medium: { tone: "neutral" as TagTone, label: "中优先级" },
    low: { tone: "neutral" as TagTone, label: "低优先级" },
  }[severity];
  return <Tag tone={map.tone}>{map.label}</Tag>;
}

/* ------------------------------------------------------------------ demo badge */

/** Persistent, unmistakable "this is not real data" marker (04 §7). */
export function DemoBadge({ className, label = "设计演示 · 非真实数据" }: { className?: string; label?: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-[5px] border border-warn-soft bg-warn-bg px-1.5 py-[1px] text-2xs font-semibold tracking-wide text-warn",
        className,
      )}
    >
      <CircleDashed size={11} strokeWidth={2} />
      {label}
    </span>
  );
}

/* ------------------------------------------------------------------ data source marker */

/**
 * Says where the numbers on screen came from.
 *
 * The design prototype must be loudly labelled as demo. A desktop build reading the real
 * ledger must NOT carry that label — and when the local service is down it must say so,
 * rather than looking like a demo.
 */
export function DataSourceBadge({ className }: { className?: string }) {
  if (api.mode === "live_backend") {
    return (
      <Tag tone="ok" className={className}>
        本机账本 · 非演示数据
      </Tag>
    );
  }
  if (api.mode === "backend_unavailable") {
    return (
      <Tag tone="warn" className={className}>
        本地账本未连接
      </Tag>
    );
  }
  return <DemoBadge className={className} />;
}

/* ------------------------------------------------------------------ provenance */

/**
 * Every number the user might act on shows where it came from. `is_demo` renders inline
 * so a demo value can never be mistaken for a reconciled one.
 */
export function ProvenanceChip({
  provenance,
  showAsOf = true,
  className,
}: {
  provenance: Provenance;
  showAsOf?: boolean;
  className?: string;
}) {
  return (
    <span className={cn("inline-flex flex-wrap items-center gap-x-1.5 gap-y-0.5 text-2xs text-text-muted", className)}>
      <span>来源：{provenance.label}</span>
      {showAsOf ? <span>· {provenance.as_of ? formatDateTime(provenance.as_of) : `时点${EM_DASH}`}</span> : null}
      {provenance.is_demo ? <Tag tone="warn">演示</Tag> : null}
    </span>
  );
}

/* ------------------------------------------------------------------ reliability dot */

const RELIABILITY_META: Record<Reliability, { tone: string; label: string; Icon: typeof Info }> = {
  verified: { tone: "text-ok", label: "已核实", Icon: CheckCircle2 },
  unverified: { tone: "text-text-muted", label: "待核实", Icon: Info },
  stale: { tone: "text-warn", label: "已过期", Icon: AlertTriangle },
  unavailable: { tone: "text-text-muted", label: "不可用", Icon: CircleDashed },
  failed: { tone: "text-warn", label: "失败", Icon: XCircle },
};

export function ReliabilityChip({ value, className }: { value: Reliability; className?: string }) {
  const meta = RELIABILITY_META[value];
  return (
    <span className={cn("inline-flex items-center gap-1 text-2xs font-medium", meta.tone, className)}>
      <meta.Icon size={12} strokeWidth={2} />
      {meta.label}
    </span>
  );
}

/* ------------------------------------------------------------------ metric tile */

export function MetricTile({
  title,
  value,
  reason,
  provenance,
  tone,
  className,
}: {
  title: string;
  value: ReactNode;
  /** Chinese explanation shown whenever the value is unknown or not computable. */
  reason?: string;
  provenance?: Provenance;
  tone?: "warn" | "ok";
  className?: string;
}) {
  return (
    <Card className={cn("flex flex-col gap-1 p-3.5", className)} as="div">
      <div className="text-sm text-text-muted">{title}</div>
      <div className={cn("metric text-xl font-semibold tracking-[-0.02em]", tone === "warn" && "text-warn", tone === "ok" && "text-ok")}>
        {value}
      </div>
      {reason ? <div className="text-2xs leading-[15px] text-text-muted">{reason}</div> : null}
      {provenance ? <ProvenanceChip provenance={provenance} className="mt-0.5" /> : null}
    </Card>
  );
}

/* ------------------------------------------------------------------ status bar */

export function StatusBar({
  tone,
  title,
  children,
  right,
}: {
  tone: "warn" | "ok" | "info";
  title: ReactNode;
  children?: ReactNode;
  right?: ReactNode;
}) {
  const dot = tone === "warn" ? "bg-warn" : tone === "ok" ? "bg-ok" : "bg-text-muted";
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 rounded-card border border-line bg-surface-2 px-3 py-2">
      <div className="flex min-w-0 items-start gap-2">
        <span className={cn("mt-[7px] h-1.5 w-1.5 shrink-0 rounded-full", dot)} />
        <div className="min-w-0 text-sm">
          <span className="font-semibold text-text">{title}</span>
          {children ? <span className="ml-1 text-text-muted">{children}</span> : null}
        </div>
      </div>
      {right ? <div className="shrink-0 text-2xs text-text-muted">{right}</div> : null}
    </div>
  );
}

/* ------------------------------------------------------------------ table shell */

export function TableShell({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div className={cn("overflow-x-auto rounded-card border border-line bg-surface", className)}>
      <table className="w-full min-w-[720px] border-collapse text-base">{children}</table>
    </div>
  );
}

export function Th({
  children,
  align = "left",
  className,
}: {
  children: ReactNode;
  align?: "left" | "right";
  className?: string;
}) {
  return (
    <th
      className={cn(
        "border-b border-line px-3 py-2 text-sm font-semibold text-text-muted",
        align === "right" ? "text-right" : "text-left",
        className,
      )}
      scope="col"
    >
      {children}
    </th>
  );
}

export function Td({
  children,
  align = "left",
  className,
  colSpan,
}: {
  children: ReactNode;
  align?: "left" | "right";
  className?: string;
  colSpan?: number;
}) {
  return (
    <td
      colSpan={colSpan}
      className={cn("border-b border-line px-3 py-2.5 align-middle text-text", align === "right" && "text-right", className)}
    >
      {children}
    </td>
  );
}

/* ------------------------------------------------------------------ empty state */

export function EmptyState({ title, hint, icon }: { title: ReactNode; hint?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-1.5 rounded-card border border-dashed border-line px-6 py-10 text-center">
      {icon ? <div className="text-text-muted">{icon}</div> : null}
      <div className="text-base font-medium text-text">{title}</div>
      {hint ? <div className="max-w-[520px] text-sm text-text-muted">{hint}</div> : null}
    </div>
  );
}

/* ------------------------------------------------------------------ evidence link */

/**
 * A source link that is either real or not a link at all.
 *
 * Rule (PRD §1.2 / 05 §RESEARCH-10): an event may only be presented as a "verified fact"
 * when it has an original source, and the UI must never emit a URL that cannot be opened.
 * When `url` is null we render plain non-clickable text explaining why, so the user is
 * never sent to a dead end.
 */
export function EvidenceLink({
  url,
  label = "查看原文",
  missingLabel = "未取得原文，因此不作为「已核实事实」",
  className,
}: {
  url: string | null;
  label?: string;
  missingLabel?: string;
  className?: string;
}) {
  if (!url) {
    return <span className={cn("text-2xs text-warn", className)}>{missingLabel}</span>;
  }
  const external = /^https?:\/\//i.test(url);
  return (
    <a
      href={url}
      target="_blank"
      rel={external ? "noreferrer noopener" : undefined}
      className={cn("inline-flex items-center gap-1 text-sm font-medium text-accent hover:opacity-75", className)}
    >
      <ExternalLink size={12} />
      {label}
    </a>
  );
}

/* ------------------------------------------------------------------ quiet link button */

export function LinkButton({
  children,
  onClick,
  className,
  ariaLabel,
}: {
  children: ReactNode;
  onClick?: () => void;
  className?: string;
  ariaLabel?: string;
}) {
  return (
    <button
      type="button"
      aria-label={ariaLabel}
      onClick={onClick}
      className={cn(
        "inline-flex items-center gap-1 text-sm font-medium text-accent transition-opacity duration-150 hover:opacity-75",
        className,
      )}
    >
      {children}
    </button>
  );
}
