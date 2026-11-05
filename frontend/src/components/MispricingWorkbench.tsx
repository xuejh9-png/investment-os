/**
 * 单公司错价研究 - 手工输入的可计算草稿。
 * Does not read or write the investment ledger; never presents manual assumptions as verified facts.
 */
import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, Calculator, RotateCcw } from "lucide-react";
import { Card, SectionHeader, Tag } from "./ui";
import {
  calculateWorksheet, EMPTY_WORKSHEET,
  type ValuationWorksheetInput,
} from "../lib/mispricing";

const FIELDS: { key: keyof ValuationWorksheetInput; label: string }[] = [
  { key: "price", label: "当前参考价（元/股）" },
  { key: "bearEps", label: "悲观：可持续 EPS（元/股）" },
  { key: "bearPe", label: "悲观：合理 PE 倍数" },
  { key: "baseEps", label: "基准：可持续 EPS（元/股）" },
  { key: "basePe", label: "基准：合理 PE 倍数" },
  { key: "bullEps", label: "乐观：可持续 EPS（元/股）" },
  { key: "bullPe", label: "乐观：合理 PE 倍数" },
];

function loadDraft(symbol: string): ValuationWorksheetInput {
  try {
    const raw = localStorage.getItem(`investment-os:mispricing:v1:${symbol}`);
    if (!raw) return { ...EMPTY_WORKSHEET };
    const parsed = JSON.parse(raw) as Partial<ValuationWorksheetInput>;
    const out = { ...EMPTY_WORKSHEET };
    for (const key of Object.keys(out) as (keyof ValuationWorksheetInput)[]) {
      if (typeof parsed[key] === "string") out[key] = parsed[key];
    }
    return out;
  } catch {
    return { ...EMPTY_WORKSHEET };
  }
}

const fmt = (n: number): string => n.toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const pct = (n: number): string => `${(n * 100).toFixed(1)}%`;

export function MispricingWorkbench({ symbol }: { symbol: string }) {
  const [draft, setDraft] = useState<ValuationWorksheetInput>(() => loadDraft(symbol));
  const [saved, setSaved] = useState(true);
  const result = useMemo(() => calculateWorksheet(draft), [draft]);

  useEffect(() => {
    try {
      localStorage.setItem(`investment-os:mispricing:v1:${symbol}`, JSON.stringify(draft));
      setSaved(true);
    } catch {
      setSaved(false);
    }
  }, [symbol, draft]);

  function change(key: keyof ValuationWorksheetInput, value: string) {
    setDraft((prev) => ({ ...prev, [key]: value }));
  }
  function clear() {
    setDraft({ ...EMPTY_WORKSHEET });
  }

  return (
    <Card className="mb-4 p-3.5">
      <SectionHeader
        title="错价研究 · 三情景估值草稿"
        icon={<Calculator size={15} />}
        hint="用可持续盈利 × 合理估值倍数检验假设。所有输入由你提供，系统只计算，不替你认定真实价值。"
        right={<Tag tone="warn">手工数据 · 未经自动核验</Tag>}
      />
      <div className="mb-3 rounded-control border border-warn-soft bg-warn-bg px-3 py-2 text-sm leading-5 text-warn">
        历史回测数据质量门 G1=NO-GO。本工具可做单公司情景计算，不能用于回测、自动下单或证明市场错价。
        价格与 EPS 必须采用可比较口径，特别注意股本变动、一次性损益和周期行业。
      </div>
      <div className="grid gap-2.5 md:grid-cols-2 xl:grid-cols-3">
        {FIELDS.map(({ key, label }) => (
          <label key={key} className="block">
            <span className="mb-1 block text-xs text-text-muted">{label}</span>
            <input
              type="number"
              inputMode="decimal"
              min="0"
              step="any"
              value={draft[key]}
              onChange={(e) => change(key, e.target.value)}
              placeholder="尚未录入"
              className="w-full rounded-control border border-line bg-surface-2 px-2.5 py-2 text-sm text-text outline-none focus:border-accent"
            />
          </label>
        ))}
      </div>
      <div className="mt-3 grid gap-2.5 md:grid-cols-2">
        <label className="block">
          <span className="mb-1 block text-xs text-text-muted">资料 / 估值基准日期</span>
          <input
            type="date"
            value={draft.reportDate}
            onChange={(e) => change("reportDate", e.target.value)}
            className="w-full rounded-control border border-line bg-surface-2 px-2.5 py-2 text-sm text-text"
          />
        </label>
        <label className="block">
          <span className="mb-1 block text-xs text-text-muted">数据来源与口径（必填）</span>
          <input
            type="text"
            value={draft.source}
            onChange={(e) => change("source", e.target.value)}
            placeholder="例如：公司年报日期 / 归母利润 / 自行推算"
            className="w-full rounded-control border border-line bg-surface-2 px-2.5 py-2 text-sm text-text"
          />
        </label>
      </div>
      <label className="mt-3 block">
        <span className="mb-1 block text-xs text-text-muted">反方解释 / 最可能导致估值错误的风险（必填）</span>
        <textarea
          rows={2}
          value={draft.alternativeExplanation}
          onChange={(e) => change("alternativeExplanation", e.target.value)}
          placeholder="例如：收入持续下滑、资产减值、竞争恶化、现金流与利润背离"
          className="w-full rounded-control border border-line bg-surface-2 px-2.5 py-2 text-sm text-text"
        />
      </label>
      {result.status === "INSUFFICIENT_EVIDENCE" ? (
        <div className="mt-3 rounded-control border border-line bg-surface-2 px-3 py-2 text-sm text-text-secondary">
          <div className="mb-1 flex items-center gap-2 font-medium">
            <AlertTriangle size={14} /> 证据或假设不足，暂不计算估值
          </div>
          <ul className="list-disc space-y-0.5 pl-5">
            {result.reasons.slice(0, 5).map((reason) => <li key={reason}>{reason}</li>)}
          </ul>
        </div>
      ) : (
        <div className="mt-3">
          <div className="grid gap-2 md:grid-cols-3">
            {result.scenarios.map((item) => (
              <div key={item.name} className="rounded-control border border-line bg-surface-2 p-3">
                <p className="text-xs text-text-muted">{item.name === "bear" ? "悲观" : item.name === "base" ? "基准" : "乐观"}情景</p>
                <p className="mt-1 text-lg font-semibold tabular-nums text-text">¥{fmt(item.scenarioPrice)}</p>
                <p className="mt-0.5 text-xs tabular-nums text-text-secondary">
                  安全边际（情景值）：{pct(item.marginOfSafety)}
                </p>
              </div>
            ))}
          </div>
          <p className="mt-2 text-sm text-text-secondary">
            当前价格相对<strong>手工基准估值</strong>的折价：<strong>{pct(result.discountToBase)}</strong>。
            负值代表溢价。此结果仅是输入假设的数学推导，不构成「已发现错价」结论。
          </p>
        </div>
      )}
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3">
        <p className="text-xs text-text-muted">
          {saved ? "草稿仅保存在当前设备的本地界面存储，不写正式投资账本，也不等于已审核研究卡。" :
            "本地存储不可用：刷新或退出后可能丢失本次输入。"}
        </p>
        <button
          type="button"
          onClick={clear}
          className="inline-flex items-center gap-1 rounded-control border border-line px-2.5 py-1.5 text-xs text-text-secondary hover:bg-hover"
        >
          <RotateCcw size={13} /> 清空此标的草稿
        </button>
      </div>
    </Card>
  );
}
