/** Existing opportunity page: value screens, explicit confirmation, existing research. */
import { Fragment, useCallback, useEffect, useState } from "react";
import { AlertTriangle, ChevronDown, Clock, Radar, Search, ShieldAlert, Target } from "lucide-react";
import { cn } from "../lib/cn";
import { Card, EmptyState, SectionHeader, StatusBar, TableShell, Tag, Td, Th } from "../components/ui";
import { PageFrame } from "../components/PageFrame";
import { fmtAmount, fmtNum } from "../lib/useResearchBoard";
import { fetchRadarStatus, fetchValueBoard, type RadarRun, type RadarStatus, type ValueBoard, type ValueCandidate } from "../api/research";
import { enqueue, readQueue } from "../lib/researchQueue";
import { useApp } from "../state/app";
import type { Route } from "../router";

const fieldLabels: Record<string, string> = { pb: "PB", pe_ttm: "PE(TTM)", total_cap: "总市值", parent_profit: "本期归母", prior_parent_profit: "对照期归母", operating_cashflow: "同期经营现金流", amount: "成交额" };

/** 任务书 §1 的三类方向 + 三个「只展示不排序」的标记。 */
const classLabels: Record<string, string> = {
  A: "A 折价", C: "C 合理估值成长", B: "B 周期待确认", G: "增速异常", M: "模型不适用", X: "风险",
};
const statusLabels: Record<string, string> = {
  WATCH_EARLY: "低位待研究", NEEDS_CONFIRMATION: "待证实", VALUE_TRAP_RISK: "价值陷阱风险",
  INSUFFICIENT_EVIDENCE: "证据不足", RUN_UP_REASSESS: "反弹后重估", NO_BUY: "不买入",
};
const pct = (value?: number | null) => (value == null ? "UNKNOWN" : `${value >= 0 ? "+" : ""}${(value * 100).toFixed(1)}%`);

const triggerLabels: Record<string, string> = { auto: "自动", catchup: "补扫", manual: "手动", page: "打开页面" };

/** "2026-11-10T19:00:05+08:00" → "11-10 19:00"; the schedule is always Shanghai time. */
function fmtStamp(iso?: string | null): string {
  if (!iso) return "—";
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(iso);
  return m ? `${m[2]}-${m[3]} ${m[4]}:${m[5]}` : iso;
}

function runText(run: RadarRun | null | undefined, empty: string): string {
  if (!run) return empty;
  const when = fmtStamp(run.finished_at ?? run.started_at);
  const dataDay = run.data_day ? ` · 数据日 ${run.data_day}` : "";
  if (run.status === "FAILED") return `${when} 失败${dataDay}`;
  if (run.status === "RUNNING") return `${when} 进行中`;
  if (run.no_new_data) return `${when} 完成（数据日未推进）${dataDay}`;
  return `${when} 成功${dataDay}`;
}

