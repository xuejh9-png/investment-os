/**
 * "今日需要判断" card (UI Constitution §5.1).
 *
 * The headline states the relationship between the research hypothesis and what
 * happened — it is not a news headline. Body copy is one factual sentence plus its
 * source. Actions live behind the card so it never becomes four red buttons.
 */

import { useState } from "react";
import { BookOpen, ChevronDown, ShieldQuestion } from "lucide-react";
import { cn } from "../lib/cn";
import { formatDateTime } from "../lib/format";
import type { EventReviewState, MarketEvent } from "../types";
import { EvidenceLink, LinkButton, SeverityTag, Tag } from "./ui";

const REVIEW_LABEL: Record<EventReviewState, string> = {
  unread: "待复核",
  reviewed: "已核查",
  deferred: "已暂缓",
};

export function EventCard({
  event,
  state,
  onSetState,
  onOpenResearch,
  compact,
}: {
  event: MarketEvent;
  state: EventReviewState;
  onSetState: (state: EventReviewState) => void;
  onOpenResearch: (symbol: string) => void;
  compact?: boolean;
}) {
  const [expanded, setExpanded] = useState(false);
  const severityLabel = { critical: "关键", high: "高优先级", medium: "中优先级", low: "低优先级" }[event.severity];

  return (
    <article className="rounded-card border border-line bg-surface p-3.5 transition-colors duration-150 hover:border-accent-soft">
      <div className="mb-1.5 flex flex-wrap items-center gap-2">
        <Tag tone="neutral" title={event.symbol}>
          {event.symbol}
        </Tag>
        <Tag tone="neutral">{event.event_type}</Tag>
        <SeverityTag severity={event.severity} />
        <Tag tone={state === "unread" ? "warn" : "ok"}>{REVIEW_LABEL[state]}</Tag>
        <span className="ml-auto text-2xs text-text-muted">
          {formatDateTime(event.published_at ?? event.collected_at)}
        </span>
      </div>

      <h3 className="text-base font-semibold leading-[21px] text-text">{event.title}</h3>

      <p className="mt-1.5 text-sm leading-[20px] text-text-secondary">
        <span className="font-medium text-text-muted">事实：</span>
        {event.fact}
      </p>

      {!compact && event.thesis_impact ? (
        <p className="mt-1.5 text-sm leading-[20px] text-text-secondary">
          <span className="font-medium text-text-muted">对原假设的影响：</span>
          {event.thesis_impact}
        </p>
      ) : null}

      <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1.5">
        <span className="text-2xs text-text-muted">
          证据：
          {event.evidence.length === 0 ? (
            <span className="text-warn">未取得原文，因此不作为「已核实事实」</span>
          ) : (
            <span>{event.evidence[0].source_name}</span>
          )}
        </span>
        <EvidenceLink url={event.evidence[0]?.url ?? null} label="原文" missingLabel="无原文链接" />
        <LinkButton
          onClick={() => onOpenResearch(event.thesis_symbol ?? event.symbol)}
          className="ml-auto"
        >
          <BookOpen size={13} /> 查看研究上下文 →
        </LinkButton>
      </div>

      {!compact ? (
        <>
          <button
            type="button"
            onClick={() => setExpanded(!expanded)}
            aria-expanded={expanded}
            className={cn(
              "mt-2 flex items-center gap-1 text-sm text-text-muted transition-colors duration-150 hover:text-text-secondary",
            )}
          >
            <ChevronDown size={13} className={cn("transition-transform duration-150", expanded && "rotate-180")} />
            {expanded ? "收起待核实问题与处理" : `展开待核实问题（${event.open_questions.length}）`}
          </button>

          {expanded ? (
            <div className="mt-2.5 space-y-3 border-t border-line pt-2.5">
              <div>
                <div className="mb-1 flex items-center gap-1.5 text-sm font-semibold text-text">
                  <ShieldQuestion size={13} /> 待核实问题（不是「建议关注」）
                </div>
                <ul className="list-disc space-y-0.5 pl-4 text-sm text-text-secondary">
                  {event.open_questions.map((q) => (
                    <li key={q}>{q}</li>
                  ))}
                </ul>
              </div>

              {event.inference ? (
                <div className="grid gap-2.5 sm:grid-cols-2">
                  <div>
                    <div className="mb-1 text-sm font-semibold text-text">反方观点</div>
                    <ul className="list-disc space-y-0.5 pl-4 text-sm text-text-secondary">
                      {event.inference.counterarguments.map((c) => (
                        <li key={c}>{c}</li>
                      ))}
                    </ul>
                  </div>
                  <div>
                    <div className="mb-1 text-sm font-semibold text-text">未知信息</div>
                    <ul className="list-disc space-y-0.5 pl-4 text-sm text-text-secondary">
                      {event.inference.unknowns.map((u) => (
                        <li key={u}>{u}</li>
                      ))}
                    </ul>
                  </div>
                </div>
              ) : null}

              {event.inference?.thesis_change ? (
                <div className="rounded-control border border-line bg-surface-2 p-2.5 text-sm">
                  <div className="mb-1 font-semibold text-text">研究假设变动对照</div>
                  <div className="text-text-secondary">
                    <div>原观点：{event.inference.thesis_change.prior_version}</div>
                    <div>变化变量：{event.inference.thesis_change.changed_variable}</div>
                    <div>
                      评估：
                      <Tag tone="warn" className="ml-1">
                        待人工确认
                      </Tag>
                      {event.inference.thesis_change.assessment}
                    </div>
                  </div>
                  <p className="mt-1.5 text-2xs text-text-muted">
                    AI 输出为草稿（draft_needs_review），未经你批准不会覆盖已审核研究观点。
                  </p>
                </div>
              ) : null}

              <div className="flex flex-wrap items-center gap-2">
                <span className="text-2xs text-text-muted">处理：</span>
                <button
                  type="button"
                  onClick={() => onSetState("reviewed")}
                  className={cn(
                    "rounded-control border border-line px-2 py-1 text-sm transition-colors duration-150 hover:bg-hover",
                    state === "reviewed" && "border-ok-soft bg-ok-bg text-ok",
                  )}
                >
                  标记已核查
                </button>
                <button
                  type="button"
                  onClick={() => onSetState("deferred")}
                  className={cn(
                    "rounded-control border border-line px-2 py-1 text-sm transition-colors duration-150 hover:bg-hover",
                    state === "deferred" && "border-warn-soft bg-warn-bg text-warn",
                  )}
                >
                  暂缓
                </button>
                <button
                  type="button"
                  onClick={() => onSetState("unread")}
                  className="rounded-control border border-line px-2 py-1 text-sm text-text-muted transition-colors duration-150 hover:bg-hover"
                >
                  重置为待复核
                </button>
              </div>
            </div>
          ) : null}
        </>
      ) : (
        <div className="mt-2 text-2xs text-text-muted">{severityLabel} · 低优先级条目默认折叠</div>
      )}
    </article>
  );
}
