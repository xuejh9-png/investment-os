from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

from investment_os.config import ROOT, settings
from investment_os.data.providers import AkshareQuoteProvider, OfflineQuoteProvider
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
    sub.add_parser("scan-risks")
    backup = sub.add_parser("backup")
    backup.add_argument("--output", type=Path)
    export = sub.add_parser("export")
    export.add_argument("--output", type=Path)
    return parser


def main() -> None:
    args = build_parser().parse_args()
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
    if args.command == "scan-risks":
        result = scan_risks(repo, calculate_portfolio(repo, stale_after_days=settings.quote_stale_after_days))
        print(json.dumps(result, ensure_ascii=False))
        return
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    if args.command == "backup":
        target = args.output or ROOT / "data" / "backups" / f"investment-os-{stamp}.db"
        print(repo.backup(target))
    elif args.command == "export":
        target = args.output or ROOT / "data" / "exports" / f"investment-os-{stamp}.zip"
        print(repo.export_zip(target))


if __name__ == "__main__":
    main()

