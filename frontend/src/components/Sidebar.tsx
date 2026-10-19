/**
 * Persistent Linear-style left navigation (UI Constitution §4).
 *
 * This is a real <nav> with links and keyboard focus — explicitly NOT a set of radio
 * inputs, not a ring of circular buttons, and not five tabs hoisted into a top bar.
 * Collapsing keeps icons clickable with tooltips, per UI-02.
 */

import { useState } from "react";
import {
  Activity,
  BarChart3,
  Bell,
  BookOpen,
  ChevronsLeft,
  FlaskConical,
  History,
  Home,
  LineChart,
  Radar,
  Search,
  Settings2,
  Wallet,
} from "lucide-react";
import { cn } from "../lib/cn";
import { api } from "../api/client";
import { useApp } from "../state/app";
import { NAV_ROUTES, routeToHash, type Route, type RouteName } from "../router";
import { Tag } from "./ui";

const NAV_ICONS: Record<RouteName, typeof Home> = {
  today: Home,
  holdings: Wallet,
  quotes: LineChart,
  market: Activity,
  quant: FlaskConical,
  research: BookOpen,
  opportunities: Radar,
  review: History,
  settings: Settings2,
};

export function Sidebar({
  route,
  navigate,
  onOpenSearch,
}: {
  route: Route;
  navigate: (route: Route) => void;
  onOpenSearch: () => void;
}) {
  const { sidebarCollapsed, toggleSidebar, notificationsOpen, setNotificationsOpen, unreadNotificationCount } = useApp();
  const [hovered, setHovered] = useState<string | null>(null);

  const unreadCount = unreadNotificationCount;

  const handleNav = (name: RouteName) => (event: React.MouseEvent) => {
    event.preventDefault();
    navigate({ name });
  };

  const navItemClass = (active: boolean) =>
    cn(
      "relative flex h-[36px] items-center gap-[11px] rounded-control text-base transition-colors duration-150",
      sidebarCollapsed ? "justify-center px-0" : "px-2.5",
      active ? "bg-nav-selected font-semibold text-text" : "text-text-secondary hover:bg-hover",
    );

  return (
    <aside
      aria-label="主导航"
      className={cn(
        "flex shrink-0 flex-col border-r border-line bg-sidebar transition-[width] duration-180",
        sidebarCollapsed ? "w-sidebar-collapsed" : "w-sidebar",
      )}
    >
      {/* brand */}
      <div className={cn("flex items-center gap-2.5 px-3 pb-3.5 pt-4", sidebarCollapsed && "justify-center px-0")}>
        <div className="grid h-[26px] w-[26px] shrink-0 place-items-center rounded-[8px] bg-[#303e83] text-white">
          <BarChart3 size={15} strokeWidth={2.2} />
        </div>
        {!sidebarCollapsed ? (
          <span className="truncate text-md font-semibold tracking-[-0.02em] text-text">Investment OS</span>
        ) : null}
      </div>

      {/* search entry */}
      <div className={cn("px-3", sidebarCollapsed && "px-2")}>
        {sidebarCollapsed ? (
          <button
            type="button"
            onClick={onOpenSearch}
            title="全局搜索 ⌘K"
            aria-label="全局搜索"
            className="mb-4 grid h-[34px] w-full place-items-center rounded-control border border-line bg-surface text-text-muted transition-colors duration-150 hover:text-text-secondary"
          >
            <Search size={16} strokeWidth={1.9} />
          </button>
        ) : (
          <button
            type="button"
            onClick={onOpenSearch}
            className="mb-4 flex w-full items-center justify-between gap-2 rounded-control border border-line bg-surface px-2.5 py-[7px] text-sm text-text-muted transition-colors duration-150 hover:border-accent-soft hover:text-text-secondary"
          >
            <span className="flex items-center gap-2">
              <Search size={15} strokeWidth={1.9} />
              全局搜索
            </span>
            <kbd className="rounded border border-line px-1 py-[1px] text-2xs">⌘K</kbd>
          </button>
        )}
      </div>

      <div className="flex-1 overflow-y-auto scroll-quiet">
        {!sidebarCollapsed ? (
          <div className="px-3 pb-2 pt-1 text-2xs font-semibold uppercase tracking-[0.07em] text-text-muted">工作空间</div>
        ) : (
          <div className="mx-auto my-2 h-px w-6 bg-line" />
        )}

        <nav className="flex flex-col gap-[3px] px-2" aria-label="工作空间页面">
          {NAV_ROUTES.map((item) => {
            const Icon = NAV_ICONS[item.name];
            const active = route.name === item.name;
            return (
              <a
                key={item.name}
                href={routeToHash({ name: item.name })}
                onClick={handleNav(item.name)}
                aria-current={active ? "page" : undefined}
                title={sidebarCollapsed ? item.label : undefined}
                onMouseEnter={() => setHovered(item.name)}
                onMouseLeave={() => setHovered(null)}
                className={navItemClass(active)}
              >
                <Icon size={16} strokeWidth={active ? 2 : 1.8} className="shrink-0" />
                {!sidebarCollapsed ? <span className="truncate">{item.label}</span> : null}
                {!sidebarCollapsed && active ? <span className="ml-auto text-2xs text-text-muted">•</span> : null}
                {sidebarCollapsed && hovered === item.name ? (
                  <span className="pointer-events-none absolute left-[calc(100%+8px)] z-40 whitespace-nowrap rounded-md border border-line bg-surface px-2 py-1 text-sm text-text shadow-pop">
                    {item.label}
                  </span>
                ) : null}
              </a>
            );
          })}
        </nav>

        {!sidebarCollapsed ? (
          <div className="mx-3 my-4 border-t border-line" />
        ) : (
          <div className="mx-auto my-3 h-px w-6 bg-line" />
        )}

        {!sidebarCollapsed ? (
          <div className="px-3 pb-2 text-2xs font-semibold uppercase tracking-[0.07em] text-text-muted">辅助</div>
        ) : null}
        <div className="flex flex-col gap-[3px] px-2">
          <a
            href="#/settings"
            onClick={(e) => {
              e.preventDefault();
              navigate({ name: "settings" });
            }}
            aria-current={route.name === "settings" ? "page" : undefined}
            title={sidebarCollapsed ? "连接与设置" : undefined}
            className={navItemClass(route.name === "settings")}
          >
            <Settings2 size={16} strokeWidth={route.name === "settings" ? 2 : 1.8} className="shrink-0" />
            {!sidebarCollapsed ? <span className="truncate">连接与设置</span> : null}
          </a>

          <button
            type="button"
            onClick={() => setNotificationsOpen(!notificationsOpen)}
            title={sidebarCollapsed ? "通知" : undefined}
            className={cn(
              "flex h-[36px] items-center gap-[11px] rounded-control text-base text-text-secondary transition-colors duration-150 hover:bg-hover",
              sidebarCollapsed ? "justify-center px-0" : "px-2.5",
            )}
          >
            <span className="relative flex shrink-0 items-center">
              <Bell size={16} strokeWidth={1.8} />
              {unreadCount > 0 ? (
                <span className="absolute -right-1 -top-1 grid h-[13px] min-w-[13px] place-items-center rounded-full bg-warn px-[3px] text-[9px] font-semibold leading-none text-white">
                  {unreadCount}
                </span>
              ) : null}
            </span>
            {!sidebarCollapsed ? <span className="truncate">通知</span> : null}
          </button>
        </div>
      </div>

      {/* footer: workspace identity + local/sync state. Never a balance. */}
      <div className="border-t border-line px-3 py-3">
        {!sidebarCollapsed ? (
          <div className="flex items-center gap-2.5">
            <div className="grid h-[24px] w-[24px] shrink-0 place-items-center rounded-md bg-accent-bg text-2xs font-bold text-accent">
              I
            </div>
            <div className="min-w-0 flex-1">
              <div className="truncate text-sm font-medium text-text">个人研究空间</div>
              <div className="truncate text-2xs text-text-muted">本地优先 · 只读</div>
            </div>
            {api.mode === "design_fixture" ? (
              <Tag tone="warn" className="shrink-0">
                演示
              </Tag>
            ) : (
              <Tag tone="ok" className="shrink-0">
                本机
              </Tag>
            )}
          </div>
        ) : (
          <div className="mx-auto grid h-[24px] w-[24px] place-items-center rounded-md bg-accent-bg text-2xs font-bold text-accent">
            I
          </div>
        )}
        <button
          type="button"
          onClick={toggleSidebar}
          className={cn(
            "mt-3 flex h-[30px] items-center gap-2 rounded-control text-sm text-text-muted transition-colors duration-150 hover:bg-hover hover:text-text-secondary",
            sidebarCollapsed ? "w-full justify-center" : "w-full px-2",
          )}
          title={sidebarCollapsed ? "展开侧边栏" : "收起侧边栏"}
        >
          <ChevronsLeft
            size={15}
            strokeWidth={1.9}
            className={cn("transition-transform duration-180", sidebarCollapsed && "rotate-180")}
          />
          {!sidebarCollapsed ? <span>收起侧边栏</span> : null}
        </button>
      </div>
    </aside>
  );
}
