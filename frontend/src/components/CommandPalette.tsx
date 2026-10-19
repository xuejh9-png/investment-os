/**
 * ⌘K command palette (UI-05, Raycast-style).
 *
 * Keyboard contract: ArrowUp/Down to move, Enter to open, Escape to close, focus is
 * trapped in the input, and the highlighted row is announced via aria-activedescendant.
 */

import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowRight, BookOpen, CornerDownLeft, Home, LineChart, Radar, Search, Settings2, Wallet } from "lucide-react";
import { cn } from "../lib/cn";
import { useApp } from "../state/app";
import { NAV_ROUTES, type Route } from "../router";
import { api } from "../api/client";
import { DemoBadge, Tag } from "./ui";

interface Command {
  id: string;
  group: "页面" | "证券" | "研究" | "命令";
  label: string;
  hint?: string;
  demo?: boolean;
  run: () => void;
}

const PAGE_ICONS: Record<string, typeof Home> = {
  today: Home,
  holdings: Wallet,
  quotes: LineChart,
  research: BookOpen,
  opportunities: Radar,
  review: Search,
  settings: Settings2,
};

export function CommandPalette({ navigate }: { navigate: (route: Route) => void }) {
  const { paletteOpen, setPaletteOpen, data, toggleSidebar, toggleTheme, openDetail } = useApp();
  /** Entries below come from `data`, so their provenance follows the active data source. */
  const isDemoData = api.mode === "design_fixture";
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setQuery("");
    setActiveIndex(0);
    if (paletteOpen) {
      // Focus after paint so the caret reliably lands in the field.
      requestAnimationFrame(() => inputRef.current?.focus());
    }
  }, [paletteOpen]);

  const commands: Command[] = useMemo(() => {
    const pages: Command[] = NAV_ROUTES.map((item) => ({
      id: `page-${item.name}`,
      group: "页面",
      label: `打开${item.label}`,
      hint: `#/${item.name}`,
      run: () => navigate({ name: item.name }),
    }));
    pages.push({
      id: "page-settings",
      group: "页面",
      label: "打开连接与设置",
      hint: "#/settings",
      run: () => navigate({ name: "settings" }),
    });

    const holdingCommands: Command[] = data.holdings.map((h) => ({
      id: `hold-${h.symbol}`,
      group: "证券",
      label: `${h.name} · ${h.symbol}`,
      hint: h.asset_type === "etf" ? "ETF · 持仓" : "股票 · 持仓",
      demo: isDemoData,
      run: () => openDetail(h.symbol),
    }));

    const watchCommands: Command[] = data.watchlist.map((w) => ({
      id: `watch-${w.symbol}`,
      group: "证券",
      label: `${w.name} · ${w.symbol}`,
      hint: "自选",
      demo: isDemoData,
      run: () => navigate({ name: "research", symbol: w.symbol }),
    }));

    const researchCommands: Command[] = Object.values(data.research).map((r) => ({
      id: `research-${r.symbol}`,
      group: "研究",
      label: `研究 ${r.name}`,
      hint: `#/research/${r.symbol}`,
      demo: isDemoData,
      run: () => navigate({ name: "research", symbol: r.symbol }),
    }));

    const appCommands: Command[] = [
      {
        id: "cmd-theme",
        group: "命令",
        label: "切换浅色 / 深色主题",
        run: () => toggleTheme(),
      },
      {
        id: "cmd-sidebar",
        group: "命令",
        label: "折叠 / 展开侧边栏",
        run: () => toggleSidebar(),
      },
    ];

    return [...pages, ...holdingCommands, ...watchCommands, ...researchCommands, ...appCommands];
  }, [data, navigate, openDetail, toggleSidebar, toggleTheme]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return commands;
    return commands.filter((c) => `${c.label} ${c.hint ?? ""} ${c.group}`.toLowerCase().includes(q));
  }, [commands, query]);

  useEffect(() => {
    setActiveIndex((prev) => (prev >= filtered.length ? 0 : prev));
  }, [filtered.length]);

  useEffect(() => {
    if (!paletteOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        setPaletteOpen(false);
        return;
      }
      if (e.key === "ArrowDown") {
        e.preventDefault();
        setActiveIndex((i) => (filtered.length ? (i + 1) % filtered.length : 0));
        return;
      }
      if (e.key === "ArrowUp") {
        e.preventDefault();
        setActiveIndex((i) => (filtered.length ? (i - 1 + filtered.length) % filtered.length : 0));
        return;
      }
      if (e.key === "Enter") {
        e.preventDefault();
        const item = filtered[activeIndex];
        if (item) {
          item.run();
          setPaletteOpen(false);
        }
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [activeIndex, filtered, paletteOpen, setPaletteOpen]);

  useEffect(() => {
    const el = listRef.current?.querySelector<HTMLElement>(`[data-index="${activeIndex}"]`);
    el?.scrollIntoView({ block: "nearest" });
  }, [activeIndex, paletteOpen]);

  if (!paletteOpen) return null;

  let lastGroup = "";

  return (
    <div
      className="fixed inset-0 z-[60] flex items-start justify-center bg-black/25 pt-[12vh] backdrop-blur-[2px]"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) setPaletteOpen(false);
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label="全局搜索与命令"
        className="w-[min(620px,calc(100vw-32px))] overflow-hidden rounded-card border border-line bg-surface shadow-pop"
      >
        <div className="flex items-center gap-2.5 border-b border-line px-3.5 py-3">
          <Search size={16} strokeWidth={1.9} className="shrink-0 text-text-muted" />
          <input
            ref={inputRef}
            role="combobox"
            aria-expanded="true"
            aria-controls="palette-list"
            aria-activedescendant={filtered[activeIndex] ? `palette-item-${filtered[activeIndex].id}` : undefined}
            aria-autocomplete="list"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="搜索证券、研究报告、页面或命令…"
            className="w-full bg-transparent text-md text-text outline-none placeholder:text-text-muted"
          />
          {isDemoData ? <Tag tone="warn">设计演示</Tag> : <Tag tone="ok">本机账本</Tag>}
        </div>

        <div id="palette-list" role="listbox" ref={listRef} className="max-h-[46vh] overflow-y-auto scroll-quiet py-1.5">
          {filtered.length === 0 ? (
            <div className="px-3.5 py-6 text-center text-sm text-text-muted">没有匹配项。试试输入 6 位证券代码或「主题」。</div>
          ) : (
            filtered.map((c, index) => {
              const Icon = c.group === "页面" ? (PAGE_ICONS[c.id.replace("page-", "")] ?? Home) : BookOpen;
              const showGroup = c.group !== lastGroup;
              lastGroup = c.group;
              return (
                <div key={c.id}>
                  {showGroup ? (
                    <div className="px-3.5 pb-1 pt-2 text-2xs font-semibold uppercase tracking-[0.07em] text-text-muted">
                      {c.group}
                    </div>
                  ) : null}
                  <div
                    id={`palette-item-${c.id}`}
                    data-index={index}
                    role="option"
                    aria-selected={index === activeIndex}
                    onMouseEnter={() => setActiveIndex(index)}
                    onMouseDown={(e) => {
                      e.preventDefault();
                      c.run();
                      setPaletteOpen(false);
                    }}
                    className={cn(
                      "mx-1.5 flex cursor-pointer items-center gap-2.5 rounded-control px-2 py-[7px] text-base transition-colors duration-150",
                      index === activeIndex ? "bg-nav-selected text-text" : "text-text-secondary",
                    )}
                  >
                    <Icon size={15} strokeWidth={1.9} className="shrink-0 text-text-muted" />
                    <span className="min-w-0 flex-1 truncate">{c.label}</span>
                    {c.demo ? <DemoBadge label="演示" /> : null}
                    {c.hint ? <span className="shrink-0 font-mono text-2xs text-text-muted">{c.hint}</span> : null}
                    {index === activeIndex ? <CornerDownLeft size={13} className="shrink-0 text-text-muted" /> : null}
                  </div>
                </div>
              );
            })
          )}
        </div>

        <div className="flex items-center justify-between border-t border-line bg-surface-2 px-3.5 py-2 text-2xs text-text-muted">
          <span className="flex items-center gap-3">
            <span>↑↓ 选择</span>
            <span>↵ 打开</span>
            <span>Esc 关闭</span>
          </span>
          <span className="flex items-center gap-1.5">
            {isDemoData ? "搜索结果中的证券与研究入口均为设计演示数据" : "搜索结果来自本机账本与本地研究记录"}
            <ArrowRight size={11} />
          </span>
        </div>
      </div>
    </div>
  );
}
