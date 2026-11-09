/**
 * 「连接与设置」— accounts, sources, scheduling, AI budget, import/export, backup,
 * diagnostics and error log. Raw technical fields are allowed here and only here
 * (PRD §4.6: "日志原字段只能在诊断页出现").
 */

import { useState } from "react";
import { AlertCircle, Clock, Database, Download, KeyRound, Server, Upload } from "lucide-react";
import { cn } from "../lib/cn";
import { useApp } from "../state/app";
import { api } from "../api/client";
import { formatDateTime, EM_DASH, UNKNOWN } from "../lib/format";
import { Card, SectionHeader, StatusBar, Tag, ProvenanceChip } from "../components/ui";
import { PageFrame } from "../components/PageFrame";
import type { JobState } from "../types";
import { BUILD_INFO } from "../lib/buildInfo";

type SectionKey = "connections" | "sources" | "schedule" | "ai" | "data" | "diagnostics";

const SECTIONS: { key: SectionKey; label: string }[] = [
  { key: "connections", label: "账户连接" },
  { key: "sources", label: "行情与公告源" },
  { key: "schedule", label: "刷新调度" },
  { key: "ai", label: "AI 模型与预算" },
  { key: "data", label: "导入导出与备份" },
  { key: "diagnostics", label: "技术诊断与错误日志" },
];

const JOB_LABEL: Record<JobState, string> = {
  success: "已完成",
  partial: "部分完成",
  failed: "失败",
  running: "进行中",
  idle: "待运行",
  paused: "已暂停",
  not_configured: "未配置",
};

