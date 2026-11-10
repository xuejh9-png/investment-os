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
    radar = sub.add_parser(
        "radar-scan", help="执行一次机会雷达扫描并写入研究目录（不读取也不创建账本）"
    )
    radar.add_argument("--trigger", choices=("manual", "auto", "catchup"), default="manual")
    radar.add_argument(
        "--planned-at", dest="planned_at", default=None,
        help="原计划执行时间（ISO），补扫时写入运行记录以便对账",
    )
    research = sub.add_parser("research-build", help="构建研究数据集、市场状态与机会候选（不运行量化实验）")
    research.add_argument("--top", type=int, default=400, help="股票池大小（按当日成交额）")
    research.add_argument("--positions", type=int, default=15, help="每个策略持仓数")
    research.add_argument("--no-refresh", action="store_true", help="复用已下载日线，不重新抓取")
    pit = sub.add_parser(
        "pit-audit", help="G1：审计 PIT 数据源（公告日、退市覆盖、金额核对、时光机）"
    )
    pit.add_argument("--start-year", type=int, default=2016)
    pit.add_argument("--end-year", type=int, default=2025)
    pit.add_argument("--bar-start", default="2012-01-01")
    pit.add_argument("--delisted", type=int, default=6, help="退市样本数量")
    pit.add_argument(
        "--output",
        type=Path,
        default=ROOT / "artifacts" / "pit-audit" / "g1_coverage.json",
    )
    pit.add_argument(
        "--html",
        type=Path,
        default=ROOT / "docs" / "G1_DATA_SOURCE_AUDIT.html",
        help="把审计结果渲染成单文件 HTML 报告",
    )
    early = sub.add_parser(
        "pit-early-check", help="G1：抽检 2016 年以前的财报是否可取且有公告日"
    )
    early.add_argument("--start-year", type=int, default=2012)
    early.add_argument("--end-year", type=int, default=2015)
    early.add_argument("--symbols", type=int, default=6)
    early.add_argument(
        "--output",
        type=Path,
        default=ROOT / "artifacts" / "pit-audit" / "g1_early.json",
    )
    report = sub.add_parser("pit-report", help="由审计 JSON 渲染 G1 HTML 报告")
    report.add_argument(
        "--input", type=Path,
        default=ROOT / "artifacts" / "pit-audit" / "g1_coverage.json",
    )
    report.add_argument(
        "--early", type=Path,
        default=ROOT / "artifacts" / "pit-audit" / "g1_early.json",
    )
    report.add_argument(
        "--html", type=Path, default=ROOT / "docs" / "G1_DATA_SOURCE_AUDIT.html"
    )
    verify = sub.add_parser(
        "pit-verify", help="WP1：公告日与巨潮核对、归母/合并口径、时光机、更正历史"
    )
    verify.add_argument("--skip-date", action="store_true", help="不访问巨潮（离线自检）")
    verify.add_argument(
        "--filings",
        type=Path,
        help="JSON 清单：每条含 code/title/period_end/url，逐份核对原始披露",
    )
    verify.add_argument(
        "--output",
        type=Path,
        default=ROOT / "artifacts" / "pit-verify" / "g1_verify.json",
    )
    backup = sub.add_parser("backup")
    backup.add_argument("--output", type=Path)
    export = sub.add_parser("export")
    export.add_argument("--output", type=Path)
    return parser


def _git_sha() -> str | None:
    """Commit SHA of the running tree, so a report can be tied to code."""
    import subprocess

    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except Exception:
        return None


