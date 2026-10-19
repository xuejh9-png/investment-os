/**
 * 「行情」— display-only intraday reference prices.
 *
 * Three boundaries are deliberate and visible on the page:
 *   1. These prices never enter `AppData.holdings` / `market_value` / TWR. The page says
 *      so in the status bar and footer, not only in code comments.
 *   2. Polling is 60 s only while the Shanghai session is open; 5 min otherwise, and it
 *      pauses when the window is hidden.
 *   3. A provider failure keeps the last good board, marks it stale, and lists the plain
 *      Chinese reason. It never paints a zero or a demo price.
 */

import { useMemo } from "react";
import { AlertTriangle, RefreshCw } from "lucide-react";
import { useApp } from "../state/app";
import { EM_DASH, formatDateTime, formatSignedPercent, relativeFrom } from "../lib/format";
import {
  assetTypeLabel,
  changeToneClass,
  formatAmount,
  formatQuotePrice,
  marketStateTone,
  pollIntervalMs,
  quoteSymbolsFromData,
} from "../lib/quotes";
import { useQuoteBoard } from "../lib/useQuoteBoard";
import { PageFrame } from "../components/PageFrame";
import { Card, LinkButton, SectionHeader, StatusBar, TableShell, Tag, Td, Th } from "../components/ui";