function CandidateDetail({ row, navigate }: { row: ValueCandidate; navigate: (route: Route) => void }) {
  return (
    <div className="grid gap-3 border-t border-line bg-surface-2 px-4 py-3 lg:grid-cols-[1fr_1fr_auto]">
      <div>
        <div className="text-2xs uppercase tracking-[0.06em] text-text-muted">为什么入选</div>
        <p className="mt-1 text-sm text-text-secondary">{row.priority_reason}</p>
        <p className="mt-1 text-sm text-text-secondary">{row.thesis}</p>
        <div className="mt-2 flex flex-wrap gap-1.5 text-2xs text-text-secondary">
          <span>归母净利润 {fmtAmount(row.parent_profit)} 元</span>
          <span>经营现金流 {fmtAmount(row.operating_cashflow)} 元</span>
          <span>归母同比 {pct(row.earnings_growth)}</span>
          <span>报告期 {row.financial_period ?? "UNKNOWN"}（年初至今累计；年报为全年）</span>
          <span>对照期 {row.prior_period ?? "UNKNOWN"}归母 {fmtAmount(row.prior_parent_profit)} 元</span>
        </div>
        <p className="mt-2 text-2xs text-text-muted">归母公告 {row.profit_notice ?? "UNKNOWN"} · 现金流公告 {row.cashflow_notice ?? "UNKNOWN"}</p>
        <p className="mt-1 text-2xs text-text-muted">来源：{row.source} · 行业 {row.industry} · 规则 {row.rule_version}</p>
        <p className="mt-1 text-2xs text-text-muted">状态 {statusLabels[row.status ?? ""] ?? row.status ?? "UNKNOWN"}（{row.status ?? "UNKNOWN"}）· 同比基期 {row.yoy_period ?? "UNKNOWN"}</p>
      </div>
      <div>
        <div className="text-2xs uppercase tracking-[0.06em] text-text-muted">风险与失效</div>
        <p className="mt-1 text-sm text-text-secondary">{row.risk}</p>
        <p className="mt-1.5 flex items-start gap-1 text-sm text-text-secondary"><ShieldAlert size={13} className="mt-[3px] shrink-0 text-warn" />失效条件：{row.invalidation}</p>
      </div>
      <div className="flex flex-col items-start gap-2 lg:items-end">
        <button type="button" onClick={() => navigate({ name: "research", symbol: row.symbol })}
          className="inline-flex items-center gap-1 rounded-control border border-line bg-surface px-2.5 py-1.5 text-sm text-text hover:text-accent">
          <Search size={13} /> 打开研究卡
        </button>
        <span className="text-2xs text-text-muted">首次入选 {row.first_seen_day ?? "UNKNOWN"} · 首次参考价 {fmtNum(row.first_seen_price)} · 第 {row.seen_runs ?? 1} 轮</span>
        <span className="text-2xs text-text-muted">数据日 {row.data_as_of} · 行情 {row.quote_time}</span>
        <span className="text-2xs text-text-muted">{row.tradable.note}</span>
      </div>
    </div>
  );
}

