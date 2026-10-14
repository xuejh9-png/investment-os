/**
 * Right-hand drawers: notifications, and the security detail panel.
 *
 * Both open over the content without navigating away, so the user keeps their place
 * (UI-08: "进入详情或打开侧边抽屉；能继续导航、返回列表").
 */

import { useEffect } from "react";
import { ArrowUpRight, BookOpen, ExternalLink, ShieldAlert, X } from "lucide-react";
import { cn } from "../lib/cn";
import { useApp } from "../state/app";
import { api } from "../api/client";
import { formatDateTime } from "../lib/format";
import { Tag, DataSourceBadge, ProvenanceChip, ReliabilityChip, LinkButton } from "./ui";
import type { Route } from "../router";

function DrawerShell({
  open,
  onClose,
  title,
  subtitle,
  children,
  labelledBy,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  subtitle?: string;
  children: React.ReactNode;
  labelledBy: string;
}) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-[55] flex justify-end">
      <div className="flex-1 bg-black/20" onMouseDown={onClose} aria-hidden="true" />
      <aside
        role="dialog"
        aria-modal="true"
        aria-labelledby={labelledBy}
        className="flex h-full w-[min(452px,92vw)] flex-col border-l border-line bg-surface shadow-pop"
      >
        <div className="flex shrink-0 items-start justify-between gap-3 border-b border-line px-4 py-3.5">
          <div className="min-w-0">
            <h2 id={labelledBy} className="truncate text-md font-semibold text-text">
              {title}
            </h2>
            {subtitle ? <p className="mt-0.5 text-sm text-text-muted">{subtitle}</p> : null}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="关闭"
            className="grid h-[26px] w-[26px] shrink-0 place-items-center rounded-control text-text-muted transition-colors duration-150 hover:bg-hover hover:text-text-secondary"
          >
            <X size={16} strokeWidth={1.9} />
          </button>
        </div>
        <div className="flex-1 overflow-y-auto scroll-quiet px-4 py-3.5">{children}</div>
      </aside>
    </div>
  );
}

/* ------------------------------------------------------------------ notifications */

