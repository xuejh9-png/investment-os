/**
 * Top toolbar. Carries context actions only — collapse, breadcrumb, search, theme,
 * notifications — plus a clearly-marked review tool used to reach every UI state.
 * It never hosts the five primary destinations (UI Constitution §4).
 */

import { useEffect, useRef, useState } from "react";
import { Bell, Check, Moon, PanelLeft, Search, SlidersHorizontal, Sun } from "lucide-react";
import { cn } from "../lib/cn";
import { useApp } from "../state/app";
import { NAV_ROUTES, type Route } from "../router";
import { SCENARIO_LABELS } from "../fixtures/demo";
import type { ScenarioKey } from "../types";
import { DemoBadge, Tag } from "./ui";
const SCENARIOS = Object.keys(SCENARIO_LABELS) as ScenarioKey[];

function routeLabel(route: Route): string {
  if (route.name === "settings") return "连接与设置";
  const found = NAV_ROUTES.find((r) => r.name === route.name);
  return found?.label ?? "今日";
}

export function Topbar({
  route,
  onOpenSearch,
}: {
  route: Route;
  onOpenSearch: () => void;
}) {
  const { resolvedTheme, toggleTheme, toggleSidebar, setNotificationsOpen, data, setScenario, scenario, backendMode } = useApp();
  const isDemo = backendMode === "design_fixture";
  const isLive = backendMode === "live_backend";
  const [reviewOpen, setReviewOpen] = useState(false);
  const reviewRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!reviewOpen) return;
    const onClick = (e: MouseEvent) => {
      if (reviewRef.current && !reviewRef.current.contains(e.target as Node)) setReviewOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setReviewOpen(false);
    };
    document.addEventListener("mousedown", onClick);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onClick);
      document.removeEventListener("keydown", onKey);
    };
  }, [reviewOpen]);

  const unread = data.notifications.filter((n) => n.review_state === "unread").length;

  return (
    <header className="flex h-topbar shrink-0 items-center justify-between gap-3 border-b border-line bg-surface px-5">
      <div className="flex min-w-0 items-center gap-2.5">
        <button
          type="button"
          onClick={toggleSidebar}
          title="折叠 / 展开侧边栏"
          aria-label="折叠或展开侧边栏"
          className="icon-btn grid h-[28px] w-[28px] place-items-center rounded-control text-text-muted transition-colors duration-150 hover:bg-hover hover:text-text-secondary"
        >
          <PanelLeft size={16} strokeWidth={1.9} />
        </button>
        <nav aria-label="面包屑" className="flex min-w-0 items-center gap-1.5 text-sm text-text-muted">
          <span className="truncate">Investment OS</span>
          <span className="text-line">›</span>
          <span className="truncate font-semibold text-text">{routeLabel(route)}</span>
          {route.name === "research" && route.symbol ? (
            <>
              <span className="text-line">›</span>
              <span className="truncate font-medium text-text-secondary">{route.symbol}</span>
            </>
          ) : null}
        </nav>
      </div>

      <div className="flex shrink-0 items-center gap-1.5">
        {isLive ? (
          <Tag tone="ok" className="mr-1 hidden sm:inline-flex" title={`数据来源：本机 SQLite 账本（${data.health.trading_day}）`}>
            本地账本已连接
          </Tag>
        ) : isDemo ? (
          <DemoBadge className="mr-1 hidden sm:inline-flex" />
        ) : (
          <Tag tone="warn" className="mr-1 hidden sm:inline-flex">本地账本未连接</Tag>
        )}

        {isDemo ? (
          <div className="relative" ref={reviewRef}>
          <button
            type="button"
            onClick={() => setReviewOpen(!reviewOpen)}
            title="评审工具：切换 UI 状态（仅用于设计评审）"
            aria-label="评审工具"
            aria-expanded={reviewOpen}
            className={cn(
              "flex h-[28px] items-center gap-1.5 rounded-control px-2 text-sm transition-colors duration-150",
              reviewOpen ? "bg-nav-selected text-text" : "text-text-muted hover:bg-hover hover:text-text-secondary",
            )}
          >
            <SlidersHorizontal size={15} strokeWidth={1.9} />
            <span className="hidden md:inline">评审</span>
          </button>

          {reviewOpen ? (
            <div className="absolute right-0 top-[calc(100%+6px)] z-50 w-[330px] rounded-card border border-line bg-surface p-3 shadow-pop">
              <div className="mb-2 flex items-center justify-between">
                <span className="text-sm font-semibold text-text">评审工具</span>
                <DemoBadge label="仅评审可见" />
              </div>
              <p className="mb-2.5 text-2xs leading-[15px] text-text-muted">
                切换界面要展示的数据状态。每一项都对应需求包《页面状态与数据样例》里的一个验收场景。此控件不代表正式产品界面。
              </p>
              <div className="flex flex-col gap-1">
                {SCENARIOS.map((key) => (
                  <button
                    key={key}
                    type="button"
                    onClick={() => setScenario(key)}
                    className={cn(
                      "flex items-start gap-2 rounded-control px-2 py-1.5 text-left text-sm transition-colors duration-150",
                      key === scenario ? "bg-nav-selected text-text" : "text-text-secondary hover:bg-hover",
                    )}
                  >
                    <span className="mt-[2px] grid h-3.5 w-3.5 shrink-0 place-items-center">
                      {key === scenario ? <Check size={12} strokeWidth={2.4} /> : null}
                    </span>
                    <span className="min-w-0">{SCENARIO_LABELS[key]}</span>
                  </button>
                ))}
              </div>
            </div>
          ) : null}
        </div>
        ) : null}

        <button
          type="button"
          onClick={onOpenSearch}
          title="全局搜索 ⌘K"
          aria-label="全局搜索"
          className="grid h-[28px] w-[28px] place-items-center rounded-control text-text-muted transition-colors duration-150 hover:bg-hover hover:text-text-secondary"
        >
          <Search size={16} strokeWidth={1.9} />
        </button>

        <button
          type="button"
          onClick={toggleTheme}
          title={resolvedTheme === "dark" ? "切换到浅色主题" : "切换到深色主题"}
          aria-label="切换主题"
          className="grid h-[28px] w-[28px] place-items-center rounded-control text-text-muted transition-colors duration-150 hover:bg-hover hover:text-text-secondary"
        >
          {resolvedTheme === "dark" ? <Sun size={16} strokeWidth={1.9} /> : <Moon size={16} strokeWidth={1.9} />}
        </button>

        <button
          type="button"
          onClick={() => setNotificationsOpen(true)}
          title="通知"
          aria-label={`通知，${unread} 条未读`}
          className="relative grid h-[28px] w-[28px] place-items-center rounded-control text-text-muted transition-colors duration-150 hover:bg-hover hover:text-text-secondary"
        >
          <Bell size={16} strokeWidth={1.9} />
          {unread > 0 ? (
            <span className="absolute right-[3px] top-[3px] h-[6px] w-[6px] rounded-full bg-warn" />
          ) : null}
        </button>
      </div>
    </header>
  );
}