def main() -> None:
    args = build_parser().parse_args()
    if args.command == "pit-verify":
        from hashlib import sha256

        from investment_os.research.pit.store import PitStore
        from investment_os.research.pit.verify import (
            ThsFilingClient,
            date_check,
            delisting_check,
            filing_check,
            revision_check,
            time_machine_check,
            unit_check,
        )

        store = PitStore()
        payload: dict = {"generated_at": datetime.now().isoformat(timespec="seconds")}
        payload["unit_check"] = unit_check(store)
        payload["delisting_check"] = delisting_check(store)
        payload["time_machine"] = time_machine_check(
            store, ["2018-10-01", "2020-07-01", "2024-01-02"]
        )
        sample = [s["symbol"] for s in store.load_securities()[:6]]
        if not args.skip_date:
            payload["date_check"] = date_check(store)
            payload["revision_check"] = revision_check(store, symbols=sample)
        if args.filings and args.filings.exists():
            reports = json.loads(args.filings.read_text(encoding="utf-8"))
            payload["filings"] = filing_check(
                reports, client=ThsFilingClient(), store=store
            )
        ledger = Path.home() / "Library" / "Application Support" / \
            "com.investmentos.desktop" / "data" / "investment_os.db"
        payload["ledger_sha256"] = sha256(ledger.read_bytes()).hexdigest() if ledger.exists() else None
        payload["code_sha"] = _git_sha()
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(
            json.dumps(
                {
                    "output": str(args.output),
                    "unit_check": {
                        k: payload["unit_check"][k]
                        for k in ("pairs", "over_2pct", "over_10pct", "sign_flip")
                    },
                    "time_machine": {
                        day: {"facts": v["facts_visible"], "leaks": v["leak_count"]}
                        for day, v in payload["time_machine"].items()
                    },
                    "date_check": {
                        k: payload["date_check"][k]
                        for k in ("pairs", "exact", "mismatched", "exact_rate")
                    }
                    if "date_check" in payload else None,
                    "delisting_check": {
                        k: payload["delisting_check"][k]
                        for k in (
                            "delisted_symbols_with_facts_after_out_date",
                            "facts_after_out_date",
                        )
                    },
                    "filings": len(payload.get("filings") or []),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return
    if args.command == "pit-report":
        from hashlib import sha256

        from investment_os.research.pit.report import render_html

        payload = json.loads(args.input.read_text(encoding="utf-8"))
        if args.early and args.early.exists():
            payload["early_check"] = json.loads(args.early.read_text(encoding="utf-8"))
        ledger = Path.home() / "Library" / "Application Support" / \
            "com.investmentos.desktop" / "data" / "investment_os.db"
        ledger_sha = sha256(ledger.read_bytes()).hexdigest() if ledger.exists() else None
        args.html.parent.mkdir(parents=True, exist_ok=True)
        args.html.write_text(render_html(payload, ledger_sha=ledger_sha), encoding="utf-8")
        print(json.dumps({"html": str(args.html), "bytes": args.html.stat().st_size},
                         ensure_ascii=False))
        return
    if args.command == "pit-early-check":
        from investment_os.research.pit.audit import early_check

        payload = early_check(
            start_year=args.start_year,
            end_year=args.end_year,
            symbols=args.symbols,
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                               encoding="utf-8")
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    if args.command == "pit-audit":
        from investment_os.research.pit.audit import run_audit

        payload = run_audit(
            start_year=args.start_year,
            end_year=args.end_year,
            bar_start=args.bar_start,
            delisted_count=args.delisted,
            output=args.output,
        )
        if args.html:
            from hashlib import sha256

            from investment_os.research.pit.report import render_html

            ledger = Path.home() / "Library" / "Application Support" / \
                "com.investmentos.desktop" / "data" / "investment_os.db"
            ledger_sha = (
                sha256(ledger.read_bytes()).hexdigest() if ledger.exists() else None
            )
            args.html.parent.mkdir(parents=True, exist_ok=True)
            args.html.write_text(
                render_html(payload, ledger_sha=ledger_sha), encoding="utf-8"
            )
        print(
            json.dumps(
                {
                    "batch": payload["batch"],
                    "securities": payload["securities"],
                    "coverage": payload["coverage"],
                    "reconciliation": {
                        k: payload["reconciliation"][k]
                        for k in ("pairs", "within_pct", "max_rel_diff")
                    },
                    "time_machine": {
                        day: v["newest_period_end_seen"]
                        for day, v in payload["time_machine"].items()
                    },
                    "leaks": sum(v["leak_count"] for v in payload["time_machine"].values()),
                    "gaps": payload["gaps"],
                    "output": str(args.output),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return
    if args.command == "radar-scan":
        # Handled before ``Repository(args.db)`` on purpose: a radar scan is research data
        # only, and opening the ledger object here could create a database that the user
        # never asked for. Nothing below this branch may run for this command.
        from investment_os.research.scanner import execute_scan

        board = execute_scan(trigger=args.trigger, planned_at=args.planned_at)
        run = board.get("run") or {}
        print(json.dumps({
            "status": board.get("status"),
            "reason": board.get("reason"),
            "run": run,
            "data_day": run.get("data_day"),
            "candidates": len(board.get("candidates") or []),
        }, ensure_ascii=False, indent=2))
        return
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