export function Settings() {
  const { data, scenario } = useApp();
  const [section, setSection] = useState<SectionKey>("connections");

  /** Settings is the one page allowed to show raw fields — but it must not call
   *  real data a "design demo", nor offer buttons that cannot work yet. */
  const isDemoMode = api.mode === "design_fixture";

  return (
    <PageFrame
      eyebrow="系统"
      title="连接与设置"
      description="账户连接、数据源、调度状态、AI 预算、备份恢复与技术诊断。只有这一页会显示原始技术字段。"
    >
      <div className="mb-4">
        {isDemoMode ? (
          <StatusBar tone="warn" title="当前为设计演示模式" right={`场景：${scenario}`}>
            本页所有连接状态、费用与日志均为演示数据，未连接任何真实券商或数据库。
          </StatusBar>
        ) : (
          <StatusBar tone="ok" title="当前为本机账本模式" right="只读">
            数据来自本机的 SQLite 账本。本页只显示状态，所有操作都是只读的，不会修改你的账本。
          </StatusBar>
        )}
      </div>

      <Card className="mb-4 p-3.5">
        <SectionHeader title={`Investment OS ${BUILD_INFO.productVersion}`} hint={BUILD_INFO.productVersion.endsWith("-dev") ? "开发验证版 · 待负责人验收" : "正式版本"} />
        <dl className="grid gap-2 text-sm text-text-secondary md:grid-cols-3" data-testid="build-info">
          <div><dt className="text-2xs text-text-muted">产品版本</dt><dd>{BUILD_INFO.version}</dd></div>
          <div><dt className="text-2xs text-text-muted">源码提交</dt><dd className="break-all font-mono text-2xs">{BUILD_INFO.commit}{BUILD_INFO.dirty ? "（含未提交修改）" : ""}</dd></div>
          <div><dt className="text-2xs text-text-muted">构建时间</dt><dd>{formatDateTime(BUILD_INFO.builtAt)}</dd></div>
        </dl>
      </Card>

      <div className="grid gap-4 lg:grid-cols-[200px_minmax(0,1fr)]">
        <nav aria-label="设置分区" className="flex flex-col gap-[3px]">
          {SECTIONS.map((s) => (
            <button
              key={s.key}
              type="button"
              onClick={() => setSection(s.key)}
              aria-current={section === s.key ? "true" : undefined}
              className={cn(
                "rounded-control px-2.5 py-[7px] text-left text-base transition-colors duration-150",
                section === s.key ? "bg-nav-selected font-semibold text-text" : "text-text-secondary hover:bg-hover",
              )}
            >
              {s.label}
            </button>
          ))}
        </nav>

        <div className="min-w-0">
          {section === "connections" ? (
            <Card className="p-3.5">
              <SectionHeader title="账户连接" hint="只读授权优先；没有权限时提供导出文件路径，不假装自动同步" />
              <div className="space-y-3">
                {(
                  [
                    {
                      icon: KeyRound,
                      name: "券商只读授权接口",
                      state: "待确认",
                      tone: "neutral" as const,
                      detail: "需确认券商名称、SDK/接口、授权范围、读数频率与失效机制。未授权前不宣称自动同步。",
                    },
                    {
                      icon: Upload,
                      name: "券商导出文件（CSV / XLSX）",
                      state: "未配置",
                      tone: "warn" as const,
                      detail: "拖拽导入；可对用户授权的本地目录检测变化后导入，不读取其他文件。",
                    },
                    {
                      icon: Database,
                      name: "历史截图快照",
                      state: "已导入 1 份",
                      tone: "neutral" as const,
                      detail: "2026-10-09 · 人工核实前计入「快照视图」，不计入「已核实当前账户资产」。",
                    },
                  ] as const
                ).map((row) => (
                  <div key={row.name} className="flex items-start gap-3 rounded-control border border-line p-2.5">
                    <row.icon size={15} className="mt-[3px] shrink-0 text-text-muted" />
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-base font-medium text-text">{row.name}</span>
                        <Tag tone={row.tone}>{row.state}</Tag>
                      </div>
                      <p className="mt-0.5 text-sm text-text-muted">{row.detail}</p>
                    </div>
                  </div>
                ))}
              </div>
              <p className="mt-3 border-t border-line pt-3 text-2xs leading-[16px] text-text-muted">
                账户凭据与 API key 保存在系统安全机制 / 环境配置中，不出现在界面、日志与截图里。本地服务默认只监听 127.0.0.1。
              </p>
            </Card>
          ) : null}

          {section === "sources" ? (
            <Card className="p-3.5">
              <SectionHeader title="行情与公告源" hint="Provider 可替换；接口变更不能传染到会计与界面" />
              <ul className="space-y-2.5">
                <li className="flex items-start justify-between gap-3">
                  <span className="min-w-0">
                    <span className="block text-base text-text">A 股日线（研究用途）</span>
                    <span className="block text-2xs text-text-muted">
                      公开研究数据接口；官方声明仅供研究参考，可能变更或移除。保留最后有效值并标注日期与来源。
                    </span>
                  </span>
                  <Tag tone="ok">候选可用</Tag>
                </li>
                <li className="flex items-start justify-between gap-3">
                  <span className="min-w-0">
                    <span className="block text-base text-text">公告源（交易所 / 巨潮资讯）</span>
                    <span className="block text-2xs text-text-muted">
                      遵守公开接口规则、服务条款与频率限制；有源站失败监测、退避重试与完整性状态。
                    </span>
                  </span>
                  <Tag tone="neutral">待接入</Tag>
                </li>
                <li className="flex items-start justify-between gap-3">
                  <span className="min-w-0">
                    <span className="block text-base text-text">离线演示 fixture</span>
                    <span className="block text-2xs text-text-muted">
                      仅用于断网演示，强制 is_demo=1 并在全链路透传；正式组合估值必须阻断。
                    </span>
                  </span>
                  <Tag tone="warn">强制隔离</Tag>
                </li>
              </ul>
              <div className="mt-3 border-t border-line pt-3">
                <ProvenanceChip
                  provenance={{
                    kind: "public_market_data",
                    label: isDemoMode
                      ? "设计演示：正式环境将写入 is_demo / validation_status / source_ref"
                      : "本机账本：每条报价都带来源、日期与状态；演示报价已在读取时排除",
                    source_ref: null,
                    as_of: data.health.trading_day,
                    checked_at: data.health.checked_at,
                    is_demo: isDemoMode,
                  }}
                />
              </div>
            </Card>
          ) : null}

          {section === "schedule" ? (
            <Card className="p-3.5">
              <SectionHeader title="刷新调度" hint="后台任务不依赖浏览器页面打开；Mac 睡眠/离线后补跑" />
              <div className="space-y-2.5">
                {data.health.jobs.map((job) => (
                  <div key={job.job_name} className="rounded-control border border-line p-2.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <Clock size={14} className="text-text-muted" />
                      <span className="text-base font-medium text-text">{job.label}</span>
                      <Tag tone={job.state === "success" ? "ok" : job.state === "failed" || job.state === "partial" ? "warn" : "neutral"}>
                        {JOB_LABEL[job.state]}
                      </Tag>
                      <span className="ml-auto text-2xs text-text-muted">
                        最近成功 {formatDateTime(job.last_success_at)} · 下次 {formatDateTime(job.next_run_at)}
                      </span>
                    </div>
                    <p className="mt-1.5 text-sm text-text-secondary">{job.detail}</p>
                    <p className="mt-1 text-2xs text-text-muted">
                      逐标的的「有几个变了价」目前没有记录：旧版只记了「处理了几个标的」这一个数，为避免误导，这里不显示它。
                    </p>
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      <Tag tone="neutral">启用</Tag>
                      <Tag tone="neutral">暂停</Tag>
                      <Tag tone="neutral">手动补跑</Tag>
                      <span className="text-2xs text-text-muted">
                        {isDemoMode ? "（设计演示：按钮不代表已接通调度器）" : "（调度器尚未接入：不会自动运行）"}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
              <p className="mt-3 text-2xs leading-[16px] text-text-muted">
                建议调度：A 股交易日 18:00 左右刷新已关注标的日线；工作时间每小时增量检查公告；每晚仅对真正影响研究假设的变化触发 AI 分析。Mac 睡眠或关机时不承诺仍能监控，下次运行会检测调度缺口并补查。
              </p>
            </Card>
          ) : null}

          {section === "ai" ? (
            <Card className="p-3.5">
              <SectionHeader title="AI 模型与预算" hint="只对重要变化调用；模型与费用配置可替换" />
              <dl className="grid gap-3 sm:grid-cols-3">
                <div>
                  <dt className="text-2xs text-text-muted">真实模型</dt>
                  <dd className="text-base font-medium text-text">未配置</dd>
                </div>
                <div>
                  <dt className="text-2xs text-text-muted">月度预算</dt>
                  <dd className="metric text-base font-medium text-text">¥50.00</dd>
                </div>
                <div>
                  <dt className="text-2xs text-text-muted">本月估算支出</dt>
                  <dd className="metric text-base font-medium text-text">¥0.00</dd>
                </div>
              </dl>
              <ul className="mt-3 space-y-1.5 border-t border-line pt-3 text-sm text-text-secondary">
                <li>模型名、接口地址与价格全部来自环境配置，不硬编码某个供应商的最新型号。</li>
                <li>预算用完后：程序抓取、风险规则与数据质量监控继续运行，AI 分析明确进入排队 / 暂停状态。</li>
                <li>无事件时 AI 调用为 0；每条非 0 调用都会记录 token、原因与成本。</li>
                <li>模型不得计算原始会计数值或股票价格，也不得自动交易。</li>
              </ul>
            </Card>
          ) : null}

          {section === "data" ? (
            <div className="space-y-4">
              <Card className="p-3.5">
                <SectionHeader title="导入" hint="只访问用户已授权目录；对编码、重复行、字段类型与体积做校验" />
                <div className="flex flex-wrap gap-2">
                  <span className="rounded-control border border-dashed border-line px-3 py-2 text-sm text-text-muted">
                    {isDemoMode ? "拖拽 CSV / XLSX 到此处（设计演示）" : "导入功能尚未接入（当前为只读模式）"}
                  </span>
                  <span className="rounded-control border border-line px-3 py-2 text-sm text-text-muted">
                    交易流水 · external_id 幂等去重
                  </span>
                  <span className="rounded-control border border-line px-3 py-2 text-sm text-text-muted">
                    净值与外部资金流 · 模板见 examples/nav_history.csv
                  </span>
                </div>
              </Card>
              <Card className="p-3.5">
                <SectionHeader title="导出与备份" hint="迁移或导入前先备份；失败可回滚" />
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    className="inline-flex items-center gap-1.5 rounded-control border border-line px-2.5 py-1.5 text-sm text-text-secondary transition-colors duration-150 hover:bg-hover"
                  >
                    <Download size={14} /> 生成全部 CSV 导出包
                  </button>
                  <button
                    type="button"
                    className="inline-flex items-center gap-1.5 rounded-control border border-line px-2.5 py-1.5 text-sm text-text-secondary transition-colors duration-150 hover:bg-hover"
                  >
                    <Database size={14} /> 创建本地数据库备份
                  </button>
                  <button
                    type="button"
                    className="inline-flex items-center gap-1.5 rounded-control border border-line px-2.5 py-1.5 text-sm text-text-secondary transition-colors duration-150 hover:bg-hover"
                  >
                    <Upload size={14} /> 从备份恢复（需二次确认）
                  </button>
                </div>
                <p className="mt-2 text-2xs leading-[16px] text-text-muted">
                  恢复前会自动创建 pre-restore 备份并校验 schema 版本。数据库迁移先备份再运行，异常可回滚到旧版继续启动。
                </p>
              </Card>
            </div>
          ) : null}

          {section === "diagnostics" ? (
            <Card className="p-3.5">
              <SectionHeader title="技术诊断与错误日志" hint="原始字段只在这里出现；日常页面不暴露" />
              <div className="space-y-3">
                {data.health.jobs.map((job) => (
                  <div key={job.job_name}>
                    <div className="mb-1 flex items-center gap-2">
                      <Server size={13} className="text-text-muted" />
                      <span className="text-sm font-semibold text-text">{job.job_name}</span>
                      <Tag tone={job.state === "success" ? "ok" : "warn"}>{JOB_LABEL[job.state]}</Tag>
                    </div>
                    <pre className="overflow-x-auto rounded-control border border-line bg-surface-2 p-2.5 font-mono text-2xs leading-[17px] text-text-secondary">
{`provider:            ${job.diagnostics?.provider ?? UNKNOWN}
http_status:         ${job.diagnostics?.http_status ?? EM_DASH}
retry_count:         ${job.diagnostics?.retry_count ?? EM_DASH}
raw:                 ${job.diagnostics?.raw ?? EM_DASH}
started_at:          ${formatDateTime(job.last_success_at)}
counters:            requested=${job.counters.requested} validated=${job.counters.validated} changed=${job.counters.changed} unchanged=${job.counters.unchanged} failed=${job.counters.failed} outdated=${job.counters.outdated} demo_excluded=${job.counters.demo_excluded}`}
                    </pre>
                  </div>
                ))}
                <div className="flex items-start gap-2 rounded-control border border-warn-soft bg-warn-bg p-2.5 text-2xs leading-[16px] text-warn">
                  <AlertCircle size={13} className="mt-[2px] shrink-0" />
                  <span>
                    {isDemoMode
                      ? "设计演示：正式环境下这里会显示真实的上游 HTTP 错误、重试次数与 Provider 信息。"
                      : "这里是本地服务抓取行情时的原始错误，仅在诊断页出现；首页只会用一句话说明「有几个标的没取到」。"}
                  </span>
                </div>
              </div>
            </Card>
          ) : null}
        </div>
      </div>
    </PageFrame>
  );
}
