/**
 * 财务事实面板：只展示本地 PIT 库里真实存在的东西，缺失就写「未知」。
 * 不预测价值、不给结论；用户仍要在下面的三情景草稿里输入自己的假设。
 */
import { AlertTriangle, Database, ExternalLink } from "lucide-react";
import { Card, SectionHeader, Tag } from "./ui";
import {
  COVERAGE_LABEL,
  kindLabel,
  type CompanyField,
  type CompanyPanel,
} from "../lib/company";

const CORE_KEYS = [
  "parent_net_profit",
  "net_profit",
  "eps_ttm",
  "total_share",
  "main_revenue",
  "roe_avg",
  "liability_to_asset",
  "cfo_to_np",
];

function kindTone(kind: CompanyField["kind"]): "neutral" | "warn" {
  return kind === "fact" ? "neutral" : "warn";
}

/** ``2026-11-05T13:26:14+08:00`` → ``11-05 13:26``; 原始 ISO 太吵，但日期不能省。 */
function shortTime(iso?: string): string {
  if (!iso) return "—";
  const text = iso.replace("T", " ");
  return text.length >= 16 ? text.slice(5, 16) : text;
}

function FieldCell({ field }: { field: CompanyField }) {
  return (
    <div className="rounded-control border border-line bg-surface-2 px-3 py-2">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs text-text-muted">{field.label}</span>
        <Tag tone={kindTone(field.kind)}>{kindLabel(field.kind)}</Tag>
      </div>
      <p className="mt-1 text-base font-semibold tabular-nums text-text">
        {field.display ?? <span className="text-text-muted">未知</span>}
      </p>
      {field.note ? <p className="mt-0.5 text-2xs leading-[15px] text-text-muted">{field.note}</p> : null}
    </div>
  );
}

export function CompanyFactsPanel({
  panel,
  error,
  loading,
}: {
  panel: CompanyPanel | null;
  error: string | null;
  loading: boolean;
}) {
  if (loading) {
    return (
      <Card className="mb-4 p-3.5">
        <SectionHeader title="财务事实 · 本地研究库" icon={<Database size={15} />} hint="正在读取报告期与来源…" />
        <p className="text-sm text-text-muted">读取中…</p>
      </Card>
    );
  }
  if (error) {
    return (
      <Card className="mb-4 p-3.5">
        <SectionHeader title="财务事实 · 本地研究库" icon={<Database size={15} />} />
        <div className="rounded-control border border-warn-soft bg-warn-bg px-3 py-2 text-sm text-warn">
          未连接：{error}。不会用演示数据填充，下面的估值只能手工输入。
        </div>
      </Card>
    );
  }
  if (!panel) return null;

  const core = panel.fields.filter((f) => CORE_KEYS.includes(f.key));
  const missing = panel.fields.filter((f) => f.kind === "unknown" && !CORE_KEYS.includes(f.key));
  const price = panel.price;

  return (
    <Card className="mb-4 p-3.5">
      <SectionHeader
        title={`财务事实${panel.name ? ` · ${panel.name}` : ""}`}
        icon={<Database size={15} />}
        hint="来自本地 PIT 研究库；只读，不写正式账本。报告期、公告日、来源逐项可核对。"
        right={
          <Tag tone={panel.coverage === "COVERED" ? "ok" : "warn"}>
            {COVERAGE_LABEL[panel.coverage]}
          </Tag>
        }
      />

      {panel.coverage !== "COVERED" ? (
        <p className="mb-3 rounded-control border border-warn-soft bg-warn-bg px-3 py-2 text-sm leading-5 text-warn">
          {panel.coverage_note ?? "本地库没有该标的的财务事实。"} 本页不会用行业均值、演示值或旧报告期填充。
        </p>
      ) : null}

      {panel.period ? (
        <dl className="mb-3 grid gap-x-4 gap-y-1.5 rounded-control border border-line bg-surface-2 px-3 py-2.5 text-sm sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <dt className="text-2xs text-text-muted">报告期</dt>
            <dd className="tabular-nums text-text">{panel.period.end}</dd>
          </div>
          <div>
            <dt className="text-2xs text-text-muted">公告日 / 可用日</dt>
            <dd className="tabular-nums text-text">
              {panel.period.announced_at ?? "未知"} → {panel.period.available_from}
            </dd>
          </div>
          <div>
            <dt className="text-2xs text-text-muted">时间精度</dt>
            <dd className="text-text">{panel.period.date_confidence_label}</dd>
          </div>
          <div>
            <dt className="text-2xs text-text-muted">来源</dt>
            <dd className="text-text">{panel.period.source}</dd>
          </div>
        </dl>
      ) : null}

      {price ? (
        <div className="mb-3 flex flex-wrap items-center gap-x-3 gap-y-1 rounded-control border border-line px-3 py-2 text-sm">
          <span className="text-text-muted">当前参考价</span>
          {price.value === null ? (
            <span className="text-warn">不可用：{price.reason ?? "行情源未返回"}</span>
          ) : (
            <>
              <span className="text-base font-semibold tabular-nums text-text">¥{price.value.toFixed(2)}</span>
              {price.is_stale ? <Tag tone="warn">已过期</Tag> : <Tag tone="ok">盘中参考</Tag>}
              <span className="text-2xs text-text-muted">
                {price.source ?? "未知来源"} · {shortTime(price.quote_time)}
                {price.stale_reason ? ` · ${price.stale_reason}` : ""}
              </span>
            </>
          )}
          <span className="w-full text-2xs text-text-muted">{price.notice}</span>
        </div>
      ) : null}

      {panel.coverage === "COVERED" ? (
        <>
          <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-4">
            {core.map((field) => (
              <FieldCell key={field.key} field={field} />
            ))}
          </div>
          {missing.length > 0 ? (
            <details className="mt-3">
              <summary className="cursor-pointer text-xs text-text-muted">
                缺失与不可用字段（{missing.length}）
              </summary>
              <ul className="mt-1.5 space-y-1 pl-4 text-2xs leading-[16px] text-text-muted">
                {missing.map((field) => (
                  <li key={field.key} className="list-disc">
                    <span className="text-text-secondary">{field.label}</span>：{field.note ?? "未知"}
                  </li>
                ))}
              </ul>
            </details>
          ) : null}
        </>
      ) : null}

      {panel.warnings.length > 0 ? (
        <ul className="mt-3 space-y-1 rounded-control border border-warn-soft bg-warn-bg px-3 py-2">
          {panel.warnings.map((warning) => (
            <li key={warning} className="flex gap-1.5 text-2xs leading-[16px] text-warn">
              <AlertTriangle size={12} className="mt-[2px] shrink-0" />
              <span>{warning}</span>
            </li>
          ))}
        </ul>
      ) : null}

      <p className="mt-2.5 flex items-start gap-1 text-2xs leading-[16px] text-text-muted">
        <ExternalLink size={11} className="mt-[2px] shrink-0" />
        <span>
          {panel.source_note} 归母净利润为「EPS × 期末股本」推算值，不是原文直接字段；
          合并净利润含少数股东，不能混用。
        </span>
      </p>
    </Card>
  );
}