export function Opportunities({ navigate }: { navigate: (route: Route) => void }) {
  const { backendMode } = useApp();
  const [board, setBoard] = useState<ValueBoard | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [open, setOpen] = useState<string | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [notice, setNotice] = useState("");
  const [radar, setRadar] = useState<RadarStatus | null>(null);
  const loadRadar = useCallback(async (signal?: AbortSignal) => {
    try { setRadar(await fetchRadarStatus(signal)); } catch { /* schedule is supplementary, never blocks the board */ }
  }, []);
  const [queue, setQueue] = useState(() => {
    try { return { entries: readQueue(window.localStorage, backendMode), error: "" }; }
    catch (e) { return { entries: [], error: e instanceof Error ? e.message : "无法读取本机待研究列表" }; }
  });
  useEffect(() => {
    const controller = new AbortController();
    let timer: number | undefined;
    let tries = 0;
    setBoard(null); setError(null); setSelected(new Set());
    const load = async (refresh = false) => {
      try {
        const next = await fetchValueBoard(refresh, controller.signal);
        if (controller.signal.aborted) return;
        setBoard(next);
        void loadRadar(controller.signal);
        if (next.status === "BUILDING") {
          if (++tries < 60) timer = window.setTimeout(() => void load(), 3000);
          else setError("本轮数据核对超时，可稍后手动重试；这不代表没有机会");
        }
      } catch (e) {
        if (!controller.signal.aborted) setError(e instanceof Error ? e.message : "筛选数据未连接");
      }
    };
    void load(attempt > 0);
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [attempt]);
  const rows = board?.status === "READY" ? board.candidates : [];
  const coverage = board?.coverage;
  const saved = new Set(queue.entries.filter(e => e.active).map(e => e.candidate.symbol));
  const confirm = () => {
    try {
      const chosen = rows.filter(r => selected.has(r.symbol));
      const entries = enqueue(window.localStorage, backendMode, chosen);
      setQueue({ entries, error: "" });
      setSelected(new Set());
      setNotice(`已确认 ${chosen.length} 只，已保存到研究列表；重复确认保留首次筛选依据。`);
    } catch (e) { setNotice(""); setError(e instanceof Error ? e.message : "本机存储失败，未确认保存"); }
  };
  return (
    <PageFrame eyebrow="研究 / 机会雷达" title="机会雷达"
      description="全量初筛后核对证据与风险，最多展示10只优先人工研究候选；允许0只。"
      actions={<div className="text-right text-2xs text-text-muted"><div>数据日</div><div className="tabular-nums text-sm text-text">{board?.as_of ?? "—"}</div><div className="mt-1">{coverage?.tradable ?? "—"} 只核对有成交</div></div>}>
      <div className="mb-4">
        <StatusBar tone="warn" title="候选不是买入建议" right={board?.status === "READY" ? `${rows.length} 只优先研究` : "正在核对"}>{board?.risk_note ?? "系统初筛不替代人工研究。"} {coverage?.coverage_note}</StatusBar>
      </div>
      <Card className="mb-3 px-4 py-2.5">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-2xs text-text-secondary">
          <span className="inline-flex items-center gap-1 font-medium text-text"><Clock size={12} />每个交易日 19:00（北京时间）自动扫描</span>
          <span>下次 {fmtStamp(radar?.schedule.next_planned_at)}</span>
          <span>上次自动/补扫：{radar ? runText(radar.last_auto, "尚无记录") : "读取中"}</span>
          <span>上次手动：{radar ? runText(radar.last_manual, "尚无记录") : "读取中"}</span>
          {radar?.schedule.pending_catchup ? <Tag tone="warn">待补扫</Tag> : null}
          {radar?.last_auto?.status === "FAILED" ? <Tag tone="warn">上次自动扫描失败</Tag> : null}
          {radar && !radar.schedule.auto_enabled ? <Tag tone="warn">自动扫描已关闭</Tag> : null}
        </div>
        <details className="mt-1.5 text-2xs text-text-muted">
          <summary className="cursor-pointer">运行记录与说明</summary>
          <p className="mt-1 leading-relaxed">{radar?.schedule.note}</p>
          <div className="mt-1 space-y-0.5">
            {(radar?.runs ?? []).slice(0, 8).map((run, index) => (
              <div key={run.run_id ?? index} className="flex justify-between gap-3">
                <span>{triggerLabels[run.trigger ?? ""] ?? run.trigger} · {runText(run, "—")}</span>
                <span className="tabular-nums">{run.candidate_count != null ? `${run.candidate_count} 只` : ""}</span>
              </div>
            ))}
            {!radar?.runs?.length ? <p>尚无扫描记录。</p> : null}
          </div>
        </details>
      </Card>
      {coverage ? <p className="mb-3 text-2xs leading-relaxed text-text-muted" data-testid="screen-coverage">
        全市场总数 UNKNOWN · 源估值记录 {coverage.source_records} · 主数据已上市 {coverage.listed}（主数据日期 {coverage.master_as_of?.slice(0, 10) ?? "UNKNOWN"}） · 核对有成交 {coverage.tradable} · 估值可用 {coverage.valuation_covered} · 同期归母/现金流可用 {coverage.financial_covered} · 初筛触发 {coverage.eligible} · 无触发 {coverage.no_signal} · 基础排除 {coverage.excluded} · 优先门槛通过 {coverage.priority_eligible}（A {coverage.class_counts?.A ?? "—"} / C {coverage.class_counts?.C ?? "—"} / B {coverage.class_counts?.B ?? "—"}） · 未过门槛 {coverage.priority_rejected} · 展示 {coverage.displayed}（A {coverage.class_displayed?.A ?? 0} / C {coverage.class_displayed?.C ?? 0} / B {coverage.class_displayed?.B ?? 0}） · 通过但本轮未展示 {coverage.deferred}
      </p> : null}
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <button type="button" disabled={!selected.size || !!queue.error} onClick={confirm}
          className="rounded-control border border-line bg-surface px-3 py-1.5 text-sm text-text hover:text-accent disabled:opacity-40">确认加入研究（{selected.size}）</button>
        <button type="button" onClick={() => navigate({ name: "research" })} className="text-sm text-accent">查看研究列表 →</button>
        <button type="button" disabled={board?.status === "BUILDING" && !error} onClick={() => setAttempt(a => a + 1)}
          className="ml-auto rounded-control border border-line px-2.5 py-1.5 text-sm text-text-secondary disabled:opacity-40">开始扫描</button>
      </div>
      {notice ? <p role="status" className="mb-3 text-sm text-text-secondary">{notice}</p> : null}
      {error || queue.error ? <div role="alert" className="mb-3 text-sm text-warn">{error ?? queue.error}</div> : null}
      {board?.status === "BUILDING" && !error || !board && !error ? (
        <Card className="p-4 text-sm text-text-secondary">正在核对公开估值、成交与财报数据…</Card>
      ) : board?.status === "FAILED" ? (
        <StatusBar tone="warn" title="数据覆盖不足，不能判断是否有候选">{board.reason}</StatusBar>
      ) : board?.status === "READY" && !rows.length ? (
        <EmptyState icon={<Radar size={20} />} title={coverage?.tradable ? "当前没有通过优先研究门槛的候选" : "数据覆盖不足，无法完成本轮筛选"}
          hint="请结合初筛触发数、未过门槛和缺数字段判断。缺失、风险或未连接不等于没有投资机会；不会为凑满10只降低门槛。" />
      ) : rows.length ? (
        <Card className="overflow-hidden">
          <div className="px-4 pt-3"><SectionHeader title="候选名单" hint="先核对证据与风险，再比较现金支撑和综合估值；展开查看每只依据" icon={<Target size={15} />} /></div>
          <div className="mt-2 overflow-x-auto"><TableShell className="min-w-[940px]">
            <thead><tr><Th>选择</Th><Th>标的</Th><Th align="right">研究顺序</Th><Th align="right">参考价</Th><Th align="right">PB</Th><Th align="right">PE(TTM)</Th><Th align="right">总市值</Th><Th align="right">当日成交额</Th><Th>数据与风险</Th><Th>{null}</Th></tr></thead>
            <tbody>{rows.map(row => <Fragment key={row.symbol}>
              <tr onClick={() => setOpen(open === row.symbol ? null : row.symbol)} className={cn("cursor-pointer transition-colors hover:bg-hover", open === row.symbol && "bg-nav-selected")}>
                <Td><input type="checkbox" aria-label={`选择 ${row.name} ${row.symbol}`} checked={selected.has(row.symbol)}
                  onClick={e => e.stopPropagation()} onChange={e => setSelected(prev => { const next = new Set(prev); if (e.target.checked) next.add(row.symbol); else next.delete(row.symbol); return next; })} />{saved.has(row.symbol) ? <span className="ml-1 text-2xs text-text-muted">已加入</span> : null}</Td>
                <Td><div className="font-medium text-text">{row.name}</div><div className="font-mono text-2xs text-text-muted">{row.symbol}</div></Td>
                <Td align="right">{row.rank}</Td><Td align="right" className="tabular-nums">{fmtNum(row.price)}</Td>
                <Td align="right">{fmtNum(row.pb)}</Td><Td align="right">{fmtNum(row.pe_ttm)}</Td>
                <Td align="right">{fmtAmount(row.total_cap)}</Td><Td align="right">{fmtAmount(row.amount)}</Td>
                <Td><div className="flex flex-wrap items-center gap-1">
                  <Tag tone={row.candidate_class === "A" || row.candidate_class === "C" ? "neutral" : "warn"}>{classLabels[row.candidate_class ?? ""] ?? "—"}</Tag>
                  <Tag tone={row.quality === "价值陷阱风险" ? "warn" : "neutral"}>{row.quality}</Tag>
                </div><div className="mt-1 max-w-[200px] truncate text-2xs text-text-muted" title={row.thesis}>{row.thesis}</div></Td>
                <Td align="right"><ChevronDown size={14} className={cn("text-text-muted transition-transform", open === row.symbol && "rotate-180")} /></Td>
              </tr>
              {open === row.symbol ? <tr><td colSpan={10} className="p-0"><CandidateDetail row={row} navigate={navigate} /></td></tr> : null}
            </Fragment>)}</tbody>
          </TableShell></div>
        </Card>
      ) : null}
      {board?.history ? (
        <details className="mt-3 rounded-control border border-line bg-surface px-4 py-2">
          <summary className="cursor-pointer text-2xs uppercase tracking-[0.06em] text-text-muted">
            上次名单变化：{board.history.new.length} 新增 / {board.history.retained.length} 保留 / {board.history.removed.length} 移出
          </summary>
          <div className="mt-2 grid gap-3 text-sm text-text-secondary lg:grid-cols-3">
            <div>
              <div className="text-2xs text-text-muted">新增</div>
              {board.history.new.length ? board.history.new.map(symbol => <p key={symbol} className="font-mono text-2xs">{symbol}</p>) : <p className="text-2xs text-text-muted">无</p>}
            </div>
            <div>
              <div className="text-2xs text-text-muted">保留</div>
              {board.history.retained.length ? board.history.retained.map(symbol => <p key={symbol} className="font-mono text-2xs">{symbol}</p>) : <p className="text-2xs text-text-muted">无</p>}
            </div>
            <div>
              <div className="text-2xs text-text-muted">移出</div>
              {board.history.removed.length ? board.history.removed.map(row => (
                <p key={row.symbol} className="text-2xs"><span className="font-mono">{row.symbol}</span> {row.name ?? ""} · {row.reason}</p>
              )) : <p className="text-2xs text-text-muted">无</p>}
            </div>
          </div>
          <p className="mt-2 text-2xs leading-relaxed text-text-muted">{board.history.note} 上轮数据日 {board.history.previous_as_of ?? "UNKNOWN"}（本次之前保存的快照）。</p>
        </details>
      ) : null}
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card className="p-4"><SectionHeader title="筛选方法" hint="可解释规则，可复算" /><p className="mt-1 text-sm text-text-secondary">{coverage?.method ?? "资产折价 / 盈利与现金流 / 低关注线索，任一成立进入初筛统计。"}</p><p className="mt-2 text-sm text-text-secondary">{coverage?.priority_method}</p><p className="mt-2 text-2xs leading-relaxed text-text-muted">PB：价格/最新净资产；PE(TTM)：价格/滚动全年盈利，均为供应商口径。财报更正、净资产质量、负债与关联交易仍待人工核实。成交量不证明爆仓，卖压来源/原因未证实。保存的是人工选择与初筛快照，不生成深度研究结论。</p></Card>
        <Card className="p-4"><SectionHeader title="排除与缺失" hint={`${coverage?.excluded ?? "—"} 只排除`} icon={<AlertTriangle size={15} />} />
          <div className="mt-2 space-y-1 text-sm text-text-secondary">{Object.entries(coverage?.excluded_reasons ?? {}).map(([reason, count]) => <div key={reason} className="flex justify-between gap-2"><span>{reason}</span><span>{count}</span></div>)}</div>
          <details className="mt-3 text-sm text-text-secondary"><summary className="cursor-pointer">优先研究未通过 {coverage?.priority_rejected ?? "—"} 只 · 缺数诊断</summary>
            {Object.entries(coverage?.priority_rejected_reasons ?? {}).map(([reason, count]) => <p key={reason} className="mt-1">{reason}：{count}</p>)}
            <p className="mt-2 text-2xs text-text-muted">缺失统计基于初筛触发记录，各字段可重叠；拒绝原因按首个未通过项计数。</p>
            {Object.entries(coverage?.priority_missing_fields ?? {}).map(([field, count]) => <p key={field} className="mt-1 text-2xs">{fieldLabels[field] ?? field} 缺失：{count}</p>)}
          </details>
          {(coverage?.source_errors ?? []).map((text, i) => <p key={i} className="mt-2 text-2xs text-warn">{text}</p>)}
        </Card>
      </div>
    </PageFrame>
  );
}
