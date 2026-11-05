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
import { adoptableEps, adoptablePrice, adoptSourceNote, type CompanyPanel } from "../lib/company";

const FIELDS: { key: keyof ValuationWorksheetInput; label: string }[] = [
  { key: "bearEps", label: "悲观：可持续 EPS（元/股）" },
  { key: "bearPe", label: "悲观：合理 PE 倍数" },
  { key: "baseEps", label: "基准：可持续 EPS（元/股）" },
  { key: "basePe", label: "基准：合理 PE 倍数" },
  { key: "bullEps", label: "乐观：可持续 EPS（元/股）" },
  { key: "bullPe", label: "乐观：合理 PE 倍数" },
];

const SCENARIOS: { name: string; eps: keyof ValuationWorksheetInput; pe: keyof ValuationWorksheetInput }[] = [
  { name: "悲观", eps: "bearEps", pe: "bearPe" },
  { name: "基准", eps: "baseEps", pe: "basePe" },
  { name: "乐观", eps: "bullEps", pe: "bullPe" },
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

export function MispricingWorkbench({ symbol, panel }: { symbol: string; panel?: CompanyPanel | null }) {
  const [draft, setDraft] = useState<ValuationWorksheetInput>(() => loadDraft(symbol));
  const [saved, setSaved] = useState(true);
  const result = useMemo(() => calculateWorksheet(draft), [draft]);
  const suggestedPrice = adoptablePrice(panel ?? null);
  const suggestedEps = adoptableEps(panel ?? null);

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
  function adoptPrice() {
    if (suggestedPrice === null) return;
    setDraft((prev) => ({ ...prev, price: String(suggestedPrice) }));
  }
  function adoptEps() {
    if (suggestedEps === null || !panel) return;
    setDraft((prev) => ({
      ...prev,
      baseEps: String(suggestedEps),
      source: prev.source.trim() ? prev.source : adoptSourceNote(panel),
    }));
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
        历史回测数据质量门 G1=NO-GO（不影响本页单公司计算）。本工具只能做情景演算，不能用于回测、自动下单或证明市场错价。
        价格与 EPS 必须采用可比较口径，特别注意股本变动、一次性损益和周期行业。
      </div>
      {suggestedPrice !== null || suggestedEps !== null ? (
        <div className="mb-2.5 flex flex-wrap items-center gap-2">
          {suggestedPrice !== null ? (
            <button
              type="button"
              onClick={adoptPrice}
              className="rounded-control border border-line px-2.5 py-1.5 text-xs text-text-secondary hover:bg-hover"
            >
              用参考价 ¥{fmt(suggestedPrice)}
            </button>
          ) : null}
          {suggestedEps !== null ? (
            <button
              type="button"
              onClick={adoptEps}
              className="rounded-control border border-line px-2.5 py-1.5 text-xs text-text-secondary hover:bg-hover"
            >
              用推算 EPS {suggestedEps.toFixed(4)}
            </button>
          ) : null}
          <span className="text-2xs text-text-muted">
            点击才会填入；填入后仍是你的手工假设，不会自动变成「已发现错价」。
          </span>
        </div>
      ) : null}
      <div className="max-w-sm">
        <label className="block">
          <span className="mb-1 block text-xs text-text-muted">当前参考价（元/股）</span>
          <input
            type="number"
            inputMode="decimal"
            min="0"
            step="any"
            value={draft.price}
            onChange={(e) => change("price", e.target.value)}
            placeholder="尚未录入"
            className="w-full rounded-control border border-line bg-surface-2 px-2.5 py-2 text-sm text-text outline-none focus:border-accent"
          />
        </label>
      </div>
      <div className="mt-3 grid gap-2.5 md:grid-cols-3">
        {SCENARIOS.map(({ name, eps, pe }) => (
          <fieldset key={name} className="rounded-control border border-line px-2.5 py-2">
            <legend className="px-1 text-xs font-medium text-text-secondary">{name}情景 · 你的假设</legend>
            {[eps, pe].map((key) => {
              const spec = FIELDS.find((field) => field.key === key);
              return (
                <label key={key} className="mb-1.5 block last:mb-0">
                  <span className="mb-1 block text-xs text-text-muted">{spec?.label ?? key}</span>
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
              );
            })}
          </fieldset>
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
          <textarea
            rows={2}
            value={draft.source}
            onChange={(e) => change("source", e.target.value)}
            placeholder="例如：公司年报日期 / 归母利润 / 自行推算"
            className="w-full rounded-control border border-line bg-surface-2 px-2.5 py-2 text-sm text-text outline-none focus:border-accent"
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
                  现价相对该情景：{pct(item.marginOfSafety)}（正=折价，负=高于）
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