export function Quotes() {
  const { data } = useApp();
  const symbols = useMemo(() => quoteSymbolsFromData(data), [data]);
  const { board, loading, error, refresh } = useQuoteBoard(symbols);

  const quotes = board?.quotes ?? [];
  const errors = board?.errors ?? [];
  const staleCount = board?.stale_count ?? 0;
  const stateTone = marketStateTone(board?.market_state ?? "closed");
  /** This refresh failed (or the bridge had to fall back): rows are last-known, not live. */
  const degraded = Boolean(error || board?.warning);

  return (
    <PageFrame
      eyebrow="盘中行情"
      title="行情"
      description="A 股、场内 ETF 与主要指数的最新可用盘中参考价。交易时段约 60 秒刷新一次；页面不可见时暂停。"
      actions={
        <LinkButton onClick={refresh} ariaLabel="立即刷新行情">
          <RefreshCw size={13} className={loading ? "animate-spin" : undefined} />
          {loading ? "刷新中" : "刷新"}
        </LinkButton>
      }
    >
      <div className="mb-4">
        {error ? (
          <StatusBar tone="warn" title="行情接口不可用" right="本地数据服务">
            {error}；表格保留上一次成功抓取的报价，不代表当前实时价。
          </StatusBar>
        ) : board?.warning ? (
          <StatusBar tone="warn" title={board.warning} right={`抓取于 ${formatDateTime(board.fetched_at)}`}>
            保留上一笔成功数据，并标注过期；不会用 0 或演示价填充。
          </StatusBar>
        ) : staleCount > 0 ? (
          <StatusBar tone="warn" title={`有 ${staleCount} 个标的的行情已过期`} right={`抓取于 ${formatDateTime(board?.fetched_at)}`}>
            {board?.quotes.find((q) => q.is_stale)?.stale_reason ?? "行情时间早于当前交易时段"}
          </StatusBar>
        ) : board ? (
          <StatusBar
            tone={stateTone}
            title={`${board.market_state_label} · 已取到 ${quotes.length} 个标的`}
            right={`抓取于 ${formatDateTime(board.fetched_at)}`}
          >
            行情时间为数据源时间，抓取时间为本机时间；两者都保留。
          </StatusBar>
        ) : (
          <StatusBar tone="info" title="正在读取本地行情…" right="首次加载">
            免费源：腾讯财经 → 新浪财经 → 东方财富，失败时自动切换。
          </StatusBar>
        )}
      </div>

      <div className="mb-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Card className="p-3.5" as="div">
          <div className="text-sm text-text-muted">市场状态</div>
          <div className="mt-0.5 text-md font-semibold text-text">{board?.market_state_label ?? EM_DASH}</div>
          <div className="text-2xs text-text-muted">{board?.is_trading_day ? "交易日" : "非交易日 / 未确认"}</div>
        </Card>
        <Card className="p-3.5" as="div">
          <div className="text-sm text-text-muted">最近抓取</div>
          <div className="mt-0.5 text-md font-semibold text-text">{formatDateTime(board?.fetched_at)}</div>
          <div className="text-2xs text-text-muted">
            {board?.served_from_cache ? `缓存 ${board.cache_age_seconds}s` : "本次实时请求"}
          </div>
        </Card>
        <Card className="p-3.5" as="div">
          <div className="text-sm text-text-muted">数据提供方</div>
          <div className="mt-0.5 text-md font-semibold text-text">
            {board?.providers.length ? board.providers.join("、") : EM_DASH}
          </div>
          <div className="text-2xs text-text-muted">免费公开接口，无密钥</div>
        </Card>
        <Card className="p-3.5" as="div">
          <div className="text-sm text-text-muted">轮询间隔</div>
          <div className="mt-0.5 text-md font-semibold text-text">
            {board ? `${Math.round(pollIntervalMs(board.market_state) / 1000)} 秒` : EM_DASH}
          </div>
          <div className="text-2xs text-text-muted">页面隐藏时暂停</div>
        </Card>
      </div>

      <section className="mb-4">
        <SectionHeader
          title="最新可用报价"
          hint="盘中参考价，不进入正式估值；收盘价与账面估值仍以账本为准"
          right={`${quotes.length} 个标的`}
        />
        {quotes.length === 0 ? (
          <Card className="p-6 text-center" as="div">
            <div className="text-md font-semibold text-text">暂无可用行情</div>
            <p className="mt-1 text-sm text-text-muted">
              {errors[0]?.reason ?? "行情源尚未返回数据。不会用 0、昨天收盘价或演示价替代。"}
            </p>
          </Card>
        ) : (
          <TableShell>
            <thead>
              <tr>
                <Th>名称 / 代码</Th>
                <Th align="right">最新价</Th>
                <Th align="right">涨跌幅</Th>
                <Th align="right">成交额</Th>
                <Th>行情时间</Th>
                <Th>提供方</Th>
                <Th>状态</Th>
              </tr>
            </thead>
            <tbody>
              {quotes.map((quote) => (
                <tr key={quote.symbol} className="transition-colors duration-150 hover:bg-surface-2">
                  <Td>
                    <div className="font-semibold text-text">{quote.name}</div>
                    <div className="text-2xs text-text-muted">
                      {quote.symbol} · {assetTypeLabel(quote.asset_type)}
                    </div>
                  </Td>
                  <Td align="right">
                    <span className="metric text-md font-semibold text-text">{formatQuotePrice(quote.price)}</span>
                  </Td>
                  <Td align="right">
                    <span className={`metric font-semibold ${changeToneClass(quote.change_pct)}`}>
                      {formatSignedPercent(quote.change_pct, 2)}
                    </span>
                  </Td>
                  <Td align="right">
                    <span className="metric text-text-secondary">{formatAmount(quote.amount)}</span>
                  </Td>
                  <Td>
                    <div className="text-text-secondary">{formatDateTime(quote.quote_time)}</div>
                    <div className="text-2xs text-text-muted">{relativeFrom(quote.quote_time)}</div>
                  </Td>
                  <Td>
                    <span className="text-text-secondary">{quote.source}</span>
                  </Td>
                  <Td>
                    {degraded ? (
                      <Tag tone="warn" title="本次刷新失败或数据源降级，显示上一次成功抓取的报价">
                        未更新
                      </Tag>
                    ) : quote.is_stale ? (
                      <Tag tone="warn" title={quote.stale_reason ?? undefined}>
                        过期
                      </Tag>
                    ) : (
                      <Tag tone="ok">正常</Tag>
                    )}
                  </Td>
                </tr>
              ))}
            </tbody>
          </TableShell>
        )}
      </section>

      {errors.length > 0 ? (
        <Card className="mb-4 p-3.5" as="div">
          <div className="mb-2 flex items-center gap-2 text-base font-semibold text-text">
            <AlertTriangle size={15} className="text-warn" />
            未取到的标的 / 数据源
          </div>
          <ul className="space-y-1 text-sm text-text-secondary">
            {errors.slice(0, 10).map((item, index) => (
              <li key={`${item.symbol ?? item.provider ?? "error"}-${index}`}>
                {item.symbol ?? item.provider ?? "行情源"}：{item.reason}
              </li>
            ))}
          </ul>
        </Card>
      ) : null}

      <p className="text-2xs leading-[16px] text-text-muted">
        盘中参考价，不进入正式估值；收盘后的日线报价与账面估值仍以账本为准。
        免费源可能延迟或限频；断网时保留上一笔并标注「过期」，不会用 0 或演示价填充。
        涨跌颜色按 A 股习惯红涨绿跌。
      </p>
    </PageFrame>
  );
}