export function NotificationDrawer({ navigate }: { navigate: (route: Route) => void }) {
  const { notificationsOpen, setNotificationsOpen, data, unreadNotificationCount, markNotificationRead, isNotificationRead } = useApp();
  const isDemoMode = api.mode === "design_fixture";

  const levels: { level: 1 | 2 | 3; title: string; hint: string }[] = [
    { level: 1, title: "需要处理", hint: "关键假设失效或重大披露" },
    { level: 2, title: "每日摘要", hint: "一天一次，不重复弹窗" },
    { level: 3, title: "仅留档", hint: "不打扰，可回溯" },
  ];

  const total = unreadNotificationCount;

  return (
    <DrawerShell
      open={notificationsOpen}
      onClose={() => setNotificationsOpen(false)}
      labelledBy="notifications-title"
      title="通知"
      subtitle={`${total} 条未处理 · 按重要性排序，不是持续弹窗`}
    >
      <div className="mb-3 flex items-center gap-2">
        <DataSourceBadge />
      </div>

      {levels.map((group) => {
        const items = data.notifications.filter((n) => n.level === group.level);
        if (items.length === 0) return null;
        return (
          <section key={group.level} className="mb-4">
            <div className="mb-1.5 flex items-baseline justify-between">
              <h3 className="text-sm font-semibold text-text">{group.title}</h3>
              <span className="text-2xs text-text-muted">{group.hint}</span>
            </div>
            <div className="flex flex-col gap-1.5">
              {items.map((n) => {
                const isRead = isNotificationRead(n.id) || n.review_state === "reviewed";
                return (
                  <div
                    key={n.id}
                    className={cn(
                      "rounded-card border border-line p-2.5 transition-colors duration-150",
                      isRead ? "bg-surface-2" : "bg-surface",
                    )}
                  >
                    <div className="flex items-start gap-2">
                      <span
                        className={cn(
                          "mt-[6px] h-1.5 w-1.5 shrink-0 rounded-full",
                          n.level === 1 ? "bg-warn" : n.level === 2 ? "bg-accent" : "bg-line",
                        )}
                      />
                      <div className="min-w-0 flex-1">
                        <div className={cn("text-base", isRead ? "text-text-secondary" : "font-semibold text-text")}>
                          {n.title}
                        </div>
                        <p className="mt-0.5 text-sm leading-[19px] text-text-muted">{n.detail}</p>
                        <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-2xs text-text-muted">
                          <span>{formatDateTime(n.created_at)}</span>
                          {n.symbol ? <span className="font-mono">{n.symbol}</span> : null}
                          {isRead ? <span>已读</span> : <span className="text-warn">未读</span>}
                        </div>
                        <div className="mt-2 flex flex-wrap items-center gap-3">
                          {n.symbol ? (
                            <LinkButton
                              onClick={() => {
                                markNotificationRead(n.id);
                                navigate({ name: "research", symbol: n.symbol as string });
                                setNotificationsOpen(false);
                              }}
                            >
                              <BookOpen size={13} /> 打开研究上下文
                            </LinkButton>
                          ) : null}
                          {n.source_url ? (
                            <a
                              href={n.source_url}
                              target="_blank"
                              rel="noreferrer noopener"
                              className="inline-flex items-center gap-1 text-sm font-medium text-accent hover:opacity-75"
                            >
                              <ExternalLink size={13} /> 查看证据来源
                            </a>
                          ) : (
                            <span className="text-2xs text-warn">该通知没有可打开的原文来源</span>
                          )}
                          {!isRead ? (
                            <button
                              type="button"
                              onClick={() => markNotificationRead(n.id)}
                              className="text-sm text-text-muted transition-colors duration-150 hover:text-text-secondary"
                            >
                              标记已读
                            </button>
                          ) : null}
                        </div>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </section>
        );
      })}

      <p className="mt-2 rounded-card border border-line bg-surface-2 p-2.5 text-2xs leading-[16px] text-text-muted">
        {isDemoMode
          ? "设计说明：点击通知会打开含证据来源与上下文的详情抽屉，而不是直接跳到一个结论页面。同一公告重复抓取不会产生第二条通知。"
          : "点击通知会打开含来源与上下文的详情，而不是直接跳到一个结论。同一条公告重复抓取不会重复提醒。"}
      </p>
    </DrawerShell>
  );
}

/* ------------------------------------------------------------------ security detail */

export function SecurityDrawer({ navigate }: { navigate: (route: Route) => void }) {
  const { detailSymbol, openDetail, data } = useApp();
  if (!detailSymbol) return null;

  const holding = data.holdings.find((h) => h.symbol === detailSymbol);
  const watch = data.watchlist.find((w) => w.symbol === detailSymbol);
  const research = data.research[detailSymbol];
  const symbol = detailSymbol;

  if (!holding && !watch && !research) {
    return (
      <DrawerShell open onClose={() => openDetail(null)} labelledBy="security-title" title={`${symbol} 详情`}>
        <p className="text-sm text-text-muted">该标的暂无已核实数据。缺少数据不等于安全，也不等于 0。</p>
      </DrawerShell>
    );
  }

  const name = holding?.name ?? watch?.name ?? research?.name ?? symbol;

  return (
    <DrawerShell
      open
      onClose={() => openDetail(null)}
      labelledBy="security-title"
      title={name}
      subtitle={`${symbol} · ${holding ? "持仓" : "自选"}${holding?.asset_type === "etf" || research?.asset_type === "etf" ? " · ETF" : " · 股票"}`}
    >
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <DataSourceBadge />
        {holding?.needs_reconciliation ? (
          <Tag tone="warn">
            <ShieldAlert size={11} /> 需核账
          </Tag>
        ) : null}
      </div>

      {holding ? (
        <section className="mb-4">
          <h3 className="mb-2 text-sm font-semibold text-text">持仓与报价</h3>
          <dl className="grid grid-cols-2 gap-x-3 gap-y-2 text-base">
            <div>
              <dt className="text-2xs text-text-muted">历史数量</dt>
              <dd className="metric">{holding.quantity.toLocaleString("zh-CN")}</dd>
            </div>
            <div>
              <dt className="text-2xs text-text-muted">最新合格报价</dt>
              <dd className="metric">
                {holding.mark_price === null ? (
                  <span className="text-warn">不可用</span>
                ) : (
                  <>
                    {holding.mark_price.toFixed(4)}
                    <span className="ml-1.5 text-2xs text-text-muted">{holding.mark_price_date ?? ""}</span>
                  </>
                )}
              </dd>
            </div>
            <div>
              <dt className="text-2xs text-text-muted">平均成本</dt>
              <dd className="metric">
                {holding.average_cost === null ? (
                  <span className="text-warn">不可计算</span>
                ) : (
                  holding.average_cost.toFixed(4)
                )}
                {holding.cost_is_derived ? <span className="ml-1.5 text-2xs text-warn">推导值</span> : null}
              </dd>
            </div>
            <div>
              <dt className="text-2xs text-text-muted">市值 / 未实现盈亏</dt>
              <dd className="metric">
                {holding.market_value === null ? (
                  <span className="text-warn">缺失</span>
                ) : (
                  `¥${holding.market_value.toLocaleString("zh-CN", { minimumFractionDigits: 2 })}`
                )}
              </dd>
            </div>
          </dl>

          <div className="mt-2.5 space-y-1.5 rounded-card border border-line bg-surface-2 p-2.5">
            <div className="flex items-start gap-2">
              <span className="w-[64px] shrink-0 text-2xs text-text-muted">报价来源</span>
              <span className="min-w-0 flex-1">
                <ReliabilityChip value={holding.stale ? "stale" : holding.mark_price === null ? "unavailable" : "unverified"} />
                <ProvenanceChip provenance={holding.quote_provenance} className="mt-0.5" />
              </span>
            </div>
            <div className="flex items-start gap-2">
              <span className="w-[64px] shrink-0 text-2xs text-text-muted">成本来源</span>
              <span className="min-w-0 flex-1">
                <ProvenanceChip provenance={holding.cost_provenance} />
              </span>
            </div>
          </div>

          <p className="mt-2 text-2xs leading-[16px] text-text-muted">
            截图持仓不等于券商实时账户。系统必须先核对数量、费用、公司行为与当前交易日行情，才能给出损益结论。
          </p>
        </section>
      ) : null}

      {research?.etf_template ? (
        <section className="mb-4">
          <h3 className="mb-2 text-sm font-semibold text-text">ETF 研究模板（指数 / 溢折价 / 流动性）</h3>
          <dl className="space-y-1.5 text-base">
            {(
              [
                ["跟踪指数", research.etf_template.tracked_index],
                ["前十大成分占比", research.etf_template.top10_weight],
                ["溢折价", research.etf_template.premium_discount],
                ["流动性", research.etf_template.liquidity],
                ["管理费", research.etf_template.management_fee],
                ["重叠度", research.etf_template.overlap_note],
              ] as const
            ).map(([label, value]) => (
              <div key={label} className="flex items-baseline justify-between gap-3">
                <dt className="shrink-0 text-sm text-text-muted">{label}</dt>
                <dd className="text-right text-text-secondary">{value}</dd>
              </div>
            ))}
          </dl>
          <p className="mt-2 text-2xs leading-[16px] text-text-muted">
            ETF 不适用非金融企业的净现金 / PB 资产折价框架，因此这里不会出现三情景目标价。
          </p>
        </section>
      ) : null}

      <section className="mb-4">
        <h3 className="mb-2 text-sm font-semibold text-text">研究状态</h3>
        <div className="flex flex-wrap items-center gap-2">
          <Tag tone="accent">{research?.research_state ?? watch?.research_state ?? "undiscovered"}</Tag>
          {research?.last_analysis_at ? (
            <span className="text-2xs text-text-muted">最后分析 {formatDateTime(research.last_analysis_at)}</span>
          ) : (
            <span className="text-2xs text-text-muted">尚未进行深度研究</span>
          )}
        </div>
      </section>

      <div className="flex flex-wrap items-center gap-3 border-t border-line pt-3">
        {research ? (
          <LinkButton
            onClick={() => {
              navigate({ name: "research", symbol });
              openDetail(null);
            }}
          >
            <BookOpen size={13} /> 打开完整研究工作台
          </LinkButton>
        ) : (
          <span className="text-sm text-text-muted">该标的尚无研究卡；可在「研究」页新建。</span>
        )}
        <LinkButton onClick={() => openDetail(null)} className="text-text-muted">
          <ArrowUpRight size={13} /> 返回列表
        </LinkButton>
      </div>
    </DrawerShell>
  );
}
