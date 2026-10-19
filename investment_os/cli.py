from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

from investment_os.config import ROOT, settings
from investment_os.data.providers import AkshareQuoteProvider, OfflineQuoteProvider
from investment_os.data.daily_close import refresh_daily_closes
from investment_os.data.service import refresh_quotes
from investment_os.monitoring.rules import scan_risks
from investment_os.portfolio.calculator import calculate_portfolio
from investment_os.seed import seed_database
from investment_os.storage.repository import Repository


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Investment OS maintenance commands")
    parser.add_argument("--db", type=Path, default=settings.database_path)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init")
    refresh = sub.add_parser("refresh")
    refresh.add_argument("--offline", action="store_true", help="只使用明确标记的离线演示行情")
    daily = sub.add_parser("refresh-daily", help="收盘后把当日真实收盘价写入 quotes_daily")
    daily.add_argument("--force", action="store_true", help="跳过 15:10/交易日 门槛（仍拒绝非当日行情）")
    daily.add_argument("--symbol", action="append", dest="symbols", help="只刷新指定代码，可重复")
    sub.add_parser("scan-risks")
    research = sub.add_parser("research-build", help="构建研究数据集、市场状态、策略实验与候选")
    research.add_argument("--top", type=int, default=400, help="股票池大小（按当日成交额）")
    research.add_argument("--positions", type=int, default=15, help="每个策略持仓数")
    research.add_argument("--no-refresh", action="store_true", help="复用已下载日线，不重新抓取")
    backup = sub.add_parser("backup")
    backup.add_argument("--output", type=Path)
    export = sub.add_parser("export")
    export.add_argument("--output", type=Path)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.command == "research-build":
        from investment_os.research.snapshot import build_snapshot

        snapshot = build_snapshot(
            top_n=args.top,
            top_k=args.positions,
            refresh_prices=not args.no_refresh,
            refresh_universe=not args.no_refresh,
        )
        summary = {
            "status": snapshot["status"],
            "built_at": snapshot["built_at"],
            "dataset": snapshot["dataset"],
            "market": {
                "as_of": (snapshot.get("market") or {}).get("as_of"),
                "label": (snapshot.get("market") or {}).get("label"),
                "label_text": (snapshot.get("market") or {}).get("label_text"),
            },
            "experiments": len(snapshot["experiments"]),
            "candidates": len((snapshot.get("candidates") or {}).get("candidates") or []),
        }
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return
    repo = Repository(args.db)
    if args.command == "init":
        print(json.dumps(seed_database(repo), ensure_ascii=False))
        return
    if args.command == "refresh":
        seed_database(repo)
        provider = (
            OfflineQuoteProvider(ROOT / "data" / "fixtures" / "offline_quotes.csv")
            if args.offline else AkshareQuoteProvider()
        )
        result = refresh_quotes(
            repo, repo.list_watchlist(), provider,
            offline_fixture=ROOT / "data" / "fixtures" / "offline_quotes.csv",
            allow_offline_fallback=not args.offline,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    if args.command == "refresh-daily":
        result = refresh_daily_closes(
            repo, symbols=args.symbols, force=args.force
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    if args.command == "scan-risks":
        result = scan_risks(repo, calculate_portfolio(repo, stale_after_days=settings.quote_stale_after_days))
        print(json.dumps(result, ensure_ascii=False))
        return
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    if args.command == "backup":
        target = args.output or settings.backups_dir / f"investment-os-{stamp}.db"
        print(repo.backup(target))
    elif args.command == "export":
        target = args.output or settings.exports_dir / f"investment-os-{stamp}.zip"
        print(repo.export_zip(target))


if __name__ == "__main__":
    main()

