from __future__ import annotations

from datetime import date, timedelta

from investment_os.data.providers.base import QuoteProvider, QuoteResult


class AkshareQuoteProvider(QuoteProvider):
    """AKShare research-data adapter.

    AKShare itself warns that upstream interfaces can change or disappear. This adapter
    intentionally keeps the dependency behind a tiny interface and records provenance.
    """

    name = "AKShare multi-source"
    source_url = "https://akshare.akfamily.xyz/"

    def fetch_latest(self, symbol: str, asset_type: str = "stock") -> QuoteResult:
        if not (symbol.isdigit() and len(symbol) == 6):
            raise ValueError(f"只支持6位A股/场内ETF代码: {symbol}")
        try:
            import akshare as ak
        except ImportError as exc:
            raise RuntimeError("未安装 AKShare，请先安装 requirements.txt") from exc
        end = date.today()
        start = end - timedelta(days=21)
        if asset_type.lower() == "etf" or symbol.startswith(("15", "16", "51", "56", "58")):
            try:
                frame = ak.fund_etf_hist_em(
                    symbol=symbol, period="daily", start_date=start.strftime("%Y%m%d"),
                    end_date=end.strftime("%Y%m%d"), adjust="",
                )
                date_column = "日期"
                close_column = "收盘"
                source = "AKShare/Eastmoney ETF"
                source_url = "https://akshare.akfamily.xyz/data/fund/fund_public.html"
            except Exception as em_exc:
                market_symbol = ("sh" if symbol.startswith(("5", "6", "9")) else "sz") + symbol
                try:
                    frame = ak.stock_zh_a_hist_tx(
                        symbol=market_symbol, start_date=start.strftime("%Y%m%d"),
                        end_date=end.strftime("%Y%m%d"), adjust="", timeout=15,
                    )
                    date_column, close_column = "date", "close"
                    source = "AKShare/Tencent ETF"
                    source_url = f"https://gu.qq.com/{market_symbol}"
                except Exception as tx_exc:
                    raise RuntimeError(f"Eastmoney: {em_exc}；Tencent: {tx_exc}") from tx_exc
        else:
            errors = []
            try:
                frame = ak.stock_zh_a_hist(
                    symbol=symbol, period="daily", start_date=start.strftime("%Y%m%d"),
                    end_date=end.strftime("%Y%m%d"), adjust="",
                )
                date_column, close_column = "日期", "收盘"
                source = "AKShare/Eastmoney A-share"
                source_url = "https://akshare.akfamily.xyz/data/stock/stock.html"
            except Exception as exc:
                errors.append(f"Eastmoney: {exc}")
                market_symbol = ("sh" if symbol.startswith(("5", "6", "9")) else "sz") + symbol
                try:
                    frame = ak.stock_zh_a_hist_tx(
                        symbol=market_symbol, start_date=start.strftime("%Y%m%d"),
                        end_date=end.strftime("%Y%m%d"), adjust="", timeout=15,
                    )
                    date_column, close_column = "date", "close"
                    source = "AKShare/Tencent A-share"
                    source_url = f"https://gu.qq.com/{market_symbol}"
                except Exception as tx_exc:
                    errors.append(f"Tencent: {tx_exc}")
                    try:
                        frame = ak.stock_zh_a_daily(
                            symbol=market_symbol, start_date=start.strftime("%Y%m%d"),
                            end_date=end.strftime("%Y%m%d"), adjust="",
                        )
                        date_column, close_column = "date", "close"
                        source = "AKShare/Sina A-share"
                        source_url = f"https://finance.sina.com.cn/realstock/company/{market_symbol}/nc.shtml"
                    except Exception as sina_exc:
                        errors.append(f"Sina: {sina_exc}")
                        raise RuntimeError("；".join(errors)) from sina_exc
        if frame is None or frame.empty:
            raise RuntimeError(f"上游未返回 {symbol} 的近期日线")
        frame = frame.sort_values(date_column)
        latest = frame.iloc[-1]
        previous_close = float(frame.iloc[-2][close_column]) if len(frame) > 1 else None
        return QuoteResult(
            symbol=symbol,
            market="CN",
            data_date=str(latest[date_column])[:10],
            close=float(latest[close_column]),
            previous_close=previous_close,
            currency="CNY",
            source=source,
            source_url=source_url,
            validation_status="provider_returned_unreconciled",
        )
